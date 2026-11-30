import unittest
from hub.activity import Activity


class ActivityTests(unittest.TestCase):
    def sample(self, tracker, moment, person, motion=False, session="first"):
        return tracker.observe({"session": session, "health": "ok" if person is not None else "stale_frame",
                                "freshness": "fresh" if person is not None else "stale",
                                "person_visible": person, "motion": motion}, moment)

    def test_elapsed_time_and_detector_transitions(self):
        tracker = Activity(5)
        self.assertEqual(self.sample(tracker, 0, True)["event"], "initial_observation")
        self.assertEqual(self.sample(tracker, 2.75, True)["visible_low_scene_change_s"], 2.75)
        self.assertIsNone(self.sample(tracker, 3.5, True, True)["visible_low_scene_change_s"])
        self.assertEqual(self.sample(tracker, 5, False)["event"], "detection_ended")
        self.assertEqual(self.sample(tracker, 7, True)["event"], "person_detected")

    def test_gap_session_and_interruption_reset_evidence(self):
        tracker = Activity(5)
        self.sample(tracker, 2, True)
        self.assertEqual(self.sample(tracker, 10, True)["visible_low_scene_change_s"], 0)
        self.assertEqual(self.sample(tracker, 11, None)["event"], "monitoring_unavailable")
        self.assertIsNone(self.sample(tracker, 12, None)["event"])
        self.assertEqual(self.sample(tracker, 20, True)["event"], "monitoring_resumed")
        self.assertEqual(self.sample(tracker, 23, False, session="new")["event"], "initial_observation")
        self.assertIsNone(self.sample(tracker, 24, True, motion=None, session="new")["visible_low_scene_change_s"])
