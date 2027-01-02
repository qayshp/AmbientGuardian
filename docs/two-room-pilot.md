# Supervised two-room dashboard

The top card shows the **last unambiguous sighting**, its room, the hub observation time in the viewer's local time zone, and its age. If exactly one enabled room has a fresh positive, that room can be current even if its peer is unavailable. With zero or multiple distinct positive rooms, current location is unknown and the last sighting retains its room and time. A negative describes one camera frame. The pilot assumes one consenting volunteer.

## Rehearse without cameras

Follow the [isolated demo instructions](../CONTRIBUTING.md#isolated-dashboard). Use the local address and viewer file printed at startup. For the history restart check only, supply a new disposable archive as described there. The viewer key grants access to the timeline, retained stills, device settings and **Add a passkey**. Refresh the page to verify the browser stays unlocked. Use **Lock dashboard** when stepping away from a shared computer. Keep camera credentials on the devices and hub. [Passkey setup](../hub/#local-room-dashboard)

| Rehearsal check | What to observe |
| --- | --- |
| Rename and toggle a source | Both viewers show the change. An excluded source stops contributing evidence. |
| Rename a room, then move one device | The room’s new name appears on prior events and in the room filter. The moved device’s prior events stay associated with their original room, and the next event from the device appears in its new room. |
| Merge two names for the same room | The kept room's filter includes events and stills from both original rooms. Devices assigned to the old room appear in the kept room, and earlier records retain their original room IDs. |
| Six public-photo phases | A only, both positive, B only, both negative, both unavailable, then A only. Compare the current room to the fresh source cards. Ambiguity and loss of coverage preserve the last unambiguous sighting and its time. |
| Reading older events | With enough fixture events for multiple pages, scroll partway down, load older rows, let a fresh event arrive and reconnect. Preserve the reading position and older entries. Show new events only on request while reading. Rename a device in another viewer and check the loaded labels and still captions. |
| Viewer disconnect | Current evidence expires and the last-sighting time stays fixed. Reconnect to fetch current metadata. |
| Hub restart | Use the same settings file. Labels, rooms and inclusion persist. Reuse the same history file to retain the event timeline and stills. The overview’s live sighting starts empty until a new unambiguous detection. |

The demo phases last eight seconds. The hub samples both sources together every two seconds. A device card can update before its peer. The room summary waits for the results of the same sampling round before accepting a new sighting. This keeps the faster source from claiming the doorway when both see a person.

## Pair two physical sources

These manual steps are for a new, authorized test. They require the [operator arrangements](../CONTRIBUTING.md#physical-and-deployment-boundaries), Android Platform Tools and a new owner-only directory assigned to `$PrivateDir`. Keep any existing deployment, key files and history separate.

Select the Portal and one Fire. Keep Day Clock installed. Record the foreground app, camera ownership and permission baseline privately. Camera-free staging uses existing per-install tokens. A fresh installation creates its token on the first attended Start. [GuardianClock controls and rollback](../android/README.md#guardianclock-prototype)

Forward each tablet's loopback port 18774 over an existing **USB or encrypted private ADB** connection. In PowerShell, use the matched ADB client and explicit serials from the private inventory.

```powershell
$portalPort = (& $Adb -s $PortalSerial forward --no-rebind tcp:0 tcp:18774).Trim()
$firePort = (& $Adb -s $FireSerial forward --no-rebind tcp:0 tcp:18774).Trim()
$env:AG_PILOT_PORTAL_TOKEN = (& $Adb -s $PortalSerial exec-out run-as com.qayshp.ambientguardian.clock cat files/node-token).Trim()
$env:AG_PILOT_FIRE_TOKEN = (& $Adb -s $FireSerial exec-out run-as com.qayshp.ambientguardian.clock cat files/node-token).Trim()
```

Record both allocated ports. Confirm distinct, loopback-only listeners and the intended mappings in `adb forward --list`. If setup fails partway, remove any mapping this session created.

Keep the source config, viewer key and settings **outside the repository**. Replace the example ports below with the allocated ones.

```json
{"sources":[
  {"id":"portal","url":"http://127.0.0.1:19001/v1/frame","token_env":"AG_PILOT_PORTAL_TOKEN"},
  {"id":"fire-a","url":"http://127.0.0.1:19002/v1/frame","token_env":"AG_PILOT_FIRE_TOKEN"}
]}
```

Save the first file as `sources.json` and the following example as `settings.json` in that directory. Keep the same source IDs. This fresh example leaves stills off. Never replace existing settings with it. The browser can edit labels, rooms and inclusion.

```json
{"sources":[
  {"id":"portal","label":"Portal Go","room":"Room A","enabled":true,"event_images":false},
  {"id":"fire-a","label":"Fire tablet","room":"Room B","enabled":true,"event_images":false}
]}
```

```powershell
python -m hub.dashboard --config "$PrivateDir/sources.json" --settings "$PrivateDir/settings.json" --viewer-token-file "$PrivateDir/viewer.key"
```

With both cameras off, a new session should show two unavailable sources, current location unknown and no last sighting. The operator starts capture separately. The activity list shows metadata. Selecting **View still** fetches one retained image when the source has opted in.

## When a clock loses Wi-Fi

**Camera · on** reports local capture. Check **Camera updates** on the dashboard to see when the hub last heard from the device. Reconnecting can resume delivery immediately. Keep the device in its agreed position and confirm that monitoring is still intended.

1. On a Fire tablet, swipe down to Quick Settings and long-press **Wi-Fi**. If Wi-Fi is on but the saved network shows **Authentication Problem**, tap the intended saved network again and choose **Connect** if offered. A quick toggle alone may leave the tablet disconnected.
2. Wait for **Connected**, then return to GuardianClock. Preserve the saved network. A reboot can interrupt wireless ADB and require USB setup again.
3. Verify fresh, advancing updates for that room. If the tablet is already connected and the hub still has a gap, check the private network and transport separately. A recovery notification can arrive later because it requires [sustained updates](../hub/README.md#camera-alerts).

## View from a second device

On a viewer with existing SSH access, substitute its authorized hub alias. Keep the session open, visit `http://localhost:8765/` on the viewer and pair with the viewer credential.

```shell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@hub
```

A spare Android on authorized USB or encrypted ADB can use its own loopback. The example uses port 8765 at both ends. Check existing rules with `reverse --list` and verify the resulting listener is loopback-only with `ss -ltn`. Leave the live source clocks on their clock faces.

```powershell
& $Adb -s $ViewerSerial reverse --no-rebind tcp:8765 tcp:8765
# After the viewer session
& $Adb -s $ViewerSerial reverse --remove tcp:8765
```

## Checking the activity timeline

With an observer and the clock face visible, record the room and local time of each cue independently. Try four cues per placement: a light switched on, a light switched off, a hand or shoulder moving partly into view, and a person entering full view. Leave at least ten seconds between cues so the operator can distinguish responses. Add a quiet interval to count spontaneous events. Repeat with the person detector reporting low contrast if practical.

Compare the observer’s notes with **Event timeline**, including missing and duplicate events and the delay to appearance. A switch can leave the view almost unchanged, especially in daylight. A partial body can produce movement with no confirmed person. Check that a movement or brightness event on its own leaves **Last seen** intact. With stills enabled, open **View still** and compare it to the labeled event. Count missing stills separately from missing events. Keep household images and raw timelines out of the project record.

## Attended walkthrough and shutdown

1. Agree on the two rooms, which areas each camera can see, and the intended observation period. Obtain agreement from everyone who could enter the views. An observer records timestamps and coarse room labels independently of the dashboard. Keep raw images and household activity records out of the repository.
2. After consent, open GuardianClock and inspect Camera controls. An [opted-in interrupted session](../android/README.md#guardianclock-prototype) may resume on opening. Choose Start only if stopped. Grant the ordinary camera permission if prompted. With consent, check the transient full-frame preview, then return to GuardianClock's clock face. Confirm that both clocks advance and that enabled source cards reflect fresh data on the paired viewer.
3. Have the volunteer visit Room A only, cross the doorway, enter Room B only, leave both views and return through the doorway. Mark actual room, sequence and cue time, including shared views and blind intervals. Compare the dashboard's current room, last sighting and age with those cues. Count correct results, missed or wrong rooms and unknown intervals separately. At the usual low-light setting, record whether the camera provides usable evidence.
4. Stop each camera with GuardianClock's normal Stop control. Confirm each project camera client releases, the hub loses coverage and current location ages to unknown. Restore the starting camera permission and re-open Day Clock on each tablet. Confirm the visible time and the original Portal framing.
5. Close the viewer tunnel and stop the hub with Ctrl+C. For the manual host setup, remove just the two forwards created for this session and clear the per-process source environment variables. The viewer pairing key and labels may remain private for the next session. A later hub starts with no prior sighting.

```powershell
& $Adb -s $PortalSerial forward --remove "tcp:$portalPort"
& $Adb -s $FireSerial forward --remove "tcp:$firePort"
Remove-Item Env:AG_PILOT_PORTAL_TOKEN, Env:AG_PILOT_FIRE_TOKEN -ErrorAction SilentlyContinue
```

## Checks completed

These are [December 2 fixture and browser checks](https://github.com/qayshp/AmbientGuardian/issues/1#issuecomment-7361906728) from the initial dashboard period ([implementation](https://github.com/qayshp/AmbientGuardian/commit/6998e75)). The table above includes later features. Use the [December 9 archive evidence](https://github.com/qayshp/AmbientGuardian/issues/2#issuecomment-7569304714) and [room tests](../tests/test_rooms.py) for those additions.

- The host demo exercised all six public-fixture phases. Two independent Edge browser contexts at 1280 × 800 and 360 × 760 verified pairing, shared settings, renaming and inclusion changes, a known room, connection loss with the last-sighting time preserved, reconnection and locking. The pages made only loopback requests. Restarting the hub in a fresh process preserved the edited assignments and cleared the earlier positive sighting.
- The physical Portal lab published a public upright-person photo and the Fire lab a public cat photo over separate encrypted ADB forwards. With the common sampling clock, all six rounds in 11.52 seconds returned a Portal positive and a Fire negative. The summary waited for both results and then reported Room A in all six rounds. Both original Day Clock screens stayed foreground. The labs stopped and their temporary forwards were removed.
- In a separate full demo cycle, the previous sighting kept one room and one timestamp across all 58 browser-API reads taken while both cameras reported a person. These repeated reads check display consistency and do not count as 58 independent model predictions.
- An Android HTTP client retrieved the real fixture pairing page through a temporary loopback-only reverse. The mapping was removed. The laptop's existing SSH service returned an OpenSSH banner on its private network address. A full SSH browser session from an independent phone or laptop remains untested.
- The observer-labelled household walk is pending. Stillness, floor-level posture and caregiver notifications have separate [pilot criteria](roadmap.md).
