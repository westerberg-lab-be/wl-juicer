# tests/policy_vectors.py
"""Input vectors for holding the C core to the Python policy (plan 2026-11-07 Tasks 11, 12).

Each generator yields inputs only; the expected outputs are always computed from
wl_xreward.supervisor and wl_xreward.status_link at test time, never stored, so the Python stays
the one specification. Where an input space is small enough the vectors are the whole of it
(every uint16 DIP word, every uint8 level, every generation byte); where it is not, they are its
boundaries, every value along each axis that matters, and a seeded random sample.

`python_constants()` is the other half of the constants check: every module-level constant of
supervisor.py and status_link.py that the C core shares, by name, as an int.

Task 12's tick vectors are the exception that proves the rule: a Vector records the raw inputs
fed to supervisor_tick, tick by tick, and the outputs it gave, so that tests.ccore.
first_divergence can replay them through wlj_tick. They are still never stored; each is computed
from the Python when asked for:
- `scenario_vector(name)`: one per tests.supervisor_board.SCENARIOS entry, closed loop through the
  board model;
- `edge_vector(name)`: one per EDGE_CASES entry, the board model again, at the timing and
  reading boundaries Task 12's brief names (stalls, late ticks and resets at every point of the
  frame, the calibration and threshold boundaries, the H-2 count bounds);
- `random_vectors(seed, n, ms)`: open loop, seeded random inputs.
`policy_fingerprint()` hashes the arming policy's projection of their inputs, as recorded in
FINGERPRINT_INPUTS, and `python3 -m tests.policy_vectors --dump PATH` writes them as JSON Lines.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import itertools
import json
import random
from dataclasses import dataclass, fields
from pathlib import Path

from wl_xreward import status_link, supervisor
from wl_xreward.status_link import StatusReport, U32_MAX
from wl_xreward.supervisor import (
    ADC_FULL_SCALE,
    MAX_REVOLUTIONS,
    MIN_REVOLUTIONS,
    NOMINAL_REVOLUTION_PERIOD_MS,
    NOMINAL_UL_PER_DOSE,
    POLICY_GENERATION_MAX,
    STEPS_PER_REVOLUTION,
    VBAT_MAX_MV,
    VDDA_MAX_MV,
    VDDA_MIN_MV,
    VREFINT_CAL_MAX,
    VREFINT_CAL_MIN,
    VREFINT_CAL_VDDA_MV,
    ArmInputs,
    BuildInfo,
    RawInputs,
    SupervisorState,
    TickOutputs,
    config_frame,
    preset_is_legal,
    supervisor_tick,
    vbat_reading,
    withheld_by,
)
from wl_xreward.witness import JuicerConfig

U16_MAX = 0xFFFF

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Every UPPER_CASE module constant of the two modules is either shared with C (named here, and
# exported by wlj_constants) or named in NOT_SHARED with the reason C has no copy. A constant
# added to either module and to neither list fails test_every_python_constant_is_classified.
SHARED = (
    # supervisor.py
    "STEPS_PER_REVOLUTION", "MIN_REVOLUTIONS", "MAX_REVOLUTIONS",
    "CONFIG_PULSE_MS", "CONFIG_INTRA_FIELD_GAP_MS", "CONFIG_FIELD_GAP_MS",
    "CONFIG_TERMINATOR_MS", "REVOLUTION_PERIOD_CEILING_MS", "CONFIG_LEAD_MARGIN_MS",
    "PREAMBLE_PULSES", "MAX_T_FAULT_MS", "CONFIG_LEAD_MS", "CONFIG_FRAME_TAIL_MS",
    "POLICY_GENERATION_MAX", "VBAT_ADC_DIVIDER",
    "VBAT_OFF_MV", "VBAT_ON_MV", "VBAT_WINDOW_MS", "VBAT_REST_MS", "VBAT_MIN_SAMPLES",
    "VREFINT_CAL_VDDA_MV", "ADC_FULL_SCALE", "VREFINT_CAL_MIN", "VREFINT_CAL_MAX",
    "VDDA_MIN_MV", "VDDA_MAX_MV", "VBAT_MAX_MV", "DIP_WORD_BITS",
    "REASON_AIR", "REASON_FLOAT", "REASON_BATTERY", "REASON_PRESET", "REASON_GATE",
    "REASON_ANNOUNCING",
    "CFG_PULSE_INVERTED", "ARM_SW_INVERTED",
    "MS_CLOCK_MASK", "OVERFLOW_CLR_MS", "TUBE_RESET_HOLD_MS", "REVS_PERSIST_EVERY",
    "STEP_COUNT_MASK", "TICK_MS", "FRAME_LATE_TICK_MS", "ABANDONED_GAP_TO_LEAD_MS",
    "TICK_GAP_BOUND_MS", "REPORT_HEARTBEAT_MS", "REPORT_MIN_SPACING_MS", "U32_MAX",
    # status_link.py
    "REPORT_MAX_LEN", "FW_VERSION_MAX_LEN", "VBAT_LINE_MAX_MV", "DIP_WORD_MAX",
    # supervisor.py, Task 12
    "POLICY_GENERATION", "REVS_MAX",
    # status_link.py, Task 15
    "LONGEST_LINE_LEN",
    # supervisor.py, Step 9u
    "REASON_STALL", "REASON_LIMIT", "DOSE_CREDIT_MAX", "DOSE_GAP_MS", "DOSE_LATE_GAP_MS",
    "DOSE_STEPS_SLACK", "DOSE_IDLE_MS", "STRAY_STEP_TICKS", "GATE_SILENT_MS", "GATE_OPEN_TICKS",
    "REASON_PRIME", "PRESS_LIMIT_STEPS", "PRESS_LET_GO_MS", "KEPT_LIMIT", "KEPT_PRESS",
    "KEPT_STEPS_MASK",
)
NOT_SHARED = {
    "NOMINAL_REVOLUTION_PERIOD_MS": "fills JuicerConfig only; wlj_config_t has no period",
    "NOMINAL_UL_PER_DOSE": "fills JuicerConfig only; wlj_config_t has no volume",
    "EDGE_JITTER_ALLOWANCE_MS": "a float; C carries FRAME_LATE_TICK_MS, derived from it",
    "STATUS_PREFIX": "text; held byte for byte by the report vectors",
    "OVF_STUCK_MARK": "text; held byte for byte by the report vectors",
    "REVS_UNSAVED_MARK": "text; held byte for byte by the report vectors",
    "WHY_NAMES": "text; held byte for byte by the report vectors (every why 0..511)",
    "REASON_NAMES": "the same tuple as WHY_NAMES",
}


def python_module_constants() -> dict[str, object]:
    """Every UPPER_CASE public name defined in supervisor.py or status_link.py."""
    out: dict[str, object] = {}
    for module in (supervisor, status_link):
        for name, value in vars(module).items():
            if name.isupper() and not name.startswith("_"):
                out[name] = value
    return out


def python_constants() -> dict[str, int]:
    """The shared constants by name, as ints. A float constant must be a whole number (the C
    core has no floats); a bool is 0 or 1."""
    every = python_module_constants()
    out = {}
    for name in SHARED:
        value = every[name]
        if isinstance(value, float):
            if value != int(value):
                raise ValueError(f"{name} = {value!r} is not a whole number; C has no floats")
            value = int(value)
        out[name] = int(value)
    return out


# ---------------------------------------------------------------------------
# The DIP word
# ---------------------------------------------------------------------------

def preset_vectors() -> range:
    """Every uint16: as a DIP word (through the cascade model), as a packed sample word, and as
    a step count for preset_is_legal."""
    return range(1 << 16)


# ---------------------------------------------------------------------------
# Arming
# ---------------------------------------------------------------------------

def _preset_axis() -> list[int]:
    """Every step count 0..1000 (the legal presets and every neighbour), every multiple of
    STEPS_PER_REVOLUTION in the uint16 range (the legal ones' look-alikes past
    MAX_REVOLUTIONS), and the top of the range.

    The policy fingerprint's withheld_by table enumerates this axis, so widening or narrowing it
    moves the fingerprint with no policy change: re-record it under the same generation, and say
    so in the commit (Task 12 re-review 1, N-2)."""
    values = set(range(0, 1001))
    values |= set(range(0, U16_MAX + 1, STEPS_PER_REVOLUTION))
    values |= {U16_MAX - 1, U16_MAX}
    return sorted(values)


ARM_BOOLS = ("abd_out_high", "air_sensor_bypassed", "reservoir_above_float", "battery_ok",
             "gate_open", "gate_silent", "doses_within_limit", "press_within_limit")


def arm_input_vectors():
    """Every combination of ArmInputs' eight bools, at every preset on _preset_axis()."""
    for bits in itertools.product((False, True), repeat=len(ARM_BOOLS)):
        flags = dict(zip(ARM_BOOLS, bits))
        for steps in _preset_axis():
            yield ArmInputs(dip_preset_steps=steps, **flags)


REPORT_WHY_PRESETS = (0, 1, 199, 200, 201, 400, 600, 800, 1000, 65400, U16_MAX)


def report_why_vectors():
    """(ArmInputs, frame_playing, pending_arm, armed): every combination of the eight bools and
    the three flags, at presets either side of every legal one."""
    for bits in itertools.product((False, True), repeat=len(ARM_BOOLS)):
        flags = dict(zip(ARM_BOOLS, bits))
        for steps in REPORT_WHY_PRESETS:
            i = ArmInputs(dip_preset_steps=steps, **flags)
            for playing, pending, armed in itertools.product((False, True), repeat=3):
                yield i, playing, pending, armed


def announced_config_vectors():
    """(ArmInputs, float_switch_fitted) over every legal preset and its neighbours, the bypass
    either way, and the float flag either way. The other inputs do not enter."""
    for steps in REPORT_WHY_PRESETS:
        for bypassed, float_fitted in itertools.product((False, True), repeat=2):
            yield (ArmInputs(False, bypassed, True, steps, True, True, False, True, True), float_fitted)


LEVEL_FUNCTIONS = (
    "abd_out_high_from_level", "reservoir_above_float_from_level",
    "air_sensor_bypassed_from_level", "gate_open_from_level", "queue_overflow_from_level",
    "tube_reset_pressed_from_level",
)


def level_vectors() -> range:
    """Every uint8 a level argument can carry, not only 0 and 1."""
    return range(256)


# ---------------------------------------------------------------------------
# The frame
# ---------------------------------------------------------------------------

def all_configs():
    """The 16 configurations a legal preset and the two flags can announce."""
    for revs in range(MIN_REVOLUTIONS, MAX_REVOLUTIONS + 1):
        for air, flt in itertools.product((False, True), repeat=2):
            yield JuicerConfig(revs, NOMINAL_REVOLUTION_PERIOD_MS, NOMINAL_UL_PER_DOSE, air, flt)


def frame_vectors():
    """16 configurations x every legal generation (0..POLICY_GENERATION_MAX)."""
    for config in all_configs():
        for gen in range(POLICY_GENERATION_MAX + 1):
            yield config, gen


def illegal_generation_vectors():
    """Every generation byte past POLICY_GENERATION_MAX, for every configuration."""
    for config in all_configs():
        for gen in range(POLICY_GENERATION_MAX + 1, 256):
            yield config, gen


# ---------------------------------------------------------------------------
# The battery reading
# ---------------------------------------------------------------------------

_VREFINT_AXIS = (0, 1, 2, 3, 1000, 1332, 1333, 1334, 1395, 1396, 1489, 1490, 1491, 1500, 1600,
                 1612, 1613, 1632, 1633, 1638, 1654, 1700, 1720, 1800, 4094, 4095, 4096,
                 0x7FFF, U16_MAX - 1, U16_MAX)
_CAL_AXIS = (0, 1, 2, VREFINT_CAL_MIN - 1, VREFINT_CAL_MIN, VREFINT_CAL_MIN + 1, 1654,
             VREFINT_CAL_MAX - 1, VREFINT_CAL_MAX, VREFINT_CAL_MAX + 1, 4095, 0x7FFF, U16_MAX)
_VBAT_GRID_PAIRS = ((1654, 1654), (1654, 1500), (1654, 1600), (VREFINT_CAL_MIN, 1333),
                    (VREFINT_CAL_MAX, 1633), (VREFINT_CAL_MIN, 1555), (U16_MAX, 1),
                    (U16_MAX, U16_MAX), (1, U16_MAX), (1, 1))


def vbat_vectors():
    """(vbat_raw, vrefint_raw, vrefint_cal) triples, vbat_raw a 12-bit conversion (RawInputs'
    range) and the other two any uint16:
    - every vbat_raw 0..4095 at ten (cal, vrefint_raw) pairs, the extremes of the uint64
      numerator among them;
    - every (vrefint_raw, cal) on the two axes above at vbat_raw 0, 1, 2048, 4094, 4095;
    - for every cal in VREFINT_CAL_MIN - 2 .. VREFINT_CAL_MAX + 2, every vrefint_raw from two
      under the VDDA_MAX_MV boundary to two over the VDDA_MIN_MV one, at vbat_raw 0, 4095 and
      the two either side of the VBAT_MAX_MV boundary;
    - 100 000 seeded random triples over the whole domain."""
    for cal, vref in _VBAT_GRID_PAIRS:
        for v in range(ADC_FULL_SCALE + 1):
            yield v, vref, cal
    for vref in _VREFINT_AXIS:
        for cal in _CAL_AXIS:
            for v in (0, 1, 2048, ADC_FULL_SCALE - 1, ADC_FULL_SCALE):
                yield v, vref, cal
    for cal in range(VREFINT_CAL_MIN - 2, VREFINT_CAL_MAX + 3):
        implied = VREFINT_CAL_VDDA_MV * cal
        lo = implied // VDDA_MAX_MV - 2               # VDDA_MAX_MV * raw >= implied from here
        hi = implied // VDDA_MIN_MV + 2               # VDDA_MIN_MV * raw <= implied up to here
        for vref in range(max(lo, 1), hi + 1):
            # The vbat_raw at which the figure crosses VBAT_MAX_MV, near enough to bracket.
            edge = (VBAT_MAX_MV + 1) * vref * ADC_FULL_SCALE // (4 * VREFINT_CAL_VDDA_MV * cal)
            raws = {0, ADC_FULL_SCALE} | {e for e in range(edge - 2, edge + 3)
                                          if 0 <= e <= ADC_FULL_SCALE}
            for v in sorted(raws):
                yield v, vref, cal
    rng = random.Random(11)
    for _ in range(100_000):
        yield rng.randint(0, ADC_FULL_SCALE), rng.randint(0, U16_MAX), rng.randint(0, U16_MAX)


# ---------------------------------------------------------------------------
# CRC-8 and the status line
# ---------------------------------------------------------------------------

def crc_vectors():
    """b"", the check string, every 1- and 2-byte string, and 2000 seeded random strings of
    0..256 bytes."""
    yield b""
    yield b"123456789"
    for a in range(256):
        yield bytes([a])
    for a in range(256):
        for b in range(256):
            yield bytes([a, b])
    rng = random.Random(13)
    for _ in range(2000):
        yield bytes(rng.randrange(256) for _ in range(rng.randint(0, 256)))


def config_text_vectors():
    """(JuicerConfig or None, preset_steps): the 16 configurations, and no configuration at every
    uint16 (`bad:<steps>`)."""
    for config in all_configs():
        yield config, config.revolutions_per_dose * STEPS_PER_REVOLUTION
    for steps in range(1 << 16):
        yield None, steps


_FW_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.+_-"
FW_SAMPLES = ("0", "0.0.0-test", "1.2.3+g0123abc", "v2_0-rc.1+dirty", _FW_CHARS[:32],
              _FW_CHARS[-32:], "x" * 32)
_U32_AXIS = tuple(sorted({0, 1, U32_MAX - 1, U32_MAX}
                         | {10 ** k - 1 for k in range(1, 10)} | {10 ** k for k in range(10)}))
_MV_AXIS = (None,) + tuple(range(0, status_link.VBAT_LINE_MAX_MV + 1))
CFG_TEXTS = tuple(status_link.config_text(c, 0) for c in all_configs())


def _base(**kw) -> dict:
    d = dict(seq=7, armed=False, why=supervisor.REASON_GATE, vbat_mv=7400, revs=12, ovf=0,
             gen=0, fw="0.0.0-test", cfg="1rev,noair,float", ovf_stuck=False, pack_a_mv=7410,
             pack_b_mv=None)
    d.update(kw)
    return d


def report_vectors():
    """Valid StatusReports, one field at a time from a base and then all at once:
    - why: every value 0..511 disarmed, and 0 armed;
    - vbat, pack A and pack B: None and every mV 0..9999, each in turn;
    - seq, revs and ovf: 0, 1, every 10**k and 10**k - 1, and the top of the range, with
      ovf_stuck either way for ovf and revs_unsaved either way for revs (Task 15);
    - gen: 0..7; fw: every character the line allows, in strings of 1 to 32;
    - cfg: the 16 configuration texts and `bad:` with every uint16;
    - the longest line there is (LONGEST_LINE_LEN, 234 bytes), and 20 000 seeded random reports
      with every field drawn at once."""
    for why in range(512):
        yield StatusReport(**_base(why=why))
    yield StatusReport(**_base(armed=True, why=0))
    for name in ("vbat_mv", "pack_a_mv", "pack_b_mv"):
        for mv in _MV_AXIS:
            yield StatusReport(**_base(**{name: mv}))
    for name in ("seq", "revs", "ovf"):
        for n in _U32_AXIS:
            yield StatusReport(**_base(**{name: n}))
            if name == "ovf":
                yield StatusReport(**_base(ovf=n, ovf_stuck=True))
            if name == "revs":
                yield StatusReport(**_base(revs=n, revs_unsaved=True))
    for gen in range(8):
        yield StatusReport(**_base(gen=gen))
    for fw in FW_SAMPLES:
        yield StatusReport(**_base(fw=fw))
    for k in range(1, 33):
        yield StatusReport(**_base(fw=_FW_CHARS[-k:]))
    for cfg in CFG_TEXTS:
        yield StatusReport(**_base(cfg=cfg))
    for steps in range(1 << 16):
        yield StatusReport(**_base(cfg=f"bad:{steps}"))
    yield longest_report()
    rng = random.Random(17)
    for _ in range(20_000):
        armed = rng.random() < 0.3
        yield StatusReport(
            seq=rng.choice((rng.randint(0, U32_MAX), rng.choice(_U32_AXIS))), armed=armed,
            why=0 if armed else rng.randint(0, 511),
            vbat_mv=rng.choice(_MV_AXIS), revs=rng.randint(0, U32_MAX),
            ovf=rng.choice((rng.randint(0, 50), rng.randint(0, U32_MAX))),
            gen=rng.randint(0, 7),
            fw="".join(rng.choice(_FW_CHARS) for _ in range(rng.randint(1, 32))),
            cfg=rng.choice(CFG_TEXTS + (f"bad:{rng.randint(0, U16_MAX)}",)),
            ovf_stuck=rng.random() < 0.2, pack_a_mv=rng.choice(_MV_AXIS),
            pack_b_mv=rng.choice(_MV_AXIS), revs_unsaved=rng.random() < 0.2)


def longest_report() -> StatusReport:
    """Every field at its longest: exactly LONGEST_LINE_LEN bytes on the line (234; the cap,
    REPORT_MAX_LEN, is 256 since plan Task 15)."""
    return StatusReport(seq=U32_MAX, armed=False, why=511, vbat_mv=9999, revs=U32_MAX,
                        ovf=U32_MAX, gen=7, fw="x" * 32, cfg="4rev,noair,nofloat",
                        ovf_stuck=True, pack_a_mv=9999, pack_b_mv=9999, revs_unsaved=True)


REPORT_FIELDS = tuple(f.name for f in fields(StatusReport))


def invalid_report_vectors():
    """Field sets the C type can hold but StatusReport refuses, one field at a time: a reason while armed; a figure under -1 (C's none) or over 9999; gen 8..255; fw empty, 33
    long, or with any other byte; cfg off the grammar, including `bad:` past the uint16 range
    and with a leading zero. Each is a dict of StatusReport's fields."""
    for why in range(1, 512):
        yield _base(armed=True, why=why)
    for why in (512, 513, 1024, 0xFFFF):              # past the nine reasons
        yield _base(why=why)
    for name in ("vbat_mv", "pack_a_mv", "pack_b_mv"):
        for mv in (-2, -1000, -(1 << 31), 10_000, 10_001, 65_535, (1 << 31) - 1):
            yield _base(**{name: mv})
    for gen in range(8, 256):
        yield _base(gen=gen)
    yield _base(fw="x" * 33)
    for b in range(1, 256):
        c = chr(b)
        if c not in _FW_CHARS:
            yield _base(fw=c)
            yield _base(fw="1.0" + c + "0")
    for cfg in ("", "0rev,air,float", "5rev,air,float", "1rev,air", "1rev,air,float,",
                "1rev,AIR,float", "1rev,noair,nofloat ", " 1rev,noair,nofloat", "bad:",
                "bad:01", "bad:-1", "bad:65536", "bad:99999", "bad:100000", "bad:1x",
                "1rev;air;float", "bad:00"):
        yield _base(cfg=cfg)



# ---------------------------------------------------------------------------
# Task 12: tick vectors
# ---------------------------------------------------------------------------

MS_MASK = 0xFFFF_FFFF


@dataclass(frozen=True)
class Vector:
    """A run of supervisor_tick: the state started at SupervisorState.at_power_up(start_ms,
    stored_revs, vrefint_cal), then `ticks`, each (now_ms, RawInputs) or a
    tests.supervisor_board.McuReset (at_power_up again, from its stored_revs and this
    vrefint_cal), and `expected`, the TickOutputs of each (now_ms, raw) tick in order."""
    name: str
    start_ms: int
    stored_revs: int
    vrefint_cal: int
    build: BuildInfo
    ticks: list
    expected: list


def board_vector(name: str, board) -> Vector:
    """The vector of a BoardModel that has run: the inputs it fed and the outputs it got. A
    reset_mcu() is kept in `ticks` as its McuReset, never dropped and never read as a tick."""
    from tests.supervisor_board import McuReset
    ticks, expected = [], []
    for entry in board.ticks:
        if isinstance(entry, McuReset):
            ticks.append(entry)
            continue
        now_ms, raw, out = entry
        ticks.append((now_ms, raw))
        expected.append(out)
    return Vector(name, board.start_ms & MS_MASK, board.stored_revs, board.vrefint_cal,
                  board.build, ticks, expected)


def scenario_vector(name: str) -> Vector:
    from tests.supervisor_board import SCENARIOS
    return board_vector(name, SCENARIOS[name]())


def scenario_vectors():
    from tests.supervisor_board import SCENARIOS
    for name in sorted(SCENARIOS):
        yield scenario_vector(name)


# ---- the edge cases: the boundaries Task 12's brief names, on the board ------------------

def _frame_layout(config: JuicerConfig, gen: int, start_ms: int) -> dict:
    """Where each part of a frame starting at start_ms is, in model ms: the segments' start
    times, and the indices of the lead, the first and last config pulses, the first field gap,
    the tail and the terminator."""
    segs = [(int(lv), int(ms)) for lv, ms in config_frame(config, gen)]
    starts, t = [], start_ms
    for _, ms in segs:
        starts.append(t)
        t += ms
    pulses = [i for i, (lv, _) in enumerate(segs) if lv == 0][:-1]
    gaps = [i for i, (lv, ms) in enumerate(segs) if lv == 1 and ms == 100]
    return {"segs": segs, "starts": starts, "end": t, "lead": 0, "first_pulse": pulses[0],
            "last_pulse": pulses[-1], "field_gap": gaps[0], "tail": len(segs) - 2,
            "terminator": len(segs) - 1}


_DEFAULT_CONFIG = JuicerConfig(1, NOMINAL_REVOLUTION_PERIOD_MS, NOMINAL_UL_PER_DOSE, True, True)


def _layouts(gen=0):
    """The default board's first frame (marked, F-R14) and its replay (unmarked), which starts
    where the first ends. Written from the frame, not from supervisor_board's constants."""
    from tests.supervisor_board import BATTERY_FIRST_OK_MS
    first = _frame_layout(_DEFAULT_CONFIG, gen, BATTERY_FIRST_OK_MS)
    return {"first": first, "replay": _frame_layout(_DEFAULT_CONFIG, gen, first["end"])}


def _stall_board(stalls, until_ms, **kw):
    from tests.supervisor_board import BoardModel
    board = BoardModel(None, **kw)
    for a, b in stalls:
        board.stall(a, b)
    return board.run(until_ms)


def _late_tick_board(at_ms: int, gap: int, frames_after: int = 2):
    """One late tick at at_ms, `gap` ms after the tick before it: a stall [at - gap + 1, at)."""
    lay = _layouts()["first"]
    frame = lay["end"] - lay["starts"][0]
    return _stall_board([(at_ms - gap + 1, at_ms)], at_ms + frames_after * frame + 1500)


# Stall lengths inside a segment: the shortest, the first late gap, a pulse's LOW reaching the
# abandon's terminator either side (30 and 31 for the 50 ms of Step 9t; 80 and 81 for the 100 ms
# before it, kept), the last in bound (a gap of 103 ms) and the first past it.
_STALLS_MS = (1, 2, 30, 31, 80, 81, 102, 103)
_INSIDE_MS = {"lead": 700, "last_pulse": 5, "field_gap": 10, "terminator": 10}


def _edge_cases() -> dict:
    from tests.supervisor_board import (
        BATTERY_FIRST_OK_MS, RESET_POINTS_MS, BoardModel, a_reset_mid_frame)
    cases = {}
    lays = _layouts()
    # F-R10, F-R11a: a stall of 1-103 ms inside the lead, the last config pulse, a field gap and
    # the terminator, of the marked first frame and of its unmarked replay.
    for which, lay in lays.items():
        for where, inside in _INSIDE_MS.items():
            at = lay["starts"][lay[where]] + inside
            for n in _STALLS_MS:
                cases[f"stall_{n}_ms_in_the_{where}_of_the_{which}_frame"] = (
                    lambda at=at, n=n: _stall_board([(at, at + n)], at + n + 9000))
    # F-R11a's 250 ms rule and F-R12a: stalls past 250 ms in a field gap (the replay's: the
    # first frame's is a scenario) and in the tail.
    rep = lays["replay"]
    for where, n in (("field_gap", 260), ("tail", 300)):
        at = rep["starts"][rep[where]] + 10
        cases[f"stall_{n}_ms_in_the_{where}_of_the_replay_frame"] = (
            lambda at=at, n=n: _stall_board([(at, at + n)], at + n + 9000))
    # ABANDONED_GAP_TO_LEAD_MS exactly: a late tick 249 and 250 ms into the replay's first field
    # gap (a stall from 10 ms in), the LOW then the lead, or the lead at once.
    for w in (249, 250):
        at = rep["starts"][rep["field_gap"]] + w
        cases[f"late_tick_{w}_ms_into_the_field_gap_of_the_replay_frame"] = (
            lambda at=at, w=w: _stall_board([(at - w + 10, at)], at + 9000))
    # F-R11c: a late tick inside the tail (2, 725 and 1449 ms in), and past its end by 1-300 ms
    # (the stall starting in the tail); F-R12a: a gap of exactly 103 and 104 ms in the tail.
    for which, lay in lays.items():
        tail, end = lay["starts"][lay["tail"]], lay["starts"][lay["terminator"]]
        for w in (2, 725, 1449):
            cases[f"late_tick_{w}_ms_into_the_tail_of_the_{which}_frame"] = (
                lambda at=tail + w: _late_tick_board(at, 2))
        for d in (1, 2, 100, 101, 102, 300):
            cases[f"late_tick_{d}_ms_past_the_tail_of_the_{which}_frame"] = (
                lambda at=end + d, g=d + 2: _late_tick_board(at, g))
        for g in (103, 104):
            cases[f"gap_of_{g}_ms_725_ms_into_the_tail_of_the_{which}_frame"] = (
                lambda at=tail + 725, g=g: _late_tick_board(at, g))
    # F-R15: a late tick 4 ms into the first preamble pulse, marked (the first frame) and not.
    for which, lay in lays.items():
        cases[f"late_tick_4_ms_into_the_first_pulse_of_the_{which}_frame"] = (
            lambda at=lay["starts"][lay["first_pulse"]] + 4: _late_tick_board(at, 2))
    # F-R12a's order (review 1, I-2): a gap past the bound from 4 ms into the first preamble
    # pulse of the unmarked replay, so the late tick finds the player still in that pulse (the
    # pulse is 20 ms; the gap ends past it). The mark is set before the abandon, so F-R15
    # restarts the lead with no LOW, and the attempt replays. Set after it, the result is the
    # same: the abandon's LOW is timed from the pulse's start, over 103 ms before, so it has
    # already run CONFIG_TERMINATOR_MS (50) and the abandon goes straight to the lead too.
    # The order matters only while TICK_GAP_BOUND_MS < CONFIG_TERMINATOR_MS, which
    # test_the_long_gap_bound_is_at_least_the_terminator pins as never.
    for g in (104, 150):
        cases[f"gap_of_{g}_ms_from_inside_the_first_pulse_of_the_replay_frame"] = (
            lambda at=rep["starts"][rep["first_pulse"]] + 4 + g - 1, g=g: _late_tick_board(at, g))
    # F-R14: a reset at each of the eight points of the first frame, generation 0 and 1.
    for where, ms in RESET_POINTS_MS.items():
        for gen in (0, 1):
            cases[f"reset_in_{where.replace(' ', '_')}_of_the_first_frame_gen_{gen}"] = (
                lambda at=BATTERY_FIRST_OK_MS + ms, gen=gen: a_reset_mid_frame(at, gen))
    # Task 5 review 1, H-2 here: the calibration word at and either side of its band.
    for cal in (0, VREFINT_CAL_MIN - 1, VREFINT_CAL_MIN, VREFINT_CAL_MAX, VREFINT_CAL_MAX + 1,
                U16_MAX):
        cases[f"vrefint_cal_{cal}"] = lambda cal=cal: _cal_board(cal)
    # The battery figure exactly at each threshold and one under it (literal, not the module's
    # constants, so that a threshold changed in one language only is a divergence here).
    for mv in (6900, 6899):
        cases[f"battery_exactly_{mv}_mv_from_power_up"] = lambda mv=mv: _exact_battery_board(
            [(0, mv)], 12_000)
    for mv in (6700, 6699):
        cases[f"battery_7400_then_exactly_{mv}_mv"] = lambda mv=mv: _exact_battery_board(
            [(0, 7400), (9000, mv)], 13_000)
    # A window whose rested ticks are exactly half unread (VREFINT reads 0 on every odd ms), and
    # one with one more unread than read: battery_step's `window_bad > window_n` either side.
    cases["vrefint_reads_0_on_every_other_tick"] = lambda: _alternating_vrefint_board(0)
    cases["vrefint_reads_0_on_every_other_tick_and_one_more"] = lambda: _alternating_vrefint_board(1)
    # VBAT_MIN_SAMPLES exactly (review 1, I-2): the second window holds 99, 100 and 101 rested
    # samples, the rest of it held unrested by a purge; the first is unread, so not OK.
    for n in (99, 100, 101):
        cases[f"a_window_of_exactly_{n}_rested_samples"] = lambda n=n: _rested_window_board(n)
    # Review Focus 1 (review 1, M-5): the tube hold and the overflow clear across the clock wrap.
    cases["tube_button_held_2600_ms_across_the_ms_wrap"] = _tube_across_the_wrap_board
    for before in (3, 1):
        cases[f"overflow_latch_set_{before}_ms_before_the_ms_wrap"] = (
            lambda before=before: _overflow_across_the_wrap_board(before))
    # Task 4 review 1, H-2: the stored count at and past REVS_MAX, and the step count
    # saturating under a purge, with a persist crossing the bound.
    for stored in (21_474_836 - 100, 21_474_836, 21_474_837, MS_MASK):
        cases[f"stored_revs_{stored}_and_a_purge"] = lambda stored=stored: _bound_board(stored)
    # Step 9u: a press that reaches its limit 1000 steps in, over a reset, and one let go just short.
    for left in (1000, 1001):
        cases[f"a_press_of_1000_steps_with_{left}_left_and_a_reset"] = (
            lambda left=left: _press_board(left))
    return cases


def _press_board(left):
    """An armed box resets with `left` steps of the press limit to go (the kept word is set by hand: the
    whole 81 000 would be 81 s of ticks), and PRIME is held over the reset and for 1000 steps; at the end
    another reset, with whatever was kept. PRIME again, and it runs until it is armed."""
    from tests.supervisor_board import ARMED_MS, BoardModel
    board = BoardModel(None).run(ARMED_MS + 500)
    board.prime_or_purge(ARMED_MS + 501, ARMED_MS + 1702)       # 6 revolutions and a step: no park
    board.run(ARMED_MS + 701)
    board.kept = supervisor.PRESS_LIMIT_STEPS - left
    board.reset_mcu()
    board.run(ARMED_MS + 1703)
    board.reset_mcu()
    board.run(ARMED_MS + 2500)
    board.prime_or_purge(ARMED_MS + 2501, ARMED_MS + 3501)
    return board.run(ARMED_MS + 14_000)


def _cal_board(cal):
    from tests.supervisor_board import ARMED_MS, BoardModel
    return BoardModel(None, vrefint_cal=cal).run(ARMED_MS + 1500)


def exact_reading(mv: int, cal: int = 1654) -> tuple[int, int]:
    """(vbat_raw, vrefint_raw), near a 3.3 V rail, whose reading (vbat_reading: plausible, and
    floored as C floors it) is exactly `mv`."""
    for d in range(400):
        for vref in (1504 + d, 1504 - d):
            v = -(-mv * vref * ADC_FULL_SCALE // (4 * VREFINT_CAL_VDDA_MV * cal))
            if v <= ADC_FULL_SCALE and vbat_reading(v, vref, cal) == mv:
                return v, vref
    raise ValueError(f"no reading of exactly {mv} mV at cal {cal}")


def _exact_battery_board(steps, until_ms):
    from tests.supervisor_board import BoardModel
    board = BoardModel(None)
    for at, mv in steps:
        v, vref = exact_reading(mv, board.vrefint_cal)
        board.at(at, vbat_raw=v, vrefint_raw=vref)
    return board.run(until_ms)


def _alternating_vrefint_board(extra_bad):
    """VREFINT reads 0 on every odd ms, so each 1000 ms window has 500 unread rested ticks and
    500 read; with extra_bad, also on the first ms of each window (ms % 1000 == 0): 501 to 499."""
    from tests.supervisor_board import ARMED_MS, BoardModel

    def script(board):
        t = int(board.t)
        bad = t % 2 == 1 or (extra_bad and t % 1000 == 0)
        board.env["vrefint_raw"] = 0 if bad else None
    return BoardModel(script).run(ARMED_MS + 2000)


def _rested_window_board(n):
    """VREFINT reads 0 through the first window (0-999 ms), so it closes not OK. A purge of 1000
    steps, from before that window ends to a last edge at 1900 - n ms, leaves the second window
    (1000-1999 ms) exactly n rested ticks, from VBAT_REST_MS after that edge: 99, 100 or 101
    either side of VBAT_MIN_SAMPLES. Written from the literal 100, not the module's constants."""
    from tests.supervisor_board import BoardModel
    board = BoardModel(None)
    board.at(0, vrefint_raw=0)
    board.at(1000, vrefint_raw=None)
    last_edge = 1900 - n
    board.prime_or_purge(last_edge - 1000, last_edge)         # 5 revolutions: no park
    return board.run(13_000)


def _tube_across_the_wrap_board():
    """A good board starting 3 s before 2**32 with 37 revolutions stored: the tube button held
    from 1 s before the wrap to 1.6 s after it, so the 2 s hold ends after the wrap."""
    from tests.supervisor_board import BoardModel
    w = 1 << 32
    board = BoardModel(None, start_ms=w - 3000, stored_revs=37)
    board.at(w - 1000, tube_button=0)
    board.at(w + 1600, tube_button=1)
    return board.run(w + 9000)


def _overflow_across_the_wrap_board(before):
    """A good board starting 2 s before 2**32; the overflow latch set `before` ms before the
    wrap, so its 5 ms clear ends after it, and again 3 s later."""
    from tests.supervisor_board import BoardModel
    w = 1 << 32
    board = BoardModel(None, start_ms=w - 2000)
    board.overflow_at(w - before - 0.5)
    board.overflow_at(w + 3000.5)
    return board.run(w + 9000)


def _bound_board(stored):
    from tests.supervisor_board import ARMED_MS, bypass_board
    board = bypass_board(stored_revs=stored)
    board.prime_or_purge(ARMED_MS + 500, ARMED_MS + 25_500)     # 25 000 steps: 125 revolutions
    return board.run(ARMED_MS + 30_000)


EDGE_CASES = _edge_cases()


def edge_vector(name: str) -> Vector:
    return board_vector(name, EDGE_CASES[name]())


def edge_vectors():
    for name in sorted(EDGE_CASES):
        yield edge_vector(name)


# ---- seeded random inputs, open loop ------------------------------------------------------

# Per vector, the battery's exact readings over time (literal, not the module's thresholds):
# (from ms, mV), None for no reading (a saturated VBAT conversion).
_BATTERY_PROFILES = (
    ((0, 7400),), ((0, 6900),), ((0, 6899),), ((0, 7400), (2000, 6700)),
    ((0, 7400), (2000, 6699)), ((0, 9000), (3000, None)), ((0, 6000), (1500, 7400)),
)
_JITTERS = ("punctual", "rare", "uniform", "long")
_CALS = (1654, 1654, 1654, 1654, VREFINT_CAL_MIN, VREFINT_CAL_MAX, VREFINT_CAL_MIN - 1,
         VREFINT_CAL_MAX + 1, 0)
_STORED = (0, 37, 99, 150, 21_474_836 - 1, 21_474_836, 21_474_837, MS_MASK)
_DIPS = (200, 200, 400, 600, 800, 0, 201, 1000, U16_MAX)


def _gap(rng, jitter) -> int:
    if jitter == "punctual":
        return 1
    if jitter == "uniform":
        return rng.randint(1, 3)
    if rng.random() < 0.0003:
        return rng.randint(2, 3)
    if jitter == "long" and rng.random() < 0.0002:
        return rng.choice((103, 104, 150, 251, 300))
    return 1


def _random_vector(rng, name, ms, start_ms, generation, k) -> Vector:
    from tests.supervisor_board import McuReset, cascade_read, pack_samples
    jitter = _JITTERS[k % len(_JITTERS)]
    profile = _BATTERY_PROFILES[k % len(_BATTERY_PROFILES)]
    calm = k % 3 == 0              # a good board left alone: these arm, unless jittered
    cal = rng.choice(_CALS[:6] if calm else _CALS)
    exact_cal = cal if VREFINT_CAL_MIN <= cal <= VREFINT_CAL_MAX else 1654
    stored = rng.choice(_STORED)
    build = BuildInfo(rng.randint(0, POLICY_GENERATION_MAX) if generation is None
                      else generation, "0.0.0-test")
    activity = 0.0 if calm else rng.choice((0.3, 1.0, 3.0))
    bypass = 0 if rng.random() < 0.25 else 1
    dip = rng.choice(_DIPS[:5] if calm else _DIPS)
    until = {f: -1 for f in ("abd", "float", "chatter", "gate", "steps", "tube", "ovf")}
    if not calm and rng.random() < 0.15:
        until["gate"] = rng.randint(100, 3000)          # the gate closed from power-up
    reset_at = rng.randint(500, ms - 500) if not calm and rng.random() < 0.3 else None
    # Step 9u: in three vectors of four the steps are doses asked for (while armed: the preset's own
    # count, a gap of 50 ms or more before each) or a button's (the gate closed over them), so the
    # box stays armed; in the fourth they come as they like, with 0 to 20 requests, and the limit acts.
    wild, requests, dose_left, dose_end = k % 4 == 1, 0, 0, -50
    readings = {mv: (exact_reading(mv, exact_cal) if mv is not None else (ADC_FULL_SCALE, 1504))
                for _, mv in profile}

    def chance(per_ms):
        return rng.random() < per_ms * activity

    s = SupervisorState.at_power_up(start_ms, stored, cal)
    last_persist = min(stored, 21_474_836)
    hw, t, ticks, expected = 0, 0, [], []
    while True:
        gap = _gap(rng, jitter)
        if t + gap > ms:
            break
        if reset_at is not None and t < reset_at <= t + gap:
            now = (start_ms + reset_at) & MS_MASK
            kept = expected[-1].kept if expected else 0
            ticks.append(McuReset(now, last_persist, kept))
            s = SupervisorState.at_power_up(now, last_persist, cal, kept)
            hw = requests = dose_left = 0
        t += gap
        if chance(1 / 4000):
            until["abd"] = t + rng.randint(1, 400)
        if chance(1 / 4000):
            until["float"] = t + rng.randint(1, 400)
        if chance(1 / 8000):
            until["chatter"] = t + rng.randint(5, 60)
        if chance(1 / 5000):
            until["gate"] = t + rng.choice((1, 2, 50, 200, 500, 1500))
        if rng.random() < 1 / (3000 if wild else 700):
            can_dose = s.arm_sw and t >= until["gate"]
            if wild:
                until["steps"] = t + rng.randint(50, 1500)
                requests += rng.choice((0, 1, 3, 20))
            elif can_dose and preset_is_legal(dip) and not dose_left and t >= dose_end + 50:
                dose_left = dip + rng.randint(0, 1)
                requests += 1
            elif not can_dose and not calm:
                until["steps"] = t + rng.randint(50, 1500)
                until["gate"] = max(until["gate"], until["steps"] + 1)
        if chance(1 / 6000):
            until["tube"] = t + rng.choice((500, 1999, 2000, 2001, 2600))
        if rng.random() < 1 / 2000:
            until["ovf"] = t + rng.randint(1, 30)
        if chance(1 / 8000):
            dip = rng.choice(_DIPS)
        if chance(1 / 20000):
            bypass = 1 - bypass
        if t < until["steps"]:
            hw = (hw + gap) & 0xFFFF
        elif dose_left:
            steps = min(gap, dose_left)
            hw = (hw + steps) & 0xFFFF
            dose_left -= steps
            dose_end = t
        mv = [m for at, m in profile if at <= t][-1]
        vbat_raw, vrefint_raw = readings[mv]
        if rng.random() < 1 / 500:
            vrefint_raw = rng.choice((0, 3, ADC_FULL_SCALE))
        pack_a = vbat_raw if rng.random() < 0.9 else rng.choice((0, 50, ADC_FULL_SCALE))
        pack_b = rng.choice((vbat_raw, 40)) if k % 2 else vbat_raw
        float_sw = int(t < until["float"]) if t >= until["chatter"] else t & 1
        raw = RawInputs(
            abd_out=int(t < until["abd"]), float_sw=float_sw, bypass=bypass,
            preset_samples=pack_samples(cascade_read(dip)), vbat_raw=vbat_raw,
            vrefint_raw=vrefint_raw, gate=int(t >= until["gate"]), step_count=hw,
            tube_button=int(t >= until["tube"]), queue_overflow=int(t < until["ovf"]),
            pack_a_raw=pack_a, pack_b_raw=pack_b,
            # Task 15: a failed flash write held for 1.5 s in every 7 s, from the clock alone,
            # so the random draws (and every vector recorded before it) are unchanged.
            log_unsaved=int(t % 7000 >= 5500), request_count=requests & 0xFFFF)
        now = (start_ms + t) & MS_MASK
        s, out = supervisor_tick(s, raw, now, build)
        if not s.arm_sw:
            dose_left = 0                                # ARM falling ends the dose
        if out.persist_revs is not None:
            last_persist = out.persist_revs
        ticks.append((now, raw))
        expected.append(out)
    return Vector(name, start_ms, stored, cal, build, ticks, expected)


def random_vectors(seed: int, n: int, ms: int, generation: int | None = 0) -> list[Vector]:
    """n vectors of `ms` ms each, from seeded random inputs, run open loop through
    supervisor_tick. Every fourth starts at 2**32 - 5000 ms, so the clock wraps inside it. Each
    cycles through a battery profile (exact readings at and either side of both thresholds)
    and a tick spacing: every 1 ms, 1 ms with rare 2-3 ms gaps, 1-3 ms throughout, or rare gaps
    with a few of 103-300 ms. Every third vector is calm: a legal preset, a calibration in its
    band, and nothing but STEP runs and the overflow latch, so that it can arm. In the others,
    inputs come and go in bursts, at a rate per vector from occasional to busy: air, the float (and chatter at the tick rate), the gate, STEP runs, the tube button,
    the overflow latch, the DIP word and the bypass link; VREFINT glitches; and one MCU reset in
    about one vector in five. `generation` is the build's (None: random per vector)."""
    rng = random.Random(f"wl-juicer random_vectors {seed}")
    out = []
    for k in range(n):
        start = (1 << 32) - 5000 if k % 4 == 3 else rng.randint(0, 10_000)
        out.append(_random_vector(rng, f"random(seed={seed})#{k}", ms, start, generation, k))
    return out


# ---- the dump and the policy fingerprint ----------------------------------------------------

def change_list(rows: list[dict]) -> list:
    """[[index, {field: value}], ...]: every field at index 0, then only what changed."""
    out, prev = [], {}
    for i, row in enumerate(rows):
        diff = {k: v for k, v in row.items() if k not in prev or prev[k] != v}
        if diff:
            out.append([i, diff])
        prev = row
    return out


def _out_row(o: TickOutputs) -> dict:
    return {"arm_sw_mcu": o.arm_sw_mcu, "cfg_pulse_mcu": o.cfg_pulse_mcu,
            "overflow_clr_mcu": o.overflow_clr_mcu, "motor_cut_mcu": o.motor_cut_mcu,
            "kept": o.kept, "persist_revs": o.persist_revs,
            "report": None if o.report is None else o.report.decode("ascii")}


def vector_record(v: Vector) -> dict:
    """A Vector as the dump writes it: inputs and outputs as change lists over its ticks
    (`gap_ms` is each tick's now_ms less the one before, the first's less start_ms; `ticks`
    is how many there are), and each MCU reset as [the index of the tick after it, now_ms,
    stored_revs, kept]."""
    from tests.supervisor_board import McuReset
    inputs, resets, prev = [], [], v.start_ms
    for entry in v.ticks:
        if isinstance(entry, McuReset):
            resets.append([len(inputs), entry.now_ms, entry.stored_revs, entry.kept])
            prev = entry.now_ms
            continue
        now, raw = entry
        row = {f.name: getattr(raw, f.name) for f in fields(RawInputs)}
        row["gap_ms"] = (now - prev) & MS_MASK
        inputs.append(row)
        prev = now
    return {"name": v.name, "start_ms": v.start_ms, "stored_revs": v.stored_revs,
            "vrefint_cal": v.vrefint_cal,
            "build": {"policy_generation": v.build.policy_generation,
                      "fw_version": v.build.fw_version},
            "resets": resets, "ticks": len(inputs), "inputs": change_list(inputs),
            "outputs": change_list([_out_row(o) for o in v.expected])}


# THE FINGERPRINT'S INPUTS ARE FROZEN (Task 12 review 1, I-1; ruling F-R22). They are the inputs
# of every scenario vector, every edge vector and random_vectors(seed=1, n=20, ms=20_000), as
# recorded once into FINGERPRINT_INPUTS by `python3 -m tests.policy_vectors
# --record-fingerprint-inputs` and committed. policy_fingerprint replays those recorded inputs
# through supervisor_tick, so an edit to a generator, a scenario or the board model cannot move
# it; only a change to what supervisor_tick does with the same inputs can. Recording again is a
# deliberate step: it changes the committed file and the fingerprint together, in one diff.
FINGERPRINT_INPUTS = Path(__file__).resolve().parent / "policy_fingerprint_inputs.jsonl.gz"
FINGERPRINT_RANDOM = dict(seed=1, n=20, ms=20_000)


def fingerprint_input_vectors():
    """What --record-fingerprint-inputs records: the scenario, edge and random vectors. 20 s
    random vectors, because a good box first arms 8160 ms after power-up (F-R14)."""
    return itertools.chain(scenario_vectors(), edge_vectors(),
                           random_vectors(**FINGERPRINT_RANDOM, generation=0))


def input_record(v: Vector) -> dict:
    """vector_record without its outputs: the inputs alone, which is what is frozen."""
    rec = vector_record(v)
    del rec["outputs"]
    return rec


def record_fingerprint_inputs(path=FINGERPRINT_INPUTS) -> int:
    """Write the fingerprint's inputs, one input_record per line, gzip-compressed (mtime 0, so
    the same inputs give the same bytes). Returns how many records it wrote."""
    n = 0
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        for v in fingerprint_input_vectors():
            line = json.dumps(input_record(v), sort_keys=True, separators=(",", ":")) + "\n"
            gz.write(line.encode("ascii"))
            n += 1
    return n


def read_input_records(path=FINGERPRINT_INPUTS):
    """Every recorded record, decoded: (name, start_ms, stored_revs, vrefint_cal, ticks), the
    ticks as Vector.ticks has them, McuResets included."""
    from tests.supervisor_board import McuReset
    with gzip.open(path, "rt", encoding="ascii") as f:
        for line in f:
            rec = json.loads(line)
            changes = {i: d for i, d in rec["inputs"]}
            resets = {}
            for i, *reset in rec["resets"]:
                resets.setdefault(i, []).append(McuReset(*reset))
            row, prev, ticks = {}, rec["start_ms"], []
            for k in range(rec["ticks"] + 1):
                for reset in resets.get(k, ()):
                    ticks.append(reset)
                    prev = reset.now_ms
                if k == rec["ticks"]:
                    break
                row.update(changes.get(k, {}))
                prev = (prev + row["gap_ms"]) & MS_MASK
                # A field recorded after the inputs were (Task 15's log_unsaved) takes its
                # default, which is what the recording ran with.
                ticks.append((prev, RawInputs(**{f.name: row[f.name]
                                                  for f in fields(RawInputs) if f.name in row})))
            yield rec["name"], rec["start_ms"], rec["stored_revs"], rec["vrefint_cal"], ticks


def fingerprint_document(path=FINGERPRINT_INPUTS) -> dict:
    """The arming policy's projection, which policy_fingerprint hashes:
    - `withheld_by`: every ArmInputs of arm_input_vectors() and what withholds ARM;
    - `legal_presets`: every uint16 preset_is_legal accepts;
    - `frames`: the 16 configurations' frames at generation 0;
    - `runs`: for every record in FINGERPRINT_INPUTS, the arm_sw_mcu (with motor_cut_mcu) and
      cfg_pulse_mcu change lists supervisor_tick gives on its recorded inputs, open loop, at generation 0.
    Generation 0 throughout, so that bumping POLICY_GENERATION alone changes nothing here."""
    from tests.supervisor_board import McuReset
    build = BuildInfo(0, "0.0.0-fingerprint")
    runs = []
    for name, start_ms, stored, cal, ticks in read_input_records(path):
        s = SupervisorState.at_power_up(start_ms, stored, cal)
        arm, cfg = [], []
        for entry in ticks:
            if isinstance(entry, McuReset):
                s = SupervisorState.at_power_up(entry.now_ms, entry.stored_revs, cal, entry.kept)
                continue
            s, out = supervisor_tick(s, entry[1], entry[0], build)
            arm.append({"arm_sw_mcu": out.arm_sw_mcu, "motor_cut_mcu": out.motor_cut_mcu})
            cfg.append({"cfg_pulse_mcu": out.cfg_pulse_mcu})
        runs.append({"name": name, "arm": change_list(arm), "cfg": change_list(cfg)})
    return {
        "withheld_by": [[i.abd_out_high, i.air_sensor_bypassed, i.reservoir_above_float,
                         i.dip_preset_steps, i.battery_ok, i.gate_open, i.gate_silent,
                         i.doses_within_limit, i.press_within_limit, withheld_by(i)]
                        for i in arm_input_vectors()],
        "legal_presets": [k for k in range(1 << 16) if preset_is_legal(k)],
        "frames": [[c.revolutions_per_dose, c.air_sensor_fitted, c.float_switch_fitted,
                    [[int(lv), int(ms)] for lv, ms in config_frame(c, 0)]]
                   for c in all_configs()],
        "runs": runs,
    }


def policy_fingerprint(path=FINGERPRINT_INPUTS) -> str:
    """sha256 of fingerprint_document() as canonical JSON (sort_keys, no spaces).
    firmware/core/policy_generations.json records it per POLICY_GENERATION."""
    doc = json.dumps(fingerprint_document(path), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(doc.encode("ascii")).hexdigest()


def dump(path: str) -> int:
    """Every scenario vector, every edge vector, and the fingerprint's random vectors, as the
    generators give them now, one JSON object per line. Returns how many it wrote."""
    n = 0
    with open(path, "w") as f:
        for v in fingerprint_input_vectors():
            f.write(json.dumps(vector_record(v), sort_keys=True, separators=(",", ":")) + "\n")
            n += 1
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m tests.policy_vectors")
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--dump", metavar="PATH",
                      help="write every tick vector as JSON Lines to PATH")
    what.add_argument("--record-fingerprint-inputs", action="store_true",
                      help=f"record the fingerprint's inputs again into {FINGERPRINT_INPUTS.name} "
                           "(then record the new fingerprint in "
                           "firmware/core/policy_generations.json)")
    args = ap.parse_args(argv)
    if args.dump:
        n = dump(args.dump)
        print(f"{n} vectors written to {args.dump}")
        return 0
    n = record_fingerprint_inputs()
    print(f"{n} input records written to {FINGERPRINT_INPUTS}; "
          f"policy fingerprint now {policy_fingerprint()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
