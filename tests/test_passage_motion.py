"""Independent scripts, including pairs observationally impossible to disambiguate."""
from copy import deepcopy
from datetime import timezone
import unittest

from experiments.passage_motion import END, HALL, MID, cases, compare
from hub.history import iso
from hub.night_checks import NEW_SESSION
from hub.outings import matched_pairs, motion_pairs, outing_evidence, periods, review
from hub.passage import MINUTE
from hub.route_review import assess
from hub.story import _clock

KEYS = ("home", HALL, "other")


class MotionExperimentTests(unittest.TestCase):
    def test_comparison(self):
        self.assertEqual(len(list(cases())), 32)
        self.assertEqual(compare("combined")[0], dict(found=12, missed=2, extra=5, duplicates=0))
        score, misses, extras = compare("both")
        self.assertEqual(score, dict(found=12, missed=2, extra=1, duplicates=0))
        self.assertEqual(misses, ["missed-return-votes", "real-but-one-motion-missed"])
        self.assertEqual(extras, ["different-people"])
        self.assertEqual(compare("movement")[0], dict(found=13, missed=1, extra=2, duplicates=0))
        self.assertIn("short-hesitation", compare("both", 1.75)[2])
        self.assertIn("short-return", compare("both", 3)[1])
        self.assertIn("long-return", compare("both", separate=10)[1])
        self.assertEqual(compare("both", separate=15)[1].count("adjacent"), 2)

    def test_review_does_not_change_route_or_reuse_observations(self):
        for name, rows, _, checks in cases():
            with self.subTest(script=name):
                saved = deepcopy((rows, checks))
                edges = [p.sightings() for p in periods(rows, HALL, MID, END, checks) if p.sightings()]

                def verdict():
                    return [x["status"] for x in assess(rows, KEYS, KEYS, checks, {}, str, paired_edges=edges)]

                before = verdict()
                pairs = motion_pairs(rows, HALL, MID, END, checks)
                votes = [t for pair in pairs for side in pair.sightings for t, _ in side]
                self.assertEqual(len(votes), len(set(votes)))
                self.assertEqual((rows, checks), saved)
                self.assertEqual(verdict(), before)
                self.assertNotIn("Possible", before)  # No contemporaneous samples.
                if name in ("ordinary", "brief-limit"):
                    self.assertEqual(before, ["Review"])
                if name in ("one-more-second", "single-middle-vote", "repeated"):
                    self.assertEqual((len(pairs), before), (1, []))
                if name == "another-room":
                    self.assertEqual((len(pairs), before), (1, ["Excluded"]))

    def test_only_matched_periods_and_same_source_votes_within_45_seconds(self):
        _, rows, _, checks = next(cases())
        def matches(events):
            groups = periods(events, HALL, MID, END, checks)
            return matched_pairs(events, HALL, MID, END, checks, groups)

        rows[1]["at"] = iso(MID+65_000)
        self.assertEqual(len(matches(rows)), 1)
        rows[1]["at"] = iso(MID+65_001)
        self.assertFalse(matches(rows))
        rows[1]["at"] = iso(MID+21_000)
        rows[1]["source_id"] = "replacement"
        self.assertFalse(matches(rows))
        rows[1]["source_id"] = "A"
        # A sighting before midnight kept the original period in the evening.
        self.assertFalse(matches([dict(rows[1], at=iso(MID-1000))] + rows))

    def test_sighting_duration_is_independent_of_time_between_bursts(self):
        for name, rows, _, checks in cases():
            if name not in ("brief-limit", "one-more-second", "single-middle-vote", "stray-tail"):
                continue
            groups = periods(rows, HALL, MID, END, checks)
            pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
            patterns, _ = outing_evidence(rows, pairs, KEYS, str)
            pattern, = patterns
            self.assertEqual(pattern["prolonged"], name == "one-more-second")
            self.assertEqual(bool(pattern["inPassage"]), name == "single-middle-vote")
            self.assertEqual(bool(pattern["trail"]), name == "stray-tail")
            self.assertEqual(pattern["motion"][1][0], str(MID+450_000))

    def test_missing_coverage_and_photos(self):
        _, rows, _, checks = next(cases())
        for i, row in enumerate(rows):
            row["id"] = str(i)
        self.assertFalse(motion_pairs(rows, HALL, MID, END, None))
        checks["rooms"] = [dict(label=k) for k in KEYS]
        pairs = motion_pairs(rows, HALL, MID, END, checks)
        self.assertEqual(len(pairs), 1)
        groups = periods(rows, HALL, MID, END, checks)
        args = rows, groups, KEYS, checks, _clock(MID-120*MINUTE, END, timezone.utc)
        current, images = review(*args, available=lambda ids: ids)
        self.assertTrue(images)
        self.assertEqual(review(*args, available=lambda ids: set()), (current, {}))
        self.assertEqual(review(*args), (current, {}))
        # Only the supporting vote falls in the lost session.
        checks["gaps"] = [dict(index=2, start=MID+450500, end=MID+452000, reason=NEW_SESSION)]
        self.assertFalse(motion_pairs(rows, HALL, MID, END, checks))
