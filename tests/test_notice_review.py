"""Only a fictional destination and invented decisions."""
from dataclasses import replace
import unittest

from experiments.notice_review import Draft, rehearse


class NoticeReviewTests(unittest.TestCase):
    def setUp(self):
        self.draft = Draft("fixture", "digest", 100)
        self.facts = dict(approved=self.draft, current_grant=True, ready=True, online=True)

    def test_default_off_and_exact_draft_binding(self):
        self.assertEqual(rehearse(self.draft, now=10), ("review_required", ()))
        for change in [dict(revision=2), dict(event="later"), dict(kind="approach"), dict(expires=200)]:
            self.assertEqual(rehearse(replace(self.draft, **change), now=10, **self.facts),
                             ("review_required", ()))
        for change in [dict(audience="another"), dict(detail="report"), dict(channel="external")]:
            other = replace(self.draft, **change)
            self.assertEqual(rehearse(other, now=10, **{**self.facts, "approved": other}),
                             ("unsupported", ()))

    def test_no_file_no_grant_no_internet_or_expired(self):
        for switch, reason in [("current_grant", "review_required"), ("ready", "source_unverified"),
                               ("online", "local_only")]:
            self.assertEqual(rehearse(self.draft, now=10, **{**self.facts, switch: False}), (reason, ()))
        self.assertEqual(rehearse(self.draft, now=100, **self.facts), ("expired", ()))

    def test_failed_unknown_and_accepted_do_not_imply_read_or_retry(self):
        for outcome in ("failed", "unknown", "accepted"):
            decision, log = rehearse(self.draft, now=10, response=outcome, **self.facts)
            self.assertEqual((decision, len(log)), (outcome, 1))
            for draft in (self.draft, replace(self.draft, revision=2)):
                status, retained = rehearse(draft, now=11, history=tuple(log),
                                            **{**self.facts, "approved": draft})
                self.assertEqual((status, retained), ("already_attempted", log))
            # A different kind needs its own approval and has a different identity.
            different = replace(self.draft, kind="approach")
            second, two = rehearse(different, now=11, history=log, response="accepted",
                                    **{**self.facts, "approved": different})
            self.assertEqual((second, len(two)), ("accepted", 2))
        with self.assertRaises(ValueError):
            rehearse(self.draft, now=10, response="read", **self.facts)


if __name__ == "__main__":
    unittest.main()
