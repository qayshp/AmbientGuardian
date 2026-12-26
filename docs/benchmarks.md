# Feasibility measurements and role decisions

The initial cross-device timing and sustained-load comparisons used public or synthetic inputs. Later [attended live trials](#live-capture-and-person-detection-at-a-two-second-cadence) measured the two Fires and Portal individually, then measured the Portal processing both Fire feeds. “Go” below means the evidence supports that particular experimental role. The household occupancy application still needs a supervised optical and semantic test.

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
| Fire → Portal directly over pinned Wi-Fi HTTPS, 30 min | 875 / 900 | 430 / 1,171 ms | 678 / 1,378 ms |
| Portal loopback → same Portal hub in the direct run, 30 min | 899 / 900 | 209 / 216 ms | 484 / 677 ms |
| Fire → computer relay → Portal, 30 min | 894 / 900 | 379 / 580 ms | 423 / 908 ms |
| Portal loopback → same Portal hub in the same run, 30 min | 900 / 900 | 208 / 214 ms | 446 / 678 ms |
| Fire → computer running GuardianHub, 29 min | 866 / 870 | 161 / 665 ms | 221 / 943 ms |
| Computer fixture → computer NanoDet, 30 min | 900 / 900 | 52 / 108 ms | 52 / 108 ms |

**Direct Wi-Fi.** The Fire and Portal exchanged frame data over an authenticated TLS connection on the private WLAN. The computer performed setup, timing control and telemetry only. Of the 900 cycles, one was skipped by the shared scheduler. Of 899 attempted remote pulls, 24 were unavailable and 875 yielded a fresh usable result (0.486 FPS). All 899 attempted local analyses were usable (0.499 FPS). Neither stream returned a stale or duplicate result. Remote request time was 113/855 ms p50/p95 and remote inference was 261/275 ms. The Portal received 34.73 MB of remote JPEG payload (18.84 KiB/s, excluding protocol overhead) and used 28.2% of one CPU core and 76.8 MiB sampled peak PSS. The Fire fixture publisher used 2.0% of a core and 22.3 MiB sampled peak PSS. Persistent household use would need a hub lifecycle independent of debug instrumentation. [Direct timings, counts and exact tested APKs](../android/direct-results.json)

**Computer relay.** The relayed dual-input Portal run had six unavailable remote pulls, zero stale or duplicate results, and zero skipped analysis slots. The Portal hub averaged 25.4% of one CPU core and reached 75.7 MiB sampled peak PSS. The Fire fixture publisher used 1.8% of one core and peaked at 20.2 MiB PSS, with the computer also reading it for much of the run. All Fire publisher CPU figures exclude sensor capture and JPEG encoding. Timing variation and concurrent consumers differed across these runs. The measurements do not isolate the cause of the direct route's additional unavailable pulls.

**Computer inference.** The separate Fire-to-computer test had one unavailable pull and three skipped slots. In a further two-node computer trial, the hub returned 20 fresh results each for the Fire walking photograph and the Portal cat photograph. [Host counters and stage timings](host-benchmarks.md)

Day Clock was resumed on each device at all 39 foreground probes during the relayed run. Portal returned the correct displayed weekday, date, minute and AM/PM at all 30 text probes. Fire returned 18 correct reads and 12 unavailable accessibility trees. During a 1,238-second subwindow, the clocks' own rendering histograms had p50/p95 frame times of 17/26 ms on Fire and 17/21 ms on Portal. These measurements cover the existing clock under fixture load. A later short Fire test verified foreground coexistence with its physical front camera. Long-run camera-plus-clock performance remains open. [Device measurements](device-experiments.md)

Under direct Wi-Fi load both clocks were again resumed on every foreground sample (40/40 each), with zero observed clock or lab process-ID changes. The Portal's displayed date/time fields matched on 30/30 reads. A single retry recovered seven Fire accessibility reads, for 29/30 readable and correct. The clocks' render times were 18/26 ms on Fire and 17/20 ms on Portal (p50/p95). The highest measured Portal CPU-sensor temperature was 71.9 °C, with thermal status 0 at all 40 samples. The Fire battery stayed at 33–34 °C. Its CPU temperature was unavailable through ordinary ADB. Actual input response and battery endurance need different measurements.

## Attended Fire camera to computer

Two short sessions used the physical 640 × 480 front camera alongside Day Clock. The private tunnel carried authenticated snapshots to the computer, which ran NanoDet. In the first session all 30 scheduled snapshots were fresh and seven yielded a positive result. The volunteer moved out of view at an unmarked moment. Those counts alone cannot establish entry or exit accuracy.

In the repeat, the volunteer reported standing in front of the device and was asked to remain there for all 30 seconds. All 15 distinct, fresh captures produced a positive, beginning with the first. The node reported 14.7 YUV callbacks/s and 0.98 encoded JPEGs/s. The hub sampled at 0.5 Hz. Request-to-result processing was 137/166 ms p50/p95, inference alone 37/80 ms, and the age upper bound from image delivery was 814/1,200 ms. This timing basis excludes sensor buffering. No image was stored or displayed for inspection. Physical framing, optical mirroring, seated coverage and an independently confirmed empty-room interval remain open.

## Attended Portal camera to computer

Two short trials used the same Portal Go, capture APK, ordinary camera permission, private connection and computer-side NanoDet backend. The visible activity changed between trials. The volunteer explicitly confirmed readiness for the second trial.

| Portal display during sampling | Duration | Fresh / scheduled | Person detections |
|---|---:|---:|---|
| Existing Day Clock | 30 s | 0 / 15 | Unknown on all 15 polls. GuardianNode reported Android camera error 3. |
| GuardianNode caregiver activity | 20 s | 10 / 10 | Positive on all 10 distinct frames, starting with the first. |

With GuardianNode visible, its physical front camera 0 delivered 640 × 480 output. The app reported 28.7 YUV callbacks/s and 0.99 JPEGs/s. At 0.5 hub polls/s, request-to-result processing was 96/136 ms, inference alone was 31/35 ms, and the sensor-to-result age upper bound was 440/1,230 ms (p50/p95). For ten results the nearest-rank p95 is the largest sample. The Portal reported a real-time sensor timebase. Earlier Fire live timings started at image delivery, so their age bounds are not directly comparable.

Device metadata confirmed that the stock AI service could hold camera 1 concurrently with GuardianNode holding camera 0. These trials support supervised camera use with the caregiver activity visible. A subsequent GuardianClock prototype combined an orientation clock and the capture service in one app and sustained fresh frames through a real minute change. [Integrated Portal trial](experiments.md#december-1-2026) Background operation with a different firmware or app configuration and empty-room performance remain unverified. [Device evidence](device-experiments.md#attended-portal-go-camera-check)

## Role decisions

| Device / role | Decision and boundary |
|---|---|
| Fire, local GuardianHub Lab inference | Both Fires completed a two-second local benchmark on public images. With live capture and GuardianClock visible, they completed 30 attempts each and returned 23 and 22 results within the two-second age limit. Check scheduling around new frame publication to see how much of the remaining budget it recovers. [Live comparison](#live-capture-and-person-detection-at-a-two-second-cadence) |
| Fire, capture | Both Fires displayed the whole delivered 640 × 480 frame and continued capture when returning to the GuardianClock face. The three-device 30-minute run verified clock and frame continuity. Verify chair, doorway and floor coverage at the intended mounting and lighting before interpreting room activity. [Full-frame checks](experiments.md#guardianclock-on-both-fire-7-tablets) · [Three-device run](experiments.md#three-device-guardianclock-30-minute-run) |
| Portal, local GuardianHub Lab inference | The Portal analyzed its own live front-camera feed with GuardianClock visible and returned 30/30 fresh results at a two-second cadence. Stock Meta presence logs are a separate experimental signal whose meaning and freshness need a labeled transition test. [Live comparison](#live-capture-and-person-detection-at-a-two-second-cadence) |
| Portal, GuardianHub for both Fires | The one-minute live relay test returned 30/30 fresh results per Fire. The Portal's own app camera was off. The earlier dual-stream relay fixture run missed polls. The direct Wi-Fi test used fixtures and a computer for setup. Verify longer live runs and operation with the internet disconnected before relying on this path. [Live comparison](#live-capture-and-person-detection-at-a-two-second-cadence) |
| Portal, own camera plus Fire | A 30-minute trial exercised two fixture inputs, one local and one carried directly over private Wi-Fi from a Fire. The Portal has also processed its own live feed and two live Fire feeds in separate runs. Its own live input alongside either live Fire input still needs testing. |
| Conventional computer, GuardianHub | **Go as a reference and fallback.** Runs both CPU backends, per-source freshness/health, timeouts and local diagnostics. It is on the same physical LAN, with the Fire tunnel identified separately. No cloud inference. |
| GuardianClock on Fire 7 and Portal Go | Both Fires and the Portal displayed every minute during a simultaneous 30-minute live test. Each supplied a new frame within the two-second age bound in all 180 fixed ten-second intervals. Individual polls sometimes failed or exceeded the age bound. Day Clock 5.02 remains installed. [Clock checks, frame timing and gaps](experiments.md#three-device-guardianclock-30-minute-run) |
| Hybrid and coarse activity | **Go for experimental scheduling and detector transitions.** Local luminance sampling plus periodic semantic checks is implemented. A 12-second fixture trial transferred half the JPEG payload of fixed 2 Hz while retaining startup and quiet checks. Human immobility, posture and emergencies are unvalidated. |
| Unattended occupancy or safety decisions | **No-go.** Both models missed an annotated stationary seated person in the public video. NanoDet also fired on a depicted person in an otherwise empty synthetic scene. There is no validated mapping from these predictions to physical occupancy, falls or medical state. |

## Traffic between clocks and the computer

**December 25, 2026 · source `3eac2d6`, pilot `56902a0`.** A clock detects motion and light changes locally. [The frame response](../android/shared/java/com/qayshp/ambientguardian/transport/FrameSource.java) carries these events alongside a JPEG. [Dashboard](../hub/dashboard.py) schedules one poll every two seconds per enabled source. [The computer](../hub/core.py) still needs a current image for person detection during quiet periods. Slow workers, retry delays and expired frames reduce useful results. Requesting an optional matching event still can add a separate transfer. Disabling retained stills alone does not eliminate ordinary frame traffic.

The 12-second public [fixture](../tools/hybrid-fixture.py) reproduced the [original comparison](experiments.md) on Windows. Periodic polling at 0.5 Hz transferred 198,540 JPEG bytes, hybrid polling transferred 397,080 and fixed 2 Hz transferred 794,160. Hybrid saved half against the fastest baseline **and doubled the payload against the pilot cadence**. It is a scheduling experiment. None of these numbers measures the household network.

For an authorized trial, compare deltas in received and sent bytes per paired peer over the same monotonic interval as [settled sample checks](coverage.md#source-interruptions). Verify the expected route and other traffic before attributing totals. Reject counter resets. Keep only aggregates. A five-minute pilot comparison found that very low throughput could coincide with many late or missed samples. Per-peer counters include non-image traffic and cannot measure Wi-Fi airtime, link retries, other clients or total Internet use. Keep addresses, identifiers, peer inventories, logs and household measurements private.

Estimate routine JPEG bytes as the sum of mean bytes per source times the number of scheduled polls. At two seconds there are 16,200 slots per source in an ordinary nine-hour night. Stored event sizes can be biased toward movement and brighter scenes. Compare event-only traffic by including **all** status messages, acknowledgements, retries and optional stills. Count usable samples, missed detections of stationary people, late events and gaps alongside bytes.

**Proposed comparison.** Test the [on-device detector](#live-capture-and-person-detection-at-a-two-second-cadence) on new frames, starting with the Portal. Send fresh status, explicit unknowns and signal changes. Fetch only opted-in event evidence. Continue local person checks during stillness and after startup. Test an already seated person, darkness, link loss, restart and Stop before considering deployment. On the Fires compare processing at frame arrival with the existing poll before choosing offload. A slower image poll alone can outlive the [six-second evidence lease and short journal](../android/README.md#local-scene-events-during-capture). A metadata-only path requires its own authenticated freshness and loss handling.

## Reproduce

Use the [Android build and measurement commands](../android/), [computer setup/soak commands](../hub/), and [device clock and Portal signal procedures](device-experiments.md). For the 12-second hybrid comparison, run `python tools/hybrid-fixture.py` in the host environment. For a longer offline run, use `python -m hub.bench --backend nanodet --seconds 28800 --checkpoint runs/overnight-nanodet.json`. Reuse that command to resume cumulative active time. Only an uninterrupted segment establishes continuous uptime. [CPU and throughput methodology](host-benchmarks.md)

## Person detection with GuardianClock visible

December 1, 2026. [Fixture record](https://github.com/qayshp/AmbientGuardian/commit/35b482a) · [Live record](https://github.com/qayshp/AmbientGuardian/commit/c6daff5). These commits document measurements. Use the APK digest and trial setup below when comparing builds. For new runs [set the age limit explicitly](../android/README.md#camera-free-cpu-measurements).

Each of the three devices ran the same GuardianHub Lab APK (SHA-256 `35944474bf3c4445d05267d4693195b6684d09a97a6780c791dbdc2d98ca4b29`) with one OpenCV CPU thread and the same bundled NanoDet-Plus 416 model. GuardianClock showed its clock face throughout. This public-input run kept the cameras off. Each inference decoded and analyzed the bundled 512 × 341 walking-person JPEG. The lab used a two-second result age bound.

| Device | Usable results at one check every 2 seconds | Processing p50 / p95 | Usable results at one check every second | Processing p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| First Fire | 38 / 38 | 1,138 / 1,189 ms | 30 / 60 | 1,139 / 1,182 ms |
| Second Fire | 38 / 38 | 1,143 / 1,173 ms | 30 / 60 | 1,137 / 1,173 ms |
| Portal Go | 38 / 38 | 242 / 247 ms | 60 / 60 | 237 / 240 ms |

The two-second runs lasted 75 seconds. The one-second runs lasted 60 seconds. Each Fire spent about 58% of one CPU core at both settings and skipped 30 scheduled checks at the faster setting. The Portal spent 12.5% of one core at the two-second cadence and 24.7% at one second. All three detected the person in 6/6 separate evaluations of the public upright control and correctly returned no person in 6/6 evaluations of the cat control. These are repeated runs on three images. [Fixture provenance](../tests/fixtures/)

In a separate 60-second check at a 1.5-second cadence, each Fire completed 40/40 checks. Processing p50/p95 was 1,132/1,160 ms on the first Fire and 1,128/1,143 ms on the second. The lab used 76.4% and 76.3% of one core respectively. This leaves less headroom than the two-second cadence for JPEG capture and other work.

### Portal processing both Fire inputs

Both Fire tablets served the same walking-person JPEG every 500 ms over separate authenticated snapshot streams. The existing encrypted ADB relay forwarded both streams through the computer. The Portal did all decoding and inference sequentially in its Android lab while its clock face was visible.

| Target cadence per Fire | Fresh results per Fire | End-to-end age p50 / p95, first Fire | End-to-end age p50 / p95, second Fire | Portal lab CPU, percent of one core |
| --- | ---: | ---: | ---: | ---: |
| Every 2 seconds for 75 seconds | 34 / 38 | 802 / 1,502 ms | 846 / 1,949 ms | 25.7% |
| Every second for 60 seconds | 38 / 60 nominal slots | 840 / 1,524 ms | 637 / 1,801 ms | 35.0% |

All accepted results detected the walking person. The two-second test skipped four nominal slots per source and recorded no failed or stale pulls. At one second, each stream had one failed pull. The lab's skip counter also counts overdue slots after its final iteration, so the counter and failed pulls need not sum to the nominal denominator. The age includes fixture publication, transport, decoding and inference. At the two-second cadence, p95 request time alone was 1,063 ms on the first leg and 1,457 ms on the second. Sequential requests let delays on one leg postpone the other.

Local inference on each Fire made more scheduled two-second checks than this two-stream relay. The Portal had the lower model processing latency. The next routing experiment should use a deadline and a one-frame limit per source, then measure whether independent requests or the direct Wi-Fi transport improve offload reliability. Automatic selection should consider usable results on deadline and clock responsiveness. Model load is one input. A paired Portal should also have capacity at the chosen cadence before the Fire offloads. Report unknown if the local and paired paths are unavailable.

### Live capture and person detection at a two-second cadence

An attended trial ran each front camera and the same one-thread NanoDet lab on its own device for 60 seconds, with the GuardianClock face visible. The local lab used the camera service's authenticated loopback endpoint. The two Fires continued publishing from the same camera sessions for the following Portal offload phase. Their local labs had stopped by then. The Portal ran the two-input lab with its own GuardianClock camera released.

Each source had 30 nominal checks at a two-second cadence. A result counted as usable if it was fresh and could report presence or absence. The limit was two seconds of conservative age at the end of analysis, including the full request and processing time. Fire's age starts at Android image delivery. Portal's age starts at the sensor.

| Local device | Usable / 30 | Stale | Request plus processing p50 / p95 | Result age bound p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| First Fire | 23 | 7 | 1,180 / 1,243 ms | 1,791 / 2,238 ms |
| Second Fire | 22 | 8 | 1,194 / 1,275 ms | 1,796 / 2,138 ms |
| Portal Go | 30 | 0 | 285 / 299 ms | 582 / 706 ms |

All 30 local inference attempts completed on each device, with zero transport failures, repeated frames or skipped slots. Sampled YUV rates were about 15 fps on the Fires and 29.6 fps on the Portal. The Fire camera services publish about one JPEG per second, leaving some images close to a second old by the time the lab fetches them. Median local requests took 40–43 ms on the Fires. These polls had no network transfer. The Fire lab processes each used about 60% of one core and the Portal lab used 14.5%.

| Live input processed by Portal | Usable / 30 | Request plus processing p50 / p95 | Result age bound p50 / p95 |
| --- | ---: | ---: | ---: |
| First Fire | 30 | 460 / 850 ms | 1,175 / 1,757 ms |
| Second Fire | 30 | 392 / 721 ms | 1,120 / 1,581 ms |

The host relayed both encrypted ADB connections. The Portal independently authenticated both Fire endpoints and processed the streams sequentially at the same two-second target for one minute. It recorded zero stale results, duplicates, transport failures or skipped slots, and its lab used 27.8% of one CPU core. The Portal's camera was off for this phase. Each screen showed a minute change during offload. The visible time matched all 6 checks on each Fire and all 5 checks on Portal. Sequential polling missed some slots in the earlier public-fixture trial, so this one-minute pass demonstrates feasibility under the measured connection conditions. All analysis ran on the devices and the trial saved only aggregate measurements.

NanoDet processing plus request time was about 0.4–0.5 seconds median per Fire feed on the Portal. On the Fires it was about 1.2 seconds. The latest JPEG sometimes spent enough time waiting before a local poll that the result exceeded two seconds. A local analyser that starts on new frame publication, or samples around the next expected publication, could recover part of that budget. Verify the effect before using the measured local miss rate as a hardware cutoff.

The scenes were unlabelled. During offload the detector flagged a person in 29/30 first Fire results and 13/30 second Fire results. The local first Fire flagged 10/23, the Portal's own camera flagged 0/30, and the second Fire's local logger omitted its count. These phases used different live frames without an independent presence label, so the counts cannot measure accuracy or compare model agreement. Camera permissions were restored afterward. The Fires returned to Day Clock, and the Portal returned to GuardianClock with its original automatic framing and stock camera client. Both clock apps remain installed.
