"""Separate production of usable replies from their lifetime, using the real room state."""
import unittest

from experiments.feed_freshness import FreshnessWindow
from hub.rooms import RoomState


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.state = RoomState({"one": dict(label="Fixture", room="Studio", enabled=True)}, now=0)
        self.window = FreshnessWindow()
        self.read(0)

    def sample(self, at, seq, age, **kwargs):
        n, _ = self.state.begin_round({"one"}, now=at, wall=2000 + at)
        row = dict(health="ok", freshness="fresh", person_visible=False, age_upper_ms=age,
                   time_basis="fixture-production", session="fake", sequence=seq,
                   capture_elapsed_ms=seq*2000, scene_supported=True)
        row.update(kwargs)
        self.state.observe("one", row, poll_round=n, now=at, wall=2000 + at)

    def read(self, at):
        self.window.observe(dict(self.state.snapshot(at), settings_version=1))

    def test_successful_checks_can_expire_before_the_next_poll(self):
        self.sample(2, 1, 1500)
        self.read(2.5)  # Exactly 2 s is still current.
        self.read(2.501)
        self.read(3.9)
        self.sample(4, 2, 250, person_visible=True)
        self.read(5.1)
        self.assertEqual(self.window.summary(), [dict(
            slots=2, person_usable=2, scene_received=2,
            reads=dict(current=2, expired=2, other=1, low_contrast=0),
            timed=2, age_median_ms=875, age_p90_ms=1375)])

    def test_low_contrast_and_late_inputs_have_no_person_age(self):
        self.sample(2, 1, 440, health="unusable_frame", error="low_contrast")
        self.read(2.1)
        self.sample(4, 2, 2400, health="stale_frame", freshness="stale", error="age_limit_exceeded")
        self.read(4.2)
        self.assertEqual(self.window.summary(), [dict(
            slots=2, person_usable=0, scene_received=1,
            reads=dict(current=0, expired=0, other=2, low_contrast=1),
            timed=0, age_median_ms=None, age_p90_ms=None)])

    def test_missing_at_publication_is_not_an_expired_success(self):
        self.sample(2, 1, 500)
        self.read(2.1)
        self.sample(5, 2, 2001)
        shot = self.state.snapshot(5.1)
        self.assertEqual(shot["sources"][0]["reason"], "Observation expired")
        self.assertEqual(shot["source_health"]["one"]["consecutive"], 1)
        self.read(5.1)
        result = self.window.summary()[0]
        self.assertEqual(result["reads"]["expired"], 0)
        self.assertEqual(result["reads"]["other"], 2)
        self.assertEqual(result["timed"], 1)

    def test_first_and_unobserved_slots_do_not_fabricate_timing(self):
        self.sample(2, 1, 750)
        self.window = FreshnessWindow()
        self.read(2.1)
        self.sample(4, 2, 900)
        self.sample(6, 3, 1100)
        self.read(7.2)  # First read for this slot is already expired.
        result = self.window.summary()[0]
        self.assertEqual((result["slots"], result["timed"], result["age_median_ms"]), (2, 1, 1100))
        result["reads"]["current"] = 500
        self.assertEqual(self.window.summary()[0]["reads"]["current"], 1)

    def test_disabled_sources_and_sensitive_content_are_absent_from_summary(self):
        state = RoomState({
            "first-private": dict(label="Alpha", room="Studio", enabled=True),
            "disabled": dict(label="Beta", room="Office", enabled=False),
            "last-private": dict(label="Gamma", room="Den", enabled=True),
        }, now=0)
        window = FreshnessWindow()
        before = dict(state.snapshot(0), settings_version=1)
        window.observe(before)
        number, _ = state.begin_round({"first-private", "last-private"}, now=2, wall=500)
        for key, present in (("first-private", True), ("last-private", False)):
            state.observe(key, dict(person_visible=present, session="example", sequence=1,
                                    capture_elapsed_ms=1000, age_upper_ms=330, health="ok",
                                    freshness="fresh", time_basis="fixture-production"),
                          poll_round=number, now=2, wall=500)
        window.observe(dict(state.snapshot(2.1), settings_version=1))
        report = window.summary()
        self.assertEqual(len(report), 2)
        self.assertEqual(report[0], report[1])
        self.assertEqual(report[0]["timed"], 1)
        self.assertNotRegex(str(report), "private|Studio|Alpha|Gamma|Den|positive|negative")
        before["sources"].reverse()
        with self.assertRaisesRegex(ValueError, "roster"):
            window.observe(before)

    def test_counter_reset_or_configuration_change_invalidates_the_run(self):
        before = self.state.snapshot(1)
        self.sample(2, 1, 250)
        self.read(2.1)
        with self.assertRaises(ValueError):
            self.window.observe(dict(before, settings_version=1))
        with self.assertRaises(ValueError):
            self.window.observe(dict(self.state.snapshot(3), settings_version=2))
