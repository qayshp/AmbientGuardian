# Morning briefing work · December 31, 2026

The hub saves a text report for 22:00–07:00. The caregiver viewer adds comparisons, reviews and a follow-up through 08:45 from retained evidence. Times below use the report's local clock. All examples are invented. The code references and reproduced cases use [1e25d4d](https://github.com/qayshp/AmbientGuardian/commit/1e25d4d23cf9b762a221f07780c5e159629a25ed). In three-room examples A is the origin, B the passage and C the alternative route.

## Choose one issue

Start from [current main](handoff.md#establish-the-current-state), read [AGENTS.md](../AGENTS.md) and check the linked issue and [open PRs](https://github.com/qayshp/AmbientGuardian/pulls) for newer decisions or overlapping work. Each issue owns its acceptance criteria. These notes give a starting test and the boundaries between changes.

| Work that can start with fixtures | Coordinate before integration |
| --- | --- |
| [#138 · Missing replies](#138) | Share the room and interval warnings with [#139](#139), [#144](#144) and [#146](#146). |
| [#140 · Outing explanations](#140) and [#143 · Matching reviews](#143) | Agree on exact event pairs first. Let #143 own review identity and #140 explain the matches and omissions. |
| [#144 · Routine boundaries](#144) and [#139 · Opening account](#139) | Work from fixtures. Connect the account to verified coverage and routine outputs. Leave a separate place for current status from [#137](#137). |
| [#146 · Phone layout](#146) and [#147 · Morning passages](#147) | Integrate layout after #139 and #143. Build morning review on #140, #143 and #144. Coordinate edits to [briefing.js](../hub/web/briefing.js) and [week.py](../hub/week.py). |

**Reserved for local work only** · [#137 · Source outages](#137) and [#145 · Stationary detections](#145). Neither blocks a synthetic rehearsal. Event timeline work [#141](https://github.com/qayshp/AmbientGuardian/issues/141) and [#142](https://github.com/qayshp/AmbientGuardian/issues/142) is separate.

**For all seven transferable issues**, use invented data and new disposable storage. No pilot access, credentials, household records, devices, new collection, permissions, external delivery or deployment. Preserve original reports and downloads, individual events, existing reviews, [expiry and viewer permissions](privacy.md#morning-snapshots). Never infer identity, destination, sleep or safety from a gap or a detection.

Use the [Python 3.12 setup](../CONTRIBUTING.md#host-baseline). From the root run `python -m unittest discover -s tests -p test_night_checks.py -v` with the relevant filename below, then `python -m unittest discover -s tests -v`. For viewer changes follow the [browser setup](../CONTRIBUTING.md#browser-checks) and run `python tests/browser/morning.py`. Update [affected guidance](../CONTRIBUTING.md#maintain-the-record), run `python tools/check_docs.py` and return the tested revision, changed paths, before and after results, skips and remaining uncertainties.

## 137

**[P0 · Source outages](https://github.com/qayshp/AmbientGuardian/issues/137) · Local only.** The [camera panel](../hub/README.md#sample-quality) uses [source health](../hub/rooms.py) without changing [retries](../hub/dashboard.py). Keep the [live receipt clock](coverage.md#camera-updates) outside the saved briefing and its coverage calculations.

In a fixture stall source A while B advances. Show A's last good time and zone, elapsed gap, retry state and unknown cause on the overview and timeline. Distinguish a brief delay from a source that has never reported, a disabled source or an intentional stop where observable. Stale repeats and reconnection alone leave A interrupted. Fresh scene-only replies restore that capability alone. Preserve historical sightings and events. Date current status separately from saved interruptions even on an older briefing.

Run [source retry tests](../tests/test_source_retry.py) and the [timeline and morning browser checks](../CONTRIBUTING.md#browser-checks). [Optional notices](coverage.md#optional-camera-notices) are a separate opt-in under [#149](https://github.com/qayshp/AmbientGuardian/issues/149). No messages, automatic starts, reminder changes or field tests under this brief.

## 138

**[P0 · Missing scene replies](https://github.com/qayshp/AmbientGuardian/issues/138).** In [`_quality`](../hub/night_checks.py) supply 30 slots two seconds apart, one usable person check and zero scene replies. The result was “Limited person and scene checks.” With 16,170 scene replies that night and two healthy peers, [`quality`](../hub/nightly_numbers.py) returned `ok`. Require an interruption for that room and minute. Keep the usable check. With 13 qualifying dates, this night must leave progress at 13.

Exercise zero, sparse and healthy replies independently for each capability, cross-minute gaps, missed schedules and changed sessions. Healthy scenes alone can still support movement. Round-trip through [report text](../hub/morning.py), `saved_checks`, [browser parsing](../hub/web/snapshot.js), briefing warnings and the week. Keep observed movements visible and withhold interrupted spacing. An old combined warning cannot establish whether scene replies were zero. Document how ambiguous dates are handled and follow the [method version and fixed reference rules](coverage.md#fixed-reference). Preserve pinned dates across reopen.

Extend [test_night_checks.py](../tests/test_night_checks.py), [test_nightly_numbers.py](../tests/test_nightly_numbers.py) and [test_week.py](../tests/test_week.py).

## 139

**[P1 · Opening account](https://github.com/qayshp/AmbientGuardian/issues/139).** Use [`movement_timing`, `interruptions` and `followup`](../hub/story.py) in the dated view. Keep [`narrative`](../hub/web/briefing.js) separate from the original text. Lead with the most consequential interruption by room and time. Give observations in order and explain the [three different counts and windows](coverage.md#possible-outings-in-a-morning-briefing).

Motion at 00:10, 00:25 and 02:00 gives three starts and a 95-minute gap under the default 15-minute split. Add a 01:00–01:20 interruption in A and scene-only coverage in B. Qualify that gap with the overlapping evidence. Keep the observations when the route or routine is unknown. At 07:20 label follow-up through 07:20 only. Compare fully sampled, empty and partial variants against the week and unchanged download in [test_story.py](../tests/test_story.py) and the [phone rehearsal](../tests/browser/morning.py).

## 140

**[P1 · Explain unmatched outings](https://github.com/qayshp/AmbientGuardian/issues/140).** Trace [`periods`, `matched_pairs` and `outing_evidence`](../hub/outings.py) against [person groups](../hub/passage.py) and [`assess`](../hub/route_review.py). Explain each movement candidate and each saved decision once, including partial, excluded, ambiguous and unavailable cases. Show the actual burst duration, rule and matching evidence. Separate the motion pause from the inclusive interval between inner sightings. Place other-room evidence before, within or after the applicable interval.

Use [the passage cases](../experiments/passage_motion.py) around `brief-limit` to build a regression. Keep adjacent person sightings within 90 seconds and vary total span across 119, 120 and 121 seconds. Only 121 fails the duration rule. Compare a trailing motion alone with a later isolated person detection. Show regrouping, shared groups and missing checks without changing thresholds or recreating lost check evidence. Keep [#132](https://github.com/qayshp/AmbientGuardian/issues/132) separate.

Check [test_passage_motion.py](../tests/test_passage_motion.py), [test_outings.py](../tests/test_outings.py) and [test_route_review.py](../tests/test_route_review.py). Preserve independent controls on reviewable leads without a decision. The [viewer guide](../hub/README.md#passage-and-room-evidence) and [coverage guide](coverage.md#possible-outings-in-a-morning-briefing) distinguish these from single observations.

## 143

**[P1 · Match reviews to exact pairs](https://github.com/qayshp/AmbientGuardian/issues/143) · [PR #153](https://github.com/qayshp/AmbientGuardian/pull/153).** On one passage source put motion at 01:10:00 and 01:14:00 and person detections at 01:10:05, 01:11:05 and 01:14:01. A competing room sighting at 01:10:30 lies in the motion pause and precedes the saved 01:11–01:14 interval. At `620e083` the catalog separated the leads but the viewer copied the saved label onto the motion row. A legacy 01:10:05 boundary could also move to 01:10:15 without losing the match.

**Integration guide for #140, #146 and #147.** Use the [matching rules](coverage.md#possible-outings-in-a-morning-briefing) in [the catalog](../hub/trip_history.py) and the following fields from [the selected report](../hub/week.py).

- `patterns[i].key` locates a surrounding group. Only `reviewRef` links a motion row to a correction. Follow the canonical first reference of its review item. `tripN` identifies a decision, `passageN` a group and `motionN` an independent movement candidate. Check the history entry's ID and index together. Keep reconstructed decisions outside original counts.
- `stills.motionN` belongs to that motion pattern and `stills.tripN` to resolved decision boundaries. Keep missing photos unavailable. Never substitute a shared gallery. Never serialize the internal `_exact` mapping.
- A direction check is temporary until Save. The offer, lookup and save must agree on the same history slot even if every available photo is unchanged. Preserve overnight slots when adding another window. Keep candidate counts and reviews separate across windows.

**December 31 verification.** On [70e94e0](https://github.com/qayshp/AmbientGuardian/commit/70e94e0c0e811927806ec7b287e3c9b7c56f8412), Windows Python 3.12 ran 525 tests with 523 passing and two expected skips for Windows symlink privileges and the optional route experiment. Chrome and Playwright WebKit passed the [morning rehearsal](../tests/browser/morning.py), including current and legacy reports at 390 × 844. Inputs were synthetic with public fixture images. Withholding stills on reload simulated photo expiry. [Store tests](../tests/test_trip_history.py) exercise expiry with a controlled clock. No field data, device test or deployment.

To resume, run `python -m unittest discover -s tests -p "test_week*.py" -v` including [legacy cases](../tests/test_week_pairs.py), then `python tests/browser/morning.py --pairs` with the [browser prerequisites](../CONTRIBUTING.md#browser-checks). The selected photo, direction jump and edit must stay with the same candidate after reload. In the legacy case a changed boundary must invalidate a pending save and preserve the original text. Repeat the full rehearsal after integrating other briefing work. Update the hub and viewer together in any separately approved rollout.

## 144

**[P1 · Routine boundaries](https://github.com/qayshp/AmbientGuardian/issues/144).** In [`_morning`](../hub/routine.py) use corroborated runs at 02:00–02:08, 05:00–05:30 and 08:00–08:08 with motion every two minutes. The last run revived a 05:00 estimate. Expect unknown. Evaluate each restart with only its related activity. Keep valid extended and repeated runs, testing either side of [60 minutes, 75 minutes and 06:45](coverage.md#estimating-routine-changes).

In `_arrival`, a motion-supported approach through C and B at 03:57 and 03:58 reached A at 03:59. A motion-supported sighting back in C at 04:01 was ignored. Expect unknown. Check the full three minutes after entry for conflict and coverage loss while admitting no new arrivals from 04:00. Include earlier controls and corroborating or missing follow-up.

Extend [test_routine.py](../tests/test_routine.py), [test_week.py](../tests/test_week.py) and the phone rehearsal. Distinguish first motion, a short excursion and sustained activity. Keep settling, arrival, morning start and corrections separate.

## 145

**[P1 · Recurring stationary detections](https://github.com/qayshp/AmbientGuardian/issues/145) · Local only.** Private visual interpretation needs separate authorization. Start with [test_still_review.py](../tests/test_still_review.py) and invented boxes. Compare a stationary object and a seated person with identical positions. Both can recur. Count how often genuine stillness gets flagged, then vary motion, exposure, overlapping views, camera angle and missing or expired images.

For an authorized review use a bounded selection under [existing photo access and expiry](privacy.md#on-demand-photo-review). Separate recorded detections from [local replays](../hub/still_review.py). Show times, normalized boxes, motion support, scene changes, missing opinions and individual examples. Record limits before proposing estimator changes. No automatic dismissal, masking, identification, camera changes, added retention, network inference or altered route decisions.

## 146

**[P2 · Phone layout and room chart](https://github.com/qayshp/AmbientGuardian/issues/146).** In [`activityChart`](../hub/web/briefing.js) show the same empty quarter-hour with usable person checks, scenes only, missing replies and unknown measurement. Distinguish the four in the legend and keyboard-readable text as well as visually. Retain actual signals during partial interruptions.

Keep warnings and #139 first, then the chart and follow-up. Keep review, corrections, direction and seven-night access prominent. Collapse diagnostics and alternate groupings. In [numbers.js](../hub/web/numbers.js) show qualifying dates out of 14 and exclusion reasons while building. Omit empty comparisons. Check dated links and return from photos in [app.js](../hub/web/app.js).

Compare scroll distance to the chart and review controls before and after at 320, 390 and desktop widths in the [browser rehearsal](../tests/browser/morning.cjs). Include sparse, interrupted and complete nights, large text, keyboard focus, screen-reader labels and the original download. Report any untested assistive technology.

## 147

**[P2 · Separate morning passage review](https://github.com/qayshp/AmbientGuardian/issues/147).** Extend [`comparison`](../hub/week.py) and [`followup`](../hub/story.py) using existing events. [`NightChecks.begin`](../hub/night_checks.py) stops collecting at 07:00. [`motion_pairs`](../hub/outings.py) returns an empty list without checks. Treat this as unavailable. Never pass invented empty gap lists to unlock the estimator. Surface observed patterns separately with contrary evidence, photo availability and reasons support is insufficient. Show actual bounds through the earlier of the observation cutoff and 08:45.

Proposed ownership follows the first burst. A 06:58–07:03 sequence appears as crossing the boundary, with context and no new overnight count or duplicate morning lead. A new start exactly at 07:00 belongs to morning. Exclude 08:45 and leave an unfinished 08:44 sequence unresolved. Test a clock-change date, partial data, unavailable records and a gap. Only show a measured zero with sufficient evidence.

Scope [review identities](../hub/trip_history.py), [direction plans](../hub/direction.py) and [saved changes](../hub/report_store.py) to the window and exact evidence. Test explicit save, clear, later arrivals, expiry and stale edits in the week, trip history and browser fixtures. Compare overnight bytes, totals, prior edits, weekly rows, fixed reference and [reminder schedule](../tests/test_morning_notice.py) before and after. Document the separate window and evidence limits.
