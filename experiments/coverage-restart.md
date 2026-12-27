# What survives a restart?

[Issue #75](https://github.com/qayshp/AmbientGuardian/issues/75) follows the [six-minute loss example](coverage-options.md) and the [briefing's interruption handling](../docs/coverage.md#comparing-nights). This is a synthetic experiment. It does not change the pilot, access, retention or the reminder.

## Why counts cannot clear a route

From the checkout run `python -m experiments.coverage_comparison` and `python -m unittest discover -s tests -p test_coverage_comparison.py -v`. The [fixture](coverage_comparison.py) creates three rooms, four minutes and the same passage events each time. It runs the current route rule with exact checks. Both loss patterns produce the same twelve room-minute summaries. In each affected minute the alternate room has 30 scheduled checks, 27 usable person checks, 27 scene replies and zero positives.

| Missing evidence in the alternate room | Longest spacing between usable person checks | Result with exact slots |
| --- | ---: | --- |
| Six scattered misses | 4 s | Possible |
| Six consecutive misses across the minute boundary | 14 s | Unresolved |
| One dark minute with all scene replies but no usable person checks | 62 s | Unresolved |

The timing difference crosses the current ten-second screening threshold. Minute counts alone must leave the route unresolved. Motion can still be useful in the dark. Missing checks, scene replies and the absence of an event cannot establish a negative person check. Even complete samples cannot confirm a destination.

These synthetic inputs include positive observations to exercise the live rule. A recovery cache containing only **quality** would not recover repeated person detections filtered out of the event log. Never promote a pre-restart trip on the strength of such a cache.

## Recover quality without recovering authority

Run `python -m experiments.coverage_restart`, then `python -m unittest discover -s tests -p "test_coverage_*.py" -v`. The [two-writer simulation](coverage_restart.py) uses one disposable directory. No paths, settings or time-zone data are needed. Its clock and three numbered sources are invented. Each complete minute is one SQLite transaction across the currently permitted sources. Each of the 30 positions has one byte for unscheduled, no reply, person capability only, scene capability only or both usable. No outcome reveals whether the camera detected a person. Quality timing itself can reveal household routines.

On a simulated ten-hour night each source retained 235 minutes before the restart and 359 after. The missing interval ran from 01:55 UTC−07 to 01:01 UTC−08, six elapsed minutes. Separate UTC keys and offsets disambiguated the repeated hour. One source missed all replies for a later minute and remained configured. Another had only scene replies during that minute. The other source continued sampling.

The [fault cases](../tests/test_coverage_restart.py) also verify these limits.

- A child process exits after SQLite inserts the first source, before commit. A new writer sees the previous complete minute. It cannot join spans across writers even when two minutes are adjacent.
- One skipped slot keeps its position. A skipped minute stays missing. Duplicate batches, retired writers, late submissions, invalid slot lengths and older clock boundaries are rejected. Persist the latest observed time even after a restart with no new checks. A local clock rollback across another restart cannot reopen a gap for backfill.
- The caller supplies the current placement and permission generation independently on every open. Replacing, moving or removing a source invalidates its earlier blocks. Stop clears the trial. A restore under changed permissions discards inaccessible data before reading. No stored row can re-enable a source. This assumes a trusted, current policy and a trustworthy clock outside the backup.
- Reducing only this database's page limit forced SQLite to return `SQLITE_FULL`. The incomplete minute rolled back. Earlier transactions remained readable. Retrying with space later left the affected minute missing. This does not test a completely full system volume, a failed deletion or power loss.

The [comparison tests](../tests/test_coverage_comparison.py) show another ambiguity. With exactly the same usability flags and event log, adding a suppressed positive in the other room changed Possible to Excluded. A camera-session change instead produced Unresolved. Do not convert recovered capabilities into person results. Keep a pre-restart route unresolved unless independently sufficient evidence of exclusion survives. This experiment deliberately supplies no adapter from the cache to the route classifier.

## Retention proposal for review

For three sources over ten hours, 1,800 rows hold at most 54,000 bytes of slot values. The Windows run with six missing minutes used 102,400 bytes for the SQLite file. The experiment caps that file at 64 pages of 4,096 bytes (256 KiB). Temporary rollback journal, filesystem overhead, copies and memory are additional. At one transaction per completed minute a crash can also lose up to a minute of uncommitted results. Real scheduling jitter, session boundaries inside a minute and repeated detections need separate representation before any integration.

The minimum useful lifetime for a morning-only review is from each check until the verified morning snapshot is committed. Propose deleting the scratch evidence immediately then, and by 09:00 hub time even if the writer failed. The rehearsal tests the hard limit, including reopening after offline expiry. A stopped machine cannot erase data while off. Apply expiry before reading on the next start. Permit explicit earlier deletion on Stop or withdrawal. Keep the file accessible only to the household writer, exclude it from backups, and display derived warnings through the existing authorized report. Logical deletion cannot guarantee erasure of every external copy or storage remnant.

This remains a proposal. Before enabling it, decide whether any check timing may persist, who controls deletion, and how the live system learns of Stop or withdrawal when a device cannot connect. Test cleanup failures, revocation across restores and publication ordering independently. Until then keep the [existing pilot rules](../docs/privacy.md#morning-snapshots).
