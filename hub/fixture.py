"""A localhost-only publisher of named, bundled public photos. Never opens a camera."""
from contextlib import contextmanager
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import secrets
from threading import Thread
import time

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


@contextmanager
def fixture_node(names=("walk",), mode="normal", *, port=0, token=None, motion_at=None, index_at=None, scene_frame=None):
    files = [(FIXTURES / (name + ".jpg")).read_bytes() for name in names]
    session = secrets.token_hex(8)
    token = token or secrets.token_urlsafe(32)
    started = time.monotonic_ns() // 1000000

    class FrameHandler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.path != "/v1/frame":
                self.send_error(404)
                return
            if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
                self.send_error(401)
                return
            index = index_at() if index_at is not None else self.server.counter % len(files)
            if mode == "unavailable" or index is None:
                self.send_error(503)
                return
            self.server.counter += 1
            seq = 1 if mode == "frozen" else self.server.counter
            frame = files[0 if mode == "frozen" else index]
            now = time.monotonic_ns() // 1000000
            capture = started if mode == "frozen" else now
            age = 60000 if mode == "stale" else now - capture
            extension = None
            if scene_frame is not None:
                frame, extension = scene_frame(index, seq, capture, frame)
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(frame)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-AG-Time-Basis", "fixture-production")
            if extension is not None:
                self.send_header("X-AG-Scene-Events", extension)
            if motion_at is not None:
                self.send_header("X-AG-Motion", "1" if motion_at((now - started) / 1000) else "0")
            for name, value in (("Session", session), ("Sequence", seq), ("Capture-Ms", capture),
                                ("Age-Ms", age)):
                self.send_header("X-AG-" + name, str(value))
            self.end_headers()
            try:
                self.wfile.write(frame)
            except OSError:
                pass

    server = HTTPServer(("127.0.0.1", port), FrameHandler)
    server.counter = 0
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1/frame", token
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
