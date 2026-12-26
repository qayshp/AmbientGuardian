"""Invented one-time rule. No device, destination or transport."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from experiments.silent_approach import Cue, Rule, State, consider, exercise, record

LOCAL = timezone(timedelta(hours=-7))
START = datetime(2030, 5, 2, 5, tzinfo=LOCAL)
END = START + timedelta(hours=5)
EARLY = START - timedelta(minutes=1)
FIRST = START + timedelta(hours=1, minutes=14)
RULE = Rule(START, END, "passage", timedelta(seconds=30))
SIGNAL = Cue("approach-1", FIRST)


class SilentApproachTests(unittest.TestCase):
    def test_first_fresh_approach_without_waiting_for_a_trip(self):
        state, reason = consider(State(RULE), EARLY, Cue("early", EARLY))
        self.assertEqual(reason, "outside_window")
        decisions = []
        for tick in (FIRST, FIRST, FIRST + timedelta(seconds=2)):
            state, reason = consider(state, tick, SIGNAL)
            decisions.append(reason)
        self.assertEqual(decisions, ["would_prompt", "history_only", "history_only"])
        self.assertEqual(state.first, "approach-1")
        # Reconstruct from saved facts, with no process-wide memory.
        restored = State(**vars(state))
        later = FIRST + timedelta(minutes=1)
        for cue in (SIGNAL, Cue("different", later)):
            self.assertEqual(consider(restored, later, cue), (restored, "history_only"))

    def test_expires_even_without_any_cue_and_never_replays_late_input(self):
        for received in (END, END + timedelta(minutes=30)):
            state, action = consider(State(RULE), received, SIGNAL)
            self.assertEqual((state.result, action), ("expired", "history_only"))
            self.assertEqual(consider(state, FIRST, SIGNAL), (state, "history_only"))
        self.assertEqual(consider(State(RULE), END)[0].result, "expired")
        for offset, expected in [(30, "would_prompt"), (31, "too_late")]:
            self.assertEqual(consider(State(RULE), FIRST + timedelta(seconds=offset), SIGNAL)[1], expected)

    def test_wrong_inputs_and_quiet_events_cannot_trigger_a_later_replay(self):
        cases = [(replace(SIGNAL, source="elsewhere"), "wrong_source_or_kind"),
                 (replace(SIGNAL, ambiguous=True), "ambiguous"),
                 (replace(SIGNAL, key=""), "missing_id"),
                 (replace(SIGNAL, at=FIRST + timedelta(seconds=1)), "future_observation")]
        cases.extend((replace(SIGNAL, kind=k), "wrong_source_or_kind")
                     for k in ("motion", "light", "service_fault", "possible_fall", "digest", "return"))
        for cue, reason in cases:
            with self.subTest(reason=reason):
                state, decision = consider(State(RULE), FIRST, cue)
                self.assertIsNone(state.first)
                self.assertEqual(decision, reason)
        state, decision = consider(State(RULE), FIRST, SIGNAL, quiet=True)
        self.assertEqual(decision, "quiet")
        self.assertEqual(consider(State(**vars(state)), FIRST, SIGNAL)[1], "duplicate")
        self.assertEqual(consider(state, FIRST, replace(SIGNAL, key="new"))[1], "would_prompt")

    def test_gap_does_not_identify_the_first_real_person(self):
        state, decision = consider(State(RULE), START, preceding_gap=True)
        self.assertEqual((state.result, decision), ("armed", "waiting"))
        state, decision = consider(state, FIRST, SIGNAL)
        self.assertTrue(state.prior_gap)
        self.assertEqual(decision, "would_prompt")

    def test_cancellation_failure_and_acknowledgement_are_distinct(self):
        stopped = record(State(RULE), "cancelled")
        self.assertEqual(consider(stopped, FIRST, SIGNAL), (stopped, "history_only"))
        decided = consider(State(RULE), FIRST, SIGNAL)[0]
        for status in ("cancelled", "failed"):
            locked = record(decided, status)
            self.assertEqual(consider(locked, FIRST, SIGNAL), (locked, "history_only"))
        sent = record(decided, "accepted")
        self.assertEqual(sent.result, "accepted")
        with self.assertRaises(ValueError):
            record(sent, "completed")
        ack = record(sent, "acknowledged")
        self.assertEqual(record(ack, "acknowledged"), ack)
        self.assertEqual(record(ack, "completed").result, "completed")

    def test_absolute_boundaries_midnight_and_clock_uncertainty(self):
        with self.assertRaises(ValueError):
            replace(RULE, start=START.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            replace(RULE, end=START)
        window = replace(RULE, start=START - timedelta(hours=6), end=START)
        at = START - timedelta(hours=5)
        state = State(window)
        self.assertEqual(consider(state, at, Cue("midnight", at))[1], "would_prompt")
        self.assertEqual(consider(state, START, Cue("end", START))[1], "history_only")
        self.assertEqual(consider(state, at, Cue("a", at), clock_ok=False)[0].result, "check_clock")
        advanced = consider(State(RULE), FIRST)[0]
        self.assertEqual(consider(advanced, START, Cue("b", START))[1], "clock_uncertain")
        # Identical wall times on either side of a fall-back are an hour apart.
        first = datetime(2030, 11, 3, 1, 20, tzinfo=timezone(timedelta(hours=-7)))
        second = first.replace(tzinfo=timezone(timedelta(hours=-8)))
        repeated = replace(RULE, start=first, end=second + timedelta(minutes=1))
        self.assertEqual(consider(State(repeated), second, Cue("fold", first))[1], "too_late")

    def test_observer_comparison_reports_delay_misses_false_trigger_and_unknown_time(self):
        self.assertEqual(exercise(), dict(match_delay_seconds=[("prompt", 3), ("after gap", 8)],
                                          misses=["delayed", "ambiguous", "offline"],
                                          extras=["wrong person"], unknown_minutes=14))


if __name__ == "__main__":
    unittest.main()
