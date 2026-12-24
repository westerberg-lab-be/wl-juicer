# tests/test_supervisor_tick.py
"""The supervisor's 1 ms tick (plan 2026-11-07, Task 1).

The tick plays the configuration frame from `now_ms`, a segment at a time, and measures every
duration as a modular difference of the 32-bit millisecond clock. It changes no policy:
`loop_step` decides what it decided in the old 50 ms pass, and "the next pass after the frame"
is now "the first tick at or after the frame's end"."""
import functools
import random
from dataclasses import replace

import pytest

from wl_xreward.supervisor import (
    CONFIG_LEAD_MARGIN_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    MAX_T_FAULT_MS,
    BatteryMonitor,
    BuildInfo,
    RawInputs,
    SupervisorState,
    config_frame,
    elapsed_ms,
    frame_segments,
    preset_from_samples,
    preset_from_serial,
    supervisor_tick,
)
from wl_xreward.witness import ConfigAnnouncement, Transition, volume_ul

from tests.supervisor_board import (
    ARMED_MS,
    BATTERY_FIRST_OK_MS,
    SCENARIOS,
    VREFINT_CAL,
    BoardModel,
    McuReset,
    adc_reading,
    cascade_read,
    frame_ms,
    pack_samples,
)
from tests.test_supervisor import DEC_MAX, cfg, kinds_of

MASK32 = 0xFFFF_FFFF
BUILD = BuildInfo(0, "0.0.0-test")

# cfg(1) is 1 revolution, no air sensor, a float switch. The box announces "no air sensor"
# when the bypass link is fitted (spec 6.4), so every board here has the link. With liquid on
# the line as well, the inputs are good.
FRAME_MS = sum(int(d) for _, d in config_frame(cfg(1)))
# 7.4 V on a 3.3 V rail, through the board's divider (Task 5)
GOOD_VBAT_RAW, GOOD_VREFINT_RAW = adc_reading(7400, 3300)
GOOD_RAW = RawInputs(abd_out=0, float_sw=0, bypass=0,
                     preset_samples=pack_samples(cascade_read(200)), vbat_raw=GOOD_VBAT_RAW,
                     vrefint_raw=GOOD_VREFINT_RAW, gate=1, step_count=0, tube_button=1,
                     queue_overflow=0)
# A good board's first frame starts when its battery first reads OK (Task 5).
FIRST_FRAME_MS = BATTERY_FIRST_OK_MS


def good_board(**kw):
    board = BoardModel(None, **kw)
    board.env["bypass"] = 0
    return board


def battery_settled_state(now_ms):
    """The power-up state with the battery already read OK, for the tests that drive
    supervisor_tick directly and time the frame from their first tick. From a true power-up
    the first frame would wait for the battery's first window (Task 5), which
    test_supervisor_battery.py tests."""
    s = SupervisorState.at_power_up(now_ms, vrefint_cal=VREFINT_CAL)
    return replace(s, battery=BatteryMonitor(7400, True, now_ms, 0, 0))


def cfg_net_at_ticks(times):
    """supervisor_tick driven directly at the given ms on good inputs, the battery already
    OK. Returns (ms, CFG net) at each tick, through the board's one inverter on CFG_PULSE."""
    s = battery_settled_state(times[0] & MASK32)
    out = []
    for t in times:
        s, o = supervisor_tick(s, GOOD_RAW, t & MASK32, BUILD)
        out.append((t, 1 - o.cfg_pulse_mcu))
    return out


def levels(start_ms):
    """The witness line and the ARM_SW writes of a good power-up at start_ms, timed from it."""
    board = good_board(start_ms=start_ms)
    board.run(start_ms + FIRST_FRAME_MS + FRAME_MS + 500)
    return ([(x.t_ms - start_ms, x.level) for x in board.tr],
            [(t - start_ms, lvl) for t, lvl in board.arm_writes])


def witness_level_at(board, t_ms):
    return [x.level for x in board.tr if x.t_ms <= t_ms][-1]


def arm_level_at(board, t_ms):
    """ARM_SW as the board drove it at t_ms. It starts at 0, the board's pull."""
    writes = [level for t, level in board.arm_writes if t <= t_ms]
    return writes[-1] if writes else 0


def runs(board, level):
    """Every run of the witness line at `level`, as (start, end). A run still going when the
    board stopped ends at board.t."""
    tr = board.tr
    return [(x.t_ms, tr[i + 1].t_ms if i + 1 < len(tr) else board.t)
            for i, x in enumerate(tr) if x.level == level]


def leads(board):
    """For each ConfigAnnouncement, the HIGH run that ends at its first pulse, as (start, end).
    The first frame's lead starts where the record does; the board's pulls held the line HIGH
    before that, so it was at least this long."""
    starts = [e.t_ms for e in board.events(DEC_MAX) if isinstance(e, ConfigAnnouncement)]
    return [(start, end) for start, end in runs(board, 1) if end in starts]


@functools.cache
def scenario_board(name):
    """Each registered scenario, run once per worker. The sweeps below only read it."""
    return SCENARIOS[name]()


def test_tick_plays_the_frame_segment_by_segment_from_now_ms():
    # good inputs from t=0; record the CFG net every ms of the first frame, which starts when
    # the battery first reads OK
    board = good_board()
    cfg_net_by_ms = []
    for t in range(FIRST_FRAME_MS, FIRST_FRAME_MS + FRAME_MS):
        board.run(t)
        cfg_net_by_ms.append(board.cfg_net)
    assert cfg_net_by_ms == [lvl for lvl, d in config_frame(cfg(1)) for _ in range(int(d))]


def test_arm_rises_on_the_first_tick_after_the_terminator_and_never_during_the_frame():
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up never arms;
    # it plays again, and ARM rises on the first tick after the replay's terminator. Before:
    # FIRST_FRAME_MS + frame_ms.
    board = good_board()
    board.run(FIRST_FRAME_MS + 2 * FRAME_MS + 200)
    frame_ms = sum(int(d) for _, d in config_frame(cfg(1)))
    assert board.arm_writes == [(FIRST_FRAME_MS + 2 * frame_ms, 1)]


def test_tick_measures_durations_from_now_ms_not_tick_count():          # Review Focus 2
    # CHANGED BY PLAN 2026-11-07 TASK 7 FIX ROUND 1b (ruling F-R11a). Before: under ticks at
    # seeded-random spacing of 1-3 ms the frame played, each segment within [d, d + 3) ms of
    # its width (ruling F-R10's re-anchoring). Now any tick 2 ms or more after the one before
    # abandons the frame, so under that jitter the lead restarts on every late tick: the line
    # stays HIGH, nothing arms. Once the ticks are 1 ms apart again the frame plays once, each
    # segment exactly its width in ms, and ends exactly FRAME_MS after the last late tick.
    # Counting ticks instead would make the jittered lead end after 1450 ticks, 1.5-3 s.
    # CHANGED AT FIX ROUND 3 (ruling F-R14): the frame is the first since power-up, so after it
    # plays it plays again, back to back, and ARM rises at the replay's end, 2 * FRAME_MS after
    # the last late tick (before: FRAME_MS).
    rng = random.Random(20261107)
    times = [0]
    while times[-1] < 10_000:
        times.append(times[-1] + rng.randint(1, 3))
    last_late = max(t for a, t in zip(times, times[1:]) if t - a >= 2)
    times = [t for t in times if t <= last_late]
    times += list(range(last_late + 1, last_late + 2 * FRAME_MS + 500))
    s = battery_settled_state(0)
    timeline = []
    for t in times:
        s, o = supervisor_tick(s, GOOD_RAW, t, BUILD)
        timeline.append((t, 1 - o.cfg_pulse_mcu, o.arm_sw_mcu))
    assert all(net == 1 and arm == 0 for t, net, arm in timeline if t <= last_late)
    changes = [t for (_, a, _), (t, b, _) in zip(timeline, timeline[1:]) if a != b]
    durations = [int(d) for _, d in config_frame(cfg(1))]
    played = [b - a for a, b in zip([last_late] + changes, changes)]
    assert played == durations + durations
    assert next(t for t, _, arm in timeline if arm == 1) == last_late + 2 * FRAME_MS


def test_a_frame_across_the_uint32_ms_wrap_plays_unchanged():          # Review Focus 1
    # The first frame starts FIRST_FRAME_MS after power-up, so this wraps 1000 ms into its lead.
    start = 2**32 - FIRST_FRAME_MS - 1000
    assert levels(start_ms=start) == levels(start_ms=0)
    # The supervisor really saw its clock wrap, 1000 ms into the frame's lead.
    board = good_board(start_ms=start)
    board.run(2**32 + 2 * FRAME_MS)
    assert [now for now, _, _ in board.ticks][1999:2001] == [MASK32, 0]
    # CHANGED AT FIX ROUND 3 (ruling F-R14): ARM rises at the end of the first frame's replay.
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == (
        start + FIRST_FRAME_MS + 2 * FRAME_MS)


def test_a_reset_mid_terminator_leaves_the_line_at_disarmed_idle_and_reannounces():
    # 40 ms into the 50 ms terminator (past the 35 ms pulse ceiling, so the frame is closed): board.reset_mcu() floats the outputs (the board's pulls
    # give ARM_SW 0 and CFG net 1), and the state becomes at_power_up
    board = good_board()
    reset_ms = FIRST_FRAME_MS + FRAME_MS - 10
    board.run(reset_ms)
    assert witness_level_at(board, reset_ms) == 0          # on the terminator's LOW
    board.reset_mcu()
    assert (board.arm_net, board.cfg_net) == (0, 1)
    assert board.state == SupervisorState.at_power_up(reset_ms, vrefint_cal=VREFINT_CAL)
    board.run(reset_ms + BATTERY_FIRST_OK_MS + 2 * FRAME_MS + 500)
    assert witness_level_at(board, reset_ms + 1) == 1
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the frame after the reset is the first since
    # it, so it is announced and plays again, and only the replay arms: one more Fault and
    # announcement, and the arm one frame later (before: reset + 1000 + FRAME_MS).
    assert kinds_of(board.events(DEC_MAX)) == ["Fault", "ConfigAnnouncement"] * 3
    assert volume_ul(board.events(DEC_MAX), DEC_MAX) == 0.0
    # After the reset the box announced again before it armed. The reset restarts the battery's
    # window from the reset (Task 5): it reads OK, and announces, 1000 ms after it.
    assert board.arm_writes == [(reset_ms + BATTERY_FIRST_OK_MS + 2 * FRAME_MS, 1)]


@pytest.mark.parametrize("into_ms", [5, 25, 34])
def test_a_reset_in_the_terminators_first_35_ms_loses_one_announcement_and_forges_nothing(into_ms):
    """The LOW is then a pulse's width, so the cut frame stays open and merges into the next: its
    announcement is lost. The window is 35 ms at any terminator longer than that (100 ms until Step
    9t, 50 since). The first frame after a reset never arms (F-R14), so the arm is still announced."""
    board = good_board()
    reset_ms = FIRST_FRAME_MS + FRAME_MS - 50 + into_ms
    board.run(reset_ms)
    board.reset_mcu()
    board.run(reset_ms + BATTERY_FIRST_OK_MS + 2 * FRAME_MS + 500)
    events = board.events(DEC_MAX)
    anns = [e for e in events if isinstance(e, ConfigAnnouncement)]
    assert volume_ul(events, DEC_MAX) == 0.0 and anns
    assert len({(a.revolutions_per_dose, a.policy_generation) for a in anns}) == 1
    arm, = [t for t, v in board.arm_writes if v == 1]
    assert arm == reset_ms + BATTERY_FIRST_OK_MS + 2 * FRAME_MS and anns[-1].t_ms > arm - FRAME_MS


# ------------------------------------------------- the helpers the tick is built on

def test_elapsed_ms_is_the_modular_difference_of_the_32_bit_clock():
    assert elapsed_ms(1500, 1000) == 500
    assert elapsed_ms(0, MASK32) == 1
    assert elapsed_ms(499, 2**32 - 501) == 1000
    assert elapsed_ms(1000, 1000) == 0


def test_preset_from_samples_is_preset_from_serial_of_the_unpacked_word():
    """Sample k is bit k of the uint16, for all 65536 words."""
    for samples in range(1 << 16):
        assert preset_from_samples(samples) == preset_from_serial(
            [(samples >> k) & 1 for k in range(16)])
    for bad in (-1, 1 << 16):
        with pytest.raises(ValueError):
            preset_from_samples(bad)


@pytest.mark.parametrize("field", ["abd_out", "float_sw", "bypass", "gate"])
def test_an_unknown_or_out_of_range_raw_level_is_refused(field):
    """None, a bool or a 2 must never pass through a level-meaning function as a reading."""
    for bad in (None, True, 2):
        with pytest.raises((TypeError, ValueError)):
            RawInputs(**{**GOOD_RAW.__dict__, field: bad})


# ------------------------------------------- invariants over every registered scenario
#
# Task 1 review 1. These sweep SCENARIOS, so each scenario a later task registers is held to
# them too.

def test_every_scenario_has_an_announcement_or_never_arms():
    """The two sweeps below are vacuous on a scenario with no announcement. Such a scenario must
    at least never have armed."""
    for name in sorted(SCENARIOS):
        board = scenario_board(name)
        assert leads(board) or 1 not in [level for _, level in board.arm_writes], name


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_no_witness_low_outlasts_the_terminator_unless_arm_holds_it(name):
    """I-1. A LOW on the witness line longer than CONFIG_TERMINATOR_MS reads as "armed, healthy,
    idle" (DOSE_PULSE idling LOW behind an asserted ARM_SW). So past the terminator's length it
    is only allowed while ARM_SW really is asserted: from CONFIG_TERMINATOR_MS into the LOW to
    its end, with no withdrawal inside it.

    The frame's deferred actions are what keep this true after a change announced while
    disarmed ([emit, cfg_idle]): drop them, and the terminator's LOW stays on the line for as
    long as the box stays disarmed.

    CHANGED BY PLAN 2026-11-07 TASK 7 FIX ROUND 1b (ruling F-R11a): a LOW the MCU could not
    end is allowed too. A stall that covers the moment a LOW reaches CONFIG_TERMINATOR_MS
    (a config pulse stalled more than 80 ms, or the terminator stalled) holds the line where
    the last tick left it; the MCU ends it on the first tick that runs (the abandon), and
    the grid in tests/test_supervisor_abandon.py shows such a LOW never decodes as a Dose.
    So past the terminator's length with ARM_SW not asserted, no tick may have run before
    the LOW ends: it ends on the first tick at or after CONFIG_TERMINATOR_MS into it."""
    board = scenario_board(name)
    tick_ms = [e[0] for e in board.ticks if not isinstance(e, McuReset)]
    bad = []
    for start, end in runs(board, 0):
        if end - start <= CONFIG_TERMINATOR_MS:
            continue
        held_from = start + CONFIG_TERMINATOR_MS
        withdrawn_inside = [t for t, level in board.arm_writes
                            if held_from < t < end and level == 0]
        if arm_level_at(board, held_from) == 1 and not withdrawn_inside:
            continue
        if not [t for t in tick_ms if held_from <= t < end]:
            continue                    # ended on the first tick that could end it
        bad.append((start, end))
    assert bad == [], f"{name}: LOW runs past the terminator with ARM_SW not asserted: {bad}"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_arm_sw_rises_only_on_a_tick_that_reads_the_gate_open(name):
    """Task 2 review 1, I-1 (b). Spec section 7: the box asserts ARM_SW only while the ARM gate
    is open. Every tick where ARM_SW goes from 0 to 1 must itself have read the gate open; a
    reset returns ARM_SW to 0, the board's pull."""
    board = scenario_board(name)
    prev, bad = 0, []
    for entry in board.ticks:
        if isinstance(entry, McuReset):
            prev = 0
            continue
        now_ms, raw, out = entry
        if prev == 0 and out.arm_sw_mcu == 1 and raw.gate != 1:
            bad.append(now_ms)
        prev = out.arm_sw_mcu
    assert bad == [], f"{name}: ARM_SW rose on ticks that read the gate closed: {bad}"


# The lead's margin over the largest legal T_fault. Written here, not read from the module,
# so that trimming CONFIG_LEAD_MARGIN_MS fails a test instead of moving the bar with it.
REQUIRED_LEAD_MARGIN_MS = 50.0


def test_the_lead_margin_over_the_largest_t_fault_is_at_least_50_ms():
    """I-2. The lead must exceed the largest legal T_fault on the wire, as the recorder sees
    it, not just in the source. CONFIG_LEAD_MARGIN_MS is the whole cushion for two things:

    - the supervisor's own clock: the lead is timed by HSI16 with no PLL (plan Task 13), so a
      fast HSI16 shortens it. Task 13 must cite DS12991's HSI16 accuracy against this margin;
    - the recorder's timestamp resolution, which can shorten a measured HIGH.

    (The decoder's T_fault is a configured number, 1400 ms at most, not measured from the
    step clock, so the step clock's tolerance does not eat into this margin.)

    Before the 1 ms tick the old 50 ms pass added up to 50 ms on top of the lead after a
    disarm. It no longer does: the HIGH before a re-announcement is now 1450 or 1451 ms, so
    this margin is all there is."""
    assert MAX_T_FAULT_MS == DEC_MAX.t_fault_ms == 1400.0
    assert CONFIG_LEAD_MARGIN_MS >= REQUIRED_LEAD_MARGIN_MS, (
        f"CONFIG_LEAD_MARGIN_MS={CONFIG_LEAD_MARGIN_MS} is below {REQUIRED_LEAD_MARGIN_MS} ms: "
        "it must absorb the HSI16 tolerance and the recorder's resolution, and "
        "the old 50 ms pass no longer adds to it")
    assert CONFIG_LEAD_MS == MAX_T_FAULT_MS + CONFIG_LEAD_MARGIN_MS


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_high_before_an_announcement_is_at_least_the_lead(name):
    """I-2. On the wire, every HIGH that ends at an announcement's first pulse lasts at least
    the largest legal T_fault plus the required margin, 1450 ms."""
    board = scenario_board(name)
    short = [(start, end) for start, end in leads(board)
             if end - start < DEC_MAX.t_fault_ms + REQUIRED_LEAD_MARGIN_MS]
    assert short == [], f"{name}: HIGHs before an announcement shorter than 1450 ms: {short}"


def test_a_prompt_rearm_leads_from_the_change_frames_end_exactly():
    """M-3. After a change announced while disarmed, the first tick at or after that frame's
    end runs its deferred cfg_idle and then falls through to loop_step on the same tick, which
    starts the re-arm's frame. So the re-arm's lead begins exactly where the change frame's
    terminator ends, and the HIGH is exactly CONFIG_LEAD_MS. A tick that skipped loop_step
    there would lengthen it to 1451 ms, which the >= sweep above cannot see."""
    board = scenario_board("reduction_while_disarmed_then_a_prompt_rearm")
    rearm_lead = leads(board)[-1]
    terminators = [(start, end) for start, end in runs(board, 0)
                   if end - start == CONFIG_TERMINATOR_MS]
    assert terminators[-1][1] == rearm_lead[0]
    assert rearm_lead[1] - rearm_lead[0] == CONFIG_LEAD_MS
    # and the re-arm frame is then the default board's, so ARM rises at its end
    assert [t for t, level in board.arm_writes if level == 1][-1] == rearm_lead[0] + frame_ms()


# ---------------------------------- plan 2026-11-07 Task 7 fix rounds 1 and 1b: late ticks
# Task 7 review 1, I-1. Every segment used to be timed from the frame's start, so a stall that
# delayed the end of the last config pulse shortened the tail: under DEC_MAX a 200 uL Dose.
# RULING F-R10 re-anchored each segment to the tick that ended the one before. Fix round 1's
# hunt then found that three in-bound late ticks could still forge a Dose, and RULING F-R11a
# (fix round 1b) abandons the frame on any late tick and replays it after a LOW and a fresh
# lead: tests/test_supervisor_abandon.py. With whole-ms ticks every tick F-R10 re-anchors is a
# late tick, so re-anchoring now acts only through the abandon's restart; it is kept, as
# defence in depth, and its mutant (M20) is equivalent.

# Real ms per supervisor ms at DS12991 Rev 6 Table 38's HSI16 corners (p.55): fHSI16
# 15.88-16.08 MHz at 30 C and 3.0 V (-0.75/+0.5 %), drift over temperature -1/+1 % (0-85 C)
# or -2/+1.5 % (-40-85 C), drift over VDD -0.1/+0.05 %. A fast clock shortens every segment.
CLOCK_SCALES = {
    "fast -40-85C": 1 / 1.0205, "fast 0-85C": 1 / 1.0155, "nominal": 1.0,
    "slow 0-85C": 1 / 0.9815, "slow -40-85C": 1 / 0.9715,
}
ALL_SHAPES = [(rev, air, flt, gen) for rev in (1, 2, 3, 4) for air in (False, True)
              for flt in (False, True) for gen in range(8)]


def frame_of(truth):
    rev, air, flt, gen = truth
    return frame_segments(config_frame(cfg(rev, air, flt), gen))


def test_a_change_while_disarmed_leaves_the_line_high_for_as_long_as_it_stays_disarmed():
    """I-1, directly. Armed, then disarmed (the float opens), then 1 -> 3 revolutions while
    disarmed: loop_step emits the change's frame with cfg_idle deferred behind it. The box then
    stays disarmed for 60 s. The line must return HIGH at the frame's end and stay there: a
    LOW would read as "armed, healthy, idle"."""
    armed = ARMED_MS
    change = armed + 300
    board = BoardModel(None)
    board.at(armed + 150, float_sw=1)
    board.at(change, dip=600)
    board.run(change + 60_000)
    frame_end = change + frame_ms(3)
    assert [level for _, level in board.arm_writes] == [1, 0]
    assert witness_level_at(board, frame_end - 1) == 0         # the terminator
    assert witness_level_at(board, frame_end) == 1
    assert board.tr[-1] == Transition(frame_end, 1)            # and HIGH to the end of the run
    assert (board.arm_net, board.cfg_net) == (0, 1)
    assert volume_ul(board.events(DEC_MAX), DEC_MAX) == 0.0


# ------------------------------------------------------------- the board model itself

def test_a_reset_is_recorded_in_the_tick_log_where_it_happened():
    """M-1. A replay of `ticks` (Task 12's scenario_vector) must see the reset, or the C core
    would run on without it and the vector would be quietly wrong."""
    board = good_board()
    reset_ms = FRAME_MS - 50
    board.run(reset_ms)
    board.reset_mcu()
    board.run(reset_ms + 10)
    i = board.ticks.index(McuReset(reset_ms))
    assert board.ticks[i - 1][0] == reset_ms and board.ticks[i + 1][0] == reset_ms + 1
    assert [x for x in board.ticks if isinstance(x, McuReset)] == [McuReset(reset_ms)]
    with pytest.raises(TypeError):
        [now for now, _, _ in board.ticks]


def test_at_refuses_a_change_at_or_before_a_tick_that_has_already_sampled():
    """M-2. run()'s promise, that a change at a tick's time is applied before that tick
    samples, cannot be kept for a tick that has already run, so at() refuses it."""
    board = good_board()
    board.run(10)
    for t in (10, 9.5):
        with pytest.raises(ValueError):
            board.at(t, float_sw=1)
    board.at(10.5, float_sw=1)                                 # between ticks: still fine
    board.at(11, float_sw=0)
    board.run(11)
    assert board.ticks[-1][1].float_sw == 0


def _spacing_run(gaps, ms):
    """A good box from power-up, ticked at the given gaps for `ms` ms: (the first now_ms ARM is
    on, or None; how many ticks drove CFG LOW)."""
    s = SupervisorState.at_power_up(0, vrefint_cal=VREFINT_CAL)
    now, first_arm, lows = 0, None, 0
    while now < ms:
        now += next(gaps)
        s, out = supervisor_tick(s, GOOD_RAW, now, BUILD)
        lows += out.cfg_pulse_mcu
        if out.arm_sw_mcu and first_arm is None:
            first_arm = now
    return first_arm, lows


def test_a_box_whose_ticks_are_not_punctual_never_arms():
    """A tick 2 ms or more after the one before (FRAME_LATE_TICK_MS) restarts the lead
    (F-R11a), so a box whose late ticks are not rare never gets through a lead and two frames,
    about 8 s, and never arms. It fails safe: CFG stays at its idle and the line says
    `announcing` (Task 12 review 1, M-3). Task 13 holds the platform to a figure for it. Ticks
    every 1 ms arm at the replay's end; ticks 1-3 ms apart, or every 2 ms, never drive CFG LOW in 30 s;
    1 ms ticks with a 2 ms gap on 1 % of them never arm in 60 s."""
    def every(gap):
        while True:
            yield gap

    def seeded(pick):
        rng = random.Random("wl-juicer punctuality")
        while True:
            yield pick(rng)

    assert _spacing_run(every(1), 12_000)[0] == FIRST_FRAME_MS + 2 * FRAME_MS   # F-R14: a replay
    assert _spacing_run(seeded(lambda r: r.randint(1, 3)), 30_000) == (None, 0)
    assert _spacing_run(every(2), 30_000) == (None, 0)
    assert _spacing_run(seeded(lambda r: 2 if r.random() < 0.01 else 1), 60_000)[0] is None
