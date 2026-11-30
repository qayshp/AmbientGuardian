# Feasibility measurements and role decisions

All image benchmarks in this investigation used public photographs, public annotated video, or an artificial test signal. The rooms were not imaged. “Go” below means the evidence supports that particular experimental role. The household occupancy application still needs a supervised optical and semantic test.

## Short CPU comparison

Each physical Android device decoded the exact same 512 × 341 `walk.jpg`, independently reprocessed it every two seconds with the same bundled NanoDet weights, and kept its existing clock. Six results in twelve seconds per device. One OpenCV CPU thread. Each p95 in this short run is the slowest sample. PSS is sampled proportional memory; the detector process runs separately from Day Clock.

| Device | Init | Processing p50 / p95 | Inference only p50 / p95 | CPU, one core = 100% | Sampled peak PSS | Effective FPS |
|---|---:|---:|---:|---:|---:|---:|
| Fire KFMUWI, ARM32 | 702 ms | 1,132 / 1,365 ms | 1,076 / 1,128 ms | 60.9% | 67.5 MiB | 0.500 |
| Portal Go, ARM64 | 210 ms | 241 / 244 ms | 213 / 215 ms | 12.7% | 71.9 MiB | 0.500 |

Both classified the walking photo as positive. NanoDet’s strongest person box was visually verified to surround the pedestrian. HOG’s positive on the wide-angle walk was a box on the building. All three platforms can run a detector; their result quality still depends on what fits in the frame. See the [decoded box audit and annotated-video replay](host-benchmarks.md), [short Android stage distributions](../android/fixture-results.json), and [public scene cases](semantic-tests.md).

## Role decisions

| Device / role | Decision and boundary |
|---|---|
| Fire, local GuardianNode CPU inference | **Go for slow local inference on public-frame input.** The short run met the 0.5 FPS target. The CPU cost and limited RAM favor trying offload first when the Fire also captures and runs the clock. That combined physical workload is untested. |
| Fire, capture-only GuardianNode | **Go for an attended camera trial.** The separate ARM32-compatible node has no native model dependency. Real sensor capture, 30-minute camera stability, mount rotation, chair/floor coverage and clock coexistence with the open camera remain untested. |
| Portal, local GuardianNode inference | **Go for local computation.** Short CPU inference had appreciable headroom. Its stock presence logs are a separate experimental signal. No controlled occupancy transition establishes their meaning or freshness in this installation. |
| Portal, GuardianHub for Fire | **Go for a distributed fixture workload.** A real Fire process produced JPEGs; Portal performed the model inference. Clock and route evidence must be read alongside results. The Fire sensor was not the source. |
| Portal, own camera plus Fire | **Two-input computation is testable; actual two-camera monitoring is unverified.** Local and remote sources have independent state. The Portal's stock AI already holds camera ID 1, and access to advertised front camera ID 0 alongside that service has not been tried. |
| Conventional computer, GuardianHub | **Go as a reference and fallback.** Runs both CPU backends, per-source freshness/health, timeouts and local diagnostics. It is on the same physical LAN, with the Fire tunnel identified separately. No cloud inference. |
| GuardianClock on either device | **Useful as installed.** Keep Day Clock 5.02. Clock-only natural-minute checks and offline time-change tests passed. Physical caregiver legibility, touch latency and long-term operation with a live sensor require separate observations. |
| Hybrid and coarse activity | **Go for experimental scheduling and detector transitions.** Local luminance sampling plus periodic semantic checks is implemented. A 12-second fixture trial transferred half the JPEG payload of fixed 2 Hz while retaining startup and quiet checks. Human immobility, posture and emergencies are unvalidated. |
| Unattended occupancy or safety decisions | **No-go.** Both models missed an annotated stationary seated person in the public video. NanoDet also fired on a depicted person in an otherwise empty synthetic scene. There is no validated mapping from these predictions to physical occupancy, falls or medical state. |

## Reproduce

Use the [Android build and measurement commands](../android/), [computer setup/soak commands](../hub/), and [device clock and Portal signal procedures](device-experiments.md). For the 12-second hybrid comparison, run `python tools/hybrid-fixture.py` in the host environment. For a longer offline run, use `python -m hub.bench --backend nanodet --seconds 28800 --checkpoint runs/overnight-nanodet.json`. Reuse that command to resume cumulative active time. Only an uninterrupted segment establishes continuous uptime. [CPU and throughput methodology](host-benchmarks.md)
