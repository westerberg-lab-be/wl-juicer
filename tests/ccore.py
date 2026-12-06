# tests/ccore.py
"""The C core (firmware/core/) built for the host and loaded with ctypes (plan 2026-11-07
Task 11).

`load_core()` runs `make -C firmware host` once per session (under a file lock, so pytest-xdist
workers do not build over one another) and returns the library with every function's argument
and return types declared. The Structure mirrors below are checked against the library's own
`wlj_sizeof_*()`, so a field added on one side only fails test_every_structure_mirror_*.

The c_* helpers take the Python oracle's own types (ArmInputs, JuicerConfig, StatusReport) and
return what the Python function would: -1 from C for "no reading" becomes None, and so on, so a
test compares like with like.
"""
from __future__ import annotations

import ctypes
import fcntl
import hashlib
import platform
import shutil
import subprocess
from ctypes import (POINTER, Structure, c_bool, c_char, c_char_p, c_int, c_int32, c_size_t,
                    c_uint8, c_uint16, c_uint32)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
CORE = FIRMWARE / "core"
BUILD = FIRMWARE / "build"
LIB = BUILD / "host" / ("libwlj_core.dylib" if platform.system() == "Darwin"
                        else "libwlj_core.so")
CORE_SOURCES = sorted(str(p) for p in CORE.glob("*.c"))
TOOLCHAIN_NOTE = ("a host C11 compiler (cc) and make are wl.yaml third_party (gcc, make); "
                  "install them to build firmware/core for the host")

CFG_TEXT_CAP = 19            # "4rev,noair,nofloat" (18) and its terminator
FRAME_MAX_SEGMENTS = 40      # 1 lead + 2 per pulse (19 pulses at most) + 1 terminator
REPORT_MAX_LEN = 208


class Config(Structure):
    _fields_ = [("revs", c_uint8), ("air_fitted", c_bool), ("float_fitted", c_bool)]


class Segment(Structure):
    _fields_ = [("level", c_uint8), ("ms", c_uint16)]


class ArmInputsC(Structure):
    _fields_ = [("abd_out_high", c_bool), ("air_sensor_bypassed", c_bool),
                ("reservoir_above_float", c_bool), ("dip_preset_steps", c_uint16),
                ("battery_ok", c_bool), ("gate_open", c_bool)]


class Report(Structure):
    _fields_ = [("seq", c_uint32), ("armed", c_bool), ("why", c_uint8), ("vbat_mv", c_int32),
                ("pack_a_mv", c_int32), ("pack_b_mv", c_int32), ("revs", c_uint32),
                ("ovf", c_uint32), ("ovf_stuck", c_bool), ("gen", c_uint8),
                ("cfg", c_char * CFG_TEXT_CAP)]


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
    "wlj_withheld_by": ([POINTER(ArmInputsC)], c_uint8),
    "wlj_should_arm": ([POINTER(ArmInputsC)], c_bool),
    "wlj_report_why": ([POINTER(ArmInputsC), c_bool, c_bool, c_bool], c_uint8),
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
    "wlj_arm_inputs_from_levels": ([c_uint8, c_uint8, c_uint8, c_uint16, c_bool, c_uint8,
                                    POINTER(ArmInputsC)], None),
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
}

_core = None


def _sources_digest() -> str:
    h = hashlib.sha256()
    for path in sorted(CORE.glob("*.[ch]")) + [FIRMWARE / "Makefile"]:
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
                      i.dip_preset_steps, i.battery_ok, i.gate_open)


def _mv(value) -> int:
    return -1 if value is None else value


def to_c_report(fields: dict) -> Report:
    """A StatusReport's fields (or a dict of them) as wlj_report_t. None figures are -1; cfg
    longer than the array is cut to it, unterminated, which C must refuse."""
    cfg = fields["cfg"].encode("latin-1")[:CFG_TEXT_CAP]
    return Report(fields["seq"], fields["armed"], fields["why"], _mv(fields["vbat_mv"]),
                  _mv(fields["pack_a_mv"]), _mv(fields["pack_b_mv"]), fields["revs"],
                  fields["ovf"], fields["ovf_stuck"], fields["gen"], cfg)


def report_fields(r) -> dict:
    return {name: getattr(r, name) for name in ("seq", "armed", "why", "vbat_mv", "pack_a_mv",
                                                 "pack_b_mv", "revs", "ovf", "ovf_stuck",
                                                 "gen", "fw", "cfg")}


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
