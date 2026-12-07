"""No two text items on any committed sheet share an anchor (Step 9h review 1, M-4).

Every generator places its documentation notes as one Sch.text() per line, stacked at a
fixed pitch from a fixed start per note. A note that grew past its band printed its tail
over the next note's head: the interface sheet had 38 such lines (NOTE1 over NOTE2, with
Step 9h's own 0.613 mA and 1 % text among them), the sequencer 85 and the power sheet 2.
Netlist, BOM and ERC never see it; only a reader of the sheet does. The generators now
start each note at max(its slot, the end of the note above), and this test holds every
sheet to it.
"""
import collections
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHEETS = sorted((ROOT / "hardware" / "juicer").rglob("*.kicad_sch"))

TEXT = re.compile(r'\(text "((?:[^"\\]|\\.)*)"\s*\(at ([-\d.]+) ([-\d.]+)')


def anchors(path):
    body = path.read_text()
    found = TEXT.findall(body)
    # Every top-level text item must be seen, or an unparsed one could hide an overlap.
    assert len(found) == body.count('(text "'), f"{path.name}: unparsed (text ...) items"
    return found


@pytest.mark.parametrize("sheet", SHEETS, ids=[p.name for p in SHEETS])
def test_no_two_text_items_share_an_anchor(sheet):
    at = collections.defaultdict(list)
    for text, x, y in anchors(sheet):
        at[(round(float(x), 2), round(float(y), 2))].append(text[:60])
    shared = {xy: t for xy, t in at.items() if len(t) > 1}
    assert not shared, f"{sheet.name}: {len(shared)} shared anchors, e.g. " + "; ".join(
        f"{xy}: {t}" for xy, t in list(shared.items())[:3])


def test_the_check_sees_an_overprint(tmp_path):
    """Negative control: two notes at one anchor must be caught."""
    sheet = tmp_path / "x.kicad_sch"
    sheet.write_text('(kicad_sch\n\t(text "A"\n\t\t(at 20.32 30.48 0)\n\t)\n'
                     '\t(text "B"\n\t\t(at 20.32 30.48 0)\n\t)\n)\n')
    with pytest.raises(AssertionError, match="shared anchors"):
        test_no_two_text_items_share_an_anchor(sheet)


def test_every_sheet_is_checked():
    names = {p.name for p in SHEETS}
    assert {"juicer.kicad_sch", "power.kicad_sch", "interface.kicad_sch",
            "sequencer.kicad_sch", "drive.kicad_sch", "sensors.kicad_sch"} <= names
