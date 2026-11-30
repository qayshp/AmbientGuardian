# Feasibility measurements and role decisions

All image benchmarks in this investigation used public photographs, public annotated video, or an artificial test signal. The rooms were not imaged. “Go” below means the evidence supports that particular experimental role. The household occupancy application still needs a supervised optical and semantic test.

## Short CPU comparison

Each physical Android device decoded the exact same 512 × 341 `walk.jpg`, independently reprocessed it every two seconds with the same bundled NanoDet weights, and kept its existing clock. Six results in twelve seconds per device. One OpenCV CPU thread. Each p95 in this short run is the slowest sample. PSS is sampled proportional memory; the detector process runs separately from Day Clock.

| Device | Init | Processing p50 / p95 | Inference only p50 / p95 | CPU, one core = 100% | Sampled peak PSS | Effective FPS |
|---|---:|---:|---:|---:|---:|---:|
| Fire KFMUWI, ARM32 | 702 ms | 1,132 / 1,365 ms | 1,076 / 1,128 ms | 60.9% | 67.5 MiB | 0.500 |
| Portal Go, ARM64 | 210 ms | 241 / 244 ms | 213 / 215 ms | 12.7% | 71.9 MiB | 0.500 |

Both Android runs classified the walking photo as positive. In the computer-side box audit with the same weights, NanoDet’s strongest person box surrounded the pedestrian. HOG’s positive on the wide-angle walk was a box on the building. See the [decoded box audit and annotated-video replay](host-benchmarks.md), [short Android stage distributions](../android/fixture-results.json), and [public scene cases](semantic-tests.md).

## Capture-path stages without opening a camera

Android ImageWriter and ImageReader supplied a 640 × 480 synthetic color pattern to the same conversion and JPEG/EXIF code the camera service uses. Both devices passed checks for all four right-angle rotations and unmirrored corner positions. Each measured distribution used 40 frames after four warmups. Fire delivered planar chroma with pixel stride 1. Portal delivered interleaved chroma views with pixel stride 2. Each produced a 54,099-byte JPEG. Padded and cropped synthetic inputs also passed. OpenCV 4.12 advertised only CPU for its DNN backend on both devices.

| Device | YUV to NV21 p50 / p95 | JPEG and orientation metadata p50 / p95 |
|---|---:|---:|
| Fire, final lab APK | 19.26 / 21.09 ms | 9.14 / 10.56 ms |
| Portal, final lab APK | 2.68 / 2.99 ms | 2.43 / 2.71 ms |

These stages exclude the sensor, ISP, camera service scheduling and exposure. A mount's actual field of view and the camera driver's mirror convention still require an attended optical check. [Reproduce the encoder test](../android/)

## Sustained fixture results

The Fire published a JPEG every half second. Each hub targeted one analysis per source every two seconds. Skipped source sequence numbers are expected when the producer is faster than the consumer. Unavailable pulls, stale results and missed analysis slots are counted separately. Processing includes the request, decode, preprocessing and inference. The age bound adds the frame's age at the producer using local elapsed clocks.

| Data path and measured duration | Fresh results / scheduled slots | Processing p50 / p95 | Fixture-to-result age upper bound p50 / p95 |
|---|---:|---:|---:|
| Fire → computer relay → Portal, 30 min | 894 / 900 | 379 / 580 ms | 423 / 908 ms |
| Portal loopback → same Portal hub in the same run, 30 min | 900 / 900 | 208 / 214 ms | 446 / 678 ms |
| Fire → computer running GuardianHub, 29 min | 866 / 870 | 161 / 665 ms | 221 / 943 ms |
| Computer fixture → computer NanoDet, 30 min | 900 / 900 | 52 / 108 ms | 52 / 108 ms |

The dual-input Portal run had six unavailable remote pulls, zero stale or duplicate results, and zero skipped analysis slots. The Portal hub averaged 25.4% of one CPU core and reached 75.7 MiB sampled peak PSS. The Fire fixture publisher used 1.8% of one core and peaked at 20.2 MiB PSS, with the computer also reading it for much of the run. Those Fire values exclude sensor capture and JPEG encoding. The separate Fire-to-computer test had one unavailable pull and three skipped slots. In a further two-node computer trial, the hub returned 20 fresh results each for the Fire walking photograph and the Portal cat photograph. [Host counters and stage timings](host-benchmarks.md)

Day Clock was resumed on each device at all 39 foreground probes during the relayed run. Portal returned the correct displayed weekday, date, minute and AM/PM at all 30 text probes. Fire returned 18 correct reads and 12 unavailable accessibility trees. During a 1,238-second subwindow, the clocks' own rendering histograms had p50/p95 frame times of 17/26 ms on Fire and 17/21 ms on Portal. These measurements cover the existing clock under fixture load. Physical camera-plus-clock performance remains open. [Device measurements](device-experiments.md)

## Role decisions

| Device / role | Decision and boundary |
|---|---|
| Fire, local GuardianNode CPU inference | **Go for slow local inference on public-frame input.** The short run met the 0.5 FPS target. The CPU cost and limited RAM favor trying offload first when the Fire also captures and runs the clock. That combined physical workload is untested. |
| Fire, capture-only GuardianNode | **Go for an attended camera trial.** The separate ARM32-compatible node has no native model dependency. Real sensor capture, 30-minute camera stability, mount rotation, chair/floor coverage and clock coexistence with the open camera remain untested. |
| Portal, local GuardianNode inference | **Go for local computation.** Short CPU inference had appreciable headroom. Its stock presence logs are a separate experimental signal. No controlled occupancy transition establishes their meaning or freshness in this installation. |
| Portal, GuardianHub for Fire | **Go for a distributed fixture workload.** A real Fire process produced JPEGs; Portal performed the model inference. Clock and route evidence must be read alongside results. The Fire sensor was not the source. |
| Portal, own camera plus Fire | **Go for two-input computation at 0.5 FPS per source.** A 30-minute run exercised separate local and remote sources. Actual two-camera monitoring is unverified. The Portal's stock AI already holds camera ID 1, and access to advertised front camera ID 0 alongside that service has not been tried. |
| Conventional computer, GuardianHub | **Go as a reference and fallback.** Runs both CPU backends, per-source freshness/health, timeouts and local diagnostics. It is on the same physical LAN, with the Fire tunnel identified separately. No cloud inference. |
| GuardianClock on either device | **Useful as installed.** Keep Day Clock 5.02. Clock-only natural-minute checks and offline time-change tests passed. Physical caregiver legibility, touch latency and long-term operation with a live sensor require separate observations. |
| Hybrid and coarse activity | **Go for experimental scheduling and detector transitions.** Local luminance sampling plus periodic semantic checks is implemented. A 12-second fixture trial transferred half the JPEG payload of fixed 2 Hz while retaining startup and quiet checks. Human immobility, posture and emergencies are unvalidated. |
| Unattended occupancy or safety decisions | **No-go.** Both models missed an annotated stationary seated person in the public video. NanoDet also fired on a depicted person in an otherwise empty synthetic scene. There is no validated mapping from these predictions to physical occupancy, falls or medical state. |

## Reproduce

Use the [Android build and measurement commands](../android/), [computer setup/soak commands](../hub/), and [device clock and Portal signal procedures](device-experiments.md). For the 12-second hybrid comparison, run `python tools/hybrid-fixture.py` in the host environment. For a longer offline run, use `python -m hub.bench --backend nanodet --seconds 28800 --checkpoint runs/overnight-nanodet.json`. Reuse that command to resume cumulative active time. Only an uninterrupted segment establishes continuous uptime. [CPU and throughput methodology](host-benchmarks.md)
