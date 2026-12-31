"""Invented rooms and clock, disposable enrollment and blocked delivery."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from importlib.util import find_spec
import json
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import Mock, patch

from hub import camera_notice as camera, morning_notice as push, tailnet_viewer as viewer

HOST = "hub.example.ts.net"
POLICY = dict(host=HOST, login="test@example.invalid", user=3,
              addresses={"192.0.2.5": {"id": "phone"}, "192.0.2.6": {"id": "laptop"}})
TARGETS = {"a": {"name": "Study", "room": "one"}, "b": {"name": "Den", "room": "two"}}


class CameraAlerts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.identity = Mock(return_value={"Node": {"StableID": "phone", "User": 3},
                                          "UserProfile": {"ID": 3, "LoginName": POLICY["login"]}})
        self.now = datetime(2030, 1, 1, 23, 50)
        self.send = Mock(return_value=201)
        self.clock = 0
        self.collector = [1, 100.0]
        self.args = folder, folder / "policy.json", self.identity, lambda day: True
        self.n = self.worker()
        push.save(self.n.policy, POLICY)
        push.save(self.n.approval, dict(host=HOST, user=3, node="phone", title=push.TITLE,
                                        body=push.BODY, route=push.ROUTE, zone=push.ZONE, hour=9))
        push.create_key(self.n.key)
        push.create_key(folder / "client.pem")
        self.sub = dict(endpoint="https://web.push.apple.com/" + secrets.token_urlsafe(60),
                        keys=dict(auth=secrets.token_urlsafe(16), p256dh=push.public_key(folder / "client.pem")))
        status = self.n.status("phone", {"subscription": self.sub})
        self.assertFalse(status["camera_eligible"])
        self.sid = status["subscription_id"]
        self.grant = camera.approval(POLICY, self.n._read()["recipient"], TARGETS, named=True)
        push.save(self.n.camera.approval, self.grant)
        self.assertFalse(self.n.status("phone")["camera"])
        self.preference(camera=True)
        self.source = dict(id="a", room="one", enabled=True, status="unknown")
        self.snapshot = dict(demo=False, sources=[self.source, dict(id="b", room="two", enabled=True)],
                             rooms={"one": "Study", "two": "Den"}, sample_checks={}, source_health={})
        self.health = dict(losses={"repeat": 0}, last_reply_s=0, consecutive=0, gap=False)
        self.snapshot["source_health"]["a"] = self.health
        self.snapshot["source_health"]["b"] = dict(self.health, losses={})
        self.snapshot["sample_checks"]["a"] = dict(total=1, interrupted=0)
        self.snapshot["sample_checks"]["b"] = dict(total=1, interrupted=0)
        self.sample = lambda: (self.collector, self.snapshot)
        blocker = patch("socket.socket.connect", side_effect=AssertionError("network disabled"))
        blocker.start()
        self.addCleanup(blocker.stop)

    def worker(self):
        worker = push.MorningNotice(*self.args, sender=self.send, now=lambda: self.now)
        worker.camera.clock = lambda: self.clock
        return worker

    def preference(self, **change):
        return self.n.status("phone", dict(change, subscription_id=self.sid))

    def step(self, age, *, lost=0, elapsed=10, advance=True):
        self.clock += elapsed
        for key, slot in self.snapshot["sample_checks"].items():
            if key == "b" or advance:
                slot["total"] += elapsed // 2
        self.health.update(last_reply_s=age, consecutive=self.health["consecutive"] + lost if lost else 0)
        self.health["gap"] = self.health["consecutive"] >= 3
        self.health["losses"]["repeat"] += lost
        return self.n.camera.tick(self.sample)

    def before_gap(self):
        self.step(0)
        for age in range(10, 600, 10):
            self.step(age, lost=5)
        self.send.assert_not_called()

    def gap(self):
        self.before_gap()
        return self.step(600, lost=5)

    def hold(self, polls=13):
        for _ in range(polls):
            self.step(.3)

    def assert_alert(self, index, body):
        args, kwargs = self.send.call_args_list[index]
        self.assertEqual(args, (self.sub, {"web_push": 8030, "notification": {
            "title": "AmbientGuardian", "body": body, "navigate": "https://" + HOST + "/#overview"}}, self.n.key))
        self.assertEqual(kwargs, {"ttl": 60})

    def test_cross_midnight_repeats_scene_recovery_and_two_minutes(self):
        self.before_gap()
        self.now = datetime(2030, 1, 2, 0, 0)
        self.assertEqual(self.step(600, lost=5), "accepted")
        self.assert_alert(0, "The Study camera hasn't sent an update for 10 minutes. Tap to check.")
        self.source.update(status="unknown", scene_supported=True, reason="Low contrast")
        self.hold(12)
        self.assertEqual(self.send.call_count, 1)
        self.step(.2)
        self.assert_alert(1, "The Study camera is sending updates again. Tap to check.")
        self.hold()
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(push.load(self.n.camera.state)["incidents"], {})

    def test_short_gaps_peer_only_flapping_and_hidden_loss_in_hold(self):
        self.before_gap()
        self.step(.4)
        self.send.assert_not_called()
        self.gap()
        self.hold(10)
        for t in range(10, 670, 10):
            self.step(t, lost=5)
        self.assertEqual(self.send.call_count, 1)
        self.hold(12)
        self.health["losses"]["repeat"] += 1  # Last reply looks healthy.
        self.hold(12)
        self.assertEqual(self.send.call_count, 1)
        self.hold(2)
        self.assertEqual(self.send.call_count, 2)

    def test_never_reporting_disabled_stopped_reassigned_demo_and_stalled(self):
        self.step(None, lost=5)
        self.step(None, lost=5)
        self.step(601, lost=5)  # Already down when first observed.
        self.before_gap()
        self.step(600, advance=False)
        self.step(610, lost=5)
        self.before_gap()
        self.step(665, lost=38, elapsed=76)  # Missing observer polls.
        for change in (dict(enabled=False), dict(status="stopped"), dict(room="two")):
            self.before_gap()
            original = self.source.copy()
            self.source.update(change)
            self.step(600, lost=5)
            self.source.update(original)
        self.before_gap()
        self.snapshot["rooms"]["one"] = "Different room"
        self.step(600, lost=5)
        self.snapshot["demo"] = True
        with self.assertRaises(ValueError):
            self.step(610, lost=5)
        self.send.assert_not_called()

    def test_restarts_duplicates_and_approval_revoked_during_read(self):
        self.before_gap()
        second = self.worker()
        second.camera.tick(self.sample)
        self.clock += 10
        self.snapshot["sample_checks"]["a"]["total"] += 5
        self.health.update(last_reply_s=600, consecutive=300)
        self.health["losses"]["repeat"] += 5
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda w: w.camera.tick(self.sample), [self.n, second]))
        self.n = self.worker()
        self.step(610, lost=5)
        self.hold(7)
        self.n = self.worker()
        self.hold(10)
        self.assertEqual(self.send.call_count, 1)
        self.hold(4)
        self.assertEqual(self.send.call_count, 2)
        self.send.reset_mock()
        self.before_gap()

        def revoke():
            self.preference(camera=False)
            return self.sample()
        self.assertEqual(self.n.camera.tick(revoke), "changed")
        self.send.assert_not_called()

    def test_no_manufactured_recovery_after_collector_restart_disable_or_failure(self):
        self.gap()
        self.collector = [2, 200.0]
        self.hold(15)
        self.assertEqual(self.send.call_count, 1)
        self.send.reset_mock()
        self.gap()
        self.source["enabled"] = False
        self.step(610, lost=5)
        self.source["enabled"] = True
        self.hold(15)
        self.assertEqual(self.send.call_count, 1)
        self.send.reset_mock()
        self.before_gap()
        with self.assertRaises(OSError):
            self.n.camera.tick(Mock(side_effect=OSError()))
        self.step(600, lost=5)
        self.send.assert_not_called()

    def test_ambiguous_delivery_never_repeats_or_sends_recovery(self):
        self.send.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.gap()
        self.assertEqual(push.load(self.n.camera.state)["incidents"]["a"]["result"], "unknown")
        self.n = self.worker()
        self.step(610, lost=5)
        self.hold(15)
        self.send.assert_called_once()
        self.send.reset_mock(side_effect=True)
        self.send.return_value = 503
        self.assertEqual(self.gap(), "rejected")
        self.hold(15)
        self.send.assert_called_once()

    def test_simultaneous_outages_have_separate_claims(self):
        # Both see the same synthetic transport failure. Only one is acknowledged.
        self.snapshot["source_health"]["b"] = self.health
        self.send.side_effect = [TimeoutError(), 201, 201]
        with self.assertRaises(TimeoutError):
            self.gap()
        self.assertEqual(self.send.call_count, 2)
        self.assert_alert(1, "The Den camera hasn't sent an update for 10 minutes. Tap to check.")
        self.hold(15)
        self.assertEqual(self.send.call_count, 3)
        self.assert_alert(2, "The Den camera is sending updates again. Tap to check.")

    def test_claim_required_phone_binding_and_invalid_subscription(self):
        self.before_gap()
        with patch.object(push, "save", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.step(600, lost=5)
        self.send.assert_not_called()
        self.identity.return_value["Node"]["StableID"] = "different"
        self.assertEqual(self.gap(), "revoked")
        self.send.assert_not_called()
        self.identity.return_value["Node"]["StableID"] = "phone"
        self.hold(15)
        self.send.return_value = 410
        self.assertEqual(self.gap(), "expired")
        self.assertNotIn("recipient", self.n._read())
        self.assertFalse(push.load(self.n.camera.state)["enabled"])

    def test_separate_switches_same_endpoint_preserve_morning_claim(self):
        self.now = datetime(2030, 1, 2, 9, 0)
        original = self.n.state.read_bytes()
        self.assertFalse(self.preference(camera=False)["camera"])
        self.assertEqual(self.n.state.read_bytes(), original)
        self.assertEqual(self.n.camera.tick(Mock(side_effect=AssertionError())), "off")
        self.assertEqual(self.n.tick(), "accepted")
        self.assertEqual(self.send.call_args.args[1], push.message(HOST, "2030-01-02"))
        self.assertTrue(self.preference(camera=True)["camera"])
        self.assertFalse(self.preference(morning=False)["morning"])
        self.assertEqual(self.worker().tick(), "already_attempted")
        self.now = datetime(2030, 1, 3, 9, 1)
        self.assertEqual(self.worker().tick(), "not_enrolled")
        self.assertTrue(self.n.status("phone")["camera"])
        self.assertTrue(self.preference(morning=True)["morning"])
        self.assertEqual(self.n.tick(), "accepted")
        self.assertTrue(self.preference(camera=False)["morning"])
        self.assertFalse(self.preference(morning=False)["active"])
        self.assertEqual(self.n._read(), dict(day="2030-01-03", result="accepted"))

    def test_camera_is_last_category_and_stale_controls_cannot_replace(self):
        for value in ({"subscription": None}, {"subscription": self.sub},
                      {"camera": True, "subscription_id": "stale"},
                      {"morning": 1, "subscription_id": self.sid},
                      {"camera": True, "route": "/other", "subscription_id": self.sid}):
            with self.assertRaises(ValueError):
                self.n.status("phone", value)
        self.assertIsNone(self.n.status("laptop", {"camera": True, "subscription_id": self.sid}))
        self.assertTrue(self.preference(morning=False)["active"])
        self.assertFalse(self.preference(camera=False)["active"])
        self.assertNotIn("recipient", self.n._read())

    def test_exact_pinned_templates_approval_change_and_generic(self):
        for bad in ("", "https://test", "Study\n", "A\u202eB", "A"*65, "Room📷"):
            self.assertFalse(camera.room_name(bad))
        for name, replacement in (("route", "/other"), ("title", "New"), ("node", "laptop"),
                                  ("gap_seconds", 1), ("subscription_id", "new")):
            push.save(self.n.camera.approval, {**self.grant, name: replacement})
            self.assertEqual(self.n.camera.tick(self.sample), "off")
        self.assertFalse(self.n.status("phone")["camera_eligible"])
        generic = camera.approval(POLICY, self.n._read()["recipient"], TARGETS, named=False)
        push.save(self.n.camera.approval, generic)
        self.assertFalse(self.n.status("phone")["camera"])
        self.preference(camera=True)
        self.gap()
        self.assert_alert(0, "A camera hasn't sent an update for 10 minutes. Tap to check.")
        self.hold()
        self.assert_alert(1, "A camera is sending updates again. Tap to check.")

    def test_verified_worker_and_no_event_details_returned(self):
        worker = {"kind": "household", "pid": 1, "created": 20}
        body = json.dumps({**self.snapshot, "events": [{"type": "example"}]}).encode()
        with patch.object(viewer, "fetch", return_value=(200, body)) as fetch:
            with patch.object(viewer, "read", side_effect=[worker, worker]):
                ident, data = viewer.camera_sample("key", "record")
            self.assertEqual(ident, [1, 20])
            self.assertNotIn("events", data)
            fetch.assert_called_once_with("/api/state", viewer.JSON, False, "key", "record")
            with patch.object(viewer, "read", side_effect=[worker, dict(worker, created=21)]):
                with self.assertRaises(ValueError):
                    viewer.camera_sample("key", "record")

    @unittest.skipUnless(find_spec("pywebpush"), "requires the optional viewer environment")
    def test_signed_short_ttl_without_delivery(self):
        import requests
        reply = requests.Response()
        reply.status_code = 201
        with patch("requests.Session.send", autospec=True, return_value=reply) as send:
            self.n.sender = push.deliver
            self.gap()
            packet = send.call_args.args[1]
            self.assertEqual(packet.headers["TTL"], "60")
            self.assertEqual(packet.headers["Content-Encoding"], "aes128gcm")
            for term in (b"Study", b"overview", HOST.encode()):
                self.assertNotIn(term, packet.body)
