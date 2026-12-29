# Longer history and a fixed comparison

**Design and offline rehearsal · December 28, 2026 · [#85](https://github.com/qayshp/AmbientGuardian/issues/85).** The owner prefers a year of detail and a smaller, space-dependent record after that. Photos keep their existing maximum lifetime. This is the original design record. See [annual history](../hub/README.md#one-year-event-history) for the implemented lifetimes and [handoff](../docs/handoff.md) for deployment status. The comparison and longer-lived aggregates are still proposals.

Open [the example](nightly-history.html) from a local checkout. It uses invented numbers and no network. Change the scenario or date, compare movement, start spacing and gaps, then open the seven rows. Two recent weeks can agree with each other while both have moved away from the original reference. A single busy night can disappear into a median, so keep the selected night visible.

## What should be comparable?

- **Selected morning** shows the recorded period count, intervals between starts and longest gap. Keep the [existing grouping](../docs/coverage.md#comparing-nights), opportunity to inspect timing and evidence, and coverage warnings. Count, spacing, passage patterns and estimated destinations answer different questions. None establishes sleep or identity.
- **Reference** starts on a deliberately chosen date with a known placement and measurement method. Show how many nights qualify, with progress after seven. Freeze the first 14 eligible nights. Keep the dates, version, sample size, median and middle half for each metric. Give each night one vote. Use the medians of the lower and upper halves for the band. Show missing denominators, especially for spacing, which needs two starts. No hidden substitution, automatic reset or rolling replacement.
- **Recent week** uses the selected morning and six earlier calendar dates, excluding reference dates, with an explicit count of usable nights. The preview waits for four comparable dates. This threshold is illustrative. A gap stays on its date. For a selected night with an interruption, still show the recorded motion with a warning. Never silently turn a missing observation into zero.
- **Comparability requires an independent check.** The demo marks eligibility explicitly. Real candidates need compatible placement, source set, time window, grouping rules, quality checks and a healthy archive. A dark view may still measure motion while person detection is unusable. Track eligibility by capability. Do not promote an archive-only night, clock-change night or an interrupted window into a fixed reference without evidence. A new camera view, changed algorithm or incompatible room assignment pauses the affected comparison. A label rename alone keeps stable IDs.
- **Reset** needs an owner action with a preview of what is cleared. Never change the reference in response to the result. Affected references must be invalidated on deletion or revocation, even when individual details have expired.

## Proposed lifetimes

| Record | Lifetime and limits |
| --- | --- |
| Opted-in still | At most 15 elapsed days from its original event. Earlier expiry on revocation or space pressure. No retained thumbnails or derived crops. Import, delayed attachment, reconnection and restoration cannot restart the clock. |
| Individual events, text exports managed by the hub and dated corrections | One calendar year. Keep the original and caregiver entry distinguishable. Expire reports and associated corrections together from the start of the overnight window. Never extend photos with this choice. |
| Compact nightly numbers | No set end date while enabled, consent remains valid and space is available. Store a date, a placement and method version, quality or missing flags, movement count, median spacing and longest gap. Evaluate any other metric separately. No precise event times, labels, notes, links, image IDs, device IDs, coordinates or inferred identity. |
| Fixed reference | Keep the approved aggregate until explicit reset, applicable erasure or revocation. Treat it as sensitive even after the underlying dates rotate. Never recalculate it silently when older summaries expire. |

Keep the present short default until opt-in. Show the actual earliest date for each layer and any gaps. Set a reserve and cap. Reclaim expired material first, then older stills before event detail. Rotate the oldest excess summaries within a separate allowance, report any shortening and preserve the fixed reference. If the next write cannot fit safely, report the storage failure. Show which details are no longer reviewable. A retained count with expired evidence is still an estimate.

Check expiry on reads and writes independently of deletion. An offline host cannot clean up physical files until it runs again. Before serving a restored archive, reconcile current consent, dates and prior deletions. Specify how to clear summaries, reports, backups and exports, including during retirement. Keep the same device restrictions. Review whether every current reader should see older history before activation. Do not change the morning link or send household details.

## What the rehearsal established

Use the [host environment](../CONTRIBUTING.md#host-baseline). No paths to an existing archive are accepted. The larger exercise needs temporary disk space for an indexed year. It deletes only its temporary example when done.

```shell
python -m unittest discover -s tests -p test_retention_rehearsal.py -v
python -m experiments.retention_rehearsal --per-day 3000
node tests/browser/nightly-history.cjs
```

The browser check uses the [Playwright setup](../hub/README.md#last-7-nights). Set `AG_WEBKIT=1` when the WebKit browser is also installed. Host and UI checks are independent.

On Windows, using the [d817c14](https://github.com/qayshp/AmbientGuardian/commit/d817c14c78afa4eae133c463daa5a5354dc9e384) schema and [synthetic test](retention_rehearsal.py), a 380-day run retained 1,098,000 event rows for a leap year. The SQLite example measured 320.5 MiB, excluding JPEGs and report text. Report and correction lifetimes were simulated with small markers. The exercise uses UTC anniversaries, expires leap-day details by March 1 and deliberately places the first included rows one millisecond inside the boundary. Its old-summary pressure test uses a slot budget. It cannot predict household traffic, fragmentation, free space, production cleanup latency or performance during capture.

The seven focused tests covered independent read and write expiry, a delayed attachment, a reopened file, interrupted cleanup, calendar boundaries, a pressure limit and preservation of a fixed aggregate. The complete host suite had 349 passes and two skips for link privileges and an optional integration. Chromium and WebKit passed the five invented scenarios at phone and desktop widths. The date slider, expanded week, movement measures and network isolation were checked. No physical phone test of this preview was performed.

## Implementation handoff

These are the original rehearsal findings. The annual writer now uses one bounded report index and one bounded correction file. It reuses the existing atomic publication and file ownership checks. A stress test exercises 366 edited dates and verifies unchanged report contents are not reread each cycle. Revisit partitioning for larger periods or substantially larger records.

1. **Separate deadlines first.** [History](../hub/history.py) deletes event rows and cascades to images. Split event and image cutoffs through pruning, delayed attachments, browsing, direct image retrieval, the morning still index, memory, import and restore. Check [timeline](../hub/events.py), [browser wording](../hub/web/app.js) and [private viewer](../hub/tailnet_viewer.py) together. A change to `DAYS` alone would extend photo eligibility.
2. **Partition the report index and corrections.** The [current reader](../hub/report_store.py) rejected a synthetic 366-entry index of 36,360 bytes against a 16 KiB limit. Editing all three times each day produced a 157,848-byte example against the 128 KiB correction limit. Check bounded reads and per-date integrity without rescanning a full year of text on each cycle. Include a missed write, invalid month, clock change, stale edit, partial restore and expiry while the service is stopped. Preserve original downloads.
3. **Protect old and new writers.** The unchanged writer deleted a disposable 30-day record on open. A distinct test application ID caused the older writer to refuse the file and the record survived. A test ID alone cannot protect companion files. Guard every writer, startup, repair and restore path before conversion. Rehearse one writer, failed upgrades, downgrade refusal and recovery without dropping intervening events. Use disposable copies.
4. **Review eligibility and erasure.** Follow [#44](https://github.com/qayshp/AmbientGuardian/issues/44) for comparable windows. Verify deletion and space pressure cannot silently rebuild a reference, recreate a missing night or hide a period of poor coverage. Simulate before presenting an opt-in. Production migration and a retention change require their own approval.
