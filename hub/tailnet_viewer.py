"""Optional Windows viewer behind private Tailscale Serve. Never starts the hub."""
import argparse
from datetime import date
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading

import psutil


LOCAL = "127.0.0.1"
HUB_PORT = 8765
VIEWER_PORT = 18765
TAILSCALE = r"C:\Program Files\Tailscale\tailscale.exe"
WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"),
          "/snapshot.js": ("snapshot.js", "text/javascript"),
          "/briefing.js": ("briefing.js", "text/javascript"),
          "/numbers.js": ("numbers.js", "text/javascript"),
          "/notices.js": ("notices.js", "text/javascript"),
          "/push-worker.js": ("push-worker.js", "text/javascript"),
          "/app.webmanifest": ("app.webmanifest", "application/manifest+json"),
          "/icon.png": ("icon.png", "image/png")}
PHONE_HEAD = (b'<link rel="manifest" href="/app.webmanifest">'
              b'<link rel="apple-touch-icon" href="/icon.png">'
              b'<script src="/notices.js" defer></script>')
IMAGE = re.compile(r"/api/events/[0-9a-f]{24}/image")
DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
REVIEW = re.compile(rf"/api/(?:events/[0-9a-f]{{24}}/review|mornings/{DAY}/direction/(?:left|right)/[0-9a-f]{{32}})")
REPORT = re.compile(rf"/api/mornings/{DAY}\.txt")
CORRECTION = re.compile(rf"/api/mornings/({DAY})/(correction|outing|directions)")
NUMBERS = re.compile(rf"/api/nightly-numbers(?:/{DAY})?")
NUMBERS_PATH = "/api/nightly-numbers"
CLOCK = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
JSON = "application/json"
MAX_REPLY = 16 * 1024 * 1024


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def whois(address):
    # Do not cache decisions across requests or log the returned profile.
    result = subprocess.run([TAILSCALE, "whois", "--json", address], check=True, timeout=3,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return json.loads(result.stdout)


def peer_pid(sock):
    """Match the other half of this particular established loopback connection."""
    remote, local = sock.getpeername(), sock.getsockname()
    if local[0] != LOCAL or remote[0] != LOCAL:
        return None
    for conn in psutil.net_connections(kind="tcp4"):
        if conn.laddr == remote and conn.raddr == local and conn.status == psutil.CONN_ESTABLISHED:
            return conn.pid
    return None


def serve_peer(sock):
    service = psutil.win_service_get("Tailscale").pid()
    pid = peer_pid(sock)
    if not service or not pid:
        return False
    if pid == service:
        return True
    # On Windows the service can supervise a separate tailscaled network worker.
    child = psutil.Process(pid)
    return child.ppid() == service and child.name().lower() == "tailscaled.exe"


def worker_peer(sock, path):
    # A different process on the hub port must never receive the viewer key.
    worker = read(path)
    pid = peer_pid(sock)
    return (bool(pid) and worker["kind"] == "household" and worker["pid"] == pid
            and worker["created"] == psutil.Process(pid).create_time())


def grant(headers, policy, identify, *, body_size=0):
    """Return an enrolled device's permissions, or None to deny the request."""
    def one(name, value):
        return headers.get_all(name, []) == [value]

    host, login = policy["host"], policy["login"]
    if (not one("Host", host) or not one("X-Forwarded-Host", host)
            or not one("X-Forwarded-Proto", "https") or not one("Tailscale-User-Login", login)
            or "Tailscale-Funnel-Request" in headers or "Authorization" in headers
            or ("Origin" in headers and not one("Origin", "https://" + host))
            or "Transfer-Encoding" in headers
            or (("Content-Length" in headers or body_size) and not one("Content-Length", str(body_size)))):
        return None
    sources = headers.get_all("X-Forwarded-For", [])
    if len(sources) != 1 or "%" in sources[0]:
        return None
    try:
        address = str(ipaddress.ip_address(sources[0]))
    except ValueError:
        return None
    device = policy["addresses"].get(address)
    if device is None:
        return None
    result = identify(address)
    node, profile = result["Node"], result["UserProfile"]
    if (node["StableID"] != device["id"] or node.get("Tags")
            or node["User"] != policy["user"] or profile["ID"] != policy["user"]
            or profile["LoginName"] != login):
        return None
    return device


def route(target, images, *, numbers=False):
    if len(target) > 4096 or not re.fullmatch(r"[!-~]+", target) or "#" in target:
        return None
    if target in STATIC:
        return STATIC[target][1]
    if numbers and NUMBERS.fullmatch(target):
        return JSON
    if target == "/api/state" or target.partition("?")[0] in ("/api/overnight", "/api/events"):
        return JSON
    if REPORT.fullmatch(target):
        return "text/plain"
    if re.fullmatch(rf"/api/mornings/{DAY}/context", target):
        return JSON
    if images and IMAGE.fullmatch(target):
        return "image/jpeg"
    if images and REVIEW.fullmatch(target):
        return JSON
    return None


def assets():
    files = {k: (WEB / filename).read_bytes() for k, (filename, _) in STATIC.items()}
    tag = b'<html lang="en">'
    if files["/"].count(tag) != 1:
        raise ValueError("Unexpected dashboard template")
    files["/"] = files["/"].replace(tag, b'<html lang="en" data-tailnet-viewer>')
    return files


def correction_body(day, body, *, outing=False, directions=False):
    """Only the hub can check the report version and which rows belong to this week."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate field")
        return result

    date.fromisoformat(day)
    change = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
    if directions:
        if (not isinstance(change, dict) or set(change) != {"date", "version", "side", "receipts"}
                or change["date"] != day or change["side"] not in ("left", "right", None)
                or not isinstance(change["version"], str) or not re.fullmatch("[a-f0-9]{64}", change["version"])
                or not isinstance(change["receipts"], list) or len(change["receipts"]) > 12
                or bool(change["receipts"]) != bool(change["side"])
                or any(not isinstance(r, str) or not re.fullmatch(r"[btlmrcu][0-9]{10}\.[A-Za-z0-9_-]{43}", r)
                       for r in change["receipts"])):
            raise ValueError("Invalid direction save")
        return json.dumps(change, separators=(",", ":")).encode()
    if outing:
        if (not isinstance(change, dict) or set(change) != {"date", "outing", "version", "assessment"}
                or change["date"] != day or change["assessment"] not in (
                    "bathroom", "elsewhere", "incorrect", "uncertain", None)
                or any(not isinstance(change[k], str) or not re.fullmatch("[a-f0-9]{64}", change[k])
                       for k in ("outing", "version"))):
            raise ValueError("Invalid outing assessment")
        return json.dumps(change, separators=(",", ":")).encode()
    if (not isinstance(change, dict) or set(change) - {"arrival"} != {"date", "version", "bedtime", "start"}
            or not isinstance(change["date"], str) or not re.fullmatch(DAY, change["date"])
            or not isinstance(change["version"], str) or not re.fullmatch(r"[0-9a-f]{64}", change["version"])):
        raise ValueError("Invalid correction")
    date.fromisoformat(change["date"])
    for value in (change["bedtime"], change.get("arrival"), change["start"]):
        if value is not None and (not isinstance(value, str) or not CLOCK.fullmatch(value)):
            raise ValueError("Invalid time")
    return json.dumps(change, separators=(",", ":")).encode()


def number_control(body):
    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("Duplicate field")
        return data
    change = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
    if (not isinstance(change, dict) or set(change) != {"action", "revision"}
            or change["action"] not in ("clear", "restart") or not isinstance(change["revision"], str)
            or not re.fullmatch("[0-9a-f]{32}", change["revision"])):
        raise ValueError("Invalid preview")
    return json.dumps(change, separators=(",", ":")).encode()


def fetch(target, mime, images, key_file, worker_file, *, correction=None, numbers=False):
    if (REVIEW.fullmatch(target) or target.endswith("/directions")) and (not images or mime != JSON):
        raise ValueError("Image grant required")
    if NUMBERS.fullmatch(target) and (not numbers or mime != JSON):
        raise ValueError("Nightly numbers grant required")
    if correction is not None and (not (CORRECTION.fullmatch(target) or target == NUMBERS_PATH) or mime != JSON):
        raise ValueError("Invalid correction target")
    upstream = HTTPConnection(LOCAL, HUB_PORT, timeout=10)
    try:
        upstream.connect()
        if not worker_peer(upstream.sock, worker_file):
            raise OSError("Dashboard worker unavailable")
        token = key_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,256}", token):
            raise ValueError("Invalid viewer configuration")
        # No incoming request headers, cookies, redirects or methods are relayed.
        headers = {"Authorization": "Bearer " + token}
        if numbers and NUMBERS.fullmatch(target):
            headers["X-Guardian-Numbers"] = "read" if correction is None else "manage"
        if correction is not None and target.endswith(("/outing", "/directions")):
            headers["X-Guardian-Outing-Editor"] = "1"
        if images and (target.endswith(("/context", "/directions")) or REVIEW.fullmatch(target)):
            headers["X-Guardian-Still-Index"] = "1"
        if correction is None:
            upstream.request("GET", target, headers=headers)
        else:
            upstream.request("POST", target, body=correction, headers={**headers, "Content-Type": JSON})
        response = upstream.getresponse()
        if response.status != 200:
            allowed = (400, 403, 404, 409) if correction is not None else (400, 404, 422)
            return (response.status if response.status in allowed else 503), b""
        if response.headers.get_content_type() != mime:
            raise ValueError("Unexpected reply type")
        data = response.read(MAX_REPLY + 1)
        if len(data) > MAX_REPLY or len(data) != int(response.headers["Content-Length"]):
            raise ValueError("Unexpected reply size")
        if not images and (target.partition("?")[0] in ("/api/state", "/api/events")
                           or target.endswith("/context") or correction is not None):
            document = json.loads(data)
            document.pop("stills", None)
            document.pop("directionChecks", None)
            document.pop("tripHistory", None)
            for source in document.get("sources", []):
                source["event_images"] = False
            for event in document.get("events", []):
                event["has_image"] = False
                event.pop("image_id", None)
                event.pop("image_at", None)
            data = json.dumps(document, allow_nan=False).encode()
        return 200, data
    finally:
        upstream.close()


class Viewer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, code, data=b"", mime="text/plain"):
        self.send_response_only(code)
        self.send_header("Date", self.date_time_string())
        self.send_header("Content-Type", mime if mime.startswith("image/") else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        # Preserve the same-origin Origin header for approved POSTs even without phone notices.
        writable = mime == "text/html" and (PHONE_HEAD in data or b" data-routine-editor" in data
                                          or b" data-outing-editor" in data or b" data-numbers-editor" in data)
        self.send_header("Referrer-Policy", "same-origin" if writable else "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "img-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def send_error(self, code, *_):
        self.respond(code)

    def do_POST(self):
        match = CORRECTION.fullmatch(self.path)
        control = self.path == NUMBERS_PATH
        # Drain small rejected requests too. On Windows unread bytes can reset
        # the connection before the browser receives a 400 or 405 response.
        size = self.headers.get("Content-Length", "")
        bounded = re.fullmatch(r"[1-9][0-9]{0,4}", size) and int(size) <= 8192
        body = self.rfile.read(int(size)) if bounded else b""
        if not (match or control) and (self.path != "/api/notice" or not getattr(self.server, "notice", None)):
            return self.respond(405)
        if (not bounded or len(body) != int(size) or ((match or control) and len(body) > 1024)
                or self.headers.get_all("Content-Type") != [JSON]):
            return self.respond(400)
        if match:
            return self.correct(match[1], body, match[2])
        if control:
            return self.correct(None, body, "numbers")
        # The opted-in phone manages its own notification destination entirely here.
        self.notice_status(body)

    def approved_request(self, policy, body):
        return (self.headers.get_all("X-Guardian-Viewer") == ["1"]
                and self.headers.get_all("Sec-Fetch-Site", ["same-origin"]) == ["same-origin"]
                and (not body or self.headers.get_all("Origin") == ["https://" + policy["host"]]))

    def correct(self, day, body, action):
        try:
            if not serve_peer(self.connection):
                return self.respond(403)
            policy = read(self.server.policy)
            device = grant(self.headers, policy, whois, body_size=len(body))
            grant_name = {"correction": "corrections", "outing": "outing_reviews", "directions": "outing_reviews",
                          "numbers": "manage_numbers"}[action]
            if not device or device.get(grant_name) is not True or not self.approved_request(policy, body):
                return self.respond(403)
            if action == "directions" and device.get("images") is not True:
                return self.respond(403)
            if action == "numbers" and device.get("nightly_numbers") is not True:
                return self.respond(403)
            try:
                change = (number_control(body) if action == "numbers"
                          else correction_body(day, body, outing=action == "outing", directions=action == "directions"))
            except (ValueError, RecursionError):
                return self.respond(400)
            if action == "numbers":
                status, data = fetch(NUMBERS_PATH, JSON, False, self.server.key, self.server.worker,
                                     correction=change, numbers=True)
                if grant(self.headers, read(self.server.policy), whois, body_size=len(body)) != device:
                    return self.respond(403)
            else:
                status, data = fetch(f"/api/mornings/{day}/{action}", JSON, action == "directions",
                                     self.server.key, self.server.worker, correction=change)
                if action == "directions" and grant(self.headers, read(self.server.policy), whois,
                                                    body_size=len(body)) != device:
                    return self.respond(403)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, psutil.Error,
                subprocess.SubprocessError, HTTPException):
            return self.respond(503)
        self.respond(status, data, JSON)

    def notice_status(self, body=None):
        try:
            notice = getattr(self.server, "notice", None)
            if not notice or not serve_peer(self.connection):
                return self.respond(403)
            policy = read(self.server.policy)
            device = grant(self.headers, policy, whois, body_size=len(body or b""))
            if (not device or not notice.approved(policy, device["id"])
                    or not self.approved_request(policy, body)):
                return self.respond(403)
            change = json.loads(body) if body else None
            if body and not isinstance(change, dict):
                return self.respond(400)
            result = notice.status(device["id"], change)
            if result is None:
                return self.respond(403)
            self.respond(200, json.dumps(result).encode(), JSON)
        except (ValueError, RecursionError):
            self.respond(400)
        except (OSError, KeyError, TypeError, AttributeError, psutil.Error, subprocess.SubprocessError):
            self.respond(503)

    def do_GET(self):
        if self.path == "/api/notice":
            return self.notice_status()
        try:
            if not serve_peer(self.connection):
                return self.respond(403)
            policy = read(self.server.policy)
            device = grant(self.headers, policy, whois)
            if device is None:
                return self.respond(403, b"Access requires an approved Tailscale device.")
            images = device.get("images") is True
            numbers = device.get("nightly_numbers") is True
            mime = route(self.path, images, numbers=numbers)
            if mime is None:
                return self.respond(404)
            if self.path in STATIC:
                content = self.server.files[self.path]
                if self.path == "/":
                    marker = b" data-tailnet-viewer"
                    if device.get("corrections") is True:
                        marker += b" data-routine-editor"
                    if device.get("outing_reviews") is True:
                        marker += b" data-outing-editor"
                    if numbers and device.get("manage_numbers") is True:
                        marker += b" data-numbers-editor"
                    content = content.replace(b" data-tailnet-viewer>", marker + b">", 1)
                if self.path == "/" and getattr(self.server, "notice", None):
                    try:
                        if self.server.notice.approved(policy, device["id"]):
                            content = content.replace(b"</head>", PHONE_HEAD + b"</head>")
                    except (OSError, ValueError, KeyError, TypeError):
                        pass  # An unreadable notice policy must not interrupt viewing.
                return self.respond(200, content, mime)
            if not self.approved_request(policy, None):
                return self.respond(403)
            options = {"numbers": True} if numbers and NUMBERS.fullmatch(self.path) else {}
            status, data = fetch(self.path, mime, images, self.server.key, self.server.worker, **options)
            if self.path == "/api/state" and status == 200:
                state = json.loads(data)
                state["nightly_numbers"] = numbers and state.get("nightly_numbers") is True
                if not state["nightly_numbers"]:
                    state.pop("numbers_version", None)
                data = json.dumps(state, allow_nan=False).encode()
            if REVIEW.fullmatch(self.path) or options:
                current = grant(self.headers, read(self.server.policy), whois)
                if not current or current != device:
                    return self.respond(403)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, psutil.Error,
                subprocess.SubprocessError, HTTPException):
            return self.respond(503, b"Private viewer temporarily unavailable.")
        self.respond(status, data, mime)


def camera_sample(key, worker):
    """Bind health to the same verified household worker across the loopback read."""
    before = read(worker)
    status, data = fetch("/api/state", JSON, False, key, worker)
    after = read(worker)
    identity = [before["pid"], before["created"]]
    if (status != 200 or before["kind"] != "household" or after["kind"] != "household"
            or identity != [after["pid"], after["created"]]):
        raise ValueError("Collector changed or unavailable")
    state = json.loads(data)
    return identity, {k: state[k] for k in ("demo", "rooms", "sources", "source_health", "sample_checks")}


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 12

    def __init__(self, policy, key, worker):
        self.policy, self.key, self.worker = policy, key, worker
        self.files = assets()
        self.capacity = threading.BoundedSemaphore(12)
        super().__init__((LOCAL, VIEWER_PORT), Viewer)

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request, client_address):
        if not self.capacity.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            request.settimeout(5)
            super().process_request(request, client_address)
        except Exception:
            self.capacity.release()
            raise

    def process_request_thread(self, *args):
        try:
            super().process_request_thread(*args)
        finally:
            self.capacity.release()

    def handle_error(self, *_):
        pass  # No request or credential logs.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("policy", "key", "worker"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--morning-notices", type=Path, help="approved private iPhone notice directory")
    args = parser.parse_args()
    if os.name != "nt" or not all(p.is_absolute() for p in vars(args).values() if p):
        parser.error("Use Windows and absolute private file paths.")
    with Server(args.policy, args.key, args.worker) as viewer:
        stop = threading.Event()
        if args.morning_notices:
            sys.path.insert(0, str(WEB.parent))
            from morning_notice import MorningNotice

            def available(day):
                status, text = fetch("/api/mornings/" + day + ".txt", "text/plain", False, args.key, args.worker)
                return status == 200 and text.startswith(b"AmbientGuardian | Overnight activity\n")

            viewer.notice = MorningNotice(args.morning_notices, args.policy, whois, available)
            threading.Thread(target=viewer.notice.run, args=(stop,), daemon=True).start()
            threading.Thread(target=viewer.notice.camera.run, daemon=True,
                             args=(stop, lambda: camera_sample(args.key, args.worker))).start()
        try:
            viewer.serve_forever()
        finally:
            stop.set()
