"""Disposable only. Compare photo and event expiry without accepting an archive path."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from hub.history import APP_ID, History
from hub.corrections import check_record
from hub.morning import window
from hub.report_store import MorningReports

DAY = 86_400_000
PHOTO_TTL = 15 * DAY
LAB_ID = APP_ID + 1  # An incompatible test identifier, never a production migration.


def detail_cutoff(now):
    """Same instant one UTC calendar year ago. Leap day expires by March 1."""
    instant = datetime.fromtimestamp(now // 1000, timezone.utc)
    if instant.month == 2 and instant.day == 29:
        first = (instant + timedelta(days=1)).replace(year=instant.year - 1, hour=0, minute=0, second=0)
        return int(first.timestamp()) * 1000 - 1
    return int(instant.replace(year=instant.year - 1).timestamp()) * 1000 + now % 1000


@contextmanager
def example(*, guarded=True):
    """New scratch directory and real empty pilot schema. No caller-supplied destination."""
    with TemporaryDirectory(prefix="ag-retention-") as folder:
        path = Path(folder) / "example.sqlite3"
        with History(path) as archive:
            db = archive.db
            if guarded:
                db.execute(f"PRAGMA application_id={LAB_ID}")
            # Model the lifecycle of companion files with tiny markers only.
            # The actual pilot uses a separate index and private files.
            db.executescript("""
                CREATE TABLE reports (start INTEGER PRIMARY KEY);
                CREATE TABLE corrections (start INTEGER PRIMARY KEY REFERENCES reports(start) ON DELETE CASCADE);
                CREATE TABLE nights (day INTEGER PRIMARY KEY, periods INTEGER, median_minutes INTEGER,
                                     longest_minutes INTEGER, eligible INTEGER NOT NULL, era INTEGER NOT NULL);
                CREATE TABLE reference (era INTEGER PRIMARY KEY, first_day INTEGER, last_day INTEGER,
                                        eligible_count INTEGER, median_count REAL);
            """)
            yield path, db


def seed(db, when, key=1):
    with db:
        db.execute("INSERT INTO events VALUES (?,?,'motion_in_view','a','Clock','room-a',NULL)",
                   (f"{key:024x}", when))
        db.execute("INSERT INTO reports VALUES (?)", (when,))
        db.execute("INSERT INTO corrections VALUES (?)", (when,))
        db.execute("INSERT INTO nights VALUES (?,4,55,97,1,1)", (when // DAY,))


def attach(db, now, key=1, *, consent=True):
    # Synthetic marker only. A late attachment cannot restart the original clock.
    if not consent:
        return False
    with db:
        return db.execute("""INSERT OR IGNORE INTO images
            SELECT id, x'00' FROM events WHERE id=? AND ms>? AND ms<=?""",
                          (f"{key:024x}", now - PHOTO_TTL, now)).rowcount == 1


def visibility(db, now, key=1, *, consent=True):
    """Enforce read expiry even before cleanup runs. No image bytes are selected."""
    row = db.execute("""SELECT e.ms, i.id IS NOT NULL FROM events e
        LEFT JOIN images i ON i.id=e.id WHERE e.id=? AND e.ms>? AND e.ms<=?""",
                     (f"{key:024x}", detail_cutoff(now), now)).fetchone()
    return row is not None, bool(row and consent and row[1] and row[0] > now - PHOTO_TTL)


def rotate(db, now, *, old_night_slots=None):
    """Rehearse independent deadlines and a bounded, oldest-first low-space path."""
    if db.execute("PRAGMA application_id").fetchone()[0] != LAB_ID:
        raise ValueError("Expected the disposable lab format")
    if old_night_slots is not None and (type(old_night_slots) is not int or old_night_slots < 0):
        raise ValueError("Invalid example slot count")
    cutoff = detail_cutoff(now)
    with db:
        db.execute("DELETE FROM images WHERE id IN (SELECT id FROM events WHERE ms<=?)",
                   (now - PHOTO_TTL,))
        db.execute("DELETE FROM reports WHERE start<=?", (cutoff,))
        db.execute("DELETE FROM events WHERE ms<=?", (cutoff,))
        if old_night_slots is not None:
            # Only the tail beyond the detail year competes for these slots.
            # A reference must survive rotation without becoming a rolling statistic.
            return db.execute("""DELETE FROM nights WHERE day IN (
                SELECT day FROM nights WHERE day<? ORDER BY day DESC LIMIT -1 OFFSET ?)""",
                              (cutoff // DAY, old_night_slots)).rowcount
        return 0


def old_writer_probe(guarded):
    """Demonstrate the danger of opening a longer history with the old writer."""
    now = int(time.time() * 1000)
    with example(guarded=guarded) as (path, db):
        seed(db, now - 30 * DAY)
        try:
            with History(path):
                pass
        except ValueError:
            if not guarded:
                raise
        return db.execute("SELECT count(*) FROM events").fetchone()[0]


def companion_probe(days=366):
    """Can ordinary file sizes alone rule out a one-line retention change?"""
    if not 1 <= days <= 366:
        raise ValueError("Expected at most a year of examples")
    with TemporaryDirectory(prefix="ag-index-") as folder:
        reports = MorningReports(Path(folder) / "example", "a" * 64, zone=timezone.utc)
        first = datetime(2032, 1, 1).date()
        index = reports._open(first)
        annotations = dict(format=1, archive=reports.scope, days={})
        # Deliberately heavy editing. Each morning supplies all three times.
        for i in range(days):
            day = first + timedelta(days=i)
            index["files"][str(day)] = [window(day, timezone.utc)[0], "a" * 64]
            original = {k: dict(time=t, reason="Invented observation with matching motion in the example window.")
                        for k, t in (("bedtime", "9:30 PM"), ("arrival", "9:45 PM"), ("start", "6:30 AM"))}
            record = dict(revision=1, original=original, bedtime="21:25", arrival="21:50", start="06:40")
            check_record(day, record, timezone.utc)
            annotations["days"][str(day)] = record
        # The current writer now checks the size before publishing as well.
        # Construct the oversized legacy fixture directly to probe both readers.
        reports.index.write_bytes(json.dumps(index, sort_keys=True).encode("ascii"))
        reports.annotations.write_bytes(json.dumps(annotations, sort_keys=True).encode("ascii"))
        rejected = []
        # Exercise the real reader at the first boundary so a successful read
        # cannot rotate away later dates from this size-only fixture.
        start = window(first, timezone.utc)[0]
        for name, read in (("index", lambda: reports._open(first)),
                           ("corrections", lambda: reports._corrections(None, start, None))):
            try:
                read()
            except ValueError as ex:
                if str(ex) != "Report too large":
                    raise
                rejected.append(name)
        return dict(index_bytes=reports.index.stat().st_size, correction_bytes=reports.annotations.stat().st_size,
                    too_large=rejected)


def size_trial(per_day):
    """Exercise the real event indexes plus simulated daily totals. No photo payloads."""
    if not 1 <= per_day <= 5000:
        raise ValueError("Use 1 to 5000 invented records per day")
    now = int(datetime(2032, 3, 1, tzinfo=timezone.utc).timestamp()) * 1000
    days = 380
    with example() as (path, db):
        with db:
            # Generate rows in chronological order, including an older tail.
            for day in range(days):
                base = now - (days-day) * DAY
                db.execute("""WITH RECURSIVE tick(n) AS (
                    VALUES(0) UNION ALL SELECT n+1 FROM tick WHERE n+1<?)
                    INSERT INTO events SELECT printf('%024x',?+n),?+n*?/?, 'motion_in_view',
                    'source-'||(n%3), 'Example clock', 'room-'||(n%3), NULL FROM tick""",
                           (per_day, day * per_day, base + 1, DAY, per_day))
                db.execute("INSERT INTO nights VALUES (?,4,55,97,1,1)", (base // DAY,))
                db.execute("INSERT INTO reports VALUES (?)", (base + 1,))
                db.execute("INSERT INTO corrections VALUES (?)", (base + 1,))
        rotate(db, now)
        results = {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                   for name in ("events", "images", "reports", "corrections", "nights")}
        if results != dict(events=366 * per_day, images=0, reports=366, corrections=366, nights=days):
            raise RuntimeError("Unexpected annual rollover")
        results["archive_MiB"] = round(path.stat().st_size / 2**20, 1)
        results["retired_old_summaries"] = rotate(db, now, old_night_slots=3)
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-day", type=int, default=30)
    args = parser.parse_args()
    print("Synthetic detail rows surviving an older writer (unguarded, guarded):",
          old_writer_probe(False), old_writer_probe(True))
    print("Synthetic year with a leap day:", size_trial(args.per_day))
    print("Current file limits with one heavily edited year:", companion_probe())
