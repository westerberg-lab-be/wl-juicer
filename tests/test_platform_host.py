# tests/test_platform_host.py
"""iwdg.c and time.c, compiled for the host against models of their registers (plan 2026-11-07
Task 13, review 1, I-3).

tests/platform_host/stm32g0xx.h includes the vendored register map, then routes IWDG, TIM14,
the other timers and RCC through the two harnesses' models (harness_iwdg.c, harness_time.c),
which say what each file wrote, in what order, and what it did with what it read back. These
are behaviour tests: each fails if the property it names is broken, however the source is
spelled. What the models cannot show (the real LSI, the real bus) is the parent spec's Sec.12
rows'.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import test_supervisor_abandon as abandon
from tests import toolchains
from tests.ccore import FIRMWARE
from wl_xreward.supervisor import TICK_GAP_BOUND_MS

HOST_CC = shutil.which("cc")
needs_cc = toolchains.needs(HOST_CC is None, "a host C compiler (cc) is wl.yaml's "
                                             "third_party gcc")
PLATFORM = FIRMWARE / "platform" / "g030"
HARNESS = Path(__file__).resolve().parent / "platform_host"


def build_id(no_unlock: int, long: int) -> str:
    return ('#define WLJ_FW_VERSION "host"\n#define WLJ_BUILD_GENERATION 0u\n'
            f"#define WLJ_DEBUG {no_unlock | long}\n#define WLJ_DEBUG_IWDG_NO_UNLOCK {no_unlock}\n"
            f"#define WLJ_DEBUG_IWDG_LONG {long}\n")


def compile_harness(out: Path, harness: str, source: str, no_unlock: int = 0,
                    long: int = 0) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "wlj_build_id.h").write_text(build_id(no_unlock, long))
    exe = out / harness
    subprocess.run([HOST_CC, "-std=c11", "-Wall", "-Wextra", "-Werror", "-DSTM32G030xx",
                    f"-I{out}", f"-I{HARNESS}", f"-I{PLATFORM}", f"-I{FIRMWARE / 'core'}", f"-I{FIRMWARE / 'store'}",
                    "-isystem", str(FIRMWARE / "vendor/cmsis_core/CMSIS/Core/Include"),
                    "-isystem", str(FIRMWARE / "vendor/cmsis_device_g0/Include"),
                    "-o", str(exe), str(HARNESS / f"{harness}.c"), str(PLATFORM / source)],
                   check=True, capture_output=True, text=True)
    return exe


@pytest.fixture(scope="module")
def harnesses(tmp_path_factory):
    toolchains.skip_without(HOST_CC is None, "no host cc")
    root = tmp_path_factory.mktemp("platform-host")
    return {"iwdg": compile_harness(root / "release", "harness_iwdg", "iwdg.c"),
            "iwdg_no_unlock": compile_harness(root / "no-unlock", "harness_iwdg", "iwdg.c", 1),
            "iwdg_long": compile_harness(root / "long", "harness_iwdg", "iwdg.c", long=1),
            "time": compile_harness(root / "time", "harness_time", "time.c")}


def run(exe: Path, *args) -> list[str]:
    r = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.returncode, r.stdout[-400:], r.stderr)
    return r.stdout.splitlines()


def define(name: str, path: Path) -> int:
    m = re.search(rf"#define {name} (\d+)u", path.read_text())
    assert m, name
    return int(m[1])


# ---------------------------------------------------------------------------
# iwdg.c
# ---------------------------------------------------------------------------

@needs_cc
def test_iwdg_starts_unlocks_programs_waits_for_the_update_then_reloads(harnesses):
    """Start, unlock, PR 3 and RLR 66 (ruling R-L104; RLR 69 until then); then it polls SR while PVU/RVU are set (the model holds
    them for 3 accesses, reading back the old values meanwhile), and only then reloads and
    reads back. A start without the wait reads the reset values back and refuses."""
    log = run(harnesses["iwdg"], "start", 1, 1, 3)
    assert log[-1] == "STARTED", log
    keys = [line for line in log if line.startswith("KR ")]
    assert keys == ["KR CCCC", "KR 5555", "KR AAAA"], log
    assert log.index("PR 3") < log.index("KR AAAA") and log.index("RLR 66") < log.index("KR AAAA")
    assert log.index("KR 5555") < log.index("PR 3")
    assert "busy" in log[log.index("RLR 66"):log.index("KR AAAA")], log
    assert "safe" not in log


@needs_cc
@pytest.mark.parametrize("pr_takes, rlr_takes", [(0, 1), (1, 0), (0, 0)])
def test_iwdg_refuses_to_start_when_either_register_does_not_take(harnesses, pr_takes,
                                                                   rlr_takes):
    """The read-back needs both PR and RLR (a write that did not take leaves the reset values,
    a 550 ms timeout): either one wrong refuses, outputs safe first, and nothing kicks after."""
    log = run(harnesses["iwdg"], "start", pr_takes, rlr_takes, 3)
    assert log[-1].startswith("REFUSED"), log
    assert log.index("safe") < log.index("irq off")
    assert not [line for line in log[log.index("safe"):] if line.startswith("KR ")]


@needs_cc
def test_iwdg_waits_for_the_update_at_most_its_bound_then_refuses(harnesses):
    """SR never clears: it refuses after exactly WLJ_IWDG_UPDATE_BOUND_MS on the time base,
    not sooner and not never; and an update that clears inside the bound starts."""
    bound = define("WLJ_IWDG_UPDATE_BOUND_MS", PLATFORM / "iwdg.c")
    assert bound == 50
    log = run(harnesses["iwdg"], "start", 1, 1, -1)
    assert log[-1] == f"REFUSED {bound}", log[-6:]
    assert log.index("safe") < log.index("irq off")
    assert "KR AAAA" not in log
    assert run(harnesses["iwdg"], "start", 1, 1, bound - 5)[-1] == "STARTED"


@needs_cc
def test_the_no_unlock_negative_control_refuses_to_start(harnesses):
    """WLJ_DEBUG_IWDG_NO_UNLOCK=1 (the bench's control): PR and RLR stay locked, the read-back
    disagrees, and it refuses (the parent spec's Sec.12 deliberate-hang row)."""
    log = run(harnesses["iwdg_no_unlock"], "start", 1, 1, 3)
    assert "KR 5555" not in log and "PR ignored" in log and "RLR ignored" in log
    assert log[-1].startswith("REFUSED"), log


@needs_cc
def test_the_long_reload_control_programs_rl_92_and_starts(harnesses):
    """WLJ_DEBUG_IWDG_LONG=1 (review 1, M-5): RL 92, which the read-back accepts, so the box
    arms, and the hang row's analyser can tell it from the shipped RL 66 (ruling R-L104; RL 69
    before it): its shortest gate sample to reset (fastest LSI) is longer than the shipped one's
    longest (slowest LSI, rule 1's 74.71 ms; 77.97 ms at RL 69), so a reading over 78 ms is the
    long build and not the shipped one, which must read under 74.8 ms."""
    log = run(harnesses["iwdg_long"], "start", 1, 1, 3)
    assert "RLR 92" in log and "PR 3" in log and log[-1] == "STARTED", log
    assert define("WLJ_IWDG_RL_LONG", PLATFORM / "iwdg.c") == 92
    slow, fast = min(abandon.LSI_KHZ), max(abandon.LSI_KHZ)
    shipped_longest = abandon.sample_to_kick_ms() + abandon.iwdg_timeout_ms(slow) + 1 / slow
    long_shortest = abandon.sample_to_kick_ms() + abandon.iwdg_timeout_ms(fast, rl=92)
    assert round(shipped_longest, 2) == 74.71 and shipped_longest < 74.8 < 78 < long_shortest
    assert long_shortest < TICK_GAP_BOUND_MS
    assert round(abandon.iwdg_timeout_ms(fast, rl=92), 1) == 87.5
    assert round(abandon.iwdg_timeout_ms(min(abandon.LSI_KHZ), rl=92), 1) == 100.9


@needs_cc
def test_the_kick_is_the_reload_key(harnesses):
    assert run(harnesses["iwdg"], "kick") == ["KR AAAA"]


# ---------------------------------------------------------------------------
# time.c
# ---------------------------------------------------------------------------

@needs_cc
def test_the_time_base_is_tim14_at_2_us_a_count(harnesses):
    """TIM14 (TIM3 is the STEP counter's), clocked, prescaled to 16 MHz / 32 = 500 kHz, free
    running over 16 bits, the prescaler loaded by an update event before counting."""
    out = dict(line.split() for line in run(harnesses["time"], "init"))
    assert int(out["PSC"]) + 1 == 16_000_000 // 500_000 == 32
    assert int(out["ARR"]) == 0xFFFF and int(out["CR1"]) & 1 and out["TIM14EN"] == "1"
    assert out["UG"] == "1" and out["OTHER"] == "0"


@needs_cc
@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("max_gap_us", [10, 900, 50_000, 131_000])
def test_wlj_now_ms_counts_milliseconds_across_wraps(harnesses, seed, max_gap_us):
    """Ten seconds of calls at random gaps up to 131 ms (under the 16-bit wrap, 131.072 ms):
    wlj_now_ms is every whole millisecond of counts, and the counts keep time with the 16 MHz
    clock (to the millisecond)."""
    line = run(harnesses["time"], "clock", 10_000, max_gap_us, seed)[0]
    v = dict(zip(line.split()[::2], map(int, line.split()[1::2])))
    assert v["NOW"] == v["EXPECT"], v
    assert abs(v["NOW"] - v["SIM"]) <= 1, v
    assert v["SIM"] >= 10_000 and v["OTHER"] == 0


def phase(harnesses, tick: int, at_us: int, phase_us: int = 750) -> tuple[int, int]:
    line = run(harnesses["time"], "phase", tick, at_us, phase_us)[0]
    # Task 13 review 1, M-3: it returns with interrupts masked, and masked since its last poll
    # of the timer, whether it waited or not; main.c unmasks them after the write.
    m = re.fullmatch(r"RET (\d) AT_US (\d+) OTHER 0 MASKED 1 POLL_MASKED 1", line)
    assert m, line
    return int(m[1]), int(m[2]) - tick * 1000


@needs_cc
@pytest.mark.parametrize("at_us", [60, 400, 748])
def test_the_write_waits_for_its_phase_in_the_ticks_millisecond(harnesses, at_us):
    """Called before 750 us into the tick's millisecond, it returns true at the first count past
    750 us (2 us a count)."""
    on_phase, at = phase(harnesses, 5, at_us)
    assert on_phase == 1 and 750 < at <= 754, at


@needs_cc
@pytest.mark.parametrize("at_us", [800, 999, 1100, 1900, 2500])
def test_a_late_write_returns_at_once_and_says_so(harnesses, at_us):
    """Past the phase, or in a later millisecond (a tick that overran), it returns false at
    once: it never waits for a later millisecond's phase."""
    on_phase, at = phase(harnesses, 5, at_us)
    assert on_phase == 0 and at_us <= at <= at_us + 4, at


def test_time_c_names_no_timer_but_tim14():
    src = re.sub(r"/\*.*?\*/", "", (PLATFORM / "time.c").read_text(), flags=re.S)
    assert set(re.findall(r"\bTIM\d+\b", src)) == {"TIM14"}


@needs_cc
def test_the_debug_side_timings_read_the_us_into_the_tick_and_keep_the_largest(harnesses):
    """Task 14 review 1, I-1 (ruling F-R26): wlj_note_us_into, which main.c's debug builds call
    on entry to the phase wait (max_ready_us) and at the end of the tail (max_tail_end_us), returns
    the microseconds from the start of the tick's millisecond, to the 2 us count, past 1000 for a
    pass that overran, and keeps the largest seen across passes."""
    calls = ["5:300", "5:900", "6:400", "7:1300", "9:200", "9:2500", "100:120000", "221:60"]
    out = run(harnesses["time"], "into", *calls)
    assert len(out) == len(calls), out
    biggest = 0
    for line, call in zip(out, calls):
        m = re.fullmatch(r"US (\d+) AT_US (\d+) MAX (\d+)", line)
        assert m, line
        us, at, kept = map(int, m.groups())
        target = int(call.split(":")[1])
        assert us == at and target <= us <= target + 4, (call, line)
        biggest = max(biggest, us)
        assert kept == biggest, (call, line)
