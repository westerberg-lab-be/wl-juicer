# tests/test_firmware_platform.py
"""The G030 platform's pins and peripherals (plan 2026-11-07 Task 14).

pins.h against the committed sheet and the MCU's own pinout; the platform held to calling
nothing of the core's but its three entry points; the pass order; and io.c, dip.c, uart.c and
adc.c compiled for the host against models of their registers (tests/platform_host/), so each
property below fails if it is broken, however the source is spelled. What no model can show
(the DIP's real timing, the ADC's readings, the line on the wire) is a bring-up check: the
parent spec's Sec.12 rows from Tasks 9, 10 and 13, which main-plan Task 16 runs.
"""
from __future__ import annotations

import itertools
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import toolchains
from tests.ccore import FIRMWARE
from tests.test_firmware_build import (
    ARM_GCC,
    COUNTER_LOG,
    FLASH_BASE,
    SRAM_BYTES,
    STACK_BYTES,
    berkeley_size,
    code,
    function_body,
    literal_words,
    load_wcet,
    make_target,
    needs_arm,
    sections,
    symbols,
    tool,
)
from tests.test_netlist import build_graph
from tests.test_platform_host import HARNESS, build_id
from wl_xreward.supervisor import preset_from_samples

REPO = Path(__file__).resolve().parents[1]
PLATFORM = FIRMWARE / "platform" / "g030"
PINS_JSON = json.loads((REPO / "hardware/mcu/stm32g030c8_pins.json").read_text())
PAD = {p["pad"]: p for p in PINS_JSON["pads"]}
HOST_CC = shutil.which("cc")
needs_cc = toolchains.needs(HOST_CC is None, "a host C compiler (cc) is wl.yaml's "
                                             "third_party gcc")

ROW = re.compile(r"X\((\w+),\s*([A-D]),\s*(\d+),\s*(IN|OUT|AF|ANALOG),\s*(\d+),\s*(\w+),\s*"
                 r"(NONE|UP|DOWN)\)")


def pin_rows() -> dict[str, dict]:
    """pins.h's WLJ_PINS rows: net -> {port, pin, mode, af, fn, pull}."""
    text = (PLATFORM / "pins.h").read_text()
    body = text[text.index("#define WLJ_PINS(X)"):text.index("/* clang-format on */")]
    rows = {}
    for m in ROW.finditer(body):
        assert m[1] not in rows, m[1]
        rows[m[1]] = {"port": m[2], "pin": int(m[3]), "mode": m[4], "af": int(m[5]),
                      "fn": m[6], "pull": m[7]}
    return rows


def pins_h() -> dict[str, str]:
    return {net: f"P{r['port']}{r['pin']}" for net, r in pin_rows().items()}


def json_port_pin(pad: int) -> str:
    """The pad's port pin at reset (pads 33/34 are PA11/PA12 until a remap nobody sets)."""
    return PAD[pad].get("reset_function") or PAD[pad]["names"][-1]


def is_port_pad(pad: int) -> bool:
    return bool(re.fullmatch(r"P[A-F]\d{1,2}", json_port_pin(pad)))


@pytest.fixture(scope="module")
def sheet_pads():
    """pad -> net on the committed sheets (hardware/juicer/sheets/*.kicad_sch)."""
    graph = build_graph()
    (mcu,) = {r for r, lib in graph.lib_id.items() if "STM32G030C8" in lib}
    return {int(p): n for (r, p), n in graph.pin_net.items() if r == mcu}


def pin_map() -> dict[int, str]:
    from gen_juicer_sensors import _MCU_PIN_MAP  # tests.test_netlist put hardware/gen on the path
    return {int(pad): net for pad, net in _MCU_PIN_MAP.items()}


# ---------------------------------------------------------------------------
# Step 1: pins.h is the sheet
# ---------------------------------------------------------------------------

def test_every_mcu_net_in_pins_h_matches_the_sheet_and_the_pinout(sheet_pads):
    """One row per signal pad, on the port pin the pad is at reset; the committed sheet and the
    generator's _MCU_PIN_MAP agree, TP_BENCH_MCU (PD0, pad 38) among them."""
    from_sheet = {net: json_port_pin(pad) for pad, net in sheet_pads.items() if is_port_pad(pad)}
    from_map = {net: json_port_pin(pad) for pad, net in pin_map().items() if is_port_pad(pad)}
    assert pins_h() == from_sheet == from_map
    assert pins_h()["TP_BENCH_MCU"] == "PD0" and sheet_pads[38] == "TP_BENCH_MCU"
    assert {r["port"] for r in pin_rows().values()} <= {"A", "B", "D"}   # io.c's gpio()


def test_the_uart_and_timer_pins_use_alternate_functions_the_pin_has():
    """Every AF row's number is that function on that pad (DS12991 Rev 6 Tables 13-17, as the
    JSON carries them); no other row names a function."""
    pad_of = {json_port_pin(p): p for p in PAD if is_port_pad(p)}
    used = []
    for net, r in pin_rows().items():
        pad = pad_of[f"P{r['port']}{r['pin']}"]
        if r["mode"] == "AF":
            assert PAD[pad]["alternate_functions"].get(f"AF{r['af']}") == r["fn"], net
            used.append(r["fn"])
        else:
            assert (r["af"], r["fn"]) == (0, "NONE"), net
    assert sorted(used) == ["SWCLK", "SWDIO", "TIM1_CH1", "TIM3_ETR", "USART2_TX"]


def test_the_modes_and_pulls_are_the_briefs():
    """Outputs: the seven safe.c drives (the motor cut-off since Step 9u) and the bench toggle, no pull. Inputs: no pull but the gate
    tap's pull-down (an open trace reads closed). The ADC inputs and ABD_IN analog. No QUIET
    input (deferred with the ABD05). The SWD pair as at reset."""
    rows = pin_rows()
    outs = {n for n, r in rows.items() if r["mode"] == "OUT"}
    assert outs == {"ARM_SW_MCU", "QUIET_SW_MCU", "QUEUE_OVERFLOW_CLR_N_MCU", "CFG_PULSE_MCU",
                    "PRESET_CLK_MCU", "PRESET_LOAD_MCU", "TP_BENCH_MCU", "MOTOR_CUT_MCU"}
    pulls = {n: r["pull"] for n, r in rows.items() if r["pull"] != "NONE"}
    assert pulls == {"ARM_GATE_TAP_MCU": "DOWN", "REQUEST_TAP_MCU": "DOWN", "MCU_SWDIO": "UP", "MCU_SWCLK": "DOWN"}
    assert {n for n, r in rows.items() if r["mode"] == "ANALOG"} == {
        "VBAT_ADC", "PACK_A_ADC", "PACK_B_ADC", "ABD_IN"}
    assert not [n for n in rows if "QUIET" in n and n != "QUIET_SW_MCU"]
    assert not [r for r in rows.values() if r["fn"].endswith("_RX")]


def test_no_remap_and_no_booster():
    """WLJ_PA11_PA12_REMAP is 0 and no file writes SYSCFG (the remap bits, and PA1's booster,
    which DS12991 Table 56 note 2 wants off at VDDA >= 2.4 V)."""
    assert re.search(r"#define WLJ_PA11_PA12_REMAP 0\b", (PLATFORM / "pins.h").read_text())
    for path in sorted(PLATFORM.glob("*.[ch]")):
        assert not re.search(r"\bSYSCFG\b|BOOSTEN|PA11_RMP|PA12_RMP", code(path)), path.name


def test_no_receiver_is_enabled():
    assert not re.search(r"USART_CR1_RE\b",
                         (PLATFORM / "uart.c").read_text().replace("~USART_CR1_RE", ""))
    for path in sorted(PLATFORM.glob("*.[ch]")):
        assert not re.search(r"USART_CR1_RE\b|USART_CR1_RXNEIE|_RX\b", code(path)), path.name


def core_symbols() -> set[str]:
    """Every function firmware/core/*.h declares."""
    names = set()
    for path in sorted((FIRMWARE / "core").glob("*.h")):
        names |= set(re.findall(r"^[\w ]*?[\w*]\s+\**(wlj_\w+)\s*\(", code(path), re.M))
    return names


def core_symbols_called_in(directory: Path) -> set[str]:
    called = set()
    for path in sorted(directory.glob("*.[ch]")):
        called |= set(re.findall(r"\b(wlj_\w+)\s*\(", code(path)))
    return called & core_symbols()


def test_the_platform_calls_only_init_and_tick_from_the_core():
    """Ruling F-R24: the policy half before the write, the report step after the kick, and
    wlj_init; never wlj_tick (the host's, which formats the whole line inside the tick), and no
    accessor: the UART reads wlj_line_t's buf and len itself."""
    assert {"wlj_init", "wlj_tick", "wlj_tick_policy", "wlj_report_step",
            "wlj_line_len"} <= core_symbols()
    assert core_symbols_called_in(PLATFORM) <= {"wlj_init", "wlj_tick_policy", "wlj_report_step"}


@needs_arm
def test_the_target_still_fits(tmp_path):
    r = make_target(tmp_path)
    assert r.returncode == 0, r.stderr
    text, data, bss = berkeley_size(tmp_path / "target" / "juicer.elf")
    assert text + data <= COUNTER_LOG[0] - FLASH_BASE
    assert data + bss + STACK_BYTES <= SRAM_BYTES


# ---------------------------------------------------------------------------
# Step 2: the pass
# ---------------------------------------------------------------------------

def test_the_pass_kicks_after_the_write_and_before_the_report_and_the_persist():
    """Ruling F-R13b and Task 13's IWDG line: in the pass, the IWDG reload follows the output
    write and comes before anything the UART is told or handed, and before the persist
    (wlj_log_append, Task 15) if it is there."""
    tail = function_body(PLATFORM / "main.c", "after_the_write")
    names = ["wlj_write_out", "wlj_iwdg_kick", "wlj_uart_sent", "wlj_report_step",
             "wlj_uart_send"] + (["wlj_log_append"] if "wlj_log_append(" in tail else [])
    at = [tail.index(f"{n}(") for n in names]
    assert at == sorted(at), dict(zip(names, at))
    loop = function_body(PLATFORM / "main.c", "main")
    loop = loop[loop.index("for (;;)"):]
    at = [loop.index(f"{n}(") for n in ("wlj_read_raw", "wlj_tick_policy", "wlj_wait_for_phase",
                                         "after_the_write")]
    assert at == sorted(at)


def test_start_up_brings_up_each_peripheral_before_its_pin_and_all_before_the_core():
    """The transmitter before PA2 is its output; STEP's counter at 0 before PD2 can clock it
    (Task 4 review 1, H-3); all of it after the IWDG and before wlj_init, which takes
    VREFINT_CAL from adc.c. Task 15: the counter log mounts after STEP's counter starts (H-3:
    "Start the timer before the log mount and the boot identity append"), its identity follows,
    and wlj_init takes the count it read."""
    body = function_body(PLATFORM / "main.c", "main")
    order = ["wlj_iwdg_start", "wlj_uart_init", "wlj_step_init", "wlj_request_init", "wlj_adc_init",
             "wlj_pins_init", "wlj_flash_log_mount", "record_identity", "wlj_init"]
    at = [body.index(f"{n}(") for n in order]
    assert at == sorted(at), dict(zip(order, at))
    assert re.search(r"wlj_init\(&state, last, stored\.revs, vrefint_cal, kept\)", body)
    assert re.search(r"uint16_t vrefint_cal = wlj_adc_init\(\);", body)


def test_the_step_counter_starts_at_zero_and_is_never_written_again():
    """External clock mode 2 on ETR (RM0454 Sec.16.3.3): ECE, rising edges, no filter or
    prescaler, ARR 0xFFFF, UG (CNT = 0) before CEN; CNT is never written, and no other file
    touches TIM3."""
    body = function_body(PLATFORM / "step.c", "wlj_step_init")
    steps = ["TIM3->CR1 = 0u", "GPIOD->MODER", "TIM3->SMCR = TIM_SMCR_ECE;",
             "TIM3->ARR = 0xFFFFu", "TIM3->EGR = TIM_EGR_UG", "TIM3->CR1 = TIM_CR1_CEN"]
    at = [body.index(s) for s in steps]
    assert at == sorted(at)
    for path in sorted(PLATFORM.glob("*.c")):
        src = code(path)
        assert not re.search(r"TIM3->CNT\s*=[^=]", src), path.name
        if path.name != "step.c":
            assert not re.search(r"\bTIM3->", src), path.name


def test_the_request_counter_is_never_written_again_and_no_other_file_touches_it():
    """Step 9u: TIM1 in external clock mode 1 (its harness checks the fields), its count at 0 from UG
    before CEN, and the read takes STEP, then the requests, then the gate."""
    for path in sorted(PLATFORM.glob("*.c")):
        src = code(path)
        assert not re.search(r"TIM1->CNT\s*=[^=]", src), path.name
        if path.name != "request.c":
            assert not re.search(r"\bTIM1->", src), path.name
    body = function_body(PLATFORM / "io.c", "wlj_read_raw")
    at = [body.index(s) for s in ("wlj_step_count()", "wlj_request_count()", "GPIOB->IDR")]
    assert at == sorted(at)


def test_the_adc_keeps_the_cores_format():
    """Task 11 review 1, M-4: 12-bit right-aligned, the oversampler off; nothing in adc.c names
    RES, ALIGN or OVSE, and CFGR1 is written only as 0 or DMAEN, CFGR2 only as CKMODE 01."""
    src = code(PLATFORM / "adc.c")
    assert not re.search(r"ADC_CFGR1_(RES|ALIGN)|ADC_CFGR2_OVS|OVSE", src)
    assert set(re.findall(r"ADC1->CFGR1 = ([^;]+);", src)) == {"0u", "ADC_CFGR1_DMAEN"}
    assert re.findall(r"ADC1->CFGR2 = ([^;]+);", src) == ["ADC_CFGR2_CKMODE_0"]


# DS12991 Rev 6: Table 24, ts_vrefint >= 4 us and tstart_vrefint <= 12 us; Table 56,
# tADCVREG_STUP <= 20 us and fADC <= 35 MHz; Table 57, 12-bit: a 6.7 k source needs the
# 19.5-cycle row at 35 MHz (557 ns, up to 8.2 k).
ADC_CLOCK_HZ = 16e6 / 2                        # CKMODE 01: PCLK / 2
SMP_CYCLES = {0b100: 19.5, 0b101: 39.5, 0b110: 79.5, 0b111: 160.5}


# ---------------------------------------------------------------------------
# The host models
# ---------------------------------------------------------------------------

def compile_platform(out: Path, harness: str, sources: list[str]) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "wlj_build_id.h").write_text(build_id(0, 0))
    exe = out / harness
    subprocess.run([HOST_CC, "-std=c11", "-Wall", "-Wextra", "-Werror", "-DSTM32G030xx",
                    f"-I{out}", f"-I{HARNESS}", f"-I{PLATFORM}", f"-I{FIRMWARE / 'core'}", f"-I{FIRMWARE / 'store'}",
                    "-isystem", str(FIRMWARE / "vendor/cmsis_core/CMSIS/Core/Include"),
                    "-isystem", str(FIRMWARE / "vendor/cmsis_device_g0/Include"),
                    "-o", str(exe), str(HARNESS / f"{harness}.c"),
                    *[str(PLATFORM / s) for s in sources]],
                   check=True, capture_output=True, text=True)
    return exe


@pytest.fixture(scope="module")
def harnesses(tmp_path_factory):
    toolchains.skip_without(HOST_CC is None, "no host cc")
    root = tmp_path_factory.mktemp("platform-t14")
    return {"io": compile_platform(root / "io", "harness_io", ["io.c", "dip.c"]),
            "kept": compile_platform(root / "kept", "harness_kept", ["safe.c"]),
            "step": compile_platform(root / "step", "harness_step", ["step.c"]),
            "request": compile_platform(root / "request", "harness_request", ["request.c"]),
            "uart": compile_platform(root / "uart", "harness_uart", ["uart.c"]),
            "adc": compile_platform(root / "adc", "harness_adc", ["adc.c"])}


def run(exe: Path, *args) -> list[str]:
    r = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.returncode, r.stdout[-400:], r.stderr[-400:])
    return r.stdout.splitlines()


def bit(net: str) -> int:
    return 1 << pin_rows()[net]["pin"]


def read(harnesses, word: int, a: int, b: int) -> dict[str, int]:
    out = run(harnesses["io"], "read", word, a, b)
    fields = dict(line.split() for line in out[:-1])
    m = re.fullmatch(r"HOLDS (\d+) VIOLATIONS (\d+)", out[-1])
    return {k: int(v) for k, v in fields.items()} | {"HOLDS": int(m[1]), "VIOLATIONS": int(m[2])}


@needs_cc
@pytest.mark.parametrize("word", [200, 400, 600, 800, 150, 456, 16328, 0, 65535, 0xA5C3])
def test_the_dip_read_through_the_74hc165_model_gives_the_cores_word(harnesses, word):
    """dip.c's samples, through the cascade's model (the one inverter on PRESET_LOAD, the near
    and far stages), are the word preset_from_samples reads back: 34 holds of 1 us (2 + 16 x
    2), none of the 74HC165's timings broken in the model's clock."""
    r = read(harnesses, word, 0, 0)
    assert preset_from_samples(r["preset_samples"]) == word
    assert (r["HOLDS"], r["VIOLATIONS"]) == (34, 0)


@needs_cc
def test_the_read_passes_each_level_from_its_pin(harnesses):
    """Each level field is its own pin's bit (pins.h), whatever the other pins read; the ADC's
    and STEP's figures pass through untouched."""
    level_pins = {"abd_out": ("A", "ABD_OUT_MCU"), "float_sw": ("A", "FLOAT_RAW"),
                  "bypass": ("A", "AIR_SENSOR_BYPASS"), "gate": ("B", "ARM_GATE_TAP_MCU"),
                  "tube_button": ("B", "TUBE_RESET_N"),
                  "queue_overflow": ("B", "QUEUE_OVERFLOW_MCU")}
    rng = random.Random(14)
    for _ in range(24):
        a, b = rng.getrandbits(16) & ~bit("PRESET_DATA_MCU"), rng.getrandbits(16)
        r = read(harnesses, 0, a, b)
        for field, (port, net) in level_pins.items():
            assert r[field] == int(bool((a if port == "A" else b) & bit(net))), (field, a, b)
        assert (r["vbat_raw"], r["pack_a_raw"], r["pack_b_raw"], r["vrefint_raw"],
                r["step_count"], r["request_count"], r["steps_then_requests"]) == (
                    1111, 2222, 3333, 1500, 0xBEEF, 0xCAFE, 1)


LIMIT, PRESS = 1 << 31, 1 << 30


def kept_run(harnesses, power_up, a, b, later=0):
    out = [line.split() for line in run(harnesses["kept"], int(power_up), f"{a:X}", f"{b:X}", f"{later:X}")]
    assert [o[0] for o in out] == ["BOOT", "KEPT", "FAULT", "ARM"]
    boot, kept, fault, arm = out
    assert arm[1] == "0" and kept[5] == "FLAG" and kept[6] == "0"
    assert int(kept[3], 16) == int(kept[1], 16) == int(kept[4], 16) ^ 0xFFFFFFFF
    return [*map(int, boot[1:])], int(kept[1], 16), [*map(int, fault[1:])]


@needs_cc
@pytest.mark.parametrize("word", [0, LIMIT, PRESS | 81_000, LIMIT | PRESS | 5, 40_000, 0xFFFFFFFF])
def test_a_stop_is_kept_over_a_reset_and_the_cut_is_driven_before_main_goes_on(harnesses, word):
    """Step 9u. The cut is HIGH from the pin's first moment as an output, and the core gets the word. After
    a power-up the same RAM counts for nothing, whatever it holds."""
    cut = int(bool(word & (LIMIT | PRESS)))
    assert kept_run(harnesses, False, word, word ^ 0xFFFFFFFF)[:2] == ([cut, cut], word)
    assert kept_run(harnesses, True, word, word ^ 0xFFFFFFFF)[:2] == ([0, 0], 0)


@needs_cc
def test_random_or_half_written_ram_never_cuts_a_healthy_box(harnesses):
    rng = random.Random(9)
    for _ in range(60):
        a, b = rng.getrandbits(32), rng.getrandbits(32)
        assert kept_run(harnesses, False, a, b)[:2] == ([0, 0], 0)
        assert kept_run(harnesses, True, a, a ^ 0xFFFFFFFF)[:2] == ([0, 0], 0)
    # the reset between the two stores: the new word against the old one's complement
    assert kept_run(harnesses, False, LIMIT | 7, 6 ^ 0xFFFFFFFF)[:2] == ([0, 0], 0)


@needs_cc
@pytest.mark.parametrize("word, level", [(0, 0), (LIMIT, 1), (PRESS | 81_000, 1), (80_999, 0)])
def test_a_fault_handler_does_not_let_the_motor_go(harnesses, word, level):
    """wlj_safe_outputs is also the way out of a HardFault and of every refusal: it never drops a cut."""
    assert kept_run(harnesses, True, 0, 0, later=word)[2] == [level, level]


@needs_cc
@pytest.mark.parametrize("levels", list(itertools.product((0, 1), repeat=4)))
def test_the_write_is_one_store_of_the_four_pins(harnesses, levels):
    out = run(harnesses["io"], "write", *levels)
    assert out[-1] == "STORES 1"
    bsrr = int(re.fullmatch(r"BSRR ([0-9A-F]+)", out[0])[1], 16)
    nets = ("ARM_SW_MCU", "CFG_PULSE_MCU", "QUEUE_OVERFLOW_CLR_N_MCU", "MOTOR_CUT_MCU")
    for net, level in zip(nets, levels):
        # what the pin does: BSx has priority over BRx (RM0454 Rev 6 Sec.6.5.7)
        assert bool(bsrr & bit(net)) == bool(level) and bsrr & (bit(net) | bit(net) << 16), net
    pins = sum(map(bit, nets))
    assert bsrr & ~(pins | pins << 16) == 0          # QUIET_SW_MCU and the rest untouched


@needs_cc
def test_pins_init_sets_every_in_af_and_analog_row_and_leaves_the_outputs_and_swd(harnesses):
    """From the reset values (RM0454 Sec.6.4), wlj_pins_init leaves each port as pins.h says:
    each IN, AF and ANALOG row's mode, pull and AF; every OUT row still analog (safe.c's to
    drive; TP_BENCH_MCU in a release build stays analog); the SWD pair at reset."""
    out = run(harnesses["io"], "init")
    regs = {}
    for line in out:
        m = re.fullmatch(r"([ABD]) MODER (\w+) PUPDR (\w+) AFRL (\w+) AFRH (\w+)", line)
        if m:
            regs[m[1]] = [int(x, 16) for x in m.groups()[1:]]
    assert out[-1] == "OTHER 0"
    reset = {"A": [0xEBFFFFFF, 0x24000000, 0, 0], "B": [0xFFFFFFFF, 0, 0, 0],
             "D": [0xFFFFFFFF, 0, 0, 0]}
    mode_bits = {"IN": 0, "OUT": 1, "AF": 2, "ANALOG": 3}
    pull_bits = {"NONE": 0, "UP": 1, "DOWN": 2}
    expect = {p: list(v) for p, v in reset.items()}
    for net, r in pin_rows().items():
        if r["mode"] == "OUT" or net.startswith("MCU_SW"):
            continue
        e, n = expect[r["port"]], r["pin"]
        e[0] = e[0] & ~(3 << 2 * n) | mode_bits[r["mode"]] << 2 * n
        e[1] = e[1] & ~(3 << 2 * n) | pull_bits[r["pull"]] << 2 * n
        if r["mode"] == "AF":
            k = 2 + n // 8
            e[k] = e[k] & ~(0xF << 4 * (n % 8)) | r["af"] << 4 * (n % 8)
    assert regs == expect


def uart(harnesses, *args) -> dict[str, int]:
    line = run(harnesses["uart"], "run", *args)[0]
    return {k: int(v) for k, v in zip(line.split()[::2], line.split()[1::2])}


@needs_cc
def test_the_uart_is_115200_8n1_tx_only_by_dma(harnesses):
    line = run(harnesses["uart"], "init")[0]
    v = dict(zip(line.split()[::2], line.split()[1::2]))
    cr1 = int(v["CR1"], 16)
    assert cr1 & 0x1 and cr1 & 0x8 and not cr1 & 0x4      # UE, TE, never RE (RM0454 Sec.26.8.1)
    assert cr1 & ~0x9 == 0 and int(v["CR2"], 16) == 0     # 8 bits, no parity, one stop bit
    assert int(v["BRR"]) == 139 and round(16e6 / 139) == 115108
    assert v["DMAMUX1"] == "53" and v["CPAR_IS_TDR"] == "1"   # RM0454 Table 39: USART2_TX
    ccr = int(v["CCR"], 16)
    assert ccr & 0x10 and ccr & 0x80 and not ccr & 0x1     # DIR mem->periph, MINC; enabled later


@needs_cc
@pytest.mark.parametrize("rate, length", [(11, 234), (11, 126), (12, 234), (3, 234), (1, 234),
                                          (11, 216)])
def test_the_uart_sends_every_line_whole_and_never_ahead_of_the_dma(harnesses, rate, length):
    """Ten seconds of passes, a line due every 50: every byte that leaves is its line's, in
    order (none overwritten before it left), `sent` never runs ahead of the bytes the DMA has
    moved, and no DMA register is written mid-block. At the UART's real pace (about 11 bytes a
    millisecond) the longest line, 234 bytes since Step 9u's `,stall,limit,prime` (216 before), is free 48
    passes after its tick, inside the 50 ms spacing (Task 6 review 1); slower, lines wait,
    whole."""
    v = uart(harnesses, 10_000, rate, length, 50)
    assert v["BAD"] == 0 and v["OVERSENT"] == 0 and v["REFUSED"] == 0, v
    # Task 14 review 1, M-4: a barrier between the line's last stores and every enable
    assert v["UNFENCED"] == 0, v
    assert v["BYTES"] >= v["LINES"] * length and v["LINES"] >= 1
    if rate >= 11:
        assert v["LINES"] == 200 and v["MAXPASSES"] <= -(-length // 5) + 1 < 50, v


def adc(harnesses, *args) -> list[str]:
    return [line for line in run(harnesses["adc"], *args) if not line.startswith("now ")]


def taken(lines: list[str]) -> tuple[int, ...]:
    m = re.fullmatch(r"vbat_raw (\d+) pack_a_raw (\d+) pack_b_raw (\d+) vrefint_raw (\d+)",
                     lines[-1])
    return tuple(map(int, m.groups()))


@needs_cc
def test_the_adc_starts_up_in_the_order_rm0454_gives(harnesses):
    """VREFINT_CAL from 0x1FFF 75AA (DS12991 Table 6); PCLK/2; the regulator before the
    calibration; the calibration before ADEN, with no DMA; SMP1 79.5 cycles; VREFEN; ADEN; the
    four channels 0, 1, 7, 13, upward; DMAMUX request 5 (the ADC) into DR; DMAEN; then the
    first ADSTART."""
    log = adc(harnesses, "init")
    assert log[0] == "CAL_READ 1FFF75AA"
    first = ["CFGR2 40000000", "ADVREGEN", "ADCAL", "SMPR 00000006", "CCR 00400000", "ADEN",
             "CHSELR 00002083", "DMAMUX0 5", "DMA_EN 4 CPAR_IS_DR 1 CMAR_IS_BUF 1",
             "CFGR1 00000001",
             "ADSTART"]
    at = [log.index(s) for s in first]
    assert at == sorted(at), dict(zip(first, at))
    assert int("2083", 16) == (1 << 0) | (1 << 1) | (1 << 7) | (1 << 13)
    assert "CAL 1655" in log and "GPIO" not in log and "USART" not in log


@needs_cc
def test_the_sampling_time_meets_vrefint_and_the_dividers_source(harnesses):
    """SMPR as start-up writes it: SMP1 for every channel, and its time at PCLK/2 at least
    ts_vrefint and Table 57's row; the regulator and VREFINT waits at least a whole ms."""
    log = adc(harnesses, "init")
    smpr = int(next(line for line in log if line.startswith("SMPR "))[5:], 16)
    assert smpr & ~0x7 == 0                    # SMPSEL all 0: every channel SMP1; SMP2 unused
    t_sample = SMP_CYCLES[smpr & 0x7] / ADC_CLOCK_HZ
    assert t_sample >= 4e-6                    # ts_vrefint
    assert t_sample >= 19.5 / 35e6             # Table 57's row for up to 8.2 k
    assert ADC_CLOCK_HZ <= 35e6
    assert 4 * (SMP_CYCLES[smpr & 0x7] + 12.5) / ADC_CLOCK_HZ < 100e-6   # a sequence, ~46 us
    settle = int(re.search(r"#define WLJ_ADC_SETTLE_MS (\d+)u",
                           (PLATFORM / "adc.c").read_text())[1])
    assert settle - 1 >= 1                     # wait_ms(n) waits > n - 1 whole ms: past 20 us


@needs_cc
def test_an_adc_that_never_calibrates_stays_off_and_reads_nothing(harnesses):
    log = adc(harnesses, "init", "stuck")
    assert "ADEN" not in log and "ADSTART" not in log
    assert taken(log) == (0, 0, 0, 0)


V = (1001, 2002, 3003, 1504)          # the sequence complete before the first take
W = (1101, 2102, 3103, 1604)          # the one the first take started, if it started one
X = (1201, 2202, 3203, 1704)          # the one the second take started
Z = (0, 0, 0, 0)


def takes(log: list[str]) -> list[list[str]]:
    starts = [i for i, line in enumerate(log) if line.startswith("TAKE ")]
    return [log[i:j] for i, j in zip(starts, starts[1:] + [len(log)])]


@needs_cc
@pytest.mark.parametrize("case, expected", [
    ("fresh", (V, W, X)),
    ("ovr", (Z, W, X)), ("noeos", (Z, W, X)), ("partial", (Z, W, X)),
    ("busy", (Z, Z, X)),
    ("eosbusy", (V, Z, X)),
])
def test_only_a_fresh_whole_sequence_reaches_the_core_and_only_once(harnesses, case, expected):
    """Task 5 review 1, H-1 / re-review 1, N-2: EOS seen, no OVR, all four moved, or every
    figure is 0 (vrefint_raw 0 is no reading). A complete sequence restarts the next at once (one
    pass old); a running one is stopped, not restarted, that pass, and the next pass restarts it
    with the DMA's block realigned (4 halfwords from the buffer's start). Task 14 review 1, M-2:
    a sequence is passed at most once, even one whose EOS was seen while ADSTART still read 1
    (eosbusy): the pass after passes zeros, not the same buffer again."""
    passes = takes(adc(harnesses, "take", case))
    assert [taken(p) for p in passes] == list(expected)
    for p, previous_stopped in zip(passes, [False] + ["ADSTP" in q for q in passes]):
        restarted = "ADSTART" in p and "DMA_EN 4 CPAR_IS_DR 1 CMAR_IS_BUF 1" in p
        stopped = "ADSTP" in p and "ADSTART" not in p and not any(
            line.startswith("DMA_EN") for line in p)
        assert restarted != stopped, p
        if previous_stopped:
            assert restarted, p
    assert "ADSTP" in passes[0] if case in ("busy", "eosbusy") else "ADSTART" in passes[0]


@needs_cc
@pytest.mark.parametrize("level", [0, 1])
def test_connecting_pd2_counts_no_phantom_step(harnesses, level):
    """Task 14 review 1, M-3: PD2 is TIM3_ETR before UG zeroes CNT and CEN starts the count, so a
    STEP_TAP held HIGH through start-up is no edge (an analog pin reads 0 to ETR, RM0454 Sec.6.3.12;
    switched to AF1 with the counter running, it would be one), and wlj_pins_init's later write of
    the same AF is none either; every edge after that counts."""
    out = run(harnesses["step"], level, 0)
    assert out == ["PD2_AF", "ECE", "UG", "CEN", "CNT 0 OTHER 0"], out
    assert run(harnesses["step"], level, 7)[-1] == "CNT 7 OTHER 0"


@needs_cc
@pytest.mark.parametrize("level", [0, 1])
def test_tim1_counts_requests_with_no_phantom_and_wraps(harnesses, level):
    """Step 9u: every field of external clock mode 1 in place before CEN, a tap held HIGH through
    start-up is no request, each later edge is one, and 65 536 bring the count round."""
    out = run(harnesses["request"], level, 0)
    assert out == ["PULL", "AF", "MODE1", "UG", "CEN", "CNT 0 FAULTS 0"], out
    assert run(harnesses["request"], level, 7)[-1] == "CNT 7 FAULTS 0"
    assert run(harnesses["request"], level, 65_536 + 3)[-1] == "CNT 3 FAULTS 0"


# ---------------------------------------------------------------------------
# The image
# ---------------------------------------------------------------------------

def vector_table(elf: Path, tmp_path: Path) -> list[int]:
    sec = next(s for s in sections(elf) if s["name"] == ".isr_vector")
    raw = tmp_path / "vectors.bin"
    tool("objcopy", "-O", "binary", "-j", ".isr_vector", elf, raw)
    data = raw.read_bytes()[:sec["size"]]
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]


@pytest.fixture(scope="module")
def release_elf(tmp_path_factory):
    toolchains.skip_without(ARM_GCC is None, "no arm-none-eabi-gcc")
    build = tmp_path_factory.mktemp("t14-release")
    r = make_target(build)
    assert r.returncode == 0, r.stderr
    return build / "target" / "juicer.elf"


@needs_arm
def test_no_exception_or_interrupt_reaches_the_vendored_default_handler(release_elf, tmp_path):
    """Task 13 review 1, M-1: every vector but the stack pointer and the reset is a handler that
    puts the outputs safe and resets (fault.c), and none is Default_Handler's spin."""
    table = symbols(release_elf)
    # Nothing references the vendored spin, so the linker drops it (--gc-sections).
    assert "Default_Handler" not in table
    handlers = {table[n][0] for n in ("HardFault_Handler", "NMI_Handler",
                                      "wlj_unexpected_exception")}
    vectors = vector_table(release_elf, tmp_path)
    used = [v & ~1 for v in vectors[2:] if v]
    # NMI, HardFault, SVC, PendSV, SysTick and the 23 IRQ names the vendored startup lists (the
    # other slots are reserved, 0)
    assert len(used) == 5 + 23 and set(used) <= handlers
    body = function_body(PLATFORM / "fault.c", "wlj_unexpected_exception")
    assert body.index("wlj_safe_outputs()") < body.index("NVIC_SystemReset()")


@needs_arm
def test_a_release_build_never_drives_pd0_and_a_debug_build_toggles_it(release_elf, tmp_path):
    """TP_BENCH_MCU: a release image holds no wlj_bench_toggle and safe.c never names
    GPIOD (PD0 stays analog); a WLJ_DEBUG image drives it LOW at start-up and toggles it at the
    gate's sample (in the read) and at the kick."""
    assert "wlj_bench_toggle" not in symbols(release_elf)     # never called: dropped
    gpiod = 0x5000_0C00                        # RM0454 Rev 5 Table 6: GPIOD on the IOPORT
    assert gpiod not in literal_words(release_elf, "wlj_safe_outputs")
    r = make_target(tmp_path, WLJ_DEBUG="1")
    assert r.returncode == 0, r.stderr
    debug = tmp_path / "target" / "juicer.elf"
    assert gpiod in literal_words(debug, "wlj_safe_outputs")
    assert gpiod in literal_words(debug, "wlj_bench_toggle")
    read_body = function_body(PLATFORM / "io.c", "wlj_read_raw")
    assert read_body.index("GPIOB->IDR") < read_body.index("wlj_bench_toggle()")
    tail = function_body(PLATFORM / "main.c", "after_the_write")
    assert tail.index("wlj_iwdg_kick()") < tail.index("wlj_bench_toggle()")


def test_the_dip_holds_are_the_loop_bounds_and_each_is_at_least_1_us():
    """The DIP's holds are counted loops in wcet.py's bound: their turns and the 16 rounds are
    the LOOP_BOUNDS entries; 17 cycles at HSI16's fastest over 0-85 C (+1.55 %, clock.c) are at
    least 1 us."""
    src = (PLATFORM / "dip.c").read_text()
    turns = int(re.search(r"#define WLJ_DIP_HOLD_TURNS (\d+)u", src)[1])
    samples = int(re.search(r"#define WLJ_DIP_SAMPLES (\d+)u", src)[1])
    bounds = [b for b, _ in load_wcet().LOOP_BOUNDS["wlj_dip_shift_in"]]
    assert bounds == [turns - 1, turns - 1, samples - 1, turns - 1, turns - 1]
    cycles = turns * 1 + (turns - 1) * 2 + 1          # SUBS each turn; BNE taken but the last
    assert cycles == 17 and cycles / (16e6 * 1.0155) >= 1e-6
    assert samples == 16


@needs_arm
def test_debug_builds_measure_both_sides_of_the_write_phase(release_elf, tmp_path):
    """Ruling F-R26 / Task 14 review 1, I-1: a WLJ_DEBUG image keeps, in wlj_pass_stats, the
    longest time to the phase wait (max_ready_us: after the read and the policy half, before the
    wait) and to the end of the tail (max_tail_end_us: after the report and the UART's hand-off),
    for main-plan Task 16's bench row; a release image measures nothing (the static bound is its
    guarantee) and its pass is unchanged."""
    loop = function_body(PLATFORM / "main.c", "main")
    loop = loop[loop.index("for (;;)"):]
    at = [loop.index(s) for s in ("wlj_tick_policy(", "wlj_pass_stats.max_ready_us",
                                  "wlj_wait_for_phase(")]
    assert at == sorted(at)
    tail = function_body(PLATFORM / "main.c", "after_the_write")
    assert tail.index("wlj_uart_send(") < tail.index("wlj_pass_stats.max_tail_end_us")
    assert re.search(r"#if WLJ_DEBUG\s+\(void\)wlj_note_us_into\(&wlj_pass_stats\.max_tail_end_us",
                     tail)
    assert "wlj_note_us_into" not in symbols(release_elf)
    r = make_target(tmp_path, WLJ_DEBUG="1")
    assert r.returncode == 0, r.stderr
    debug = tmp_path / "target" / "juicer.elf"
    out = tool("objdump", "-d", "--no-show-raw-insn", debug)
    assert len(re.findall(r"\bbl\s+[0-9a-f]+ <wlj_note_us_into>", out)) == 2
    stats = symbols(debug)["wlj_pass_stats"]
    assert stats[1] == 9 * 4               # the seven counters and the two maxima, uint32_t
