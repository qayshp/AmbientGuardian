"""Boundary tests for the manual three-source replay. No long CI run."""
import unittest
from unittest.mock import Mock, patch

from experiments.clocked_replay import grade, publication, report, run, source_clock, wait_until
from experiments.source_schedule import Slot


class Replay(unittest.TestCase):
    def test_sequence_moves_without_reads_and_resets_at_restart(self):
        clock = source_clock("B", True)
        first = publication("B", clock, 0, 30_000, True)[0]
        self.assertEqual(publication("B", clock, 249, 30_000, True)[0], first)
        self.assertEqual(publication("B", clock, 3001, 30_000, True)[0].sequence, 13)
        self.assertEqual(publication("B", clock, 4050, 30_000, True)[2], 3250)
        restarted, _, _ = publication("B", clock, 8001, 30_000, True)
        self.assertEqual((restarted.generation, restarted.sequence, restarted.produced), (1, 1, 8000))

    def test_challenges_are_distinct(self):
        a, c = source_clock("A", True), source_clock("C", True)
        self.assertEqual(publication("A", a, 2100, 20_000, True)[0], a.frame(0))
        frame, _, delay = publication("C", c, 4100, 20_000, True)
        self.assertGreater(frame.sequence, c.frame(2100).sequence)
        self.assertGreater(4100 + delay - frame.produced, 2000)
        self.assertEqual(publication("C", c, 10_101, 20_000, True)[1], "dim")
        self.assertIsNone(publication("C", c, 14_100, 20_000, True)[1])
        self.assertGreater(publication("C", c, 18_000, 20_000, True)[2], 2000)

    def test_late_completions_do_not_create_phantom_deadlines(self):
        clock = source_clock("A", False)
        for done in (2000, 2100):
            slot = grade(0, 2000, done, {}, True, False, clock)
            result = report([slot], 2000)
            self.assertEqual([result[k] for k in ("scheduled", "attempted", "skipped", "unfinished",
                                                 "completed", "delivered", "usable")], [1, 1, 0, 1, 0, 0, 0])

    def test_age_generation_duplicate_and_eligibility_are_separate(self):
        clock = source_clock("B", True)
        normal = dict(source_id="B", receipt_utc="received", capture_elapsed_ms=0, sequence=1,
                      session="replay-B-0", error=None, freshness="fresh", health="ok", person_visible=False)

        def classify(done=500, accepted=True, deferred=False, **changes):
            return grade(0, 20_000, done, normal | changes, accepted, deferred, clock).outcome

        self.assertEqual(classify(done=2000), "usable")
        self.assertEqual(classify(done=2001), "stale")
        self.assertEqual(classify(done=8000, capture_elapsed_ms=7750, sequence=32), "wrong_generation")
        self.assertEqual(classify(error="capture_did_not_advance"), "duplicate")
        self.assertEqual(classify(health="unusable_frame", person_visible=None), "unusable")
        self.assertEqual(classify(accepted=None), "late_round")
        self.assertEqual(classify(deferred=True), "skipped")
        self.assertEqual(classify(receipt_utc=None), "no_delivery")
        self.assertEqual(classify(sequence=2), "bad_sequence")
        self.assertEqual(classify(capture_elapsed_ms=501), "bad_time")

    def test_count_result_windows_by_completion_and_gaps_to_both_edges(self):
        slots = [Slot(due, "skipped") for due in range(0, 20_000, 2000)]
        slots[4] = Slot(8000, "usable", 10_000)
        slots[6] = Slot(12_000, "usable", 12_500)
        result = report(slots, 20_000)
        self.assertEqual((result["windows_with_result"], result["windows"]), (1, 2))
        self.assertEqual(result["longest_gap_ms"], 10_000)
        self.assertEqual(result["due_to_result_p95_ms"], 2000)

    def test_early_wake_does_not_start_a_sample_before_the_tick(self):
        stop = Mock()
        stop.wait.return_value = stop.is_set.return_value = False
        with patch("experiments.clocked_replay.ms", side_effect=[0, 1994, 2000]):
            self.assertTrue(wait_until(stop, 2000))
        self.assertEqual(stop.wait.call_count, 2)
        stop.wait.return_value = True
        with patch("experiments.clocked_replay.ms", return_value=0):
            self.assertFalse(wait_until(stop, 2000))

    def test_duration_is_bounded_and_aligned(self):
        for seconds in (True, 0, 10, 30.0, 31, 1810):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                run(seconds)
