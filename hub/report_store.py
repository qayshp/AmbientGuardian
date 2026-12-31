"""Optional private morning snapshots, produced by one running dashboard."""
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import threading
import time

from . import outing_reviews, trip_history
from .corrections import CorrectionError, annotate, check_record
from .events import WindowTooLarge
from .history import report_scope, unique_fields
from .morning import DAY, render, window
from .retention import DAYS, PHOTO_MS, cutoff

RETENTION = PHOTO_MS  # Short-format compatibility
SHORT_INDEX, YEAR_INDEX = 16 * 1024, 64 * 1024
SHORT_EDITS, YEAR_EDITS = 128 * 1024, 2 * 1024 * 1024
MAX_DATES = 384
OUTING_LIMIT = 64 * 1024
OUTING_PREFIX = ".guardian-outing-corrections-"
OUTING_STAGE = ".writing-outings"
DIRECTION_PREFIX = ".guardian-trip-directions-"
DIRECTION_STAGE = ".writing-directions"
MORNING_OUTING_PREFIX = ".guardian-morning-outing-corrections-"
MORNING_OUTING_STAGE = ".writing-morning-outings"
MORNING_DIRECTION_PREFIX = ".guardian-morning-trip-directions-"
MORNING_DIRECTION_STAGE = ".writing-morning-directions"
MAX_TEXT = 2 * 1024 * 1024
ERRORS = (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error)


def _day(key):
    if not isinstance(key, str) or date.fromisoformat(key).isoformat() != key:
        raise ValueError("Invalid morning")
    return date.fromisoformat(key)


def _check(path, *, folder=False):
    info = path.lstat()
    if ((stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        return info
    raise ValueError("Expected an ordinary private file or folder")


def _read(path, limit):
    _check(path)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Report too large")
    return data


def _write(target, data, *, replace=False, staging=".writing"):
    # The sibling staging file is private to this single-writer export directory.
    # Never replace a file that happens to have a report's name.
    pending = target.parent / staging
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(pending, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(pending, target)
        else:
            os.link(pending, target)
    finally:
        pending.unlink(missing_ok=True)


class MorningReports:
    """The index authorizes specific snapshots for download and expiry.

    No browser-supplied path is opened. Index the digest before publishing, so
    interruption can leave a retryable missing file but no unowned final file.
    """
    def __init__(self, history, scope, *, zone=None, annual_since=None):
        self.folder = Path(str(history) + ".reports")
        self.index = self.folder / ".guardian-mornings.json"
        self.scope = scope
        self.zone = zone
        self.annual_since = annual_since
        self._index_limit = YEAR_INDEX if annual_since is not None else SHORT_INDEX
        self._edit_limit = YEAR_EDITS if annual_since is not None else SHORT_EDITS
        self._lock = threading.Lock()
        self._edit_lock = threading.Lock()
        self.annotations = self.folder / ".guardian-routine-corrections.json"
        self._status = "starting"
        self._saved = {}
        self._checked = {}

    def _file(self, name):
        return self.folder / f"overnight-{_day(name)}.txt"

    def _store(self, index, *, replace=True):
        data = json.dumps(index, sort_keys=True).encode("ascii")
        if len(data) > self._index_limit or len(index["files"]) > MAX_DATES:
            raise ValueError("Too many report entries")
        _write(self.index, data, replace=replace)

    def _open(self, latest):
        self.folder.mkdir(exist_ok=True, mode=0o700)
        _check(self.folder, folder=True)
        pending = self.folder / ".writing"
        if not self.index.exists():
            initial = {"format": 1, "archive": self.scope, "first": latest.isoformat(), "files": {}}
            contents = list(self.folder.iterdir())
            if not contents:
                self._store(initial, replace=False)
                return initial
            # An interruption after a complete initial write can leave just the
            # private staging file. Recover only an exact, matching empty index.
            if contents != [pending]:
                raise ValueError("Unmanaged directory")
            staged = json.loads(_read(pending, 16384))
            if not isinstance(staged, dict) or staged != dict(initial, first=str(_day(staged["first"]))):
                raise ValueError("Unrecognized pending index")
            os.link(pending, self.index)
        index = self._read_index()
        if pending.exists():
            _check(pending)
            pending.unlink()
        return index

    def _read_index(self):
        index = json.loads(_read(self.index, self._index_limit), object_pairs_hook=unique_fields)
        if (not isinstance(index, dict) or index["format"] != 1 or index["archive"] != self.scope
                or not isinstance(index["files"], dict) or len(index["files"]) > MAX_DATES):
            raise ValueError("Unknown report index")
        _day(index["first"])
        for key, meta in index["files"].items():
            _day(key)
            if (not isinstance(meta, list) or len(meta) != 2 or type(meta[0]) is not int
                    or not isinstance(meta[1], str) or not re.fullmatch("[a-f0-9]{64}", meta[1])):
                raise ValueError("Invalid report metadata")
        return index

    def _verified(self, key, meta):
        _check(self.folder, folder=True)
        data = _read(self._file(key), MAX_TEXT)
        if hashlib.sha256(data).hexdigest() != meta[1] or not data.startswith(b"AmbientGuardian | Overnight activity\n"):
            raise ValueError("Snapshot changed")
        return data

    def status(self):
        with self._lock:
            return {"status": self._status, "mornings": sorted(self._saved, reverse=True)}

    def download(self, key):
        with self._lock:
            meta = self._saved.get(key)
        if meta and meta[0] > cutoff(int(time.time() * 1000), self.annual_since):
            try:
                return self._verified(key, meta)
            except ERRORS:
                with self._lock:
                    self._status = "error"
        return None

    def check(self, snapshot, now_ms):
        """One new report per pass, newest first. Defer transient failures."""
        try:
            status, saved = self._cycle(snapshot, now_ms)
        except (*ERRORS, RecursionError):
            status, saved = "error", {}
        try:
            with self._edit_lock:
                self._retire_outings(now_ms)
        except (*ERRORS, RecursionError):
            status = "error"
        with self._lock:
            self._status, self._saved = status, saved
        # An unrelated snapshot error must not suspend expiry of managed corrections.
        self.corrections(None, now_ms)
        return status

    def _outing_document(self, path, key, start, window="night"):
        doc = json.loads(_read(path, OUTING_LIMIT), object_pairs_hook=unique_fields)
        outing_reviews.validate_file(doc, self.scope, key, start, window=window)
        return doc

    def _direction_document(self, path, key, start, window="night"):
        doc = json.loads(_read(path, 4096), object_pairs_hook=unique_fields)
        trip_history.validate_file(doc, self.scope, key, start, window=window)
        return doc

    def _retire_outings(self, now, *, inspect_only=False):
        """A bad correction must not block expiry of separate direction records or vice versa."""
        errors = []
        for prefix, staging, read in (
                (OUTING_PREFIX, OUTING_STAGE, self._outing_document),
                (MORNING_OUTING_PREFIX, MORNING_OUTING_STAGE,
                 lambda path, key, start: self._outing_document(path, key, start, "morning")),
                (DIRECTION_PREFIX, DIRECTION_STAGE, self._direction_document),
                (MORNING_DIRECTION_PREFIX, MORNING_DIRECTION_STAGE,
                 lambda path, key, start: self._direction_document(path, key, start, "morning"))):
            try:
                self._retire_reviews(now, inspect_only, prefix, staging, read)
            except (*ERRORS, RecursionError):
                errors.append(prefix)
        if errors:
            raise ValueError("Check managed outing records")

    def _retire_reviews(self, now, inspect_only, prefix, staging, read):
        if not self.folder.exists():
            return
        _check(self.folder, folder=True)
        boundary = cutoff(now, self.annual_since)
        pending = self.folder / staging
        if not inspect_only and pending.exists():
            _check(pending)
            pending.unlink()
        errors = False
        for path in self.folder.glob(prefix + "*.json"):
            try:
                key = path.name[len(prefix):-5]
                start, end = window(_day(key), self.zone)
                if inspect_only or start <= boundary:
                    read(path, key, start)
                    if inspect_only:
                        if start <= boundary or end > now:
                            raise ValueError("Outing assessment outside short lifetime")
                    else:
                        path.unlink()
            except (*ERRORS, RecursionError):
                errors = True  # An unreadable record cannot block expiry of unrelated days.
        if errors:
            raise ValueError("Check managed outing records")

    def outings(self, context, now, change=None):
        """Do not attach reviews to changed reports or grant access to any photo."""
        self._outings(context, now, change, window_kind="night")

    def morning_outings(self, context, now, change=None):
        self._outings(context, now, change, window_kind="morning")

    def _outings(self, context, now, change, *, window_kind):
        morning = window_kind == "morning"
        target_key = "morningOutingTargets" if morning else "outingTargets"
        review_key = "morningOutingReviews" if morning else "outingReviews"
        prefix = MORNING_OUTING_PREFIX if morning else OUTING_PREFIX
        stage = MORNING_OUTING_STAGE if morning else OUTING_STAGE
        items = context.pop(target_key, [])
        key, digest = context["date"], context["digest"]
        if change is not None:
            outing_reviews.validate(key, change, window=window_kind)
        try:
            with self._edit_lock:
                _check(self.folder, folder=True)
                start, end = window(_day(key), self.zone)
                if start <= cutoff(now, self.annual_since) or end > now:
                    if change is not None:
                        raise CorrectionError(404)
                    return
                path = self.folder / (prefix + key + ".json")
                exists = path.exists() or path.is_symlink()
                if exists:
                    doc = self._outing_document(path, key, start, window_kind)
                else:
                    doc = dict(format=1, archive=self.scope, date=key, start=start, report=digest, entries={})
                    if morning:
                        doc["window"] = "morning"
                if doc["report"] != digest:
                    raise ValueError("Different saved report")
                result, changed = outing_reviews.annotate(doc, items, change)
                if change is not None:
                    # Re-check the current managed bytes inside the single edit lock.
                    text = self.download(key)
                    if not text or hashlib.sha256(text).hexdigest() != digest:
                        raise CorrectionError(409)
                if changed:
                    outing_reviews.validate_file(doc, self.scope, key, start, window=window_kind)
                    data = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("ascii")
                    if len(data) > OUTING_LIMIT:
                        raise ValueError("Too many outing corrections")
                    _write(path, data, replace=exists, staging=stage)
                if items or result["unmatched"]:
                    if morning and review_key in context:
                        prior = context[review_key]
                        merged = prior["items"] + result["items"]
                        result = dict(items=merged, unmatched=prior["unmatched"] + result["unmatched"])
                    context[review_key] = result
        except CorrectionError:
            raise
        except (*ERRORS, RecursionError) as exc:
            if change is not None:
                raise CorrectionError(503) from exc
            context["morningOutingUnavailable" if morning else "outingUnavailable"] = True

    def _directions(self, entry, now, change, plans, *, window_kind="night"):
        morning = window_kind == "morning"
        key, digest = entry["date"], entry["digest"]
        prefix = MORNING_DIRECTION_PREFIX if morning else DIRECTION_PREFIX
        stage = MORNING_DIRECTION_STAGE if morning else DIRECTION_STAGE
        with self._edit_lock:
            _check(self.folder, folder=True)
            start, end = window(_day(key), self.zone)
            if start <= cutoff(now, self.annual_since) or end > now:
                raise CorrectionError(404)
            path = self.folder / (prefix + key + ".json")
            exists = path.exists() or path.is_symlink()
            if exists:
                doc = self._direction_document(path, key, start, window_kind)
            else:
                doc = dict(format=1, archive=self.scope, date=key, start=start, report=digest, revision=0,
                           side=None, entries={})
                if morning:
                    doc["window"] = "morning"
            if doc["report"] != digest:
                raise ValueError("Different saved report")
            if change is not None:
                text = self.download(key)
                if not text or hashlib.sha256(text).hexdigest() != digest:
                    raise CorrectionError(409)
                trip_history.update(doc, entry["slots"], change, plans, max(now, int(time.time() * 1000)))
                trip_history.validate_file(doc, self.scope, key, start, window=window_kind)
                data = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode("ascii")
                _write(path, data, replace=exists, staging=stage)
            return doc

    def trip_history(self, context, catalogs, now, *, images, change=None, plans=()):
        """One selected day of detail plus compact summaries of other matched mornings."""
        selected = context["date"]
        if change is not None:
            if not images:
                raise CorrectionError(403)
            if selected not in catalogs:
                raise CorrectionError(409)
        summaries = []
        for day, entry in catalogs.items():
            current = day == selected
            reviews = context if current else dict(entry)
            if not current:
                self.outings(reviews, now)
            doc = None
            edit = change if current else None
            if images:
                try:
                    doc = self._directions(entry, now, edit, plans)
                except CorrectionError:
                    if edit is not None:
                        raise
                except (*ERRORS, RecursionError) as exc:
                    if edit is not None:
                        raise CorrectionError(503) from exc
            row = trip_history.summary(reviews, entry, doc, selected=current)
            row["directionsAvailable"] = doc is not None
            summaries.append(row)
        if summaries:
            context["tripHistory"] = summaries

    def morning_trip_history(self, context, catalogs, now, *, images, change=None, plans=()):
        """Separate, window-specific direction history for the selected morning."""
        selected = context["date"]
        if change is not None:
            if not images:
                raise CorrectionError(403)
            if selected not in catalogs:
                raise CorrectionError(409)
        summaries = []
        for day, entry in catalogs.items():
            if day != selected:
                continue
            doc = None
            if images:
                try:
                    doc = self._directions(entry, now, change, plans, window_kind="morning")
                except CorrectionError:
                    if change is not None:
                        raise
                except (*ERRORS, RecursionError) as exc:
                    if change is not None:
                        raise CorrectionError(503) from exc
            row = trip_history.summary(context, entry, doc, selected=True, reviews_key="morningOutingReviews",
                                       unavailable_key="morningOutingUnavailable")
            row["directionsAvailable"] = doc is not None
            summaries.append(row)
        if summaries:
            context["morningTripHistory"] = summaries

    def corrections(self, context, now, change=None):
        """Clean up on the report cycle. Reads never write or repair private files."""
        try:
            with self._edit_lock:
                self._corrections(context, now, change)
        except CorrectionError:
            raise
        except (*ERRORS, RecursionError) as exc:
            if change is not None:
                raise CorrectionError(503) from exc
            if context is not None:
                context["correctionUnavailable"] = True

    def _corrections(self, context, now, change, *, inspect_only=False):
        _check(self.folder, folder=True)
        path = self.annotations
        staging = ".writing-corrections"
        pending = self.folder / staging
        exists = path.exists() or path.is_symlink()
        doc = dict(format=1, archive=self.scope, days={})
        if exists:
            doc = json.loads(_read(path, self._edit_limit), object_pairs_hook=unique_fields)
            if (not isinstance(doc, dict) or set(doc) != {"format", "archive", "days"}
                    or doc["format"] != 1 or doc["archive"] != self.scope or not isinstance(doc["days"], dict)):
                raise ValueError("Unknown annotations")
        days = doc["days"]
        if len(days) > MAX_DATES:
            raise ValueError("Too many corrections")
        before = json.dumps(doc, sort_keys=True)
        boundary = cutoff(now, self.annual_since)
        for key in list(days):
            day = _day(key)
            check_record(day, days[key], self.zone)
            start, end = window(day, self.zone)
            if inspect_only and (start <= boundary or end > now):
                raise ValueError("Correction outside short lifetime")
            if start <= boundary:
                del days[key]
        if inspect_only:
            return
        if change is not None and window(_day(change["date"]), self.zone)[0] <= boundary:
            raise CorrectionError(404)
        updates = annotate(context, days, self.zone, now, change) if context else []
        if context is None or change is not None:
            if pending.exists() and (exists or change is not None):
                _check(pending)
                pending.unlink()
            after = json.dumps(doc, sort_keys=True)
            if after != before:
                if len(after) > self._edit_limit or len(days) > MAX_DATES:
                    raise ValueError("Too many annotations")
                _write(path, after.encode("ascii"), replace=exists, staging=staging)
        for row, routine, correction in updates:
            row.update(routine=routine, correction=correction)

    def _cycle(self, snapshot, now):
        today = datetime.fromtimestamp(now / 1000, self.zone).date()
        # Give the last scheduled sample a minute to settle after the cutoff.
        latest = today if now >= window(today, self.zone)[1] + 60_000 else today - DAY
        index = self._open(latest)
        first = _day(index["first"])
        files = index["files"]
        boundary = cutoff(now, self.annual_since)
        healthy, missing, errors, checked = {}, [], [], {}
        for key, meta in list(files.items()):
            try:
                if meta[0] <= boundary:
                    self._verified(key, meta)
                    self._file(key).unlink()
                else:
                    # Avoid re-reading up to a year of text every 30 seconds.
                    # Downloads and deletion still verify the actual bytes.
                    info = _check(self._file(key))
                    stamp = (*meta, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                    if self.annual_since is None or self._checked.get(key) != stamp:
                        self._verified(key, meta)
                    checked[key] = stamp
                    healthy[key] = meta
                    continue
            except FileNotFoundError:
                pass
            except ERRORS:
                errors.append("error")  # Never delete or replace an altered file.
                continue
            del files[key]
            self._store(index)

        self._checked = checked
        for days in range(367 if self.annual_since is not None else DAYS):
            morning = latest - days * DAY
            if morning < first:
                break
            key = morning.isoformat()
            start, end = window(morning, self.zone)
            if start <= boundary:
                break
            if key not in files:
                missing.append((key, start, end))

        for key, start, end in missing:
            try:
                target = self._file(key)
                if target.exists() or target.is_symlink():
                    raise ValueError("Reserved filename in use")
                report = snapshot(start, end)
                if report["as_of_ms"] < end or not report["history"]["persistent"]:
                    raise ValueError("No persistent snapshot available")
                text = render(report, start, end, self.zone).encode("utf-8")
                if len(text) > MAX_TEXT:
                    raise WindowTooLarge
                meta = [start, hashlib.sha256(text).hexdigest()]
                files[key] = meta
                self._store(index)
                _write(target, text)
                healthy[key] = meta
                break
            except WindowTooLarge:
                errors.append("too_large")
            except ERRORS:
                errors.append("error")
        if errors:
            return errors[0], healthy
        return ("catching_up" if len(missing) > 1 else "ready"), healthy

    def run(self, snapshot, stop, after=None):
        while not stop.is_set():
            result = self.check(snapshot, int(time.time() * 1000))
            pending = after and result == "ready" and not stop.is_set() and after()
            stop.wait(5 if pending or result == "catching_up" else 30)


def check_transition(database, db, now):
    """Read-only, fail closed. Both directions must fit the old reader at handoff."""
    cursor, = db.execute("SELECT value FROM settings WHERE key='cursor'").fetchone()
    store = MorningReports(database, report_scope(cursor))
    folder = store.folder
    if not folder.exists() and not folder.is_symlink():
        return
    _check(folder, folder=True)
    if not any(folder.iterdir()):
        return
    if any(p.name.startswith(".writing") for p in folder.iterdir()):
        raise ValueError("Finish pending report writes first")
    index = store._read_index()
    if {p.name for p in folder.glob("overnight-*.txt")} != {store._file(k).name for k in index["files"]}:
        raise ValueError("Check report ownership")
    for key, meta in index["files"].items():
        start, end = window(_day(key), store.zone)
        if meta[0] != start or start <= now - RETENTION or end > now:
            raise ValueError("Report outside short lifetime")
        store._verified(key, meta)
    store._corrections(None, now, None, inspect_only=True)
    store._retire_outings(now, inspect_only=True)
