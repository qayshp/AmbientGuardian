"""Synthetic transitions. No household records, model inference or current clock."""
from datetime import date, timezone
from unittest import TestCase
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub.history import iso
from hub.morning import window
from hub.passage import MINUTE
from hub.routine import estimate, HOUR, MORNING


class RoutineTests(TestCase):
    def setUp(self):
        self.start, self.end = window(date(2030, 1, 3), timezone.utc)
        self.rows = []

    def add(self, minute, kind="motion_in_view", room="A", delta=0):
        self.rows.append(dict(at=iso(self.start + minute * MINUTE + delta), type=kind, room_id=room))

    def run_of_motion(self, first, span=16, *, person="A"):
        for t in range(first, first+span+1, 2):
            self.add(t)
        if person:
            self.add(first+2, "person_detected", person)

    def routine(self, *, now=None, gaps="", evening=True):
        copy = "\nCamera checks | Hub local time\n" + gaps if gaps else None
        return estimate(sorted(self.rows, key=lambda row: row["at"]), self.start, self.end,
                        now or self.end+MORNING, copy, zone=timezone.utc, evening=evening)

    def test_evening_before_report_and_bounded_pause(self):
        self.run_of_motion(-60)
        self.assertIsNone(self.routine()["bedtime"]["time"])
        self.add(16, delta=-1)
        self.assertIsNone(self.routine()["bedtime"]["time"])
        self.rows.pop()
        self.add(16)
        self.assertEqual(self.routine()["bedtime"]["time"], "9:16 PM")
        self.assertIsNone(self.routine(evening=False)["bedtime"]["time"])
        self.run_of_motion(60)
        self.add(80+15)
        self.assertIsNone(self.routine()["bedtime"]["time"])  # earlier pause superseded

    def test_motion_density_and_same_room_corroboration(self):
        self.run_of_motion(10, person="B")
        self.add(130)
        self.assertIsNone(self.routine()["bedtime"]["time"])
        self.add(11, "view_brighter")
        self.assertIsNone(self.routine()["bedtime"]["time"])
        self.add(11, "person_detected")
        self.assertEqual(self.routine()["bedtime"]["time"], "10:26 PM")
        self.rows.clear()
        for n in range(60):
            self.add(10, delta=n*1000)
        self.add(10, "person_detected")
        for t in (20, 30, 110):
            self.add(t)
        self.assertIsNone(self.routine()["bedtime"]["time"])

    def test_extended_morning_straddles_seven_and_waits_for_cutoff(self):
        self.run_of_motion(350)
        self.add(503)  # short separate excursion
        self.run_of_motion(522, 34)
        self.assertEqual(self.routine()["start"]["time"], "6:42 AM")
        self.assertIsNone(self.routine(now=self.end+MORNING-1)["start"]["time"])
        self.assertIsNone(self.routine(gaps="Gap | 1 | 06:03 to 06:04 | No usable person checks or scene replies.\n")
                          ["start"]["time"])

    def test_two_waves_need_person_at_both_and_limited_separation(self):
        self.run_of_motion(310)
        self.run_of_motion(536, 8)
        self.assertIsNone(self.routine()["start"]["time"])
        self.run_of_motion(619, 10, person=None)
        self.assertIsNone(self.routine()["start"]["time"])
        self.add(621, "person_detected")
        self.assertEqual(self.routine()["start"]["time"], "6:56 AM")
        self.rows.clear()
        self.run_of_motion(310)
        self.run_of_motion(536, 8)
        self.run_of_motion(620, 10)
        self.assertIsNone(self.routine()["start"]["time"])

    def test_sparse_readings_differ_from_observed_loss(self):
        self.run_of_motion(10)
        self.add(110)
        def check(gaps):
            return self.routine(gaps=gaps)["bedtime"]
        sparse = "Gap | 1 | 22:30 to 22:31 | Few scene replies and no usable person checks.\n"
        self.assertEqual(check(sparse)["time"], "10:26 PM")
        self.assertIn("sparse", check(sparse)["reason"])
        self.assertIsNone(check(sparse.replace("22:31", "22:35"))["time"])
        self.assertIsNone(check("Gap | 2 | 22:31 to 22:32 | Camera session or timing changed.\n")["time"])
        self.assertEqual(check("Gap | 2 | 22:00 to 07:00 | No checks measured.\n")["time"], "10:26 PM")
        self.assertEqual(check("Gap | 2 | 22:00 to 07:00 | Scene replies only. Person detection unavailable.\n")["time"],
                         "10:26 PM")

    def test_no_shift_from_an_isolated_early_outing_or_an_already_active_day(self):
        self.run_of_motion(210)
        self.run_of_motion(365, 32)
        self.assertIsNone(self.routine()["start"]["time"])
        self.rows.clear()
        self.run_of_motion(550, 40)
        self.assertIsNone(self.routine()["start"]["time"])
        self.rows.clear()
        self.run_of_motion(360)
        self.run_of_motion(500, 16)
        self.run_of_motion(547, 16)
        self.run_of_motion(596, 16)
        self.assertEqual(self.routine()["start"]["time"], "6:20 AM")

    def test_clock_changes_keep_the_hub_morning_and_offset(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific zone data not available")
        for day, suffix in [(date(2026, 3, 8), "-0700"), (date(2026, 11, 1), "-0800")]:
            a, b = window(day, zone)
            rows = []
            for first in (b-3*HOUR, b-10*MINUTE):
                for i in range(32):
                    rows.append(dict(at=iso(first+i*MINUTE), room_id="A",
                                     type="person_detected" if i == 1 else "motion_in_view"))
            self.assertEqual(estimate(rows, a, b, b+MORNING, zone=zone)["start"]["time"], "6:50 AM "+suffix)
