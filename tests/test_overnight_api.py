"""Synthetic overnight reports over the paired loopback dashboard."""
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
from hub.events import Event, TTL
from hub.history import History, iso
from hub.passage import Route


class OvernightApiTests(unittest.TestCase):
    def start(self, *, persistent=True, route=None):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "private"
        self.dashboard = Dashboard([("a", "http://127.0.0.1:1/v1/frame", "fixture-secret")],
                                   root / "settings.json", not persistent,
                                   history_path=root / "events.sqlite3" if persistent else None, morning_route=route)
        self.addCleanup(self.dashboard.state.close)
        self.timeline = self.dashboard.state._timeline
        self.server = self.enterContext(DashboardServer(0, self.dashboard, "k" * 40))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.base = int(time.time() * 1000) - 600_000

    def get(self, query, status=200, *, paired=True, origin=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        headers = {"Authorization": "Bearer " + "k" * 40} if paired else {}
        if origin:
            headers["Origin"] = origin
        try:
            conn.request("GET", "/api/overnight?" + query, headers=headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return json.loads(response.read())
        finally:
            conn.close()

    def add(self, seq, ms, *, memory=False, age=0, kind="person_detected"):
        data = dict(id=f"{seq:024x}", at=iso(ms), type=kind, source_id="a",
                    room="Room A", label="Old device", direction=None)
        if memory:
            self.timeline.events[data["id"]] = Event(time.monotonic() - age, data, b"fake", None)
        else:
            self.timeline.archive.import_event(data)
        return data["id"]

    def test_pairing_and_strict_window_including_long_clock_change_day(self):
        self.start()
        valid = "start=1&end=93600001"
        self.get(valid, 401, paired=False)
        self.get(valid, 403, origin="http://foreign.example")
        report = self.get(valid)
        self.assertNotIn("passage_review", report)
        self.assertEqual(report["events"], [])
        self.assertEqual(report["coverage"], "Coverage unknown")
        for query in ("", "start=1", "end=2", "start=1&end=1", "start=3&end=2", "start=0&end=1",
                      "start=1&end=93600002", "start=-1&end=2", "start=1.5&end=3", "start=1&end=",
                      "start=1&start=2", "start=1&end=2&start=1", "start=1&end=2&group=sightings"):
            with self.subTest(query=query):
                self.get(query, 400)

    def test_paired_route_review_follows_room_rename_and_move_with_no_image_access(self):
        self.start(route=Route("origin", "Room A", 0))
        for seq, (kind, offset) in enumerate([("view_brighter", 0), ("person_detected", 20),
                                             ("person_detected", 300), ("view_darker", 315)]):
            self.add(seq, self.base + offset*1000, kind=kind)
        query = f"start={self.base}&end={self.base + 400000}"
        self.get(query, 401, paired=False)
        sources = [dict(id="a", label="Mobile", room="elsewhere", enabled=True, event_images=False)]
        self.dashboard.set_settings(dict(sources=sources, rooms={"origin": "Den", "Room A": "East corridor",
                                                                 "elsewhere": "Other"}))
        db = self.timeline.archive.db
        db.set_authorizer(lambda op, table, *_: sqlite3.SQLITE_DENY if table == "images" else sqlite3.SQLITE_OK)
        result = self.get(query)
        story = result["passage_review"]
        self.assertEqual(story["headline"], "1 possible trip")
        self.assertIn("East corridor", story["entries"][0]["title"])
        self.assertNotIn("Mobile", json.dumps(story))
        self.assertIn("Den", story["away"])
        self.assertEqual(len(result["events"]), 4)
        self.dashboard.set_settings(dict(sources=sources, merge_room={"from": "Room A", "into": "origin"}))
        self.assertIn("Check the two rooms", self.get(query)["passage_review"]["reason"])
        self.assertEqual(self.get(query)["events"][0]["room"], "Room A")

    def test_archive_and_pending_rows_are_ungrouped_half_open_and_metadata_only(self):
        self.start()
        start, end = self.base, self.base + 1000
        self.add(0, start - 1)
        expected = [self.add(i, start) for i in range(1, 103)]
        expected.append(self.add(103, end - 1, memory=True, kind="view_darker"))
        self.add(104, end)
        self.add(105, end, memory=True)
        self.timeline.problem = "An event could not be saved to local history."
        self.dashboard.set_settings(dict(sources=[
            dict(id="a", label="New label", room="hall", enabled=True, event_images=False)
        ], rooms={"Room A": "Kitchen", "hall": "Hall"}))
        db = self.timeline.archive.db
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(lambda op, table, *_: sqlite3.SQLITE_DENY if table == "images" else sqlite3.SQLITE_OK)
        report = self.get(f"end={end}&start={start}")
        self.assertEqual(report["settings_version"], self.dashboard.version)
        self.assertEqual(report["history"], self.timeline.health())
        self.assertEqual(report["history"]["status"], "degraded")
        self.assertEqual([e["id"] for e in report["events"]], expected)
        for event in report["events"]:
            self.assertEqual((event["device_label"], event["room_label"]), ("New label", "Kitchen"))
            self.assertNotIn("has_image", event)
            self.assertNotIn("count", event)

    def test_demo_expiry_and_as_of_include_the_current_millisecond_only(self):
        self.start(persistent=False)
        now = self.base + 20
        self.add(1, self.base, memory=True, age=TTL)
        current = self.add(2, now, memory=True, kind="motion_in_view")
        self.add(3, now + 1, memory=True)
        with patch("hub.rooms.time.time", return_value=now / 1000):
            report = self.get(f"start={self.base}&end={now + 1000}")
        self.assertEqual(report["as_of_ms"], now)
        self.assertFalse(report["history"]["persistent"])
        self.assertEqual([e["id"] for e in report["events"]], [current])

    def test_retention_applies_to_pending_and_saved_events_and_no_partial_results(self):
        self.start()
        self.add(1, self.base)
        self.add(2, self.base, memory=True)
        saved = self.add(3, self.base + 1)
        query = f"start={self.base}&end={self.base + 10}"
        with patch.object(History, "cutoff", return_value=self.base):
            self.assertEqual([e["id"] for e in self.get(query)["events"]], [saved])
        with patch("hub.events.MAX_WINDOW_EVENTS", 2):
            self.assertNotIn("events", self.get(query, 422))
        with patch.object(History, "records", side_effect=sqlite3.OperationalError):
            self.assertNotIn("events", self.get(query, 503))
