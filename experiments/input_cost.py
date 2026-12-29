"""Local comparison of NanoDet CPU input costs. Run from a checkout root.

Use the same script as stdin from each checkout for a before/after comparison.
Only the pinned model, public fixtures and an invented flat frame are read.
"""
from pathlib import Path
import platform
from statistics import median
from time import perf_counter
import tracemalloc

import cv2
import numpy as np

from hub.nanodet import NanoDetDetector


def measure(detector, data, dark=False):
    def run():
        try:
            found, score, stages = detector.analyze(data)
        except ValueError as exc:
            if not dark or str(exc) != "low_contrast":
                raise
            return "low_contrast", None
        if dark:
            raise AssertionError("Flat frame accepted")
        return (found, score), stages["preprocess"]

    expected, _ = run()
    tracemalloc.start()
    try:
        run()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    costs, stages = [], []
    for _ in range(15):
        start = perf_counter()
        actual, stage = run()
        costs.append(1000 * (perf_counter() - start))
        if actual != expected:
            raise AssertionError("Unexpected decision or score change")
        if stage is not None:
            stages.append(stage)
    return dict(result=expected, total_ms=round(median(costs), 3),
                prepare_ms=round(median(stages), 3) if stages else None, traced_peak_bytes=peak)


def main():
    print(platform.machine(), platform.python_version(), cv2.__version__, np.__version__)
    detector = NanoDetDetector()
    ok, data = cv2.imencode(".jpg", np.full((720, 1280), 12, np.uint8))
    if not ok:
        raise ValueError("Failed to encode test frame")
    print("flat-720p", measure(detector, data.tobytes(), dark=True))
    photos = {"fixtures": ("aldrin", "astronaut", "camera", "chelsea", "upright", "walk", "walk2"),
              "scenarios": ("away", "seated", "walker", "walker-user")}
    for folder, names in photos.items():
        for name in names:
            data = (Path("tests") / folder / (name + ".jpg")).read_bytes()
            print(name, measure(detector, data))


if __name__ == "__main__":
    main()
