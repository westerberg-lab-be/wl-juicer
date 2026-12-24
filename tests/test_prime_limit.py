"""Step 9u: the limit on PRIME and PURGE (the owner's "Yes, with a generous limit", 2026-12-24).

The rule on its own at the full figure; then on the placed netlist's logic with the encoder, the stall trip
and the index park (tests/test_witness_logic.Bench), closed through the real supervisor_tick, the limit made
small so that a run is short. The cut takes the motor's current and not STEP: a cut step does not turn the
rotor here.
"""
import ctypes
import random

import pytest

from tests.ccore import PressC, load_core
from tests.limit_bench import BUILD, VREFINT_CAL, about_to_arm, raw
from tests.policy_vectors import scenario_vector
from tests.supervisor_board import SCENARIOS
from tests.test_witness_logic import ALIGNED_ON, COUNTS_PER_STEP, NSUB, Bench, build_graph
from wl_xreward import supervisor as S
from wl_xreward.status_link import parse_status_line, why_text

STEP_MS = 1000 / 675
UL_PER_STEP = 50 / 200
LONGEST_FILL_UL = 10_000        # spec section 12: 5-10 mL of session prime
SMALL = 400                     # steps: the limit of the netlist runs


# ------------------------------------------------------------------------------- the figure

def test_the_limit_is_twice_the_longest_normal_fill():
    assert S.PRESS_LIMIT_STEPS * UL_PER_STEP == 20_250 == 2.025 * LONGEST_FILL_UL
    assert S.PRESS_LIMIT_STEPS / 675 == 120.0
    assert S.PRESS_LIMIT_STEPS <= S.KEPT_STEPS_MASK


def press(steps, late=None, now=0, p=None):
    """The rule over one press of `steps`, the gate closed, ticks of 1 ms (or `late`(now) more)."""
    p, sent, start = p or S.PressLimit.at_power_up(now), 0, now
    while sent < steps:
        now += 1 + (late(now) if late else 0)
        due = min(steps, int((now - start) / STEP_MS))
        p, sent = S.press_limit_step(p, False, due - sent, now & S.MS_CLOCK_MASK), due
    return p, now


@pytest.mark.parametrize("start", [0, 2**32 - 30_000], ids=["", "across the clock's wrap"])
@pytest.mark.parametrize("late", [None, lambda now: 44 if now % 300 < 2 else 0], ids=["on time", "late"])
def test_the_longest_normal_fill_and_a_worn_tubes_are_never_cut(start, late):
    for ul in (LONGEST_FILL_UL, LONGEST_FILL_UL / 0.8, 18_000):       # and three volumes of a 3 m line
        p, _ = press(int(ul / UL_PER_STEP) + 255, late, start)
        assert not p.over, ul


def test_it_is_over_at_the_limit_and_not_a_step_before():
    assert not press(S.PRESS_LIMIT_STEPS - 1)[0].over
    assert press(S.PRESS_LIMIT_STEPS)[0].over


def test_a_let_go_starts_the_count_again_and_a_shorter_pause_does_not():
    for quiet, again in ((S.PRESS_LET_GO_MS - 2, True), (S.PRESS_LET_GO_MS, False)):   # press() waits one more
        p, now = press(S.PRESS_LIMIT_STEPS - 10)
        for _ in range(quiet):
            now += 1
            p = S.press_limit_step(p, False, 0, now)
        assert (p.steps > 0) is again
        assert press(20, now=now, p=p)[0].over is again


def test_doses_never_count():
    p, now = S.PressLimit.at_power_up(0), 0
    for _ in range(200_000):
        now += 1
        p = S.press_limit_step(p, True, 1, now)
    assert p == S.PressLimit(0, now, False)


@pytest.mark.parametrize("seed", range(6))
def test_the_c_rule_is_the_pythons(seed):
    core, rng = load_core(), random.Random(seed)
    c, now = PressC(), 2**32 - 9000
    steps0, over0 = rng.choice(((0, False), (70_000, False), (81_000, True)))
    p = S.PressLimit.at_power_up(now, steps0, over0)
    core.wlj_press_at_power_up(ctypes.byref(c), now, steps0, over0)
    overs = 0
    for _ in range(40_000):
        now = (now + rng.choice((1,) * 60 + (2, 44, 99, 100, 101))) & S.MS_CLOCK_MASK
        new = rng.choice((0, 0, 1, 1, 1, 30)) if rng.random() < 0.995 else rng.choice((900, 65_535))
        gate = rng.random() < 0.1
        p = S.press_limit_step(p, gate, new, now)
        core.wlj_press_step(ctypes.byref(c), gate, new, now)
        assert (c.steps, c.last_ms, c.over) == (p.steps, p.last_ms, p.over)
        overs += p.over
    assert overs


@pytest.mark.parametrize("kept, press_, latched", [
    (0, (0, False), False), (S.KEPT_LIMIT, (0, False), True), (S.KEPT_PRESS | 81_000, (81_000, True), False),
    (54_321, (54_321, False), False), (S.KEPT_LIMIT | 12, (12, False), True)])
def test_the_kept_word_comes_back_as_it_went(kept, press_, latched):
    s = S.SupervisorState.at_power_up(7, 0, VREFINT_CAL, kept)
    assert (s.press.steps, s.press.over, s.limit.latched, s.press.last_ms) == (*press_, latched, 7)
    assert S.kept_word(s.limit, s.press) == kept


# ------------------------------------------------------------------------------- the netlist

@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(S, "PRESS_LIMIT_STEPS", SMALL)


class Panel:
    """The box armed, parked on the index; the buttons are pressed and let go, and the MCU ticks."""

    def __init__(self, graph, **kw):
        self.b = Bench(graph, ALIGNED_ON, **kw)
        self.s, self.now = about_to_arm(200)
        self.count, self.t, self.cut, self.out = 0, 0.0, False, None
        self.lines, self.cut_at, self.turned = [], [], 0.0
        self.pumped = 0
        self.idle(5)
        assert self.out.arm_sw_mcu == 1

    def _tick(self):
        self.s, self.out = S.supervisor_tick(
            self.s, raw(200, int(self.b.sim.net["ARM_GATE_X"]), self.count), self.now, BUILD)
        if self.out.motor_cut_mcu != self.cut:
            self.cut = bool(self.out.motor_cut_mcu)
            self.cut_at.append((self.cut, self.count))
        self.b.sim.tick(ARM_SW=bool(self.out.arm_sw_mcu))
        if self.out.report is not None:
            self.lines.append(why_text(parse_status_line(self.out.report).why))
        self.now += 1

    def step(self):
        """One period of the step clock, and the MCU's ticks in it."""
        b = self.b
        on = bool(b.sim.net["PRIME_OR_PURGE_OR_PARK"])
        turn = b.direction * COUNTS_PER_STEP if on and not self.cut else 0.0
        self.count += on
        self.pumped += on and not self.cut
        self.turned += abs(turn)
        for k in range(NSUB):
            b._sub(k < NSUB // 2, on, False, b.commanded + turn / NSUB)
        self.t += STEP_MS
        while self.t >= 1:
            self.t -= 1
            self._tick()
        return on

    def idle(self, steps):
        return sum(self.step() for _ in range(steps))

    def hold(self, name, steps):
        setattr(self.b, name + "_raw", False)
        self.b.sim.tick(PRIME_RAW=self.b.prime_raw, PURGE_RAW=self.b.purge_raw)
        return self.idle(steps)

    def let_go(self, steps=0):
        self.b.prime_raw = self.b.purge_raw = True
        self.b.sim.tick(PRIME_RAW=True, PURGE_RAW=True)
        return self.idle(steps)

    def reset(self, kept=None):
        """The MCU resets; Q203 is driven again from the kept word (safe.c)."""
        kept = self.out.kept if kept is None else kept
        self.s, self.count = S.SupervisorState.at_power_up(self.now, 0, VREFINT_CAL, kept), 0
        self.cut = bool(kept & (S.KEPT_LIMIT | S.KEPT_PRESS))


@pytest.mark.parametrize("button", ["prime", "purge"])
def test_a_press_too_long_is_cut_and_let_go_and_the_next_one_parks(graph, small, button):
    p = Panel(graph)
    p.hold(button, SMALL + 900)
    assert p.cut and p.cut_at == [(True, SMALL)] and SMALL <= p.pumped <= SMALL + 1
    assert p.s.press.over and "prime" in p.lines[-1] and not p.s.limit.latched

    stopped = p.pumped
    park = p.let_go(255)
    assert park <= 255 and not p.b.sim.net["PARK"]                      # the stall trip ended the park
    p.idle(int(S.PRESS_LET_GO_MS / STEP_MS) + 3)
    assert not p.cut and not p.s.press.over and p.pumped == stopped
    p.idle(700)
    assert p.pumped == stopped and not p.b.sim.net["ARM_GATE_X"] and p.lines[-1] in ("gate", "stall")
    assert not p.out.arm_sw_mcu

    # A press starts it again: it pumps, and its park ends on the index with the gate open.
    p.hold("prime", 150)
    assert p.pumped == stopped + 150
    parked = p.let_go(260)
    assert 0 < parked <= 200 and p.b.sim.net["ARM_GATE_X"] and p.b.sim.net["STALL_N"]
    p.idle(80)
    assert not p.s.press.over and p.s.press.steps == 0
    p.b.sim.tick(ARM_SW=True)
    fresh = Bench(graph, ALIGNED_ON)
    assert p.b.dose(1) == pytest.approx(fresh.dose(1))


@pytest.mark.parametrize("button", ["prime", "purge"])
def test_negative_control_without_the_limit_it_pumps_on(graph, monkeypatch, button):
    monkeypatch.setattr(S, "PRESS_LIMIT_STEPS", 10**6)
    p = Panel(graph)
    p.hold(button, SMALL + 900)
    assert p.pumped == SMALL + 900 and not p.cut_at


def test_a_shorter_press_is_never_cut(graph, small):
    p = Panel(graph)
    for _ in range(3):                                                  # each starts from 0
        p.hold("prime", SMALL - 210)
        p.let_go(300)
        assert p.b.sim.net["ARM_GATE_X"]
    assert p.pumped > SMALL and not p.cut_at


def test_a_park_that_reaches_the_limit_is_cut_and_lets_go(graph, monkeypatch):
    """Let go just short of the limit: the park's own steps count, so it can end cut, off the index."""
    monkeypatch.setattr(S, "PRESS_LIMIT_STEPS", 300)
    p = Panel(graph)
    p.hold("prime", 210)                                                # 190 steps of park to go
    assert not p.cut
    p.let_go(500)
    assert p.cut_at == [(True, 300), (False, p.count)] and 300 <= p.pumped <= 301
    assert not p.b.sim.net["ARM_GATE_X"] and not p.out.arm_sw_mcu      # stalled: a PRIME is next
    p.hold("prime", 100)
    p.let_go(260)
    assert p.b.sim.net["ARM_GATE_X"]


def test_a_press_again_before_the_let_go_is_seen_is_the_same_press(graph, small):
    p = Panel(graph)
    p.hold("prime", SMALL + 200)
    for gap in (3, 40, 200):
        p.let_go(gap)
        p.hold("prime", 200)
        assert p.cut and p.s.press.over, gap
    assert p.pumped <= SMALL + 1 and len(p.cut_at) == 1


@pytest.mark.parametrize("button", ["prime", "purge"])
def test_a_shorted_lead_is_one_press_that_no_reset_makes_longer(graph, small, button):
    """The lead to GND from power-up on, and the MCU reset every so often, before the limit and after."""
    p = Panel(graph)
    for steps in (120, 150, 170, 200, 200):
        p.hold(button, steps)
        p.reset()
    p.hold(button, 1500)
    assert p.cut and p.pumped <= SMALL + 1 + 5 and p.b.sim.net["PRIME_OR_PURGE_OR_PARK"]
    p.reset(kept=0)                                                     # the power switch: a new press
    p.hold(button, SMALL + 300)
    assert p.cut and p.pumped <= 2 * (SMALL + 1) + 5


def test_a_reset_while_cut_never_lets_go(graph, small):
    p = Panel(graph)
    p.hold("prime", SMALL + 50)
    before = p.pumped
    for _ in range(4):
        p.reset()
        assert p.cut
        p.idle(60)
    assert p.pumped == before


# ------------------------------------------------------------------- never in a healthy box

@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_no_scenario_of_the_board_model_pulses_the_cut(name):
    """The board model's own runs: stalls, late ticks, resets, persists, presses, DIP and battery changes."""
    outs = scenario_vector(name).expected
    assert outs and not any(o.motor_cut_mcu for o in outs)
    assert not any(o.kept & (S.KEPT_LIMIT | S.KEPT_PRESS) for o in outs)
