"""The locked bill of materials, hardware/juicer/juicer-bom.csv (Task 11).

What it must be, and why each check exists:

- Every cell filled. wl-shook's BOM went to the fab with a blank Qty column.
- Every schematic reference appears exactly once, and nothing else does. The references are
  read off the committed sheets themselves (on-board and off-board symbols alike), not off
  kicad-cli's netlist, which leaves out off-board symbols (BT1, BT2, FL1-FL4).
- Each line's quantity is its reference count; each reference's footprint and value are the
  sheet's.
- DNP agrees with the sheets: the four unused links of the index gate, and nothing else.
- Every assembled line names a manufacturer and MPN; the off-board symbols are bought
  separately and never assembled. The pass devices and their heatsinks (Q12, Q19, HS1, HS2)
  are on the board but fitted by hand with their insulators (review M-8), and no other
  on-board part is.
- Each on-board MPN's package is its footprint's (review M-12): the package is recorded per
  MPN below, from DigiKey's "Package / Case" (2026-12-08) or the maker's sheet.
- Placeholders ("none", "no MPN yet", ...) stand only in the lines allowed them (M-12).
- The PCBWay upload marks every ruling-fixed line NO SUBSTITUTION, with its ruling (I-1).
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
# On the board, fitted by hand at build with the insulator stack (gen_juicer_bom.py
# HAND_FIT_ON_BOARD; design-review BL-26).
HAND_FIT_REFS = {"Q12", "Q19", "HS1", "HS2"}


@pytest.fixture(scope="module")
def rows():
    with BOM.open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS, reader.fieldnames
        return list(reader)


@pytest.fixture(scope="module")
def symbols():
    """ref -> {"Value", "Footprint", "on_board", "dnp"} for every symbol in the BOM, every
    placed unit agreeing. Symbols kept out of the BOM (`in_bom no`: until Step 9o the net ties
    NT1/NT2, interface sheet's net_ties_out_of_bom(); none now) are copper, not parts."""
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


DNP_REFS: set = set()    # the index gate's DNP links went with fix round 1's select headers


def test_dnp_agrees_with_the_sheets(rows, symbols):
    """Nothing is DNP since Step 9n fix round 1 (review I-1): the index gate's six 0R lands, of which
    four were DNP and any one fitted beside the bypass link shorted a logic output to +5V, became
    two 1x3 headers with one shunt each. A DNP part would be on a line of its own that nobody fits."""
    assert {ref for ref, s in symbols.items() if s["dnp"]} == DNP_REFS
    for r in rows:
        dnp = set(r["References"].split()) <= DNP_REFS
        assert (r["DNP"], r["Placement"] == "Not fitted") == ("Yes" if dnp else "No", dnp), r


def test_every_on_board_part_is_assembled_with_an_mpn_and_has_a_land(rows, symbols):
    by_ref = _by_ref(rows)
    for ref, sym in symbols.items():
        line = by_ref[ref]
        if sym["on_board"]:
            assert sym["Footprint"], f"{ref} has no footprint"
            want = (("Hand-fit at build",) if ref in HAND_FIT_REFS else
                    ("Not fitted",) if ref in DNP_REFS else ASSEMBLED)
            assert line["Placement"] in want, (ref, line["Placement"])
            assert line["Manufacturer"] and line["MPN"], ref
        else:
            assert line["Placement"] == "Off-board", (ref, line["Placement"])


def test_the_off_board_symbols_are_bought_separately(rows):
    by_ref = _by_ref(rows)
    for ref in ("BT1", "BT2", "FL1", "FL2", "FL3", "FL4", "SW1", "SW8", "SW9", "SW10"):
        assert by_ref[ref]["Placement"] == "Off-board", ref
    assert by_ref["FL1"]["MPN"] == "4400-093LF"


@pytest.mark.parametrize("refs, mpn", [
    (("U4", "U5"), "LTC4414IMS8#TRPBF"),                 # Step 9m, R-L75
    # Step 9o Part A: R17, R18, U6, U9, TVS1, TVS2, J4 and J5 are retired with the BNC loops; the
    # fiber parts' rulings (the owner's decisions of 2026-12-14; AV02-0176EN) stand in their rows.
    (("R19",), "ERJ-3EKF2201V"),                          # 2.2k 1 %, the pull-up rule (fiber_links)
    (("R3",), "ERA-3AEB1242V"), (("R4",), "ERA-3AEB4021V"),   # +5V inside 4.75-5.25 V (Step 9o)
    (("R213", "R215"), "RC2512FK-0743RL"),                # 43R 1 % 1 W: 62-87 mA (Step 9o)
    (("Q201", "Q202"), "AO3400A"),                        # the LED switches (Step 9o)
    (("U204",), "HFBR-2412TZ"), (("U206", "U207"), "HFBR-1414TZ"),   # threaded ST (Step 9o)
    (("U205",), "CD74HC14M96"),                           # HC, not HCT: VT- 0.9 V (Step 9o)
    (("R218",), "ERJ-3EKF1002V"), (("C214",), "GCM1885C1H103JA16D"),  # lit-width filter (fix round 1, I-2)
    (("R13",), "CHV1206-FX-1004ELF"),                     # 1206 HV, BL-37 (Task 12)
    (("R58",), "ERJ-3EKF8203V"),                          # 820k hold RC, R-L55
    (("R12", "R95"), "ERA-3AEB103V"),                     # VBAT string, 0.1 %
    (("R94",), "ERA-3AEB203V"),
    (("U32", "U33", "U34", "U35", "U38", "U45", "U46", "U48", "U49", "U203"),
     "SN74HC74DR"),                                       # R-L47/50; U203 is GL (Part 1b)
    (("Q1", "Q2", "Q5"), "SIRA01DP-T1-GE3"),              # R-L67
    (("SW1",), "100SP1T1B1M1REH"),                        # panel toggle, gold (2026-12-12)
    (("SW8", "SW9"), "ISR3SAD200"),                       # panel PRIME, PURGE
    (("SW10",), "IPR1SAD2"),                              # PURGE, stays in (Step 9v)
    (("J13",), "0430450413"), (("J14",), "0436500316"),   # gold Micro-Fit, one finish
    (("Y1",), "ABL-11.0592MHZ-B2"),                       # 675 Hz step clock (Step 9n)
    (("D1",), "PTVS5V0S1UR,115"),                         # R-L79
    (("C7", "C12", "C17"), "CL32B226KAJNNNE"),            # R-L79: >= 10 uF after DC bias
    (("C22",), "C1206C103KDRACTU"),                       # 1 kV bond cap, review M-9
    (("Q12", "Q19"), "IRL510PBF"),                        # logic level (Step 9n)
    (("U53",), "MCP6002T-I/SN"),                          # rail-to-rail (Step 9n)
    (("C86", "C89"), "C0603C152J5GACTU"),                 # 1.5 nF C0G (Step 9n)
    (("HS1", "HS2"), "531102B02500G"),                    # 10.4 C/W (Step 9n)
    (("U201",), "SN74HC11DR"),                            # index gate (Step 9n)
    (("J201", "J202"), "61300311121"),                    # index-gate selects (fix round 1)
    (("U202",), "CD74HC14M96"),                           # encoder input Schmitt (fix round 1)
    (("D201", "D202"), "TPD2E1B06DRLR"),                  # encoder ESD (fix round 1)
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
    # Step 9o: the clip-on ferrites (0443164251, one per coax) went with the coax; the ST ports' nuts
    # (C&K 472706201, ruling R-L96; the HFBR-4411Z kit until then)
    # nut kit (the ST ports through the wall) is new.
    for mpn in ("0297003.WXNV", "60900213421", "472706201", "DSTCP-RSTADPTN", "EFA02-43-002", "HQ011EMS",
                "25H-1621-OEM", "9802.740", "81010.601", "XHP-4", "PHR-5",
                "0430250400", "0436450300", "0430300008"):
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


def test_the_insulator_stack_is_on_the_bom(rows):
    """Q12/Q19 and HS1/HS2 are hand-fit (M-8), so everything between them is listed: one
    Sil-Pad, shoulder washer, screw and nut per pass device."""
    loose = {r["MPN"]: r for r in rows if r["References"] == "--"}
    for mpn in ("SP900S-0.009-00-54", "3049", "9901", "4694"):
        assert loose[mpn]["Qty"] == "2" and loose[mpn]["Placement"] == "Hand-fit at build", mpn


# MPN -> package, as DigiKey's "Package / Case" gives it (read-only lookups, 2026-12-08) or,
# where DigiKey's parametrics are blank, the maker's own package name (marked "maker").
# Electromechanical parts have no package code: their land is pinned by name instead, in LANDS.
PACKAGE = {
    "CL32B226KAJNNNE": "1210", "GRM31C5C1H104JA01L": "1206", "C1206C103KDRACTU": "1206",
    "C1206C105K3RACTU": "1206", "GRM21BR61E106KA73L": "0805", "ERJ-8BQFR33V": "1206",
    "CHV1206-FX-1004ELF": "1206",
    "0ZCJ0016FF2E": "1206", "LTST-C191KGKT": "0603",   # BLM18KG601SN1D left with FB1/FB2 (Step 9o)
    **{m: "0603" for m in (
        "GCM188R71H103KA37D", "GCM188R71H104KA57D", "GCM188R71C105KA64D", "C0603C270J5GACTU",
        "GCM1885C1H102JA16D", "GCM188R71E224KA55D", "GCM188R71C274KA37D", "C0603C152J5GACTU",
        "GCM188R71C474KA55D", "ERJ-3EKF1002V", "ERJ-3EKF4021V",   # 12.7k 1 % left U1 (Step 9o)
        "ERJ-3EKF6981V", "ERJ-3EKF1003V", "TNPW06033K36BEEA", "TNPW06031K07BEEA",
        "ERJ-3EKF4702V", "ERA-3AEB103V", "ERJ-3EKF1004V", "ERJ-3EKF1001V",
        "ERJ-3EKF4700V", "RC0603FR-0710ML", "ERJ-3EKF2202V", "ERJ-3EKF5103V",
        "ERJ-3EKF3300V", "ERJ-3EKF8203V", "ERJ-3EKF4701V", "ERJ-3EKF3302V", "ERA-3AEB203V",
        "ERJ-3EKF2002V")},
    "PTVS5V0S1UR,115": "SOD-123W", "1N4148W-7-F": "SOD-123",
    "MBRS540T3G": "SMC",
    "BAT54,215": "SOT-23",          # maker: Nexperia BAT54 series, SOT23 (still used off the links)
    "2N7002-7-F": "SOT-23",
    "AO3401A": "SOT-23",            # maker: AOS AO3401A, SOT23
    "TPD2E1B06DRLR": "SOT-563", "SIRA01DP-T1-GE3": "PowerPAK SO-8",
    "2N3904BU": "TO-92", "IRF9540NPBF": "TO-220-3", "IRLZ44NPBF": "TO-220-3",
    "IRL510PBF": "TO-220-3", "TPS7A4501KTTR": "TO-263-5", "LTC4414IMS8#TRPBF": "MSOP-8",
    "SN74LVC3G34DCTR": "SSOP-8 2.80mm (DCT)",
    "SN74LVC2G08IDCTRQ1": "SSOP-8 2.80mm (DCT)",   # Step 9p, U208: DCT0008A (SCES557E)
    "SN74LVC1G08DBVR": "SOT-23-5",                 # Step 9t, U209: DBV0005A (SCES217)
    "MCP6002T-I/SN": "SOIC-8", "STM32G030C8T6": "LQFP-48 7x7",
    "AO3400A": "SOT-23",            # maker: AOS AO3400A, SOT23 (Step 9o)
    "GCM1885C1H103JA16D": "0603",   # maker: Murata GCM188 series, 0603 (Step 9o fix round 1)
    "RC2512FK-0743RL": "2512", "ERJ-3EKF2201V": "0603", "ERA-3AEB1242V": "0603",
    "ERA-3AEB4021V": "0603",
    "ABL-11.0592MHZ-B2": "HC-49/US",
    **{m: "SOIC-14" for m in ("SN74HCT14DR", "SN74HC08DR", "74HC00D,653", "SN74HC32DR",
                              "74HC86D,653", "SN74HC74DR", "SN74HC27DR", "SN74HC20DR",
                              "SN74HCT04DR", "SN74HC11DR", "CD74HC14M96")},     # 74HC86D: maker, Nexperia SO14
    **{m: "SOIC-16" for m in ("SN74HC157DR", "74HC4060D,653", "74HC193D,653", "74HC123D,653",
                              "74HC165D,653", "SN74HC191DR")},  # Nexperia "D" = SO16
}
# package -> the KiCad footprint name it needs
PACKAGE_LAND = {
    "0603": r"^(C|R|L|LED)_0603_1608Metric$", "0805": r"^C_0805_2012Metric$",
    "2512": r"^R_2512_6332Metric$",
    "1206": r"^(C|R)_1206_3216Metric$|^Fuse_1206_3216Metric", "1210": r"^C_1210_3225Metric$",
    "SOD-123W": r"^Nexperia_CFP3_SOD-123W$", "SOD-123": r"^D_SOD-123$", "SOD-323": r"^D_SOD-323$",
    "SMC": r"^D_SMC$", "SOT-23": r"^SOT-23$", "SOT-23-5": r"^SOT-23-5$", "SOT-563": r"^SOT-563$",
    "PowerPAK SO-8": r"^PowerPAK_SO-8_Single$", "TO-92": r"^TO-92$",
    "TO-220-3": r"^TO-220-3_Vertical$", "TO-263-5": r"^TO-263-5_",
    "MSOP-8": r"^MSOP-8_3x3mm_P0.65mm", "SOIC-4 4.55mm": r"^SOIC-4_4.55x2.6mm_P1.27mm$",
    "SSOP-8 2.80mm (DCT)": r"^SSOP-8_2.95x2.8mm_P0.65mm$", "SOIC-8": r"^SOIC-8_3.9x4.9mm_P1.27mm$",
    "SOIC-14": r"^SOIC-14_3.9x8.7mm_P1.27mm$", "SOIC-16": r"^SOIC-16_3.9x9.9mm_P1.27mm$",
    "SOIC-16 7.50mm": r"^SOIC-16W_7.5x10.3mm_P1.27mm$", "LQFP-48 7x7": r"^LQFP-48_7x7mm_P0.5mm$",
    "HC-49/US": r"^Crystal_HC49-4H_Vertical$",
}
# Electromechanical parts: the land, by name, that was checked against the part (the custom
# lands' own tests: test_footprint.py, gen_wl_juicer_footprints.py).
LANDS = {
    "B2P-VH": "JST_VH_B2P-VH_1x02_P3.96mm_Vertical",
    "HFBR-2412TZ": "Broadcom_HFBR-x41xTZ_ST_Threaded",          # AV02-0176EN (Step 9o)
    "HFBR-1414TZ": "Broadcom_HFBR-x41xTZ_ST_Threaded",
    "0430450413": "Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical",
    "0436500316": "Molex_Micro-Fit_3.0_43650-0315_1x03_P3.00mm_Vertical",
    "B5B-PH-K-S": "Encoder_5W_Keyed", "B4B-XH-A": "PumpMotor_4W_Keyed",
    "B5B-XH-A": "ABD05_Pigtail_5W_Keyed",
    "61300211121": "PinHeader_1x02_P2.54mm_Vertical",
    "61300411121": "PinHeader_1x04_P2.54mm_Vertical",
    "61300311121": "PinHeader_1x03_P2.54mm_Vertical",
    "531102B02500G": "Heatsink_AAVID_Extruded_531102B02500G_34.9x12.7mm_H38.1mm",
    "3568": "Fuseholder_Blade_Mini_Keystone_3568",
    "206-8ST": "SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm",
    "B3F-1000": "SW_PUSH_6mm", "B3F-1002-G": "SW_PUSH_6mm_H4.3mm",
    "5000": "TestPoint_Keystone_5000-5004_Miniature",
    "5001": "TestPoint_Keystone_5000-5004_Miniature",
}


def test_every_on_board_mpn_is_its_footprints_package(rows):
    """Review M-12: nothing tied an MPN's package to its land. A new or changed on-board line
    fails here until its package is recorded above."""
    seen = set()
    for r in rows:
        if r["References"] == "--" or r["Placement"] == "Off-board":
            continue
        mpn, fp = r["MPN"], r["Footprint"].split(":", 1)[-1]
        seen.add(mpn)
        assert (mpn in PACKAGE) != (mpn in LANDS), f"line {r['Line']}: {mpn} has no package record"
        if mpn in LANDS:
            assert fp == LANDS[mpn], (mpn, fp)
        else:
            assert re.search(PACKAGE_LAND[PACKAGE[mpn]], fp), (mpn, PACKAGE[mpn], fp)
    assert seen == set(PACKAGE) | set(LANDS), sorted((set(PACKAGE) | set(LANDS)) - seen)


PLACEHOLDER = re.compile(r"\b(none|no MPN|no part number|not chosen|any qualified|"
                         r"vendor-agnostic|tbd|tba)\b", re.I)
PLACEHOLDER_ALLOWED = {
    "NP-F L-series 2S pack, port-less (any qualified vendor)",   # by design (spec §7.3)
    "Barb union, 316 stainless, for 1.6 mm ID tube",              # design-review BL-15
    "Grounded wall union for the juice line",                     # spec §8.1, awaits the passthrough
    # Step 9o Part A: chosen by the owner with the site's run (docs/fiber-interface-draft.md)
    "Fiber cable, ST to ST, 50/125 um multimode (OM2, OM3 or OM4), simplex or one duplex + one simplex",
}


def test_placeholders_stand_only_where_allowed(rows):
    """Review M-12: test_every_cell_is_filled accepts any filler. Outside Notes, a placeholder
    may stand only in the lines pinned here; a new one fails."""
    found = {r["Schematic value"] for r in rows for c in ("Manufacturer", "MPN", "Supplier",
                                                          "Supplier PN") if PLACEHOLDER.search(r[c])}
    assert found == PLACEHOLDER_ALLOWED, found


NO_SUBSTITUTION = {
    "SN74HC74DR": "R-L47", "74HC193D,653": "R-L40", "74HC123D,653": "R-L40",
    "74HC00D,653": "R-L40", "74HC86D,653": "R-L40", "SN74HC08DR": "R-L40",
    "SN74HC32DR": "R-L40", "SN74HC27DR": "R-L40", "SN74HC20DR": "R-L40",
    "BAT54,215": "R-L58", "SIRA01DP-T1-GE3": "R-L67",
    "LTC4414IMS8#TRPBF": "R-L75", "TNPW06033K36BEEA": "one series",
    "TNPW06031K07BEEA": "one series", "STM32G030C8T6": "DS12991", "PTVS5V0S1UR,115": "R-L79",
    "CHV1206-FX-1004ELF": "BL-37",
    "SN74HC11DR": "R-L40", "MCP6002T-I/SN": "Step 9n", "C0603C152J5GACTU": "Step 9n",
    "ABL-11.0592MHZ-B2": "Step 9n", "CD74HC14M96": "SCHS129G",
    # Step 9o Part A: the fiber parts and the values their worst cases rest on
    "HFBR-2412TZ": "Step 9o", "HFBR-1414TZ": "Step 9o", "ERA-3AEB1242V": "Step 9o",
    "ERA-3AEB4021V": "Step 9o", "RC2512FK-0743RL": "Step 9o",
    # Step 9o fix round 1: Q201's short masks the witness (I-6); C214's C0G sets the filter (I-2)
    "AO3400A": "Alpha & Omega", "GCM1885C1H103JA16D": "C0G",
    # Step 9p: the stall hold's gates, whose tpd the timed model uses (SCES557E)
    "SN74LVC2G08IDCTRQ1": "BL-45",
    "SN74HCT14DR": "hysteresis", "SN74LVC1G08DBVR": "count pulse",      # Step 9t fix round 2
}


def test_the_pcbway_upload_forbids_substituting_ruling_fixed_parts():
    """Review I-1 / ruling R-L79: a buyer's "equivalent" for these undoes a ruling or the
    timed model (CD74HC74 for the SN74HC74DR, another BAT54 for the Nexperia one). Each is
    marked in the Description PCBWay's buyer reads, with its reason; no other line is."""
    path = REPO_ROOT / "hardware" / "juicer" / "juicer-bom-pcbway.csv"
    with path.open(newline="") as f:
        up = list(csv.DictReader(f))
    marked = {u["MPN"]: u["Description"] for u in up if "NO SUBSTITUTION" in u["Description"]}
    assert set(marked) == set(NO_SUBSTITUTION), (set(marked) ^ set(NO_SUBSTITUTION))
    for mpn, why in NO_SUBSTITUTION.items():
        assert why in marked[mpn], (mpn, marked[mpn])


def test_the_ports_assembly_and_seating_notes_reach_pcbway(rows):
    """Step 9o Part B review 1, m-1: the HFBR handling notes are on PCBWay's own lines (procurement
    -check said so; they were in the lab's BOM only). Step 9p Part B: the owner chose the seating
    (2026-12-19, "PCBWay, with our fixture"; design-review BL-43), so the seating instruction is on the
    same two lines and in full in the order's assembly remarks, which name the fixture's drawing."""
    path = REPO_ROOT / "hardware" / "juicer" / "juicer-bom-pcbway.csv"
    with path.open(newline="") as f:
        up = {u["MPN"]: u["Description"] for u in csv.DictReader(f)}
    for mpn in ("HFBR-2412TZ", "HFBR-1414TZ"):
        assert "ASSEMBLY: keep Broadcom's protective port plug in while soldering" in up[mpn], up[mpn]
        assert "SEATING: solder U204, U206 and U207 only on the seating fixture SF1" in up[mpn], up[mpn]
        note = next(r["Notes"] for r in rows if r["MPN"] == mpn and r["References"] != "--")
        assert "PENDING" not in note and "SEATING (the owner, 2026-12-19" in note, note
    assert sum("ASSEMBLY:" in d for d in up.values()) == 2
    remarks = (REPO_ROOT / "hardware" / "juicer" / "pcbway-assembly-remarks.txt").read_text()
    for want in ("fixture.dxf", "fixture.step", "H3 and H5", "0.05 mm feeler", "STOP", "472706201",
                 "protective plugs IN"):
        assert want in remarks, want


def test_the_remarks_ask_about_the_small_holes_the_board_has():
    """Step 9q: PCBWay's page allows a 0.2 mm hole up to 1.6 mm of board, this board's nominal thickness. The remarks ask,
    and name as many such holes as the board file has."""
    remarks = (REPO_ROOT / "hardware" / "juicer" / "pcbway-assembly-remarks.txt").read_text()
    board = (REPO_ROOT / "hardware" / "juicer" / "juicer.kicad_pcb").read_text()
    small = board.count("(drill 0.2)")
    assert small and f"The board has {small} vias with a 0.2 mm finished hole" in remarks
    assert not re.search(r"\(drill 0\.(?:1\d*|2[1-4]\d*)\)", board)
    for want in ("finished thickness", "tolerance", "8.8 : 1", "surcharge"):
        assert want in remarks, want


def test_r_l102_drops_m12s_loose_port_and_lists_the_fixture(rows):
    """Ruling R-L102 (2026-12-19): M12 is dropped with its loose HFBR-1414TZ (the owner keeps
    Broadcom's 8.0; design-review BL-44). The seating fixture is listed as tooling, unpriced, and
    not on the PCBWay upload."""
    assert not [r for r in rows if r["References"] == "--" and r["MPN"] == "HFBR-1414TZ"]
    sf1 = [r for r in rows if r["MPN"] == "SF1"]
    assert len(sf1) == 1 and sf1[0]["Placement"] == "Tooling (PCBWay, at assembly)"
    assert "UNPRICED" in sf1[0]["Notes"]


def test_one_shunt_for_each_header_that_takes_one(rows, symbols):
    """Step 9n fix round 1 (review I-1): J10's bypass link and the two index-gate selects take one
    shunt each, and the BOM buys exactly that many. A select with no shunt still reads the bypass
    (its 100k pull-up), but the shunt parked on pin 1 is the one a later move uses."""
    takers = {r for r, s in symbols.items() if s["Footprint"].endswith(
        ("PinHeader_1x02_P2.54mm_Vertical", "PinHeader_1x03_P2.54mm_Vertical"))
        and s["Value"] in ("BYPASS_JP", "IDX_SEL_A", "IDX_SEL_B")}
    assert takers == {"J10", "J201", "J202"}, takers
    (shunt,) = [r for r in rows if r["MPN"] == "60900213421"]
    assert int(shunt["Qty"]) == len(takers), shunt


def test_step_9t_cost_is_the_lines_own_prices():
    """Fix rounds 3 (F-4) and 5: Step 9p's total plus Step 9t's parts, each at procurement-check section 2's
    unit price; U209's and Q203's from section 14. One 22k (R42's old value) is no longer bought."""
    text = (Path(__file__).parent.parent / "hardware" / "procurement-check.md").read_text()

    def unit(mpn):
        row = next(r for r in text.splitlines() if re.match(rf"\| \d+ [†‡]?\s*\| `{re.escape(mpn)}`", r))
        return float(re.findall(r"€([\d.]+)", row)[0])

    lines = {"GCM188R71H104KA57D": 1, "GCM1885C1H102JA16D": 2, "ERJ-3EKF4702V": 1, "ERJ-3EKF1002V": 1,
             "ERJ-3EKF1003V": 3, "ERJ-3EKF1001V": 1, "ERJ-3EKF2202V": -1}
    gate = float(re.search(r"SN74LVC1G08DBVR.*€([\d.]+) \|", text)[1])
    fet = float(re.search(r"`Q203`.*AO3400A.*€([\d.]+) \|", text)[1])
    added = int((gate + fet + sum(n * unit(m) for m, n in lines.items())) * 100 + 0.5 + 1e-6) / 100
    assert f"+€{added:.2f}, to €{641.50 + added:.2f} priced" in text, (added, 641.50 + added)


def test_step_9v_cost_is_the_button_on_top_of_step_9t():
    """The stay-in PURGE button (the owner, 2026-12-24), at the price in procurement-check section 14."""
    text = (Path(__file__).parent.parent / "hardware" / "procurement-check.md").read_text()
    before = float(re.search(r"\+€1\.19, to €([\d.]+) priced", text)[1])
    button = float(re.search(r"`SW10`.*IPR1SAD2.*€([\d.]+) \|", text)[1])
    assert f"+€{button:.2f}, to €{before + button:.2f} priced" in text, (before, button)
