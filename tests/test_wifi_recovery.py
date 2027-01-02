"""SPIKE-11 offline cases. No Android API, radio, network, file or device."""
import unittest

from experiments.wifi_recovery import (
    Cause, Config, FakeClock, Phase, Result, Sim, WifiRecovery, WifiState,
    scenarios, manual_fallback_action, WIFI_PANEL, WIFI_SETTINGS,
)


class WifiRecoveryTest(unittest.TestCase):
    def test_default_off_has_no_action(self):
        sim = Sim(opt_in=False)
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.phase, Phase.OFF)
        self.assertEqual(sim.ctrl.last_outcome, "ignored_opt_out")

    def test_associated_through_non_wifi_noise_does_no_action(self):
        sim = Sim(network_kwargs={"associated": True})
        # VPN change, internet outage, lost hub, broken forwarding, stale
        # camera and operator interaction leave the link associated.
        for changes in ({"vpn": True}, {"internet": False},
                        {"hub": False, "camera_fresh": False},
                        {"vpn": False, "internet": True, "hub": True,
                         "camera_fresh": True, "operator_active": True}):
            sim.signal(**changes)
            self.assertTrue(sim.network.associated)
            self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        self.assertEqual(sim.ctrl.conditions, sim.network.signals)
        self.assertIn("conditions_observed", [e.kind for e in sim.ctrl.events])
        sim.advance(600)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.last_outcome, "none")
        with self.assertRaises(ValueError):
            sim.signal(ssid="not-allowed")
        self.assertEqual(sim.clock.now, 604.0)

    def test_brief_handoff_and_automatic_retry_cancel_grace(self):
        for delay in (0, 5, 19.9):
            with self.subTest(delay=delay):
                sim = Sim()
                sim.lose_join()
                sim.network.schedule_state(delay, associated=True)
                sim.advance(100)
                self.assertEqual(sim.calls(), [])
                self.assertEqual(sim.ctrl.last_outcome, "recovered_without_action")

    def test_manual_reselect_during_grace_cancels_pending_attempt(self):
        sim = Sim()
        sim.lose_join()
        sim.advance(3)
        sim.manual_reselect()
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.network.manual_reselects, [3.0])
        self.assertEqual(sim.ctrl.last_outcome, "recovered_without_action")

    def test_deliberate_unknown_disabled_and_airplane_take_manual_path(self):
        cases = (
            ("manual_deliberate", {"cause": Cause.DELIBERATE}, {}),
            ("manual_unknown", {"cause": Cause.UNKNOWN}, {}),
            ("manual_wifi_not_enabled",
             {"wifi_state": WifiState.DISABLED}, {}),
            ("manual_wifi_not_enabled",
             {"wifi_state": WifiState.UNKNOWN}, {}),
            ("manual_airplane_mode", {}, {"airplane_mode": True}),
        )
        for outcome, loss, network in cases:
            with self.subTest(outcome=outcome, loss=loss, network=network):
                sim = Sim(network_kwargs=network)
                sim.lose_join(**loss)
                sim.advance(1000)
                self.assertEqual(sim.calls(), [])
                self.assertEqual(sim.ctrl.last_outcome, outcome)
                self.assertEqual(sim.ctrl.phase, Phase.MANUAL)

    def test_reconnect_accepted_is_not_treated_as_recovery(self):
        sim = Sim(network_kwargs={
            "reconnect_result": Result.ACCEPTED, "reconnect_delay": None})
        sim.lose_join()
        sim.advance(100)
        self.assertEqual(sim.ctrl.last_outcome, "manual_reconnect_inconclusive")
        self.assertEqual([c[1] for c in sim.calls()], ["reconnect"])
        self.assertEqual(sim.ctrl.phase, Phase.MANUAL)

    def test_reconnect_success_is_recorded_as_observed_sequence(self):
        sim = Sim(network_kwargs={
            "reconnect_result": Result.ACCEPTED, "reconnect_delay": 5})
        sim.lose_join()
        sim.advance(100)
        self.assertEqual(sim.ctrl.last_outcome, "recovered_after_reconnect")
        self.assertEqual([(c[1], c[3]) for c in sim.calls()],
                         [("reconnect", "accepted")])
        kinds = [e.kind for e in sim.ctrl.events]
        self.assertIn("association_returned_after_reconnect_sequence", kinds)

    def test_reconnect_refused_then_single_radio_cycle_recovers(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1,
            "associate_after_on_delay": 3})
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(sim.ctrl.last_outcome, "recovered_after_radio_cycle")
        self.assertEqual([(c[1], c[2], c[3]) for c in sim.calls()], [
            ("reconnect", None, "refused"),
            ("set_wifi_enabled", False, "accepted"),
            ("set_wifi_enabled", True, "accepted"),
        ])
        # One off command and one on command for this incident.
        self.assertEqual(len(sim.calls()), 3)

    def test_inconclusive_reconnect_then_auth_error_needs_manual_reselect(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.ACCEPTED, "reconnect_delay": None,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1,
            "associate_after_on_delay": None})
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(sim.ctrl.last_outcome,
                         "association_not_restored_after_cycle")
        self.assertIn("auth_error_after_cycle", sim.ctrl.risks)
        self.assertEqual(len(sim.calls()), 3)
        self.assertEqual(sim.network.wifi_state, WifiState.ENABLED)
        self.assertFalse(sim.network.associated)
        # No repeat loop while still disconnected.
        sim.advance(10000)
        self.assertEqual(len(sim.calls()), 3)
        # Only the manual reselection restores association; the app stays quiet.
        sim.manual_reselect(delay=2)
        self.assertTrue(sim.network.associated)
        self.assertEqual(len(sim.calls()), 3)
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        self.assertIn("association_restored_in_manual",
                      [e.kind for e in sim.ctrl.events])
        sim.advance(10000)
        self.assertEqual(len(sim.calls()), 3)

    def test_unsupported_and_rejected_calls_are_bounded(self):
        cases = (
            (Result.REFUSED, Result.REFUSED, "manual_radio_refused", 2),
            (Result.UNSUPPORTED, Result.UNSUPPORTED,
             "manual_radio_unsupported", 2),
        )
        for reconnect, off, outcome, count in cases:
            with self.subTest(outcome=outcome):
                sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
                    "reconnect_result": reconnect, "off_result": off})
                sim.lose_join()
                sim.advance(5000)
                self.assertEqual(sim.ctrl.last_outcome, outcome)
                self.assertEqual(len(sim.calls()), count)
                self.assertNotIn(True, [c[2] for c in sim.calls()])

    def test_radio_disabled_by_config_never_toggles(self):
        sim = Sim(Config(allow_radio_cycle=False), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1})
        sim.lose_join()
        sim.advance(5000)
        self.assertEqual(sim.ctrl.last_outcome, "manual_reconnect_refused")
        self.assertEqual([c[1] for c in sim.calls()], ["reconnect"])

    def test_radio_off_timeout_does_not_send_enable(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_never_completes": True})
        sim.lose_join()
        sim.advance(5000)
        self.assertEqual(sim.ctrl.last_outcome, "manual_radio_off_timeout")
        self.assertEqual([(c[1], c[2]) for c in sim.calls()], [
            ("reconnect", None), ("set_wifi_enabled", False)])
        self.assertEqual(sim.network.wifi_state, WifiState.ENABLED)

    def test_failed_reenable_is_terminal_and_explicit_risk(self):
        cases = (
            {"on_result": Result.REFUSED},
            {"on_never_completes": True},
        )
        for on in cases:
            with self.subTest(on=on):
                kwargs = {
                    "reconnect_result": Result.REFUSED,
                    "off_result": Result.ACCEPTED, "off_delay": 1,
                    "on_result": Result.ACCEPTED, "on_delay": 1,
                }
                kwargs.update(on)
                sim = Sim(Config(allow_radio_cycle=True), network_kwargs=kwargs)
                sim.lose_join()
                sim.advance(10000)
                self.assertEqual(sim.ctrl.last_outcome, "failed_to_reenable")
                self.assertTrue({"failed_to_reenable", "wifi_left_off",
                                 "remote_path_lost"} <= sim.ctrl.risks)
                self.assertNotEqual(sim.network.wifi_state, WifiState.ENABLED)
                self.assertEqual([(c[1], c[2]) for c in sim.calls()], [
                    ("reconnect", None),
                    ("set_wifi_enabled", False),
                    ("set_wifi_enabled", True)])
                # A later tick or loss must not start another cycle.
                sim.advance(10000)
                sim.lose_join()
                sim.advance(10000)
                self.assertEqual(len(sim.calls()), 3)

    def test_app_death_while_radio_off_does_not_auto_resume_or_repeat(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1})
        sim.lose_join()
        sim.advance_to(20)
        self.assertEqual([(c[1], c[2]) for c in sim.calls()], [
            ("reconnect", None), ("set_wifi_enabled", False)])
        self.assertEqual(sim.ctrl.phase, Phase.RADIO_OFF_WAIT)
        # The radio finishes switching off while the process is gone.
        sim.lose_process(1)
        self.assertEqual(sim.clock.now, 21.0)
        self.assertEqual(sim.network.wifi_state, WifiState.DISABLED)
        sim.recreate(opt_in=True)
        self.assertEqual(sim.ctrl.phase, Phase.MANUAL)
        self.assertEqual(sim.ctrl.last_outcome, "interrupted_recovery")
        self.assertEqual(sim.ctrl.cooldown_until, 621.0)
        self.assertTrue({"app_death_while_radio_off", "wifi_left_off",
                         "remote_path_lost"} <= sim.ctrl.risks)
        # Radio stays off and no unrequested call follows recreation.
        sim.advance(10)
        self.assertEqual(len(sim.calls()), 2)
        self.assertEqual(sim.network.wifi_state, WifiState.DISABLED)
        # A manual reselect restores the link, but the restarted cooldown
        # still blocks a new incident until it expires.
        sim.network.wifi_state = WifiState.ENABLED
        sim.manual_reselect()
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(len(sim.calls()), 2)
        self.assertEqual(sim.ctrl.last_outcome, "manual_cooldown")

    def test_recreation_during_grace_or_reconnect_wait_goes_manual(self):
        sim = Sim()
        sim.lose_join()
        sim.advance(5)
        sim.recreate(opt_in=True)
        self.assertEqual(sim.ctrl.phase, Phase.MANUAL)
        self.assertEqual(sim.ctrl.last_outcome, "interrupted_recovery")
        self.assertEqual(sim.ctrl.cooldown_until, 605.0)
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        sim.manual_reselect()
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        sim.lose_join()
        sim.advance(100)
        self.assertEqual([c[1] for c in sim.calls()], ["reconnect"])

        sim = Sim(network_kwargs={
            "reconnect_result": Result.ACCEPTED, "reconnect_delay": None})
        sim.lose_join()
        sim.advance(20)
        self.assertEqual(sim.ctrl.phase, Phase.RECONNECT_WAIT)
        sim.recreate(opt_in=True)
        self.assertEqual(sim.ctrl.phase, Phase.MANUAL)
        self.assertEqual(sim.ctrl.last_outcome, "interrupted_recovery")
        self.assertEqual(sim.ctrl.cooldown_until, 620.0)
        sim.advance(1000)
        self.assertEqual(len(sim.calls()), 1)

    def test_recreation_during_radio_on_wait_reports_cycle_risk(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1,
            "associate_after_on_delay": None})
        sim.lose_join()
        sim.advance_to(23)
        self.assertEqual(sim.network.wifi_state, WifiState.ENABLED)
        self.assertEqual(sim.ctrl.phase, Phase.RADIO_ON_WAIT)
        sim.recreate(opt_in=True)
        self.assertEqual(sim.ctrl.phase, Phase.MANUAL)
        self.assertEqual(sim.ctrl.last_outcome, "interrupted_recovery")
        self.assertEqual(sim.ctrl.risks, {"app_death_during_radio_cycle"})
        sim.advance(1000)
        self.assertEqual(len(sim.calls()), 3)
        self.assertEqual(sim.network.wifi_state, WifiState.ENABLED)

    def test_recreation_during_cooldown_preserves_cooldown(self):
        sim = Sim()
        sim.lose_join()
        sim.network.schedule_state(5, associated=True)
        sim.advance(10)
        self.assertEqual(sim.ctrl.cooldown_until, 605.0)
        sim.recreate(opt_in=True)
        self.assertEqual(sim.ctrl.cooldown_until, 605.0)
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.last_outcome, "manual_cooldown")
        # Association must return and cooldown must expire before a new incident.
        sim.manual_reselect()
        sim.advance(700)  # now past 605, but association returned in manual
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        sim.lose_join()
        sim.advance(5)
        self.assertEqual(sim.ctrl.phase, Phase.GRACE)
        self.assertEqual(sim.calls(), [])

    def test_withdrawal_cancels_grace_and_reconnect_wait(self):
        sim = Sim()
        sim.lose_join()
        sim.advance(5)
        sim.ctrl.set_opt_in(False)
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.phase, Phase.OFF)
        self.assertTrue(sim.ctrl.last_outcome.startswith("cancelled_"))

        sim = Sim(network_kwargs={
            "reconnect_result": Result.ACCEPTED, "reconnect_delay": None})
        sim.lose_join()
        sim.advance(20)
        self.assertEqual(sim.ctrl.phase, Phase.RECONNECT_WAIT)
        sim.ctrl.set_opt_in(False)
        sim.advance(1000)
        self.assertEqual([c[1] for c in sim.calls()], ["reconnect"])
        self.assertEqual(sim.ctrl.phase, Phase.OFF)

    def test_stop_cancels_pending_attempt(self):
        sim = Sim()
        sim.lose_join()
        sim.advance(5)
        sim.ctrl.set_stopped(True)
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.phase, Phase.OFF)
        sim.ctrl.set_stopped(False)
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)

    def test_stop_during_radio_cycle_still_restores_radio_once(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1,
            "associate_after_on_delay": 2})
        sim.lose_join()
        sim.advance_to(20)
        self.assertEqual(sim.ctrl.phase, Phase.RADIO_OFF_WAIT)
        sim.ctrl.set_stopped(True)
        sim.advance(1000)
        self.assertEqual([(c[1], c[2]) for c in sim.calls()], [
            ("reconnect", None),
            ("set_wifi_enabled", False),
            ("set_wifi_enabled", True)])
        self.assertEqual(sim.network.wifi_state, WifiState.ENABLED)
        self.assertEqual(sim.ctrl.phase, Phase.OFF)
        self.assertTrue(sim.ctrl.stopped)
        sim.advance(1000)
        self.assertEqual(len(sim.calls()), 3)

    def test_withdrawal_during_radio_cycle_still_restores_radio_once(self):
        sim = Sim(Config(allow_radio_cycle=True), network_kwargs={
            "reconnect_result": Result.REFUSED,
            "off_result": Result.ACCEPTED, "off_delay": 1,
            "on_result": Result.ACCEPTED, "on_delay": 1,
            "associate_after_on_delay": 2})
        sim.lose_join()
        sim.advance_to(20)
        self.assertEqual(sim.ctrl.phase, Phase.RADIO_OFF_WAIT)
        sim.ctrl.set_opt_in(False)
        sim.advance(1000)
        self.assertEqual([(c[1], c[2]) for c in sim.calls()], [
            ("reconnect", None),
            ("set_wifi_enabled", False),
            ("set_wifi_enabled", True)])
        self.assertIn(sim.network.wifi_state, (WifiState.ENABLED,))
        self.assertEqual(sim.ctrl.phase, Phase.OFF)
        sim.advance(1000)
        self.assertEqual(len(sim.calls()), 3)

    def test_rapid_callbacks_and_flapping_stay_bounded(self):
        sim = Sim()
        sim.lose_join()
        sim.lose_join()
        sim.ctrl.on_link_lost(Cause.FAILED_JOIN)
        sim.advance(5)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.phase, Phase.GRACE)
        sim.manual_reselect()
        sim.lose_join()  # within cooldown after recovery
        sim.lose_join()
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.last_outcome, "manual_cooldown")

    def test_first_observation_while_disconnected_does_nothing(self):
        sim = Sim(network_kwargs={"associated": False})
        sim.advance(1000)
        self.assertEqual(sim.calls(), [])
        self.assertEqual(sim.ctrl.phase, Phase.IDLE)
        self.assertEqual(sim.ctrl.last_outcome, "none")

    def test_snapshot_contains_no_network_identifier(self):
        sim = Sim(network_kwargs={"associated": True,
                                  "saved_name": "private-home"})
        sim.lose_join()
        snap = sim.ctrl.snapshot()
        self.assertEqual(set(snap), {
            "phase", "cooldown_until", "last_outcome", "risks",
            "associated", "radio_cycles"})
        for key in ("ssid", "bssid", "netid", "network_id", "password"):
            self.assertNotIn(key, snap)
        self.assertNotIn("private-home", repr(snap))

    def test_config_and_clock_validation(self):
        with self.assertRaises(ValueError):
            Config(grace_seconds=-1)
        with self.assertRaises(ValueError):
            Config(grace_seconds=True)
        with self.assertRaises(ValueError):
            Config(allow_radio_cycle=1)
        clock = FakeClock(5)
        with self.assertRaises(ValueError):
            clock.advance(-1)
        with self.assertRaises(ValueError):
            clock.set(4)

    def test_manual_fallback_is_explicit_and_has_no_identifier(self):
        self.assertEqual(manual_fallback_action(28), WIFI_SETTINGS)
        self.assertEqual(manual_fallback_action(29), WIFI_PANEL)
        self.assertEqual(manual_fallback_action(35), WIFI_PANEL)
        self.assertEqual(manual_fallback_action(29, panel_available=False),
                         WIFI_SETTINGS)
        with self.assertRaises(ValueError):
            manual_fallback_action(27)
        with self.assertRaises(ValueError):
            manual_fallback_action(29, panel_available=1)
        for action in (WIFI_SETTINGS, WIFI_PANEL):
            self.assertNotIn("http", action)
            self.assertRegex(action, r"^android\.settings")

    def test_scenario_table_runs_and_meets_go_no_go_oracles(self):
        rows = {row["scenario"]: row for row in scenarios()}
        self.assertEqual(set(rows), {
            "default_off", "associated_through_noise",
            "android_retry_within_grace", "deliberate_disconnect",
            "unknown_intent", "user_disabled_wifi", "airplane_mode",
            "reconnect_accepted_then_associated", "reconnect_inconclusive",
            "radio_cycle_recovers_bounded", "auth_error_after_cycle",
            "manual_reselect_after_cycle", "unsupported_apis",
            "radio_refused", "radio_off_never_completes",
            "re_enable_refused", "re_enable_never_completes",
            "app_death_while_radio_off", "recreation_during_cooldown",
            "new_incident_after_cooldown", "opt_in_withdrawn_in_grace",
            "opt_in_withdrawn_during_radio_off",
        })
        self.assertEqual(rows["default_off"]["calls"], [])
        self.assertEqual(rows["associated_through_noise"]["calls"], [])
        self.assertEqual(rows["associated_through_noise"]["outcome"], "none")
        self.assertEqual(rows["reconnect_inconclusive"]["outcome"],
                         "manual_reconnect_inconclusive")
        self.assertEqual(rows["radio_refused"]["outcome"],
                         "manual_radio_refused")
        self.assertEqual(rows["radio_refused"]["calls"], [
            (20.0, "reconnect", None, "refused"),
            (20.0, "set_wifi_enabled", False, "refused")])
        self.assertEqual(rows["deliberate_disconnect"]["calls"], [])
        self.assertEqual(rows["unknown_intent"]["calls"], [])
        self.assertEqual(rows["user_disabled_wifi"]["calls"], [])
        self.assertEqual(rows["airplane_mode"]["calls"], [])
        self.assertEqual(rows["android_retry_within_grace"]["calls"], [])
        self.assertEqual(rows["auth_error_after_cycle"]["risks"],
                         "auth_error_after_cycle")
        self.assertEqual(rows["manual_reselect_after_cycle"]["calls"],
                         rows["auth_error_after_cycle"]["calls"])
        self.assertEqual(rows["unsupported_apis"]["calls"], [
            (20.0, "reconnect", None, "unsupported"),
            (20.0, "set_wifi_enabled", False, "unsupported")])
        self.assertIn("wifi_left_off",
                      rows["app_death_while_radio_off"]["risks"])
        self.assertIn("failed_to_reenable",
                      rows["re_enable_refused"]["risks"])
        self.assertEqual(rows["recreation_during_cooldown"]["calls"], [])
        self.assertEqual(rows["opt_in_withdrawn_in_grace"]["calls"], [])
        self.assertEqual(rows["opt_in_withdrawn_during_radio_off"]["outcome"],
                         "recovered_after_radio_cycle")


if __name__ == "__main__":
    unittest.main()
