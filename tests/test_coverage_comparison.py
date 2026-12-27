"""Counterexamples on invented checks. No device or archive access."""
from dataclasses import replace
import unittest

from experiments.coverage_comparison import (
    ACROSS_MINUTES, DISPERSED, at, minute_counts, review, samples, widest_spacing,
)
from hub.night_checks import NEW_SESSION, OFF_SCHEDULE, SCENE_ONLY


class CoverageComparisonTests(unittest.TestCase):
    def test_same_minute_counts_support_different_passage_decisions(self):
        spread = samples(missed=DISPERSED)
        seam = samples(missed=ACROSS_MINUTES)
        counts = minute_counts(spread)
        self.assertEqual(counts, minute_counts(seam))
        self.assertEqual(len(counts), 12)
        self.assertEqual(sum(map(len, spread.values())), 360)
        for start in (60, 120):
            self.assertEqual(counts["c", at(start)], (30, 27, 27, 0))

        # Six missed rounds leave 14 seconds between usable checks at 112 and 126.
        self.assertEqual((widest_spacing(spread), widest_spacing(seam)), (4, 14))
        self.assertEqual([p.slot for p in seam["c"] if not p.person and not p.scene],
                         [at(t) for t in ACROSS_MINUTES])
        decision, gaps = review(spread)
        self.assertEqual((decision["status"], gaps), ("Possible", []))
        decision, gaps = review(seam)
        self.assertEqual(decision["status"], "Unresolved")
        self.assertEqual(gaps, [dict(index=3, start=at(120), end=at(180),
                                     reason="Limited person and scene checks.")])

    def test_darkness_does_not_make_a_scene_reply_a_negative_person_check(self):
        dark = samples(dark=range(60, 120))
        self.assertEqual(minute_counts(dark)["c", at(60)], (30, 0, 30, 0))
        decision, gaps = review(dark)
        self.assertEqual(decision["status"], "Unresolved")
        self.assertEqual(gaps, [dict(index=3, start=at(60), end=at(120), reason=SCENE_ONLY)])

    def test_skipped_rounds_stay_missing_even_after_sampling_resumes(self):
        series = samples()
        series["c"] = tuple(p for p in series["c"] if not at(114) <= p.slot < at(126))
        for start in (60, 120):
            self.assertEqual(minute_counts(series)["c", at(start)], (27, 27, 27, 0))
        decision, gaps = review(series)
        self.assertEqual(decision["status"], "Unresolved")
        self.assertEqual(gaps[0]["reason"], OFF_SCHEDULE)

    def test_a_session_change_or_the_event_log_alone_cannot_resolve_the_pair(self):
        series = samples()
        series["c"] = tuple(replace(p, changed=True) if p.slot == at(120) else p
                            for p in series["c"])
        decision, gaps = review(series)
        self.assertEqual(decision["status"], "Unresolved")
        self.assertEqual(gaps[0]["reason"], NEW_SESSION)
        self.assertEqual(review({})[0]["status"], "Unresolved")
        self.assertIsNone(widest_spacing({}))

    def test_quality_only_cannot_recover_a_suppressed_positive_or_session_change(self):
        base = samples()
        def flags(series):
            return {k: [(p.slot, p.person, p.scene) for p in rows] for k, rows in series.items()}

        self.assertEqual(review(base)[0]["status"], "Possible")
        for change, status in [({"positive": at(120)}, "Excluded"), ({"changed": True}, "Unresolved")]:
            altered = dict(base, c=tuple(replace(p, **change) if p.slot == at(120) else p
                                         for p in base["c"]))
            self.assertEqual(flags(base), flags(altered))
            self.assertEqual(review(altered)[0]["status"], status)
        # A restored quality block is not a source of Point objects.
        self.assertEqual(review({})[0]["status"], "Unresolved")


if __name__ == "__main__":
    unittest.main()
