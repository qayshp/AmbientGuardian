"""Metadata-only room evidence for the supervised pilot. Times are hub-local."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import threading
import time
import unicodedata

from .events import Timeline
from .history import ArchiveSettingsError
from .night_checks import NightChecks


MAX_AGE_S = 2.0
GAP_CHECKS = 3
TIME_BASES = ("sensor-realtime", "image-delivery", "fixture-production")
TIMED_OUTCOMES = ("usable", "low_contrast", "arrival", "processing", "publication", "repeat")


@dataclass
class SourceHealth:
    """Session-only counters and gaps. Never infer power state."""
    last_reply: float | None = None
    last_recovery: float | None = None
    previous_gap: int = 0
    consecutive: int = 0
    longest: int = 0
    recoveries: int = 0
    backoff: int = 0
    retry_at: float | None = None
    losses: dict[str, int] = field(default_factory=dict)
    low_contrast_scene: int = 0
    stage_us: dict = field(default_factory=dict)

    def measure(self, reading, row, age_ms, delay_s):
        """Accumulate only settled, comparable timings. Never keep individual rows."""
        kind = "usable" if reading.status in ("positive", "negative") else reading.cause
        basis = row.get("time_basis")
        times = row.get("timings_ms")
        if kind not in TIMED_OUTCOMES or basis not in TIME_BASES or not isinstance(times, dict):
            return
        request, elapsed = times.get("request"), times.get("processing")
        # Core's processing clock starts before the request. Round the
        # cumulative boundaries once, then subtract to keep the sum additive.
        # The protocol accepts up to 18 decimal digits. Ignore invalid or
        # incomplete measurements without affecting the classification.
        if (not all(type(t) in (float, int) and 0 <= t < 10**18 for t in (request, elapsed, age_ms, delay_s))
                or not request <= elapsed <= age_ms):
            return
        sent, done, age = (round(t * 1000) for t in (request, elapsed, age_ms))
        buckets = self.stage_us.setdefault(basis, {})
        if kind not in buckets:
            buckets[kind] = dict(count=0, source_age=0, request=0, after_receipt=0, publication=0)
        sums = buckets[kind]
        sums["count"] += 1
        sums["source_age"] += age - done
        sums["request"] += sent
        sums["after_receipt"] += done - sent
        sums["publication"] += round(delay_s * 1_000_000)

    def missing(self, cause, *, deferred=False, retry_at=None):
        cause = "retry" if deferred else cause
        self.losses[cause] = self.losses.get(cause, 0) + 1
        self.consecutive += 1
        self.longest = max(self.longest, self.consecutive)
        self.backoff += int(deferred)
        self.retry_at = retry_at

    def received(self, now, *, low_contrast=False):
        self.low_contrast_scene += int(low_contrast)
        if self.consecutive >= GAP_CHECKS:
            self.recoveries += 1
            self.previous_gap = self.consecutive
            self.last_recovery = now
        self.last_reply = now
        self.consecutive = 0
        self.retry_at = None

    def snapshot(self, now, *, timings=False):
        def age(when):
            return None if when is None else max(0., now - when)
        result = dict(last_reply_s=age(self.last_reply), last_recovery_s=age(self.last_recovery),
                      last_gap_checks=self.previous_gap, consecutive=self.consecutive,
                      gap=self.consecutive >= GAP_CHECKS, longest=self.longest, recoveries=self.recoveries,
                      backoff=self.backoff, retry_in_s=None if self.retry_at is None else max(0., self.retry_at - now),
                      losses=self.losses.copy(), low_contrast_scene=self.low_contrast_scene)
        if timings:
            result["stage_us"] = {basis: {k: v.copy() for k, v in buckets.items()}
                                  for basis, buckets in self.stage_us.items()}
        return result


@dataclass
class SampleChecks:
    """Settled scheduler slots for one configuration. Never elapsed-time coverage."""
    total: int = 0
    person_usable: int = 0
    scene_received: int = 0
    missed: int = 0
    interrupted: int = 0

    def miss(self):
        self.total += 1
        self.missed += 1

    def cancel(self):
        self.total += 1
        self.interrupted += 1

    def observe(self, reading, scene):
        self.total += 1
        self.person_usable += reading.status in ("positive", "negative")
        self.scene_received += scene is True


def validate_settings(settings, expected_ids, *, persistent=False):
    """Normalize a full replacement, preserving the operator's source order."""
    ids = tuple(expected_ids)
    if not isinstance(settings, dict) or set(settings) != set(ids):
        raise ValueError("Settings must contain exactly the configured sources.")
    normalized = {}
    for source in ids:
        item = settings[source]
        if not isinstance(item, dict) or set(item) - {"event_images"} != {"label", "room", "enabled"}:
            raise ValueError("Each source needs a label, room and enabled flag.")
        if persistent and "event_images" not in item:
            raise ArchiveSettingsError("Restore explicit event_images consent for every source in settings.")
        if type(item["enabled"]) is not bool or type(item.get("event_images", False)) is not bool:
            raise ValueError("Enabled and event image settings must be true or false.")
        entry = {}
        for key in ("label", "room"):
            value = item[key]
            if not isinstance(value, str) or any(unicodedata.category(c).startswith("C") for c in value):
                raise ValueError("Labels and room names must be printable text.")
            value = value.strip()
            if not 1 <= len(value) <= 64:
                raise ValueError("Labels and room names must contain 1 to 64 characters.")
            entry[key] = value
        normalized[source] = dict(entry, enabled=item["enabled"], event_images=item.get("event_images", False))
    return normalized


@dataclass(frozen=True)
class Reading:
    observed: float
    age: float | None
    status: str
    reason: str
    cause: str = "other"

    def at(self, now):
        age = None if self.age is None else self.age + max(0., now - self.observed)
        if self.status in ("positive", "negative") and age > MAX_AGE_S:
            return "unknown", "Observation expired", age
        return self.status, self.reason, age


@dataclass(frozen=True)
class Sighting:
    room: str
    observed: float
    at: str


def _classify(row, now, cursor):
    raw_age = row.get("age_upper_ms")
    age = None
    if type(raw_age) in (float, int) and math.isfinite(raw_age) and raw_age >= 0:
        age = raw_age / 1000
    def unknown(reason, cause="other"):
        return Reading(now, age, "unknown", reason, cause), cursor

    def unhealthy():
        reasons = {"stale_frame": "Stale or repeated frame", "unusable_frame": "Unusable frame",
                   "unpaired": "Waiting for source pairing", "unauthorized": "Source authorization failed",
                   "camera_unavailable": "Camera unavailable", "source_unreachable": "Source unreachable",
                   "model_unavailable": "Detector unavailable"}
        # Only internal categories may reach counters. Never echo a node's error.
        health = row.get("health")
        if health == "stale_frame":
            stage = {"capture_did_not_advance": "repeat", "age_limit_exceeded": "arrival",
                     "expired_during_processing": "processing"}.get(row.get("error"), "stale")
            return unknown(reasons[health], stage)
        if row.get("error") == "low_contrast":
            return unknown("Too little contrast", "low_contrast")
        if health in reasons:
            return unknown(reasons[health], health)
        return unknown("Source health unknown")
    if row.get("freshness") != "fresh":
        if row.get("health") != "ok":
            return unhealthy()
        return unknown("Frame freshness unconfirmed")
    basis = row.get("time_basis")
    if basis not in TIME_BASES or age is None:
        return unknown("Frame timing unverified")
    session = row.get("session")
    seq, capture = row.get("sequence"), row.get("capture_elapsed_ms")
    if not isinstance(session, str) or not session or any(type(v) is not int or v < 0 for v in (seq, capture)):
        return unknown("Frame metadata unavailable")
    if cursor and session == cursor[0]:
        if seq <= cursor[1] or capture < cursor[2] or (basis == cursor[3] == "sensor-realtime" and capture == cursor[2]):
            return unknown("Stale or repeated frame", "repeat")
    cursor = (session, seq, capture, basis)
    if age > MAX_AGE_S:
        return unknown("Observation expired", "publication")
    if row.get("health") != "ok":
        return unhealthy()
    visible = row.get("person_visible")
    if type(visible) is not bool:
        return unknown("Detector result unknown")
    reason = "Person detected" if visible else "No person detected in this frame"
    return Reading(now, age, "positive" if visible else "negative", reason), cursor


class RoomState:
    """Each worker supplies its host-monotonic result time. Never compare device clocks."""
    def __init__(self, settings, now=None, history_path=None, *, confirmed_removals=(), expected_archive=None,
                 measure_night=False):
        self._persistent = history_path is not None
        self._settings = validate_settings(settings, settings, persistent=self._persistent)
        self._lock = threading.Lock()
        self._generations = dict.fromkeys(self._settings, 0)
        self._checks = {source: SampleChecks() for source in self._settings}
        self._night = NightChecks() if measure_night else None
        self._health = {source: SourceHealth() for source in self._settings}
        self._placement_since = {}
        self._readings = {}
        self._cursors = {}
        self._last = None
        self._round = 0
        self._pending = set()
        self._hits = {}
        self._confirmed_room = None
        self._timeline = Timeline(self._settings, time.monotonic() if now is None else now, history_path,
                                  confirmed_removals=confirmed_removals, expected_archive=expected_archive)
        self._scene_support = {}

    def configure(self, settings, now=None):
        with self._lock:
            updated = validate_settings(settings, self._settings, persistent=self._persistent)
            self._timeline.prepare_settings(updated)
            if updated != self._settings:
                if self._night:
                    self._night.clear()
                for source in self._pending:
                    self._checks[source].cancel()
                self._pending.clear()
                self._hits.clear()
                self._confirmed_room = None
            for source, item in updated.items():
                if self._settings[source] != item:
                    previous = self._settings[source]
                    changed_at = time.monotonic() if now is None else now
                    moved = (item["room"], item["enabled"]) != (previous["room"], previous["enabled"])
                    if moved:
                        self._placement_since[source] = changed_at
                    self._timeline.reconfigure(source, changed_at,
                                               purge=not item["event_images"] or not item["enabled"],
                                               reset_person=moved)
                    self._scene_support.pop(source, None)
                    self._generations[source] += 1
                    self._checks[source] = SampleChecks()
                    self._health[source] = SourceHealth()
                    self._readings.pop(source, None)
                    self._cursors.pop(source, None)
            self._settings = updated

    def prepare_settings(self, settings):
        """Complete a previous failed revocation before persisting a new opt-in."""
        with self._lock:
            self._timeline.prepare_settings(validate_settings(settings, self._settings, persistent=self._persistent))

    def generation(self, source_id):
        with self._lock:
            return self._generations[source_id]

    def enabled_generation(self, source_id):
        with self._lock:
            return self._generations[source_id] if self._settings[source_id]["enabled"] else None

    def begin_round(self, available, now=None, *, wall=None):
        """Start one common sampling interval. A busy source misses this interval."""
        with self._lock:
            now = time.monotonic() if now is None else now
            self._timeline.expire(now)
            # A pending request missed its previous slot. A busy worker may
            # also prevent a new request in the slot we are about to start.
            for source in self._pending:
                self._checks[source].miss()
                self._health[source].missing("deadline")
                self._readings[source] = Reading(now, None, "unknown", "Source missed its sampling deadline")
                self._scene_support.pop(source, None)
            if self._pending:
                # Missing peers settle as unknown. Preserve a still-fresh,
                # unambiguous sighting at its original time before the next round.
                self._finish_round(now)
            self._round += 1
            if self._night:
                self._night.begin(self._settings, now, time.time() if wall is None else wall)
            revisions = {}
            for source, item in self._settings.items():
                if not item["enabled"]:
                    continue
                if source in available:
                    revisions[source] = self._generations[source]
                else:
                    self._checks[source].miss()
                    self._health[source].missing("busy")
                    self._readings[source] = Reading(now, None, "unknown", "Source missed its sampling deadline")
                    self._scene_support.pop(source, None)
            self._pending = set(revisions)
            self._hits.clear()
            self._confirmed_room = None
            return self._round, revisions

    def _settle_reading(self, source, reading, now, wall):
        self._pending.remove(source)
        if reading.status == "positive":
            self._hits[source] = (reading, wall)
        if not self._pending:
            self._finish_round(now)

    def _finish_round(self, now):
        rooms = {self._settings[name]["room"] for name in self._hits}
        if len(rooms) != 1:
            return
        fresh = [hit for hit in self._hits.values() if hit[0].at(now)[0] == "positive"]
        if not fresh:
            return
        positive, original_wall = max(fresh, key=lambda hit: hit[0].observed)
        room = next(iter(rooms))
        self._confirmed_room = room
        stamp = datetime.fromtimestamp(original_wall, timezone.utc).isoformat(timespec="milliseconds")
        self._last = Sighting(room, positive.observed, stamp)

    def observe(self, source_id, row, *, poll_round, now=None, wall=None, generation=None, jpeg=None,
                retry_at=None, deferred=False, sampled_at=None):
        """Publish one result. Only a trusted frame may trigger an evidence fetch."""
        with self._lock:
            setting = self._settings[source_id]
            if not setting["enabled"] or (generation is not None and generation != self._generations[source_id]):
                return
            if poll_round != self._round or source_id not in self._pending:
                return  # A delayed worker cannot replace a newer round or publish after reconfiguration.
            now = time.monotonic() if now is None else now
            prev = self._readings.get(source_id)
            if prev and now < prev.observed:
                return
            previous_cursor = cursor = self._cursors.get(source_id)
            # Age through both route verification and waiting for this lock.
            # Use the same bound for event timestamps and last_seen eligibility.
            age = row.get("age_upper_ms")
            if sampled_at is not None and type(age) in (int, float) and age >= 0:
                row = dict(row, age_upper_ms=age + max(0., now - sampled_at) * 1000)
            if row.get("source_id", source_id) != source_id or row.get("version", 1) != 1:
                reading = Reading(now, None, "unknown", "Observation does not match the configured source")
            else:
                reading, cursor = _classify(row, now, cursor)
            # Even a newly requested frame may predate the assignment or re-enable.
            since = self._placement_since.get(source_id)
            before_move = (since is not None and reading.age is not None
                           and cursor != previous_cursor and now - reading.age < since)
            if before_move:
                reading = Reading(now, reading.age, "unknown", "Frame may predate current assignment")
            self._readings[source_id] = reading
            self._cursors[source_id] = cursor
            wall = time.time() if wall is None else wall
            trusted = (not before_move and cursor != previous_cursor
                       and reading.age is not None and reading.age <= MAX_AGE_S)
            self._scene_support[source_id] = row.get("scene_supported") if trusted else None
            self._checks[source_id].observe(reading, self._scene_support[source_id])
            if self._night:
                self._night.settle(source_id, reading, self._scene_support[source_id], cursor, wall)
            if reading.status in ("positive", "negative") or self._scene_support[source_id] is True:
                self._health[source_id].received(now, low_contrast=reading.cause == "low_contrast")
            else:
                self._health[source_id].missing(reading.cause, deferred=deferred, retry_at=retry_at)
            if sampled_at is not None:
                self._health[source_id].measure(reading, row, age, now - sampled_at)
            if trusted:
                self._timeline.observe(source_id, setting, row, reading.status, now, wall, jpeg)
            self._settle_reading(source_id, reading, now, wall)
            return trusted

    def available_images(self, keys):
        with self._lock:
            return self._timeline.available_images(keys)

    def event_image(self, key, now=None):
        with self._lock:
            return self._timeline.image(key, time.monotonic() if now is None else now)

    def event_page(self, *, before=None, room=None, kind=None, grouped=False, room_aliases=None, until=None):
        with self._lock:
            return self._timeline.page(time.monotonic(), before, room, kind, grouped=grouped, room_aliases=room_aliases,
                                       until=until)

    def event_window(self, start_ms, end_ms, *, with_checks=False):
        with self._lock:
            as_of_ms = int(time.time() * 1000)
            rows = self._timeline.window(time.monotonic(), start_ms, min(end_ms, as_of_ms + 1))
            result = rows, self._timeline.health(as_of_ms), as_of_ms
            if with_checks and self._night:
                return (*result, self._night.snapshot(self._settings, start_ms, end_ms))
            return result

    def report_scope(self):
        with self._lock:
            return self._timeline.archive.report_scope()

    def annual_since(self):
        with self._lock:
            return self._timeline.archive.annual_since

    def with_history(self, operation, *args):
        """Run only bounded local database work under the existing writer lock."""
        with self._lock:
            if self._timeline.archive is None:
                raise ValueError("History unavailable")
            return operation(self._timeline.archive, *args)

    def close(self):
        with self._lock:
            self._timeline.close()

    def claim_evidence(self, source, revision, now=None):
        with self._lock:
            settings = self._settings[source]
            if self._generations[source] == revision and settings["enabled"] and settings["event_images"]:
                return self._timeline.claim_evidence(source, time.monotonic() if now is None else now)
            return None

    def attach_evidence(self, key, reference, jpeg, now=None):
        with self._lock:
            self._timeline.attach(key, reference, jpeg, time.monotonic() if now is None else now)

    def snapshot(self, now=None, wall=None, *, timings=False):
        """A read never changes last_seen. Its age is time since the hub observed it."""
        with self._lock:
            now = time.monotonic() if now is None else now
            sources = []
            for source, setting in self._settings.items():
                if not setting["enabled"]:
                    status, reason, age = "disabled", "Excluded from pilot", None
                elif source in self._readings:
                    status, reason, age = self._readings[source].at(now)
                else:
                    status, reason, age = "unknown", "Waiting for first observation", None
                support = self._scene_support.get(source) if age is not None and age <= MAX_AGE_S else None
                sources.append(dict(id=source, **setting, status=status, reason=reason, age_s=age, scene_supported=support))
            rooms = {item["room"] for item in sources if item["status"] == "positive"}
            current = None
            if len(rooms) == 1:
                room = next(iter(rooms))
                if self._confirmed_room != room:
                    reason = "Waiting for matching camera observations"
                else:
                    current = room
                    reason = "Fresh detection in one room"
            elif rooms:
                reason = "Fresh detections in multiple rooms"
            elif not any(item["enabled"] for item in sources):
                reason = "No sources enabled"
            elif any(item["status"] == "unknown" for item in sources):
                reason = "Coverage incomplete. No fresh person detection."
            else:
                reason = "No person detected in the current views"
            last = self._last
            seen = None if last is None else dict(room=last.room, at=last.at, age_s=max(0., now - last.observed))
            return dict(current=dict(room=current, reason=reason), last_seen=seen, sources=sources,
                        **({"night_slots": {key: len(points) for key, points in self._night.points.items()}}
                           if self._night else {}),
                        source_health={key: value.snapshot(now, timings=timings) for key, value in self._health.items()
                                       if self._settings[key]["enabled"]},
                        sample_checks={key: vars(value).copy() for key, value in self._checks.items()
                                       if self._settings[key]["enabled"]},
                        events=self._timeline.snapshot(now), history=self._timeline.health())
