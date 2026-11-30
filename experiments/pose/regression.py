"""Run the pose smoke test on public repository photographs and synthetic controls."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import cv2
import numpy as np

from hub.nanodet import NanoDetDetector

from .estimator import LocalPose
from .models import DEFAULT_DIR
from .photo import analyze_photo
from .tiles import grid

FIXTURES = Path(__file__).resolve().parents[2] / "tests"
CASES = (
    ("scenarios/seated.jpg", "sitting-compatible"),
    ("fixtures/upright.jpg", "standing-compatible"),
    ("fixtures/astronaut.jpg", "inconclusive"),
    ("scenarios/walker-user.jpg", "inconclusive"),
    ("fixtures/walk.jpg", "inconclusive"),
)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def synthetic_scene(placements):
    canvas = np.full((720, 1280, 3), 124, np.uint8)
    for photo, width, center_x in placements:
        height = round(width * photo.shape[0] / photo.shape[1])
        x, y = center_x - width // 2, 360 - height // 2
        canvas[y : y + height, x : x + width] = cv2.resize(
            photo, (width, height), interpolation=cv2.INTER_AREA
        )
    ok, jpeg = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 90])
    require(ok, "Could not create in-memory public control.")
    return jpeg.tobytes()


def table_row(stream, name, whole, tiles=None):
    if stream is None:
        return
    result = tiles if tiles is not None else whole
    detection = {True: "yes", False: "no", None: "unavailable"}[whole["person_visible"]]
    positive = (
        f"{tiles['person_positive_tiles']}/{tiles['person_evaluable_tiles']}"
        if tiles
        else "—"
    )
    joints = [
        ", ".join(result["sides"].get(side, {}).get("accepted_joints", [])) or "—"
        for side in ("left", "right")
    ]
    tile_label = tiles["classification"] if tiles else "—"
    stream.write(
        f"| {name} | {detection} | {positive} | {whole['classification']} | "
        f"{tile_label} | {joints[0]} | {joints[1]} |\n"
    )


def run(model_dir, with_tiles, stream=None):
    if stream is not None:
        stream.write("\n### Experimental still-photo posture checks\n\n")
        stream.write(
            "Joint names come from the tiled result when crops were evaluated.\n\n"
        )
        stream.write(
            "| Public control | Whole-frame person | Positive/evaluable crops | "
            "Whole-frame pose | Tiled pose | Accepted left joints | Accepted right joints |\n"
            "|---|---|---|---|---|---|---|\n"
        )
    pose = LocalPose(model_dir)
    detector = NanoDetDetector()
    for name, expected in CASES:
        result = analyze_photo((FIXTURES / name).read_bytes(), pose, detector)["whole"]
        print(json.dumps({"fixture": name, **result}, allow_nan=False), flush=True)
        table_row(stream, name, result)
        require(result["classification"] == expected, f"Unexpected pose for {name}")
        require(result["person_visible"] is True, f"Presence detector missed {name}")
        if name == "fixtures/astronaut.jpg":
            require(
                (result["pose_score"] or 0) >= 0.8
                and all(
                    "ankle" not in s["accepted_joints"] and not s["angles"]
                    for s in result["sides"].values()
                ),
                "The high-scoring upper-body portrait should abstain on lower-body angles.",
            )
    blank = analyze_photo(synthetic_scene([]), pose, detector)["whole"]
    table_row(stream, "Uniform gray", blank)
    require(
        blank["classification"] == "inconclusive" and blank["person_visible"] is None,
        "Uniform input should have unavailable presence and inconclusive pose.",
    )
    if not with_tiles:
        return
    mask = np.zeros((720, 1280), dtype=bool)
    squares = list(grid(1280, 720))
    for x, y, side in squares:
        mask[y : y + side, x : x + side] = True
    require(
        len(squares) == 31 and mask.all(), "Fixed grid does not cover the wide frame."
    )
    seated = cv2.imread(str(FIXTURES / "scenarios/seated.jpg"))
    upright = cv2.imread(str(FIXTURES / "fixtures/upright.jpg"))
    scenes = [
        ("small", [(seated, 160, 640)], "inconclusive"),
        ("medium", [(seated, 320, 640)], "sitting-compatible"),
        ("large", [(seated, 480, 640)], "inconclusive"),
        ("two-people", [(seated, 320, 320), (upright, 320, 960)], "inconclusive"),
    ]
    for name, placements, expected in scenes:
        out = analyze_photo(
            synthetic_scene(placements), pose, detector, with_tiles=True
        )
        result = out["tiles"]
        print(json.dumps({"synthetic": name, **out}, allow_nan=False), flush=True)
        photo_widths = " + ".join(str(width) for _, width, _ in placements)
        table_row(stream, f"{name} ({photo_widths} px)", out["whole"], result)
        require(
            result["classification"] == expected and result["tile_count"] == 31,
            f"Unexpected tiled result for {name}",
        )
        if name == "medium":
            require(
                {"hip", "knee"} <= set(result["sides"]["left"]["accepted_joints"]),
                "Known repeated hip/knee points disappeared.",
            )
        if name == "two-people":
            require(
                not result["sides"],
                "Two spatial groups must not be merged into one body.",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tiles", action="store_true")
    parser.add_argument("--models", type=Path, default=DEFAULT_DIR)
    parser.add_argument(
        "--summary", type=Path, help="Append a Markdown table of the public controls."
    )
    args = parser.parse_args()
    try:
        with (
            args.summary.open("a", encoding="utf-8") if args.summary else nullcontext()
        ) as stream:
            run(args.models, args.tiles, stream)
    except (OSError, ValueError, AssertionError) as error:
        parser.exit(1, f"{error}\n")
    print("Public pose regression passed.")
