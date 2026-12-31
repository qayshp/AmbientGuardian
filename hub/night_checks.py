"""Short-lived, scheduled camera checks for the opt-in morning review.

One slot per source per hub round. No new requests or disk journal. RoomState
owns the lock. Take a shallow snapshot there and do all reporting outside it.
"""
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
import re

from .history import millis
from .passage import EDGE_MOTION, MINUTE, MOTION, PERSON, _label

HORIZON = 12 * 60 * MINUTE
# Guardrails for this two-second pilot, not calibrated coverage estimates.
MIN_RESULTS = 15
MAX_BREAK = 10_000
SCENE_ONLY = "Scene replies only. Person detection unavailable."
LIMITED_PERSON = "Limited person checks."
UNMEASURED = "No checks measured."
NO_REPLY = "No usable person checks or scene replies."
OFF_SCHEDULE = "Incomplete sampling schedule."
NEW_SESSION = "Camera session or timing changed."
NO_SCENE = "Person checks available. No scene replies."
NO_SCENE_LIMITED = "Limited person checks. No scene replies."
INTERRUPTIONS = {UNMEASURED, NO_REPLY, OFF_SCHEDULE, NEW_SESSION, NO_SCENE, NO_SCENE_LIMITED}


@dataclass(frozen=True, slots=True)
class Point:
    slot: int
    person: bool = False
    scene: bool = False
    positive: int | None = None
    changed: bool = False


class NightChecks:
    def __init__(self):
        self.clear()

    def clear(self):
        self.points = {}
        self.sessions = {}
        self.anchor = None
        self.collecting = False

    def begin(self, settings, now, wall):
        # Invalidate on a wall-clock correction. A scheduler stall leaves holes.
        if self.anchor:
            mono, utc = self.anchor
            if now <= mono or wall <= utc or abs((wall - utc) - (now - mono)) > 1:
                self.clear()
        self.anchor = now, wall
        hour = datetime.fromtimestamp(wall).hour
        self.collecting = hour >= 22 or hour < 7
        if not self.collecting:
            # Keep the last night briefly for the automatic writer to retry.
            if hour >= 9:
                self.clear()
            return
        slot = int(wall * 1000)
        for key, item in settings.items():
            if item["enabled"]:
                series = self.points.setdefault(key, deque(maxlen=24_000))
                while series and series[0].slot <= slot - HORIZON:
                    series.popleft()
                # Missed, busy and deferred slots cannot contribute a result.
                series.append(Point(slot))

    def settle(self, key, reading, scene, cursor, wall):
        if not self.collecting or reading.status == "unknown" and scene is not True:
            return
        series = self.points[key]
        slot = series[-1].slot
        session = (cursor[0], cursor[3])
        changed = self.sessions.get(key, session) != session
        self.sessions[key] = session
        # Match the event clock, including repeated positives suppressed by
        # the timeline. Never use positive onsets alone to certify an absence.
        positive = int((wall - reading.age) * 1000) if reading.status == "positive" else None
        series[-1] = Point(slot, reading.status in ("positive", "negative"), scene is True, positive, changed)

    def snapshot(self, settings, start, end):
        by_room = {}
        for key, item in settings.items():
            if item["enabled"]:
                room = item["room"]
                # Do not pool devices or silently pick one when placement is ambiguous.
                by_room[room] = None if room in by_room else tuple(
                    p for p in self.points.get(key, ()) if start <= p.slot < end)
        return by_room


def _long_break(times, start, end):
    return any(b - a > MAX_BREAK for a, b in pairwise([start, *times, end]))


def _quality(points, minute, previous):
    if not points:
        return UNMEASURED
    if any(p.changed for p in points):
        return NEW_SESSION
    def sparse(times, field):
        if _long_break(times, minute, minute + MINUTE):
            return True
        # A short loss can straddle a minute boundary and evade both
        # per-minute tests. Flag the resuming minute when that happens.
        last = next((p.slot for p in reversed(previous) if field is None or getattr(p, field)), None)
        return last is not None and minute - last <= MAX_BREAK and times[0] - last > MAX_BREAK

    if (len(points) < 24 or (not previous and points[0].slot > minute + 2000)
            or sparse([p.slot for p in points], None)):
        return OFF_SCHEDULE
    person = [p.slot for p in points if p.person]
    scene = [p.slot for p in points if p.scene]
    # Zero scene replies are a missing capability, even when person checks are
    # also limited. Keep them out of the tolerated combined sparse warning.
    if not scene:
        if not person:
            return NO_REPLY
        limited_person = len(person) < MIN_RESULTS or sparse(person, "person")
        return NO_SCENE_LIMITED if limited_person else NO_SCENE
    good_scene = len(scene) >= MIN_RESULTS and not sparse(scene, "scene")
    if not person:
        return SCENE_ONLY if good_scene else "Few scene replies and no usable person checks."
    if len(person) < MIN_RESULTS or sparse(person, "person"):
        return LIMITED_PERSON if good_scene else "Limited person and scene checks."
    if not good_scene:
        return "Limited scene replies."
    return ""


def _blocks(points, index, start, end):
    buckets = {}
    for p in points:
        buckets.setdefault(p.slot // MINUTE * MINUTE, []).append(p)
    gaps = []
    for minute in range(start, end, MINUTE):
        reason = _quality(buckets.get(minute, []), minute, buckets.get(minute - MINUTE, []))
        if not reason:
            continue
        if gaps and gaps[-1]["end"] == minute and gaps[-1]["reason"] == reason:
            gaps[-1]["end"] += MINUTE
        else:
            gaps.append(dict(index=index, start=minute, end=minute + MINUTE, reason=reason))
    return gaps


def camera_checks(route, rooms, aliases, series, start, end):
    """Assess each active route room separately, even on a night without pairs."""
    keys = [aliases.get(k, k) for k in (route.origin, route.passage, route.other_room)]
    if (len(set(keys)) != 3 or any(k not in rooms for k in keys)
            or start < route.since_ms or start % MINUTE or end % MINUTE):
        return None
    labels = [_label(rooms[k]) for k in keys]
    totals, gaps = [], []
    for i, key in enumerate(keys, 1):
        points = series.get(key) or ()
        totals.append(dict(label=labels[i-1], total=len(points), person=sum(p.person for p in points),
                           scene=sum(p.scene for p in points)))
        gaps.extend(_blocks(points, i, start, end))
    return tuple(keys), dict(rooms=totals, gaps=gaps, other=labels[2], outcomes=[])


def saved_checks(copy, start, end, zone):
    """Read only the minute warnings actually written by morning._check_lines."""
    if not copy or "\nCamera checks | Hub local time\n" not in copy:
        return None
    section = copy.split("\nCamera checks | Hub local time\n", 1)[1]
    rooms, gaps, stamps = [], [], {}
    for ms in range(start, end + 1, MINUTE):
        dt = datetime.fromtimestamp(ms / 1000, zone)
        if zone is None:
            dt = dt.astimezone()
        stamps[dt.strftime("%H:%M %z")] = ms
        # Never resolve an ambiguous repeated hour to the second occurrence.
        local = dt.strftime("%H:%M")
        stamps[local] = None if local in stamps else ms
    for line in section.splitlines():
        if line.startswith("Room "):
            rooms.append(dict(label=line.split(" | ", 3)[-1]))
        elif line.startswith("Gap | "):
            match = re.fullmatch(r"Gap \| ([123]) \| ([^|]+) to ([^|]+) \| (.+)", line)
            if not match:
                raise ValueError("Unknown camera warning")
            index, first, last, why = match.groups()
            a, b = stamps.get(first), stamps.get(last)
            if a is None or b is None or a >= b:
                raise ValueError("Unknown camera interval")
            gaps.append(dict(index=int(index), start=a, end=b, reason=why))
        else:
            break
    return dict(rooms=rooms, gaps=gaps)


def review_checks(report, review, route, rooms, aliases, series, start, end):
    """Original v1 comparison for reproducing earlier reports."""
    snapshot = camera_checks(route, rooms, aliases, series, start, end)
    if not snapshot:
        return None
    keys, checks = snapshot
    origin, passage, other = keys
    labels = [r["label"] for r in checks["rooms"]]
    totals, gaps = checks["rooms"], checks["gaps"]
    # Positive evidence wins even during a gap. Keep the inclusive inner
    # interval separate from an approach to, or return from, another room.
    signals = [(millis(e["at"]), e["room_id"], e["type"]) for e in report["events"]
               if e["type"] in (PERSON, *MOTION)]
    for key in keys:
        signals.extend((p.positive, key, PERSON) for p in series.get(key) or () if p.positive is not None)
    signals.sort()
    times = [s[0] for s in signals]

    def classify(pair):
        a, b = pair["first"][1], pair["second"][0]
        inside = signals[bisect_left(times, a):bisect_right(times, b)]
        if any(room == other and kind == PERSON for _, room, kind in inside):
            return "Excluded", f"{labels[2]} recorded a person between sightings."
        if any(room == other and kind in MOTION for _, room, kind in inside):
            return "Unresolved", f"{labels[2]} recorded motion. Its cause is unknown."
        if any(room == origin and kind == PERSON or
               room == passage and kind == PERSON and a + EDGE_MOTION < t < b - EDGE_MOTION
               for t, room, kind in inside):
            return "Unresolved", "Additional person checks conflict with a return through the passage."
        if any(room not in keys for _, room, _ in inside):
            return "Unresolved", "Another room also recorded activity."
        # Timestamped blocks must span the pair. Require a whole measured
        # minute strictly inside it, not a positive total from elsewhere.
        weaker = set()
        for gap in gaps:
            if gap["start"] >= b or gap["end"] <= a:
                continue
            i = gap["index"]
            if i == 3 or gap["reason"] not in (LIMITED_PERSON, SCENE_ONLY):
                return "Unresolved", f'{labels[i-1]} · {gap["reason"]}'
            weaker.add(i)
        checks = [p.slot for p in series[other] if p.person and a < p.slot < b]
        if ((a + MINUTE - 1) // MINUTE * MINUTE + MINUTE > b or _long_break(checks, a, b)):
            return "Unresolved", f"Too few comparable person checks in {labels[2]} between sightings."
        note = (f"{labels[2]} had {len(checks)} usable person checks and no person or motion "
                "recorded between the closest sightings. A crossing could have been missed.")
        if weaker:
            note += " Limited person checks in " + " and ".join(labels[i-1] for i in sorted(weaker)) + "."
        return "Possible", note

    outcomes = [dict(status=status, note=note)
                for status, note in map(classify, review.get("pairs", ()))]
    return dict(rooms=totals, gaps=gaps, other=labels[2], outcomes=outcomes)
