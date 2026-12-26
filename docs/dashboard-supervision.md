# Dashboard supervision checkpoint

**December 25, 2026 · In progress on `feat/portable-dashboard-host` based on [1a23b85](https://github.com/qayshp/AmbientGuardian/commit/1a23b85).** See [#19](https://github.com/qayshp/AmbientGuardian/issues/19) for acceptance. This branch has no production sign-off. Do not use it to replace a working launcher yet.

## Resume here

- The [Windows pilot](experiments.md#december-25-2026--automatic-reports-and-source-gaps) was upgraded through [#26](https://github.com/qayshp/AmbientGuardian/pull/26) at `c6c2d5e`. Preserve the separate supervised writer, sleep hold and loopback viewer. Neither this development branch nor its locks run that pilot.
- [#25](https://github.com/qayshp/AmbientGuardian/pull/25) automatic text reports are enabled on the pilot. First-run catch-up and paired download passed. Confirm unattended operation across a morning boundary separately.
- The [source recovery tests](../tests/test_offline_dashboard.py) retained prior events and stills through a simulated peer outage. No production outage was injected.
- This checkpoint prototypes [operator controls](../hub/supervisor.py), the [dashboard child](../hub/managed.py) and [process locks](../hub/leases.py). It also adds an existing-archive open mode and shares the writer lock with the dashboard CLI. The private pilot uses a different launcher and lock. Never start both against the same archive.

## Disposable baseline

Use the [host environment](../CONTRIBUTING.md#host-baseline). Choose a **new absolute** directory outside the checkout. The `demo` command refuses an existing directory. Use the same absolute path below and an unused port. On Windows, Python must come from the host virtual environment.

```sh
python -m hub.supervisor --home "/absolute/new/demo" demo --port 8766
python -m hub.supervisor --home "/absolute/new/demo" check
python -m hub.supervisor --home "/absolute/new/demo" enable
python -m hub.supervisor --home "/absolute/new/demo" watch
```

The proposed foreground watch runs until Stop. From a second terminal use `status` and `stop` with the same `--home`. Verify a paused state and released writer before any replacement. The code does not install a scheduled task or configure a camera. Treat a stale heartbeat as an operator investigation. Never kill a process solely by port or PID.

**December 25, 2026 · Windows 11 ARM64, CPython 3.12.10.** Run `python -m unittest discover -s tests -p test_supervisor.py -v` from the host environment. The eight initial tests after `588b911` passed. A real test worker waited for a missing viewer key, returned 5.16 s after abrupt child loss with a previous retry, survived loss of its supervisor and was adopted without a duplicate writer. The prior stills, settings, key and metadata survived. Stop and a new watch invocation stayed paused. Simulated time covered retry storms and the 60-second ceiling. An occupied port received no probe. These disposable tests do not establish boot, sign-in or long-running host behavior. The HTTPS adapter is distinct from the private pilot's identity-checked ADB transport.

## Failure boundaries

At `f4bfdf4`, a disposable SQLite writer interrupted mid-transaction left a rollback journal that made a read-only startup fail. Now only the writer lease owner opens in existing-file read/write mode to allow SQLite recovery. A separate `check` stays read-only. The worker verifies the archive identity, roster and explicit still consent again on the final connection before any reconciliation. Missing inputs and consent mismatches fail closed. A Stop write that fails for lack of disk space falls back to removing the supervisor's own enable marker. The marker is separate from the settings, archive and pairing key.

The Windows focused suite passed 11 tests including an abrupt writer exit during a transaction, integrity check after recovery, replacement-archive rejection and a simulated full disk. Repeat with `python -m unittest discover -s tests -p test_supervisor.py -v`. Test only disposable data.

## Next verification

Review lock and archive races, run `python -m unittest discover -s tests -v` and the browser rehearsal, then document rollback and per-user startup examples. Never send credentials to an unverified loopback listener or silently drop a missing source. Require operator approval for an actual startup or production switch. Keep private paths, keys, reports, addresses and live data outside Git.
