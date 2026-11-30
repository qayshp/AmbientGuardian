"""Reproduce the presence-only comparison on checked-in public scenes."""
import sys
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hub.detector import HogDetector
from hub.nanodet import NanoDetDetector


def jpeg(image):
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return encoded.tobytes()


def cases():
    scenes = ROOT / "tests" / "scenarios"
    for directory in (scenes, ROOT / "tests" / "fixtures"):
        for path in sorted(directory.glob("*.jpg")):
            yield path.stem, path.read_bytes()
    seated = cv2.imread(str(scenes / "seated.jpg"))
    yield "seated, quarter brightness", jpeg((seated * 0.25).astype(np.uint8))
    occluded = seated.copy()
    occluded[:220, 280:] = 80
    yield "seated, head and upper torso masked", jpeg(occluded)
    yield "flat black obstruction", jpeg(np.zeros_like(seated))
    room = cv2.imread(str(scenes / "walker.jpg"))
    # A photograph displayed in an otherwise empty scene is a known confound.
    room[45:195, 40:240] = cv2.resize(seated, (200, 150))
    yield "unoccupied scene with pictured person", jpeg(room)


if __name__ == "__main__":
    inputs = list(cases())
    for cls in (HogDetector, NanoDetDetector):
        start = perf_counter()
        detector = cls()
        print(f"{detector.name}: initialization {(perf_counter()-start)*1000:.1f} ms")
        for label, data in inputs:
            try:
                visible, score, times = detector.analyze(data)
                print(f"{label}: {visible}, score={score}, inference_ms={times['inference']:.1f}")
            except ValueError as error:
                print(f"{label}: unknown ({error})")
