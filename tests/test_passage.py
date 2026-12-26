"""Fictitious room IDs, times and signals only. No cameras, images or private profiles."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub.history import iso, millis
from hub.morning import render
from hub.passage import BRIGHT, DIM, PERSON, Route, analyze, describe, text_lines

BASE = millis("2030-05-01T23:55:00Z")
END = BASE + 3_600_000
ROOMS = {"a": "Origin", "b": "Passage", "c": "Gallery"}
ROUTE = Route("a", "b", BASE)
MOTION = "motion_in_view"
DOOR = "doorway_motion"


def event(second, kind=PERSON, room="b", source=None, direction=None):
    return dict(at=iso(BASE + round(second*1000)), type=kind, source_id=source or "node-" + room,
                room_id=room, room_label=ROOMS[room], direction=direction)


def example(shift=0):
    return [event(t + shift, kind) for t, kind in [(10, BRIGHT), (30, PERSON), (45, PERSON),
                                                 (390, MOTION), (400, PERSON), (415, PERSON), (470, DIM)]]


def snapshot(rows):
    return dict(events=[dict(row, id=f"{i:024x}") for i, row in enumerate(rows)],
                history=dict(persistent=True, status="ok", retention_days=15), as_of_ms=END)


def review(rows, *, origin=ROUTE, rooms=ROOMS, aliases=None):
    return analyze(snapshot(rows), BASE, END, origin, rooms, aliases or {})


class PassageTests(unittest.TestCase):
    def test_midnight_nearby_and_overlapping_rooms_observations_before_interpretation(self):
        rows = example() + [event(8, room="a"), event(430, room="a")]
        # Quiet detections in a different room remain visible without implying who moved.
        rows += [event(t, room="c") for t in range(100, 380, 2)]
        records = snapshot(rows)
        original = repr(records)
        result = analyze(records, BASE, END, ROUTE, ROOMS, {})
        self.assertEqual(repr(records), original)
        self.assertEqual((result["count"], result["unpaired"], result["near_both"]), (1, 0, 1))
        self.assertEqual((result["between_ms"], result["span_ms"]), (355000, 385000))
        self.assertEqual(result["pairs"][0]["other"], [dict(room="Gallery", person=140, motion=0)])
        self.assertEqual(result["other_person"], 1)
        story = describe(result, BASE, END, timezone.utc)
        self.assertEqual(story["elapsed"], "5 min 55 sec")
        self.assertIn("11:55:45 PM and 12:01:40 AM", story["entries"][0]["title"])
        plain = render(dict(records, passage_review=story), BASE, END, timezone.utc)
        self.assertLess(plain.index("Gallery recorded"), plain.index("1 possible trip"))
        self.assertIn("Total time out of Origin is unknown", plain)
        self.assertIn("140 person detections during this period", plain)
        self.assertIn("Coverage unknown", plain)
        self.assertNotIn("node-", plain)
        self.assertNotIn(records["events"][0]["id"], plain)

    def test_multiple_non_overlapping_pairs_and_unmatched_groups_unsorted(self):
        rows = example() + example(800) + [event(1800)]
        result = review(rows[::-1])
        self.assertEqual((result["groups"], result["count"], result["unpaired"]), (5, 2, 1))
        self.assertEqual((result["between_ms"], result["span_ms"]), (710000, 770000))
        self.assertEqual(result["near_both"], 0)
        body = "\n".join(text_lines(describe(result, BASE, END, timezone.utc)))
        self.assertIn("1 passage group was left unpaired", body)
        self.assertIn("No pair had Origin person detections", body)
        self.assertNotIn("confirmed trip", body)

    def test_motion_and_light_only_no_detection_or_single_pass_never_complete_a_trip(self):
        for rows in ([], [event(1, BRIGHT), event(12, MOTION), event(20, DIM)],
                     [event(1, room="a"), event(20, room="c")]):
            result = review(rows)
            self.assertIsNone(result["count"])
            self.assertIsNone(result["between_ms"])
            self.assertIn("unknown", describe(result, BASE, END)["reason"])
        one = review([event(1, room="a"), event(10, BRIGHT), event(20), event(23), event(70, room="a")])
        self.assertEqual(one["count"], 0)
        self.assertIsNone(one["between_ms"])
        story = describe(one, BASE, END)
        self.assertIn("Only one passage group", story["single"][0])
        self.assertIsNone(story["elapsed"])
        self.assertEqual(story["headline"], "No matching pairs")

    def test_conflicts_lingering_missed_pass_and_other_cameras_are_not_bridged(self):
        base = example()
        for changes in (
                [event(200, DIM)], [event(5*60, room="a")], [event(200, MOTION)],
                [event(200)], [event(124), event(187)], [event(413, source="second")],
                [event(27, DOOR, direction="left_to_right"), event(384, DOOR, direction="left_to_right")],
                [event(27, DOOR, direction="left_to_right"), event(40, DOOR, direction="right_to_left")],
                [event(16, DIM)], [event(440, BRIGHT)]):
            with self.subTest(changes=changes):
                self.assertEqual(review(base + changes)["count"], 0)
        for rows in (base[1:], base[:-1], base[:3] + base[-1:]):
            self.assertEqual(review(rows)["count"], 0)

    def test_timing_limits_are_inclusive_and_totals_round_only_at_display(self):
        def hits(gap, light=90):
            return [event(100-light, BRIGHT), event(100), event(100+gap), event(100+gap+light, DIM)]
        for sec, count in [(119.999, 0), (120, 1), (1200, 1), (1200.001, 0)]:
            self.assertEqual(review(hits(sec))["count"], count)
        self.assertEqual(review(hits(240, 90.001))["count"], 0)
        self.assertEqual(review(hits(240) + [event(190)])["groups"], 2)
        self.assertEqual(review(hits(240) + [event(190.001)])["groups"], 3)
        self.assertEqual(review(hits(240) + [event(190), event(220)])["count"], 1)
        self.assertEqual(review(hits(241) + [event(190), event(220.001)])["count"], 0)
        result = review(hits(120.49) + [dict(e, at=iso(millis(e["at"])+900000)) for e in hits(120.49)])
        self.assertEqual(describe(result, BASE, END)["elapsed"], "4 min 01 sec")

    def test_missed_or_overlapping_light_cycles_cannot_reuse_one_sighting(self):
        rows = [event(10, BRIGHT), event(20), event(210, BRIGHT), event(215),
                event(236, DIM), event(400), event(415, DIM)]
        self.assertEqual(review(rows)["count"], 1)
        self.assertEqual(review(rows)["unpaired"], 1)
        self.assertEqual(review([event(5, BRIGHT), event(10), event(180), event(360), event(390, DIM)])["count"], 0)

    def test_gaps_in_history_stale_layout_and_aggregate_rows_withhold_estimate(self):
        data = snapshot(example())
        duplicate = data["events"] + data["events"][:1]
        for override in (
                dict(as_of_ms=END-1), dict(as_of_ms=END+16*86400000), dict(events=duplicate),
                dict(history=dict(status="ok", persistent=False)), dict(history=dict(status="degraded", persistent=True)),
                dict(events=[dict(e, count=1) for e in data["events"]]),
                dict(events=data["events"] + [dict(event(3600), id="end")])):
            result = analyze(data | override, BASE, END, ROUTE, ROOMS, {})
            self.assertIsNone(result["count"])
            self.assertIsNone(result["span_ms"])
        for invalid in (Route("a", "b", BASE+1), Route("x", "b", BASE)):
            self.assertIsNone(review(example(), origin=invalid)["count"])

    def test_canonical_aliases_renaming_and_merged_endpoints(self):
        route = Route("a", "old", BASE)
        result = review(example(), origin=route, aliases={"old": "b"}, rooms=ROOMS | {"b": "New\nlabel"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["passage"], "New label")
        self.assertIsNone(review(example(), origin=route, aliases={"old": "a"})["count"])
        # Equal display names never mean the stable room IDs have merged.
        result = review(example() + [event(200, room="c")], rooms=ROOMS | {"c": "Origin"})
        self.assertEqual(result["other_person"], 1)

    def test_config_rejects_missing_zone_or_ambiguous_fields(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = root / "route.json"
        good = '{"origin":"a","passage":"b","since":"2030-05-01T23:55:00Z"}'
        path.write_text(good, encoding="utf-8")
        self.assertEqual(Route.load(path), ROUTE)
        for text in (good.replace("Z", ""), good.replace('"b"', '"a"'), good.replace('"b"', 'null'),
                     good.replace('"a"', '" a"'), good.replace("{", '{"origin":"z",'),
                     good.replace("{", '{"extra":true,'), "[]"):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                Route.load(path)

    def test_repeated_hour_keeps_offsets_and_elapsed_times(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            if datetime.fromtimestamp(millis("2026-11-01T01:05:00-08:00") / 1000).astimezone().utcoffset().total_seconds() != -28800:
                self.skipTest("Pacific zone not available")
            zone = None
        start = millis("2026-11-01T01:55:00-07:00")
        end = start + 20*60000
        events = [dict(e, at=iso(millis(e["at"]) - BASE + start)) for e in example()]
        report = dict(snapshot(events), as_of_ms=end)
        result = analyze(report, start, end, Route("a", "b", start), ROOMS, {})
        story = describe(result, start, end, zone)
        self.assertEqual(story["elapsed"], "5 min 55 sec")
        self.assertIn("1:55:45 AM -0700 and 1:01:40 AM -0800", story["entries"][0]["title"])
