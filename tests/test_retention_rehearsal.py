"""Synthetic boundaries only. No live file, report or photo is opened."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3
import unittest

from experiments.retention_rehearsal import (DAY, PHOTO_TTL, attach, companion_probe, detail_cutoff, example,
                                             old_writer_probe, rotate, seed, size_trial, visibility)


def instant(iso_day):
    return int(datetime.fromisoformat(iso_day).replace(tzinfo=timezone.utc).timestamp()) * 1000


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


class RetentionRehearsalTests(unittest.TestCase):
    def test_independent_photo_read_write_and_cleanup(self):
        with example() as (path, db):
            t = instant("2030-01-01")
            seed(db, t)
            self.assertFalse(attach(db, t - 1))
            self.assertFalse(attach(db, t, consent=False))
            self.assertTrue(attach(db, t + PHOTO_TTL - 1))
            self.assertEqual(visibility(db, t + PHOTO_TTL - 1), (True, True))
            self.assertEqual(visibility(db, t, consent=False), (True, False))
            # A stale marker is still on disk until cleanup. Reopening must
            # not make it available, even if the cleaner was down overnight.
            with closing(sqlite3.connect(path)) as other:
                self.assertEqual(count(other, "images"), 1)
                self.assertEqual(visibility(other, t + PHOTO_TTL), (True, False))
            rotate(db, t + PHOTO_TTL)
            self.assertEqual(count(db, "images"), 0)
            self.assertFalse(attach(db, t + PHOTO_TTL))
            self.assertEqual(visibility(db, t + 30 * DAY), (True, False))
            self.assertEqual(count(db, "corrections"), 1)

    def test_one_calendar_year_keeps_only_numbers_after_expiry(self):
        for first, end in [("2027-03-01", "2028-03-01"), ("2028-02-29", "2029-03-01"),
                           ("2029-05-25", "2030-05-25")]:
            with self.subTest(first=first), example() as (_, db):
                when, boundary = instant(first), instant(end)
                seed(db, when)
                attach(db, when)
                rotate(db, boundary - 1)
                self.assertEqual(visibility(db, boundary - 1), (True, False))
                self.assertEqual(visibility(db, boundary), (False, False))
                for _ in range(2):
                    rotate(db, boundary)
                    self.assertEqual([count(db, k) for k in ("events", "images", "reports",
                                                              "corrections", "nights")], [0, 0, 0, 0, 1])
        self.assertEqual(detail_cutoff(instant("2028-02-29")), instant("2027-03-01") - 1)
        self.assertEqual(detail_cutoff(instant("2031-01-01") + 321), instant("2030-01-01") + 321)

    def test_failed_cleanup_rolls_back_and_visibility_still_expires(self):
        with example() as (_, db):
            t = instant("2030-01-01")
            seed(db, t)
            attach(db, t)
            db.execute("""CREATE TRIGGER simulated_failure BEFORE DELETE ON reports
                          BEGIN SELECT RAISE(ABORT,'fixture interruption'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                rotate(db, t + 400 * DAY)
            self.assertEqual(count(db, "images"), 1)
            self.assertEqual(visibility(db, t + 400 * DAY), (False, False))
            db.execute("DROP TRIGGER simulated_failure")
            rotate(db, t + 400 * DAY)
            self.assertEqual(count(db, "images"), 0)
            self.assertEqual(count(db, "corrections"), 0)

    def test_pressure_drops_oldest_summary_without_resetting_reference(self):
        with example() as (_, db):
            now = instant("2031-05-21")
            first = now // DAY - 450
            for i in range(21):
                seed(db, (first + i) * DAY, i)
            seed(db, now - DAY, 100)
            with db:
                db.execute("INSERT INTO reference VALUES (1,?,?,14,4)", (first, first + 13))
            before = db.execute("SELECT * FROM reference").fetchone()
            self.assertEqual(rotate(db, now, old_night_slots=3), 18)
            self.assertEqual(db.execute("SELECT min(day) FROM nights").fetchone()[0], first + 18)
            self.assertEqual(rotate(db, now, old_night_slots=0), 3)
            self.assertEqual(count(db, "nights"), 1)
            self.assertEqual(db.execute("SELECT * FROM reference").fetchone(), before)
            with self.assertRaises(ValueError):
                rotate(db, now, old_night_slots=-1)

    def test_old_writer_requires_an_incompatible_format_guard(self):
        self.assertEqual(old_writer_probe(False), 0)
        self.assertEqual(old_writer_probe(True), 1)
        with example(guarded=False) as (_, db), self.assertRaises(ValueError):
            rotate(db, instant("2030-04-05"))

    def test_complete_leap_year(self):
        trial = size_trial(2)
        self.assertEqual(trial["events"], 732)
        self.assertEqual(trial["nights"], 380)
        self.assertEqual(trial["retired_old_summaries"], 11)

    def test_companion_limits_need_separate_work(self):
        self.assertEqual(companion_probe(15)["too_large"], [])
        self.assertEqual(companion_probe()["too_large"], ["index", "corrections"])
