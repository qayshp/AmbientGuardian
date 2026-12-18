# Android device inventory

See the [orientation clock setup and recovery runbook](orientation-clock-setup.md) for the three-device clock baseline.

The initial ADB inventory on November 30, 2026 covered the first Fire and the Portal. Both devices were awake with the display on and `net.salisburys.dayclock/.MainActivity` resumed. Both have Day Clock 5.02 (code 16), independent of AmbientGuardian. The Portal also has Immortal installed. Actual foreground state matters when restoring an experiment.

A **second physical Fire 7** subsequently joined the test set. Its LAN and Tailscale ADB connections were checked against the same hardware identifier, distinct from the first tablet. It also reports KFMUWI / mustang, Android API 28, 32-bit ARM app ABIs, and Day Clock 5.02. One fresh 640 × 480 front-camera still reached the private computer via Tailscale and was displayed in full at native size. The freshness bound at receipt was 1.14 seconds from Android image delivery; sensor exposure time was unavailable. As on the first Fire, `--force-uuid internal` was needed for debug pairing on this tablet with adopted storage. Shutdown, camera grant restoration, removal of the temporary test app and return to Day Clock were verified. This was a framing check. The later [three-device run](experiments.md#three-device-guardianclock-30-minute-run) confirmed clock and frame continuity under simultaneous capture. Detection accuracy still needs independent labels.

The same tablet also ran the ARM lab APK downloaded from [the GitHub Actions build](https://github.com/qayshp/AmbientGuardian/actions/runs/46505871363). NanoDet reported a person on 2/2 evaluations of the public upright-person photograph and on 0/2 of the cat photograph. The synthetic NV21 crop/chroma and EXIF orientation checks passed. The lab has no camera permission. It was removed after the checks, and Day Clock was confirmed visible. These repeated evaluations cover two distinct photos.

Both physical Fire tablets subsequently passed the integrated GuardianClock check. Each showed the entire 640 × 480 front-camera feed and kept publishing new frames across a displayed minute change after leaving the preview. Day Clock 5.02 was restored to the foreground on each. [Fire preview and freshness measurements](experiments.md#guardianclock-on-both-fire-7-tablets)

| Device property | Amazon Fire | Meta Portal Go |
|---|---|---|
| Model / board | KFMUWI, mustang, MT8163 | PortalGo, terry, QCS605 |
| System | Fire OS 7.3.3.1, Android 9, API 28, kernel 4.9.117 | Android 10, API 29, kernel 4.9.227 |
| App ABIs in priority order | armeabi-v7a, armeabi | arm64-v8a, armeabi-v7a, armeabi |
| CPU | Four possible ARM part 0xd03 cores, up to 1.30 GHz (three online in one sample) | Eight online Qualcomm 0x802/0x803 cores, six up to 1.7088 GHz and two up to 2.5152 GHz |
| RAM total / available snapshot | 1,000,076 / 265,604 KiB | 2,848,748 / 926,000 KiB |
| Data partition total / available | 11,147,100 / 3,496,376 KiB | 19,717,184 / 13,621,268 KiB |
| Display physical pixel grid / logical density | 600 × 1024, 160 dpi | 800 × 1280, 160 dpi |
| Screen rotation during sample | Android SurfaceOrientation 1 (90°), auto-rotate enabled | Android SurfaceOrientation 1 (90°), auto-rotate enabled |
| Renderer from SurfaceFlinger | Mali-T720, OpenGL ES 3.1 | Adreno 615, OpenGL ES 3.2 |
| Acceleration / service inventory | Camera provider, system and Amazon thermal services. No neural-network driver in the filtered HAL listing. | Camera provider and thermal service. Qualcomm NNAPI default, DSP and GPU driver names through HAL 1.2. Package manager advertises Vulkan compute. |
| Clock process snapshot | 42,282 KiB total PSS, 25,788 KiB swap PSS | 35,846 KiB total PSS, 7,469 KiB swap PSS |
| CPU snapshot | 0.6% Day Clock, 19% system total | 0.5% Day Clock, 17% system total |
| Battery at baseline | AC powered, 100%, 33.0 °C | AC powered, 50%. Battery service returned −6.1 °C, unreliable as a room-temperature or SoC measure |

`dumpsys cpuinfo` uses a recent platform accounting window. Values are point samples with background services present. Neither device was reset or placed in a benchmark mode. HAL enumeration establishes an interface exists. Only a measured delegated inference run would establish effective acceleration.

The Fire exposed 11 thermal-zone names through sysfs. None of their temperature files could be read by the ordinary ADB shell. Battery temperature was readable. The Portal exposed current CPU temperatures through the system thermal HAL.

The operator reported that the tested Portal had a disconnected battery and lost power when moved. Treat movement as a possible shutdown. Confirm power and recovery arrangements before an approved positioning or load test. This is a report about one unit.

## Camera metadata

| Camera | Android-facing metadata | Advertised output examples |
|---|---|---|
| Fire camera 0 | Back, LIMITED, sensor orientation 90° | JPEG/BLOB, private and YUV_420_888 up to 1600 × 1200 |
| Fire camera 1 | Front, LIMITED, sensor orientation 270° | 320 × 240, 640 × 480 and up to 1600 × 1200 for each of the above formats |
| Portal camera 0 | Front, LIMITED, sensor orientation 270° | 320 × 240, 640 × 480, 1280 × 720 for JPEG/BLOB, private and YUV_420_888 |
| Portal camera 1 | Front, hardware level 3, sensor orientation 270° | JPEG/BLOB, private and YUV_420_888 including 4000 × 3000. The stock AI service held this camera at baseline. |

These are Camera HAL declarations. No image need be read to enumerate them. Two Portal camera IDs do not establish two independent physical room views. Combining the reported front-sensor 270° and the sampled 90° surface rotation gives a predicted 0° extra rotation under GuardianNode's implemented rule. A source timestamp, actual negotiated output dimensions, delivered rate, mounted orientation, mirror convention and coverage of chair/floor require a capture run.

## Private network

[Portal Go Tailscale recovery and Always-on VPN](orientation-clock-setup.md#portal-go-tailscale-recovery-and-always-on-vpn) covers background recovery, lockdown, battery exemption and the pending reboot check.

For a second laptop, see [Authorize another computer over TCP ADB](orientation-clock-setup.md#authorize-another-computer-over-tcp-adb), including the [Portal Go workaround for a disappearing prompt](orientation-clock-setup.md#portal-go-approval-prompt-disappears).

The initial Fire TCP ADB connection used the computer's Wi-Fi interface. The Portal was absent from the initial ADB list. Its already authorized TCP listener accepted a connection at its existing Tailscale address. The same Fire's existing listener also accepted a second connection via its Tailscale address, verified by a private equality check of the device IDs. The original Wi-Fi connection remained active. Windows selected the Tailscale interface for both tunnel aliases. Recheck authorization, routing and hardware identity before using a private transport. Never rely on the historical aliases. Discovery used the running ADB client/server version 34.0.3 (ADB 1.0.41) on Windows 11 ARM64.

Independently, both devices reported the same connected Wi-Fi subnet. Windows selected an on-link Wi-Fi route to the Portal's WLAN address. A temporary authorized connection through that address reached the same Portal as the Tailscale path, verified by a private device-ID equality check. That temporary connection was closed. Both Android devices exchanged ICMP over their WLAN addresses, two packets each way with zero loss. The two-sample mean RTTs were 211 and 175 ms with minima of 6 and 4 ms. This demonstrates bidirectional reachability at that instant. It does not measure HTTP transfer throughput. An ADB relay targeting the Portal's tailnet serial uses a different transport from a direct WLAN peer request. No network settings, access rules or routes were changed.

During the two-device fixture soak, Tailscale reported a current direct endpoint for each device, and Windows routed both endpoint addresses on-link. Two Tailscale probes to each peer returned four replies total, with no relay indicated. The measured architecture still relays the Fire's authenticated JPEG through the computer's ADB forward/reverse pair to the Android GuardianHub. In a separate 30-minute trial, the Fire served the Portal over pinned HTTPS directly on the private WLAN, with no computer relay. [Direct and relayed measurements](benchmarks.md)

See [device experiments](device-experiments.md) for the Portal detector, the capture candidate, and clock verification.

## Repeating the inventory

Use the same ADB binary as the already-running server where possible. View `adb devices -l` privately and select one authorized serial explicitly for each invocation. The probe only emits selected properties, package status, HAL summaries and advertised output formats. It performs filtering on the device and writes no raw logs. Camera formats 33, 34 and 35 denote BLOB/JPEG, implementation-defined/private, and flexible YUV 4:2:0 respectively. The script was run against both units.

```powershell
& $adb devices -l
$serial = Read-Host 'Existing authorized TCP ADB serial'
.\tools\device-inventory.ps1 -Adb $adb -Serial $serial
```

For route verification, inspect `Find-NetRoute -RemoteIPAddress $privateAddress` and the devices' `ip -4 route show dev wlan0` privately. Publish interface classifications, mutual reachability and whether addresses are on-link. Keep serials, hostnames, IPs and Tailscale status JSON outside Git. To check for Portal detector messages use the separate [tag-restricted probe](../tools/device-portal-signal.ps1).

## Development computer and Android build tools

Windows 11 Home ARM64 build 26300, Snapdragon X Plus X1P64100 (10 cores). The Gradle JVM reports amd64 on this ARM64 host. This table records the original environment. Use the [portable build instructions](../CONTRIBUTING.md#android-without-a-device) on another machine. The earlier workspace is optional.

| Tool | Verified locally |
|---|---|
| Java / Java compiler | Eclipse Adoptium Temurin OpenJDK 17.0.20+8, `javac 17.0.20` |
| Gradle / Android Gradle Plugin | Checked-in wrapper 8.10.2 (`gradlew.bat --offline --version`), AGP 8.7.3 |
| SDK | Platform android-35. All four app modules compile and target 35. Node and Lab require API 24+, Clock and M0 API 28+ |
| Build Tools | 34.0.0 and 35.0.0 installed. All four app modules use 35.0.0 |
| SDK command-line tools | 19.0 |
| Platform Tools | SDK has 37.0.1. The already-running ADB 1.0.41 server and its matched client were from Platform Tools 34.0.3 |
| NDK | No side-by-side `ndk` or legacy `ndk-bundle` under the build SDK, no NDK environment hint, and no `ndk-build` on PATH. No native compilation was required. The Android lab consumes the OpenCV 4.12.0 AAR's prebuilt ARM32/ARM64 libraries. |

The checked default Windows SDK locations under LocalAppData and Program Files were absent. This describes the toolchain actually found and used, without claiming the disk contains no other toolchain.
