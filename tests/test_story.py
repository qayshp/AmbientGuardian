"""Synthetic checks for immutable reports, the optional replay and morning cutoff."""
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hub.dashboard import Dashboard
from hub.history import iso
from hub.morning import window
from hub.passage import Route
from hub.story import build, lines as story_lines


class StoryTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.day = date.today()-timedelta(days=1)
        self.start, self.end = window(self.day)
        self.dash = Dashboard([(k, "http://127.0.0.1:1/v1/frame", "synthetic") for k in "abc"],
                              root/"settings.json", False, history_path=root/"archive.sqlite3",
                              morning_route=Route("a", "b", 0, "c"), morning_reports=True)
        self.addCleanup(self.dash.state.close)
        self.dash.set_settings(dict(rooms=dict(a="Study", b="Hall", c="Loft"), sources=[
            dict(id=k, room=k, label="Private name", event_images=False, enabled=True) for k in "abc"]))
        self.n = 0

    def add(self, when, room="b", signal="motion_in_view"):
        self.n += 1
        self.dash.state._timeline.archive.import_event(dict(
            id=f"{self.n:024x}", source_id=room, room=room, label="Private name",
            at=iso(when), type=signal, direction=None))

    def write(self, legacy=False):
        def snapshot(a, b):
            report = self.dash.morning_snapshot(a, b)
            if legacy:
                report.pop("story")
            return report
        writer = self.dash.reports
        self.assertEqual(writer.check(snapshot, self.end + 60_000), "ready")
        return writer.download(str(self.day))

    def test_saved_night_stays_separate_from_the_700_to_845_update(self):
        self.add(self.end-5000)
        self.add(self.end, "c")
        self.add(self.end+105*60_000-1, "a")
        self.add(self.end+105*60_000, "b")
        saved = self.write()
        self.assertIn(b"1 motion event | Hall", saved)
        self.assertIn(b"Night in review | v2", saved)
        api = self.dash.morning_context(str(self.day))
        self.assertEqual(api["digest"], hashlib.sha256(saved).hexdigest())
        self.assertIn("Loft at 7:00 AM", api["morning"])
        self.assertIn("Study at 8:44 AM", api["morning"])
        self.assertNotIn("Hall", api["morning"])
        self.assertNotIn("story", api)
        self.assertIsNone(self.dash.morning_context(str(self.day+timedelta(days=1))))
        self.assertNotIn("Private name", json.dumps(api))
        self.assertEqual(saved, self.dash.reports.download(str(self.day)))

    def test_context_gates_examples_and_keeps_download_free_of_references(self):
        def allow(value):
            self.dash.set_settings(dict(rooms=dict(a="Study", b="Hall", c="Loft"), sources=[
                dict(id=k, room=k, label="Private name", event_images=value and k=="b", enabled=True)
                for k in "abc"]))
        allow(True)
        midnight = self.start + 7_200_000
        for offset in (70, 480):
            self.add(midnight + offset*1000)
            self.add(midnight + (offset+1)*1000, "b", "person_detected")
            self.dash.state._timeline.archive.attach(f"{self.n:024x}", b"synthetic")
        self.add(midnight + 200000, "c", "person_detected")
        saved = self.write()
        def read():
            return self.dash.morning_context(str(self.day))
        with patch.object(self.dash.state, "event_image", side_effect=AssertionError):
            result = read()
        item, = result["passageActivity"]["items"]
        photos = result["stills"][item["key"]]
        self.assertEqual([p["id"] for p in photos], [f"{i:024x}" for i in (2, 4)])
        self.assertTrue(item["interrupted"])  # This fixture has no scheduled checks.
        self.assertEqual(result["week"]["rows"][0]["passage"], {"count": 1, "pairs": []})
        self.assertNotIn(photos[0]["id"].encode(), saved)
        self.assertNotIn("Private name", json.dumps(result))
        self.assertNotIn(photos[0]["id"], json.dumps(result["week"]))
        self.assertNotIn("stills", self.dash.morning_context(str(self.day), include_stills=False))
        allow(False)
        self.assertNotIn("stills", read())
        self.assertEqual(self.dash.reports.download(str(self.day)), saved)
        self.add(midnight+300000)
        self.assertNotIn("passageActivity", read())
        self.dash.reports._file(str(self.day)).write_bytes(saved+b"changed")
        self.assertIsNone(self.dash.morning_context(str(self.day)))

    def test_replay_cannot_promote_or_replace_a_saved_result(self):
        for s, signal in [(120, "view_brighter"), (140, "person_detected"), (156, "motion_in_view"),
                          (180, "view_darker"), (590, "view_brighter"), (600, "person_detected"),
                          (610, "motion_in_view"), (620, "view_darker")]:
            self.add(self.start+s*1000, signal=signal)
        saved = self.write(legacy=True)
        self.assertNotIn(b"Night in review", saved)
        context = self.dash.morning_context(str(self.day))
        story = context["story"]
        selected = context["week"]["rows"][0]
        self.assertEqual((selected["possible"], selected["review"]), (None, 1))
        self.assertTrue(story["replay"])
        self.assertEqual([t["status"] for t in story["trips"]], ["Review"])
        self.assertNotIn("Private name", json.dumps(story))
        self.assertEqual(story["tracks"][1]["bins"][0], "B")
        decided = saved.replace(b"\nNo matching pairs\n", b"\n1 passage pair\n")
        with patch.object(self.dash.reports, "download", return_value=decided):
            self.assertNotIn("story", self.dash.morning_context(str(self.day)))
        self.add(self.start+300_000, "c")
        self.assertNotIn("story", self.dash.morning_context(str(self.day)))
        self.assertEqual(saved, self.dash.reports.download(str(self.day)))

    def test_motion_periods_and_elapsed_gap_use_exact_times(self):
        for ms in (0, 899_999, 1_799_999, 9_000_000):
            self.add(self.start+ms)
        self.add(self.start+1_200_000, "c", "person_detected")
        self.add(self.start+9_000_100, "c", "person_detected")
        story = self.dash.morning_snapshot(self.start, self.end)["story"]
        self.assertEqual([p["motion"] for p in story["periods"]], [2, 1, 1])
        self.assertEqual([p["duration"] for p in story["pauses"]], ["15 min", "2 hr 0 min"])
        self.assertEqual(story["tracks"][2]["bins"][1], "P")
        self.assertIn("Loft", story["summary"])
        self.assertNotIn("slept", story["summary"])

    def test_chart_coverage_separates_person_scene_missing_and_unknown(self):
        checks = dict(rooms=[
            dict(label="Study", total=16200, person=16200, scene=16200),
            dict(label="Hall", total=16200, person=0, scene=16200),
            dict(label="Loft", total=0, person=0, scene=0)], gaps=[
            dict(index=2, start=self.start + 15*60_000, end=self.start + 30*60_000,
                 reason="Scene replies only. Person detection unavailable."),
            dict(index=2, start=self.start + 30*60_000, end=self.start + 45*60_000,
                 reason="No usable person checks or scene replies."),
            dict(index=2, start=self.start + 45*60_000, end=self.start + 60*60_000,
                 reason="Person checks available. No scene replies."),
            dict(index=1, start=self.start + 60*60_000, end=self.start + 75*60_000,
                 reason="Limited person checks.")])
        # A recorded signal in a scene-only quarter-hour stays visible.
        ev = dict(room_id="b", room_label="Hall", type="motion_in_view",
                  at=iso(self.start + 20*60_000), id="1", source_id="b")
        story = build(dict(events=[ev], history=dict(status="ok")), self.start, self.end,
                      ("a", "b", "c"), checks, {})
        self.assertEqual(story["tracks"][0]["coverage"], "pppps" + "p"*31)
        self.assertEqual(story["tracks"][1]["coverage"], "psmpp" + "p"*31)
        self.assertEqual(story["tracks"][2]["coverage"], "?"*36)
        self.assertEqual(story["tracks"][1]["bins"][1], "M")
        # A replay or missing checks cannot claim usable person coverage.
        replay = build(dict(events=[], history=dict(status="ok")), self.start, self.end,
                       ("a", "b", "c"), checks, {}, replay=True)
        self.assertEqual(replay["tracks"][1]["coverage"], "?"*36)
        missing = build(dict(events=[], history=dict(status="ok")), self.start, self.end,
                        ("a", "b", "c"), dict(rooms=checks["rooms"], gaps=[]), {})
        self.assertEqual(missing["tracks"][0]["coverage"], "p"*36)
        text = "\n".join(story_lines(story))
        self.assertIn("Checks | psmp", text)

    def test_signal_only_and_degraded_are_not_destination_estimates(self):
        report = dict(history=dict(status="degraded"), events=[
            dict(room_id="b", room_label="Hall", type=kind, at=iso(self.start+n*60_000), id=str(n), source_id="b")
            for n, kind in [(0, "view_brighter"), (1, "person_detected"), (2, "view_darker"),
                            (5, "view_brighter"), (6, "person_detected"), (7, "view_darker")]])
        checks = dict(rooms=[dict(label=k, total=0, person=0, scene=0) for k in "abc"], gaps=[])
        story = build(report, self.start, self.end, ("a", "b", "c"), checks, {})
        self.assertFalse(story["trips"] or story["periods"] or story["pauses"])
        self.assertIn("no motion", story["summary"])
