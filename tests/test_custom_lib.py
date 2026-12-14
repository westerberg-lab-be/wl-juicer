"""Checks on this project's own custom schematic symbols (hardware/lib/wl-juicer.kicad_sym,
built by hardware/gen/gen_wl_juicer_lib.py) and on their agreement with the custom
footprints that pair with them.

WHY A SYMBOL NEEDS ITS OWN TEST. A symbol and its footprint are joined by nothing but pin
NUMBERS: `Sch.place(..., footprint="wl-juicer:...")` records a string, and KiCad matches
symbol pin "5" to footprint pad "5" at netlist time with no complaint if one of them has
no pad 5 at all. The generator's own self_check() already round-trips each symbol through
kicad_sch.py's parser, but it checks the symbol against itself; nothing checked the
symbol against the footprint until this file.

WHAT MADE THAT CONCRETE. Task 9c widened `Encoder_4W` to `Encoder_5W` (pin 5 = Z, the
encoder's index channel) because the witness pulse is now derived from the index rather
than from the supervisor. That change had to land in four places at once -- the symbol,
its `_EXPECTED_PIN_COUNTS` entry, the footprint's pad count, and the footprint name every
placement cites -- and three of those four are strings. A Task-4 deliverable changing
under a later finding is exactly when a cross-check earns its keep.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

GEN = REPO_ROOT / "hardware" / "gen"
if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

import kicad_pcb  # noqa: E402
from kicad_sch import extract_symbol, unit_pins  # noqa: E402
from hardware.gen import gen_wl_juicer_lib as lib  # noqa: E402

SYM_LIB = REPO_ROOT / "hardware" / "lib" / "wl-juicer.kicad_sym"
PRETTY = REPO_ROOT / "hardware" / "lib" / "wl-juicer.pretty"

# symbol name -> footprint name. Kept explicit rather than derived by string surgery:
# the pairing is a design decision, and a naming convention that happens to hold today is
# not the same thing as one this project has committed to.
SYMBOL_TO_FOOTPRINT = {
    "ABD05_Pigtail_5W": "ABD05_Pigtail_5W_Keyed",
    "PumpMotor_4W": "PumpMotor_4W_Keyed",
    "Encoder_5W": "Encoder_5W_Keyed",
    "LTC4414": "MSOP-8_3x3mm_P0.65mm_ADI-MS8",      # Step 9m, ruling R-L75
    "HFBR-2412TZ": "Broadcom_HFBR-x41xTZ_ST_Threaded",   # Step 9o, AV02-0176EN
    "HFBR-1414TZ": "Broadcom_HFBR-x41xTZ_ST_Threaded",
}


def test_the_symbol_library_on_disk_is_what_the_generator_produces():
    """A generated artefact that has drifted from its generator is a lie about where it
    came from -- the same discipline every sheet in this project holds to."""
    assert SYM_LIB.is_file(), f"{SYM_LIB} missing -- run hardware/gen/gen_wl_juicer_lib.py"
    lib.self_check()
    for name in lib._SYMBOL_NAMES:
        assert f'(symbol "{name}"' in SYM_LIB.read_text(), (
            f"{name} is declared by the generator but absent from {SYM_LIB.name} -- "
            f"re-run hardware/gen/gen_wl_juicer_lib.py"
        )


def test_every_symbol_has_the_pin_count_the_generator_declares():
    """`_EXPECTED_PIN_COUNTS` is the generator's own claim; this reads the pins back out
    of the written library through the same parser Sch.place() uses at placement time."""
    for name, expected in lib._EXPECTED_PIN_COUNTS.items():
        pins = unit_pins(extract_symbol("wl-juicer", name), name, 1)
        assert len(pins) == expected, f"{name}: {len(pins)} pins, expected {expected}"
        assert sorted(pins, key=int) == [str(i) for i in range(1, expected + 1)], (
            f"{name}: pin numbers {sorted(pins, key=int)} are not a contiguous 1..{expected}"
        )


def test_each_symbol_and_its_footprint_agree_on_pin_numbers():
    """Pin numbers are the only thing joining a symbol to its footprint. If they disagree,
    KiCad produces a netlist with pads missing from it and says nothing."""
    for symbol, footprint in SYMBOL_TO_FOOTPRINT.items():
        mod = PRETTY / f"{footprint}.kicad_mod"
        assert mod.is_file(), (
            f"{mod} missing -- run hardware/gen/gen_wl_juicer_footprints.py"
        )
        sym_pins = set(unit_pins(extract_symbol("wl-juicer", symbol), symbol, 1))
        pads = set(kicad_pcb.footprint_pads("wl-juicer", footprint))
        assert sym_pins == pads, (
            f"{symbol} has pins {sorted(sym_pins, key=int)} but {footprint} has pads "
            f"{sorted(pads, key=int)} -- a pin with no pad is silently absent from the "
            f"netlist, and a pad with no pin is an unconnected hole in the board"
        )


def test_the_encoder_symbol_carries_the_index_channel_on_pin_five():
    """Task 9c's own change, pinned down by name and position rather than only by count.

    Pins 1-4 keep their Task-4 assignment (VCC, GND, A, B) so that nothing already wired
    against this symbol re-maps, and the index lands as pin 5. The pin FUNCTIONS are real
    -- they come from the manufacturer's own connector table (Boxer D9032.003 p.7: supply,
    ground, A, B, Z) --
    so the symbol names them, and this test is what keeps those names honest.
    """
    pins = unit_pins(extract_symbol("wl-juicer", "Encoder_5W"), "Encoder_5W", 1)
    assert {n: p.name for n, p in pins.items()} == {
        "1": "VCC", "2": "GND", "3": "A", "4": "B", "5": "Z",
    }


def test_no_generator_still_refers_to_the_retired_four_way_encoder():
    """`Encoder_4W` / `Encoder_4W_Keyed` no longer exist. A stale reference to either
    would fail at placement time with a library error -- but only for the generator that
    still carries it, and gen_juicer_power.py cites the footprint by name in PROSE, where
    nothing would ever fail at all."""
    stale = {}
    for path in sorted(GEN.glob("*.py")):
        hits = [i + 1 for i, line in enumerate(path.read_text().splitlines())
                if "Encoder_4W" in line and "Encoder_5W" not in line]
        if hits:
            stale[path.name] = hits
    assert not stale, (
        f"stale references to the retired 4-way encoder symbol/footprint: {stale}"
    )


def test_the_isolator_symbol_matches_its_stock_footprint_and_the_datasheet():
    """ISO7710DW (plan 2026-11-07 Task 10) is the one custom symbol on a stock footprint, so the
    check above, which reads wl-juicer footprints, does not cover it. Its 16 pin numbers must be
    the SOIC-16W's 16 pads, and its pin names and types TI SLLSER9E Rev. E Sec.4 'Pin Functions',
    DW column -- IN typed input and OUT output, which is what keeps the link one-way in
    tests/test_netlist.py's walk."""
    pins = unit_pins(extract_symbol("wl-juicer", "ISO7710DW"), "ISO7710DW", 1)
    pads = set(kicad_pcb.footprint_pads("Package_SO", "SOIC-16W_7.5x10.3mm_P1.27mm"))
    assert set(pins) == pads == {str(i) for i in range(1, 17)}
    want = {"1": ("GND1", "power_in"), "3": ("VCC1", "power_in"), "4": ("IN", "input"),
            "7": ("GND1", "power_in"), "9": ("GND2", "power_in"), "13": ("OUT", "output"),
            "14": ("VCC2", "power_in"), "16": ("GND2", "power_in")}
    for num, pin in pins.items():
        assert (pin.name, pin.etype) == want.get(num, ("NC", "no_connect")), (num, pin)


@pytest.mark.parametrize("symbol,want", [
    ("HFBR-2412TZ", {"2": ("VCC", "power_in"), "3": ("COMMON", "power_in"),
                     "7": ("COMMON", "power_in"), "6": ("DATA", "open_collector")}),
    ("HFBR-1414TZ", {"2": ("ANODE", "passive"), "6": ("ANODE", "passive"),
                     "7": ("ANODE", "passive"), "3": ("CATHODE", "passive")}),
])
def test_the_fiber_symbols_match_the_datasheet(symbol, want):
    """Step 9o: Broadcom AV02-0176EN's pinouts (transmitter p.19, receiver pp.25-26); every other
    pin of the eight NC. DATA is open collector -- no pull-up inside (IOH is stated at VO = 18 V),
    which is why the board's R19 and every far end's pull-up exist (docs/fiber-interface-draft.md)."""
    pins = unit_pins(extract_symbol("wl-juicer", symbol), symbol, 1)
    assert set(pins) == {str(i) for i in range(1, 9)}
    for num, pin in pins.items():
        assert (pin.name, pin.etype) == want.get(num, ("NC", "no_connect")), (num, pin)


def test_the_esd_array_symbol_matches_its_stock_footprint_and_the_datasheet():
    """TPD2E1B06 (Task 10 fix round 1, ruling F-R20), on the stock SOT-563: TI SLVSC77D Sec.5
    'Pin Functions', DRL -- IOA1 1, IOB1 2, NC 3, IOB2 4, IOA2 5, NC 6 -- every channel pin
    passive (the channels are back-to-back diodes, Sec.8.1: IOA1-IOA2, pins 1-5, and IOB1-IOB2,
    pins 2-4, per the p.1 schematic, Figure 13 and Sec.6.3's VIO row). The DRL0006A outline is JEDEC MO-293
    variation UAAD (its note 4), the outline the KiCad footprint cites."""
    pins = unit_pins(extract_symbol("wl-juicer", "TPD2E1B06"), "TPD2E1B06", 1)
    pads = set(kicad_pcb.footprint_pads("Package_TO_SOT_SMD", "SOT-563"))
    assert set(pins) == pads == {str(i) for i in range(1, 7)}
    want = {"1": ("IOA1", "passive"), "2": ("IOB1", "passive"), "3": ("NC", "no_connect"),
            "4": ("IOB2", "passive"), "5": ("IOA2", "passive"), "6": ("NC", "no_connect")}
    assert {n: (p.name, p.etype) for n, p in pins.items()} == want


def test_the_ltc4414_symbol_matches_its_data_sheet():
    """Step 9m (ruling R-L75): ADI LTC4414 data sheet 4414fc (Rev C) p.2, MS8 top view -- 1 STAT,
    2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE, 7 VIN, 8 GATE. Types as KiCad's own LTC4412xS6 types the
    same functions (VIN and GND power_in, SENSE and CTL input, STAT open_collector, GATE output),
    so the power sheet's PWR_FLAGs and the netlist walk see U4/U5 as they saw the LTC4412HV."""
    pins = unit_pins(extract_symbol("wl-juicer", "LTC4414"), "LTC4414", 1)
    assert {n: (p.name, p.etype) for n, p in pins.items()} == {
        "1": ("STAT", "open_collector"), "2": ("CTL", "input"), "3": ("GND", "power_in"),
        "4": ("NC", "no_connect"), "5": ("NC", "no_connect"), "6": ("SENSE", "input"),
        "7": ("VIN", "power_in"), "8": ("GATE", "output"),
    }


def test_the_ms8_land_is_the_data_sheets_recommended_pad_layout():
    """4414fc p.12, MS8 (LTC DWG 05-08-1660), RECOMMENDED SOLDER PAD LAYOUT: pads 0.889 +-0.127
    by 0.42 +-0.038 mm, pitch 0.65 mm, >= 5.23 mm across the outer ends, 3.20-3.45 mm between
    the inner ends; no exposed pad (eight pads, nothing else). Pin 1 top left, 1-4 down the
    left, 5-8 up the right. Surface mount (a through-hole attribute would put it in the wrong
    assembly file)."""
    from hardware.gen.gen_wl_juicer_footprints import pad_geometry
    mod = "MSOP-8_3x3mm_P0.65mm_ADI-MS8"
    pads = {p.number: p for p in pad_geometry("wl-juicer", mod)}
    assert sorted(pads, key=int) == [str(i) for i in range(1, 9)], sorted(pads)
    for p in pads.values():
        assert p.shape == "rect" and p.rot == 0
        assert abs(p.w - 0.889) <= 0.127 and abs(p.h - 0.42) <= 0.038, (p.number, p.w, p.h)
    left = [pads[str(i)] for i in range(1, 5)]
    right = [pads[str(i)] for i in range(8, 4, -1)]           # 8, 7, 6, 5: top down
    for col, sign in ((left, -1), (right, 1)):
        assert all(sign * p.x > 0 for p in col)
        ys = [p.y for p in col]
        assert ys == sorted(ys), "pins must run top-down on the left, bottom-up on the right"
        assert all(abs((b - a) - 0.65) < 1e-6 for a, b in zip(ys, ys[1:])), ys
    outer = pads["8"].x + pads["8"].w / 2 - (pads["1"].x - pads["1"].w / 2)
    inner = pads["8"].x - pads["8"].w / 2 - (pads["1"].x + pads["1"].w / 2)
    assert outer >= 5.23 - 1e-6, outer
    assert 3.20 - 1e-6 <= inner <= 3.45 + 1e-6, inner
    text = (PRETTY / f"{mod}.kicad_mod").read_text()
    assert "(attr smd)" in text and "thru_hole" not in text
