"""Local viewer sessions and passkeys. The owner key is never put in a cookie."""
from contextlib import closing
from dataclasses import dataclass
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlsplit

from webauthn import (base64url_to_bytes, generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                     ResidentKeyRequirement, UserVerificationRequirement)


SESSION_SECONDS = 12 * 3600
CHALLENGE_SECONDS = 90
PASSKEY_ROUTES = {f"/api/passkeys/{purpose}/{step}": (purpose, step)
                  for purpose in ("register", "login") for step in ("options", "verify")}


class AuthError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Session:
    expires: float
    origin: str
    binding: str
    method: str


@dataclass(frozen=True)
class Challenge:
    expires: float
    origin: str
    binding: str
    purpose: str
    owner_session: str | None
    nonce: bytes


def trim(table, limit):
    now = time.monotonic()
    for key in list(table):
        if table[key].expires <= now:
            del table[key]
    if len(table) >= limit:
        del table[next(iter(table))]


class ViewerAuth:
    def __init__(self, token, port, path):
        key = token.encode("ascii")
        self.owner = hmac.digest(key, b"GuardianHub passkey owner v1", "sha256")
        self.cookie = "ag_viewer_" + hmac.digest(key, f"cookie:{port}".encode(), "sha256").hex()[:16]
        self.path = path
        self.sessions = {}
        self.challenges = {}
        self.lock = threading.Lock()

    def connect(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "posix" and self.path.parent.stat().st_mode & 0o077:
            raise PermissionError("Passkeys need an owner-only directory beside the viewer key.")
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        if os.name == "posix" and self.path.stat().st_mode & 0o077:
            raise PermissionError("Passkey credentials need an owner-only file.")
        db = sqlite3.connect(self.path, timeout=2)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS passkeys (
                owner BLOB, id TEXT, public_key BLOB NOT NULL, counter INTEGER NOT NULL,
                PRIMARY KEY(owner,id))""")
        except BaseException:
            db.close()
            raise
        return db

    def ids(self):
        if self.path is None or not self.path.exists():
            return []
        with closing(self.connect()) as db:
            return [row[0] for row in db.execute("SELECT id FROM passkeys WHERE owner=?", (self.owner,))]

    def supported(self, origin):
        return self.path is not None and urlsplit(origin).hostname == "localhost"

    def status(self, origin, method):
        supported = self.supported(origin)
        return {"authenticated": method is not None, "passkey_supported": supported,
                "passkey_registered": supported and bool(self.ids()),
                "can_register": supported and method == "key"}

    def method(self, cookie, origin, binding):
        with self.lock:
            current = self.sessions.get(cookie)
            if current is None or (current.origin, current.binding) != (origin, binding):
                return None
            if current.expires <= time.monotonic():
                del self.sessions[cookie]
                return None
            return current.method

    def read_cookie(self, headers):
        prefix = self.cookie + "="
        values = [field.strip()[len(prefix):] for line in headers.get_all("Cookie", [])
                  for field in line.split(";") if field.strip().startswith(prefix)]
        if len(values) == 1 and re.fullmatch(r"[A-Za-z0-9_-]{43}", values[0]):
            return values[0]
        return None

    def start(self, origin, binding, method, previous):
        self.logout(previous, origin, binding)
        with self.lock:
            trim(self.sessions, 128)
            cookie = secrets.token_urlsafe(32)
            self.sessions[cookie] = Session(time.monotonic() + SESSION_SECONDS, origin, binding, method)
            return cookie

    def logout(self, cookie, origin, binding):
        with self.lock:
            current = self.sessions.get(cookie)
            if current and (current.origin, current.binding) == (origin, binding):
                del self.sessions[cookie]

    def options(self, purpose, origin, binding, owner_session):
        if not self.supported(origin):
            raise AuthError(400, "Open the dashboard using localhost for passkeys.")
        ids = self.ids()
        descriptors = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(key)) for key in ids]
        fields = dict(rp_id="localhost", timeout=CHALLENGE_SECONDS * 1000)
        verification = UserVerificationRequirement.REQUIRED
        if purpose == "login":
            if not ids:
                raise AuthError(409, "Unlock with the viewer key to add your first passkey.")
            options = generate_authentication_options(**fields, allow_credentials=descriptors,
                                                      user_verification=verification)
        else:
            selection = AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,
                                                      require_resident_key=True, user_verification=verification)
            options = generate_registration_options(**fields, rp_name="AmbientGuardian", user_name="Dashboard viewer",
                                                    user_id=self.owner, exclude_credentials=descriptors,
                                                    authenticator_selection=selection)
        with self.lock:
            trim(self.challenges, 128)
            handle = secrets.token_urlsafe(32)
            self.challenges[handle] = Challenge(time.monotonic() + CHALLENGE_SECONDS, origin, binding,
                                               purpose, owner_session, options.challenge)
        return {"challenge_id": handle, "publicKey": json.loads(options_to_json(options))}

    def verify(self, purpose, origin, binding, owner_session, payload):
        handle, credential = payload.get("challenge_id"), payload.get("credential")
        if not isinstance(handle, str) or not isinstance(credential, dict):
            raise AuthError(400, "Provide the passkey response and its challenge.")
        with self.lock:
            pending = self.challenges.pop(handle, None)
        if (pending is None or pending.expires <= time.monotonic() or
            (pending.purpose, pending.binding, pending.origin, pending.owner_session)
                != (purpose, binding, origin, owner_session)):
            raise AuthError(401, "The passkey request expired or changed. Please try again.")
        fields = dict(credential=credential, expected_origin=origin, expected_rp_id="localhost",
                      expected_challenge=pending.nonce, require_user_verification=True)
        try:
            if purpose == "register":
                result = verify_registration_response(**fields)
                ident = bytes_to_base64url(result.credential_id)
                with closing(self.connect()) as db, db:
                    db.execute("INSERT INTO passkeys VALUES (?,?,?,?)",
                               (self.owner, ident, result.credential_public_key, result.sign_count))
            else:
                with closing(self.connect()) as db, db:
                    ident = credential.get("id")
                    if not isinstance(ident, str):
                        raise ValueError
                    row = db.execute("SELECT public_key,counter FROM passkeys WHERE owner=? AND id=?",
                                     (self.owner, ident)).fetchone()
                    if not row:
                        raise ValueError
                    handle = credential["response"].get("userHandle")
                    if handle is not None and handle != bytes_to_base64url(self.owner):
                        raise ValueError
                    result = verify_authentication_response(**fields, credential_public_key=row[0],
                                                            credential_current_sign_count=row[1])
                    changed = db.execute("UPDATE passkeys SET counter=? WHERE owner=? AND id=? AND counter=?",
                                         (result.new_sign_count, self.owner, ident, row[1])).rowcount
                    if changed != 1:
                        raise ValueError
        except sqlite3.IntegrityError:
            raise AuthError(409, "That passkey is already registered.") from None
        except (WebAuthnException, KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
            raise AuthError(401, "The passkey could not be verified. Please try again.") from None


def browser_binding(headers):
    values = headers.get_all("X-Guardian-Browser", [])
    if len(values) == 1 and re.fullmatch(r"[0-9a-f]{64}", values[0]):
        return values[0]
    return None
