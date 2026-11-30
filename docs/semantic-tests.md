# What the detectors saw in public photographs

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
