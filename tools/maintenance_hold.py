"""Interlock for the portable supervisor during one approved, compatible update.

Keep this operator code outside the replaceable installation. The caller holds
the installer lock, owns the pinned targets and journal, and supplies health
checks. This module cannot select, approve, install or run a release.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import re
import secrets

from hub.leases import lease
from hub.supervisor import put, read
from .maintenance_files import verify_installed


def require(condition):
    if not condition:
        raise ValueError("Check the maintenance receipt, profile, intent and installed files")


@contextmanager
def exclusive(path, timeout):
    with lease(path, timeout) as acquired:
        if not acquired:
            raise RuntimeError("Maintenance requires exclusive ownership")
        yield


class Handoff:
    def __init__(self, supervisor, receipt, offer, items):
        self.host = supervisor
        self.receipt = receipt
        self.offer = offer
        self.items = tuple(items)
        require(isinstance(offer, str) and offer and self.items)
        require(all(item.target.is_absolute() for item in self.items))
        pins = sorted((str(item.target), item.old_sha, item.new_sha) for item in self.items)
        self.pins = sha256(json.dumps(pins).encode()).hexdigest()

    def _record(self, *phases):
        record = read(self.receipt)
        require(record.get("offer") == self.offer and record.get("phase") in phases)
        key = record["plan"]["generation"]
        require(isinstance(key, str) and re.fullmatch("[a-f0-9]{32}", key))
        return record, key

    def _owner(self, key):
        hold = read(self.host.maintenance)
        require(hold.get("offer") == self.offer and hold.get("generation") == key and hold.get("pins") == self.pins
                and re.fullmatch("[a-f0-9]{64}", hold.get("scope", ""))
                and re.fullmatch("[a-f0-9]{32}", hold.get("next", "")) and hold["next"] != key)
        return hold

    @staticmethod
    def _paused(hold):
        return dict(enabled=False, generation=hold["generation"], scope=hold["scope"], maintenance=hold["offer"])

    def pause(self):
        """Call after run_once has committed the switching plan, before draining."""
        host = self.host
        with exclusive(host.control, 3):
            _, key = self._record("switching")
            require(host.generation() == key)
            scope = read(host.intent)["scope"]
            require(re.fullmatch("[a-f0-9]{64}", scope))
            hold = dict(offer=self.offer, generation=key, scope=scope, next=secrets.token_hex(16), pins=self.pins)
            put(host.maintenance, hold)
            # The marker also blocks Enable. The disabled intent tells earlier
            # watchers to drain. A later Stop replaces or removes this intent.
            put(host.intent, self._paused(hold))

    def pending(self):
        """Recheck immediately before a change and during a disposable health trial."""
        _, key = self._record("switching")
        return read(self.host.intent) == self._paused(self._owner(key))

    @contextmanager
    def drained(self, *, restore=False, timeout=0):
        """Only mutate the files inside this scope. Stop remains independent."""
        host = self.host
        with exclusive(host.watch_lock, timeout), exclusive(host.writer, timeout):
            _, key = self._record("restoring" if restore else "switching")
            hold = self._owner(key)
            if not restore:
                require(read(host.intent) == self._paused(hold))
            yield

    def finish(self):
        """After durable verification, allow a fresh watch. Return False on Stop."""
        from hub.managed import preflight

        host = self.host
        with exclusive(host.watch_lock, 0), exclusive(host.writer, 0):
            record, key = self._record("verified", "restored")
            require(isinstance(record.get("evidence"), dict) and record["evidence"])
            hold = self._owner(key)
            restored = record["phase"] == "restored"
            verify_installed(self.items, restored=restored)
            require(preflight(host.home, writer_owned=True).scope == hold["scope"])
            with exclusive(host.control, 3):
                require(self._owner(key) == hold and read(self.receipt) == record)
                current = read(host.intent)
                next_intent = dict(enabled=True, generation=hold["next"], scope=hold["scope"])
                original = dict(enabled=True, generation=key, scope=hold["scope"])
                if current == self._paused(hold) or (restored and current == original):
                    put(host.intent, next_intent)
                    resume = True
                elif current == next_intent:
                    # We lost the installer after writing the new generation.
                    resume = True
                else:
                    # An explicit Stop, including the full-disk path, wins.
                    require(not current or current.get("enabled") is False)
                    resume = False
                host.maintenance.unlink()
                return resume
