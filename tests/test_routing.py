"""The juicer board's ROUTED copper (Step 9q Part B), checked on the committed board file.

INDEPENDENCE. As tests/test_placement.py: this file reads `hardware/juicer/juicer.kicad_pcb` with that
file's own reader and its own geometry, and restates the rules. It imports the generator only where the
generator itself is the subject (the guard, the record).

NEGATIVE CONTROLS. Every check returns its violations. test_each_routing_rule_can_fail runs each on a
copy of the board broken in exactly that rule, where it must return at least one.

What KiCad alone can say -- shorts, clearances, unconnected pads -- is left to KiCad's own DRC, run here on
the committed board as it stands (its fills included, not refilled).
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess

import pytest

from hardware.gen import fiber_links as FL
from hardware.gen import juicer_routing as R
from tests import copper_model as M
from tests.test_placement import (
    MOTOR_CORNER, PCB, REPO_ROOT, Board, _bond_hole, _fp_span, _net_no, _real, _run, _scratch, bbox, bbox_gap, circle, inside, kid,
    kids, moved, parse, poly_dist, seg_poly, sexpr, with_via, xy)

PRO = PCB.with_suffix(".kicad_pro")
ROUTING = PCB.with_name("routing.json")
FILLS = PCB.with_name("routing-fill.json")
OUTER = ("F.Cu", "B.Cu")

# floorplan.md Sec.7 and the net classes (hardware/gen/juicer_routing.py), restated.
CLOCKS = ("OSC_IN", "OSC_OUT", "XTAL_MID", "STEP_CLK", "GATED_STEP", "STEP")
CLASS_WIDTH = {**dict.fromkeys(("PACK_A_IN", "PACK_B_IN", "PACK_A", "PACK_B", "VCELL", "VBAT"), 0.5),
               **dict.fromkeys(("PHASE_A_1", "PHASE_A_2", "PHASE_B_1", "PHASE_B_2", "PHASE_A_RTN", "PHASE_B_RTN",
                                "PHASE_A_SENSE", "PHASE_B_SENSE"), 1.2),
               **dict.fromkeys(("+5V", "+3V3", "+5V_ABD", "+5V_ABD_PRE", "LDO3_IN"), 0.5),
               **dict.fromkeys(("WIT_LED_A", "WIT_LED_K", "STAT_LED_A", "STAT_LED_K"), 0.6), "CHASSIS": 2.0}
OSC_ROUTED_MAX = 20.0                    # mm, each oscillator net's whole track (this draft's: 18.3 is its longest)
STEP_MAX = 100.0                         # spec Sec.7.5, CK-002
LED_K_MAX = 10.0                         # each LED's cathode track, transmitter pin to driver drain
MOAT_CROSSERS = ("PHASE_A_DIR", "NOT_PHASE_A_DIR", "PHASE_B_DIR", "NOT_PHASE_B_DIR", "HOLD", "MOTOR_CUT_MCU", "+5V")
MOAT_W, MOAT_Y0, CROSS_Y_MAX = 1.5, 10.0, 11.5     # the opening is y 2-10; a crossing lane may cut the corner to 11.5


def seg_len(s) -> float:
    (a, c, *_rest) = s
    return math.hypot(c[0] - a[0], c[1] - a[1])


def on(b: Board, net: str):
    return [s for s in b.segments if s[4] == net]


def fills(text: str) -> dict[str, dict[str, list]]:
    """zone name -> layer -> filled polygons, from the board file."""
    out: dict = {}
    for z in kids(sexpr(text), "zone"):
        name = kid(z, "name")
        for f in kids(z, "filled_polygon"):
            out.setdefault(name[1] if name else "", {}).setdefault(kid(f, "layer")[1], []).append(
                [xy(p) for p in kids(kid(f, "pts"), "xy")])
    return out


def area(p) -> float:
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]))) / 2


# =============================================================================================
# The checks
# =============================================================================================
def check_kelvin(b: Board) -> list[str]:
    """Sec.7 rule 1 (4414fc pp.7-8). U4/U5 pins 7 (VIN) and 6 (SENSE) each have their own trace to their own
    FET's drain or source PAD: no pour over the pin, and nothing but that trace, that pin and that FET's pads
    on the trace's copper (so no load current in it)."""
    out = []
    fets = [f for f in b.fps.values() if "SiRA" in f.value or "PowerPAK" in f.lib]
    for u in ("U4", "U5"):
        for num in ("7", "6"):
            pin = b.pad(u, num)[0]
            for z in b.zones:
                if z.net == pin.net and not z.keepout and "F.Cu" in z.layers and any(inside(q, z.pts) for q in pin.poly):
                    out.append(f"{u}.{num}: inside the {z.name} pour")
            group, todo = [], [pin.poly]
            segs = [s for s in on(b, pin.net) if s[3] == "F.Cu"]
            others = [p for p in b.on_net(pin.net) if "F.Cu" in p.layers and p is not pin]
            hit = set()
            while todo:
                poly = todo.pop()
                for s in segs:
                    if s not in group and poly_dist(poly, seg_poly(s[0], s[1], s[2])) == 0:
                        group.append(s)
                        # Do not walk on past the FET's pad: what lies beyond it is the node itself.
                        reach = [p for p in others if poly_dist(p.poly, seg_poly(s[0], s[1], s[2])) == 0]
                        hit |= {p.ref for p in reach}
                        if not reach:
                            todo.append(seg_poly(s[0], s[1], s[2]))
            own = min((f for f in fets if any(p.net == pin.net for p in f.pads)),
                      key=lambda f: math.hypot(f.x - pin.x, f.y - pin.y)).ref
            if hit != {own}:
                out.append(f"{u}.{num}: its trace reaches {sorted(hit)}, want {own} alone")
            if any(math.hypot(v[0][0] - pin.x, v[0][1] - pin.y) < 2.0 for v in b.vias if v[2] == pin.net):
                out.append(f"{u}.{num}: a via on its trace")
    return out


def check_chassis(b: Board) -> list[str]:
    """Sec.7 rule 4 (BL-39): CHASSIS is one short track R13/C22 -> H5 on F.Cu, >= 1 mm wide, no via, no zone;
    no GND fill touches H5's pad (its rule area), so R13/C22 are GND's only way to the box."""
    out = []
    segs = on(b, "CHASSIS")
    if not segs:
        out.append("CHASSIS is not routed")
    if any(s[3] != "F.Cu" or s[2] < 1.0 for s in segs) or sum(map(seg_len, segs)) > 12.0:
        out.append("CHASSIS: want F.Cu tracks >= 1.0 mm wide, <= 12 mm in all")
    if any(v[2] == "CHASSIS" for v in b.vias) or any(z.net == "CHASSIS" for z in b.zones):
        out.append("CHASSIS: a via or a pour")
    pad = _bond_hole(b)[0].pads[0]
    for name, by in fills(b.text).items():
        for lay, polys in by.items():
            d = min(poly_dist(pad.poly, p) for p in polys)
            if d < 0.5:
                out.append(f"{name} on {lay} is {d:.2f} mm from the bond pad")
    return out


def check_crystal(b: Board) -> list[str]:
    """Sec.7 rule 9: the oscillator's three nets on F.Cu alone, no via, each <= OSC_ROUTED_MAX, with GND
    filled on In1 under every one of their tracks (CK-004)."""
    out = []
    gnd = fills(b.text).get("GND plane", {}).get("In1.Cu", [])
    for net in ("OSC_IN", "OSC_OUT", "XTAL_MID"):
        segs = on(b, net)
        length = sum(map(seg_len, segs))
        if not segs or any(s[3] != "F.Cu" for s in segs) or any(v[2] == net for v in b.vias):
            out.append(f"{net}: not on F.Cu alone")
        if length > OSC_ROUTED_MAX:
            out.append(f"{net}: {length:.1f} mm")
        out += _over_gnd(net, segs, gnd)
    return out


def _over_gnd(net, segs, gnd) -> list[str]:
    """Points every 0.5 mm along the tracks with no GND fill under them, but within 1 mm of a hole (a via or
    pin clears the plane round itself: that is not a cut)."""
    missing = []
    for a, c, *_ in segs:
        n = max(1, math.ceil(math.hypot(c[0] - a[0], c[1] - a[1]) / 0.5))
        for i in range(n + 1):
            q = (a[0] + (c[0] - a[0]) * i / n, a[1] + (c[1] - a[1]) * i / n)
            if not any(inside(q, p) for p in gnd):
                missing.append(q)
    run, out = [], []
    for q in missing:
        run = run + [q] if run and math.hypot(q[0] - run[-1][0], q[1] - run[-1][1]) <= 0.75 else [q]
        if math.hypot(q[0] - run[0][0], q[1] - run[0][1]) > 2.0:
            out.append(f"{net}: no GND under it round ({q[0]:.1f}, {q[1]:.1f})")
    return out


# The request hold-off's and the dose start's timing nodes (Step 9t: 10-47 kOhm, 1 nF), U16's own, and the gate output
# that counts a reward: (longest, mm). A spike on one is a reward too many or too few.
QUIET = {"DOSE_START_RC": 10, "REQ_WAIT_RC": 10, "REQ_WAIT_RCB": 12, "REWARD_EDGE_N_RC": 10, "REWARD_EDGE_N_RCB": 12,
         "PRESET_LOAD_N_RC": 10, "PRESET_LOAD_N_RCB": 15, "REWARD_COUNT_P": 25, "REWARD_IN": 300}
QUIET_GAP = 0.6                                     # mm, four times the least gap, from what switches fast or hard


def check_request_nodes(b: Board) -> list[str]:
    """Short, and off the step clock, the encoder's lines and the motor's phases."""
    loud = [s for s in b.segments if re.match(r"(GATED_)?STEP(_CLK)?$|ENCODER_|PHASE_[AB]_[12]$", s[4])]
    out = []
    for net, most in QUIET.items():
        segs = on(b, net)
        if not segs or sum(map(seg_len, segs)) > most:
            out.append(f"{net}: {sum(map(seg_len, segs)):.1f} mm, {most} at most")
        near = {o[4] for s in segs for o in loud if s[3] == o[3]
                and poly_dist(seg_poly(*s[:3]), seg_poly(*o[:3])) < QUIET_GAP}
        out += [f"{net}: under {QUIET_GAP} mm from {n}" for n in sorted(near)]
    return out


def check_request_tap(b: Board) -> list[str]:
    """R-L113: with any one track of REWARD_IN cut, U50's input still has R222 or the driver, U205; and no via stands
    between U50.6 and R222."""
    r, out = M.Rail(b, "REWARD_IN"), []
    for i, s in enumerate(r.segs):
        if not {"R222.1", "U205.2"} & r.joined_to("U50.6", {i}):
            out.append(f"U50.6 floats with the track at {s[0]} cut")
    r.vias, r.links = [], [q for q in r.links if not any(n[0] == "v" for n in q)]
    if "R222.1" not in r.joined_to("U50.6"):
        out.append("U50.6 reaches R222 through a via")
    return out


CUT_NEAR, CUT_COUPLED = 2.0, 110.0      # mm: within the first a track counts as coupling with its whole capacitance


def cut_coupling(b: Board) -> dict[str, float]:
    """mm of MOTOR_CUT_MCU within CUT_NEAR of the direction lines, and of the motor's phases, on its layer. Beside them its
    whole capacitance is taken as coupled, as hardware/spice/motor_cut.py takes 110 mm (gate peak 0.32 V)."""
    out = {"direction": 0.0, "lead": 0.0}
    for what, name in (("direction", r"(NOT_)?PHASE_[AB]_DIR$"), ("lead", r"PHASE_[AB]_[12]$")):
        loud = [s for s in b.segments if re.match(name, s[4])]
        for a, c, w, lay, _n in on(b, "MOTOR_CUT_MCU"):
            n = max(1, math.ceil(math.dist(a, c) / 0.25))
            for i in range(n):
                p = [a[k] + (c[k] - a[k]) * (i + 0.5) / n for k in (0, 1)]
                if any(o[3] == lay and _to_line(p, o[0], o[1]) - (w + o[2]) / 2 < CUT_NEAR for o in loud):
                    out[what] += math.dist(a, c) / n
    return out


def check_motor_cut(b: Board) -> list[str]:
    """The motor cut-off's gate (Step 9t fix round 5): while the MCU is in reset only R223 holds it low. So R223 has its own
    short way to the gate, with no via, and a break anywhere else leaves it there; and the long track couples to the
    direction lines and the motor's leads no more than motor_cut.py allows."""
    r, out = M.Rail(b, "MOTOR_CUT_MCU"), []
    if "U56.44" not in r.joined_to("Q203.1"):
        out.append("U56.44 does not reach Q203's gate")
    link = [i for i in range(len(r.segs)) if "R223.1" not in r.joined_to("Q203.1", {i})]
    if (mm := sum(seg_len(r.segs[i]) for i in link)) > 4.0:
        out.append(f"{mm:.1f} mm of track whose break leaves the gate floating")
    r.vias, r.links = [], [q for q in r.links if not any(n[0] == "v" for n in q)]
    if "R223.1" not in r.joined_to("Q203.1"):
        out.append("Q203's gate reaches R223 through a via")
    out += [f"{mm:.0f} mm beside a {what}" for what, mm in cut_coupling(b).items() if mm > CUT_COUPLED]
    near = {o[4] for s in on(b, "MOTOR_CUT_MCU") for o in b.segments if s[3] == o[3] and re.match(r"PHASE_[AB]_[12]$", o[4])
            and poly_dist(seg_poly(*s[:3]), seg_poly(*o[:3])) < QUIET_GAP}
    return out + [f"MOTOR_CUT_MCU: under {QUIET_GAP} mm from {n}" for n in sorted(near)]


def check_step_clock(b: Board) -> list[str]:
    """Sec.7 rule 10 (CK-001 as amended, CK-002): on the outer layers, < 100 mm, over unbroken GND."""
    out = []
    planes = fills(b.text).get("GND plane", {})
    for net in ("STEP_CLK", "GATED_STEP", "STEP"):
        segs = on(b, net)
        if not segs or any(s[3] not in OUTER for s in segs):
            out.append(f"{net}: not on an outer layer")
        if sum(map(seg_len, segs)) >= STEP_MAX:
            out.append(f"{net}: {sum(map(seg_len, segs)):.0f} mm (CK-002)")
        for lay, under in (("F.Cu", "In1.Cu"), ("B.Cu", "In2.Cu")):
            out += _over_gnd(net, [s for s in segs if s[3] == lay], planes.get(under, []))
    return out


def check_planes_are_whole(b: Board) -> list[str]:
    """R-L80: In1 and In2 are GND planes. No track of any net on them, and no zone but GND's."""
    out = [f"{s[4]}: a track on {s[3]}" for s in b.segments if s[3] not in OUTER]
    out += [f"{z.name}: {z.net} on {lay}" for z in b.zones if z.net not in ("", "GND") for lay in z.layers if lay not in OUTER]
    return out


def check_moat(b: Board) -> list[str]:
    """Sec.7 rule 5: GND's fill crosses the motor corner's moat only at the opening, on every layer; and the
    nets that cross do it at the opening (its lane may cut the moat's corner, to CROSS_Y_MAX)."""
    out = []
    x1, y1 = MOTOR_CORNER[2], MOTOR_CORNER[3]
    legs = [[(x1 + f, y) for y in _steps(MOAT_Y0 + 0.2, y1 + MOAT_W)] for f in (0.2, MOAT_W / 2, MOAT_W - 0.2)]
    legs += [[(x, y1 + f) for x in _steps(0.6, x1)] for f in (0.2, MOAT_W / 2, MOAT_W - 0.2)]
    for name, by in fills(b.text).items():
        for lay, polys in by.items():
            if any(inside(q, p) for p in polys for leg in legs for q in leg):
                out.append(f"{name} fills the moat on {lay}")
    for a, c, _w, lay, net in b.segments:
        n = max(1, math.ceil(math.hypot(c[0] - a[0], c[1] - a[1]) / 0.25))
        for i in range(n + 1):
            x, y = a[0] + (c[0] - a[0]) * i / n, a[1] + (c[1] - a[1]) * i / n
            if (x1 < x < x1 + MOAT_W and CROSS_Y_MAX < y < y1 + MOAT_W) or (y1 < y < y1 + MOAT_W and x < x1 + MOAT_W):
                out.append(f"{net} crosses the moat on {lay} at ({x:.1f}, {y:.1f})")
                break
    return out


def _steps(a, c, d=0.5):
    return [a + i * d for i in range(int((c - a) / d) + 1)]


def check_led_loops(b: Board) -> list[str]:
    """Sec.7 rule 4: each LED's cathode track is short, wide, and on one layer with no via; the anode's
    zone is filled over its three pins on both outer layers."""
    out = []
    got = fills(b.text)
    for u, k, a in (("U206", "WIT_LED_K", "WIT_LED_A"), ("U207", "STAT_LED_K", "STAT_LED_A")):
        segs = on(b, k)
        if not segs or len({s[3] for s in segs}) != 1 or any(v[2] == k for v in b.vias):
            out.append(f"{k}: not one track on one layer")
        if sum(map(seg_len, segs)) > LED_K_MAX or any(s[2] < 0.6 for s in segs):
            out.append(f"{k}: longer than {LED_K_MAX} mm or under 0.6 mm wide")
        zone = next((v for n, v in got.items() if n.startswith(f"{u} anode copper")), {})
        for lay in OUTER:
            if sum(map(area, zone.get(lay, []))) < 100.0:
                out.append(f"{a}: its anode copper is not filled on {lay}")
    return out


def check_receiver_apart(b: Board) -> list[str]:
    """Sec.7 rule 4: REWARD_IN_RAW runs from U204 to its filter alone, no nearer than 5 mm to an LED track."""
    out = []
    raw = [seg_poly(s[0], s[1], s[2]) for s in on(b, "REWARD_IN_RAW")]
    if not raw:
        return ["REWARD_IN_RAW is not routed"]
    for net in ("WIT_LED_A", "WIT_LED_K", "STAT_LED_A", "STAT_LED_K"):
        for s in on(b, net):
            d = min(poly_dist(r, seg_poly(s[0], s[1], s[2])) for r in raw)
            if d < 5.0:
                out.append(f"REWARD_IN_RAW is {d:.1f} mm from {net}")
    return out


def check_widths(b: Board) -> list[str]:
    """No track under PCBWay's standard 0.15; each class's own width but for the Kelvin traces and the last
    NECK mm at a pad too narrow for it."""
    out = [f"{s[4]}: {s[2]} mm" for s in b.segments if s[2] < 0.15]
    for net, w in CLASS_WIDTH.items():
        if net in RAIL_SOURCE:                      # check_rail_stretches
            continue
        thin = [s for s in on(b, net) if s[2] < w - 1e-6]
        run = sum(map(seg_len, thin))
        if run > NECK.get(net, 0.0):
            out.append(f"{net}: {run:.1f} mm under its class's {w} mm")
    return out


def _to_line(p, a, c) -> float:
    n = math.dist(a, c) ** 2
    u = max(0.0, min(1.0, ((p[0] - a[0]) * (c[0] - a[0]) + (p[1] - a[1]) * (c[1] - a[1])) / n)) if n else 0.0
    return math.dist(p, (a[0] + u * (c[0] - a[0]), a[1] + u * (c[1] - a[1])))


def check_joints(b: Board) -> list[str]:
    """Where a track's end meets another track of its net, it lies on that track's middle line (or both end in one
    pad or via). KiCad calls two tracks joined when their round ends touch at all: at 19 joints of Step 9q's board they
    overlapped by 0.009-0.1 mm of 0.15, and PCBWay's etch may take 0.03 of that."""
    segs, vias, pads = {}, {}, {}
    for s in b.segments:
        segs.setdefault((s[4], s[3]), []).append(s)
    for at, d, net in b.vias:
        vias.setdefault(net, []).append((at, d))
    for p in b.pads():
        pads.setdefault(p.net, []).append(p)
    out = []
    for (net, lay), run in segs.items():
        for s in run:
            for e in s[:2]:
                if any(math.dist(e, at) < d / 2 for at, d in vias.get(net, [])) or any(
                        lay in p.layers and inside(e, p.poly) for p in pads.get(net, [])):
                    continue
                gaps = [g for q in run if q is not s and (g := _to_line(e, q[0], q[1])) < (s[2] + q[2]) / 2]
                if gaps and min(gaps) > 0.02:
                    out.append(f"{net} on {lay} at ({e[0]:.2f}, {e[1]:.2f}): {min(gaps):.3f} mm apart, not joined")
    return out


# Ruling R-L109: a thin stretch of a rail is judged by what it carries, not by its length.
RAIL_SOURCE = {"+5V": "U1.4", "+3V3": "U2.4"}
THIN, DROP_MAX, RISE_MAX = 0.3, 0.025, 10.0         # mm; V along one stretch; C
CAP_MAX = 8.0                                       # mm, an IC's supply pin to the capacitor that counts as its own
V5 = 5.5                                            # the highest either rail can be (rounded up)
# mA into a part's own supply pins, at worst. Allowances (A) stand above any figure the maker gives.
SUPPLY_MA = {"HFBR-2412TZ": 10.0,                   # AV02-0176EN: ICCL 10 max
             "STM32G030C8Tx": 100.0,                # DS12991 rev 6 Table 19: IVDD's absolute maximum
             "MCP6002": 1.0,                        # A: 2 x 0.17 max quiescent
             "74HC4060": 15.0}                      # A: it runs the 11.0592 MHz crystal
LOGIC_MA = 5.0                                      # A: any other logic IC, static, switching and input-level current
PART_MA = {"J6": 14.0,                              # Boxer D9032.003 p.7: the encoder, 14 max
           "J11": 5.0}                              # A: a debug probe's level sense


def _supply_pins(f) -> set[str]:
    """An IC's VCC pins (its other pins on the rail are inputs held high)."""
    known = {"U53": {"8"}, "U208": {"8"}, "U50": {"8"}, "U204": {"2"}, "U56": {"4", "5", "6"}}
    return known.get(f.ref, {str(len(f.pads))})


def _ohms(value: str) -> float:
    m = re.match(r"([\d.]+)([RkM]?)", value)
    return float(m[1]) * {"R": 1, "": 1, "k": 1e3, "M": 1e6}[m[2]]


def rail_loads(b: Board, net: str) -> dict[str, float]:
    """Amps out of `net` at each pad, all at their worst at once: a resistor as if its other end stood at GND (so
    43 ohm to a fiber LED counts 128 mA against the 98.7 the interface document gives); an IC its own supply
    current and every resistor on any of its signals; a switch whatever stands behind it; a capacitor nothing."""
    parts = b.fps
    on_net: dict[str, set[str]] = {}
    for f in parts.values():
        for p in f.pads:
            on_net.setdefault(p.net, set()).add(f.ref)

    def drawn(ref, skip=(net, "GND", "")):
        nets = {p.net for p in parts[ref].pads} - set(skip)
        return sum(V5 / _ohms(parts[r].value) for r in {r for n in nets for r in on_net[n]} if re.match(r"R\d", r))
    out = {}
    for f in parts.values():
        mine = sorted({p.num for p in f.pads if p.net == net})
        if not mine or f"{f.ref}.{mine[0]}" == RAIL_SOURCE[net] or f.ref[0] in "C":
            continue
        if f.ref[0] == "R":
            amps, pins = V5 / _ohms(f.value), mine
        elif f.ref in PART_MA:
            amps, pins = PART_MA[f.ref] / 1e3, mine
        elif f.ref[0] == "U":
            pins = sorted(_supply_pins(f) & set(mine))
            amps = SUPPLY_MA.get(f.value.split()[0], LOGIC_MA) / 1e3 + drawn(f.ref)
            assert pins, f"{f.ref}: which pin is its supply?"
        elif f.ref[0] in "SDT":
            amps, pins = drawn(f.ref), mine
        else:
            raise AssertionError(f"{f.ref} ({f.value}) on {net}: what does it draw?")
        out.update({f"{f.ref}.{n}": amps / len(pins) for n in pins})
    return out


# The least supply each part's own data sheet names, V, for every IC on a regulated rail (U4 and U5 stand at the pack).
LEAST_SUPPLY = [(r"HFBR-2412TZ", 4.75),             # AV02-0176EN p.26: every characteristic is stated for 4.75-5.25
                (r"(SN)?74HCT", 4.5), (r"(SN)?74HC\d", 2.0),    # Nexperia 74HC_HCT74 Table 5, and TI's the same
                (r"SN74LVC", 1.65),                 # SCES557E; SCES217 and SCES366 the same
                (r"STM32G030", 2.0),                # DS12991 rev 6
                (r"MCP6002", 1.8)]                  # DS21733
ENCODER_V = 3.0                                     # Boxer D9032.003 p.7: 3.0-5.5 V
RAIL_LOW = {"+5V": FL.V5_MIN, "+3V3": 3.172}        # gen_juicer_power.py: each regulator's low corner
LEAD_OHM = 2 * 0.3 * 0.213 * 1.2 + 4 * 0.02     # the encoder's 30 cm of 28 AWG out and back, hot, and four contacts


def supplies(b: Board) -> dict[str, tuple[float, float]]:
    """{part: (least volts at its supply pin, volts over its data sheet's least)}: each regulator's low corner less what
    the board loses with every load at its worst at once; for J6 less its lead too; and the fiber LEDs' resistors,
    against what gives the LED the 60 mA the optical budget starts from."""
    out = {}
    for net, low in RAIL_LOW.items():
        loads = rail_loads(b, net)
        drop, _flow = M.Rail(b, net).solve(RAIL_SOURCE[net], loads)
        for f in b.fps.values():
            pins = [p.num for p in f.pads if p.net == net]
            if not pins or f"{f.ref}.{pins[0]}" == RAIL_SOURCE[net]:
                continue
            if f.ref[0] == "U":
                pins = sorted(_supply_pins(f) & set(pins))
                least = next(v for pat, v in LEAST_SUPPLY if re.match(pat, f.value))
            elif f.ref == "J6":
                least = ENCODER_V
            elif f.ref in ("R213", "R215"):
                least = FL.VF_MAX_60 + FL.IF_RATED * (FL.R_LED * (1 + FL.R_LED_TOL) + FL.RDS_ON_HOT)
            else:
                continue
            v = low - max(drop["p", f"{f.ref}.{n}"] for n in pins) - (loads["J6.1"] * LEAD_OHM if f.ref == "J6" else 0.0)
            out[f.ref] = (v, v - least)
    return out


def check_supplies(b: Board) -> list[str]:
    """Every IC, the encoder and the fiber LEDs have the supply their data sheets ask for, the encoder 100 mV over it;
    and the encoder's high (its supply less 0.5 V) is 100 mV over what the CD74HC14 may ask (SCHS129G: VT+ 3.15 V
    at 4.5 V, 4.2 V at 6 V)."""
    v = supplies(b)
    out = [f"{ref}: {volts:.3f} V, {1e3 * over:.0f} mV over its least" for ref, (volts, over) in v.items()
           if over < (0.1 if ref == "J6" else 0.0)]
    if v["J6"][0] - 0.5 < 3.15 + (FL.V5_MIN - 4.5) * 0.7 + 0.1:                # the gate at its highest supply
        out.append(f"J6: a high of {v['J6'][0] - 0.5:.2f} V into U202")
    return out


def rail_stretches(b: Board, net: str) -> list[dict]:
    """Each stretch of `net` under THIN, its tapers up to the class's width with it (or one taper would make two
    short stretches of a long one): what hangs on it, and what that does to it."""
    rail, loads = M.Rail(b, net), rail_loads(b, net)
    drop, flow = rail.solve(RAIL_SOURCE[net], loads)
    out = []
    for g in rail.stretches(CLASS_WIDTH[net]):
        if min(rail.segs[i][2] for i in g) >= THIN - 1e-6:
            continue
        v = [x for n, x in drop.items() if n[0] == "s" and n[1] in g]
        past = {p.split(".")[0] + "." + p.split(".")[1] for p in (f"{q.ref}.{q.num}" for q in b.on_net(net))} - rail.joined_to(
            RAIL_SOURCE[net], frozenset(g))
        ics = {p.split(".")[0] for p in past if p[0] == "U" and p.split(".")[1] in _supply_pins(b.fps[p.split(".")[0]])}
        caps = {p.split(".")[0] for p in past if p[0] == "C"}
        alone = []
        for ic in sorted(ics):                       # each its own: the nearest one no other IC has taken
            pin = next(q for q in b.fps[ic].pads if q.num in _supply_pins(b.fps[ic]))
            near = sorted((math.dist((pin.x, pin.y), (q.x, q.y)), q.ref) for c in caps for q in b.pad(c, "1") + b.pad(c, "2") if q.net == net)
            if near and near[0][0] <= CAP_MAX:
                caps.discard(near[0][1])
            else:
                alone.append(ic)
        segs = [rail.segs[i] for i in g]
        out.append({"net": net, "at": segs[0][0], "mm": sum(map(seg_len, segs)), "w": min(s[2] for s in segs),
                    "a": max(flow[i] for i in g), "drop": max(v) - min(v),
                    "rise": max(M.rise(flow[i], rail.segs[i][2] * M.T_CU) for i in g), "past": sorted(past), "alone": alone})
    return out


def check_rail_stretches(b: Board) -> list[str]:
    """R-L109: every stretch of +5V or +3V3 under 0.3 mm, with every load past it at its worst case, on the thinnest
    copper, hot: at most 25 mV along it, under 10 C of rise, and every IC past it with a capacitor of its own on its
    side."""
    out = []
    for net, src in RAIL_SOURCE.items():
        gone = {f"{p.ref}.{p.num}" for p in b.on_net(net)} - M.Rail(b, net).joined_to(src)
        if gone:
            out.append(f"{net}: {sorted(gone)} not joined to {src}")
            continue
        for s in rail_stretches(b, net):
            what = f"{net}: {s['mm']:.1f} mm of {s['w']} at {s['at'][0]:.1f}, {s['at'][1]:.1f}"
            if s["drop"] > DROP_MAX:
                out.append(f"{what}: {1e3 * s['drop']:.0f} mV")
            if s["rise"] >= RISE_MAX:
                out.append(f"{what}: {s['rise']:.0f} C")
            out += [f"{what}: {ic} has no capacitor past it" for ic in s["alone"]]
    return out


# PACK_x and VCELL: the Kelvin traces. CHASSIS: between C22 and R13. PHASE_x_SENSE: the tap to the current loop's
# amplifier, which carries no motor current (that is the pour, check_power_pours).
NECK: dict[str, float] = {"PACK_A": 2.3, "PACK_B": 2.3, "VCELL": 9.0, "CHASSIS": 4.0,
                          "PHASE_A_SENSE": 8.0, "PHASE_B_SENSE": 8.0}


def check_thermal_vias(b: Board) -> list[str]:
    """TV-001: at least 9 GND vias under each regulator's tab."""
    out = []
    for u in ("U1", "U2", "U3"):
        tab = max((p for p in b.fps[u].pads if p.net == "GND"), key=lambda p: area(p.poly))
        n = sum(1 for (x, y), _d, net in b.vias if net == "GND" and inside((x, y), tab.poly))
        if n < 9:
            out.append(f"{u}: {n} vias under its tab")
    return out


def check_power_pours(b: Board) -> list[str]:
    """A pour that carries the pack's or the motor's current is not cut. KiCad calls a net joined when any
    copper joins it, so a signal track across the motor's return leaves DRC clean and the current in one 0.3 mm
    via (found so in Step 9q). Foreign track inside a pour's outline, on its layer, is at most CUT_MAX mm."""
    out = []
    for net in POURS:
        zs = [z for z in b.zones if z.net == net and z.keepout == {}]
        if not zs:
            out.append(f"{net}: no pour")
        for z in zs:
            for lay in z.layers:
                cut: dict[str, float] = {}
                for a, c, _w, seg_lay, other in b.segments:
                    if seg_lay == lay and other != net:
                        length = math.hypot(c[0] - a[0], c[1] - a[1])
                        k = max(1, round(length / 0.1))
                        mids = [(a[0] + (c[0] - a[0]) * (i + .5) / k, a[1] + (c[1] - a[1]) * (i + .5) / k) for i in range(k)]
                        cut[other] = cut.get(other, 0.0) + length * sum(inside(p, z.pts) for p in mids) / k
                out += [f"{z.name} on {lay}: {mm:.1f} mm of {other}" for other, mm in cut.items() if mm > CUT.get(other, CUT_MAX)]
    return out


def check_power_pours_in_one_piece(b: Board) -> list[str]:
    """Nor does a short track cut one: every pour of those nets, every GND plate that returns their current or
    takes a regulator's heat, and both anodes' copper is filled as one piece on each of its layers (a 2.0 mm track
    across the VBAT pour at Q1 was within CUT_MAX, and split it)."""
    got = fills(b.text)
    out = []
    for z in b.zones:
        if z.keepout == {} and z.name != "GND plane":
            out += [f"{z.name} on {lay}: {n} pieces" for lay in z.layers
                    if (n := len(got.get(z.name, {}).get(lay, []))) != 1]
    return out


POURS = ("PACK_A_IN", "PACK_B_IN", "PACK_A", "PACK_B", "VCELL", "VBAT", "PHASE_A_RTN", "PHASE_B_RTN",
         "PHASE_A_SENSE", "PHASE_B_SENSE")
CUT_MAX = 2.0           # PACK_x's sense lead leaves R1's and R2's pads over the pour's own edge: 1.9 mm
# C25 stands in pack A's pour and its lead with it; the pour is drawn wide on its other side (0.7 A/mm at 1.36 A).
CUT = {"PACK_A_SENSE": 4.5}


def _sheet(b: Board, net: str, box, **kw) -> M.Sheet:
    got: dict[str, list] = {}
    by = fills(b.text)
    for z in b.zones:
        if z.net == net and z.keepout == {}:
            for lay, polys in by.get(z.name, {}).items():
                got.setdefault(lay, []).extend(polys)
    return M.Sheet(b, net, got, box, **kw)


# (net, from, to, amps, grid mm, box or None for the pads' own). 1.36 A: the pack's peak. 1.0 A: a phase, rated.
Q2S, Q5S, Q1S = ([(q, n) for n in "123"] for q in ("Q2", "Q5", "Q1"))
POUR_PATHS = [
    ("PACK_A_IN", [("J1", "1")], [("F2", "1")], 1.36, 0.1, (85, 2, 103, 12)),
    ("PACK_B_IN", [("J3", "1")], [("F3", "1")], 1.36, 0.1, (117, 2, 135, 12)),
    ("PACK_A", [("F2", "2")], [("Q2", "5")], 1.36, 0.1, (98, 2, 114, 22)),
    ("PACK_B", [("F3", "2")], [("Q5", "5")], 1.36, 0.1, (130, 2, 146, 22)),
    ("VCELL", Q2S, Q1S, 1.36, 0.1, (98, 10, 158, 30)),
    ("VCELL", Q5S, Q1S, 1.36, 0.1, (98, 10, 158, 30)),
    ("VBAT", [("Q1", "5")], [("Q8", "3"), ("Q9", "3")], 1.0, 0.2, (5, 2, 160, 36)),
    ("VBAT", [("Q1", "5")], [("Q15", "3"), ("Q16", "3")], 1.0, 0.2, (5, 2, 160, 36)),
    ("VBAT", [("Q1", "5")], [("Q8", "3"), ("Q9", "3"), ("Q15", "3"), ("Q16", "3")], 1.36, 0.2, (5, 2, 160, 36)),
    ("VBAT", [("Q1", "5")], [("U1", "1")], 0.8, 0.2, (115, 8, 160, 36)),
    ("VBAT", [("Q1", "5")], [("U2", "1")], 0.4, 0.2, (115, 8, 160, 36)),
    ("PHASE_A_RTN", [("Q10", "3")], [("Q12", "2")], 1.0, 0.1, (20, 8, 46, 30)),
    ("PHASE_A_RTN", [("Q11", "3")], [("Q12", "2")], 1.0, 0.1, (20, 8, 46, 30)),
    ("PHASE_B_RTN", [("Q17", "3")], [("Q19", "2")], 1.0, 0.1, (57, 8, 83, 30)),
    ("PHASE_B_RTN", [("Q18", "3")], [("Q19", "2")], 1.0, 0.1, (57, 8, 83, 30)),
    ("PHASE_A_SENSE", [("Q12", "3")], [("R69", "1")], 1.0, 0.1, (25, 8, 46, 30)),
    ("PHASE_B_SENSE", [("Q19", "3")], [("R80", "1")], 1.0, 0.1, (62, 8, 83, 30)),
]
VIA_SHARE = 0.5         # of what 10 C allows a via's barrel


def _barrel(size: float) -> float:
    """What a via's barrel carries at 10 C."""
    return 0.048 * 10 ** 0.44 * (math.pi * M.DRILL[size] * M.T_PLATE / 0.0254 ** 2) ** 0.725


def pour_paths(b: Board) -> list[dict]:
    """Each path's narrowest width, taken as the current over its highest density: at or under the true one, since
    current crowds at a corner of copper wider than that."""
    out, sheets = [], {}
    for net, src, snk, amps, h, box in POUR_PATHS:
        if (net, box) not in sheets:
            sheets[net, box] = _sheet(b, net, box, h=h)
        got = sheets[net, box].solve(src, snk, amps)
        size = {at: s for at, s, n in b.vias if n == net}
        worst = max(((a / _barrel(size[at]), a, at) for at, a in got["vias"].items() if at in size), default=(0.0, 0.0, None))
        out.append({"net": net, "from": src[0][0], "to": snk[0][0], "a": amps, "r": got["r"], "at": got["at"],
                    "w": amps / got["peak"] if got["peak"] < math.inf else 0.0, "need": M.width_for(amps), "via": worst})
    return out


ETCH = 0.8              # PCBWay's normal width tolerance is 20 % (capabilities page, "width tolerance")


def check_pour_widths(b: Board) -> list[str]:
    """Every pour that carries the pack's or the motor's current is at its narrowest, etched 20 % under, as wide as
    that current needs at 10 C, and no via in it takes more than half of what its barrel may."""
    out = []
    for p in pour_paths(b):
        what = f"{p['net']}, {p['from']} to {p['to']}"
        if p["w"] * ETCH < p["need"]:
            out.append(f"{what}: {p['w']:.2f} mm at {p['at']}, {p['need']:.2f} needed after etching")
        if p["via"][0] > VIA_SHARE:
            out.append(f"{what}: {p['via'][1]:.2f} A in the via at {p['via'][2]}")
    return out


# Where real current enters or leaves GND, A: the packs' pins, the phases' sense resistors, the fiber LEDs' drivers and
# the packs' surge clamps (at the pack's own peak: a surge is shorter than copper takes to warm).
GND_LOADS = [("J1", "2", 1.36), ("J3", "2", 1.36), ("R69", "2", 1.0), ("R80", "2", 1.0), ("Q201", "2", 0.128),
             ("Q202", "2", 0.128), ("D2", "2", 1.36), ("D3", "2", 1.36)]
WAY_SHARE = 0.75        # of the part's current, in any one connection
PLANES = ("In1.Cu", "In2.Cu")


def ground_returns(b: Board) -> list[dict]:
    """Each part's connections to the GND planes and the share of its current each carries, with the planes 8 mm away
    as the far end. A pin's connections are the separate pieces of copper (a thermal relief's spokes) that leave it on
    each layer; a surface pad's are the vias and pins its plate reaches the planes by. Under 1 % does not count."""
    out = []
    for ref, num, amps in GND_LOADS:
        p, = b.pad(ref, num)
        s = _sheet(b, "GND", (p.x - 8, max(b.edge[1], p.y - 8), p.x + 8, p.y + 8), layers=("F.Cu", *PLANES, "B.Cu"), h=0.1)
        got = s.solve([(ref, num)], s.rim(PLANES), amps)
        ways = [] if got["v"] is None else [a for _l, a in s.spokes(ref, num, got["v"])] if p.kind == "thru_hole" else list(
            got["vias"].values())
        size = {at: d for at, d, n in b.vias if n == "GND"}
        out.append({"ref": ref, "a": amps, "ways": sorted((w / amps for w in ways if w > 0.01 * amps), reverse=True),
                    "via": max((a / _barrel(size[at]) for at, a in got["vias"].items() if at in size), default=0.0)})
    return out


def check_ground_returns(b: Board) -> list[str]:
    """A part that puts real current into GND, or takes it out, does so by two connections or more, none with over
    three quarters of it, and by no via over half of what its barrel may carry."""
    out = []
    for g in ground_returns(b):
        n, most = len(g["ways"]), max(g["ways"], default=0.0)
        if n < 2 or most > WAY_SHARE:
            out.append(f"{g['ref']}: {n} connections to GND, {100 * most:.0f} % in one")
        if g["via"] > VIA_SHARE:
            out.append(f"{g['ref']}: {100 * g['via']:.0f} % of a via's current")
    return out


BOARD_NAME = "wl-xreward rev A 2026-12"          # the owner's words, 2026-12-23
SILK_MIN, STROKE_MIN = 0.8, 0.15                # mm, PCBWay's published legend minimums


def check_board_name(b: Board) -> list[str]:
    """The board's name, version and date once on the front silkscreen, at the fab's least size or larger, and
    0.2 mm or more clear of every pad, via, hole, courtyard and other silkscreen text."""
    found = [g for g in kids(sexpr(b.text), "gr_text") if g[1] == BOARD_NAME and kid(g, "layer")[1] == "F.SilkS"]
    boxes = [box for text, box in b.silk if text == BOARD_NAME]
    if len(found) != 1 or len(boxes) != 1:
        return [f"{len(found)} names on F.SilkS"]
    font = kid(kid(found[0], "effects"), "font")
    out = []
    if min(float(v) for v in kid(font, "size")[1:]) < SILK_MIN or float(kid(font, "thickness")[1]) < STROKE_MIN:
        out.append(f"too small to print: {font}")
    box = boxes[0]
    things = [(f"pad {p.ref}.{p.num}", bbox(p.poly)) for p in b.pads()]
    things += [(f"{f.ref}'s courtyard", f.crtyd) for f in b.fps.values() if f.crtyd]
    things += [(f"text {t!r}", bx) for t, bx in b.silk if t != BOARD_NAME]
    things += [(f"via of {v[2]}", bbox(circle(*v[0], 0.4))) for v in b.vias]
    out += [f"the name runs over {what}" for what, bx in things if bbox_gap(box, bx) < 0.2]
    return out


def check_drawn(b: Board) -> list[str]:
    """Every track and via drawn in juicer_routing.py is on the board, whole: the router's clean-up took HOLD's lane
    through the moat's opening off once, and DRC was clean without it (Step 9q)."""
    def track(net, lay, w, a, c):
        return net, lay, round(w, 3), frozenset((round(x, 3), round(y, 3)) for x, y in (a, c))
    have = {track(s[4], s[3], s[2], s[0], s[1]) for s in b.segments}
    vias = {(net, round(x, 3), round(y, 3), round(d, 3)) for (x, y), d, net in b.vias}
    out = [f"{net}: no drawn track ({x0:g}, {y0:g}) to ({x1:g}, {y1:g}) on {lay}" for net, lay, w, x0, y0, x1, y1 in R.drawn_tracks()
           if track(net, lay, w, (x0, y0), (x1, y1)) not in have]
    return out + [f"{net}: no drawn via at ({x:g}, {y:g})" for net, x, y, d, _hole in R.drawn_vias()
                  if (net, round(x, 3), round(y, 3), round(d, 3)) not in vias]


CHECKS = [check_kelvin, check_chassis, check_crystal, check_step_clock, check_request_nodes, check_request_tap, check_motor_cut, check_planes_are_whole, check_moat,
          check_led_loops, check_receiver_apart, check_widths, check_joints, check_thermal_vias,
          check_power_pours, check_power_pours_in_one_piece, check_board_name, check_rail_stretches, check_supplies,
          check_pour_widths, check_ground_returns, check_drawn]


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_routed_board_keeps_its_rules(check):
    assert check(_real()) == []


# --- negative controls -----------------------------------------------------------------------
def with_track(text, a, c, net, layer="F.Cu", w=0.2) -> str:
    seg = (f'\t(segment\n\t\t(start {a[0]} {a[1]})\n\t\t(end {c[0]} {c[1]})\n\t\t(width {w})\n'
           f'\t\t(layer "{layer}")\n\t\t(net {_net_no(text, net)})\n\t)\n')
    i = text.rindex(")")
    return text[:i] + seg + text[i:]


def _load_on(text, net) -> tuple[float, float]:
    """A pad of `net` on some part that is neither a FET nor a controller."""
    return next((p.x, p.y) for p in parse(text).on_net(net) if p.ref[0] in "CRJ" and "F.Cu" in p.layers)


def cut_link(text) -> str:
    """The board with R223's own way to Q203's gate gone (the gate then has none)."""
    b = parse(text)
    r = M.Rail(b, "MOTOR_CUT_MCU")
    gate = b.pad("Q203", "1")[0]
    ends = [s for s in r.segs if any(math.dist(e, (gate.x, gate.y)) < 1.0 for e in s[:2])]
    for (x0, y0), (x1, y1), *_ in ends:
        text, n = re.subn(rf"\t\(segment\n\t\t\(start {x0:g} {y0:g}\)\n\t\t\(end {x1:g} {y1:g}\)\n(?:\t\t[^\n]*\n)*?\t\)\n", "", text)
        assert n == 1
    return text


def without_fill(text, name) -> str:
    out = []
    for chunk in re.split(r"(?=\t\(zone\n)", text):
        if chunk.startswith("\t(zone\n") and f'(name "{name}' in chunk:
            end = chunk.index("\n\t)\n") + 4
            body = re.sub(r"\n\t\t\(filled_polygon\n.*?\n\t\t\)(?=\n)", "", chunk[:end], flags=re.S)
            assert body != chunk[:end], name
            chunk = body + chunk[end:]
        out.append(chunk)
    return "".join(out)


def _wider(text, net, w) -> str:
    no = _net_no(text, net)
    new, n = re.subn(r"(\t\(segment\n\t\t\(start [^\n]*\n\t\t\(end [^\n]*\n\t\t\(width )[\d.]+(\)\n\t\t\(layer [^\n]*\n\t\t\(net "
                     + no + r"\))", rf"\g<1>{w}\g<2>", text)
    assert n, net
    return new


def without_drawn(text, tag, ends) -> str:
    """The board less the one track or via that starts with `ends`."""
    new, n = re.subn(rf"\t\({tag}\n\t\t{re.escape(ends)}\n(?:\t\t[^\n]*\n)*?\t\)\n", "", text)
    assert n == 1, (ends, n)
    return new


BREAKS = [
    ("HOLD's lane gone", check_drawn, lambda t: without_drawn(t, "segment", "(start 82.95 7.26)\n\t\t(end 86.85 11.16)")),
    ("HOLD's lane cut short", check_drawn, lambda t: t.replace("(start 82.95 7.26)\n\t\t(end 86.85 11.16)", "(start 82.95 7.26)\n\t\t(end 86.8 11.11)")),
    ("+5V's drawn via gone", check_drawn, lambda t: without_drawn(t, "via", "(at 83.3 29.6)")),
    ("a load taken off U4's sense trace", check_kelvin, lambda t: with_track(t, (108.32, 20.0), _load_on(t, "VCELL"), "VCELL")),
    ("a via on U5's VIN trace", check_kelvin, lambda t: with_via(t, 139.68, 19.9, "PACK_B")),
    ("CHASSIS leaves by a via", check_chassis, lambda t: with_via(t, 170.0, 129.0, "CHASSIS")),
    ("the crystal on B.Cu", check_crystal, lambda t: with_track(t, (118.0, 63.2), (123.5, 62.41), "OSC_IN", "B.Cu")),
    ("no plane under the crystal", check_crystal, lambda t: without_fill(t, "GND plane")),
    ("R223 not at the gate", check_motor_cut, lambda t: cut_link(t)),
    ("the gate beside a motor lead", check_motor_cut, lambda t: with_track(t, (10, 33.0), (28, 33.0), "MOTOR_CUT_MCU")),
    ("the gate beside a direction line for 120 mm", check_motor_cut, lambda t: with_track(with_track(
        t, (20, 130), (140, 130), "PHASE_A_DIR"), (20, 131), (140, 131), "MOTOR_CUT_MCU")),
    ("two tracks that only graze", check_joints, lambda t: with_track(with_track(
        t, (40, 130), (42, 130), "STEP", "B.Cu", 0.15), (42.1, 130.1), (44, 130.1), "STEP", "B.Cu", 0.15)),
    ("STEP on an inner layer", check_step_clock, lambda t: with_track(t, (100, 80), (105, 80), "STEP", "In1.Cu")),
    ("STEP 100 mm longer", check_step_clock, lambda t: with_track(t, (60, 95), (160, 95), "STEP")),
    ("no plane under STEP", check_step_clock, lambda t: without_fill(t, "GND plane")),
    ("a signal on In2", check_planes_are_whole, lambda t: with_track(t, (100, 80), (105, 80), "RUN_PERMIT", "In2.Cu")),
    ("a signal over the moat", check_moat, lambda t: with_track(t, (80, 40), (90, 40), "HOLD")),
    ("GND over the moat", check_moat, lambda t: t.replace('(name "VBAT trunk to the motor corner")',
     '(name "x")\n\t\t(filled_polygon\n\t\t\t(layer "B.Cu")\n\t\t\t(pts (xy 80 30) (xy 90 30) (xy 90 40) (xy 80 40))\n\t\t)')),
    ("an LED cathode with a via", check_led_loops, lambda t: with_via(t, 100, 120, "WIT_LED_K")),
    ("no anode fill", check_led_loops, lambda t: without_fill(t, "U207 anode copper")),
    ("the receiver by the LED", check_receiver_apart, lambda t: with_track(
        t, (120.0, 124.0), (141.0, 124.0), "REWARD_IN_RAW")),
    ("a thin motor phase", check_widths, lambda t: _wider(t, "PHASE_A_1", 0.2)),
    ("a counted reward's line the long way round", check_request_nodes, lambda t: with_track(
        t, (57.1, 122.0), (87.0, 122.0), "REWARD_COUNT_P")),
    ("R222 at the end of a branch, not past U50.6", check_request_tap, lambda t: t.replace(
        "(start 117.325 70.2)", "(start 117.325 69.95)")),
    ("+5V all at 0.5, its trunk too", check_supplies, lambda t: re.sub(
        rf"\(width {R.TRUNK_W:g}\)(\n\t\t\(layer [^\n]*\n\t\t\(net {_net_no(t, '+5V')}\))", r"(width 0.5)\1", t)),
    ("+5V all at 0.15", check_rail_stretches, lambda t: _wider(t, "+5V", 0.15)),
    ("signals through an anode's copper", check_led_loops, lambda t: re.sub(
        r'(\(name "U206 anode copper[^\n]*(?:\n(?!\t\)).*)*?\(layer "F\.Cu"\)\n\t\t\t\(pts\n)[^\n]*',
        r"\g<1>\t\t\t\t(xy 130 130) (xy 135 130) (xy 135 133) (xy 130 133)", t)),
    ("the motor's return without its pour", check_pour_widths, lambda t: without_fill(t, "phase A return")),
    ("no GND planes", check_ground_returns, lambda t: without_fill(t, "GND plane")),
    ("a 0.1 mm track", check_widths, lambda t: _wider(t, "HOLD", 0.1)),
    ("a signal across the motor's return", check_power_pours, lambda t: with_track(t, (24.0, 20.0), (30.0, 20.0), "HOLD")),
    ("a signal across VBAT's trunk", check_power_pours, lambda t: with_track(t, (30.0, 22.0), (30.0, 29.0), "HOLD", "B.Cu")),
    ("VBAT's pour at Q1 in two", check_power_pours_in_one_piece, lambda t: t.replace(
        '(name "VBAT at Q1")', '(name "VBAT at Q1")\n\t\t(filled_polygon\n\t\t\t(layer "F.Cu")\n\t\t\t(pts (xy 149 21) '
        '(xy 151 21) (xy 151 22) (xy 149 22))\n\t\t)')),
    ("no name", check_board_name, lambda t: t.replace(BOARD_NAME, "wl-xreward")),
    ("the name over U12", check_board_name, lambda t: re.sub(
        r'(\(gr_text "' + BOARD_NAME + r'"\n\t\t\(at )[\d.]+ [\d.]+', r"\g<1>133 85", t)),
    ("the name too small", check_board_name, lambda t: re.sub(
        r'(\(gr_text "' + BOARD_NAME + r'"\n(?:\t\t[^\n]*\n)*?\t\t\(effects \(font \(size )[\d.]+ [\d.]+', r"\g<1>0.6 0.6", t)),
    ("U1's tab without its vias", check_thermal_vias, lambda t: re.sub(
        r"\t\(via\n\t\t\(at 132\.7 [^\n]*\n(?:\t\t[^\n]*\n)*?\t\)\n", "", t)),
]


def test_an_ic_past_a_thin_stretch_needs_its_own_capacitor():
    """R-L109's last clause: with all of +5V thin, U53 passes on C90; not once C90 is off the rail."""
    thin = _wider(PCB.read_text(), "+5V", 0.15)
    bare = "U53 has no capacitor past it"
    assert not any(bare in f for f in check_rail_stretches(parse(thin)))
    i, j = _fp_span(thin, "C90")
    broken = thin[:i] + thin[i:j].replace('"+5V")', '"GND")') + thin[j:]
    assert broken != thin
    assert any(bare in f for f in check_rail_stretches(parse(broken)))


@pytest.mark.parametrize("what, check, broken", BREAKS, ids=[w for w, *_ in BREAKS])
def test_each_routing_rule_can_fail(what, check, broken):
    text = PCB.read_text()
    bad = broken(text)
    assert bad != text and check(parse(bad)), what


# =============================================================================================
# KiCad's own verdict, and the fills
# =============================================================================================
kicad = pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not installed")


def _copy(tmp_path, text=None):
    for f in ("juicer.kicad_pro", "juicer.kicad_dru", "fp-lib-table"):
        shutil.copy(PCB.with_name(f), tmp_path / f)
    dst = tmp_path / "juicer.kicad_pcb"
    dst.write_text(text or PCB.read_text())
    return dst


def _drc(pcb, *args) -> dict:
    out = pcb.with_name("drc.json")
    subprocess.run(["kicad-cli", "pcb", "drc", "--severity-error", "--format", "json", *args, "-o", str(out), str(pcb)],
                   check=True, capture_output=True)
    return json.loads(out.read_text())


@kicad
def test_drc_finds_no_error_and_nothing_unconnected(tmp_path):
    """On the committed board as it stands, fills and all: 0 errors, 0 unconnected. NEGATIVE CONTROL: with
    one net's tracks removed KiCad reports it unconnected."""
    d = _drc(_copy(tmp_path))
    assert d["violations"] == [] and d["unconnected_items"] == []
    text = PCB.read_text()
    cut = re.sub(r"\t\(segment\n(?:\t\t[^\n]*\n)*?\t\t\(net " + _net_no(text, "OSC_IN") + r"\)\n(?:\t\t[^\n]*\n)*?\t\)\n", "", text)
    assert _drc(_copy(tmp_path, cut))["unconnected_items"]


# J8, TP1 and TP2 are named by larger texts of their own ("ABD05 J8", "TP1 TP2").
HAND_LABEL = re.compile(r"^Reference field of ((?:F|J|SW)\d+)$")


def warning_faults(d: dict) -> list[str]:
    """KiCad's warnings that matter here: a track that ends nowhere, and the reference of a fuse, header or
    switch, which people read with the board in hand, printed over a pad or another outline."""
    out = [f"dangling: {v['items'][0]['description']} at {v['items'][0]['pos']}" for v in d["violations"]
           if v["type"] in ("track_dangling", "via_dangling")]
    for v in d["violations"]:
        if v["type"] == "copper_sliver":
            out.append(v["description"])
        if v["type"] in ("silk_overlap", "silk_over_copper"):
            out += [f"{m[1]}'s label: {v['type']}" for i in v["items"]
                    if (m := HAND_LABEL.match(i["description"])) and m[1] != "J8"]
    return out


@kicad
def test_no_track_dangles_and_the_labels_people_use_are_clear(tmp_path):
    """NEGATIVE CONTROLS: a net's longest track taken out, which leaves two loose ends; F2's label on C23, where the usual rule puts it."""
    def warned(text=None):
        return warning_faults(_drc(_copy(tmp_path, text) if text else _copy(tmp_path), "--severity-warning"))
    assert warned() == []
    text = PCB.read_text()
    net = f"(net {_net_no(text, 'PURGE_RAW')})"
    cut = max((m[0] for m in re.finditer(r"\t\(segment\n(?:\t\t[^\n]*\n)*?\t\)\n", text) if net in m[0]),
              key=lambda s: math.dist(*[[float(v) for v in re.search(rf"\({e} (\S+) (\S+)\)", s).groups()] for e in ("start", "end")]))
    assert any("dangling" in w for w in warned(text.replace(cut, "", 1)))
    i = text.index('(property "Reference" "F2"')
    bad = text[:i] + re.sub(r"\(at [^)]*\)", "(at 4.96 6.52 0)", text[i:], count=1)
    assert any("F2" in w for w in warned(bad))


def fill_faults(have: dict, want: dict) -> list[str]:
    out = []
    for name in sorted(set(have) | set(want)):
        for lay in sorted(set(have.get(name, {})) | set(want.get(name, {}))):
            h, w = (sum(map(area, q.get(name, {}).get(lay, []))) for q in (have, want))
            if abs(h - w) > max(0.2, 0.0002 * w):
                out.append(f"{name} on {lay}: {h:.1f} mm^2, KiCad fills {w:.1f}")
    return out


@kicad
def test_the_committed_fills_are_kicads(tmp_path):
    """The board is committed filled, so it plots as it is. KiCad refills a copy: every zone's area agrees.
    NEGATIVE CONTROL: a board with another track in the plane does not."""
    have = fills(PCB.read_text())

    def refilled(text):
        pcb = _copy(tmp_path, text)
        _drc(pcb, "--refill-zones", "--save-board")
        return fills(pcb.read_text())
    assert fill_faults(have, refilled(PCB.read_text())) == []
    assert fill_faults(have, refilled(with_track(PCB.read_text(), (90, 100), (110, 100), "RUN_PERMIT", "In1.Cu", 1.0)))


# =============================================================================================
# The net classes and the record
# =============================================================================================
def class_faults(pro: dict) -> list[str]:
    cls = {c["name"]: c for c in pro.get("net_settings", {}).get("classes", [])}
    of = {p["pattern"]: p["netclass"] for p in pro.get("net_settings", {}).get("netclass_patterns", [])}
    out = []
    if not cls:
        return ["no net classes"]
    for net, w in CLASS_WIDTH.items():
        if cls.get(of.get(net), {}).get("track_width") != w:
            out.append(f"{net}: class {of.get(net)}, want one at {w} mm")
    out += [f"{net}: not in Clock" for net in CLOCKS if of.get(net) != "Clock"]
    nets = {n[2] for n in kids(sexpr(PCB.read_text()), "net")}
    out += [f"{n}: a class for a net the board has not" for n in of if n not in nets]
    # PCBWay's capabilities page: ring 0.15 at least; it charges extra for a hole under 0.2, and names no charge for 0.2.
    for c in cls.values():
        if c["track_width"] < 0.15 or c["clearance"] < 0.15 or c["via_drill"] < 0.2 \
                or (c["via_diameter"] - c["via_drill"]) / 2 < 0.15 - 1e-9:
            out.append(f"{c['name']}: under PCBWay's standard")
    return out


def test_the_project_carries_the_net_classes():
    """Six generators write juicer.kicad_pro; each must write the classes, not kicad_sch's empty stub (which
    is the NEGATIVE CONTROL)."""
    assert class_faults(json.loads(PRO.read_text())) == []
    assert class_faults({"board": {}, "schematic": {}})
    for g in ("", "_sensors", "_drive", "_interface", "_sequencer", "_power"):
        src = (REPO_ROOT / "hardware" / "gen" / f"gen_juicer{g}.py").read_text()
        assert "write_project(" in src and "write_project_stub" not in src, g


def test_a_plain_run_keeps_the_routing(tmp_path):
    """The brief: a plain generator run must not wipe the routing. It writes the same board again. A netlist
    or placement the copper was not routed for is refused, and --force then says what it dropped."""
    root = _scratch(tmp_path, routed=True)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    base = pcb.read_text()
    assert len(_real().segments) > 500
    assert _run(root).returncode == 0 and pcb.read_text() == base
    frozen = root / "hardware" / "juicer" / "placement-frozen.json"
    d = json.loads(frozen.read_text())
    d["parts"]["C104"][0] += 1.0
    frozen.write_text(json.dumps(d, indent=1))
    pcb.write_text(moved(base, "C104", _real().fps["C104"].x + 1.0, _real().fps["C104"].y))
    r = _run(root)
    assert r.returncode != 0 and "routing.json" in r.stderr, r.stderr
    r = _run(root, "--force")
    assert r.returncode == 0 and "WITHOUT its routed copper" in r.stdout, (r.stdout, r.stderr)
    assert parse(pcb.read_text()).segments == []


def test_freeze_routing_takes_a_hand_edit_in(tmp_path):
    """A track laid in KiCad is refused by a plain run, taken in by --freeze-routing (which leaves the board
    alone), and written again by the next plain run."""
    root = _scratch(tmp_path, routed=True)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    edited = with_track(pcb.read_text(), (60.0, 100.0), (61.0, 100.0), "GND", w=0.33)
    pcb.write_text(edited)
    assert _run(root).returncode != 0
    r = _run(root, "--freeze-routing")
    assert r.returncode == 0, r.stderr
    assert pcb.read_text() == edited
    assert _run(root).returncode == 0
    assert any(s[2] == 0.33 for s in parse(pcb.read_text()).segments)
