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

The journal tests above use the same Python runtime and checkout for both labels. Signature validation, code switching, process crashes and power loss are not exercised here. Interruption is simulated by reading the saved journal again. Names stand in for verified content digests. The test owns the lease only while each disposable writer is exercised. A real implementation still needs serialized transitions, independent running-version proof, safe lease transfer and interruption trials with two distinct builds. See [#39](https://github.com/qayshp/AmbientGuardian/issues/39) before any operator trial.

## Compatibility across two source revisions

With the [host environment](../CONTRIBUTING.md#host-baseline) and a local checkout containing both merged commits, run `python -m experiments.archive_roundtrip`. Use Git with `--no-lazy-fetch` support. The [standalone check](archive_roundtrip.py) has no download, profile argument or installation step. It uses the two fixed source exports in fresh processes, with a new temporary archive. It is separate from the ordinary suite so a shallow checkout does not have to retrieve earlier history.

On Windows with Python 3.12 and Git 2.56.1, December 26, 2026 UTC, the writer sequence was [pilot source](https://github.com/qayshp/AmbientGuardian/commit/56902a0) → [supervised source](https://github.com/qayshp/AmbientGuardian/commit/5e9e77b) → pilot → supervised. Each turn added a different invented event, generated JPEG and morning text. After all four turns, all four event rows, image associations and report digests matched. Both revisions read the updated label from turn two. The database passed integrity checks throughout. A separate test injected the wrong JPEG into the observer's third result without changing the count. The comparison rejected it.

The harness serialized writers and held a lease around each process. The earlier code predates the portable lease. Before a real switch an operator must establish that the earlier writer and its launcher cannot reopen the same history. These results cover the common demo format and shared dependencies only. They leave signed packages, active process handoff, expiry under pressure, host outages and deployment unverified.

## Interrupted installation

**December 29, 2026 · Windows, Python 3.12, base `ce7795d`.** A disposable launcher with enabled intent and only process locks reached its launch callback after the installer exited between two renames. The fixture contained one old and one new file. No mixed code ran. The [interlock](../docs/operator-trials.md#interrupted-update) now leaves an independent hold and disables the original intent before replacement.

The [process tests](../tests/test_maintenance_hold.py) exit a spawned installer immediately after a rename and separately after a committed write. They exercise a competing installer and writer, recovery outside the window without staging, an explicit Stop, loss of disk space during Stop, missing or damaged state and failed recovery. A [running demo](../tests/test_supervisor.py) separately drained its watcher, refused a retry, restored an inert target and served advancing samples through a fresh authenticated worker.

For the archive check run `python -m experiments.numbers_roundtrip` with the trusted [annual writer](https://github.com/qayshp/AmbientGuardian/commit/6e410275e279702ac6747cf027cb874fc8221349) in local Git history and a committed candidate at `HEAD`. The [rehearsal](numbers_roundtrip.py) packages the candidate locally. At `ce7795d` the candidate committed a new synthetic event and a different public photo, then exited without normal cleanup after five compact nights. The prior writer reopened that same archive after the interruption and again after all 32 nights. Both returns preserved the new event and image, the original 190 events, 105 in-date stills, 32 reports and all compact rows and reference metadata. The 85 expired photos stayed gone.

These are separate checks. The demo switches inert targets. The archive test runs two actual source versions serially. Neither demonstrates power-loss durability, a real startup task using the interlock, signed package acceptance or unattended recovery on a household host. The next [#39](https://github.com/qayshp/AmbientGuardian/issues/39) trial needs two authorized compatible packages and independent observation of launcher ownership, applied version and downtime on an approved disposable host.

## Viewer reminder across rollback

Run `python -m experiments.viewer_roundtrip` from the repository root with Python 3.12, the [viewer dependencies](../hub/requirements-notices.txt), assertions enabled and both trusted revisions available in local Git history. The [rehearsal](viewer_roundtrip.py) has no profile argument. It extracts only the viewer allowlist, creates synthetic enrollment and keys in a temporary folder and replaces delivery with a file that can be created once per day. Each viewer process blocks connections, listeners, name lookups and subprocesses. No dashboard, real subscription, task or camera is needed.

On December 29, 2026, Windows ran `5a3299d` against the prior viewer `6e410275` and candidate `bc2ddb86`. In one sequence the simulated sender acknowledged delivery. In the second the process exited after claiming the day inside the fake sender. Both passed seven fresh processes.

- Upgrade with new device options, restore the older viewer and reopen the new one. Only the deliberate policy change survived as a file difference. Both versions retained enrollment and reported the original accepted or unknown outcome. Neither attempted a repeat.
- The following day waited for a matching report, then made one simulated attempt. Removing the phone from the policy prevented a later attempt even after returning to the older viewer.
- This tests stored state and route availability for those two revisions. A real handoff must also verify the two packages, the running processes, current device approvals, the saved report, the local reminder receipt and the private browser path. Provider acceptance alone cannot establish phone delivery.
