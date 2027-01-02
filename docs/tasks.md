# Assignable work

[Roadmap](roadmap.md) · [Product requirements](AmbientGuardian-Product-Handoff.md) · [Current evidence](handoff.md) · [Open issues](https://github.com/qayshp/AmbientGuardian/issues)

**Start with [clock recovery #4](https://github.com/qayshp/AmbientGuardian/issues/4).** In parallel, continue the readability comparison and use synthetic evidence to check the deployed morning report. The [roadmap](roadmap.md#deployment-sequence) also calls for development toward computer-managed updates. Use GitHub for ownership, PRs and completion. Check for work in progress before taking an issue. A later proposal is an investigation or a prototype, never permission to operate a device. The [combined check](experiments.md#december-26-2026--coverage-and-reminder-checks) records which changes were checked together.

## Current work

For GuardianClock, take either the [Wi-Fi warning #159](https://github.com/qayshp/AmbientGuardian/issues/159) or [immersive clock display #160](https://github.com/qayshp/AmbientGuardian/issues/160) as a separate Android PR. Both touch the clock screen, so verify the combined footer, swipe access and local Stop after integration. The [automatic Wi-Fi recovery investigation #161](https://github.com/qayshp/AmbientGuardian/issues/161) is independent, with a simulated network and no production changes. Use the [manual recovery steps](two-room-pilot.md#when-a-clock-loses-wi-fi) in the meantime.

For the morning report, [choose a briefing assignment](briefing-work.md#choose-one-issue). Seven tasks include synthetic starting cases for independent contributors. [Source health #137](briefing-work.md#137) and [camera notices #149](experiments.md#december-31-2026--camera-availability-notices) are implemented. Keep field verification and [stationary detections #145](briefing-work.md#145) local. The issues carry the acceptance criteria.

| Outcome | Next assignment or review | What still needs evidence |
| --- | --- | --- |
| Clock recovery · GC-01/06 | [M0C #4](https://github.com/qayshp/AmbientGuardian/issues/4) remains open after the [publication and early foreground simulations](experiments.md#december-29-2026--camera-publication-and-early-launch). The [six-process check](experiments.md#december-29-2026--interrupted-camera-recovery) covered interrupted writes and a cancelled action. Use it as a control. Distinguish actual notification delivery, durable Stop and a foreground return. | The [proposed trial](clock-return.md#smallest-reversible-trial) requires a separate operator decision. Observe display return and advancing time independently of camera delivery. |
| Readability · GC-02–05 | [#67](https://github.com/qayshp/AmbientGuardian/pull/67) added the [offline comparison](../experiments/clock-comparison.md). Record design feedback under [#40](https://github.com/qayshp/AmbientGuardian/issues/40) before connecting [period editing #41](https://github.com/qayshp/AmbientGuardian/issues/41) to the completed [schedule helper #7](https://github.com/qayshp/AmbientGuardian/issues/7). | Check both layouts from the usual seat in daylight and dim light. No default chosen. |
| Morning review · AC-01–07 | [Restart warnings #74](https://github.com/qayshp/AmbientGuardian/issues/74) and [trip history #129](https://github.com/qayshp/AmbientGuardian/issues/129) are in the pilot. Check the [briefing after interruptions](coverage.md#comparing-nights). The [#75 comparison](../experiments/coverage-restart.md) tests interrupted commits and expiry offline. | Use [#132](https://github.com/qayshp/AmbientGuardian/issues/132) for the held route case. Replay the [hidden gap](../experiments/coverage-options.md) and [invented routes](../tests/fixtures/routes/README.md). Preserve capability boundaries and expiry. Resolve the retention decision before writing household checks. |
| Existing pilot | [Two-room pilot #1](https://github.com/qayshp/AmbientGuardian/issues/1), [activity evidence #2](https://github.com/qayshp/AmbientGuardian/issues/2) and [observer scoring #54](https://github.com/qayshp/AmbientGuardian/issues/54). For [supervision #19](https://github.com/qayshp/AmbientGuardian/issues/19), use the [merged sign-in examples](dashboard-supervision.md#per-user-startup-examples) on separately approved test hosts. | Verify sign-in, crash recovery, Stop and removal on both platforms. Check unattended boot separately. Keep the current archive isolated. |
| Capacity · AR-01–03 | Match the [timed computer replay](../experiments/source-schedule.md#timed-computer-replay) for [#20](https://github.com/qayshp/AmbientGuardian/issues/20). For the separate [#116 investigation](https://github.com/qayshp/AmbientGuardian/issues/116), compare [tablet encoding intervals](../experiments/source-schedule.md#tablet-encoding-intervals) offline with identical inputs. | Only a matched comparison can qualify a host. |

## From merge to a running hub

**December 29, 2026.** The offline work for #33–37 and the owner preview merged. The [browser checks](../experiments/update-preview.md#reproduce) cover simulated status and controls. See [release responsibilities and gates](deployment-proposal.md#updates-after-a-merge). Actual releases, permissions, installation and rollout each need the appropriate approval.

| Part | Task | Handoff |
| --- | --- | --- |
| Release decision | [DEV-8 · classify offers #33](https://github.com/qayshp/AmbientGuardian/issues/33) ([PR #60](https://github.com/qayshp/AmbientGuardian/pull/60)) and [SPIKE-5 · release authority #36](https://github.com/qayshp/AmbientGuardian/issues/36) ([PR #61](https://github.com/qayshp/AmbientGuardian/pull/61)) | The [decision model](../experiments/update-decision.md) assumes invented evidence. Resolve [independent approval and key custody](release-authority.md#order-and-failure-tests) separately from local opt-in. |
| Package | [DEV-9 · reproducible bundle #34](https://github.com/qayshp/AmbientGuardian/issues/34) ([PR #62](https://github.com/qayshp/AmbientGuardian/pull/62)) and [DEV-10 · verify and stage #35](https://github.com/qayshp/AmbientGuardian/issues/35) ([PR #64](https://github.com/qayshp/AmbientGuardian/pull/64)) | Use [paired candidate checks](hub-candidates.md#check-and-cache-without-a-github-account) for phone-enabled hosts. Verify both inventories and rehearse interrupted recovery of the pair with a preserved reminder claim. Keep the reviewed inventory current. Verify platform dependencies before a host trial. Use disposable test keys and never execute staged files in this rehearsal. |
| Recovery | [DEV-11 · handoff and rollback #37](https://github.com/qayshp/AmbientGuardian/issues/37) ([PR #65](https://github.com/qayshp/AmbientGuardian/pull/65)) | [Interrupted installation tests](../experiments/update-recovery.md#interrupted-installation) cover process loss, Stop and a separate two-version archive return. Combine two authorized builds, real launcher retries and a single writer in the [approved host trial](operator-trials.md#managed-computer). |
| Owner view | [DEV-12 · owner view #38](https://github.com/qayshp/AmbientGuardian/issues/38) ([PR #66](https://github.com/qayshp/AmbientGuardian/pull/66)) | Run the [offline browser checks](../experiments/update-preview.md#reproduce) for keyboard focus, phone widths, zoom and no external requests or storage. Keep the preview disconnected. |
| Operator trials | [OPS-1 · managed host #39](https://github.com/qayshp/AmbientGuardian/issues/39), [OPS-2 · attended Android updates #49](https://github.com/qayshp/AmbientGuardian/issues/49), [OPS-3 · outages and soak #57](https://github.com/qayshp/AmbientGuardian/issues/57) | Use the [trial record](operator-trials.md) for the planned checks. The [Home signing review #131](https://github.com/qayshp/AmbientGuardian/issues/131) is separate from the camera-free lab. |

## Later proposals

The order here follows the product reference. It sets no priority. **Development** produces reviewable code or a preview. **Research** answers an open question and can conclude that a proposal should be dropped. **Operator trials** require a separate window and approval.

| Requirement | Development or preview | Research or decision first |
| --- | --- | --- |
| RP-01–06 · Reports | [Comparable periods #44](https://github.com/qayshp/AmbientGuardian/issues/44), [fixed reference #85](https://github.com/qayshp/AmbientGuardian/issues/85) and [printable reports #45](https://github.com/qayshp/AmbientGuardian/issues/45) | Check [the next saved morning and fixed reference](handoff.md#morning-review). Compact history requires annual mode and separate opt-in. Apply the [evidence rules #43](https://github.com/qayshp/AmbientGuardian/issues/43) before aggregating longer periods. |
| Evidence review | [Detector boxes and second opinion #88](https://github.com/qayshp/AmbientGuardian/issues/88), [outing corrections #89](https://github.com/qayshp/AmbientGuardian/issues/89), [ordered stills #125](https://github.com/qayshp/AmbientGuardian/issues/125) and [trip history #129](https://github.com/qayshp/AmbientGuardian/issues/129) | [Pilot verification](experiments.md#december-29-2026--caregiver-trip-history) was read-only. Confirm the first intentional save on the phone and compare the original on another approved device. Repeat expiry, late results, stale requests and concurrent edits on disposable data. |
| NT-01–07, WC-01 · Help | The [silent replay](../experiments/silent-approach.md) and [delivery comparison](../experiments/notice-options.md) are available. [Clock prompt and check-in #48](https://github.com/qayshp/AmbientGuardian/issues/48) remains a proposal. | Review [private viewing #52](https://github.com/qayshp/AmbientGuardian/issues/52) and recipient consent separately. Existing Web Push approval covers only the morning link. |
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

Completed [#6](https://github.com/qayshp/AmbientGuardian/issues/6) in [#59](https://github.com/qayshp/AmbientGuardian/pull/59). [RecoveryTest](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/RecoveryTest.java) covers disarmed and missing sessions on API 28 and denied notification permission followed by a grant on API 33. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/7b1b64a2746a55d1abcc9b53ff18c953a0762f14/docs/tasks.md#dev-1--test-clock-recovery-when-capture-is-disallowed)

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

Completed the [#11](https://github.com/qayshp/AmbientGuardian/issues/11) desk review in [#63](https://github.com/qayshp/AmbientGuardian/pull/63). The [device comparison](clock-return.md) keeps manual return as the fallback. No Home role or startup change was tested. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/7b1b64a2746a55d1abcc9b53ff18c953a0762f14/docs/tasks.md#spike-1--find-a-supported-route-back-to-a-visible-clock)

### SPIKE-2 · Trace loss of the live-camera marker separately from display recovery

Completed the [#12](https://github.com/qayshp/AmbientGuardian/issues/12) investigation in [#30](https://github.com/qayshp/AmbientGuardian/pull/30). [Simulated transitions](camera-recovery.md) separate teardown and failure from display retry exhaustion. The actual reboot sequence remains unknown. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/7b1b64a2746a55d1abcc9b53ff18c953a0762f14/docs/tasks.md#spike-2--trace-loss-of-the-live-camera-marker-separately-from-display-recovery)

### SPIKE-3 · Determine when a source contributes usable coverage

Completed in [#13](https://github.com/qayshp/AmbientGuardian/issues/13). Use the [evidence review](coverage.md) before proposing new storage. [Original brief](https://github.com/qayshp/AmbientGuardian/blob/4cd0fecbc31d6bea6187ddec16eb2e98822196b8/docs/tasks.md#spike-3--determine-when-a-source-contributes-usable-coverage)
