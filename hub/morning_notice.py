"""Single-device push enrollment and the independent dated morning reminder."""
import base64
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


TITLE = "AmbientGuardian"
BODY = "Your morning report is ready. Tap to read it."
ROUTE = "/#morning="
ZONE = "America/Los_Angeles"
CONTACT = "https://github.com/qayshp/AmbientGuardian/issues"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    # The parent is an owner-only directory on the viewer host.
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with f:
            f.write(json.dumps(value, allow_nan=False).encode())
            f.flush()
            os.fsync(f.fileno())
        Path(f.name).replace(path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def create_key(path):
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    with path.open("xb") as stream:
        stream.write(pem)


def public_key(path):
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def checked_subscription(value):
    if not isinstance(value, dict) or not isinstance(value.get("keys"), dict):
        raise ValueError("Missing keys")
    endpoint = value.get("endpoint")
    if not isinstance(endpoint, str) or not re.fullmatch(
            r"https://web\.push\.apple\.com/[A-Za-z0-9_~%./+=-]{16,2048}", endpoint):
        raise ValueError("An Apple Web Push subscription is required")

    def decode(name, length):
        encoded = value["keys"].get(name)
        if not isinstance(encoded, str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,90}={0,2}", encoded):
            raise ValueError("Invalid subscription")
        result = base64.urlsafe_b64decode(encoded + "===")
        if len(result) != length:
            raise ValueError("Invalid subscription")
        return result

    point = decode("p256dh", 65)
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    decode("auth", 16)
    return {"endpoint": endpoint, "keys": {k: value["keys"][k] for k in ("p256dh", "auth")}}


def message(host, day):
    return {"web_push": 8030, "notification": {
        "title": TITLE, "body": BODY, "navigate": "https://" + host + ROUTE + day}}


def deliver(subscription, payload, key, *, ttl=3600):
    """Use the installed Web Push implementation. No redirect or alternate provider."""
    from pywebpush import Vapid, webpush, WebPushException
    import requests

    class Session(requests.Session):
        def request(self, *args, **kw):
            kw["allow_redirects"] = False
            return super().request(*args, **kw)

    with Session() as session:
        session.trust_env = False
        # py-vapid's strict subject filter rejects HTTPS paths. RFC 8292 §2.1
        # permits the fixed project contact URI. Never accept it from a client.
        signer = Vapid(private_key=serialization.load_pem_private_key(key.read_bytes(), password=None),
                       conf={"no-strict": True})
        try:
            response = webpush(subscription_info=checked_subscription(subscription),
                               data=json.dumps(payload, separators=(",", ":")),
                               vapid_private_key=signer, vapid_claims={"sub": CONTACT},
                               content_encoding="aes128gcm", ttl=ttl, timeout=12,
                               requests_session=session)
        except WebPushException as error:
            if error.response is None:
                raise
            response = error.response
        return response.status_code


class MorningNotice:
    """One worker and one in-process lock in the exclusive loopback server."""

    def __init__(self, folder, policy_path, identify, available, *, sender=deliver, now=None):
        self.approval = folder / "approval.json"
        self.key = folder / "vapid.pem"
        self.state = folder / "subscription.json"
        self.policy = policy_path
        self.identify, self.available, self.sender = identify, available, sender
        self.now = now or (lambda: datetime.now(ZoneInfo(ZONE)))
        self.lock = threading.Lock()
        self.check_failed = False
        if __package__:
            from .camera_notice import CameraNotice
        else:
            from camera_notice import CameraNotice
        self.camera = CameraNotice(self)

    def approved(self, policy, node):
        if not self.approval.is_file():
            return False
        approval = load(self.approval)
        return (isinstance(node, str) and bool(node) and
                re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", policy["host"]) is not None
                and approval == {"host": policy["host"], "user": policy["user"], "node": node,
                                 "title": TITLE, "body": BODY, "route": ROUTE, "zone": ZONE, "hour": 9}
                and any(grant["id"] == node for grant in policy["addresses"].values()))

    def _read(self):
        if not self.state.exists():
            return {}
        data = load(self.state)
        if not isinstance(data, dict):
            raise ValueError("Unexpected subscription state")
        return data

    def status(self, node, change=None):
        with self.lock:
            policy = load(self.policy)
            if not self.approved(policy, node):
                return None
            state = self._read()
            public = public_key(self.key)
            if change is not None:
                self._change(policy, node, public, state, change)
            recipient = state.get("recipient", {})
            active = (recipient.get("node") == node and recipient.get("key") == public
                      and recipient.get("host") == policy["host"] and recipient.get("user") == policy["user"])
            result = {"public_key": public, "active": active}
            if active:
                result.update(morning=state.get("morning", True), **self.camera.status(policy, recipient))
                url = recipient["subscription"]["endpoint"]
                result["subscription_id"] = hashlib.sha256(url.encode()).hexdigest()
                result["check_failed"] = self.check_failed
                if (state.get("result") in ("accepted", "rejected", "unknown")
                        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(state.get("day")))):
                    result.update(last_attempt=state["day"], last_result=state["result"])
            return result

    def _change(self, policy, node, public, state, change):
        recipient = state.get("recipient")
        alerts = self.camera.status(policy, recipient)
        if not isinstance(change, dict):
            raise ValueError("Missing subscription")
        if set(change) == {"subscription"}:
            # Old clients unsubscribe locally after this call. Never let one
            # invalidate a shared endpoint while camera alerts are enabled.
            if alerts["camera"]:
                raise ValueError("Use separate preferences")
            if change["subscription"] is None:
                state.pop("recipient", None)
            else:
                sub = checked_subscription(change["subscription"])
                state["recipient"] = {"node": node, "host": policy["host"], "user": policy["user"],
                                      "key": public, "subscription": sub}
            state.pop("morning", None)
        else:
            category = "camera" if "camera" in change else "morning"
            if (set(change) != {category, "subscription_id"} or type(change[category]) is not bool
                    or not alerts["camera_eligible"] or recipient["node"] != node
                    or recipient["key"] != public or change["subscription_id"] !=
                    hashlib.sha256(recipient["subscription"]["endpoint"].encode()).hexdigest()):
                raise ValueError("Invalid notification preference")
            if category == "camera":
                self.camera.change(policy, recipient, change["camera"])
                if change["camera"] or state.get("morning", True):
                    return  # No change to the morning subscription or claim.
            elif change["morning"] or alerts["camera"]:
                state["morning"] = change["morning"]
                save(self.state, state)
                return
            state.pop("recipient", None)
            state.pop("morning", None)
        # Retain the day and result even after the last opt-out.
        save(self.state, state)

    def _permitted(self, policy, recipient):
        node = recipient["node"]
        if (not self.approved(policy, node) or recipient["host"] != policy["host"]
                or recipient["user"] != policy["user"] or recipient["key"] != public_key(self.key)):
            return False
        address = next(ip for ip, d in policy["addresses"].items() if d["id"] == node)
        identity = self.identify(address)
        peer, profile = identity["Node"], identity["UserProfile"]
        return (peer["StableID"] == node and not peer.get("Tags")
                and peer["User"] == profile["ID"] == policy["user"]
                and profile["LoginName"] == policy["login"])

    def tick(self):
        current = self.now()
        if current.hour != 9 or current.minute >= 30:
            return "outside_window"
        day = current.date().isoformat()
        with self.lock:
            state = self._read()
            if state.get("day", "") >= day:
                return "already_attempted"
            if not state.get("recipient") or not state.get("morning", True):
                return "not_enrolled"
        # The paired hub verifies the managed snapshot. Only a boolean crosses
        # this boundary. Never package report contents or fall back to yesterday.
        if not self.available(day):
            return "waiting_for_report"
        with self.lock:
            state = self._read()
            if state.get("day", "") >= day:
                return "already_attempted"
            recipient = state.get("recipient")
            policy = load(self.policy)
            if not recipient or not state.get("morning", True) or not self._permitted(policy, recipient):
                return "not_authorized"
            subscription = checked_subscription(recipient["subscription"])
            current = self.now()
            if current.date().isoformat() != day or current.hour != 9 or current.minute >= 30:
                return "outside_window"
            # A failed or interrupted call can already have succeeded remotely.
            # Claim the day first and never automatically repeat an ambiguous send.
            state.update(day=day, result="unknown")
            save(self.state, state)
            code = self.sender(subscription, message(policy["host"], day), self.key)
            if code in (404, 410):
                state.pop("recipient", None)
                state["result"] = "expired"
            else:
                state["result"] = "accepted" if 200 <= code < 300 else "rejected"
            save(self.state, state)
            return state["result"]

    def run(self, stop):
        while not stop.is_set():
            try:
                self.check_failed = self.tick() == "not_authorized"
            except Exception:
                # Fail closed. Provider errors can include private endpoint URLs.
                # Before the daily claim we can retry. After it we must not.
                self.check_failed = True
            stop.wait(30)
