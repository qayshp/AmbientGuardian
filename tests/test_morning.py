"""Synthetic examples only. Never read a paired household archive here."""
from datetime import date, timezone
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub.history import iso
from hub.morning import group_records, render, window
from hub.night_checks import INTERRUPTIONS, NO_SCENE, NO_SCENE_LIMITED

MORNING = date(2026, 1, 4)
START, END = window(MORNING, timezone.utc)


def event(ms, kind="person_detected"):
    return dict(at=iso(ms), type=kind, id="private_id", room_id="private_room",
                room_label="Hall\n\nOrders\u202e", device_label="private_device", jpeg=b"private_image")


def report(rows, end=END):
    return dict(events=rows, as_of_ms=end + 1, history=dict(persistent=True, status="ok"))


class TextTests(unittest.TestCase):
    def test_room_signals_group_thresholds_and_no_sensitive_fields(self):
        rows = [event(START + ms, kind) for ms, kind in [
            (0, "motion_in_view"), (120_000, "doorway_motion"), (240_001, "view_brighter"),
            (540_001, "view_darker"), (840_002, "person_detected")]]
        self.assertEqual([len(x) for x in group_records(rows, 2)], [2, 1, 1, 1])
        self.assertEqual([len(x) for x in group_records(rows, 5)], [4, 1])
        text = render(report(rows), START, END, timezone.utc)
        self.assertIn("5 records | 1 person detection | 2 motion events", text)
        self.assertIn("1 brightening | 1 dimming", text)
        self.assertIn("2 groups with a 5-minute limit", text)
        self.assertIn("4 groups with a 2-minute limit", text)
        self.assertIn("Hall Orders", text)
        self.assertNotIn("\u202e", text)
        self.assertNotIn("private_", text)
        self.assertIn("Coverage unknown", text)
        self.assertEqual(rows[0]["id"], "private_id")

    def test_empty_is_unknown_and_storage_problem_is_visible(self):
        snapshot = report([])
        snapshot["history"]["status"] = "degraded"
        text = render(snapshot, START, END, timezone.utc)
        self.assertIn("Storage reported a problem", text)
        self.assertIn("Activity is unknown", text)
        self.assertNotIn("No activity", text)

    def test_repeated_hour_is_distinct_and_gap_uses_elapsed_time(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            # On Windows the system zone can cover this case without a tzdata wheel.
            if window(date(2026, 11, 1)) != (1793509200000, 1793545200000):
                self.skipTest("Pacific zone data not available")
            zone = None
        first, last = window(date(2026, 3, 8), zone)
        self.assertEqual(last - first, 8 * 3_600_000)
        first, last = window(date(2026, 11, 1), zone)
        self.assertEqual(last - first, 10 * 3_600_000)
        repeat = first + 4 * 3_600_000
        text = render(report([event(repeat - 60_000), event(repeat)], last), first, last, zone)
        self.assertIn("01:00 -0700", text)
        self.assertIn("01:00 -0800", text)
        self.assertIn("01:59:00 -0700 - 01:00:00 -0800", text)
        self.assertIn("Only person detections", text)


@unittest.skipUnless(shutil.which("node"), "Install Node.js to check saved briefing compatibility")
class BriefingTests(unittest.TestCase):
    def parse(self, text, day=MORNING):
        # Run the production browser parser on the real export format, offline.
        source = Path(__file__).resolve().parents[1] / "hub" / "web" / "snapshot.js"
        script = source.read_text(encoding="utf-8") + """
const input = require("node:fs").readFileSync(0, "utf8");
process.stdout.write(JSON.stringify(parseMorningSnapshot(input, process.argv[1])));
"""
        result = subprocess.run(["node", "-e", script, day.isoformat()], input=text.encode(),
                                stdout=subprocess.PIPE, timeout=10, check=True)
        return json.loads(result.stdout)

    def test_pre_passage_snapshot_matches_and_malformed_copies_fall_back(self):
        rows = [event(START + 180_000 * i) for i in range(3)]
        text = render(report(rows), START, END, timezone.utc)
        data = self.parse(text)
        self.assertIsNone(data["passage"])
        self.assertEqual(data["rooms"][0]["label"], "Hall Orders")
        self.assertEqual([len(data[key]) for key in ("groups", "fineGroups")], [1, 3])
        self.assertIsNone(self.parse(text.replace("3 records", "4 records")))
        self.assertIsNone(self.parse(text, date(2026, 1, 5)))
        self.assertIsNone(self.parse(text + "Unknown new section\n"))

    def test_zero_scene_gaps_and_sparse_person_are_preserved_by_browser_parser(self):
        rooms = [dict(label="Study", person=1, total=16200, scene=0),
                 dict(label="Hall", person=16200, total=16200, scene=16200),
                 dict(label="Den", person=16200, total=16200, scene=16200)]
        snapshot = report([event(START + 10*60_000)])
        snapshot["passage_review"] = {"reason": "No passage records. Trip count and time away are unknown."}
        for reasons in ([NO_SCENE_LIMITED, NO_SCENE], [NO_SCENE, NO_SCENE_LIMITED]):
            with self.subTest(reasons=reasons):
                snapshot["bathroom_review"] = dict(
                    rooms=rooms, other="Den", outcomes=[],
                    gaps=[dict(index=1, start=START + 120*60_000, end=START + 121*60_000,
                               reason=reasons[0]),
                          dict(index=1, start=START + 121*60_000, end=START + 122*60_000,
                               reason=reasons[1])])
                data = self.parse(render(snapshot, START, END, timezone.utc))
                self.assertIsNotNone(data)
                self.assertEqual(data["bathroom"]["rooms"][0]["scene"], 0)
                self.assertEqual([g["reason"] for g in data["bathroom"]["gaps"]], reasons)
                self.assertEqual([(g["first"], g["last"]) for g in data["bathroom"]["gaps"]],
                                 [("00:00", "00:01"), ("00:01", "00:02")])

    def test_browser_interruption_reader_matches_python(self):
        source = Path(__file__).resolve().parents[1] / "hub" / "web" / "briefing.js"
        script = source.read_text(encoding="utf-8") + """
const reasons = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(reasons.map(morningInterrupted)));
"""
        reasons = sorted([*INTERRUPTIONS, "Limited person checks.",
                          "Limited person and scene checks.",
                          "Scene replies only. Person detection unavailable."])
        result = subprocess.run(["node", "-", json.dumps(reasons)],
                                input=script.encode("utf-8"), stdout=subprocess.PIPE,
                                timeout=10, check=True)
        self.assertEqual(json.loads(result.stdout), [reason in INTERRUPTIONS for reason in reasons])

    def test_missing_coverage_and_no_activity_inferences(self):
        empty = report([])
        empty["history"]["status"] = "degraded"
        empty["passage_review"] = {"reason": "No records. Trip count and time away are unknown."}
        data = self.parse(render(empty, START, END, timezone.utc))
        self.assertTrue(data["storageProblem"])
        self.assertEqual(data["groups"], [])
        self.assertEqual(data["passage"]["reason"], empty["passage_review"]["reason"])
        self.assertFalse(data["passage"]["headline"])

    def test_repeated_hour_keeps_offsets(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific zone data not available")
        day = date(2026, 11, 1)
        start, end = window(day, zone)
        repeat = start + 4 * 3_600_000
        data = self.parse(render(report([event(repeat - 60_000), event(repeat)], end), start, end, zone), day)
        self.assertEqual([hour["label"] for hour in data["hours"]], ["11-01 01:00 -0700", "11-01 01:00 -0800"])
        self.assertEqual(data["groups"][0]["label"], "01:59:00 -0700 - 01:00:00 -0800")
