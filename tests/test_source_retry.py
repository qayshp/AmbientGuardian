"""Deterministic dashboard polling tests with no external connections."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from hub.dashboard import Dashboard, dashboard_sources, main
from hub.guardianhub import read_config
from hub.pairing import Binding


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.folder / "sources.json"
        self.url = "http://127.0.0.1:23001/v1/frame"
        self.source = ("a", self.url, "test-only")
        self.server = Dashboard([self.source], self.folder / "settings", False)
        self.addCleanup(self.server.state.close)
        self.stop = threading.Event()
        self.cameras = {}
        self.enterContext(patch("hub.dashboard.detector_for", return_value=None))
        self.camera = self.enterContext(patch("hub.dashboard.Camera")).return_value

    def tick(self, at):
        with patch("hub.dashboard.time.monotonic", return_value=at):
            n, revisions = self.server.state.begin_round({"a"})
            self.server.sample(self.source, self.cameras, revisions["a"], n, self.stop)
            return self.server.snapshot()["sources"][0]

    def test_backoff_caps_and_resets_without_replaying_a_positive(self):
        fail = dict(health="source_unreachable", freshness="unknown", error="transport_error")
        read = self.camera.dashboard_sample
        read.return_value = fail, None
        for i, at in enumerate((0, 2, 6, 14, 30, 60, 90), 1):
            self.assertEqual(self.tick(at)["status"], "unknown")
            self.assertEqual(self.tick(at + .8)["status"], "unknown")
            self.assertEqual(read.call_count, i)
        read.return_value = (dict(health="ok", freshness="fresh", age_upper_ms=10,
                                  time_basis="fixture-production", sequence=1, capture_elapsed_ms=1,
                                  session="fresh", person_visible=True), None)
        self.assertEqual(self.tick(120)["status"], "positive")
        read.return_value = fail, None
        self.assertEqual(self.tick(122)["status"], "unknown")
        self.assertEqual(self.tick(124)["status"], "unknown")
        self.assertEqual(read.call_count, 10)
        self.stop.set()
        self.tick(200)
        self.assertEqual(read.call_count, 10)

    def test_rejected_authorization_and_low_contrast_are_different(self):
        read = self.camera.dashboard_sample
        read.return_value = dict(health="source_unreachable", error="http_401"), None
        self.assertEqual(self.tick(0)["reason"], "Source authorization failed")
        self.assertNotIn("a", self.cameras)
        self.assertEqual(self.tick(1)["reason"], "Source authorization failed")
        self.assertEqual(read.call_count, 1)
        read.return_value = dict(health="unusable_frame", error="low_contrast"), None
        self.assertEqual(self.tick(2)["reason"], "Too little contrast")
        self.tick(3)
        self.assertEqual(read.call_count, 3)

    def test_backoff_counts_skips_separately_and_recovery_requires_a_fresh_result(self):
        read = self.camera.dashboard_sample
        read.return_value = dict(health="source_unreachable", freshness="unknown"), None
        self.tick(0)
        self.tick(2)
        self.tick(4)
        health = self.server.state.snapshot(now=4)["source_health"]["a"]
        self.assertEqual((health["backoff"], health["consecutive"], health["retry_in_s"]), (1, 3, 2))
        self.assertEqual(health["losses"], {"source_unreachable": 2, "retry": 1})
        self.assertTrue(health["gap"])
        self.assertEqual(read.call_count, 2)
        read.return_value = dict(health="ok", freshness="fresh", age_upper_ms=20,
                                 time_basis="fixture-production", sequence=1, capture_elapsed_ms=1,
                                 session="new", person_visible=False), None
        self.tick(6)
        health = self.server.state.snapshot(now=6.5)["source_health"]["a"]
        self.assertEqual((health["recoveries"], health["backoff"], health["last_reply_s"]), (1, 1, .5))
        self.assertIsNone(health["retry_in_s"])

    def test_stalled_source_scene_recovery_and_repeat_preserve_peer_and_history(self):
        clock = self.enterContext(patch("hub.dashboard.time.monotonic", return_value=0))
        wall = self.enterContext(patch("hub.dashboard.time.time", return_value=1_719_999_999))
        peer = ("b", "http://127.0.0.1:23002/v1/frame", "test-peer")
        server = Dashboard([self.source, peer], self.folder / "pair", False)
        self.addCleanup(server.state.close)
        cameras = {"a": self.camera, "b": Mock()}
        first = dict(health="ok", freshness="fresh", age_upper_ms=300, time_basis="fixture-production",
                     session="fixture", sequence=1, capture_elapsed_ms=1000, person_visible=True, scene_supported=True)

        def sample(at, reply, *, peer_visible=False):
            clock.return_value = at + 1  # The first frame postdates startup.
            wall.return_value = 1_720_000_000 + at
            cameras["a"].dashboard_sample.return_value = reply, None
            cameras["b"].dashboard_sample.return_value = dict(
                first, sequence=at + 1, capture_elapsed_ms=(at + 1) * 1000, person_visible=peer_visible), None
            n, revisions = server.state.begin_round(cameras)
            for source in server.sources:
                server.sample(source, cameras, revisions[source[0]], n, self.stop)
            clock.return_value += .5
            result = server.snapshot()
            self.assertEqual(result["source_health"]["b"]["last_reply_s"], .5)
            return result

        initial = sample(0, first)
        failure = dict(health="source_unreachable", freshness="unknown")
        sample(3, failure)
        delayed = sample(4, failure)["source_health"]["a"]
        self.assertFalse(delayed["gap"])
        self.assertEqual((delayed["consecutive"], delayed["retry_in_s"]), (2, .5))
        self.assertEqual(self.camera.dashboard_sample.call_count, 2)
        # A network reply with the old frame cannot end the interruption.
        gap = sample(18, first, peer_visible=True)
        health = gap["source_health"]["a"]
        self.assertTrue(health["gap"])
        self.assertEqual((health["consecutive"], health["last_reply_s"]), (3, 18.5))
        self.assertEqual(gap["current"]["room"], server.settings["b"]["room"])
        self.assertEqual([event["source_id"] for event in gap["events"]], ["b", "a"])
        self.assertEqual(gap["events"][1:], initial["events"])

        scene = dict(first, sequence=2, capture_elapsed_ms=21000, health="unusable_frame",
                     error="low_contrast", person_visible=None)
        recovered = sample(20, scene)
        self.assertFalse(recovered["source_health"]["a"]["gap"])
        self.assertEqual(recovered["sources"][0]["status"], "unknown")
        self.assertTrue(recovered["sources"][0]["scene_supported"])
        self.assertIsNone(recovered["current"]["room"])
        repeat = sample(22, scene)
        health = repeat["source_health"]["a"]
        self.assertEqual((health["consecutive"], health["recoveries"], health["last_reply_s"]), (1, 1, 2.5))
        self.assertEqual(health["last_recovery_s"], 2.5)
        self.assertIsNone(repeat["sources"][0]["scene_supported"])
        disabled = server.set_settings({"sources": [dict(item, id=key, enabled=key != "a")
                                                    for key, item in server.settings.items()]})
        self.assertEqual(disabled["sources"][0]["status"], "disabled")
        self.assertNotIn("a", disabled["source_health"])
        self.assertEqual(disabled["source_health"]["b"], repeat["source_health"]["b"])
        self.assertEqual(disabled["events"], gap["events"])
        self.assertEqual(disabled["last_seen"]["at"], gap["last_seen"]["at"])

    def test_slow_post_request_pairing_check_cannot_extend_a_sighting(self):
        binding = Mock(spec=Binding)
        self.server.bindings["a"] = binding
        self.camera.token = "test-only"
        self.camera.dashboard_sample.return_value = dict(
            health="ok", freshness="fresh", age_upper_ms=1850, time_basis="fixture-production",
            sequence=1, capture_elapsed_ms=1, session="new", person_visible=True, scene_supported=True), None
        with patch("hub.dashboard.time.monotonic", return_value=1) as clock:
            n, _ = self.server.state.begin_round({"a"})
            def resolve():
                if self.camera.dashboard_sample.called:
                    clock.return_value = 1.3
                return "test-only"
            binding.resolve.side_effect = resolve
            self.server.sample(self.source, self.cameras, 0, n, self.stop)
            result = self.server.snapshot()
        self.assertIsNone(result["last_seen"])
        self.assertIsNone(result["current"]["room"])
        self.assertEqual(result["sample_checks"]["a"]["scene_received"], 0)
        self.assertEqual(result["source_health"]["a"]["consecutive"], 1)
        self.assertEqual(result["source_health"]["a"]["losses"], {"publication": 1})

    def test_waiting_to_publish_counts_towards_age_and_drops_evidence(self):
        self.server.settings["a"]["event_images"] = True
        self.camera.dashboard_sample.return_value = dict(
            health="ok", freshness="fresh", age_upper_ms=1950, time_basis="fixture-production",
            sequence=1, capture_elapsed_ms=1, session="new", person_visible=True, scene_supported=True), b"test"
        state = self.server.state
        publish = state.observe
        with patch("hub.dashboard.time.monotonic", return_value=7.) as clock:
            n, _ = state.begin_round({"a"})
            def delayed(*args, **kwargs):
                clock.return_value += .1
                return publish(*args, **kwargs)
            with patch.object(state, "observe", delayed), patch.object(state, "claim_evidence") as fetch:
                self.server.sample(self.source, self.cameras, 0, n, self.stop)
                fetch.assert_not_called()
            result = self.server.snapshot()
        self.assertEqual(result["source_health"]["a"]["losses"], {"publication": 1})
        self.assertIsNone(result["last_seen"])
        self.assertIsNone(result["current"]["room"])
        self.assertEqual(result["sample_checks"]["a"]["scene_received"], 0)
        self.assertEqual(result["sample_checks"]["a"]["person_usable"], 0)

    def test_stop_during_resolution_or_request_discards_late_results(self):
        binding = Mock(spec=Binding)
        self.server.bindings["a"] = binding
        def halt():
            self.stop.set()
            return "test-only"
        binding.resolve.side_effect = halt
        with patch.object(self.server.state, "observe") as observe:
            self.tick(0)
            self.camera.dashboard_sample.assert_not_called()
            self.stop.clear()
            binding.resolve.side_effect = None
            binding.resolve.return_value = "test-only"
            def late(images):
                self.stop.set()
                return dict(health="ok", freshness="fresh"), b"late"
            self.camera.dashboard_sample.side_effect = late
            self.tick(2)
            observe.assert_not_called()

    def test_disappearing_pairing_drops_the_inflight_result(self):
        binding = Mock(spec=Binding)
        self.server.bindings["a"] = binding
        binding.resolve.side_effect = ["test-only", "test-only", None]
        self.camera.dashboard_sample.return_value = dict(health="ok", freshness="fresh"), b"late"
        self.assertEqual(self.tick(0)["reason"], "Waiting for source pairing")
        self.camera.dashboard_sample.assert_called_once()
        self.assertNotIn("a", self.cameras)
        self.assertEqual(self.server.event_page()["events"], [])

    def test_pairing_revoked_during_detector_load_sends_no_request(self):
        binding = Mock(spec=Binding)
        self.server.bindings["a"] = binding
        binding.resolve.side_effect = ["test-only", None]
        self.assertEqual(self.tick(0)["reason"], "Waiting for source pairing")
        self.camera.dashboard_sample.assert_not_called()

    def test_stop_during_credential_check_cancels_evidence_fetch(self):
        binding = Mock(spec=Binding)
        self.server.bindings["a"] = binding
        def halt():
            self.stop.set()
            return self.camera.token
        binding.resolve.side_effect = halt
        self.server.fetch_images("a", 0, self.camera, ("key", ("session", 1)), self.stop)
        self.camera.event_image.assert_not_called()

    def test_bad_route_or_ambiguous_bindings_fail_before_polling(self):
        first = dict(id="a", url=self.url, token_env="AG_TEST_A")
        other = dict(id="b", url="http://127.0.0.1:23002/v1/frame", token_env="AG_TEST_B")
        for rows in ([first, first], [first, dict(other, url=self.url)],
                     [first, dict(other, token_env="AG_TEST_A")],
                     [dict(first, token_file="a.key")], [dict(first, token_sha256="unknown")],
                     [dict(first, token_env="AMBIENTGUARDIAN_VIEWER_TOKEN")],
                     [dict(first, url="http://192.0.2.1/v1/frame")],
                     [dict(first, url="http://127.0.0.1:99999/v1/frame")],
                     [dict(id="a", url=self.url, token_file="missing-pin")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.config.write_text(json.dumps({"sources": rows}))
                dashboard_sources(self.config)
        self.config.write_text(json.dumps({"sources": [first]}))
        with patch.dict(os.environ, {"AG_TEST_A": ""}):
            self.assertIsNone(dashboard_sources(self.config)[0][2].resolve())
            with self.assertRaises(ValueError):
                read_config(self.config)  # Diagnostics still require all credentials.

    def test_dashboard_cannot_create_a_viewer_key_at_a_node_token_path(self):
        shared = self.folder / "private.key"
        source = dict(id="a", url=self.url, token_file="private.key", token_sha256="f"*64)
        self.config.write_text(json.dumps({"sources": [source]}))
        argv = ["dashboard", "--config", str(self.config), "--viewer-token-file", str(shared)]
        with (patch("hub.dashboard.private_directory", return_value=self.folder),
              patch.object(sys, "argv", argv), patch.dict(os.environ, {}, clear=True),
              patch("hub.dashboard.DashboardServer") as server,
              redirect_stderr(io.StringIO()), self.assertRaises(SystemExit)):
            main()
        self.assertFalse(shared.exists())
        server.assert_not_called()
