"""Synthetic evidence losses must never become a measure of verified time away."""
import unittest
from itertools import pairwise

from experiments.night_replay import CONFLICT, END, RETURN, START, Loss, at, events, preview, replay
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
