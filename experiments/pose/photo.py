"""Inspect an existing JPEG locally. Print coarse pose and presence evidence."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from hub.detector import MAX_FRAME, jpeg_dimensions
from hub.nanodet import NanoDetDetector

from .estimator import LocalPose
from .models import DEFAULT_DIR
from .tiles import ANGLES, analyze_tiles


def summary(row):
    score = row["pose_score"]
    sides = {}
    for side, evidence in row["sides"].items():
        accepted = [
            name
            for name, p in evidence["landmarks"].items()
            if p["passes_point_gate"] and score is not None and score >= 0.8
        ]
        sides[side] = {
            "accepted_joints": accepted,
            "angles": {
                name: round(evidence[name], 1)
                for name in ANGLES
                if name in evidence and accepted
            },
        }
    return {
        "classification": row["classification"],
        "reason": row["reason"],
        "roi_count": row["roi_count"],
        "pose_score": score,
        "sides": sides,
    }


def analyze_photo(jpeg, pose, detector, with_tiles=False):
    jpeg_dimensions(jpeg)
    frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("JPEG could not be decoded.")
    try:
        person, person_score, _ = detector.analyze(jpeg)
    except (ValueError, RuntimeError, cv2.error):
        person, person_score = None, None
    whole = pose.analyze(jpeg)
    out = {
        "width": frame.shape[1],
        "height": frame.shape[0],
        "whole": {
            "person_visible": person,
            "person_score": person_score,
            **summary(whole),
        },
    }
    if with_tiles:
        row, visible, score, stats = analyze_tiles(frame, detector, pose, whole)
        out["tiles"] = {
            "any_person_detection": visible,
            "max_person_score": score,
            **summary(row),
            **stats,
        }
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jpeg", type=Path)
    parser.add_argument("--models", type=Path, default=DEFAULT_DIR)
    parser.add_argument(
        "--tiles",
        action="store_true",
        help="Also examine overlapping crops on one image.",
    )
    args = parser.parse_args()
    try:
        with args.jpeg.open("rb") as stream:
            data = stream.read(MAX_FRAME + 1)
        result = analyze_photo(
            data, LocalPose(args.models), NanoDetDetector(), args.tiles
        )
        print(json.dumps(result, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
