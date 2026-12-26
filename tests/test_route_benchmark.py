"""Known observer labels are separate from the detector's inputs."""
from importlib.util import find_spec
from itertools import pairwise
import unittest
from unittest.mock import patch

from experiments import route_benchmark as bench


class RouteBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {rec.name: (rec, pairs, outcomes, broad, side)
                     for rec, pairs, outcomes, broad, side in bench.evaluate()}

    def test_detector_never_receives_observer_marks(self):
        original = bench.read

        def without_answers(name):
            self.assertNotEqual(name, "observer.csv")
            return original(name)

        with patch.object(bench, "read", without_answers):
            found = {r.name: r.pairs() for r in bench.recordings().values()}
        self.assertEqual(found, {k: v[1] for k, v in self.cases.items()})

    def test_signed_errors_across_midnight_and_both_origin_choices(self):
        self.assertEqual(self.cases["study"][3].errors, ((4000, -7000),))
        rec, pairs, _, _, side = self.cases["library"]
        self.assertEqual(rec.route.origin, "c")
        self.assertEqual((bench.clock(pairs[0].start), bench.clock(pairs[0].end)), ("23:59:00", "00:04:10"))
        self.assertEqual(side.errors, ((3000, -4000),))
        self.assertEqual(len(self.cases["two"][3].errors), 2)

    def test_equal_counts_can_hide_a_miss_and_an_extra_or_the_wrong_route(self):
        for name in ("balanced", "wrong-origin"):
            with self.subTest(name=name):
                result = self.cases[name][3]
                self.assertEqual((len(result.errors), len(result.missed), len(result.extra)), (0, 1, 1))
        wrong = self.cases["wrong-origin"][3]
        self.assertNotEqual(wrong.missed[0].origin, wrong.extra[0].origin)

    def test_tolerance_both_endpoints_and_no_reuse(self):
        a = bench.Crossing("a", "b", 10000, 20000)
        b = bench.Crossing("a", "b", 10000, 35000)
        self.assertEqual(bench.score([a], [b]).errors, ((0, 15000),))
        self.assertFalse(bench.score([a], [b], 14999).errors)
        for left, right in (([a, a], [b]), ([a], [a, b])):
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                bench.score(left, right)
        with self.assertRaises(ValueError):
            bench.score([a], [b], -1)

    def test_dark_room_and_missing_check_history_cannot_support_an_exclusion(self):
        self.assertEqual(self.cases["other"][2], ("overlap",))
        self.assertEqual(self.cases["dark"][2], ("unknown",))
        self.assertEqual(self.cases["unknown"][2], ("unknown",))
        self.assertEqual(self.cases["passers"][2], ("overlap",))
        self.assertEqual(self.cases["passers"][4].extra, ())
        self.assertEqual(len(self.cases["linger"][4].extra), 1)
        for label in ("stationary", "missed", "competing"):
            self.assertEqual(len(self.cases[label][3].missed), 1)
        self.assertEqual(self.cases["spill"][1], ())

    @unittest.skipUnless(find_spec("experiments.night_replay") and find_spec("hub.brief"),
                         "Optional integration requires both #31 and #32")
    def test_optional_combined_review_of_invented_losses_and_alternative_rooms(self):
        from datetime import date, timezone

        from experiments import night_replay
        from hub import brief
        from hub.passage import analyze

        meanings = {"compatible": "no person detection in the example", "overlap": "person detected",
                    "unknown": "checks unknown or incomplete"}
        for rec, _, statuses, _, _ in self.cases.values():
            with self.subTest(name=rec.name):
                losses = None if rec.losses is None else [
                    night_replay.Loss(key, low, high, True) for key, low, high in rec.losses]
                rules = analyze(rec.report(), rec.start, rec.end, rec.route, bench.ROOMS, {})
                for pair, status in zip(rules.get("pairs", ()), statuses, strict=True):
                    result = night_replay.other_room(pair, rec.rows, rec.alternative, losses)
                    self.assertEqual(result, meanings[status])
                if rec.period != "night":
                    continue
                # Fixed one-minute blocks use no observer marks or predicted pairs.
                # The scripted loss boundaries here are all on whole minutes.
                checks = []
                coarse = []
                for room in bench.ROOMS if rec.losses is not None else ():
                    bounds = range(rec.start, rec.end + 1, 60_000)
                    usable = 0
                    for start, end in pairwise(bounds):
                        missing = any(key == room and start < b and a < end for key, a, b in rec.losses)
                        count = 0 if missing else 30
                        checks.append(brief.Checks(room, start, end, 30, count, 30))
                        usable += count
                    total = 30 * (len(bounds) - 1)
                    coarse.append(brief.Checks(room, rec.start, rec.end, total, usable, total))
                other = brief.Alternative(rec.alternative, "side room", rec.start)
                night = brief.Night(date(2030, 5, 2), rec.report(), tuple(checks))
                result = brief.build(night, rec.route, bench.ROOMS, {}, zone=timezone.utc, other=other)
                self.assertEqual([m.outcome for m in result.moments],
                                 ["match" if s == "compatible" else s for s in statuses])
                aggregate = brief.Night(night.morning, night.report, tuple(coarse))
                limited = brief.build(aggregate, rec.route, bench.ROOMS, {}, zone=timezone.utc, other=other)
                self.assertEqual(limited.quality, result.quality)
                self.assertEqual([m.times for m in limited.moments], [m.times for m in result.moments])
                self.assertEqual([m.outcome for m in limited.moments],
                                 ["overlap" if s == "overlap" else "unknown" for s in statuses])

    def test_each_source_and_time_precedes_its_interpretation(self):
        text = bench.preview()
        self.assertLess(text.index("23:12:12 Hall"), text.index("Hall at 23:12:12"))
        self.assertLess(text.index("Library person checks missing"), text.index("Library comparison · unknown"))
        self.assertIn("Configured returns · 7 matched, 5 missed, 4 extra.", text)
        self.assertIn("Side-room screen · 4 matched, 4 missed, 3 extra.", text)
        self.assertIn("346 seconds between sightings", text)
        self.assertIn("cannot establish who moved", text)


if __name__ == "__main__":
    unittest.main()
