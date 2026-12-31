"""Synthetic calendar, signal, failure isolation and immutable decision checks."""
from datetime import date, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
import unittest
from unittest.mock import patch

from hub import outing_reviews, outings, trip_history
from hub.corrections import CorrectionError
from hub.events import WindowTooLarge
from hub.history import iso
from hub.morning import DAY, matches_records, render, window
from hub.night_checks import camera_checks
from hub.passage import analyze, describe, BRIGHT, DIM, MINUTE, PERSON, Route
from hub.story import _clock, build
from hub.week import comparison, EVENING, MORNING, _decisions


class WeekTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2030, 1, 3)
        self.bounds = [window(self.day - i*DAY, timezone.utc) for i in range(7)]
        self.copies = {}
        self.reports = {}
        for start, end in self.bounds:
            self.reports[start] = dict(as_of_ms=self.bounds[0][1]+MORNING, events=[],
                                       history=dict(status="ok", persistent=True, retention_days=15))

    def add(self, index, minute, kind="motion_in_view"):
        a, _ = self.bounds[index]
        rows = self.reports[a]["events"]
        rows.append(dict(at=iso(a+minute*MINUTE), type=kind, id=str(len(rows)), room_id="b",
                         room_label="Public test room", source_id="private-id", device_label="hidden name"))

    def week(self):
        def read(a, b):
            if (a + EVENING, b - MORNING) in self.bounds:
                a += EVENING
            self.assertIn((a, b-MORNING), self.bounds)
            if a not in self.reports:
                raise WindowTooLarge
            return self.reports[a]
        result = comparison(self.day, read, self.copies.get, lambda *_: None, zone=timezone.utc)
        self.assertNotIn("private-id", json.dumps(result))
        self.assertNotIn("hidden name", json.dumps(result))
        return result["week"]

    def test_seven_calendar_days_no_fill_or_zero_for_missing(self):
        for i, count in [(0, 2), (1, 5), (3, 3), (6, 1)]:
            for j in range(count):
                self.add(i, 120 + j*15)
        week = self.week()
        self.assertEqual(week["end"], str(self.day))
        self.assertEqual([r["date"] for r in week["rows"]], [str(self.day-i*DAY) for i in range(7)])
        self.assertEqual([r["periods"] for r in week["rows"]], [2, 5, None, 3, None, None, 1])
        self.assertIn("median of 3", week["summary"])
        self.assertIn("4 of 7", week["summary"])
        self.assertTrue(all(r["possible"] is None for r in week["rows"]))
        self.assertEqual(week["rows"][2]["state"], "empty")
        self.assertEqual(week["rows"][2]["bins"], "")
        self.assertNotIn("routine", week["rows"][2])

    def test_interval_between_starts_is_different_from_a_gap_in_motion(self):
        # The first burst straddles midnight. The next two last ten minutes.
        for minute in (117, 124, 151, 161, 201, 211, 231, 301, 539, 540):
            self.add(0, minute)
        self.add(1, 110)
        self.add(1, 122)
        self.add(2, 120)
        self.add(2, 180, "person_detected")
        self.add(2, 200, "view_brighter")
        self.add(3, 120)
        self.add(3, 135)
        self.add(4, 220, "view_darker")
        rows = self.week()["rows"]
        self.assertEqual(rows[0]["periods"], 5)
        self.assertEqual(rows[0]["startSpacing"], dict(medianMinutes=60, minutes=[50, 30, 70, 238],
                         starts=["12:31 AM", "1:21 AM", "1:51 AM", "3:01 AM", "6:59 AM"]))
        self.assertEqual(rows[0]["gap"], "3 hr 58 min")
        self.assertEqual(rows[3]["startSpacing"], dict(medianMinutes=15, minutes=[15],
                         starts=["12:00 AM", "12:15 AM"]))
        self.assertEqual([rows[i]["periods"] for i in (1, 2, 4, 5)], [0, 1, None, None])
        for i in (1, 2, 4, 5):
            self.assertNotIn("startSpacing", rows[i])

    def test_interval_median_uses_elapsed_time_before_rounding(self):
        for minute in (120, 180, 240):
            self.add(0, minute)
        a, _ = self.bounds[0]
        self.reports[a]["events"][-1]["at"] = iso(a + 240 * MINUTE + 31_000)
        spacing = self.week()["rows"][0]["startSpacing"]
        self.assertEqual(spacing["medianMinutes"], 60)
        self.assertEqual(spacing["minutes"], [60, 61])

    def test_repeated_and_skipped_hours_do_not_distort_intervals(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific time zone unavailable")
        for day, size in [(date(2025, 11, 2), 32), (date(2025, 3, 9), 24)]:
            with self.subTest(day=day):
                start, end = window(day, zone)
                events = [dict(at=iso(start + m*MINUTE), type="motion_in_view", room_id="b",
                               source_id="s", room_label="Public", id=str(m)) for m in (210, 270)]
                def read(a, b):
                    if b != end + MORNING:
                        raise WindowTooLarge
                    return dict(events=events, history=dict(status="ok", persistent=True, retention_days=15),
                                as_of_ms=b)
                row = comparison(day, read, lambda _: None, lambda *_: None, zone=zone)["week"]["rows"][0]
                self.assertEqual(len(row["bins"]), size)
                self.assertEqual(row["startSpacing"]["minutes"], [60])
                self.assertEqual(row["startSpacing"]["medianMinutes"], 60)
                expected = (["1:30 AM -0700", "1:30 AM -0800"] if size == 32 else
                            ["1:30 AM -0800", "3:30 AM -0700"])
                self.assertEqual(row["startSpacing"]["starts"], expected)

    def test_evening_is_separate_and_overflow_falls_back_to_original_window(self):
        self.add(0, -85)
        self.add(0, 140)
        before = self.week()["rows"][0]
        self.assertEqual(before["periods"], 1)
        self.assertIsNone(before["gap"])
        def read(a, b):
            if a not in self.reports:
                raise WindowTooLarge
            return self.reports[a]
        after = comparison(self.day, read, self.copies.get, lambda *_: None, zone=timezone.utc)["week"]["rows"][0]
        self.assertEqual(after["bins"], before["bins"])
        self.assertEqual(after["state"], "records")
        self.assertIsNone(after["routine"]["bedtime"]["time"])

    def test_midnight_continuation_and_separate_first_motion(self):
        for minute in (118, 121, 136, 152, 539, 540, 645):
            self.add(0, minute, "doorway_motion")
        self.add(1, 540, "person_detected")
        self.add(1, 645)
        self.add(2, 11, "view_brighter")
        self.add(3, 540)
        a, b, c, d = self.week()["rows"][:4]
        self.assertEqual(a["periods"], 3)
        self.assertEqual(a["bins"], "MMM" + "."*24 + "M")
        self.assertEqual((a["gap"], a["gapRange"]), ("6 hr 27 min", "12:32 AM – 6:59 AM"))
        self.assertEqual(a["morning"], "7:00 AM")
        self.assertEqual((b["state"], b["morning"]), ("empty", None))
        self.assertEqual((c["state"], c["periods"]), ("records", None))
        self.assertEqual((d["state"], d["morning"]), ("empty", "7:00 AM"))

    def test_window_in_progress(self):
        a, b = self.bounds[0]
        self.reports[a]["as_of_ms"] = b+MINUTE
        self.add(0, 542)
        row = self.week()["rows"][0]
        self.assertIsNone(row["morning"])
        self.assertTrue(row["morningPending"])

    def test_arrival_uses_route_date_ids_and_aliases_even_without_an_older_file(self):
        # Keep the room names independent of the roles, and deliberately
        # reverse a couple of familiar labels. Matching by text would fail.
        rooms = dict(a="Lounge", b="Corridor", c="Bedroom")
        aliases = {"old-a": "a"}
        start = self.bounds[0][0]
        route = Route("old-a", "b", start, "c")
        def layout(a, b):
            return camera_checks(route, rooms, aliases, {}, a, b)
        def read(a, b):
            return self.reports[a+EVENING]
        def rows():
            return comparison(self.day, read, self.copies.get, layout, zone=timezone.utc)["week"]["rows"]
        def sequence(index, first):
            events = self.reports[self.bounds[index][0]]["events"]
            for offset, key in enumerate("cba"):
                for kind in ("motion_in_view", "person_detected"):
                    self.add(index, first+offset, kind)
                    events[-1].update(room_id=key, room_label=rooms[key])
        sequence(0, -50)  # before the layout was verified
        sequence(0, 17)
        sequence(1, 17)
        current, older = rows()[:2]
        self.assertFalse(current["saved"])
        self.assertEqual(current["routine"]["arrival"]["time"], "10:19 PM")
        self.assertIn("Corridor", current["routine"]["arrival"]["reason"])
        self.assertIsNone(older["routine"]["arrival"]["time"])
        aliases["old-a"] = "b"  # merged endpoints no longer establish a route
        self.assertIsNone(rows()[0]["routine"]["arrival"]["time"])

    def test_expiry_overflow_unhealthy_archive_and_changed_snapshot(self):
        for i in range(7):
            self.add(i, 125)
        del self.reports[self.bounds[1][0]]
        self.reports[self.bounds[2][0]]["history"]["status"] = "degraded"
        self.reports[self.bounds[3][0]]["history"]["retention_days"] = 3
        self.reports[self.bounds[4][0]]["history"]["unsaved_dropped"] = 1
        a, b = self.bounds[5]
        self.copies[str(self.day-5*DAY)] = render(self.reports[a], a, b, timezone.utc)
        self.add(5, 155)
        week = self.week()
        self.assertEqual([r["state"] for r in week["rows"]], ["records"]+["unavailable"]*5+["records"])
        self.assertNotIn("median", week["summary"])
        self.assertTrue(week["rows"][5]["saved"])

    def test_interrupted_windows_cannot_supply_movement_baseline(self):
        for i in range(4):
            self.add(i, 135)
            self.add(i, 201)
        a, b = self.bounds[1]
        checks = dict(rooms=[dict(label=k, person=99, total=120, scene=110) for k in "abc"],
                      other="c", outcomes=[], gaps=[
                          dict(index=i, start=a+134*MINUTE, end=a+150*MINUTE, reason="No checks measured.")
                          for i in (1, 3)])
        snapshot = dict(self.reports[a], bathroom_review=checks)
        key = str(self.day-DAY)
        self.copies[key] = render(snapshot, a, b, timezone.utc)
        result = self.week()
        row = result["rows"][1]
        self.assertEqual(row["interruptedBins"], [0, 1])
        self.assertNotIn("startSpacing", row)
        self.assertIn("a and c · 12:14 AM to 12:30 AM", row["interruptions"])
        self.assertEqual(row["bins"][1], "M")
        self.assertNotIn("median", result["summary"])
        self.assertIn("left out", result["summary"])
        self.add(4, 132)
        self.assertIn("median", self.week()["summary"])
        # An interruption on the selected date also suppresses comparison.
        x, y = self.bounds[0]
        self.copies[str(self.day)] = render(dict(self.reports[x], bathroom_review=dict(checks, gaps=[
            dict(index=1, start=x, end=x+MINUTE, reason="Incomplete sampling schedule.")])),
            x, y, timezone.utc)
        self.assertNotIn("median", self.week()["summary"])
        del self.copies[str(self.day)]
        # Person-only replies cannot support a movement comparison.
        for gap in checks["gaps"]:
            gap["reason"] = "Person checks available. No scene replies."
        self.copies[key] = render(snapshot, a, b, timezone.utc)
        self.assertIn("interruptions", self.week()["rows"][1])
        # A dark room can still give useful motion and lighting checks.
        for gap in checks["gaps"]:
            gap["reason"] = "Scene replies only. Person detection unavailable."
        self.copies[key] = render(snapshot, a, b, timezone.utc)
        result = self.week()
        self.assertNotIn("interruptions", result["rows"][1])
        self.assertEqual(result["rows"][1]["startSpacing"]["minutes"], [66])
        self.assertIn("median", result["summary"])

    def test_matching_hour_totals_cannot_attach_photos_to_changed_room_tables(self):
        a, b = self.bounds[0]
        self.add(0, 130, "person_detected")
        self.add(0, 131)
        self.add(0, 137)
        rooms = dict(a="Study", b="Public test room", c="Loft")
        checks = dict(rooms=[dict(label=k, person=100, total=100, scene=100) for k in rooms.values()],
                      other="Loft", gaps=[], outcomes=[])
        snapshot = dict(self.reports[a], bathroom_review=checks)
        snapshot["story"] = build(snapshot, a, b, tuple(rooms), checks, {}, zone=timezone.utc)
        self.copies[str(self.day)] = render(snapshot, a, b, timezone.utc)
        def layout(start, end):
            return camera_checks(Route("a", "b", 0, "c"), rooms, {}, {}, start, end)
        def result():
            return comparison(self.day, lambda start, _: self.reports[start+EVENING], self.copies.get,
                              layout, zone=timezone.utc, available=lambda ids: ids)
        self.assertIn("stills", result())
        for e in self.reports[a]["events"]:
            e["room_label"] = "Different room"
        changed = result()
        self.assertNotIn("stills", changed)
        self.assertNotIn("passageActivity", changed)
        self.assertNotIn("passage", changed["week"]["rows"][0])
        self.assertNotIn("outings", changed["week"]["rows"][0])

    def test_outings_are_separate_from_movement_and_saved_route(self):
        a, b = self.bounds[0]
        midnight = a + 120*MINUTE
        rooms = dict(a="Study", b="Hall", c="Loft")
        checks = dict(rooms=[dict(label=name, total=300, person=300, scene=300)
                             for name in rooms.values()], other="Loft", gaps=[], outcomes=[])
        snapshot = dict(self.reports[a], bathroom_review=checks)
        rows = snapshot["events"]

        def add(seconds, room="b", kind="motion_in_view"):
            event = dict(at=iso(midnight+seconds*1000), id=f"{len(rows):024x}", type=kind,
                         room_id=room, room_label=rooms[room], source_id="source-"+room)
            rows.append(event)
            return event["id"]

        # Two outings within one period. The first has conflicting evidence
        # and a sighting in the motion pause. The second has a prolonged end.
        for t in (60, 420, 1200, 1600):
            add(t)
            add(t+1, kind="person_detected")
        pause = add(235, kind="person_detected")
        home = add(266, "a", "person_detected")
        elsewhere = add(280, "c", "person_detected")
        for t in (1661, 1722):
            add(t, kind="person_detected")
        # A weaker two-burst pattern stays outside the possible outings.
        add(2500)
        add(2501, kind="person_detected")
        add(2505, kind="person_detected")
        add(2710)
        add(2720)
        rows.sort(key=lambda e: e["at"])
        snapshot["story"] = build(snapshot, a, b, tuple(rooms), checks, {}, zone=timezone.utc)
        saved = render(snapshot, a, b, timezone.utc)
        self.copies[str(self.day)] = saved

        def read(allowed=None, plans=None):
            return comparison(self.day, lambda start, _: self.reports[start+EVENING], self.copies.get,
                              lambda *_: (tuple(rooms), checks), zone=timezone.utc, available=allowed,
                              plans=plans)

        plans, revoked, repeat = [], [], []
        current = read(lambda ids: ids, plans)
        self.assertEqual(current, read(lambda ids: ids, repeat))
        self.assertEqual(plans, repeat)
        self.assertTrue(plans)
        self.assertNotIn(home, {p["id"] for plan in plans for p in plan.photos})
        self.assertNotIn(elsewhere, {p["id"] for plan in plans for p in plan.photos})
        self.assertEqual(read(), read(lambda ids: set(), revoked))
        self.assertEqual(revoked, [])
        changed = []
        read(lambda ids: ids - {plans[0].photos[0]["id"]}, changed)
        self.assertNotIn(plans[0].token, {p.token for p in changed})
        row = current["week"]["rows"][0]
        self.assertEqual(row["periods"], 2)
        self.assertIsNone(row["possible"])
        self.assertEqual(row["outings"], dict(starts=["12:01 AM", "12:20 AM"], partial=1,
                                              shared=True, continued=False))
        noisy, long, partial = current["passageActivity"]["patterns"]
        self.assertEqual(noisy["inPassage"], "12:03 AM")
        self.assertEqual((noisy["atOrigin"], noisy["elsewhere"]), ("12:04 AM", "12:04 AM"))
        self.assertFalse(noisy["prolonged"])
        self.assertTrue(long["prolonged"])
        self.assertEqual(partial["sightings"], ["12:41 AM", None])
        self.assertNotIn(home, json.dumps(current["week"]))
        photo_ids = [p["id"] for p in current["stills"][noisy["key"]]]
        self.assertTrue({pause, home, elsewhere}.issubset(photo_ids))
        self.assertEqual(len(photo_ids), len(set(photo_ids)))
        self.assertEqual(read(), read(lambda ids: set()))
        self.assertNotIn("stills", read())
        self.assertEqual(read()["outingTargets"], current["outingTargets"])
        # Independently regenerate the old keys against the original review.
        clock = _clock(a, b, timezone.utc)
        groups = outings.periods(rows, "b", midnight, b, checks)
        decisions = [(t["start"], t["end"], t["status"]) for t in snapshot["story"]["trips"]]
        original, _ = outings.review(rows, groups, tuple(rooms), checks, clock,
                                     trips=[(a, b) for a, b, _ in decisions])
        self.assertEqual(original["items"], current["passageActivity"]["items"])
        old_targets = outing_reviews.targets(rows, tuple(rooms), original, decisions)
        self.assertEqual(old_targets, [item for item in current["outingTargets"]
                                       if not item["refs"][0].startswith("motion")])
        self.assertTrue(all(p["reviewRef"] for p in (noisy, long, partial)))
        self.assertEqual(render(snapshot, a, b, timezone.utc), saved)
        self.copies.clear()
        missing = read()
        self.assertNotIn("outings", missing["week"]["rows"][0])
        self.assertNotIn("passageActivity", missing)

    def test_history_catalogs_seven_nights_with_unchanged_selected_identities_and_no_old_photo_lookup(self):
        rooms = ("a", "b", "c")
        checks = dict(rooms=[dict(label=k, person=100, total=100, scene=100) for k in rooms],
                      other="c", gaps=[], outcomes=[])
        for i, (a, b) in enumerate(self.bounds):
            if i == 4:
                continue
            for t in (126, 131):
                for signal in ("motion_in_view", "person_detected"):
                    self.add(i, t, signal)
                    row = self.reports[a]["events"][-1]
                    row.update(id=f"{i*100 + int(row['id']):024x}", room_label="b")
            snapshot = dict(self.reports[a], bathroom_review=checks)
            snapshot["story"] = build(snapshot, a, b, rooms, checks, {}, zone=timezone.utc)
            self.copies[str(self.day - DAY*i)] = render(snapshot, a, b, timezone.utc)
        calls = set()

        def available(keys):
            calls.update(keys)
            return keys

        def read(day, catalogs, selected=False):
            return comparison(day, lambda start, _: self.reports[start + EVENING], self.copies.get,
                              lambda *_: (rooms, checks), zone=timezone.utc, catalogs=catalogs,
                              selected_only=selected, available=available)

        catalogs = {}
        current = read(self.day, catalogs)
        self.assertEqual(len(catalogs), 6)
        self.assertEqual(current["outingTargets"], catalogs[str(self.day)]["outingTargets"])
        self.assertTrue(calls and all(int(key, 16) < 100 for key in calls))
        old = read(self.day - 6*DAY, {}, selected=True)
        self.assertEqual(catalogs[str(self.day - 6*DAY)]["outingTargets"], old["outingTargets"])
        self.assertNotEqual(current["outingTargets"][0]["id"], old["outingTargets"][0]["id"])
        self.assertEqual(len(catalogs[str(self.day)]["entries"]), 1)

    def test_legacy_pair_decisions_align_with_counts_ids_and_motion_evidence(self):
        start, end = self.bounds[0]
        midnight = start + 120 * MINUTE
        rooms = {"a": "Study", "b": "Hall", "c": "Loft"}
        route = Route("a", "b", start, "c")

        def ev(second, kind=PERSON, room="b"):
            return dict(at=iso(midnight + round(second * 1000)), type=kind, source_id="node-" + room,
                        room_id=room, room_label=rooms[room], direction=None, id=f"legacy-{second}")

        rows = sorted([ev(70 * 60 - 30, BRIGHT), ev(70 * 60, "motion_in_view"), ev(70 * 60 + 5),
                       ev(71 * 60 + 5), ev(74 * 60, "motion_in_view"), ev(74 * 60 + 1),
                       ev(74 * 60 + 30, DIM)], key=lambda e: e["at"])
        report = dict(events=rows, history=dict(status="ok", persistent=True, retention_days=15), as_of_ms=end)
        route_review = analyze(report, midnight, end, route, rooms, {})
        self.assertEqual(route_review["count"], 1)
        checks = dict(rooms=[dict(label=name, total=100, person=100, scene=100) for name in rooms.values()],
                      other="Loft", gaps=[], outcomes=[dict(status="Possible", note="synthetic")])
        snapshot = dict(report, bathroom_review=checks,
                        passage_review=describe(route_review, midnight, end, timezone.utc))
        copy = render(snapshot, start, end, timezone.utc)
        self.assertNotIn(b"Night in review", copy.encode())
        self.copies[str(self.day)] = copy
        self.reports[start] = report

        def read(a, b):
            if a + EVENING == start:
                return report
            return dict(events=[], history=dict(status="ok", persistent=True, retention_days=15), as_of_ms=b)

        catalogs = {}
        result = comparison(self.day, read, self.copies.get,
                            lambda *_: (tuple(rooms), checks), zone=timezone.utc,
                            available=lambda ids: set(), catalogs=catalogs)
        row = result["week"]["rows"][0]
        self.assertEqual((row["possible"], row["review"], row["coverage"]), (1, None, "sampled"))
        parsed, legacy = _decisions({}, copy)
        self.assertTrue(legacy)
        self.assertEqual(parsed, [("1:11:05 AM", "1:14:01 AM", "Possible")])
        detail = result["passageActivity"]
        self.assertNotIn("_exact", detail)
        self.assertEqual(detail["items"][0]["edges"], ["1:11 AM", "1:14 AM"])
        self.assertEqual(detail["patterns"][0]["sightings"], ["1:10 AM", "1:14 AM"])
        proof = outing_reviews.fingerprint(["pairs-v1", tuple(rooms), [
            [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in rows]])
        pair_data = {k: v for k, v in detail["items"][0].items() if k != "key"}
        pair_id = outing_reviews.fingerprint([proof, "pair", pair_data])
        self.assertEqual(len(result["outingTargets"]), 2)
        target = next(item for item in result["outingTargets"] if item["original"] == "Possible")
        motion, = (item for item in result["outingTargets"] if item["original"] == "Pair")
        self.assertEqual((target["id"], target["refs"]), (pair_id, ["trip0", "passage0"]))
        self.assertEqual(motion["refs"], ["motion0"])
        entries = {item["id"]: item for item in catalogs[str(self.day)]["entries"]}
        self.assertEqual((entries[target["id"]]["start"], entries[target["id"]]["end"],
                          entries[target["id"]]["index"]), ("1:11 AM", "1:14 AM", None))
        self.assertEqual((entries[motion["id"]]["start"], entries[motion["id"]]["end"],
                          entries[motion["id"]]["index"]), ("1:10 AM", "1:14 AM", 0))
        self.assertEqual(list(catalogs[str(self.day)]["slots"]), [0])
        self.assertNotIn("legacy-", json.dumps(result))
        ctx = dict(catalogs[str(self.day)],
                   outingReviews=dict(items=[
                       dict(id=item["id"], original=item["original"], refs=item["refs"], version="v" * 64,
                            assessment="bathroom" if item["id"] == pair_id else None)
                       for item in result["outingTargets"]], unmatched=0))
        summary = trip_history.summary(ctx, catalogs[str(self.day)], None, selected=True)
        self.assertEqual((summary["likely"], summary["unreviewed"], summary["alsoOriginal"]), (1, 1, 1))

        ambiguous = {}
        malformed = ("\nCamera checks | Hub local time\nRoom 1 | 10 of 10 person checks usable | 10 scene replies | Study\n"
                     "Bathroom estimate | Experimental\nOther route | Loft\nPossible | 1\nExcluded | 0\nUnresolved | 0\n"
                     "Pair 1 | Possible | synthetic\n\nPassage review | Experimental | Hub local time\n"
                     "Hall recorded 1 person detection, at 1:10:05 AM.\n")
        decisions, legacy = _decisions(ambiguous, malformed)
        self.assertEqual((decisions, legacy), ([], True))
        self.assertEqual((ambiguous["possible"], ambiguous["review"]), (1, None))

    def legacy_window(self, day, zone, minute=70, earlier=False):
        """Use the original writer. Two motion anchors on each side keep the tables unchanged."""
        start, end = window(day, zone)
        base = start + (120 + minute) * MINUTE
        rooms = dict(a="Study", b="Hall", c="Loft")
        signals = [(-30, BRIGHT), (0, "motion_in_view"), (5, PERSON), (25, "motion_in_view"),
                   (240, "motion_in_view"), (241, PERSON), (250, "motion_in_view"), (270, DIM)]
        if earlier:
            signals.insert(0, (-300, PERSON))
        events = [dict(id=f"{i:024x}", type=kind, at=iso(base + seconds*1000), source_id="node",
                       room_id="b", room_label="Hall") for i, (seconds, kind) in enumerate(signals)]
        report = dict(events=events, as_of_ms=end + MORNING,
                      history=dict(status="ok", persistent=True, retention_days=15))
        route = analyze(report, start, end, Route("a", "b", start, "c"), rooms, {})
        self.assertEqual(route["count"], 1)
        checks = dict(rooms=[dict(label=name, total=100, person=100, scene=100) for name in rooms.values()],
                      other="Loft", gaps=[], outcomes=[dict(status="Possible", note="synthetic")])
        snapshot = dict(report, bathroom_review=checks, passage_review=describe(route, start, end, zone))
        saved = render(snapshot, start, end, zone)

        def compare(copy=saved, photos=True, *, plans=None, lookup=False):
            self.assertTrue(matches_records(copy, render(report, start, end, zone)))
            catalogs = {}
            def available(ids):
                if photos == "motion":
                    return ids & {event["id"] for event in events if event["type"] == "motion_in_view"}
                return ids if photos else set()

            result = comparison(day, lambda *_: report, lambda _: copy, lambda *_: (tuple(rooms), checks),
                                zone=zone, selected_only=True, available=available, plans=plans,
                                catalogs=None if lookup else catalogs)
            self.assertEqual(result["week"]["rows"][0]["possible"], 1)
            return result, catalogs.get(str(day))

        return saved, events, base, compare

    def test_legacy_shift_within_minute_cannot_move_review_photos_or_direction(self):
        saved, events, base, compare = self.legacy_window(self.day, timezone.utc)
        self.assertIn("Hall at 1:10:05 AM and 1:14:01 AM", saved)
        result, original = compare()
        target, = result["outingTargets"]
        self.assertEqual(target["refs"], ["trip0", "passage0"])
        self.assertEqual(original["entries"][0]["index"], 0)
        self.assertEqual([p["id"] for p in result["stills"]["trip0"]], [events[i]["id"] for i in (2, 5)])
        review = dict(entries={target["id"]: dict(revision=1, original="Pair", assessment="bathroom")},
                      archive="synthetic", date=str(self.day), report=original["digest"])
        directions = dict(side="left", entries={original["slots"][0]: "both"})

        for index, seconds in ((2, 15), (5, 245)):
            with self.subTest(index=index), patch.dict(events[index], at=iso(base + seconds*1000)):
                changed, catalog = compare()
                self.assertNotIn("trip0", changed.get("stills", {}))
                items = {item["original"]: item for item in changed["outingTargets"]}
                self.assertEqual(items["Possible"]["refs"], ["trip0"])
                self.assertEqual(items["Pair"]["refs"], ["passage0"])
                slots = {entry["id"]: entry["index"] for entry in catalog["entries"]}
                self.assertIsNone(slots[items["Possible"]["id"]])
                self.assertEqual(slots[items["Pair"]["id"]], 0)
                reviews, _ = outing_reviews.annotate(review, catalog["outingTargets"])
                self.assertEqual(reviews["unmatched"], 1)
                summary = trip_history.summary(dict(catalog, outingReviews=reviews), catalog, directions, selected=True)
                self.assertTrue(summary["stale"])
                self.assertEqual(summary["likely"], 0)

        expired, restored = compare(photos=False)
        self.assertNotIn("stills", expired)
        self.assertEqual(restored, original)
        reviews, _ = outing_reviews.annotate(review, restored["outingTargets"])
        summary = trip_history.summary(dict(restored, outingReviews=reviews), restored, directions, selected=True)
        self.assertEqual((summary["alsoOriginal"], summary["alsoToward"]), (1, 1))

    def test_legacy_unpaired_group_keeps_standalone_motion_identity_and_slot(self):
        # On d2d9944 this synthetic case had no group target. The correction
        # and direction therefore belonged to the standalone motion pair.
        _, _, _, compare = self.legacy_window(self.day, timezone.utc, earlier=True)
        result, catalog = compare()
        self.assertFalse(result["passageActivity"]["items"][0]["paired"])
        target, = catalog["outingTargets"]
        self.assertEqual(target["original"], "Possible")
        self.assertIn("trip0", target["refs"])
        old_id = "36e7b62631484433a0e19fffb87b1f46bd5f0e4d351cd68661f79a1fff6678de"
        old_slot = "fc91e62d85b62fb160056265e00fc4b7d3908d3655f0b7db8f4c293ff866997b"
        self.assertEqual(target["id"], old_id)
        self.assertEqual(catalog["slots"], {0: old_slot})
        review = dict(entries={old_id: dict(revision=1, original="Pair", assessment="bathroom")},
                      archive="synthetic", date=str(self.day), report=catalog["digest"])
        reviews, _ = outing_reviews.annotate(review, catalog["outingTargets"])
        directions = dict(side="left", entries={old_slot: "toward"})
        summary = trip_history.summary(dict(catalog, outingReviews=reviews), catalog, directions, selected=True)
        self.assertFalse(summary["stale"])
        self.assertEqual((summary["alsoOriginal"], summary["alsoToward"]), (1, 1))

    def test_pending_direction_save_cannot_cross_a_changed_pair_with_identical_photos(self):
        _, events, base, compare = self.legacy_window(self.day, timezone.utc)
        now = self.bounds[0][1] + MORNING
        original, lookup, changed = [], [], []
        _, before = compare(photos="motion", plans=original)
        # The direction endpoint requests plans without retaining a week catalog.
        compare(photos="motion", plans=lookup, lookup=True)
        self.assertEqual(lookup, original)
        plan, = original
        proof = trip_history.receipt(str(self.day), dict(token=plan.token, index=plan.index,
                                     outcome="both", side="left"), now)
        doc = dict(date=str(self.day), revision=0, side=None, entries={})
        change = dict(date=str(self.day), side="left", receipts=[proof], version=outing_reviews.fingerprint(doc))
        events[2]["at"] = iso(base + 15_000)
        _, after = compare(photos="motion", plans=changed)
        self.assertNotEqual(before["slots"], after["slots"])
        self.assertEqual(plan.photos, changed[0].photos)
        with self.assertRaises(CorrectionError) as stale:
            trip_history.update(doc, after["slots"], change, changed, now)
        self.assertEqual(stale.exception.status, 409)
        self.assertEqual(doc["entries"], {})
        trip_history.update(doc, before["slots"], change, original, now)
        self.assertEqual(doc["entries"], {before["slots"][0]: "both"})

    def test_legacy_repeated_hour_must_match_both_offsets(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific time zone unavailable")
        saved, _, _, compare = self.legacy_window(date(2025, 11, 2), zone, minute=118)
        self.assertIn("Hall at 1:58:05 AM -0700 and 1:02:01 AM -0800", saved)
        result, catalog = compare()
        self.assertEqual(result["outingTargets"][0]["refs"], ["trip0", "passage0"])
        self.assertEqual(catalog["entries"][0]["index"], 0)
        for stamp, other in (("1:58:05 AM -0700", "1:58:05 AM -0800"),
                             ("1:02:01 AM -0800", "1:02:01 AM -0700")):
            with self.subTest(stamp=stamp):
                changed, _ = compare(saved.replace(stamp, other))
                self.assertNotIn("trip0", changed.get("stills", {}))
                self.assertFalse(any(len(item["refs"]) > 1 for item in changed["outingTargets"]))

    def test_duplicate_legacy_entry_number_cannot_overwrite_another_pair(self):
        saved, _, _, compare = self.legacy_window(self.day, timezone.utc)
        line = next(row for row in saved.splitlines() if row.startswith("1. Hall at "))
        duplicate = saved.replace(line, line.replace("1:10:05", "1:10:15") + "\n" + line)
        result, _ = compare(duplicate)
        self.assertNotIn("trip0", result.get("stills", {}))
        self.assertFalse(any(len(item["refs"]) > 1 for item in result["outingTargets"]))

    def test_only_verified_saved_decisions_enter_estimate(self):
        for i in range(3):
            self.add(i, 120)
            if i == 2:
                continue
            a, b = self.bounds[i]
            checks = dict(rooms=[dict(label=k, person=100, total=100, scene=100) for k in "abc"],
                          other="c", gaps=[], outcomes=[dict(status="Possible", note="saved")])
            snapshot = dict(self.reports[a], bathroom_review=checks)
            if not i:
                story = build(snapshot, a, b, ("a","b","c"), checks, {}, zone=timezone.utc)
                story["trips"] = [dict(start="1:00 AM", end="1:20 AM", status=s, note="room | Possible |")
                                  for s in ("Review", "Possible", "Excluded", "Unresolved")]
                snapshot["story"] = story
            self.copies[str(self.day-DAY*i)] = render(snapshot, a, b, timezone.utc)
        rows = self.week()["rows"]
        self.assertEqual([(r["possible"],r["review"]) for r in rows[:3]], [(1, 1), (1, None), (None, None)])
        self.assertEqual([r["coverage"] for r in rows[:3]], ["sampled", "sampled", "unknown"])
