"""Independent expectations for the synthetic three-source capacity trace."""
import unittest

from experiments.source_schedule import Clock, Frame, Reply, reference, scripted, summary, trace


def perfect(source, due, clock):
    return Reply(100, clock.frame(due))


class SourceScheduleTests(unittest.TestCase):
    def test_final_overrun_and_exact_end_do_not_add_a_skipped_tick(self):
        for delay in (2100, 2000):
            with self.subTest(delay=delay):
                rows = trace(8000, 10000, reference(8000),
                             lambda key, t, c: Reply(delay, c.frame(t)))
                for slots in rows.values():
                    metrics = summary(slots, 8000, 10000)
                    self.assertEqual([s.due for s in slots], [8000])
                    self.assertEqual(metrics, dict(scheduled=1, attempted=1, skipped=0,
                                                   unfinished=1, completed=0, delivered=0, usable=0,
                                                   rejected=0, longest_gap_ms=2000,
                                                   outcomes={"unfinished": 1}))
                    self.assertIsNone(slots[0].frame)

    def test_the_publisher_advances_without_requests_and_resets_at_rejoin(self):
        c = Clock(100, 250, (8100,))
        self.assertEqual(c.frame(100), Frame(0, 1, 100))
        self.assertEqual(c.frame(8099), Frame(0, 32, 7850))
        self.assertEqual(c.frame(8100), Frame(1, 1, 8100))
        self.assertEqual(c.frame(10100), Frame(1, 9, 10100))
        self.assertEqual(c.frame(100), Frame(0, 1, 100))

    def test_expected_script_including_a_restart_during_a_stall(self):
        start, end = 37, 20037
        rows = trace(start, end, reference(start))
        expected = {
            "A": (10, 0, 0, 10, 10, 9, 1, 4000),
            "B": (8, 2, 0, 8, 8, 7, 1, 8000),
            "C": (9, 1, 1, 8, 7, 5, 2, 6000),
        }
        for key, slots in rows.items():
            metrics = summary(slots, start, end)
            self.assertEqual([s.due-start for s in slots], list(range(0, 20000, 2000)))
            self.assertEqual(tuple(metrics[k] for k in (
                "attempted", "skipped", "unfinished", "completed", "delivered", "usable",
                "rejected", "longest_gap_ms")), expected[key])
        self.assertEqual(rows["A"][1].outcome, "duplicate_or_reversed")
        self.assertEqual([s.outcome for s in rows["B"][2:6]],
                         ["wrong_generation", "skipped", "skipped", "usable"])
        self.assertEqual(rows["B"][5].frame, Frame(1, 9, 10037))
        self.assertEqual([s.outcome for s in rows["C"][2:]],
                         ["stale", "skipped", "usable", "unusable", "usable", "no_delivery", "usable", "unfinished"])

    def test_one_peer_stalling_does_not_change_either_other_trace(self):
        def stall(key, due, clock):
            if key == "B":
                return Reply(99999, clock.frame(due))
            return scripted(key, due, clock)

        base = trace(0, 20000, reference())
        held = trace(0, 20000, reference(), stall)
        for key in ("A", "C"):
            self.assertEqual(held[key], base[key])
        result = summary(held["B"], 0, 20000)
        self.assertEqual((result["skipped"], result["unfinished"], result["longest_gap_ms"]), (9, 1, 20000))

    def test_inclusive_age_and_invalid_capture_cannot_be_mistaken_for_fresh(self):
        def script(key, due, clock):
            if key == "B":
                return Reply(1, Frame(0, 1, due+1))
            if key == "C":
                return Reply(1, Frame(0, 1, -1))
            return Reply(2000, clock.frame(due))

        rows = trace(0, 4001, reference(), script)
        self.assertEqual([s.outcome for s in rows["A"]], ["usable", "usable", "unfinished"])
        for key in ("B", "C"):
            self.assertEqual([s.outcome for s in rows[key]],
                             ["invalid_time_or_sequence", "invalid_time_or_sequence", "unfinished"])

    def test_normal_half_hour_and_partial_windows_reconcile_per_source(self):
        for duration, scheduled in ((1, 1), (1999, 1), (2000, 1), (2001, 2), (1800000, 900)):
            for slots in trace(0, duration, reference(), perfect).values():
                m = summary(slots, 0, duration)
                self.assertEqual(m["scheduled"], scheduled)
                self.assertEqual(m["attempted"]+m["skipped"], scheduled)
                self.assertEqual(m["completed"]+m["unfinished"], m["attempted"])
                self.assertEqual(m["usable"]+m["rejected"], m["delivered"])
                if duration == 1800000:
                    self.assertEqual((m["usable"], m["longest_gap_ms"]), (900, 2000))

    def test_invalid_configuration_and_missing_trace_row(self):
        with self.assertRaises(ValueError):
            Clock(restarts=(200, 100))
        with self.assertRaises(ValueError):
            trace(1, 1, reference())
        with self.assertRaises(ValueError):
            trace(0, 1000, {"A": Clock()})
        with self.assertRaises(ValueError):
            summary([], 0, 2000)


if __name__ == "__main__":
    unittest.main()
