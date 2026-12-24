# tests/test_c_core_tick.py
"""The C tick agrees with supervisor_tick, tick by tick (plan 2026-11-07 Task 12).

firmware/core/wlj_tick.c and wlj_monitors.c mirror SupervisorState.at_power_up and
supervisor_tick. These tests replay through them the inputs the Python was fed, on every
scenario of tests/supervisor_board.py, on every edge case of tests/policy_vectors.EDGE_CASES and
on seeded random inputs, and compare every output of every tick: the three pins, the persist
request and the status line, byte for byte. A divergence names the vector, the tick, the field
and both values.

The policy fingerprint pins the arming policy to its generation: a change to what
supervisor_tick does with the recorded inputs of tests/policy_fingerprint_inputs.jsonl.gz fails
test_the_policy_fingerprint_matches_the_recorded_generation until POLICY_GENERATION is bumped in
both languages and the new fingerprint recorded in firmware/core/policy_generations.json. Those
inputs are frozen (Task 12 review 1, I-1): a generator, scenario or board-model edit cannot move
the fingerprint, and recording them again is an explicit step (`python3 -m tests.policy_vectors
--record-fingerprint-inputs`).
"""
from __future__ import annotations

import ctypes
import functools
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from tests.ccore import (
    LINE_FORMATTING,
    LINE_IDLE,
    LONGEST_LINE_LEN,
    REPORT_MAX_LEN,
    BatteryC,
    BuildC,
    ClosureC,
    CSplit,
    CTick,
    LimitC,
    LimitInC,
    PressC,
    OutC,
    OverflowC,
    RawC,
    RevsC,
    first_divergence,
    from_c_out,
    load_core,
    to_c_build,
    to_c_raw,
)
from tests.policy_vectors import (
    EDGE_CASES,
    FINGERPRINT_INPUTS,
    FINGERPRINT_RANDOM,
    Vector,
    change_list,
    edge_vector,
    fingerprint_document,
    random_vectors,
    read_input_records,
    scenario_vector,
    vector_record,
)
from tests.supervisor_board import SCENARIOS, McuReset
from wl_xreward import supervisor
from wl_xreward.status_link import parse_status_line
from wl_xreward.supervisor import (
    POLICY_GENERATION,
    REVS_MAX,
    U32_MAX,
    BatteryMonitor,
    BuildInfo,
    OverflowMonitor,
    RawInputs,
    RevolutionMonitor,
    SupervisorState,
    TickOutputs,
    battery_step,
    overflow_step,
    persist_due,
    revolution_step,
    supervisor_tick,
)

ROOT = Path(__file__).resolve().parents[1]
GENERATIONS = ROOT / "firmware" / "core" / "policy_generations.json"


@pytest.fixture(scope="module")
def core():
    return load_core()


# ---------------------------------------------------------------------------- the brief's five

@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_scenario_agrees_tick_by_tick(core, name):
    assert first_divergence(core, scenario_vector(name)) is None


def test_random_input_sequences_agree(core):                      # includes wrap and jitter vectors
    assert [first_divergence(core, v) for v in random_vectors(seed=7, n=50, ms=10_000)] == [None] * 50


def test_the_state_fits_in_256_bytes(core):
    assert core.wlj_sizeof_state() <= 256


def test_release_generation_is_the_same_in_c_and_python(core):
    assert core.wlj_policy_generation_release() == POLICY_GENERATION and 1 <= POLICY_GENERATION <= 7


@pytest.fixture(scope="module")
def fingerprint_doc():
    return fingerprint_document()


def test_the_policy_fingerprint_matches_the_recorded_generation(fingerprint_doc):
    recorded = json.loads(GENERATIONS.read_text())
    doc = json.dumps(fingerprint_doc, sort_keys=True, separators=(",", ":"))
    assert recorded[str(POLICY_GENERATION)] == hashlib.sha256(doc.encode("ascii")).hexdigest(), (
        "arming policy changed: bump POLICY_GENERATION in wl_xreward/supervisor.py and "
        "WLJ_POLICY_GENERATION_RELEASE in firmware/core/wlj_core.h, and record the new "
        "fingerprint")


def test_the_fingerprint_inputs_replay_and_reach_arming(fingerprint_doc):
    """The frozen inputs replay through supervisor_tick (the fixture raised otherwise), and what
    they hash is arming, not only frames: they hold every scenario and edge case recorded, the
    20 s random vectors, and the I-2 edge cases; and most runs arm (review 1, I-1, whose 5000 ms
    vectors never did)."""
    runs = fingerprint_doc["runs"]
    names = [r["name"] for r in runs]
    assert len(names) == len(set(names))
    assert {f"random(seed={FINGERPRINT_RANDOM['seed']})#{k}"
            for k in range(FINGERPRINT_RANDOM["n"])} <= set(names)
    assert FINGERPRINT_RANDOM["ms"] >= 20_000
    assert {"gap_of_104_ms_from_inside_the_first_pulse_of_the_replay_frame",
            "a_window_of_exactly_100_rested_samples",
            "tube_button_held_2600_ms_across_the_ms_wrap"} <= set(names)
    assert len(set(names) & set(SCENARIOS)) >= 50
    arming = [r for r in runs if any(v.get("arm_sw_mcu") for _, v in r["arm"])]
    assert len(arming) > len(runs) // 2
    assert sum(1 for r in arming if r["name"].startswith("random(")) >= 3
    assert FINGERPRINT_INPUTS.stat().st_size > 0


def test_the_fingerprint_inputs_arm_and_announce_the_same_through_the_c(core, fingerprint_doc):
    """Final whole-branch review, M-2: the fingerprint hashes what the PYTHON does with its frozen
    inputs, so a C-only change on an input shape that only the corpus holds would leave it
    unmoved. Replayed through the C core the same way (wlj_init, then wlj_tick open loop at
    generation 0, wlj_init again at each MCU reset with the board's calibration word), every
    run gives the same ARM_SW_MCU and CFG_PULSE_MCU change lists as fingerprint_document's."""
    build_c = to_c_build(BuildInfo(0, "0.0.0-fingerprint"))
    want = {r["name"]: (r["arm"], r["cfg"]) for r in fingerprint_doc["runs"]}
    seen = []
    for name, start_ms, stored, cal, ticks in read_input_records():
        c = CTick(core)
        c.init(start_ms, stored, cal)
        arm, cfg = [], []
        for entry in ticks:
            if isinstance(entry, McuReset):
                c.init(entry.now_ms, entry.stored_revs, cal, entry.kept)
                continue
            core.wlj_tick(c.state, ctypes.byref(to_c_raw(entry[1])), entry[0],
                          ctypes.byref(build_c), ctypes.byref(c.out))
            arm.append({"arm_sw_mcu": bool(c.out.arm_sw_mcu),
                        "motor_cut_mcu": bool(c.out.motor_cut_mcu)})
            cfg.append({"cfg_pulse_mcu": bool(c.out.cfg_pulse_mcu)})
        assert (change_list(arm), change_list(cfg)) == want[name], name
        seen.append(name)
    assert seen == list(want)


# ------------------------------------------------------------------- the edge cases, and more

@pytest.mark.parametrize("name", sorted(EDGE_CASES))
def test_every_edge_case_agrees_tick_by_tick(core, name):
    assert first_divergence(core, edge_vector(name)) is None


def test_the_long_gap_bound_is_at_least_the_terminator():
    """A gap past TICK_GAP_BOUND_MS that ends in a frame's first preamble pulse finds the pulse's
    LOW already longer than CONFIG_TERMINATOR_MS, so the abandon goes to the lead with or without
    F-R15, and setting long_gap before the abandon or after it is the same (review 1, I-2: c29
    is equivalent). Were the bound lowered under the terminator, the order would decide whether
    a LOW plays, and the gap_of_*_from_inside_the_first_pulse edge cases would need gaps between
    the two."""
    assert supervisor.TICK_GAP_BOUND_MS >= supervisor.CONFIG_TERMINATOR_MS


def test_random_vectors_at_every_generation_agree(core):
    vs = random_vectors(seed=8, n=12, ms=9000, generation=None)
    assert {v.build.policy_generation for v in vs} - {0} != set()
    assert [first_divergence(core, v) for v in vs] == [None] * len(vs)


def _events(v):
    """What the Python did while running v, read from its state tick by tick: a gate closure
    seen by a playing frame, an abandon past the lead (it plays the abandon's LOW), a frame
    segment started before the clock wrap and still playing after it, and a tube reset."""
    s = SupervisorState.at_power_up(v.start_ms, v.stored_revs, v.vrefint_cal)
    seen = set()
    for e in v.ticks:
        if isinstance(e, McuReset):
            s = SupervisorState.at_power_up(e.now_ms, e.stored_revs, v.vrefint_cal, e.kept)
            continue
        now, raw = e
        s, _ = supervisor_tick(s, raw, now, v.build)
        p = s.player
        if p is not None:
            if p.gate_closed_seen:
                seen.add("gate closed during a frame")
            if p.lead_index == 1:
                seen.add("abandoned past the lead")
            if p.start_ms > now:
                seen.add("a frame across the wrap")
        if s.revs.reset_done:
            seen.add("tube reset")
    return seen


def test_the_vectors_reach_what_they_are_meant_to():
    """A vector set that collapsed would agree vacuously. The random set wraps the clock, has
    late and long gaps, resets, arms, plays frames across the wrap and abandons them past the
    lead, closes the gate on a playing frame, clears the overflow latch, resets the tube,
    persists and sends lines (review 1, M-5)."""
    vs = random_vectors(seed=7, n=50, ms=10_000)
    ticks = [(v, e) for v in vs for e in v.ticks]
    outs = [o for v in vs for o in v.expected]
    assert any(v.start_ms > U32_MAX - 10_000 for v in vs)
    assert any(isinstance(e, McuReset) for _, e in ticks)
    gaps = set()
    for v in vs:
        prev = v.start_ms
        for e in v.ticks:
            if isinstance(e, McuReset):
                prev = e.now_ms
                continue
            gaps.add((e[0] - prev) & U32_MAX)
            prev = e[0]
    assert {1, 2, 3, 104} <= gaps
    assert any(o.arm_sw_mcu for o in outs) and any(o.cfg_pulse_mcu for o in outs)
    assert any(o.persist_revs is not None for o in outs)
    assert any(o.overflow_clr_mcu for o in outs)
    assert sum(o.report is not None for o in outs) > 500
    events = set().union(*(_events(v) for v in vs))
    assert events == {"gate closed during a frame", "abandoned past the lead",
                      "a frame across the wrap", "tube reset"}


def test_a_reset_in_a_vector_reinitialises_and_is_never_replayed_as_a_tick(core):
    """BoardModel.ticks records reset_mcu() as an McuReset (Task 1 review 1, M-1). Replayed
    without wlj_init there, the reset scenario diverges; so the replay must re-initialise."""
    v = scenario_vector("a_reset_in_the_first_frames_gen_field")
    assert sum(isinstance(e, McuReset) for e in v.ticks) == 1
    assert first_divergence(core, v) is None
    dropped = replace(v, ticks=[e for e in v.ticks if not isinstance(e, McuReset)])
    assert first_divergence(core, dropped) is not None


def test_a_divergence_names_the_vector_the_tick_the_field_and_both_values(core):
    v = scenario_vector("power_up_into_a_good_state")
    k = next(i for i, o in enumerate(v.expected) if o.cfg_pulse_mcu == 1)
    expected = list(v.expected)
    expected[k] = replace(expected[k], cfg_pulse_mcu=0)
    now_ms = [e[0] for e in v.ticks if not isinstance(e, McuReset)][k]
    msg = first_divergence(core, replace(v, expected=expected))
    assert msg == (f"power_up_into_a_good_state: tick #{k} (now_ms={now_ms}), cfg_pulse_mcu: "
                   f"C 1, Python 0")


# ------------------------------------------- the line: refused, and the pins written before it

def good_raw():
    from tests.supervisor_board import cascade_read, pack_samples
    from tests.policy_vectors import exact_reading
    v, vref = exact_reading(7400)
    return RawInputs(abd_out=0, float_sw=0, bypass=1, preset_samples=pack_samples(
        cascade_read(200)), vbat_raw=v, vrefint_raw=vref, gate=1, step_count=0,
        tube_button=1, queue_overflow=0, pack_a_raw=v, pack_b_raw=v)


def test_a_line_the_formatter_refuses_is_no_line_and_keeps_seq_and_the_reasons(core):
    """A wlj_format_report of 0 (here, a firmware version the line cannot carry, which
    BuildInfo would refuse): report_len 0, the pins still written, seq not advanced and the
    reasons seen kept, so the next line, with a good build, is seq 0 and names them. The oracle
    cannot produce it, so in a vector it is a divergence."""
    c = CTick(core)
    c.init(0, 0, 1654)
    bad = BuildC(0, b"1.0 beta")
    raw = replace(good_raw(), float_sw=1)                 # the float open: a reason
    ctypes.memset(ctypes.byref(c.out), 0xA5, ctypes.sizeof(c.out))   # review 1, M-1: a canary
    got = c.tick(raw, 0, bad)
    assert c.out.report_len == 0
    assert got["report"] is None
    assert (got["arm_sw_mcu"], got["cfg_pulse_mcu"], got["overflow_clr_mcu"], got["motor_cut_mcu"]) == (0,) * 4
    got = c.tick(good_raw(), 1, to_c_build(BuildInfo(0, "0.0.0-test")))
    line = got["report"].decode("ascii")
    assert line.startswith("JUICER seq=0 armed=0 why=float,battery ")
    # and as a vector: the Python's line on tick 0 against C's none
    s = SupervisorState.at_power_up(0, 0, 1654)
    _, out = supervisor_tick(s, raw, 0, BuildInfo(0, "0.0.0-test"))
    v = Vector("refused", 0, 0, 1654, BuildInfo(0, "0.0.0-test"), [(0, raw)], [out])
    assert first_divergence(core, v) is None
    msg = first_divergence(core, replace(v, build=replace_fw(v.build)))
    assert msg is not None and ", report: C None, Python b'JUICER seq=0" in msg


def replace_fw(build):
    """A BuildInfo whose fw the line cannot carry, built past its own check."""
    b = object.__new__(BuildInfo)
    object.__setattr__(b, "policy_generation", build.policy_generation)
    object.__setattr__(b, "fw_version", "1.0 beta")
    return b


@pytest.mark.parametrize("gen", [8, 255])
def test_a_frame_the_core_cannot_make_is_a_fail_safe_stop(core, gen):
    """A generation past 7 (which BuildInfo refuses) gives no frame: ARM stays off and CFG at its
    idle, from the tick the box would announce on, and it never arms."""
    c = CTick(core)
    c.init(0, 0, 1654)
    build = BuildC(gen, b"0.0.0-test")
    outs = [c.tick(good_raw(), t, build) for t in range(12_000)]
    assert all(o["arm_sw_mcu"] == 0 for o in outs)
    assert all(o["cfg_pulse_mcu"] == 0 for o in outs)        # CFG net HIGH: its disarmed idle


# ------------------------------------------- ruling F-R24: the policy half and the report half

CHUNK = int(re.search(r"#define WLJ_REPORT_CHUNK (\d+)u",
                      (ROOT / "firmware" / "core" / "wlj_core.h").read_text())[1])


SPLIT_GROUPS = 8


@functools.lru_cache(maxsize=SPLIT_GROUPS)
def split_group(k) -> tuple:
    """Every SPLIT_GROUPS-th vector, from k, of every scenario, every edge case and the seeded
    random vectors of test_random_input_sequences_agree (every tick spacing, the clock's wrap,
    arming), made alone, so that a worker running one group need not make the rest (re-review
    1, RM-4: one test over every vector set the suite's floor)."""
    recipes = ([lambda n=n: scenario_vector(n) for n in sorted(SCENARIOS)]
               + [lambda n=n: edge_vector(n) for n in sorted(EDGE_CASES)])
    vs = [make() for i, make in enumerate(recipes) if i % SPLIT_GROUPS == k]
    first = len(recipes)
    return (*vs, *(v for i, v in enumerate(random_vectors(seed=7, n=50, ms=10_000), first)
                   if i % SPLIT_GROUPS == k))


# Chunk 1 resumes the formatter at every byte boundary, the property the sweep exists for; 2 and
# 3 at every second and third; the shipped chunk and one past it; and the whole line at once. The
# only chunk-dependent code is the `k < chunk` loop of wlj_report_format and wlj_report_step
# (re-review 1, RM-4). Every chunk from 1 to the cap (256) runs under `slow`, and on the longest
# line in tests/test_c_core_pure.py by default.
DEFAULT_CHUNKS = (1, 2, 3, CHUNK, CHUNK + 1, REPORT_MAX_LEN)


def assert_chunks_agree(core, group, chunks):
    lines = 0
    for v in split_group(group):
        ref, split = CTick(core), CSplit(core)
        ref.init(v.start_ms, v.stored_revs, v.vrefint_cal)
        split.init(v.start_ms, v.stored_revs, v.vrefint_cal)
        build_c = to_c_build(v.build)
        for entry in v.ticks:
            if isinstance(entry, McuReset):
                ref.init(entry.now_ms, entry.stored_revs, v.vrefint_cal, entry.kept)
                split.init(entry.now_ms, entry.stored_revs, v.vrefint_cal, entry.kept)
                continue
            now_ms, raw = entry
            want = ref.tick(raw, now_ms, build_c)["report"]
            took = split.policy(raw, now_ms, build_c)
            assert took == (want is not None), (v.name, now_ms)
            if not took:
                continue
            for chunk in chunks:
                assert split.line.clone().format_all(chunk) == (want, -(-len(want) // chunk)), (
                    v.name, now_ms, chunk)
            split.line.format_all(REPORT_MAX_LEN)
            core.wlj_report_step(split.line.buf, len(want))
            assert split.line.phase == LINE_IDLE
            lines += 1
    assert lines > 10


@pytest.mark.parametrize("group", range(SPLIT_GROUPS))
def test_the_line_is_the_same_at_every_chunk_size(core, group):
    """(i) The report half formats each snapshot to the same bytes whatever the chunk: at chunk
    sizes DEFAULT_CHUNKS, in ceil(len / chunk) calls, each line equals wlj_tick's (policy half
    and the whole line at once), which every vector holds to the Python's. Run on every snapshot
    of every scenario, edge case and random vector."""
    assert_chunks_agree(core, group, DEFAULT_CHUNKS)


@pytest.mark.slow
@pytest.mark.parametrize("group", range(SPLIT_GROUPS))
def test_the_line_is_the_same_at_every_chunk_size_from_1_to_the_cap(core, group):
    assert_chunks_agree(core, group, range(1, REPORT_MAX_LEN + 1))


PIN_FIELDS = ("arm_sw_mcu", "cfg_pulse_mcu", "overflow_clr_mcu", "motor_cut_mcu", "kept",
              "persist_revs")


def why_of(line: bytes) -> int:
    return parse_status_line(line).why


def run_split(core, v, report):
    """The vector through wlj_tick_policy with `report(core, line, now_ms)` as the report half
    after every tick. Returns the pins and the persist of every tick, C's and the Python's; and
    the lines of each: C's as (tick, armed, why, valid) at each snapshot, the Python's as (tick,
    why) wherever it sent one, `tick` the tick's index in the vector (now_ms wraps)."""
    split = CSplit(core)
    split.init(v.start_ms, v.stored_revs, v.vrefint_cal)
    build_c = to_c_build(v.build)
    fw = v.build.fw_version.encode("ascii")
    pins, c_lines, python_lines = [], [], []
    expected = iter(v.expected)
    for index, entry in enumerate(v.ticks):
        if isinstance(entry, McuReset):
            split.init(entry.now_ms, entry.stored_revs, v.vrefint_cal, entry.kept)
            c_lines.append(None)                      # nothing carries across a reset
            python_lines.append(None)
            continue
        now_ms, raw = entry
        want = next(expected)
        if split.policy(raw, now_ms, build_c):
            r = split.line.report()
            c_lines.append((index, r.armed, r.why,
                            core.wlj_report_valid(ctypes.byref(r), fw)))
        got = from_c_out(split.out)
        pins.append(tuple(got[f] for f in PIN_FIELDS))
        if want.report is not None:
            python_lines.append((index, why_of(want.report)))
        report(core, split.line, now_ms)
    want_pins = [tuple(getattr(o, f) for f in PIN_FIELDS) for o in v.expected]
    return pins, want_pins, c_lines, python_lines


def assert_late_lines_carry_the_reasons(c_lines, python_lines):
    """RM-2: a line held back by a busy one goes out late, but with the reasons the Python's
    lines named meanwhile. For each Python line at tick t naming reason b, b was seen at some
    tick in (p, t], p the Python's line before it; C carries b in its first line at or after
    that tick. So b is in some C line in (p, c], c the first C line at or after t. Skipped where
    a C line in that span is armed (an armed line carries none, as the Python's do) or no C line
    comes at or after t (the vector ends first). Walked segment by segment between resets.
    (A C line is not a superset of the Python's lines since its own last line: a reason the
    Python names at t may have gone out already in a C line between p and t.)"""
    def segments(xs):
        seg = []
        for x in xs:
            if x is None:
                yield seg
                seg = []
            else:
                seg.append(x)
        yield seg

    checked = 0
    for cs, ps in zip(segments(c_lines), segments(python_lines)):
        prev = -1
        for t, why in ps:
            after = [c for c in cs if c[0] >= t]
            if after:
                span = [c for c in cs if prev < c[0] <= after[0][0]]
                if not any(c[1] for c in span):
                    carried = 0
                    for c in span:
                        carried |= c[2]
                    assert why & carried == why, (t, why, [(c[0], c[2]) for c in span])
                    checked += 1
            prev = t
    return checked


def never(core, line, now_ms):
    """The line is snapshotted once and never formatted or sent."""


def one_byte_a_tick(core, line, now_ms):
    if line.phase == LINE_FORMATTING:
        core.wlj_report_format(line.buf, 1)
    else:
        core.wlj_report_step(line.buf, core.wlj_line_len(line.buf))


def the_platform(core, line, now_ms):
    """main.c's: one wlj_report_step a pass, every byte counted sent (no UART until Task 14)."""
    core.wlj_report_step(line.buf, core.wlj_line_len(line.buf))


def every_ms(v) -> bool:
    times = [e[0] for e in v.ticks if not isinstance(e, McuReset)]
    return all((b - a) & 0xFFFFFFFF == 1 for a, b in zip(times, times[1:]))


@pytest.mark.parametrize("group", range(SPLIT_GROUPS))
@pytest.mark.parametrize("report", [never, one_byte_a_tick, the_platform],
                         ids=["never", "one-byte-a-tick", "the-platform"])
def test_the_policy_half_s_pins_and_persist_do_not_depend_on_the_report_half(core, report,
                                                                              group):
    """(ii) Whether the line is never formatted, formatted a byte a tick, or stepped as the
    platform steps it, every tick's pins and persist are the Python's. A line that waits on a
    busy one is not lost from the record: it goes out late with the reasons the Python's lines
    named meanwhile (RM-2). Every snapshot passes wlj_report_valid, which the policy half runs
    only in part (wlj_tick.c, status_line).

    In the platform's flow, at WLJ_REPORT_CHUNK bytes a pass a line is formatted and freed in
    ceil(234 / chunk) + 1 passes (the longest line, LONGEST_LINE_LEN; the cap, 256, would take
    53), under WLJ_REPORT_MIN_SPACING_MS: so on every vector whose ticks
    are 1 ms apart, C snapshots a line on exactly the ticks the Python sends one, and the busy
    line never holds one back (with the UART keeping up: Task 14)."""
    assert -(-LONGEST_LINE_LEN // CHUNK) + 1 < supervisor.REPORT_MIN_SPACING_MS
    deferred = carried = punctual = 0
    for v in split_group(group):
        pins, want_pins, c_lines, python_lines = run_split(core, v, report)
        assert pins == want_pins, v.name
        assert all(c[3] for c in c_lines if c is not None), v.name
        carried += assert_late_lines_carry_the_reasons(c_lines, python_lines)
        snapshots = [c[0] for c in c_lines if c is not None]
        sent = [p[0] for p in python_lines if p is not None]
        deferred += len(sent) - len(snapshots)
        if report is the_platform and every_ms(v):
            assert snapshots == sent, v.name
            punctual += 1
    assert carried > 10
    if report is never:
        assert deferred > 10           # the busy line held back nearly every line
    if report is the_platform:
        assert punctual >= 1


# ------------------------------------------------------------------ H-2: the bounds, directly

def c_overflow(o: OverflowMonitor) -> OverflowC:
    return OverflowC(o.count, o.prev_latched, o.clr_until_ms is not None,
                     o.clr_until_ms or 0, o.stuck)


def py_overflow(c: OverflowC) -> OverflowMonitor:
    return OverflowMonitor(c.count, c.prev_latched, c.clr_until_ms if c.has_clr_until else None,
                           c.stuck)


def test_the_overflow_count_saturates_alike_at_the_bound(core):
    py = OverflowMonitor(U32_MAX - 2, False, None)
    c = c_overflow(py)
    for now in range(200):
        latched = now % 20 < 10
        py, clear = overflow_step(py, latched, now)
        assert core.wlj_overflow_step(ctypes.byref(c), latched, now) == clear
        assert py_overflow(c) == py, now
    assert py.count == U32_MAX


def c_revs(r: RevolutionMonitor) -> RevsC:
    return RevsC(r.steps, r.hw_last, r.last_step_ms is not None, r.last_step_ms or 0,
                 r.press_since_ms is not None, r.press_since_ms or 0, r.reset_done, r.saved_revs)


def py_revs(c: RevsC) -> RevolutionMonitor:
    return RevolutionMonitor(c.steps, c.hw_last, c.last_step_ms if c.has_last_step else None,
                             c.press_since_ms if c.has_press_since else None, c.reset_done,
                             c.saved_revs)


@pytest.mark.parametrize("stored", [0, REVS_MAX - 1, REVS_MAX, REVS_MAX + 1, U32_MAX])
def test_the_stored_count_is_clamped_alike(core, stored):
    c = RevsC()
    core.wlj_revs_at_power_up(ctypes.byref(c), stored)
    assert py_revs(c) == RevolutionMonitor.at_power_up(stored)


@pytest.mark.parametrize("start", [U32_MAX - 1000, U32_MAX - 101, U32_MAX - 100, U32_MAX])
def test_the_step_count_saturates_alike_at_the_bound(core, start):
    py = RevolutionMonitor(start, 0, None, None, False, REVS_MAX - 100)
    c = c_revs(py)
    hw = 0
    for now in range(1, 400):
        hw = (hw + (now % 7)) & 0xFFFF
        pressed = 300 <= now
        py = revolution_step(py, hw, pressed, now)
        core.wlj_revolution_step(ctypes.byref(c), hw, pressed, now)
        assert py_revs(c) == py and core.wlj_persist_due(ctypes.byref(c)) == persist_due(py)
    assert py.steps == U32_MAX


def test_a_none_reading_never_reads_as_a_full_battery(core):
    """Task 11 review 1, M-4: C's -1 for no reading is counted as a bad tick, never compared
    with an unsigned threshold, where it would read as 4 294 967 295 mV."""
    py, c = BatteryMonitor.at_power_up(0), BatteryC(-1, False, 0, 0, 0, 0)
    for now in range(0, 3001):
        mv = None if now % 3 else 7400
        py = battery_step(py, mv, True, now)
        core.wlj_battery_step(ctypes.byref(c), -1 if mv is None else mv, True, now)
        got = BatteryMonitor(None if c.filtered_mv == -1 else c.filtered_mv, c.ok,
                             c.window_start_ms, c.window_sum, c.window_n, c.window_bad)
        assert got == py, now
    assert py.ok is False and py.filtered_mv is None


# ---------------------------------------------------------------------- the mirrors and the dump

def test_every_tick_structure_mirror_is_the_size_the_c_says(core):
    for mirror, fn in ((RawC, core.wlj_sizeof_raw), (OutC, core.wlj_sizeof_out),
                       (BuildC, core.wlj_sizeof_build), (OverflowC, core.wlj_sizeof_overflow),
                       (RevsC, core.wlj_sizeof_revs), (BatteryC, core.wlj_sizeof_battery),
                       (LimitC, core.wlj_sizeof_limit), (LimitInC, core.wlj_sizeof_limit_in),
                       (ClosureC, core.wlj_sizeof_closure), (PressC, core.wlj_sizeof_press)):
        assert ctypes.sizeof(mirror) == fn(), mirror.__name__
    assert OutC.report.size == REPORT_MAX_LEN


def test_rawinputs_and_tickoutputs_are_mirrored_field_for_field():
    from tests.ccore import OUT_FIELDS, RAW_FIELDS
    assert RAW_FIELDS == tuple(RawInputs.__dataclass_fields__)
    assert set(OUT_FIELDS) == set(TickOutputs.__dataclass_fields__)


def test_the_dump_writes_one_json_line_per_vector(tmp_path):
    rec = vector_record(scenario_vector("a_reset_in_the_first_frames_gen_field"))
    assert rec["resets"] and rec["inputs"][0][0] == 0 and rec["outputs"][0][0] == 0
    assert set(rec["inputs"][0][1]) == set(RawInputs.__dataclass_fields__) | {"gap_ms"}
    json.dumps(rec)


@pytest.mark.slow
def test_the_dump_command_runs(tmp_path):
    path = tmp_path / "vectors.jsonl"
    r = subprocess.run([sys.executable, "-m", "tests.policy_vectors", "--dump", str(path)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    lines = path.read_text().splitlines()
    assert len(lines) == len(SCENARIOS) + len(EDGE_CASES) + 20
    assert all(json.loads(line)["name"] for line in lines)
