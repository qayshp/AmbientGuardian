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

At this checkpoint only the CLI help and an in-process Windows smoke check of disposable demo provisioning, preflight, Enable and Stop ran. The foreground example, real child supervision and full suite on this branch have **not** run. The paired adapter expects fingerprinted HTTPS sources. The existing private ADB transport needs an identity-verifying adapter before an unattended rollout. Do not send tokens to an arbitrary loopback listener or remove an unavailable device.

## Next verification

Write disposable process tests for duplicate launches, child and supervisor loss, clean exit while enabled, backoff, missing prerequisites, occupied port, stale heartbeat and Stop across restart. Confirm no replacement keys, settings or archive, preservation of authorized stills, and recovery of fresh observations. Run `python -m unittest discover -s tests -v` and the browser rehearsal. Document rollback, startup integration and remaining host-specific tests before a review PR. Require operator approval for any production switch. Keep private paths, keys, reports, addresses and live data outside Git.
