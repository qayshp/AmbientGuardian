# What the detectors saw in public photographs

For model scores, locations and sensitivity checks, see [replaying scores and boxes](#replaying-scores-and-boxes). For controls available on the clock, see [automatic exposure](#framing-and-automatic-exposure).

These are deliberately chosen functional cases. A positive means the implementation reported at least one visible person, even when several people appear. Both backends examined the same JPEG bytes. A model score or HOG decision margin cannot be interpreted as the probability that a room is occupied.

| Scene | Visual ground truth | OpenCV HOG | NanoDet |
|---|---|---|---|
| Person already seated, newspaper across torso | Visible | Missed | Detected (.43) |
| Same still, quarter brightness in software | Visible | Missed | Detected (.46) |
| Same still, head and upper torso obscured by a rectangle | Visible legs and part of body | Missed | Detected (.41) |
| Several people reading headlines facing away | Visible | Detected | Detected (.59) |
| Walker and medical equipment, empty of people | No person | **False positive** | No detection |
| Person holding a walker, head outside the frame | Partly visible person | Missed | Detected (.73), strongest box covered the hand, body and legs |
| Same unoccupied walker scene, quarter brightness | No person | No detection | No detection |
| Same unoccupied walker scene, left half brightened | No person | **False positive** | No detection |
| Two wide-angle walks, evaluated separately | Small visible person in each | Positive box on background in first; missed second | Correct person box in each |
| Closer crop of second walk | Visible | Correct person box | Correct person box |
| Space suit, face obscured by visor | Visible | Missed | Detected (.73) |
| Photographer behind tripod | Partly visible | Missed | Detected (.77) |
| Cat | No person | No detection | No detection |
| Flat black synthetic cover | Unusable | Unknown | Unknown |
| Synthetic woven pattern filling the frame | Obstructed view | Accepted image, no detection | Accepted image, no detection |
| Empty walker scene with a small inset photograph of seated person | Person depicted, no physical occupant | Detected, also positive without inset | No detection at this inset size |

The wide first walk, used for fixed-workload performance comparisons, is a particularly instructive case. HOG's only box ran from (232,151) to (317,320) on the background. NanoDet's box from (131,270) to (143,296) surrounded the actual distant pedestrian. On the seated image, NanoDet's box surrounded the reader and chair rather than only the printed face on the newspaper. The masked variant's box covered the visible legs and part of the paper. This audit localizes the output; it does not reveal which internal image cues determined it. [Reproduce decoded box audit](../tests/audit_localization.py)

Lights, windows and a television can show images that look like people. On the small composite, NanoDet placed a candidate inside the inset at .327, just below the .35 cutoff. Enlarging the inset to 320 × 240 made it report a visible person at .658 even though the underlying scene was empty. HOG fired on the walker outside the small inset. Software darkening omits sensor noise, exposure control and motion blur. Both detectors accepted the synthetic woven cover as a usable negative image. A fresh sequence and adequate contrast can therefore coexist with a completely blocked view. Physical television optics, actual camera obstruction and human posture transitions remain unmeasured.

Run `python tools/compare-scenes.py` from an environment with the [host dependencies](../hub/requirements.txt). The executable creates the synthetic variants only in memory. The results above came from OpenCV 5.1.0 on Windows ARM64 with OpenCL disabled, one requested CPU thread and no accelerator delegate. This OpenCV version warns that target selection is unsupported by its new graph engine. No GPU result is claimed. [Scene photographs and rights](../tests/scenarios/) · [Other public fixtures](../tests/fixtures/) · [Model details](../hub/models/)

## Replaying scores and boxes

The [offline comparison](../experiments/detector_replay.py) answers two different questions. Did a frame with a visible person clear the threshold? Did the strongest candidate actually cover the person? The live adapter emits a presence vote and discards box coordinates. The archive records transitions, so a motion event without a new person event cannot be scored as a missed detection. Re-run the exact JPEG and visually check the candidate. A miss on one frame does not establish that an entire visit went unseen.

From the root in the [host environment](../CONTRIBUTING.md#host-baseline), run the first two commands offline. The optional preparation step fetches the pinned OpenCV Zoo [MediaPipe region detector](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/person_detection_mediapipe) and [YOLOX](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox) weights separately. It checks byte counts and SHA-256 before use. Inference requires no network. Keep the weights outside version control.

```shell
python -m unittest discover -s tests -p test_detector_replay.py -v
python -m experiments.detector_replay --boxes
python -m experiments.detector_replay --prepare
python -m experiments.detector_replay --models .private/pose-models --boxes
```

The command uses the same seven [public](../tests/scenarios/) [controls](../tests/fixtures/) every time. The NanoDet pass checks the score against the live adapter and decodes its top winning person anchor using the [reference distributions](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_nanodet/nanodet.py). Coordinates are fractions of frame width and height after undoing padding. YOLOX uses objectness times the winning class score. Both are strongest candidates before overlap suppression. MediaPipe proposes body regions for pose analysis. HOG uses the existing margin. Thresholds are strict, specific to each model and uncalibrated. Never convert scores or unlabelled examples into evidence of absence.

**December 28, 2026 · Offline review based on [d817c14](https://github.com/qayshp/AmbientGuardian/commit/d817c14c78afa4eae133c463daa5a5354dc9e384).** On Windows ARM64 with OpenCV 5.1, NanoDet above 0.35 and YOLOX above 0.50 each signalled all five person controls and neither empty control. At 0.45 NanoDet missed one. MediaPipe above 0.50 signalled two of five and neither empty control. HOG signalled two of five and one empty control. The separate [pixel audit](../tests/audit_localization.py) produced byte-identical output across 21 cases after sharing the decoder. The host suite ran 349 tests with 347 passing and two skips for local symbolic-link privileges and optional route integration.

An authorized, private replay also found repeated candidates over fixed objects. Blurring a candidate region sometimes lowered the vote while a control region had little effect. This is evidence of sensitivity to the region. It cannot establish a unique cause. People also crossed suspect areas. A second detector rejected some background candidates and recovered some misses, yet also missed partially visible people. Avoid blind spots, global threshold changes and using either detector to veto a route. Keep examples, dates of observations, classifications, coordinates and counts private.

**Next check.** Label person visible, no person visible or uncertain before scoring. Separate held-out nights and include motion or light-triggered controls. Exclude unusable frames and report them separately. Verify localization, false alarms, misses and latency on the intended hardware. Evaluate a second opinion on demand, outside the live sampling loop, before changing production. A disagreement should be reviewable alongside the original evidence.

### Framing and automatic exposure

A read-only Portal Go check on the same date found that the camera used by GuardianClock offered automatic exposure only and reported [exposure lock unavailable](https://developer.android.com/reference/android/hardware/camera2/CameraCharacteristics#CONTROL_AE_LOCK_AVAILABLE). The other camera was held by the device's own service and advertised a different capability set. Never assume controls transfer between cameras. The active request had [exposure compensation](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest#CONTROL_AE_EXPOSURE_COMPENSATION) at zero. That changes the target brightness when adjusted. It cannot [hold the exposure constant](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest#CONTROL_AE_LOCK). A full field of view is a separate setting.

Rapid, scene-wide brightness reversals with stable geometry are consistent with changes in exposure, image processing or actual illumination. The old stills lack synchronized exposure metadata. For a separately approved trial, compare known light changes with simultaneous exposure time, sensitivity, capture state and brightness in multiple regions. Check the returned metadata for real variation before relying on it. Preserve raw transitions and label uncertain lighting. No camera settings or live person rules changed in this experiment.
