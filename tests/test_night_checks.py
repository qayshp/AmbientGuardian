"""Invented route and sampler evidence. No network or household archives."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import tempfile
import time
import unittest

from hub.dashboard import Dashboard
from hub.history import iso
from hub.morning import render, window
from hub.night_checks import NightChecks, Point, review_checks
from hub.passage import BRIGHT, DIM, PERSON, Route, analyze, describe
from hub.rooms import RoomState


DAY = date.today() - timedelta(days=1)
START, END = window(DAY)
ROUTE = Route("a", "b", START, "c")
ROOMS = {"a": "Study", "b": "Hall", "c": "Den"}
BASE = [(10, "b", BRIGHT), (60, "b", PERSON), (300, "b", PERSON), (305, "b", DIM)]
SETTINGS = {k: dict(room=k, label="Test", enabled=True, event_images=False) for k in ROOMS}


def at(s):
    return START + s * 1000


def series():
    return {k: [Point(at(s), True, True) for s in range(0, 360, 2)] for k in ROOMS}


def result(checks, extra=(), rooms=ROOMS, aliases=None, rows=BASE):
    events = [dict(id=str(n), source_id="private-" + room, room_id=room, room_label=rooms[room],
                   at=iso(at(second)), type=signal)
              for n, (second, room, signal) in enumerate(sorted([*rows, *extra]))]
    report = dict(as_of_ms=END, events=events, history=dict(persistent=True, status="ok"))
    review = analyze(report, START, END, ROUTE, rooms, aliases or {})
    report["passage_review"] = describe(review, START, END)
    return review_checks(report, review, ROUTE, rooms, aliases or {}, checks, START, END)


def outcome(checks, *extra):
    return result(checks, extra)["outcomes"][0]["status"]


def frame(seq, person=False, session="test"):
    return dict(sequence=seq, session=session, health="ok", person_visible=person,
                age_upper_ms=0, scene_supported=True, freshness="fresh",
                time_basis="sensor-realtime", capture_elapsed_ms=seq*2000)


class NightChecksTests(unittest.TestCase):
    def test_inner_interval_inclusive_before_and_after_are_context(self):
        for s in [60, 110, 300]:
            self.assertEqual(outcome({}, (s, "c", PERSON)), "Excluded")
        self.assertEqual(outcome(series(), (59, "c", PERSON), (301, "c", PERSON)), "Possible")
        self.assertEqual(outcome(series(), (100, "c", "doorway_motion")), "Unresolved")
        self.assertEqual(outcome(series(), (100, "c", BRIGHT)), "Possible")
        self.assertFalse(result(series(), rows=BASE[::3])["outcomes"])

    def test_labels_never_identify_route_and_collapsed_alias_fails_closed(self):
        checks = series()
        self.assertEqual(result(checks, rooms=ROOMS | {"c": "Changed"})["other"], "Changed")
        self.assertIsNone(result(checks, aliases={"c": "a"}))
        checks["z"] = checks.pop("c")
        self.assertEqual(result(checks, rooms=ROOMS | {"z": "Loft"},
                                aliases={"c": "z"})["outcomes"][0]["status"], "Possible")
        checks["c"] = None
        self.assertEqual(outcome(checks), "Unresolved")

    def test_same_totals_different_gaps_and_no_coarse_or_missing_credit(self):
        def dark(s):
            checks = series()
            checks["c"][s:s+30] = [Point(p.slot, False, True) for p in checks["c"][s:s+30]]
            return result(checks)
        outside, inside = dark(0), dark(60)
        self.assertEqual(inside["rooms"], outside["rooms"])
        self.assertEqual(outside["outcomes"][0]["status"], "Possible")
        self.assertEqual(inside["outcomes"][0]["status"], "Unresolved")
        self.assertIn("Scene replies only", inside["outcomes"][0]["note"])
        self.assertEqual(outcome({}), "Unresolved")
        self.assertEqual(result({})["gaps"][0], dict(index=1, start=START, end=END,
                                                   reason="No checks measured."))

    def test_sparse_results_restart_clock_step_and_break_across_minute(self):
        for start, stop in [(110, 130), (130, 160)]:
            checks = series()
            checks["c"] = [Point(p.slot, False, True) if at(start) < p.slot < at(stop) else p
                           for p in checks["c"]]
            self.assertEqual(outcome(checks), "Unresolved")
            self.assertTrue(any(g["index"] == 3 and g["start"] < at(300) for g in result(checks)["gaps"]))
        log = NightChecks()
        log.begin(SETTINGS, 1, START/1000)
        log.begin(SETTINGS, 3, START/1000+120)
        self.assertEqual(len(log.points["b"]), 1)
        checks = series()
        checks["c"] = checks["c"][34:]  # restart eight seconds into the pair
        self.assertEqual(outcome(checks), "Unresolved")
        checks = series()
        checks["c"][50] = Point(at(100), True, True, changed=True)
        self.assertEqual(outcome(checks), "Unresolved")

    def test_scene_only_during_return_and_conflicting_positives(self):
        for room in ("a", "b"):
            checks = series()
            checks[room] = [Point(p.slot, False, True) for p in checks[room]]
            decision = result(checks)["outcomes"][0]
            self.assertEqual(decision["status"], "Possible")
            self.assertIn(ROOMS[room], decision["note"])
            checks[room][90] = Point(at(180), True, True, at(180))
            self.assertEqual(outcome(checks), "Unresolved")
            checks[room] = []
            self.assertEqual(outcome(checks), "Unresolved")

    def test_active_positive_without_an_onset_busy_late_and_change(self):
        state = RoomState(SETTINGS, now=0, measure_night=True)
        self.addCleanup(state.close)
        for seq in range(180):
            wall = at(seq*2)/1000
            slot, _ = state.begin_round(set(ROOMS), now=1+seq*2, wall=wall)
            for key in ROOMS:
                state.observe(key, frame(seq, key == "c"), poll_round=slot, now=1+seq*2, wall=wall)
        self.assertEqual(len(state._timeline.events), 1)
        self.assertEqual(outcome(state._night.snapshot(SETTINGS, START, END)), "Excluded")
        later, _ = state.begin_round({"a"}, now=361, wall=at(360)/1000)
        state.observe("c", frame(181), poll_round=slot, now=361, wall=at(360)/1000)
        self.assertFalse(state._night.points["c"][-1].person)
        state.configure(SETTINGS | {"c": dict(SETTINGS["c"], enabled=False)}, now=362)
        state.observe("a", frame(182), poll_round=later, now=362, wall=at(361)/1000)
        self.assertFalse(state._night.points)

    def test_optional_profile_strict_and_expiry(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root/"route.json"
        base = dict(origin="a", passage="b", since=iso(START))
        for key in ["a", "b", None, 1, ""]:
            path.write_text(json.dumps(dict(base, other_room=key)))
            with self.assertRaises(ValueError):
                Route.load(path)
        path.write_text(json.dumps(dict(base, other_room="c")))
        self.assertEqual(Route.load(path), ROUTE)
        log = NightChecks()
        log.begin(SETTINGS, 0, START/1000)
        self.assertTrue(log.collecting)
        midday = datetime.combine(DAY, datetime.min.time()).replace(hour=12).timestamp()
        log.begin(SETTINGS, midday-START/1000, midday)
        self.assertFalse(log.points)
        self.assertFalse(log.collecting)

    def test_automatic_writer_opt_in_immutable_daily_text_and_no_api_expansion(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        dashboard = Dashboard([(k, "http://127.0.0.1:1/v1/frame", "unused") for k in ROOMS],
                              root/"settings.json", False, history_path=root/"data.sqlite3",
                              morning_reports=True, morning_route=ROUTE)
        self.addCleanup(dashboard.state.close)
        dashboard.set_settings(dict(rooms=ROOMS, sources=[dict(id=k, **v) for k, v in SETTINGS.items()]))
        activity = BASE + [(55, "b", "motion_in_view"), (295, "b", "motion_in_view")]
        for i, (second, room, signal) in enumerate(activity):
            dashboard.state._timeline.archive.import_event(dict(
                id=f"{i:024x}", source_id=room, room=room, label="private", direction=None,
                at=iso(at(second)), type=signal))
        baseline = time.monotonic()
        for s in range(0, 360, 2):
            slot, _ = dashboard.state.begin_round(set(ROOMS), now=baseline+s, wall=at(s)/1000)
            for key in ROOMS:
                dashboard.state.observe(key, frame(s), poll_round=slot, now=baseline+s, wall=at(s)/1000)
        self.assertNotIn("bathroom_review", dashboard.overnight(START, END))
        self.assertEqual(dashboard.snapshot()["night_slots"], dict.fromkeys(ROOMS, 180))
        writer = dashboard.reports
        self.assertEqual(writer.check(dashboard.morning_snapshot, END+60_000), "ready")
        saved = writer.download(str(DAY))
        self.assertIn(b"Bathroom trips | 1 possible\n", saved)
        self.assertIn(b"| Possible |", saved)
        self.assertNotIn(b"private", saved)
        self.assertNotIn(b"Coverage is unknown.", saved)
        dashboard.state._night.clear()
        fresh = render(dashboard.morning_snapshot(START, END), START, END)
        self.assertIn("Bathroom trips | Estimate unavailable", fresh)
        self.assertIn("1 unresolved", fresh)
        self.assertEqual(writer.check(dashboard.morning_snapshot, END+90_000), "ready")
        self.assertEqual(writer.download(str(DAY)), saved)
