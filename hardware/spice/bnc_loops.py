"""RETIRED IN STEP 9o (the owner's decisions of 2026-12-14): THE BNC LOOPS THIS BENCH MODELS ARE NOT
ON THE BOARD. The reward, the witness and the status line are light on glass fiber (U204, U206,
U207; hardware/gen/fiber_links.py has their arithmetic, tests/test_fiber_links.py its checks).
This file is kept as the record of why Step 9f happened -- the forged dose in a floating box --
and still runs on its own; no test runs it and no sheet matches its SHEET any more. Its
references are the Step 9h map's, frozen here (_RETIRED_MAP) because that map
(hardware/gen/bnc_designators.py) is now hardware/gen/link_designators.py.

The two BNC loops in a floating box, before and after Step 9f (ruling R-L60).

Hand-written, like every bench here: the kicad-happy:spice skill finds no subcircuit in
these loops (each one closes through wl-sync, off this board), so it cannot ask the
question. Re-derived from the independent check of 2026-12-06, which found the defect with
this model.

THE MODEL. Node 0 is CHASSIS: the enclosure, both BNC shells and, through the braid
(~0 ohm), wl-sync's DGND. `G` is the juicer's internal GND, joined to 0 only by R13 (1 Mohm)
and the EMC capacitance `ct` (C22 10 nF plus FL1-FL4 10 nF each, 30-50 nF), unless `bond`
earths it -- the bench with an SWD probe or a scope ground attached.

  * wl-sync's reward driver: 74HCT32 (modelled 25 ohm) -> R203 100 ohm -> the coax centre;
    J4 -> FB1 (~0) -> R17 100 -> RWD_IN_PROT -> R18 3.6k -> U6's LED. R17 and R18 are 1 %
    parts (ruling R-L66; their Value says so); `rtol` moves both by that fraction.
  * THE KIOSK'S BOUNDED DRIVE (wl-touchtrain, ruling R37 there; R-L66 here), case
    I_kiosk_bounded: an SN74AHCT1G126 at its guaranteed VOH 3.8 V (SCLS380L Sec.5.5, IOH
    -8 mA, VCC 4.5 V; the row already includes the output's own drop, so `rdrv` is ~0) ->
    their 100 ohm at +1 % -> the coax, with their 47 kOhm BNC-side pull-down at -1 % (`rpd`);
    R17/R18 at +1 %; and U6's LED at VF = 1.4285 V: the TLP291's VF max of 1.4 V (stated at
    IF = 10 mA, 25 C; VF rises with IF, so it bounds VF below 1 mA) plus 15 K x 1.9 mV/K for
    the lab's 10 C cold end (p.5's dVF/dTa reference curve near 0.6 mA). The IRED model's IS
    is re-fitted (`led_is`, led_is_for()) so VF is 1.4285 V at 0.5 mA, the Sec.12 row's
    current, and higher at every current above it. Result ~0.613 mA: CTR >= 8.2 % for R19's
    50 uA, a 1.23x margin over the 0.5 mA per-board screen.
  * wl-sync's witness input (the spec Sec.2.3 ask): a pull-up `rpu` to its +5 V (`vpu`),
    placed on the receiver side of its 100 ohm (the conservative placement: both 100 ohms
    then sit between U9 and the receiver pin), its own BAT54S, 100 ohm -> the coax;
    J5 -> FB2 -> R23 100 -> WITNESS_DRV -> U9's collector.
  * U6's transistor: Ic = CTR x I_LED into R19 100k to the juicer's +5 V.
  * U9, THE VCE(sat) ASSUMPTION (fix round 1, review I-2): a sink of capacity `isink`
    above a saturation knee `vsat`, I = isink * tanh((V_CE - vsat) / 20 mV). So the
    modelled V_CE is vsat plus at most ~10 mV at these currents. Two settings:
      - TYPICAL, vsat = 0.12 V (V_CE ~0.13 V): read off Toshiba's VCE(sat)-Ta reference
        curve (TLP291 data sheet 2014-09-22, p.7: ~0.12-0.16 V at 25 C for its two test
        points), which is "not guaranteed by production test";
      - WORST CASE, vsat = 0.30 V: the p.4 guarantee, VCE(sat) <= 0.3 V at IC = 2.4 mA,
        IF = 8 mA (every rank) and at IC = 0.2 mA, IF = 1 mA (Rank GB). U9 runs between
        them -- IC <= 1.5 mA at IF ~6.5-8.1 mA, IC/IF <= 0.23, deeper in saturation than
        the all-rank point's 0.30 -- so 0.3 V is an interpolation of two guarantees, not
        a third one. BOTH GUARANTEES ARE AT Ta = 25 C (p.4's table heading);
      - HOT, vsat = 0.36 V, isink = 4.7 mA (re-review 1, N-1): the box's interior limit is
        66 C (spec Sec.5: Tj = Ta_inside + 58.9 K <= 125 C), and p.7's reference curves
        scaled from 25 C to 66 C -- VCE(sat)-Ta x1.20 (the steeper, IF = 1 mA curve:
        ~0.12 -> ~0.143 V) on the 0.3 V guarantee, IC-Ta x0.75 (IF = 1 mA) on the worst
        drive's 6.3 mA. A scaled reference curve, not a guarantee. The cold end (lab
        ambient 25 +- 15 C, spec Sec.6.4) is not the worst: p.7 puts VCE(sat) at 10 C at or
        below its 25 C value.
    `isink` defaults to Rank GB's floor, CTR >= 100 % (p.2), at R22's nominal 8.1 mA; the
    worst-case cases use 6.3 mA (VF 1.4 V max, p.3; +4.75 V; ~0.4 V across the mux).
    `isink` only matters when the pull-up asks more than it (the 1k case, and AGED below).
      - AGED, HOT (ruling R-L65): the saturated sink, aged and hot -- A DESIGN FIGURE, NOT
        A GUARANTEE. It multiplies three things of different standing: Toshiba's
        saturated-CTR guarantee, IC/IF(sat) >= 30 % at VCE = 0.4 V (two anchors: Rank GB
        at IF = 1 mA, and the all-rank row, IC >= 2.4 mA at IF = 8 mA, VCE(sat) <= 0.3 V,
        p.4; together they bracket the drive), at the weakest drive 6.3 mA; x Dt = 0.5 for
        ten years' CTR degradation (Toshiba application note AKX00788, "Basic
        Characteristics and Application Circuit Design of Transistor Output
        Photocouplers", Rev.3.0, p.12: "consider the degradation of CTR to be 50%
        (Dt =0.5)" for 44,000 h at a 50 % working ratio -- the only ageing figure Toshiba
        publishes, a generic example drawn from its Fig. 2.14, a life test at IF = 20 mA,
        Ta = 25 C; U9 runs at 6.3-8.1 mA, up to 66 C); x 0.75 for 66 C (p.7's IC-Ta
        reference curve, as HOT): isink 0.71 mA, and vsat 0.40 V, the VCE at which that
        CTR is stated. THE TEMPERATURE CONVENTION differs from HOT's on purpose: this is
        AKX00788 p.16's method, minIC = IC(min) x DIF x Dt x DVCE x DTa evaluated at
        VCE = 0.4 V, so the knee is the guarantee's VCE and temperature enters once, as
        DTa. Counting it twice (vsat 0.40 x 1.20 = 0.48 V as well) is case W7: 0.589 V,
        still <= LOW_REQ. A 10k pull-up asks <= 0.49 mA of the 0.71 mA, a 1.46x margin
        (ageing to Dt = 0.34 before the sink runs out); 4.7k asks 1.0 mA, more than that
        figure, so its LOW is no longer covered -- which is why the floor is 10 kOhm
        (case Y).
  * `fixed=True` is the regenerated sheet: U6 pin 2 and U9 pin 3 on RWD_RTN / WIT_RTN,
    each tied to CHASSIS (0 V sources stand in for the net ties), D4/D5 one BAT54 each,
    anode on the return, and TVS1/TVS2 (CDSOD323-T08L, fix round 1, ruling R-L62) beside
    them: VBR 8.5 V, 1 pF, and the data sheet's maximum leakage (2 uA, stated at VWM 8 V)
    applied at 5.5 V as a 2.75 Mohm shunt -- worse than the part can be at the lines'
    voltages. `fixed=False` is the sheet before Step 9f: both returns on G and BAT54S
    clamps to +5V/G, no TVS -- the negative control.

SHEET holds every element value the bench takes from the schematic, with the two nets
each part sits between; tests/test_isolation_boundary.py checks each against the netlist,
so the bench cannot drift from the sheet unnoticed.

THE WITNESS LOW'S LIMIT (spec Sec.2.3, Sec.12): wl-sync reads J5B through an SN74LVC541A
(V_IL max 0.8 V, which wl-sync's own gen_breakout_taskpc_digital.py note cites); less a
0.15 V guard band for ground offset and noise at its input, the requirement is a LOW of
<= LOW_REQ = 0.65 V at the receiver pin over the box's interior range up to 66 C and over
ten years' CTR ageing, for any pull-up of 10 kOhm nominal or more, +-1 % allowed (9.90 kOhm
actual) -- A REQUIREMENT (rulings R-L65, R-L71). At the 10k floor: 0.399 V at 25 C (W2),
0.458 V at 66 C (W5), 0.51 V aged at 66 C (W6; 0.512 V at 9.90k, W6m; 0.589 V, W7, with
temperature counted twice) --
all under LOW_REQ. The floor was 3.3 kOhm until R-L64 (0.645 V hot, 5 mV inside; case X)
and 4.7 kOhm until R-L65: unaged it holds (0.505 V / 0.564 V, cases W1/W4), but aged it
asks 1.0 mA of a 0.71 mA aged sink (a design figure) and the LOW is no longer covered
(case Y). The cases
below the floor are kept, reported, and held to nothing except Y, which must fail.

THE CEILING (rulings R-L70, R-L70a, R-L71): the pull-up is asked for as a range, 10k to 47k
to +5V or 10k to 18k to +3V3. Released, the line is wl-sync's pull-up less what leaks into
WITNESS_DRV, and this side promises <= 43 uA at 66 C (R-L71), inside wl-touchtrain's budget
(its hardware/part-selection.md Sec.15.4, main at 3e11dcf: its pull-up R34 is
10k 0.1 % since its ruling R71, taken at 10.01k, (3.2505 - 2.74) V / 10.01k = 51.00 uA, less
its 7 uA = 44.00 uA, less its ESD321's 50 nA = 43.95 uA; 43 uA leaves it ~0.95 uA, ~9.5 mV).
The ceiling is computed against wl-sync's LVC541 (V_IH 2.0 V + the 0.15 V guard); a receiver
with a higher threshold computes its own. From a 4.75 V rail that leak allows
(4.75 - 2.15) / 43 uA = 60.5 kOhm; the ask is 47k, which leaves 2.73 V (0.58 V over), not 56k,
the E12 value just below the limit, which leaves only 0.19 V. Case Z_released_47k_43uA: 2.68 V
(the bench's TVS shunt costs ~0.05 V); Z_released_68k_43uA, the negative control: 1.78 V. To
+3V3 (3.135 V) the limit is (3.135 - 2.15) / 43 uA = 22.9k; the ask is 18k, which leaves
2.36 V (Z3_released_18k_43uA, 2.34 V), not 22k, which leaves 39 mV; 47k to +3V3 must fail
(Z3_released_47k_43uA, 1.09 V).
"""
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN = Path(__file__).resolve().parents[1] / "gen"
if str(_GEN) not in sys.path:
    sys.path.insert(0, str(_GEN))

# The Step 9h map's BNC roles, as they stood at 3edcce1 (hardware/gen/bnc_designators.py).
_RETIRED_MAP = {
    "input_series_r": "R17", "input_led_r": "R18", "input_pullup_r": "R19", "output_led_r": "R22",
    "output_series_r": "R23", "input_clamp_d": "D4", "output_clamp_d": "D5", "input_tvs": "TVS1",
    "output_tvs": "TVS2",
}


def ref(role):
    return _RETIRED_MAP[role]

T0, TW = 100e-3, 199e-3   # the command's rising edge, and wl-sync's manual one-shot width
VIL_WSYNC = 0.8           # SN74LVC541A V_IL max at VCC 2.7-3.6 V
GUARD = 0.15              # the stated guard band below it
LOW_REQ = VIL_WSYNC - GUARD
VIH_WSYNC = 2.0           # SN74LVC541A V_IH min at VCC 2.7-3.6 V (wl-sync [sn74lvc541a])
HIGH_REQ = VIH_WSYNC + GUARD   # the released HIGH, with the LOW's guard band (ruling R-L70)
LEAK_BUDGET = 43e-6       # this side's promise at 66 C (ruling R-L71); wl-touchtrain's Sec.15.4
                          # at 3e11dcf (R34 10k 0.1 %, at 10.01k): 44.00 uA, 43.95 after its ESD321
VPU_LOW = 4.75            # wl-sync's +5 V, 5 % low (assumed; its witness input is not drawn)
CEILING_PULLUP = 47e3     # ruling R-L70: under (VPU_LOW - HIGH_REQ) / LEAK_BUDGET = 60.5k
VPU_LOW_3V3 = 3.135       # wl-sync's +3V3 (LD1117S33), 5 % low (assumed; R-L70a)
CEILING_PULLUP_3V3 = 18e3   # ruling R-L70a: under (VPU_LOW_3V3 - HIGH_REQ) / LEAK_BUDGET = 22.9k

# {reference: (Value as on the sheet, the two nets it sits between)} -- see the docstring.
# References are the retired Step 9h map's (_RETIRED_MAP above; ruling R-L66).
SHEET = {
    ref("input_series_r"): ("100 1%", {"RWD_IN_L", "RWD_IN_PROT"}),
    ref("input_led_r"): ("3.6k 1%", {"RWD_IN_PROT", "RWD_LED_A"}),
    ref("input_pullup_r"): ("100k", {"+5V", "REWARD_IN_RAW"}),
    ref("output_led_r"): ("470", {"+5V", "WITNESS_LED_A"}),
    ref("output_series_r"): ("100", {"WITNESS_DRV", "WITNESS_L"}),
    ref("input_clamp_d"): ("BAT54,215", {"RWD_IN_PROT", "RWD_RTN"}),
    ref("output_clamp_d"): ("BAT54,215", {"WITNESS_DRV", "WIT_RTN"}),
    ref("input_tvs"): ("CDSOD323-T08L", {"RWD_IN_PROT", "RWD_RTN"}),
    ref("output_tvs"): ("CDSOD323-T08L", {"WITNESS_DRV", "WIT_RTN"}),
}


def ohms(value):
    """'3.6k 1%' -> 3600.0, '100' -> 100.0 -- the sheet's Value spelling; a tolerance after
    the value (part-selection Sec.10.5's form) is ignored here."""
    value = value.split()[0]
    mult = {"k": 1e3, "M": 1e6}
    return float(value[:-1]) * mult[value[-1]] if value[-1] in mult else float(value)


def tolerance(value):
    """'3.6k 1%' -> 0.01; None if the Value states no tolerance."""
    m = re.search(r"\b([\d.]+)%", value)
    return float(m.group(1)) / 100 if m else None


R17, R18, R19, R22, R23 = (ohms(SHEET[ref(r)][0]) for r in (
    "input_series_r", "input_led_r", "input_pullup_r", "output_led_r", "output_series_r"))
TOL_INPUT = tolerance(SHEET[ref("input_led_r")][0])           # 1 % (R-L66)
IF_U9 = (5.0 - 1.2) / R22        # U9's nominal LED current, 8.1 mA
VSAT_TYP, VSAT_WORST = 0.12, 0.30
ISINK_WORST = 6.3e-3             # also U9's weakest LED drive, IF: CTR 100 % taken as 1
VSAT_HOT, ISINK_HOT = 1.20 * VSAT_WORST, 0.75 * ISINK_WORST   # 66 C, scaled from p.7

# Ageing (ruling R-L65): guaranteed saturated CTR, Toshiba's Dt, and 66 C (see docstring).
SAT_CTR_GB = 0.30                # IC/IF(sat) min, VCE = 0.4 V (p.4)
DT_AGEING = 0.5                  # AKX00788 Rev.3.0 p.12, ten years
DTA_66C = 0.75                   # p.7 IC-Ta, 25 -> 66 C
ISINK_AGED = ISINK_WORST * SAT_CTR_GB * DT_AGEING * DTA_66C   # 0.709 mA
VSAT_AGED = 0.40                 # the VCE the saturated CTR is stated at
VSAT_AGED_KNEE = 1.20 * VSAT_AGED   # W7: HOT's knee factor counted on top (sensitivity)
FLOOR_PULLUP = 10e3              # the requirement (R-L65): 10 kOhm nominal...
FLOOR_PULLUP_MIN = 9.9e3         # ...+-1 % allowed, so 9.90 kOhm actual (ruling R-L71)
VPU_WORST = 5.25


def pullup_demand(rpu, vpu=VPU_WORST, vce=VSAT_WORST):
    """The current a pull-up asks of U9 at the LOW: (rail - VCE) / (rpu + both 100 ohms)."""
    return (vpu - vce) / (rpu + R23 + 100)


def dt_tolerated(rpu):
    """The Dt (remaining CTR fraction) at which the aged, hot sink just meets the demand."""
    return pullup_demand(rpu) / (ISINK_WORST * SAT_CTR_GB * DTA_66C)


# The kiosk's bounded drive (wl-touchtrain R37; see docstring).
VT_27C = 8.617333e-5 * 300.15    # ngspice's default 27 C
VOH_KIOSK = 3.8                  # SN74AHCT1G126 VOH min, IOH -8 mA, VCC 4.5 V
VF_BOUNDED = 1.4 + 15 * 1.9e-3   # 1.4285 V
I_SCREEN = 0.5e-3                # Sec.12's per-board row: switches at <= 0.5 mA
I_COLLECTOR = 5.0 / R19          # R19's 50 uA


def led_is_for(vf, i, n=2.0, rs=2.0):
    """IRED's IS that puts the LED at `vf` volts at `i` amps (its N and RS unchanged)."""
    return i / math.exp((vf - i * rs) / (n * VT_27C))


def ctr_needed(i_led):
    return I_COLLECTOR / i_led


def netlist(fixed=True, armed=True, rpu=10e3, ct=50e-9, bond=False, rwd_cable=True,
            wit_cable=True, ctr=0.5, vhi=5.0, vsat=VSAT_TYP, isink=IF_U9, vpu=5.0,
            rdrv=25, rser=100, rpd=None, led_is=3.7e-13, rtol=0.0, ileak=0.0):
    rtn1, rtn2 = ("RTN1", "RTN2") if fixed else ("G", "G")
    clamps = (
        "D4 RTN1 P BAT54\nD5 RTN2 W BAT54\nVNT1 RTN1 0 0\nVNT2 RTN2 0 0\n"
        "DTVS1 RTN1 P TVS\nRLK1 P RTN1 2.75MEG\nDTVS2 RTN2 W TVS\nRLK2 W RTN2 2.75MEG"
        if fixed else
        "D4LO G P BAT54\nD4HI P V5J BAT54\nD5LO G W BAT54\nD5HI W V5J BAT54"
    )
    stop = T0 + TW + 100e-3
    return f"""* wl-juicer BNC loops, {'after' if fixed else 'BEFORE'} Step 9f
.model BAT54 D(IS=9.9e-8 N=1.34 RS=1 CJO=10p BV=30)
.model IRED D(IS={led_is:.6g} N=2 RS=2 CJO=20p BV=5 IBV=10u)
.model TVS D(IS=1e-12 N=1 RS=0.5 CJO=1p BV=8.5 IBV=1m)
VJ V5J G DC 5
RLOAD V5J G 100
R13 G 0 1MEG
CT G 0 {ct}
{'RBOND G 0 0.1' if bond else '* floating: no bond'}
VRW SRC 0 PWL(0 0 {T0} 0 {T0 + 10e-9} {vhi} {T0 + TW} {vhi} {T0 + TW + 10e-9} 0)
ROUT SRC S1 {max(rdrv, 1e-3)}
R203 S1 RC {rser}
{f'RPD RC 0 {rpd}' if rpd else '* no source-side pull-down'}
RCOAX1 RC J4C {'0.05' if rwd_cable else '1G'}
R17 J4C P {R17 * (1 + rtol)}
R18 P A {R18 * (1 + rtol)}
VSENS A A2 0
DLED A2 {rtn1} IRED
R19 V5J RAW {R19}
BPT RAW G I = {ctr}*max(i(VSENS),0)*tanh(max(v(RAW,G),0)/0.05)
CRAW RAW G 10p
V5S V5S 0 DC {vpu}
RPU V5S WS {rpu}
DSLO 0 WS BAT54
DSHI WS V5S BAT54
RS100 WS WC 100
RCOAX2 WC J5C {'0.05' if wit_cable else '1G'}
R23 J5C W {R23}
BU9 W {rtn2} I = {isink if armed else 0}*tanh(max(v(W,{rtn2})-{vsat},0)/0.02)
CW W {rtn2} 10p
ILEAK W {rtn2} DC {ileak}
{clamps}
.tran 1u {stop} 0 5u
.control
run
let iled = i(VSENS)
let vg = v(G)
let vws = v(WS)
let vraw = v(RAW)-v(G)
let vledrev = v({rtn1})-v(A2)
let vec = v({rtn2})-v(W)
meas tran VG_PRE find vg at={T0 - 1e-3}
meas tran VG_MID find vg at={T0 + TW / 2}
meas tran ILED_MID find iled at={T0 + TW / 2}
meas tran VRAW_MID find vraw at={T0 + TW / 2}
meas tran VWS_PRE find vws at={T0 - 1e-3}
meas tran VWS_MID find vws at={T0 + TW / 2}
meas tran VLEDREV_MAX max vledrev from=0 to={stop}
meas tran VEC_MAX max vec from=0 to={stop}
.endc
.end
"""


def run(workdir, name, **kw):
    path = os.path.join(workdir, name + ".cir")
    with open(path, "w") as fh:
        fh.write(netlist(**kw))
    out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True).stdout
    res = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\w+)\s+=\s+([-\d.eE+]+)", line)
        if m:
            res[m.group(1).upper()] = float(m.group(2))
    return res


# (name, kwargs, checks). Each check: (measure, lo, hi). Volts and amps. Every armed
# witness LOW at or above the 10k floor is held to the requirement, LOW_REQ; case A also
# holds the typical board to the Sec.12 SCREEN (0.30 V at 10k), which a board inside
# Toshiba's limits may exceed -- the worst-case cases W2/W5/W6 show by how much. Cases
# below the floor are reported and held to nothing, except Y, which must lose the LOW.
WORST = dict(vsat=VSAT_WORST, isink=ISINK_WORST, vpu=VPU_WORST)
HOT = dict(vsat=VSAT_HOT, isink=ISINK_HOT, vpu=VPU_WORST)
AGED = dict(vsat=VSAT_AGED, isink=ISINK_AGED, vpu=VPU_WORST)
AGED_KNEE = dict(vsat=VSAT_AGED_KNEE, isink=ISINK_AGED, vpu=VPU_WORST)
KIOSK_BOUNDED = dict(vhi=VOH_KIOSK, rdrv=0, rser=100 * 1.01, rpd=47e3 * 0.99,
                     led_is=led_is_for(VF_BOUNDED, I_SCREEN), rtol=TOL_INPUT)
CASES = [
    ("A_armed_10k", dict(armed=True, rpu=10e3),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, 0.30), ("VWS_PRE", 0, 0.30),
      ("VG_MID", -0.01, 0.01), ("VRAW_MID", 0, 0.8)]),
    # Below the 10k floor (R-L65): the typical board at the retired 4.7k bound. Reported.
    ("B_armed_4k7", dict(armed=True, rpu=4.7e3), []),
    ("C_armed_1k", dict(armed=True, rpu=1e3), [("VWS_MID", 0.8, 1.3)]),   # fails, as it must
    ("D_disarmed_10k", dict(armed=False, rpu=10e3), [("VWS_MID", 4.9, 5.1)]),
    # The ceiling (ruling R-L70): released, wl-sync's rail 5 % low, the whole 43 uA promise
    # budget leaking (on top of the bench's TVS shunt). At 47k the HIGH clears V_IH + guard;
    # at 68k, the next E12 above the ~60.5k limit, it does not -- the negative control.
    ("Z_released_47k_43uA", dict(armed=False, rpu=CEILING_PULLUP, vpu=VPU_LOW,
                                 ileak=LEAK_BUDGET), [("VWS_MID", HIGH_REQ, VPU_LOW)]),
    ("Z_released_68k_43uA", dict(armed=False, rpu=68e3, vpu=VPU_LOW, ileak=LEAK_BUDGET),
     [("VWS_MID", 0, HIGH_REQ)]),
    # The same pulled up to +3V3 (ruling R-L70a): 18k passes; 47k, the +5V ceiling, must fail.
    ("Z3_released_18k_43uA", dict(armed=False, rpu=CEILING_PULLUP_3V3, vpu=VPU_LOW_3V3,
                                  ileak=LEAK_BUDGET), [("VWS_MID", HIGH_REQ, VPU_LOW_3V3)]),
    ("Z3_released_47k_43uA", dict(armed=False, rpu=CEILING_PULLUP, vpu=VPU_LOW_3V3,
                                  ileak=LEAK_BUDGET), [("VWS_MID", 0, HIGH_REQ)]),
    ("E_bench_earthed", dict(armed=True, rpu=10e3, bond=True),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, LOW_REQ)]),
    ("F_no_reward_cable", dict(armed=True, rpu=10e3, rwd_cable=False),
     [("VWS_MID", 0, LOW_REQ), ("VG_MID", -0.01, 0.01), ("ILED_MID", -1e-6, 1e-6)]),
    ("G_no_witness_cable", dict(armed=True, rpu=10e3, wit_cable=False),
     [("ILED_MID", 0.95e-3, 1.10e-3)]),
    ("H_ctr_10pct", dict(armed=True, rpu=10e3, ctr=0.10), [("VRAW_MID", 0, 0.8)]),
    # The kiosk at VOH 3.8 V through wl-sync's driver model, nominal parts (~0.70 mA).
    ("I_kiosk_3v8", dict(armed=True, rpu=10e3, vhi=3.8), [("ILED_MID", 0.65e-3, 0.75e-3)]),
    # The kiosk's bounded drive (R-L66; docstring): >= 0.61 mA, against the 0.5 mA screen.
    ("I_kiosk_bounded", dict(armed=True, rpu=10e3, **KIOSK_BOUNDED),
     [("ILED_MID", 0.61e-3, 0.62e-3)]),
    ("J_reverse_drive", dict(armed=True, rpu=10e3, vhi=-5.0), [("VLEDREV_MAX", 0, 1.0)]),
    ("K_hct_vcc_max", dict(armed=True, rpu=10e3, vhi=5.5), [("ILED_MID", 1.0e-3, 1.25e-3)]),
    ("L_ct_30n", dict(armed=True, rpu=10e3, ct=30e-9), [("VWS_MID", 0, LOW_REQ)]),
    # THE WORST CASE (review I-2): VCE(sat) at its 0.3 V guarantee (Ta = 25 C), the weakest
    # drive, a 5 % high pull-up rail, at the 10k floor (R-L65). Held to LOW_REQ.
    ("W2_worst_10k", dict(armed=True, rpu=10e3, **WORST), [("VWS_MID", 0, LOW_REQ)]),
    ("W3_worst_1k", dict(armed=True, rpu=1e3, **WORST), [("VWS_MID", VIL_WSYNC, 2.0)]),
    # The same worst case at the interior's 66 C limit (re-review 1, N-1; see docstring).
    ("W5_worst_10k_66C", dict(armed=True, rpu=10e3, **HOT), [("VWS_MID", 0, LOW_REQ)]),
    # AGED as well (R-L65): ten years at Dt = 0.5, 66 C, the saturated-CTR guarantee.
    ("W6_aged_10k_66C", dict(armed=True, rpu=10e3, **AGED), [("VWS_MID", 0, LOW_REQ)]),
    # The same at the floor's -1 % end (ruling R-L71: 10 kOhm nominal, 9.90 kOhm actual).
    ("W6m_aged_9k9_66C", dict(armed=True, rpu=FLOOR_PULLUP_MIN, **AGED),
     [("VWS_MID", 0, LOW_REQ)]),
    # The same with temperature counted twice (M-3 sensitivity; AKX00788 p.16 counts it
    # once): the knee scaled x1.20 as well. Still held to LOW_REQ.
    ("W7_aged_10k_66C_knee", dict(armed=True, rpu=10e3, **AGED_KNEE),
     [("VWS_MID", 0, LOW_REQ)]),
    # BELOW THE FLOOR. The retired 4.7k bound (R-L64 -> R-L65), unaged: it holds, reported.
    ("W1_worst_4k7", dict(armed=True, rpu=4.7e3, **WORST), []),
    ("W4_worst_4k7_66C", dict(armed=True, rpu=4.7e3, **HOT), []),
    # ...and aged: it asks 1.0 mA of a 0.71 mA sink, so the LOW is not covered. It must fail --
    # this is the case that sets the floor at 10k.
    ("Y_aged_4k7_66C", dict(armed=True, rpu=4.7e3, **AGED), [("VWS_MID", VIL_WSYNC, 5.3)]),
    # The retired 3.3k bound at 66 C (0.645 V, 5 mV inside LOW_REQ on a reference curve --
    # why R-L64 raised the floor). Reported, not held to anything.
    ("X_below_floor_3k3_66C", dict(armed=True, rpu=3.3e3, **HOT), []),
]


def sweep(fixed=True):
    with tempfile.TemporaryDirectory() as wd:
        return {name: run(wd, name, fixed=fixed, **kw) for name, kw, _ in CASES}


def failures(results):
    bad = []
    for name, _kw, checks in CASES:
        for key, lo, hi in checks:
            v = results[name].get(key)
            if v is None or not lo <= v <= hi:
                bad.append(f"{name}: {key} = {v} outside [{lo}, {hi}]")
    return bad


def main():
    for fixed in (True, False):
        res = sweep(fixed)
        print(f"== {'AFTER' if fixed else 'BEFORE (negative control)'} Step 9f")
        for name, _kw, _c in CASES:
            r = res[name]
            print(f"  {name:20s} I_LED {r.get('ILED_MID', float('nan')) * 1e3:7.4f} mA | "
                  f"GND-CHASSIS {r.get('VG_MID', float('nan')):8.4f} V | "
                  f"witness pre {r.get('VWS_PRE', float('nan')):6.3f} mid "
                  f"{r.get('VWS_MID', float('nan')):6.3f} V | LED rev max "
                  f"{r.get('VLEDREV_MAX', float('nan')):6.3f} V")
        if fixed:
            bad = failures(res)
            print("  checks:", "PASS" if not bad else "FAIL\n    " + "\n    ".join(bad))
    return 1 if failures(sweep(True)) else 0


if __name__ == "__main__":
    sys.exit(main())
