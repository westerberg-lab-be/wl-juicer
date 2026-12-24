# tests/test_interface_note.py
"""docs/wl-xcon-interface-note.md against the code it is written from (plan 2026-11-07 Task 17).

The note is what wl-xcon reads the status link by, and wl_xreward/status_link.py is its binding
source. Every figure the note states is read here from the code that makes it, or from the
document the note cites for it; none is restated as a literal of its own, so a change to the code
that the note does not follow fails here."""
import re
from pathlib import Path

import pytest

from tests.ccore import FIRMWARE
from tests.test_supervisor_abandon import (
    ALL_SHAPES,
    ATTRIBUTION_WINDOW_MS,
    CLOCK_ALIGNMENT_TOLERANCE_MS,
    CLOCK_SCALES,
    LEAD,
    LINE_MS,
    PERSIST_STALL_MS,
    STATUS_EDGE_LAG_MAX_MS,
    frame_ms_of,
)
from wl_xreward import status_link
from wl_xreward.status_link import (
    FW_VERSION_MAX_LEN,
    LONGEST_LINE_LEN,
    REPORT_MAX_LEN,
    STATUS_PREFIX,
    U32_MAX,
    WHY_NAMES,
    StatusReport,
    crc8,
    format_status_line,
    parse_status_line,
    vbat_text,
)
from wl_xreward.supervisor import (
    MAX_REVOLUTIONS,
    MIN_REVOLUTIONS,
    POLICY_GENERATION_MAX,
    REPORT_HEARTBEAT_MS,
    REPORT_MIN_SPACING_MS,
    REVS_PERSIST_EVERY,
    STEPS_PER_REVOLUTION,
    TUBE_RESET_HOLD_MS,
    VBAT_OFF_MV,
    VBAT_ON_MV,
)

ROOT = Path(__file__).resolve().parents[1]
NOTE = ROOT / "docs" / "wl-xcon-interface-note.md"
WLXCON_SUBSECTION = "### What wl-xcon's own documents say"


def note() -> str:
    return NOTE.read_text(encoding="utf-8")


def opening_paragraph(text: str) -> str:
    """The first paragraph after the title that is not the Step 9o draft banner (a `> ` block)."""
    return next(p for p in text.split("\n\n")[1:] if not p.startswith(">"))


def flat(text: str) -> str:
    """Line breaks and runs of spaces as one space, so a figure wrapped across lines still reads."""
    return re.sub(r"\s+", " ", text)


def section(text: str, title: str) -> str:
    """The `## ` section whose heading contains `title`, up to the next `## ` heading."""
    m = re.search(r"^## [^\n]*" + re.escape(title) + r"[^\n]*\n(.*?)(?=^## |\Z)", text,
                  re.M | re.S)
    assert m, f"no section headed {title!r}"
    return m.group(1)


def example_lines(text: str) -> list[bytes]:
    """Every complete status line in a fenced block: starts JUICER, ends with its checksum."""
    blocks = re.findall(r"^```\n(.*?)^```", text, re.M | re.S)
    return [(line + "\r\n").encode("ascii") for block in blocks for line in block.splitlines()
            if re.fullmatch(STATUS_PREFIX + r" .* \*[0-9A-F]{2}", line)]


def example_line(text: str) -> bytes:
    return example_lines(text)[0]


def table_first_column(text: str) -> list[str]:
    """The backticked name opening each row of the markdown tables in `text`."""
    return re.findall(r"^\| `([a-z]+)` \|", text, re.M)


def line_fields() -> list[str]:
    """The field names in the order format_status_line writes them."""
    line = format_status_line(StatusReport(seq=0, armed=False, why=0, vbat_mv=None, revs=0, ovf=0,
                                           gen=0, fw="x", cfg="bad:0"))
    return [tok.split(b"=")[0].decode() for tok in line.split()[1:-1]]


def fields_in_note(text: str) -> list[str]:
    return table_first_column(section(text, "The line"))


# --------------------------------------------------------------------------- what the note is

def test_the_note_opens_by_saying_the_link_is_not_evidence_of_delivery():
    first = opening_paragraph(note())        # the paragraph after the title (and the draft banner)
    assert "not evidence" in first and "witness" in first


def test_the_example_line_in_the_note_parses_with_a_valid_crc():
    lines = example_lines(note())
    assert len(lines) >= 2
    for line in lines:
        report = parse_status_line(line)              # raises on any bad field or checksum
        assert report is not None and format_status_line(report) == line
        body, hh = line[:line.rindex(b" *")], line[line.rindex(b" *") + 2:-2]
        assert int(hh, 16) == crc8(body)
    assert parse_status_line(example_line(note())).armed


def test_the_note_lists_every_field_in_the_order_the_firmware_sends():
    assert fields_in_note(note()) == line_fields()
    template = re.search(r"^" + STATUS_PREFIX + r" seq=<[^\n]*\*HH$", note(), re.M)[0]
    assert re.findall(r"(?:^| )([a-z]+)=", template) == line_fields()


def test_the_examples_show_each_mark_the_note_documents():
    reports = [parse_status_line(line) for line in example_lines(note())]
    assert any(r.revs_unsaved for r in reports) and any(not r.armed and r.why for r in reports)
    marked = section(note(), "The line")
    assert f",{status_link.REVS_UNSAVED_MARK}" in marked and f",{status_link.OVF_STUCK_MARK}" in marked
    # Task 15, ruling F-R28 (5): the meaning `,unsaved` keeps.
    assert "the count a reset would resume from is behind the one shown" in flat(marked)


def test_the_note_states_the_attribution_rule():         # ruling F-R16b, spec §2.2
    rule = flat(section(note(), "Attributing an arm"))
    assert f"{ATTRIBUTION_WINDOW_MS} ms" in rule and "unannounced" in rule
    assert f"±{CLOCK_ALIGNMENT_TOLERANCE_MS} ms" in rule
    assert ATTRIBUTION_WINDOW_MS == max(frame_ms_of(s) for s in ALL_SHAPES)


def test_the_arm_edge_lateness_and_the_window_margins_are_the_boxs():
    """The edge's lateness is the box's figure (ruling F-R28 (3), STATUS_EDGE_LAG_MAX_MS), not
    the wire's alone; the margins are tests/test_supervisor_abandon.py's arithmetic."""
    rule = flat(section(note(), "Attributing an arm"))
    fm = [frame_ms_of(s) for s in ALL_SHAPES]
    slow, fast = max(CLOCK_SCALES.values()), min(CLOCK_SCALES.values())
    newest_true = (max(fm) - LEAD) * slow + STATUS_EDGE_LAG_MAX_MS + CLOCK_ALIGNMENT_TOLERANCE_MS
    oldest_other = (min(fm) + min(fm) - LEAD) * fast - CLOCK_ALIGNMENT_TOLERANCE_MS
    assert f"**{STATUS_EDGE_LAG_MAX_MS:.1f} ms**" in rule
    assert f"{min(fm) - LEAD}–{max(fm) - LEAD} ms" in rule
    assert f"at most {round(newest_true)} ms before the edge" in rule
    assert f"{round(ATTRIBUTION_WINDOW_MS - newest_true)} ms inside the window" in rule
    assert f"{round(ATTRIBUTION_WINDOW_MS - newest_true)} ms margin" in rule
    assert f"{round(oldest_other)} ms or more before the edge" in rule
    assert newest_true < ATTRIBUTION_WINDOW_MS < oldest_other
    # The figures the brief gave before Tasks 13 and 15 moved them are gone.
    assert "0–50 ms late" not in rule and "17 ms on the wire" not in rule


def test_the_note_says_where_wl_xcon_documents_nothing():
    """CLAUDE.md: a passage that does not exist is an open item, never invented."""
    sub = flat(note()[note().index(WLXCON_SUBSECTION):])
    assert "No passage says how wl-xcon timestamps" in sub
    assert "No passage says how wl-xcon aligns its clock" in sub
    assert re.search(r"origin/main` `[0-9a-f]{8}`", sub)
    assert sub.count("Open item") == 4


# --------------------------------------------------------------------------- the line's figures

def test_the_crc_is_the_reference_parsers():
    text = flat(section(note(), "The line"))
    assert f"polynomial 0x{crc8(bytes([1])):02X}" in text          # one bit in: the polynomial out
    assert f"initial value 0x{crc8(b''):02X}" in text
    assert f'`crc8(b"123456789") == 0x{crc8(b"123456789"):02X}`' in text
    assert "no reflection, no final XOR" in text and "no reflection, no final XOR" in status_link.__doc__


def test_the_lengths_are_the_codes_in_both_languages():
    text = flat(section(note(), "The line"))
    assert f"The longest line the box makes is {LONGEST_LINE_LEN} bytes" in text
    assert f"should hold {REPORT_MAX_LEN}" in text and "(`REPORT_MAX_LEN`" in text
    assert f"1–{FW_VERSION_MAX_LEN} of `[0-9A-Za-z.+_-]`" in text
    header = (FIRMWARE / "core" / "wlj_core.h").read_text()
    assert int(re.search(r"#define WLJ_REPORT_MAX_LEN (\d+)u", header)[1]) == REPORT_MAX_LEN
    assert int(re.search(r"#define WLJ_LONGEST_LINE_LEN (\d+)u", header)[1]) == LONGEST_LINE_LEN
    assert "2^32" in text and U32_MAX + 1 == 2 ** 32


def test_the_timing_figures_are_the_supervisors():
    """Final whole-branch review, M-3: the line's timing as the box keeps it, not as the Python
    oracle does (which formats a line whole, in its tick): a line waits for the last one to finish
    (LINE_MS for the longest, from the 256-byte cap) and for one flash write of the count
    (PERSIST_STALL_MS), both from tests/test_supervisor_abandon.py, which
    tests/test_firmware_build.py holds to the image."""
    text = flat(section(note(), "When a line goes out"))
    assert f"never less than {REPORT_MIN_SPACING_MS} ms after the last line began, and never " \
           "before the last line has finished, whichever is later" in text
    assert f"up to {LINE_MS:.1f} ms for the longest" in text
    assert f"stall it {PERSIST_STALL_MS:.1f} ms more" in text
    change_max = max(REPORT_MIN_SPACING_MS, LINE_MS) + PERSIST_STALL_MS
    assert f"up to about {round(change_max)} ms after the last line began" in text
    assert f"on the box up to about {round(change_max)} ms" in flat(section(note(), "Coalescing"))
    assert f"on the box up to about {round(change_max)} ms" in flat(status_link.__doc__)
    heartbeat_max = REPORT_HEARTBEAT_MS + LINE_MS + PERSIST_STALL_MS
    assert f"A heartbeat about every {REPORT_HEARTBEAT_MS} ms" in text
    assert f"**about {round(heartbeat_max)} ms**" in text
    assert f"at most about {round(heartbeat_max)} ms apart" in flat(section(note(), "must not do"))
    assert f"at most about {round(heartbeat_max)} ms from the end" in flat(status_link.__doc__)
    # what the box does not keep is gone (the oracle's "first tick after", "at least every")
    for untrue in ("goes out on the first tick after them", "at least every",
                   "the heartbeat is at most 1000 ms", "only in the 50 ms before an arm"):
        assert untrue not in flat(note()) and untrue not in flat(status_link.__doc__), untrue
    silence = re.search(r"\*\*(\d+) ms with no valid line", text)[1]
    assert int(silence) > heartbeat_max
    assert f"Treat {silence} ms of silence as unplugged or dead" in flat(status_link.__doc__)
    assert f"{REPORT_MIN_SPACING_MS} ms after it cleared" in flat(section(note(), "Coalescing"))


def test_the_reasons_are_listed_in_the_lines_order_with_the_codes_figures():
    reasons = section(note(), "`armed` and the reasons")
    assert table_first_column(reasons) == list(WHY_NAMES)
    rows = {name: flat(row) for name, row in re.findall(r"^\| `([a-z]+)` \|(.*)$", reasons, re.M)}
    assert (f"below {vbat_text(VBAT_OFF_MV)} V and not yet back to {vbat_text(VBAT_ON_MV)} V"
            in rows["battery"])
    assert (f"{STEPS_PER_REVOLUTION}-step revolutions from {MIN_REVOLUTIONS} to "
            f"{MAX_REVOLUTIONS}" in rows["preset"])
    assert f"N from {MIN_REVOLUTIONS} to {MAX_REVOLUTIONS}" in flat(section(note(), "The line"))


def test_the_field_details_are_the_codes():
    text = flat(section(note(), "The line"))
    doc = flat(status_link.__doc__)
    assert f"{STEPS_PER_REVOLUTION} steps a revolution" in text
    assert f"held {TUBE_RESET_HOLD_MS} ms" in text
    assert f"at most {REVS_PERSIST_EVERY} revolutions later" in text
    assert f"REVS_PERSIST_EVERY" in doc and f"at most {REVS_PERSIST_EVERY} revolutions" in doc
    for phrase in ("below 3.00 V", "about 1.55 V", "never `== 0.00`", "about 5 ms",
                   "truncated to 10 mV", "4/s leaves no rested tick"):
        assert phrase in doc, phrase
    for phrase in ("below 3.00 V", "about 1.55 V", "never `== 0.00`", "about 5 ms",
                   "truncated to 10 mV", "no rested tick"):
        assert phrase in text, phrase
    gen = flat(section(note(), "`gen` and `fw`"))
    assert f"1 to {POLICY_GENERATION_MAX}" in gen and f"0–{POLICY_GENERATION_MAX}" in text


def test_the_versions_are_flash_pys():
    doc = (FIRMWARE / "tools" / "flash.py").read_text()
    gen = flat(section(note(), "`gen` and `fw`"))
    for form in ("<M>.<m>.<p>+<hash7>", "0.0.0-dev+<hash7>", ".dirty", ".debug", "fw-v<M>.<m>.<p>"):
        assert form in doc and form in gen, form


# --------------------------------------------------------------------------- the physical layer

def test_the_framing_is_the_uarts():
    uart = (FIRMWARE / "platform" / "g030" / "uart.c").read_text()
    m = re.search(r"(\d+) baud, (8N1)", uart)
    assert f"{m[1]} baud, {m[2]}" in flat(section(note(), "The physical layer"))


def test_the_host_receivers_pinout_is_the_datasheets_as_part_selection_records_it():
    """Step 9o Part A: the M8's pad-to-contact table (part-selection §11.3, retired) became the
    host receiver's pin table. Each row's pin and name are read from part-selection §19.1's
    receiver line, so a change on either side fails here."""
    ps = flat((ROOT / "hardware" / "part-selection.md").read_text())
    rx = ps[ps.index("**Receiver: Broadcom HFBR-2412TZ**"):][:600]
    assert "2 VCC, 3 and 7 COMMON, 6 DATA" in rx
    rows = re.findall(r"^\| (\d) \| (VCC|COMMON|DATA) \|", note(), re.M)
    assert rows == [("2", "VCC"), ("3", "COMMON"), ("7", "COMMON"), ("6", "DATA")]


# Each figure is taken from part-selection §11 or §19 by its pattern there, then looked for in the
# note's §1 in the note's own wording: so a change to either side fails here. Step 9o Part A: the
# isolator's figures (SLLSER9E, §11.1 and §11.4) went with the isolator; the fiber's stand in their
# place.
PART_SELECTION_FIGURES = [
    # (pattern in part-selection.md, the note's wording of the captured figure)
    (r"\*\*Transmitter: Broadcom (HFBR-1414TZ)\*\*", "Broadcom {}, threaded ST"),             # §19.1
    (r"\*\*Receiver: Broadcom (HFBR-2412TZ)\*\*", "Broadcom {}, threaded ST, VCC"),           # §19.1
    (r"VCC (4\.75)–(5\.25) V; every characteristic", "VCC {}–{} V"),                          # §19.1
    (r"\*\*To 3\.3 V into an LVC541: (\d+) Ω to (\d\.\d+) kΩ\*\*", "it must be {} Ω to {} kΩ"),  # §19.2
    (r"To 5 V: (\d+) Ω to (\d+\.\d) kΩ", "To 5 V it must be {} Ω to {} kΩ"),               # §19.2
    (r"IOH ≤ (250) µA dark", "leaks up to {} µA"),                                                # §19.1
    (r"An (820) nm LED", "Light at {} nm"),                                                       # §19.1, the LED
    (r"(AN2606 Rev 71), §47\.1 Table 106", "{} Table 106"),                                # §11.2
    (r"Anything it then sends is (8E1 ACK bytes)", "{}"),                                   # §11.2
]


@pytest.mark.parametrize("pattern, wording", PART_SELECTION_FIGURES)
def test_the_physical_figures_are_the_part_selections_in_the_notes_words(pattern, wording):
    source = flat((ROOT / "hardware" / "part-selection.md").read_text())
    m = re.search(pattern, source)
    assert m, pattern
    assert wording.format(*m.groups()) in flat(section(note(), "The physical layer"))


def test_the_note_states_where_the_witness_is_recorded_as_wl_sync_has_it():
    """Step 9l (ruling R-L73): wl-sync accepted Ask 1, as J5B in rev B. Step 9o fix round 4 (wl-xcon's
    F2): rev B's fiber design replaces J5B with a fiber receiver on the same RWD_WIT net. The note
    pins wl-sync's state at a named commit on a named branch, not merged, and marks the copper path
    superseded. Re-read wl-sync at a newer commit before changing these. Step 9r: re-read at 921608c,
    whose netlist-contract.json carries the 2.2 kOhm R265."""
    text = note()
    opening = flat(opening_paragraph(text))
    assert "`J5B`, which wl-sync accepted in rev B" in opening and "not yet built or merged" in opening
    assert "`J5B` is removed" in opening and "fiber receiver on the same `RWD_WIT` net" in opening
    assert "fallback was not taken" in opening
    today = flat(re.search(r"\*\*Where the witness is recorded, today\.\*\*(.*?)\n\n", text,
                           re.S)[1])
    assert "`921608c` on its branch `breakout-rev-b`" in today
    assert "not merged to `main`" in today and "hash may move" in today
    assert "2026-12-14-breakout-rev-b-fiber-design.md" in today
    assert "ST receiver onto rev B's existing `RWD_WIT` net" in today and "GPIO18" in today
    assert "`J5B`'s witness input is removed" in today and "no electrical fallback" in today
    assert "`R265` at **2.2 kΩ**" in today and "draft's §2.2" in today
    assert "*Superseded by Step 9o:*" in today and "ruling 93" in today
    assert "`RWD_WIT_BNC`" in today and "J5B RWD WITNESS" in today
    assert "unanswered" not in today and "unconnected-(J5B-B_In-Pad3)" not in today
    attribution = flat(section(text, "Attributing an arm"))
    assert "whichever system records it" in attribution
    assert "(wl-sync)" not in attribution and "wl-sync `J5B`)" not in attribution


def test_the_note_says_what_a_host_does_with_silence_cfg_and_a_seq_restart():
    """Step 9r (wl-xcon's review, findings 2, 4 and 5). Silence is not armed and pauses rewards; the
    box's dose size is checked; an MCU reset restarts seq and is not a power cycle."""
    silence = flat(section(note(), "When a line goes out"))
    assert "**It means not armed: warn staff, and send no reward until a valid line reads" in silence
    assert "A `seq` restart is not proof of a power cycle" in silence and "all three" in silence
    line = flat(section(note(), "The line"))
    assert "**before the first reward and on every line**" in line
    assert "a commanded dose was dropped" in line and "one dose for each count as **uncertain**" in line
    never = flat(section(note(), "must not do"))
    assert "Send a reward while `cfg`'s `<N>rev` differs from the session's calibration" in never
    assert "Send a reward after 2500 ms without a valid line" in never


def test_every_path_the_note_cites_in_this_repository_exists():
    text = note()
    ours = text[:text.index(WLXCON_SUBSECTION)] + text[text.index("## 8."):]
    ours = re.sub(r"\*\*Where the witness is recorded, today\.\*\*.*?\n\n", "", ours,
                  flags=re.S)                          # wl-sync's paths, pinned above
    paths = set(re.findall(r"`((?:docs|wl_xreward|firmware|tests|hardware)/[^`\s]+)`", ours))
    assert paths
    for p in sorted(paths):
        assert (ROOT / p).exists(), p
