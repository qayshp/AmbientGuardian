"""Direction evidence from invented person box locations."""

import unittest
from experiments.direction_review import Point, crossing, point, sample, verdict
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
        self.assertIsNone(point(2000, .65, (0, .02, .26, .98)))
        self.assertIsNone(point(2000, .72, (.72, .02, 1, .99)))
        self.assertIsNotNone(point(2000, .55, (0, .27, .26, .86)))

    def test_order_before_interpretation(self):
        self.assertEqual(crossing([Point(5, .8, .8), Point(5, .7, .9), Point(1400, .1, .7)]),
                         "unclear")

    def test_invalid_side(self):
        with self.assertRaises(ValueError):
            verdict("left", "right", "unknown")
