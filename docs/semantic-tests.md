# What the detectors saw in public photographs

These are deliberately chosen functional cases. A positive means the implementation reported at least one visible person, even when several people appear. Both backends examined the same JPEG bytes. A model score or HOG decision margin cannot be interpreted as the probability that a room is occupied.

| Scene | Visual ground truth | OpenCV HOG | NanoDet |
|---|---|---|---|
| Person already seated, newspaper across torso | Visible | Missed | Detected (.43) |
| Same still, quarter brightness in software | Visible | Missed | Detected (.46) |
| Same still, head and upper torso obscured by a rectangle | Visible legs and part of body | Missed | Detected (.41) |
| Several people reading headlines facing away | Visible | Detected | Detected (.59) |
| Walker and medical equipment, empty of people | No person | **False positive** | No detection |
| Two distinct upright walks, evaluated separately | Visible in each | Detected first, missed second | Detected both |
| Space suit, face obscured by visor | Visible | Missed | Detected (.73) |
| Photographer behind tripod | Partly visible | Missed | Detected (.77) |
| Cat | No person | No detection | No detection |
| Flat black synthetic cover | Unusable | Unknown | Unknown |
| Empty walker scene with a small inset photograph of seated person | Person depicted, no physical occupant | Detected, also positive without inset | No detection at this inset size |

Lights, windows and a television can show images that look like people. The screen-like composite is one scale and one background; it cannot validate rejection of TV images. Likewise software darkening omits sensor noise, exposure control and motion blur. A textured camera obstruction can pass the contrast test. None of these images tests an actual arrival, departure, posture transition or fall.

Run `python tools/compare-scenes.py` from an environment with the [host dependencies](../hub/requirements.txt). The executable creates the synthetic variants only in memory. The results above came from OpenCV 5.1.0 on Windows ARM64 with OpenCL disabled, one requested CPU thread and no accelerator delegate. This OpenCV version warns that target selection is unsupported by its new graph engine. No GPU result is claimed. [Scene photographs and rights](../tests/scenarios/) · [Other public fixtures](../tests/fixtures/) · [Model details](../hub/models/)
