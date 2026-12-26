# Start here to continue AmbientGuardian

**December 26, 2026 · Windows pilot verified at [6005b28](https://github.com/qayshp/AmbientGuardian/commit/6005b28) · M0C first**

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

Check [issues](https://github.com/qayshp/AmbientGuardian/issues), [PRs](https://github.com/qayshp/AmbientGuardian/pulls), [builds](https://github.com/qayshp/AmbientGuardian/actions) and [releases](https://github.com/qayshp/AmbientGuardian/releases) against the SHA being tested. Recheck before assuming a task is available. See the [pilot and source status](roadmap.md#pilot-and-source-status) and [current assignments](tasks.md) for work under review. DEV-2 delivered the custom day-period evaluator. The editor and display integration remain open.

## Current implementation and chosen direction

**December 25, 2026 · Morning reports and source recovery.** [#23](https://github.com/qayshp/AmbientGuardian/pull/23) and [#24](https://github.com/qayshp/AmbientGuardian/pull/24) added event review, grouping and per-device counters. [#25](https://github.com/qayshp/AmbientGuardian/pull/25) and [#26](https://github.com/qayshp/AmbientGuardian/pull/26) added [saved morning reports](../hub/README.md#automatic-morning-reports) and [session gaps](coverage.md#source-interruptions). [#28](https://github.com/qayshp/AmbientGuardian/pull/28) added an optional [passage review](coverage.md#passage-pairs) and inline reading of saved text. See the [actual deployment, camera interruption and delivery limits](experiments.md#december-25-2026--passage-review-and-portal-interruption). Compare local capture with host counters before diagnosing a camera failure. A clock can remain visible while capture is down, and a running camera can still miss the host deadline.

| Layer | Evidence and limits |
| --- | --- |
| **Source and CI** | [Windows and Linux checks](https://github.com/qayshp/AmbientGuardian/actions/runs/52001882513) passed on `6005b28`, the [deployed hub and viewer](experiments.md#december-26-2026--estimated-routine). The pilot still uses its original private supervisor. [#27](https://github.com/qayshp/AmbientGuardian/pull/27) is in source. The [18-branch check](experiments.md#december-26-2026--coverage-and-reminder-checks) used a disposable combined tree. Check [current PRs](tasks.md) and their latest heads before relying on results. [Earlier clean export](experiments.md#december-13-2026--portable-baseline) · [Installer lab](experiments.md#installer-lab-and-handoff-verification) |
| **Recovery failed on Portal** | [December 18 trial](experiments.md#december-18-2026--portal-recovery-trial) with the `d60963b` prototype on `a0602ec`. Three blocked launches after each interruption despite passing simulated checks. Manual opening restored opted-in capture after a crash. Reboot lost the marker and required Start. Shutdown cause untraced. No corresponding Fire result. |
| **Published** | The sole [November 30 lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) at `f1b6c27` contains standalone debug Node and Lab APKs. Its original “private” wording and deferred camera checks are historical. The repository is public. Current CI produces temporary debug artifacts including Clock and a separate M0 pair. No production Home release or updater channel exists. |
| **Physical evidence** | On December 1, [GuardianClock](experiments.md#guardianclock-on-the-physical-portal-go) was tested from the `2df0b2c` source. [`03a6c57`](https://github.com/qayshp/AmbientGuardian/commit/03a6c57) records 30 minutes of clock and frame continuity. The [December 9 report](experiments.md#december-9-2026--three-device-room-activity-deployment) records updated scene-capable clocks on both Fires and Portal. The replacement APK digest is unresolved. Do not infer currently installed versions, grants, connectivity or camera state from these records. |
| **Computer pilot** | [GuardianHub](../hub/README.md#local-room-dashboard) polls paired clocks, runs NanoDet and serves a loopback browser. The [private viewer](experiments.md#december-26-2026--private-windows-viewer) runs separately on Windows and accepts reads from approved Tailscale devices. The last unambiguous sighting is session state. Configured timelines and opted-in stills persist up to 15 days, subject to storage. [Room IDs and aliases](../protocol/README.md#dashboard-history) survive renaming and merging. The event archive lacks continuous coverage, usable negatives and reliable ends. New automatic snapshots can include [camera check gaps, possible bathroom trips and alternative-route exclusions](coverage.md#overnight-camera-checks). Earlier check buffers are lost on restart. The [iPhone reminder](../hub/README.md#iphone-morning-reminder) only links to an available report. The recipient confirmed [both test and scheduled delivery](experiments.md#december-26-2026--narrative-briefing). The [mobile briefing](../hub/README.md#automatic-morning-reports) reads earlier reports without rewriting them. Check the next unattended phone briefing for coverage warnings, the separate morning update and the [estimated routine](experiments.md#december-26-2026--estimated-routine) as the seven-night comparison advances one day. Confirmed trips, elapsed time away and event alerts remain unavailable. Verify the running process and archive separately before maintenance. |
| **Android experiments** | [Live timing](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) measured 23/30 and 22/30 usable results on the Fires and 30/30 on the Portal. Portal also returned 30/30 per Fire with its own camera off and a computer relay. [Direct Wi-Fi](benchmarks.md#sustained-fixture-results) used public fixtures. Three simultaneous sources, a viewer and storage on Portal remain unproven. |

## Pick up the next task

**December 25, 2026 · [#19](https://github.com/qayshp/AmbientGuardian/issues/19).** The [foreground supervisor](dashboard-supervision.md) now has a camera-free rehearsal and durable Stop. The live Windows pilot retains its own launcher. Continue with per-user startup examples and separately approved host acceptance.

**Caregiver review.** Start with [routine tests](../tests/test_routine.py), [week tests](../tests/test_week.py), [narrative tests](../tests/test_story.py), [route decisions](../tests/test_route_review.py) and the [synthetic comparison](experiments.md#december-26-2026--narrative-briefing). Compare results across thresholds, overlapping activity, missing sightings and light spill. Lead with times and observed rooms. Keep interpretations and unknowns visible beside totals. A saved report predating a change retains its original wording. The separate [worked night](../tests/fixtures/overnight/README.md) and [candidate tests](../tests/test_episodes.py) explore stronger evidence that the pilot archive lacks.

**Operations.** The current pilot runs an existing private Windows launcher. Check source counter changes over multiple rounds, verify that an authenticated text download matches the managed host copy and confirm rotation after an unattended night. The latest observed state is a dated checkpoint. Recheck the live host and [open deployment work](https://github.com/qayshp/AmbientGuardian/issues/19) separately.

**Updates after merge.** Review [the decision prototype #60](https://github.com/qayshp/AmbientGuardian/pull/60) for [DEV-8 #33](https://github.com/qayshp/AmbientGuardian/issues/33). The [release tasks](tasks.md#from-merge-to-a-running-hub) cover packaging, verification, rollback and the operator view. Check branch rules, current CI, published assets and installed versions separately. The [Windows host](experiments.md#december-26-2026--archive-comparison-and-update-readiness) already owns collection, history and process recovery. A merge currently leaves the running software unchanged.

**Before taking a brief.** Check the [active assignment index](tasks.md#current-work) first. Check [launch options #63](https://github.com/qayshp/AmbientGuardian/pull/63) and review [#59](https://github.com/qayshp/AmbientGuardian/pull/59) for the new disarmed-camera tests and [#30](https://github.com/qayshp/AmbientGuardian/pull/30) for marker tracing. DEV-2 below is the completed schedule baseline. [Layout previews](https://github.com/qayshp/AmbientGuardian/issues/40) and [independent route scoring](https://github.com/qayshp/AmbientGuardian/issues/42) have review branches. See the [latest compatibility and measurement checks](experiments.md#december-26-2026--coverage-and-reminder-checks).

Use [Contributing](../CONTRIBUTING.md) for setup and checks. Choose one row. The [roadmap](roadmap.md) gives the agreed sequence. The [deployment plan](deployment-proposal.md#implementation-and-acceptance) defines the gates.

| Work | First step without hardware | What still requires an operator |
| --- | --- | --- |
| **First · [M0C · #4](https://github.com/qayshp/AmbientGuardian/issues/4)** | Pick [DEV-1, SPIKE-1 or SPIKE-2](tasks.md). Test denied capture, compare supported foreground routes or trace the marker. Keep the last two investigations separate. | [Recovery gate](deployment-proposal.md#clock-recovery) after review. Camera-off first, two unaided minute changes after launcher settles. Separately authorize capture, reboot and fallback checks. |
| **Parallel · Clock usefulness** | [DEV-2](tasks.md#development) tests a household schedule alongside ICU. | Review two layouts from the normal chair or bed, including night conditions. |
| **Parallel · Morning account** | [Overnight activity](../hub/README.md#overnight-activity) groups retained records. [Sample quality](../hub/README.md#sample-quality) counts checks per device. The [worked night](../tests/fixtures/overnight/README.md) exercises independent coverage and episode helpers. | Review [open policy decisions](coverage.md#when-to-report-elapsed-time) before retaining coverage. Check [the private review](https://github.com/qayshp/AmbientGuardian/pull/32) with [invented routes](https://github.com/qayshp/AmbientGuardian/pull/68) before using estimates. |
| **M0B · Portal capacity** | Start with the [M0B scope and timing pitfall](deployment-proposal.md#capacity-experiment). Inspect [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) and the [timing notes](../android/README.md#camera-free-cpu-measurements). Compare with the [three-source reference schedule](https://github.com/qayshp/AmbientGuardian/pull/70). Test missed slots, duplicate frames and one stalled peer. Report usable results within 2 s per source separately from deliveries. | Compare Portal and a reused computer with the same inputs, clocks, archive writes, phone viewer and internet blocked. Check clock continuity, gaps and resource costs. The later [combined trial](deployment-proposal.md#combined-trial) needs separate consent for live inputs. |
| **M0A · Updates** | Build the [camera-free pair](../android/m0test/README.md) in one job and review [installation criteria](guardianclock-updates.md#acceptance-and-rollout-order). Debug signers can differ across builds. | Approve setup on one device at a time. Observe an actual prompt, cancel, retry, confirm the installed version and retained setting. Test a separate updater with another harmless package. |
| **Dashboard · [#1](https://github.com/qayshp/AmbientGuardian/issues/1) and [#2](https://github.com/qayshp/AmbientGuardian/issues/2)** | [Rehearse with public inputs](two-room-pilot.md#rehearse-without-cameras). Trace [polling](../hub/dashboard.py), [room evidence](../hub/rooms.py), [event generation](../hub/events.py), [SQLite](../hub/history.py) or the [browser](../hub/web/app.js) as needed. | Check [private access](../hub/README.md#read-only-tailscale-viewer) on a physical phone and after network changes. An independently labelled walk and [motion and lighting cues](two-room-pilot.md#checking-the-activity-timeline) remain to be verified. |

**Before a trial.** Use the [operator record](operator-trials.md) to distinguish fixture checks from authorized host and device trials. Check [the active review work](tasks.md#current-work) before starting a duplicate implementation.

## Rules that protect the pilot

Read [privacy and shutdown](privacy.md) and [operator boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries) before using hardware. Use public fixtures by default. Keep Day Clock and its data. Never reuse household history in a demo. **Excluding a device or disabling stills deletes its retained images.** Older builds can also erase images on startup with mismatched settings. [Archive safety](../hub/README.md#archive-safety)

**December 25, 2026 · [#18](https://github.com/qayshp/AmbientGuardian/issues/18).** Disposable startup tests reproduced silent image loss at `989d786`. [Archive safety](https://github.com/qayshp/AmbientGuardian/pull/21) and [independent sources](https://github.com/qayshp/AmbientGuardian/pull/22) merged in order through `488b7dc`. Run `python -m unittest discover -s tests -p test_archive_startup.py -v` to check ambiguous configuration, withdrawal and retirement. Repeat with `test_offline_dashboard.py` and `test_source_retry.py`. A host launcher must supply a stable roster and resolve credentials independently. Rehearse an unavailable source and verify retained IDs and still bytes before [moving history](deployment-proposal.md#moving-history-without-losing-events).

**December 25, 2026 · [#10](https://github.com/qayshp/AmbientGuardian/issues/10).** The [pure helper](../hub/night.py) at `8414ff0` is separate from the [paired report](../protocol/README.md#dashboard-history). With both changes on the base above, 94 host tests passed on Windows, including `test_night.py` and `test_overnight_api.py`. Synthetic browser checks covered 126 records, empty history, filtering, mobile widths, a skipped boundary, eight- and ten-hour windows and locking. Repeat on a disposable dashboard. Verify a real deployment separately. Stored records cannot support episode durations or coverage estimates.

## Reproduce without hardware

Run the [host baseline](../CONTRIBUTING.md#host-baseline) or [Android wrapper tasks](../CONTRIBUTING.md#android-without-a-device). No private launcher, account, provider-specific memory or household artifact is needed. [What previous trials ruled out](roadmap.md#what-the-hardware-trials-establish) will help interpret the results.

## Where to record changes

Follow the [documentation map](../CONTRIBUTING.md#maintain-the-record). Keep this page short and update the checkpoint when the starting point changes. The original PR #3 [roadmap](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md) and [deployment draft](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-deployment.md) are historical. Use the [consolidated decisions](deployment-proposal.md#design-decisions) for current design work.
