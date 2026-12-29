"""Group recorded passage activity, independently of the whole-house timeline.

This layer never estimates a destination. Only the route review has access to
the original per-check positives and can award a possible bathroom trip.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise

from .history import millis
from .retention import PHOTO_MS
from .night_checks import INTERRUPTIONS
from .passage import BRIGHT, DIM, MINUTE, MOTION, PERSON

SEPARATE = 12 * MINUTE
BURST = 2 * MINUTE
COMPACT = 5 * MINUTE


@dataclass
class Period:
    bursts: list
    pair: tuple | None
    interrupted: bool

    @property
    def start(self):
        return self.bursts[0][0][0]

    @property
    def end(self):
        return self.bursts[-1][-1][0]

    def sightings(self, *, require_motion=True):
        """Inner person timestamps. Only supported endpoints qualify for route assessment."""
        if not self.pair:
            return None
        sides = []
        for burst in self.pair:
            people = [t for t, e in burst if e["type"] == PERSON]
            if not people or (require_motion and not any(e["type"] in MOTION for _, e in burst)):
                return None
            sides.append(people)
        return sides[0][-1], sides[1][0]


def _pair(bursts):
    # A lone motion after a return stays visible, but cannot turn two
    # corroborated crossings into a third. Never skip an intervening signal.
    core = bursts
    if len(core) == 3 and len(core[-1]) == 1 and core[-1][0][1]["type"] in MOTION:
        core = core[:2]
    if len(core) != 2 or any(b[-1][0] - b[0][0] > COMPACT for b in core):
        return None
    events = [e for b in core for _, e in b]
    if len({e["source_id"] for e in events}) != 1:
        return None
    # Two unrelated singletons (one motion, one detection) are weak support.
    # At least one crossing needs both signals together.
    if not any(any(e["type"] == PERSON for _, e in b) and
               any(e["type"] in MOTION for _, e in b) for b in core):
        return None
    return tuple(core)


def periods(rows, passage, midnight, end, checks):
    """Rows are individual chronological observations, including the evening.

    Group before applying the midnight cutoff. A period already in progress
    at midnight cannot create a second start. No joining across an outage.
    """
    breaks = [(g["start"], g["end"]) for g in checks["gaps"]
              if g["index"] == 2 and g["reason"] in INTERRUPTIONS]
    groups = []
    last = None
    for e in rows:
        if e["room_id"] != passage or e["type"] not in (*MOTION, PERSON):
            continue
        t = millis(e["at"])
        if t >= end:
            continue
        if last is None or t-last >= SEPARATE:
            groups.append([[]])
        elif t-last >= BURST:
            groups[-1].append([])
        groups[-1][-1].append((t, e))
        last = t
    result = []
    for bursts in groups:
        a, b = bursts[0][0][0], bursts[-1][-1][0]
        if a < midnight:
            continue
        interrupted = any(start <= b and stop > a for start, stop in breaks)
        result.append(Period(bursts, None if interrupted else _pair(bursts), interrupted))
    return result


def account(groups, room, clock):
    """Describe the largest separation between paired patterns, without inferring sleep."""
    if not groups:
        return ""
    pairs = [(g.start, g.pair[-1][-1][0]) for g in groups if g.pair]
    if not pairs:
        return f"{room} recorded activity after midnight, but no clear pair of short bursts stood out."

    def describe(part):
        a, b = clock(part[0][0]), clock(part[-1][1])
        count = "one pair" if len(part) == 1 else f"{len(part)} pairs"
        return f"{count} of short bursts from {a} to {b}"

    # Split the sentence only. Never pick a different threshold per night.
    gap, i = max(((right[0]-left[1], i) for i, (left, right) in enumerate(pairwise(pairs), 1)),
                 default=(0, 0))
    detail = describe(pairs)
    if gap >= 60*MINUTE:
        more = len(pairs) - i
        detail = (describe(pairs[:i]) + f", then {more} more "
                  f"from {clock(pairs[i][0])} to {clock(pairs[-1][1])}")
    return f"After midnight, {room} recorded {detail}."


def _examples(items, limit=3):
    """Keep chronological endpoints and a bounded sample between them."""
    if len(items) <= limit:
        return items
    return [items[i * (len(items)-1) // (limit-1)] for i in range(limit)]


def _highlights(rows, other, clock, galleries):
    """Offer a few alternatives to reviewing hundreds of near-identical stills."""
    highlights = []
    sightings, motion, lighting = [], [], []
    for at, event in rows:
        if event["type"] in MOTION:
            motion.append(at)
        if event["room_id"] != other:
            continue
        if event["type"] == PERSON:
            if not sightings or at - sightings[-1][-1][0] >= 15*MINUTE:
                sightings.append([])
            sightings[-1].append((at, event))
        if event["type"] in (DIM, BRIGHT):
            lighting.append((at, event))
    repeated = max(sightings, key=len, default=[])
    if len(repeated) >= 3:
        galleries["sightings"] = _examples(repeated, 5)
        highlights.append(dict(key="sightings", count=len(repeated),
                               start=clock(repeated[0][0]), end=clock(repeated[-1][0])))
    if len(motion) < 2:
        return highlights
    a, b = max(pairwise(motion), key=lambda times: times[1]-times[0])
    reversals = [(dim, bright) for dim, bright in pairwise(lighting)
                 if a < dim[0] < bright[0] < b and bright[0]-dim[0] <= 10_000
                 and dim[1]["type"] == DIM and bright[1]["type"] == BRIGHT
                 and dim[1]["source_id"] == bright[1]["source_id"]]
    if len(reversals) >= 3:
        galleries["lighting"] = [e for pair in _examples(reversals, 2) for e in pair]
        highlights.append(dict(key="lighting", count=len(reversals), start=clock(a), end=clock(b)))
    return highlights


def review(rows, groups, keys, checks, clock, *, available=None, trips=()):
    """Selected morning only. Return observations and separately gated photo references.

    A replay has no way to reconstruct repeated positives from the live check
    buffer. Never infer a usable negative or a bathroom verdict here.
    """
    _, hall, other = keys
    labels = {key: room["label"] for key, room in zip(keys, checks["rooms"])}
    timed = [(millis(e["at"]), e) for e in rows]
    times = [t for t, _ in timed]
    items, galleries = [], {}
    for i, group in enumerate(groups):
        key = f"passage{i}"
        core = group.pair or group.bursts
        first, last = group.start, core[-1][-1][0]
        hits = timed[bisect_left(times, first):bisect_right(times, last)]
        across = [(t, e) for t, e in hits if e["room_id"] == other and e["type"] == PERSON]
        movements = [(t, e) for t, e in hits if e["room_id"] == other and e["type"] in MOTION]
        edges = group.sightings(require_motion=False)
        overlap = [x for x in across if edges and edges[0] <= x[0] <= edges[1]]
        near = []
        if group.pair and not across:
            near = [(t, e) for t, e in timed[bisect_left(times, first-90_000):bisect_right(times, last+90_000)]
                    if e["room_id"] == other and e["type"] == PERSON]
        photos = []
        for burst in _examples(core, 3):
            people = [x for x in burst if x[1]["type"] == PERSON]
            photos.extend(_examples(people or burst, 2))
        photos.extend(_examples(overlap or across or near or movements, 3))
        galleries[key] = sorted(photos, key=lambda x: x[0])
        limited = any(g["start"] <= last and g["end"] > first for g in checks["gaps"])
        items.append(dict(key=key, start=clock(first), end=clock(last), paired=bool(group.pair),
                          trail=clock(group.end) if last != group.end else None,
                          edges=[clock(t) for t in edges] if edges else [],
                          supported=bool(group.sightings()),
                          nearby=clock(near[0][0]) if near else None,
                          interrupted=group.interrupted, limited=limited,
                          bursts=[clock(b[0][0]) for b in core],
                          otherSighting=clock((overlap or across)[0][0]) if across else None,
                          between=bool(overlap), otherMotion=bool(movements)))
    highlights = _highlights(timed, other, clock, galleries)
    detail = dict(room=labels[hall], other=labels[other], items=items, highlights=highlights,
                  account=account(groups, labels[hall], clock))
    if not available:
        return detail, {}
    # The saved decision uses the two closest sightings, sometimes before
    # midnight or inside a longer passage period. Match those clock minutes
    # (including explicit clock-change offsets), not an arbitrary nearby pair.
    minutes = {clock(t): t//MINUTE*MINUTE for t, e in timed
               if e["room_id"] == hall and e["type"] == PERSON}
    for i, (start, end) in enumerate(trips):
        if start not in minutes or end not in minutes:
            continue
        lo, hi = minutes[start], minutes[end]
        if not 0 < hi-lo <= 21*MINUTE:
            continue
        window = timed[bisect_left(times, lo):bisect_left(times, hi+MINUTE)]
        a = [x for x in window if x[0] < lo+MINUTE and x[1]["room_id"] == hall and x[1]["type"] == PERSON]
        b = [x for x in window if x[0] >= hi and x[1]["room_id"] == hall and x[1]["type"] == PERSON]
        other_hits = [x for x in window if a[-1][0] <= x[0] <= b[0][0] and x[1]["room_id"] == other
                      and x[1]["type"] in (PERSON, *MOTION)]
        other_people = [x for x in other_hits if x[1]["type"] == PERSON]
        galleries[f"trip{i}"] = [a[-1], *_examples(other_people or other_hits), b[0]]
    # Checking availability must not open JPEGs or add them to reports.
    allowed = available({event["id"] for gallery in galleries.values() for _, event in gallery})
    stills = {}
    for key, gallery in galleries.items():
        for t, event in gallery:
            if event["id"] in allowed:
                time, suffix = clock(t).split(" ", 1)
                stamp = f"{time}:{t//1000%60:02} {suffix}"
                stills.setdefault(key, []).append(dict(id=event["id"], time=stamp, expiresAt=t + PHOTO_MS,
                    room=labels[event["room_id"]], type=event["type"],
                    otherPerson=event["room_id"] == other and event["type"] == PERSON))
    return detail, stills
