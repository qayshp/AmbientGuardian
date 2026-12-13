# Current architecture

This page describes the current implementation. The [selected deployment plan](deployment-proposal.md) covers the planned Android hub, offline operation, private dashboard access and signed updates.

## Running pilot

```text
GuardianClock on each device
  -> local motion and lighting events + latest frame in memory
  -> authenticated loopback endpoint, privately forwarded with ADB
  -> computer GuardianHub, person detection and room evidence
  -> local SQLite timeline and optional event stills
  -> authenticated browser dashboard on localhost
```

The [manual pilot setup](two-room-pilot.md#pair-two-physical-sources) reads credentials from the debug clock and creates ADB forwards. The Python dashboard consumes configuration and environment variables. An operator-specific launcher can automate setup and repair, but the repository dashboard alone cannot recreate a lost forward. Keep the dashboard private. The Portal inference trials used a separate Android lab. The [Android-only target](deployment-proposal.md#proposed-data-flow) still needs a persistent hub, private browser origin, archive migration and offline restart tests.

## Android and computer components

**GuardianClock** has a standalone Android prototype (`com.qayshp.ambientguardian.clock`) that shares the GuardianNode capture implementation. Its foreground activity displays the local time, weekday, date and a short time-of-day description. The caregiver can switch between the clock and a full-frame preview inside that activity. One capture session supplies both the preview and the authenticated snapshot endpoint. Camera errors leave the clock available. Day Clock 5.02 (`net.salisburys.dayclock`) remains separately installed and provided the orientation display in the earlier benchmarks. [Build and use the clock](../android/#guardianclock-prototype)

**GuardianNode** has a small Android camera APK in the `com.qayshp.ambientguardian.node` namespace. Its caregiver screen starts and stops a declared foreground camera service. Starting requires ordinary camera permission. A foreground notification provides a stop action. On a handler thread the service chooses a front YUV output up to VGA, requests the lowest supported upper AE frame rate, and takes the newest delivered image. It honors plane and crop strides, encodes a JPEG with rotation metadata, and replaces a single immutable RAM slot. This avoids an unbounded stream queue. A distinct, camera-free developer APK can publish a clocked stream of public JPEG fixtures or analyze an already running node on the same device. No native inference runtime is required by the capture APK.

**GuardianHub** has two implementations. The Python computer runner polls each configured node independently, one request/inference in flight per source. Its caregiver window displays the most recent result, freshness, age basis and health, and expires results even when a worker stops responding. The Android lab runs HOG or NanoDet on CPU and supports both a remote source and a local one. It polls its inputs sequentially, keeps their histories separate and drops missed cycles. A slow peer can therefore delay the next local poll on Android. The Android lab is bounded developer instrumentation. Installation and pairing are assisted by the developer computer. The project does not yet provide an unattended boot-time Portal hub.

**Android packaging.** GuardianClock and the standalone GuardianNode are two ways to run the capture service. Start one camera source per device. Each package has its own permission grant, app data and pairing token. Both omit OpenCV. The separate GuardianHub Lab APK contains the native inference runtime and can analyze a source on the same device or a private peer.

| Detection | Where it runs today |
|---|---|
| Visible person | NanoDet in desktop GuardianHub or the Android GuardianHub Lab. The lab can run beside GuardianClock on a Fire or Portal, and can process another device's snapshots. HOG is also available as a reference backend. |
| Person location in the image | The desktop fixture audit decodes NanoDet bounding boxes. The still-image pose experiment uses a separate person-region model before estimating joints. Standard NanoDet observations report presence and a score. |
| Sitting or standing | The optional desktop Python pose experiment estimates joints from a still image and reports sitting-compatible, standing-compatible or inconclusive. The Android lab's person observations leave posture unset. [Pose experiment and control images](../experiments/pose/) |
| Localized motion and brightness changes | GuardianClock samples a 32 × 24 grid from the camera luminance plane on each device. Sustained, widespread changes in one direction produce brighter/darker events. Repeated localized changes after subtracting the median brightness shift can produce a motion event. The older hybrid polling hint remains a separate scheduling feature. |

| Configuration | Data path and tradeoff |
|---|---|
| Local | An on-device detector consumes the camera node's loopback snapshot or a public fixture. No network image transfer is needed. Native model/clock/camera memory pressure must be measured together. |
| Portal hub | The Portal lab can analyze its own loopback source, or poll two Fire sources in turn. With its own camera stopped, it processed 30 fresh observations from each Fire in a 60-second attended trial at a two-second interval per source. That trial used a computer-mediated private tunnel. The separate direct Wi-Fi trial used a computer for setup and carried fixture images directly between devices. |
| Computer hub | A local computer runs a worker per source. Its loopback dashboard accepts a viewer key or enrolled passkey and maintains a browser session. Paired clients can also use the original bearer API. Another viewer can reach the dashboard through an existing authorized SSH tunnel. The hub computer must run while monitoring. |
| Hybrid | The opt-in node checks 24 × 18 luminance samples no more than five times per second. A change of at least 18 luma units in at least 18 cells raises a three-second motion hint. It publishes at startup, then targets 1.5 s intervals while quiet and 0.4 s intervals during change. The host with `--hybrid` polls normally every two seconds and can poll every half second after a fresh motion hint. Whole-room light changes may trigger it. This changes scheduling only. |

The 1.5 s and 0.4 s publication thresholds are minimum elapsed times; actual gaps include time to the next camera callback and encode completion. A source cannot guarantee fresh data when a camera stalls. A person already sitting still is eligible on the first usable image and during quiet checks. The model output means visible in that camera's frame. It carries no identity, posture or medical conclusion.

The computer's optional `--activity` output records an initial observation, subsequent changes in detector state, loss of monitoring and resumption in memory per source. With a node motion hint it can also report elapsed time across fresh positive observations with low scene change. A visible person's small movements can evade this global luminance test, and other objects can trigger it. Walking, human immobility, floor posture and falls remain unclassified.

## Room dashboard and caregiver review

The browser dashboard uses the computer's existing camera reader and NanoDet implementation. Every two seconds the hub samples the enabled sources concurrently, with one sampling worker per device regardless of the number of viewers. A separate worker can fetch evidence for an earlier scene event concurrently. Each device card updates when its result arrives. The hub evaluates room evidence for that sampling round before updating the last unambiguous sighting. Different completion times during a doorway overlap cannot establish an order of travel. The two-second age limit can expire a result between samples. Each browser also expires evidence locally if its connection stops. The event list uses current display names, the room ID at observation and estimated capture time. A first qualifying positive creates a person notice. Repeated positives refresh evidence without adding a notice for each frame. [Timeline rules](../hub/README.md#local-room-dashboard) The hub estimates that time from its own wall clock and frame age. The source journal can deliver scene events that occurred between polls. A scene event can appear even when person inference is inconclusive. Only person detections contribute to the room summary. A paired browser can request a matching still if retention was enabled for that device. See [data lifetime and access](privacy.md#what-remains-after-a-check). Device labels, room assignments and pilot inclusion persist on the computer. Current room evidence and the overview’s last unambiguous sighting are session state. Timeline events and opted-in JPEGs survive restart in the local SQLite archive. Authenticated viewers can page the previous 15 days by room and event type. The Android clock keeps its separate local camera controls. [Dashboard operation](../hub/#local-room-dashboard)

A caregiver assigns each source a room label on the hub. As a future step, calibrated zones could mark the visible floor, chair or bed, and televisions or mirrors that can produce misleading detections. Such zones would need to be tied to a verified camera position and framing. Moving the device or changing the crop would require rechecking them.

| Proposed room observation | Evidence needed before showing it |
|---|---|
| Person visible in a named room view | A fresh, usable person detection with a location outside excluded regions. A negative means no detection passed threshold in that view. Unseen parts of the room remain unknown. |
| Possible room transition | Repeated fresh evidence in the destination after a supported observation in the previous room. Use doorway overlap as a transition area and report the last confirmed room and time separately from current status. A blind interval, conflicting sources or evidence of multiple people can leave the crossing unresolved. The first pilot assumes one consenting volunteer. |
| Person appears still while visible | Repeated fresh observations of the same visible subject with little measured body movement for a stated duration. Losing sight of the subject, ambiguous association or a sampling gap ends the interval. The existing whole-scene motion hint is insufficient for this decision. |
| Possible floor-level position | Repeated fresh observations that place the body in the marked floor area, with visible joints or body orientation supporting a low posture. A person sitting in a chair can project into the floor area. Hidden joints, overlapping people or conflicting views should produce an inconclusive result. A floor-level observation alone cannot establish how the person got there. |

After validation, the hub could route a sustained concern to a paired caregiver screen over the authenticated local network. The notice would name the room, observation, duration, last fresh evidence and reason for review. A caregiver could acknowledge it locally. Repeated samples of one continuing condition should update that notice. Loss of monitoring should have its own status and end any claim that the condition is still visible. Today's hub provides an operator display. Transition events, calibrated zones and caregiver notifications are proposed. [Supervised validation plan](roadmap.md)

### Timeline continuity

[The browser](../hub/web/app.js) appends older pages and defers incoming events while the viewer reads history. Replacing rows during refresh or jumping to the heading on pagination displaced the reading position. Refreshing only the newest page can leave gaps between cursors. Preserve the explicit return to newest and test [scroll and reconnect](two-room-pilot.md#rehearse-without-cameras). Resolve labels by stable ID, update loaded captions in place and keep mutable labels out of grouping keys. [Scroll fix](https://github.com/qayshp/AmbientGuardian/commit/5437514) · [Rename fix](https://github.com/qayshp/AmbientGuardian/commit/52fd440) · [Room merge](https://github.com/qayshp/AmbientGuardian/commit/09e2a1e)

## Freshness and failure

The v1 snapshot response provides a source stream generation, increasing sequence and source-local age. A fresh image can have the same pixels as its predecessor. Duplicate generation/sequence, frozen sensor time, old frames, invalid JPEGs, low contrast, missing camera, network errors and model failures have explicit unknown paths. On a restarted stream the generation changes. The hub computes an upper age bound by adding source-local age to its own monotonic request-to-result duration. `sensor-realtime`, `image-delivery` and `fixture-production` have different start points. The delivery basis excludes unknown sensor buffering. Receipt/result wall times are for display and correlation. [Observation contract](../protocol/)

A host process cannot report its own death to a remote caregiver. A separately timed heartbeat observer would be needed for unattended reporting of a failed hub. The interactive diagnostic distinguishes loss of a source, a stalled worker and a negative result while the diagnostic itself is alive. There are no external notifications.

## Transport

The default camera endpoint binds only to the device loopback interface and requires a per-install bearer token. The manual pilot requires a separate authorized USB or encrypted ADB path per source. Some historical TCP ADB paths crossed plain local Wi-Fi. Verify each route independently. Host-mediated and direct paths have separate measurements. The standalone Node and Lab experiment supports direct mode. GuardianClock still uses the loopback path. Direct mode uses a specific private Wi-Fi interface address, restricts the client address, requires TLS and bearer authentication, and pairs the exact Android Keystore certificate out of band. There is no wildcard fallback. Pairing requires the already trusted developer session. No forwarding rule on a router is needed. [Privacy and rollback](privacy.md)
