"""Local controls for offline diagnostics. No model downloads or camera access."""
from pathlib import Path
import unittest

import cv2
import numpy as np

from experiments.detector_replay import Candidate, Replay, counts, nano_candidate, _yolox


class DetectorReplayTests(unittest.TestCase):
    def test_only_winning_class_and_highest_score_across_scales(self):
        heads = {}
        for cls, reg in (("792", "795"), ("814", "817"), ("836", "839")):
            heads[cls] = np.zeros((1, 3, 80))
            heads[reg] = np.zeros((1, 3, 32))
        heads["792"][0, 0, :2] = [.8, .9]
        heads["814"][0, 0, 0] = .4
        heads["836"][0, 2, 0] = .6
        # Uniform distribution has expectation 3.5 bins. Clip to the actual
        # portrait frame after removing the 104 columns of horizontal padding.
        best = nano_candidate(heads, 208, 416)
        self.assertEqual(best.score, .6)
        np.testing.assert_allclose(best.box, [0, 0, (79.5 + 112 - 104) / 208, 127.5 / 416])
        heads["814"][0, 0, 0] = heads["836"][0, 2, 0] = 0.
        self.assertEqual(nano_candidate(heads, 208, 416), Candidate(0.))

    def test_yolox_score_uses_objectness_and_unpadded_image(self):
        class Fake:
            def setInput(self, blob):
                self.input = blob

            def forward(self):
                a = np.zeros((1, 8400, 85))
                a[0, 0, 4:6] = [.1, .99]
                a[0, 6400 + 41, :6] = [.5, .5, 0., 0., .5, .8]
                return a

        net = Fake()
        item = _yolox(net, np.zeros((320, 640, 3), np.uint8))
        self.assertEqual(item.score, .4)
        np.testing.assert_allclose(item.box, [16 / 640, 16 / 320, 32 / 640, 32 / 320])
        self.assertEqual(net.input[0, 0, 320, 0], 114)

    def test_unknown_label_and_missing_result_are_never_negatives(self):
        positive = {"test": Candidate(.351)}
        boundary = {"test": Candidate(.35)}
        rows = [(True, positive), (False, positive), (True, boundary), (False, boundary),
                (None, positive), (False, {}), (True, {"test": None})]
        self.assertEqual(counts(rows, "test", .35), dict(hit=1, miss=1, false_alarm=1, clear=1, unknown=3))

    def test_real_public_votes_and_quality_gate(self):
        replay = Replay()
        for stem, visible in (("seated", True), ("walker", False), ("walker-user", True)):
            with self.subTest(stem=stem):
                raw = (Path(__file__).parent / "scenarios" / (stem + ".jpg")).read_bytes()
                result = replay.analyze(raw)
                self.assertEqual(set(result), {"NanoDet", "HOG"})
                item = result["NanoDet"]
                self.assertIs(item.score > .35, visible)
                if visible:
                    left, top, right, bottom = item.box
                    self.assertTrue(0 <= left < right <= 1 and 0 <= top < bottom <= 1)
        with self.assertRaisesRegex(ValueError, "low_contrast"):
            replay.analyze(cv2.imencode(".jpg", np.zeros((144, 144), np.uint8))[1].tobytes())
        with self.assertRaisesRegex(ValueError, "invalid_jpeg"):
            replay.analyze(b"invalid")

    def test_optional_weights_are_verified_before_loading(self):
        with self.assertRaisesRegex(ValueError, "Missing or invalid"):
            Replay(Path(__file__).parent / "scenarios")
