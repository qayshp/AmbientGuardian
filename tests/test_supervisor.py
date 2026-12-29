"""Only disposable local host profiles. No operator files, startup changes or cameras."""
from contextlib import closing
import json
import http.client
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import psutil

from hub.history import ArchiveSettingsError, History, iso
from hub.leases import lease
from hub.managed import HOST, KEY, PASSAGE, SETTINGS, SOURCES, demo, preflight
from hub.supervisor import (BUSY_PORT, DUPLICATE, HISTORY, PREREQUISITES, ROOT, STOPPED,
                            Supervisor, backoff, put, read)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class StateRead(unittest.TestCase):
    def test_retry_sees_replaced_state_and_stop(self):
        with (patch.object(Path, "read_text", side_effect=[PermissionError(), '{"enabled":false}']),
              patch("hub.supervisor.time.sleep") as wait):
            self.assertEqual(read(Path("intent.json")), {"enabled": False})
            wait.assert_called_once_with(.05)
        with (patch.object(Path, "read_text", side_effect=[PermissionError(), FileNotFoundError()]),
              patch("hub.supervisor.time.sleep")):
            self.assertEqual(read(Path("progress.json")), {})

    def test_persistent_denial_is_visible_and_bounded(self):
        with (patch.object(Path, "read_text", side_effect=PermissionError()) as reader,
              patch("hub.supervisor.time.sleep") as wait):
            with self.assertRaises(PermissionError):
                read(Path("progress.json"))
            self.assertEqual(reader.call_count, 5)
            self.assertEqual(wait.call_count, 4)


class ProfileTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "two words"
        self.port = free_port()
        demo(self.home, self.port)
        self.db = self.home / HISTORY
        self.host = Supervisor(self.home)
        self.authorized = {f"{n+1:024x}": b"fixture-only" for n in range(2)}
        with History(self.db) as history:
            for n, key in enumerate(self.authorized):
                event = dict(id=key, type="person_detected", at=iso(int(time.time()*1000)-60_000),
                             source_id="demo-a" if n == 0 else "demo-b", room="Historic",
                             label="Private example", direction=None)
                history.import_event(event, self.authorized[key])
        self.original = {name: (self.home / name).read_bytes() for name in (KEY, HOST, SETTINGS)}

    def preserved(self):
        for name, data in self.original.items():
            self.assertEqual((self.home / name).read_bytes(), data)
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as db:
            for key, content in self.authorized.items():
                row = db.execute("SELECT e.room,i.jpeg FROM events e JOIN images i ON i.id=e.id "
                                 "WHERE e.id=?", (key,)).fetchone()
                self.assertEqual(row, ("Historic", content))


class Controls(ProfileTest):
    def test_profile_needs_explicit_enable_and_persistent_stop_rejects_old_worker(self):
        self.assertEqual(self.host.status()["state"], "paused")
        self.assertEqual(self.host.watch(), 0)
        with self.assertRaises(FileExistsError):
            demo(self.home, self.port)
        with self.assertRaises(ValueError):
            Supervisor(Path("relative"))
        with self.assertRaises(ValueError):
            demo(ROOT / "never-create-this", self.port)
        self.host.change(True)
        self.assertEqual(self.host.status()["state"], "waiting_for_supervisor")
        key = self.host.generation()
        self.host.change(True)
        self.assertEqual(self.host.generation(), key)
        self.host.change(False)
        restarted = Supervisor(self.home)
        self.assertEqual(restarted.worker(key), STOPPED)
        self.assertEqual(restarted.watch(), 0)
        restarted.change(True)
        self.assertNotEqual(restarted.generation(), key)
        self.assertEqual(restarted.worker(key), STOPPED)
        self.preserved()

    def test_preflight_missing_or_replaced_inputs_never_provisions(self):
        self.host.change(True)
        key = self.host.generation()
        for name in (KEY, HOST, HISTORY, SETTINGS):
            with self.subTest(name=name):
                path = self.home / name
                moved = path.with_name("old")
                path.rename(moved)
                try:
                    self.assertEqual(self.host.worker(key), PREREQUISITES)
                    self.assertFalse(path.exists())
                finally:
                    moved.rename(path)
        path = self.home / KEY
        path.write_bytes(b"X"*40)
        self.assertEqual(self.host.worker(key), PREREQUISITES)
        path.write_bytes(self.original[KEY])
        with self.assertRaises(FileNotFoundError):
            History(self.home / "missing.sqlite3", expected_archive=b"missing")
        self.assertFalse((self.home / "missing.sqlite3").exists())
        self.preserved()

    def test_writer_rechecks_archive_and_consent_after_preflight(self):
        profile = preflight(self.home)
        for denied, identity in ((True, profile.archive_id), (False, b"other")):
            decisions = {"demo-a": not denied, "demo-b": True}
            with self.assertRaises(ArchiveSettingsError):
                History(self.db, decisions=decisions, expected_archive=identity)
            self.preserved()

    def test_stop_with_full_disk_drops_only_the_enable_marker(self):
        self.host.change(True)
        with patch("hub.supervisor.put", side_effect=OSError("disk full")):
            self.host.change(False)
        restarted = Supervisor(self.home)
        self.assertIsNone(restarted.generation())
        self.assertEqual(restarted.watch(), 0)
        self.preserved()

    def test_recover_hot_journal_under_exclusive_lease(self):
        # Simulate loss of an independent writer mid-transaction. Force dirty
        # pages to disk before exiting, so recovery really requires rollback.
        body = """import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA cache_size=1")
db.execute("BEGIN EXCLUSIVE")
db.execute("INSERT INTO settings VALUES ('interrupted', zeroblob(300000))")
os._exit(67)
"""
        with lease(self.host.writer) as own:
            self.assertTrue(own)
            failed = subprocess.run([sys.executable, "-B", "-c", body, str(self.db)], timeout=10)
            self.assertEqual(failed.returncode, 67)
        self.assertTrue(Path(str(self.db)+"-journal").is_file())
        self.host.change(True)
        self.assertEqual(self.host.status()["state"], "waiting_for_supervisor")
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM settings WHERE key='interrupted'").fetchone())
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
        self.preserved()

    def test_scope_and_consent_mismatch_preserve_history(self):
        self.host.change(True)
        key = self.host.generation()
        doc = json.loads(self.original[SETTINGS])
        doc["sources"][0]["event_images"] = False
        put(self.home / SETTINGS, doc)
        self.assertEqual(self.host.worker(key), PREREQUISITES)
        (self.home / SETTINGS).write_bytes(self.original[SETTINGS])
        put(self.home / HOST, dict(mode="demo", morning_reports=False, port=self.port))
        self.assertEqual(self.host.worker(key), PREREQUISITES)
        (self.home / HOST).write_bytes(self.original[HOST])
        self.preserved()

    def test_route_needs_opt_in_and_cannot_be_swapped_after_enable(self):
        route = dict(origin="Room A", passage="Room B", since="2026-01-01T00:00:00Z")
        self.assertIsNone(preflight(self.home).route)
        put(self.home / HOST, dict(mode="demo", port=self.port, morning_reports=True, passage_review=True))
        self.original[HOST] = (self.home / HOST).read_bytes()
        with self.assertRaises(ValueError):
            self.host.change(True)
        self.assertFalse((self.home / PASSAGE).exists())
        put(self.home / PASSAGE, route)
        self.host.change(True)
        self.assertEqual(preflight(self.home).route.origin, "Room A")
        put(self.home / PASSAGE, route | {"origin": "Historic"})
        self.original[PASSAGE] = (self.home / PASSAGE).read_bytes()
        self.assertEqual(self.host.worker(self.host.generation()), PREREQUISITES)
        self.assertNotIn("Historic", json.dumps(self.host.status()))
        self.preserved()

    def test_occupied_port_receives_no_probe_and_no_credentials(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(.1)
            port = listener.getsockname()[1]
            put(self.home / HOST, dict(mode="demo", port=port, morning_reports=True))
            self.host.change(True)
            self.assertEqual(self.host.worker(self.host.generation()), BUSY_PORT)
            with self.assertRaises(socket.timeout):
                listener.accept()
        (self.home / HOST).write_bytes(self.original[HOST])
        self.preserved()

    def test_paired_mode_stages_while_offline_and_rejects_unverified_forward(self):
        put(self.home / HOST, dict(mode="paired", port=self.port, morning_reports=False))
        rows = [dict(id="demo-"+suffix, url="https://fixture-"+suffix+".invalid/v1/frame",
                     token_file=suffix+".key", token_sha256=suffix*64) for suffix in ("a", "b")]
        put(self.home / SOURCES, dict(sources=rows))
        with patch("socket.create_connection", side_effect=AssertionError("No network during setup")):
            profile = preflight(self.home)
            self.assertTrue(all(binding.resolve() is None for _, _, binding in profile.sources))
            rows[0]["url"] = "http://127.0.0.1:9999/v1/frame"
            put(self.home / SOURCES, dict(sources=rows))
            with self.assertRaises(ValueError):
                preflight(self.home)
            self.assertIsNone(self.host.generation())

    def test_archive_lock_shared_with_dashboard_and_import_before_pairing(self):
        key = self.home / "must-not-create.key"
        with lease(self.host.writer) as own, socket.socket() as listener:
            self.assertTrue(own)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(.1)
            base = "http://127.0.0.1:" + str(listener.getsockname()[1])
            for module, args, code in (
                    ("hub.dashboard", ["--demo", "--history", str(self.db), "--viewer-token-file", str(key),
                                       "--settings", str(self.home / SETTINGS), "--port", str(self.port)], 2),
                    ("hub.history", ["--database", str(self.db), "--import-from", base,
                                     "--viewer-token-file", str(self.home / KEY)], 1)):
                result = subprocess.run([sys.executable, "-B", "-E", "-s", "-m", module, *args], cwd=ROOT,
                                        timeout=20, capture_output=True)
                self.assertEqual(result.returncode, code)
            self.assertIn(b"History import failed (ValueError)", result.stderr)
            self.assertFalse(key.exists())
            with self.assertRaises(socket.timeout):
                listener.accept()
        self.preserved()

    def test_previous_heartbeat_cannot_validate_another_writer_or_attempt(self):
        self.host.change(True)
        key = self.host.generation()
        now = time.time()
        put(self.host.ready, dict(at=now-1, generation=key))
        with lease(self.host.writer) as own:
            self.assertTrue(own)
            self.assertEqual(self.host.status()["state"], "writer_busy")
            put(self.host.progress, dict(generation=key, started=now))
            self.assertEqual(self.host.status()["state"], "starting")
            put(self.host.ready, dict(at=time.time(), generation=key))
            self.assertEqual(self.host.status()["state"], "running")

    def test_busy_leases_stale_and_redacted_status(self):
        self.host.change(True)
        key = self.host.generation()
        put(self.host.ready, dict(at=time.time(), generation=key))
        self.assertNotEqual(self.host.status()["state"], "running")
        with lease(self.host.watch_lock) as own, lease(self.host.writer) as writer:
            self.assertTrue(own and writer)
            self.assertEqual(self.host.worker(key), DUPLICATE)
            self.assertEqual(self.host.watch(), DUPLICATE)
            put(self.host.progress, dict(generation=key, started=time.time()-90, attempt="sensitive"))
            put(self.host.ready, dict(generation=key, at=time.time()-60))
            status = self.host.status()
            self.assertEqual(status["state"], "stalled")
            self.assertFalse(any(value in json.dumps(status) for value in
                                 ("sensitive", key, "two words", self.original[KEY].decode().strip())))
            self.host.change(False)
            self.assertEqual(self.host.status()["state"], "stopping")
        self.assertEqual(self.host.status()["state"], "paused")

    def test_clean_exit_crash_delayed_prerequisites_and_retry_cap(self):
        self.host.change(True)
        starts = []
        current = 0.
        def advance(seconds):
            nonlocal current
            current += seconds
        def exit_child(key):
            starts.append(current)
            if len(starts) == 8:
                self.host.change(False)
            return [0, 41, PREREQUISITES, BUSY_PORT][len(starts) % 4]
        with patch("hub.supervisor.time") as clock, patch.object(self.host, "launch", exit_child):
            clock.time.side_effect = clock.monotonic.side_effect = lambda: current
            clock.sleep.side_effect = advance
            self.assertEqual(self.host.watch(), 0)
        self.assertEqual([round(b - a) for a, b in zip(starts, starts[1:])], [2, 4, 8, 16, 32, 60, 60])
        self.assertEqual(backoff(60, 120), 2)
        self.assertEqual(self.host.status()["state"], "paused")
        self.preserved()


class ProcessRecovery(ProfileTest):
    """Only terminate the test's own recorded descendants, never a PID found by port."""
    def command(self, action):
        return [sys.executable, "-B", "-E", "-s", "-m", "hub.supervisor", "--home", str(self.home), action]

    def wait_for(self, condition, limit=30):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(.10)
        self.fail(f"Timed out waiting for disposable supervisor. Status {self.host.status()}")

    def watch(self):
        proc = subprocess.Popen(self.command("watch"), cwd=ROOT, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 15)
        self.addCleanup(self.host.change, False)
        return proc

    def owned(self, proc, record, field, action):
        details = read(record)
        self.assertEqual(details["generation"], self.host.generation())
        child = psutil.Process(details[field])
        parent = psutil.Process(proc.pid)
        self.assertIn(child, [parent] + parent.children(recursive=True))
        argv = child.cmdline()
        self.assertIn("hub.supervisor", argv)
        self.assertEqual(argv[argv.index("--home")+1:][:2], [str(self.home), action])
        return child

    def counts(self, child, *, check_review=False):
        # Verify the owner before sending even the disposable viewer key.
        self.assertTrue(child.is_running())
        listeners = [c for c in child.net_connections(kind="tcp") if c.status == psutil.CONN_LISTEN
                     and c.laddr.port == self.port and c.laddr.ip == "127.0.0.1"]
        self.assertEqual(len(listeners), 1)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request("GET", "/api/state", headers={
                "Authorization": "Bearer " + self.original[KEY].decode("ascii").strip()})
            reply = connection.getresponse()
            self.assertEqual(reply.status, 200)
            result = json.loads(reply.read())
            if check_review:
                end = int(time.time()*1000)
                connection.request("GET", f"/api/overnight?start={end-300000}&end={end}", headers={
                    "Authorization": "Bearer " + self.original[KEY].decode("ascii").strip()})
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(json.loads(response.read())["passage_review"]["method"], "passage-pairs-v1")
        finally:
            connection.close()
        self.assertTrue(result["demo"])
        self.assertEqual(result["history"]["status"], "ok")
        return result["sample_checks"]["demo-a"]["person_usable"]

    def test_rendered_watch_command_obeys_stop_without_registration(self):
        from tools.dashboard_startup import macos, windows
        if sys.platform == "win32":
            import xml.etree.ElementTree as ET
            exe = Path(sys.executable).with_name("pythonw.exe")
            task = ET.fromstring(windows(exe, ROOT, self.home, "S-1-5-21-123-456-789-1003"))
            action = task.find("{*}Actions/{*}Exec")
            command = '"{}" {}'.format(action.findtext("{*}Command"), action.findtext("{*}Arguments"))
            cwd = action.findtext("{*}WorkingDirectory")
        else:
            import plistlib
            job = plistlib.loads(macos(Path(sys.executable), ROOT, self.home))
            command, cwd = job["ProgramArguments"], job["WorkingDirectory"]

        def invoke():
            proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(proc.wait, 15)
            self.addCleanup(self.host.change, False)
            return proc

        self.assertEqual(invoke().wait(15), 0)
        self.assertFalse(self.host.status()["writer"])
        self.host.change(True)
        watch = invoke()
        self.wait_for(lambda: self.host.status()["state"] == "running")
        child = self.owned(watch, self.host.ready, "pid", "worker")
        self.wait_for(lambda: self.counts(child) > 0)
        self.assertEqual(invoke().wait(15), DUPLICATE)
        self.host.change(False)
        self.assertEqual(watch.wait(15), 0)
        self.assertEqual(invoke().wait(15), 0)
        self.assertEqual(self.host.status()["state"], "paused")
        self.assertFalse(self.host.status()["writer"])
        self.assertFalse(self.host.status()["watching"])
        self.preserved()

    def test_maintenance_drains_a_running_watcher_and_blocks_retry(self):
        from hashlib import sha256
        from tools.maintenance_files import Replacement, switch
        from tools.maintenance_hold import Handoff

        target, saved, staged = (self.home.parent / name for name in ("live", "prior", "candidate"))
        target.write_bytes(b"old")
        saved.write_bytes(b"old")
        staged.write_bytes(b"new")
        item = Replacement(target, saved, staged, sha256(b"old").hexdigest(), sha256(b"new").hexdigest())
        receipt = self.host.ops / "trial.json"
        change = Handoff(self.host, receipt, "fixture", [item])
        self.host.change(True)
        watcher = self.watch()
        self.wait_for(lambda: self.host.status()["state"] == "running")
        first = self.owned(watcher, self.host.ready, "pid", "worker")
        self.wait_for(lambda: self.counts(first) > 0)
        key = self.host.generation()
        put(receipt, dict(offer="fixture", phase="switching", plan=dict(generation=key)))
        change.pause()
        with change.drained(timeout=20):
            self.assertEqual(watcher.wait(10), 0)
            switch([item])
        self.assertEqual(self.watch().wait(10), 0)
        self.assertEqual(self.host.status()["state"], "maintenance")
        self.assertFalse(self.host.status()["writer"])
        put(receipt, dict(read(receipt), phase="restoring"))
        with change.drained(restore=True):
            switch([item], restore=True)
        put(receipt, dict(read(receipt), phase="restored", evidence={"fixture": True}))
        self.assertTrue(change.finish())
        self.assertEqual(self.host.worker(key), STOPPED)
        restarted = self.watch()
        self.wait_for(lambda: self.host.status()["state"] == "running")
        second = self.owned(restarted, self.host.ready, "pid", "worker")
        count = self.counts(second)
        self.wait_for(lambda: self.counts(second) > count)
        self.host.change(False)
        self.assertEqual(restarted.wait(15), 0)
        self.preserved()

    def test_process_loss_replacement_adoption_and_durable_stop(self):
        put(self.home / HOST, dict(mode="demo", port=self.port, morning_reports=True, passage_review=True))
        put(self.home / PASSAGE, dict(origin="Room A", passage="Room B", since="2026-01-01T00:00:00Z"))
        self.original[HOST] = (self.home / HOST).read_bytes()
        self.original[PASSAGE] = (self.home / PASSAGE).read_bytes()
        self.host.change(True)
        token = self.home / KEY
        temporary = token.with_name("delayed")
        token.rename(temporary)
        watch = self.watch()
        try:
            self.wait_for(lambda: self.host.status().get("reason") == "prerequisites")
            self.assertFalse(token.exists())
        finally:
            temporary.rename(token)
        self.wait_for(lambda: self.host.status()["state"] == "running")
        first = self.owned(watch, self.host.ready, "pid", "worker")
        self.wait_for(lambda: self.counts(first) > 0)
        self.assertEqual(subprocess.run(self.command("watch"), cwd=ROOT, timeout=10).returncode, DUPLICATE)
        self.assertEqual(first.pid, read(self.host.ready)["pid"])
        before = time.monotonic()
        first.kill()
        self.wait_for(lambda: self.host.status()["state"] == "running" and
                      read(self.host.ready).get("pid") not in (None, first.pid))
        elapsed = time.monotonic() - before
        second = self.owned(watch, self.host.ready, "pid", "worker")
        self.wait_for(lambda: self.counts(second) > 0)
        print(f"Disposable dashboard recovered in {elapsed:.2f} s after child loss with a prior startup retry.")
        self.preserved()
        self.owned(watch, self.host.progress, "watch_pid", "watch").kill()
        watch.wait(10)
        self.wait_for(lambda: not self.host.status()["watching"])
        self.assertTrue(second.is_running())
        adopted = self.watch()
        self.wait_for(lambda: self.host.status()["watching"])
        count = self.counts(second, check_review=True)
        self.wait_for(lambda: self.counts(second) > count)
        self.assertEqual(read(self.host.ready)["pid"], second.pid)
        self.assertEqual(subprocess.run(self.command("stop"), cwd=ROOT, timeout=10,
                                        stdout=subprocess.DEVNULL).returncode, 0)
        self.assertEqual(adopted.wait(15), 0)
        self.wait_for(lambda: not self.host.status()["writer"])
        self.assertEqual(self.host.status()["state"], "paused")
        self.assertEqual(subprocess.run(self.command("watch"), cwd=ROOT, timeout=10).returncode, 0)
        self.assertFalse(self.host.status()["writer"])
        self.preserved()
