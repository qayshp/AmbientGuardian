# GuardianClock, GuardianNode and GuardianHub on Android

The dedicated GuardianNode capture APK (`com.qayshp.ambientguardian.node`) contains no model or native library. The developer lab (`com.qayshp.ambientguardian.lab`) supplies on-device GuardianHub inference, fixture streams and benchmarks. GuardianClock is a separate app that embeds the same capture service and installs alongside Day Clock. GuardianClock and GuardianNode open the front camera after **Start camera** and ordinary runtime permission. Both provide Stop in their camera controls and ongoing capture notification. The lab has no camera permission or launcher activity. Plan for manual startup. GuardianClock also has experimental opt-in recovery. [Room monitoring roadmap](../docs/roadmap.md)

For portable builds and JVM tests start with [Android without a device](../CONTRIBUTING.md#android-without-a-device). All installation, ADB and camera procedures below assume [operator authorization](../CONTRIBUTING.md#physical-and-deployment-boundaries). Run the PowerShell examples from `android/` unless indicated.

## GuardianClock prototype

**Before opening an existing clock**, confirm consent and the intended session. In Camera, **Restore clock after reboot or crash** and **Also resume a live camera until Stop** default off. With both enabled a manual reopen can resume an interrupted camera. Inspect status first. Use Stop on the device or notification to disarm the session before maintenance. Back to clock leaves capture running. Back from the clock offers a confirmed exit when recovery is enabled. The [Portal trial](../docs/experiments.md#december-18-2026--portal-recovery-trial) required manual reopening after both interruptions and manual Start after reboot. Preserve Day Clock as fallback. [Recovery behavior](../docs/architecture.md#android-and-computer-components)

The GuardianClock prototype requires Android 9 (API 28) or newer. From the `android` directory, build with JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. Set `$adbTool` to your Android platform-tools ADB executable and `$portalSerial` to the Portal's authorized ADB serial. For a first installation these commands add a distinct launcher entry named **GuardianClock**. On a Fire with adopted storage choose internal storage as shown under [Build](#build). Check for an existing package first and preserve it and its data.

~~~powershell
.\gradlew.bat :clock:assembleDebug
& $adbTool -s $portalSerial install clock\build\outputs\apk\debug\clock-debug.apk
& $adbTool -s $portalSerial shell am start -n com.qayshp.ambientguardian.clock/.ClockActivity
~~~

The initial screen shows the device's local time and date. Open the camera controls and press Start to begin a session. On the Portal the clock requests fixed-wide framing at 1280 × 720. The preview fits the delivered image inside the available area with its aspect ratio preserved. Return to the clock to keep capture running, or use Stop to release the camera. Open the **Day Clock** launcher entry to resume the original clock after stopping.

For the household pilot, follow the [integrated clock pairing steps](../docs/two-room-pilot.md#pair-two-physical-sources). The developer scripts `live_hub.py` and `direct_trial.py --started-camera` target the standalone Node package.

### Fullscreen clock and system bars

GuardianClock hides the status bar and the Back, Home and Recents strip while its window is showing, including the camera controls. On Android 9 and 10 (API 28-29, including the two Fire 7 tablets and Portal Go) it requests the legacy sticky immersive flags with stable layout. On API 30 and newer it uses `WindowInsetsController` with transient reveal by swipe. The activity requests the hidden bars on the first display and on each pane change, on foreground resume, when focus returns after a system or permission dialog, and after recreation or rotation. Stable navigation and gesture insets keep the camera action and camera buttons above a side navigation bar or the bottom gesture area. The Portal 32dp clearance and the preview `fitCenter` aspect ratio stay unchanged.

An edge swipe reveals the bars temporarily; the system hides them after its timeout. The app does not poll, intercept gestures, re-hide bars while the user swipes or use kiosk mode, navigation locks, launcher changes, OS settings or new permissions. Quick Settings, long-press Wi-Fi, Settings, Back, Home, Recents, permission dialogs and the recovery exit dialog remain normal. Camera status and controls, Start, Stop and Back to clock stay available with the bars hidden or transiently visible. Camera capture, recovery, consent, notification and networking behavior are unchanged. [Immersive clock verification](../docs/experiments.md#january-2-2027--immersive-clock-system-bars)

**Manual verification for an authorized operator.** Start with the camera off and preserve Day Clock, existing data and the prior state. Use only an approved window; this checklist grants no pilot access or deployment authority.

| Check | Fire 7 tablet (Fire OS 7 / Android 9, API 28) | Portal Go (Android 10, API 29) |
| --- | --- | --- |
| Clock display | Open GuardianClock. Both bars stay hidden on the clock; time, weekday, date and day period are stable. | Same; also confirm the bottom 32dp clearance keeps the camera action and controls above Portal's bottom 25px intercept. |
| Edge swipe and timeout | Swipe from the top or bottom edge. Bars appear transiently and the system hides them after its timeout without the app fighting the swipe. Repeat a few times. | Same. |
| Quick Settings, Wi-Fi and Settings | Swipe to open Quick Settings, long-press Wi-Fi, open Settings without changing it, then return with Back. The clock resumes with bars hidden. | Same. |
| Normal navigation | Use Back, Home and Recents. Return from Home or Recents. Bars hide again and clock fields stay stable. | Same. |
| Camera controls | Open Camera. Check status, Start/Stop and Back to clock remain visible and reachable with bars hidden and transiently visible. Open and cancel the permission dialog if it appears. | Same; check the preview keeps its aspect ratio and framing. |
| Lifecycle | Rotate the device on the clock and on camera controls. Close a system or recovery dialog. Bars hide again with no clipping or shift. | Same; note any firmware behavior that keeps a bar visible. |
| Exit and restoration | With recovery enabled, use Back from the clock, read the exit dialog, cancel, then confirm exit only if authorized. Stop any capture and restore the prior state. | Same. |

Record the device build, APK revision and observed behavior separately. Requested flags in a unit test or emulator behavior on API 35 do not establish Fire OS or Portal firmware behavior.

The integrated clock and the standalone node use the same authenticated snapshot protocol and default loopback port 18774. Start only one of them on a device. For developer pairing with the integrated clock, the per-install bearer token belongs to `com.qayshp.ambientguardian.clock` in its private `files/node-token`. A computer hub can use the established private tunnel. [Hub configuration](../hub/)

### Local scene events during capture

GuardianClock starts its scene sampler when the caregiver starts the camera. Returning to the clock keeps that same capture session active. Stop closes the endpoint and clears the scene journal. Launching the clock by itself leaves the sensor off.

The sampler checks a 32 × 24 grid of luminance averages up to eight times a second before JPEG throttling. A brightening or dimming requires a change of at least 24 luma levels in the same direction across three quarters of the grid for at least 625 ms. Localized movement requires a connected region of changed cells on two successive samples after subtracting the median change across the scene. One second of quiet rearms the movement detector. A new session, a sampling gap longer than 800 ms, or a change of image geometry starts a new baseline. The confirmation frame is eligible for immediate JPEG encoding. Auto-exposure can change image brightness, and moving objects, shadows and screens can produce motion. Neither measurement identifies a person. Doorway direction requires placement-specific calibration and is unavailable in this build.

The authenticated frame response repeats up to 16 recent events for up to 10 seconds. Each record identifies the first published JPEG showing the event and uses that image's capture timestamp. An authenticated hub can request optional still evidence for subsequent events by renewing a six-second lease during frame polls. While leased, the node holds at most four event JPEGs totalling at most 2 MiB in RAM. Later snapshots can differ from the original event image. The exact event image can be retrieved by session and event ID while held. Revoking the lease or stopping capture clears the cached images. The sampler and journal write no images to disk. [Snapshot protocol](../protocol/)

## Build

Use JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. Set `JAVA_HOME` and `ANDROID_HOME` to those installations. The project wrapper pins Gradle 8.10.2 and its distribution checksum. The project uses Android Gradle Plugin 8.7.3. All four app modules compile and target API 35. Node and Lab require API 24 or newer. Clock and M0 require API 28 or newer. The lab APK ships native libraries for ARMv7 and ARM64; CI replaces its ABI filter with x86-64 for the emulator. None of the app modules defines a release signing config; the [release notes](../docs/guardianclock-updates.md#why-the-current-builds-need-a-transition) record the version and signing limits. A first build needs internet access to obtain dependencies. Build the standalone Node and Lab APKs from this directory.

~~~powershell
.\gradlew.bat :node:assembleDebug :app:assembleDebug
~~~

In PowerShell, set `$adbTool` to an installed platform-tools ADB executable. Inspect the already authorized device list privately and set `$nodeSerial` and `$hubSerial` to the exact intended serials. Device serials, tunnel addresses and secrets belong outside this repository. Where the tablet uses adopted storage, choose internal storage for these dedicated test apps. On the tested Fire, default installation ran successfully on the adopted volume but Android's debug-only `run-as` could not access app-private pairing data there.

~~~powershell
& $adbTool devices -l
& $adbTool -s $nodeSerial install --force-uuid internal node\build\outputs\apk\debug\node-debug.apk
& $adbTool -s $nodeSerial install --force-uuid internal app\build\outputs\apk\debug\app-debug.apk
& $adbTool -s $hubSerial install --force-uuid internal app\build\outputs\apk\debug\app-debug.apk
~~~

Skip the capture APK if running only fixtures. Inspect any preexisting package with these application IDs before using `install -r` for a project update. No Day Clock package, user data, startup setting or launcher change is necessary.

### GuardianClock Home release build

The `:clock` release build type is **GuardianClock Home**. It uses application ID `com.qayshp.ambientguardian.clock.home`, a distinct adaptive icon and the label **GuardianClock Home**. It is non-debuggable. The debug clock keeps package `com.qayshp.ambientguardian.clock`, label **GuardianClock** and its own data. Android therefore installs Home beside the debug clock and Day Clock with separate permissions, pairing and settings. Home currently inherits the experimental opt-in recovery controls from the shared clock code. The proposed first Home release plans manual Start on first install, upgrade and reboot. Decide whether to remove or validate recovery before household use; see [clock recovery](../docs/deployment-proposal.md#clock-recovery).

Home is unsigned in this change. No signing config, release workflow or published Home release exists yet. Build it from `android/` with:

~~~powershell
.\gradlew.bat :clock:assembleRelease
~~~

The output is `clock\build\outputs\apk\release\clock-release-unsigned.apk`. The committed version defaults are `versionCode` 1 and `versionName` 0.1.0. Override them with `-PhomeVersionCode=<positive integer>` and `-PhomeVersionName=<x.y.z>`; invalid values fail the build. Keep release versions in the reviewed commit. [Release contract and remaining work](../docs/guardianclock-updates.md#why-the-current-builds-need-a-transition)

Status at December 23, 2026: the Home release variant builds unsigned. No Home signing key, release workflow, published update, device install check or ADB-free pairing exists yet. Next, add the dedicated Home signing key and protected release workflow. Acceptance for this change: the release APK reports package `com.qayshp.ambientguardian.clock.home`, label **GuardianClock Home**, version defaults 1 and 0.1.0 and no debuggable flag, while the debug clock is unchanged.

## M0 install and boot test app

The [debug-only M0 lab](m0test/README.md) tests a user-confirmed self-update and records boot and replacement separately. It has no camera or network permission. The test service is opt-in. The Android workflow builds the pair as a separate artifact and checks that both APKs share one signer. Physical installer prompts and reboot recovery require attended verification. Keep M0 out of household releases.

## Camera-free CPU measurements

[LabRunner](app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) polls at most two inputs sequentially. Sampling interval and freshness limit are independent. The default age limit is 5,000 ms. Set `-e max_age_ms 2000` explicitly for a two-second deadline. The [paired fixture helper](fixture_pair.py) and [direct helper](direct_trial.py) use `bench_args` without this flag. Their two-second polling interval still permits five-second-old results. [CI smoke checks](../.github/scripts/android-smoke.py) use 20,000 ms for emulator correctness. Never score those results as meeting the dashboard deadline.

`processed` counts accepted results. Account separately for `schedule_skipped`, missed source sequences, stale input, duplicates and unavailable results. Count slots against the agreed measurement window. [M0B timing notes](../docs/deployment-proposal.md#capacity-experiment) explain a known end-of-run overcount risk. A single local fixture bypasses source transport. Three timed inputs plus storage and a viewer need new work for [M0B](../docs/handoff.md#pick-up-the-next-task).

Run the lab on either device for a bounded duration. It starts a new detector, reports a process-CPU percentage in units of one core, samples process PSS, and returns nearest-rank latency percentiles. The current runner retains exact samples through 4,096 per metric and uses a fixed-seed uniform reservoir beyond that limit. Each distribution reports its population and retained count. Sampling runs at fixed local elapsed-time deadlines and skips overdue slots. Add `-e show true` for individual diagnostics on public fixtures. The instrumented process ends after the specified duration. A successful result includes `INSTRUMENTATION_RESULT: summary=`; instrumentation alone can exit the ADB shell successfully even if Android reports a crash.

~~~powershell
& $adbTool -s $nodeSerial shell am instrument -w -e mode local -e backend nanodet -e fixture walk.jpg -e seconds 20 -e interval_ms 2000 -e max_age_ms 2000 com.qayshp.ambientguardian.lab/.LabRunner
~~~

Available backends are `hog` (default, one CPU thread, grayscale, max long edge 640, OpenCV's default 64×128 HOG people detector) and `nanodet` (NanoDet-Plus 416 px, OpenCV DNN CPU, one thread). Both use a new image at startup and at each scheduled analysis, independent of motion. A repeated public photograph with new producer timestamps models an unchanged scene. The HOG margin and NanoDet class score are uncalibrated. Confidence and posture remain null. The lab presence decision has no fall or identity semantics. The app bundles the neural graph for offline operation. The HOG bounding box on `walk.jpg` fell on background. The small person was outside that box. See the fixture documentation for the localization audit. These repeated images provide execution-cost measurements. [Localization audit and scenario results](../docs/semantic-tests.md)

For Fire-to-Portal trials, use the authorized encrypted ADB links for both devices. `fixture_pair.py` allocates one host loopback forward and one scoped Portal reverse. The computer relays bytes between Android devices. Inference runs on Portal. See the investigation's separate results for any direct transport. This fixture runner never starts a physical camera. It authenticates each JPEG request with a device-generated bearer secret read from app-private storage through authorized debug ADB. An unauthenticated probe must return 401 before the trial starts.

~~~powershell
$env:AG_NODE_SERIAL = $nodeSerial
$env:AG_HUB_SERIAL = $hubSerial
python fixture_pair.py --adb "$adbTool" --backend nanodet --seconds 20
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 20
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 16 --freeze-after-ms 3500
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 20 --restart-source-at 5 --downtime 5
~~~

`--dual` adds an independent loopback publisher on Portal and runs both inputs through the JPEG transport and the common inference code. Fire supplies the wide walk photograph and Portal the negative cat photograph. Both fixture publishers stamp a new sequence about every 500 ms. The default hub examines each input every 2,000 ms. These fixture production rates are independent of all physical cameras. Live mode can receive from two separately started camera APKs. Counters, session IDs, ages and errors belong to each input. The hub serializes inference and uses a maximum of one in-flight request. It consumes the latest available frame. A 2.5-second elapsed deadline applies during JPEG body reads, with a 1.5-second per-read timeout. An already blocked read can extend that deadline by up to one read timeout. A slow first input can delay a later input in the same cycle. Source sequence gaps count unpolled source images. Expired and repeated frames produce unknown presence. Identical pixels alone never invalidate a new source frame. The default result-age limit is 5 seconds. Age conservatively includes the whole request duration plus local decode and inference. The producer declares whether its clock starts at image delivery, real-time sensor exposure or fixture publication. A disconnected camera or network produces unknown.

A longer fixture soak can resume at completed 30-minute boundaries. Each segment starts new lab processes. For an uninterrupted 8-hour run instead, pass `--seconds 28800` to one invocation. These commands write only aggregate fixture summaries locally. Run one controller per device pair at a time.

~~~powershell
$runDir = Join-Path $env:TEMP 'ambientguardian-fixture-soak'
New-Item -ItemType Directory -Force $runDir | Out-Null
foreach ($segment in 1..16) {
    $completed = Join-Path $runDir ("segment-{0:D2}.jsonl" -f $segment)
    if (Test-Path -LiteralPath $completed) { continue }
    $partial = "$completed.partial"
    python fixture_pair.py --adb "$adbTool" --dual --backend nanodet --seconds 1800 > $partial
    if ($LASTEXITCODE -ne 0) { throw "Segment $segment did not finish" }
    $lines = Get-Content -LiteralPath $partial
    if ($lines.Count -ne 2) { throw "Missing device summaries" }
    $hubResult = ($lines[0] | ConvertFrom-Json).hub
    if ($hubResult.remote.processed -lt 1 -or $hubResult.'local-loopback-fixture'.processed -lt 1) {
        throw "Missing usable input in segment $segment"
    }
    Move-Item -LiteralPath $partial -Destination $completed
}
~~~

## Direct Wi-Fi experiment

With `AG_NODE_SERIAL` and `AG_HUB_SERIAL` set to the explicitly selected, authorized private ADB endpoints, run `python direct_trial.py --adb "$adbTool" --seconds 20 --dual` from this directory. Both devices must be on the same private Wi-Fi subnet. The fixture node listens with TLS on its own private WLAN address and accepts the paired hub address only. The Portal pins the certificate transferred during developer pairing and authenticates each snapshot request. In fixture mode, the run rejects an altered pinned certificate and a wrong bearer before timing valid images. With `--started-camera`, it checks a wrong bearer only and does not run the altered-pin refusal check. It needs no ADB port forward or reverse for the frames. This is a bounded debug exercise, with ADB still used for control.

For an approved live check the node settings also offer **Direct Wi-Fi HTTPS**. Enter the node and allowed hub Wi-Fi addresses before Start. Only after explicit camera consent and manual start can `direct_trial.py --started-camera` attach to that source. This option does not start or stop the camera; stop the node in its notification or settings after testing. The default camera flow remains loopback-only. Camera optics and live transport are separate from the public fixture experiment.

The direct controller emits one JSON object. In fixture mode it contains the hub and fixture-publisher summaries; with `--started-camera` it contains the hub summary and verification flags, with no `node` summary. In fixture mode the publisher starts earlier and runs for 45 seconds longer than the requested measurement. For a resumable eight-hour direct fixture test, use the block below. A rerun starts at the first missing segment. Each segment performs a new pairing check and starts fresh processes. For one continuous eight-hour trial use a single `--seconds 28800 --dual` invocation.

~~~powershell
$runDir = Join-Path $env:TEMP 'ambientguardian-direct-soak'
New-Item -ItemType Directory -Force $runDir | Out-Null
foreach ($segment in 1..16) {
    $completed = Join-Path $runDir ("segment-{0:D2}.json" -f $segment)
    if (Test-Path -LiteralPath $completed) { continue }
    $partial = "$completed.partial"
    python direct_trial.py --adb "$adbTool" --seconds 1800 --dual > $partial
    if ($LASTEXITCODE -ne 0) { throw "Direct segment $segment did not finish" }
    $record = Get-Content -Raw -LiteralPath $partial | ConvertFrom-Json
    if ($record.hub.remote.processed -lt 1 -or $record.hub.'local-loopback-fixture'.processed -lt 1) {
        throw "Missing usable input in direct segment $segment"
    }
    Move-Item -LiteralPath $partial -Destination $completed
}
~~~

## Supervised camera capture

Install the capture-only APK on each intended source. When participants and the caregiver have agreed to the camera test, launch settings, read its notice and tap **Start camera**. Grant camera access and the notification permission on Android releases that require it for visible status. Return to the existing Day Clock with normal app switching. Opening settings by itself never starts capture.

~~~powershell
& $adbTool -s $nodeSerial shell am start -n com.qayshp.ambientguardian.node/.SettingsActivity
~~~

The foreground service takes front-camera YUV_420_888 frames at an advertised AE frame-rate range. It selects the largest supported YUV dimensions at or below 640×480. The default mode converts and compresses at most once per second, while the sensor may continue delivering much faster. The diagnostics show received callbacks/s, encoded FPS, conversion and JPEG time. Frames stay in a latest-only RAM slot. The front-camera capture path encodes the sum of sensor and display rotation, modulo 360°, as unmirrored EXIF orientation. Verify the deployed optical orientation, field of view and coverage with a consenting observer. A sensor timestamp in the Android real-time clock domain gives a sensor-based age. Otherwise the reported age starts at callback delivery. Repeated raw sensor timestamps invalidate a frame. A busy or unsupported camera stops this service and its status describes the failure. The service uses ordinary camera and foreground-service permissions. [Android JPEG orientation](https://developer.android.com/reference/android/hardware/camera2/CaptureRequest#JPEG_ORIENTATION)

The optional hybrid checkbox samples changes in low-resolution luminance. It increases publication during change and still publishes periodically at startup and during stillness. Scene change alone is not a person signal. Interpreting an unchanging or featureless frame requires per-room validation.

`live_hub.py` attaches to already-started nodes using loopback and the approved encrypted ADB links. For inference on one physical device, pass `--local-only` with its hub serial. In that mode the hub fetches the image through device loopback and only aggregate instrumentation output reaches ADB. The USB/debug ADB holder can pair, so this is a developer prototype. The script never starts either physical camera. Adding `--with-own` polls both the remote and the Portal's already-running local capture service. The separate capture and lab packages allow the clock to maintain the foreground and the hub to fail independently. Scope the ADB serials to the actual approved private network.

~~~powershell
python live_hub.py --adb "$adbTool" --backend nanodet --seconds 30
python live_hub.py --adb "$adbTool" --backend nanodet --seconds 30 --local-only
python live_hub.py --adb "$adbTool" --backend nanodet --seconds 30 --with-own
~~~

## Synthetic encoder test

The debug laboratory includes an independent runner without camera permission. It sends a generated 640×480 quadrant chart with deterministic texture through Android ImageWriter and ImageReader in memory. It also constructs independent padded YUV planes, different pixel strides, nonzero buffer positions and a cropped region. The test checks the production NV21 bytes against every source chroma and luma sample. It uses the capture APK's JPEG encoder and the lab's normal OpenCV JPEG decoder, and checks quadrant orientation and handedness for all four rotations. It times conversion and JPEG/EXIF separately and queries DNN targets on the installed OpenCV backend. This excludes capture, optics, and sensor-ISP latency. Wait for other lab instrumentation on the device to finish before running.

~~~powershell
& $adbTool -s $nodeSerial shell am instrument -w com.qayshp.ambientguardian.lab/.EncoderRunner
~~~

## Wire and missing-model fault probe

Run this check on one free device with the debug lab installed. The script claims the lab, pairs a synthetic server on computer loopback via a temporary ADB reverse, and removes its pairing and reverse on completion. Use the already trusted private ADB link. No physical camera or camera permission is needed.

~~~powershell
python protocol_probe.py --adb "$adbTool" --hub "$hubSerial"
~~~

The probe cycles through a healthy public JPEG, invalid capture metadata, a corrupted JPEG with valid producer timing, an oversized declared length, a truncated body, a wrong media type and a 503 source response. It checks freshness independently of usability. It then calls the real NanoDet loader with an intentionally missing asset. The lab emits an unknown observation for each configured input under the normal show-events option and reports the initialization failure in its aggregate. The probe verifies that the missing model causes zero frame requests.

The measured APK fingerprints, encoder timings and evidence from the Portal fault test are in [Android fixture results](fixture-results.json). Earlier relay-soak and upright-control fingerprints identify the builds measured for those separate runs.

## Stop and roll back

Tap **Stop camera** in GuardianNode or its notification. Confirm that the foreground notification disappears and the existing orientation clock is visible. The lab's ordinary commands expire and remove their own relay mappings and temporary remote pairing files. After an interrupted controller, inspect `adb forward --list` and the explicit Portal's `reverse --list` privately. Remove only this trial's mappings. If a controller was killed, verify no lab experiment is still running before deleting its app-private `files/trial.lock` directory with `run-as com.qayshp.ambientguardian.lab rmdir files/trial.lock`. To remove these experiments entirely, uninstall only the new package IDs on devices where you installed them.

~~~powershell
& $adbTool -s $nodeSerial shell am force-stop com.qayshp.ambientguardian.node
& $adbTool -s $nodeSerial uninstall com.qayshp.ambientguardian.node
& $adbTool -s $nodeSerial uninstall com.qayshp.ambientguardian.lab
& $adbTool -s $hubSerial uninstall com.qayshp.ambientguardian.lab
~~~

## Dependencies

The Apache-2.0 OpenCV 4.12.0 AAR from Maven Central contains native libraries for ARMv7 and ARM64. This lab APK packages both and excludes x86. The measured AAR SHA-256 is `f71846a313388d9da667a59be1e921669fcf792d1ba264b3898253ca789bc3f0`. The standalone Node APK has no inference dependency. GuardianClock adds Meta Smart Camera 1.4.0 (`com.facebook.portal:smartcamera:1.4.0`) for Portal framing and declares the two `com.facebook.portal.permission.SMART_CAMERA_*` permissions. Review the Portal SDK redistribution terms before publishing a release; see the [release contract](../docs/guardianclock-updates.md#release-contract). No Play Services, GPU delegate, NNAPI, proprietary DSP, audio, public uploads or recording path is used. Gradle wrapper files are Apache-2.0. The Gradle dependencies pin the declared releases. [Model provenance](../hub/models/README.md) · [Fixture provenance](../tests/fixtures/README.md). [OpenCV Android distribution](https://opencv.org/opencv4android-usage-models/) · [OpenCV license](https://github.com/opencv/opencv/blob/4.12.0/LICENSE) · [Gradle license](https://github.com/gradle/gradle/blob/v8.10.2/LICENSE) · [Android camera foreground-service rules](https://developer.android.com/develop/background-work/services/fgs/service-types)
