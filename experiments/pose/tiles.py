"""Fixed-grid, single-image replication check. Coordinates are transient."""

from itertools import combinations, islice
from math import ceil
from statistics import median

import cv2
import numpy as np

SIDES = ("left", "right")
JOINTS = ("shoulder", "hip", "knee", "ankle")
ANGLES = ("hip_deg_2d", "knee_deg_2d", "hip_deg_model_3d", "knee_deg_model_3d")


def grid(width, height):
    def offsets(length, tile_side):
        steps = max(1, ceil((length - tile_side) / (tile_side / 2)))
        return sorted(
            {round(i * (length - tile_side) / steps) for i in range(steps + 1)}
        )

    for side in dict.fromkeys(
        round(min(width, height) * fraction) for fraction in (0.5, 2 / 3)
    ):
        if side < 24:
            continue

        columns = offsets(width, side)
        for y in offsets(height, side):
            for x in columns:
                yield x, y, side


def remap(row, x, y, size):
    points = {}
    torso = []
    margin = max(3, round(size * 0.02))
    for side, data in row["sides"].items():
        for name, joint in data["landmarks"].items():
            px, py = joint["x_px"], joint["y_px"]
            if (
                joint["passes_point_gate"]
                and margin <= px < size - margin
                and margin <= py < size - margin
            ):
                points[side, name] = np.array([x + px, y + py])
        if (side, "shoulder") in points and (side, "hip") in points:
            torso.append(
                float(np.linalg.norm(points[side, "shoulder"] - points[side, "hip"]))
            )
    return points, median(torso) if torso else 0.0


def match(a, b):
    common = a["points"].keys() & b["points"].keys()
    names = {name for _, name in common}
    if len(common) < 3 or "hip" not in names or "shoulder" not in names:
        return False
    scale = min(a["torso"], b["torso"])
    if scale < 12 or max(a["torso"], b["torso"]) > 1.5 * scale:
        return False
    distances = [
        np.linalg.norm(a["points"][j] - b["points"][j]) / scale for j in common
    ]
    return median(distances) <= 0.23 and max(distances) <= 0.50


def blank():
    return {
        "roi_count": None,
        "classification": "inconclusive",
        "reason": "insufficient_repeated_pose",
        "person_score": None,
        "pose_score": None,
        "sides": {},
    }


def colocated_partial(partial, core):
    # Crops ending at a limb can still recognize the same shoulder and hip.
    # Such a crop can neither supply angles nor vote for any repeated point.
    names = {
        key[1]
        for key in partial["points"].keys() & core["points"].keys()
        if np.linalg.norm(partial["points"][key] - core["points"][key])
        <= 0.5 * core["torso"]
    }
    return len(names) >= 2 and bool(names & {"shoulder", "hip"})


def unique_cluster(votes):
    neighbors = {i: set() for i in range(len(votes))}
    for i, j in combinations(neighbors, 2):
        if match(votes[i], votes[j]):
            neighbors[i].add(j)
            neighbors[j].add(i)
    core_ids = [i for i, v in neighbors.items() if v]
    if len(core_ids) < 2:
        return []
    # Require a single mutually matching set. Disjoint sets or a chain abstain.
    if not all(j in neighbors[i] for i, j in combinations(core_ids, 2)):
        return []
    core = [votes[i] for i in core_ids]
    reference = {}
    for key in set().union(*(v["points"] for v in core)):
        positions = [v["points"][key] for v in core if key in v["points"]]
        if len(positions) >= 2:
            reference[key] = np.median(positions, axis=0)
    center = {"points": reference, "torso": median(v["torso"] for v in core)}
    for i, partial in enumerate(votes):
        if i not in core_ids and not colocated_partial(partial, center):
            return []
    return core


def consensus(votes, stats):
    row = blank()
    if stats["multiple_roi_tiles"]:
        row["reason"] = "unresolved_multiple_roi_tiles"
        return row
    if len(votes) < 2:
        return row
    cluster = unique_cluster(votes)
    if not cluster:
        row["reason"] = "unresolved_or_inconsistent_pose_locations"
        return row
    stats["spatially_matched_tiles"] = len(cluster)
    stats["colocated_partial_tiles"] = len(votes) - len(cluster)
    usable = [v for v in cluster if v["person"]]
    stats["corroborated_tiles"] = len(usable)
    if len(usable) < 2:
        row["reason"] = "insufficient_independent_person_support"
        return row
    row["person_score"] = min(v["row"]["person_score"] for v in usable)
    row["pose_score"] = min(v["row"]["pose_score"] for v in usable)
    seen_labels = {v["row"]["classification"] for v in votes} - {"inconclusive"}
    replicated_labels = set()
    for side in SIDES:
        points = {}
        for name in JOINTS:
            supported = [v for v in usable if (side, name) in v["points"]]
            if len(supported) < 2:
                continue
            coords = [v["points"][side, name] for v in supported]
            scale = min(v["torso"] for v in supported)
            if (
                max(np.linalg.norm(a - b) for a, b in combinations(coords, 2))
                > 0.35 * scale
            ):
                continue
            joints = [v["row"]["sides"][side]["landmarks"][name] for v in supported]
            x, y = np.median(coords, axis=0)
            points[name] = {
                "x_px": float(x),
                "y_px": float(y),
                "passes_point_gate": True,
                "visibility": min(j["visibility"] for j in joints),
                "presence": min(j["presence"] for j in joints),
            }
        side_result = {
            "landmarks": points,
            "classification": "inconclusive",
            "reason": "no_replicated_side_geometry",
        }
        row["sides"][side] = side_result
        if len(points) != len(JOINTS) or len(seen_labels) != 1:
            continue
        label = next(iter(seen_labels))
        supporting = [
            v["row"]["sides"][side]
            for v in usable
            if v["row"]["sides"][side]["classification"] == label
            and all((side, j) in v["points"] for j in JOINTS)
        ]
        if len(supporting) < 2:
            continue
        angle_sets = {key: [s[key] for s in supporting] for key in ANGLES}
        if any(max(values) - min(values) > 20 for values in angle_sets.values()):
            continue
        side_result.update({key: median(values) for key, values in angle_sets.items()})
        side_result.update(classification=label, reason="replicated_same_side_angles")
        replicated_labels.add(label)
    if len(replicated_labels) == 1:
        row.update(
            classification=replicated_labels.pop(), reason="replicated_same_side_angles"
        )
    else:
        row["reason"] = (
            "conflicting_posture_votes"
            if len(seen_labels) > 1
            else "insufficient_repeated_joint_geometry"
        )
    return row


def analyze_tiles(frame, detector, pose_model, whole_pose):
    h, w = frame.shape[:2]
    votes = []
    scores = []
    stats = {
        "tile_count": 0,
        "person_positive_tiles": 0,
        "person_evaluable_tiles": 0,
        "pose_score_pass_tiles": 0,
        "multiple_roi_tiles": 0,
        "spatially_matched_tiles": 0,
        "colocated_partial_tiles": 0,
        "corroborated_tiles": 0,
    }
    boxes = list(islice(grid(w, h), 65))
    if len(boxes) > 64 or not boxes:
        row = blank()
        row["reason"] = "unsupported_tile_grid"
        return row, None, None, stats
    for x, y, size in boxes:
        stats["tile_count"] += 1
        ok, encoded = cv2.imencode(
            ".jpg", frame[y : y + size, x : x + size], [cv2.IMWRITE_JPEG_QUALITY, 95]
        )
        if not ok:
            continue
        jpeg = encoded.tobytes()
        try:
            person, score, _ = detector.analyze(jpeg)
            stats["person_evaluable_tiles"] += 1
            if person:
                scores.append(score)
                stats["person_positive_tiles"] += 1
        except (ValueError, RuntimeError, cv2.error):
            person = None
        row = pose_model.analyze(jpeg)
        if (row["roi_count"] or 0) > 1:
            stats["multiple_roi_tiles"] += 1
        if (row["pose_score"] or 0) >= 0.8:
            stats["pose_score_pass_tiles"] += 1
            points, torso = remap(row, x, y, size)
            votes.append(
                {"points": points, "torso": torso, "row": row, "person": person}
            )
    row = consensus(votes, stats)
    if (whole_pose["roi_count"] or 0) > 1:
        row = blank()
        row["reason"] = "multiple_whole_frame_roi"
    elif (whole_pose["pose_score"] or 0) >= 0.8 and votes:
        # Whole-frame points are already in full coordinates. Use true rectangular bounds.
        points = {
            (s, j): np.array([p["x_px"], p["y_px"]])
            for s, data in whole_pose["sides"].items()
            for j, p in data["landmarks"].items()
            if p["passes_point_gate"]
        }
        scales = [
            np.linalg.norm(points[s, "shoulder"] - points[s, "hip"])
            for s in SIDES
            if (s, "shoulder") in points and (s, "hip") in points
        ]
        full = {"points": points, "torso": median(scales) if scales else 0.0}
        labels = {whole_pose["classification"], row["classification"]} - {
            "inconclusive"
        }
        if len(labels) > 1 or any(
            not (match(full, v) or colocated_partial(v, full)) for v in votes
        ):
            row = blank()
            row["reason"] = "whole_and_tiled_pose_disagree"
    any_person = bool(scores) if stats["person_evaluable_tiles"] else None
    return row, any_person, max(scores, default=None), stats
