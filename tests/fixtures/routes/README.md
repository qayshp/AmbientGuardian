# Can a correct total still describe the wrong trips?

**Yes.** In `balanced`, the observer recorded a return from 02:15:38 to 02:21:44. A Hall outage hid the second crossing. The camera instead paired two unrelated Hall sightings at 03:05:40 and 03:10:20. Both counts are one. The comparison records a miss and an extra.

These are fourteen invented scripts for [#42](https://github.com/qayshp/AmbientGuardian/issues/42). No household, recording or inferred output supplied the labels. The same author wrote both the observations and the separate observer script before running the comparison. This is a regression challenge, not an independent field study or an estimate of accuracy.

## Reproduce

From the [host environment](../../../CONTRIBUTING.md#host-baseline) at the repository root run `python -m experiments.route_benchmark` and `python -m unittest discover -s tests -p test_route_benchmark.py -v`. Expect six checks to pass and one historical [integration check](../../test_route_benchmark.py) to skip. The latter compared [#31](https://github.com/qayshp/AmbientGuardian/pull/31) with the [#32 prototype](https://github.com/qayshp/AmbientGuardian/pull/32). Its history was retained, but `hub/brief.py` is deliberately absent. Keep it excluded. For the [unresolved route evidence](https://github.com/qayshp/AmbientGuardian/issues/132), run `python -m unittest discover -s tests -p test_route_review.py -v`. The sparse alternative-room case must remain unresolved.

- [Windows](windows.csv) predeclare the proposed origin, always via Hall. Each is independent. Example local time is UTC on May 1–2, 2030. Night runs 22:00 to 07:00 and day 08:00 to 18:00. The end is excluded. Person-check loss includes the start and excludes the end. `available` means no injected loss in this script. `unknown` means there is no check record. No elapsed coverage is inferred.
- [Sightings](sightings.csv) supply only individual events. [The benchmark](../../../experiments/route_benchmark.py) runs [the existing rule](../../../hub/passage.py) before loading [the observed crossings](observer.csv). The marks describe the two times an observer saw a passage crossing on a round trip from the listed origin. No entry means no staged round trip. A candidate is tested **as if attributed to the configured origin**. The algorithm itself does not establish that origin.
- Match within one script by origin and passage. Require both closest-sighting times within 15 seconds of the marks. Report signed timing errors. This illustrative tolerance was chosen for scoring only. A candidate or mark with two possible partners fails the exercise and needs separate adjudication. Duplicates cannot earn a second match.
- Separately, ask whether a side-room route would be **compatible** with the other room's evidence. Any person there between the sightings, inclusive, conflicts. With unknown or missing checks in the relevant interval, withhold the inference. A side-room visit is scored only against side-room marks. No camera sees that room. Even a compatible result can be wrong.

## Observations from the scripts

| Example | Why it matters |
| --- | --- |
| study, library, two | Different origins, a midnight crossing and two daytime visits. Closest sightings differ from the observer's marks. |
| other, stationary | A short Library stay conflicts with the side-room explanation. A longer stay with repeated person sightings and no new motion exceeds the pairing limit. |
| missed, dark | Losing a Hall return hides a pair. Losing Library person checks leaves a pair unresolved even when the scene brightens. |
| linger, passers, spill | Waiting in the passage and unrelated people can form pairs. Light spill plus motion without a person cannot. |
| balanced, wrong-origin | Matching a count or even both timestamps can conceal a route error. The wrong-origin script actually starts in Library. |
| competing, unknown | Three groups in one long light cycle give no reliable return. An earlier Library sighting alone says nothing about later checks. |

**2026-12-26 UTC · base `362e80b` plus these fixtures.** Of 12 marked returns, seven matched, five were missed and four extra pairs appeared. The matched endpoints differed by up to eight seconds. Of eight marked side-room returns, four matched, four were missed and three extra candidates appeared. The other four of eleven passage pairs comprised two overlaps and two with unknown checks. Do not extrapolate these deliberately difficult examples to a household.

The alternative-room comparison agreed with `0a98e52` (#31) for all eleven pairs. In `53bba66` (#32) the earlier Library detection in `unknown` incorrectly allowed a later estimate with no check totals. The corrected `55dfbe0` kept the Hall pair and withheld that estimate. All overnight cases agreed when counter blocks followed the known losses exactly. Coarser blocks can still hide a loss. Keep blinded field validation separate. Neither the gap between sightings nor the score measures time away, identity, sleep, eating or confirmed use of a room.

**Same totals, different timing.** With [#32](https://github.com/qayshp/AmbientGuardian/pull/32) at `68a46a9`, compare one-minute blocks against a single whole-night reading per room in the optional combined test. The fixed grid uses no route labels. Across the eleven overnight examples, both versions preserve all seven passage pairs and identical per-room percentages. The grid gives four possible matches, two unresolved cases and one conflict. Whole-night readings leave six unresolved and still show the conflict. At least one usable block must fall wholly between the closest sightings to suggest a destination. The four matches include mistakes by design. This is evidence about the rule, not a count of real visits.
