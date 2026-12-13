#!/usr/bin/env python3
"""The phase drive against the Boxer 9QX's motor (Step 9n): headroom, loop, reversal and heat.

Run: python3 hardware/spice/phase_drive.py        (needs ngspice; about a minute)
Judged by tests/test_spice_phase_drive.py, which also checks SHEET against the committed drive
sheet, so these numbers cannot drift from the board.

FOUR QUESTIONS, and why each needs its own answer:
 1. HEADROOM. Can the op-amp pull the pass FET's gate high enough for the set current? Until Step
    9n nobody had asked. The IRF510 needs about 4.85 V of VGS at 0.68 A (Vishay 91015 Rev D Fig.3,
    typical) and its gate sits 0.22 V higher still; the LM2904 on +5 V gives 3.3 V minimum, 3.5 V
    typical (onsemi LM358/D Rev 36). That drive could not have turned the motor. The old SPICE
    bench hid it: VTO 2.0 V with an op-amp that had no supply rails.
 2. LOOP. The phase margin with 2.7 ohm and 4.3 mH instead of 5.6 ohm and 3.08 mH.
 3. REVERSAL. Full-step drive reverses each phase every second step, 2.96 ms apart. What share of
    the set current is there on average, with the worst coil and the flattest pack?
 4. HEAT. What the pass device dissipates in a dose, at hold, and with VREF stuck at full.

THE CIRCUIT is the sheet's: VBAT -> IRF9540N -> coil -> IRLZ44N -> pass FET -> 0.33 ohm, the
bridge gates behind 10k, the op-amp integrating through 10k and Cc. The low-side bridge FET is in
it because a 2.7 ohm coil changes its job: its gate is at VBAT and its source at VBAT - I x Rcoil,
so it has only 1.8 V of VGS from the coil (3.8 V with 5.6 ohm). It then settles as a follower,
dropping a few tenths of a volt more. That is compliance and heat, not a fault.

MODELS. Level-1 FETs fitted to data-sheet points, an op-amp with one pole, a slew-free output and
hard rails. STATED figures carry their source below; FIT and ASSUMED ones say so. Nothing here is
measured. Back-EMF is left out, as in spec Sec.5.1: at 675 full steps a second it is small but not
zero, and the first board's phase-current trace (spec Sec.12) is the check.
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STEP_S = 1 / 675.0
# What the bench assumes of the sheet (tests/test_spice_phase_drive.py reads the sheet).
# rgate: 470 ohm since Step 9n Part 1 fix round 1 (review minor 3; it was 100). Microchip DS20001733L
# Fig. 4-4 asks for an isolating resistor when the MCP6002 drives more than about 100 pF at a noise
# gain of 1, which the gate is at the loop's high frequencies (Cc shorts the output to the input).
SHEET = {"pass_fet": "IRL510PBF", "op_amp": "MCP6002", "cc_pf": 1500, "rfb": 10e3, "rgate": 470,
         "rsense": 0.33, "vref_top": 10e3, "vref_bottom": 470, "r_hold": 470, "r_bridge_gate": 10e3,
         "heatsink": "531102B02500G"}
VREF = 5 * SHEET["vref_bottom"] / (SHEET["vref_top"] + SHEET["vref_bottom"])
I_RUN = VREF / SHEET["rsense"]                                        # 0.680 A
_HALF = 1 / (1 / SHEET["vref_bottom"] + 1 / SHEET["r_hold"])
I_HOLD = 5 * _HALF / (SHEET["vref_top"] + _HALF) / SHEET["rsense"]    # 0.348 A

# Boxer D9032.003 p.2: 2.7 ohm +/-10 %, 4.3 mH +/-20 %, 24 V, 1.0 A, ambient -20 to 50 C.
COIL = {"nominal": (2.7, 4.3), "slowest": (2.97, 5.16), "stiffest": (2.43, 5.16),
        "fastest": (2.43, 3.44)}
MOTOR_AMBIENT_MAX_C = 50.0
OLD_COIL = (5.6, 3.08)                          # NEMA11-13-01D-AMT112S, until Step 9n
VBAT = (6.4, 8.4)

# VGS for the set current: stated typical curve, plus the spread of the stated threshold.
#   IRL510PBF, Vishay 91297 Rev C: VGS(th) 1.0-2.0 V; Fig.3, 25 C: ~2.6 V at 0.68 A, ~2.8 at 1 A.
#   IRF510PBF, Vishay 91015 Rev D: VGS(th) 2.0-4.0 V; Fig.3, 25 C: ~4.85 V at 0.68 A.
# "shift" is a THRESHOLD-SHIFT ESTIMATE, not a stated worst case: it moves Fig.3's typical curve by
# the distance from the curve's own threshold (FIT) to the stated maximum. Fig.3's part is a typical
# one whose threshold the sheet does not give, so "bound" moves it by the whole stated range instead
# (vth_max - vth_min), as if Fig.3 had been drawn from a part at the minimum (Step 9n Part 1 review,
# minor 2). The margin survives both.
PASS = {"IRL510PBF": dict(vto=1.885, kp=2.4, vth_min=1.0, vth_max=2.0, vgs={0.68: 2.6, 1.0: 2.8},
                          rth_jc=3.5, cgs=245, cgd=45),
        "IRF510PBF": dict(vto=3.9, kp=1.5, vth_min=2.0, vth_max=4.0, vgs={0.68: 4.85, 1.0: 5.0},
                          rth_jc=3.5, cgs=170, cgd=40)}
# Output high on a +5 V supply. The +5 V rail is taken at 4.75 V (ASSUMED 5 % low).
#   MCP6002, Microchip DS20001733L: VOH >= VDD - 25 mV (0.5 V input overdrive), GBW 1 MHz typ.
#   LM2904, onsemi LM358/D Rev 36: VOH 3.3 V min, 3.5 V typ, at VCC 5 V, 2 kohm, 25 C.
OP_AMP = {"MCP6002": dict(voh_min=4.75 - 0.025, voh_typ=4.95), "LM2904": dict(
    voh_min=3.3, voh_typ=3.5)}
# Natural convection, per device: Boyd catalogue ratings; Sil-Pad 900S 3.41 C/W (Henkel TSP 1600S).
HEATSINK = {"531102B02500G": 10.4, "531002B02500G": 13.4}
RTH_PAD = 3.41
TJ_LIMIT_C = 125.0                              # the project's design limit; both FETs allow 175
R_BRIDGE = 0.12                                 # IRF9540N's on-resistance (0.117 ohm max at 10 V)


def headroom(pass_fet, op_amp, amps, bound=False):
    """(typical, threshold-shift estimate) volts the op-amp has left above the gate voltage it must
    reach; with `bound`, the second figure moves the curve by the whole stated threshold range."""
    fet, amp = PASS[pass_fet], OP_AMP[op_amp]
    vs = amps * SHEET["rsense"]
    typ = amp["voh_typ"] - (fet["vgs"][amps] + vs)
    shift = (fet["vth_max"] - fet["vth_min"]) if bound else max(0.0, fet["vth_max"] - fet["vto"])
    return typ, amp["voh_min"] - (fet["vgs"][amps] + shift + vs)


def pass_watts(amps, vbat=8.4, coil="nominal"):
    """Dissipation with the current standing still in the coil: all the voltage the coil, the
    bridge and the sense resistor do not drop. The low-side bridge FET's own follower drop (0.3 to
    0.9 V) is charged to the pass device, so this is an upper bound."""
    r = COIL[coil][0] if isinstance(coil, str) else coil
    return amps * (vbat - amps * (r + R_BRIDGE + SHEET["rsense"]))


def ambient_limit(watts, heatsink=None, pass_fet=None):
    """The warmest air beside the heatsink that keeps the junction at TJ_LIMIT_C."""
    rth = (PASS[pass_fet or SHEET["pass_fet"]]["rth_jc"] + RTH_PAD
           + HEATSINK[heatsink or SHEET["heatsink"]])
    return TJ_LIMIT_C - watts * rth


def exponential_average(coil, vbat, step_s, amps=0.67, extra=0.0):
    """Spec Sec.5.1's own formula: the mean share of the set current over ONE step, the coil
    starting from zero, with no loop. Kept to compare motors on the spec's terms."""
    r, l = COIL[coil] if isinstance(coil, str) else coil
    r += extra
    tau, ratio = l * 1e-3 / r, amps * r / vbat
    t_rise = -tau * math.log(1 - ratio)
    if t_rise >= step_s:
        return (1 - tau / step_s * (1 - math.exp(-step_s / tau))) / ratio
    area = t_rise / ratio - tau                 # integral of the rise, over the set current
    return (area + step_s - t_rise) / step_s


_MODELS = """
.model PASSFET NMOS (LEVEL=1 VTO={vto} KP={kp} LAMBDA=0.01)
* IRLZ44N, FIT: VGS(th) 1.0-2.0 V stated, gfs 21 S at 25 A stated (Intl Rectifier PD-9.1346A)
.model LOWFET NMOS (LEVEL=1 VTO={vth_ls} KP=9 LAMBDA=0.01)
* IRF9540N, FIT: VGS(th) -2 to -4 V, 0.117 ohm at -10 V stated (PD-91437B)
.model HIGHFET PMOS (LEVEL=1 VTO=-3 KP=1.22 LAMBDA=0.01)
.model BODY D (IS=1e-12 RS=0.05)
"""

_LOOP = """* phase current loop, broken at the sense node (Lb short at DC, Cb at AC)
.param GBW={gbw}
""" + _MODELS + """
Vb vb 0 {vbat}
MH c1 gh vb vb HIGHFET W=1 L=1
Rgh 0 gh 10k
Rc c1 x {r}
Lc x c2 {l}m
ML c2 gl rtn 0 LOWFET W=1 L=1
Rgl vb gl {rg_bridge}
Cgsl gl rtn 1550p
Cgdl gl c2 150p
M1 rtn g s 0 PASSFET W=1 L=1
Cgs g s {cgs}p
Cgd rtn g {cgd}p
Rs s 0 {rsense}
Vref vp 0 {vref}
Eg 1 0 vp fb 1e5
Rp 1 2 1k
Cp 2 0 {{1e5/(6283.18531*GBW)}}
Eo 3 0 2 0 1
Ro 3 oa 1200
Rg oa g {rgate}
Rf sb fb {rfb}
Cc oa fb {cc}p
Lb s sb 1k
Vi inj 0 AC 1
Cb inj sb 1k
.control
op
print i(vb) v(c2)-v(rtn) v(rtn)-v(s) v(oa)
ac dec 101 1 1e7
let tdb = db(mag(v(s)/v(sb)))
let tph = 180/pi*cph(v(s)/v(sb))
wrdata loop.txt tdb tph
.endc
.end
"""

_REVERSAL = """* one phase, reversed every second step; leg gates as the sheet drives them
""" + _MODELS + """
Vb vb 0 {vbat}
Vp1 q1 0 PULSE(0 {vbat} 0 1u 1u {{{half}-1u}} {{2*{half}}})
Vp2 q2 0 PULSE({vbat} 0 0 1u 1u {{{half}-1u}} {{2*{half}}})
Ra1 q1 gh1 10k
Ra2 q1 gl1 10k
Rb1 q2 gh2 10k
Rb2 q2 gl2 10k
MH1 c1 gh1 vb vb HIGHFET W=1 L=1
MH2 c2 gh2 vb vb HIGHFET W=1 L=1
ML1 c1 gl1 rtn 0 LOWFET W=1 L=1
ML2 c2 gl2 rtn 0 LOWFET W=1 L=1
CH1 gh1 vb 1300p
CH2 gh2 vb 1300p
CL1 gl1 rtn 1700p
CL2 gl2 rtn 1700p
DH1 c1 vb BODY
DH2 c2 vb BODY
DL1 rtn c1 BODY
DL2 rtn c2 BODY
Rc c1 x {r}
Lc x c2 {l}m IC=0
M1 rtn g s 0 PASSFET W=1 L=1
DM1 s rtn BODY
Cgs g s {cgs}p
Cgd rtn g {cgd}p
Rs s 0 {rsense}
Vref vr 0 {vref}
Ga 0 o1 vr fb {{6.28318e-12*{gbw}}}
Co o1 0 1p
Ro1 o1 0 1.6e10
.model RAIL D (IS=1e-9 N=0.02)
DR1 o1 voh RAIL
DR2 0 o1 RAIL
Vh voh 0 {voh}
Eo o2 0 o1 0 1
Ro o2 oa 1200
Rg oa g {rgate}
Rf s fb {rfb}
Cc oa fb {cc}p
.tran 2u {{6*{half}}} {{4*{half}}} 2u uic
.control
run
let ic = abs(i(Lc))
let pw = (v(rtn)-v(s))*v(s)/{rsense}
meas tran iavg AVG ic
meas tran isgn AVG i(Lc) from={{4*{half}}} to={{5*{half}}}
meas tran ipk MAX ic
meas tran pavg AVG pw
.endc
.end
"""


def _run(text, keep=None):
    exe = shutil.which("ngspice")
    if exe is None:
        raise RuntimeError("ngspice is not installed")
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "x.cir").write_text(text)
        out = subprocess.run([exe, "-b", "x.cir"], cwd=d, capture_output=True, text=True,
                             timeout=300)
        return out.stdout, ((Path(d) / keep).read_text() if keep else "")


def _params(pass_fet, vbat, coil, amps, cc, gbw, vth_ls):
    r, l = COIL[coil] if isinstance(coil, str) else coil
    f = PASS[pass_fet]
    return dict(vto=f["vto"], kp=f["kp"], cgs=f["cgs"], cgd=f["cgd"], vbat=vbat, r=r, l=l,
                vref=amps * SHEET["rsense"], rsense=SHEET["rsense"], rfb=SHEET["rfb"],
                rgate=SHEET["rgate"], cc=cc, gbw=gbw, vth_ls=vth_ls,
                rg_bridge=SHEET["r_bridge_gate"])


def loop(vbat=8.4, coil="nominal", amps=I_RUN, cc=SHEET["cc_pf"], gbw=1e6, vth_ls=1.6,
         pass_fet=SHEET["pass_fet"]):
    """(crossover Hz, phase margin degrees). The margin is the phase of T at |T| = 1; negative is
    unstable."""
    _, data = _run(_LOOP.format(**_params(pass_fet, vbat, coil, amps, cc, gbw, vth_ls)),
                   "loop.txt")
    rows = [[float(x) for x in line.split()] for line in data.splitlines() if line.split()]
    rows = [(c[0], c[1], c[3]) for c in rows]
    for (f0, d0, p0), (f1, d1, p1) in zip(rows, rows[1:]):
        if d0 > 0 >= d1:
            k = d0 / (d0 - d1)
            return f0 * (f1 / f0) ** k, p0 + k * (p1 - p0)
    raise RuntimeError("the loop gain never crosses 1")


def reversal(vbat=6.4, coil="nominal", amps=I_RUN, cc=SHEET["cc_pf"], gbw=1e6, vth_ls=1.6,
             pass_fet=SHEET["pass_fet"], op_amp=SHEET["op_amp"], step_s=STEP_S):
    """{"share": mean current over the two steps a phase keeps one direction, signed, over the set
    current; "peak": A; "watts": the pass device's mean}."""
    text = _REVERSAL.format(half=2 * step_s, voh=OP_AMP[op_amp]["voh_typ"],
                            **_params(pass_fet, vbat, coil, amps, cc, gbw, vth_ls))
    out, _ = _run(text)
    got = {k: float(v) for k, v in re.findall(r"^(iavg|isgn|ipk|pavg)\s*=\s*(\S+)", out, re.M)}
    if len(got) != 4:
        raise RuntimeError(out[-1500:])
    return {"share": abs(got["isgn"]) / amps, "peak": got["ipk"], "watts": got["pavg"]}


def main():
    print(f"set current {I_RUN:.3f} A, hold {I_HOLD:.3f} A")
    print("1. headroom above the gate voltage needed, V (typical, threshold-shift estimate, bound)")
    for fet, amp in (("IRF510PBF", "LM2904"), ("IRL510PBF", "LM2904"),
                     ("IRL510PBF", "MCP6002")):
        print(f"   {fet} + {amp}: " + "; ".join(
            f"{a} A {headroom(fet, amp, a)[0]:+.2f}, {headroom(fet, amp, a)[1]:+.2f}, "
            f"{headroom(fet, amp, a, bound=True)[1]:+.2f}" for a in (0.68, 1.0)))
    print("2. loop")
    for coil in COIL:
        for vbat in VBAT:
            fc, pm = loop(vbat, coil)
            print(f"   {coil:9s} {vbat} V: {fc / 1e3:.2f} kHz, {pm:.1f} deg")
    print(f"   no Cc (control): {loop(cc=0.001)[1]:.1f} deg")
    print("3. reversal")
    for coil in COIL:
        for vbat in VBAT:
            r = reversal(vbat, coil)
            print(f"   {coil:9s} {vbat} V: {100 * r['share']:.1f} % of set, peak {r['peak']:.2f} A, "
                  f"pass device {r['watts']:.2f} W")
    r = reversal(6.4, "slowest", step_s=1e-3)
    print(f"   slowest   6.4 V at 1 kHz: {100 * r['share']:.1f} %")
    print("   spec Sec.5.1's formula, 0.67 A, 6.4 V, coil only / with 0.45 ohm of loop:")
    for name, coil, t in (("old motor, 1000 Hz", OLD_COIL, 1e-3), ("9QX, 1000 Hz", "nominal", 1e-3),
                          ("9QX, 675 Hz", "nominal", STEP_S), ("9QX slowest, 1000 Hz", "slowest", 1e-3),
                          ("9QX slowest, 675 Hz", "slowest", STEP_S)):
        print(f"     {name:22s} {100 * exponential_average(coil, 6.4, t):.1f} / "
              f"{100 * exponential_average(coil, 6.4, t, extra=.45):.1f} %")
    print("4. heat, W per pass device at 8.4 V, and the warmest inside air for Tj 125 C")
    for name, amps, coil in (("hold", I_HOLD, "nominal"), ("VREF stuck at full", I_RUN, "nominal"),
                             ("VREF stuck, coil -10 %", I_RUN, "fastest"), ("1.0 A fallback", 1.0, "nominal")):
        w = pass_watts(amps, coil=coil)
        print(f"   {name:24s} {w:.2f} W: " + ", ".join(
            f"{ambient_limit(w, h):.0f} C on {h}" for h in HEATSINK))
    return 0


if __name__ == "__main__":
    sys.exit(main())
