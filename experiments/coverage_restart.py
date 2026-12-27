"""Two disposable writers and three invented sources. Never open a real archive.

Time is UTC minutes from 05:00 UTC, 2030-11-03. The synthetic local clock
repeats 01:00 at minute 240. No detection results or permissions are stored.
"""
from contextlib import closing
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
import sqlite3
import tempfile


MINUTES = 600  # Fall-back night, 22:00 to 07:00.
EXPIRES = MINUTES + 120
SLOTS = 30
PAGES = 64


class Sample(IntEnum):
    UNSCHEDULED = 0
    NO_REPLY = 1
    PERSON_ONLY = 2
    SCENE_ONLY = 3
    BOTH_USABLE = 4


@dataclass(frozen=True)
class Placement:
    room: int
    generation: int  # Change on a move, Stop or new permission, even on return.
    since: int = 0


def roster():
    return {s: Placement(s, 1) for s in range(3)}


def minute(sample=Sample.BOTH_USABLE):
    return bytes([sample]) * SLOTS


def offset(utc):
    return -420 if utc < 240 else -480


def stamp(utc):
    local = (5*60 + utc + offset(utc)) % 1440
    return f"{local//60:02d}:{local%60:02d} {offset(utc)//60:+03d}00"


@dataclass(frozen=True)
class Block:
    start: int
    offset: int
    writer: int
    samples: bytes


class Rehearsal:
    """Only the caller supplies current permissions. A new open replaces the writer.

    Commit one complete minute for all active sources. A lost source supplies
    explicit missing outcomes. A minute without a transaction is unmeasured.
    """

    def __init__(self, folder, now, allowed):
        self.db = sqlite3.connect(Path(folder) / "invented.sqlite3", timeout=0)
        self.active = {}
        self.opened = self.now = now
        try:
            self.db.execute("PRAGMA page_size=4096")
            self.db.execute(f"PRAGMA max_page_count={PAGES}")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS control(
                    id INTEGER PRIMARY KEY CHECK(id=1), writer INTEGER, latest INTEGER, boundary INTEGER);
                INSERT OR IGNORE INTO control VALUES(1,0,-1,0);
                CREATE TABLE IF NOT EXISTS samples(
                    source INTEGER CHECK(source BETWEEN 0 AND 2),
                    start INTEGER CHECK(start BETWEEN 0 AND 599),
                    room INTEGER, generation INTEGER, offset INTEGER, writer INTEGER,
                    outcomes BLOB CHECK(length(outcomes)=30),
                    PRIMARY KEY(source,start)) WITHOUT ROWID;
            """)
            with self.db:
                self.db.execute("UPDATE control SET writer=writer+1")
                self.writer = self.db.execute("SELECT writer FROM control").fetchone()[0]
                self._check(now)
                active = self._apply(now, allowed)
            self.active = active
        except Exception:
            self.close()
            raise

    def close(self):
        self.db.close()

    def _apply(self, now, allowed):
        # Reconcile before exposing any data, including a restored copy.
        current = dict(allowed) if now < EXPIRES else {}
        if not current.keys() <= {0, 1, 2}:
            raise ValueError("Only three invented sources")
        for source in range(3):
            place = current.get(source)
            if place is None:
                self.db.execute("DELETE FROM samples WHERE source=?", (source,))
            else:
                self.db.execute("""DELETE FROM samples WHERE source=? AND
                                (room<>? OR generation<>? OR start<?)""",
                                (source, place.room, place.generation, place.since))
        return current

    def _check(self, now):
        if now < self.now:
            raise ValueError("Time went backwards")
        self.now = now
        writer, latest, boundary = self.db.execute("SELECT writer,latest,boundary FROM control").fetchone()
        if writer != self.writer:
            raise ValueError("Replaced writer")
        if now < boundary:
            raise ValueError("Clock predates previous session")
        if now > boundary:
            self.db.execute("UPDATE control SET boundary=?", (now,))
        return latest

    def change(self, now, allowed):
        """Stop, removal and expiry do not depend on another camera reply."""
        self.active = {}
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._check(now)
            active = self._apply(now, allowed)
        self.active = active

    def save(self, now, start, batch):
        """Accept only just-finished minutes from this writer and placement."""
        if now >= EXPIRES:
            self.change(now, {})
            raise ValueError("Expired")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            latest = self._check(now)
            if (not self.active or self.active.keys() != batch.keys() or
                    not self.opened <= start < MINUTES or start != now-1 or start <= latest):
                raise ValueError("Incomplete, duplicate or late round")
            for source, (place, data) in batch.items():
                if place != self.active[source] or place.since > start:
                    raise ValueError("Stale placement")
                if type(data) is not bytes or len(data) != SLOTS or max(data) > Sample.BOTH_USABLE:
                    raise ValueError("Invalid slots")
                self.db.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?)",
                                (source, start, place.room, place.generation, offset(start), self.writer, data))
            self.db.execute("UPDATE control SET latest=?", (start,))

    def read(self, now):
        """Even adjacent minutes cannot join across writers. Never interpolate slots."""
        if now >= EXPIRES:
            self.change(now, {})
        spans = {s: [] for s in self.active}
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._check(now)
            for source, place in self.active.items():
                rows = self.db.execute("""SELECT start,offset,writer,outcomes FROM samples
                    WHERE source=? AND room=? AND generation=? AND start>=? AND start<? ORDER BY start""",
                    (source, place.room, place.generation, place.since, now))
                last = None
                for row in rows:
                    block = Block(*row)
                    if not last or block.writer != last.writer or block.start != last.start + 1:
                        spans[source].append([])
                    spans[source][-1].append(block)
                    last = block
        return spans


def batch(allowed):
    return {s: (place, minute()) for s, place in allowed.items()}


def replay(folder):
    current = roster()
    with closing(Rehearsal(folder, 0, current)) as first:
        for t in range(235):
            first.save(t+1, t, batch(current))
    # Six missing minutes across the backwards clock change. No event backfill.
    with closing(Rehearsal(folder, 241, current)) as second:
        for t in range(241, MINUTES):
            checks = batch(current)
            if t == 242:
                checks[1] = current[1], minute(Sample.NO_REPLY)
                checks[2] = current[2], minute(Sample.SCENE_ONLY)
            second.save(t+1, t, checks)
        spans = second.read(MINUTES)
        size = second.db.execute("PRAGMA page_count").fetchone()[0] * 4096
    return spans, size


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        recovered, size = replay(directory)
        for source, runs in recovered.items():
            print(f"Fixture {source}", [(stamp(run[0].start), stamp(run[-1].start+1)) for run in runs])
        print("Unmeasured minutes per source", MINUTES-sum(map(len, recovered[0])))
        print("Fixture SQLite bytes", size, "main-file limit", PAGES*4096)
