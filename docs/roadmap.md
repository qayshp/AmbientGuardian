# Readiness for supervised testing

Use the private repository's [Actions runs](https://github.com/qayshp/AmbientGuardian/actions) to choose a tested commit. Run the first field pilot with an observer who can label the room and stop capture. The fixed-wide Portal framing probe is reproducible from this repository. The interactive alignment viewer and its 1280 × 720 capture variant were workstation prototypes. The standard GuardianNode APK still requests up to 640 × 480. Record which capture build, view and model were used for each result.

| Check | Suggested first trial | Evidence to keep |
| --- | --- | --- |
| Repeat the setup | From a clean checkout, have a second operator build or open the selected version, start one source, inspect the whole frame and stop it. On the Portal, verify two consecutive full-width crop reports before choosing a frame. | Commit, build, resolution, successful setup and shutdown. Make the exact 720p alignment workflow reproducible before handing it to another tester. |
| Establish field of view | Put the device in its intended powered position. In the full frame, check the usual chair with someone seated normally and with their head turned. Check both hips, knees and ankles. Repeat in daylight and normal evening lighting. | For each joint, distinguish visually in frame, obscured or outside the frame from whether the model accepted it. Keep posture experimental until seated trials yield repeatable results. |
| Measure presence with known ground truth | In each lighting condition, repeat a seated-still start, standing, an exit to an empty room, and re-entry three times. Mark each transition when it happens. Include an empty chair, a mobility aid alone if available, and a TV showing a person. | Report hits, misses and unknowns separately for occupied intervals, false positives and unknowns for empty intervals, and time to first fresh result after each transition. A single missed detection cannot establish that the room is empty. |
| Exercise interruption and recovery | During an attended session, stop the source or interrupt its link, then restore it. Test a normal device restart separately. | Once a frame expires, the display must cease reporting it as current. Confirm that the first accepted result after recovery is fresh, Stop releases the camera, and the original clock and framing return. |
| Run with the clock | After the short checks pass, run a 30-minute physical-camera trial in the actual clock configuration. Check minute changes and stop behavior during and after capture. | Fresh samples versus scheduled polls, longest gap, clock ticks and final state. The Portal has delivered camera frames with its caregiver activity visible; simultaneous physical capture behind the separate Day Clock remains unresolved. |

These are proposed pilot checks. Public-photo tests establish repeatability for specific images. The labeled field trials provide the evidence for deciding whether the placement and model work in the room.

An abrupt Portal power loss during alignment previously left the temporary session lock and camera grant behind after reboot. Recovery required manual cleanup. Before an independent pilot, verify that relaunch can recognize a lock from an earlier boot, restore the intended permission state and start a fresh session. Keep power stable while settling on the camera position.

## Fire framing

**Check the Fire's framing before changing the detector.** The 30-second standing repeat yielded 15 fresh person detections, beginning with the first frame. The first trial gave five initial negatives while the volunteer reported standing in view, and its later results could not be aligned to the volunteer's exit. Neither trial included a visual inspection, a confirmed empty-room interval or a seated observation. A direct check can establish which part of the room reaches the model and how large a person appears in the chair.

1. Give the operator advance notice and obtain agreement from everyone who could appear. Keep the Fire in its normal clock position. With specific agreement to inspect a transient image on the approved private device, have the volunteer stand at the test position. Use one fresh frame from the same feed the detector receives. Inspect it in memory, then discard it.
2. Check whether the frame shows the volunteer's body, where the chair and adjacent floor fall, and whether the feed is rotated or mirrored. An agreed gesture to one side can verify orientation. Pair the visual observation with the detector result for the same frame. Record only coarse findings, such as “outside the frame,” “partly visible” or “clearly visible, missed.” If framing needs adjustment, repeat this check before tuning NanoDet.
3. Once chair coverage is confirmed, start a fresh trial with the consenting volunteer already seated and still. Check the initial result, then try looking away. Agree on a specific cue for stepping out so that fresh observations can be compared with a confirmed empty interval before the volunteer returns. Report misses separately and keep images out of the record.
4. Check the camera indicator and Stop control with the caregiver. Stop capture, verify the camera client has released the device, and confirm the clock's displayed minute advances. A longer Fire camera-plus-clock soak follows the framing check.

## Portal clock and camera coexistence

The first Portal trial yielded 15 unavailable polls after returning to Day Clock. In the 20-second repeat, the volunteer confirmed readiness and GuardianNode's ordinary caregiver activity stayed in the foreground. GuardianNode used camera 0 while the stock AI service used camera 1. The private computer returned a fresh person detection on all 10 polls, beginning with the first. The node saw 28.7 YUV frames/s at 640 × 480 and produced 0.99 JPEG/s. Both camera clients could coexist in this arrangement. The cause of the first trial's failure is unresolved.

The integrated [GuardianClock prototype](../android/#guardianclock-prototype) keeps its own clock activity visible as the shared capture service acquires frames. A longer trial can measure clock updates, frame freshness, recovery from interruption and readability from the usual chair. Day Clock remains available as the fallback.

The Portal's stock presence marker is worth testing during a separately agreed entry/exit interval using only the narrow ADB observer. A repeatable stock signal with measured expiry could remove the need for a second Portal camera client. Changes in the deployed clock, special log permissions, native pose estimation and notification delivery can wait for the result of this test.

## Future clock prompts

A later version could display one short caregiver-authored message beneath the clock, such as a calendar heads-up or a bedtime reminder. Scheduling, delivery and dismissal need a separate design. The prototype currently derives the daypart directly from local time.
