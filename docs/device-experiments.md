# Experiments on the clock devices

## November 30, 2026 — Read-only baseline

ADB connections were selected by explicit serial in local-only variables. ADB host-to-device transport and actual device-to-device LAN reachability were checked independently. Both devices were showing Day Clock. No display settings were changed. See [hardware and topology](hardware.md).

Five clock checks on each device sampled the existing on-screen accessibility fields with roughly 17 seconds between completed samples. All ten matched the full date, weekday, current minute and AM/PM against the device's wall clock immediately before or after each hierarchy read. The displayed minute advanced twice per device across the five samples. This checks rendered text exposed by accessibility and the device's time, not physical readability or an independent time standard. The check excludes the personalized greeting and footer. Run from the repository root:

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

The MIT-licensed Android IP Camera release `v0.20.1` was inspected at commit `cd6a5af370ac41f4f81e059ca37a7d89fe23d6f4`. The published ARM32 APK matched the release asset's SHA-256, `441bf81f2e6405576a8598906bfdb8ac77014451894e9d289014e6a801da45b4`. The Fire had no prior install. The release installed without grants, reported version code 201, min SDK 24 and target SDK 36. Its launcher opened the system permission controller. No permission was accepted; camera service showed no capture client belonging to the release. The test then force-stopped the package, restored the previously resumed clock activity, removed the isolated install and verified its absence. The Fire clock was again resumed. [Release and APK downloads](https://github.com/DigitallyRefined/android-ip-camera/releases/tag/v0.20.1)

Source at that release requires CAMERA and READ/WRITE_EXTERNAL_STORAGE on this Fire, or CAMERA and READ_EXTERNAL_STORAGE on the Portal (API 29). Microphone and location are requested as optional. First permitted launch starts the streaming service. TLS and HTTP authentication default on; when credentials are empty, the HTTP path rejects requests with 403. RTSP defaults off. OpenTunnel is initially unregistered but the feature flag defaults on. The interface selector omits loopback, its default is all interfaces, and an invalid stored interface falls back to all. These release defaults differ from the desired minimal capture-only permissions and explicit opt-in. They are independent reasons to prefer the narrower prototype for this test. The released app was **not** benchmarked as a streaming node. [Release activity](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/activities/MainActivity.kt) · [Authentication handling](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/helpers/StreamingServerHelper.kt) · [Preferences](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/res/xml/preferences.xml) · [Binding selection](https://github.com/DigitallyRefined/android-ip-camera/blob/v0.20.1/app/src/main/kotlin/com/github/digitallyrefined/androidipcamera/helpers/ListenInterface.kt)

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
