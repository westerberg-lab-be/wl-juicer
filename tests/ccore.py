# tests/ccore.py
"""The C core (firmware/core/) built for the host and loaded with ctypes (plan 2026-11-07
Tasks 11 and 12).

`load_core()` runs `make -C firmware host` once per session (under a file lock, so pytest-xdist
workers do not build over one another) and returns the library with every function's argument
and return types declared. The Structure mirrors below are checked against the library's own
`wlj_sizeof_*()`, so a field added on one side only fails test_every_structure_mirror_*.

The c_* helpers take the Python oracle's own types (ArmInputs, JuicerConfig, StatusReport) and
return what the Python function would: -1 from C for "no reading" becomes None, and so on, so a
test compares like with like.

Task 12 adds the tick: `first_divergence(core, v)` runs wlj_init and then wlj_tick over a
tests.policy_vectors.Vector, re-initialising at every McuReset, and names the first tick, field
and both values on which C and the Python's recorded outputs differ.
"""
from __future__ import annotations

import ctypes
import fcntl
import hashlib
import platform
import shutil
import subprocess
from ctypes import (POINTER, Structure, c_bool, c_char, c_char_p, c_int, c_int32, c_size_t,
                    c_uint8, c_uint16, c_uint32, c_void_p)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
CORE = FIRMWARE / "core"
STORE = FIRMWARE / "store"           # the counter log (plan Task 15), in the same host library
BUILD = FIRMWARE / "build"
LIB = BUILD / "host" / ("libwlj_core.dylib" if platform.system() == "Darwin"
                        else "libwlj_core.so")
CORE_SOURCES = sorted(str(p) for p in CORE.glob("*.c"))
TOOLCHAIN_NOTE = ("a host C11 compiler (cc) and make are wl.yaml third_party (gcc, make); "
                  "install them to build firmware/core for the host")

CFG_TEXT_CAP = 19            # "4rev,noair,nofloat" (18) and its terminator
FRAME_MAX_SEGMENTS = 40      # 1 lead + 2 per pulse (19 pulses at most) + 1 terminator
REPORT_MAX_LEN = 256         # 208 until plan Task 15
LONGEST_LINE_LEN = 234       # the longest line the core makes (status_link's)


class Config(Structure):
    _fields_ = [("revs", c_uint8), ("air_fitted", c_bool), ("float_fitted", c_bool)]


class Segment(Structure):
    _fields_ = [("level", c_uint8), ("ms", c_uint16)]


class ArmInputsC(Structure):
    _fields_ = [("abd_out_high", c_bool), ("air_sensor_bypassed", c_bool),
                ("reservoir_above_float", c_bool), ("dip_preset_steps", c_uint16),
                ("battery_ok", c_bool), ("gate_open", c_bool), ("gate_silent", c_bool),
                ("doses_within_limit", c_bool), ("press_within_limit", c_bool)]


class Report(Structure):
    _fields_ = [("seq", c_uint32), ("armed", c_bool), ("why", c_uint16), ("vbat_mv", c_int32),
                ("pack_a_mv", c_int32), ("pack_b_mv", c_int32), ("revs", c_uint32),
                ("ovf", c_uint32), ("ovf_stuck", c_bool), ("gen", c_uint8),
                ("cfg", c_char * CFG_TEXT_CAP), ("revs_unsaved", c_bool)]


class BuildC(Structure):
    _fields_ = [("policy_generation", c_uint8), ("fw_version", c_char_p)]


RAW_FIELDS = ("abd_out", "float_sw", "bypass", "preset_samples", "vbat_raw", "vrefint_raw",
              "gate", "step_count", "tube_button", "queue_overflow", "pack_a_raw", "pack_b_raw",
              "log_unsaved", "request_count")


class RawC(Structure):
    _fields_ = [("abd_out", c_uint8), ("float_sw", c_uint8), ("bypass", c_uint8),
                ("preset_samples", c_uint16), ("vbat_raw", c_uint16), ("vrefint_raw", c_uint16),
                ("gate", c_uint8), ("step_count", c_uint16), ("tube_button", c_uint8),
                ("queue_overflow", c_uint8), ("pack_a_raw", c_uint16), ("pack_b_raw", c_uint16),
                ("log_unsaved", c_uint8), ("request_count", c_uint16)]


class OutC(Structure):
    _fields_ = [("arm_sw_mcu", c_uint8), ("cfg_pulse_mcu", c_uint8),
                ("overflow_clr_mcu", c_uint8), ("motor_cut_mcu", c_uint8),
                ("kept", c_uint32), ("persist", c_bool), ("persist_revs", c_uint32),
                ("report_len", c_uint16), ("report", c_char * REPORT_MAX_LEN)]


class OverflowC(Structure):
    _fields_ = [("count", c_uint32), ("prev_latched", c_bool), ("has_clr_until", c_bool),
                ("clr_until_ms", c_uint32), ("stuck", c_bool)]


class RevsC(Structure):
    _fields_ = [("steps", c_uint32), ("hw_last", c_uint16), ("has_last_step", c_bool),
                ("last_step_ms", c_uint32), ("has_press_since", c_bool),
                ("press_since_ms", c_uint32), ("reset_done", c_bool), ("saved_revs", c_uint32)]


class BatteryC(Structure):
    _fields_ = [("filtered_mv", c_int32), ("ok", c_bool), ("window_start_ms", c_uint32),
                ("window_sum", c_uint32), ("window_n", c_uint32), ("window_bad", c_uint32)]


class LimitC(Structure):
    """wlj_limit_t. The has_ flags stand for DoseLimit's None."""
    _fields_ = [("req_last", c_uint16), ("credit", c_uint8), ("left", c_uint16),
                ("between", c_bool), ("has_last_req", c_bool), ("last_req_ms", c_uint32),
                ("single", c_bool), ("req_quiet", c_bool), ("has_due", c_bool),
                ("due_ms", c_uint32), ("stray", c_uint8), ("was_open", c_bool),
                ("latched", c_bool)]


class LimitInC(Structure):
    _fields_ = [("request_count", c_uint16), ("new_steps", c_uint32), ("has_last_step", c_bool),
                ("last_step_ms", c_uint32), ("arm_sw", c_bool), ("gate_open", c_bool),
                ("dose_steps", c_uint32), ("gap_ms", c_uint32)]


class ClosureC(Structure):
    _fields_ = [("closed", c_bool), ("since_ms", c_uint32), ("second_next", c_bool),
                ("moved", c_bool), ("open_ticks", c_uint8)]


class PressC(Structure):
    _fields_ = [("steps", c_uint32), ("last_ms", c_uint32), ("over", c_bool)]


def _constants_struct(names) -> type:
    return type("Constants", (Structure,),
                {"_fields_": [(n.lower(), c_uint32) for n in names]})


_SIGNATURES = {
    "wlj_sizeof_config": ([], c_size_t),
    "wlj_sizeof_segment": ([], c_size_t),
    "wlj_sizeof_arm_inputs": ([], c_size_t),
    "wlj_sizeof_report": ([], c_size_t),
    "wlj_sizeof_constants": ([], c_size_t),
    "wlj_constants_count": ([], c_size_t),
    "wlj_sizeof_report_cfg": ([], c_size_t),
    "wlj_frame_max_segments": ([], c_size_t),
    "wlj_preset_from_samples": ([c_uint16], c_uint16),
    "wlj_preset_is_legal": ([c_uint16], c_bool),
    "wlj_withheld_by": ([POINTER(ArmInputsC)], c_uint16),
    "wlj_should_arm": ([POINTER(ArmInputsC)], c_bool),
    "wlj_report_why": ([POINTER(ArmInputsC), c_bool, c_bool, c_bool], c_uint16),
    "wlj_announced_config": ([POINTER(ArmInputsC), c_bool, POINTER(Config)], c_bool),
    "wlj_abd_out_high_from_level": ([c_uint8], c_bool),
    "wlj_reservoir_above_float_from_level": ([c_uint8], c_bool),
    "wlj_air_sensor_bypassed_from_level": ([c_uint8], c_bool),
    "wlj_gate_open_from_level": ([c_uint8], c_bool),
    "wlj_queue_overflow_from_level": ([c_uint8], c_bool),
    "wlj_tube_reset_pressed_from_level": ([c_uint8], c_bool),
    "wlj_overflow_clr_mcu_level": ([c_bool], c_uint8),
    "wlj_cfg_pulse_mcu_level": ([c_uint8], c_uint8),
    "wlj_arm_sw_mcu_level": ([c_bool], c_uint8),
    "wlj_motor_cut_mcu_level": ([c_bool], c_uint8),
    "wlj_arm_inputs_from_levels": ([c_uint8, c_uint8, c_uint8, c_uint16, c_bool, c_uint8,
                                    c_bool, c_bool, c_bool, POINTER(ArmInputsC)], None),
    "wlj_vbat_mv_from_adc": ([c_uint16, c_uint16, c_uint16], c_int32),
    "wlj_vbat_reading": ([c_uint16, c_uint16, c_uint16], c_int32),
    "wlj_elapsed_ms": ([c_uint32, c_uint32], c_uint32),
    "wlj_frame_len": ([POINTER(Config), c_uint8], c_int),
    "wlj_frame_segment": ([POINTER(Config), c_uint8, c_int, POINTER(Segment)], c_bool),
    "wlj_config_frame": ([POINTER(Config), c_uint8, POINTER(Segment), c_int], c_int),
    "wlj_crc8": ([c_char_p, c_size_t], c_uint8),
    "wlj_fw_version_fits": ([c_char_p], c_bool),
    "wlj_config_text": ([POINTER(Config), c_uint16, c_char_p, c_size_t], c_size_t),
    "wlj_format_report": ([POINTER(Report), c_char_p, c_char_p, c_size_t], c_size_t),
    # Task 12
    "wlj_sizeof_state": ([], c_size_t),
    "wlj_sizeof_raw": ([], c_size_t),
    "wlj_sizeof_out": ([], c_size_t),
    "wlj_sizeof_build": ([], c_size_t),
    "wlj_sizeof_overflow": ([], c_size_t),
    "wlj_sizeof_revs": ([], c_size_t),
    "wlj_sizeof_battery": ([], c_size_t),
    "wlj_policy_generation_release": ([], c_uint8),
    "wlj_init": ([c_void_p, c_uint32, c_uint32, c_uint16, c_uint32], None),
    "wlj_tick": ([c_void_p, POINTER(RawC), c_uint32, POINTER(BuildC), POINTER(OutC)], None),
    "wlj_overflow_step": ([POINTER(OverflowC), c_bool, c_uint32], c_bool),
    "wlj_revs_at_power_up": ([POINTER(RevsC), c_uint32], None),
    "wlj_revolution_step": ([POINTER(RevsC), c_uint16, c_bool, c_uint32], None),
    "wlj_revs": ([POINTER(RevsC)], c_uint32),
    "wlj_persist_due": ([POINTER(RevsC)], c_bool),
    "wlj_battery_step": ([POINTER(BatteryC), c_int32, c_bool, c_uint32], None),
    # Task 13, ruling F-R24: the two halves, the line, and what the policy half's cuts rest on
    "wlj_tick_policy": ([c_void_p, POINTER(RawC), c_uint32, POINTER(BuildC), POINTER(OutC),
                         c_void_p], None),
    "wlj_report_step": ([c_void_p, c_size_t], None),
    "wlj_report_format": ([c_void_p, c_size_t], None),
    "wlj_line_begin": ([c_void_p, c_char_p], None),
    "wlj_sizeof_line": ([], c_size_t),
    "wlj_line_phase": ([c_void_p], c_uint8),
    "wlj_line_len": ([c_void_p], c_size_t),
    "wlj_line_text": ([c_void_p], c_void_p),
    "wlj_line_report": ([c_void_p], POINTER(Report)),
    "wlj_report_valid": ([POINTER(Report), c_char_p], c_bool),
    "wlj_report_fields_ok": ([POINTER(Report)], c_bool),
    "wlj_config_text_whole": ([POINTER(Config), c_uint16, c_char_p], c_size_t),
    # Step 9u
    "wlj_sizeof_limit": ([], c_size_t),
    "wlj_sizeof_limit_in": ([], c_size_t),
    "wlj_sizeof_closure": ([], c_size_t),
    "wlj_limit_at_power_up": ([POINTER(LimitC), c_bool], None),
    "wlj_limit_step": ([POINTER(LimitC), POINTER(LimitInC), c_uint32], None),
    "wlj_closure_at_power_up": ([POINTER(ClosureC)], None),
    "wlj_closure_step": ([POINTER(ClosureC), c_bool, c_uint32, c_uint32], None),
    "wlj_sizeof_press": ([], c_size_t),
    "wlj_press_at_power_up": ([POINTER(PressC), c_uint32, c_uint32, c_bool], None),
    "wlj_press_step": ([POINTER(PressC), c_bool, c_uint32, c_uint32], None),
    "wlj_gate_silent_at": ([POINTER(ClosureC), c_uint32], c_bool),
    "wlj_mul_hi": ([c_uint32, c_uint32], c_uint32),
    "wlj_vbat_reciprocal": ([c_uint16], c_uint32),
}

_core = None


def _sources_digest() -> str:
    h = hashlib.sha256()
    for path in [*sorted(CORE.glob("*.[ch]")), *sorted(STORE.glob("*.[ch]")),
                 FIRMWARE / "Makefile"]:
        h.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def build_host() -> subprocess.CompletedProcess:
    """`make -C firmware host`, serialised across processes by a lock file.

    make alone is not trusted to see an edit: GNU Make 3.81 (macOS's) compares modification
    times to the second, so a source changed in the same second as the last build looks
    built, and the tests would pass against the old library. So the build is forced (-B)
    whenever the sources' content differs from what the library was last built from."""
    missing = [tool for tool in ("make", "cc") if shutil.which(tool) is None]
    if missing:
        raise RuntimeError(f"{', '.join(missing)} not found: {TOOLCHAIN_NOTE}")
    BUILD.mkdir(exist_ok=True)
    stamp = BUILD / ".host.sources.sha256"
    with open(BUILD / ".host.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            digest = _sources_digest()
            fresh = LIB.exists() and stamp.exists() and stamp.read_text() == digest
            r = subprocess.run(["make", "-C", str(FIRMWARE), "host"] + ([] if fresh else ["-B"]),
                               capture_output=True, text=True)
            if r.returncode == 0:
                stamp.write_text(digest)
            return r
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def load_core() -> ctypes.CDLL:
    """The host build of firmware/core, built once per process and typed."""
    global _core
    if _core is None:
        r = build_host()
        if r.returncode != 0:
            raise RuntimeError(f"make -C firmware host failed:\n{r.stdout}\n{r.stderr}")
        lib = ctypes.CDLL(str(LIB))
        for name, (args, res) in _SIGNATURES.items():
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, res
        lib.wlj_constants.restype = None
        _core = lib
    return _core


# ---------------------------------------------------------------------------
# Conversions: Python oracle types <-> C structures
# ---------------------------------------------------------------------------

def to_c_config(config) -> Config:
    return Config(config.revolutions_per_dose, config.air_sensor_fitted,
                  config.float_switch_fitted)


def to_c_inputs(i) -> ArmInputsC:
    return ArmInputsC(i.abd_out_high, i.air_sensor_bypassed, i.reservoir_above_float,
                      i.dip_preset_steps, i.battery_ok, i.gate_open, i.gate_silent,
                      i.doses_within_limit, i.press_within_limit)


def _mv(value) -> int:
    return -1 if value is None else value


def to_c_report(fields: dict) -> Report:
    """A StatusReport's fields (or a dict of them) as wlj_report_t. None figures are -1; cfg
    longer than the array is cut to it, unterminated, which C must refuse."""
    cfg = fields["cfg"].encode("latin-1")[:CFG_TEXT_CAP]
    return Report(fields["seq"], fields["armed"], fields["why"], _mv(fields["vbat_mv"]),
                  _mv(fields["pack_a_mv"]), _mv(fields["pack_b_mv"]), fields["revs"],
                  fields["ovf"], fields["ovf_stuck"], fields["gen"], cfg,
                  fields.get("revs_unsaved", False))


def report_fields(r) -> dict:
    return {name: getattr(r, name) for name in ("seq", "armed", "why", "vbat_mv", "pack_a_mv",
                                                 "pack_b_mv", "revs", "ovf", "ovf_stuck",
                                                 "gen", "fw", "cfg", "revs_unsaved")}


# ---------------------------------------------------------------------------
# The c_* helpers: C, answered in the Python function's terms
# ---------------------------------------------------------------------------

def c_constants(core, names) -> dict[str, int]:
    cls = _constants_struct(names)
    out = cls()
    core.wlj_constants.argtypes = [POINTER(cls)]
    core.wlj_constants(ctypes.byref(out))
    return {n: getattr(out, n.lower()) for n in names}


def c_withheld(core, i) -> int:
    return core.wlj_withheld_by(ctypes.byref(to_c_inputs(i)))


def c_frame(core, config, gen):
    """The frame as [(level, ms)], or None where C refuses it (-1)."""
    buf = (Segment * FRAME_MAX_SEGMENTS)()
    n = core.wlj_config_frame(ctypes.byref(to_c_config(config)), gen, buf, FRAME_MAX_SEGMENTS)
    if n < 0:
        return None
    return [(buf[k].level, buf[k].ms) for k in range(n)]


def c_vbat(core, vbat_raw, vrefint_raw, cal) -> int:
    return core.wlj_vbat_mv_from_adc(vbat_raw, vrefint_raw, cal)


def c_vbat_reading(core, vbat_raw, vrefint_raw, cal):
    mv = core.wlj_vbat_reading(vbat_raw, vrefint_raw, cal)
    return None if mv == -1 else mv


def c_crc8(core, data: bytes) -> int:
    return core.wlj_crc8(data, len(data))


def c_config_text(core, config, preset_steps):
    buf = ctypes.create_string_buffer(CFG_TEXT_CAP)
    ptr = None if config is None else ctypes.byref(to_c_config(config))
    n = core.wlj_config_text(ptr, preset_steps, buf, CFG_TEXT_CAP)
    return None if n == 0 else buf.raw[:n].decode("ascii")


def c_format(core, r, cap: int = REPORT_MAX_LEN):
    """The line C formats for a StatusReport (or a dict of its fields), or None if C refuses."""
    f = r if isinstance(r, dict) else report_fields(r)
    buf = ctypes.create_string_buffer(max(cap, 1))
    n = core.wlj_format_report(ctypes.byref(to_c_report(f)), f["fw"].encode("latin-1"), buf,
                               cap)
    return None if n == 0 else buf.raw[:n]


def first_difference(vectors, c_fn, py_fn, describe=repr):
    """(how many vectors ran, a message naming the first one on which C and Python differ, or
    None). The count lets a test refuse a vector set that has collapsed."""
    n = 0
    for v in vectors:
        c, p = c_fn(v), py_fn(v)
        if c != p:
            where = ""
            if isinstance(c, list) and isinstance(p, list):
                k = next((k for k, (a, b) in enumerate(zip(c, p)) if a != b), min(len(c), len(p)))
                where = (f" (first at index {k}: C {c[k] if k < len(c) else 'nothing'}, "
                         f"Python {p[k] if k < len(p) else 'nothing'})")
            return n + 1, (f"first differing vector, #{n}: {describe(v)}{where}: "
                           f"C gives {c!r}, Python {p!r}")
        n += 1
    return n, None


# ---------------------------------------------------------------------------
# The tick (Task 12)
# ---------------------------------------------------------------------------

OUT_FIELDS = ("arm_sw_mcu", "cfg_pulse_mcu", "overflow_clr_mcu", "motor_cut_mcu", "kept",
              "persist_revs", "report")


def to_c_raw(raw) -> RawC:
    return RawC(*(getattr(raw, name) for name in RAW_FIELDS))


def to_c_build(build) -> BuildC:
    return BuildC(build.policy_generation, build.fw_version.encode("ascii"))


def from_c_out(out: OutC) -> dict:
    """wlj_out_t in TickOutputs' terms: persist_revs None without a persist, report None for
    report_len 0."""
    return {"arm_sw_mcu": out.arm_sw_mcu, "cfg_pulse_mcu": out.cfg_pulse_mcu,
            "overflow_clr_mcu": out.overflow_clr_mcu,
            "motor_cut_mcu": out.motor_cut_mcu, "kept": out.kept,
            "persist_revs": out.persist_revs if out.persist else None,
            "report": ctypes.string_at(ctypes.addressof(out) + OutC.report.offset,
                                       out.report_len) if out.report_len else None}


class CTick:
    """One wlj_state_t, stepped by the C core."""

    def __init__(self, core):
        self.core = core
        self.state = ctypes.create_string_buffer(core.wlj_sizeof_state())
        self.out = OutC()

    def init(self, now_ms, stored_revs, vrefint_cal, kept=0):
        self.core.wlj_init(self.state, now_ms, stored_revs, vrefint_cal, kept)

    def tick(self, raw, now_ms, build_c) -> dict:
        self.core.wlj_tick(self.state, ctypes.byref(to_c_raw(raw)), now_ms,
                           ctypes.byref(build_c), ctypes.byref(self.out))
        return from_c_out(self.out)


LINE_IDLE, LINE_FORMATTING, LINE_FORMATTED = 0, 1, 2


class CLine:
    """One wlj_line_t, the report half's, as bytes (zeroed: idle)."""

    def __init__(self, core):
        self.core = core
        self.buf = ctypes.create_string_buffer(core.wlj_sizeof_line())

    @property
    def phase(self) -> int:
        return self.core.wlj_line_phase(self.buf)

    def text(self) -> bytes:
        return ctypes.string_at(self.core.wlj_line_text(self.buf), self.core.wlj_line_len(self.buf))

    def report(self) -> Report:
        return self.core.wlj_line_report(self.buf).contents

    def clone(self) -> "CLine":
        """A copy, taken before any byte is formatted: once one is, the line points into
        itself (its scratch, its snapshot's cfg), and a copy would read the original's."""
        assert self.core.wlj_line_len(self.buf) == 0
        other = CLine(self.core)
        ctypes.memmove(other.buf, self.buf, len(self.buf))
        return other

    def format_all(self, chunk: int) -> tuple[bytes, int]:
        """Format to the end, `chunk` bytes a call: the line and the number of calls."""
        calls = 0
        while self.phase == LINE_FORMATTING:
            self.core.wlj_report_format(self.buf, chunk)
            calls += 1
        return self.text(), calls


class CSplit:
    """One wlj_state_t stepped as the platform steps it: wlj_tick_policy, then the report half
    on the line, as `report(line)` says (the default formats the whole line and frees it, which
    is wlj_tick)."""

    def __init__(self, core):
        self.core = core
        self.state = ctypes.create_string_buffer(core.wlj_sizeof_state())
        self.out = OutC()
        self.line = CLine(core)

    def init(self, now_ms, stored_revs, vrefint_cal, kept=0):
        """Power-up or an MCU reset: wlj_init, and the line as the start-up code leaves it
        (main.c's is static, zeroed: idle)."""
        self.core.wlj_init(self.state, now_ms, stored_revs, vrefint_cal, kept)
        ctypes.memset(self.line.buf, 0, len(self.line.buf))

    def policy(self, raw, now_ms, build_c) -> bool:
        """The policy half; True if it snapshotted a line."""
        idle = self.line.phase == LINE_IDLE
        self.core.wlj_tick_policy(self.state, ctypes.byref(to_c_raw(raw)), now_ms,
                                  ctypes.byref(build_c), ctypes.byref(self.out), self.line.buf)
        assert self.out.report_len == 0
        return idle and self.line.phase == LINE_FORMATTING


def first_divergence(core, v) -> str | None:
    """Run a Vector through the C core: wlj_init(start_ms, stored_revs, vrefint_cal), then
    wlj_tick per tick, and wlj_init again at every McuReset (with the board's vrefint_cal, which
    a reset does not change). None if every tick's outputs equal the Python's, else a message
    naming the vector, the tick, the field and both values. A line the C refuses to format
    (report_len 0 where the Python sent one) is a divergence like any other: the oracle always
    formats."""
    from tests.supervisor_board import McuReset

    c = CTick(core)
    c.init(v.start_ms, v.stored_revs, v.vrefint_cal)
    build_c = to_c_build(v.build)
    expected = iter(v.expected)
    k = 0
    for entry in v.ticks:
        if isinstance(entry, McuReset):
            c.init(entry.now_ms, entry.stored_revs, v.vrefint_cal, entry.kept)
            continue
        now_ms, raw = entry
        got = c.tick(raw, now_ms, build_c)
        want = next(expected)
        for name in OUT_FIELDS:
            if got[name] != getattr(want, name):
                return (f"{v.name}: tick #{k} (now_ms={now_ms}), {name}: C {got[name]!r}, "
                        f"Python {getattr(want, name)!r}")
        k += 1
    rest = sum(1 for _ in expected)
    if rest:
        return f"{v.name}: {rest} expected outputs left over after {k} ticks"
    return None
