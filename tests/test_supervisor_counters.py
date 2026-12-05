# tests/test_supervisor_counters.py
"""The two counters (plan 2026-11-07, Task 4).

- **Reward-queue overflow.** The latch `QUEUE_OVERFLOW` is reported with a running count and
  cleared through `QUEUE_OVERFLOW_CLR_N`. It never withholds ARM.
- **Revolutions since the tube change.** Counted from the commanded `STEP` edges, divided by
  200, with a reset when the recessed button is held 2 s. A persist is requested every 100
  revolutions and at a reset, and never while an announcement frame is playing (Review Focus 5).

Task 3 is deferred with the ABD05, so the dosing boards here set the bypass link, as the first
build does, and `BoardModel.request_dose` has no air hold (Task 3's deferral note)."""
import functools
import random
from dataclasses import replace

import pytest

from wl_juicer.supervisor import (
    CONFIG_LEAD_MS,
    OVERFLOW_CLR_MS,
    REVS_PERSIST_EVERY,
    STEPS_PER_REVOLUTION,
    TUBE_RESET_HOLD_MS,
    RawInputs,
    RevolutionMonitor,
    SupervisorState,
    overflow_clr_mcu_level,
    overflow_step,
    queue_overflow_from_level,
    revolution_step,
    supervisor_tick,
    tube_reset_pressed_from_level,
)
from wl_juicer.witness import ConfigAnnouncement, Dose, volume_ul

# bypass_board is the first build's board: the bypass link fitted, with air on ABD_OUT, which
# the link makes the box ignore. Its announcement says no air sensor, so it arms at
# BYPASS_ARMED_MS, the shorter frame's end.
from tests.supervisor_board import (
    BYPASS_ARMED_MS,
    SCENARIOS,
    McuReset,
    bypass_board,
    frame_ms,
)
from tests.test_supervisor import DEC_MAX, OWN_1KHZ, kinds_of

MASK32 = 0xFFFF_FFFF
OWN_1KHZ_BYPASS = replace(OWN_1KHZ, air_sensor_fitted=False)


@functools.cache
def scenario_board(name):
    """Each registered scenario, run once per worker. The tests below only read it."""
    return SCENARIOS[name]()


def trace(board, ticks, f):
    """Run the board tick by tick over `ticks`, returning {tick ms: f(board.state)} after each."""
    out = {}
    for t in ticks:
        board.run(t)
        out[t] = f(board.state)
    return out


def drops(by_tick):
    """The ticks at which a traced value fell: for the step count, the resets."""
    items = sorted(by_tick.items())
    return [t for (_, a), (t, b) in zip(items, items[1:]) if b < a]


def clear_runs(board):
    """Each run of ticks that drove overflow_clr_mcu to 1, as (its first tick's ms, its length
    in ms)."""
    runs, start, prev_t = [], None, None
    for entry in board.ticks:
        if isinstance(entry, McuReset):
            continue
        now, _, out = entry
        if out.overflow_clr_mcu == 1 and start is None:
            start = now
        elif out.overflow_clr_mcu == 0 and start is not None:
            runs.append((start, now - start))
            start = None
        prev_t = now
    if start is not None:
        runs.append((start, prev_t + 1 - start))
    return runs


def announcements(board):
    return [e for e in board.events(DEC_MAX) if isinstance(e, ConfigAnnouncement)]


def frames(board):
    """[start, end) of every announcement frame on the witness line, taken from the decoder,
    not from the supervisor's state: a frame's first pulse is CONFIG_LEAD_MS after its start, and
    it lasts frame_ms() of the configuration it announced."""
    return [(a.t_ms - CONFIG_LEAD_MS,
             a.t_ms - CONFIG_LEAD_MS + frame_ms(a.revolutions_per_dose, a.air_sensor_fitted,
                                                a.float_switch_fitted))
            for a in announcements(board)]


def playing_at(board, t_ms):
    """Is an announcement frame on the line at tick t_ms? A persist requested on that tick runs
    its flash write before the next tick, so it would stall the frame."""
    return any(start <= t_ms < end for start, end in frames(board))


def replay(board, change):
    """Re-run supervisor_tick over the inputs the board fed it, each passed through
    change(i, raw), re-initialising at every McuReset. Returns every tick's outputs. Open loop:
    the board's response to the outputs is not re-modelled, which is what lets an input be
    varied alone."""
    s = SupervisorState.at_power_up(board.start_ms & MASK32, stored_revs=board.stored_revs)
    outs = []
    for i, entry in enumerate(board.ticks):
        if isinstance(entry, McuReset):
            s = SupervisorState.at_power_up(entry.now_ms, stored_revs=entry.stored_revs)
            continue
        now, raw, _ = entry
        s, out = supervisor_tick(s, change(i, raw), now, board.build)
        outs.append(out)
    return outs


def logged_outputs(board):
    return [entry[2] for entry in board.ticks if not isinstance(entry, McuReset)]


# ------------------------------------------------------------------ levels and constants

def test_the_counters_constants_are_the_plans():
    assert (OVERFLOW_CLR_MS, TUBE_RESET_HOLD_MS, REVS_PERSIST_EVERY) == (5, 2000, 100)
    assert STEPS_PER_REVOLUTION == 200


def test_the_overflow_latch_reads_high_when_set_and_the_clear_is_one_inverter():
    """QUEUE_OVERFLOW = NAND(OVERFLOW_EVENT_N, QUEUE_OVERFLOW_BAR) is HIGH when set, down-shifted
    non-inverting to PB13. QUEUE_OVERFLOW_CLR_N is active LOW, through ONE inverter from the MCU,
    so the MCU drives 1 to clear."""
    assert queue_overflow_from_level(1) is True
    assert queue_overflow_from_level(0) is False
    assert overflow_clr_mcu_level(True) == 1
    assert overflow_clr_mcu_level(False) == 0


def test_the_tube_reset_button_reads_low_when_pressed():
    """Task 10 builds a 10 k pull-up to +3V3 with the switch to GND."""
    assert tube_reset_pressed_from_level(0) is True
    assert tube_reset_pressed_from_level(1) is False


@pytest.mark.parametrize("field", ["tube_button", "queue_overflow"])
def test_an_unknown_or_out_of_range_counter_level_is_refused(field):
    good = scenario_board("power_up_into_a_good_state").ticks[0][1]
    for bad in (None, True, 2):
        with pytest.raises((TypeError, ValueError)):
            RawInputs(**{**good.__dict__, field: bad})


def test_the_step_count_must_be_a_uint16():
    good = scenario_board("power_up_into_a_good_state").ticks[0][1]
    for bad in (None, True, -1, 1 << 16):
        with pytest.raises((TypeError, ValueError)):
            RawInputs(**{**good.__dict__, "step_count": bad})


# ----------------------------------------------------------------------------- overflow

def test_overflow_is_counted_once_per_latch_and_cleared():
    board = bypass_board()
    t1, t2 = 3000.25, 4000.25                  # two blocked reward edges, while armed
    board.overflow_at(t1)
    board.overflow_at(t2)
    counts = []
    board.run(t1 + 10)
    counts.append(board.state.overflow.count)
    assert board.overflow_latch == 0           # the clear reached the latch
    board.run(t2 + 10)
    counts.append(board.state.overflow.count)
    runs = clear_runs(board)
    clr_ms = [length for _, length in runs]
    assert counts == [1, 2] and clr_ms == [5, 5]
    # each clear starts on the first tick that reads the latch set
    assert [start for start, _ in runs] == [3001, 4001]


def test_overflow_never_withholds_arm():
    board = scenario_board("three_overflows_while_armed_and_dosing")
    armed_ms = BYPASS_ARMED_MS
    assert (armed_ms, 1) in board.arm_writes
    assert all(lvl == 1 for t, lvl in board.arm_writes if t >= armed_ms)
    assert board.state.overflow.count == 3
    # and the doses around them were delivered and decode
    ev = board.events(OWN_1KHZ_BYPASS)
    assert len([e for e in ev if isinstance(e, Dose)]) == 20
    assert volume_ul(ev, OWN_1KHZ_BYPASS) == 20 * 50.0


def overflow_patterns(name):
    """Overflow-latch inputs to replay a scenario with: none, always set, set every other tick,
    and a seeded random latch that rises and falls."""
    rng = random.Random(f"overflow:{name}")
    level, rnd = 0, []
    for _ in range(200_000):
        if rng.random() < 0.01:
            level = 1 - level
        rnd.append(level)
    return {"never": lambda i: 0, "always": lambda i: 1, "every_other_tick": lambda i: i % 2,
            "random": lambda i: rnd[i % len(rnd)]}


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_the_overflow_input_never_changes_arm_the_frame_or_a_persist(name):
    """Across every registered scenario: whatever the overflow latch reads, every tick drives
    ARM_SW_MCU and CFG_PULSE_MCU, and requests a persist, exactly as logged."""
    board = scenario_board(name)
    logged = logged_outputs(board)
    # the replay is faithful: unchanged inputs reproduce the logged outputs exactly
    assert replay(board, lambda i, raw: raw) == logged
    want = [(o.arm_sw_mcu, o.cfg_pulse_mcu, o.persist_revs) for o in logged]
    for pattern, level in overflow_patterns(name).items():
        outs = replay(board, lambda i, raw: replace(raw, queue_overflow=level(i)))
        got = [(o.arm_sw_mcu, o.cfg_pulse_mcu, o.persist_revs) for o in outs]
        assert got == want, f"{name}: the overflow pattern {pattern!r} changed the outputs"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_the_revolution_inputs_never_change_arm_or_the_frame(name):
    """The revolution counter reads nothing the arming policy reads and writes nothing it
    reads: a held tube button and a STEP count running at random change no ARM or CFG level."""
    board = scenario_board(name)
    want = [(o.arm_sw_mcu, o.cfg_pulse_mcu) for o in logged_outputs(board)]
    rng = random.Random(f"revs:{name}")
    steps = [0]
    for _ in range(len(board.ticks)):
        steps.append((steps[-1] + rng.choice([0, 0, 1, 1, 2, 103])) & 0xFFFF)
    outs = replay(board, lambda i, raw: replace(raw, step_count=steps[i],
                                                tube_button=0 if (i // 2500) % 2 else 1))
    assert [(o.arm_sw_mcu, o.cfg_pulse_mcu) for o in outs] == want


def test_a_latch_found_set_at_power_up_is_counted_and_cleared():        # Review Focus 4
    mon = SupervisorState.at_power_up(0).overflow
    mon, clear_on_first_tick = overflow_step(mon, True, 0)
    assert mon.count == 1 and clear_on_first_tick is True


def test_a_latch_set_across_an_mcu_reset_is_counted_and_cleared_on_the_first_tick():
    """POR clears the latch, but an MCU-only reset (the IWDG) does not. The latch is set between
    the last tick and the reset, so the restarted MCU finds it set on its first tick."""
    board = bypass_board()
    board.run(3000)
    board.overflow_at(3000.25)
    board.run(3000.5)
    board.reset_mcu()
    board.run(3010)
    assert board.ticks.index(McuReset(3000)) == len(board.ticks) - 11
    first = board.ticks[-10]
    assert first[0] == 3001 and first[1].queue_overflow == 1 and first[2].overflow_clr_mcu == 1
    assert board.state.overflow.count == 1 and board.overflow_latch == 0
    assert clear_runs(board) == [(3001, 5)]


def test_a_stuck_latch_is_counted_once():
    mon = SupervisorState.at_power_up(0).overflow
    clears = []
    for t in range(10_000):                    # the latch never clears for 10 s
        mon, clear = overflow_step(mon, True, t)
        clears.append(clear)
    assert mon.count == 1   # latch never clears for 10 s
    assert clears[:OVERFLOW_CLR_MS] == [True] * OVERFLOW_CLR_MS and not any(
        clears[OVERFLOW_CLR_MS:])


def test_the_clear_is_timed_from_now_ms_across_the_clock_wrap_and_a_late_tick():
    """Review Focus 1 and 2. Set 2 ms before the 32-bit clock wraps, the clear lasts 5 ms; a tick
    that comes 40 ms late (a flash erase) ends it rather than leaving it asserted."""
    start = MASK32 - 1
    mon = SupervisorState.at_power_up(start).overflow
    clears = []
    for k in range(10):
        mon, clear = overflow_step(mon, True, (start + k) & MASK32)
        clears.append(clear)
    assert clears == [True] * 5 + [False] * 5
    mon = SupervisorState.at_power_up(0).overflow
    mon, clear = overflow_step(mon, True, 100)
    assert clear is True
    mon, clear = overflow_step(mon, False, 140)
    assert clear is False and mon.clr_until_ms is None


def test_a_new_overflow_after_the_latch_falls_is_counted_again():
    mon = SupervisorState.at_power_up(0).overflow
    for t, latched in enumerate([1, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1]):
        mon, _ = overflow_step(mon, bool(latched), t)
    assert mon.count == 3


# --------------------------------------------------------------------------- revolutions

def test_revolutions_are_commanded_steps_over_200_including_purge():
    board = scenario_board("twenty_doses_and_a_10_s_purge")
    assert board.state.revs.revs == 20 * 1 + 50   # 20 one-rev doses + 10 s of PURGE at 1 kHz
    assert board.state.revs.steps == 20 * STEPS_PER_REVOLUTION + 10_000
    ev = board.events(OWN_1KHZ_BYPASS)
    assert len([e for e in ev if isinstance(e, Dose)]) == 20
    assert board.persists == []                # 70 < REVS_PERSIST_EVERY


@pytest.mark.parametrize("steps, revs", [(0, 0), (199, 0), (200, 1), (399, 1), (400, 2),
                                         (13_999, 69), (14_000, 70), (14_100, 70)])
def test_a_partial_revolution_is_not_counted_until_it_completes(steps, revs):
    """STEP / 200, rounded down: a revolution counts once its 200th step has been commanded."""
    mon = RevolutionMonitor(steps=steps, hw_last=0, last_step_ms=None, press_since_ms=None,
                            reset_done=False, saved_revs=0)
    assert mon.revs == revs


def test_the_16_bit_step_counter_wraps_without_losing_steps():          # Review Focus 1
    mon = RevolutionMonitor(steps=0, hw_last=65_000, last_step_ms=None, press_since_ms=None,
                            reset_done=False, saved_revs=0)
    for k in range(1, 70_001):                 # one STEP a millisecond, for 70 s
        mon = revolution_step(mon, (65_000 + k) & 0xFFFF, False, k)
    assert mon.steps == 70_000              # hw counter started at 65_000
    assert mon.last_step_ms == 70_000


def test_uneven_ticks_lose_no_steps_across_the_wrap():                  # Review Focus 2
    """Ticks 1 to 103 ms apart (the inter-tick bound in plan Task 13) at 1 kHz: each tick sees
    up to 103 new steps, and the counter wraps several times."""
    rng = random.Random(20261205)
    mon = RevolutionMonitor(steps=0, hw_last=60_000, last_step_ms=None, press_since_ms=None,
                            reset_done=False, saved_revs=0)
    hw, total, now = 60_000, 0, 0
    while total < 300_000:
        gap = rng.randint(1, 103)
        now, total, hw = now + gap, total + gap, (hw + gap) & 0xFFFF
        mon = revolution_step(mon, hw, False, now)
    assert mon.steps == total


def test_the_board_counts_a_70_s_purge_across_its_timer_wrap():
    """The board's own timer starts at 0 with the MCU and wraps at 65 536 steps."""
    board = bypass_board()
    board.prime_or_purge(1000.5, 71_000.5)
    board.run(72_000)
    counts = [raw.step_count for _, raw, _ in board.ticks]
    assert any(b < a for a, b in zip(counts, counts[1:]))      # it wrapped
    assert board.state.revs.steps == 70_000
    assert [revs for _, revs in board.persists] == [100, 200, 300]


def test_last_step_ms_is_the_last_tick_that_saw_a_step():
    """Task 5's rested-battery window reads it."""
    board = scenario_board("twenty_doses_and_a_10_s_purge")
    counts = [(now, raw.step_count) for now, raw, _ in board.ticks]
    last = [now for (_, a), (now, b) in zip(counts, counts[1:]) if a != b][-1]
    assert board.state.revs.last_step_ms == last


def held_board(stored_revs, press_ms, release_ms, doses=()):
    """The bypass board, armed, with the tube button pressed between ticks just before press_ms
    (so press_ms is the first pressed tick) and released just before release_ms."""
    board = bypass_board(stored_revs=stored_revs)
    board.at(press_ms - 0.5, tube_button=0)
    board.at(release_ms - 0.5, tube_button=1)
    for at_ms in doses:
        board.request_dose(at_ms, 1)
    return board


def test_holding_the_button_2_s_resets_once():
    press = 5000
    # held for 10 s; three one-revolution doses while it is still held, after the reset
    board = held_board(37, press, press + 10_000, doses=(press + 3000, press + 5000, press + 7000))
    steps = trace(board, range(press - 10, press + 10_500), lambda s: s.revs.steps)
    revs_at = lambda t: steps[t] // STEPS_PER_REVOLUTION
    resets_in_10_s = len(drops(steps))
    assert revs_at(press + 1999) == 37 and revs_at(press + 2000) == 0 and resets_in_10_s == 1
    assert revs_at(press + 10_400) == 3        # the doses after the reset still count
    assert [revs for _, revs in board.persists] == [0]


def test_a_bouncing_press_does_not_reset():
    press = 5000
    board = held_board(37, press, press + 1500)
    board.at(press + 1500.5, tube_button=0)    # 1500 ms, 1 ms release, 1500 ms
    board.at(press + 3000.5, tube_button=1)
    steps = trace(board, range(press - 10, press + 5000), lambda s: s.revs.steps)
    resets = len(drops(steps))
    released = [now for now, raw, _ in board.ticks if press <= now < press + 3001
                and raw.tube_button == 1]
    assert released == [press + 1500]          # exactly one tick saw the release
    assert resets == 0                       # 1500 ms, 1 ms release, 1500 ms
    assert board.persists == []


def test_a_release_restarts_the_hold_from_the_next_pressed_tick():
    press = 5000
    board = held_board(37, press, press + 1500)
    board.at(press + 1500.5, tube_button=0)    # re-pressed, and held 2.5 s this time
    board.at(press + 4000.5, tube_button=1)
    steps = trace(board, range(press - 10, press + 5000), lambda s: s.revs.steps)
    assert drops(steps) == [press + 1501 + TUBE_RESET_HOLD_MS]


@pytest.mark.parametrize("start_ms", [0, 2**32 - 1000], ids=["t0", "across-the-ms-wrap"])
def test_a_button_held_at_power_up_resets_after_2_s_of_ticks(start_ms):  # Review Focus 4
    board = bypass_board(start_ms=start_ms, stored_revs=37)
    board.at(start_ms, tube_button=0)
    revs = trace(board, range(start_ms, start_ms + 3000), lambda s: s.revs.revs)
    reset_ms = min(t for t, r in revs.items() if r == 0) - start_ms
    assert reset_ms == 2000
    assert revs[start_ms + 1999] == 37


def test_the_count_resumes_from_the_stored_value():
    assert SupervisorState.at_power_up(0, stored_revs=12_873).revs.revs == 12_873


def test_an_mcu_reset_resumes_from_the_last_persist_and_its_restarted_timer():
    """After a reset the platform mounts the log and passes its count in: the last persist, so
    up to 99 revolutions are lost. The MCU's timer restarts at 0 with it, so nothing the old
    timer counted is counted twice."""
    board = bypass_board()
    board.prime_or_purge(1000, 30_000)         # 29 000 steps: 145 revolutions
    board.run(25_000.5)                        # 24 000 steps so far; persisted at 100
    assert board.persists == [(21_000, 100)]
    board.reset_mcu()
    assert board.ticks[-1] == McuReset(25_000, 100)
    board.run(31_000)
    # 100 stored + the 5000 steps after the reset = 125
    assert board.state.revs.revs == 100 + 5000 // STEPS_PER_REVOLUTION


# ------------------------------------------------------------------------------ persist

def test_persist_is_requested_every_100_revs_and_at_a_reset():
    board = scenario_board("persists_every_100_revs_and_at_a_tube_reset")
    assert [revs for _, revs in board.persists] == [100, 200, 0]
    # at the tick each became due: 20 000 and 40 000 steps into a purge from 0, and the tick
    # the 2 s hold completed (pressed from 44 001)
    assert [t for t, _ in board.persists] == [20_000, 40_000, 46_001]


@pytest.mark.parametrize("name", ["tube_button_held_from_power_up",
                                  "a_100_rev_boundary_crossed_during_a_frame",
                                  "a_persist_due_on_the_tick_a_frame_starts"])
def test_persist_is_never_requested_while_a_frame_is_playing(name):     # Review Focus 5
    board = scenario_board(name)
    assert all(not playing_at(board, t) for t, _ in board.persists) and board.persists


def test_a_persist_due_during_a_frame_waits_for_its_end():
    """Review Focus 5, with the due times shown inside the frames."""
    # the button held from power-up resets at 2000 ms, inside the first frame
    board = scenario_board("tube_button_held_from_power_up")
    assert playing_at(board, 2000)
    assert board.persists == [(BYPASS_ARMED_MS, 0)]
    # the 20 000th step lands inside the re-announcement a DIP change forced mid-dose
    board = scenario_board("a_100_rev_boundary_crossed_during_a_frame")
    crossing = next(now for now, raw, _ in board.ticks if raw.step_count == 20_000)
    assert playing_at(board, crossing)
    end = next(end for start, end in frames(board) if start <= crossing < end)
    # It carries the count at the tick it is requested: the whole 4-revolution dose, 99 + 4,
    # finished inside the frame.
    assert board.persists == [(end, 103)]
    # due on the very tick that starts a frame: the platform's write would follow that tick
    board = scenario_board("a_persist_due_on_the_tick_a_frame_starts")
    assert frames(board)[-1][0] == 20_000
    assert board.persists == [(20_000 + BYPASS_ARMED_MS, 100)]


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_no_scenario_requests_a_persist_inside_a_frame(name):
    board = scenario_board(name)
    inside = [(t, revs) for t, revs in board.persists if playing_at(board, t)]
    assert inside == [], f"{name}: persists requested while a frame played: {inside}"


def test_the_counter_scenarios_announce_as_expected():
    """playing_at() reads frames from the decoder, so a frame that failed to decode would hide
    a persist inside it. Each counter scenario's announcements are counted here."""
    expected = {"twenty_doses_and_a_10_s_purge": 2,
                "three_overflows_while_armed_and_dosing": 1,
                "tube_button_held_from_power_up": 1,
                "a_100_rev_boundary_crossed_during_a_frame": 2,
                "persists_every_100_revs_and_at_a_tube_reset": 1,
                "a_persist_due_on_the_tick_a_frame_starts": 1}
    for name, n in expected.items():
        board = scenario_board(name)
        assert len(announcements(board)) == n, name
        assert kinds_of(board.events(DEC_MAX)).count("ConfigAnnouncement") == n, name
