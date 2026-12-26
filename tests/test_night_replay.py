"""Synthetic evidence losses must never become a measure of verified time away."""
import unittest
from itertools import pairwise

from experiments.night_replay import (
    CONFLICT, END, RETURN, START, Loss, at, comparison, events, other_room, preview, replay,
)
from hub.history import iso
from hub.passage import BRIGHT, PERSON


class LossReplay(unittest.TestCase):
    def test_equal_totals_can_disguise_a_missed_trip_and_a_false_pair(self):
        actual = [(at("23:12"), at("23:18")), (at("01:30"), at("01:38"))]
        extra = (at("03:42"), at("03:51"))
        for removed, expected, minutes in [
                ([], actual, 14),
                ([RETURN], actual[:1], 6),
                ([CONFLICT], actual + [extra], 23),
                ([RETURN, CONFLICT], [actual[0], extra], 15)]:
            with self.subTest(removed=removed):
                results = replay(removed)
                pairs = [(p["first"][0], p["second"][1]) for p in results["pairs"]]
                self.assertEqual(pairs, expected)
                self.assertEqual(results["count"], len(expected))
                self.assertEqual(results["between_ms"], minutes * 60_000)

    def test_loss_is_room_and_signal_specific(self):
        self.assertFalse(RETURN.blocks("b", PERSON, RETURN.start - 1))
        self.assertTrue(RETURN.blocks("b", PERSON, RETURN.start))
        self.assertFalse(RETURN.blocks("b", PERSON, RETURN.end))
        self.assertFalse(RETURN.blocks("c", PERSON, RETURN.start))
        self.assertTrue(RETURN.blocks("b", BRIGHT, RETURN.start))
        self.assertTrue(CONFLICT.blocks("a", PERSON, CONFLICT.start))
        self.assertFalse(CONFLICT.blocks("a", BRIGHT, CONFLICT.start))
        after = {(r["at"], r["type"]) for r in events([CONFLICT])}
        self.assertIn((iso(at("03:47")), BRIGHT), after)
        self.assertNotIn((iso(at("03:46")), PERSON), after)

    def test_rooms_and_times_before_qualified_total_and_warning_on_affected_pair(self):
        body = preview([CONFLICT, RETURN])
        ordered = ("Hall, 1:37 AM to 1:39 AM", "Study, 3:44 AM to 3:49 AM", "Recorded activity",
                   "2 possible trips through the Hall", "Missing checks can hide a return",
                   "Hall sightings at 11:12 PM")
        for earlier, later in pairwise(ordered):
            self.assertLess(body.index(earlier), body.index(later))
        self.assertIn("Scene samples still arrived", body)
        self.assertIn("Library detected a person at 11:13 PM.", body)
        self.assertIn("3:42 AM and 3:51 AM, 9 min 00 sec apart. Missing checks in Study", body)
        self.assertEqual(body.count("during this pair"), 1)
        self.assertIn("1:30 AM had no matching sighting", body)
        self.assertIn("Total time out of Study is unknown", body)
        self.assertNotIn("demo-", body)
        self.assertNotIn("confirmed trip", body)

    def test_lost_sightings_do_not_become_zero_trips(self):
        entire = preview([Loss("b", START, END, True)])
        self.assertIn("Trip count and time away are unknown", entire)
        partial = preview([Loss("b", at("23:14"), END, False)])
        self.assertIn("No matching pairs", partial)
        for body in (entire, partial):
            self.assertNotIn("0 possible trips", body)
            self.assertNotIn("totaled", body)


class CompareRecordings(unittest.TestCase):
    def test_same_routine_with_and_without_a_missing_tail(self):
        loss = Loss("b", RETURN.start, END, False)
        self.assertEqual([replay(removed)["count"] for removed in ([loss], [])], [1, 2])
        earlier = [replay(removed, end=loss.start) for removed in ([loss], [])]
        self.assertEqual(earlier[0], earlier[1])
        self.assertEqual((earlier[0]["groups"], earlier[0]["count"]), (3, 1))
        body = comparison()
        self.assertIn("Matching pairs · A 1, B 2", body)
        self.assertIn("Matching pairs · A 1, B 1", body)
        self.assertLess(body.index("Hall, 1:37 AM"), body.index("Matching pairs"))
        self.assertLess(body.index("Library, 1:31 AM"), body.index("Library — person detected"))
        self.assertIn("Library — checks unknown or incomplete", body)

    def test_cutoff_excludes_later_evidence_even_if_both_sightings_are_in_view(self):
        dim = at("01:38") + 10_000
        self.assertEqual(replay([], end=dim)["count"], 1)
        self.assertEqual(replay([], end=dim + 1)["count"], 2)
        for end in (START, END + 1):
            with self.assertRaises(ValueError):
                replay([], end=end)

    def test_another_room_with_missing_checks_cannot_rule_in_a_destination(self):
        lost = Loss("c", at("01:31"), at("01:36"), True)
        pair = replay([lost])["pairs"][1]
        self.assertEqual(other_room(pair, events([]), "c"), "person detected")
        self.assertEqual(other_room(pair, events([lost]), "c"), "checks unknown or incomplete")
        self.assertEqual(other_room(pair, events([lost]), "c", [lost]), "checks unknown or incomplete")
        # A real sighting during the interval is evidence even if a different part is missing.
        later = Loss("c", at("01:33"), at("01:35"), False)
        self.assertEqual(other_room(pair, events([later]), "c", [later]), "person detected")

    def test_only_the_interval_between_closest_sightings_counts(self):
        left, right = at("01:30"), at("01:38")
        pair = {"first": [left - 1000, left], "second": [right, right + 1000]}
        outside = [dict(room_id="c", type=PERSON, at=iso(t)) for t in (left - 1, right + 1)]
        outside.append(dict(room_id="c", type=BRIGHT, at=iso(left)))
        earlier = Loss("c", left - 2000, left, False)
        other = Loss("a", left, right, False)
        empty = "no person detection in the example"
        self.assertEqual(other_room(pair, outside, "c", [earlier, other]), empty)
        for t in (left, right):
            hit = dict(room_id="c", type=PERSON, at=iso(t))
            self.assertEqual(other_room(pair, outside + [hit], "c", []), "person detected")
            lost = Loss("c", t, t + 1, True)
            self.assertEqual(other_room(pair, outside, "c", [lost]), "checks unknown or incomplete")
