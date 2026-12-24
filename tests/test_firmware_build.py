# tests/test_firmware_build.py
"""The STM32G030 image builds, fits, and keeps its promises (plan 2026-11-07 Task 13).

`make -C firmware target` links firmware/core with firmware/platform/g030 and the vendored
CMSIS into build/target/juicer.elf. These tests build it once per process into a temporary
directory (BUILD=...), so parallel workers never share a build, and read the result with the
toolchain's own binutils. Those that need arm-none-eabi-gcc skip without it, or fail under
WLJ_REQUIRE_TOOLCHAINS=1 (tests/toolchains.py); the rest (the vendored files' manifest, the
budgets' arithmetic, the sources' order) do not.

THE IMAGE FLASH.PY IS ABOUT TO FLASH (final whole-branch review, I-1; ruling F-R36). With
WLJ_FIRMWARE_BUILD=<dir> in the environment, the tests read the image already built there
(<dir>/target/juicer.elf, make's output in <dir>/target/make-output.txt) instead of building
their own: firmware/tools/flash.py sets it to its own build directory, with
WLJ_REQUIRE_TOOLCHAINS=1, after it builds and before any OpenOCD session, and refuses to flash on
any failure or skip. The tests that build variants of their own (a debug image, a named version)
still build them, to compare with it. A bench image (WLJ_DEBUG=1) is not the release image the
static timing proofs describe (firmware/tools/wcet.py refuses its hang hook), so the tests marked
`release_image` fail on one; flash.py --debug deselects them (-m "not release_image").

What no test here can show is on the board: the parent spec's Sec.12 rows for Task 13 (the
watchdog, gate-sample-to-kick and kick-to-kick, the deliberate hang, late ticks, CFG_PULSE's
edges) measure it.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests import toolchains
from tests.ccore import FIRMWARE
from tests.test_c_core_pure import LIBGCC_INTEGER_HELPERS
from tests import test_supervisor_abandon as abandon
from wl_xreward.supervisor import (
    CONFIG_FIELD_GAP_MS,
    CONFIG_LEAD_MARGIN_MS,
    CONFIG_LEAD_MS,
    MAX_T_FAULT_MS,
    TICK_GAP_BOUND_MS,
)
from wl_xreward.witness import CONFIG_PULSE_TOLERANCE_MS

ARM_GCC = toolchains.ARM_GCC
NO_ARM_GCC = ("arm-none-eabi-gcc not found: it is wl.yaml's third_party arm-none-eabi-gcc "
              "(where: dws), the target compiler, with its binutils")
# Skips without the toolchain; fails instead under WLJ_REQUIRE_TOOLCHAINS=1 (tests/toolchains.py),
# which flash.py sets when it runs this module against the image it is about to flash.
needs_arm = toolchains.needs(ARM_GCC is None, NO_ARM_GCC)

PLATFORM = FIRMWARE / "platform" / "g030"
VENDOR = FIRMWARE / "vendor"

FLASH_BASE = 0x0800_0000
COUNTER_LOG = (0x0800_F000, 0x0801_0000)     # the last two 2 KB pages (RM0454 Rev 5 Table 8)
SRAM_BYTES = 8 * 1024
STACK_BYTES = 1024
FW_ID_ADDR = 0x0800_00C0
FW_ID_BYTES = len("WLJFW1:") + 32 + 1


HANDED_OFF = "WLJ_FIRMWARE_BUILD"
MAKE_OUTPUT = "make-output.txt"          # in <build>/target: flash.py writes make's output there
release_image = pytest.mark.release_image


def handed_off_build() -> Path | None:
    """flash.py's build directory, when it runs these tests on the image it is about to flash."""
    value = os.environ.get(HANDED_OFF)
    return Path(value) if value else None


def build_header(elf: Path) -> dict[str, str]:
    """The #defines of the image's own wlj_build_id.h (the Makefile copies it beside the ELF)."""
    text = (elf.parent / "wlj_build_id.h").read_text()
    return {m[1]: m[2] for m in re.finditer(r"#define (\w+) (.+)", text)}


def image_variables(elf: Path) -> dict[str, str]:
    """The make variables that rebuild `elf`: none for this module's own build (the Makefile's
    defaults), the handed-off image's version and generation for flash.py's."""
    if handed_off_build() is None:
        return {}
    header = build_header(elf)
    return {"WLJ_FW_VERSION": header["WLJ_FW_VERSION"].strip('"'),
            "WLJ_BUILD_GENERATION": header["WLJ_BUILD_GENERATION"].rstrip("u")}


def make_target(build: Path, **variables: str) -> subprocess.CompletedProcess:
    """`make -C firmware target` into `build`, with the version and the generation left to
    the Makefile's defaults unless named."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("WLJ_FW_VERSION", "WLJ_BUILD_GENERATION", "MAKEFLAGS")}
    args = [f"{k}={v}" for k, v in variables.items()]
    return subprocess.run(["make", "-C", str(FIRMWARE), "target", f"BUILD={build}", *args],
                          env=env, capture_output=True, text=True)


@pytest.fixture(scope="module")
def image(tmp_path_factory):
    handed = handed_off_build()
    if handed is not None:
        target = handed / "target"
        output = target / MAKE_OUTPUT
        assert output.exists(), f"{HANDED_OFF}={handed}: no {MAKE_OUTPUT}, so not flash.py's build"
        return (subprocess.CompletedProcess(["make"], 0, output.read_text(), ""),
                target / "juicer.elf")
    build = tmp_path_factory.mktemp("fw-build")
    result = make_target(build)
    return result, build / "target" / "juicer.elf"


@pytest.fixture(autouse=True)
def _release_image_only(request):
    """A test marked release_image fails, never skips, on a bench image: flash.py --debug
    deselects those tests rather than letting them pass on a skip."""
    if request.node.get_closest_marker("release_image") and handed_off_build() is not None:
        header = build_header(handed_off_build() / "target" / "juicer.elf")
        assert header.get("WLJ_DEBUG") == "0", (
            f"{request.node.name} states a property of the release image, and the image handed "
            f"to it is a bench image (WLJ_DEBUG={header.get('WLJ_DEBUG')}): deselect it with "
            "-m 'not release_image'")


@pytest.fixture(scope="module")
def elf(image):
    result, path = image
    assert result.returncode == 0, result.stdout + result.stderr
    return path


def tool(name: str, *args) -> str:
    return subprocess.run([f"arm-none-eabi-{name}", *map(str, args)], capture_output=True,
                          text=True, check=True).stdout


def sections(elf: Path) -> list[dict]:
    """objdump -h: name, size, VMA, LMA and flags of every section."""
    out = tool("objdump", "-h", elf).splitlines()
    found = []
    for i, line in enumerate(out):
        m = re.match(r"\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m:
            found.append({"name": m[1], "size": int(m[2], 16), "vma": int(m[3], 16),
                          "lma": int(m[4], 16),
                          "flags": {f.strip() for f in out[i + 1].split(",")}})
    return found


def load_sections(elf: Path) -> list[dict]:
    return [s for s in sections(elf) if "LOAD" in s["flags"] or "ALLOC" in s["flags"]]


def symbols(elf: Path) -> dict[str, tuple[int, int, str]]:
    """nm -S: name -> (address, size, type)."""
    table = {}
    for line in tool("nm", "-S", elf).splitlines():
        parts = line.split()
        if len(parts) == 4:
            table[parts[3]] = (int(parts[0], 16), int(parts[1], 16), parts[2])
        elif len(parts) == 3:
            table[parts[2]] = (int(parts[0], 16), 0, parts[1])
    return table


def read_symbol(elf: Path, name: str, tmp_path: Path) -> bytes:
    addr, size, _ = symbols(elf)[name]
    sec = next(s for s in load_sections(elf) if s["vma"] <= addr < s["vma"] + s["size"])
    raw = tmp_path / "section.bin"
    tool("objcopy", "-O", "binary", "-j", sec["name"], elf, raw)
    data = raw.read_bytes()
    return data[addr - sec["vma"]:addr - sec["vma"] + size]


def literal_words(elf: Path, function: str) -> set[int]:
    """The 32-bit words of `function`'s literal pool, from its disassembly."""
    out = tool("objdump", "-d", elf)
    body = out[out.index(f"<{function}>:"):]
    body = body[:body.index("\n\n")]
    return {int(w, 16) for w in re.findall(r"\.word\s+0x([0-9a-f]+)", body)}


def image_bytes(elf: Path, tmp_path: Path, name: str) -> bytes:
    raw = tmp_path / f"{name}.bin"
    tool("objcopy", "-O", "binary", elf, raw)
    return raw.read_bytes()


def berkeley_size(elf: Path) -> tuple[int, int, int]:
    text, data, bss = tool("size", elf).splitlines()[1].split()[:3]
    return int(text), int(data), int(bss)


def overlaps(lo: int, hi: int, region: tuple[int, int]) -> bool:
    return lo < region[1] and region[0] < hi


def code(path: Path) -> str:
    """A C source without its comments."""
    text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def function_body(path: Path, name: str) -> str:
    src = code(path)
    m = re.search(rf"\b{name}\s*\([^)]*\)\s*\{{", src)
    assert m, f"{name} not found in {path.name}"
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.end():i - 1]


def calls_in_order(body: str, names) -> list[int]:
    return [body.index(f"{n}(") for n in names]


# ---------------------------------------------------------------------------
# The image (Step 2's tests)
# ---------------------------------------------------------------------------

@needs_arm
def test_the_target_image_builds_with_no_warnings(image):
    result, path = image
    out = result.stdout + result.stderr
    assert result.returncode == 0, out
    assert "warning" not in out.lower(), out
    assert path.exists()


@needs_arm
def test_the_image_fits_below_the_counter_log_and_in_sram_with_a_1k_stack(elf):
    text, data, bss = berkeley_size(elf)
    assert text + data <= COUNTER_LOG[0] - FLASH_BASE, (text, data)
    assert data + bss + STACK_BYTES <= SRAM_BYTES, (data, bss)


@needs_arm
def test_no_loadable_section_touches_the_counter_log(elf):
    found = load_sections(elf)
    assert {".isr_vector", ".fw_id", ".text"} <= {s["name"] for s in found}
    for s in found:
        if "LOAD" in s["flags"]:
            assert not overlaps(s["lma"], s["lma"] + s["size"], COUNTER_LOG), s
        assert not overlaps(s["vma"], s["vma"] + s["size"], COUNTER_LOG), s


@needs_arm
def test_the_counter_log_symbols_name_the_last_two_pages(elf):
    table = symbols(elf)
    assert table["__counter_log_start"][0] == COUNTER_LOG[0]
    assert table["__counter_log_end"][0] == COUNTER_LOG[1]


@needs_arm
def test_the_version_is_embedded_at_its_symbol(elf, tmp_path):
    addr, size, _ = symbols(elf)["wlj_fw_id"]
    assert (addr, size) == (FW_ID_ADDR, FW_ID_BYTES)
    assert next(s for s in sections(elf) if s["name"] == ".fw_id")["vma"] == FW_ID_ADDR
    fw_id = read_symbol(elf, "wlj_fw_id", tmp_path)
    text = fw_id.rstrip(b"\0")
    if handed_off_build() is not None:
        # flash.py's image: the version its plan named, which check_image held the header to
        version = build_header(elf)["WLJ_FW_VERSION"].strip('"')
        assert text == f"WLJFW1:{version}".encode(), fw_id
        assert re.fullmatch(rb"WLJFW1:[0-9A-Za-z.+_-]{1,32}", text), fw_id
        return
    # Task 16's dev form, .dirty when a tracked file differs from HEAD (review 1, M-6)
    head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=FIRMWARE,
                          capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=FIRMWARE).returncode
    assert text == f"WLJFW1:0.0.0-dev+{head}{'.dirty' if dirty else ''}".encode(), fw_id
    assert b"\0" not in text and re.fullmatch(rb"WLJFW1:[0-9A-Za-z.+_-]{1,32}", text), fw_id


@needs_arm
def test_a_named_version_and_generation_reach_the_build(tmp_path):
    r = make_target(tmp_path, WLJ_FW_VERSION="1.2.3+g0123abc", WLJ_BUILD_GENERATION="5")
    assert r.returncode == 0, r.stdout + r.stderr
    elf = tmp_path / "target" / "juicer.elf"
    assert read_symbol(elf, "wlj_fw_id", tmp_path).rstrip(b"\0") == b"WLJFW1:1.2.3+g0123abc"
    header = (tmp_path / "target" / "wlj_build_id.h").read_text()
    assert '#define WLJ_FW_VERSION "1.2.3+g0123abc"' in header
    assert "#define WLJ_BUILD_GENERATION 5u" in header
    assert "WLJ_POLICY_GENERATION_RELEASE" not in header


@needs_arm
@pytest.mark.parametrize("variables", [
    {"WLJ_BUILD_GENERATION": "8"}, {"WLJ_BUILD_GENERATION": "-1"},
    {"WLJ_BUILD_GENERATION": "1u"}, {"WLJ_BUILD_GENERATION": ""},
    {"WLJ_FW_VERSION": "x" * 33}, {"WLJ_FW_VERSION": "1.0 beta"}, {"WLJ_FW_VERSION": ""},
])
def test_the_target_refuses_a_version_or_generation_the_frame_or_line_cannot_carry(
        tmp_path, variables):
    """`target` depends on check-fw (Task 11 review 1, M-2), and the generation must be one of
    0-7, the frame's generation field."""
    r = make_target(tmp_path, **variables)
    assert r.returncode != 0
    assert not (tmp_path / "target" / "juicer.elf").exists()


def test_neither_generation_can_set_the_other():
    """WLJ_BUILD_GENERATION (what a build announces) and WLJ_POLICY_GENERATION_RELEASE (the
    release's, in the core) are named apart (Task 12 review 1, M-4): the build never names the
    release's, and the core never names the build's."""
    makefile = "\n".join(line for line in (FIRMWARE / "Makefile").read_text().splitlines()
                         if not line.lstrip().startswith("#"))
    assert "WLJ_POLICY_GENERATION_RELEASE" not in makefile
    assert "WLJ_BUILD_GENERATION" in makefile
    for path in sorted((FIRMWARE / "core").glob("*.[ch]")):
        assert "WLJ_BUILD_GENERATION" not in code(path), path.name


# libgcc's internal routines behind the named helpers, as the Arm GNU Toolchain's libgcc
# builds them: __aeabi_uidiv is __udivsi3 (with its local label .udivsi3_skip_div0_test),
# __aeabi_lmul is __muldi3, __aeabi_uldivmod calls __udivmoddi4, which counts leading zeros
# with __clzdi2/__clzsi2; and the weak divide-by-zero hooks they call. All integer.
LIBGCC_INTERNALS = frozenset({
    "__udivsi3", "__divsi3", "__udivmoddi4", "__divmoddi4", "__muldi3", "__clzsi2",
    "__clzdi2", "__aeabi_idiv0", "__aeabi_ldiv0", ".udivsi3_skip_div0_test",
    ".divsi3_skip_div0_test",
})


@needs_arm
def test_the_image_links_nothing_from_libgcc_but_integer_helpers(elf, image):
    """No libc (the link is -nostdlib), no soft float and no memcpy/memset: every function in
    the image is either one this repository's or the vendored objects define, or one of
    libgcc's integer helpers (tests/test_c_core_pure.py's allow-list) and their internals."""
    _, path = image
    objects = sorted(path.parent.rglob("*.o"))
    own = set()
    for line in tool("nm", "-P", "--defined-only", *objects).splitlines():
        if line.strip() and not line.rstrip().endswith(":"):
            own.add(line.split()[0])
    linked = {name for name, (_, _, kind) in symbols(elf).items() if kind in "TtWw"}
    from_libraries = linked - own
    assert from_libraries <= LIBGCC_INTEGER_HELPERS | LIBGCC_INTERNALS, sorted(from_libraries)


# ---------------------------------------------------------------------------
# The vendored CMSIS
# ---------------------------------------------------------------------------

def manifest() -> dict[str, str]:
    entries = {}
    for line in (VENDOR / "MANIFEST.sha256").read_text().splitlines():
        digest, name = line.split(None, 1)
        entries[name.strip().removeprefix("./")] = digest
    return entries


def sha256_all(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "MANIFEST.sha256"}


def test_vendored_files_match_their_manifest():
    assert sha256_all(VENDOR) == manifest()


def test_the_vendored_tree_carries_its_licences_and_provenance():
    readme = (VENDOR / "README.md").read_text()
    for needed in ("https://github.com/ARM-software/CMSIS_5", "5.9.0",
                   "2b7495b8535bdcb306dac29b9ded4cfb679d7e5c",
                   "https://github.com/STMicroelectronics/cmsis-device-g0", "v1.4.5",
                   "f576c24e123edf3332988ecd49512c0f35f85186", "Apache-2.0"):
        assert needed in readme, needed
    for licence in (VENDOR / "cmsis_core" / "LICENSE.txt",
                    VENDOR / "cmsis_device_g0" / "LICENSE.md"):
        assert "Apache License" in licence.read_text() and "Version 2.0" in licence.read_text()


# ---------------------------------------------------------------------------
# Start-up, the pass, the fault path, the watchdog
# ---------------------------------------------------------------------------

def test_start_up_puts_the_outputs_safe_first_then_clock_time_base_and_iwdg():
    body = function_body(PLATFORM / "main.c", "main")
    order = calls_in_order(body, ("wlj_safe_outputs", "wlj_clock_init", "wlj_time_init",
                                  "wlj_kept_at_reset", "wlj_iwdg_start", "wlj_init", "wlj_tick_policy",
                                  "wlj_keep"))
    assert order == sorted(order), order
    assert body.lstrip().startswith("wlj_safe_outputs();")


def test_the_pass_ticks_once_a_new_millisecond_and_kicks_after_the_write():
    """wlj_tick_policy's precondition (now_ms advances between calls, Task 12 review 1, M-2),
    and the pass order read, tick (the policy half), write, kick, report (the report step), as
    ruling F-R13b and F-R24 give it: the wait for a new millisecond comes before the read, the
    kick straight after the write, and the report step after the kick."""
    body = function_body(PLATFORM / "main.c", "main")
    loop = body[body.index("for (;;)"):]
    order = calls_in_order(loop, ("wlj_now_ms", "wlj_read_raw", "wlj_tick_policy", "wlj_keep",
                                  "wlj_wait_for_phase", "after_the_write"))
    assert order == sorted(order), order
    assert re.search(r"do\s*\{\s*now\s*=\s*wlj_now_ms\(\);\s*\}\s*while\s*\(now\s*==\s*last\)",
                     loop)
    assert loop.count("wlj_tick_policy(") == 1 and loop.count("after_the_write(") == 1
    assert "wlj_tick(" not in code(PLATFORM / "main.c")
    tail = function_body(PLATFORM / "main.c", "after_the_write")
    # Task 13 review 1, M-4: the kick before the UART is told or handed anything; M-3: the
    # interrupts, masked since the last phase poll, unmasked only after the write.
    order = calls_in_order(tail, ("wlj_write_out", "__enable_irq", "wlj_iwdg_kick",
                                  "wlj_uart_sent", "wlj_report_step", "wlj_uart_send"))
    assert order == sorted(order), order
    assert tail.count("wlj_iwdg_kick(") == 1 and tail.count("wlj_report_step(") == 1
    assert tail.count("wlj_uart_send(") == 1 and tail.count("wlj_write_out(") == 1


def test_the_persist_follows_the_kick_and_runs_only_when_the_tick_asks():
    """Task 15: the pass order read, tick, write, kick, report, persist. The one wlj_log_append
    in the loop comes after after_the_write (so after its kick and its report step), under
    `if (out.persist)`, and after_the_write appends nothing; nothing in the loop erases. At boot
    the IWDG is kicked before the mount, after it, and after each identity append."""
    main_c = code(PLATFORM / "main.c")
    body = function_body(PLATFORM / "main.c", "main")
    loop = body[body.index("for (;;)"):]
    order = calls_in_order(loop, ("wlj_read_raw", "wlj_tick_policy", "after_the_write",
                                  "wlj_log_append"))
    assert order == sorted(order), order
    assert loop.count("wlj_log_append(") == 1
    assert re.search(r"if \(out\.persist\) \{\s*log_unsaved =\s*wlj_log_append\(&counter_log, "
                     r"WLJ_LOG_TYPE_REVS, out\.persist_revs\) != WLJ_LOG_OK;\s*\}", loop), loop
    tail = function_body(PLATFORM / "main.c", "after_the_write")
    assert "wlj_log_" not in tail and "wlj_flash_" not in tail
    assert "wlj_flash_erase_page" not in main_c and "wlj_flash_program64" not in main_c
    boot = body[:body.index("for (;;)")]
    boot_calls = re.findall(r"\b(wlj_iwdg_kick|wlj_flash_log_mount|record_identity|wlj_init)\(",
                            boot)
    assert boot_calls == ["wlj_iwdg_kick", "wlj_flash_log_mount", "wlj_iwdg_kick",
                          "record_identity", "wlj_init"], boot_calls
    identity = function_body(PLATFORM / "main.c", "record_identity")
    assert re.findall(r"wlj_log_append|wlj_iwdg_kick", identity) == [
        "wlj_log_append", "wlj_iwdg_kick", "wlj_log_append", "wlj_iwdg_kick"]


@pytest.mark.parametrize("handler", ["HardFault_Handler", "NMI_Handler"])
def test_a_fault_puts_the_outputs_safe_then_resets(handler):
    body = function_body(PLATFORM / "fault.c", handler)
    order = calls_in_order(body, ("wlj_safe_outputs", "NVIC_SystemReset"))
    assert order == sorted(order)


def test_the_safe_outputs_drive_every_up_shifted_output_low_but_a_kept_cut():
    """MOTOR_CUT_MCU goes to what the kept word asks (Step 9u; tests/platform_host/harness_kept.c runs it).
    ARM_SW_MCU, CFG_PULSE_MCU (net HIGH), QUIET_SW_MCU, the overflow clear, PRESET_CLK and
    PRESET_LOAD, all 0, on the pads hardware/gen/gen_juicer_sensors.py's _MCU_PIN_MAP gives."""
    header = (PLATFORM / "safe.h").read_text()
    expected = {"WLJ_PB_ARM_SW_MCU": 0, "WLJ_PB_QUIET_SW_MCU": 1,
                "WLJ_PB_QUEUE_OVERFLOW_CLR_N_MCU": 2, "WLJ_PB_CFG_PULSE_MCU": 12,
                "WLJ_PB_MOTOR_CUT_MCU": 5,
                "WLJ_PA_PRESET_CLK_MCU": 11, "WLJ_PA_PRESET_LOAD_MCU": 12}
    for name, bit in expected.items():
        assert re.search(rf"#define {name} \(1u << {bit}\)", header), name
    body = function_body(PLATFORM / "safe.c", "wlj_safe_outputs")
    for name in expected:
        assert name in body, name
    assert "drive(GPIOB, WLJ_PB_MOTOR_CUT_MCU, wlj_kept_cut())" in body and body.count(" drive(") == 1
    # the data before output mode, so no pin drives the wrong level on the way
    drive = function_body(PLATFORM / "safe.c", "drive")
    assert drive.index("->BSRR") < drive.index("->MODER")
    assert "drive(port, pins, false)" in function_body(PLATFORM / "safe.c", "drive_low")
    pin_map = (Path(FIRMWARE).parent / "hardware/gen/gen_juicer_sensors.py").read_text()
    for pad, net, port_pin in (("19", "ARM_SW_MCU", "PB0"), ("20", "QUIET_SW_MCU", "PB1"),
                               ("21", "QUEUE_OVERFLOW_CLR_N_MCU", "PB2"),
                               ("44", "MOTOR_CUT_MCU", "PB5"),
                               ("24", "CFG_PULSE_MCU", "PB12"), ("33", "PRESET_CLK_MCU", "PA11"),
                               ("34", "PRESET_LOAD_MCU", "PA12")):
        assert re.search(rf'"{pad}": "{net}",\s*# {port_pin}\b', pin_map), (pad, net)


def iwdg_define(name: str) -> int:
    m = re.search(rf"#define {name} (\d+)u", (PLATFORM / "iwdg.c").read_text())
    assert m, name
    return int(m[1])


def test_iwdg_c_programs_the_reload_the_budget_holds():
    """iwdg.c's PR and RL are the ones tests/test_supervisor_abandon.py's F-R13b arithmetic
    holds (rule 1: 74.71 ms at RL 66, ruling R-L104, under the PURGE residual's 76.3 ms floor;
    77.97 ms at RL 69 before it; rule 2: the hand budget's 45.625 ms pass, which covers the
    image's 43.65 ms, inside 63.03 ms)."""
    assert (iwdg_define("WLJ_IWDG_PR"), iwdg_define("WLJ_IWDG_RL")) == (abandon.IWDG_PR,
                                                                        abandon.IWDG_RL)
    assert iwdg_define("WLJ_IWDG_UPDATE_BOUND_MS") == 50
    slow, fast = min(abandon.LSI_KHZ), max(abandon.LSI_KHZ)
    assert (abandon.sample_to_kick_ms() + abandon.iwdg_timeout_ms(slow) + 1 / slow
            < abandon.PURGE_RESIDUAL_FLOOR_MS < TICK_GAP_BOUND_MS)
    assert sum(abandon.PASS_STEP_MAX_MS.values()) < abandon.iwdg_timeout_ms(fast) - 1 / fast
    # The reset values (RM0454 Rev 5 Sec.21.4.2-3: PR 0, RLR 0xFFF), which a write that did
    # not take leaves, would reopen M-5: hence iwdg.c's read-back.
    assert abandon.iwdg_timeout_ms(slow, pr=0, rl=0xFFF) > 550


def test_iwdg_c_checks_its_configuration_before_the_first_tick():
    """Re-review 3, M3-2: start, unlock, PR and RLR; wait for PVU and RVU, bounded on the time
    base; kick; read PR and RLR back; on a timeout or a mismatch, refuse to start (outputs
    safe, then a halt that never kicks)."""
    body = function_body(PLATFORM / "iwdg.c", "wlj_iwdg_start")
    steps = ["WLJ_IWDG_KEY_START", "WLJ_IWDG_KEY_UNLOCK", "IWDG->PR =", "IWDG->RLR =",
             "IWDG_SR_PVU", "WLJ_IWDG_UPDATE_BOUND_MS", "WLJ_IWDG_KEY_RELOAD",
             "IWDG->PR & IWDG_PR_PR", "IWDG->RLR & IWDG_RLR_RL"]
    at = [body.index(s) for s in steps]
    assert at == sorted(at), dict(zip(steps, at))
    assert body.count("refuse_to_start()") == 2
    refuse = function_body(PLATFORM / "iwdg.c", "refuse_to_start")
    assert refuse.index("wlj_safe_outputs()") < refuse.index("for (;;)")
    assert "KEY_RELOAD" not in refuse and "wlj_iwdg_kick" not in refuse


def test_the_firmware_never_sets_the_iwdg_debug_freeze():
    """DBG_IWDG_STOP is not set by the firmware (the parent spec's Sec.12 watchdog row clears
    the one OpenOCD sets)."""
    for path in sorted(PLATFORM.glob("*.[ch]")):
        src = code(path)
        assert not re.search(r"DBG_IWDG_STOP|APBFZ|APB_FZ|DBG->|DBG_BASE|0x4001580", src), \
            path.name


DBG_BLOCK = (0x4001_5800, 0x4001_5C00)   # RM0454 Rev 5 Table 6: DBG, 1 KB at 0x4001 5800


@needs_arm
def test_no_word_in_the_image_addresses_the_dbg_block(elf, tmp_path):
    """Task 13 review 1, I-3: however a DBG access is spelled (DBG_BASE + 8u, PERIPH_BASE +
    0x15808u), a Cortex-M0+ reaches the address through a word in flash. No aligned word of
    the loaded image falls in the DBG block, so no code can write DBG_APB_FZ1."""
    data = image_bytes(elf, tmp_path, "image")
    words = [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data) - 3, 2)]
    hits = [hex(w) for w in words if DBG_BLOCK[0] <= w < DBG_BLOCK[1]]
    assert not hits, hits


@needs_arm
def test_the_init_array_hook_is_one_return(elf):
    """main.c's empty __libc_init_array (the startup calls it; juicer.ld asserts the arrays it
    would walk are empty) is a lone `bx lr`, so nothing can run before main."""
    addr, size, _ = symbols(elf)["__libc_init_array"]
    assert size == 2
    out = tool("objdump", "-d", "--no-show-raw-insn", elf)
    body = out[out.index("<__libc_init_array>:"):].split("\n\n")[0].splitlines()[1:]
    insns = [line.split("\t", 1)[1].split() for line in body if ":\t" in line]
    assert insns == [["bx", "lr"]], body


# ---------------------------------------------------------------------------
# HSI16 against the lead and the config-pulse tolerance (clock.c's two budgets)
# ---------------------------------------------------------------------------
# DS12991 Rev 6 Table 38 (p.55): fHSI16 15.88-16.08 MHz at 3.0 V and 30 C; drift over
# temperature -1/+1 % (0-85 C) or -2/+1.5 % (-40-85 C); over VDD -0.1/+0.05 %.
HSI16_AT_30C = (15.88 / 16 - 1, 16.08 / 16 - 1)
HSI16_DRIFT_T = {"0-85 C": (-0.01, 0.01), "-40-85 C": (-0.02, 0.015)}
HSI16_DRIFT_VDD = (-0.001, 0.0005)
# min_dose_ms at 1 revolution on the 1 kHz design, which is what the firmware's 103 ms bounds were
# set from. The board's is longer since Step 9n (152.6 ms at 675 Hz), so they hold with more room;
# test_the_103_ms_bounds_are_inside_this_boards_shortest_dose checks that they still do.
SHORTEST_CERTIFIED_DOSE_MS = 103.0


def hsi16_error(temperature: str) -> tuple[float, float]:
    lo = HSI16_AT_30C[0] + HSI16_DRIFT_T[temperature][0] + HSI16_DRIFT_VDD[0]
    hi = HSI16_AT_30C[1] + HSI16_DRIFT_T[temperature][1] + HSI16_DRIFT_VDD[1]
    return lo, hi


def test_hsi16_error_is_as_clock_c_states_it():
    assert [round(x * 100, 2) for x in hsi16_error("0-85 C")] == [-1.85, 1.55]
    assert [round(x * 100, 2) for x in hsi16_error("-40-85 C")] == [-2.85, 2.05]


def test_the_103_ms_bounds_are_inside_this_boards_shortest_dose():
    from wl_xreward.supervisor import TICK_GAP_BOUND_MS
    from wl_xreward.witness import JuicerConfig
    board = JuicerConfig(1, 300.0, 50.0, True, True).min_dose_ms
    assert TICK_GAP_BOUND_MS == SHORTEST_CERTIFIED_DOSE_MS < board == pytest.approx(152.6, abs=.05)


@pytest.mark.parametrize("temperature", ["0-85 C", "-40-85 C"])
def test_the_lead_margin_exceeds_hsi16_error(temperature):
    """Task 1 review 1, I-2: a fast HSI16 shortens the lead. 50 / 1450 = 3.45 % exceeds the
    fastest error even over -40-85 C (+2.05 %), so the lead stays longer than the largest
    T_fault, with the rest of the margin left for the recorder."""
    fast = hsi16_error(temperature)[1]
    assert CONFIG_LEAD_MARGIN_MS / CONFIG_LEAD_MS > fast
    shortest_lead = CONFIG_LEAD_MS / (1 + fast)
    assert shortest_lead > MAX_T_FAULT_MS
    left = {"0-85 C": 27.9, "-40-85 C": 20.9}[temperature]
    assert round(shortest_lead - MAX_T_FAULT_MS, 1) == left


def test_the_config_pulse_tolerance_budget_closes_over_0_to_85_c_only():
    """Task 7 review 1, I-3: 100 ms x 1.885 % + J_edge + r_rec <= 2.5 ms, so J_edge + r_rec
    <= 0.615 ms over 0-85 C; over -40-85 C the clock alone overruns it. And the tolerance stays
    under 3 ms, so a field gap at its top stays under the shortest certified dose."""
    slow, fast = hsi16_error("0-85 C")
    stretch = CONFIG_FIELD_GAP_MS / (1 + slow) - CONFIG_FIELD_GAP_MS
    shrink = CONFIG_FIELD_GAP_MS - CONFIG_FIELD_GAP_MS / (1 + fast)
    assert round(stretch, 3) == 1.885 and stretch > shrink
    assert round(CONFIG_PULSE_TOLERANCE_MS - stretch, 3) == 0.615
    cold_slow = hsi16_error("-40-85 C")[0]
    assert CONFIG_FIELD_GAP_MS / (1 + cold_slow) - CONFIG_FIELD_GAP_MS > CONFIG_PULSE_TOLERANCE_MS
    assert CONFIG_PULSE_TOLERANCE_MS < 3.0
    assert CONFIG_FIELD_GAP_MS + CONFIG_PULSE_TOLERANCE_MS < SHORTEST_CERTIFIED_DOSE_MS


def test_the_write_phase_leaves_the_kick_inside_rule_1s_budget():
    """main.c writes at a fixed phase of the millisecond (clock.c, budget 2). The wait sits
    between the gate's sample and the kick, so the phase must fit in the read, tick and write
    budget rule 1 is held to (2.0 ms), and leave room in the millisecond for the kick and the
    report."""
    m = re.search(r"#define WLJ_WRITE_PHASE_US (\d+)u", (PLATFORM / "main.c").read_text())
    phase_ms = int(m[1]) / 1000
    assert phase_ms < 1.0
    budget = sum(abandon.PASS_STEP_MAX_MS[s] for s in ("read", "tick", "write"))
    assert phase_ms + abandon.PASS_STEP_MAX_MS["write"] <= budget == abandon.sample_to_kick_ms()


@needs_arm
@release_image
def test_the_bench_hooks_build_only_into_a_debug_image(elf, tmp_path):
    """The deliberate hang and the IWDG negative control (the parent spec's Sec.12 rows) build
    cleanly with WLJ_DEBUG=1, and are absent from the default image."""
    hooks = {"wlj_debug_hang", "wlj_debug_stall_ms"}
    assert not hooks & set(symbols(elf))
    r = make_target(tmp_path, WLJ_DEBUG="1", WLJ_DEBUG_IWDG_NO_UNLOCK="1")
    assert r.returncode == 0 and "warning" not in (r.stdout + r.stderr).lower(), r.stderr
    assert hooks <= set(symbols(tmp_path / "target" / "juicer.elf"))


@needs_arm
@release_image
def test_a_release_build_after_a_debug_build_in_one_directory_is_the_release_image(elf,
                                                                                    tmp_path):
    """Task 13 review 1, I-1: the debug flags reach the code only through the generated
    wlj_build_id.h, so a plain `make target` after a debug build in the same directory
    rebuilds what reads them. The release that follows has the 0x5555 unlock and no bench
    hook, and is byte for byte the image built fresh (the module's `elf`)."""
    shared = tmp_path / "shared"
    debug = make_target(shared, WLJ_DEBUG="1", WLJ_DEBUG_IWDG_NO_UNLOCK="1")
    assert debug.returncode == 0, debug.stderr
    debug_elf = shared / "target" / "juicer.elf"
    assert 0x5555 not in literal_words(debug_elf, "wlj_iwdg_start")
    assert {"wlj_debug_hang", "wlj_debug_stall_ms"} <= set(symbols(debug_elf))
    release = make_target(shared, **image_variables(elf))   # flash.py's: its version, generation
    assert release.returncode == 0, release.stderr
    assert 0x5555 in literal_words(debug_elf, "wlj_iwdg_start")
    assert not {"wlj_debug_hang", "wlj_debug_stall_ms"} & set(symbols(debug_elf))
    assert image_bytes(debug_elf, tmp_path, "after") == image_bytes(elf, tmp_path, "fresh")


@needs_arm
@pytest.mark.parametrize("variables, message", [
    ({"WLJ_DEBUG": "2"}, "must be 0 or 1"),
    ({"WLJ_DEBUG_IWDG_NO_UNLOCK": "yes"}, "must be 0 or 1"),
    ({"WLJ_DEBUG": "1", "WLJ_DEBUG_IWDG_LONG": "2"}, "must be 0 or 1"),
    ({"WLJ_DEBUG_IWDG_NO_UNLOCK": "1"}, "need WLJ_DEBUG=1"),
    ({"WLJ_DEBUG_IWDG_LONG": "1"}, "need WLJ_DEBUG=1"),
])
def test_the_target_refuses_a_debug_flag_it_cannot_honour(tmp_path, variables, message):
    """Each flag 0 or 1; an IWDG negative control only in a debug build, never a release."""
    r = make_target(tmp_path, **variables)
    assert r.returncode != 0 and message in r.stderr, r.stderr


@needs_arm
def test_the_long_reload_control_builds_with_rl_92(tmp_path):
    """Review 1, M-5: WLJ_DEBUG=1 WLJ_DEBUG_IWDG_LONG=1 programs and reads back RL 92."""
    r = make_target(tmp_path, WLJ_DEBUG="1", WLJ_DEBUG_IWDG_LONG="1")
    assert r.returncode == 0 and "warning" not in (r.stdout + r.stderr).lower(), r.stderr
    out = tool("objdump", "-d", "--no-show-raw-insn", tmp_path / "target" / "juicer.elf")
    body = out[out.index("<wlj_iwdg_start>:"):].split("\n\n")[0]
    assert re.search(r"movs\s+r\d+, #92\b", body) and not re.search(r"#6[69]\b", body)



# ---------------------------------------------------------------------------
# The read and the tick against the write's phase (review 1, I-2; ruling F-R23)
# ---------------------------------------------------------------------------

def load_wcet():
    import importlib.util
    spec = importlib.util.spec_from_file_location("wcet", FIRMWARE / "tools" / "wcet.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["wcet"] = module      # dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


# What main.c calls in a pass before the write, in order: the read, the policy half, the kept word.
BEFORE_THE_WRITE = ["wlj_read_raw", "wlj_tick_policy", "wlj_keep"]
CYCLES_PER_US = 16                     # HSI16, 0 wait states (RM0454 Rev 5 Table 10)
WRITE_PHASE_US = int(re.search(r"#define WLJ_WRITE_PHASE_US (\d+)u",
                               (PLATFORM / "main.c").read_text())[1])
# Ruling F-R25: at least 1.5x margin on each side of the write phase, the static bound plus the
# peripheral waits the bound cannot see (plan Task 14). Ruling F-R26: two of the four are
# sourced (0, below); the bridge figure is ASSUMED and the DMA figure DERIVED from it, so F-R25's
# guarantee is provisional until main-plan Task 16's bench row measures the bridge (and both
# sides, wlj_pass_stats.max_ready_us and max_tail_end_us) and writes the figure here:
#
#   - The DIP read's 34 phases of >= 1 us are not a wait the tool misses: each is a counted
#     SUBS/BNE loop (dip.c), in the static bound itself (about 600 of wlj_read_raw's cycles), so 0 here.
#   - The ADC's conversions are not waited on: they run by DMA between one read and the next
#     (adc.c, ruling F-R25 lever (a)), and the read only loads the results. 0 here.
#   - The APB bridge. The tool counts a load or store at 2 cycles, the Cortex-M0+'s zero-wait
#     figure. TIM3, the ADC, USART2 and the IWDG sit behind the AHB-to-APB bridge, the DMA on the
#     AHB (RM0454 Rev 5 Sec.2.1, Figure 1); the GPIO ports are on the single-cycle IOPORT, which
#     the tool over-counts. RM0454 and DS12991 give no figure for the bridge. An APB transfer
#     takes at least two PCLK cycles (setup and access, the AMBA APB protocol), and the bridge
#     adds its own, undocumented: APB_WAIT_CYCLES, 4 more a transfer, ASSUMED, not measured
#     (main-plan Task 16's bench row measures it and replaces this figure). It is charged to EVERY
#     load and store of the platform functions each side calls, RAM, stack and literal loads
#     included, each counted once (none of those functions loops; the test checks it), so it
#     over-counts: about 11-13 of the 44 before the write and 11 of the 63 after touch a
#     peripheral (Task 14 review 1, I-1).
#   - The DMA. DMA_TRANSFER_CYCLES is DERIVED, not sourced: RM0454 gives the structure but no
#     number (the DMA shares the bus matrix with the CPU, round-robin, and "may stop the CPU
#     access to the system bus for a number of bus cycles", Sec.2.1 and Sec.9.4.1; each transfer
#     is a read and a write over its one AHB master, Sec.9.4.3). Charged as 2 cycles for the SRAM
#     side plus 2 + APB_WAIT_CYCLES for the peripheral side, so it inherits the bridge's
#     assumption. In one millisecond the DMA makes at most 4 transfers for the ADC (one
#     sequence, adc.c) and 12 for the UART (115 200 baud, 8N1: 11.52 bytes a millisecond), all
#     charged to each side of the phase.
#   Break-even, by this formula (bound + n x a + 16 x (4 + a) at 1.5x): about 16 bridge cycles an
#   access before the write and about 8 after (Task 14 report, fix round 1, has the figures);
#   the test below holds 1.5x at twice the assumed figure, APB_WAIT_CYCLES_CHECK = 8, so no change
#   erodes the cushion below that unnoticed before the bench replaces the assumption.
MARGIN_NUM, MARGIN_DEN = 3, 2                       # 1.5x
KICK_MARGIN_NUM, KICK_MARGIN_DEN = 36, 25            # 1.44x: kick-to-kick at RL 66 (rulings R-L104, R-L105)
# When the bench's figure replaces APB_WAIT_CYCLES, say beside it that it was measured on a
# WLJ_DEBUG=1 image (and which IWDG control, if any), not the release image these bounds describe
# (final whole-branch review, M-7; firmware/README.md bring-up item 4).
APB_WAIT_CYCLES = 4                                 # a load or store's bridge cycles, ASSUMED
APB_WAIT_CYCLES_CHECK = 2 * APB_WAIT_CYCLES         # ruling F-R26: 1.5x must hold here too
DMA_TRANSFERS_PER_MS = 4 + 12                       # the ADC's sequence; the UART at 115 200 8N1


def dma_transfer_cycles(apb: int = APB_WAIT_CYCLES) -> int:
    """DERIVED from the bridge figure (ruling F-R26): SRAM side 2, peripheral side 2 + apb."""
    return 2 + 2 + apb


DMA_TRANSFER_CYCLES = dma_transfer_cycles()
# The platform functions each side calls (the core's are pure: no peripheral access).
PLATFORM_FUNCTIONS = {
    "before the write": ("wlj_read_raw", "wlj_adc_take", "start_sequence", "wlj_step_count",
                         "wlj_request_count"),
    "after the write": ("after_the_write", "wlj_write_out", "wlj_iwdg_kick", "wlj_uart_sent",
                        "wlj_uart_send"),
}
# The DIP read touches GPIOA alone (IOPORT), and wlj_keep the SRAM: neither needs bridge cycles.
NO_BRIDGE = ("wlj_dip_shift_in", "wlj_keep")


def disassembly(elf: Path, function: str) -> list[str]:
    out = tool("objdump", "-d", "--no-show-raw-insn", elf)
    body = out[out.index(f"<{function}>:"):]
    return [line for line in body[:body.index("\n\n")].splitlines()[1:] if ":\t" in line]


def loads_and_stores(elf: Path, function: str) -> int:
    return sum(1 for line in disassembly(elf, function)
               if re.match(r"(ldr|str)[bh]?$", line.split("\t")[1].split()[0]))


def peripheral_wait_cycles(elf: Path, side: str, apb: int = APB_WAIT_CYCLES) -> dict[str, int]:
    """The cycles F-R25 adds to `side`'s static bound, by source, at bridge figure `apb`."""
    accesses = sum(loads_and_stores(elf, f) for f in PLATFORM_FUNCTIONS[side])
    return {"DIP phases (in the static bound, sourced)": 0,
            "ADC conversions (by DMA, sourced)": 0,
            "APB bridge (assumed)": accesses * apb,
            "DMA on the bus (derived from the bridge)":
                DMA_TRANSFERS_PER_MS * dma_transfer_cycles(apb)}


@needs_arm
def test_the_cycle_bound_counts_known_code_exactly(elf):
    """firmware/tools/wcet.py's timings on code short enough to count by hand: the kick is two
    literal loads, a store and a return (2 + 2 + 2 + 2); the empty init hook one return."""
    wcet = load_wcet()
    assert wcet.bound_cycles(str(elf), ["wlj_iwdg_kick", "__libc_init_array"]) == {
        "wlj_iwdg_kick": 8, "__libc_init_array": 2}


@needs_arm
@release_image
def test_every_loop_the_pass_reaches_has_a_stated_bound(elf):
    """The tool stops at a loop LOOP_BOUNDS does not bound; the read, the policy half and the
    tail after the write, and libgcc under them, bound to finite figures; the CRC-8 is a table
    (no bitwise loop left); and no 64-bit divide is reached (the battery's is a reciprocal)."""
    wcet = load_wcet()
    roots = [*BEFORE_THE_WRITE, "after_the_write"]
    loops = wcet.survey(str(elf), roots)
    assert not [line for line in loops if line.split()[0].startswith("crc8")], loops
    assert not [line for line in loops if line.split()[0].startswith("__udivmoddi4")], loops
    assert all(v > 0 for v in wcet.bound_cycles(str(elf), roots).values())


@needs_arm
def test_a_loop_without_a_stated_bound_stops_the_tool(elf, monkeypatch):
    wcet = load_wcet()
    monkeypatch.delitem(wcet.LOOP_BOUNDS, "wlj_fw_version_fits")
    with pytest.raises(ValueError, match="wlj_fw_version_fits"):
        wcet.bound_cycles(str(elf), ["wlj_tick_policy"])


# Re-review 1, RI-1: a 7-case switch that GCC compiles at -Os for the Cortex-M0+ to a call to
# libgcc's __gnu_thumb1_case_uqi and a byte table after the call. The helper computes its return
# address into lr, so a tool that took its `bx lr` for a return would count case 0 only (38
# cycles, where case 4's eight stores make 48). loop10 is a known count: 6 + 10 x 15 + 4 + 3.
JUMP_TABLE_C = r"""
#include <stdint.h>
volatile uint32_t sink;
__attribute__((noinline)) uint32_t sw(uint32_t x)
{
    switch (x) {
    case 0: sink = 1; sink = 2; sink = 3; return 7;
    case 1: sink = 5; return 9;
    case 2: sink = 6; sink = 1; return 11;
    case 3: sink = 8; return 13;
    case 4: sink = 9; sink = 9; sink = 9; sink = 9; sink = 9; sink = 9; sink = 9; sink = 9; return 2;
    case 5: sink = 2; return 3;
    case 6: sink = 3; return 4;
    default: return 0;
    }
}
__attribute__((noinline)) uint32_t loop10(void)
{
    uint32_t s = 0;
    for (volatile uint32_t k = 0; k < 10u; k++) { s += sink; }
    return s;
}
void _start(void) { sink = sw(sink) + loop10(); for (;;) {} }
"""


@pytest.fixture(scope="module")
def jump_table_elf(tmp_path_factory):
    d = tmp_path_factory.mktemp("jump-table")
    (d / "t.c").write_text(JUMP_TABLE_C)
    subprocess.run([ARM_GCC, "-Os", "-mcpu=cortex-m0plus", "-mthumb", "-nostdlib",
                    "-nostartfiles", "-Wl,-e,_start", "-Wl,--no-warn-rwx-segments", "-o",
                    str(d / "t.elf"), str(d / "t.c"), "-lgcc"], check=True, capture_output=True)
    return str(d / "t.elf")


@needs_arm
def test_a_switch_compiled_to_a_jump_table_stops_the_tool(jump_table_elf, monkeypatch):
    """RI-1: each of the tool's three refusals, alone, stops it on the switch: the case table
    among sw's instructions; sw's BL to __gnu_thumb1_case_uqi by name; and the helper's write to
    lr (its computed return). The counted loop beside it still bounds exactly."""
    wcet = load_wcet()
    monkeypatch.setitem(wcet.LOOP_BOUNDS, "loop10", [(10, "k < 10")])
    funcs = wcet.load(jump_table_elf)
    assert "__gnu_thumb1_case_uqi" in funcs       # GCC still makes the table: the test is live
    assert wcet.Bounder(funcs).bound(funcs["loop10"].start) == 163
    with pytest.raises(ValueError, match="data among sw's instructions"):
        wcet.Bounder(funcs).bound(funcs["sw"].start)
    funcs["sw"].data.clear()
    with pytest.raises(ValueError, match="a call to __gnu_thumb1_case_uqi"):
        wcet.Bounder(funcs).bound(funcs["sw"].start)
    monkeypatch.setattr(wcet, "CASE_HELPERS", "no such helper")
    with pytest.raises(ValueError, match="a write to lr .* in __gnu_thumb1_case_uqi"):
        wcet.Bounder(funcs).bound(funcs["sw"].start)
    with pytest.raises(ValueError):
        wcet.bound_cycles(jump_table_elf, ["sw"])


def test_the_report_step_s_loop_bound_is_the_header_s_chunk():
    """LOOP_BOUNDS bounds wlj_report_step's loop by a number: it must be WLJ_REPORT_CHUNK,
    less one: the test comes after each byte, so the first is not a back edge."""
    chunk = int(re.search(r"#define WLJ_REPORT_CHUNK (\d+)u", code(FIRMWARE / "core" / "wlj_core.h"))[1])
    assert load_wcet().LOOP_BOUNDS["wlj_report_step"][0][0] == chunk - 1


@needs_arm
def test_the_read_and_the_policy_half_leave_1_5x_margin_to_the_write_phase(elf):
    """Rulings F-R23, F-R24 and F-R25: a static worst case for the read and the policy half
    (wlj_tick_policy, which snapshots a due line but formats none of it), libgcc included, at
    16 MHz and 0 wait states, plus the peripheral waits, leaves at least 1.5x margin to the
    write phase (WLJ_WRITE_PHASE_US, read from main.c: Task 14's lever (c) moves it)."""
    bounds = load_wcet().bound_cycles(str(elf), BEFORE_THE_WRITE)
    total = sum(bounds.values()) + sum(peripheral_wait_cycles(elf, "before the write").values())
    budget = WRITE_PHASE_US * CYCLES_PER_US
    assert total * MARGIN_NUM <= budget * MARGIN_DEN, (
        f"read + policy half {total / CYCLES_PER_US:.0f} us: {budget / total:.2f}x to the "
        f"{WRITE_PHASE_US} us phase, under 1.5x; apply plan Task 14's levers in order (F-R25)")


@needs_arm
@release_image
def test_the_pass_after_the_write_leaves_1_5x_margin_to_the_next_millisecond(elf):
    """Rulings F-R24 and F-R25: the write, the kick, the bench counters and the report step's
    chunk (after_the_write, the whole pass after the phase), plus the peripheral waits, leave
    at least 1.5x margin to the next millisecond."""
    bound = load_wcet().bound_cycles(str(elf), ["after_the_write"])["after_the_write"]
    total = bound + sum(peripheral_wait_cycles(elf, "after the write").values())
    budget = (1000 - WRITE_PHASE_US) * CYCLES_PER_US
    assert total * MARGIN_NUM <= budget * MARGIN_DEN, (
        f"after the write {total / CYCLES_PER_US:.0f} us: {budget / total:.2f}x to the next "
        f"millisecond, under 1.5x; apply plan Task 14's levers in order (F-R25)")


def test_the_write_phase_stays_in_the_window_ruling_f_r25_allows():
    """Re-review 2, RN-1: lever (c) may move the phase anywhere in 750-850 us, no further."""
    assert 750 <= WRITE_PHASE_US <= 850


@needs_arm
@release_image
def test_the_peripheral_wait_count_covers_every_platform_access_once(elf):
    """The bridge charge counts each load and store of the platform functions once: so none of
    them may loop, and every platform function either side reaches is in PLATFORM_FUNCTIONS (or
    touches only the IOPORT). The DIP read's holds are counted loops, and the only loops."""
    wcet = load_wcet()
    funcs = wcet.load(str(elf))
    b = wcet.Bounder(funcs)
    for side in PLATFORM_FUNCTIONS:
        for name in PLATFORM_FUNCTIONS[side]:
            b.bound(wcet.find(funcs, name).start)
            assert b.loops[wcet.find(funcs, name).name] == [], name
    platform = {line.split()[2] for line in tool("nm", "-l", "--defined-only", elf).splitlines()
                if "/platform/g030/" in line and line.split()[1] in "Tt"}
    reached, todo = set(), ["wlj_read_raw", "wlj_keep", "after_the_write"]
    while todo:
        name = todo.pop()
        if name not in reached:
            reached.add(name)
            todo += [m[1] for line in disassembly(elf, name)
                     if (m := re.search(r"\bbl?\s+[0-9a-f]+ <([^>+]+)>", line))]
    covered = {f for fs in PLATFORM_FUNCTIONS.values() for f in fs} | set(NO_BRIDGE)
    assert reached & platform == covered, (sorted(reached & platform), sorted(covered))
    dip = code(PLATFORM / "dip.c")
    assert set(re.findall(r"\b(GPIO[A-F]|TIM\d+|ADC1?|USART\d|DMA1_\w+|RCC)\b", dip)) == {"GPIOA"}


@needs_arm
@pytest.mark.parametrize("side", ["before the write",
                                  pytest.param("after the write", marks=release_image)])
def test_1_5x_still_holds_at_twice_the_assumed_bridge_figure(elf, side):
    """With 5 % of the limit free (Step 9u, fix round 1). Ruling F-R26 (Task 14 review 1, I-1): the bridge figure is assumed until main-plan Task 16
    measures it, so both sides must keep 1.5x at APB_WAIT_CYCLES_CHECK (8), the DMA's derived
    charge rising with it."""
    wcet = load_wcet()
    if side == "before the write":
        bound = sum(wcet.bound_cycles(str(elf), BEFORE_THE_WRITE).values())
        budget = WRITE_PHASE_US * CYCLES_PER_US
    else:
        bound = wcet.bound_cycles(str(elf), ["after_the_write"])["after_the_write"]
        budget = (1000 - WRITE_PHASE_US) * CYCLES_PER_US
    total = bound + sum(peripheral_wait_cycles(elf, side, APB_WAIT_CYCLES_CHECK).values())
    assert 100 * total * MARGIN_NUM <= 95 * budget * MARGIN_DEN, (
        f"{side}: {total / CYCLES_PER_US:.0f} us, {budget / total:.2f}x at a bridge of "
        f"{APB_WAIT_CYCLES_CHECK} cycles an access, under 1.5x and 5 % (ruling F-R26)")


# ------------------------------------------------------------- Task 15: the counter log's time
# The log's flash calls go through wlj_flash_ops_t, which firmware/tools/wcet.py refuses (an
# indirect branch): the bounded pass cannot reach them, and the tool cannot bound them as they
# are. To bound the persist, the test below names each function's indirect calls' targets
# (asserting the number of sites, so a change is seen; where a function has two, each is charged
# as the costlier target) and states the log's loops:
LOG_CALLS = {"read_slot": ("wlj_flash_read_failed",), "program": ("wlj_flash_program64",),
             # the rollover's erase, and the guard slot's pad (Task 15 review 1, M-1)
             "wlj_log_append": ("wlj_flash_erase_page", "wlj_flash_program64")}
LOG_LOOP_BOUNDS = {
    "advance": [(41, "whole milliseconds since the last advance: at most one flash operation's "
                     "stall, the 40.0 ms erase (DS12991 Rev 6 Table 41), and one more")],
    "wait_idle": [(1, "the poll's turns while BSY1 run inside the operation's own Table 41 time, "
                      "which the test adds whole: one turn more is charged")],
    "wlj_log_crc16": [(6, "6 bytes"), (8, "8 bits")],
    "wlj_log_record": [(8, "WLJ_LOG_RECORD_BYTES")],
    "read_slot": [(8, "WLJ_LOG_RECORD_BYTES")],
    "wlj_log_mount": [(2, "WLJ_LOG_PAGES"), (256, "the slots of a 2 KB page")],
}
T_ERASE_MAX_US, T_PROG64_MAX_US = 40_000, 125        # DS12991 Rev 6 Table 41, maxima
LSI_FAST_KHZ, LSI_SLOW_KHZ = 34.0, 29.5               # DS12991 Rev 6 Table 39
IWDG_PR, IWDG_RL = abandon.IWDG_PR, abandon.IWDG_RL   # 3, 66 (ruling R-L104; 69 before it)


def log_bounds(elf: Path, monkeypatch, roots) -> dict[str, int]:
    wcet = load_wcet()
    funcs = wcet.load(str(elf))
    for name, bounds in LOG_LOOP_BOUNDS.items():
        monkeypatch.setitem(wcet.LOOP_BOUNDS, name, bounds)
    leaves = wcet.Bounder(funcs)
    for name, targets in LOG_CALLS.items():
        sites = [i for i in wcet.find(funcs, name).insns if i.op == "blx"]
        assert len(sites) == len(targets), (name, sites)
        target = max(targets, key=lambda t: leaves.bound(wcet.find(funcs, t).start))
        for site in sites:
            site.op, site.args = "bl", f"{wcet.find(funcs, target).start:x} <{target}>"
    b = wcet.Bounder(funcs)
    return {name: b.bound(wcet.find(funcs, name).start) for name in roots}


@needs_arm
def test_the_bounded_pass_never_reaches_the_log_or_the_flash(elf):
    """The read, the policy half and after_the_write call nothing of the log or of flash.c, and
    wcet.py refuses the log's append as it is (its flash calls are indirect): the persist is
    outside the bounded pass, as main.c says."""
    reached, todo = set(), [*BEFORE_THE_WRITE, "after_the_write"]
    while todo:
        name = todo.pop()
        if name not in reached:
            reached.add(name)
            todo += [m[1] for line in disassembly(elf, name)
                     if (m := re.search(r"\bbl?\s+[0-9a-f]+ <([^>+]+)>", line))]
    log = {n for n in reached if n.startswith(("wlj_log_", "wlj_flash_", "roll_over", "program",
                                                "read_slot", "wait_idle"))}
    assert not log, log
    with pytest.raises(ValueError, match="indirect branch"):
        load_wcet().bound_cycles(str(elf), ["wlj_log_append"])


@needs_arm
def test_no_branch_but_a_call_leaves_its_function(elf):
    """Ruling F-R27: no conditional or unconditional branch (B, Bcc) targets another function;
    every cross-function transfer is a BL, which wcet.py follows as a call."""
    funcs = []
    for line in tool("nm", "-S", "--defined-only", elf).splitlines():
        p = line.split()
        if len(p) == 4 and p[2] in "Tt":
            funcs.append((int(p[0], 16), int(p[0], 16) + int(p[1], 16), p[3]))

    def owner(addr):
        return next((n for lo, hi, n in funcs if lo <= addr < hi), None)

    branch = re.compile(r"^\s*([0-9a-f]+):\s+(b(?:eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)?"
                        r"(?:\.n|\.w)?)\s+([0-9a-f]+)")
    seen, leaving = 0, []
    for line in tool("objdump", "-d", "--no-show-raw-insn", elf).splitlines():
        if m := branch.match(line):
            seen += 1
            if owner(int(m[1], 16)) != owner(int(m[3], 16)):
                leaving.append(line.strip())
    assert seen > 300 and not leaving, leaving


@needs_arm
@release_image
def test_a_persist_pass_keeps_kick_to_kick_inside_the_iwdg_window(elf, monkeypatch):
    """Task 15 (b), ruling F-R13b rule 2: from the kick in a persist pass's after_the_write to
    the next pass's kick: the rest of after_the_write, one append (its CPU, bounded here, and
    its flash time: one erase and five double-word programs at Table 41's maxima, 40.625 ms:
    the first append after a mount pads its guard slot, then rolls over; re-review 1, N-1), up
    to a millisecond to the next pass's phase, the next pass's read and policy half, and its
    after_the_write up to the kick. Each side's bound carries the bridge charge at twice the
    assumed figure (ruling F-R26). Under the timeout at the fastest LSI less one period, 63.03
    ms at RL 66 (ruling R-L104; 65.85 ms at RL 69). The mount at boot is bounded too: kicks either side of it (main.c), so it must fit."""
    wcet = load_wcet()
    bounds = log_bounds(elf, monkeypatch, ["wlj_log_append", "wlj_flash_log_mount"])
    before = (sum(wcet.bound_cycles(str(elf), BEFORE_THE_WRITE).values())
              + sum(peripheral_wait_cycles(elf, "before the write", APB_WAIT_CYCLES_CHECK).values()))
    after = (wcet.bound_cycles(str(elf), ["after_the_write"])["after_the_write"]
             + sum(peripheral_wait_cycles(elf, "after the write", APB_WAIT_CYCLES_CHECK).values()))
    flash_us = T_ERASE_MAX_US + 5 * T_PROG64_MAX_US
    kick_to_kick_us = (after + bounds["wlj_log_append"] + before + after) / CYCLES_PER_US \
        + flash_us + 1000
    window_us = 1000 * (4 * 2 ** IWDG_PR * (IWDG_RL + 1) / LSI_FAST_KHZ - 1 / LSI_FAST_KHZ)
    assert round(window_us) == 63_029
    # under 2 ms: tests/test_supervisor_abandon.py's APPEND_CPU_MAX_MS, in the status line's lag
    assert flash_us == 40_625 and bounds["wlj_log_append"] / CYCLES_PER_US < 2000, bounds
    # RULING R-L104 (RL 66) AND THE 1.5x CUSHION. Rule 2 holds: 43.65 ms against 63.03 ms. The
    # 1.5x this test held at RL 69 (1.507x to 65.85 ms) cannot hold at RL 66, nor at any PR and RL
    # that keeps rule 1 under the PURGE residual's 76.3 ms floor: the LSI's 29.5-34 kHz spread
    # ties the fastest timeout to the slowest, and 1.5 x 43.65 ms needs a fastest window of
    # 65.61 ms, which needs a slowest timeout the floor forbids (asserted below). So the cushion
    # here is pinned at what RL 66 leaves, 1.44x. RULING R-L105 ACCEPTS IT: breaking rule 2 only
    # resets the MCU (outputs safe, disarmed); no PR/RL reaches 1.5x with rule 1 under 76.3 ms
    # (asserted below); and 19.3 ms are spare. The mount at boot keeps its 1.5x.
    assert kick_to_kick_us * KICK_MARGIN_NUM <= window_us * KICK_MARGIN_DEN, (
        f"persist pass kick-to-kick {kick_to_kick_us / 1000:.2f} ms: "
        f"{window_us / kick_to_kick_us:.2f}x to {window_us / 1000:.2f} ms")
    assert not kick_to_kick_us * MARGIN_NUM <= window_us * MARGIN_DEN
    slow_ms = lambda pr, rl: 4 * 2 ** pr * (rl + 1) / LSI_SLOW_KHZ  # noqa: E731
    fast_ms = lambda pr, rl: 4 * 2 ** pr * (rl + 1) / LSI_FAST_KHZ - 1 / LSI_FAST_KHZ  # noqa: E731
    sample_to_kick_ms = (max(WRITE_PHASE_US, before / CYCLES_PER_US)
                         + after / CYCLES_PER_US) / 1000
    assert not any(sample_to_kick_ms + slow_ms(pr, rl) + 1 / LSI_SLOW_KHZ
                   < abandon.PURGE_RESIDUAL_FLOOR_MS
                   and kick_to_kick_us * MARGIN_NUM <= 1000 * fast_ms(pr, rl) * MARGIN_DEN
                   for pr in range(7) for rl in range(4096))
    # the gate goes unread across the persist no longer than kick-to-kick plus a read, about
    # 44.1 ms: under the PURGE residual's 76.3 ms floor and the 103 ms the core allows (iwdg.c;
    # rule 1, 74.71 ms, if the stall never ends, since the kick came first)
    assert kick_to_kick_us + before / CYCLES_PER_US < 1000 * abandon.PURGE_RESIDUAL_FLOOR_MS < 103_000
    assert bounds["wlj_flash_log_mount"] / CYCLES_PER_US * MARGIN_NUM <= window_us * MARGIN_DEN


# ------------------------------------------- the hand pass budget against the image (M-5)
# tests/test_supervisor_abandon.py's PASS_STEP_MAX_MS is a hand budget: it needs no toolchain,
# and STATUS_EDGE_LAG_MAX_MS, the abandon model and the IWDG rules there are computed from it.
# The figures below are the image's own, from wcet.py, each side carrying the bridge charge at
# twice the assumed figure (ruling F-R26), as the persist test above charges it. The budget must
# cover each one (final whole-branch review, M-5): an image that grows past it fails here, rather
# than leaving the 149.5 ms lag in the wl-xcon note quietly optimistic.

def static_pass_us(elf: Path, monkeypatch) -> dict[str, float]:
    """The image's worst-case pass figures, in us."""
    wcet = load_wcet()
    bounds = log_bounds(elf, monkeypatch, ["wlj_log_append"])
    before = (sum(wcet.bound_cycles(str(elf), BEFORE_THE_WRITE).values())
              + sum(peripheral_wait_cycles(elf, "before the write", APB_WAIT_CYCLES_CHECK).values()))
    after = (wcet.bound_cycles(str(elf), ["after_the_write"])["after_the_write"]
             + sum(peripheral_wait_cycles(elf, "after the write", APB_WAIT_CYCLES_CHECK).values()))
    return {"before": before / CYCLES_PER_US, "after": after / CYCLES_PER_US,
            "append_cpu": bounds["wlj_log_append"] / CYCLES_PER_US,
            "append_flash": T_ERASE_MAX_US + 5 * T_PROG64_MAX_US}


@needs_arm
@release_image
def test_the_hand_pass_budget_covers_the_image(elf, monkeypatch):
    """Each step of the hand budget is at least the image's static bound for it, and so is the
    whole persist pass (kick to kick: the rest of after_the_write, the append's CPU and flash
    time, up to a millisecond to the next pass, its read and policy half, and its
    after_the_write; the persist test's own sum). And the two things STATUS_EDGE_LAG_MAX_MS
    rests on hold for the image: a pass ends inside its millisecond, so LINE_MS's one pass a
    millisecond is true; and the stall a persist puts in a line, from where its pass's
    millisecond would have ended to the end of the append, is under PERSIST_STALL_MS."""
    s = static_pass_us(elf, monkeypatch)
    budget_us = {step: 1000 * ms for step, ms in abandon.PASS_STEP_MAX_MS.items()}
    assert s["before"] <= budget_us["read"] + budget_us["tick"], s
    assert s["after"] <= budget_us["write"] + budget_us["kick"] + budget_us["report"], s
    assert s["append_flash"] == 1000 * abandon.APPEND_FLASH_MAX_MS
    assert s["append_cpu"] <= 1000 * abandon.APPEND_CPU_MAX_MS, s
    assert s["append_flash"] + s["append_cpu"] <= budget_us["persist"], s
    # gate sample to kick: the sample is in the read, the write waits for the phase (or goes at
    # once on a pass that reaches it late), and the kick follows the write in after_the_write
    sample_to_kick_us = max(WRITE_PHASE_US, s["before"]) + s["after"]
    assert sample_to_kick_us <= 1000 * abandon.sample_to_kick_ms(), s
    # Ruling R-L104: rule 1 at RL 66 leaves gate-sample-to-kick 3.59 ms under the PURGE residual's
    # floor (76.3 - 72.71); the image's bound (0.91 ms when R-L104 was made) is inside it on every
    # path wcet.py walks
    slow = min(abandon.LSI_KHZ)
    assert sample_to_kick_us < 1000 * (abandon.PURGE_RESIDUAL_FLOOR_MS
                                       - abandon.iwdg_timeout_ms(slow) - 1 / slow), s
    kick_to_kick_us = s["after"] + s["append_cpu"] + s["append_flash"] + 1000 + s["before"] \
        + s["after"]
    assert round(kick_to_kick_us / 1000, 2) == 43.65, kick_to_kick_us
    assert kick_to_kick_us <= sum(budget_us.values()), (kick_to_kick_us, sum(budget_us.values()))
    # STATUS_EDGE_LAG_MAX_MS's two terms
    pass_end_us = WRITE_PHASE_US + s["after"]
    assert pass_end_us < 1000, pass_end_us
    stall_us = pass_end_us + s["append_cpu"] + s["append_flash"] - 1000
    assert stall_us <= 1000 * abandon.PERSIST_STALL_MS, (stall_us, abandon.PERSIST_STALL_MS)


# ------------------------------------------------------------- the stack's depth (M-8)
# juicer.ld keeps WLJ_STACK_SIZE (1 KB) free above .bss, and the G030 has no MPU, so a stack
# that outgrew it would run into .bss unseen (final whole-branch review, M-8). The bound below:
# every function's frame from GCC's -fstack-usage (the Makefile builds with it; the .su files
# sit beside the image's own objects, which juicer.map names), or, for the startup and libgcc's
# assembly, from its PUSH and SUB SP instructions; the deepest call chain through wcet.py's
# call graph (each BL, and a B that leaves its function; the log's indirect calls charged to
# the targets LOG_CALLS names); and every exception that can nest on top of it, each with its
# own deepest chain and its stacked frame.
EXCEPTION_FRAME_BYTES = 32 + 4      # ARMv6-M ARM (DDI 0419E) B1.5.6: 8 words, and up to 4 bytes
                                    # to align the frame to 8 (CCR.STKALIGN reads as one)
CONFIGURABLE_PRIORITY_LEVELS = 4    # Cortex-M0+: 2 priority bits, 4 levels (Cortex-M0+ Devices
                                    # Generic User Guide, DUI 0662B, 4.2.6); one exception per
                                    # level can be active at once, as one preempts only a lower one
VECTOR_RESET, VECTOR_NMI, VECTOR_HARDFAULT = 1, 2, 3


def stack_usage(elf: Path) -> dict[str, int]:
    """-fstack-usage's frame sizes for every function of the image's own objects, by name (a
    GCC clone's numeric suffix dropped, as .su names it). A frame GCC cannot bound is refused."""
    objects = re.findall(r"^LOAD (\S+\.o)$", (elf.parent / "juicer.map").read_text(), re.M)
    assert objects, "juicer.map names no object"
    frames: dict[str, int] = {}
    for obj in objects:
        su = Path(obj).with_suffix(".su")
        if obj.endswith("startup_stm32g030xx.o"):
            assert not su.exists()      # assembly: its frames come from the disassembly
            continue
        assert su.exists(), f"{su} missing: the Makefile builds with -fstack-usage"
        for line in su.read_text().splitlines():
            where, size, kind = line.split("\t")
            assert kind in ("static", "dynamic,bounded"), line
            name = where.rsplit(":", 1)[1]
            frames[name] = max(frames.get(name, 0), int(size))
    return frames


def stack_depth(elf: Path) -> dict:
    """The deepest stack the image can use, in bytes, and its parts."""
    wcet = load_wcet()
    funcs = wcet.load(str(elf))
    by_start = sorted(funcs.values(), key=lambda f: f.start)
    names_at: dict[int, set[str]] = {}
    for line in tool("nm", "--defined-only", elf).splitlines():
        addr, kind, name = line.split()
        if kind in "TtWw":
            names_at.setdefault(int(addr, 16) & ~1, set()).add(re.sub(r"\.\d+$", "", name))
    frames = stack_usage(elf)

    def owner(addr: int):
        found = [f for f in by_start if f.start <= addr < f.end]
        assert found, hex(addr)
        return found[0]

    def frame(f) -> int:
        known = [frames[n] for n in names_at.get(f.start, ()) if n in frames]
        if known:
            return max(known)
        # assembly (the startup, libgcc): what its own instructions push and reserve; any
        # other write to SP is refused, but the reset handler's load of the stack's top
        size = 0
        for i in f.insns:
            b, args = wcet.base_op(i.op), i.args.replace(" ", "")
            if b == "push":
                size += 4 * wcet.nregs(i.args)
            elif b == "sub" and args.startswith("sp,#"):
                size += int(args[4:].split("@")[0], 0)
            elif args.startswith("sp,") and b not in ("add", "str", "ldr"):
                assert f.name == "Reset_Handler" and b == "mov", (f.name, i)
        return size

    def callees(f) -> set:
        out = set()
        for i in f.insns:
            b = wcet.base_op(i.op)
            if b == "bl" or (b == "b" and not f.start <= wcet.target(i.args) < f.end):
                out.add(owner(wcet.target(i.args)).name)
            elif b == "blx":
                assert f.name.split(".")[0] in LOG_CALLS, (f.name, i)
                out.update(LOG_CALLS[f.name.split(".")[0]])
            elif b == "bx" and i.args.strip() != "lr":
                raise AssertionError(f"an indirect branch in {f.name}: {i}")
        return out

    for name, targets in LOG_CALLS.items():       # every indirect call site, and only those
        sites = [i for i in wcet.find(funcs, name).insns if i.op == "blx"]
        assert len(sites) == len(targets), (name, sites)

    memo: dict[str, tuple[int, list[str]]] = {}

    def deepest(name: str, path: tuple = ()) -> tuple[int, list[str]]:
        assert name not in path, f"recursion: {' -> '.join(path + (name,))}"
        if name not in memo:
            f = wcet.find(funcs, name)
            below = [deepest(c, path + (name,)) for c in sorted(callees(f))]
            depth, chain = max(below, default=(0, []))
            memo[name] = (frame(f) + depth, [f"{f.name} {frame(f)}"] + chain)
        return memo[name]

    raw = Path(elf).with_suffix(".vectors.bin")
    tool("objcopy", "-O", "binary", "-j", ".isr_vector", elf, raw)
    data = raw.read_bytes()
    raw.unlink()
    vectors = [int.from_bytes(data[k:k + 4], "little") for k in range(0, len(data), 4)]
    handler = {k: owner(v & ~1).name for k, v in enumerate(vectors) if k and v}
    thread = deepest(handler[VECTOR_RESET])
    configurable = max(deepest(handler[k]) for k in handler if k > VECTOR_HARDFAULT)
    exceptions = (deepest(handler[VECTOR_NMI])[0] + deepest(handler[VECTOR_HARDFAULT])[0]
                  + CONFIGURABLE_PRIORITY_LEVELS * configurable[0]
                  + (2 + CONFIGURABLE_PRIORITY_LEVELS) * EXCEPTION_FRAME_BYTES)
    return {"total": thread[0] + exceptions, "thread": thread[0], "chain": thread[1],
            "exceptions": exceptions, "configurable": configurable}


@needs_arm
def test_the_deepest_stack_fits_the_1_kb_juicer_ld_keeps_free(elf):
    """Final whole-branch review, M-8: the deepest call chain from the reset handler, plus an
    NMI, a HardFault and one configurable exception at each of the four priority levels nested
    on top of it, each with its deepest chain and its stacked frame, stays under juicer.ld's
    WLJ_STACK_SIZE, which its ASSERT keeps free above .bss."""
    ld = (PLATFORM / "juicer.ld").read_text()
    assert int(re.search(r"\bWLJ_STACK_SIZE = (\d+);", ld)[1]) == STACK_BYTES == 1024
    depth = stack_depth(elf)
    assert depth["thread"] > 0 and depth["chain"][0].startswith("Reset_Handler")
    assert depth["total"] < STACK_BYTES, depth
