# tests/test_supervisor_gate.py
"""The ARM-gate input (plan 2026-11-07, Task 2; closes N-2 in the model).

The MCU reads ARM_GATE_X = RUN_PERMIT AND PARK_N AND STALL_N (STALL_N since Step 9p) through a
non-inverting tap (plan reading R1).
It announces and asserts ARM_SW only while that gate is open. A closure during a frame never
cuts the frame on the line (R2): the frame completes, the pending arm is cancelled, and the box
re-announces when the gate is open again. A closure while armed withdraws ARM_SW on the next
tick, so the HIGH the mux shows runs on into the re-announcement's lead, which is a Fault and
never a Dose."""
import functools
from dataclasses import replace

import pytest

from wl_xreward.supervisor import (
    CONFIG_LEAD_MS,
    LoopState,
    arm_inputs_from_levels,
    config_frame,
    frame_to_transitions,
    gate_open_from_level,
    loop_step,
    should_arm,
)
from wl_xreward.witness import (
    ConfigAnnouncement,
    Dose,
    Fault,
    JuicerConfig,
    Transition,
    decode,
    volume_ul,
)

# Since plan 2026-11-07 Task 5 a good board's first frame starts at BATTERY_FIRST_OK_MS, when its
# battery first reads OK, and it first arms at ARMED_MS = BATTERY_FIRST_OK_MS + frame_ms().
from tests.supervisor_board import (
    ARMED_MS,
    FIRST_FRAME_END_MS,
    BATTERY_FIRST_OK_MS,
    BYPASS_ARMED_MS,
    GATE_CLOSE_WHILE_ARMED_MS,
    SCENARIOS,
    frame_ms,
    gate_closing_mid_frame,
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
    ok = dict(abd_out=0, bypass=1, float_sw=0, preset_steps=200, battery_ok=True, gate_silent=False,
              doses_within_limit=True, press_within_limit=True)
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
    armed = ARMED_MS
    open_tick = armed + 3001                     # the first tick after the gate opens
    # nothing on the line from the closure until the gate opens: one HIGH run
    assert [x for x in board.tr if armed + 300.5 < x.t_ms < open_tick] == []
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and then plays again; only its replay arms, so one more announcement precedes the rest.
    ev = board.events(DEC_MAX)
    assert [a.revolutions_per_dose for a in announcements(ev)] == [1, 1, 3, 3]
    assert announcements(ev)[2].t_ms == open_tick + CONFIG_LEAD_MS
    assert volume_ul(ev, DEC_MAX) == 0.0 and board.arm_net == 1


def test_power_up_with_the_gate_closed_announces_only_after_it_opens():   # Review Focus 4
    board = SCENARIOS["power_up_with_the_gate_closed"]()
    open_ms = 5000.5
    assert first_pulse_ms(board) >= open_ms + CONFIG_LEAD_MS
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and then plays again; only its replay arms, so one more announcement precedes the rest.
    assert rises(board) == [5001 + 2 * frame_ms()]
    ev = board.events(DEC_MAX)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 2
    assert volume_ul(ev, DEC_MAX) == 0.0 and board.arm_net == 1


@pytest.mark.parametrize("name", [
    "gate_closing_mid_frame_and_opening_before_its_end",
    "gate_closing_mid_frame_and_opening_after_its_end",
    "gate_closing_between_the_frames_last_tick_and_its_end",
])
def test_a_gate_closing_mid_frame_completes_the_frame_then_refuses_and_reannounces(name):
    board = SCENARIOS[name]()
    # R2: the arming frame is on the line whole, never cut, and then the line goes HIGH. Its
    # lead continues the HIGH the line has held since power-up.
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the arming frame is the first frame's
    # replay, so the line holds the first frame and the replay, back to back, both whole, and
    # the closure falls in the replay; one more announcement precedes the re-announcement.
    frame = config_frame(DEFAULT_BOARD_CONFIG)
    whole = ([Transition(0.0, 1)]
             + frame_to_transitions(frame, float(BATTERY_FIRST_OK_MS))[1:]
             + frame_to_transitions(frame, float(FIRST_FRAME_END_MS)))    # its lead's rise
    assert board.tr[:len(whole)] == whole
    assert board.tr[len(whole)] == Transition(float(ARMED_MS), 1)
    # the pending arm was cancelled: ARM_SW never rose at that frame's end
    assert ARMED_MS not in rises(board)
    ev = board.events(OWN_1KHZ)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert volume_ul(ev, OWN_1KHZ) == 0.0 and board.arm_net == 1
    # and the arm came only after the re-announcement
    assert rises(board)[0] > announcements(ev)[2].t_ms


def test_a_closure_the_frame_has_already_recovered_from_still_cancels_the_arm():
    """The latch is what refuses here: the gate is open again at the frame's end, so should_arm
    alone would arm. The re-announcement starts on that same tick, and ARM rises at its end."""
    board = SCENARIOS["gate_closing_mid_frame_and_opening_before_its_end"]()
    assert rises(board) == [ARMED_MS + frame_ms()]


# (close_ms, open_ms, the one ARM_SW rise). Each closes after the frame's last tick at
# ARMED_MS - 1, so only the end tick's own read refuses; the first is the registered scenario.
FRAME_END_CLOSURES = {
    "between_last_tick_and_end": (ARMED_MS - 0.5, ARMED_MS + 200.5, ARMED_MS + frame_ms() + 201),
    "exactly_on_the_end_tick": (ARMED_MS, ARMED_MS + 200.5, ARMED_MS + frame_ms() + 201),
    "straddling_the_end_tick": (ARMED_MS - 0.5, ARMED_MS + 0.5, ARMED_MS + frame_ms() + 1),
}


@pytest.mark.parametrize("shape", sorted(FRAME_END_CLOSURES))
def test_the_frame_end_tick_reads_the_gate_itself_before_it_arms(shape):
    """Task 2 review 1, I-1. No tick of the frame reads the closure, so gate_closed_seen is
    never set; the end tick's arming decision (loop_step's pending_arm branch) must read the
    gate on that tick and refuse. ARM_SW rises once, after the re-announcement, and never at
    the first frame's end.

    "straddling_the_end_tick" is the quiet one: a core that armed at the end tick would stay
    armed from then on, never re-announcing, behind a 0.5 ms ShortHigh."""
    close_ms, open_ms, rise_ms = FRAME_END_CLOSURES[shape]
    board = (SCENARIOS["gate_closing_between_the_frames_last_tick_and_its_end"]()
             if shape == "between_last_tick_and_end"
             else gate_closing_mid_frame(close_ms, open_ms))
    # the shape: the frame's last tick read the gate open, the end tick read it closed
    gate_read = {now: raw.gate for now, raw, _ in board.ticks}
    assert (gate_read[ARMED_MS - 1], gate_read[ARMED_MS]) == (1, 0)
    assert board.arm_writes == [(rise_ms, 1)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and then plays again; only its replay arms, so one more announcement precedes the rest.
    for dec in (DEC_MAX, DEC, OWN_1KHZ):
        ev = board.events(dec)
        assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
        assert volume_ul(ev, dec) == 0.0
        assert rise_ms > announcements(ev)[2].t_ms
    assert board.arm_net == 1


# The first build ships with the bypass link fitted (the ABD05 is deferred): its announcement
# says no air sensor, and its own-clock snapshot says the same.
OWN_1KHZ_BYPASS = replace(OWN_1KHZ, air_sensor_fitted=False)


@pytest.mark.parametrize("dec", [DEC_MAX, DEC, OWN_1KHZ_BYPASS],
                         ids=["DEC_MAX", "DEC", "own-1kHz-bypass"])
def test_the_race_on_the_bypass_board_neither_forges_a_dose_nor_sticks(dec):
    """Task 2 review 1, M-3. N-2's race at 200 ms on the first build's board: bypass link
    fitted, air on the line (which the link makes the box ignore). It withdraws on the next
    tick like the default board, and re-arms one tick plus one frame after the gate opens."""
    board = SCENARIOS["gate_closing_just_after_arm_for_200_ms_on_the_bypass_board"]()
    armed, frame = BYPASS_ARMED_MS, frame_ms(air_sensor_fitted=False)
    assert frame < frame_ms()                    # the bypass board's own, shorter frame
    # the race happened: armed on the tick at the frame's end, withdrawn on the next
    assert board.arm_writes[:2] == [(armed, 1), (armed + 1, 0)]
    ev = board.events(dec)
    assert volume_ul(ev, dec) == 0.0
    assert not [e for e in ev if isinstance(e, Dose)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and then plays again; only its replay arms, so one more announcement precedes the rest.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert [a.air_sensor_fitted for a in announcements(ev)] == [False, False, False]
    # not stuck: the gate opens at armed + 200.5, so the tick at armed + 201 re-announces
    assert board.arm_writes[2:] == [(armed + frame + 201, 1)] and board.arm_net == 1
    assert board.arm_writes[2][0] > announcements(ev)[2].t_ms


@functools.cache
def closing_while_armed(closed_ms):
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, closed_ms)


@pytest.mark.parametrize("closed_ms", [1, 10, 50, 103, 200, 297, 400, 999, 1500])
@pytest.mark.parametrize("dec", [DEC_MAX, DEC, OWN_1KHZ], ids=["DEC_MAX", "DEC", "own-1kHz"])
def test_a_gate_closing_while_armed_withdraws_arm_sw_and_reannounces_before_rearming(closed_ms, dec):
    board = closing_while_armed(closed_ms)
    close_ms = GATE_CLOSE_WHILE_ARMED_MS
    assert rises(board)[0] == ARMED_MS < close_ms            # armed before the gate closed
    t, lvl = next((t, l) for t, l in board.arm_writes if t >= close_ms)
    assert lvl == 0 and t - close_ms <= 1                              # withdrawn within a tick
    assert not [e for e in board.events(dec) if isinstance(e, Dose)]
    assert volume_ul(board.events(dec), dec) == 0.0
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and then plays again; only its replay arms, so one more announcement precedes the rest.
    ev = board.events(dec)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert rises(board)[1] > announcements(ev)[2].t_ms and board.arm_net == 1


@pytest.mark.parametrize("cut_after_pulses", [3, 5, 7, 8, 10, 11])
def test_a_frame_cut_short_and_followed_by_the_next_decodes_as_a_fault(cut_after_pulses):
    """Why R2 never truncates a frame on the line, and why plan 2026-11-07 Task 7 added the
    decoder's field-count rule: a reset mid-frame makes the same shape, and no firmware rule
    can prevent that.

    Until Task 7 this test was test_a_frame_cut_short_and_followed_by_the_next_decodes_a_wrong_
    configuration. cfg(2, air=False, flt=True), cut after its preamble, 5 ms HIGH, then the
    whole next frame: the 5 ms HIGH and the next frame's lead are one HIGH on the line. The
    decoder took the cut frame's preamble, then the next frame's preamble as the revolutions
    field and its revolutions field as the flags, and ignored the rest: 3 revolutions, air
    fitted, no float, (3, True, False), all confidently wrong. That wrong decode is the reason
    for both R2 and the field-count rule.

    Now only a frame of exactly 3 fields (a pre-generation record) or exactly 4 (the 4th of
    1-8 pulses) decodes. Any such merge has at least 5 fields, so it is a Fault. The cost:
    the post-reset announcement merged into it is lost, and the record shows a Fault and then
    arming with no announcement. Volume still comes from the session snapshot.

    cfg(2, air=False, flt=True) at generation 3 has 3 + 2 + 3 + 4 = 12 pulses; it is cut
    after 3, 5, 7, 8, 10 and 11 of them (a reset), then 5 ms HIGH, then the whole next frame."""
    config = cfg(2, air=False, flt=True)
    frame = config_frame(config, 3)
    pulse_ends = [i for i, (lvl, ms) in enumerate(frame) if lvl == 0][:12]
    assert len(pulse_ends) == 12
    cut_at = pulse_ends[cut_after_pulses - 1] + 1      # through the last pulse kept
    nxt = config_frame(config, 3)
    cut = frame[:cut_at] + [(1, 5.0 + nxt[0][1])] + nxt[1:]
    tr = [Transition(0.0, 0)] + frame_to_transitions(cut, 1000.0)
    for dec in (OWN_1KHZ, config, DEC, DEC_MAX):
        ev = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
        assert [type(e) for e in ev] == [Fault] and volume_ul(ev, OWN_1KHZ) == 0.0
        assert volume_ul(ev, dec) == 0.0
    assert ev[0].end_ms == tr[-1].t_ms             # through the next frame's terminator
