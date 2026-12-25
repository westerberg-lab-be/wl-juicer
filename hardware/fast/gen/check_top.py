"""Check the complete schematic, all ten sheets and the top sheet, from KiCad's own netlist.

    python3 hardware/fast/gen/check_top.py              the checks
    python3 hardware/fast/gen/check_top.py --parts      also the parts of the netlist against the placement trial
    python3 hardware/fast/gen/check_top.py --selftest   plants faults; each must be found

1. KiCad's electrical check with every rule on, also those it leaves out by default: no message.
2. Every signal of signals.csv lies on exactly the sheets named there, and what drives it is on the sheet it comes from. No other net joins two sheets, except supplies.
3. No net is driven twice, also not through a resistor, except what WIRED_OR names.
4. Every net has two ends or more; every open pin has a reason.
5. Every row of section 8 of the specification has nets and parts here, or a reason why not (kicad/faults.csv).
What is on each sheet is checked by check_power, check_phase, check_agree, check_chips (both pin plans) and check_ports.
"""
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from check_chips import plans
from check_power import FAST, parse_netlist

SPEC = FAST.parents[1] / "docs/superpowers/specs/2026-12-24-wl-xreward-fast-design.md"
# supply -> the sheets it may lie on
SUPPLIES = {"GND": set(range(11)), "VBUS": {1, 2}, "VMOT": {1, 3}, "+9V": {2, 3}, "+5V": {1, 2, 3, 4, 8, 10}, "+5V_PORTS": {2, 6, 7}, "+3V3_FPGA": {2, 5, 7, 8}, "+3V3_MCU": {2, 6, 8, 9, 10}}
INNER = {"CHASSIS", "PACK_A", "PACK_B", "VPACKS", "VMOT_SW", "VDRV_A", "VDRV_B", "AMP_5V", "ENC_5V", "VREF"}   # supplies inside one sheet
WIRED_OR = {f"GPASS_{x}": {"MMBT3904", "BSS138"} for x in "AB"}   # limiter and hold transistor both pull the pass transistor's gate down
# signals no chip or transistor drives: what makes them
PASSIVE = {"VPACK_A": "divider", "VPACK_B": "divider", "VBUS_SENSE": "divider", "VMOT_SENSE": "divider", "V9_SENSE": "divider", "V5_SENSE": "divider", "V3F_SENSE": "divider",
           "PWR_BTN": "button", "TEMP": "divider", "V5P_SENSE": "divider"}
AHEAD = {"The power button's wire touches a button's wire"}   # rows of faults.csv that section 8 doesn't have yet
AT_SUPPLY = {"V5P_SENSE": "+5V_PORTS"}   # signals whose divider stands on the reader's sheet: what crosses is the supply
OPEN = {("B3B-XH-A", None): "contact left out, so that plugs of one size do nothing when exchanged", ("B4B-XH-A", None): "the same", ("B8B-PHDSS", None): "two pins used",
        ("PRPC008SAAN-RC", None): "programming plug: ispEN and key, not used", ("MIC2091-1", "4"): "fault report, not read: the encoder check sees it", ("SN74LVC541A", None): "unused buffer, its input on ground",
        ("LTC4414", "1"): "status, not read", ("TPS7A4901", "3"): "no connection inside", ("TPS7A4901", "6"): "noise filter, not fitted"}
RULES = ["single_global_label", "four_way_junction", "simulation_model_issue", "footprint_filter"]   # off by default in KiCad
CHIPS = ("LCMXO2-1200HC", "STM32G081RBT6")


def sheet(ref):
    n = int(re.search(r"\d+", ref)[0])
    return 10 if n >= 950 else n // 100


def kicad(edit=None):
    """KiCad's messages with every rule on, and the netlist: ref -> (kind, value, footprint, pin -> net), (ref, pin) -> type."""
    with tempfile.TemporaryDirectory() as d:
        k = Path(d) / "hardware/fast/kicad"
        shutil.copytree(FAST / "kicad", k)
        shutil.copytree(FAST.parent / "lib", Path(d) / "hardware/lib")
        if edit:
            edit(k)
        pro = json.loads((k / "fast.kicad_pro").read_text())
        pro["erc"] = {"rule_severities": dict.fromkeys(RULES, "warning")}
        (k / "fast.kicad_pro").write_text(json.dumps(pro))
        run = lambda *a: subprocess.run(["kicad-cli", "sch", *a, k / "fast.kicad_sch"], check=True, capture_output=True)  # noqa: E731
        run("erc", "--severity-all", "--format", "json", "-o", Path(d) / "erc.json")
        run("export", "netlist", "-o", Path(d) / "net")
        erc = json.loads((Path(d) / "erc.json").read_text())
        n = parse_netlist(Path(d) / "net")
        prints = dict(re.findall(r'\(comp\s*\(ref "([^"]+)"\).*?\(footprint "([^"]*)"\)', (Path(d) / "net").read_text(), re.S))
    messages = [f"KiCad: {v['type']}, {v['description']}" for s in erc["sheets"] for v in s["violations"]] + [f"KiCad leaves out: {i}" for i in erc.get("ignored_checks", [])]
    parts = {r: (lib.split(":")[1], n.value_of(r), prints[r], {}) for r, lib in n._lib.items()}
    for (r, p), net in n.pin_nets().items():
        parts[r][3][p] = "NC" if net.startswith("unconnected") else net
    return messages, parts, dict(n._pin_type)


def drivers(parts, types):
    """Groups of nets joined by resistors, without the supplies, and what drives each group."""
    up, rails, plan = {}, set(SUPPLIES) | INNER, plans()

    def top(a):
        while a in up:
            a = up[a]
        return a
    for r, (k, v, f, p) in parts.items():
        if r[0] == "R" and not set(p.values()) & rails and top(p["1"]) != top(p["2"]):
            up[top(p["1"])] = top(p["2"])
    out = defaultdict(list)
    for r, (k, v, f, p) in parts.items():
        for n, net in p.items():
            kind = {"out": "output", "both": "bidirectional"}.get(plan[k][n]["direction"], "input") if k in CHIPS else types[r, n]
            low = r[0] == "Q" and n == "3" and p["2"] == "GND"          # a transistor to ground
            line = k == "BSS138" and n == "2" and net != "GND"          # a transistor in the line drives the chip's side
            if net != "NC" and (kind in ("output", "tri_state", "open_collector", "power_out") or low or line):
                out[top(net)].append((r, k, n))
    return top, out


def spec_rows():
    t = SPEC.read_text()
    t = t[t.index("## 8. What one fault can do"):t.index("## 9. Mechanics")]
    return [x.split("|")[1].replace("**", "").strip() for x in t.splitlines() if x.startswith("| ") and not x.startswith("| Fault |")]


def faults(messages, parts, types, rows, trace):
    out = list(messages)
    signals = {s: (int(r["from_sheet"]), {int(x) for x in re.split(r",\s*", r["to_sheet"])}) for r in rows for s in re.split(r",\s*", r["signal"])}
    on, ends = defaultdict(set), Counter()
    for r, (k, v, f, p) in parts.items():
        for n, net in p.items():
            if net != "NC":
                on[net].add(sheet(r))
                ends[net] += 1
                continue
            plan = plans()[k][n]["outside"] if k in CHIPS else ""
            if types[r, n] not in ("no_connect", "free") and not plan.startswith("open") and (k, n) not in OPEN and (k, None) not in OPEN:
                out.append(f"{r} {k} pin {n} is open without a reason")
    for s, (a, b) in signals.items():
        if s in AT_SUPPLY:
            if on.get(s) != b or not {a} | b <= on.get(AT_SUPPLY[s], set()):
                out.append(f"signal {s}: its divider isn't on sheet {sorted(b)}, or {AT_SUPPLY[s]} doesn't reach it")
        elif on.get(s, set()) != {a} | b:
            out.append(f"signal {s} is on sheets {sorted(on.get(s, ()))}, wanted {sorted({a} | b)}")
    for net, where in sorted(on.items()):
        if len(where) > 1 and net not in signals and not where <= SUPPLIES.get(net, set()):
            out.append(f"net {net} joins sheets {sorted(where)}, and is neither a signal nor a supply there")
    out += [f"net {n} has one end" for n, c in sorted(ends.items()) if c < 2]
    top, driven = drivers(parts, types)
    for g, who in sorted(driven.items()):
        if len(who) > 1 and {k for _, k, _ in who} != WIRED_OR.get(g):
            out.append(f"net {g} is driven {len(who)} times: {', '.join(f'{r} {k} pin {n}' for r, k, n in who)}")
    box = Counter(k for k, v, f, p in parts.values() if "CHASSIS" in p.values())
    if box != Counter(("MountingHole_Pad", "R1206_1M_800V", "C1206_10n_1kV")) or sum(k == "MountingHole" and not p for k, v, f, p in parts.values()) != 5:
        out.append(f"box: one hole with a pad, 1 Mohm and 10 nF, and five bare holes wanted; found {dict(box)}")
    for s, (a, b) in signals.items():
        who = driven.get(top(s), [])
        if not who and s not in PASSIVE:
            out.append(f"signal {s}: nothing drives it")
        out += [f"signal {s}: driven by {r} on sheet {sheet(r)}, wanted sheet {a}" for r, k, _ in who if sheet(r) != a]
        if who and s in PASSIVE:
            out.append(f"signal {s} is called a {PASSIVE[s]}, but {who[0][0]} drives it")
    want, have = spec_rows(), [t["row_begins"] for t in trace if t["row_begins"] not in AHEAD]
    out += [f"section 8 has {a!r} now: take it out of AHEAD" for a in AHEAD if any(w.startswith(a) for w in want)]
    out += [f"faults.csv has no {a!r}, which AHEAD names" for a in AHEAD if a not in {t["row_begins"] for t in trace}]
    for i in range(max(len(want), len(have))):
        w, h = want[i] if i < len(want) else "(none)", have[i] if i < len(have) else "(none)"
        if not w.startswith(h):
            out.append(f"section 8, row {i + 1} is {w[:60]!r}, faults.csv has {h[:60]!r}")
            break
    at = {(k, n) for k, v, f, p in parts.values() for n in p.values()}
    for t in trace:
        out += [f"faults.csv, {t['row_begins']!r}: no net {n}" for n in t["nets"].split() if n not in on]
        out += [f"faults.csv, {t['row_begins']!r}: no part {x}" for x in t["parts"].split() if tuple(x.split("@")) not in at]
        if not (t["nets"] or t["note"]):
            out.append(f"faults.csv, {t['row_begins']!r}: neither net nor reason")
    return out


def placed(parts):
    """The netlist's footprints against those of the placement trial, by kind."""
    trial = Counter(x[4].split("/")[-1] for x in json.loads((FAST / "placement/trial.json").read_text()))
    here = Counter(f.split(":")[1] for k, v, f, p in parts.values())
    return {k: (here[k], trial[k]) for k in sorted(here | trial) if here[k] != trial[k]}, sum(here.values()), sum(trial.values())


def selftest(messages, parts, types, rows, trace):
    find = lambda kind, *nets: next(r for r, (k, v, f, p) in parts.items() if k == kind and set(nets) <= set(p.values()))  # noqa: E731
    put = lambda ref, pin, net: parts | {ref: (*parts[ref][:3], parts[ref][3] | {pin: net})}  # noqa: E731
    pin = lambda ref, net: next(a for a, b in parts[ref][3].items() if b == net)  # noqa: E731
    name = lambda old, new, of: {r: (k, v, f, {a: new if b == old and sheet(r) == of else b for a, b in p.items()}) for r, (k, v, f, p) in parts.items()}  # noqa: E731
    f, m = find("LCMXO2-1200HC"), find("STM32G081RBT6")
    cases = [
        ("FRAME spelt FRAMES on sheet 6", name("FRAME", "FRAMES", 6), rows, trace, "signal FRAME is on sheets"),
        ("phase B's node called as phase A's on sheet 4", name("SWITCH_ON", "GNODE_A", 4), rows, trace, "net GNODE_A joins sheets"),
        ("+9V at the speaker", put(find("R1210_47R", "AMP_5V"), pin(find("R1210_47R", "AMP_5V"), "+5V"), "+9V"), rows, trace, "net +9V joins sheets"),
        ("fourth receiver on REQ's line", put(find("BSS138", "FOURTH"), "2", "REQ"), rows, trace, "is driven 2 times"),
        ("the FPGA's READY on HEARTBEAT", put(f, pin(f, "READY_F"), "HEARTBEAT_F"), rows, trace, "signal READY: nothing drives it"),
        ("two outputs of the microcontroller joined through resistors", put(find("R0805_10k", "TONE", "KNOB_TOP"), pin(find("R0805_10k", "TONE", "KNOB_TOP"), "KNOB_TOP"), "NUMBER"), rows, trace, "STM32G081RBT6 pin"),
        ("LIGHT said to come from sheet 6", parts, [r | {"from_sheet": "6", "to_sheet": "4, 5"} if r["signal"] == "LIGHT" else r for r in rows], trace, "signal LIGHT: driven by"),
        ("TEMP left open at the microcontroller", put(m, pin(m, "TEMP"), "NC"), rows, trace, "is open without a reason"),
        ("a net with one end", put(m, pin(m, "TEMP"), "TEMP_X"), rows, trace, "net TEMP_X has one end"),
        ("0 V at the hole to the box", put("H1", "1", "GND"), rows, trace, "box: one hole"),
        ("a row of section 8 without a line", parts, rows, trace[:20] + trace[21:], "section 8, row 21"),
        ("the row about the power button's wire taken out", parts, rows, [t for t in trace if t["row_begins"] not in AHEAD], "which AHEAD names"),
        ("a part of section 8 taken out", {r: v for r, v in parts.items() if r != find("INA180A2")}, rows, trace, "no part INA180A2@IMOT_RAW"),
    ]
    missed = []
    for title, p, q, t, want in cases:
        got = faults([], p, types, q, t)
        hit = any(want in g for g in got)
        print(f"  {'found ' if hit else 'MISSED'} {title}" + ("" if hit else f": {got[:4]}"))
        missed += [] if hit else [title]

    def alone(k):
        t = (k / "9-sensors.kicad_sch").read_text()
        (k / "9-sensors.kicad_sch").write_text(t.replace('(global_label "FLOAT_D"', '(global_label "FLOAT_E"', 1))

    def undriven(k):
        t = (k / "fast.kicad_sch").read_text()
        (k / "fast.kicad_sch").write_text(t.replace('(global_label "CHASSIS"', '(global_label "GND"'))
    for title, edit, want in (("one label misspelt, seen by KiCad", alone, "single_global_label"), ("the box joined to ground directly, seen by KiCad or the list", undriven, "CHASSIS")):
        mm, p, ty = kicad(edit)
        hit = any(want in g for g in faults(mm, p, ty, rows, trace))
        print(f"  {'found ' if hit else 'MISSED'} {title}" + ("" if hit else f": {mm[:3]}"))
        missed += [] if hit else [title]
    print(f"{len(cases) + 2 - len(missed)} of {len(cases) + 2} planted faults found")
    return missed


if __name__ == "__main__":
    rows, trace = (list(csv.DictReader(open(FAST / f, newline=""))) for f in ("signals.csv", "kicad/faults.csv"))
    messages, parts, types = kicad()
    bad = faults(messages, parts, types, rows, trace)
    nets = {n for v in parts.values() for n in v[3].values()} - {"NC"}
    print("\n".join(bad) if bad else f"complete schematic: {len(parts)} parts, {len(nets)} nets, {sum(n == 'NC' for v in parts.values() for n in v[3].values())} open pins with a reason; KiCad has no message; "
          f"{len(trace)} rows of section 8 traced")
    if "--parts" in sys.argv:
        diff, here, trial = placed(parts)
        print(f"footprints: {here} in the netlist, {trial} in the trial")
        print("\n".join(f"  {k}: {a} drawn, {b} placed" for k, (a, b) in diff.items()))
    if "--selftest" in sys.argv:
        bad += selftest(messages, parts, types, rows, trace)
    sys.exit(bool(bad))
