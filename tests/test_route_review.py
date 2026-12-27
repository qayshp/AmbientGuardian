"""Synthetic events and scheduled samples only."""
from datetime import datetime, timezone
import unittest

from hub.history import iso, millis
from hub.night_checks import Point, review_checks
from hub.passage import BRIGHT, DIM, PERSON, Route
from hub.route_review import assess


START = millis("2032-08-20T22:00:00Z")
KEYS = ("first", "second", "third")
LABELS = ("Study", "Corridor", "Den")
MOTION = "motion_in_view"


def at(seconds):
    return START + round(seconds*1000)


def event(t, kind=PERSON, room="second", direction=None, source=None):
    return dict(at=iso(at(t)), type=kind, room_id=room, source_id=source or "private-"+room,
                direction=direction)


def pulse(t):
    return [event(t-10, BRIGHT), event(t), event(t+5, MOTION), event(t+15), event(t+40, DIM)]


def samples():
    return {k: [Point(at(s), True, True) for s in range(0, 600, 2)] for k in KEYS}


def decisions(rows, points=None, labels=LABELS):
    def clock(t):
        return datetime.fromtimestamp(t/1000, timezone.utc).strftime("%H:%M:%S")

    checks = None
    if points is not None:
        checks = review_checks(dict(events=rows), {}, Route("first", "second", START, "third"),
                               dict(zip(KEYS, labels)), {}, points, START, at(600))
    return assess(rows, KEYS, labels, checks, points or {}, clock)


def status(rows, points=None):
    return decisions(rows, points)[0]["status"]


class RouteReviewTests(unittest.TestCase):
    def setUp(self):
        self.pulses = pulse(75) + pulse(450)
        self.single = [event(65, BRIGHT), event(75), event(450), event(460, DIM)]

    def test_light_timeout_can_support_a_review_without_check_evidence(self):
        rows = self.pulses + [event(71, MOTION, "third"), event(460, MOTION, "third")]
        result, = decisions(rows[::-1])
        self.assertEqual((result["first"], result["last"]), (at(90), at(450)))
        self.assertEqual(result["status"], "Review")
        self.assertIn("each sighting", result["note"])
        self.assertIn("motion near", result["note"])
        self.assertIn("incomplete", result["note"])
        self.assertNotIn("private-", str(result))
        self.assertEqual(status(rows, samples()), "Review")
        self.assertEqual(status(self.single), "Unresolved")

    def test_one_light_cycle_without_corroboration_could_be_lingering(self):
        result, = decisions(self.single, samples())
        self.assertEqual(result["status"], "Review")
        self.assertIn("stayed in the passage", result["note"])
        self.assertEqual(status(self.single + [event(76, MOTION)], samples()), "Review")
        self.assertEqual(status(self.single + [event(40, room="first")], samples()), "Review")

    def test_sparse_alternative_room_cannot_rule_out_a_crossing(self):
        # Regression from the older #32 proposal. Three sparse negatives,
        # no scene support and no checks for the origin or passage.
        readings = {"third": [Point(at(s), s % 120 == 0, False) for s in range(90, 450, 2)]}
        result, = decisions(self.pulses, readings)
        self.assertEqual(result["status"], "Review")
        self.assertIn("cannot rule out a crossing through Den", result["note"])
        self.assertNotIn("No person detection", result["note"])

    def test_one_cycle_with_movement_or_origin_evidence_at_both_ends(self):
        for cues in ([event(76, MOTION), event(445, MOTION)],
                     [event(40, room="first"), event(540, room="first")]):
            self.assertEqual(status(self.single + cues, samples()), "Possible")

    def test_two_light_cycles_need_strong_checks_and_no_competing_motion(self):
        self.assertEqual(status(self.pulses, samples()), "Possible")
        # Alternate room motion in the middle is a conflict, not a person.
        for t in [180, 300, 375]:
            self.assertEqual(status(self.pulses + [event(t, MOTION, "third")], samples()), "Unresolved")

    def test_other_person_excludes_even_with_incomplete_checks_and_without_new_onset(self):
        for t in [90, 140, 450]:
            self.assertEqual(status(self.pulses + [event(t, room="third")]), "Excluded")
        points = samples()
        points["third"][75] = Point(at(150), True, True, at(150))
        result, = decisions(self.pulses, points, labels=("Study", "Passage", "Loft"))
        self.assertEqual(result["status"], "Excluded")
        self.assertIn("Loft", result["note"])
        self.assertIn("22:02:30", result["note"])
        self.assertEqual(status(self.pulses + [event(89, room="third"), event(451, room="third")],
                                samples()), "Possible")

    def test_missing_lights_need_both_motion_and_independent_evidence(self):
        people = [event(75), event(450)]
        movement = [event(72, MOTION), event(459, MOTION)]
        bracket = [event(30, room="first"), event(490, room="first")]
        self.assertFalse(decisions(people + movement, samples()))
        self.assertFalse(decisions(people + bracket, samples()))
        self.assertEqual(status(people + movement + bracket, samples()), "Possible")
        opposite = [event(72, "doorway_motion", direction="left_to_right"),
                    event(459, "doorway_motion", direction="right_to_left")]
        self.assertEqual(status(people + opposite, samples()), "Possible")
        self.assertFalse(decisions([x for x in self.pulses if x["type"] != PERSON], samples()))

    def test_unknown_checks_restart_and_incomplete_or_conflicting_events(self):
        for key in KEYS:
            points = samples()
            points[key][90] = Point(at(180), True, True, changed=True)
            self.assertEqual(status(self.pulses, points), "Unresolved")
            points[key] = ()
            self.assertEqual(status(self.pulses, points), "Review")
        points = samples()
        points["third"][60:90] = [Point(at(s), False, True) for s in range(120, 180, 2)]
        self.assertEqual(status(self.pulses, points), "Review")
        self.assertEqual(status(self.single, points), "Unresolved")
        points = samples()
        points["second"][90] = Point(at(180), True, True, at(180))
        self.assertEqual(status(self.pulses, points), "Unresolved")
        for extra in ([event(200, MOTION)], [event(150, room="first")], [event(200, room="fourth")],
                      [event(80, "doorway_motion", direction="top_to_bottom"),
                       event(450, "doorway_motion", direction="top_to_bottom")],
                      [event(80, "doorway_motion", direction="left_to_right"),
                       event(81, "doorway_motion", direction="right_to_left")]):
            self.assertEqual(status(self.pulses + extra, samples()), "Unresolved")

    def test_shared_sighting_lingering_wrong_source_and_grouped_events(self):
        items = decisions(self.pulses + pulse(230), samples())
        self.assertEqual([x["status"] for x in items], ["Unresolved", "Unresolved"])
        for rows in (self.pulses + [event(85, source="other")],
                     self.pulses + [event(165), event(210)],
                     self.pulses + [dict(event(80), count=2)],
                     [dict(row, id="same") for row in self.pulses],
                     pulse(75) + pulse(200), pulse(75) + pulse(1340)):
            self.assertFalse(decisions(rows, samples()))
