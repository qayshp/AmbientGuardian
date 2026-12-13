# AmbientGuardian

[**Current status and next tasks**](docs/handoff.md) · [Contributing and setup](CONTRIBUTING.md) · [Agent guidance](AGENTS.md) · [Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Privacy](docs/privacy.md)

AmbientGuardian is an experimental home monitoring system for repurposed Android devices. The goal is to give a caregiver useful signals about where a person was recently seen, when they may have moved to another room, and whether a visible person appears to have stayed still for an extended time or may be at floor level.

The current dashboard runs on a computer. The chosen design moves the hub, dashboard and archive to the Portal Go, with two Fire 7 tablets as additional sources. Home Wi-Fi carries paired camera traffic. Tailscale is optional for private viewing. The full Android-only design still needs testing without internet access. The privacy defaults are visible camera controls, a local Stop action, in-memory frames, and no cloud inference, audio recording, facial recognition or recognition of a particular household member. Caregiver notifications are planned as optional local messages containing the event and room label. [Privacy and data handling](docs/privacy.md)

## What exists today

**GuardianClock** displays the time and date and starts a front-camera session from its camera controls. The full delivered frame is available in the preview. Capture can continue with the clock face visible. GuardianClock installs alongside Day Clock. **GuardianNode** supplies the capture service. **GuardianHub** runs person detection on a computer or in the Android lab, including on a Portal receiving Fire feeds. [Android setup](android/#guardianclock-prototype) · [Architecture](docs/architecture.md)

The **local room dashboard** shows where a camera last detected a person unambiguously, the local time of that observation, and whether fresh evidence currently supports one room. It shows each device's coverage separately. Caregivers can assign room and device names and choose the sources used in the pilot. It runs in a browser on the computer or through an authorized private connection from another device. [Dashboard setup](hub/#local-room-dashboard) · [Two-room pilot](docs/two-room-pilot.md)

From **Room overview**, open **Event timeline** to see events from all rooms together, newest first. Nearby person notices from one camera and room can appear together. Each notice marks a new detection episode, so the count differs from the number of positive frames. **Show individual sightings** reveals each observation and available still. Filter by room or event type to find a detection, movement or lighting change. The local hub keeps a rolling 15-day archive of events and opted-in stills, subject to available space. A browser session survives refresh, and caregivers can enroll a passkey after unlocking with the viewer key. [Open the local event timeline](http://localhost:8765/#timeline) · [Sign-in and history guide](hub/#local-room-dashboard)

![Public fixture rehearsal. Both cameras detect a person, so current location is unknown and the dashboard keeps the previous Room A sighting.](docs/room-dashboard-fixture.png)

Motion or a brighter view can appear on the timeline even when the person detector sees no one. Only fresh person detections contribute to the room estimate. Entry and exit direction, person-specific stillness, live floor-level recognition and caregiver notifications remain project goals. The pose prototype classifies selected still photos on a computer. The care use case remains a supervised feasibility study. [Observation protocol](protocol/) · [Pose experiment](experiments/pose/)

## Current evidence

| Tested | Observed |
|---|---|
| Clock, preview and capture on two Fire 7 tablets and a Portal Go | All three displayed each minute during one shared 30-minute test. Every fixed ten-second interval contained a fresh frame from each device. Some individual polls missed the two-second age bound. Day Clock remained installed. [Three-device run](docs/experiments.md#three-device-guardianclock-30-minute-run) |
| Live NanoDet at a two-second cadence, one minute per configuration | Local detection returned 23/30 and 22/30 usable, fresh results on the Fires and 30/30 on the Portal. With the Portal's own app camera off, its lab returned 30/30 per Fire feed over the private computer-assisted relay. An earlier dual-input fixture trial missed polls over the same kind of relay. [Live and fixture benchmarks](docs/benchmarks.md#person-detection-with-guardianclock-visible) |
| Lights-off spot check | All 12 frames on each Fire had too little contrast to assess, so both returned unknown. The Portal reported no person in 12 usable frames. The spot check had no independent occupancy labels. [Low-light check](docs/experiments.md#attended-lights-off-presence-check) |
| Scene and posture controls | NanoDet detected people in selected public photos, missed a small seated person in an annotated clip, and flagged a person displayed on a simulated TV. The separate photo pose experiment distinguished some seated and upright examples and returned inconclusive when it lacked usable evidence. [Scene results](docs/semantic-tests.md) · [Pose results](experiments/pose/) |

## What to build next

[Milestone M0](docs/roadmap.md#deployment-sequence) prioritizes [M0C · Clock recovery](https://github.com/qayshp/AmbientGuardian/issues/4). Restore an advancing orientation clock after an unexpected interruption without starting capture. Two experiments continue in parallel. Can each device accept an attended update without a computer? Can the Portal process three inputs while serving a viewer and writing history? The [handoff](docs/handoff.md#pick-up-the-next-task) identifies the code to inspect and the evidence still needed. The [two-room pilot](docs/two-room-pilot.md) is a separate validation track.

## Try it without a camera

Follow the [Python 3.12 setup](CONTRIBUTING.md#host-baseline), then run the [isolated dashboard demo](CONTRIBUTING.md#isolated-dashboard). It simulates sightings in both rooms, ambiguity, lost coverage and recovery using bundled public photographs. No private configuration or Android device is required.

## Test a change

Use the [task-specific checks](CONTRIBUTING.md#host-baseline) or [Android build and JVM tests](CONTRIBUTING.md#android-without-a-device). Keep relevant docs and verification evidence in the same change. See [what is installed, published and tested](docs/handoff.md#current-implementation-and-chosen-direction) before using a build.

## Project records

| Record | Contents |
|---|---|
| [Contributor guide](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) | Portable setup, review expectations, operator boundaries and documentation maintenance |
| [Project handoff](docs/handoff.md) | Current milestone, next tasks, known limits and how to resume without the chat |
| [Roadmap](docs/roadmap.md) | Deployment and monitoring validation in priority order |
| [Deployment plan](docs/deployment-proposal.md) and [release design](docs/guardianclock-updates.md) | Android hub, network and update decisions, migration and acceptance checks |
| [Architecture](docs/architecture.md) and [protocol](protocol/) | Component roles, transport, polling, stale frames, health and experimental activity |
| [Dashboard](hub/README.md#local-room-dashboard) and [two-room pilot](docs/two-room-pilot.md) | Viewer access, history, manual pairing and field verification |
| [Android apps](android/README.md) and [installer lab](android/m0test/README.md) | Modules, fixture benchmarks and attended tests |
| [Hardware](docs/hardware.md) and [device experiments](docs/device-experiments.md) | Verified devices, private-network topology, clock probes and release trials |
| [Experiment log](docs/experiments.md), [device benchmarks](docs/benchmarks.md) and [computer benchmarks](docs/host-benchmarks.md) | Reproducible tests, failures and timing boundaries |
| [Scene results](docs/semantic-tests.md) | Whole-body, seated, mobility-aid, occlusion and screen examples |
| [Privacy](docs/privacy.md) | Consent, credentials, data lifetime and stopping monitoring |
| [Research](docs/research.md) | Candidate releases, licensing, Portal native signal, capture, detection and pose alternatives |
