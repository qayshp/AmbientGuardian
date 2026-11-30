# AmbientGuardian

Giving old devices a new purpose in caring for people.

Local-first ambient awareness and assistive monitoring using repurposed Android devices and distributed computer vision. This private feasibility project investigates whether an orientation clock can also provide a useful visible-person signal.

**GuardianClock** is the orientation display. **GuardianNode** captures or analyzes a camera input. **GuardianHub** runs inference and aggregates observations. The initial deployment keeps the already-configured clock and runs reversible experiments alongside it.

The initial scope is visible people and sensor health. A negative detection in a usable image describes the detector's output for that image. Missing frames, failed inference and unavailable monitoring require an explicit unknown state. Care decisions and automatic emergency notifications are outside this prototype.

## Try it without a camera

On the tested Windows ARM64 machine with Python 3.12, run these commands from the repository root. Dependency installation needs network access. The bundled model and demonstration then run offline.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --only-binary=:all: -r hub/requirements.txt
.\.venv\Scripts\python -m hub.guardianhub --demo --window
```

One fixture source advances its sequence, the other freezes. The window differentiates a reported person, a fresh negative and unavailable monitoring. Close it to stop. For a bounded terminal demonstration use `python -m hub.guardianhub --demo --activity --count 5` with the same environment. [Computer setup and longer soak](hub/) · [Android build, deploy, benchmark and rollback](android/)

The [private feasibility prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) provides the two Android debug APKs installed on the test devices. GuardianNode provides the small capture service. GuardianHub Lab provides the native inference and fixture tools. The existing Day Clock installation serves as GuardianClock on both test devices.

![Actual GuardianHub fixture window showing a fresh detection and a stale source](hub/diagnostics-public.png)

## Current evidence

The Fire 7 and Portal Go both ran local NanoDet on CPU. The separate capture APK runs without a native inference dependency. In a 30-minute direct Wi-Fi test, the Portal ran GuardianHub on the Fire fixture and its own independent fixture while Day Clock stayed foreground. Against 900 two-second slots per source, it produced 875 fresh remote results and 899 fresh local results. The computer handled pairing and session control. Public photographs and annotated video show that the detector can find a seated reader, miss a much smaller stationary person, or fire on a screen-like picture. The caregiver deferred physical camera trials, so the real sensor path, camera coexistence and household coverage are still open. [Comparative results and role decisions](docs/benchmarks.md) · [First supervised test](docs/roadmap.md)

| Project record | Contents |
|---|---|
| [Research](docs/research.md) | Candidate releases, licensing, Portal native signal, capture, detection and pose alternatives |
| [Architecture](docs/architecture.md) and [protocol](protocol/) | Component roles, transport, polling, stale frames, health and experimental activity |
| [Hardware](docs/hardware.md) and [device experiments](docs/device-experiments.md) | Verified devices, private-network topology, clock probes and release trial |
| [Experiment log](docs/experiments.md) and [benchmark details](docs/host-benchmarks.md) | Reproducible tests, failures and timing boundaries |
| [Scene results](docs/semantic-tests.md) | Whole-body, seated, mobility-aid, occlusion and screen examples |
| [Privacy](docs/privacy.md) | Consent, credentials, data lifetime and stopping monitoring |
