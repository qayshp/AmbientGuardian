"""Optional paired browser smoke test. All data and keys are disposable."""
import argparse
from datetime import date, timedelta
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from hub import nightly_numbers
from hub.dashboard import Dashboard, DashboardServer
from hub.history import iso
from hub.morning import window
from hub.night_checks import Point, camera_checks, review_checks
from hub.passage import Route, analyze, describe
from hub.retention import change_policy
from hub.story import build


def seed_pair_reviews(dashboard):
    """Two reports where sharing a group or a clock label cannot justify a join."""
    modern = date.today() - timedelta(days=1)
    while any(window(d)[1] - window(d)[0] != 9 * 3_600_000 for d in (modern, modern - timedelta(days=1))):
        modern -= timedelta(days=1)
    legacy = modern - timedelta(days=1)
    photo = (Path(__file__).resolve().parents[1] / "fixtures" / "camera.jpg").read_bytes()
    for day in (legacy, modern):
        start, end = window(day)
        at = start + 190 * 60_000  # 01:10:00
        records = [(-30, "B", "view_brighter"), (0, "B", "motion_in_view"),
                   (240, "B", "motion_in_view"), (241, "B", "person_detected"), (270, "B", "view_darker")]
        if day == modern:
            # The saved 01:11–01:14 decision begins AFTER the other-room event.
            # The movement pattern begins before it and uses the first person event.
            records += [(5, "B", "person_detected"), (30, "C", "person_detected"),
                        (65, "B", "person_detected")]
        else:
            # Motion anchors keep both group summaries unchanged when the first
            # sighting moves ten seconds within the same displayed minute.
            records += [(15, "B", "person_detected"), (25, "B", "motion_in_view"),
                        (250, "B", "motion_in_view")]
        for i, (offset, room, kind) in enumerate(sorted(records)):
            assert dashboard.state._timeline.archive.import_event(dict(
                at=iso(at + offset * 1000), id=f"{day.toordinal()*100+i:024x}", type=kind,
                source_id=str("ABC".index(room)), room="Room " + room, label="Test", direction=None), photo)

        def snapshot(a, b):
            report = dashboard.overnight(a, b)
            points = [Point(t, person=True, scene=True) for t in range(a, b, 2000)]
            series = {"Room " + key: points for key in "ABC"}
            route = dashboard.morning_route, dashboard.rooms, dashboard.room_aliases
            if day == legacy:
                first = next(e for e in report["events"] if e["type"] == "person_detected")
                first["at"] = iso(at + 5000)
                review = analyze(report, a, b, *route)
                report["passage_review"] = describe(review, a, b, sampled=True)
                report["bathroom_review"] = review_checks(report, review, *route, series, a, b)
            else:
                keys, checks = camera_checks(*route, series, a, b)
                report["bathroom_review"] = checks
                report["story"] = build(report, a, b, keys, checks, series)
            return report

        assert dashboard.reports.check(snapshot, end + 60_000) == "ready"
        expected = b"Possible | 1" if day == legacy else b"Trip | 1:11 AM to 1:14 AM | Possible"
        assert expected in dashboard.reports.download(str(day))
    return str(legacy), str(modern)


def exercise(dashboard, *args):
    token = secrets.token_urlsafe(32)
    with DashboardServer(0, dashboard, token) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), str(server.server_port), *args],
                           input=token, text=True, timeout=75, check=True)
        finally:
            server.shutdown()
            worker.join()


def check(*, pairs=False):
    with tempfile.TemporaryDirectory() as base:
        root = Path(base)
        sources = [(str(i), "http://127.0.0.1:1/v1/frame", "unused") for i in range(3)]
        def reopen(first_day=None):
            return Dashboard(sources, root / "settings.json", False,
                             nightly_history_from=first_day,
                             history_path=root / "demo.sqlite3", morning_reports=True,
                             morning_route=Route("Room A", "Room B", 0, "Room C"))

        dashboard = reopen()
        try:
            dashboard.set_settings(dict(
                sources=[dict(id=str(i), room="Room " + letter, label="Test " + letter,
                              enabled=True, event_images=letter != "A") for i, letter in enumerate("ABC")],
                rooms={"Room A": "Study", "Room B": "Main passage", "Room C": "Front room"}))
            if pairs:
                exercise(dashboard, "--pairs", *seed_pair_reviews(dashboard))
                return
            yesterday = date.today() - timedelta(days=1)
            start, end = window(yesterday)
            if end - start < 9 * 3_600_000:
                yesterday -= timedelta(days=1)
                start, end = window(yesterday)
            for n in range(126):
                kind = ["person_detected", "motion_in_view", "view_brighter", "view_darker", "doorway_motion"][n % 5]
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(start + n*240_000), id=f"{n+1:024x}", type=kind, source_id=str(n % 2),
                    room="Room A" if n % 2 == 0 else "Room B", label="Test",
                    direction="left_to_right" if kind == "doorway_motion" else None))
            # A separate night with two passage pairs and a single sighting.
            example = yesterday - timedelta(days=1)
            first, last = window(example)
            sample = [(15, "A", "person_detected"), (1200, "B", "view_brighter"),
                      (1210, "B", "person_detected"), (1230, "B", "person_detected"),
                      (1340, "C", "person_detected"), (1510, "B", "motion_in_view"),
                      (1520, "B", "person_detected"), (1535, "B", "view_darker")]
            for i, (sec, room, kind) in enumerate(sample + [(t + 4500, r, k) for t, r, k in sample]
                                                  + [(8100, "B", "person_detected")]):
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(first + sec * 1000), id=f"{i+200:024x}", type=kind, source_id=str("ABC".index(room)),
                    room="Room " + room, label="Test", direction=None))
            reports = dashboard.reports
            narrative = example - timedelta(days=2)
            # The comparison spans saved and archive-only nights separated
            # by an empty night with one post-cutoff movement. Use offsets
            # so a daylight saving change cannot move these across midnight.
            for days, minutes in [(3, [-150, -90]), (2, [24]), (1, [-120, -80, -30, 19])]:
                previous = narrative - timedelta(days=days)
                evening, cutoff = window(previous)
                if days == 3:
                    # An archive-only night with a distinct evening arrival.
                    # Display names are deliberately different from the route IDs.
                    route = [(-46, "C"), (-45, "B"), (-44, "A"), (-43, "A")]
                    for j, (minute, room) in enumerate(route):
                        for k, kind in enumerate(("person_detected", "motion_in_view")):
                            if j == 3 and k:
                                continue
                            dashboard.state._timeline.archive.import_event(dict(
                                at=iso(evening + minute*60_000 + k*1000), id=f"{700+j*2+k:024x}",
                                type=kind, source_id=str("ABC".index(room)), room="Room " + room,
                                label="Test", direction=None))
                for i, offset in enumerate(minutes):
                    dashboard.state._timeline.archive.import_event(dict(
                        at=iso(cutoff + offset*60_000), id=f"{500+days*10+i:024x}",
                        type="motion_in_view", source_id="0", room="Room A", label="Test", direction=None))
                if days == 1:
                    assert reports.check(dashboard.overnight, cutoff + 60_000) == "ready"
            lo, hi = window(narrative)
            # One known model estimate and one unknown for correction checks.
            # The evening activity precedes the saved report's 10 PM cutoff.
            for i, offset in enumerate(sorted([*range(-105, -88, 2), -104])):
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(lo + offset*60_000), id=f"{600+i:024x}",
                    type="person_detected" if offset == -104 else "motion_in_view",
                    source_id="0", room="Room A", label="Test", direction=None))
            timed = [(100, "A", "motion_in_view"), (200, "C", "person_detected"),
                     (3600, "B", "view_brighter"), (3610, "B", "person_detected"),
                     (3615, "B", "motion_in_view"), (3645, "B", "view_darker"),
                     (3980, "B", "view_brighter"), (3990, "B", "person_detected"),
                     (4000, "B", "motion_in_view"), (4020, "B", "view_darker"),
                     (10800, "C", "motion_in_view"), ((hi-lo)//1000+300, "A", "motion_in_view")]
            # Two passage bursts, one with a missed person, and unrelated
            # rapid changes in the other camera. Public JPEGs only.
            timed += [(11160, "B", "person_detected"), (11165, "B", "motion_in_view"),
                      (11180, "B", "person_detected"),
                      (11520, "B", "motion_in_view"), (11526, "B", "motion_in_view")]
            # Another visit within the same whole-house movement period.
            # The middle notice must not split the two bursts of motion.
            timed += [(12300, "B", "motion_in_view"), (12305, "B", "person_detected"),
                      (12480, "B", "person_detected"), (12660, "B", "motion_in_view"),
                      (12665, "B", "person_detected")]
            # A separate evening return with an intervening person detection.
            timed += [(5810, "B", "view_brighter"), (5820, "B", "person_detected"),
                      (5825, "B", "motion_in_view"), (6010, "C", "person_detected"),
                      (6120, "B", "person_detected"), (6125, "B", "motion_in_view"),
                      (6130, "B", "view_darker")]
            for offset in (8100, 8400, 8700):
                timed += [(offset, "C", "view_darker"), (offset+6, "C", "view_brighter")]
            fixtures = Path(__file__).resolve().parents[1] / "fixtures"
            for i, (sec, room, kind) in enumerate(timed):
                photo = (fixtures / ("camera.jpg" if i % 2 else "chelsea.jpg")).read_bytes()
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(lo + sec * 1000), id=f"{i+400:024x}", type=kind, source_id=str("ABC".index(room)),
                    room="Room " + room, label="Test", direction=None), photo if room != "A" else None)
            # Simulate two gaps, including one that overlaps recorded motion.
            # Keep actual events visible, even in an unmeasured quarter-hour.
            baseline = time.monotonic()
            for sec in range(0, (hi-lo)//1000, 2):
                if 3600 <= sec < 3960 or 10800 <= sec < 11100:
                    continue
                now, wall = baseline + sec, lo/1000 + sec
                slot, _ = dashboard.state.begin_round({"0", "1", "2"}, now=now, wall=wall)
                for key in ("0", "1", "2"):
                    dashboard.state.observe(key, dict(session="synthetic", sequence=sec+1,
                        capture_elapsed_ms=sec*1000, time_basis="sensor-realtime", age_upper_ms=0,
                        freshness="fresh", health="ok", person_visible=False, scene_supported=True),
                        poll_round=slot, now=now, wall=wall)
            assert reports.check(dashboard.morning_snapshot, hi + 60_000) == "ready"
            assert b"1 to review" in reports.download(str(narrative))
            # Third night exercises the new saved format while retaining
            # earlier exports for backward compatibility. No live checks.
            measured = example - timedelta(days=1)
            begin, finish = window(measured)
            records = sample + [(sec + offset, room, kind) for offset in (1800, 3600)
                                for sec, room, kind in sample if room != "C"]
            for i, (sec, room, kind) in enumerate(records):
                dashboard.state._timeline.archive.import_event(dict(
                    at=iso(begin + sec * 1000), id=f"{i+300:024x}", type=kind, source_id=str("ABC".index(room)),
                    room="Room " + room, label="Test", direction=None))

            def measured_snapshot(a, b):
                report = dashboard.overnight(a, b)
                report["bathroom_review"] = dict(
                    rooms=[dict(label=label, total=16200, person=usable, scene=16200)
                           for label, usable in [("Study", 16200), ("Main passage", 16200), ("Front room", 15900)]],
                    gaps=[dict(index=3, start=a + m*60_000, end=a + (m+5)*60_000,
                               reason="No usable person checks.") for m in (10, 81)],
                    other="Front room",
                    outcomes=[dict(status="Excluded", note="Front room recorded a person."),
                              dict(status="Possible", note="No overlapping activity in Front room."),
                              dict(status="Unresolved", note="Front room checks were missing.")])
                return report

            assert reports.check(measured_snapshot, finish + 60_000) == "ready"
            assert b"Bathroom estimate" in reports.download(str(measured))
            assert reports.check(dashboard.overnight, last + 60_000) == "ready"
            assert b"2 possible trips" in reports.download(str(example))
            assert reports.check(dashboard.overnight, end + 60_000) == "ready"
            # Serve only from the reopened archive. Session counters and
            # checks must start fresh while saved warnings survive.
            dashboard.state.close()
            numbers = os.environ.get("AG_NUMBERS")
            if os.environ.get("AG_YEAR") or numbers:
                change_policy(root / "demo.sqlite3", root / "settings.json", enable=True)
            since = narrative - timedelta(days=35)
            dashboard = reopen(str(since) if numbers else None)
            reports = dashboard.reports
            reports.check(dashboard.overnight, int(time.time()*1000))
            if numbers:
                # Give the UI a known reference and a sustained change. The
                # interrupted night itself comes from the saved fixture above.
                for i in range(35):
                    value = dict(quality="ok", periods=5 if i < 28 else 8,
                                 spacing=70 if i < 28 else 45, gap=95 if i < 28 else 62)
                    key = str(since+timedelta(days=i))
                    dashboard.numbers_revision = dashboard.state.with_history(
                        nightly_numbers.append, key, value, dashboard.numbers_revision)
                dashboard.collect_numbers()
                assert dashboard.movement_history()["last"] == str(narrative)
            digest = hashlib.sha256(reports.download(str(yesterday))).hexdigest()
            for error in ("age_limit_exceeded", "capture_did_not_advance", "age_limit_exceeded"):
                cycle, _ = dashboard.state.begin_round({"0"})
                dashboard.state.observe("0", dict(health="stale_frame", freshness="stale",
                                                   error=error), poll_round=cycle)
            cycle, _ = dashboard.state.begin_round({"1"})
            dashboard.state.observe("1", dict(session="trial", sequence=1, capture_elapsed_ms=100,
                                    time_basis="fixture-production", age_upper_ms=90, freshness="fresh",
                                    health="unusable_frame", error="low_contrast", scene_supported=True),
                                    poll_round=cycle)
            exercise(dashboard, str(yesterday), str(example), digest, str(measured), str(narrative))
        finally:
            dashboard.state.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", action="store_true", help="Run only the two exact-pair review scenarios")
    args = parser.parse_args()
    if not args.pairs:
        check()
    if args.pairs or not os.environ.get("AG_NUMBERS"):
        check(pairs=True)
