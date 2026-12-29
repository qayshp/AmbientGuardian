# Operator trial record

These are **planned tests**. No approvals, installations or results are implied. Use one copy per host, target or trial. Keep the working copy private. Publish only sanitized results and the evidence needed to reproduce them in the [journal](experiments.md). Follow [physical and deployment boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries). Use isolated disposable profiles and synthetic data first.

| Record before starting | Record on each attempt |
| --- | --- |
| Issue and scope, test revision and artifact digests, OS and model, prior version and fallback, expected result, clock and time zone, operator-approved window and stop conditions | Start and end, timed stimulus, expected and observed state per layer, attempts, first fresh result, missing intervals, taps, disposition and next check |

Use **pass**, **fail**, **blocked** or **unrun** per step. State whether evidence came from simulation, an emulator, a disposable host or physical equipment. If consent, monitoring intent, archive ownership, package identity or fallback is uncertain, stop and record the gap. Never fill a gap with a successful manual restart.

## Managed computer

[OPS-1 #39](https://github.com/qayshp/AmbientGuardian/issues/39) · [Rollout gates](deployment-proposal.md#updates-after-a-merge) · [Local rehearsal](dashboard-supervision.md#camera-free-rehearsal)

If a phone viewer is installed, first run the [viewer rollback rehearsal](../experiments/update-recovery.md#viewer-reminder-across-rollback). Keep the tested pair separate from service configuration. A reminder with unknown delivery must retain its claim through recovery.

**One approved maintenance window.** The [window controller](../tools/maintenance_window.py) and [replacement helper](../tools/maintenance_files.py) can be tested offline with Python 3.12 from the repository root.

```sh
python -m unittest discover -s tests -p "test_maintenance*.py" -v
```

Supply an already approved revision, a local date with explicit offsets and an exclusive end time. The private adapter must authenticate the report download against the saved index, confirm the same date's provider acceptance and enrollment, and keep checking Stop and ownership under the host lock. A missing receipt never authorizes sending another reminder. A missed window leaves the running build alone.

Keep an exclusive installer lock, a durable per-offer journal and verified software backups on the host. Claim the attempt before changing services. Stop the single writer before replacing files. Only individual replacements are atomic. Restore a partially changed set from the pinned backups on interruption. Never put archive data, corrections, credentials or settings in the replacement list. A new invocation after an interrupted switch requests recovery only. An interrupted recovery requires inspection. The caller supplies scheduling, verified inputs, the local Stop and restart protocol, health checks and recovery. The [portable interlock](#interrupted-update) covers one part of this procedure. This is a manual release decision with a timed handoff. It does not qualify unattended selection of future builds.

1. First reproduce the local rehearsal. The [source compatibility rehearsal](https://github.com/qayshp/AmbientGuardian/pull/65) uses an external lock. Verify that the old launcher and any retry path cannot reopen the archive once the new writer takes over. For host acceptance use a disposable computer, two distinct verified builds with the same data format and a seeded archive. Record the configured roster, settings, event IDs, image associations and hashes, report inventory and expiry boundary. Keep the developer laptop offline. Prove startup, a second launch refusal, Stop across restart and explicit re-enable. Record boot and sign-in separately.
2. Offer a compatible update in an approved window. Check the exact version and trust evidence before switching. Disconnect the test internet before download, during staging and after local verification in separate runs. Incomplete offers must leave the old writer working. Replaying the same offer must never switch twice. Check that disabling updates survives restart.
3. Observe one writer, advancing fixture results on each source, authenticated viewer, archive writes and local reporting. Time the last old and first new results. Add a labelled synthetic event, still and settings edit after the switch. Fail a candidate health check on a separate run. Switch back to the old software with the **same current archive**. Verify all unexpired evidence including post-switch changes, expected evictions, reports and quarantine of the failed build. A second writer, silent gap, incompatible schema or lost record blocks rollout.

### Interrupted update

Use the [portable supervisor](dashboard-supervision.md) only on a disposable profile. Process locks prevent two writers while held. An installer exit releases those locks even if only one of several files changed. The [handoff helper](../tools/maintenance_hold.py) leaves a persistent hold across that gap. The Windows pilot has a separate adapter. Neither the helper nor a test run registers startup tasks.

1. Keep the management code and its dependencies outside the replaceable files. Pin the complete list of application targets and both sets of digests. Hold a separate installer lock throughout. Use [`run_once`](../tools/maintenance_window.py) with a persistent receipt per offer. Include the current supervisor generation in the plan.
2. After the switching receipt commits, call `Handoff.pause()`. It records the owner and disables ordinary launches. Wait for both watcher and writer with `drained()`. Recheck the window and `pending()` before replacement and during the trial. Stop must remain usable. Never run a second writer for the trial.
3. On restart, read the same receipt. An interrupted switch only permits recovery. Restore the prior compatible files under `drained(restore=True)` while keeping the current data. An interrupted or failed recovery requires inspection. Preserve the hold, receipt and evidence. Never delete markers to force startup.
4. Only after the adapter durably records a verified or restored outcome with health evidence, call `finish()` under the installer lock. It rechecks all pinned targets and the profile. A Stop leaves the profile paused. Otherwise the next ordinary watcher can use a fresh generation. The helper cannot independently establish package approval, source health or external launcher ownership.

Reproduce the [abrupt exits](../tests/test_maintenance_hold.py) with the maintenance command above. Run `python -m unittest discover -s tests -p test_supervisor.py -k maintenance -v` for a real demo worker. See the [limits and two-version check](../experiments/update-recovery.md#interrupted-installation).

## Attended Android update

[OPS-2 #49](https://github.com/qayshp/AmbientGuardian/issues/49) · [Camera-free M0 lab](../android/m0test/README.md) · [Home gates](guardianclock-updates.md#acceptance-and-rollout-order)

1. For M0A use only the lab pair from one run. Check ID, signer, ordered versions and permissions. Preserve Day Clock, GuardianClock, launcher choices, data and system verification. Take Portal and then each Fire separately. Use a visible, attended installer. Record how the first package arrived and whether the second can be installed without ADB.
2. Set the lab marker. Record permission prompts and taps. Cancel the update and verify the original version and marker, then retry, verify the new version and marker and return to both clocks. Separately test installation of a second harmless package by the proposed installer with distinct approval. Self-update proves only that path.
3. Stop at the lab boundary. Signed Home identity, controlled key backup and recovery, higher-version repair, offline transfer, mixed versions, clock recovery and camera intent each need their own test and authorization. A successful lab install grants none of these.

## Combined operation

[OPS-3 #57](https://github.com/qayshp/AmbientGuardian/issues/57) · [M0B characterization](deployment-proposal.md#capacity-experiment) · [M6 criteria](deployment-proposal.md#combined-trial)

1. Use the same three clocked fixture sources and a restricted phone viewer, writes and local report. Compare 30 minutes normally and 30 minutes with internet unavailable and the local network intact. At a 2 s interval and 2 s maximum age record 900 scheduled slots and 180 fixed ten-second windows **per source per run**. Under normal load require a distinct fresh result in every window and check every clock minute. Report usable, stale, duplicate, skipped, unfinished and gaps separately. These are M6 criteria. M0B measures candidates without selecting a threshold.
2. Separately inject delayed Wi-Fi, loss of the private network, a stalled peer, locked host, child loss and planned maintenance. For each, record clock, sensor intent, transport, hub, viewer, report and updater independently. Verify unaffected sources, stale evidence expiry and automatic versus manual recovery. Repeat with Stop. A recovered connection cannot re-arm capture.
3. Only after the earlier gates, plan a separately approved seven-day synthetic run. Pin start and end revisions. Count scheduled deadlines from actual duration and cadence. Record daily gap ranges and reasons, clock continuity, stale ages, power, CPU, memory, heat, storage growth, expiry, report completeness and fallback decisions. Separate deliberate outages from unexpected loss. Reconcile retained records and leave the fixture profile stopped. Record unresolved cases before extending a trial.
