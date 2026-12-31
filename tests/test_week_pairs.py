"""Synthetic legacy report boundaries, exact review IDs and delayed direction saves."""
from datetime import date, timezone
import json
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hub import outing_reviews, trip_history
from hub.corrections import CorrectionError
from hub.history import iso
from hub.morning import matches_records, render, window
from hub.passage import BRIGHT, DIM, MINUTE, PERSON, Route, analyze, describe
from hub.week import MORNING, _decisions, comparison


class LegacyPairTests(unittest.TestCase):
    day = date(2030, 1, 3)

    def test_legacy_pair_decisions_align_with_counts_ids_and_motion_evidence(self):
        copy, rows, _, compare = self.legacy_window(self.day, timezone.utc, mixed=True)
        self.assertNotIn("Night in review", copy)
        result, catalog = compare(photos=False)
        row = result["week"]["rows"][0]
        self.assertEqual((row["possible"], row["review"], row["coverage"]), (1, None, "sampled"))
        parsed, legacy = _decisions({}, copy)
        self.assertTrue(legacy)
        self.assertEqual(parsed, [("1:11:05 AM", "1:14:01 AM", "Possible")])
        detail = result["passageActivity"]
        self.assertNotIn("_exact", detail)
        self.assertEqual(detail["items"][0]["edges"], ["1:11 AM", "1:14 AM"])
        self.assertEqual(detail["patterns"][0]["sightings"], ["1:10 AM", "1:14 AM"])
        proof = outing_reviews.fingerprint(["pairs-v1", ("a", "b", "c"), [
            [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in rows]])
        pair_data = {k: v for k, v in detail["items"][0].items() if k != "key"}
        pair_id = outing_reviews.fingerprint([proof, "pair", pair_data])
        self.assertEqual(len(result["outingTargets"]), 2)
        target = next(item for item in result["outingTargets"] if item["original"] == "Possible")
        motion, = (item for item in result["outingTargets"] if item["original"] == "Pair")
        self.assertEqual((target["id"], target["refs"]), (pair_id, ["trip0", "passage0"]))
        self.assertEqual(motion["refs"], ["motion0"])
        entries = {item["id"]: item for item in catalog["entries"]}
        self.assertEqual((entries[target["id"]]["start"], entries[target["id"]]["end"],
                          entries[target["id"]]["index"]), ("1:11 AM", "1:14 AM", None))
        self.assertEqual((entries[motion["id"]]["start"], entries[motion["id"]]["end"],
                          entries[motion["id"]]["index"]), ("1:10 AM", "1:14 AM", 0))
        self.assertEqual(list(catalog["slots"]), [0])
        self.assertTrue(all(e["id"] not in json.dumps(result) for e in rows))
        ctx = dict(catalog,
                   outingReviews=dict(items=[
                       dict(id=item["id"], original=item["original"], refs=item["refs"], version="v" * 64,
                            assessment="bathroom" if item["id"] == pair_id else None)
                       for item in result["outingTargets"]], unmatched=0))
        summary = trip_history.summary(ctx, catalog, None, selected=True)
        self.assertEqual((summary["likely"], summary["unreviewed"], summary["alsoOriginal"]), (1, 1, 1))

        ambiguous = {}
        malformed = ("\nCamera checks | Hub local time\nRoom 1 | 10 of 10 person checks usable | 10 scene replies | Study\n"
                     "Bathroom estimate | Experimental\nOther route | Loft\nPossible | 1\nExcluded | 0\nUnresolved | 0\n"
                     "Pair 1 | Possible | synthetic\n\nPassage review | Experimental | Hub local time\n"
                     "Hall recorded 1 person detection, at 1:10:05 AM.\n")
        decisions, legacy = _decisions(ambiguous, malformed)
        self.assertEqual((decisions, legacy), ([], True))
        self.assertEqual((ambiguous["possible"], ambiguous["review"]), (1, None))

    def legacy_window(self, day, zone, minute=70, earlier=False, mixed=False):
        """Use the original writer. Two motion anchors on each side keep the tables unchanged."""
        start, end = window(day, zone)
        base = start + (120 + minute) * MINUTE
        rooms = dict(a="Study", b="Hall", c="Loft")
        signals = [(-30, BRIGHT), (0, "motion_in_view"), (5, PERSON), (25, "motion_in_view"),
                   (240, "motion_in_view"), (241, PERSON), (250, "motion_in_view"), (270, DIM)]
        if mixed:
            signals[3] = (65, PERSON)  # Outside the motion margin but inside the person group.
        if earlier:
            signals.insert(0, (-300, PERSON))
        events = [dict(id=f"{i:024x}", type=kind, at=iso(base + seconds*1000), source_id="node",
                       room_id="b", room_label="Hall") for i, (seconds, kind) in enumerate(signals)]
        report = dict(events=events, as_of_ms=end + MORNING,
                      history=dict(status="ok", persistent=True, retention_days=15))
        route = analyze(report, start, end, Route("a", "b", start, "c"), rooms, {})
        self.assertEqual(route["count"], 1)
        checks = dict(rooms=[dict(label=name, total=100, person=100, scene=100) for name in rooms.values()],
                      other="Loft", gaps=[], outcomes=[dict(status="Possible", note="synthetic")])
        snapshot = dict(report, bathroom_review=checks, passage_review=describe(route, start, end, zone))
        saved = render(snapshot, start, end, zone)

        def compare(copy=saved, photos=True, *, plans=None, lookup=False):
            self.assertTrue(matches_records(copy, render(report, start, end, zone)))
            catalogs = {}

            def available(ids):
                if photos == "motion":
                    return ids & {event["id"] for event in events if event["type"] == "motion_in_view"}
                return ids if photos else set()

            result = comparison(day, lambda *_: report, lambda _: copy, lambda *_: (tuple(rooms), checks),
                                zone=zone, selected_only=True, available=available, plans=plans,
                                catalogs=None if lookup else catalogs)
            self.assertEqual(result["week"]["rows"][0]["possible"], 1)
            return result, catalogs.get(str(day))

        return saved, events, base, compare

    def test_legacy_shift_within_minute_cannot_move_review_photos_or_direction(self):
        saved, events, base, compare = self.legacy_window(self.day, timezone.utc)
        self.assertIn("Hall at 1:10:05 AM and 1:14:01 AM", saved)
        result, original = compare()
        target, = result["outingTargets"]
        self.assertEqual(target["refs"], ["trip0", "passage0"])
        self.assertEqual(original["entries"][0]["index"], 0)
        self.assertEqual([p["id"] for p in result["stills"]["trip0"]], [events[i]["id"] for i in (2, 5)])
        review = dict(entries={target["id"]: dict(revision=1, original="Pair", assessment="bathroom")},
                      archive="synthetic", date=str(self.day), report=original["digest"])
        directions = dict(side="left", entries={original["slots"][0]: "both"})

        for index, seconds in ((2, 15), (5, 245)):
            with self.subTest(index=index), patch.dict(events[index], at=iso(base + seconds*1000)):
                changed, catalog = compare()
                self.assertNotIn("trip0", changed.get("stills", {}))
                items = {item["original"]: item for item in changed["outingTargets"]}
                self.assertEqual(items["Possible"]["refs"], ["trip0"])
                self.assertEqual(items["Pair"]["refs"], ["passage0"])
                slots = {entry["id"]: entry["index"] for entry in catalog["entries"]}
                self.assertIsNone(slots[items["Possible"]["id"]])
                self.assertEqual(slots[items["Pair"]["id"]], 0)
                reviews, _ = outing_reviews.annotate(review, catalog["outingTargets"])
                self.assertEqual(reviews["unmatched"], 1)
                summary = trip_history.summary(dict(catalog, outingReviews=reviews), catalog, directions, selected=True)
                self.assertTrue(summary["stale"])
                self.assertEqual(summary["likely"], 0)

        expired, restored = compare(photos=False)
        self.assertNotIn("stills", expired)
        self.assertEqual(restored, original)
        reviews, _ = outing_reviews.annotate(review, restored["outingTargets"])
        summary = trip_history.summary(dict(restored, outingReviews=reviews), restored, directions, selected=True)
        self.assertEqual((summary["alsoOriginal"], summary["alsoToward"]), (1, 1))

    def test_legacy_unpaired_group_keeps_standalone_motion_identity_and_slot(self):
        # On d2d9944 this synthetic case had no group target. The correction
        # and direction therefore belonged to the standalone motion pair.
        _, _, _, compare = self.legacy_window(self.day, timezone.utc, earlier=True)
        result, catalog = compare()
        self.assertFalse(result["passageActivity"]["items"][0]["paired"])
        target, = catalog["outingTargets"]
        self.assertEqual(target["original"], "Possible")
        self.assertIn("trip0", target["refs"])
        old_id = "36e7b62631484433a0e19fffb87b1f46bd5f0e4d351cd68661f79a1fff6678de"
        old_slot = "fc91e62d85b62fb160056265e00fc4b7d3908d3655f0b7db8f4c293ff866997b"
        self.assertEqual(target["id"], old_id)
        self.assertEqual(catalog["slots"], {0: old_slot})
        review = dict(entries={old_id: dict(revision=1, original="Pair", assessment="bathroom")},
                      archive="synthetic", date=str(self.day), report=catalog["digest"])
        reviews, _ = outing_reviews.annotate(review, catalog["outingTargets"])
        directions = dict(side="left", entries={old_slot: "toward"})
        summary = trip_history.summary(dict(catalog, outingReviews=reviews), catalog, directions, selected=True)
        self.assertFalse(summary["stale"])
        self.assertEqual((summary["alsoOriginal"], summary["alsoToward"]), (1, 1))

    def test_pending_direction_save_cannot_cross_a_changed_pair_with_identical_photos(self):
        _, events, base, compare = self.legacy_window(self.day, timezone.utc)
        now = window(self.day, timezone.utc)[1] + MORNING
        original, lookup, changed = [], [], []
        _, before = compare(photos="motion", plans=original)
        # The direction endpoint requests plans without retaining a week catalog.
        compare(photos="motion", plans=lookup, lookup=True)
        self.assertEqual(lookup, original)
        plan, = original
        proof = trip_history.receipt(str(self.day), dict(token=plan.token, index=plan.index,
                                     outcome="both", side="left"), now)
        doc = dict(date=str(self.day), revision=0, side=None, entries={})
        change = dict(date=str(self.day), side="left", receipts=[proof], version=outing_reviews.fingerprint(doc))
        events[2]["at"] = iso(base + 15_000)
        _, after = compare(photos="motion", plans=changed)
        self.assertNotEqual(before["slots"], after["slots"])
        self.assertEqual(plan.photos, changed[0].photos)
        with self.assertRaises(CorrectionError) as stale:
            trip_history.update(doc, after["slots"], change, changed, now)
        self.assertEqual(stale.exception.status, 409)
        self.assertEqual(doc["entries"], {})
        trip_history.update(doc, before["slots"], change, original, now)
        self.assertEqual(doc["entries"], {before["slots"][0]: "both"})

    def test_legacy_repeated_hour_must_match_both_offsets(self):
        try:
            zone = ZoneInfo("America/Los_Angeles")
        except ZoneInfoNotFoundError:
            self.skipTest("Pacific time zone unavailable")
        saved, _, _, compare = self.legacy_window(date(2025, 11, 2), zone, minute=118)
        self.assertIn("Hall at 1:58:05 AM -0700 and 1:02:01 AM -0800", saved)
        result, catalog = compare()
        self.assertEqual(result["outingTargets"][0]["refs"], ["trip0", "passage0"])
        self.assertEqual(catalog["entries"][0]["index"], 0)
        for stamp, other in (("1:58:05 AM -0700", "1:58:05 AM -0800"),
                             ("1:02:01 AM -0800", "1:02:01 AM -0700")):
            with self.subTest(stamp=stamp):
                changed, _ = compare(saved.replace(stamp, other))
                self.assertNotIn("trip0", changed.get("stills", {}))
                self.assertFalse(any(len(item["refs"]) > 1 for item in changed["outingTargets"]))

    def test_duplicate_legacy_entry_number_cannot_overwrite_another_pair(self):
        saved, _, _, compare = self.legacy_window(self.day, timezone.utc)
        line = next(row for row in saved.splitlines() if row.startswith("1. Hall at "))
        duplicate = saved.replace(line, line.replace("1:10:05", "1:10:15") + "\n" + line)
        result, _ = compare(duplicate)
        self.assertNotIn("trip0", result.get("stills", {}))
        self.assertFalse(any(len(item["refs"]) > 1 for item in result["outingTargets"]))
