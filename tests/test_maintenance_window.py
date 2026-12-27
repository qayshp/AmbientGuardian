import unittest
from datetime import date, datetime, timedelta, timezone

from tools.maintenance_window import Window, run_once


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2027, 1, 6)
        self.start = datetime(2027, 1, 6, 9, 5, tzinfo=timezone(timedelta(hours=-8)))
        self.window = Window("test", self.day, self.start, self.start + timedelta(minutes=25))
        self.clock = self.start
        self.log = {}
        self.steps = []
        self.receipt = self.day
        self.saved = self.day
        self.enrolled = True

    def now(self):
        return self.clock

    def gate(self, window):
        return window.permits(self.clock, saved=self.saved, accepted=self.receipt, enrolled=self.enrolled)

    def prepare(self):
        self.steps.append("preflight")
        return {"previous": "original"}

    def activate(self, plan, window):
        self.assertEqual(self.log["phase"], "switching")
        self.assertEqual(plan, self.log["plan"])
        self.steps.append("switch")

    def verify(self, plan):
        self.steps.append("verify")
        return {"sources": 3}

    def advance(self):
        return run_once(self.window, self.log.copy(), self.log.update, self)

    def restore(self, plan):
        self.assertEqual(plan["previous"], "original")
        self.steps.append("restore")
        return {"restored": True}

    def test_wait_for_both_then_never_replay(self):
        self.clock -= timedelta(seconds=1)
        self.assertEqual(self.advance(), "early")
        self.clock = self.start.astimezone(timezone.utc)
        for self.saved, self.receipt, self.enrolled in [
                (None, self.day, True), (self.day, None, True),
                (self.day, self.day - timedelta(days=1), True),
                (self.day, self.day, False)]:
            self.assertEqual(self.advance(), "waiting")
        self.assertFalse(self.steps)
        self.enrolled = True
        for _ in range(2):
            self.assertEqual(self.advance(), "verified")
        self.assertEqual(self.steps, ["preflight", "switch", "verify"])

    def test_window_closes_while_preparing(self):
        def wait():
            self.clock = self.window.closes
            return {}
        self.prepare = wait
        self.assertEqual(self.advance(), "waiting")
        self.assertEqual(self.advance(), "expired")
        self.clock = self.start
        self.assertEqual(self.advance(), "expired")
        self.assertFalse(self.steps)

    def test_lost_approval(self):
        def withdraw():
            self.enrolled = False
        self.prepare = withdraw
        self.assertEqual(self.advance(), "waiting")
        self.assertFalse(self.steps)

    def test_health_failure_quarantines(self):
        def fail(plan):
            raise ValueError("sensitive")
        self.verify = fail
        self.assertEqual(self.advance(), "restored")
        self.assertNotIn("sensitive", str(self.log))
        self.assertEqual(self.advance(), "restored")
        self.assertEqual(self.steps, ["preflight", "switch", "restore"])

    def test_crash_after_claim(self):
        def crash(*args):
            raise SystemExit
        self.activate = crash
        with self.assertRaises(SystemExit):
            self.advance()
        self.clock += timedelta(days=1)
        self.assertEqual(self.advance(), "restored")
        self.assertEqual(self.steps, ["preflight", "restore"])

    def test_recovery_blocked_or_interrupted(self):
        def fail(*args):
            raise ValueError
        self.log.update(phase="switching", plan={}, offer="test")
        self.restore = fail
        for _ in range(2):
            self.assertEqual(self.advance(), "needs-review")
        self.log.update(phase="restoring")
        self.assertEqual(self.advance(), "needs-review")
        self.assertFalse(self.steps)

    def test_wrong_offer_and_failed_journal(self):
        with self.assertRaises(ValueError):
            run_once(self.window, {"offer": "other"}, self.log.update, self)
        def fail(_):
            raise OSError
        with self.assertRaises(OSError):
            run_once(self.window, {}, fail, self)
        self.assertEqual(self.steps, ["preflight"])

    def test_require_zone_and_single_day(self):
        with self.assertRaises(ValueError):
            self.window.timing(self.clock.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            Window("x", self.day, self.start, self.start + timedelta(days=1))
