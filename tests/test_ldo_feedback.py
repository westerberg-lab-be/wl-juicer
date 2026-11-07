"""The three TPS7A4501 feedback dividers, read back from the committed power sheet and
checked against TI's own numbers -- Task 5b.

WHY THIS FILE EXISTS. Task 5 sized every divider from `VOUT = VADJ*(1 + Rtop/Rbottom)`
alone. TI's own Equation 1 carries a second term, `IADJ*Rtop`: the ADJ pin's bias current
flows INTO the pin through the top resistor and lifts the output by exactly that drop. With
a 10.0 k bottom resistor (TI recommends under 4.17 k) the term was worth +223 mV on +5V and
left the fully-stacked worst case 14 mV under the encoder's 5.5 V supply ceiling. Nothing
caught it: ERC checks pin types, the generator's own self_check() checks net names, and
neither knows what a resistor's value does to a rail.

SOURCES, every one opened and read, not recalled:
  TI "TPS7A45xx Low-Noise Fast-Transient-Response 1.5-A Low-Dropout Voltage Regulators",
  SLVS720F (June 2008, revised November 2015), fetched from ti.com:
    Sec.7.5 Electrical Characteristics, p.5, VADJ row, TPS7A4501, "Full range"
      (TJ = -40 to 125 C, VIN = 2.5 V to 20 V, ILOAD = 1 mA to 1.5 A):
      1.174 MIN / 1.21 TYP / 1.246 MAX V.
    Sec.7.5, p.6, IADJ row: 3 TYP / 7 MAX uA, in the 25 C row ONLY -- there is no
      full-range row for IADJ. Footnote 9: "ADJ pin bias current flows into the ADJ pin."
    Sec.8.3.1 Adjustable Operation, p.13: "The value of R1 should be less than 4.17 kOhm to
      minimize errors in the output voltage caused by the ADJ pin bias current."
    Sec.8.3.1, Figure 30 and Equation 1, p.14: VOUT = 1.21V(1 + R2/R1) + IADJ x R2.

  TI'S LETTERS ARE THE OPPOSITE OF THIS PROJECT'S. In Figure 30, TI's R2 runs OUT -> ADJ (the
  TOP resistor) and TI's R1 runs ADJ -> GND (the BOTTOM resistor). gen_juicer_power.py calls
  the top one R1 and the bottom one R2. This file avoids both conventions and says "top" and
  "bottom", identified topologically from the sheet (which resistor shares a net with OUT,
  which with GND) rather than from any letter. So TI's "R1 < 4.17 k" is a limit on the
  BOTTOM resistor, and TI's "IADJ x R2" is IADJ times the TOP resistor.

THE MODEL, stated because a corner is only as honest as its assumptions:
  HIGH: VADJ at its full-range MAX, top resistor +1 %, bottom -1 % (E96 is the 1 % series,
        the only tolerance this repository traces to), IADJ at 7 uA. The 7 uA is TI's 25 C
        maximum used as a stand-in for the full temperature range TI does not tabulate --
        a conservative engineering choice made here, not a figure TI guarantees.
  LOW:  VADJ at its full-range MIN, top -1 %, bottom +1 %, IADJ = 0. TI publishes no IADJ
        minimum; footnote 9 fixes its direction (into the pin, so it only ever RAISES VOUT),
        and zero is the floor that direction allows.
  Line and load regulation are inside the VADJ full-range row already: its own test
  conditions span VIN 2.5-20 V and ILOAD 1 mA-1.5 A.

WHAT THIS DOES NOT CERTIFY. The ABD05's own "+5 +- 0.2 VDC" (SONOTEC Rev 4.7L, p.2/p.4)
is NOT met at this fully-stacked corner: the HIGH corner here is ~5.35 V. The binding
constraint is the SUM of two terms -- VADJ's full-range spread (1.174-1.246 V, +-3 %, worth
+-150 mV at 5 V) and the 1 % resistors' ratio tolerance (about +-77 mV) -- which is wider than
the +-200 mV window before IADJ is counted, at any ratio. VADJ alone would fit, and 0.1 %
resistors could close it. That gap predates Task 5b and is narrowed by it (from ~5.49 V); see
gen_juicer_power.py's _place_sensor_rail() docstring and the Task 5b report, Sec.7, for the
options. test_abd05_window_at_u3_fully_stacked below holds it open as a STRICT xfail, so the
day someone closes it the test XPASSes and fails the run until this record is updated. Nor
does anything here model the polyfuse's drop between +5V_ABD_PRE (where U3 regulates) and
+5V_ABD (where the sensor sits).
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
GEN = REPO_ROOT / "hardware" / "gen"
if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

from kicad_sch import extract_symbol, pin_pos, unit_pins  # noqa: E402

POWER_SCH = REPO_ROOT / "hardware" / "juicer" / "sheets" / "power.kicad_sch"

# TI SLVS720F, Sec.7.5 and Sec.8.3.1 -- see the module docstring for page and column.
VADJ_MIN, VADJ_TYP, VADJ_MAX = 1.174, 1.21, 1.246
IADJ_MAX_25C = 7e-6
R_BOTTOM_MAX = 4.17e3
TOL = 0.01

E96 = {100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130, 133, 137, 140, 143, 147,
       150, 154, 158, 162, 165, 169, 174, 178, 182, 187, 191, 196, 200, 205, 210, 215, 221,
       226, 232, 237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309, 316, 324, 332,
       340, 348, 357, 365, 374, 383, 392, 402, 412, 422, 432, 442, 453, 464, 475, 487, 499,
       511, 523, 536, 549, 562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732, 750,
       768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976}

# Each LDO's output net, its nominal target, and the ceiling its worst-case HIGH must clear.
#   +5V feeds the AMT112S encoder: Same Sky NEMA11-AMT112S rev 1.03, p.2, "AMT112S ENCODER /
#     ELECTRICAL", power supply VDD 4.5 MIN / 5 TYP / 5.5 MAX V -- the only supply figure
#     Same Sky publishes (no separate absolute-maximum tier), treated as the ceiling.
#   +5V_ABD_PRE is U3's own regulation point. The encoder is NOT on this rail; its 5.5 V
#     ceiling comes from the supervisor MCU instead: with PA8 (ABD_IN) Hi-Z -- reset, boot,
#     or left as an input -- the ABD05's own internal 10 k pull-up on ABD-IN ("Internal pull
#     up 10kOhm to +5V", SONOTEC Rev 4.7L p.4) pulls PA8 to +5V_ABD, which is at or below
#     +5V_ABD_PRE (F1 only drops). ST DS12991 Rev 6, Sec.5.3.1 Table 21, row VIN "I/O input
#     voltage", caps that at Min(VDD + 3.6, 5.5) V -- 5.5 V at any +3V3 this board presents
#     (gen_juicer_sensors.py's _place_abd05() has the reasoning). No FLOOR is asserted here:
#     the only consumer with a floor is the ABD05 itself (4.80 V), and that window is
#     test_abd05_window_at_u3_fully_stacked's job, not a stand-in figure's.
#   +3V3 feeds the STM32G030: ST DS12991 Rev 6, Sec.5.3.1 Table 21 "General operating
#     conditions", VDD/VDDA 2.0 MIN / 3.6 MAX V -- the RECOMMENDED ceiling. The absolute
#     maximum (Sec.5.2 Table 18, VDD 4.0 V) is a different table and a different question.
# `min_margin` guards what Task 5b bought: 14 mV / 19 mV before, 148 mV / 98 mV after.
RAILS = {
    "+5V": dict(target=5.0, ceiling=5.5, floor=4.5, min_margin=0.100),
    "+5V_ABD_PRE": dict(target=5.0, ceiling=5.5, floor=None, min_margin=0.100),
    "+3V3": dict(target=3.3, ceiling=3.6, floor=2.0, min_margin=0.050),
}

# SONOTEC SONOCHECK ABD05.xx Technical Data Sheet, Rev 4.7L (2024-01-30), p.2 "Operating
# voltage" and p.4 "+5 VDC": "+5 +- 0.2 VDC, maximum ripple 100 mV".
ABD05_FLOOR, ABD05_CEILING = 4.80, 5.20


def _symbol_blocks(text):
    """Each placed symbol instance's s-expression block, by brace matching (same
    technique as tests/test_netlist.py and every generator in hardware/gen)."""
    i = 0
    needle = "\t(symbol\n\t\t(lib_id "
    while True:
        i = text.find(needle, i)
        if i < 0:
            return
        depth, j = 0, i
        while True:
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        yield text[i:j + 1]
        i = j + 1


def _ohms(value: str) -> float:
    m = re.fullmatch(r"([\d.]+)([kKM]?)", value)
    assert m, f"not a plain resistor value: {value!r}"
    return float(m.group(1)) * {"": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


def _is_e96(ohms: float) -> bool:
    mant = ohms
    while mant >= 1000:
        mant /= 10
    while mant < 100:
        mant *= 10
    return round(mant) in E96 and abs(mant - round(mant)) < 1e-6


def read_power_sheet():
    """{ref: (lib_id, value, {pin: net})} -- connectivity by the house idiom: a global
    label at a pin's exact coordinate names that pin's net."""
    text = POWER_SCH.read_text()
    labels = {}
    for m in re.finditer(
        r'\(global_label "([^"]+)"\n\t\t\(shape \w+\)\n\t\t\(at ([-\d.]+) ([-\d.]+)', text
    ):
        labels[(round(float(m.group(2)), 3), round(float(m.group(3)), 3))] = m.group(1)
    parts = {}
    for block in _symbol_blocks(text):
        lib_id = re.search(r'\(lib_id "([^"]+)"\)', block).group(1)
        if lib_id.startswith("power:"):
            continue
        at = re.search(r"\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block)
        x, y = float(at.group(1)), float(at.group(2))
        unit = int(re.search(r"\(unit (\d+)\)", block).group(1))
        ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
        value = re.search(r'\(property "Value" "([^"]+)"', block).group(1)
        lib, sym = lib_id.split(":", 1)
        geom = unit_pins(extract_symbol(lib, sym), sym, unit)
        nets = {}
        for num, pin in geom.items():
            px, py = pin_pos(x, y, pin)
            net = labels.get((round(px, 3), round(py, 3)))
            if net is not None:
                nets[num] = net
        parts[ref] = (lib_id, value, nets)
    return parts


def ldo_dividers():
    """[(ldo_ref, out_net, top_ohms, bottom_ohms, top_ref, bottom_ref)] for every
    TPS7A4501 on the sheet. Top = the resistor between ADJ's net and OUT's net; bottom =
    the one between ADJ's net and GND's net. Pin numbers from the stock symbol: 3 GND,
    4 OUT, 5 ADJ (TI SLVS720F Sec.6 Pin Functions, p.3, KTT package)."""
    parts = read_power_sheet()
    out = []
    for ref, (lib_id, _, nets) in sorted(parts.items()):
        if lib_id != "Regulator_Linear:TPS7A4501KTT":
            continue
        fb, vout, gnd = nets["5"], nets["4"], nets["3"]
        top = bottom = None
        for rref, (rlib, rval, rnets) in parts.items():
            if rlib != "Device:R" or fb not in rnets.values():
                continue
            other = {n for n in rnets.values() if n != fb}
            if other == {vout}:
                assert top is None, f"{ref}: two top resistors on {fb}"
                top = (rref, _ohms(rval))
            elif other == {gnd}:
                assert bottom is None, f"{ref}: two bottom resistors on {fb}"
                bottom = (rref, _ohms(rval))
        assert top and bottom, f"{ref}: feedback divider not found on {fb}"
        out.append((ref, vout, top[1], bottom[1], top[0], bottom[0]))
    return out


def vout(vadj, top, bottom, iadj):
    """TI Eq.1 in this file's letters: VADJ*(1 + top/bottom) + IADJ*top."""
    return vadj * (1 + top / bottom) + iadj * top


def corners(top, bottom):
    return dict(
        nominal=vout(VADJ_TYP, top, bottom, 0.0),
        high=vout(VADJ_MAX, top * (1 + TOL), bottom * (1 - TOL), IADJ_MAX_25C),
        low=vout(VADJ_MIN, top * (1 - TOL), bottom * (1 + TOL), 0.0),
    )


DIVIDERS = ldo_dividers()
IDS = [f"{ref}->{net}" for ref, net, *_ in DIVIDERS]
# The floor check runs only where a rail has a consumer with a floor (see RAILS).
FLOORED = [d for d in DIVIDERS if RAILS[d[1]]["floor"] is not None]
FLOORED_IDS = [f"{ref}->{net}" for ref, net, *_ in FLOORED]


def test_all_three_ldos_are_found_and_mapped_to_their_rails():
    assert sorted(net for _, net, *_ in DIVIDERS) == sorted(RAILS), DIVIDERS


@pytest.mark.parametrize("ref,net,top,bottom,top_ref,bottom_ref", DIVIDERS, ids=IDS)
def test_bottom_resistor_is_under_tis_4k17_limit(ref, net, top, bottom, top_ref, bottom_ref):
    """TI SLVS720F Sec.8.3.1: "The value of R1 [TI's BOTTOM resistor] should be less than
    4.17 kOhm to minimize errors in the output voltage caused by the ADJ pin bias current." """
    assert bottom < R_BOTTOM_MAX, (
        f"{ref} ({net}): bottom resistor {bottom_ref} = {bottom:.0f} ohm is not under TI's "
        f"4.17 k -- the IADJ*top term is {IADJ_MAX_25C * top * 1e3:.0f} mV at 7 uA")


@pytest.mark.parametrize("ref,net,top,bottom,top_ref,bottom_ref", DIVIDERS, ids=IDS)
def test_divider_values_are_real_e96_values(ref, net, top, bottom, top_ref, bottom_ref):
    assert _is_e96(top) and _is_e96(bottom), (
        f"{ref}: {top_ref}={top:.0f}, {bottom_ref}={bottom:.0f} -- not both E96 (1 %)")


@pytest.mark.parametrize("ref,net,top,bottom,top_ref,bottom_ref", DIVIDERS, ids=IDS)
def test_nominal_output_is_within_one_percent_of_target(ref, net, top, bottom, top_ref,
                                                        bottom_ref):
    """The ratio-only nominal (VADJ typ, IADJ ignored) -- the figure every docstring on
    this board quotes as "5.03 V" / "3.31 V". Task 5b kept each ratio, so this is unchanged
    to within E96 rounding."""
    c = corners(top, bottom)
    target = RAILS[net]["target"]
    assert abs(c["nominal"] / target - 1) <= 0.01, (
        f"{ref} ({net}): nominal {c['nominal']:.4f} V is not within 1 % of {target} V")


@pytest.mark.parametrize("ref,net,top,bottom,top_ref,bottom_ref", DIVIDERS, ids=IDS)
def test_worst_case_high_clears_the_rail_ceiling_with_real_margin(ref, net, top, bottom,
                                                                  top_ref, bottom_ref):
    """The finding Task 5b fixed: 5.486 V against a 5.5 V ceiling (14 mV), and 3.581 V
    against 3.6 V (19 mV). A board that draws a high-VADJ die and a high-top/low-bottom
    resistor pair does not visit that corner -- it sits there for its whole life."""
    c = corners(top, bottom)
    r = RAILS[net]
    margin = r["ceiling"] - c["high"]
    assert margin >= r["min_margin"], (
        f"{ref} ({net}): worst-case HIGH {c['high']:.4f} V leaves {margin * 1e3:.0f} mV "
        f"under {r['ceiling']} V; need >= {r['min_margin'] * 1e3:.0f} mV")


@pytest.mark.parametrize("ref,net,top,bottom,top_ref,bottom_ref", FLOORED, ids=FLOORED_IDS)
def test_worst_case_low_stays_above_the_rail_floor(ref, net, top, bottom, top_ref,
                                                   bottom_ref):
    """Tightening the high side must not walk the low side down. The LOW corner carries no
    IADJ term at all (see the module docstring), so it depends only on the ratio -- which
    is why keeping each ratio keeps it where it was (4.81 V / 3.17 V)."""
    c = corners(top, bottom)
    r = RAILS[net]
    assert c["low"] >= r["floor"], (
        f"{ref} ({net}): worst-case LOW {c['low']:.4f} V is under {r['floor']} V")


def test_the_floor_check_still_covers_the_two_rails_that_have_floors():
    """Guards the filter above: dropping +5V_ABD_PRE's stand-in floor must not quietly drop
    +5V's or +3V3's real ones."""
    assert sorted(net for _, net, *_ in FLOORED) == ["+3V3", "+5V"], FLOORED


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="ABD05 ±0.2 V open, Task 5b report §7; decision pending (plan Task 5c)")
def test_abd05_window_at_u3_fully_stacked():
    """The ABD05's own supply window, 4.80-5.20 V, at U3's regulation point, at the same
    fully-stacked corner every other test here uses. It FAILS today, on purpose and on the
    assertion: the HIGH corner is ~5.352 V, 152 mV over 5.20 V (the LOW corner, 4.810 V, is
    10 mV inside 4.80 V). See the module docstring for why no E96/1 % divider can pass it.

    STRICT, and `raises=AssertionError`, so the record cannot drift either way: a change that
    closes the window (0.1 % resistors, a tighter-reference regulator, ...) turns this into an
    XPASS, which fails the run until the xfail and the open item are retired together; and a
    structural failure (U3's divider not found) is a real error, not a silent expected-fail.

    Measured at U3's pin, +5V_ABD_PRE. The sensor sits after F1, so passing this is necessary,
    not sufficient: F1's drop still comes off the LOW side."""
    matches = [d for d in DIVIDERS if d[1] == "+5V_ABD_PRE"]
    if len(matches) != 1:
        raise LookupError(f"expected exactly one LDO on +5V_ABD_PRE, found {matches}")
    ref, net, top, bottom, top_ref, bottom_ref = matches[0]
    c = corners(top, bottom)
    assert ABD05_FLOOR <= c["low"] and c["high"] <= ABD05_CEILING, (
        f"{ref} ({net}): fully-stacked {c['low']:.4f}-{c['high']:.4f} V is not inside the "
        f"ABD05's {ABD05_FLOOR:.2f}-{ABD05_CEILING:.2f} V (SONOTEC Rev 4.7L, +5 +- 0.2 VDC)")
