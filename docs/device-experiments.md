# Experiments on the clock devices

## November 30, 2026 — Read-only baseline

ADB connections were selected by explicit serial in local-only variables. ADB host-to-device transport and actual device-to-device LAN reachability were checked independently. Both devices were showing Day Clock. No display settings were changed. See [hardware and topology](hardware.md).

Five clock checks on each device sampled the existing on-screen accessibility fields with roughly 17 seconds between completed samples. All ten matched the full date, weekday, current minute and AM/PM against the device's wall clock immediately before or after each hierarchy read. The displayed minute advanced twice per device across the five samples. This checks rendered text exposed by accessibility against the device clock. It leaves physical readability and absolute time accuracy unverified. The check excludes the personalized greeting and footer. Run the probe from the repository root.

```powershell
.\tools\device-clock-check.ps1 -Adb $adb -Serial $serial -Samples 5 -IntervalSeconds 17
```

## November 30 — Portal native presence signal

Both `com.facebook.alohaservices.presence` and `com.facebook.portal.aiservice` appeared in the enabled package list. The camera service associated camera 1 with the latter at baseline. The documented three-tag ADB ring-buffer probe found 367 matching marker lines. The newest match was 45 seconds old in the device's wall-clock domain. A subsequent 70-second live observation yielded zero notify, tracking or brake marker lines. No raw log, presence timeline or image is retained in the repository.

The ring buffer proves this firmware emitted documented marker types in the recent past. The quiet interval had no independent occupancy observation, so its result is **unknown**. Neither arrival/departure delay nor stationary-person performance has been validated. The upstream-reported heartbeat cadence of about 30 seconds when someone is present is a vendor claim. A sideloaded GuardianNode would need special log access to implement that integration as described. No app received it. ADB shell access for this diagnostic does not provide an equivalent ordinary runtime permission. [Upstream Portal detector documentation](https://kiosksatellite.com/docs/portal/#person-detection)

```powershell
.\tools\device-portal-signal.ps1 -Adb $adb -Serial $portalSerial -Seconds 70
```

## November 30 — Released capture candidate on Fire

The MIT-licensed Android IP Camera release `v0.20.1` was inspected at commit `cd6a5af370ac41f4f81e059ca37a7d89fe23d6f4`. The published ARM32 APK matched the release asset's SHA-256, `441bf81f2e6405576a8598906bfdb8ac77014451894e9d289014e6a801da45b4`. The Fire had no prior install. The release installed without grants, reported version code 201, min SDK 24 and target SDK 36. Its launcher opened the system permission controller. The permission prompt remained unanswered. The camera service showed no capture client belonging to the release. The test then force-stopped the package, restored the previously resumed clock activity, removed the isolated install and verified its absence. The Fire clock was again resumed. [Release and APK downloads](https://github.com/DigitallyRefined/android-ip-camera/releases/tag/v0.20.1)

Source at that release requires CAMERA and READ/WRITE_EXTERNAL_STORAGE on this Fire, or CAMERA and READ_EXTERNAL_STORAGE on the Portal (API 29). Microphone and location are requested as optional. First permitted launch starts the streaming service. TLS and HTTP authentication default on. When credentials are empty, the HTTP path rejects requests with 403. RTSP defaults off. OpenTunnel is initially unregistered but the feature flag defaults on. The interface selector omits loopback, its default is all interfaces, and an invalid stored interface falls back to all. These release defaults differ from the desired minimal capture-only permissions and explicit opt-in. They are independent reasons to prefer the narrower prototype for this test. The released app was **not** benchmarked as a streaming node. [Release activity](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/activities/MainActivity.kt) · [Authentication handling](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/helpers/StreamingServerHelper.kt) · [Preferences](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/res/xml/preferences.xml) · [Binding selection](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/helpers/ListenInterface.kt)

At review, upstream main (`987cd27`) was six commits ahead of this tag. Changes included Camera1/MJPEG contention and audio in local recordings. These changes were not assumed present in the downloaded APK. [Pinned comparison](https://github.com/DigitallyRefined/android-ip-camera/compare/v0.20.1...987cd27bf028b0cbc9d683604ad8a7f93d53ad88)

To repeat the permission-gate check only on an unmodified Fire running the same clock, first verify that `pm path` returns no existing package and Day Clock is resumed. Download the matching ARM32 release and verify its digest. Stop at the runtime permission prompt and run the cleanup. Do not uninstall a pre-existing package.

```powershell
$app = 'com.github.digitallyrefined.androidipcamera'
& $adb -s $fireSerial shell pm path $app
& $adb -s $fireSerial install $verifiedReleaseApk
& $adb -s $fireSerial shell am start -W -n "$app/.activities.MainActivity"
# Do not approve any permission during this dry check.
& $adb -s $fireSerial shell am force-stop $app
& $adb -s $fireSerial shell am start -W -n net.salisburys.dayclock/.MainActivity
& $adb -s $fireSerial uninstall $app
& $adb -s $fireSerial shell pm path $app
```

## November 30 — GuardianNode setup and attended trial controls

The small capture APK installed separately on both devices, initially with no camera grant and no running process. Opening its Fire settings displayed a stopped state and an explicit Start camera button. The camera service showed no active client belonging to GuardianNode during that check. The test stopped GuardianNode and restored Day Clock. The default Fire install landed on adopted storage and Android's ordinary debug `run-as` command reported a corrupt installation. Removing only the newly installed experiment, reinstalling it with `--force-uuid internal`, and repeating the same private pairing-access check succeeded. Portal's initial install passed that check. No camera permission was needed to establish this result.

For an **attended** trial, build the node APK and install it to internal storage. Ensure Day Clock is visible, GuardianNode is stopped, the operator and anyone in camera view agree, and both endpoints and the computer are on the approved private path. Frame and bearer traffic in this setup use an already verified Tailscale ADB serial and an authenticated loopback endpoint. Set `$env:AG_SERIAL` privately before running the trial from the repository with the computer hub dependencies installed.

```powershell
python tools/device-live-trial.py --adb $adb --seconds 30 --attended-camera-approved
```

The controller loads the offline model first, enables capture from the visible setup screen, approves the ordinary camera prompt on the two tested API levels only when recognized, and restores the clock. Its two-second polls keep images in memory and print aggregate results. A detached on-device time limit can stop the experiment and restore the clock if the link to the computer fails. Cleanup revokes CAMERA if this controller entered the grant. The ability of a detached shell timer to survive its parent connection was checked independently without camera access. Mock ADB/inference tests exercised the success path, processing failure, unknown permission prompt and wrong starting foreground. The physical camera trial was deferred at the operator's request. No GuardianNode camera grant, physical image, live inference result, or room geometry was obtained this session.

For an optical check with the operator's agreement, add `--optical-still-seconds 8`. The trusted computer shows one transient image in a local Tk window before the timed inference run. It honors JPEG orientation, closes automatically, and writes no file. The operator can check the chair, floor boundaries and handedness while Day Clock is visible on the device. The default remains metadata only. An unusable or expired check image ends this optional trial and triggers cleanup.

To stop the trial manually use GuardianNode's Stop control or force-stop only `com.qayshp.ambientguardian.node`, then resume the previous clock. The foreground clock probe measures layout content. A separate `python tools/device-sample.py --adb ... --serial ... --seconds 75 --interval 15` probe samples package PSS, aggregate CPU time shares, battery, available temperatures and resumed clock state. The camera-specific sample and physical field of view require the attended run.
