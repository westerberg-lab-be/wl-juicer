"""The locked bill of materials, hardware/juicer/juicer-bom.csv (Task 11).

What it must be, and why each check exists:

- Every cell filled. wl-shook's BOM went to the fab with a blank Qty column.
- Every schematic reference appears exactly once, and nothing else does. The references are
  read off the committed sheets themselves (on-board and off-board symbols alike), not off
  kicad-cli's netlist, which leaves out off-board symbols (BT1, BT2, FL1-FL4).
- Each line's quantity is its reference count; each reference's footprint and value are the
  sheet's.
- DNP agrees with the sheets. No symbol on this board is DNP, so neither is any line.
- Every assembled line names a manufacturer and MPN; the off-board symbols are bought
  separately and never assembled.
- The values the rulings fixed resolve to the parts they fixed.

No kicad-cli here: hardware/gen/gen_juicer_bom.py needs it to regenerate the file, but this
reads only committed text.
"""
import csv
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import SHEETS, _symbol_blocks  # noqa: E402

BOM = REPO_ROOT / "hardware" / "juicer" / "juicer-bom.csv"
COLUMNS = ["Line", "References", "Qty", "Schematic value", "Footprint", "Placement", "DNP",
           "Manufacturer", "MPN", "Supplier", "Supplier PN", "Notes"]
ASSEMBLED = ("PCBWay SMT", "PCBWay THT")


@pytest.fixture(scope="module")
def rows():
    with BOM.open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS, reader.fieldnames
        return list(reader)


@pytest.fixture(scope="module")
def symbols():
    """ref -> {"Value", "Footprint", "on_board", "dnp"} for every symbol in the BOM, every
    placed unit agreeing. Symbols kept out of the BOM (`in_bom no`: the net ties NT1/NT2,
    interface sheet's net_ties_out_of_bom()) are copper, not parts."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            props = dict(re.findall(r'\(property "([^"]+)" "([^"]*)"', block))
            ref = props["Reference"]
            if ref.startswith("#") or "(in_bom no)" in block:
                continue                 # power symbols; NT1/NT2, net ties of copper only
            rec = {"Value": props["Value"], "Footprint": props["Footprint"],
                   "on_board": "(on_board yes)" in block, "dnp": "(dnp yes)" in block}
            if ref in out:
                assert out[ref] == rec, (ref, out[ref], rec)
            out[ref] = rec
    return out


def _by_ref(rows):
    return {ref: r for r in rows for ref in r["References"].split() if ref != "--"}


def test_every_cell_is_filled(rows):
    blank = [(r["Line"], c) for r in rows for c in COLUMNS if not r[c].strip()]
    assert not blank, blank


def test_lines_are_numbered_in_order_and_quantities_are_counts(rows):
    assert [r["Line"] for r in rows] == [str(i) for i in range(1, len(rows) + 1)]
    for r in rows:
        refs = r["References"].split()
        if refs == ["--"]:
            assert int(r["Qty"]) > 0, r
        else:
            assert int(r["Qty"]) == len(refs), r


def test_every_schematic_reference_appears_exactly_once(rows, symbols):
    listed = [ref for r in rows for ref in r["References"].split() if ref != "--"]
    dupes = sorted({x for x in listed if listed.count(x) > 1})
    assert not dupes, dupes
    assert set(listed) == set(symbols), (sorted(set(symbols) - set(listed)),
                                         sorted(set(listed) - set(symbols)))


def test_values_and_footprints_are_the_sheets(rows, symbols):
    by_ref = _by_ref(rows)
    for ref, sym in symbols.items():
        line = by_ref[ref]
        assert sym["Value"] in line["Schematic value"].split(" | "), (ref, sym, line["Line"])
        want = sym["Footprint"] or "none (off-board)"
        assert line["Footprint"] == want, (ref, want, line["Footprint"])


def test_dnp_agrees_with_the_sheets(rows, symbols):
    """No symbol is DNP on this board; a DNP part would need a DNP line of its own."""
    assert not [ref for ref, s in symbols.items() if s["dnp"]]
    assert {r["DNP"] for r in rows} == {"No"}


def test_every_on_board_part_is_assembled_with_an_mpn_and_has_a_land(rows, symbols):
    by_ref = _by_ref(rows)
    for ref, sym in symbols.items():
        line = by_ref[ref]
        if sym["on_board"]:
            assert sym["Footprint"], f"{ref} has no footprint"
            assert line["Placement"] in ASSEMBLED, (ref, line["Placement"])
            assert line["Manufacturer"] and line["MPN"], ref
        else:
            assert line["Placement"] == "Off-board", (ref, line["Placement"])


def test_the_off_board_symbols_are_bought_separately(rows):
    by_ref = _by_ref(rows)
    for ref in ("BT1", "BT2", "FL1", "FL2", "FL3", "FL4"):
        assert by_ref[ref]["Placement"] == "Off-board", ref
    assert by_ref["FL1"]["MPN"] == "4400-093LF"


@pytest.mark.parametrize("refs, mpn", [
    (("U4", "U5"), "LTC4414IMS8#TRPBF"),                 # Step 9m, R-L75
    (("R17",), "ERJ-3EKF1000V"),                          # 100 ohm 1 %, R-L68
    (("R18",), "ERJ-3EKF3601V"),                          # 3.6k 1 %, R-L68
    (("R58",), "ERJ-3EKF8203V"),                          # 820k hold RC, R-L55
    (("R12", "R95"), "ERA-3AEB103V"),                     # VBAT string, 0.1 %
    (("R94",), "ERA-3AEB203V"),
    (("U32", "U33", "U34", "U35", "U38", "U45", "U46", "U48", "U49"), "SN74HC74DR"),  # R-L47/50
    (("U6", "U9"), "TLP291(GB,SE"),                       # rank GB, R-L60
    (("TVS1", "TVS2"), "CDSOD323-T08L"),                  # R-L64
    (("Q1", "Q2", "Q5"), "SIRA01DP-T1-GE3"),              # R-L67
    (("J4", "J5"), "112404"),                             # Amphenol RF, not TE 1-1478204-0
    (("SW1",), "450301014042"),
    (("Y1",), "ABL-4.096MHZ-B2"),
])
def test_the_rulings_parts(rows, refs, mpn):
    by_ref = _by_ref(rows)
    assert {by_ref[r]["MPN"] for r in refs} == {mpn}


def test_r9_and_r10_are_one_thin_film_series():
    """0.1 %, 25 ppm, one series so the TCRs track (gen_juicer_power.py, the 3.36k/1.07k
    divider)."""
    with BOM.open(newline="") as f:
        by_ref = _by_ref(list(csv.DictReader(f)))
    assert by_ref["R9"]["MPN"][:4] == by_ref["R10"]["MPN"][:4] == "TNPW"
    assert by_ref["R9"]["MPN"].endswith("BEEA") and by_ref["R10"]["MPN"].endswith("BEEA")


def test_the_items_with_no_symbol_are_listed(rows):
    loose = {r["MPN"] for r in rows if r["References"] == "--"}
    for mpn in ("0297003.WXNV", "60900213421", "0443164251", "77-12-3648-02400",
                "25H-1621-OEM", "NEMA11-13-01D-AMT112S", "AMT-17C-1-036", "XHP-4", "PHR-5"):
        assert mpn in loose, mpn
    unions = [r for r in rows if r["Schematic value"].startswith("Barb union")]
    assert len(unions) == 1 and unions[0]["Qty"] == "2"


def test_the_pcbway_upload_is_the_assembled_lines(rows):
    """juicer-bom-pcbway.csv: PCBWay's turnkey columns, exactly the assembled lines."""
    path = REPO_ROOT / "hardware" / "juicer" / "juicer-bom-pcbway.csv"
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == ["Line#", "Qty", "Designator", "MPN", "Manufacturer",
                                     "Description", "Package", "Type"]
        up = list(reader)
    assembled = [r for r in rows if r["Placement"] in ASSEMBLED]
    assert len(up) == len(assembled)
    for u, r in zip(up, assembled):
        assert all(u[c].strip() for c in u), u
        assert u["Designator"].split(",") == r["References"].split()
        assert (u["MPN"], u["Qty"]) == (r["MPN"], r["Qty"])
        assert u["Type"] == ("THT" if r["Placement"] == "PCBWay THT" else "SMD")
