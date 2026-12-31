"""Invented route and sampler evidence. No network or household archives."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import time
import unittest

from hub.dashboard import Dashboard
from hub.history import iso
from hub.morning import render, window
from hub.night_checks import (LIMITED_PERSON, NEW_SESSION, NO_REPLY, NO_SCENE, NO_SCENE_LIMITED,
                              OFF_SCHEDULE, SCENE_ONLY, NightChecks, Point, _quality,
                              camera_checks, review_checks, saved_checks)
from hub.passage import BRIGHT, DIM, MINUTE, PERSON, Route, analyze, describe
from hub.report_store import RETENTION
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


def slots(minute, *, person=True, scene=True, skip=(), changed=()):
    return [Point(minute + i*2000,
                  person=person(i) if callable(person) else person,
                  scene=scene(i) if callable(scene) else scene,
                  changed=i in changed)
            for i in range(30) if i not in skip]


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
    def test_reopen_archive_between_sightings_then_pause_schedule_and_lose_one_feed(self):
        """A real disposable database, a fresh dashboard and two independent interruptions."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def reopen():
            return Dashboard([(k, "http://127.0.0.1:1/v1/frame", "unused") for k in ROOMS],
                             root/"settings.json", False, history_path=root/"data.sqlite3",
                             morning_reports=True, morning_route=ROUTE)

        def events(app, rows):
            for second, room, signal in rows:
                app.state._timeline.archive.import_event(dict(
                    id=f"{second:024x}", source_id=room, room=room, label="private", direction=None,
                    at=iso(at(second)), type=signal))

        def sample(app, first, end):
            baseline = time.monotonic()
            for s in range(first, end, 2):
                if 600 <= s < 960:  # Scheduler stopped for six minutes.
                    continue
                available = set(ROOMS) - ({"c"} if 1020 <= s < 1080 else set())
                now, wall = baseline+s-first, at(s)/1000
                slot, _ = app.state.begin_round(available, now=now, wall=wall)
                for key in available:
                    app.state.observe(key, frame(s), poll_round=slot, now=now, wall=wall)

        pair = BASE + [(55, "b", "motion_in_view"), (295, "b", "motion_in_view")]
        first = reopen()
        try:
            first.set_settings(dict(rooms=ROOMS, sources=[dict(id=k, **v) for k, v in SETTINGS.items()]))
            # A plausible arrival, then the first of two passage sightings.
            events(first, [(12, "c", PERSON), (13, "c", "motion_in_view"), (25, "b", PERSON),
                           (26, "b", "motion_in_view"), (35, "a", PERSON)])
            events(first, [(60+s, room, kind) for s, room, kind in pair if s < 90])
            sample(first, 0, 150)
            self.assertEqual(first.snapshot()["night_slots"], dict.fromkeys(ROOMS, 75))
        finally:
            first.state.close()

        second = reopen()
        self.addCleanup(second.state.close)
        self.assertEqual(len(second.overnight(START, END)["events"]), 8)
        self.assertFalse(second.snapshot()["night_slots"])
        # One pair across lost history, one across the stall, one with good checks.
        for offset in (60, 480, 1200):
            events(second, [(offset+s, room, kind) for s, room, kind in pair if offset+s >= 180])
        sample(second, 180, (END-START)//1000)
        writer = second.reports
        self.assertEqual(writer.check(second.morning_snapshot, END+60_000), "ready")
        saved = writer.download(str(DAY))
        def stamp(t):
            dt = datetime.fromtimestamp(at(t)/1000).astimezone()
            return dt.strftime("%H:%M %z" if END-START != 9*3600000 else "%H:%M")

        for index in (1, 2, 3):
            self.assertIn(f"Gap | {index} | {stamp(0)} to {stamp(180)} | No checks measured.", saved.decode())
            self.assertIn(f"Gap | {index} | {stamp(600)} to {stamp(960)} | No checks measured.", saved.decode())
        self.assertIn(f"Gap | 3 | {stamp(1020)} to {stamp(1080)} | No usable person checks or scene replies.",
                      saved.decode())
        self.assertIn(b"Bathroom trips | 1 possible", saved)
        self.assertEqual(saved.count(b"| Unresolved |"), 2)
        context = second.morning_context(str(DAY))
        row = context["week"]["rows"][0]
        self.assertEqual(row["possible"], 1)
        self.assertIsNone(row["routine"]["arrival"]["time"])
        self.assertIn("10:10 PM", row["interruptions"])
        self.assertIn("Den", row["interruptions"])
        self.assertIn("10:16 PM", row["interruptions"])
        self.assertEqual(row["interruptedBins"], [])
        self.assertNotIn("private", json.dumps(row))
        self.assertEqual(writer.download(str(DAY)), saved)
        correction = dict(date=str(DAY), version=row["correction"]["version"],
                          bedtime=None, arrival="22:01", start=None)
        edited = second.morning_context(str(DAY), correction)["week"]["rows"][0]
        self.assertEqual(edited["correction"]["arrival"]["value"], "22:01")
        self.assertIsNone(edited["routine"]["arrival"]["time"])
        # Restart once more after publishing. The verified report survives.
        second.state.close()
        third = reopen()
        self.addCleanup(third.state.close)
        self.assertEqual(third.reports.check(third.morning_snapshot, END+90_000), "ready")
        self.assertEqual(third.reports.download(str(DAY)), saved)
        self.assertEqual(third.morning_context(str(DAY))["week"]["rows"][0], edited)
        third.reports.check(third.morning_snapshot, START + RETENTION)
        self.assertIsNone(third.reports.download(str(DAY)))
        self.assertIsNone(third.morning_context(str(DAY)))
        self.assertNotIn(str(DAY), third.reports.annotations.read_text())

    def test_inner_interval_inclusive_before_and_after_are_context(self):
        for s in [60, 110, 300]:
            self.assertEqual(outcome({}, (s, "c", PERSON)), "Excluded")
        self.assertEqual(outcome(series(), (59, "c", PERSON), (301, "c", PERSON)), "Possible")
        self.assertEqual(outcome(series(), (100, "c", "doorway_motion")), "Unresolved")
        self.assertEqual(outcome(series(), (100, "c", BRIGHT)), "Possible")
        self.assertFalse(result(series(), rows=BASE[::3])["outcomes"])

    def test_full_minute_without_scene_replies_interrupts_scene_coverage_and_keeps_person_evidence(self):
        checks = series()
        checks["c"] = sorted(
            [p for p in checks["c"] if not at(60) <= p.slot < at(120)]
            + [Point(at(60 + i*2), person=i == 15, scene=False,
                     positive=at(90) if i == 15 else None) for i in range(30)],
            key=lambda p: p.slot)
        decision = result(checks)
        self.assertIn(dict(index=3, start=at(60), end=at(120), reason=NO_SCENE_LIMITED), decision["gaps"])
        self.assertFalse(any(g["start"] == at(60) and g["reason"] == "Limited person and scene checks."
                             for g in decision["gaps"]))
        self.assertEqual(decision["rooms"][2], dict(label="Den", total=180, person=151, scene=150))
        self.assertEqual(decision["outcomes"][0]["status"], "Excluded")
        self.assertIn("Den recorded a person between sightings.", decision["outcomes"][0]["note"])

    def test_capability_classification_distinguishes_missing_from_sparse_and_negative(self):
        minute = START
        def classify(person=True, scene=True, skip=(), changed=()):
            return _quality(slots(minute, person=person, scene=scene, skip=skip, changed=changed),
                            minute, [])
        self.assertEqual(classify(), "")
        self.assertEqual(classify(person=False, scene=False), NO_REPLY)
        self.assertEqual(classify(scene=False), NO_SCENE)
        self.assertEqual(classify(person=lambda i: i == 15, scene=False), NO_SCENE_LIMITED)
        self.assertEqual(classify(person=lambda i: i < 15, scene=False), NO_SCENE_LIMITED)
        self.assertEqual(classify(person=lambda i: i % 2 == 0, scene=False), NO_SCENE)
        self.assertEqual(classify(person=False), SCENE_ONLY)
        self.assertEqual(classify(scene=lambda i: i < 14), "Limited scene replies.")
        self.assertEqual(classify(person=lambda i: i < 10), LIMITED_PERSON)
        self.assertEqual(classify(person=lambda i: i < 10, scene=lambda i: i < 14),
                         "Limited person and scene checks.")
        self.assertEqual(classify(person=False, scene=lambda i: i < 5),
                         "Few scene replies and no usable person checks.")
        self.assertEqual(classify(skip=range(10, 16)), OFF_SCHEDULE)
        self.assertEqual(classify(changed=(0,)), NEW_SESSION)

    def test_boundary_loss_flags_resuming_minute_without_mislabeling_zero_scene(self):
        previous = slots(START)
        minute = START + MINUTE
        resuming = slots(minute, scene=lambda i: i >= 7)
        self.assertEqual(_quality(resuming, minute, previous), "Limited scene replies.")
        self.assertEqual(_quality(slots(minute, scene=False), minute, previous), NO_SCENE)
        self.assertEqual(_quality(slots(minute, person=lambda i: i >= 7, scene=False),
                                 minute, previous), NO_SCENE_LIMITED)
        self.assertEqual(_quality(slots(minute, person=lambda i: i >= 7), minute, previous),
                         LIMITED_PERSON)
        self.assertEqual(_quality(slots(minute), minute, []), "")

    def test_zero_scene_warning_roundtrips_through_report_text_and_saved_checks(self):
        checks = series()
        checks["c"] = sorted(
            [p for p in checks["c"] if not at(60) <= p.slot < at(120)]
            + [Point(at(60 + i*2), person=i == 15, scene=False) for i in range(30)],
            key=lambda p: p.slot)
        _, snapshot = camera_checks(ROUTE, ROOMS, {}, checks, START, at(360))
        self.assertEqual(snapshot["gaps"],
                         [dict(index=3, start=at(60), end=at(120), reason=NO_SCENE_LIMITED)])
        events = [dict(id="1", source_id="private-b", room_id="b", room_label="Hall",
                       at=iso(at(60)), type=PERSON)]
        report = dict(as_of_ms=at(360), history=dict(persistent=True, status="ok"),
                      events=events, bathroom_review=snapshot)
        copy = render(report, START, at(360), timezone.utc)
        self.assertIn("Room 3 | 151 of 180 person checks usable | 150 scene replies | Den", copy)
        self.assertIn(NO_SCENE_LIMITED, copy)
        self.assertNotIn(NO_SCENE, copy)
        self.assertEqual(saved_checks(copy, START, at(360), timezone.utc),
                         dict(rooms=[dict(label=p["label"]) for p in snapshot["rooms"]],
                              gaps=snapshot["gaps"]))

    def test_adjacent_zero_scene_orders_keep_distinct_warnings_and_sparse_person_minute(self):
        reports, parsed = [], []
        for sparse_first in (True, False):
            checks = series()
            sparse, healthy = (60, 120) if sparse_first else (120, 60)
            checks["c"] = sorted(
                [p for p in checks["c"] if not at(60) <= p.slot < at(180)]
                + [Point(at(s), person=(sparse <= s < sparse + 60 and s == sparse)
                         or healthy <= s < healthy + 60, scene=False)
                   for s in range(60, 180, 2)],
                key=lambda p: p.slot)
            _, snapshot = camera_checks(ROUTE, ROOMS, {}, checks, START, at(360))
            self.assertEqual(snapshot["gaps"], [
                dict(index=3, start=at(60), end=at(120),
                     reason=NO_SCENE_LIMITED if sparse_first else NO_SCENE),
                dict(index=3, start=at(120), end=at(180),
                     reason=NO_SCENE if sparse_first else NO_SCENE_LIMITED)])
            events = [dict(id=str(n), source_id="private-" + room, room_id=room,
                           room_label=ROOMS[room], at=iso(at(second)), type=signal)
                      for n, (second, room, signal) in enumerate(sorted(BASE))]
            report = dict(as_of_ms=at(360), history=dict(persistent=True, status="ok"),
                          events=events, bathroom_review=snapshot)
            copy = render(report, START, at(360), timezone.utc)
            gaps = saved_checks(copy, START, at(360), timezone.utc)["gaps"]
            parsed.append(gaps)
            sparse_gap = next(g for g in gaps if g["reason"] == NO_SCENE_LIMITED)
            self.assertEqual((sparse_gap["start"], sparse_gap["end"]),
                             (at(sparse), at(sparse + 60)))
            reports.append(copy)
        self.assertEqual(parsed, [
            [dict(index=3, start=at(60), end=at(120), reason=NO_SCENE_LIMITED),
             dict(index=3, start=at(120), end=at(180), reason=NO_SCENE)],
            [dict(index=3, start=at(60), end=at(120), reason=NO_SCENE),
             dict(index=3, start=at(120), end=at(180), reason=NO_SCENE_LIMITED)]])
        self.assertNotEqual(reports[0], reports[1])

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
