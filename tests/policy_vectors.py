# tests/policy_vectors.py
"""Input vectors for holding the C core to the Python policy (plan 2026-11-07 Task 11).

Each generator yields inputs only; the expected outputs are always computed from
wl_juicer.supervisor and wl_juicer.status_link at test time, never stored, so the Python stays
the one specification. Where an input space is small enough the vectors are the whole of it
(every uint16 DIP word, every uint8 level, every generation byte); where it is not, they are its
boundaries, every value along each axis that matters, and a seeded random sample.

`python_constants()` is the other half of the constants check: every module-level constant of
supervisor.py and status_link.py that the C core shares, by name, as an int.
"""
from __future__ import annotations

import itertools
import random
from dataclasses import fields

from wl_juicer import status_link, supervisor
from wl_juicer.status_link import StatusReport, U32_MAX
from wl_juicer.supervisor import (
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
)
from wl_juicer.witness import JuicerConfig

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
)
NOT_SHARED = {
    "NOMINAL_REVOLUTION_PERIOD_MS": "fills JuicerConfig only; wlj_config_t has no period",
    "NOMINAL_UL_PER_DOSE": "fills JuicerConfig only; wlj_config_t has no volume",
    "EDGE_JITTER_ALLOWANCE_MS": "a float; C carries FRAME_LATE_TICK_MS, derived from it",
    "STATUS_PREFIX": "text; held byte for byte by the report vectors",
    "OVF_STUCK_MARK": "text; held byte for byte by the report vectors",
    "WHY_NAMES": "text; held byte for byte by the report vectors (every why 0..63)",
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
    MAX_REVOLUTIONS), and the top of the range."""
    values = set(range(0, 1001))
    values |= set(range(0, U16_MAX + 1, STEPS_PER_REVOLUTION))
    values |= {U16_MAX - 1, U16_MAX}
    return sorted(values)


ARM_BOOLS = ("abd_out_high", "air_sensor_bypassed", "reservoir_above_float", "battery_ok",
             "gate_open")


def arm_input_vectors():
    """Every combination of ArmInputs' five bools, at every preset on _preset_axis()."""
    for bits in itertools.product((False, True), repeat=len(ARM_BOOLS)):
        flags = dict(zip(ARM_BOOLS, bits))
        for steps in _preset_axis():
            yield ArmInputs(dip_preset_steps=steps, **flags)


REPORT_WHY_PRESETS = (0, 1, 199, 200, 201, 400, 600, 800, 1000, 65400, U16_MAX)


def report_why_vectors():
    """(ArmInputs, frame_playing, pending_arm, armed): every combination of the five bools and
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
            yield (ArmInputs(False, bypassed, True, steps, True, True), float_fitted)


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
    - why: every value 0..63 disarmed, and 0 armed;
    - vbat, pack A and pack B: None and every mV 0..9999, each in turn;
    - seq, revs and ovf: 0, 1, every 10**k and 10**k - 1, and the top of the range, with
      ovf_stuck either way for ovf;
    - gen: 0..7; fw: every character the line allows, in strings of 1 to 32;
    - cfg: the 16 configuration texts and `bad:` with every uint16;
    - the longest line there is (208 bytes), and 20 000 seeded random reports with every field
      drawn at once."""
    for why in range(64):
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
            why=0 if armed else rng.randint(0, 63),
            vbat_mv=rng.choice(_MV_AXIS), revs=rng.randint(0, U32_MAX),
            ovf=rng.choice((rng.randint(0, 50), rng.randint(0, U32_MAX))),
            gen=rng.randint(0, 7),
            fw="".join(rng.choice(_FW_CHARS) for _ in range(rng.randint(1, 32))),
            cfg=rng.choice(CFG_TEXTS + (f"bad:{rng.randint(0, U16_MAX)}",)),
            ovf_stuck=rng.random() < 0.2, pack_a_mv=rng.choice(_MV_AXIS),
            pack_b_mv=rng.choice(_MV_AXIS))


def longest_report() -> StatusReport:
    """Every field at its longest: exactly REPORT_MAX_LEN bytes on the line."""
    return StatusReport(seq=U32_MAX, armed=False, why=63, vbat_mv=9999, revs=U32_MAX,
                        ovf=U32_MAX, gen=7, fw="x" * 32, cfg="4rev,noair,nofloat",
                        ovf_stuck=True, pack_a_mv=9999, pack_b_mv=9999)


REPORT_FIELDS = tuple(f.name for f in fields(StatusReport))


def invalid_report_vectors():
    """Field sets the C type can hold but StatusReport refuses, one field at a time: why 64..255;
    a reason while armed; a figure under -1 (C's none) or over 9999; gen 8..255; fw empty, 33
    long, or with any other byte; cfg off the grammar, including `bad:` past the uint16 range
    and with a leading zero. Each is a dict of StatusReport's fields."""
    for why in range(64, 256):
        yield _base(why=why)
    for why in range(1, 64):
        yield _base(armed=True, why=why)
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
