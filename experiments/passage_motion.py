"""Offline contrast of passage-review rules on invented, labelled timelines."""
from collections import Counter
from unittest.mock import patch

from hub.history import iso
from hub.night_checks import NEW_SESSION, UNMEASURED
from hub.outings import motion_pairs, periods
from hub.passage import MINUTE, MOTION, PERSON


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
                pairs = [item.bursts for item in motion_pairs(rows, HALL, MID, END, checks)
                         if method != "both" or all(item.sightings)]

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
