"""Optional Windows viewer behind private Tailscale Serve. Never starts the hub."""
import argparse
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import threading

import psutil


LOCAL = "127.0.0.1"
HUB_PORT = 8765
VIEWER_PORT = 18765
TAILSCALE = r"C:\Program Files\Tailscale\tailscale.exe"
WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
IMAGE = re.compile(r"/api/events/[0-9a-f]{24}/image")
REPORT = re.compile(r"/api/mornings/[0-9]{4}-[0-9]{2}-[0-9]{2}\.txt")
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


def grant(headers, policy, identify):
    """Return an enrolled device's permissions, or None to deny the request."""
    def one(name, value):
        return headers.get_all(name, []) == [value]

    host, login = policy["host"], policy["login"]
    if (not one("Host", host) or not one("X-Forwarded-Host", host)
            or not one("X-Forwarded-Proto", "https") or not one("Tailscale-User-Login", login)
            or "Tailscale-Funnel-Request" in headers or "Authorization" in headers
            or ("Origin" in headers and not one("Origin", "https://" + host))
            or "Transfer-Encoding" in headers
            or ("Content-Length" in headers and not one("Content-Length", "0"))):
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


def route(target, images):
    if len(target) > 4096 or not re.fullmatch(r"[!-~]+", target) or "#" in target:
        return None
    if target in STATIC:
        return STATIC[target][1]
    if target == "/api/state" or target.partition("?")[0] in ("/api/overnight", "/api/events"):
        return JSON
    if REPORT.fullmatch(target):
        return "text/plain"
    if images and IMAGE.fullmatch(target):
        return "image/jpeg"
    return None


def assets():
    files = {k: (WEB / filename).read_bytes() for k, (filename, _) in STATIC.items()}
    tag = b'<html lang="en">'
    if files["/"].count(tag) != 1:
        raise ValueError("Unexpected dashboard template")
    files["/"] = files["/"].replace(tag, b'<html lang="en" data-tailnet-viewer>')
    return files


def fetch(target, mime, images, key_file, worker_file):
    upstream = HTTPConnection(LOCAL, HUB_PORT, timeout=10)
    try:
        upstream.connect()
        if not worker_peer(upstream.sock, worker_file):
            raise OSError("Dashboard worker unavailable")
        token = key_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,256}", token):
            raise ValueError("Invalid viewer configuration")
        # No incoming request headers, cookies, redirects or methods are relayed.
        upstream.request("GET", target, headers={"Authorization": "Bearer " + token})
        response = upstream.getresponse()
        if response.status != 200:
            return (response.status if response.status in (400, 404, 422) else 503), b""
        if response.headers.get_content_type() != mime:
            raise ValueError("Unexpected reply type")
        data = response.read(MAX_REPLY + 1)
        if len(data) > MAX_REPLY or len(data) != int(response.headers["Content-Length"]):
            raise ValueError("Unexpected reply size")
        if not images and target.partition("?")[0] in ("/api/state", "/api/events"):
            document = json.loads(data)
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
        self.send_header("Content-Type", mime if mime == "image/jpeg" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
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
        # Drain small rejected bodies before closing on Windows.
        size = self.headers.get("Content-Length", "")
        if re.fullmatch(r"[0-9]{1,5}", size) and int(size) <= 16384:
            self.rfile.read(int(size))
        self.respond(405)

    def do_GET(self):
        try:
            if not serve_peer(self.connection):
                return self.respond(403)
            device = grant(self.headers, read(self.server.policy), whois)
            if device is None:
                return self.respond(403, b"Access requires an approved Tailscale device.")
            images = device.get("images") is True
            mime = route(self.path, images)
            if mime is None:
                return self.respond(404)
            if self.path in STATIC:
                return self.respond(200, self.server.files[self.path], mime)
            if (self.headers.get_all("X-Guardian-Viewer", []) != ["1"] or
                    self.headers.get_all("Sec-Fetch-Site", ["same-origin"]) != ["same-origin"]):
                return self.respond(403)
            status, data = fetch(self.path, mime, images, self.server.key, self.server.worker)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, psutil.Error,
                subprocess.SubprocessError, HTTPException):
            return self.respond(503, b"Private viewer temporarily unavailable.")
        self.respond(status, data, mime)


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
    args = parser.parse_args()
    if os.name != "nt" or not all(p.is_absolute() for p in vars(args).values()):
        parser.error("Use Windows and absolute private file paths.")
    with Server(args.policy, args.key, args.worker) as viewer:
        viewer.serve_forever()
