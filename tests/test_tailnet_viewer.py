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
REVIEW = IMAGE.replace("/image", "/review")
DIRECTION = "/api/mornings/2030-02-01/direction/left/" + "a"*32
CORRECTION = "/api/mornings/2030-02-01/correction"
CHANGE = {"date": "2030-01-31", "version": "a"*64, "bedtime": "23:37", "start": None}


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
        for path in (DIRECTION, DIRECTION.replace("/left/", "/right/")):
            self.assertIsNone(viewer.route(path, False))
            self.assertEqual(viewer.route(path, True), viewer.JSON)
            with self.assertRaises(ValueError):
                viewer.fetch(path, viewer.JSON, False, None, None)
        for bad in (DIRECTION+"?id=test", DIRECTION[:-1], DIRECTION.replace("/left/", "/up/")):
            self.assertIsNone(viewer.route(bad, True))
        self.assertIsNone(viewer.route(REVIEW, False))
        self.assertIsNone(viewer.route(REVIEW + "?a=b", True))
        self.assertEqual(viewer.route(REVIEW, True), viewer.JSON)
        with self.assertRaises(ValueError):
            viewer.fetch(REVIEW, viewer.JSON, False, None, None)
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

            path = "/api/mornings/2030-02-01/context"
            payload = json.dumps({"digest": "test", "directionChecks": [{"token": "test"}],
                                  "stills": {"trip0": [{"id": "private"}]}}).encode()
            response.headers.replace_header("Content-Length", str(len(payload)))
            response.read.return_value = payload
            self.assertEqual(json.loads(viewer.fetch(path, viewer.JSON, False, key, None)[1]), {"digest": "test"})
            self.assertNotIn("X-Guardian-Still-Index", client.request.call_args.kwargs["headers"])
            self.assertEqual(viewer.fetch(path, viewer.JSON, True, key, None), (200, payload))
            self.assertEqual(client.request.call_args.kwargs["headers"]["X-Guardian-Still-Index"], "1")

            self.assertEqual(viewer.fetch(DIRECTION, viewer.JSON, True, key, None), (200, payload))
            self.assertEqual(client.request.call_args.kwargs["headers"]["X-Guardian-Still-Index"], "1")

    def test_correction_worker_identity_and_private_errors(self):
        key = Mock()
        key.read_text.return_value = "X"*43
        body = json.dumps(CHANGE).encode()
        with patch.object(viewer, "HTTPConnection") as http, patch.object(viewer, "worker_peer") as worker:
            def post(path=CORRECTION):
                return viewer.fetch(path, viewer.JSON, False, key, None, correction=body)
            with self.assertRaises(ValueError):
                post("/api/settings")
            http.assert_not_called()
            worker.return_value = False
            with self.assertRaises(OSError):
                post()
            client = http.return_value
            client.request.assert_not_called()
            key.read_text.assert_not_called()
            worker.return_value = True
            response = client.getresponse.return_value
            response.status, response.headers = 200, Message()
            response.headers["Content-Type"] = viewer.JSON
            response.headers["Content-Length"] = "2"
            response.read.return_value = b"{}"
            self.assertEqual(post(), (200, b"{}"))
            client.request.assert_called_once_with("POST", CORRECTION, body=body,
                                                   headers={"Authorization": "Bearer " + "X"*43,
                                                            "Content-Type": viewer.JSON})
            directions = CORRECTION.replace("correction", "directions")
            with self.assertRaises(ValueError):
                post(directions)
            self.assertEqual(viewer.fetch(directions, viewer.JSON, True, key, None, correction=body), (200, b"{}"))
            sent = client.request.call_args.kwargs["headers"]
            self.assertEqual((sent["X-Guardian-Outing-Editor"], sent["X-Guardian-Still-Index"]), ("1", "1"))
            response.read.return_value = b"private error"
            for code in (400, 403, 404, 409, 503, 302, 500):
                response.status = code
                self.assertEqual(post(), (code if code in (400, 403, 404, 409) else 503, b""))

    def test_http_corrections_opt_in_validation_and_revocation(self):
        with (tempfile.TemporaryDirectory() as tmp,
              ThreadingHTTPServer((viewer.LOCAL, 0), viewer.Viewer) as server,
              patch.object(viewer, "serve_peer", return_value=True) as trusted,
              patch.object(viewer, "whois", return_value=IDENTITY) as identity,
              patch.object(viewer, "fetch", return_value=(200, b"{}")) as fetch):
            server.policy = Path(tmp) / "policy.json"
            server.key, server.worker = None, None
            server.files = viewer.assets()
            server.notice = Mock()
            server.notice.approved.return_value = True
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            fields = {**HEADERS, "Origin": "https://" + HOST, "Content-Type": viewer.JSON}
            payload = json.dumps(CHANGE).encode()

            def policy(**options):
                device = {**POLICY["addresses"][ADDRESS], **options}
                server.policy.write_text(json.dumps({**POLICY, "addresses": {ADDRESS: device}}))

            def request(status, path=CORRECTION, method="POST", headers=fields, body=payload, referrer=None):
                client = HTTPConnection(viewer.LOCAL, server.server_port, timeout=3)
                try:
                    client.request(method, path, headers=headers, body=body if method == "POST" else None)
                    response = client.getresponse()
                    self.assertEqual(response.status, status)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    if referrer:
                        self.assertEqual(response.getheader("Referrer-Policy"), referrer)
                    return response.read()
                finally:
                    client.close()
            try:
                for options in ({}, {"corrections": False}, {"corrections": 1}, {"corrections": "true"}):
                    policy(**options)
                    self.assertNotIn(b"data-routine-editor", request(200, "/", "GET"))
                    request(403)
                policy(corrections=True, images=False)
                page = request(200, "/", "GET")
                self.assertIn(b"data-tailnet-viewer data-routine-editor", page)
                self.assertIn(viewer.PHONE_HEAD, page)
                server.notice.approved.return_value = False
                self.assertNotIn(viewer.PHONE_HEAD, request(200, "/", "GET", referrer="same-origin"))
                request(404, method="GET")
                for path in ("/api/settings", "/api/session", CORRECTION + "?x", CORRECTION + "/"):
                    request(405, path)
                for name in ("Origin", "X-Guardian-Viewer"):
                    request(403, headers={k: v for k, v in fields.items() if k != name})
                for bad in ({"Origin": "https://other.test"}, {"Sec-Fetch-Site": "cross-site"},
                            {"Transfer-Encoding": "identity", "Content-Length": str(len(payload))},
                            {"Authorization": "Bearer test"}, {"origin": fields["Origin"]}):
                    request(403, headers={**fields, **bad})
                request(400, headers={**fields, "Content-Type": "text/plain"})
                request(400, headers={**fields, "content-type": viewer.JSON})
                request(400, CORRECTION.replace("02-01", "02-30"))
                for invalid in (b"", b"null", b"\xff", b"{}", payload.ljust(1025),
                                payload[:-1] + b',"start":null}', payload[:-1] + b',"arrival":null,"arrival":"00:15"}'):
                    request(400, body=invalid)
                for edit in ({"extra": True}, {"date": "2030-02-29"}, {"date": "20300131"},
                             {"bedtime": "24:00"}, {"start": 7}, {"start": "7:60"},
                             {"arrival": "24:00"}, {"arrival": True}, {"arrival": "11:75"},
                             {"version": "a"*63}, {"version": "F"*64}):
                    request(400, body=json.dumps({**CHANGE, **edit}).encode())
                trusted.return_value = False
                request(403)
                trusted.return_value = True
                identity.side_effect = OSError()
                request(503)
                identity.side_effect = None
                fetch.assert_not_called()
                self.assertEqual(request(200, body=payload.ljust(1024)), b"{}")
                fetch.assert_called_once_with(CORRECTION, viewer.JSON, False, None, None,
                                              correction=json.dumps(CHANGE, separators=(",", ":")).encode())
                for arrival in ("00:15", None):
                    edit = dict(CHANGE, arrival=arrival)
                    self.assertEqual(request(200, body=json.dumps(edit).encode()), b"{}")
                    self.assertEqual(json.loads(fetch.call_args.kwargs["correction"]), edit)
                policy()
                request(403, body=json.dumps(dict(CHANGE, arrival="23:57")).encode())
                self.assertNotIn(b"data-routine-editor", request(200, "/", "GET", referrer="no-referrer"))
                self.assertEqual(fetch.call_count, 3)
                outing = CORRECTION.replace("correction", "outing")
                decision = dict(date="2030-02-01", outing="b"*64, version="c"*64, assessment="bathroom")
                policy(corrections=True)
                request(403, outing, body=json.dumps(decision).encode())
                policy(outing_reviews=True)
                self.assertIn(b"data-outing-editor", request(200, "/", "GET", referrer="same-origin"))
                request(403)  # The inverse grant cannot edit routine times.
                for change in ({"date": "2030-02-02"}, {"assessment": "home"}, {"name": "x"},
                               {"version": "2"}, {"outing": 3}, {"assessment": []}):
                    request(400, outing, body=json.dumps({**decision, **change}).encode())
                request(403, outing, headers={**fields, "Origin": "https://another.test"},
                        body=json.dumps(decision).encode())
                self.assertEqual(fetch.call_count, 3)
                request(200, outing, body=json.dumps(decision).encode())
                self.assertEqual(json.loads(fetch.call_args.kwargs["correction"]), decision)
                policy()
                request(403, outing, body=json.dumps(decision).encode())
                directions = CORRECTION.replace("correction", "directions")
                ticket = "b" + "2"*10 + "." + "x"*43
                bundle = dict(date="2030-02-01", version="d"*64, side="left", receipts=[ticket]*12)
                encoded = json.dumps(bundle).encode()
                fetch.reset_mock()
                self.assertLessEqual(len(encoded), 1024)
                for grants in (dict(images=True), dict(images=False, outing_reviews=True), dict(corrections=True)):
                    policy(**grants)
                    request(403, directions, body=encoded)
                policy(images=True, outing_reviews=True)
                request(404, directions, "GET")
                request(403, directions, body=encoded, headers={**fields, "Origin": "https://other.test"})
                request(405, directions+"?x", body=encoded)
                for edit in ({"date": "2030-02-02"}, {"side": None}, {"side": "back"}, {"receipts": []},
                             {"receipts": [ticket]*13}, {"receipts": [False]}, {"receipts": [""]},
                             {"photos": []}, {"version": "short"}):
                    request(400, directions, body=json.dumps({**bundle, **edit}).encode())
                request(400, directions, body=encoded[:-1] + b',"side":"right"}')
                fetch.assert_not_called()
                request(200, directions, body=encoded)
                self.assertEqual(fetch.call_args.args, (directions, viewer.JSON, True, None, None))
                self.assertEqual(json.loads(fetch.call_args.kwargs["correction"]), bundle)
                request(200, directions, body=json.dumps(dict(bundle, side=None, receipts=[])).encode())
                numbers = "/api/nightly-numbers"
                sample = numbers + "/2031-02-03"
                control = dict(action="clear", revision="a"*32)
                reset = json.dumps(control).encode()
                fetch.reset_mock()
                for fields2 in (dict(outing_reviews=True, corrections=True), dict(manage_numbers=True),
                                dict(nightly_numbers=1, manage_numbers=True)):
                    policy(**fields2)
                    request(404, sample, "GET")
                    request(403, numbers, body=reset)
                policy(nightly_numbers=True, manage_numbers=1, images=False)
                request(403, numbers, body=reset)
                self.assertNotIn(b"data-numbers-editor", request(200, "/", "GET"))
                request(404, sample+"?all=1", "GET")
                fetch.assert_not_called()
                request(200, sample, "GET")
                fetch.assert_called_once_with(sample, viewer.JSON, False, None, None, numbers=True)
                policy(nightly_numbers=True, manage_numbers=True)
                self.assertIn(b"data-numbers-editor", request(200, "/", "GET", referrer="same-origin"))
                for invalid in (dict(action="delete"), dict(revision="old"), dict(extra=True)):
                    request(400, numbers, body=json.dumps({**control, **invalid}).encode())
                request(403, numbers, headers={**fields, "Origin": "https://another.test"}, body=reset)
                request(400, numbers, body=b'{"revision":3,"revision":5}')
                request(405, sample, body=reset)
                self.assertEqual(fetch.call_count, 1)
                request(200, numbers, body=reset)
                self.assertEqual(json.loads(fetch.call_args.kwargs["correction"]), control)
                self.assertTrue(fetch.call_args.kwargs["numbers"])
                with patch.object(viewer, "read", side_effect=[viewer.read(server.policy), POLICY]):
                    self.assertEqual(request(403, numbers, body=reset), b"")
                policy()
                request(403, numbers, body=reset)
                fetch.return_value = (200, b'{"nightly_numbers":true,"numbers_version":"private"}')
                self.assertEqual(json.loads(request(200, "/api/state", "GET")), {"nightly_numbers": False})
            finally:
                server.shutdown()
                thread.join()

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
                for path in ("/snapshot.js", "/briefing.js", "/numbers.js"):
                    self.assertEqual(request(path, 200), server.files[path])
                request("/api/settings", 405, "POST")
                request("/api/session", 404)
                request("/api/state", 403, fields={**HEADERS, "X-Guardian-Viewer": ""})
                request("/api/state", 403, fields={**HEADERS, "Sec-Fetch-Site": "cross-site"})
                fetch.assert_not_called()
                report = "/api/mornings/2030-02-01.txt"
                self.assertEqual(request(report, 200), b"sample text")
                fetch.assert_called_once_with(report, "text/plain", True, None, None)
                self.assertEqual(request(REVIEW, 200), b"sample text")
                fetch.assert_called_with(REVIEW, viewer.JSON, True, None, None)
                # A grant withdrawn during a slow replay suppresses the reply.
                denied = json.loads(json.dumps(POLICY))
                denied["addresses"][ADDRESS]["images"] = False
                with patch.object(viewer, "read", side_effect=[POLICY, denied]):
                    self.assertEqual(request(REVIEW, 403), b"")
                with patch.object(viewer, "read", return_value=denied):
                    self.assertEqual(request(REVIEW, 404), b"")
                self.assertEqual(fetch.call_count, 3)  # report and two initially granted replays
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
                self.assertEqual(fetch.call_count, 3)
            finally:
                server.shutdown()
                thread.join()
