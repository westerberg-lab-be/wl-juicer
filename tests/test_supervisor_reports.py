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

from wl_juicer import supervisor
from wl_juicer.status_link import StatusReport, parse_status_line
from wl_juicer.supervisor import (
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
from wl_juicer.witness import ConfigAnnouncement, Dose, Fault, volume_ul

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
AIR, FLOAT, BATTERY, PRESET, GATE, ANNOUNCING = 1, 2, 4, 8, 16, 32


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
    assert REASON_NAMES == ("air", "float", "battery", "preset", "gate", "announcing")
    assert (REPORT_HEARTBEAT_MS, REPORT_MIN_SPACING_MS) == (1000, 50)


PRESETS = (0, 1, 199, 200, 201, 400, 600, 800, 1000, 65535)


def every_arm_input():
    for abd, link, flt, steps, bat, gate in itertools.product(
            (False, True), (False, True), (False, True), PRESETS, (False, True), (False, True)):
        yield ArmInputs(abd_out_high=abd, air_sensor_bypassed=link, reservoir_above_float=flt,
                        dip_preset_steps=steps, battery_ok=bat, gate_open=gate)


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
                | (GATE if not i.gate_open else 0))
        assert withheld_by(i) == want, i
        assert not withheld_by(i) & ANNOUNCING


def test_air_is_a_reason_only_without_the_bypass_link():
    good = ArmInputs(abd_out_high=False, air_sensor_bypassed=False, reservoir_above_float=True,
                     dip_preset_steps=200, battery_ok=True, gate_open=True)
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


def test_changes_inside_50_ms_wait_for_the_spacing_and_the_line_carries_the_latest():
    board = never_ok_board((200.5, dict(float_sw=1)),         # line at 201
                           (210.5, dict(float_sw=0)),         # 10 ms later: waits
                           (230.5, dict(dip=201)))            # and this joins it, at 251
    assert line_times(board)[:4] == [0, 201, 251, 1251]
    assert [rep.why for _, rep in parsed(board)][:3] == [BATTERY, FLOAT | BATTERY,
                                                         BATTERY | PRESET]
    assert parsed(board)[2][1].cfg == "bad:201"


def test_a_change_undone_inside_the_spacing_waits_for_the_heartbeat():
    board = never_ok_board((1000.5, dict(float_sw=1)), (1020.5, dict(float_sw=0)))
    assert line_times(board)[:3] == [0, 1000, 2000]           # nothing at 1001 or 1050
    assert parsed(board)[2][1].why == BATTERY


def test_chatter_at_tick_rate_is_coalesced_with_contiguous_seq():       # Review Focus 3
    board = scenario_board("a_float_switch_chattering_at_the_tick_rate")
    times = line_times(board)
    seqs = [rep.seq for _, rep in parsed(board)]
    assert min(b - a for a, b in zip(times, times[1:])) >= 50
    assert seqs == list(range(len(seqs)))
    # The chatter did reach the line: lines at the minimum spacing while it lasted. (51 ms, not
    # 50: the float alternates every tick, so 50 ms after a line it reads as it did then.)
    assert sum(1 for a, b in zip(times, times[1:]) if b - a <= 51 and b < CHATTER_UNTIL_MS) > 50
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
    assert parsed(board)[[t for t, _ in parsed(board)].index(ARMED_MS)][1].armed is True
    first_line_time, r = first_line_at_or_after(board, prime_ms)   # PRIME pressed while armed
    assert r.armed is False and r.why == REASON_GATE and first_line_time - prime_ms <= 50


def test_announcing_is_a_reason_while_a_frame_plays():
    board = scenario_board("power_up_into_a_good_state")
    during = [(t, rep) for t, rep in parsed(board) if BATTERY_FIRST_OK_MS <= t < ARMED_MS]
    assert [t for t, _ in during] == [BATTERY_FIRST_OK_MS, BATTERY_FIRST_OK_MS + 1000,
                                      BATTERY_FIRST_OK_MS + 2000]
    for _, line_during_frame in during:
        assert line_during_frame.why == REASON_ANNOUNCING and not line_during_frame.armed
    t, armed_line = first_line_at_or_after(board, ARMED_MS)
    assert t == ARMED_MS and armed_line.armed is True and armed_line.why == 0


# -------------------------------- the every-tick invariant, over every registered scenario

@functools.cache
def dip_words():
    """The DIP word behind each 16-sample read, from the board's cascade model."""
    return {pack_samples(cascade_read(w)): w for w in range(1 << 16)}


def independent_reasons(raw, s):
    """Every reason to withhold ARM on this tick, from the raw levels as the sheets define them
    (written here, not taken from the module) and the battery monitor's `ok` after it."""
    steps = dip_words()[raw.preset_samples]
    return ((AIR if raw.abd_out == 1 and raw.bypass == 1 else 0)    # H = air; link absent = H
            | (FLOAT if raw.float_sw == 1 else 0)                  # open (low reservoir) = H
            | (BATTERY if not s.battery.ok else 0)
            | (PRESET if not legal(steps) else 0)
            | (GATE if raw.gate == 0 else 0))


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
                                            vrefint_cal=board.vrefint_cal)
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
    return (out.arm_sw_mcu, out.cfg_pulse_mcu, out.overflow_clr_mcu, out.persist_revs)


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
        reasons = independent_reasons(raw, s)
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
    """The lines the board saw: one per tick that sent one, each with that tick's content; seq
    from 0 at power-up and at every reset, +1 a line; the first on the first tick; never closer
    than 50 ms, never further than 1000 ms; and every change of (armed, why, cfg) on a line
    within 50 ms."""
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
        for k, now, rep in sent:
            assert replace(rep, seq=0) == replace(forced[k], seq=0), (name, now)
        gaps = [b - a for (_, a, _), (_, b, _) in zip(sent, sent[1:])]
        assert all(REPORT_MIN_SPACING_MS <= g <= REPORT_HEARTBEAT_MS for g in gaps), (name, gaps)
        assert seg[-1][1] - sent[-1][1] < REPORT_HEARTBEAT_MS
        keys = [(k, now, (forced[k].armed, forced[k].why, forced[k].cfg)) for k, now, _ in seg]
        sent_at = [now for _, now, _ in sent]
        for (_, _, a), (_, now, b) in zip(keys, keys[1:]):
            if a != b and now + REPORT_MIN_SPACING_MS <= seg[-1][1]:
                assert any(now <= t <= now + REPORT_MIN_SPACING_MS for t in sent_at), (name, now)


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_nothing_on_the_status_line_can_change_arm(name, monkeypatch):
    """The line is one-way. Replayed with its bookkeeping scrambled before every tick (seq, the
    last line's time and key) and every line replaced by random bytes, every tick drives
    ARM_SW, CFG_PULSE and the overflow clear, and requests a persist, exactly as logged."""
    board = scenario_board(name)
    want = [outputs_but_the_line(e[2]) for e in board.ticks if not isinstance(e, McuReset)]
    rng = random.Random(f"one-way:{name}")
    monkeypatch.setattr(supervisor, "format_status_line",
                        lambda rep: bytes(rng.randrange(256) for _ in range(rng.randrange(1, 9))))
    keys = [None, (True, 0, "1rev,air,float"), (False, 63, "bad:0"), (False, 4, "x")]

    def scramble(s):
        return replace(s, report_seq=rng.randrange(2**32),
                       last_report_ms=rng.choice([None, rng.randrange(2**32)]),
                       last_report_key=rng.choice(keys))
    got = [outputs_but_the_line(out) for *_, out in replay_states(board, scramble)]
    assert got == want


def test_the_supervisor_has_no_receive_path():
    """Nothing the MCU reads comes from the link: RawInputs is the board's levels, and the line
    is only ever an output."""
    assert set(RawInputs.__dataclass_fields__) == {
        "abd_out", "float_sw", "bypass", "preset_samples", "vbat_raw", "vrefint_raw", "gate",
        "step_count", "tube_button", "queue_overflow"}
    assert set(TickOutputs.__dataclass_fields__) == {
        "arm_sw_mcu", "cfg_pulse_mcu", "overflow_clr_mcu", "persist_revs", "report"}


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


def test_vbat_is_held_through_a_burst_and_can_be_stale():
    """The figure is the last full window's: a sustained 4/s burst has no rested tick, so it
    holds at 7.00 V though the pack rests at 6.9 V from half a second into the burst."""
    board = scenario_board("a_sustained_4_per_s_burst_on_a_7000_mv_battery")
    late = [rep for t, rep in parsed(board) if t >= BYPASS_ARMED_MS + 1700]
    assert late and all(rep.vbat_mv == 7000 for rep in late)


def test_vbat_is_none_after_an_unread_window():
    board = scenario_board("vrefint_lost_mid_session_on_a_5_v_pack")
    reps = parsed(board)
    assert all(7380 <= rep.vbat_mv <= 7400 for t, rep in reps if 1000 <= t < 5000)
    after = [rep for t, rep in reps if t >= 5000]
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
    gen_juicer_sequencer.py:1156)."""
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
    anns = [e for e in board.events(DEC_MAX) if isinstance(e, ConfigAnnouncement)]
    assert len(anns) == 1 and anns[0].air_sensor_fitted is False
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
    assert kinds_of(board.events(DEC_MAX)) == ["Fault", "ConfigAnnouncement"]
    assert [rep for _, rep in parsed(board)] == [rep for _, rep in parsed(held_low)]


def test_the_status_line_under_the_link_and_with_it_removed():
    """Parent spec 12's bench control in miniature, on the same board: with the link, no line
    reports air whatever ABD_OUT reads, cfg says noair, and the box arms; with it removed, the
    first line after the gate opens reports air, and the box never arms."""
    linked = scenario_board("first_build_gate_opening_with_the_link")
    assert all(not rep.why & AIR and rep.cfg == "1rev,noair,float" for _, rep in parsed(linked))
    t, rep = first_line_at_or_after(linked, FIRST_BUILD_GATE_OPENS_MS)
    assert t - FIRST_BUILD_GATE_OPENS_MS <= REPORT_MIN_SPACING_MS and rep.why == ANNOUNCING
    assert [lvl for _, lvl in linked.arm_writes] == [1]

    removed = scenario_board("first_build_gate_opening_with_the_link_removed")
    assert [raw.abd_out for now, raw, _ in removed.ticks] == [1] * len(removed.ticks)
    t, rep = first_line_at_or_after(removed, FIRST_BUILD_GATE_OPENS_MS)
    assert t - FIRST_BUILD_GATE_OPENS_MS <= REPORT_MIN_SPACING_MS
    assert rep.why == AIR and rep.cfg == "1rev,air,float"
    assert removed.arm_writes == [] and all(not r.armed for _, r in parsed(removed))
    assert kinds_of(removed.events(DEC_MAX)) == ["Fault"]
    assert isinstance(removed.events(DEC_MAX)[0], Fault)
