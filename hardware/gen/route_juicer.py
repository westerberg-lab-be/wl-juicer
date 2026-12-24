#!/usr/bin/env python3
"""Route the juicer board (Step 9q Part B). Run by hand; no generator or test runs it.

    python3 hardware/gen/route_juicer.py WORKDIR        routes a copy in WORKDIR
    python3 hardware/gen/route_juicer.py WORKDIR --resume [BOARD] [x0,y0,x1,y1 ...] [NET ...]
                                                        the same, from routing.json or BOARD: the copper that still fits
                                                        today's netlist is kept, less those rectangles', and only
                                                        what is open is routed
    then, once its checks pass: copy WORKDIR/final.kicad_pcb over hardware/juicer/juicer.kicad_pcb and run
    gen_juicer_pcb.py --freeze-routing, and gen_juicer_pcb.py.

It needs KiCad's Python (pcbnew, for the zone fills) and KiCadRoutingTools at the version wl.yaml
pins (KRT below; read only, nothing is written there). The stages, each on the last one's output:

  1. seed      the generator's unrouted board + juicer_routing.drawn_vias() and drawn_tracks()
  2. sensitive the nets of SENSITIVE, group by group in this order, each at its own class's rules and
               before anything else takes the room
  3. the rest  at the board's own classes, no part moved: a via for every GND pad (stitch_gnd.py), the
               +5V and +3V3 rails, every other net, then pass after pass on what KiCad reports open
  4. final     GND's pours stitched to the planes and every zone filled by KiCad (stitch_gnd.py)

A stage that is done is not run again, so a stopped run goes on where it was. The result differs a little
between KiCadRoutingTools versions and machines: routing.json, not this file, is the record of the board.
"""
from __future__ import annotations

import fnmatch
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_juicer_pcb as G  # noqa: E402
import juicer_routing as R  # noqa: E402
import push_route as P  # noqa: E402

KRT = Path.home() / "GitHub" / "KiCadRoutingTools"
KICAD_PY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
# The pours a signal cut in two when only DRC watched them, closed to later stages' tracks: the LEDs' anode copper,
# which is their heat's way out, once the LEDs are routed; the battery's pours and the motor's and the surge
# returns' GND once the battery path is laid.
ANODES = [(G.rect(x, 129.0, x + 12.7, 139.4), G.ANODE_LAYERS) for x in (107.65, 129.65)]
FED = ANODES + [(p, ("F.Cu",)) for p in (R.VCELL_A, R.VCELL_B, R.VBAT_Q1, R.VBAT_U1, R.VBAT_U2)] + [
    ([(x + dx, y) for x, y in pts], ("F.Cu",)) for pts, dxs in ((R.SENSE_GND, (0.0, 37.0)), (R.SURGE_GND, (0.0, 32.0))) for dx in dxs]
# (stage, nets, areas closed to its tracks alone). Order is priority.
SENSITIVE = [
    ("led", ["WIT_LED_K", "STAT_LED_K", "WIT_LED_A", "STAT_LED_A", "WIT_TX_ON", "STAT_TX_ON"], []),
    ("receiver", ["REWARD_IN_RAW", "REWARD_IN_FILT", "REWARD_IN"], ANODES),
    ("crossing", [n for n, *_ in R.CROSSINGS if n != "+5V"], ANODES),
    ("motor", ["PHASE_A_*", "PHASE_B_*", "HOLD_G", "VREF*"], ANODES),
    ("pack", ["PACK_*"], ANODES + [(R.VCELL_A, ("F.Cu",)), (R.VCELL_B, ("F.Cu",))]),
    ("battery", ["VCELL", "PWR_GATE", "VBAT"], ANODES),
    ("step", ["STEP_CLK", "GATED_STEP", "STEP", "STEP_CLK_AND_ARM", "PRIME_BYPASS_STEP"], FED),
    ("encoder", ["ENCODER_*"], FED),
    ("dose", ["STALL_N", "ARM_GATE_X", "ARM_PERMIT_PARK", "DOSE_END_N", "DOSE_DONE_CLK", "ARM", "RUN_PERMIT",
              "DOSE_ACTIVE", "DOSE_ACTIVE_BAR", "SET_BAR", "DOSE_PULSE", "WITNESS_OUT"], FED),
]
# No track or via of the router's over the moat (what crosses it is drawn: juicer_routing.CROSSINGS and the VBAT
# trunk), nor through the pours that carry the pack's or the motor's current. It calls a net joined when any copper
# joins it, so it cut the motor's return pour in two and closed it again with one 0.3 mm via.
CLOSED = [(G.rect(84.0, 11.6, 85.5, 61.5), G.COPPER), (G.rect(0.0, 60.0, 85.5, 61.5), G.COPPER),
          (R.VBAT_TRUNK, ("B.Cu",)), (R.VCELL_STRIP, ("B.Cu",))] + [
              ([(x + dx, y) for x, y in pts], ("F.Cu",))
              for pts, dxs in ((R.RTN, (0.0, 37.0)), (R.SENSE, (0.0, 37.0)), (R.PACK, (0.0, 32.0))) for dx in dxs]
# B.Cu is listed first because the router prefers horizontal tracks on the first layer it is given and vertical on
# the second, and the SOICs' columns leave F.Cu vertical channels only. Its default preference (250) let the first
# long nets run as diagonals that walled the rest in. The planes are not offered.
LAYERS = ["--layers", "B.Cu", "F.Cu", "--direction-preference-cost", "2500", "--via-cost", "40",
          "--same-net-pad-clearance", "0.1", "--escalation", "board"]


def krt(tool: str, *args: str, log: Path, gate: bool = True) -> int:
    """`gate` False: a stage's tracks cut GND's outer pours, which the last stage mends. The router's improvement
    gate would otherwise put the stage's INPUT back in its output file, and still report the nets routed."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if not gate:
        env["KICAD_IMPROVEMENT_GATE"] = "0"
    cmd = [str(KRT / ".venv/bin/python"), "-B", str(KRT / "py_router" / tool), *args]
    with log.open("w") as f:
        return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=log.parent).returncode


def side(work: Path, name: str, default: tuple[float, float] | None = None) -> Path:
    """A board path in `work` with the rules beside it, and the project, which here also tells the router
    to keep every via off its own net's pads (no via in pad)."""
    shutil.copy(G.OUT.with_suffix(".kicad_dru"), work / f"{name}.kicad_dru")
    pro = json.loads(R.project_text(default))
    pro["kicad_routing_tools"] = {"same_net_pad_clearance": 0.1}
    (work / f"{name}.kicad_pro").write_text(json.dumps(pro, indent=2))
    return work / f"{name}.kicad_pcb"


def seed(out: Path, tracks=(), vias=()) -> None:
    """The drawn copper LOCKED, which the router never rips; and, in this copy only, CLOSED to it. `tracks` and
    `vias` of an earlier routing are laid beside it, not locked."""
    board, _P, _n = G.build("frozen", None, routed=False)
    board.zones_text += [G.rule_area("router: closed", pts, layers, pour=True) for pts, layers in CLOSED]
    # autoroute.py's later passes may cross a plane layer; the two planes stay whole (R-L80).
    board.zones_text.append(G.rule_area("router: planes", G.rect(0.0, 0.0, G.W, G.H), G.COPPER[1:3], vias=True, pour=True))
    board.zones_text[:0] = [G.segment(board, (x0, y0), (x1, y1), w, lay, net)
                            for net, lay, w, x0, y0, x1, y1 in R.drawn_tracks()] + [
                                G.via(board, *v) for v in R.drawn_vias()]
    board.zones_text = [re.sub(r"^\t\((segment|via)\n", r"\t(\1\n\t\t(locked yes)\n", z) for z in board.zones_text]
    board.zones_text[:0] = [G.segment(board, (x0, y0), (x1, y1), w, lay, net) for net, lay, w, x0, y0, x1, y1 in tracks] + [
        G.via(board, *v) for v in vias]
    out.write_text(G.with_descriptions(board.render(), G.read_descriptions()))


def fill(src: Path, dst: Path) -> None:
    code = ("import pcbnew,sys\nb=pcbnew.LoadBoard(sys.argv[1])\n"
            "assert pcbnew.ZONE_FILLER(b).Fill(b.Zones())\npcbnew.SaveBoard(sys.argv[2],b,True)\n")
    subprocess.run([KICAD_PY, "-c", code, str(src), str(dst)], check=True, stderr=subprocess.DEVNULL)


RAILS = ["+5V", "+3V3"]
PASSES = 12
# Beside GND pins 11 and 12 of U34, 3 of U35, 2 of SW7 and 4 of J11, where a signal wound round them left each one spoke to the pour.
SPOKES = [(G.rect(143.4, 71.6, 144.75, 74.1), ("F.Cu",)), (G.rect(149.0, 58.7, 149.6, 59.9), ("F.Cu",)),
          (G.rect(151.4, 58.9, 152.4, 59.9), ("F.Cu",)), (G.rect(97.9, 69.4, 99.1, 70.4), ("B.Cu",)),
          (G.rect(55.3, 72.4, 56.7, 73.1), G.COPPER)]
# Step 9t's timing nodes (high impedance) and the gate's output that counts a reward: joined first, short, and dear to cut.
QUIET = ["DOSE_START_RC", "REQ_WAIT_RC", "REQ_WAIT_RCB", "REWARD_EDGE_N_RC", "REWARD_EDGE_N_RCB", "PRESET_LOAD_N_RC",
         "PRESET_LOAD_N_RCB", "REWARD_COUNT_P", "REQ_WAIT_N", "REWARD_IN", "MOTOR_CUT_MCU"]
LOUD, QUIET_GAP = ["STEP", "GATED_STEP", "STEP_CLK*", "ENCODER_*", "PHASE_?_?"], 0.6     # mm, between those and these
KEEP = [n for _stage, nets, _x in SENSITIVE[:7] for n in nets]      # locked for the rest: the LEDs to the step clock
# The rest. (autoroute.py is not used: its plan pours +5V on In2, and R-L80 keeps both inner layers whole GND.)
REST = [*LAYERS, "--max-iterations", "1000000"]


def rest(work: Path, src: Path, name: str, nets: list[str], *extra: str) -> int:
    out, shut = side(work, name), side(work, f"{name}-in")
    shut.write_text(close(src.read_text(), FED))
    rc = krt("route.py", str(shut), str(out), "--nets", *nets, *REST, *extra, log=work / f"{name}.log", gate=False)
    if rc or not out.exists():
        raise SystemExit(f"{name}: exit {rc}; see {work / f'{name}.log'}")
    out.write_text(reopen(out.read_text()))
    return len(G.read_copper(out.read_text())[0])


def lock(text: str, nets: list[str]) -> str:
    """Every track and via of `nets` (with * as the router's patterns) locked."""
    names = {m[1]: m[2] for m in re.finditer(r'\n\t\(net (\d+) "([^"]*)"\)', text)}

    def one(m):
        n = re.search(r'\(net (?:(\d+)|"([^"]*)")\)', m[0])
        net = names[n[1]] if n[1] else n[2]
        if "(locked yes)" in m[0] or not any(fnmatch.fnmatchcase(net, p) for p in nets):
            return m[0]
        return m[0].replace("\n", "\n\t\t(locked yes)\n", 1)
    return re.sub(r"\t\((?:segment|via)\n(?:\t\t[^\n]*\n)*?\t\)", one, text)


def close(text: str, areas) -> str:
    """`areas` closed to tracks for one stage: the pours a sensitive net must go around."""
    zones = "".join(G.rule_area("router: stage", pts, layers, pour=True) + "\n" for pts, layers in areas)
    return text.rstrip()[:-1] + zones + ")\n"


def reopen(text: str, name: str = "router: stage") -> str:
    """`text` without the rule areas so named (by default one stage's; "router: " names every one)."""
    return re.sub(r"\t\(zone\n(?:\t\t[^\n]*\n)*?\t\)\n",
                  lambda m: "" if f'(name "{name}' in m[0] else m[0], text)


def stitch(src: Path, dst: Path, *mode: str) -> None:
    r = subprocess.run([KICAD_PY, "-B", str(HERE / "stitch_gnd.py"), *mode, str(src), str(dst)],
                       check=True, capture_output=True, text=True)
    print("  GND: " + r.stdout.strip().replace("\n", "\n       "), flush=True)


def still_open(pcb: Path) -> dict[str, int]:
    """Nets KiCad's DRC reports open on a filled board, with how many gaps."""
    got: dict[str, int] = {}
    for u in drc(pcb)["unconnected_items"]:
        net = re.search(r"\[([^\]]+)\]", u["items"][0]["description"])[1]
        got[net] = got.get(net, 0) + 1
    return got


def drc(pcb: Path, severity: str = "error") -> dict:
    out = pcb.with_suffix(".drc.json")
    subprocess.run(["kicad-cli", "pcb", "drc", f"--severity-{severity}", "--format", "json", "-o", str(out), str(pcb)],
                   check=True, capture_output=True)
    return json.loads(out.read_text())


def without(text: str, ids: set[str]) -> str:
    """`text` without the unlocked tracks and vias of these uuids."""
    def one(m):
        return "" if "(locked yes)" not in m[0] and re.search(r'\(uuid "([^"]*)"', m[0])[1] in ids else m[0]
    return re.sub(r"\t\((?:segment|via)\n(?:\t\t[^\n]*\n)*?\t\)\n", one, text)


def shorten(text: str, ids: set[str]) -> tuple[str, set[str]]:
    """The tracks of `ids` with a loose tail past a joint cut back to that joint; and which those were. `text` is
    as KiCad saves it (each item names its net)."""
    tracks, vias, _fills = G.read_copper(text)
    joints: dict[tuple, list] = {}
    for net, lay, _w, x0, y0, x1, y1 in tracks:
        joints.setdefault((net, lay), []).extend([(x0, y0), (x1, y1)])
    for net, x, y, *_ in vias:
        for lay in ("F.Cu", "B.Cu"):
            joints.setdefault((net, lay), []).append((x, y))
    cut = set()

    def one(m):
        uid = re.search(r'\(uuid "([^"]*)"', m[0])[1]
        if uid not in ids:
            return m[0]
        (net, lay, _w, *xy), = G.read_copper("\n" + m[0])[0]
        a, b, js = tuple(xy[:2]), tuple(xy[2:]), joints[net, lay]
        mid = [p for p in js if 0.02 < math.dist(a, p) and 0.02 < math.dist(b, p)
               and math.dist(a, p) + math.dist(p, b) - math.dist(a, b) < 1e-3]
        loose = [e for e in (a, b) if sum(math.dist(e, p) < 0.02 for p in js) == 1]
        if not mid or len(loose) != 1:
            return m[0]
        x, y = min(mid, key=lambda q: math.dist(q, loose[0]))
        cut.add(uid)
        return re.sub(rf"\({'start' if loose[0] == a else 'end'} [^)]*\)",
                      f"({'start' if loose[0] == a else 'end'} {x} {y})", m[0], count=1)
    return re.sub(r"\t\(segment\n(?:\t\t[^\n]*\n)*?\t\)\n", one, text), cut


def spokes(text: str, ids: set[str]) -> str:
    """For each via of `ids`, a track to its middle from every track end inside it, on that track's layer."""
    tracks, _vias, _fills = G.read_copper(text)
    add = []
    for blk in re.findall(r"\t\(via\n(?:\t\t[^\n]*\n)*?\t\)\n", text):
        if re.search(r'\(uuid "([^"]*)"', blk)[1] not in ids:
            continue
        (net, x, y, size, _d), = G.read_copper("\n" + blk)[1]
        for n, lay, w, *xy in tracks:
            for end in (tuple(xy[:2]), tuple(xy[2:])):
                if n == net and 0.001 < math.dist(end, (x, y)) < size / 2:
                    add.append(f'\t(segment\n\t\t(start {end[0]} {end[1]})\n\t\t(end {x} {y})\n\t\t(width {w})\n'
                               f'\t\t(layer "{lay}")\n\t\t(net "{net}")\n\t\t(uuid "{uuid.uuid4()}")\n\t)\n')
    at = text.index("\t(segment\n")
    return text[:at] + "".join(add) + text[at:]


TRIES = 15


def trim(pcb: Path) -> int:
    """KiCad's dangling tracks and vias off `pcb`, until none is left (nothing is locked by now). It calls a via
    dangling that has copper on one layer only, even where two tracks meet in it: there a track to its middle from
    each takes its place. What opens a net is put back, and that net's others are then tried one by one, TRIES times at
    most: a net still loose after that is named, to be laid afresh (--resume BOARD NET). The drawn copper
    (juicer_routing.py) is never taken or shortened: a drawn piece that hangs loose is named, for its net has gone round it."""
    drawn_t, drawn_v = {G._track_key(q) for q in R.drawn_tracks()}, {G._via_key(q)[:4] for q in R.drawn_vias()}

    def drawn(text):
        return {u for u, n, lay, w, a, b in items(text)
                if (G._track_key([n, lay, w, *a, *b]) in drawn_t if lay else G._via_key([n, *a, w]) in drawn_v)}

    def net_of(i):
        return re.search(r"\[([^\]]+)\]", ends[i])[1]
    tries = Counter()
    n, keep, slow, before, was = 0, set(), set(), still_open(pcb), conflicts(pcb)
    for _turn in range(80):
        old = pcb.read_text()
        ends = {i["uuid"]: i["description"] for v in drc(pcb, "warning")["violations"]
                if v["type"] in ("track_dangling", "via_dangling") for i in v["items"]}
        held = drawn(old) & set(ends)
        ends = {i: what for i, what in ends.items() if i not in held}
        old, cut = shorten(old, set(ends))
        ids, one = set(), set()
        for net in {net_of(i) for i in set(ends) - keep}:
            tries[net] += 1
        for i in sorted(set(ends) - keep - cut):
            net = net_of(i)
            if tries[net] > TRIES:
                continue
            if net not in slow or net not in one:
                ids.add(i)
                one.add(net)
        new = without(old, ids)
        if not ids and not {i for i in cut if tries[net_of(i)] <= TRIES}:
            break
        pcb.write_text(new)
        opened = {net for net, k in still_open(pcb).items() if k > before.get(net, 0)}
        if opened:
            back = {i for i in ids if net_of(i) in opened} or ids
            alone = {i for i in back if sum(net_of(j) == net_of(i) for j in back) == 1}
            slow |= opened
            ids -= back
            mended = spokes(old, {i for i in alone if ends[i].startswith("Via")})
            new = without(mended, ids | {i for i in alone if ends[i].startswith("Via")})
            pcb.write_text(new)
            if any(k > before.get(net, 0) for net, k in still_open(pcb).items()) or conflicts(pcb) - was:
                pcb.write_text(without(old, ids))
                keep |= alone
        n += len(ids) + len(cut)
    if held:
        print(f"  trim: drawn, and loose: {sorted(what for u, what, *_ in items(pcb.read_text()) if u in held)}", flush=True)
    if late := sorted(net for net, k in tries.items() if k > TRIES):
        print(f"  trim: still loose, lay afresh: {late}", flush=True)
    return n


def conflicts(pcb: Path) -> set[str]:
    """The items KiCad finds against another net's copper, a hole or a closed area."""
    return {i["uuid"] for v in drc(pcb)["violations"] if v["type"] in (
        "clearance", "shorting_items", "tracks_crossing", "hole_clearance", "hole_to_hole", "items_not_allowed")
        for i in v["items"]}


def clean(pcb: Path) -> None:
    """Off `pcb`, every unlocked track and via in conflict."""
    for _turn in range(10):
        text = pcb.read_text()
        new = without(text, conflicts(pcb))
        if new == text:
            break
        pcb.write_text(new)


def mend(pcb: Path) -> int:
    """A joint of two tracks is their ends at one point. Where trim() has taken a short piece out between two, their round
    ends still touch and KiCad calls the net joined, by a neck etching may open: that piece again, as a track from each end that
    lies on nothing of its net to the nearest middle line its own copper reaches."""
    copper, pads, _shut, gaps = read(pcb, pcb.with_suffix(".pads.json"))
    its = P.as_items(copper, pads, [], gaps)
    of: dict[str, list] = {}
    for i in its:
        of.setdefault(i.net, []).append(i)
    new = []
    for t in (i for i in its if i.lay):
        for e in (t.a, t.b):
            on = [q for q in of[t.net] if q is not t and t.lay in q.layers]
            if any(P._inside(e, q.poly) if q.poly else _gap(e, e, q.a, q.b) < (q.w / 2 if q.hole else 0.02) for q in on):
                continue
            near = [(_gap(e, e, q.a, q.b), q) for q in on if q.lay and _gap(e, e, q.a, q.b) < (t.w + q.w) / 2]
            if near:
                q = min(near, key=lambda n: n[0])[1]
                n = math.dist(q.a, q.b) ** 2
                u = max(0, min(1, ((e[0] - q.a[0]) * (q.b[0] - q.a[0]) + (e[1] - q.a[1]) * (q.b[1] - q.a[1])) / n)) if n else 0
                to = (round(q.a[0] + u * (q.b[0] - q.a[0]), 4), round(q.a[1] + u * (q.b[1] - q.a[1]), 4))
                net = t.net.removesuffix("'s end")
                if (net, t.lay, *to, *e) not in {(m[0], m[1], *m[3:]) for m in new}:
                    new.append((net, t.lay, min(t.w, q.w), *e, *to))
    text = pcb.read_text()
    at = text.index("\t(segment\n")
    pcb.write_text(text[:at] + "".join(
        f'\t(segment\n\t\t(start {x0} {y0})\n\t\t(end {x1} {y1})\n\t\t(width {w})\n\t\t(layer "{lay}")\n\t\t(net "{net}")\n'
        f'\t\t(uuid "{uuid.uuid4()}")\n\t)\n' for net, lay, w, x0, y0, x1, y1 in new) + text[at:])
    return len(new)


GROWN = ((0.6, 0.3), (0.55, 0.25))                  # (via, hole), the best first


def grow(pcb: Path) -> dict[float, int]:
    """PCBWay's normal process takes a 0.2 mm hole through 1.6 mm at most, with no margin. So every 0.2 mm via of the
    router's gets a 0.3 mm hole where there is room, else a 0.25 mm one, with the same 0.15 mm ring, if need be up to
    0.5 mm to the side. Gives how many vias have each hole."""
    copper, pads, shut, gaps = read(pcb, pcb.with_suffix(".pads.json"))
    drawn = {G._via_key(v)[1:3] for v in R.drawn_vias()}
    its = P.as_items(copper, pads, G.outline(), gaps)
    small = [i for i in its if i.hole == 0.2 and not i.poly and (round(i.a[0], 3), round(i.a[1], 3)) not in drawn]
    new = {(v.net, round(v.a[0], 3), round(v.a[1], 3)): (n, stubs) for v, n, stubs in P.enlarge(its, small, GROWN, shut)}
    text = pcb.read_text()

    def one(m):
        (net, x, y, _s, _d), = G.read_copper("\n" + m[0])[1]
        if (net, round(x, 3), round(y, 3)) not in new:
            return m[0]
        n, stubs = new[net, round(x, 3), round(y, 3)]
        out = re.sub(r"\(at [^)]*\)", f"(at {n.a[0]} {n.a[1]})", m[0], count=1)
        out = re.sub(r"\(drill [^)]*\)", f"(drill {n.hole})", re.sub(r"\(size [^)]*\)", f"(size {n.w})", out))
        return out + "".join(f'\t(segment\n\t\t(start {s.a[0]} {s.a[1]})\n\t\t(end {s.b[0]} {s.b[1]})\n\t\t(width {s.w})\n'
                             f'\t\t(layer "{s.lay}")\n\t\t(net "{net}")\n\t\t(uuid "{uuid.uuid4()}")\n\t)\n' for s in stubs)
    pcb.write_text(re.sub(r"\t\(via\n(?:\t\t[^\n]*\n)*?\t\)\n", one, text))
    print(f"grow: {len(new)} of {len(small)}, {sum(bool(s) for _n, s in new.values())} of them moved", flush=True)
    return dict(Counter(v[4] for v in G.read_copper(pcb.read_text())[1]))


def resume(work: Path, clear: list[tuple[float, ...]], board: Path | None = None, afresh: tuple[str, ...] = ()) -> Path:
    """The committed routing (routing.json), or `board`'s, laid on today's netlist and placement, less what no longer fits: the
    copper of nets that are gone, what touches a `clear` rectangle (x0, y0, x1, y1), and every track or via KiCad
    finds against a pad, hole or track of another net. The passes then join what that opens."""
    if board:
        old = dict(zip(("tracks", "vias"), G.read_copper(board.read_text())))
    else:
        old = json.loads(R.ROUTING.read_text())
    nets = {net for c in G.read_netlist().values() for net in dict(c.pads).values()}
    drawn_t = {G._track_key(q) for q in R.drawn_tracks()}
    drawn_v = {G._via_key(q) for q in R.drawn_vias()}

    def hit(x0, y0, x1, y1):
        n = max(1, round(max(abs(x1 - x0), abs(y1 - y0)) / 0.1))
        return any(a <= x0 + (x1 - x0) * i / n <= c and b <= y0 + (y1 - y0) * i / n <= d
                   for a, b, c, d in clear for i in range(n + 1))

    def goes(net, narrow, *at):
        """A net of KEEP is not routed again, so a rectangle takes only its tracks under its class's width."""
        return hit(*at) and (narrow or not any(fnmatch.fnmatchcase(net, p) for p in KEEP))
    rule = {n: R.NET_CLASSES[R.class_of(n)] for n in nets}
    def thin(net, w):
        """An LED's copper below its class's width: a second, thin way beside the wide one, or a dead end."""
        return R.class_of(net) == "FiberLED" and w < rule[net][0]
    tracks = [q for q in old["tracks"] if q[0] in nets and G._track_key(q) not in drawn_t and not thin(q[0], q[2])
              and not goes(q[0], q[2] < rule[q[0]][0], *q[3:7])]
    vias = [q for q in old["vias"] if q[0] in nets and G._via_key(q) not in drawn_v
            and not (R.class_of(q[0]) == "FiberLED" and q[3] < rule[q[0]][2][0])
            and not goes(q[0], q[3] < rule[q[0]][2][0], q[1], q[2], q[1], q[2])]
    # KiCad gives a via that stands in another net's drawn copper that copper's net, and says nothing: such go here.
    def clash(net, lay, w, a, b, hole=0.0):
        return any(net != n and (lay is None or lay == la) and _gap(a, b, (x0, y0), (x1, y1)) < (w + wd) / 2 + 0.15 - 1e-3
                   for n, la, wd, x0, y0, x1, y1 in R.drawn_tracks()) or any(
            net != n and _gap(a, b, (x, y), (x, y)) < (w + s) / 2 + 0.15 - 1e-3
            or hole and _gap(a, b, (x, y), (x, y)) < (hole + d) / 2 + 0.25 - 1e-3 for n, x, y, s, d in R.drawn_vias())
    tracks = [q for q in tracks if not clash(q[0], q[1], q[2], q[3:5], q[5:7])]
    # A quiet net that runs too near a loud one is laid again from its pads.
    near = set(afresh) | {q[0] for q in tracks if q[0] in QUIET for o in tracks if q[1] == o[1] and any(
        fnmatch.fnmatchcase(o[0], p) for p in LOUD) and _gap(q[3:5], q[5:7], o[3:5], o[5:7]) < (q[2] + o[2]) / 2 + QUIET_GAP}
    tracks, vias = ([q for q in these if q[0] not in near] for these in (tracks, vias))
    vias = [q for q in vias if not clash(q[0], None, q[3], q[1:3], q[1:3], q[4])]
    out = side(work, "9-rail")
    seed(out, tracks, vias)
    clean(out)
    kept = G.read_copper(out.read_text())
    print(f"resume: {len(old['tracks'])} tracks, {len(old['vias'])} vias kept as {len(kept[0])}, {len(kept[1])}", flush=True)
    out.write_text(lock(out.read_text(), KEEP))
    return out


def main(argv: list[str]) -> None:
    work = Path(argv[0]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    if "--resume" in argv:
        rest_of = argv[argv.index("--resume") + 1:]
        board = Path(rest_of.pop(0)).resolve() if rest_of and rest_of[0].endswith(".kicad_pcb") else None
        clear = [tuple(float(v) for v in a.split(",")) for a in rest_of if "," in a]
        afresh = tuple(a for a in rest_of if "," not in a)
        cur = side(work, "9-via")
        stitch(resume(work, clear, board, afresh), cur, "--every-pad")
        stitch(cur, side(work, "9-gnd"))
        left = still_open(work / "9-gnd.kicad_pcb")
        print(f"resume: open {left}", flush=True)
        wide = [n for n in left if n != "GND" and R.class_of(n) not in ("Default", "Clock")]
        if wide:                                            # among the signals they are necked down: they go first
            cur = push(work, cur, "9-wide", wide)
            clean(cur)
            cur.write_text(lock(cur.read_text(), RAILS))
            stitch(cur, side(work, "9-gnd"))
            left = still_open(work / "9-gnd.kicad_pcb")
            print(f"resume: then open {left}", flush=True)
        return finish(work, cur, [n for n in left if n != "GND"])
    cur = side(work, "0-seed")
    if not (work / "1-led.done").exists():
        seed(cur)
    for i, (stage, nets, closed) in enumerate(SENSITIVE, 1):
        if (work / f"{i}-{stage}.done").exists():          # a stopped run goes on where it was
            cur = work / f"{i}-{stage}.kicad_pcb"
            continue
        out = side(work, f"{i}-{stage}", R.SENSITIVE_RULE)
        src = cur
        if closed:
            src = side(work, f"{i}-{stage}-in", R.SENSITIVE_RULE)
            src.write_text(close(cur.read_text(), closed))
        rc = krt("route.py", str(src), str(out), "--nets", *nets, *LAYERS, log=work / f"{i}-{stage}.log", gate=False)
        if closed:
            out.write_text(reopen(out.read_text()))
        new = len(G.read_copper(out.read_text())[0]) - len(G.read_copper(cur.read_text())[0])
        print(f"{stage}: exit {rc}, {new:+d} tracks", flush=True)
        if rc or new <= 0:
            raise SystemExit(f"{stage}: the router laid nothing; see {work / f'{i}-{stage}.log'}")
        (work / f"{i}-{stage}.done").touch()
        cur = out
    # The router reads the INPUT's project: from here on it is the board's own, no longer SENSITIVE_RULE's.
    if not (work / "9-rail.done").exists():
        locked = side(work, "9-locked")
        locked.write_text(lock(cur.read_text(), KEEP))
        stitch(locked, side(work, "9-gnd"), "--every-pad")
        print(f"rail: {rest(work, work / '9-gnd.kicad_pcb', '9-rail', RAILS)}", flush=True)
        (work / "9-rail.done").touch()
    rails = work / "9-rail.kicad_pcb"
    rails.write_text(lock(rails.read_text(), RAILS))        # or a pass rips a rail up and lays it again as a neck
    passes(work, rails, ["*", "!GND", *(f"!{n}" for n in RAILS + KEEP)])


def items(text: str) -> list[tuple[str, str, str | None, float, tuple, tuple]]:
    """Every track and via: (uuid, net, layer or None for a via, width, one end, the other)."""
    uid = [re.search(r'\(uuid "([^"]*)"', b)[1] for tag in ("segment", "via") for b in G._blocks(text, tag)]
    tracks, vias, _fills = G.read_copper(text)
    rows = [(n, lay, w, (x0, y0), (x1, y1)) for n, lay, w, x0, y0, x1, y1 in tracks] + [
        (n, None, s, (x, y), (x, y)) for n, x, y, s, _d in vias]
    return [(u, *q) for u, q in zip(uid, rows, strict=True)]


def _gap(a, b, c, d) -> float:
    """Between the centre lines a-b and c-d."""
    def side_(p, q, s):
        return (q[0] - p[0]) * (s[1] - p[1]) - (q[1] - p[1]) * (s[0] - p[0])

    def to(p, q, s):
        n = math.dist(q, s) ** 2
        u = 0 if n == 0 else max(0, min(1, ((p[0] - q[0]) * (s[0] - q[0]) + (p[1] - q[1]) * (s[1] - q[1])) / n))
        return math.dist(p, (q[0] + u * (s[0] - q[0]), q[1] + u * (s[1] - q[1])))
    if side_(a, b, c) * side_(a, b, d) < 0 and side_(c, d, a) * side_(c, d, b) < 0:
        return 0.0
    return min(to(a, c, d), to(b, c, d), to(c, a, b), to(d, a, b))


def push(work: Path, cur: Path, name: str, nets: list[str]) -> Path:
    """`nets` routed as if they came before every other signal: on `cur` with only the locked groups', the power
    nets' and GND's copper; then laid in `cur`, whose signals give way to them and are open for the next pass."""
    def fixed(net):
        return R.class_of(net) != "Default" or net == "GND" or any(fnmatch.fnmatchcase(net, p) for p in KEEP)
    text = cur.read_text()
    bare = side(work, f"{name}-bare")
    bare.write_text(without(text, {i[0] for i in items(text) if not fixed(i[1])}))
    rest(work, bare, f"{name}-alone", nets)
    new = [i for i in items((work / f"{name}-alone.kicad_pcb").read_text()) if i[1] in nets]
    room = {n: R.NET_CLASSES[R.class_of(n)][1] for n in {i[1] for i in items(text)}}
    away = {u for u, net, lay, w, a, b in items(text) if net in nets or not fixed(net) and any(
        (lay is None or la is None or la == lay) and _gap(a, b, c, d) < (w + wd) / 2 + room[net] - 1e-3
        for _u, _n, la, wd, c, d in new)}
    blocks = [b for b in re.findall(r"\t\((?:segment|via)\n(?:\t\t[^\n]*\n)*?\t\)\n",
                                    (work / f"{name}-alone.kicad_pcb").read_text())
              if re.search(r'\(uuid "([^"]*)"', b)[1] in {i[0] for i in new}]
    out = side(work, name)
    text = without(text, away)
    at = text.index("\t(segment\n")
    out.write_text(text[:at] + "".join(blocks) + text[at:])
    print(f"{name}: {nets} first; {len({i[1] for i in items(cur.read_text()) if i[0] in away} - set(nets))} nets give way", flush=True)
    return out


def read(pcb: Path, js: Path) -> tuple[list, list, list, dict]:
    """`pcb` for push_route.py: its copper, pads (by way of the file `js`), closed areas and each net's gap."""
    text = pcb.read_text()
    subprocess.run([KICAD_PY, "-B", str(HERE / "push_route.py"), "--pads", str(pcb), str(js)], check=True, stderr=subprocess.DEVNULL)
    drill = {G._via_key(v)[:3]: v[4] for v in G.read_copper(text)[1]}
    held = set(re.findall(r'\(locked yes\)\n(?:\t\t[^\n]*\n)*?\t\t\(uuid "([^"]*)"', text))

    def fixed(uid, net):
        return uid in held or R.class_of(net) != "Default" or net == "GND" or any(fnmatch.fnmatchcase(net, p) for p in KEEP)
    # The tap's end is another net to the push-router, or it would join REWARD_IN to it on the way.
    end = {G._track_key(["REWARD_IN", "F.Cu", 0.15, *a, *b]) for a, b in zip(R.TAP_END, R.TAP_END[1:])}
    pads = json.loads(js.read_text())
    for p in pads:
        if p["net"] == "REWARD_IN" and math.dist((p["x"], p["y"]), R.TAP_END[-1]) < 0.1:
            p["net"] = "REWARD_IN's end"
    copper = [("REWARD_IN's end" if lay and G._track_key([n, lay, w, *a, *b]) in end else n, lay, w, a, b, 0.0 if lay else drill[n, round(a[0], 3), round(a[1], 3)], fixed(u, n))
              for u, n, lay, w, a, b in items(text)]
    shut = FED + SPOKES + [(G.screw_keepout(*G.MOUNT_HOLES["H5"], r=G.BOND_KEEPOUT_R), G.COPPER)]
    for z in G._blocks(text, "zone"):
        if "(tracks not_allowed)" in z:
            pts = [(float(x), float(y)) for x, y in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", z)]
            shut.append((pts, re.findall(r'"([FB]\.Cu)"', re.search(r"\(layers? ([^)]*)\)", z)[1])))
    gaps = {n: R.NET_CLASSES[R.class_of(n)][1] for n in {c[0] for c in copper}}
    return copper, pads, shut, gaps


def shove(work: Path, cur: Path, name: str, nets: list[str]) -> Path:
    """`nets` joined by push_route.py, which cuts only what it must and joins that again."""
    copper, pads, shut, gaps = read(cur, work / f"{name}-pads.json")
    loud = [n for n in gaps if any(fnmatch.fnmatchcase(n, p) for p in LOUD)]
    # Every other signal is looked at too: a joint where two tracks only graze is laid again.
    nets = sorted(nets, key=lambda n: (QUIET + [n]).index(n)) + sorted({c[0] for c in copper if R.class_of(c[0]) == "Default" and c[0] != "GND"} - set(nets))
    tracks, vias, left = P.route(copper, pads, nets, shut, G.outline(), gaps, (0.0, 2.0, G.W, G.H), QUIET,
                                 (QUIET, loud, QUIET_GAP + 0.03))
    drawn_t, drawn_v = {G._track_key(q) for q in R.drawn_tracks()}, {G._via_key(q) for q in R.drawn_vias()}
    out = side(work, name)
    tracks = [q for q in tracks if q[0] != "REWARD_IN's end"]
    seed(out, [q for q in tracks if G._track_key(q) not in drawn_t], [q for q in vias if G._via_key(q) not in drawn_v])
    print(f"{name}: {len(nets)} nets; left {left}", flush=True)
    return out


def passes(work: Path, cur: Path, nets: list[str]) -> None:
    seen: list[dict] = []
    for turn in range(1, PASSES + 1):
        name = f"10-rest{turn}"
        if not (work / f"{name}.done").exists():
            rest(work, cur, name, nets, "--max-ripup", "6")
            stitch(work / f"{name}.kicad_pcb", side(work, f"{name}-gnd"))
            (work / f"{name}.done").touch()
        cur, left = work / f"{name}.kicad_pcb", still_open(work / f"{name}-gnd.kicad_pcb")
        print(f"{name}: open {left}", flush=True)
        nets = [n for n in left if n != "GND"]
        seen.append(left)
        if not nets or turn == PASSES:
            break
        if len(seen) > 1 and sum(left.values()) >= sum(seen[-2].values()):          # no better than the last pass
            break
    finish(work, cur, nets)


def finish(work: Path, cur: Path, nets: list[str]) -> None:
    """The last nets by push_route.py; then the router's areas out, KiCad's fill in and the loose ends off."""
    for turn in range(1, 5):                                # GND's stitching goes in between, and may cut off an island
        cur = shove(work, cur, f"10-push{turn}", nets)
        stitch(cur, side(work, "11-gnd"))
        left = still_open(work / "11-gnd.kicad_pcb")
        print(f"push {turn}: open {left}", flush=True)
        nets = [n for n in left if n != "GND"]
        if not nets:
            break
    open_ = side(work, "11-open")
    text = reopen((work / "11-gnd.kicad_pcb").read_text(), "router: ")
    open_.write_text(re.sub(r"(\t\((?:segment|via)\n(?:\t\t[^\n]*\n)*?)\t\t\(locked yes\)\n", r"\1", text))
    fill(open_, side(work, "final"))
    trimmed = trim(work / "final.kicad_pcb")
    fill(work / "final.kicad_pcb", side(work, "final"))
    holes = grow(work / "final.kicad_pcb")
    fill(work / "final.kicad_pcb", side(work, "final"))
    print(f"mended: {mend(work / 'final.kicad_pcb')} joints", flush=True)
    fill(work / "final.kicad_pcb", side(work, "final"))
    print(f"holes: {holes}", flush=True)
    print(f"final: {trimmed} loose ends off, open {still_open(work / 'final.kicad_pcb')}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
