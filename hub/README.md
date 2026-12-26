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

Localized movement and sustained brightening or dimming of the view each keep their own entries. Curtains, pets and camera auto-exposure can also change the scene. Direction of travel and who caused a change require further evidence.

![Public fixture rehearsal showing a motion event, its matching still, and the time and room for four recent events.](activity-public.png)

The demo moves a colored rectangle across the public Chelsea cat photograph and changes the image brightness. [Fixture credits](../tests/fixtures/README.md)

### Sample quality

**Room overview** flags a [sample gap](../docs/coverage.md#source-interruptions) after three consecutive checks with neither a usable person result nor a valid scene reply. The device row shows the last usable reply and retry delay when known. For one minute after the first usable reply, it shows the previous gap length. Expand **Sample quality since startup** to see the longest run, skipped retries and how many gaps have ended. A scene-only recovery can leave person evidence unknown. Leave an unavailable device in the roster.

In **Room overview** expand **Sample quality since startup**. Each enabled device has separate counts for settled checks, usable person results, valid motion and light replies and missed deadlines. Low contrast can make person detection unusable while a scene reply is valid. A usable negative counts as a person result. A retry can consume a check without returning either result.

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

Renames follow current labels. Moving a camera leaves past events in the original room. Merges use the retained room ID. If a layout changes, stop using the old route and verify both rooms and a new start time before opting in again. A window starting before that time, a missing room, merged endpoints or degraded history withholds an estimate.

### Automatic morning reports

Opt in by adding `--morning-reports` to a dashboard with persistent history, or by passing `morning_reports=True` to `Dashboard` in a supervised host. Off by default. The running dashboard checks every 30 seconds. No browser, separate scheduler, mail account or Internet connection is needed. Keep the host clock and time zone correct.

- At 07:01 host time, save the previous 22:00 through 07:00 window, allowing one minute for the final sample. [Text rendering](morning.py) includes room totals, clock hours and both gap settings across all signals. Missing coverage stays unknown. The report date is the **ending morning**. Browser dates use the viewer's zone and the **starting day**.
- First use starts with the latest completed window. [The exporter](report_store.py) catches up after downtime, newest first, one window per pass, within the archive's 15-day limit. Downtime cannot recreate missing observations. A snapshot keeps its original labels and counts. Use the on-demand view for later corrections.
- The private sibling directory `<history-file>.reports` contains `overnight-YYYY-MM-DD.txt` and a managed index. Use a local private filesystem with hard links. Keep the folder, index and matching archive together. An unknown directory or altered file is left alone. Failed reads or writes retry without stopping collection. A fixed window above 50,000 rows requires manual review in smaller intervals.
- [Privacy and expiry](../docs/privacy.md#morning-snapshots) also apply to downloaded copies. No external delivery is configured.

Under **Overnight activity → Saved morning reports**, choose the ending morning and select **Read report** to see the saved copy in place, or **Download text** to keep it. Changing the date, navigating away or locking clears the on-page copy. The date control is independent of the live report below it. Downloaded files are outside automatic rotation. If the host cannot write or verify a report, the dashboard shows a warning without exposing private paths.

Run `python -m unittest discover -s tests -p test_morning.py -v` and repeat with `test_report_store.py` for synthetic grouping, clock changes, recovery, access control and rotation.

For optional browser verification, use a host with Chrome and Node.js where `require("playwright")` resolves (for example via `NODE_PATH` pointing to a separate local install). Run `python tests/browser/morning.py` from the repository root. This starts an isolated synthetic server on a free port and checks the saved preview and download bytes, an expandable synthetic passage review, responsive layout and locking. Set `AG_QA_DIR` to an existing private scratch directory outside the checkout for screenshots.

### Private morning brief

The separate [review builder](brief.py) and [offline HTML and text views](brief_page.py) are an on-demand prototype. They do not change the scheduled text snapshot, connect to devices, add a background task or send anything. From the repository root, run these commands with the [host environment](../CONTRIBUTING.md#host-baseline) active. The preview uses invented observations only. Use a new file in a separate private directory for the HTML example.

```sh
python -m experiments.brief_preview
python -m experiments.brief_preview --html ../sample-morning.html
python -m unittest discover -s tests -p test_brief.py -v
```

The brief opens with room names and measurement windows where a capability had no usable results, then shows possible routes. Adjacent blocks with the same limitation share a line. A reset, missing reading or recovery splits them. Check totals beside a pair describe the surrounding measurement window. Only complete blocks inside a pair give a minimum number of usable results logged by the hub between sightings. They cannot establish exact capture times. The sum of the gaps across all passage pairs is distinct from actual time away.

Expand a pair for precise observations. Motion and light times remain available by room even without a person detection. A gap over five minutes starts a new scene group within that room. A short paragraph for an appointment keeps uncertainty visible. The HTML needs no network, images, scripts or login, so protect it like the archive itself.

**Integration boundary.** Only an authorized caller with a verified private connection should supply real observations. No new reader, credential or permission is required by the builder. See the [example inputs](../experiments/brief_preview.py) and [boundary tests](../tests/test_brief.py).

1. Use the dashboard host's zone. Pass complete individual `Dashboard.overnight` windows in `Night`, indexed by ending morning. Supply a verified `Route`, current room registry and aliases. For earlier nights supply consecutive dates, most recent first, including windows without records. Use one unchanged settings revision. Never count an empty window as a zero. A fixed midnight-to-5 comparison is skipped when the elapsed lengths differ.
2. Optionally include `counter_windows` from consecutive `Reading` values for one verified source in a room. Check placement, source identity and generation independently. Use a new generation across restarts or configuration changes. A reset or impossible delta interrupts the comparison. A positive difference cannot establish when a sample succeeded. The live pilot does not retain this series. Never reconstruct it from events.
3. Omit `Alternative` unless a caregiver has verified the other room, the possible destination and the layout's start time. A detection there between the closest passage sightings, including the endpoints, conflicts with that route. Keep such overlaps even on nights with only event history. An earlier or later detection elsewhere cannot show that checks worked during the pair. Retain the observed pairs and withhold the destination estimate if no other-room check totals span them. An interrupted reading, missing part of the interval or a block with no usable person checks leaves a pair unresolved. Also require at least one block containing usable person results wholly between the closest sightings. If every reading extends beyond the pair, all usable results could be outside it. Even a complete block can hide a shorter outage. A possible match cannot confirm a visit.

**2026-12-26 UTC · review of `53bba66` for [#42](https://github.com/qayshp/AmbientGuardian/issues/42).** An invented earlier Library sighting alone let a later Hall pair count as a possible patio trip in the first draft. The regression now expects an unknown destination, visible times and a separate count of pairs without a simultaneous detection. The [tests](../tests/test_brief.py) cover replay, missing readings and overlapping detections. A second regression uses identical totals in a fixed two-minute grid and a single night-long reading. Only the grid locates usable results inside the pair. This rule can leave short returns unresolved. Validate against independent observations before relying on a count. The scheduled pilot export and saved reports are unaffected.
4. Call `build` to prepare a review, then `html` or `text`. To keep one copy, call `save_copy(review, directory)` or pass `plain=True`. Choose an absolute, private local directory outside Git and managed report storage, with one writer and hard-link support. A retry verifies identical bytes. A different existing file is left alone. **Copies do not expire with the dashboard.** Agree on deletion and access before using real records.

Do not compare route counts across nights as a change in behavior without checking missing samples and room placement. Validate against independent observations before relying on the estimates. [Delivery options and limits](../docs/privacy.md#morning-notice-proposal)

**December 25, 2026 · Windows, Python 3.12, `59ad73f` plus this prototype.** All 15 brief tests and the full 170-test host suite passed. Chrome with scripts and networking disabled verified navigation, expansion and fit at 320, 390 and 1280 px on invented examples, including an empty night. The live scheduler, notification delivery and accuracy against independently marked visits are outside these checks.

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

The configured hub stores its timeline in a private SQLite file on the computer. Event records and their opted-in stills expire on a rolling 15-day schedule. **Load older events** adds the next batch below the entries already on screen. New events wait while you scroll through history. Select **Show new events** to return to the latest entries. Room and event-type filters apply across the archive. Restarting the hub preserves the timeline. The archive has a 10 GiB budget and targets at least 1 GiB of free space on its volume. Under storage pressure the hub evicts the oldest stills first so more of the text timeline can survive.

Under **Device settings**, enable stills only for devices whose event frames may be saved. **View still** opens the matching JPEG. Turning off **Keep event stills** or excluding a device (`enabled: false`) deliberately removes its retained images, even when offline. Event metadata remains subject to rotation. Re-enabling cannot recover deleted stills. Keep the device included during an outage.

To retire a device permanently, first verify its stable ID and the removal decision. Stop the writer, remove just that ID from both configuration and settings, retain the room registry and use the same paths with `--confirm-remove-source ID` once on restart. Repeat the flag for each retirement in that change. The confirmations must match the entire missing set. The hub deletes those stills and remembers retired IDs. Omit the flags on subsequent starts and use a new ID for any replacement. For the last remaining source, revoke stills in settings before shutting down. A roster must contain at least one source.

The startup output identifies the archive and viewer key by path. The default archive sits beside the settings file with the suffix `.history.sqlite3`. To choose a different private directory, pass `--history PATH` on every start. The public demo uses session storage unless given its own archive path. [Data handling](../docs/privacy.md)

**Legacy 15-minute dashboard only.** The [importer](history.py) reads the limited in-memory snapshot from `/api/state` (up to 100 events), and reconciles still consent in its destination. It cannot back up the current paginated archive. For a legacy cutover into a dedicated private database, use this command **before stopping the old hub**. It copies the entries still available through the paired endpoint, including eligible stills. It can be repeated just before cutover. Start the upgraded hub with `--history` pointing to that same database and reuse the original settings and viewer key. Time already expired from the old session cannot be recovered.

```sh
python -m hub.history --import-from http://127.0.0.1:8765 --viewer-token-file PATH_TO_EXISTING_VIEWER_KEY --database PRIVATE_ARCHIVE_PATH
```

### Last sighting and remote viewing

**Last seen** shows the room of the last unambiguous positive and the time the hub observed that result, formatted in the viewer's local time zone. A negative, loss of contact, room rename or exclusion cannot move that sighting to another room. Restarting the hub clears it. A signed-in viewer can view observations and edit the assignments.

To open the dashboard on another laptop, use an existing authorized SSH connection to the hub computer. On the viewing laptop run the following, replacing the last argument with the usual login and private address for that computer. An existing Tailscale connection can carry SSH. Then open `http://localhost:8765/` **on the viewer** and unlock the dashboard. A phone or spare Android can use an SSH client with local port forwarding from its own loopback port 8765 to the hub's loopback port 8765. The SSH connection must remain open. The page loads all its assets locally.

~~~sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@hub-computer
~~~

The server binds only to the computer's loopback address. Default private settings and key live in the current user's application-data directory. Override them with `--settings PATH` and `--viewer-token-file PATH` outside the repository. Use a separate key for a demonstration if sharing it with someone who should only see fixtures. End the hub with Ctrl+C. [Two-room walkthrough and cleanup](../docs/two-room-pilot.md)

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
