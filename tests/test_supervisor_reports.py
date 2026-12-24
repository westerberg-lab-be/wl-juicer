# tests/test_supervisor_reports.py
"""Reasons, `armed`, and the status line (plan 2026-11-07 Task 6).

The status line is one-way and informational. Each line says whether ARM is on (`armed`: the
gate open AND ARM_SW asserted, reading R1), and, while it is not, every reason it is withheld.
Lines go out at once on a change of (armed, why, cfg), never closer than 50 ms, and at least
every 1000 ms. Nothing on the line, and nothing the line's own bookkeeping holds, reaches ARM.

Step 1b: the first build (J8 empty, the bypass link set) ignores ABD_OUT whatever it reads."""
import functools
import itertools
import random
from dataclasses import replace

import pytest

from wl_xreward import status_link, supervisor
from wl_xreward.status_link import StatusReport, parse_status_line
from wl_xreward.supervisor import (
    OVERFLOW_CLR_MS,
    REASON_AIR,
    REASON_ANNOUNCING,
    REASON_BATTERY,
    REASON_FLOAT,
    REASON_GATE,
    REASON_NAMES,
    REASON_PRESET,
    REPORT_HEARTBEAT_MS,
    REPORT_MIN_SPACING_MS,
    ArmInputs,
    BuildInfo,
    OverflowMonitor,
    RawInputs,
    SupervisorState,
    TickOutputs,
    overflow_step,
    should_arm,
    supervisor_tick,
    withheld_by,
)
from wl_xreward.witness import ConfigAnnouncement, Dose, Fault, volume_ul

from tests.supervisor_board import (
    ARMED_MS,
    AWKWARD_ABD_OUT,
    BATTERY_FIRST_OK_MS,
    BYPASS_ARMED_MS,
    CHATTER_UNTIL_MS,
    FIRST_BUILD_DOSES_FROM_MS,
    FIRST_BUILD_GATE_OPENS_MS,
    OVERFLOW_AFTER_STUCK_MS,
    SCENARIOS,
    STUCK_FROM_MS,
    STUCK_UNTIL_MS,
    VREFINT_CAL,
    BoardModel,
    McuReset,
    adc_reading,
    cascade_read,
    first_build_held_low_or_toggled,
    pack_samples,
)
from tests.test_supervisor import DEC_MAX, OWN_1KHZ, kinds_of

MASK32 = 0xFFFF_FFFF
OWN_1KHZ_BYPASS = replace(OWN_1KHZ, air_sensor_fitted=False)
BUILD = BuildInfo(0, "0.0.0-test")

# The reason bits, written here from the plan rather than read from the module.
AIR, FLOAT, BATTERY, PRESET, GATE, ANNOUNCING, STALL = 1, 2, 4, 8, 16, 32, 64


@functools.cache
def scenario_board(name):
    """Each registered scenario, run once per worker. The tests below only read it."""
    return SCENARIOS[name]()


def parsed(board):
    """Every line the board's MCU sent, as (model ms, StatusReport)."""
    return [(t, parse_status_line(line)) for t, line in board.lines]


def first_line_at_or_after(board, t_ms):
    return next((t, rep) for t, rep in parsed(board) if t >= t_ms)


def line_times(board):
    return [t for t, _ in board.lines]


# ------------------------------------------------------------------ the reasons

def test_the_reason_bits_and_names_are_the_plans():
    assert (REASON_AIR, REASON_FLOAT, REASON_BATTERY, REASON_PRESET, REASON_GATE,
            REASON_ANNOUNCING) == (AIR, FLOAT, BATTERY, PRESET, GATE, ANNOUNCING)
    assert (supervisor.REASON_STALL, supervisor.REASON_LIMIT, supervisor.REASON_PRIME) == (64, 128, 256)
    assert REASON_NAMES == ("air", "float", "battery", "preset", "gate", "announcing", "stall", "limit",
                            "prime")
    assert (REPORT_HEARTBEAT_MS, REPORT_MIN_SPACING_MS) == (1000, 50)


PRESETS = (0, 1, 199, 200, 201, 400, 600, 800, 1000, 65535)


def every_arm_input():
    for abd, link, flt, steps, bat, gate, silent, within, press in itertools.product(
            (False, True), (False, True), (False, True), PRESETS, *((False, True),) * 5):
        yield ArmInputs(abd_out_high=abd, air_sensor_bypassed=link, reservoir_above_float=flt,
                        dip_preset_steps=steps, battery_ok=bat, gate_open=gate, gate_silent=silent,
                        doses_within_limit=within, press_within_limit=press)


def legal(steps):
    """1 to 4 revolutions of 200 full steps (spec 2.2.1), written here."""
    return steps % 200 == 0 and 1 <= steps // 200 <= 4


def test_should_arm_is_exactly_nothing_withheld():
    assert all(should_arm(i) == (withheld_by(i) == 0) for i in every_arm_input())


def test_withheld_by_names_each_refusal_and_never_announcing():
    for i in every_arm_input():
        want = ((AIR if i.abd_out_high and not i.air_sensor_bypassed else 0)
                | (FLOAT if not i.reservoir_above_float else 0)
                | (BATTERY if not i.battery_ok else 0)
                | (PRESET if not legal(i.dip_preset_steps) else 0)
                | (0 if i.gate_open else 64 if i.gate_silent else GATE)
                | (128 if not i.doses_within_limit else 0)
                | (256 if not i.press_within_limit else 0))
        assert withheld_by(i) == want, i
        assert not withheld_by(i) & ANNOUNCING


def test_air_is_a_reason_only_without_the_bypass_link():
    good = ArmInputs(abd_out_high=False, air_sensor_bypassed=False, reservoir_above_float=True,
                     dip_preset_steps=200, battery_ok=True, gate_open=True, gate_silent=False,
                     doses_within_limit=True, press_within_limit=True)
    assert withheld_by(good) == 0
    assert withheld_by(replace(good, abd_out_high=True)) == AIR
    assert withheld_by(replace(good, abd_out_high=True, air_sensor_bypassed=True)) == 0
    assert withheld_by(replace(good, air_sensor_bypassed=True)) == 0


# --------------------------------------------------- the line's timing and its sequence

def never_ok_board(*changes):
    """A board whose battery never reads OK (6.0 V), so the line's key changes only where a
    change below makes it."""
    board = BoardModel(None)
    board.at(0, vbat_mv=6000)
    for t, env in changes:
        board.at(t, **env)
    return board.run(4200)


def test_the_first_line_is_on_the_first_tick_with_seq_0():
    board = scenario_board("power_up_into_a_good_state")
    t, rep = parsed(board)[0]
    assert t == 0 and rep == StatusReport(
        seq=0, armed=False, why=BATTERY, vbat_mv=None, revs=0, ovf=0, gen=0, fw="0.0.0-test",
        cfg="1rev,air,float")


def test_a_change_is_reported_at_once_and_the_heartbeat_every_second():
    change_ms = 501                                          # the first tick to read it
    board = never_ok_board((change_ms - 0.5, dict(float_sw=1)))
    assert line_times(board)[:3] == [0, change_ms, change_ms + 1000]
    assert line_times(board) == [0, 501, 1501, 2501, 3501]
    assert [rep.why for _, rep in parsed(board)] == [BATTERY] + [FLOAT | BATTERY] * 4


def test_changes_inside_50_ms_wait_for_the_spacing_and_the_line_carries_every_reason():
    """Review 1, I-1 (ruling F-R7): a line's `why` is every reason since the last line, so the
    float that opened at 201 and closed at 211 is still on the line at 251, with the preset that
    went bad at 231; cfg is the latest. The next line, 50 ms on, has the reasons of now."""
    board = never_ok_board((200.5, dict(float_sw=1)),         # line at 201
                           (210.5, dict(float_sw=0)),         # 10 ms later: waits
                           (230.5, dict(dip=201)))            # and this joins it, at 251
    assert line_times(board)[:5] == [0, 201, 251, 301, 1301]
    assert [rep.why for _, rep in parsed(board)][:5] == [
        BATTERY, FLOAT | BATTERY, FLOAT | BATTERY | PRESET, BATTERY | PRESET, BATTERY | PRESET]
    assert parsed(board)[2][1].cfg == "bad:201"


def test_a_change_undone_inside_the_spacing_is_still_reported():
    """Review 1, I-1, inverted: a float open for 20 ms just after a heartbeat reaches the line at
    the spacing (1050), and the line after it (1100) says it has cleared."""
    board = never_ok_board((1000.5, dict(float_sw=1)), (1020.5, dict(float_sw=0)))
    assert line_times(board)[:5] == [0, 1000, 1050, 1100, 2100]
    assert [rep.why for _, rep in parsed(board)][:5] == [
        BATTERY, BATTERY, FLOAT | BATTERY, BATTERY, BATTERY]


def test_a_1_ms_gate_closure_that_withdrew_arm_is_named_on_the_next_line():
    """Review 1, I-1: in gate_closing_just_after_arm_for_1_ms the box arms, a 1 ms closure
    withdraws ARM_SW, and the box re-announces. The line after the withdrawal names the gate."""
    board = scenario_board("gate_closing_just_after_arm_for_1_ms")
    withdrawn = next(t for t, lvl in board.arm_writes if lvl == 0)
    t, rep = first_line_at_or_after(board, withdrawn)
    assert t - withdrawn <= REPORT_MIN_SPACING_MS
    assert rep.armed is False and rep.why & GATE


def test_a_2_ms_float_bounce_that_withdrew_arm_is_named_on_the_next_line():
    """Review 1, I-1 (the reviewer's transient.py): armed, a 2 ms float bounce 11 ms after a
    heartbeat withdraws ARM for a re-announcement; the next line names the float."""
    heartbeat = [t for t, _ in BoardModel(None).run(ARMED_MS + 1100).lines if t > ARMED_MS][-1]
    board = BoardModel(None)
    board.at(heartbeat + 10.5, float_sw=1)
    board.at(heartbeat + 12.5, float_sw=0)
    board.run(heartbeat + 4000)
    withdrawn = next(t for t, lvl in board.arm_writes if lvl == 0)
    assert withdrawn == heartbeat + 11
    t, rep = first_line_at_or_after(board, withdrawn)
    assert t - withdrawn <= REPORT_MIN_SPACING_MS
    assert rep.armed is False and rep.why & FLOAT


def test_a_reason_before_a_brief_arm_survives_it_to_the_next_line():
    """I-1 across an arm no line reported. During the frame a float bounce forces a line at
    ARMED_MS - 40; air reads for 1 ms at ARMED_MS - 20; the box arms at ARMED_MS, and a 1 ms gate
    closure withdraws ARM on the next tick, all before the next line is due. The air held on a
    disarmed tick since the last line, so that line names it with the gate (the armed tick
    between them does not clear the collection; only a line does)."""
    board = BoardModel(None)
    board.at(ARMED_MS - 40.5, float_sw=1)
    board.at(ARMED_MS - 39.5, float_sw=0)
    board.at(ARMED_MS - 20.5, abd_out=1)
    board.at(ARMED_MS - 19.5, abd_out=0)
    board.at(ARMED_MS + 0.5, gate=0)
    board.at(ARMED_MS + 1.5, gate=1)
    board.run(ARMED_MS + 1500)
    assert board.arm_writes[:2] == [(ARMED_MS, 1), (ARMED_MS + 1, 0)]
    after = [(t, rep) for t, rep in parsed(board) if t > ARMED_MS - 100]
    assert [t for t, _ in after][:3] == [ARMED_MS - 40, ARMED_MS + 10, ARMED_MS + 60]
    assert after[0][1].why == FLOAT | ANNOUNCING
    assert after[1][1].why == AIR | GATE | ANNOUNCING and not after[1][1].armed
    assert after[2][1].why == ANNOUNCING


def test_chatter_at_tick_rate_is_coalesced_with_contiguous_seq():       # Review Focus 3
    board = scenario_board("a_float_switch_chattering_at_the_tick_rate")
    times = line_times(board)
    seqs = [rep.seq for _, rep in parsed(board)]
    assert min(b - a for a, b in zip(times, times[1:])) >= 50
    assert seqs == list(range(len(seqs)))
    # The chatter reaches the line: every disarmed line while it lasts names the float, though
    # half the ticks read it closed.
    chatter = [rep for t, rep in parsed(board) if 0 < t < CHATTER_UNTIL_MS and not rep.armed]
    assert len(chatter) >= 6 and all(rep.why & FLOAT for rep in chatter)
    expected_latest_mask = FLOAT                 # open from CHATTER_UNTIL_MS, the frame over
    assert parsed(board)[-1][1].why == expected_latest_mask
    assert board.t - times[-1] <= REPORT_HEARTBEAT_MS


def test_seq_wraps_at_2_32():
    s = replace(SupervisorState.at_power_up(0, vrefint_cal=VREFINT_CAL), report_seq=MASK32)
    raw = RawInputs(abd_out=0, float_sw=0, bypass=1,
                    preset_samples=pack_samples(cascade_read(200)), vbat_raw=0, vrefint_raw=0,
                    gate=1, step_count=0, tube_button=1, queue_overflow=0)
    seqs = []
    for now in range(2001):
        s, out = supervisor_tick(s, raw, now, BUILD)
        if out.report is not None:
            seqs.append((now, parse_status_line(out.report).seq))
    assert seqs == [(0, MASK32), (1000, 0), (2000, 1)]


def test_the_heartbeat_is_timed_across_the_32_bit_ms_wrap():          # Review Focus 1
    start = 2**32 - 500
    s = SupervisorState.at_power_up(start, vrefint_cal=VREFINT_CAL)
    raw = RawInputs(abd_out=0, float_sw=0, bypass=1,
                    preset_samples=pack_samples(cascade_read(200)), vbat_raw=0, vrefint_raw=0,
                    gate=1, step_count=0, tube_button=1, queue_overflow=0)
    sent = []
    for k in range(2501):
        s, out = supervisor_tick(s, raw, (start + k) & MASK32, BUILD)
        if out.report is not None:
            sent.append(k)
    assert sent == [0, 1000, 2000]


def test_a_late_tick_sends_the_heartbeat_it_owes_and_times_the_next_from_itself():  # RF 2
    s = SupervisorState.at_power_up(0, vrefint_cal=VREFINT_CAL)
    raw = RawInputs(abd_out=0, float_sw=0, bypass=1,
                    preset_samples=pack_samples(cascade_read(200)), vbat_raw=0, vrefint_raw=0,
                    gate=1, step_count=0, tube_button=1, queue_overflow=0)
    sent = []
    for now in list(range(0, 990)) + list(range(1090, 2200)):       # 100 ms without a tick
        s, out = supervisor_tick(s, raw, now, BUILD)
        if out.report is not None:
            sent.append(now)
    assert sent == [0, 1090, 2090]


def test_an_mcu_reset_restarts_seq_at_0_on_its_first_tick():
    board = BoardModel(None)
    board.run(ARMED_MS + 500)
    before = len(board.lines)
    board.reset_mcu()
    board.run(ARMED_MS + 2500)
    after = parsed(board)[before:]
    assert after[0][0] == ARMED_MS + 501 and after[0][1].seq == 0
    assert [rep.seq for _, rep in after] == list(range(len(after)))
    assert after[0][1].why == BATTERY and after[0][1].armed is False


# ------------------------------------------------------------- `armed`, and announcing

def test_armed_reads_the_gate_not_just_arm_sw():
    prime_ms = ARMED_MS + 500.5
    board = BoardModel(None)
    board.prime_or_purge(prime_ms, prime_ms + 1000)
    board.run(prime_ms + 1500)
    # Since Step 9t's shorter terminator a heartbeat falls 10 ms before the arm, so the arm's own
    # line waits out the 50 ms spacing.
    armed_line_time, armed_line = first_line_at_or_after(board, ARMED_MS)
    assert armed_line.armed is True and armed_line_time - ARMED_MS <= 50
    first_line_time, r = first_line_at_or_after(board, prime_ms)   # PRIME pressed while armed
    assert r.armed is False and r.why == REASON_GATE and first_line_time - prime_ms <= 50


def test_announcing_is_a_reason_while_a_frame_plays():
    board = scenario_board("power_up_into_a_good_state")
    during = [(t, rep) for t, rep in parsed(board) if BATTERY_FIRST_OK_MS <= t < ARMED_MS]
    # the first tick's line, the change 50 ms later, then a heartbeat a second until the arm
    # (three heartbeats since plan 2026-11-07 Task 7 lengthened the frame; two before). The
    # replay starts without a line: the line's content does not change there.
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only its replay arms.
    # Seven heartbeats, through the first frame and its replay (three before).
    heartbeats = list(range(BATTERY_FIRST_OK_MS + 1050, ARMED_MS, 1000))
    assert len(heartbeats) == 7
    assert [t for t, _ in during] == [BATTERY_FIRST_OK_MS, BATTERY_FIRST_OK_MS + 50] + heartbeats
    # The frame's first tick is the battery's first OK tick, so its line also names the battery,
    # which held on every tick since the last line (I-1); 50 ms later the line has only the frame.
    assert during[0][1].why == REASON_BATTERY | REASON_ANNOUNCING
    for _, line_during_frame in during[1:]:
        assert line_during_frame.why == REASON_ANNOUNCING and not line_during_frame.armed
    t, armed_line = first_line_at_or_after(board, ARMED_MS)
    # the last heartbeat came 10 ms before the arm (Step 9t), so this line waits out the spacing
    assert t == heartbeats[-1] + 50 and armed_line.armed is True and armed_line.why == 0


# -------------------------------- the every-tick invariant, over every registered scenario

@functools.cache
def dip_words():
    """The DIP word behind each 16-sample read, from the board's cascade model."""
    return {pack_samples(cascade_read(w)): w for w in range(1 << 16)}


@functools.cache
def silent_ticks(name):
    """The ticks whose closed gate is a stall's (Step 9u), from the whole run at once: closed for 10 ms
    or more, no STEP edge since but one on the second tick. A closure ends at the third open tick in a
    row; an MCU reset starts afresh."""
    out, start, opened, moved, hw = set(), None, 0, False, 0
    for k, entry in enumerate(scenario_board(name).ticks):
        if isinstance(entry, McuReset):
            start, opened, moved, hw = None, 0, False, 0
            continue
        now, raw, _ = entry
        new, hw = (raw.step_count - hw) & 0xFFFF, raw.step_count
        if start is None:
            if raw.gate == 0:
                start, second, opened, moved = now, k + 1, 0, False
            continue
        opened = opened + 1 if raw.gate else 0
        if opened == 3:
            start = None
            continue
        moved |= new > (k == second)
        if raw.gate == 0 and not moved and (now - start) & MASK32 >= 10:
            out.add(k)
    return out


def independent_reasons(raw, s, stalled):
    """Every reason to withhold ARM on this tick, from the raw levels as the sheets define them
    (written here, not taken from the module), the battery monitor's `ok` after it, and whether the
    tick is one of silent_ticks'. No scenario trips the dose limit."""
    assert not s.limit.latched
    steps = dip_words()[raw.preset_samples]
    return ((AIR if raw.abd_out == 1 and raw.bypass == 1 else 0)    # H = air; link absent = H
            | (FLOAT if raw.float_sw == 1 else 0)                  # open (low reservoir) = H
            | (BATTERY if not s.battery.ok else 0)
            | (PRESET if not legal(steps) else 0)
            | ((STALL if stalled else GATE) if raw.gate == 0 else 0))


def independent_cfg(raw):
    steps = dip_words()[raw.preset_samples]
    if not legal(steps):
        return f"bad:{steps}"
    return f"{steps // 200}rev,{'noair' if raw.bypass == 0 else 'air'},float"


def replay_states(board, perturb=None):
    """Re-run supervisor_tick over the inputs the board fed it, re-initialising at every
    McuReset, and yield (index into board.ticks, now, raw, state after, outputs) per tick.
    `perturb(state)`, if given, rewrites the state before each tick."""
    s = SupervisorState.at_power_up(board.start_ms & MASK32, stored_revs=board.stored_revs,
                                    vrefint_cal=board.vrefint_cal)
    for k, entry in enumerate(board.ticks):
        if isinstance(entry, McuReset):
            s = SupervisorState.at_power_up(entry.now_ms, stored_revs=entry.stored_revs,
                                            vrefint_cal=board.vrefint_cal, kept=entry.kept)
            continue
        now, raw, _ = entry
        if perturb is not None:
            s = perturb(s)
        s, out = supervisor_tick(s, raw, now, board.build)
        yield k, now, raw, s, out


@functools.cache
def every_tick(name):
    """The scenario replayed with a line forced on every tick (heartbeat and spacing 1 ms), so
    the line's content can be checked on every tick, not only where one was sent."""
    board = scenario_board(name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(supervisor, "REPORT_HEARTBEAT_MS", 1)
        mp.setattr(supervisor, "REPORT_MIN_SPACING_MS", 1)
        return [(k, now, raw, s, out, parse_status_line(out.report))
                for k, now, raw, s, out in replay_states(board)]


def outputs_but_the_line(out):
    return (out.arm_sw_mcu, out.cfg_pulse_mcu, out.overflow_clr_mcu, out.motor_cut_mcu, out.kept,
            out.persist_revs)


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_tick_reports_every_reason_and_none_while_arm_is_on(name):
    """On every tick: `armed` is the gate AND ARM_SW. While ARM is on, no reason is reported, and
    none holds (the battery included). While it is off, every reason that holds is reported, no
    other, and `announcing` exactly while a frame plays, an arm is pending, or nothing else
    withholds it (the box announces on the next tick); so a disarmed line always has a reason."""
    board = scenario_board(name)
    logged = {k: entry[2] for k, entry in enumerate(board.ticks)
              if not isinstance(entry, McuReset)}
    bad = []
    for k, now, raw, s, out, rep in every_tick(name):
        assert outputs_but_the_line(out) == outputs_but_the_line(logged[k]), (name, now)
        armed = out.arm_sw_mcu == 1 and raw.gate == 1
        reasons = independent_reasons(raw, s, k in silent_ticks(name))
        announcing = not armed and (s.player is not None or s.loop.pending_arm or reasons == 0)
        want_why = 0 if armed else reasons | (ANNOUNCING if announcing else 0)
        if (rep.armed != armed or rep.why != want_why or (armed and reasons)
                or (not armed and rep.why == 0)
                or (out.arm_sw_mcu == 1 and not s.battery.ok)
                or rep.cfg != independent_cfg(raw)):
            bad.append((now, rep.armed, rep.why, armed, reasons, rep.cfg))
    assert bad == [], f"{name}: {bad[:5]}"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_line_carries_the_monitors_figures_and_the_build(name):
    board = scenario_board(name)
    for _, now, raw, s, out, rep in every_tick(name):
        vbat = s.battery.filtered_mv
        assert rep.vbat_mv == (None if vbat is None else vbat // 10 * 10), (name, now)
        assert (rep.revs, rep.ovf, rep.ovf_stuck) == (s.revs.revs, s.overflow.count,
                                                      s.overflow.stuck), (name, now)
        assert (rep.gen, rep.fw) == (board.build.policy_generation, board.build.fw_version)


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_the_lines_sent_are_the_every_tick_lines_on_the_plans_cadence(name):
    """The lines the board saw: one per tick that sent one, each with that tick's content, its
    `why` the OR of every tick's since the last line (0 while armed); seq from 0 at power-up and
    at every reset, +1 a line; the first on the first tick; never closer than 50 ms, never
    further than 1000 ms; sent exactly where the send rule says; and every reason the last line
    did not name on a line within 50 ms that names it, unless that line reports ARM on."""
    board = scenario_board(name)
    forced = {k: rep for k, _, _, _, _, rep in every_tick(name)}
    segments, current = [], None
    for k, entry in enumerate(board.ticks):
        if isinstance(entry, McuReset) or current is None:
            current = []
            segments.append(current)
            if isinstance(entry, McuReset):
                continue
        now, _, out = entry
        current.append((k, now, out.report))
    assert [(t & MASK32, line) for t, line in board.lines] == [
        (now, line) for seg in segments for _, now, line in seg if line is not None]
    for seg in segments:
        sent = [(k, now, parse_status_line(line)) for k, now, line in seg if line is not None]
        assert sent[0][0] == seg[0][0], f"{name}: no line on the first tick"
        assert [rep.seq for _, _, rep in sent] == list(range(len(sent)))
        prev = seg[0][0] - 1
        for k, now, rep in sent:
            union = 0
            for j in range(prev + 1, k + 1):
                union |= forced[j].why
            want_why = 0 if forced[k].armed else union
            assert replace(rep, seq=0) == replace(forced[k], seq=0, why=want_why), (name, now)
            prev = k
        gaps = [b - a for (_, a, _), (_, b, _) in zip(sent, sent[1:])]
        # CHANGED BY PLAN 2026-11-07 TASK 7 FIX ROUND 1b: a stall (no tick runs) can cover
        # the heartbeat's due time, and no line can go out until a tick runs. So a gap may
        # pass REPORT_HEARTBEAT_MS only when no tick ran from its due time to the line: the
        # line went out on the first tick that could send it (a_stall_storm_through_the_first_
        # frame). Without stalls, every gap is at most REPORT_HEARTBEAT_MS, as before.
        ticks = [now for _, now, _ in seg]
        late = [(a, b) for (_, a, _), (_, b, _) in zip(sent, sent[1:])
                if b - a > REPORT_HEARTBEAT_MS
                and [t for t in ticks if a + REPORT_HEARTBEAT_MS <= t < b]]
        assert all(REPORT_MIN_SPACING_MS <= g for g in gaps) and not late, (name, gaps, late)
        assert seg[-1][1] - sent[-1][1] < REPORT_HEARTBEAT_MS
        # The send rule, tick by tick, on the every-tick states: a line on the first tick; then
        # once 50 ms have passed since the last line, when the state now (armed, reasons, cfg)
        # differs from what that line said, or a reason it did not name has held since it (ARM
        # off); and whenever 1000 ms have.
        said, said_t, union = None, None, 0
        for k, now, line in seg:
            f = forced[k]
            union |= f.why
            if said is None:
                due = True
            else:
                since = (now - said_t) & MASK32
                changed = ((f.armed, f.why, f.cfg) != said
                           or (not f.armed and union & ~said[1]))
                due = since >= REPORT_HEARTBEAT_MS or (since >= REPORT_MIN_SPACING_MS
                                                       and bool(changed))
            assert (line is not None) == due, (name, now, due)
            if line is not None:
                rep = parse_status_line(line)
                said, said_t, union = (rep.armed, rep.why, rep.cfg), now, 0
        # And a reason the last line did not name reaches a line within 50 ms that names it,
        # unless that line reports ARM on.
        said_why = None
        for j, now, line in seg:
            if said_why is not None and forced[j].why & ~said_why:
                later = [(t, rep) for k, t, rep in sent if k >= j]
                if not later:                   # the run ended before the line was due
                    assert seg[-1][1] - now < REPORT_MIN_SPACING_MS, (name, now)
                else:
                    t, rep = later[0]
                    assert t - now <= REPORT_MIN_SPACING_MS, (name, now)
                    assert rep.armed or rep.why & forced[j].why == forced[j].why, (name, now)
            if line is not None:
                said_why = parse_status_line(line).why


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_reason_on_a_disarmed_tick_is_on_the_first_line_at_or_after_it(name):
    """Review 1, I-1 (ruling F-R7), on every tick: each reason that held on a disarmed tick,
    by the independent reading of the raw levels, is named by the first line the box sent at or
    after that tick. The one exception is a line that reports ARM on, which names no reason:
    then each reason must have been on the line before the tick, or the arm must have come
    within REPORT_MIN_SPACING_MS of it (the next line was not yet due)."""
    board = scenario_board(name)
    sent = {}
    for k, entry in enumerate(board.ticks):
        if not isinstance(entry, McuReset) and entry[2].report is not None:
            sent[k] = parse_status_line(entry[2].report)
    missing, pending, before = [], [], 0
    for k, now, raw, s, out, _ in every_tick(name):
        if k > 0 and isinstance(board.ticks[k - 1], McuReset):
            pending, before = [], 0                       # a reset: nothing pending survives it
        if not (out.arm_sw_mcu == 1 and raw.gate == 1):
            pending.append((now, independent_reasons(raw, s, k in silent_ticks(name)), before))
        if k in sent:
            line = sent[k]
            for t, reasons, prev_why in pending:
                if line.why & reasons == reasons:
                    continue
                if line.armed and (prev_why & reasons == reasons
                                   or now - t <= REPORT_MIN_SPACING_MS):
                    continue
                missing.append((t, reasons, now, line.why))
            pending, before = [], line.why
    assert missing == [], f"{name}: {missing[:5]}"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_nothing_on_the_status_line_can_change_arm(name, monkeypatch):
    """The line is one-way. Replayed with its bookkeeping scrambled before every tick (seq, the
    last line's time and key, the reasons collected since it) and every line replaced by random
    bytes, every tick drives ARM_SW, CFG_PULSE and the overflow clear, and requests a persist,
    exactly as logged."""
    board = scenario_board(name)
    want = [outputs_but_the_line(e[2]) for e in board.ticks if not isinstance(e, McuReset)]
    rng = random.Random(f"one-way:{name}")
    monkeypatch.setattr(supervisor, "format_status_line",
                        lambda rep: bytes(rng.randrange(256) for _ in range(rng.randrange(1, 9))))
    keys = [None, (True, 0, "1rev,air,float"), (False, 63, "bad:0"), (False, 4, "x")]

    def scramble(s):
        return replace(s, report_seq=rng.randrange(2**32),
                       last_report_ms=rng.choice([None, rng.randrange(2**32)]),
                       last_report_key=rng.choice(keys), report_seen=rng.randrange(64))
    got = [outputs_but_the_line(out) for *_, out in replay_states(board, scramble)]
    assert got == want


def test_the_supervisor_has_no_receive_path():
    """Nothing the MCU reads comes from the link: RawInputs is the board's levels, and the line
    is only ever an output. (Step 9e added the two pack conversions, PA1 and PA7: board levels.
    Task 15 added log_unsaved: the platform's own record that its last flash append failed, not
    a level and not from the link. Step 9u added request_count: PA8's timer, a board level.)"""
    assert set(RawInputs.__dataclass_fields__) == {
        "abd_out", "float_sw", "bypass", "preset_samples", "vbat_raw", "vrefint_raw", "gate",
        "step_count", "tube_button", "queue_overflow", "pack_a_raw", "pack_b_raw", "log_unsaved",
        "request_count"}
    assert set(TickOutputs.__dataclass_fields__) == {
        "arm_sw_mcu", "cfg_pulse_mcu", "overflow_clr_mcu", "motor_cut_mcu", "kept", "persist_revs",
        "report"}


def test_every_policy_limit_fits_the_line():
    """Review 1, M-1. The tick formats its line after deciding ARM, and a field outside the
    codec's range would raise there and lose that tick's outputs. So each limit the policy can
    put on the line is held inside the format's own: raising one past it fails here."""
    assert supervisor.VBAT_MAX_MV <= status_link.VBAT_LINE_MAX_MV      # filtered_mv <= the max
    assert (1 << supervisor.DIP_WORD_BITS) - 1 <= status_link.DIP_WORD_MAX
    for revolutions in range(supervisor.MIN_REVOLUTIONS, supervisor.MAX_REVOLUTIONS + 1):
        for air in (True, False):
            cfg = status_link.config_text(
                supervisor.JuicerConfig(revolutions, 300.0, 0.0, air, True), revolutions * 200)
            StatusReport(seq=0, armed=True, why=0, vbat_mv=supervisor.VBAT_MAX_MV,
                         revs=supervisor.U32_MAX, ovf=supervisor.U32_MAX, gen=7,
                         fw="x" * status_link.FW_VERSION_MAX_LEN, cfg=cfg, ovf_stuck=True)
    StatusReport(seq=0, armed=False, why=511, vbat_mv=None, revs=0, ovf=0, gen=0, fw="0",
                 cfg=status_link.config_text(None, (1 << supervisor.DIP_WORD_BITS) - 1))


def test_the_build_must_fit_the_line():
    for gen, fw in ((8, "1.0.0"), (-1, "1.0.0"), (0, ""), (0, "1.0 beta"), (0, "x" * 33)):
        with pytest.raises(ValueError):
            BuildInfo(gen, fw)


# ------------------------------------------- H-4: a latch still set after its clear ends

def test_a_latch_still_set_on_the_tick_its_clear_ends_is_stuck_not_another_overflow():
    o = OverflowMonitor.at_power_up()
    seen = []
    for now in range(20):
        o, clear = overflow_step(o, now < 12, now)          # set from tick 0, falls at 12
        seen.append((now, o.count, clear, o.stuck))
    assert [x for x in seen if x[0] < OVERFLOW_CLR_MS] == [
        (t, 1, True, False) for t in range(OVERFLOW_CLR_MS)]
    assert all((c, clr, st) == (1, False, True) for t, c, clr, st in seen
               if OVERFLOW_CLR_MS <= t < 12)
    assert all((c, clr, st) == (1, False, False) for t, c, clr, st in seen if t >= 12)
    o, clear = overflow_step(o, True, 20)                    # a new set after it fell
    assert (o.count, clear, o.stuck) == (2, True, False)


def test_a_latch_the_clear_resets_is_never_stuck():
    board = scenario_board("three_overflows_while_armed_and_dosing")
    reps = [rep for _, rep in parsed(board)]
    assert not any(rep.ovf_stuck for rep in reps) and reps[-1].ovf == 3


def test_a_latch_stuck_set_is_reported_on_the_line_and_counted_once():
    board = scenario_board("overflow_latch_stuck_set_while_armed")
    reps = parsed(board)
    during = [rep for t, rep in reps if STUCK_FROM_MS + OVERFLOW_CLR_MS <= t < STUCK_UNTIL_MS]
    assert during and all(rep.ovf == 1 and rep.ovf_stuck for rep in during)
    assert b" ovf=1,stuck " in board.lines[[t for t, _ in reps].index(
        next(t for t, _ in reps if t >= STUCK_FROM_MS + OVERFLOW_CLR_MS))][1]
    after = [rep for t, rep in reps if STUCK_UNTIL_MS <= t < OVERFLOW_AFTER_STUCK_MS]
    assert after and all(rep.ovf == 1 and not rep.ovf_stuck for rep in after)
    assert reps[-1][1].ovf == 2 and not reps[-1][1].ovf_stuck
    assert board.arm_writes == [(BYPASS_ARMED_MS, 1)]               # ARM never withdrawn


# ------------------------------------------------ H-5: the battery figure on the line

def test_vbat_is_none_until_the_first_window_then_its_figure():
    board = scenario_board("power_up_into_a_good_state")
    reps = parsed(board)
    assert all(rep.vbat_mv is None for t, rep in reps if t < BATTERY_FIRST_OK_MS)
    want = board.state.battery.filtered_mv // 10 * 10
    assert all(rep.vbat_mv == want for t, rep in reps if t >= BATTERY_FIRST_OK_MS)
    assert 7380 <= want <= 7400


def test_packs_are_reported_filtered_as_vbat_and_never_move_arm():
    """Step 9e (R-L56 9): `packs=` is reporting only. Each pack is filtered as VBAT is; pulling
    pack B, or a pack A below the off threshold, changes its figure and nothing else. An absent
    pack does not read 0.00: controller and FET leakage into its ~40k string leaves up to about
    1.55 V at 66 C with the LTC4414 (Step 9m fix round 1, ruling R-L76; tests/test_power_path.py
    computes it), modelled here at that bound; the contract is "below 3.00 V" (1.00 V until
    R-L76). The supervisor applies no threshold: it reports raw volts either way."""
    base = BoardModel(None)
    base.at(0, pack_a_mv=8100, pack_b_mv=7400)
    base.run(ARMED_MS + 2000)
    reps = parsed(base)
    assert all(rep.pack_a_mv is None and rep.pack_b_mv is None
               for t, rep in reps if t < BATTERY_FIRST_OK_MS)
    late = [rep for t, rep in reps if t >= BATTERY_FIRST_OK_MS]
    assert late and all(rep.pack_a_mv == base.state.packs[0].filtered_mv // 10 * 10
                        and rep.pack_b_mv == base.state.packs[1].filtered_mv // 10 * 10
                        for rep in late)
    assert 8080 <= late[-1].pack_a_mv <= 8100 and 7380 <= late[-1].pack_b_mv <= 7400
    other = BoardModel(None)
    other.at(0, pack_a_mv=6000, pack_b_mv=1550)         # pack B absent: leakage only, hot
    other.run(ARMED_MS + 2000)
    assert other.arm_writes == base.arm_writes and other.arm_writes
    assert 1500 <= parsed(other)[-1][1].pack_b_mv < 3000 and parsed(other)[-1][1].pack_a_mv < supervisor.VBAT_OFF_MV
    assert [(t, rep.armed, rep.why, rep.vbat_mv) for t, rep in parsed(other)] == \
        [(t, rep.armed, rep.why, rep.vbat_mv) for t, rep in reps]


def test_vbat_is_held_through_a_burst_and_can_be_stale():
    """The figure is the last full window's: a sustained 4/s burst has no rested tick, so it
    holds at 7.00 V though the pack rests at 6.9 V from half a second into the burst."""
    board = scenario_board("a_sustained_4_per_s_burst_on_a_7000_mv_battery")
    late = [rep for t, rep in parsed(board) if t >= BYPASS_ARMED_MS + 1700]
    assert late and all(rep.vbat_mv == 7000 for rep in late)


def test_vbat_is_none_after_an_unread_window():
    board = scenario_board("vrefint_lost_mid_session_on_a_5_v_pack")
    reps = parsed(board)
    # the window [10000, 11000) is unread ([6000, 7000) until Task 7 fix round 3 moved the event
    # by four windows, F-R14; 5000 until plan 2026-11-07 Task 7 moved it)
    assert all(7380 <= rep.vbat_mv <= 7400 for t, rep in reps if 1000 <= t < 11000)
    after = [rep for t, rep in reps if t >= 11000]
    assert after and all(rep.vbat_mv is None and rep.why & BATTERY for rep in after)
    assert after[0].armed is False


# ---------------------------------------- Step 1b: the first build, unfitted and bypassed

FIRST_BUILD_SESSIONS = {"first_build_twenty_doses_at_4_per_s": (20, 2),
                        "first_build_eight_doses_at_1_per_s": (8, 16)}


@pytest.mark.parametrize("name", sorted(FIRST_BUILD_SESSIONS))
def test_quiet_is_held_from_each_doses_start_to_50_ms_after_its_end(name):
    """Task 4 re-review N-2, before ABD_OUT is driven from it: QUIET is 1 on exactly the ticks
    in [start, start + 200 + 50) of some dose, and 0 on every other. At 4/s these windows meet:
    each hold ends on the instant the next dose starts (QUIET is the OR of the two,
    gen_juicer_sequencer.py:1224)."""
    board = scenario_board(name)
    n_doses, _ = FIRST_BUILD_SESSIONS[name]
    windows = [(start, start + 200 * n + 50) for start, n in board.doses]
    assert len(windows) == n_doses
    wrong = [(t, q) for t, q in board.script.quiet
             if q != int(any(a <= t < b for a, b in windows))]
    assert wrong == []
    assert sum(q for _, q in board.script.quiet) == n_doses * 250


@pytest.mark.parametrize("name", sorted(FIRST_BUILD_SESSIONS))
def test_the_first_build_arms_and_doses_while_abd_out_follows_quiet(name):
    board = scenario_board(name)
    n_doses, n_toggles = FIRST_BUILD_SESSIONS[name]
    assert board.arm_writes == [(BYPASS_ARMED_MS, 1)]            # armed, and never withdrawn
    levels = [raw.abd_out for _, raw, _ in board.ticks]          # one tick a ms from 0
    armed_levels = levels[BYPASS_ARMED_MS:]
    assert sum(1 for a, b in zip(armed_levels, armed_levels[1:]) if a != b) == n_toggles
    first_dose = int(board.doses[0][0])
    assert levels[:first_dose] == [1] * first_dose               # air until the first dose
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only its replay arms.
    anns = [e for e in board.events(DEC_MAX) if isinstance(e, ConfigAnnouncement)]
    assert len(anns) == 2 and not any(a.air_sensor_fitted for a in anns)
    ev = board.events(OWN_1KHZ_BYPASS)
    assert len([e for e in ev if isinstance(e, Dose)]) == n_doses
    assert volume_ul(ev, OWN_1KHZ_BYPASS) == n_doses * 50.0
    reps = parsed(board)
    assert all(not rep.why & AIR and rep.cfg == "1rev,noair,float" for _, rep in reps)
    assert all(rep.armed and rep.why == 0 for t, rep in reps if t >= BYPASS_ARMED_MS)


@pytest.mark.parametrize("shape", ["awkward", "every_tick"])
def test_abd_out_changing_at_awkward_moments_is_ignored_under_the_link(shape):
    """In the lead, among the pulses, in the tail and on the arming tick (or on every tick):
    the line is the one ABD_OUT held L makes, event for event, and the arm lands on the same
    tick."""
    held_low = first_build_held_low_or_toggled()
    if shape == "awkward":
        board = scenario_board("first_build_abd_out_toggled_at_awkward_moments")
        assert {t for t, _ in AWKWARD_ABD_OUT} >= {BYPASS_ARMED_MS - 0.5}
    else:
        board = BoardModel(lambda b: b.env.update(abd_out=int(b.t) % 2))
        board.at(0, bypass=0)
        board.run(BYPASS_ARMED_MS + 1000)
    arming_tick = next(raw for now, raw, _ in board.ticks if now == BYPASS_ARMED_MS)
    assert shape != "awkward" or arming_tick.abd_out == 1
    assert held_low.arm_writes == [(BYPASS_ARMED_MS, 1)]
    assert board.arm_writes == held_low.arm_writes
    assert board.tr == held_low.tr
    assert board.events(DEC_MAX) == held_low.events(DEC_MAX)
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only its replay arms.
    assert kinds_of(board.events(DEC_MAX)) == ["Fault", "ConfigAnnouncement"] * 2
    assert [rep for _, rep in parsed(board)] == [rep for _, rep in parsed(held_low)]


def test_the_status_line_under_the_link_and_with_it_removed():
    """Parent spec 12's bench control in miniature, on the same board: with the link, no line
    reports air whatever ABD_OUT reads, cfg says noair, and the box arms; with it removed, the
    first line after the gate opens reports air, and the box never arms."""
    linked = scenario_board("first_build_gate_opening_with_the_link")
    assert all(not rep.why & AIR and rep.cfg == "1rev,noair,float" for _, rep in parsed(linked))
    t, rep = first_line_at_or_after(linked, FIRST_BUILD_GATE_OPENS_MS)
    # The first line after the gate opens also names the gate, which held since the last line
    # (I-1); the next has only the frame.
    assert t - FIRST_BUILD_GATE_OPENS_MS <= REPORT_MIN_SPACING_MS
    assert rep.why == STALL | ANNOUNCING      # no motor turned while it was closed (Step 9u)
    assert first_line_at_or_after(linked, t + 1)[1].why == ANNOUNCING
    assert [lvl for _, lvl in linked.arm_writes] == [1]

    removed = scenario_board("first_build_gate_opening_with_the_link_removed")
    assert [raw.abd_out for now, raw, _ in removed.ticks] == [1] * len(removed.ticks)
    t, rep = first_line_at_or_after(removed, FIRST_BUILD_GATE_OPENS_MS)
    assert t - FIRST_BUILD_GATE_OPENS_MS <= REPORT_MIN_SPACING_MS
    assert rep.why == AIR | STALL and rep.cfg == "1rev,air,float"
    assert first_line_at_or_after(removed, t + 1)[1].why == AIR
    assert removed.arm_writes == [] and all(not r.armed for _, r in parsed(removed))
    assert kinds_of(removed.events(DEC_MAX)) == ["Fault"]
    assert isinstance(removed.events(DEC_MAX)[0], Fault)
