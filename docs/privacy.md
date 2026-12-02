# Data, consent and shutdown

## Who can see a frame

The default deployment is the existing clock, with monitoring stopped. Installing GuardianClock or opening its camera controls leaves the camera off. Before choosing **Start camera**, agree with everyone who may be in view on the camera's field of view, the purpose of monitoring, which device will analyze the images, and who may see a preview or result. A supervised framing check also requires agreement to view the image. Revisit that agreement when a visitor enters or the camera moves. **Back to clock** keeps capture running. **Stop camera** on the control screen or foreground notification ends it. [Framing procedure](roadmap.md)

| Inference location | Where the image goes |
| --- | --- |
| Same Fire or Portal | The camera app holds the latest JPEG in memory. A separate Android lab app fetches it over authenticated device loopback and runs the bundled model on the CPU. The caregiver preview can show the frame on that tablet. |
| Paired Portal or computer | The chosen hub receives the JPEG and processes it in memory. A party operating a computer relay is also trusted with the image passing through that computer. An optional direct private Wi-Fi route carries it from the source to the paired Android hub. |

The default listener binds to loopback and requires a random per-install bearer token. Lab pairing uses an authorized, encrypted ADB connection. On the optional direct Wi-Fi route, the source binds its selected private address and restricts the connecting peer by address. The paired Android hub pins the source certificate before sending the bearer over TLS. Android Keystore holds the TLS private key. Reserve the trusted ADB host for setup and testing. Capture and lab apps have separate package data and permissions. [Transport and pairing](../android/#direct-wi-fi-experiment)

## What remains after a check

AmbientGuardian has no microphone capture, recording, face enrollment or biometric identity matching. A new JPEG replaces the previous one in the capture service. A preview or an authorized request can hold a frame while it is in use. The computer hub keeps the latest result per camera in process memory. By default the apps write no image, video, event history or activity database. Pairing credentials and settings persist in app-private storage across sessions. Android manages released process memory.

Even a sequence of room labels and times can reveal someone's routine. The default computer display shows metadata. Terminal output, `--json`, and Android's `-e show true` can become an activity record if redirected or logged. Keep routine live checks transient. For an agreed QA run, retain only what answers the test, such as aggregate counts of fresh positives, usable negatives and unknowns. Benchmark checkpoints deliberately written to disk persist until deleted. Keep private addresses, pairing files, diagnostic logs, real room names and individual timelines out of Git. [Observation fields](../protocol/) · [Attended tests](experiments.md)

## Room awareness and notifications

The local browser dashboard receives room and device labels, evidence status and the most recent unambiguous sighting time. Its key grants both viewing and room configuration. Share it only with the caregivers who should have both abilities. Device credentials stay on the computer and the dashboard has no camera start or preview control. **Lock dashboard** clears that tab's session. Closing a viewer leaves the hub running. Ending the hub process clears its sighting state. Room assignments and the dashboard pairing key are separate private settings. [Local dashboard](../hub/#local-room-dashboard)

Today a usable frame can yield a person detection or a usable negative. Stale input and frames that fail the image-quality check yield unknown. The computer's optional `--activity` keeps detector changes per camera and can time a visible detection with little scene change. Loss of fresh input breaks continuity. A visible person can move without triggering the scene-change threshold. Physical stillness, floor position, room-to-room movement and the need for help remain unverified. The Android foreground notification already provides camera status and Stop. The prototype sends no automatic caregiver or emergency messages. [Current implementation](architecture.md)

For a future opt-in household pilot, choose each room and feature separately. A possible move between neighboring rooms can be expressed using room aliases and recent observations. Overlapping views, missing coverage or multiple people can leave that transition uncertain. A stillness timer or a possible person-on-floor state would need its own validation, including recovery from poor light and missing frames. A visual prompt should describe what was observed and ask for a human check.

Start with current room state and expiring timers in memory. If a household chooses a history, agree in advance on the minimum fields, who can read them, a specific deletion interval and a way to clear them immediately. Enable notices separately, with explicit recipients. A local display or paired LAN notice can carry the room alias, observation, age and source health without an image, name, pose coordinates or movement history. An external recipient or delivery service requires a separate decision. Losing monitoring should produce an availability notice where enabled and clear pending activity alerts.

## Verify offline operation and stop

The installed model runs locally. The three-device tests used private transports, including computer-assisted relays. To verify a WAN-independent installation, first pair the intended devices, then test on an isolated LAN with internet egress blocked while local connectivity remains available. Use public fixtures to check inference, loss and recovery of a source, and which peers receive traffic. Repeat the local notification check if that feature is implemented. Record whether the clock advances and results continue. This acceptance check is still pending for a complete household deployment. [Measured topologies](benchmarks.md)

Stop each enabled camera and confirm its preview clears, its endpoint stops serving frames and the clock is visible. On Portal, verify that the saved OEM framing was restored. The stock camera client can remain active. End the hub session and remove its temporary relay mappings and pairing files. To retire a deployment, remove the app-private pairing data on each side and any consented diagnostic exports or checkpoints. Uninstall only project packages selected for removal. Preserve the original Day Clock, its data, launcher and boot settings. [Stop and rollback commands](../android/#stop-and-roll-back)
