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
from .passage import BRIEF, BRIGHT, DIM, EDGE_MOTION, MINUTE, MOTION, PERSON, Notice, _groups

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


@dataclass
class MotionPair:
    bursts: tuple
    sightings: tuple
    trail: int | None

    @property
    def start(self):
        return self.bursts[0][0][0]

    @property
    def end(self):
        return self.bursts[1][-1][0]


def motion_pairs(rows, passage, midnight, end, checks):
    """Review leads only. Build the rhythm from movement, never from person notices.

    A sighting must be near an actual motion record, on the same source.
    Burst gaps exceed twice the 45 s margin, so a vote cannot serve two sides.
    """
    if not checks:
        return []
    moves = (e for e in rows if e["type"] in MOTION)
    seen = [(millis(e["at"]), e) for e in rows if e["room_id"] == passage and e["type"] == PERSON]
    times = [t for t, _ in seen]
    pairs = []
    for group in periods(moves, passage, midnight, end, checks):
        bursts = group.bursts
        if group.interrupted or len(bursts) not in (2, 3):
            continue
        if len(bursts) == 3 and len(bursts[2]) != 1:
            continue
        if any(b[-1][0] - b[0][0] > COMPACT for b in bursts[:2]):
            continue
        directions = [{e.get("direction") for _, e in b if e.get("direction")} for b in bursts[:2]]
        opposite = ({"left_to_right", "right_to_left"}, {"top_to_bottom", "bottom_to_top"})
        if any(len(side) > 1 for side in directions) or (all(directions) and set.union(*directions) not in opposite):
            continue
        sources = {e["source_id"] for b in bursts for _, e in b}
        if len(sources) != 1:
            continue
        lo = max(midnight, group.start - EDGE_MOTION)
        hi = min(end - 1, group.end + EDGE_MOTION)
        nearby = seen[bisect_left(times, lo):bisect_right(times, hi)]
        if any(e["source_id"] not in sources for _, e in nearby):
            continue

        def supporting(burst):
            stamps = [t for t, _ in burst]
            return [(t, e) for t, e in nearby
                    if bisect_left(stamps, t - EDGE_MOTION) < bisect_right(stamps, t + EDGE_MOTION)]

        left, right = map(supporting, bursts[:2])
        if not (left and right):
            # A single background vote or stray motion cannot carry a side alone.
            if len(left or right) < 2 or len(bursts[1 if left else 0]) < 2:
                continue
        trail = None
        if len(bursts) == 3:
            if not left or not right or supporting(bursts[2]):
                continue
            trail = group.end
        # A supporting sighting just outside the motion window must not
        # straddle a known camera interruption, either.
        first = min(group.start, left[0][0]) if left else group.start
        last = max(group.end, right[-1][0]) if right else group.end
        if any(g["index"] == 2 and g["reason"] in INTERRUPTIONS and
               g["start"] <= last and g["end"] > first for g in checks["gaps"]):
            continue
        pairs.append(MotionPair(tuple(bursts[:2]), (left, right), trail))
    return pairs


def matched_pairs(rows, passage, midnight, end, checks, groups):
    """A combined group starting the previous evening must not resurface as a new start."""
    starts = [g.start for g in groups]
    matched = []
    for pair in motion_pairs(rows, passage, midnight, end, checks):
        index = bisect_right(starts, pair.start) - 1
        if index >= 0 and groups[index].end >= pair.end:
            matched.append((f"passage{index}", pair))
    return matched


def outing_evidence(rows, pairs, keys, clock):
    """Attach motion evidence by containment on the event clock, never by rounded labels.

    The existing groups include both kinds of notice. They can contain multiple
    motion pairs, or start before midnight and be omitted from the review.
    Preserve their item dictionaries verbatim for existing correction keys.
    """
    home, hall, other = keys
    times = [millis(e["at"]) for e in rows]
    patterns, extra = [], {}
    if not pairs:
        return patterns, extra
    # Explain the original duration limit without rerunning the route
    # estimator or assuming that unrecorded checks were negative.
    groups = _groups(Notice(t, hall, PERSON, e["source_id"], None) for t, e in zip(times, rows)
                     if e["room_id"] == hall and e["type"] == PERSON)
    prolonged = {e.when for group in groups if group[-1].when - group[0].when > BRIEF for e in group}
    for key, pair in pairs:
        left, right = pair.bursts
        before, after = pair.sightings
        a, b = left[-1][0], right[0][0]
        # Report sightings inside the motion pause even if they did not
        # split the motion bursts. A motion pause need not be an absence.
        lo, hi = bisect_right(times, a), bisect_left(times, b)
        pause = {}
        for j in range(lo, hi):
            e = rows[j]
            room = e["room_id"]
            if room not in keys or e["type"] != PERSON:
                continue
            t = times[j]
            if room == hall and (t-a <= EDGE_MOTION or b-t <= EDGE_MOTION):
                continue
            # Prefer a representative interior sighting to one at the edge.
            if room not in pause or abs(2*t-a-b) < abs(2*pause[room][0]-a-b):
                pause[room] = (t, e)
        extra.setdefault(key, []).extend(pause.values())
        stamps = {room: clock(t) for room, (t, _) in pause.items()}
        votes = [before[-1][0] if before else None, after[0][0] if after else None]
        motion = [[clock(side[0][0]), clock(side[-1][0])] for side in pair.bursts]
        patterns.append(dict(key=key, motion=motion, prolonged=any(t in prolonged for t in votes),
                             sightings=[clock(t) if t is not None else None for t in votes],
                             inPassage=stamps.get(hall), atOrigin=stamps.get(home),
                             elsewhere=stamps.get(other), trail=clock(pair.trail) if pair.trail else None))
    return patterns, extra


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


def review(rows, groups, keys, checks, clock, *, available=None, trips=(), pairs=None):
    """Selected morning only. Return observations and separately gated photo references.

    A replay has no way to reconstruct repeated positives from the live check
    buffer. Never infer a usable negative or a bathroom verdict here.
    """
    _, hall, other = keys
    labels = {key: room["label"] for key, room in zip(keys, checks["rooms"])}
    timed = [(millis(e["at"]), e) for e in rows]
    times = [t for t, _ in timed]
    patterns, extra = outing_evidence(rows, pairs or (), keys, clock)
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
        # Keep a bounded example for a conflicting room or an interior
        # sighting. Normal photo grants and expiry still apply below.
        for t, event in _examples(extra.get(key, [])):
            if all(photo is not event for _, photo in photos):
                photos.append((t, event))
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
    if pairs is not None:
        detail["patterns"] = patterns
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

MORNING_FINISH = 2 * MINUTE
MORNING_LIMIT = 105 * MINUTE


def morning_review(rows, keys, labels, start, until, clock, *, observed_end=None, available=None, has_events=True):
    """Observed 07:00-08:45 passage sequences, separate from the overnight night.

    Camera checks stop at 07:00, so an overnight-style possible estimate is never
    produced. Ownership follows the first burst of a sequence: a sequence that
    starts before 07:00 belongs to the overnight window and appears only as
    boundary context. Events at 08:45 are excluded.
    """
    passage = keys[1]
    groups = []
    last = None
    for e in rows:
        if e["room_id"] != passage or e["type"] not in (*MOTION, PERSON):
            continue
        t = millis(e["at"])
        if t >= until:
            continue
        if last is None or t - last >= SEPARATE:
            groups.append([[]])
        elif t - last >= BURST:
            groups[-1].append([])
        groups[-1][-1].append((t, e))
        last = t
    boundary, periods_list, pairs = [], [], []
    for bursts in groups:
        a, b = bursts[0][0][0], bursts[-1][-1][0]
        if b < start:
            continue
        if a < start:
            boundary.append(dict(
                start=clock(a), end=clock(b), paired=bool(_pair(bursts)),
                bursts=[clock(burst[0][0]) for burst in bursts],
                note="Started before 7:00 AM and crosses the boundary. It belongs to the overnight "
                     "window; overnight totals are unchanged and it is not a new morning lead."))
            continue
        group = Period(bursts, _pair(bursts), False)
        periods_list.append(group)
        if group.pair:
            index = len(periods_list) - 1
            key = f"morning-passage{index}"
            sides = tuple([x for x in burst if x[1]["type"] == PERSON] for burst in group.pair)
            trail = group.end if group.end != group.pair[-1][-1][0] else None
            pairs.append((key, MotionPair(tuple(group.pair), sides, trail)))
    checks = dict(rooms=[dict(label=label) for label in labels], gaps=[])
    window_rows = [e for e in rows if start <= millis(e["at"]) < until]
    detail, stills = review(window_rows, periods_list, keys, checks, clock, available=available, pairs=pairs)
    other = detail["other"]
    remap = {f"passage{i}": f"morning-passage{i}" for i in range(len(periods_list))}
    remap.update(sightings="morning-sightings", lighting="morning-lighting")
    counts = dict(observedPairs=0, review=0, excluded=0, unresolved=0)
    for i, item in enumerate(detail["items"]):
        group = periods_list[i]
        key = remap[item["key"]]
        item["key"] = key
        item["window"] = "morning"
        item["limited"] = True  # No saved camera checks exist in this window.
        unfinished = group.pair is None and group.end >= until - MORNING_FINISH
        item["unfinished"] = unfinished
        contrary = bool(item["between"])
        item["contrary"] = contrary
        if contrary:
            status = "Excluded"
            reason = f"{other} recorded a person between the closest sightings."
        elif group.pair and item["supported"]:
            status = "Review"
            reason = ("Two passage bursts have nearby person detections. Camera checks are unavailable "
                      "after 7:00 AM, so a possible trip cannot be estimated.")
        elif unfinished:
            status = "Unresolved"
            reason = f"Activity at {clock(group.end)} is unresolved before the 8:45 AM cutoff."
        elif group.pair:
            status = "Unresolved"
            reason = "Person evidence was incomplete at one or both ends of the sequence."
        else:
            status = "Unresolved"
            reason = "The passage activity did not form two supported bursts."
        item["status"], item["reason"] = status, reason
        if status == "Excluded":
            counts["excluded"] += 1
        elif status == "Review":
            counts["review"] += 1
            counts["observedPairs"] += 1
        else:
            counts["unresolved"] += 1
        if item["paired"]:
            counts["observedPairs"] += 1 if status != "Review" else 0
    detail["items"] = detail["items"]
    detail["highlights"] = [dict(h, key=remap[h["key"]]) for h in detail["highlights"]]
    stills = {remap.get(key, key): value for key, value in stills.items()}
    if detail["items"]:
        detail["account"] = (f"{detail['room']} recorded {len(detail['items'])} passage "
                             f"sequence{'s' if len(detail['items']) != 1 else ''} after 7:00 AM.")
    else:
        detail["account"] = "No passage sequence was observed after 7:00 AM in the available records."
    detail["boundary"] = boundary
    detail["counts"] = counts
    detail["coverage"] = ("Camera checks stopped at 7:00 AM. Coverage for this window is unavailable, "
                          "so a possible trip count cannot be estimated.")
    detail["observedEnd"] = clock(observed_end if observed_end is not None else until)
    detail["partial"] = observed_end is not None and observed_end < until
    if not has_events:
        detail["state"] = "empty"
        detail["note"] = "No records were available in this window. Activity is unknown."
    else:
        detail["state"] = "partial" if detail["partial"] else "records"
        detail["note"] = ("This is a partial morning through " + detail["observedEnd"] + ". "
                          "Camera checks are unavailable, so an observed count is not a measured zero."
                          if detail["partial"] else detail["coverage"])
        if not detail["items"]:
            detail["note"] += (" No passage sequence was observed in the available records; "
                               "this is not a measured zero.")
    return detail, stills, pairs
