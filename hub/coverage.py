"""Measure explicit usable intervals independently for each source and capability."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


Key = tuple[str, str]  # (source_id, capability)
Span = tuple[datetime, datetime]


@dataclass(frozen=True)
class Coverage:
    """Elapsed window time, covered time and the partition of the window in UTC."""

    elapsed: timedelta
    covered: timedelta
    spans: tuple[Span, ...]
    gaps: tuple[Span, ...]


def _utc(instant: datetime) -> datetime:
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise ValueError("Coverage requires timezone-aware datetimes.")
    return instant.astimezone(timezone.utc)


def _bounds(span: Span) -> Span:
    # Convert before comparing or subtracting, including when both local times
    # share a timezone object but have different UTC offsets.
    start, end = map(_utc, span)
    if start > end:
        raise ValueError("Coverage interval ends before it begins.")
    return start, end


def _measure(start: datetime, end: datetime, intervals: Iterable[Span]) -> Coverage:
    spans: list[Span] = []
    gaps: list[Span] = []
    cursor = start
    for left, right in sorted(map(_bounds, intervals)):
        left, right = max(left, start), min(right, end)
        if left >= right or right <= cursor:
            continue
        if left > cursor:
            gaps.append((cursor, left))
        elif spans:
            left = spans.pop()[0]  # Extend the previous overlapping or adjacent span.
        spans.append((left, right))
        cursor = right
    if cursor < end:
        gaps.append((cursor, end))
    covered = sum((b - a for a, b in spans), timedelta())
    return Coverage(end - start, covered, tuple(spans), tuple(gaps))


def measure_coverage(window: Span, requested: Iterable[Key],
                     usable: Mapping[Key, Iterable[Span]]) -> dict[Key, Coverage | None]:
    """Clip and union half-open spans for the requested (source_id, capability) keys.

    A missing key returns None (unknown). A supplied empty iterable indicates
    zero covered time. Gaps say only that no supplied usable span covers them.
    Inputs must be timezone-aware. No validity is inferred from event timing.
    """
    start, end = _bounds(window)
    return {key: _measure(start, end, usable[key]) if key in usable else None
            for key in dict.fromkeys(requested)}
