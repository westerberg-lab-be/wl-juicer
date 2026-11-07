# tests/test_supervisor_tick.py
"""The supervisor's 1 ms tick (plan 2026-11-07, Task 1).

The tick plays the configuration frame from `now_ms`, a segment at a time, and measures every
duration as a modular difference of the 32-bit millisecond clock. It changes no policy:
`loop_step` decides what it decided in the old 50 ms pass, and "the next pass after the frame"
is now "the first tick at or after the frame's end"."""
import itertools
import random

import pytest

from wl_juicer.supervisor import (
    BuildInfo,
    RawInputs,
    SupervisorState,
    config_frame,
    elapsed_ms,
    preset_from_samples,
    preset_from_serial,
    supervisor_tick,
)
from wl_juicer.witness import volume_ul

from tests.supervisor_board import BoardModel, cascade_read, pack_samples
from tests.test_supervisor import DEC_MAX, cfg, kinds_of

MASK32 = 0xFFFF_FFFF
BUILD = BuildInfo(0, "0.0.0-test")

# cfg(1) is 1 revolution, no air sensor, a float switch. The box announces "no air sensor"
# when the bypass link is fitted (spec 6.4), so every board here has the link. With liquid on
# the line as well, the inputs are good.
FRAME_MS = sum(int(d) for _, d in config_frame(cfg(1)))
GOOD_RAW = RawInputs(abd_out=0, float_sw=0, bypass=0,
                     preset_samples=pack_samples(cascade_read(200)), battery_ok=1)


def good_board(**kw):
    board = BoardModel(None, **kw)
    board.env["bypass"] = 0
    return board


def cfg_net_at_ticks(times):
    """supervisor_tick driven directly at the given ms on good inputs. Returns (ms, CFG net)
    at each tick, through the board's one inverter on CFG_PULSE."""
    s = SupervisorState.at_power_up(times[0] & MASK32)
    out = []
    for t in times:
        s, o = supervisor_tick(s, GOOD_RAW, t & MASK32, BUILD)
        out.append((t, 1 - o.cfg_pulse_mcu))
    return out


def levels(start_ms):
    """The witness line and the ARM_SW writes of a good power-up at start_ms, timed from it."""
    board = good_board(start_ms=start_ms)
    board.run(start_ms + FRAME_MS + 500)
    return ([(x.t_ms - start_ms, x.level) for x in board.tr],
            [(t - start_ms, lvl) for t, lvl in board.arm_writes])


def witness_level_at(board, t_ms):
    return [x.level for x in board.tr if x.t_ms <= t_ms][-1]


def test_tick_plays_the_frame_segment_by_segment_from_now_ms():
    # good inputs from t=0; record the CFG net every ms until the frame ends
    board = good_board()
    cfg_net_by_ms = []
    for t in range(FRAME_MS):
        board.run(t)
        cfg_net_by_ms.append(board.cfg_net)
    assert cfg_net_by_ms == [lvl for lvl, d in config_frame(cfg(1)) for _ in range(int(d))]


def test_arm_rises_on_the_first_tick_after_the_terminator_and_never_during_the_frame():
    board = good_board()
    board.run(FRAME_MS + 200)
    frame_ms = sum(int(d) for _, d in config_frame(cfg(1)))
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == frame_ms


def test_tick_measures_durations_from_now_ms_not_tick_count():          # Review Focus 2
    # ticks at seeded-random spacing of 1-3 ms
    rng = random.Random(20261107)
    times = [0]
    while times[-1] <= FRAME_MS + 3:
        times.append(times[-1] + rng.randint(1, 3))
    timeline = cfg_net_at_ticks(times)
    changes = [t for (_, a), (t, b) in zip(timeline, timeline[1:]) if a != b]
    # Each segment's end is an edge. The last is the frame's own end, where the first tick at
    # or after it arms and returns the net HIGH (cfg_idle).
    edges = list(itertools.accumulate(int(d) for _, d in config_frame(cfg(1))))
    assert len(changes) == len(edges)
    boundaries = list(zip(edges, changes))
    assert all(0 <= seen - edge < 3 for edge, seen in boundaries)


def test_a_frame_across_the_uint32_ms_wrap_plays_unchanged():          # Review Focus 1
    assert levels(start_ms=2**32 - 1000) == levels(start_ms=0)
    # The supervisor really saw its clock wrap, 1000 ms into the frame's lead.
    board = good_board(start_ms=2**32 - 1000)
    board.run(2**32 + FRAME_MS)
    assert [now for now, _, _ in board.ticks][999:1001] == [MASK32, 0]


def test_a_reset_mid_terminator_leaves_the_line_at_disarmed_idle_and_reannounces():
    # 50 ms into the 100 ms terminator: board.reset_mcu() floats the outputs (the board's pulls
    # give ARM_SW 0 and CFG net 1), and the state becomes at_power_up
    board = good_board()
    reset_ms = FRAME_MS - 50
    board.run(reset_ms)
    assert witness_level_at(board, reset_ms) == 0          # on the terminator's LOW
    board.reset_mcu()
    assert (board.arm_net, board.cfg_net) == (0, 1)
    assert board.state == SupervisorState.at_power_up(reset_ms)
    board.run(reset_ms + FRAME_MS + 500)
    assert witness_level_at(board, reset_ms + 1) == 1
    assert kinds_of(board.events(DEC_MAX)) == [
        "Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(board.events(DEC_MAX), DEC_MAX) == 0.0
    # After the reset the box announced again before it armed.
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == reset_ms + 1 + FRAME_MS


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


@pytest.mark.parametrize("field", ["abd_out", "float_sw", "bypass", "battery_ok"])
def test_an_unknown_or_out_of_range_raw_level_is_refused(field):
    """None, a bool or a 2 must never pass through a level-meaning function as a reading."""
    for bad in (None, True, 2):
        with pytest.raises((TypeError, ValueError)):
            RawInputs(**{**GOOD_RAW.__dict__, field: bad})
