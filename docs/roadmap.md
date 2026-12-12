# AmbientGuardian roadmap

**Current priority · M0, camera-free feasibility.** Start with the [handoff](handoff.md) for the latest checkpoint. The [architecture](architecture.md) describes the software that exists. The [deployment plan](deployment-proposal.md) records the target and detailed acceptance tests.

## Deployment sequence

| Milestone | Work and decision |
| --- | --- |
| M0 · Prove the two unknowns | Run the [installer lab](../android/m0test/) on the Portal and both Fires with permission. In parallel, measure three fixture streams with Portal inference, a phone viewer and archive writes. If a device blocks the installer, record the limitation and keep its current clock. |
| M1 · Establish release identity | Prepare a [single signed Home APK](guardianclock-updates.md#release-contract). Demonstrate a same-key upgrade and rejection of the wrong package, signer and version before moving live sources. |
| M2 · Remove routine ADB | Pair both Fires independently, enforce pinned private HTTPS and test a hub restart and revocation. |
| M3 · Move the hub | Qualify a Portal-hosted dashboard and migrate an archive copy with a verified restore path. Preserve source identities, room aliases, history and consent. |
| M4 · Rehearse maintenance | Roll out to one Fire at a time, then the Portal. Exercise cancellation, a coverage gap and a higher-version repair. |
| M5 · Check recovery | Test power, delayed Wi-Fi, internet and Tailscale outages separately. A deliberate Stop persists. Require separate approval for reboot and any future camera resume behavior. |
| M6 · Validate sustained use | Measure the combined 30-minute workload, then a seven-day fixture soak. Keep live windows explicitly agreed and bounded. Record results and exceptions before widening deployment. |

Keep the current computer pilot available until the Android hub passes. First distribute work across Android devices if needed. Only move a measured bottleneck to an existing computer. [D1–D14 acceptance criteria](deployment-proposal.md#implementation-and-acceptance)

## Monitoring validation

Run this track alongside deployment work. Start with a consented, observer-labelled pilot in **two adjacent rooms with one volunteer**. The first field question is whether fresh observations can distinguish a person staying in room A, crossing the doorway into room B, and leaving both cameras' coverage. Agree on the cost of a missed event, a false report and an unknown interval before choosing operating thresholds. Keep processing on the approved local devices, use room or zone labels without identifying people, and retain only the coarse timing and aggregate results needed to score the trial. [Consent and shutdown](privacy.md)

## What the hardware trials establish

| Trial | Result and implication for the pilot |
| --- | --- |
| GuardianClock on two Fire 7s and a Portal Go | In the same 30-minute live run, all three displayed every minute and supplied a new frame within the two-second age bound in every fixed ten-second interval. Individual polls failed or exceeded the bound. This measured clock and frame availability. Occupancy accuracy needs independent labels. [Clock and frame measurements](experiments.md#three-device-guardianclock-30-minute-run) |
| Live person detection | At one check every two seconds for one minute, the local NanoDet lab produced 23/30 and 22/30 usable results on the Fires and 30/30 on the Portal. In the following minute the Portal processed both Fire feeds with 30/30 usable per feed, over an encrypted host relay with the Portal camera off. These were different, unlabelled frames. Compare routing by on-time usable results, gaps and clock continuity at the intended placement. [Local and offloaded measurements](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) |
| Low-contrast input | In a short check with the lights off, both Fires received 12 frames and rejected every frame before inference because of low contrast. The Portal returned 12 usable negatives without independently labeled occupancy. A fresh frame or a working clock cannot establish that a room is empty. [Low-light check](experiments.md#attended-lights-off-presence-check) |

### Portal clock and camera coexistence

Earlier GuardianNode trials tested a different foreground app. The Portal supplied 10/10 fresh frames with GuardianNode's caregiver activity visible and zero in 15 polls after switching to the separate Day Clock. The integrated GuardianClock subsequently captured verified fixed-wide 1280 × 720 frames behind its own clock face and restored the previous automatic framing on Stop. Use its caregiver preview to set up the pilot. Record the build, device, placement and route for each session. The original Day Clock remains the fallback. [Portal framing and shutdown](experiments.md#guardianclock-on-the-physical-portal-go) · [GuardianClock controls](../android/README.md#guardianclock-prototype)

## Placement and room transitions

1. **Map the two views.** With everyone in view in agreement, inspect the transient on-device preview in its usual powered position. Mark the chair, doorway, visible floor, overlap and blind spots on a simple sketch. If within-room location matters, start with those named zones and have the observer label them separately. Report the zone as unknown when the body spans a boundary or its position is obscured. Check a seated volunteer facing forward and looking away. Note which hips, knees and ankles are visible and which the model accepts. Earlier standing trials on a Fire did not establish chair or floor coverage. [Earlier Fire observations](experiments.md)
2. **Label events independently.** Have an observer mark when the volunteer is in A only, in the shared doorway, in B only or outside both views. Include a seated-still start, both crossing directions, a pause in the doorway, a return to the first room and an observed empty interval. Repeat under daylight, ordinary evening lighting and the usual overnight lighting where separately agreed. Include a television showing a person and an obstructed view. Record lighting and coverage alongside each coarse label. Keep images and household activity histories out of Git. [Known fixture errors](semantic-tests.md)
3. **Score each room and crossing.** For each room and lighting condition, report correct detections and misses during labelled occupied time, false positives during labelled empty time, and unknown time in both. Give counts and denominators, the share of scheduled checks that yielded a usable result, and the longest gap. For crossings, report observed versus inferred direction, false or missed transitions and delay from the observer's cue to the first supporting fresh result in the destination room. Score the overlap and blind intervals separately. A positive in A followed by one in B supports a transition only under the pilot's single-person assumption. A second person or an ambiguous sequence leaves the transition unknown.

Rehearse with the [local room dashboard](../hub/#local-room-dashboard), then run the [two-room walkthrough](two-room-pilot.md) with independent room labels. The dashboard shows current evidence, the last unambiguous sighting and the reason for an unknown result. The first dashboard uses the paired computer for inference. In a separate routing comparison, test same-device inference and Portal offload. Measure usable results, gaps and clock responsiveness under the intended load, including the hub's own camera if enabled. Route automatically only after testing both paths and recovery. A healthy offload connection can make results arrive sooner, while a camera-quality failure needs a better view or lighting.

## Stillness and floor-level observations

First replay a labelled timeline through the proposed state logic. A fresh positive updates the person's last-seen room and time. A gap, stale or duplicate frame, low contrast, an occlusion or a camera restart must not advance a stillness timer. Keep the last confirmed time visible with its age and show current evidence as unknown. Check that timers start from fresh evidence after recovery and that an interruption produces no delayed alert. Exercise two rooms arriving out of order, simultaneous doorway detections, clock changes and a source session change. Use monotonic time for elapsed intervals and compare freshness within each source's clock domain. [Current activity and freshness logic](architecture.md#freshness-and-failure)

Then compare candidate stillness intervals with an observer's marks for sitting quietly, standing, moving, becoming obscured and leaving. The existing motion hint measures scene change. Test person-specific motion before assigning human stillness. For floor-level observations, begin with labelled public examples and ordinary, comfortable positions a volunteer can safely assume. Include kneeling, picking up an object and partial-body views. Record visible floor area, missed floor-level positions, false floor-level reports and unknowns. Use **person observed at floor level** as the candidate label. A single pose does not establish a fall. The current pose-photo regression is an offline experiment. [Pose fixture scope](../experiments/pose/README.md)

## Local notifications and handoff

Run candidate notifications silently first. Compare would-be notices with observer labels and record missed events, false notices per monitored hour, unknown coverage and delay. Review these with the caregiver before enabling a local notification. Agree on which observations warrant a check, the delay, quiet periods, repeat suppression, acknowledgement and who will review the event. Distinguish a device or coverage problem from a person-related notice. A notice should describe the observation, its room, time and freshness, and offer a human review action. A published camera fall-detection study found substantially worse performance and more false alarms in everyday footage than in simulations. Score ordinary activities and operating conditions before relying on any alerts. [Real-world camera validation study](https://homes.esat.kuleuven.be/~konijn/publications/2016/fallcam.pdf)

Before an independent pilot, have a second operator reproduce Start, Back to the clock, Stop and fallback from a tested build. With capture active, exercise a link interruption and recovery on the intended route. In a separately arranged offline run, verify clock display, inference and any enabled local notices with internet access unavailable. Test restart and power loss separately. An older Portal alignment prototype left a session lock and camera grant after an abrupt reboot. Verify the selected build's actual recovery, clock time, camera release, prior permissions and Portal framing. Review the lighting, overlap and unknown-time results with the caregiver before extending duration or adding rooms. [Tested builds](https://github.com/qayshp/AmbientGuardian/actions) · [Android rollback](../android/README.md#stop-and-roll-back)

## Future clock prompts

A caregiver-authored calendar heads-up or bedtime reminder belongs beneath the clock and can be scheduled independently of camera observations. Define its schedule, display duration and dismissal separately from monitoring notifications. The prototype currently derives the daypart from local time.
