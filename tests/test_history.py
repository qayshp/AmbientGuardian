import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from hub.history import DAYS, History, iso
from hub.rooms import RoomState


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"private"/"history.sqlite3"
        self.t = int(time.time()*1000)-1000
        self.settings = {"s": dict(label="Camera", room="A", enabled=True, event_images=True)}

    def event(self, seq, ms=None, room="A", kind="person_detected"):
        return dict(id=f"{seq:024x}", at=iso(self.t if ms is None else ms), type=kind,
                    label="Camera", room=room, source_id="s", direction=None)

    def test_all_older_pages_and_filters_survive_restart_without_loading_blobs(self):
        with History(self.path) as history:
            for seq in range(215):
                history.import_event(self.event(seq, room="A" if seq%2 else "Z",
                                                kind="person_detected" if seq%2 else "view_darker"), b"still")
            trace = []
            history.db.set_trace_callback(trace.append)
            first = history.page()
            self.assertFalse(any("jpeg" in sql.lower() for sql in trace))
            self.assertEqual(len(first["events"]), 100)
            self.assertEqual(first["rooms"], ["A","Z"])
        with History(self.path) as history:
            history.import_event(self.event(216, self.t+1))
            second = history.page(first["next_cursor"])
            last = history.page(second["next_cursor"])
            expected = [f"{i:024x}" for i in reversed(range(215))]
            self.assertEqual([e["id"] for p in (first, second, last) for e in p["events"]], expected)
            self.assertIsNone(last["next_cursor"])
            filtered = history.page(room="Z", kind="view_darker")
            older = history.page(filtered["next_cursor"], room="Z", kind="view_darker")
            self.assertEqual(len(filtered["events"])+len(older["events"]), 108)
            self.assertEqual(history.image(expected[-1]), b"still")
            for cursor, room in (("invalid", "Z"), (first["next_cursor"], "Z"), ("A"*48, None)):
                with self.assertRaises(ValueError):
                    history.page(cursor, room=room)
        if os.name != "nt":
            self.assertEqual(self.path.stat().st_mode & 0o077, 0)
            self.assertEqual(self.path.parent.stat().st_mode & 0o077, 0)

    def test_expiry_when_offline_and_queries_at_cutoff(self):
        with History(self.path) as history:
            self.assertTrue(history.import_event(self.event(1), b"old"))
            self.assertTrue(history.import_event(self.event(2, self.t+2000), b"new"))
            with patch("hub.history.time.time", return_value=self.t/1000+DAYS*86400):
                self.assertIsNone(history.image(self.event(1)["id"]))
                self.assertEqual(len(history.page()["events"]), 1)
        with patch("hub.history.time.time", return_value=self.t/1000+DAYS*86400), History(self.path) as reopened:
            self.assertEqual(reopened.scalar("SELECT count(*) FROM events"), 1)
            self.assertEqual(reopened.scalar("SELECT count(*) FROM images"), 1)
            self.assertFalse(reopened.import_event(self.event(1), b"expired"))

    def test_budget_evicts_oldest_images_and_unfit_image_keeps_metadata(self):
        with patch("hub.history.BUDGET", 440*1024), History(self.path) as history:
            image = bytes(115*1024)
            for i in range(8):
                history.import_event(self.event(i, self.t+i), image)
            rows = history.page()["events"]
            self.assertEqual(len(rows), 8)
            self.assertTrue(rows[0]["has_image"])
            self.assertFalse(rows[-1]["has_image"])
            self.assertLessEqual(self.path.stat().st_size, 440*1024)
            evicted = history.evicted_images
            history.import_event(self.event(7, self.t+7), image)
            self.assertEqual(history.evicted_images, evicted)
            history.import_event(self.event(9, self.t+9), bytes(500*1024))
            self.assertFalse(history.page()["events"][0]["has_image"])
            self.assertEqual(history.skipped_images, 1)

    def test_consent_purge_on_restart_and_failed_reconfiguration(self):
        ev = self.event(1)
        with History(self.path) as history:
            history.import_event(ev, b"approved")
        state = RoomState(self.settings, history_path=self.path)
        self.addCleanup(state.close)
        self.assertEqual(state.event_image(ev["id"]), b"approved")
        off = {"s":dict(self.settings["s"],event_images=False)}
        with patch.object(History, "purge", side_effect=sqlite3.OperationalError):
            state.configure(off)
            self.assertIsNone(state.event_image(ev["id"]))
            self.assertFalse(state.event_page()["events"][0]["has_image"])
            self.assertEqual(state.snapshot()["history"]["status"], "degraded")
            with self.assertRaises(OSError):
                state.prepare_settings(self.settings)
            with self.assertRaises(OSError):
                state.configure(self.settings)
            self.assertIsNone(state.event_image(ev["id"]))
        # An incomplete roster cannot stand in for the explicit revocation.
        with self.assertRaises(ValueError):
            RoomState({}, history_path=self.path)
        reopened = RoomState(off, history_path=self.path)
        self.addCleanup(reopened.close)
        self.assertIsNone(reopened.event_image(ev["id"]))
        self.assertEqual(reopened.event_page()["events"][0]["room"], "A")
        self.assertIsNone(reopened.snapshot()["last_seen"])
        with History(self.path) as history:
            self.assertIsNone(history.image(ev["id"]))

    def test_no_space_or_write_failure_keeps_live_inference_and_retries(self):
        state = RoomState(self.settings, history_path=self.path)
        self.addCleanup(state.close)
        number, rev = state.begin_round({"s"})
        row = dict(person_visible=True, time_basis="fixture-production", age_upper_ms=0, session="demo",
                   sequence=1,capture_elapsed_ms=1200,health="ok",freshness="fresh")
        with patch.object(History, "_make_space", return_value=False):
            state.observe("s", row, generation=rev["s"], poll_round=number, jpeg=b"image")
        current = state.snapshot()
        self.assertEqual(current["current"]["room"], "A")
        self.assertEqual(current["history"]["status"], "degraded")
        self.assertTrue(current["events"][0]["has_image"])
        state.begin_round({"s"}, now=time.monotonic()+31)
        self.assertEqual(state.snapshot()["history"]["status"], "ok")
        with History(self.path) as reopened:
            self.assertEqual(reopened.image(current["events"][0]["id"]), b"image")

    def test_archive_read_error_is_visible_separately_from_empty_results(self):
        state = RoomState(self.settings, history_path=self.path)
        self.addCleanup(state.close)
        with patch.object(History, "page", side_effect=sqlite3.OperationalError):
            self.assertEqual(state.event_page()["events"], [])
            health = state.snapshot()["history"]
        self.assertTrue(health["persistent"])
        self.assertEqual(health["status"], "degraded")
        self.assertIn("read", health["message"])
