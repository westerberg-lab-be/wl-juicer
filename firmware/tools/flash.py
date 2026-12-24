#!/usr/bin/env python3
"""Flash the supervisor firmware: one guarded command (plan 2026-11-07 Task 16).

    python3 firmware/tools/flash.py              a release: a clean tree, one fw-v<M>.<m>.<p> tag
    python3 firmware/tools/flash.py --dev        a development build, announced as generation 0
    python3 firmware/tools/flash.py --debug      a bench image (WLJ_DEBUG=1), generation 0
    python3 firmware/tools/flash.py --debug --iwdg-control no-unlock|long
                                                 a bench image with an IWDG negative control
    python3 firmware/tools/flash.py --dry-run    print what it would do; build and flash nothing
    python3 firmware/tools/flash.py --yes        skip the question about the reward line

WHAT IT DOES, in order (firmware/README.md, "Flashing"):

  1. checks that OpenOCD is on PATH;
  2. asks you to confirm that no animal is connected to the reward line: the reset that halts
     the core withdraws ARM, mid-dose if one is running, and after the MCU's first programming
     it runs ST's boot loader until a power cycle;
  3. builds the image (`make -C firmware target`) with the version, generation and debug flags
     below, and checks what it built: the version, the generation and the debug flags in
     wlj_build_id.h, the counter log's symbols where juicer.ld puts them, and every loaded
     segment ending at or below the log's first page;
  4. tests the image it just built: runs tests/test_firmware_build.py on it (WLJ_FIRMWARE_BUILD
     names this build, so the tests read this image and build none of their own in its place),
     with WLJ_REQUIRE_TOOLCHAINS=1, so a missing toolchain fails instead of skipping; and for a
     release, first the policy-fingerprint test and the C core's replay of its inputs. Any failure, error or skip refuses, before any
     OpenOCD session (final whole-branch review, I-1 and M-6; ruling F-R36). A bench image is not
     the release image the static timing proofs describe, so for one the tests marked
     release_image are deselected;
  5. in one OpenOCD session through interface/stlink.cfg and target/stm32g0x.cfg: halts the core,
     dumps the counter log's region, programs the image and verifies it (`program <elf> verify`),
     dumps the region again and reads wlj_fw_id back, all with the new image still halted, so it
     has not yet run and has not yet recorded its identity in the log (counter_log.h, R3);
  6. requires the two dumps to be byte-identical and the read-back identity to be this build's;
  7. prints the decoded log, the revolutions and the last firmware to boot, and starts the image
     (`reset run`).

The versions: a release is <M>.<m>.<p>+<hash7> from the one fw-v<M>.<m>.<p> tag at HEAD, at the
release's policy generation (wl_xreward.supervisor.POLICY_GENERATION); a development build is
0.0.0-dev+<hash7>, with .dirty when the tree has uncommitted changes, at generation 0; a bench
(debug) image is a development build with .debug appended, also at generation 0, and never a
release.

WHAT IT NEVER DOES: mass-erase, erase a sector or an address range, or write the counter log's
pages (juicer.ld's __counter_log_start to __counter_log_end, pages 30-31). `program` runs
`flash write_image erase`, which erases every sector its sections span, the gaps between them
included (OpenOCD user's guide, `flash write_image`), so step 3 requires the whole image to lie
below the log. The only way to erase the log is by hand, and the README gives it, with its
cost: the revolution count goes to 0. Nor does it flash an image whose tests it has not seen
pass (step 4).

Every failure prints one plain sentence and what to do, and exits with status 2.
"""
from __future__ import annotations

import argparse
import datetime
import re
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

TOOLS_DIR = Path(__file__).resolve().parent
FIRMWARE = TOOLS_DIR.parent
REPO = FIRMWARE.parent
for _p in (str(REPO), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from counter_log import (PAGE_SIZE, PAGES, RECORD_BYTES, TYPE_HEADER,  # noqa: E402
                         TYPE_REVS, crc16, decode_counter_log)
from wl_xreward.supervisor import POLICY_GENERATION  # noqa: E402

LDSCRIPT = FIRMWARE / "platform" / "g030" / "juicer.ld"
DEFAULT_BUILD = FIRMWARE / "build"
# Evidence of a counter log flash.py would not start an image over: outside build/, so that
# `make -C firmware clean` never deletes it (Task 16 re-review 2, R2-M1), and git-ignored.
EVIDENCE_DIR = FIRMWARE / "log-dumps"
OPENOCD_CONFIG = ("interface/stlink.cfg", "target/stm32g0x.cfg")
INSTALL_OPENOCD = "on macOS `brew install open-ocd`, on Debian or Ubuntu `sudo apt install openocd`"
TOOLCHAIN = ("make", "arm-none-eabi-gcc", "arm-none-eabi-nm", "arm-none-eabi-readelf",
             "arm-none-eabi-objdump", "arm-none-eabi-objcopy", "arm-none-eabi-size")
# Step 4, the tests that must pass on the image before it is flashed (ruling F-R36).
IMAGE_TESTS = REPO / "tests" / "test_firmware_build.py"
FINGERPRINT_TEST = (f"{REPO / 'tests' / 'test_c_core_tick.py'}"
                    "::test_the_policy_fingerprint_matches_the_recorded_generation")
# ...and the C core replaying the fingerprint's inputs (final re-review RM-3): without it a
# change made only in C passes both gates, since the fingerprint test runs the Python oracle.
FINGERPRINT_REPLAY_TEST = (f"{REPO / 'tests' / 'test_c_core_tick.py'}"
                           "::test_the_fingerprint_inputs_replay_and_reach_arming")
REQUIRE_TOOLCHAINS = "WLJ_REQUIRE_TOOLCHAINS"   # tests/toolchains.py: a missing one fails
HANDED_OFF_BUILD = "WLJ_FIRMWARE_BUILD"         # tests/test_firmware_build.py reads this build
MAKE_OUTPUT = "make-output.txt"                 # make's output, beside the image, for the tests
INSTALL_PYTEST = "`python3 -m pip install -e '.[dev]'` in the repository"
RELEASE_TAG = re.compile(r"fw-v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
# counter_log.h packs the version as major<<16 | minor<<8 | patch; a larger part saturates there.
SEMVER_LIMITS = (0xFFFF, 0xFF, 0xFF)
FW_ID_PREFIX = b"WLJFW1:"          # main.c's WLJ_FW_ID_PREFIX
EXIT_FAILURE = 2
DEV_BANNER = ("DEVELOPMENT BUILD, generation 0. Every frame this image announces carries "
              "generation 0, and every record armed by it is flagged generation 0: an untagged "
              "build, not a release.")
DEBUG_BANNER = ("BENCH IMAGE (WLJ_DEBUG=1), NEVER WITH AN ANIMAL. It carries the bench hooks "
                "wlj_debug_hang and wlj_debug_stall_ms, which anything on SWD can write to hang "
                "or stall the supervisor, and toggles PD0. It is a development build at "
                "generation 0, for parent spec Sec.12's bench rows only; flash a release (or "
                "--dev) before the box is used.")
IWDG_CONTROLS = {
    # the Makefile's negative controls, which need WLJ_DEBUG=1 (firmware/Makefile, iwdg.c)
    "no-unlock": ("WLJ_DEBUG_IWDG_NO_UNLOCK", "PR and RLR stay locked, so the IWDG refuses to "
                  "start: this image NEVER ARMS and resets about every 0.5 s."),
    "long": ("WLJ_DEBUG_IWDG_LONG", "RL 92 instead of 66: a watchdog timeout of 87-101 ms "
             "instead of 63-73 ms, so a hang is caught later than the design allows."),
}
DEBUG_FLAGS = ("WLJ_DEBUG", "WLJ_DEBUG_IWDG_NO_UNLOCK", "WLJ_DEBUG_IWDG_LONG")


class Refusal(Exception):
    """A failure flash.py reports in plain words: what happened, and what to do."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class RepoState(NamedTuple):
    dirty: bool                      # tracked changes, or untracked files under firmware/
    head: str                        # HEAD's hash; its first 7 characters name the build
    tags_at_head: tuple[str, ...]


class Gate(NamedTuple):
    """A pytest run that must pass, with no failure, error or skip, before anything is flashed."""
    what: str
    argv: list[str]
    report: Path                     # pytest's JUnit XML, the counts flash.py reads
    refusal: str                     # the plain words when it does not pass; {summary} filled in


class Layout(NamedTuple):
    """The addresses flash.py reads and checks, from juicer.ld."""
    log_start: int                   # __counter_log_start
    log_end: int                     # __counter_log_end
    fw_id_addr: int                  # WLJ_FW_ID_ADDR, where wlj_fw_id sits
    fw_id_size: int                  # WLJ_FW_ID_SIZE, its slot


@dataclass(frozen=True)
class FlashPlan:
    version: str
    generation: int
    make_args: list[str]
    openocd: list[list[str]]         # the sessions, in order: flash and check, then start
    elf: Path
    build_id: Path                   # the image's copy of wlj_build_id.h
    dump_dir: Path                   # this run's dumps, overwritten by the next run
    layout: Layout
    debug: dict[str, int]            # DEBUG_FLAGS, as the build sets them and check_image expects
    iwdg_control: str | None = None
    evidence_dir: Path = EVIDENCE_DIR   # kept dumps, never overwritten or cleaned
    gates: tuple[Gate, ...] = ()        # step 4, in order

    @property
    def make_output(self) -> Path:
        return self.elf.parent / MAKE_OUTPUT

    @property
    def log_before(self) -> Path:
        return self.dump_dir / "log-before.bin"

    @property
    def log_after(self) -> Path:
        return self.dump_dir / "log-after.bin"

    @property
    def fw_id(self) -> Path:
        return self.dump_dir / "fw-id.bin"


# ---------------------------------------------------------------------------------------------
# The plan: pure, from the repository's state and juicer.ld
# ---------------------------------------------------------------------------------------------

def _size(number: str, unit: str) -> int:
    return int(number, 0) * {"": 1, "K": 1024, "M": 1024 * 1024}[unit]


def linker_layout(ldscript: Path = LDSCRIPT) -> Layout:
    """The counter log's region and wlj_fw_id's slot, read from juicer.ld (Task 13), the same
    definitions the linker evaluates for __counter_log_start and __counter_log_end. After the
    build, check_image holds the linked image's symbols to these."""
    text = re.sub(r"/\*.*?\*/", "", ldscript.read_text(), flags=re.S)
    region = re.search(r"\bCOUNTER_LOG\s*\([^)]*\)\s*:\s*ORIGIN\s*=\s*(0x[0-9A-Fa-f]+)\s*,"
                       r"\s*LENGTH\s*=\s*(\d+)\s*([KM]?)", text)
    start = re.search(r"\b__counter_log_start\s*=\s*ORIGIN\(COUNTER_LOG\)\s*;", text)
    end = re.search(r"\b__counter_log_end\s*=\s*ORIGIN\(COUNTER_LOG\)\s*\+\s*"
                    r"LENGTH\(COUNTER_LOG\)\s*;", text)
    fw_addr = re.search(r"\bWLJ_FW_ID_ADDR\s*=\s*(0x[0-9A-Fa-f]+)\s*;", text)
    fw_size = re.search(r"\bWLJ_FW_ID_SIZE\s*=\s*(\d+)\s*;", text)
    if not (region and start and end and fw_addr and fw_size):
        raise Refusal(f"{ldscript.name} no longer defines the counter log or wlj_fw_id's slot "
                      "the way flash.py reads them, so it cannot tell which pages to protect. "
                      "Update linker_layout in firmware/tools/flash.py to match it, then run "
                      "again.")
    origin, length = int(region[1], 16), _size(region[2], region[3])
    if length != PAGES * PAGE_SIZE:
        raise Refusal(f"{ldscript.name}'s counter log is {length} bytes, but the log's format "
                      f"(firmware/tools/counter_log.py) is {PAGES} pages of {PAGE_SIZE}. Make "
                      "the two agree, then run again.")
    return Layout(origin, origin + length, int(fw_addr[1], 16), int(fw_size[1]))


def _version(state: RepoState, dev: bool) -> tuple[str, int]:
    hash7 = state.head[:7]
    if dev:
        return f"0.0.0-dev+{hash7}{'.dirty' if state.dirty else ''}", 0
    if state.dirty:
        raise Refusal("The tree has uncommitted changes, and a release is built only from a "
                      "clean, tagged commit. Commit or discard them, or flash a development "
                      "build with --dev.")
    tags = [t for t in state.tags_at_head if t.startswith("fw-v")]
    if not tags:
        raise Refusal("HEAD has no release tag (fw-v<M>.<m>.<p>). Tag the commit, for example "
                      "`git tag fw-v1.0.0`, or flash a development build with --dev.")
    if len(tags) > 1:
        raise Refusal(f"HEAD has more than one release tag ({', '.join(sorted(tags))}), so its "
                      "version is ambiguous. Delete all but one, then run again.")
    m = RELEASE_TAG.fullmatch(tags[0])
    if not m or any(int(p) > cap for p, cap in zip(m.groups(), SEMVER_LIMITS)):
        raise Refusal(f"The tag {tags[0]} is not a release tag fw-v<M>.<m>.<p> (M at most "
                      "65535, m and p at most 255). Replace it with one that is, then run "
                      "again.")
    return f"{m[1]}.{m[2]}.{m[3]}+{hash7}", POLICY_GENERATION


def _pytest(report: Path, env: dict[str, str], *args: str) -> list[str]:
    """A pytest run as one command line, its environment named on it (so the dry run prints it
    whole), from the interpreter running flash.py."""
    return ["env", *(f"{k}={v}" for k, v in env.items()), sys.executable, "-m", "pytest", "-q",
            "-p", "no:cacheprovider", "-rfEs", f"--junitxml={report}", *args]


def _gates(build_dir: Path, generation: int, debug: bool, release: bool) -> tuple[Gate, ...]:
    """Step 4 (ruling F-R36): for a release, the policy fingerprint; for every image, the image's
    own tests, run on this build (WLJ_FIRMWARE_BUILD) with every toolchain required."""
    reports = build_dir / "flash"
    gates = []
    if release:
        gates.append(Gate(
            "the policy fingerprint",
            _pytest(reports / "gate-fingerprint.xml", {REQUIRE_TOOLCHAINS: "1"}, FINGERPRINT_TEST,
                    FINGERPRINT_REPLAY_TEST),
            reports / "gate-fingerprint.xml",
            "The policy-fingerprint tests did not pass ({summary}): the arming policy, in Python "
            f"or in the C core, no longer matches the fingerprint recorded for generation "
            f"{generation}, so this release would announce a generation its behaviour is not, and "
            "nothing was flashed. If only the C core disagrees, fix the C core; if the policy "
            "changed on purpose, bump the policy generation as firmware/README.md's \"Bumping the "
            "policy generation\" says, then tag and run again."))
    # A bench image carries the hang hook, which wcet.py refuses, so the static timing proofs
    # (marked release_image) describe the release image, not it: they are deselected, never
    # skipped. Everything else in the file runs on it.
    select = "not release_image" if debug else ""
    gates.append(Gate(
        "the image's own tests (tests/test_firmware_build.py)",
        _pytest(reports / "gate-image.xml",
                {REQUIRE_TOOLCHAINS: "1", HANDED_OFF_BUILD: str(build_dir)},
                "-n", "8", "-m", select, str(IMAGE_TESTS)),
        reports / "gate-image.xml",
        "The image's own tests (tests/test_firmware_build.py) did not all pass on the image just "
        "built ({summary}), so nothing was flashed. Fix what pytest's last lines above name (a "
        "skip, or a failure that names WLJ_REQUIRE_TOOLCHAINS, means a tool is missing: install "
        "it), then run flash.py again."))
    return tuple(gates)


def _tcl(path: Path) -> str:
    """A path as one Tcl word for an OpenOCD -c command."""
    return "{" + str(path) + "}"


def plan_flash(state: RepoState, dev: bool, build_dir: Path = DEFAULT_BUILD,
               layout: Layout | None = None, debug: bool = False,
               iwdg_control: str | None = None,
               evidence_dir: Path = EVIDENCE_DIR) -> FlashPlan:
    """What a flash of this tree does. Raises Refusal when a release cannot be built from it, or
    when a bench image is asked for as a release (a debug image is always generation 0)."""
    if iwdg_control is not None and not debug:
        raise Refusal("--iwdg-control builds an IWDG negative control, which needs a bench "
                      "image. Add --debug, or drop --iwdg-control.")
    if iwdg_control is not None and iwdg_control not in IWDG_CONTROLS:
        raise Refusal(f"--iwdg-control must be one of {', '.join(IWDG_CONTROLS)}. Choose one, "
                      "then run again.")
    if debug and not dev:
        raise Refusal("A bench (debug) image is never a release: it is always a development "
                      "build at generation 0. Use --debug alone, which implies --dev.")
    version, generation = _version(state, dev)
    if debug:
        version += ".debug"
    flags = {name: 0 for name in DEBUG_FLAGS}
    if debug:
        flags["WLJ_DEBUG"] = 1
        if iwdg_control:
            flags[IWDG_CONTROLS[iwdg_control][0]] = 1
    layout = layout or linker_layout(LDSCRIPT)
    build_dir = Path(build_dir)
    target = build_dir / "target"
    elf, dump_dir = target / "juicer.elf", build_dir / "flash"
    make_args = ["make", "-C", str(FIRMWARE), "target", f"BUILD={build_dir}",
                 f"WLJ_FW_VERSION={version}", f"WLJ_BUILD_GENERATION={generation}",
                 *(f"{name}={value}" for name, value in flags.items())]
    head = ["openocd", "-f", OPENOCD_CONFIG[0], "-f", OPENOCD_CONFIG[1]]
    log = f"{layout.log_start:#010x} {layout.log_end - layout.log_start}"
    plan = FlashPlan(version, generation, make_args, [], elf, target / "wlj_build_id.h",
                     dump_dir, layout, flags, iwdg_control, Path(evidence_dir),
                     _gates(build_dir, generation, debug, release=not dev))
    plan.openocd.extend([
        head + ["-c", "init", "-c", "reset halt",
                "-c", f"dump_image {_tcl(plan.log_before)} {log}",
                "-c", f"program {_tcl(elf)} verify",
                "-c", f"dump_image {_tcl(plan.log_after)} {log}",
                "-c", f"dump_image {_tcl(plan.fw_id)} {layout.fw_id_addr:#010x} "
                      f"{layout.fw_id_size}",
                "-c", "shutdown"],
        head + ["-c", "init", "-c", "reset run", "-c", "shutdown"],
    ])
    return plan


# ---------------------------------------------------------------------------------------------
# The run: everything that touches the tree, the tools or the probe goes through Tools
# ---------------------------------------------------------------------------------------------

def _run(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, cwd=REPO)


def _git_state(run: Callable[[list[str]], subprocess.CompletedProcess]) -> RepoState:
    head = run(["git", "-C", str(REPO), "rev-parse", "--short=7", "HEAD"])
    if head.returncode != 0:
        raise Refusal("flash.py must run from a git checkout of wl-xreward, which names the "
                      "build. Clone the repository, then run it there.")
    tracked = run(["git", "-C", str(REPO), "diff", "--quiet", "HEAD", "--"]).returncode != 0
    # The Makefile compiles every .c under firmware/, so an untracked one is a change too.
    untracked = run(["git", "-C", str(REPO), "ls-files", "--others", "--exclude-standard",
                     "--", "firmware"]).stdout.strip()
    tags = run(["git", "-C", str(REPO), "tag", "--points-at", "HEAD"]).stdout.split()
    return RepoState(tracked or bool(untracked), head.stdout.strip(), tuple(tags))


def _ask(prompt: str) -> str:
    return input(prompt)


@dataclass
class Tools:
    run: Callable[[list[str]], subprocess.CompletedProcess] = _run
    which: Callable[[str], str | None] = shutil.which
    ask: Callable[[str], str] = _ask
    repo_state: Callable[[], RepoState] | None = None

    def state(self) -> RepoState:
        return self.repo_state() if self.repo_state else _git_state(self.run)


def _tail(result: subprocess.CompletedProcess, lines: int = 15) -> str:
    out = ((result.stdout or "") + (result.stderr or "")).strip().splitlines()
    return "\n".join(out[-lines:])


def _symbols(tools: Tools, elf: Path) -> dict[str, tuple[int, int]]:
    """arm-none-eabi-nm -S: name -> (address, size)."""
    table = {}
    for line in tools.run(["arm-none-eabi-nm", "-S", str(elf)]).stdout.splitlines():
        parts = line.split()
        if len(parts) == 4:
            table[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
        elif len(parts) == 3:
            table[parts[2]] = (int(parts[0], 16), 0)
    return table


def _loads(tools: Tools, elf: Path) -> list[tuple[int, int]]:
    """The (physical address, file size) of each LOAD segment: what `program` writes."""
    found = []
    for line in tools.run(["arm-none-eabi-readelf", "-lW", str(elf)]).stdout.splitlines():
        parts = line.split()
        if parts[:1] == ["LOAD"] and len(parts) >= 6:
            found.append((int(parts[3], 16), int(parts[4], 16)))
    return found


def check_image(plan: FlashPlan, tools: Tools) -> None:
    """The built image is the one planned, and programming it cannot touch the counter log."""
    lay = plan.layout
    if not plan.elf.exists() or not plan.build_id.exists():
        raise Refusal(f"The build reported success but left no image at {plan.elf}. Run "
                      "`make -C firmware clean`, then flash.py again.")
    header = plan.build_id.read_text()
    wanted = [f'#define WLJ_FW_VERSION "{plan.version}"',
              f"#define WLJ_BUILD_GENERATION {plan.generation}u",
              *(f"#define {name} {value}" for name, value in plan.debug.items())]
    if not all(line in header.splitlines() for line in wanted):
        raise Refusal("The image built is not the one planned (its wlj_build_id.h names "
                      "another version, generation or debug setting). Run `make -C firmware "
                      "clean`, then flash.py again; nothing was flashed.")
    sym = _symbols(tools, plan.elf)
    linked = (sym.get("__counter_log_start", (None,))[0], sym.get("__counter_log_end", (None,))[0])
    if linked != (lay.log_start, lay.log_end):
        raise Refusal("The image's __counter_log_start and __counter_log_end are not the pages "
                      "flash.py protects (juicer.ld as flash.py reads it). Make linker_layout "
                      "in flash.py agree with juicer.ld, then run again; nothing was flashed.")
    addr, size = sym.get("wlj_fw_id", (None, 0))
    if addr != lay.fw_id_addr or not 0 < size <= lay.fw_id_size:
        raise Refusal("The image's wlj_fw_id is not at juicer.ld's WLJ_FW_ID_ADDR, so its "
                      "version cannot be read back. Fix juicer.ld or main.c, then run again; "
                      "nothing was flashed.")
    loads = [(a, n) for a, n in _loads(tools, plan.elf) if n > 0]
    if not loads:
        raise Refusal("arm-none-eabi-readelf found nothing to load in the image, so flash.py "
                      "cannot check it. Rebuild with `make -C firmware clean`, then run again.")
    # `program` erases every sector its sections span, the gaps between them included (OpenOCD
    # user's guide, `flash write_image`), so the whole image must lie below the log: a segment
    # above it would erase the log without overlapping it (Task 16 review 1, I-1).
    for a, n in loads:
        if a + n > lay.log_start:
            raise Refusal("The image reaches into or past the counter log's pages, and "
                          "programming it would erase the revolution count. Shrink the image "
                          "or fix juicer.ld; nothing was flashed.")


def _banners(plan: FlashPlan) -> list[str]:
    if plan.debug["WLJ_DEBUG"]:
        found = [DEBUG_BANNER]
        if plan.iwdg_control:
            found.append(f"IWDG NEGATIVE CONTROL ({plan.iwdg_control}): "
                         f"{IWDG_CONTROLS[plan.iwdg_control][1]}")
        return found
    return [DEV_BANNER] if plan.generation == 0 else []


def _print_header(plan: FlashPlan) -> None:
    kind = ("bench (debug)" if plan.debug["WLJ_DEBUG"] else
            "development" if plan.generation == 0 else "release")
    print(f"flash.py: {kind} build {plan.version}, generation {plan.generation}")
    for banner in _banners(plan):
        print(banner)


def _print_plan(plan: FlashPlan) -> None:
    lay = plan.layout
    print(f"counter log: {lay.log_start:#010x}-{lay.log_end - 1:#010x} (juicer.ld's "
          "__counter_log_start/__counter_log_end), dumped before and after, never written")
    print(f"wlj_fw_id: {lay.fw_id_size} bytes at {lay.fw_id_addr:#010x}, read back after "
          "programming")
    print("1. check that openocd is on PATH")
    print("2. confirm that no animal is connected to the reward line")
    print(f"3. build: {shlex.join(plan.make_args)}")
    print("   then check the image: its version, generation and debug flags; the log's "
          "symbols; every loaded segment ending at or below the log")
    print("4. test the image just built, and refuse on any failure, error or skip:")
    for gate in plan.gates:
        print(f"   {gate.what}: {shlex.join(gate.argv)}")
    if plan.debug["WLJ_DEBUG"]:
        print("   (a bench image: the release-image timing proofs, marked release_image, are "
              "deselected)")
    print(f"5. flash and check, the new image halted: {shlex.join(plan.openocd[0])}")
    print("6. require log-before.bin == log-after.bin, byte for byte, and wlj_fw_id == "
          f"{(FW_ID_PREFIX + plan.version.encode()).decode()}")
    print("7. print the decoded log, then start the image: " + shlex.join(plan.openocd[1]))


def _junit_counts(path: Path) -> dict[str, int] | None:
    """tests, failures, errors and skipped from pytest's JUnit XML; None if there is none."""
    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError):
        return None
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if not suites:
        return None
    return {k: sum(int(s.get(k, 0)) for s in suites)
            for k in ("tests", "failures", "errors", "skipped")}


def _run_gate(gate: Gate, tools: Tools) -> None:
    """Step 4: one pytest run, which must leave a report of at least one test and no failure,
    error or skip (a skip is a test that did not run, and so proves nothing about the image)."""
    gate.report.parent.mkdir(parents=True, exist_ok=True)
    gate.report.unlink(missing_ok=True)
    print(f"testing {gate.what} ...")
    result = tools.run(gate.argv)
    counts = _junit_counts(gate.report)
    if counts is None:
        print(_tail(result), file=sys.stderr)
        raise Refusal(f"The tests that must pass before a flash could not run ({gate.what}: "
                      f"pytest left no report, and its last lines are above), so nothing was "
                      f"flashed. Install pytest and pytest-xdist, {INSTALL_PYTEST}, then run "
                      f"flash.py again.")
    passed = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    if (result.returncode != 0 or passed <= 0 or counts["failures"] or counts["errors"]
            or counts["skipped"]):
        print(_tail(result), file=sys.stderr)
        summary = (f"{passed} passed, {counts['failures']} failed, {counts['errors']} errors, "
                   f"{counts['skipped']} skipped")
        raise Refusal(gate.refusal.format(summary=summary))
    print(f"  {passed} passed")


def _records(region: bytes, page: int) -> dict[int, tuple[int, int] | None]:
    """Every non-erased slot of a page: slot -> (type, value) when valid (the seq and the check
    hold, as counter_log.h's MOUNT reads them), None when not (torn, a pad, corrupt)."""
    found = {}
    for slot in range(PAGE_SIZE // RECORD_BYTES):
        at = page * PAGE_SIZE + slot * RECORD_BYTES
        b = region[at:at + RECORD_BYTES]
        if b == b"\xff" * RECORD_BYTES:
            continue
        valid = (len(b) == RECORD_BYTES and b[5] == slot % 256
                 and crc16(b[:6]) == int.from_bytes(b[6:8], "little"))
        found[slot] = (b[4], int.from_bytes(b[:4], "little")) if valid else None
    return found


def _headers(region: bytes) -> dict[int, int]:
    """page -> generation, for each page whose slot 0 is a valid header."""
    found = {}
    for page in range(PAGES):
        rec = _records(region, page).get(0)
        if rec is not None and rec[0] == TYPE_HEADER:
            found[page] = rec[1]
    return found


def _has_a_valid_header(region: bytes) -> bool:
    return bool(_headers(region))


def _higher_count_on_a_headerless_page(region: bytes) -> int | None:
    """The highest valid R on a page without a valid header, when it is above the count the image
    will mount, or None (Task 16 re-review 2, R2-I1). The firmware mounts the page with a valid
    header and, when that page is full, its first append rolls over onto the other page and
    erases it; a newer page whose header went bad would take its higher count with it.

    One record is exempt: a torn rollover leaves the new page with the R it copies into slot 1
    (then S and G) and no header, because the header is written last. That R is the append in
    flight, which counter_log.h allows a cut to lose. So a headerless page whose only valid R is
    in slot 1 is normal; a page with any other valid R above the mounted count is not."""
    mounted = decode_counter_log(region).revs
    headers = _headers(region)
    worst = None
    for page in range(PAGES):
        if page in headers:
            continue
        revs = {slot: rec[1] for slot, rec in _records(region, page).items()
                if rec is not None and rec[0] == TYPE_REVS}
        if set(revs) == {1}:
            continue
        higher = [v for v in revs.values() if v > mounted]
        if higher and (worst is None or max(higher) > worst):
            worst = max(higher)
    return worst


def _counts_unreadable(region: bytes) -> bool:
    """The mounted page holds slots past its header that are neither erased, nor a guard pad
    (all zeros), nor the last non-erased slot (which may be a torn append in flight), that do not
    read; and no valid R at all: the count shown is a fallback (Task 16 re-review 2, R2-M2)."""
    headers = _headers(region)
    if not headers:
        return False
    page = max(sorted(headers), key=lambda p: headers[p])
    records = _records(region, page)
    if any(rec is not None and rec[0] == TYPE_REVS for rec in records.values()):
        return False
    last = max(records)
    for slot, rec in records.items():
        at = page * PAGE_SIZE + slot * RECORD_BYTES
        if (slot != 0 and rec is None and slot != last
                and region[at:at + RECORD_BYTES] != bytes(RECORD_BYTES)):
            return True
    return False


def _keep(plan: FlashPlan, data: bytes, what: str) -> Path:
    """A dump under a name no later run overwrites, outside build/ (R2-M1)."""
    plan.evidence_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = plan.evidence_dir / f"{what}-{stamp}.bin"
    n = 1
    while path.exists():
        n += 1
        path = plan.evidence_dir / f"{what}-{stamp}-{n}.bin"
    path.write_bytes(data)
    return path


def _describe(region: bytes) -> str:
    contents = decode_counter_log(region)
    if contents.fw is None:
        fw = "unknown (none recorded)"
    else:
        semver, git = contents.fw
        fw = f"{semver >> 16}.{semver >> 8 & 0xFF}.{semver & 0xFF}+{git:07x}"
    return f"revolutions {contents.revs}; last firmware to boot {fw}"


def _complete(path: Path, size: int) -> bool:
    """A dump OpenOCD finished. dump_image creates its file before it reads, so a read that fails
    leaves a partial file: existence alone says nothing (Task 16 review 1, M-2)."""
    return path.exists() and path.stat().st_size == size


def _session_failure(plan: FlashPlan, session: subprocess.CompletedProcess) -> str | None:
    """None when the flash session completed every step; otherwise the plain refusal for the step
    it stopped at, from the dumps' sizes and OpenOCD's own `program` messages."""
    region = plan.layout.log_end - plan.layout.log_start
    before = _complete(plan.log_before, region)
    after = _complete(plan.log_after, region)
    fw_id = _complete(plan.fw_id, plan.layout.fw_id_size)
    output = (session.stdout or "") + (session.stderr or "")
    verified = "** Verified OK **" in output
    if session.returncode == 0 and before and after and fw_id:
        return None
    if not verified and not before:
        return ("OpenOCD could not reach the MCU or read the counter log, so nothing was "
                "written. Check the ST-Link's wiring and that the box is on and powered from "
                "its battery (firmware/README.md, Wiring), then run again.")
    if not verified:
        return ("Programming failed or did not verify, so the image in flash may be incomplete. "
                "Do not connect an animal; check the wiring, then run flash.py again.")
    if not (before and after):
        return ("The image was programmed and verified, but a dump of the counter log is "
                "incomplete, so flash.py cannot show the log unchanged. Do not use the box; run "
                "flash.py again, which dumps and compares again.")
    if not fw_id:
        return ("OpenOCD failed while reading the version back after programming. Run "
                "flash.py again before the box is used.")
    return ("OpenOCD reported an error after every step had completed. Run flash.py again "
            "before the box is used.")


def flash(args: argparse.Namespace, tools: Tools, build_dir: Path,
          evidence_dir: Path = EVIDENCE_DIR) -> int:
    plan = plan_flash(tools.state(), args.dev, build_dir, debug=args.debug,
                      iwdg_control=args.iwdg_control, evidence_dir=evidence_dir)
    _print_header(plan)
    openocd = tools.which("openocd")
    if args.dry_run:
        _print_plan(plan)
        # The dry run touches no probe and runs no tool, so a missing OpenOCD does not stop it;
        # it says so, because a real run would stop there.
        if openocd is None:
            print(f"note: openocd is not on PATH, so a real run would stop at step 1. Install "
                  f"it: {INSTALL_OPENOCD}.")
        print("dry run: nothing was built or flashed.")
        return 0

    # 1
    if openocd is None:
        raise Refusal(f"OpenOCD is not installed (openocd is not on PATH). Install it, "
                      f"{INSTALL_OPENOCD}, then run flash.py again.")
    missing = [t for t in TOOLCHAIN if tools.which(t) is None]
    if missing:
        raise Refusal(f"The build tools are missing ({', '.join(missing)} not on PATH). Install "
                      "make and the Arm GNU Toolchain (wl.yaml's third_party), then run again.")
    # 2
    if not args.yes:
        print("The reset that halts the MCU withdraws ARM, mid-dose if a dose is running, and "
              "after a first programming the MCU runs ST's boot loader until a power cycle. So "
              "no animal may be connected to the reward line.")
        try:
            answer = tools.ask("Is the reward line disconnected from every animal? Type yes: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "yes":
            raise Refusal("Not confirmed, so nothing was built or flashed. Disconnect the reward "
                          "line from every animal, then run again and type yes.")
    # 3
    print("building ...")
    built = tools.run(plan.make_args)
    if built.returncode != 0:
        print(_tail(built), file=sys.stderr)
        raise Refusal("The build failed (make's last lines are above), so nothing was flashed. "
                      "Fix the error, then run flash.py again.")
    check_image(plan, tools)
    # 4: the image's own tests, on this image, before any OpenOCD session (ruling F-R36)
    plan.make_output.write_text((built.stdout or "") + (built.stderr or ""))
    for gate in plan.gates:
        _run_gate(gate, tools)
    # 5
    plan.dump_dir.mkdir(parents=True, exist_ok=True)
    for stale in (plan.log_before, plan.log_after, plan.fw_id):
        stale.unlink(missing_ok=True)
    print("flashing ...")
    session = tools.run(plan.openocd[0])
    failure = _session_failure(plan, session)
    if failure:
        print(_tail(session), file=sys.stderr)
        raise Refusal(failure)
    # 6
    before, after = plan.log_before.read_bytes(), plan.log_after.read_bytes()
    if before != after:
        kept_before = _keep(plan, before, "log-changed-before")
        kept_after = _keep(plan, after, "log-changed-after")
        raise Refusal(f"The counter log changed during flashing, so the revolution count may "
                      f"not be the one stored before. Do not use the box: both dumps are kept, "
                      f"{kept_before} (the count as it was) and {kept_after}, where no later "
                      f"run or `make clean` removes them; report them.")
    readback = plan.fw_id.read_bytes().split(b"\0", 1)[0]
    expected = FW_ID_PREFIX + plan.version.encode()
    if readback != expected:
        raise Refusal(f"The version read back from the MCU ({readback.decode(errors='replace')}) "
                      f"does not match the one built ({expected.decode()}). Run flash.py "
                      "again; if it repeats, check that the probe is on this box.")
    # 7 (both dumps are the region's full size here, so the decode cannot refuse their length).
    # A region that holds data but no valid header on either page decodes as a fresh chip's,
    # but it is not one: the image's first boot would roll the log over and erase it, the count
    # and the evidence with it. So it is never started from here (Task 16 re-review 1, R-I1;
    # ruling F-R31): the dump is kept, and the recovery is the operator's decision.
    if before != b"\xff" * len(before) and not _has_a_valid_header(before):
        kept = _keep(plan, before, "log-unreadable")
        raise Refusal(f"The counter log holds data but neither page has a valid header, so its "
                      f"revolution count cannot be read, and the new image, flashed and verified, "
                      f"was NOT started because its first boot would erase the log. The log is "
                      f"kept at {kept}, where no later run or `make clean` removes it: leave the "
                      f"box halted or switch it off and keep it off, report the dump, and only "
                      f"then decide on the recovery in firmware/README.md, which resets the "
                      f"count to 0.")
    # A newer page whose header went bad, beside an older page that still has one: the image
    # would mount the older, lower count, and its first rollover would erase the newer page
    # (Task 16 re-review 2, R2-I1; ruling F-R32). The same refusal as above.
    higher = _higher_count_on_a_headerless_page(before)
    if higher is not None:
        mounted = decode_counter_log(before).revs
        kept = _keep(plan, before, "log-header-lost")
        raise Refusal(f"The counter log holds a higher count ({higher} revolutions) on a page "
                      f"whose header is unreadable than the one the image would mount "
                      f"({mounted}), and the new image, flashed and verified, was NOT started "
                      f"because a rollover would erase that page. The log is kept at {kept}, "
                      f"where no later run or `make clean` removes it: leave the box halted or "
                      f"switch it off and keep it off, report the dump, and only then decide "
                      f"on the recovery in firmware/README.md, which resets the count to 0.")
    if _counts_unreadable(before):
        kept = _keep(plan, before, "log-counts-unreadable")
        print(f"warning: the counter log's current page holds records that do not read and no "
              f"readable revolution count, so the count below is a fallback and may be lower "
              f"than the box's true count. The dump is kept at {kept}; report it.")
    print(f"counter log unchanged: {_describe(before)}")
    print("(the new image records its own identity in the log when it first boots)")
    started = tools.run(plan.openocd[1])
    if started.returncode != 0:
        print(_tail(started), file=sys.stderr)
        raise Refusal("The image is flashed and verified, but OpenOCD could not start it. "
                      "Switch the box off and on again to start it.")
    print(f"flashed {plan.version}, generation {plan.generation}: verified, read back, the "
          "counter log untouched.")
    for banner in _banners(plan):
        print(banner)
    print("If this was the MCU's first programming, switch the box off and on: until a power-on "
          "reset it runs ST's boot loader, and the witness reads FAULT (firmware/README.md).")
    return 0


def main(argv: list[str] | None = None, tools: Tools | None = None,
         build_dir: Path = DEFAULT_BUILD, evidence_dir: Path = EVIDENCE_DIR) -> int:
    parser = argparse.ArgumentParser(
        prog="flash.py", description="Build, flash, verify and read back the supervisor "
        "firmware over an ST-Link. It never erases the counter log.")
    parser.add_argument("--dev", action="store_true",
                        help="a development build of any tree, announced as generation 0")
    parser.add_argument("--debug", action="store_true",
                        help="a bench image (WLJ_DEBUG=1); implies --dev, always generation 0")
    parser.add_argument("--iwdg-control", choices=sorted(IWDG_CONTROLS),
                        help="with --debug only: build one of the IWDG negative controls")
    parser.add_argument("--yes", action="store_true",
                        help="skip the question about the reward line")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan; build and flash nothing")
    args = parser.parse_args(argv)
    args.dev = args.dev or args.debug     # a bench image is always a development build
    try:
        return flash(args, tools or Tools(), build_dir, evidence_dir)
    except Refusal as refusal:
        print(f"flash.py: {refusal.message}", file=sys.stderr)
    except KeyboardInterrupt:
        print("flash.py: stopped. If it stopped while programming, the image may be incomplete: "
              "run flash.py again before the box is used.", file=sys.stderr)
    except Exception as error:  # every failure is plain, a bug in this script included
        print(f"flash.py: an unexpected error stopped it ({type(error).__name__}: {error}). "
              "Nothing after the last step printed above was done; run it again, and report "
              "this line if it repeats.", file=sys.stderr)
    return EXIT_FAILURE


if __name__ == "__main__":
    sys.exit(main())
