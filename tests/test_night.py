"""Synthetic ungrouped dashboard rows for the historical activity report."""
import unittest

from hub.night import legacy_report


def event(sequence, **changes):
    row = dict(id=f"{sequence:024x}", at="2026-01-02T01:10:00.000+00:00",
               source_id="a", label="Old label", room="west", type="person_detected",
               direction=None, has_image=True)
    return row | changes


class LegacyReportTests(unittest.TestCase):
    def test_empty_window_has_unknown_coverage(self):
        self.assertEqual(legacy_report([], {}, {}, {}),
                         {"coverage": "Coverage unknown", "events": []})

    def test_renames_merge_move_and_retired_source(self):
        rows = [event(1), event(2, room="east"), event(3, room="hall"),
                event(4, source_id="retired", room="former", label="Saved label")]
        original = [row.copy() for row in rows]
        rooms = {"west": "Old room", "east": "Den", "hall": "Landing"}
        report = legacy_report(rows, {"a": "Current label"}, rooms, {"west": "east"})
        self.assertEqual(report["coverage"], "Coverage unknown")
        self.assertEqual([(e["room"], e["room_id"], e["room_label"], e["device_label"])
                          for e in report["events"]],
                         [("west", "east", "Den", "Current label"),
                          ("east", "east", "Den", "Current label"),
                          ("hall", "hall", "Landing", "Current label"),
                          ("former", "former", "former", "Saved label")])
        self.assertEqual(rows, original)

    def test_person_motion_and_lighting_remain_distinct_across_midnight(self):
        rows = [event(5, at="2026-01-01T23:59:59.999+00:00", type="view_darker"),
                event(1, type="motion_in_view"), event(2),
                event(3, type="doorway_motion", direction="left_to_right"),
                event(4, type="view_brighter")]
        entries = legacy_report(reversed(rows), {}, {}, {})["events"]
        fields = ("at", "id", "type", "source_id", "room", "direction")
        self.assertEqual([{k: e[k] for k in fields} for e in entries],
                         [{k: r[k] for k in fields} for r in rows])
        for entry in entries:
            self.assertEqual(set(entry), {*fields, "room_id", "room_label", "device_label"})

    def test_repeated_onsets_across_pages_are_all_preserved(self):
        rows = [event(i) for i in range(251)]
        entries = legacy_report(reversed(rows), {}, {}, {})["events"]
        self.assertEqual([e["id"] for e in entries], [r["id"] for r in rows])

    def test_grouped_input_cannot_substitute_for_individual_records(self):
        for count in (1, 6):
            with self.subTest(count=count), self.assertRaises(ValueError):
                legacy_report([event(1), event(2, count=count, first_at=event(1)["at"])],
                              {}, {}, {})
