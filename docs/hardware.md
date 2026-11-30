# Android device inventory

Read-only ADB inventory, November 30, 2026. Both devices were awake with the display on and `net.salisburys.dayclock/.MainActivity` resumed. Both have Day Clock 5.02 (code 16), independent of AmbientGuardian. The Portal also has Immortal installed. Actual foreground state matters when restoring an experiment.

| Device property | Amazon Fire | Meta Portal Go |
|---|---|---|
| Model / board | KFMUWI, mustang, MT8163 | PortalGo, terry, QCS605 |
| System | Fire OS 7.3.3.1, Android 9, API 28, kernel 4.9.117 | Android 10, API 29, kernel 4.9.227 |
| App ABIs in priority order | armeabi-v7a, armeabi | arm64-v8a, armeabi-v7a, armeabi |
| CPU | Four possible ARM part 0xd03 cores, up to 1.30 GHz (three online in one sample) | Eight online Qualcomm 0x802/0x803 cores, six up to 1.7088 GHz and two up to 2.5152 GHz |
| RAM total / available snapshot | 1,000,076 / 265,604 KiB | 2,848,748 / 926,000 KiB |
| Data partition total / available | 11,147,100 / 3,496,376 KiB | 19,717,184 / 13,621,268 KiB |
| Display physical pixel grid / logical density | 600 × 1024, 160 dpi | 800 × 1280, 160 dpi |
| Renderer from SurfaceFlinger | Mali-T720, OpenGL ES 3.1 | Adreno 615, OpenGL ES 3.2 |
| Acceleration / service inventory | Camera provider, system and Amazon thermal services. No neural-network driver in the filtered HAL listing. | Camera provider and thermal service. Qualcomm NNAPI default, DSP and GPU driver names through HAL 1.2. Package manager advertises Vulkan compute. |
| Clock process snapshot | 42,282 KiB total PSS, 25,788 KiB swap PSS | 35,846 KiB total PSS, 7,469 KiB swap PSS |
| CPU snapshot | 0.6% Day Clock, 19% system total | 0.5% Day Clock, 17% system total |
| Battery at baseline | AC powered, 100%, 33.0 °C | AC powered, 50%; battery service returned −6.1 °C, unreliable as a room-temperature or SoC measure |

`dumpsys cpuinfo` uses a recent platform accounting window. Values are point samples with background services present. Neither device was reset or placed in a benchmark mode. HAL enumeration establishes an interface exists. Only a measured delegated inference run would establish effective acceleration.

## Camera metadata

| Camera | Android-facing metadata | Advertised output examples |
|---|---|---|
| Fire camera 0 | Back, LIMITED, sensor orientation 90° | JPEG/BLOB, private, YUV_420_888; up to 1600 × 1200 |
| Fire camera 1 | Front, LIMITED, sensor orientation 270° | 320 × 240, 640 × 480 and up to 1600 × 1200 for each of the above formats |
| Portal camera 0 | Front, LIMITED, sensor orientation 270° | 320 × 240, 640 × 480, 1280 × 720 for JPEG/BLOB, private and YUV_420_888 |
| Portal camera 1 | Front, hardware level 3, sensor orientation 270° | JPEG/BLOB, private and YUV_420_888 including 4000 × 3000. The stock AI service held this camera at baseline. |

These are Camera HAL declarations. No image need be read to enumerate them. Two Portal camera IDs do not establish two independent physical room views. A source timestamp, actual negotiated output dimensions, delivered rate, mounted rotation, mirror convention and coverage of chair/floor require a capture run. Sensor orientation alone cannot establish those properties.

## Private network

The initial Fire TCP ADB connection used the computer's Wi-Fi interface. The Portal was absent from the initial ADB list. Its already authorized TCP listener accepted a connection at its existing Tailscale address. The same Fire's existing listener also accepted a second connection via its Tailscale address, verified by a private equality check of the device IDs. The original Wi-Fi connection remained active. Windows selected the Tailscale interface for both tunnel aliases. Use these aliases when carrying frames or credentials via ADB. Discovery used the running ADB client/server version 34.0.3 (ADB 1.0.41) on Windows 11 ARM64.

Independently, both devices reported the same connected Wi-Fi subnet. Windows selected an on-link Wi-Fi route to the Portal's WLAN address. A temporary authorized connection through that address reached the same Portal as the Tailscale path, verified by a private device-ID equality check. That temporary connection was closed. Both Android devices exchanged ICMP over their WLAN addresses, two packets each way with zero loss. The two-sample mean RTTs were 211 and 175 ms with minima of 6 and 4 ms. This demonstrates bidirectional reachability at that instant. It does not measure HTTP transfer throughput. An ADB relay targeting the Portal's tailnet serial uses a different transport from a direct WLAN peer request. No network settings, access rules or routes were changed.

During the two-device fixture soak, Tailscale reported a current direct endpoint for each device, and Windows routed both endpoint addresses on-link. Two Tailscale probes to each peer returned four replies total, with no relay indicated. The measured architecture still relays the Fire's authenticated JPEG through the computer's ADB forward/reverse pair to the Android GuardianHub. A direct Fire-to-Portal application connection would need a separate measurement.

See [device experiments](device-experiments.md) for the Portal detector, the capture candidate, and clock verification.
