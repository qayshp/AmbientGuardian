"""Synthetic route windows only. No cameras, live files or subscriptions."""
from datetime import date, timezone
import unittest
from unittest.mock import patch

from hub.history import iso
from hub.morning import window
from hub.night_checks import NEW_SESSION, Point
from hub.outings import account, matched_pairs, periods, reconcile, review
from hub.passage import MINUTE, PERSON
from hub.story import _clock, build

START, END = window(date(2032, 2, 6), timezone.utc)
MID = START + 120 * MINUTE
KEYS = ("home", "hall", "other")
MOVE = "motion_in_view"


def event(sec, kind=MOVE, room="hall", source=None):
    return dict(type=kind, room_id=room, room_label=room.title(), at=iso(MID + sec*1000),
                id=f"{sec}-{kind}-{room}", source_id=source or "test-" + room)


def burst(sec):
    return [event(sec), event(sec+1, PERSON)]


def group(rows, gaps=()):
    return periods(sorted(rows, key=lambda e: e["at"]), "hall", MID, END, dict(gaps=gaps))


class OutingsTests(unittest.TestCase):
    def test_short_gaps_split_returns_and_long_gaps_merge_adjacent_outings(self):
        # Two nine-minute returns separated by 13 minutes of quiet.
        rows = sum((burst(m*60) for m in (3, 12, 25, 34)), [])
        def pairs(minutes):
            with patch("hub.outings.SEPARATE", minutes*MINUTE):
                return sum(bool(g.pair) for g in group(rows))
        self.assertEqual([pairs(t) for t in (8, 10, 12, 15, 20)], [0, 2, 2, 0, 0])
        rows += burst(99*60) + burst(104*60)
        self.assertEqual(account(group(rows), "Hall", _clock(START, END, timezone.utc)),
                         "After midnight, Hall recorded 2 pairs of short bursts from 12:03 AM to 12:34 AM, "
                         "then 1 more from 1:39 AM to 1:44 AM.")

    def test_direct_review_includes_conflicting_sighting_and_rapid_reversals(self):
        rows = burst(120) + burst(540) + [event(240, PERSON, "other"), event(1500, MOVE, "other")]
        for sec in (600, 702, 980):
            rows += [event(sec, "view_darker", "other"), event(sec+5, "view_brighter", "other")]
        rows += [event(599, PERSON, "other"), event(605, PERSON, "other")]
        rows.sort(key=lambda e: e["at"])
        def clock(at):
            return f"12:{(at-MID)//MINUTE:02} AM"
        checks = dict(rooms=[dict(label=k.title()) for k in KEYS], gaps=[])
        detail, photos = review(rows, group(rows), KEYS, checks, clock, available=lambda ids: ids,
                                trips=[("12:02 AM", "12:09 AM")])
        self.assertEqual([x["room"] for x in photos["trip0"]], ["Hall", "Other", "Hall"])
        self.assertEqual([x["otherPerson"] for x in photos["trip0"]], [False, True, False])
        self.assertTrue(detail["items"][0]["between"])
        self.assertEqual(photos["passage0"][1]["time"], "12:04:00 AM")
        self.assertEqual(len(photos["lighting"]), 4)
        self.assertEqual(len(photos["sightings"]), 3)
        self.assertEqual([x["count"] for x in detail["highlights"]], [3, 3])
        self.assertEqual(review(rows, group(rows), KEYS, checks, clock), (detail, {}))

    def test_ignores_other_rooms_and_light_and_keeps_boundary_events(self):
        rows = burst(10) + burst(311) + burst(1032) + burst(1190)
        rows += [event(800, "view_brighter"), event(850, PERSON, "other"), event(900, MOVE, "home")]
        a, b = group(rows)
        self.assertTrue(a.sightings() and b.sightings())
        self.assertEqual((a.end, b.start), (MID+312000, MID+1032000))
        self.assertFalse(group(burst(-90)+burst(5)+burst(7*3600)))
        self.assertFalse(group([event(5, "view_darker")]))

    def test_unpaired_or_conflicting_and_isolated_tail(self):
        rows = burst(120)+burst(540)
        self.assertTrue(group(rows+[event(950)])[0].pair)
        for extra in ([event(300)], burst(900), [event(121, MOVE, source="replacement")]):
            self.assertFalse(group(rows+extra)[0].pair)
        self.assertFalse(group([event(0), event(180)])[0].pair)
        self.assertFalse(group([event(0, PERSON), event(180, PERSON)])[0].pair)
        self.assertFalse(group([event(0), event(180, PERSON)])[0].pair)
        self.assertFalse(group([event(0, PERSON), event(180)])[0].pair)
        single = group(burst(0)+[event(121)])[0]
        self.assertTrue(single.pair)
        self.assertIsNone(single.sightings())
        self.assertFalse(group([event(0), event(119, PERSON)])[0].pair)
        self.assertFalse(group([event(t) for t in range(0, 420, 60)]+burst(550))[0].pair)
        gap = dict(index=2, start=MID+3*MINUTE, end=MID+5*MINUTE, reason=NEW_SESSION)
        self.assertTrue(group(rows, [gap])[0].interrupted)
        self.assertFalse(group(rows, [gap])[0].pair)

    def test_more_flexible_estimate_requires_independent_samples(self):
        checks = dict(rooms=[dict(label=k.title(), total=360, person=360, scene=360) for k in KEYS], gaps=[])
        samples = {key: [Point(MID+t*1000, True, True) for t in range(0, 720, 2)] for key in KEYS}
        def story(series, extra=(), replay=False):
            rows = sorted(burst(120)+burst(540)+list(extra), key=lambda x:x["at"])
            return build(dict(events=rows, history={"status": "ok"}), START, END, KEYS, checks, series,
                         replay=replay, zone=timezone.utc)
        def status(series, extra=()):
            return [item["status"] for item in story(series, extra)["trips"]]
        self.assertEqual(status(samples), ["Possible"])
        self.assertIn("full minute", story(samples)["trips"][0]["note"])
        self.assertEqual(status({}), ["Review"])
        self.assertFalse(story({}, replay=True)["trips"])
        self.assertEqual(status(samples, [event(360, PERSON, "other")]), ["Excluded"])
        self.assertEqual(status(samples, [event(360, MOVE, "other")]), ["Unresolved"])
        self.assertEqual(status(samples, [event(360, PERSON, "home")]), ["Unresolved"])
        self.assertEqual(status(samples, [event(115, MOVE, "other")]), ["Review"])
        self.assertEqual(status(samples, [event(330)]), [])
        # A single usable interior minute is sufficient. Sparse, interrupted
        # or positive checks cannot turn a quiet event list into a return.
        def measured(interior):
            hall = [Point(p.slot, (p.slot-MID)//1000 in interior, True) for p in samples["hall"]]
            return status(dict(samples, hall=hall))
        enough = set(range(240, 300, 4))
        self.assertEqual(measured(enough), ["Possible"])
        self.assertEqual(measured(enough - {256}), ["Review"])
        self.assertEqual(measured(set(range(240, 270, 2))), ["Review"])
        clash = samples["hall"].copy()
        clash[150] = Point(MID+300000, True, True, MID+300000)
        self.assertEqual(status(dict(samples, hall=clash)), ["Unresolved"])
        for key in ("hall", "other"):
            dark = [Point(p.slot, False, True) for p in samples[key]]
            self.assertEqual(status(dict(samples, **{key: dark})), ["Review"])
        samples["other"][150] = Point(MID+300000, True, True, MID+300000)
        self.assertEqual(status(samples), ["Excluded"])
        samples["other"][150] = Point(MID+300000, True, True, changed=True)
        self.assertEqual(status(samples), ["Unresolved"])

    def test_reconciliation_places_other_room_evidence_around_the_sighting_interval(self):
        rows = sorted(burst(120)+burst(540)+[event(50, PERSON, "other"),
                      event(300, PERSON, "other"), event(600, PERSON, "other")], key=lambda e: e["at"])
        checks = dict(rooms=[dict(label=k.title()) for k in KEYS], gaps=[])
        groups = group(rows)
        pairs = matched_pairs(rows, "hall", MID, END, checks, groups)
        clock = _clock(START, END, timezone.utc)
        decisions = [(clock(MID+121_000), clock(MID+541_000), "Review")]
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs,
                           decisions=decisions, window=(MID, END))
        pattern, = detail["patterns"]
        self.assertEqual(pattern["pause"]["durationMs"], 420_000)
        self.assertEqual(pattern["interval"]["durationMs"], 420_000)
        self.assertEqual(pattern["interval"]["inclusive"], True)
        self.assertEqual(pattern["evidence"]["counts"], dict(before=1, within=1, after=1))
        self.assertEqual([e["role"] for e in pattern["evidence"]["within"]], ["other"])
        self.assertEqual(pattern["evidence"]["within"][0]["kind"], "person")
        self.assertFalse(pattern["evidence"]["before"][0]["inPause"])
        self.assertFalse(pattern["evidence"]["after"][0]["inPause"])
        rec = detail["reconciliation"]
        self.assertEqual(rec["totals"]["matched"], 1)
        self.assertEqual(rec["candidates"][0]["decision"]["status"], "Review")
        self.assertEqual(rec["decisions"][0]["candidateIndex"], 0)

    def test_unavailable_coverage_is_not_a_measured_zero(self):
        rows = burst(120)+burst(540)
        groups = group(rows)
        clock = _clock(START, END, timezone.utc)
        checks = dict(rooms=[dict(label=k.title()) for k in KEYS], gaps=[])
        pairs = matched_pairs(rows, "hall", MID, END, checks, groups)
        unsupported = review(rows, groups, KEYS, checks, clock, pairs=pairs,
                             decisions=[], window=(MID, END))[0]["reconciliation"]
        self.assertTrue(unsupported["available"])
        self.assertEqual(unsupported["totals"]["candidates"], 1)
        self.assertEqual(unsupported["totals"]["matched"], 0)
        self.assertEqual(unsupported["totals"]["decisions"], 0)
        self.assertEqual(unsupported["candidates"][0]["reasons"][0]["code"], "no_saved_decision")
        unavailable = reconcile(rows, groups, KEYS, None, clock,
                                decisions=[(clock(MID+121_000), clock(MID+541_000), "Review")],
                                window=(MID, END))
        self.assertFalse(unavailable["available"])
        self.assertEqual(unavailable["totals"]["candidates"], 0)
        self.assertEqual(unavailable["totals"]["matched"], 0)
        self.assertEqual(unavailable["totals"]["decisionsWithoutCandidate"], 1)
        self.assertEqual(unavailable["decisions"][0]["reasons"][0]["code"], "unavailable")
