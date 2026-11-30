# Experimental posture checks on photographs

Run this local CPU experiment on an existing JPEG to compare NanoDet person presence with single-frame limb geometry. The output distinguishes `sitting-compatible`, `standing-compatible` and `inconclusive`. Each invocation prints scores, accepted joint names and available angles. It records no photograph or landmark coordinates and does not open a camera.

## Reproduce the public controls

From the repository root, use the same Python 3.12 environment as GuardianHub. The setup command downloads 17,547,397 bytes of pose and person-region weights, verifies both SHA-256 hashes, and stores them in the Git-ignored `.private/pose-models` directory. Subsequent model loading verifies the hashes locally. Repeating setup with verified weights uses the existing files.

```shell
python -m pip install --only-binary=:all: -r hub/requirements.txt
python -m experiments.pose.models
python -m experiments.pose.regression --tiles
python -m experiments.pose.photo tests/scenarios/seated.jpg
```

Omit `--tiles` from the regression command for the five whole-photo checks and the synthetic uniform-image check. Add `--summary PATH` to append a Markdown table of the observed classifications, presence responses and accepted joints. Add `--tiles` to the photo command for an additional pass over overlapping crops. Both inference commands run offline. To use a different weight directory, pass `--directory PATH` to setup and `--models PATH` to either inference command. The photo input accepts the same bounded JPEG sizes as GuardianHub, up to 2 MiB and 2,073,600 decoded pixels.

| Public control | Observed whole-frame result |
|---|---|
| Seated reader in profile with feet elevated | Sitting-compatible. The left shoulder, hip, knee and ankle passed. |
| Enlarged crop of a pedestrian in stride | Standing-compatible. The extended right leg supplied the qualifying geometry. |
| Cropped astronaut portrait | Inconclusive despite a high overall pose score. Neither side supplied a usable ankle. |
| Partly visible walker user and distant pedestrian, evaluated separately | Inconclusive. NanoDet returned a person on each. |
| Uniform gray control | Inconclusive pose and unavailable presence. |

The seated and pedestrian examples informed the thresholds. These regression cases detect changes in the implementation. They establish neither household accuracy nor a clinical posture measure. A person walking in one photograph can have standing-compatible leg geometry. The 3-D coordinates are estimates from the same single image. [Public photograph credits](../../tests/fixtures/README.md) · [Seated reader and walker photographs](../../tests/scenarios/README.md)

## Evidence and crop limits

The person-region model first proposes candidate bodies. Pose estimation runs on a single candidate. A reported joint needs a whole-pose score of at least 0.8, finite in-frame coordinates, landmark visibility of at least 0.75 and presence of at least 0.80. Each qualifying side needs projected torso, thigh and shin lengths large enough to evaluate image-plane and model-estimated hip and knee angles. Contradictory side labels, weak landmarks and missing or multiple candidate regions return inconclusive.

The optional grid uses square crops with sides of one half and two thirds of the shorter frame dimension. Adjacent crops overlap by at least half their width. A 1280 × 720 image produces 31 crops. The implementation declines grids requiring over 64 crops. Each crop uses both NanoDet and the pose pipeline. The algorithm associates estimates in full-image coordinates before voting and requires two spatially consistent, NanoDet-positive crops to repeat a joint. Posture requires a complete side from at least two such crops with compatible geometry. The `whole` and `tiles` results remain separately available. Overlap supplies repeat estimates from the same frame. Neither tile counts nor landmark scores measure the number of people.

At photo widths of 160, 320 and 480 pixels in a 1280 × 720 synthetic scene, the tested tiled results were inconclusive, sitting-compatible and inconclusive respectively. The largest size yielded conflicting crop locations. A composite with two separately placed subjects abstained. These results depend on framing as well as apparent size. This experiment has no temporal activity tracker, fall classifier or live camera integration.

## Model and wrapper provenance

The unmodified `vendor/mp_persondet.py` and `vendor/mp_pose.py` wrappers and both optional floating-point ONNX files come from OpenCV Zoo commit `48b10fa505aeb51fbd127fc60a5c660040e823b7`. The local person adapter explicitly requests the graph's two output names to handle the different default ordering in OpenCV 4 and 5. Each upstream model directory licenses its files under Apache 2.0. [Person detector model, wrapper and license](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/person_detection_mediapipe) · [Pose model, wrapper and license](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/pose_estimation_mediapipe)

| File | SHA-256 of upstream bytes |
|---|---|
| `person_detection_mediapipe_2023mar.onnx` | `47fd5599d6fa17608f03e0eb0ae230baa6e597d7e8a2c8199fe00abea55a701f` |
| `pose_estimation_mediapipe_2023mar.onnx` | `9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f` |
| `mp_persondet.py` | `e530a8ebc3c218376d5dd1c13aa8ed39a850fac4dbcd6928144746b33477b9c7` |
| `mp_pose.py` | `7e1953d1fb848c64fd3b44277e615e273e7fb2f325f7633eb9c1e32948d45e67` |
