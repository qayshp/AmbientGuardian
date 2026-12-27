# Can the morning report compare two nights?

**Research for [#43](https://github.com/qayshp/AmbientGuardian/issues/43) · 2026-12-26 UTC · base `362e80b`.** Compare what was observed first. Keep duration and rates unknown when the evidence cannot support them. Prototype one-minute blocks of point outcomes on invented inputs before deciding whether to keep them. No persistence, new collection, threshold or change of consent is proposed for the pilot in this PR.

## Same activity log, opposite answers

Use the [host environment](../CONTRIBUTING.md#host-baseline) and run `python -m experiments.coverage_options` and `python -m unittest discover -s tests -p test_coverage_options.py -v`. On Windows four tests passed using [the current session counters](../hub/rooms.py) and [explicit interval helper](../hub/coverage.py).

Two Hall sightings are six minutes apart, at 01:08 and 01:14. What happened in a different room between them? The [invented example](../experiments/coverage_options.py) compares half-open intervals in UTC, shifting only the time when low contrast prevents person checks. Both recordings have a one-minute response failure, 36 seconds without scheduled checks and six minutes of scene replies without person results.

| What survives in the other room | A · low contrast at 01:08 | B · low contrast at 01:20 |
| --- | --- | --- |
| Activity onsets | One person detection at 01:01 | Same |
| 30-minute counter delta | 882 settled, 672 person usable, 852 scene replies, 30 misses | Same |
| Seven runs of identical slot outcomes | During the six minutes, 180 scene replies, **no usable person result** | During the six minutes, 180 scene replies and **180 usable person results** |
| Elapsed camera coverage | Unknown | Unknown |

Both schedules have 900 nominal points at two-second cadence. A scheduler stall accounts for 18 points that never settled. It cannot be reconstructed from counters alone. Neither recording proves where someone went. Only the invented reference sensor supplies explicit validity spans, totaling 29 minutes 24 seconds. Camera checks and an event-only door trigger receive no elapsed time. See [how to distinguish a trigger, sample and interval](../docs/coverage.md#when-to-report-elapsed-time).

## Minimum useful evidence to try next

1. Store no new person onsets or images for this purpose. Keep one small block per source per minute **only when authorized**. Reference stable source, placement and room IDs, hub run, clock generation, original session, cadence, model and configuration generation. Record UTC and monotonic anchors, uncertainty, the initial slot and masks for due, settled, usable person, scene reply, missed and interrupted slots. Keep a small reason code for a break. A block is a set of scheduled points. Receipt time, observation time and deadlines can differ.
2. Split on Stop, move, settings or clock change, restart and suspend. Never fill the last open block across a crash. Flag missing or unplaceable time separately. Do not turn a silent source into a disabled source or credit a scene reply as a usable person result. A separate contract is needed for event-only sensors. Their silence grants no coverage. Heartbeats can attest link health alone.
3. Reject duplicates by stable observation identity. A verified late result may correct an eligible, retained point once under its original generation, with a revision and reason. It cannot refresh current presence, lengthen expiry or create a new alert. An immutable export stays as issued. An amended copy needs its own date and explicit label. Never replay through a withdrawn grant.
4. Compare the same local windows, placement, capabilities, time basis, cadence and model. Show denominators and elapsed lengths through daylight-saving changes. Exclude unknown intervals visibly. A monitored zero requires a defined eligible set, valid results for it and no qualifying event. Say “no detections in 180 usable checks” where justified. Missing rows, an empty event list and checks elsewhere cannot establish a quiet room. Use a time denominator only after validation of a capability's explicit time validity.

### Estimate before adopting a format

For three continuously enabled sources over 15 days, with two-second slots and no restarts, these are illustrative payload sizes. They exclude SQLite overhead, indexes, journaling, backups and partial blocks. Measure actual growth and outage behavior in an isolated capacity test before choosing a limit.

| Representation | Estimated payload | Tradeoff |
| --- | ---: | --- |
| Existing onsets | No additional bytes | Cannot place losses or usable negatives. |
| One 128-byte total every 30 minutes | 0.26 MiB | Can hide an entire return. A restart may invalidate a delta. |
| 64,800 minute blocks at 128–256 bytes | 7.91–15.82 MiB | Preserves position on a fixed schedule. Irregular timing and generation changes need explicit handling. |
| Consecutive outcomes as runs at 128 bytes | Up to 237.30 MiB for one run per slot | Compact when quiet. Alternating outcomes can create 1,944,000 runs. Never infer continuous validity from a run. |

### Ownership, quota and recovery

[Current history](../hub/history.py) targets 15 days, a 10 GiB database budget and a 1 GiB free-space reserve. [Reports and separate copies](../docs/privacy.md#morning-snapshots) have different rotation behavior. The estimates below are capacity examples, **not proposed new defaults**. All categories can disclose a routine.

| Category | Example cost and proposed treatment |
| --- | --- |
| Checks and event metadata | At 2,000 events/day × 512 B, about 14.65 MiB in 15 days plus the blocks above. Bound both by observation time and quota. Mark early loss. A storage error must leave an explicit gap, never a zero. |
| Summaries and notes | At 64 KiB/report and 2 KiB/note/day, about 0.97 MiB total for 15 days. Keep summaries within the source period. Notes need their own consent and deletion path. Do not put them into automatic exports by default. |
| Stills | At 2,000/day and 64 KiB each, about 1.83 GiB over 15 days. Retain only with source permission, evict images first on pressure and keep metadata intelligible. Unreachable and explicitly excluded sources must stay distinct. |
| Incident holds | No automatic hold. Ten explicitly selected 64 KiB stills would occupy 640 KiB before overhead. Any future hold needs a separate grant, capped quota, deadline, reason and visible release. Refuse a new hold rather than silently extending a lifetime. |

On withdrawal stop the affected collection and enforce current deletion choices on derived material, copies, held items and future restores. Offline copies cannot be recalled remotely. Inventory them with the operator. Test cleanup while stopped, at restart and under low disk space. Restore into isolation under **current** permissions and discard expired or revoked data before viewing. A backup cannot restore consent. Do not overwrite the current writer.

**Decision still needed.** Whether to retain check timing at all, for what duration, who can read or delete it, what to do with manually downloaded reports and how late corrections should appear. Before implementation, replay a restart, missed deadlines, overlapping assignments, a clock fold, a late duplicate and a quota breach. Require no double credit, no revived permission, bounded growth and visible unknown periods. Validate against [independent routes](https://github.com/qayshp/AmbientGuardian/pull/68) before any caregiver-facing rate or threshold.
