# What can count as usable coverage?

[SPIKE-3 / #13](https://github.com/qayshp/AmbientGuardian/issues/13) · December 25, 2026 · Source review at [d14ea42](https://github.com/qayshp/AmbientGuardian/commit/d14ea428e2a21189e504fad1fc7d3aa102fadead) and synthetic cases. No field validation.

**Keep historical coverage unknown.** A successful sample answers a particular question about one view at one instant. The time until the next sample may include activity that went unseen. Neither an onset count nor a heartbeat establishes occupancy.

## Evidence and proposed capture point

| Path at the reviewed revision | What survives |
| --- | --- |
| [Dashboard.poll and sample](../hub/dashboard.py) | One in-flight request per source. Busy workers miss a round. Backoff can settle a round without a request. A stalled scheduler can skip ticks entirely. |
| [Camera._sample](../hub/core.py) and [frame timing](../protocol/README.md) | Session, sequence, receipt time, capture clock, basis and an upper age bound through processing. A fresh scene journal can survive a failed person inference. |
| [RoomState.begin_round and observe](../hub/rooms.py) | The hub checks assignment generation, pending round, advancing capture and freshness. Results from an obsolete assignment or round cannot update it. |
| [Timeline.observe](../hub/events.py) and [History](../hub/history.py) | Selected positive onsets and scene changes reach history. There is no complete stream of negatives, failures or loss intervals to reconstruct later. |

**Proposed capture point.** Measure once per enabled source and scheduled slot at the room-state decision, before timeline filtering. Settle expired pending work at the round boundary. Keep skipped scheduler time separate.

**Implemented diagnostics beyond the reviewed baseline.** In [sample quality](../hub/README.md#sample-quality), `GET /api/state` includes `sample_checks` keyed by enabled source ID. Counters live in memory. They reset on source settings changes or hub restart. There is no history backfill.

- `total` counts settled scheduler slots. A worker still busy at the next round misses the old slot and cannot begin the new one. Both slots count as `missed`. A retry that reports no reading settles a slot without adding a deadline miss. Skipped scheduler time never creates slots.
- `person_usable` counts fresh positive and negative results. `scene_received` counts valid scene replies from advancing fresh frames independently. A sample can increment both. Neither proves continuous monitoring or journal completeness.
- `interrupted` counts pending checks canceled on an unchanged source when settings invalidate a round. Changed sources begin new counters. A frame whose age bound reaches before a move or re-enable cannot credit the new placement. [Regression tests](../tests/test_rooms.py)

For a future [record](AmbientGuardian-Product-Handoff.md#proposed-minimum-data-contract), keep the observing source ID, capability, room ID, placement version and effective time, assignment generation, hub run and slot, source session and sequence or event ID. Distinguish observer, inference provider and hub roles. Include the model or adapter revision, sampled cadence or event-only contract, observed time and basis, receipt UTC, hub monotonic time, uncertainty, per-capability usability and loss reason. Preserve placement across renames. Split on moves and never assign an earlier capture to a new placement.

## Source interruptions

`source_health` in paired state counts a check as usable when either a person result or a valid scene reply arrives. Three consecutive settled checks with neither mark a **sample gap** for the operator. This is a display threshold, independent of the two-second age rule. An unavailable reading is unknown immediately. A new usable result ends the gap. Low contrast can therefore restore scene reporting while person evidence remains unknown. A busy worker can cost two slots, while backoff skips network attempts. Never multiply these counts by the polling interval to infer coverage.

Keep retry waits and deadline misses separate. Discard late results. At timeout, a previous round can update Last seen only for one unambiguous room with a still-fresh detection, at the original observation time. Rechecking a route after inference consumes the frame's age budget. Diagnostics reset on restart and changed source settings. They cannot reconstruct an earlier night or distinguish a powered-off device from lost transport.

Run `python -m unittest discover -s tests -p test_offline_dashboard.py -v` for the three-source mid-session loss, peer progress, recovery, identity and still-preservation checks. Repeat for `test_source_retry.py` and `test_rooms.py` for controlled clocks, overlap and stale evidence.

## Synthetic decisions

| Input | Conservative result |
| --- | --- |
| Fresh, advancing, usable negative | Credit one person sample. Only that frame lacked a detection. |
| Low contrast and a valid brightening entry | Person unknown. Preserve eligible scene evidence. A valid empty journal also counts as a reply, without proving a quiet interval. |
| Busy worker, retry or missed deadline | No successful sample. Distinguish backoff from a missed deadline and discard a superseded reply. |
| Stop or consent withdrawn | End eligibility immediately. Record intentional Stop only with explicit evidence. A lost connection alone leaves the cause unknown. |
| Hub outage or queue loss | Leave a gap unless an authorized source can replay verifiable evidence. A frame-only source cannot backfill it. |
| Wall clock jump or incompatible source clocks | Compare monotonic times only within one clock generation. Flag uncertain UTC placement. Image delivery may exclude earlier buffering. |
| Late duplicate | Deduplicate by source, session and occurrence ID. A verified new late result may revise history at observation time without refreshing current presence. |
| Restart or source move | Begin a new generation. Reject earlier in-flight results and never bridge the boundary by default. |

## When to report elapsed time

Prefer point counts for sampled cameras. Consider bounded validity between neighboring samples only after a capability-specific validation study. For event-only sensors, require explicit validity or an independently tested heartbeat and loss contract. An asserted occupancy interval describes a reading. It cannot certify the sensor's availability outside that interval.

Feed only justified half-open spans to [measure_coverage](../hub/coverage.py) per source and capability, splitting windows by placement and generation first. Omit a key when availability is unknown. Supply an empty list only for explicitly zero usable time. Preserve unknown reasons separately. Never borrow coverage from another room or signal.

**Before persistence**, agree on consent and Stop behavior, eligible denominators, maximum validity, time uncertainty, replay and correction limits, retention and deletion. Avoid storing images or identity for coverage. Next, replay a scheduler outage across a restart with explicit loss reasons and check that no elapsed coverage is invented.

## Missing checks in the morning story

**Caregiver preference, December 25, 2026.** Lead with affected rooms and local times. Show observed activity next. Give possible trips with a warning and repeat the relevant warning on an affected pair. Actual time away remains unknown. If the only evidence is two counter readings, say “between these checks” and report counts. Never present those boundaries as the start and end of an outage. A dark view can return scene samples while providing no usable person checks.

Run `python -m experiments.night_replay` from the repository root for a [synthetic preview](../experiments/night_replay.py). Run `python -m unittest discover -s tests -p test_night_replay.py -v` for the [comparisons](../tests/test_night_replay.py). The exercise introduces explicit losses in a fixed UTC night. It uses the current [pairing rule](#passage-pairs) without reading or writing any private profile. The running dashboard still has only session counters and cannot reconstruct historical outages.

| Evidence removed from the same invented night | Pairs reported | Sum of gaps | What changed |
| --- | --- | --- | --- |
| None | 2 | 14 min | Both staged trips matched. |
| Hall return | 1 | 6 min | A real return went unseen. |
| Conflicting Study detection | 3 | 23 min | Two different visitors looked like one more trip. |
| Both | 2 | 15 min | The total looked correct. Only one of the two pairs was correct. |

These four counterexamples illustrate failure modes. They cannot measure field accuracy. Check individual pair times against independent annotations. An event-free stretch cannot supply the missing-check times. Before live use resolve [storage and consent](#when-to-report-elapsed-time), then test restart, room reassignment, repeated local hours and unknown spans. Missing checks on one capability must never erase available lighting evidence. Keep warnings in saved text as well as the paired view.

### Comparing nights

**Review priorities, December 25, 2026.** After any room and time warnings, answer “What changed?” and then “Which moments should I review?” Lead with recorded changes and times. Keep a short explanation of the strongest example next to the count. Let the reader inspect the rest, including unmatched movement and conflicting sightings. Never infer a change in routine from raw totals alone.

The same [replay](../experiments/night_replay.py) stages identical activity with and without a known loss of Hall checks from 1:37 AM to the end. A full-window comparison yields one pair versus two. Rerunning both on the prefix before 1:37 AM gives one each. Recompute on that input because a later dimming can decide a pair. A last event is **not** proof of when a camera stopped. A cutoff based on event times is a sensitivity check only. Comparable clock times still need comparable placement and usable checks. Keep nights with missing records visible and out of averages.

**Checking another room.** A route can start or finish in that room. Check from the final sighting in the first passage group through the initial sighting in the second, including both endpoints. Show earlier and later observations separately. Label a count based on no overlapping person detection as a count of matches. A missing signal cannot establish absence, identity, a destination or what someone did there.

In the Library example, suppressing person checks while keeping scene checks removes the only relevant sighting without changing the Hall pair. The helper reports unknown or incomplete checks. A recorded sighting remains evidence even with partial checks. Only the invented fixture supplies an exhaustive list of losses. Before making this a caregiver estimate, validate route choices, room overlap, missed checks, stationary detections and timing margins against independent observations. Keep the observed intervals distinct from elapsed time in any room.

**Checks.** On Windows ARM64 with Python 3.12, the original four replay tests and 159-test host suite passed with the first exercise. On `6f1e1ba` plus these comparisons, all eight replay tests and the 163-test suite passed. These are synthetic checks. Neither the saved report nor the live dashboard changed.

## Activity grouping

The [overnight page](../hub/README.md#overnight-activity) groups by room, hour or time proximity. It preserves individual records and never feeds those display groups into a trip estimate.

[Experimental candidates](../hub/episodes.py) are separate. A caller supplies a single route, destination source roles, explicit coverage, ambiguity flags and timing limits. Two route sightings must bracket destination evidence. Require uninterrupted usable spans on each participating source and capability through the return. Reject conflicts, unknown coverage and missing returns. Motion and lighting alone cannot create a candidate. An occupancy interval remains separate from the elapsed time between sightings. Counts use starts in the selected half-open window. Use the same surrounding evidence and coverage for adjacent windows to distinguish an overlap from another start.

The [worked night](../tests/fixtures/overnight/README.md) has 510 of 540 usable hall minutes, two candidates 114 minutes apart, and an isolated hall sighting. The [test](../tests/test_episodes.py) uses a 20-minute maximum span and five-minute link limit for that example only. Removing one return drops the associated passage interval and retains the six-minute occupancy reading. These examples do not validate a household layout, establish identity or choose operational thresholds. The algorithm does not resolve multiple people, direction, reversals or overlapping camera views automatically. Validate against independent marks before use with real observations.


## Passage pairs

The [opt-in review](../hub/README.md#experimental-passage-review) answers a narrower question for legacy data. How many pairs of passage sightings match a specified pattern, and how much time separated those observations? It makes **no** estimate of complete coverage, time spent elsewhere or confirmed trips. [Destination episodes](../hub/episodes.py) still require explicit intervals. No identity or purpose is inferred. The passage can lead to more than one destination. A missed return, a long stay elsewhere, different people and a reversal in the passage are all possible.

[Version 1](../hub/passage.py) uses only individual records in the selected half-open window and a verified origin and passage. Unknown source coverage remains visible. The thresholds are experimental.

1. Combine passage person detections separated by at most 90 seconds. Consider adjacent groups lasting at most two minutes each. Require 2–20 minutes between the last detection of the first and the first of the second.
2. Require brightening at most 90 seconds before and dimming at most 90 seconds after, on the same passage source as the detections. Reject intervening dimming or another brightening after the second group before dimming. Motion lights, manual switches and spill can all change exposure. Neither motion nor lighting alone counts.
3. Exclude an origin person detection in the inner gap, passage motion more than 45 seconds from both inner edges, conflicting direction cues and candidates that would share a group. Do not suppress other rooms' detections even when no motion was recorded. Show origin detections up to two minutes before and after separately. One passage group between origin observations remains outside the count.
4. Sum the inner gaps in milliseconds before rounding. Show the first-to-last spans separately as a sensitivity check. Neither is a bound on time out of the origin. Faster crossings, longer stays, coverage interruptions or a light timing out early may all lose a match. Do not add counts from different windows or mistake no matching pairs for no trips.

**December 25, 2026 · development branch from `1a23b85`.** On Windows, [ten synthetic tests](../tests/test_passage.py) and [five paired API tests](../tests/test_overnight_api.py) passed. Reproduce with `python -m unittest discover -s tests -p test_passage.py -v` and repeat with `test_overnight_api.py`. The cases include repeated local hours, overlapping rooms, alias changes, missing observations, conflicts, threshold edges and avoiding image access. Next compare to independently annotated synthetic routes and any separately agreed observations. Vary the time limits before relying on a count. No field accuracy or production rollout is implied.
