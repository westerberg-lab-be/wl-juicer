#!/usr/bin/env python3
"""Route the juicer board (Step 9q Part B). Run by hand; no generator or test runs it.

    python3 hardware/gen/route_juicer.py WORKDIR        routes a copy in WORKDIR
    python3 hardware/gen/route_juicer.py WORKDIR --resume [BOARD] [x0,y0,x1,y1 ...]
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
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gen_juicer_pcb as G  # noqa: E402
import juicer_routing as R  # noqa: E402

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
PASSES = 8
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


def trim(pcb: Path) -> int:
    """KiCad's dangling tracks and vias off `pcb`, until none is left (nothing is locked by now). It calls a via
    dangling that has copper on one layer only, even where two tracks meet in it: what opens a net is put back."""
    n, keep, before = 0, set(), still_open(pcb)
    for _turn in range(40):
        old = pcb.read_text()
        ends = {i["uuid"]: i["description"] for v in drc(pcb, "warning")["violations"]
                if v["type"] in ("track_dangling", "via_dangling") for i in v["items"]}
        old, cut = shorten(old, set(ends))
        ids = set(ends) - keep - cut
        new = without(old, ids)
        if not ids and not cut:
            break
        pcb.write_text(new)
        opened = {net for net, k in still_open(pcb).items() if k > before.get(net, 0)}
        if opened:
            back = {i for i in ids if any(f"[{net}]" in ends[i] for net in opened)}
            keep |= back or ids
            pcb.write_text(without(old, ids - keep))
        n += len(ids - keep) + len(cut)
    return n


def resume(work: Path, clear: list[tuple[float, ...]], board: Path | None = None) -> Path:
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
    tracks = [q for q in old["tracks"] if q[0] in nets and G._track_key(q) not in drawn_t
              and not goes(q[0], q[2] < rule[q[0]][0], *q[3:7])]
    vias = [q for q in old["vias"] if q[0] in nets and G._via_key(q) not in drawn_v
            and not goes(q[0], q[3] < rule[q[0]][2][0], q[1], q[2], q[1], q[2])]
    out = side(work, "9-rail")
    seed(out, tracks, vias)
    for _turn in range(10):
        text = out.read_text()
        bad = {i["uuid"] for v in drc(out)["violations"] if v["type"] in (
            "clearance", "shorting_items", "tracks_crossing", "hole_clearance", "hole_to_hole", "items_not_allowed")
            for i in v["items"]}
        new = without(text, bad)
        if new == text:
            break
        out.write_text(new)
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
        clear = [tuple(float(v) for v in a.split(",")) for a in rest_of]
        cur = side(work, "9-via")
        stitch(resume(work, clear, board), cur, "--every-pad")
        stitch(cur, side(work, "9-gnd"))
        left = still_open(work / "9-gnd.kicad_pcb")
        print(f"resume: open {left}", flush=True)
        return passes(work, cur, [n for n in left if n != "GND"])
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
    passes(work, work / "9-rail.kicad_pcb", ["*", "!GND", *(f"!{n}" for n in RAILS + KEEP)])


def passes(work: Path, cur: Path, nets: list[str]) -> None:
    for turn in range(1, PASSES + 1):
        name = f"10-rest{turn}"
        if not (work / f"{name}.done").exists():
            rest(work, cur, name, nets, "--max-ripup", "6")
            stitch(work / f"{name}.kicad_pcb", side(work, f"{name}-gnd"))
            (work / f"{name}.done").touch()
        cur, left = work / f"{name}.kicad_pcb", still_open(work / f"{name}-gnd.kicad_pcb")
        print(f"{name}: open {left}", flush=True)
        nets = [n for n in left if n != "GND"]
        if not nets:
            break
    open_ = side(work, "11-open")                           # the router's areas out, KiCad's fill in
    text = reopen((work / f"{name}-gnd.kicad_pcb").read_text(), "router: ")
    open_.write_text(re.sub(r"(\t\((?:segment|via)\n(?:\t\t[^\n]*\n)*?)\t\t\(locked yes\)\n", r"\1", text))
    fill(open_, side(work, "final"))
    trimmed = trim(work / "final.kicad_pcb")
    fill(work / "final.kicad_pcb", side(work, "final"))
    print(f"final: {trimmed} loose ends off, open {still_open(work / 'final.kicad_pcb')}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
