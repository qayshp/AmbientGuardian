# Start here to continue AmbientGuardian

**December 31, 2026** · [Windows collector](#current-implementation-and-chosen-direction) at [7bbea6a](https://github.com/qayshp/AmbientGuardian/commit/7bbea6a4762969c1f59bce51ca10031512e841e0) · [Private viewer camera updates](experiments.md#december-31-2026--camera-updates) at [9249a82](https://github.com/qayshp/AmbientGuardian/pull/150) · [Clock recovery #4](https://github.com/qayshp/AmbientGuardian/issues/4) first

GuardianClock is an orientation clock with optional local monitoring. The computer runs detection, records observations and serves a caregiver briefing. A detection is evidence at a point in time. Gaps, framing, duplicate detections and lighting can change a conclusion. See [architecture](architecture.md) for the implementation and the [product brief](AmbientGuardian-Product-Handoff.md) for the goals.

1. [Check the checkout](#establish-the-current-state) and the [live issue list](https://github.com/qayshp/AmbientGuardian/issues). A dated checkpoint can go stale.
2. [Pick one task](#pick-up-the-next-task), then follow its [rehearsal](../experiments/README.md) and [setup](../CONTRIBUTING.md#host-baseline). A clean development machine needs no pilot files.
3. Before touching private data or hardware, read [the boundaries](#rules-that-protect-the-pilot). Leave [evidence and a next step](#where-to-record-changes).

For an independent morning briefing change, [start with one reproducible case](briefing-work.md#choose-one-issue). The guide separates parallel work from operator-only review and links each issue to its tests.

## Establish the current state

Start from `main`. Without a checkout use `git clone https://github.com/qayshp/AmbientGuardian.git` and enter `AmbientGuardian`. In an existing checkout check `git status --short --branch`, `git worktree list` and `git log -1 --format="%h %cs %s"`. Verify the owner and repository in the remote URL privately. Substitute the intended upstream name in a fork.

```sh
git ls-remote --symref origin HEAD
git fetch --no-prune --tags origin "+refs/heads/*:refs/remotes/origin/*"
git branch -avv
git log --oneline --left-right HEAD...origin/main
git branch -a --no-merged origin/main
```

Compare remote heads with `git ls-remote --heads origin` before classifying stale tracking refs. A fetch leaves local branches and uncommitted files in place. Offline, record the last local revision and leave remote status unknown. Check [open PRs](https://github.com/qayshp/AmbientGuardian/pulls), [builds](https://github.com/qayshp/AmbientGuardian/actions) and [releases](https://github.com/qayshp/AmbientGuardian/releases) against the selected commit.

## Current implementation and chosen direction

| Component | What was verified on December 29 unless otherwise dated |
| --- | --- |
| Android | Two Fire tablets and one Portal Go delivered fresh camera frames after the hub switch. A good frame does not establish clock visibility or framing. The [December 9 installation](experiments.md#december-9-2026--three-device-room-activity-deployment) and [December 18 Portal trial](experiments.md#december-18-2026--portal-recovery-trial) do not pin today's installed APKs. Ask the authorized operator to compare each installed package, version, signer and APK digest with the installation record before a trial. Preserve Day Clock. |
| Windows collector | The [hub and viewer service](experiments.md#december-29-2026--caregiver-trip-history) run `7bbea6a`. The hub schedules each source every two seconds, runs NanoDet locally and serves the loopback dashboard. The pilot uses [one year of detail](../hub/README.md#one-year-event-history), at most 15 days of opted-in photos and separate [compact numbers](../hub/README.md#nightly-numbers-and-fixed-reference). A new archive defaults to 15 days. The single writer must support the enabled retention policies. |
| Private viewer · December 31 | The viewer serves `index.html`, `app.js` and `style.css` from `9249a82`, including [timeline review](experiments.md#december-31-2026--timeline-review) and [live camera updates](experiments.md#december-31-2026--camera-updates). The loopback dashboard still has its previous UI. Verify both inventories before rollout or rollback. [#149](https://github.com/qayshp/AmbientGuardian/issues/149) tracks optional camera notifications. No delivery is enabled for that proposal. |
| Morning reports | The [writer](../hub/README.md#automatic-morning-reports) targets 07:01 host time for the night ending at 07:00. The morning update through 08:45 is computed on demand. [#74](https://github.com/qayshp/AmbientGuardian/issues/74) exposes gaps. Restart loses the earlier check buffer. The [#75 cache](../experiments/coverage-restart.md) is a simulation and cannot prove absence. |
| Viewer and reminder | A separate [private HTTPS viewer](../hub/README.md#private-tailscale-viewer) allows approved reads and scoped caregiver edits. Local device settings stay on the hub. The [generic reminder](../hub/README.md#iphone-morning-reminder) checks for today's report every 30 seconds from 09:00 to before 09:30 Pacific, with at most one send attempt. The December 29 result was provider acceptance. [Earlier phone delivery](experiments.md#december-26-2026--narrative-briefing) cannot confirm today's display. |
| Startup and updates | Both [private Windows supervisors](experiments.md#december-29-2026--project-continuity) had enabled boot and one-minute repeat triggers. A past one-off maintenance task has no next run. A merge builds candidates. An operator still approves, stages and verifies installation. The [portable supervisor](dashboard-supervision.md#per-user-startup-examples), [pull client](hub-candidates.md) and [recovery lab](../experiments/update-recovery.md) remain separate from this startup path. |
| Source and builds | [Windows, Linux and packaging](https://github.com/qayshp/AmbientGuardian/actions/runs/52948281600) passed on `9249a82`. [Android CI](https://github.com/qayshp/AmbientGuardian/actions/runs/52636245265) passed on `ddb16b2` in #134. The [Stop and recovery probes](experiments.md#december-29-2026--interrupted-camera-recovery) are software evidence. [Cold Gradle downloads](../CONTRIBUTING.md#android-without-a-device) have failed. |
| Published | The only [lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab), November 30 at `f1b6c27`, contains debug Node and Lab APKs. Its early private-repository wording is historical. This repository is public. Temporary CI packages include Clock. No signed Home channel exists. |

**Verify before maintenance.** Have the operator check the local task triggers, last results, active process paths, installed manifests and private operation receipts for both components. Compare with the [package inventory](hub-candidates.md#avoid-an-unnecessary-restart). Check fresh sequence advances for each source, the clock display separately, the last completed report and reminder status. A running task alone cannot establish collection or delivery. The current Windows pilot does not need a laptop. The Portal and a reused computer remain candidates for the [future household hub](deployment-proposal.md#capacity-experiment).

## Pick up the next task

Use the [roadmap](roadmap.md) for order and [assignments](tasks.md#current-work) for scope. Check ownership on GitHub. Keep the [operator record](operator-trials.md) separate from software tests.

| Work | First step without hardware | What still requires an operator |
| --- | --- | --- |
| **First · [M0C · #4](https://github.com/qayshp/AmbientGuardian/issues/4)** | Read the [local Stop result](experiments.md#december-29-2026--local-camera-stop) and [six phases of the disposable process check](camera-recovery.md#stop-across-processes). Distinguish an undelivered notification, a partial write and a completed Stop. The clock button uses its own path. | Seek approval for [displacement](clock-return.md#smallest-reversible-trial) on an idle, disarmed clock. A valid marker can start capture even on manual open. Watch two unaided minute changes after the launcher settles. Authorize crash, reboot and capture checks separately. |
| **Parallel · Clock usefulness** | Open the [offline comparison](../experiments/clock-comparison.md) locally. The display uses ICU day periods. The custom evaluator still needs editor and display integration. | [#40](https://github.com/qayshp/AmbientGuardian/issues/40) needs feedback on both layouts at normal viewing distance in daylight and dim light. |
| **Parallel · Morning account** | [#74](https://github.com/qayshp/AmbientGuardian/issues/74) shipped in [#76](https://github.com/qayshp/AmbientGuardian/pull/76) and is in the pilot revision. Rehearse a [restart with disposable history](coverage.md#comparing-nights). The [#75 quality cache](../experiments/coverage-restart.md) remains a separate offline experiment. | Agree on withdrawal, publication and expiry before integrating a cache. Leave [retention](privacy.md#morning-snapshots) unchanged. Keep [sparse routes unresolved under #132](https://github.com/qayshp/AmbientGuardian/issues/132). |
| **M0B · Portal capacity** | Start with the [M0B scope and timing pitfall](deployment-proposal.md#capacity-experiment). Inspect [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) and the [timing notes](../android/README.md#camera-free-cpu-measurements). Compare with the [three-source reference schedule](https://github.com/qayshp/AmbientGuardian/pull/70). Test missed slots, duplicate frames and one stalled peer. Report usable results within 2 s per source separately from deliveries. | Compare Portal and a reused computer with the same inputs, clocks, archive writes, phone viewer and internet blocked. Check clock continuity, gaps and resource costs. The later [combined trial](deployment-proposal.md#combined-trial) needs separate consent for live inputs. |
| **M0A · Updates** | Build the [camera-free pair](../android/m0test/README.md) in one job and review [installation criteria](guardianclock-updates.md#acceptance-and-rollout-order). Debug signers can differ across builds. | Approve setup on one device at a time. Observe an actual prompt, cancel, retry, confirm the installed version and retained setting. Test a separate updater with another harmless package. |
| **Dashboard · [#1](https://github.com/qayshp/AmbientGuardian/issues/1) and [#2](https://github.com/qayshp/AmbientGuardian/issues/2)** | Run the [timeline rehearsal](../CONTRIBUTING.md#browser-checks) and [demo](two-room-pilot.md#rehearse-without-cameras). Trace [polling](../hub/dashboard.py), [room evidence](../hub/rooms.py), [event generation](../hub/events.py), [SQLite](../hub/history.py) or the [browser](../hub/web/app.js) as needed. | Check [private access](../hub/README.md#private-tailscale-viewer) on a physical phone and after network changes. An independently labelled walk and [motion and lighting cues](two-room-pilot.md#checking-the-activity-timeline) remain to be verified. |

**Why #4 remains first.** Three automatic launches were blocked after each interruption in the Portal trial. Manual opening restored opted-in capture after the crash. Reboot lost the marker and required Start. The cause is unresolved. Avoid treating a VPN reconnect or a responsive camera as proof of visible recovery. Check [trial limits](roadmap.md#what-the-hardware-trials-establish) and [local Stop semantics](camera-recovery.md#stop-from-the-clock).

### Morning review

**Nightly numbers [#85](https://github.com/qayshp/AmbientGuardian/issues/85).** Start with the [eligibility rules](coverage.md#fixed-reference) and [synthetic tests](../tests/test_nightly_numbers.py). The reference is accumulating. Check that the next unattended morning adds exactly one row, incomplete nights stay out of the reference and the first 14 eligible dates then remain fixed. A recent comparison needs four usable, nonoverlapping nights per metric. Preserve the annual archive, expiring photos and generic reminder. Test clear and restart on disposable history only.

**[Trip history #129](https://github.com/qayshp/AmbientGuardian/issues/129).** Both pilot components support [reviewing leads and saving direction results](../hub/README.md#bathroom-trip-history). A check alone is temporary. Use [synthetic tests](../tests/test_trip_history.py) for changes and clears. Next, when the caregiver chooses to save a real check, compare the same morning on a second approved device, then again after photo expiry. Verify the original, partial review count and saved side independently. Never enter sample judgments on the pilot. Older workers cannot retire [saved directions](privacy.md#on-demand-photo-review).

- [Detector review](../hub/README.md#passage-and-room-evidence) and [ordered photos](experiments.md#december-29-2026--direction-from-ordered-stills) support verification. Keep competing evidence, partial results and an unavailable second opinion visible. Repeat [the deadline check](experiments.md#december-29-2026--photo-review-deadline) on fixtures. Real phone direction timing and the first intentional edit remain open.
- Validate [movement, outings and trips](coverage.md#possible-outings-in-a-morning-briefing) independently. Use [passage examples](experiments.md#december-29-2026--passage-motion-comparison) and [direction cases](../experiments/direction_cases.py). Check the same pair in each view, original text and [review identity](privacy.md#outing-assessments). [Bedroom arrival](experiments.md#december-26-2026--bedroom-arrival), estimated settling and morning start differ. Confirm room roles privately after any move. Use [independent labels](../tests/fixtures/routes/README.md) before changing inference.

### Deployment and timing

- [#19](https://github.com/qayshp/AmbientGuardian/issues/19) still needs approved sign-in, crash, durable Stop and removal trials. A disposable Windows action ran directly and a macOS definition parsed. Neither proves startup. Keep [#39](https://github.com/qayshp/AmbientGuardian/issues/39) on a [disposable computer](operator-trials.md#managed-computer) until paired rollback preserves one writer, access policy, retention and the claimed reminder day. The [one-off rollout](experiments.md#december-27-2026--host-maintenance-rehearsal) is historical.
- For [#116](https://github.com/qayshp/AmbientGuardian/issues/116), compare [tablet encoding intervals](../experiments/source-schedule.md#tablet-encoding-intervals) with identical polling. Separate late frames from missed checks. Use the [timing breakdown](coverage.md#where-a-frame-spends-its-two-seconds) before proposing a device change. The [physical timings](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) used different topologies.

## Rules that protect the pilot

Read [privacy and shutdown](privacy.md) and [operator boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries) before using hardware. Use public fixtures by default. Keep Day Clock and its data. Never reuse household history in a demo. **Excluding a device or disabling stills deletes its retained images.** Older builds can also erase images on startup with mismatched settings. [Archive safety](../hub/README.md#archive-safety)

**December 25, 2026 · [#18](https://github.com/qayshp/AmbientGuardian/issues/18).** Disposable startup tests reproduced silent image loss at `989d786`. [Archive safety](https://github.com/qayshp/AmbientGuardian/pull/21) and [independent sources](https://github.com/qayshp/AmbientGuardian/pull/22) merged in order through `488b7dc`. Run `python -m unittest discover -s tests -p test_archive_startup.py -v` to check ambiguous configuration, withdrawal and retirement. Repeat with `test_offline_dashboard.py` and `test_source_retry.py`. A host launcher must supply a stable roster and resolve credentials independently. Rehearse an unavailable source and verify retained IDs and still bytes before [moving history](deployment-proposal.md#moving-history-without-losing-events).

## History-only integrations

On December 29, 2026, [three merge commits](https://github.com/qayshp/AmbientGuardian/pull/134) preserved branch ancestry. Each has exactly the [pre-integration snapshot](https://github.com/qayshp/AmbientGuardian/commit/9c4e71959debd580b582c43b767c2b5c32a8011d) as its file tree. Compare `git diff --exit-code 9c4e719 72ba351` from a full clone. A merged badge or an ancestor check can therefore be misleading. Start new work from current `main`.

| Earlier work | What remains |
| --- | --- |
| [#17 Home signing](https://github.com/qayshp/AmbientGuardian/pull/17) · `3845acc` | No signing tool adopted. [#131](https://github.com/qayshp/AmbientGuardian/issues/131) carries the three review threads on signer isolation, acceptable unsigned input and binding approval to the exact output. Keep release keys out of tests. |
| [#32 morning brief](https://github.com/qayshp/AmbientGuardian/pull/32) · `87f9c54` | The prototype accepted an alternative route despite missing scene evidence and only 3 usable checks of 180. [#132](https://github.com/qayshp/AmbientGuardian/issues/132) keeps the counterexample and acceptance criteria. Start with the [current regression](../tests/test_route_review.py). |
| Original handoff patch `edb67ad` · `72ba351` | [90a37e5](https://github.com/qayshp/AmbientGuardian/commit/90a37e515d26dea20b539befc83d44324b482165) already applied the same lines on another base. Keep subsequent edits. |

## Reproduce without hardware

Start with [host tests](../CONTRIBUTING.md#host-baseline), [Android tasks](../CONTRIBUTING.md#android-without-a-device) or [one public experiment](../experiments/README.md). The [journal](experiments.md) and [prior checkpoint](https://github.com/qayshp/AmbientGuardian/blob/ad83cdb144c203a3091b0d89139864b20bef1e99/docs/handoff.md) preserve previous evidence and superseded procedures.

## Where to record changes

Follow the [documentation map](../CONTRIBUTING.md#maintain-the-record). Keep this page short and update the checkpoint when the starting point changes. The original PR #3 [roadmap](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md) and [deployment draft](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-deployment.md) are historical. Use the [consolidated decisions](deployment-proposal.md#design-decisions) for current design work.
