"""SPIKE-6. How much can an identical event log and counter delta hide?"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from itertools import groupby

from hub.coverage import measure_coverage
from hub.rooms import Reading, SampleChecks

STEP = 2
END = 30 * 60
PASSAGE = (8 * 60, 14 * 60)
REPLIES_MISSED = (2 * 60, 3 * 60)
SCHEDULER_STOPPED = (16 * 60, 16 * 60 + 36)
CLOCK = datetime(2030, 1, 1, 1, tzinfo=timezone.utc)


def contains(window, t):
    return window[0] <= t < window[1]


def example(person_loss):
    """Observe a different room during the same two invented passage sightings.

    All facts are scripted. A scheduler stall makes no settled slot. A simulated
    deadline miss settles one. A valid scene reply can survive person loss.
    """
    events, slots = [], []
    checks = SampleChecks()
    for t in range(0, END, STEP):
        if contains(SCHEDULER_STOPPED, t):
            slots.append("not scheduled")
        elif contains(REPLIES_MISSED, t):
            checks.miss()
            slots.append("deadline missed")
        elif contains(person_loss, t):
            checks.observe(Reading(t, None, "unknown", "low contrast"), True)
            slots.append("scene only")
        else:
            positive = t == 60
            checks.observe(Reading(t, 0, "positive" if positive else "negative", "fixture"), True)
            if positive:
                events.append((t, "person_detected"))
            slots.append("person and scene")
    runs = []
    step = 0
    for kind, grouped in groupby(slots):
        count = sum(1 for _ in grouped)
        runs.append((step, count, kind))
        step += count
    return events, checks, runs


def count_slots(runs, window):
    """Count points. Each run stores the first slot index, length and outcome."""
    return Counter(reason for first, length, reason in runs for i in range(first, first + length)
                   if contains(window, i * STEP))


def coverage():
    """Only the fictional reference sensor supplies explicit validity periods."""
    def at(second):
        return CLOCK + timedelta(seconds=second)

    person, scene = ("camera", "person"), ("camera", "scene")
    trigger, reference = ("door", "trigger"), ("reference", "availability")
    bounds = at(0), at(END)
    gap_start, gap_end = map(at, SCHEDULER_STOPPED)
    return measure_coverage(bounds, [person, scene, trigger, reference],
                            {reference: [(bounds[0], gap_start), (gap_end, bounds[1])]})


def storage(sources=3, days=15, cadence=STEP):
    """Illustrative bytes before database, index, journal or backup costs."""
    if any(type(v) is not int or v < 1 for v in (sources, days, cadence)) or 60 % cadence:
        raise ValueError("Use positive integers and a cadence dividing a minute")
    minutes = sources * days * 1440
    return {"30-minute counters at 128 B": minutes // 30 * 128,
            "minute blocks at 128 B": minutes * 128,
            "minute blocks at 256 B": minutes * 256,
            "worst case runs at 128 B": minutes * (60 // cadence) * 128}


if __name__ == "__main__":
    for label, gap in [("A", PASSAGE), ("B", (20 * 60, 26 * 60))]:
        events, checks, runs = example(gap)
        print(label, events, checks)
        print("  Other room during passage interval", dict(count_slots(runs, PASSAGE)))
        print("  Runs of consecutive slot labels", len(runs))
    for key, record in coverage().items():
        print(key, "time unknown" if record is None else record.covered)
    for policy, size in storage().items():
        print(policy, f"{size:,} B, {size / 1024**2:.2f} MiB")
