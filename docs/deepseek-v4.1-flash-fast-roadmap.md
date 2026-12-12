# Deployment roadmap: signed releases without recurring ADB

**Status:** proposal for review. No code is changed yet.

This document defines the deployment goal for AmbientGuardian. It moves the project from a developer flow to a household flow. The companion [deployment process](deepseek-v4.1-flash-fast-deployment.md) gives the design, security model and runbook.

The current pilot flow uses ADB for three jobs: frame transport, app install and setup. The Fires lose TCP ADB after a restart. A cable and a computer are then needed to restore the monitoring path. This roadmap removes that recurring cable use.

## Goal

Deploy a tagged release from GitHub to the hub and all three Android devices with no recurring ADB.

The flow must:

1. Build and sign the Android APKs from a Git tag.
2. Publish the signed files and their checksums.
3. Stage the release on the hub computer.
4. Update the hub software and restart it.
5. Offer the correct APK to each device.
6. Carry camera frames from each device to the hub without an ADB forward.
7. Resume capture after a reboot with no cable.
8. Reject a wrong signer or a lower version.
9. Roll back a failed hub release.

The operator approves one release. Each Fire shows one install prompt. The Portal is included only if its install test passes.

### The limit of "automatic"

Android does not let a normal app install a package without a user action. Silent install needs device owner, root or a privileged system app. This project rejects those options. The goal therefore removes the cable and the ADB command. It does not remove the final install tap.

"Automatic" in this document means:

- No manual build.
- No manual copy of files.
- No manual hub restart.
- No ADB forward or reverse for frames.
- No ADB command after a reboot.
- One visible install confirmation on each Fire.

The Portal may need one ADB install per release. A test in M0 decides this. If the test fails, the Portal stays on a fixed build and this document states that limit.

The first signed release also needs one uninstall and one new pairing on each device. The current builds use the debug key. A new release key cannot update a debug-signed app. Later signed releases keep app data and pairings.

## What success looks like

A deployment is successful when all of these are true:

- A release tag produces signed GuardianClock, GuardianNode and GuardianUpdater APKs, `SHA256SUMS` and `update.json`.
- The hub runs the new code and reports the tag in its health output.
- A Fire on the previous signed release shows one update prompt. The update keeps the app token and the room assignment.
- A rebooted Fire sends fresh frames to the hub with no cable and no ADB command.
- The hub receives frames over a pinned TLS link from each device, with no `adb forward`.
- The updater rejects a debug-signed APK and an APK with a lower `versionCode` before the system installer opens.
- The hub returns to the previous release when the new release fails its health check.
- No `adb forward` or `adb reverse` mapping exists during a 30-minute pilot run.
- The system starts and monitors with the internet blocked, if the LAN and hub are up.

## Scope

### In scope

- Two Fire 7 tablets and one Portal Go.
- GuardianClock, GuardianNode and GuardianUpdater APKs.
- The Python hub on a Linux mini PC.
- Signed GitHub releases.
- A direct TLS frame path from each device to the hub.
- A small updater app on each Android device.
- A public GitHub repository with public release assets.
- Boot recovery and update recovery.
- One approval per release.

### Out of scope

- Google Play, Amazon Appstore, F-Droid or Meta store listing.
- Device owner, root, custom ROM or Play Services.
- Silent install.
- Firmware or OS updates.
- Public camera endpoints, cloud inference or remote access.
- Making the camera or hub endpoints public. Only the app code and release files are public.

## Proposed design

| Layer | Proposal | Fallback |
| --- | --- | --- |
| Build | GitHub-hosted runner builds unsigned release APKs from a tag. | Debug builds stay as they are. |
| Sign | GitHub-hosted job in a protected `release` environment. One reviewer approves. The key is in an environment secret. | Offline signing on a separate machine, then a manual upload. |
| Publish | The sign job creates the public GitHub Release. A hub sync timer verifies, stages and deploys it. | Manual `gh release upload` and a manual sync run. |
| Hub | systemd services on a Linux mini PC. Dashboard stays on loopback. A separate update server uses LAN TLS. A sync timer pulls the release. | Windows laptop with Task Scheduler. Not recommended. |
| Frames | Device TLS listener, pinned by the hub. Bearer token on every request. | One-time SSH forward. This keeps a cable dependency and is not the target. |
| Device check | GuardianUpdater checks the hub once a day and on boot. | Obtainium with a public release repo. |
| Device install | `PackageInstaller` with a visible prompt. One tap. | Silk browser download page. |
| Reboot | Opt-in boot receiver starts capture. `MY_PACKAGE_REPLACED` restarts after an update. | One manual Start tap. |
| Portal | Test in-app install in M0. | Manual ADB install per release. |
| Rollback | Previous tag rebuilt with a higher `versionCode`. | Uninstall and re-pair. |

## Milestones

### M0: Prove the unknowns (1–2 days)

Do these tests before writing release code. Each test can change the design.

The test app is in [`android/m0test/`](../android/m0test/). It has the self-update flow and the boot receiver. It has no camera and no network. [Test app steps](../android/m0test/)

1. **Fire in-app install.** Install the M0 test app on one Fire. Use its `PackageInstaller` session to install a newer version of itself. Record the prompt, the required setting and the result.
2. **Portal in-app install.** Do the same on the Portal. Also try an APK download in the Portal browser. Record whether the system shows an installer.
3. **Fire boot start.** Use the M0 test app. Reboot the Fire with the screen unlocked. Record whether a foreground service starts with no ADB.
4. **Hub TLS pin to a device.** Serve one test frame from a Fire's direct listener. Fetch it from a Python client on the hub with the device certificate pinned. Record the failure when the pin is wrong.
5. **Hub TLS pin from a device.** Serve one file from the hub with a self-signed certificate. Fetch it from a Fire with a pinned certificate. Record the failure when the pin is wrong.
6. **Update interruption.** Install a new version of GuardianClock while it is capturing. Record the capture gap and whether `MY_PACKAGE_REPLACED` restarts it.

**Exit:** a written result for each test. The Portal scope is fixed. The Fire install and boot paths are proven. The Python pinning path is proven. No release code is written before this.

### M1: Release identity (2–3 days)

- Create one release keystore. Back it up in two offline places.
- Add a release build type to `clock` and `node`.
- Set `versionCode` from the tag. Set `versionName` from the tag.
- Add a `release.yml` workflow. A tag starts the build. A GitHub-hosted sign job in the `release` environment signs, verifies and publishes after one approval.
- Create the `release` environment. Add a required reviewer and turn on prevent self-review. Limit it to `v*` tags.
- Store the keystore and its passwords as environment secrets. Keep two offline backups.
- Add `SHA256SUMS`, `build-info.json` and `update.json`.
- Record the signer certificate SHA-256 in the repository. This value is public. It is the pin for the updater.
- Plan the one-time migration from the debug-signed builds: uninstall, install the signed build, pair again.
- Add a rollback build path. A rollback uses a higher `versionCode`, not a lower one.

**Exit:** tag `v0.2.0` gives installable signed APKs after one environment approval. `apksigner verify --print-certs` matches the recorded digest. The debug workflow is unchanged. The migration steps are written and tried on one device.

### M2: Direct frame path without recurring ADB (3–4 days)

This milestone removes the ADB forward from the monitoring path. Without it, a rebooted Fire still needs a computer to send frames.

- Add a small network setup screen to GuardianClock. It stores the device Wi-Fi address and the hub Wi-Fi address. It passes them to the capture service on Start.
- Show the device certificate SHA-256 and the pairing values on that screen. The operator can copy the certificate and token once. On-screen pairing is a later improvement.
- Extend the device certificate validity from 2 years to 10 years. A short certificate forces a re-pair during the pilot.
- Add per-source certificate pinning to the Python hub. The hub config gets a `ca_file` for each device. The hub trusts only that certificate and disables hostname checks, because the address can change.
- Reserve LAN addresses for the hub and each device. If the router cannot reserve, set a static address outside the DHCP pool.
- Test that the device listener rejects an unpaired certificate and a wrong bearer token.
- Test a reboot. The capture service starts, binds the listener and the hub polls. No cable.
- Test an app update. The listener returns with the same certificate and pairing.

**Exit:** a 30-minute run with three devices and no ADB forwards. Reboot one Fire in the middle. All sources recover without ADB. A wrong device certificate and a wrong token are rejected with a clear error. The hub shows the direct TLS state for each source.

### M3: Hub staging and self-update (2–3 days)

- Install a Linux mini PC on wired Ethernet. Use a DHCP reservation.
- Create `guardian` and `guardian-deploy` users. Keep settings, archive and keys outside the repository.
- Add `guardian-dashboard.service` and `guardian-updates.service`.
- Add `/healthz` with version, commit and uptime.
- Add `guardian-sync.timer` and `guardian-sync.service`. They poll the public release, verify the checksums and the signer digest, and call the deploy script. Do not add a self-hosted runner.
- Add a deploy script with an atomic release switch, a health check and an automatic rollback.
- Keep the dashboard on loopback. Serve updates on a separate LAN port with TLS.
- Add a pre-deploy archive backup.

**Exit:** a tag deploys the hub with no SSH and no runner on the hub. A failed health check restores the previous release. The archive is intact. The dashboard is not reachable from the LAN. The update server serves only the staged files.

### M4: GuardianUpdater (3–5 days)

- Add `android/updater` and its release build type. It has no camera and no foreground service. It can update GuardianClock, GuardianNode and itself. Add it to the release workflow and the manifest.
- It reads `update.json` over pinned TLS.
- It checks the package name, `versionCode`, size, SHA-256 and signer certificate.
- It downloads to app cache and starts a `PackageInstaller` session. The system shows the install prompt.
- It shows the current version, the available version, the last check and the result.
- It checks once a day with `JobScheduler` and once after boot. Add the updater's own boot hook. The clock's boot receiver is separate.
- It opens the exact "Install unknown apps" setting when the permission is missing.
- It keeps the downloaded APK until the install result is known.

**Exit:** one Fire updates from `v0.2.0` to `v0.2.1` with one tap. The token survives. The updater can replace itself with a newer signed build. A debug-signed APK and a lower `versionCode` are rejected before the installer opens. An offline check fails with a clear message and no crash.

### M5: Reboot and unattended recovery (2–3 days)

- Add `RECEIVE_BOOT_COMPLETED` and a boot receiver to GuardianClock.
- Make auto-resume an explicit, stored choice. The default is off.
- Clear the auto-resume choice on Stop. A deliberate stop must stay stopped after a reboot.
- Add `MY_PACKAGE_REPLACED` to restart capture after an update only when auto-resume is on.
- Test the clock as the default home. If Fire allows it, the clock appears after boot. If not, capture still starts and one Home press shows the clock.
- Test a locked screen. A locked device needs one unlock. Record this limit.
- Test a power loss.

**Exit:** an unlocked Fire resumes capture after a reboot with no ADB and no taps. Auto-resume off stays off. A power loss gives the same result after power returns.

### M6: Pilot deployment (about 1 week)

- Freeze features.
- Deploy `v1.0.0` or the agreed pilot tag.
- Run checks D1–D14.
- Run a 7-day soak with the hub and all three devices.
- Run a rollback drill.
- Write the operator runbook result and the open limits.

**Exit:** all checks pass, or each failure has an accepted workaround. The caregiver can run a release without a developer.

## Acceptance checks

Each check has a method and a pass condition. Do not change the method during the check. Record the tag, device, time and result. Keep serials, addresses and room names out of Git.

| ID | Check | Method | Pass condition |
| --- | --- | --- | --- |
| D1 | Tag build | Push the pilot tag, for example `v1.0.0`. Watch the release workflow. | The clock, node and updater APKs, `SHA256SUMS` and `update.json` exist. The workflow is green. |
| D2 | Signer identity | Run `apksigner verify --print-certs` on the clock, node and updater APKs. Compare each digest with the recorded value. | Every APK has the release certificate. No debug certificate is present. |
| D3 | Version | Read `versionName` and `versionCode` from the APK and the updater screen. | They match the tag and the formula. The value is higher than the installed value. |
| D4 | Hub deploy | Approve the sign job. Let the hub sync run, or start it. Open `/healthz` and the dashboard. | The hub reports the new tag and commit. The health check passes. The pre-deploy backup restores, and prior events remain. |
| D5 | Hub rollback | Deploy a test release with a failing health check. | The script restores the previous release. The hub is healthy again. |
| D6 | Direct frame path | Enable auto-resume. Start a 30-minute run on all three devices. Keep `adb forward --list` empty. Reboot one Fire in the middle. Then serve a wrong device certificate and a wrong token. | Frames arrive from each device over pinned TLS. No mapping appears. The rebooted Fire recovers without ADB. The wrong certificate and token are rejected with a clear error. |
| D7 | Fire update | Use GuardianUpdater on one Fire. Install the new signed version. | One prompt. Install succeeds. The token and room assignment remain. Capture resumes. |
| D8 | Wrong signer | Serve a debug-signed APK with a valid manifest. Try to update. | The updater stops before the installer. It shows "wrong signer". |
| D9 | Lower version | Serve an APK with a lower `versionCode`. Try to update. | The updater stops before the installer. It shows "already current" or "downgrade blocked". |
| D10 | Reboot | Enable auto-resume. Reboot an unlocked Fire. Wait for the hub to show fresh frames over the direct link. | Fresh frames arrive with no cable and no ADB. The clock is visible or one Home press away. |
| D11 | Offline LAN | Block internet egress. Keep the LAN and hub up. Run a short check. | Clock, direct frames, hub and updater check work. No outside request is needed. |
| D12 | Portal decision | Run the M0 test on the Portal. Record the result. | The result is written. If in-app install works, run D7 on the Portal. If not, the manual path is documented. |
| D13 | Rollback drill | Rebuild the previous tag with a higher `versionCode`. Deploy it. | The device accepts it as an update. The token survives. The old version is not installed as a lower code. |
| D14 | Debug migration | On one device, uninstall the debug build. Install the signed build. Pair again. Then update to the next signed release. | The one-time migration succeeds. The later update keeps the token and the direct pairing. |

## Decisions needed

1. **Hub machine.** Recommend a small x86 mini PC on wired Ethernet. The current laptop sleeps and moves. A mini PC can run systemd, the sync timer and the update server. Approve it or name another always-on Linux host.
2. **Signing location.** Recommend GitHub-hosted signing with the key in the `release` environment secret. The alternative is offline signing on a separate machine with a manual upload. A self-hosted runner is not recommended on a public repository.
3. **Approval model.** Recommend the GitHub `release` environment with required reviewers and prevent self-review. On GitHub Free this works on public repositories. A switch to private would turn the rules and secrets off.
4. **Portal scope.** Recommend: include the Portal only if the M0 in-app install test passes. Otherwise keep it on a fixed build and exclude it from automatic updates.
5. **Release visibility.** Recommend public release assets, because the repository is public and the release files contain no household data. The release key is the gate for installs, not file secrecy. The hub update server still gives the devices one stable address.
6. **Update timing.** Recommend installs only while monitoring is stopped, with an agreed maintenance window.
7. **Direct pairing.** Recommend a one-time USB copy of the device certificate and token for the pilot. On-screen pairing is a later improvement. The goal is no recurring ADB, not zero ADB at first setup.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Fire blocks the installer or boot start | The no-ADB goal fails on Fire. | M0 test first. Fallback: Silk download page and one manual Start. |
| Portal blocks in-app install | Portal updates need ADB. | Keep the Portal on a fixed build. Record the limit. |
| Release key loss | Every device needs an uninstall and a new pairing. | Two offline backups. Record the certificate digest. Test a restore. |
| Key theft | An attacker can sign a malicious update. | Key in a protected environment. Required reviewer. Prevent self-review. Protect the tag and the default branch. Use 2FA. Keep offline backups. |
| Compromised GitHub account | An attacker can try to sign code. | The environment needs a reviewer. It allows only `v*` tags. Read the workflow diff before approval. |
| Hub sync stops | The hub does not pick up a new release. | The running release stays. Check the timer. Run the sync by hand. The update server keeps serving the staged files. |
| Bad hub release | Monitoring stops. | Health check. Automatic rollback. Deploy while monitoring is stopped. |
| Bad device release | The clock stops or the app crashes. | Keep the previous release on the hub. The updater verifies the signer. A rollback build uses a higher code. |
| Hub or device address change | Direct frames or updates stop. | DHCP reservations. Static addresses outside the pool as a fallback. |
| Device certificate expiry | Direct frames stop after 2 years. | Extend the certificate to 10 years in M2. Record the expiry. |
| First signed release | The debug apps must be removed. | Plan one migration session. Record the new pairing. |
| Disk full | Hub or archive fails. | Retention limits. Free-space check. Alert in `/healthz`. |
| Power loss | Hub or devices stop. | BIOS restore on power. Services enabled at boot. Boot receiver. Test it. |
| Fire OS update | Sideload or boot behavior changes. | Pin the OS version if possible. Retest after an OS update. |
| Locked screen after reboot | Capture waits for an unlock. | Record the limit. Keep the pilot devices on an agreed lock policy. |

## What this does not solve

- Silent install.
- A guaranteed Portal update path.
- A public app store.
- Zero ADB at first setup. One-time install and pairing may use a cable.
- A hub that can report its own death. A separate heartbeat is needed.
- A locked screen that needs one unlock.
- A fire or theft of the hub. The archive and key need physical protection.
- A signed manifest. The APK signature is the gate. TLS pinning limits tampering. A forged manifest can cause a failed install or a nuisance prompt, not code execution.
- Remote monitoring over the internet. The direct frame path is LAN-only. Remote viewing uses the hub dashboard through SSH or Tailscale.

## First actions

1. Approve or change the seven decisions.
2. Run the M0 tests on one Fire and the Portal.
3. If M0 passes, create the release key and the M1 build.
4. Do not change the camera or monitoring logic for deployment. The only camera-path change is the direct listener setup and the boot opt-in.
