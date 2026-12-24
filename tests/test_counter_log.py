"""The wear-levelled counter log (plan 2026-11-07 Task 15): firmware/store/counter_log.c through
the host library and a model of the flash, firmware/tools/counter_log.py held to it on every
image a power cut can leave, the platform's flash.c against a model of the flash interface, and
the wait a persist can make through back-to-back frames (Task 4 review 1, H-1 (d)).

The model flash (Flash below) enforces what the STM32G030's does (RM0454 Rev 5 Sec.3.3.8): a
double word is programmed once after an erase (a second program of a word not all 0xFF is
refused, as PROGERR, and counted as a violation, unless its data is zero, which the RM allows),
at a double-word address, inside the region. A slot whose read raises a double ECC error is in
`unreadable`, which read_failed reports. A slot in `torn_ff` is a program cut so early that it
still reads all 0xFF while its ECC bits are part-written (Task 15 review 1, M-1): programming it
again succeeds, and leaves it unreadable.
"""
from __future__ import annotations

import ctypes
import random
import re
import shutil
import sys
from pathlib import Path

import pytest

from tests import toolchains
from tests.ccore import FIRMWARE, load_core
from tests.supervisor_board import BYPASS_FRAME_MS, bypass_board
from tests.test_firmware_platform import compile_platform, run
from tests.test_supervisor_counters import frames, playing_at
from wl_xreward.supervisor import REVS_PERSIST_EVERY

sys.path.insert(0, str(FIRMWARE / "tools"))
import counter_log as py  # noqa: E402  (firmware/tools/counter_log.py)

PLATFORM = FIRMWARE / "platform" / "g030"
PAGE = py.PAGE_SIZE
SLOTS = PAGE // py.RECORD_BYTES
H, R, S, G = (ord(c) for c in "HRSG")
OK, EFLASH, EARG = 0, -1, -2
ERASED8 = b"\xff" * 8
IDENTITY = py.fw_identity("1.4.2+abc1234")

needs_cc = toolchains.needs(shutil.which("cc") is None,
                            "a host C compiler (cc) is wl.yaml's third_party")

ERASE = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
PROGRAM = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64)
READ_FAILED = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_uint32)


class FlashOps(ctypes.Structure):
    _fields_ = [("erase_page", ERASE), ("program64", PROGRAM), ("base", ctypes.c_void_p),
                ("page_size", ctypes.c_uint32), ("ctx", ctypes.c_void_p),
                ("read_failed", READ_FAILED)]


class Contents(ctypes.Structure):
    _fields_ = [("revs", ctypes.c_uint32), ("fw_semver", ctypes.c_uint32),
                ("fw_git", ctypes.c_uint32), ("fw_known", ctypes.c_bool)]


@pytest.fixture(scope="module")
def lib():
    toolchains.skip_without(shutil.which("cc") is None, "no host cc")
    core = load_core()
    core.wlj_log_mount.argtypes = [ctypes.c_void_p, ctypes.POINTER(FlashOps),
                                   ctypes.POINTER(Contents)]
    core.wlj_log_append.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32]
    core.wlj_log_crc16.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    core.wlj_log_crc16.restype = ctypes.c_uint16
    core.wlj_log_record.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint32]
    core.wlj_log_record.restype = ctypes.c_uint64
    core.wlj_log_fw_identity.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint32),
                                         ctypes.POINTER(ctypes.c_uint32)]
    for name in ("wlj_sizeof_log", "wlj_sizeof_flash_ops", "wlj_sizeof_log_contents"):
        getattr(core, name).restype = ctypes.c_size_t
    assert core.wlj_sizeof_flash_ops() == ctypes.sizeof(FlashOps)
    assert core.wlj_sizeof_log_contents() == ctypes.sizeof(Contents)
    return core


class Flash:
    """The log's two pages, and the ops wlj_log_mount is given over them."""

    def __init__(self, lib, image: bytes | None = None, unreadable=(), ecc=True, torn_ff=()):
        self.lib = lib
        self.mem = ctypes.create_string_buffer(image if image is not None else b"\xff" * 2 * PAGE,
                                               2 * PAGE)
        self.base32 = ctypes.addressof(self.mem) & 0xFFFF_FFFF
        self.unreadable = set(unreadable)
        self.torn_ff = set(torn_ff)
        self.ff_cut_at: set[int] = set()         # a program here is cut, leaving it torn_ff
        self.erases = [0, 0]
        self.erase_calls = self.program_calls = 0
        self.violations: list[str] = []
        self.trace: list[tuple] = []            # ("erase", off) | ("program", off, bytes)
        self.fail_erase = self.fail_program = 0  # the next n calls fail
        self.half_on_fail = False                # a failed program leaves its first 4 bytes
        self._erase, self._program = ERASE(self.erase), PROGRAM(self.program)
        self._read_failed = READ_FAILED(self.read_failed)
        self.ops = FlashOps(self._erase, self._program, ctypes.addressof(self.mem), PAGE, None,
                            self._read_failed if ecc else READ_FAILED())
        self.log = ctypes.create_string_buffer(lib.wlj_sizeof_log())

    def offset(self, addr: int) -> int:
        return (addr - self.base32) & 0xFFFF_FFFF

    def image(self) -> bytes:
        return self.mem.raw

    def erase(self, _ctx, addr):
        self.erase_calls += 1
        off = self.offset(addr)
        if off % PAGE or off >= 2 * PAGE:
            self.violations.append(f"erase at {off:#x}")
            return 1
        if self.fail_erase:
            self.fail_erase -= 1
            return 1
        ctypes.memset(ctypes.addressof(self.mem) + off, 0xFF, PAGE)
        self.unreadable -= set(range(off, off + PAGE))
        self.torn_ff -= set(range(off, off + PAGE))
        self.erases[off // PAGE] += 1
        self.trace.append(("erase", off))
        return 0

    def program(self, _ctx, addr, value):
        self.program_calls += 1
        off = self.offset(addr)
        data = value.to_bytes(8, "little")
        if off % 8 or off >= 2 * PAGE:
            self.violations.append(f"program at {off:#x}")
            return 1
        now = ctypes.string_at(ctypes.addressof(self.mem) + off, 8)
        if now != ERASED8 and value != 0:
            self.violations.append(f"program of a written double word at {off:#x}")
            return 1
        if off in self.ff_cut_at:
            self.ff_cut_at.discard(off)
            self.torn_ff.add(off)
            return 1
        if self.fail_program:
            self.fail_program -= 1
            if self.half_on_fail:
                ctypes.memmove(ctypes.addressof(self.mem) + off, data[:4], 4)
            return 1
        if off in self.torn_ff:                  # it takes, and reads back unreadable
            self.torn_ff.discard(off)
            self.unreadable.add(off)
        ctypes.memmove(ctypes.addressof(self.mem) + off, data, 8)
        self.trace.append(("program", off, data))
        return 0

    def read_failed(self, _ctx, addr):
        return self.offset(addr) in self.unreadable

    def mount(self) -> tuple[int, py.LogContents]:
        out = Contents()
        rc = self.lib.wlj_log_mount(self.log, ctypes.byref(self.ops), ctypes.byref(out))
        return rc, py.LogContents(out.revs, (out.fw_semver, out.fw_git) if out.fw_known else None)

    def append(self, type_: int, value: int) -> int:
        return self.lib.wlj_log_append(self.log, type_, value)

    def python(self) -> py.LogContents:
        return py.decode_counter_log(self.image(), unreadable=frozenset(self.unreadable))


def booted(lib, revs=()) -> Flash:
    """A log mounted from erased flash, the identity appended (R3), then each count of revs."""
    f = Flash(lib)
    assert f.mount() == (OK, (0, None))
    assert f.append(S, IDENTITY[0]) == OK and f.append(G, IDENTITY[1]) == OK
    for r in revs:
        assert f.append(R, r) == OK
    return f


def slot_type(data: bytes) -> int:
    return data[4]


# ---------------------------------------------------------------------- format and agreement

def test_crc16_check_value_in_both_languages(lib):
    assert lib.wlj_log_crc16(b"123456789", 9) == 0x29B1 == py.crc16(b"123456789")


def test_the_record_encoding_agrees(lib):
    rng = random.Random(15)
    cases = [(H, 0, 1), (R, 255, 0xFFFF_FFFF), (S, 1, 0), (G, 3, py.GIT_MASK)]
    cases += [(rng.choice((H, R, S, G)), rng.randrange(256), rng.getrandbits(32))
              for _ in range(500)]
    for t, seq, v in cases:
        assert lib.wlj_log_record(t, seq, v).to_bytes(8, "little") == py.record(t, seq, v)


@pytest.mark.parametrize("version", [
    "1.4.2+abc1234", "0.0.0-dev+1234567", "0.0.0-dev+89abcde.dirty", "70000.300.256+ABCDEF9",
    "1.2.3", "1.2+abc1234", "", "dev", "1.2.3+12345", "1.2.3+abcdefg", "1.2.3+a+bcdef01",
    "01.02.03+0000000", "65535.255.255+fffffff", "1..3+1234567"])
def test_the_identity_agrees(lib, version):
    semver, git = ctypes.c_uint32(), ctypes.c_uint32()
    lib.wlj_log_fw_identity(version.encode(), ctypes.byref(semver), ctypes.byref(git))
    assert (semver.value, git.value) == py.fw_identity(version)
    assert py.fw_identity("1.4.2+abc1234") == (1 << 16 | 4 << 8 | 2, 0xABC1234)


# -------------------------------------------------------------------------- mount and append

def test_an_erased_region_holds_nothing(lib):
    f = Flash(lib)
    assert f.mount() == (OK, (0, None)) and f.python() == (0, None)
    assert py.decode_counter_log(b"\xff" * 2 * PAGE) == (0, None)


def test_appends_survive_a_remount(lib):
    f = booted(lib, [100, 200, 300, 400, 500])
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (500, IDENTITY)) == (OK, again.python())
    assert f.erases == [1, 0] and not f.violations


def test_a_rollover_keeps_the_count_and_the_identity(lib):
    f = booted(lib, range(100, 100_000, 100))       # 999 appends: three rollovers and more
    assert f.erases == [2, 2] and not f.violations
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (99_900, IDENTITY)) == (OK, again.python())
    # and each rollover wrote R, S, G, then the header, last
    rollovers = []
    for i, op in enumerate(f.trace):
        if op[0] == "erase":
            types = [slot_type(o[2]) for o in f.trace[i + 1:i + 5]]
            rollovers.append(types[:types.index(H) + 1])
    assert rollovers == [[S, H]] + [[R, S, G, H]] * 3, rollovers


def test_a_torn_record_is_skipped(lib):
    f = booted(lib, [100, 200])
    image = bytearray(f.image())
    at = image.index(py.record(R, 4, 200))
    image[at] ^= 0x01
    again = Flash(lib, bytes(image))
    assert again.mount() == (OK, (100, IDENTITY)) == (OK, again.python())


@pytest.mark.parametrize("how", ["erased", "torn", "unreadable"])
def test_an_r_record_that_does_not_read_is_0_never_the_erased_word(lib, how):
    """Task 12 review 1, M-6: no valid R record is 0 revolutions."""
    f = booted(lib, [0xFFFF_FFFE])
    image, at = bytearray(f.image()), 3 * 8              # slot 3: the R
    unreadable = ()
    if how == "erased":
        image[at:at + 8] = ERASED8
    elif how == "torn":
        image[at + 4:at + 8] = b"\xff" * 4               # value written, type to check erased
    else:
        unreadable = (at,)
    again = Flash(lib, bytes(image), unreadable)
    assert again.mount() == (OK, (0, IDENTITY)) == (OK, again.python())


def test_an_erased_slot_before_later_records_does_not_hide_them(lib):
    """The scan reads every slot (counter_log.h): a program that failed and left its slot
    erased, with appends after it, loses nothing on the next mount."""
    f = booted(lib, [100])
    f.fail_program = 1
    assert f.append(R, 200) == EFLASH
    assert f.append(R, 300) == OK and f.append(R, 400) == OK
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (400, IDENTITY)) == (OK, again.python())
    assert again.append(R, 500) == OK and not again.violations


@pytest.mark.parametrize("half", [False, True])
def test_a_failed_program_is_reported_not_retried_and_later_records_survive(lib, half):
    f = booted(lib, [100])
    f.fail_program, f.half_on_fail = 1, half
    calls = f.program_calls
    assert f.append(R, 200) == EFLASH
    assert f.program_calls == calls + 1                 # one try, no loop
    assert f.append(R, 300) == OK
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (300, IDENTITY)) == (OK, again.python())
    assert not f.violations


def test_a_failed_erase_leaves_the_old_page_and_the_next_append_rolls_over(lib):
    """Header, S and G take slots 0-2; 253 counts fill slots 3-255; the next append must roll
    over, and its erase fails: one erase tried, nothing programmed, the old page whole."""
    n = 100 * (SLOTS - 3)
    f = booted(lib, range(100, n + 100, 100))
    assert f.erases == [1, 0]
    full, calls = f.image(), f.program_calls
    f.fail_erase = 1
    assert f.append(R, n + 100) == EFLASH
    assert f.erase_calls == 2 and f.program_calls == calls and f.image() == full
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (n, IDENTITY))
    assert f.append(R, n + 200) == OK and f.erases == [1, 1]
    again = Flash(lib, f.image())
    assert again.mount() == (OK, (n + 200, IDENTITY)) == (OK, again.python())
    assert not f.violations


def test_a_page_size_that_is_not_a_log_is_refused(lib):
    f = Flash(lib)
    f.ops.page_size = 12
    assert f.mount()[0] == EARG
    assert f.append(R, 1) == EARG


def test_a_type_the_log_does_not_hold_is_refused(lib):
    f = booted(lib)
    assert f.append(H, 5) == EARG and f.append(ord("X"), 5) == EARG


# ---------------------------------------------------------------- power loss at every operation

def apply(image: bytearray, op) -> None:
    if op[0] == "erase":
        image[op[1]:op[1] + PAGE] = b"\xff" * PAGE
    else:
        image[op[1]:op[1] + 8] = op[2]


def cut_images(op, image: bytes, rng):
    """(name, image, unreadable offsets, torn_ff offsets) for op cut part-way, from the image
    before it."""
    out = []
    if op[0] == "program":
        off, data = op[1], op[2]
        half = bytearray(image)
        half[off:off + 4] = bytes(a & b for a, b in zip(half[off:off + 4], data[:4]))
        out.append(("half", bytes(half), (), ()))
        bits = bytearray(image)
        bits[off:off + 8] = bytes(a & (d | rng.getrandbits(8))
                                  for a, d in zip(bits[off:off + 8], data))
        out.append(("some bits", bytes(bits), (), ()))
        whole = bytearray(image)
        whole[off:off + 8] = bytes(a & d for a, d in zip(whole[off:off + 8], data))
        out.append(("ecc", bytes(whole), (off,), ()))
        out.append(("half, ecc", bytes(half), (off,), ()))
        if image[off:off + 8] == ERASED8:
            out.append(("reads erased", image, (), (off,)))
    else:
        off = op[1]
        half = bytearray(image)
        half[off:off + PAGE // 2] = b"\xff" * (PAGE // 2)
        out.append(("half", bytes(half), (), ()))
        noisy = bytearray(image)
        for i in range(off, off + PAGE):
            noisy[i] = rng.choice((0xFF, noisy[i], rng.getrandbits(8)))
        out.append(("noise", bytes(noisy), (), ()))
        out.append(("half, header ecc", bytes(half), (off,), ()))
    return out


OLD_IDENTITY = py.fw_identity("1.3.9+0fedcba")


def run_sequence(lib, start: Flash, steps):
    """Runs steps ("mount",) or (type, value) on `start`, already mounted; returns its ops, each
    tagged (op, revs before, revs after, fw before, fw after) for the append it belongs to, and
    the image it started from."""
    image = start.image()
    f, tagged = start, []
    contents = f.mount()[1]
    revs, fw = contents.revs, contents.fw
    s_, g_ = fw if fw else (None, None)
    for step in steps:
        if step == ("mount",):
            assert f.mount()[0] == OK
            continue
        t, v = step
        first = len(f.trace)
        assert f.append(t, v) == OK
        revs_after = v if t == R else revs
        s_after, g_after = (v if t == S else s_), (v if t == G else g_)
        fw_after = (s_after, g_after) if s_after is not None and g_after is not None else None
        tagged += [(op, revs, revs_after, fw, fw_after) for op in f.trace[first:]]
        revs, fw, s_, g_ = revs_after, fw_after, s_after, g_after
    assert not f.violations
    return image, tagged


@pytest.fixture(scope="module", params=["a boot from erased flash", "a populated log whose "
                                        "identity changes, with remounts"])
def sequence(lib, request):
    """Fresh: a boot's identity and enough counts to roll over twice past the first page. Populated
    (Task 15 review 1, M-5): a log written by an older build up to slot 253 (its count 25 100),
    then a boot of a new build, whose S and G appends pad the guard and roll over carrying the
    count; counts; two more boots, each padding its guard; counts across another rollover."""
    if request.param.startswith("a boot"):
        f = Flash(lib)
        f.mount()
        steps = [(S, IDENTITY[0]), (G, IDENTITY[1])] + [(R, 100 * k)
                                                       for k in range(1, 2 * SLOTS + 20)]
        image, tagged = run_sequence(lib, f, steps)
        assert f.erases == [2, 1]
    else:
        old = Flash(lib)
        old.mount()
        assert old.append(S, OLD_IDENTITY[0]) == OK and old.append(G, OLD_IDENTITY[1]) == OK
        for k in range(1, SLOTS - 4):
            assert old.append(R, 100 * k) == OK
        f = Flash(lib, old.image())
        steps = [(S, IDENTITY[0]), (G, IDENTITY[1])] + [(R, 25_100 + 100 * k) for k in (1, 2, 3)]
        steps += [("mount",)] + [(R, 25_500 + 100 * k) for k in range(3)]
        steps += [("mount",)] + [(R, 26_000 + 100 * k) for k in range(SLOTS)]
        image, tagged = run_sequence(lib, f, steps)
        assert f.erases == [1, 1]
        pads = [op[0][1] for op in tagged if op[0][0] == "program" and slot_type(op[0][2]) == 0]
        assert pads[0] == (SLOTS - 2) * 8 and len(pads) == 3       # one a boot, first the guard
    return image, tagged


@pytest.mark.parametrize("variant", range(4))
def test_power_loss_at_every_operation_loses_at_most_the_append_in_flight(lib, sequence,
                                                                          variant):
    """Every prefix of the ops, and each op cut part-way (a program half-written, partly
    written, leaving a double ECC error, or reading erased while its ECC is part-written; an
    erase half done or noisy, its header unreadable): the mount's count is the count before the
    append in flight or the one it appends, never 0xFFFFFFFF; its identity is the one before or
    after (a cut between S and G leaves the new S with the old G, counter_log.h); firmware/tools/
    counter_log.py reads the same; and the log carries on: two more appends across a remount
    land and survive, with no double word programmed twice."""
    start, tagged = sequence
    rng = random.Random(1500 + variant)
    image = bytearray(start)
    checked = 0
    for k, (op, before, after, fw_before, fw_after) in enumerate(tagged):
        if variant == 0:
            cases = [("clean", bytes(image), (), ())]
        else:
            cases = [c for i, c in enumerate(cut_images(op, bytes(image), rng))
                     if i % 3 == variant - 1]
        for name, img, unreadable, torn_ff in cases:
            f = Flash(lib, img, unreadable, torn_ff=torn_ff)
            rc, got = f.mount()
            assert rc == OK
            assert got.revs in (before, after) and got.revs != 0xFFFF_FFFF, (k, op[0], name, got)
            assert got.fw in (fw_before, fw_after), (k, name, got, fw_before, fw_after)
            assert f.python() == got, (k, op[0], name)
            assert f.append(R, 7_777_700) == OK, (k, name)
            again = Flash(lib, f.image(), f.unreadable, torn_ff=f.torn_ff)
            assert again.mount()[1].revs == 7_777_700, (k, name)
            assert again.append(R, 7_777_800) == OK, (k, name)
            third = Flash(lib, again.image(), again.unreadable, torn_ff=again.torn_ff)
            assert third.mount()[1].revs == 7_777_800, (k, name)
            assert not f.violations and not again.violations, (k, name, f.violations)
            checked += 1
        apply(image, op)
    assert checked >= len(tagged) // 2


def test_a_successful_append_is_never_lost_to_a_torn_word_that_reads_erased(lib):
    """Task 15 review 1, M-1 (ruling F-R28). A cut leaves slot 4 reading erased with its ECC
    part-written. The next boot pads it (it reads back unreadable) and writes its count in slot
    5; that program is cut the same way. The boot after finds slot 4 written, so slot 5 is its
    guard: it pads it and writes its count in 6. Every count that was written survives."""
    f = booted(lib, [100])                    # S 1, G 2, R 3
    second = Flash(lib, f.image(), torn_ff={4 * 8})
    assert second.mount()[1].revs == 100
    second.ff_cut_at = {5 * 8}
    assert second.append(R, 200) == EFLASH    # the pad in 4, the count cut in 5, reading erased
    assert 4 * 8 in second.unreadable and 5 * 8 in second.torn_ff
    third = Flash(lib, second.image(), second.unreadable, torn_ff=second.torn_ff)
    assert third.mount()[1] == (100, IDENTITY)
    assert third.append(R, 300) == OK
    assert 5 * 8 in third.unreadable and third.trace[-1][1] == 6 * 8
    fourth = Flash(lib, third.image(), third.unreadable, torn_ff=third.torn_ff)
    assert fourth.mount()[1] == (300, IDENTITY) == fourth.python()
    assert not (f.violations or second.violations or third.violations)


def random_image(rng) -> tuple[bytes, frozenset[int]]:
    """Two pages of the shapes a log takes and some it never should: headers of near and far
    generations, records of every type with the right or a wrong seq, erased runs, pads, noise."""
    img, unreadable = bytearray(b"\xff" * 2 * PAGE), set()
    for page in range(2):
        if rng.random() < 0.15:
            continue
        end = rng.randrange(1, SLOTS + 1)
        for k in range(end):
            at = page * PAGE + 8 * k
            r = rng.random()
            if k == 0:
                gen = rng.choice([0, 1, 2, 3, 0xFFFF_FFFF, rng.getrandbits(32)])
                img[at:at + 8] = (py.record(H, 0, gen) if r < 0.8
                                  else bytes(rng.getrandbits(8) for _ in range(8)))
            elif r < 0.55:
                t = rng.choice([R, R, S, G, H, ord("X")])
                seq = k if rng.random() < 0.95 else rng.randrange(256)
                img[at:at + 8] = py.record(t, seq, rng.getrandbits(32))
            elif r < 0.7:
                pass                                       # erased
            elif r < 0.8:
                img[at:at + 8] = bytes(8)                 # a pad
            else:
                img[at:at + 8] = bytes(rng.getrandbits(8) for _ in range(8))
            if rng.random() < 0.02:
                unreadable.add(at)
    return bytes(img), frozenset(unreadable)


def test_the_reader_agrees_with_the_mount_on_arbitrary_images(lib):
    """Task 15 review 1, M-5: a seeded fuzz of 3000 4 KB images, decode_counter_log against
    wlj_log_mount."""
    rng = random.Random(28)
    for n in range(3000):
        img, unreadable = random_image(rng)
        f = Flash(lib, img, unreadable)
        rc, got = f.mount()
        assert rc == OK and py.decode_counter_log(img, unreadable=unreadable) == got, n


# ------------------------------------------------------------------------------- endurance

def test_endurance_ten_years_of_sessions_stays_inside_the_flash_rating(lib):
    """3650 sessions of 10 000 revolutions, a persist every REVS_PERSIST_EVERY, a remount at
    each session's boot and a new firmware every 365 sessions (S and G appended): the erases of
    each page, counted by the model, stay within FLASH_ENDURANCE_CYCLES (DS12991 Rev 6 Table 42,
    1 kcycle at -40 to 85 C). Each rollover's copied R, S and G and its header are counted in
    the slots they take."""
    f = Flash(lib, ecc=False)
    revs = 0
    for session in range(3650):
        assert f.mount()[0] == OK
        if session % 365 == 0:
            ident = py.fw_identity(f"1.{session // 365}.0+{session:07x}")
            assert f.append(S, ident[0]) == OK and f.append(G, ident[1]) == OK
        for _ in range(10_000 // REVS_PERSIST_EVERY):
            revs += REVS_PERSIST_EVERY
            assert f.append(R, revs) == OK
    assert f.mount()[1] == (revs, ident) and not f.violations
    rollovers = sum(f.erases)
    programs = [slot_type(op[2]) for op in f.trace if op[0] == "program"]
    appends = 3650 * (10_000 // REVS_PERSIST_EVERY) + 2 * 10
    pads = programs.count(0)                  # the guard slot, padded once a boot (M-1)
    # the first rollover writes S and H; every later one R, S, G and H: 3 slots beyond its append
    assert len(programs) == appends + pads + 1 + 3 * (rollovers - 1)
    assert programs.count(H) == rollovers and 3600 <= pads <= 3650
    assert max(f.erases) <= py.FLASH_ENDURANCE_CYCLES, (f.erases, REVS_PERSIST_EVERY)
    print(f"\nerases per page {f.erases} of {py.FLASH_ENDURANCE_CYCLES}; {rollovers} rollovers; "
          f"{pads} pads")


# ---------------------------------------------------------- the platform's flash (flash.c)

def platform_sources() -> dict[str, str]:
    return {p.name: re.sub(r"/\*.*?\*/|//[^\n]*", "", p.read_text(), flags=re.S)
            for p in sorted(PLATFORM.glob("*.[ch]"))}


def test_the_platform_erases_flash_only_through_the_log():
    """flash.c is the one file that names the page erase, the double-word program or FLASH_CR's
    PER and PG bits; it names the two operations once each, in the ops it hands the log; and
    main.c appends only through wlj_log_append (counter_log.c's rollover is the one erase)."""
    for name, text in platform_sources().items():
        if name in ("flash.c", "safe.h"):
            continue
        for word in ("wlj_flash_erase_page", "wlj_flash_program64", "FLASH_CR_PER",
                     "FLASH_CR_PG", "FLASH->", "KEYR"):
            assert word not in text, (name, word)
    flash = platform_sources()["flash.c"]
    assert re.findall(r"\bwlj_flash_erase_page\b", flash) == ["wlj_flash_erase_page"] * 2
    assert re.findall(r"\bwlj_flash_program64\b", flash) == ["wlj_flash_program64"] * 2
    assert re.search(r"\.erase_page = wlj_flash_erase_page,", flash)
    store = (FIRMWARE / "store" / "counter_log.c").read_text()
    assert store.count("erase_page(") == 1


@needs_cc
def test_the_image_calls_the_erase_from_nowhere(tmp_path):
    """In the linked image no BL or B targets wlj_flash_erase_page: it is reached only through
    the log's ops (counter_log.c's one indirect call)."""
    from tests.test_firmware_build import ARM_GCC, disassembly, make_target, tool
    toolchains.skip_without(ARM_GCC is None, "no arm-none-eabi-gcc")
    r = make_target(tmp_path)
    assert r.returncode == 0, r.stderr
    elf = tmp_path / "target" / "juicer.elf"
    out = tool("objdump", "-d", "--no-show-raw-insn", elf)
    assert not re.search(r"\bbl?(?:\.n|\.w)?\s+[0-9a-f]+ <wlj_flash_(erase_page|program64)>",
                         out)
    assert [line for line in disassembly(elf, "wlj_log_append") if "blx" in line]


@pytest.fixture(scope="module")
def flash_harness(tmp_path_factory):
    toolchains.skip_without(shutil.which("cc") is None, "no host cc")
    return compile_platform(tmp_path_factory.mktemp("flash"), "harness_flash",
                            ["flash.c", "../../store/counter_log.c"])


def flash_run(exe, *args) -> list[str]:
    return run(exe, *args)


def test_flash_c_erases_a_page_unlock_per_strt_wait_lock(flash_harness):
    """RM0454 Rev 5 Sec.3.3.6-3.3.7: KEY1, KEY2; PER with the page number, then STRT; wait for
    BSY1; PER cleared and LOCK set. Page 31 is 0x0800 F800."""
    assert flash_run(flash_harness, "erase", "0800F800", 3, 0) == [
        "UNLOCK", "ERASE 31", "LOCK", "RESULT 0", "CR 80000000"]
    assert flash_run(flash_harness, "erase", "0800F000", 3, 0)[1] == "ERASE 30"


def test_flash_c_programs_a_double_word_first_word_first(flash_harness):
    assert flash_run(flash_harness, "program", "0800F808", "1122334455667788", 2, 0) == [
        "UNLOCK", "PROGRAM 0800F808 1122334455667788", "LOCK", "RESULT 0", "CR 80000000"]


@pytest.mark.parametrize("error", ["8", "10", "80", "2"])     # PROGERR, WRPERR, SIZERR, OPERR
def test_flash_c_reports_an_error_flag_once_and_locks(flash_harness, error):
    lines = flash_run(flash_harness, "program", "0800F808", "1", 2, error)
    assert lines[-2:] == ["RESULT -1", "CR 80000000"]
    assert sum(line.startswith("PROGRAM") for line in lines) == 1 and "LOCK" in lines


def test_flash_c_gives_up_on_an_operation_that_never_ends(flash_harness):
    lines = flash_run(flash_harness, "erase", "0800F000", -1, 0)
    assert lines.count("ERASE 30") == 1 and lines[-2] == "RESULT -1"


@pytest.mark.parametrize("args", [("erase", "0800E800"), ("erase", "0800F400"),
                                  ("erase", "08010000"), ("program", "0800F804", "1"),
                                  ("program", "08010000", "1"), ("program", "0800EFF8", "1")])
def test_flash_c_refuses_an_address_outside_the_log(flash_harness, args):
    """No fault in the log can erase or program the image: outside 0x0800 F000-0x0800 FFFF, or
    misaligned, nothing is unlocked."""
    assert flash_run(flash_harness, *args, 1, 0) == ["RESULT -1", "CR 80000000"]


CLEAR = "ECCR C0000000"         # the mount clears ECCC and ECCD first (I-1)


@pytest.mark.parametrize("slot, sysf, eccc, lines, revs", [
    (-1, 0, -1, [CLEAR], 300),
    (3, 0, -1, [CLEAR, "NMI RETURNS", "ECCR 80000000"], 200),   # the last R: the one before
    (0, 0, -1, [CLEAR, "NMI RETURNS", "ECCR 80000000"], 0),     # the header: no page
    (3, 1, -1, [CLEAR, "NMI RESET"], None),                     # the system memory's: a reset
    # Task 15 review 1, I-1: a single-bit correction latched before the mount (a code fetch), or
    # in an earlier slot, must not stop FLASH_ECCR latching the double error
    (3, 0, -2, [CLEAR, "NMI RETURNS", "ECCR 80000000"], 200),
    (3, 0, 1, [CLEAR, "ECCR 40000000", "NMI RETURNS", "ECCR 80000000"], 200),
])
def test_an_ecc_error_in_the_log_while_it_mounts_is_a_torn_slot(flash_harness, slot, sysf, eccc,
                                                                 lines, revs):
    """RM0454 Rev 5 Sec.3.3.3: a double ECC error raises the NMI, and "While ECCC or ECCD is set,
    FLASH_ECCR is not updated if a new ECC error occurs" (the harness models both). While the log
    mounts, a double error in the log's pages is noted and the slot skipped, even after a
    corrected one; after the mount, or elsewhere, it resets. (Without the two clears, the last two
    cases reset at every boot: checked by hand against a copy of flash.c without them.)"""
    out = flash_run(flash_harness, "mount", slot, sysf, eccc)
    assert out[:len(lines)] == lines, out
    if revs is None:
        assert not any(o.startswith("REVS") for o in out)
    else:
        assert f"REVS {revs}" in out and "AFTER RESET" in out


@pytest.mark.parametrize("eccr", ["80001E01", "80000E01", "80101E01", "40001E01"])
def test_an_ecc_nmi_outside_the_mount_is_never_excused(flash_harness, eccr):
    assert flash_run(flash_harness, "nmi", eccr)[0] == "RESULT 0"


def test_the_nmi_returns_only_when_flash_c_excuses_it():
    fault = re.sub(r"/\*.*?\*/", "", (PLATFORM / "fault.c").read_text(), flags=re.S)
    body = fault[fault.index("void NMI_Handler(void)\n{"):]
    body = body[:body.index("\n}\n")]
    assert re.search(r"if \(wlj_flash_ecc_nmi\(\)\) \{\s*return;\s*\}\s*wlj_safe_outputs\(\);"
                     r"\s*NVIC_SystemReset\(\);", body), body


# ------------------------------------------------- H-1 (d): a persist's wait through frames

def flickering_board(n: int):
    """a_100_rev_boundary_crossed_by_a_purge_during_a_frame (tests/supervisor_board.py), with
    the gate closed for 5 ms in the middle of each of n more frames: each closure cancels the
    arm at its frame's end, and the box re-announces back to back."""
    board = bypass_board()
    board.at(0, gate=0)
    board.prime_or_purge(100, 19_900)
    board.prime_or_purge(20_400.5, 21_400.5)
    for k in range(n):
        t = 19_900 + (2 + k) * BYPASS_FRAME_MS + BYPASS_FRAME_MS // 2
        board.at(t + 0.5, gate=0)
        board.at(t + 5.5, gate=1)
    return board.run(19_900 + (3 + n + 1) * BYPASS_FRAME_MS)


@pytest.mark.parametrize("n", [0, 1, 3, 6])
def test_a_persist_waits_through_every_back_to_back_frame(n):
    """Task 4 review 1, H-1 (d): the wait has no bound. The count crosses 20 000 steps at
    20 600, inside the first frame; with a gate closing once in each of n more frames, the
    persist lands only when the (3 + n)th back-to-back frame ends, n frames (3490 ms each)
    later than without them. ARM_SW is low through every frame, so no dose steps meanwhile."""
    board = flickering_board(n)
    fs = frames(board)
    assert len(fs) == 3 + n
    assert all(b[0] == a[1] for a, b in zip(fs, fs[1:]))           # back to back
    end = 19_900 + (3 + n) * BYPASS_FRAME_MS
    assert board.persists == [(end, 104)]
    assert end - 20_600 == 9_770 + n * BYPASS_FRAME_MS
    assert all(not playing_at(board, t) for t, v in board.arm_writes if v)
    assert board.arm_writes[0] == (end, 1)
