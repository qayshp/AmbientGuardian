# AmbientGuardian observation protocol v1

A hub pulls the newest JPEG from each configured source. Every poll runs inference on eligible fresh captures, including the first poll. A source can replace its newest completed capture while a consumer is busy. Each reference hub worker allows one request/inference in flight and queues zero frames. It skips missed ticks. Cameras have independent state. A timeout yields unknown. The diagnostic client retries at the next poll. The [dashboard](../hub/README.md#offline-sources) backs off independently for unavailable sources and keeps serving authenticated history.

## Snapshot

GET /v1/frame uses an Authorization header containing Bearer followed by a space and the private per-node token. An HTTP 200 response contains image/jpeg bytes, Content-Length, Cache-Control with no-store, and the following ASCII response headers. A node uses 503 when it lacks a camera/usable capture, and 401 for an incorrect token. Keep the token out of logs.

| Header | Meaning |
| --- | --- |
| X-AG-Session | Opaque stream generation. Change on service start or when resetting capture sequence. Letters, digits, underscore and dash, 1–80 characters. |
| X-AG-Sequence | Monotonically advancing integer assigned by the capture producer, independent of client requests. A synthetic source may stamp new fixtures on request and must identify itself as such. |
| X-AG-Capture-Ms | Nonnegative elapsed milliseconds on the source at capture. Use a monotonic/boot-relative clock. |
| X-AG-Age-Ms | Milliseconds from that capture to preparation of this response, measured on the source clock. |
| X-AG-Time-Basis | sensor-realtime for a sensor timestamp verified in the same clock domain, image-delivery for an app callback timestamp, or fixture-production for generated public inputs. Missing/unrecognized means source-unverified. |
| X-AG-Motion | Optional 0 or 1 from source-local change detection, independent of person visibility. Missing/unrecognized is unknown. |
| X-AG-Scene-Events | Optional scene journal, either `none` or up to 16 comma-separated `event_id:sequence:capture_ms:kind` entries for this session, oldest first. The Android sampler emits `brightened`, `dimmed` and `movement`. Sequence and elapsed time refer to the confirmation frame. An older node can omit this header. |

Use a private encrypted tunnel to a loopback listener or TLS with certificate verification. The computer client permits clear HTTP only to numeric loopback. An ADB forward supplies a loopback port. The underlying network path still determines transport confidentiality. Keep tokens in a private configuration/environment. Both clients disable redirects. For a payload accepted by both, send a JPEG of at most 1 MiB, with each dimension at most 2,048 pixels and no more than 2,000,000 pixels in total. The computer client additionally accepts payloads up to 2 MiB and 2,073,600 pixels. Missing or invalid capture headers, invalid lengths and oversized payloads yield unknown freshness and unusable_frame. A delivered, timely capture with valid headers can be fresh even when its JPEG cannot be decoded. In that case presence is null and health is unusable_frame. Producers may orient the pixels or include an EXIF Orientation tag. The host tested both grayscale and color OpenCV decoding on a 90° rotated EXIF fixture. A real camera still needs a mounting and mirroring check.

The hub compares sequence and capture time within a stream generation. An unchanged or regressed sequence is stale. Equal pixel content with advancing producer metadata is eligible. An adapter without freshness metadata must return unknown until it has comparable producer evidence. The conservative capture-to-result age bound is source-reported age plus the hub's monotonic elapsed time from request start through result. This may double-count part of a request. The calculation depends on producer timing and uses no cross-device wall-clock subtraction.

The bound starts at the reported time basis. For image-delivery it excludes sensor, driver and callback buffering before delivery. A fixture measures time from its synthetic production step. A repeated sensor timestamp marks a stale capture even when a sequence advances. Repeated delivery timestamps within the same millisecond do not by themselves establish a duplicate. Source-unverified timestamps support only a source-reported bound.

## Optional event evidence

A paired hub requests short-lived scene evidence with `X-AG-Evidence-Lease: 1` on its authenticated frame poll. The device renews a six-second lease and temporarily retains matching event JPEGs in memory. Sending `0` revokes the lease. A reader may fetch `/v1/events/{session}/{event_id}/frame` with the same credentials. Match session, event ID, sequence and capture time before attaching a JPEG to an event. Expiry or a missed poll can leave an event without an image. Access to the browser timeline and its images uses a separate dashboard key. [Data lifetime](../docs/privacy.md#what-remains-after-a-check)

## Observation

Every poll produces one object. The diagnostic window retains the most recent one per source in memory. The explicit --json switch emits structured event output to standard output.

| Field | Value |
| --- | --- |
| version, source_id | Integer 1 and a locally configured pseudonymous camera alias |
| session, sequence, capture_elapsed_ms | Producer generation, sequence, and capture clock value, nullable on errors |
| time_basis, motion | Reported clock basis and optional source-local change flag. Motion is null for unavailable or stale results. |
| receipt_utc, result_utc | Hub wall clock ISO 8601 stamps for receipt/completion. Receipt is null if the hub never obtained a valid frame response. |
| backend | Detector name including execution device, or requested backend on initialization failure |
| person_visible | true when a fresh usable frame passes the detector threshold, false when no detection passed, null when unknown |
| confidence, score | Optional calibrated confidence (null in this MVP), and optional uncalibrated backend score. HOG supplies an SVM margin. |
| posture | Both live reference hubs emit null. The separate still-image pose experiment has no live v1 output. |
| activity | Optional computer-hub extension enabled by `--activity`. Its `event` describes a detector transition. Its `visible_low_scene_change_s` measures elapsed seconds across fresh positive observations with a false scene-motion flag. Missing/invalid frames, stream changes and long sampling gaps reset continuity. |
| freshness | fresh, stale or unknown |
| health, error | ok, stale_frame, camera_unavailable, source_unreachable, unusable_frame or model_unavailable and short reason or null. The GUI separately signals a stopped worker. |
| age_upper_ms, jpeg_bytes | Conservative age bound in milliseconds when available, and JPEG payload length |
| timings_ms | request includes source processing/transfer/read, decode, preprocess, inference and total processing from request start through result. A backend reports available stages. Sensor exposure and compression require producer instrumentation. |

A successful negative expresses what the model found in a particular frame. The GUI adds locally elapsed time to each displayed age bound, shows unknown once it expires, and closes when the hub is stopped. A separate consumer must also expire results across hub disconnection. A uniformly dark/covered frame may trigger low_contrast. A textured obstruction can pass that heuristic. On model-loading failure the diagnostic runner reports unknown and skips frame requests. The dashboard can still request frames for scene events and opted-in evidence while person detection stays unknown. [Reader](../hub/core.py) · [Regression tests](../tests/test_events.py) Restart the hub after correcting its runtime/model.

## Scope of a v1 observation

`source_id` identifies one camera. Each observation describes that view at one capture time. If a caregiver assigns the source a room name, a fresh negative still allows a person to be outside the view or missed by the model. Likewise, a positive can come from a person depicted on a screen. The live observation carries no bounding box, body landmarks, calibrated floor zone or person identity. The optional scene-change duration alone cannot establish that a person's body stayed still. [Screen-in-room fixture results](../docs/host-benchmarks.md)

## Dashboard history

The paired dashboard combines camera observations with private room assignments. Its authenticated endpoints serve display data separately from the v1 camera protocol.

| Request | Contract |
| --- | --- |
| `GET /api/state` | Returns current evidence, the last unambiguous sighting, per-source health, [`sample_checks`](../docs/coverage.md) for enabled devices, the room ID to name map `rooms`, and merged IDs in `room_aliases`. Expire stale evidence even when a viewer disconnects. |
| `GET /api/overnight?start=…&end=…` | Paired, read-only [activity snapshot](../hub/README.md#overnight-activity). Supply two positive Unix millisecond integers, start inclusive and end exclusive, at most 26 hours apart. Only retained records through `as_of_ms` qualify. The response includes `history`, `settings_version`, `coverage` (“Coverage unknown”) and ungrouped `events` ascending by `(at, id)`. Each row keeps `room` as recorded, with canonical `room_id`, current `room_label` and `device_label` (saved label for a removed device). With a configured [passage review](../hub/README.md#experimental-passage-review), an optional `passage_review` object has a method and either an unavailable reason or host-local display text, timings and context. It uses the whole window. Counts of possible pairs cannot establish duration or coverage. No image fields. Invalid windows return 400, over 50,000 rows returns 422 and archive read errors return 503. Narrow an oversized window. |
| `GET /api/events` | Pages saved events newest first. Repeated positive frames alone do not create new events. Filter by `room` ID and `type`. Add `group=sightings` for consecutive person notices. Optionally pass `until` on the first page as an exclusive Unix millisecond end. The viewer uses the next local midnight. Reuse `next_cursor` as `before` with the same filters and grouping until null. Omit `until` on cursor requests. Restart pagination on a room merge. |
| `GET /api/events/{id}/image` | Returns the matching retained JPEG if available. Missing, expired or evicted images can return 404 while the event remains. |
| `GET /api/events/{id}/review` | Opt-in request for one authorized photo. Returns `status` of `ok`, `busy`, `low_contrast` or `unavailable`. Only `ok` includes a NanoDet replay and optional YOLOX vote. Boxes are normalized left, top, right and bottom in the original frame. A missing photo returns 404. A bearer gateway must verify the photo grant and supply `X-Guardian-Still-Index: 1`. No replay changes the event. |

Resolve each event's stored room ID through `room_aliases` before looking up its current name. Filters include merged room IDs. A move affects future observations only. Use the stable source ID for the device's current label. Grouping changes presentation without rewriting the archive. [Dashboard operation and retention](../hub/README.md#local-room-dashboard)

Paired `GET /api/state` also includes [source_health](../docs/coverage.md#source-interruptions) for each enabled ID. `last_reply_s` and `last_recovery_s` are seconds since the hub observed the respective result, null if none. `retry_in_s` is time until the next attempt is eligible, null without a pending retry. `consecutive`, `longest` and `last_gap_checks` count checks without a usable result. `gap` indicates a current run of at least three. `recoveries` counts completed gaps. `backoff` counts checks skipped while waiting. No persistent outage history.

When [automatic reports](../hub/README.md#automatic-morning-reports) are enabled, authenticated `GET /api/state` includes `morning_reports` with a status (`starting`, `ready`, `catching_up`, `too_large` or `error`) and `mornings` newest first. Otherwise the field is null. `GET /api/mornings/YYYY-MM-DD.txt` returns the exact saved UTF-8 file for that ending morning under the same viewer authorization and no-store policy. Disabled, missing, expired or altered files return 404. No client-selected filesystem path, image or credential is included. With a [three-room profile](../hub/README.md#bathroom-estimate), `night_slots` in paired state maps source IDs to the count of buffered overnight slots. The map is empty before collection and after expiry. A slot alone says nothing about usability. The paired snapshot never exposes the individual buffered readings.

Paired `GET /api/mornings/YYYY-MM-DD/context` requires a readable, managed three-room report and the corresponding active profile. The date and SHA-256 digest bind this optional JSON response to the original file. Its `morning` text covers a separate window from 07:00 up to 08:45 host time. A labelled `story` replay is restricted to earlier measured reports with no paired verdict, matching saved room names and matching retained room, hour and grouped tables. No raw checks, credentials or image fields. The viewer can only relay the exact read under its normal device checks. The browser drops stale or mismatched results, clears the view on lost access and falls back to the saved copy if context is unavailable.

An optional `week` contains the selected morning in `end`, a short `summary` and exactly seven dated `rows` in descending calendar order. Each row distinguishes `records`, `empty` and `unavailable`. Coverage is `unknown`, `limited` or `sampled`. Unknown metrics are null. `periods` counts starts since midnight. `bins` is a midnight-to-07:00 strip of motion marks (`M` or `.` per quarter-hour) or empty. `gap` and `gapRange` span the full night. `morning` is the separate first morning motion time and `morningPending` indicates an unfinished window. Only `possible` contributes to the selected night's estimate. `review` stays separate. `saved` permits a link to a verified report. `note` supplies context. No new endpoint or stored history. [Interpretation](../hub/README.md#last-7-nights)

A recorded row can include `routine` with `bedtime`, `arrival` (bedroom arrival) and `start`. Each has a hub-local `time` string (null if unknown) and a plain-text `reason`. The selected row supplies the same estimates as the main briefing. These use 18:00–08:45 event context. The first motion in `morning` remains a distinct observation. Older hubs can omit `arrival`. A missing arrival estimate is represented by a null time with an explanation on current hubs. [Decision rules](../docs/coverage.md#estimating-routine-changes)

Each eligible row can carry `correction` with an opaque 64-character lowercase hex `version`, `bedtime`, `arrival` and `start`. Each time is null or an object with 24-hour `value`, display `time` and signed `delta` in elapsed minutes from the original (null without an estimate). Positive means later. `routine` retains the original time and reason for each edited field. A storage failure may leave the base comparison with `correctionUnavailable: true`.

Paired `POST /api/mornings/YYYY-MM-DD/correction` requires `date` (recorded row in this verified week), its `version`, and both `bedtime` and `start` as hub-local `HH:MM` or null to clear. An optional `arrival` uses the bedtime date convention. Omitting it preserves the stored value. Explicit null clears it. Corrected arrival and bedtime can occur in either order. Both must precede a corrected morning start. The URL identifies the open report. The version covers the download digest, target date, visible estimates and stored revision. The response is the refreshed context. Invalid times return 400, unavailable rows or reports 404, stale versions 409 and unavailable storage 503. The private viewer requires the separate editing grant, exact HTTPS origin, viewer header and JSON body up to 1024 bytes. [Time rules and examples](../hub/README.md#correcting-times)

The archive exposes detection onsets and scene changes. Missing rows cannot distinguish quiet time from a failed source. Group counts cannot support outing counts. [Future observation and coverage records](../docs/AmbientGuardian-Product-Handoff.md#proposed-minimum-data-contract) are design proposals. No v1 guarantee of replay, availability intervals, sustained presence, episode ends or report delivery exists.

Zones, floor posture, transition events and caregiver notifications need additional evidence. [Room dashboard and caregiver review](../docs/architecture.md#room-dashboard-and-caregiver-review)
