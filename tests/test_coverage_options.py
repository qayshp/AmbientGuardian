"""Synthetic examples only. No archive, scheduler, device or disk access."""
from datetime import timedelta
import unittest

from experiments.coverage_options import END, PASSAGE, STEP, count_slots, coverage, example, storage


class CoverageOptionsTests(unittest.TestCase):
    def test_equal_counters_do_not_locate_a_person_check(self):
        a, checks, left = example(PASSAGE)
        b, other, right = example((1200, 1560))
        self.assertEqual(a, [(60, "person_detected")])
        self.assertEqual((a, checks), (b, other))
        self.assertEqual((checks.total, checks.missed, checks.person_usable, checks.scene_received),
                         (882, 30, 672, 852))
        self.assertEqual(count_slots(left, PASSAGE), {"scene only": 180})
        self.assertEqual(count_slots(right, PASSAGE), {"person and scene": 180})
        self.assertEqual(count_slots(left, (480, 481)), {"scene only": 1})
        self.assertEqual(count_slots(left, (481, 482)), {})

    def test_scheduler_loss_is_separate_from_a_failed_request(self):
        _, checks, runs = example(PASSAGE)
        slots = count_slots(runs, (0, END))
        self.assertEqual(slots["not scheduled"], 18)
        self.assertEqual(slots["deadline missed"], 30)
        self.assertEqual(sum(slots.values()), END // STEP)
        self.assertEqual(checks.total + slots["not scheduled"], END // STEP)
        self.assertEqual(slots["person and scene"], checks.person_usable)
        self.assertEqual(slots["person and scene"] + slots["scene only"], checks.scene_received)

    def test_explicit_availability_is_local_to_the_capability(self):
        result = coverage()
        for key in [("door", "trigger"), ("camera", "scene"), ("camera", "person")]:
            self.assertIsNone(result[key])
        ref = result["reference", "availability"]
        self.assertEqual(ref.covered, timedelta(seconds=END-36))
        self.assertEqual(len(ref.gaps), 1)

    def test_storage_assumptions_are_explicit(self):
        self.assertEqual(list(storage().values()), [2160*128, 64800*128, 64800*256, 1944000*128])
        with self.assertRaises(ValueError):
            storage(cadence=7)


if __name__ == "__main__":
    unittest.main()
