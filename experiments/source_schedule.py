"""Reference trace for #20. Integer milliseconds only. No live runner or images."""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

CADENCE = MAX_AGE = 2_000
SOURCES = ("A", "B", "C")


@dataclass(frozen=True)
class Frame:
    generation: int
    sequence: int
    produced: int


@dataclass(frozen=True)
class Clock:
    """Virtual publisher clock. Publications do not depend on consumer requests."""
    start: int = 0
    period: int = 500
    restarts: tuple[int, ...] = ()

    def __post_init__(self):
        if (any(type(v) is not int for v in (self.start, self.period, *self.restarts))
                or self.period <= 0 or any(a >= b for a, b in pairwise((self.start, *self.restarts)))):
            raise ValueError("Use integer ticks, a positive period and strictly increasing generations")

    def frame(self, at):
        if at < self.start:
            raise ValueError("Clock has not started")
        generation = bisect_right(self.restarts, at)
        began = self.restarts[generation-1] if generation else self.start
        i = (at - began) // self.period
        return Frame(generation, i+1, began + i*self.period)


@dataclass(frozen=True)
class Reply:
    delay: int
    frame: Frame | None
    usable: bool = True


@dataclass(frozen=True)
class Slot:
    due: int
    outcome: str
    finished: int | None = None
    frame: Frame | None = None


def reference(start=0):
    return {"A": Clock(start, 500), "B": Clock(start, 250, (start+8_000,)), "C": Clock(start, 400)}


def scripted(source, due, clock):
    """Twenty-second invented challenge. Delays include processing time."""
    elapsed = due - clock.start
    frame = clock.frame(due)
    if source == "A" and elapsed == 2_000:
        return Reply(100, clock.frame(clock.start))  # Frozen response.
    if source == "B" and elapsed == 4_000:
        return Reply(5_100, frame)  # Still in flight as B restarts.
    if source == "C":
        if elapsed == 4_000:
            return Reply(2_001, frame)
        if elapsed == 10_000:
            return Reply(100, frame, usable=False)
        if elapsed == 14_000:
            return Reply(100, None)
        if elapsed == 18_000:
            return Reply(2_100, frame)
    return Reply(100, frame)


def _outcome(reply, due, finished, clock, prior):
    frame = reply.frame
    if frame is None:
        return "no_delivery"
    if frame.generation != clock.frame(finished).generation:
        return "wrong_generation"
    if not clock.start <= frame.produced <= due or frame != clock.frame(frame.produced):
        return "invalid_time_or_sequence"
    if prior and frame.generation == prior.generation and frame.sequence <= prior.sequence:
        return "duplicate_or_reversed"
    if finished - frame.produced > MAX_AGE:
        return "stale"
    return "usable" if reply.usable else "unusable"


def trace(start, end, clocks, respond=scripted):
    """One outstanding attempt per source. Never wait on one before scheduling a peer."""
    if type(start) is not int or type(end) is not int or end <= start or set(clocks) != set(SOURCES):
        raise ValueError("Expected a positive window and all three source clocks")
    rows = {key: [] for key in SOURCES}
    free, prior = {}, {}
    for due in range(start, end, CADENCE):
        for key in SOURCES:
            if free.get(key, start) > due:
                rows[key].append(Slot(due, "skipped"))
                continue
            clock = clocks[key]
            reply = respond(key, due, clock)
            if type(reply.delay) is not int or reply.delay < 0:
                raise ValueError("Use a nonnegative delivery delay in milliseconds")
            free[key] = finished = due + reply.delay
            if finished >= end:
                rows[key].append(Slot(due, "unfinished"))
                continue
            outcome = _outcome(reply, due, finished, clock, prior.get(key))
            if outcome in ("usable", "unusable"):
                prior[key] = reply.frame
            rows[key].append(Slot(due, outcome, finished, reply.frame))
    return rows


def summary(slots, start, end):
    """Spacing between usable completions including trial edges. No duration credit."""
    if [s.due for s in slots] != list(range(start, end, CADENCE)):
        raise ValueError("Expected exactly one slot per scheduled instant")
    counts = Counter(s.outcome for s in slots)
    instants = [start, *(s.finished for s in slots if s.outcome == "usable"), end]
    attempts = len(slots) - counts["skipped"]
    finished = attempts - counts["unfinished"]
    delivered = finished - counts["no_delivery"]
    return dict(scheduled=len(slots), attempted=attempts, skipped=counts["skipped"],
                unfinished=counts["unfinished"], completed=finished, delivered=delivered,
                usable=counts["usable"], rejected=delivered-counts["usable"],
                longest_gap_ms=max(b-a for a, b in pairwise(instants)), outcomes=dict(counts))


if __name__ == "__main__":
    for source, rows in trace(0, 20_000, reference()).items():
        print(source, summary(rows, 0, 20_000))
