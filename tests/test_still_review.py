"""No camera, network, private files or external models."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from hub import still_review as review


class StillReviewTests(unittest.TestCase):
    def test_independent_one_still_process_on_bundled_control(self):
        frame = (Path(__file__).parent / "fixtures" / "upright.jpg").read_bytes()
        with patch.dict("os.environ", {"AMBIENTGUARDIAN_REVIEW_MODELS": ""}):
            result = review.isolated(frame)
        self.assertEqual(result["status"], "ok")
        self.assertIsNone(result["yolox"])
        self.assertTrue(result["nano"]["found"])
        l, t, r, b = result["nano"]["box"]
        self.assertTrue(0 <= l < r <= 1 and 0 <= t < b <= 1)

    def test_missing_or_incorrect_model_never_gives_a_negative(self):
        frame = (Path(__file__).parent / "fixtures" / "chelsea.jpg").read_bytes()
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/review.YOLOX[1]).write_bytes(b"incorrect")
            result = review.analyze(frame, root)
            self.assertIsNone(result["yolox"])
            self.assertFalse(result["nano"]["found"])
            self.assertIsNone(result["nano"]["box"])
            with patch.object(review, "_second", side_effect=cv2.error()):
                self.assertIsNone(review.analyze(frame, root)["yolox"])
        flat = cv2.imencode(".jpg", np.full((280, 170), 20, np.uint8))[1].tobytes()
        self.assertEqual(review.analyze(flat), {"status": "low_contrast"})
        with patch("hub.still_review.subprocess.run") as spawn:
            with self.assertRaisesRegex(ValueError, "invalid_jpeg"):
                review.isolated(b"bad")
            spawn.assert_not_called()

    def test_busy_worker_does_not_queue_and_revoked_photos_have_no_result(self):
        for after in (None, b"replacement"):
            gate = review.StillReview()
            read = Mock(side_effect=[b"first", after])

            def delayed(jpeg):
                self.assertEqual(gate.inspect(read, "other"), {"status": "busy"})
                return {"status": "ok"}

            with patch("hub.still_review.isolated", side_effect=delayed):
                self.assertIsNone(gate.inspect(read, "key"))
                self.assertEqual(gate.inspect(read, "key"), {"status": "busy"})
                self.assertEqual(read.call_count, 2)

    def test_timeout_or_missing_still_does_not_change_record(self):
        gate = review.StillReview()
        with patch("hub.still_review.isolated", side_effect=subprocess.TimeoutExpired("worker", 7)) as run:
            self.assertIsNone(gate.inspect(lambda _: None, "gone"))
            run.assert_not_called()
            self.assertEqual(gate.inspect(lambda _: b"ok", "key"), {"status": "unavailable"})

    def test_threshold_is_strict_and_conflicting_votes_remain_separate(self):
        self.assertFalse(review._vote(review.Candidate(.35), .35)["found"])
        a = review.Candidate(.358, (.11, .2, .3, .7))
        b = review._vote(review.Candidate(.12), .30)
        with patch.object(review, "replay", return_value=(a, None)), patch.object(review, "_second", return_value=b):
            result = review.analyze(b"test", "control")
        self.assertTrue(result["nano"]["found"])
        self.assertFalse(result["yolox"]["found"])
        self.assertEqual(set(result), {"nano", "yolox", "status"})
