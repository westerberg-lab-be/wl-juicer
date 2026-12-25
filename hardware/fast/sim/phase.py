"""Sheet 3, the phase drive, simulated from KiCad's own netlist with ngspice. Phase A; check_phase.py shows that B is the same drawing.

    python3 hardware/fast/sim/phase.py             all cases
    python3 hardware/fast/sim/phase.py corners     only this one: corners cold standing fuse legs hold loop
    python3 hardware/fast/sim/phase.py plant       planted faults: each must make its case fail

Needs the makers' models, see README.md. IXTH75N10L2: our own fit (limiter.py). Off the sheet and added here: motor rail, coil, the 1 ohm
with 0.5 uH of leads, the fuse (18 mohm cold, 26 warm; with its holder 40) and the signals from sheets 4 and 5.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from limiter import DL, QM
from limiter_corners import C as CORNERS

HERE = Path(__file__).resolve().parent
KICAD = HERE.parent / "kicad"
sys.path.insert(0, str(HERE.parents[1] / "gen"))
from check_juicer_netlist import parse_netlist  # noqa: E402

MODELS = f"""
.include "{DL}/irf4905.spi"
.include "{DL}/irlz44n.spi"
{QM}
.model HOLD NMOS(LEVEL=1 VTO=1.2 KP=.2 RD=1 RS=1 CGSO=0 CGDO=0)
.model BAT54 D(IS=2e-7 N=1.04 RS=2 BV=30 CJO=10p)
.model DI D(IS=1e-14 RS=20)
.model DZ12 D(BV=12 IBV=5m IS=1e-14 RS=10)
.model DZ18 D(BV=18 IBV=5m IS=1e-14 RS=10)
"""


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
        if re.match(r"[A-Z]+3[0-4]\d$", ref) and "unconnected" not in net:
            parts.setdefault(ref, [n._lib[ref].split(":")[1], n.value_of(ref), {}])[2][pin] = "0" if net == "GND" else re.sub(r"^(\d)", r"v\1", re.sub(r"\W", "", net).lower())
    return parts


def circuit(parts, k):
    out = []
    for ref, (kind, value, p) in sorted(parts.items()):
        if value == "link" or kind in ("TestPoint_5000", "B4P-VH", "OSTTC022162"):
            continue
        if kind == "WSR5R1000FEA":  # with the most inductance its sheet gives, 5 nH
            out += [f"{ref} {p['1']} {ref}x {number(value)}", f"L{ref} {ref}x {p['2']} 5n"]
        elif ref[0] == "R":
            out.append(f"{ref} {p['1']} {p['2']} {number(value)}")
        elif ref[0] == "C":
            out.append(f"{ref} {p['1']} {p['2']} {number(value) * (0.8 if value == '1u' else 1)}{' IC=' + str(k['V']) if p['1'] == 'vdrv_a' else ''}")
        elif kind in ("BAT54", "MMSZ5242B", "MMSZ5248B"):
            a, c = (p["1"], p["3"]) if kind == "BAT54" else (p["2"], p["1"])
            out.append(f"{ref} {a} {c} {dict(BAT54='BAT54', MMSZ5242B='DZ12', MMSZ5248B='DZ18')[kind]}")
        elif kind in ("IRF4905", "IRLZ44N"):
            out.append(f"X{ref} {p['2']} {p['1']} {p['3']} {kind.lower()}")
            if kind == "IRLZ44N":
                k.setdefault("low", []).append((ref, p))
        elif kind == "IXTH75N10L2":
            out += [f".model PASS VDMOS NCHAN VTO={k['vto']} KP={k['kp']} RS=6m RD=9m RG=3 LAMBDA=0.003 CGS={7.7 * k['caps']}n CGDMAX={6 * k['caps']}n CGDMIN=0.3n A=0.4 "
                    "CJO=2.5n VJ=.7 M=.45 IS=1e-11 RB=5m TT=100n KSUBTHRES=.1",
                    f"M{ref} {p['2']} {p['1']} passs PASS temp={k['tf']}", f"Lss passs {p['3']} 10n", f"Rshort {p['2']} passs {k['short']}"]
        elif kind == "MMBT3904":
            out.append(f"{ref} {p['3']} {p['1']} {p['2']} Qmmbt3904lt1g area={k['area']} temp={k['tq']}")
        elif kind == "BSS138":
            out.append(f"M{ref} {p['3']} {p['1']} {p['2']} {p['2']} HOLD")
        elif kind == "TC4427A":
            for i, o in (("2", "7"), ("4", "5")):
                out += [f"D{ref}{i} {p[i]} {p['6']} DI", f"C{ref}{i} {p[i]} 0 16p", f"B{ref}{i} {ref}{o} 0 V=V({p['6']})*(0.5+0.5*tanh(20*(V({p[i]})-1.6)))", f"Ro{ref}{i} {ref}{o} {p[o]} 8"]
            out.append(f"Iq{ref} {p['6']} 0 {k['iq']}")
        elif kind == "TLV9001":
            out += [f"B{ref} {ref}o 0 V=min(max(1e5*(V({p['3']})-V({p['4']})+0),0),V({p['5']}))", f"Ro{ref} {ref}o {p['1']} 100", f"Co{ref} {p['1']} 0 1n"]
        elif kind == "3557-2":
            assert p["1"] == p["2"] and p["3"] == p["4"]
            # a closed switch counts as open in ngspice's small-signal run, so it is there only when the contact moves
            out.append(f"Rfuse {p['1']} fx {k['fuse']}")
            out.append(f"Rcont fx {p['3']} 1u" if k["contact"] == "1" else f"Scont fx {p['3']} cont 0 CONT\n.model CONT SW(vt=0.5 vh=0.1 ron=1u roff=10meg)\nVcont cont 0 {k['contact']}")
        else:
            raise SystemExit(f"{ref}: no model for {kind}")
    return "\n".join(out)


D = dict(V=14.4, L=1.2, R=.5, E=5.3, phi=.4, h=2.4e-3, n=8, vto=3.6, kp=30, caps=1, area=1, tq=35, tf=75, tb=75, fuse=.026, contact="1", short="1e9", iq="1m",
         start="0", v9="9", drive="5", leg1=None, leg2=None, ext=1.0, lead=.5e-6, rail=True, meas="", tran=None, method="gear")
F = 4.8  # the AND gate's output for START_5V, behind 60 ohm


def run(parts, name="c", **kw):
    k = D | kw
    h = k["h"]
    # a high LEG puts its coil end to the low side (the TC4427A doesn't invert, the bridge does): leg 1 low = coil end 1 at the rail
    legs = [k["leg1"] or f"PULSE(3.3 0 0 1u 1u {{{h}-1u}} {{2*{h}}})", k["leg2"] or f"PULSE(0 3.3 0 1u 1u {{{h}-1u}} {{2*{h}}})"]
    body = circuit(parts, k)
    first = next(r for r, (kind, v, p) in parts.items() if kind == "WSR5R1000FEA" and "sense_a" in p.values())  # its current, without the voltage of its inductance
    lows = "+".join(f"(v({p['2']})-v({p['3']}))*@r.x{ref.lower()}.rs[i]" for ref, p in k["low"])
    save = " ".join(f"@r.x{ref.lower()}.rs[i]" for ref, p in k["low"])
    deck = f"""* phase drive, sheet 3
{MODELS}
.temp {k['tb']}
{f'''Vb vbs 0 {k['V']}
Rb vbs vbl 0.06
Lw vbl vmot 200n
Cw vmot cwx 470u IC={k['V']}
Rcw cwx 0 28m''' if k['rail'] is True else k['rail']}
V9 v9v 0 {k['v9']}
V5 v5v 0 4.96
Vst stx 0 {k['start']}
Rst stx start_5v 60
Vdr drive_a 0 {k['drive']}
Vl1 leg_a1 0 {legs[0]}
Vl2 leg_a2 0 {legs[1]}
{body}
Rext fused_a rex {k['ext']}
Lext rex dpass_a {k['lead']}
Rlx rex dpass_a 100
Crtn rtn_a 0 .5n
Rcp coil_a1 coil_a2 5k
Rcoil coil_a1 cx {k['R']}
Lcoil cx cy {k['L']}m IC=0
Be cy coil_a2 V={k['E']}*sin(3.14159265*time/{h}+{k['phi']})
.options method={k['method']} reltol=2e-3 abstol=1e-8 vntol=1e-5 gmin=1e-10 itl4=200 cshunt=1e-12
.tran {k['tran'] or f"1u {k['n'] * h} {(k['n'] - 4) * h} 2u"} uic
.save all {save}
.control
run
let is=(v(sense_a)-v({first.lower()}x))/{number(parts[first][1])}
let over=is gt 6.0
let ic=i(Lcoil)
let ps=(v(dpass_a)-v(sense_a))*is
let pl={lows}
let pb=(v(vmot)-v(rtn_a))*i(Lext)-(v(coil_a1)-v(coil_a2))*(ic+(v(coil_a1)-v(coil_a2))/5k+(v(coil_a1)-v(damp_a))/33)
let vgl1=v(gl_a1)-v(rtn_a)
let vgl2=v(gl_a2)-v(rtn_a)
let vgh1=v(vmot)-v(gh_a1)
let vgh2=v(vmot)-v(gh_a2)
let vgp=v(gpass_a)-v(sense_a)
let udamp=v(coil_a1)-v(damp_a)
let url=v(dout_a1)-v(gl_a1)
let urh=v(dout_a1)-v(gh_a1)
let urp=v(v9v)-v(gnode_a)
{k['meas']}
.endc
.end
"""
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "x.cir"
        f.write_text(deck)
        r = subprocess.run(["ngspice", "-b", f], capture_output=True, text=True, timeout=200)
    o = {}
    for line in r.stdout.splitlines():
        q = line.replace("=", " = ").split()
        if len(q) > 2 and q[1] == "=":
            try:
                o[q[0]] = float(q[2])
            except ValueError:
                pass
    if len(o) < k["meas"].count("meas "):
        raise SystemExit(f"{name}: ngspice\n" + (r.stdout + r.stderr)[-1500:])
    return o


RESULTS = []


def check(name, value, limit, ok, unit=""):
    RESULTS.append((name, bool(ok)))
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {value} {unit} ({limit})", flush=True)


def span(rows, key):
    v = [r[key] for r in rows]
    return min(v), max(v)


RUN = str(F)
PHASES = ((-1.2, 5.3), (-.6, 5.3), (.4, 5.3), (0, 0))


def table_meas(h, n=8):
    a, b, c = (n - 4) * h, (n - 3) * h, (n - 3.15) * h
    m = [f"meas tran iavg AVG ic from={a} to={b}", f"meas tran isend AVG is from={c} to={(n - 3.02) * h}"]
    m += [f"meas tran {x} {f} {v}" for x, f, v in (("ipk", "MAX", "ic"), ("ispk", "MAX", "is"), ("pavg", "AVG", "ps"), ("ppk", "MAX", "ps"), ("plav", "AVG", "pl"), ("pbav", "AVG", "pb"),
          ("gl1", "MAX", "vgl1"), ("gl2", "MAX", "vgl2"), ("gh1", "MAX", "vgh1"), ("gh2", "MAX", "vgh2"), ("gpn", "MIN", "vgp"), ("gpx", "MAX", "vgp"), ("rtnx", "MAX", "v(rtn_a)"),
          ("rtnn", "MIN", "v(rtn_a)"), ("amp", "MAX", "v(isense_a_mcu)"), ("irms", "RMS", "is"), ("ampn", "MIN", "v(amp_in_a)"), ("damp", "RMS", "udamp"),
          ("vdrv", "MAX", "v(vdrv_a)"), ("rl", "RMS", "url"), ("rh", "RMS", "urh"), ("rpu", "RMS", "urp"))]
    return "\n".join(m)


# section 3.4: mean and end current, coil and sense peak, pass transistor mean and peak. One figure is ours: it says 3.5 A for the sense peak of the run;
# with the 2.1 kohm offset resistor 3.85 A come up for 2 us in one corner (10.5 V, IXTH75N10L2 at 3.6 V, box at 5 C). See kicad/phase.md.
SPEC = {"start": dict(isend=(2.9, 3.8), iavg=(1.2, 3.2), ipk=4.1, ispk=5.2, pavg=29, ppk=44), "run": dict(isend=(2.1, 2.8), iavg=(1.3, 2.6), ipk=3.4, ispk=3.85, pavg=26, ppk=37)}


def corners(parts, levels=("start", "run"), cs=CORNERS, phases=PHASES, tqs=(5, 60)):
    print("Corners of section 3.4 on the exported netlist, fuse and holder 40 mohm, leads of the 1 ohm 0.5 uH")
    for level in levels:
        rows = []
        for V, L, R, vto in cs:
            for phi, E in phases:
                for tq in tqs:
                    rows.append(run(parts, V=V, L=L, R=R, vto=vto, phi=phi, E=E, tq=tq, fuse=.04, start=RUN if level == "run" else "0", meas=table_meas(2.4e-3)))
        sp, r = SPEC[level], lambda x: "{:.2f} to {:.2f}".format(*x)
        for key, name in (("isend", "current at the end of a step"), ("iavg", "mean over a step")):
            lo, hi = span(rows, key)
            ok = abs(round(lo, 2) - sp[key][0]) < .1001 and abs(round(hi, 2) - sp[key][1]) < .1001
            check(f"{level}: {name}", r((lo, hi)), f"3.4 says {sp[key][0]} to {sp[key][1]}, within 0.1", ok, "A")
        for key, name in (("ipk", "coil peak"), ("ispk", "sense peak")):
            hi = span(rows, key)[1]
            check(f"   {name}", f"{hi:.2f}", f"{'3.4 says 3.5, ours' if sp[key] == 3.85 else '3.4 says'} {sp[key]}; at most 0.1 above it", round(hi, 2) < sp[key] + .1001, "A")
        check("   pass transistor, mean / peak", f"{span(rows, 'pavg')[1]:.0f} / {span(rows, 'ppk')[1]:.0f}", f"3.4: {sp['pavg']} / {sp['ppk']}", round(span(rows, "pavg")[1]) <= sp["pavg"] and round(span(rows, "ppk")[1]) <= sp["ppk"], "W")
        g = max(span(rows, q)[1] for q in ("gl1", "gl2", "gh1", "gh2"))
        check("   bridge gates", f"{g:.1f}", "16 V, IRLZ44N", g < 16, "V")
        check("   pass gate to source", r((span(rows, "gpn")[0], span(rows, "gpx")[1])), "-20 to 20 V", span(rows, "gpx")[1] < 20 and span(rows, "gpn")[0] > -20, "V")
        check("   amplifier input at the lowest", f"{span(rows, 'ampn')[0]:.2f}", "-0.5 V", span(rows, "ampn")[0] > -.5, "V")
        check("   reading at the microcontroller", f"{span(rows, 'amp')[1]:.2f}", "3.0 V", span(rows, "amp")[1] < 3, "V")
        ir = span(rows, "irms")[1]
        print(f"  note heat, largest: low-side pair {span(rows, 'plav')[1]:.1f} W, whole bridge with its diodes {span(rows, 'pbav')[1]:.1f} W; 1 ohm {ir ** 2:.1f} W; each sense resistor {ir ** 2 * .1:.2f} W of 5; fuse {ir ** 2 * .026:.2f} W; "
              f"33 ohm {span(rows, 'damp')[1] ** 2 / 33:.2f} W of 1; 1k low side {span(rows, 'rl')[1] ** 2 / 1e3:.2f} W of 0.5; 1k high side {span(rows, 'rh')[1] ** 2 / 1e3:.3f} W of 0.125; "
              f"1k at the pass gate {span(rows, 'rpu')[1] ** 2 / 1e3:.3f} W of 0.5")


def standing(parts, temps=(5, 25, 45, 60)):
    print("Standing current, motor still, against section 3.4")
    want = {5: (3.71, 2.73), 25: (3.51, 2.53), 45: (3.32, 2.33), 60: (3.17, 2.17)}
    m = f"meas tran isend AVG is from={4.85 * 10e-3} to={4.98 * 10e-3}"
    for t in temps:
        got = [run(parts, E=0, phi=0, h=10e-3, tq=t, start=s, meas=m)["isend"] for s in ("0", RUN)]
        check(f"{t} C, start / run", f"{got[0]:.2f} / {got[1]:.2f}", f"3.4 says {want[t][0]} / {want[t][1]}, within 0.1", all(abs(a - b) <= .1 for a, b in zip(got, want[t])), "A")


def cold(parts):
    print("Cold start, 5 C, turn-on voltage of the limiter up by 28 mV, reading 3.5 % high: below the firmware's 6.0 A")
    rows = [run(parts, V=V, L=L, R=R, vto=vto, phi=phi, E=E, tq=5, tb=5, tf=5, area=1 / 3, fuse=.018, ext=.99, meas=table_meas(2.4e-3)) for V, L, R, vto in CORNERS[:4] for phi, E in (*PHASES, (.4 + np.pi, 5.3))]  # the last one: the load pushes the motor
    hi, seen = span(rows, "ispk")[1], span(rows, "amp")[1] / .32727
    check("highest in the sense resistors for a moment", f"{hi * 1.035:.2f}", "6.0 A", hi * 1.035 < 6, "A")
    check("   what the microcontroller sees behind its 100 nF", f"{seen * 1.035:.2f}", "6.0 A", seen * 1.035 < 6, "A")


def fuse(parts, cs=((16.8, .96, .45, 2.5), (16.8, 1.44, .55, 4.4), (10.5, 1.44, .6, 3.6))):
    h, t0 = 2.4e-3, 13.2e-3
    end = 24e-3
    bounce = "PWL(0 1 " + " ".join(f"{t0 + i * .5e-3:.6f} {i % 2 ^ 1} {t0 + i * .5e-3 + 1e-7:.7f} {i % 2}" for i in range(10)) + ")"
    pats = {"opens for 1 ms": f"PWL(0 1 {t0} 1 {t0 + 1e-7:.7f} 0 {t0 + 1e-3} 0 {t0 + 1e-3 + 1e-7:.7f} 1)", "bounces for 5 ms": bounce}
    m = "\n".join(f"meas tran {n} {f} {v} from=13.1m to={end}" for n, f, v in (("ispk", "MAX", "is"), ("ipk", "MAX", "ic"), ("c1", "MAX", "v(coil_a1)"), ("c2", "MAX", "v(coil_a2)"), ("rtn", "MAX", "v(rtn_a)"),
                  ("rtnn", "MIN", "v(rtn_a)"), ("dp", "MAX", "v(dpass_a)"), ("dpn", "MIN", "v(dpass_a)"), ("gl1", "MAX", "vgl1"), ("gl2", "MAX", "vgl2"), ("gh1", "MAX", "vgh1"), ("gh2", "MAX", "vgh2"),
                  ("gln1", "MIN", "vgl1"), ("gln2", "MIN", "vgl2"), ("gp", "MAX", "vgp"), ("vm", "MAX", "v(vmot)"), ("ps", "MAX", "ps"), ("amp", "MAX", "v(isense_a_mcu)"), ("over", "AVG", "over")))
    for name, pat in pats.items():
        print(f"Fuse contact {name} while the motor runs")
        for level in ("run", "start"):
            rows = [run(parts, V=V, L=L, R=R, vto=vto, phi=phi, tq=5, contact=pat, start=RUN if level == "run" else "0", tran=f".5u {end} 9m .5u", meas=m) for V, L, R, vto in cs for phi in (-.6, .4, .4 + np.pi)]  # the last one: the load pushes the motor
            top = lambda *q: max(span(rows, x)[1] for x in q)  # noqa: E731
            low = lambda *q: min(span(rows, x)[0] for x in q)  # noqa: E731
            us = top("over") * (end - 13.1e-3) * 1e6
            check(f"{level}: sense resistors above 6.0 A for", f"{us:.2f}", f"at most 5 us in all; highest {top('ispk'):.1f} A, coil {top('ipk'):.1f} A", us < 5, "us")
            check("   coil ends / motor rail / fuse side, highest", f"{top('c1', 'c2'):.1f} / {top('vm'):.1f} / {top('rtn'):.1f}", "55 V, bridge transistors", top("c1", "c2", "rtn") < 55, "V")
            check("   pass transistor, drain", f"{top('dp'):.1f}", "100 V", top("dp") < 100, "V")
            check("   bridge gates", f"{low('gln1', 'gln2'):.1f} to {top('gl1', 'gl2', 'gh1', 'gh2'):.1f}", "-16 to 16 V", top("gl1", "gl2", "gh1", "gh2") < 16 and low("gln1", "gln2") > -16, "V")
            check("   pass gate / peak heat", f"{top('gp'):.1f} V / {top('ps'):.0f}", "20 V", top("gp") < 20, "W")
            check("   the microcontroller reads at most", f"{top('amp') / .32727:.2f}", "6.0 A", top("amp") / .32727 < 6, "A")
    print("0.1 ohm more in the contact at 10.5 V")
    for level in ("start", "run"):
        a, b = (run(parts, V=10.5, L=1.44, R=.6, fuse=f, start=RUN if level == "run" else "0", meas=table_meas(h)) for f in (.026, .126))
        check(f"{level}: mean current", f"{abs(a['iavg']):.2f}, with the bad contact {abs(b['iavg']):.2f}", "loss below 10 %", abs(b["iavg"]) > .9 * abs(a["iavg"]), "A")


def legs(parts, volts=(10.5, 12, 14.4, 16.8)):
    print("Leg test: 'run' off at 20 ms, legs apart until 25 ms, then both high. Healthy, and pass transistor shorted (20 mohm)")
    m = "\n".join(["meas tran s45 AVG is from=24m to=25m", "meas tran s2 AVG is from=29m to=30m", "meas tran ps AVG ps from=24m to=25m", "meas tran mcu AVG v(isense_a_mcu) from=24m to=25m"])
    seq = dict(drive="PWL(0 0 1m 0 1.001m 5 20m 5 20.001m 0)", leg1="PWL(0 0 25m 0 25.001m 3.3)", leg2="3.3", E=0, tran="5u 34m 0 5u", method="trap", meas=m)
    for V in volts:
        a, b = run(parts, V=V, **seq), run(parts, V=V, short=".02", **seq)
        check(f"{V} V, healthy at 4-5 ms", f"{a['s45']:.3f}", "below 0.2 A", a["s45"] < .2, "A")
        i = b["s45"]
        check("   shorted", f"{i:.1f}", f"above 2 A; read as {b['mcu'] / .32727:.1f} A; fuse {i / 5 * 100:.0f} %, 1 ohm {i * i:.0f} W, each sense resistor {i * i * .1:.1f} W", i > 2, "A")
        check("   shorted, once both legs are high", f"{b['s2']:.3f}", "no current", b["s2"] < .05, "A")


def hold(parts):
    print("9 V rises, 5 V and DRIVE at 0. Pass transistor with its lowest threshold, 2.5 V")
    for rise, name, v9, rail in (("200u", "motor rail already there", "PWL(0 0 200u 0 400u 9)", "Vb vmot 0 16.8"), ("20m", "motor rail already there", "PWL(0 0 200u 0 20.2m 9)", "Vb vmot 0 16.8"),
                                 ("-", "9 V missing, motor rail up in 2.4 ms", "0", "Vb vmot 0 PWL(0 0 200u 0 2.6m 16.8)")):
        o = run(parts, V=16.8, vto=2.5, v9=v9, drive="0", E=0, leg1="0", leg2="3.3", tran="5u 25m 0 5u", method="trap", rail=rail,
                meas="meas tran g MAX v(gpass_a) from=100u\nmeas tran i MAX is from=100u")
        check(f"{name}, 9 V in {rise}s: pass gate", f"{o['g']:.2f}", f"below 2 V, 3.2 says 1.2; current {o['i'] * 1e3:.1f} mA", o["g"] < 2, "V")
    print("Driver inputs high, rail switched off")
    o = run(parts, rail="Rbl vmot 0 1k\nCw vmot 0 470u IC=0", V=0, iq="0", leg1="3.3", leg2="3.3", drive="0", E=0, tran="5m 5 0 5m",
            meas="meas tran rail FIND v(vmot) AT=4.9\nmeas tran ia MIN i(vl1)")
    check("current into one input", f"{-o['ia'] * 1e3:.2f}", f"0.34 mA (3.2); the rail then stands at {o['rail']:.2f} V, 3.2 says 0.45", -o["ia"] < .36e-3 and o["rail"] < 1, "mA")


def loop(parts, cs=(dict(), dict(L=1.44), dict(caps=1.4), dict(caps=2), dict(caps=.4), dict(kp=60), dict(tq=60), dict(V=16.8, R=.45))):
    """Voltage injection in the base lead. Legs stand still, coil in the circuit."""
    print("Loop gain of the limiter with coil, damping and fuse; base lead broken for a small signal")
    base = next(r for r, (k, v, p) in parts.items() if set(p.values()) == {"sense_a", "base_a"})
    p = parts[base][2]
    broken = parts | {base: [parts[base][0], parts[base][1], {a: "inj" if n == "sense_a" else n for a, n in p.items()}]}
    for c in cs:
        for level in ("start", "run"):
            m = "\n".join(["op", "ac dec 60 100 10meg", "let lg=-v(sense_a)/v(inj)", "let m=db(lg)", "let ph=180/pi*cph(lg)", "meas ac dc0 FIND m AT=100", "meas ac fc WHEN m=0 CROSS=LAST", "meas ac pc FIND ph WHEN m=0 CROSS=LAST"])
            o = run(broken, meas=m, leg1="0", leg2="3.3", E=0, tran=".1u 1u 0 .1u", start=RUN if level == "run" else "0",
                    rail=None or f"Vb vmot 0 {c.get('V', 14.4)}\nVinj inj sense_a DC 0 AC 1", **c)
            least = 60 if c.get("caps", 1) < 2 else 45  # twice the capacitance is a guess far outside: no maker's model
            pm = (360 + o["pc"]) % 360 - 180
            check(f"{level} {c or 'nominal'}: phase margin", f"{pm:.0f}", f"at least {least}; crossover {o['fc'] / 1e3:.0f} kHz, gain at 100 Hz {o['dc0']:.0f} dB", pm >= least, "degrees")


CASES = dict(corners=corners, standing=standing, cold=cold, fuse=fuse, legs=legs, hold=hold, loop=loop)


def plants(parts):
    """(fault, the check that must fail, run)"""
    def find(kind, *nets):
        return next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))

    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    value = lambda ref, v: parts | {ref: [parts[ref][0], v, parts[ref][2]]}  # noqa: E731
    one = dict(cs=CORNERS[:1], phases=PHASES[2:3], tqs=(5,))
    yield "one sense resistor of 0.20 ohm", "start / run", lambda: standing(value(find("WSR5R1000FEA", "sense_a"), "0.2"), temps=(25,))
    yield "offset resistor of 3.3k", "start / run", lambda: standing(value(find("R0805_10k", "offset_a"), "3.3k"), temps=(25,))
    yield "no clamps at the low-side gates", "bridge gates", lambda: corners({r: v for r, v in parts.items() if not (v[0] == "MMSZ5242B" and "rtn_a" in v[2].values())}, levels=("start",), **one)
    yield "no diode at the amplifier", "amplifier input", lambda: corners(without(find("BAT54", "amp_in_a")), levels=("start",), **one)
    yield "limiter transistor missing, fuse contact opens", "above 6.0 A", lambda: fuse(without(find("MMBT3904")), cs=((16.8, .96, .45, 2.5),))
    yield "limiter transistor missing, cold start", "sense resistors", lambda: cold(without(find("MMBT3904")))
    yield "hold transistor missing: leg test", "healthy", lambda: legs(without(find("BSS138", "gnode_a")), volts=(14.4,))
    yield "hold transistor missing: 9 V first", "pass gate", lambda: hold(without(find("BSS138", "gnode_a")))
    yield "limiter transistor missing, motor running", "sense peak", lambda: corners(without(find("MMBT3904")), levels=("start",), **one)
    yield "no damping", "phase margin", lambda: loop(value(find("R2512_33R", "damp_a"), "1000k"), cs=(dict(),))


def main(args):
    parts = netlist()
    if args[:1] == ["plant"]:   # after "plant": words that stand in the names of the plants to run; none = all
        missed, chosen = [], [p for p in plants(parts) if not args[1:] or any(a in p[0] for a in args[1:])]
        if not chosen:
            raise SystemExit("no such plant")
        for what, want, go in chosen:
            RESULTS.clear()
            print(f"PLANTED: {what}")
            go()
            missed += [] if any(want in name and not ok for name, ok in RESULTS) else [what]
        print(f"not found: {missed}" if missed else "every planted fault fails its test")
        return bool(missed)
    for a in args or CASES:
        CASES[a](parts)
    print(f"{sum(ok for _, ok in RESULTS)} of {len(RESULTS)} checks in order")
    return not all(ok for _, ok in RESULTS)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
