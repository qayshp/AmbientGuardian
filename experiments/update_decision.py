"""Offline DEV-8 experiment. Invented evidence only. No deployment or verification authority."""
from dataclasses import dataclass
import re
from typing import NamedTuple


@dataclass(frozen=True)
class Candidate:
    revision: str
    digest: str
    sequence: int
    expires_at: int


@dataclass(frozen=True)
class Evidence:
    """Independent observations about this build, never supplied by a candidate.

    A real implementation would have to authenticate the full statement and the
    trusted build context. The simulation models that outcome, not a signature.
    """
    reviewed_main_merge: str
    tested_revision: str
    approved_candidate: Candidate | None
    observed_digest: str
    changes: frozenset[str]
    trusted_workflow: bool = False
    required_checks_passed: bool = False
    compatible: bool = False


@dataclass(frozen=True)
class Host:
    """Persist high_water across restart and rollback. It includes failed attempts."""
    installed_digest: str
    high_water: int
    quarantined: frozenset[str] = frozenset()
    opted_in: bool = False
    stopped: bool = True
    paused: bool = True
    report_active: bool = True
    healthy_baseline: bool = False
    window_open: bool = False


class Decision(NamedTuple):
    outcome: str
    reason: str


def _hex(value, size):
    return type(value) is str and len(value) == size and re.fullmatch("[0-9a-f]+", value)


def _valid(candidate):
    return (type(candidate) is Candidate and _hex(candidate.revision, 40)
            and _hex(candidate.digest, 64) and type(candidate.sequence) is int
            and candidate.sequence > 0 and type(candidate.expires_at) is int
            and candidate.expires_at > 0)


def decide(build: Candidate, proof: Evidence, host: Host, *, now: int) -> Decision:
    """Classify one simulated offer. A rehearsal result never authorizes an install."""
    if not _valid(build) or type(now) is not int or now < 0:
        return Decision("reject", "invalid_input")
    if (type(proof) is not Evidence or proof.trusted_workflow is not True
            or proof.reviewed_main_merge != build.revision):
        return Decision("reject", "untrusted_build")
    if proof.tested_revision != build.revision or proof.required_checks_passed is not True:
        return Decision("reject", "checks_missing")
    if proof.observed_digest != build.digest:
        return Decision("reject", "wrong_bytes")
    if not _valid(proof.approved_candidate) or proof.approved_candidate != build:
        return Decision("reject", "no_authorization")
    if now >= build.expires_at:
        return Decision("reject", "expired")
    if (type(host) is not Host or not _hex(host.installed_digest, 64)
            or type(host.high_water) is not int or host.high_water < 0
            or type(host.quarantined) is not frozenset
            or any(not _hex(x, 64) for x in host.quarantined)):
        return Decision("reject", "invalid_local_state")
    if build.digest in host.quarantined:
        return Decision("reject", "quarantined")
    if build.sequence <= host.high_water:
        return Decision("skip", "already_seen")
    if build.digest == host.installed_digest:
        return Decision("skip", "unchanged")
    if (type(proof.changes) is not frozenset or not proof.changes
            or not proof.changes <= {"dashboard", "hub", "docs"}):
        return Decision("review", "sensitive_or_unknown")
    if proof.changes == {"docs"}:
        return Decision("skip", "docs_only")
    if proof.compatible is not True:
        return Decision("review", "incompatible")
    if host.opted_in is not True:
        return Decision("defer", "not_enabled")
    if host.stopped is not False:
        return Decision("defer", "stopped")
    if host.paused is not False:
        return Decision("defer", "paused")
    if host.report_active is not False:
        return Decision("defer", "report_active")
    if host.healthy_baseline is not True:
        return Decision("defer", "degraded")
    if host.window_open is not True:
        return Decision("defer", "outside_window")
    return Decision("rehearse", "eligible")
