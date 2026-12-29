# Conventional GuardianHub and source diagnostics

The host was a Snapdragon X Plus X1P-64-100 computer with ten logical processors, approximately 15.6 GiB RAM and Windows 11 Home build 26300. Python 3.12.10 and OpenCV 5.1.0 ran natively as ARM64. After a real NanoDet inference, getNumThreads returned 1, useOpenCL returned false, and getAvailableTargets(DNN_BACKEND_OPENCV) returned only 0 (DNN_TARGET_CPU). The build lists NEON as its CPU baseline. The graph emitted an OpenCV warning that its new graph engine does not support explicit target selection. Its graph dump did not expose per-layer target labels. No accelerator result is claimed. An AC-connected spot check during the experiments reported 80% battery. No CPU temperature sensor appeared through psutil or the tested ACPI interface.

## Workload and measurement

The cross-device fixture is the exact 39,696-byte 512 × 341 walk.jpg. HOG runs on grayscale with an 8 × 8 stride, 8 × 8 padding, pyramid factor 1.05, grouping threshold 2 and no mean-shift. The host checks for near-uniform input before inference. NanoDet uses a 416 × 416 letterboxed input and threshold 0.35. Model initialization covers detector construction after importing the Python/OpenCV runtime. Functional behavior on seated people, occlusion and an empty walker is documented separately. [Fixture provenance](../tests/fixtures/), [semantic tests](semantic-tests.md)

The HOG Boolean on this timing fixture is a coincidental positive. The actual person is about 12 × 26 pixels near the lower left. HOG's only box lies across trees and architecture in the center. NanoDet places its strongest person box around the person. The public GUI demo uses a separate larger crop where both detectors localize the pedestrian. Run `python tests/audit_localization.py` to inspect the strongest public-scene boxes without exposing any camera images. The audit reuses the deployed preprocessing, decodes the pinned graph's regression heads, and maps the best person candidate to original image coordinates before NMS. Below-threshold candidates do not count as detections. [OpenCV Zoo regression decoding](https://github.com/opencv/opencv_zoo/blob/main/models/object_detection_nanodet/nanodet.py)

![Model boxes on two public fixture photographs](public-localization.png)

The seated reader's newspaper also depicts a person. In the unmodified 512 × 386 photo, the winning NanoDet box spans (90,55) to (478,353), covering the reader and chair. Masking the printed portrait with gray produced a score of 0.440. Masking the newspaper quadrilateral gave 0.547, compared with 0.430 for the unmodified file. Both remain above the 0.35 threshold. The upper-body-occluded fixture produces 0.409 with a box at (49,91) to (321,307), across visible legs and the newspaper area. The output persists without the printed face in the two controlled masking tests. Bounding boxes alone cannot establish exactly which pixels drove any individual prediction. The synthetic screen-in-room image places its strongest NanoDet candidate inside the inset, at 0.327, below threshold.

In the same unoccupied background, increasing the inset of the seated person from 200 × 150 to 320 × 240 with the upper-left corner fixed at (40,45) raised the NanoDet person score to 0.658. This is a concrete false indication of *physical occupancy* despite a correct detection of a depicted person. A camera aimed at a television needs a placement/zone and real-scene test. The experiment used a synthetic inset and did not measure television refresh, brightness or motion artifacts.

The loopback fixture source answers an authenticated request by issuing a new synthetic sequence and timestamp for an in-memory JPEG. No sensor, Android encoder, LAN or tunnel is in this path. The client makes one request at a time every two seconds and submits every fresh frame to the model. Request time includes local socket transfer, fixture server scheduling and reading the body. Processing is hub request start to finished result. The synthetic fixture age bound includes the full round trip and processing. The fixture server and its hub share a process. CPU includes both. CPU percentage uses one logical core as 100%. RSS is sampled after each request. The throughput is JPEG payload alone, excluding all headers and tunnel overhead. Percentiles use nearest rank on 0.1 ms histogram bins.

The two 30-minute fixture runs were started independently on the same workstation. They overlapped with each other, Android builds and other experiments. The values describe these concurrent workloads. Source time basis, motion metadata and additional diagnostics were added during the runs. The timed loopback inputs had no sensor or motion stage. Each final reader also received short integration checks.

### Completed single-source runs

All four runs used walk.jpg and one scheduled poll every two seconds. Each run finished in one uninterrupted process segment. Fresh means a usable frame with a completed inference. An attempted pull can return unknown, and an elapsed tick can be skipped without attempting a pull.

| Source and host backend | Duration | Fresh / attempts | Busy ticks skipped | Fresh FPS | CPU, one core | Peak RSS | Model init | JPEG KiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Computer loopback, HOG | 30 min | 900 / 900 | 0 | 0.5000 | 3.38% | 53.93 MiB | 3.38 ms | 19.38 |
| Computer loopback, NanoDet | 30 min | 900 / 900 | 0 | 0.5000 | 2.33% | 83.21 MiB | 100.24 ms | 19.38 |
| Fire to computer, HOG | 1 min | 30 / 30 | 0 | 0.5000 | 2.73% | 53.06 MiB | 2.68 ms | 19.38 |
| Fire to computer, NanoDet | 29 min | 866 / 867 | 3 | 0.4977 | 3.35% | 81.93 MiB | 39.53 ms | 19.29 |

All latencies below are p50 / p95 in milliseconds for **successful fresh results**. Latencies from different stages are correlated, so their individual percentiles need not add up to the end-to-end percentile.

| Source and host backend | Request | JPEG decode | Preprocessing | Inference | Request to result | Fixture age bound |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Computer loopback, HOG | 3.8 / 26.1 | 1.1 / 3.2 | 1.2 / 3.1 | 57.5 / 112.8 | 67.9 / 129.8 | 67.9 / 129.8 |
| Computer loopback, NanoDet | 2.9 / 19.7 | 1.3 / 3.8 | 9.6 / 23.1 | 34.5 / 72.8 | 51.8 / 107.6 | 51.8 / 107.6 |
| Fire to computer, HOG | 108.6 / 400.8 | 0.8 / 3.0 | 0.9 / 3.6 | 47.8 / 102.5 | 168.2 / 475.3 | 616.2 / 967.3 |
| Fire to computer, NanoDet | 103.6 / 614.7 | 1.5 / 4.1 | 10.4 / 25.8 | 37.1 / 68.3 | 160.6 / 664.5 | 220.7 / 942.7 |

The Fire and computer shared a LAN and communicated through an authenticated HTTP snapshot and an ADB forward over the verified Tailscale path. The Fire lab published a fresh synthetic sequence at 2 Hz, independent of polling. NanoDet had 870 scheduled slots, one source_unreachable result, zero stale results and zero observed source generation resets. Later pulls succeeded without intervention. This run retained the failure class only; the specific transport cause is unknown. The 2,611 source sequence numbers the consumer passed over (87 on the short HOG run) include normal 2 Hz to 0.5 Hz downsampling. They do not measure lost network packets. The NanoDet run lasted 29 minutes to finish before the Fire publisher's timed teardown. The computer's battery was still at 80% on AC after the loopback soaks.

The host and Android GuardianHub shared the Fire fixture publisher during the real-network tests. Measured latency includes producer/host scheduling, Tailscale and ADB. Neither physical camera captured or compressed new images for these rows. There is no exposure-to-result estimate here. Separate optical and device measurements belong in [device experiments](device-experiments.md).

An independent eight-second overload probe requested 20 polls/s from the local NanoDet fixture. The scheduler completed 110 fresh results (13.75 FPS) and skipped 50 of 160 ticks, with processing p50/p95 43.5/83.6 ms. No backlog drained after the test. The source generated a sample only on request. To reproduce this scheduling test run `python -m hub.bench --backend nanodet --seconds 8 --interval 0.05`.

## Detector input costs on December 29, 2026

For [#20](https://github.com/qayshp/AmbientGuardian/issues/20), compare `ce7795d` with the input changes in this branch. Run [input_cost.py](../experiments/input_cost.py) with the same host environment in each checkout. From the repository root use `python -m experiments.input_cost`. To measure an older checkout that lacks the script, feed that same file to `python -` from its root. Only the pinned NanoDet model, [seven public fixtures](../tests/fixtures/README.md), [four public scenes](../tests/scenarios/README.md) and a generated uniform JPEG are used.

Windows ARM64, Python 3.12.10, OpenCV 5.1.0, NumPy 2.5.5. Each pass warmed each input, measured peak traced allocations on a separate call, then timed 15 calls per input. Two passes per version in original, revised, revised, original order. Public results below are the mean of eleven per-image medians for each pass. Times include decode and inference where applicable.

| Measure | Original | Revised |
|---|---:|---:|
| Public images, total ms | 80.79 / 80.67 | 76.77 / 76.52 |
| Public images, preparation ms | 12.18 / 12.43 | 7.90 / 8.01 |
| Flat 1280 × 720 JPEG, total ms | 19.20 / 17.60 | 8.69 / 8.95 |
| Flat JPEG, peak traced bytes | 11,126,256 | 3,686,800 |

All eleven decisions and returned scores matched. The flat input remained low contrast. OpenCV's standard deviation alone rounded a two-tone input just below the strict 2.0 cutoff. The shared HOG and NanoDet gate retains the original NumPy calculation near the cutoff. NanoDet also normalizes its float32 RGB planes in place. [Regression checks](../tests/test_detector_input.py) compare the original model input bits including letterbox padding.

These are warm, sequential CPU measurements. Python allocation tracing excludes untracked native memory. The comparison establishes neither camera reliability nor speed on another host. The next check is the [three-source workload](../experiments/source-schedule.md) with independent publishers and concurrent reads.

## Two physical GuardianNode fixture sources

The normal computer GuardianHub CLI polled both Android lab publishers simultaneously with one NanoDet worker per source. Both routes used separate authenticated loopback endpoints over Tailscale-addressed ADB forwards. SHA-256 matched the exact bundled JPEGs before the trial. The Fire presented the walk photo, and the Portal presented the cat photo. The Portal also had its own concurrent local/remote hub workload. Across 38.30 s (20 samples per source at 2 s spacing), the combined host process used 5.92% of one core and reached 104.36 MiB RSS sampled every 200 ms. The denominator starts before model initialization and ends after the final results. The Portal Day Clock activity was foreground before and after this companion trial. Only its temporary host forward was removed.

| Android fixture source | Fresh / requested | Positive | Request ms p50/p95 | Processing ms p50/p95 | Fixture age bound ms p50/p95 | JPEG payload |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fire, person | 20 / 20 | 20 | 118.0 / 1,072.2 | 166.2 / 1,155.1 | 206.2 / 1,321.5 | 793,920 B |
| Portal, cat | 20 / 20 | 0 | 83.0 / 110.0 | 125.0 / 216.9 | 566.5 / 637.9 | 556,660 B |

This verifies per-source isolation, both physical transports and concurrent host inference with known inputs. The lab publishers produced new fixture timestamps independent of host polling. Reproduce with both public source endpoints in the private config and `python -m hub.guardianhub --config ../private/nodes.json --backend nanodet --count 20 --interval 2`. [Private setup and rollback](../hub/README.md), [physical network topology](hardware.md)

## Functional checks

- Two source workers ran independently. Identical bytes with advancing fixture sequences stayed eligible. Repeated sequence became unknown/stale, including while the other source kept producing positives. The GUI updates elapsed age while waiting for the next observation.
- The first frame of a still upright person produced a positive. The picture of a cat produced a negative. The partly occluded photographer was a HOG miss. A camera covered with a synthetic uniform black image returned unusable/unknown. Case results apply to these particular fixtures.
- A simulated node 503, a wrong bearer, an old source age, an expired inference result, a corrupt JPEG and a model digest mismatch all yielded unknown. Stopping the fixture publisher caused a connection failure. Restarting it on the same port with the same token reset its stream generation, allowed sequence one again, and the existing hub client recovered without reconfiguration.
- A Python worker subprocess was forcibly terminated after writing a benchmark checkpoint. Re-running the command with that checkpoint produced a second measured segment. These tests establish manual restart/resume behavior. No auto-start daemon was installed.
- A JPEG tagged EXIF orientation 6 decoded to exactly the expected 90° rotation through both the host's grayscale and color decode paths. Actual room geometry, camera mount rotation and mirroring require device observations.

The no-camera demo provides a diagnostic window and a short terminal entry point. The screenshot was captured from the demo window using only its client drawing surface. No screen or room images from a deployment were read. [Run the demo, real-node client, or longer soak](../hub/README.md), [view the actual fixture window](../hub/diagnostics-public.png)

## Recorded entry, exit, group and chair scenarios

Three public sequences from the **EC Funded CAVIAR project/IST 2001 37540** provide real moving subjects and manually annotated bounding boxes. The first two are staged in the INRIA entrance lobby in Grenoble. The third looks across a Lisbon shopping corridor toward a store. The original 384 × 288 JPEG frames run at 25 FPS. The publisher grants Creative Commons BY-SA reuse and requests project attribution. The source page does not specify a BY-SA version. The script downloads the upstream archives and XML only on explicit request, checks all six SHA-256 digests and reads JPEG members directly. This repository contains the runner and results. The source recordings and annotations stay in the ignored local cache. [CAVIAR project](https://homepages.inf.ed.ac.uk/rbf/CAVIAR/), [publisher's sequences, hand-labeling procedure and reuse terms](https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1/)

We analyzed frames 0, 50, 100, and so on to the end, giving one result per two seconds of recorded time. Each JPEG went directly to the two deployed CPU detectors with their usual thresholds, with no new JPEG encode. This is offline replay. It measures model responses to real scene changes and excludes network, device capture and wall-clock service latency. The sampled sequence was also visually inspected alongside the upstream boxes. The catalog notes that some stationary people are unannotated. Interpret counts as annotated targets; a zero cannot establish that a building is empty.

| Sequence | Samples | Applicable evidence |
| --- | --- | --- |
| Meet_WalkTogether1 | 0–28 s every 2 s (15 frames) | The first annotated track begins at 5.48 s, a second at 8.84 s. NanoDet missed at 6 and 8 s, fired at 10 s, missed both actors at 12, 14 and 16 s, and fired at 18 and 20 s. The tracked pair was out of view by 20.60 s and the 22/24 s samples were negative. Later tracks entered and both detectors missed at 26 and 28 s. HOG never fired in the 15 samples. |
| Rest_InChair | 0–40 s every 2 s (21 frames) | In the 22, 24, 26 and 28 s samples the project marks an inactive target in an 8 × 20 pixel box next to the chair. Both backends missed all four. A separate new process initialized both models directly on frame 600 (24 s) and also missed. This is a real motionless-start failure at a particular angle and scale. |
| OneLeaveShopReenter1front | 0–14 s every 2 s (8 frames) | NanoDet fired at 0, 4, 6, 8, 12 and 14 s; missed at 2 and 10 s despite an annotated person. At 14 s two people were annotated; the Boolean output establishes neither count nor identity. HOG fired only at 12 s. |

A fresh negative can occur while two visible people remain in the scene. A new negative after a positive does not establish departure. The high oblique camera in the lobby often renders bodies as small, oblique shapes, below the default HOG 64 × 128 scanning window. A larger, near-level seated portrait worked in the still-image audit, while the two tested models missed the small seated person in the recording. Results on these deliberately selected public scenes do not measure sensitivity at a real clock installation.

We also tried software zoom post hoc on frames 550, 600, 650 and 700 of Rest_InChair. Four fixed square crops of 192, 96, 64 and 40 pixels targeted the annotated chair location (52,114). Top/left origins were clamped at zero, each crop was JPEG-encoded at quality 95 and fed to the same 416 × 416 NanoDet input path. All 16 crops stayed below threshold. This one chair, viewpoint and set of crops establishes no universal minimum person size.

~~~powershell
python tests/replay_public_clips.py --fetch
python tests/replay_public_clips.py
python tests/replay_public_clips.py --clip seated --start-frame 600 --limit 1
python tests/replay_public_clips.py --chair-roi --start-frame 550 --limit 4
~~~
