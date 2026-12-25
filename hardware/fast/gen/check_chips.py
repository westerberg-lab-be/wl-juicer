"""Check sheets 5 and 6, the FPGA and the microcontroller, from KiCad's own netlist, and make both pin files from it.

    python3 hardware/fast/gen/check_chips.py              the checks
    python3 hardware/fast/gen/check_chips.py --write      also writes pins/fpga.lpf and pins/pins.h
    python3 hardware/fast/gen/check_chips.py --selftest   plants faults; each must be found

1. Every part and connection against a list written by hand.
2. Every pin of both chips against the plans pins-fpga.csv and pins-microcontroller.csv: name, signal, and what stands outside.
3. The four JTAG lines against Lattice's guide, by a list written by hand. The microcontroller reaches no programming pin but PROGRAMN.
4. The pin files are what the netlist gives.
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

from check_agree import line
from check_power import FAST, number, read

F, M, NC = "+3V3_FPGA", "+3V3_MCU", "NC"
SERIES = "HEARTBEAT READY FRAME ACCEPTED RUN_A RUN_B I_START LIGHT".split()
# the pull-up is 1 kohm: one resistor, or two of 2 kohm side by side (check_ports.py wants two at BTN_PRIME and REQ)
READS = dict.fromkeys(("BTN_PRIME", "BTN_PURGE", "BTN_PURGE_LATCH", "REQ", "FOURTH"), 1e3)   # read by both chips: pull-up to the FPGA's 3.3 V
# FPGA-TN-02155 5.1, table and text on the JTAG port: TDI, TMS and TCK are inputs of the FPGA, TDO is its output
JTAG = {"90": ("TMS", "in"), "91": ("TCK", "in"), "94": ("TDI", "in"), "95": ("TDO", "out")}
PLUG = {"1": F, "2": "TDO", "3": "TDI", "4": NC, "5": NC, "6": "TMS", "7": "GND", "8": "TCK"}
PROGRAMMING = {"TMS", "TCK", "TDI", "TDO", "SCL", "SDA", "SN", "CSSPIN", "DONE", "INITN"}
LEAK_F = 10e-6                 # A: the FPGA's input without pull inside, all temperatures [V, FPGA-DS-02056 table 3.7]
LEAK_M = {"BTN_PRIME": 4.5e-6}   # A: PD3 is of type FT_d [V, DS12231 tables 12 and 51]; the others at most 150 nA, taken as 1 uA
VIH_M = .7 * 3.4               # V: the microcontroller's high, with its own 3.3 V at the top
TIGHT = ("V5P_SENSE", "V5_SENSE", "V5_ADJ", "V5P_ADJ")   # every resistor at these nets must be 0.1 %, 25 ppm/K: regulators and readings of both 5 V
AWAY = {"TEMP"}   # its divider's lower half is the sensor, outside the board: check_ports.py


def buffer(v, x):
    return (f"U SN74LVC541A 1>GND 19>GND 2>ENC_A 3>ENC_B 4>ENC_Z 5>GND 6>GND 7>GND 8>GND 9>GND 10>GND 18>ENC_A_{x} 17>ENC_B_{x} 16>ENC_Z_{x} "
            f"15>NC 14>NC 13>NC 12>NC 11>NC 20>{v}")


def expected():
    e = [f"C 10u {F} GND"] * 4 + [f"C 100n {F} GND"] * 13 + [f"Y ECS-2520MV-250 1>{F} 2>GND 3>CLOCK_F 4>{F}", buffer(F, "F")]
    e += [f"R 10k {s} GND" for s in ("ENC_A", "ENC_B", "ENC_Z")] * 2 + [f"R 1k {s}_F {s}" for s in SERIES] + [f"R 10k {s}_F {s}" for s in READS]
    e += [i for p in ("PERM_MOTOR", "PERM_READY") for i in (f"R 33k {p} {p}_F", f"D BAT54 1>{p}_F 2>NC 3>{F}")] + ["R 1k NUMBER NUMBER_F", "R 2.2k NUMBER_F GND"]
    e += [f"R 4.7k {F} {s}" for s in ("TMS", "TDI", "TDO", "SCL", "SDA", "CSSPIN", "SN", "DONE", "INITN", "FPGA_RESTART")] + ["R 4.7k TCK GND"]
    e += ["J PRPC008SAAN-RC " + " ".join(f"{a}>{n}" for a, n in PLUG.items())]
    e += [f"TP TestPoint_5000 1>{n}" for n in "CLOCK_F DONE HEARTBEAT SPARE_70 SPARE_71 SPARE_96 SPARE_97 CLOCK_M SPARE_PF1 SPARE_PB8 PERM_MOTOR PERM_READY".split()]
    e += [f"C 100n {M} GND"] * 5 + [f"C 10u {M} GND", f"R 10 {M} VREF", "C 1u VREF GND", "C 100n VREF GND", f"R 10k {M} NRST", "C 100n NRST GND", "R 10k SWCLK GND"]
    e += [f"J PRPC005SAAN-RC 1>{M} 2>SWCLK 3>GND 4>SWDIO 5>NRST", f"Y ECS-2520MV-080 1>{M} 2>GND 3>CLOCK_M 4>{M}", buffer(M, "M")]
    e += [f"U FM25CL64B 1>MEM_CS 2>MEM_MISO 3>{M} 4>GND 5>MEM_MOSI 6>MEM_SCK 7>{M} 8>{M}", f"R 10k {M} MEM_CS"]
    e += [f"R 22k {s} {s}_M" for s in ("BTN_PRIME", "BTN_PURGE", "BTN_PURGE_LATCH", "FOURTH", "REQ")] + ["C 680p REQ_M GND", "C 15n ACCEPTED GND"]
    e += [f"R 1k {s} {s}_M" for s in ("BTN_CLEAR", "FLOAT", "LEG_A1", "LEG_B1")] + [f"R 10k {s} GND" for s in ("PERM_MOTOR", "PERM_READY", "STATUS_TX", "RESTART_GATE")]
    e += [f"R 68k {s} {s}_M" for s in ("RUN_A", "RUN_B", "LIGHT")] + ["R 47.0k +5V_PORTS V5P_SENSE", "R 2.20k V5P_SENSE GND", "C 100n V5P_SENSE GND"]
    return e + ["Q BSS138 1>RESTART_GATE 2>GND 3>FPGA_RESTART"]


# Drawn otherwise than in the pin plans; their author enters it. As soon as a plan says it, the line here must go.
AHEAD = {("LCMXO2-1200HC", n): {"outside": f"4.7 kohm pull-up to the FPGA's 3.3 V{more}"} for n, more in (("27", ""), ("48", ": the SPI port of a blank chip stays shut"), ("76", ", test pad"), ("77", ""), ("81", "; drain of the BSS138"))}


def plans(ahead=True):
    out = {k: {r["pin"]: r for r in csv.DictReader(open(FAST / f"pins-{f}.csv", newline=""))} for k, f in (("LCMXO2-1200HC", "fpga"), ("STM32G081RBT6", "microcontroller"))}
    for (k, n), new in AHEAD.items() if ahead else ():
        out[k][n] |= new
    return out


def chip(parts, kind):
    return next(p for k, v, p in parts.values() if k == kind)


def around(parts, net):
    """What hangs on a net: 'k series', 'k up', 'k down', 'n cap', BAT54, plug, test, and what pulls the far side of a series resistor."""
    out, far = set(), set()
    k = lambda v: f"{number(v) / 1e3:g}k"  # noqa: E731
    for r, (kind, v, p) in parts.items():
        if net not in p.values() or net in ("GND", NC, F, M):
            continue
        if r[0] == "R":
            other = p["1"] if p["2"] == net else p["2"]
            out.add(f"{k(v)} {'down' if other == 'GND' else 'up' if other in (F, M) else 'series'}")
            if other not in ("GND", F, M):
                for rail in ("GND", F, M):
                    side = [number(w) for s, (_, w, q) in parts.items() if s[0] == "R" and set(q.values()) == {other, rail}]
                    far |= {f"{1 / sum(1 / x for x in side) / 1e3:g}k {'down' if rail == 'GND' else 'up'}"} if side else set()
                far |= {f"{w} cap" for s, (_, w, q) in parts.items() if s[0] == "C" and other in q.values()}
        elif r[0] == "C":
            out.add(f"{v} cap")
        elif kind in ("BAT54", "BSS138") or r[:2] == "TP" or r[0] == "J":
            out.add("test" if r[:2] == "TP" else "plug" if r[0] == "J" else kind)
        elif kind == "SN74LVC541A":
            out.add("buffer")
        elif r[0] == "Y":
            out.add("clock")
    return out, far


def wanted(text):
    """The same words, from the plan's column 'outside'."""
    out = {f"{float(a):g}k {dict(zip(('in series', 'to ground', 'pull-up'), ('series', 'down', 'up')))[b]}" for a, b in re.findall(r"([\d.]+) kohm (in series|to ground|pull-up)", text)}
    out |= {f"{a}{b[0]} cap" for a, b in re.findall(r"([\d.]+) (nF|pF)", text)}
    return out | {w for w, t in (("BAT54", "BAT54"), ("BSS138", "BSS138"), ("plug", "programming plug"), ("test", "test pad"), ("buffer", "buffer drives"), ("clock", "oscillator drives")) if t in text}


def pin_faults(parts, all_parts):
    out, table = [], list(csv.DictReader(open(FAST / "kicad/pin-table.csv", newline="")))
    for kind, plan in plans().items():
        nets, tail, own = chip(parts, kind), "_F" if kind[0] == "L" else "_M", F if kind[0] == "L" else M
        names = {r["pin"]: r["name"] for r in table if kind in r.values()}
        if set(plan) != set(nets):
            out.append(f"{kind}: plan and netlist don't have the same pins")
        for n, r in plan.items():
            net, s, text, who = nets.get(n), r["signal"], r["outside"], f"{kind} pin {n} {r['name']}"
            if names.get(n) != r["name"]:
                out.append(f"{who}: the pin table calls it {names.get(n)}")
            if r["direction"] == "supply":
                want = {"GND"} if text == "ground" else {"VREF"} if "filtered" in text else {own}
            elif s != "-":
                want = {"RESTART_GATE"} if s == "FPGA_RESTART" and tail == "_M" else {s + tail} if f"{s}{tail}" in {x for _, _, p in parts.values() for x in p.values()} else {s}
            elif text.startswith("open"):
                want = {NC}
            else:  # a kept or spare pin with something at it: its own net, no signal's
                want = {net} if net not in (NC, "GND", F, M) else {"a net of its own"}
                if r["direction"] == "kept" and net not in r["name"]:
                    out.append(f"{who}: its net is called {net}")
            if net not in want:
                out.append(f"{who}: on {net}, wanted {' or '.join(want)}")
                continue
            if r["direction"] == "supply" or net == NC:
                continue
            (have, far), need = around(all_parts, net), wanted(text)
            if "at the microcontroller" not in text:  # a capacitor belongs to the pin itself
                far = {w for w in far if not w.endswith("cap")}
            out += [f"{who}: {w} is in the plan, not at the pin" for w in sorted(need - have - far)]
            out += [f"{who}: {w} at the pin, not in the plan" for w in sorted(have - need - {"test"}) if not w.endswith("series") and w != "BSS138" and not text.startswith("divider")]
            if text.startswith("divider") and s not in AWAY and not any(w.endswith("down") for w in (have | far if r["direction"] == "out" else have)):   # an output's divider stands at the reader's end
                out.append(f"{who}: no divider")
    return out


def tight_faults(all_parts):
    """The resistors at TIGHT by value and by order number: Yageo RT0805, B = 0.1 %, D = 25 ppm/K [V, sheet PYu-RT, page 2]."""
    order = {r["value"]: r["MPN"] for r in csv.DictReader(open(Path(__file__).with_name("values.csv"), newline=""))}
    out = []
    for net in TIGHT:
        side = [(r, v) for r, (k, v, p) in all_parts.items() if r[0] == "R" and net in p.values()]
        out += [f"{net}: {len(side)} resistors, wanted two"] if len(side) != 2 else []
        out += [f"{net}: {r}, {v}, {order.get(v)}: must be 0.1 %, 25 ppm/K" for r, v in side if not v.endswith(" 0.1%") or not str(order.get(v)).startswith("RT0805BRD07")]
    return out


def faults(parts, all_parts):
    have = Counter(line(r, v) for r, v in parts.items() if v[0] not in ("LCMXO2-1200HC", "STM32G081RBT6"))
    want = Counter((w[0], w[1], *sorted(w[2:])) for w in map(str.split, expected()))
    out = [f"missing or wrong: {' '.join(i)}" for i in (want - have)] + [f"not expected: {' '.join(i)}" for i in (have - want)]
    out += pin_faults(parts, all_parts) + tight_faults(all_parts)
    now = plans(ahead=False)
    out += [f"{k} pin {n}: the plan has it now, take it out of AHEAD" for (k, n), new in AHEAD.items() if all(now[k][n][c] == v if c != "outside" else wanted(now[k][n][c]) == wanted(v) and v.startswith("divider") == now[k][n][c].startswith("divider") for c, v in new.items())]
    out += shared_faults(all_parts)
    f, m = chip(parts, "LCMXO2-1200HC"), chip(parts, "STM32G081RBT6")
    out += [f"JTAG: the FPGA's pin {n} is {s}, but on {f[n]}" for n, (s, d) in JTAG.items() if f[n] != s]
    reach = {n for n in m.values() if n not in ("GND", M, NC)}
    for _ in range(3):  # through resistors, but not through a supply
        reach |= {b for r, (k, v, p) in all_parts.items() if r[0] == "R" for a, b in ((p["1"], p["2"]), (p["2"], p["1"])) if a in reach and b not in ("GND", F, M)}
    out += [f"the microcontroller reaches the programming line {n}" for n in sorted(reach & (PROGRAMMING | {"FPGA_RESTART"}))]
    return out


def clock(parts, net):
    """MHz of the oscillator on a net, from its order number: ECS-2520MV-250 is 25.0."""
    return next(f"{int(k[-3:]) / 10:.1f}" for k, v, p in parts.values() if k.startswith("ECS-2520MV") and net in p.values())


def files(parts):
    """Both pin files. Which pin, from the netlist; which way and which function, from the plans."""
    plan, f, m = plans(), chip(parts, "LCMXO2-1200HC"), chip(parts, "STM32G081RBT6")
    lpf = ["# Pins of the fast pump's FPGA, LCMXO2-1200HC-4TG100C. Written by gen/check_chips.py from the schematic; don't edit.",
           "SYSCONFIG JTAG_PORT=ENABLE SDM_PORT=PROGRAMN SLAVE_SPI_PORT=DISABLE MASTER_SPI_PORT=DISABLE I2C_PORT=DISABLE ;",
           "# Inputs have no pull inside. At a permission that isn't a matter of taste: a pull-down of up to 305 uA behind 33 kohm would hold it low for ever,",
           "# a pull-up could make it read yes. Clamps and the large hysteresis: specification, 3.1.1.",
           "# Every name and value is in Lattice's guides: FPGA-TN-02158-2.4, p. 22 (pull, clamp, hysteresis) and FPGA-TN-02155-5.1, p. 42 (the first line).",
           "# At the bottom edge, bank 2, the clamp is called PCI; ON exists only at the other three. For inputs a clamp is the software's own choice, so it is written out.",
           "# Not yet run through Lattice's software. Compare its pin report with this file at every build: pull, clamp, hysteresis, SDM_PORT, every port name."]
    for n, net in sorted(f.items(), key=lambda x: int(x[0])):
        r = plan["LCMXO2-1200HC"][n]
        s = net.removesuffix("_F")
        if r["direction"] in ("in", "out") and s != "FPGA_RESTART":
            attr = "IO_TYPE=LVCMOS33" + (f" PULLMODE=NONE CLAMP={'PCI' if r['bank'] == '2' else 'ON'}" + (" HYSTERESIS=LARGE" if "clamp on" in r["outside"] else "") if r["direction"] == "in" else "")
            lpf += [f'LOCATE COMP "{s}" SITE "{n}" ;', f'IOBUF PORT "{s}" {attr} ;'] + ([f'FREQUENCY PORT "{s}" {clock(parts, net)} MHZ ;'] if s == "CLOCK" else [])
    h = ["/* Pins of the fast pump's microcontroller, STM32G081RBT6. Written by gen/check_chips.py from the schematic; don't edit.",
         "   X(signal, port, pin, direction, function) */", "#ifndef WLX_PINS_H", "#define WLX_PINS_H", "#define WLX_PINS(X) \\"]
    rows = []
    for n, net in m.items():
        r = plan["STM32G081RBT6"][n]
        if r["direction"] in ("in", "out", "both"):
            port = re.match(r"P([A-F])(\d+)", r["name"])
            s = {"RESTART_GATE": "FPGA_RESTART"}.get(net, net.removesuffix("_M"))
            rows.append((port[1], int(port[2]), f'    X({s}, {port[1]}, {port[2]}, {r["direction"].upper()}, "{r["function"]}")'))
    h += [t + " \\" for *_, t in sorted(rows)[:-1]] + [sorted(rows)[-1][2], "/* Free: analog, no pull */", "#define WLX_PINS_FREE(X) \\"]
    free = sorted((q[1], int(q[2])) for n, r in plan["STM32G081RBT6"].items() if r["direction"] == "spare" and (q := re.match(r"P([A-F])(\d+)", r["name"])))
    h += ["    " + " ".join(f"X({a}, {b})" for a, b in free), "#endif"]
    return {"fpga.lpf": "\n".join(lpf) + "\n", "pins.h": "\n".join(h) + "\n"}


ALLOWED = {"IO_TYPE": {"LVCMOS33"}, "PULLMODE": {"UP", "DOWN", "NONE", "KEEPER"}, "HYSTERESIS": {"SMALL", "LARGE", "NA"},   # FPGA-TN-02158-2.4, p. 22
           "JTAG_PORT": {"ENABLE", "DISABLE"}, "SLAVE_SPI_PORT": {"ENABLE", "DISABLE"}, "I2C_PORT": {"ENABLE", "DISABLE"},       # FPGA-TN-02155-5.1, table 7.1, p. 42
           "MASTER_SPI_PORT": {"ENABLE", "DISABLE", "EFB_USR"}, "SDM_PORT": {"DISABLE", "PROGRAMN", "DONE", "INITN", "PROGRAMN_DONE", "PROGRAMN_DONE_INITN"}}


def setting_faults(text):
    """Settings that Lattice's guides don't know for that pin, and a clock that doesn't stand at a true clock pin (hardware checklist, 4.4)."""
    plan, out, site = plans()["LCMXO2-1200HC"], [], dict(re.findall(r'LOCATE COMP "(\w+)" SITE "(\d+)"', text))
    for line in text.splitlines():
        name = m[1] if (m := re.match(r'IOBUF PORT "(\w+)"', line)) else None
        for key, value in re.findall(r"(\w+)=(\w+)", line) if line.startswith(("IOBUF", "SYSCONFIG")) else ():
            clamp = {"OFF", "PCI"} if name and plan[site[name]]["bank"] == "2" else {"OFF", "ON"}
            if value not in (clamp if key == "CLAMP" else ALLOWED.get(key, ())):
                out.append(f"{name or 'SYSCONFIG'}: {key}={value} isn't in Lattice's guide for this pin")
        if m := re.match(r'FREQUENCY PORT "(\w+)"', line):
            out += [] if "PCLKT" in plan[site[m[1]]]["name"] else [f"{m[1]} isn't at a PCLKT pin"]
    return out


def shared(all_parts):
    """The five lines both chips read. {line: (V at the microcontroller while a broken FPGA pulls its pin low; the same at the FPGA for a broken
    microcontroller; most at the FPGA's pin while the line is low; ns of delay at the FPGA)}. Worst supplies, resistors, leaks."""
    out = {}
    def r(a, b, worst):
        side = [number(v) for k, v, p in all_parts.values() if k == "R0805_10k" and set(p.values()) == {a, b}]
        return worst / sum(1 / x for x in side) if side else None
    for s, pull in READS.items():
        up, f, m = r(F, s, 1.01) or pull * 1.01, r(s + "_F", s, .99), r(s, s + "_M", .99)
        if None in (f, m):
            continue   # the list of parts reports it
        far = lambda ohms, low: low + (3.1 - low) * ohms / (ohms + up)  # noqa: E731
        out[s] = far(f, 0) - LEAK_M.get(s, 1e-6) * m, far(m, 0) - LEAK_F * f, .5 + LEAK_F * f * 1.02, .7 * f * 1.02 * 10e-12 * 1e9
    return out


def shared_faults(all_parts):
    out = []
    for s, (at_m, at_f, low, ns) in shared(all_parts).items():
        out += [f"{s}: a broken FPGA pulls the microcontroller's reading to {at_m:.2f} V, wanted {VIH_M:.2f}"] if at_m < VIH_M else []
        out += [f"{s}: a broken microcontroller pulls the FPGA's reading to {at_f:.2f} V, wanted 2.0"] if at_f < 2 else []
        out += [f"{s}: low is {low:.2f} V at the FPGA, wanted below 0.8"] if low > .8 else []
    return out


def file_faults(parts):
    return setting_faults(files(parts)["fpga.lpf"]) + [f"pins/{n} isn't what the schematic gives; run with --write" for n, t in files(parts).items() if not (FAST / "pins" / n).exists() or (FAST / "pins" / n).read_text() != t]


def selftest(parts, all_parts):
    find = lambda kind, *nets: next(r for r, (k, v, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    pins = lambda ref, **q: {ref: [*parts[ref][:2], parts[ref][2] | {a[1:]: b for a, b in q.items()}]}  # noqa: E731
    value = lambda ref, v: {ref: [parts[ref][0], v, parts[ref][2]]}  # noqa: E731
    u, m, plug = find("LCMXO2-1200HC"), find("STM32G081RBT6"), find("PRPC008SAAN-RC")
    cases = [
        ("a 1 % part at the reading of the ports' 5 V", value(find("R0805_10k", "+5V_PORTS", "V5P_SENSE"), "47k"), "must be 0.1 %"),
        ("a 1 % part below it", value(find("R0805_10k", "V5P_SENSE", "GND"), "2.2k"), "must be 0.1 %"),
        ("TDI and TDO swapped at the FPGA", pins(u, p94="TDO", p95="TDI"), "JTAG: the FPGA's pin 94"),
        ("TDI and TDO swapped at the plug", pins(plug, p2="TDI", p3="TDO"), "PRPC008SAAN-RC"),
        ("both permissions swapped at the FPGA", pins(u, p40="PERM_MOTOR_F", p42="PERM_READY_F"), "pin 42 PB18A"),
        ("encoder A and B swapped at the microcontroller", pins(m, p17="ENC_B_M", p18="ENC_A_M"), "pin 17 PA0"),
        ("both legs swapped at the FPGA", pins(u, p52="LEG_A2", p51="LEG_A1"), "pin 52 PR10C"),
        ("a pin that must stay free beside a permission is used", pins(u, p41="SPARE_70"), "pin 41 PB15B"),
        ("one supply pin left open", pins(u, p73=NC), "pin 73 VCCIO1"),
        ("ground pin on 3.3 V", pins(m, p9=M), "pin 9 VSS/VSSA"),
        ("the FPGA's bank on the microcontroller's 3.3 V", pins(u, p26=M), "pin 26 VCCIO2"),
        ("33 kohm at a permission only 3.3", value(find("R0805_10k", "PERM_READY", "PERM_READY_F"), "3.3k"), "33k series is in the plan"),
        ("diode at a permission to the wrong 3.3 V", pins(find("BAT54", "PERM_MOTOR_F"), p3=M), "BAT54"),
        ("10 kohm at the microcontroller's permission missing", {find("R0805_10k", "PERM_MOTOR", "GND"): None}, "missing or wrong: R 10k GND PERM_MOTOR"),
        ("pull-up instead of pull-down at TCK", pins(find("R0805_10k", "TCK"), p2=F), "4.7k down is in the plan"),
        ("SN without its pull-up", {find("R0805_10k", "SN"): None}, "pin 48 PB20C/SN: 4.7k up"),
        ("the microcontroller's spare pin drives TCK", pins(m, p62="TCK"), "reaches the programming line TCK"),
        ("restart line straight from the microcontroller", pins(m, p47="FPGA_RESTART"), "reaches the programming line FPGA_RESTART"),
        ("restart transistor turned round", pins(find("BSS138", "RESTART_GATE"), p2="FPGA_RESTART", p3="GND"), "BSS138"),
        ("filter at REQ on the line instead of the pin", pins(find("C0603_100n_50V", "REQ_M"), p1="REQ"), "680p cap"),
        ("write protection of the memory on", pins(find("FM25CL64B"), p3="GND"), "FM25CL64B"),
        ("divider of VBUS_SENSE without its lower resistor", {next(r for r, (k, v, p) in all_parts.items() if r[0] == "R" and set(p.values()) == {"VBUS_SENSE", "GND"}): None}, "pin 26 PC5: no divider"),
        ("1 kohm at RUN_A 10", value(find("R0805_10k", "RUN_A", "RUN_A_F"), "10k"), "R 1k RUN_A RUN_A_F"),
        ("10 kohm between REQ and the FPGA only 1", value(find("R0805_10k", "REQ", "REQ_F"), "1k"), "REQ: a broken FPGA pulls"),
        ("10 kohm between BTN_PURGE and the FPGA 68", value(find("R0805_10k", "BTN_PURGE", "BTN_PURGE_F"), "68k"), "BTN_PURGE: low is"),
        ("68 kohm at the copy of LIGHT 1", value(find("R0805_10k", "LIGHT", "LIGHT_M"), "1k"), "pin 43 PA11[PA9]: 68k series"),
        ("INITN without its pull-up", {find("R0805_10k", "INITN"): None}, "pin 77 PT17C/INITN"),
    ]
    missed = []
    for name, change, want in cases:
        p, a = ({r: v for r, v in (q | change).items() if v} for q in (parts, all_parts))
        hit = any(want in g for g in faults(p, a))
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    y = find("ECS-2520MV-250")
    for name, p, want in (("pin file older than the drawing", parts | pins(m, p2="REQ_M", p3="REQ_M"), "pins.h"), ("another clock at the FPGA", parts | {y: ["ECS-2520MV-080", *parts[y][1:]]}, "fpga.lpf")):
        hit = any(want in g for g in file_faults(p))
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    text, more = files(parts)["fpga.lpf"], [("CLAMP=ON at the bottom edge", "CLAMP=PCI", "CLAMP=ON"), ("CLAMP=PCI at the right edge", "CLAMP=ON", "CLAMP=PCI"), ("a hysteresis that doesn't exist", "=LARGE", "=BIG"),
                                             ("SDM_PORT=PROGRAM", "=PROGRAMN", "=PROGRAM"), ("the clock at pin 87, no true clock pin", '"CLOCK" SITE "88"', '"CLOCK" SITE "87"')]
    for name, old, new in more:
        hit = old in text and setting_faults(text.replace(old, new))
        print(f"  {'found ' if hit else 'MISSED'} {name}")
        missed += [] if hit else [name]
    n = len(cases) + 2 + len(more)
    print(f"{n - len(missed)} of {n} planted faults found")
    return missed


if __name__ == "__main__":
    all_parts = read("1-9")
    parts = {r: v for r, v in all_parts.items() if re.search(r"\d", r)[0] in "56"}
    if "--write" in sys.argv:
        (FAST / "pins").mkdir(exist_ok=True)
        for n, t in files(parts).items():
            (FAST / "pins" / n).write_text(t)
    bad = faults(parts, all_parts) + file_faults(parts)
    print("\n".join(bad) if bad else f"sheets 5 and 6: {len(parts)} parts as listed, 164 pins as in the plans, JTAG as in Lattice's guide, pin files up to date")
    print(f"not as in the pin plans: {', '.join(f'{k[:5]} pin {n}' for k, n in AHEAD) or 'nothing'}")
    print("lines both chips read, V at the microcontroller with a broken FPGA / at the FPGA with a broken microcontroller / highest low at the FPGA / delay: "
          + "; ".join(f"{s} {a:.2f} / {b:.2f} / {c:.2f} / {d:.0f} ns" for s, (a, b, c, d) in shared(all_parts).items()))
    if "--selftest" in sys.argv:
        bad += selftest(parts, all_parts)
    sys.exit(bool(bad))
