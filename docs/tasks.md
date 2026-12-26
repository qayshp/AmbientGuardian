# Assignable work

[Roadmap](roadmap.md) · [Product requirements](AmbientGuardian-Product-Handoff.md) · [Current evidence](handoff.md) · [Open issues](https://github.com/qayshp/AmbientGuardian/issues)

**First priority is [#4](https://github.com/qayshp/AmbientGuardian/issues/4).** [DEV-1](https://github.com/qayshp/AmbientGuardian/issues/6) and [SPIKE-1](https://github.com/qayshp/AmbientGuardian/issues/11) can proceed independently. Review [#30](https://github.com/qayshp/AmbientGuardian/pull/30) before taking [SPIKE-2](https://github.com/qayshp/AmbientGuardian/issues/12). Check the [roadmap](roadmap.md#current-priorities) and the linked issue for ownership, completion and new evidence before starting.

| Workstream | Where to start | Remaining boundary |
| --- | --- | --- |
| Clock recovery | Add the denied and unarmed tests. Research supported ways to show the clock separately from camera state. | Review both investigations before behavior changes. Physical acceptance remains with #4. |
| Orientation | [DEV-2](https://github.com/qayshp/AmbientGuardian/issues/7) delivered [schedule logic and tests](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/DayPeriodScheduleTest.java). Compare two layouts with long labels and stable placement. | Preserve ICU as the fallback. Check glare and night comfort with the user before selecting a layout. |
| Morning report | DEV-3–5 and SPIKE-3 are complete within their scopes. See the [worked night](../tests/fixtures/overnight/README.md), [coverage](coverage.md), [legacy display](../hub/night.py) and [#31](https://github.com/qayshp/AmbientGuardian/pull/31). | Check missing, overlapping and contradictory evidence. Agree on retention before saving coverage. |
| Desktop recovery | [DEV-6](https://github.com/qayshp/AmbientGuardian/issues/18) is complete. For [DEV-7](https://github.com/qayshp/AmbientGuardian/issues/19), start from [the supervisor](dashboard-supervision.md) and review [#29](https://github.com/qayshp/AmbientGuardian/pull/29). | No real startup registration, reboot, launcher replacement or use of the active archive in a coding assignment. |
| Hub updates · AR-05 | [DEV-8 · #33](https://github.com/qayshp/AmbientGuardian/issues/33) tests [rollout decisions](deployment-proposal.md#updates-after-a-merge) using synthetic release, health and policy inputs. | Pure decision and tests only. No workflow, real signature, installer, service, host or access changes. |
| Hub comparison | [SPIKE-4](https://github.com/qayshp/AmbientGuardian/issues/20) starts with a deterministic, three-source [workload](deployment-proposal.md#capacity-experiment). | A fixture is only the first part. Comparable host trials require separate approval. |

The briefs below preserve the original acceptance criteria, including completed tasks. The linked issues carry the full briefs for DEV-6, DEV-7 and SPIKE-4.

## How to assign one task

Give a contributor or coding model one ID, its linked sources and the checks below. Development tasks have fixed examples and narrow file boundaries. A smaller model can implement one without deciding product policy. Spikes need judgment and end in a short evidence note with alternatives, limits and one recommended next test. A negative finding is useful. Do not turn investigation into production changes.

> Work only on the assigned ID against current main. Read AGENTS.md and the linked brief. Use public or synthetic inputs and disposable paths. No device operations, pilot files, external delivery, permission changes or deployments. If the expected behavior conflicts with source or requires a new policy, report it rather than widening scope. Return changed paths, revision, tests and outcomes, remaining uncertainty and the next check. Include any relevant documentation in the same change.

**Checks from the repository root.** Use [contributor setup](../CONTRIBUTING.md). Clock tasks run `./android/gradlew -p android :clock:testDebugUnitTest` (Windows `.\android\gradlew.bat` with the same arguments). Host tasks run `python -m unittest discover -s tests -v`. Confirm new tests actually ran. Spikes cite inspected revisions, reproducible evidence and what remains untested. Use the [journal](experiments.md) for measured results and the issue for discussion.

## Development

### DEV-1 · Test clock recovery when capture is disallowed

[Issue #6](https://github.com/qayshp/AmbientGuardian/issues/6) · GC-01, GC-06 · [#4](https://github.com/qayshp/AmbientGuardian/issues/4)

Extend [RecoveryTest.java](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/RecoveryTest.java) only. Read [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java). Six existing API 28 tests already cover basic retry limits, exit, notification Stop, changed installation, missing CAMERA and one-shot resume.

**Acceptance.** Grant CAMERA throughout. On API 28 test clock recovery with camera recovery off despite a leftover marker, then both enabled without a marker in a separate case. In a method-local @Config(sdk = 33) test deny POST_NOTIFICATIONS and restore it before the second resume. Assert the clock pane is visible, no camera service start or permission prompt occurs on resume, and a second resume stays safe. Confirm a denied permission consumes the attempted marker. Run the clock checks.

**Limits.** Tests only. Report unexpected behavior to #4. No lifecycle fixes, changed permissions on a device or inferred device success.

### DEV-2 · Evaluate custom day periods without changing the clock UI

[Issue #7](https://github.com/qayshp/AmbientGuardian/issues/7) · GC-02–GC-04

Add a pure Java evaluator and unit tests beside [ClockFace](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockFace.java) and [ClockFaceTest](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/ClockFaceTest.java). See the [schedule fixture](AmbientGuardian-Product-Handoff.md#what-to-retain-and-what-to-improve).

**Acceptance.** For this prototype use local minute 0–1439 and half-open ranges. Validate a complete nonoverlapping base day. Allow midnight wrap and nonoverlapping overrides winning over base labels. Return the caller’s localized fallback for absent or invalid configuration. Cover gaps, overlaps, blank labels, zero-length ranges, all 1,440 minutes, 22:00–06:00, 15:29/15:30/16:00 (Afternoon/Tea time/Afternoon) and repeated or skipped local hours. Run the clock checks.

**Limits.** No screen, persistence, brightness, camera or report-window changes. The example terms and precedence are test choices. Preserve ICU as the fallback.

### DEV-3 · Encode the synthetic worked night and expected results

[Issue #8](https://github.com/qayshp/AmbientGuardian/issues/8) · AC-01–AC-05, AC-07, RP-01–RP-04

Translate [the worked night](AmbientGuardian-Product-Handoff.md#4-a-worked-night) into a synthetic JSON fixture under tests/fixtures with provenance and a small Python consistency test. Keep input observations, explicit coverage intervals and expected answers separate.

**Acceptance.** Use stable synthetic IDs, rooms, capabilities and offset-bearing instants on a non-transition night. Check references, [22:00, 07:00) bounds and the next-window event. Verify 510/540 hallway minutes, two supported outings 114 minutes apart, nine- and eight-minute hall spans, six minutes of occupancy and a separate unpaired sighting. Remove the 01:20 hall return in a variant. Leave the six-minute occupancy reading and drop the paired hall duration. Run the host checks.

**Limits.** No real records, images, report builder, inference policy or schema change. Validate the example arithmetic independently. Expected interpretations are test targets, never inputs to inference.

### DEV-4 · Measure explicit coverage intervals per source and capability

[Issue #9](https://github.com/qayshp/AmbientGuardian/issues/9) · AC-01, AC-07, OF-01

Add a pure Python helper in a new hub module and focused tests. Input is an explicit window, requested (source, capability) pairs and a mapping from each pair to usable spans. Use small inline synthetic cases. This can start before DEV-3. See [coverage examples](AmbientGuardian-Product-Handoff.md#4-a-worked-night).

**Acceptance.** Require timezone-aware instants, normalize to UTC, reject reversed ranges, clip to the half-open window, union overlaps and duplicates, and return covered elapsed time and gaps per key. An absent key means unknown coverage. An explicit empty list means zero covered time and a full-window gap. Test 510/540 hall minutes despite full kitchen coverage, adjacent ranges, a true gap, and eight- and ten-hour elapsed nights. Run the host checks.

**Limits.** Do not derive validity from frame cadence, fill missing spans from another capability, choose comparison thresholds, or touch storage. A gap means no supplied usable span. Its cause is unknown unless supplied.

### DEV-5 · Show what legacy sightings can support without estimating trips

Implemented in [night.py](../hub/night.py) with [synthetic tests](../tests/test_night.py). The limits below scope that pure helper. The separate [API and dashboard integration](../tests/test_overnight_api.py) now uses it for an on-demand summary.

[Issue #10](https://github.com/qayshp/AmbientGuardian/issues/10) · AC-05, AC-07, RP-01 · [#1](https://github.com/qayshp/AmbientGuardian/issues/1) and [#2](https://github.com/qayshp/AmbientGuardian/issues/2)

Build a pure Python presentation helper in a new hub module with synthetic tests. Accept already selected ungrouped [event rows](../protocol/README.md#dashboard-history), source labels, rooms and aliases. Follow [Timeline._add and page](../hub/events.py) and [deviceLabel and roomLabel](../hub/web/app.js). See [room tests](../tests/test_rooms.py) and [group tests](../tests/test_sighting_groups.py).

**Acceptance.** Return one entry per event ordered by (at, id) ascending. Preserve recorded time, event ID and original room ID. Resolve aliases for display only. Use current labels, falling back to the saved device label when a source is gone. Test room rename, merge, device move, repeated onsets, a scene change and empty input. Always show “Coverage unknown” for this legacy input. Preserve each record even for more than one page of input. Run the host checks.

**Limits.** No database or network access, aggregation, UI wiring, image bytes, new endpoint, inferred duration, outing count or quiet-night claim. Do not repurpose grouped timeline rows.

## Research spikes

### SPIKE-1 · Find a supported route back to a visible clock

[Issue #11](https://github.com/qayshp/AmbientGuardian/issues/11) · GC-06 · [#4](https://github.com/qayshp/AmbientGuardian/issues/4)

Review [the trial](experiments.md#december-18-2026--portal-recovery-trial), [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java), [manifest](../android/clock/src/main/AndroidManifest.xml) and [startup history](orientation-clock-setup.md). Compare ordinary launch, supported launcher integration and an optional Home role using primary documentation.

**Acceptance.** Return a device-by-interruption table for crash, reboot, wake and displacement with cited restrictions, required privileges, operator actions, rollback and unknowns. Recommend one reversible test or manual fallback. Specify how to observe two unaided minute changes after the launcher settles.

**Limits.** Desk research only. Mark unsupported or untested routes. No launcher changes, special access, extra retries, camera work or promises of automatic recovery.

### SPIKE-2 · Trace loss of the live-camera marker separately from display recovery

[Issue #12](https://github.com/qayshp/AmbientGuardian/issues/12) · GC-06, PV-02 · [#4](https://github.com/qayshp/AmbientGuardian/issues/4)

Trace [CaptureService](../android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java), [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) and [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java) against the [two physical outcomes](experiments.md#december-18-2026--portal-recovery-trial). Coordinate with DEV-1 without editing its tests.

**Acceptance.** Produce a transition table for arm, publication failure, Home, both Stops, exit, error, destruction, process loss, reboot, permission loss, update, one-shot consumption and retry exhaustion. Separate observed transitions from possible ones. Give a minimal simulation or tracing plan that could distinguish shutdown clearing from other causes and propose the regression for a later fix.

**Limits.** No production edits or live traces. Never convert an opt-in alone into authorization. Preserve default-off, previously live, current permission, explicit Stop and upgrade checks. A teardown path alone does not prove causation.

### SPIKE-3 · Determine when a source contributes usable coverage

[Issue #13](https://github.com/qayshp/AmbientGuardian/issues/13) · AC-07, AR-01, OF-01 · [#2](https://github.com/qayshp/AmbientGuardian/issues/2)

Trace [rounds and missed deadlines](../hub/rooms.py), [timeline filtering](../hub/events.py), [history](../hub/history.py) and the proposed [data contract](AmbientGuardian-Product-Handoff.md#proposed-minimum-data-contract). Compare a sampled detector with an event-only sensor.

**Acceptance.** Return a proposed capture point and minimal record with source, capability, placement, generation, time basis, observed and received times, usability and loss reasons. Walk synthetic cases for fresh negative, unusable image with valid scene change, missed round, Stop, hub outage, clock skew, late duplicate and restart. Identify where availability is unknowable and how DEV-4 could receive explicit spans.

**Limits.** No schema, adapter or retention changes. List policy decisions still needed before persistence. Neither a heartbeat nor the absence of an onset establishes room occupancy.
