#!/usr/bin/env python3
"""Flash the supervisor firmware: one guarded command (plan 2026-11-07 Task 16).

    python3 firmware/tools/flash.py              a release: a clean tree, one fw-v<M>.<m>.<p> tag
    python3 firmware/tools/flash.py --dev        a development build, announced as generation 0
    python3 firmware/tools/flash.py --dry-run    print what it would do; build and flash nothing
    python3 firmware/tools/flash.py --yes        skip the question about the reward line

WHAT IT DOES, in order (firmware/README.md, "Flashing"):

  1. checks that OpenOCD is on PATH;
  2. asks you to confirm that no animal is connected to the reward line: while the core is
     halted, ARM_SW holds its last level;
  3. builds the image (`make -C firmware target`) with the version and generation below, and
     checks what it built: the version, the generation and no debug hooks in wlj_build_id.h, the
     counter log's symbols where juicer.ld puts them, and nothing loaded into the log's pages;
  4. in one OpenOCD session through interface/stlink.cfg and target/stm32g0x.cfg: halts the core,
     dumps the counter log's region, programs the image and verifies it (`program <elf> verify`),
     dumps the region again and reads wlj_fw_id back, all with the new image still halted, so it
     has not yet run and has not yet recorded its identity in the log (counter_log.h, R3);
  5. requires the two dumps to be byte-identical and the read-back identity to be this build's;
  6. prints the decoded log, the revolutions and the last firmware to boot, and starts the image
     (`reset run`).

The versions: a release is <M>.<m>.<p>+<hash7> from the one fw-v<M>.<m>.<p> tag at HEAD, at the
release's policy generation (wl_juicer.supervisor.POLICY_GENERATION); a development build is
0.0.0-dev+<hash7>, with .dirty when the tree has uncommitted changes, at generation 0.

WHAT IT NEVER DOES: mass-erase, erase a sector or an address range, or write the counter log's
pages (juicer.ld's __counter_log_start to __counter_log_end, pages 30-31). `program` erases only
the pages the image loads into, and step 3 refuses an image that loads into the log. The only
way to erase the log is by hand, and the README gives it, with its cost: the revolution count
goes to 0.

Every failure prints one plain sentence and what to do, and exits with status 2.
"""
from __future__ import annotations

import argparse
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

TOOLS_DIR = Path(__file__).resolve().parent
FIRMWARE = TOOLS_DIR.parent
REPO = FIRMWARE.parent
for _p in (str(REPO), str(TOOLS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from counter_log import PAGE_SIZE, PAGES, decode_counter_log  # noqa: E402
from wl_juicer.supervisor import POLICY_GENERATION  # noqa: E402

LDSCRIPT = FIRMWARE / "platform" / "g030" / "juicer.ld"
DEFAULT_BUILD = FIRMWARE / "build"
OPENOCD_CONFIG = ("interface/stlink.cfg", "target/stm32g0x.cfg")
INSTALL_OPENOCD = "on macOS `brew install open-ocd`, on Debian or Ubuntu `sudo apt install openocd`"
TOOLCHAIN = ("make", "arm-none-eabi-gcc", "arm-none-eabi-nm", "arm-none-eabi-readelf")
RELEASE_TAG = re.compile(r"fw-v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
# counter_log.h packs the version as major<<16 | minor<<8 | patch; a larger part saturates there.
SEMVER_LIMITS = (0xFFFF, 0xFF, 0xFF)
FW_ID_PREFIX = b"WLJFW1:"          # main.c's WLJ_FW_ID_PREFIX
EXIT_FAILURE = 2
DEV_BANNER = ("DEVELOPMENT BUILD, generation 0. Every frame this image announces carries "
              "generation 0, and every record armed by it is flagged generation 0: an untagged "
              "build, not a release.")


class Refusal(Exception):
    """A failure flash.py reports in plain words: what happened, and what to do."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class RepoState(NamedTuple):
    dirty: bool                      # tracked changes, or untracked files under firmware/
    head: str                        # HEAD's hash; its first 7 characters name the build
    tags_at_head: tuple[str, ...]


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
    dump_dir: Path
    layout: Layout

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


def _tcl(path: Path) -> str:
    """A path as one Tcl word for an OpenOCD -c command."""
    return "{" + str(path) + "}"


def plan_flash(state: RepoState, dev: bool, build_dir: Path = DEFAULT_BUILD,
               layout: Layout | None = None) -> FlashPlan:
    """What a flash of this tree does. Raises Refusal when a release cannot be built from it."""
    version, generation = _version(state, dev)
    layout = layout or linker_layout()
    build_dir = Path(build_dir)
    target = build_dir / "target"
    elf, dump_dir = target / "juicer.elf", build_dir / "flash"
    make_args = ["make", "-C", str(FIRMWARE), "target", f"BUILD={build_dir}",
                 f"WLJ_FW_VERSION={version}", f"WLJ_BUILD_GENERATION={generation}",
                 "WLJ_DEBUG=0", "WLJ_DEBUG_IWDG_NO_UNLOCK=0", "WLJ_DEBUG_IWDG_LONG=0"]
    head = ["openocd", "-f", OPENOCD_CONFIG[0], "-f", OPENOCD_CONFIG[1]]
    log = f"{layout.log_start:#010x} {layout.log_end - layout.log_start}"
    plan = FlashPlan(version, generation, make_args, [], elf, target / "wlj_build_id.h",
                     dump_dir, layout)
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
        raise Refusal("flash.py must run from a git checkout of wl-juicer, which names the "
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
              "#define WLJ_DEBUG 0", "#define WLJ_DEBUG_IWDG_NO_UNLOCK 0",
              "#define WLJ_DEBUG_IWDG_LONG 0"]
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
    for a, n in loads:
        if a < lay.log_end and lay.log_start < a + n:
            raise Refusal("The image loads into the counter log's pages, and programming it "
                          "would erase the revolution count. Shrink the image or fix juicer.ld; "
                          "nothing was flashed.")


def _print_header(plan: FlashPlan, dev: bool) -> None:
    print(f"flash.py: {'development' if dev else 'release'} build "
          f"{plan.version}, generation {plan.generation}")
    if dev:
        print(DEV_BANNER)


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
          "symbols; nothing loaded into the log")
    print(f"4. flash and check, the new image halted: {shlex.join(plan.openocd[0])}")
    print("5. require log-before.bin == log-after.bin, byte for byte, and wlj_fw_id == "
          f"{(FW_ID_PREFIX + plan.version.encode()).decode()}")
    print("6. print the decoded log, then start the image: " + shlex.join(plan.openocd[1]))


def _describe(region: bytes) -> str:
    contents = decode_counter_log(region)
    if contents.fw is None:
        fw = "unknown (none recorded)"
    else:
        semver, git = contents.fw
        fw = f"{semver >> 16}.{semver >> 8 & 0xFF}.{semver & 0xFF}+{git:07x}"
    return f"revolutions {contents.revs}; last firmware to boot {fw}"


def flash(args: argparse.Namespace, tools: Tools, build_dir: Path) -> int:
    plan = plan_flash(tools.state(), args.dev, build_dir)
    _print_header(plan, args.dev)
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
        print("While the core is halted, ARM_SW holds its last level, so no animal may be "
              "connected to the reward line.")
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
    # 4
    plan.dump_dir.mkdir(parents=True, exist_ok=True)
    for stale in (plan.log_before, plan.log_after, plan.fw_id):
        stale.unlink(missing_ok=True)
    print("flashing ...")
    session = tools.run(plan.openocd[0])
    if session.returncode != 0 or not plan.fw_id.exists():
        print(_tail(session), file=sys.stderr)
        if not plan.log_before.exists():
            raise Refusal("OpenOCD could not reach the MCU or read the counter log, so nothing "
                          "was written. Check the ST-Link's wiring and that the box is on and "
                          "powered from its battery (firmware/README.md, Wiring), then run "
                          "again.")
        if not plan.log_after.exists():
            raise Refusal("Programming failed or did not verify, so the image in flash may be "
                          "incomplete. Do not connect an animal; check the wiring, then run "
                          "flash.py again.")
        raise Refusal("OpenOCD failed while reading the version back after programming. Run "
                      "flash.py again before the box is used.")
    # 5
    before, after = plan.log_before.read_bytes(), plan.log_after.read_bytes()
    if before != after:
        raise Refusal(f"The counter log changed during flashing, so the revolution count may "
                      f"not be the one stored before. Do not use the box: copy log-before.bin "
                      f"(the count as it was) and log-after.bin from {plan.dump_dir} before "
                      f"anything else, since the next run overwrites them, and report it.")
    readback = plan.fw_id.read_bytes().split(b"\0", 1)[0]
    expected = FW_ID_PREFIX + plan.version.encode()
    if readback != expected:
        raise Refusal(f"The version read back from the MCU ({readback.decode(errors='replace')}) "
                      f"does not match the one built ({expected.decode()}). Run flash.py "
                      "again; if it repeats, check that the probe is on this box.")
    # 6
    try:
        described = _describe(before)
    except ValueError:
        raise Refusal(f"The counter log's dump is {len(before)} bytes, not the log's "
                      f"{PAGES * PAGE_SIZE}, so it cannot be decoded. The image is flashed and "
                      "halted; report this before using the box.") from None
    print(f"counter log unchanged: {described}")
    print("(the new image records its own identity in the log when it first boots)")
    started = tools.run(plan.openocd[1])
    if started.returncode != 0:
        print(_tail(started), file=sys.stderr)
        raise Refusal("The image is flashed and verified, but OpenOCD could not start it. "
                      "Switch the box off and on again to start it.")
    print(f"flashed {plan.version}, generation {plan.generation}: verified, read back, the "
          "counter log untouched.")
    if args.dev:
        print(DEV_BANNER)
    print("If this was the MCU's first programming, switch the box off and on: until a power-on "
          "reset it runs ST's boot loader, and the witness reads FAULT (firmware/README.md).")
    return 0


def main(argv: list[str] | None = None, tools: Tools | None = None,
         build_dir: Path = DEFAULT_BUILD) -> int:
    parser = argparse.ArgumentParser(
        prog="flash.py", description="Build, flash, verify and read back the supervisor "
        "firmware over an ST-Link. It never erases the counter log.")
    parser.add_argument("--dev", action="store_true",
                        help="a development build of any tree, announced as generation 0")
    parser.add_argument("--yes", action="store_true",
                        help="skip the question about the reward line")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan; build and flash nothing")
    args = parser.parse_args(argv)
    try:
        return flash(args, tools or Tools(), build_dir)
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
