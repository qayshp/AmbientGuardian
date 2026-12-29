# Why a visible clock can have no camera

[SPIKE-2 · #12](https://github.com/qayshp/AmbientGuardian/issues/12) · December 25, 2026. Source review and simulation only. [Display recovery](https://github.com/qayshp/AmbientGuardian/issues/11) and [physical acceptance](https://github.com/qayshp/AmbientGuardian/issues/4) remain separate.

**Two checked settings do not establish a live session.** One future foreground resume requires both an installation timestamp in `clockRecovery.live` and an [empty app-private file](#stop-from-the-clock). Several paths clear it. Removing the clear in `onDestroy` alone would miss earlier failures and could restore capture after an intended stop.

## Current publication rule

**December 29, 2026 · [6d55d27](https://github.com/qayshp/AmbientGuardian/commit/6d55d27f5930ef4512d42987c33ed6b0f54ff770).** The shared capture service checks Stop, the geometry generation and any full-width framing requirements under its service lock. Both publisher paths report acceptance. A closed feed or publication exception takes the failure path. Only after acceptance can a preview appear. An old or future timestamp is insufficient for recovery. An ordinary delayed frame may carry scene history while the marker waits for a fresh frame. The first eligible frame requires both opt-ins, age 0–2 seconds and a valid installation stamp. Explicitly opting in during a fresh preview is still possible. The clock drops a malformed marker without starting capture.

Local acceptance cannot establish downstream receipt. See the [publication simulation](experiments.md#december-29-2026--camera-publication-and-early-launch).

## Stop from the clock

The activity and capture service must share one process. A clock Start carries a single-use request ID held in that process. The clock's Stop callback cancels the queued request and invokes the active service under the same lock used for publication. The preview becomes unavailable as soon as stopping begins. Hardware and framing cleanup can take longer. A late cancelled Start can briefly show “Camera request cancelled” while the service exits without opening the camera. A stale duplicate must leave a newer live session alone. The separate notification Stop still relies on Android delivering its service action.

[ResumeMarker](../android/node/src/main/java/com/qayshp/ambientguardian/node/ResumeMarker.java) creates an empty `camera-resume.once` file in private no-backup storage only after committing an eligible installation stamp. A failed arm attempts cleanup. Stop removes the file first so a stale preference snapshot by itself cannot restore capture. A foreground attempt must delete the file, remove the preference successfully and satisfy the prior settings, installation and permission checks. A missing half, storage failure on consumption or an older marker without the file leaves the camera off. Start again explicitly with consent if needed. No stored image or identity is involved.

Tests model a lost service message, stale preferences, a failed editor, unavailable private storage and delayed requests. Both persistent operations can fail together. An actual power interruption, a notification action that never reaches the app or a tap the system never dispatches remains unverified. Never infer durable Stop from a checkbox alone. [Evidence](experiments.md#december-29-2026--local-camera-stop)

## Stop across processes

The [camera-free CI probe](../android/clock/src/androidTest/java/com/qayshp/ambientguardian/clock/RecoveryProbe.java) runs in a fresh API 35 emulator. Both recovery choices stay unset. Camera permission must be denied. The [driver](../.github/scripts/android-smoke.py) requires an explicitly selected emulator, checks a distinct process ID for each phase and never taps Start.

| Phase | Expected on the same disposable installation |
| --- | --- |
| Seed | Commit the installation timestamp, a separate witness and an empty proof file. |
| Cancel | A cancelled Stop action cannot be delivered. The timestamp and proof must survive. |
| Interrupt | Invoke the real clear operation and interrupt it after proof deletion, before obtaining the preference editor. |
| Reseed | The witness and timestamp must persist without a proof. Discard the partial marker, then seed a complete control. |
| Stop | Deliver the service action from a visible disarmed clock. Both halves must disappear. |
| Verify | The witness must persist. Neither half may return and consumption must fail. |

The [JVM tests](../android/clock/src/test/java/com/qayshp/ambientguardian/node/ResumeMarkerTest.java) model **both opt-ins enabled** and interrupt both arming and clearing. This matters because the emulator rejects even a complete marker while disarmed. The [publication test](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/PublicationTest.java) uses the actual notification action on a simulated publisher and checks that the visible clock can still stop it after cancellation.

A deliberate interruption followed by process replacement cannot demonstrate durability through a power cut. Cancelling a pending action models non-delivery, without measuring system tap delivery on a physical device. The [earlier preference-only control](experiments.md#december-29-2026--stop-across-processes) predates the [two-part check](experiments.md#december-29-2026--local-camera-stop).

## Historical source review

Reviewed [`3eac2d6`](https://github.com/qayshp/AmbientGuardian/commit/3eac2d6). A file comparison with the [December 18 source](https://github.com/qayshp/AmbientGuardian/commit/d60963b) showed no changes to these paths. Line numbers below refer to this revision.

- [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) (A), [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java) (R) and [manifest](../android/clock/src/main/AndroidManifest.xml).
- [CaptureService](../android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java) (C) and [FrameSource](../android/shared/java/com/qayshp/ambientguardian/transport/FrameSource.java) (F).

## Transitions in the source

These historical rows describe call order at `3eac2d6` assuming successful writes. The [current rule](#current-publication-rule) supersedes the marker and publication order. Android's [commit result](https://developer.android.com/reference/android/content/SharedPreferences.Editor#commit()) matters. Most writes ignore that result. Check persistence in a fresh process when testing shutdown.

| Event | Marker, effect and limit |
| --- | --- |
| Enable or disable clock recovery | A93–104, R32–44. Both settings default off. Changing clock recovery clears `live` and resets tries. Disabling also unchecks camera recovery. These settings alone do not request capture. |
| Configure camera resume | C59–64, 363–370. Remove the old marker. Selecting it with a fresh, non-stopping preview (age ≤2 s) can re-arm immediately. A stopped camera cannot arm from the checkbox alone. |
| First eligible encode | C326–340, 355–361. Under the service lock, encode number one with both options on attempts to persist `lastUpdateTime`. A lookup failure gives −1, unusable at resume. Later ordinary encodes do not repair a missed write. |
| Publication failure | C331–353, F75–84. The marker write precedes publishing and setting the preview. A synchronous exception caught in the frame path enters failure cleanup. A closed source can simply ignore the update. Abrupt loss between write and publication can leave a marker with no delivered frame. |
| Home, hiding controls or returning | A105–108, 257–291, R38–50. Hiding controls leaves the clock running. Activity `onStop` cancels its visible watch. Neither path itself stops capture or consumes the marker. An already active service skips resume. |
| Screen Stop or notification Stop | A224–230, C108–114, 373–389. Both send `ACTION_STOP`. When handled, the first `beginStop` sets stopping, requests marker removal, drops preview and closes publication before asynchronous teardown. Late frames are guarded. A Stop received during teardown hits the early return. Verify delivery and durability separately. |
| Confirmed exit | A238–249. Back from controls returns to the clock. Confirming Exit on an enabled clock disables recovery, clears camera resume and requests Stop for active or starting capture. Cancel leaves intent unchanged. |
| Camera error or disconnect | C138–145, 187–215, 373–395. `fail` enters the same clearing path and reports an error that calls for a manual retry. The display watchdog does not reopen the camera on a timer. A dashboard timeout alone does not invoke this path. |
| Service destruction or abrupt process loss | C113–136, 391–411. `onDestroy` calls `beginStop(null)` even without explicit Stop. A repeated call is a no-op. A [killed process can skip destruction](https://developer.android.com/guide/components/activities/process-lifecycle), leaving the persisted marker. The service returns `START_NOT_STICKY`. |
| Reboot or watchdog | R46–71. Boot starts a new display retry budget. A receiver attempts only the activity. It neither clears nor consumes `live`. When visible, a check can reset tries after a minute. Otherwise at most three launches per budget are requested with [inexact](https://developer.android.com/reference/android/app/AlarmManager#set(int,%20long,%20android.app.PendingIntent)) checks. Reconfiguring also resets this budget. No fixed two-minute camera restart exists here. |
| First eligible foreground resume | A257–273, R24–30. Inactive service and both options on are prerequisites. Remove once, require successful removal and a matching nonnegative installation stamp, then check camera permission and, from API 33, notification permission. Only then request a foreground service. No automatic permission prompt. |
| Permission loss, update or failed start | A211–222, 265–272, C142–145. Denied permission at resume, a changed stamp or a rejected start can spend the marker without re-arming. The service repeats the camera permission check. Granting permission later must never re-create a spent session by itself. |

## Evidence and next check

**December 29, 2026 · New tests against the production code at `3500dd7`.** The local JVM run passed 57 Clock and 10 Node tests with both halves of the marker checked. It also exercised local Stop after cancellation of the notification action. Clock lint reported 16 warnings and no errors. The test APK built locally. To reproduce in the [Android development environment](../CONTRIBUTING.md#android-without-a-device) run `./android/gradlew -p android :clock:testDebugUnitTest :node:testDebugUnitTest :clock:assembleDebugAndroidTest :clock:lintDebug`. The six distinct process IDs require the separate [Android CI job](../.github/workflows/android.yml). The [host test](../tests/test_clock_emulator.py) checks the phase order, rejects a reused process in each later phase and refuses an implicit or physical target. Run `python -m unittest discover -s tests -p test_clock_emulator.py -v` separately from Gradle.

[CaptureMarkerTest](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/CaptureMarkerTest.java) seeds the state **after** the first write with no live hardware or publication. It discards the activity requests, calls the actual service destruction callback in a separate case and injects the failure handler in another. [RecoveryTest](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/RecoveryTest.java) covers foreground consumption and notification Stop. These tests isolate app callbacks. They do not test the provider, abruptly kill a process or verify disk writes across reboot.

On Windows 11 ARM64 with JDK 17 and Android SDK 35, the six original recovery tests passed at `3eac2d6`. With only the new API 28 simulation added, all 31 Clock JVM tests passed in a 79 s offline Gradle run. From `android/`, run `./gradlew :clock:testDebugUnitTest` (or `.\gradlew.bat :clock:testDebugUnitTest` in PowerShell). The new cases confirmed that discarded display launches leave one consumable marker after exhaustion. Destruction alone cleared it. The failure callback cleared it before destruction. Both options stayed enabled. `javap -private -c` on the debug `CaptureService.class` confirmed the commit precedes both publisher calls. The test seeds the intermediate state. Its existence in a real failure remains unmeasured.

The [December 18 trial](experiments.md#december-18-2026--portal-recovery-trial) found that manually reopening after a process crash restored capture. After reboot the marker was absent before the boot launch attempt, and Start was needed. A teardown clear, a prior failure, an earlier consume or a write that never persisted require different evidence. The blocked launch itself cannot explain an earlier absence. The [later provider interruption](experiments.md#december-25-2026--passage-review-and-portal-interruption) illustrates the error path. It does not identify a reboot cause.

1. [PublicationTest](../android/clock/src/test/java/com/qayshp/ambientguardian/clock/PublicationTest.java) covers a real closed local publisher and frames arriving after the service handles both kinds of Stop. RecoveryTest also models early resume before boot and a malformed marker. Each of those JVM cases stays in one test process. The [separate emulator probe](#stop-across-processes) covers a successful removal across processes.
2. The [one-use tests](../android/clock/src/test/java/com/qayshp/ambientguardian/node/ResumeMarkerTest.java) isolate failures of either storage path. The [process checks](#stop-across-processes) cover separate interruption and cancellation cases. Keep hardware and both recovery choices disarmed during process tests. Only an approved physical trial can test actual notification delivery and display return. Count automatic starts separately from explicit Start.
3. If these cases still leave device behavior unexplained, propose a separately approved debug-only trace. Record a bounded sequence of reason codes, marker-present flags, write outcomes and activity or service callbacks across processes. Inspect on the next boot **before** opening the clock. No frames, names, identifiers, tokens or unbounded logs. A missing final record after abrupt loss is inconclusive.

A later repair needs a reviewed definition of eligible interruption, durable cancellation and bounded retries. Test that only a previously live, permitted, unchanged and still authorized session resumes once in the foreground. Require a new fresh frame before re-arming and independent advancing host samples before claiming coverage. Keep the clock usable on every failure. No policy to resume after an ambiguous Stop or camera error is approved by this investigation.
