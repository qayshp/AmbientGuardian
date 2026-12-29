"""Numerical compatibility checks for the CPU preprocessing path."""
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import numpy as np

from hub.detector import low_contrast
from hub.nanodet import NanoDetDetector


class DetectorInputTests(TestCase):
    def test_strict_gate_near_equality(self):
        # 117 pixels of each value. Some OpenCV builds report
        # 1.999999999998181 for this exact standard deviation of 2.
        equal = np.full((3, 78), 246, np.uint8)
        equal[:, ::2] = 250
        self.assertEqual(equal.std(), 2.0)
        self.assertFalse(low_contrast(equal))
        for delta in (-1, 1):
            edge = equal.copy()
            edge[0, 0] = 250 + delta
            self.assertEqual(low_contrast(edge), delta < 0)
        with patch("hub.detector.cv2.meanStdDev", return_value=(None, np.array([[2.0 - 1e-11]]))):
            self.assertFalse(low_contrast(equal))

    def test_matches_original_gate_across_sizes_and_brightness(self):
        rng = np.random.default_rng(123)
        for shape in ((1, 1), (31, 15), (480, 640), (720, 1280), (1080, 1920)):
            for start, stop in ((0, 1), (0, 6), (30, 37), (245, 256), (0, 256)):
                with self.subTest(shape=shape, start=start, stop=stop):
                    gray = rng.integers(start, stop, shape, dtype=np.uint8)
                    self.assertEqual(low_contrast(gray), gray.std() < 2.0)

    def test_rgb_model_input_matches_original_bytes_including_padding(self):
        detector = NanoDetDetector.__new__(NanoDetDetector)
        detector.net = Mock()
        detector.net.forward.return_value = ()
        rng = np.random.default_rng(456)
        for h, w in ((201, 175), (720, 1280), (416, 416)):
            with self.subTest(size=(h, w)):
                ok, encoded = cv2.imencode(".jpg", rng.integers(0, 256, (h, w, 3), np.uint8))
                self.assertTrue(ok)
                detector.analyze(encoded.tobytes())
                actual = detector.net.setInput.call_args.args[0]
                image = cv2.cvtColor(cv2.imdecode(encoded, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
                scale = 416 / max(w, h)
                width, height = int(w * scale), int(h * scale)
                left, top = (416 - width) // 2, (416 - height) // 2
                canvas = np.zeros((416, 416, 3), np.uint8)
                canvas[top:top+height, left:left+width] = cv2.resize(
                    image, (width, height), interpolation=cv2.INTER_AREA)
                expected = cv2.dnn.blobFromImage((canvas.astype(np.float32) - detector.mean) / detector.std)
                self.assertEqual((actual.shape, actual.dtype), (expected.shape, expected.dtype))
                self.assertTrue(np.array_equal(actual.view(np.uint32), expected.view(np.uint32)))
