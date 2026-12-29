"""Kill only spawned test children on disposable demo profiles and inert files."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import multiprocessing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from unittest.mock import patch

from hub.dashboard import Dashboard
from hub.history import iso
from hub.leases import lease
from hub.managed import DEMO, SETTINGS, demo, preflight
from hub.retention import change_policy
from hub.supervisor import HISTORY, STOPPED, Supervisor, put, read
from tools.maintenance_files import Replacement, switch, verify_installed
from tools.maintenance_hold import Handoff
from tools.maintenance_window import Window, run_once


START = datetime(2031, 1, 4, 9, 1, tzinfo=timezone.utc)
WINDOW = Window("demo-change", START.date(), START, START + timedelta(hours=1))


def sample(home, number):
    """Write only to the test profile. No polling or camera connections."""
    profile = preflight(home, writer_owned=True)
    sources = [(name, "http://127.0.0.1:1/v1/frame", "unused") for name in DEMO]
    app = Dashboard(sources, home / SETTINGS, True, history_path=home / HISTORY,
                    morning_reports=True, expected_archive=profile.archive_id)
    try:
        now = int(time.time() * 1000)
        if number == 2:
            rows = [dict(id=k, **v) for k, v in app.settings.items()]
            rows[0]["label"] = "Edited during handoff"
            app.set_settings(dict(sources=rows, version=app.version))
        store = app.state._timeline.archive
        photo = (Path(__file__).parent / "fixtures" / ("camera.jpg" if number == 1 else "chelsea.jpg")).read_bytes()
        event = dict(id=f"{number:024x}", type="view_brighter", source_id=DEMO[0],
                     at=iso(now-30000), label="Demo", room="Room A")
        if not store.import_event(event, photo):
            raise RuntimeError("Expected fresh test event")
        if number == 1:
            app.reports.check(app.overnight, now)
            name, = app.reports.status()["mornings"]
            return app.reports.folder / f"overnight-{name}.txt"
    finally:
        app.state.close()


class Trial:
    def __init__(self, home, items, failure="", barrier=None):
        self.host = Supervisor(home)
        self.receipt = self.host.ops / "receipt.json"
        self.handoff = Handoff(self.host, self.receipt, WINDOW.offer, items)
        self.failure = failure
        self.barrier = barrier

    def now(self):
        return START

    def gate(self, window):
        return bool(self.host.generation())

    def prepare(self):
        return dict(generation=self.host.generation())

    def activate(self, plan, window):
        self.handoff.pause()
        with self.handoff.drained():
            if self.barrier:
                arrived, proceed = self.barrier
                arrived.set()
                if not proceed.wait(25):
                    raise RuntimeError("Missing test peer")
            if not self.handoff.pending():
                raise RuntimeError("Operator Stop")
            if self.failure == "partial":
                move = os.replace

                def crash_after_rename(src, dst):
                    move(src, dst)
                    os._exit(73)

                with patch("tools.maintenance_files.os.replace", crash_after_rename):
                    switch(self.handoff.items)
            switch(self.handoff.items)
            sample(self.host.home, 2)
            if self.failure == "after-write":
                os._exit(74)

    def verify(self, plan):
        verify_installed(self.handoff.items)
        if self.failure == "unhealthy":
            raise ValueError("Simulated health failure")
        return {"fixture": True}

    def restore(self, plan):
        with self.handoff.drained(restore=True):
            switch(self.handoff.items, restore=True)
        return {"fixture": True}

    def run(self):
        with lease(self.host.ops / "installer.lock") as own:
            if not own:
                return "busy"
            phase = run_once(WINDOW, read(self.receipt), lambda row: put(self.receipt, row), self)
            if self.host.held() and phase in ("verified", "restored"):
                self.handoff.finish()
            return phase


def interrupt(home, items, failure, barrier):
    if multiprocessing.parent_process() is None or not home.parent.name.startswith("ag-handoff-"):
        raise ValueError("Only a disposable child")
    Trial(home, items, failure, barrier).run()


class CrashHandoff(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="ag-handoff-"))).resolve()
        self.home = self.root / "demo"
        demo(self.home, 8766)
        self.db = self.home / HISTORY
        change_policy(self.db, self.home / SETTINGS, enable=True)
        self.host = Supervisor(self.home)
        with lease(self.host.writer) as own:
            self.assertTrue(own)
            self.report = sample(self.home, 1)
        self.text = self.report.read_bytes()
        self.host.change(True)
        self.key = self.host.generation()
        self.items = []
        for name in ("app", "viewer"):
            dst, old, new = [self.root / (name + ext) for ext in (".live", ".old", ".new")]
            a, b = name.encode() + b"-old", name.encode() + b"-new"
            dst.write_bytes(a)
            old.write_bytes(a)
            new.write_bytes(b)
            self.items.append(Replacement(dst, old, new, sha256(a).hexdigest(), sha256(b).hexdigest()))
        self.trial = Trial(self.home, self.items)

    def crash(self, failure, code, compete=False):
        ctx = multiprocessing.get_context("spawn")
        barrier = (ctx.Event(), ctx.Event()) if compete else None
        child = ctx.Process(target=interrupt, args=(self.home, self.items, failure, barrier))
        child.start()
        try:
            if barrier:
                arrived, proceed = barrier
                self.assertTrue(arrived.wait(25))
                self.assertEqual(self.trial.run(), "busy")
                with lease(self.host.writer) as other:
                    self.assertFalse(other)
                self.assertEqual(self.host.worker(self.key), STOPPED)
                proceed.set()
            child.join(25)
            self.assertEqual(child.exitcode, code)
        finally:
            if child.is_alive():
                child.terminate()
                child.join(10)
            child.close()
        # The process locks have gone away. The persistent hold has not.
        host = Supervisor(self.home)
        self.assertEqual(host.status()["state"], "maintenance")
        self.assertFalse(read(host.intent)["enabled"])
        self.assertIsNone(host.generation())
        self.assertEqual(host.worker(self.key), STOPPED)
        with patch.object(host, "launch", side_effect=AssertionError("Mixed launch")):
            self.assertEqual(host.watch(), 0)
        with self.assertRaises(RuntimeError):
            host.change(True)

    def preserved(self):
        self.assertEqual(self.report.read_bytes(), self.text)
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            rows = db.execute("SELECT e.id,i.jpeg FROM events e JOIN images i USING(id) ORDER BY e.id")
            self.assertEqual(list(rows), [(f"{i:024x}", (Path(__file__).parent / "fixtures" / name).read_bytes())
                                          for i, name in enumerate(("camera.jpg", "chelsea.jpg"), 1)])
        self.assertIn(b"Edited during handoff", (self.home / SETTINGS).read_bytes())

    def test_process_loss_between_renames_does_not_launch_mixed_files(self):
        self.crash("partial", 73, compete=True)
        first, last = self.items
        self.assertEqual(first.target.read_bytes(), first.staged.read_bytes())
        self.assertEqual(last.target.read_bytes(), last.backup.read_bytes())
        first.staged.unlink()  # Recovery cannot depend on staging or a download.
        with patch.object(self.trial, "now", return_value=START + timedelta(days=1)):
            self.assertEqual(self.trial.run(), "restored")
        verify_installed(self.items, restored=True)
        self.assertTrue(self.host.generation())
        self.assertNotEqual(self.host.generation(), self.key)
        self.assertEqual(self.host.worker(self.key), STOPPED)
        self.assertEqual(self.trial.run(), "restored")

    def test_stop_after_crash_preserves_new_data_without_rearming(self):
        self.crash("after-write", 74)
        self.host.change(False)
        self.assertEqual(Trial(self.home, self.items).run(), "restored")
        self.assertEqual(Supervisor(self.home).status()["state"], "paused")
        self.assertIsNone(self.host.generation())
        self.preserved()

    def test_verified_change_rotates_generation(self):
        self.assertEqual(self.trial.run(), "verified")
        self.assertTrue(self.host.generation())
        self.assertNotEqual(self.host.generation(), self.key)
        self.assertFalse(self.host.held())
        verify_installed(self.items)
        self.preserved()

    def test_health_failure_reverts_software_only(self):
        self.trial.failure = "unhealthy"
        self.assertEqual(self.trial.run(), "restored")
        verify_installed(self.items, restored=True)
        self.assertTrue(self.host.generation())
        self.preserved()

    def pause(self):
        put(self.trial.receipt, dict(phase="switching", offer=WINDOW.offer, plan=self.trial.prepare()))
        self.trial.handoff.pause()

    def restored(self):
        put(self.trial.receipt, dict(read(self.trial.receipt), phase="restored", evidence={"fixture": True}))

    def test_drain_requires_both_leases_and_stop_wins_even_on_full_disk(self):
        self.pause()
        for path in (self.host.watch_lock, self.host.writer):
            with lease(path) as own:
                self.assertTrue(own)
                with self.assertRaises(RuntimeError), self.trial.handoff.drained():
                    self.fail("Still occupied")
        with self.trial.handoff.drained():
            self.assertTrue(self.trial.handoff.pending())
            with patch("hub.supervisor.put", side_effect=OSError("full")):
                self.host.change(False)
            self.assertFalse(self.trial.handoff.pending())
        self.assertFalse(self.host.intent.exists())
        with self.assertRaises(ValueError), self.trial.handoff.drained():
            self.fail("Stop must veto the pending switch")
        self.restored()
        self.assertFalse(self.trial.handoff.finish())
        self.assertEqual(self.host.status()["state"], "paused")

    def test_receipt_and_entire_target_set_required_before_release(self):
        self.pause()
        handoff = self.trial.handoff
        self.assertRaises(ValueError, handoff.finish)
        self.restored()
        stale = Handoff(self.host, self.trial.receipt, WINDOW.offer, self.items[:1])
        self.assertRaises(ValueError, stale.finish)
        last = self.items[-1]
        last.target.write_bytes(last.staged.read_bytes())
        self.assertRaises(ValueError, handoff.finish)
        last.target.write_bytes(last.backup.read_bytes())
        self.host.maintenance.write_text("{")
        self.assertRaises(ValueError, handoff.finish)
        self.assertRaises(RuntimeError, self.host.change, True)
        self.assertTrue(self.host.held())
        self.assertIsNone(self.host.generation())

    def test_lost_installer_before_disabling_intent_and_before_releasing_hold(self):
        put(self.trial.receipt, dict(phase="switching", offer=WINDOW.offer, plan=self.trial.prepare()))

        def first_only(path, value):
            if path == self.host.intent:
                raise OSError("Interrupted after saving the hold")
            put(path, value)

        with patch("tools.maintenance_hold.put", side_effect=first_only):
            self.assertRaises(OSError, self.trial.handoff.pause)
        self.assertIsNone(self.host.generation())
        self.assertFalse(self.trial.handoff.pending())
        self.restored()
        with patch.object(Path, "unlink", side_effect=OSError("Interrupted after saving fresh intent")):
            self.assertRaises(OSError, self.trial.handoff.finish)
        self.assertTrue(read(self.host.intent)["enabled"])
        self.assertIsNone(self.host.generation())
        self.assertTrue(Trial(self.home, self.items).handoff.finish())
        self.assertNotEqual(self.host.generation(), self.key)
        self.assertEqual(self.host.worker(self.key), STOPPED)

    def test_lost_marker_cannot_enable_a_pending_installation(self):
        self.pause()
        self.host.maintenance.unlink()
        self.assertRaises(RuntimeError, self.host.change, True)
        self.assertEqual(self.host.status()["state"], "maintenance")
        self.assertIsNone(self.host.generation())

    def test_broken_backup_requires_review(self):
        self.pause()
        self.items[-1].backup.write_bytes(b"wrong")
        self.assertEqual(self.trial.run(), "needs-review")
        self.assertEqual(self.trial.run(), "needs-review")
        self.assertRaises(ValueError, self.trial.handoff.finish)
        self.assertTrue(self.host.held())
        self.assertIsNone(self.host.generation())
