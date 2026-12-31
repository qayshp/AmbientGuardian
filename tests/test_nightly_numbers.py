"""Synthetic observations and disposable annual archives only."""
from datetime import date, datetime, timezone
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub import nightly_numbers as n
from hub.dashboard import Dashboard, DashboardServer
from hub.history import History, iso
from hub.managed import HISTORY, HOST, KEY, PASSAGE, SETTINGS, SOURCES, preflight
from hub.morning import DAY, render, window
from hub.night_checks import (INTERRUPTIONS, LIMITED_PERSON, NO_SCENE, NO_SCENE_LIMITED,
                              SCENE_ONLY, Point, camera_checks, saved_checks)
from hub.passage import MINUTE, Route
from hub.retention import change_policy
from hub.supervisor import put
from hub.week import _night

UTC = timezone.utc
FIRST = date(2031, 1, 1)
ROUTE = Route("Study", "Passage", 1, "Den")
CONFIG = {str(i): dict(room=room, label="Clock " + str(i), enabled=True, event_images=False)
          for i, room in enumerate(("Study", "Passage", "Den"))}
LAYOUT = n.placement(ROUTE, CONFIG, {})


def synthetic(minutes=(110, 122, 137, 146, 220, 267), day=FIRST, zone=UTC):
    start, end = window(day, zone)
    report = dict(as_of_ms=end, history=dict(persistent=True, status="ok"),
                  events=[dict(at=iso(start+int(m*MINUTE)), type="motion_in_view",
                               room_id="room", room_label="Demo") for m in minutes],
                  bathroom_review=dict(rooms=[dict(label="Demo", total=16200, person=0, scene=16200)
                                              for _ in range(3)], gaps=[], other="Demo", outcomes=[]))
    return report, start, end


def full_night(defect=False, day=FIRST, zone=UTC):
    """Comparison fixture: a complete 22:00-07:00 schedule for three rooms."""
    start, end = window(day, zone)
    keys = ("Study", "Passage", "Den")
    series = {}
    for key in keys:
        if defect and key == "Den":
            bad = start + 120 * MINUTE
            series[key] = tuple(
                Point(slot, person=slot == bad, scene=False)
                if bad <= slot < bad + MINUTE else Point(slot, True, True)
                for slot in range(start, end, 2000))
        else:
            series[key] = tuple(Point(slot, True, True) for slot in range(start, end, 2000))
    _, checks = camera_checks(ROUTE, {key: key for key in keys}, {}, series, start, end)
    report = dict(as_of_ms=end, history=dict(persistent=True, status="ok"),
                  events=[dict(at=iso(start + minute*MINUTE), type="motion_in_view",
                               room_id="Study", room_label="Study")
                          for minute in (110, 122, 137, 146, 220, 267)],
                  bathroom_review=checks)
    return report, render(report, start, end, zone), checks, start, end


def adjacent_night(sparse_first=True, day=FIRST, zone=UTC):
    """Two adjacent zero-scene minutes with the sparse person minute swapped."""
    start, end = window(day, zone)
    keys = ("Study", "Passage", "Den")
    sparse = start + (120 if sparse_first else 121) * MINUTE
    healthy = start + (121 if sparse_first else 120) * MINUTE
    series = {}
    for key in keys:
        if key == "Den":
            series[key] = tuple(
                Point(slot, person=slot == sparse or healthy <= slot < healthy + MINUTE,
                      scene=False)
                if start + 120 * MINUTE <= slot < start + 122 * MINUTE
                else Point(slot, True, True)
                for slot in range(start, end, 2000))
        else:
            series[key] = tuple(Point(slot, True, True) for slot in range(start, end, 2000))
    _, checks = camera_checks(ROUTE, {key: key for key in keys}, {}, series, start, end)
    report = dict(as_of_ms=end, history=dict(persistent=True, status="ok"),
                  events=[dict(at=iso(start + minute*MINUTE), type="motion_in_view",
                               room_id="Study", room_label="Study")
                          for minute in (110, 122, 137, 146, 220, 267)],
                  bathroom_review=checks)
    return report, render(report, start, end, zone), checks, start, end


class Measurement(unittest.TestCase):
    def setUp(self):
        self.report, self.start, self.end = synthetic()
        self.checks = self.report["bathroom_review"]

    def sample(self, copy=None, since=1):
        return n.measure(FIRST, self.report, copy or render(self.report, self.start, self.end, UTC), since, zone=UTC)

    def test_same_three_measurements_as_week_and_crossing_midnight(self):
        # Starts at minutes 137, 220 and 267. The gap from 146 to 220
        # differs from the median interval and from the long trailing silence.
        self.assertEqual(self.sample(), dict(quality="ok", periods=3, spacing=65, gap=74))
        row = {}
        _night(row, self.report, self.start, self.end, UTC)
        self.assertEqual((row["periods"], row["startSpacing"]["medianMinutes"], row["gap"]),
                         (3, 65, "1 hr 14 min"))
        self.report["events"][2]["type"] = "view_brighter"
        self.report["events"][3]["type"] = "person_detected"
        self.assertEqual(self.sample(), dict(quality="ok", periods=2, spacing=47, gap=98))

    def test_dark_rooms_and_weak_minutes_have_separate_rules(self):
        for reason in [LIMITED_PERSON, SCENE_ONLY]:
            self.checks["gaps"] = [dict(index=1, start=self.start, end=self.end, reason=reason)]
            self.assertEqual(self.sample()["quality"], "ok")
        for reason in n.THIN:
            self.checks["gaps"] = [dict(index=room, start=self.start, end=self.start+27*MINUTE, reason=reason)
                                   for room in (1, 2)]
            self.assertEqual(self.sample()["quality"], "ok")
            self.checks["gaps"][0]["end"] += MINUTE
            self.assertEqual(self.sample()["quality"], "coverage")
        self.checks["gaps"] = []
        self.checks["rooms"][2]["scene"] = 14580
        self.assertEqual(self.sample()["quality"], "ok")
        self.checks["rooms"][2]["scene"] -= 1
        self.assertEqual(self.sample()["quality"], "coverage")

    def test_zero_scene_minute_with_limited_person_interrupts_qualifying_night(self):
        report, copy, checks, start, end = full_night(defect=True)
        self.assertEqual(checks["rooms"][2],
                         dict(label="Den", total=16200, person=16171, scene=16170))
        self.assertEqual(checks["gaps"], [dict(index=3, start=start + 120*MINUTE,
                                               end=start + 121*MINUTE, reason=NO_SCENE_LIMITED)])
        self.assertIn("Room 3 | 16171 of 16200 person checks usable | 16170 scene replies | Den", copy)
        self.assertIn(NO_SCENE_LIMITED, copy)
        self.assertEqual(saved_checks(copy, start, end, UTC)["gaps"], checks["gaps"])
        self.assertEqual(n.quality(copy, start, end, UTC), "interrupted")
        self.assertEqual(n.measure(FIRST, report, copy, 1, zone=UTC),
                         dict(quality="interrupted", periods=3, spacing=None, gap=74))
        healthy, healthy_copy, healthy_checks, *_ = full_night(defect=False)
        self.assertEqual(healthy_checks["gaps"], [])
        self.assertEqual(n.quality(healthy_copy, start, end, UTC), "ok")
        self.assertEqual(n.measure(FIRST, healthy, healthy_copy, 1, zone=UTC),
                         dict(quality="ok", periods=3, spacing=65, gap=74))

    def test_adjacent_zero_scene_orders_stay_interruptions_and_preserve_sparse_minute(self):
        copies = []
        for sparse_first in (True, False):
            with self.subTest(sparse_first=sparse_first):
                report, copy, checks, start, end = adjacent_night(sparse_first=sparse_first)
                sparse = start + (120 if sparse_first else 121) * MINUTE
                expected = [
                    dict(index=3, start=start + 120*MINUTE, end=start + 121*MINUTE,
                         reason=NO_SCENE_LIMITED if sparse_first else NO_SCENE),
                    dict(index=3, start=start + 121*MINUTE, end=start + 122*MINUTE,
                         reason=NO_SCENE if sparse_first else NO_SCENE_LIMITED)]
                self.assertEqual(checks["rooms"][2],
                                 dict(label="Den", total=16200, person=16171, scene=16140))
                self.assertEqual(checks["gaps"], expected)
                parsed = saved_checks(copy, start, end, UTC)
                self.assertEqual(parsed["gaps"], expected)
                lines = [line for line in copy.splitlines() if line.startswith("Gap | 3 |")]
                self.assertEqual([line.rsplit(" | ", 1)[-1] for line in lines],
                                 [gap["reason"] for gap in expected])
                sparse_gap = next(g for g in parsed["gaps"] if g["reason"] == NO_SCENE_LIMITED)
                self.assertEqual((sparse_gap["start"], sparse_gap["end"]),
                                 (sparse, sparse + MINUTE))
                self.assertIn("Room 3 | 16171 of 16200 person checks usable | 16140 scene replies | Den", copy)
                self.assertEqual(n.quality(copy, start, end, UTC), "interrupted")
                self.assertEqual(n.measure(FIRST, report, copy, 1, zone=UTC),
                                 dict(quality="interrupted", periods=3, spacing=None, gap=74))
                copies.append(copy)
        self.assertNotEqual(copies[0], copies[1])

    def test_legacy_combined_warning_stays_tolerated_and_ambiguous(self):
        report, _, checks, start, end = full_night(defect=True)
        legacy = dict(report, bathroom_review=dict(checks, gaps=[
            dict(gap, reason="Limited person and scene checks.") for gap in checks["gaps"]]))
        copy = render(legacy, start, end, UTC)
        self.assertIn("Limited person and scene checks.", copy)
        self.assertEqual(n.quality(copy, start, end, UTC), "ok")
        self.assertEqual(n.measure(FIRST, legacy, copy, 1, zone=UTC),
                         dict(quality="ok", periods=3, spacing=65, gap=74))

    def test_interruptions_and_new_unknown_reasons_never_qualify(self):
        gap = dict(index=2, start=self.start, end=self.start+MINUTE, reason="Different checks.")
        self.checks["gaps"].append(gap)
        self.assertEqual(self.sample()["quality"], "unmeasured")
        for reason in INTERRUPTIONS:
            gap["reason"] = reason
            self.assertEqual(self.sample(), dict(quality="interrupted", periods=3, spacing=None, gap=74))

    def test_unmeasured_unmatched_or_missing_motion_never_becomes_zero(self):
        self.assertEqual(self.sample(since=self.start+1)["quality"], "layout")
        copy = render(self.report, self.start, self.end, UTC)
        self.report["events"] = []
        self.assertEqual(self.sample(copy)["quality"], "unmatched")
        self.assertEqual(self.sample(), dict(quality="motion", periods=None, spacing=None, gap=None))
        self.report["events"] = synthetic([45])[0]["events"]
        self.assertEqual(self.sample(), dict(quality="ok", periods=0, spacing=None, gap=None))
        self.report.pop("bathroom_review")
        self.assertEqual(self.sample()["quality"], "unmeasured")
        self.report["history"]["event_cutoff_ms"] = self.start
        with self.assertRaises(ValueError):
            self.sample()

    def test_skip_nonstandard_windows(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("No IANA zone database")
        for day in [date(2031, 3, 9), date(2031, 11, 2)]:
            report, start, end = synthetic(day=day, zone=zone)
            self.assertEqual(n.measure(day, report, render(report, start, end, zone), 1, zone=zone)["quality"],
                             "clock")

    def test_stable_room_ids_and_method_define_comparability(self):
        changed = {**CONFIG, "1": dict(CONFIG["1"], label="New name", event_images=True)}
        self.assertEqual(n.placement(ROUTE, changed, {}), LAYOUT)
        self.assertEqual(n.placement(ROUTE, CONFIG, {"Old": "Study"}), LAYOUT)
        self.assertNotEqual(n.placement(ROUTE, {**CONFIG, "1": CONFIG["0"], "0": CONFIG["1"]}, {}), LAYOUT)
        for view in [dict(room="Unknown"), dict(room="Study"), dict(enabled=False)]:
            self.assertIsNone(n.placement(ROUTE, {**CONFIG, "1": {**CONFIG["1"], **view}}, {}))
        with patch.object(n, "METHOD", 2):
            self.assertNotEqual(n.placement(ROUTE, CONFIG, {}), LAYOUT)


class Archive(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.database, self.settings = root / HISTORY, root / SETTINGS
        self.settings.write_text(json.dumps(dict(sources=[dict(v, id=k) for k, v in CONFIG.items()])))
        self.settings.chmod(0o600)
        self.sources = [(key, "", "") for key in CONFIG]
        self.now = int(datetime(2031, 3, 1, 12).timestamp()*1000)
        self.enterContext(patch("time.time", return_value=self.now/1000))
        with History(self.database, decisions={k: False for k in CONFIG}) as archive:
            with self.assertRaises(ValueError):
                n.open_numbers(archive, FIRST, LAYOUT)
            start = window(date(2031, 3, 1))[0]
            self.assertTrue(archive.import_event(dict(at=iso(start+145*MINUTE), type="motion_in_view",
                id="a"*24, source_id="0", room="Study", label="Clock 0", direction=None)))
        change_policy(self.database, self.settings, enable=True)

    def archive(self):
        h = self.enterContext(History(self.database, decisions={k: False for k in CONFIG}))
        self.version = n.open_numbers(h, FIRST, LAYOUT)
        return h

    def test_portable_profile_pins_explicit_start_and_third_room_without_opening_a_writer(self):
        home = self.database.parent
        (home / KEY).write_text(secrets.token_urlsafe(32))
        (home / KEY).chmod(0o600)
        rows = [dict(id=k, url="https://clock-"+k+".invalid/v1/frame", token_file=k+".key",
                     token_sha256=k*64) for k in CONFIG]
        put(home / SOURCES, dict(sources=rows))
        route = dict(origin="Study", passage="Passage", other_room="Den", since="2030-01-01T00:00:00Z")
        put(home / PASSAGE, route)
        spec = dict(mode="paired", port=8765, morning_reports=True, passage_review=True)
        put(home / HOST, spec)
        before = self.database.read_bytes()
        with patch("socket.create_connection", side_effect=AssertionError("Offline test")):
            self.assertIsNone(preflight(home).nightly_history_from)
            for invalid in (None, 4, "", "2031-02-30", "20310201"):
                put(home / HOST, dict(spec, nightly_history_from=invalid))
                with self.assertRaises(ValueError):
                    preflight(home)
            put(home / HOST, dict(spec, nightly_history_from=str(FIRST)))
            profile = preflight(home)
            self.assertEqual(profile.nightly_history_from, str(FIRST))
            put(home / PASSAGE, dict(route, other_room="Changed"))
            self.assertNotEqual(preflight(home).scope, profile.scope)
            put(home / HOST, dict(spec, nightly_history_from=str(FIRST), morning_reports=False))
            with self.assertRaises(ValueError):
                preflight(home)
            self.assertEqual(self.database.read_bytes(), before)
            change_policy(self.database, self.settings, enable=False)
            put(home / HOST, dict(spec, nightly_history_from=str(FIRST)))
            with self.assertRaises(ValueError):
                preflight(home)

    def add(self, h, i, periods=5, quality="ok"):
        sample = dict(quality=quality, periods=periods, spacing=60 if periods >= 2 else None, gap=93)
        self.version = n.append(h, str(FIRST+i*DAY), sample, self.version)

    def test_fixed_means_fixed_even_after_sustained_change(self):
        h = self.archive()
        for i in range(16):
            self.add(h, i, 5 if i < 14 else 6, "coverage" if i in (5, 6) else "ok")
        first = n.read(h)["comparison"]
        self.assertEqual(len(first["referenceDates"]), 14)
        self.assertNotIn(str(FIRST+5*DAY), first["referenceDates"])
        self.assertEqual(first["reference"]["periods"], dict(n=14, low=5, median=5, high=5))
        self.assertEqual(first["recentN"], 0)
        for i in range(16, 36):
            self.add(h, i, 8)
        today = n.read(h)
        self.assertEqual(len(today["rows"]), 31)
        self.assertEqual(today["count"], 36)
        current = today["comparison"]
        self.assertEqual(current["referenceDates"], first["referenceDates"])
        self.assertEqual(current["reference"], first["reference"])
        self.assertEqual(current["recent"]["periods"], dict(n=7, median=8))
        self.assertEqual(n.read(h, FIRST+15*DAY)["comparison"], first)
        self.assertEqual(n.read(h, FIRST+18*DAY)["comparison"]["recent"]["periods"], dict(n=3))
        self.assertEqual(n.read(h, FIRST+18*DAY)["comparison"]["overlap"], 4)
        self.assertEqual(n.read(h, FIRST+19*DAY)["comparison"]["recent"]["periods"], dict(n=4, median=8))
        before = n.read(h, FIRST+14*DAY)["comparison"]
        self.assertEqual(before["reference"]["periods"], dict(n=13))
        self.assertNotIn(str(FIRST+15*DAY), before["referenceDates"])
        self.assertNotIn("Study", json.dumps(today))
        self.assertNotIn("Clock", json.dumps(today))
        self.assertNotIn(LAYOUT, json.dumps(today))
        self.assertNotIn("a"*24, json.dumps(today))

    def test_missing_dates_and_per_metric_denominators(self):
        h = self.archive()
        for i in range(14):
            self.add(h, i, 1 if i < 11 else 2)
        for i in (14, 16, 18, 20, 21):
            self.add(h, i, 1 if i == 18 else 8, "interrupted" if i == 16 else "ok")
        current = n.read(h)["comparison"]
        self.assertEqual(current["reference"]["spacing"], dict(n=3))
        self.assertEqual(current["recentN"], 3)
        self.assertEqual(current["recent"]["spacing"], dict(n=2))
        self.assertIsNone(n.read(h, FIRST+17*DAY)["comparison"]["selected"])
        self.assertEqual(n.read(h, FIRST+30*DAY)["comparison"]["recentN"], 0)

    def test_missing_changed_or_unpinned_reference_fails_closed(self):
        h = self.archive()
        for i in range(15):
            self.add(h, i)
        for op in ["DELETE FROM nightly_numbers WHERE day=?", "UPDATE nightly_numbers SET periods=4 WHERE day=?",
                   "UPDATE nightly_numbers SET method=2 WHERE day=?"]:
            with self.subTest(op=op):
                h.db.execute(op, (str(FIRST),))
                with self.assertRaises(ValueError):
                    n.read(h)
                with self.assertRaises(ValueError):
                    self.add(h, 16)
                h.db.rollback()
        state = n._metadata(h.db)
        state["pinned"].pop(str(FIRST))
        n._store(h.db, state)
        with self.assertRaises(ValueError):
            n.read(h)
        h.db.rollback()

    def test_store_failure_and_low_space_preserve_details_and_reference(self):
        h = self.archive()
        self.add(h, 0)
        before = n.read(h)
        for fault in (patch.object(n, "_store", side_effect=sqlite3.OperationalError),
                      patch.object(n, "BUDGET", 16384),
                      patch.object(n.shutil, "disk_usage", return_value=type("T", (), dict(free=n.RESERVE)))):
            with fault, self.assertRaises((OSError, sqlite3.Error)):
                self.add(h, 1)
            self.assertEqual(n.read(h), before)
            self.assertEqual(h.scalar("SELECT count(*) FROM events"), 1)
        self.add(h, 1)
        self.assertEqual(n.read(h)["count"], 2)

    def test_calendar_year_expiry_and_compact_quota_leave_pins_intact(self):
        h = self.archive()
        with patch.object(n, "MAX_NIGHTS", 16):
            for i in range(30):
                self.add(h, i)
            result = n.read(h)
            self.assertTrue(result["shortened"])
            self.assertEqual([r["date"] for r in result["rows"]],
                             [str(FIRST+i*DAY) for i in [29, 28, *range(13, -1, -1)]])
            self.assertEqual(len(result["comparison"]["referenceDates"]), 14)
        with (patch("time.time", return_value=self.now/1000+370*86400),
              patch("time.monotonic", return_value=h.last_prune+61)):
            h.prune()
        self.assertEqual(h.scalar("SELECT count(*) FROM events"), 0)
        self.assertEqual(n.read(h)["count"], 16)

    def test_full_allowance_rotates_oldest_unpinned_and_clears_without_touching_events(self):
        h = self.archive()
        for i in range(n.REFERENCE):
            self.add(h, i)
        pinned = n.read(h)["comparison"]["referenceDates"]
        # Bulk load the intervening dates. The boundary itself uses the real
        # production transaction and capacity rather than a smaller test cap.
        with h.db:
            h.db.executemany("INSERT INTO nightly_numbers VALUES (?,?,?,?,?,?,?)", (
                (str(FIRST+i*DAY), 1, n.METHOD, "ok", 8, 51, 95) for i in range(n.REFERENCE, n.MAX_NIGHTS)))
            state = n._metadata(h.db)
            state["last"] = str(FIRST+(n.MAX_NIGHTS-1)*DAY)
            n._store(h.db, state)
            self.version = state["revision"]
        self.add(h, n.MAX_NIGHTS, 8)
        full = n.read(h)
        self.assertTrue(full["shortened"])
        self.assertEqual(full["count"], n.MAX_NIGHTS)
        self.assertEqual(full["comparison"]["referenceDates"], pinned)
        self.assertIsNone(n.read(h, FIRST+n.REFERENCE*DAY)["comparison"]["selected"])
        self.assertEqual(n.manage(h, "clear", full["revision"], LAYOUT, self.now)["count"], 0)
        self.assertEqual(h.scalar("SELECT count(*) FROM events"), 1)

    def test_zero_scene_nights_stay_out_of_reference_and_pins_survive_reopen(self):
        pinned13 = [str(FIRST+i*DAY) for i in range(13)]
        copies = {}
        with History(self.database) as h:
            self.version = n.open_numbers(h, FIRST, LAYOUT)
            for i in range(13):
                self.add(h, i)
            for offset, sparse_first in enumerate((True, False)):
                day = FIRST + (13 + offset)*DAY
                report, copy, checks, start, end = adjacent_night(sparse_first=sparse_first, day=day)
                values = n.measure(day, report, copy, 1, zone=UTC)
                self.assertEqual(values, dict(quality="interrupted", periods=3, spacing=None, gap=74))
                self.version = n.append(h, str(day), values, self.version)
                progress = n.read(h)
                self.assertEqual(progress["comparison"]["referenceDates"], pinned13)
                selected = progress["comparison"]["selected"]
                self.assertEqual((selected["quality"], selected["periods"], selected["spacing"], selected["gap"]),
                                 ("interrupted", 3, None, 74))
                self.assertEqual((progress["count"], progress["last"]), (14 + offset, str(day)))
                copies[str(day)] = copy
                self.assertEqual(copy, render(report, start, end, UTC))
            rows_before = n.read(h)["rows"]
            self.assertEqual(h.scalar("SELECT count(*) FROM events"), 1)
        h = self.archive()
        reopened = n.read(h)
        self.assertEqual(reopened["revision"], self.version)
        self.assertEqual(reopened["comparison"]["referenceDates"], pinned13)
        self.assertEqual(reopened["rows"], rows_before)
        self.assertEqual(reopened["status"], "active")
        self.assertNotEqual(copies[str(FIRST+13*DAY)], copies[str(FIRST+14*DAY)])
        # Both interrupted nights stay out; the next qualifying date completes the reference.
        self.add(h, 15)
        final = n.read(h)
        expected = pinned13 + [str(FIRST+15*DAY)]
        self.assertEqual(final["comparison"]["referenceDates"], expected)
        self.assertEqual(final["comparison"]["reference"]["periods"],
                         dict(n=14, low=5, median=5, high=5))
        self.assertEqual(final["comparison"]["selected"]["quality"], "ok")
        # Later nights and a sustained change never move the pinned dates or edit stored rows.
        self.add(h, 16, 8)
        self.add(h, 17, 9)
        after = n.read(h)
        self.assertEqual(after["comparison"]["referenceDates"], expected)
        self.assertEqual(after["comparison"]["reference"]["periods"],
                         dict(n=14, low=5, median=5, high=5))
        interrupted = {r["date"]: (r["quality"], r["periods"], r["spacing"], r["gap"])
                       for r in after["rows"] if r["date"] in {str(FIRST+13*DAY), str(FIRST+14*DAY)}}
        self.assertEqual(interrupted,
                         {str(FIRST+13*DAY): ("interrupted", 3, None, 74),
                          str(FIRST+14*DAY): ("interrupted", 3, None, 74)})
        self.assertEqual(h.scalar("SELECT count(*) FROM events"), 1)

    def test_restart_preserves_old_numbers_and_never_mixes_placements(self):
        h = self.archive()
        for i in range(3):
            self.add(h, i)
        n.observe_placement(h, "b"*64)
        n.observe_placement(h, LAYOUT)
        old = n.read(h)
        self.assertEqual(old["status"], "paused")
        self.assertNotIn("comparison", old)
        self.assertIsNone(n.pending(h, ["2031-03-01"]))
        with self.assertRaises(n.Changed):
            n.manage(h, "restart", self.version, LAYOUT, self.now)
        with self.assertRaises(n.Changed):
            n.manage(h, "restart", old["revision"], None, self.now)
        reset = n.manage(h, "restart", old["revision"], LAYOUT, self.now)
        self.assertEqual(reset["count"], 3)
        self.assertEqual(reset["started"], "2031-03-02")
        self.assertNotIn("comparison", reset)
        key, version, size = n.pending(h, ["2031-03-03", "2031-03-01", "2031-03-02"])
        self.assertEqual((key, size), ("2031-03-02", 2))
        n.append(h, key, dict(quality="ok", periods=5, spacing=61, gap=101), version)
        self.assertEqual(n.read(h)["comparison"]["referenceDates"], [key])
        self.assertNotIn("comparison", n.read(h, FIRST))
        after = int(datetime(2031, 3, 2, 22).timestamp()*1000)
        self.assertEqual(n.manage(h, "restart", n.read(h)["revision"], LAYOUT, after)["started"], "2031-03-04")

    def test_clear_and_stop_survives_restart_without_regenerating(self):
        with History(self.database) as h:
            self.version = n.open_numbers(h, FIRST, LAYOUT)
            self.add(h, 0)
            self.add(h, 1)
            snapshot = n.read(h)
            with patch.object(n, "_store", side_effect=sqlite3.OperationalError), self.assertRaises(sqlite3.Error):
                n.manage(h, "clear", self.version, None, self.now)
            self.assertEqual(n.read(h), snapshot)
            result = n.manage(h, "clear", self.version, None, self.now)
            self.assertEqual(result["status"], "cleared")
            self.assertEqual(result["count"], 0)
            self.assertEqual(h.scalar("SELECT count(*) FROM events"), 1)
            self.assertIsNone(n._metadata(h.db)["placement"])
            with self.assertRaises(n.Changed):
                self.add(h, 3)
        h = self.archive()
        self.assertEqual(n.read(h)["status"], "cleared")
        self.assertIsNone(n.pending(h, [str(FIRST), "2031-03-01"]))
        with self.assertRaises(n.Changed):
            n.manage(h, "restart", self.version, None, self.now)
        result = n.manage(h, "restart", self.version, LAYOUT, self.now)
        self.assertEqual(result["count"], 0)
        self.assertIsNone(n.pending(h, ["2031-03-01"]))

    def test_no_short_policy_recovery_even_after_clear(self):
        with History(self.database) as h:
            revision = n.open_numbers(h, FIRST, LAYOUT)
            n.manage(h, "clear", revision, None, self.now)
        with self.assertRaises(ValueError):
            change_policy(self.database, self.settings, enable=False)

    def dashboard(self, enabled=True):
        dashboard = Dashboard(self.sources, self.settings, False, history_path=self.database,
                              morning_reports=True, morning_route=ROUTE,
                              nightly_history_from=str(FIRST) if enabled else None)
        self.addCleanup(dashboard.state.close)
        return dashboard

    def test_report_check_followup_is_idempotent_and_isolated(self):
        d = self.dashboard()
        def take(a, b):
            report = d.overnight(a, b)
            report["bathroom_review"] = synthetic()[0]["bathroom_review"]
            return report
        self.assertEqual(d.reports.check(take, self.now), "ready")
        original = d.reports.download("2031-03-01")
        self.assertTrue(original)
        with patch.object(n, "_space", side_effect=OSError):
            self.assertFalse(d.collect_numbers())
            self.assertTrue(d.movement_history()["delayed"])
            self.assertEqual(d.reports.status()["status"], "ready")
        self.assertFalse(d.collect_numbers())
        result = d.movement_history()
        self.assertFalse(result["delayed"])
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["comparison"]["selected"]["quality"], "ok")
        self.assertEqual(result["comparison"]["selected"]["periods"], 1)
        self.assertFalse(d.collect_numbers())
        self.assertEqual(result, d.movement_history())
        d.movement_history(change=dict(action="clear", revision=result["revision"]))
        self.assertFalse(d.collect_numbers())
        self.assertEqual(d.reports.download("2031-03-01"), original)
        self.assertEqual(d.movement_history()["count"], 0)

    def test_days_added_before_opt_in_backfill_in_order_and_reopen_from_the_same_point(self):
        d = self.dashboard(enabled=False)
        def take(a, b):
            return dict(d.overnight(a, b), bathroom_review=synthetic()[0]["bathroom_review"])
        self.assertEqual(d.reports.check(take, self.now), "ready")
        self.assertFalse(d.collect_numbers())
        self.assertIsNone(d.state.with_history(lambda h: n._metadata(h.db)))
        second = self.now + 86_400_000
        with patch("time.time", return_value=second/1000):
            self.assertEqual(d.reports.check(take, second), "ready")
            first_copy = d.reports.download("2031-03-01")
            d.state.close()
            d = self.dashboard()
            self.assertEqual(d.reports.check(take, second), "ready")
            self.assertTrue(d.collect_numbers())
            first = d.movement_history()
            self.assertEqual(first["last"], "2031-03-01")
            d.state.close()
            d = self.dashboard()
            self.assertEqual(d.reports.check(take, second), "ready")
            self.assertFalse(d.collect_numbers())
            result = d.movement_history()
            self.assertEqual(result["last"], "2031-03-02")
            self.assertEqual(result["count"], 2)
            self.assertEqual(result["comparison"]["referenceDates"], ["2031-03-01"])
            self.assertEqual(result["comparison"]["selected"]["quality"], "motion")
            self.assertEqual(d.reports.download("2031-03-01"), first_copy)

    def test_settings_rename_pause_and_disable_even_when_compact_metadata_fails(self):
        d = self.dashboard()
        doc = dict(sources=[dict(v, id=k) for k, v in CONFIG.items()], rooms={"Study": "Renamed"})
        before = d.movement_history()
        d.set_settings(doc)
        self.assertEqual(before, d.movement_history())
        # A comparison failure must not block a device being disabled.
        doc["sources"][0]["enabled"] = False
        with patch.object(n, "observe_placement", side_effect=sqlite3.OperationalError):
            d.set_settings(doc)
        self.assertFalse(d.settings["0"]["enabled"])
        with self.assertRaises(ValueError):
            d.movement_history()
        self.assertEqual(d.reports.check(d.overnight, self.now), "ready")
        self.assertFalse(d.collect_numbers())
        self.assertEqual(d.movement_history()["status"], "paused")
        doc["sources"][0]["enabled"] = True
        d.set_settings(doc)
        self.assertEqual(d.movement_history()["status"], "paused")

    def test_worker_request_needs_explicit_gateway_header_and_fresh_revision(self):
        d = self.dashboard()
        token = secrets.token_urlsafe(32)
        path = "/api/nightly-numbers"
        with DashboardServer(0, d, token) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()

            def request(status, suffix="", *, body=None, edit=None):
                headers = {"Authorization": "Bearer "+token, "Content-Type": "application/json"}
                if edit:
                    headers["X-Guardian-Numbers"] = edit
                client = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                try:
                    client.request("GET" if body is None else "POST", path+suffix, body=body, headers=headers)
                    reply = client.getresponse()
                    self.assertEqual(reply.status, status)
                    return json.loads(reply.read())
                finally:
                    client.close()
            try:
                request(403)
                request(403, edit="manage")
                state = request(200, edit="read")
                change = json.dumps(dict(action="clear", revision=state["revision"])).encode()
                request(403, body=change, edit="read")
                request(400, body=b'{"action":"restart"}', edit="manage")
                request(400, body=b'{"action":3,"action":4}', edit="manage")
                request(400, "/2031-02-30", edit="read")
                self.assertEqual(request(200, body=change, edit="manage")["status"], "cleared")
                request(409, body=change, edit="manage")
                d.numbers_enabled = False
                request(404, edit="read")
            finally:
                server.shutdown()
                worker.join()
