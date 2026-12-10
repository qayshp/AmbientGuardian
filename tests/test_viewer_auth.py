"""Exercise dashboard cookies and WebAuthn with a disposable signing key."""
import hashlib
import http.client
import json
from pathlib import Path
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64

from hub.dashboard import DashboardServer
from hub.viewer_auth import SESSION_SECONDS


class TestAuthenticator:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = secrets.token_bytes(32)

    def response(self, opts, origin, register, *, counter=0, verified=True):
        client_data = json.dumps({"type": "webauthn.create" if register else "webauthn.get",
                                  "challenge": opts["publicKey"]["challenge"], "origin": origin}).encode()
        flags = 1 | (4 if verified else 0) | (64 if register else 0)
        data = hashlib.sha256(b"localhost").digest() + bytes([flags]) + counter.to_bytes(4, "big")
        response = {"clientDataJSON": b64(client_data)}
        if register:
            pub = self.key.public_key().public_numbers()
            cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: pub.x.to_bytes(32, "big"), -3: pub.y.to_bytes(32, "big")})
            data += bytes(16) + len(self.credential_id).to_bytes(2, "big") + self.credential_id + cose
            response["attestationObject"] = b64(cbor2.dumps({"fmt": "none", "authData": data, "attStmt": {}}))
        else:
            signed = data + hashlib.sha256(client_data).digest()
            response.update(authenticatorData=b64(data), signature=b64(self.key.sign(signed, ec.ECDSA(hashes.SHA256()))))
        return {"challenge_id": opts["challenge_id"], "credential": {"type": "public-key", "id": b64(self.credential_id),
                "rawId": b64(self.credential_id), "clientExtensionResults": {}, "response": response}}


class ViewerAuthTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "auth" / "passkeys.sqlite3"
        self.token = secrets.token_urlsafe(32)
        self.cookie = ""
        self.binding = secrets.token_hex(32)
        self.start_server()
        self.addCleanup(self.stop_server)

    def start_server(self, port=0):
        self.server = DashboardServer(port, None, self.token, passkeys_path=self.path)
        self.port = self.server.server_port
        self.hostname = f"localhost:{self.port}"
        self.origin = "http://" + self.hostname
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        self.thread.start()

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def restart(self):
        self.stop_server()
        self.start_server(self.port)

    def request(self, path, payload=None, *, headers=None, token=False):
        base = {"Host": self.hostname, "X-Guardian-Browser": self.binding, "Cookie": self.cookie}
        if token:
            base["Authorization"] = "Bearer " + self.token
        if payload is not None:
            base.update({"Origin": self.origin, "Content-Type": "application/json"})
        for name, value in (headers or {}).items():
            if value is None:
                base.pop(name, None)
            else:
                base[name] = value
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("POST" if payload is not None else "GET", path,
                         body=json.dumps(payload) if payload is not None else None, headers=base)
            resp = conn.getresponse()
            result = json.loads(resp.read())
            set_cookie = resp.getheader("Set-Cookie")
            if set_cookie:
                self.cookie = set_cookie.split(";")[0]
            return resp.status, result, set_cookie
        finally:
            conn.close()

    def session(self, **kwargs):
        code, state, _ = self.request("/api/session", **kwargs)
        self.assertEqual(code, 200, state)
        return state

    def options(self, action):
        code, body, _ = self.request(f"/api/passkeys/{action}/options", {})
        self.assertEqual(code, 200, body)
        return body

    def test_cookie_refresh_logout_origin_binding_and_expiry(self):
        self.assertFalse(self.session()["authenticated"])
        self.assertEqual(self.request("/api/session", {}, token=True, headers={"Origin": None})[0], 403)
        code, state, cookie = self.request("/api/session", {}, token=True)
        self.assertEqual(code, 200)
        self.assertTrue(state["can_register"])
        for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/api"):
            self.assertIn(flag, cookie)
        for persistence in ("Expires=", "Max-Age=", self.token):
            self.assertNotIn(persistence, cookie)
        self.assertTrue(self.session()["authenticated"])
        self.assertFalse(self.session(headers={"Host": "localhost:8760"})["authenticated"])
        self.assertFalse(self.session(headers={"X-Guardian-Browser": secrets.token_hex(32)})["authenticated"])
        self.assertFalse(self.session(headers={"X-Guardian-Browser": None})["authenticated"])
        self.assertFalse(self.session(headers={"Host": f"127.0.0.1:{self.port}"})["passkey_supported"])
        self.assertEqual(self.request("/api/session/logout", {}, headers={"Origin": "http://foreign.example"})[0], 403)
        self.assertTrue(self.session()["authenticated"])
        previous = self.cookie
        self.assertEqual(self.request("/api/session/logout", {})[0], 200)
        self.assertFalse(self.session(headers={"Cookie": previous})["authenticated"])
        with patch("hub.viewer_auth.time.monotonic", return_value=1):
            self.session(payload={}, token=True)
        with patch("hub.viewer_auth.time.monotonic", return_value=SESSION_SECONDS+1):
            self.assertFalse(self.session()["authenticated"])

    def test_enrollment_signature_counter_key_rotation_and_restart(self):
        self.assertEqual(self.request("/api/passkeys/register/options", {})[0], 403)
        self.session(payload={}, token=True)
        fake = TestAuthenticator()
        opts = self.options("register")
        self.assertEqual(opts["publicKey"]["authenticatorSelection"]["userVerification"], "required")
        self.assertEqual(self.request("/api/passkeys/register/verify", fake.response(opts, self.origin, True))[0], 200)
        self.assertTrue(self.session()["passkey_registered"])
        self.restart()
        self.assertFalse(self.session()["authenticated"])
        opts = self.options("login")
        self.assertEqual(self.request("/api/passkeys/login/verify", fake.response(opts, self.origin, False,
                                                                                verified=False))[0], 401)
        opts = self.options("login")
        response = fake.response(opts, self.origin, False, counter=1)
        self.assertEqual(self.request("/api/passkeys/login/verify", response)[0], 200)
        self.assertEqual(self.request("/api/passkeys/login/verify", response)[0], 401)
        self.assertTrue(self.session()["authenticated"])
        self.assertFalse(self.session()["can_register"])
        self.assertEqual(self.request("/api/passkeys/register/options", {})[0], 403)
        opts = self.options("login")
        self.assertEqual(self.request("/api/passkeys/login/verify", fake.response(opts, self.origin, False,
                                                                                counter=1))[0], 401)
        self.token = secrets.token_urlsafe(32)
        self.restart()
        self.assertFalse(self.session()["authenticated"])
        self.assertFalse(self.session()["passkey_registered"])
        self.assertEqual(self.request("/api/passkeys/login/options", {})[0], 409)
