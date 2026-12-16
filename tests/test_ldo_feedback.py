"""The three TPS7A4501 feedback dividers, read back from the committed power sheet and
checked against TI's own numbers -- Task 5b, and Task 5c for U3.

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
  "bottom", identified topologically from the sheet: the bottom resistor runs from ADJ's net
  to GND's net, the top one from ADJ's net to the net the loop SENSES. So TI's "R1 < 4.17 k"
  is a limit on the BOTTOM resistor, and TI's "IADJ x R2" is IADJ times the TOP resistor.

THE MODEL, stated because a corner is only as honest as its assumptions:
  HIGH: VADJ at its full-range MAX, top resistor +tol, bottom -tol, IADJ at 7 uA. The 7 uA
        is TI's 25 C maximum used as a stand-in for the full temperature range TI does not
        tabulate -- a conservative engineering choice made here, not a figure TI guarantees.
  LOW:  VADJ at its full-range MIN, top -tol, bottom +tol, IADJ = 0. TI publishes no IADJ
        minimum; footnote 9 fixes its direction (into the pin, so it only ever RAISES VOUT),
        and zero is the floor that direction allows.
  TOLERANCE is read from each resistor's own Value string ("3.36k 0.1% 25ppm" -> 0.1 %); a
  bare value ("12.7k") is E96, the 1 % series, the only tolerance this repository traced to
  before Task 5c. Line and load regulation are inside the VADJ full-range row already: its
  own test conditions span VIN 2.5-20 V and ILOAD 1 mA-1.5 A.

TASK 5c -- U3, +5V_ABD. Option A (Jake, 2026-11-07): U3's divider top senses +5V_ABD on the
LOAD side of the polyfuse F1, with 0.1 % E192 resistors (3.36k / 1.07k), and its feed-forward
cap stays at U3's own OUT pin as a 1 uF soft start. The ABD05's "+5 +- 0.2 VDC" (SONOTEC Rev
4.7L, p.2/p.4) is now met at the SENSOR'S PIN, not only at the sense point:
test_abd05_window_at_the_sensor_pin takes the HIGH corner with no downstream drop and the LOW
corner less ABD05_DOWNSTREAM_ALLOWANCE: the pigtail TRIMMED to <= 0.5 m (Jake's build
requirement: 0.65 m at fix round 2, tightened to 0.5 m at fix round 3) at AWG 32 and a 40 C
conductor, the mated J8 contacts and the board's copper, at the sensor's 60 mA. SONOTEC
publishes no gauge, and a 3 mm cable can carry AWG 34, which breaks the window even trimmed --
so test_the_offcut_pass_value_follows_from_the_sheet pins the per-sensor-batch offcut
measurement (design spec Sec.12) that decides whether a real pigtail fits, and
test_the_sheets_state_the_trim_the_window_was_sized_for pins the 0.5 m to the sheets' own
notes. Those tests replaced Task 5b's strict xfail. The loop's
stability and start-up with F1 inside the loop are hardware/spice/abd_rail_*.cir's job
(tests/test_spice_abd_rail.py), not this file's.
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
DEFAULT_TOL = 0.01   # a bare value is E96, 1 %

E96 = {100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130, 133, 137, 140, 143, 147,
       150, 154, 158, 162, 165, 169, 174, 178, 182, 187, 191, 196, 200, 205, 210, 215, 221,
       226, 232, 237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309, 316, 324, 332,
       340, 348, 357, 365, 374, 383, 392, 402, 412, 422, 432, 442, 453, 464, 475, 487, 499,
       511, 523, 536, 549, 562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732, 750,
       768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976}
# IEC 60063 E192 (0.5 % and tighter). E96 is every other E192 value.
E192 = {100, 101, 102, 104, 105, 106, 107, 109, 110, 111, 113, 114, 115, 117, 118, 120, 121,
        123, 124, 126, 127, 129, 130, 132, 133, 135, 137, 138, 140, 142, 143, 145, 147, 149,
        150, 152, 154, 156, 158, 160, 162, 164, 165, 167, 169, 172, 174, 176, 178, 180, 182,
        184, 187, 189, 191, 193, 196, 198, 200, 203, 205, 208, 210, 213, 215, 218, 221, 223,
        226, 229, 232, 234, 237, 240, 243, 246, 249, 252, 255, 258, 261, 264, 267, 271, 274,
        277, 280, 284, 287, 291, 294, 298, 301, 305, 309, 312, 316, 320, 324, 328, 332, 336,
        340, 344, 348, 352, 357, 361, 365, 370, 374, 379, 383, 388, 392, 397, 402, 407, 412,
        417, 422, 427, 432, 437, 442, 448, 453, 459, 464, 470, 475, 481, 487, 493, 499, 505,
        511, 517, 523, 530, 536, 542, 549, 556, 562, 569, 576, 583, 590, 597, 604, 612, 619,
        626, 634, 642, 649, 657, 665, 673, 681, 690, 698, 706, 715, 723, 732, 741, 750, 759,
        768, 777, 787, 796, 806, 816, 825, 835, 845, 856, 866, 876, 887, 898, 909, 920, 931,
        942, 953, 965, 976, 988}
assert len(E192) == 192 and E96 <= E192

# Each LDO's SENSED net, its nominal target, and the ceiling its worst-case HIGH must clear.
#   +5V feeds the pump's encoder: Boxer D9032.003 p.7, 3.0-5.5 V, with no separate
#     absolute-maximum tier, so 5.5 V is the ceiling. (The AMT112S until Step 9n: 4.5-5.5 V.)
#     4.5 V stays the floor: the board's 74HC figures are read there.
#   +5V_ABD is U3's regulation point since Task 5c (before it, U3 sensed +5V_ABD_PRE, its own
#     pin). The encoder is NOT on this rail; its 5.5 V ceiling comes from the supervisor MCU
#     instead: with ABD_IN's pin (PB6 since firmware plan Task 8; PA8 before) Hi-Z -- reset, boot, or left as an input -- the ABD05's own
#     internal 10 k pull-up on ABD-IN ("Internal pull up 10kOhm to +5V", SONOTEC Rev 4.7L
#     p.4) pulls that pin to +5V_ABD. ST DS12991 Rev 6, Sec.5.3.1 Table 21, row VIN "I/O input
#     voltage", caps that at Min(VDD + 3.6, 5.5) V -- 5.5 V at any +3V3 this board presents
#     (gen_juicer_sensors.py's _place_abd05() has the reasoning). Its FLOOR consumer, the
#     ABD05 itself (4.80 V at its own pin), is test_abd05_window_at_the_sensor_pin's job.
#   STEP 9o PART A narrows +5V to the fiber receiver's characterized supply, 4.75-5.25 V
#     (Broadcom AV02-0176EN p.26, HFBR-2412TZ VCC): ceiling 5.25 V, floor 4.75 V, and the target
#     4.95 V, the window's centre less the IADJ term's lift. U1 is 12.4k/4.02k at 0.1 % since
#     (gen_juicer_power.py U1_TOP): 4.788-5.184 V, 66 mV under the ceiling and 38 mV over the floor.
#     Task 5b's 12.7k/4.02k at 1 % (4.810-5.352 V) fails it -- the negative control below.
#   +3V3 feeds the STM32G030: ST DS12991 Rev 6, Sec.5.3.1 Table 21 "General operating
#     conditions", VDD/VDDA 2.0 MIN / 3.6 MAX V -- the RECOMMENDED ceiling. The absolute
#     maximum (Sec.5.2 Table 18, VDD 4.0 V) is a different table and a different question.
# `min_margin` guards what Task 5b bought: 14 mV / 19 mV before, 148 mV / 98 mV after (+5V's is
# 50 mV since Step 9o, against the receiver's 5.25 V).
RAILS = {
    "+5V": dict(target=4.95, ceiling=5.25, floor=4.75, min_margin=0.050),
    "+5V_ABD": dict(target=5.0, ceiling=5.5, floor=None, min_margin=0.100),
    "+3V3": dict(target=3.3, ceiling=3.6, floor=2.0, min_margin=0.050),
}

# SONOTEC SONOCHECK ABD05.xx Technical Data Sheet, Rev 4.7L (2024-01-30), p.2 "Operating
# voltage" and p.4 "+5 VDC": "+5 +- 0.2 VDC, maximum ripple 100 mV"; "Current consumption
# Max. 60 mA"; "Connecting cable ... stranded wires, 1 m"; p.5, both drawings: "connecting
# cable approx. Ø3". No conductor gauge is published.
ABD05_FLOOR, ABD05_CEILING = 4.80, 5.20
ABD05_I = 0.060
J8_AND_COPPER_OHM = 2 * 0.020 + 0.080   # mated J8 contact pair at 20 mOhm each; 80 mOhm board copper
# TEMPERATURE BASIS (fix round 2, re-review N2), the same band the resistor-TCR note uses: lab
# ambient 25 +- 15 C, so the pigtail's conductors run at up to 40 C. Copper tables are at 20 C.
COPPER_TC = 0.00393                     # per C, annealed copper
CONDUCTOR_MAX_C = 40.0
COPPER_20C_OHM_PER_M = {30: 0.339, 32: 0.538, 34: 0.856}
# BUILD REQUIREMENT (Jake): the ABD05's fixed 1 m pigtail is cut to <= 0.5 m and re-terminated
# into J8's mating housing (gen_juicer_sensors.py _place_abd05(), sensors NOTE8). Fix round 2
# set 0.65 m, which held the floor by 0.8 mV; fix round 3 tightened it to 0.5 m.
PIGTAIL_MAX_M = 0.5
PIGTAIL_SUPERSEDED_M = 0.65
# SONOTEC publishes no gauge; its "approx. Ø3" cable bounds only the thick side (DigiKey's
# 4-conductor foil-shielded cables reach 3.40 mm OD at AWG 32), so the window is held at AWG 32 --
# and AWG 34, which a 3 mm cable can also carry, is why Sec.12 keeps the offcut check below.
PIGTAIL_DESIGN_AWG = 32


def downstream_allowance(length_m, awg, cond_c=CONDUCTOR_MAX_C):
    """Volts lost between +5V_ABD (U3's sense point, at J8) and the ABD05's own pin, at 60 mA:
    both pigtail conductors at `cond_c`, the mated J8 contact pair, and board copper."""
    rho = COPPER_20C_OHM_PER_M[awg] * (1 + COPPER_TC * (cond_c - 20))
    return ABD05_I * (2 * length_m * rho + J8_AND_COPPER_OHM)


ABD05_DOWNSTREAM_ALLOWANCE = downstream_allowance(PIGTAIL_MAX_M, PIGTAIL_DESIGN_AWG)   # 42.0 mV
# Design spec Sec.12, once per sensor batch, on the trim's OFFCUT: 2 x installed length x the
# offcut's ohm/m (4-wire, 20-25 C) must be <= this. It is the sheet divider's whole LOW-side
# budget at 60 mA, less J8 and board copper, divided by the 20 -> 40 C copper rise -- set by the
# divider, not by the trim, so it did not move when the trim went from 0.65 m to 0.5 m.
PIGTAIL_LOOP_PASS_OHM = 0.71
SENSORS_SCH = REPO_ROOT / "hardware" / "juicer" / "sheets" / "sensors.kicad_sch"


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


_VALUE_RE = re.compile(r"([\d.]+)([kKM]?)(?:\s+([\d.]+)%)?(?:\s+(\d+)ppm)?")


def _ohms_tol(value: str):
    """'3.36k 0.1% 25ppm' -> (3360.0, 0.001); '12.7k' -> (12700.0, DEFAULT_TOL)."""
    m = _VALUE_RE.fullmatch(value)
    assert m, f"not a plain resistor value: {value!r}"
    ohms = float(m.group(1)) * {"": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]
    tol = float(m.group(3)) / 100 if m.group(3) else DEFAULT_TOL
    return ohms, tol


def _farads(value: str) -> float:
    m = re.match(r"([\d.]+)\s*([pnuµ]?)F", value)
    assert m, f"not a capacitor value: {value!r}"
    return float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "": 1.0}[m.group(2)]


def _mantissa(ohms: float) -> float:
    mant = ohms
    while mant >= 1000:
        mant /= 10
    while mant < 100:
        mant *= 10
    return mant


def _in_series(ohms: float, series) -> bool:
    mant = _mantissa(ohms)
    return round(mant) in series and abs(mant - round(mant)) < 1e-6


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
    """[dict] for every TPS7A4501 on the sheet: ldo, out (OUT pin's net), sense (the net the
    top resistor lands on), top/bottom ohms and tolerance, refs, and the feed-forward cap.
    Bottom = the resistor between ADJ's net and GND's net; top = the one between ADJ's net
    and any other net -- normally OUT's own, but since Task 5c U3's senses +5V_ABD after F1.
    Pin numbers from the stock symbol: 3 GND, 4 OUT, 5 ADJ (TI SLVS720F Sec.6, p.3, KTT)."""
    parts = read_power_sheet()
    out = []
    for ref, (lib_id, _, nets) in sorted(parts.items()):
        if lib_id != "Regulator_Linear:TPS7A4501KTT":
            continue
        fb, vout, gnd = nets["5"], nets["4"], nets["3"]
        top = bottom = cff = None
        for rref, (rlib, rval, rnets) in parts.items():
            if fb not in rnets.values():
                continue
            other = {n for n in rnets.values() if n != fb}
            if rlib == "Device:R":
                if other == {gnd}:
                    assert bottom is None, f"{ref}: two bottom resistors on {fb}"
                    bottom = (rref, rval)
                else:
                    assert top is None and len(other) == 1, f"{ref}: ambiguous top resistor on {fb}"
                    top = (rref, rval, other.pop())
            elif rlib == "Device:C":
                assert cff is None, f"{ref}: two capacitors on {fb}"
                cff = (rref, rval, other.pop())
        assert top and bottom, f"{ref}: feedback divider not found on {fb}"
        (t_ohm, t_tol), (b_ohm, b_tol) = _ohms_tol(top[1]), _ohms_tol(bottom[1])
        out.append(dict(ldo=ref, out=vout, sense=top[2], top=t_ohm, top_tol=t_tol, bottom=b_ohm,
                        bottom_tol=b_tol, top_ref=top[0], bottom_ref=bottom[0], top_value=top[1],
                        bottom_value=bottom[1], cff=cff, parts=parts))
    return out


def vout(vadj, top, bottom, iadj):
    """TI Eq.1 in this file's letters: VADJ*(1 + top/bottom) + IADJ*top."""
    return vadj * (1 + top / bottom) + iadj * top


def corners(top, bottom, top_tol=DEFAULT_TOL, bottom_tol=None):
    bottom_tol = top_tol if bottom_tol is None else bottom_tol
    return dict(
        nominal=vout(VADJ_TYP, top, bottom, 0.0),
        high=vout(VADJ_MAX, top * (1 + top_tol), bottom * (1 - bottom_tol), IADJ_MAX_25C),
        low=vout(VADJ_MIN, top * (1 - top_tol), bottom * (1 + bottom_tol), 0.0),
    )


def abd05_window_at_pin(top, bottom, top_tol, bottom_tol, allowance=None):
    """(ok, low_at_pin, high_at_pin): HIGH with no downstream drop, LOW less the allowance
    (default: the trimmed pigtail at the design gauge, ABD05_DOWNSTREAM_ALLOWANCE)."""
    allowance = ABD05_DOWNSTREAM_ALLOWANCE if allowance is None else allowance
    c = corners(top, bottom, top_tol, bottom_tol)
    low_pin = c["low"] - allowance
    return (ABD05_FLOOR <= low_pin and c["high"] <= ABD05_CEILING), low_pin, c["high"]


DIVIDERS = ldo_dividers()
IDS = [f"{d['ldo']}->{d['sense']}" for d in DIVIDERS]
# The floor check runs only where a rail has a consumer with a floor (see RAILS).
# .get(): a sheet whose LDO senses a net RAILS does not know (U3 sensing its own pin, as before
# Task 5c) must FAIL the tests below on an assertion that names it, not error at collection.
FLOORED = [d for d in DIVIDERS if RAILS.get(d["sense"], {}).get("floor") is not None]


def _rail(d):
    assert d["sense"] in RAILS, (
        f"{d['ldo']} senses {d['sense']} (its OUT pin drives {d['out']}); no rail entry covers that "
        f"net -- U3 must sense +5V_ABD after the polyfuse (Task 5c, Option A)")
    return RAILS[d["sense"]]
FLOORED_IDS = [f"{d['ldo']}->{d['sense']}" for d in FLOORED]


def _u3():
    matches = [d for d in DIVIDERS if d["out"] == "+5V_ABD_PRE"]
    if len(matches) != 1:
        raise LookupError(f"expected exactly one LDO driving +5V_ABD_PRE, found {matches}")
    return matches[0]


def test_all_three_ldos_are_found_and_mapped_to_their_rails():
    assert sorted(d["sense"] for d in DIVIDERS) == sorted(RAILS), DIVIDERS


@pytest.mark.parametrize("d", DIVIDERS, ids=IDS)
def test_bottom_resistor_is_under_tis_4k17_limit(d):
    """TI SLVS720F Sec.8.3.1: "The value of R1 [TI's BOTTOM resistor] should be less than
    4.17 kOhm to minimize errors in the output voltage caused by the ADJ pin bias current." """
    assert d["bottom"] < R_BOTTOM_MAX, (
        f"{d['ldo']} ({d['sense']}): bottom resistor {d['bottom_ref']} = {d['bottom']:.0f} ohm is "
        f"not under TI's 4.17 k -- the IADJ*top term is {IADJ_MAX_25C * d['top'] * 1e3:.0f} mV at 7 uA")


@pytest.mark.parametrize("d", DIVIDERS, ids=IDS)
def test_divider_values_are_real_values_of_the_series_their_tolerance_implies(d):
    """1 % parts are E96; tighter parts (Task 5c's 0.1 %) are E192, which contains E96."""
    for ohms, tol, ref in ((d["top"], d["top_tol"], d["top_ref"]),
                           (d["bottom"], d["bottom_tol"], d["bottom_ref"])):
        series, name = (E96, "E96") if tol >= 0.01 else (E192, "E192")
        assert _in_series(ohms, series), f"{d['ldo']}: {ref}={ohms:.0f} at {tol:.1%} is not {name}"


@pytest.mark.parametrize("d", DIVIDERS, ids=IDS)
def test_nominal_output_is_within_one_percent_of_target(d):
    """The ratio-only nominal (VADJ typ, IADJ ignored) -- 5.03 V / 3.31 V for U1/U2, and
    5.010 V for U3 since Task 5c."""
    c = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    target = _rail(d)["target"]
    assert abs(c["nominal"] / target - 1) <= 0.01, (
        f"{d['ldo']} ({d['sense']}): nominal {c['nominal']:.4f} V is not within 1 % of {target} V")


@pytest.mark.parametrize("d", DIVIDERS, ids=IDS)
def test_worst_case_high_clears_the_rail_ceiling_with_real_margin(d):
    """The finding Task 5b fixed: 5.486 V against a 5.5 V ceiling (14 mV), and 3.581 V
    against 3.6 V (19 mV). A board that draws a high-VADJ die and a high-top/low-bottom
    resistor pair does not visit that corner -- it sits there for its whole life."""
    c = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    r = _rail(d)
    margin = r["ceiling"] - c["high"]
    assert margin >= r["min_margin"], (
        f"{d['ldo']} ({d['sense']}): worst-case HIGH {c['high']:.4f} V leaves {margin * 1e3:.0f} mV "
        f"under {r['ceiling']} V; need >= {r['min_margin'] * 1e3:.0f} mV")


@pytest.mark.parametrize("d", FLOORED, ids=FLOORED_IDS)
def test_worst_case_low_stays_above_the_rail_floor(d):
    """Tightening the high side must not walk the low side down. The LOW corner carries no
    IADJ term at all (see the module docstring), so it depends only on the ratio -- which
    is why keeping each ratio keeps it where it was (4.81 V / 3.17 V)."""
    c = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    r = _rail(d)
    assert c["low"] >= r["floor"], (
        f"{d['ldo']} ({d['sense']}): worst-case LOW {c['low']:.4f} V is under {r['floor']} V")


def test_the_floor_check_still_covers_the_two_rails_that_have_floors():
    """Guards the filter above: the ABD05's floor lives in its own window test, and that
    must not quietly drop +5V's or +3V3's real ones."""
    assert sorted(d["sense"] for d in FLOORED) == ["+3V3", "+5V"], FLOORED


def _rated_volts(value):
    """The voltage rating a Value string states ('1uF 16V X7R' -> 16; 'Vmax>=15V' -> 15)."""
    m = re.search(r"(\d+(?:\.\d+)?)V\b", value)
    return float(m.group(1)) if m else None


def test_u3_senses_after_the_polyfuse_and_keeps_its_soft_start_cap_at_the_pin():
    """Task 5c, Option A, as topology: U3 drives +5V_ABD_PRE; its top resistor senses
    +5V_ABD; a polyfuse is the only part joining the two; and the feed-forward cap runs from
    ADJ to U3's OWN pin, not to the sense point. Moving that cap after F1 too is the literal
    reading of option 3, and hardware/spice/abd_rail_loop.cir shows it at +25.4/+18.9/+7.9/
    -0.7 deg (signed; R_F1 0.6/1/3/8.5 ohm) at the calibrated point and -18.3 deg at twice the
    crossover: unstable. The cap is the soft start: abd_rail_startup.cir is clean from ~0.22 uF
    at the worst corner, so >= 0.47 uF keeps 2x after X7R DC-bias loss.

    The ratings ride in the Value strings, where a BOM pass sees them: with F1 tripped U3's pin
    reaches ~VBAT, so the feed-forward cap and U3's output caps (C17/C18) must state >= 16 V,
    and the polyfuse, which then holds ~VBAT across itself, must state Vmax >= 15 V."""
    d = _u3()
    assert d["sense"] == "+5V_ABD", f"U3 senses {d['sense']}, not +5V_ABD after F1"
    joiners = [ref for ref, (lib, _, nets) in d["parts"].items()
               if set(nets.values()) == {"+5V_ABD_PRE", "+5V_ABD"}]
    assert [d["parts"][r][0] for r in joiners] == ["Device:Polyfuse"], joiners
    fval = d["parts"][joiners[0]][1]
    assert "Vmax" in fval and (_rated_volts(fval) or 0) >= 15, (
        f"{joiners[0]} = {fval!r}: must state Vmax >= 15V")
    assert d["cff"] is not None, "U3 has no feed-forward cap on its ADJ net"
    cref, cval, cnet = d["cff"]
    assert cnet == d["out"], f"{cref} ({cval}) runs ADJ->{cnet}; it must stay at U3's own pin {d['out']}"
    assert _farads(cval) >= 0.47e-6, f"{cref} = {cval}: below the 0.47 uF soft-start floor"
    assert (_rated_volts(cval) or 0) >= 16, f"{cref} = {cval}: needs a stated rating >= 16 V"
    couts = [(ref, v) for ref, (lib, v, nets) in d["parts"].items()
             if lib == "Device:C" and set(nets.values()) == {d["out"], "GND"}]
    assert len(couts) == 2, couts
    for ref, v in couts:
        assert (_rated_volts(v) or 0) >= 16, f"{ref} = {v!r} on {d['out']}: needs a stated rating >= 16 V"


def test_the_offcut_pass_value_follows_from_the_sheet():
    """Design spec Sec.12's once-per-sensor-batch check on the trim's OFFCUT -- 2 x installed
    length x the offcut's ohm/m, 4-wire at 20-25 C, pass <= PIGTAIL_LOOP_PASS_OHM -- exists
    because a 3 mm cable can carry AWG 34, which breaks the window even at 0.5 m. This pins that
    number to the sheet: the sense point's LOW corner leaves (LOW - 4.80 V) / 60 mA of downstream
    budget; J8 and board copper take J8_AND_COPPER_OHM of it; the rest, divided by the copper
    rise from a 20 C measurement to a CONDUCTOR_MAX_C conductor, must still cover the pass value.
    Change the divider and this fails until Sec.12's number is revisited. The pass value does not
    depend on the trim; at the 0.5 m maximum it reads as ohm/m <= 0.71."""
    d = _u3()
    low = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])["low"]
    pigtail_at_temp = (low - ABD05_FLOOR) / ABD05_I - J8_AND_COPPER_OHM
    pass_max = pigtail_at_temp / (1 + COPPER_TC * (CONDUCTOR_MAX_C - 20))
    assert PIGTAIL_LOOP_PASS_OHM <= pass_max, (
        f"the sheet's divider leaves {pigtail_at_temp:.3f} ohm for the pigtail at {CONDUCTOR_MAX_C:.0f} C, "
        f"{pass_max:.3f} ohm as measured at 20 C; Sec.12's pass value {PIGTAIL_LOOP_PASS_OHM} "
        f"ohm no longer fits")
    loop_20c = {awg: 2 * PIGTAIL_MAX_M * rho for awg, rho in COPPER_20C_OHM_PER_M.items()}
    # The design gauge, trimmed, passes the check it is checked with ...
    assert loop_20c[PIGTAIL_DESIGN_AWG] <= PIGTAIL_LOOP_PASS_OHM, loop_20c
    # ... AWG 34 at the same length fails it -- the case the check exists for ...
    assert loop_20c[34] > PIGTAIL_LOOP_PASS_OHM, loop_20c
    # ... and so does the untrimmed 1 m pigtail at the design gauge, or the trim buys nothing.
    assert 2 * 1.0 * COPPER_20C_OHM_PER_M[PIGTAIL_DESIGN_AWG] > PIGTAIL_LOOP_PASS_OHM
    # The superseded 0.65 m trim at the design gauge (0.70 ohm) PASSES this check: the offcut
    # cannot reject it, so Sec.12's length row does, and
    # test_the_sheets_state_the_trim_the_window_was_sized_for pins it.
    assert 2 * PIGTAIL_SUPERSEDED_M * COPPER_20C_OHM_PER_M[PIGTAIL_DESIGN_AWG] <= PIGTAIL_LOOP_PASS_OHM


def test_abd05_window_at_the_sensor_pin():
    """The ABD05's own supply window, 4.80-5.20 V, at the SENSOR'S PIN, at the same fully
    stacked corner every other test here uses. HIGH is taken with no downstream drop (the
    sensor could draw nothing); LOW is the sense-point corner less ABD05_DOWNSTREAM_ALLOWANCE:
    the pigtail TRIMMED to PIGTAIL_MAX_M (0.5 m, the build requirement) at AWG 32 and a 40 C
    conductor, plus the mated J8 contacts and board copper, at 60 mA -- 42.0 mV.
    Task 5b held this open as a strict xfail at U3's own pin (4.810-5.352 V there, F1's drop
    unbudgeted); Task 5c closes it with 3.36k / 1.07k at 0.1 %, sensed after F1:
    4.853-5.190 V at +5V_ABD, 4.811 V low at the pin (+11.2 mV), 5.190 V high (+10.0 mV)."""
    d = _u3()
    ok, low_pin, high = abd05_window_at_pin(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    assert ok, (
        f"{d['ldo']} ({d['sense']}): fully-stacked {low_pin:.4f} V (at the sensor's pin, less "
        f"{ABD05_DOWNSTREAM_ALLOWANCE * 1e3:.1f} mV) to {high:.4f} V is not inside the ABD05's "
        f"{ABD05_FLOOR:.2f}-{ABD05_CEILING:.2f} V (SONOTEC Rev 4.7L, +5 +- 0.2 VDC)")


@pytest.mark.parametrize("top,bottom,tol,allowance,why", [
    (12.7e3, 4.02e3, 0.01, None, "Task 5b's U3 divider: 4.810-5.352 V, 152 mV over at the high end"),
    (3.12e3, 1.00e3, 0.001, None, "the brief's example pair: holds at the sense point, but its 4.830 V "
                                  "low corner cannot pay the trimmed pigtail's 42.0 mV"),
    (3.36e3, 1.07e3, 0.01, None, "today's ratio at 1 %: the ratio tolerance alone breaks the window"),
    (3.36e3, 1.07e3, 0.001, downstream_allowance(1.0, 32),
     "today's divider with the pigtail UNTRIMMED (1 m) at AWG 32: misses by 24 mV -- the trim is "
     "load-bearing"),
    (3.36e3, 1.07e3, 0.001, downstream_allowance(PIGTAIL_MAX_M, 34),
     "today's divider, trimmed to 0.5 m, but at AWG 34: misses by 9.4 mV -- why the offcut check stays"),
])
def test_the_window_check_rejects_values_that_do_not_meet_it(top, bottom, tol, allowance, why):
    """Negative controls: the same check, fed values known to fail, must fail -- or
    test_abd05_window_at_the_sensor_pin is not checking anything."""
    ok, low_pin, high = abd05_window_at_pin(top, bottom, tol, tol, allowance)
    assert not ok, f"{why}: {low_pin:.4f}-{high:.4f} V passed the window"


def _sheet_text(path):
    """Every free-text line placed on a committed sheet (note_block() writes one per line)."""
    return [m.group(1) for m in re.finditer(r'\(text "((?:[^"\\]|\\.)*)"', path.read_text())]


def _stated(lines, pattern):
    return [float(m.group(1)) for line in lines for m in re.finditer(pattern, line)]


def test_the_sheets_state_the_trim_the_window_was_sized_for():
    """The trim is a build requirement printed on two sheets (sensors NOTE7/NOTE8, power NOTE7),
    and this file's window was sized for PIGTAIL_MAX_M. If the sheets told assembly a different
    length, the tests above would be checking a board nobody builds. This test reads the
    committed sheets' text and checks:
      - every trim and mounting distance they state equals PIGTAIL_MAX_M, and the superseded
        0.65 m appears nowhere as a trim;
      - the numbers the notes quote match this file's arithmetic: power NOTE7's allowance, low
        corner and margin; sensors NOTE7's corners at J8 and at the pin; sensors NOTE8's margins
        at 1 m, 0.65 m and 0.5 m (AWG 32) and its AWG 34 miss at 0.5 m;
      - the offcut pass value the notes quote is PIGTAIL_LOOP_PASS_OHM.
    It does NOT exercise Sec.12's length row: that is a bench measurement at assembly, with its
    own negative control (an untrimmed 1 m and a 0.65 m pigtail must both fail). Because the
    offcut check passes 0.65 m of AWG 32 (0.70 ohm against 0.71; see
    test_the_offcut_pass_value_follows_from_the_sheet), that bench row and this test's pin on the
    sheets' stated length are what hold fix round 3's tightening."""
    sensors, power = _sheet_text(SENSORS_SCH), _sheet_text(POWER_SCH)
    trims = (_stated(sensors, r"(?i)trimmed to <= ([0-9.]*[0-9])m")
             + _stated(sensors, r"pigtail to <= ([0-9.]*[0-9])m")
             + _stated(sensors, r"within ([0-9.]*[0-9])m of J8")
             + _stated(power, r"(?i)trimmed to <= ([0-9.]*[0-9])m"))
    assert len(trims) >= 4, f"expected the trim stated in sensors NOTE7/NOTE8 and power NOTE7: {trims}"
    assert all(t == PIGTAIL_MAX_M for t in trims), (
        f"the sheets state trims/mounting distances {trims}; the window was sized for {PIGTAIL_MAX_M} m")
    stale = [line for line in sensors + power if f"<= {PIGTAIL_SUPERSEDED_M}m" in line]
    assert not stale, f"the superseded {PIGTAIL_SUPERSEDED_M} m trim is still stated: {stale}"

    d = _u3()
    _, low_pin, _ = abd05_window_at_pin(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    quoted = [m.groups() for line in power for m in re.finditer(
        r"costs ([0-9.]+)mV with J8 and copper at 60mA: ([0-9.]+)V, \+([0-9.]+)mV over 4\.80V", line)]
    assert len(quoted) == 1, quoted
    cost_mv, low_v, margin_mv = (float(x) for x in quoted[0])
    assert abs(cost_mv - ABD05_DOWNSTREAM_ALLOWANCE * 1e3) < 0.05, (cost_mv, ABD05_DOWNSTREAM_ALLOWANCE)
    assert abs(low_v - low_pin) < 0.0005, (low_v, low_pin)
    assert abs(margin_mv - (low_pin - ABD05_FLOOR) * 1e3) < 0.05, (margin_mv, low_pin)

    c = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    note7 = [m.groups() for line in sensors for m in re.finditer(
        r"divider: ([0-9.]+)-([0-9.]+)V at J8, and ([0-9.]+)V", line)]
    assert len(note7) == 1, note7
    j8_low, j8_high, pin_low = (float(x) for x in note7[0])
    assert abs(j8_low - c["low"]) < 0.0005 and abs(j8_high - c["high"]) < 0.0005, (
        f"sensors NOTE7 quotes {j8_low}-{j8_high} V at J8; the divider gives {c['low']:.4f}-{c['high']:.4f}")
    assert abs(pin_low - low_pin) < 0.0005, f"sensors NOTE7 quotes {pin_low} V at the pin; the arithmetic gives {low_pin:.4f}"

    def margin_mv(length_m, awg):
        _, low, _ = abd05_window_at_pin(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"],
                                        downstream_allowance(length_m, awg))
        return (low - ABD05_FLOOR) * 1e3

    note8 = [m.groups() for line in sensors for m in re.finditer(
        r"1m misses by ([0-9.]+)mV, ([0-9.]+)m holds by ([0-9.]+)mV, ([0-9.]+)m by ([0-9.]+)mV "
        r"\(([0-9.]+)V\)", line)]
    assert len(note8) == 1, note8
    miss_1m, l_old, held_old, l_new, held_new, v_new = (float(x) for x in note8[0])
    for what, quoted_mv, computed_mv, tol in (
            ("1 m misses by", miss_1m, -margin_mv(1.0, PIGTAIL_DESIGN_AWG), 0.5),       # quoted to 1 mV
            (f"{l_old} m holds by", held_old, margin_mv(l_old, PIGTAIL_DESIGN_AWG), 0.051),
            (f"{l_new} m holds by", held_new, margin_mv(l_new, PIGTAIL_DESIGN_AWG), 0.051)):
        assert abs(quoted_mv - computed_mv) < tol, (
            f"sensors NOTE8 says AWG32 {what} {quoted_mv} mV; the arithmetic gives {computed_mv:.2f} mV")
    assert l_old == PIGTAIL_SUPERSEDED_M and l_new == PIGTAIL_MAX_M, (
        f"sensors NOTE8 quotes margins at {l_old} m and {l_new} m, not {PIGTAIL_SUPERSEDED_M} and {PIGTAIL_MAX_M}")
    assert abs(v_new - low_pin) < 0.0005, f"sensors NOTE8 quotes {v_new} V at the pin; the arithmetic gives {low_pin:.4f}"
    awg34 = [m.groups() for line in sensors for m in re.finditer(
        r"AWG34 misses even at ([0-9.]+)m \(by ([0-9.]+)mV\)", line)]
    assert len(awg34) == 1, awg34
    l34, miss34 = (float(x) for x in awg34[0])
    assert l34 == PIGTAIL_MAX_M and abs(miss34 + margin_mv(l34, 34)) < 0.051, (
        f"sensors NOTE8 says AWG34 misses at {l34} m by {miss34} mV; the arithmetic gives "
        f"{-margin_mv(PIGTAIL_MAX_M, 34):.2f} mV at {PIGTAIL_MAX_M} m")

    passes = (_stated(sensors, r"must be <= ([0-9.]*[0-9]) ohm")
              + _stated(power, r"ohm/m <= ([0-9.]*[0-9]) ohm"))
    assert passes and all(p == PIGTAIL_LOOP_PASS_OHM for p in passes), passes


def test_task_5b_divider_breaks_the_fiber_receivers_supply_ceiling():
    """Step 9o negative control: U1's old 12.7k/4.02k at 1 % reaches 5.352 V, over the
    HFBR-2412TZ's 5.25 V. The new pair must be what keeps +5V inside 4.75-5.25 V."""
    old = corners(12.7e3, 4.02e3, 0.01, 0.01)
    assert old["high"] > RAILS["+5V"]["ceiling"], old
    new = corners(12.4e3, 4.02e3, 0.001, 0.001)
    assert RAILS["+5V"]["floor"] < new["low"] < 4.80 and 5.17 < new["high"] < RAILS["+5V"]["ceiling"], new
