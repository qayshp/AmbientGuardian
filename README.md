# AmbientGuardian

Giving old devices a new purpose in caring for people.

Local-first ambient awareness and assistive monitoring using repurposed Android devices and distributed computer vision. This private feasibility project investigates whether an orientation clock can also provide a useful visible-person signal.

**GuardianClock** is the orientation display. The integrated Android prototype shows the local time, weekday, full date and time of day. Its caregiver view can start the front camera, show the entire delivered frame, and return to the clock during capture. It installs alongside the existing Day Clock. **GuardianNode** supplies capture; **GuardianHub** runs person detection and reports freshness. [Build and try GuardianClock](android/#guardianclock-prototype)

The initial scope is visible people and sensor health. A negative detection in a usable image describes the detector's output for that image. Missing frames, failed inference and unavailable monitoring require an explicit unknown state. Care decisions and automatic emergency notifications are outside this prototype.

## Try it without a camera

On the tested Windows ARM64 machine with Python 3.12, run these commands from the repository root. Dependency installation needs network access. The bundled model and demonstration then run offline.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --only-binary=:all: -r hub/requirements.txt
.\.venv\Scripts\python -m hub.guardianhub --demo --window
```

One fixture source advances its sequence, the other freezes. The window differentiates a reported person, a fresh negative and unavailable monitoring. Close it to stop. For a bounded terminal demonstration use `python -m hub.guardianhub --demo --activity --count 5` with the same environment. [Computer setup and longer soak](hub/) · [Android build, deploy, benchmark and rollback](android/)

The [private feasibility prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) provides the two Android debug APKs installed on the test devices. GuardianNode provides the small capture service. GuardianHub Lab provides the native inference and fixture tools. Day Clock 5.02 provided the clock display for those tests. The integrated GuardianClock prototype is available from the Android workflow and source.

![Actual GuardianHub fixture window showing a fresh detection and a stale source](hub/diagnostics-public.png)

## Test a change

The [GuardianHub photo workflow](https://github.com/qayshp/AmbientGuardian/actions/workflows/guardianhub.yml) runs the host suite on Linux and Windows. Its job summary shows HOG and NanoDet results for the public photographs and synthetic variants. Experimental pose checks cover seated, standing and inconclusive examples. The [Android workflow](https://github.com/qayshp/AmbientGuardian/actions/workflows/android.yml) builds the debug applications and tests the Android implementation. The hosted jobs use public fixtures and generated images. [Supervised field-test plan](docs/roadmap.md)

With the host dependencies installed, run the same checks from the repository root.

```sh
python -m unittest discover -s tests -v
python tools/compare-scenes.py --markdown
python -m experiments.pose.models
python -m experiments.pose.regression --tiles
```

## Current evidence

The **Fire 7 front camera ran alongside Day Clock in two brief attended trials**. In the 30-second repeat, the volunteer was asked to remain standing in place. GuardianHub received fresh 640 × 480 frames on all 15 polls, and NanoDet reported a person on every frame, including the first.

The first trial yielded 30 fresh results, with 23 negatives and seven positives. Its first five were negative while the volunteer reported standing in view. The volunteer reported stepping out at the operator’s cue. There is no frame-level timestamp for the exit. No one inspected an image in either Fire trial. The next supervised check will establish the Fire's framing, especially chair and floor coverage. Empty-room behavior and long-duration Fire camera operation remain unverified. [Supervised framing check](docs/roadmap.md)

The **Portal Go delivered 10 distinct fresh frames in 10 polls** during a 20-second attended test with GuardianNode's caregiver activity in the foreground. After the volunteer confirmed readiness, the private computer's NanoDet reported a person on every frame, including the first. GuardianNode used camera 0 while the Portal's stock AI client was active on camera 1. In the earlier test alongside Day Clock, Android reported the camera disabled and all 15 polls were unavailable. The cause of that difference is unresolved. Capture ended and Day Clock was restored. The integrated GuardianClock prototype uses a single foreground activity for the clock and camera preview. [Portal experiment](docs/roadmap.md#portal-clock-and-camera-coexistence) · [Device experiments](docs/device-experiments.md)

Both devices ran local NanoDet on CPU. In a 30-minute direct Wi-Fi test with public photographs, the Portal ran GuardianHub on the Fire fixture and its own independent fixture while Day Clock stayed foreground. Out of 900 two-second slots per source, it produced 875 fresh remote results and 899 fresh local results. The computer handled pairing and session control. Public photos and annotated video also show that NanoDet can find a seated reader, miss a much smaller stationary person, and detect a pictured person on a simulated screen. [Comparative results and role decisions](docs/benchmarks.md)

| Project record | Contents |
|---|---|
| [Research](docs/research.md) | Candidate releases, licensing, Portal native signal, capture, detection and pose alternatives |
| [Architecture](docs/architecture.md) and [protocol](protocol/) | Component roles, transport, polling, stale frames, health and experimental activity |
| [Hardware](docs/hardware.md) and [device experiments](docs/device-experiments.md) | Verified devices, private-network topology, clock probes and release trial |
| [Experiment log](docs/experiments.md) and [benchmark details](docs/host-benchmarks.md) | Reproducible tests, failures and timing boundaries |
| [Scene results](docs/semantic-tests.md) | Whole-body, seated, mobility-aid, occlusion and screen examples |
| [Privacy](docs/privacy.md) | Consent, credentials, data lifetime and stopping monitoring |
