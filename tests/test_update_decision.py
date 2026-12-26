"""DEV-8 tabletop cases. No clock, files, real releases or connectivity."""
from dataclasses import replace
import unittest

from experiments.update_decision import Candidate, Evidence, Host, decide


OFFER = Candidate("a" * 40, "b" * 64, 8, 200)
FACTS = Evidence(OFFER.revision, OFFER.revision, OFFER, OFFER.digest, frozenset({"dashboard"}),
                 trusted_workflow=True, required_checks_passed=True, compatible=True)
HOST = Host("c" * 64, 7, opted_in=True, stopped=False, paused=False, report_active=False,
            healthy_baseline=True, window_open=True)


class UpdateDecisionTest(unittest.TestCase):
    def check(self, expected, *, build=OFFER, proof=FACTS, host=HOST, now=100):
        self.assertEqual(decide(build, proof, host, now=now), expected)

    def test_only_complete_independent_evidence_allows_rehearsal(self):
        self.check(("rehearse", "eligible"))
        self.check(("rehearse", "eligible"),
                   proof=replace(FACTS, changes=frozenset({"hub", "docs"})), now=199)
        self.check(("reject", "expired"), now=200)
        self.check(("reject", "expired"), now=201)
        self.check(("reject", "invalid_input"), now=True)
        for update in ({"revision": "main"}, {"digest": "not-a-digest"}, {"sequence": True},
                       {"sequence": 0}, {"expires_at": -1}):
            with self.subTest(update=update):
                self.check(("reject", "invalid_input"), build=replace(OFFER, **update))

    def test_no_candidate_can_supply_its_own_authority(self):
        for reason, fact in (
            ("untrusted_build", {"reviewed_main_merge": ""}),  # direct push
            ("untrusted_build", {"reviewed_main_merge": "1" * 40}),  # PR head
            ("untrusted_build", {"trusted_workflow": False}),
            ("checks_missing", {"tested_revision": "2" * 40}),
            ("checks_missing", {"required_checks_passed": False}),
            ("wrong_bytes", {"observed_digest": "d" * 64}),
            ("no_authorization", {"approved_candidate": None}),
            ("no_authorization", {"approved_candidate": replace(OFFER, sequence=9)}),
            ("no_authorization", {"approved_candidate": replace(OFFER, expires_at=300)}),
            ("no_authorization", {"approved_candidate": replace(OFFER, digest="e" * 64)}),
        ):
            with self.subTest(reason=reason, fact=fact):
                self.check(("reject", reason), proof=replace(FACTS, **fact))

    def test_local_state_survives_restart_and_rollback(self):
        self.check(("reject", "invalid_local_state"), host=replace(HOST, high_water=-1))
        self.check(("skip", "unchanged"), host=replace(HOST, installed_digest=OFFER.digest))
        self.check(("skip", "docs_only"), proof=replace(FACTS, changes=frozenset({"docs"})))
        restarted = replace(HOST, installed_digest=OFFER.digest, high_water=8)
        self.check(("skip", "already_seen"), host=restarted)
        self.check(("skip", "already_seen"), host=replace(HOST, high_water=9))
        rolled_back = replace(HOST, high_water=8, quarantined=frozenset({OFFER.digest}))
        self.check(("reject", "quarantined"), host=rolled_back)
        renamed = replace(OFFER, sequence=10)
        self.check(("reject", "quarantined"), host=rolled_back, build=renamed,
                   proof=replace(FACTS, approved_candidate=renamed))

    def test_unattended_scope_is_an_allowlist(self):
        for category in ("updater", "signing", "trust", "schema", "consent", "permissions",
                         "retention", "privacy", "android", "unexpected"):
            with self.subTest(category=category):
                self.check(("review", "sensitive_or_unknown"),
                           proof=replace(FACTS, changes=frozenset({"hub", category})))
        self.check(("review", "sensitive_or_unknown"), proof=replace(FACTS, changes=frozenset()))
        self.check(("review", "incompatible"), proof=replace(FACTS, compatible=False))

    def test_default_off_and_conflicting_states(self):
        self.check(("defer", "not_enabled"), host=Host(HOST.installed_digest, 7))
        for reason, local in (
            ("not_enabled", {"opted_in": 1}),
            ("stopped", {"stopped": True, "paused": True, "healthy_baseline": False}),
            ("paused", {"paused": True}),
            ("report_active", {"report_active": True}),
            ("degraded", {"healthy_baseline": False}),
            ("outside_window", {"window_open": False}),
        ):
            with self.subTest(reason=reason):
                self.check(("defer", reason), host=replace(HOST, **local))
        self.check(("reject", "expired"), host=replace(HOST, stopped=True), now=300)
