"""Simulated clocks, fake Apple subscriptions and a delivery sink. No network."""
from datetime import datetime
from importlib.util import find_spec
import json
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import Mock, patch

from hub import morning_notice as notice


POLICY = {"host": "hub.example.ts.net", "login": "owner@example.invalid", "user": 10,
          "addresses": {"192.0.2.5": {"id": "phone"}, "192.0.2.6": {"id": "laptop"}}}
IDENTITY = {"Node": {"StableID": "phone", "User": 10},
            "UserProfile": {"ID": 10, "LoginName": POLICY["login"]}}
APPROVAL = {"host": POLICY["host"], "user": 10, "node": "phone", "title": "AmbientGuardian",
            "body": "Your morning report is ready. Tap to read it.", "route": "/#morning=",
            "hour": 9, "zone": "America/Los_Angeles"}


class MorningTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.clock = datetime(2030, 3, 10, 9, 0)
        self.send = Mock(return_value=201)
        self.available = Mock(return_value=True)
        self.identify = Mock(return_value=IDENTITY)
        self.args = (folder, folder / "policy.json", self.identify, self.available)
        self.n = self.make()
        notice.save(self.n.policy, POLICY)
        notice.save(self.n.approval, APPROVAL)
        notice.create_key(self.n.key)
        client = folder / "client.pem"
        notice.create_key(client)
        self.subscription = {"endpoint": "https://web.push.apple.com/" + secrets.token_urlsafe(70),
                             "keys": {"auth": secrets.token_urlsafe(16), "p256dh": notice.public_key(client)}}

    def make(self):
        return notice.MorningNotice(*self.args, sender=self.send, now=lambda: self.clock)

    def enroll(self):
        status = self.n.status("phone", {"subscription": self.subscription})
        self.assertTrue(status["active"])
        self.assertNotIn(self.subscription["endpoint"], json.dumps(status))

    def test_only_enrolled_device_and_fixed_apns_endpoint(self):
        self.assertIsNone(self.n.status("laptop", {"subscription": self.subscription}))
        self.assertFalse(self.n.status("phone")["active"])
        self.assertEqual(self.n.tick(), "not_enrolled")
        for endpoint in ("https://example.test/apple", "http://web.push.apple.com/" + "x"*20,
                         "https://web.push.apple.com.example.test/test", "https://web.push.apple.com/x?url=x"):
            with self.assertRaises(ValueError):
                self.n.status("phone", {"subscription": {**self.subscription, "endpoint": endpoint}})
        self.assertEqual(self.n.tick(), "not_enrolled")
        self.send.assert_not_called()

    def test_exact_date_only_after_ready_and_claim_survives_restart(self):
        self.enroll()
        self.clock = self.clock.replace(hour=8, minute=59)
        self.assertEqual(self.n.tick(), "outside_window")
        self.available.assert_not_called()
        self.clock = self.clock.replace(hour=9, minute=0)
        self.available.return_value = False
        self.assertEqual(self.n.tick(), "waiting_for_report")
        self.available.assert_called_once_with("2030-03-10")
        self.send.assert_not_called()
        self.available.return_value = True
        self.clock = self.clock.replace(minute=4)
        self.assertEqual(self.n.tick(), "accepted")
        self.send.assert_called_once_with(self.subscription, {"web_push": 8030, "notification": {
            "title": "AmbientGuardian", "body": "Your morning report is ready. Tap to read it.",
            "navigate": "https://hub.example.ts.net/#morning=2030-03-10"}}, self.n.key)
        self.assertEqual(self.make().tick(), "already_attempted")
        self.assertFalse(self.n.status("phone", {"subscription": None})["active"])
        self.enroll()
        self.assertEqual(self.n.tick(), "already_attempted")
        self.clock = self.clock.replace(day=11)
        self.assertEqual(self.n.tick(), "accepted")
        self.assertEqual(self.send.call_count, 2)

    def test_failure_cannot_duplicate_or_be_mistaken_for_receipt(self):
        self.enroll()
        self.send.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.n.tick()
        self.assertEqual(notice.load(self.n.state)["result"], "unknown")
        self.assertEqual(self.make().status("phone")["last_result"], "unknown")
        self.assertEqual(self.make().tick(), "already_attempted")
        self.send.assert_called_once()
        self.send.side_effect = None
        self.send.return_value = 410
        self.clock = self.clock.replace(day=11)
        self.assertEqual(self.n.tick(), "expired")
        self.assertFalse(self.n.status("phone")["active"])
        self.assertNotIn("recipient", notice.load(self.n.state))

    def test_revocation_before_contact_and_changed_approval(self):
        self.enroll()
        self.clock = self.clock.replace(minute=30)
        self.assertEqual(self.n.tick(), "outside_window")
        self.clock = self.clock.replace(minute=2)
        self.identify.return_value = {**IDENTITY, "Node": {"StableID": "replacement", "User": 10}}
        self.assertEqual(self.n.tick(), "not_authorized")
        self.identify.return_value = IDENTITY
        notice.save(self.n.approval, {**APPROVAL, "body": "changed"})
        self.assertEqual(self.n.tick(), "not_authorized")
        notice.save(self.n.approval, APPROVAL)
        notice.save(self.n.policy, {**POLICY, "addresses": {}})
        self.assertEqual(self.n.tick(), "not_authorized")
        notice.save(self.n.policy, POLICY)
        self.n.status("phone", {"subscription": None})
        self.assertEqual(self.n.tick(), "not_enrolled")
        self.send.assert_not_called()

    def test_missing_or_incomplete_claim_never_calls_sender(self):
        self.enroll()
        with patch.object(notice, "save", side_effect=OSError("no space")):
            with self.assertRaises(OSError):
                self.n.tick()
        self.send.assert_not_called()

    def test_report_check_cannot_run_past_deadline(self):
        self.enroll()
        def late(_):
            self.clock = self.clock.replace(minute=30)
            return True
        self.available.side_effect = late
        self.assertEqual(self.n.tick(), "outside_window")
        self.send.assert_not_called()

    @unittest.skipUnless(find_spec("pywebpush"), "requires the optional viewer environment")
    def test_signed_request_with_no_network_or_real_subscription(self):
        import requests
        payload = notice.message(POLICY["host"], "2030-03-10")

        def capture(session, request, **options):
            self.assertEqual(request.url, self.subscription["endpoint"])
            self.assertEqual(request.method, "POST")
            self.assertFalse(session.trust_env)
            self.assertFalse(options["allow_redirects"])
            self.assertTrue(options["verify"])
            self.assertEqual(request.headers["Content-Encoding"], "aes128gcm")
            self.assertTrue(request.headers["Authorization"].startswith("vapid "))
            self.assertEqual(int(request.headers["TTL"]), 3600)
            self.assertTrue(0 < len(request.body) < 4096)
            for text in (POLICY["host"], notice.TITLE, notice.BODY):
                self.assertNotIn(text.encode(), request.body)
            response = requests.Response()
            response.status_code = 201
            return response

        with (patch("socket.socket.connect", side_effect=AssertionError("offline test")),
              patch("requests.Session.send", autospec=True, side_effect=capture) as sent):
            self.assertEqual(notice.deliver(self.subscription, payload, self.n.key), 201)
            sent.assert_called_once()
