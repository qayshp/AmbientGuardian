# Start here to continue AmbientGuardian

**Reviewed December 13, 2026 · Code baseline `2738522` · M0 · Clock recovery first**

GuardianClock keeps an orientation clock on screen while a consenting household tests local room monitoring. In the [current pilot](architecture.md#running-pilot), the computer runs person detection and serves the timeline. The [selected design](deployment-proposal.md#proposed-data-flow) moves those jobs to Android, with the Portal Go as the first hub candidate. Evidence of a sighting does not establish identity, a fall or continuous occupancy.

## Establish the current state

Start at the [repository](https://github.com/qayshp/AmbientGuardian) on `main`. With no checkout, use `git clone https://github.com/qayshp/AmbientGuardian.git` and enter `AmbientGuardian`. In an existing checkout inspect local changes first. Verify the remote privately before fetching. Substitute the intended upstream name in a fork.

```sh
git status --short --branch
git log -1 --format="%h %cs %s"
git remote -v
```

With the intended remote confirmed and network available, refresh and compare.

```sh
git fetch origin --tags
git branch -avv
git log --oneline --left-right HEAD...origin/main
git branch -a --no-merged origin/main
```

A fetch updates references without replacing work. Review divergence and uncommitted files before switching branches. Offline, state the last local SHA and mark remote status unknown.

Check [open work](https://github.com/qayshp/AmbientGuardian/issues), [PRs](https://github.com/qayshp/AmbientGuardian/pulls), [builds](https://github.com/qayshp/AmbientGuardian/actions) and [releases](https://github.com/qayshp/AmbientGuardian/releases) against the SHA being tested. At review there were three open issues, no open PRs and no unmerged branch tips. The remaining FreeBuff branch was merged through [PR #3](https://github.com/qayshp/AmbientGuardian/pull/3) at `62f9662`. Check for newer work before acting on this snapshot.

## Current implementation and chosen direction

| Layer | Evidence and limits |
| --- | --- |
| **Source and CI** | [`2738522`](https://github.com/qayshp/AmbientGuardian/commit/2738522) changed only documentation after [`62f9662`](https://github.com/qayshp/AmbientGuardian/commit/62f9662). [Windows and Ubuntu photo and pose tests](https://github.com/qayshp/AmbientGuardian/actions/runs/49035733719) passed at `2738522`. [Android CI](https://github.com/qayshp/AmbientGuardian/actions/runs/49035337778) passed at `62f9662`, including the API 35 emulator upgrade by ADB. [Clean export at `2738522`](experiments.md#december-13-2026--portable-baseline) · [Installer verification](experiments.md#installer-lab-and-handoff-verification) |
| **Published** | The sole [November 30 lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) at `f1b6c27` contains standalone debug Node and Lab APKs. Its original “private” wording and deferred camera checks are historical. The repository is public. Current CI produces temporary debug artifacts including Clock and a separate M0 pair. No production Home release or updater channel exists. |
| **Physical evidence** | On December 1, [GuardianClock](experiments.md#guardianclock-on-the-physical-portal-go) was tested from the `2df0b2c` source. [`03a6c57`](https://github.com/qayshp/AmbientGuardian/commit/03a6c57) records 30 minutes of clock and frame continuity. The [December 9 report](experiments.md#december-9-2026--three-device-room-activity-deployment) records updated scene-capable clocks on both Fires and Portal. The replacement APK digest is unresolved. Do not infer currently installed versions, grants, connectivity or camera state from these records. |
| **Computer pilot** | [GuardianHub](../hub/README.md#local-room-dashboard) polls paired clocks, runs NanoDet and serves a loopback browser. The last unambiguous sighting is session state. Configured timelines and opted-in stills persist up to 15 days, subject to storage. [Room IDs and aliases](../protocol/README.md#dashboard-history) survive renaming and merging. Verify the running process and archive separately before maintenance. |
| **Android experiments** | [Live timing](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) measured 23/30 and 22/30 usable results on the Fires and 30/30 on the Portal. Portal also returned 30/30 per Fire with its own camera off and a computer relay. [Direct Wi-Fi](benchmarks.md#sustained-fixture-results) used public fixtures. Three simultaneous sources, a viewer and storage on Portal remain unproven. |

## Pick up the next task

Use [Contributing](../CONTRIBUTING.md) for setup and checks. Choose one row. The [roadmap](roadmap.md) gives the agreed sequence. The [deployment plan](deployment-proposal.md#implementation-and-acceptance) defines the gates.

| Work | First step without hardware | What still requires an operator |
| --- | --- | --- |
| **First · [M0C · Clock recovery](https://github.com/qayshp/AmbientGuardian/issues/4)** | Read the [incident](experiments.md#portal-clock-interruption), [acceptance criteria](deployment-proposal.md#clock-recovery), [manifest](../android/clock/src/main/AndroidManifest.xml) and [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java). Test recovery decisions with simulated boot, wake, caregiver exit and Stop. | Approve any setup changes and physical reboot separately. Verify the visible clock advances on Portal without camera activation. |
| **M0B · Portal capacity** | Start with the [M0B scope and timing pitfall](deployment-proposal.md#capacity-experiment). Inspect [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) and the [timing notes](../android/README.md#camera-free-cpu-measurements). Prototype three independently timestamped public inputs. Test missed slots, duplicate frames and one stalled peer. Report usable results within 2 s per source separately from deliveries. | Measure on Portal with the clock visible, representative archive writes, a phone viewer and internet blocked. Check clock continuity, gaps and resource costs. The later [combined trial](deployment-proposal.md#combined-trial) needs separate consent for live inputs. |
| **M0A · Updates** | Build the [camera-free pair](../android/m0test/README.md) in one job and review [installation criteria](guardianclock-updates.md#acceptance-and-rollout-order). Debug signers can differ across builds. | Approve setup on one device at a time. Observe an actual prompt, cancel, retry, confirm the installed version and retained setting. Test a separate updater with another harmless package. |
| **Dashboard · [#1](https://github.com/qayshp/AmbientGuardian/issues/1) and [#2](https://github.com/qayshp/AmbientGuardian/issues/2)** | [Rehearse with public inputs](two-room-pilot.md#rehearse-without-cameras). Trace [polling](../hub/dashboard.py), [room evidence](../hub/rooms.py), [event generation](../hub/events.py), [SQLite](../hub/history.py) or the [browser](../hub/web/app.js) as needed. | A full session from a second caregiver device, an independently labelled walk and [motion and lighting cues](two-room-pilot.md#checking-the-activity-timeline) remain to be verified. |

## Rules that protect the pilot

Read [privacy and shutdown](privacy.md) and [operator boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries) before using hardware. Use public fixtures by default. Keep Day Clock and its data. Never reuse household history in a demo. **Excluding a device, disabling stills or opening an archive with mismatched settings can delete retained images.** [Archive safety](../hub/README.md#archive-safety)

## Reproduce without hardware

Run the [host baseline](../CONTRIBUTING.md#host-baseline) or [Android wrapper tasks](../CONTRIBUTING.md#android-without-a-device). No private launcher, account, provider-specific memory or household artifact is needed. [What previous trials ruled out](roadmap.md#what-the-hardware-trials-establish) will help interpret the results.

## Where to record changes

Follow the [documentation map](../CONTRIBUTING.md#maintain-the-record). Keep this page short and update the checkpoint when the starting point changes. The original PR #3 [roadmap](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md) and [deployment draft](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-deployment.md) are historical. Use the [consolidated decisions](deployment-proposal.md#design-decisions) for current design work.
