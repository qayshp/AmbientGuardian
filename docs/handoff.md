# Start here to continue AmbientGuardian

**December 25, 2026 · Windows pilot verified at [6fffc03](https://github.com/qayshp/AmbientGuardian/commit/6fffc03) · M0C first**

The [product handoff](AmbientGuardian-Product-Handoff.md) describes two goals, a standalone orientation clock and a caregiver account of activity with inspectable gaps. The [pilot](architecture.md#running-pilot) already displays local time and records room events on a computer. It cannot reconstruct a complete night. A reused computer and the Portal Go are both candidates for the [future household hub](deployment-proposal.md#capacity-experiment). Neither candidate has passed the full deployment gates.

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

Check [issues](https://github.com/qayshp/AmbientGuardian/issues), [PRs](https://github.com/qayshp/AmbientGuardian/pulls), [builds](https://github.com/qayshp/AmbientGuardian/actions) and [releases](https://github.com/qayshp/AmbientGuardian/releases) against the SHA being tested. Recheck before assuming a task is available.

## Current implementation and chosen direction

**December 25, 2026 · Coverage and activity grouping.** [PR #23](https://github.com/qayshp/AmbientGuardian/pull/23) added the overnight page. [PR #24](https://github.com/qayshp/AmbientGuardian/pull/24) added sample checks and display grouping. [Deployment evidence](experiments.md#december-25-2026--dashboard-update) confirms all three sources advanced, with intermittent misses. Historical coverage remains unknown. A disposable 126-record browser check covered signal filters, clock hours including a repeated hour, gap boundaries, paging, lock and narrow screens. See [measurement](coverage.md) and [episode tests](../tests/test_episodes.py). Next, exercise source loss and recovery, preserve completed reports locally and make [host recovery](https://github.com/qayshp/AmbientGuardian/issues/19) reproducible without private scripts.

| Layer | Evidence and limits |
| --- | --- |
| **Source and CI** | [Host checks](https://github.com/qayshp/AmbientGuardian/actions/runs/51863867354) and [Android CI](https://github.com/qayshp/AmbientGuardian/actions/runs/51863867319) passed at `6fffc03`. Check the current head separately. [Earlier clean export](experiments.md#december-13-2026--portable-baseline) · [Installer lab](experiments.md#installer-lab-and-handoff-verification) |
| **Recovery failed on Portal** | [December 18 trial](experiments.md#december-18-2026--portal-recovery-trial) with the `d60963b` prototype on `a0602ec`. Three blocked launches after each interruption despite passing simulated checks. Manual opening restored opted-in capture after a crash. Reboot lost the marker and required Start. Shutdown cause untraced. No corresponding Fire result. |
| **Published** | The sole [November 30 lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) at `f1b6c27` contains standalone debug Node and Lab APKs. Its original “private” wording and deferred camera checks are historical. The repository is public. Current CI produces temporary debug artifacts including Clock and a separate M0 pair. No production Home release or updater channel exists. |
| **Physical evidence** | On December 1, [GuardianClock](experiments.md#guardianclock-on-the-physical-portal-go) was tested from the `2df0b2c` source. [`03a6c57`](https://github.com/qayshp/AmbientGuardian/commit/03a6c57) records 30 minutes of clock and frame continuity. The [December 9 report](experiments.md#december-9-2026--three-device-room-activity-deployment) records updated scene-capable clocks on both Fires and Portal. The replacement APK digest is unresolved. Do not infer currently installed versions, grants, connectivity or camera state from these records. |
| **Computer pilot** | [GuardianHub](../hub/README.md#local-room-dashboard) polls paired clocks, runs NanoDet and serves a loopback browser. The last unambiguous sighting is session state. Configured timelines and opted-in stills persist up to 15 days, subject to storage. [Room IDs and aliases](../protocol/README.md#dashboard-history) survive renaming and merging. The event archive lacks continuous coverage, usable negatives and reliable ends. No trip reports or delivery service. Verify the running process and archive separately before maintenance. |
| **Android experiments** | [Live timing](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) measured 23/30 and 22/30 usable results on the Fires and 30/30 on the Portal. Portal also returned 30/30 per Fire with its own camera off and a computer relay. [Direct Wi-Fi](benchmarks.md#sustained-fixture-results) used public fixtures. Three simultaneous sources, a viewer and storage on Portal remain unproven. |

## Pick up the next task

**December 25, 2026 · Source interruptions.** The [session diagnostics](coverage.md#source-interruptions) at `b62e0f6` settled late peers and exposed missing checks. 130 Windows tests passed, including a three-source mid-run failure and recovery with unchanged history. Synthetic Chrome checks covered gap and return messages, scene-only recovery, mobile and desktop layouts and locking. Test live only on an approved host. Investigate timing before blaming any device. These counters do not describe previous nights.

**Morning export · December 25, 2026.** [PR #25](https://github.com/qayshp/AmbientGuardian/pull/25) merged as [57aba49](https://github.com/qayshp/AmbientGuardian/commit/57aba49). The [host jobs](https://github.com/qayshp/AmbientGuardian/actions/runs/51866393387) passed. The equivalent PR tree passed 125 local tests including replacement-archive isolation. [Automatic local reports](../hub/README.md#automatic-morning-reports) are opt-in. Synthetic Chrome checks exercised paired retrieval, exact bytes, filtering, paging, 320–1200 px widths and lock. The recorded `6fffc03` pilot has on-demand review only. After approval, enable the option in the actual supervisor's child, verify a private report against retained metadata, then confirm unattended creation after a real morning boundary. No email or push delivery.

Use [Contributing](../CONTRIBUTING.md) for setup and checks. Choose one row. The [roadmap](roadmap.md) gives the agreed sequence. The [deployment plan](deployment-proposal.md#implementation-and-acceptance) defines the gates.

| Work | First step without hardware | What still requires an operator |
| --- | --- | --- |
| **First · [M0C · #4](https://github.com/qayshp/AmbientGuardian/issues/4)** | Pick [DEV-1, SPIKE-1 or SPIKE-2](tasks.md). Test denied capture, compare supported foreground routes or trace the marker. Keep the last two investigations separate. | [Recovery gate](deployment-proposal.md#clock-recovery) after review. Camera-off first, two unaided minute changes after launcher settles. Separately authorize capture, reboot and fallback checks. |
| **Parallel · Clock usefulness** | [DEV-2](tasks.md#development) tests a household schedule alongside ICU. | Review two layouts from the normal chair or bed, including night conditions. |
| **Parallel · Morning account** | [Overnight activity](../hub/README.md#overnight-activity) groups retained records. [Sample quality](../hub/README.md#sample-quality) counts checks per device. The [worked night](../tests/fixtures/overnight/README.md) exercises independent coverage and episode helpers. | Review [open policy decisions](coverage.md#when-to-report-elapsed-time) before retaining coverage. Keep trip candidates experimental. |
| **M0B · Portal capacity** | Start with the [M0B scope and timing pitfall](deployment-proposal.md#capacity-experiment). Inspect [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) and the [timing notes](../android/README.md#camera-free-cpu-measurements). Prototype three independently timestamped public inputs. Test missed slots, duplicate frames and one stalled peer. Report usable results within 2 s per source separately from deliveries. | Compare Portal and a reused computer with the same inputs, clocks, archive writes, phone viewer and internet blocked. Check clock continuity, gaps and resource costs. The later [combined trial](deployment-proposal.md#combined-trial) needs separate consent for live inputs. |
| **M0A · Updates** | Build the [camera-free pair](../android/m0test/README.md) in one job and review [installation criteria](guardianclock-updates.md#acceptance-and-rollout-order). Debug signers can differ across builds. | Approve setup on one device at a time. Observe an actual prompt, cancel, retry, confirm the installed version and retained setting. Test a separate updater with another harmless package. |
| **Dashboard · [#1](https://github.com/qayshp/AmbientGuardian/issues/1) and [#2](https://github.com/qayshp/AmbientGuardian/issues/2)** | [Rehearse with public inputs](two-room-pilot.md#rehearse-without-cameras). Trace [polling](../hub/dashboard.py), [room evidence](../hub/rooms.py), [event generation](../hub/events.py), [SQLite](../hub/history.py) or the [browser](../hub/web/app.js) as needed. | A full session from a second caregiver device, an independently labelled walk and [motion and lighting cues](two-room-pilot.md#checking-the-activity-timeline) remain to be verified. |

## Rules that protect the pilot

Read [privacy and shutdown](privacy.md) and [operator boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries) before using hardware. Use public fixtures by default. Keep Day Clock and its data. Never reuse household history in a demo. **Excluding a device or disabling stills deletes its retained images.** Older builds can also erase images on startup with mismatched settings. [Archive safety](../hub/README.md#archive-safety)

**December 25, 2026 · [#18](https://github.com/qayshp/AmbientGuardian/issues/18).** Disposable startup tests reproduced silent image loss at `989d786`. [Archive safety](https://github.com/qayshp/AmbientGuardian/pull/21) and [independent sources](https://github.com/qayshp/AmbientGuardian/pull/22) merged in order through `488b7dc`. Run `python -m unittest discover -s tests -p test_archive_startup.py -v` to check ambiguous configuration, withdrawal and retirement. Repeat with `test_offline_dashboard.py` and `test_source_retry.py`. A host launcher must supply a stable roster and resolve credentials independently. Rehearse an unavailable source and verify retained IDs and still bytes before [moving history](deployment-proposal.md#moving-history-without-losing-events).

**December 25, 2026 · [#10](https://github.com/qayshp/AmbientGuardian/issues/10).** The [pure helper](../hub/night.py) at `8414ff0` is separate from the [paired report](../protocol/README.md#dashboard-history). With both changes on the base above, 94 host tests passed on Windows, including `test_night.py` and `test_overnight_api.py`. Synthetic browser checks covered 126 records, empty history, filtering, mobile widths, a skipped boundary, eight- and ten-hour windows and locking. Repeat on a disposable dashboard. Verify a real deployment separately. Stored records cannot support episode durations or coverage estimates.

## Reproduce without hardware

Run the [host baseline](../CONTRIBUTING.md#host-baseline) or [Android wrapper tasks](../CONTRIBUTING.md#android-without-a-device). No private launcher, account, provider-specific memory or household artifact is needed. [What previous trials ruled out](roadmap.md#what-the-hardware-trials-establish) will help interpret the results.

## Where to record changes

Follow the [documentation map](../CONTRIBUTING.md#maintain-the-record). Keep this page short and update the checkpoint when the starting point changes. The original PR #3 [roadmap](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md) and [deployment draft](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-deployment.md) are historical. Use the [consolidated decisions](deployment-proposal.md#design-decisions) for current design work.
