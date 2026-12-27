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

from .corrections import CorrectionError, annotate, check_record
from .events import WindowTooLarge
from .history import DAYS, unique_fields
from .morning import DAY, render, window

RETENTION = DAYS * 86_400_000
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
        return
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
    def __init__(self, history, scope, *, zone=None):
        self.folder = Path(str(history) + ".reports")
        self.index = self.folder / ".guardian-mornings.json"
        self.scope = scope
        self.zone = zone
        self._lock = threading.Lock()
        self._edit_lock = threading.Lock()
        self.annotations = self.folder / ".guardian-routine-corrections.json"
        self._status = "starting"
        self._saved = {}

    def _file(self, name):
        return self.folder / f"overnight-{_day(name)}.txt"

    def _store(self, index, *, replace=True):
        _write(self.index, json.dumps(index, sort_keys=True).encode("ascii"), replace=replace)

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
        index = json.loads(_read(self.index, 16384))
        if (not isinstance(index, dict) or index["format"] != 1 or index["archive"] != self.scope
                or not isinstance(index["files"], dict)):
            raise ValueError("Unknown report index")
        _day(index["first"])
        for key, meta in index["files"].items():
            _day(key)
            if (not isinstance(meta, list) or len(meta) != 2 or type(meta[0]) is not int
                    or not isinstance(meta[1], str) or not re.fullmatch("[a-f0-9]{64}", meta[1])):
                raise ValueError("Invalid report metadata")
        if pending.exists():
            _check(pending)
            pending.unlink()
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
        if meta and meta[0] > int(time.time() * 1000) - RETENTION:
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
        except ERRORS:
            status, saved = "error", {}
        with self._lock:
            self._status, self._saved = status, saved
        # An unrelated snapshot error must not suspend expiry of managed corrections.
        self.corrections(None, now_ms)
        return status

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

    def _corrections(self, context, now, change):
        _check(self.folder, folder=True)
        path = self.annotations
        staging = ".writing-corrections"
        pending = self.folder / staging
        exists = path.exists() or path.is_symlink()
        doc = dict(format=1, archive=self.scope, days={})
        if exists:
            doc = json.loads(_read(path, 131072), object_pairs_hook=unique_fields)
            if (not isinstance(doc, dict) or set(doc) != {"format", "archive", "days"}
                    or doc["format"] != 1 or doc["archive"] != self.scope or not isinstance(doc["days"], dict)):
                raise ValueError("Unknown annotations")
        days = doc["days"]
        before = json.dumps(doc, sort_keys=True)
        for key in list(days):
            day = _day(key)
            check_record(day, days[key], self.zone)
            if window(day, self.zone)[0] <= now - RETENTION:
                del days[key]
        if change is not None and window(_day(change["date"]), self.zone)[0] <= now - RETENTION:
            raise CorrectionError(404)
        updates = annotate(context, days, self.zone, now, change) if context else []
        if context is None or change is not None:
            if pending.exists() and (exists or change is not None):
                _check(pending)
                pending.unlink()
            after = json.dumps(doc, sort_keys=True)
            if after != before:
                if len(after) > 131072:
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
        cutoff = now - RETENTION
        healthy, missing, errors = {}, [], []
        for key, meta in list(files.items()):
            try:
                self._verified(key, meta)
                if meta[0] <= cutoff:
                    self._file(key).unlink()
                else:
                    healthy[key] = meta
                    continue
            except FileNotFoundError:
                pass
            except ERRORS:
                errors.append("error")  # Never delete or replace an altered file.
                continue
            del files[key]
            self._store(index)

        for days in range(DAYS):
            morning = latest - days * DAY
            if morning < first:
                break
            key = morning.isoformat()
            start, end = window(morning, self.zone)
            if start > cutoff and key not in files:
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

    def run(self, snapshot, stop):
        while not stop.is_set():
            result = self.check(snapshot, int(time.time() * 1000))
            stop.wait(5 if result == "catching_up" else 30)
