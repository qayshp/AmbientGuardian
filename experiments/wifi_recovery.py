"""SPIKE-11 offline simulation of an opt-in Wi-Fi recovery state machine.

Invented Wi-Fi and clock inputs only. No Android API, radio, network or file is
contacted. A successful API return is recorded as "accepted", never as proof
that a saved network recovered. Run `python -m experiments.wifi_recovery`.
"""
from dataclasses import dataclass, field
from enum import Enum
import heapq


class WifiState(Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    ENABLING = "enabling"
    DISABLING = "disabling"
    UNKNOWN = "unknown"


class Result(Enum):
    ACCEPTED = "accepted"
    REFUSED = "refused"
    UNSUPPORTED = "unsupported"


class Cause(Enum):
    FAILED_JOIN = "failed_join"
    DELIBERATE = "deliberate"
    UNKNOWN = "unknown"


class Phase(Enum):
    OFF = "off"
    IDLE = "idle"
    GRACE = "grace"
    RECONNECT_WAIT = "reconnect_wait"
    RADIO_OFF_WAIT = "radio_off_wait"
    RADIO_ON_WAIT = "radio_on_wait"
    MANUAL = "manual"


WIFI_SETTINGS = "android.settings.WIFI_SETTINGS"
WIFI_PANEL = "android.settings.panel.action.WIFI"
NON_LINK_CONDITIONS = frozenset((
    "vpn", "internet", "hub", "camera_fresh", "operator_active"))


def manual_fallback_action(api_level, panel_available=True):
    """Return the settings action for an explicit caregiver tap.

    The caller supplies api_level (integer >= 28) and whether the device
    exposes the panel. Invalid input raises ValueError; a supported call
    always returns a settings action. No password, scan, saved-network
    identifier, background start or retry is modelled here. A missing
    activity must be handled by the caller.
    """
    if type(api_level) is not int or api_level < 28:
        raise ValueError("api_level must be an integer >= 28")
    if type(panel_available) is not bool:
        raise ValueError("panel_available must be bool")
    if api_level >= 29 and panel_available:
        return WIFI_PANEL
    return WIFI_SETTINGS


@dataclass(frozen=True)
class Config:
    """Bounded policy. Radio cycling is off unless the experiment enables it."""
    grace_seconds: float = 20.0
    reconnect_wait_seconds: float = 15.0
    radio_off_wait_seconds: float = 8.0
    radio_on_wait_seconds: float = 30.0
    cooldown_seconds: float = 600.0
    allow_reconnect: bool = True
    allow_radio_cycle: bool = False

    def __post_init__(self):
        for name in ("grace_seconds", "reconnect_wait_seconds",
                     "radio_off_wait_seconds", "radio_on_wait_seconds",
                     "cooldown_seconds"):
            value = getattr(self, name)
            if type(value) not in (int, float) or value < 0:
                raise ValueError(f"{name} must be a non-negative number")
        if type(self.allow_reconnect) is not bool or type(self.allow_radio_cycle) is not bool:
            raise ValueError("capability flags must be bool")


# Hard per-incident caps. Configuration cannot raise these.
MAX_RECONNECT_ATTEMPTS = 1
MAX_RADIO_CYCLES = 1


@dataclass(frozen=True)
class Event:
    t: float
    kind: str
    detail: object = None


class FakeClock:
    def __init__(self, start=0.0):
        self.now = float(start)

    def advance(self, seconds):
        if seconds < 0:
            raise ValueError("time cannot move backwards")
        self.now += float(seconds)

    def set(self, at):
        if at < self.now:
            raise ValueError("time cannot move backwards")
        self.now = float(at)


class FakeNetwork:
    """Scripted stand-in for Android Wi-Fi operations and link state.

    `reconnect_delay` schedules association only when reconnect is accepted.
    `associate_after_on_delay=None` makes an accepted radio cycle leave Wi-Fi
    enabled with no association (the authentication-error case).
    `off_never_completes` and `on_never_completes` simulate an accepted call
    whose state transition never arrives within the bounded wait.
    `saved_name` is a fictitious label kept only for the no-identifier check;
    the policy never reads it. `signals` holds non-Wi-Fi conditions (VPN,
    internet, hub, camera, operator) that the policy must ignore.
    """
    def __init__(self, clock, *, wifi_state=WifiState.ENABLED, associated=False,
                 airplane_mode=False, reconnect_result=Result.UNSUPPORTED,
                 reconnect_delay=None, off_result=Result.UNSUPPORTED, off_delay=1.0,
                 off_never_completes=False, on_result=Result.UNSUPPORTED,
                 on_delay=1.0, on_never_completes=False,
                 associate_after_on_delay=None, saved_name=None):
        self.clock = clock
        self.wifi_state = wifi_state
        self.associated = associated
        self.airplane_mode = airplane_mode
        self.saved_name = saved_name
        self.signals = {"vpn": False, "internet": True, "hub": True,
                        "camera_fresh": True, "operator_active": False}
        self.reconnect_result = reconnect_result
        self.reconnect_delay = reconnect_delay
        self.off_result = off_result
        self.off_delay = off_delay
        self.off_never_completes = off_never_completes
        self.on_result = on_result
        self.on_delay = on_delay
        self.on_never_completes = on_never_completes
        self.associate_after_on_delay = associate_after_on_delay
        self.calls = []
        self.manual_reselects = []
        self._queue = []
        self._seq = 0

    def _schedule(self, at, **changes):
        self._seq += 1
        heapq.heappush(self._queue, (float(at), self._seq, changes))

    def schedule_state(self, at, **changes):
        self._schedule(at, **changes)

    def next_event_time(self):
        return self._queue[0][0] if self._queue else None

    def advance_to(self, at):
        changed = []
        while self._queue and self._queue[0][0] <= at:
            when, _, changes = heapq.heappop(self._queue)
            for key, value in changes.items():
                setattr(self, key, value)
                if key == "wifi_state" and value is WifiState.DISABLED:
                    self.associated = False
            changed.append((when, changes))
        return changed

    def reconnect(self):
        self.calls.append((self.clock.now, "reconnect", None, self.reconnect_result))
        if self.reconnect_result is Result.ACCEPTED and self.reconnect_delay is not None:
            self._schedule(self.clock.now + self.reconnect_delay, associated=True)
        return self.reconnect_result

    def set_wifi_enabled(self, enabled):
        result = self.on_result if enabled else self.off_result
        self.calls.append((self.clock.now, "set_wifi_enabled", enabled, result))
        if result is not Result.ACCEPTED:
            return result
        if enabled:
            if not self.on_never_completes:
                self._schedule(self.clock.now + self.on_delay, wifi_state=WifiState.ENABLED)
                if self.associate_after_on_delay is not None:
                    self._schedule(self.clock.now + self.on_delay
                                   + self.associate_after_on_delay, associated=True)
        elif not self.off_never_completes:
            self._schedule(self.clock.now + self.off_delay, wifi_state=WifiState.DISABLED)
        return result

    def manual_reselect(self, delay=0.0):
        """Simulate a person tapping the saved network in system settings."""
        self.manual_reselects.append(self.clock.now)
        self._schedule(self.clock.now + delay, associated=True)


class WifiRecovery:
    """Opt-in, bounded recovery policy. Passive observation, no identifiers.

    The only incident trigger is `on_link_lost(Cause.FAILED_JOIN)`. Because a
    normal app cannot establish that intent on Android, callers in production
    would have to supply evidence that public APIs do not currently expose.
    """
    def __init__(self, config, network, clock, *, opt_in=False, stopped=False,
                 snapshot=None):
        if type(config) is not Config:
            raise ValueError("config must be Config")
        if type(opt_in) is not bool or type(stopped) is not bool:
            raise ValueError("opt_in and stopped must be bool")
        self.config = config
        self.network = network
        self.clock = clock
        self.opt_in = opt_in
        self.stopped = stopped
        self.events = []
        self.phase = Phase.IDLE if (opt_in and not stopped) else Phase.OFF
        self.deadline = None
        self.cooldown_until = None
        self.last_outcome = "none"
        self.risks = set()
        self.conditions = {}
        self._reconnect_attempts = 0
        self._radio_cycles = 0
        self._radio_on_requested = False
        self._withdrawn = False
        self._associated = network.associated
        if snapshot is not None:
            self._restore(snapshot)

    def _record(self, kind, detail=None):
        self.events.append(Event(self.clock.now, kind, detail))

    def _inactive_phase(self):
        return Phase.IDLE if (self.opt_in and not self.stopped) else Phase.OFF

    def next_deadline(self):
        return self.deadline if self.phase in (
            Phase.GRACE, Phase.RECONNECT_WAIT,
            Phase.RADIO_OFF_WAIT, Phase.RADIO_ON_WAIT) else None

    def _set_terminal(self, phase, outcome, *, risks=()):
        self.deadline = None
        self.last_outcome = outcome
        self.risks.update(risks)
        if self._withdrawn:
            self.phase = self._inactive_phase()
            self._withdrawn = False
        else:
            self.phase = phase

    def _manual(self, outcome, *, risks=()):
        self._record("manual", outcome)
        self.cooldown_until = self.clock.now + self.config.cooldown_seconds
        self._set_terminal(Phase.MANUAL, outcome, risks=risks)

    def observe_conditions(self, **conditions):
        """Record non-link conditions. They never start or change recovery."""
        unknown = set(conditions) - NON_LINK_CONDITIONS
        if unknown:
            raise ValueError(f"unknown condition: {sorted(unknown)}")
        self.conditions.update(conditions)
        self._record("conditions_observed",
                     tuple(sorted(conditions.items())))

    def set_opt_in(self, on):
        if type(on) is not bool:
            raise ValueError("opt_in must be bool")
        if on:
            self.opt_in = True
            if not self.stopped and self.phase is Phase.OFF:
                self.phase = Phase.IDLE
            return
        self.opt_in = False
        self._withdraw("opt_in_withdrawn")

    def set_stopped(self, stopped):
        if type(stopped) is not bool:
            raise ValueError("stopped must be bool")
        if stopped:
            self.stopped = True
            self._withdraw("stopped")
            return
        self.stopped = False
        if self.opt_in and self.phase is Phase.OFF:
            self.phase = Phase.IDLE

    def _withdraw(self, reason):
        if self.phase in (Phase.GRACE, Phase.RECONNECT_WAIT):
            self._record("cancelled", reason)
            self.deadline = None
            self.last_outcome = "cancelled_" + reason
            self.cooldown_until = self.clock.now + self.config.cooldown_seconds
            self.phase = self._inactive_phase()
        elif self.phase in (Phase.RADIO_OFF_WAIT, Phase.RADIO_ON_WAIT):
            # Never abandon an in-flight off/on cycle with the radio possibly off.
            self._withdrawn = True
            self._record("withdrawal_deferred_for_radio_restore", reason)
        elif self.phase is not Phase.OFF:
            self.phase = self._inactive_phase()
            self._record("withdrawn", reason)

    def on_link_lost(self, cause, *, airplane_mode=None, wifi_state=None):
        if not isinstance(cause, Cause):
            raise ValueError("cause must be Cause")
        if airplane_mode is not None:
            self.network.airplane_mode = bool(airplane_mode)
        if wifi_state is not None:
            if not isinstance(wifi_state, WifiState):
                raise ValueError("wifi_state must be WifiState")
            self.network.wifi_state = wifi_state
        self.network.associated = False
        self._associated = False
        if not self.opt_in or self.stopped:
            self.phase = Phase.OFF
            self.last_outcome = "ignored_opt_out"
            self._record("ignored", "opt_out")
            return
        if self.phase is not Phase.IDLE:
            self._record("ignored", self.phase.value)
            if self.phase is not Phase.MANUAL:
                self.last_outcome = "ignored_duplicate_loss"
            return
        if self.cooldown_until is not None and self.clock.now < self.cooldown_until:
            self.last_outcome = "manual_cooldown"
            self._record("suppressed", "cooldown")
            self.phase = Phase.MANUAL
            self.deadline = None
            return
        if cause is not Cause.FAILED_JOIN:
            self._manual("manual_" + cause.value)
            return
        if self.network.airplane_mode:
            self._manual("manual_airplane_mode")
            return
        if self.network.wifi_state is not WifiState.ENABLED:
            self._manual("manual_wifi_not_enabled")
            return
        self._reconnect_attempts = 0
        self._radio_cycles = 0
        self._radio_on_requested = False
        self._withdrawn = False
        self.last_outcome = "pending"
        self.phase = Phase.GRACE
        self.deadline = self.clock.now + self.config.grace_seconds
        self._record("incident_started", "grace")

    def _association_returned(self):
        now = self.clock.now
        if self.phase is Phase.GRACE:
            outcome = "recovered_without_action"
            event = "association_returned_during_grace"
        elif self.phase is Phase.RECONNECT_WAIT:
            outcome = "recovered_after_reconnect"
            # Observed order only. This does not establish the cause.
            event = "association_returned_after_reconnect_sequence"
        elif self.phase is Phase.RADIO_ON_WAIT:
            outcome = "recovered_after_radio_cycle"
            event = "association_returned_after_radio_cycle_sequence"
        else:
            return
        self._record(event)
        self.cooldown_until = now + self.config.cooldown_seconds
        self.deadline = None
        self.last_outcome = outcome
        self._withdrawn = False
        self.phase = self._inactive_phase()

    def _try_radio_or_manual(self, reconnect_outcome):
        if (self.config.allow_radio_cycle
                and self._radio_cycles < MAX_RADIO_CYCLES):
            self._radio_cycles += 1
            self._record("radio_cycle_requested")
            result = self.network.set_wifi_enabled(False)
            self._record("radio_disable", result.value)
            if result is Result.ACCEPTED:
                self.phase = Phase.RADIO_OFF_WAIT
                self.deadline = self.clock.now + self.config.radio_off_wait_seconds
                return
            self._manual("manual_radio_" + result.value)
            return
        self._manual(reconnect_outcome)

    def tick(self):
        now = self.clock.now
        active_opt_in = self.opt_in and not self.stopped
        if not active_opt_in and self.phase in (Phase.GRACE, Phase.RECONNECT_WAIT):
            self._withdraw("stopped" if self.stopped else "opt_in_withdrawn")
            return
        if not active_opt_in and self.phase not in (Phase.RADIO_OFF_WAIT,
                                                    Phase.RADIO_ON_WAIT):
            return
        if self.network.associated:
            if self.phase in (Phase.GRACE, Phase.RECONNECT_WAIT, Phase.RADIO_ON_WAIT):
                self._associated = True
                self._association_returned()
                return
            if self.phase is Phase.MANUAL:
                self._record("association_restored_in_manual")
                self.phase = Phase.IDLE
                self.deadline = None
                self._associated = True
                return
            self._associated = True
            return
        if self.phase is Phase.GRACE and now >= self.deadline:
            self._record("grace_expired")
            if (self.config.allow_reconnect
                    and self._reconnect_attempts < MAX_RECONNECT_ATTEMPTS):
                self._reconnect_attempts += 1
                self._record("reconnect_requested")
                result = self.network.reconnect()
                self._record("reconnect_result", result.value)
                if result is Result.ACCEPTED:
                    self.phase = Phase.RECONNECT_WAIT
                    self.deadline = now + self.config.reconnect_wait_seconds
                    return
                self._try_radio_or_manual("manual_reconnect_" + result.value)
                return
            outcome = ("manual_reconnect_unsupported"
                       if not self.config.allow_reconnect
                       else "manual_reconnect_inconclusive")
            self._try_radio_or_manual(outcome)
            return
        if self.phase is Phase.RECONNECT_WAIT and now >= self.deadline:
            self._record("reconnect_wait_expired", "inconclusive")
            self._try_radio_or_manual("manual_reconnect_inconclusive")
            return
        if self.phase is Phase.RADIO_OFF_WAIT:
            if self.network.wifi_state is WifiState.DISABLED:
                if not self._radio_on_requested:
                    self._radio_on_requested = True
                    self._record("radio_enable_requested")
                    result = self.network.set_wifi_enabled(True)
                    self._record("radio_enable", result.value)
                    if result is not Result.ACCEPTED:
                        self._manual("failed_to_reenable",
                                     risks=("failed_to_reenable", "wifi_left_off",
                                            "remote_path_lost"))
                        return
                    self.phase = Phase.RADIO_ON_WAIT
                    self.deadline = now + self.config.radio_on_wait_seconds
                return
            if now >= self.deadline:
                self._record("radio_off_wait_expired", self.network.wifi_state.value)
                self._manual("manual_radio_off_timeout")
            return
        if self.phase is Phase.RADIO_ON_WAIT and now >= self.deadline:
            if self.network.wifi_state is WifiState.ENABLED:
                self._manual("association_not_restored_after_cycle",
                             risks=("auth_error_after_cycle",))
            else:
                self._manual("failed_to_reenable",
                             risks=("failed_to_reenable", "wifi_left_off",
                                    "remote_path_lost"))

    def snapshot(self):
        """Persist only non-identifier state for process recreation."""
        return {
            "phase": self.phase.value,
            "cooldown_until": self.cooldown_until,
            "last_outcome": self.last_outcome,
            "risks": frozenset(self.risks),
            "associated": self._associated,
            "radio_cycles": self._radio_cycles,
        }

    def _restore(self, snapshot):
        if not isinstance(snapshot, dict):
            raise ValueError("snapshot must be a dict")
        self.cooldown_until = snapshot.get("cooldown_until")
        self.risks.update(snapshot.get("risks", ()))
        old = Phase(snapshot["phase"])
        self.last_outcome = snapshot.get("last_outcome", "none")
        self._associated = bool(snapshot.get("associated", self.network.associated))
        self._radio_cycles = snapshot.get("radio_cycles", 0)
        if old in (Phase.GRACE, Phase.RECONNECT_WAIT, Phase.RADIO_OFF_WAIT,
                   Phase.RADIO_ON_WAIT):
            radio = old in (Phase.RADIO_OFF_WAIT, Phase.RADIO_ON_WAIT) \
                or self._radio_cycles > 0
            self._record("recreated_during_" + old.value)
            self.phase = Phase.MANUAL
            self.deadline = None
            self.last_outcome = "interrupted_recovery"
            # Restart cooldown from recreation; never shorten a saved one.
            floor = self.clock.now + self.config.cooldown_seconds
            if self.cooldown_until is None or self.cooldown_until < floor:
                self.cooldown_until = floor
            if radio:
                left_off = (old is Phase.RADIO_OFF_WAIT
                            or self.network.wifi_state is not WifiState.ENABLED)
                if left_off:
                    self.risks.update(("app_death_while_radio_off",
                                       "wifi_left_off", "remote_path_lost"))
                else:
                    self.risks.add("app_death_during_radio_cycle")
        elif old is Phase.MANUAL:
            self.phase = Phase.MANUAL
        else:
            self.phase = Phase.IDLE if (self.opt_in and not self.stopped) else Phase.OFF


class Sim:
    """Disposable scenario driver joining a fake clock and fake network."""
    def __init__(self, config=None, *, network_kwargs=None, opt_in=True):
        self.clock = FakeClock()
        self.network = FakeNetwork(self.clock, **(network_kwargs or {}))
        self.ctrl = WifiRecovery(config or Config(), self.network, self.clock,
                                 opt_in=opt_in)

    def lose_join(self, cause=Cause.FAILED_JOIN, *, airplane_mode=None,
                  wifi_state=None):
        self.ctrl.on_link_lost(cause, airplane_mode=airplane_mode,
                               wifi_state=wifi_state)

    def advance(self, seconds):
        return self.advance_to(self.clock.now + seconds)

    def advance_to(self, target):
        for _ in range(10000):
            candidates = [float(target)]
            deadline = self.ctrl.next_deadline()
            if deadline is not None:
                candidates.append(deadline)
            nxt = self.network.next_event_time()
            if nxt is not None:
                candidates.append(nxt)
            at = min(candidates)
            if at > self.clock.now:
                self.clock.set(at)
            self.network.advance_to(self.clock.now)
            self.ctrl.tick()
            if self.clock.now >= target:
                return self
        raise RuntimeError("simulation did not settle")

    def manual_reselect(self, delay=0.0):
        self.network.manual_reselect(delay)
        return self.advance(delay)

    def signal(self, **changes):
        """Report a non-Wi-Fi condition while the link stays associated."""
        unknown = set(changes) - set(self.network.signals)
        if unknown:
            raise ValueError(f"unknown signal: {sorted(unknown)}")
        self.network.signals.update(changes)
        self.ctrl.observe_conditions(**changes)
        return self.advance(1)

    def lose_process(self, seconds):
        """Advance the clock and fake network while the controller is dead."""
        if seconds < 0:
            raise ValueError("time cannot move backwards")
        self.clock.set(self.clock.now + seconds)
        self.network.advance_to(self.clock.now)

    def recreate(self, *, opt_in=True, stopped=False):
        snap = self.ctrl.snapshot()
        self.ctrl = WifiRecovery(self.ctrl.config, self.network, self.clock,
                                 opt_in=opt_in, stopped=stopped, snapshot=snap)
        return self.ctrl

    def calls(self):
        return [(round(t, 3), action, value, result.value)
                for t, action, value, result in self.network.calls]


def _row(name, sim):
    return {
        "scenario": name,
        "outcome": sim.ctrl.last_outcome,
        "risks": ",".join(sorted(sim.ctrl.risks)) or "-",
        "calls": sim.calls(),
    }


def scenarios():
    """Run the named cases shown in the investigation report."""
    rows = []

    sim = Sim(opt_in=False)
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("default_off", sim))

    sim = Sim(network_kwargs={"associated": True})
    for changes in ({"vpn": True}, {"internet": False}, {"hub": False},
                    {"camera_fresh": False}, {"operator_active": True},
                    {"vpn": False, "internet": True, "hub": True,
                     "camera_fresh": True, "operator_active": False}):
        sim.signal(**changes)
    sim.advance(100)
    assert sim.network.associated
    rows.append(_row("associated_through_noise", sim))

    sim = Sim()
    sim.lose_join()
    sim.network.schedule_state(5, associated=True)
    sim.advance(100)
    rows.append(_row("android_retry_within_grace", sim))

    sim = Sim()
    sim.lose_join(Cause.DELIBERATE)
    sim.advance(100)
    rows.append(_row("deliberate_disconnect", sim))

    sim = Sim()
    sim.lose_join(Cause.UNKNOWN)
    sim.advance(100)
    rows.append(_row("unknown_intent", sim))

    sim = Sim()
    sim.lose_join(wifi_state=WifiState.DISABLED)
    sim.advance(100)
    rows.append(_row("user_disabled_wifi", sim))

    sim = Sim()
    sim.lose_join(airplane_mode=True)
    sim.advance(100)
    rows.append(_row("airplane_mode", sim))

    sim = Sim(network_kwargs={
        "reconnect_result": Result.ACCEPTED, "reconnect_delay": 5})
    sim.lose_join()
    sim.advance(100)
    rows.append(_row("reconnect_accepted_then_associated", sim))

    sim = Sim(network_kwargs={
        "reconnect_result": Result.ACCEPTED, "reconnect_delay": None})
    sim.lose_join()
    sim.advance(200)
    rows.append(_row("reconnect_inconclusive", sim))

    cfg = Config(allow_radio_cycle=True)
    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.ACCEPTED, "on_delay": 1,
        "associate_after_on_delay": 3})
    sim.lose_join()
    sim.advance(200)
    rows.append(_row("radio_cycle_recovers_bounded", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.ACCEPTED, "reconnect_delay": None,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.ACCEPTED, "on_delay": 1,
        "associate_after_on_delay": None})
    sim.lose_join()
    sim.advance(200)
    before = len(sim.calls())
    sim.advance(1000)
    assert len(sim.calls()) == before
    rows.append(_row("auth_error_after_cycle", sim))

    sim.manual_reselect(delay=2)
    rows.append(_row("manual_reselect_after_cycle", sim))
    before = len(sim.calls())
    sim.advance(1000)
    assert len(sim.calls()) == before

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.UNSUPPORTED,
        "off_result": Result.UNSUPPORTED})
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("unsupported_apis", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.REFUSED})
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("radio_refused", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_never_completes": True})
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("radio_off_never_completes", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.REFUSED})
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("re_enable_refused", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.ACCEPTED, "on_never_completes": True})
    sim.lose_join()
    sim.advance(1000)
    rows.append(_row("re_enable_never_completes", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.ACCEPTED, "on_delay": 1})
    sim.lose_join()
    sim.advance_to(20)
    snapshot_calls = len(sim.calls())
    assert snapshot_calls == 2  # reconnect + radio off request
    sim.lose_process(1)
    assert sim.network.wifi_state is WifiState.DISABLED
    sim.recreate(opt_in=True)
    sim.advance(1000)
    rows.append(_row("app_death_while_radio_off", sim))

    sim = Sim()
    sim.lose_join()
    sim.network.schedule_state(5, associated=True)
    sim.advance(10)
    sim.recreate(opt_in=True)
    sim.lose_join()
    sim.advance(100)
    rows.append(_row("recreation_during_cooldown", sim))
    sim.advance(700)
    sim.network.schedule_state(800, associated=True)
    sim.advance(120)
    sim.lose_join()
    sim.advance(100)
    # Cooldown has expired, so a fresh incident reaches one bounded reconnect.
    assert sim.ctrl.last_outcome == "manual_reconnect_unsupported"
    rows.append(_row("new_incident_after_cooldown", sim))

    sim = Sim()
    sim.lose_join()
    sim.advance(5)
    sim.ctrl.set_opt_in(False)
    sim.advance(1000)
    rows.append(_row("opt_in_withdrawn_in_grace", sim))

    sim = Sim(cfg, network_kwargs={
        "reconnect_result": Result.REFUSED,
        "off_result": Result.ACCEPTED, "off_delay": 1,
        "on_result": Result.ACCEPTED, "on_delay": 1,
        "associate_after_on_delay": 2})
    sim.lose_join()
    sim.advance_to(20)
    sim.ctrl.set_opt_in(False)
    sim.advance(1000)
    rows.append(_row("opt_in_withdrawn_during_radio_off", sim))
    return rows


def main():
    rows = scenarios()
    for row in rows:
        print(f"{row['scenario']}: outcome={row['outcome']} "
              f"risks={row['risks']} calls={row['calls']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
