# tests/test_status_link.py
"""The status line's codec (plan 2026-11-07 Task 6): format, parse and CRC-8.

One line, from the plan's "Decisions":
`JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B> revs=<u32>
ovf=<u32> gen=<0-7> fw=<version> cfg=<text> *HH\\r\\n`. `packs=` is Step 9e's, added after Task 6
was complete (each pack `V.VV|none`, reporting only); REPORT_MAX_LEN rose 192 -> 208 with it."""
import itertools

import pytest

from wl_xreward.status_link import (
    FW_VERSION_MAX_LEN,
    LONGEST_LINE_LEN,
    REPORT_MAX_LEN,
    STATUS_PREFIX,
    WHY_NAMES,
    StatusReport,
    config_text,
    crc8,
    format_status_line,
    parse_status_line,
)
from wl_xreward.witness import JuicerConfig

U32_MAX = 2**32 - 1


def r(**kw):
    # pack_b 8.10: the line's CRC is then ED, letters, which test_the_framing_is_exact lower-cases.
    fields = dict(seq=1042, armed=False, why=1, vbat_mv=7410, revs=12873, ovf=0, gen=1,
                  fw="1.0.0+abc1234", cfg="2rev,air,float", pack_a_mv=7410, pack_b_mv=8100)
    fields.update(kw)
    return StatusReport(**fields)


def fmt(vbat_mv):
    return format_status_line(r(vbat_mv=vbat_mv))


def flip(line: bytes, i: int, bit: int = 0x01) -> bytes:
    return line[:i] + bytes([line[i] ^ bit]) + line[i + 1:]


def with_crc(body: bytes) -> bytes:
    """A line with this body and its correct checksum: a format error that the CRC passes."""
    return body + b" *%02X\r\n" % crc8(body)


GOOD_BODY = (b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "
             b"fw=1.0.0+abc1234 cfg=2rev,air,float")


def test_crc8_known_answer():
    """CRC-8, poly 0x07, init 0x00, no reflection, no final XOR (CRC-8/SMBUS)."""
    assert crc8(b"123456789") == 0xF4
    assert crc8(b"") == 0x00


def test_a_line_has_the_spec_fields_in_order_and_a_crc():
    line = format_status_line(r())
    assert line.startswith(b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "
                           b"fw=1.0.0+abc1234 cfg=2rev,air,float *")
    assert line.endswith(b"\r\n") and int(line[-4:-2], 16) == crc8(line[:line.index(b" *")])
    assert line == with_crc(GOOD_BODY)
    assert line[-4:-2] == line[-4:-2].upper()             # HH is upper-case hex
    assert STATUS_PREFIX == "JUICER"


def test_why_names_are_the_plans_in_order():
    assert WHY_NAMES == ("air", "float", "battery", "preset", "gate", "announcing", "stall", "limit",
                         "prime")
    assert b" why=none " in format_status_line(r(why=0))
    assert b" why=air,float,battery,preset,gate,announcing,stall,limit,prime " in format_status_line(
        r(why=511))
    assert b" why=float,gate " in format_status_line(r(why=2 | 16))


@pytest.mark.parametrize("mask", range(512))
def test_parse_round_trips_every_reason_combination(mask):
    assert parse_status_line(format_status_line(r(why=mask))) == r(why=mask)


def test_parse_round_trips_the_other_fields():
    for report in (r(armed=True, why=0), r(vbat_mv=None), r(seq=0), r(seq=U32_MAX),
                   r(revs=0, ovf=U32_MAX, gen=0), r(gen=7), r(ovf=3, ovf_stuck=True),
                   r(fw="0.0.0-test"), r(fw="x" * FW_VERSION_MAX_LEN), r(cfg="bad:201"),
                   r(cfg="4rev,noair,nofloat"), r(vbat_mv=0), r(vbat_mv=9990)):
        assert parse_status_line(format_status_line(report)) == report


def test_a_corrupted_byte_fails_the_checksum():
    for line in (format_status_line(r()), format_status_line(r(ovf=3, ovf_stuck=True))):
        for i, bit in itertools.product(range(len(line) - 2), (1, 2, 4, 8, 16, 32, 64, 128)):
            with pytest.raises(ValueError):
                parse_status_line(flip(line, i, bit))


def test_the_longest_possible_line_fits():
    cfgs = ([config_text(JuicerConfig(n, 300.0, 0.0, air, flt), n * 200)
             for n in range(1, 5) for air in (True, False) for flt in (True, False)]
            + [config_text(None, steps) for steps in (0, 65535)])
    longest = max((format_status_line(StatusReport(
        seq=U32_MAX, armed=False, why=511, vbat_mv=vbat, revs=U32_MAX, ovf=U32_MAX, gen=7,
        fw="9" * FW_VERSION_MAX_LEN, cfg=cfg, ovf_stuck=True, pack_a_mv=pack, pack_b_mv=pack,
        revs_unsaved=True))
        for cfg in cfgs for vbat in (None, 9999) for pack in (None, 9999)), key=len)
    # 192 before Step 9e's 16-byte `packs=`, 208 before Task 15's 8-byte `,unsaved`, 216 before
    # Step 9u's `,stall`, `,limit` and `,prime`
    assert len(longest) == LONGEST_LINE_LEN == 234
    # Task 6 review 1, carried out by plan Task 15: the cap is 256, with room under it; the real
    # limit is what 115200 8N1 sends in the 50 ms between two lines, 576 bytes.
    assert REPORT_MAX_LEN == 256 and LONGEST_LINE_LEN < REPORT_MAX_LEN < 115_200 // 10 // 20


def test_vbat_is_truncated_to_centivolts_and_none_without_a_reading():
    assert b"vbat=7.41 " in fmt(7419) and b"vbat=none " in fmt(None)
    # CHANGED (F-R17): threshold move only -- the reading just under VBAT_OFF_MV, 6549 under
    # 6.55 before; now 6699 under 6.70.
    assert b"vbat=6.69 " in fmt(6699)            # truncated, never rounded up past 6.70
    assert b"vbat=0.00 " in fmt(0) and b"vbat=9.99 " in fmt(9999) and b"vbat=7.05 " in fmt(7050)
    assert parse_status_line(fmt(7419)).vbat_mv == 7410


def test_packs_are_pack_a_then_pack_b_each_truncated_or_none():
    """Step 9e: `packs=<A>,<B>` right after `vbat=`, each formatted exactly as vbat is."""
    assert b" vbat=7.41 packs=7.41,8.10 revs=" in format_status_line(r())
    assert b" packs=none,none " in format_status_line(r(pack_a_mv=None, pack_b_mv=None))
    # CHANGED (F-R17): threshold move only -- 6549 (just under 6.55) before.
    assert b" packs=0.00,6.69 " in format_status_line(r(pack_a_mv=0, pack_b_mv=6699))
    for a, b in ((None, 0), (9990, None), (0, 0), (6540, 8450)):
        report = r(pack_a_mv=a, pack_b_mv=b)
        assert parse_status_line(format_status_line(report)) == report
    for kw in (dict(pack_a_mv=10_000), dict(pack_b_mv=-1), dict(pack_a_mv=7.4)):
        with pytest.raises((ValueError, TypeError)):
            format_status_line(r(**kw))


def test_config_text_is_revolutions_and_the_two_capability_flags_or_bad():
    assert config_text(JuicerConfig(2, 300.0, 0.0, True, True), 400) == "2rev,air,float"
    assert config_text(JuicerConfig(1, 300.0, 0.0, False, True), 200) == "1rev,noair,float"
    assert config_text(JuicerConfig(4, 300.0, 0.0, False, False), 800) == "4rev,noair,nofloat"
    assert config_text(None, 201) == "bad:201"
    assert config_text(None, 0) == "bad:0"


def test_an_overflow_latch_stuck_after_its_clear_is_marked_on_the_count():
    """Task 4 review 1, H-4: a hardware fault, not one more overflow."""
    assert b" ovf=3,stuck gen=1 " in format_status_line(r(ovf=3, ovf_stuck=True))
    assert b" ovf=3 gen=1 " in format_status_line(r(ovf=3))


def test_a_failed_flash_write_is_marked_on_the_count():
    """Plan Task 15 (Task 6 review 1): the box's last write of its counter log failed, so the
    count a reset would resume from is behind the one on the line. Both marks can stand."""
    assert b" revs=12,unsaved ovf=0 gen=1 " in format_status_line(r(revs=12, revs_unsaved=True))
    assert b" revs=12 ovf=0 gen=1 " in format_status_line(r(revs=12))
    both = r(revs=12, revs_unsaved=True, ovf=3, ovf_stuck=True)
    assert b" revs=12,unsaved ovf=3,stuck gen=1 " in format_status_line(both)
    assert parse_status_line(format_status_line(both)) == both
    for bad in (b"revs=12,unsaved,unsaved", b"revs=12,unsave", b"revs=12;unsaved",
                b"revs=,unsaved"):
        body = format_status_line(both).split(b" *")[0].replace(b"revs=12,unsaved", bad)
        with pytest.raises(ValueError):
            parse_status_line(body + b" *%02X\r\n" % crc8(body))


@pytest.mark.parametrize("kw", [
    dict(seq=-1), dict(seq=U32_MAX + 1), dict(why=512), dict(why=-1), dict(vbat_mv=10_000),
    dict(vbat_mv=-1), dict(revs=U32_MAX + 1), dict(ovf=-1), dict(gen=8), dict(gen=-1),
    dict(fw=""), dict(fw="x" * (FW_VERSION_MAX_LEN + 1)), dict(fw="1.0 beta"), dict(fw="1*0"),
    dict(cfg="2rev,air"), dict(cfg="bad:65536"), dict(cfg="5rev,air,float"), dict(cfg=""),
    dict(armed=True, why=1), dict(armed=1), dict(ovf_stuck=1), dict(seq=True), dict(seq=1.0),
    dict(revs_unsaved=1), dict(revs_unsaved=None),
])
def test_a_report_the_line_cannot_carry_is_refused(kw):
    """Every field is range-checked, and a line never reports a reason while it reports ARM on."""
    with pytest.raises((ValueError, TypeError)):
        format_status_line(r(**kw))


@pytest.mark.parametrize("body", [
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 gen=1 ovf=0 "      # fields swapped
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=float,air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "  # names reordered
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=01042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "      # leading zero
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=4294967296 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "  # past u32
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=1 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "       # armed + reason
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why= vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "          # empty why
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.4 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "        # one decimal
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=8 "       # gen past 7
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER  seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "      # two spaces
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "       # extra field
    b"fw=1.0.0+abc1234 cfg=2rev,air,float x=1",
    b"WLJUICE seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0 gen=1 "      # wrong prefix
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.10 revs=12873 ovf=0,full gen=1 "  # unknown ovf mark
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 revs=12873 ovf=0 gen=1 "       # packs missing
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41 revs=12873 ovf=0 gen=1 "  # one pack
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41,8.0 revs=12873 ovf=0 gen=1 "  # one decimal
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air packs=7.41,8.10 vbat=7.41 revs=12873 ovf=0 gen=1 "  # order
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
    b"JUICER seq=1042 armed=0 why=air vbat=7.41 packs=7.41;8.10 revs=12873 ovf=0 gen=1 "  # separator
    b"fw=1.0.0+abc1234 cfg=2rev,air,float",
])
def test_a_line_with_a_good_checksum_and_a_bad_format_is_refused(body):
    with pytest.raises(ValueError):
        parse_status_line(with_crc(body))


def test_the_framing_is_exact():
    line = with_crc(GOOD_BODY)
    assert parse_status_line(line) == r()
    for bad in (line[:-2] + b"\n", line[:-2], line[:-4] + line[-4:-2].lower() + b"\r\n",
                line + b"\r\n", b"\x00" + line, line.replace(b" *", b"*")):
        with pytest.raises(ValueError):
            parse_status_line(bad)


def test_a_wrong_checksum_on_a_well_formed_line_says_so():
    """A reader can tell a corrupted line from a malformed one."""
    good = with_crc(GOOD_BODY)
    bad = good[:-4] + b"%02X" % (crc8(GOOD_BODY) ^ 0x01) + b"\r\n"
    with pytest.raises(ValueError, match="checksum"):
        parse_status_line(bad)
