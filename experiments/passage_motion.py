"""Offline contrast of passage-review rules on invented, labelled timelines."""
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from unittest.mock import patch

from hub.history import iso, millis
from hub.night_checks import INTERRUPTIONS, NEW_SESSION, UNMEASURED
from hub.outings import COMPACT, periods
from hub.passage import EDGE_MOTION, MINUTE, MOTION, PERSON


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


def motion_pairs(rows, passage, midnight, end, checks, *, both=False):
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
            if both or len(left or right) < 2 or len(bursts[1 if left else 0]) < 2:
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


# A script labels an out-and-back movement independently of the camera reports.
# Score each side by the first motion time or first notice if motion was missed.
MID = 2_000_000_000_000
END = MID + 7 * 60 * MINUTE
HALL = "passage"


def cases():
    def m(s, room=HALL, source="A"):
        return dict(at=iso(MID+s*1000), room_id=room, source_id=source, type=MOTION[0])

    def p(s, room=HALL, source="A"):
        return dict(m(s, room, source), type=PERSON)

    def crossing(s):
        return [m(s), p(s+1)]

    def gap(reason, index=2):
        return dict(index=index, reason=reason, start=MID+180000, end=MID+240000)

    two = crossing(20) + crossing(450)
    one = [(20, 450)]
    repeated = two + [p(t) for t in range(75, 450, 60)]
    quiet = dict(gaps=[])
    examples = [
        ("ordinary", two, one),
        ("brief-limit", two+[p(511), p(571)], one),
        ("one-more-second", two+[p(511), p(572)], one),
        ("single-middle-vote", two+[p(250)], one),
        ("repeated", repeated, one),
        ("another-room", two+[p(250, "other"), m(311, "home")], one),
        ("third-crossing", two+crossing(810), []),
        ("third-motion", two+[m(810), m(825)], []),
        ("middle-motion", two+[m(250)], []),
        ("stray-tail", two+[m(810)], one),
        ("background-vote", [m(20), p(22), m(450)], []),
        ("motion-alone", [m(20), m(22), m(450), m(460)], []),
        ("missed-return-votes", crossing(20)+[p(32), m(450), m(460)], one),
        ("no-return-motion", crossing(20)+[p(450)], []),
        ("sightings-only", [p(20), p(450)], []),
        ("isolated-sighting", [m(20), m(450), p(250)], []),
        ("busy", [m(t) for t in range(20, 351, 55)]+[p(30)]+crossing(590), []),
        ("same-direction", [dict(e, direction="left_to_right") if e["type"] in MOTION else e
                            for e in two], []),
        ("mixed-sources", crossing(20)+[m(450, source="B"), p(451, source="B")], []),
        ("before-midnight", crossing(-5)+crossing(280), []),
        ("end-exclusive", crossing(24920)+crossing(25200), []),
        ("adjacent", two+crossing(1230)+crossing(1660), one+[(1230, 1660)]),
        ("short-return", crossing(20)+crossing(175), [(20, 175)]),
        ("short-hesitation", crossing(20)+crossing(130), []),
        ("long-return", crossing(20)+crossing(679), [(20, 679)]),
        ("separate-signals", crossing(20)+crossing(820), []),
        # Identical observations, different scripted reality. No rule using
        # these fields can tell a return from unrelated passers-by.
        ("different-people", two, []),
        ("real-but-one-motion-missed", crossing(20)+[p(450)], one),
        ("repeated-background", crossing(20)+[p(30), m(450), m(460)], []),
        ("session", two, [], dict(gaps=[gap(NEW_SESSION)])),
        ("missing", two, [], dict(gaps=[gap(UNMEASURED)])),
        ("other-gap", two, one, dict(gaps=[gap(UNMEASURED, 3)])),
    ]
    for name, rows, expected, *checks in examples:
        yield name, sorted(rows, key=lambda row: row["at"]), expected, checks[0] if checks else quiet


def compare(method, burst=2, separate=12):
    """Vary one limit at a time. Check both endpoints, not just equal counts."""
    score = Counter()
    misses, extras = [], []
    with patch("hub.outings.BURST", burst*MINUTE), patch("hub.outings.SEPARATE", separate*MINUTE):
        for name, rows, expected, checks in cases():
            if method == "combined":
                pairs = [group.pair for group in periods(rows, HALL, MID, END, checks) if group.pair]
            else:
                pairs = [item.bursts for item in motion_pairs(rows, HALL, MID, END, checks,
                                                              both=method == "both")]

            def first(side):
                return next(((t-MID)//1000 for t, e in side if e["type"] in MOTION), (side[0][0]-MID)//1000)

            actual = [tuple(map(first, pair)) for pair in pairs]
            missed = set(expected) - set(actual)
            extra = set(actual) - set(expected)
            score.update(found=len(set(expected) & set(actual)), missed=len(missed), extra=len(extra),
                         duplicates=len(actual)-len(set(actual)))
            misses.extend([name]*len(missed))
            extras.extend([name]*len(extra))
    return score, misses, extras


if __name__ == "__main__":
    print("rule   split   separate   found   missed   extra   duplicates")
    for method, split, separate in [("combined", 2, 12), ("both", 2, 12), ("movement", 2, 12),
                                     ("both", 1.75, 12), ("both", 3, 12),
                                     ("both", 2, 10), ("both", 2, 15)]:
        counts, misses, extras = compare(method, split, separate)
        print(method, split, separate, *counts.values())
        print("  missed", misses, "extra", extras)
