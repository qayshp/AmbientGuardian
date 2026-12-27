"""One operator-approved maintenance window. No scheduler, network or release authority.

Caller holds a single-host lock and provides an atomic journal writer and a
private adapter. A journal belongs to one offer and is retained across boots.
"""
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Window:
    offer: str
    morning: date
    opens: datetime
    closes: datetime

    def __post_init__(self):
        if (not self.offer or self.opens.utcoffset() is None or self.closes.utcoffset() is None
                or self.opens.date() != self.morning or self.closes.date() != self.morning
                or self.opens.timestamp() >= self.closes.timestamp()):
            raise ValueError("Expected a dated, bounded local window")

    def timing(self, now):
        if now.utcoffset() is None:
            raise ValueError("Expected an absolute time")
        if now.timestamp() < self.opens.timestamp():
            return "early"
        return "expired" if now.timestamp() >= self.closes.timestamp() else "open"

    def permits(self, now, *, saved, accepted, enrolled):
        # Dates are supplied only after verifying the report and durable receipt.
        return (self.timing(now) == "open" and saved == accepted == self.morning
                and enrolled is True)


def run_once(window, record, save, host):
    """Advance one offer. Only an unclaimed wait can become a new installation.

    prepare() validates the live baseline and returns private rollback metadata.
    gate() must recheck current time, evidence, operator intent and ownership
    at handoff, under the host lock. restore() must also honor an operator Stop.
    No exception messages are copied to the result.
    """
    def mark(phase, **fields):
        updated = dict(record, offer=window.offer, phase=phase,
                       at=host.now().isoformat(), **fields)
        save(updated)
        record.update(updated)
        return phase

    def recover(reason):
        mark("restoring", reason=reason)
        try:
            evidence = host.restore(record["plan"])
        except Exception:
            return mark("needs-review")
        return mark("restored", evidence=evidence)

    if record:
        if record.get("offer") != window.offer:
            raise ValueError("Another offer owns this journal")
        phase = record["phase"]
        if phase == "switching":
            return recover("interrupted")
        if phase == "restoring":
            return mark("needs-review", reason="recovery-interrupted")
        if phase != "waiting":
            return phase

    timing = window.timing(host.now())
    if timing != "open":
        return mark("expired") if timing == "expired" else "early"
    if not host.gate(window):
        return mark("waiting")
    try:
        plan = host.prepare()
        if not host.gate(window):
            return mark("waiting")
    except Exception:
        return mark("blocked", reason="preflight")

    mark("switching", plan=plan)
    try:
        host.activate(plan, window)
        evidence = host.verify(plan)
    except Exception:
        return recover("activation-or-health")
    return mark("verified", evidence=evidence)
