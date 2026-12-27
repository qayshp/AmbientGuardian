# Can a reminder be early enough?

This [#46 experiment](https://github.com/qayshp/AmbientGuardian/issues/46) asks when a rule **would** decide. It has no timer, delivery code, destination, clock access, persistence or device connection. The current cameras do not supply a validated approach cue. A completed trip arrives too late to answer this question.

Run `python -m experiments.silent_approach` and `python -m unittest discover -s tests -p test_silent_approach.py -v` in the [host environment](../CONTRIBUTING.md#host-baseline). All seven [synthetic tests](../tests/test_silent_approach.py) passed on Windows on 2026-12-26 UTC against `9b25693` plus [the replay](silent_approach.py).

## Read the result

The [product example](../docs/AmbientGuardian-Product-Handoff.md#6-notifications-and-check-ins) uses a single local date and a 05:00 inclusive to 10:00 exclusive window.

| Input | Result |
| --- | --- |
| 04:59, then three copies of the same qualifying 06:14 approach | The early observation stays outside. The next three produce one simulated decision. No return is needed. |
| Rebuild the decided state at 06:15 | Neither a replay nor a new approach can fire the same rule. This tests restored values only. |
| First delivery of 06:14 at 10:30, or time advances to 10:00 with no cue | Expired. No prompt. The caller can treat late input as history subject to its own retention rules. |
| Only light, motion, an ambiguous approach, a fault, routine digest or welfare concern | No approach decision. A source gap gets its own flag. The first observed approach after a gap could be a later one. |
| Quiet period, cancellation or simulated delivery failure | A muted cue cannot be replayed after quiet hours. A different qualifying cue can still be considered. Cancellation and failure never rearm this instance. |
| Hypothetical provider acceptance | Still awaiting acknowledgement. Acknowledgement and task completion are separate facts. |

In seven separate invented mornings the observer marked five intended approaches. The decisions matching two arrived 3 and 8 seconds later. One cue was late, one ambiguous and one missing. A different person produced one extra decision. The script declared 14 minutes of gaps across those examples. Delay measures input arrival only. It excludes provider and human response. The observer labels are never passed to the decision. These examples illustrate failure modes and give no real-world response guarantee.

## Limits before any use

- Thirty seconds is an invented evidence-age limit. Prompt timing, acceptable misses, false triggers, quiet behavior and any retry or rearming require review. A scene change cannot identify a person, an intention, an action or a medical fact.
- Resolve the one-time local window to explicit offsets and compare UTC instants. The caller must resolve missing and repeated times. A backwards or uncertain clock pauses the example. Reopening it deliberately requires a new decision.
- The replay uses a finite set of fictional occurrence IDs. A real design would need a bounded journal, authenticated identities, atomic state transition before any send, duplicate reconciliation after interruption and an explicit response to unknown delivery. Reconstructing values in a test does not prove crash safety.
- Keep a scheduled digest, an approach, a service problem and any welfare concern separate. Review the [privacy rules](../docs/privacy.md) and [channel decision](https://github.com/qayshp/AmbientGuardian/issues/47). No recipient, text, external provider, device prompt or escalation is authorized here.
