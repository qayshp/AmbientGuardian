"""Experimental route candidates from explicit, timed evidence and measured coverage.

For synthetic evaluation with one configured passage and a fixed layout. The
caller must flag conflicting tracks and supply timing limits for that layout.
No candidate establishes identity, direction, intent or continuous presence.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .coverage import Coverage, Key, Span


def _utc(instant: datetime) -> datetime:
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise ValueError("An offset is required for every observation and window boundary.")
    return instant.astimezone(timezone.utc)


@dataclass(frozen=True)
class Observation:
    id: str
    source_id: str
    type: str
    at: datetime
    end: datetime | None = None
    ambiguous: bool = False

    def __post_init__(self):
        if not self.id or not self.source_id:
            raise ValueError("Every observation needs a stable ID and source.")
        start = _utc(self.at)
        if self.type == "occupancy":
            if self.end is None or _utc(self.end) <= start:
                raise ValueError("A measured occupancy interval needs a later end.")
        elif self.end is not None:
            raise ValueError("Only occupancy has a measured end.")


@dataclass(frozen=True)
class Candidate:
    evidence: tuple[Observation, ...]
    destinations: tuple[str, ...]

    @property
    def passage_interval(self) -> timedelta:
        """Time between sightings. Occupancy remains a separate source interval."""
        return _utc(self.evidence[-1].at) - _utc(self.evidence[0].at)


@dataclass(frozen=True)
class Grouping:
    starts: tuple[Candidate, ...]
    overlaps: tuple[Candidate, ...]
    unpaired: tuple[tuple[Observation, str], ...]


def _ordered(observations):
    unique = {}
    for row in observations:
        previous = unique.setdefault(row.id, row)
        if (previous != row or _utc(previous.at) != _utc(row.at)
                or row.end and _utc(previous.end) != _utc(row.end)):
            raise ValueError("Conflicting observations have the same ID.")
    return sorted(unique.values(), key=lambda row: (_utc(row.at), row.id))


def _blocked(rows, roles, coverage, conflicts, max_span, max_gap):
    if any(row.id in conflicts or row.ambiguous for row in rows):
        return "ambiguous"
    start, end = _utc(rows[0].at), _utc(rows[-1].at)
    if end - start > max_span or any(_utc(b.at) - _utc(a.end or a.at) > max_gap
                                     for a, b in zip(rows, rows[1:])):
        return "outside_timing_limits"
    for row in rows:
        capability = "person" if row.type == "person_detected" else "occupancy"
        if roles.get(row.source_id) != capability:
            return "unmapped_evidence"
        measured = coverage.get((row.source_id, capability))
        if measured is None:
            return "coverage_unknown"
        # Conservatively require a single usable span for every participating
        # source, including both passage timestamps. Spans are half-open.
        if not any(left <= start and end < right for left, right in measured.spans):
            return "coverage_gap"
    return None


def group_activity(observations: Iterable[Observation], *, window: Span, route: str,
                   destinations: Mapping[str, tuple[str, str]],
                   coverage: Mapping[Key, Coverage | None], max_span: timedelta,
                   max_gap: timedelta) -> Grouping:
    """Bracket destination evidence with successive sightings on the passage.

    Map destination source IDs to (room ID, "person" or "occupancy"). Supply
    the same surrounding observations and coverage for adjacent windows so a
    crossing candidate is counted only where it began. Unknown coverage and
    missing returns leave observations separate, with no invented duration.
    """
    begin, stop = map(_utc, window)
    if begin >= stop or min(max_span, max_gap) <= timedelta(0):
        raise ValueError("Expected a positive window and positive timing limits.")
    if not route or route in destinations or any(
            not room or cap not in ("person", "occupancy") for room, cap in destinations.values()):
        raise ValueError("Use distinct passage and destination sources with known capabilities.")
    roles = {source: cap for source, (_, cap) in destinations.items()}
    roles[route] = "person"
    ordered = _ordered(observations)
    anchors = [r for r in ordered if r.ambiguous or r.type in ("person_detected", "occupancy")]
    conflicts = set()
    # Do not resolve simultaneous detections or overlapping activity by ID order.
    active = None
    for row in anchors:
        if active and (_utc(row.at) == _utc(active.at) or _utc(row.at) < _utc(active.end or active.at)):
            conflicts.update((row.id, active.id))
        if active is None or _utc(row.end or row.at) >= _utc(active.end or active.at):
            active = row

    starts, overlaps, used, reasons = [], [], set(), {}
    first = None
    for index, row in enumerate(anchors):
        if row.source_id != route or row.type != "person_detected":
            continue
        if first is not None and index > first + 1:
            rows = anchors[first:index + 1]
            reason = _blocked(rows, roles, coverage, conflicts, max_span, max_gap)
            if reason is None:
                rooms = tuple(dict.fromkeys(destinations[r.source_id][0] for r in rows[1:-1]))
                candidate = Candidate(tuple(rows), rooms)
                if begin <= _utc(rows[0].at) < stop:
                    starts.append(candidate)
                elif _utc(rows[0].at) < begin <= _utc(row.at):
                    overlaps.append(candidate)
                used.update(r.id for r in rows)
                first = None  # A closing sighting cannot also start another candidate.
                continue
            reasons.update((r.id, reason) for r in rows)
        first = index

    unpaired = tuple((r, reasons.get(r.id, "unpaired")) for r in ordered
                     if r.id not in used and _utc(r.at) < stop
                     and (_utc(r.at) >= begin or (r.end is not None and _utc(r.end) > begin)))
    return Grouping(tuple(starts), tuple(overlaps), unpaired)
