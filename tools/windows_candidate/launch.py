"""Frozen, camera-free Windows dashboard candidate. Only bundled public fixtures."""
import argparse
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from hub import dashboard
from hub.fixture import FIXTURES
from hub.nanodet import NanoDetDetector


def self_test():
    detector = NanoDetDetector()
    for fixture, expected in (("upright.jpg", True), ("chelsea.jpg", False)):
        present, _, _ = detector.analyze((FIXTURES / fixture).read_bytes())
        if present != expected:
            raise RuntimeError(f"Unexpected NanoDet result for {fixture}")

    with ExitStack() as stack:
        folder = Path(stack.enter_context(TemporaryDirectory()))
        demo = dashboard.Dashboard(dashboard.demo_sources(stack), folder / "settings.json", True)
        stack.callback(demo.state.close)
        key = secrets.token_urlsafe(32)
        server = stack.enter_context(dashboard.DashboardServer(0, demo, key))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        thread.start()
        stack.callback(thread.join, 2)
        stack.callback(server.shutdown)

        def get(path, status, paired=False):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                headers = {"Authorization": "Bearer " + key} if paired else {}
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
                if response.status != status:
                    raise RuntimeError(f"Unexpected dashboard response for {path}")
                return response.read()
            finally:
                connection.close()

        for url, (filename, _) in dashboard.ASSETS.items():
            data = get(url, 200)
            if not data or data != (dashboard.WEB / filename).read_bytes():
                raise RuntimeError("Missing dashboard asset")
        get("/api/state", 401)
        state = json.loads(get("/api/state", 200, paired=True))
        if not state["demo"] or state["history"]["persistent"] or len(state["sources"]) != 2:
            raise RuntimeError("Unexpected demonstration state")
    print("PASS public NanoDet pair, dashboard assets, loopback pairing and temporary state")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true", help="check the packaged files and exit")
    mode.add_argument("--demo", action="store_true", help="run a disposable demonstration on localhost:8876")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    # Never consume a real pairing key or accidentally select an existing archive.
    os.environ.pop("AMBIENTGUARDIAN_VIEWER_TOKEN", None)
    with TemporaryDirectory() as tmp:
        sys.argv = [sys.argv[0], "--demo", "--port", "8876", "--settings", str(Path(tmp) / "settings.json"),
                    "--viewer-token-file", str(Path(tmp) / "viewer.key")]
        dashboard.main()


if __name__ == "__main__":
    main()
