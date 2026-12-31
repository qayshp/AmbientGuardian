"""No gallery data, real reports, viewer grants or camera access."""
from copy import deepcopy
from datetime import date, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hub import outing_reviews as reviews
from hub.corrections import CorrectionError
from hub.morning import window
from hub.report_store import MorningReports, OUTING_PREFIX
from hub.retention import DAY_MS, PHOTO_MS


class Assessments(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = MorningReports(root / "control.sqlite3", "synthetic", zone=timezone.utc)
        self.day = "2030-02-01"
        self.start, self.end = window(date.fromisoformat(self.day), timezone.utc)
        self.now = self.end + 60_000
        self.data = b"AmbientGuardian | Overnight activity\nOriginal classification\n"
        self.digest = sha256(self.data).hexdigest()
        self.path = self.store.folder / (OUTING_PREFIX + self.day + ".json")
        self.store.folder.mkdir()
        self.store._file(self.day).write_bytes(self.data)
        self.store._saved = {self.day: [self.start, self.digest]}
        self.events = [dict(id=name, type="person_detected", room_id="hall", at=str(i))
                       for i, name in enumerate(("secret-event", "second-event"), 1)]
        edges = (("secret-event", 1), ("second-event", 2))
        self.detail = dict(items=[dict(key="passage0", paired=True, edges=["1:15 AM", "1:20 AM"]),
                                  dict(key="passage1", paired=True, edges=[]),
                                  dict(key="passage2", paired=False, edges=[])],
                           _exact=dict(trip0=edges, passage0=edges))
        self.trips = [("1:15 AM", "1:20 AM", "Excluded")]

    def context(self, change=None):
        items = reviews.targets(self.events, ("bed", "hall", "other"), self.detail, self.trips)
        ctx = dict(date=self.day, digest=self.digest, outingTargets=items)
        with patch("hub.report_store.time.time", return_value=self.now/1000):
            self.store.outings(ctx, self.now, change)
        self.assertNotIn("outingTargets", ctx)
        return ctx

    def rows(self, change=None):
        return self.context(change)["outingReviews"]["items"]

    def change(self, row, answer):
        return dict(date=self.day, assessment=answer, outing=row["id"], version=row["version"])

    def test_linked_assessments_are_unique_preserve_original_and_do_not_require_photos(self):
        first, second = self.rows()
        self.assertFalse(self.path.exists())
        self.assertEqual(first["refs"], ["trip0", "passage0"])
        self.assertEqual(second["refs"], ["passage1"])
        with self.assertRaises(CorrectionError):
            self.rows(dict(self.change(first, "elsewhere"), date="2030-02-02"))
        after, _ = self.rows(self.change(first, "incorrect"))
        self.assertEqual((after["original"], after["assessment"]), ("Excluded", "incorrect"))
        for text in ("secret-event", "1:15", "jpeg", "passage", "hall"):
            self.assertNotIn(text, self.path.read_text())
        self.assertEqual(self.store._file(self.day).read_bytes(), self.data)
        self.assertFalse(self.store.annotations.exists())
        # Editing another item doesn't invalidate the first tab.
        self.rows(self.change(second, "uncertain"))
        self.rows(self.change(after, "bathroom"))
        a, b = self.rows()
        self.assertEqual((a["assessment"], b["assessment"]), ("bathroom", "uncertain"))
        cleared = self.rows(self.change(a, None))[0]
        self.assertIsNone(cleared["assessment"])
        self.assertNotEqual(cleared["version"], first["version"])
        with self.assertRaises(CorrectionError) as error:
            self.rows(self.change(first, "uncertain"))
        self.assertEqual(error.exception.status, 409)

    def test_reject_new_evidence_placement_or_ambiguous_offsets(self):
        first = self.rows()[0]
        self.rows(self.change(first, "bathroom"))
        self.events[0]["id"] = "alternate"
        result = self.context()["outingReviews"]
        self.assertEqual(result["unmatched"], 1)
        self.assertTrue(all(item["assessment"] is None for item in result["items"]))
        with self.assertRaises(CorrectionError):
            self.rows(self.change(first, "incorrect"))
        self.trips = [("1:15 AM -0700", "1:20 AM -0700", "Review"),
                      ("1:15 AM -0800", "1:20 AM -0800", "Possible")]
        self.detail["_exact"].clear()
        self.assertNotEqual(self.rows()[0]["id"], self.rows()[1]["id"])
        self.trips = [self.trips[0], self.trips[0]]
        self.assertFalse(any("trip0" in x["refs"] for x in self.rows()))

    def test_report_changed_failed_save_and_malformed_choices(self):
        change = self.change(self.rows()[0], "uncertain")
        for fields in (dict(version="a"), dict(assessment=True), dict(assessment="home"),
                       dict(assessment={"notes": "x"}), dict(extra=1), dict(outing="123")):
            with self.assertRaises(CorrectionError) as error:
                self.context(dict(change, **fields))
            self.assertEqual(error.exception.status, 400)
        with patch("hub.report_store.os.link", side_effect=OSError):
            with self.assertRaises(CorrectionError) as error:
                self.context(change)
            self.assertEqual(error.exception.status, 503)
        self.assertFalse(self.path.exists())
        self.store._file(self.day).write_bytes(self.data + b"changed")
        with self.assertRaises(CorrectionError) as error:
            self.context(change)
        self.assertEqual(error.exception.status, 409)
        self.assertFalse(self.path.exists())

    def test_expiry_matches_report_not_photo_and_retains_foreign_files(self):
        self.context(self.change(self.rows()[0], "elsewhere"))
        self.store.annual_since = self.now
        self.now += 30*DAY_MS
        self.store._retire_outings(self.now)
        self.assertEqual(self.rows()[0]["assessment"], "elsewhere")
        with self.assertRaises(ValueError):
            # Unreadable or foreign data cannot be silently adopted or erased.
            doc = json.loads(self.path.read_bytes())
            other = self.path.with_name(OUTING_PREFIX+"2029-12-01.json")
            other.write_text(json.dumps(dict(doc, archive="foreign")))
            self.store._retire_outings(self.start + 365*DAY_MS)
        self.assertTrue(other.exists())
        self.assertFalse(self.path.exists())

    def test_short_policy_boundary(self):
        self.context(self.change(self.rows()[0], "elsewhere"))
        self.store._retire_outings(self.start + PHOTO_MS - 1)
        self.assertTrue(self.path.exists())
        self.store._retire_outings(self.start + PHOTO_MS)
        self.assertFalse(self.path.exists())

    def test_corrupt_annotation_does_not_hide_saved_report(self):
        self.context(self.change(self.rows()[0], "uncertain"))
        record = json.loads(self.path.read_bytes())
        changed = deepcopy(record)
        changed["archive"] = "other"
        self.path.write_text(json.dumps(changed))
        self.assertTrue(self.context()["outingUnavailable"])
        self.assertEqual(self.store._file(self.day).read_bytes(), self.data)
        self.assertEqual(json.loads(self.path.read_bytes()), changed)
