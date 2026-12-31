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

    def approach(self, minute, *, gaps=(1, 2), motion=True):
        for room, when in zip("CBA", (minute, minute+gaps[0], minute+gaps[1])):
            if motion:
                self.add(when, room=room, delta=1000)
            self.add(when, "person_detected", room)

    def arrival(self, *, gaps="", since=None):
        copy = "Header\nCamera checks | Hub local time\n" + gaps
        return estimate(sorted(self.rows, key=lambda e: e["at"]), self.start, self.end, self.end+MORNING,
                        copy, zone=timezone.utc, approach=(since or self.start-4*HOUR, tuple("ABC")))["arrival"]

    def test_arrival_crosses_midnight_after_settling_and_ignores_later_passage_return(self):
        self.run_of_motion(12, person="A")
        self.approach(119, gaps=(8, 10))  # a stop along the way
        self.add(130, "person_detected", "A")
        self.add(131, "person_detected", "B")
        self.add(260, room="B")
        self.add(260, "person_detected", "B")
        self.add(261, "person_detected", "A")
        self.assertEqual(self.routine()["bedtime"]["time"], "10:28 PM")
        self.assertEqual(self.arrival()["time"], "12:09 AM")
        self.assertIn("overlapped", self.arrival()["reason"])

    def test_arrival_can_precede_bedtime_and_needs_a_verified_approach(self):
        self.approach(-50)
        self.run_of_motion(20)
        self.add(143)
        self.assertEqual(self.routine()["bedtime"]["time"], "10:36 PM")
        self.assertEqual(self.arrival()["time"], "9:12 PM")
        self.assertIsNone(self.arrival(since=self.start)["time"])
        self.assertIsNone(self.routine()["arrival"]["time"])

    def test_direction_needs_order_and_motion_and_an_actual_bedroom_sighting(self):
        self.approach(25)
        for missing, kind in (("A", "person_detected"), ("B", "person_detected"),
                              ("C", "person_detected"), ("C", "motion_in_view"),
                              ("B", "motion_in_view")):
            for row in self.rows:
                if row["room_id"] == missing and row["type"] == kind:
                    row["type"] = "view_brighter"
                    self.assertIsNone(self.arrival()["time"])
                    row["type"] = kind
                    break
        self.rows.clear()
        for gaps in [(0, 1), (1, 1), (2, 1), (1, 5), (19, 21)]:
            with self.subTest(gaps=gaps):
                self.approach(25, gaps=gaps)
                self.assertIsNone(self.arrival()["time"])
                self.rows.clear()
        self.approach(25, motion=False)
        self.assertIsNone(self.arrival()["time"])

    def test_multiple_approaches_outside_activity_and_coverage_loss(self):
        self.approach(50)
        self.assertIsNone(self.arrival(gaps="Gap | 2 | 22:51 to 22:52 | Camera session or timing changed.\n")["time"])
        self.add(54, "person_detected", "C")
        self.add(54, room="C")
        self.assertIsNone(self.arrival()["time"])
        self.approach(85)
        self.assertIn("More than one", self.arrival()["reason"])
        self.rows.clear()
        self.approach(358)
        self.assertIsNone(self.arrival()["time"])  # bedroom hit at 04:00
        self.rows.clear()
        self.add(42, "person_detected", "A")
        self.approach(43)
        self.assertIsNone(self.arrival()["time"])  # repeated bedroom hits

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
        self.assertIsNone(check("Gap | 2 | 22:00 to 07:00 | No checks measured.\n")["time"])
        self.assertIsNone(check("Gap | 2 | 22:00 to 22:12 | No checks measured.\n")["time"])
        self.assertEqual(check("Gap | 2 | 22:00 to 22:10 | No checks measured.\n")["time"], "10:26 PM")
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

    def test_morning_disconnected_late_period_does_not_rescue_early_start(self):
        # Two corroborated early runs and a separate brief late period.
        self.run_of_motion(240, 8)    # 02:00-02:08
        self.run_of_motion(420, 30)   # 05:00-05:30
        self.run_of_motion(600, 8)    # 08:00-08:08
        start = self.routine()["start"]
        self.assertIsNone(start["time"])
        self.assertIn("Movement continued from 5:00 AM to 5:30 AM.", start["reason"])
        self.assertIn("ended more than two hours before 8:45 AM", start["reason"])
        self.assertIn("The first motion after 7 AM was at 8:00 AM.", start["reason"])
        self.assertIn("A brief separate period was recorded from 8:00 AM to 8:08 AM.", start["reason"])
        self.assertNotRegex(start["reason"].lower(), r"\bwoke\b|\bwake time\b")
        # A late period that is itself extended remains a valid latest start.
        self.rows.clear()
        self.run_of_motion(420, 30)
        self.run_of_motion(600, 30)
        self.assertEqual(self.routine()["start"]["time"], "8:00 AM")

    def test_morning_thresholds_around_lull_repeat_and_quiet(self):
        # 59 minutes after the earlier sustained period is not a restart; 60 is.
        self.run_of_motion(340, 100)  # 03:40-05:20, starts before the cutoff
        self.run_of_motion(499, 30)   # 06:19-06:49: 59 minutes after 05:20
        self.assertIsNone(self.routine()["start"]["time"])
        self.rows.clear()
        self.run_of_motion(340, 100)
        self.run_of_motion(500, 30)   # 06:20-06:50: 60 minutes after 05:20
        self.assertEqual(self.routine()["start"]["time"], "6:20 AM")
        # 75 minutes between two qualifying periods is related; 76 is not.
        self.rows.clear()
        self.run_of_motion(180, 8)    # 01:00-01:08 earlier context
        self.run_of_motion(434, 8)    # 05:14-05:22
        self.run_of_motion(517, 8)    # 06:37-06:45: 75 minutes after 05:22
        self.assertEqual(self.routine()["start"]["time"], "5:14 AM")
        self.rows.clear()
        self.run_of_motion(180, 8)
        self.run_of_motion(434, 8)
        self.run_of_motion(518, 8)    # 06:38-06:46: 76 minutes after 05:22
        self.assertIsNone(self.routine()["start"]["time"])
        # The supporting activity must reach 06:45.
        self.rows.clear()
        self.run_of_motion(180, 8)
        self.run_of_motion(494, 30)   # 06:14-06:44
        self.assertIsNone(self.routine()["start"]["time"])
        self.rows.clear()
        self.run_of_motion(180, 8)
        self.run_of_motion(495, 30)   # 06:15-06:45
        self.assertEqual(self.routine()["start"]["time"], "6:15 AM")
        # An extended run followed by a related repeat keeps its start.
        self.rows.clear()
        self.run_of_motion(180, 8)
        self.run_of_motion(420, 30)   # 05:00-05:30
        self.run_of_motion(480, 50)   # 06:00-06:50, 30 minutes later
        start = self.routine()["start"]
        self.assertEqual(start["time"], "5:00 AM")
        self.assertIn("followed by another stretch from 6:00 AM to 6:50 AM", start["reason"])

    def test_morning_keeps_first_motion_brief_period_and_sustained_activity_separate(self):
        self.run_of_motion(240, 8)    # 02:00-02:08 earlier sustained context
        self.add(365)                 # 04:05 single separate motion
        self.run_of_motion(390, 8)    # 04:30-04:38 brief corroborated period
        self.run_of_motion(522, 34)   # 06:42-07:16 sustained activity
        start = self.routine()["start"]
        self.assertEqual(start["time"], "6:42 AM")
        self.assertIn("Movement continued from 6:42 AM to 7:16 AM.", start["reason"])
        self.assertIn("The first motion after 7 AM was at 7:00 AM.", start["reason"])
        self.assertIn("A brief separate period was recorded at 4:05 AM.", start["reason"])
        self.assertIn("A brief separate period was recorded from 4:30 AM to 4:38 AM.", start["reason"])
        self.assertNotRegex(start["reason"].lower(), r"\bwoke\b|\bwake time\b")

    def test_morning_uses_all_directly_related_support_without_chaining(self):
        # The first repeat must not hide a later period directly related to 05:00.
        self.run_of_motion(240, 8)    # 02:00-02:08 earlier context
        self.run_of_motion(420, 30)   # 05:00-05:30
        self.run_of_motion(470, 8)    # 05:50-05:58
        self.run_of_motion(498, 30)   # 06:18-06:48, 48 minutes after 05:30
        start = self.routine()["start"]
        self.assertEqual(start["time"], "5:00 AM")
        self.assertIn("Movement continued from 5:00 AM to 5:30 AM, followed by another stretch "
                      "from 6:18 AM to 6:48 AM.", start["reason"])
        self.assertIn("A brief separate period was recorded from 5:50 AM to 5:58 AM.",
                      start["reason"])
        # A chain through an intermediate repeat cannot make 07:10 support 05:00.
        self.rows.clear()
        self.run_of_motion(240, 8)
        self.run_of_motion(420, 30)   # 05:00-05:30
        self.run_of_motion(480, 8)    # 06:00-06:08, related to 05:00
        self.run_of_motion(550, 18)   # 07:10-07:28, 100 minutes after 05:30
        start = self.routine()["start"]
        self.assertIsNone(start["time"])
        self.assertNotIn("followed by another stretch from 7:10 AM", start["reason"])
        self.assertIn("A brief separate period was recorded from 7:10 AM to 7:28 AM.",
                      start["reason"])

    def test_morning_uses_only_evidence_coverage_and_repeat_does_not_extend_it(self):
        self.run_of_motion(240, 8)    # 02:00-02:08 earlier context
        self.run_of_motion(500, 30)   # 06:20-06:50 sufficient on its own
        self.run_of_motion(560, 8)    # 07:20-07:28 later repeat
        gap = "Gap | 1 | 06:55 to 06:56 | No usable person checks or scene replies.\n"
        start = self.routine(gaps=gap)["start"]
        self.assertEqual(start["time"], "6:20 AM")
        self.assertIn("Movement continued from 6:20 AM to 6:50 AM.", start["reason"])
        self.assertIn("A brief separate period was recorded from 7:20 AM to 7:28 AM.",
                      start["reason"])
        # The supporting period still needs coverage.
        blocked = self.routine(gaps="Gap | 1 | 06:40 to 06:41 | "
                                          "No usable person checks or scene replies.\n")["start"]
        self.assertIsNone(blocked["time"])
        self.assertIn("The first motion after 7 AM was at 7:20 AM.", blocked["reason"])

    def test_morning_coverage_loss_keeps_first_motion_visible(self):
        self.run_of_motion(240, 8)
        self.run_of_motion(522, 34)   # 06:42-07:16
        start = self.routine(gaps="Gap | 1 | 06:55 to 06:56 | "
                                   "No usable person checks or scene replies.\n")["start"]
        self.assertIsNone(start["time"])
        self.assertIn("Missing camera readings or a session change overlap the activity pattern.",
                      start["reason"])
        self.assertIn("The first motion after 7 AM was at 7:00 AM.", start["reason"])

    def test_morning_uncorroborated_duration_is_not_described_as_brief(self):
        for t in range(405, 586):     # 04:45-07:45 uncorroborated motion
            self.add(t)
        start = self.routine()["start"]
        self.assertIsNone(start["time"])
        self.assertIn("A sustained separate period was recorded from 4:45 AM to 7:45 AM.",
                      start["reason"])
        self.assertIn("No nearby person detection corroborated it.", start["reason"])
        self.assertNotIn("brief", start["reason"].lower())
        self.assertIn("The first motion after 7 AM was at 7:00 AM.", start["reason"])

    def test_arrival_before_four_checks_follow_up_including_after_cutoff(self):
        # Control: an ordinary late approach before the cutoff is accepted.
        self.approach(357)  # C 03:57, B 03:58, A 03:59
        self.assertEqual(self.arrival()["time"], "3:59 AM")
        # Contradictory return in the other room after 04:00 withholds arrival.
        self.add(361, "person_detected", "C")
        self.add(361, room="C", delta=1000)
        contradiction = self.arrival()
        self.assertIsNone(contradiction["time"])
        self.assertIn("direction is unclear", contradiction["reason"])
        # The follow-up includes its boundary instant and excludes later evidence.
        self.rows.clear()
        self.approach(357)
        self.add(362, "person_detected", "C")
        self.add(362, room="C", delta=1000)
        self.assertIsNone(self.arrival()["time"])
        self.rows.clear()
        self.approach(357)
        self.add(362, "person_detected", "C", delta=1000)
        self.add(362, room="C", delta=2000)
        self.assertEqual(self.arrival()["time"], "3:59 AM")
        # Corroborating passage evidence after 04:00 keeps the estimate with a note.
        self.rows.clear()
        self.approach(357)
        self.add(361, "person_detected", "B")
        corroborated = self.arrival()
        self.assertEqual(corroborated["time"], "3:59 AM")
        self.assertIn("Passage sightings overlapped or continued", corroborated["reason"])
        # Coverage loss inside the full follow-up, including after 04:00, withholds it.
        self.rows.clear()
        self.approach(357)
        self.assertIsNone(self.arrival(gaps="Gap | 1 | 04:00 to 04:01 | Camera session or timing changed.\n")["time"])
        self.assertIsNone(self.arrival(gaps="Gap | 1 | 04:01 to 04:02 | No usable person checks or scene replies.\n")["time"])
        self.assertEqual(self.arrival(gaps="Gap | 1 | 04:02 to 04:03 | Camera session or timing changed.\n")["time"],
                         "3:59 AM")
        # New approaches are not accepted from 04:00, even with earlier context.
        self.rows.clear()
        self.approach(358)  # bedroom hit at 04:00
        self.assertIsNone(self.arrival()["time"])
        self.rows.clear()
        for room, when in zip("CBA", (357, 358, 360)):  # bedroom hit at 04:00
            self.add(when, room=room, delta=1000)
            self.add(when, "person_detected", room)
        self.assertIsNone(self.arrival()["time"])

    def test_arrival_earlier_control_and_contradictory_follow_up(self):
        self.approach(60)  # C 23:00, B 23:01, A 23:02
        self.assertEqual(self.arrival()["time"], "11:02 PM")
        self.add(63, "person_detected", "C")
        self.add(63, room="C", delta=1000)
        self.assertIsNone(self.arrival()["time"])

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
