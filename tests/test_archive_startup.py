"""Disposable offline archives for startup and consent regressions."""
from contextlib import closing, contextmanager, redirect_stderr
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from hub.dashboard import Dashboard, DashboardServer, main
from hub.history import History, import_dashboard, iso


class ArchiveStartupTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.settings = directory / "settings.json"
        self.archive = directory / "history.sqlite3"
        self.routes = [(name, f"http://127.0.0.1:{i}/v1/frame", "test-only")
                       for i, name in enumerate(("a", "b", "c"), 1)]
        self.roster = [dict(id=name, label=name, room=f"room-{name}", enabled=True, event_images=True)
                       for name, _, _ in self.routes]

    def save(self, rows):
        self.settings.write_text(json.dumps({"sources": rows}), encoding="utf-8")

    @contextmanager
    def start(self, routes=None):
        dashboard = Dashboard(self.routes if routes is None else routes, self.settings,
                              False, history_path=self.archive)
        try:
            yield dashboard
        finally:
            dashboard.state.close()

    def contents(self):
        with closing(sqlite3.connect(self.archive.as_uri() + "?mode=ro", uri=True)) as db:
            events = db.execute("SELECT * FROM events ORDER BY id").fetchall()
            images = dict(db.execute("SELECT id, jpeg FROM images"))
            return events, images

    def seed(self, *, legacy=False):
        self.save(self.roster)
        if not legacy:
            with self.start():
                pass  # Register the complete roster first.
        with History(self.archive) as history:
            for i, row in enumerate(self.roster):
                event = dict(id=f"{i:024x}", at=iso(int(time.time()*1000)-1000), type="view_darker",
                             source_id=row["id"], label=row["label"], room=f"previous-{i}")
                history.import_event(event, f"synthetic-{i}".encode())
        events, images = self.contents()
        self.assertEqual((len(events), len(images)), (3, 3))
        return events, images

    def refused(self, original, routes=None):
        with self.assertRaisesRegex(ValueError, "(?i)settings|sources?|roster|consent|event_images"):
            with self.start(routes):
                self.fail("Ambiguous settings opened a persistent dashboard")
        self.assertEqual(self.contents(), original)

    def test_new_installation_defaults_to_no_images(self):
        with self.start() as dashboard:
            self.assertTrue(all(not s["event_images"] for s in dashboard.snapshot()["sources"]))
        saved = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual({row["id"]: row["event_images"] for row in saved["sources"]},
                         {"a": False, "b": False, "c": False})
        self.assertEqual(self.contents(), ([], {}))

    def test_registered_sources_are_protected_even_before_the_first_event(self):
        self.save(self.roster)
        with self.start():
            pass
        self.save(self.roster[:2])
        self.refused(([], {}), self.routes[:2])

    def test_missing_or_malformed_settings_preserve_history_until_restored(self):
        original = self.seed()
        self.settings.unlink()
        self.refused(original)
        self.assertFalse(self.settings.exists())
        self.settings.write_text('{"sources":[', encoding="utf-8")
        self.refused(original)
        self.save(self.roster)
        with self.start() as dashboard:
            dashboard.state.begin_round(set())
            self.assertEqual([s["status"] for s in dashboard.snapshot()["sources"]], ["unknown"] * 3)
            self.assertEqual({event["id"]: dashboard.state.event_image(event["id"])
                              for event in dashboard.event_page()["events"]}, original[1])
        self.assertEqual(self.contents(), original)

    def test_incomplete_consent_does_not_partially_apply_other_revocations(self):
        original = self.seed()
        for field in ("enabled", "event_images"):
            with self.subTest(omitted=field):
                rows = [dict(row) for row in self.roster]
                rows[0]["event_images"] = False
                del rows[1][field]
                self.save(rows)
                self.refused(original)

    def test_conflicting_json_fields_cannot_silently_override_consent(self):
        original = self.seed()
        raw = self.settings.read_text(encoding="utf-8")
        conflicting = raw.replace('"event_images": true', '"event_images": true, "event_images": false', 1)
        self.assertNotEqual(raw, conflicting)
        self.settings.write_text(conflicting, encoding="utf-8")
        self.refused(original)

    def test_reducing_routes_and_settings_together_is_not_confirmed_removal(self):
        original = self.seed()
        self.refused(original, self.routes[:2])
        self.save(self.roster[:2])
        self.refused(original, self.routes[:2])

    def test_legacy_archive_without_a_saved_roster_rejects_missing_image_owner(self):
        original = self.seed(legacy=True)
        self.save(self.roster[:2])
        self.refused(original, self.routes[:2])

    def test_removal_requires_exact_confirmation_and_does_not_recur(self):
        events, images = self.seed()
        self.save(self.roster[:2])
        for incorrect in (["a"], ["unknown"], ["c", "unknown"]):
            with self.assertRaisesRegex(ValueError, "roster"):
                Dashboard(self.routes[:2], self.settings, False, history_path=self.archive,
                          confirmed_removals=incorrect)
            self.assertEqual(self.contents(), (events, images))
        dashboard = Dashboard(self.routes[:2], self.settings, False, history_path=self.archive,
                              confirmed_removals=["c"])
        dashboard.state.close()
        del images[events[2][0]]
        with self.start(self.routes[:2]) as restarted:
            self.assertIsNone(restarted.state.event_image(events[2][0]))
            self.assertEqual(len(restarted.event_page()["events"]), 3)
        self.assertEqual(self.contents(), (events, images))
        self.save(self.roster)
        self.refused((events, images))  # An old route file cannot revive retirement.

    def test_incomplete_settings_edit_and_import_cannot_revoke_consent(self):
        original = self.seed()
        rows = [dict(item) for item in self.roster]
        del rows[0]["event_images"]
        with self.start() as dashboard:
            with self.assertRaises(ValueError):
                dashboard.set_settings({"sources": rows})
            self.assertEqual(json.loads(self.settings.read_text())["sources"], self.roster)
        token = self.settings.with_name("import-token")
        token.write_text("t" * 32)
        with patch("hub.history.http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.getheader.return_value = "application/json"
            for incomplete in (rows, self.roster[:2]):
                response.read.return_value = json.dumps({"sources": incomplete}).encode()
                with self.assertRaises(ValueError):
                    import_dashboard("http://127.0.0.1", token, self.archive)
                self.assertEqual(self.contents(), original)

    def test_failed_retirement_cannot_be_undone_by_old_settings(self):
        original = self.seed()
        self.save(self.roster[:2])
        with patch.object(History, "purge", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                Dashboard(self.routes[:2], self.settings, False, history_path=self.archive,
                          confirmed_removals=["c"])
        self.save(self.roster)
        self.refused(original)
        self.save(self.roster[:2])
        with self.start(self.routes[:2]):
            pass
        events, images = original
        del images[events[2][0]]
        self.assertEqual(self.contents(), (events, images))

    def test_explicit_opt_out_and_disabling_offline_sources_are_permanent(self):
        events, images = self.seed()
        self.save([dict(self.roster[0], event_images=False), dict(self.roster[1], enabled=False),
                   self.roster[2]])
        kept = {events[2][0]: images[events[2][0]]}
        for restart in (False, True):
            if restart:
                self.save(self.roster)  # Opting back in cannot recover a revoked image.
            with self.start() as dashboard:
                for key in images:
                    self.assertEqual(dashboard.state.event_image(key), kept.get(key))
                self.assertEqual({e["id"] for e in dashboard.event_page()["events"] if e["has_image"]},
                                 set(kept))
            self.assertEqual(self.contents(), (events, kept))

    def test_two_live_dashboard_listeners_cannot_share_a_port(self):
        with DashboardServer(0, None, "x" * 40) as first:
            with self.assertRaises(OSError):
                with DashboardServer(first.server_port, None, "y" * 40):
                    self.fail("Two live dashboards bound the same loopback port")

    def test_occupied_port_blocks_reconciliation_even_when_the_settings_are_valid(self):
        original = self.seed()
        self.save([dict(row, event_images=False) for row in self.roster])
        config = self.settings.with_name("routes.json")
        routes = [dict(id=name, url=url, token_env=f"TEST_{name}") for name, url, _ in self.routes]
        config.write_text(json.dumps({"sources": routes}), encoding="utf-8")
        env = {f"TEST_{name}": token for name, _, token in self.routes}
        env["AMBIENTGUARDIAN_VIEWER_TOKEN"] = "x" * 32
        with socket.socket() as occupied:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                occupied.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            argv = ["dashboard", "--config", str(config), "--settings", str(self.settings),
                    "--history", str(self.archive), "--port", str(occupied.getsockname()[1])]
            with (patch.dict(os.environ, env), patch.object(sys, "argv", argv),
                  patch("hub.dashboard.private_directory", return_value=self.settings.parent),
                  redirect_stderr(io.StringIO())):
                with self.assertRaises(SystemExit) as stopped:
                    main()
            self.assertEqual(stopped.exception.code, 2)
        self.assertEqual(self.contents(), original)
