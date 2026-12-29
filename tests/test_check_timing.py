"""Set known delays through the actual camera and room code. No network or live inputs."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from experiments.feed_freshness import FreshnessWindow
from hub.core import Camera
from hub.rooms import RoomState


class StageTests(unittest.TestCase):
    def setUp(self):
        self.jpeg = (Path(__file__).parent / "fixtures" / "walk.jpg").read_bytes()
        self.settings = {"a": dict(label="Test", room="Demo", enabled=True)}
        self.state = RoomState(self.settings, now=0)
        self.detector = Mock()
        self.camera = Camera("a", "http://127.0.0.1:1", "fixture", self.detector, max_age_ms=2000)
        self.window = FreshnessWindow()
        self.window.observe(self.read(0))
        self.tick = 0

    def read(self, now):
        return dict(self.state.snapshot(now, timings=True), settings_version=1)

    def sample(self, seq, source_ms=160, request_ms=300, work_ms=100, publish_ms=50,
               *, basis="image-delivery", dim=False, present=False):
        self.tick += 4
        n, _ = self.state.begin_round({"a"}, now=self.tick)
        self.detector.analyze.side_effect = ValueError("low_contrast") if dim else None
        self.detector.analyze.return_value = present, .43, {"inference": 3}
        header = ("private-session", seq, seq * 4000, source_ms, basis, False, True, [])
        times = [0, request_ms / 1000, (request_ms + work_ms) / 1000]
        with patch("hub.core.pull", return_value=(header, self.jpeg)), \
                patch("hub.core.time.perf_counter", side_effect=times):
            row, _ = self.camera.dashboard_sample()
        at = self.tick + times[-1]
        now = at + publish_ms / 1000
        self.state.observe("a", row, now=now, sampled_at=at, wall=1000 + now, poll_round=n)
        self.window.observe(self.read(now))
        return self.window.summary()[0]

    def test_each_stage_accounts_for_its_own_delay(self):
        for i, name in enumerate(("source_age", "request", "after_receipt", "publication")):
            self.window = FreshnessWindow()
            self.window.observe(self.read(i * 4 + 3))
            amounts = [100, 200, 300, 400]
            amounts[i] += 800
            result = self.sample(i + 1, *amounts, present=bool(i % 2))
            measured = result["stage_mean_ms"]["image-delivery"]["usable"]
            self.assertEqual(measured[name], amounts[i])
            self.assertEqual(measured["count"], 1)
            self.assertEqual(sum(v for k, v in measured.items() if k != "count"), 1800)
            self.assertEqual(result["age_median_ms"], 1800)
            self.assertEqual(result["person_usable"], 1)
            self.assertNotRegex(str(result), "private-session|Demo|positive|negative|inference")

    def test_distinct_failures_basis_and_usable_results_do_not_mix(self):
        self.sample(1, source_ms=1701)
        self.sample(2, source_ms=1650)
        self.sample(3, source_ms=1580)
        self.sample(4, dim=True)
        self.sample(5, basis="sensor-realtime")
        self.sample(6, publish_ms=150)
        self.sample(7, publish_ms=250)
        result = self.sample(7, publish_ms=350)
        totals = result["stage_mean_ms"]
        self.assertEqual(totals["sensor-realtime"]["usable"]["count"], 1)
        sums = totals["image-delivery"]
        self.assertEqual(set(sums), {"usable", "arrival", "processing", "publication", "low_contrast", "repeat"})
        self.assertEqual(sums["usable"], dict(count=2, source_age=160, request=300, after_receipt=100, publication=200))
        self.assertEqual(sums["repeat"]["publication"], 350)
        self.assertEqual((result["slots"], result["scene_received"], result["person_usable"]), (8, 4, 3))
        self.assertEqual(result["reads"], dict(other=5, current=3, low_contrast=1, expired=0))
        self.assertEqual(self.read(33)["source_health"]["a"]["losses"],
                         dict(arrival=1, processing=1, publication=1, repeat=1))

    def test_busy_lost_and_late_workers_never_create_timings_or_delay_peer(self):
        state = RoomState({**self.settings, "b": dict(label="Peer", room="Other", enabled=True)}, now=0)
        row = dict(person_visible=False, session="fake", time_basis="image-delivery",
                   health="ok", freshness="fresh", age_upper_ms=500, timings_ms=dict(request=10, processing=50))
        for i in range(1, 4):
            n, _ = state.begin_round({"a", "b"} if i != 2 else {"b"}, now=i * 2)
            if i == 2:
                state.observe("a", dict(row, sequence=1, capture_elapsed_ms=1),
                              poll_round=n-1, sampled_at=3.9, now=4.1)
            if i == 3:
                state.observe("a", dict(health="unpaired"), poll_round=n, sampled_at=6, now=6.1)
            state.observe("b", dict(row, sequence=i, capture_elapsed_ms=i),
                          poll_round=n, sampled_at=i * 2, now=i * 2 + .1)
        health = state.snapshot(6.2, timings=True)["source_health"]
        self.assertEqual(health["a"]["losses"], dict(deadline=1, busy=1, unpaired=1))
        self.assertEqual(health["a"]["stage_us"], {})
        self.assertEqual(health["b"]["stage_us"]["image-delivery"]["usable"]["count"], 3)

    def test_reset_and_copy_semantics(self):
        self.sample(1)
        before = self.read(5)
        self.assertNotIn("stage_us", self.state.snapshot(5)["source_health"]["a"])
        self.sample(2)
        sums = before["source_health"]["a"]["stage_us"]["image-delivery"]["usable"]
        self.assertEqual(sums["count"], 1)
        sums["count"] = 622
        self.assertEqual(self.read(9)["source_health"]["a"]["stage_us"]["image-delivery"]["usable"]["count"], 2)
        self.state.configure({"a": dict(self.settings["a"], room="Updated")}, now=10)
        self.assertEqual(self.read(10)["source_health"]["a"]["stage_us"], {})
        self.assertEqual(RoomState(self.settings).snapshot(timings=True)["source_health"]["a"]["stage_us"], {})
        with self.assertRaises(ValueError):
            self.window.observe(self.read(10))

    def test_missing_or_invalid_timings_do_not_change_a_result(self):
        for i, timing in enumerate((None, {}, {"request": "hidden"}, dict(request=True, processing=2),
                                    dict(request=100, processing=99), dict(request=1, processing=999),
                                    dict(request=float("nan"), processing=20)), 1):
            n, _ = self.state.begin_round({"a"}, now=i * 2)
            row = dict(health="ok", freshness="fresh", person_visible=False, age_upper_ms=90,
                       sequence=i, capture_elapsed_ms=i, session="x", time_basis="image-delivery", timings_ms=timing)
            self.state.observe("a", row, now=i * 2 + .1, sampled_at=i * 2, poll_round=n)
            state = self.read(i * 2 + .1)
            self.assertEqual(state["sample_checks"]["a"]["person_usable"], i)
            self.assertEqual(state["source_health"]["a"]["stage_us"], {})

    def test_operator_windows_reject_missing_reset_and_mismatched_totals(self):
        self.sample(1)
        for change in ("missing", "reset", "extra", "decrease", "invalid"):
            with self.subTest(change=change):
                window = FreshnessWindow()
                window.observe(self.read(5))
                after = self.read(6)
                health = after["source_health"]["a"]
                sums = health["stage_us"]["image-delivery"]["usable"]
                if change == "missing":
                    del health["stage_us"]
                elif change == "reset":
                    health["stage_us"].clear()
                elif change == "extra":
                    sums["count"] += 1
                elif change == "decrease":
                    sums["request"] -= 1
                else:
                    sums["request"] = False
                with self.assertRaises(ValueError):
                    window.observe(after)
