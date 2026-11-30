"""Reproduce the presence-only comparison on checked-in public scenes."""
import argparse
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
    yield "unoccupied walker scene, quarter brightness", jpeg((room * 0.25).astype(np.uint8))
    lit = room.copy()
    lit[:, :room.shape[1] // 2] = cv2.convertScaleAbs(lit[:, :room.shape[1] // 2], alpha=1.3, beta=30)
    yield "unoccupied walker scene, left side brightened", jpeg(lit)
    y, x = np.indices((240, 320))
    weave = (70 + 22 * ((x // 3) % 2) + 26 * ((y // 4) % 2)).astype(np.uint8)
    yield "synthetic patterned camera cover", jpeg(weave)
    # A photograph displayed in an otherwise empty scene is a known confound.
    room[45:195, 40:240] = cv2.resize(seated, (200, 150))
    yield "unoccupied scene with pictured person", jpeg(room)
    room[45:285, 40:360] = cv2.resize(seated, (320, 240))
    yield "unoccupied scene, larger 320x240 inset", jpeg(room)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markdown", action="store_true", help="print a per-scene table suitable for a CI job summary")
    args = parser.parse_args()
    inputs = list(cases())
    results = {label: [] for label, _ in inputs}
    for cls in (HogDetector, NanoDetDetector):
        start = perf_counter()
        detector = cls()
        if not args.markdown:
            print(f"{detector.name}: initialization {(perf_counter()-start)*1000:.1f} ms")
        for label, data in inputs:
            try:
                visible, score, times = detector.analyze(data)
                results[label].append("Detected" if visible else "No detection")
                if not args.markdown:
                    print(f"{label}: {visible}, score={score}, inference_ms={times['inference']:.1f}")
            except ValueError as error:
                results[label].append(f"Unknown ({error})")
                if not args.markdown:
                    print(f"{label}: unknown ({error})")
    if args.markdown:
        print("## Presence results on public photos and synthetic variants\n")
        print("| Scene | HOG baseline | NanoDet |")
        print("| --- | --- | --- |")
        for label, (hog, nanodet) in results.items():
            print(f"| {label} | {hog} | {nanodet} |")
