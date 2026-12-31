"""Synthetic route windows only. No cameras, live files or subscriptions."""
from datetime import date, timezone
import unittest
from unittest.mock import patch

from hub.history import iso
from hub.morning import window
from hub.night_checks import NEW_SESSION, Point
from hub.outings import account, matched_pairs, periods, review
from hub.passage import MINUTE, PERSON
from hub.story import _clock, build
from hub.trip_history import catalog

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
        self.assertEqual(review(rows, group(rows), KEYS, checks, clock,
                                trips=[("12:02 AM", "12:09 AM")]), (detail, {}))

    def test_exact_photos_keep_same_minute_motion_and_route_evidence_separate(self):
        # A second person event is outside the 45s motion margin but still
        # in the first person group. The competing detection lies between them.
        rows = [event(120), event(125, PERSON), event(150, PERSON, "other"),
                event(175, PERSON), event(360), event(361, PERSON)]
        checks = dict(rooms=[dict(label=k.title()) for k in KEYS], gaps=[])
        clock = _clock(START, END, timezone.utc)

        def read():
            groups = group(rows)
            pairs = matched_pairs(rows, "hall", MID, END, checks, groups)
            return review(rows, groups, KEYS, checks, clock, available=lambda ids: ids, pairs=pairs,
                          trips=[("12:02 AM", "12:06 AM")])

        detail, photos = read()
        self.assertEqual(detail["items"][0]["edges"], detail["patterns"][0]["sightings"])
        self.assertEqual([x["id"] for x in photos["trip0"]], [rows[i]["id"] for i in (3, 5)])
        self.assertEqual([x["id"] for x in photos["motion0"]], [rows[i]["id"] for i in (1, 2, 3, 5)])
        self.assertFalse(any(x["otherPerson"] for x in photos["trip0"]))
        pairs = matched_pairs(rows, "hall", MID, END, checks, group(rows))
        result = catalog(rows, KEYS, detail, [("12:02 AM", "12:06 AM", "Possible")], pairs)
        indexes = {entry["id"]: entry["index"] for entry in result["entries"]}
        self.assertEqual([(item["refs"], indexes[item["id"]]) for item in result["outingTargets"]],
                         [(["trip0", "passage0"], None), (["motion0"], 0)])
        # Two distinct records at an identical boundary have no unique order.
        rows.insert(4, dict(rows[3], id="simultaneous"))
        detail, photos = read()
        self.assertNotIn("trip0", photos)
        self.assertIsNone(detail["_exact"]["passage0"])
        self.assertIn("motion0", photos)

    def test_disjoint_motion_galleries_in_one_passage_period(self):
        # The two movement periods are 13 minutes apart. One intervening
        # person event bridges them only for the combined passage gallery.
        rows = (burst(120) + burst(360) + [event(720, PERSON)] + burst(1140) + burst(1380))
        checks = dict(rooms=[dict(label=k.title()) for k in KEYS], gaps=[])
        groups = group(rows)
        pairs = matched_pairs(rows, "hall", MID, END, checks, groups)
        self.assertEqual([key for key, _ in pairs], ["passage0", "passage0"])
        _, photos = review(rows, groups, KEYS, checks, _clock(START, END, timezone.utc),
                           available=lambda ids: ids, pairs=pairs)
        self.assertEqual([p["id"] for p in photos["motion0"]], [rows[i]["id"] for i in (1, 3)])
        self.assertEqual([p["id"] for p in photos["motion1"]], [rows[i]["id"] for i in (6, 8)])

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
