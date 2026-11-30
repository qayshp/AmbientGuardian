"""One-shot CPU pose experiment. analyze() returns metadata and never writes images."""

import cv2
import numpy as np

from hub.detector import configure_cpu, jpeg_dimensions

from .models import DEFAULT_DIR, model_files
from .vendor.mp_persondet import MPPersonDet
from .vendor.mp_pose import MPPose

SIDES = {"left": (11, 23, 25, 27), "right": (12, 24, 26, 28)}


class NamedPersonDetector(MPPersonDet):
    def infer(self, image):
        # OpenCV 5 reports these two graph outputs in the reverse order of 4.x.
        blob, padding = self._preprocess(image)
        self.model.setInput(blob)
        output = self.model.forward(["Identity:0", "Identity_1:0"])
        return self._postprocess(output, np.array(image.shape[1::-1]), padding)


def angle(first, middle, last):
    u, v = first - middle, last - middle
    magnitude = np.linalg.norm(u) * np.linalg.norm(v)
    if magnitude < 1e-8:
        return float("nan")
    return float(np.degrees(np.arccos(np.clip(u @ v / magnitude, -1.0, 1.0))))


def side_evidence(pixels, world, indices, width, height):
    points = pixels[list(indices)]
    landmarks = {
        joint: {
            "x_px": float(p[0]),
            "y_px": float(p[1]),
            "visibility": float(p[3]),
            "presence": float(p[4]),
            "passes_point_gate": bool(
                np.isfinite(p).all()
                and p[3] >= 0.75
                and p[4] >= 0.80
                and 0 <= p[0] < width
                and 0 <= p[1] < height
            ),
        }
        for joint, p in zip(("shoulder", "hip", "knee", "ankle"), points)
    }
    side = {
        "landmarks": landmarks,
        "classification": "inconclusive",
        "reason": "weak_or_cropped_landmark",
    }
    if (
        not all(p["passes_point_gate"] for p in landmarks.values())
        or not np.isfinite(world[list(indices)]).all()
    ):
        return side
    s, h, k, a = points[:, :2]
    sw, hw, kw, aw = world[list(indices)]
    torso, thigh, shin = [float(np.linalg.norm(v)) for v in (h - s, k - h, a - k)]
    if min(torso, thigh, shin) < 12 or min(thigh / torso, shin / torso) < 0.35:
        side["reason"] = "small_or_foreshortened_limb"
        return side
    hip, knee = angle(s, h, k), angle(h, k, a)
    hip3, knee3 = angle(sw, hw, kw), angle(hw, kw, aw)
    if not np.isfinite([hip, knee, hip3, knee3]).all():
        side["reason"] = "degenerate_limb_geometry"
        return side
    thigh_down = float((k[1] - h[1]) / thigh)
    torso_down = float((h[1] - s[1]) / torso)
    side.update(
        hip_deg_2d=hip,
        knee_deg_2d=knee,
        hip_deg_model_3d=hip3,
        knee_deg_model_3d=knee3,
        reason="ambiguous_geometry",
    )
    if torso_down < 0.5:
        return side
    if (
        hip <= 120
        and hip3 <= 120
        and knee <= 145
        and knee3 <= 145
        and abs(thigh_down) <= 0.65
    ):
        side.update(classification="sitting-compatible", reason="flexed_hip_and_knee")
    elif (
        hip >= 150
        and hip3 >= 150
        and knee >= 150
        and knee3 >= 150
        and thigh_down >= 0.7
        and (a[1] - k[1]) / shin >= 0.7
    ):
        side.update(
            classification="standing-compatible", reason="extended_downward_leg"
        )
    return side


class LocalPose:
    """Use one instance serially. Supply the same JPEG bytes used for presence inference."""

    def __init__(self, model_dir=DEFAULT_DIR):
        configure_cpu()
        person, pose = model_files(model_dir)
        self.person = NamedPersonDetector(person)
        self.pose = MPPose(pose, confThreshold=0.5)

    def analyze(self, jpeg):
        result = {
            "classification": "inconclusive",
            "reason": None,
            "roi_count": None,
            "person_score": None,
            "pose_score": None,
            "sides": {},
        }
        try:
            jpeg_dimensions(jpeg)
            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError("decode_failed")
            height, width = frame.shape[:2]
            if (
                min(height, width) < 16
                or cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).std() < 2
            ):
                result["reason"] = "unusable_frame"
                return result
            people = self.person.infer(frame)
            result["roi_count"] = len(people)
            if len(people) != 1:
                result["reason"] = (
                    "no_person_roi" if len(people) == 0 else "multiple_person_rois"
                )
                return result
            person = people[0].copy()
            result["person_score"] = float(person[-1])
            observation = self.pose.infer(frame, person)
            if observation is None:
                result["reason"] = "weak_pose"
                return result
            _, points, world, _, _, score = observation
            result["pose_score"] = float(score)
            result["sides"] = {
                side: side_evidence(points, world, indices, width, height)
                for side, indices in SIDES.items()
            }
            if not np.isfinite(score) or score < 0.8:
                result["reason"] = "weak_pose"
                return result
            labels = {side["classification"] for side in result["sides"].values()} - {
                "inconclusive"
            }
            if len(labels) == 1:
                result.update(
                    classification=labels.pop(), reason="observed_limb_geometry"
                )
            else:
                result["reason"] = "conflicting_or_insufficient_landmarks"
        except (ValueError, cv2.error, FloatingPointError):
            result["reason"] = "invalid_image_or_pose"
        return result
