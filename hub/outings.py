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
from .passage import (BRIEF, BRIGHT, DIM, EDGE_MOTION, MAX_GAP, MIN_GAP, MINUTE, MOTION,
                      PERSON, Notice, _groups)

SEPARATE = 12 * MINUTE
BURST = 2 * MINUTE
COMPACT = 5 * MINUTE
EVIDENCE_MARGIN = 90_000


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


def _supporting(burst, nearby):
    stamps = [t for t, _ in burst]
    return [(t, e) for t, e in nearby
            if bisect_left(stamps, t - EDGE_MOTION) < bisect_right(stamps, t + EDGE_MOTION)]


def _motion_analysis(rows, passage, midnight, end, checks):
    """Return every two-or-more-burst motion candidate and its accepted pairs.

    Diagnostics keep rejected candidates for explanation; accepted pairs keep
    the exact order and rules of motion_pairs.
    """
    if not checks:
        return [], []
    moves = (e for e in rows if e["type"] in MOTION)
    seen = [(millis(e["at"]), e) for e in rows if e["room_id"] == passage and e["type"] == PERSON]
    times = [t for t, _ in seen]
    records, pairs = [], []
    for group in periods(moves, passage, midnight, end, checks):
        bursts = group.bursts
        if len(bursts) < 2:
            continue
        rec = dict(index=len(records), start=group.start, end=group.end, bursts=bursts,
                   left=[], right=[], nearby=[], reasons=[], pair=None, group=None)
        rec["pause"] = dict(start=bursts[0][-1][0], end=bursts[1][0][0],
                            durationMs=bursts[1][0][0] - bursts[0][-1][0])
        lo = max(midnight, group.start - EDGE_MOTION)
        hi = min(end - 1, group.end + EDGE_MOTION)
        nearby = seen[bisect_left(times, lo):bisect_right(times, hi)]
        left = _supporting(bursts[0], nearby)
        right = _supporting(bursts[1], nearby)
        rec.update(left=left, right=right, nearby=nearby)

        def fail(code, **detail):
            if not rec["reasons"]:
                rec["reasons"].append(dict(code=code, **detail))

        if group.interrupted:
            fail("interrupted", breaks=[(a, b) for a, b, reason in
                                        [(g["start"], g["end"], g["reason"]) for g in checks["gaps"]
                                         if g["index"] == 2 and g["reason"] in INTERRUPTIONS]
                                        if a <= group.end and b > group.start])
        elif len(bursts) not in (2, 3):
            fail("bursts", count=len(bursts))
        elif len(bursts) == 3 and len(bursts[2]) != 1:
            fail("trailing_burst", count=len(bursts[2]), start=bursts[2][0][0], end=bursts[2][-1][0])
        elif any(b[-1][0] - b[0][0] > COMPACT for b in bursts[:2]):
            i = next(i for i, b in enumerate(bursts[:2]) if b[-1][0] - b[0][0] > COMPACT)
            fail("burst_duration", side=i, start=bursts[i][0][0], end=bursts[i][-1][0],
                 durationMs=bursts[i][-1][0] - bursts[i][0][0], limitMs=COMPACT)
        else:
            directions = [{e.get("direction") for _, e in b if e.get("direction")} for b in bursts[:2]]
            opposite = ({"left_to_right", "right_to_left"}, {"top_to_bottom", "bottom_to_top"})
            sources = {e["source_id"] for b in bursts for _, e in b}
            if any(len(side) > 1 for side in directions) or (all(directions) and set.union(*directions) not in opposite):
                fail("directions")
            elif len(sources) != 1:
                fail("source")
            elif any(e["source_id"] not in sources for _, e in nearby):
                fail("nearby_source")
            elif not (left and right):
                if len(left or right) < 2 or len(bursts[1 if left else 0]) < 2:
                    fail("sightings", sides=[bool(left), bool(right)],
                         leftCount=len(left), rightCount=len(right))
        if not rec["reasons"] and len(bursts) == 3:
            if not left or not right or _supporting(bursts[2], nearby):
                fail("trail", time=group.end)
        if not rec["reasons"]:
            first = min(group.start, left[0][0]) if left else group.start
            last = max(group.end, right[-1][0]) if right else group.end
            gaps = [(g["start"], g["end"]) for g in checks["gaps"]
                    if g["index"] == 2 and g["reason"] in INTERRUPTIONS
                    and g["start"] <= last and g["end"] > first]
            if gaps:
                fail("interrupted_sightings", breaks=gaps)
        if not rec["reasons"]:
            trail = group.end if len(bursts) == 3 else None
            rec["pair"] = MotionPair(tuple(bursts[:2]), (left, right), trail)
            pairs.append(rec["pair"])
        records.append(rec)
    return records, pairs


def motion_pairs(rows, passage, midnight, end, checks):
    """Review leads only. Build the rhythm from movement, never from person notices.

    A sighting must be near an actual motion record, on the same source.
    Burst gaps exceed twice the 45 s margin, so a vote cannot serve two sides.
    """
    if not checks:
        return []
    return _motion_analysis(rows, passage, midnight, end, checks)[1]


def matched_pairs(rows, passage, midnight, end, checks, groups):
    """A combined group starting the previous evening must not resurface as a new start."""
    starts = [g.start for g in groups]
    matched = []
    for pair in motion_pairs(rows, passage, midnight, end, checks):
        index = bisect_right(starts, pair.start) - 1
        if index >= 0 and groups[index].end >= pair.end:
            matched.append((f"passage{index}", pair))
    return matched


def _evidence_item(t, event, role, pause, clock):
    return dict(role=role, kind="person" if event["type"] == PERSON else "motion",
                time=clock(t), inPause=pause[0] <= t <= pause[1])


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
    group_starts = [group[0].when for group in groups]
    prolonged = {e.when for group in groups if group[-1].when - group[0].when > BRIEF for e in group}
    roles = {home: "origin", hall: "passage", other: "other"}

    def person_group(t):
        if t is None:
            return None
        i = bisect_right(group_starts, t) - 1
        if i >= 0 and t <= groups[i][-1].when:
            return groups[i]
        return None

    def end_detail(t):
        if t is None:
            return None
        group = person_group(t)
        span = group[-1].when - group[0].when if group else None
        return dict(time=clock(t),
                    groupStart=clock(group[0].when) if group else None,
                    groupEnd=clock(group[-1].when) if group else None,
                    durationMs=span, limitMs=BRIEF,
                    withinLimit=span <= BRIEF if span is not None else None)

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
        pause_bounds = (a, b)
        interval_start = votes[0] if votes[0] is not None else a
        interval_end = votes[1] if votes[1] is not None else b
        if interval_end < interval_start:
            interval_start, interval_end = interval_end, interval_start
        # Place other-room evidence relative to the inclusive inner-sighting
        # interval, which is the route rule's exclusion window. Keep its
        # position inside the shorter motion pause as a separate field.
        lo = bisect_left(times, interval_start - EVIDENCE_MARGIN)
        hi = bisect_right(times, interval_end + EVIDENCE_MARGIN)
        categories = dict(before=[], within=[], after=[])
        for j in range(lo, hi):
            event = rows[j]
            room = event["room_id"]
            if room not in keys or room == hall or event["type"] not in (PERSON, *MOTION):
                continue
            t = times[j]
            bucket = "before" if t < interval_start else "after" if t > interval_end else "within"
            categories[bucket].append((t, event))

        def packed(items):
            return [_evidence_item(t, event, roles[event["room_id"]], pause_bounds, clock)
                    for t, event in _examples(items, 5)]

        burst_info = [dict(start=clock(side[0][0]), end=clock(side[-1][0]),
                           durationMs=side[-1][0] - side[0][0], limitMs=COMPACT,
                           withinLimit=side[-1][0] - side[0][0] <= COMPACT)
                      for side in pair.bursts]
        patterns.append(dict(
            key=key, motion=motion, prolonged=any(t in prolonged for t in votes if t is not None),
            sightings=[clock(t) if t is not None else None for t in votes],
            inPassage=stamps.get(hall), atOrigin=stamps.get(home),
            elsewhere=stamps.get(other), trail=clock(pair.trail) if pair.trail else None,
            pause=dict(start=clock(a), end=clock(b), durationMs=b - a),
            interval=dict(start=clock(votes[0]) if votes[0] is not None else None,
                          end=clock(votes[1]) if votes[1] is not None else None,
                          durationMs=(votes[1] - votes[0]) if None not in votes else None,
                          inclusive=True),
            motionBursts=burst_info,
            ends=[end_detail(votes[0]), end_detail(votes[1])],
            evidence=dict(before=packed(categories["before"]), within=packed(categories["within"]),
                          after=packed(categories["after"]),
                          counts={name: len(items) for name, items in categories.items()},
                          marginMs=EVIDENCE_MARGIN),
            limits=dict(personGroupMs=BRIEF, burstMs=COMPACT, edgeMotionMs=EDGE_MOTION,
                        sightingGapMs=[MIN_GAP, MAX_GAP])))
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


def _duration_text(ms):
    if ms is None:
        return "unknown"
    if ms % 1000 == 0:
        seconds = ms // 1000
        return f"{seconds} second" + ("" if abs(seconds) == 1 else "s")
    return f"{ms / 1000:g} seconds"


def _reason_message(reason, clock):
    code = reason["code"]
    if code == "interrupted":
        return "Passage checks were missing or interrupted during this motion pattern."
    if code == "bursts":
        return (f"Passage motion formed {reason['count']} bursts; the movement rule needs two "
                "bursts, with at most one lone motion after the second.")
    if code == "trailing_burst":
        return (f"The third motion burst had {reason['count']} records; a lone trailing motion "
                "cannot be isolated.")
    if code == "burst_duration":
        return (f"Motion burst {reason['side'] + 1} from {clock(reason['start'])} to "
                f"{clock(reason['end'])} lasted {_duration_text(reason['durationMs'])}, over the "
                f"{_duration_text(reason['limitMs'])} movement burst limit.")
    if code == "directions":
        return "Passage motion directions conflicted or did not support a return."
    if code == "source":
        return "Motion records in this pattern came from different cameras."
    if code == "nearby_source":
        return "A nearby passage person detection came from a different camera."
    if code == "sightings":
        if any(reason["sides"]):
            return ("Person detections were recorded near only one burst ("
                    f"{reason['leftCount']} near the first and {reason['rightCount']} near the second); "
                    "the movement rule needs detections within 45 seconds of both bursts, or a "
                    "repeated-motion side after the single-detection side.")
        return "No person detection was recorded within 45 seconds of either burst."
    if code == "trail":
        return (f"A lone trailing motion at {clock(reason['time'])} had a nearby person detection, "
                "so it cannot be kept as a separate trail.")
    if code == "interrupted_sightings":
        return "Passage checks were missing or interrupted across the supporting sightings."
    return "The movement pattern did not meet the outing rule."


def reconcile(rows, groups, keys, checks, clock, *, trips=(), decisions=None, pairs=(),
              patterns=(), window=None, replay=False):
    """Account for every movement candidate and every saved original decision once.

    Matching uses the exact displayed sighting minute pair only when it is unique.
    Rejected motion patterns stay visible with their rule reason. Missing checks
    leave the estimate unavailable rather than measured zero.
    """
    home, hall, other = keys
    times = [(millis(e["at"]), e) for e in rows]
    available = bool(checks)
    passed_pairs = list(pairs or ())
    if window is not None and checks:
        records, _ = _motion_analysis(rows, hall, window[0], window[1], checks)
    else:
        records = []
        for index, (key, pair) in enumerate(passed_pairs):
            left, right = pair.sightings
            records.append(dict(index=index, start=pair.start, end=pair.end, bursts=list(pair.bursts),
                                left=left, right=right, nearby=[], reasons=[], pair=pair,
                                group=None, patternIndex=index, key=key,
                                pause=dict(start=pair.bursts[0][-1][0], end=pair.bursts[1][0][0],
                                           durationMs=pair.bursts[1][0][0] - pair.bursts[0][-1][0])))
    starts = [g.start for g in groups]
    used = set()
    for rec in records:
        pair = rec["pair"]
        if not pair:
            continue
        index = bisect_right(starts, pair.start) - 1
        rec["key"] = f"passage{index}" if index >= 0 and groups[index].end >= pair.end else None
        for i, (key, candidate) in enumerate(passed_pairs):
            if i not in used and key == rec["key"] and candidate == pair:
                rec["patternIndex"] = i
                used.add(i)
                break
        rec["group"] = None
        if rec["key"] and 0 <= index < len(groups):
            group = groups[index]
            rec["group"] = dict(key=rec["key"], paired=bool(group.pair),
                                 start=clock(group.start), end=clock(group.end),
                                 bursts=[clock(b[0][0]) for b in group.bursts],
                                 sightings=[clock(t) for t in group.sightings(require_motion=False)]
                                 if group.sightings(require_motion=False) else [None, None])

    if decisions is None:
        decision_list = [(a, b, None) for a, b in trips]
    else:
        decision_list = [(d[0], d[1], d[2] if len(d) > 2 else None) for d in decisions]
    decisions_out = [dict(index=i, start=start, end=end, status=status,
                          candidateIndex=None, reasons=[]) for i, (start, end, status) in enumerate(decision_list)]

    candidates_out = []
    for rec in records:
        bursts = [dict(start=clock(b[0][0]), end=clock(b[-1][0]),
                       durationMs=b[-1][0] - b[0][0],
                       duration=_duration_text(b[-1][0] - b[0][0]), count=len(b))
                  for b in rec["bursts"]]
        left, right = rec["left"], rec["right"]
        pair = rec["pair"]
        pattern_end = pair.end if pair else rec["end"]
        resume = dict(
            index=rec["index"], start=clock(rec["start"]), end=clock(pattern_end),
            trail=clock(pair.trail) if pair and pair.trail else None,
            bursts=bursts,
            pause=dict(start=clock(rec["pause"]["start"]), end=clock(rec["pause"]["end"]),
                       durationMs=rec["pause"]["durationMs"],
                       duration=_duration_text(rec["pause"]["durationMs"])),
            sightings=[clock(left[-1][0]) if left else None, clock(right[0][0]) if right else None],
            moveAccepted=bool(rec["pair"]),
            patternKey=rec.get("key"), patternIndex=rec.get("patternIndex"),
            combined=rec.get("group"), regrouped=False,
            decision=None, status="unmatched", reasons=[])
        if resume["combined"] and (not resume["combined"]["paired"] or
                                    (all(resume["combined"]["sightings"])
                                     and resume["combined"]["sightings"] != resume["sightings"])):
            resume["regrouped"] = True
            combined = resume["combined"]
            parts = ", ".join(combined["bursts"])
            if combined["paired"]:
                text = (f"The original combined grouping paired inner sightings "
                        f"{combined['sightings'][0]} and {combined['sightings'][1]}; this movement "
                        f"candidate uses {resume['sightings'][0]} and {resume['sightings'][1]} "
                        f"({combined['key']}). The movement evidence remains visible separately.")
            else:
                text = (f"The original combined grouping has {len(combined['bursts'])} bursts starting "
                        f"at {parts}; that grouping did not form a pair ({combined['key']}). "
                        "The movement evidence remains visible separately.")
            resume["reasons"].append(dict(code="regrouped", message=text))
        for reason in rec["reasons"]:
            item = dict(reason)
            item["message"] = _reason_message(item, clock)
            resume["reasons"].append(item)
        candidates_out.append(resume)

    # Match only unique displayed inner-sighting minute pairs. Rounded minutes
    # alone cannot establish identity when two candidates or decisions collide.
    by_candidate = {}
    for candidate in candidates_out:
        if all(candidate["sightings"]):
            by_candidate.setdefault(tuple(candidate["sightings"]), []).append(candidate)
    by_decision = {}
    for decision in decisions_out:
        by_decision.setdefault((decision["start"], decision["end"]), []).append(decision)
    for label, matched in by_candidate.items():
        other_decisions = by_decision.get(label, [])
        if not other_decisions:
            continue
        if len(matched) == 1 and len(other_decisions) == 1:
            candidate, decision = matched[0], other_decisions[0]
            candidate["decision"] = dict(index=decision["index"], start=decision["start"],
                                          end=decision["end"], status=decision["status"])
            candidate["status"] = "matched"
            decision["candidateIndex"] = candidate["index"]
        else:
            for candidate in matched:
                candidate["status"] = "ambiguous"
                candidate["reasons"].append(dict(
                    code="ambiguous_match",
                    message=("More than one movement candidate or saved decision shares these displayed "
                             "minutes. Matching needs exact evidence.")))
            for decision in other_decisions:
                decision["reasons"].append(dict(
                    code="ambiguous_match",
                    message=("More than one movement candidate or saved decision shares these displayed "
                             "minutes. Matching needs exact evidence.")))

    pattern_by_index = {i: p for i, p in enumerate(patterns or ())}
    for candidate, rec in zip(candidates_out, records):
        if candidate["decision"] is not None:
            continue
        pattern = pattern_by_index.get(candidate["patternIndex"])
        if candidate["status"] == "ambiguous":
            continue
        if rec["reasons"]:
            continue
        if pattern is None and not rec["pair"]:
            if not candidate["reasons"]:
                candidate["reasons"].append(dict(code="no_decision", message=(
                    "No saved original decision matched this movement pattern.")))
            continue
        # Explain why an accepted movement pattern has no saved original pair.
        if pattern is not None:
            ends = pattern.get("ends") or []
            over = [end for end in ends if end and end.get("withinLimit") is False]
            interval = pattern.get("interval") or {}
            span = interval.get("durationMs")
            evidence = pattern.get("evidence") or {}
            if over:
                end = over[0]
                candidate["reasons"].append(dict(
                    code="duration_rule", durationMs=end["durationMs"], limitMs=BRIEF,
                    message=(f"A passage person-detection group from {end['groupStart']} to "
                             f"{end['groupEnd']} at {end['time']} lasted {_duration_text(end['durationMs'])}, "
                             f"over the two-minute ({_duration_text(BRIEF)}) original limit. "
                             "The original route review did not pair these sightings.")))
            elif span is not None and not (MIN_GAP <= span <= MAX_GAP):
                candidate["reasons"].append(dict(
                    code="sighting_gap", durationMs=span,
                    message=(f"The inner sightings from {interval['start']} to {interval['end']} "
                             f"were {_duration_text(span)} apart, outside the "
                             f"{_duration_text(MIN_GAP)} to {_duration_text(MAX_GAP)} rule.")))
            elif not all(candidate["sightings"]):
                candidate["reasons"].append(dict(
                    code="partial",
                    message=("Person detections were recorded near only one burst. This partial "
                             "movement pattern stays visible separately and has no original pair.")))
            elif evidence.get("within"):
                first = evidence["within"][0]
                candidate["reasons"].append(dict(
                    code="conflict",
                    message=(f"A {first['role']} room {first['kind']} was recorded at "
                             f"{first['time']} within the inclusive sighting interval. "
                             "No saved original decision matched this pattern.")))
            else:
                candidate["reasons"].append(dict(
                    code="no_saved_decision",
                    message=("No saved original decision matched these sightings. The original "
                             "route review also needs corroborating light, direction or "
                             "origin evidence and complete checks.")))
        elif not rec["reasons"]:
            candidate["reasons"].append(dict(code="no_decision", message=(
                "No saved original decision matched this movement pattern.")))

    # Account for saved original decisions that no movement candidate matched.
    motion_times = [t for t, e in times if e["room_id"] == hall and e["type"] in MOTION]
    for decision in decisions_out:
        if decision["candidateIndex"] is not None or decision["reasons"]:
            continue
        if not available:
            decision["reasons"].append(dict(code="unavailable", message=(
                "Passage check coverage is unavailable, so a movement match cannot be established.")))
            continue
        left_times = sorted({t for t, e in times if e["room_id"] == hall and e["type"] == PERSON
                             and clock(t) == decision["start"]})
        right_times = sorted({t for t, e in times if e["room_id"] == hall and e["type"] == PERSON
                              and clock(t) == decision["end"]})
        if not left_times or not right_times:
            decision["reasons"].append(dict(code="times", message=(
                "The saved decision times did not match retained passage person detections; "
                "no movement match can be established.")))
            continue
        span_start, span_end = min(left_times), max(right_times)
        breaks = [(g["start"], g["end"]) for g in checks["gaps"]
                  if g["index"] == 2 and g["reason"] in INTERRUPTIONS
                  and g["start"] <= span_end and g["end"] > span_start]
        if breaks:
            decision["reasons"].append(dict(code="interrupted", message=(
                "Passage checks were missing or interrupted between these sightings; the original "
                "decision remains, but no movement pattern can be matched.")))
            continue
        near_left = any(abs(m - t) <= EDGE_MOTION for m in motion_times for t in left_times)
        near_right = any(abs(m - t) <= EDGE_MOTION for m in motion_times for t in right_times)
        if not near_left and not near_right:
            decision["reasons"].append(dict(code="no_motion", message=(
                "No passage motion was recorded within 45 seconds of either sighting group. "
                "The original decision stays unchanged.")))
        elif not (near_left and near_right):
            decision["reasons"].append(dict(code="one_sided_motion", message=(
                "Passage motion was recorded near one sighting group but not the other within 45 "
                "seconds. No movement pair can match these times.")))
        else:
            overlapping = [candidate for candidate in candidates_out
                           if candidate["reasons"] and not candidate["moveAccepted"]
                           and candidate["sightings"] == [decision["start"], decision["end"]]]
            if overlapping:
                decision["reasons"].append(dict(code="candidate_rejected", message=overlapping[0]["reasons"][0]["message"]))
            else:
                decision["reasons"].append(dict(code="no_candidate", message=(
                    "Motion was recorded near both sighting groups, but no accepted movement pair "
                    "matched these exact displayed times. The movement grouping may differ from the "
                    "original route review.")))

    ambiguous = sum(c["status"] == "ambiguous" for c in candidates_out)
    matched_count = sum(c["decision"] is not None for c in candidates_out)
    totals = dict(
        candidates=len(candidates_out), decisions=len(decisions_out),
        matched=matched_count,
        unmatchedCandidates=len(candidates_out) - matched_count,
        decisionsWithoutCandidate=sum(d["candidateIndex"] is None for d in decisions_out),
        ambiguous=ambiguous,
        regrouped=sum(c["regrouped"] for c in candidates_out))
    return dict(available=available, replay=bool(replay), candidates=candidates_out,
                decisions=decisions_out, totals=totals,
                limits=dict(personGroupMs=BRIEF, burstMs=COMPACT, edgeMotionMs=EDGE_MOTION,
                            sightingGapMs=[MIN_GAP, MAX_GAP], separateMs=SEPARATE, burstGapMs=BURST))


def review(rows, groups, keys, checks, clock, *, available=None, trips=(), pairs=None,
           decisions=None, window=None, replay=False):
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
        detail["reconciliation"] = reconcile(rows, groups, keys, checks, clock, trips=trips,
                                             decisions=decisions, pairs=pairs, patterns=patterns,
                                             window=window, replay=replay)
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
