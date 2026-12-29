"""Offline person-candidate diagnostics. The command only reads public fixtures."""

import argparse
from dataclasses import dataclass
from math import isclose
from pathlib import Path

import cv2
import numpy as np

from experiments.pose.estimator import NamedPersonDetector
from experiments.pose.models import ASSETS, DEFAULT_DIR, install, verified
from hub.detector import HogDetector
from hub.nanodet import NanoDetDetector

YOLOX = ("object_detection_yolox", "object_detection_yolox_2022nov.onnx", 35858002,
         "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063")
EXTRAS = (ASSETS[0], YOLOX)
THRESHOLDS = {
    "NanoDet": (.25, .30, .35, .38, .40, .45, .50),
    "YOLOX": (.20, .25, .30, .35, .40, .50, .60),
    "MediaPipe": (.30, .50, .70),
    "HOG": (0.,),
}


@dataclass(frozen=True)
class Candidate:
    score: float
    # Left, top, right and bottom as fractions of the decoded frame.
    box: tuple[float, ...] | None = None


def _person(classes):
    """Match the hub's winning-class rule before thresholding or suppression."""
    scores = np.where(classes.argmax(axis=1) == 0, classes[:, 0], 0)
    index = int(scores.argmax())
    return float(scores[index]), index


def _box(edges, wh):
    return tuple(float(v) for v in np.clip(edges / np.tile(wh, 2), 0, 1))


def nano_candidate(outputs, width, height):
    """Decode only the winning anchor of the exact model that produced the vote."""
    scale = 416 / max(width, height)
    wh = np.maximum(1, (np.array([width, height]) * scale).astype(int))
    padding = (416 - wh) // 2
    best = Candidate(0.)
    for step, name, boxes in zip((8, 16, 32), NanoDetDetector.heads, ("795", "817", "839"), strict=True):
        score, index = _person(outputs[name][0])
        if score <= best.score:
            continue
        y, x = divmod(index, 416 // step)
        center = np.array([x, y]) * step + (step - 1) / 2 - padding
        # Each of four distances is a discrete distribution over eight bins.
        logits = outputs[boxes][0, index].astype(np.float64).reshape(4, 8)
        weights = np.exp(logits - logits.max(axis=1, keepdims=True))
        distance = (weights / weights.sum(axis=1, keepdims=True)) @ np.arange(8) * step
        edges = np.tile(center, 2) + distance * [-1, -1, 1, 1]
        best = Candidate(score, _box(edges, wh))
    return best


def _yolox(net, image):
    """OpenCV Zoo 640-pixel RGB input, top left aligned with constant padding."""
    height, width = image.shape[:2]
    ratio = 640 / max(width, height)
    w, h = max(1, int(width * ratio)), max(1, int(height * ratio))
    canvas = np.full((640, 640, 3), 114, np.float32)
    canvas[:h, :w] = cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), (w, h))
    net.setInput(cv2.dnn.blobFromImage(canvas))
    anchors = net.forward()[0]
    if anchors.shape != (8400, 85):
        raise RuntimeError("Unexpected YOLOX output")
    score, index = _person(anchors[:, 4:5] * anchors[:, 5:])
    if not score:
        return Candidate(0.)
    row = anchors[index]
    for step in (8, 16, 32):
        side = 640 // step
        if index < side * side:
            break
        index -= side * side
    center = (row[:2] + [index % side, index // side]) * step
    radius = np.exp(row[2:4]) * step / 2
    return Candidate(score, _box(np.r_[center - radius, center + radius], (w, h)))


class Replay:
    """One CPU worker. No camera, archive, file output or network access."""

    def __init__(self, models=None):
        self.nano = NanoDetDetector()
        self.hog = HogDetector()
        self.extra = models is not None
        if self.extra:
            for _, name, size, digest in EXTRAS:
                if not verified(Path(models) / name, size, digest):
                    raise ValueError(f"Missing or invalid {name}")
            self.media = NamedPersonDetector(str(Path(models) / ASSETS[0][1]), scoreThreshold=.001)
            self.yolo = cv2.dnn.readNetFromONNX(str(Path(models) / YOLOX[1]))

    def analyze(self, jpeg):
        # Use the real validator, contrast gate, letterbox and normalization.
        # Reuse the exact input. The diagnostic second pass also requests boxes.
        visible, original, _ = self.nano.analyze(jpeg)
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        net = self.nano.net
        names = net.getUnconnectedOutLayersNames()
        best = nano_candidate(dict(zip(names, net.forward(names), strict=True)), *image.shape[1::-1])
        if (best.score > .35) != visible or (visible and not isclose(best.score, original, abs_tol=1e-5)):
            raise RuntimeError("Replay differs from the pinned hub detector")
        out = {"NanoDet": best}
        try:
            found, margin, _ = self.hog.analyze(jpeg)
            out["HOG"] = Candidate(margin if found else 0.)
        except ValueError:
            out["HOG"] = None
        if self.extra:
            out["YOLOX"] = _yolox(self.yolo, image)
            proposals = self.media.infer(image)
            out["MediaPipe"] = Candidate(float(proposals[:, -1].max()) if len(proposals) else 0.)
        return out


def counts(rows, name, threshold):
    """A frame-level vote is distinct from placing a box on the correct object."""
    totals = dict(hit=0, miss=0, false_alarm=0, clear=0, unknown=0)
    for visible, results in rows:
        candidate = results.get(name)
        if type(visible) is not bool or candidate is None:
            totals["unknown"] += 1
        elif candidate.score > threshold:
            totals["hit" if visible else "false_alarm"] += 1
        else:
            totals["miss" if visible else "clear"] += 1
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, help="Use verified optional weights in this folder")
    parser.add_argument("--prepare", action="store_true", help="Download and check optional weights, then exit")
    parser.add_argument("--boxes", action="store_true", help="Print candidates on the public controls")
    args = parser.parse_args()
    if args.prepare:
        install(args.models or DEFAULT_DIR, assets=EXTRAS)
        return
    replay = Replay(args.models)
    tests = Path(__file__).resolve().parents[1] / "tests"
    controls = (("scenarios/seated", True), ("scenarios/away", True),
                ("scenarios/walker", False), ("scenarios/walker-user", True),
                ("fixtures/walk", True), ("fixtures/walk2", True), ("fixtures/chelsea", False))
    rows = []
    for path, label in controls:
        result = replay.analyze((tests / (path + ".jpg")).read_bytes())
        rows.append((label, result))
        if args.boxes:
            for name, item in result.items():
                if item is not None:
                    print(path, name, f"{item.score:.4f}", tuple(round(x, 3) for x in item.box or ()))
    print("model      threshold  hit miss false_alarm clear unknown")
    for name, thresholds in THRESHOLDS.items():
        if name in rows[0][1]:
            for t in thresholds:
                print(f"{name:10s} >{t:.2f}", *counts(rows, name, t).values(), sep="  ")


if __name__ == "__main__":
    main()
