"""Exercise proposed grouping rules on synthetic inputs only."""
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import unittest

from hub.coverage import measure_coverage
from hub.episodes import Observation, group_activity


FIXTURE = Path(__file__).parent / "fixtures" / "overnight"
MINUTE = timedelta(minutes=1)


def span(bounds):
    return tuple(datetime.fromisoformat(bounds[k]) for k in ("start", "end"))


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        data = json.loads((FIXTURE / "worked_night.json").read_text(encoding="utf-8"))
        self.window = span(data["window"])
        self.rows = [Observation(**{k: datetime.fromisoformat(v) if k in ("at", "end") else v
                                    for k, v in obs.items()}) for obs in data["observations"]]
        self.spans = {(item["source_id"], item["capability"]): list(map(span, item["spans"]))
                      for item in data["coverage"]}
        self.destinations = {s["id"]: (s["room"], s["capability"]) for s in data["sources"]
                             if s["id"] != "hall-camera"}

    def group(self, rows, *, window=None, max_span=20 * MINUTE, max_gap=5 * MINUTE):
        # Hypothetical policy values for these fixtures only.
        coverage = measure_coverage(self.window, self.spans, self.spans)
        return group_activity(rows, window=window or self.window, route="hall-camera",
                              destinations=self.destinations, coverage=coverage,
                              max_span=max_span, max_gap=max_gap)

    def test_worked_night_with_duplicate_reordered_and_late_evidence(self):
        result = self.group(reversed(self.rows + [self.rows[1]]))
        labels = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(len(result.starts), 2)
        for candidate, target in zip(result.starts, labels["supported_outings"]):
            self.assertEqual(candidate.destinations, (target["destination"],))
            self.assertEqual(candidate.passage_interval, target["hall_minutes"] * MINUTE)
            self.assertEqual([r.id for r in candidate.evidence],
                             [target["hall"][0], *target["evidence"], target["hall"][1]])
        a, b = result.starts
        self.assertEqual(b.evidence[0].at - a.evidence[0].at, labels["minutes_between_starts"] * MINUTE)
        self.assertEqual([r.id for r, _ in result.unpaired], labels["unpaired_hall"])
        omitted = labels["missing_return"]["remove"]
        missing = self.group(r for r in self.rows if r.id != omitted)
        self.assertEqual(missing.starts, (a,))
        self.assertEqual([r.id for r, _ in missing.unpaired], ["h3", "b1", "h5"])
        occupancy = missing.unpaired[1][0]
        self.assertEqual(occupancy.end - occupancy.at, labels["occupancy_minutes"][occupancy.id] * MINUTE)

    def test_consecutive_windows_share_context_without_counting_twice(self):
        begin, end = self.window
        boundary = self.rows[1].at
        early = self.group(self.rows, window=(begin, boundary))
        late = self.group(self.rows, window=(boundary, end))
        self.assertEqual(len(early.starts), 1)
        self.assertEqual(early.starts, late.overlaps)
        self.assertEqual(early.starts + late.starts, self.group(self.rows).starts)
        tomorrow = self.group(self.rows, window=(end, end + MINUTE))
        self.assertEqual([r.id for r, _ in tomorrow.unpaired], ["k4"])

    def test_two_destinations_one_candidate_and_signal_rows_preserved(self):
        left, one, two, three, right = self.rows[:5]
        occupancy = Observation("other", "bath-sensor", "occupancy", two.at, three.at)
        signals = [replace(two, type=kind, id=kind) for kind in ("motion_in_view", "view_brighter")]
        report = self.group([left, one, occupancy, three, right] + signals)
        self.assertEqual(len(report.starts), 1)
        self.assertEqual(report.starts[0].destinations, ("kitchen", "bathroom"))
        self.assertEqual([r for r, _ in report.unpaired], signals)
        self.assertFalse(self.group([left, right] + signals).starts)
        self.assertFalse(self.group([left, one, two, three]).starts)

    def test_coverage_is_independent_and_required_through_return(self):
        rows = self.rows[:5]
        key = ("hall-camera", "person")
        self.spans[key] = [(self.window[0], rows[-1].at)]
        self.assertEqual(self.group(rows).unpaired[0][1], "coverage_gap")
        self.spans[key] = [(self.window[0], rows[1].at), (rows[2].at, self.window[1])]
        self.assertFalse(self.group(rows).starts)
        self.spans[key] = [self.window]
        del self.spans["kitchen-camera", "person"]
        self.spans["kitchen-camera", "motion"] = [self.window]
        self.assertEqual(self.group(rows).unpaired[0][1], "coverage_unknown")
        self.spans.clear()
        self.assertFalse(self.group(self.rows).starts)

    def test_reused_passage_and_offset_change(self):
        # The wall clock rolls back between the sightings. Only four minutes elapsed.
        base = "2025-11-02T"
        start = datetime.fromisoformat(base + "01:58:00-07:00")
        end = datetime.fromisoformat(base + "01:02:00-08:00")
        self.window = start, end + 10 * MINUTE
        self.spans = {key: [self.window] for key in self.spans}
        left, one, two, _, right = self.rows[:5]
        report = self.group([replace(left, at=start), replace(one, at=start + MINUTE),
                             replace(right, at=end), replace(two, at=end + MINUTE),
                             replace(left, id="later", at=end + 2 * MINUTE)])
        self.assertEqual(len(report.starts), 1)
        self.assertEqual(report.starts[0].passage_interval, 4 * MINUTE)
        self.assertEqual([r.id for r, _ in report.unpaired], ["k2", "later"])

    def test_conflicts_ambiguity_and_limits_do_not_consume_evidence(self):
        left, one, _, _, right = self.rows[:5]
        rows = [left, one, right]
        self.assertFalse(self.group(self.rows[:5], max_span=8 * MINUTE).starts)
        self.assertFalse(self.group(rows, max_gap=7 * MINUTE).starts)
        for extra in (replace(one, id="visitor"), replace(one, id="unsure", at=one.at + MINUTE, ambiguous=True),
                      replace(one, type="doorway_motion", id="reverse", at=one.at + MINUTE, ambiguous=True),
                      Observation("overlap", "bath-sensor", "occupancy", one.at - MINUTE, one.at + MINUTE)):
            report = self.group(rows + [extra], max_gap=10 * MINUTE)
            self.assertEqual({reason for r, reason in report.unpaired}, {"ambiguous"})
            self.assertEqual(len(report.unpaired), 4)
        with self.assertRaises(ValueError):
            self.group(rows + [replace(one, at=right.at)])
        with self.assertRaises(ValueError):
            replace(one, at=one.at.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            replace(one, type="occupancy", end=left.at)


if __name__ == "__main__":
    unittest.main()
