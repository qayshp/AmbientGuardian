# Experiments on the clock devices

Historical trials used the standalone Node and lab. For current operation see the [integrated Clock instructions](../android/README.md#guardianclock-prototype) and [approval boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries). Earlier commands may install software or alter device state.

## November 30, 2026 — Read-only baseline

ADB connections were selected by explicit serial in local-only variables. ADB host-to-device transport and actual device-to-device LAN reachability were checked independently. Both devices were showing Day Clock. No display settings were changed. See [hardware and topology](hardware.md).

Five clock checks on each device sampled the existing on-screen accessibility fields with roughly 17 seconds between completed samples. All ten matched the full date, weekday, current minute and AM/PM against the device's wall clock immediately before or after each hierarchy read. The displayed minute advanced twice per device across the five samples. This checks rendered text exposed by accessibility against the device clock. It leaves physical readability and absolute time accuracy unverified. The check excludes the personalized greeting and footer. Run the probe from the repository root.

```powershell
.\tools\device-clock-check.ps1 -Adb $adb -Serial $serial -Samples 5 -IntervalSeconds 17
```

In a separate relative wall-clock check, each endpoint returned `date +%s%N` eight times. The computer recorded UTC immediately before and after each ADB call, bounding when the remote reading could have occurred. Intersecting the eight device-minus-host intervals gave approximately +5.53 to +5.65 s on Fire and +5.37 to +5.51 s on Portal. The fastest host-observed round trips were 116 and 144 ms respectively. This measures disagreement with Windows and does not identify which clock was closest to external UTC. No clock was adjusted. A minute rollover can appear on the devices several seconds before the computer. Inference stage and source-age measurements use local monotonic intervals.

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

To repeat the permission-gate check on a Fire running the same OS and clock, first verify that `pm path` returns no existing package and Day Clock is resumed. Download the matching ARM32 release and verify its digest. Stop at the runtime permission prompt and run the cleanup. Do not uninstall a pre-existing package.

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

The controller loads the offline model first, enables capture from the visible setup screen, approves the ordinary camera prompt on the two tested API levels only when recognized, and restores the clock. Its two-second polls keep images in memory and print aggregate results. A detached on-device time limit can stop the experiment and restore the clock if the link to the computer fails. Cleanup revokes CAMERA if this controller entered the grant. The ability of a detached shell timer to survive its parent connection was checked independently without camera access. Mock ADB/inference tests exercised the success path, processing failure, unknown permission prompt and wrong starting foreground. The operator initially deferred physical capture. The subsequent attended Fire trials are recorded below.

For an optical check with the operator's agreement, add `--optical-still-seconds 8`. The trusted computer shows one transient image in a local Tk window before the timed inference run. It honors JPEG orientation, closes automatically, and writes no file. The operator can check the chair, floor boundaries and handedness while Day Clock is visible on the device. The default remains metadata only. An unusable or expired check image ends this optional trial and triggers cleanup.

To stop the trial manually use GuardianNode's Stop control or force-stop only `com.qayshp.ambientguardian.node`, then resume the previous clock. The foreground clock probe measures layout content. A separate `python tools/device-sample.py --adb ... --serial ... --seconds 75 --interval 15` probe samples package PSS, aggregate CPU time shares, battery, available temperatures and resumed clock state. The camera-specific sample and physical field of view require the attended run.

The experiment APKs are separate from the clock. To remove this installation after finishing all trials, use the specific confirmed device serial and experiment package names. Uninstalling discards these apps' private lab pairing state.

```powershell
& $adb -s $serial shell am force-stop com.qayshp.ambientguardian.node
& $adb -s $serial shell am force-stop com.qayshp.ambientguardian.lab
& $adb -s $serial shell am start -W -n net.salisburys.dayclock/.MainActivity
& $adb -s $serial uninstall com.qayshp.ambientguardian.node
& $adb -s $serial uninstall com.qayshp.ambientguardian.lab
```

## November 30 — Clock during fixture interruption

A 35-second resource-sampling window overlapped the 20-second two-source run that stopped and restarted the Fire fixture source. Day Clock was the resumed activity in 5/5 samples on each device. The experiment package was present in 3/5 samples on each device, reflecting the active and idle portions of that window. During the interruption run the Portal processed 7/10 requested remote samples, reported the other three unavailable, and continued processing 10/10 local samples. This verifies sampled foreground continuity across the interruption. It does not resolve subsecond interruptions or timekeeping between those polls.

## November 30 — Clocks and resource use during host-assisted Android fixture soak

The Fire published an in-memory public fixture while the Portal analyzed that source and a local fixture. The path used a Tailscale ADB forward/reverse pair through Windows. For part of the run Windows also subscribed to the Fire fixture. Resource probes sampled every approximately 45 seconds over 1,735 seconds of the 1,800-second trial. Separate Accessibility and rendering probes ran on both devices. These results describe the measured shared workload.

| Measurement | Fire fixture source | Portal dual-source GuardianHub |
|---|---:|---:|
| Successful resource samples | 39/39 | 39/39 |
| Day Clock resumed / lab process present | 39/39 each | 39/39 each |
| Sampled process identity changes, clock / lab | 0 / 0 | 0 / 0 |
| Lab PSS, median / p95 / max (KiB) | 15,904 / 19,873 / 19,960 | 64,108 / 66,098 / 73,790 |
| Clock PSS, median / p95 (KiB) | 41,105 / 42,407 | 37,212 / 37,303 |
| Lab CPU, median / p95 (% of all online CPU ticks) | 0.95 / 1.28 | 3.23 / 3.36 |
| Clock CPU, median / p95 (% of all online CPU ticks) | 0.65 / 0.91 | 0.09 / 0.10 |
| Available system RAM, median (KiB) | 290,044 | 865,020 |
| Battery | 100%, 33–34 °C | 50%, battery-temperature service still reported −6.1 °C |
| Current CPU sensor temperatures | Unavailable in the system thermal dump | Separate 30-sample HAL window. Hottest CPU sensor median 56.7 °C, p95 68.0 °C, peak 68.3 °C. All status readings 0. |
| Rendered weekday, full date, time and AM/PM | 18/30 readable and correct, 12 unavailable | 30/30 readable and correct |
| Verified forward minute changes between successful reads | 17 | 27 |

The Fire's accessibility dump intermittently produced no XML. Follow-up probes reproduced a null root from Android's UiTestAutomationBridge and also returned successful reads while the clock was focused, display power ON and the device awake. Missing trees could not establish what was displayed at those instants. No readable sample on either device showed an incorrect clock. Both devices' first post-run check verified the full date, weekday, current minute and AM/PM, with both physical capture-app processes absent. CPU fractions use differences in per-process ticks divided by deltas in all-CPU ticks. The Android instrumentation's separate one-core CPU metric has a different denominator.

A 1,238-second subinterval had unchanged `dumpsys gfxinfo` counter epochs. The Fire rendered 412 Day Clock frames, with median / p95 duration buckets 17 / 26 ms and 214 platform-flagged janky frames. The Portal rendered 411 frames at 17 / 21 ms and 238 platform-flagged janky frames. These are deltas in the clock process's own histogram and counters, collected while the display ran its ordinary clock and the probes were active. They do not measure caregiver input-to-display response or isolate the effect of inference on renderer timing.

Run each probe in a separate shell during the fixture benchmark.

```powershell
python tools/device-sample.py --adb $adb --serial $serial --seconds 1735 --interval 45
.\tools\device-clock-check.ps1 -Adb $adb -Serial $serial -Samples 30 -IntervalSeconds 55
```

Launch those probes concurrently if their measurement windows should overlap. The sampler computes rendering deltas only between compatible counter epochs and reports the percentiles as platform histogram buckets.

## November 30 — Direct Wi-Fi fixture path

Fire served the public fixture over certificate-pinned HTTPS with bearer authentication. Portal ran the remote and local fixture pipelines. A port-filtered read of Fire's kernel TCP socket tables found exactly one listener on the direct fixture port 18778 and confirmed its bound address matched the Fire's WLAN address. It had zero wildcard listeners on that port. Tailscale ADB carried setup and measurement traffic. The computer did not pull frames as part of the device health or clock probes.

The resource and rendering probe used `--seconds 1770 --interval 45`. The independent clock text probe used `-Samples 30 -IntervalSeconds 55 -RetryMissingTree 1`. It retried once only when Android returned no accessibility tree and kept the original failure in its counters. A readable time mismatch never triggered a retry.

| Measurement | Fire direct fixture source | Portal direct GuardianHub with local fixture |
|---|---:|---:|
| Clock resumed / lab process present / successful resource samples | 40/40 each | 40/40 each |
| Observed PID changes, clock / lab | 0 / 0 | 0 / 0 |
| Lab PSS, median / p95 / max (KiB) | 15,148 / 20,944 / 21,919 | 65,363 / 67,420 / 76,137 |
| Clock PSS, median / p95 (KiB) | 41,034 / 41,510 | 36,964 / 37,560 |
| Lab CPU, median / p95 (% of all online CPU ticks) | 1.14 / 1.55 | 3.57 / 3.77 |
| Clock CPU, median / p95 (% of all online CPU ticks) | 0.65 / 0.76 | 0.09 / 0.10 |
| Available system RAM, median (KiB) | 286,194 | 901,036 |
| Battery | 100%, 33–34 °C | 50%, battery temperature still implausible |
| Current CPU sensors | Unavailable | Hottest CPU sensor median 58.0 °C, p95 69.3 °C, peak 71.9 °C. Thermal status 0 for all 40 samples. |
| Full clock correct / sampled | 29/30. Verified 22 on first read, 7 on retry. One root remained unreadable. | 30/30 on first read |
| Verified forward minute changes | 28 | 28 |
| Day Clock rendered frames / platform janky frames | 590 / 356 | 589 / 334 |
| Day Clock frame-time buckets, median / p95 | 18 / 26 ms | 17 / 20 ms |

Every available clock reading matched the device's weekday, full date, current minute and AM/PM. All nine failed Fire read attempts explicitly reported a null accessibility root, including both attempts for the one unavailable sample. Rendering statistics use the same unchanged-epoch histogram subtraction as in the host-assisted test.

## Device state after fixture testing

After the direct controller exited successfully, both devices were awake with display power ON and Day Clock 5.02 resumed. On each device the rendered time advanced across a natural minute boundary after shutdown, with weekday, full date, minute and AM/PM correct on both sides. Both `com.qayshp.ambientguardian.node` and `com.qayshp.ambientguardian.lab` remained installed, with neither process running on either device. Neither device reported a camera grant for GuardianNode. No fixture listener on the experiment ports, scoped ADB forward or reverse, app trial lock, or transient remote token/certificate file remained. The released Android IP Camera package was absent. Portal's pre-existing stock AI camera client was still registered. Existing clock installations and network configuration were preserved.

## Attended Fire follow-up

GuardianNode acquired front camera ID 1 using the ordinary system permission prompt. During a 60-second run and a separate 30-second repeat, independent Android checks observed GuardianNode as the camera client while Day Clock was foreground. Android registered the service as foreground with its notification. On-screen notification legibility has not been checked.

The Fire renders its Start button in uppercase and can show a pending camera permission prompt as soon as the configuration screen reopens. The controller recognizes the exact English camera request for GuardianNode before or after Start, arranges permission restoration before tapping Allow, and retries a transient empty accessibility read. The watchdog marker and detached timer start in separate ADB commands to allow the controller to proceed promptly.

The repeat supplied 15 fresh positive results during a reported standing interval. The earlier trial included movement without a synchronized exit marker. After the repeat, independent checks found no node process, camera client, camera grant, listening socket or capture forward. Day Clock advanced across a natural minute boundary showing the correct date, weekday, minute and AM/PM. [Aggregate results](benchmarks.md#attended-fire-camera-to-computer)

## Attended Portal Go camera check

GuardianNode obtained ordinary camera permission on Android 10 through the Portal's system dialog. The Android camera service briefly showed GuardianNode on front camera 0 alongside Meta's stock AI service on camera 1. During the 30-second clock-foreground test the computer hub received zero frames in 15 polls. Each poll was reported as source unreachable, so no person classification was possible. GuardianNode reported camera error 3. Android calls this callback ERROR_CAMERA_DISABLED. The device-policy dump showed disableCamera=false and the kernel-reported lens-cover switch was clear when checked. The specific mechanism that closed camera 0 remains unknown. Two stock presence-notification marker lines during a separate short probe do not establish a person count or occupancy. No raw images were saved. After shutdown, checks found no GuardianNode camera client, process, capture forward or camera grant. The stock camera-1 client remained registered. Day Clock advanced across a natural minute. [Android camera callback codes](https://developer.android.com/reference/android/hardware/camera2/CameraDevice.StateCallback#ERROR_CAMERA_DISABLED)

A second, explicitly attended 20-second check kept the normal GuardianNode caregiver activity foreground using the controller's `--keep-source-visible` option. Camera 0 remained assigned to GuardianNode and camera 1 to the stock AI client during simultaneous metadata probes. NanoDet on the private computer reported a person on 10/10 fresh snapshots. The Android APK, ordinary grant flow and private relay were the same as in the failed clock-foreground check. After capture stopped, independent checks confirmed no node process, camera grant, capture forward, or listener. Day Clock displayed the correct date and time on both sides of a natural minute change. The stock camera-1 client remained present. This result identifies an operating configuration that worked during the visit. The exact framework or vendor policy responsible for interruption during the earlier trial remains unresolved.
