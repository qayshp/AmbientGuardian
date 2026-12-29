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
| `maintenance` | An update holds the profile. Watcher retries and Enable are blocked, including after installer loss. Stop still works. Check whether the old writer has drained. Follow the [interrupted update procedure](operator-trials.md#interrupted-update) before resuming. |
| `running` | A writer has a recent server and poll heartbeat. Check `watching` separately. A surviving worker may be serving with no restart protection. Restarting `watch` observes the existing lease. |
| `stalled` | Writer still present with no recent heartbeat after the 30 s startup allowance. Request Stop and investigate if it stays stuck. The supervisor never kills a PID, evicts a port owner or starts a second writer to work around a hang. |
| `stopping` / `paused` | Disabled. Wait for both writer and watcher to release before a change. A paused host stays paused across launcher retries. |

A recent heartbeat requires both HTTP loop and poll progress. It is refreshed about every two seconds and expires after 15 seconds. Verify **each source** and **saved reports** separately in the paired UI. Only the local controls report launch state. No HTTP health probe sends a viewer credential. Worker output is suppressed. Keep `supervision/`, including the current progress record and intent, private. A second watch exits with code 24. While enabled, a child exit, including code zero, triggers retries after 2, 4, 8, 16, 32 and then 60 seconds. A two-minute run resets the delay. An external launcher is needed to recover loss of the watcher itself.

## Existing profiles and rollback

**Only for a separately approved installation.** Use an owner-only directory (POSIX mode 0700 and files 0600, or corresponding Windows access restrictions). The supervisor, dashboard CLI and legacy import CLI in this revision share one writer lease beside the archive. Embedded or older programs may use different locks. Verify a single writer independently. Do not share the disk over a network, link files, reassign the directory or run a fixture against a household archive.

- `host.json` requires these fields, for example `{"mode":"paired","port":8765,"morning_reports":false}`. Choose the port and [local report opt-in](../hub/README.md#automatic-morning-reports) during setup.
- For [#28](https://github.com/qayshp/AmbientGuardian/pull/28), additionally set `"passage_review":true` in `host.json` and supply the [route document](../hub/README.md#experimental-passage-review) as `passage.json` beside it. Omit the flag to stay off. The route is checked at enable and bound to that generation. Restore missing files with their original approved content. Stop before intentional edits. Never enable this inferred review from room names alone.
- The optional [compact comparison](../hub/README.md#nightly-numbers-and-fixed-reference) uses `"nightly_history_from":"YYYY-MM-DD"` in the same profile. This requires paired mode, annual history, enabled reports and a three-room route. Only set it after approval. Recheck the first eligible ending date when enabling. Changing that field requires a new generation and cannot override a prior clear.
- Restore the matching `dashboard-settings.json`, `dashboard-viewer.key`, `dashboard-history.sqlite3`, existing passkeys and report directory together. [Archive safety](../hub/README.md#archive-safety) governs intentional consent changes and retirement. This child cannot initialize or retire a production source.
- `sources.json` uses the [existing bindings](../hub/pairing.py). The portable child accepts verified HTTPS endpoints with distinct, previously verified token fingerprints. A missing per-source token or offline device can recover independently. Keep its roster entry. The pilot's ADB route verification requires a separate adapter.
- Run `check` before `enable`. Check inspects existing inputs read-only and may fail after an interrupted SQLite transaction. Only a writer lease owner may open the existing file read/write for normal journal recovery. Never delete a journal or generate a replacement archive. Restore matching prerequisites on failure. Archive identity, viewer key, host options and source configuration are bound at enable. Stop and re-enable after an authorized change. Normal display edits remain possible via the paired dashboard.
- For rollback, issue `stop`, verify both locks free, disable the approved startup entry and restore the previous known-good launcher with its matching configuration. Keep the archive, keys, consent and saved reports. Validate advancing per-source samples, past records, one writer, sleep policy and Stop again. Rehearse with disposable data first.

## Per-user startup examples

These optional [examples](../tools/dashboard_startup.py) recover the **watcher after sign-in**. The watcher recovers the worker. Both examples invoke only `watch`. An explicit `enable` is still required. When paused the minute check exits without starting a server. No password, elevated service, shell wrapper, camera command, sleep override or automatic enable is included. Do not depend on a session surviving sign-out or on missed ticks being replayed. An unattended boot would need a separately reviewed account, machine startup, protected executable and secret storage, network readiness, disk access before sign-in and power policy.

Finish the [demo rehearsal](#camera-free-rehearsal) first and leave it paused with both locks free. Use the same user, activated venv, reviewed checkout and absolute private demo directory. Keep code and dependencies protected from other writers. Avoid shared drives, links, expanding paths and writable downloads. The renderer prints a definition to standard output. It cannot check ownership or the physical disk. Treat the output, scheduler history and paths as private. Never point an example at the pilot. Only the preview steps below belong in a coding assignment.

### Windows preview

In an ordinary PowerShell window from the checkout, substitute the demo directory. This parses the XML in memory. No task is registered.

```powershell
$directory = 'C:\Private\Clock demo'
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$xml = (python -B -E -s tools/dashboard_startup.py --home $directory --windows-sid $sid) -join [Environment]::NewLine
if ($LASTEXITCODE -ne 0) { throw 'Preview failed' }
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$definition = $service.NewTask(0)
$definition.XmlText = $xml
$definition.XmlText
```

Review the [interactive principal](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-logontype-principaltype-element), the same SID on the logon trigger, least privilege, [one-minute repetition](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-duration-repetitiontype-element), `IgnoreNew` and no execution limit. Verify the actual venv's `pythonw.exe`, checkout, home and final `watch` argument. The sample permits operation on battery. It cannot prevent sleep.

**Only for a separately approved Windows trial.** Check that the name `AmbientGuardian Demo Watch` is unused in the root of Task Scheduler. Register the reviewed definition once using [Register-ScheduledTask](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/register-scheduledtask). Decline any overwrite, credential request or elevation. A manual run checks only this session. The repeating logon trigger needs a new sign-in.

```powershell
$taskName = 'AmbientGuardian Demo Watch'
Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Xml $xml -ErrorAction Stop
Get-ScheduledTaskInfo -TaskName $taskName -TaskPath '\'
```

After `enable`, sign in again to test the trigger. Use `Start-ScheduledTask -TaskName $taskName -TaskPath '\'` for a manual invocation only. Check Task Scheduler **History** if available and use `Get-ScheduledTaskInfo` for the last run. After the Stop check below, compare `Export-ScheduledTask` with the intended action, principal and home. Remove only the matching trial with `Unregister-ScheduledTask -TaskName $taskName -TaskPath '\' -Confirm`.

### macOS preview

On a Mac in a regular user session, substitute the demo directory. Render into a fresh private temporary directory outside `~/Library/LaunchAgents`. Inspect every argument, the checkout and the venv. Never use `sudo`. See [Apple's launchd guide](https://support.apple.com/guide/terminal/script-management-with-launchd-apdc6c1077b-5d5d-4d35-9c19-60f2397b2369/mac) and the installed `man launchd.plist` and `man launchctl`.

```sh
directory="$HOME/Private/Clock demo"
label=com.qayshp.ambientguardian.dashboard
scratch=$(mktemp -d) &&
  preview="$scratch/$label.plist" &&
  python -B -E -s tools/dashboard_startup.py --home "$directory" > "$preview" &&
  plutil -lint "$preview" && plutil -p "$preview"
```

**Only for a separately approved macOS trial.** Confirm the label is unused in `gui/$(id -u)` and no matching file exists. After a successful preview place the reviewed file as `~/Library/LaunchAgents/com.qayshp.ambientguardian.dashboard.plist`, owned by the account, mode 0600. After `enable`, sign out and in. The agent requests a run at load and every 60 seconds. No `KeepAlive` loop. Check `launchctl print "gui/$(id -u)/$label"` and local Console entries for the label. After the Stop check below verify the job and path, then use `launchctl bootout "gui/$(id -u)/$label"` and move only the matching plist outside LaunchAgents. Keep the profile and history.

### Check Stop and rollback

Use `python -m hub.supervisor --home "<absolute demo directory>" status` with the actual directory. Scheduler success cannot establish a working dashboard. Verify one watcher and one writer, prior history, advancing samples and recovery after a controlled interruption of only the disposable process. Use the same command with `stop`. Wait for `paused` with both locks free. Recheck across two minute ticks and a fresh sign-in. Resume with `check` then `enable` and verify again. Before removal Stop once more. After removal verify the entry is gone and the profile stays paused across sign-in. Keep status and logs local. Do not post paths, account IDs or raw logs. See [existing profiles and rollback](#existing-profiles-and-rollback) before any change of host.

## Verification and next work

**December 25, 2026 · Windows 11 ARM64, CPython 3.12.10.** Run `python -m unittest discover -s tests -p test_supervisor.py -v` then the [host suite](../CONTRIBUTING.md#host-baseline). At `f4bfdf4`, an interrupted disposable transaction left a hot rollback journal and a read-only restart failed. At `e9d96dc`, all 141 tests passed, including recovery under the writer lease, SQLite integrity, a simulated full disk during Stop and replacement-archive rejection. The browser rehearsal passed with demo data.

After adding two cross-launch and stale heartbeat tests, all 143 host tests passed. A disposable worker waited for a missing key and recovered 5.03 seconds after abrupt child loss with a prior retry. Its replacement survived supervisor loss and a new watcher adopted it. Prior settings, viewer key, events and still bytes survived. Other tests exercise an occupied port without probing it, duplicate watches, stale state, and simulated retry timing. See [source recovery](../tests/test_offline_dashboard.py) for a simulated missing peer. No real outage was injected.

**Combined check with [#28](https://github.com/qayshp/AmbientGuardian/pull/28) at `56902a0`.** The 155-test Windows host suite and the paired browser rehearsal passed together after the merge into this branch. The disposable worker recovered in 4.91 s with both Stop and the optional passage review enabled for testing. A newly invoked watcher preserved the worker, route and prior records. An unapproved change of route blocked the next worker. The running private host continues to use its own adapter.

**Per-user examples on `3eac2d6` plus this change, Windows 11 ARM64.** All 160 host tests passed in 50.2 s. A disposable child recovered in 5.03 s during the existing process-loss test. Windows Task Scheduler parsed the XML in memory, preserving a path with spaces, Unicode and an ampersand. A separate test ran the rendered `pythonw.exe` action directly through paused, enabled, advancing samples, duplicate invocation, Stop and paused retry. The macOS plist was parsed with Python. On non-Windows CI the same test uses the plist arguments directly. No startup entry was registered. No reboot, logon, launchd or Mac hardware result is established.

Review the definitions and separately approve any OS trial. Record sign-in versus unattended boot, elapsed recovery, duplicate starts, single writer, intact history, progressing sources, Stop, restart while stopped and rollback. Test sleep policy independently.
