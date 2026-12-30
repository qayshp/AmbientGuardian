# Compare three sources on the same schedule

**[M0B #20](https://github.com/qayshp/AmbientGuardian/issues/20).** The first experiment below is a virtual reference for accounting. Its timings and outcomes are invented. The [second experiment](#timed-computer-replay) measures a running desktop dashboard with public fixtures.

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

## Timed computer replay

Run the [computer experiment](clocked_replay.py) from the repository root using the host environment. It runs in the foreground for 20–1,800 seconds in multiples of ten. It uses three loopback sources with temporary credentials and a disposable database. Never use a live profile. The first command exercises [boundary cases](../tests/test_clocked_replay.py) without a long CI run.

```sh
python -m unittest discover -s tests -p test_clocked_replay.py -v
python -m experiments.clocked_replay --seconds 30 --challenge
python -m experiments.clocked_replay --seconds 1800
```

Each source advances by elapsed time at the rates above, including between requests. The published JPEG alternates every ten seconds between [walk and chelsea](../tests/fixtures/README.md) with B offset by one picture. The runner uses the dashboard's sampling, retry, NanoDet inference, room state, event storage and authenticated HTTP reads. It requests state and an event page every five seconds. It checks SQLite integrity after closing. The schedule is driven by a test loop so it can count every deadline and measure age at publication. The production supervisor, network, camera hardware and a rendered phone page are outside this run.

### Measured on December 29, 2026

Windows ARM64, Snapdragon X1P64100 (10 cores), Python 3.12.10, OpenCV 5.1.0, source `525b9b1`. Other development work on the computer could affect timings. The challenge took 30.009 s. It exercises the same failure types as the virtual trace with different delays to expose real timeout and retry behavior. All three had a usable person check in **each** ten-second window despite the losses.

| Source | Usable / scheduled | Longest gap | Where the other slots went |
| --- | ---: | ---: | --- |
| A | 14 / 15 | 3.881 s | One repeated frame. |
| B | 12 / 15 | 7.995 s | One stall with no delivery, one busy slot and one retry delay. The generation changed at 8 s. Its first new usable result arrived at 10.106 s. |
| C | 11 / 15 | 4.013 s | One stale frame, one synthetic low-contrast scene that could not support person detection, one HTTP 503 and one unfinished request at the deadline. |

All 12 viewer reads succeeded. Five events and five stills persisted in the temporary archive. A ten-second result indicator alone would hide the eight-second gap. Compare both delivered results and gaps. Fault outcomes vary with timing. A late timer, a retry and work still running at the end have different meanings.

The normal run lasted 1800.017 s. Each source returned 450 positives and 450 negatives with no skips, rejections or unfinished requests. Each delivered 30,388,050 JPEG bytes. All 720 viewer reads succeeded with a 95th percentile of 24 ms and maximum of 50 ms. SQLite passed its integrity check with 270 events, 270 stills and 10.64 MiB growth. The process averaged 12.47% of one core and reached 129.3 MiB sampled resident memory.

| Source | Usable / scheduled | 95th percentile to result | Oldest usable frame at result | Longest gap |
| --- | ---: | ---: | ---: | ---: |
| A | 900 / 900 | 124 ms | 259 ms | 2.172 s |
| B | 900 / 900 | 127 ms | 258 ms | 2.145 s |
| C | 900 / 900 | 128 ms | 266 ms | 2.152 s |

The process CPU figure uses one logical core as 100% and includes the fixtures and viewer. Memory is sampled every two seconds. The 95th percentile uses nearest rank among usable results measured from the scheduled tick. Payload bytes count completed JPEG responses only. The artificial pictures, transitions and loopback traffic cannot predict household accuracy, wireless usage, disk retention, power, thermals or uptime.

## Next comparison

[LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) alternates at most two inputs. Match all three publication clocks, deadlines, outages, model, images, viewer reads and writes before comparing the Portal with a computer. Report unmatched settings under the [capacity experiment](../docs/deployment-proposal.md#capacity-experiment). Verify clock visibility, heat, power and restart recovery separately in an approved physical trial. No host qualifies for M6 from these results.

## Before and after the fixture timestamp

Can a long request tell us how old the image actually is? Run `python -m experiments.request_delay` from the [host environment](../CONTRIBUTING.md#host-baseline). This [script](request_delay.py) adapts the [original #112 trial](https://github.com/qayshp/AmbientGuardian/issues/112#issuecomment-8197104152). Three loopback sources use the same [public walk photograph](../tests/fixtures/README.md) and a temporary archive. Each 60-second run polls them every two seconds and samples dashboard state every 173 ms plus both boundaries. One source has no added wait. The others wait 1.1 seconds just before or after stamping the image. They swap roles in the second run.

**December 29, 2026 · Windows ARM64, Python 3.12.10, OpenCV 5.1.0.** On `281af34` plus this script, all three sources delivered 30 usable results and 30 scene replies in 30 slots per run, each with 1,190,880 JPEG bytes per run. Paired times below are in milliseconds, first run / second run.

| Wait | Mean request | Median age bound at publication | Median elapsed from fixture timestamp to entry into room state | Current readings across both runs |
| --- | ---: | ---: | ---: | ---: |
| None | 7 / 7 | 93 / 92 | 93 / 78 | 664 of 696 |
| Before timestamp | 1,109 / 1,109 | 1,196 / 1,194 | 86 / 78 | 280 of 696 |
| After timestamp | 1,108 / 1,111 | 1,194 / 1,196 | 1,187 / 1,187 | 279 of 696 |

The two delayed sources look almost identical in the dashboard. Their median elapsed times differ by over a second. Both waits precede the first response header. Keep the conservative [age bound](../docs/coverage.md#where-a-frame-spends-its-two-seconds). Timing the first byte alone would still leave these cases ambiguous. The direct subtraction in `entry_ms` works because the publisher and reader share a monotonic clock in this test. A static photograph has no camera buffer and these measurements cannot locate delays on a real device.

## When a displayed reading expires

The [fixture comparison](display_cadence.py) recovers an earlier manual timing test. Run `python -m experiments.display_cadence` in its own process after [host setup](../CONTRIBUTING.md#host-baseline). Allow roughly 30 seconds. Three loopback publishers delay a bundled [upright photo](../tests/fixtures/README.md) by 450 ms and start with no archive. The fixture sets its production timestamp after the wait. The client's age bound includes the full request. After all three produce a positive, the test reads each source's displayed reason every 200 ms for ten seconds. It counts request starts in that window separately. If warmup fails, record that failure. No frame is captured from a real camera.

**December 29, 2026 · Windows ARM64, Python 3.12.10, OpenCV 5.1.0.** On `8332323` plus this fixture, repeating the comparison in reverse order gave the same counts for each of the three sources. These are observations on one computer, not thresholds for CI.

| Poll interval and request timeout | Requests per source | Positive display samples per source | Expired display samples per source |
| --- | ---: | ---: | ---: |
| 2 seconds | 5 | 36 of 50 | 14 of 50 |
| 1 second | 10 | 50 of 50 | 0 of 50 |

The [observation age limit](../hub/rooms.py) remained two seconds. A reading can expire before its replacement arrives even when the source is answering. Samples can repeat the same reading. They cannot establish usable-frame rate, occupancy duration or cause of a household gap. Changing [the host interval](../hub/dashboard.py) also changes the timeout and request load. The one-second run doubled request count. Keep this separate from [the tablet encoding study](#tablet-encoding-intervals), which holds polling fixed. Compare actual deadline misses and traffic before considering any live change.

## Tablet encoding intervals

The [ordinary Android callback](../android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java) can encode the first available image at least 1,000 ms after the previous start. A scene event can advance that deadline. Wide and hybrid modes follow separate rules. [#116](https://github.com/qayshp/AmbientGuardian/issues/116) asks whether the extra work of a shorter interval improves results with the same two-second polls.

As a first check, run this standard Python example. Each starting alignment is held through its complete repeating cycle. The output gives callbacks per second, minimum ms, actual interval in ms, encodes per second, polls per cycle and the minimum, mean and maximum cycle-average age across starting alignments in ms.

```python
from math import ceil, gcd
from statistics import mean

# Tick in thousandths of a frame. Poll every two seconds. Each phase
# is a different starting alignment. No events, losses, jitter or encode time.
for fps in (10, 15, 30):
    for minimum_ms in (1000, 750, 500):
        frames = ceil(fps * minimum_ms / 1000)
        step, poll = 1000 * frames, 2000 * fps
        cycle = step // gcd(step, poll)
        ages = [mean((phase + n * poll) % step for n in range(cycle)) / fps
                for phase in range(step)]
        print(fps, minimum_ms, round(step / fps, 2), round(fps / frames, 2), cycle,
              [round(stat(ages), 1) for stat in (min, mean, max)])
```

On December 29, 2026, against the policy in `124c432`, the 15 callbacks/s example gave mean ages of 500, 400 and about 267 ms with 1, 1.25 and 1.875 encodes/s respectively. At 10 callbacks/s a reader starting 100 ms after the first encode always sees 100 ms with either a 1,000 or 500 ms minimum. Halving that minimum doubles the number of encodes in this case with no age improvement.

These figures use equally weighted alignments and instantaneous encoding. They predict neither device costs nor usable replies. Next compare identical callback and request delays across candidates, including busy, restart, Stop and event cases. Keep both the poll interval and the age limit fixed. Separate [check and read outcomes](../docs/coverage.md#where-a-frame-spends-its-two-seconds) and report bytes independently of encode count.
