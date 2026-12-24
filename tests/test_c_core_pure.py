# tests/test_c_core_pure.py
"""The C core's pure functions agree with the Python policy on every vector (plan 2026-11-07
Task 11).

wl_xreward/supervisor.py and status_link.py are the specification; firmware/core/ mirrors their
pure functions, and these tests hold the two together. Every comparison names the first vector
on which they differ, and counts its vectors, so a generator that collapses fails too.
"""
from __future__ import annotations

import ctypes
import itertools
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import toolchains
from tests.ccore import (
    CFG_TEXT_CAP,
    CORE,
    CORE_SOURCES,
    FIRMWARE,
    FRAME_MAX_SEGMENTS,
    REPORT_MAX_LEN,
    ArmInputsC,
    Config,
    Report,
    Segment,
    c_config_text,
    c_constants,
    c_crc8,
    c_format,
    c_frame,
    c_vbat,
    c_vbat_reading,
    c_withheld,
    first_difference,
    load_core,
    report_fields,
    to_c_config,
    to_c_inputs,
    to_c_report,
)
from tests.policy_vectors import (
    LEVEL_FUNCTIONS,
    NOT_SHARED,
    SHARED,
    _base,
    all_configs,
    announced_config_vectors,
    arm_input_vectors,
    config_text_vectors,
    crc_vectors,
    frame_vectors,
    illegal_generation_vectors,
    invalid_report_vectors,
    level_vectors,
    longest_report,
    preset_vectors,
    python_constants,
    python_module_constants,
    report_vectors,
    report_why_vectors,
    vbat_vectors,
)
from tests.supervisor_board import cascade_read, pack_samples
from wl_xreward import supervisor
from wl_xreward import status_link
from wl_xreward.status_link import StatusReport, config_text, crc8, format_status_line
from wl_xreward.supervisor import (
    ADC_FULL_SCALE,
    LoopState,
    announced_config,
    arm_inputs_from_levels,
    arm_sw_mcu_level,
    cfg_pulse_mcu_level,
    config_frame,
    elapsed_ms,
    overflow_clr_mcu_level,
    preset_from_samples,
    preset_is_legal,
    report_why,
    should_arm,
    vbat_mv_from_adc,
    vbat_reading,
    withheld_by,
)

ARM_GCC = shutil.which("arm-none-eabi-gcc")
ARM_NM = shutil.which("arm-none-eabi-nm")
NO_ARM_GCC = ("arm-none-eabi-gcc not found: it is wl.yaml's third_party arm-none-eabi-gcc "
              "(where: dws), the target compiler")


@pytest.fixture(scope="module")
def core():
    return load_core()


def assert_agree(result, expected_count=None, at_least=None):
    n, diff = result
    assert diff is None, diff
    if expected_count is not None:
        assert n == expected_count, f"ran {n} vectors, expected {expected_count}"
    if at_least is not None:
        assert n >= at_least, f"ran only {n} vectors, expected at least {at_least}"


# ---------------------------------------------------------------------------
# Constants and layout
# ---------------------------------------------------------------------------

def test_every_shared_constant_has_the_same_value_in_c_and_python(core):
    assert core.wlj_constants_count() == len(SHARED)
    assert core.wlj_sizeof_constants() == 4 * len(SHARED)
    c, py = c_constants(core, SHARED), python_constants()
    diff = next((f"{n}: C {c[n]}, Python {py[n]}" for n in SHARED if c[n] != py[n]), None)
    assert diff is None, f"first differing constant: {diff}"


def test_every_python_constant_is_classified():
    """A constant added to supervisor.py or status_link.py must be shared with C or say why
    not, so that nothing the policy reads is missing from the C core unnoticed."""
    names = set(python_module_constants())
    assert names - set(SHARED) - set(NOT_SHARED) == set()
    assert set(SHARED) | set(NOT_SHARED) <= names            # nothing stale in the lists
    assert not set(SHARED) & set(NOT_SHARED)


def test_every_structure_mirror_is_the_size_the_c_says(core):
    for mirror, fn in ((Config, core.wlj_sizeof_config), (Segment, core.wlj_sizeof_segment),
                       (ArmInputsC, core.wlj_sizeof_arm_inputs),
                       (Report, core.wlj_sizeof_report)):
        assert ctypes.sizeof(mirror) == fn(), mirror.__name__


def test_the_mirror_field_order_round_trips_through_the_c(core):
    """Sizes can agree with fields swapped; a value read back through a C function cannot."""
    for steps in (200, 201):
        i = supervisor.ArmInputs(True, False, True, steps, False, True, False, True, False)
        assert c_withheld(core, i) == withheld_by(i)
    r = longest_report()
    assert c_format(core, r) == format_status_line(r)


def test_the_longest_frame_and_cfg_text_fit_the_c_buffers(core):
    """The two C-only sizes, read from the C itself (the cfg array's own sizeof, which padding
    in wlj_report_t cannot hide; Task 11 review 1, M-5), are exactly what the Python's longest
    frame and longest configuration text need."""
    assert core.wlj_sizeof_report_cfg() == CFG_TEXT_CAP
    assert core.wlj_frame_max_segments() == FRAME_MAX_SEGMENTS
    longest = max(len(config_frame(c, g)) for c, g in frame_vectors())
    assert longest == FRAME_MAX_SEGMENTS
    assert max(len(config_text(c, s)) for c, s in config_text_vectors()) == CFG_TEXT_CAP - 1
    assert len(format_status_line(longest_report())) == status_link.LONGEST_LINE_LEN
    assert status_link.LONGEST_LINE_LEN <= REPORT_MAX_LEN


# ---------------------------------------------------------------------------
# The DIP word, the preset, the arming
# ---------------------------------------------------------------------------

def test_every_one_of_the_65536_dip_words_decodes_identically(core):
    assert_agree(first_difference(
        preset_vectors(), lambda w: core.wlj_preset_from_samples(pack_samples(cascade_read(w))),
        lambda w: w, describe=lambda w: f"DIP word {w:#06x}"), expected_count=1 << 16)


def test_every_packed_sample_word_decodes_as_the_python_does(core):
    assert_agree(first_difference(
        preset_vectors(), core.wlj_preset_from_samples, preset_from_samples,
        describe=lambda s: f"samples {s:#06x}"), expected_count=1 << 16)


def test_preset_legality_agrees_on_every_uint16(core):
    assert_agree(first_difference(
        preset_vectors(), core.wlj_preset_is_legal, preset_is_legal,
        describe=lambda s: f"steps {s}"), expected_count=1 << 16)


def test_withheld_by_agrees_on_every_arm_input_combination(core):
    assert_agree(first_difference(arm_input_vectors(), lambda i: c_withheld(core, i),
                                  withheld_by), at_least=32 * 1300)


def test_should_arm_agrees_on_every_arm_input_combination(core):
    assert_agree(first_difference(
        arm_input_vectors(), lambda i: core.wlj_should_arm(ctypes.byref(to_c_inputs(i))),
        should_arm), at_least=32 * 1300)


def test_report_why_agrees_with_its_announcing_clause(core):
    """report_why exactly: 0 while armed, else withheld_by plus REASON_ANNOUNCING while a frame
    plays, while an arm is pending, or while nothing withholds ARM (why == 0)."""
    marker = object()             # report_why reads only whether a player exists

    def py(v):
        i, playing, pending, armed = v
        return report_why(i, LoopState(pending_arm=pending), marker if playing else None, armed)

    def c(v):
        i, playing, pending, armed = v
        return core.wlj_report_why(ctypes.byref(to_c_inputs(i)), playing, pending, armed)

    assert_agree(first_difference(report_why_vectors(), c, py), expected_count=256 * 11 * 8)


def test_announced_config_agrees_and_refuses_an_illegal_preset(core):
    def py(v):
        i, float_fitted = v
        try:
            k = announced_config(i, 300.0, 0.0, float_fitted)
        except ValueError:
            return None
        return (k.revolutions_per_dose, k.air_sensor_fitted, k.float_switch_fitted)

    def c(v):
        i, float_fitted = v
        out = Config()
        if not core.wlj_announced_config(ctypes.byref(to_c_inputs(i)), float_fitted,
                                         ctypes.byref(out)):
            return None
        return (out.revs, out.air_fitted, out.float_fitted)

    assert_agree(first_difference(announced_config_vectors(), c, py), expected_count=11 * 4)


@pytest.mark.parametrize("name", LEVEL_FUNCTIONS)
def test_every_level_meaning_agrees_on_every_uint8(core, name):
    assert_agree(first_difference(level_vectors(), getattr(core, f"wlj_{name}"),
                                  getattr(supervisor, name),
                                  describe=lambda lv: f"{name}({lv})"), expected_count=256)


def test_the_mcu_output_levels_agree(core):
    for b in (False, True):
        assert core.wlj_overflow_clr_mcu_level(b) == overflow_clr_mcu_level(b)
        assert core.wlj_arm_sw_mcu_level(b) == arm_sw_mcu_level(b)
        assert core.wlj_motor_cut_mcu_level(b) == supervisor.motor_cut_mcu_level(b) == int(b)
    for net in (0, 1):
        assert core.wlj_cfg_pulse_mcu_level(net) == cfg_pulse_mcu_level(net)


def test_arm_inputs_from_levels_agrees_on_every_level_combination(core):
    def run(v):
        abd, byp, flt, ok, gate, steps, silent, within, press = v
        out = ArmInputsC()
        core.wlj_arm_inputs_from_levels(abd, byp, flt, steps, ok, gate, silent, within, press,
                                        ctypes.byref(out))
        return (out.abd_out_high, out.air_sensor_bypassed, out.reservoir_above_float,
                out.dip_preset_steps, out.battery_ok, out.gate_open, out.gate_silent,
                out.doses_within_limit, out.press_within_limit)

    def py(v):
        abd, byp, flt, ok, gate, steps, silent, within, press = v
        i = arm_inputs_from_levels(abd, byp, flt, steps, ok, gate, silent, within, press)
        return (i.abd_out_high, i.air_sensor_bypassed, i.reservoir_above_float,
                i.dip_preset_steps, i.battery_ok, i.gate_open, i.gate_silent,
                i.doses_within_limit, i.press_within_limit)

    vectors = [(a, b, f, ok, g, s, q, w, p) for a in (0, 1) for b in (0, 1) for f in (0, 1)
               for ok in (False, True) for g in (0, 1) for s in (0, 200, 201, 0xFFFF)
               for q in (False, True) for w in (False, True)
               for p in (False, True)]
    assert_agree(first_difference(vectors, run, py), expected_count=1024)


def test_elapsed_ms_agrees_across_the_wrap(core):
    edges = (0, 1, 2, 999, 1000, 0x7FFF_FFFF, 0x8000_0000, 0xFFFF_EC77, 0xFFFF_FFFE,
             0xFFFF_FFFF)
    vectors = [(a, b) for a in edges for b in edges]
    assert_agree(first_difference(vectors, lambda v: core.wlj_elapsed_ms(*v),
                                  lambda v: elapsed_ms(*v)), expected_count=len(edges) ** 2)


# ---------------------------------------------------------------------------
# The frame
# ---------------------------------------------------------------------------

def test_every_frame_agrees_segment_for_segment(core):          # 16 configs x 8 generations
    assert_agree(first_difference(
        frame_vectors(), lambda v: c_frame(core, *v),
        lambda v: [(lv, int(d)) for lv, d in config_frame(*v)],
        describe=lambda v: f"config {v[0]}, generation {v[1]}"), expected_count=16 * 8)


def test_every_frame_segment_by_index_agrees(core):
    """wlj_frame_segment, which Task 12's player regenerates the frame from, gives each
    segment config_frame gives, and nothing either side of the frame."""
    def c(v):
        config, gen = v
        k, n, seg = to_c_config(config), core.wlj_frame_len(ctypes.byref(to_c_config(config)),
                                                            gen), Segment()
        out = []
        for idx in range(-1, n + 1):
            ok = core.wlj_frame_segment(ctypes.byref(k), gen, idx, ctypes.byref(seg))
            out.append((seg.level, seg.ms) if ok else None)
        return out

    def py(v):
        frame = [(lv, int(d)) for lv, d in config_frame(*v)]
        return [None] + frame + [None]

    assert_agree(first_difference(frame_vectors(), c, py), expected_count=16 * 8)


def test_every_illegal_generation_is_refused_as_the_python_refuses_it(core):
    def py(v):
        try:
            config_frame(*v)
        except ValueError:
            return None
        return "a frame"

    assert_agree(first_difference(illegal_generation_vectors(), lambda v: c_frame(core, *v),
                                  py), expected_count=16 * (256 - 8))


def test_a_frame_never_writes_past_the_capacity_it_is_given(core):
    for config, gen in frame_vectors():
        n = len(config_frame(config, gen))
        buf = (Segment * (FRAME_MAX_SEGMENTS + 1))()
        for k in range(FRAME_MAX_SEGMENTS + 1):
            buf[k].level, buf[k].ms = 0xAA, 0xBEEF
        assert core.wlj_config_frame(ctypes.byref(to_c_config(config)), gen, buf, n - 1) == -1
        assert all((buf[k].level, buf[k].ms) == (0xAA, 0xBEEF)
                   for k in range(FRAME_MAX_SEGMENTS + 1))


def test_a_revolution_count_no_preset_can_give_is_refused(core):
    """C narrows config_frame's domain to what announced_config can produce, 1-4 revolutions:
    there is no wlj_config_t in the firmware that is not one of the 16."""
    for revs in (0, 5, 255):
        assert core.wlj_config_frame(ctypes.byref(Config(revs, True, True)), 0,
                                     (Segment * 64)(), 64) == -1
        assert core.wlj_frame_len(ctypes.byref(Config(revs, True, True)), 0) == -1


# ---------------------------------------------------------------------------
# The battery reading
# ---------------------------------------------------------------------------

def test_vbat_conversion_agrees_bit_for_bit(core):
    assert_agree(first_difference(
        vbat_vectors(), lambda v: c_vbat(core, *v),
        lambda v: -1 if (p := vbat_mv_from_adc(*v)) is None else p,
        describe=lambda v: "(vbat_raw, vrefint_raw, cal) = %r" % (v,)), at_least=200_000)


def test_vbat_reading_agrees_bit_for_bit(core):
    assert_agree(first_difference(vbat_vectors(), lambda v: c_vbat_reading(core, *v),
                                  lambda v: vbat_reading(*v),
                                  describe=lambda v: "(vbat_raw, vrefint_raw, cal) = %r" % (v,)),
                 at_least=200_000)


def test_a_vbat_conversion_wider_than_12_bits_is_no_reading(core):
    """RawInputs refuses vbat_raw over ADC_FULL_SCALE, and C, whose int32 could not hold the
    figure, returns none for it. vbat_reading agrees there with the Python over all of uint16:
    with VDDA in its band, such a figure is over 12 400 mV, past VBAT_MAX_MV."""
    for v in (ADC_FULL_SCALE + 1, 0x8000, 0xFFFF):
        for vref, cal in ((1, 0xFFFF), (1654, 1654), (1333, 1608)):
            assert core.wlj_vbat_mv_from_adc(v, vref, cal) == -1
            assert core.wlj_vbat_reading(v, vref, cal) == -1
            assert vbat_reading(v, vref, cal) is None


# ---------------------------------------------------------------------------
# CRC-8, the configuration text, the status line
# ---------------------------------------------------------------------------

def test_crc8_agrees_on_every_vector(core):
    assert core.wlj_crc8(b"123456789", 9) == 0xF4
    assert_agree(first_difference(crc_vectors(), lambda d: c_crc8(core, d), crc8),
                 expected_count=2 + 256 + 65536 + 2000)


def test_config_text_agrees_on_every_configuration_and_every_dip_word(core):
    assert_agree(first_difference(config_text_vectors(), lambda v: c_config_text(core, *v),
                                  lambda v: config_text(*v)), expected_count=16 + 65536)


def test_crc8_and_report_lines_agree_byte_for_byte(core):
    assert_agree(first_difference(
        report_vectors(), lambda r: c_format(core, r), format_status_line,
        describe=lambda r: repr(report_fields(r))), at_least=64 + 3 * 10_001 + 65_536 + 20_000)


def test_every_report_the_python_refuses_c_refuses(core):
    def py(f):
        try:
            return format_status_line(StatusReport(**f))
        except (TypeError, ValueError):
            return None

    assert_agree(first_difference(invalid_report_vectors(), lambda f: c_format(core, f), py),
                 at_least=500)


def test_a_line_that_does_not_fit_is_refused_and_touches_nothing(core):
    """A format that does not fit gives 0 and leaves the buffer as it was (Task 6 review 1)."""
    for r in (longest_report(), StatusReport(**_base())):
        line = format_status_line(r)
        for cap in (0, 1, len(line) - 1):
            buf = ctypes.create_string_buffer(b"\xa5" * (REPORT_MAX_LEN + 8), REPORT_MAX_LEN + 8)
            n = core.wlj_format_report(ctypes.byref(to_c_report(report_fields(r))),
                                       r.fw.encode(), buf, cap)
            assert n == 0 and buf.raw == b"\xa5" * (REPORT_MAX_LEN + 8)
        assert c_format(core, r, cap=len(line)) == line


def test_a_null_firmware_version_is_refused(core):
    rep = to_c_report(_base())
    buf = ctypes.create_string_buffer(REPORT_MAX_LEN)
    assert core.wlj_format_report(ctypes.byref(rep), None, buf, REPORT_MAX_LEN) == 0
    assert not core.wlj_fw_version_fits(None)


def test_a_config_text_that_does_not_fit_is_refused_and_touches_nothing(core):
    for config, steps in ((None, 65535), (next(iter(all_configs())), 200)):
        text = config_text(config, steps)
        buf = ctypes.create_string_buffer(b"\xa5" * 24, 24)
        ptr = None if config is None else ctypes.byref(to_c_config(config))
        assert core.wlj_config_text(ptr, steps, buf, len(text)) == 0      # no room for the NUL
        assert buf.raw == b"\xa5" * 24
        assert core.wlj_config_text(ptr, steps, buf, len(text) + 1) == len(text)
        assert buf.raw[:len(text) + 1] == text.encode() + b"\0"


# ---------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------

def _fw_check(version: str) -> int:
    env = dict(os.environ, WLJ_FW_VERSION=version)
    return subprocess.run(["make", "-s", "-C", str(FIRMWARE), "check-fw"], env=env,
                          capture_output=True).returncode


@pytest.mark.parametrize("version", ["0", "0.0.0-test", "1.2.3+g0123abc", "x" * 32,
                                     "A-Z_a-z.0+9"])
def test_the_build_accepts_a_firmware_version_the_line_can_carry(version):
    assert _fw_check(version) == 0


@pytest.mark.parametrize("version", ["", "x" * 33, "1.0 beta", "1.0\n2", "1.0/2", "v1;true",
                                     "é", "1.0$(x)", "'"])
def test_the_build_refuses_a_firmware_version_the_line_cannot_carry(version):
    assert _fw_check(version) != 0


def test_the_core_includes_nothing_beyond_the_three_freestanding_headers():
    allowed = {"<stdint.h>", "<stdbool.h>", "<stddef.h>", '"wlj_core.h"'}
    for path in [CORE / "wlj_core.h", *map(Path, CORE_SOURCES)]:
        includes = set(re.findall(r"^\s*#\s*include\s+(\S+)", path.read_text(), re.M))
        assert includes <= allowed, f"{path.name}: {includes - allowed}"


def test_the_core_compiles_freestanding_on_the_host():
    r = subprocess.run(["cc", "-ffreestanding", "-std=c11", "-Wall", "-Wextra", "-Wconversion",
                        "-Wpedantic", "-Werror", "-fsyntax-only", *CORE_SOURCES],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@toolchains.needs(ARM_GCC is None, NO_ARM_GCC)
def test_the_core_compiles_freestanding_for_cortex_m0plus(tmp_path):
    r = subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m0plus", "-mthumb", "-ffreestanding",
                        "-std=c11", "-Wall", "-Wextra", "-Wconversion", "-Werror", "-O2", "-c",
                        *CORE_SOURCES], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# libgcc's integer helpers (the ARM run-time ABI): 32-bit division, and 64-bit multiply,
# division and shifts. Nothing floating-point, and nothing that copies or clears memory.
LIBGCC_INTEGER_HELPERS = frozenset({
    "__aeabi_uidiv", "__aeabi_uidivmod", "__aeabi_idiv", "__aeabi_idivmod", "__aeabi_lmul",
    "__aeabi_uldivmod", "__aeabi_ldivmod", "__aeabi_llsl", "__aeabi_llsr", "__aeabi_lasr",
})


def _nm_symbols(objs, *flags) -> set[str]:
    out = subprocess.run([ARM_NM, "-P", *flags, *objs], capture_output=True, text=True,
                         check=True).stdout
    return {line.split()[0] for line in out.splitlines()
            if line.strip() and not line.rstrip().endswith(":")}


@toolchains.needs(ARM_GCC is None or ARM_NM is None, NO_ARM_GCC)
def test_the_cortex_m0plus_objects_call_nothing_outside_the_core(tmp_path):
    """No libc, no float, and no memcpy or memset the compiler might emit for a loop or a
    struct copy: every symbol the objects use they define, at -O2 and -Os, except libgcc's
    integer helpers. The Cortex-M0+ has no divide instruction and no 64-bit multiply, so every
    division, and the battery figure's uint64 product and quotient, is a call into libgcc,
    which every arm-none-eabi-gcc link carries. The allowed set is named, not a prefix:
    `__aeabi_*` also covers soft-float (__aeabi_fmul, __aeabi_ui2d, ...) and the EABI
    memcpy/memset/memclr, which the core must never need (Task 11 review 1, M-1)."""
    for opt in ("-O2", "-Os"):
        for old in tmp_path.glob("*.o"):
            old.unlink()
        subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m0plus", "-mthumb", "-ffreestanding",
                        "-std=c11", opt, "-c", *CORE_SOURCES], cwd=tmp_path, check=True)
        objs = sorted(str(p) for p in tmp_path.glob("*.o"))
        external = (_nm_symbols(objs, "--undefined-only")
                    - _nm_symbols(objs, "--defined-only", "--extern-only"))
        assert external - LIBGCC_INTEGER_HELPERS == set(), f"{opt}: {sorted(external)}"


# ---------------------------------------------------------------------------
# Task 13, ruling F-R24: the policy half without a divide, and the line a chunk at a time
# ---------------------------------------------------------------------------

HOST_CC = shutil.which("cc")
EXHAUSTIVE = Path(__file__).resolve().parent / "core_host" / "exhaustive.c"


@pytest.fixture(scope="module")
def exhaustive(tmp_path_factory):
    toolchains.skip_without(HOST_CC is None,
                            "no host cc: a host C compiler is wl.yaml's third_party gcc")
    exe = tmp_path_factory.mktemp("core-host") / "exhaustive"
    subprocess.run([HOST_CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{CORE}",
                    "-o", str(exe), str(EXHAUSTIVE), *CORE_SOURCES],
                   check=True, capture_output=True, text=True)
    return exe


def run_exhaustive(exe, mode: str) -> dict:
    out = subprocess.run([str(exe), mode], capture_output=True, text=True, timeout=300,
                         check=True).stdout.split()
    return {"checked": int(out[2]), "differ": int(out[4]), "line": " ".join(out)}


def test_the_battery_reciprocal_is_exact_over_its_whole_domain(exhaustive):
    """wlj_vbat_reading's multiply-and-shift against the uint64 floor division it replaces
    (wlj_vbat_mv_from_adc, itself held to the Python's vbat_mv_from_adc on every vbat vector):
    every calibration word in its band, every VREFINT conversion, and, where the VDDA band admits
    the pair (17 722 pairs), every VBAT conversion 0..4096; the refusal elsewhere."""
    r = run_exhaustive(exhaustive, "vbat")
    assert r["differ"] == 0, r["line"]
    in_band = int(r["line"].split()[6])
    assert in_band == 17_722 and r["checked"] == in_band * 4097 + (80 * 65536 - in_band) * 6


def test_the_battery_reciprocal_table_is_its_formula(core):
    """Every entry ceil(4 * 3000 * 2^43 / (5 * 4095 * v)) for v in the band's range, in 32 bits,
    and nothing outside it."""
    lo = -(-supervisor.VREFINT_CAL_VDDA_MV * supervisor.VREFINT_CAL_MIN // supervisor.VDDA_MAX_MV)
    hi = supervisor.VREFINT_CAL_VDDA_MV * supervisor.VREFINT_CAL_MAX // supervisor.VDDA_MIN_MV
    assert (lo, hi) == (1340, 1632)
    num = supervisor.VBAT_ADC_DIVIDER * supervisor.VREFINT_CAL_VDDA_MV << 43
    for v in range(0, 65536):
        want = -(-num // (5 * ADC_FULL_SCALE * v)) if lo <= v <= hi else 0
        assert core.wlj_vbat_reciprocal(v) == want and want < 2**32, v


def test_the_revolution_count_divides_exactly_at_every_quotient(exhaustive):
    r = run_exhaustive(exhaustive, "revs")
    assert r["differ"] == 0 and r["checked"] == 2**29, r["line"]


def test_mul_hi_is_the_high_word_of_the_product(core):
    import random
    rng = random.Random(13)
    edges = [0, 1, 2, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]
    pairs = [(a, b) for a in edges for b in edges]
    pairs += [(rng.getrandbits(32), rng.getrandbits(32)) for _ in range(20_000)]
    for a, b in pairs:
        assert core.wlj_mul_hi(a, b) == (a * b) >> 32, (a, b)


def test_every_preset_word_reads_alike_without_a_divide(core):
    """The DIP word's bit reversal, preset_is_legal's and announced_config's divide by 200, at
    all 65 536 words (and both bypass levels for announced_config)."""
    for word in range(65536):
        assert core.wlj_preset_from_samples(word) == preset_from_samples(word), word
        assert core.wlj_preset_is_legal(word) == preset_is_legal(word), word
        for bypassed in (False, True):
            from wl_xreward.supervisor import ArmInputs
            i = ArmInputs(abd_out_high=False, air_sensor_bypassed=bypassed,
                          reservoir_above_float=True, dip_preset_steps=word, battery_ok=True,
                          gate_open=True, gate_silent=False, doses_within_limit=True,
                          press_within_limit=True)
            out = Config()
            got = core.wlj_announced_config(ctypes.byref(to_c_inputs(i)), True, ctypes.byref(out))
            if not preset_is_legal(word):
                assert not got, word
                continue
            want = to_c_config(announced_config(i, 300.0, 0.0, True))
            assert got and (out.revs, out.air_fitted, out.float_fitted) == (
                want.revs, want.air_fitted, want.float_fitted), word


def test_the_tick_s_configuration_text_is_valid_for_every_preset_word(core):
    """wlj_config_text_whole, the policy half's (and wlj_config_text's for a buffer that holds any
    text), against config_text at every preset word, legal or not, and both bypass levels; and
    every text it makes is one the line carries (StatusReport's cfg grammar), which is why the
    policy half does not test it again (wlj_tick.c, status_line)."""
    from wl_xreward.status_link import _CFG_RE
    from wl_xreward.supervisor import ArmInputs
    buf = ctypes.create_string_buffer(CFG_TEXT_CAP)
    for word in range(65536):
        for bypassed in (False, True):
            i = ArmInputs(abd_out_high=False, air_sensor_bypassed=bypassed,
                          reservoir_above_float=True, dip_preset_steps=word, battery_ok=True,
                          gate_open=True, gate_silent=False, doses_within_limit=True,
                          press_within_limit=True)
            config = announced_config(i, 300.0, 0.0, True) if preset_is_legal(word) else None
            ptr = None if config is None else ctypes.byref(to_c_config(config))
            n = core.wlj_config_text_whole(ptr, word, buf)
            text = buf.raw[:n].decode("ascii")
            assert n > 0 and buf.raw[n] == 0 and text == config_text(config, word), word
            assert _CFG_RE.fullmatch(text), text


def test_the_firmware_version_check_takes_every_byte_as_the_python_does(core):
    from wl_xreward.status_link import fw_version_fits
    for b in range(1, 256):
        for fw in (bytes([b]), b"1.0" + bytes([b]), bytes([b]) * 32, bytes([b]) * 33):
            text = fw.decode("latin-1")
            assert core.wlj_fw_version_fits(fw) == fw_version_fits(text), fw


def c_line(core, fields: dict, chunk: int):
    """The line the report half formats for a valid report, `chunk` bytes a call: (the line, the
    calls)."""
    from tests.ccore import CLine
    line = CLine(core)
    src = to_c_report(fields)
    ctypes.memmove(ctypes.byref(line.report()), ctypes.byref(src), ctypes.sizeof(Report))
    fw = fields["fw"].encode("ascii")
    core.wlj_line_begin(line.buf, fw)
    return line.format_all(chunk)


def test_the_report_half_formats_every_report_vector_as_the_python_does(core):
    """Every valid report vector (every why, every figure 0..9999 and none, the numbers at each
    power of ten, every fw character, every cfg form), formatted by the report half at the
    shipped chunk and in one call, against format_status_line; the longest line at every chunk
    size from 1 to WLJ_REPORT_MAX_LEN."""
    chunk = int(re.search(r"#define WLJ_REPORT_CHUNK (\d+)u", (CORE / "wlj_core.h").read_text())[1])
    n = 0
    for r in report_vectors():
        f = report_fields(r) if not isinstance(r, dict) else r
        want = format_status_line(r if not isinstance(r, dict) else StatusReport(**r))
        for c in (chunk, REPORT_MAX_LEN):
            text, calls = c_line(core, f, c)
            assert text == want and calls == -(-len(want) // c), (f, c)
        n += 1
    assert n > 30_000
    longest = report_fields(longest_report())
    want = format_status_line(longest_report())
    for c in range(1, REPORT_MAX_LEN + 1):
        assert c_line(core, longest, c) == (want, -(-len(want) // c)), c


def test_the_report_step_formats_a_chunk_a_pass_and_frees_the_line_once_sent(core):
    """wlj_report_step: WLJ_REPORT_CHUNK bytes a call while formatting; formatted, the line stays
    busy until `sent` reaches its length; idle, it does nothing."""
    from tests.ccore import LINE_FORMATTED, LINE_FORMATTING, LINE_IDLE, CLine
    chunk = int(re.search(r"#define WLJ_REPORT_CHUNK (\d+)u", (CORE / "wlj_core.h").read_text())[1])
    longest = status_link.LONGEST_LINE_LEN     # the cap, REPORT_MAX_LEN, is longer (Task 15)
    line = CLine(core)
    core.wlj_report_step(line.buf, 0)
    assert line.phase == LINE_IDLE and core.wlj_line_len(line.buf) == 0
    f = report_fields(longest_report())
    src = to_c_report(f)
    ctypes.memmove(ctypes.byref(line.report()), ctypes.byref(src), ctypes.sizeof(Report))
    fw = f["fw"].encode("ascii")
    core.wlj_line_begin(line.buf, fw)
    passes = 0
    while line.phase == LINE_FORMATTING:
        before = core.wlj_line_len(line.buf)
        core.wlj_report_step(line.buf, 0)
        passes += 1
        assert core.wlj_line_len(line.buf) - before == min(chunk, longest - before)
    assert passes == -(-longest // chunk) and line.text() == format_status_line(
        longest_report())
    for sent in (0, 1, longest - 1):
        core.wlj_report_step(line.buf, sent)
        assert line.phase == LINE_FORMATTED
    core.wlj_report_step(line.buf, longest)
    assert line.phase == LINE_IDLE


def test_the_cheap_half_of_report_valid_is_the_fields_the_line_relies_on(core):
    """wlj_report_fields_ok, which the policy half runs on every snapshot (re-review 1, RM-1):
    why 0 while armed and nothing past the nine reasons, each figure -1 or 0..9999 mV; on every invalid and valid
    report vector, read back from the C struct; and wlj_report_valid is it and the rest."""
    def want(r):
        ok = lambda mv: -1 <= mv <= 9999
        return (r.why < 512 and not (r.armed and r.why) and ok(r.vbat_mv) and ok(r.pack_a_mv)
                and ok(r.pack_b_mv))
    n = refused = 0
    for f in [*invalid_report_vectors(), *itertools.islice(
            (report_fields(r) if not isinstance(r, dict) else r for r in report_vectors()), 5000)]:
        try:
            r = to_c_report(f)
        except (TypeError, ValueError, OverflowError):
            continue
        got = core.wlj_report_fields_ok(ctypes.byref(r))
        assert got == want(r), f
        if not got:
            assert not core.wlj_report_valid(ctypes.byref(r), f.get("fw", "0").encode("ascii",
                                                                                     "replace"))
            refused += 1
        n += 1
    assert n > 5000 and refused > 50
