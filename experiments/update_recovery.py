"""Offline single-writer handoff model. No host commands or release transport."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Health:
    version: str
    authenticated: bool
    history: bool
    reports: bool
    # Relative to an earlier reading from the SAME writer, by expected source.
    # A dark source can still supply a fresh scene without a person verdict.
    advanced: frozenset[str]

    def ready(self, version, required):
        return bool(required and self.version == version and self.authenticated is True
                    and self.history is True and self.reports is True and required <= self.advanced)


@dataclass(frozen=True)
class Record:
    """Example persistent state. The lab uses release names as content identities."""
    healthy: str
    highest: int
    phase: str = "running"
    pending: str = ""
    quarantine: tuple[str, ...] = ()
    reason: str = ""


def propose(record, target, number, *, compatible, report_busy, baseline, required):
    """Return the next journal value. Persist it before giving up the old lease."""
    if record.phase != "running":
        return record
    if compatible is not True:
        return replace(record, reason="review_schema")
    if target in record.quarantine:
        return replace(record, reason="quarantined")
    if not target or target == record.healthy or type(number) is not int or number <= record.highest:
        return replace(record, reason="replayed")
    if report_busy is not False:
        return replace(record, reason="report_busy")
    if not baseline.ready(record.healthy, required):
        return replace(record, reason="degraded")
    return replace(record, highest=number, phase="handoff", pending=target, reason="")


def refuse(record, reason):
    """Retire the candidate before attempting the old version on current data."""
    if record.phase != "handoff":
        return record
    return replace(record, phase="rollback", pending="", reason=reason,
                   quarantine=record.quarantine + (record.pending,))


def stop(record):
    item = refuse(record, "stopped")
    return replace(item, phase="stopped", reason="stopped")


def resume_after_interruption(record):
    """A pending version is unproven. Never repeat the attempted installation."""
    return refuse(record, "interrupted")


def verify(record, reading, required):
    """Call under the writer lease after two independent health readings."""
    if record.phase == "handoff":
        if not reading.ready(record.pending, required):
            return refuse(record, "candidate_health")
        return replace(record, healthy=record.pending, phase="running", pending="", reason="updated")
    if record.phase == "rollback":
        if not reading.ready(record.healthy, required):
            return replace(record, phase="halted", reason="manual_recovery")
        return replace(record, phase="running", reason="rolled_back")
    return record
