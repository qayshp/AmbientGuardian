from datetime import datetime
import unittest

from hub.rooms import RoomState, validate_settings


def settings(room_b="Den"):
    return {"a": {"label": "Tablet", "room": "Office", "enabled": True},
            "b": {"label": "Display", "room": room_b, "enabled": True}}


def row(person=True, seq=1, age=300., **changes):
    return dict({"person_visible": person, "age_upper_ms": age, "time_basis": "image-delivery",
                 "session": "first", "sequence": seq, "capture_elapsed_ms": seq * 10,
                 "health": "ok", "freshness": "fresh"}, **changes)


def single_source_round(state, source, observation, now, wall, **kwargs):
    number, _ = state.begin_round({source}, now=now)
    state.observe(source, observation, now=now, wall=wall, poll_round=number, **kwargs)


class RoomsTests(unittest.TestCase):
    def test_exact_age_limit_and_one_millisecond_late_in_night_checks(self):
        wall = datetime(2025, 2, 7, 23).timestamp()
        for initial, ok in ((1875, True), (1876, False)):
            with self.subTest(initial=initial):
                state = RoomState(settings(), now=0, measure_night=True)
                n, _ = state.begin_round({"a"}, now=4, wall=wall)
                observation = row(age=initial, scene_supported=True)
                accepted = state.observe("a", observation, poll_round=n, now=4.125,
                                         wall=wall+.125, sampled_at=4)
                self.assertIs(accepted, ok)
                self.assertEqual(observation["age_upper_ms"], initial)
                result = state.snapshot(4.125)
                self.assertEqual(bool(result["last_seen"]), ok)
                self.assertEqual(bool(result["events"]), ok)
                point = state._night.points["a"][-1]
                self.assertEqual((point.person, point.scene), (ok, ok))
                self.assertEqual(point.positive, int((wall - 1.875)*1000) if ok else None)

    def test_loss_categories_are_exclusive_bounded_and_snapshot_safe(self):
        state = RoomState(settings(), now=0)
        for i, error in enumerate(("capture_did_not_advance", "age_limit_exceeded",
                                   "expired_during_processing", "private-error-example")):
            single_source_round(state, "a", row(health="stale_frame", freshness="stale",
                                               error=error), i+1, 100+i)
        old = state.snapshot(5)["source_health"]["a"]["losses"]
        self.assertEqual(old, dict(repeat=1, arrival=1, processing=1, stale=1))
        single_source_round(state, "a", row(health="unusable_frame", error="low_contrast"), 6, 106)
        single_source_round(state, "a", row(seq=2, health="unusable_frame", error="low_contrast",
                                           scene_supported=True), 7, 107)
        single_source_round(state, "a", row(seq=2), 8, 108)
        single_source_round(state, "a", row(seq=3, health="private-example"), 9, 109)
        single_source_round(state, "a", row(seq=4), 10, 110)
        latest = state.snapshot(11)
        health = latest["source_health"]["a"]
        self.assertEqual(old["repeat"], 1)
        self.assertEqual(health["losses"], dict(old, low_contrast=1, repeat=2, other=1))
        self.assertEqual(health["low_contrast_scene"], 1)
        self.assertEqual(sum(health["losses"].values()) + 2, latest["sample_checks"]["a"]["total"])
        self.assertNotIn("private-", str(latest))

    def test_pending_timeout_preserves_only_fresh_unambiguous_peer_at_original_time(self):
        for age, expected in ((150, "Office"), (1700, None)):
            with self.subTest(age=age):
                state = RoomState(settings(), now=0)
                n, _ = state.begin_round({"a", "b"}, now=0)
                state.observe("a", row(age=age), now=.45, wall=172, poll_round=n)
                self.assertIsNone(state.snapshot(.5)["last_seen"])
                state.begin_round({"a", "b"}, now=2)
                state.observe("b", row(), now=2.01, wall=174, poll_round=n)
                result = state.snapshot(2.02)
                self.assertIsNone(result["current"]["room"])
                self.assertIn("deadline", result["sources"][1]["reason"])
                if expected:
                    self.assertEqual(result["last_seen"]["room"], expected)
                    self.assertEqual(result["last_seen"]["at"], "1970-01-01T00:02:52.000+00:00")
                else:
                    self.assertIsNone(result["last_seen"])

    def test_gap_counts_slots_once_low_contrast_scene_recovery_and_reset(self):
        state = RoomState(settings(), now=0)
        original, _ = state.begin_round({"a", "b"}, now=0)
        state.begin_round({"a"}, now=2)
        state.begin_round({"a"}, now=4)
        state.observe("b", row(), poll_round=original, now=4.1)
        gap = state.snapshot(4.1)["source_health"]["b"]
        self.assertTrue(gap["gap"])
        self.assertEqual(gap["consecutive"], 3)
        self.assertEqual(gap["losses"], {"deadline": 1, "busy": 2})
        self.assertIsNone(gap["last_reply_s"])
        single_source_round(state, "b", row(health="unusable_frame", error="low_contrast",
                                           scene_supported=True), 6, 600)
        after = state.snapshot(7)
        health = after["source_health"]["b"]
        self.assertFalse(health["gap"])
        self.assertEqual((health["recoveries"], health["last_gap_checks"], health["longest"]), (1, 3, 3))
        self.assertEqual((health["last_reply_s"], health["last_recovery_s"]), (1, 1))
        self.assertEqual(after["sample_checks"]["b"]["person_usable"], 0)
        self.assertIsNone(after["current"]["room"])
        single_source_round(state, "b", row(seq=1), 8, 602)
        self.assertEqual(state.snapshot(8)["source_health"]["b"]["consecutive"], 1)
        state.configure(settings(room_b="Kitchen"), now=9)
        self.assertIsNone(state.snapshot(9)["source_health"]["b"]["last_reply_s"])
        self.assertEqual(state.snapshot(9)["source_health"]["b"]["recoveries"], 0)
        self.assertEqual(state.snapshot(9)["source_health"]["b"]["losses"], {})
        self.assertEqual(state.snapshot(9)["source_health"]["b"]["low_contrast_scene"], 0)

    def test_sample_checks_split_person_from_scene_and_preserve_unknown(self):
        state = RoomState(settings(), now=0)
        for n, observation in enumerate((
                row(False, seq=1, scene_supported=True),
                row(seq=2, scene_supported=True, health="unusable_frame", error="low_contrast"),
                row(seq=2, scene_supported=True),  # repeated sequence
                row(seq=3, scene_supported=False),
                row(seq=4, scene_supported=True, age=3000),
                dict(freshness="unknown", health="unpaired")), 1):
            single_source_round(state, "a", observation, n, 1000+n)
        checks = state.snapshot(7)["sample_checks"]
        self.assertEqual(checks["a"], dict(total=6, person_usable=2, scene_received=2, missed=0, interrupted=0))
        self.assertEqual(checks["b"], dict(total=6, person_usable=0, scene_received=0, missed=6, interrupted=0))
        self.assertEqual(checks, state.snapshot(10)["sample_checks"])
        self.assertEqual(RoomState(settings()).snapshot()["sample_checks"]["a"]["total"], 0)

    def test_late_duplicate_reconfigured_and_disabled_samples(self):
        state = RoomState(settings(), now=0)
        first, generation = state.begin_round({"a"}, now=1)
        second, _ = state.begin_round({"a"}, now=2)
        for number in [first, second, second]:
            state.observe("a", row(), poll_round=number, now=2.1, wall=1000)
        checks = state.snapshot(3)["sample_checks"]
        self.assertEqual(checks["a"], dict(total=2, person_usable=1, scene_received=0, missed=1, interrupted=0))
        changed = settings()
        changed["a"]["room"] = "Hall"
        changed["b"]["enabled"] = False
        state.configure(changed, now=4)
        current, _ = state.begin_round({"a", "b"}, now=5)
        state.observe("a", row(seq=2), poll_round=current, generation=generation["a"], now=5.1)
        self.assertEqual(state.snapshot(6)["sample_checks"],
                         {"a": dict(total=0, person_usable=0, scene_received=0, missed=0, interrupted=0)})
        self.assertEqual(checks["a"]["total"], 2)

    def test_move_cancels_peer_and_rejects_pre_move_frames_for_both_capabilities(self):
        state = RoomState(settings(), now=0)
        old, _ = state.begin_round({"a", "b"}, now=.5)
        state.configure(settings(room_b="Hall"), now=1)
        state.observe("a", row(), poll_round=old, now=1.05, wall=10)
        self.assertEqual(state.snapshot(1.05)["sample_checks"]["a"],
                         dict(total=1, person_usable=0, scene_received=0, missed=0, interrupted=1))
        single_source_round(state, "b", row(age=900, scene_supported=True), 1.1, 10)
        data = state.snapshot(1.2)
        self.assertEqual(data["sample_checks"]["b"],
                         dict(total=1, person_usable=0, scene_received=0, missed=0, interrupted=0))
        self.assertIsNone(data["current"]["room"])
        self.assertIsNone(data["last_seen"])
        self.assertIsNone(data["sources"][1]["scene_supported"])
        self.assertEqual(data["events"], [])
        single_source_round(state, "b", row(seq=2, scene_supported=True), 2, 11)
        self.assertEqual(state.snapshot(2)["current"]["room"], "Hall")

    def test_staggered_overlapping_rounds_never_update_current_or_history(self):
        state = RoomState(settings())

        def report(source, result, timestamp):
            state.observe(source, row(result, seq=poll_round, age=260), now=timestamp,
                          wall=100+timestamp, poll_round=poll_round)

        poll_round, _ = state.begin_round({"a", "b"}, now=0)
        report("a", True, .08)
        self.assertIsNone(state.snapshot(.08)["last_seen"])
        report("b", False, .16)
        first = state.snapshot(.16)["last_seen"]
        self.assertEqual(first["room"], "Office")
        for tick, (early, late) in enumerate((("a", "b"), ("b", "a"), ("a", "b")), start=1):
            base = tick * 2.
            poll_round, _ = state.begin_round({"a", "b"}, now=base)
            report(early, True, base+.08)
            middle = state.snapshot(base+.08)
            self.assertIsNone(middle["current"]["room"])
            self.assertIn("Waiting", middle["current"]["reason"])
            self.assertCountEqual([s["status"] for s in middle["sources"]], ["positive", "unknown"])
            report(late, True, base+.16)
            complete = state.snapshot(base+.16)
            self.assertIsNone(complete["current"]["room"])
            self.assertTrue(all(s["status"] == "positive" for s in complete["sources"]))
            # Only the second camera remains fresh in this narrow interval.
            edge = state.snapshot(base+1.85)
            self.assertIsNone(edge["current"]["room"])
            for snapshot in (middle, complete, edge):
                self.assertEqual(snapshot["last_seen"]["at"], first["at"])
                self.assertEqual(snapshot["last_seen"]["room"], "Office")
        poll_round, _ = state.begin_round({"a", "b"}, now=8)
        report("b", True, 8.08)
        state.observe("a", {"health": "source_unreachable"}, now=8.16, poll_round=poll_round)
        final = state.snapshot(8.16)
        self.assertEqual(final["current"]["room"], "Den")
        self.assertEqual(final["last_seen"]["at"], "1970-01-01T00:01:48.080+00:00")
        self.assertEqual(final["sources"][0]["status"], "unknown")

    def test_missed_deadline_does_not_block_or_rewrite_a_newer_round(self):
        state = RoomState(settings())
        first, _ = state.begin_round({"a", "b"}, now=0)
        state.observe("a", row(), now=.1, wall=101, poll_round=first)
        second, _ = state.begin_round({"a"}, now=2)
        state.observe("a", row(seq=2), now=2.1, wall=102, poll_round=second)
        state.observe("b", row(), now=2.2, wall=103, poll_round=first)
        current = state.snapshot(2.2)
        self.assertEqual(current["current"]["room"], "Office")
        self.assertEqual(current["last_seen"]["at"], "1970-01-01T00:01:42.000+00:00")
        self.assertIn("deadline", current["sources"][1]["reason"])

    def test_freshness_at_and_after_budget_is_sample_age_plus_host_elapsed(self):
        state = RoomState(settings())
        single_source_round(state, "a", row(age=1000.), now=10, wall=100)
        at_limit = state.snapshot(now=11, wall=99999)
        self.assertEqual(at_limit["current"]["room"], "Office")
        self.assertEqual(at_limit["sources"][0]["age_s"], 2)
        expired = state.snapshot(now=11.001, wall=0)
        self.assertIsNone(expired["current"]["room"])
        self.assertEqual(expired["sources"][0]["status"], "unknown")
        self.assertEqual(expired["last_seen"]["room"], "Office")
        self.assertEqual(expired["last_seen"]["at"], "1970-01-01T00:01:40.000+00:00")
        self.assertAlmostEqual(expired["last_seen"]["age_s"], 1.001)

    def test_positive_must_still_be_fresh_when_peer_finishes(self):
        state = RoomState(settings())
        r, _ = state.begin_round({"a", "b"}, now=10)
        state.observe("a", row(age=1800), now=10, wall=100, poll_round=r)
        state.observe("b", row(False), now=10.3, wall=101, poll_round=r)
        finished = state.snapshot(now=10.3)
        self.assertIsNone(finished["current"]["room"])
        self.assertIsNone(finished["last_seen"])

    def test_equal_observation_times_are_ambiguous_in_either_order(self):
        for first, second in (("a", "b"), ("b", "a")):
            with self.subTest(first=first):
                state = RoomState(settings())
                single_source_round(state, "a", row(), now=1, wall=10)
                original = state.snapshot(now=1)["last_seen"]["at"]
                r, _ = state.begin_round({first, second}, now=9)
                state.observe(first, row(seq=2), now=9, wall=90, poll_round=r)
                state.observe(second, row(seq=2), now=9, wall=90, poll_round=r)
                snapshot = state.snapshot(now=9)
                self.assertIsNone(snapshot["current"]["room"])
                self.assertEqual(snapshot["last_seen"], dict(room="Office", at=original, age_s=8))

    def test_late_overlapping_worker_results_cannot_create_order(self):
        state = RoomState(settings())
        single_source_round(state, "a", row(), now=2, wall=20)
        r, _ = state.begin_round({"a", "b"}, now=10)
        state.observe("a", row(seq=2), now=11, wall=110, poll_round=r)
        state.observe("b", row(), now=10, wall=100, poll_round=r)
        snapshot = state.snapshot(now=11)
        self.assertIsNone(snapshot["current"]["room"])
        self.assertEqual(snapshot["last_seen"]["at"], "1970-01-01T00:00:20.000+00:00")
        state.observe("a", row(False, seq=1), now=9, wall=90, poll_round=r)
        self.assertEqual(state.snapshot(now=11)["sources"][0]["status"], "positive")

    def test_mixed_negative_and_unknown_never_means_empty(self):
        state = RoomState(settings())
        r, _ = state.begin_round({"a", "b"}, now=10)
        state.observe("a", row(False), now=10, wall=100, poll_round=r)
        state.observe("b", row(health="unusable_frame", error="low_contrast"), now=10, wall=100, poll_round=r)
        result = state.snapshot(now=10)
        self.assertIsNone(result["current"]["room"])
        self.assertIsNone(result["last_seen"])
        self.assertEqual([s["status"] for s in result["sources"]], ["negative", "unknown"])
        self.assertIn("contrast", result["sources"][1]["reason"])

    def test_misrouted_result_cannot_issue_a_new_historical_sighting(self):
        state = RoomState(settings())
        single_source_round(state, "b", row(seq=2, source_id="a"), now=6, wall=60)
        self.assertEqual(state.snapshot(now=6)["sources"][1]["status"], "unknown")
        self.assertIsNone(state.snapshot(now=6)["last_seen"])

    def test_dubious_frame_metadata_never_establishes_presence(self):
        for changes in ({"time_basis": "source-unverified"}, {"age_upper_ms": None},
                        {"age_upper_ms": float("nan")}, {"age_upper_ms": -1}, {"age_upper_ms": 2001},
                        {"session": None}, {"sequence": True}, {"capture_elapsed_ms": None},
                        {"freshness": "stale"}, {"person_visible": None}, {"health": "source_unreachable"}):
            with self.subTest(changes=changes):
                state = RoomState(settings())
                single_source_round(state, "a", row(**changes), now=10, wall=100)
                result = state.snapshot(now=10)
                self.assertIsNone(result["current"]["room"])
                self.assertIsNone(result["last_seen"])
                self.assertEqual(result["sources"][0]["status"], "unknown")

    def test_replayed_frames_and_frozen_sensor_time(self):
        state = RoomState(settings())
        single_source_round(state, "a", row(time_basis="sensor-realtime"), now=1, wall=10)
        for at, duplicate in [(1.1, row()), (1.2, row(seq=2, time_basis="sensor-realtime", capture_elapsed_ms=10))]:
            single_source_round(state, "a", duplicate, now=at, wall=11)
            self.assertEqual(state.snapshot(now=at)["sources"][0]["status"], "unknown")
            self.assertEqual(state.snapshot(now=at)["last_seen"]["at"], "1970-01-01T00:00:10.000+00:00")
        single_source_round(state, "a", row(session="restarted"), now=2, wall=20)
        self.assertEqual(state.snapshot(now=2)["sources"][0]["status"], "positive")

    def test_full_replace_invalidates_changed_sources_and_preserves_historical_room(self):
        state = RoomState(settings())
        gen_a, gen_b = state.generation("a"), state.generation("b")
        single_source_round(state, "a", row(), now=1, wall=10, generation=gen_a)
        update = settings()
        update["a"].update(enabled=False, room="Porch")
        state.configure(update, now=1.5)
        self.assertIsNone(state.enabled_generation("a"))
        self.assertNotEqual(state.generation("a"), gen_a)
        self.assertEqual(state.generation("b"), gen_b)
        single_source_round(state, "a", row(seq=2), now=2, wall=20)
        snapshot = state.snapshot(now=2)
        self.assertEqual(snapshot["sources"][0]["status"], "disabled")
        self.assertEqual(snapshot["last_seen"]["room"], "Office")
        update["a"]["enabled"] = True
        state.configure(update, now=2.5)
        single_source_round(state, "a", row(seq=3), now=3, wall=30, generation=gen_a)
        self.assertIsNone(state.snapshot(now=3)["current"]["room"])
        single_source_round(state, "a", row(session="new"), now=4, wall=40, generation=state.enabled_generation("a"))
        self.assertEqual(state.snapshot(now=4)["current"]["room"], "Porch")

    def test_shared_room_is_one_location_and_fresh_negative_does_not_erase_last(self):
        state = RoomState(settings("Office"))
        r, _ = state.begin_round({"a", "b"}, now=1)
        for source in ("a", "b"):
            state.observe(source, row(), now=1, wall=10, poll_round=r)
        self.assertEqual(state.snapshot(now=1)["current"]["room"], "Office")
        r, _ = state.begin_round({"a", "b"}, now=2)
        for source in ("a", "b"):
            state.observe(source, row(False, seq=2), now=2, wall=20, poll_round=r)
        result = state.snapshot(now=2)
        self.assertIsNone(result["current"]["room"])
        self.assertEqual(result["last_seen"]["age_s"], 1)
        self.assertIsNone(RoomState(settings()).snapshot()["last_seen"])

    def test_validate_full_settings_before_applying(self):
        original = settings()
        original["a"]["label"] = "  Tāblet  "
        self.assertEqual(validate_settings(original, ("a", "b"))["a"]["label"], "Tāblet")
        state = RoomState(original)
        for change in ({"room": ""}, {"room": "x"*65}, {"room": "a\nb"}, {"enabled": 1}, {"token": "secret"}):
            with self.subTest(change=change):
                invalid = settings()
                invalid["a"].update(change)
                with self.assertRaises(ValueError):
                    state.configure(invalid)
        with self.assertRaises(ValueError):
            state.configure({"a": original["a"]})
        self.assertEqual(state.generation("a"), 0)
        self.assertEqual(state.snapshot(now=1)["sources"][0]["label"], "Tāblet")


if __name__ == "__main__":
    unittest.main()
