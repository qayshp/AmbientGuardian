# Assignable work

[Roadmap](roadmap.md) · [Product requirements](AmbientGuardian-Product-Handoff.md) · [Current evidence](handoff.md) · [Open issues](https://github.com/qayshp/AmbientGuardian/issues)

**Start with [clock recovery #4](https://github.com/qayshp/AmbientGuardian/issues/4).** The other current priorities are readability and a morning report using synthetic evidence. The [roadmap](roadmap.md#deployment-sequence) also calls for development toward computer-managed updates. Use GitHub for ownership, PRs and completion. Check for work in progress before taking an issue. A later proposal is an investigation or a prototype, never permission to operate a device. The [combined check](experiments.md#december-26-2026--coverage-and-reminder-checks) records which changes were checked together.

## Current work

| Outcome | Next assignment or review | What still needs evidence |
| --- | --- | --- |
| Clock recovery · GC-01/06 | Review [permission tests #59](https://github.com/qayshp/AmbientGuardian/pull/59) for [DEV-1 #6](https://github.com/qayshp/AmbientGuardian/issues/6) and [marker tracing #30](https://github.com/qayshp/AmbientGuardian/pull/30) for [SPIKE-2 #12](https://github.com/qayshp/AmbientGuardian/issues/12). Review [supported launch paths #11](https://github.com/qayshp/AmbientGuardian/issues/11) ([PR #63](https://github.com/qayshp/AmbientGuardian/pull/63)). | Under [M0C #4](https://github.com/qayshp/AmbientGuardian/issues/4), distinguish automatic display, advancing time, consent and fresh frames. |
| Readability · GC-02–05 | Compare [two layouts #40](https://github.com/qayshp/AmbientGuardian/issues/40) ([PR #67](https://github.com/qayshp/AmbientGuardian/pull/67)). Connect [period editing #41](https://github.com/qayshp/AmbientGuardian/issues/41) to the completed [schedule helper #7](https://github.com/qayshp/AmbientGuardian/issues/7). | Verify comfort and distance before selecting a default. |
| Morning review · AC-01–07 | Review [missing evidence #31](https://github.com/qayshp/AmbientGuardian/pull/31) and [private summaries #32](https://github.com/qayshp/AmbientGuardian/pull/32). Review [passage estimates #42](https://github.com/qayshp/AmbientGuardian/issues/42) ([PR #68](https://github.com/qayshp/AmbientGuardian/pull/68)) and the study of [durable coverage #43](https://github.com/qayshp/AmbientGuardian/issues/43) ([PR #69](https://github.com/qayshp/AmbientGuardian/pull/69)). | Compare [the new automatic rule](coverage.md#overnight-camera-checks) with the independent labels, including weak contrast and interrupted scheduling. Separate observed pairs from possible visits. Require one usable measurement block wholly between sightings for a possible destination. Check for gaps hidden by aggregate counts. Resolve retention and comparability before storing more evidence. |
| Existing pilot | [Two-room pilot #1](https://github.com/qayshp/AmbientGuardian/issues/1), [activity evidence #2](https://github.com/qayshp/AmbientGuardian/issues/2) and [observer scoring #54](https://github.com/qayshp/AmbientGuardian/issues/54). Review [sign-in examples #29](https://github.com/qayshp/AmbientGuardian/pull/29) for [supervision #19](https://github.com/qayshp/AmbientGuardian/issues/19). | Desktop sign-in and unattended boot are distinct. Keep the current archive isolated. |
| Capacity · AR-01–03 | Review [the three-source workload #20](https://github.com/qayshp/AmbientGuardian/issues/20) ([PR #70](https://github.com/qayshp/AmbientGuardian/pull/70)) with deterministic fixtures, then compare real candidates. | Only a matched comparison can qualify a host. |

## From merge to a running hub

See [release responsibilities and gates](deployment-proposal.md#updates-after-a-merge). A developer can start an independent issue with synthetic inputs. Actual releases, permissions, installation and rollout each need the appropriate approval.

| Part | Task | Handoff |
| --- | --- | --- |
| Release decision | [DEV-8 · classify offers #33](https://github.com/qayshp/AmbientGuardian/issues/33) ([PR #60](https://github.com/qayshp/AmbientGuardian/pull/60)) and [SPIKE-5 · release authority #36](https://github.com/qayshp/AmbientGuardian/issues/36) ([PR #61](https://github.com/qayshp/AmbientGuardian/pull/61)) | Separate whether a version is trusted from whether this household can accept it now. |
| Package | [DEV-9 · reproducible bundle #34](https://github.com/qayshp/AmbientGuardian/issues/34) ([PR #62](https://github.com/qayshp/AmbientGuardian/pull/62)) then [DEV-10 · verify and stage #35](https://github.com/qayshp/AmbientGuardian/issues/35) ([PR #64](https://github.com/qayshp/AmbientGuardian/pull/64)) | Pass a fixed inventory and digests. Use one-use test keys only. |
| Recovery | [DEV-11 · handoff and rollback #37](https://github.com/qayshp/AmbientGuardian/issues/37) ([PR #65](https://github.com/qayshp/AmbientGuardian/pull/65)) and [DEV-12 · owner view #38](https://github.com/qayshp/AmbientGuardian/issues/38) ([PR #66](https://github.com/qayshp/AmbientGuardian/pull/66)) | Compare archive compatibility with live handoff. Verify Stop, quarantine and a single writer through rollback. |
| Operator trials | [OPS-1 · managed host #39](https://github.com/qayshp/AmbientGuardian/issues/39), [OPS-2 · attended Android updates #49](https://github.com/qayshp/AmbientGuardian/issues/49), [OPS-3 · outages and soak #57](https://github.com/qayshp/AmbientGuardian/issues/57) | Use the [trial record](operator-trials.md) for the planned checks. The [Home signing review #17](https://github.com/qayshp/AmbientGuardian/pull/17) is separate from the camera-free lab. |

## Later proposals

The order here follows the product reference. It sets no priority. **Development** produces reviewable code or a preview. **Research** answers an open question and can conclude that a proposal should be dropped. **Operator trials** require a separate window and approval.

| Requirement | Development or preview | Research or decision first |
| --- | --- | --- |
| RP-01–06 · Reports | [Comparable periods #44](https://github.com/qayshp/AmbientGuardian/issues/44) and [printable reports with optional notes #45](https://github.com/qayshp/AmbientGuardian/issues/45) | [Evidence and lifetime #43](https://github.com/qayshp/AmbientGuardian/issues/43) before comparing real periods. |
| NT-01–07, WC-01 · Help | [Silent early reminder #46](https://github.com/qayshp/AmbientGuardian/issues/46) ([PR #71](https://github.com/qayshp/AmbientGuardian/pull/71)) and [clock prompt and check-in #48](https://github.com/qayshp/AmbientGuardian/issues/48) | [Private delivery #47](https://github.com/qayshp/AmbientGuardian/issues/47) ([PR #72](https://github.com/qayshp/AmbientGuardian/pull/72)) and [remote viewing #52](https://github.com/qayshp/AmbientGuardian/issues/52) have separate grants. |
| PV-01–05, IN-01/02 · Privacy | [Manual incident preview #56](https://github.com/qayshp/AmbientGuardian/issues/56) and [setup and restoration #58](https://github.com/qayshp/AmbientGuardian/issues/58) | [Stillness and floor-level research #55](https://github.com/qayshp/AmbientGuardian/issues/55) cannot authorize alerts or holds. |
| AR-01–05, OF-01 · Installation | [Camera-off pairing #50](https://github.com/qayshp/AmbientGuardian/issues/50) and [bounded offline replay #51](https://github.com/qayshp/AmbientGuardian/issues/51) | [Non-imaging sources #53](https://github.com/qayshp/AmbientGuardian/issues/53) and [host comparison #20](https://github.com/qayshp/AmbientGuardian/issues/20) inform the first supported topology. |
| QA-01–03 · Validation | [Independent scoring #54](https://github.com/qayshp/AmbientGuardian/issues/54) and [combined trial worksheet #57](https://github.com/qayshp/AmbientGuardian/issues/57) | Agree on use-specific error costs before advancing a capability. |

**Historical briefs.** [Day periods #7](https://github.com/qayshp/AmbientGuardian/issues/7), [worked night #8](https://github.com/qayshp/AmbientGuardian/issues/8), [coverage intervals #9](https://github.com/qayshp/AmbientGuardian/issues/9), [legacy sightings #10](https://github.com/qayshp/AmbientGuardian/issues/10), [coverage investigation #13](https://github.com/qayshp/AmbientGuardian/issues/13) and [archive safety #18](https://github.com/qayshp/AmbientGuardian/issues/18) are complete within their original scope. The [original acceptance criteria](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md) remain available. Check the [current evidence](handoff.md) before inferring integration or device readiness.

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

Completed in [#7](https://github.com/qayshp/AmbientGuardian/issues/7). The evaluator is available. The displayed period still comes from ICU. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#dev-2--evaluate-custom-day-periods-without-changing-the-clock-ui)

### DEV-3 · Encode the synthetic worked night and expected results

Completed in [#8](https://github.com/qayshp/AmbientGuardian/issues/8). Reuse the [invented night](../tests/fixtures/overnight/README.md) for report and route tests. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#dev-3--encode-the-synthetic-worked-night-and-expected-results)

### DEV-4 · Measure explicit coverage intervals per source and capability

Completed in [#9](https://github.com/qayshp/AmbientGuardian/issues/9). The [helper](../hub/coverage.py) accepts explicit intervals. Legacy onsets cannot supply them. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#dev-4--measure-explicit-coverage-intervals-per-source-and-capability)

### DEV-5 · Show what legacy sightings can support without estimating trips

Completed in [#10](https://github.com/qayshp/AmbientGuardian/issues/10). The [legacy display](../hub/night.py) keeps individual observations and uncertainty visible. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#dev-5--show-what-legacy-sightings-can-support-without-estimating-trips)

## Research spikes

### SPIKE-1 · Find a supported route back to a visible clock

[Issue #11](https://github.com/qayshp/AmbientGuardian/issues/11) · GC-06 · [#4](https://github.com/qayshp/AmbientGuardian/issues/4)

Review [the trial](experiments.md#december-18-2026--portal-recovery-trial), [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java), [manifest](../android/clock/src/main/AndroidManifest.xml) and [startup history](orientation-clock-setup.md). Compare ordinary launch, supported launcher integration and an optional Home role using primary documentation.

**Acceptance.** Return a device-by-interruption table for crash, reboot, wake and displacement with cited restrictions, required privileges, operator actions, rollback and unknowns. Recommend one reversible test or manual fallback. Specify how to observe two unaided minute changes after the launcher settles.

**Limits.** Desk research only. Mark unsupported or untested routes. No launcher changes, special access, extra retries, camera work or promises of automatic recovery.

### SPIKE-2 · Trace loss of the live-camera marker separately from display recovery

[Source review and simulated boundaries](camera-recovery.md) record what can clear the marker. The reboot cause remains unresolved. Keep the original acceptance criteria below for review.

[Issue #12](https://github.com/qayshp/AmbientGuardian/issues/12) · GC-06, PV-02 · [#4](https://github.com/qayshp/AmbientGuardian/issues/4)

Trace [CaptureService](../android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java), [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) and [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java) against the [two physical outcomes](experiments.md#december-18-2026--portal-recovery-trial). Coordinate with DEV-1 without editing its tests.

**Acceptance.** Produce a transition table for arm, publication failure, Home, both Stops, exit, error, destruction, process loss, reboot, permission loss, update, one-shot consumption and retry exhaustion. Separate observed transitions from possible ones. Give a minimal simulation or tracing plan that could distinguish shutdown clearing from other causes and propose the regression for a later fix.

**Limits.** No production edits or live traces. Never convert an opt-in alone into authorization. Preserve default-off, previously live, current permission, explicit Stop and upgrade checks. A teardown path alone does not prove causation.

### SPIKE-3 · Determine when a source contributes usable coverage

Completed in [#13](https://github.com/qayshp/AmbientGuardian/issues/13). Use the [evidence review](coverage.md) before proposing new storage. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#spike-3--determine-when-a-source-contributes-usable-coverage)
