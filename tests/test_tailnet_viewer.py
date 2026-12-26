"""Test the private viewer without a tailnet, a real hub or household data."""
from email.message import Message
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from hub import tailnet_viewer as viewer


HOST = "example.test"
LOGIN = "owner@example.test"
ADDRESS = "192.0.2.30"
POLICY = {"host": HOST, "login": LOGIN, "user": 123,
          "addresses": {ADDRESS: {"id": "test-device", "images": True}}}
HEADERS = {"Host": HOST, "Tailscale-User-Login": LOGIN, "X-Forwarded-Host": HOST,
           "X-Forwarded-Proto": "https", "X-Forwarded-For": ADDRESS, "X-Guardian-Viewer": "1"}
IDENTITY = {"Node": {"StableID": "test-device", "User": 123},
            "UserProfile": {"ID": 123, "LoginName": LOGIN}}
IMAGE = "/api/events/" + "a"*24 + "/image"


def headers(**changes):
    result = Message()
    for k, v in {**HEADERS, **changes}.items():
        result[k] = v
    return result


class TailnetViewerTest(unittest.TestCase):
    def test_only_service_or_its_daemon_child_can_supply_proxy_headers(self):
        with (patch.object(viewer.psutil, "win_service_get", create=True) as service,
              patch.object(viewer, "peer_pid") as peer,
              patch.object(viewer.psutil, "Process") as process):
            service.return_value.pid.return_value = 100
            peer.return_value = 100
            self.assertTrue(viewer.serve_peer(None))
            peer.return_value = 101
            process.return_value.ppid.return_value = 100
            process.return_value.name.return_value = "tailscaled.exe"
            self.assertTrue(viewer.serve_peer(None))
            process.return_value.ppid.return_value = 102
            self.assertFalse(viewer.serve_peer(None))
            process.return_value.ppid.return_value = 100
            process.return_value.name.return_value = "other.exe"
            self.assertFalse(viewer.serve_peer(None))
            peer.return_value = None
            self.assertFalse(viewer.serve_peer(None))

    def test_identity_matches_account_node_and_address(self):
        check = Mock(return_value=IDENTITY)
        self.assertTrue(viewer.grant(headers(), POLICY, check)["images"])
        check.assert_called_once_with(ADDRESS)
        for bad in ({"StableID": "replacement"}, {"Tags": ["tag:test"]}, {"User": 999}):
            check.return_value = {**IDENTITY, "Node": {**IDENTITY["Node"], **bad}}
            self.assertIsNone(viewer.grant(headers(), POLICY, check))
        check.return_value = {**IDENTITY, "UserProfile": {"ID": 99, "LoginName": LOGIN}}
        self.assertIsNone(viewer.grant(headers(), POLICY, check))
        self.assertIsNone(viewer.grant(headers(), {**POLICY, "addresses": {}}, check))

    def test_ambiguous_wrong_or_missing_proxy_metadata(self):
        check = Mock(return_value=IDENTITY)
        for k in ("Host", "Tailscale-User-Login", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Forwarded-For"):
            h = headers()
            h[k] = HEADERS[k]
            self.assertIsNone(viewer.grant(h, POLICY, check))
            del h[k]
            self.assertIsNone(viewer.grant(h, POLICY, check))
        for k, v in (("Host", "other.test"), ("X-Forwarded-For", "192.0.2.31"),
                     ("Tailscale-Funnel-Request", "?1"), ("Origin", "https://other.test"),
                     ("Tailscale-User-Login", "other@example.test"), ("X-Forwarded-Proto", "http"),
                     ("Authorization", "Bearer ignored")):
            self.assertIsNone(viewer.grant(headers(**{k: v}), POLICY, check))
        check.assert_not_called()

    def test_limit_data_and_paths(self):
        self.assertIsNone(viewer.route(IMAGE, False))
        self.assertEqual(viewer.route(IMAGE, True), "image/jpeg")
        for path in ("/api/settings", "/api/session", "/api/passkeys/login/options",
                     "/api/mornings/index", "/api/mornings/../other.txt", "/v1/frame", "/private",
                     "/api/events/abcd/image", "/api/events?room=a\nb"):
            self.assertIsNone(viewer.route(path, True))
        for path in ("/api/state", "/api/events?group=sightings", "/api/overnight?start=1&end=2"):
            self.assertEqual(viewer.route(path, False), viewer.JSON)
        self.assertEqual(viewer.route("/api/mornings/2030-02-01.txt", False), "text/plain")
        self.assertEqual(viewer.route("/api/mornings/2030-02-01/context", False), viewer.JSON)
        self.assertIsNone(viewer.route("/api/mornings/2030-02-01/context?new=1", True))

    def test_key_only_to_expected_worker_and_no_stills_when_withdrawn(self):
        key = Mock()
        key.read_text.return_value = "X"*43
        body = json.dumps({"sources": [{"event_images": True}], "events": [
            {"has_image": True, "image_id": "test", "image_at": "example"}]}).encode()
        with patch.object(viewer, "HTTPConnection") as http, patch.object(viewer, "worker_peer") as worker:
            client = http.return_value
            response = client.getresponse.return_value
            response.status, response.headers = 200, Message()
            response.headers["Content-Type"] = "application/json"
            response.headers["Content-Length"] = str(len(body))
            response.read.return_value = body
            worker.return_value = False
            with self.assertRaises(OSError):
                viewer.fetch("/api/state", viewer.JSON, False, key, None)
            client.request.assert_not_called()
            key.read_text.assert_not_called()
            worker.return_value = True
            status, data = viewer.fetch("/api/state", viewer.JSON, False, key, None)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(data), {"sources": [{"event_images": False}],
                                               "events": [{"has_image": False}]})
            client.request.assert_called_once_with("GET", "/api/state", headers={"Authorization": "Bearer " + "X"*43})
            self.assertEqual(viewer.fetch("/api/state", viewer.JSON, True, key, None), (200, body))

    def test_http_read_only_and_revocation_on_next_request(self):
        with (tempfile.TemporaryDirectory() as tmp,
              ThreadingHTTPServer((viewer.LOCAL, 0), viewer.Viewer) as server,
              patch.object(viewer, "serve_peer", return_value=True) as trusted,
              patch.object(viewer, "whois", return_value=IDENTITY) as check,
              patch.object(viewer, "fetch", return_value=(200, b"sample text")) as fetch):
            server.policy = Path(tmp) / "policy.json"
            server.policy.write_text(json.dumps(POLICY))
            server.key, server.worker = None, None
            server.files = viewer.assets()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def request(path, status, method="GET", fields=HEADERS, body=None):
                with self.subTest(path=path, status=status):
                    client = HTTPConnection(viewer.LOCAL, server.server_port, timeout=3)
                    try:
                        client.request(method, path, headers=fields, body=body)
                        response = client.getresponse()
                        self.assertEqual(response.status, status)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertIsNone(response.getheader("Set-Cookie"))
                        return response.read()
                    finally:
                        client.close()
            try:
                self.assertIn(b"data-tailnet-viewer", request("/", 200))
                for path in ("/snapshot.js", "/briefing.js"):
                    self.assertEqual(request(path, 200), server.files[path])
                request("/api/settings", 405, "POST")
                request("/api/session", 404)
                request("/api/state", 403, fields={**HEADERS, "X-Guardian-Viewer": ""})
                request("/api/state", 403, fields={**HEADERS, "Sec-Fetch-Site": "cross-site"})
                fetch.assert_not_called()
                report = "/api/mornings/2030-02-01.txt"
                self.assertEqual(request(report, 200), b"sample text")
                fetch.assert_called_once_with(report, "text/plain", True, None, None)
                # The viewer handles this one destination locally, never via the hub.
                body = b'{"subscription":null}'
                fields = {**HEADERS, "Origin": "https://" + HOST, "Content-Type": "application/json"}
                server.notice = Mock()
                server.notice.approved.return_value = False
                self.assertNotIn(viewer.PHONE_HEAD, request("/", 200))
                request("/api/notice", 403)
                request("/api/notice", 403, "POST", fields, body)
                server.notice.approved.return_value = True
                self.assertIn(viewer.PHONE_HEAD, request("/", 200))
                for bad in ({"Origin": "null"}, {"Origin": "https://other.test"},
                            {"Sec-Fetch-Site": "cross-site"}, {"X-Guardian-Viewer": ""}):
                    request("/api/notice", 403, "POST", {**fields, **bad}, body)
                request("/api/notice", 403, "POST", {k: v for k, v in fields.items() if k != "Origin"}, body)
                request("/api/notice", 400, "POST", fields, b"null")
                server.notice.status.assert_not_called()
                server.notice.status.return_value = {"active": False, "public_key": "test"}
                self.assertFalse(json.loads(request("/api/notice", 200))["active"])
                request("/api/notice", 200, "POST", fields, body)
                server.notice.status.assert_called_with("test-device", {"subscription": None})
                trusted.return_value = False
                request(report, 403)
                trusted.return_value = True
                check.side_effect = OSError()
                request(report, 503)
                check.side_effect = None
                server.policy.write_text(json.dumps({**POLICY, "addresses": {}}))
                request(report, 403)
                self.assertEqual(fetch.call_count, 1)
            finally:
                server.shutdown()
                thread.join()
