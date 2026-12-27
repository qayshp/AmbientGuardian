"""Disposable synthetic databases only. No live settings, services or devices."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from experiments.coverage_restart import (
    EXPIRES, MINUTES, PAGES, SLOTS, Placement, Rehearsal, Sample, batch, minute,
    replay, roster, stamp,
)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.current = roster()

    def open(self, now, allowed=None):
        return Rehearsal(self.root, now, self.current if allowed is None else allowed)

    def test_two_sessions_across_a_fold_and_unavailable_peer(self):
        spans, size = replay(self.root)
        self.assertEqual(set(spans), set(self.current))
        self.assertLessEqual(size, PAGES*4096)
        for earlier, later in spans.values():
            self.assertEqual([len(earlier), len(later)], [235, 359])
            self.assertEqual(later[0].start - earlier[-1].start - 1, 6)
            self.assertNotEqual(earlier[0].writer, later[0].writer)
            self.assertEqual(stamp(earlier[1].start), "22:01 -0700")
            self.assertEqual(stamp(earlier[181].start), "01:01 -0700")
            self.assertEqual(stamp(later[0].start), "01:01 -0800")
            self.assertEqual((earlier[181].offset, later[0].offset), (-420, -480))
        self.assertEqual(spans[0][1][1].samples, minute())
        self.assertEqual(spans[1][1][1].samples, minute(Sample.NO_REPLY))
        self.assertEqual(spans[2][1][1].samples, minute(Sample.SCENE_ONLY))
        self.assertEqual(spans[1][1][2].samples, minute())

    def test_interrupted_commit_exposes_no_partial_minute(self):
        # Exit only this throwaway writer, after SQLite has inserted one row
        # inside the real save transaction. Never kill a dashboard or a parent.
        code = """
import os, sys
from experiments.coverage_restart import Rehearsal, roster, batch
child = Rehearsal(sys.argv[1], 0, roster())
child.save(1, 0, batch(roster()))
child.db.create_function("interrupt", 0, lambda: os._exit(73))
child.db.execute("CREATE TEMP TRIGGER die AFTER INSERT ON samples BEGIN SELECT interrupt(); END")
child.save(2, 1, batch(roster()))
"""
        result = subprocess.run([sys.executable, "-B", "-c", code, str(self.root)],
                                cwd=Path(__file__).resolve().parents[1], timeout=20)
        self.assertEqual(result.returncode, 73)
        with closing(self.open(2)) as resumed:
            self.assertEqual(resumed.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            resumed.save(3, 2, batch(self.current))
            for runs in resumed.read(3).values():
                self.assertEqual([[b.start for b in run] for run in runs], [[0], [2]])

    def test_skips_and_late_or_duplicate_slots_do_not_rewrite_history(self):
        with closing(self.open(0)) as writer:
            expected = bytes([Sample.SCENE_ONLY, Sample.UNSCHEDULED, Sample.PERSON_ONLY,
                              Sample.NO_REPLY, Sample.BOTH_USABLE] * 6)
            data = batch(self.current)
            data[0] = self.current[0], expected
            writer.save(1, 0, data)
            with self.assertRaises(ValueError):
                writer.save(1, 0, batch(self.current))
            with self.assertRaises(ValueError):
                writer.save(4, 1, batch(self.current))
            with self.assertRaises(ValueError):
                writer.read(1)
            for bad in (bytes(SLOTS-1), bytes(SLOTS+1), b"Z"*SLOTS):
                with self.assertRaises(ValueError):
                    writer.save(4, 3, data | {2: (self.current[2], bad)})
            writer.save(4, 3, batch(self.current))
            old, new = writer.read(4)[0]
            self.assertEqual((len(old), old[0].samples), (1, expected))
            self.assertEqual(new[0].start, 3)

    def test_only_new_writer_can_commit_even_without_a_minute_gap(self):
        with closing(self.open(0)) as old:
            old.save(1, 0, batch(self.current))
            with self.assertRaises(ValueError):
                self.open(0)
            with closing(self.open(1)) as new:
                for op in (lambda: old.read(1), lambda: old.save(2, 1, batch(self.current)),
                           lambda: old.change(2, {})):
                    with self.assertRaises(ValueError):
                        op()
                new.save(2, 1, batch(self.current))
                self.assertEqual(len(new.read(2)[0]), 2)

    def test_clock_rollback_cannot_backfill_an_outage_without_intervening_writes(self):
        with closing(self.open(0)) as before:
            before.save(1, 0, batch(self.current))
        with closing(self.open(241)) as after:
            after.read(250)
        for stale in (1, 240, 249):
            with self.assertRaises(ValueError):
                self.open(stale)
        with closing(self.open(250)) as current:
            current.change(260, {})
        with self.assertRaises(ValueError):
            self.open(259)

    def test_move_withdrawal_stop_and_return_to_same_room(self):
        with closing(self.open(0)) as writer:
            writer.save(1, 0, batch(self.current))
            allowed = {0: self.current[0], 1: Placement(7, 2, 1)}
            writer.change(1, allowed)
            self.assertEqual(writer.read(1)[1], [])
            self.assertNotIn(2, writer.read(1))
            with self.assertRaises(ValueError):
                writer.save(2, 1, batch(self.current))
            with self.assertRaises(ValueError):
                writer.save(2, 1, batch(allowed) | {1: (self.current[1], minute())})
            writer.save(2, 1, batch(allowed))
            self.assertEqual(len(writer.read(2)[0][0]), 2)
            writer.change(2, {})
            self.assertEqual(writer.read(2), {})
            with self.assertRaises(ValueError):
                writer.save(3, 2, batch(allowed))
            self.assertEqual(writer.db.execute("SELECT count(*) FROM samples").fetchone()[0], 0)
        with closing(self.open(3, {0: Placement(0, 2, 3)})) as restarted:
            self.assertEqual(restarted.read(3), {0: []})

    def test_restore_respects_current_policy_then_offline_expiry(self):
        with closing(self.open(0)) as writer:
            writer.save(1, 0, batch(self.current))
        copy = self.root / "isolated"
        copy.mkdir()
        shutil.copyfile(self.root / "invented.sqlite3", copy / "invented.sqlite3")
        # The same room now has a different authorization generation. No
        # information from the backup can reauthorize a removed source.
        current = {0: Placement(0, 2), 2: self.current[2]}
        with closing(Rehearsal(copy, 10, current)) as restored:
            records = restored.read(10)
            self.assertNotIn(1, records)
            self.assertEqual(records[0], [])
            self.assertEqual(records[2][0][0].start, 0)
            self.assertEqual(restored.db.execute("SELECT count(*) FROM samples").fetchone()[0], 1)
        with closing(self.open(EXPIRES)) as late:
            self.assertFalse(late.read(EXPIRES))
            self.assertEqual(late.db.execute("SELECT count(*) FROM samples").fetchone()[0], 0)
        with closing(Rehearsal(copy, EXPIRES-1, current)) as running:
            self.assertTrue(running.read(EXPIRES-1)[2])
            self.assertFalse(running.read(EXPIRES))

    def test_sqlite_full_while_writing_recovers_without_making_up_missing_checks(self):
        with closing(self.open(0)) as writer:
            # Exercise SQLITE_FULL by limiting just this database to its initial
            # pages. No pressure on real host storage.
            pages = writer.db.execute("PRAGMA page_count").fetchone()[0]
            writer.db.execute(f"PRAGMA max_page_count={pages}")
            for t in range(MINUTES):
                try:
                    writer.save(t+1, t, batch(self.current))
                except sqlite3.OperationalError as e:
                    self.assertEqual(e.sqlite_errorcode, sqlite3.SQLITE_FULL)
                    break
            else:
                self.fail("Synthetic quota not reached")
            self.assertGreater(t, 0)
            self.assertEqual(writer.db.execute("SELECT count(*) FROM samples").fetchone()[0], 3*t)
        with closing(self.open(t+1)) as resumed:
            resumed.save(t+2, t+1, batch(self.current))
            for before, after in resumed.read(t+2).values():
                self.assertEqual((before[-1].start, after[0].start), (t-1, t+1))
