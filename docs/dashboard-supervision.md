# Dashboard supervision

[Issue #19](https://github.com/qayshp/AmbientGuardian/issues/19) · [Controls](../hub/supervisor.py) · [Dashboard child](../hub/managed.py) · [Locks](../hub/leases.py) · [Recovery tests](../tests/test_supervisor.py)

The portable foreground supervisor can restart one dashboard after a clean exit or crash. It requires explicit local enablement. It installs nothing, opens only loopback, and cannot start, stop or enroll a camera. **Start with disposable data.** This code has no production acceptance. The [Windows pilot](experiments.md#december-25-2026--automatic-reports-and-source-gaps) runs a separate launcher, route verifier, sleep hold and lock. Never point both launchers at one archive.

## Camera-free rehearsal

Use the [host environment](../CONTRIBUTING.md#host-baseline) from the repository root in two terminals. Replace the sample path everywhere with the same **new absolute** directory on a private local disk outside the checkout. Use an unused port. Only `demo` provisions a new private profile. It refuses an existing directory.

```sh
python -m hub.supervisor --home "/absolute/new/demo" demo --port 8766
python -m hub.supervisor --home "/absolute/new/demo" check
python -m hub.supervisor --home "/absolute/new/demo" enable
python -m hub.supervisor --home "/absolute/new/demo" watch
```

In terminal two, run the first command below. Expect `running`, `watching: true` and `writer: true`. After confirming that this dashboard owns the port, visit [localhost](http://localhost:8766/), pair with the demo directory's `dashboard-viewer.key` and verify advancing sample checks. Use only that disposable key. The public photographs and simulated scenes need no camera. Then stop and recheck.

```sh
python -m hub.supervisor --home "/absolute/new/demo" status
python -m hub.supervisor --home "/absolute/new/demo" stop
python -m hub.supervisor --home "/absolute/new/demo" status
python -m hub.supervisor --home "/absolute/new/demo" watch
```

Expect `paused`, both locks free and the last command to exit without serving. Wait through `stopping`. Repeat `enable` then `watch` to resume. The operator's **stop** invalidates the prior generation on disk. A closed terminal or crashed process leaves that intent unchanged. If Stop itself errors, recheck that it actually persisted. Missing or malformed intent means paused. The observer does not change on-device monitoring. Use the [separate camera Stops](privacy.md) when needed.

## Read the local status

| State or field | Meaning and next check |
| --- | --- |
| `waiting_for_supervisor` | Enabled with no watcher or writer. Run `watch` using the same installation and home. |
| `starting` / `retrying` | Look at `attempt` and the short reason. Restore prerequisites, check the occupied port or review the worker failure. Never send credentials to an unknown listener. |
| `writer_busy` | The archive lease is taken without a corresponding launch record. Identify the other writer locally. Never delete a lock file to bypass this. |
| `running` | A writer has a recent server and poll heartbeat. Check `watching` separately. A surviving worker may be serving with no restart protection. Restarting `watch` observes the existing lease. |
| `stalled` | Writer still present with no recent heartbeat after the 30 s startup allowance. Request Stop and investigate if it stays stuck. The supervisor never kills a PID, evicts a port owner or starts a second writer to work around a hang. |
| `stopping` / `paused` | Disabled. Wait for both writer and watcher to release before a change. A paused host stays paused across launcher retries. |

A recent heartbeat requires both HTTP loop and poll progress. It is refreshed about every two seconds and expires after 15 seconds. Verify **each source** and **saved reports** separately in the paired UI. Only the local controls report launch state. No HTTP health probe sends a viewer credential. Worker output is suppressed. Keep `supervision/`, including the current progress record and intent, private. A second watch exits with code 24. While enabled, a child exit, including code zero, triggers retries after 2, 4, 8, 16, 32 and then 60 seconds. A two-minute run resets the delay. An external launcher is needed to recover loss of the watcher itself.

## Existing profiles and rollback

**Only for a separately approved installation.** Use an owner-only directory (POSIX mode 0700 and files 0600, or corresponding Windows access restrictions). The supervisor, dashboard CLI and legacy import CLI in this revision share one writer lease beside the archive. Embedded or older programs may use different locks. Verify a single writer independently. Do not share the disk over a network, link files, reassign the directory or run a fixture against a household archive.

- `host.json` requires these fields, for example `{"mode":"paired","port":8765,"morning_reports":false}`. Choose the port and [local report opt-in](../hub/README.md#automatic-morning-reports) during setup.
- For [#28](https://github.com/qayshp/AmbientGuardian/pull/28), additionally set `"passage_review":true` in `host.json` and supply the [route document](../hub/README.md#experimental-passage-review) as `passage.json` beside it. Omit the flag to stay off. The route is checked at enable and bound to that generation. Restore missing files with their original approved content. Stop before intentional edits. Never enable this inferred review from room names alone.
- Restore the matching `dashboard-settings.json`, `dashboard-viewer.key`, `dashboard-history.sqlite3`, existing passkeys and report directory together. [Archive safety](../hub/README.md#archive-safety) governs intentional consent changes and retirement. This child cannot initialize or retire a production source.
- `sources.json` uses the [existing bindings](../hub/pairing.py). The portable child accepts verified HTTPS endpoints with distinct, previously verified token fingerprints. A missing per-source token or offline device can recover independently. Keep its roster entry. The pilot's ADB route verification requires a separate adapter.
- Run `check` before `enable`. Check inspects existing inputs read-only and may fail after an interrupted SQLite transaction. Only a writer lease owner may open the existing file read/write for normal journal recovery. Never delete a journal or generate a replacement archive. Restore matching prerequisites on failure. Archive identity, viewer key, host options and source configuration are bound at enable. Stop and re-enable after an authorized change. Normal display edits remain possible via the paired dashboard.
- For rollback, issue `stop`, verify both locks free, disable the approved startup entry and restore the previous known-good launcher with its matching configuration. Keep the archive, keys, consent and saved reports. Validate advancing per-source samples, past records, one writer, sleep policy and Stop again. Rehearse with disposable data first.

## Verification and next work

**December 25, 2026 · Windows 11 ARM64, CPython 3.12.10.** Run `python -m unittest discover -s tests -p test_supervisor.py -v` then the [host suite](../CONTRIBUTING.md#host-baseline). At `f4bfdf4`, an interrupted disposable transaction left a hot rollback journal and a read-only restart failed. At `e9d96dc`, all 141 tests passed, including recovery under the writer lease, SQLite integrity, a simulated full disk during Stop and replacement-archive rejection. The browser rehearsal passed with demo data.

After adding two cross-launch and stale heartbeat tests, all 143 host tests passed. A disposable worker waited for a missing key and recovered 5.03 seconds after abrupt child loss with a prior retry. Its replacement survived supervisor loss and a new watcher adopted it. Prior settings, viewer key, events and still bytes survived. Other tests exercise an occupied port without probing it, duplicate watches, stale state, and simulated retry timing. See [source recovery](../tests/test_offline_dashboard.py) for a simulated missing peer. No real outage was injected.

**Combined check with [#28](https://github.com/qayshp/AmbientGuardian/pull/28) at `56902a0`.** The 155-test Windows host suite and the paired browser rehearsal passed together after the merge into this branch. The disposable worker recovered in 4.91 s with both Stop and the optional passage review enabled for testing. A newly invoked watcher preserved the worker, route and prior records. An unapproved change of route blocked the next worker. The running private host continues to use its own adapter.

The next gate is to review per-user startup examples, then separately approve and test each OS. Record sign-in versus unattended boot, elapsed recovery, duplicate starts, single writer, intact history, progressing sources, Stop, restart while stopped and rollback. These tests establish no machine startup, sleep behavior or hardware acceptance.
