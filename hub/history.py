"""Private, rolling SQLite event archive. Event lists never select image blobs."""
import argparse
import base64
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import struct
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .retention import APP_ID, DAYS, PHOTO_MS, archive_policy, cutoff

PAGE_SIZE = 100
BUDGET = 10 * 1024**3
RESERVE = 1024**3
MAX_JPEG = 2_097_152
TYPES = {"person_detected", "view_brighter", "view_darker", "motion_in_view", "doorway_motion"}


class ArchiveSettingsError(ValueError):
    """Safe, actionable configuration error. Never include private values."""


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return fields


def consent_map(sources):
    """Keep an explicit decision for every ID, including offline sources."""
    decisions = {}
    if not isinstance(sources, list) or not 1 <= len(sources) <= 16:
        raise ArchiveSettingsError("Restore the complete source roster before opening history.")
    for entry in sources:
        name = entry.get("id") if isinstance(entry, dict) else None
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name)
                or name in decisions or type(entry.get("enabled")) is not bool
                or type(entry.get("event_images")) is not bool):
            raise ArchiveSettingsError(
                "Restore unique source IDs and explicit enabled and event_images booleans in settings.")
        decisions[name] = entry["enabled"] and entry["event_images"]
    return decisions


def millis(stamp):
    dt = datetime.fromisoformat(stamp)
    if dt.tzinfo is None:
        raise ValueError("An event time needs a UTC offset.")
    return round(dt.timestamp()*1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds")


class PageCursor:
    def __init__(self, key):
        self.key = key

    def make(self, ms, event_id, room, kind, *, grouped=False):
        raw = struct.pack(">q", ms) + bytes.fromhex(event_id)
        scope = json.dumps([room, kind, "sightings"] if grouped else [room, kind], ensure_ascii=True).encode()
        tag = hmac.digest(self.key, raw + scope, "sha256")[:16]
        return base64.urlsafe_b64encode(raw + tag).decode()

    def parse(self, before, room, kind, *, grouped=False, until=None):
        if room is not None and (not isinstance(room, str) or not 1 <= len(room) <= 64):
            raise ValueError("Invalid room filter.")
        if kind is not None and kind not in TYPES:
            raise ValueError("Invalid event type.")
        if until is not None:
            if before is not None or type(until) is not int or not 0 < until <= 253402300799999:
                raise ValueError("Invalid exclusive timeline end.")
            # The empty ID sorts before every actual event in that millisecond.
            # All subsequent pages are strictly older than their signed cursor.
            return until, ""
        if before is None:
            return None
        if not isinstance(before, str) or not re.fullmatch(r"[A-Za-z0-9_-]{48}", before):
            raise ValueError("Invalid event cursor.")
        raw = base64.urlsafe_b64decode(before)
        ms, = struct.unpack(">q", raw[:8])
        event_id = raw[8:20].hex()
        if not hmac.compare_digest(before, self.make(ms, event_id, room, kind, grouped=grouped)):
            raise ValueError("Invalid event cursor.")
        return ms, event_id


def supervisor_identity(db, decisions):
    """Check exact roster and consent without reconciling or purging any data."""
    if not decisions:
        raise ArchiveSettingsError("Restore the approved event archive.")
    archive_policy(db)
    values = dict(db.execute("SELECT key,value FROM settings WHERE key IN ('cursor','source_roster')"))
    try:
        roster = json.loads(values["source_roster"], object_pairs_hook=unique_fields)
        cursor = values["cursor"]
        if (not isinstance(cursor, bytes) or len(cursor) != 32 or not isinstance(roster, dict)
                or any(type(active) is not bool for active in roster.values())
                or {name for name, active in roster.items() if active} != decisions.keys()
                or any(name not in roster for name, in db.execute("SELECT DISTINCT source_id FROM events"))):
            raise ValueError
        owners = db.execute("SELECT DISTINCT e.source_id FROM images i LEFT JOIN events e ON e.id=i.id")
        if not all(decisions.get(name) is True for name, in owners):
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ArchiveSettingsError("Restore matching history, sources and consent before restarting.") from error
    return hashlib.sha256(cursor).digest()


class History:
    """One serialized writer/reader. Independent importers use SQLite transactions."""
    def __init__(self, path, *, decisions=None, confirmed_removals=(), expected_archive=None):
        self.path = Path(path).expanduser().resolve()
        existing = expected_archive is not None
        if self.path.is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Keep the private event archive outside the repository.")
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "posix" and (self.path.parent.stat().st_mode & 0o077):
            raise PermissionError("Choose an owner-only directory for the private event archive.")
        os.close(os.open(self.path, os.O_RDWR if existing else os.O_CREAT | os.O_RDWR, 0o600))
        if os.name == "posix" and self.path.stat().st_mode & 0o077:
            raise PermissionError("The event archive must be readable only by its owner.")
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=rw" if existing else self.path,
                                  uri=existing, timeout=.5, check_same_thread=False)
        self.evicted_images = self.evicted_events = self.skipped_images = 0
        try:
            app = self.scalar("PRAGMA application_id")
            if existing and (confirmed_removals or supervisor_identity(self.db, decisions) != expected_archive):
                raise ArchiveSettingsError("The archive changed after enable.")
            new = app == 0 and not self.scalar("SELECT count(*) FROM sqlite_master")
            self.annual_since = None if new else archive_policy(self.db)
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA secure_delete=ON")
            if new:
                self.db.execute("PRAGMA auto_vacuum=FULL")
            with self.db:
                if new:
                    self.db.execute("BEGIN IMMEDIATE")
                    self.db.execute(f"PRAGMA application_id={APP_ID}")
                self.db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value BLOB NOT NULL)")
                self.db.execute("INSERT OR IGNORE INTO settings VALUES ('cursor',?)", (secrets.token_bytes(32),))
                self.db.execute("""CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY, ms INTEGER NOT NULL, type TEXT NOT NULL, source_id TEXT NOT NULL,
                    label TEXT NOT NULL, room TEXT NOT NULL, direction TEXT)""")
                self.db.execute("""CREATE TABLE IF NOT EXISTS images (
                    id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, jpeg BLOB NOT NULL)""")
                for name, columns in (("time", "ms,id"), ("room", "room,ms,id"), ("kind", "type,ms,id"), ("source", "source_id")):
                    self.db.execute(f"CREATE INDEX IF NOT EXISTS events_{name} ON events({columns})")
            self.cursor = PageCursor(self.scalar("SELECT value FROM settings WHERE key='cursor'"))
            self.page_bytes = self.scalar("PRAGMA page_size")
            self.db.execute(f"PRAGMA max_page_count={max(1, BUDGET//self.page_bytes)}")
            self.last_prune = -float("inf")
            self.photo_watermark = None
            if decisions is not None and not existing:
                self.reconcile(decisions, confirmed_removals)
            self.prune()
        except BaseException:
            self.db.close()
            raise

    def scalar(self, sql, args=()):
        return self.db.execute(sql, args).fetchone()[0]

    def report_scope(self):
        """Identify this archive across moves without exporting the private cursor key."""
        return report_scope(self.cursor.key)

    def cutoff(self):
        return cutoff(int(time.time() * 1000), self.annual_since)

    def _expire_images(self, until):
        # On first open scan only the image index. Then walk the newly expired
        # part of the event time index. Never select JPEGs or rescan a year
        # of events on each pass. A failed batch leaves the old watermark.
        if self.photo_watermark is None or until < self.photo_watermark:
            cursor = ""
            while True:
                keys = self.db.execute("""SELECT i.id FROM images i CROSS JOIN events e ON e.id=i.id
                    WHERE i.id>? AND e.ms<=? ORDER BY i.id LIMIT 32""", (cursor, until)).fetchall()
                if not keys:
                    break
                with self.db:
                    self.db.executemany("DELETE FROM images WHERE id=?", keys)
                cursor = keys[-1][0]
        else:
            while True:
                with self.db:
                    removed = self.db.execute("""DELETE FROM images WHERE id IN (
                        SELECT e.id FROM events e CROSS JOIN images i ON i.id=e.id
                        WHERE e.ms>? AND e.ms<=? ORDER BY e.ms,e.id LIMIT 32)""",
                        (self.photo_watermark, until)).rowcount
                if removed < 32:
                    break
        self.photo_watermark = until

    def prune(self):
        now = time.monotonic()
        if now-self.last_prune >= 60:
            if self.annual_since is not None:
                self._expire_images(photo_cutoff())
            cutoff = self.cutoff()
            while True:
                with self.db:
                    count = self.db.execute("""DELETE FROM events WHERE id IN (
                        SELECT id FROM events WHERE ms<=? ORDER BY ms,id LIMIT 32)""", (cutoff,)).rowcount
                if count < 32:
                    break
            self.last_prune = now

    def _make_space(self, needed, keep_metadata=False):
        # FULL auto-vacuum truncates the main DB at commit. Count reusable pages
        # once, both as available capacity and as pages needing no new disk space.
        if needed >= BUDGET:
            return False
        while True:
            free_pages = self.scalar("PRAGMA freelist_count") * self.page_bytes
            used = self.scalar("PRAGMA page_count") * self.page_bytes - free_pages
            free = shutil.disk_usage(self.path.parent).free
            if free + used + free_pages < RESERVE + needed:
                return False  # Evicting the entire archive could not make this write viable.
            deficit = max(used + needed - BUDGET, RESERVE + needed - free - free_pages)
            if deficit <= 0:
                return True
            batch = self.db.execute("""SELECT i.id,length(i.jpeg) FROM images i CROSS JOIN events e ON i.id=e.id
                                     ORDER BY e.ms,e.id LIMIT 8""").fetchall()
            if batch:
                keys, reclaimed = [], 0
                for key, size in batch:
                    keys.append((key,))
                    reclaimed += size
                    if reclaimed >= deficit:
                        break
                with self.db:
                    self.db.executemany("DELETE FROM images WHERE id=?", keys)
                self.evicted_images += len(keys)
            elif used + needed > BUDGET and not keep_metadata:
                with self.db:
                    removed = self.db.execute("""DELETE FROM events WHERE id IN (
                        SELECT id FROM events ORDER BY ms,id LIMIT 100)""").rowcount
                self.evicted_events += removed
                if not removed:
                    return False
            else:
                # The volume is full of other files. Preserve the existing metadata.
                return False

    def import_event(self, event, jpeg=None):
        key, ms = event["id"], millis(event["at"])
        if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{24}", key) or event["type"] not in TYPES:
            raise ValueError("Invalid event identity.")
        if ms <= self.cutoff() or (self.annual_since is not None and ms > int(time.time() * 1000)):
            return False
        if jpeg is not None and (not isinstance(jpeg, bytes) or not 0 < len(jpeg) <= MAX_JPEG):
            raise ValueError("Invalid event image length.")
        fields = (key, ms, event["type"], event["source_id"], event["label"], event["room"], event.get("direction"))
        self.prune()
        existing = self.db.execute("SELECT * FROM events WHERE id=?", (key,)).fetchone()
        if existing:
            if existing != fields:
                raise ValueError("Conflicting event identity.")
            if jpeg and not self.scalar("SELECT EXISTS(SELECT 1 FROM images WHERE id=?)", (key,)):
                self.attach(key, jpeg)
            return True
        if not self._make_space(self.page_bytes*3):
            raise OSError("Insufficient space for event history.")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?)", fields)
        if jpeg is not None:
            self.attach(key, jpeg)
        return True

    def attach(self, key, jpeg):
        if len(jpeg) > MAX_JPEG:
            raise ValueError("Invalid event image length.")
        if not self.scalar("SELECT EXISTS(SELECT 1 FROM events WHERE id=? AND ms>?)", (key, photo_cutoff())):
            return False
        if not self._make_space(len(jpeg) + self.page_bytes*2, keep_metadata=True):
            self.skipped_images += 1
            return False
        with self.db:
            return self.db.execute("""INSERT OR IGNORE INTO images SELECT id,? FROM events
                               WHERE id=? AND ms>?""", (jpeg, key, photo_cutoff())).rowcount == 1

    def purge(self, source):
        while True:
            with self.db:
                count = self.db.execute("""DELETE FROM images WHERE id IN (SELECT i.id FROM events e JOIN images i
                    ON e.id=i.id WHERE e.source_id=? LIMIT 32)""", (source,)).rowcount
            if count < 32:
                break

    def reconcile(self, decisions, confirmed_removals=()):
        """Validate the entire roster before acting on any negative decision."""
        if not isinstance(decisions, dict) or not decisions or any(
                type(value) is not bool for value in decisions.values()):
            raise ArchiveSettingsError("Restore explicit still consent for every configured source.")
        row = self.db.execute("SELECT value FROM settings WHERE key='source_roster'").fetchone()
        try:
            roster = json.loads(row[0], object_pairs_hook=unique_fields) if row else {}
            if (not isinstance(roster, dict) or (row and not any(roster.values()))
                    or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) or type(active) is not bool
                           for name, active in roster.items())):
                raise ValueError
        except (TypeError, ValueError) as error:
            raise ArchiveSettingsError("Restore a consistent backup of the archive and source settings.") from error
        # Older archives have no roster. Even metadata-only events prove a source existed.
        saved = roster.copy()
        for source, in self.db.execute("SELECT DISTINCT source_id FROM events"):
            roster.setdefault(source, True)
        retired = {name for name, active in roster.items() if not active}
        missing = roster.keys() - retired - decisions.keys()
        if missing != set(confirmed_removals) or retired.intersection(decisions):
            raise ArchiveSettingsError(
                "Source roster mismatch. Restore matching settings and routes, or explicitly confirm "
                "each deliberate removal with --confirm-remove-source. Do not reuse retired IDs.")
        if self.scalar("SELECT EXISTS(SELECT 1 FROM images i LEFT JOIN events e ON i.id=e.id WHERE e.id IS NULL)"):
            raise ArchiveSettingsError("History contains an unassigned still. Restore a consistent backup.")
        # Keep retirement durable across the small, separately committed purge
        # batches. An interrupted removal cannot be reversed by an old settings file.
        updated = dict.fromkeys(decisions, True) | dict.fromkeys(missing | retired, False)
        if saved != updated:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO settings VALUES ('source_roster',?)",
                                (json.dumps(updated, sort_keys=True),))
        for source in missing | retired | {name for name, allowed in decisions.items() if not allowed}:
            self.purge(source)

    def records(self, cutoff, boundary, room_ids, kind, limit=None, *, check_neighbors=False, check_images=True):
        """Stream matching metadata newest first. An open-ended scan stops when its caller has a full page."""
        where, args = ["e.ms>?"], [cutoff]
        if boundary is not None:
            where.append("(e.ms,e.id)<(?,?)")
            args.extend(boundary)
        if room_ids is not None:
            where.append("e.room IN (" + ",".join("?" for _ in room_ids) + ")")
            args.extend(room_ids)
        if kind is not None:
            where.append("e.type=?")
            args.append(kind)
        neighbor = "NULL"
        if check_neighbors and (room_ids is not None or kind is not None):
            # A filtered-out change still interrupts a run. The time index can
            # find the immediately newer raw event without scanning skipped rooms.
            neighbor = """(SELECT n.id FROM events n WHERE (n.ms,n.id)>(e.ms,e.id)
                           ORDER BY n.ms,n.id LIMIT 1)"""
        image = "NULL"
        if check_images:
            image = "CASE WHEN e.ms>? THEN EXISTS(SELECT 1 FROM images i WHERE i.id=e.id) ELSE 0 END"
            args.insert(0, photo_cutoff())
        sql = f"""SELECT e.ms,e.id,e.type,e.source_id,e.label,e.room,e.direction,
            {image}, {neighbor} FROM events e WHERE """
        sql += " AND ".join(where) + " ORDER BY e.ms DESC,e.id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        yield from self.db.execute(sql, args)

    def rooms_since(self, cutoff):
        # Seek to the next room on the (room,ms,id) index. DISTINCT otherwise
        # walks every event in the year on every page, under the camera lock.
        sql = """WITH RECURSIVE names(room) AS (
                     SELECT min(room) FROM events
                     UNION ALL
                     SELECT (SELECT min(room) FROM events WHERE room>names.room)
                       FROM names WHERE room IS NOT NULL
                 ) SELECT room FROM names WHERE room IS NOT NULL AND
                   EXISTS(SELECT 1 FROM events WHERE room=names.room AND ms>?) ORDER BY room"""
        return [room for room, in self.db.execute(sql, (cutoff,))]

    def has_event_between(self, older, newer):
        return self.scalar("SELECT EXISTS(SELECT 1 FROM events WHERE (ms,id)>(?,?) AND (ms,id)<(?,?))",
                           (*older, *newer))

    def page(self, before=None, room=None, kind=None, *, include_rooms=True, room_ids=None, until=None):
        boundary = self.cursor.parse(before, room, kind, until=until)
        cutoff = self.cutoff()
        if room is not None and room_ids is None:
            room_ids = (room,)
        rows = list(self.records(cutoff, boundary, room_ids, kind, limit=PAGE_SIZE+1))
        events = [dict(id=key, at=iso(ms), type=t, source_id=s, label=label, room=r, direction=d, has_image=bool(im))
                  for ms, key, t, s, label, r, d, im, _ in rows[:PAGE_SIZE]]
        token = self.cursor.make(*rows[-2][:2], room, kind) if len(rows) > PAGE_SIZE else None
        rooms = self.rooms_since(cutoff) if include_rooms else []
        return dict(events=events, next_cursor=token, rooms=rooms)

    def available_images(self, keys, allowed):
        """Bounded metadata lookup for selected morning examples, no image reads."""
        if not keys or not allowed:
            return set()
        sql = ("SELECT e.id, e.source_id FROM events e WHERE e.ms>? AND e.id IN ("
               + ",".join("?" for _ in keys) + ") AND EXISTS(SELECT 1 FROM images WHERE id=e.id)")
        return {key for key, source in self.db.execute(sql, (photo_cutoff(), *keys)) if source in allowed}

    def image(self, key, allowed=None):
        sql = "SELECT i.jpeg FROM images i JOIN events e ON i.id=e.id WHERE i.id=? AND e.ms>?"
        args = [key, photo_cutoff()]
        if allowed is not None:
            if not allowed:
                return None
            sql += " AND e.source_id IN (" + ",".join("?" for _ in allowed) + ")"
            args.extend(allowed)
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def report_scope(cursor):
    return hmac.digest(cursor, b"AmbientGuardian/morning-archive/v1", "sha256").hex()


def photo_cutoff():
    return int(time.time() * 1000) - PHOTO_MS


def import_dashboard(base, token_file, database):
    address = urlsplit(base)
    if (address.scheme != "http" or address.hostname not in ("127.0.0.1", "::1") or address.username
            or address.password or address.path not in ("", "/") or address.query or address.fragment):
        raise ValueError("Use the numeric loopback origin of the existing dashboard.")
    token = Path(token_file).read_text(encoding="ascii").strip()
    def fetch(path, limit):
        conn = http.client.HTTPConnection(address.hostname, address.port or 80, timeout=4)
        try:
            conn.request("GET", path, headers={"Authorization": "Bearer "+token, "Cache-Control": "no-store"})
            response = conn.getresponse()
            data = response.read(limit+1)
            if len(data) > limit:
                raise ValueError("Dashboard response exceeded its size limit.")
            return response.status, response.getheader("Content-Type", "").split(";")[0], data
        finally:
            conn.close()
    status, mime, data = fetch("/api/state", 2*1024*1024)
    if status != 200 or mime != "application/json":
        raise ValueError("The existing dashboard did not return an authenticated state.")
    state = json.loads(data, object_pairs_hook=unique_fields)
    decisions = consent_map(state["sources"])
    allowed = {source for source, keep in decisions.items() if keep}
    if any(event["source_id"] not in decisions for event in state.get("events", [])):
        raise ArchiveSettingsError("Check the complete source roster before importing events.")
    count = available = missing = 0
    with History(database, decisions=decisions) as history:
        for event in state.get("events", []):
            jpeg = None
            if not re.fullmatch(r"[a-f0-9]{24}", event["id"]):
                raise ValueError("Invalid event ID in dashboard response.")
            if event["source_id"] in allowed and event.get("has_image") and millis(event["at"]) > photo_cutoff():
                code, kind, body = fetch("/api/events/"+event["id"]+"/image", MAX_JPEG)
                if code == 200 and kind == "image/jpeg" and body.startswith(b"\xff\xd8"):
                    jpeg = body
                elif code == 404:
                    missing += 1
                else:
                    raise OSError("Could not verify an event image from the existing dashboard.")
            if history.import_event(event, jpeg):
                count += 1
                if jpeg is not None and millis(event["at"]) > photo_cutoff():
                    if history.image(event["id"], allowed) != jpeg:
                        raise OSError("Imported event image did not pass verification.")
                    available += 1
    return count, available, missing


if __name__ == "__main__":
    from .leases import lease, writer_path

    parser = argparse.ArgumentParser(description="Copy the existing local dashboard's retained events into private history.")
    parser.add_argument("--import-from", required=True)
    parser.add_argument("--viewer-token-file", type=Path, required=True)
    parser.add_argument("--database", type=Path, required=True)
    options = parser.parse_args()
    try:
        options.database = options.database.expanduser().resolve()
        if options.database.is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Keep private data outside the repository.")
        options.database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with lease(writer_path(options.database)) as free:
            if not free:
                raise ValueError("Dashboard history is in use.")
            events, images, expired = import_dashboard(options.import_from, options.viewer_token_file, options.database)
    except (OSError, sqlite3.Error, ValueError, KeyError, http.client.HTTPException) as error:
        parser.exit(1, f"History import failed ({type(error).__name__}). Check local pairing, storage and connectivity.\n")
    print(f"Events processed: {events}. Matched images verified: {images}. Images no longer available: {expired}.")
