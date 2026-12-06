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
    J4 -> FB1 (~0) -> R14 100 -> RWD_IN_PROT -> R15 3.6k -> U6's LED.
  * wl-sync's witness input (the spec Sec.2.3 ask): a pull-up `rpu` to its +5 V, its own
    BAT54S, 100 ohm -> the coax; J5 -> FB2 -> R20 100 -> WITNESS_DRV -> U9's collector.
  * U6's transistor: Ic = CTR x I_LED into R16 100k to the juicer's +5 V. U9: a 4 mA sink
    while armed (Rank Y's 50 % at the 8.1 mA drive), off when disarmed.
  * `fixed=True` is the regenerated sheet: U6 pin 2 and U9 pin 3 on RWD_RTN / WIT_RTN,
    each tied to CHASSIS (0 V sources stand in for the net ties), D2/D3 one BAT54 each,
    anode on the return. `fixed=False` is the sheet before Step 9f: both returns on G and
    BAT54S clamps to +5V/G -- the negative control.

Run `python3 hardware/spice/bnc_loops.py`; tests/test_spice_bnc_loops.py runs it too.
"""
import os
import re
import subprocess
import sys
import tempfile

T0, TW = 100e-3, 199e-3   # the command's rising edge, and wl-sync's manual one-shot width


def netlist(fixed=True, armed=True, rpu=10e3, ct=50e-9, bond=False, rwd_cable=True,
            wit_cable=True, ctr=0.5, vhi=5.0):
    rtn1, rtn2 = ("RTN1", "RTN2") if fixed else ("G", "G")
    clamps = (
        "D2 RTN1 P BAT54\nD3 RTN2 W BAT54\nVNT1 RTN1 0 0\nVNT2 RTN2 0 0"
        if fixed else
        "D2LO G P BAT54\nD2HI P V5J BAT54\nD3LO G W BAT54\nD3HI W V5J BAT54"
    )
    stop = T0 + TW + 100e-3
    return f"""* wl-juicer BNC loops, {'after' if fixed else 'BEFORE'} Step 9f
.model BAT54 D(IS=9.9e-8 N=1.34 RS=1 CJO=10p BV=30)
.model IRED D(IS=3.7e-13 N=2 RS=2 CJO=20p BV=5 IBV=10u)
VJ V5J G DC 5
RLOAD V5J G 100
R13 G 0 1MEG
CT G 0 {ct}
{'RBOND G 0 0.1' if bond else '* floating: no bond'}
VRW SRC 0 PWL(0 0 {T0} 0 {T0 + 10e-9} {vhi} {T0 + TW} {vhi} {T0 + TW + 10e-9} 0)
ROUT SRC S1 25
R203 S1 RC 100
RCOAX1 RC J4C {'0.05' if rwd_cable else '1G'}
R14 J4C P 100
R15 P A 3.6k
VSENS A A2 0
DLED A2 {rtn1} IRED
R16 V5J RAW 100k
BPT RAW G I = {ctr}*max(i(VSENS),0)*tanh(max(v(RAW,G),0)/0.05)
CRAW RAW G 10p
V5S V5S 0 DC 5
RPU V5S WS {rpu}
DSLO 0 WS BAT54
DSHI WS V5S BAT54
RS100 WS WC 100
RCOAX2 WC J5C {'0.05' if wit_cable else '1G'}
R20 J5C W 100
BU9 W {rtn2} I = {4e-3 if armed else 0}*tanh(max(v(W,{rtn2})-0.05,0)/0.05)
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


# (name, kwargs, checks). Each check: (measure, lo, hi). Volts and amps.
CASES = [
    ("A_armed_10k", dict(armed=True, rpu=10e3),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, 0.25), ("VWS_PRE", 0, 0.25),
      ("VG_MID", -0.01, 0.01), ("VRAW_MID", 0, 0.8)]),
    ("B_armed_3k3", dict(armed=True, rpu=3.3e3), [("VWS_MID", 0, 0.45)]),
    ("C_armed_1k", dict(armed=True, rpu=1e3), [("VWS_MID", 0.8, 1.3)]),   # why >= 3.3k
    ("D_disarmed_10k", dict(armed=False, rpu=10e3), [("VWS_MID", 4.9, 5.1)]),
    ("E_bench_earthed", dict(armed=True, rpu=10e3, bond=True),
     [("ILED_MID", 0.95e-3, 1.10e-3), ("VWS_MID", 0, 0.25)]),
    ("F_no_reward_cable", dict(armed=True, rpu=10e3, rwd_cable=False),
     [("VWS_MID", 0, 0.25), ("VG_MID", -0.01, 0.01), ("ILED_MID", -1e-6, 1e-6)]),
    ("G_no_witness_cable", dict(armed=True, rpu=10e3, wit_cable=False),
     [("ILED_MID", 0.95e-3, 1.10e-3)]),
    ("H_ctr_10pct", dict(armed=True, rpu=10e3, ctr=0.10), [("VRAW_MID", 0, 0.8)]),
    ("I_kiosk_3v8", dict(armed=True, rpu=10e3, vhi=3.8), [("ILED_MID", 0.65e-3, 0.75e-3)]),
    ("J_reverse_drive", dict(armed=True, rpu=10e3, vhi=-5.0), [("VLEDREV_MAX", 0, 1.0)]),
    ("K_hct_vcc_max", dict(armed=True, rpu=10e3, vhi=5.5), [("ILED_MID", 1.0e-3, 1.25e-3)]),
    ("L_ct_30n", dict(armed=True, rpu=10e3, ct=30e-9), [("VWS_MID", 0, 0.25)]),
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
