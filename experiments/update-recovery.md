# Recover the software and keep the latest data

[DEV-11 · #37](https://github.com/qayshp/AmbientGuardian/issues/37) · [Handoff model](update_recovery.py) · [Disposable tests](../tests/test_update_recovery.py) · [Approval gates](../docs/deployment-proposal.md#updates-after-a-merge)

Use the [host environment](../CONTRIBUTING.md#host-baseline) and run `python -m unittest discover -s tests -p test_update_recovery.py -v`. No device, existing profile, downloaded executable or installed service is needed. The tests create and remove their own temporary files and loopback listeners.

## What a handoff must protect

1. Accept only a previously authorized, compatible change. Hold for a pending report or degraded baseline. Persist the attempted release number, last healthy identity and pending candidate before giving up the existing lease. A real host must recheck Stop at each boundary.
2. Require the expected running version, an authenticated dashboard, a readable archive, report readiness and advancing evidence from each expected source. Use separate reads **within** each writer session. Do not subtract counters across restarts. A dark scene may support a valid scene response even when person recognition abstains.
3. If a candidate fails, persist quarantine before recovery. Close it and release the writer lock before reopening the previous compatible software on the current archive. Never undo an event, room setting or grant by copying an old profile over new data.
4. Keep a failed rollback halted for manual recovery. A deliberate Stop wins even if a late check reports success. A restarted manager must recognize a pending, unproven version and preserve the attempt and quarantine history.

## Evidence and limits

On December 26, 2026 UTC, the Windows rehearsal on the DEV-11 changes against `362e80b` used the actual file lease, atomic journal writes, scope check, SQLite history, dashboard, authenticated loopback reads and local report check. Injected low-contrast readings advanced the scene counts. A missing source failed the candidate, and the previous role retained both event IDs, their synthetic still bytes and a label edited during the trial. A competing lease was refused. Tests include a reopened journal, failed recovery and Stop during handoff.

Both version labels use the same Python runtime and checkout. Signature validation, code switching, process crashes and power loss are not exercised here. Interruption is simulated by reading the saved journal again. Names stand in for verified content digests. The test owns the lease only while each disposable writer is exercised. A real implementation still needs serialized transitions, independent running-version proof, safe lease transfer and interruption trials with two distinct builds. See [#39](https://github.com/qayshp/AmbientGuardian/issues/39) before any operator trial.
