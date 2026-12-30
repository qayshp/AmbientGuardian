"""Transfer checks on a disposable SQLite history. No operator files or live inputs."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
import unittest

from hub.history import ArchiveSettingsError, History, iso, supervisor_identity


class ArchiveCopyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / "source.sqlite3"
        self.copy = self.root / "backup.sqlite3"
        self.roster = {"one": True, "two": False, "silent": False}
        store = self.enterContext(History(self.source, decisions=self.roster))
        db = store.db
        # Force a synthetic WAL case, regardless of the pilot's journal mode.
        if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            self.skipTest("The test filesystem does not support SQLite WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
        self.assertEqual(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone(), (0, 0, 0))
        self.still = (Path(__file__).parent / "fixtures" / "chelsea.jpg").read_bytes()
        start = int(time.time() * 1000) - 60_000
        for i, name in enumerate(("one", "two")):
            event = dict(id=f"{i:024x}", source_id=name, label=f"Example {i}",
                         room=f"Room {i}", at=iso(start + i * 1000), type="motion_in_view")
            self.assertTrue(store.import_event(event, self.still if not i else None))
        self.assertFalse(db.in_transaction)
        with closing(sqlite3.connect(self.copy)) as destination:
            db.backup(destination)
        self.reference = self.snapshot(self.source)
        self.assertEqual(len(self.reference[0]), 2)
        self.assertEqual(self.reference[1], [("0" * 24, self.still)])

    def snapshot(self, path, roster=None):
        # Never reopen the destination as a writer just to verify a copy.
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertIsNone(db.execute("PRAGMA foreign_key_check").fetchone())
            supervisor_identity(db, self.roster if roster is None else roster)
            return (db.execute("SELECT * FROM events ORDER BY id").fetchall(),
                    db.execute("SELECT id, jpeg FROM images ORDER BY id").fetchall(),
                    db.execute("SELECT key, value FROM settings ORDER BY key").fetchall())

    def test_sqlite_backup_includes_committed_log_entries(self):
        # Negative control only. The base file can pass integrity yet miss the log.
        incomplete = self.root / "base-only.sqlite3"
        shutil.copyfile(self.source, incomplete)
        self.assertEqual(self.snapshot(incomplete)[0], [])
        self.assertEqual(self.snapshot(self.copy), self.reference)

    def test_matching_counts_and_sizes_cannot_prove_a_copy(self):
        with closing(sqlite3.connect(self.copy)) as db, db:
            db.execute("UPDATE images SET jpeg=zeroblob(length(jpeg))")
        events, images, settings = self.snapshot(self.copy)
        self.assertEqual(events, self.reference[0])
        self.assertEqual(settings, self.reference[2])
        self.assertEqual(len(images[0][1]), len(self.still))
        self.assertNotEqual(images, self.reference[1])
        self.assertEqual(self.snapshot(self.source), self.reference)

    def test_mismatched_image_consent_and_silent_source_refused_without_deletion(self):
        for wrong in (dict(self.roster, one=False), {"one": True, "two": False}):
            with self.assertRaises(ArchiveSettingsError):
                self.snapshot(self.copy, wrong)
            self.assertEqual(self.snapshot(self.copy), self.reference)
