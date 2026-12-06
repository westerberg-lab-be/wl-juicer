# tests/test_supervisor_tick.py
"""The supervisor's 1 ms tick (plan 2026-11-07, Task 1).

The tick plays the configuration frame from `now_ms`, a segment at a time, and measures every
duration as a modular difference of the 32-bit millisecond clock. It changes no policy:
`loop_step` decides what it decided in the old 50 ms pass, and "the next pass after the frame"
is now "the first tick at or after the frame's end"."""
import functools
import itertools
import random
from dataclasses import replace

import pytest

from wl_juicer.supervisor import (
    CONFIG_LEAD_MARGIN_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    MAX_T_FAULT_MS,
    BatteryMonitor,
    BuildInfo,
    FramePlayer,
    RawInputs,
    SupervisorState,
    config_frame,
    elapsed_ms,
    frame_segments,
    preset_from_samples,
    preset_from_serial,
    supervisor_tick,
)
from wl_juicer.witness import ConfigAnnouncement, Dose, Transition, decode, volume_ul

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
from tests.test_supervisor import DEC, DEC_MAX, OWN_1KHZ, cfg, kinds_of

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
    board = good_board()
    board.run(FIRST_FRAME_MS + FRAME_MS + 200)
    frame_ms = sum(int(d) for _, d in config_frame(cfg(1)))
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == FIRST_FRAME_MS + frame_ms


def test_tick_measures_durations_from_now_ms_not_tick_count():          # Review Focus 2
    # ticks at seeded-random spacing of 1-3 ms
    rng = random.Random(20261107)
    times = [0]
    # each segment can end up to 2 ms late, and the next is timed from that tick
    while times[-1] <= FRAME_MS + 3 * len(config_frame(cfg(1))):
        times.append(times[-1] + rng.randint(1, 3))
    timeline = cfg_net_at_ticks(times)
    changes = [t for (_, a), (t, b) in zip(timeline, timeline[1:]) if a != b]
    # Each segment's end is an edge. The last is the frame's own end, where the first tick at
    # or after it arms and returns the net HIGH (cfg_idle).
    durations = [int(d) for _, d in config_frame(cfg(1))]
    assert len(changes) == len(durations)
    # CHANGED BY PLAN 2026-11-07 TASK 7 FIX ROUND 1 (review 1 I-1, ruling F-R10): each segment
    # is timed from the tick that ended the one before, so a late tick lengthens the segment
    # it ends, by less than one tick spacing here, and never shortens the next. Before, each
    # edge was timed from the frame's start (0 <= seen - edge < 3), and a late tick shortened
    # the segment after it by its lateness. Counting ticks would make every segment 1-3 times
    # too long.
    played = [b - a for a, b in zip([times[0]] + changes, changes)]
    assert all(0 <= p - d < 3 for p, d in zip(played, durations)), (played, durations)


def test_a_frame_across_the_uint32_ms_wrap_plays_unchanged():          # Review Focus 1
    # The first frame starts FIRST_FRAME_MS after power-up, so this wraps 1000 ms into its lead.
    start = 2**32 - FIRST_FRAME_MS - 1000
    assert levels(start_ms=start) == levels(start_ms=0)
    # The supervisor really saw its clock wrap, 1000 ms into the frame's lead.
    board = good_board(start_ms=start)
    board.run(2**32 + FRAME_MS)
    assert [now for now, _, _ in board.ticks][1999:2001] == [MASK32, 0]
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == start + FIRST_FRAME_MS + FRAME_MS


def test_a_reset_mid_terminator_leaves_the_line_at_disarmed_idle_and_reannounces():
    # 50 ms into the 100 ms terminator: board.reset_mcu() floats the outputs (the board's pulls
    # give ARM_SW 0 and CFG net 1), and the state becomes at_power_up
    board = good_board()
    reset_ms = FIRST_FRAME_MS + FRAME_MS - 50
    board.run(reset_ms)
    assert witness_level_at(board, reset_ms) == 0          # on the terminator's LOW
    board.reset_mcu()
    assert (board.arm_net, board.cfg_net) == (0, 1)
    assert board.state == SupervisorState.at_power_up(reset_ms, vrefint_cal=VREFINT_CAL)
    board.run(reset_ms + BATTERY_FIRST_OK_MS + FRAME_MS + 500)
    assert witness_level_at(board, reset_ms + 1) == 1
    assert kinds_of(board.events(DEC_MAX)) == [
        "Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(board.events(DEC_MAX), DEC_MAX) == 0.0
    # After the reset the box announced again before it armed. The reset restarts the battery's
    # window from the reset (Task 5): it reads OK, and announces, 1000 ms after it.
    assert board.arm_writes == [(reset_ms + BATTERY_FIRST_OK_MS + FRAME_MS, 1)]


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
    long as the box stays disarmed."""
    board = scenario_board(name)
    bad = []
    for start, end in runs(board, 0):
        if end - start <= CONFIG_TERMINATOR_MS:
            continue
        held_from = start + CONFIG_TERMINATOR_MS
        withdrawn_inside = [t for t, level in board.arm_writes
                            if held_from < t < end and level == 0]
        if arm_level_at(board, held_from) != 1 or withdrawn_inside:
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


# ---------------------------------- plan 2026-11-07 Task 7 fix round 1: a late tick in a frame
# Task 7 review 1, I-1. Every segment used to be timed from the frame's start, so a stall of d
# ms that delayed the end of the last config pulse lengthened that pulse by d and shortened
# the tail by d. Wider than CONFIG_PULSE_MAX_MS, the pulse ended the scan, and the tail was
# judged alone: under DEC_MAX (T_fault 1400 ms) a 1450 - d ms HIGH from a LOW baseline was a
# 200 uL Dose from a 51 ms stall, 29 ms at the fast corner of DS12991's 0-85 C HSI16 row and
# 22 ms at the -40-85 C row's. RULING F-R10: re-anchor. Each segment is timed from the tick
# that ended the one before it, the tail included, so a stall lengthens the segment it falls
# in and never shortens a later one. Lengthening the tail alone was rejected: a longer stall
# still wins.

# Real ms per supervisor ms at DS12991 Rev 6 Table 38's HSI16 corners (p.55): fHSI16
# 15.88-16.08 MHz at 30 C and 3.0 V (-0.75/+0.5 %), drift over temperature -1/+1 % (0-85 C)
# or -2/+1.5 % (-40-85 C), drift over VDD -0.1/+0.05 %. A fast clock shortens every segment.
CLOCK_SCALES = {
    "fast -40-85C": 1 / 1.0205, "fast 0-85C": 1 / 1.0155, "nominal": 1.0,
    "slow 0-85C": 1 / 0.9815, "slow -40-85C": 1 / 0.9715,
}
# A stall of up to 103 ms is Task 13's bound on the gap between ticks; beyond it, to 300 ms.
STALLS_MS = list(range(1, 104)) + [110, 125, 150, 175, 200, 250, 300]
ALL_SHAPES = [(rev, air, flt, gen) for rev in (1, 2, 3, 4) for air in (False, True)
              for flt in (False, True) for gen in range(8)]


def frame_of(truth):
    rev, air, flt, gen = truth
    return frame_segments(config_frame(cfg(rev, air, flt), gen))


def play(truth, ticks_after):
    """The frame of `truth` as supervisor_tick plays it. Its first tick, at 0, starts it (what
    execute_actions leaves after an "emit" with nothing deferred); then it is ticked at the
    times ticks_after(segs) yields, until the frame has ended. Returns (segs, the played
    segments as (net level, ms))."""
    segs = frame_of(truth)
    s = replace(battery_settled_state(0), player=FramePlayer(segs, 0, ()), cfg_net=segs[0][0])
    changes, level = [0], segs[0][0]
    for t in ticks_after(segs):
        s, o = supervisor_tick(s, GOOD_RAW, t, BUILD)
        net = 1 - o.cfg_pulse_mcu
        if net != level:
            changes.append(t)
            level = net
        if s.player is None or s.player.segments is not segs:
            break                       # the frame has ended; the next has begun, or none
    else:
        raise AssertionError("the frame did not end")
    played = [(segs[i % len(segs)][0], b - a) for i, (a, b) in
              enumerate(zip(changes, changes[1:]))]
    return segs, played


def every_ms_but_a_stall(k, stall_ms):
    """Ticks every ms, except a stall of stall_ms: the tick that would end segment k, and the
    stall_ms - 1 after it, never run."""
    def ticks(segs):
        end_k = sum(ms for _, ms in segs[:k + 1])
        t = 1
        while True:
            if not end_k <= t < end_k + stall_ms:
                yield t
            t += 1
    return ticks


def only_where_segments_end(k, stall_ms):
    """The ticks of every_ms_but_a_stall that can change the line: one at each segment's
    end, segment k's stall_ms late, and one at each time a segment would end were the frame
    timed from its start (before ruling F-R10), so that a player that is not re-anchored
    shows it. Every other tick of a segment plays the level it already plays
    (test_a_late_tick_lengthens_only_the_segment_it_ends checks that the two agree)."""
    def ticks(segs):
        reanchored, nominal, t, u = [], [], 0, 0
        for i, (_, ms) in enumerate(segs):
            t += ms + (stall_ms if i == k else 0)
            u += ms
            reanchored.append(t)
            nominal.append(u)
        end_k = nominal[k]
        stalled = set(range(end_k, end_k + stall_ms))   # no tick runs in the stall
        yield from sorted(set(reanchored) | (set(nominal) - stalled))
    return ticks


def stretched(segs, k, stall_ms):
    return [(lvl, ms + (stall_ms if i == k else 0)) for i, (lvl, ms) in enumerate(segs)]


SHAPES_DENSE = [(1, False, False, 0), (3, False, True, 2), (4, True, True, 7)]


@pytest.mark.parametrize("truth", SHAPES_DENSE)
def test_a_late_tick_lengthens_only_the_segment_it_ends(truth):
    """Ticks every ms, and one stall in each segment in turn, ending it 1, 29, 51, 103 or 300
    ms late: that segment plays that much longer and every other plays its own width. The
    shortest frame, a 3-revolution one and the longest. The same frame ticked only where its
    segments end plays the same."""
    for k in range(len(frame_of(truth))):
        for stall in (1, 29, 51, 103, 300):
            segs, played = play(truth, every_ms_but_a_stall(k, stall))
            assert played == stretched(segs, k, stall), (truth, k, stall, played)
            assert play(truth, only_where_segments_end(k, stall))[1] == played


def record_of(played, scale):
    """The witness record of a played frame from an armed-LOW baseline at a clock scale; the
    line stays LOW after the terminator (ARM is asserted, DOSE_PULSE idles LOW)."""
    tr, t = [Transition(0.0, 0)], 1000.0
    for level, ms in played:
        tr.append(Transition(t, level))
        t += ms * scale
    return tr, t + 2000.0


@pytest.mark.parametrize("rev, gen", [(rev, gen) for rev in (1, 2, 3, 4) for gen in range(8)])
def test_no_late_tick_in_any_segment_of_any_frame_counts_a_dose(rev, gen):
    """Every frame (here, 4 of the 128 per case), every segment of it ended late by every
    stall in STALLS_MS, at every clock corner, under DEC_MAX, DEC and the box's own 1 kHz
    decoder: never a Dose, never any volume, never a wrong announcement."""
    n = 0
    for air, flt in itertools.product((False, True), (False, True)):
        truth = (rev, air, flt, gen)
        for k in range(len(frame_of(truth))):
            for stall in STALLS_MS:
                segs, played = play(truth, only_where_segments_end(k, stall))
                assert played == stretched(segs, k, stall), (truth, k, stall)
                for scale in CLOCK_SCALES.values():
                    tr, end = record_of(played, scale)
                    for dec in (DEC_MAX, DEC, OWN_1KHZ):
                        events = decode(tr, dec, record_end_ms=end)
                        assert volume_ul(events, dec) == 0.0, (truth, k, stall, scale, events)
                        assert not [e for e in events if isinstance(e, Dose)], events
                        assert not [a for a in events if isinstance(a, ConfigAnnouncement)
                                    and (a.revolutions_per_dose, a.air_sensor_fitted,
                                         a.float_switch_fitted,
                                         a.policy_generation) != truth], \
                            (truth, k, stall, scale, events)
                        n += 1
    assert n == sum(len(frame_of((rev, air, flt, gen))) for air, flt in
                    itertools.product((False, True), (False, True))) * len(STALLS_MS) * 15


@pytest.mark.parametrize("scale_name, stall_ms", [
    ("nominal", 51), ("fast 0-85C", 29), ("fast -40-85C", 22)])
def test_review_1s_stalled_last_pulse_forges_nothing(scale_name, stall_ms):
    """Review 1's forgeries, pinned: the last config pulse stalled by the smallest stall that
    forged 200 uL under DEC_MAX at that clock (hunt/stall.py), ticked every ms. The tail
    now plays its full 1450 ms after the late tick, a Fault under any decoder."""
    for truth in [(rev, air, flt, gen) for rev in (1, 4) for air in (False, True)
                  for flt in (False, True) for gen in (0, 7)]:
        segs = frame_of(truth)
        last = len(segs) - 3                      # ... last pulse, tail, terminator
        assert segs[last] == (0, 20) and segs[last + 1] == (1, CONFIG_LEAD_MS)
        _, played = play(truth, every_ms_but_a_stall(last, stall_ms))
        assert played[last] == (0, 20 + stall_ms) and played[last + 1] == (1, CONFIG_LEAD_MS)
        tr, end = record_of(played, CLOCK_SCALES[scale_name])
        for dec in (DEC_MAX, DEC, OWN_1KHZ):
            events = decode(tr, dec, record_end_ms=end)
            assert volume_ul(events, dec) == 0.0, (truth, dec, events)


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
