# GuardianNode and GuardianHub on Android

The dedicated GuardianNode capture APK (`com.qayshp.ambientguardian.node`) contains no model or native library. The larger developer lab (`com.qayshp.ambientguardian.lab`) supplies the on-device GuardianHub, fixture GuardianNode and inference benchmarks. Both preserve the installed orientation clock as GuardianClock. The lab has no camera permission or launcher activity. The capture APK only opens its front camera after a caregiver presses **Start camera** and accepts the ordinary runtime permission. Its notification and settings screen both offer Stop. No boot receiver or automatic restart is configured.

## Build

Use JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. Set `JAVA_HOME` and `ANDROID_HOME` to those installations. The project wrapper pins Gradle 8.10.2 and its distribution checksum. Android Gradle Plugin 8.7.3 builds against API 35 and supports API 24 or newer. A first build needs internet access to obtain dependencies. Build both APKs from this directory.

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

## Camera-free CPU measurements

Run the lab on either device for a bounded duration. It starts a new detector, reports a process-CPU percentage in units of one core, samples process PSS, and returns nearest-rank latency percentiles. The current runner retains exact samples through 4,096 per metric and uses a fixed-seed uniform reservoir beyond that limit. Each distribution reports its population and retained count. Sampling runs at fixed local elapsed-time deadlines and skips overdue slots. Add `-e show true` for individual diagnostics on public fixtures. The instrumented process ends after the specified duration. A successful result includes `INSTRUMENTATION_RESULT: summary=`; instrumentation alone can exit the ADB shell successfully even if Android reports a crash.

~~~powershell
& $adbTool -s $nodeSerial shell am instrument -w -e mode local -e backend nanodet -e fixture walk.jpg -e seconds 20 -e interval_ms 2000 com.qayshp.ambientguardian.lab/.LabRunner
~~~

Available backends are `hog` (default, one CPU thread, grayscale, max long edge 640, OpenCV's default 64×128 HOG people detector) and `nanodet` (NanoDet-Plus 416 px, OpenCV DNN CPU, one thread). Both use a new image at startup and at each scheduled analysis, independent of motion. A repeated public photograph with new producer timestamps models an unchanged scene. The HOG margin and NanoDet class score are uncalibrated. Confidence and posture remain null. The lab presence decision has no fall or identity semantics. The app bundles the neural graph for offline operation. The HOG bounding box on `walk.jpg` fell on background. The small person was outside that box. See the fixture documentation for the localization audit. These repeated images provide execution-cost measurements. See the scenario evidence for known detection failures.

For Fire-to-Portal trials, use the authorized encrypted ADB links for both devices. `fixture_pair.py` allocates one host loopback forward and one scoped Portal reverse. The computer relays bytes between Android devices. Inference runs on Portal. See the investigation's separate results for any direct transport. This fixture runner never starts a physical camera. It authenticates each JPEG request with a device-generated bearer secret read from app-private storage through authorized debug ADB. An unauthenticated probe must return 401 before the trial starts.

~~~powershell
$env:AG_NODE_SERIAL = $nodeSerial
$env:AG_HUB_SERIAL = $hubSerial
python fixture_pair.py --adb "$adbTool" --backend nanodet --seconds 20
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 20
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 16 --freeze-after-ms 3500
python fixture_pair.py --adb "$adbTool" --backend nanodet --dual --seconds 20 --restart-source-at 5 --downtime 5
~~~

`--dual` adds an independent loopback publisher on Portal and runs both inputs through the JPEG transport and the common inference code. Fire supplies the positive upright photograph and Portal the negative cat photograph. Live mode can receive from two separately started camera APKs. Counters, session IDs, ages and errors belong to each input. The hub serializes inference and uses a maximum of one in-flight request. It consumes the latest available frame. A 2.5-second elapsed deadline applies during JPEG body reads, with a 1.5-second per-read timeout. An already blocked read can extend that deadline by up to one read timeout. A slow first input can delay a later input in the same cycle. Source sequence gaps count unpolled source images. Expired and repeated frames produce unknown presence. Identical pixels alone never invalidate a new source frame. The default result-age limit is 5 seconds. Age conservatively includes the whole request duration plus local decode and inference. The producer declares whether its clock starts at image delivery, real-time sensor exposure or fixture publication. A disconnected camera or network produces unknown.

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

## Supervised camera capture

Install the capture-only APK on each intended source. When participants and the caregiver have agreed to the camera test, launch settings, read its notice and tap **Start camera**. Grant camera access and the notification permission on Android releases that require it for visible status. Return to the existing Day Clock with normal app switching. Opening settings by itself never starts capture.

~~~powershell
& $adbTool -s $nodeSerial shell am start -n com.qayshp.ambientguardian.node/.SettingsActivity
~~~

The foreground service takes front-camera YUV_420_888 frames at an advertised AE frame-rate range. It selects the largest supported YUV dimensions at or below 640×480. The default mode converts and compresses at most once per second, while the sensor may continue delivering much faster. The diagnostics show received callbacks/s, encoded FPS, conversion and JPEG time. Frames stay in a latest-only RAM slot. Rotation is encoded as EXIF orientation with no requested mirror. Verify the deployed optical orientation, field of view and coverage with a consenting observer. A sensor timestamp in the Android real-time clock domain gives a sensor-based age. Otherwise the reported age starts at callback delivery. Repeated raw sensor timestamps invalidate a frame. A busy or unsupported camera stops this service and its status describes the failure. There is no special log, storage, overlay or microphone access.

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

## Stop and roll back

Tap **Stop camera** in GuardianNode or its notification. Confirm that the foreground notification disappears and the existing orientation clock is visible. The lab's ordinary commands expire and remove their own relay mappings and temporary remote pairing files. After an interrupted controller, inspect `adb forward --list` and the explicit Portal's `reverse --list` privately. Remove only this trial's mappings. If a controller was killed, verify no lab experiment is still running before deleting its app-private `files/trial.lock` directory with `run-as com.qayshp.ambientguardian.lab rmdir files/trial.lock`. To remove these experiments entirely, uninstall only the new package IDs on devices where you installed them.

~~~powershell
& $adbTool -s $nodeSerial shell am force-stop com.qayshp.ambientguardian.node
& $adbTool -s $nodeSerial uninstall com.qayshp.ambientguardian.node
& $adbTool -s $nodeSerial uninstall com.qayshp.ambientguardian.lab
& $adbTool -s $hubSerial uninstall com.qayshp.ambientguardian.lab
~~~

## Dependencies

The Apache-2.0 OpenCV 4.12.0 AAR from Maven Central contains native libraries for ARMv7 and ARM64. This lab APK packages both and excludes x86. The measured AAR SHA-256 is `f71846a313388d9da667a59be1e921669fcf792d1ba264b3898253ca789bc3f0`. The capture-only APK has no native inference dependency. No Play Services, GPU delegate, NNAPI, proprietary DSP, audio, public uploads or recording path is used. Gradle wrapper files are Apache-2.0. The Gradle dependency pins the release. Model and fixture provenance are recorded with the model and in the repository's fixture documentation. [OpenCV Android distribution](https://opencv.org/opencv4android-usage-models/) · [OpenCV license](https://github.com/opencv/opencv/blob/4.12.0/LICENSE) · [Gradle license](https://github.com/gradle/gradle/blob/v8.10.2/LICENSE) · [Android camera foreground-service rules](https://developer.android.com/develop/background-work/services/fgs/service-types)
