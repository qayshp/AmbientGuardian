# AmbientGuardian roadmap

The [product handoff](AmbientGuardian-Product-Handoff.md) defines outcomes and stable requirement IDs. The [engineering handoff](handoff.md) records what exists. Use the [task briefs](tasks.md) for a small assignment and the linked issues for ownership and progress. No stage authorizes live testing or a change to the [pilot privacy rules](privacy.md).

## Current priorities

**First, restore a dependable orientation clock ([#4](https://github.com/qayshp/AmbientGuardian/issues/4), M0C).** On December 18 Android blocked all three automatic launches after each interruption. Manual opening resumed opted-in capture after a crash. After reboot the marker was gone and Start was required. [Trial evidence](experiments.md#december-18-2026--portal-recovery-trial) supersedes earlier expectations. Investigate foreground restoration and session loss separately. Keep the clock useful with no sensors or network. A manual fallback must be recorded as manual.

| Workstream | Next observable result | Gate before going further |
| --- | --- | --- |
| Recovery, GC-01/06 · DEV-1, SPIKE-1, SPIKE-2 | Regression tests protect Stop and default-off. Two investigations explain supported launch routes and the limits of marker evidence. | Review lifecycle and authorization before fixes. A separate [clock-only physical trial](deployment-proposal.md#clock-recovery) must measure visibility through two minute changes. Verify capture separately. |
| Readability, GC-02–05 · DEV-2 | Local day periods with midnight wrap, familiar short cues and safe fallback. | Compare time-forward and weekday-forward previews, long strings, noon and midnight, night contrast and stable positions. Review from normal viewing distance before selecting a layout. |
| Morning review, AC-01–07 and RP-01–04 · DEV-3–DEV-5, SPIKE-3 | [Overnight activity](../hub/README.md#overnight-activity) groups saved records. Sample counters are session-only. Explicit coverage math and candidate grouping pass the [worked night](../tests/fixtures/overnight/README.md). | Decide [prospective coverage](coverage.md) policy before retaining intervals. Verify outages, correction and expiry first. Compare candidate groupings to independent marks with approval. No Portal hub dependency. |

## Product sequence

The [local morning export](../hub/README.md#automatic-morning-reports) adds automatic text preservation to the morning workstream. Verify a new dated file after an unattended night and missed windows after restart. Treat remote delivery as a separate decision about recipients, consent, failure handling and retention.

These three workstreams reflect the agreed priorities. The [later sequence and exit evidence](AmbientGuardian-Product-Handoff.md#10-delivery-plan) are proposals. Move a capability forward only on evidence for that use. Keep feature maturity, current source coverage and confidence in an interpretation distinct.

| Outcome | Dependency and acceptance |
| --- | --- |
| Daytime visits and printable reports | Validate routes, ambiguous passes and missing ends against independent cues. Separate occupancy readings from elapsed hall spans. Report sample size, monitored zeros and exclusions. Preview optional notes and export without images by default. |
| Timely caregiver help | Test a temporary first-approach rule silently. A completed trip is too late. Verify deduplication across restart, expiry, gaps, failure and acknowledgement. Remote notices are core. Require [policy and recipient decisions](privacy.md#future-access-and-retention) before sending anything. |
| Broader installation and offline operation | Explore an inexpensive non-imaging occupancy source. Demonstrate capability-specific availability, bounded synchronization, loss reporting and recovery. Test revocable remote dashboard and evidence access separately from notices. |
| Patterns and incident review | Require comparable windows and placement history. Define retention, revocation and quotas before manual preservation of existing evidence. Automated holds and floor-level interpretations remain experiments. |
| Check-ins and easier setup | Try one-way text first. Later test a bounded yes/no question that distinguishes silence from device failure. Validate caregiver setup and rollback. No autonomous emergency action. |

## Deployment sequence

[Milestone M0](https://github.com/qayshp/AmbientGuardian/milestone/1) tracks deployment feasibility. The [M0–M6 gates](deployment-proposal.md#implementation-and-acceptance) apply to the selected topology. They do not block offline product work.

- **M0C first.** Preserve Day Clock. Do not infer display recovery from a camera endpoint or VPN reconnect.
- **M0A and M0B** can continue independently. Test attended [updates](guardianclock-updates.md) without ADB. Compare [three-source capacity](deployment-proposal.md#capacity-experiment) on the Portal and a reused computer under equivalent workloads. Neither a computer nor a VPN is required for the standalone clock.
- **M1–M3** require durable release identity, private camera-off pairing and revocation, and one measured household hub with private viewing and tested restore. Preserve the pilot until this works without developer tooling.
- **M4–M6** cover attended rollout, interruptions and the [combined trial](deployment-proposal.md#combined-trial) plus a seven-day fixture soak. Report required taps, exceptions and coverage gaps explicitly.

## Monitoring validation

Run this track alongside deployment work. [Issue #1](https://github.com/qayshp/AmbientGuardian/issues/1) tracks the two-room pilot. [Fixture results](two-room-pilot.md#checks-completed) leave the independently labelled walk and a second caregiver browser outstanding. [Issue #2](https://github.com/qayshp/AmbientGuardian/issues/2) tracks activity and stills. Its [archive update](https://github.com/qayshp/AmbientGuardian/issues/2#issuecomment-7569304714) supersedes the initial 15-minute retention description. Use the [current timeline contract](../protocol/README.md#dashboard-history) for naming, room moves and merges. Measure activity accuracy with [independent cues](two-room-pilot.md#checking-the-activity-timeline) before enabling notices.

For the separate physical validation track, start with a consented, observer-labelled pilot in **two adjacent rooms with one volunteer**. The first field question is whether fresh observations can distinguish a person staying in room A, crossing the doorway into room B, and leaving both cameras' coverage. Agree on the cost of a missed event, a false report and an unknown interval before choosing operating thresholds. Keep processing on the approved local devices, use room or zone labels without identifying people, and retain only the coarse timing and aggregate results needed to score the trial. [Consent and shutdown](privacy.md)

## What the hardware trials establish

See the [evidence summary](../README.md#current-evidence) for counts and [benchmarks](benchmarks.md#person-detection-with-guardianclock-visible) for settings. These findings constrain the next experiment.

- HOG returned a background box in a walking scene. NanoDet missed the seated subject in a public clip and reported a depicted person. Keep [negative and partial-body controls](semantic-tests.md) and never infer accuracy from throughput.
- A bright fixture can meet timing on a Fire even when live capture misses deadlines. In darkness the detector can abstain. Measure input quality separately from processing capacity before moving inference off-device.
- Losing a computer-side forward interrupted polling while [the cameras remained active](https://github.com/qayshp/AmbientGuardian/issues/2#issuecomment-7567371580). Check source, transport and hub independently. Direct Wi-Fi fixture success still depended on developer pairing. [Offline recovery](deployment-proposal.md#where-tailscale-helps) needs its own test.

### Portal clock and camera coexistence

Earlier GuardianNode trials tested a different foreground app. The Portal supplied 10/10 fresh frames with GuardianNode's caregiver activity visible and zero in 15 polls after switching to the separate Day Clock. The integrated GuardianClock subsequently captured verified fixed-wide 1280 × 720 frames behind its own clock face and restored the previous automatic framing on Stop. Use its caregiver preview to set up the pilot. Record the build, device, placement and route for each session. The original Day Clock remains the fallback. [Portal framing and shutdown](experiments.md#guardianclock-on-the-physical-portal-go) · [GuardianClock controls](../android/README.md#guardianclock-prototype)

## Placement and room transitions

1. **Map the two views.** With everyone in view in agreement, inspect the transient on-device preview in its usual powered position. Mark the chair, doorway, visible floor, overlap and blind spots on a simple sketch. If within-room location matters, start with those named zones and have the observer label them separately. Report the zone as unknown when the body spans a boundary or its position is obscured. Check a seated volunteer facing forward and looking away. Note which hips, knees and ankles are visible and which the model accepts. Earlier standing trials on a Fire did not establish chair or floor coverage. [Earlier Fire observations](experiments.md)
2. **Label events independently.** Have an observer mark when the volunteer is in A only, in the shared doorway, in B only or outside both views. Include a seated-still start, both crossing directions, a pause in the doorway, a return to the first room and an observed empty interval. Repeat under daylight, ordinary evening lighting and the usual overnight lighting where separately agreed. Include a television showing a person and an obstructed view. Record lighting and coverage alongside each coarse label. Keep images and household activity histories out of Git. [Known fixture errors](semantic-tests.md)
3. **Score each room and crossing.** For each room and lighting condition, report correct detections and misses during labelled occupied time, false positives during labelled empty time, and unknown time in both. Give counts and denominators, the share of scheduled checks that yielded a usable result, and the longest gap. For crossings, report observed versus inferred direction, false or missed transitions and delay from the observer's cue to the first supporting fresh result in the destination room. Score the overlap and blind intervals separately. A positive in A followed by one in B supports a transition only under the pilot's single-person assumption. A second person or an ambiguous sequence leaves the transition unknown.

Rehearse with the [local room dashboard](../hub/#local-room-dashboard), then run the [two-room walkthrough](two-room-pilot.md) with independent room labels. The dashboard shows current evidence, the last unambiguous sighting and the reason for an unknown result. The first dashboard uses the paired computer for inference. In a separate routing comparison, test same-device inference and Portal offload. Measure usable results, gaps and clock responsiveness under the intended load, including the hub's own camera if enabled. Route automatically only after testing both paths and recovery. A healthy offload connection can make results arrive sooner, while a camera-quality failure needs a better view or lighting.

## Stillness and floor-level observations

These are later research questions. First replay a labelled timeline through the proposed state logic. A fresh unambiguous positive updates the last-seen room and time without attributing identity. A gap, stale or duplicate frame, low contrast, an occlusion or a camera restart must not advance a stillness timer. Keep the last confirmed time visible with its age and show current evidence as unknown. Check that timers start from fresh evidence after recovery and that an interruption produces no delayed alert. Exercise two rooms arriving out of order, simultaneous doorway detections, clock changes and a source session change. Use monotonic time for elapsed intervals and compare freshness within each source's clock domain. [Current activity and freshness logic](architecture.md#freshness-and-failure)

Then compare candidate stillness intervals with an observer's marks for sitting quietly, standing, moving, becoming obscured and leaving. The existing motion hint measures scene change. Test person-specific motion before assigning human stillness. For floor-level observations, begin with labelled public examples and ordinary, comfortable positions a volunteer can safely assume. Include kneeling, picking up an object and partial-body views. Record visible floor area, missed floor-level positions, false floor-level reports and unknowns. Use **person observed at floor level** as the candidate label. A single pose does not establish a fall. The current pose-photo regression is an offline experiment. [Pose fixture scope](../experiments/pose/README.md)

## Local notifications and handoff

[NT-01–07](AmbientGuardian-Product-Handoff.md#6-notifications-and-check-ins) separate digests, temporary reminders, possible welfare concerns and coverage problems. Prototype with a local simulated destination. The 05:00–10:00 example should fire once for three copies of the 06:14 approach, stay fired after restart and ignore a late arrival after expiry for delivery. Preserve eligible history. Remote notification should eventually work without viewer VPN enrollment. Remote image access requires a separate grant.

Run candidate notifications silently first. Compare would-be notices with observer labels and record missed events, false notices per monitored hour, unknown coverage and delay. Review these with the caregiver before enabling a local notification. Agree on which observations warrant a check, the delay, quiet periods, repeat suppression, acknowledgement and who will review the event. Distinguish a device or coverage problem from a person-related notice. A notice should describe the observation, its room, time and freshness, and offer a human review action. A published camera fall-detection study found substantially worse performance and more false alarms in everyday footage than in simulations. Score ordinary activities and operating conditions before relying on any alerts. [Real-world camera validation study](https://homes.esat.kuleuven.be/~konijn/publications/2016/fallcam.pdf)

Before an independent pilot, have a second operator reproduce Start, Back to the clock, Stop and fallback from a tested build. With capture active, exercise a link interruption and recovery on the intended route. In a separately arranged offline run, verify clock display, inference and any enabled local notices with internet access unavailable. Test restart and power loss separately. An older Portal alignment prototype left a session lock and camera grant after an abrupt reboot. Verify the selected build's actual recovery, clock time, camera release, prior permissions and Portal framing. Review the lighting, overlap and unknown-time results with the caregiver before extending duration or adding rooms. [Tested builds](https://github.com/qayshp/AmbientGuardian/actions) · [Android rollback](../android/README.md#stop-and-roll-back)

## Future clock prompts

A caregiver-authored calendar heads-up or bedtime reminder belongs beneath the clock and can be scheduled independently of camera observations. Define its schedule, display duration and dismissal separately from monitoring notifications. The prototype derives the daypart with Android ICU. A custom period label must neither trigger a notification nor change reporting windows.
