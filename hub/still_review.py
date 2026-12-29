"""On-demand, one-still review. Nothing here changes the live classifier."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isclose, isfinite
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

import cv2
import numpy as np

from .detector import MAX_FRAME, jpeg_dimensions
from .nanodet import NanoDetDetector
from . import direction

YOLOX = ("object_detection_yolox", "object_detection_yolox_2022nov.onnx", 35858002,
         "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063")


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


def replay(nano, jpeg):
    # Use the real validator, contrast gate, letterbox and normalization.
    # Reuse the exact input. The diagnostic second pass also requests boxes.
    visible, original, _ = nano.analyze(jpeg)
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    net = nano.net
    names = net.getUnconnectedOutLayersNames()
    best = nano_candidate(dict(zip(names, net.forward(names), strict=True)), *image.shape[1::-1])
    if (best.score > .35) != visible or (visible and not isclose(best.score, original, abs_tol=1e-5)):
        raise RuntimeError("Replay differs from the pinned hub detector")
    return best, image


def _vote(candidate, threshold):
    value = candidate.score
    if not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Unexpected score")
    result = dict(found=value > threshold, score=value, threshold=threshold, box=None)
    if value > threshold and candidate.box is not None:
        l, t, r, b = candidate.box
        if 0 <= l < r <= 1 and 0 <= t < b <= 1:
            result["box"] = [l, t, r, b]
    return result


def _second(folder, image):
    _, name, size, digest = YOLOX
    path = Path(folder) / name
    if not path.is_absolute() or not path.is_file() or path.stat().st_size != size:
        return None
    with path.open("rb") as stream:
        weights = stream.read(size + 1)
    if len(weights) != size or sha256(weights).hexdigest() != digest:
        return None
    # Load the exact bytes just verified. No lookups or downloads.
    net = cv2.dnn.readNetFromONNX(np.frombuffer(weights, np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    return _vote(_yolox(net, image), .30)


def analyze(jpeg, folder=None, *, primary_ready=None):
    try:
        first, image = replay(NanoDetDetector(), jpeg)
    except ValueError as err:
        if str(err) == "low_contrast":
            return {"status": "low_contrast"}
        raise
    vote = _vote(first, .35)
    second = None
    if folder:
        if primary_ready is not None:
            primary_ready(vote)
        try:
            second = _second(folder, image)
        except (OSError, ValueError, RuntimeError, cv2.error, MemoryError):
            pass  # A missing or broken optional model is never a negative.
    return dict(status="ok", nano=vote, yolox=second)


def _before_second(vote):
    # The parent can still return the completed replay if the optional model
    # exhausts the budget. Only the isolated child changes its OpenCV pool.
    print("nano", json.dumps([vote["score"], vote["box"]], allow_nan=False), flush=True)
    if (os.cpu_count() or 1) >= 4:
        cv2.setNumThreads(2)


def _primary(output):
    # A timeout may interrupt any write. Require the complete first line,
    # never a prefix of a result or the optional model's unfinished vote.
    line, end, _ = (output or b"").partition(b"\n")
    if not end or not line.startswith(b"nano "):
        return None
    try:
        pair = json.loads(line[5:])
        if not isinstance(pair, list):
            return None
        score, box = pair
        if type(score) not in (int, float):
            return None
        if box is not None and (type(box) is not list or len(box) != 4 or
                                any(type(x) not in (int, float) for x in box)):
            return None
        vote = _vote(Candidate(score, box), .35)
        if vote["box"] != box:
            return None
    except (TypeError, ValueError, OverflowError):
        return None
    return dict(status="ok", nano=vote, yolox=None)


def _stdin():
    if hasattr(os, "nice"):
        os.nice(10)
    data = sys.stdin.buffer.read(MAX_FRAME + 1)
    print(json.dumps(analyze(data, os.getenv("AMBIENTGUARDIAN_REVIEW_MODELS"), primary_ready=_before_second),
                     allow_nan=False, separators=(",", ":")))


def _child(data, entry):
    command = ("import sys; sys.path.insert(0,sys.argv[1]);"
               f"from hub.still_review import {entry}; {entry}()")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "AMBIENTGUARDIAN_REVIEW_MODELS"}}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    flags = (subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    return subprocess.run([sys.executable, "-I", "-B", "-c", command, str(Path(__file__).resolve().parents[1])],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                          check=True, timeout=7, creationflags=flags).stdout


def isolated(jpeg):
    """One process and one image in a pipe. No image paths, writes or worker reuse."""
    jpeg_dimensions(jpeg)
    try:
        output = _child(jpeg, "_stdin")
    except subprocess.TimeoutExpired as error:
        primary = _primary(error.stdout)
        if primary is None:
            raise
        return primary
    # A complete worker response supersedes any earlier NanoDet-only line.
    return json.loads(output.rstrip(b"\r\n").rpartition(b"\n")[2])


MAX_BATCH = 8 * 1024 * 1024


def position(nano, jpeg):
    """Replay one frame, requesting classification and box heads together."""
    frame, _, _ = nano.prepare(jpeg)
    names = nano.net.getUnconnectedOutLayersNames()
    outputs = dict(zip(names, nano.net.forward(names), strict=True))
    return nano_candidate(outputs, *frame.shape[1::-1])


def _positions():
    """One low priority child per pair. Reuse only this child's detector."""
    if hasattr(os, "nice"):
        os.nice(10)
    pipe = sys.stdin.buffer
    count = int.from_bytes(pipe.read(1), "big")
    if not 1 <= count <= 2 * direction.SAMPLES:
        raise ValueError("Frame count")
    model = NanoDetDetector()
    votes, seen, total = [], set(), 0
    for _ in range(count):
        size = int.from_bytes(pipe.read(4), "big")
        total += size
        if not 0 < size <= MAX_FRAME or total > MAX_BATCH:
            raise ValueError("Frame limit")
        data = pipe.read(size)
        if len(data) != size:
            raise ValueError("Short frame")
        key = sha256(data).digest()
        if key in seen:
            votes.append(None)
            continue
        seen.add(key)
        try:
            candidate = position(model, data)
        except ValueError as error:
            if str(error) != "low_contrast":
                raise
            votes.append(None)
        else:
            votes.append(_vote(candidate, .35))
    print(json.dumps(votes, allow_nan=False, separators=(",", ":")))


def positions(jpegs):
    if not 1 <= len(jpegs) <= 2 * direction.SAMPLES or sum(map(len, jpegs)) > MAX_BATCH:
        raise ValueError("Batch size")
    for jpeg in jpegs:
        jpeg_dimensions(jpeg)
    data = bytes([len(jpegs)]) + b"".join(len(j).to_bytes(4, "big") + j for j in jpegs)
    return json.loads(_child(data, "_positions"))


class StillReview:
    """Run without a dashboard/archive lock. Refuse a queue or a stale reply."""

    def __init__(self):
        self._lock = threading.Lock()
        self._next = 0.
        # The frozen rehearsal app accepts only bundled fixture modes.
        self.enabled = not getattr(sys, "frozen", False)

    def directions(self, lookup, read, side):
        """Share the still-review slot. No work queues or long-held archive locks."""
        if not self.enabled:
            return {"status": "unavailable"}
        if not self._lock.acquire(blocking=False):
            return {"status": "busy"}
        try:
            if time.monotonic() < self._next:
                return {"status": "busy"}
            plan = lookup()
            if plan is None:
                return None
            images, total = [], 0
            for ref in plan.photos:
                data = read(ref["id"])
                if not data:
                    return None
                total += len(data)
                if total > MAX_BATCH:
                    return {"status": "unavailable"}
                images.append(data)
            self._next = time.monotonic() + .5
            try:
                result = direction.result(plan, positions(images), side)
            except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
                return {"status": "unavailable"}
            if lookup() != plan or any(read(ref["id"]) != old
                                       for ref, old in zip(plan.photos, images, strict=True)):
                return None
            return result
        finally:
            self._lock.release()

    def inspect(self, read, key):
        if not self.enabled:
            return {"status": "unavailable"}
        if not self._lock.acquire(blocking=False):
            return {"status": "busy"}
        try:
            if time.monotonic() < self._next:
                return {"status": "busy"}
            jpeg = read(key)
            if not jpeg:
                return None
            self._next = time.monotonic() + 2
            try:
                reply = isolated(jpeg)
            except (ValueError, OSError, subprocess.SubprocessError):
                reply = {"status": "unavailable"}
            # This rechecks source consent, age and storage after a slow inference.
            if read(key) != jpeg:
                return None
            return reply
        finally:
            self._lock.release()
