"""Independent scripts, including pairs observationally impossible to disambiguate."""
from copy import deepcopy
from datetime import timezone
import unittest

from experiments.passage_motion import END, HALL, MID, cases, compare
from hub.history import iso
from hub.night_checks import NEW_SESSION
from hub.outings import matched_pairs, motion_pairs, outing_evidence, periods, reconcile, review
from hub.passage import MINUTE
from hub.route_review import assess
from hub.story import _clock

KEYS = ("home", HALL, "other")
BASE_CHECKS = dict(rooms=[dict(label=k) for k in KEYS], gaps=[])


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

    def test_duration_boundary_reconciles_without_deleting_evidence(self):
        def m(sec, room=HALL, source="A"):
            return dict(at=iso(MID+sec*1000), room_id=room, source_id=source, type="motion_in_view")

        def p(sec, room=HALL, source="A"):
            return dict(m(sec, room, source), type="person_detected")

        def crossing(sec):
            return [m(sec), p(sec+1)]

        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        for end_sec, duration, accepted in ((570, 119_000, True), (571, 120_000, True), (572, 121_000, False)):
            with self.subTest(duration=duration):
                rows = sorted(crossing(20)+crossing(450)+[p(511), p(end_sec)], key=lambda e: e["at"])
                checks = dict(BASE_CHECKS, gaps=[])
                groups = periods(rows, HALL, MID, END, checks)
                edges = [g.sightings() for g in groups if g.sightings()]
                trips = assess(rows, KEYS, KEYS, checks, {}, clock, paired_edges=edges)
                decisions = [(clock(t["first"]), clock(t["last"]), t["status"]) for t in trips]
                self.assertEqual(bool(decisions), accepted)
                pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
                detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs,
                                   decisions=decisions, window=(MID, END))
                pattern, = detail["patterns"]
                self.assertEqual(pattern["ends"][1]["durationMs"], duration)
                self.assertEqual(pattern["ends"][1]["withinLimit"], accepted)
                rec = detail["reconciliation"]
                candidate, = rec["candidates"]
                self.assertTrue(candidate["moveAccepted"])
                if accepted:
                    self.assertEqual(candidate["status"], "matched")
                    self.assertEqual(candidate["decision"]["status"], "Review")
                    self.assertEqual(rec["totals"]["matched"], 1)
                else:
                    self.assertEqual(candidate["status"], "unmatched")
                    self.assertEqual(rec["totals"]["decisions"], 0)
                    reason, = candidate["reasons"]
                    self.assertEqual(reason["code"], "duration_rule")
                    self.assertEqual(reason["durationMs"], 121_000)
                    self.assertIn("121 seconds", reason["message"])
                    self.assertIn("120 seconds", reason["message"])

    def test_trailing_motion_and_later_isolated_person_differ_and_regrouping_keeps_pattern(self):
        def m(sec):
            return dict(at=iso(MID+sec*1000), room_id=HALL, source_id="A", type="motion_in_view")

        def p(sec):
            return dict(m(sec), type="person_detected")

        def crossing(sec):
            return [m(sec), p(sec+1)]

        two = crossing(20)+crossing(450)
        rows = sorted(two+[m(810)], key=lambda e: e["at"])
        checks = dict(BASE_CHECKS, gaps=[])
        groups = periods(rows, HALL, MID, END, checks)
        pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs, window=(MID, END))
        candidate, = detail["reconciliation"]["candidates"]
        self.assertEqual(candidate["trail"], "3:46 AM")
        self.assertFalse(candidate["regrouped"])
        self.assertEqual(len(detail["patterns"]), 1)
        self.assertEqual(len(pairs), 1)

        rows = sorted(two+[p(810)], key=lambda e: e["at"])
        groups = periods(rows, HALL, MID, END, checks)
        pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs, window=(MID, END))
        candidate, = detail["reconciliation"]["candidates"]
        self.assertTrue(candidate["regrouped"])
        self.assertIn("regrouped", [r["code"] for r in candidate["reasons"]])
        self.assertIn("original combined grouping", candidate["reasons"][0]["message"])
        self.assertEqual(len(detail["patterns"]), 1)
        self.assertEqual(len(pairs), 1)
        self.assertFalse(detail["items"][0]["paired"])
        self.assertEqual(motion_pairs(rows, HALL, MID, END, checks)[0].bursts[0][0][0], MID+20_000)

    def test_shared_group_conflicts_and_other_room_evidence_are_classified(self):
        def m(sec, room=HALL):
            return dict(at=iso(MID+sec*1000), room_id=room, source_id="A", type="motion_in_view")

        def p(sec, room=HALL):
            return dict(m(sec, room), type="person_detected")

        def crossing(sec):
            return [m(sec), p(sec+1)]

        rows = sorted(crossing(20)+crossing(450)+[p(5, "other"), p(250, "other"), p(500, "other"),
                       p(900), crossing(1170)[0], crossing(1170)[1], crossing(1600)[0], crossing(1600)[1]],
                      key=lambda e: e["at"])
        checks = dict(BASE_CHECKS, gaps=[])
        groups = periods(rows, HALL, MID, END, checks)
        pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(pairs), 2)
        self.assertEqual([key for key, _ in pairs], ["passage0", "passage0"])
        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        decisions = [(clock(MID+21_000), clock(MID+451_000), "Review"),
                     (clock(MID+1_171_000), clock(MID+1_601_000), "Review")]
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs,
                           decisions=decisions, window=(MID, END))
        first, second = detail["patterns"]
        self.assertEqual(first["evidence"]["counts"], dict(before=1, within=1, after=1))
        self.assertEqual([e["time"] for e in first["evidence"]["within"]], [clock(MID+250_000)])
        self.assertEqual([e["time"] for e in first["evidence"]["before"]], [clock(MID+5_000)])
        self.assertEqual([e["time"] for e in first["evidence"]["after"]], [clock(MID+500_000)])
        self.assertTrue(first["evidence"]["within"][0]["inPause"])
        self.assertFalse(first["evidence"]["after"][0]["inPause"])
        rec = detail["reconciliation"]
        self.assertEqual(rec["totals"]["candidates"], 2)
        self.assertEqual(rec["totals"]["decisions"], 2)
        self.assertEqual(rec["totals"]["matched"], 2)
        self.assertEqual(rec["totals"]["unmatchedCandidates"], 0)
        self.assertEqual(rec["totals"]["decisionsWithoutCandidate"], 0)
        self.assertTrue(all(c["patternKey"] == "passage0" for c in rec["candidates"]))
        self.assertTrue(all(c["status"] == "matched" for c in rec["candidates"]))
        self.assertEqual(len(detail["items"]), 1)
        self.assertEqual(second["sightings"], [clock(MID+1_171_000), clock(MID+1_601_000)])

    def test_original_decision_without_motion_match_and_missing_checks_are_explained(self):
        def m(sec, room=HALL):
            return dict(at=iso(MID+sec*1000), room_id=room, source_id="A", type="motion_in_view")

        def p(sec, room=HALL):
            return dict(m(sec, room), type="person_detected")

        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        rows = sorted([m(20), p(21), p(450), p(15, "home"), p(480, "home"),
                       dict(m(10), type="view_brighter"), dict(m(460), type="view_darker")],
                      key=lambda e: e["at"])
        checks = dict(BASE_CHECKS, gaps=[])
        groups = periods(rows, HALL, MID, END, checks)
        trips = assess(rows, KEYS, KEYS, checks, {}, clock)
        self.assertEqual([t["status"] for t in trips], ["Unresolved"])
        decisions = [(clock(t["first"]), clock(t["last"]), t["status"]) for t in trips]
        rec = reconcile(rows, groups, KEYS, checks, clock, decisions=decisions, window=(MID, END))
        self.assertEqual(rec["totals"]["candidates"], 0)
        self.assertEqual(rec["totals"]["decisionsWithoutCandidate"], 1)
        decision, = rec["decisions"]
        self.assertEqual(decision["reasons"][0]["code"], "one_sided_motion")

        for name in ("session", "missing"):
            _, rows, _, ck = next(case for case in cases() if case[0] == name)
            checks = dict(BASE_CHECKS, gaps=ck["gaps"])
            groups = periods(rows, HALL, MID, END, checks)
            rec = reconcile(rows, groups, KEYS, checks, clock, window=(MID, END))
            candidate, = rec["candidates"]
            self.assertFalse(candidate["moveAccepted"])
            self.assertEqual(candidate["reasons"][0]["code"], "interrupted")
            self.assertEqual(rec["totals"]["unmatchedCandidates"], 1)

        unavailable = reconcile(rows, groups, KEYS, None, clock,
                                decisions=[(clock(MID+21_000), clock(MID+451_000), "Review")],
                                window=(MID, END))
        self.assertFalse(unavailable["available"])
        self.assertEqual(unavailable["totals"]["decisionsWithoutCandidate"], 1)
        self.assertEqual(unavailable["decisions"][0]["reasons"][0]["code"], "unavailable")

    def test_ambiguous_displayed_minutes_do_not_guess_an_exact_pair(self):
        _, rows, _, checks = next(cases())
        rows = sorted(rows, key=lambda e: e["at"])
        checks = dict(BASE_CHECKS, gaps=[])
        groups = periods(rows, HALL, MID, END, checks)
        pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        label = (clock(MID+21_000), clock(MID+451_000))
        decisions = [(label[0], label[1], "Review"), (label[0], label[1], "Unresolved")]
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs,
                           decisions=decisions, window=(MID, END))
        rec = detail["reconciliation"]
        self.assertEqual(rec["totals"]["matched"], 0)
        self.assertEqual(rec["totals"]["ambiguous"], 1)
        self.assertEqual(rec["candidates"][0]["status"], "ambiguous")
        self.assertTrue(all(d["candidateIndex"] is None for d in rec["decisions"]))

    def test_motion_pause_and_inclusive_inner_sighting_interval_are_separate(self):
        def m(sec):
            return dict(at=iso(MID+sec*1000), room_id=HALL, source_id="A", type="motion_in_view")

        def p(sec):
            return dict(m(sec), type="person_detected")

        rows = sorted([m(20), p(60), m(450), p(410)], key=lambda e: e["at"])
        checks = dict(BASE_CHECKS, gaps=[])
        groups = periods(rows, HALL, MID, END, checks)
        pairs = matched_pairs(rows, HALL, MID, END, checks, groups)
        clock = _clock(MID-120*MINUTE, END, timezone.utc)
        detail, _ = review(rows, groups, KEYS, checks, clock, pairs=pairs, window=(MID, END))
        pattern, = detail["patterns"]
        self.assertEqual(pattern["pause"]["durationMs"], 430_000)
        self.assertEqual(pattern["interval"]["durationMs"], 350_000)
        self.assertEqual(pattern["sightings"], [clock(MID+60_000), clock(MID+410_000)])
        self.assertEqual(pattern["pause"]["start"], clock(MID+20_000))
        self.assertEqual(pattern["interval"]["start"], clock(MID+60_000))
