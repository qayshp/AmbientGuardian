"""Serve the local caregiver dashboard and its private event history on loopback."""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import tempfile
import threading
import time
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from . import nightly_numbers as numbers
from .core import Camera, SourceError
from .corrections import CorrectionError, validate as validate_correction
from .events import WindowTooLarge
from .fixture import fixture_node
from .guardianhub import detector_for
from .history import ArchiveSettingsError, unique_fields
from .leases import lease, writer_path
from .night import legacy_report
from .pairing import Binding, dashboard_sources
from .passage import Route, analyze, describe
from .morning import period, window
from .night_checks import camera_checks
from . import trip_history
from .outing_reviews import validate as validate_outing
from .still_review import StillReview
from .story import build
from .week import comparison
from .report_store import MorningReports
from .rooms import RoomState, validate_settings
from .viewer_auth import AuthError, PASSKEY_ROUTES, ViewerAuth, browser_binding


ROOT = Path(__file__).resolve().parents[1]
WEB = Path(__file__).resolve().parent / "web"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/snapshot.js": ("snapshot.js", "text/javascript; charset=utf-8"),
          "/briefing.js": ("briefing.js", "text/javascript; charset=utf-8"),
          "/numbers.js": ("numbers.js", "text/javascript; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8")}
MAX_BODY = 16_384
INTERVAL = 2.0
MAX_AGE_MS = 2000
RETRY_BASE = 2.
RETRY_CAP = 30.


@dataclass(frozen=True)
class Retry:
    revision: int
    after: float
    delay: float
    health: str


def private_directory():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "AmbientGuardian" / "dashboard"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "ambientguardian"


def private_path(path):
    path = path.expanduser().resolve()
    if path.is_relative_to(ROOT):
        raise ValueError("Keep dashboard credentials and settings outside the repository.")
    return path


def viewer_token(path):
    """Publish a newly generated credential without overwriting an existing one."""
    path = private_path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="ascii",
                                         delete=False) as f:
            temp = Path(f.name)
            try:
                f.write(secrets.token_urlsafe(32) + "\n")
                f.flush()
                os.fsync(f.fileno())
            except BaseException:
                f.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            os.link(temp, path)
        except FileExistsError:
            pass  # A concurrent launcher finished pairing first.
        finally:
            temp.unlink(missing_ok=True)
    return check_token(path.read_text(encoding="ascii").strip())


def check_token(value):
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,256}", value):
        raise ValueError("The viewer token must be 32–256 printable token characters.")
    return value


def settings_from_document(document, ids, *, editing=False, persistent=False):
    if not isinstance(document, dict) or not isinstance(document.get("sources"), list):
        raise ValueError("A settings document must contain a sources list.")
    extra = "merge_room" if editing else "room_aliases"
    if set(document) - {"sources", "version", "rooms", extra}:
        raise ValueError("Unexpected settings field.")
    result = {}
    for entry in document["sources"]:
        if not isinstance(entry, dict) or set(entry) - {"event_images"} != {"id", "label", "room", "enabled"}:
            raise ValueError("Each source needs id, label, room and enabled.")
        name = entry["id"]
        if not isinstance(name, str) or name in result:
            raise ValueError("Source IDs must be unique.")
        result[name] = {key: value for key, value in entry.items() if key != "id"}
    return validate_settings(result, ids, persistent=persistent)


def room_names(document):
    rooms = document.get("rooms", {})
    if not isinstance(rooms, dict):
        raise ValueError("Room names must be keyed by stable room IDs.")
    return {room_text(key, is_id=True): room_text(name) for key, name in rooms.items()}


def room_text(value, *, is_id=False):
    if not isinstance(value, str) or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Room IDs and names must be printable text.")
    trimmed = value.strip()
    if not 1 <= len(trimmed) <= 64 or (is_id and trimmed != value):
        raise ValueError("Room IDs and names must contain 1 to 64 characters.")
    return trimmed


def room_aliases(document, rooms):
    raw = document.get("room_aliases", {})
    if not isinstance(raw, dict):
        raise ValueError("Room aliases must be keyed by stable room IDs.")
    aliases = {room_text(key, is_id=True): room_text(target, is_id=True) for key, target in raw.items()}
    if set(aliases) - rooms.keys() or any(target not in rooms or target in aliases for target in aliases.values()):
        raise ValueError("Room aliases must point directly to an existing room.")
    return aliases


def merge_room_aliases(aliases, rooms, action):
    if not isinstance(action, dict) or action.keys() != {"from", "into"}:
        raise ValueError("Choose the room to merge and the room to keep.")
    source = room_text(action["from"], is_id=True)
    target = room_text(action["into"], is_id=True)
    if source == target or any(room not in rooms or room in aliases for room in (source, target)):
        raise ValueError("Choose two distinct rooms that have not already been merged.")
    updated = {old: target if current == source else current for old, current in aliases.items()}
    updated[source] = target
    return updated


def write_settings(path, settings, rooms, aliases):
    data = {"sources": [{"id": key, **entry} for key, entry in settings.items()], "rooms": rooms}
    if aliases:
        data["room_aliases"] = aliases
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    tmp = Path(f.name)
    try:
        with f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class VersionConflict(Exception):
    pass


class Dashboard:
    def __init__(self, sources, path, demo, *, history_path=None, confirmed_removals=(), morning_reports=False,
                 morning_route=None, expected_archive=None, nightly_history_from=None):
        self.sources = sources
        self.ids = tuple(source[0] for source in sources)
        self.path = private_path(path)
        self.demo = demo
        self.lock = threading.RLock()
        self.image_workers = {}
        self.last_round = None
        self.retries = {}
        self.bindings = {name: token for name, _, token in sources if isinstance(token, Binding)}
        self.persistent = history_path is not None
        if expected_archive is not None and not self.persistent:
            raise ArchiveSettingsError("A supervised dashboard needs an existing archive.")
        if morning_route is not None and (not self.persistent or not isinstance(morning_route, Route)):
            raise ValueError("Passage review requires an explicit route and persistent history.")
        self.morning_route = morning_route
        if morning_reports and not self.persistent:
            raise ValueError("Automatic morning reports require a persistent archive.")
        if self.persistent:
            history_path = private_path(history_path)
        if confirmed_removals and (not self.persistent or not history_path.is_file()):
            raise ArchiveSettingsError("Confirm source removal only against an existing archive.")
        if len(set(self.ids)) != len(self.ids):
            raise ArchiveSettingsError("Use a unique ID for each configured source.")
        document = {}
        if self.path.exists():
            try:
                document = json.loads(self.path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
                initial = settings_from_document(document, self.ids, persistent=self.persistent)
            except ValueError as error:
                raise ArchiveSettingsError(
                    "Restore valid settings matching every source ID, including explicit enabled "
                    "and event_images booleans. See hub/README.md, Archive safety.") from error
        else:
            if expected_archive is not None or (self.persistent and history_path.exists() and history_path.stat().st_size):
                raise ArchiveSettingsError(
                    "Existing history requires its matching settings file. Restore it before restarting.")
            initial = {name: {"label": f"Camera {i+1}", "room": f"Room {chr(65+i)}", "enabled": i < 2,
                              "event_images": demo}
                       for i, name in enumerate(self.ids)}
            if self.persistent:
                write_settings(self.path, initial, {}, {})
        self.rooms = {item["room"]: item["room"] for item in initial.values()} | room_names(document)
        self.room_aliases = room_aliases(document, self.rooms)
        for source in initial.values():
            source["room"] = self.room_aliases.get(source["room"], source["room"])
        self.settings = initial
        self.measure_night = bool(morning_reports and morning_route and morning_route.other_room)
        self.numbers_enabled = nightly_history_from is not None
        self.numbers_problem = False
        self.numbers_revision = None
        self.numbers_pause = False
        if self.numbers_enabled:
            if not self.measure_night:
                raise ValueError("Compact history needs verified three-room reports")
            self.numbers_first = numbers.day_of(nightly_history_from)
        self.state = RoomState(initial, history_path=history_path, confirmed_removals=confirmed_removals,
                               expected_archive=expected_archive, measure_night=self.measure_night)
        self.reports = (MorningReports(history_path, self.state.report_scope(), annual_since=self.state.annual_since())
                        if morning_reports else None)
        # Discover legacy rooms that only exist in history once per startup.
        # Events created by the running hub always refer to a configured room.
        for room in self.state.event_page()["rooms"]:
            self.rooms.setdefault(room, room)
        self.version = self.revision(initial, self.rooms, self.room_aliases)
        if self.numbers_enabled:
            if self.state.annual_since() is None:
                self.state.close()
                raise ValueError("Enable annual history before opting into compact numbers")
            try:
                self.numbers_revision = self.state.with_history(numbers.open_numbers, self.numbers_first, self._placement())
            except (ValueError, TypeError, KeyError, RecursionError, OSError, sqlite3.Error):
                self.numbers_problem = True  # Never sacrifice collection for a comparison.

    @staticmethod
    def revision(settings, rooms, aliases):
        encoded = json.dumps({"sources": settings, "rooms": rooms, "room_aliases": aliases},
                             sort_keys=True, ensure_ascii=True).encode()
        return hashlib.sha256(encoded).hexdigest()

    def snapshot(self, *, timings=False):
        with self.lock:
            return {**self.state.snapshot(timings=timings), "rooms": dict(self.rooms), "demo": self.demo,
                    "morning_reports": self.reports.status() if self.reports else None,
                    "room_aliases": dict(self.room_aliases),
                    "settings_version": self.version}

    def event_page(self, **filters):
        with self.lock:
            return self.state.event_page(**filters, room_aliases=self.room_aliases)

    def morning_snapshot(self, start_ms, end_ms):
        return self.overnight(start_ms, end_ms, automatic=True)

    def overnight(self, start_ms, end_ms, *, automatic=False):
        with self.lock:
            rows, history, as_of_ms, *checks = self.state.event_window(
                start_ms, end_ms, with_checks=automatic and self.measure_night)
            labels = {key: item["label"] for key, item in self.settings.items()}
            rooms, aliases, version = self.rooms.copy(), self.room_aliases.copy(), self.version
        report = dict(legacy_report(rows, labels, rooms, aliases), history=history,
                      settings_version=version, as_of_ms=as_of_ms)
        if self.morning_route:
            review = analyze(report, start_ms, end_ms, self.morning_route, rooms, aliases)
            if checks:
                extra = camera_checks(self.morning_route, rooms, aliases, checks[0], start_ms, end_ms)
                if extra:
                    keys, quality = extra
                    report["bathroom_review"] = quality
                    report["story"] = build(report, start_ms, end_ms, keys, quality, checks[0])
            report["passage_review"] = describe(review, start_ms, end_ms, sampled="bathroom_review" in report)
        return report

    def morning_context(self, key, change=None, *, include_stills=True, outing=None, direction_token=None,
                        direction_change=None):
        """Bind the comparison and any correction to a verified, unexpired download."""
        if direction_change is not None:
            trip_history.validate(key, direction_change)
            if change is not None or outing is not None or direction_token is not None or not include_stills:
                raise CorrectionError(400)
        if change is not None:
            validate_correction(change)
        if outing is not None:
            validate_outing(key, outing)
            if change is not None:
                raise CorrectionError(400)
        data = self.reports.download(key) if self.reports and self.measure_night else None
        if not data or b"\nCamera checks | Hub local time\n" not in data:
            return None
        start, end = window(date.fromisoformat(key))
        copy = data.decode("utf-8")
        if not copy.startswith("AmbientGuardian | Overnight activity\n" + period(start, end) + "\n"):
            return None
        with self.lock:
            rooms, aliases = self.rooms.copy(), self.room_aliases.copy()
        known = self.reports.status()["mornings"]

        def saved(day):
            if day == key:
                return copy
            if day in known:
                blob = self.reports.download(day)
                if not blob:
                    raise ValueError("Saved report unavailable")
                return blob.decode("utf-8")

        def read(a, b):
            rows, health, as_of = self.state.event_window(a, b)
            return dict(legacy_report(rows, {}, rooms, aliases), history=health, as_of_ms=as_of)

        def layout(a, b):
            return camera_checks(self.morning_route, rooms, aliases, {}, a, b)

        photos = include_stills and change is None and outing is None
        catalogs = {} if direction_token is None else None
        morning_catalogs = {} if direction_token is None else None
        plans = [] if photos else None
        morning_plans = [] if photos else None
        result = comparison(date.fromisoformat(key), read, saved, layout,
                            available=self.state.available_images if photos else None,
                            plans=plans, selected_only=direction_token is not None or direction_change is not None,
                            catalogs=catalogs, morning_plans=morning_plans, morning_catalogs=morning_catalogs)
        if direction_token is not None:
            return next((p for p in [*(plans or ()), *(morning_plans or ())]
                         if p.token == direction_token), None)
        if plans:
            result["directionChecks"] = [p.offer() for p in plans]
        if morning_plans:
            result["morningDirectionChecks"] = [p.offer() for p in morning_plans]
        result.update(date=key, digest=hashlib.sha256(data).hexdigest())
        now = int(time.time() * 1000)
        if direction_change is None:
            self.reports.corrections(result, now, change)
        outing_morning = bool(outing and outing.get("window") == "morning")
        if outing_morning:
            self.reports.outings(result, now)
            self.reports.morning_outings(result, now, outing)
        else:
            self.reports.outings(result, now, outing)
            if outing is None:
                self.reports.morning_outings(result, now)
        if outing is None and change is None:
            self.reports.trip_history(result, catalogs, now, images=photos,
                                      change=direction_change if direction_change and direction_change.get("window") != "morning" else None,
                                      plans=plans)
            self.reports.morning_trip_history(result, morning_catalogs, now, images=photos,
                                              change=direction_change if direction_change and direction_change.get("window") == "morning" else None,
                                              plans=morning_plans or () if photos else ())
        if direction_change is not None:
            if direction_change.get("window") == "morning":
                return {k: result[k] for k in ("date", "digest", "morningTripHistory") if k in result}
            return {k: result[k] for k in ("date", "digest", "tripHistory")}
        return result

    def _placement(self):
        return numbers.placement(self.morning_route, self.settings, self.room_aliases)

    def collect_numbers(self):
        """A bounded follow-up to a successful morning report. Never touch photo payloads."""
        if not self.numbers_enabled:
            return False
        try:
            if self.numbers_problem or self.numbers_pause:
                with self.lock:
                    if self.numbers_pause:
                        self.state.with_history(numbers.observe_placement, None)
                        self.numbers_pause = False
                    self.numbers_revision = self.state.with_history(numbers.open_numbers, self.numbers_first,
                                                                    self._placement())
            status = self.reports.status()
            if status["status"] != "ready":
                return False
            pending = self.state.with_history(numbers.pending, status["mornings"])
            if not pending:
                self.numbers_problem = False
                return False
            key, revision, waiting = pending
            day = numbers.day_of(key)
            start, end = window(day)
            text = self.reports.download(key)
            if not text:
                raise ValueError("Unverified source report")
            view = self.overnight(start, end)
            values = numbers.measure(day, view, text.decode("utf8"), self.morning_route.since_ms)
            if self.reports.download(key) != text:
                raise ValueError("Source report changed")
            with self.lock:
                if self.numbers_pause:
                    raise numbers.Changed
                self.numbers_revision = self.state.with_history(numbers.append, key, values, revision)
                self.numbers_problem = False
            return waiting > 1
        except numbers.Changed:
            return False  # A concurrent change invalidated this pass.
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, OSError, sqlite3.Error):
            self.numbers_problem = True
            return False

    def movement_history(self, day=None, *, change=None):
        if not self.numbers_enabled:
            raise CorrectionError(404)
        with self.lock:
            if change is not None:
                if (set(change) != {"action", "revision"} or change["action"] not in ("clear", "restart")
                        or not isinstance(change["revision"], str)
                        or not re.fullmatch("[a-f0-9]{32}", change["revision"])):
                    raise CorrectionError(400)
                result = self.state.with_history(numbers.manage, change["action"], change["revision"],
                                                 self._placement(), int(time.time()*1000))
                self.numbers_problem = False
                self.numbers_pause = False
                self.numbers_revision = result["revision"]
            else:
                if self.numbers_pause:
                    raise ValueError("Placement changed")
                try:
                    ending = numbers.day_of(day) if day else None
                except ValueError:
                    raise CorrectionError(400)
                result = self.state.with_history(numbers.read, ending)
            result["delayed"] = self.numbers_problem
            return result

    def set_settings(self, document):
        settings = settings_from_document(document, self.ids, editing=True, persistent=self.persistent)
        labels = room_names(document)
        with self.lock:
            if "version" in document and document["version"] != self.version:
                raise VersionConflict
            rooms = self.rooms | labels
            aliases = self.room_aliases
            if "merge_room" in document:
                aliases = merge_room_aliases(aliases, rooms, document["merge_room"])
            active_names = [(name, key) for key, name in rooms.items() if key not in aliases]
            ids_by_name = dict(active_names)
            if len(ids_by_name) != len(active_names):
                raise ValueError("Room names must be unique.")
            for source in settings.values():
                room = source["room"]
                if room in rooms:
                    source["room"] = aliases.get(room, room)
                    continue
                if "rooms" in document:
                    raise ValueError("Every device must be assigned to a configured room.")
                # Legacy clients submit a name as their assignment and can add
                # rooms the same way they did before room IDs were editable.
                source["room"] = ids_by_name.get(room, room)
                rooms.setdefault(source["room"], room)
            sources_changed = settings != self.settings
            if sources_changed:
                self.state.prepare_settings(settings)
            if self.persistent and self.state.annual_since() is not None:
                future = numbers.placement(self.morning_route, settings, aliases)
                if future != self._placement():
                    try:
                        self.numbers_revision = self.state.with_history(numbers.observe_placement, future)
                    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error, RecursionError):
                        # A comparison problem must never block turning a source off.
                        self.numbers_problem = self.numbers_pause = True
                        self.numbers_revision = None
            write_settings(self.path, settings, rooms, aliases)
            if sources_changed:
                self.state.configure(settings)
            self.settings = settings
            self.rooms = rooms
            self.room_aliases = aliases
            self.version = self.revision(settings, rooms, aliases)
            return self.snapshot()

    def sample(self, source, cameras, revision, poll_round, stop):
        name, url, credential = source
        if stop.is_set() or self.state.enabled_generation(name) != revision:
            return
        retry = self.retries.get(name)
        if retry and retry.revision != revision:
            retry = None
        # Settle this round immediately, even for an offline camera. Never
        # leave healthy rooms waiting on a retry timer or a second request.
        if retry and time.monotonic() < retry.after:
            self.state.observe(name, dict(health=retry.health, freshness="unknown"),
                               generation=revision, poll_round=poll_round, deferred=True, retry_at=retry.after)
            return
        binding = self.bindings.get(name)
        token = binding.resolve() if binding else credential
        if stop.is_set() or self.state.enabled_generation(name) != revision:
            return
        camera = cameras.get(name)
        if token and (camera is None or (binding and camera.token != token)):
            try:
                detector = detector_for("nanodet")
            except Exception:
                detector = None
            # Detector initialization can outlast a pairing change.
            if binding and binding.resolve() != token:
                token = None
            else:
                camera = cameras[name] = Camera(name, url, token, detector, max_age_ms=MAX_AGE_MS,
                                                timeout=INTERVAL, backend="nanodet")
        with self.lock:
            if stop.is_set() or self.state.enabled_generation(name) != revision:
                return
            images = self.settings[name]["event_images"]
        sampled = None
        if token:
            row, jpeg = camera.dashboard_sample(images)
            sampled = time.monotonic()
            if stop.is_set() or self.state.enabled_generation(name) != revision:
                return
            if binding and binding.resolve() != token:
                row, jpeg = dict(health="unpaired", freshness="unknown"), None
            elif row.get("error") in ("http_401", "http_403"):
                row["health"] = "unauthorized"
        else:
            row, jpeg = dict(health="unpaired", freshness="unknown"), None
        if stop.is_set():
            return
        if not self.demo and row["health"] in ("unpaired", "unauthorized", "source_unreachable", "camera_unavailable"):
            delay = min(RETRY_CAP, 2 * retry.delay if retry else RETRY_BASE)
            self.retries[name] = Retry(revision, time.monotonic() + delay, delay, row["health"])
            if row["health"] in ("unpaired", "unauthorized"):
                cameras.pop(name, None)
        else:
            self.retries.pop(name, None)
        pending = self.retries.get(name)
        accepted = self.state.observe(name, row, generation=revision, poll_round=poll_round, jpeg=jpeg,
                                      sampled_at=sampled, retry_at=pending.after if pending else None)
        if images and accepted:
            with self.lock:
                worker = self.image_workers.get(name)
                if stop.is_set() or worker and worker.is_alive():
                    return
                candidate = self.state.claim_evidence(name, revision)
                if candidate:
                    worker = threading.Thread(target=self.fetch_images, daemon=True,
                                              args=(name, revision, camera, candidate, stop))
                    self.image_workers[name] = worker
                    worker.start()

    def fetch_images(self, source, revision, camera, candidate, stop):
        # Metadata is already published. A stalled image fetch never holds up
        # the next observation round and never opens a new camera session.
        deadline = time.monotonic() + 1.5
        for attempt in range(4):
            remaining = deadline - time.monotonic()
            if attempt and remaining > 0 and not stop.is_set():
                candidate = self.state.claim_evidence(source, revision)
            if not candidate or remaining <= 0 or stop.is_set() or self.state.enabled_generation(source) != revision:
                return
            binding = self.bindings.get(source)
            if binding and binding.resolve() != camera.token:
                return
            if stop.is_set() or self.state.enabled_generation(source) != revision:
                return
            key, reference = candidate
            try:
                image = camera.event_image(reference, timeout=min(.65, remaining))
            except (SourceError, ValueError):
                pass  # Older nodes, expired leases and evictions can all lack the original.
            else:
                if ((binding and binding.resolve() != camera.token) or stop.is_set()
                        or self.state.enabled_generation(source) != revision):
                    return
                self.state.attach_evidence(key, reference, image)

    def poll(self, stop):
        if self.reports is None:
            return self._sample_loop(stop)
        writer = threading.Thread(target=self.reports.run, args=(self.morning_snapshot, stop, self.collect_numbers),
                                  daemon=True)
        writer.start()
        try:
            self._sample_loop(stop)
        finally:
            stop.set()
            writer.join(timeout=1)

    def _sample_loop(self, stop):
        # A common round is used for room inference. Each camera has at most one
        # in-flight request, and a slow source cannot hold back the next round.
        cameras, workers = {}, {}
        next_tick = time.monotonic()
        while not stop.is_set():
            available = {name for name in self.ids if name not in workers or not workers[name].is_alive()}
            poll_round, revisions = self.state.begin_round(available)
            self.last_round = time.monotonic()
            for source in self.sources:
                name = source[0]
                if name in revisions:
                    worker = threading.Thread(target=self.sample, daemon=True,
                                              args=(source, cameras, revisions[name], poll_round, stop))
                    workers[name] = worker
                    worker.start()
            next_tick += INTERVAL
            now = time.monotonic()
            if next_tick <= now:
                next_tick += (int((now-next_tick) / INTERVAL) + 1) * INTERVAL
            stop.wait(next_tick-now)
        deadline = time.monotonic() + INTERVAL + .25
        for worker in workers.values():
            worker.join(max(0., deadline - time.monotonic()))
        with self.lock:
            readers = list(self.image_workers.values())
        for reader in readers:
            reader.join(max(0., deadline - time.monotonic()))


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        # On Windows SO_REUSEADDR can put two live HTTP servers on the
        # same port. Fail before the second writer can reconcile an archive.
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, port, dashboard, token, *, passkeys_path=None):
        self.dashboard = dashboard
        self.stills = StillReview()
        self.credential = ("Bearer " + check_token(token)).encode("ascii")
        super().__init__(("127.0.0.1", port), DashboardHandler)
        self.auth = ViewerAuth(token, self.server_port, passkeys_path)

    def get_request(self):
        sock, peer = super().get_request()
        sock.settimeout(5)
        return sock, peer

    def handle_error(self, request, client_address):
        # A browser may close a short poll while this process is replying.
        pass


def local_origin(headers):
    hosts = headers.get_all("Host", [])
    origins = headers.get_all("Origin", [])
    if len(hosts) != 1 or len(origins) > 1:
        return None
    host = hosts[0].lower()
    if not re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(:[0-9]{1,5})?", host):
        return None
    try:
        target = urlsplit("http://" + host)
        if target.port == 0:
            return None
        if origins:
            origin = urlsplit(origins[0])
            if not (origin.scheme == "http" and origin.hostname == target.hostname
                    and origin.port != 0 and (origin.port or 80) == (target.port or 80)
                    and origin.username is None and origin.password is None
                    and not origin.path and not origin.query and not origin.fragment):
                return None
        name = "[::1]" if target.hostname == "::1" else target.hostname
        port = f":{target.port}" if target.port not in (None, 80) else ""
        return f"http://{name}{port}"
    except ValueError:
        return None


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def content_length(self):
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,8}", lengths[0]):
            return None
        return int(lengths[0])

    def reply(self, status, body, mime):
        # On Windows, closing a socket with unread request bytes can reset it
        # before the browser sees the HTTP response (including 401 or 403).
        if not getattr(self, "body_read", False):
            size = self.content_length()
            if size is not None and 0 < size <= 2 * MAX_BODY:
                self.rfile.read(size)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "same-origin")
        if getattr(self, "set_cookie", None):
            self.send_header("Set-Cookie", self.set_cookie)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "img-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json_reply(self, status, obj):
        self.reply(status, json.dumps(obj, ensure_ascii=True, allow_nan=False).encode(),
                   "application/json; charset=utf-8")

    def allowed(self, api, *, browser_post=False):
        self.origin = local_origin(self.headers)
        if self.origin is None:
            self.json_reply(403, {"error": "Unrecognized host or origin."})
            return False
        self.binding = browser_binding(self.headers)
        auth = self.server.auth
        self.cookie = auth.read_cookie(self.headers)
        self.method = auth.method(self.cookie, self.origin, self.binding)
        values = self.headers.get_all("Authorization", [])
        self.bearer = len(values) == 1 and hmac.compare_digest(values[0].encode(), self.server.credential)
        if (values and not self.bearer) or (api and not (self.bearer or self.method)):
            self.json_reply(401, {"error": "Viewer pairing required."})
            return False
        if browser_post or (self.command == "POST" and not self.bearer):
            if not self.headers.get("Origin") or not self.binding:
                self.json_reply(403, {"error": "Use the dashboard page to complete this request."})
                return False
        return True

    def do_GET(self):
        if not self.allowed(self.path.startswith("/api/") and self.path != "/api/session"):
            return
        if self.path == "/api/session":
            self.session_status()
        elif self.path == "/api/state":
            # Only a direct, authenticated operator request opts in. The
            # private viewer never relays incoming headers to the hub.
            timings = self.bearer and self.headers.get_all("X-Guardian-Check-Timings") == ["1"]
            state = self.server.dashboard.snapshot(timings=timings)
            state["still_review"] = self.server.stills.enabled
            state["nightly_numbers"] = self.server.dashboard.numbers_enabled
            if state["nightly_numbers"]:
                # A delay can begin without a successful write to advance the
                # revision. Refresh the open comparison on failure and recovery.
                state["numbers_version"] = (None if self.server.dashboard.numbers_problem
                                            else self.server.dashboard.numbers_revision)
            if state["history"]["persistent"]:
                state["history"]["as_of_ms"] = int(time.time() * 1000)
            self.json_reply(200, state)
        elif match := re.fullmatch(r"/api/nightly-numbers(?:/([0-9]{4}-[0-9]{2}-[0-9]{2}))?", self.path):
            self.number_reply(match[1])
        elif match := re.fullmatch(r"/api/mornings/([0-9]{4}-[0-9]{2}-[0-9]{2})"
                                   r"/direction/(left|right)/([0-9a-f]{32})", self.path):
            if self.bearer and self.headers.get_all("X-Guardian-Still-Index", []) != ["1"]:
                self.json_reply(403, {"error": "Image grant required."})
                return
            dashboard = self.server.dashboard
            try:
                result = self.server.stills.directions(
                    lambda: dashboard.morning_context(match[1], direction_token=match[3]),
                    dashboard.state.event_image, match[2])
            except (ValueError, WindowTooLarge, sqlite3.Error, OSError):
                result = None
            if not self.allowed(True):
                return
            if result is None:
                self.json_reply(404, {"error": "Evidence unavailable."})
            else:
                if result.get("status") == "ok":
                    result = dict(result, receipt=trip_history.receipt(match[1], result, int(time.time() * 1000)))
                self.json_reply(200, result)
        elif match := re.fullmatch(r"/api/mornings/([0-9]{4}-[0-9]{2}-[0-9]{2})/context", self.path):
            try:
                # An older gateway cannot confirm the peer's image grant.
                # A local paired browser already has access to timeline stills.
                index = not self.bearer or self.headers.get_all("X-Guardian-Still-Index", []) == ["1"]
                result = self.server.dashboard.morning_context(match[1], include_stills=index)
            except (ValueError, WindowTooLarge, sqlite3.Error, OSError):
                result = None
            if result is None:
                self.json_reply(404, {"error": "Report context unavailable."})
            else:
                self.json_reply(200, result)
        elif match := re.fullmatch(r"/api/mornings/([0-9]{4}-[0-9]{2}-[0-9]{2})\.txt", self.path):
            reports = self.server.dashboard.reports
            data = reports.download(match[1]) if reports else None
            if data is None:
                self.json_reply(404, {"error": "Saved morning report unavailable."})
            else:
                self.reply(200, data, "text/plain; charset=utf-8")
        elif self.path.partition("?")[0] == "/api/overnight":
            try:
                params = dict(parse_qsl(self.path.partition("?")[2], strict_parsing=True, max_num_fields=2,
                                        keep_blank_values=True, errors="strict"))
                if params.keys() != {"start", "end"} or not all(
                        re.fullmatch(r"[1-9][0-9]{0,14}", value) for value in params.values()):
                    raise ValueError
                start, end = int(params["start"]), int(params["end"])
                if not 0 < end - start <= 26 * 3_600_000:
                    raise ValueError
                report = self.server.dashboard.overnight(start, end)
            except WindowTooLarge:
                self.json_reply(422, {"error": "Too many events. Choose a shorter interval."})
            except ValueError:
                self.json_reply(400, {"error": "Invalid activity window."})
            except (sqlite3.Error, OSError):
                self.json_reply(503, {"error": "The history archive is temporarily unavailable."})
            else:
                self.json_reply(200, report)
        elif self.path.partition("?")[0] == "/api/events":
            try:
                params = parse_qsl(self.path.partition("?")[2], strict_parsing=True, max_num_fields=4,
                                   keep_blank_values=True, errors="strict")
                query = dict(params)
                if (len(query) != len(params) or query.keys() - {"before", "room", "type", "group", "until"}
                    or ("until" in query and not re.fullmatch("[1-9][0-9]{0,14}", query["until"]))
                    or ("group" in query and query["group"] != "sightings")):
                    raise ValueError
                page = self.server.dashboard.event_page(before=query.get("before"), room=query.get("room"),
                                                       until=int(query["until"]) if "until" in query else None,
                                                       kind=query.get("type"), grouped=query.get("group") == "sightings")
            except ValueError:
                self.json_reply(400, {"error": "Invalid timeline filter or page cursor."})
            except (sqlite3.Error, OSError):
                self.json_reply(503, {"error": "The history archive is temporarily unavailable."})
            else:
                self.json_reply(200, page)
        elif match := re.fullmatch(r"/api/events/([0-9a-f]{24})/review", self.path):
            if self.bearer and self.headers.get_all("X-Guardian-Still-Index", []) != ["1"]:
                self.json_reply(403, {"error": "Image grant required."})
                return
            result = self.server.stills.inspect(self.server.dashboard.state.event_image, match[1])
            if not self.allowed(True):
                return
            if result is None:
                self.json_reply(404, {"error": "Event image unavailable."})
            else:
                self.json_reply(200, result)
        elif match := re.fullmatch(r"/api/events/([0-9a-f]{24})/image", self.path):
            jpeg = self.server.dashboard.state.event_image(match[1])
            if jpeg is None:
                self.json_reply(404, {"error": "Event image unavailable."})
            else:
                self.reply(200, jpeg, "image/jpeg")
        elif self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self.reply(200, (WEB / filename).read_bytes(), mime)
        else:
            self.json_reply(404, {"error": "Unknown dashboard path."})

    def read_document(self):
        size = self.content_length()
        if size is None:
            raise AuthError(400, "Provide a JSON document with a byte length.")
        if size > MAX_BODY:
            raise AuthError(413, "Dashboard document is too large.")
        if self.headers.get_content_type() != "application/json":
            raise AuthError(415, "Use application/json for dashboard requests.")
        self.body_read = True
        raw = self.rfile.read(size)
        if len(raw) == size:
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
            if isinstance(payload, dict):
                return payload
        raise AuthError(400, "Provide a JSON object.")

    def session_status(self):
        try:
            status = self.server.auth.status(self.origin, self.method)
        except (OSError, sqlite3.Error):
            # Key pairing remains usable while local passkey storage is unavailable.
            status = {"authenticated": self.method is not None, "passkey_supported": False,
                      "passkey_registered": False, "can_register": False}
        self.json_reply(200, status)

    def update_cookie(self, method):
        auth = self.server.auth
        if method:
            token = auth.start(self.origin, self.binding, method, self.cookie)
            value = f"{auth.cookie}={token}"
        else:
            auth.logout(self.cookie, self.origin, self.binding)
            value = f"{auth.cookie}=; Max-Age=0"
        self.method = method
        self.set_cookie = value + "; Path=/api; HttpOnly; SameSite=Strict; Secure"

    def handle_auth(self, payload):
        auth = self.server.auth
        if self.path == "/api/session":
            if not self.bearer:
                raise AuthError(401, "Choose or enter the dashboard viewer key.")
            self.update_cookie("key")
        elif self.path == "/api/session/logout":
            self.update_cookie(None)
        else:
            purpose, step = PASSKEY_ROUTES[self.path]
            if purpose == "register" and not (self.bearer or self.method == "key"):
                raise AuthError(403, "Unlock with the viewer key before adding a passkey.")
            owner = None
            if purpose == "register":
                owner = "viewer-key" if self.bearer else self.cookie
            if step == "options":
                self.json_reply(200, auth.options(purpose, self.origin, self.binding, owner))
                return
            auth.verify(purpose, self.origin, self.binding, owner, payload)
            if purpose == "login":
                self.update_cookie("passkey")
        self.session_status()

    def number_reply(self, day=None):
        write = self.command == "POST"
        try:
            if self.bearer and self.headers.get_all("X-Guardian-Numbers", []) != ["manage" if write else "read"]:
                raise CorrectionError(403)
            try:
                payload = self.read_document() if write else None
            except (ValueError, RecursionError):
                raise CorrectionError(400)
            data = self.server.dashboard.movement_history(day, change=payload)
        except (CorrectionError, AuthError) as exc:
            self.json_reply(exc.status, {"error": "History request declined."})
        except numbers.Changed:
            self.json_reply(409, {"error": "Reopen the preview."})
        except (ValueError, KeyError, TypeError, RecursionError, OSError, OverflowError, sqlite3.Error):
            self.json_reply(503, {"error": "Comparison unavailable."})
        else:
            self.json_reply(200, data)

    def do_POST(self):
        auth_route = self.path in {"/api/session", "/api/session/logout"} or self.path in PASSKEY_ROUTES
        if not self.allowed(not auth_route, browser_post=auth_route):
            return
        if self.path == "/api/nightly-numbers":
            self.number_reply()
            return
        if match := re.fullmatch(r"/api/mornings/([0-9]{4}-[0-9]{2}-[0-9]{2})/(correction|outing|directions)", self.path):
            try:
                body = self.read_document()
                if match[2] == "directions":
                    if self.bearer and any(self.headers.get_all(h, []) != ["1"] for h in
                                           ("X-Guardian-Outing-Editor", "X-Guardian-Still-Index")):
                        raise CorrectionError(403)
                    result = self.server.dashboard.morning_context(match[1], direction_change=body)
                elif match[2] == "outing":
                    if self.bearer and self.headers.get_all("X-Guardian-Outing-Editor", []) != ["1"]:
                        raise CorrectionError(403)
                    result = self.server.dashboard.morning_context(match[1], outing=body)
                else:
                    result = self.server.dashboard.morning_context(match[1], body)
            except (CorrectionError, AuthError) as exc:
                self.json_reply(exc.status, {"error": "Correction could not be saved."})
            except (ValueError, RecursionError, OverflowError):
                self.json_reply(400, {"error": "Invalid correction."})
            except (OSError, sqlite3.Error):
                self.json_reply(503, {"error": "Corrections unavailable."})
            else:
                if result is None:
                    self.json_reply(404, {"error": "Report context unavailable."})
                else:
                    self.json_reply(200, result)
            return
        try:
            if self.path != "/api/settings" and not auth_route:
                self.json_reply(404, {"error": "Unknown dashboard path."})
                return
            payload = self.read_document()
            if auth_route:
                self.handle_auth(payload)
                return
            result = self.server.dashboard.set_settings(payload)
        except AuthError as exc:
            self.json_reply(exc.status, {"error": str(exc)})
        except VersionConflict:
            self.json_reply(409, {"error": "Settings changed. Reload the settings before saving."})
        except (ValueError, RecursionError):
            self.json_reply(400, {"error": "Invalid authentication document." if auth_route else
                                "Invalid settings. Check room names, room merge selection and device assignments."})
        except (OSError, sqlite3.Error):
            self.json_reply(503 if auth_route else 500, {"error": "Private passkey storage is unavailable." if auth_route
                                                        else "Settings could not be saved."})
        else:
            self.json_reply(200, result)

    def do_OPTIONS(self):
        self.json_reply(403, {"error": "Cross-origin requests are disabled."})


def demo_sources(stack, *, clock=time.monotonic):
    # Six eight-second phases share one clock, including after an observer reconnects.
    # None is a real HTTP 503 from that source. Each other entry runs the photo model.
    phases = ((0, 1), (0, 0), (1, 0), (1, 1), (None, None), (0, 1))
    start = clock()
    def demo_scene():
        import cv2
        import numpy as np
        variants, recent = {}, []
        last_step, event_id = None, 0

        def frame(index, seq, capture, original):
            nonlocal last_step, event_id
            step = int((clock()-start)/2) % 4 if index == 1 else None
            if step is not None and not variants:
                cat = cv2.imdecode(np.frombuffer(original, np.uint8), cv2.IMREAD_COLOR)
                for n in range(4):
                    # A deliberately synthetic block moves across a public cat photo.
                    bright = cv2.add(cat, (40, 40, 40, 0)) if n in (1, 2) else cat.copy()
                    x = 30 if n in (0, 1) else 95
                    cv2.rectangle(bright, (x, 22), (x+30, 55), (75, 140, 200), -1)
                    variants[n] = cv2.imencode(".jpg", bright)[1].tobytes()
            kind = {(0, 1): "brightened", (1, 2): "movement", (2, 3): "dimmed"}.get((last_step, step))
            if kind:
                event_id += 1
                recent.append((event_id, seq, capture, kind))
            recent[:] = [e for e in recent if capture-e[2] <= 10000][-16:]
            last_step = step
            header = ",".join(f"{i}:{s}:{t}:{k}" for i, s, t, k in recent) or "none"
            return variants.get(step, original), header
        return frame

    sources = []
    for index, name in enumerate(("demo-a", "demo-b")):
        def select(i=index):
            return phases[int((clock() - start) / 8) % len(phases)][i]
        url, token = stack.enter_context(fixture_node(("upright", "chelsea"), index_at=select,
                                                     scene_frame=demo_scene() if index == 1 else None))
        sources.append((name, url, token))
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true", help="use two coordinated public photo sources")
    mode.add_argument("--config", type=Path, help="private hub source configuration")
    parser.add_argument("--settings", type=Path, help="private source display settings file")
    parser.add_argument("--viewer-token-file", type=Path, help="read or generate a private browser pairing token")
    parser.add_argument("--history", type=Path, help="private SQLite archive (new archives keep 15 days by default)")
    parser.add_argument("--nightly-history-from", metavar="YYYY-MM-DD",
                        help="opt in to longer numerical history from a verified morning on an annual archive")
    parser.add_argument("--morning-reports", action="store_true",
                        help="save private text summaries beside persistent history after 07:00 host time")
    parser.add_argument("--morning-route", type=Path,
                        help="private JSON with an origin room, shared passage and verified start time")
    parser.add_argument("--confirm-remove-source", action="append", default=[], metavar="ID",
                        help="retire this omitted ID and permanently delete its stills, retaining event metadata")
    parser.add_argument("--port", type=int, default=8765, help="loopback port (default 8765)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("choose a port between 1 and 65535")
    stop = threading.Event()
    with ExitStack() as stack:
        try:
            config_key = "demo" if args.demo else hashlib.sha256(str(args.config.resolve()).encode()).hexdigest()[:16]
            base = private_directory()
            settings = private_path(args.settings or base / f"{config_key}-settings.json")
            token_file = private_path(args.viewer_token_file or base / f"{config_key}-viewer-key")
            history = private_path(args.history) if args.history else (
                None if args.demo else settings.with_suffix(".history.sqlite3"))
            passkeys = private_path(token_file.with_name(token_file.name + ".passkeys.sqlite3"))
            paths = [settings, token_file, passkeys, *(Path(str(passkeys) + suffix) for suffix in
                     ("-journal", "-wal", "-shm"))] + ([args.config.resolve()] if args.config else [])
            if history:
                paths.extend([history, writer_path(history),
                              *(Path(str(history) + suffix) for suffix in ("-journal", "-wal", "-shm"))])
            route = None
            if args.morning_route:
                route_file = private_path(args.morning_route)
                paths.append(route_file)
                route = Route.load(route_file)
            sources = demo_sources(stack) if args.demo else dashboard_sources(args.config)
            if not args.demo:
                paths.extend(binding.path.resolve() for _, _, binding in sources if binding.path is not None)
            if len(paths) != len(set(paths)):
                raise ValueError("Use separate paths for source configuration, settings, history and viewer pairing.")
            if history:
                history.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if not stack.enter_context(lease(writer_path(history))):
                    raise ArchiveSettingsError("Another dashboard owns this archive. Check its status first.")
            environment_token = os.environ.get("AMBIENTGUARDIAN_VIEWER_TOKEN")
            if args.viewer_token_file and environment_token is not None:
                raise ValueError("Choose either a viewer token file or AMBIENTGUARDIAN_VIEWER_TOKEN.")
            token = check_token(environment_token) if environment_token is not None else viewer_token(token_file)
            # Reserve the port before applying any irreversible consent change.
            # No requests are processed until setup is complete.
            server = stack.enter_context(DashboardServer(args.port, None, token, passkeys_path=passkeys))
            dashboard = Dashboard(sources, settings, args.demo, history_path=history, morning_reports=args.morning_reports,
                                  morning_route=route, nightly_history_from=args.nightly_history_from,
                                  confirmed_removals=args.confirm_remove_source)
            stack.callback(dashboard.state.close)
            server.dashboard = dashboard
        except ArchiveSettingsError as error:
            parser.exit(2, f"Dashboard setup failed. {error}\n")
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as e:
            parser.exit(2, f"Dashboard setup failed ({type(e).__name__}). Check private paths, archive, sources, settings, viewer token and port.\n")
        print(f"GuardianHub dashboard: http://localhost:{server.server_port}/", flush=True)
        if environment_token is None:
            print(f"Private viewer pairing file: {token_file}", flush=True)
        if history is not None:
            duration = "one calendar year" if dashboard.state.annual_since() is not None else "15 days"
            print(f"Private event history ({duration}, photos up to 15 days): {history}", flush=True)
        poller = threading.Thread(target=dashboard.poll, args=(stop,), daemon=True)
        try:
            poller.start()
            server.serve_forever(poll_interval=.25)
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            poller.join(timeout=INTERVAL + .5)


if __name__ == "__main__":
    main()
