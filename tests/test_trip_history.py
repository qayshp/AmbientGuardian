"""Disposable reports and invented paths. No camera, model, grants or real household data."""
from datetime import date, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hub import outing_reviews, outings, trip_history as history
from hub.corrections import CorrectionError
from hub.direction import Plan
from hub.history import iso
from hub.morning import window
from hub.outings import MotionPair
from hub.report_store import DIRECTION_PREFIX, OUTING_PREFIX, MorningReports
from hub.retention import DAY_MS, PHOTO_MS
from hub.story import _clock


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
        self.rows = [dict(id="event-" + str(i), type="motion_in_view" if i < 4 else "person_detected",
                          room_id="hall", source_id="fixture",
                          at=str(i)) for i in range(8)]
        self.keys = ("origin", "hall", "other")
        self.pairs = [
            (key, MotionPair(([(i, self.rows[i])], [(i + 1, self.rows[i + 1])]),
                             ([(4 + i, self.rows[4 + i])], [(5 + i, self.rows[5 + i])]), None))
            for key, i in (("passage0", 0), ("passage1", 2))]
        self.decisions = [("1:10 AM", "1:14 AM", "Excluded")]
        self.detail = dict(items=[], patterns=[])
        for n, (key, _) in enumerate(self.pairs, 1):
            a, b = f"{n}:10 AM", f"{n}:14 AM"
            self.detail["items"].append(dict(key=key, start=a, end=b, paired=n == 1, edges=[a, b]))
            self.detail["patterns"].append(dict(key=key, motion=[[a, a], [b, b]], sightings=[a, b]))
        edge = (("event-4", 4), ("event-5", 5))
        self.detail["_exact"] = dict(trip0=edge, passage0=edge)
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

    def test_exact_inner_sightings_keep_review_and_motion_pair_separate(self):
        midnight = self.start + 120 * 60000

        def event(second, kind):
            return dict(id=f"brief-{second}", at=iso(midnight + second * 1000), type=kind,
                        room_id="hall", room_label="Hall", source_id="fixture")

        rows = sorted([event(70 * 60, "motion_in_view"), event(70 * 60 + 5, "person_detected"),
                       event(71 * 60 + 5, "person_detected"), event(74 * 60, "motion_in_view"),
                       event(74 * 60 + 1, "person_detected")], key=lambda e: e["at"])
        checks = dict(rooms=[dict(label=label, total=100, person=100, scene=100)
                             for label in ("Study", "Hall", "Loft")], other="Loft", gaps=[], outcomes=[])
        clock = _clock(self.start, self.end, timezone.utc)
        groups = outings.periods(rows, "hall", midnight, self.end, checks)
        pairs = outings.matched_pairs(rows, "hall", midnight, self.end, checks, groups)
        decisions = [(clock(midnight + 71 * 60000), clock(midnight + 74 * 60000 + 1000), "Review")]
        detail, _ = outings.review(rows, groups, self.keys, checks, clock,
                                   trips=[(a, b) for a, b, _ in decisions], pairs=pairs)
        self.assertEqual(detail["items"][0]["edges"], ["1:11 AM", "1:14 AM"])
        self.assertEqual(detail["patterns"][0]["sightings"], ["1:10 AM", "1:14 AM"])
        targets = outing_reviews.targets(rows, self.keys, detail, decisions)
        self.assertEqual(targets[0]["refs"], ["trip0", "passage0"])
        result = history.catalog(rows, self.keys, detail, decisions, pairs)
        review_item = next(item for item in result["outingTargets"] if item["refs"] == ["trip0", "passage0"])
        motion_item, = (item for item in result["outingTargets"] if item["refs"] == ["motion0"])
        self.assertEqual((review_item["original"], motion_item["original"]), ("Review", "Pair"))
        entries = {entry["id"]: entry for entry in result["entries"]}
        self.assertEqual((entries[review_item["id"]]["start"], entries[review_item["id"]]["end"],
                          entries[review_item["id"]]["index"]), ("1:11 AM", "1:14 AM", None))
        self.assertEqual((entries[motion_item["id"]]["start"], entries[motion_item["id"]]["end"],
                          entries[motion_item["id"]]["index"]), ("1:10 AM", "1:14 AM", 0))
        self.assertEqual(list(result["slots"]), [0])
        reviews = [dict(id=item["id"], original=item["original"], refs=item["refs"],
                        assessment="bathroom" if item["id"] == review_item["id"] else None,
                        version="a" * 64) for item in result["outingTargets"]]
        ctx = dict(date=self.day, digest=self.digest, **result,
                   outingReviews=dict(items=reviews, unmatched=0))
        doc = dict(date=self.day, side="left", entries={result["slots"][0]: "both"})
        summary = history.summary(ctx, result, doc, selected=True)
        self.assertEqual((summary["likely"], summary["unreviewed"], summary["likelyChecked"],
                          summary["likelyUnmatched"], summary["likelyUnchecked"]), (1, 1, 0, 1, 0))
        self.assertEqual((summary["checked"], summary["clearer"]), (1, 1))
        self.assertIsNone(next(entry for entry in summary["entries"]
                               if entry["id"] == review_item["id"])["direction"])
        self.assertEqual(next(entry for entry in summary["entries"]
                              if entry["id"] == motion_item["id"])["direction"], "both")
        rows[0]["source_id"] = "changed"
        changed = history.catalog(rows, self.keys, detail, decisions, pairs)
        stale = history.summary(ctx, changed, doc, selected=True)
        self.assertTrue(stale["stale"])
        self.assertNotIn("likelyUnmatched", stale)
        self.assertNotIn("checked", stale)

    def test_replayed_candidate_can_be_reviewed_but_never_counts_as_an_original(self):
        self.decisions = [("1:10 AM", "1:14 AM", "Possible")]
        replay = history.catalog(self.rows, self.keys, self.detail, self.decisions, self.pairs, replay=True)
        first, second = replay["outingTargets"]
        reviews = [dict(first, assessment="bathroom"), dict(second, assessment="uncertain")]
        ctx = dict(date=self.day, outingReviews=dict(items=reviews))
        for selected in (False, True):
            summary = history.summary(ctx, replay, None, selected=selected)
            self.assertEqual((summary["alsoOriginal"], summary["likely"], summary["unreviewed"],
                              summary["uncertain"]), (0, 1, 0, 1))

    def test_no_exact_evidence_cannot_join_by_clock_or_gallery(self):
        del self.detail["_exact"]
        result = self.build()
        by_ref = {tuple(item["refs"]): item["id"] for item in result["outingTargets"]}
        self.assertEqual(set(by_ref), {("trip0",), ("passage0",), ("motion0",), ("motion1",)})
        entries = {entry["id"]: entry["index"] for entry in result["entries"]}
        self.assertIsNone(entries[by_ref[("trip0",)]])
        self.assertIsNone(entries[by_ref[("passage0",)]])
        self.assertEqual(entries[by_ref[("motion0",)]], 0)

    def test_duplicate_or_missing_ids_cannot_create_review_targets_or_direction_slots(self):
        for ident in (None, self.rows[5]["id"]):
            with self.subTest(ident=ident), patch.dict(self.rows[4], id=ident):
                self.assertEqual(outing_reviews.targets(self.rows, self.keys, self.detail, self.decisions), [])
                result = self.build()
                self.assertEqual(result["outingTargets"], [])
                self.assertEqual(result["slots"], {})
                self.assertTrue(result["incomplete"])

    def test_overlapping_pairs_and_equal_displayed_times_use_exact_evidence(self):
        sig_a, sig_b = (("a1", 1), ("a2", 2)), (("b1", 3), ("b2", 4))
        rows = [dict(id=ident, at=str(when), type="person_detected", room_id="hall", source_id="fixture")
                for ident, when in (*sig_a, *sig_b)]
        events = {event["id"]: event for event in rows}

        def pair(key, sig):
            sides = tuple([(when, events[ident])] for ident, when in sig)
            return key, MotionPair(sides, sides, None)

        def detail(second_start, second_edges):
            ends = ["1:12 AM", "1:13 AM" if second_start == "1:11 AM" else "1:12 AM"]
            return dict(items=[
                dict(key="passage0", start="1:10 AM", end=ends[0], paired=True, edges=["1:10 AM", ends[0]]),
                dict(key="passage1", start=second_start, end=ends[1], paired=True, edges=second_edges)],
                patterns=[dict(key="passage0", motion=[["1:10 AM", "1:10 AM"], [ends[0], ends[0]]],
                               sightings=["1:10 AM", ends[0]]),
                          dict(key="passage1", motion=[[second_start, second_start], [ends[1], ends[1]]],
                               sightings=second_edges)],
                _exact=dict(passage0=sig_a, passage1=sig_b))

        overlapping = detail("1:11 AM", ["1:11 AM", "1:13 AM"])
        overlapping["_exact"].update(trip0=sig_a, trip1=sig_b)
        decisions = [("1:10 AM", "1:12 AM", "Review"), ("1:11 AM", "1:13 AM", "Possible")]
        pairs = [pair("passage0", sig_a), pair("passage0", sig_b)]
        result = history.catalog(rows, self.keys, overlapping, decisions, pairs)
        self.assertEqual(len(result["outingTargets"]), 2)
        entries = {entry["id"]: entry for entry in result["entries"]}
        self.assertEqual([(item["original"], entries[item["id"]]["index"]) for item in result["outingTargets"]],
                         [("Review", 0), ("Possible", 1)])
        self.assertNotEqual(result["outingTargets"][0]["id"], result["outingTargets"][1]["id"])

        equal_times = detail("1:10 AM", ["1:10 AM", "1:12 AM"])
        equal_times["_exact"]["trip0"] = None
        decisions = [("1:10 AM", "1:12 AM", "Review")]
        pairs = [pair("passage0", sig_a), pair("passage1", sig_b)]
        result = history.catalog(rows, self.keys, equal_times, decisions, pairs)
        by_original = {item["original"]: item for item in result["outingTargets"]}
        self.assertEqual(set(by_original), {"Review", "Pair"})
        entries = {entry["id"]: entry for entry in result["entries"]}
        decision, = (item for item in result["outingTargets"] if item["original"] == "Review")
        paired = [item for item in result["outingTargets"] if item["original"] == "Pair"]
        self.assertIsNone(entries[decision["id"]]["index"])
        self.assertEqual(sorted(entries[item["id"]]["index"] for item in paired), [0, 1])
        self.assertEqual(len(paired), 2)

    def test_legacy_pair_identity_and_review_compatibility(self):
        self.decisions = [("1:10 AM", "1:14 AM", "Possible")]
        targets = outing_reviews.targets(self.rows, self.keys, self.detail, self.decisions, legacy=True)
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["refs"], ["trip0", "passage0"])
        self.assertEqual(targets[0]["original"], "Possible")
        proof = outing_reviews.fingerprint(["pairs-v1", self.keys, [
            [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in self.rows]])
        data = {key: value for key, value in self.detail["items"][0].items() if key != "key"}
        self.assertEqual(targets[0]["id"], outing_reviews.fingerprint([proof, "pair", data]))
        entry = dict(revision=2, original="Pair", assessment="bathroom")
        doc = dict(archive="fixture", date=self.day, report=self.digest, entries={targets[0]["id"]: entry})
        result, updated = outing_reviews.annotate(doc, targets)
        self.assertFalse(updated)
        self.assertEqual(result["items"][0]["assessment"], "bathroom")
        change = dict(date=self.day, outing=targets[0]["id"], version=result["items"][0]["version"],
                      assessment="uncertain")
        changed, updated = outing_reviews.annotate(doc, targets, change)
        self.assertTrue(updated)
        self.assertEqual(doc["entries"][targets[0]["id"]]["original"], "Pair")
        self.assertEqual(changed["items"][0]["assessment"], "uncertain")
        with self.assertRaises(ValueError):
            outing_reviews.annotate(dict(doc), [dict(targets[0], original="Review")])
        result = history.catalog(self.rows, self.keys, self.detail, self.decisions, self.pairs, legacy=True)
        self.assertEqual(result["outingTargets"][0]["id"], targets[0]["id"])
        entries = {item["id"]: item for item in result["entries"]}
        self.assertEqual((entries[targets[0]["id"]]["start"], entries[targets[0]["id"]]["index"]),
                         ("1:10 AM", 0))
        motion, = (item for item in result["outingTargets"] if item["refs"] == ["motion1"])
        self.assertEqual(result["entries"][1]["id"], motion["id"])

    def test_shared_original_in_unpaired_group_and_chronological_history(self):
        self.decisions = [("1:10 AM", "1:14 AM", "Possible"), ("11:59 PM", "12:03 AM", "Review")]
        h, items = self.read()
        self.assertEqual(h["total"], 3)
        self.assertEqual([x["start"] for x in h["entries"]], ["11:59 PM", "1:10 AM", "2:10 AM"])
        self.assertEqual(h["entries"][-1]["index"], 1)
        self.read(edit=self.answer(items[0], "bathroom"))
        h, _ = self.read(change=self.submit())
        self.assertEqual((h["likely"], h["alsoOriginal"], h["likelyChecked"], h["alsoToward"]), (1, 1, 1, 1))
        # Same displayed clock labels, changed exact boundary.
        self.pairs[0][1].sightings[0][0] = (3, self.rows[4])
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
