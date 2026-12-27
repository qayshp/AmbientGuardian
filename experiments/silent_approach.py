"""Silent, pure NT-03 rehearsal. No clock reads, recipients, scheduler or sending."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def instant(stamp):
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("Resolve the local date, time and offset before replay")
    return stamp.astimezone(UTC)


@dataclass(frozen=True)
class Rule:
    start: datetime
    end: datetime
    source: str
    freshness: timedelta

    def __post_init__(self):
        if instant(self.start) >= instant(self.end) or not self.source or self.freshness <= timedelta():
            raise ValueError("Choose one resolved window, source and positive age limit")


@dataclass(frozen=True)
class Cue:
    key: str  # Fictional occurrence ID, stable across delivery and restart.
    at: datetime
    source: str = "passage"
    kind: str = "approach"
    ambiguous: bool = False


@dataclass(frozen=True)
class State:
    rule: Rule
    last: datetime | None = None
    seen: frozenset[str] = frozenset()
    result: str = "armed"
    first: str | None = None
    prior_gap: bool = False


def consider(state, received, cue=None, *, quiet=False, clock_ok=True, preceding_gap=False):
    """Replay one input. Save the returned state before considering another cue.

    Result 'would_prompt' is a test observation. No function here delivers it.
    A call with no cue only advances the simulated deadline.
    """
    if state.result != "armed":
        return state, "history_only"
    now = instant(received)
    if not clock_ok or (state.last is not None and now < state.last):
        return replace(state, result="check_clock"), "clock_uncertain"
    state = replace(state, last=now, prior_gap=state.prior_gap or preceding_gap)
    start, end = instant(state.rule.start), instant(state.rule.end)
    if now >= end:
        return replace(state, result="expired"), "history_only"
    if cue is None:
        return state, "waiting"
    if cue.source != state.rule.source or cue.kind != "approach":
        return state, "wrong_source_or_kind"
    if not cue.key:
        return state, "missing_id"
    if cue.key in state.seen:
        return state, "duplicate"
    state = replace(state, seen=state.seen | {cue.key})
    at = instant(cue.at)
    if at > now:
        return state, "future_observation"
    if at < start:
        return state, "outside_window"
    if now - at > state.rule.freshness:
        return state, "too_late"
    if cue.ambiguous:
        return state, "ambiguous"
    if quiet:
        return state, "quiet"
    return replace(state, result="decided", first=cue.key), "would_prompt"


def record(state, outcome):
    """Fictional acknowledgement path. Failure or cancellation never rearms."""
    allowed = {"armed": {"cancelled"}, "decided": {"failed", "accepted", "cancelled"},
               "accepted": {"acknowledged"}, "acknowledged": {"completed"}}
    if outcome == state.result:
        return state
    if outcome not in allowed.get(state.result, set()):
        raise ValueError("Unsupported transition in the silent example")
    return replace(state, result=outcome)


def exercise():
    """Score one short independent trace per hypothetical morning."""
    start = datetime(2030, 5, 2, 5, tzinfo=timezone(timedelta(hours=-7)))
    when = start + timedelta(hours=1, minutes=14)
    rule = Rule(start, start + timedelta(hours=5), "passage", timedelta(seconds=30))
    # Observers mark an intended approach independently. Blank marks mean
    # a different person or no approach. Gaps are scripted, disjoint minutes.
    # name, observed, cue, delay (s), preceding gap (min)
    examples = [
        ("prompt", True, Cue("one", when), 3, 0),
        ("delayed", True, Cue("two", when), 70, 0),
        ("wrong person", False, Cue("three", when), 6, 0),
        ("ambiguous", True, Cue("four", when, ambiguous=True), 2, 0),
        ("light spill", False, Cue("five", when, kind="light"), 3, 0),
        ("after gap", True, Cue("six", when), 8, 4),
        ("offline", True, None, 0, 10),
    ]
    matches, misses, extras, unknown = [], [], [], 0
    for name, observed, cue, delay, gap in examples:
        _, reason = consider(State(rule), when + timedelta(seconds=delay), cue, preceding_gap=gap > 0)
        decision = reason == "would_prompt"
        if decision and observed:
            matches.append((name, delay))
        elif observed:
            misses.append(name)
        elif decision:
            extras.append(name)
        unknown += gap
    return dict(match_delay_seconds=matches, misses=misses, extras=extras, unknown_minutes=unknown)


if __name__ == "__main__":
    print("Invented examples only", exercise())
