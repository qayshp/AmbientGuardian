# AmbientGuardian

[**Current status and next tasks**](docs/handoff.md) · [Contributing and setup](CONTRIBUTING.md) · [Agent guidance](AGENTS.md) · [Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Privacy](docs/privacy.md)

AmbientGuardian has two independent goals. **A person living with dementia can glance at a familiar clock and get their bearings. A caregiver can review activity they missed, with the evidence and gaps behind each estimate.** A clock without sensors is useful on its own. A sensor can contribute to a report without a camera or display.

The current pilot uses Android clocks and a computer for local detection and the dashboard. [Overnight activity](hub/README.md#overnight-activity) shows saved person detections, motion and light changes by room or time. [Optional text reports](hub/README.md#automatic-morning-reports) save completed nights without a morning sign-in. [Sample gaps](docs/coverage.md#source-interruptions) describe this session only. With a verified room layout the [experimental passage review](hub/README.md#experimental-passage-review) pairs sightings and sums the gaps between them. With a verified second route, new reports can also show [camera check gaps and possible bathroom trips](hub/README.md#bathroom-estimate). [Trip history](hub/README.md#bathroom-trip-history) compares original decisions, explicitly saved direction checks and a caregiver’s partial reviews. Visits and actual time away remain unconfirmed. A reused computer or the Portal Go could host the longer-term household timeline. [Product goals and worked night](docs/AmbientGuardian-Product-Handoff.md#4-a-worked-night) · [Ready assignments and research](docs/tasks.md)

The pilot keeps camera controls and Stop local. No cloud inference, audio, biometric identification, continuous recording, public camera feeds or event alerts. The optional Windows viewer can send one enrolled iPhone a [daily reminder linking to the saved report](hub/README.md#iphone-morning-reminder) and separately approved [camera outage and recovery alerts](hub/README.md#camera-alerts). The [mobile briefing](hub/README.md#automatic-morning-reports) opens saved reports over Tailscale, including earlier snapshots. Three-room reports include a narrative, an interactive room timeline and a separate list of passage pairs worth reviewing. Morning activity after 7 AM is shown separately. The [seven-night comparison](hub/README.md#last-7-nights) shows [estimated bedtime and morning start](hub/README.md#estimated-routine), compares recorded movement and keeps missing nights visible. On an authorized device you can [inspect a detector’s box](hub/README.md#passage-and-room-evidence), [correct an outing](hub/README.md#reviewing-an-outing) and [compare movement with a fixed reference](hub/README.md#nightly-numbers-and-fixed-reference) as qualifying nights accumulate. The original text remains downloadable. [Privacy and data handling](docs/privacy.md)

## What exists today

**GuardianClock** displays the time and date and starts a front-camera session from its camera controls. The full delivered frame is available in the preview. Capture can continue with the clock face visible. GuardianClock installs alongside Day Clock. **GuardianNode** supplies the capture service. **GuardianHub** runs person detection on a computer or in the Android lab, including on a Portal receiving Fire feeds. [Android setup](android/#guardianclock-prototype) · [Architecture](docs/architecture.md)

The **local room dashboard** shows where a camera last detected a person unambiguously, the local time of that observation, and whether fresh evidence currently supports one room. It shows each device's coverage separately. Caregivers can assign room and device names and choose the sources used in the pilot. An optional [private Tailscale viewer](hub/README.md#read-only-tailscale-viewer) lets approved phones and laptops open the timeline and saved reports directly. In measured morning reports, caregivers can [correct bedtime, bedroom arrival and morning start](hub/README.md#correcting-times) and compare them with the original estimates. Remote editing requires separate approval per device. Settings stay on the original paired dashboard. [Dashboard setup](hub/#local-room-dashboard) · [Two-room pilot](docs/two-room-pilot.md)

From **Room overview**, open **Event timeline** to see events from all rooms together, newest first. Nearby person notices from one camera and room can appear together. Each person notice marks a detection onset. Neither the notices nor their display groups count trips. The archive lacks continuous coverage and reliable end times. **Show individual sightings** reveals each observation and available still. Filter by room or event type to find a detection, movement or lighting change. The local hub keeps up to 15 days of opted-in photos. Events and managed reports default to 15 days with an [optional calendar year](hub/README.md#one-year-event-history), subject to available space. A browser session survives refresh, and caregivers can enroll a passkey after unlocking with the viewer key. [Open the local event timeline](http://localhost:8765/#timeline) · [Sign-in and history guide](hub/#local-room-dashboard)

![Public fixture rehearsal. Both cameras detect a person, so current location is unknown and the dashboard keeps the previous Room A sighting.](docs/room-dashboard-fixture.png)

Motion or a brighter view can appear on the timeline even when the person detector sees no one. Only fresh person detections contribute to the room estimate. Entry and exit direction, person-specific stillness, live floor-level recognition and event-triggered caregiver notifications remain project goals. The pose prototype classifies selected still photos on a computer. The care use case remains a supervised feasibility study. [Observation protocol](protocol/) · [Pose experiment](experiments/pose/)

## Current evidence

| Tested | Observed |
|---|---|
| Recovery prototype on Portal Go, December 18 | Three automatic foreground launches failed after each of a crash and a reboot. Manual reopening recovered opted-in capture after the crash. Reboot also required Start. No equivalent Fire trial. [Physical result](docs/experiments.md#december-18-2026--portal-recovery-trial) |
| Clock, preview and capture on two Fire 7 tablets and a Portal Go | All three displayed each minute during one shared 30-minute test. Every fixed ten-second interval contained a fresh frame from each device. Some individual polls missed the two-second age bound. Day Clock remained installed. [Three-device run](docs/experiments.md#three-device-guardianclock-30-minute-run) |
| Live NanoDet at a two-second cadence, one minute per configuration | Local detection returned 23/30 and 22/30 usable, fresh results on the Fires and 30/30 on the Portal. With the Portal's own app camera off, its lab returned 30/30 per Fire feed over the private computer-assisted relay. An earlier dual-input fixture trial missed polls over the same kind of relay. [Live and fixture benchmarks](docs/benchmarks.md#person-detection-with-guardianclock-visible) |
| Lights-off spot check | All 12 frames on each Fire had too little contrast to assess, so both returned unknown. The Portal reported no person in 12 usable frames. The spot check had no independent occupancy labels. [Low-light check](docs/experiments.md#attended-lights-off-presence-check) |
| Scene and posture controls | NanoDet detected people in selected public photos, missed a small seated person in an annotated clip, and flagged a person displayed on a simulated TV. The separate photo pose experiment distinguished some seated and upright examples and returned inconclusive when it lacked usable evidence. [Scene results](docs/semantic-tests.md) · [Pose results](experiments/pose/) |

## What to build next

**First, [#4 · Restore the clock](https://github.com/qayshp/AmbientGuardian/issues/4).** Investigate foreground launch and lost camera state separately. The custom day-period evaluator is in place. In parallel, compare readable clock layouts and test how missing observations affect the morning story. Start with screen previews and synthetic data. The [roadmap](docs/roadmap.md) separates product outcomes from installation, hub and rollout gates. Start with the [engineering handoff](docs/handoff.md) and choose [one task](docs/tasks.md).

## Try it without a camera

Follow the [Python 3.12 setup](CONTRIBUTING.md#host-baseline), then run the [isolated dashboard demo](CONTRIBUTING.md#isolated-dashboard). It simulates sightings in both rooms, ambiguity, lost coverage and recovery using bundled public photographs. No private configuration or Android device is required.

## Test a change

Use the [task-specific checks](CONTRIBUTING.md#host-baseline) or [Android build and JVM tests](CONTRIBUTING.md#android-without-a-device). Keep relevant docs and verification evidence in the same change. See [what is installed, published and tested](docs/handoff.md#current-implementation-and-chosen-direction) before using a build.

## Project records

| Record | Contents |
|---|---|
| [Contributor guide](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) | Portable setup, review expectations, operator boundaries and documentation maintenance |
| [Project handoff](docs/handoff.md) | Current milestone, next tasks, known limits and how to resume without the chat |
| [Product handoff](docs/AmbientGuardian-Product-Handoff.md) | Goals, requirement IDs, worked examples and decisions still open |
| [Roadmap](docs/roadmap.md) and [assignments](docs/tasks.md) | Product priorities, development briefs, research questions and dependencies |
| [Deployment plan](docs/deployment-proposal.md), [updates after merge](docs/deployment-proposal.md#updates-after-a-merge) and [Android releases](docs/guardianclock-updates.md) | Host selection, proposed rollout from `main`, network, migration, recovery and acceptance checks |
| [Architecture](docs/architecture.md) and [protocol](protocol/) | Component roles, transport, polling, stale frames, health and experimental activity |
| [Dashboard](hub/README.md#local-room-dashboard) and [two-room pilot](docs/two-room-pilot.md) | Viewer access, history, manual pairing and field verification |
| [Nightly numbers](hub/README.md#nightly-numbers-and-fixed-reference) and [comparison rules](docs/coverage.md#fixed-reference) | Optional movement history, reference dates, gaps and clearing |
| [Android apps](android/README.md) and [installer lab](android/m0test/README.md) | Modules, fixture benchmarks and attended tests |
| [Hardware](docs/hardware.md) and [device experiments](docs/device-experiments.md) | Verified devices, private-network topology, clock probes and release trials |
| [Experiments and sample code](experiments/README.md) | Choose an offline rehearsal, find its evidence and see which artifacts stay private |
| [Experiment log](docs/experiments.md), [device benchmarks](docs/benchmarks.md) and [computer benchmarks](docs/host-benchmarks.md) | Reproducible tests, failures and timing boundaries |
| [Scene results](docs/semantic-tests.md) | Whole-body, seated, mobility-aid, occlusion and screen examples |
| [Privacy](docs/privacy.md) | Consent, credentials, data lifetime and stopping monitoring |
| [Research](docs/research.md) | Candidate releases, licensing, Portal native signal, capture, detection and pose alternatives |
