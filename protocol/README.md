# AmbientGuardian observation protocol v1

A hub pulls the newest JPEG from each configured source. Every poll runs inference on eligible fresh captures, including the first poll. A source can replace its newest completed capture while a consumer is busy. Each reference hub worker allows one request/inference in flight and queues zero frames. It skips missed ticks. Cameras have independent state. A timeout yields unknown and the next scheduled poll opens a new connection.

## Snapshot

GET /v1/frame uses an Authorization header containing Bearer followed by a space and the private per-node token. An HTTP 200 response contains image/jpeg bytes, Content-Length, Cache-Control with no-store, and the following ASCII response headers. A node uses 503 when it lacks a camera/usable capture, and 401 for an incorrect token. Keep the token out of logs.

| Header | Meaning |
| --- | --- |
| X-AG-Session | Opaque stream generation. Change on service start or when resetting capture sequence. Letters, digits, underscore and dash, 1–80 characters. |
| X-AG-Sequence | Monotonically advancing integer assigned by the capture producer, independent of client requests. A synthetic source may stamp new fixtures on request and must identify itself as such. |
| X-AG-Capture-Ms | Nonnegative elapsed milliseconds on the source at capture. Use a monotonic/boot-relative clock. |
| X-AG-Age-Ms | Milliseconds from that capture to preparation of this response, measured on the source clock. |

Use a private encrypted tunnel to a loopback listener or TLS with certificate verification. The computer client permits clear HTTP only to numeric loopback. An ADB forward supplies a loopback port. The underlying network path still determines transport confidentiality. Keep tokens in a private configuration/environment. The reference client follows no redirects, caps JPEG size at 2 MiB and caps decoded dimensions at 2,073,600 pixels. Producers orient output before encoding.

The hub compares sequence and capture time within a stream generation. An unchanged or regressed sequence is stale. Equal pixel content with advancing producer metadata is eligible. An adapter without freshness metadata must return unknown until it has comparable producer evidence. The conservative capture-to-result age bound is source-reported age plus the hub's monotonic elapsed time from request start through result. This may double-count part of a request. The calculation depends on producer timing and uses no cross-device wall-clock subtraction.

## Observation

Every poll produces one object. The diagnostic window retains the most recent one per source in memory. The explicit --json switch emits structured event output to standard output.

| Field | Value |
| --- | --- |
| version, source_id | Integer 1 and a locally configured pseudonymous camera alias |
| session, sequence, capture_elapsed_ms | Producer generation, sequence, and capture clock value, nullable on errors |
| receipt_utc, result_utc | Hub wall clock ISO 8601 stamps for receipt/completion. Receipt is null if the hub never obtained a valid frame response. |
| backend | Detector name including execution device, or requested backend on initialization failure |
| person_visible | true when a fresh usable frame passes the detector threshold, false when no detection passed, null when unknown |
| confidence, score | Optional calibrated confidence (null in this MVP), and optional uncalibrated backend score. HOG supplies an SVM margin. |
| posture | null until a tested posture estimator supplies a result |
| freshness | fresh, stale or unknown |
| health, error | ok, stale_frame, camera_unavailable, source_unreachable, unusable_frame or model_unavailable and short reason or null. The GUI separately signals a stopped worker. |
| age_upper_ms, jpeg_bytes | Conservative age bound in milliseconds when available, and JPEG payload length |
| timings_ms | request includes source processing/transfer/read, decode, preprocess, inference and total processing from request start through result. A backend reports available stages. Sensor exposure and compression require producer instrumentation. |

A successful negative expresses what the model found in a particular frame. The GUI adds locally elapsed time to each displayed age bound, shows unknown once it expires, and closes when the hub is stopped. A separate consumer must also expire results across hub disconnection. A uniformly dark/covered frame may trigger low_contrast. A textured obstruction can pass that heuristic. A worker with a model-loading failure reports unknown without fetching frames. Restart the hub after correcting its runtime/model.
