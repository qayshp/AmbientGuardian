"""Check the worked example independently of the report and inference code."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).parent / "fixtures" / "overnight"
NIGHT = json.loads((ROOT / "worked_night.json").read_text(encoding="utf-8"))
EXPECTED = json.loads((ROOT / "expected.json").read_text(encoding="utf-8"))
MINUTE = timedelta(minutes=1)


def instant(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() != timedelta(hours=-8):
        raise ValueError("Every timestamp in this example needs the same explicit offset")
    return stamp


class WorkedNightTests(unittest.TestCase):
    def setUp(self):
        self.start = instant(NIGHT["window"]["start"])
        self.end = instant(NIGHT["window"]["end"])
        self.sources = {s["id"]: s for s in NIGHT["sources"]}
        self.events = {e["id"]: e for e in NIGHT["observations"]}
        self.at = {key: instant(e["at"]) for key, e in self.events.items()}

    def test_window_and_source_coverage(self):
        self.assertEqual(self.start.strftime("%H:%M"), "22:00")
        self.assertEqual(self.end.strftime("%H:%M"), "07:00")
        self.assertEqual(self.end - self.start, EXPECTED["window_minutes"] * MINUTE)
        self.assertEqual(EXPECTED["window_minutes"], 540)
        self.assertEqual(len(self.sources), len(NIGHT["sources"]))
        covered = {}
        for row in NIGHT["coverage"]:
            key = row["source_id"]
            self.assertNotIn(key, covered)
            self.assertEqual(row["capability"], self.sources[key]["capability"])
            spans = [(instant(s["start"]), instant(s["end"])) for s in row["spans"]]
            previous = self.start
            for start, end in spans:
                self.assertTrue(previous <= start < end <= self.end)
                previous = end
            if key == "hall-camera":
                self.assertEqual([t.strftime("%H:%M") for t in (spans[0][1], spans[1][0])],
                                 ["03:10", "03:40"])
            covered[key] = sum((end - start) / MINUTE for start, end in spans)
        self.assertEqual(set(covered), set(self.sources))
        self.assertEqual(covered, EXPECTED["covered_minutes"])
        self.assertEqual(covered, {"hall-camera": 510, "kitchen-camera": 540, "bath-sensor": 540})

    def test_evidence_references_and_elapsed_times(self):
        self.assertEqual(len(self.events), len(NIGHT["observations"]))
        rooms = {}
        for key, event in self.events.items():
            source = self.sources[event["source_id"]]
            rooms[key] = source["room"]
            self.assertEqual(event["type"], {"person": "person_detected", "occupancy": "occupancy"}[
                source["capability"]])
        inside = [key for key, t in self.at.items() if self.start <= t < self.end]
        self.assertEqual(EXPECTED["next_window"], ["k4"])
        self.assertEqual(self.at["k4"], self.end)
        self.assertEqual(rooms["k4"], "kitchen")
        self.assertCountEqual(inside + EXPECTED["next_window"], self.events)
        outings = EXPECTED["supported_outings"]
        self.assertEqual([o["destination"] for o in outings], ["kitchen", "bathroom"])
        self.assertEqual([o["hall_minutes"] for o in outings], [9, 8])
        linked = []
        for outing in outings:
            first, last = outing["hall"]
            self.assertEqual((rooms[first], rooms[last]), ("hall", "hall"))
            self.assertEqual(self.at[last] - self.at[first], outing["hall_minutes"] * MINUTE)
            for key in outing["evidence"]:
                self.assertEqual(rooms[key], outing["destination"])
                self.assertTrue(self.at[first] < self.at[key] < self.at[last])
            linked.extend(outing["hall"] + outing["evidence"])
        starts = [self.at[o["hall"][0]] for o in outings]
        self.assertEqual((starts[1] - starts[0]) / MINUTE, EXPECTED["minutes_between_starts"])
        self.assertEqual(EXPECTED["minutes_between_starts"], 114)
        self.assertEqual(EXPECTED["unpaired_hall"], ["h5"])
        self.assertEqual((rooms["h5"], self.at["h5"].strftime("%H:%M")), ("hall", "05:51"))
        self.assertCountEqual(inside, linked + EXPECTED["unpaired_hall"])

    def test_missing_return_preserves_the_occupancy_interval(self):
        case = EXPECTED["missing_return"]
        first, last = EXPECTED["supported_outings"][1]["hall"]
        self.assertEqual((case["hall_start"], case["remove"]), (first, last))
        reduced = self.events.copy()
        self.assertEqual(instant(reduced.pop(case["remove"])["at"]).strftime("%H:%M"), "01:20")
        self.assertIn(first, reduced)
        self.assertNotIn(last, reduced)
        self.assertIsNone(case["hall_minutes"])
        for events in (self.events, reduced):
            occupancy = {key: (instant(e["end"]) - self.at[key]) / MINUTE
                         for key, e in events.items() if e["type"] == "occupancy"}
            self.assertEqual(occupancy, {"b1": 6})
            self.assertEqual(occupancy, EXPECTED["occupancy_minutes"])
            self.assertEqual(occupancy, case["occupancy_minutes"])
        self.assertLess(instant(reduced["b1"]["end"]), self.at[last])
