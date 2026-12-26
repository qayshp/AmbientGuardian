"""Rehearsal with invented versions, an actual demo archive and a loopback viewer."""
from contextlib import ExitStack, closing
from dataclasses import asdict, replace
import http.client
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Thread
import time
import unittest

from experiments.update_recovery import (Health, Record, propose, resume_after_interruption,
                                         stop, verify)
from hub.dashboard import Dashboard, DashboardServer
from hub.history import iso
from hub.leases import lease, writer_path
from hub.managed import DEMO, SETTINGS, demo, preflight
from hub.supervisor import HISTORY, put, read


SOURCES = frozenset(DEMO)
GOOD = Health("old", True, True, True, SOURCES)


def offer(state, **overrides):
    fields = dict(target="new", number=2, compatible=True, report_busy=False,
                  baseline=GOOD, required=SOURCES)
    return propose(state, **{**fields, **overrides})


class Decisions(unittest.TestCase):
    def test_no_switch_on_stop_schema_change_report_or_bad_baseline(self):
        first = Record("old", 1)
        self.assertEqual(offer(stop(first)), stop(first))
        for changes, reason in (({"compatible": False}, "review_schema"),
                                ({"report_busy": True}, "report_busy"),
                                ({"required": frozenset()}, "degraded"),
                                ({"baseline": replace(GOOD, advanced=frozenset(DEMO[:1]))}, "degraded")):
            self.assertEqual(offer(first, **changes), replace(first, reason=reason))

    def test_failed_probe_never_marks_candidate_healthy(self):
        pending = offer(Record("old", 1))
        for change in ({"version": "other"}, {"authenticated": False}, {"history": False},
                       {"reports": False}, {"advanced": frozenset(DEMO[1:])}):
            bad = replace(replace(GOOD, version="new"), **change)
            failed = verify(pending, bad, SOURCES)
            self.assertEqual((failed.phase, failed.healthy, failed.quarantine),
                             ("rollback", "old", ("new",)))
            self.assertEqual(verify(failed, GOOD, SOURCES).reason, "rolled_back")
            halted = verify(failed, bad, SOURCES)
            self.assertEqual((halted.phase, halted.reason), ("halted", "manual_recovery"))
            self.assertEqual(resume_after_interruption(halted), halted)
            self.assertEqual(offer(halted), halted)


class DisposableHandoff(unittest.TestCase):
    """Same runtime on each side. Never accept an existing directory or device."""
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "demo"
        demo(self.home, 8766)  # Profile only. Test listeners ask the OS for a free port.
        self.scope = preflight(self.home).scope
        self.db = self.home / HISTORY
        self.journal = self.home / "rehearsal.json"
        self.save(Record("old", 1))

    def save(self, state):
        put(self.journal, asdict(state))

    def reload(self):
        row = read(self.journal)
        row["quarantine"] = tuple(row["quarantine"])
        return Record(**row)

    def snapshot(self):
        with closing(sqlite3.connect(self.db.as_uri() + "?mode=ro", uri=True)) as db:
            return db.execute("SELECT e.id,i.jpeg FROM events e JOIN images i USING(id) "
                              "ORDER BY e.id").fetchall()

    def checks(self, port, token):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            connection.request("GET", "/api/state", headers={"Authorization": "Bearer " + token})
            reply = connection.getresponse()
            self.assertEqual(reply.status, 200)
            state = json.loads(reply.read())
            self.assertTrue(state["demo"])
            return state
        finally:
            connection.close()

    def writer(self, version, *, add=0, miss=False, rename=False):
        """Own the external lease, verify a private demo viewer and advance scene counters."""
        with ExitStack() as stack:
            self.assertTrue(stack.enter_context(lease(writer_path(self.db))))
            with lease(writer_path(self.db)) as second:
                self.assertFalse(second)
            profile = preflight(self.home, writer_owned=True)
            self.assertEqual(profile.scope, self.scope)
            demo_sources = [(name, "http://127.0.0.1:1/v1/frame", "unused") for name in DEMO]
            dashboard = Dashboard(demo_sources, self.home / SETTINGS, True, history_path=self.db,
                                  expected_archive=profile.archive_id, morning_reports=True)
            stack.callback(dashboard.state.close)
            if rename:
                rows = [dict(id=k, **v) for k, v in dashboard.settings.items()]
                rows[0]["label"] = "Updated during trial"
                dashboard.set_settings(dict(sources=rows, version=dashboard.version))
            if add:
                event = dict(id=f"{add:024x}", type="view_brighter", source_id=DEMO[0],
                             at=iso(int(time.time()*1000) - 30000), label="Example", room="Old")
                dashboard.state._timeline.archive.import_event(event, f"still-{add}".encode())
            dashboard.reports.check(dashboard.overnight, int(time.time() * 1000))
            server = stack.enter_context(DashboardServer(0, dashboard, profile.token))
            thread = Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            stack.callback(thread.join, 4)
            stack.callback(server.shutdown)
            before = self.checks(server.server_port, profile.token)["sample_checks"]
            sources = SOURCES - {DEMO[1]} if miss else SOURCES
            number, _ = dashboard.state.begin_round(sources)
            for name in sources:
                # Low contrast by design. A healthy feed need not see a person.
                row = dict(session="fixture", sequence=1, capture_elapsed_ms=20,
                           time_basis="image-delivery", freshness="fresh", age_upper_ms=50.,
                           health="unusable_frame", error="low_contrast", scene_supported=True,
                           person_visible=None)
                dashboard.state.observe(name, row, poll_round=number)
            after = self.checks(server.server_port, profile.token)
            counters = after["sample_checks"]
            self.assertTrue(all(c["person_usable"] == 0 for c in counters.values()))
            advanced = frozenset(name for name, c in counters.items()
                                 if c["scene_received"] > before[name]["scene_received"])
            return Health(version, True, after["history"]["status"] == "ok",
                          after["morning_reports"]["status"] == "ready", advanced)

    def test_success_preserves_files_and_blocks_repeat_handoff(self):
        baseline = self.writer("old", add=1)
        state = offer(self.reload(), baseline=baseline)
        self.assertEqual(state.phase, "handoff")
        self.save(state)
        self.save(verify(self.reload(), self.writer("new", add=2), SOURCES))
        done = self.reload()
        self.assertEqual((done.healthy, done.phase, done.reason), ("new", "running", "updated"))
        self.assertEqual(offer(done).reason, "replayed")
        self.assertEqual(self.snapshot(), [(f"{n:024x}", f"still-{n}".encode()) for n in (1, 2)])

    def test_rollback_keeps_new_archive_records_and_quarantines_across_reopen(self):
        self.save(offer(self.reload(), baseline=self.writer("old", add=1)))
        self.save(verify(self.reload(), self.writer("new", add=2, miss=True, rename=True), SOURCES))
        current = (self.home / SETTINGS).read_bytes()
        self.assertIn(b"Updated during trial", current)
        self.assertEqual(self.reload().phase, "rollback")
        prior = self.writer("old")
        self.save(verify(self.reload(), prior, SOURCES))
        self.assertEqual((self.reload().reason, self.reload().highest), ("rolled_back", 2))
        self.assertEqual(offer(self.reload(), number=3).reason, "quarantined")
        self.assertEqual((self.home / SETTINGS).read_bytes(), current)
        self.assertEqual(self.snapshot(), [(f"{n:024x}", f"still-{n}".encode()) for n in (1, 2)])

    def test_interruption_before_or_after_writer_and_persistent_stop(self):
        for candidate_opened in (False, True):
            self.save(offer(Record("old", 1)))
            if candidate_opened:
                self.writer("new", add=3)
            self.save(resume_after_interruption(self.reload()))
            self.assertEqual(self.reload().phase, "rollback")
            self.assertEqual(self.reload().quarantine, ("new",))
            self.save(stop(self.reload()))
            self.assertEqual(resume_after_interruption(self.reload()).phase, "stopped")
            self.assertEqual(offer(self.reload()).phase, "stopped")
        self.assertEqual(self.snapshot(), [(f"{3:024x}", b"still-3")])

    def test_stop_while_waiting_for_health_is_final_even_if_late_success_arrives(self):
        self.save(stop(offer(self.reload())))
        stopped = self.reload()
        self.assertEqual(stopped.phase, "stopped")
        self.assertEqual(stopped.quarantine, ("new",))
        self.assertEqual(verify(stopped, replace(GOOD, version="new"), SOURCES), stopped)
        self.assertEqual(resume_after_interruption(stopped), stopped)
