"""CPU baseline and a bounded JPEG entry point shared with optional backends."""
import time
from threading import Lock
import cv2
import numpy as np

MAX_FRAME = 2_097_152
MAX_PIXELS = 1920 * 1080
_thread_config_lock = Lock()
_threads_configured = False


def configure_cpu():
    """Set the process-wide OpenCV pool once, before our first worker can infer."""
    global _threads_configured
    with _thread_config_lock:
        if not _threads_configured:
            cv2.setNumThreads(1)
            _threads_configured = True
    cv2.ocl.setUseOpenCL(False)


def low_contrast(gray):
    """Same population standard deviation gate for a decoded 8-bit gray frame."""
    # Avoid NumPy's full-frame float64 temporary. The two algorithms can
    # round an exact 2.0 in different directions. Keep the original decision
    # in a narrow band around the cutoff, including exactly 2.0.
    sigma = float(cv2.meanStdDev(gray)[1][0, 0])
    if abs(sigma - 2.0) <= 1e-6:
        sigma = float(gray.std())
    return sigma < 2.0


def jpeg_dimensions(data):
    if not 4 <= len(data) <= MAX_FRAME or data[:2] != b"\xff\xd8":
        raise ValueError("invalid_jpeg")
    pos = 2
    while pos < len(data) and data[pos] == 255:
        while pos < len(data) and data[pos] == 255:
            pos += 1
        if pos + 3 > len(data):
            break
        marker = data[pos]
        length = int.from_bytes(data[pos + 1:pos + 3], "big")
        if length < 2 or pos + 1 + length > len(data):
            break
        if marker in (0xC0, 0xC1, 0xC2) and length >= 8:
            height = int.from_bytes(data[pos + 4:pos + 6], "big")
            width = int.from_bytes(data[pos + 6:pos + 8], "big")
            if min(width, height) < 1 or width * height > MAX_PIXELS:
                raise ValueError("unsupported_dimensions")
            return width, height
        if marker in (0xDA, 0xD9):
            break
        pos += 1 + length
    raise ValueError("invalid_jpeg_header")


class HogDetector:
    name = "opencv-hog-default-cpu"

    def __init__(self):
        configure_cpu()
        self.model = cv2.HOGDescriptor()
        self.model.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def analyze(self, jpeg):
        start = time.perf_counter()
        jpeg_dimensions(jpeg)
        gray = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise ValueError("decode_failed")
        decoded = time.perf_counter()
        ratio = min(1., 640 / max(gray.shape))
        if ratio < 1:
            gray = cv2.resize(gray, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
        if gray.shape[0] < 128 or gray.shape[1] < 64:
            raise ValueError("undersized_hog_input")
        if low_contrast(gray):
            raise ValueError("low_contrast")
        prepared = time.perf_counter()
        boxes, margins = self.model.detectMultiScale(gray, 0., (8, 8), (8, 8), 1.05, 2, False)
        end = time.perf_counter()
        return bool(len(boxes)), float(max(margins)) if len(boxes) else None, {
            "decode": (decoded - start) * 1000,
            "preprocess": (prepared - decoded) * 1000,
            "inference": (end - prepared) * 1000,
        }
