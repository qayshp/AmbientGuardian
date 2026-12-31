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

### Camera updates

The [viewer](../hub/web/app.js) reads the same state as the overview. There are no new camera calls. Use [SourceHealth](../hub/rooms.py) for each stable source separately, including two devices in the same room. A successful check requires an advancing, timely observation with a usable person result (including a negative) or a valid scene reading. An HTTP success is insufficient. A fresh scene can end the interruption while person detection stays unknown.

- The normal interval is two seconds. The viewer expires evidence independently at two seconds, even on slower history pages. Between readings, “Awaiting next reading” does not count a miss. After six seconds without another receipt it calls attention to the wait even if no further checks settled. Only the hub can declare a three-check gap. Backoff can count as a missed check.
- Last update and last recovery are approximate **hub acceptance** times. Subtract the corresponding monotonic age from the snapshot's archive clock or, where absent, the HTTP response date. Display in the reader's time zone. If neither clock is available, show age only. The elapsed interruption uses the last usable reply plus time since receipt of the snapshot. It cannot identify the exact instant coverage failed or reconstruct capture time. No prior receipt means no elapsed estimate.
- Show the latest recovery and missed checks in the detail while updates continue. Highlight the ended gap for up to a minute. A new miss immediately supersedes that highlight. Losing dashboard contact makes status unknown. Lock or viewer access loss clears the panel. Older reports and **Last seen** retain their own timestamps. This session view cannot recover previous outages after a restart or provide a permanent outage log.

### Optional camera notices

[Follow-up #149](https://github.com/qayshp/AmbientGuardian/issues/149) is design only. Nothing sends. The [approved morning link](../hub/README.md#iphone-morning-reminder) stays independent. A Windows worker could check minimal health with the browser closed. Require an explicit camera preference on the approved phone. Recheck access before each send. Show the exact preview before opting in. Sharing the existing subscription means switching off one category must leave the other working.

1. For an enabled, previously reporting source, require a confirmed gap and ten continuous minutes since the last usable reply, day or night. Verify the scheduler is advancing. Never treat a missing viewer, disabled source, known Stop, changed assignment or new session without evidence as a camera failure. The current collector cannot distinguish every Stop. Resolve that limitation or describe only missing updates.
2. Send at most one interruption notice per incident. Require two minutes of sustained fresh results from that source before one recovery notice, restarting the stability timer on any missed check. A brief return stays in the same incident. Only pair a recovery with a provider-accepted interruption. Persist bounded claims before sending, reconcile restarts, skip stale delivery and avoid retries after ambiguous outcomes. Test both delivery paths with network blocked and fake subscriptions.
3. Proposed title **AmbientGuardian**. Generic bodies “A camera hasn't sent an update for 10 minutes. Tap to check.” and “A camera is sending updates again. Tap to check.” A separately approved named-room variant replaces “A camera” with “The {room} camera”. This discloses a room on lock screens and mirrored watches. Include no observations, photos, precise incident times or identifiers in the link. Both taps open the fixed private `/#overview` route. The user must approve the final recipient, wording, timing, channel and policy before delivery.

Provider acceptance cannot establish display. Apple handles delivery metadata and the private dashboard still requires an authorized connection. A failed host, internet connection or worker may prevent notification. An independent watchdog would be a separate decision.

**Session breakdown.** Each source's `source_health.losses` has one fixed category per settled check with neither usable signal. Missing keys mean zero when this map exists. Older hubs omit the map. The `deadline` and `busy` counts split `sample_checks.missed`. A late round followed by a busy worker counts once in each. The `retry` count matches `backoff`. Do not add these legacy counts again. A settings cancellation is separate. `low_contrast_scene` is a subset of scene replies and never a loss. No raw errors, captures or diagnostic timeseries are saved.

The first rejection point distinguishes a repeated frame, an age bound already exceeded on arrival, expiry during processing and expiry before publication. Age includes rechecking the route and waiting to enter the room state lock. A synthetic regression against `ce7795d` on 2026-12-29 accepted a 1,950 ms frame after a further 100 ms delay before publication. With the revised check, 2,000 ms still qualifies and 2,001 ms contributes neither signal, a sighting, an evidence request nor an overnight success. This test establishes a possible failure mode. It cannot diagnose previous household gaps. The [pilot comparison](experiments.md#december-29-2026--viewer-rollout-and-feed-checks) used the same worker at both ends. Keep the age limit and two-second cadence fixed for the next comparison.

Run `python -m unittest discover -s tests -p test_offline_dashboard.py -v` for the three-source mid-session loss, peer progress, recovery, identity and still-preservation checks. Repeat for `test_source_retry.py` and `test_rooms.py` for controlled clocks, overlap and stale evidence.

### Usable checks and current readings

A usable result can expire before its replacement arrives. Keep these measurements separate in the [three-source rehearsal](#three-local-feeds-under-load).

| Question | Denominator | Interpretation |
| --- | --- | --- |
| How often did a scheduled check yield a usable person result or scene reply? | Settled slots since the first read | `person_usable` includes positive and negative results. A scene can remain useful in low light. |
| At a given read, was there still a current person result? | Successful status reads, including the first | `current` combines positive and negative. `expired` means a previously accepted result aged out. Low contrast and other unavailable results stay separate. |
| How much of the two-second allowance was already used at publication? | Distinct accepted person results seen advancing during the window | Median and 90th percentile of the upper age bound in milliseconds. Browser delivery adds further delay. |

[FreshnessWindow](../experiments/feed_freshness.py) consumes the existing state responses in memory. For a current or subsequently expired result, `age_s - last_reply_s` removes the time since publication on the same monotonic clock. A loss at publication also says “Observation expired” but has a nonzero consecutive loss count. Classify that as unavailable. Count a result's age once even if read repeatedly. A skipped result contributes no inferred timing.

For an approved comparison, feed snapshots to `window.observe(state)` from one verified worker and call `window.summary()` in enabled-source order. Keep raw responses private. Discard the window on worker replacement, changed settings, roster changes or a counter reset. Record failed reads separately. Vary the observation point relative to the two-second poll, since a synchronized reader can consistently catch the same part of each interval. Neither percentage measures time covered, accuracy, occupancy or visits.

Run `python -m unittest discover -s tests -p test_feed_freshness.py -v`. On December 29, 2026, with the application at `11a0aa5` on Windows ARM64, the public rehearsal returned 45 usable results on A. Of 172 state reads, 163 were current, eight had expired and one preceded a result. The median upper age at publication was 91 ms. Use the same readings and cadence when comparing candidates. The [pilot](experiments.md#december-29-2026--viewer-rollout-and-feed-checks) has different source and transport costs. The [timing comparison](experiments.md#december-29-2026--frame-timing-checks) separated source age, request, processing and publication. Hold polling and expiry constant for the [interval study](../experiments/source-schedule.md#tablet-encoding-intervals).

### Where a frame spends its two seconds

For [#112](https://github.com/qayshp/AmbientGuardian/issues/112), run `python -m unittest discover -s tests -p test_check_timing.py -v` and the [three-source exercise](#three-local-feeds-under-load). The exercise returns **mean milliseconds** per timed reply alongside the age percentiles. Compare the same time basis and outcome. Means of complete replies cannot explain an attempt that never returned.

| Stage | What it measures |
| --- | --- |
| `source_age` | Age reported by the node. Image delivery can be later than sensor capture. |
| `request` | Start of the sample through receipt of the complete reply, including work on the node and the route. This cannot isolate Wi-Fi time. |
| `after_receipt` | The processing timer less the request. This includes validation and any detector work. |
| `publication` | Sample return through route recheck and entry into room state. It excludes subsequent writes and browser delivery. |

The sum estimates the conservative age at publication. The request can overlap the node's reported age. Keep the full bound. The [controlled test](../tests/test_check_timing.py) moves 800 ms among stages and checks that the four parts still total 1,800 ms. Split usable results, low contrast, repeats and expiry at arrival, during processing or before publication. Keep unavailable routes, deadlines, busy slots and retries in the [loss counts](#source-interruptions). An incomplete timer contributes no duration.

For an approved run, the **direct local operator** can add `X-Guardian-Check-Timings: 1` to existing bearer-authenticated `GET /api/state` reads. Default reads, cookie sessions and the private gateway omit the breakdown. `source_health[id].stage_us` contains counts and integer microsecond sums per time basis and outcome in memory. Older hubs omit this field. Never log the response. [FreshnessWindow](../experiments/feed_freshness.py) subtracts the first snapshot from the last, including checks between reads. Discard a run across a restart or settings change. Preserve cadence, age limits, pairing, image settings and workload across comparisons.

### Three local feeds under load

For an optional 90-second exercise run `python -m experiments.check_loss` from the repository root. The [manual check](../experiments/check_loss.py) runs the real dashboard scheduler and NanoDet with three request-driven loopback publishers, a temporary database, authenticated state and timeline reads, [public walk and cat photos](../tests/fixtures/README.md) and synthetic flat frames. Each round is two seconds. A 3.25-second delay and two later HTTP 503 replies affect only B. Each source must settle 45 checks, both peers must keep delivering and the last replies must be current. Timing assertions are deliberately outside CI.

On 2026-12-29 Windows ARM64, the original `ce7795d` and a disposable combined tree of [#94](https://github.com/qayshp/AmbientGuardian/pull/94) `fecec61`, [#95](https://github.com/qayshp/AmbientGuardian/pull/95) `f8ef05c`, [#96](https://github.com/qayshp/AmbientGuardian/pull/96) `dc9bfaa`, [#97](https://github.com/qayshp/AmbientGuardian/pull/97) `e9c4444` and [#98](https://github.com/qayshp/AmbientGuardian/pull/98) `07898f5` each returned 45, 37 and 45 scene replies. Each run retained 25 fixture events with stills and served over 340 authenticated reads. B recovered twice. The revised counters identified one late check, one busy slot, four retry waits and two unavailable responses. C's 22 flat inputs counted as scene replies with low contrast. The remaining 23 returned usable person results.

Repeating on the timing branch alone gave B 38 replies, three retry waits and one gap reaching the three-check threshold. The two healthy peers were unchanged. Small timing differences near a scheduled retry can change the number of skipped slots. The check requires the peer results, reconciliation, a gap and recovery, without hard-coding a skip count.

This exercises two brief losses and local observer isolation. It cannot qualify a physical host, validate Wi-Fi or replace the [independent publisher schedule](../experiments/source-schedule.md) or [combined multi-day trial](operator-trials.md#combined-operation).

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

The [restart experiment](../experiments/coverage-restart.md) preserved check quality across two writers. Identical minute counts hid the timing of missed checks. Even matching slot quality could hide a suppressed detection or session change. A restored quality record cannot clear a route or certify attendance. No storage change has been approved.

Prefer point counts for sampled cameras. Consider bounded validity between neighboring samples only after a capability-specific validation study. For event-only sensors, require explicit validity or an independently tested heartbeat and loss contract. An asserted occupancy interval describes a reading. It cannot certify the sensor's availability outside that interval.

Feed only justified half-open spans to [measure_coverage](../hub/coverage.py) per source and capability, splitting windows by placement and generation first. Omit a key when availability is unknown. Supply an empty list only for explicitly zero usable time. Preserve unknown reasons separately. Never borrow coverage from another room or signal.

**Before persistence**, agree on consent and Stop behavior, eligible denominators, maximum validity, time uncertainty, replay and correction limits, retention and deletion. Avoid storing images or identity for coverage. Next, replay a scheduler outage across a restart with explicit loss reasons and check that no elapsed coverage is invented.

## Missing checks in the morning story

**Caregiver preference, December 25, 2026.** Lead with affected rooms and local times. Show observed activity next. Give possible trips with a warning and repeat the relevant warning on an affected pair. Actual time away remains unknown. If the only evidence is two counter readings, say “between these checks” and report counts. Never present those boundaries as the start and end of an outage. A dark view can return scene samples while providing no usable person checks.

Run `python -m experiments.night_replay` from the repository root for a [synthetic preview](../experiments/night_replay.py). Run `python -m unittest discover -s tests -p test_night_replay.py -v` for the [comparisons](../tests/test_night_replay.py). The exercise introduces explicit losses in a fixed UTC night. It uses the [original passage rule](#passage-pairs) without reading or writing any private profile. The [automatic report](#overnight-camera-checks) uses additional evidence. It can preserve warnings about individual minutes. Its in-memory checks are lost on restart. Events alone cannot reconstruct the missing checks or establish when a camera failed.

| Evidence removed from the same invented night | Pairs reported | Sum of gaps | What changed |
| --- | --- | --- | --- |
| None | 2 | 14 min | Both staged trips matched. |
| Hall return | 1 | 6 min | A real return went unseen. |
| Conflicting Study detection | 3 | 23 min | Two different visitors looked like one more trip. |
| Both | 2 | 15 min | The total looked correct. Only one of the two pairs was correct. |

These four counterexamples illustrate failure modes. They cannot measure field accuracy. Compare individual pair times with the [separately labelled routes](../tests/fixtures/routes/README.md). An event-free stretch cannot supply the missing-check times. Before retaining check records, resolve [storage and consent](#when-to-report-elapsed-time) and test restart, room reassignment, repeated local hours and unknown spans. Missing checks on one capability must never erase available lighting evidence. Keep warnings in saved text as well as the paired view.

### Replaying the same activity with different gaps

**Review priorities, December 25, 2026.** After any room and time warnings, answer “What changed?” and then “Which moments should I review?” Lead with recorded changes and times. Keep a short explanation of the strongest example next to the count. Let the reader inspect the rest, including unmatched movement and conflicting sightings. Never infer a change in routine from raw totals alone.

The same [replay](../experiments/night_replay.py) stages identical activity with and without a known loss of Hall checks from 1:37 AM to the end. A full-window comparison yields one pair versus two. Rerunning both on the prefix before 1:37 AM gives one each. Recompute on that input because a later dimming can decide a pair. A last event is **not** proof of when a camera stopped. A cutoff based on event times is a sensitivity check only. Comparable clock times still need comparable placement and usable checks. Keep nights with missing records visible and out of averages.

**Checking another room.** A route can start or finish in that room. Check from the final sighting in the first passage group through the initial sighting in the second, including both endpoints. Show earlier and later observations separately. Label a count based on no overlapping person detection as a count of matches. A missing signal cannot establish absence, identity, a destination or what someone did there.

In the Library example, suppressing person checks while keeping scene checks removes the only relevant sighting without changing the Hall pair. The helper reports unknown or incomplete checks. A recorded sighting remains evidence even with partial checks. Only the invented fixture supplies an exhaustive list of losses. Before making this a caregiver estimate, validate route choices, room overlap, missed checks, stationary detections and timing margins against independent observations. Keep the observed intervals distinct from elapsed time in any room.

**Checks.** On Windows ARM64 with Python 3.12, the original four replay tests and 159-test host suite passed with the first exercise. On `6f1e1ba` plus these comparisons, all eight replay tests and the 163-test suite passed. On December 27, 2026, replay `0a98e52` on `7b49c9a` passed all eight replay, ten passage and eight overnight camera check tests on Windows. Six route benchmark tests passed, with the optional comparison against the separate #32 prototype skipped. The synthetic preview reproduced one pair versus two across the full windows and one each before the cutoff. Neither the saved report nor the live dashboard changed.

## Activity grouping

The [overnight page](../hub/README.md#overnight-activity) groups by room, hour or time proximity. It preserves individual records and never feeds those display groups into a trip estimate.

[Experimental candidates](../hub/episodes.py) are separate. A caller supplies a single route, destination source roles, explicit coverage, ambiguity flags and timing limits. Two route sightings must bracket destination evidence. Require uninterrupted usable spans on each participating source and capability through the return. Reject conflicts, unknown coverage and missing returns. Motion and lighting alone cannot create a candidate. An occupancy interval remains separate from the elapsed time between sightings. Counts use starts in the selected half-open window. Use the same surrounding evidence and coverage for adjacent windows to distinguish an overlap from another start.

The [worked night](../tests/fixtures/overnight/README.md) has 510 of 540 usable hall minutes, two candidates 114 minutes apart, and an isolated hall sighting. The [test](../tests/test_episodes.py) uses a 20-minute maximum span and five-minute link limit for that example only. Removing one return drops the associated passage interval and retains the six-minute occupancy reading. These examples do not validate a household layout, establish identity or choose operational thresholds. The algorithm does not resolve multiple people, direction, reversals or overlapping camera views automatically. Validate against independent marks before use with real observations.


## Passage pairs

The two-room [opt-in review](../hub/README.md#experimental-passage-review) answers a narrower question for legacy data. How many pairs of passage sightings match a specified pattern, and how much time separated those observations? It makes **no** estimate of complete coverage, time spent elsewhere or confirmed trips. [Destination episodes](../hub/episodes.py) still require explicit intervals. No identity or purpose is inferred. The passage can lead to more than one destination. A missed return, a long stay elsewhere, different people and a reversal in the passage are all possible.

[Version 1](../hub/passage.py) uses only individual records in the selected half-open window and a verified origin and passage. Unknown source coverage remains visible. The thresholds are experimental.

1. Combine passage person detections separated by at most 90 seconds. Consider adjacent groups lasting at most two minutes each. Require 2–20 minutes between the last detection of the first and the first of the second.
2. Require brightening at most 90 seconds before and dimming at most 90 seconds after, on the same passage source as the detections. Reject intervening dimming or another brightening after the second group before dimming. Motion lights, manual switches and spill can all change exposure. Neither motion nor lighting alone counts.
3. Exclude an origin person detection in the inner gap, passage motion more than 45 seconds from both inner edges, conflicting direction cues and candidates that would share a group. Do not suppress other rooms' detections even when no motion was recorded. Show origin detections up to two minutes before and after separately. One passage group between origin observations remains outside the count.
4. Sum the inner gaps in milliseconds before rounding. Show the first-to-last spans separately as a sensitivity check. Neither is a bound on time out of the origin. Faster crossings, longer stays, coverage interruptions or a light timing out early may all lose a match. Do not add counts from different windows or mistake no matching pairs for no trips.

**December 25, 2026 · development branch from `1a23b85`.** On Windows, [ten synthetic tests](../tests/test_passage.py) and [five paired API tests](../tests/test_overnight_api.py) passed. Reproduce with `python -m unittest discover -s tests -p test_passage.py -v` and repeat with `test_overnight_api.py`. The cases include repeated local hours, overlapping rooms, alias changes, missing observations, conflicts, threshold edges and avoiding image access. Next compare to independently annotated synthetic routes and any separately agreed observations. Vary the time limits before relying on a count. No field accuracy or production rollout is implied.

## Overnight camera checks

The optional [three-room estimate](../hub/README.md#bathroom-estimate) uses [scheduled checks](../hub/night_checks.py) for a narrower question. Of the observed pairs above, which could fit a bathroom return without evidence of travel through the other room? The timing rule is experimental. There is no identity, bathroom observation or claim of a known destination.

- From 22:00 to 07:00 local time the hub marks one point per enabled source at round start. Busy, missed and deferred slots give no usable result. A timely reading can qualify separately for person detection and scene reporting. Keep positive times on the event clock even when the timeline suppresses a repeat. A scene reply alone cannot rule out a person. A scheduler pause creates no checks.
- Keep the points only in process memory, bounded by 24,000 slots per source and a rolling 12 hours during collection. Allow retries until the daytime buffer clears at 09:00. Restart, source settings changes or a wall versus monotonic time step over one second discard prior points. A changed camera session or time basis flags its minute. Missing, disabled or ambiguous room assignments supply no usable checks. Earlier reports and periods without data are never filled from later counters.
- Report local minute blocks with missing or sparse checks. Merge adjacent blocks with the same warning within a room. A minute needs at least 24 scheduled rounds, no break over ten seconds and a timely start after a gap. A capability needs at least 15 usable results with no break over ten seconds. The resuming minute flags a short interruption across a boundary. These are **screening thresholds for two-second sampling**. A flagged minute may include successful checks. Unflagged minutes may still miss crossings. Neither is a duration measure or a diagnosis of a network or camera fault.
- The [new route review](../hub/route_review.py) compares adjacent groups of same-camera passage person detections. Keep the 90-second join, maximum two-minute groups and 2–20 minute separation. Accept a single light cycle or two separate cycles with a timeout between crossings. Each edge is within 90 seconds. If the light pattern is incomplete, require movement at both ends plus opposite image directions or origin person detections bracketing the pair within two minutes. Light or motion alone cannot form a pair.
- A person detection in the alternative room between the closest sightings, including either endpoint, excludes a pair. Repeated positives count even if suppressed in the timeline. Conflicts, changes of camera session, reused sightings and sustained movement in the middle never support an estimate. Motion near an edge in the alternative room lowers confidence. Motion well inside the gap leaves the route unresolved.
- **Possible** requires corroboration, a complete measurement minute within the gap and sufficient checks throughout. Require person and scene results for the alternative room and scene replies for the origin and passage. A lone light cycle needs additional support. **Worth reviewing** is separate. For example two short light cycles can suggest a return even if usable check history is missing. The morning text keeps outcomes and short reasons. A replay of a previously unpaired report can surface weaker leads only.
- Count only qualifying pairs. With none, report an unknown trip count. Missing checks elsewhere in the night limit how representative any subtotal can be. Repeated detections, several people, lingering, missed passes and camera blind spots remain sources of error. A positive exclusion is evidence about the selected pattern, never proof someone did not use the bathroom.

### Possible outings in a morning briefing

[On-demand review #119](https://github.com/qayshp/AmbientGuardian/issues/119) treats each number as a different question. All use the same individual events and the host clock.

| Question | Window | Interpretation |
| --- | --- | --- |
| When did movement start up again anywhere? | Midnight to 07:00 | Count [household period starts](#reading-the-activity-narrative) after a gap of at least 15 minutes. Include the evening before cutting at midnight. |
| How often did the passage show two bursts with nearby person detections? | Midnight to 07:00 | Count the motion patterns below. Several can fit in one household period. A period elsewhere can have none. |
| How many possible bathroom visits met the original route checks? | 22:00 to 07:00 | Only a saved **Possible** decision qualifies. Otherwise show unknown. A lead, conflicting observation or a caregiver review cannot add to the estimate. |

For a [verified window](../hub/week.py), group [passage motion](../hub/outings.py) separately from person notices. A gap of at least 12 minutes starts a period. Require two bursts no longer than five minutes each, separated by at least two minutes. Each needs a person detection from the same source within 45 seconds of a motion record. Reject conflicting directions, a change of source and interrupted passage checks across the pattern. A pause in motion can include a visible person. Retain a lone trailing motion separately only if it has no nearby sighting and both main bursts qualify. A supported third burst makes the pattern ambiguous.

The optional [photo check](../hub/README.md#check-direction-in-photos) asks a separate question. Did ordered detections cross toward the selected side? The [direction rule](../hub/direction.py) samples up to eight distinct times in each burst of the first 12 patterns, including partial ones. At least two retained images per burst must be available. Identical JPEGs contribute at most once per pair. A clearer crossing needs substantial boxes in opposite outer 35% bands 1–90 seconds apart, one scoring at least 0.50. Thin full-height crops cannot establish it. A limited approach needs three ordered positions with a middle observation or repeated destination evidence and a stronger vote. Only the initial position may be a narrow crop. An opposing crossing, mixed directions, a return alone or insufficient evidence contributes no approach. The later burst is checked independently for a clearer crossing back. A competing room observation stays visible even when a crossing qualifies. The result cannot establish a visit, duration or identity and never revises a saved measure.

The [caregiver comparison](../hub/README.md#bathroom-trip-history) counts distinct reviewable candidates, including excluded and partial leads. It joins a unique sequence to its group or an unambiguous original pair and binds additional motion leads to the ordered events and exact bursts. A shared gallery alone cannot identify a trip. A caregiver's likely count includes only that label. Agreement with the original counts only original possible decisions, excluding replay. Direction agreement uses only caregiver-marked likely trips with a saved direction finding, including inconclusive checks in that denominator. There is no automatic relabeling or change to the reference.

**Partial evidence** stays outside the outing count. One end has at least two nearby detections and the other has repeated motion only. Other activity remains inspectable. Attach each pattern to its original after-midnight group by event time before rounding. This keeps an evening group from becoming a new morning start. Show examples during the pause and flag groups of detections over the original two-minute limit. Never infer a sampled negative, a direction from a missing cue, an identity, a wake-up or time away. The [synthetic comparison](experiments.md#december-29-2026--passage-motion-comparison) explains the trade-off and its limits. Recheck with independently labelled timelines before changing thresholds.

**Original report and corrections ([#81](https://github.com/qayshp/AmbientGuardian/issues/81)).** The immutable download uses the combined motion and person grouping. Its pairs require both signals together in at least one burst. Repeated detections can change those pairs without changing the motion pattern. The briefing replaces only a matching closing sentence about combined pairs when the separate evidence is available. Keep the original fields for verdicts and correction identities. New evidence without an original pair is view-only.

The [synthetic grouping comparison](../tests/test_outings.py) holds the observation times fixed and varies only the gap. A short gap can split a return into separate periods. A long gap can combine two returns into one ambiguous period. Use the same setting across nights. A break of an hour or more between pairs can split the narrative into two time ranges without changing the count. Attach observations and stills only when the current route labels, saved checks and retained tables by room and time agree.

In a new measured report, a pair without a complete lighting pattern, direction or origin support can reach **Possible** only with person and motion evidence at each end, the existing route and coverage checks, and a complete interior minute of sampled negatives in the passage. Require at least 15 usable person and scene results together with no break over ten seconds, away from the 45-second crossing margins. Missing positives in the event list cannot establish this pause. Preserve the other-room veto even for a positive suppressed from the timeline. Archived bursts can help review older reports but cannot recreate that buffer or change a verdict. [Synthetic boundary checks](../tests/test_outings.py).

Reproduce [synthetic checks](../tests/test_night_checks.py) with `python -m unittest discover -s tests -p test_night_checks.py -v`. Read [#32](https://github.com/qayshp/AmbientGuardian/pull/32) as a [held experiment](handoff.md#history-only-integrations) with a [sparse-route failure](https://github.com/qayshp/AmbientGuardian/issues/132). Compare [#68](https://github.com/qayshp/AmbientGuardian/pull/68) for independent route labels and [#69](https://github.com/qayshp/AmbientGuardian/pull/69) for the failure of coarse totals. This pilot does not validate those studies, adopt a persistent check log or establish field accuracy.

### Reading the activity narrative

[The narrative](../hub/story.py) groups only motion onsets, splitting on a gap of at least 15 minutes. The headline counts periods that begin after midnight. The full list includes evening activity. Inspect each period for person and light records within 90 seconds of either end or during the period. These observations do not extend it. Times use the host clock, displayed to the minute. Pause lengths use unrounded observation times. A quarter-hour mark shows motion, person detections, both, light only, or no records in that room. Check gaps remain separate. Neither a pause nor a blank mark establishes rest.

Run `python -m unittest discover -s tests -p test_story*.py -v` (quote the pattern in shells with globbing), then repeat for `test_route_review.py`. With a trusted checkout of [#68 at 6de5c15](https://github.com/qayshp/AmbientGuardian/commit/6de5c15), run `python -m experiments.replay_brief /path/to/checkout`. This executes that checkout's synthetic scorer. The [adapter](../experiments/replay_brief.py) assigns idealized two-second scene checks and person checks outside scripted losses, without inventing repeated positives. These small invented examples expose error modes. They do not measure household accuracy.

### Comparing nights

**Interruptions ([#74](https://github.com/qayshp/AmbientGuardian/issues/74)).** Read the saved minute warnings, never the running process's new totals. For each room show the longest interval with no checks, no usable replies, person checks without scene replies, an incomplete schedule or a session change. Group matching room intervals. A restart can erase checks from 22:00 through the restart, even though events during that period survived. This tells us which evidence is missing. It cannot time the actual outage or identify its cause.

Keep observed motion and individual trip decisions visible. Exclude a night with an explicit interruption from the movement median on either side of the comparison. Withhold a routine estimate when its supporting interval intersects a warning of this kind, including a missing start of the night. An entirely historical report without a checks section still supplies only the older event-based view. Dark scenes with usable motion readings can inform the routine even when person detection is unavailable. Preserve saved reports and previously pinned estimates with their corrections.

Run `python -m unittest discover -s tests -p test_night_checks.py -k reopen -v`. The [disposable restart test](../tests/test_night_checks.py) closes a dashboard, opens the same synthetic SQLite history and settings, pauses scheduling for six minutes, misses one source for a minute and resumes. Two affected pairs remain unresolved and a later supported pair still counts. A second restart verifies the published bytes and the separate correction. Advancing the fixture clock verifies normal expiry. This adds no stored check journal or recovery of pre-restart samples.

[Weekly context](../hub/week.py) normally reads one bounded metadata window per day outside the overnight writer. Resolve each local night independently. For recorded movement use the [same 15-minute grouping](../hub/story.py) as the single-night narrative. Compare the selected count with the median of at least three earlier dates with motion. Include zero starts only if motion was actually observed, for example a movement period continuing across midnight. Gaps require two periods. Missing dates stay in place. Limited or unknown coverage can bias comparisons even on dates with many records. No sleep estimate, trip rate or change alert follows from these observations.

Read decisions from verified saved reports. A qualifying legacy replay may add review leads only. Archived activity without a decision cannot establish an estimate. Skip expired, incomplete, unhealthy or oversized windows, and withhold a comparison row if saved totals or time tables disagree with retained events. The saved file still stands. Reproduce with `python -m unittest discover -s tests -p test_week.py -v` and [browser checks](../tests/browser/morning.py).

**Time between starts.** Count a household period once, using its first motion, after grouping across the entire window. Subtract consecutive starts between midnight inclusive and 07:00 exclusive in elapsed time. Compute the median before rounding to the nearest minute. On a clock-change night, show the UTC offset beside each time. Do not use evening starts, motion that continues over midnight, partial gaps at the edges, person-only sightings or the separate passage rule to infer another start. The longest gap still uses the *last* motion in a period and first motion of the next across the full night. For example, motion at 01:00, 01:10 and 02:00 gives 60 minutes between starts and a 50-minute gap.

The optional supplement requires at least two starts. Withhold it for an explicit interruption even when the observed count is still useful. A row with unknown coverage can show observed intervals with its warning. The seven-day comparison is descriptive. It cannot establish a personal reference, regular sleep cycles or the number of awakenings.

**December 28, 2026 · Timing change based on [d817c14](https://github.com/qayshp/AmbientGuardian/commit/d817c14c78afa4eae133c463daa5a5354dc9e384).** On Windows the 12 weekly tests passed, including clock changes, interruption and rounding cases. The host suite ran 347 tests, with two skips for link privileges and an optional route combination. The [browser suite](../tests/browser/morning.cjs) passed against a disposable archive. A separate read-only preview overlaid the candidate code on three retained briefings in Chromium and WebKit at 320, 390 and 1200 pixels. Intervals opened in order, the interrupted example withheld spacing, and the original passage and trip results stayed unchanged. These checks did not install the change or verify it on a physical phone. Next, exercise the dated report after an approved rollout. Keep the previous text downloads and report settings unchanged.

### Fixed reference

The [compact comparison](../hub/nightly_numbers.py) has stricter eligibility than the on-demand week. Version 1 requires a verified saved report matching retained event totals and the hourly and group breakdown, a healthy archive, three identified rooms, and a regular nine-hour night. At least one movement must be recorded somewhere in the window. A night with no motion has unknown activity. A night with only evening movement can have zero new starts after midnight. The same [grouping and timing](../hub/story.py) supply both views.

For the two-second schedule each room needs at least 14,580 scene replies out of 16,200 nominal checks. Allow up to 27 minutes of sparse scene replies per room. Any explicit interruption, unknown warning, missing checks section or clock-change night disqualifies the date. Low contrast alone can limit person detection while motion remains available. Recorded periods and gaps on interrupted nights remain visible with a warning. Spacing is withheld. These thresholds are design choices for comparison, without field calibration.

Freeze the first 14 qualifying mornings in chronological order. The recent window takes the selected and six earlier calendar dates, excluding any reference dates. Missing dates stay missing. Each metric needs four usable nights for a median, each night contributes once and the reference only appears after all 14 dates qualify. The middle half uses the medians of the lower and upper halves, excluding an odd middle value. A past morning cannot see future reference nights. These are descriptive movement measures, without a clinical threshold or inference of sleep, cycles or trips.

Stable room and source IDs survive renaming. A changed assignment, source set, verified layout start or method pauses comparisons. Physical camera moves without a configuration change cannot be detected automatically. Mark changes and explicitly [start a new reference](../hub/README.md#nightly-numbers-and-fixed-reference). Bump the method version when the window, cadence, grouping or quality definition changes. Keep old numbers separate.

### Estimating routine changes

[Routine estimates](../hub/routine.py) use individual events in the hub's local 18:00–08:45 window. For bedtime and morning start, group motion before separating evening and morning so a period crossing 22:00 or 07:00 keeps its original onset. Require a person detection in the same room within 90 seconds of at least one motion record in each qualifying period. Count distinct active minutes to reduce the influence of bursts. These thresholds are provisional. No labelled sleep or wake times informed them.

**Bedtime.** Take the last run spanning at least 15 minutes with motion in at least six minutes and ending from 20:00 to before 01:00. A run continuing through 01:00 disqualifies an earlier pause. Require a gap of at least 60 minutes and another recorded movement before 07:00. Missing later evidence, a short gap, or expired evening history leaves the time unknown.

**Bedroom arrival** is independent of quiet periods. Use the three-room profile's verified stable IDs. Its origin must be the bedroom. Search from 18:00 to before 04:00 in hub time, falling back to 22:00 if earlier records or layout verification are missing. Withhold the estimate when the layout is invalid for the night.

1. Require ordered person sightings in the other room, passage and bedroom, at least one two-second sampling interval apart. Require motion within 90 seconds of each of the first two sightings in its own room. Light alone and repeated stationary detections cannot establish a crossing.
2. Allow up to 20 minutes overall for a stop en route, with the last passage approach within three minutes of the bedroom sighting. Count only the start of a new bedroom sequence after more than three minutes without a bedroom hit. A bedroom hit during the approach also prevents using that sequence.
3. Use the bedroom sighting time for a single qualifying sequence. Withhold the estimate for competing approaches, motion-supported person detections in the other room in the next three minutes or coverage loss during the approach. Flag continuing passage sightings. The evidence cannot identify a person, confirm a destination along the way or establish that anyone stayed.

**Morning.** Wait until 08:45. From 04:00, look for a period spanning at least eight minutes with motion in four or more minutes, at least an hour after an earlier such period ended. Shorter excursions can occur in between. Take the latest qualifying restart that either spans 30 minutes with eight active minutes, or is followed within 75 minutes of its end by a second qualifying period with at least 30 minutes across the two. A sustained period must reach at least 06:45 to avoid treating an isolated early outing as the day’s start.

**Coverage.** An explicit missing scene feed, session change or internal measurement loss overlapping the decision window prevents the estimate. Five or more distinct minutes of sparse scene readings do too. Check the evening period through the next motion, the interval from departure sighting to bedroom sighting, or the hour before a morning candidate through its supporting activity. An unmeasured prefix or an older archive cannot establish that cameras were working. A low-contrast person result alone does not invalidate scene readings. All estimates remain uncertain.

**Isolation.** On a failed extended read, retry the original 22:00–08:45 window and withhold bedtime. Keep the existing retention rules, filenames, alerts and report bytes. Run `python -m unittest discover -s tests -p test_routine.py -v` and the weekly and browser checks above. Test activity across clock boundaries and explicit losses before changing thresholds.

Compare [caregiver corrections](../hub/README.md#correcting-times) against the first saved estimate for each edited field. The seven-night median uses absolute differences in elapsed minutes and excludes unknown estimates. A caregiver may choose to correct only surprising nights. This measure describes the edited sample and cannot establish typical model accuracy. Separate a change of room from settling down, especially when someone may settle in a shared room or several people are present. Corrections do not train the estimator. Run `python -m unittest discover -s tests -p test_corrections.py -v` with disposable data.
