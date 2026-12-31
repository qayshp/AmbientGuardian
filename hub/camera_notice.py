"""Optional camera update notices. Observe hub receipts, never camera endpoints."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
import secrets
import threading
import time
import unicodedata

if __package__:
    from . import morning_notice as push
else:  # The Windows viewer also runs directly from its export.
    import morning_notice as push

GAP = 600
HOLD = 120
POLL = 10
ROUTE = "/#overview"
OUT = " hasn't sent an update for 10 minutes. Tap to check."
BACK = " is sending updates again. Tap to check."
# Only one viewer can bind the exclusive loopback port. Also serialize
# overlapping ticks in that process, including the persisted send claim.
_WORKER = threading.Lock()


def fingerprint(recipient):
    return hashlib.sha256(recipient["subscription"]["endpoint"].encode()).hexdigest()


def room_name(value):
    return (isinstance(value, str) and 1 <= len(value) <= 64 and value.strip() == value
            and unicodedata.category(value[0])[0] in "LN"
            and all(unicodedata.category(c)[0] in "LMN" or c in " '’()-&" for c in value))


def approval(policy, recipient, targets, *, named):
    """Local operator only. Pin the reviewed assignment and exact phone installation."""
    if (type(named) is not bool or not isinstance(targets, dict) or not 1 <= len(targets) <= 64
            or any(not isinstance(key, str) or not key or not isinstance(target, dict)
                   or set(target) != {"room", "name"} or not isinstance(target["room"], str)
                   or not target["room"] or not room_name(target["name"])
                   for key, target in targets.items())):
        raise ValueError("Invalid camera approval")
    prefix = "The {room} camera" if named else "A camera"
    return dict(host=policy["host"], user=policy["user"], node=recipient["node"],
                subscription_id=fingerprint(recipient), title=push.TITLE, route=ROUTE,
                outage=prefix + OUT, recovery=prefix + BACK, gap_seconds=GAP,
                stable_seconds=HOLD, named=named, targets=targets)


def message(grant, source, phase):
    name = grant["targets"][source]["name"]
    return {"web_push": 8030, "notification": {
        "title": push.TITLE, "body": grant[phase].format(room=name),
        "navigate": "https://" + grant["host"] + ROUTE}}


@dataclass(frozen=True)
class Sample:
    at: float
    total: int
    losses: int
    age: float
    misses: int


def samples(data, targets, now):
    """Reduce a verified hub snapshot to counters for the approved sources."""
    if data.get("demo") or not isinstance(data["sources"], list):
        raise ValueError("Expected a live collector")
    rows = {}
    for item in data["sources"]:
        key = item["id"]
        expected = targets.get(key)
        if (not expected or item["enabled"] is not True or item.get("status") in ("disabled", "stopped")
                or item["room"] != expected["room"]
                or data["rooms"].get(item["room"]) != expected["name"]):
            continue
        checks, health = data["sample_checks"][key], data["source_health"][key]
        total, misses, age = checks["total"], health["consecutive"], health["last_reply_s"]
        losses = [checks["interrupted"], *health["losses"].values()]
        if (key in rows or any(type(n) is not int or n < 0 for n in [total, misses, *losses])
                or not misses <= sum(losses) <= total or health["gap"] is not (misses >= 3)):
            raise ValueError("Inconsistent source counters")
        if age is None or total == sum(losses):
            continue  # No evidence this camera ever reported in this session.
        if type(age) not in (int, float) or not math.isfinite(age) or age < 0:
            raise ValueError("Invalid receipt age")
        rows[key] = Sample(now, total, sum(losses), age, misses)
    return rows


class CameraNotice:
    """A separate opt-in and incident ledger next to the daily receipt."""

    def __init__(self, notices, *, monotonic=time.monotonic):
        self.notices = notices
        self.approval = notices.state.with_name("camera-approval.json")
        self.state = notices.state.with_name("camera-alerts.json")
        self.clock = monotonic
        self.check_failed = False
        self._reset()

    def _reset(self):
        self.previous = {}
        self.stable = {}
        self.session = None

    def _load(self, policy, recipient):
        if not recipient or not self.approval.is_file():
            return None, {}
        grant = push.load(self.approval)
        if (not self.notices.approved(policy, recipient["node"])
                or recipient["host"] != policy["host"] or recipient["user"] != policy["user"]
                or grant != approval(policy, recipient, grant["targets"], named=grant["named"])):
            return None, {}
        digest = hashlib.sha256(json.dumps(grant, sort_keys=True).encode()).hexdigest()
        ledger = push.load(self.state) if self.state.exists() else {}
        if ledger.get("approval") != digest:
            ledger = {"approval": digest, "enabled": False}
        return grant, ledger

    def change(self, policy, recipient, enabled):
        """Called under the enrollment lock, after explicit phone or operator choice."""
        grant, ledger = self._load(policy, recipient)
        if not grant or type(enabled) is not bool:
            raise ValueError("No camera approval")
        if ledger["enabled"] is not enabled:
            push.save(self.state, dict(approval=ledger["approval"], enabled=enabled,
                                      epoch=secrets.token_hex(16), incidents={}))

    def status(self, policy, recipient):
        try:
            grant, ledger = self._load(policy, recipient)
            return dict(camera_eligible=bool(grant), camera=ledger.get("enabled") is True,
                        camera_named=bool(grant and grant["named"]), camera_check_failed=self.check_failed)
        except Exception:
            # Broken camera configuration cannot interrupt the morning sender.
            return dict(camera_eligible=False, camera=False, camera_named=False, camera_check_failed=True)

    def _current(self):
        recipient = self.notices._read().get("recipient")
        policy = push.load(self.notices.policy)
        grant, ledger = self._load(policy, recipient)
        if not grant or ledger.get("enabled") is not True:
            return None
        return grant, ledger, policy, recipient

    def _send(self, source, phase, grant, ledger):
        # Recheck every binding after claiming and immediately before network I/O.
        current = self._current()
        if not current or current[:2] != (grant, ledger):
            return "revoked"
        _, _, policy, recipient = current
        if not self.notices._permitted(policy, recipient):
            return "revoked"
        subscription = push.checked_subscription(recipient["subscription"])
        code = self.notices.sender(subscription, message(grant, source, phase), self.notices.key, ttl=60)
        if code in (404, 410):
            # This endpoint no longer exists for either category. Preserve the daily claim.
            state = self.notices._read()
            if state.get("recipient") == recipient:
                state.pop("recipient")
                state.pop("morning", None)
                push.save(self.notices.state, state)
            self.change(policy, recipient, False)
            return "expired"
        return "accepted" if 200 <= code < 300 else "rejected"

    def _transition(self, key, row, previous, collector, ledger):
        active = ledger["incidents"]
        incident = active.get(key)
        if (incident and (incident["collector"] != collector or row.total < incident["total"])
                or previous and (row.total < previous.total or row.losses < previous.losses)):
            active.pop(key, None)
            self.stable.pop(key, None)
            return
        elapsed = row.at - previous.at if previous else 0
        advancing = (0 < elapsed <= 2.5 * POLL and row.total > previous.total)
        if not incident:
            # Require a live crossing. Don't replay a gap found on startup or
            # convert an unresponsive collector into an outage of every room.
            if (advancing and previous.age < GAP <= row.age and row.misses >= 3
                    and row.misses > previous.misses and abs(row.age - previous.age - elapsed) <= 3):
                active[key] = dict(collector=collector, total=row.total, result="unknown")
                return "outage"
            return
        # A cumulative counter catches even a single failed check that fell
        # entirely between two viewer polls. Ordinary expiry between two
        # successful camera samples need not break the hold.
        if (not advancing or row.misses or row.age > 4 or row.losses != previous.losses
                or row.total - previous.total < elapsed / 2 - 2):
            self.stable.pop(key, None)
            return
        start = self.stable.setdefault(key, row)
        if row.at - start.at >= HOLD and row.total - start.total >= HOLD // 2 - 2:
            self.stable.pop(key)
            del active[key]
            if incident["result"] == "accepted":
                return "recovery"

    def tick(self, sample):
        with _WORKER:
            try:
                return self._tick(sample)
            except Exception:
                self._reset()
                self.check_failed = True
                raise

    def _tick(self, sample):
        with self.notices.lock:
            current = self._current()
            if not current:
                self._reset()
                return "off"
            grant, ledger, _, _ = current
        collector, data = sample()
        rows = samples(data, grant["targets"], self.clock())
        del data
        session = (ledger["epoch"], collector)
        if self.session != session:
            self._reset()
            self.session = session
        with self.notices.lock:
            # Settings or the endpoint could have changed during the hub read.
            latest = self._current()
            if not latest or latest[:2] != (grant, ledger):
                self._reset()
                return "changed"
            active = ledger["incidents"]
            before = dict(active)
            for key in set(active) - rows.keys():
                del active[key]
                self.stable.pop(key, None)
            actions = []
            for key, row in rows.items():
                phase = self._transition(key, row, self.previous.get(key), collector, ledger)
                if phase:
                    actions.append((key, phase))
            # A one-time local startup receipt helps verify the installed worker.
            # No heartbeat writes on healthy polls, no observation history.
            started = ledger.get("observer") != os.getpid() and any(
                key in self.previous and row.total > self.previous[key].total for key, row in rows.items())
            if started:
                ledger["observer"] = os.getpid()
            if started or before != active:
                # An interrupted or ambiguous provider call must never be repeated.
                push.save(self.state, ledger)
            self.previous = rows
            self.check_failed = any(x["result"] != "accepted" for x in active.values())
        result, failure = "observing", None
        for key, phase in actions:
            with self.notices.lock:
                if self.clock() - rows[key].at > 2 * POLL:
                    self.check_failed = True
                    return "stale"
                try:
                    result = self._send(key, phase, grant, ledger)
                except Exception as error:
                    # One ambiguous delivery must not suppress a different
                    # camera crossing the threshold in this same snapshot.
                    failure = error
                    continue
                if result in ("revoked", "expired"):
                    self.check_failed = True
                    return result
                if phase == "outage":
                    active[key]["result"] = result
                    push.save(self.state, ledger)
                self.check_failed = result != "accepted" or any(
                    x["result"] != "accepted" for x in active.values())
        if failure is not None:
            raise failure
        return result

    def run(self, stop, sample):
        while not stop.is_set():
            try:
                self.tick(sample)
            except Exception:
                # Transport exceptions can include private URLs. A failed
                # sample or unauthorized send must never stop morning notices.
                self.check_failed = True
            stop.wait(POLL)
