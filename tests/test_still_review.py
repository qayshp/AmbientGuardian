"""No camera, network, private files or external models."""
from contextlib import redirect_stdout
from io import StringIO
import json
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

    def test_batch_matches_diagnostic_boxes_with_one_forward_per_photo(self):
        files = sorted((Path(__file__).parent / "fixtures").glob("*.jpg"))
        files.extend(sorted((Path(__file__).parent / "scenarios").glob("*.jpg")))
        self.assertTrue(files)
        diagnostics = review.NanoDetDetector()
        candidate = review.NanoDetDetector()
        candidate.net = Mock(wraps=candidate.net)
        for f in files:
            with self.subTest(name=f.name):
                jpeg = f.read_bytes()
                expected, _ = review.replay(diagnostics, jpeg)
                candidate.net.forward.reset_mock()
                actual = review.position(candidate, jpeg)
                candidate.net.forward.assert_called_once()
                self.assertEqual(actual, expected)
        flat = cv2.imencode(".jpg", np.zeros((160, 140), np.uint8))[1].tobytes()
        candidate.net.forward.reset_mock()
        for invalid, why in ((flat, "low_contrast"), (b"broken", "invalid_jpeg")):
            with self.assertRaisesRegex(ValueError, why):
                review.position(candidate, invalid)
        candidate.net.forward.assert_not_called()

    def test_optional_worker_timeout_keeps_only_a_complete_first_vote(self):
        frame = (Path(__file__).parent / "fixtures" / "upright.jpg").read_bytes()
        for score, box in ((.358, (.1, .2, .3, .4)), (.35, None)):
            first = review._vote(review.Candidate(score, box), .35)
            stream = StringIO()
            with redirect_stdout(stream), patch.object(cv2, "setNumThreads"):
                review._before_second(first)
            checkpoint = stream.getvalue().replace("\n", "\r\n").encode()
            timeout = subprocess.TimeoutExpired("worker", 7, output=checkpoint + b'{"status":"ok","yo')
            with patch.object(subprocess, "run", side_effect=timeout) as spawn:
                read = Mock(return_value=frame)
                result = review.StillReview().inspect(read, "same")
                self.assertEqual(result, dict(status="ok", nano=first, yolox=None))
                self.assertEqual(read.call_count, 2)
                self.assertEqual(spawn.call_args.kwargs["timeout"], 7)
                changed = Mock(side_effect=[frame, None])
                self.assertIsNone(review.StillReview().inspect(changed, "withdrawn"))
            final = dict(status="ok", nano=first, yolox=review._vote(review.Candidate(.2), .30))
            done = checkpoint + json.dumps(final).encode() + b"\r\n"
            with patch.object(subprocess, "run", return_value=Mock(stdout=done)):
                self.assertEqual(review.isolated(frame), final)

    def test_no_result_before_a_complete_primary_line(self):
        for data in (None, b'', b'nano [0.6,null]', b'nano [0.6,\n', b'nano [false, null]\n',
                     b'nano [NaN, null]\n', b'nano [0.6,[1]]\n', b'nano [0.6,[0,0,2,1]]\n',
                     b'nano [0.4, false]\n', b'nano [0.6,["a",0,1,1]]\n', b'{"status":"ok"}\n'):
            with self.subTest(data=data):
                self.assertIsNone(review._primary(data))
        frame = (Path(__file__).parent / "fixtures" / "upright.jpg").read_bytes()
        timeout = subprocess.TimeoutExpired("worker", 7, output=b'nano [0.6,')
        with patch.object(subprocess, "run", side_effect=timeout):
            self.assertEqual(review.StillReview().inspect(lambda _: frame, "a"), {"status": "unavailable"})

    def test_second_only_starts_after_checkpoint_and_parallelism_is_bounded(self):
        first = review.Candidate(.36, (.1, .2, .3, .4))
        for cores in (None, 1, 3, 4, 16):
            stream = StringIO()

            def second(*args):
                self.assertTrue(review._primary(stream.getvalue().encode())["nano"]["found"])
                return None

            with (redirect_stdout(stream), patch.object(review, "NanoDetDetector"),
                  patch.object(review, "replay", return_value=(first, None)),
                  patch.object(review.os, "cpu_count", return_value=cores),
                  patch.object(cv2, "setNumThreads") as workers,
                  patch.object(review, "_second", side_effect=second)):
                review.analyze(b"sample", "model", primary_ready=review._before_second)
                if (cores or 1) >= 4:
                    workers.assert_called_once_with(2)
                else:
                    workers.assert_not_called()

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
