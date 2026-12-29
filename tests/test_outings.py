"""Synthetic route windows only. No cameras, live files or subscriptions."""
from datetime import date, timezone
import unittest

from hub.history import iso
from hub.morning import window
from hub.night_checks import NEW_SESSION, Point
from hub.outings import periods
from hub.passage import MINUTE, PERSON
from hub.story import build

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
        for key in ("hall", "other"):
            dark = [Point(p.slot, False, True) for p in samples[key]]
            self.assertEqual(status(dict(samples, **{key: dark})), ["Review"])
        samples["other"][150] = Point(MID+300000, True, True, MID+300000)
        self.assertEqual(status(samples), ["Excluded"])
        samples["other"][150] = Point(MID+300000, True, True, changed=True)
        self.assertEqual(status(samples), ["Unresolved"])
