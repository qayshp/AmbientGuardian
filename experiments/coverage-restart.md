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
