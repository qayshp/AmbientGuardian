"""Archive policy and explicit offline conversion. Opening a dashboard never opts in."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import argparse
import json
import os
from pathlib import Path
import sqlite3
import time

from .leases import lease, writer_path


APP_ID = 0x41474831
ANNUAL_ID = 0x41474859  # AGHY. Earlier writers must reject this before pruning.
DAY_MS = 86_400_000
DAYS = 15
PHOTO_MS = DAYS * DAY_MS


def anniversary_cutoff(now):
    """Inclusive expiry in UTC milliseconds. A Feb 29 event ages out on March 1."""
    dt = datetime.fromtimestamp(now // 1000, timezone.utc)
    if (dt.month, dt.day) == (2, 29):
        # No additional anniversary on the extra day. Include all of last March 1.
        march = (dt + timedelta(days=1)).replace(year=dt.year - 1, hour=0, minute=0, second=0)
        return int(march.timestamp()) * 1000 - 1
    return int(dt.replace(year=dt.year - 1).timestamp()) * 1000 + now % 1000


def cutoff(now, annual_since):
    if annual_since is None:
        return now - PHOTO_MS
    # Opting in cannot resurrect something that had already expired.
    return max(annual_since - PHOTO_MS, anniversary_cutoff(now))


def archive_policy(db):
    """Require consistent independent markers before allowing any writer to run."""
    app, = db.execute("PRAGMA application_id").fetchone()
    if app not in (APP_ID, ANNUAL_ID):
        raise ValueError("Unrecognized event archive")
    row = db.execute("SELECT value FROM settings WHERE key='annual_since_ms'").fetchone()
    if app == APP_ID and row is None:
        return None
    if app == ANNUAL_ID and row and type(row[0]) is int and 0 < row[0] < 253402300800000:
        return row[0]
    raise ValueError("Restore consistent event retention markers")


def _ordinary(path):
    path = Path(path).expanduser().absolute()
    if (path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1
            or path.is_relative_to(Path(__file__).resolve().parents[1])
            or (os.name == "posix" and (path.parent.stat().st_mode | path.stat().st_mode) & 0o077)):
        raise ValueError("Expected an existing private file")
    return path


def change_policy(database, settings, *, enable, preview=False):
    """One leased SQLite transaction. Keep every event, still, roster and cursor intact.

    A failed pilot may be backed out only while all records still fit the short
    format. Never restore a stale copy over intervening writes.
    """
    from .history import consent_map, supervisor_identity, unique_fields
    from .report_store import check_transition

    path = _ordinary(database)
    settings = _ordinary(settings)
    with lease(writer_path(path)) as free:
        if not free:
            raise ValueError("Stop the archive writer before conversion")
        document = json.loads(settings.read_text("utf-8-sig"), object_pairs_hook=unique_fields)
        decisions = consent_map(document["sources"])
        mode = "ro" if preview else "rw"
        with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=1)) as db, db:
            db.execute("BEGIN" if preview else "BEGIN EXCLUSIVE")
            since = archive_policy(db)
            supervisor_identity(db, decisions)
            now = int(time.time() * 1000)
            if (since is not None) == enable:
                return False
            if not enable and not 0 <= now - since < DAY_MS:
                raise ValueError("The one-day recovery window has ended")
            if not enable and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='nightly_numbers'").fetchone():
                raise ValueError("Use a compatible annual writer for a compact history archive")
            if db.execute("SELECT 1 FROM events WHERE ms<=? OR ms>? LIMIT 1", (now-PHOTO_MS, now)).fetchone():
                raise ValueError("History does not fit the short policy. Check the clock and original writer.")
            check_transition(path, db, now)
            if preview:
                return True
            if enable:
                db.execute("INSERT INTO settings VALUES ('annual_since_ms',?)", (now,))
                db.execute(f"PRAGMA application_id={ANNUAL_ID}")
            else:
                db.execute("DELETE FROM settings WHERE key='annual_since_ms'")
                db.execute(f"PRAGMA application_id={APP_ID}")
            if archive_policy(db) != (now if enable else None):
                raise ValueError("Archive marker change failed")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--settings", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--enable-year", action="store_true", help="keep details one year and images up to 15 days")
    mode.add_argument("--undo-upgrade", action="store_true", help="only within 24 hours while all data fits")
    parser.add_argument("--preview", action="store_true", help="check eligibility without changing the archive")
    args = parser.parse_args()
    try:
        changed = change_policy(args.database, args.settings, enable=args.enable_year, preview=args.preview)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error) as exc:
        parser.exit(1, f"Retention check failed ({type(exc).__name__}). Check the archive safety guide.\n")
    if not changed:
        print("Policy already selected.")
    else:
        print("Eligible. No change made." if args.preview else "Retention updated. No event or photo was copied.")


if __name__ == "__main__":
    main()
