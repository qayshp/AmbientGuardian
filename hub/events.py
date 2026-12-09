"""Bounded camera events for paired dashboard viewers. Caller serializes access."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import secrets


TTL = 15 * 60
MAX_EVENTS = 100
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_SCENE_AGE = 10.
DIRECTIONS = {"left_to_right", "right_to_left", "top_to_bottom", "bottom_to_top"}
KINDS = {"brightened": "view_brighter", "dimmed": "view_darker", "movement": "motion_in_view",
         **dict.fromkeys(DIRECTIONS, "doorway_motion")}


def scene_header(value, sequence, capture):
    """An invalid optional extension cannot invalidate a usable person observation."""
    if value is None:
        return False, ()
    if value == "none":
        return True, ()
    if len(value) > 1400:
        return None, ()
    entries = value.split(",")
    if len(entries) > 16:
        return None, ()
    events = []
    previous_id, previous_seq, previous_at = 0, 0, -1
    for entry in entries:
        match = re.fullmatch(r"([1-9][0-9]{0,17}):([1-9][0-9]{0,17}):([0-9]{1,18}):([a-z_]{1,20})", entry)
        if not match:
            return None, ()
        event_id, seq, at = map(int, match.groups()[:3])
        kind = match[4]
        if (kind not in KINDS or event_id <= previous_id or not previous_seq <= seq <= sequence
                or not previous_at <= at <= capture):
            return None, ()
        events.append((event_id, seq, at, kind))
        previous_id, previous_seq, previous_at = event_id, seq, at
    return True, events


@dataclass
class Event:
    time: float
    data: dict
    jpeg: bytes | None
    evidence: tuple | None
    attempted: bool = False


class Timeline:
    def __init__(self, sources, now):
        self.events = {}
        self.since = dict.fromkeys(sources, now)
        self.sessions = {}
        self.last_event_id = {}
        self.person = {}

    def reconfigure(self, source, now, purge, reset_person):
        self.since[source] = now
        if reset_person:
            self.person.pop(source, None)
        for event in self.events.values():
            if event.data["source_id"] == source:
                event.evidence = None
                if purge:
                    event.jpeg = None

    def expire(self, now):
        for key in [key for key, event in self.events.items() if now-event.time >= TTL]:
            del self.events[key]

    def _add(self, source, setting, kind, direction, when, wall, jpeg, evidence=None):
        key = secrets.token_hex(12)
        at = datetime.fromtimestamp(wall, timezone.utc).isoformat(timespec="milliseconds")
        data = dict(id=key, type=kind, at=at, source_id=source, label=setting["label"],
                    room=setting["room"], direction=direction)
        self.events[key] = Event(when, data, jpeg if setting["event_images"] else None,
                                 evidence if setting["event_images"] and jpeg is None else None)
        if len(self.events) > MAX_EVENTS:
            del self.events[min(self.events, key=lambda k: self.events[k].time)]
        self._bound_images()

    def _bound_images(self):
        used = 0
        for event in sorted(self.events.values(), key=lambda e: e.time, reverse=True):
            if event.jpeg is not None:
                if used + len(event.jpeg) <= MAX_IMAGE_BYTES:
                    used += len(event.jpeg)
                else:
                    event.jpeg = None

    def observe(self, source, setting, row, status, now, wall, jpeg):
        """Only called for a trusted, fresh, advancing frame of this source."""
        session = row["session"]
        if self.sessions.get(source) != session:
            self.sessions[source] = session
            self.last_event_id[source] = 0
            self.person.pop(source, None)
        age = row["age_upper_ms"] / 1000
        # The age bound is conservative. A frame possibly captured before the
        # hub/assignment/opt-in started must not acquire its new room or consent.
        if now-age < self.since[source]:
            return
        if status == "positive" and not self.person.get(source):
            self._add(source, setting, "person_detected", None, now-age, wall-age, jpeg)
        if status in ("positive", "negative"):
            self.person[source] = status == "positive"
        for event_id, seq, at, kind in row.get("scene_events", ()):
            if event_id <= self.last_event_id[source]:
                continue
            self.last_event_id[source] = event_id
            elapsed = (row["capture_elapsed_ms"] - at) / 1000 + age
            if elapsed > MAX_SCENE_AGE or now-elapsed < self.since[source]:
                continue
            original = jpeg if (seq, at) == (row["sequence"], row["capture_elapsed_ms"]) else None
            self._add(source, setting, KINDS[kind], kind if kind in DIRECTIONS else None,
                      now-elapsed, wall-elapsed, original, (session, event_id, seq, at, row["time_basis"]))

    def claim_evidence(self, source, now):
        for key, event in reversed(self.events.items()):
            if (event.data["source_id"] == source and event.evidence and not event.attempted
                    and event.evidence[0] == self.sessions.get(source) and now-event.time < MAX_SCENE_AGE):
                event.attempted = True
                return key, event.evidence
        return None

    def attach(self, key, evidence, jpeg, now):
        event = self.events.get(key)
        if (event and event.evidence == evidence and self.sessions.get(event.data["source_id"]) == evidence[0]
                and now-event.time <= MAX_SCENE_AGE):
            event.jpeg = jpeg
            event.evidence = None
            self._bound_images()

    def snapshot(self, now):
        self.expire(now)
        return [dict(e.data, has_image=e.jpeg is not None)
                for e in sorted(self.events.values(), key=lambda e: e.time, reverse=True)]

    def image(self, key, now):
        self.expire(now)
        event = self.events.get(key)
        return event.jpeg if event else None
