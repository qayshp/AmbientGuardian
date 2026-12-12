# Start here to continue AmbientGuardian

**Checkpoint · December 12, 2026 · Android-first architecture selected · M0 in progress**

AmbientGuardian turns existing Android clocks into supervised, local room monitors. A caregiver should be able to see when and where someone was last visible, what evidence is fresh, and when the location is unknown. The current pilot runs the dashboard on a computer. The chosen direction puts monitoring, inference, history, viewing and updates on Android, with phones and laptops as optional viewers.

## Pick up the next task

Start from `main`. Read [the roadmap](roadmap.md) for priorities, [the deployment plan](deployment-proposal.md) for the agreed direction and tests, and [the privacy rules](privacy.md) before working with devices. The implementation is still at the first feasibility milestone. A merged planning document does not establish that the corresponding hardware experiment passed.

| Work item | Starting point | Completion evidence |
| --- | --- | --- |
| **M0A · Update without a computer** | [Installer lab](../android/m0test/README.md) and [release notes](guardianclock-updates.md). The debug app can request its own update. | With approval for setup, try the two builds first on Portal, then both Fires. Record installer and picker availability, cancel and retry, installed version, retained setting and exact prompts. Separately prove that an updater can update another harmless app. No camera needed. |
| **M0B · Portal capacity** | Extend the [Android lab](../android/README.md#camera-free-cpu-measurements) with three clocked public inputs, representative archive writes and a minimal phone view. | Compare on-time results, age, clock continuity, CPU, memory, temperatures and storage growth. Run with internet blocked, no ADB transport and a slow or missing peer. Use the [combined trial](deployment-proposal.md#combined-trial) for the later attended test. |
| **Parallel · Dashboard and field validation** | Rehearse with [public fixtures](two-room-pilot.md#rehearse-without-cameras). The [two-room pilot](two-room-pilot.md#attended-walkthrough-and-shutdown) is a labelled validation protocol. | Test the distinction between a fresh observation, a confirmed room and an unknown interval. Require independent labels for accuracy claims. |

**Useful first task in a fresh conversation.** Continue M0B with public fixtures only. Inspect how the lab schedules inputs, establish a reproducible three-source baseline, and report the difference between frames delivered and results within the two-second limit. Keep the running household dashboard and all physical cameras untouched.

## Current implementation and chosen direction

| Area | Implemented and measured | Next design |
| --- | --- | --- |
| Displays | GuardianClock shows time, weekday, daypart and date. Each device has full-frame preview and local Start and Stop. Day Clock remains a separate fallback. | One signed Home package with optional hub capability. Keep launcher and clock recovery independent of inference. |
| Person detection | Python GuardianHub runs the dashboard detector. Android GuardianHub Lab is developer instrumentation. Portal handled its own live feed and the two Fire feeds in **separate** trials. | Portal handles three sources first. If deadlines slip, measure scheduling changes and Fire inference on fresh frame delivery before shifting workloads. An existing computer is a fallback. |
| Networking | Pilot startup reads per-install credentials and creates ADB forwards. Direct Wi-Fi was tested with fixtures and developer pairing. | Pair each source separately, verify pinned HTTPS before credentials, and use home Wi-Fi for camera traffic. Use Tailscale for authorized viewing and diagnostics. Test cold start without internet. |
| Viewing and history | The [Python dashboard](../hub/README.md#local-room-dashboard) is on loopback. Viewer-key sessions survive refresh for up to 12 hours. Passkeys use `localhost`. Timeline and consented stills persist. The overview’s last sighting is session state. | Reuse the web UI on a Portal hub. Establish trusted private HTTPS and new passkey enrollment for a new hostname. Rehearse [history migration](deployment-proposal.md#moving-history-without-losing-events) on a copy. |
| Updates | [CI](../.github/workflows/android.yml) builds debug APKs. M0 is an isolated installer and boot experiment. | Try Obtainium with signed GitHub releases and attended system confirmation. Keep automatic camera recovery off. Production signing, the Home APK and unattended device recovery are pending. |

The [three-device clock run](experiments.md#three-device-guardianclock-30-minute-run) showed every minute and a fresh frame in every ten-second window for 30 minutes. The [one-minute inference trials](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) had 23/30 and 22/30 usable local Fire results, 30/30 local Portal results and 30/30 per Fire via the Portal with its camera off and a computer relay. These are timing results. Identity, direction of travel, reliable stillness, falls and automatic care alerts remain unproven.

## Rules that protect the pilot

- Use public or synthetic fixtures by default. A previous live check gives no standing permission for a new camera test. Arrange device-specific notice, consent and a stop time. Keep Day Clock and its data, launchers, permissions and startup configuration intact. Get separate approval for special access and physical reboots.
- Keep household data, locations, credentials, addresses, device identifiers, private logs and archives outside this public repository. Never assume a device is online or a camera is active. Verify local Wi-Fi, Tailscale and application health separately.
- Grouping repeated detections is a display choice. Preserve individual events and original IDs. Rename updates captions, move affects future events only, and merge resolves both room histories together. [API contract](../protocol/README.md#dashboard-history)
- **Excluding a source or turning off its stills deletes that source’s retained images.** Pause the writer for migration instead. Restore settings and consent before opening the archive, compare IDs and still hashes, and keep only one writer. Never replace a live archive with a demo.
- A motion or brightness event can occur without visible human presence. Expire stale evidence independently per source. A negative in darkness, an unavailable view or a missed poll cannot establish an empty room.

## Reproduce without hardware

Use the [README setup](../README.md#try-it-without-a-camera) and run the following from the checkout with the host environment active. The alternate port avoids the normal pilot port. Select the demo key file at the path printed on startup.

```sh
python -m unittest discover -s tests -v
python -m hub.dashboard --demo --port 8876
```

Open [the fixture dashboard](http://localhost:8876/) and stop it with Ctrl+C. For Android, use JDK 17 and Android SDK 35. In `android/`, run `./gradlew :m0test:testDebugUnitTest :m0test:lintDebug :clock:testDebugUnitTest :node:testDebugUnitTest` or use `.\gradlew.bat` on Windows. Dependencies need network access the first time. See [CI](https://github.com/qayshp/AmbientGuardian/actions) for full checks.

## Where to record changes

- Update this checkpoint and [roadmap](roadmap.md) when a milestone changes. Keep [architecture](architecture.md) factual and put untested design changes in the [deployment plan](deployment-proposal.md). Keep package and updater details in [GuardianClock updates](guardianclock-updates.md).
- Record test conditions, build, input, route, failures and aggregate measurements in [experiments](experiments.md) or [benchmarks](benchmarks.md). Keep hardware setup and recovery in the [clock runbook](orientation-clock-setup.md). [Issue 1](https://github.com/qayshp/AmbientGuardian/issues/1) covers the dashboard pilot and [issue 2](https://github.com/qayshp/AmbientGuardian/issues/2) covers activity and stills.
- [PR #3](https://github.com/qayshp/AmbientGuardian/pull/3) contributed the installer experiment, release and recovery design, and D1–D14 checks. The reviewed merge preserves the branch history. Its [original roadmap](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md) and [deployment draft](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-deployment.md) are historical. Use the [consolidated acceptance checks](deployment-proposal.md#implementation-and-acceptance) going forward.
