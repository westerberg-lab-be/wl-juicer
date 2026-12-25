"""Check sheets 7 to 10, everything that leaves the board, from KiCad's own netlist: connections, light, levels, and every outside wire shorted.

    python3 hardware/fast/gen/check_ports.py              the checks
    python3 hardware/fast/gen/check_ports.py --table      also the table of shorted wires of kicad/ports.md
    python3 hardware/fast/gen/check_ports.py --selftest   plants faults; each must be found

The list of connections is written by hand and not taken from the generators. Voltages come from the resistors and transistors in the netlist.
"""
import csv
import math
import re
import sys
from collections import Counter
from itertools import combinations

from check_agree import line, solve
from check_chips import LEAK_M
from check_power import FAST, number, read

F, M, P = "+3V3_FPGA", "+3V3_MCU", "+5V_PORTS"
R33, R5 = (3.1, 3.4), (4.80, 5.13)   # V: both rails, worst; as in check_power.py and power.md
LOST = 16.8                          # V: a 5 V regulator that passes the pack on
VTH = (.85 * .94, 1.5 * 1.04)        # BSS138, V at 1 mA, hot and cold [V]
RDS = 10 * 1.4                       # ohm, BSS138 at 2.75 V, at most [V]; hot [A]
VF = (1.48, 2.09)                    # V, HFBR-1414TZ at 60 mA [V]
LED = (.060, .100)                   # A: the light is stated from 60 mA; 100 mA is the most [V]
VOL, IOH = .5, 250e-6                # HFBR-2412TZ, at 8 mA; dark, 18 V [V]
PIN_F, PIN_LOW = 3.75, .8            # V: the most at an input of the FPGA; low for both chips
GATE_OFF = .65 * .9                  # V: AO3400A, least threshold 0.65 V at 25 C [V], hot [A]
ENC_AMPS, ENC_LEAST = .016, 4.5      # AMT112S [V]
SWITCH_OHM, SWITCH_AMPS = 1.2, .25   # MIC2091-1 [V]
OUTSIDE = {"B5B-PH-K-S", "B4B-XH-A", "B3B-XH-A", "B2B-XH-A", "B5B-XH-A", "B8B-PHDSS"}
# what each plug's contacts close: plug -> [(pin, pin)]; by the line at the plug, because two plugs are of one kind
CLOSES = {"BTN_PRIME_W": [("1", "2"), ("3", "4")], "BTN_PURGE_LATCH_W": [("2", "3")], "BTN_CLEAR_W": [("2", "3")], "PWR_BTN": [("1", "3")], "FLOAT_W": [("1", "2")]}
FETS = {"REQ": ("REQ_RX", F), "FOURTH": ("FOURTH_LINK", F), "BTN_PRIME": ("BTN_PRIME_D", F), "BTN_PURGE": ("BTN_PURGE_D", F), "BTN_PURGE_LATCH": ("BTN_PURGE_LATCH_D", F),
        "BTN_CLEAR": ("BTN_CLEAR_D", M), "FLOAT": ("FLOAT_D", M)}
PULL = {"BTN_CLEAR": ["2k"], "FLOAT": ["2k"], "REQ": ["2k", "2k"], "BTN_PRIME": ["2k", "2k"]}
DOUBLE = {"REQ": IOH, "BTN_PRIME": 10e-6}   # lines that could give juice if nothing held them: two pull-ups. A that the line draws while dark or released
NEED_M, NEED_F, IOL = .7 * 3.5, 2.0, 8e-3   # V: surely high for the microcontroller (3.5 V, the edge of its window) and the FPGA; A: the receiver's low is stated to here [V]


def expected():
    e = []
    for a in ("REQ", "FOURTH"):
        e += [f"U HFBR-2412TZ 1>NC 2>{P} 3>GND 4>NC 5>NC 6>{a}_RX 7>GND 8>NC"]
    e += ["J PRPC002SAAN-RC 1>FOURTH_RX 2>FOURTH_LINK"]
    for sig, a in (("LIGHT_OUT", "LIGHT"), ("STATUS_TX", "STATUS")):
        e += [f"R 1k {sig} {a}_GATE", f"R 10k {a}_GATE GND", f"Q AO3400A 1>{a}_GATE 2>GND 3>{a}_K", f"U HFBR-1414TZ 1>NC 2>{a}_A 3>{a}_K 4>NC 5>NC 6>{a}_A 7>{a}_A 8>NC", f"R 43 {P} {a}_A"]
    e += [f"C 100n {P} GND"] * 4 + [f"C 10u {P} GND"] * 2 + [f"TP TestPoint_5000 1>{n}" for n in ("REQ", "FOURTH", "LIGHT_OUT", "STATUS_TX")]
    for s, (d, v) in FETS.items():
        e += [f"Q BSS138 1>{v} 2>{s} 3>{d}", ] + [f"R {r} {v} {s}" for r in PULL.get(s, ["1k"])] + ([f"R 100 {s}_W {s}_D"] if d.endswith("_D") else [])
    e += ["C 1u +5V GND", "U MIC2091-1 1>+5V 2>GND 3>+5V 4>NC 5>ENC_5V", "C 10u ENC_5V GND", "J B5B-PH-K-S 1>ENC_5V 2>GND 3>ENC_A_W 4>ENC_B_W 5>ENC_Z_W"]
    e += ["D SM05 1>ENC_A_W 2>ENC_B_W 3>GND", "D SM05 1>ENC_Z_W 2>ENC_5V 3>GND", "D SM05 1>BTN_PRIME_W 2>BTN_PURGE_W 3>GND", "D SM05 1>BTN_PURGE_LATCH_W 2>BTN_CLEAR_W 3>GND"]
    for x in "ABZ":
        e += [f"R 10k ENC_{x}_W GND", f"R 1k ENC_{x}_W ENC_{x}_IN", f"C 680p ENC_{x}_IN GND"]
    e += ["U SN74AHCT14 1>ENC_A_IN 2>ENC_A_N 3>ENC_A_N 4>ENC_A 5>ENC_B_IN 6>ENC_B_N 9>ENC_B_N 8>ENC_B 11>ENC_Z_IN 10>ENC_Z_N 13>ENC_Z_N 12>ENC_Z 7>GND 14>+5V", "C 100n +5V GND"]
    e += ["J B4B-XH-A 1>BTN_PRIME_W 2>GND 3>GND 4>BTN_PURGE_W", "J B3B-XH-A 1>NC 2>BTN_PURGE_LATCH_W 3>GND", "J B4B-XH-A 1>NC 2>BTN_CLEAR_W 3>GND 4>NC", "J B3B-XH-A 1>PWR_BTN 2>NC 3>GND"]
    e += ["J B8B-PHDSS 1>TEMP_W 2>NC 3>NC 4>NC 5>NC 6>NC 7>GND 8>NC", f"R 10k {M} TEMP_W", "R 2.2k TEMP_W TEMP", "C 100n TEMP GND", f"D BAT54S 1>GND 2>{M} 3>TEMP"]
    e += ["J B2B-XH-A 1>FLOAT_W 2>GND", "D SM05 1>FLOAT_W 2>FLOAT_W 3>GND"]
    e += [f"D BAT54S 1>GND 2>{M} 3>TONE", "R 10k TONE KNOB_TOP", "J B5B-XH-A 1>KNOB_TOP 2>KNOB_WIPER 3>GND 4>SOUND 5>GND", "D SM05 1>KNOB_TOP 2>KNOB_WIPER 3>GND"]
    e += ["R 1k KNOB_WIPER AMP_IN", "R 220k AMP_IN GND", "U TLV9001 1>AMP_OUT 2>GND 3>AMP_IN 4>AMP_FB 5>AMP_5V", "R 18k AMP_OUT AMP_FB", "R 10k AMP_FB GND", "R 1k AMP_OUT SOUND", "R 100 +5V AMP_5V", "C 1u AMP_5V GND", "C 100n AMP_5V GND"]
    return e


def rails(f=3.3, m=3.3, five=5.0, ports=5.0):
    return {"GND": 0, "NC": 0, F: f, M: m, "VREF": m, "+5V": five, P: ports, "+9V": 9, "VMOT": 12, "VBUS": 12}


def fet(parts, a, b):
    """The transistor whose channel lies between two nets, and its gate's net."""
    return next((p["1"] for k, v, p in parts.values() if k == "BSS138" and {p["2"], p["3"]} == {a, b}), None)


def res(parts, a, b):
    """Ohms between two nets, resistors side by side taken together."""
    all_ = [number(v) for r, (k, v, p) in parts.items() if r[0] == "R" and set(p.values()) == {a, b}]
    return 1 / sum(1 / x for x in all_) if all_ else None


def pulls(parts, s):
    """A line with two pull-ups, both there and each one alone: (what, V high at the FPGA and the microcontroller, V low at both, mA in the receiver
    or the button, us until both read high again). Resistors 1 % and 1 % more for heat up to 60 C; leaks from the sheets, for all temperatures."""
    d, rail = FETS[s]
    refs = [r for r, (k, v, p) in parts.items() if r[0] == "R" and set(p.values()) == {rail, s}]
    out = []
    for what, gone in [("both", None)] + [(f"{g} open", g) for g in refs]:
        q = {r: v for r, v in parts.items() if r != gone}
        up = res(q, rail, s)
        if up is None:
            return refs, []
        line = R33[0] - DOUBLE[s] * up * 1.02
        high = line - 10e-6 * 10e3 * 1.02, line - LEAK_M.get(s, 1e-6) * 22e3 * 1.02
        low = at(q, d if s == "REQ" else s + "_W", VOL if s == "REQ" else 0, rails(R33[1], R33[1]))
        far = [low.get(s + x, low[s]) + a for x, a in (("_F", .1), ("_M", .1))]
        ohms = (up * 1.02 + 22e3) if s == "REQ" else up * 1.02                      # 680 pF at the microcontroller's pin of REQ; else 150 pF of tracks and pins [A]
        edge = math.inf if line <= NEED_M else ohms * (750e-12 if s == "REQ" else 150e-12) * math.log((line - far[1]) / (line - NEED_M)) * 1e6
        out.append((what, high, far, R33[1] / (up / 1.02) * 1e3, edge))
    return refs, out


def at(parts, wire, volts, fixed):
    """V on every net with `wire` forced to `volts`, and "mA" into it. A BSS138 passes a low through its resistance; from a high wire the
    line gets gate less threshold at the most. BAT54S: a net behind one stays within 0.35 V of the rail."""
    src, more = [(wire, volts, .1)], {}
    v = solve(parts, src, {}, fixed)
    for r, (k, _, p) in parts.items():
        if k == "BSS138" and p["2"] in v and p["3"] in v and p["2"] not in fixed:
            g, s, d = v.get(p["1"], 0), p["2"], p["3"]
            if v[d] < v[s] and g - v[d] > VTH[1]:
                more["R" + r] = ["R0805_10k", str(RDS), {"1": s, "2": d}]
            elif v[d] > v[s] and g - VTH[0] > v[s]:
                src.append((s, g - VTH[0], RDS))
    v = solve(parts | more, src, {}, fixed)
    v["mA"] = (volts - v[wire]) / .1 * 1e3
    for k, _, p in parts.values():
        if k == "BAT54S" and p["3"] != wire:
            v[p["3"]] = min(v.get(p["3"], 0), fixed[p["2"]] + .35)
    return v


def light(parts, a):
    """The transmitter: A at the least and most, W in its resistor, V at the gate at the least."""
    r = res(parts, P, a + "_A")
    sig = {"LIGHT": ("LIGHT_OUT", 4.4), "STATUS": ("STATUS_TX", R33[0] - .05)}[a]
    up, down = res(parts, sig[0], a + "_GATE"), res(parts, a + "_GATE", "GND")
    if None in (r, up, down):
        return None
    return (R5[0] - VF[1]) / (r * 1.01 + .05), (R5[1] - VF[0]) / (r * .99), (R5[1] - VF[0]) ** 2 / (r * .99), sig[1] * down / (down + up), (LOST - VF[0]) / (r * .99)


def tone(parts):
    """V peak to peak at the amplifier with the knob fully up, dB at 1 m, and the highest V wanted in the worst corner against what the amplifier has there.
    The microcontroller's output goes from 0.2 V to 0.2 V below its supply [V]; knob 10 kohm, 20 %. The sounder: 84 dB at 10 cm with a square wave of 10 V, 20 nF at 4,250 Hz [V]."""
    a, up, down, out = res(parts, "TONE", "KNOB_TOP"), res(parts, "AMP_OUT", "AMP_FB"), res(parts, "AMP_FB", "GND"), res(parts, "AMP_OUT", "SOUND")
    if not (a and out):
        return None
    gain = 1 + up / down if up and down else 1
    x = 1 / (2 * math.pi * 4250 * 20e-9)
    volts = (3.3 - .4) * 10e3 / (10e3 + a) * gain
    return volts, 64 + 20 * math.log10(volts * x / math.hypot(x, out) * math.pi / 40), (R33[1] - .2) * 12e3 / (12e3 + a) * gain, R5[0] - .15


def dark(parts):
    """V at both gates without the chips' supplies, with 5 V or 16.8 V on the ports' rail. Leaks: 0.1 uA of the gate and 1 uA more [A]."""
    out = {}
    for u in (R5[1], LOST):
        v = solve(parts, [], dict.fromkeys(("LIGHT_GATE", "STATUS_GATE"), 1.1e-6), rails(0, 0, 0, u))
        out[u] = {a: v.get(a + "_GATE", 99) for a in ("LIGHT", "STATUS")}
    return out


def ntc(celsius):
    return 1e4 * math.exp(3984 * (1 / (celsius + 273.15) - 1 / 298.15))


def plugs(parts):
    return {r: (k, p) for r, (k, v, p) in parts.items() if k in OUTSIDE}


def closes(p):
    return next((v for k, v in CLOSES.items() if k in p.values()), [])


def shorts(parts):
    """Every outside wire against 0 V (and the box), 5 V and its neighbours: what the lines behind it read, and mA in the wire."""
    fixed, out = rails(R33[1], R33[1], R5[1], R5[1]), []
    for ref, (k, p) in plugs(parts).items():
        wires = [n for n in p.values() if n not in ("NC", "GND")]
        for w in wires:
            if w in ("ENC_5V", "PWR_BTN") or w in fixed:
                continue
            for name, u in (("0 V", 0), ("5 V", R5[1]), ("16.8 V", LOST)):
                v = at(parts, w, u, fixed)
                out.append((k, w, name, v, v["mA"]))
    return out


def faults(parts, rows):
    out = []
    have = Counter(line(r, v) for r, v in parts.items())
    want = Counter((w[0], w[1], *sorted(w[2:])) for w in map(str.split, expected()))
    out += [f"missing or wrong: {' '.join(i)}" for i in (want - have)] + [f"not expected: {' '.join(i)}" for i in (have - want)]
    nets = {n for k, v, p in parts.values() for n in p.values()}
    signals = {s for r in rows if {"7", "8", "9", "10"} & set(re.split(r",\s*", r["from_sheet"] + "," + r["to_sheet"])) for s in re.split(r",\s*", r["signal"])}
    out += [f"signal {n} is missing" for n in sorted(signals - nets)]

    for a in ("LIGHT", "STATUS"):
        x = light(parts, a)
        if x is None:
            out.append(f"{a}: a resistor of the transmitter is missing")
            continue
        lo, hi, watt, gate, _ = x
        out += [f"{a}: {lo * 1e3:.0f} to {hi * 1e3:.0f} mA, wanted {LED[0] * 1e3:.0f} to {LED[1] * 1e3:.0f}"] if lo < LED[0] or hi > LED[1] else []
        out += [f"{a}: {watt:.2f} W in a resistor of 1 W"] if watt > .5 else []
        out += [f"{a}: {gate:.2f} V at the gate, wanted 2.5"] if gate < 2.5 else []
    out += [f"{a} isn't dark with {u:g} V on the ports' rail alone: {v:.2f} V at its gate" for u, g in dark(parts).items() for a, v in g.items() if v > GATE_OFF]

    for s, (d, rail) in FETS.items():
        wire = d if s in ("REQ", "FOURTH") else s + "_W"
        for u in (R5[1], LOST):
            v = at(parts, wire, u, rails(R33[1], R33[1], R5[1], u))
            top = max(v.get(n, 0) for n in (s, s + "_F", s + "_M"))
            if top > PIN_F:
                out.append(f"{s}: {u:g} V at the wire puts {top:.2f} V on the chips, wanted {PIN_F}")
        up = res(parts, rail, s)
        if up is None or fet(parts, d, s) is None:
            out.append(f"{s}: no pull-up, or no transistor in the line")
            continue
        low = at(parts, wire, VOL if s in ("REQ", "FOURTH") else 0, rails(R33[1], R33[1]))
        far = max(low.get(s + "_F", 0) + (.1 if s + "_F" in low else 0), low[s])
        out += [f"{s}: low is {far:.2f} V at a chip"] if far > PIN_LOW - .1 else []
        high = R33[0] - (IOH if s in ("REQ", "FOURTH") else 10e-6) * up * 1.01
        out += [f"{s}: dark or released is {high:.2f} V, wanted 2.6"] if high < 2.6 else []

    for s in DOUBLE:
        refs, cases = pulls(parts, s)
        out += [f"{s}: {len(refs)} pull-up, wanted two: one open joint and nothing holds the line"] if len(refs) < 2 else []
        for what, high, low, mA, _ in cases:
            if high[0] < NEED_F or high[1] < NEED_M or max(low) > PIN_LOW or mA > IOL * 1e3:
                out.append(f"{s}, {what}: high {high[0]:.2f} and {high[1]:.2f} V, low {max(low):.2f} V, {mA:.1f} mA")

    feed = R5[0] - ENC_AMPS * SWITCH_OHM
    out += [f"encoder gets {feed:.2f} V"] if feed < ENC_LEAST else []
    loud = tone(parts)
    out += ["speaker: a resistor is missing"] if loud is None else [f"speaker: {loud[1]:.0f} dB, wanted 51 to 54"] if not 51 <= loud[1] <= 54 else []
    lim = [p for k, v, p in parts.values() if k == "MIC2091-1"]
    out += ["the encoder's 5 V has no limiter: a short pulls 5 V down"] if not lim or lim[0]["5"] != "ENC_5V" or "+5V" in {p["1"] for k, v, p in parts.values() if k == "B5B-PH-K-S"} else []

    up, down = res(parts, M, "TEMP_W"), {}
    if up:
        for t in (-20, 25, 60, 125):
            down[t] = 3.3 * ntc(t) / (ntc(t) + up)
        out += [f"TEMP: {down[-20]:.2f} V at -20 C and {down[125]:.2f} V at 125 C, too near to open or shorted"] if down[-20] > 3.15 or down[125] < .08 else []

    for k, w, name, v, mA in shorts(parts):
        pins = {n for n in v if re.match(r"(REQ|FOURTH|BTN_\w+|FLOAT)_[FM]$", n)}
        if name != "16.8 V":
            out += [f"{w} at {name}: {v[n]:.2f} V at {n}" for n in sorted(pins) if v[n] > PIN_F and n not in ("BTN_CLEAR_M", "FLOAT_M")]
            out += [f"{w} at {name}: {mA:.0f} mA in the wire"] if abs(mA) > 5 else []
    for (r1, (k1, p1)), (r2, (k2, p2)) in combinations(plugs(parts).items(), 2):   # two plugs of one kind, exchanged
        if k1 == k2:
            for cable, header in ((p1, p2), (p2, p1)):
                for a, b in closes(cable):
                    joined = {header[a], header[b]} - {"NC"}
                    if len(joined) == 2:
                        out.append(f"plugs {r1} and {r2} exchanged: {header[a]} meets {header[b]}")
    return out


def table(parts):
    print("| Wire | Shorted to 0 V or the box | To 5 V | To 16.8 V, as if the clamp held |\n|---|---|---|---|")
    rows = {}
    for k, w, name, v, mA in shorts(parts):
        sig = re.sub(r"_(W|TOP|WIPER)$", "", w)
        behind = {"KNOB": "AMP_IN", "ENC_A": "ENC_A_IN", "ENC_B": "ENC_B_IN", "ENC_Z": "ENC_Z_IN"}.get(sig, sig)
        rows.setdefault(w, {})[name] = f"{behind} {v.get(behind, 0):.2f} V, {abs(mA):.1f} mA"
    for w, r in rows.items():
        print(f"| `{w}` | {r['0 V']} | {r['5 V']} | {r['16.8 V']} |")


def selftest(parts, rows):
    find = lambda kind, *nets: next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    put = lambda ref, **q: parts | {ref: [*parts[ref][:2], parts[ref][2] | {a[1:]: b for a, b in q.items()}]}  # noqa: E731
    value = lambda ref, v: parts | {ref: [parts[ref][0], v, parts[ref][2]]}  # noqa: E731
    without = lambda ref: {r: v for r, v in parts.items() if r != ref}  # noqa: E731
    swap = lambda ref: parts | {ref: ["R0805_10k", "100", {"1": parts[ref][2]["2"], "2": parts[ref][2]["3"]}]}  # noqa: E731
    as_r = lambda ref: {("R799" if r == ref else r): v for r, v in swap(ref).items()}  # noqa: E731
    r = "R0805_10k"
    cases = [
        ("33 ohm instead of 43 at the light", value(find("R2512_33R", "LIGHT_A"), "33"), "LIGHT: 81 to"),
        ("100 ohm instead of 43 at the status line", value(find("R2512_33R", "STATUS_A"), "100"), "STATUS: 27 to"),
        ("10 kohm at the light's gate missing", without(find(r, "LIGHT_GATE", "GND")), "LIGHT: a resistor of the transmitter is missing"),
        ("10 kohm at the light's gate to the ports' 5 V", put(find(r, "LIGHT_GATE", "GND"), **({"p2": P} if parts[find(r, "LIGHT_GATE", "GND")][2]["2"] == "GND" else {"p1": P})), "LIGHT isn't dark"),
        ("status gate behind 10 kohm", value(find(r, "STATUS_TX", "STATUS_GATE"), "10k"), "STATUS: 1.5"),
        ("transistor at REQ replaced by 100 ohm", as_r(find("BSS138", "REQ_RX")), "REQ: 16.8 V at the wire"),
        ("transistor at PRIME replaced by 100 ohm", as_r(find("BSS138", "BTN_PRIME_D")), "BTN_PRIME: 16.8 V at the wire"),
        ("gate of FOURTH's transistor on 5 V", put(find("BSS138", "FOURTH_LINK"), p1="+5V"), "FOURTH: 5.13 V at the wire"),
        ("one of the two pull-ups of REQ missing", without(find(r, F, "REQ")), "REQ: 1 pull-up, wanted two"),
        ("one of the two pull-ups of PRIME missing", without(find(r, F, "BTN_PRIME")), "BTN_PRIME: 1 pull-up, wanted two"),
        ("the pair at REQ one resistor of 1 kohm again", {x: ([v[0], "1k", v[2]] if x == find(r, F, "REQ") else v) for x, v in parts.items() if x == find(r, F, "REQ") or not (v[0] == r and set(v[2].values()) == {F, "REQ"})}, "REQ: 1 pull-up, wanted two"),
        ("the pair at REQ 5.1 kohm each", {x: ([v[0], "5.1k", v[2]] if v[0] == r and set(v[2].values()) == {F, "REQ"} else v) for x, v in parts.items()}, "open: high"),
        ("pull-ups of REQ 10 kohm", {x: ([v[0], "10k", v[2]] if v[0] == r and set(v[2].values()) == {F, "REQ"} else v) for x, v in parts.items()}, "REQ: dark or released is"),
        ("pull-ups of REQ on 5 V", {x: ([*v[:2], {a: "+5V" if b == F else b for a, b in v[2].items()}] if v[0] == r and set(v[2].values()) == {F, "REQ"} else v) for x, v in parts.items()}, "REQ: no pull-up"),
        ("1 kohm in PURGE's wire", value(find(r, "BTN_PURGE_W", "BTN_PURGE_D"), "1k"), "BTN_PURGE: low is"),
        ("encoder straight on 5 V", put(find("B5B-PH-K-S"), p1="+5V"), "no limiter"),
        ("encoder A and B swapped at the plug", put(find("B5B-PH-K-S"), p3="ENC_B_W", p4="ENC_A_W"), "B5B-PH-K-S"),
        ("one inverter only for Z", put(find("SN74AHCT14"), p10="ENC_Z", p12="ENC_Z_N"), "SN74AHCT14"),
        ("CLEAR at the pins of PURGE", put(find("B4B-XH-A", "BTN_CLEAR_W"), p2="NC", p4="BTN_CLEAR_W"), "exchanged: GND meets BTN_CLEAR_W"),
        ("power button at pins 2 and 3", put(find("B3B-XH-A", "PWR_BTN"), p1="NC", p2="PWR_BTN"), "exchanged: PWR_BTN meets GND"),
        ("temperature divider with 220 kohm", value(find(r, M, "TEMP_W"), "220k"), "TEMP: "),
        ("sounder without its 1 kohm", value(find(r, "AMP_OUT", "SOUND"), "10"), "missing or wrong: R 1k AMP_OUT SOUND"),
        ("sound amplifier as a follower", {r: v for r, v in parts.items() if r != find("R0805_10k", "AMP_FB", "GND")}, "speaker: 44 dB"),
        ("receiver of the request on the chips' 5 V", put(find("HFBR-2412TZ", "REQ_RX"), p2="+5V"), "HFBR-2412TZ"),
        ("link of the fourth fiber behind the transistor", put(find("PRPC002SAAN-RC"), p2="FOURTH"), "PRPC002SAAN-RC"),
    ]
    missed = []
    for name, p, want in cases:
        got = faults(p, rows)
        hit = any(want in g for g in got)
        print(f"  {'found ' if hit else 'MISSED'} {name}" + ("" if hit else f": {got[:4]}"))
        missed += [] if hit else [name]
    print(f"{len(cases) - len(missed)} of {len(cases)} planted faults found")
    return missed


if __name__ == "__main__":
    rows = list(csv.DictReader(open(FAST / "signals.csv", newline="")))
    every = read("5-9")
    parts = {r: v for r, v in every.items() if re.search(r"\d", r)[0] in "789"}
    chips = {r: v for r, v in every.items() if r not in parts and r[0] == "R"}   # the resistors ahead of both chips, for the levels at their pins
    import check_ports as me
    real = me.solve
    me.solve = lambda p, *a: real(p | {r: v for r, v in chips.items() if r not in p}, *a)
    bad = me.faults(parts, rows)
    print("\n".join(bad) if bad else f"sheets 7 to 10: {len(parts)} parts as listed, light, levels, shorted wires and exchanged plugs in order")
    if me.tone(parts):
        print("speaker: {:.2f} V peak to peak, {:.0f} dB at 1 m; worst corner {:.2f} V wanted at the top, {:.2f} there".format(*me.tone(parts)))
    for a in ("LIGHT", "STATUS"):
        lo, hi, w, g, i = me.light(parts, a)
        print(f"{a}: {lo * 1e3:.0f} to {hi * 1e3:.0f} mA, {w:.2f} W, gate at least {g:.2f} V; with 16.8 V on the rail {i:.2f} A")
    print("gate with only the ports' rail there: " + "; ".join(f"{u:g} V: {max(g.values()) * 1e3:.0f} mV" for u, g in me.dark(parts).items()))
    for u in (R5[1], LOST):
        v = me.at(parts, "REQ_RX", u, rails(R33[1], R33[1], R5[1], u))
        print(f"receiver of the request destroyed, {u:g} V: line {v['REQ']:.2f} V, FPGA {v['REQ_F']:.2f} V, microcontroller {v['REQ_M']:.2f} V")
    for s in me.DOUBLE:
        for what, high, low, mA, edge in me.pulls(parts, s)[1]:
            print(f"{s}, {what}: high {high[0]:.2f} V at the FPGA, {high[1]:.2f} at the microcontroller; low {low[0]:.2f} and {low[1]:.2f}; {mA:.1f} mA; high again after {edge:.1f} us")
    print("temperature: " + ", ".join(f"{t} C {3.3 * ntc(t) / (ntc(t) + 1e4):.2f} V" for t in (-20, 25, 60, 90, 125)))
    if "--table" in sys.argv:
        me.table(parts)
    if "--selftest" in sys.argv:
        bad += me.selftest(parts, rows)
    sys.exit(bool(bad))
