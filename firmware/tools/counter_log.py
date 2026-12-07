#!/usr/bin/env python3
"""The counter log's reader (plan 2026-11-07 Task 15): what firmware/store/counter_log.c's
wlj_log_mount reads from the same bytes.

    python3 firmware/tools/counter_log.py dump.bin

prints what a 4 KB dump of the log's region (0x0800 F000-0x0800 FFFF, OpenOCD's
`dump_image dump.bin 0x0800F000 4096`) holds.

The format is counter_log.h's, restated:

- A record is 8 bytes, little-endian: value u32, type u8 ('H' header, 'R' revolutions, 'S' semver
  major<<16 | minor<<8 | patch, 'G' the 28-bit git hash), seq u8 (the record's slot in its page),
  check u16 (CRC-16/CCITT-FALSE over the first 6 bytes).
- A page's slot 0 is its header, value = its rollover generation. The page with a valid header
  and the highest generation is current (a tie goes to the lower page).
- Every slot of the current page is read. An erased one (all 0xFF) is skipped; so is one whose
  check or seq fails (a torn write, or the all-zero pad the first append after a boot puts in
  the guard slot) or, on the target, whose read raised an ECC error (a dump cannot show that:
  see `unreadable`). Of the valid records the last of each type wins.
- No valid R record is 0 revolutions, never an erased word's 0xFFFFFFFF (Task 12 review 1,
  M-6). The identity is known only when both an S and a G record are valid.
"""
from __future__ import annotations

import sys
from typing import NamedTuple

# DS12991 Rev 6 Table 42: NEND, 1 kcycle a page, minimum, at TA -40 to +85 C (cycling over the
# whole range); data retention 15 years at 1 kcycle and 85 C. Task 13 Step 1 confirmed it.
FLASH_ENDURANCE_CYCLES = 1000
PAGE_SIZE = 2048                 # RM0454 Rev 5 Sec.3.3.1 and Table 8
PAGES = 2
RECORD_BYTES = 8
TYPE_HEADER, TYPE_REVS, TYPE_SEMVER, TYPE_GIT = (ord(c) for c in "HRSG")
GIT_MASK = 0x0FFF_FFFF
ERASED = b"\xff" * RECORD_BYTES


class LogContents(NamedTuple):
    """What the log holds: the revolutions (0 with no R record), and the identity (semver, git)
    or None. A plain tuple, so `decode_counter_log(b) == (0, None)` reads as the brief writes
    it."""
    revs: int
    fw: tuple[int, int] | None


def _crc16_bitwise(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


# The byte-at-a-time table of the same CRC (a byte's 8 shifts from crc = byte << 8, init 0).
_TABLE = [0] * 256
for _b in range(256):
    _c = _b << 8
    for _ in range(8):
        _c = ((_c << 1) ^ 0x1021) & 0xFFFF if _c & 0x8000 else (_c << 1) & 0xFFFF
    _TABLE[_b] = _c


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final XOR."""
    crc = 0xFFFF
    for byte in data:
        crc = ((crc << 8) & 0xFFFF) ^ _TABLE[(crc >> 8) ^ byte]
    return crc


def record(type_: int, seq: int, value: int) -> bytes:
    """The 8 bytes counter_log.c programs for (type, seq, value)."""
    head = value.to_bytes(4, "little") + bytes((type_, seq))
    return head + crc16(head).to_bytes(2, "little")


def _slot(region: bytes, page_size: int, page: int, slot: int,
          unreadable: frozenset[int]) -> tuple[bool, int, int] | None:
    """(erased, type, value) of a slot that reads, valid or erased; None for a torn one."""
    at = page * page_size + slot * RECORD_BYTES
    b = region[at:at + RECORD_BYTES]
    if at in unreadable:
        return None
    if b == ERASED:
        return True, 0, 0
    if b[5] != slot % 256 or crc16(b[:6]) != int.from_bytes(b[6:8], "little"):
        return None
    return False, b[4], int.from_bytes(b[:4], "little")


def decode_counter_log(region: bytes, page_size: int = PAGE_SIZE,
                       unreadable: frozenset[int] = frozenset()) -> LogContents:
    """What wlj_log_mount reads from `region` (PAGES pages of `page_size` bytes). `unreadable`
    holds the byte offsets of slots whose read raised a double ECC error, which a dump does not
    show (the tests' flash model does)."""
    slots = page_size // RECORD_BYTES
    if page_size % RECORD_BYTES or not 2 <= slots <= 256 or len(region) != PAGES * page_size:
        raise ValueError(f"not a log region: {len(region)} bytes in pages of {page_size}")
    gens = {}
    for page in range(PAGES):
        s = _slot(region, page_size, page, 0, unreadable)
        if s is not None and not s[0] and s[1] == TYPE_HEADER:
            gens[page] = s[2]
    if not gens:
        return LogContents(0, None)
    page = max(sorted(gens), key=lambda p: gens[p])    # the first of the highest: a tie to 0
    latest: dict[int, int] = {}
    for k in range(1, slots):
        s = _slot(region, page_size, page, k, unreadable)
        if s is not None and not s[0] and s[1] in (TYPE_REVS, TYPE_SEMVER, TYPE_GIT):
            latest[s[1]] = s[2]
    fw = ((latest[TYPE_SEMVER], latest[TYPE_GIT])
          if TYPE_SEMVER in latest and TYPE_GIT in latest else None)
    return LogContents(latest.get(TYPE_REVS, 0), fw)


def fw_identity(version: str) -> tuple[int, int]:
    """(semver, git) of a version text, as wlj_log_fw_identity gives them: the leading M.m.p
    packed major<<16 | minor<<8 | patch (each part saturating at 0xFFFF, 0xFF, 0xFF; 0 if the
    text does not start M.m.p), and the 7 hex digits after the last '+' (0 if there are not 7)."""
    def part(s: str, i: int, cap: int) -> tuple[int, int] | None:
        j = i
        while j < len(s) and s[j] in "0123456789":
            j += 1
        return (min(int(s[i:j]), cap), j) if j > i else None

    semver = 0
    a = part(version, 0, 0xFFFF)
    if a and version[a[1]:a[1] + 1] == ".":
        b = part(version, a[1] + 1, 0xFF)
        if b and version[b[1]:b[1] + 1] == ".":
            c = part(version, b[1] + 1, 0xFF)
            if c:
                semver = a[0] << 16 | b[0] << 8 | c[0]
    git = 0
    plus = version.rfind("+")
    if plus >= 0:
        digits = version[plus + 1:plus + 8]
        if len(digits) == 7 and all(ch in "0123456789abcdefABCDEF" for ch in digits):
            git = int(digits, 16) & GIT_MASK
    return semver, git


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    with open(argv[1], "rb") as f:
        contents = decode_counter_log(f.read())
    fw = ("unknown" if contents.fw is None else
          f"{contents.fw[0] >> 16}.{contents.fw[0] >> 8 & 0xFF}.{contents.fw[0] & 0xFF}"
          f"+{contents.fw[1]:07x}")
    print(f"revs={contents.revs} fw={fw}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
