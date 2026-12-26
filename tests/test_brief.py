"""Only invented observations. No network, private installation or real calendar data."""
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from experiments.brief_preview import LAYOUT, MORNING, OTHER, ROOMS, example, preview
from hub.brief import Checks, Reading, build, counter_windows
from hub.brief_page import html, save_copy, text
from hub.history import iso, millis
from hub.morning import window
from hub.passage import BRIGHT, DIM, PERSON


A, B = window(MORNING, timezone.utc)


def brief(night, **kwargs):
    return build(night, LAYOUT, ROOMS, {}, other=OTHER, zone=timezone.utc, **kwargs)


class BriefTests(unittest.TestCase):
    def test_private_copies_retry_without_overwrite_or_writing_into_managed_history(self):
        review = preview()
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for plain, expected in [(False, html(review)), (True, text(review))]:
                path = save_copy(review, root, plain=plain)
                self.assertEqual(path.read_bytes(), expected.encode("utf-8"))
                self.assertEqual(save_copy(review, root, plain=plain), path)
                path.write_bytes(b"keep this unrelated file")
                with self.assertRaises(ValueError):
                    save_copy(review, root, plain=plain)
                self.assertEqual(path.read_bytes(), b"keep this unrelated file")
            (root / "demo.reports").mkdir()
            with self.assertRaises(ValueError):
                save_copy(review, root / "demo.reports")
            (root / ".git").mkdir()
            with self.assertRaises(ValueError):
                save_copy(review, root)
            self.assertFalse((root / ".writing").exists())

    def test_counter_restart_and_settings_changes_require_new_baselines(self):
        first = Reading(A, "start1", "version", 100, 40, 90)
        second = Reading(A + 3_600_000, "start2", "version", 110, 45, 96)
        third = Reading(A + 7_200_000, "start2", "version", 180, 75, 145)
        last = Reading(B, "start2", "moved", 220, 100, 177)
        checks = counter_windows("c", [first, second, third, last])
        self.assertEqual(checks[1], Checks("c", second.at, third.at, 70, 30, 49))
        self.assertTrue(checks[0].interrupted and checks[2].interrupted)
        r = brief(replace(example(), checks=checks))
        self.assertEqual(r.moments[0].outcome, "unknown")
        self.assertEqual(r.measurements[0][2:], ("—", "—", "—"))
        self.assertIn("unknown and excluded", text(r))
        self.assertNotIn("start1", text(r))

    def test_backwards_or_impossible_deltas_never_get_credited(self):
        start = Reading(A, "session", "settings", 100, 50, 40)
        for final in [replace(start, at=B, total=95), replace(start, at=B, person=49),
                      replace(start, at=B, total=101, person=60)]:
            self.assertTrue(counter_windows("c", [start, final])[0].interrupted)
        for final in [start, replace(start, at=A - 1), replace(start, at=B, run=""),
                      replace(start, at=B, person=101)]:
            with self.assertRaises(ValueError):
                counter_windows("c", [start, final])
        self.assertEqual(counter_windows("c", [start]), ())

    def test_summary_separates_sightings_matches_and_limits(self):
        night = example()
        saved = deepcopy(night)
        r = brief(night)
        self.assertEqual(night, saved)
        self.assertEqual(r.counts, (4, 2, 1))
        self.assertEqual(r.headline, "1 possible patio trip")
        self.assertEqual([m.outcome for m in r.moments], ["match", "overlap"])
        self.assertEqual(r.moments[0].gap, "5 min 30 sec")
        self.assertIn("Hall brightened", r.moments[0].observation)
        self.assertIn("motion", r.moments[0].observation)
        self.assertIn("dimmed", r.moments[0].observation)
        for content in (html(r), text(r)):
            self.assertLess(content.index("over 99%"), content.index(r.headline))
            self.assertIn("Actual time away is unknown", content)
            self.assertIn("do not confirm", content)
            self.assertNotIn("demo-", content)
            self.assertNotIn("000000000000000000000000", content)

    def test_gate_layout_merge_date_settings_and_individual_rows(self):
        night = example()
        merged = {"c": "b"}
        with self.assertRaises(ValueError):
            build(night, LAYOUT, ROOMS, merged, other=OTHER, zone=timezone.utc)
        for alternative in (None, replace(OTHER, since_ms=A + 1)):
            row = build(night, LAYOUT, ROOMS, {}, other=alternative, zone=timezone.utc)
            self.assertNotIn("patio", text(row))
            self.assertEqual(row.counts, (4, 2, None))
        previous = example(MORNING - timedelta(days=1))
        previous.report["settings_version"] = "different"
        with self.assertRaises(ValueError):
            brief(night, previous=[previous])
        with self.assertRaises(ValueError):
            brief(night, previous=[example(MORNING - timedelta(days=2))])
        for replacement in ({"as_of_ms": B - 1}, {"history": {"persistent": False}},
                            {"events": night.report["events"] * 2}):
            bad = replace(night, report={**night.report, **replacement})
            self.assertIsNone(brief(bad).counts)
            self.assertFalse(brief(bad).moments)

    def test_counts_on_dark_scene_only_and_empty_nights(self):
        empty = example(pairs=0, readings=False)
        self.assertIsNone(brief(empty).counts)
        self.assertIn("No records", text(brief(empty)))
        night = example()
        night.report["events"] = [r for r in night.report["events"] if r["type"] != PERSON]
        result = brief(night)
        self.assertIsNone(result.counts)
        self.assertEqual(result.rooms, (("Hall", 0, 2, 2, 2),))
        self.assertNotIn("0 possible", text(result))
        self.assertNotIn("patio", text(result))
        self.assertIn("Hall · Brightened at 10:39 PM.", result.scenes)
        self.assertIn("Motion at 10:45 PM. Dimmed at 10:46 PM.", html(result))

    def test_unpaired_changes_appear_in_order_without_joining_different_rooms(self):
        night = example(pairs=0, readings=False)
        for i, (minute, room, kind) in enumerate([(8, "a", DIM), (7, "b", BRIGHT), (2, "a", BRIGHT),
                                                  (9, "a", "doorway_motion"), (12, "b", BRIGHT)]):
            night.report["events"].append(dict(id=str(i), room_id=room, source_id=room,
                                                at=iso(A + minute * 60_000), type=kind))
        row = brief(night)
        self.assertEqual(row.scenes, ("Study · Brightened at 10:02 PM.",
                                      "Hall · Brightened · 2 records, first at 10:07 PM, last at 10:12 PM.",
                                      "Study · Dimmed at 10:08 PM. Motion at 10:09 PM."))
        self.assertFalse(row.moments)
        self.assertEqual(row.headline, "Trip estimate unavailable")

    def test_pair_reports_broader_checks_without_crediting_the_exact_time(self):
        # Sighting endpoints span the boundary between the first two readings.
        boundary = A + 43 * 60_000
        checks = (Checks("c", A, boundary, 800, 1, 791),
                  Checks("c", boundary, A + 60 * 60_000, 250, 2, 180),
                  Checks("c", A + 60 * 60_000, B, 3000, 2790, 3000))
        result = brief(replace(example(), checks=checks))
        note = result.moments[0].checks
        self.assertIn("3 of 1,050 checks", note)
        self.assertIn("10:00:00 PM – 11:00:00 PM", note)
        self.assertIn("cannot pinpoint", note)
        self.assertEqual(result.moments[0].outcome, "unknown")
        self.assertIn(note, html(result))
        self.assertIn(note, text(result))

    def test_same_totals_without_a_full_check_block_do_not_support_a_destination(self):
        fine = example(pairs=1)
        series = [s for s in fine.checks if s.room == "c"]
        coarse = Checks("c", A, B, sum(s.total for s in series), sum(s.person for s in series),
                        sum(s.scene for s in series))
        other = tuple(s for s in fine.checks if s.room != "c")
        visible = brief(fine)
        grouped = brief(replace(fine, checks=(*other, coarse)))
        self.assertEqual(visible.quality, grouped.quality)
        self.assertEqual(visible.counts, (2, 1, 1))
        self.assertEqual(grouped.counts, (2, 1, None))
        self.assertEqual(visible.moments[0].times, grouped.moments[0].times)
        for content in (text(grouped), html(grouped)):
            self.assertIn("grouped too broadly", content)
            self.assertNotIn("possible patio trip", content.lower())

    def test_only_intervals_wholly_inside_a_pair_contribute_to_its_lower_bound(self):
        def block(start, end, usable):
            return Checks("c", A + start*60_000, A + end*60_000, 300, usable, 300)
        checks = (block(0, 41, 200), block(41, 43, 12), block(43, 45, 6), block(45, 60, 202))
        review = brief(replace(example(pairs=1), checks=checks))
        note = review.moments[0].checks
        self.assertIn("420 of 1,200", note)
        self.assertIn("wholly between the sightings account for 18 usable results", note)
        self.assertIn("closest sightings were 5 min 30 sec apart", review.explanation)
        summary = brief(example()).explanation
        self.assertIn("across all 2 pairs total 11 min", summary)
        self.assertIn("Actual time away is unknown", summary)

    def test_alternative_person_at_nearest_endpoints_vs_outside(self):
        # First Hall group is 22:40:00–22:40:30. Other room detections
        # before departure or after a return can be expected.
        left, right = A + 40 * 60_000 + 30_000, A + 46 * 60_000
        for t, kind, outcome in [(left - 1, PERSON, "match"), (left, PERSON, "overlap"),
                                 (right, PERSON, "overlap"), (right + 1, PERSON, "match"),
                                 (right, BRIGHT, "match"), (left, DIM, "match")]:
            with self.subTest(t=t, kind=kind):
                night = example(pairs=1)
                night.report["events"].append(dict(id="extra", room_id="c", at=iso(t),
                                                   type=kind, source_id="third"))
                self.assertEqual(brief(night).moments[0].outcome, outcome)

    def test_empty_person_results_in_other_room_never_establish_a_visit(self):
        night = example(pairs=1, readings=False)
        for checks in [(), (Checks("c", A, B, 100, 0, 100),),
                       (Checks("c", A, B, 0, 0, 0),),
                       (Checks("c", A, A + 3_600_000, 60, 0, 55),
                        Checks("c", A + 3_600_000, B, 480, 400, 470))]:
            row = brief(replace(night, checks=checks))
            self.assertEqual(row.moments[0].outcome, "unknown")
            self.assertIsNone(row.counts[2])
            self.assertNotIn("possible patio trip", row.headline)

    def test_a_person_detection_elsewhere_that_night_cannot_validate_a_pair(self):
        night = example(pairs=1, readings=False)
        night.report["events"].append(dict(id="earlier", room_id="c", at=iso(A + 60_000),
                                           type=PERSON, source_id="third"))
        review = brief(night)
        self.assertEqual(review.counts, (2, 1, None))
        self.assertEqual(review.moments[0].outcome, "unknown")
        self.assertIn("Route estimate unavailable", review.headline)
        for content in (html(review), text(review)):
            self.assertIn("Library recorded no person", content)
            self.assertIn("no check totals for that interval", content)
            self.assertNotIn("possible patio trip", content)

    def test_events_without_totals_keep_direct_overlap_and_withhold_other_estimates(self):
        night = example(readings=False)
        result = brief(night)
        self.assertEqual(result.counts, (4, 2, None))
        self.assertEqual([m.outcome for m in result.moments], ["unknown", "overlap"])
        self.assertIn("1 of the 2 intervals", result.explanation)
        self.assertIn("Pairs without enough checks to compare · 1", result.explanation)
        incomplete = replace(night, checks=(Checks("b", A, B, 500, 400, 480),))
        self.assertEqual(brief(incomplete).moments[0].outcome, "unknown")
        self.assertIn("Library · No check totals", html(brief(incomplete)))
        after = replace(night, checks=(Checks("c", A + 3_600_000, B, 500, 400, 480),))
        self.assertEqual(brief(after).moments[0].outcome, "unknown")
        self.assertEqual(brief(after).moments[1].outcome, "overlap")

    def test_join_adjacent_blocks_without_hiding_recovery_or_missing_scene_results(self):
        unit = 30 * 60_000
        slots = [(0, 180), (0, 150), (201, 201), (0, 0), (10, 0)]
        checks = tuple(Checks("c", A + i*unit, A + (i+1)*unit, 201, p, s)
                       for i, (p, s) in enumerate(slots))
        row = brief(replace(example(), checks=checks))
        self.assertEqual(len([w for w in row.warnings if "Motion or light readings" in w]), 1)
        self.assertTrue(any("Library · 10:00:00 PM – 11:00:00 PM" in w for w in row.warnings))
        self.assertTrue(any("No usable person checks or scene replies" in w for w in row.warnings))
        for content in (html(row), text(row)):
            self.assertLess(content.index("Motion or light readings"), content.index(row.headline))
            self.assertIn("Person checks returned but no scene replies", content)
        self.assertEqual(row.moments[0].outcome, "unknown")

    def test_unknown_blocks_and_breaks_are_never_joined_as_one_outage(self):
        unit = 30 * 60_000
        checks = (Checks("c", A, A+unit, 20, 0, 10),
                  Checks("c", A+unit, A+2*unit, 0, 0, 0, interrupted=True),
                  Checks("c", A+3*unit, A+4*unit, 20, 0, 10))
        row = brief(replace(example(), checks=checks))
        self.assertEqual(len([w for w in row.warnings if "Motion or light readings" in w]), 2)
        self.assertTrue(any("Library · 11:00:00 PM – 11:30:00 PM" in w for w in row.warnings))
        self.assertTrue(any("unknown and excluded" in w for w in row.warnings))

    def test_no_counter_time_implied_and_no_double_counting(self):
        s = Checks("c", A, B, 60, 10, 50)
        for checks in [(s, s), (replace(s, start=A - 1),), (replace(s, total=-1),),
                       (replace(s, end=B + 1),), (replace(s, person=61),),
                       (replace(s, scene=61),), (replace(s, room="absent"),),
                       (replace(s, person=True),), (replace(s, start=B),)]:
            with self.assertRaises(ValueError):
                brief(replace(example(), checks=checks))
        checks = (replace(s, end=A + 3_600_000), replace(s, start=B - 3_600_000))
        row = brief(replace(example(), checks=checks))
        self.assertTrue(any("breaks" in w for w in row.warnings))
        self.assertEqual(row.quality[0][2], "17%")
        self.assertEqual(sum(r[2] for r in row.measurements), 120)
        self.assertNotIn("minutes of coverage", text(row))

    def test_comparisons_show_missing_nights_and_fixed_hours(self):
        result = preview()
        self.assertIn("Invented example", html(result))
        self.assertIn("Invented example", text(result))
        self.assertNotIn("Invented example", html(brief(example())))
        self.assertEqual(len(result.history), 2)
        self.assertIsNone(result.history[1][1])
        self.assertIn("No records", result.history[1][2])
        self.assertIn("omitted", " ".join(result.changes))
        previous = example(MORNING - timedelta(days=1), pairs=3)
        result = brief(example(), previous=iter([previous]))
        self.assertIn("midnight to 5 AM, there were 2 groups compared with 4", text(result))
        night = example()
        for sample in (night, previous):
            sample.report.pop("settings_version")
        with self.assertRaises(ValueError):
            brief(night, previous=[previous])

    def test_fold_has_offsets_and_no_unequal_middle_window(self):
        morning = date(2030, 11, 3)
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            # System local time suffices on a Pacific Windows host.
            if window(morning) != (millis("2030-11-02T22:00:00-07:00"),
                                   millis("2030-11-03T07:00:00-08:00")):
                self.skipTest("Pacific zone data not available")
            zone = None
        start, end = window(morning, zone)
        self.assertEqual(end - start, 10 * 3_600_000)
        night = example()
        for i in range(2):
            day = morning - timedelta(days=i)
            lo, hi = window(day, zone)
            sample = deepcopy(night.report)
            sample["as_of_ms"] = hi + 1
            for row in sample["events"]:
                row["at"] = iso(millis(row["at"]) - A + lo + 60 * 60_000)
            if i == 0:
                recent = replace(night, morning=day, report=sample, checks=())
            else:
                prior = replace(night, morning=day, report=sample, checks=())
        result = build(recent, LAYOUT, ROOMS, {}, zone=zone, previous=[prior])
        self.assertIn("-0700", result.window)
        self.assertIn("-0800", result.window)
        self.assertNotIn("midnight to 5 AM", text(result))

    def test_offline_page_escapes_labels_and_does_not_include_source_fields(self):
        labels = {**ROOMS, "b": '</title><script>bad()</script>\nHall'}
        result = build(example(), LAYOUT, labels, {}, other=OTHER, zone=timezone.utc)
        page = html(result)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("\nHall", text(result))
        seen, targets = set(), set()

        class Parse(HTMLParser):
            def handle_starttag(inner, tag, attrs):
                self.assertNotIn(tag, {"script", "link", "iframe", "img", "video", "object", "form"})
                for key, value in attrs:
                    self.assertNotIn(key, {"src", "srcset", "action"})
                    if key == "id":
                        seen.add(value)
                    if key == "href":
                        self.assertTrue(value.startswith("#"))
                        targets.add(value[1:])
        Parse().feed(page)
        self.assertTrue(targets and targets.issubset(seen))
