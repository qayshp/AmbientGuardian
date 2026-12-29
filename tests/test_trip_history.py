"""Disposable reports and invented paths. No camera, model, grants or real household data."""
from datetime import date, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hub import outing_reviews, trip_history as history
from hub.corrections import CorrectionError
from hub.direction import Plan
from hub.morning import window
from hub.outings import MotionPair
from hub.report_store import DIRECTION_PREFIX, OUTING_PREFIX, MorningReports
from hub.retention import DAY_MS, PHOTO_MS


class TripHistory(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = MorningReports(root / "disposable.sqlite", "fixture", zone=timezone.utc)
        self.day = "2030-02-01"
        self.start, self.end = window(date.fromisoformat(self.day), timezone.utc)
        self.now = self.end + 1000
        self.enterContext(patch("hub.report_store.time.time", side_effect=lambda: self.now / 1000))
        self.data = b"AmbientGuardian | Overnight activity\nSynthetic\n"
        self.digest = sha256(self.data).hexdigest()
        self.store.folder.mkdir()
        self.store._file(self.day).write_bytes(self.data)
        self.store._saved = {self.day: [self.start, self.digest]}
        self.path = self.store.folder / (DIRECTION_PREFIX + self.day + ".json")
        self.corrections = self.path.with_name(OUTING_PREFIX + self.day + ".json")
        self.rows = [dict(id="event-" + str(i), type="motion_in_view", room_id="hall", source_id="fixture",
                          at=str(i)) for i in range(8)]
        self.keys = ("origin", "hall", "other")
        self.pairs = [
            (key, MotionPair(([(i, self.rows[i])], [(i + 1, self.rows[i + 1])]),
                             ([(i, self.rows[4 + i])], []), None))
            for key, i in (("passage0", 0), ("passage1", 2))]
        self.decisions = [("1:10 AM", "1:14 AM", "Excluded")]
        self.detail = dict(items=[], patterns=[])
        for n, (key, _) in enumerate(self.pairs, 1):
            a, b = f"{n}:10 AM", f"{n}:14 AM"
            self.detail["items"].append(dict(key=key, start=a, end=b, paired=n == 1, edges=[a, b]))
            self.detail["patterns"].append(dict(key=key, motion=[[a, a], [b, b]], sightings=[a, b]))
        self.plans = [Plan(str(i)*32, i, (dict(expiresAt=self.now + PHOTO_MS),), 1) for i in range(2)]

    def build(self):
        return dict(history.catalog(self.rows, self.keys, self.detail, self.decisions, self.pairs),
                    date=self.day, digest=self.digest)

    def read(self, *, edit=None, change=None, images=True, catalog=None):
        catalog = catalog or self.build()
        ctx = dict(catalog)
        self.store.outings(ctx, self.now, edit)
        self.store.trip_history(ctx, {self.day: catalog}, self.now, images=images, change=change, plans=self.plans)
        return ctx["tripHistory"][0], ctx.get("outingReviews", {}).get("items", [])

    def submit(self):
        receipts = [history.receipt(self.day, dict(token=plan.token, index=i, side="left", last="right",
                                                  outcome=("both", "limited")[i]), self.now)
                    for i, plan in enumerate(self.plans)]
        return dict(date=self.day, version=self.read()[0]["version"], side="left", receipts=receipts)

    def answer(self, item, value):
        return dict(date=self.day, version=item["version"], outing=item["id"], assessment=value)

    def test_edit_counts_once_without_saving_directions(self):
        before = outing_reviews.targets(self.rows, self.keys, self.detail, self.decisions)
        h, items = self.read()
        self.assertEqual(len(before), 1)
        self.assertEqual(before[0]["id"], items[0]["id"])
        self.assertEqual(items[0]["refs"], ["trip0", "passage0"])
        self.assertEqual(items[1]["refs"], ["motion1"])
        self.assertEqual((h["total"], h["unreviewed"], h["likely"]), (2, 2, 0))
        self.assertFalse(self.corrections.exists())
        command = self.submit()
        self.assertFalse(self.path.exists())
        h, items = self.read(edit=self.answer(items[1], "bathroom"))
        self.assertEqual((h["likely"], h["unreviewed"], h["uncertain"]), (1, 1, 0))
        self.assertIsNone(h["side"])
        h, items = self.read(edit=self.answer(items[0], "uncertain"))
        self.assertEqual((h["likely"], h["unreviewed"], h["uncertain"]), (1, 0, 1))
        self.assertFalse(self.path.exists())
        review = self.corrections.read_bytes()
        saved, again = self.read(change=command)
        self.assertEqual(items, again)
        self.assertEqual((saved["alsoOriginal"], saved["likelyChecked"], saved["alsoToward"]), (0, 1, 1))
        self.assertEqual((saved["checked"], saved["clearer"], saved["limited"], saved["returns"]), (2, 1, 1, 2))
        self.assertEqual([e["direction"] for e in saved["entries"]], ["both", "limited_return"])
        self.assertEqual(saved, self.read()[0])
        doc = json.loads(self.path.read_bytes())
        self.assertNotIn("event-", str(doc))
        self.assertEqual(set(doc), {"format", "archive", "date", "start", "report", "revision", "entries", "side"})
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        with self.assertRaises(CorrectionError):
            self.read(change=dict(command, version=saved["version"], side="right"))
        cleared, _ = self.read(change=dict(command, version=saved["version"], side=None, receipts=[]))
        self.assertIsNone(cleared["side"])
        self.assertNotEqual(h["version"], cleared["version"])
        self.assertEqual(json.loads(self.path.read_bytes())["entries"], {})
        self.assertEqual(self.corrections.read_bytes(), review)
        self.assertEqual(self.store.download(self.day), self.data)
        with self.assertRaises(CorrectionError):
            self.read(change=command)

    def test_shared_original_in_unpaired_group_and_chronological_history(self):
        self.decisions = [("2:10 AM", "2:14 AM", "Possible"), ("11:59 PM", "12:03 AM", "Review")]
        h, items = self.read()
        self.assertEqual(h["total"], 3)
        self.assertEqual([x["start"] for x in h["entries"]], ["11:59 PM", "1:10 AM", "2:10 AM"])
        self.assertEqual(h["entries"][-1]["index"], 1)
        self.read(edit=self.answer(items[0], "bathroom"))
        h, _ = self.read(change=self.submit())
        self.assertEqual((h["likely"], h["alsoOriginal"], h["likelyChecked"], h["alsoToward"]), (1, 1, 1, 1))
        self.detail["patterns"][0]["sightings"] = ["2:10 AM", "2:14 AM"]
        h, _ = self.read()
        self.assertIsNone(next(e for e in h["entries"] if e["id"] == items[0]["id"])["index"])
        self.assertTrue(h["stale"])

    def test_incomplete_stale_or_caller_supplied_directions_refused(self):
        command = self.submit()
        first, second = command["receipts"]
        for invalid in (dict(side="right"), dict(side=None), dict(receipts=[second, first]), dict(receipts=[second]),
                        dict(receipts=["u" + first[1:], second]), dict(receipts=[first]*2),
                        dict(receipts=[first]*13), dict(receipts=[None]), dict(version=None), dict(date="2030-01-01"),
                        dict(photos=[]), dict(outcome="both"), dict(receipts=[])):
            with self.subTest(fields=list(invalid)), self.assertRaises(CorrectionError):
                self.read(change={**command, **invalid})
        with self.assertRaises(CorrectionError):
            self.read(change=command, images=False)
        with patch.object(history, "_KEY", b"new process"), self.assertRaises(CorrectionError):
            self.read(change=command)
        self.plans[0].photos[0]["expiresAt"] = self.now
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        self.plans[0].photos[0]["expiresAt"] += PHOTO_MS
        self.now += history.TTL * 1000
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        self.assertFalse(self.path.exists())

    def test_window_expiry_and_changed_evidence(self):
        self.store.annual_since = self.now
        self.read(change=self.submit())
        self.now += 30 * DAY_MS
        self.plans.clear()
        self.store._retire_outings(self.now)
        self.assertEqual(self.read()[0]["checked"], 2)
        hidden = self.read(images=False)[0]
        self.assertFalse(hidden["directionsAvailable"])
        self.assertNotIn("checked", hidden)
        self.rows[0]["source_id"] = "other"
        mismatch = self.read()[0]
        self.assertTrue(mismatch["stale"])
        self.assertNotIn("checked", mismatch)
        self.store._retire_outings(self.start + 365 * DAY_MS)
        self.assertFalse(self.path.exists())

    def test_short_lifetime_independent_cleanup_and_invalid_file(self):
        self.read(change=self.submit())
        before = self.path.read_bytes()
        self.store._retire_outings(self.start + PHOTO_MS - 1)
        self.assertEqual(before, self.path.read_bytes())
        self.corrections.write_text("{}")
        with self.assertRaises(ValueError):
            self.store._retire_outings(self.start + PHOTO_MS)
        self.assertFalse(self.path.exists())
        self.path.write_text(json.dumps(dict(json.loads(before), archive="foreign")))
        self.assertFalse(self.read()[0]["directionsAvailable"])
        with self.assertRaises(ValueError):
            self.store._retire_outings(self.start + PHOTO_MS)
        self.assertTrue(self.path.exists())

    def test_multiple_sequences_in_one_gallery_do_not_share_a_vote(self):
        self.pairs[0] = ("passage1", self.pairs[0][1])
        self.detail["patterns"][0]["key"] = "passage1"
        self.detail["items"][0]["paired"] = False
        self.decisions.clear()
        h, items = self.read()
        self.assertEqual(h["total"], 2)
        self.assertEqual([v["refs"] for v in items], [["motion0"], ["motion1"]])
        self.assertNotEqual(items[0]["id"], items[1]["id"])
        self.assertEqual(self.read(edit=self.answer(items[0], "incorrect"))[0]["unreviewed"], 1)

    def test_other_night_compact_summary_and_independent_storage_failure(self):
        self.read(change=self.submit())
        _, items = self.read()
        self.read(edit=self.answer(items[0], "bathroom"))
        ctx = dict(date="2030-02-02")
        self.store.trip_history(ctx, {self.day: self.build()}, self.now, images=True)
        row = ctx["tripHistory"][0]
        self.assertNotIn("entries", row)
        self.assertNotIn("version", row)
        self.assertEqual((row["date"], row["likely"], row["unreviewed"], row["checked"]), (self.day, 1, 1, 2))
        self.path.write_bytes(b"{}")
        h, _ = self.read()
        self.assertFalse(h["directionsAvailable"])
        self.assertEqual(h["likely"], 1)
        self.assertEqual(self.store.download(self.day), self.data)

    def test_report_and_photo_set_rechecked_before_commit(self):
        command = self.submit()
        old = self.plans.pop()
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        self.plans.append(Plan("a"*32, old.index, old.photos, old.split))
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        self.plans[-1] = old
        with patch("hub.report_store._write", side_effect=OSError()), self.assertRaises(CorrectionError):
            self.read(change=command)
        self.store._file(self.day).write_bytes(self.data + b"changed")
        with self.assertRaises(CorrectionError):
            self.read(change=command)
        self.assertFalse(self.path.exists())
