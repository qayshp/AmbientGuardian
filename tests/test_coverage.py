"""Synthetic explicit intervals. No device, archive or timezone database required."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import unittest

from hub.coverage import measure_coverage


HALL = ("hall", "person")
KITCHEN = ("kitchen", "person")
LIGHT = ("hall", "light")
START = datetime(2026, 1, 15, 22, tzinfo=timezone.utc)
END = START + timedelta(hours=9)
WINDOW = (START, END)


class CoverageTests(unittest.TestCase):
    def test_worked_night_preserves_the_hall_gap_despite_full_kitchen_and_light(self):
        lost = START + timedelta(hours=5, minutes=10)
        restored = lost + timedelta(minutes=30)
        usable = {HALL: [(START, lost), (restored, END)], KITCHEN: [WINDOW], LIGHT: [WINDOW]}
        result = measure_coverage(WINDOW, [HALL, KITCHEN, LIGHT], usable)
        self.assertEqual(result[HALL].elapsed, timedelta(minutes=540))
        self.assertEqual(result[HALL].covered, timedelta(minutes=510))
        self.assertEqual(result[HALL].gaps, ((lost, restored),))
        for key in (KITCHEN, LIGHT):
            self.assertEqual(result[key].covered, timedelta(minutes=540))
            self.assertEqual(result[key].gaps, ())

    def test_unknown_is_different_from_explicitly_empty(self):
        usable = defaultdict(list, {KITCHEN: [WINDOW], LIGHT: []})
        result = measure_coverage(WINDOW, [HALL, LIGHT], usable)
        self.assertEqual(set(result), {HALL, LIGHT})
        self.assertIsNone(result[HALL])
        self.assertNotIn(HALL, usable)
        self.assertEqual(result[LIGHT].covered, timedelta())
        self.assertEqual(result[LIGHT].spans, ())
        self.assertEqual(result[LIGHT].gaps, (WINDOW,))

    def test_clips_and_unions_unordered_adjacent_nested_overlapping_and_duplicate_spans(self):
        def at(minutes):
            return START + timedelta(minutes=minutes)

        bounds = [(60, 100), (40, 90), (-1, 10), (10, 40), (10, 40), (15, 20),
                  (100, 100), (530, 600), (540, 550), (-10, 0)]
        spans = ((at(a), at(b)) for a, b in bounds)
        hall = measure_coverage(WINDOW, [HALL, HALL], {HALL: spans})[HALL]
        self.assertEqual(hall.spans, ((START, at(100)), (at(530), END)))
        self.assertEqual(hall.covered, timedelta(minutes=110))
        self.assertEqual(hall.gaps, ((at(100), at(530)),))

    def test_preserves_even_small_gaps_and_both_window_edges(self):
        step = timedelta(microseconds=1)
        middle = START + timedelta(hours=2)
        spans = [(START + step, middle), (middle + step, END - step)]
        hall = measure_coverage(WINDOW, [HALL], {HALL: spans})[HALL]
        self.assertEqual(hall.gaps, ((START, START + step), (middle, middle + step), (END - step, END)))
        self.assertEqual(hall.covered, END - START - 3 * step)

    def test_clock_changes_use_actual_elapsed_time_and_utc_bounds(self):
        for local_start, local_end, hours in [
            ("2026-03-07T22:00-08:00", "2026-03-08T07:00-07:00", 8),
            ("2026-10-31T22:00-07:00", "2026-11-01T07:00-08:00", 10),
        ]:
            with self.subTest(hours=hours):
                window = datetime.fromisoformat(local_start), datetime.fromisoformat(local_end)
                hall = measure_coverage(window, [HALL], {HALL: [window]})[HALL]
                self.assertEqual(hall.elapsed, timedelta(hours=hours))
                self.assertEqual(hall.covered, hall.elapsed)
                self.assertEqual(hall.gaps, ())
                self.assertTrue(all(t.tzinfo is timezone.utc for t in hall.spans[0]))

    def test_repeated_local_hour_keeps_instants_in_elapsed_order(self):
        first = datetime.fromisoformat("2026-11-01T01:45-07:00")
        second = datetime.fromisoformat("2026-11-01T01:15-08:00")
        hall = measure_coverage((first, second), [HALL], {HALL: []})[HALL]
        self.assertEqual(hall.elapsed, timedelta(minutes=30))
        self.assertEqual(hall.gaps, ((first.astimezone(timezone.utc), second.astimezone(timezone.utc)),))
        self.assertTrue(all(t.tzinfo is timezone.utc for t in hall.gaps[0]))

    def test_rejects_naive_and_reversed_windows_or_spans_even_outside_the_window(self):
        for bad in [(START.replace(tzinfo=None), END), (START, END.replace(tzinfo=None)),
                    (END, START), (END + timedelta(days=1), END)]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    measure_coverage(bad, [], {})
                with self.assertRaises(ValueError):
                    measure_coverage(WINDOW, [HALL], {HALL: [WINDOW, bad]})
