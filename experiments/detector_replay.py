"""Offline person-candidate diagnostics. The command only reads public fixtures."""

import argparse
from pathlib import Path

import cv2

from experiments.pose.estimator import NamedPersonDetector
from experiments.pose.models import ASSETS, DEFAULT_DIR, install, verified
from hub.detector import HogDetector
from hub.nanodet import NanoDetDetector
from hub.still_review import Candidate, YOLOX, _yolox, nano_candidate, replay

EXTRAS = (ASSETS[0], YOLOX)
THRESHOLDS = {
    "NanoDet": (.25, .30, .35, .38, .40, .45, .50),
    "YOLOX": (.20, .25, .30, .35, .40, .50, .60),
    "MediaPipe": (.30, .50, .70),
    "HOG": (0.,),
}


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
        best, image = replay(self.nano, jpeg)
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
