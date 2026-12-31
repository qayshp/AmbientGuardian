# GuardianHub on a conventional computer

Use the [host baseline](../CONTRIBUTING.md#host-baseline) from the repository root. The optional diagnostic window uses Tk and a graphical session. Run `python -m hub.guardianhub --demo --window` in the activated environment.

Close the window to stop. For a short terminal run use `python -m hub.guardianhub --demo --count 5`. For machine-readable output add `--json`. The first synthetic node replays an upright person twice, a cat and an occluded photographer. The second deliberately repeats its capture sequence. Identical photo bytes can count as new fixture captures when the fixture publisher advances its counter. This exercises consumer behavior only.

![Actual public fixture diagnostics](diagnostics-public.png)

For an authorized private node, configure a per-node token in your process environment and save the following JSON outside the repository in a private folder. The examples use `../private/nodes.json` relative to the repository root. Substitute the loopback port of your established private forward. Use `python -m hub.guardianhub --config ../private/nodes.json --window`.

~~~json
{"sources":[{"id":"clock-a","url":"http://127.0.0.1:18191/v1/frame","token_env":"AMBIENTGUARDIAN_NODE_TOKEN"}]}
~~~

Start the device through its visible caregiver flow. Confirm who is in view and where the transport carries frames. Close the hub and stop monitoring on the device to roll back. Remove only forwards created for the experiment. No listener or service is installed on the computer. Keep the pilot's private configuration separate from disposable tests.

The diagnostic defaults to the bundled NanoDet model. The [benchmark](bench.py) defaults to HOG. Both use a five-second default age bound in the [reader](core.py). The dashboard uses NanoDet with a two-second age bound. Compare usable results under matching limits. Use `--backend hog` to reproduce the older pedestrian-detector baseline. Add `--hybrid` to a motion-capable source to shorten the next polling interval to 0.5 s after a fresh frame with motion. The default periodic interval is 2 s. Static people still get checked on startup and at every periodic poll. A brief motion pulse entirely between polls can be missed. Add `--activity` for experimental detector transitions and elapsed low-scene-change duration per source. Those summaries describe the measured scene and have no clinical interpretation.

## Local room dashboard

This computer dashboard is the current pilot. [Automatic morning reports](#automatic-morning-reports) can preserve overnight records locally. The timeline cannot establish continuous coverage, visit counts or durations. Use disposable data for [report work](../docs/tasks.md) and [supervisor recovery tests](../docs/dashboard-supervision.md). Never open the live archive for a demonstration.

Start with the [isolated camera-free rehearsal](../CONTRIBUTING.md#isolated-dashboard). The demonstration cycles through eight-second phases with public photographs, overlapping and separate room sightings, usable negatives, loss of connection and recovery.

Open the address printed at startup. The [configured pilot](http://localhost:8765/) defaults to port 8765 and the [isolated demo](http://localhost:8876/) uses 8876. On first use, click **Choose key file** and select the private viewer file named in the hub’s startup output, or paste its key. Refreshing the page or opening another tab at that address keeps the browser signed in. **Lock dashboard** revokes that session across tabs. The hub also expires sessions after 12 hours and when it restarts. The original `127.0.0.1` address still supports the key file and refresh. Each address has its own browser session.

To set up a passkey, sign in with the viewer key at `http://localhost:8765/`, then open **Room overview → Device settings → Add a passkey**. Complete your browser’s prompt, for example with Windows Hello or a compatible security key. On later visits, select **Unlock with a passkey** at the same address. Keep the viewer key as a recovery method. Setup and verification take place locally. If your embedded browser cannot open the prompt, open the same address in a standalone browser. [How browsers use passkeys](https://developer.mozilla.org/en-US/docs/Web/API/Web_Authentication_API)

For paired clocks, use `python -m hub.dashboard --config ../private/nodes.json` with the source format above. Open **Device settings** to name each device, assign its room and include it in the pilot. **Save settings** persists this configuration on the computer. Excluding a device stops future reads from it. Stop an active camera on the device itself. When using multiple browsers, reopen settings if another viewer saved a change first.

In **Device settings**, edit the room's name under **Room names** to rename it. To move a device, choose a different room in that device’s room selector. Use **Add room** if the destination is new, then **Save settings**. A rename updates the room name on earlier timeline entries, filters and still captions. Moving a device changes the room on future events. Each earlier entry stays linked to the room where it occurred.

The dashboard looks up current room and device names by their IDs. Older archive entries use their recorded room names as the initial room IDs. Each distinct recorded name starts as a separate room. If a source is removed from the configuration, its events display the device name recorded at the time.

When two room names refer to the same physical room, open **Device settings → Merge rooms**. Select the **Old room** and the **Keep room**, then choose **Merge rooms and save settings**. The timeline filter for the kept room includes events recorded under either ID. The kept name appears on those events and any still captions. Devices assigned to the old room join the kept room. The archive retains the original room IDs, timestamps and stills.

The hub starts a sampling round every two seconds. Device cards update as results arrive. The room summary waits for the round to settle and accepts evidence up to two seconds old. **Current evidence** can name the only room with a fresh positive even if its peer reports unavailable. A source that overruns its sampling deadline becomes unknown while the other can continue. Zero or multiple distinct rooms with fresh positives yield **Current location unknown**. Multiple devices in the same room count as one room.

The **Motion and light feed** column shows whether the device is reporting fresh scene measurements. A room can show **Reporting** while the person detector reports **Too little contrast**.

From **Room overview**, select **Event timeline**. It combines events from all rooms, newest first, and shows the observation time, room and device for each event. Use the room and event type filters together to narrow the list, for example to see only dimming events in one room. You can bookmark `/#timeline` on your paired dashboard. [Open the timeline on the default local port](http://localhost:8765/#timeline)

The hub records a person notice on the first qualifying positive for a source session and on a positive after a usable negative or state reset. Repeated positives and unknown results alone add no new person notice. The overview can update with each positive. [Event logic](events.py) · [Tests](../tests/test_events.py)

The timeline groups consecutive person notices from the same device and room when each is within two minutes of the previous one. A group shows its first and last detection times and its count. Any intervening event, including one hidden by a filter, or a longer gap starts a new group. **View still** opens the newest available original image in the group. Select **Show individual sightings** for every timestamp and available still. Grouping also applies to earlier history. The count represents saved notices. The range alone cannot establish continuous presence or identity.

**To scan a busy day**, choose a room and set **Timeline view** to **Activity periods · 2 min gap** or **5 min gap**. Start with five minutes for a broad search and try two to separate nearby bursts. Open a period to see its events or tap **Browse photos**. **Next** goes to an older available photo in that period. **Previous** goes newer. In either view, **View still** opens beneath the selected entry. **Close still** or Escape returns to that entry. Only the selected still loads. If a request fails, retry in place.

Periods use individual events matching the filters, newest first, separately for each historical room and local calendar day. Consecutive matches exactly at the gap stay together. Hidden events neither split nor connect them. Repeated stationary sightings can extend a period. The span runs from the earliest to latest loaded event. **May continue on older pages** means **Load older events** could extend that period. The timeline view does not change stored events, overnight estimates, retention or permissions.

Localized movement and sustained brightening or dimming of the view each keep their own entries. Curtains, pets and camera auto-exposure can also change the scene. Direction of travel and who caused a change require further evidence.

![Public fixture rehearsal showing a motion event, its matching still, and the time and room for four recent events.](activity-public.png)

The demo moves a colored rectangle across the public Chelsea cat photograph and changes the image brightness. [Fixture credits](../tests/fixtures/README.md)

### Sample quality

Open **Camera updates** above Room overview, Event timeline or a morning briefing. It covers all devices even when the timeline is filtered. The header names cameras missing updates, shows elapsed time during a gap and briefly calls out a gap ending. Expand it for the last accepted update in your local time zone, retry information and the most recent recovery. If two devices share a room, the summary includes the device names. A working connection, a frozen image or a different camera reporting cannot end a gap.

**Delayed** means one or two missed checks. **Updates unavailable** means at least three. A device with no usable reply this session has no known start time for the loss. **Motion and light only** can mean the view is too dark to check for people. **Disabled** means excluded in settings. A local Stop can look like a connection failure. Check the device before assuming a cause. The [timing rules](../docs/coverage.md#camera-updates) describe how to read these estimates.

An older briefing still describes the saved night. The separately dated header answers what is happening **now**. [Camera alerts](#camera-alerts) require a separate opt-in. The morning reminder is unchanged.

**Waiting for the next camera check** means a previously usable result expired. A working camera can show this between replies. **Current location unknown** stays in place if conflicting detections expire one at a time. Only a new unambiguous hub result can name a current room. **Last seen** keeps its original time.

For a slow source, compare [usable checks and current results](../docs/coverage.md#usable-checks-and-current-readings) before changing settings. The optional [timing breakdown](../docs/coverage.md#where-a-frame-spends-its-two-seconds) measures stages on the local hub without another camera request.

**Room overview** flags a [sample gap](../docs/coverage.md#source-interruptions) after three consecutive checks with neither a usable person result nor a valid scene reply. The device row shows the last usable reply and retry delay when known. For one minute after the first usable reply, it shows the previous gap length. Expand **Sample quality since startup** to see the longest run, skipped retries and how many gaps have ended. A scene-only recovery can leave person evidence unknown. Leave an unavailable device in the roster.

In **Room overview** expand **Sample quality since startup**. Each enabled device has separate counts for settled checks, usable person results, valid motion and light replies and missed deadlines. Low contrast can make person detection unusable while a scene reply is valid. A usable negative counts as a person result. A retry can consume a check without returning either result.

**Checks without either result** breaks down checks with no usable signal. For example, a late request can cost one check at its deadline and a second if the previous worker is still busy. A repeated frame, an image already too old on arrival and one that expires during processing or before recording need different investigations. Low-contrast checks that still returned scene information appear separately. These session totals are diagnostic clues. They cannot establish a Wi-Fi outage or tell you how long a room was empty. See [counting rules](../docs/coverage.md#source-interruptions).

These counts live in memory, reset on hub restart or a device settings change, and exclude checks still in flight. A settings change can interrupt a pending check on another device. A frame that might predate a move or re-enable cannot establish presence in the new assignment. The counters do not measure elapsed coverage. See [measurement and limitations](../docs/coverage.md).

### Overnight activity

Unlock the dashboard and select **Overnight activity** (`#overnight`). It opens the most recently started 10 PM–7 AM window, dated by its **starting day** in the browser's time zone. For another night, change the date or hours and select **Show report**. An earlier end time means the next day. The start is included and the end excluded. Clock changes can make a night shorter or longer. Repeated local boundary times use the first occurrence. Choose another time if a boundary falls in a skipped hour.

Select a signal to see matching rooms. Expand a room to inspect times, device labels and any recorded doorway direction. Each total counts individual records, including repeated person detections. Motion includes ordinary and doorway movement. A brightness change can have several causes. These records cannot identify who moved, who touched a switch, how often someone got up, or whether someone slept.

Under **Group records**, switch from rooms to local clock hours or to records near each other in time. Repeated hours with different UTC offsets stay separate. A new time group starts when the gap between consecutive **selected** records exceeds two or five minutes, whichever you choose. Filtering can therefore change the groups. A chain can last hours. Expand it to inspect individual records and switch to clock hours for a smaller view. The gaps are browsing choices only. A group has no associated person, trip count or known occupancy duration.

The report is an on-demand snapshot through the displayed update time. Select **Show report** again to refresh it. It reads [retained metadata](../protocol/README.md#dashboard-history) without requesting stills or storing another report. A session-only demo has a short history. Storage limits and the rolling retention cutoff apply. **Coverage unknown** means the archive has no reliable intervals of usable observation. An empty report cannot establish inactivity. There is no scheduled delivery.

### Experimental passage review

Use only when an operator has verified that entering or leaving the selected room requires crossing a particular shared passage. Keep the configuration in a private file outside the repository. The two values are **room IDs** from the dashboard settings, never device IDs or inferred from names. Use the first verified time for this layout with an explicit UTC offset. For example, a synthetic layout could use

```json
{"origin":"room-a","passage":"room-b","since":"2030-05-01T18:00:00+00:00"}
```

Add `--morning-route /absolute/private/route.json` to the dashboard command with persistent history, or pass `morning_route=Route.load(path)` from [hub.passage](passage.py) in an authorized host. Off by default. This option reviews metadata and cannot enable a camera. Enable [automatic reports](#automatic-morning-reports) independently to include it in **new** snapshots. Existing saved files are immutable. Remove the option to stop generating new reviews. Historical downloads remain private through normal rotation.

Review a completed window under **Overnight activity**. Observed room times come first. Possible trips count [pairs of sightings](../docs/coverage.md#passage-pairs) that fit one experimental rule. The subtotal measures gaps between observations. **Total time away remains unknown.** A longer stay in another room, two people or a missed crossing can change the interpretation. Check the individual events below. Signal filters never change the review.

### Bathroom estimate

For an automatic morning report, an operator can add `"other_room":"room-c"` to the private route file above. Use three distinct stable room IDs. Verify that each room has a single enabled camera, that a bathroom trip requires crossing the passage twice, and that the alternative route passes the third camera. Use the date when that layout was verified. Leave the key absent for ordinary two-room reviews. Recheck the map after moves, room merges or camera changes. Remove the key and restart the host to turn off the additional review. Existing snapshots keep their original format.

The **saved briefing** puts camera limits and the short account first, then the room chart and morning follow-up. Motion records at least 15 minutes apart start separate periods. The summary counts periods starting after midnight and describes gaps between recorded movements. Sleep, wakefulness and time away remain unknown. Tap a room on the 15-minute chart or use the arrow buttons to inspect the same time across rooms. The selected interval names affected cameras and states check coverage in words.

The chart separates **usable person checks**, **scene-only coverage**, **missing replies** and **unknown measurement** by label, color and pattern. A recorded signal stays visible inside an interrupted quarter-hour. Older saved snapshots without per-quarter-hour checks appear as unknown measurement. Expand **Text summary of room activity and coverage** for coverage runs and recorded signals as text. A blank column does not establish inactivity; missing or unknown coverage leaves it incomplete. Movement, possible outing and bathroom estimates keep their separate time windows. Corrections, route review and trip history stay reachable before **Last 7 nights**; raw totals, two- and five-minute groupings, hourly totals and detailed periods are collapsed under **Raw totals, hourly counts and alternate groupings**.

The [route review](../docs/coverage.md#overnight-camera-checks) separates possible bathroom returns with supporting checks from weaker pairs **worth reviewing**. For example, a light might turn off and come back on between crossings. A person on the other route between the closest sightings excludes that pattern. The report explains conflicting evidence and never adds review leads or unresolved pairs to the estimate. Do not interpret an unavailable estimate as zero visits.

**Overnight at a glance** shows three separate measures on eligible mornings. Movement periods count activity across all rooms. Possible outings count [two short bursts of passage motion](../docs/coverage.md#possible-outings-in-a-morning-briefing) with a nearby person detection at each end. Both count starts from midnight to 07:00. The bathroom estimate uses the saved 22:00 to 07:00 route checks. One movement period can contain several possible outings or none. These counts overlap and cannot establish wake-ups. Changing the 2/5-minute detail selector leaves all three unchanged.

This review uses [short-lived checks](../docs/coverage.md#overnight-camera-checks) already made by the dashboard. Restarting the hub loses earlier check results. Earlier events remain, so a positive sighting can still exclude a pair. The manual **Show report** query reads events alone. It cannot reproduce the extra evidence in an automatic snapshot. No camera, schedule, image policy or reminder text changes with this option.

Renames follow current labels. Moving a camera leaves past events in the original room. Merges use the retained room ID. If a layout changes, stop using the old route and verify both rooms and a new start time before opting in again. A window starting before that time, a missing room, merged endpoints or degraded history withholds an estimate.

### Automatic morning reports

Opt in by adding `--morning-reports` to a dashboard with persistent history, or by passing `morning_reports=True` to `Dashboard` in a supervised host. Off by default. The running dashboard checks every 30 seconds. No browser, separate scheduler, mail account or Internet connection is needed. Keep the host clock and time zone correct.

- At 07:01 host time, save the previous 22:00 through 07:00 window, allowing one minute for the final sample. [Text rendering](morning.py) includes room totals, clock hours and both gap settings across all signals. Missing coverage stays unknown. The report date is the **ending morning**. Browser dates use the viewer's zone and the **starting day**.
- First use starts with the latest completed window. [The exporter](report_store.py) catches up after downtime, newest first, one window per pass, within the archive's selected event lifetime. Downtime cannot recreate missing observations. A snapshot keeps its original labels and counts. Use the on-demand view for later room name changes.
- The private sibling directory `<history-file>.reports` contains `overnight-YYYY-MM-DD.txt` and a managed index. Use a local private filesystem with hard links. Keep the folder, index and matching archive together. An unknown directory or altered file is left alone. Failed reads or writes retry without stopping collection. A fixed window above 50,000 rows requires manual review in smaller intervals.
- [Privacy and expiry](../docs/privacy.md#morning-snapshots) also apply to downloaded copies. The exporter never sends the report. An optional [iPhone reminder](#iphone-morning-reminder) links to the saved copy.

Under **Overnight activity → Saved morning reports**, choose the ending morning and select **Read report** to see the saved copy in place, or **Download text** to keep it. Changing the date, navigating away or locking clears the on-page copy. The date control is independent of the live report below it. Downloaded files are outside automatic rotation. If the host cannot write or verify a report, the dashboard shows a warning without exposing private paths.

**Morning briefing.** Dated links and **Read report** open the same saved night in hub time. New three-room snapshots include the narrative and timeline in the immutable text. Signals, hour totals, two- and five-minute groups and **Download text** remain available. Earlier reports retain their original bytes. For older measured nights without matching pairs, a labelled reconstruction may add a timeline and weaker leads if the retained tables and route labels still match. Earlier decisions stay intact. A replay never supplies a supported trip count.

**Morning update.** When you open a three-room briefing, the dashboard can also show a separate account of the same morning from 07:00 up to the earlier of the viewing time or 08:45. This is calculated on demand from retained activity. Reopen to refresh. It changes neither the 22:00–07:00 totals nor the downloaded report. A missing supplement leaves the saved text readable. No new photographs or alert content are involved.

#### Passage and room evidence

**Show detection box** on a timeline still or in the photo viewer asks the host to recheck only that photo. A solid gold outline marks the top NanoDet candidate above 0.35. A dashed blue outline marks the optional YOLOX candidate above 0.30. Toggle either outline independently. These are new results on a saved image. The original event contains no model box. Scores cannot be compared across models or read as probabilities. A disagreement is a reason to inspect the photo. Neither model overrides the original event or the trip assessment. Leave the photo or choose **Hide review** to dismiss the result.

The standard Python installation includes NanoDet. To enable the second opinion, provision the approved [YOLOX weights](../experiments/detector_replay.py) outside Git once. From a development checkout, `python -m experiments.detector_replay --models /absolute/private/folder --prepare` downloads optional experiment files. Only the pinned `object_detection_yolox_2022nov.onnx` is needed by the host. Set `AMBIENTGUARDIAN_REVIEW_MODELS` to its absolute parent directory in the dashboard process before launch. An unavailable second model leaves NanoDet usable. The demonstration-only frozen Windows build omits interactive replay.

The host shares one review slot. A single-photo check reserves a two-second minimum between starts. The isolated worker reads a bounded JPEG on stdin and has seven seconds for both models. NanoDet uses one OpenCV thread. Only the optional second pass in the isolated process may use two on a host with at least four logical CPUs. A completed NanoDet reply can survive an overrun. An unfinished second opinion appears as **Unavailable**. A timeout before the first complete reply, a busy worker or a missing result is inconclusive. The viewer and hub check photo access again after a slow reply. The [privacy rules](../docs/privacy.md) still apply.

On a matching measured night, **Review passage & room evidence** opens the supporting observations. Partial patterns with person detections at only one end are shown separately. If the morning start falls before 07:00, the report separates possible outings beginning before it from later ones. A caregiver correction changes that split without changing the fixed window or saved estimate. The download preserves the earlier grouping of motion and person notices together. A new pattern without a matching original pair is view-only.

Expand a period for motion and sighting times, detections during the pause, nearby activity and any interruption. The two-minute limit in the bathroom review applies to a group of person detections at either end. A longer gap between the two groups is allowed. A pair can remain worth inspecting even if there is no bathroom estimate. When the other room has repeated detections or several rapid brightness reversals during the longest movement gap, the review offers examples. A change in camera exposure can resemble a lighting change. Repeated detections can reflect a stationary person or a recurring false positive.

**View photos** opens selected retained stills in time order. When an alternative room caused an exclusion and a relevant still is available, **Check [room] first** opens that room’s example. Use **Previous** for the preceding passage photo or **Next** for the return when available. The timestamp, room and event appear with each image. A selected example may show a nearby check. Some detections exist only in the original check buffer and have no event image.

Only the selected photo loads. **Close** dismisses it. Buttons require access and retained examples. The timeline remains the full event list. [Access and retention](../docs/privacy.md#morning-snapshots)

#### Check direction in photos

On a morning with matching passage evidence, find **Check direction in photos** in the briefing. Use the side that leads to the bathroom as you see it in the saved photos. **Left** is the default. If the view has changed or either route could lead elsewhere, inspect the photos before drawing conclusions. The selection applies to this check. A saved finding records its side without changing the default.

One tap checks retained photos for up to 12 midnight-to-07:00 passage sequences. Keep the report visible until the check finishes. The longest review in the [pilot check](../docs/experiments.md#december-29-2026--direction-review-verification) took about a minute. Each pair uses NanoDet alone with one pass per distinct usable image. A timeout withholds the total. It includes partial patterns. The result shows clearer and limited **approaches** separately, how many also show a crossing back and any conflicting sightings in another room. Expand a time and compare **First photos** with **Later photos**. A crossing can still involve another person or a detector error. A missing return can mean too few photos. The original outing count, bathroom estimate, corrections, text file and nightly numbers stay intact.

The button requires a compatible hub, still access and two available samples at each end of at least one sequence. **Stop checking** cancels the remaining sequences. The current short check may finish and its reply is ignored. **Clear photo results**, changing the side, hiding the page or leaving the report discards the temporary result. An explicitly saved [history entry](#bathroom-trip-history) survives. If access or photos changed, reopen the report. See the [sampling rules](../docs/coverage.md#possible-outings-in-a-morning-briefing) and [privacy limits](../docs/privacy.md#on-demand-photo-review).

#### Bathroom trip history

Open a dated briefing and tap **Bathroom trip history** under **Overnight at a glance**. Read the original 10 PM–7 AM estimate, the saved midnight–7 AM photo findings and your own review side by side. These windows differ. Estimates describe possible visits and photo direction counts approaches. Neither establishes a destination or who was there.

- **Review individual trips** lists time ranges in order. Open a range to review the original decision, any saved direction and available photo examples. Choose **Your assessment** and **Save review**. Change it or use **Clear review** at any time while the evidence still matches. A lead seen only in the motion review can be rated too. Selecting **Review this trip** after a direction check opens the same editor.
- After **Check direction in photos** finishes, tap **Save to history** only if you want to keep that morning’s side and findings. The two save buttons are independent. A photo check, opening a photo or editing a trip never saves direction by itself. To change the side or replace the findings, select **Clear saved directions**, confirm, then check again while photos are available. A cleared result may be impossible to recreate after [photo expiry](../docs/privacy.md#on-demand-photo-review). If saved directions are unavailable, individual reviews can still work independently.
- **Compare nights** shows the seven calendar dates ending on this morning. Open another date or use the earlier and later links to follow retained history. Missing reports and gaps remain visible. A saved check may cover only some sequences. For trips you mark likely, the comparison shows how many were included in the original possible count when available and how many had direction support among those checked.

Only **Likely bathroom** adds to your count. Unreviewed and uncertain leads are separate. Neither kind of lead is evidence that a trip did or did not happen. Your labels and saved directions expire with the detailed report and stay out of the text download, notification and compact movement history.

#### Reviewing an outing

Open the **dated morning report**, then expand a time pair in **Overnight at a glance**. If the other room caused an exclusion, use **Check [room] first** when offered. Review the evidence, choose **Your assessment** and select **Save review**. Use **Likely bathroom**, **Another destination**, **Incorrect detection** or **Uncertain**. **Clear review** removes the judgment. A matched pair also shows the same label in **Passage & room evidence**. Single observations are not editable outings.

The original classification, estimate, text download and routine times stay intact. A separate tally counts reviewed pairs once, including reviews of excluded pairs. The labels express a caregiver's interpretation. They do not confirm destinations or train the detector. A missing or stale review calls for reopening the report and checking the evidence. Access to an existing photo is independent of review access.

An authorized paired dashboard can save reviews. For the private viewer, the owner must approve the separate `"outing_reviews":true` grant on every allowed address of that device. Remove it from every address to revoke. The default and the time editor grant alone allow no outing writes. Deploy matching web, gateway and hub revisions. Check edit, denial and stale-tab handling with disposable reports before a rollout.

#### Estimated routine

The measured briefing and weekly comparison estimate when activity settled down, when someone may have reached the bedroom and when sustained morning movement began. Dates refer to the morning. Expand **How these times were estimated** or open a date to see supporting observations and reasons for unknowns. A time can fall on either side of midnight.

- **Bedtime** uses the end of substantial evening movement followed by an hour or more before the next recorded motion. A temporary pause during an active evening can be misleading.
- **Bedroom arrival** uses a separate sequence of person sightings from the other room through the passage to the bedroom, with motion near the first two sightings. It may be earlier or later than bedtime. The three-room profile must designate the bedroom as `origin`. An isolated bedroom sighting or a passage return alone leaves arrival unknown. Expand the evidence to check for overlapping activity or visitors.
- **Morning start** looks for extended or repeated movement after a quieter interval. It can precede the separate first motion reading from 07:00. Reopen after 08:45 hub time for a completed morning.
- These experimental times reflect household activity. A camera can miss movement or register someone else. The system cannot identify who moved, where they slept, or when they fell asleep or woke up.

The [rules and limits](../docs/coverage.md#estimating-routine-changes) use existing metadata from 18:00 through the morning cutoff. Overnight totals still cover 22:00–07:00. The on-demand estimates stay out of notifications and original text downloads.

#### Correcting times

In a measured morning report, open **Estimated routine → Correct times** or expand a recorded date under **Last 7 nights**. Enter any of the three times you know and choose **Save**. Use **Edit correction** to adjust them. To remove one, choose **Clear** beside it and save. Cancel discards the draft. If another screen saved first, reopen the report before editing again. Reopen after 8:45 AM hub time for completed estimates. Older text-only reports and dates without usable records have no editor of their own.

- Use hub time. For bedtime and bedroom arrival, a time from 6 PM through 11:59 PM belongs to the previous evening. Midnight to before noon belongs to the named morning. Morning start is on that date. Future times, skipped or repeated local minutes and a corrected start at or before either corrected evening or overnight time are refused.
- For example, if someone settled on the sofa at 11 PM and went to the bedroom at 12:30 AM, record the times separately on that morning's row. Someone reading in the bedroom may arrive first and settle later. Leave unknown times blank.
- **Caregiver times** shows the difference in minutes from the original. Plus means later, minus means earlier. The weekly comparison gives the median absolute difference for comparable entries only. An unknown estimate can have a caregiver time but contributes no difference.
- The [private record](../docs/privacy.md#morning-snapshots) keeps the first estimate and explanation for each corrected field, even after clearing. Each edit replaces that field's previous caregiver value. The same date appears consistently across weeks. The selected [event lifetime](#one-year-event-history) applies. Corrections never change the estimator, overnight events, original download or reminder. Older two-time corrections remain readable. When rolling back after an arrival edit, retain the file and use a hub version that understands all three fields. A two-field hub cannot display or rotate an extended correction file.
- The paired dashboard allows edits. The [private viewer](#read-only-tailscale-viewer) defaults to viewing only. Refresh after an approved access change.

#### Last 7 nights

On a measured three-room briefing, compare the selected morning with the six preceding calendar dates in hub time. The three columns show original bedtime, bedroom arrival and morning start. Caregiver times and differences appear separately. Tap a date to see the longest gap between recorded movement periods, possible bathroom trips, separate passages to review and the first recorded motion from 07:00 to 08:45. Open an earlier briefing if one was saved. Older reports that predate camera checks keep their original display.

- **Periods** count new movement periods beginning between midnight and 07:00. Motion continuing across midnight can mark a quarter-hour without starting a new period. The gap spans two movement records anywhere in the full 22:00–07:00 night. It cannot establish sleep.
- **Time between starts** measures how often a new period began across all rooms from midnight to 07:00. Under **Overnight at a glance**, expand the count to see each pair of start times. Two starts give a single interval. With three or more, the middle interval (median) summarizes the night. Tap a date under **Last 7 nights** for that night's intervals in order. A camera interruption or fewer than two starts leaves the spacing unknown. A person detection or change in light by itself cannot start a movement period.
- **Possible outings** on eligible saved nights use the same [passage rules](../docs/coverage.md#overnight-camera-checks) each day. The chart still shows movement across all rooms. A missing outing estimate is unknown. Earlier reports without matching layout, saved camera checks or retained records do not receive a new route decision.
- **First motion** is limited to the morning window. It cannot establish a wake time. Green marks cover quarter-hours between midnight and 07:00. A clock change can shorten or lengthen that strip.
- **No records** means the archive had no overnight events. **No data** means the comparison could not use that window. The [comparison rules](../docs/coverage.md#comparing-nights) exclude both from the median. Independent morning activity may still be visible for an empty night.
- **Interrupted checks** can include a missing start to the night after a dashboard restart. Patterns on the room chart and stripes on the weekly strip flag affected quarter-hours, including those with recorded activity. Tap the date for the longest interruption per room or open the briefing for all intervals. A mark can represent a single affected minute. The comparison skips these nights when calculating the movement median. Affected routine times can become unknown. Original downloads and the estimates saved with corrections stay intact.

The comparison is calculated on demand. It can change as retained events expire. The original text download and the generic daily notification stay the same.

**Original and live views.** Expand **Original report text** to inspect the saved text, or choose **Download text** for the unchanged file. The [parser](web/snapshot.js) checks the ending date, section layout and totals before the [briefing](web/briefing.js) displays the snapshot. New snapshots add optional per-track `Checks` lines for quarter-hour coverage; earlier snapshots open without them and show unknown measurement. Closing a photo returns focus to the button that opened it without moving the briefing. Unsupported formats open as text. Keep both scripts with the matching viewer and template. The dated link always preserves the original download. Labelled additions use retained metadata. To review later room and label changes, choose **Overnight activity** and scroll to **Starting date**. If the phone and hub share a time zone, choose the previous evening, 10 PM to 7 AM, then tap **Show report**. This separate view uses the phone's time zone and events still retained.

Run `python -m unittest discover -s tests -p test_morning.py -v` and repeat with `test_report_store.py` for synthetic grouping, clock changes, recovery, access control and rotation.

For optional browser verification, use a host with Chrome and Node.js where `require("playwright")` resolves (for example via `NODE_PATH` pointing to a separate local install). Run `python tests/browser/morning.py` from the repository root. This starts an isolated synthetic server on a free port and checks the mobile briefing, dated links, earlier reports, plain-text fallback, download bytes, an expandable synthetic passage review, responsive layout and locking. Set `AG_QA_DIR` to an existing private scratch directory outside the checkout for screenshots. With Node.js available, the host suite also checks the browser parser against synthetic Python exports, including a repeated clock hour.

#### Nightly numbers and fixed reference

When enabled, a separate card in the briefing compares the [three movement measures](#last-7-nights) for the selected morning, the recent seven dates and the **first 14 qualifying nights**. The fixed numbers stay put even after a sustained change. The recent column excludes dates in the reference. Both columns show medians and how many nights contributed. A dash means insufficient evidence. **How these nights compare** lists the reference dates and explains the middle half of the measurements. [Eligibility and gaps](../docs/coverage.md#fixed-reference)

While the reference is building, the card shows progress toward 14 qualifying nights and concise reasons when recent dates were left out. When no recent median is available yet, the empty comparison table is hidden and only progress and explanations appear. A table shown before the reference is complete has **This night** and **Recent 7** columns only; **Fixed 14** appears after the reference is fixed.

In **Overnight activity → Nightly numbers & fixed reference**, choose **Through morning → Show** to review up to 31 calendar days at a time, including dates whose original records have expired. Open **See nightly values** for the individual numbers and reasons for exclusions. Dates are the hub's morning dates. This layer cannot retrieve expired photographs or reconstruct the original events.

**Manage nightly numbers** affects the whole hub. **New reference** leaves older numbers available and starts the next complete night with a fresh comparison. **Clear and stop** previews the number and dates of entries. Confirm to permanently remove all compact history, including the fixed reference, and stop future collection. The separate events, corrections, reports and photos continue under their own limits. **Start collecting again** begins with the next full night and never silently imports the cleared dates. If the preview changes, review the current numbers before confirming again.

**Operator setup.** This option defaults off. After approval, add `--nightly-history-from YYYY-MM-DD` to the matching dashboard launch with [annual detail](#one-year-event-history), automatic reports and a [verified route](#experimental-passage-review) covering the three rooms. Choose the first ending morning with a known layout and compatible measurement method. The [portable profile](../docs/dashboard-supervision.md) has a matching option. The first launch considers retained verified reports from that date in chronological order, one per pass after reporting is ready. Upcoming mornings use the same worker. No new capture, reminder or network job is added. Removing the option stops access and collection but preserves existing numbers. Restoring it reopens that history, including a prior clear. Changing the launch date cannot replace an existing reference.

The paired local dashboard can manage this history. The [private viewer](#read-only-tailscale-viewer) needs `"nightly_numbers":true` to read, plus `"manage_numbers":true` to reset or clear. Apply only approved grants across the device's address entries. Existing photo, time and outing grants confer neither right. Verify withdrawal and [retention](../docs/privacy.md#compact-nightly-history) before relying on a new installation.

For a disposable check run `python -m unittest discover -s tests -p test_nightly_numbers.py -v`. Follow the [upgrade rehearsal](../docs/experiments.md#december-28-2026--fixed-movement-reference) to test the packaged candidate across restarts. With the [browser prerequisites](#last-7-nights), set `AG_NUMBERS=1` for `python tests/browser/morning.py`. Add `AG_GALLERY_WEBKIT=1` for WebKit. The reference fixture, buttons and date picker use a temporary archive. Unset these switches to run the normal briefing checks.

### Offline sources

Keep **all stable IDs** in the private source configuration and matching settings. Each needs its own approved endpoint and credential. A route can be unreachable when you start the dashboard. Missing credentials, failed authorization, transport errors and a camera returning 503 each leave that source **unknown**. The dashboard waits 2, 4, 8, 16 and then 30 seconds after successive failures, retrying on the next scheduled round. Healthy peers continue. Authenticated history remains available even with every source offline. Stop ends retries. The hub does not create forwards, enroll devices, start cameras or remove devices from the roster.

For the original `token_env` format, set each unique token in the **dashboard process** environment. If missing, restart the dashboard with the correct environment after pairing. Changing the parent shell does not update a running process. The separate diagnostic CLI still requires all credentials up front.

For a credential that may return while the dashboard runs, configure `token_file` instead of `token_env`, plus a required `token_sha256`. In this template substitute the approved loopback port and 64 hexadecimal characters of the independently recorded SHA-256 of that node's ASCII token, excluding the final newline. An optional fingerprint also works with `token_env`.

~~~json
{"sources":[{"id":"clock-a","url":"http://127.0.0.1:18191/v1/frame","token_file":"clock-a.key","token_sha256":"REPLACE_WITH_VERIFIED_NODE_TOKEN_DIGEST"}]}
~~~

Relative paths resolve beside the private source configuration. Use a separate regular file per device outside the checkout. Restrict the directory and file to the operator (on POSIX use directory mode 700 and file mode 600). An authorized operator or trusted adapter can supply the verified token file by atomic rename. A missing, unreadable or mismatched file leaves the source unpaired. Restore the matching credential and the same approved endpoint to rejoin. For an intentional key or route change, verify the new binding independently and restart with updated private configuration. Keep tokens and fingerprints out of screenshots, logs and Git.

**Trust boundary.** The fingerprint checks the local credential. The node checks the bearer token. Protocol v1 has no authenticated hardware ID in a frame. Verify the tunnel's target and identity before exposing a loopback route, or use a verified HTTPS origin. Never repoint an existing port at an unverified device. [Fixture recovery test](../tests/test_offline_dashboard.py) · [Archive safety](#archive-safety)

### Archive safety

**Use a separate private directory for each experiment.** Keep one writer per archive. The dashboard CLI reserves its port before opening history, including an exclusive bind on Windows. Changing the port does not isolate an archive. A new persistent installation saves explicit settings, with stills off for real sources. A nonempty database requires its matching settings. Each source must have a unique ID and explicit boolean `enabled` and `event_images` fields. The dashboard refuses ambiguous settings and silently reduced rosters. Older databases can establish prior IDs only from retained events. After successful validation the archive remembers the complete roster, including devices without events.

**If startup refuses an archive**, leave the writer stopped. Check the settings, route configuration, history paths and source IDs against the same trusted backup. Restore the full roster, room registry and current consent decisions before trying again. For legacy settings, establish and write each missing consent field deliberately. Never substitute sample settings, guess consent or reverse a withdrawal. If uncertain, leave history closed. Older hub builds may erase stills when settings or a source are missing. [Migration](../docs/deployment-proposal.md#moving-history-without-losing-events) · [Startup](dashboard.py) · [Consent checks](history.py)

The configured hub stores its timeline in a private SQLite file on the computer. New archives keep events for 15 days. The [explicit upgrade](#one-year-event-history) keeps them for a calendar year. Opted-in stills always expire within 15 days. With a year enabled, **Through date** opens events on or before a chosen day in the viewer’s time zone. Choose **Back to newest** to clear the date. **Load older events** adds the next batch below the entries already on screen. New events wait while you scroll through history. Select **Show new events** to return to the latest entries. Room and event-type filters apply across the archive. Restarting the hub preserves the timeline. The archive has a 10 GiB budget and targets at least 1 GiB of free space on its volume. Under storage pressure the hub evicts the oldest stills first so more of the text timeline can survive.

Under **Device settings**, enable stills only for devices whose event frames may be saved. **View still** opens the matching JPEG. Turning off **Keep event stills** or excluding a device (`enabled: false`) deliberately removes its retained images, even when offline. Event metadata remains subject to rotation. Re-enabling cannot recover deleted stills. Keep the device included during an outage.

To retire a device permanently, first verify its stable ID and the removal decision. Stop the writer, remove just that ID from both configuration and settings, retain the room registry and use the same paths with `--confirm-remove-source ID` once on restart. Repeat the flag for each retirement in that change. The confirmations must match the entire missing set. The hub deletes those stills and remembers retired IDs. Omit the flags on subsequent starts and use a new ID for any replacement. For the last remaining source, revoke stills in settings before shutting down. A roster must contain at least one source.

The startup output identifies the archive and viewer key by path. The default archive sits beside the settings file with the suffix `.history.sqlite3`. To choose a different private directory, pass `--history PATH` on every start. The public demo uses session storage unless given its own archive path. [Data handling](../docs/privacy.md)

**Legacy 15-minute dashboard only.** The [importer](history.py) reads the limited in-memory snapshot from `/api/state` (up to 100 events), and reconciles still consent in its destination. It cannot back up the current paginated archive. For a legacy cutover into a dedicated private database, use this command **before stopping the old hub**. It copies the entries still available through the paired endpoint, including eligible stills. It can be repeated just before cutover. Start the upgraded hub with `--history` pointing to that same database and reuse the original settings and viewer key. Time already expired from the old session cannot be recovered.

```sh
python -m hub.history --import-from http://127.0.0.1:8765 --viewer-token-file PATH_TO_EXISTING_VIEWER_KEY --database PRIVATE_ARCHIVE_PATH
```

### One-year event history

New archives default to 15 days. The optional upgrade keeps detailed events, managed morning text, routine corrections, outing reviews and intentionally saved direction findings for **one UTC calendar year**. The anniversary is measured from the event time or the start of the overnight window. February 29 records expire by March 1 of the next year. Earlier gaps remain gaps. The existing budget still applies. The original text, camera controls, room IDs, permissions and 9 AM reminder are unchanged.

Opted-in photos always expire **15 elapsed days from the event** or sooner on withdrawal or storage pressure. Reopening a report or attaching a delayed still cannot renew that deadline. The hub bounds reads even before its next cleanup. On-disk cleanup resumes on startup after downtime. No permanent aggregate, automatic hold or new recipient is enabled.

**Before upgrading** obtain approval for the archive and its existing readers. Check current consent, the host clock and disk space. Rehearse with an owner-only disposable archive first. Stop the single writer through its supervisor and hold its normal maintenance lock to prevent relaunch. Use an existing archive with an initialized source roster and matching settings. Never test on a live archive. From the new release, substitute the absolute private paths for both arguments.

```sh
python -m hub.retention --database ARCHIVE --settings SETTINGS --enable-year --preview
python -m hub.retention --database ARCHIVE --settings SETTINGS --enable-year
```

The [conversion](retention.py) also takes the standard writer lease. It checks both markers, roster and still decisions, validates existing managed files against the archive and short limits, and atomically changes two SQLite markers. The preview leaves those markers untouched. Repeating an already applied change cannot renew the policy date. Never edit the database header manually. If a preflight fails, inspect the matching settings and check for incomplete writes or overdue cleanup in the **original** format before retrying.

Start a compatible dashboard and viewer. Check `history.event_retention` is `calendar_year`, `photo_retention_days` is 15 and the timeline shows both. Check source counters advance, old report hashes match, corrections load and the morning worker is ready. The [report store](report_store.py) bounds annual indexes at 64 KiB and corrections at 2 MiB with at most 384 entries each. A process-local file stamp avoids rehashing unchanged text every cycle. Every download and removal verifies the bytes.

**Recovery.** A conversion interruption leaves the original or upgraded transaction. Check the format before starting a writer. Old dashboards refuse the annual database. During the first 24 hours, if *all* records still fit the old lifetime and file limits and compact history was never initialized, stop the writer and run the two commands above with `--undo-upgrade` replacing `--enable-year`. This preserves intervening writes. Only use the old release after verifying the original format. Otherwise recover with a build supporting every enabled layer, including a previous clear. Never replace a newer archive with a stale copy. Restores must reconcile current consent, original timestamps and prior withdrawals before serving data. [Privacy and external copies](../docs/privacy.md#morning-snapshots)

Run `python -m unittest discover -s tests -p test_year_history.py -v` for the real writer against disposable data. With the previous pilot commit in local Git history, `python -m experiments.year_roundtrip` also checks actual old-writer refusal, guarded recovery with an intervening write and one month of simulated aging. Set `AG_YEAR=1` for `python tests/browser/morning.py` to exercise date navigation and gallery expiry. The earlier [simulation](../experiments/nightly-history.md) documents design limits.

### Last sighting and remote viewing

**Last seen** shows the room of the last unambiguous positive and the time the hub observed that result, formatted in the viewer's local time zone. A negative, loss of contact, room rename or exclusion cannot move that sighting to another room. Restarting the hub clears it. A signed-in viewer can view observations and edit the assignments.

To open the dashboard on another laptop, use an existing authorized SSH connection to the hub computer. On the viewing laptop run the following, replacing the last argument with the usual login and private address for that computer. An existing Tailscale connection can carry SSH. Then open `http://localhost:8765/` **on the viewer** and unlock the dashboard. A phone or spare Android can use an SSH client with local port forwarding from its own loopback port 8765 to the hub's loopback port 8765. The SSH connection must remain open. The page loads all its assets locally.

~~~sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@hub-computer
~~~

The server binds only to the computer's loopback address. Default private settings and key live in the current user's application-data directory. Override them with `--settings PATH` and `--viewer-token-file PATH` outside the repository. Use a separate key for a demonstration if sharing it with someone who should only see fixtures. End the hub with Ctrl+C. [Two-room walkthrough and cleanup](../docs/two-room-pilot.md)

<a id="read-only-tailscale-viewer"></a>

### Private Tailscale viewer

On an approved device, connect Tailscale and open the host's private HTTPS address. Bookmark `/#overnight` for **Saved morning reports**. Choose the ending morning and **Read report**. A link to `/#morning=YYYY-MM-DD` opens that exact saved copy, including on a later day. A pending or expired copy never opens a different date. `/#timeline` lists individual events and groups. **View still** requires both source consent and a separate device grant. The viewer checks access again after a tab returns to the foreground. No viewer key, browser enrollment or laptop tunnel is needed. Use the original paired dashboard for settings.

**Trust boundary.** This optional [Windows process](tailnet_viewer.py) serves the same web assets with a read-only marker. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) terminates HTTPS. The process verifies the local Serve socket owner, exact HTTPS host, origin when supplied, Tailscale account, source address and current stable node ID from `tailscale whois --json`. It checks these on each request. API requests must carry the viewer header. By default only selected GET routes reach the dashboard. The only optional writes to the hub are [dated routine edits, outing assessments, direction saves or clears and numerical history actions](../protocol/README.md#dashboard-history), each requiring the corresponding device grant and same origin. One optional viewer-local route manages the approved phone’s own reminder. The process verifies the existing dashboard worker's socket, PID and creation time before using the local viewer key. It does not open the archive or forward cookies, login requests, settings, camera control or live feeds. A failure of the viewer leaves collection independent. [Privacy and revocation](../docs/privacy.md#room-awareness-and-notifications)

**Operator setup after separate approval.** This adapter targets the Windows pilot supervisor. It expects its private worker file with `kind` set to `household`, `pid` and `created` from `psutil.Process(pid).create_time()`. The plain dashboard CLI does not publish that file. Preserve the existing host and its single writer. Use the host Python environment, a protected folder outside Git and a stable installation of the viewer script with its matching `web/` directory.

1. Confirm Tailscale runs unattended, [MagicDNS and HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates) are enabled, the Windows CLI is under `C:\Program Files\Tailscale` and the intended private HTTPS port is free. Inspect `tailscale serve status --json` first. Do not replace an existing service. Never use Funnel.
2. Privately verify each approved device against `tailscale status --json` and `tailscale whois --json ADDRESS`. Match the owner's numeric ID and login and each device's stable ID. Store a UTF-8 JSON file like this invented example. Use the host's full DNS name without a trailing dot. Add every approved address, using the same stable ID for that device's IPv4 and IPv6 entries. Use only explicitly approved grants on **every** approved address for the device. Omission denies the corresponding action. Remove a grant from all addresses to revoke it. The next request checks the current policy.

   | Grant set to `true` | Additional access |
   | --- | --- |
   | `images` | View opted-in, retained stills and request a [local detector replay](#passage-and-room-evidence) or [passage direction check](#check-direction-in-photos). |
   | `corrections` | Save and clear [routine times](#correcting-times). |
   | `outing_reviews` | Save and clear [outing assessments](#reviewing-an-outing). With `images`, also save or clear [direction findings](#bathroom-trip-history). |
   | `nightly_numbers` | Read [compact numerical history](#nightly-numbers-and-fixed-reference). |
   | `manage_numbers` | With `nightly_numbers`, start a reference or clear and stop compact history for the **whole hub**. |

~~~json
{"host":"hub.example.ts.net","user":123,"login":"viewer@example.invalid",
 "addresses":{"192.0.2.30":{"id":"example-device","images":false}}}
~~~

3. Run `python -I -B tailnet_viewer.py --policy POLICY --key KEY --worker WORKER` with absolute private paths and the existing viewer key file. Use an independent, limited task with startup and retry triggers, no concurrent copies and no runtime limit. Verify direct access to `127.0.0.1:18765` returns 403. From an elevated console, `tailscale serve --bg --https=443 http://127.0.0.1:18765` configures [persistent private sharing](https://tailscale.com/docs/reference/tailscale-cli/serve). Keep the original port 8765 on loopback.
4. Verify the HTTPS endpoint with a permitted and a denied client. Check report bytes against the managed copy, test refresh, settings denial and local key protection. Remove **all** addresses for a revoked device by atomically replacing the policy file and disable the lost device in Tailscale. Check denial on a fresh request. For shutdown, verify the mapping is still exclusively this viewer, run `tailscale serve --https=443 off` and disable and stop only the viewer task. Leave the hub running.

**If the viewer loses contact.** A failed dashboard status check immediately clears the screen, including any open photo and unsaved edits. A visible, online viewer retries that read after 1, 3 and 8 seconds for connection errors, timeouts or HTTP 502, 503 and 504. Each attempt requires a fresh access check. The morning link reopens the requested date on success. Hiding the page, losing connectivity or choosing **Try again** cancels pending retries. Access denials stop immediately. A failed photo request or save is never automatically repeated. If a save was interrupted, check the saved value before editing again. A failed viewer check alone says nothing about whether the hub is still recording.

**Offline checks.** Run `python -m unittest discover -s tests -p test_tailnet_viewer.py -v`. The [browser rehearsal](../tests/browser/morning.py) exercises paired editing, simulated device grants, disconnection, retry limits, denial and concurrent edits with disposable inputs. It does not prove device enrollment or recovery on a physical phone. [Pilot results](../docs/experiments.md#december-29-2026--caregiver-review-deployment)

### iPhone morning reminder

With [separate approval](../docs/privacy.md#morning-snapshots), the Windows viewer can send a single generic Web Push to one iPhone. The hub still saves the report if the viewer, Internet or phone is offline. Read it from **Overnight activity** at any time within retention. [A one-time test on an enrolled iPhone](../docs/experiments.md#december-26-2026--morning-link) verified receipt and opening the correct saved date over Tailscale.

**On the approved iPhone** (iOS 16.4 or later), connect Tailscale and open `/#overnight` on the private site in Safari. Choose **Share → Add to Home Screen**, leave **Open as Web App** enabled if offered, then tap **Add**. Launch the new icon and choose **Overnight activity → Morning notifications → Turn on notifications → Allow**. Check for **Notifications are on**. If blocked, check iPhone notification settings for AmbientGuardian. [Apple’s Home Screen requirements](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) · [Declarative Web Push](https://webkit.org/blog/16535/meet-declarative-web-push/)

**Operator setup** requires the existing private viewer, automatic morning reports, a hub on Pacific time and explicit approval of the device, channel, schedule and exact message. The default viewer sends nothing.

1. Install [viewer dependencies](requirements-notices.txt) in a separate Python 3.12 environment with `python -m pip install --only-binary=:all: -r hub/requirements-notices.txt` from the repository root. Run `python -m unittest discover -s tests -p test_morning_notice.py -v` there. Check the signed request test runs without skipping. Its simulated recipient and network capture require no credentials.
2. In a new owner-only directory outside Git and sync, create `approval.json`. Match the current viewer policy and independently verify the approved iPhone stable ID. This example uses invented identifiers.

~~~json
{"host":"hub.example.ts.net","user":123,"node":"example-device",
 "title":"AmbientGuardian","body":"Your morning report is ready. Tap to read it.",
 "route":"/#morning=","zone":"America/Los_Angeles","hour":9}
~~~

3. Create the server key once from the checkout with `python -c "from pathlib import Path; from hub.morning_notice import create_key; create_key(Path(input('Private directory ')) / 'vapid.pem')"`. Protect it and `subscription.json` like credentials. Keep the key across upgrades. A replacement requires enrollment again.
4. Install [morning_notice.py](morning_notice.py) and [camera_notice.py](camera_notice.py) beside the matching viewer and web files. Run only the viewer task with the new interpreter and append `--morning-notices DIRECTORY` using the absolute private directory. Test laptop denial of `/api/notice`, unchanged report access, then enroll from the phone. Only this phone may use the viewer's same-origin POST to replace or clear its one subscription. It cannot change hub settings. Turning off the last category removes the destination. If a device is lost, withdraw its viewer access and remove the approval. Ensure the stored destination is cleared before reauthorizing. Removing the flag and restarting only the viewer disables sending.

**Timing and failures.** Every 30 seconds from 9:00 to before 9:30 AM Pacific, the viewer checks for today's readable managed report. It rechecks the account and device, records the date before sending and makes at most one attempt that morning, including across restarts. No late catch-up. A missing report or failed preflight can recover within that window. Only inspect the last `day` and `result` locally. `accepted` means provider acceptance, `rejected` indicates a failed response, `unknown` includes an interrupted attempt and `expired` removes the subscription on HTTP 404 or 410. Apple may delay or drop delivery. The request expires at the provider after one hour. Opening the link still requires private viewer access. Never send a test to an actual recipient without specific authorization.

### Camera alerts

**Off by default.** The Windows viewer can use the enrolled iPhone's existing Apple Web Push subscription for a separately approved interruption and recovery pair. A new phone or replacement subscription needs new operator approval. The Home Screen app can be closed. Reopen it once after updating to refresh the fallback handler on older installations. In **Overnight activity → Morning notifications → Camera alerts** you can change either category independently. Turning off the last one clears enrollment. No alert starts a camera.

After **ten minutes** without usable camera updates, at any hour, expect at most one outage notice. After **two stable minutes** of fresh updates, expect one recovery if Apple accepted the outage. Allow for the ten-second polling interval and provider delay. The title is **AmbientGuardian**. Approved named bodies are “The {room} camera hasn't sent an update for 10 minutes. Tap to check.” and “The {room} camera is sending updates again. Tap to check.” The separately approved generic variant uses “A camera” instead. Both open the private `/#overview`. See [exact rules and limits](../docs/coverage.md#optional-camera-notices) and [lock-screen disclosure](../docs/privacy.md#morning-snapshots).

**Operator setup** uses the same private directory, viewer process and command as the [morning reminder](#iphone-morning-reminder). No additional service, port or Android update is required.

1. Verify the existing phone, subscription, private origin and approved source assignments on the host. Get explicit approval for the category, recipient, lock-screen content, timing and channel. Pin only the reviewed source IDs, room IDs and exact room names. Renames and moves require review. Use no household values in examples or logs.
2. With the installed viewer environment, use [camera_notice.approval](camera_notice.py) with the verified viewer policy, current recipient, reviewed targets and explicit `named` choice. For example, an invented targets mapping is `{"sample":{"room":"r1","name":"Study"}}`. Save the returned grant as private `camera-approval.json` with [morning_notice.save](morning_notice.py). It pins the templates, route, thresholds and subscription fingerprint. The grant alone leaves alerts off. Do not copy or print subscription material.
3. Let the owner choose **Turn on camera alerts**, or, only with explicit authorization, have the operator call `notices.camera.change(policy, recipient, True)` under the enrollment lock with no competing writers. Recheck the private `camera-alerts.json` startup receipt. Its `observer` matches the viewer process after source counters advance. This proves a worker check, not delivery. Store only current preferences, the startup receipt and at most one incident per approved source. Never reset the ledger to retry a send.
4. Test with `python -m unittest discover -s tests -p "test_*notice.py" -v`, `node tests/browser/camera-push.cjs` and the [browser rehearsal](../CONTRIBUTING.md#browser-checks). Use fake recipients and blocked delivery. Confirm the daily claim and opt-outs survive restart. In production, check provider acceptance separately from actual phone receipt and tap. Camera pushes expire after 60 seconds at the provider. With no Internet, observer, collector progress or power, notices can be missed.

**Revocation and rollback.** Use the camera switch to opt out or remove its approval to block further sends. Preserve the daily claim. Never restore a stale subscription or earlier incident ledger. Before rolling back to a morning-only viewer, verify that the morning category is still enabled or remove the sender flag. Older code ignores a separate morning opt-out. A removed or expired endpoint needs fresh enrollment.

## Tests and longer soak

~~~powershell
python -m unittest discover -s tests -p 'test_hub*.py' -v
python -m hub.bench --seconds 1800 --interval 2 --checkpoint runs/fixture-soak.json
python -m hub.bench --seconds 28800 --interval 2 --checkpoint runs/fixture-soak.json
python -m hub.bench --backend nanodet --config ../private/single-node.json --seconds 1800 --interval 2 --checkpoint runs/node-soak.json
~~~

The second fixture command extends the same configuration to eight hours of measured active time. The final command benchmarks one authorized external node through its configured endpoint, using a separate checkpoint. A checkpoint contains aggregate histogram counts, configuration and metrics. It excludes individual observations, addresses, credentials, images and session identifiers. Reuse the same command after interruption. Atomic replace roughly every ten seconds bounds lost progress on a hard stop. A resumed run is reported as another segment and should be referred to as cumulative active time. Choose a new checkpoint for an independent continuous run. Keep live checkpoints in the ignored runs directory.

## Runtime provenance

HOG uses the OpenCV default 64 × 128 pedestrian classifier shipped in the binary. It runs on CPU with one OpenCV thread and OpenCL disabled. The Windows ARM64 base wheel for OpenCV 5.1 omitted the HOG bindings, so the reference installation uses the contrib headless wheel. The wheel packaging is MIT, with OpenCV/Contrib and third-party notices supplied in the distribution. NumPy and psutil are BSD-licensed. No separate HOG model download or Google Mobile Services dependency is needed. [OpenCV packaging and licensing](https://github.com/opencv/opencv-python#licensing), [HOG implementation](https://github.com/opencv/opencv_contrib/blob/5.x/modules/xobjdetect/src/hog.cpp), [NumPy license](https://github.com/numpy/numpy/blob/main/LICENSE.txt), [psutil license](https://github.com/giampaolo/psutil/blob/master/LICENSE)

See the [observation protocol](../protocol/README.md), [public fixture credits](../tests/fixtures/README.md) and [semantic experiments](../docs/semantic-tests.md).
