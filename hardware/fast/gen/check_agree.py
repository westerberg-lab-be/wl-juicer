"""Check sheet 4, both chips must agree, from KiCad's own netlist: connections, levels of every line, and the truth table with every state of both chips.

    python3 hardware/fast/gen/check_agree.py              the checks
    python3 hardware/fast/gen/check_agree.py --table      also the truth table of kicad/agree.md
    python3 hardware/fast/gen/check_agree.py --selftest   plants faults; each must be found

Levels are calculated from the resistors in the netlist and the parts of sheets 5 and 6 listed in AT_THE_CHIPS. A level between low and high
counts as "may be either": for safety as a yes, for the healthy pump as a no.
"""
import csv
import math
import re
import sys
from collections import Counter

from check_power import FAST, number, read

# Parts on sheets 5 and 6, and figures of the chips' pins: from the pin plans and check_pins.py of commit bb63e06, still in review. Only here.
AT_THE_CHIPS = dict(fpga_series=33e3, mcu_ground=10e3, run_series=1e3)
LEAK = 10e-6 + 9e-6                 # A into a permission line at 60 C: the FPGA's pin and the BAT54
RAIL, HIGH = (3.1, 3.5), 5.3        # V: a good 3.3 V; the most that passes as good 5 V
DROP = .05                          # V lost in an output of a chip at 1 mA
PART = .01                          # resistors
LOW, YES = .8, 2.0                  # SN74HCT08 [V]
# BSS138: 1 mA at 0.85 V at the least and 1.5 V at the most, 25 C [V]; at 60 C 0.94 of that, at 0 C 1.04 [V, figure 4]. Below it the current falls
# by a factor e every n x 28.7 mV at 60 C, n at most 2 [A]. Above it, for 3.6 mA: 0.15 V more [C, from 10 ohm at 2.75 V].
VTH_HOT, VTH_COLD, SLOPE, MORE = .85 * .94, 1.5 * 1.04, 2 * .0287, .15
SWITCH_PULL, SWITCH_NEEDS = 4.7e3, 1.2   # ohm at SW_GATE on sheet 1; V at which the hot SQM120P04-04L may begin to conduct (1.5 V at 25 C [V])
CHIPS = {"no": (0, 0), "yes": RAIL, "in reset or blank": None, "without supply": "off", "all pins high": (RAIL[1], RAIL[1]), "3.3 V at 5 V, all pins high": (HIGH, HIGH)}
SAYS_YES = {"yes", "all pins high", "3.3 V at 5 V, all pins high"}


def expected():
    return ["R 1k PERM_MOTOR PM_GATE", "R 10k PM_GATE GND", "R 1k PERM_READY PR_GATE", "R 10k PR_GATE GND", "R 10k RUN_A GND", "R 10k RUN_B GND", "R 10k LIGHT GND", "R 10k I_START GND",
            "U SN74HCT08 1>RUN_A 2>PM_GATE 3>DRIVE_A 4>PM_GATE 5>RUN_B 6>DRIVE_B 7>GND 8>LIGHT_OUT 9>PR_GATE 10>LIGHT 11>START_5V 12>I_START 13>I_START 14>+5V", "C 100n +5V GND",
            "R 3.3k PERM_MOTOR SWITCH_ON", "R 10k SWITCH_ON GND", "Q BSS138 1>SWITCH_ON 2>GND 3>SW_GATE",
            "TP TestPoint_5000 1>DRIVE_A", "TP TestPoint_5000 1>DRIVE_B", "TP TestPoint_5000 1>START_5V", "TP TestPoint_5000 1>PM_GATE"]


def line(ref, part):
    kind, value, p = part
    if ref[0] in "RC":
        return (ref[0], value.split()[0], *sorted(p.values()))
    return (re.match("[A-Z]+", ref)[0], kind, *sorted(f"{a}>{n}" for a, n in p.items()))


def solve(parts, sources, leaks):
    """Node voltages. sources: [(node, volts, ohms)]; leaks: {node: amperes in}. Resistors of the sheet between its nets."""
    edges = [(p["1"], p["2"], number(v)) for r, (k, v, p) in parts.items() if r[0] == "R"]
    nodes = sorted({n for a, b, _ in edges for n in (a, b)} | {s[0] for s in sources} | {"PM_GATE", "PR_GATE", "SWITCH_ON", "RUN_A", "RUN_B", "LIGHT", "I_START"})
    v = dict.fromkeys(nodes, 0.0)
    for _ in range(3000):
        before = dict(v)
        for n in nodes:
            if n == "GND":
                continue
            g, i = 1e-12, leaks.get(n, 0)
            for a, b, r in edges:
                if n in (a, b):
                    g += 1 / r
                    i += v[b if n == a else a] / r
            for node, u, r in sources:
                if node == n:
                    g += 1 / r
                    i += u / r
            v[n] = i / g
        if max(abs(v[n] - before[n]) for n in nodes) < 1e-9:
            break
    return v


def levels(parts, fpga, mcu, worst):
    """Voltages on the sheet for one state of each chip. worst "high": every tolerance lifts the line; "low": it lowers it."""
    up = worst == "high"
    tol = 1 + PART if up else 1 - PART
    grounded = {r: [k, str(number(v) * (tol if "GND" in p.values() else 2 - tol)), p] if r[0] == "R" else [k, v, p] for r, (k, v, p) in parts.items()}
    s = dict(AT_THE_CHIPS)
    src, leak = [], {}
    for lines, state, series in ((("PERM_MOTOR", "PERM_READY"), CHIPS[mcu], 1), (("RUN_A", "RUN_B", "LIGHT", "I_START"), CHIPS[fpga], s["run_series"] * (2 - tol))):
        for n in lines:
            if isinstance(state, tuple):
                src.append((n, max(state[up] - (0 if up else DROP), 0), series))
            elif state == "off":
                src.append((n, .3, 1e3))    # its input diodes hold the line near ground
    for n in ("PERM_MOTOR", "PERM_READY"):
        src.append((n, 0, s["mcu_ground"] * tol))
        if fpga in ("all pins high", "3.3 V at 5 V, all pins high"):
            src.append((n, CHIPS[fpga][1], s["fpga_series"] * (2 - tol)))
        elif up:
            leak[n] = LEAK
    return solve(grounded, src, leak)


def gate(v, a, b):
    lo = min(v.get(a, 9), v.get(b, 9))
    return "off" if lo < LOW else "ON" if lo >= YES else "?"


def bss(v):
    """The supply switch: V its gate gets from the transistor at 60 C, and whether the cold transistor is surely on."""
    amps = 1e-3 * math.exp(min(0, v - VTH_HOT) / SLOPE)
    return amps * SWITCH_PULL, v >= VTH_COLD + MORE


def ands(parts):
    p = next(p for k, v, p in parts.values() if k == "SN74HCT08")
    return {p[y]: (p[a], p[b]) for a, b, y in (("1", "2", "3"), ("4", "5", "6"), ("9", "10", "8"), ("12", "13", "11"))}


def table(parts):
    out, q = {}, next(p for k, v, p in parts.values() if k == "BSS138")["1"]
    for f in CHIPS:
        for m in CHIPS:
            hi, lo = levels(parts, f, m, "high"), levels(parts, f, m, "low")
            row = {o: "off" if gate(hi, a, b) == "off" else "ON" if gate(lo, a, b) == "ON" else "?" for o, (a, b) in ands(parts).items()}
            pull = bss(hi[q])[0]
            row["switch"] = "off" if pull < SWITCH_NEEDS / 2 else "ON" if bss(lo[q])[1] else "?"
            row["line"], row["gate"], row["at switch"] = hi["PERM_MOTOR"], hi["PM_GATE"], hi[q]
            row["low gate"], row["low switch"], row["pull"] = lo["PM_GATE"], lo[q], pull
            out[f, m] = row
    return out


def start_load(phase):
    """mA that START_5V gives to both phases, at the most: 5 V high, hot, the typical 50 ohm of the output [V: 4.3 V at 4 mA from 4.5 V]."""
    ohms = [number(v) for k, v, p in phase.values() if any(n.startswith("OFFSET") for n in p.values()) and k == "R0805_10k"]
    one = lambda drop: sum((5.13 - drop - .2 - .63) / (r * (1 - PART)) for r in ohms) * 1e3  # noqa: E731
    i = 4.0
    for _ in range(30):
        i = one(i * .05)
    return i


def faults(parts, phase, rows):
    out = []
    signals = {s for r in rows if "4" in re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"]) for s in re.split(r",\s*", r["signal"])}
    nets = {n for k, v, p in parts.values() for n in p.values()}
    out += [f"signal {n} is missing on sheet 4" for n in sorted(signals - nets)]
    out += [f"net {n}: not in signals.csv, nor a supply, nor known inside sheet 4" for n in sorted(nets - signals - {"GND", "+5V", "PM_GATE", "PR_GATE", "SWITCH_ON"})]
    have, want = Counter(line(r, v) for r, v in parts.items()), Counter((w[0], w[1], *sorted(w[2:])) for w in map(str.split, expected()))
    out += [f"missing or wrong: {' '.join(i)}" for i in (want - have)] + [f"not expected: {' '.join(i)}" for i in (have - want)]
    for (f, m), r in table(parts).items():
        both = f in SAYS_YES and m in SAYS_YES
        for o in ("DRIVE_A", "DRIVE_B", "LIGHT_OUT"):
            if not both and r[o] != "off":
                out.append(f"FPGA {f}, microcontroller {m}: {o} is {r[o]}")
            if (f, m) == ("yes", "yes") and r[o] != "ON":
                out.append(f"both say yes, but {o} is {r[o]}")
        if m not in SAYS_YES and r["switch"] != "off":
            out.append(f"FPGA {f}, microcontroller {m}: supply switch {r['switch']}, {r['at switch']:.2f} V at its transistor")
        if m == "yes" and r["switch"] != "ON":
            out.append(f"microcontroller yes: supply switch {r['switch']}")
    if start_load(phase) > 4:
        out.append(f"START_5V gives {start_load(phase):.2f} mA, more than 4")
    return out


def selftest(parts, phase, rows):
    find = lambda kind, *nets: next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    pins = lambda ref, **q: parts | {ref: [*parts[ref][:2], parts[ref][2] | {a[1:]: b for a, b in q.items()}]}  # noqa: E731
    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    u, q = find("SN74HCT08"), find("BSS138")
    k18 = {r: [k, "1.8k" if v == "2.1k" else v, p] for r, (k, v, p) in phase.items()}
    keep = AT_THE_CHIPS["fpga_series"]
    cases = [
        ("gate of phase A gets RUN_A twice", pins(u, p2="RUN_A"), phase, "microcontroller no: DRIVE_A is ON"),
        ("gate of phase B gets the permission twice", pins(u, p5="PM_GATE"), phase, "FPGA no, microcontroller yes: DRIVE_B is ON"),
        ("light without the permission", pins(u, p9="LIGHT"), phase, "microcontroller no: LIGHT_OUT is ON"),
        ("supply switch on RUN_A", pins(q, p1="RUN_A"), phase, "microcontroller no: supply switch"),
        ("lower half of the switch transistor's divider missing", without(find("R0805_10k", "SWITCH_ON", "GND")), phase, "in reset or blank: supply switch"),
        ("10 kohm at the permission missing, divider too", {r: v for r, v in without(find("R0805_10k", "PM_GATE", "GND")).items() if "SWITCH_ON" not in v[2].values() or v[0] == "BSS138"}, phase, "in reset or blank: DRIVE_A"),
        ("divider 10k / 10k", {r: [k, "10k" if v == "3.3k" else v, p] for r, (k, v, p) in parts.items()}, phase, "microcontroller yes: supply switch"),
        ("33 kohm at the FPGA only 1", None, phase, "in reset or blank: DRIVE_A"),
        ("offset resistors of 1.8 kohm", parts, k18, "START_5V gives"),
        ("PERM_MOTOR called PERMIT", {r: [k, v, {a: "PERMIT" if n == "PERM_MOTOR" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}, phase, "signal PERM_MOTOR is missing"),
    ]
    missed = []
    for name, p, ph, want in cases:
        AT_THE_CHIPS["fpga_series"] = 1e3 if p is None else keep
        hit = any(want in g for g in faults(p or parts, ph, rows))
        AT_THE_CHIPS["fpga_series"] = keep
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    print(f"{len(cases) - len(missed)} of {len(cases)} planted faults found")
    return missed


if __name__ == "__main__":
    rows = list(csv.DictReader(open(FAST / "signals.csv", newline="")))
    parts, phase = read("4"), read("3")
    bad = faults(parts, phase, rows)
    print("\n".join(bad) if bad else f"sheet 4: {len(parts)} parts, connections, levels and truth table in order; START_5V gives at most {start_load(phase):.2f} mA")
    t = table(parts)
    off = [r for (f, m), r in t.items() if m not in SAYS_YES]
    print(f"permission not given, highest: line {max(r['line'] for r in off):.2f} V, AND gate {max(r['gate'] for r in off):.2f} V, switch transistor {max(r['at switch'] for r in off):.2f} V, "
          f"which gives {max(r['pull'] for r in off) * 1e3:.1f} mV at the supply switch")
    print(f"permission given, lowest: AND gate {t['yes', 'yes']['low gate']:.2f} V, switch transistor {t['yes', 'yes']['low switch']:.2f} V")
    if "--table" in sys.argv:
        print("| FPGA | Microcontroller | DRIVE_A, DRIVE_B | Light | Supply switch | Motor current |\n|---|---|---|---|---|---|")
        for (f, m), r in t.items():
            print(f"| {f} | {m} | {r['DRIVE_A']} | {r['LIGHT_OUT']} | {r['switch']} | {'possible' if r['DRIVE_A'] != 'off' and r['switch'] != 'off' else 'none'} |")
    if "--selftest" in sys.argv:
        bad += selftest(parts, phase, rows)
    sys.exit(bool(bad))
