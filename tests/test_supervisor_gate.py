# tests/test_supervisor_gate.py
"""The ARM-gate input (plan 2026-11-07, Task 2; closes N-2 in the model).

The MCU reads ARM_GATE_X = RUN_PERMIT AND PARK_N through a non-inverting tap (plan reading R1).
It announces and asserts ARM_SW only while that gate is open. A closure during a frame never
cuts the frame on the line (R2): the frame completes, the pending arm is cancelled, and the box
re-announces when the gate is open again. A closure while armed withdraws ARM_SW on the next
tick, so the HIGH the mux shows runs on into the re-announcement's lead, which is a Fault and
never a Dose."""
import functools
from dataclasses import replace

import pytest

from wl_juicer.supervisor import (
    CONFIG_LEAD_MS,
    LoopState,
    arm_inputs_from_levels,
    config_frame,
    frame_to_transitions,
    gate_open_from_level,
    loop_step,
    should_arm,
)
from wl_juicer.witness import (
    ConfigAnnouncement,
    Dose,
    JuicerConfig,
    Transition,
    decode,
    volume_ul,
)

from tests.supervisor_board import (
    GATE_CLOSE_WHILE_ARMED_MS,
    SCENARIOS,
    frame_ms,
    gate_closing_while_armed,
)
from tests.test_supervisor import DEC, DEC_MAX, GOOD, OWN_1KHZ, cfg, kinds_of

STEP = dict(revolution_period_ms=200.0, ul_per_dose=50.0)
# The default board's announcement: 1 revolution, no bypass link (air sensor fitted), float.
DEFAULT_BOARD_CONFIG = JuicerConfig(1, 300.0, 0.0, True, True)


def rises(board):
    return [t for t, level in board.arm_writes if level == 1]


def first_pulse_ms(board):
    return next(x.t_ms for x in board.tr if x.level == 0)


def announcements(events):
    return [e for e in events if isinstance(e, ConfigAnnouncement)]


# ------------------------------------------------------------ the policy, pass by pass

def test_should_arm_refuses_while_the_gate_is_closed():
    assert should_arm(replace(GOOD, gate_open=False)) is False
    assert should_arm(replace(GOOD, gate_open=False, air_sensor_bypassed=True)) is False


def test_the_gate_tap_is_non_inverting_and_a_dead_tap_reads_closed():
    """R1: ARM_GATE_X HIGH is open. Task 9 builds the tap so that an unpowered or broken one
    reads LOW, which must mean closed."""
    assert gate_open_from_level(1) is True
    assert gate_open_from_level(0) is False
    ok = dict(abd_out=0, bypass=1, float_sw=0, preset_steps=200, battery_ok=True)
    assert arm_inputs_from_levels(**ok, gate=1).gate_open is True
    assert arm_inputs_from_levels(**ok, gate=0).gate_open is False
    assert should_arm(arm_inputs_from_levels(**ok, gate=1)) is True
    assert should_arm(arm_inputs_from_levels(**ok, gate=0)) is False


def test_loop_step_announces_nothing_and_withdraws_arm_while_the_gate_is_closed():
    s, _ = loop_step(LoopState(), GOOD, **STEP)
    s, _ = loop_step(s, GOOD, **STEP)
    assert s.armed
    closed = replace(GOOD, gate_open=False)
    s, acts = loop_step(s, closed, **STEP)
    assert acts == [("arm", False)]
    # a change while disarmed with the gate closed is not announced ...
    s, acts = loop_step(s, replace(closed, dip_preset_steps=600), **STEP)
    assert acts == [] and s.announced.revolutions_per_dose == 1
    # ... until the gate opens; still disarmed (the float is open), so it is the change's frame
    s, acts = loop_step(s, replace(GOOD, dip_preset_steps=600, reservoir_above_float=False),
                        **STEP)
    assert [a[0] for a in acts] == ["emit", "cfg_idle"]


# ------------------------------------------------------- the tick, on the board model

def test_nothing_is_announced_while_the_gate_is_closed():
    # gate closed, every other input good; then a DIP change while disarmed
    board = SCENARIOS["gate_closed_from_power_up_with_a_dip_change"]()
    assert board.arm_writes == []
    assert board.tr == [Transition(0.0, 1)]


def test_a_change_while_disarmed_waits_for_the_gate_to_open_before_it_is_announced():
    """The announcement-side half of the rule, with something already announced: loop_step's
    disarmed-change path, not only should_arm."""
    board = SCENARIOS["a_change_while_disarmed_with_the_gate_closed_waits_for_it_to_open"]()
    armed = frame_ms()
    open_tick = armed + 3001                     # the first tick after the gate opens
    # nothing on the line from the closure until the gate opens: one HIGH run
    assert [x for x in board.tr if armed + 300.5 < x.t_ms < open_tick] == []
    ev = board.events(DEC_MAX)
    assert [a.revolutions_per_dose for a in announcements(ev)] == [1, 3, 3]
    assert announcements(ev)[1].t_ms == open_tick + CONFIG_LEAD_MS
    assert volume_ul(ev, DEC_MAX) == 0.0 and board.arm_net == 1


def test_power_up_with_the_gate_closed_announces_only_after_it_opens():   # Review Focus 4
    board = SCENARIOS["power_up_with_the_gate_closed"]()
    open_ms = 5000.5
    assert first_pulse_ms(board) >= open_ms + CONFIG_LEAD_MS
    assert rises(board) == [5001 + frame_ms()]
    ev = board.events(DEC_MAX)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"]
    assert volume_ul(ev, DEC_MAX) == 0.0 and board.arm_net == 1


@pytest.mark.parametrize("name", [
    "gate_closing_mid_frame_and_opening_before_its_end",
    "gate_closing_mid_frame_and_opening_after_its_end",
])
def test_a_gate_closing_mid_frame_completes_the_frame_then_refuses_and_reannounces(name):
    board = SCENARIOS[name]()
    # R2: the first frame is on the line whole, never cut, and then the line goes HIGH
    whole = frame_to_transitions(config_frame(DEFAULT_BOARD_CONFIG), 0.0)
    assert board.tr[:len(whole)] == whole
    assert board.tr[len(whole)] == Transition(float(frame_ms()), 1)
    # the pending arm was cancelled: ARM_SW never rose at that frame's end
    assert frame_ms() not in rises(board)
    ev = board.events(OWN_1KHZ)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(ev, OWN_1KHZ) == 0.0 and board.arm_net == 1
    # and the arm came only after the re-announcement
    assert rises(board)[0] > announcements(ev)[1].t_ms


def test_a_closure_the_frame_has_already_recovered_from_still_cancels_the_arm():
    """The latch is what refuses here: the gate is open again at the frame's end, so should_arm
    alone would arm. The re-announcement starts on that same tick, and ARM rises at its end."""
    board = SCENARIOS["gate_closing_mid_frame_and_opening_before_its_end"]()
    assert rises(board) == [2 * frame_ms()]


@functools.cache
def closing_while_armed(closed_ms):
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, closed_ms)


@pytest.mark.parametrize("closed_ms", [1, 10, 50, 103, 200, 297, 400, 999, 1500])
@pytest.mark.parametrize("dec", [DEC_MAX, DEC, OWN_1KHZ], ids=["DEC_MAX", "DEC", "own-1kHz"])
def test_a_gate_closing_while_armed_withdraws_arm_sw_and_reannounces_before_rearming(closed_ms, dec):
    board = closing_while_armed(closed_ms)
    close_ms = GATE_CLOSE_WHILE_ARMED_MS
    assert rises(board)[0] == frame_ms() < close_ms          # armed before the gate closed
    t, lvl = next((t, l) for t, l in board.arm_writes if t >= close_ms)
    assert lvl == 0 and t - close_ms <= 1                              # withdrawn within a tick
    assert not [e for e in board.events(dec) if isinstance(e, Dose)]
    assert volume_ul(board.events(dec), dec) == 0.0
    ev = board.events(dec)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert rises(board)[1] > announcements(ev)[1].t_ms and board.arm_net == 1


def test_a_frame_cut_short_and_followed_by_the_next_decodes_a_wrong_configuration():
    """Why R2 never truncates a frame on the line. cfg(2, air=False, flt=True), cut after its
    preamble, 5 ms HIGH, then the whole next frame. Task 7 rewrites this test when its field-count
    rule turns the same shape into a Fault.

    The 5 ms HIGH and the next frame's lead are one HIGH on the line. The decoder takes the cut
    frame's preamble, then the next frame's preamble as the revolutions field and its
    revolutions field as the flags: 3 revolutions, air fitted, no float, all confidently
    wrong."""
    config = cfg(2, air=False, flt=True)
    frame = config_frame(config)
    preamble_end = 1 + 2 * 3 - 1                  # the lead, then 3 pulses and their 2 gaps
    assert [lvl for lvl, _ in frame[1:preamble_end]] == [0, 1, 0, 1, 0]
    nxt = config_frame(config)
    cut = frame[:preamble_end] + [(1, 5.0 + nxt[0][1])] + nxt[1:]
    tr = [Transition(0.0, 0)] + frame_to_transitions(cut, 1000.0)
    for dec in (config, DEC_MAX):
        events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
        ann = [e for e in events if isinstance(e, ConfigAnnouncement)][0]
        assert (ann.revolutions_per_dose, ann.air_sensor_fitted, ann.float_switch_fitted) == (3, True, False)
