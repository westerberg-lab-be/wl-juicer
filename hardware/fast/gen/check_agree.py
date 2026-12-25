"""Check sheet 4, both chips must agree, from KiCad's own netlist: connections, levels of every line, and the truth table with every state of both chips.

    python3 hardware/fast/gen/check_agree.py              the checks
    python3 hardware/fast/gen/check_agree.py --table      also the truth table of kicad/agree.md
    python3 hardware/fast/gen/check_agree.py --reach      also the inputs of each chip that the other one alone can move
    python3 hardware/fast/gen/check_agree.py --selftest   plants faults; each must be found

Levels are calculated from the resistors of sheets 4, 5 and 6 in the netlist, with every pin of both chips. A broken chip may also drive the
pins that are its inputs. A level between low and high counts as "may be either": for safety as a yes, for the healthy pump as a no.
"""
import csv
import math
import re
import sys
from collections import Counter

import numpy as np

from check_power import FAST, number, read

LEAK = 10e-6 + 9e-6                 # A into a permission line at 60 C: the FPGA's pin and the BAT54
RAIL, HIGH = (3.1, 3.5), 5.3        # V: a good 3.3 V; the most that passes as good 5 V
DROP = .05                          # V lost in an output of a chip at 1 mA
PART = .01                          # resistors
LOW, YES = .8, 2.0                  # SN74HCT08 [V]
# BSS138: 1 mA at 0.85 V at the least and 1.5 V at the most, 25 C [V]; at 60 C 0.94 of that, at 0 C 1.04 [V, figure 4]. Below 1 mA the sheet gives
# no curve. A factor e every 158 mV goes through the figures of the independent review, whose model takes the sheet's lowest gain (90 uA at 0.42 V;
# a typical part has 4 uA). For 3.6 mA: 0.15 V more [C, from 10 ohm at 2.75 V].
VTH_HOT, VTH_COLD, SLOPE, MORE = .85 * .94, 1.5 * 1.04, .158, .15
SWITCH_PULL, SWITCH_NEEDS = 4.7e3, 1.2   # ohm at SW_GATE on sheet 1; V at which the hot SQM120P04-04L may begin to conduct (1.5 V at 25 C [V])
CHIPS = {"no": (0, 0), "yes": RAIL, "in reset or blank": None, "without supply": None, "all pins high": (RAIL[1], RAIL[1]), "3.3 V at 5 V, all pins high": (HIGH, HIGH)}
FPGA, MCU, ANYTHING = "LCMXO2-1200HC", "STM32G081RBT6", {"all pins high", "3.3 V at 5 V, all pins high"}
ANSWER = {FPGA: {"RUN_A_F", "RUN_B_F", "LIGHT_F", "I_START_F"}, MCU: {"PERM_MOTOR", "PERM_READY"}}  # what "yes" and "no" set
# what a chip drives in use besides its answer: either level, so the worse one
OTHER = {FPGA: {"HEARTBEAT_F", "READY_F", "FRAME_F", "ACCEPTED_F", "LEG_A1", "LEG_A2", "LEG_B1", "LEG_B2"}, MCU: {"NUMBER", "STATUS_TX", "RESTART_GATE", "TONE", "MEM_CS", "MEM_SCK", "MEM_MOSI"}}
FIXED = {"GND": 0, "NC": 0, "+5V": 5, "+5V_PORTS": 5, "+9V": 9, "VMOT": 16.8, "VBUS": 16.8}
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


def solve(parts, sources, leaks, fixed):
    """Node voltages. sources: [(node, volts, ohms)]; leaks: {node: amperes in}; fixed: {supply: volts}. All resistors of `parts`."""
    edges = [(p["1"], p["2"], number(v)) for r, (k, v, p) in parts.items() if r[0] == "R"]
    nodes = sorted({n for _, _, p in parts.values() for n in p.values()})
    at = {n: i for i, n in enumerate(n for n in nodes if n not in fixed)}
    g, i = np.eye(len(at)) * 1e-12, np.zeros(len(at))
    for a, b, r in edges:
        for x, y in ((a, b), (b, a)):
            if x in at:
                g[at[x], at[x]] += 1 / r
                if y in at:
                    g[at[x], at[y]] -= 1 / r
                else:
                    i[at[x]] += fixed[y] / r
    for n, u, r in sources:
        g[at[n], at[n]] += 1 / r
        i[at[n]] += u / r
    for n in set(leaks) & set(at):
        i[at[n]] += leaks[n]
    return dict(zip(at, np.linalg.solve(g, i))) | fixed


def supplies(f=3.3, m=3.3):
    return FIXED | {"+3V3_FPGA": f, "+3V3_MCU": m, "VREF": m}


def pins(parts, kind):
    return {n for n in next(p for k, v, p in parts.values() if k == kind).values() if n not in supplies() and not n.startswith("CLOCK")}


def levels(parts, fpga, mcu, worst):
    """Voltages for one state of each chip. worst "high": every tolerance lifts the lines, and pins that may be either are high; "low": the opposite."""
    up = worst == "high"
    tol = 1 + PART if up else 1 - PART
    parts = {r: [k, str(number(v) * (tol if "GND" in p.values() else 2 - tol)), p] for r, (k, v, p) in parts.items() if r[0] == "R"} | {r: v for r, v in parts.items() if r[0] != "R"}
    src = []
    for kind, name in ((FPGA, fpga), (MCU, mcu)):
        state = CHIPS[name]
        if name in ANYTHING:  # also the pins that should be inputs
            src += [(n, state[up], 1) for n in pins(parts, kind)]
        elif state:
            src += [(n, max(state[up] - (0 if up else DROP), 0), 1) for n in ANSWER[kind] & pins(parts, kind)] + [(n, RAIL[1] * up, 1) for n in OTHER[kind] & pins(parts, kind)]
    leak = dict.fromkeys(("PERM_MOTOR", "PERM_READY"), LEAK) if up and fpga not in ANYTHING else {}  # the leak is that chip's own pin
    return solve(parts, src, leak, supplies(*(HIGH if "at 5 V" in name else RAIL[up] for name in (fpga, mcu))))


def reach(parts, by, to):
    """Every line on which the chip `by` alone can move an input of the chip `to`: V there with all pins of `by` low, and high; `to` drives nothing."""
    out = {}
    for level in (0, 3.3):
        v = solve(parts, [(n, level, 1) for n in pins(parts, by)], {}, supplies())
        for n in pins(parts, to) - OTHER[to] - ANSWER[to]:
            out.setdefault(n, []).append(v.get(n, 0))
    return {n: v for n, v in sorted(out.items()) if v[1] - v[0] > .3}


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
    out, q = {}, next(p for k, v, p in parts.values() if k == "BSS138" and "SW_GATE" in p.values())["1"]
    for f in CHIPS:
        for m in CHIPS:
            hi, lo = levels(parts, f, m, "high"), levels(parts, f, m, "low")
            row = {o: "off" if gate(hi, a, b) == "off" else "ON" if gate(lo, a, b) == "ON" else "?" for o, (a, b) in ands(parts).items()}
            pull = bss(hi[q])[0]
            row["switch"] = "off" if pull < SWITCH_NEEDS / 2 else "ON" if bss(lo[q])[1] else "?"
            row["line"], row["gate"], row["light"], row["at switch"] = hi["PERM_MOTOR"], hi["PM_GATE"], hi["PR_GATE"], hi[q]
            row["run"] = max(hi[n] for n in ("RUN_A", "RUN_B", "LIGHT"))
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


def faults(all_parts, phase, rows):
    out, parts = [], {r: v for r, v in all_parts.items() if re.search(r"\d", r)[0] == "4"}
    signals = {s for r in rows if "4" in re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"]) for s in re.split(r",\s*", r["signal"])}
    nets = {n for k, v, p in parts.values() for n in p.values()}
    out += [f"signal {n} is missing on sheet 4" for n in sorted(signals - nets)]
    out += [f"net {n}: not in signals.csv, nor a supply, nor known inside sheet 4" for n in sorted(nets - signals - {"GND", "+5V", "PM_GATE", "PR_GATE", "SWITCH_ON"})]
    have, want = Counter(line(r, v) for r, v in parts.items()), Counter((w[0], w[1], *sorted(w[2:])) for w in map(str.split, expected()))
    out += [f"missing or wrong: {' '.join(i)}" for i in (want - have)] + [f"not expected: {' '.join(i)}" for i in (have - want)]
    for (f, m), r in table(all_parts).items():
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
        if m not in SAYS_YES and max(r["gate"], r["light"]) > LOW or f not in SAYS_YES and r["run"] > LOW:
            out.append(f"FPGA {f}, microcontroller {m}: a line without its yes is above {LOW} V: run or light {r['run']:.2f}, permission {max(r['gate'], r['light']):.2f}")
    if start_load(phase) > 4:
        out.append(f"START_5V gives {start_load(phase):.2f} mA, more than 4")
    return out


def selftest(parts, phase, rows):
    find = lambda kind, *nets: next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    put = lambda ref, **q: parts | {ref: [*parts[ref][:2], parts[ref][2] | {a[1:]: b for a, b in q.items()}]}  # noqa: E731
    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    u, q = find("SN74HCT08"), find("BSS138", "SW_GATE")
    k18 = {r: [k, "1.8k" if v == "2.1k" else v, p] for r, (k, v, p) in phase.items()}
    value = lambda ref, v: parts | {ref: [parts[ref][0], v, parts[ref][2]]}  # noqa: E731
    cases = [
        ("gate of phase A gets RUN_A twice", put(u, p2="RUN_A"), phase, "microcontroller no: DRIVE_A is ON"),
        ("gate of phase B gets the permission twice", put(u, p5="PM_GATE"), phase, "FPGA no, microcontroller yes: DRIVE_B is ON"),
        ("light without the permission", put(u, p9="LIGHT"), phase, "microcontroller no: LIGHT_OUT is ON"),
        ("supply switch on RUN_A", put(q, p1="RUN_A"), phase, "microcontroller no: supply switch"),
        ("lower half of the switch transistor's divider missing", without(find("R0805_10k", "SWITCH_ON", "GND")), phase, "in reset or blank: supply switch"),
        ("10 kohm at the permission missing, divider too", {r: v for r, v in parts.items() if not (r[0] == "R" and ({"PM_GATE", "GND"} == set(v[2].values()) or "SWITCH_ON" in v[2].values()))}, phase, "in reset or blank: DRIVE_A"),
        ("divider 10k / 10k", value(find("R0805_10k", "PERM_MOTOR", "SWITCH_ON"), "10k"), phase, "microcontroller yes: supply switch"),
        ("33 kohm at the FPGA only 1", value(find("R0805_10k", "PERM_MOTOR", "PERM_MOTOR_F"), "1k"), phase, "in reset or blank: DRIVE_A"),
        ("68 kohm at RUN_A only 1", value(find("R0805_10k", "RUN_A", "RUN_A_M"), "1k"), phase, "FPGA in reset or blank, microcontroller all pins high: DRIVE_A"),
        ("68 kohm at LIGHT only 47", value(find("R0805_10k", "LIGHT", "LIGHT_M"), "47k"), phase, "FPGA in reset or blank, microcontroller 3.3 V at 5 V, all pins high: LIGHT_OUT"),
        ("offset resistors of 1.8 kohm", parts, k18, "START_5V gives"),
        ("PERM_MOTOR called PERMIT", {r: [k, v, {a: "PERMIT" if n == "PERM_MOTOR" and re.search(r"\d", r)[0] == "4" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}, phase, "signal PERM_MOTOR is missing"),
    ]
    missed = []
    for name, p, ph, want in cases:
        hit = any(want in g for g in faults(p, ph, rows))
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    print(f"{len(cases) - len(missed)} of {len(cases)} planted faults found")
    return missed


if __name__ == "__main__":
    rows = list(csv.DictReader(open(FAST / "signals.csv", newline="")))
    parts, phase = read("4-9"), read("3")
    bad = faults(parts, phase, rows)
    print("\n".join(bad) if bad else f"sheet 4: {sum(re.search("[0-9]", r)[0] == "4" for r in parts)} parts, connections, levels and truth table in order; START_5V gives at most {start_load(phase):.2f} mA")
    t = table(parts)
    off = [r for (f, m), r in t.items() if m not in SAYS_YES]
    print(f"permission not given, highest: line {max(r['line'] for r in off):.2f} V, AND gate {max(r['gate'] for r in off):.2f} V, switch transistor {max(r['at switch'] for r in off):.2f} V, "
          f"which gives {max(r['pull'] for r in off) * 1e3:.1f} mV at the supply switch")
    print(f"permission given, lowest: AND gate {t['yes', 'yes']['low gate']:.2f} V, switch transistor {t['yes', 'yes']['low switch']:.2f} V")
    print(f"FPGA doesn't say yes, microcontroller drives any pin it has: 'run' and light at most {max(r['run'] for (f, m), r in t.items() if f not in SAYS_YES):.2f} V")
    if "--reach" in sys.argv:
        for by, to, who in ((MCU, FPGA, "microcontroller"), (FPGA, MCU, "FPGA")):
            print(f"Inputs of the other chip that the {who} alone can move, V there with its pins low / high")
            print("\n".join(f"  {n}: {a:.2f} / {b:.2f}" for n, (a, b) in reach(parts, by, to).items()))
    if "--table" in sys.argv:
        print("| FPGA | Microcontroller | DRIVE_A, DRIVE_B | Light | Supply switch | Motor current |\n|---|---|---|---|---|---|")
        for (f, m), r in t.items():
            print(f"| {f} | {m} | {r['DRIVE_A']} | {r['LIGHT_OUT']} | {r['switch']} | {'possible' if r['DRIVE_A'] != 'off' and r['switch'] != 'off' else 'none'} |")
    if "--selftest" in sys.argv:
        bad += selftest(parts, phase, rows)
    sys.exit(bool(bad))
