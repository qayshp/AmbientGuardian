"""Exercise unattended exports with disposable metadata and storage."""
from datetime import date, timezone
import http.client
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from hub.dashboard import Dashboard, DashboardServer
from hub.events import WindowTooLarge
from hub.history import iso
from hub.morning import DAY, window
from hub.report_store import MorningReports, RETENTION

TODAY = date(2026, 8, 28)
START, END = window(TODAY, timezone.utc)
DUE = END + 60_000
DAY_MS = 86_400_000


def fake(start, end):
    return dict(as_of_ms=end + 10, history=dict(persistent=True, status="ok"), events=[
        dict(at=iso(start), room_id="raw", type="view_brighter", room_label="Dining area")])


class ReportStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.history = self.root / "disposable.sqlite3"
        self.store = MorningReports(self.history, "fixture", zone=timezone.utc)
        self.key = TODAY.isoformat()
        self.path = self.store.folder / f"overnight-{TODAY}.txt"

    def test_start_before_deadline_restart_and_catch_up(self):
        self.assertEqual(self.store.check(fake, DUE - 1), "ready")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.store.status()["mornings"], [str(TODAY - DAY)])
        self.assertEqual(self.store.check(fake, DUE), "ready")
        original = self.path.read_bytes()
        self.assertIn(b"Dining area", original)
        calls = []

        def changed(start, end):
            calls.append((start, end))
            data = fake(start, end)
            data["events"] = []
            return data

        self.store = MorningReports(self.history, "fixture", zone=timezone.utc)
        self.assertEqual(self.store.check(changed, DUE + 3 * DAY_MS), "catching_up")
        self.assertEqual(self.store.check(changed, DUE + 3 * DAY_MS), "catching_up")
        self.assertEqual(self.store.check(changed, DUE + 3 * DAY_MS), "ready")
        self.assertEqual(self.store.check(changed, DUE + 3 * DAY_MS), "ready")
        self.assertEqual(calls, [window(TODAY + n * DAY, timezone.utc) for n in (3, 2, 1)])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(len(self.store.status()["mornings"]), 5)

    def test_transient_failure_no_incomplete_replacement_or_exception_details(self):
        for error, result in [(sqlite3.OperationalError("sensitive"), "error"), (WindowTooLarge(), "too_large")]:
            def failed(start, end):
                raise error
            self.assertEqual(self.store.check(failed, DUE), result)
            self.assertFalse(self.path.exists())
            self.assertNotIn("sensitive", json.dumps(self.store.status()))
        self.assertEqual(self.store.check(fake, DUE), "ready")
        original = self.path.read_bytes()
        with patch("hub.report_store.os.link", side_effect=OSError("full")):
            self.assertEqual(self.store.check(fake, DUE + DAY_MS), "error")
            self.assertFalse((self.store.folder / ".writing").exists())
        self.assertEqual(self.store.check(fake, DUE + DAY_MS), "ready")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(len(self.store.status()["mornings"]), 2)

    def test_expire_only_owned_data_and_bound_a_long_outage(self):
        self.store.check(fake, DUE)
        unrelated = self.store.folder / "notes.txt"
        unrelated.write_bytes(b"do not delete")
        with patch("hub.report_store.time.time", return_value=(START + RETENTION - 1)/1000):
            self.assertEqual(self.store.download(self.key), self.path.read_bytes())
        with patch("hub.report_store.time.time", return_value=(START + RETENTION)/1000):
            self.assertIsNone(self.store.download(self.key))
        self.store.check(fake, START + RETENTION)
        self.assertFalse(self.path.exists())
        self.assertEqual(unrelated.read_bytes(), b"do not delete")
        many = DUE + 300 * DAY_MS
        for _ in range(16):
            state = self.store.check(fake, many)
        self.assertEqual(state, "ready")
        self.assertEqual(len(self.store.status()["mornings"]), 15)
        self.assertEqual(len(list(self.store.folder.glob("*.txt"))), 16)

    def test_refuse_unmanaged_files_and_altered_reports(self):
        self.store.folder.mkdir()
        self.path.write_bytes(b"unmanaged")
        self.assertEqual(self.store.check(fake, DUE), "error")
        self.assertEqual(self.path.read_bytes(), b"unmanaged")
        self.path.unlink()
        self.assertEqual(self.store.check(fake, DUE), "ready")
        self.path.write_bytes(b"changed")
        with patch("hub.report_store.time.time", return_value=DUE/1000):
            self.assertIsNone(self.store.download(self.key))
        self.assertEqual(self.store.check(fake, START + RETENTION), "error")
        self.assertEqual(self.path.read_bytes(), b"changed")
        self.assertNotIn(self.key, self.store.status()["mornings"])
        self.assertIn(str(TODAY + 14 * DAY), self.store.status()["mornings"])

    def test_corrupted_index_or_unknown_path_is_not_a_file_request(self):
        self.store.check(fake, DUE)
        saved = self.path.read_bytes()
        self.store.index.write_bytes(b'{"format":1,"files":{"../../unsafe":[]},"first":"2026-12-25"}')
        self.assertEqual(self.store.check(fake, DUE), "error")
        self.assertIsNone(self.store.download("../../unsafe"))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_opt_in_only_and_requires_disk_history(self):
        settings = self.root / "settings.json"
        sources = [("demo", "http://127.0.0.1:1/v1/frame", "fixture-secret")]
        with self.assertRaises(ValueError):
            Dashboard(sources, settings, True, morning_reports=True)
        dashboard = Dashboard(sources, settings, False, history_path=self.history)
        self.addCleanup(dashboard.state.close)
        self.assertIsNone(dashboard.snapshot()["morning_reports"])
        self.assertFalse(self.store.folder.exists())

    def test_crash_after_initial_index_write_or_before_report_publish(self):
        self.store.folder.mkdir()
        pending = self.store.folder / ".writing"
        pending.write_text(json.dumps(dict(format=1, archive="fixture", first=self.key, files={})))
        self.assertEqual(self.store.check(fake, DUE), "ready")
        self.assertFalse(pending.exists())
        self.path.replace(pending)
        self.assertEqual(self.store.check(fake, DUE), "ready")
        self.assertFalse(pending.exists())
        self.assertIn(b"Dining area", self.path.read_bytes())

    def test_a_replacement_archive_at_the_same_path_cannot_serve_or_expire_old_reports(self):
        sources = [("demo", "http://127.0.0.1:1/v1/frame", "fixture-secret")]
        def open_dashboard():
            dashboard = Dashboard(sources, self.root / "settings.json", False,
                                  history_path=self.history, morning_reports=True)
            dashboard.reports.zone = timezone.utc
            return dashboard
        original = open_dashboard()
        try:
            self.assertEqual(original.reports.check(fake, DUE), "ready")
            saved = self.path.read_bytes()
        finally:
            original.state.close()
        restarted = open_dashboard()
        try:
            self.assertEqual(restarted.reports.check(fake, DUE), "ready")
        finally:
            restarted.state.close()
        self.history.rename(self.root / "previous.sqlite3")
        replacement = open_dashboard()
        self.addCleanup(replacement.state.close)
        self.assertEqual(replacement.reports.check(fake, DUE + RETENTION), "error")
        self.assertEqual(replacement.reports.status()["mornings"], [])
        self.assertIsNone(replacement.reports.download(self.key))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_background_worker_and_paired_download(self):
        dashboard = Dashboard([("demo", "http://127.0.0.1:1/v1/frame", "fixture-secret")],
                              self.root / "settings.json", False, history_path=self.history, morning_reports=True)
        self.addCleanup(dashboard.state.close)
        server = self.enterContext(DashboardServer(0, dashboard, "k" * 40))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        stop = threading.Event()
        with patch.object(dashboard, "_sample_loop", lambda s: s.wait(4)):
            worker = threading.Thread(target=dashboard.poll, args=(stop,), daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and dashboard.reports.status()["status"] == "starting":
                    time.sleep(.01)
                status = dashboard.snapshot()["morning_reports"]
                self.assertEqual(status["status"], "ready")
                self.assertNotIn(str(self.root), str(status))
                key, = status["mornings"]
            finally:
                stop.set()
                worker.join(2)
                self.assertFalse(worker.is_alive())

        def request(filename, status, headers=None):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                conn.request("GET", "/api/mornings/" + filename, headers=headers or {})
                response = conn.getresponse()
                self.assertEqual(response.status, status)
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                if status == 200:
                    self.assertEqual(response.getheader("Content-Type"), "text/plain; charset=utf-8")
                return response.read()
            finally:
                conn.close()

        auth = {"Authorization": "Bearer " + "k" * 40}
        request(key + ".txt", 401)
        request(key + "/context", 401)
        request(key + "/context", 403, dict(auth, Origin="https://foreign.example"))
        request(key + "/context", 404, auth)
        request(key + ".txt", 403, dict(auth, Origin="https://foreign.example"))
        for name in ("../settings.json", "1999-00-00.txt", key + ".txt?anything", "%2e%2e", ".guardian-mornings.json"):
            request(name, 404, auth)
        data = request(key + ".txt", 200, auth)
        self.assertEqual(data, (self.store.folder / f"overnight-{key}.txt").read_bytes())
        self.assertIn(b"Activity is unknown", data)
        self.assertNotIn(b"fixture-secret", data)
