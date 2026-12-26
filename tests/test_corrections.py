"""Only disposable reports and synthetic observations. No network delivery."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timezone
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub.corrections import CorrectionError, validate
from hub.dashboard import Dashboard, DashboardServer
from hub.history import iso
from hub.morning import DAY, window
from hub.passage import Route
from hub.report_store import MorningReports, RETENTION


class CorrectionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.history = self.root / "archive.sqlite3"
        self.store = MorningReports(self.history, "fixture", zone=timezone.utc)
        self.store.folder.mkdir()
        self.day = date(2030, 1, 3)
        self.bed, self.start = "11:54 PM", "6:40 AM"
        self.arrival = "12:04 AM"

    def context(self, version=None, *, bedtime=None, arrival=..., start=None, key=None, now=None, digest="a"):
        row = dict(date=str(self.day), state="records", routine=dict(
            bedtime=dict(time=self.bed, reason="evening"), arrival=dict(time=self.arrival, reason="arrival"),
            start=dict(time=self.start, reason="morning")))
        result = dict(week=dict(rows=[row]), digest=digest * 64)
        change = None
        if version:
            change = dict(version=version, date=key or str(self.day), bedtime=bedtime, start=start)
            if arrival is not ...:
                change["arrival"] = arrival
            validate(change)
        self.store.corrections(result, now or window(self.day, self.store.zone)[1], change)
        return result

    def row(self, *args, **kwargs):
        return self.context(*args, **kwargs)["week"]["rows"][0]

    def token(self):
        return self.row()["correction"]["version"]

    def test_midnight_signed_deltas_restart_freeze_per_field_and_clear(self):
        v = self.token()
        self.assertFalse(self.store.annotations.exists())
        item = self.row(v, bedtime="00:03")["correction"]
        self.assertEqual(item["bedtime"], dict(time="12:03 AM", value="00:03", delta=9))
        self.assertIsNone(item["start"])
        self.store = MorningReports(self.history, "fixture", zone=timezone.utc)
        self.bed, self.start = "11:30 PM", "6:55 AM"
        row = self.row()
        self.assertEqual(row["routine"]["bedtime"]["time"], "11:54 PM")
        self.assertEqual(row["routine"]["start"]["time"], self.start)
        self.assertEqual(row["correction"]["bedtime"], item["bedtime"])
        info = self.row(self.token(), bedtime="23:54", start="06:50")["correction"]
        self.assertEqual((info["bedtime"]["delta"], info["start"]["delta"]), (0, -5))
        cleared = self.row(self.token())
        self.assertIsNone(cleared["correction"]["bedtime"])
        self.assertIsNone(cleared["correction"]["start"])
        self.assertEqual(cleared["routine"], row["routine"])
        self.assertNotEqual(self.token(), v)

    def test_arrival_preserves_existing_format_and_independent_originals(self):
        # A saved format-1 correction predating arrival, including a previously cleared value.
        originals = dict(bedtime=dict(time="11:45 PM", reason="old evening"),
                         start=dict(time="6:44 AM", reason="old morning"))
        legacy = dict(revision=2, original=originals, bedtime="23:55", start=None)
        path = self.store.annotations
        data = json.dumps(dict(format=1, archive="fixture", days={str(self.day): legacy})).encode()
        path.write_bytes(data)
        old = self.row()
        self.assertEqual(old["correction"]["bedtime"]["delta"], 10)
        self.assertIsNone(old["correction"]["arrival"])
        self.assertEqual(path.read_bytes(), data)
        v = old["correction"]["version"]
        self.row(v, bedtime="23:55", arrival=None)
        self.assertEqual(path.read_bytes(), data)
        saved = self.row(v, bedtime="23:55", arrival="00:19", start="06:42")
        self.assertEqual(saved["correction"]["arrival"], dict(value="00:19", time="12:19 AM", delta=15))
        self.assertEqual(saved["correction"]["start"]["delta"], -2)
        self.assertEqual(saved["routine"], old["routine"])
        self.store = MorningReports(self.history, "fixture", zone=timezone.utc)
        self.arrival = "11:49 PM"
        self.assertEqual(self.row(), saved)
        # Arrival can also precede bedtime and cross midnight in the other direction.
        earlier = self.row(self.token(), bedtime="23:55", arrival="23:48", start="06:42")
        self.assertEqual(earlier["correction"]["arrival"]["delta"], -16)
        cleared = self.row(self.token(), bedtime="23:55", arrival=None, start="06:42")
        self.assertEqual(cleared["routine"], old["routine"])
        self.assertIsNone(cleared["correction"]["arrival"])
        for key in ("bedtime", "start"):
            self.assertEqual(cleared["correction"][key], saved["correction"][key])

    def test_legacy_request_does_not_erase_arrival_or_overwrite_newer_edits(self):
        self.arrival = None
        token = self.token()
        saved = self.row(token, arrival="00:10")
        self.assertIsNone(saved["correction"]["arrival"]["delta"])
        with self.assertRaises(CorrectionError) as conflict:
            self.row(token, bedtime="22:45")
        self.assertEqual(conflict.exception.status, 409)
        self.arrival = "12:00 AM"
        edited = self.row(self.token(), bedtime="22:45", start="06:20")
        self.assertEqual(edited["correction"]["arrival"], saved["correction"]["arrival"])
        self.assertIsNone(edited["routine"]["arrival"]["time"])
        with self.assertRaises(CorrectionError) as invalid:
            self.row(self.token(), start="00:05")
        self.assertEqual(invalid.exception.status, 400)
        self.assertEqual(self.row(), edited)

    def test_unknown_estimate_and_concurrent_saves(self):
        self.start = None
        v = self.token()
        def submit(value):
            try:
                row = self.row(v, start=value)
                self.assertIsNone(row["correction"]["start"]["delta"])
                return 200
            except CorrectionError as exc:
                return exc.status
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(submit, ["06:10", "06:45"])), [200, 409])
        self.start = "7:01 AM"
        self.assertIsNone(self.row()["routine"]["start"]["time"])

    def test_wrong_snapshot_day_time_or_order(self):
        v = self.token()
        for status, bad in (
            (400, dict(bedtime="17:59")), (400, dict(start="07:01")), (400, dict(start="1:00")),
            (400, dict(bedtime="06:30", start="06:00")), (400, dict(start=True)),
            (400, dict(arrival="12:00")), (400, dict(arrival="17:59")), (400, dict(arrival="07:01")),
            (400, dict(arrival="24:00")), (400, dict(arrival=[])), (400, dict(arrival="06:00", start="06:00")),
            (400, dict(arrival="06:10", bedtime="21:00", start="06:00")),
            (400, dict(arrival="21:00", bedtime="06:10", start="06:00")),
            (400, dict(key="2030-02-29")), (404, dict(key=str(self.day-DAY))),
            (409, dict(digest="b")), (409, dict(version="0"*64))):
            with self.subTest(bad=bad), self.assertRaises(CorrectionError) as caught:
                self.row(**dict({"version": v}, **bad))
            self.assertEqual(caught.exception.status, status)
        self.assertFalse(self.store.annotations.exists())

    def test_dst_clock_change_uses_elapsed_minutes_and_rejects_ambiguous_values(self):
        try:
            self.store.zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("No time zone database")
        for self.day, skipped, label, delta in (
                (date(2026, 3, 8), "02:10", "11:54 PM -0800", 136),
                (date(2026, 11, 1), "01:30", "11:54 PM -0700", 256)):
            self.bed = label
            self.arrival = label
            with self.assertRaises(CorrectionError):
                self.row(self.token(), bedtime=skipped)
            with self.assertRaises(CorrectionError):
                self.row(self.token(), arrival=skipped)
            saved = self.row(self.token(), bedtime="03:10", arrival="03:11")["correction"]
            self.assertEqual(saved["bedtime"]["delta"], delta)
            self.assertEqual(saved["arrival"]["delta"], delta + 1)

    def test_failure_isolated_from_reading_and_morning_cycle(self):
        v = self.token()
        with patch("hub.report_store.os.link", side_effect=OSError):
            with self.assertRaises(CorrectionError) as caught:
                self.row(v, start="06:00")
            self.assertEqual(caught.exception.status, 503)
        self.assertFalse(self.store.annotations.exists())
        self.row(v, start="06:15")
        path = self.store.annotations
        for data in (path.read_bytes().replace(b"fixture", b"foreign"), b"{}", b'{"format": 1, "format": 1}'):
            path.write_bytes(data)
            self.assertTrue(self.context()["correctionUnavailable"])
            self.assertNotIn("correction", self.row())
            with self.assertRaises(CorrectionError):
                self.row(v)
            self.assertEqual(path.read_bytes(), data)

    def test_no_pending_estimate_is_frozen_before_morning_ends(self):
        row = self.row()
        v = row.pop("correction")["version"]
        row["morningPending"] = True
        context = dict(week=dict(rows=[row]), digest="a"*64)
        now = window(self.day, self.store.zone)[1]
        self.store.corrections(context, now)
        self.assertNotIn("correction", row)
        with self.assertRaises(CorrectionError) as error:
            self.store.corrections(context, now, dict(version=v, date=str(self.day), bedtime=None, start="06:00"))
        self.assertEqual(error.exception.status, 404)
        self.assertFalse(self.store.annotations.exists())

    def test_expiry_does_not_depend_on_opening_report(self):
        self.row(self.token(), start="06:15")
        start, _ = window(self.day, self.store.zone)
        self.store.corrections(None, start + RETENTION - 1)
        self.assertEqual(self.row()["correction"]["start"]["value"], "06:15")
        with patch.object(self.store, "_cycle", side_effect=OSError):
            self.assertEqual(self.store.check(None, start + RETENTION), "error")
        self.assertEqual(json.loads(self.store.annotations.read_bytes())["days"], {})

    def test_authenticated_http_previous_night_and_immutable_report(self):
        dash = Dashboard([(k, "http://127.0.0.1:1/v1/frame", "synthetic") for k in "abc"],
                         self.root/"settings.json", False, history_path=self.root/"test.sqlite3",
                         morning_route=Route("a", "b", 0, "c"), morning_reports=True)
        self.addCleanup(dash.state.close)
        dash.set_settings(dict(rooms=dict(a="Study", b="Hall", c="Loft"), sources=[
            dict(id=k, room=k, label="Test name", event_images=False, enabled=True) for k in "abc"]))
        day = date.today() - DAY
        for n in range(2):
            dash.state._timeline.archive.import_event(dict(
                id=f"{n:024x}", source_id="a", room="a", label="Test name", type="motion_in_view",
                at=iso(window(day - n*DAY)[1] - 5000), direction=None))
        self.assertEqual(dash.reports.check(dash.morning_snapshot, window(day)[1] + 60000), "ready")
        original = dash.reports.download(str(day))
        server = self.enterContext(DashboardServer(0, dash, "k"*40))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)

        def post(body, status, *, auth=True, origin=None):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = origin
            if auth:
                headers["Authorization"] = "Bearer " + "k"*40
            try:
                conn.request("POST", f"/api/mornings/{day}/correction", json.dumps(body), headers)
                response = conn.getresponse()
                self.assertEqual(response.status, status)
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
                return json.loads(response.read())
            finally:
                conn.close()

        prior = dash.morning_context(str(day))["week"]["rows"][1]
        payload = dict(date=str(day - DAY), version=prior["correction"]["version"], bedtime="23:30", start=None)
        post(payload, 401, auth=False)
        post(payload, 403, origin="https://foreign.example")
        post(dict(payload, routine=prior["routine"]), 400)
        post(dict(payload, date=str(day-2*DAY)), 404)
        saved = post(payload, 200)["week"]["rows"]
        self.assertIsNone(saved[0]["correction"]["bedtime"])
        self.assertEqual(saved[1]["correction"]["bedtime"]["time"], "11:30 PM")
        post(payload, 409)
        change = dict(payload, version=saved[1]["correction"]["version"], arrival="00:15")
        rows = post(change, 200)["week"]["rows"]
        self.assertIsNone(rows[0]["correction"]["arrival"])
        self.assertEqual(rows[1]["correction"]["arrival"]["time"], "12:15 AM")
        self.assertEqual(rows[1]["routine"], prior["routine"])
        self.assertEqual(dash.morning_context(str(day))["week"]["rows"][1]["correction"], rows[1]["correction"])
        self.assertEqual(dash.reports.download(str(day)), original)
        dash.reports._file(str(day)).write_bytes(original + b"changed")
        post(payload, 404)
