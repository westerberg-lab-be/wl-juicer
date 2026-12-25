"""Check sheets 1 and 2 from KiCad's own netlist: names against signals.csv, connections, dividers, and the voltage on every part at 16.8 V.

    python3 hardware/fast/gen/check_power.py              the checks
    python3 hardware/fast/gen/check_power.py --table      also the voltage table of kicad/power.md
    python3 hardware/fast/gen/check_power.py --selftest   plants faults; each must be found

The expected connections are written down here a second time, by hand, and not taken from the generators.
The generators must also give exactly the files in the repository, and KiCad's electrical check must be empty.
"""
import csv
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAST = HERE.parent
sys.path.insert(0, str(HERE.parents[1] / "gen"))
from check_juicer_netlist import parse_netlist  # noqa: E402

SUPPLIES = {"GND": {1, 2}, "VBUS": {1, 2}, "VMOT": {1}, "+5V": {1, 2}, "+5V_PORTS": {2}, "+9V": {2}, "+3V3_FPGA": {2}, "+3V3_MCU": {2}}
INSIDE = {1: {"PACK_A", "PACK_B", "VPACKS", "GATE_A", "GATE_B", "GATE_MAIN", "GATE_SW", "SLOPE_MAIN", "SLOPE_SW", "VMOT_SW", "IMOT_RAW"}, 2: {"V5_ADJ", "V5P_ADJ", "V9_FB"}}

# Highest steady voltage of each net with a full pack, 16.8 V, everything whole; 5 V at the top of its tolerance.
TOP = {"GND": 0, "PACK_A": 16.8, "PACK_B": 16.8, "VPACKS": 16.8, "VBUS": 16.8, "VMOT_SW": 16.8, "VMOT": 16.8, "PWR_BTN": 16.8, "SW_GATE": 16.8,
       "GATE_A": 16.8, "GATE_B": 16.8, "GATE_MAIN": 16.8, "GATE_SW": 16.8, "SLOPE_MAIN": 16.8, "SLOPE_SW": 16.8, "+9V": 9.5, "+5V": 5.13, "+5V_PORTS": 5.13, "+3V3_FPGA": 3.4, "+3V3_MCU": 3.4, "V5_ADJ": 1.24, "V5P_ADJ": 1.24, "V9_FB": 1.2,
       "IMOT_RAW": 5.13, "IMOT": 2.86, "V3F_SENSE": 1.86, "V5_SENSE": .86, "V9_SENSE": 1.67, "VBUS_SENSE": 2.95, "VMOT_SENSE": 1.53, "VPACK_A": 2.6, "VPACK_B": 2.6}
# kind: list of (what, pin, other pin or None for ground, limit in V, source). Two-pin parts: pin 1 to pin 2.
LIMITS = {
    "SQM120P04-04L": [("drain to source", "2", "3", 40, "abs. max"), ("gate to source", "1", "3", 20, "abs. max; Zener 12 V, LTC4414 9 V")],
    "LTC4414": [("VIN", "7", None, 36, "in use; 40 abs. max"), ("SENSE", "6", None, 36, "in use; 40 abs. max")],
    "SMCJ20A": [("stand-off", "1", "2", 20, "stand-off voltage")],
    "BAT54": [("reverse", "3", "1", 30, "reverse voltage")],
    "INA180A2": [("inputs", "3", None, 26, "abs. max"), ("supply", "5", None, 5.5, "in use; 6 abs. max")],
    "TPS7A4501": [("input", "2", None, 20, "abs. max"), ("input to output", "2", "4", 20, "abs. max"), ("~SHDN", "1", None, 20, "abs. max")],
    "TPS7A4533": [("input", "2", None, 20, "abs. max"), ("~SHDN", "1", None, 20, "abs. max")],
    "TPS7A4901": [("input", "8", None, 35, "in use; 36 abs. max"), ("EN", "5", None, 35, "in use"), ("output", "1", None, 33, "abs. max")],
}
CAPS = {"C0603_100n_50V": 50, "C0805_1u_50V": 50, "C1210_10u_50V": 50, "C1210_2u2_100V": 100, "C0805_10u_25V": 25, "C_2200u_35V": 35, "C_470u_35V": 35}
POWER = {"R0805_10k": (150, .125), "R2512_1k": (200, 1), "WSL2512_5m": (None, 2)}
# readings: net -> (measured net, highest voltage there, smallest resistance to it)
READS = {"VPACK_A": ("PACK_A", 16.8, 100e3), "VPACK_B": ("PACK_B", 16.8, 100e3), "VBUS_SENSE": ("VBUS", 16.8, 0), "VMOT_SENSE": ("VMOT", 24, 0),
         "IMOT": ("IMOT_RAW", 5.25, 0), "V3F_SENSE": ("+3V3_FPGA", 5.25, 0), "V5_SENSE": ("+5V", 16.8, 0), "V9_SENSE": ("+9V", 16.8, 0)}


def expected():
    """Connections that must be there: 'letter kind-or-value pin>net ...'; for R and C: 'letter net net value count'."""
    e = []
    for p in "AB":
        e += [f"J OSTTC022162 1>PACK_{p} 2>GND", f"D SMCJ20A 1>PACK_{p} 2>GND", f"C PACK_{p} GND 1u",
              f"U LTC4414 2>GND 3>GND 6>VPACKS 7>PACK_{p} 8>GATE_{p}", f"Q SQM120P04-04L 1>GATE_{p} 2>PACK_{p} 3>VPACKS"]
    for src, g, n, d, slow in (("VPACKS", "GATE_MAIN", "PWR_BTN", "VBUS", "120k"), ("VBUS", "GATE_SW", "SW_GATE", "VMOT_SW", "22k")):
        e += [f"Q SQM120P04-04L 1>{g} 2>{d} 3>{src}", f"D BAT54 1>{n} 3>{g}", f"D MMSZ5242B 1>{src} 2>{g}", f"R {src} {n} 4.7k", f"R {src} {g} 220k",
              f"C {d} SLOPE_{g[5:]} 220n", f"C SLOPE_{g[5:]} {g} 220n", f"R {n} {g} {slow}"]
    e += ["C VPACKS GATE_MAIN 1u 2", "C VBUS GND 2200u", "R VMOT_SW VMOT 0.005", "U INA180A2 2>GND 3>VMOT_SW 4>VMOT 5>+5V 1>IMOT_RAW", "C VMOT GND 470u",
          "D SMCJ20A 1>VMOT 2>GND", "R VMOT GND 1k", "U TPS7A4501 1>VBUS 2>VBUS 3>GND 4>+5V 5>V5_ADJ 6>GND", "U TPS7A4501 1>VBUS 2>VBUS 3>GND 4>+5V_PORTS 5>V5P_ADJ 6>GND",
          "R +5V V5_ADJ 3.09k", "R V5_ADJ GND 1.00k", "R +5V_PORTS V5P_ADJ 3.09k", "R V5P_ADJ GND 1.00k", "C +5V_PORTS GND 10u 2",
          "U TPS7A4901 1>+9V 2>V9_FB 4>GND 5>VBUS 8>VBUS 9>GND", "D BAT54 1>+9V 3>VBUS"]
    for r in ("+3V3_FPGA", "+3V3_MCU"):
        e += [f"U TPS7A4533 1>+5V 2>+5V 3>GND 4>{r} 5>{r} 6>GND", f"C {r} GND 10u 2"]
    for r in ("VBUS", "VMOT", "+9V", "+5V", "+5V_PORTS", "+3V3_FPGA", "+3V3_MCU"):
        e.append(f"TP TestPoint_5000 1>{r}")
    return e


def number(v):
    m = re.match(r"([\d.]+)([kun]?)", v)
    return float(m[1]) * {"k": 1e3, "u": 1e-6, "n": 1e-9, "": 1}[m[2]]


def read(sheets="12"):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "fast.net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", f, FAST / "kicad/fast.kicad_sch"], check=True, capture_output=True)
        n = parse_netlist(f)
    parts = {}
    for (ref, pin), net in n.pin_nets().items():
        if re.match(rf"[A-Z]+[{sheets}]\d\d$", ref):
            parts.setdefault(ref, [n._lib[ref].split(":")[1], n.value_of(ref), {}])[2][pin] = "NC" if net.startswith("unconnected") else net
    return parts


def sheet(ref):
    return int(re.search(r"\d", ref)[0])


def ok(item, parts):
    w = item.split()
    if w[0] in "RC":
        want = int(w[4]) if len(w) > 4 else 1
        return sum(r[0] == w[0] and {p["1"], p["2"]} == {w[1], w[2]} and v.split()[0] == w[3] for r, (k, v, p) in parts.items()) == want
    pins = dict(x.split(">") for x in w[2:])
    return any(k == w[1] and all(p.get(a) == b for a, b in pins.items()) for r, (k, v, p) in parts.items())


def voltages(parts):
    """(ref, what, volts, limit, source) for every part, from the netlist."""
    out = []
    for ref, (k, v, p) in sorted(parts.items(), key=lambda x: (sheet(x[0]), x[0])):
        top = lambda pin: TOP.get(p[pin], 0)  # noqa: E731
        if k in CAPS:
            # across a gate network the voltage can't exceed the higher of its ends
            out.append((ref, f"{v}, {p['1']} to {p['2']}", max(top("1"), top("2")), CAPS[k], "rated"))
        elif k in POWER:
            # a resistor at a gate or button node may have the whole voltage across it for a moment
            u = 0 if k == "WSL2512_5m" else abs(top("1") - top("2")) if "SENSE" in p["1"] + p["2"] else max(top("1"), top("2"))
            if POWER[k][0]:
                out.append((ref, f"{v}, {p['1']} to {p['2']}, at most {u * u / number(v) * 1e3:.0f} mW of {POWER[k][1] * 1e3:.0f}", u, POWER[k][0], "rated"))
                if u * u / number(v) > .5 * POWER[k][1]:
                    out.append((ref, "power above half its rating", u * u / number(v), 0, "power"))
        elif k in LIMITS:
            for what, a, b, lim, src in LIMITS[k]:
                u = max(top(a), top(b) if b else 0)
                if what == "gate to source":
                    u = 9 if p["1"] in ("GATE_A", "GATE_B") else 12.6
                if what == "input to output":
                    u = top(a)  # with the output shorted
                out.append((ref, f"{k}, {what}, {p[a]}", u, lim, src))
        elif k not in ("OSTTC022162", "TestPoint_5000", "MMSZ5242B"):
            out.append((ref, f"{k}: no limit listed", 1, 0, ""))
    return out


# Their divider stands on sheet 6, where check_chips.py checks it. Sheet 2 has the supply itself instead.
DIVIDED_ON_6 = {"V5P_SENSE": "+5V_PORTS"}


def faults(parts, rows):
    out = []
    signals = {}
    for r in rows:
        for name in re.split(r",\s*", r["signal"]):
            signals.setdefault(name, set()).update(int(s) for s in re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"]))
    nets = {}
    for ref, (k, v, p) in parts.items():
        for n in p.values():
            nets.setdefault(n, set()).add(sheet(ref))
    for s in (1, 2):
        for name in sorted(n for n, on in signals.items() if s in on):
            if s not in nets.get(DIVIDED_ON_6.get(name, name), ()):
                out.append(f"signal {name} is missing on sheet {s}")
    for name, on in sorted(nets.items()):
        allowed = signals.get(name) or SUPPLIES.get(name) or next(({s} for s, ns in INSIDE.items() if name in ns), None)
        if name != "NC" and (allowed is None or not on <= allowed):
            out.append(f"net {name} on sheet {sorted(on)}: not in signals.csv, nor a supply, nor known inside that sheet")
    for item in expected():
        if not ok(item, parts):
            out.append(f"connection missing or wrong: {item}")
    for net, (src, top, least) in READS.items():
        rs = {frozenset((p["1"], p["2"])): v.split()[0] for r, (k, v, p) in parts.items() if r[0] == "R"}
        a, b = rs.get(frozenset((src, net))), rs.get(frozenset((net, "GND")))
        if not (a and b):
            out.append(f"{net}: no divider")
            continue
        u = top * number(b) / (number(a) + number(b))
        if u > 3.0:
            out.append(f"{net}: {u:.2f} V at {top} V, more than 3.0")
        if number(a) < least:
            out.append(f"{net}: only {a} to {src}")
    for ref, what, u, lim, src in voltages(parts):
        if u > lim:
            out.append(f"{ref} {what}: {u:.1f} above {lim}")
    return out


def drawing_faults():
    """KiCad's electrical check, and whether the generators give the files in the repository."""
    out = []
    names = sorted(f.name for f in (FAST / "kicad").glob("*.kicad_sch"))
    drawn = {n[0] for n in names}
    waiting = {s for r in csv.DictReader(open(FAST / "signals.csv", newline="")) if not set(re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"])) <= drawn
               for s in re.split(r",\s*", r["signal"])}  # their other end isn't drawn yet
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "erc.json"
        subprocess.run(["kicad-cli", "sch", "erc", "--severity-all", "--format", "json", "-o", f, FAST / "kicad/fast.kicad_sch"], check=True, capture_output=True)
        out += [f"KiCad: {v['type']}, {v['description']}" for s in json.loads(f.read_text())["sheets"] for v in s["violations"]
                if not (v["type"] == "isolated_pin_label" and all(re.findall(r"'([^']+)'", i["description"])[:1] and re.findall(r"'([^']+)'", i["description"])[0] in waiting for i in v["items"]))]
        import gen_top
        import sheetlib
        there = {n: (FAST / "kicad" / n).read_text() for n in names}
        sheetlib.KICAD, lib = Path(d), sheetlib.K.LOCAL_SYMDIR
        try:
            gen_top.main()
        finally:
            sheetlib.KICAD = lib
        out += [f"{n} isn't what the generator writes" for n in names if there[n] != (Path(d) / n).read_text()]
    return out


def selftest(parts, rows):
    def find(kind, *nets):
        return next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))

    def with_pins(ref, **pins):
        k, v, p = parts[ref]
        return parts | {ref: [k, v, p | {a[1:]: b for a, b in pins.items()}]}

    def with_value(ref, value):
        return parts | {ref: [parts[ref][0], value, parts[ref][2]]}

    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    renamed = {r: [k, v, {a: "PWR_BUTTON" if n == "PWR_BTN" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}
    u5, u33 = find("TPS7A4501", "+5V"), find("TPS7A4533", "+3V3_MCU")
    cases = [
        ("PWR_BTN spelt PWR_BUTTON", renamed, "signal PWR_BTN is missing"),
        ("the same, seen as an unknown net", renamed, "net PWR_BUTTON"),
        ("drain and source of the main switch swapped", with_pins(find("SQM120P04-04L", "GATE_MAIN"), p2="VPACKS", p3="VBUS"), "Q SQM120P04-04L 1>GATE_MAIN"),
        ("3.3 V of the microcontroller made from VBUS", with_pins(u33, p1="VBUS", p2="VBUS"), "4>+3V3_MCU"),
        ("clamp of the rail the wrong way round", with_pins(find("SMCJ20A", "VMOT"), p1="GND", p2="VMOT"), "D SMCJ20A 1>VMOT"),
        ("SENSE of the shunt amplifier swapped", with_pins(find("INA180A2"), p3="VMOT", p4="VMOT_SW"), "INA180A2"),
        ("5 V regulator behind the supply switch", with_pins(u5, p2="VMOT"), "TPS7A4501"),
        ("fiber ports on the chips' 5 V", {r: [k, v, {a: "+5V" if n == "+5V_PORTS" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}, "4>+5V_PORTS"),
        ("the ports' 5 V, which sheet 6 reads, not there", {r: [k, v, {a: "+5V" if n == "+5V_PORTS" else n for a, n in p.items()}] for r, (k, v, p) in parts.items()}, "V5P_SENSE is missing"),
        ("small divider at pack A", with_value(find("R0805_10k", "PACK_A"), "47k"), "VPACK_A"),
        ("VBUS divider with 12k below", with_value(next(r for r, (k, v, p) in parts.items() if k == "R0805_10k" and set(p.values()) == {"VBUS_SENSE", "GND"}), "12k"), "more than 3.0"),
        ("BAT54 of the supply switch missing", without(find("BAT54", "GATE_SW")), "D BAT54 1>SW_GATE"),
        ("25 V capacitor swapped for one of 6.3 V at 9 V", None, "above 6.3"),
        ("1 kohm bleeder as a 0805", parts | {find("R2512_1k"): ["R0805_10k", "1k", parts[find("R2512_1k")][2]]}, "power above half"),
    ]
    missed = []
    for name, p, want in cases:
        if p is None:
            CAPS["C1210_2u2_100V"], keep = 6.3, CAPS["C1210_2u2_100V"]
            got = faults(parts, rows)
            CAPS["C1210_2u2_100V"] = keep
        else:
            got = faults(p, rows)
        hit = any(want in g for g in got)
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    print(f"{len(cases) - len(missed)} of {len(cases)} planted faults found")
    return missed


if __name__ == "__main__":
    rows = list(csv.DictReader(open(FAST / "signals.csv", newline="")))
    parts = read()
    bad = faults(parts, rows) + drawing_faults()
    print("\n".join(bad) if bad else f"sheets 1 and 2: {len(parts)} parts, {len(expected())} connections, names, dividers, voltages and KiCad's check in order")
    if "--table" in sys.argv:
        seen = {}
        for ref, what, u, lim, src in voltages(parts):
            seen.setdefault((what, round(u, 2), lim, src), []).append(ref)
        for (what, u, lim, src), refs in seen.items():
            print(f"| {', '.join(refs)} | {what} | {u:g} | {lim:g} ({src}) |")
    if "--selftest" in sys.argv:
        bad += selftest(parts, rows)
    sys.exit(bool(bad))
