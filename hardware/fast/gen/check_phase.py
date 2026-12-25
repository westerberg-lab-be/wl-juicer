"""Check sheet 3, both phases, from KiCad's own netlist: names against signals.csv, every connection, both phases alike, voltages and heat.

    python3 hardware/fast/gen/check_phase.py              the checks
    python3 hardware/fast/gen/check_phase.py --table      also the voltage table of kicad/phase.md
    python3 hardware/fast/gen/check_phase.py --selftest   plants faults; each must be found

The connections are written down here a second time, by hand. The list is complete: a part that isn't in it is a fault.
KiCad's check and the comparison with the generators, for all sheets: check_power.py.
"""
import csv
import re
import sys
from collections import Counter

from check_power import FAST, number, read

SUPPLIES = {"VMOT", "+9V", "+5V", "GND"}

# Highest voltage of each net against ground. RAIL: energy pushed back by the motor lifts the rail (sim/power.py, case push, 19.5 V);
# 24.5 is the clamp at a small current and the top of its tolerance. DPASS: a fuse contact that closes (sim/phase.py, case fuse).
RAIL = 24.5
TOP = {"GND": 0, "VMOT": RAIL, "+9V": 9.5, "+5V": 5.13, "START_5V": 5.13, "VDRV": 18.9, "DOUT1": 18.9, "DOUT2": 18.9, "DIN1": 3.4, "DIN2": 3.4, "LEG1": 3.4, "LEG2": 3.4,
       "COIL1": RAIL + 1, "COIL2": RAIL + 1, "GH1": RAIL, "GH2": RAIL, "GL1": 18.9, "GL2": 18.9, "RTN": RAIL + 1, "DAMP": RAIL + 1, "FUSED": RAIL + 1, "DPASS": 31, "SENSE": 1.9,
       "GNODE": 9.5, "GPASS": 9.5, "BASE": 1, "OFFSET": 4.9, "HOLD": 9.5, "DRIVE": 5.13, "AMP_IN": 1.9, "AMP_OUT": 5.13, "AMP_FB": 1.9, "ISENSE": 2.86}
# kind: (what, V found, limit, source). "found" is a net pair or a number from the simulation
LIMITS = {
    "IRF4905": [("drain to source", "VMOT", 55, "abs. max"), ("gate to source", 12.6, 20, "abs. max; Zener 12 V")],
    "IRLZ44N": [("drain to source", "COIL1", 55, "abs. max"), ("gate to source", 12.6, 16, "abs. max; Zener 12 V")],
    "IXTH75N10L2": [("drain to source", "DPASS", 100, "abs. max"), ("gate to source", 15.4, 20, "abs. max; simulated, fuse contact closing")],
    "TC4427A": [("supply", "VDRV", 22, "abs. max; Zener 18 V"), ("inputs", "DIN1", 18, "supply, in use")],
    "BSS138": [("drain to source", "GNODE", 50, "abs. max"), ("gate to source", "HOLD", 20, "abs. max")],
    "MMBT3904": [("collector to emitter", "GNODE", 40, "abs. max")],
    "TLV9001": [("supply", "+5V", 5.5, "in use; 6 abs. max")],
    "BAT54": [("reverse", "START_5V", 30, "reverse voltage")],
}
CAPS = {"C0603_100n_50V": 50, "C0805_1u_50V": 50, "C1210_2u2_100V": 100}
# power rating at 70 C; the largest steady heat found by sim/phase.py, or calculated where noted
RATED = {"R0805_10k": .125, "R1210_47R": .5, "R2512_33R": 1, "WSL2512R4000FEA": 1}
HEAT = {("DOUT1", "GH1"): .03, ("DOUT2", "GH2"): .03, ("DOUT1", "GL1"): .27, ("DOUT2", "GL2"): .27, ("COIL1", "DAMP"): .31, ("SENSE", "GND"): .85, ("+9V", "GNODE"): .09}


def expected(x):
    """Every part of one phase: letter, kind or value, nets."""
    e = ["R 47 VMOT VDRV", "C 1u VDRV GND", "D MMSZ5248B 1>VDRV 2>GND", "U TC4427A 1>NC 2>DIN1 3>GND 4>DIN2 5>DOUT2 6>VDRV 7>DOUT1 8>NC"]
    for i in "12":
        e += [f"R 10k LEG{i} DIN{i}", f"R 1k DOUT{i} GH{i}", f"R 1k DOUT{i} GL{i}", f"D MMSZ5242B 1>VMOT 2>GH{i}", f"D MMSZ5242B 1>GL{i} 2>RTN",
              f"Q IRF4905 1>GH{i} 2>COIL{i} 3>VMOT", f"Q IRLZ44N 1>GL{i} 2>COIL{i} 3>RTN", f"TP TestPoint_5000 1>COIL{i}"]
    e += ["C 2.2u VMOT GND", "R 33 COIL1 DAMP", "C 2.2u DAMP COIL2", "F 3557-2 1>RTN 2>RTN 3>FUSED 4>FUSED", "J OSTTC022162 1>FUSED 2>DPASS",
          "Q IXTH75N10L2 1>GPASS 2>DPASS 3>SENSE", "R 0.40 SENSE GND", "R 0.40 SENSE GND", "R link DPASS SENSE", "R 1k +9V GNODE", "R 10 GNODE GPASS",
          "Q MMBT3904 1>BASE 2>GND 3>GNODE", "R 100 SENSE BASE", "R 1.8k OFFSET BASE", "D BAT54 1>START_5V 2>NC 3>OFFSET",
          "Q BSS138 1>HOLD 2>GND 3>GNODE", "Q BSS138 1>DRIVE 2>GND 3>HOLD", "R 10k +9V HOLD", "R 10k DRIVE GND",
          "R 1k SENSE AMP_IN", "D BAT54 1>GND 2>NC 3>AMP_IN", "U TLV9001 1>AMP_OUT 2>GND 3>AMP_IN 4>AMP_FB 5>+5V", "C 100n +5V GND", "R 20k AMP_OUT AMP_FB", "R 10k AMP_FB GND",
          "R 10k AMP_OUT ISENSE", "R 12k ISENSE GND", "C 100n ISENSE GND", "TP TestPoint_5000 1>SENSE", "TP TestPoint_5000 1>GPASS", "TP TestPoint_5000 1>DPASS"]
    if x == "A":
        e.append("J B4P-VH 1>COIL_A1 2>COIL_A2 3>COIL_B1 4>COIL_B2")
    return e


def short(net, x):
    """GH_A1 -> GH1, ISENSE_A_MCU -> ISENSE. A net of the other phase keeps its full name."""
    m = re.match(rf"(\w+?)_{x}([12]?)(_MCU)?$", net)
    return m[1] + m[2] if m else net


def line(ref, part, x):
    kind, value, p = part
    if ref[0] in "RC":
        a = sorted(short(n, x) for n in p.values())
        return (ref[0], value.split()[0], *a)
    letter = re.match("[A-Z]+", ref)[0]
    return (letter, kind, *sorted(f"{a}>{n if kind == 'B4P-VH' else short(n, x)}" for a, n in p.items()))


def norm(item):
    w = item.split()
    return (w[0], w[1], *sorted(w[2:]))


def phase(parts, x):
    return {r: v for r, v in parts.items() if (int(re.search(r"\d\d$", r)[0]) < 50) == (x == "A")}


def voltages(parts):
    out = []
    for x in "AB":
        for ref, (k, v, p) in sorted(phase(parts, x).items()):
            q = {a: short(n, x) for a, n in p.items()}
            if k in CAPS:
                out.append((ref, f"{v}, {q['1']} to {q['2']}", max(TOP.get(q["1"], 0), TOP.get(q["2"], 0)), CAPS[k], "rated"))
            elif k in RATED and v != "link":
                a, b = q["1"], q["2"]
                w = HEAT.get((a, b))
                if w is None:
                    w = max(TOP.get(a, 0), TOP.get(b, 0)) ** 2 / number(v) if number(v) > 500 else 0
                # both sense resistors reach their rating at 60 C in the box: allowed up to 0.85 W there
                out.append((ref, f"{v}, {a} to {b}, W", w, RATED[k] * (.85 if k.startswith("WSL") else .75), "heat; rating in the box"))
            elif k in LIMITS:
                out += [(ref, f"{k}, {what}", TOP[u] if isinstance(u, str) else u, lim, src) for what, u, lim, src in LIMITS[k]]
            elif k not in ("OSTTC022162", "TestPoint_5000", "MMSZ5242B", "MMSZ5248B", "3557-2", "B4P-VH") and v != "link":
                out.append((ref, f"{k}: no limit listed", 1, 0, ""))
    return out


def faults(parts, rows):
    out = []
    signals = {s for r in rows if "3" in re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"]) for s in re.split(r",\s*", r["signal"])}
    nets = {n for k, v, p in parts.values() for n in p.values()}
    out += [f"signal {n} is missing on sheet 3" for n in sorted(signals - nets)]
    inside = {f"{re.sub('[12]$', '', n)}_{x}{n[-1] if n[-1] in '12' else ''}" for n in TOP for x in "AB"} - {"ISENSE_A", "ISENSE_B"}
    out += [f"net {n}: not in signals.csv, nor a supply, nor known inside sheet 3" for n in sorted(nets - signals - SUPPLIES - inside - {"NC"})]
    for x in "AB":
        have, want = Counter(line(r, v, x) for r, v in phase(parts, x).items()), Counter(map(norm, expected(x)))
        out += [f"phase {x}, missing or wrong: {' '.join(i)}" for i in (want - have)] + [f"phase {x}, not expected: {' '.join(i)}" for i in (have - want)]
    r = {x: {(short(p["1"], x), short(p["2"], x)): number(v) for k, v, p in phase(parts, x).values() if k == "R0805_10k"} for x in "AB"}
    for x in "AB":
        q = r[x]
        try:
            top = 5.25 * q["ISENSE", "GND"] / (q["ISENSE", "GND"] + q["AMP_OUT", "ISENSE"])
            gain = .2 * (1 + q["AMP_OUT", "AMP_FB"] / q["AMP_FB", "GND"]) * q["ISENSE", "GND"] / (q["ISENSE", "GND"] + q["AMP_OUT", "ISENSE"])
        except KeyError as e:
            out.append(f"phase {x}: no resistor at {e}")
            continue
        if top > 3 or abs(gain - .3273) > .001:
            out.append(f"phase {x}: reading {top:.2f} V at most, {gain:.4f} V per ampere; wanted 3.0 and 0.3273")
    out += [f"{ref} {what}: {u:.2f} above {lim:.2f}" for ref, what, u, lim, src in voltages(parts) if u > lim]
    return out


def selftest(parts, rows):
    find = lambda kind, *nets: next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    pins = lambda ref, **q: parts | {ref: [*parts[ref][:2], parts[ref][2] | {a[1:]: b for a, b in q.items()}]}  # noqa: E731
    value = lambda ref, v: parts | {ref: [parts[ref][0], v, parts[ref][2]]}  # noqa: E731
    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    cases = [
        ("START_5V called RUN_START", {r: [k, v, {a: "RUN_START" if n == "START_5V" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}, "signal START_5V is missing"),
        ("sense resistors of phase A on phase B's node", pins(find("WSL2512R4000FEA", "SENSE_A"), p1="SENSE_B"), "phase A, missing or wrong: R 0.40"),
        ("drain and source of the pass transistor swapped", pins(find("IXTH75N10L2", "GPASS_B"), p2="SENSE_B", p3="DPASS_B"), "IXTH75N10L2"),
        ("gate clamp to ground instead of the return", pins(find("MMSZ5242B", "GL_A1", "RTN_A"), p2="GND"), "MMSZ5242B 1>GL1"),
        ("fuse behind the 1 ohm's terminal", pins(find("3557-2", "RTN_B"), p1="FUSED_B"), "3557-2"),
        ("10 kohm at a driver input missing", without(find("R0805_10k", "LEG_B2")), "R 10k DIN2 LEG2"),
        ("hold transistor driven by DRIVE itself", pins(find("BSS138", "GNODE_A"), p1="DRIVE_A"), "BSS138"),
        ("coil ends of phase B swapped at the plug", pins(find("B4P-VH"), p3="COIL_B2", p4="COIL_B1"), "B4P-VH"),
        ("offset resistor of phase B 2.15 kohm", value(find("R0805_10k", "OFFSET_B"), "2.15k"), "R 1.8k"),
        ("reading divider without its lower resistor's value: 18k", value(find("R0805_10k", "ISENSE_A_MCU", "GND"), "18k"), "wanted 3.0"),
        ("gate resistor of the low side in 0805", {r: ["R0805_10k" if v[0] == "R1210_47R" and "GL_A1" in v[2].values() else v[0], *v[1:]] for r, v in parts.items()}, "0.27 above"),
        ("an extra part", parts | {"R349": ["R0805_10k", "1k", {"1": "GPASS_A", "2": "GND"}]}, "not expected"),
    ]
    missed = [name for name, p, want in cases if not any(want in g for g in faults(p, rows))]
    for name, *_ in cases:
        print(f"  {'MISSED' if name in missed else 'found '} {name}")
    print(f"{len(cases) - len(missed)} of {len(cases)} planted faults found")
    return missed


if __name__ == "__main__":
    rows = list(csv.DictReader(open(FAST / "signals.csv", newline="")))
    parts = read("3")
    bad = faults(parts, rows)
    print("\n".join(bad) if bad else f"sheet 3: {len(parts)} parts, both phases connected as listed, names, reading, voltages and heat in order")
    if "--table" in sys.argv:
        seen = {}
        for ref, what, u, lim, src in voltages(parts):
            seen.setdefault((what, round(u, 2), round(lim, 2), src), []).append(ref)
        for (what, u, lim, src), refs in seen.items():
            print(f"| {', '.join(refs)} | {what} | {u:g} | {lim:g} ({src}) |")
    if "--selftest" in sys.argv:
        bad += selftest(parts, rows)
    sys.exit(bool(bad))
