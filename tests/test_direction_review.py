"""Direction evidence from invented person box locations."""

import unittest
from hub.direction import Plan, Point, crossing, point, result, sample, supported_approach, verdict
from hub.retention import PHOTO_MS
from experiments.direction_cases import run


class DirectionCases(unittest.TestCase):
    def test_scripts(self):
        self.assertEqual(sum(run().values()), 15)

    def test_reject_fragment_invalid_and_threshold_votes(self):
        for vote, box in [(.35, (.1, .05, .8, .85)), (.9, None), (.98, (0, .05, .07, .56)),
                          (.9, (.1, .1, .6, .2)), (.9, (-.2, 0, .5, .9)),
                          (.9, (0, .5, .2, float("nan")))]:
            self.assertIsNone(point(2000, vote, box))

    def test_sample_limits_and_order(self):
        for n in range(2, 200):
            hits = sample(list(range(n)))
            self.assertEqual(hits, sorted(set(hits)))
            self.assertEqual(len(hits), min(n, 8))
            self.assertEqual(hits[:2], [0, 1])
            self.assertEqual(hits[-2:], [n-2, n-1])

    def test_time_order_confidence_and_jitter(self):
        for t in (-1, 0, 999, 90001):
            self.assertEqual(crossing([Point(0, .84, .9), Point(t, .21, .79)]), "unclear")
        self.assertEqual(crossing([Point(0, .75, .45), Point(2200, .25, .42)]), "unclear")
        self.assertEqual(crossing([None, Point(0, .69, .69), None, Point(90000, .2, .49)]), "left")
        self.assertEqual(crossing([Point(0, .4, .76), Point(2100, .6, .9)]), "unclear")

    def test_clipped_sliver_cannot_invent_return_in_a_close_up(self):
        left = point(2000, .65, (0, .02, .26, .98))
        right = point(2000, .72, (.72, .02, 1, .99))
        self.assertTrue(left.sliver and right.sliver)
        self.assertEqual(crossing([Point(0, .8, .8), left]), "unclear")
        self.assertIsNotNone(point(2000, .55, (0, .27, .26, .86)))

    def test_order_before_interpretation(self):
        self.assertEqual(crossing([Point(5, .8, .8), Point(5, .7, .9), Point(1400, .1, .7)]),
                         "unclear")

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            verdict("left", "right", "unknown")


class DirectionWorkflow(unittest.TestCase):
    def setUp(self):
        self.plan = Plan("b"*32, 0, tuple(dict(id=str(i), expiresAt=PHOTO_MS + 2000*i)
                                        for i in range(8)), 4)

    def decide(self, values, side="left"):
        def vote(x):
            if x is None:
                return None
            if x == "crop":
                return dict(score=.7, box=[.75, 0., 1., .99])
            return dict(score=.7, box=[x-.09, .10, x+.09, .92])
        return result(self.plan, [vote(x) for x in values], side)["outcome"]

    def test_only_toward_motion_qualifies_and_limited_stays_separate(self):
        toward = [.82, .62, .32, .20]
        back = toward[::-1]
        partial = ["crop", .45, .3, .25]
        empty = [None]*4
        for a, b, mark in [(toward, back, "both"), (toward, empty, "toward"),
                            (partial, back, "limited"), (partial, partial, "conflict"),
                            (back, toward, "conflict"), (empty, back, "return"),
                            (["crop", .24, None, None], empty, "unclear"),
                            (["crop", .5, .6, .6], empty, "unclear"),
                            (empty, empty, "unclear")]:
            self.assertEqual(self.decide(a+b), mark, (a, b))
        self.assertEqual(self.decide(back+toward, "right"), "both")

    def test_extra_support_needs_order_and_cannot_bridge_a_long_gap(self):
        points = [Point(0, .8, .4), Point(1500, .45, .39), Point(7000, .2, .41)]
        self.assertTrue(supported_approach(points, "left"))
        self.assertFalse(supported_approach(points, "right"))
        self.assertFalse(supported_approach(points[::-1], "left"))
        self.assertFalse(supported_approach(points[:2]+[Point(99000, .2, .7)], "left"))
        self.assertFalse(supported_approach(points[:2]+[Point(1600, .2, .7)], "left"))
        self.assertFalse(supported_approach([points[0], points[1], Point(7000, .2, .7, True)], "left"))

    def test_revoked_changed_missing_and_busy_never_release_evidence(self):
        from unittest.mock import Mock, patch
        from hub import still_review as sr
        with patch.object(sr, "positions", return_value=[None]*8) as infer:
            gate = sr.StillReview()
            with gate._lock:
                self.assertEqual(gate.directions(lambda: self.plan, lambda _: b"x", "left"),
                                 {"status": "busy"})
            self.assertIsNone(gate.directions(lambda: None, lambda _: b"x", "left"))
            self.assertIsNone(gate.directions(lambda: self.plan, lambda _: None, "left"))
            infer.assert_not_called()
            self.assertIsNone(gate.directions(Mock(side_effect=[self.plan, None]), lambda _: b"x", "left"))
            read = Mock(side_effect=[b"x"]*8 + [b"y"])
            self.assertIsNone(sr.StillReview().directions(lambda: self.plan, read, "left"))
            infer.side_effect = OSError()
            self.assertEqual(sr.StillReview().directions(lambda: self.plan, lambda _: b"x", "left"),
                             {"status": "unavailable"})

    def test_public_image_worker_deduplicates_and_rejects_oversize(self):
        from pathlib import Path
        from hub import still_review as sr
        photo = (Path(__file__).parent/"fixtures"/"upright.jpg").read_bytes()
        votes = sr.positions([photo, photo])
        self.assertTrue(votes[0]["found"])
        self.assertIsNone(votes[1])
        for payload in ([], [photo]*17, [b"x"*(1024*1024)]*9, [b"broken"]):
            with self.assertRaises(ValueError):
                sr.positions(payload)
