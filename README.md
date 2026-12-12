# AmbientGuardian

[**Continue the project**](docs/handoff.md) · [Current architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Deployment plan](docs/deployment-proposal.md) · [Privacy](docs/privacy.md)

AmbientGuardian is an experimental home monitoring system for repurposed Android devices. The goal is to give a caregiver useful signals about where a person was recently seen, when they may have moved to another room, and whether a visible person appears to have stayed still for an extended time or may be at floor level.

The current dashboard runs on a computer. The chosen design moves the hub, dashboard and archive to the Portal Go, with two Fire 7 tablets as additional sources. Home Wi-Fi carries paired camera traffic. Tailscale is optional for private viewing. The full Android-only design still needs testing without internet access. The privacy defaults are visible camera controls, a local Stop action, in-memory frames, and no cloud inference, audio recording, facial recognition or recognition of a particular household member. Caregiver notifications are planned as optional local messages containing the event and room label. [Privacy and data handling](docs/privacy.md)

## What exists today

**GuardianClock** displays the time and date and starts a front-camera session from its camera controls. The full delivered frame is available in the preview. Capture can continue with the clock face visible. GuardianClock installs alongside Day Clock. **GuardianNode** supplies the capture service. **GuardianHub** runs person detection on a computer or in the Android lab, including on a Portal receiving Fire feeds. [Android setup](android/#guardianclock-prototype) · [Architecture](docs/architecture.md)

The **local room dashboard** shows where a camera last detected a person unambiguously, the local time of that observation, and whether fresh evidence currently supports one room. It shows each device's coverage separately. Caregivers can assign room and device names and choose the sources used in the pilot. It runs in a browser on the computer or through an authorized private connection from another device. [Dashboard setup](hub/#local-room-dashboard) · [Two-room pilot](docs/two-room-pilot.md)

From **Room overview**, open **Event timeline** to see events from all rooms together, newest first. Consecutive person notices from one camera appear together with a count and time range. **Show individual sightings** reveals each observation and available still. Filter by room or event type to find a detection, movement or lighting change. The local hub keeps a rolling 15-day archive of events and opted-in stills, subject to available space. A browser session survives refresh, and caregivers can enroll a passkey after unlocking with the viewer key. [Open the local event timeline](http://localhost:8765/#timeline) · [Sign-in and history guide](hub/#local-room-dashboard)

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

Start with two camera-free tests. Use the [M0 installer lab](android/m0test/) to test updates on each device, and measure whether the Portal can process three bundled image streams while serving a phone dashboard and writing a test archive. [Milestones and acceptance checks](docs/deployment-proposal.md#implementation-and-acceptance)

For the separate **two-room supervised pilot**, start with public fixtures. Check coverage of the usual chair, doorway and floor in ordinary lighting and with the lights off. Have an observer label where one consenting adult is, when they cross rooms, and when they leave camera coverage. Compare these labels with the display, including periods when the doorway appears in both views. The dashboard reports sightings. A reliable room-change event still needs validation. [Feature request and pilot scope](https://github.com/qayshp/AmbientGuardian/issues/1)

Run candidate events in the local dashboard before enabling notifications. Build visible stillness and possible floor-level posture as separate events. Qualify both with continuous usable evidence and test ordinary seated rest, movement behind furniture and intentional floor-level activities. Send a local **please check** notice only after measuring false alerts, missed events, delivery delay and recovery with the intended placement and lighting. Repeat the pilot with the internet disconnected and the home network intact. [Pilot roadmap and acceptance checks](docs/roadmap.md)

## Try it without a camera

On the tested Windows ARM64 machine with Python 3.12, run these commands from the repository root. Dependency installation needs network access. The bundled model and demonstration then run offline.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --only-binary=:all: -r hub/requirements.txt
.\.venv\Scripts\python -m hub.dashboard --demo
```

Open the local address printed by the hub and choose the private key file it lists. The two public-photo sources simulate a person appearing in either room, overlap, loss of coverage and recovery. Ctrl+C ends the demo. For the earlier per-camera diagnostic window, run `python -m hub.guardianhub --demo --window`. [Computer setup and longer soak](hub/) · [Android build, deploy, benchmark and rollback](android/)

The feasibility prerelease contains the original GuardianNode capture APK and GuardianHub Lab. The Android workflow builds the integrated GuardianClock prototype. [Feasibility prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) · [Android workflow](https://github.com/qayshp/AmbientGuardian/actions/workflows/android.yml)

Use the [deployment plan](docs/deployment-proposal.md) and [signed Android release design](docs/guardianclock-updates.md#release-contract) for the intended upgrade path. No production Home release channel is active.

## Test a change

The GuardianHub photo workflow runs the host suite on Linux and Windows. Its job summary shows HOG and NanoDet results for public photographs and synthetic variants. Experimental pose checks cover seated, standing and inconclusive examples. The Android workflow builds the debug applications and tests the Android implementation. The hosted jobs use public fixtures and generated images. [GuardianHub photo workflow](https://github.com/qayshp/AmbientGuardian/actions/workflows/guardianhub.yml) · [Android workflow](https://github.com/qayshp/AmbientGuardian/actions/workflows/android.yml)

With the host dependencies installed, run the same checks from the repository root.

```sh
python -m unittest discover -s tests -v
python tools/compare-scenes.py --markdown
python -m experiments.pose.models
python -m experiments.pose.regression --tiles
```

## Project records

| Record | Contents |
|---|---|
| [Project handoff](docs/handoff.md) | Current milestone, next tasks, known limits and how to resume without the chat |
| [Roadmap](docs/roadmap.md) | Deployment and monitoring validation in priority order |
| [Deployment plan](docs/deployment-proposal.md) and [release design](docs/guardianclock-updates.md) | Android hub, network and update decisions, migration and acceptance checks |
| [Architecture](docs/architecture.md) and [protocol](protocol/) | Component roles, transport, polling, stale frames, health and experimental activity |
| [Hardware](docs/hardware.md) and [device experiments](docs/device-experiments.md) | Verified devices, private-network topology, clock probes and release trials |
| [Experiment log](docs/experiments.md), [device benchmarks](docs/benchmarks.md) and [computer benchmarks](docs/host-benchmarks.md) | Reproducible tests, failures and timing boundaries |
| [Scene results](docs/semantic-tests.md) | Whole-body, seated, mobility-aid, occlusion and screen examples |
| [Privacy](docs/privacy.md) | Consent, credentials, data lifetime and stopping monitoring |
| [Research](docs/research.md) | Candidate releases, licensing, Portal native signal, capture, detection and pose alternatives |
