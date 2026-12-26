"""Sheets 1 and 2 simulated from KiCad's own netlist, with ngspice.

    python3 hardware/fast/sim/power.py            all cases, about a minute on an idle machine
    python3 hardware/fast/sim/power.py on fall    only these
    python3 hardware/fast/sim/power.py plant      one planted fault for each closing test: each must fail

The drawing is exported with kicad-cli and every part of it becomes a line of the circuit; what isn't on the sheets (packs, leads,
button, the transistor of sheet 4, the loads) is added per case. All models are our own fits to the makers' sheets, not the makers' models:
  SQM120P04-04L  sheet 67047: 8 A at 3.0 V gate, 120 A at 4 V, 3.4 mohm at 10 V, Crss 1.0-8 nF; thermal steps of its page 6
  LTC4414        4414fc: 20 mV forward and reverse, gate clamp 8.5 V, sinks 190 uA, off in about 15 us at 15 nF
  regulators     reference and dropout as in the sheets; no loop dynamics, no thermal limit. The current limit of the TPS7A45 falls
                 with the voltage across it: 1.9 A up to 7.5 V, 0.7 A at 14 V, 0.4 A at 19 V, the sheet's figure 20 at 125 C
Assumed: pack 60 mohm, lead with fuse 15 mohm and 1 uH. Ceramic capacitors at 80 % of their value.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
KICAD = HERE.parent / "kicad"
sys.path.insert(0, str(HERE.parents[1] / "gen"))
from check_juicer_netlist import parse_netlist  # noqa: E402

VTH = 0.0  # shift of the threshold; the sheet allows +-0.5 V

MODELS = """
.param vth=0
.subckt SQM D G S
M1 D G S MSQ
.model MSQ VDMOS pchan (vto={-2.55-vth} kp=110 rd=1.7m rs=0.5m rg=2.5 cgs=9.9n cgdmax=8n cgdmin=0.9n a=0.35 is=1e-11 n=1 rb=2m cjo=1n)
.ends
.subckt LTC4414 VIN SENSE GATE
Bm m 0 V=max(V(VIN),V(SENSE))
Rm m 0 1g
Bku ku 0 V=0.5*(1+tanh((V(m)-2.8)/0.05))
Brev rev 0 V=0.5*(1+tanh((V(SENSE)-V(VIN)-0.02)/1m))
Bfe fe 0 V=max(-0.05,min(1,(V(VIN)-V(SENSE)-0.02)/3m))
Bks ks 0 V=0.5*(1+tanh((V(GATE)-max(V(m)-8.5,0)-0.05)/0.05))
Bkp kp 0 V=0.5*(1+tanh((V(m)-V(GATE)-0.35)/0.05))
Bg GATE 0 I=V(ku)*((1-V(rev))*190u*V(fe)*(V(fe)>0 ? V(ks) : V(kp)) - V(rev)*8m*V(kp))
Rg GATE 0 1g
Iq VIN 0 20u
.ends
.subckt LDO IN OUT FB params: vref=1.21 ilim=2 rdrop=0.2 vmin=1.9 body=0 fold=1
Bp IN OUT I=0.5*(1+tanh((V(IN)-{vmin})/0.05))*max(0,min(min({fold>0 ? 1 : 0}*pwl(V(IN)-V(OUT),0,1.9,7.5,1.9,10,1.4,12,0.9,14,0.7,16,0.55,19,0.38,40,0.2)+{fold>0 ? 0 : ilim},(V(IN)-V(OUT))/{rdrop}),200*({vref}-V(FB))))
Rb IN x {body>0 ? 1m : 1g}
Db OUT x DBODY
.ends
.model DBODY D(is=1e-12 rs=0.5)
.model BAT54 D(is=2e-7 n=1.1 rs=4 bv=30 ibv=10u cjo=8p)
.model MMSZ D(is=1e-12 rs=2 bv=12 ibv=100u)
.model SMCJ D(is=1e-9 rs=10m bv=23 ibv=1m)
.model SW1 SW(vt=0.5 vh=0.1 ron=3.5 roff=1g)
.model PULL SW(vt=0.5 vh=0.1 ron=1m roff=100meg)
"""
C_ESR = {"C_2200u_35V": (2200e-6, 13e-3), "C_470u_35V": (470e-6, 28e-3)}


def number(v):
    m = re.match(r"([\d.]+)([kun]?)", v)
    return float(m[1]) * {"k": 1e3, "u": 1e-6, "n": 1e-9, "": 1}[m[2]]


def netlist():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "fast.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", f, KICAD / "fast.kicad_sch"], check=True, capture_output=True)
        n = parse_netlist(f)
    parts = {}
    for (ref, pin), net in n.pin_nets().items():
        if "unconnected" not in net and re.match(r"[A-Z]+[12]\d\d$|C\d\d\d$", ref):   # sheets 1 and 2, and the capacitors of the others
            parts.setdefault(ref, [n._lib[ref].split(":")[1], n.value_of(ref), {}])[2][pin] = re.sub(r"\W", "", net).lower() if net != "GND" else "0"
    # of the other sheets only those between a supply and ground
    return {r: x for r, x in parts.items() if re.match(r"[A-Z]+[12]\d\d$", r) or set(x[2].values()) - {"0"} <= {"vmot", "9v", "5v", "5v_ports", "3v3_fpga", "3v3_mcu"}}


def circuit(parts, scale={}):
    """Every part of the drawing as a line for ngspice. A part without a rule stops the run."""
    out = []
    for ref, (kind, value, p) in sorted(parts.items()):
        k = scale.get(ref, 1)
        if ref[0] == "R":
            out.append(f"{ref} {p['1']} {p['2']} {number(value) * k}")
        elif kind in C_ESR:
            c, r = C_ESR[kind]
            out += [f"{ref} {p['1']} {ref}x {c * k}", f"Resr{ref} {ref}x {p['2']} {r}"]
        elif ref[0] == "C":
            out += [f"{ref} {p['1']} {ref}x {number(value) * 0.8 * k}", f"Resr{ref} {ref}x {p['2']} 5m"]
        elif kind == "SQM120P04-04L":
            out += [f"V{ref} {p['3']} {ref}s 0", f"X{ref} {p['2']} {p['1']} {ref}s SQM"]
        elif kind == "LTC4414":
            out.append(f"X{ref} {p['7']} {p['6']} {p['8']} LTC4414")
        elif kind in ("BAT54", "MMSZ5242B", "SMCJ20A"):
            a, c = (p["1"], p["3"]) if kind == "BAT54" else (p["2"], p["1"])
            out.append(f"{ref} {a} {c} {dict(BAT54='BAT54', MMSZ5242B='MMSZ', SMCJ20A='SMCJ')[kind]}")
        elif kind == "TPS7A4501":
            out.append(f"X{ref} {p['2']} {p['4']} {p['5']} LDO\nIadj{ref} {p['5']} 0 3u")
        elif kind == "TPS7A4533":
            out.append(f"X{ref} {p['2']} {p['4']} {p['5']} LDO params: vref=3.3")
        elif kind == "TPS7A4901":
            out.append(f"X{ref} {p['8']} {p['1']} {p['2']} LDO params: vref=1.188 ilim=0.309 rdrop=2.2 vmin=2.8 body=1 fold=0")
        elif kind == "INA180A2":
            out.append(f"B{ref} {p['1']} 0 V=max(0,min(V({p['5']}),50*(V({p['3']})-V({p['4']}))))")
        elif kind not in ("OSTTC022162", "TestPoint_5000"):
            raise SystemExit(f"{ref}: no model for {kind}")
    return "\n".join(out)


LOADS = {"5v": (0.037, 4), "5v_ports": (0.136, 4), "3v3_fpga": (0.045, 2.5), "3v3_mcu": (0.03, 2.5), "9v": (0.004, 4)}


def pack(p, volts, extra=""):
    """Pack behind 60 mohm, 15 mohm and 1 uH. `volts`: a number or a PWL. Pulled when V(pull_p) is 0."""
    return (f"Vp{p} b{p} 0 {volts}\nRp{p} b{p} c{p} 75m\nSp{p} c{p} l{p} on{p} 0 PULL\nLp{p} l{p} pack_{p} 1u\n"
            f"Rlp{p} l{p} pack_{p} 5\n{extra or f'Von{p} on{p} 0 1'}")


def run(parts, bench, stop, step, signals, scale={}, vth=0.0, ics="", loads=LOADS):
    deck = ["sheets 1 and 2", MODELS.replace("vth=0", f"vth={vth}", 1), circuit(parts, scale), bench]
    for i, (n, (a, v)) in enumerate(loads.items()):
        deck.append(f"Bl{i} {n} 0 I={a}*max(0,min(1,V({n})/{v}))")
    deck.append("Rrun runx 0 1k")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d)
        deck += [ics, ".options reltol=2e-3 abstol=1e-9 vntol=1e-5 method=gear gmin=1e-11", ".control", f"tran {step} {stop} 0 {step} uic", "set wr_singlescale",
                 f"wrdata {f}/out.data {' '.join(signals)}", ".endc", ".end"]
        (f / "x.cir").write_text("\n".join(deck))
        r = subprocess.run(["ngspice", "-b", f / "x.cir"], capture_output=True, text=True, timeout=300)
        if not (f / "out.data").exists():
            raise SystemExit("ngspice: " + (r.stdout + r.stderr)[-1800:])
        a = np.loadtxt(f / "out.data")
    if a[-1, 0] < 0.98 * stop:
        raise SystemExit(f"ngspice stopped at {a[-1, 0]:.4g} s of {stop}")
    return a[:, 0], dict(zip(signals, a[:, 1:].T))


PUSH_J = 1.8e-4  # kg m2, more than three times the specification's largest inertia
ZTH = [(0.20, 0.8e-3), (0.20, 4e-3), (0.30, 0.1), (1.4, 1.0)]  # K/W, s: page 6 (case), page 5 (board) of 67047


def warming(t, p):
    """Largest rise of the junction in K for the power p(t)."""
    total = np.zeros_like(t)
    for r, tau in ZTH:
        x = np.zeros_like(t)
        for i in range(1, len(t)):
            h = t[i] - t[i - 1]
            k = np.exp(-h / tau)
            x[i] = x[i - 1] * k + r * (p[i] + p[i - 1]) / 2 * (1 - k)
        total += x
    return total.max()


def when(t, x, level, up=True, after=0.0):
    hit = np.nonzero((t >= after) & ((x >= level) if up else (x <= level)))[0]
    return t[hit[0]] if len(hit) else float("nan")


RESULTS = []


def check(name, value, limit, ok, unit=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {value:.3g} {unit} ({limit})", flush=True)


BUTTON = "Sb pwr_btn 0 btn 0 SW1\nVb btn 0 {}"
PERM = "Ss sw_gate 0 perm 0 SW1\nVs perm 0 {}"
QMAIN = ["V(vpacks)", "V(vbus)", "I(VQ103)", "V(gate_main)"]


def power(s, a, b, i):
    return np.maximum(0, (s[a] - s[b]) * s[i])


def case_on(parts, scale={}, corners=((16.8, 0), (16.8, -.5), (16.8, .5), (10.5, .5)), what=""):
    print("Main switch on, into the empty 2200 uF" + what)
    for v, vth in corners:
        t, s = run(parts, pack("a", v) + "\n" + BUTTON.format("PWL(0 0 10m 0 10.01m 1)") + "\n" + PERM.format("0"), .4, "50u",
                   QMAIN + ["V(5v)", "V(3v3_mcu)", "V(9v)", "V(gate_sw)", "V(vmot)"], scale, vth)
        p = power(s, "V(vpacks)", "V(vbus)", "I(VQ103)")
        up = when(t, s["V(vbus)"], .95 * v) - .01
        i, dt = s["I(VQ103)"].max(), warming(t, p)
        slope = (when(t, s["V(3v3_mcu)"], 3) - when(t, s["V(3v3_mcu)"], .3)) / 2.7 * 1e6
        check(f"{v} V, threshold {vth:+.1f} V: largest current", i, "at most 8 A, the pack's rating", i < 8, "A")
        check("   junction warms by", dt, f"at most 40 K; {np.trapezoid(p, t):.2f} J, peak {p.max():.0f} W; full after {up * 1e3:.0f} ms", dt < 40, "K")
        check("   3.3 V rises in", slope, "at least 30 us per volt, FRAM", slope > 30, "us/V")
        check("   motor rail without permission", s["V(vmot)"].max(), "below 1 V", s["V(vmot)"].max() < 1, "V")


def case_off(parts, scale={}, corners=((16.8, 0), (16.8, -.5), (16.8, .5)), what=""):
    print("Main switch off under 8 A, the load goes on" + what)
    for v, vth in corners:
        t, s = run(parts, pack("a", v + .6) + "\n" + BUTTON.format("PWL(0 1 .15 1 .15001 0)") + "\n" + PERM.format("PWL(0 0 50m 0 50.01m 1)")
                   + "\nBload vmot 0 I=(time>0.08)*8*max(0,min(1,V(vmot)/2))", .25, "20u", QMAIN + ["V(vmot)"], scale, vth)
        p = power(s, "V(vpacks)", "V(vbus)", "I(VQ103)") * (t > .15)
        off = max(t[(s["I(VQ103)"] > .08) & (t > .15)]) - .15
        dt = warming(t, p)
        check(f"{v} V, threshold {vth:+.1f} V: off after", off * 1e3, "at most 50 ms", off < .05, "ms")
        check("   junction warms by", dt, f"at most 40 K; {np.trapezoid(p, t):.2f} J, peak {p.max():.0f} W", dt < 40, "K")


def slope(parts, gate):
    """The two capacitors in series that set the slope of a switch."""
    mid = "slope" + gate[4:]
    return [r for r, (k, v, p) in sorted(parts.items()) if r[0] == "C" and mid in p.values()]


def case_worst(parts, scale={}):
    """Slope capacitors 20 % low on top of the 20 % all have, electrolytics 20 % high, threshold 1 V low: lowest of the sheet, and hot."""
    big = {r: 1.2 for r, (k, v, p) in parts.items() if k in C_ESR}
    small = {r: .8 for g in ("gate_main", "gate_sw") for r in slope(parts, g)}
    hot, what = ((16.8, -1.0),), "; worst corner"
    case_on(parts, scale | big | small, hot, what)
    case_rail(parts, scale | big | small, hot, what)
    large = {r: 1.375 for g in ("gate_main", "gate_sw") for r in slope(parts, g)} | {r: 1.375 for r, (k, v, p) in parts.items() if v == "1u" and "gate_main" in p.values()}
    case_off(parts, scale | large, hot, "; worst corner, capacitors at the gate 10 % high instead")


def case_shortcap(parts, scale={}):
    """One of the two slope capacitors fails short: nothing may change but the slope. And what it was with a single one."""
    for gate, case in (("gate_main", case_on), ("gate_sw", case_rail)):
        for ref in slope(parts, gate):
            k, v, p = parts[ref]
            case(parts | {"R298": ["R0805_10k", "0.01", p]}, scale, ((16.8, 0), (16.8, -.5), (10.5, .5)), f"; {ref} shorted")
        bench = (pack("a", 14.4) + "\n" + BUTTON.format("PWL(0 1 .1 1 .10001 0)" if gate == "gate_main" else "1") + "\n" + PERM.format("1" if gate == "gate_main" else "PWL(0 1 .1 1 .10001 0)")
                 + "\nBload vmot 0 I=(time>0.05)*3*max(0,min(1,V(vmot)/2))")
        for ref in slope(parts, gate):
            t, s = run(parts | {"R298": ["R0805_10k", "0.01", parts[ref][2]]}, bench, .4, "50u", ["V(vmot)"], scale)
            check(f"{ref} shorted: rail after 'off', 3 A drawn", s["V(vmot)"][-1], "below 1 V, the switch is off", s["V(vmot)"][-1] < 1, "V")


def case_rail(parts, scale={}, corners=((16.8, 0), (16.8, -.5), (10.5, .5)), what=""):
    print("Motor rail after the permission, and the supply switch off under 8 A" + what)
    for v, vth in corners:
        t, s = run(parts, pack("a", v + .6) + "\n" + BUTTON.format("1") + "\n" + PERM.format("PWL(0 0 .1 0 .10001 1 .14 1 .14001 0)")
                   + "\nBload vmot 0 I=(time>0.12)*8*max(0,min(1,V(vmot)/2))", .2, "20u",
                   ["V(vbus)", "V(vmot_sw)", "V(vmot)", "I(VQ104)", "V(gate_sw)", "V(3v3_mcu)"], scale, vth)
        bus = s["V(vbus)"][t < .1][-1]
        up = when(t, s["V(vmot)"], .95 * bus, after=.1) - .1
        p = power(s, "V(vbus)", "V(vmot_sw)", "I(VQ104)")
        on, off = p * (t < .12), p * (t > .14)
        ron = np.interp(.11, t, s["V(vbus)"] - s["V(gate_sw)"])
        check(f"{v} V, threshold {vth:+.1f} V: rail at 95 % after", up * 1e3, "within 10 ms", up < .01, "ms")
        check("   largest current", s["I(VQ104)"][t < .119].max(), "at most 8 A", s["I(VQ104)"][t < .119].max() < 8, "A")
        check("   gate 10 ms after the permission", ron, "above 4.5 V, where the sheet gives the resistance", ron > 4.5, "V")
        check("   junction warms by, on / off", max(warming(t, on), warming(t, off)), f"at most 40 K; {np.trapezoid(on, t):.2f} / {np.trapezoid(off, t):.2f} J",
              max(warming(t, on), warming(t, off)) < 40, "K")


# 470 uF: +20 % when new and +25 % over its life [V: ZLH], +5 % when warm [A]; the four ceramics on sheets 3a and 3b, 6.4 uF, are 1.4 % more
FALL_C = 1.2 * 1.25 * 1.05 * 1.014


def case_fall(parts, scale={}, only=None):
    print("Rail fall, supply switch opened at 0.1 s, time from full to half")
    c = next(r for r, (k, *_ ) in parts.items() if k == "C_470u_35V")
    bleed = next((r for r, (k, v, p) in parts.items() if r[0] == "R" and set(p.values()) == {"vmot", "0"}), None)
    for name, v, tol, leak, lo, hi in (("healthy", 16.8, 1, "0", 118, 600), ("healthy, capacitor -20 %", 16.8, .8, "0", 118, 600),
                                       ("healthy, capacitor +20 %, bleeder +1 %", 16.8, 1.2, "0", 118, 600), ("healthy, 10.5 V", 10.5, 1, "0", 118, 600),
                                       ("healthy, every error at once: bleeder +2 %", 16.8, FALL_C, "0", 118, 600),
                                       ("leak 0.1 A, capacitor +20 %", 14.4, 1.2, "0.1", 0, 60), ("leak 0.1 A, capacitor +20 %", 16.8, 1.2, "0.1", 0, 60)):
        if only and name != only:
            continue
        t, s = run(parts, pack("a", v) + "\n" + BUTTON.format("1") + "\n" + PERM.format("PWL(0 1 .1 1 .10001 0)")
                   + f"\nBleak vmot 0 I={leak}*max(0,min(1,V(vmot)/0.5))", .8, "100u", ["V(vmot)"], scale | {c: tol * scale.get(c, 1), bleed: (1.02 if "every" in name else 1.01 if "bleeder" in name else 1) * scale.get(bleed, 1)})
        full = np.interp(.1, t, s["V(vmot)"])
        half = (when(t, s["V(vmot)"], full / 2, False, .1) - .1) * 1e3
        half = half * 1.042 + 1 if "every" in name else half   # converter 1.6 % at the half point = 2.4 % of the time, the chip's internal clock 1.75 %; read every ms
        check(f"{name}, {v} V", half, f"{lo}-{hi} ms", lo <= half <= hi, "ms")


CUT = 10  # A, as the filtered reading IMOT shows them, in the first 10 ms after the permission; healthy filling reads at most 5
CUT_LAG = .1e-3  # s from there to "permission off": the converter's own limit, sampled every 0.1 ms, and its interrupt


def case_railshort(parts, scale={}, lag=CUT_LAG, only=None):
    """The motor rail shorted to ground (its clamp or a capacitor) and the supply switch closes into it, full pack. Case of the transistor at 25 and 65 C."""
    print("Motor rail shorted, supply switch closed into it at 0.1 s")
    imot = next(r for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {"imot", "0"})

    def go(short, vth, two, off, stop):
        packs = pack("a", 16.8) + "\n" + (pack("b", 16.8) + "\n" if two else "")
        t, s = run(parts, packs + BUTTON.format("1") + "\n" + PERM.format(f"PWL(0 0 .1 0 .10001 1 {off:.7f} 1 {off + 1e-6:.7f} 0)") + (f"\nRshort vmot 0 {short}" if short else ""),
                   stop, "2u" if stop < .11 else "10u", ["V(vbus)", "V(vmot_sw)", "I(VQ104)", "I(VQ103)", "I(VQ101)", "V(vpacks)", "V(imot)"], scale | {imot: 1.375 * scale.get(imot, 1)}, vth)
        k = t > .0995
        return t[k] - .1, {n: x[k] for n, x in s.items()}, s["V(imot)"][k] / (12 / 22) / .25

    t, s, reads = go(None, -1, False, .2, .108)
    check("no short, threshold 1 V low: the reading while the rail fills", reads.max(), f"below 8 A, well under the cut at {CUT} A", reads.max() < 8, "A")
    for name, short, vth, two in (("10 mohm", "10m", 0, False), ("1 mohm, threshold 1 V low", "1m", -1, False), ("1 mohm, both packs", "1m", 0, True), ("0.2 ohm", "0.2", 0, False)):
        if only and name != only:
            continue
        t, s, reads = go(short, vth, two, .2, .108)
        hit = t[np.argmax(reads > CUT)]
        t, s, _ = go(short, vth, two, .1 + hit + lag, .108)
        p = power(s, "V(vbus)", "V(vmot_sw)", "I(VQ104)")
        dt = warming(t, p)
        check(f"{name}, permission off {lag * 1e3:.1f} ms after the reading passes {CUT} A ({hit * 1e3:.2f} ms): junction warms by", dt,
              f"at most 110 K, 175 C from a case of 65 C; {s['I(VQ104)'].max():.0f} A, {p.max():.0f} W", dt < 110, "K")
        if only:
            continue
        t, s, _ = go(short, vth, two, .16, .17)
        p = power(s, "V(vbus)", "V(vmot_sw)", "I(VQ104)")
        i2 = np.concatenate([[0], np.cumsum(s["I(VQ101)"][1:] ** 2 * np.diff(t))])
        blown = [f"{t[np.argmax(i2 > x)] * 1e3:.0f} ms" if i2[-1] > x else "not in 60 ms" for x in (115, 360)]
        first = t < (t[np.argmax(i2 > 115)] if i2[-1] > 115 else .06)
        print(f"  note without the cut, only after 60 ms or by the fuse: {s['I(VQ104)'].max():.0f} A, {p.max():.0f} W, junction +{warming(t[first], p[first]):.0f} K; "
              f"10 A fuse melts at {blown[0]} (115 A2s, typical) to {blown[1]} (360 A2s, slowest of the sheet); main switch +{warming(t, power(s, 'V(vpacks)', 'V(vbus)', 'I(VQ103)')):.0f} K")


def case_softshort(parts, scale={}, ohms=(.3, 1, 3), start=True):
    """A soft short on the motor rail that the test after 50 ms passes. What confirms the current: how fast the rail falls once the permission is off, "run" off."""
    print("Soft short on the motor rail; permission from 0.10 to 0.17 s, cut switched off")
    rail = {r: 1.575 for r, (k, v, p) in parts.items() if k == "C_470u_35V"}
    sense = {r: 1.375 for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {"vmot_sense", "0"}}
    imot = next(r for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {"imot", "0"})
    names = ["V(vbus)", "V(vmot)", "I(VQ104)", "V(vmot_sense)", "V(imot)", "V(pack_a)"]
    for what, v, r, two in (("full pack", 16.8, "75m", False), ("two stiff full packs", 16.8, "40m", True), ("weak pack", 10.5, "165m", False)):
        for x in ohms:
            packs = (pack("a", v) + "\n" + (pack("b", v) + "\n" if two else "")).replace("75m", r)
            t, s = run(parts, packs + BUTTON.format("1") + "\n" + PERM.format("PWL(0 0 .1 0 .10001 1 .17 1 .17001 0)") + f"\nRshort vmot 0 {x}", .25, "20u", names, scale | rail | sense)
            k = (t > .15) & (t < .169)
            i = s["I(VQ104)"][k].mean()
            y = s["V(vmot_sense)"]
            half = (when(t, y, np.interp(.1699, t, y) / 2, False, .17) - .17) * 1e3
            check(f"{what}, {x} ohm: {i:.1f} A, reading {s['V(imot)'][k].mean() / (12 / 22) / .25:.1f}; rail {s['V(vbus)'][k].mean() - s['V(vmot)'][k].mean():.2f} V below the 2200 uF; pack "
                  f"{v - s['V(pack_a)'][k].mean():.2f} V lower; the short {i * i * x:.0f} W. To half after", half, "below 10 ms; a healthy rail takes 195 at least", half < 10, "ms")
    if not start:
        return
    big = {r: 1.2 for r, (k, v, p) in parts.items() if k in C_ESR} | {r: .8 for r in slope(parts, "gate_sw")}
    open_ = lambda a, b: f"Vona ona 0 PWL(0 1 {a} 1 {a + 1e-7:.7f} 0 {b:.7f} 0 {b + 1e-7:.7f} 1)"  # noqa: E731
    for what, packs, vth, sc in (("both packs, worst corner", pack("a", 16.8) + "\n" + pack("b", 16.8), -1, big),
                                 ("plate contact open for 2 ms at the permission, worst corner", pack("a", 16.8, open_(.3, .302)), -1, big),
                                 ("full pack snapped on beside an empty one after 2 ms", pack("a", 10.5) + "\n" + pack("b", 16.8, "Vonb onb 0 PWL(0 0 .302 0 .3020001 1)"), 0, {})):
        t, s = run(parts, packs.replace("75m", "40m") + "\n" + BUTTON.format("1") + "\n" + PERM.format("PWL(0 0 .3 0 .30001 1)"), .32, "5u", names,
                   scale | sc | {imot: .9 * scale.get(imot, 1)}, vth)
        k = (t > .3) & (t < .31)
        reads = s["V(imot)"][k].max() / (12 / 22) / .25
        check(f"healthy start, {what}: largest reading", reads, f"below 8 A, the cut is at {CUT}; true {s['I(VQ104)'][k].max():.1f} A", reads < 8, "A")


PULSE, GROW, PULSES, PAUSE = .25e-3, 1.12, 25, .02   # s of the first permission, growth from one to the next, how many lengths at most (3.8 ms), s of pause
DIP, RAIL, LEFT, ROW = .15, 1.0, .3, 4   # V: the 2200 uF sags by this; the rail reaches this; it must be below this 10 ms later, or the sag doesn't count; so often in a row at one length
SOON = 2e-3              # s after the permission ends: a short's sag has its lowest reading by then, that of an open contact goes on
CALM, SKIPS = .05, 20    # V: a fall of the 2200 uF in the pause puts the permission off; how often in all, sags that come late included, then `supply`


def feel(parts, scale, volts, packs, short, vth, dip=DIP, first=PULSE, calm=CALM, soon=SOON, row=ROW, left=LEFT, skips=SKIPS, open_=()):
    """Short permissions that grow, without the current reading. `open_`: spans in s in which the plate contact is open.
    Returns the verdict, its pulse (s), the sag, the rail's top reading, what the transistor warmed by, and how many permissions were put off or not counted."""
    vb, vm = ({r: 1.375 for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {n, "0"}} for n in ("vbus_sense", "vmot_sense"))
    side = {("0" if "0" in p.values() else "top"): number(v) for r, (k, v, p) in parts.items() if r[0] == "R" and "vbus_sense" in p.values()}
    ohm, two = PACKS[packs]
    loose = " ".join(f"{a:.6f} 1 {a + 1e-6:.6f} 0 {b:.6f} 0 {b + 1e-6:.6f} 1" for a, b in open_)
    source = (pack("a", volts, f"Vona ona 0 PWL(0 1 {loose})" if open_ else "") + "\n" + (pack("b", volts) + "\n" if two else "")).replace("75m", ohm)
    said, upto = {}, 6 if open_ else 18   # slot -> "off" (looked only), "late" or "hit" (the next one has the same length). Known one after the other; the circuit is run anew each time
    while True:
        pwl, at, w, slots, sizes = "0 0", .12, first, [], 1
        while len(slots) < upto and sizes <= PULSES:
            slots.append((at, w))
            if said.get(len(slots) - 1) != "off":
                pwl += f" {at:.7f} 0 {at + 1e-6:.7f} 1 {at + w:.7f} 1 {at + w + 1e-6:.7f} 0"
            at += w + PAUSE
            if len(slots) - 1 not in said:
                w, sizes = w * GROW, sizes + 1
        t, s = run(parts, source + "\n" + BUTTON.format("1") + "\n" + PERM.format(f"PWL({pwl})") + (f"\nRshort vmot 0 {short}" if short else ""), at, "20u",
                   ["V(vbus)", "V(vmot_sw)", "I(VQ104)", "V(vmot_sense)", "V(vbus_sense)"], vb | vm | scale, vth)
        p, rail, bus = power(s, "V(vbus)", "V(vmot_sw)", "I(VQ104)"), s["V(vmot_sense)"] * 11, s["V(vbus_sense)"] * (1 + side["top"] / side["0"])

        def fall(a, b):
            """The lowest mean of three readings, one each 0.1 ms, from a to b, below the mean of the three before a; and when."""
            m = np.convolve(np.interp(np.arange(a - 3e-4, b, 1e-4), t, bus), [1 / 3] * 3, "valid")
            return m[0] - m[1:].min(), a + 1e-4 * np.argmin(m[1:])

        verdict, hits, sag, top = None, 0, 0, 0
        if len(slots) > PULSES + ROW + SKIPS:   # more than the rule can need
            verdict = "endless"
            break
        for n, (a, w) in enumerate(slots):
            if sum(x != "hit" for k, x in said.items() if k <= n) >= skips:
                verdict = "supply"
                break
            if said.get(n) == "off":
                continue
            sag, when_ = fall(a, a + w + 4e-3)
            top, late = rail[(t >= a) & (t <= a + w + 4e-3)].max(), np.interp(a + w + 14e-3, t, rail)
            now = None
            if fall(a - PAUSE + 5e-3, a)[0] > calm:
                now = "off"
            elif top >= RAIL and late > top / 2:
                verdict = "healthy"
                break
            elif top >= RAIL or sag >= dip and late < left:
                now = "hit" if top >= RAIL or when_ <= a + w + soon else "late"
            if now != said.get(n):
                said = {k: x for k, x in said.items() if k < n} | ({} if now is None else {n + i: now for i in range(max(1, row - hits) if now == "hit" else 1)})   # a hit is taken to go on; checked in the next run
                upto = max(upto, n + 6)
                break
            hits = hits + 1 if now == "hit" else hits if now == "late" else 0
            if hits == row:
                verdict = "short"
                break
        else:
            if sizes > PULSES:
                verdict = "nothing found"
            upto += 8
        if verdict:
            break
    k = (t > .1195) & (t < a + w + 5e-3)
    return verdict, w, sag, top, warming(t[k], p[k]), sum(x != "hit" for x in said.values())


PACKS = {"two stiff packs": ("40m", True), "weak pack": ("165m", False), "pack of 0.6 ohm": ("0.6", False), "one pack": ("75m", False)}   # ohm with the lead [A], two of them?


def case_feel(parts, scale={}, volts=(10.5, 12, 13.5, 15, 16.8), shorts=(None, .001, .01, .05, .3, 1, 3), only=None, **how):
    """`current` is run anyway and the current reading is always high: is the rail shorted or healthy? Told by two other readings, before Q104 gets hot."""
    print("Growing permissions, without the current reading")
    big, small = "C_2200u_35V", "C_470u_35V"
    caps = lambda a, b: {r: a if k == big else b for r, (k, v, p) in parts.items() if k in C_ESR}  # noqa: E731
    slow, fast = dict.fromkeys(slope(parts, "gate_sw"), 1.375), dict.fromkeys(slope(parts, "gate_sw"), .8)
    corner = {"slow": (.5, caps(1.2, 1.2) | slow), "slow, 2200 uF at 80 %": (.5, caps(.8, 1.2) | slow), "fast": (-1, fast)}
    worst = {}
    for short in shorts:
        for v in volts:
            for packs in list(PACKS)[:3]:
                for name, (vth, sc) in corner.items():
                    if only and (name, packs) != only or not only and v in (12, 15) and (packs == "pack of 0.6 ohm" or "80" in name or short not in (None, .001)):
                        continue
                    verdict, w, sag, top, dt, off = feel(parts, sc | scale, v, packs, short, vth, **how)
                    ok = verdict == ("short" if short else "healthy") and dt < 110
                    row = (not ok, dt, f"{v} V, {packs}, {name} switch: '{verdict}' after a pulse of {w * 1e3:.2f} ms, sag {sag:.2f} V, rail {top:.2f} V" + (f", {off} put off" if off else ""))
                    worst[short] = max(worst.get(short, row), row)
                    if not short:
                        worst["sag"] = max(worst.get("sag", (0, "")), (sag, f"{v} V, {packs}, {name} switch"))
                    worst["long"] = max(worst.get("long", 0), w)
        bad, dt, text = worst[short]
        check(f"{'short of %g ohm' % short if short else 'healthy'}: junction warms by at most", dt, f"below 110 K, and the right verdict every time; {text}", not bad, "K")
    if None in shorts:
        check("healthy: largest sag of the 2200 uF until the rail is there", worst["sag"][0], f"below the {DIP} V that mean a short; {worst['sag'][1]}", worst["sag"][0] < DIP * .8, "V")
    print(f"  note longest pulse needed: {worst['long'] * 1e3:.2f} ms")


def case_loose(parts, scale={}, only=None, **how):
    """The same with the only pack's plate contact opening: a healthy pump must never be called short."""
    print("Growing permissions, healthy pump, the only pack's contact opens again and again")
    caps = lambda k: .8 if k == "C_2200u_35V" else 1.2  # noqa: E731
    sc = {r: caps(k) for r, (k, v, p) in parts.items() if k in C_ESR} | dict.fromkeys(slope(parts, "gate_sw"), 1.375)
    slots, w = [.12], PULSE
    for _ in range(24):
        slots.append(slots[-1] + w + PAUSE)
        w *= GROW

    def chatter(seed):
        """1 to 6 ms open, 5 to 35 ms closed, for good."""
        g, at, out = np.random.default_rng(seed), .1, []
        while at < 1.6:
            at += g.uniform(.005, .035)
            out.append((at, at + g.uniform(.001, .006)))
            at = out[-1][1]
        return out

    calm, rest = ("healthy",), ("healthy", "supply", "nothing found")
    cases = [(f"4 ms at each of the first 8 slots, from {d:+g} ms", [(a + d / 1e3, a + d / 1e3 + 4e-3) for a in slots[:8]], v, None, calm) for d in (-6, -2, -1, 0, 1, 2) for v in ((16.8, 10.5) if d == 0 else (16.8,))]
    cases += [(f"{x} ms from the permission on, first 8 slots", [(a, a + x / 1e3) for a in slots[:8]], 16.8, None, calm) for x in (1, 2, 3, 10)]
    cases += [("1.8 ms from the permission on, first 2 slots", [(a, a + 1.8e-3) for a in slots[:2]], 16.8, None, calm)]
    cases += [("4 ms of every 10, for good", [(.1 + n * .01, .104 + n * .01) for n in range(150)], 16.8, None, ("supply",))]
    cases += [(f"at random, for good, no. {n}", chatter(n), v, None, rest) for n in range(1, 7) for v in (16.8,)]
    cases += [(f"at random, for good, no. {n}, rail shorted by {x} ohm", chatter(n), 16.8, x, ("short", "supply", "nothing found")) for n, x in ((1, .001), (2, .3), (3, 3))]
    for name, open_, v, short, want in cases:
        if only and name != only:
            continue
        verdict, w, sag, top, dt, off = feel(parts, sc | scale, v, "one pack", short, .5, open_=open_, **how)
        check(f"{name}, {v} V: '{verdict}', permissions put off or not counted", off, f"{' or '.join(want)}; at a pulse of {w * 1e3:.2f} ms, sag {sag:.2f} V, rail {top:.2f} V, +{dt:.0f} K", verdict in want and dt < 110)


DOSE = 25          # W out of the motor rail while a dose turns [A]; measure it
LOOK, FLOOR, ABOVE = .25, .05, 1.2   # s between two readings; V; the sag that counts: this many times the usual sag in a dose, at least FLOOR
FOLLOW = 1e-3, 10e-3     # V/s the reference follows down and up
NOISE, WANDER, RUNDOWN = .015, .05, 1e-4   # [A] V rms of one reading (mean over 20 ms); V amplitude of a slow drift, period 1 h; V/s of the pack
GRID = .0625       # s; one dose in a run. A reading needs 40 ms of rest and 20 ms to read: one such step


def plan(*spans):
    """[(turns, s), ...] as a list of steps, for one period."""
    return np.concatenate([np.full(max(1, round(s / GRID)), on, bool) for on, s in spans])


DOSES = [(1, GRID), (0, 3 * GRID)]
SINGLE = {"rare doses": plan((1, GRID), (0, 25)), "240 a minute": plan(*DOSES), "5 minutes of them, 5 of rest": plan(*DOSES * 1200, (0, 300))}
# name -> (one period, s from the start of the first movement to the end of the last). Rewards at the minute limit, about 19 s of turning a minute
RUNS = {"rewards of 1.5 s, spread out": (plan((1, 1.5), (0, 3.5)), 1.5),
        "rewards of 1.5 s, 0.3 s apart": (plan(*[(1, 1.5), (0, .3)] * 12, (0, 38)), 21.3),
        "rewards of 4 s, spread out": (plan((1, 4), (0, 11)), 4),
        "rewards of 4 s, 0.3 s apart": (plan(*[(1, 4), (0, .3)] * 4, (0, 43)), 16.9),
        "PRIME of 16 s": (plan((1, 16), (0, 44)), 16),
        "PRIME, 3.5 s dark, PURGE": (plan((1, 16), (0, 3.5), (1, 16), (0, 60)), 35.5)}


ROOM, PATIENCE = .09, 60   # s without a movement and without a waiting dose that are enough for a test once it has waited PATIENCE s for a pause of 10 s
FIRST, NEXT, REST16, STILL = .084, .062, .05, .045   # s: a dose from standstill, one more in a run, the rest after 16; so long without a step counts as standstill
PACE = .0708               # s between the pulses of a reward, chair rig


def dose(q, free, n):
    """The next dose, asked for at q, when the last one ended at `free` as the n-th since standstill: (start, end, count)."""
    begin = max(q, free + (REST16 if n == 16 else 0))
    n = 0 if begin - free >= STILL else n
    return begin, n + 1, begin + (NEXT if n and begin - free < 1e-9 else FIRST)


def movements(requests):
    """The motor's movements [(start, end)] for request times in s; and the pauses with nothing waiting [(start, next request)]."""
    turns, pauses, free, n = [], [], -9.0, 0
    for q in requests:
        if q > free + 1e-9:
            pauses.append((max(free, 0), q))
        begin, n, free = dose(q, free, n)
        turns.append((begin, free))
    return turns, pauses


def row(n, start=0, pace=PACE):
    return [start + i * pace for i in range(n)]


# one period in s, its requests. None of them has a pause of 10 s; all stay below the minute limit of 275
BUSY = {"single doses, 240 a minute": (60, row(240, pace=.25)),
        "single doses at the minute limit, one every 0.22 s": (60, row(274, pace=60 / 274)),
        "rewards of 21 doses every 5 s": (60, [q for k in range(12) for q in row(21, 5 * k)]),
        "rewards of 57 doses, 9 s apart": (13, row(57)),
        "255 doses in a row, then one every 8 s": (60, row(255) + [25 + 8 * k for k in range(5)]),
        "the queue always full: 265 doses in a row, then one every 8 s": (60, row(265, pace=.055) + [24 + 8 * k for k in range(5)])}


def busy_plan(name):
    """(turning, free for a test) in steps for one period."""
    period, req = BUSY[name]
    turns, pauses = movements([q + k * period for k in range(3) for q in req])
    n = round(period / GRID)
    grid = np.arange(n) * GRID + period
    turning = np.zeros(n, bool)
    for a, b in turns:
        turning |= (grid < b - 1e-9) & (grid + GRID > a + 1e-9)
    ok = np.zeros(n, bool)
    for a, b in pauses:
        ok |= (grid + GRID >= a + ROOM) & (grid < b)
    return turning, ok


RUNS |= {name: (busy_plan(name)[0], long) for name, long in (("single doses at the minute limit, one every 0.22 s", 0), ("255 doses in a row, then one every 8 s", 18.1), ("the queue always full: 265 doses in a row, then one every 8 s", 17.3))}


def session(name, hours=2, patience=PATIENCE, waiting=True, first=600.0):
    """A healthy pump in a session without pauses, dose by dose: the regular tests. `waiting`: the queue is looked at. Returns s of dark, requests refused and rewards cut, each per hour, and the longest wait of a test that is due."""
    period, req = BUSY[name]
    all_, stop = [q + k * period for k in range(int(hours * 3600 / period)) for q in req], hours * 3600
    # a request belongs to the same reward as the one before if it comes within 0.1 s of it
    due, free, n, dark, refused, cut, longest, i = first, -9.0, 0, 0, 0, 0, 0, 0
    while i < len(all_):
        q = all_[i]
        open_ = q > free + 1e-9                          # the motor stands and nothing waits until q
        at = None
        if due <= stop:
            if open_ and q - max(free, due) > 0 and max(free + 10, due) <= q:
                at = max(free + 10, due)
            elif open_ and max(free + ROOM, due + patience) <= q:
                at = max(free + ROOM, due + patience)
            elif not waiting and n == 16 and free >= due + patience:
                at = free + STILL                        # the rest after 16 doses, whatever waits
        if at is not None:
            longest, dark = max(longest, at - due), dark + 5
            running = i > 0 and q - all_[i - 1] < .1     # the next pulse belongs to a reward that has begun
            cut += running
            while i < len(all_) and all_[i] < at + 5:
                refused += 1
                i += 1
            free, n, due = at + 5, 0, at + 600
            continue
        _, n, free = dose(q, free, n)
        i += 1
    return dark / hours, refused / hours, cut / hours, longest


def watch(sag, dip, ohm, volts, turns, short=None, hours=1, n=200, seed=1, median=32, floor=FLOOR, step=None, know=True, inrun=False, naive=False, noise=NOISE,
          events=(), forced=None, after=300, loss=None, early=False, droop=1, patience=PATIENCE, free=None, log=None):
    """The 2200 uF compared with itself, in time, for n sessions. Reading: mean over the last 20 ms before a movement, at least 40 ms after the last one.
    `turns`: one period of movements. `short`: begins while the motor turns if the period has runs. `step`: V by which the pack that takes over is lower; the other one is taken off.
    `know`: a pack reading that goes or comes starts the list and the reference afresh. `inrun`, a prepared option: each dose in a run is read too, and the usual sag in a dose added back; `naive` forgets to add it.
    Returns alarms per hour (with `step`: the share of sessions with one within 5 minutes), or the delays in s from the short to the alarm.
    `events`: [(s after `on`, V)], a pack reading goes or comes and the 2200 uF steps by V. `forced`: such a change also forces the test in the first pause of 10 s, at most that often
    in 10 minutes; and 10 minutes after the last test one is due anyway. `droop`: share of that recovery. `patience`: s after which a test that is due no longer waits for a pause of 10 s, but takes the next rest with nothing waiting; `free`: the steps that have one. `early`: a change during the test itself asks for another one. `loss`: (s after the short, sag then, ohm then): the short takes one pack with it.
    `after`: s looked at from `on`. `log`: gets the forced tests per session and the share of time they keep the pump dark.
    `ohm`: of the pack; it recovers from a load by 1/3 of that in 1 s and by 2/3 in 60 s [A]."""
    g, on = np.random.default_rng(seed), 120
    r = np.array([[1 / 3], [2 / 3]]) * ohm * droop
    keep, slow, drift = np.exp(-GRID / np.array([[1.0], [60.0]])), np.zeros((2, n)), g.uniform(0, 2 * np.pi, n)
    starts = np.flatnonzero(turns)
    at = round(on / GRID)
    phase = g.choice(starts, n) - at if short or step else g.integers(0, len(turns), n)   # at `on` the motor turns in every session
    if step:
        events = ((0, -step),)
    changes = {}
    for s, volt in events:
        changes.setdefault(at + round(s / GRID), []).append(volt)
    due, tests, dark_till, used = np.zeros(n, bool), np.zeros(n), np.full(n, -1.0), np.full((forced or 1, n), -1e9)
    lately, dark_s, waits = on - g.uniform(0, 600, n), np.zeros(n), np.zeros(n)
    if step and not inrun:
        phase = phase + g.integers(-8, 9, n)                                              # or it has just stopped
    last, count, ref = np.full((median, n), np.nan), np.zeros(n, int), np.full(n, np.nan)
    hold, alarms, delay, since, before = np.zeros(n), np.zeros(n), np.full(n, np.nan), np.full(n, 99.0), np.zeros(n, bool)
    limit, power_ = np.maximum(floor, ABOVE * dip * g.uniform(.9, 1.1, n)), g.uniform(.8, 1.3, n)   # [A] a run takes 0.8 to 1.3 times the usual dose's power
    rest, level = np.full(n, 99.0), np.zeros(n)
    for j in range(at + round(after / GRID) if events or short else int(hours * 3600 / GRID)):
        t = j * GRID
        dark = t < dark_till
        now_on = turns[(j + phase) % len(turns)] & ~dark
        shorted, off = short and t >= on, events and t >= on
        for volt in changes.get(j, ()):
            slow, level = slow if volt >= 0 else np.zeros((2, n)), level + volt   # the pack that takes over has rested
            due[:] = due | ~dark | early
            if know:
                count[:], ref[:], last[:] = 0, np.nan, np.nan
        if loss and j == at + round(loss[0] / GRID):
            sag, r, ohm = loss[1], r * loss[2] / ohm, loss[2]
            due[:] = True
            if know:
                count[:], ref[:], last[:] = 0, np.nan, np.nan
        if forced is not None:   # the pump has been still for 10 s: the test is made if a pack's change asks for it, or 10 minutes have passed
            by_pack = due & (used.min(0) <= t - 600) & (forced > 0)
            asked = by_pack | (t - lately >= 600)
            waits = np.where(asked, waits + GRID, 0)
            room = rest >= 2 * GRID if free is None else free[(j + phase) % len(turns)]
            go = np.flatnonzero(~dark & ~now_on & asked & ((rest >= 10) | room & (waits > patience)))
            if len(go):
                if shorted:
                    delay[go] = np.where(np.isnan(delay[go]), t - on, delay[go])
                for i in go:
                    if by_pack[i] and forced:
                        used[used[:, i].argmin(), i] = t
                        tests[i] += t >= on
                due[go], waits[go], lately[go], dark_till[go], count[go], ref[go] = False, 0, t, t + 5, 0, np.nan
                dark_s[go] += 5 * (t >= on)
        value = level - slow.sum(0) - RUNDOWN * t + WANDER * np.sin(2 * np.pi * t / 3600 + drift) - (sag if shorted else 0) + g.normal(0, noise, n)
        # at rest: every 0.25 s, and before each movement; a movement that begins now ends the step that was read
        ready = (rest >= GRID) & ((since >= LOOK) | now_on & ~before) & ~dark
        if inrun or naive:
            value = value - np.where(now_on & before, dip * power_ - (0 if naive else dip), 0)
            ready = ready | now_on & before
        rest, since, before = np.where(now_on, 0, rest + GRID), np.where(ready, 0, since) + GRID, now_on
        amps = now_on * power_ * DOSE / volts + (sag / ohm if shorted else 0)
        slow = slow * keep + amps * r * (1 - keep)
        if shorted and not np.isnan(delay).any():
            break
        k = np.flatnonzero(ready)
        if not len(k):
            continue
        last[count[k] % median, k] = value[k]
        count[k] += 1
        k = k[count[k] >= median]
        if not len(k):
            continue
        now = np.median(last[:, k], 0)
        fresh = np.isnan(ref[k])
        dt = np.minimum(since[k], LOOK)
        ref[k] = np.where(fresh, now, np.clip(now, ref[k] - FOLLOW[0] * LOOK, ref[k] + FOLLOW[1] * LOOK))
        hit = (ref[k] - now > limit[k]) & (t >= hold[k])
        if shorted:
            delay[k] = np.where(hit & np.isnan(delay[k]), t - on, delay[k])
            if not np.isnan(delay).any():
                break
        elif not events or off:
            alarms[k] += hit
        ref[k], hold[k] = np.where(hit, now, ref[k]), np.where(hit, t + 60, hold[k])
    if log is not None:
        log.update(tests=tests, dark=dark_s.mean() / after)
    if short:
        return np.where(np.isnan(delay), np.inf, delay)
    return (alarms > 0).mean() if events else alarms.mean() / hours


PACK_SETS = (("full pack", 16.8, "75m", False), ("two stiff full packs", 16.8, "40m", True), ("two stiff packs", 13.5, "40m", True), ("two stiff packs", 10.5, "40m", True), ("weak pack", 10.5, "165m", False))


def sags_of(parts, v, r, two, ohms, scale={}):
    """From the circuit: [(ohm, sag by the short, sag in a dose, W in the short)], and the resistance of the packs."""
    sags = []
    for x in ohms:
        t, s = run(parts, (pack("a", v) + "\n" + (pack("b", v) + "\n" if two else "")).replace("75m", r) + "\n" + BUTTON.format("1") + "\n" + PERM.format("1")
                   + f"\nBdose vmot 0 I=(time>.45 && time<.512 ? {DOSE} : 0)/max(V(vmot),8)\nBshort vmot 0 I=(time>.6 ? V(vmot)/{x} : 0)", .7, "100u", ["V(vbus_sense)", "V(vmot)"], scale)
        y = s["V(vbus_sense)"] * 5.7
        rest, dose, end = (y[(t > a) & (t < b)].mean() for a, b in ((.4, .449), (.49, .511), (.65, .7)))
        sags.append((x, rest - end, rest - dose, s["V(vmot)"][t > .65].mean() ** 2 / x))
    return sags, float(r[:-1]) / 1e3 / (2 if two else 1)


def case_sag(parts, scale={}, packs=PACK_SETS, ohms=(1, 3), **how):
    """`current` is run anyway and a soft short comes in operation: seen at the 2200 uF, compared with itself. The sags from the circuit, noise and drift assumed."""
    print("Soft short while the pump works, without the current reading: the 2200 uF compared with itself")
    for what, v, r, two in packs:
        sags, ohm = sags_of(parts, v, r, two, ohms, scale)
        for x, sag, dip, watt in sags:
            late = max(watch(sag, dip, ohm, v, p, True, **how).max() for p in SINGLE.values())
            check(f"{what}, {v} V, {x} ohm, {watt:.0f} W: sag {sag:.3f} V, a dose {dip:.3f} V; the slowest of 600 alarms after", late, "at most 10 s", late <= 10, "s")
        false = max(watch(0, sags[0][2], ohm, v, p, hours=2, **how) for p in SINGLE.values())
        check(f"{what}, {v} V, healthy: false alarms, 5 s dark each", false, "at most 0.1 an hour", false <= .1, "/h")


def case_runs(parts, scale={}, packs=PACK_SETS, ohms=(1, 2, 3), only=None, **how):
    """The same with a short that begins inside a run, where the motor doesn't rest and nothing is read."""
    print("Soft short that begins while the motor turns in a reward, PRIME or PURGE; without the current reading")
    worst, false, seen = {}, {}, {}
    for what, v, r, two in packs:
        sags, ohm = sags_of(parts, v, r, two, ohms, scale)
        for name, (turns, long) in RUNS.items():
            if only and name != only:
                continue
            for x, sag, dip, watt in sags:
                for inrun in (False, True):
                    d = watch(sag, dip, ohm, v, turns, True, inrun=inrun, **how)
                    row = (d.max(), np.median(d), f"{what}, {v} V, {x} ohm")
                    worst[name, inrun] = max(worst.get((name, inrun), row), row)
                    heat = (watt * d.max() / 1e3, f"{what}, {v} V, {x} ohm, {watt:.0f} W")
                    seen[name, inrun] = max(seen.get((name, inrun), heat), heat)
            for inrun in (False, True):
                false[name, inrun] = max(false.get((name, inrun), 0), watch(0, sags[0][2], ohm, v, turns, hours=.2, inrun=inrun, **how))
    for name, (turns, long) in RUNS.items():
        if (name, False) not in worst:
            continue
        (late, mid, who), (heat, whom) = worst[name, False], seen[name, False]
        check(f"{name}: the slowest alarm after", late, f"at most {long + 6:.1f} s: the movements and 6 s; median {mid:.1f} s; {who}; heat up to {heat:.1f} kJ, {whom}", late <= long + 6, "s")
        check("   healthy: false alarms", false[name, False], "at most 0.1 an hour", false[name, False] <= .1, "/h")
        (late, mid, who), (heat, whom) = worst[name, True], seen[name, True]
        print(f"  note    prepared option, each dose of a run read too: after {late:.1f} s at the latest, median {mid:.1f} s; {who}; up to {heat:.2f} kJ; false alarms {false[name, True]:.2g} /h")


def case_packoff(parts, scale={}, steps=(.05, .1, .2, .5, 1), **how):
    """Healthy pump with two packs: the higher one is taken off while `current` is run anyway."""
    print("The higher of two packs taken off, healthy pump, without the current reading")
    for d in (.05, 1):
        for name, load in (("at rest", "0"), ("in a dose", f"(time>.25 ? {DOSE} : 0)/max(V(vmot),8)")):
            t, s = run(parts, pack("a", 14.4, "Vona ona 0 PWL(0 1 .3 1 .3000001 0)") + "\n" + pack("b", 14.4 - d) + "\n" + BUTTON.format("1") + "\n" + PERM.format("1") + f"\nBdose vmot 0 I={load}",
                       .9, "100u", ["V(vpack_a)", "V(vpack_b)", "V(vbus_sense)"], scale)
            y, k = s["V(vpack_a)"] * 142 / 22, s["V(vbus_sense)"] * 5.7
            gone = when(t, y, 7, False, .3) - .3
            check(f"{d} V higher, {name}: its reading is below 7 V after", gone, f"at most 0.5 s; the 2200 uF falls by {k[(t > .28) & (t < .3)].mean() - k[t > .85].mean():.2f} V, the other pack reads {s['V(vpack_b)'][-1] * 142 / 22:.1f} V", gone < .5, "s")
    for what, v, r, two in (("stiff packs, 40 mohm", 16.8, "40m", False), ("weak packs, 165 mohm", 10.5, "165m", False)):
        (_, sag, dip, _), = sags_of(parts, v, r, two, (3,), scale)[0]
        ohm = float(r[:-1]) / 1e3
        plans = {"single doses": SINGLE["240 a minute"], "rare doses": SINGLE["rare doses"], "rewards of 4 s": RUNS["rewards of 4 s, spread out"][0], "PRIME": RUNS["PRIME of 16 s"][0]}
        shares = {(d, p): watch(0, dip, ohm, v, q, step=d, **how) for d in steps for p, q in plans.items()}
        top = max(shares, key=shares.get)
        check(f"{what}: sessions with a false alarm", shares[top] * 100, f"none; {', '.join(f'{d:g} V: {max(shares[d, p] for p in plans) * 100:.0f} %' for d in steps)}", shares[top] == 0, "%")
        late = max(watch(sag, dip, ohm, v, q, True, **{k: x for k, x in how.items() if k != "know"}).max() for q in list(plans.values())[:2])
        print(f"  note a short of 3 ohm that comes with no pack taken off is still found after {late:.1f} s")


def gone_or_back(t, volts, mark=7):
    """Times at which a pack's reading changes sides."""
    return t[1:][np.diff(volts > mark) != 0]


def case_packon(parts, scale={}, steps=(.05, .2, 1), forced=1, only=None, **how):
    """`current` is run anyway, the pump is healthy: a pack is put on, also bouncing, or its contact comes and goes for minutes. A change forces the test in the first pause of 10 s."""
    print("A pack put on, or with a bad contact, without the current reading")
    hops = [(.3, .32), (.33, .345), (.35, .37), (.375, .378), (.385, 9)]                    # s with contact: bounces for 85 ms
    slow_hops = [(.3, .305), (.395, 9)]                                                      # and one long enough for the reading to fall
    for name, spans in (("bouncing for 85 ms", hops), ("one bounce of 90 ms", slow_hops)):
        if only and only != "bounce":
            continue
        for d in (-1, .05, 1):
            pwl = "0 0 " + " ".join(f"{a} 0 {a + 1e-6:.6f} 1 {b} 1 {b + 1e-6:.6f} 0" for a, b in spans)
            t, s = run(parts, pack("a", 14.4 + d, f"Vona ona 0 PWL({pwl})") + "\n" + pack("b", 14.4) + "\n" + BUTTON.format("1") + "\n" + PERM.format("1"), .7, "100u", ["V(vpack_a)", "V(vbus_sense)"], scale)
            at = gone_or_back(t[t > .29], s["V(vpack_a)"][t > .29] * 142 / 22) - .3
            volts = [(-1) ** i * max(d, 0) for i in range(len(at))]
            log, q = {}, SINGLE["rare doses"]
            alarm = watch(0, .07, .04, 16.8, q, events=list(zip(at + 12, volts)), forced=forced, after=580, log=log, **how)
            check(f"{name}, {abs(d):g} V {'higher' if d > 0 else 'lower'}: its reading changes sides {len(at)} times; forced tests, at most", log["tests"].max(), f"one; false alarms in {alarm * 100:.0f} % of the sessions", log["tests"].max() == 1 and not alarm)
    plans = {"rare doses": SINGLE["rare doses"], "240 a minute": SINGLE["240 a minute"], "rewards of 4 s every 15 s": RUNS["rewards of 4 s, spread out"][0]}
    if not only or only == "on":
        for what, v, ohm, dip, sag in (("stiff packs", 16.8, .04, .073, .26), ("weak packs", 10.5, .165, .427, .559)):
            top = max(watch(0, dip, ohm, v, q, events=((0, d),), forced=forced, **how) for d in (0,) + tuple(steps) for q in plans.values())
            check(f"{what}, one put on, up to 1 V higher, or lower: sessions with a false alarm", top * 100, "none", top == 0, "%")
            for wait in (2, 20):
                late = {p: max(watch(sag, dip, ohm, v, q, True, n=60, events=((-wait, d),), forced=forced, after=900, **how).max() for d in steps) for p, q in plans.items()}
                old = max(watch(sag, dip, ohm, v, q, True, n=60, events=((-wait, d),), know=False, after=900, **how).max() for d in steps for q in plans.values())
                print(f"  note a short of 3 ohm {wait} s after that, found at the latest after: {', '.join(f'{p} {x:.0f} s' for p, x in late.items())}; {old:.0f} s if the pack readings weren't looked at")
    for name, gap in (("every 2 s", 2), ("every 7 s", 7), ("every 20 s", 20)):
        if only and only != "loose":
            continue
        row = {}
        for limit in {forced, 1, 3, 999}:
            for p, q in plans.items():
                log = {}
                alarm = watch(0, .073, .04, 16.8, q, n=60, events=[(i * gap, .2 * (-1) ** (i + 1)) for i in range(int(1200 / gap))], forced=limit, after=1200, log=log, **how)
                row[limit] = max(row.get(limit, (0, 0, "")), (log["dark"], alarm, p))
        dark, alarm, p = row[forced]
        check(f"contact comes and goes {name}, for 20 minutes: dark by forced tests", dark * 100, f"at most 2 % of the time; {p}; false alarms {alarm * 100:.0f} %; with 3 in 10 minutes {row[3][0] * 100:.1f} %, without a limit {row[999][0] * 100:.0f} %", dark <= .02 and not alarm, "%")
        if forced == 1:
            late = {p: watch(.26, .073, .04, 16.8, q, True, n=60, events=[(i * gap - 115, .2 * (-1) ** (i + 1)) for i in range(int(1000 / gap))], forced=1, after=900, **how) for p, q in plans.items()}
            print("  note    a short of 3 ohm that comes meanwhile, found after, median and at the latest: " + ", ".join(f"{p} {np.median(x):.0f} and {x.max():.0f} s" for p, x in late.items()))


def case_packlost(parts, scale={}, sets=(("two stiff full packs", 16.8, "40m"), ("two stiff packs", 10.5, "40m"), ("two weak packs", 10.5, "165m")), ohms=(1, 3), forced=1, times=(.1, 1, 3, 10, 60), only=None, **how):
    """`current` is run anyway, and a short takes one of two packs with it: its fuse or its protection opens. The other one goes on feeding it."""
    print("A short takes one of two packs with it, without the current reading")
    pauses = {"doses 25 s apart": (SINGLE["rare doses"], None), "rewards of 4 s every 15 s": (RUNS["rewards of 4 s, spread out"][0], None), "PRIME of 16 s": (RUNS["PRIME of 16 s"][0], None)}
    for label, plans, droop, most in (("with pauses of 10 s", pauses, 1, 40), ("without a pause of 10 s", {p: busy_plan(p) for p in BUSY}, 1, 90), ("the same, a pack that doesn't sink slowly under load", {p: busy_plan(p) for p in BUSY}, 0, 90)):
        if only and only not in label or plans is not pauses and not forced:
            continue
        worst, heat = (0, 0, ""), (0, "")
        for what, v, r in sets:
            both, ohm = sags_of(parts, v, r, True, ohms, scale)
            one, ohm1 = sags_of(parts, v, r, False, ohms, scale)
            for (x, sag, dip, watt), (_, sag1, dip1, watt1) in zip(both, one):
                for s in times:
                    for p, (q, free) in plans.items():
                        d = watch(sag, dip, ohm, v, q, True, n=60, forced=forced, after=900, droop=droop, free=free, loss=(s, sag1, ohm1), **how)
                        who = f"{what}, {v} V, {x} ohm, pack lost after {s:g} s, {p}"
                        worst = max(worst, (d.max() - min(s, d.max()), d.max(), who))   # counted from the loss of the pack
                        heat = max(heat, (watt * min(s, d.max()) / 1e3 + watt1 * max(0, min(d.max(), 900) - s) / 1e3, who))
        check(f"{label}: found after the pack went, at the latest", worst[0], f"at most {most} s; {worst[1]:.0f} s after the short began; {worst[2]}; heat up to {heat[0]:.1f} kJ, {heat[1]}", worst[0] <= most, "s")


def case_regular(parts, scale={}, only=None, **how):
    """`current` is run anyway, requests never pause for 10 s: the regular test after 10 minutes, for a short that the comparison doesn't see, and what it costs a healthy pump."""
    print("Requests that never pause for 10 s, without the current reading: the regular test every 10 minutes")
    for name, (period, req) in BUSY.items():
        if only and only != name:
            continue
        turns, free = busy_plan(name)
        late = watch(.02, .073, .04, 16.8, turns, True, n=200, forced=1, after=900, free=free, **{k: x for k, x in how.items() if k != "waiting"})
        check(f"{name}: a short too small for the comparison, found after", late.max(), f"at most 690 s; median {np.median(late):.0f} s", late.max() <= 690, "s")
        rows = np.array([session(name, first=600 + x, **how) for x in np.random.default_rng(1).uniform(0, 60, 20)])   # the test falls due at 20 different moments
        (dark, refused, cut, _), longest = rows.mean(0), rows[:, 3].max()
        check("   healthy: rewards cut", cut, f"none; {dark:.0f} s of dark and {refused:.0f} of {len(req) * 3600 / period:.0f} requests refused, each per hour; a test waits {longest:.0f} s at most", cut == 0 and longest <= 90, "an hour")


def case_packs(parts, scale={}):
    print("Pack A pulled at 0.12 s, B takes over; A back at 0.16 s")
    for va, vb, load in ((16.8, 12.6, 8), (14.4, 14.4, 8), (12.6, 16.8, 8), (16.8, 10.5, .5)):
        t, s = run(parts, pack("a", va, "Vona ona 0 PWL(0 1 .12 1 .1200001 0 .16 0 .1600001 1)") + "\n" + pack("b", vb) + "\n" + BUTTON.format("1") + "\n"
                   + PERM.format("PWL(0 0 60m 0 60.01m 1)") + f"\nBload vmot 0 I=(time>0.1)*{load}*max(0,min(1,V(vmot)/2))", .2, "10u",
                   ["V(vbus)", "V(5v)", "V(3v3_mcu)", "V(3v3_fpga)", "V(9v)", "V(vpacks)", "V(pack_a)", "I(VQ101)", "I(VQ102)", "V(pack_b)", "I(VQ103)"], scale)
        w = t > .1
        lo = {k: s[k][w].min() for k in s}
        check(f"A {va} V, B {vb} V, {load} A: lowest 2200 uF", lo["V(vbus)"], f"above 7.5 V; surge when A comes back {np.abs(s['I(VQ103)'][t > .16]).max():.0f} A", lo["V(vbus)"] > 7.5, "V")
        ok = lo["V(3v3_mcu)"] > 3.1 and lo["V(3v3_fpga)"] > 3.1 and lo["V(5v)"] > 4.7
        check("   lowest 3.3 V", min(lo["V(3v3_mcu)"], lo["V(3v3_fpga)"]), f"above 3.1 V; lowest 5 V {lo['V(5v)']:.2f}, above 4.7; lowest 9 V {lo['V(9v)']:.2f}", ok, "V")
        low, high = min(s["V(pack_a)"].min(), s["V(pack_b)"].min()), max(s["V(pack_a)"].max(), s["V(vpacks)"].max())
        check("   LTC4414 input", low, f"-14 to 40 V; highest {high:.1f}", low > -14 and high < 36, "V")


def case_plug(parts, scale={}):
    print("Pack snapped on: button off, and button already on; then the only pack taken off and put back")
    t, s = run(parts, pack("a", 16.8, "Vona ona 0 PWL(0 0 1m 0 1.0001m 1)") + "\n" + BUTTON.format("0") + "\n" + PERM.format("0"), .02, "1u", QMAIN + ["V(pack_a)"], scale)
    check("button off: highest voltage behind the LTC4414", s["V(vpacks)"].max(), "below 36 V", s["V(vpacks)"].max() < 36, "V")
    check("   2200 uF charged by it", s["V(vbus)"].max(), "below 1 V", s["V(vbus)"].max() < 1, "V")
    t, s = run(parts, pack("a", 16.8, "Vona ona 0 PWL(0 0 1m 0 1.0001m 1)") + "\n" + BUTTON.format("1") + "\n" + PERM.format("0"), .3, "20u", QMAIN, scale)
    i = s["I(VQ103)"].max()
    check("button on: largest current", i, "at most 8 A", i < 8, "A")
    for gap in (.05, .1, .15, .2, .3, .5, 2):
        t, s = run(parts, pack("a", 16.8, f"Vona ona 0 PWL(0 1 .3 1 .3000001 0 {.3 + gap} 0 {.3000001 + gap} 1)") + "\n" + BUTTON.format("1") + "\n" + PERM.format("0"),
                   .45 + gap, "20u", QMAIN + ["V(3v3_mcu)"], scale)
        k = t > .3 + gap
        i = s["I(VQ103)"][k].max()
        tj = warming(t[k], power(s, "V(vpacks)", "V(vbus)", "I(VQ103)")[k])
        m = s["V(3v3_mcu)"]
        rise = "" if m[~k][-1] > 3 or m[-1] < 3 else f", then 3.3 V rises in {(when(t, m, 3, after=.3 + gap) - .3 - gap) / (3 - m[~k][-1]) * 1e6:.0f} us/V"
        print(f"  note only pack off for {gap} s, button on: 2200 uF had fallen to {s['V(vbus)'][~k][-1]:.1f} V, 3.3 V to {m[~k][-1]:.2f} V{rise}; "
              f"surge {i:.0f} A (single pulse limit of the transistor 330 A), junction +{tj:.0f} K")


def case_short(parts, scale={}):
    print("Pack A shorted while it feeds, pack B at 12.6 V")
    for where, l, r in (("at the plate, behind the lead", "1u", "20m"), ("on the board, at the terminal", "20n", "5m")):
        t, s = run(parts, f"Vpa ba 0 16.8\nRpa ba la 75m\nLpa la pack_a 1u\nLsh pack_a sh {l}\nRlsh pack_a sh 5\nSsh sh 0 shx 0 SHORT\n"
                   f".model SHORT SW(vt=0.5 vh=0.1 ron={r} roff=1meg)\nVshx shx 0 PWL(0 0 .12 0 .1200001 1)\n"
                   + pack("b", 12.6) + "\n" + BUTTON.format("1") + "\n" + PERM.format("0"), .125, "2u",
                   ["V(pack_a)", "V(vpacks)", "I(VQ101)", "V(3v3_mcu)", "V(vbus)"], scale)
        k = t > .119
        lo, i = s["V(pack_a)"][k].min(), s["I(VQ101)"][k].max()
        check(f"{where}: lowest at the LTC4414's input", lo, "above -14 V", lo > -14, "V")
        back = np.trapezoid((s["I(VQ101)"][k] > 10) * 1e6, t[k])
        if r == "20m":
            check("   current back through A's transistor", i, f"below 330 A, single pulse; above 10 A for {back:.0f} us", i < 330, "A")
        else:   # the resistances alone set it, so it moves with every assumption: no promise is made
            print(f"  note    current back through A's transistor: {i:.0f} A for {back:.0f} us, at or above its 330 A: it may be destroyed")
        p = np.maximum(0, (s["V(vpacks)"] - s["V(pack_a)"]) * s["I(VQ101)"])[k]
        check("   its junction warms by", warming(t[k], p), "at most 40 K", warming(t[k], p) < 40, "K")
        check("   lowest 3.3 V", s["V(3v3_mcu)"][k].min(), f"above 3.1 V; 2200 uF {s['V(vbus)'][k].min():.1f} V", s["V(3v3_mcu)"][k].min() > 3.1, "V")


def case_gap(parts, scale={}):
    print("The only pack off for a while, button on: for which gaps does 3.3 V sag without reaching 0?")
    for name, extra in (("as drawn", ""), ("with 100 ohm from 3.3 V to ground", "Rx 3v3_fpga 0 100"), ("with 100 ohm from the 2200 uF to ground", "Rx vbus 0 100")):
        for v in (16.8, 10.5):
            t, s = run(parts, pack("a", v, "Vona ona 0 PWL(0 1 .3 1 .3000001 0)") + "\n" + BUTTON.format("1") + "\n" + PERM.format("0") + "\n" + extra,
                       .9, "100u", RAILS, scale)
            x = s["V(3v3_fpga)"]
            a, b = when(t, x, 3.1, False, .3) - .3, when(t, x, .1, False, .3) - .3
            print(f"  note {name}, {v} V: 3.3 V whole up to {a * 1e3:.0f} ms, below 0.1 V from {b * 1e3:.0f} ms: open window {1e3 * (b - a):.0f} ms")


def case_push(parts, scale={}):
    """The motor gives its energy back while the supply switch is open. Coils: 2 x 1.44 mH at 6.2 A; rotor, adapter and pump rotor at 250 rpm."""
    e = 2 * .5 * 1.44e-3 * 6.2 ** 2 + .5 * PUSH_J * (250 / 60 * 2 * np.pi) ** 2
    print(f"Motor pushes {e * 1e3:.0f} mJ back at 12 A, supply switch opened just before, full pack")
    width = 2 * e / 12 / 18
    for name, drop in (("as drawn", None), ("supply switch burnt open, its body diode gone too", "Q104")):
        bench = pack("a", 16.8) + "\n" + BUTTON.format("1") + "\n" + PERM.format("PWL(0 1 .1 1 .10001 0)") + f"\nIpush 0 vmot PWL(0 0 .12 0 .12001 12 {.12001 + width:.6f} 0)"
        p = parts if drop is None else {r: v for r, v in parts.items() if r != drop}
        t, s = run(p, bench + ("" if drop is None else "\nSq vbus vmot_sw qx 0 QS\n.model QS SW(vt=0.5 vh=0.1 ron=5m roff=1g)\nVqx qx 0 PWL(0 1 .1 1 .10001 0)"), .16, "10u", ["V(vmot)", "V(vbus)", "V(9v)"], scale)
        check(f"{name}: highest rail", s["V(vmot)"].max(), "26 V, inputs of the INA180", s["V(vmot)"].max() < 26, "V")
        check("   highest at the 2200 uF", s["V(vbus)"].max(), "20 V, input of the 5 V regulators", s["V(vbus)"].max() < 20, "V")


def case_reverse(parts, scale={}):
    print("Pack A wired the wrong way round, without its fuse")
    t, s = run(parts, pack("a", -16.8) + "\n" + pack("b", 12.6) + "\n" + BUTTON.format("1") + "\n" + PERM.format("0"), .15, "20u",
               ["V(pack_a)", "I(Vpa)", "V(3v3_mcu)"], scale)
    lo = s["V(pack_a)"].min()
    check("lowest at the LTC4414's input", lo, f"above -14 V; {np.abs(s['I(Vpa)'][-1]):.0f} A through the clamp until the 10 A fuse opens", lo > -14, "V")
    check("   3.3 V from pack B", s["V(3v3_mcu)"][-1], "above 3.1 V", s["V(3v3_mcu)"][-1] > 3.1, "V")


RAILS = ["V(vbus)", "V(9v)", "V(5v)", "V(5v_ports)", "V(3v3_fpga)", "V(3v3_mcu)", "V(vmot)"]


def case_missing(parts, scale={}):
    print("One supply missing: its regulator taken out")
    want = {"9v": 8.0, "5v": 4.7, "5v_ports": 4.7, "3v3_fpga": 3.1, "3v3_mcu": 3.1}
    bench = pack("a", 14.4) + "\n" + BUTTON.format("1") + "\n" + PERM.format("PWL(0 0 60m 0 60.01m 1)")
    for net in want:
        out = {r: v for r, v in parts.items() if not (v[0].startswith("TPS7A") and net in v[2].values() and v[2]["1" if v[0] == "TPS7A4901" else "4"] == net)}
        t, s = run(out, bench, .15, "20u", RAILS, scale)
        end = {k[2:-1]: s[k][-1] for k in RAILS}
        gone = {net} | ({"3v3_fpga", "3v3_mcu"} if net == "5v" else set())
        ok = all((end[k] < .5) if k in gone else end[k] > want[k] for k in want)
        check(f"{net} gone", end[net], "the others: " + ", ".join(f"{k} {end[k]:.2f}" for k in want if k != net), ok, "V")
    print("The same rail shorted to ground instead (10 mohm at 0.12 s), 30 ms later")
    for net in want:
        t, s = run(parts, bench + f"\nSm {net} 0 mx 0 MISS\n.model MISS SW(vt=0.5 vh=0.1 ron=10m roff=1g)\nVm mx 0 PWL(0 0 .12 0 .12001 1)", .15, "20u", RAILS, scale)
        print(f"  note {net} shorted: " + ", ".join(f"{k} {s[f'V({k})'][-1]:.2f}" for k in want))
        if net == "5v_ports":
            low = min(s[f"V({k})"][t > .12].min() for k in ("5v", "3v3_fpga", "3v3_mcu"))
            check("   the chips' supplies stay: lowest", low, "above 3.1 V", low > 3.1, "V")
        if net == "5v":
            w = t > .12
            over = max((s["V(3v3_fpga)"] - s["V(5v)"])[w].max(), (s["V(3v3_mcu)"] - s["V(5v)"])[w].max())
            check("   3.3 V above 5 V by at most", over, "20 V, the regulator's limit", over < 20, "V")


def case_alloff(parts, scale={}):
    print("Everything falls: button off at 0.3 s, motor current 0 and 5 A")
    for load in (0, 5):
        t, s = run(parts, pack("a", 16.8) + "\n" + BUTTON.format("PWL(0 1 .3 1 .30001 0)") + "\n" + PERM.format("1")
                   + f"\nBload vmot 0 I=(time>0.2)*{load}*max(0,min(1,V(vmot)/2))", 3 if load == 0 else .6, "100u", RAILS, scale)
        over = max((s["V(3v3_fpga)"] - s["V(5v)"]).max(), (s["V(3v3_mcu)"] - s["V(5v)"]).max())
        nine = (s["V(9v)"] - s["V(vbus)"])[t > .3].max()
        k = t > .3
        fall = (when(t, s["V(3v3_mcu)"], .5, False, .3) - when(t, s["V(3v3_mcu)"], 3, False, .3)) / 2.5 * 1e6
        check(f"{load} A: 3.3 V above 5 V by at most", over, "20 V, the regulator's limit", over < 20, "V")
        check("   9 V above its input by at most", nine, "0.3 V, absolute limit", nine <= .3, "V")
        if not np.isnan(fall):
            check("   3.3 V falls in", fall, "at least 30 us per volt, FRAM", fall > 30, "us/V")
        else:
            print(f"  note 3.3 V still at {s['V(3v3_mcu)'][-1]:.2f} V, 2200 uF at {s['V(vbus)'][-1]:.2f} V, {t[-1] - .3:.1f} s after the button")


CASES = {"on": case_on, "off": case_off, "rail": case_rail, "worst": case_worst, "shortcap": case_shortcap, "fall": case_fall, "railshort": case_railshort, "softshort": case_softshort, "feel": case_feel, "loose": case_loose, "sag": case_sag, "runs": case_runs, "packoff": case_packoff, "packon": case_packon, "packlost": case_packlost, "regular": case_regular, "packs": case_packs, "plug": case_plug, "short": case_short, "reverse": case_reverse, "gap": case_gap, "push": case_push,
         "missing": case_missing, "alloff": case_alloff}


def plants(parts):
    """(what, part changed, case). Every one must make its case fail."""
    def find(kind, a, b):
        return next(r for r, (k, v, p) in parts.items() if k == kind and {a, b} <= set(p.values()))

    def without(ref):
        return {r: v for r, v in parts.items() if r != ref}

    def cut(ref, pin):
        """The pin hangs on 1 kohm to ground instead of on its net."""
        k, v, p = parts[ref]
        return parts | {ref: [k, v, p | {pin: "cutpin"}], "R299": ["R0805_10k", "1k", {"1": "cutpin", "2": "0"}]}

    one = ((16.8, 0),)
    yield "main switch without its slope capacitors", lambda: case_on(without(slope(parts, "gate_main")[0]), corners=one)
    yield "one slope capacitor instead of two, shorted", lambda: case_shortcap(single(parts))
    yield "main switch without the BAT54, off only through 120k", lambda: case_off(without(find("BAT54", "gate_main", "pwr_btn")), corners=one)
    yield "supply switch with 1 Mohm instead of 22k", lambda: case_rail(parts, {find("R0805_10k", "gate_sw", "sw_gate"): 45}, corners=one)
    yield "no bleeder", lambda: case_fall(without(find("R2512_1k", "vmot", "0")), only="healthy")
    yield "bleeder of 220 ohm", lambda: case_fall(parts, {find("R2512_1k", "vmot", "0"): .22}, only="healthy")
    yield "leak test with 1000 uF instead of 470", lambda: case_fall(parts, {find("C_470u_35V", "vmot", "0"): 2.1}, only="leak 0.1 A, capacitor +20 %")
    yield "motor rail shorted, cut 2 ms late", lambda: case_railshort(parts, lag=2e-3, only="10 mohm")
    yield "motor rail shorted, 1 uF in the filter of IMOT", lambda: case_railshort(parts, {next(r for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {"imot", "0"}): 10}, only="1 mohm, threshold 1 V low")
    yield "a leak of 100 ohm taken for a short", lambda: case_softshort(parts, ohms=(100,), start=False)
    yield "10 nF instead of 100 in the filter of IMOT", lambda: case_softshort(parts, {next(r for r, (k, v, p) in parts.items() if r[0] == "C" and set(p.values()) == {"imot", "0"}): .1}, ohms=())
    yield "growing permissions: the sag of the 2200 uF not looked at", lambda: case_feel(parts, volts=(16.8,), shorts=(.001,), only=("fast", "two stiff packs"), dip=99)
    yield "loose contact: no look before the permission", lambda: case_loose(parts, only="4 ms at each of the first 8 slots, from -2 ms", calm=99, soon=99)
    yield "loose contact: a sag that comes late counts", lambda: case_loose(parts, only="4 ms at each of the first 8 slots, from +0 ms", soon=99)
    yield "loose contact: one sign is enough for a short", lambda: case_loose(parts, only="1.8 ms from the permission on, first 2 slots", row=1)
    yield "loose contact: put off without a limit", lambda: case_loose(parts, only="4 ms of every 10, for good", skips=999)
    # no case needs the look at the rail 10 ms later while the other limits hold; with these two weakened it alone saves the verdict
    yield "growing permissions: 0.06 V of sag count, one sign is enough, and what is left on the rail isn't looked at", lambda: case_feel(parts, volts=(10.5,), shorts=(None,), only=("slow, 2200 uF at 80 %", "pack of 0.6 ohm"), dip=.06, row=1, left=99)
    yield "growing permissions: the first one 1.6 ms long", lambda: case_feel(parts, volts=(16.8,), shorts=(.001,), only=("fast", "two stiff packs"), first=1.6e-3)
    stiff = (("two stiff full packs", 16.8, "40m", True),)
    yield "sag in operation: only 0.5 V counts", lambda: case_sag(parts, packs=stiff, ohms=(3,), floor=.5)
    yield "sag in operation: a single reading decides", lambda: case_sag(parts, packs=stiff, ohms=(3,), median=1)
    yield "runs: the median of 96 readings", lambda: case_runs(parts, packs=stiff, ohms=(3,), only="PRIME of 16 s", median=96)
    yield "runs: read while the motor turns, its own sag forgotten", lambda: case_runs(parts, packs=PACK_SETS[-1:], ohms=(3,), only="PRIME of 16 s", naive=True)
    yield "a pack taken off: the pack readings not looked at", lambda: case_packoff(parts, steps=(.2,), know=False)
    yield "a pack lost to a short: no forced test", lambda: case_packlost(parts, sets=(("two stiff full packs", 16.8, "40m"),), ohms=(3,), times=(.1,), forced=0)
    yield "a pack lost to a short: the test waits for 10 s without an end", lambda: case_packlost(parts, sets=(("two stiff full packs", 16.8, "40m"),), ohms=(3,), times=(3,), only="doesn't sink", patience=np.inf)
    yield "regular test: it waits for 10 s without an end", lambda: case_regular(parts, only="rewards of 21 doses every 5 s", patience=np.inf)
    yield "regular test: it begins while doses wait", lambda: case_regular(parts, only="255 doses in a row, then one every 8 s", waiting=False)
    yield "a pack put on: a bounce counted as many packs", lambda: case_packon(parts, only="bounce", early=True, forced=999)
    yield "a bad contact: forced tests without a limit", lambda: case_packon(parts, only="loose", forced=999)
    yield "transistor of pack B missing", lambda: case_packs(cut(find("SQM120P04-04L", "pack_b", "vpacks"), "2"))
    yield "no 2 x 1 uF at the main gate", lambda: case_plug({r: v for r, v in parts.items() if not (v[0] == "C0805_1u_50V" and "gate_main" in v[2].values())})
    yield "no clamp at pack A", lambda: case_reverse(without(find("SMCJ20A", "pack_a", "0")))
    yield "both 3.3 V on one regulator", lambda: case_missing(joined(parts))
    yield "no clamp on the motor rail", lambda: case_push(without(find("SMCJ20A", "vmot", "0")))
    yield "fiber ports on the chips' 5 V", lambda: case_missing(joined_ports(parts))
    yield "9 V with 100 uF behind it and no diode", lambda: case_alloff(without(find("BAT54", "9v", "vbus")), {find("C1210_2u2_100V", "9v", "0"): 45})


def single(parts):
    """The second capacitor of each pair replaced by a wire."""
    out = dict(parts)
    for i, g in enumerate(("gate_main", "gate_sw")):
        ref = slope(parts, g)[1]
        out[f"R29{i}"] = ["R0805_10k", "0.001", parts[ref][2]]
        del out[ref]
    return out


def joined(parts):
    """One 3.3 V regulator for both chips."""
    second = next(r for r, (k, v, p) in parts.items() if k == "TPS7A4533" and p["4"] == "3v3_mcu")
    return {r: v for r, v in parts.items() if r != second} | {"R299": ["R0805_10k", "0.001", {"1": "3v3_mcu", "2": "3v3_fpga"}]}


def joined_ports(parts):
    """The fiber ports hang on the chips' 5 V."""
    second = next(r for r, (k, v, p) in parts.items() if k == "TPS7A4501" and p["4"] == "5v_ports")
    return {r: v for r, v in parts.items() if r != second} | {"R299": ["R0805_10k", "0.001", {"1": "5v", "2": "5v_ports"}]}


def main(args):
    parts = netlist()
    if args[:1] == ["plant"]:   # after "plant": words that stand in the names of the plants to run; none = all
        missed, chosen = [], [p for p in plants(parts) if not args[1:] or any(a in p[0] for a in args[1:])]
        if not chosen:
            raise SystemExit("no such plant")
        for what, go in chosen:
            RESULTS.clear()
            print(f"PLANTED: {what}")
            go()
            if all(RESULTS):
                missed.append(what)
        print(f"not found: {missed}" if missed else "every planted fault fails its test")
        return bool(missed)
    for a in args or CASES:
        CASES[a](parts)
    print(f"{sum(RESULTS)} of {len(RESULTS)} checks in order")
    return not all(RESULTS)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
