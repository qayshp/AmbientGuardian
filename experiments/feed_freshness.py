"""Compare settled slots with what a point-in-time dashboard read can still use.

Pass snapshots from a single worker directly, without recording responses. No
camera requests, client credentials or event processing belong in this helper.
"""
from collections import Counter
from math import floor, ceil, isfinite

from hub.rooms import MAX_AGE_S, TIME_BASES, TIMED_OUTCOMES


def _stages(totals):
    """Freeze just the bounded operator counters. Discard any unrelated fields."""
    keys = ("count", "source_age", "request", "after_receipt", "publication")
    values = {}
    for basis in TIME_BASES:
        for kind in TIMED_OUTCOMES:
            bucket = totals.get(basis, {}).get(kind)
            if bucket is not None:
                counters = {name: bucket[name] for name in keys}
                if any(type(c) is not int or c < 0 for c in counters.values()):
                    raise ValueError("Invalid timing totals")
                values[basis, kind] = counters
    return values


def _averages(first, last):
    result = {}
    for (basis, kind), totals in last.items():
        baseline = first.get((basis, kind), {})
        delta = {k: v - baseline.get(k, 0) for k, v in totals.items()}
        count = delta.pop("count")
        if count:
            means = {k: round(v / (count * 1000), 2) for k, v in delta.items()}
            result.setdefault(basis, {})[kind] = dict(count=count, **means)
    return result


def _percentile(histogram, fraction):
    # Interpolate between ranks as in statistics.quantiles(method="inclusive"),
    # without expanding the histogram into an unbounded list.
    if not histogram:
        return None
    pos = (sum(histogram.values()) - 1) * fraction
    lo, hi = floor(pos), ceil(pos)
    seen = 0
    for value in sorted(histogram):
        if seen <= lo:
            left = value
        seen += histogram[value]
        if seen > hi:
            return round(left + (value - left) * (pos - lo))


class _Source:
    def __init__(self):
        self.first = self.previous = None
        self.initial_stages = self.stages = None
        self.reads = Counter(current=0, expired=0, low_contrast=0, other=0)
        self.ages = Counter()  # One bin per possible millisecond, no sequence of observations.

    def observe(self, row, checks, health):
        counts = tuple(checks[k] for k in ("total", "person_usable", "scene_received"))
        if any(type(n) is not int or n < 0 for n in counts):
            raise ValueError("Invalid check counters")
        delta = [a - b for a, b in zip(counts, self.previous or (0, 0, 0))]
        if min(delta) < 0 or max(delta) > delta[0]:
            raise ValueError("Invalid or reset check counters")
        stages = _stages(health["stage_us"]) if "stage_us" in health else None
        if self.previous is None:
            self.initial_stages = stages
        elif (stages is None) != (self.stages is None):
            raise ValueError("Timing availability changed")
        elif stages is not None:
            if any(key not in stages or any(stages[key][k] < v for k, v in bucket.items())
                   for key, bucket in self.stages.items()):
                raise ValueError("Timing counters reset")
            measured = sum(v["count"] - self.stages.get(k, {}).get("count", 0) for k, v in stages.items())
            if measured > delta[0]:
                raise ValueError("More timings than checks")
        self.stages = stages
        advanced = self.previous is not None and delta[0] > 0
        self.first = self.first or counts
        self.previous = counts

        # Never distinguish a positive from a negative or consult room events.
        # "Observation expired" is also the rejection reason when a frame
        # was already late at publication. Only a successful reply resets
        # consecutive losses and shares the timestamp used by last_reply_s.
        if row["status"] in ("positive", "negative"):
            kind = "current"
        elif (row.get("reason") == "Observation expired" and not health["consecutive"]
              and health.get("last_reply_s") is not None):
            kind = "expired"
        elif row.get("reason") == "Too little contrast":
            kind = "low_contrast"
        else:
            kind = "other"
        self.reads[kind] += 1
        if not advanced or kind not in ("current", "expired"):
            return
        age, since = row.get("age_s"), health.get("last_reply_s")
        if health["consecutive"] or not all(type(x) in (float, int) and isfinite(x) and x >= 0
                                            for x in (age, since)):
            return
        # Both ages advance on the same monotonic clock since publication.
        # Count only the latest observed result, even when several slots elapsed.
        initial = age - since
        if -1e-9 <= initial <= MAX_AGE_S + 1e-9:
            self.ages[round(initial * 1000)] += 1

    def summary(self):
        slots, person, scene = [a - b for a, b in zip(self.previous, self.first)]
        result = dict(slots=slots, person_usable=person, scene_received=scene,
                      reads=dict(self.reads), timed=sum(self.ages.values()),
                      age_median_ms=_percentile(self.ages, .5),
                      age_p90_ms=_percentile(self.ages, .9))
        if self.stages is not None:
            result["stage_mean_ms"] = _averages(self.initial_stages, self.stages)
        return result


class FreshnessWindow:
    """One uninterrupted, fixed-roster run. Discard the window on error."""
    def __init__(self):
        self._signature = None
        self._sources = []

    def observe(self, state):
        rows = [r for r in state["sources"] if r["enabled"]]
        ids = tuple(r["id"] for r in rows)
        signature = state["settings_version"], ids
        if self._signature is None:
            if not ids or len(set(ids)) != len(ids):
                raise ValueError("Expected distinct enabled sources")
            self._signature = signature
            self._sources = [_Source() for _ in ids]
        elif signature != self._signature:
            raise ValueError("Start another window after a settings or roster change")
        for source, row, key in zip(self._sources, rows, ids):
            source.observe(row, state["sample_checks"][key], state["source_health"][key])

    def summary(self):
        """Anonymous aggregates in enabled-source order. No labels, IDs or sample data."""
        return [source.summary() for source in self._sources]
