"""Run synthetic HTTP and detector-initialization fault checks on one explicitly selected Android lab."""
import argparse
import json
import os
from pathlib import Path
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fixture_pair import LAB, claim_lab, release_lab, run


def events(data):
    prefix = "INSTRUMENTATION_STATUS: event="
    return [json.loads(line[len(prefix):]) for line in data.decode().splitlines() if line.startswith(prefix)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", default="adb")
    p.add_argument("--hub", default=os.environ.get("AG_HUB_SERIAL"), required=False)
    args = p.parse_args()
    if not args.hub:
        p.error("Choose an explicit authorized lab serial")
    token = secrets.token_urlsafe(32)
    jpeg = (Path(__file__).resolve().parent.parent / "tests/fixtures/upright.jpg").read_bytes()
    cases = ["headers", "invalid_jpeg", "oversized", "truncated", "media_type", "unavailable", "valid"]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/v1/frame" or self.headers.get("Authorization") != "Bearer "+token:
                self.send_error(401)
                return
            self.server.requests += 1
            seq = self.server.requests
            case = cases[(seq-1) % len(cases)]
            body = b"not a JPEG" if case == "invalid_jpeg" else jpeg
            self.send_response(503 if case == "unavailable" else 200)
            self.send_header("X-AG-Session", "invalid session" if case == "headers" else "fixture")
            self.send_header("X-AG-Sequence", str(seq))
            self.send_header("X-AG-Capture-Ms", str(seq*500))
            self.send_header("X-AG-Age-Ms", "0")
            self.send_header("X-AG-Time-Basis", "fixture-production")
            self.send_header("Content-Type", "text/plain" if case == "media_type" else "image/jpeg; test=fixture")
            length = 1048577 if case == "oversized" else len(body)
            self.send_header("Content-Length", str(length))
            self.send_header("Connection", "close")
            self.end_headers()
            if case not in ("headers","oversized","media_type","unavailable"):
                self.wfile.write(body[:5] if case == "truncated" else body)

    server = ThreadingHTTPServer(("127.0.0.1",0), Handler)
    server.requests = 0
    listener = threading.Thread(target=server.serve_forever, daemon=True)
    listener.start()
    device_port = "18778"
    paired = reverse = locked = False
    adb, hub = args.adb, args.hub
    try:
        claim_lab(adb,hub)
        locked = True
        # Shell noclobber protects existing private pairing data. Token goes only through stdin.
        run(adb,hub,"shell","run-as "+LAB+" sh -c 'set -C; mkdir -p files && cat > files/remote-token'",
            data=token.encode("ascii"))
        paired = True
        run(adb,hub,"reverse","--no-rebind","tcp:"+device_port,"tcp:"+str(server.server_port))
        reverse = True
        common = ["shell","am","instrument","-w","-e","show","true","-e","port",device_port]
        data = run(adb,hub,*common,"-e","mode","hub","-e","seconds","8","-e","interval_ms","400",LAB+"/.LabRunner")
        rows = events(data)
        if "INSTRUMENTATION_CODE: -1" not in data.decode() or len(rows)<len(cases):
            raise RuntimeError("incomplete Android protocol poll")
        verified = {}
        expected = {
            "headers":("unusable_frame","unknown"),"invalid_jpeg":("unusable_frame","fresh"),
            "oversized":("unusable_frame","unknown"),"truncated":("unusable_frame","unknown"),
            "media_type":("unusable_frame","unknown"),"unavailable":("camera_unavailable","unknown"),
            "valid":("ok","fresh"),
        }
        for index, row in enumerate(rows):
            case = cases[index % len(cases)]
            if (row["health"],row["freshness"])!=expected[case] or row["person_visible"] is not (True if case=="valid" else None):
                raise AssertionError((case,row["health"],row["freshness"],row["error"]))
            delivered = case in ("valid","invalid_jpeg")
            if (row["receipt_utc"] is not None)!=delivered or (row["age_upper_ms"] is not None)!=delivered:
                raise AssertionError("incorrect delivery metadata for "+case)
            if "processing" not in row["timings_ms"] or (row["time_basis"] is None)==delivered:
                raise AssertionError("incorrect timing for "+case)
            verified[case] = {"health":row["health"],"freshness":row["freshness"],"error":row["error"]}
        before = server.requests
        failure = run(adb,hub,*common,"-e","mode","dual-loopback","-e","backend","nanodet",
                      "-e","missing_model","true","-e","seconds","1",LAB+"/.LabRunner")
        failed = events(failure)
        if (server.requests != before or {r["source_id"] for r in failed} != {"remote","local-loopback-fixture"}
                or len(failed)!=2 or "INSTRUMENTATION_RESULT: error=model_unavailable" not in failure.decode()):
            raise AssertionError("missing model did not fail in initialization with both source records")
        for row in failed:
            if (row["health"]!="model_unavailable" or row["freshness"]!="unknown" or row["person_visible"] is not None
                    or row["receipt_utc"] is not None or row["sequence"] is not None or row["result_utc"] is None):
                raise AssertionError("invalid missing-model observation")
        print(json.dumps({"http_polls":len(rows),"cases":verified,"missing_model_sources":len(failed),
                          "frame_requests_on_model_failure":server.requests-before},sort_keys=True))
    finally:
        if reverse: run(adb,hub,"reverse","--remove","tcp:"+device_port,check=False)
        if paired: run(adb,hub,"shell","run-as",LAB,"rm","-f","files/remote-token",check=False)
        if locked: release_lab(adb,hub)
        server.shutdown()
        server.server_close()


if __name__=="__main__":
    main()
