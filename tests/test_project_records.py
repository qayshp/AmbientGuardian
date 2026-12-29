"""Portable checks for the offline documentation and clock-trial helpers."""
import unittest

from experiments.clock_summary import totals
from tools.check_docs import check


class RelativeLinkTests(unittest.TestCase):
    def test_relative_paths_repeated_anchors_and_example_fences(self):
        docs = {"README.md": "[first](docs/sample%20page.md#first)\n[web](https://example.org/)\n",
                "docs/sample page.md": "# First\n# First\n[second](#first-1) [home](../README.md)\n"
                                       "~~~\n[example](missing.md)\n~~~\n"}
        self.assertEqual(check(set(docs), docs), (3, []))

    def test_wrong_case_untracked_file_escape_and_missing_anchor(self):
        docs = {"README.md": "[case](doc.md) [private](notes.md) [out](../) [bad](Doc.md#absent)",
                "Doc.md": "## Present"}
        count, errors = check(set(docs), docs)
        self.assertEqual(count, 4)
        self.assertEqual(len(errors), 4)
        self.assertTrue(all(item.startswith("README.md:1 ") for item in errors))


def sample():
    return [dict(device=name, minute=minute, planned_frame_polls=30, frame_slots_logged=29,
                 jpegs_received=28, new_frames_within_2s=27, clock_checks=5, matching_clock_checks=4)
            for name in ("A", "B", "C") for minute in range(1, 31)]


class ClockSummaryTests(unittest.TestCase):
    def test_counts_each_device_and_all_scheduled_slots(self):
        rows = sample()
        rows[0]["new_frames_within_2s"] = 0
        result = totals(reversed(rows))
        self.assertEqual(result["A"]["new_frames_within_2s"], 783)
        self.assertEqual(result["B"]["new_frames_within_2s"], 810)
        self.assertEqual(result["C"]["planned_frame_polls"], 900)

    def test_incomplete_or_repeated_minutes(self):
        rows = sample()
        for broken in (rows[1:], rows + rows[:1], rows[:60]):
            with self.assertRaises(ValueError):
                totals(broken)

    def test_impossible_counts(self):
        for field, value in (("matching_clock_checks", 6), ("clock_checks", -1),
                             ("new_frames_within_2s", 29), ("frame_slots_logged", 31)):
            rows = sample()
            rows[0][field] = value
            with self.assertRaises(ValueError):
                totals(rows)
