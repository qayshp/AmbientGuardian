"""Bounded camera events for paired dashboard viewers. Caller serializes access."""
from dataclasses import dataclass
from datetime import datetime, timezone
from bisect import bisect_right
from heapq import merge
from itertools import groupby
from operator import itemgetter
import re
import secrets
import sqlite3
import time

from .history import PAGE_SIZE, History, PageCursor, consent_map, iso, millis, photo_cutoff
from .retention import DAYS, DAY_MS, anniversary_cutoff, cutoff


TTL = 15 * 60
MAX_EVENTS = 100
MAX_IMAGE_BYTES = 16 * 1024 * 1024
MAX_SCENE_AGE = 10.
SIGHTING_GAP_MS = 120_000
MAX_WINDOW_EVENTS = 50_000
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
    archived: bool = False


class WindowTooLarge(ValueError):
    """An activity report must never silently omit events."""


class Timeline:
    def __init__(self, sources, now, history_path=None, *, confirmed_removals=(), expected_archive=None):
        self.events = {}
        self.since = dict.fromkeys(sources, now)
        self.sessions = {}
        self.last_event_id = {}
        self.person = {}
        self.history_path = history_path
        self.archive = None
        self.cursor = PageCursor(secrets.token_bytes(32))
        self.allowed = {s for s, setting in sources.items() if setting["enabled"] and setting.get("event_images")}
        self.pending_purge = set()
        self.problem = None
        self.unsaved_dropped = 0
        self.retry_at = now
        # Validate once before exposing archive contents. Runtime I/O failures
        # still use the bounded queue and retry path below.
        if history_path is not None:
            decisions = consent_map([dict(item, id=name) for name, item in sources.items()])
            self.archive = History(history_path, decisions=decisions, confirmed_removals=confirmed_removals,
                                   expected_archive=expected_archive)
            self.cursor = self.archive.cursor

    def _maintenance(self, now):
        if self.history_path is None or now < self.retry_at:
            return
        self.retry_at = now + 30
        try:
            for source in self.pending_purge:
                self.archive.purge(source)
            self.pending_purge.clear()
            self.archive.prune()
            pending = [event for event in self.events.values() if not event.archived]
            for event in pending[:4]:
                self._write(event)
            self.problem = None if len(pending) <= 4 else "Recent events are waiting to be saved."
        except (OSError, sqlite3.Error):
            self.problem = "Local history storage is unavailable. Recent activity may only be in memory."

    def _write(self, event):
        self.archive.import_event(event.data, event.jpeg)
        event.archived = True
        event.jpeg = None

    def health(self, as_of=None):
        pressure = bool(self.archive and (self.archive.evicted_images or self.archive.evicted_events or
                                          self.archive.skipped_images))
        message = self.problem
        if message is None and self.unsaved_dropped:
            message = "Some events expired from memory before local storage recovered."
        if message is None and pressure:
            message = "Storage pressure limited saved history or stills."
        health = dict(persistent=self.history_path is not None, retention_days=DAYS if self.history_path else None,
                      status="degraded" if message else "ok", message=message, unsaved_dropped=self.unsaved_dropped)
        if self.archive:
            health["photo_retention_days"] = DAYS
            since = self.archive.annual_since
            if since is not None:
                now = int(time.time() * 1000) if as_of is None else as_of
                # Keep the day hint for older readers. Use the exact boundary
                # for leap days and for the first year after conversion.
                health.update(event_retention="calendar_year", event_cutoff_ms=cutoff(now, since), as_of_ms=now,
                              retention_days=(now - anniversary_cutoff(now) + DAY_MS - 1) // DAY_MS)
        return health

    def close(self):
        if self.archive:
            self.archive.close()

    def prepare_settings(self, settings):
        if self.history_path is None:
            return
        for source, item in settings.items():
            enabling = item["enabled"] and item["event_images"] and source not in self.allowed
            if not enabling or source not in self.pending_purge:
                continue
            try:
                self.archive.purge(source)
                self.pending_purge.discard(source)
            except (sqlite3.Error, OSError) as error:
                self.problem = "Previous image removal must finish before new stills can be enabled."
                raise OSError(self.problem) from error

    def reconfigure(self, source, now, purge, reset_person):
        self.since[source] = now
        if reset_person:
            self.person.pop(source, None)
        if purge:
            self.allowed.discard(source)
            if self.history_path is not None:
                self.pending_purge.add(source)
            if self.archive:
                try:
                    self.archive.purge(source)
                    self.pending_purge.discard(source)
                except (sqlite3.Error, OSError):
                    self.problem = "Source images are hidden. Their removal from local storage is pending."
        else:
            self.allowed.add(source)
        for event in self.events.values():
            if event.data["source_id"] == source:
                event.evidence = None
                if purge:
                    event.jpeg = None

    def expire(self, now):
        expired = photo_cutoff() if self.archive else None
        for key, event in list(self.events.items()):
            if now - event.time >= TTL:
                self._forget(key)
            elif expired is not None and millis(event.data["at"]) <= expired:
                event.jpeg = event.evidence = None
        self._maintenance(now)

    def _forget(self, key):
        event = self.events.pop(key)
        if self.history_path is not None and not event.archived:
            self.unsaved_dropped += 1

    def _add(self, source, setting, kind, direction, when, wall, jpeg, evidence=None):
        key = secrets.token_hex(12)
        at = datetime.fromtimestamp(wall, timezone.utc).isoformat(timespec="milliseconds")
        data = dict(id=key, type=kind, at=at, source_id=source, label=setting["label"],
                    room=setting["room"], direction=direction)
        self.events[key] = Event(when, data, jpeg if setting["event_images"] else None,
                                 evidence if setting["event_images"] and jpeg is None else None)
        if self.archive:
            try:
                self._write(self.events[key])
            except (sqlite3.Error, OSError):
                self.problem = "An event could not be saved to local history."
        if len(self.events) > MAX_EVENTS:
            self._forget(min(self.events, key=lambda k: self.events[k].time))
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
                and now-event.time <= MAX_SCENE_AGE
                and (not self.archive or millis(event.data["at"]) > photo_cutoff())):
            event.jpeg = jpeg
            event.evidence = None
            if self.archive and event.archived:
                try:
                    self.archive.attach(key, jpeg)
                    event.jpeg = None
                except (sqlite3.Error, OSError):
                    self.problem = "An event image could not be saved to local history."
                    event.archived = False
            self._bound_images()

    def snapshot(self, now):
        return self.page(now, include_rooms=False)["events"]

    def window(self, now, start_ms, end_ms):
        """Snapshot retained metadata in [start, end) without running storage maintenance."""
        cutoff = start_ms - 1
        rows = {}
        if self.archive:
            # records() excludes its lower bound. An empty ID sorts before
            # every real ID so the upper millisecond is excluded in full.
            cutoff = max(cutoff, self.archive.cutoff())
            for ms, key, kind, source, label, room, direction, _, _ in self.archive.records(
                    cutoff, (end_ms, ""), None, None, limit=MAX_WINDOW_EVENTS + 1, check_images=False):
                rows[key] = ms, kind, source, label, room, direction
        for key, event in self.events.items():
            if event.archived or now - event.time >= TTL:
                continue
            data = event.data
            ms = millis(data["at"])
            if cutoff < ms < end_ms:
                rows[key] = ms, data["type"], data["source_id"], data["label"], data["room"], data["direction"]
        if len(rows) > MAX_WINDOW_EVENTS:
            raise WindowTooLarge
        # Format and sort the detached rows after releasing the observation lock.
        return (dict(id=key, at=iso(ms), type=kind, source_id=source, label=label, room=room, direction=direction)
                for key, (ms, kind, source, label, room, direction) in rows.items())

    def page(self, now, before=None, room=None, kind=None, *, include_rooms=True, grouped=False, room_aliases=None,
             until=None):
        self.expire(now)
        boundary = self.cursor.parse(before, room, kind, grouped=grouped, until=until)
        aliases = room_aliases or {}
        room_ids = None
        if room is not None:
            canonical = aliases.get(room, room)
            room_ids = {key for key, target in aliases.items() if target == canonical}
            room_ids.add(canonical)
        if grouped:
            try:
                return self._sighting_page(self.archive, boundary, room, room_ids, kind, aliases)
            except (sqlite3.Error, OSError):
                self.problem = "Local event history could not be read."
                return self._sighting_page(None, boundary, room, room_ids, kind, aliases)
        rows, rooms, more = {}, set(), False
        if self.archive:
            try:
                page = self.archive.page(before, room, kind, include_rooms=include_rooms, room_ids=room_ids, until=until)
                rows = {e["id"]:e for e in page["events"]}
                rooms.update(page["rooms"])
                more = bool(page["next_cursor"])
            except (sqlite3.Error, OSError):
                self.problem = "Local event history could not be read."
        for event in self.events.values():
            if event.archived:
                continue
            data = event.data
            if self.archive and millis(data["at"]) <= self.archive.cutoff():
                continue
            rooms.add(data["room"])
            if (room_ids is None or data["room"] in room_ids) and (kind is None or data["type"] == kind):
                if boundary is None or (millis(data["at"]),data["id"]) < boundary:
                    rows[data["id"]] = dict(data, has_image=event.jpeg is not None)
        result = sorted(rows.values(), key=lambda e:(e["at"],e["id"]), reverse=True)
        for item in result:
            if item["source_id"] not in self.allowed or item["source_id"] in self.pending_purge:
                item["has_image"] = False
        more = more or len(result) > PAGE_SIZE
        result = result[:PAGE_SIZE]
        token = self.cursor.make(millis(result[-1]["at"]),result[-1]["id"], room, kind) if result and more else None
        return dict(events=result, rooms=sorted(rooms) if include_rooms else [], next_cursor=token)

    def _sighting_page(self, archive, boundary, room, room_ids, kind, aliases):
        cutoff = self.archive.cutoff() if self.archive else None
        rooms = set(archive.rooms_since(cutoff)) if archive else set()
        recent, hidden = {}, []
        for event in self.events.values():
            if archive and event.archived:
                continue
            data = event.data
            order = (millis(data["at"]), data["id"])
            if cutoff is not None and order[0] <= cutoff:
                continue
            rooms.add(data["room"])
            if boundary is not None and order >= boundary:
                continue
            if (room_ids is None or data["room"] in room_ids) and (kind is None or kind == data["type"]):
                recent[order] = (*order, data["type"], data["source_id"], data["label"], data["room"],
                                 data["direction"], event.jpeg is not None, None)
            else:
                hidden.append(order)
        hidden.sort()
        records = archive.records(cutoff, boundary, room_ids, kind, check_neighbors=True) if archive else ()
        if recent:
            records = self._merge_recent(records, recent)

        filtered = room_ids is not None or kind is not None
        def interrupted(older, newer, archive_neighbor):
            index = bisect_right(hidden, older)
            if index < len(hidden) and hidden[index] < newer:
                return True
            if archive and (older in recent or newer in recent):
                return archive.has_event_between(older, newer)
            return archive and archive_neighbor != newer[1]

        allowed = self.allowed - self.pending_purge
        groups = []
        oldest = None
        token = None
        group_room = None
        for ms, key, event_type, source, label, room_name, direction, image, neighbor in records:
            order = (ms, key)
            group = groups[-1] if groups else None
            canonical = aliases.get(room_name, room_name)
            if (group and group["type"] == event_type == "person_detected"
                    and group["source_id"] == source and group_room == canonical
                    and oldest[0] - ms <= SIGHTING_GAP_MS
                    and (not filtered or not interrupted(order, oldest, neighbor))):
                group["count"] += 1
                group["first_at"] = ms
            else:
                if len(groups) == PAGE_SIZE:
                    token = self.cursor.make(*oldest, room, kind, grouped=True)
                    break
                group = dict(id=key, at=iso(ms), type=event_type, source_id=source, label=label, room=room_name,
                             direction=direction, count=1, first_at=ms, has_image=False, image_id=None, image_at=None)
                groups.append(group)
                group_room = canonical
            if image and source in allowed and not group["has_image"]:
                group.update(has_image=True, image_id=key, image_at=iso(ms))
            oldest = order
        # A long sighting can span thousands of reports. Format only the displayed endpoints.
        for group in groups:
            group["first_at"] = iso(group["first_at"])
        return dict(events=groups, rooms=sorted(rooms), next_cursor=token)

    @staticmethod
    def _merge_recent(stored, recent):
        order = itemgetter(0, 1)
        records = merge(sorted(recent.values(), key=order, reverse=True), stored, key=order, reverse=True)
        for _, copies in groupby(records, key=order):
            # A failed still write can leave one observation in both memory and SQLite.
            first = next(copies)
            if not first[7] and any(row[7] for row in copies):
                first = (*first[:7], True, first[8])
            yield first

    def available_images(self, keys):
        # Saved reports only link to retained evidence, never a transient preview.
        if self.archive and len(keys) <= 512:
            try:
                return self.archive.available_images(keys, self.allowed - self.pending_purge)
            except (sqlite3.Error, OSError):
                pass  # Optional metadata. The report must remain readable.
        return set()

    def image(self, key, now):
        self.expire(now)
        event = self.events.get(key)
        allowed = self.allowed-self.pending_purge
        if (event and event.jpeg is not None and event.data["source_id"] in allowed and
                (self.archive is None or millis(event.data["at"]) > photo_cutoff())):
            return event.jpeg
        if self.archive:
            try:
                return self.archive.image(key, allowed)
            except (sqlite3.Error, OSError):
                self.problem = "A local event image could not be read."
        return None
