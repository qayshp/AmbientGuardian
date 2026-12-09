"""Read-only, authenticated snapshot pull. All duration calculations are local."""
import http.client
import re
import socket
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .detector import MAX_FRAME, jpeg_dimensions
from .events import MAX_SCENE_AGE, scene_header


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class SourceError(Exception):
    def __init__(self, health, detail):
        self.health = health
        self.detail = detail


def parse_source(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("expected an HTTP(S) snapshot URL")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("credentials and query parameters are disallowed in the snapshot URL")
    if parts.scheme == "http" and parts.hostname not in ("127.0.0.1", "::1"):
        raise ValueError("forward to loopback, or use an HTTPS node with verified TLS")
    return parts


def pull(parts, token, timeout, *, scene=False, evidence=False, event_ref=None):
    cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = cls(parts.hostname, parts.port, timeout=timeout)
    deadline = time.monotonic() + timeout
    timer = None
    try:
        connection.connect()
        transport = connection.sock
        def expire():
            try:
                transport.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        timer = threading.Timer(max(0., deadline - time.monotonic()), expire)
        timer.daemon = True
        timer.start()
        headers = {"Authorization": f"Bearer {token}", "Cache-Control": "no-cache", "Accept": "image/jpeg"}
        if scene:
            headers["X-AG-Evidence-Lease"] = "1" if evidence else "0"
        path = parts.path or "/v1/frame"
        if event_ref is not None:
            session, event_id, _, _, _ = event_ref
            if not path.endswith("/v1/frame") or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session):
                raise SourceError("unusable_frame", "invalid_evidence_path")
            path = path[:-len("/v1/frame")] + f"/v1/events/{session}/{event_id}/frame"
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status == 503:
            raise SourceError("camera_unavailable", "node_unavailable")
        if response.status != 200:
            raise SourceError("source_unreachable", "http_" + str(response.status))
        if response.getheader("Content-Type", "").split(";")[0].strip().lower() != "image/jpeg":
            raise SourceError("unusable_frame", "expected_jpeg")
        session = response.getheader("X-AG-Session", "")
        values = [response.getheader("X-AG-" + k, "") for k in ("Sequence", "Capture-Ms", "Age-Ms")]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session) or not all(
                re.fullmatch(r"[0-9]{1,18}", value) for value in values):
            raise SourceError("unusable_frame", "missing_or_invalid_capture_metadata")
        length_text = response.getheader("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,10}", length_text) or not 0 < int(length_text) <= MAX_FRAME:
            raise SourceError("unusable_frame", "invalid_content_length")
        basis = response.getheader("X-AG-Time-Basis", "source-unverified")
        if basis not in ("sensor-realtime", "image-delivery", "fixture-production"):
            basis = "source-unverified"
        motion = {"0": False, "1": True}.get(response.getheader("X-AG-Motion"))
        metadata = (session, *map(int, values), basis, motion)
        if event_ref is not None:
            response_id = response.getheader("X-AG-Event-Id")
            if (session, response_id, metadata[1], metadata[2], basis) != (
                    event_ref[0], str(event_ref[1]), *event_ref[2:]):
                raise SourceError("unusable_frame", "mismatched_event_evidence")
        body = response.read(int(length_text))
        if len(body) != int(length_text):
            raise SourceError("unusable_frame", "truncated_jpeg")
        if scene:
            metadata += scene_header(response.getheader("X-AG-Scene-Events"), metadata[1], metadata[2])
        return metadata, body
    except (OSError, http.client.HTTPException):
        raise SourceError("source_unreachable", "transport_error") from None
    finally:
        if timer:
            timer.cancel()
        connection.close()


class Camera:
    def __init__(self, source_id, url, token, detector, max_age_ms=5000, timeout=3., backend=None):
        self.source_id = source_id
        self.parts = parse_source(url)
        self.token = token
        self.detector = detector
        self.backend = detector.name if detector else backend
        self.max_age_ms = max_age_ms
        self.timeout = timeout
        self.previous = None

    def sample(self):
        row, _ = self._sample(False, False)
        return row

    def dashboard_sample(self, event_images=False):
        """Return transient image bytes separately from the serializable result."""
        return self._sample(True, event_images)

    def event_image(self, reference, timeout):
        """Retrieve the node's original event JPEG under its operator-enabled lease."""
        started = time.monotonic()
        metadata, jpeg = pull(self.parts, self.token, timeout, event_ref=reference)
        if metadata[3] / 1000 + time.monotonic()-started > MAX_SCENE_AGE:
            raise SourceError("stale_frame", "expired_event_evidence")
        jpeg_dimensions(jpeg)
        return jpeg

    def _sample(self, dashboard, event_images):
        start = time.perf_counter()
        matched_image = None
        row = dict(version=1, source_id=self.source_id, session=None, sequence=None,
                   capture_elapsed_ms=None, time_basis=None, receipt_utc=None, result_utc=None, backend=self.backend,
                   person_visible=None, score=None, confidence=None, posture=None,
                   motion=None,
                   freshness="unknown", health="ok", error=None, age_upper_ms=None,
                   jpeg_bytes=0, timings_ms={})
        try:
            if self.detector is None and not dashboard:
                raise SourceError("model_unavailable", "initialization_failed")
            if dashboard:
                metadata, frame = pull(self.parts, self.token, self.timeout, scene=True, evidence=event_images)
                session, seq, capture, age, basis, motion, supported, events = metadata
            else:
                (session, seq, capture, age, basis, motion), frame = pull(self.parts, self.token, self.timeout)
            received = time.perf_counter()
            row.update(receipt_utc=utc(), session=session, sequence=seq, capture_elapsed_ms=capture, time_basis=basis,
                       jpeg_bytes=len(frame), age_upper_ms=age + (received - start) * 1000)
            row["timings_ms"]["request"] = (received - start) * 1000
            if self.previous and self.previous[0] == session and (
                    seq <= self.previous[1] or capture < self.previous[2] or
                    (basis == self.previous[3] == "sensor-realtime" and capture == self.previous[2])):
                raise SourceError("stale_frame", "capture_did_not_advance")
            self.previous = session, seq, capture, basis
            if row["age_upper_ms"] > self.max_age_ms:
                raise SourceError("stale_frame", "age_limit_exceeded")
            row["freshness"] = "fresh"
            jpeg_dimensions(frame)
            if dashboard:
                row.update(scene_supported=supported, scene_events=events)
                if event_images:
                    matched_image = frame
            if self.detector is None:
                row.update(health="model_unavailable", error="initialization_failed")
            else:
                visible, score, stages = self.detector.analyze(frame)
                row["timings_ms"].update(stages)
                row.update(person_visible=visible, score=score, motion=motion)
        except SourceError as error:
            row.update(health=error.health, error=error.detail,
                       freshness="stale" if error.health == "stale_frame" else "unknown")
        except ValueError as error:
            row.update(health="unusable_frame", error=str(error) if str(error) in (
                "low_contrast", "decode_failed", "undersized_hog_input", "unsupported_dimensions",
                "invalid_jpeg", "invalid_jpeg_header") else "processing_error")
        except Exception:
            row.update(health="model_unavailable", error="inference_error")
        row["result_utc"] = utc()
        row["timings_ms"]["processing"] = (time.perf_counter() - start) * 1000
        if row["receipt_utc"] is not None:
            row["age_upper_ms"] = age + row["timings_ms"]["processing"]
            if row["age_upper_ms"] > self.max_age_ms and row["freshness"] == "fresh":
                row.update(freshness="stale", health="stale_frame", error="expired_during_processing",
                           person_visible=None, score=None, motion=None)
        if row["freshness"] != "fresh" or row["error"] in ("decode_failed", "invalid_jpeg", "invalid_jpeg_header"):
            matched_image = None
            row.pop("scene_events", None)
            row.pop("scene_supported", None)
        return row, matched_image
