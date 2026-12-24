#!/usr/bin/env python3
"""The motor cut-off (Step 9t fix round 5): does Q203 leave VREF alone in health, and stop the motor when asked?

Run: python3 hardware/spice/motor_cut.py        (needs ngspice; a few seconds)
Judged by tests/test_spice_motor_cut.py, which also holds SHEET against the committed netlist.

Q203 (AO3400A) shorts VREF to GND when the supervisor's PB5 drives MOTOR_CUT_MCU HIGH; R223 (100k)
holds its gate LOW otherwise. VREF is 5 V x 470/10470 = 0.2244 V, and sets both phases' current.

 1. LEAKAGE. Q203's hot drain leakage flows out of the divider and lowers VREF.
 2. PICK-UP. With the MCU in reset only R223 holds the gate, at the end of a 110 mm track beside
    PHASE_A_DIR. How far do the edges lift the gate, and does VREF move?
 3. THE CUT. The phase current with VREF shorted, over the coils, packs and op-amp offset.

[AOS] AO3400A Rev 3.1 (July 2023): IDSS <= 1 uA at 25 C, <= 5 uA at 55 C, both at VDS 30 V; IGSS <=
100 nA; VGS(th) 0.65-1.45 V at 250 uA; RDS(on) <= 48 mOhm at VGS 2.5 V; Ciss 630, Coss 75, Crss 50 pF
typical at VDS 15 V, and by Fig. 8 higher near 0 V.
ASSUMED, each on the harmful side: leakage doubles every 10 C and is as large at 0.22 V as at 30 V;
VGS(th) falls 3 mV/C, 100 mV a decade below it; Ciss only 500 pF, Coss 500 pF and Crss 300 pF at 0 V;
0.2 uA into the gate node (IGSS and the pin's own +/-70 nA, DS12991 Table 48);
the gate track's WHOLE capacitance (110 mm of the board's 0.2 mm microstrip) couples to PHASE_A_DIR,
and the same again to a motor lead. Nothing here is measured: spec Sec.12's new-board check is.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase_drive as pd  # noqa: E402

SHEET = {"fet": "AO3400A", "gate_r": 100e3, "c_vref": 470e-9}
HOT_C = 66.0                                    # the interior's limit (part-selection.md Sec.13.3)
VREF_OFFSET = 4.5e-3                            # MCP6002 input offset, maximum (DS20001733L)
TRACK_MM, W_MM, H_MM, ER = 110.0, 0.2, 0.1855, 4.74         # the stackup's outer prepreg


def r_vref(hold=False):
    """The resistance VREF is seen through: the divider, with R85 across it at hold."""
    g = 1 / pd.SHEET["vref_top"] + 1 / pd.SHEET["vref_bottom"] + (1 / pd.SHEET["r_hold"] if hold else 0)
    return 1 / g


def idss(celsius):
    return 5e-6 * 2 ** ((celsius - 55) / 10)


def leak_error(celsius, hold=False):
    """The fraction by which the leakage lowers VREF, and so the phase current."""
    vref = (pd.I_HOLD if hold else pd.I_RUN) * pd.SHEET["rsense"]
    return idss(celsius) * r_vref(hold) / vref


def track_pf(mm=TRACK_MM):
    """A microstrip's capacitance to everything (Hammerstad, w/h > 1)."""
    u = W_MM / H_MM
    ee = (ER + 1) / 2 + (ER - 1) / 2 / math.sqrt(1 + 12 / u)
    z0 = 376.73 / (math.sqrt(ee) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    return math.sqrt(ee) / (2.998e8 * z0) * mm / 1000 * 1e12


_PICKUP = """* the undriven gate beside two aggressors, 2.96 ms apart per reversal
V5 v5 0 5
Rt v5 vref 10k
Rb vref 0 470
Cv vref 0 {cv} IC=0.2244
Vdir dir 0 PULSE(0 5 1m 5n 5n 2.96m 5.92m)
Vlead lead 0 PULSE(-1 9.4 1m 100n 100n 2.96m 5.92m)
C1 dir g {cm}p
C2 lead g {cm}p
Rg g 0 {rg}
Ileak 0 g 0.2u
Cgs g 0 200p
Cgd g vref 300p
Cds vref 0 200p
Bq vref 0 I = min(250u*pow(10, (v(g)-{vth})/0.1), 1)*(1-exp(-max(v(vref),0)/0.0259))
.tran 2u 40m 0 2u uic
.control
run
meas tran gpk MAX v(g) from=5m
meas tran vlo MIN v(vref) from=5m
meas tran vhi MAX v(vref) from=5m
meas tran vav AVG v(vref) from=5m
.endc
.end
"""


def pickup(cm_pf=None, rg=None):
    """{gate peak V, VREF's largest excursion and its mean shift as fractions}; R223 alone on the gate."""
    vth = 0.65 - 0.003 * (HOT_C - 25)
    out, _ = pd._run(_PICKUP.format(cv=SHEET["c_vref"], cm=track_pf() if cm_pf is None else cm_pf,
                                    rg=SHEET["gate_r"] if rg is None else rg, vth=vth))
    g = {k: float(v) for k, v in re.findall(r"^(gpk|vlo|vhi|vav)\s*=\s*(\S+)", out, re.M)}
    if len(g) != 4:
        raise RuntimeError(out[-1500:])
    return {"gate": g["gpk"], "excursion": max(pd.VREF - g["vlo"], g["vhi"] - pd.VREF) / pd.VREF,
            "mean": (g["vav"] - pd.VREF) / pd.VREF}


ON, OFF, END = 20e-3, 60e-3, 90e-3


def cut(vbat, coil, offset=0.0, r_on=0.048):
    """phase_drive.py's reversing phase, VREF's own network, Q203 closed from 20 to 60 ms: the mean
    current before, 5 ms after the cut and later, and the peak after release."""
    text = pd._REVERSAL.format(half=2 * pd.STEP_S, voh=pd.OP_AMP["MCP6002"]["voh_typ"],
                               **pd._params("IRL510PBF", vbat, coil, pd.I_RUN, 1500, 1e6, 1.6))
    ref = (f"V5 v5 0 5\nRt v5 vd 10k\nRb vd 0 470\nCv vd 0 {SHEET['c_vref']} IC=0.2244\n"
           f"Vos vr vd {offset}\nVc ctl 0 PWL(0 0 {ON} 0 {ON + 1e-6} 3 {OFF} 3 {OFF + 1e-6} 0)\n"
           f".model SW SW(VT=1.5 VH=0.1 RON={r_on} ROFF=1e9)\nS1 vd 0 ctl 0 SW\n")
    text, n = re.subn(r"Vref vr 0 .*\n", lambda _: ref, text)
    text, m = re.subn(r"\.tran .*", f".tran 5u {END} 0 5u uic", text)
    meas = (f"meas tran run AVG ic from=5m to={ON}\nmeas tran cut MAX ic from={ON + 5e-3} to={OFF}\n"
            f"meas tran rel MAX ic from={OFF} to={END}\n")
    text, k = re.subn(r"meas tran iavg(.|\n)*?(?=\.endc)", lambda _: meas, text)
    assert (n, m, k) == (1, 1, 1)
    out, _ = pd._run(text)
    g = {k: float(v) for k, v in re.findall(r"^(run|cut|rel)\s*=\s*(\S+)", out, re.M)}
    if len(g) != 3:
        raise RuntimeError(out[-1500:])
    return g


def main():
    print("1. leakage: VREF, and so the current, lower by at most")
    for c in (55, HOT_C):
        print(f"   {c:.0f} C: {idss(c) * 1e6:.1f} uA, run {leak_error(c):.1%}, hold {leak_error(c, True):.1%}")
    print(f"   Coss 500 pF on 470 nF: {500e-12 / SHEET['c_vref']:.2%} of VREF's time constant")
    print(f"2. pick-up, R223 alone on the gate; the track is {track_pf():.1f} pF in all")
    for cm in (None, 100.0):
        r = pickup(cm)
        print(f"   {'the whole of it to each' if cm is None else f'{cm:.0f} pF to each (control)'}: "
              f"gate {r['gate']:.3f} V, VREF {r['excursion']:.2%} at most, {r['mean']:+.3%} mean")
    print("3. the cut: phase current, A: mean before, largest from 5 ms after, peak after release")
    for vbat, coil in ((8.4, "nominal"), (6.4, "slowest"), (8.4, "fastest")):
        for off in (0.0, VREF_OFFSET, -VREF_OFFSET):
            g = cut(vbat, coil, off)
            print(f"   {vbat} V {coil:8s} offset {off * 1e3:+.1f} mV: {g['run']:.3f} {g['cut']:.3f} {g['rel']:.3f}")


if __name__ == "__main__":
    main()
