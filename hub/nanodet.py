"""CPU-only person visibility from the bundled OpenCV Zoo NanoDet model."""
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from hub.detector import configure_cpu, jpeg_dimensions, low_contrast


class NanoDetDetector:
    name = "nanodet-plus-416-opencv-cpu"
    model_file = Path(__file__).parent / "models" / "object_detection_nanodet_2022nov.onnx"
    digest = "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186"
    # Person is COCO class 0. These are the pinned graph's three classification heads.
    heads = ("792", "814", "836")
    mean = np.array([103.53, 116.28, 123.675], dtype=np.float32)
    std = np.array([57.375, 57.12, 58.395], dtype=np.float32)

    def __init__(self):
        configure_cpu()
        if sha256(self.model_file.read_bytes()).hexdigest() != self.digest:
            raise ValueError("model_digest_mismatch")
        self.net = cv2.dnn.readNetFromONNX(str(self.model_file))
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

    def prepare(self, jpeg):
        """Set the validated network input shared by live and still inference."""
        jpeg_dimensions(jpeg)
        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("decode_failed")
        decoded = perf_counter()
        if low_contrast(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)):
            raise ValueError("low_contrast")
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        scale = 416 / max(height, width)
        size = (max(1, int(width * scale)), max(1, int(height * scale)))
        resized = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        canvas = np.zeros((416, 416, 3), dtype=np.uint8)
        left, top = (416 - size[0]) // 2, (416 - size[1]) // 2
        canvas[top:top + size[1], left:left + size[0]] = resized
        # Normalize the float32 RGB planes in place, including the padding.
        blob = cv2.dnn.blobFromImage(canvas)
        blob -= self.mean[:, None, None]
        blob /= self.std[:, None, None]
        self.net.setInput(blob)
        return frame, decoded, perf_counter()

    def analyze(self, jpeg):
        start = perf_counter()
        _, decoded, prepared = self.prepare(jpeg)

        # Visibility only. Omit box regression, tracking, identities and person counting.
        # Require person to win its anchor's class vote before considering its score.
        score = 0.0
        for head in self.net.forward(self.heads):
            classes = head.reshape(-1, 80)
            people = classes[:, 0][classes.argmax(axis=1) == 0]
            if people.size:
                score = max(score, float(people.max()))
        finished = perf_counter()
        present = score > 0.35
        return present, score if present else None, {
            "decode": (decoded - start) * 1000,
            "preprocess": (prepared - decoded) * 1000,
            "inference": (finished - prepared) * 1000,
        }
