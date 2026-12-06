"""The two BNC loops in a floating box, before and after Step 9f (ruling R-L60).

Hand-written, like every bench here: the kicad-happy:spice skill finds no subcircuit in
these loops (each one closes through wl-sync, off this board), so it cannot ask the
question. Re-derived from the independent check of 2026-12-06, which found the defect with
this model.

THE MODEL. Node 0 is CHASSIS: the enclosure, both BNC shells and, through the braid
(~0 ohm), wl-sync's DGND. `G` is the juicer's internal GND, joined to 0 only by R13 (1 Mohm)
and the EMC capacitance `ct` (C22 10 nF plus FL1-FL4 10 nF each, 30-50 nF), unless `bond`
earths it -- the bench with an SWD probe or a scope ground attached.

  * wl-sync's reward driver: 74HCT32 (modelled 25 ohm) -> R203 100 ohm -> the coax centre;
    J4 -> FB1 (~0) -> R15 100 -> RWD_IN_PROT -> R16 3.6k -> U6's LED.
  * wl-sync's witness input (the spec Sec.2.3 ask): a pull-up `rpu` to its +5 V (`vpu`),
    placed on the receiver side of its 100 ohm (the conservative placement: both 100 ohms
    then sit between U9 and the receiver pin), its own BAT54S, 100 ohm -> the coax;
    J5 -> FB2 -> R21 100 -> WITNESS_DRV -> U9's collector.
  * U6's transistor: Ic = CTR x I_LED into R17 100k to the juicer's +5 V.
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
    `isink` defaults to Rank GB's floor, CTR >= 100 % (p.2), at R20's nominal 8.1 mA; the
    worst-case cases use 6.3 mA (VF 1.4 V max, p.3; +4.75 V; ~0.4 V across the mux).
    `isink` only matters when the pull-up asks more than it (the 1k case).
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
<= LOW_REQ = 0.65 V at the receiver pin over the box's interior range up to 66 C, for any
pull-up of 4.7 kOhm or more (ruling R-L64; 10 kOhm recommended). Worst case at the 4.7k
floor: 0.505 V at 25 C (W1), 0.564 V at 66 C (W4) -- 0.145 V / 0.086 V under LOW_REQ,
0.295 V / 0.236 V under V_IL. At 10k: 0.399 V / 0.458 V. The bound was 3.3 kOhm until
R-L64; at 66 C it held by 5 mV on a reference curve (case X, kept below the floor, no check).
"""
import os
import re
import subprocess
import sys
import tempfile

T0, TW = 100e-3, 199e-3   # the command's rising edge, and wl-sync's manual one-shot width
VIL_WSYNC = 0.8           # SN74LVC541A V_IL max at VCC 2.7-3.6 V
GUARD = 0.15              # the stated guard band below it
LOW_REQ = VIL_WSYNC - GUARD

# {reference: (Value as on the sheet, the two nets it sits between)} -- see the docstring.
SHEET = {
    "R15": ("100", {"RWD_IN_L", "RWD_IN_PROT"}),
    "R16": ("3.6k", {"RWD_IN_PROT", "RWD_LED_A"}),
    "R17": ("100k", {"+5V", "REWARD_IN_RAW"}),
    "R20": ("470", {"+5V", "WITNESS_LED_A"}),
    "R21": ("100", {"WITNESS_DRV", "WITNESS_L"}),
    "D4": ("BAT54,215", {"RWD_IN_PROT", "RWD_RTN"}),
    "D5": ("BAT54,215", {"WITNESS_DRV", "WIT_RTN"}),
    "TVS1": ("CDSOD323-T08L", {"RWD_IN_PROT", "RWD_RTN"}),
    "TVS2": ("CDSOD323-T08L", {"WITNESS_DRV", "WIT_RTN"}),
}


def ohms(value):
    """'3.6k' -> 3600.0, '100' -> 100.0 -- the sheet's Value spelling."""
    mult = {"k": 1e3, "M": 1e6}
    return float(value[:-1]) * mult[value[-1]] if value[-1] in mult else float(value)


R15, R16, R17, R20, R21 = (ohms(SHEET[r][0]) for r in ("R15", "R16", "R17", "R20", "R21"))
IF_U9 = (5.0 - 1.2) / R20        # U9's nominal LED current, 8.1 mA
VSAT_TYP, VSAT_WORST = 0.12, 0.30
ISINK_WORST = 6.3e-3
VSAT_HOT, ISINK_HOT = 1.20 * VSAT_WORST, 0.75 * ISINK_WORST   # 66 C, scaled from p.7


def netlist(fixed=True, armed=True, rpu=10e3, ct=50e-9, bond=False, rwd_cable=True,
            wit_cable=True, ctr=0.5, vhi=5.0, vsat=VSAT_TYP, isink=IF_U9, vpu=5.0):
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
.model IRED D(IS=3.7e-13 N=2 RS=2 CJO=20p BV=5 IBV=10u)
.model TVS D(IS=1e-12 N=1 RS=0.5 CJO=1p BV=8.5 IBV=1m)
VJ V5J G DC 5
RLOAD V5J G 100
R13 G 0 1MEG
CT G 0 {ct}
{'RBOND G 0 0.1' if bond else '* floating: no bond'}
VRW SRC 0 PWL(0 0 {T0} 0 {T0 + 10e-9} {vhi} {T0 + TW} {vhi} {T0 + TW + 10e-9} 0)
ROUT SRC S1 25
R203 S1 RC 100
RCOAX1 RC J4C {'0.05' if rwd_cable else '1G'}
R15 J4C P {R15}
R16 P A {R16}
VSENS A A2 0
DLED A2 {rtn1} IRED
R17 V5J RAW {R17}
BPT RAW G I = {ctr}*max(i(VSENS),0)*tanh(max(v(RAW,G),0)/0.05)
CRAW RAW G 10p
V5S V5S 0 DC {vpu}
RPU V5S WS {rpu}
DSLO 0 WS BAT54
DSHI WS V5S BAT54
RS100 WS WC 100
RCOAX2 WC J5C {'0.05' if wit_cable else '1G'}
R21 J5C W {R21}
BU9 W {rtn2} I = {isink if armed else 0}*tanh(max(v(W,{rtn2})-{vsat},0)/0.02)
CW W {rtn2} 10p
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
# witness LOW is held to the requirement, LOW_REQ; cases A and B also hold the typical
# board to the Sec.12 SCREENS (0.30 V at 10k, 0.40 V at the 4.7k floor), which a board inside
# Toshiba's limits may exceed -- the worst-case cases W1/W2 show by how much.
WORST = dict(vsat=VSAT_WORST, isink=ISINK_WORST, vpu=5.25)
HOT = dict(vsat=VSAT_HOT, isink=ISINK_HOT, vpu=5.25)
CASES = [
    ("A_armed_10k", dict(armed=True, rpu=10e3),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, 0.30), ("VWS_PRE", 0, 0.30),
      ("VG_MID", -0.01, 0.01), ("VRAW_MID", 0, 0.8)]),
    ("B_armed_4k7", dict(armed=True, rpu=4.7e3), [("VWS_MID", 0, 0.40)]),
    ("C_armed_1k", dict(armed=True, rpu=1e3), [("VWS_MID", 0.8, 1.3)]),   # fails, as it must
    ("D_disarmed_10k", dict(armed=False, rpu=10e3), [("VWS_MID", 4.9, 5.1)]),
    ("E_bench_earthed", dict(armed=True, rpu=10e3, bond=True),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, LOW_REQ)]),
    ("F_no_reward_cable", dict(armed=True, rpu=10e3, rwd_cable=False),
     [("VWS_MID", 0, LOW_REQ), ("VG_MID", -0.01, 0.01), ("ILED_MID", -1e-6, 1e-6)]),
    ("G_no_witness_cable", dict(armed=True, rpu=10e3, wit_cable=False),
     [("ILED_MID", 0.95e-3, 1.10e-3)]),
    ("H_ctr_10pct", dict(armed=True, rpu=10e3, ctr=0.10), [("VRAW_MID", 0, 0.8)]),
    ("I_kiosk_3v8", dict(armed=True, rpu=10e3, vhi=3.8), [("ILED_MID", 0.65e-3, 0.75e-3)]),
    ("J_reverse_drive", dict(armed=True, rpu=10e3, vhi=-5.0), [("VLEDREV_MAX", 0, 1.0)]),
    ("K_hct_vcc_max", dict(armed=True, rpu=10e3, vhi=5.5), [("ILED_MID", 1.0e-3, 1.25e-3)]),
    ("L_ct_30n", dict(armed=True, rpu=10e3, ct=30e-9), [("VWS_MID", 0, LOW_REQ)]),
    # THE WORST CASE (review I-2): VCE(sat) at its 0.3 V guarantee (Ta = 25 C), the weakest
    # drive, a 5 % high pull-up rail, at the 4.7k floor (R-L64) and at 10k. Held to LOW_REQ.
    ("W1_worst_4k7", dict(armed=True, rpu=4.7e3, **WORST), [("VWS_MID", 0, LOW_REQ)]),
    ("W2_worst_10k", dict(armed=True, rpu=10e3, **WORST), [("VWS_MID", 0, LOW_REQ)]),
    ("W3_worst_1k", dict(armed=True, rpu=1e3, **WORST), [("VWS_MID", VIL_WSYNC, 2.0)]),
    # The same worst case at the interior's 66 C limit (re-review 1, N-1; see docstring).
    ("W4_worst_4k7_66C", dict(armed=True, rpu=4.7e3, **HOT), [("VWS_MID", 0, LOW_REQ)]),
    ("W5_worst_10k_66C", dict(armed=True, rpu=10e3, **HOT), [("VWS_MID", 0, LOW_REQ)]),
    # BELOW THE FLOOR: the retired 3.3k bound at 66 C (0.645 V, 5 mV inside LOW_REQ on a
    # reference curve -- why R-L64 raised the floor). Reported, not held to anything.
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
