# GuardianHub on a conventional computer

From the repository root, install the pinned Python wheels in a fresh environment. This host used native Windows ARM64 CPython 3.12.10. The offline fixture demo requires no camera or remote service.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --only-binary=:all: -r hub/requirements.txt
.\.venv\Scripts\python -m hub.guardianhub --demo --window
~~~

Close the window to stop. For a short terminal run use `python -m hub.guardianhub --demo --count 5`. For machine-readable output add `--json`. The first synthetic node replays an upright person twice, a cat and an occluded photographer. The second deliberately repeats its capture sequence. Identical photo bytes can count as new fixture captures when the fixture publisher advances its counter. This exercises consumer behavior only.

![Actual public fixture diagnostics](diagnostics-public.png)

For an authorized private node, configure a per-node token in your process environment and put the following JSON in an ignored `.private/nodes.json`. Substitute the loopback port of your established private forward. Use `python -m hub.guardianhub --config .private/nodes.json --window`.

~~~json
{"sources":[{"id":"clock-a","url":"http://127.0.0.1:18191/v1/frame","token_env":"AMBIENTGUARDIAN_NODE_TOKEN"}]}
~~~

Start the device through its visible caregiver flow. Confirm who is in view and where the transport carries frames. Close the hub and stop monitoring on the device to roll back. Remove only forwards created for the experiment. No listener or service is installed on the computer. Delete the disposable virtual environment and private local configuration when finished.

The diagnostic defaults to the bundled NanoDet model. Use `--backend hog` to reproduce the older pedestrian-detector baseline. Add `--hybrid` to a motion-capable source to shorten the next polling interval to 0.5 s after a fresh frame with motion. The default periodic interval is 2 s. Static people still get checked on startup and at every periodic poll. A brief motion pulse entirely between polls can be missed. Add `--activity` for experimental detector transitions and elapsed low-scene-change duration per source. Those summaries describe the measured scene and have no clinical interpretation.

## Local room dashboard

Run `python -m hub.dashboard --demo` for a camera-free rehearsal. Open the loopback URL printed at startup. Use **Choose key file** to select the private viewer pairing file listed below the URL, or paste its key. Selecting the correct file unlocks the page immediately. After reloading a tab or choosing **Lock dashboard**, select the file again. The demonstration cycles through eight-second phases with public photographs and a simulated connection loss. It exercises the real detector, overlapping sightings, separate room sightings, usable negatives, both sources unavailable, and recovery.

For paired clocks, use `python -m hub.dashboard --config .private/nodes.json` with the source format above. Open **Device settings** to name each device, assign its room and include it in the pilot. **Save settings** persists this configuration on the computer. Excluding a device stops future reads from it. Stop an active camera on the device itself. When using multiple browsers, reopen settings if another viewer saved a change first.

The hub samples the enabled cameras together every two seconds. Device cards update as results arrive. The room summary waits for the sampling round to settle and accepts evidence up to two seconds old. **Current evidence** can name the only room with a fresh positive even if its peer reports unavailable. A source that overruns its sampling deadline becomes unknown while the other can continue. Both rooms positive, or neither positive, yields **Current location unknown**.

The **Motion and light feed** column shows whether the device is reporting fresh scene measurements. A room can show **Reporting** while the person detector reports **Too little contrast**.

From **Room overview**, select **Event timeline**. It combines events from all rooms, newest first, and shows the observation time, room and device for each event. Use the room and event type filters together to narrow the list, for example to see only dimming events in one room. You can bookmark `/#timeline` on your paired dashboard. [Open the timeline on the default local port](http://127.0.0.1:8765/#timeline)

The timeline includes new person detections, localized movement and sustained brightening or dimming of the view. A stationary person can contribute to the room summary without producing repeated events. Curtains, pets and camera auto-exposure can also change the scene. Direction of travel and who caused a change require further evidence.

![Public fixture rehearsal showing a motion event, its matching still, and the time and room for four recent events.](activity-public.png)

The demo moves a colored rectangle across the public Chelsea cat photograph and changes the image brightness. [Fixture credits](../tests/fixtures/README.md)

The configured hub stores its timeline in a private SQLite file on the computer. Event records and their opted-in stills expire on a rolling 15-day schedule. Page back through older entries or apply room and event-type filters across the archive. Restarting the hub preserves the timeline. The archive has a 10 GiB budget and targets at least 1 GiB of free space on its volume. Under storage pressure the hub evicts the oldest stills first so more of the text timeline can survive.

Under **Device settings**, enable stills for each device whose event frames may be saved. **View still** opens the matching JPEG. Disabling stills or excluding a source removes its retained images. The event records remain subject to the same rotation.

The startup output identifies the archive and viewer key by path. The default archive sits beside the settings file with the suffix `.history.sqlite3`. To choose a different private directory, pass `--history PATH` on every start. The public demo uses session storage unless given its own archive path. [Data handling](../docs/privacy.md)

When upgrading a running 15-minute dashboard, use the following command **before stopping the old hub**. It copies the entries still available through the paired endpoint, including eligible stills. It can be repeated just before cutover. Start the upgraded hub with `--history` pointing to that same database and reuse the original settings and viewer key. Time already expired from the old session cannot be recovered.

```sh
python -m hub.history --import-from http://127.0.0.1:8765 --viewer-token-file PATH_TO_EXISTING_VIEWER_KEY --database PRIVATE_ARCHIVE_PATH
```

**Last seen** shows the room of the last unambiguous positive and the time the hub observed that result, formatted in the viewer's local time zone. A negative, loss of contact, room rename or exclusion cannot move that sighting to another room. Restarting the hub clears it. Locking a tab clears its key and displayed data. The key grants access to view and edit the assignments.

To open the dashboard on another laptop, use an existing authorized SSH connection to the hub computer. On the viewing laptop run the following, replacing the last argument with the usual login and private address for that computer. Then open `http://127.0.0.1:8765/` **on the viewer** and enter the dashboard key. A phone or spare Android can use an SSH client with local port forwarding from its own loopback port 8765 to the hub's loopback port 8765. The SSH connection must remain open. The page loads all its assets locally.

~~~sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@hub-computer
~~~

The server binds only to the computer's loopback address. Default private settings and key live in the current user's application-data directory. Override them with `--settings PATH` and `--viewer-token-file PATH` outside the repository. Use a separate key for a demonstration if sharing it with someone who should only see fixtures. End the hub with Ctrl+C. [Two-room walkthrough and cleanup](../docs/two-room-pilot.md)

## Tests and longer soak

~~~powershell
python -m unittest discover -s tests -p 'test_hub*.py' -v
python -m hub.bench --seconds 1800 --interval 2 --checkpoint runs/fixture-soak.json
python -m hub.bench --seconds 28800 --interval 2 --checkpoint runs/fixture-soak.json
python -m hub.bench --backend nanodet --config .private/single-node.json --seconds 1800 --interval 2 --checkpoint runs/node-soak.json
~~~

The second fixture command extends the same configuration to eight hours of measured active time. The final command benchmarks one authorized external node through its configured endpoint, using a separate checkpoint. A checkpoint contains aggregate histogram counts, configuration and metrics. It excludes individual observations, addresses, credentials, images and session identifiers. Reuse the same command after interruption. Atomic replace roughly every ten seconds bounds lost progress on a hard stop. A resumed run is reported as another segment and should be referred to as cumulative active time. Choose a new checkpoint for an independent continuous run. Keep live checkpoints in the ignored runs directory.

## Runtime provenance

HOG uses the OpenCV default 64 × 128 pedestrian classifier shipped in the binary. It runs on CPU with one OpenCV thread and OpenCL disabled. The Windows ARM64 base wheel for OpenCV 5.1 omitted the HOG bindings, so the reference installation uses the contrib headless wheel. The wheel packaging is MIT, with OpenCV/Contrib and third-party notices supplied in the distribution. NumPy and psutil are BSD-licensed. No separate HOG model download or Google Mobile Services dependency is needed. [OpenCV packaging and licensing](https://github.com/opencv/opencv-python#licensing), [HOG implementation](https://github.com/opencv/opencv_contrib/blob/5.x/modules/xobjdetect/src/hog.cpp), [NumPy license](https://github.com/numpy/numpy/blob/main/LICENSE.txt), [psutil license](https://github.com/giampaolo/psutil/blob/master/LICENSE)

See the [observation protocol](../protocol/README.md), [public fixture credits](../tests/fixtures/README.md) and [semantic experiments](../docs/semantic-tests.md).
