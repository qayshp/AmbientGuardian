# Compare three sources on the same schedule

**[M0B #20](https://github.com/qayshp/AmbientGuardian/issues/20) · first step.** This is a reference for accounting. It creates no processes, images, connections, alarms or background jobs. All timings and outcomes are invented. No device has been benchmarked by this script.

From the [host environment](../CONTRIBUTING.md#host-baseline), run `python -m experiments.source_schedule` for the challenge and `python -m unittest discover -s tests -p test_source_schedule.py -v` for the [independent expectations](../tests/test_source_schedule.py). All seven tests passed on Windows on 2026-12-26 UTC against `9b25693` plus [this experiment](source_schedule.py).

## Counting rules

- Request at the start and every 2,000 ms strictly before the end. One occupied worker skips only that source's next request. Completions at a tick free the worker before the next request. Completions at or beyond the trial end are unfinished. Do not look at a later result when grading the trial. A 2,100 ms response in a 2,000 ms trial gives one attempt, one unfinished and zero skips.
- Per source, scheduled equals attempts plus skips. Attempts equal completed plus unfinished. A completed failure without a frame counts as no delivery. Deliveries equal usable plus rejected. A distinct but unusable frame still advances the stream cursor.
- The simulated publishers emit every 500, 250 and 400 ms independently. Their generation and sequence follow their own clocks. A reply uses a publication available at request time. Reject obsolete generations, inconsistent timestamps and sequences, duplicate or reversed frames, age **above** 2,000 ms at completion, then unusable observations. The first applicable reason wins. Completions with an eligible age exactly at the bound qualify only inside the trial.
- Longest gap is the largest spacing between usable completions including both trial edges, or the full trial when none were usable. This does not establish elapsed coverage. A real runner must align clock generations and bound uncertainty before comparing ages.

## Twenty-second challenge

| Source | Scheduled | Attempts | Skips | Unfinished | Completed | Delivered | Usable | Longest spacing | What happened |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 10 | 10 | 0 | 0 | 10 | 10 | 9 | 4 s | Frozen response at 2 s. |
| B | 10 | 8 | 2 | 0 | 8 | 8 | 7 | 8 s | An old response spans a restart. Two slots pass while busy. The next attempt accepts generation 1, sequence 9. |
| C | 10 | 9 | 1 | 1 | 8 | 7 | 5 | 6 s | Stale and busy, then an unusable frame, no delivery and a final overrun. |

In a separate normal 30-minute **virtual** trace all three sources return 900 usable results each. Making B busy for the whole challenge leaves the A and C traces identical.

## Next comparison

At the inspected revision [fixture.py](../hub/fixture.py) advances its sequence with requests, [bench.py](../hub/bench.py) samples a single target and [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) alternates at most two inputs. None measures this workload. Replay the same publication trace with the same [public images](../tests/fixtures/README.md), detector, authenticated viewer load, isolated writes and outage plan on candidate hosts. Report resource use, actual gaps, latency, recovery and non-comparable settings under the [capacity experiment](../docs/deployment-proposal.md#capacity-experiment). Separately authorize any physical trial. No capacity winner, continuous availability or M6 pass follows from the reference trace.
