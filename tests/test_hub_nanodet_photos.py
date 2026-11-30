"""Offline CPU inference through the same camera observation path used by GuardianHub."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from hub.core import Camera
from hub.fixture import fixture_node
from hub.guardianhub import detector_for


SCENES = Path(__file__).resolve().parent / "scenarios"


class NanoDetPhotoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.detector = detector_for("nanodet")

    def test_quiet_seated_person_empty_walker_and_walker_user(self):
        # Frozen subject matter is valid when the source produces a new frame.
        cases = (("seated", True), ("seated", True), ("walker", False), ("walker-user", True))
        with patch("hub.fixture.FIXTURES", SCENES), fixture_node(
                [name for name, _ in cases], motion_at=lambda _: False) as source:
            camera = Camera("public-photos", *source, self.detector)
            for sequence, (name, expected) in enumerate(cases, start=1):
                with self.subTest(photo=name, sequence=sequence):
                    row = camera.sample()
                    self.assertEqual(row["sequence"], sequence)
                    self.assertEqual(row["health"], "ok", row["error"])
                    self.assertEqual(row["freshness"], "fresh")
                    self.assertIs(row["motion"], False)
                    self.assertIs(row["person_visible"], expected)
                    if expected:
                        self.assertGreater(row["score"], 0.35)
                    else:
                        self.assertIsNone(row["score"])
                    self.assertIsNone(row["posture"])

    def test_fresh_covered_frame_clears_positive_then_recovers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "seated.jpg").write_bytes((SCENES / "seated.jpg").read_bytes())
            ok, jpeg = cv2.imencode(".jpg", np.full((120, 160), 12, dtype=np.uint8))
            self.assertTrue(ok)
            (path / "covered.jpg").write_bytes(jpeg.tobytes())
            with patch("hub.fixture.FIXTURES", path), fixture_node(("seated", "covered", "seated")) as source:
                camera = Camera("cover-test", *source, self.detector)
                before, covered, recovered = (camera.sample() for _ in range(3))
        self.assertIs(before["person_visible"], True)
        self.assertEqual(covered["health"], "unusable_frame")
        self.assertEqual(covered["error"], "low_contrast")
        self.assertEqual(covered["freshness"], "fresh")
        self.assertIsNone(covered["person_visible"])
        self.assertIsNone(covered["score"])
        self.assertEqual(recovered["health"], "ok")
        self.assertEqual(recovered["freshness"], "fresh")
        self.assertIs(recovered["person_visible"], True)
