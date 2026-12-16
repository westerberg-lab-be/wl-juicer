"""The juicer board's placement, checked geometrically before anyone routes it (main-plan
Task 12, Step 2).

WHY THIS FILE EXISTS. `wl-shook` found a 9.65 mm hole through two op-amps at its routing
attempt, which is the most expensive moment to find a placement error. Every rule the
placement must honour is asserted here, against the written `hardware/juicer/juicer.kicad_pcb`,
before Step 4 (routing, the owner's).

INDEPENDENCE. This file reads the board text with its own s-expression reader and its own
geometry. It imports neither `hardware/gen/gen_juicer_pcb.py` nor the vendored
`kicad_pcb.py`, so a generator that computes a position one way and writes it another is
caught here. Parts are found by net, not by reference, wherever a ruling names a function
("the BAT54 on RWD_IN_PROT"), so that a renumbering cannot move a rule onto the wrong part.

NEGATIVE CONTROLS (docs/learnings.md, "a sentence claiming a fix needs a negative control").
Every check is a function that returns its violations. Each is run twice: on the real board,
where it must return none, and on a copy of the board text mutated to break exactly that rule,
where it must return at least one. A check that cannot fail is not a check.

STEP 9o PART A (the owner's decisions of 2026-12-14): THE LINKS ARE FIBER. J4, J5, J12, U6, U9, U57
and their loop, tie and island parts are off the netlist; the new fiber parts (PARKED below) stand
OFF the board, right of its right edge, until Part B places the ST bulkheads; nothing on the board
moved and the outline (with its BNC notches) is unchanged. So:
  * the checks below run on the board WITHOUT the parked parts (on_board()): a parked part is not
    placed, and Part B owns its placement rules;
  * the checks whose subject is gone are RETIRED, each with its reason and the Part B work that
    replaces it (RETIRED_CHECKS), and kept: test_the_retired_checks_have_nothing_left_to_check
    holds that the board really has none of their parts, with the Step 9n board (3edcce1) as its
    negative control, and their own negative controls are kept beside them (RETIRED_BREAKERS);
  * the tests of --apply-box and --refreeze are skipped with the reason: both refuse until Part B
    rewrites the panel row (test_apply_box_and_refreeze_refuse_until_part_b holds the refusal).

WHAT IS NOT HERE, AND WHY. A rule that concerns copper the owner has not drawn yet -- the
Kelvin VIN/SENSE traces, the GND return of D2/D3, the anode copper of the clamps, the corner's
star point -- is a routing rule. It is recorded in hardware/juicer/floorplan.md and enforced at
Step 5 (the routed-board pass). Placement can only make those routes short, and that is what is
asserted here.
"""
from __future__ import annotations

import itertools
import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import dataclasses

import pytest

REPO_ROOT = Path(__file__).parents[1]
PCB = REPO_ROOT / "hardware" / "juicer" / "juicer.kicad_pcb"
NETLIST = REPO_ROOT / "hardware" / "juicer" / "juicer.net"
DRU = REPO_ROOT / "hardware" / "juicer" / "juicer.kicad_dru"

COPPER = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
# STEP 9o PART A. Restated, not imported (INDEPENDENCE above); test_the_parked_parts_are_the_generators
# holds them equal to gen_juicer_pcb.PARKED and juicer_refs.RETIRED_REFS.
PARKED = ("U204", "C208", "U205", "C209", "U206", "R213", "Q201", "R214", "C210", "C211",
          "U207", "R215", "Q202", "R216", "R217", "C212", "C213", "R218", "C214")
RETIRED = frozenset({"J4", "FB1", "R17", "D4", "TVS1", "R18", "U6", "NT1", "R22", "U9", "D5", "TVS2",
                     "R23", "FB2", "J5", "NT2", "U57", "C101", "C102", "J12", "R113", "D10", "D11"})
BASE_9N = "3edcce1"                      # the last Step 9n board: the retired checks' negative control
PART_B = "Step 9o Part A: refuses until Part B re-places the panel with the ST bulkheads"

# --- the floorplan's numbers (hardware/juicer/floorplan.md states each one's source) --------
BOARD_W, BOARD_H = 175.0, 140.0          # in the HQ011EMS (Step 9n Part 2); provisional with the box
PANEL_EDGE_Y = BOARD_H                   # J4, J5 and J12 sit on the panel edge
MOTOR_CORNER = (0.0, 0.0, 84.0, 60.0)     # x0, y0, x1, y1
MOAT_OPENING_MAX = 10.0                  # the corner's one join to the logic ground
PCBWAY_EDGE = 0.3                        # kicad-happy:pcbway, copper to the board edge
TIE_TRACK_MAX = 5.0                      # R-L60 test 1
GAP_BAND_MIN = 1.0                       # R-L60 test 2
CLAMP_MAX = 10.0                         # R-L60 test 3; spec Sec.7.5 ES-001/ES-002
GND_VIA_KEEPOUT = 10.0                   # R-L60 test 4; BE-003 as amended
ISO_CLEAR = 8.0                          # SLLSER9E Sec.5.6, CLR/CPG for the DW package
TIMING_FROM_HEAT = 30.0                  # R-L59: D7, D8 and the timing R/C from HS1/HS2, Q12/Q19
TIMING_FROM_LDO = 20.0     # mm; this draft's figure, as TIMING_FROM_HEAT is
PACK_VIN_MAX, PACK_DRAIN_MAX = 5.0, 2.0  # D2/D3 to the controller's VIN pin, the FET drain
GATE_R_MAX = 3.0                         # R15/R16 copper to the GATE pin
KELVIN_MAX = 3.0                         # U4/U5 VIN, SENSE copper to the FET's drain, source
TP_PAIR_MAX = 10.0                       # TP2 within a probe lead's reach of TP1
TP_TALL_CLEAR = 8.0                      # no tall part's courtyard nearer a test point
TP_FROM_CABLE = 25.0                     # TP1/TP2 from the BNCs and U6/U9's cable side
R116_MAX = 5.0                           # R116 copper to the MCU's pad (TP_BENCH_MCU)
BYPASS_MAX = 3.0                         # mm, copper to copper: an IC's 100 nF to its supply pin
CABLE_X0, CABLE_Y0 = 117.5, 114.5        # the CHASSIS island's left side; the U6/U9 gap's centre
ANODE_TO_TIE_MAX = 3.0                   # I-2: TVS/BAT54 anode to its loop's tie pad
SURGE_RETURN_MAX = 10.0                  # M-3: D2/D3 GND pad to J1/J3 GND pin
# THE BOX. Every wall figure comes from the one table the generator reads too,
# hardware/juicer/enclosure.json (review 1, I-2): nothing here restates a wall. ENC is a module
# global so that a test can check a board made from another table against that table.
ENCLOSURE_FILE = REPO_ROOT / "hardware" / "juicer" / "enclosure.json"
ENC = json.loads(ENCLOSURE_FILE.read_text())["table"]
SCREW_HEAD_R = 3.5                       # the M3 screw's ISO 7089 washer, 7.0 across (an M3.5 pan head too)
SLOT_FLOAT_MIN = 0.6                     # review 1, I-3: each hole lets its screw move +-0.6 in y
SCREW_D = 3.0                            # M3 into the Keystone 24431 standoffs (owner, 2026-12-13, option A)
SLOT_X_LOOSE_MAX = 0.9                   # 3.9 mm across, PCBWay's routed fallback (fix round 2, N-3), still holds
SCREW_KEEPOUT_MARGIN = 0.2               # fix round 2, N-4: no copper within the swept washer and 0.2 round it
CORNER_CLEAR = 0.5                       # this draft's: a board corner inside the box's radius by this
BNC_SHOULDER = 8.42                      # VBM511-1502: centre pin to the flange's front face, printed
BNC_FLANGE_REAR_MIN = 6.92               # centre pin to the flange's rear face, worst case (7.12 - 0.2)
BNC_FLANGE_HALF = 7.75                   # half the flange's 15.1 width, +0.2
BNC_EDGE_FROM_WALL_MIN = 1.3             # the brief's floor: the board edge under a BNC from the wall
BNC_FLANGE_BELOW_TOP = 1.7               # 12.2 / 2 - 4.4: how far the flange reaches below the board top
M8_FLANGE = 7.8                          # M8S-03PMMR-SF8001: pad 1 to the flange's face
# Fix round 3 (the owner, 2026-12-13, option (a)): J12 is the connector that seats. Each connector's
# reach to the wall varies by its seat, its land and its float (floorplan.md Sec.2), and the wall's
# inner face by WALL_FACE_TOL at each cut-out. J12 stands the table's j12_lead nearer the wall than
# the BNCs, so it touches first at every corner of these; each BNC's stand-off, up to BNC_SHIM_MAX,
# is filled with metal shims.
BNC_REACH_TOL = 0.4 + 0.075 + 0.1        # seat (Vitelec issue 6) + land (PCBWay) + legs' float [A]
J12_REACH_TOL = 0.25 + 0.075 + 0.1       # flange [A; neither Rev C nor Rev D prints it] + land + float [A]
WALL_FACE_TOL = 0.1                      # the casting's inner face at each cut-out [A]
BNC_SHIM_MAX = 2.4                       # the owner's: the BNCs take metal shims up to 2.4 mm
BNC_THREAD, BNC_NUT, BNC_LOCK_WASHER = 9.8, 2.6, 1.0   # [C] 20.3 - 10.5; [P] item 5; [A] item 4
WALL_T_MIN, WALL_T_MAX = 2.5 - 0.3, 2.5 + 0.3   # Gainta HQ011, +-0.3
M8_PANEL = (2.0, 4.0)                    # Amphenol LTW Rev D (2025-06-19), as Rev C: "panel thickness 2.0~4.0mm"
BNC_HOLE_MAX = 20.0                      # M-6: J4 to the nearest mounting hole
HS_WEB_FACE, HS_POCKET_W, HS_FIN_TIP, HS_NOTCH_W = 0.785, 15.88, 6.35, 11.18   # Boyd 531002
TAB_TO_LEAD = (2.41 + 2.92) / 2          # Vishay TO-220AB J(1), doc 66542
TO220_W, TO220_A = 10.52, 4.65           # the same drawing, E and A maxima
TAB_TO_WEB_MAX = 0.5                     # the Sil-Pad 900S is 0.23
STEP_NETS = ("STEP_CLK", "GATED_STEP", "STEP")
# The encoder's leads at J6, each with its series 1k to the filter node (Step 9n fix round 1).
ENCODER_LEADS = {"ENCODER_A_IN": "ENCODER_A_RC", "ENCODER_B_IN": "ENCODER_B_RC",
                 "ENCODER_Z_IN": "ENCODER_Z_RC"}
OSC_NETS = ("OSC_IN", "OSC_OUT", "XTAL_MID")
CK002_MAX, CK003_MIN = 100.0, 10.0       # spec Sec.7.5
OSC_PART_MAX, OSC_NET_MAX = 8.0, 15.0    # this draft's figures: just above what it has
LDO3_IN_MAX, DIP_NET_MAX = 20.0, 70.0    # likewise
STEP_PLACED_MAX, REWARD_RAW_MAX = 60.0, 30.0
LDO_CAPS, LDO_CAP_MAX = {"C7": "U1", "C12": "U2", "C17": "U3"}, 5.0
BL25_GAP = 20.0                          # J7 to J8, courtyard to courtyard
# Step 9n Part 2: D201/D202 to J6's pin, R209-R211 and C203-C205 to U202's input. D201 is one SOT-563
# for both A and B, and J6's pins are 2 mm apart, so its B channel cannot stand at its pin.
ENC_CLAMP_MAX, ENC_RC_MAX = 6.0, 4.0
SHUNT_REACH = 4.06                       # a parked shunt's far end past pin 1's centre
LEAD_FILTER_MAX = 3.0                    # N-10: C104/C105 to U30's input pins



def wall_y() -> float:
    """The panel wall's inner face in the board frame, from the table."""
    return ENC["panel_face_y"] - ENC["board_origin"][1]


def right_wall_x() -> float:
    return ENC["right_face_x"] - ENC["board_origin"][0]


def is_hole(f) -> bool:
    return "MountingHole" in f.lib


INTERNAL_NETS = frozenset({"GND", "+5V", "+3V3", "VBAT"})
ISO_NETS = frozenset({"GND_ISO", "STATUS_VCC_ISO", "STATUS_TXD_ISO", "STATUS_OUT_ISO",
                      "STATUS_VCC2_ISO"})


# =============================================================================================
# Reading the board
# =============================================================================================
_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def sexpr(text: str) -> list:
    stack: list[list] = [[]]
    for tok in _TOKEN.findall(text):
        if tok == "(":
            stack.append([])
        elif tok == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif tok.startswith('"'):
            stack[-1].append(tok[1:-1].replace('\\"', '"'))
        else:
            stack[-1].append(tok)
    return stack[0][0]


def kids(node, tag):
    return [c for c in node if isinstance(c, list) and c and c[0] == tag]


def kid(node, tag):
    k = kids(node, tag)
    return k[0] if k else None


def xy(node) -> tuple[float, float]:
    return float(node[1]), float(node[2])


def rotate(x, y, deg):
    """KiCad's frame: y down, a positive angle turns counter-clockwise on screen."""
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return x * c + y * s, -x * s + y * c


def arc_pts(a, m, b, n=24):
    (ax, ay), (bx, by), (cx, cy) = a, m, b
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [a, m, b]
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    t0, tm, t1 = (math.atan2(p[1] - uy, p[0] - ux) for p in (a, m, b))
    tau = 2 * math.pi
    sweep = (t1 - t0) % tau
    if (tm - t0) % tau > sweep:
        sweep -= tau
    return [(ux + r * math.cos(t0 + sweep * i / n), uy + r * math.sin(t0 + sweep * i / n))
            for i in range(n + 1)]


@dataclass
class Pad:
    ref: str
    num: str
    kind: str                     # smd, thru_hole, np_thru_hole, connect
    x: float
    y: float
    poly: list[tuple[float, float]]
    layers: frozenset[str]
    net: str
    drill: float = 0.0


@dataclass
class Fp:
    ref: str
    lib: str
    x: float
    y: float
    rot: float
    sheet: str
    pads: list[Pad] = field(default_factory=list)
    side: str = "F"
    crtyd: tuple[float, float, float, float] | None = None        # absolute bbox
    value: str = ""
    crtyd_local: tuple[float, float, float, float] | None = None  # in the footprint's frame
    pads_local: list[tuple[str, list[tuple[float, float]]]] = field(default_factory=list)


@dataclass
class Zone:
    name: str
    net: str
    layers: frozenset[str]
    keepout: dict[str, str]
    pts: list[tuple[float, float]]


@dataclass
class Board:
    text: str
    fps: dict[str, Fp]
    segments: list[tuple[tuple[float, float], tuple[float, float], float, str, str]]
    vias: list[tuple[tuple[float, float], float, str]]
    zones: list[Zone]
    edge: tuple[float, float, float, float]             # the outline's bounding box
    copper_layers: list[str]
    stackup: list
    texts: list[str]
    silk: list[tuple[str, tuple[float, float, float, float]]]    # F.SilkS text, its box
    outline: list[tuple[float, float]] = field(default_factory=list)   # Edge.Cuts, one polygon

    def pads(self):
        for f in self.fps.values():
            yield from f.pads

    def pad(self, ref, num) -> list[Pad]:
        return [p for p in self.fps[ref].pads if p.num == num]

    def on_net(self, net) -> list[Pad]:
        return [p for p in self.pads() if p.net == net]


def _pad_shape(shape, w, h, n=24):
    if shape == "circle":
        r = w / 2
        return [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n))
                for i in range(n)]
    if shape == "oval":
        r = min(w, h) / 2
        out = []
        if w >= h:
            cx = w / 2 - r
            out += [(cx + r * math.cos(t), r * math.sin(t))
                    for t in (math.pi * (-0.5 + i / 12) for i in range(13))]
            out += [(-cx + r * math.cos(t), r * math.sin(t))
                    for t in (math.pi * (0.5 + i / 12) for i in range(13))]
        else:
            cy = h / 2 - r
            out += [(r * math.cos(t), cy + r * math.sin(t))
                    for t in (math.pi * (i / 12) for i in range(13))]
            out += [(r * math.cos(t), -cy + r * math.sin(t))
                    for t in (math.pi * (1 + i / 12) for i in range(13))]
        return out
    # rect, roundrect, trapezoid, custom: the anchor's rectangle (a roundrect's corners are
    # inside it, so this errs towards reporting a clash, never towards hiding one)
    return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]


def _text_box(t) -> tuple[float, float, float, float]:
    """An unrotated board text's box, taking each character as wide as it is tall (KiCad's
    stroke font is a little narrower, so the box errs large)."""
    x, y = (float(v) for v in kid(t, "at")[1:3])
    effects = kid(t, "effects")
    size = float(kid(kid(effects, "font"), "size")[1])
    just = kid(effects, "justify") or []
    w = size * len(t[1])
    x0 = x if "left" in just else x - w if "right" in just else x - w / 2
    return (x0, y - size / 2, x0 + w, y + size / 2)


def parse(text: str) -> Board:
    root = sexpr(text)
    nets = {n[1]: n[2] for n in kids(root, "net")}
    copper = [ly[1] for ly in kid(root, "layers")[1:] if ly[1].endswith(".Cu")]
    setup = kid(root, "setup")
    stack = kid(setup, "stackup") if setup else None
    fps: dict[str, Fp] = {}
    for f in kids(root, "footprint"):
        at = kid(f, "at")
        fx, fy = xy(at)
        rot = float(at[3]) if len(at) > 3 else 0.0
        ref = next(p[2] for p in kids(f, "property") if p[1] == "Reference")
        sn = kid(f, "sheetname")
        fp = Fp(ref, f[1], fx, fy, rot, sn[1] if sn else "",
                value=next((p[2] for p in kids(f, "property") if p[1] == "Value"), ""),
                side=kid(f, "layer")[1][0])

        def absolute(lx, ly):
            dx, dy = rotate(lx, ly, rot)
            return fx + dx, fy + dy

        cpts = []
        for g in f:
            if not (isinstance(g, list) and g and g[0] in ("fp_line", "fp_rect", "fp_arc",
                                                           "fp_circle", "fp_poly")):
                continue
            layer = kid(g, "layer")
            if not layer or not layer[1].endswith("CrtYd"):
                continue
            if g[0] in ("fp_line", "fp_rect"):
                cpts += [xy(kid(g, "start")), xy(kid(g, "end"))]
            elif g[0] == "fp_arc":
                cpts += arc_pts(xy(kid(g, "start")), xy(kid(g, "mid")), xy(kid(g, "end")))
            elif g[0] == "fp_circle":
                (cx, cy), (ex, ey) = xy(kid(g, "center")), xy(kid(g, "end"))
                r = math.hypot(ex - cx, ey - cy)
                cpts += [(cx - r, cy - r), (cx + r, cy + r)]
            else:
                cpts += [xy(p) for p in kids(kid(g, "pts"), "xy")]
        if cpts:
            fp.crtyd_local = (min(p[0] for p in cpts), min(p[1] for p in cpts),
                              max(p[0] for p in cpts), max(p[1] for p in cpts))
            cl = fp.crtyd_local
            corners = [absolute(a, b) for a in (cl[0], cl[2]) for b in (cl[1], cl[3])]
            fp.crtyd = (min(c[0] for c in corners), min(c[1] for c in corners),
                        max(c[0] for c in corners), max(c[1] for c in corners))
        for p in kids(f, "pad"):
            pat = kid(p, "at")
            lx, ly = xy(pat)
            pang = float(pat[3]) if len(pat) > 3 else 0.0     # absolute in a board file
            w, h = (float(v) for v in kid(p, "size")[1:3])
            shape = _pad_shape(p[3], w, h)
            ax, ay = absolute(lx, ly)
            poly = [(ax + dx, ay + dy) for dx, dy in (rotate(sx, sy, pang) for sx, sy in shape)]
            local = [(lx + dx, ly + dy) for dx, dy in
                     (rotate(sx, sy, pang - rot) for sx, sy in shape)]
            lay = frozenset(kid(p, "layers")[1:])
            if "*.Cu" in lay:
                lay = frozenset(COPPER)
            net = kid(p, "net")
            drill = kid(p, "drill")
            dval = 0.0
            if drill:
                nums = [float(v) for v in drill[1:] if re.fullmatch(r"-?[\d.]+", str(v))]
                dval = max(nums) if nums else 0.0
            fp.pads.append(Pad(ref, p[1], p[2], ax, ay, poly, lay & frozenset(COPPER),
                               net[2] if net and len(net) > 2 else "", dval))
            fp.pads_local.append((p[1], local))
        fps[ref] = fp
    segs = []
    for s in kids(root, "segment"):
        segs.append((xy(kid(s, "start")), xy(kid(s, "end")), float(kid(s, "width")[1]),
                     kid(s, "layer")[1], nets.get(kid(s, "net")[1], "")))
    vias = []
    for v in kids(root, "via"):
        vias.append((xy(kid(v, "at")), float(kid(v, "size")[1]), nets.get(kid(v, "net")[1], "")))
    zones = []
    for z in kids(root, "zone"):
        ko = kid(z, "keepout")
        layers = kid(z, "layers") or kid(z, "layer")
        name = kid(z, "name")
        zones.append(Zone(name[1] if name else "", (kid(z, "net_name") or ["", ""])[1],
                          frozenset(layers[1:]),
                          {k[0]: k[1] for k in ko[1:]} if ko else {},
                          [xy(p) for p in kids(kid(kid(z, "polygon"), "pts"), "xy")]))
    edge, outline = None, []
    for g in kids(root, "gr_rect"):
        if kid(g, "layer")[1] == "Edge.Cuts":
            (x0, y0), (x1, y1) = xy(kid(g, "start")), xy(kid(g, "end"))
            outline = rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    for g in kids(root, "gr_poly"):
        if kid(g, "layer")[1] == "Edge.Cuts":
            outline = [xy(q) for q in kids(kid(g, "pts"), "xy")]
    if outline:
        edge = bbox(outline)
    texts = [t[1] for t in kids(root, "gr_text")]
    silk = [(t[1], _text_box(t)) for t in kids(root, "gr_text") if kid(t, "layer")[1] == "F.SilkS"]
    return Board(text, fps, segs, vias, zones, edge, copper, stack, texts, silk, outline)


@lru_cache(maxsize=1)
def _real() -> Board:
    assert PCB.exists(), f"{PCB} missing: run python3 hardware/gen/gen_juicer_pcb.py"
    return parse(PCB.read_text())


@pytest.fixture(scope="module")
def board() -> Board:
    return _real()


def on_board(b: Board) -> Board:
    """`b` without the parked Step 9o parts (module docstring)."""
    return dataclasses.replace(b, fps={r: f for r, f in b.fps.items() if r not in PARKED})


# =============================================================================================
# Geometry
# =============================================================================================
def _edges(poly):
    return list(zip(poly, poly[1:] + poly[:1]))


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def inside(pt, poly) -> bool:
    x, y = pt
    hit = False
    for (x0, y0), (x1, y1) in _edges(poly):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def _segs_cross(a, b, c, d) -> bool:
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (o(a, b, c) * o(a, b, d) < 0) and (o(c, d, a) * o(c, d, b) < 0)


def poly_dist(p, q) -> float:
    """Least distance between two polygons; 0 if they touch or overlap."""
    if any(inside(v, q) for v in p) or any(inside(v, p) for v in q):
        return 0.0
    for a, b in _edges(p):
        for c, d in _edges(q):
            if _segs_cross(a, b, c, d):
                return 0.0
    qe, pe = _edges(q), _edges(p)
    return min(min(_seg_dist(v, c, d) for v in p for c, d in qe),
               min(_seg_dist(v, a, b) for v in q for a, b in pe))


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bbox(poly):
    return (min(p[0] for p in poly), min(p[1] for p in poly),
            max(p[0] for p in poly), max(p[1] for p in poly))


def bbox_gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def seg_poly(a, b, w):
    """A track as a polygon (its rectangle; the round ends add w/2 that the gap tests treat
    by distance)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1e-9
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    return [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny),
            (a[0] - nx, a[1] - ny)]


def circle(x, y, r, n=24):
    return [(x + r * math.cos(2 * math.pi * i / n), y + r * math.sin(2 * math.pi * i / n))
            for i in range(n)]


def copper_items(b: Board, layer=None):
    """(owner, net, polygon) for every pad, track and via (and zone with a net), on `layer`."""
    for p in b.pads():
        if layer is None or layer in p.layers:
            if p.layers:
                yield (f"{p.ref}.{p.num}", p.net, p.poly)
    for a, c, w, lay, net in b.segments:
        if layer is None or lay == layer:
            yield (f"track {net}", net, seg_poly(a, c, w))
    for (x, y), size, net in b.vias:
        yield (f"via {net}", net, circle(x, y, size / 2))
    for z in b.zones:
        if z.net and (layer is None or layer in z.layers):
            yield (f"zone {z.net}", z.net, z.pts)


def copper_gap(p1: list[Pad], p2: list[Pad]) -> float:
    return min(poly_dist(a.poly, c.poly) for a in p1 for c in p2)


# =============================================================================================
# Mutations, for the negative controls
# =============================================================================================
def _fp_span(text: str, ref: str) -> tuple[int, int]:
    i = text.index(f'(property "Reference" "{ref}"')
    s = text.rindex("\t(footprint ", 0, i)
    e = text.find("\t(footprint ", i)
    for stop in ("\t(gr_", "\t(segment", "\t(zone", "\t(via"):
        j = text.find(stop, i)
        if j != -1 and (e == -1 or j < e):
            e = j
    return s, e if e != -1 else len(text)


def moved(text: str, ref: str, x: float, y: float, rot: float | None = None) -> str:
    s, e = _fp_span(text, ref)
    block = text[s:e]
    m = re.search(r"\(at (-?[\d.]+) (-?[\d.]+)( -?[\d.]+)?\)", block)
    r = (m.group(3) or "") if rot is None else f" {rot}"
    block = block[:m.start()] + f"(at {x} {y}{r})" + block[m.end():]
    return text[:s] + block + text[e:]


def _net_no(text: str, net: str) -> str:
    return re.search(rf'\t\(net (\d+) "{re.escape(net)}"\)', text).group(1)


def with_via(text: str, x: float, y: float, net: str) -> str:
    v = (f'\t(via\n\t\t(at {x} {y})\n\t\t(size 0.6)\n\t\t(drill 0.3)\n'
         f'\t\t(layers "F.Cu" "B.Cu")\n\t\t(net {_net_no(text, net)})\n\t)\n')
    i = text.rindex(")")
    return text[:i] + v + text[i:]


def with_zone(text: str, pts, net: str, layers=("F.Cu",)) -> str:
    body = " ".join(f"(xy {x} {y})" for x, y in pts)
    lay = " ".join(f'"{name}"' for name in layers)
    z = (f'\t(zone\n\t\t(net {_net_no(text, net)})\n\t\t(net_name "{net}")\n\t\t(layers {lay})\n'
         f'\t\t(polygon\n\t\t\t(pts {body})\n\t\t)\n\t)\n')
    i = text.rindex(")")
    return text[:i] + z + text[i:]


def without_zone(text: str, name_fragment: str) -> str:
    out, n = [], 0
    for chunk in re.split(r"(?=\t\(zone\n)", text):
        if chunk.startswith("\t(zone\n") and '(name "' in chunk and name_fragment in \
                re.search(r'\(name "([^"]*)"', chunk).group(1):
            n += 1
            tail = chunk.index("\n\t)\n") + 4
            out.append(chunk[tail:])
        else:
            out.append(chunk)
    assert n, f"no zone named *{name_fragment}*"
    return "".join(out)


def without_segments(text: str, net: str) -> str:
    no = _net_no(text, net)
    pat = re.compile(r"\t\(segment\n(?:\t\t[^\n]*\n)*?\t\t\(net " + no + r"\)\n(?:\t\t[^\n]*\n)*?\t\)\n")
    out, n = pat.subn("", text)
    assert n, "no segment removed"
    return out


# =============================================================================================
# The checks. Each returns its violations; [] is a pass.
# =============================================================================================
def check_outline_and_stackup(b: Board) -> list[str]:
    out = []
    if b.copper_layers != list(COPPER):
        out.append(f"copper layers {b.copper_layers}, want {list(COPPER)}")
    back = round(BOARD_H - ENC.get("depth", BOARD_H), 3)     # fix round 5: the feedthrough edge
    if b.edge != (0.0, back, BOARD_W, BOARD_H):
        out.append(f"Edge.Cuts {b.edge}, want 0,{back},{BOARD_W},{BOARD_H} (depth {ENC.get('depth', BOARD_H)})")
    diel = [(float(kid(ly, "thickness")[1]), float(kid(ly, "epsilon_r")[1]))
            for ly in kids(b.stackup or [], "layer") if kid(ly, "epsilon_r")]
    if diel != [(0.1855, 4.74), (1.03, 4.6), (0.1855, 4.74)]:
        out.append(f"dielectrics {diel}: not PCBWay's standard 4L 1.6 mm (#1)")
    return out


def check_courtyard_encloses_pads(b: Board) -> list[str]:
    out = []
    for f in b.fps.values():
        if f.crtyd_local is None:
            if f.lib.startswith("NetTie:"):     # drawn with no courtyard; pads are the part
                continue
            out.append(f"{f.ref}: no courtyard")
            continue
        x0, y0, x1, y1 = f.crtyd_local
        for num, poly in f.pads_local:
            px0, py0, px1, py1 = bbox(poly)
            if px0 < x0 - 1e-3 or py0 < y0 - 1e-3 or px1 > x1 + 1e-3 or py1 > y1 + 1e-3:
                out.append(f"{f.ref} pad {num}: copper outside the courtyard")
    return out


def _pairs(items, key, gap=0.0):
    items = sorted(items, key=lambda t: key(t)[0])
    for i, a in enumerate(items):
        ka = key(a)
        for c in items[i + 1:]:
            kc = key(c)
            if kc[0] > ka[2] + gap:
                break
            if kc[1] <= ka[3] + gap and ka[1] <= kc[3] + gap:
                yield a, c


def is_bnc(f: Fp) -> bool:
    return ":BNC_" in f.lib


# The only two pairs that may share a courtyard: each pass device is bolted inside its heatsink
# (review 1, C-1). Everything else in this file still applies to them.
MATED = {"Q12": "HS1", "Q19": "HS2"}


def mated(a: str, c: str) -> bool:
    return MATED.get(a) == c or MATED.get(c) == a


def check_pass_devices_sit_on_their_heatsinks(b: Board) -> list[str]:
    """Review 1, C-1. In the heatsink's own frame: the tab's back lies flat on the web, one
    Sil-Pad off it; the body is inside the pocket between the fins; the leads are inside the
    notch cut in the web's foot. Dimensions: Boyd 531002 (stock footprint outline and the 5310
    data sheet), Vishay TO-220AB (doc 66542)."""
    out = []
    for q_ref, hs_ref in MATED.items():
        q, hs = b.fps[q_ref], b.fps[hs_ref]
        local = [rotate(p.x - hs.x, p.y - hs.y, -hs.rot) for p in q.pads]
        cx = sum(x for x, _ in local) / len(local)
        row = local[0][1]
        if max(abs(y - row) for _, y in local) > 0.01 or (q.rot - hs.rot) % 360 != 0:
            out.append(f"{q_ref}: not square to {hs_ref}, tab towards the web")
            continue
        gap = row - TAB_TO_LEAD - HS_WEB_FACE
        if not 0.0 <= gap <= TAB_TO_WEB_MAX:
            out.append(f"{q_ref}: tab face {gap:.2f} mm from {hs_ref}'s web, want 0 to {TAB_TO_WEB_MAX}")
        if abs(cx) + TO220_W / 2 > HS_POCKET_W / 2:
            out.append(f"{q_ref}: body outside {hs_ref}'s pocket (centre {cx:+.2f} mm)")
        if gap + HS_WEB_FACE + TO220_A > HS_FIN_TIP:
            out.append(f"{q_ref}: body stands proud of {hs_ref}'s fins")
        xs = [v for p in q.pads for v in (bbox(p.poly)[0] - hs.x, bbox(p.poly)[2] - hs.x)]
        if max(map(abs, xs)) > HS_NOTCH_W / 2:
            out.append(f"{q_ref}: leads outside {hs_ref}'s notch")
    return out


def check_panel_connectors_seat_on_one_wall(b: Board) -> list[str]:
    """J4, J5 and J12 share one wall, and each points out of the box (review 1, M-7). J12's seat
    is on the table's wall line; the BNCs' seats stand the table's j12_lead behind it (fix round
    3), both outside the board edge."""
    out = []
    for f in b.fps.values():
        want = wall_y()
        if is_bnc(f):
            seat = f.y + BNC_SHOULDER
            want = round(wall_y() - ENC.get("j12_lead", 0.0), 3)
            # rotation 0 puts the mating end towards +y: the courtyard reaches further past the
            # pin towards the wall than behind it (the VBM511's rear legs are behind the pin)
            outward = f.rot % 360 == 0 and f.crtyd and f.crtyd[3] - f.y > f.y - f.crtyd[1]
        elif f.ref == "J12":
            seat, outward = f.y + M8_FLANGE, f.rot % 360 == 90
        else:
            continue
        if not outward:
            out.append(f"{f.ref} does not face the panel")
        if abs(seat - want) > 0.01:
            out.append(f"{f.ref} seats at y {seat:.2f}, want {want} (the wall at {wall_y()})")
    return out


def panel_seat_corners(lead: float) -> tuple[float, float]:
    """Every corner of the panel row's tolerances, for J12's seat `lead` mm nearer the wall than a
    BNC's: (the least margin by which J12 touches the wall before that BNC, the greatest gap the BNC
    is then left to shim). Pushing the board to the wall, the connector with the smaller gap
    touches first; a gap is the wall's face at its cut-out less the connector's reach."""
    worst_first, worst_gap = math.inf, -math.inf
    for rj, rb, wj, wb in itertools.product((-J12_REACH_TOL, J12_REACH_TOL), (-BNC_REACH_TOL, BNC_REACH_TOL),
                                            (-WALL_FACE_TOL, WALL_FACE_TOL), (-WALL_FACE_TOL, WALL_FACE_TOL)):
        gap_j12 = wj - (lead + rj)              # in the frame where a nominal BNC seat is at 0
        gap_bnc = wb - rb
        worst_first = min(worst_first, gap_bnc - gap_j12)
        worst_gap = max(worst_gap, gap_bnc - gap_j12)
    return round(worst_first, 6), round(worst_gap, 6)


def check_j12_seats_first(b: Board) -> list[str]:
    """Fix round 3 (the owner, 2026-12-13, option (a)). From the lands on the board: J12's seat
    stands far enough ahead of each BNC's that J12 touches the wall first at every tolerance
    corner, so its panel O-ring is squeezed and its grip is the wall alone (within Rev D's 2.0 to
    4.0); and no BNC is left a gap over BNC_SHIM_MAX, whose shims, wall, lock washer and nut fit
    the BNC's thread."""
    out = []
    j12 = b.fps["J12"].y + M8_FLANGE
    for f in sorted((f for f in b.fps.values() if is_bnc(f)), key=lambda f: f.ref):
        lead = round(j12 - (f.y + BNC_SHOULDER), 6)
        first, gap = panel_seat_corners(lead)
        if first < -1e-9:
            out.append(f"{f.ref} can touch the wall {-first:.3f} mm before J12 (J12 leads it by {lead:.3f})")
        if gap > BNC_SHIM_MAX + 1e-9:
            out.append(f"{f.ref} can stand {gap:.3f} mm off the wall, past the {BNC_SHIM_MAX} mm of shims")
        if gap + WALL_T_MAX + BNC_LOCK_WASHER + BNC_NUT > BNC_THREAD + 1e-9:
            out.append(f"{f.ref}: at {gap:.3f} mm of shims the nut runs off the {BNC_THREAD} mm thread")
    if not (M8_PANEL[0] <= WALL_T_MIN and WALL_T_MAX <= M8_PANEL[1]):
        out.append("J12's grip, the wall alone, is outside Rev D's panel range")
    return out


# Re-review 2, I-6 (fix round 4): inserting the board with J4, J5 and J12 soldered. No maker's STEP
# model was to be had (DigiKey lists the VBM511-1502's drawing and photo only; KiCad 10 ships no 3D
# model for either part), so these are the drawings' figures. Each thread goes through its cut-out
# straight (the BNC's 12.7 in 12.8, the M8 in 8.1), so the board is level on the standoff tops when the
# first thread reaches the wall's inner face, and that far behind its final place.
BNC_THREAD_TOL = 0.4                     # 20.3 and 10.5, each +-0.2 (Vitelec general tolerance)
J12_THREAD, J12_THREAD_TOL = 8.9, 0.3    # Rev D side view, the seat to the thread's front [S], +-0.3 [A]
BOX_SPAN_TOL = 0.3                       # Gainta HQ011: 151 +-0.3 between the long walls' inner faces
BOX_SPAN_TOL_MEASURED = 0.1              # once the owner has measured his box (Sec.1.1)
OUTLINE_TOL = 0.2                        # PCBWay: each board edge to the lands
INSERT_MARGIN_MIN, PANEL_EDGE_GAP_MIN = 0.0, 0.0  # touching is a fail; the margins are stated


def insertion_room(b: Board, inside_y: float, span_tol: float, shift: float = 0.0,
                   edge: tuple[float, float] | None = None) -> dict:
    """Every corner of the tolerances, with the panel row (J4, J5, J12) moved `shift` mm on the board
    (+ towards the panel edge) and J12 seated, for the board's own feedthrough and panel edges (or
    `edge`, (back, front), board y): the least room behind the back edge when each kind of
    connector's thread reaches the wall ("bnc", "j12"; the feedthrough wall's face +-WALL_FACE_TOL),
    and the panel edge's least gap to the panel wall ("gap"; J12 cannot seat if it touches). A BNC's
    travel is BNC_THREAD - g, g its final stand-off: the worst is g = 0. Both insertions are the
    same: the second (after shimming) ends where J12 seats, as the first does, and the shims ride
    the thread behind its front."""
    back_y, front_y = (b.edge[1], b.edge[3]) if edge is None else edge
    j12_seat = b.fps["J12"].y + M8_FLANGE + shift
    oy = inside_y - j12_seat                   # the board frame's box Y with J12 seated, nominal
    leads = [round(j12_seat - (f.y + shift + BNC_SHOULDER), 6) for f in b.fps.values() if is_bnc(f)]
    worst = {"bnc": math.inf, "j12": math.inf, "gap": math.inf}
    for lead in leads:
        for w, wj, wb, we, wf, rj, rb, ob, of, lt, jt in itertools.product(
                (-span_tol, span_tol), *[(-WALL_FACE_TOL, WALL_FACE_TOL)] * 4,
                (-J12_REACH_TOL, J12_REACH_TOL), (-BNC_REACH_TOL, BNC_REACH_TOL),
                (-OUTLINE_TOL, OUTLINE_TOL), (-OUTLINE_TOL, OUTLINE_TOL),
                (-BNC_THREAD_TOL, BNC_THREAD_TOL), (-J12_THREAD_TOL, J12_THREAD_TOL)):
            frame = oy + w + wj - rj           # the board frame's box Y, J12 on its wall
            g = lead + (wb - wj) + rj - rb     # that BNC's stand-off, to be shimmed
            if g < -1e-9:
                continue                       # not a corner: J12 seats first (check_j12_seats_first)
            back = frame + back_y + ob         # the feedthrough edge, PCBWay's outline tolerance
            worst["bnc"] = min(worst["bnc"], back - (BNC_THREAD + lt - g) - wf)
            worst["j12"] = min(worst["j12"], back - (J12_THREAD + jt) - wf)
            worst["gap"] = min(worst["gap"], inside_y + w + we - (frame + front_y + of))
    return {k: round(v, 3) for k, v in worst.items()}


def insertion_faults(room: dict) -> list[str]:
    out = [f"the board needs {-room[k]:.3f} mm more room behind it to insert {k.upper()}"
           for k in ("bnc", "j12") if room[k] < INSERT_MARGIN_MIN - 1e-9]
    if room["gap"] < PANEL_EDGE_GAP_MIN - 1e-9:
        out.append(f"the panel edge can touch the panel wall ({room['gap']:.3f}) before J12 seats")
    return out


def check_mounting_hole_by_the_bncs(b: Board) -> list[str]:
    """Review 1, M-6: BNC push-and-twist is carried by a screw in the same corner."""
    holes = [p for f in b.fps.values() if is_hole(f) for p in f.pads]
    j = max((f for f in b.fps.values() if is_bnc(f)), key=lambda f: f.x)
    d = min(math.hypot(h.x - j.x, h.y - j.y) for h in holes)
    return [f"nearest mounting hole {d:.1f} mm from {j.ref}"] if d > BNC_HOLE_MAX else []


def check_no_pad_overlaps_another_parts_pad(b: Board) -> list[str]:
    pads = [(p, bbox(p.poly)) for p in b.pads() if p.layers]
    out = []
    for (p, _), (q, _) in _pairs(pads, key=lambda t: t[1]):
        if p.ref != q.ref and p.layers & q.layers and poly_dist(p.poly, q.poly) == 0.0:
            out.append(f"{p.ref}.{p.num} touches {q.ref}.{q.num}")
    return out


def check_nothing_inside_another_parts_hole(b: Board) -> list[str]:
    out = []
    holes = [p for p in b.pads() if p.drill > 0]
    for h in holes:
        hole = circle(h.x, h.y, h.drill / 2)
        hb = bbox(hole)
        for f in b.fps.values():
            if f.ref == h.ref:
                continue
            if f.crtyd and bbox_gap(f.crtyd, hb) == 0.0 and not mated(f.ref, h.ref):
                out.append(f"{f.ref}'s courtyard over {h.ref} pad {h.num}'s {h.drill} mm hole")
                continue
            for p in f.pads:
                if bbox_gap(bbox(p.poly), hb) == 0.0 and poly_dist(p.poly, hole) == 0.0:
                    out.append(f"{p.ref}.{p.num} inside {h.ref} pad {h.num}'s hole")
    return out


def check_no_courtyards_overlap(b: Board) -> list[str]:
    fs = [f for f in b.fps.values() if f.crtyd]
    out = []
    for a, c in _pairs(fs, key=lambda f: f.crtyd):
        x = min(a.crtyd[2], c.crtyd[2]) - max(a.crtyd[0], c.crtyd[0])
        y = min(a.crtyd[3], c.crtyd[3]) - max(a.crtyd[1], c.crtyd[1])
        if x > 1e-3 and y > 1e-3 and not mated(a.ref, c.ref):
            out.append(f"{a.ref} and {c.ref} courtyards overlap")
    return out


def edge_dist(poly, outline) -> float:
    """Least distance from a polygon inside the outline to the outline's boundary; -1 if any of it
    is outside."""
    if not all(inside(v, outline) for v in poly) or any(inside(v, poly) for v in outline):
        return -1.0
    oe, pe = _edges(outline), _edges(poly)
    return min(min(_seg_dist(v, c, d) for v in poly for c, d in oe),
               min(_seg_dist(v, a, c) for v in outline for a, c in pe))


def check_board_edge(b: Board) -> list[str]:
    """Every pad's copper at least 0.3 mm inside the outline, notches included (PCBWay); every
    courtyard inside it, except J12 and the two BNCs, whose barrels go through the panel wall by
    design -- and only over the panel edge."""
    x0, y0, x1, y1 = b.edge
    out = []
    for p in b.pads():
        if not p.layers:
            continue
        if bbox_gap(bbox(p.poly), (x0 + 2, y0 + 2, x1 - 2, y1 - 2)) == 0.0 and \
                all(inside(v, b.outline) for v in p.poly) and \
                not any(x0 + 2 < v[0] < x1 - 2 and y0 + 2 < v[1] < y1 - 2 for v in b.outline):
            continue                                    # well inside: no edge near it
        if edge_dist(p.poly, b.outline) < PCBWAY_EDGE - 1e-6:
            out.append(f"{p.ref}.{p.num}: copper within {PCBWAY_EDGE} mm of the edge")
    for f in b.fps.values():
        if not f.crtyd:
            continue
        c = f.crtyd
        if (f.ref == "J12" or is_bnc(f)) and c[0] >= x0 - 1e-3 and c[2] <= x1 + 1e-3 \
                and c[1] >= y0 - 1e-3 and c[3] > y1:
            continue
        if edge_dist(rect(*c), b.outline) < -0.5:
            out.append(f"{f.ref}: courtyard off the board {c}")
    return out


def check_board_stops_behind_the_bnc_flanges(b: Board) -> list[str]:
    """Step 9n Part 2. The VBM511-1502's flange is centred on the axis, 4.4 mm above the board
    top, and 12.2 high, so it reaches 1.7 mm below the board's top surface. Wherever the flange
    is (its 15.1 width +0.2, from its rear face at worst 6.92 mm in front of the centre pin to the
    wall), there is no board -- the board edge there is at least BNC_EDGE_FROM_WALL_MIN from the
    wall -- and the board still carries all five of the part's holes."""
    out = []
    wall = wall_y()
    for f in b.fps.values():
        if not is_bnc(f):
            continue
        y_back = min(f.y + BNC_FLANGE_REAR_MIN, wall - BNC_EDGE_FROM_WALL_MIN)
        n = 40
        for i in range(n + 1):
            for k in range(n + 1):
                x = f.x - BNC_FLANGE_HALF + 2 * BNC_FLANGE_HALF * i / n
                y = y_back + (wall - y_back) * k / n
                if inside((x, y), b.outline):
                    out.append(f"{f.ref}: board under the flange at ({x:.2f}, {y:.2f})")
                    break
            else:
                continue
            break
    return out


def check_holes_on_the_posts(b: Board) -> list[str]:
    """Step 9n Part 2: three holes stand on the axes of the right-hand short wall's floor posts, so
    one screw can take board, standoff, plate and post. The posts come from the table."""
    ox, oy = ENC["board_origin"]
    posts = [(X - ox, Y - oy) for X, Y in ENC["posts_short"] if X > ENC["inside"][0] / 2]
    holes = [f for f in b.fps.values() if is_hole(f)]
    out = []
    for px, py in posts:
        if not any(math.hypot(h.x - px, h.y - py) < 0.01 for h in holes):
            out.append(f"no mounting hole on the post at ({px:.2f}, {py:.2f})")
    return out


def check_holes_float_to_the_seat(b: Board) -> list[str]:
    """Review 1, I-3: every mounting hole is a slot along the BNCs' axes (y) that lets an M3.5 move
    at least +-0.6 mm, so the board follows J4, J5 and J12 to their seats (8.42 +-0.4 for the BNC);
    and the screw's head, swept along the slot, lands on no part's courtyard."""
    out = []
    for f in b.fps.values():
        if not is_hole(f):
            continue
        for p in f.pads:
            x0, y0, x1, y1 = bbox(p.poly)
            if (y1 - y0) - SCREW_D < 2 * SLOT_FLOAT_MIN - 1e-6:
                out.append(f"{f.ref}: {y1 - y0:.2f} mm along y, an M3 floats "
                           f"+-{((y1 - y0) - SCREW_D) / 2:.2f}")
            if (x1 - x0) - SCREW_D > SLOT_X_LOOSE_MAX + 1e-6:
                out.append(f"{f.ref}: {x1 - x0:.2f} mm across, loose in x")
        sweep = (f.x - SCREW_HEAD_R, f.y - SCREW_HEAD_R - SLOT_FLOAT_MIN,
                 f.x + SCREW_HEAD_R, f.y + SCREW_HEAD_R + SLOT_FLOAT_MIN)
        for g in b.fps.values():
            if g is f or not g.crtyd or is_hole(g):
                continue
            if bbox_gap(g.crtyd, sweep) == 0.0:
                out.append(f"{f.ref}: the washer, along its slot, lands on {g.ref}")
    return out


def check_no_copper_under_the_screws(b: Board) -> list[str]:
    """Fix round 2, N-4: the washer under each board screw, swept +-0.6 along its slot, and the
    standoff's face under the hole touch the board's copper nowhere. The holes have no net: the
    screws, standoffs and plate are at the box's potential, which GND may meet only at the single
    point (spec Sec.7.2). So each hole has a rule area on every copper layer forbidding tracks,
    vias and pour over the swept washer and SCREW_KEEPOUT_MARGIN round it."""
    out = []
    r = SCREW_HEAD_R + SCREW_KEEPOUT_MARGIN - 0.05          # the polygon's chords sag 0.03
    for f in b.fps.values():
        if not is_hole(f):
            continue
        if any(p.net for p in f.pads):
            out.append(f"{f.ref} has a net")
        ring = [(f.x + r * math.cos(a * math.pi / 18), f.y + dy + r * math.sin(a * math.pi / 18))
                for a in range(36) for dy in (-SLOT_FLOAT_MIN, SLOT_FLOAT_MIN)]
        ok = [z for z in b.zones if set(COPPER) <= z.layers
              and all(z.keepout.get(k) == "not_allowed" for k in ("tracks", "vias", "copperpour"))
              and all(inside(q, z.pts) for q in ring)]
        if not ok:
            out.append(f"{f.ref}: no copper keep-out on every layer under its swept washer")
    return out


def check_board_clears_the_box_corners(b: Board) -> list[str]:
    """Review 1, I-4: the box's inside vertical corners are rounded (the table's corner_r; R3 on
    the drawing). Wherever the board reaches into a corner's square, it stays CORNER_CLEAR inside
    the radius. The faces at the board's height come from the table."""
    r = ENC["corner_r"]
    ox, oy = ENC["board_origin"]
    xs, ys = (-ox, right_wall_x()), (-oy, wall_y())
    out = []
    pts = []
    for (a, c) in _edges(b.outline):
        n = max(1, int(math.hypot(c[0] - a[0], c[1] - a[1]) / 0.1))
        pts += [(a[0] + (c[0] - a[0]) * i / n, a[1] + (c[1] - a[1]) * i / n) for i in range(n + 1)]
    for fx in xs:
        for fy in ys:
            cx = fx + r if fx == xs[0] else fx - r          # the radius' centre
            cy = fy + r if fy == ys[0] else fy - r
            for x, y in pts:
                beyond_x = x < cx if fx == xs[0] else x > cx
                beyond_y = y < cy if fy == ys[0] else y > cy
                if beyond_x and beyond_y and math.hypot(x - cx, y - cy) > r - CORNER_CLEAR + 1e-6:
                    out.append(f"the board at ({x:.2f}, {y:.2f}) reaches into the box's R{r:g} corner "
                               f"({math.hypot(x - cx, y - cy):.2f} mm from its centre)")
                    break
    return out


# --- R-L60: the isolation boundary under U6/U9 ---------------------------------------------
def _line_nets(b: Board, bnc: Fp) -> set[str]:
    """The nets a BNC's centre pin reaches through two-pin series parts (its ferrite, its
    resistor), stopping at the internal rails."""
    nets = {p.net for p in bnc.pads if p.num == "1"}
    grow = True
    while grow:
        grow = False
        for f in b.fps.values():
            fn = {p.net for p in f.pads}
            if len(f.pads) == 2 and f.ref[0] in "RF" and fn & nets and not fn <= nets \
                    and not fn & (INTERNAL_NETS | {"CHASSIS"}):
                nets |= fn
                grow = True
    return nets


def _bnc_pairs(b: Board):
    """(tie, BNC), found by net: the tie's pad 1 carries a loop's return; the BNC is the one
    whose line (centre pin, through its ferrite and resistor) meets that return at a clamp.
    NT1/J4 and NT2/J5 today."""
    bncs = [f for f in b.fps.values() if is_bnc(f)]
    out = []
    for loop in ("RWD_RTN", "WIT_RTN"):
        tie = next(f for f in b.fps.values() if f.lib.startswith("NetTie:")
                   and any(p.net == loop for p in f.pads))
        bridging = [{p.net for p in f.pads} for f in b.fps.values()
                    if re.match(r"(D|TVS)\d", f.ref) and any(p.net == loop for p in f.pads)]
        bnc = next(j for j in bncs if any(n & _line_nets(b, j) for n in bridging))
        out.append((tie, bnc))
    return out


def _chassis_path(b: Board, start: list[Pad], end: list[Pad]) -> float | None:
    """The shortest run of connected CHASSIS track from a `start` pad to an `end` pad, bends
    included (review 1, M-2); None if there is none. Two track ends meet if they coincide."""
    segs = [(a, c) for a, c, _w, _lay, net in b.segments if net == "CHASSIS"]
    best: dict[tuple[float, float], float] = {}
    todo = [(0.0, e) for s in segs for e in s if any(inside(e, p.poly) for p in start)]
    while todo:
        todo.sort()
        d, at = todo.pop(0)
        if best.get(at, math.inf) <= d:
            continue
        best[at] = d
        if any(inside(at, p.poly) for p in end):
            return d
        for a, c in segs:
            for here, there in ((a, c), (c, a)):
                if math.hypot(here[0] - at[0], here[1] - at[1]) < 1e-3:
                    todo.append((d + math.hypot(a[0] - c[0], a[1] - c[1]), there))
    return None


def check_tie_tracks(b: Board) -> list[str]:
    out = []
    for tie, bnc in _bnc_pairs(b):
        p2 = [p for p in tie.pads if p.net == "CHASSIS"]
        L = _chassis_path(b, p2, [p for p in bnc.pads if p.num == "2"])
        if L is None:
            out.append(f"{tie.ref}: no CHASSIS track to {bnc.ref}'s shell")
        elif L > TIE_TRACK_MAX:
            out.append(f"{tie.ref}->{bnc.ref} track {L:.2f} mm > {TIE_TRACK_MAX}")
        for z in b.zones:
            if z.net == "CHASSIS" and any(poly_dist(p.poly, z.pts) == 0.0 for p in p2):
                out.append(f"a CHASSIS zone touches {tie.ref} pad 2")
    return out


def check_clamp_anodes_at_the_tie(b: Board) -> list[str]:
    """Review 1, I-2. A strike returns TVS anode -> tie -> shell, so each clamp's anode stands
    beside its loop's tie pad. ES-002: short and wide; the width is the router's."""
    out = []
    for tie, bnc in _bnc_pairs(b):
        rtn = [p for p in tie.pads if p.net != "CHASSIS"]
        loop = rtn[0].net
        clamps = [f for f in b.fps.values() if re.match(r"(D|TVS)\d", f.ref)
                  and any(p.net == loop for p in f.pads)]
        if len(clamps) != 2:
            out.append(f"{loop}: {len(clamps)} clamps, want the TVS and the BAT54")
        for f in clamps:
            g = copper_gap([p for p in f.pads if p.net == loop], rtn)
            if g > ANODE_TO_TIE_MAX:
                out.append(f"{f.ref}'s anode is {g:.1f} mm from {tie.ref} (> {ANODE_TO_TIE_MAX})")
    return out


def check_bond_straddles_the_line(b: Board) -> list[str]:
    """Review 1, I-1. R13 and C22, the only GND-CHASSIS bond, stand across the isolation line with
    their GND pads on the logic side and their CHASSIS pads inside the CHASSIS island."""
    out = []
    bond = [f for f in b.fps.values() if {p.net for p in f.pads} == {"GND", "CHASSIS"}]
    if len(bond) != 2:
        out.append(f"GND-CHASSIS parts {[f.ref for f in bond]}, want two")
    for f in bond:
        for p in f.pads:
            x0, y0, x1, y1 = bbox(p.poly)
            if p.net == "GND" and y1 > CABLE_Y0:
                out.append(f"{f.ref}: GND pad on the cable side (y {p.y:.2f})")
            if p.net == "CHASSIS" and not (y0 > CABLE_Y0 and x0 > CABLE_X0):
                out.append(f"{f.ref}: CHASSIS pad outside the CHASSIS island ({p.x:.2f}, {p.y:.2f})")
    return out


def _couplers(b: Board):
    """The TLP291s, found as the 4-pad parts with one side on a BNC loop's return."""
    for f in b.fps.values():
        nets = {p.num: p.net for p in f.pads}
        if len(nets) == 4 and ({"RWD_RTN", "WIT_RTN"} & set(nets.values())):
            yield f


def gap_band(f: Fp) -> list[tuple[float, float]]:
    """The strip between pins 1-2 and pins 3-4, GAP_BAND_MIN wide, centred on the line midway
    between the two rows, as long as the package's pad span plus 1 mm each end."""
    a = [p for p in f.pads if p.num in ("1", "2")]
    c = [p for p in f.pads if p.num in ("3", "4")]
    ax, ay = sum(p.x for p in a) / 2, sum(p.y for p in a) / 2
    cx, cy = sum(p.x for p in c) / 2, sum(p.y for p in c) / 2
    mx, my = (ax + cx) / 2, (ay + cy) / 2
    ux, uy = cx - ax, cy - ay                     # across the barrier
    L = math.hypot(ux, uy)
    ux, uy = ux / L, uy / L
    vx, vy = -uy, ux                              # along it
    span = max(abs((p.x - mx) * vx + (p.y - my) * vy) for p in a + c)
    half_len = span + 1.0 + max(max(bbox(p.poly)[2] - bbox(p.poly)[0],
                                     bbox(p.poly)[3] - bbox(p.poly)[1]) for p in a) / 2
    h = GAP_BAND_MIN / 2
    return [(mx + ux * s + vx * t, my + uy * s + vy * t)
            for s, t in ((-h, -half_len), (h, -half_len), (h, half_len), (-h, half_len))]


def _keepout_covers(b: Board, region, layers, *, what=("tracks", "vias")) -> list[str]:
    out = []
    for lay in layers:
        if not any(lay in z.layers and z.keepout and all(z.keepout.get(k) == "not_allowed"
                                                          for k in what)
                   and all(inside(v, z.pts) or any(_seg_dist(v, *e) < 1e-6
                                                   for e in _edges(z.pts)) for v in region)
                   for z in b.zones):
            out.append(f"no rule area forbidding {'/'.join(what)} covers it on {lay}")
    return out


def check_coupler_gap(b: Board) -> list[str]:
    out = []
    for f in _couplers(b):
        band = gap_band(f)
        for owner, net, poly in copper_items(b):
            if owner.split(".")[0] == f.ref:
                continue
            if bbox_gap(bbox(poly), bbox(band)) == 0.0 and poly_dist(poly, band) == 0.0:
                out.append(f"{f.ref} gap band: {owner} ({net}) inside it")
        out += [f"{f.ref} gap band: {m}" for m in _keepout_covers(b, band, COPPER,
                                                                  what=("tracks", "vias", "copperpour"))]
    return out


def _protection(b: Board):
    """(connector, protection part) pairs, found by net: every diode or TVS with a pad on the
    net each connector's line is clamped on. J4: RWD_IN_PROT; J5: WITNESS_DRV; J8: the
    sensor rail +5V_ABD; J12: the status link's two isolated lines; J13: the two
    panel-button leads; J6: the encoder's three channels (Step 9n fix round 1, review I-2)."""
    # Step 9o: J4, J5 and J12 are retired; the fiber links have no copper to clamp.
    clamp_nets = {"J8": {"+5V_ABD"},
                  "J13": {"PRIME_PNL", "PURGE_PNL"},
                  "J6": set(ENCODER_LEADS)}
    for j, nets in clamp_nets.items():
        for f in b.fps.values():
            if re.match(r"(D|TVS)\d", f.ref) and not f.lib.startswith("LED_") \
                    and any(p.net in nets for p in f.pads):
                yield j, f


def _clamp_distance(b: Board, j: str, f: Fp) -> float:
    """From a clamp to its connector, worst of the nets it clamps, pad to the same net's pad, or
    to the nearest electrical pad where a ferrite or resistor comes between (the BNC loops). A
    connector's unplated peg holes are not pads (re-review 1, N-2)."""
    pins = [p for p in b.fps[j].pads if p.num and p.net]
    shared = {p.net for p in f.pads if p.net} & {p.net for p in pins} - {"GND", "GND_ISO", "CHASSIS"}
    if not shared:
        return copper_gap([p for p in f.pads if p.net], pins)
    return max(copper_gap([p for p in f.pads if p.net == n], [p for p in pins if p.net == n])
               for n in shared)


def check_clamps_at_connectors(b: Board) -> list[str]:
    out = []
    seen = set()
    for j, f in _protection(b):
        seen.add(f.ref)
        d = _clamp_distance(b, j, f)
        if d > CLAMP_MAX:
            out.append(f"{f.ref} is {d:.1f} mm from {j} (> {CLAMP_MAX})")
    # A lead meets its clamp before its 470R (re-review 1, N-2).
    for net in ("PRIME_PNL", "PURGE_PNL"):
        pin = [p for p in b.fps["J13"].pads if p.net == net]
        gap = {f.ref[0]: copper_gap([p for p in f.pads if p.net == net], pin)
               for f in b.fps.values() if f.ref != "J13" and any(p.net == net for p in f.pads)}
        if set(gap) != {"D", "R"} or gap["D"] > gap["R"]:
            out.append(f"{net}: clamp {gap.get('D', math.inf):.1f} mm from J13, resistor "
                       f"{gap.get('R', math.inf):.1f} mm")
    # ...and an encoder lead meets its clamp before its series 1k (fix round 1, review I-2).
    for net, rc in ENCODER_LEADS.items():
        pin = [p for p in b.fps["J6"].pads if p.net == net]
        clamp = [copper_gap([p for p in f.pads if p.net == net], pin) for f in b.fps.values()
                 if re.match(r"D\d", f.ref) and any(p.net == net for p in f.pads)]
        series = [copper_gap([p for p in f.pads if p.net == net], pin) for f in b.fps.values()
                  if f.ref.startswith("R") and {p.net for p in f.pads} == {net, rc}]
        if not clamp or not series or min(clamp) > min(series):
            out.append(f"{net}: clamp {min(clamp, default=math.inf):.1f} mm from J6, series "
                       f"resistor {min(series, default=math.inf):.1f} mm")
    for need in ("+5V_ABD", "PRIME_PNL", *ENCODER_LEADS):
        if not any(p.net == need for r in seen for p in b.fps[r].pads):
            out.append(f"no clamp found on {need}")
    return out


def check_no_gnd_via_near_bnc(b: Board) -> list[str]:
    out = []
    for f in b.fps.values():
        if not is_bnc(f):
            continue
        for (x, y), size, net in b.vias:
            if net == "GND" and math.hypot(x - f.x, y - f.y) < GND_VIA_KEEPOUT:
                out.append(f"GND via at ({x}, {y}) within {GND_VIA_KEEPOUT} mm of {f.ref}")
    return out


def cable_side(b: Board):
    """The region between the U6/U9 gap and the panel holding both BNC loops: the bounding box
    of every pad on a cable-side net (the loops' returns, CHASSIS at the BNCs and the ties, and
    every net that reaches a BNC centre pin through its ferrite and resistor)."""
    loop_nets = set()
    for f in b.fps.values():
        if is_bnc(f):
            loop_nets |= {p.net for p in f.pads}
    grow = True
    while grow:                     # follow two-pin series parts (FB, R) out from each BNC
        grow = False
        for f in b.fps.values():
            nets = {p.net for p in f.pads}
            if len(f.pads) == 2 and f.ref[0] in "RF" and nets & loop_nets and \
                    not nets <= loop_nets and not nets & INTERNAL_NETS:
                loop_nets |= nets
                grow = True
    loop_nets |= {"RWD_RTN", "WIT_RTN"}
    loop_nets.discard("CHASSIS")
    pts = [(p.x, p.y) for p in b.pads() if p.net in loop_nets]
    return bbox(pts), loop_nets


def cable_region(b: Board):
    """From the U6/U9 gap's centre line to the panel, and from the CHASSIS island's left side to
    the board's right edge (floorplan Sec.3)."""
    return (CABLE_X0, CABLE_Y0, b.edge[2], b.edge[3])


def check_nothing_internal_on_cable_side(b: Board) -> list[str]:
    """R-L60 and BE-003 (review 1, I-4): every pad, track, via and zone on every layer, not only
    pads. The region holds CHASSIS and the two loops' own nets, and nothing else. A rule area marks
    it and juicer.kicad_dru forbids the rest there, so DRC says so while the board is routed."""
    region = cable_region(b)
    _, loop_nets = cable_side(b)
    allowed = loop_nets | {"CHASSIS"}
    out = []
    for owner, net, poly in copper_items(b):
        if net in allowed or not net or net.startswith("unconnected-"):
            continue
        if bbox_gap(bbox(poly), region) == 0.0 and poly_dist(poly, rect(*region)) == 0.0:
            out.append(f"{owner} ({net}) on the cable side")
    area = [z for z in b.zones if z.name == "cable side"]
    if len(area) != 1 or bbox(area[0].pts) != region or not set(COPPER) <= area[0].layers:
        out.append("no 'cable side' rule area over the region on every layer")
    return out


# --- ISO-KO: the status link's isolator ----------------------------------------------------
def _isolator(b: Board) -> Fp:
    return next(f for f in b.fps.values()
                if {p.net for p in f.pads} & ISO_NETS and len(f.pads) == 16)


def _rows(f: Fp):
    """An SOIC-16 isolator's two sides by pin number: 1-8 side 1, 9-16 side 2 (ISO7710 DW,
    SLLSER9E pin table)."""
    return ([p for p in f.pads if int(p.num) <= 8], [p for p in f.pads if int(p.num) >= 9])


def between_rows(f: Fp):
    s1, s2 = _rows(f)
    s = bbox([v for p in s1 for v in p.poly])
    i = bbox([v for p in s2 for v in p.poly])
    # the rows face each other in y (rotations 90/270) or x (0/180)
    if i[1] >= s[3] or s[1] >= i[3]:
        y0, y1 = (s[3], i[1]) if i[1] >= s[3] else (i[3], s[1])
        return rect(max(i[0], s[0]), y0, min(i[2], s[2]), y1)
    x0, x1 = (s[2], i[0]) if i[0] >= s[2] else (i[2], s[0])
    return rect(x0, max(i[1], s[1]), x1, min(i[3], s[3]))


def check_isolator_rows(b: Board) -> list[str]:
    f = _isolator(b)
    band = between_rows(f)
    out = []
    for owner, net, poly in copper_items(b):
        if owner.split(".")[0] == f.ref:
            continue
        if bbox_gap(bbox(poly), bbox(band)) == 0.0 and poly_dist(poly, band) == 0.0:
            out.append(f"{owner} ({net}) between {f.ref}'s pin rows")
    out += _keepout_covers(b, band, COPPER, what=("tracks", "vias", "copperpour"))
    return out


def island(b: Board) -> set[tuple[str, str]]:
    """The GND_ISO island's pads: every pad on an isolated net, the isolator's side-2 pads,
    and the unconnected pads of every other part that has an isolated pad (D11's NC pins are
    island copper)."""
    iso_f = _isolator(b)
    parts = {p.ref for p in b.pads() if p.net in ISO_NETS} - {iso_f.ref}
    out = {(p.ref, p.num) for p in b.pads() if p.net in ISO_NETS}
    out |= {(p.ref, p.num) for p in _rows(iso_f)[1]}
    out |= {(p.ref, p.num) for p in b.pads() if p.ref in parts and p.net.startswith("unconnected")}
    return out


def check_island_clearance(b: Board) -> list[str]:
    """Island copper at least ISO_CLEAR from every other copper item but CHASSIS (J12's
    shell and the wall it bonds to are the far side's screen, not side 1). The isolator's own
    side 1 to side 2 is the package's creepage, not the board's, and is skipped."""
    iso_f = _isolator(b)
    isl = island(b)

    def owner_key(o):
        return tuple(o.split(".", 1)) if "." in o and not o.startswith(("track", "via", "zone")) else None

    items = list(copper_items(b))
    iso = [(o, n, p) for o, n, p in items if n in ISO_NETS or owner_key(o) in isl]
    out = []
    for o, n, poly in items:
        if n in ISO_NETS or n == "CHASSIS" or owner_key(o) in isl:
            continue
        pb = bbox(poly)
        for io, inet, ipoly in iso:
            if io.split(".")[0] == iso_f.ref and o.split(".")[0] == iso_f.ref:
                continue
            if bbox_gap(pb, bbox(ipoly)) >= ISO_CLEAR:
                continue
            d = poly_dist(poly, ipoly)
            if d < ISO_CLEAR - 1e-6:
                out.append(f"{o} ({n}) {d:.2f} mm from {io} ({inet})")
    return out


def check_inner_planes_cut_back(b: Board) -> list[str]:
    """Every point of In1/In2 within ISO_CLEAR of the island's copper is in a rule area that
    forbids pour there: the GND planes stop 8 mm short of GND_ISO. Sampled on a 1 mm grid,
    0.1 mm inside the 8 mm line."""
    iso = [p for p in b.pads() if p.net in ISO_NETS]
    x0, y0, x1, y1 = bbox([v for p in iso for v in p.poly])
    out = []
    for lay in ("In1.Cu", "In2.Cu"):
        areas = [z.pts for z in b.zones if lay in z.layers and z.keepout.get("copperpour") ==
                 "not_allowed"]
        bad = 0
        y = y0 - ISO_CLEAR
        while y <= min(y1 + ISO_CLEAR, b.edge[3]):
            x = x0 - ISO_CLEAR
            while x <= x1 + ISO_CLEAR:
                near = any(poly_dist([(x, y)], p.poly) < ISO_CLEAR - 0.1 for p in iso
                           if bbox_gap(bbox(p.poly), (x, y, x, y)) < ISO_CLEAR)
                if near and not any(inside((x, y), a) for a in areas):
                    bad += 1
                x += 1.0
            y += 1.0
        if bad:
            out.append(f"{lay}: {bad} grid points within {ISO_CLEAR} mm of GND_ISO not cut back")
    return out


# --- The motor corner ------------------------------------------------------------------------
def _phase_logic(b: Board) -> set[str]:
    """The drive sheet's logic: the ICs that are neither drivers nor power devices, and their
    own passives. They sit on the GND side next to the corner, not in it. Found as the drive
    sheet's 14/16-pin logic packages and every two-pin drive part whose nets include one of
    their signal pins."""
    logic = {f.ref for f in b.fps.values() if f.sheet == "drive" and
             re.match(r"Package_SO:(SOIC|SSOP)-1[46]", f.lib)}
    sig = {p.net for r in logic for p in b.fps[r].pads} - INTERNAL_NETS
    corner = {p.net for f in b.fps.values() if f.sheet == "drive" and f.ref not in logic
              and len(f.pads) > 2 for p in f.pads}
    own = set()
    for f in b.fps.values():
        nets = {p.net for p in f.pads}
        if f.sheet == "drive" and len(f.pads) == 2 and nets & sig and not (nets & corner - INTERNAL_NETS):
            own.add(f.ref)
        # a logic IC's bypass capacitor belongs beside it, on its side of the moat
        if f.sheet == "drive" and f.ref.startswith("C") and nets == {"+5V", "GND"}:
            near = min((u for u in b.fps.values() if u.sheet == "drive" and u.ref.startswith("U")),
                       key=lambda u: bbox_gap(f.crtyd, u.crtyd))
            if near.ref in logic:
                own.add(f.ref)
    return logic | own


def check_motor_corner(b: Board) -> list[str]:
    x0, y0, x1, y1 = MOTOR_CORNER
    logic = _phase_logic(b)
    out = []
    for f in b.fps.values():
        if not f.crtyd or not f.sheet:
            continue
        c = f.crtyd
        within = c[0] >= x0 - 1e-3 and c[1] >= y0 - 1e-3 and c[2] <= x1 + 1e-3 and c[3] <= y1 + 1e-3
        touches = bbox_gap(c, MOTOR_CORNER) == 0.0 and not (c[0] >= x1 or c[1] >= y1)
        if f.sheet == "drive" and f.ref not in logic and not within:
            out.append(f"{f.ref} (drive) outside the motor corner")
        if (f.sheet != "drive" or f.ref in logic) and touches:
            out.append(f"{f.ref} ({f.sheet}) inside the motor corner")
    return out


def _moat_openings(b: Board, lay: str) -> list[tuple[float, float]]:
    """Walk the corner's boundary (its right side top to bottom, then its bottom right to left)
    in 0.25 mm steps, 0.75 mm outside the corner (the moat's centre line), and return the runs
    not covered by a no-pour rule area on `lay`, as (start, end) path lengths."""
    x0, y0, x1, y1 = MOTOR_CORNER
    areas = [z.pts for z in b.zones if lay in z.layers and z.keepout.get("copperpour") ==
             "not_allowed"]
    path = []
    s = 0.0
    y = y0 + 0.1
    while y <= y1 + 0.75:
        path.append((s, (x1 + 0.75, y)))
        y += 0.25
        s += 0.25
    x = x1 + 0.75
    while x >= x0 + 0.1:
        path.append((s, (x, y1 + 0.75)))
        x -= 0.25
        s += 0.25
    runs, start = [], None
    for s, pt in path:
        covered = any(inside(pt, a) for a in areas)
        if not covered and start is None:
            start = s
        if covered and start is not None:
            runs.append((start, s))
            start = None
    if start is not None:
        runs.append((start, path[-1][0]))
    return runs


def check_moat(b: Board) -> list[str]:
    """One opening per layer, at the top edge, on every layer (F.Cu too: review 1, I-5). And no
    F.Cu pour drawn across the moat: F.Cu's pours are local to one side (floorplan Sec.3), so
    one that spans it is a mistake even where the rule areas would cut it."""
    out = []
    for z in b.zones:
        if z.net and "F.Cu" in z.layers:
            x0, y0, x1, y1 = MOTOR_CORNER
            probe = [(x, y) for x in range(2, 186, 4) for y in range(2, 140, 4) if inside((x, y), z.pts)]
            if len({x < x1 and y < y1 for x, y in probe}) == 2:
                out.append(f"F.Cu: a {z.net} pour spans the motor corner's moat")
    for lay in COPPER:
        runs = _moat_openings(b, lay)
        if len(runs) != 1:
            out.append(f"{lay}: {len(runs)} openings in the moat, want exactly one")
            continue
        a, c = runs[0]
        if c - a > MOAT_OPENING_MAX or a > 0.5:
            out.append(f"{lay}: opening {a:.1f}..{c:.1f} mm along the moat; want one <= "
                       f"{MOAT_OPENING_MAX} mm at the board's top edge")
    return out


# --- R-L59: timers away from heat ------------------------------------------------------------
def _hot(b: Board) -> list[Fp]:
    """The heatsinks and the pass devices on them (the TO-220s whose drain is a heatsink's
    neighbour): found by library."""
    hs = [f for f in b.fps.values() if f.lib.startswith("Heatsink:")]
    q = [f for f in b.fps.values() if f.lib.startswith("Package_TO_SOT_THT:TO-220")
         and any(bbox_gap(f.crtyd, h.crtyd) < 6.0 for h in hs)]
    return hs + q


def _regulators(b: Board) -> list[Fp]:
    """The linear regulators (TPS7A4501 in DDPAK): they burn VBAT less their output, and no
    source gives the figure, so they count as heat sources."""
    return [f for f in b.fps.values() if f.ref.startswith("U") and "TO-263" in f.lib]


def _timing(b: Board) -> list[Fp]:
    return [f for f in b.fps.values()
            if any(p.net in ("HOLD_RCB", "GUARD_PULSE_RCB") for p in f.pads)
            and len(f.pads) <= 3]


def check_timing_away_from_heat(b: Board) -> list[str]:
    out = []
    hot = _hot(b)
    assert len(hot) >= 4, [f.ref for f in hot]
    regs = _regulators(b)
    assert len(regs) == 3, [f.ref for f in regs]
    for t in _timing(b):
        for h in hot:
            d = bbox_gap(t.crtyd, h.crtyd)
            if d < TIMING_FROM_HEAT:
                out.append(f"{t.ref} is {d:.1f} mm from {h.ref} (< {TIMING_FROM_HEAT})")
        for u in regs:
            d = bbox_gap(t.crtyd, u.crtyd)
            if d < TIMING_FROM_LDO:
                out.append(f"{t.ref} is {d:.1f} mm from {u.ref} (< {TIMING_FROM_LDO})")
    return out


# --- Every IC has its own bypass capacitor ----------------------------------------------------
@lru_cache(maxsize=1)
def _power_pins() -> dict[str, list[str]]:
    """Each U's supply pins on +5V or +3V3, by the symbol's own pin type in the netlist (so a
    logic input strapped high does not count as a supply pin)."""
    out: dict[str, list[str]] = {}
    for net in kids(kid(sexpr(NETLIST.read_text()), "nets"), "net"):
        if kid(net, "name")[1] not in ("+5V", "+3V3"):
            continue
        for node in kids(net, "node"):
            ref, pin = kid(node, "ref")[1], kid(node, "pin")[1]
            if ref.startswith("U") and kid(node, "pintype")[1].startswith("power_in"):
                out.setdefault(ref, []).append(pin)
    return out


def _bypass_distances(b: Board) -> dict[str, dict[str, float]]:
    """{IC: {100 nF capacitor: distance from its supply pad to the IC's supply pin}}."""
    values = {kid(c, "ref")[1]: kid(c, "value")[1] for c in
              kids(kid(sexpr(NETLIST.read_text()), "components"), "comp")}
    caps = [f for f in b.fps.values() if f.ref.startswith("C") and values.get(f.ref) == "100nF"]
    out = {}
    for ref, pins in _power_pins().items():
        if ref not in b.fps:
            continue                     # a parked Step 9o part (on_board()): Part B's to bypass
        sup = [p for p in b.fps[ref].pads if p.num in pins]
        out[ref] = {c.ref: min(copper_gap([q], [p]) for q in c.pads for p in sup if q.net == p.net)
                    for c in caps
                    if {q.net for q in c.pads} == {sup[0].net, "GND"}}
    return out


def check_every_ic_has_its_own_bypass(b: Board) -> list[str]:
    """One capacitor per IC, none counted twice: a maximum matching over the pairs in reach."""
    dist = _bypass_distances(b)
    owner: dict[str, str] = {}

    def seat(u: str, seen: set[str]) -> bool:
        for c in sorted(dist[u], key=dist[u].get):
            if dist[u][c] <= BYPASS_MAX and c not in seen:
                seen.add(c)
                if c not in owner or seat(owner[c], seen):
                    owner[c] = u
                    return True
        return False

    return [f"{u}: no 100 nF of its own within {BYPASS_MAX} mm of its supply pin (nearest "
            f"{min(dist[u].values()):.1f} mm)" for u in sorted(dist) if not seat(u, set())]


# --- The battery path -------------------------------------------------------------------------
def _pack(b: Board, pack: str):
    """For PACK_A or PACK_B: the controller (its VIN pin on the pack net), its FET (drain on the
    pack net), the surge Schottky (a diode from the pack net to GND), the gate resistor."""
    ctrl = next(f for f in b.fps.values() if f.ref.startswith("U")
                and any(p.net == pack and p.num == "7" for p in f.pads))
    fet = next(f for f in b.fps.values() if f.ref.startswith("Q")
               and any(p.net == pack for p in f.pads) and any(p.net == "VCELL" for p in f.pads))
    schottky = next(f for f in b.fps.values() if f.ref.startswith("D")
                    and {p.net for p in f.pads} == {pack, "GND"})
    gate_r = next(f for f in b.fps.values() if f.ref.startswith("R")
                  and any(p.net == f"{pack}_GATE" for p in f.pads))
    return ctrl, fet, schottky, gate_r


def check_pack_nodes(b: Board) -> list[str]:
    out = []
    for pack in ("PACK_A", "PACK_B"):
        ctrl, fet, d, r = _pack(b, pack)
        dk = [p for p in d.pads if p.net == pack]
        vin = b.pad(ctrl.ref, "7")
        drain = [p for p in fet.pads if p.net == pack]
        for what, pads, most in ((f"{ctrl.ref} VIN pin", vin, PACK_VIN_MAX),
                                 (f"{fet.ref} drain", drain, PACK_DRAIN_MAX)):
            g = copper_gap(dk, pads)
            if g > most:
                out.append(f"{d.ref} is {g:.1f} mm from {what} (> {most})")
        g = copper_gap([p for p in r.pads if p.net == f"{pack}_GATE"], b.pad(ctrl.ref, "8"))
        if g > GATE_R_MAX:
            out.append(f"{r.ref} is {g:.1f} mm from {ctrl.ref}'s GATE pin (> {GATE_R_MAX})")
    return out


def check_kelvin_placement(b: Board) -> list[str]:
    """Placement's share of the Kelvin rule: VIN (pin 7) next to its own FET's drain pad and
    SENSE (pin 6) next to its own FET's source pads, so the two separate traces can be short.
    That they are separate, and carry no load current, is a routing rule (floorplan.md)."""
    out = []
    for pack in ("PACK_A", "PACK_B"):
        ctrl, fet, _, _ = _pack(b, pack)
        drain = [p for p in fet.pads if p.net == pack]
        source = [p for p in fet.pads if p.net == "VCELL"]
        for pin, pads, name in (("7", drain, "drain"), ("6", source, "source")):
            g = copper_gap(b.pad(ctrl.ref, pin), pads)
            if g > KELVIN_MAX:
                out.append(f"{ctrl.ref} pin {pin} is {g:.1f} mm from {fet.ref}'s {name}")
    return out


def check_surge_return_to_the_header(b: Board) -> list[str]:
    """Review 1, M-3: D2/D3 return a lead's surge to the pack header it came in on. Their anode's
    distance to that header's GND pin is recorded and held."""
    out = []
    for pack in ("PACK_A", "PACK_B"):
        g = _surge_return(b, pack)
        if g > SURGE_RETURN_MAX:
            out.append(f"{pack}: Schottky GND pad {g:.1f} mm from its header's GND pin")
    return out


def _surge_return(b: Board, pack: str) -> float:
    _, _, d, _ = _pack(b, pack)
    j = next(f for f in b.fps.values() if f.ref.startswith("J") and any(p.net == f"{pack}_IN" for p in f.pads))
    return copper_gap([p for p in d.pads if p.net == "GND"], [p for p in j.pads if p.net == "GND"])


# --- The clocks, and the two long runs the first draft had -------------------------------------
def tree(b: Board, net: str) -> float:
    """The least wire that can join a net's pads (minimum spanning tree, pad centre to centre).
    A routed net is at least the Steiner tree, which is never under 0.866 of this."""
    pts = [(p.x, p.y) for p in b.on_net(net)]
    assert len(pts) > 1, f"{net}: {len(pts)} pads"
    joined, rest, total = [pts[0]], pts[1:], 0.0
    while rest:
        d, i = min((math.hypot(q[0] - a[0], q[1] - a[1]), i) for i, q in enumerate(rest) for a in joined)
        total += d
        joined.append(rest.pop(i))
    return total


def check_step_clock(b: Board) -> list[str]:
    """Spec Sec.7.5 CK-002 (each step-clock net under 100 mm) and CK-003 (none within 10 mm of a
    BNC), as far as a placement decides them (review 1, I-3)."""
    out = []
    for net in STEP_NETS:
        L = tree(b, net)
        if L >= CK002_MAX:
            out.append(f"{net}: at least {L:.0f} mm between its pads (CK-002: < {CK002_MAX:.0f})")
    for net in (*STEP_NETS, *OSC_NETS):
        for p in b.on_net(net):
            for j in b.fps.values():
                if is_bnc(j) and bbox_gap(bbox(p.poly), j.crtyd) < CK003_MIN:
                    out.append(f"{p.ref}.{p.num} ({net}) within {CK003_MIN} mm of {j.ref} (CK-003)")
    return out


def check_crystal_at_its_oscillator(b: Board) -> list[str]:
    """Y1, its two load capacitors and its two resistors against U10's pins 10 and 11."""
    u = next(f for f in b.fps.values() if f.ref.startswith("U") and any(p.net == "OSC_IN" for p in f.pads))
    out = []
    for net in OSC_NETS[:2]:
        pin = [p for p in u.pads if p.net == net]
        for p in b.on_net(net):
            g = copper_gap([p], pin)
            if p.ref != u.ref and g > OSC_PART_MAX:
                out.append(f"{p.ref}.{p.num} ({net}) is {g:.1f} mm from {u.ref}.{pin[0].num}")
    for net in OSC_NETS:
        if tree(b, net) > OSC_NET_MAX:
            out.append(f"{net}: {tree(b, net):.1f} mm between its pads (> {OSC_NET_MAX})")
    return out


def check_long_runs(b: Board) -> list[str]:
    """Review 1, M-4 and M-5: the sensor rail's switch beside its regulator, and the sixteen
    preset lines short."""
    out = []
    if tree(b, "LDO3_IN") > LDO3_IN_MAX:
        out.append(f"LDO3_IN: {tree(b, 'LDO3_IN'):.0f} mm (> {LDO3_IN_MAX})")
    # Re-review 1. N-3: R59, into HOLD's trigger, stands at U34, not at the end of a 50 mm run of
    # STEP. N-4: the dose request leaves U6 with a 100k pull-up and no capacitor.
    if tree(b, "STEP") > STEP_PLACED_MAX:
        out.append(f"STEP: {tree(b, 'STEP'):.0f} mm (> {STEP_PLACED_MAX})")
    # Step 9o Part A: REWARD_IN_RAW's receiver and Schmitt are parked; Part B places them and this
    # rule applies again (R19 alone has nothing to run to).
    if len(b.on_net("REWARD_IN_RAW")) > 1 and tree(b, "REWARD_IN_RAW") > REWARD_RAW_MAX:
        out.append(f"REWARD_IN_RAW: {tree(b, 'REWARD_IN_RAW'):.0f} mm (> {REWARD_RAW_MAX})")
    for i in range(16):
        L = tree(b, f"DIP_BIT{i}")
        if L > DIP_NET_MAX:
            out.append(f"DIP_BIT{i}: {L:.0f} mm (> {DIP_NET_MAX})")
    return out


def check_regulator_output_capacitors(b: Board) -> list[str]:
    """TI SLVS720F Sec.11.1 item 4: the output capacitor as close as possible to OUT. C7, C12 and C17 are what keep U1-U3
    stable (design-review BL-35)."""
    out = []
    for c, u in LDO_CAPS.items():
        if _cap_to_out(b, c, u) > LDO_CAP_MAX:
            out.append(f"{c} is {_cap_to_out(b, c, u):.1f} mm from {u}'s OUT pin (> {LDO_CAP_MAX})")
    return out


def _cap_to_out(b: Board, c: str, u: str) -> float:
    pin = b.pad(u, "4")
    return copper_gap([p for p in b.fps[c].pads if p.net == pin[0].net], pin)


# --- TP1/TP2 ----------------------------------------------------------------------------------
TALL_LIBS = ("Heatsink:", "Package_TO_SOT_THT:", "Connector", "Crystal:", "Fuse:", "wl-juicer:",
             "Button_Switch_THT:", "Capacitor_THT:")


def _test_points(b: Board):
    tp1 = next(f for f in b.fps.values() if f.lib.startswith("TestPoint:")
               and any(p.net == "TP_BENCH" for p in f.pads))
    tp2 = next(f for f in b.fps.values() if f.lib.startswith("TestPoint:")
               and any(p.net == "GND" for p in f.pads))
    return tp1, tp2


def check_test_points(b: Board) -> list[str]:
    tp1, tp2 = _test_points(b)
    out = []
    d = math.hypot(tp1.x - tp2.x, tp1.y - tp2.y)
    if d > TP_PAIR_MAX:
        out.append(f"{tp2.ref} is {d:.1f} mm from {tp1.ref} (> {TP_PAIR_MAX})")
    for tp in (tp1, tp2):
        for f in b.fps.values():
            if f.ref in (tp1.ref, tp2.ref) or not f.crtyd or not f.lib.startswith(TALL_LIBS):
                continue
            g = bbox_gap(f.crtyd, (tp.x, tp.y, tp.x, tp.y))
            if g < TP_TALL_CLEAR:
                out.append(f"{f.ref} ({f.lib.split(':')[0]}) {g:.1f} mm from {tp.ref}")
        for f in b.fps.values():
            if is_bnc(f):
                g = math.hypot(f.x - tp.x, f.y - tp.y)
                if g < TP_FROM_CABLE:
                    out.append(f"{tp.ref} is {g:.1f} mm from {f.ref}")
        for c in _couplers(b):
            for p in c.pads:
                if p.net in ("RWD_RTN", "WIT_RTN", "RWD_LED_A", "WITNESS_DRV"):
                    g = math.hypot(p.x - tp.x, p.y - tp.y)
                    if g < TP_FROM_CABLE:
                        out.append(f"{tp.ref} is {g:.1f} mm from {c.ref}'s cable side")
    r = next(f for f in b.fps.values() if f.ref.startswith("R")
             and {p.net for p in f.pads} == {"TP_BENCH", "TP_BENCH_MCU"})
    mcu = [p for p in b.on_net("TP_BENCH_MCU") if p.ref != r.ref]
    g = copper_gap([p for p in r.pads if p.net == "TP_BENCH_MCU"], mcu)
    if g > R116_MAX:
        out.append(f"{r.ref} is {g:.1f} mm from the MCU's pad (> {R116_MAX})")
    return out


# --- Step 9n Part 2: the encoder's input chain, the select headers' parking sites, N-10 ------
def _encoder_chain(b: Board) -> dict[str, float]:
    """{part: copper gap}: each encoder clamp to J6's pin on its net, and each series 1k and 27 pF
    to the Schmitt input pad on its filter node (found by net: the gate input on ENCODER_x_RC)."""
    m = {}
    for net, rc in ENCODER_LEADS.items():
        pin = [p for p in b.fps["J6"].pads if p.net == net]
        for f in b.fps.values():
            if re.match(r"D\d", f.ref) and any(p.net == net for p in f.pads):
                m[f"{f.ref} ({net})->J6"] = copper_gap([p for p in f.pads if p.net == net], pin)
        gate = [p for f in b.fps.values() if f.ref.startswith("U") for p in f.pads if p.net == rc]
        for f in b.fps.values():
            if f.ref[0] in "RC" and len(f.pads) == 2 and any(p.net == rc for p in f.pads):
                m[f"{f.ref} ({rc})->{gate[0].ref}.{gate[0].num}"] = copper_gap(
                    [p for p in f.pads if p.net == rc], gate)
    return m


def check_encoder_chain(b: Board) -> list[str]:
    """Each encoder lead's clamp within ENC_CLAMP_MAX of J6's pin, and each lead's 1k and 27 pF
    within ENC_RC_MAX of the CD74HC14 input they feed (Part 2 addendum)."""
    out = []
    for k, d in _encoder_chain(b).items():
        lim = ENC_CLAMP_MAX if k.startswith("D") else ENC_RC_MAX
        if d > lim:
            out.append(f"{k}: {d:.2f} mm (> {lim})")
    if sum(k.startswith("D") for k in _encoder_chain(b)) < 3:
        out.append("an encoder lead has no clamp")
    return out


def _site(f: Fp) -> list[tuple[float, float]]:
    """A 1x3 select header's parking site: beyond pin 1, in line, where a shunt parked on pin 1
    alone hangs (2.54 pitch; its far end 3.81 mm past pin 1's centre, +0.25), 1.5 mm each side."""
    p1, p2 = (next(p for p in f.pads if p.num == n) for n in ("1", "2"))
    ux, uy = (p1.x - p2.x) / 2.54, (p1.y - p2.y) / 2.54
    a = (p1.x + ux * 1.27, p1.y + uy * 1.27)
    c = (p1.x + ux * SHUNT_REACH, p1.y + uy * SHUNT_REACH)
    hx, hy = abs(uy) * 1.5, abs(ux) * 1.5
    return rect(min(a[0], c[0]) - hx, min(a[1], c[1]) - hy, max(a[0], c[0]) + hx, max(a[1], c[1]) + hy)


def check_shunt_parking_sites(b: Board) -> list[str]:
    """Part 1 re-review N2: J201's and J202's shunts park on pin 1 alone (the bypass), so the spot
    beyond pin 1 is clear of every other part's courtyard and copper, and on the board."""
    out = []
    for j in ("J201", "J202"):
        s = _site(b.fps[j])
        if edge_dist(s, b.outline) < 0:
            out.append(f"{j}: parking site off the board")
        for f in b.fps.values():
            if f.ref != j and f.crtyd and bbox_gap(f.crtyd, bbox(s)) == 0.0 and \
                    poly_dist(rect(*f.crtyd), s) == 0.0:
                out.append(f"{j}: {f.ref} on the parking site")
    return out


def check_lead_filters_at_their_schmitt(b: Board) -> list[str]:
    """N-10: C104 and C105, the PRIME/PURGE lead filters, stand at U30's pins 3 and 5."""
    out = []
    for net in ("PRIME_RAW", "PURGE_RAW"):
        gate = [p for p in b.pads() if p.ref.startswith("U") and p.net == net]
        caps = [f for f in b.fps.values() if f.ref.startswith("C") and any(p.net == net for p in f.pads)]
        if not caps:
            out.append(f"{net}: no filter capacitor")
        for f in caps:
            d = copper_gap([p for p in f.pads if p.net == net], gate)
            if d > LEAD_FILTER_MAX:
                out.append(f"{f.ref}: {d:.2f} mm from {gate[0].ref}.{gate[0].num} (> {LEAD_FILTER_MAX})")
    return out


# --- BL-25 ------------------------------------------------------------------------------------
def check_motor_and_sensor_headers_apart(b: Board) -> list[str]:
    motor = next(f for f in b.fps.values() if any(p.net == "PHASE_A_1" for p in f.pads)
                 and f.ref.startswith("J"))
    sensor = next(f for f in b.fps.values() if any(p.net == "ABD_IN" for p in f.pads)
                  and f.ref.startswith("J"))
    out = []
    g = bbox_gap(motor.crtyd, sensor.crtyd)
    if g < BL25_GAP:
        out.append(f"{motor.ref} and {sensor.ref} are {g:.1f} mm apart (< {BL25_GAP})")
    for f, word in ((motor, "MOTOR"), (sensor, "ABD05")):
        if not any(word in t and f.ref in t for t in b.texts):
            out.append(f"no silkscreen label '{word} {f.ref}'")
        for t, box in b.silk:
            if word in t and f.ref in t:
                out += [f"label '{t}' runs under {o.ref}" for o in b.fps.values()
                        if o.crtyd and bbox_gap(box, o.crtyd) <= 0]
    return out


# =============================================================================================
# The tests: every check on the real board, then on a board broken for that check.
# =============================================================================================
CHECKS = [
    check_outline_and_stackup,
    check_courtyard_encloses_pads,
    check_no_pad_overlaps_another_parts_pad,
    check_nothing_inside_another_parts_hole,
    check_no_courtyards_overlap,
    check_pass_devices_sit_on_their_heatsinks,
    check_board_edge,
    check_clamps_at_connectors,
    check_motor_corner,
    check_moat,
    check_timing_away_from_heat,
    check_every_ic_has_its_own_bypass,
    check_pack_nodes,
    check_kelvin_placement,
    check_surge_return_to_the_header,
    check_step_clock,
    check_crystal_at_its_oscillator,
    check_long_runs,
    check_regulator_output_capacitors,
    check_test_points,
    check_motor_and_sensor_headers_apart,
    check_encoder_chain,
    check_shunt_parking_sites,
    check_lead_filters_at_their_schmitt,
    check_holes_on_the_posts,
    check_holes_float_to_the_seat,
    check_board_clears_the_box_corners,
    check_no_copper_under_the_screws,
]


# STEP 9o PART A: the checks whose subject is gone, each with its reason and what Part B does in its
# place. Kept, not deleted: Part B may revive one for the ST bulkheads, and their negative controls
# stand beside them (RETIRED_BREAKERS).
RETIRED_CHECKS = {
    check_panel_connectors_seat_on_one_wall: "J4, J5 and J12 are retired. Part B: the three ST bulkhead "
        "parts' seat on the panel wall (their 3/8-32 thread through a <= 2.81 mm wall with the "
        "C&K 472706201 nut, no washer; AV02-3593EN's 5.1 mm rule), from enclosure.json.",
    check_j12_seats_first: "J12 is retired; nothing seats first. Part B: whether the ST parts seat on "
        "their nuts (no first-seat rule needed) or on the board.",
    check_mounting_hole_by_the_bncs: "the BNC mating force H5 took is gone. Part B: whether an ST "
        "coupling's push (light) needs a hole beside it.",
    check_tie_tracks: "NT1/NT2 and their tracks are retired with the BNC loops.",
    check_clamp_anodes_at_the_tie: "the BNC clamps and ties are retired.",
    check_bond_straddles_the_line: "the CHASSIS island and its line are gone; R13 and C22 stay (spec "
        "Sec.7.2) but CHASSIS on the board is now only their pads -- Part B must give it a conductor "
        "to the box (an open question to the owner: a bonded hole, or a lug).",
    check_coupler_gap: "U6 and U9 (TLP291) are retired; the fiber is the barrier.",
    check_no_gnd_via_near_bnc: "no BNC remains.",
    check_nothing_internal_on_cable_side: "no cable side remains: the links carry no copper.",
    check_isolator_rows: "U57 (ISO7710) is retired.",
    check_island_clearance: "the GND_ISO island is retired.",
    check_inner_planes_cut_back: "the GND_ISO island is retired.",
    check_board_stops_behind_the_bnc_flanges: "the BNC flanges are gone; the notches stay cut until Part "
        "B (Part A does not move the outline). Part B: fill them or reuse them for the ST bodies.",
}


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__[6:])
def test_real_board(board, check):
    assert check(on_board(board)) == []


def _pad_xy(b: Board, ref: str, num: str) -> tuple[float, float]:
    p = b.pad(ref, num)[0]
    return p.x, p.y


def _breakers():
    """(check, how to break the real board's text for it). Each mutation breaks one rule; the
    check must then report it."""
    def nt1_far(t):
        b = _real()
        tie, _ = _bnc_pairs(b)[0]
        return moved(t, tie.ref, tie.x - 20.0, tie.y)

    def gnd_via_in_gap(t):
        f = next(_couplers(_real()))
        cx, cy = bbox(gap_band(f))[0:2]
        x0, y0, x1, y1 = bbox(gap_band(f))
        return with_via(t, round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3), "GND")

    def tvs_far(t):
        b = _real()
        tvs = next(f for j, f in _protection(b) if j == "J4" and f.ref.startswith("TVS"))
        return moved(t, tvs.ref, tvs.x - 30.0, tvs.y - 40.0)

    def gnd_via_at_bnc(t):
        j = next(f for f in _real().fps.values() if is_bnc(f))
        return with_via(t, j.x - 6.0, j.y - 6.0, "GND")

    def gnd_part_on_cable_side(t):
        b = _real()
        (x0, y0, x1, y1), _ = cable_side(b)
        cap = next(f for f in b.fps.values() if f.lib.endswith("C_0603_1608Metric")
                   and any(p.net == "GND" for p in f.pads))
        return moved(t, cap.ref, round((x0 + x1) / 2, 3), round(y0 + 1.0, 3))

    def via_between_rows(t):
        x0, y0, x1, y1 = bbox(between_rows(_isolator(_real())))
        return with_via(t, round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3), "GND")

    def side1_part_by_island(t):
        b = _real()
        iso = [p for p in b.pads() if p.net in ISO_NETS and p.ref == "J12"][0]
        cap = next(f for f in b.fps.values() if f.lib.endswith("C_0603_1608Metric")
                   and any(p.net == "+3V3" for p in f.pads))
        return moved(t, cap.ref, round(iso.x + 5.5, 3), round(iso.y - 8.0, 3))

    def no_island_cut(t):
        return without_zone(t, "inner planes cut back")

    def logic_in_corner(t):
        b = _real()
        u = next(f for f in b.fps.values() if f.sheet == "sequencer" and f.ref.startswith("U"))
        return moved(t, u.ref, 40.0, 54.0)

    def moat_gone(t):
        return without_zone(t, "moat 1")

    def d7_by_heatsink(t):
        b = _real()
        d = next(f for f in _timing(b) if f.ref.startswith("D"))
        q = b.fps["Q19"] if "Q19" in b.fps else _hot(b)[-1]
        return moved(t, d.ref, round(q.x + 2.0, 3), round(q.y + 9.0, 3))

    def mcu_bypass_far(t):
        b = _real()
        d = _bypass_distances(b)["U56"]
        c = b.fps[min(d, key=d.get)]
        return moved(t, c.ref, c.x - 8.0, c.y)

    def d7_by_regulator(t):
        b = _real()
        d = next(f for f in _timing(b) if f.ref.startswith("D"))
        u = max(_regulators(b), key=lambda f: f.x)
        return moved(t, d.ref, round(u.x, 3), round(u.crtyd[3] + 3.0, 3))

    def label_under_parts(t):
        b = _real()
        u = min(_regulators(b), key=lambda f: f.x)
        new, n = re.subn(r'(\(gr_text "ABD05 J8[^"]*"\s+\(at )[-\d.]+ [-\d.]+',
                         lambda m: f"{m[1]}{u.x} {u.y}", t, count=1)
        assert n == 1
        return new

    def schottky_far(t):
        _, _, d, _ = _pack(_real(), "PACK_A")
        return moved(t, d.ref, d.x, d.y + 30.0)

    def controller_far(t):
        ctrl, _, _, _ = _pack(_real(), "PACK_B")
        return moved(t, ctrl.ref, ctrl.x + 1.0, ctrl.y + 25.0)

    def tp2_far(t):
        _, tp2 = _test_points(_real())
        return moved(t, tp2.ref, tp2.x + 30.0, tp2.y + 30.0)

    def j8_by_j7(t):
        b = _real()
        motor = next(f for f in b.fps.values() if any(p.net == "PHASE_A_1" for p in f.pads)
                     and f.ref.startswith("J"))
        sensor = next(f for f in b.fps.values() if any(p.net == "ABD_IN" for p in f.pads)
                      and f.ref.startswith("J"))
        return moved(t, sensor.ref, sensor.x + 4.0, motor.crtyd[3] + 6.0)

    def part_on_part(t):
        b = _real()
        x, y = _pad_xy(b, "U10", "1")
        return moved(t, "C81", x, y)

    def part_in_hole(t):
        b = _real()
        h = next(p for p in b.pads() if p.kind == "np_thru_hole")
        return moved(t, "R116", h.x, h.y)

    def courtyard_on_courtyard(t):
        b = _real()
        f = b.fps["U10"]
        return moved(t, "R116", f.crtyd[0] + 0.5, f.crtyd[1] + 0.5)

    def pad_out_of_courtyard(t):
        s, e = _fp_span(t, "U10")
        block = t[s:e]
        block = re.sub(r'(\(pad "1" smd [a-z]+\n\t\t\(at )(-?[\d.]+) ', r"\g<1>-9.9 ", block, count=1)
        return t[:s] + block + t[e:]

    def off_the_edge(t):
        return moved(t, "R116", 0.2, 70.0)

    def two_layers(t):
        old = '\t\t(4 "In1.Cu" power)\n'
        assert old in t
        return t.replace(old, "", 1)

    def no_tie_track(t):
        return without_segments(t, "CHASSIS")

    def gate_r_far(t):
        _, _, _, r = _pack(_real(), "PACK_A")
        return moved(t, r.ref, r.x, r.y + 12.0)

    def at_rot(ref, add):
        def turn(t):
            f = _real().fps[ref]
            return moved(t, ref, f.x, f.y, (f.rot + add) % 360)
        turn.__name__ = f"{ref}_turned_{add}"
        return turn

    def to(ref, x, y):
        def go(t):
            return moved(t, ref, x, y)
        go.__name__ = f"{ref}_to_{x}_{y}"
        return go

    def swapped(p, q):
        def go(t):
            a, c = _real().fps[p], _real().fps[q]
            return moved(moved(t, p, c.x, c.y, c.rot), q, a.x, a.y, a.rot)
        go.__name__ = f"{p}_{q}_swapped"
        return go

    def gnd_via(x, y):
        def go(t):
            return with_via(t, x, y, "GND")
        go.__name__ = f"gnd_via_{x}_{y}"
        return go

    def gnd_track_on_cable_side(t):
        seg = (f'\t(segment\n\t\t(start 126 100)\n\t\t(end 126 117)\n\t\t(width 0.3)\n'
               f'\t\t(layer "B.Cu")\n\t\t(net {_net_no(t, "+5V")})\n\t)\n')
        i = t.rindex(")")
        return t[:i] + seg + t[i:]

    def gnd_plane_under_cable_side(t):
        return with_zone(t, rect(130, 116, 185, 140), "GND", ("In1.Cu", "In2.Cu"))

    def fcu_pour_over_moat(t):
        return with_zone(t, rect(1, 1, 120, 62), "GND")

    def moat_open_on_fcu(t):
        new, n = re.subn(r'\(layers "F.Cu" ("In1.Cu" "In2.Cu" "B.Cu"\)(?:\n\t\t[^\n]*){1,2}\n\t\t\(name "motor-corner moat)',
                         r"(layers \1", t)
        assert n == 2, n
        return new

    def _outline_text(t):
        m = re.search(r'\t\(gr_poly\n\t\t\(pts [^\n]*\)\n(?:\t\t[^\n]*\n)*?\t\t\(layer "Edge.Cuts"\)', t)
        assert m, "no Edge.Cuts polygon"
        return m

    def no_notches(t):
        m = _outline_text(t)
        pts = f"(pts (xy 0 0) (xy {BOARD_W:g} 0) (xy {BOARD_W:g} {BOARD_H:g}) (xy 0 {BOARD_H:g}))"
        return t[:m.start()] + re.sub(r"\(pts [^\n]*\)", pts, m.group(0), count=1) + t[m.end():]

    def shallow_notches(t):              # the notch bottom 0.3 mm past the flange's worst rear face
        m = _outline_text(t)
        pin = wall_y() - ENC.get("j12_lead", 0.0) - BNC_SHOULDER
        bottom = f" {round(pin + BNC_FLANGE_REAR_MIN - 0.5, 3):g})"
        assert bottom in m.group(0)
        return t[:m.start()] + m.group(0).replace(bottom, f" {round(pin + BNC_FLANGE_REAR_MIN + 0.3, 3):g})") + t[m.end():]

    def square_corner(t):                # the board's corner square and grown to 0.5 mm off both walls
        m = _outline_text(t)
        pts = [q for q in _real().outline
               if not (q[0] > BOARD_W - ENC["corner_r"] + 1e-6 and q[1] > BOARD_H - ENC["corner_r"] + 1e-6)]
        i = next(k for k, q in enumerate(pts) if q == (BOARD_W, BOARD_H - ENC["corner_r"]))
        pts = pts[:i] + [(round(right_wall_x() - 0.5, 3), round(wall_y() - 0.5, 3))] + pts[i + 1:]
        new = "(pts " + " ".join(f"(xy {x:g} {y:g})" for x, y in pts) + ")"
        return t[:m.start()] + re.sub(r"\(pts [^\n]*\)", new, m.group(0), count=1) + t[m.end():]

    def round_holes(t):                  # H1-H6 back to plain 3.7 mm holes
        new, n = re.subn(r"\(size 3\.7 4\.9\)\n(\t+)\(drill oval 3\.7 4\.9\)",
                         r"(size 3.7 3.7)\n\1(drill 3.7)", t)
        assert n == 6, n
        return new

    def onto_parking_site(t):
        x0, y0, x1, y1 = bbox(_site(_real().fps["J201"]))
        return moved(t, "C201", round((x0 + x1) / 2, 3), round((y0 + y1) / 2, 3))

    def no_silk_label(t):
        return t.replace("MOTOR J7", "MOTOR", 1)

    return [
        (check_outline_and_stackup, two_layers),
        (check_courtyard_encloses_pads, pad_out_of_courtyard),
        (check_no_pad_overlaps_another_parts_pad, part_on_part),
        (check_nothing_inside_another_parts_hole, part_in_hole),
        (check_no_courtyards_overlap, courtyard_on_courtyard),
        (check_pass_devices_sit_on_their_heatsinks, swapped("Q12", "Q19")),
        (check_pass_devices_sit_on_their_heatsinks, to("Q12", 24.46, 18.3)),    # the first draft's
        (check_pass_devices_sit_on_their_heatsinks, at_rot("Q19", 180)),
        (check_no_courtyards_overlap, swapped("Q12", "Q19")),    # the exemption is for the pair only
        (check_nothing_inside_another_parts_hole, swapped("Q12", "Q19")),
        (check_panel_connectors_seat_on_one_wall, to("J4", 167.0, 127.0)),
        (check_panel_connectors_seat_on_one_wall, at_rot("J12", 180)),
        (check_panel_connectors_seat_on_one_wall, lambda t: moved(t, "J12", 74.0, round(wall_y() - ENC.get("j12_lead", 0.0) - M8_FLANGE, 3))),
        (check_j12_seats_first, lambda t: moved(t, "J12", 74.0, round(_real().fps["J12"].y - 0.1, 3))),   # a 1.1 lead
        (check_j12_seats_first, lambda t: moved(t, "J12", 74.0, round(_real().fps["J12"].y - 1.2, 3))),   # level with the BNCs
        (check_j12_seats_first, lambda t: moved(t, "J4", 157.0, round(_real().fps["J4"].y - 0.1, 3))),    # J4 0.1 further back: 2.5 to shim
        (check_mounting_hole_by_the_bncs, to("H5", 100.0, 70.0)),
        (check_clamp_anodes_at_the_tie, at_rot("TVS1", 180)),
        (check_clamp_anodes_at_the_tie, at_rot("NT1", 180)),
        (check_clamp_anodes_at_the_tie, to("D5", 133.0, 120.0)),
        (check_bond_straddles_the_line, at_rot("R13", 180)),
        (check_bond_straddles_the_line, at_rot("C22", 180)),
        (check_bond_straddles_the_line, to("R13", 114.5, 114.5)),
        (check_nothing_internal_on_cable_side, gnd_via(175.0, 120.0)),
        (check_nothing_internal_on_cable_side, gnd_via(147.0, 119.5)),
        (check_nothing_internal_on_cable_side, gnd_track_on_cable_side),
        (check_nothing_internal_on_cable_side, gnd_plane_under_cable_side),
        (check_nothing_internal_on_cable_side, lambda t: without_zone(t, "cable side")),
        (check_moat, fcu_pour_over_moat),
        (check_moat, moat_open_on_fcu),
        (check_kelvin_placement, at_rot("Q2", 180)),
        (check_pack_nodes, at_rot("Q2", 180)),
        (check_surge_return_to_the_header, at_rot("D2", 180)),
        (check_step_clock, to("U41", 40.0, 110.0)),
        (check_step_clock, to("U10", 12.0, 130.0)),
        (check_crystal_at_its_oscillator, to("Y1", 105.0, 120.0)),
        (check_crystal_at_its_oscillator, to("C33", 130.0, 80.0)),
        (check_long_runs, to("Q3", 123.9, 28.7)),
        (check_long_runs, to("R59", 168.025, 96.825)),              # fix round 1's places
        (check_long_runs, to("U7", 31.0, 108.5)),
        (check_regulator_output_capacitors, to("C17", 23.85, 74.2)),
        (check_long_runs, to("SW2", 20.0, 112.0)),
        (check_board_edge, off_the_edge),
        (check_board_edge, to("R116", 131.0, 139.6)),               # copper in J5's (retired) notch
        (check_board_stops_behind_the_bnc_flanges, no_notches),
        (check_board_stops_behind_the_bnc_flanges, shallow_notches),
        (check_encoder_chain, to("C204", 50.0, 90.0)),
        (check_encoder_chain, to("D202", 30.0, 76.0)),
        (check_shunt_parking_sites, onto_parking_site),
        (check_lead_filters_at_their_schmitt, to("C104", 60.0, 100.0)),
        (check_holes_on_the_posts, lambda t: moved(t, "H4", _real().fps["H4"].x, _real().fps["H4"].y + 1.0)),
        (check_holes_float_to_the_seat, round_holes),
        (check_holes_float_to_the_seat, to("D7", 164.975, 98.7)),      # into H6's swept head
        (check_board_clears_the_box_corners, square_corner),
        (check_no_copper_under_the_screws, lambda t: without_zone(t, "H3 washer")),
        (check_tie_tracks, nt1_far),
        (check_tie_tracks, no_tie_track),
        (check_coupler_gap, gnd_via_in_gap),
        (check_coupler_gap, lambda t: without_zone(t, "U9 isolation gap")),
        (check_clamps_at_connectors, to("D12", 110.0, 131.5)),      # fix round 1's side of J13
        (check_clamps_at_connectors, swapped("D12", "R117")),       # the resistor before the clamp
        (check_clamps_at_connectors, to("D202", 40.0, 100.0)),      # the encoder's Z clamp away
        (check_clamps_at_connectors, swapped("D201", "R209")),      # the encoder's 1k first
        (check_no_gnd_via_near_bnc, gnd_via_at_bnc),
        (check_nothing_internal_on_cable_side, gnd_part_on_cable_side),
        (check_isolator_rows, via_between_rows),
        (check_isolator_rows, lambda t: without_zone(t, "between pin rows")),
        (check_island_clearance, side1_part_by_island),
        (check_inner_planes_cut_back, no_island_cut),
        (check_motor_corner, logic_in_corner),
        (check_moat, moat_gone),
        (check_timing_away_from_heat, d7_by_heatsink),
        (check_timing_away_from_heat, d7_by_regulator),
        (check_every_ic_has_its_own_bypass, mcu_bypass_far),
        (check_pack_nodes, schottky_far),
        (check_pack_nodes, gate_r_far),
        (check_kelvin_placement, controller_far),
        (check_test_points, tp2_far),
        (check_motor_and_sensor_headers_apart, j8_by_j7),
        (check_motor_and_sensor_headers_apart, no_silk_label),
        (check_motor_and_sensor_headers_apart, label_under_parts),
        (check_clamps_at_connectors, tvs_far),
    ]


_ALL_BREAKERS = _breakers()
# Two controls of kept checks are retired with their subject: tvs_far moved TVS1 (retired) away from
# J4; U7_to_31.0_108.5 stretched REWARD_IN_RAW from U7 (no longer on it: U204 and U205, parked, are)
# for check_long_runs, whose REWARD_IN_RAW rule waits for Part B.
_RETIRED_CONTROLS = ("tvs_far", "U7_to_31.0_108.5")
BREAKERS = [(c, b) for c, b in _ALL_BREAKERS
            if c not in RETIRED_CHECKS and b.__name__ not in _RETIRED_CONTROLS]
# The retired checks' negative controls, kept with them (each mutates a retired part).
RETIRED_BREAKERS = [(c, b) for c, b in _ALL_BREAKERS if (c, b) not in BREAKERS]


@pytest.mark.parametrize("check,breaker", BREAKERS,
                         ids=[f"{c.__name__[6:]}-{b.__name__}" for c, b in BREAKERS])
def test_negative_control(check, breaker):
    """The mutation breaks exactly the rule `check` holds, and `check` reports it."""
    broken = on_board(parse(breaker(PCB.read_text())))
    assert check(broken), f"{check.__name__} passed a board broken by {breaker.__name__}"


def test_every_check_has_a_negative_control():
    assert {c for c, _ in BREAKERS} == set(CHECKS)
    # ...and the retired controls are the retired checks', plus _RETIRED_CONTROLS (see there).
    assert {c for c, b in RETIRED_BREAKERS if b.__name__ not in _RETIRED_CONTROLS} <= set(RETIRED_CHECKS)
    assert not set(CHECKS) & set(RETIRED_CHECKS)


def _retired_subjects(b: Board) -> list[str]:
    """What the retired checks were about, wherever it is still on `b`: a retired reference, a BNC
    footprint, a CHASSIS track, or a zone drawn for a retired part."""
    out = sorted(r for r in b.fps if r in RETIRED)
    out += sorted(f.ref for f in b.fps.values() if is_bnc(f) and f.ref not in RETIRED)
    out += [f"CHASSIS track {a}->{c}" for a, c, _w, _l, net in b.segments if net == "CHASSIS"]
    out += sorted(z.name for z in b.zones if re.search(r"isolation gap|ISO-KO|GND_ISO|cable side", z.name))
    return out


def test_the_retired_checks_have_nothing_left_to_check(board):
    """Each retired check is retired because its subject is gone; this holds that it is."""
    assert _retired_subjects(board) == []
    assert set(RETIRED_CHECKS) and all(RETIRED_CHECKS[c] for c in RETIRED_CHECKS)


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_the_retired_subject_check_sees_the_step_9n_board():
    """NEGATIVE CONTROL: on the last Step 9n board every retired subject is found."""
    r = subprocess.run(["git", "show", f"{BASE_9N}:hardware/juicer/juicer.kicad_pcb"], cwd=REPO_ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"{BASE_9N} is not in this clone")
    found = _retired_subjects(parse(r.stdout))
    for want in ("J4", "J5", "J12", "U57", "NT1", "NT2", "cable side"):
        assert any(want == x or want in x for x in found), (want, found)
    assert any(x.startswith("CHASSIS track") for x in found)


def _parked_faults(b: Board) -> list[str]:
    x1 = b.edge[2]
    out = [f"{r}: not on the board file" for r in PARKED if r not in b.fps]
    out += [f"{r}: parked on the board at x {b.fps[r].x}" for r in PARKED
            if r in b.fps and b.fps[r].crtyd and b.fps[r].crtyd[0] <= x1]
    out += [f"{r}: off the board but not parked" for r, f in b.fps.items()
            if r not in PARKED and f.crtyd and f.crtyd[0] > x1]
    return out


def test_the_new_parts_are_parked_off_the_board(board):
    """Every Step 9o part is in the board file (DRC's parity needs it) and wholly right of the
    board's right edge; nothing else is."""
    assert _parked_faults(board) == []


def test_the_parking_check_sees_a_part_on_the_board():
    """NEGATIVE CONTROL: U206 moved onto the board, and R116 moved off it, must both be named."""
    t = moved(moved(PCB.read_text(), "U206", 100.0, 70.0), "R116", BOARD_W + 60.0, 10.0)
    got = _parked_faults(parse(t))
    assert any(x.startswith("U206") for x in got) and any(x.startswith("R116") for x in got), got


def test_the_parked_parts_are_the_generators():
    import sys
    sys.path.insert(0, str(REPO_ROOT / "hardware" / "gen"))
    from juicer_refs import RETIRED_REFS
    assert RETIRED == set(RETIRED_REFS["interface"]) | set(RETIRED_REFS["sensors"])
    assert tuple(_gen_module().PARKED) == PARKED


@pytest.mark.skip(reason="Step 9o Part A: NT1/NT2 and their tie tracks are retired (RETIRED_CHECKS)")
def test_a_tie_track_may_bend():
    """Review 1, M-2: the rule is the length of the run, not its shape."""
    b = _real()
    text = PCB.read_text()
    (a, c, *_), = [s for s in b.segments if inside(s[0], b.fps["NT1"].pads[0].poly)
                   or inside(s[0], b.fps["NT1"].pads[1].poly)]
    old = re.search(rf"\t\(segment\n\t\t\(start {a[0]:g} {a[1]:g}\)\n\t\t\(end {c[0]:g} {c[1]:g}\)"
                    r"(?:\n\t\t[^\n]*)+\n\t\)\n", text).group(0)

    def bent(dx):
        mid = f"{a[0] + dx:g} {(a[1] + c[1]) / 2:g}"
        return text.replace(old, old.replace(f"(end {c[0]:g} {c[1]:g})", f"(end {mid})")
                            + old.replace(f"(start {a[0]:g} {a[1]:g})", f"(start {mid})"))
    assert check_tie_tracks(parse(bent(0.5))) == []
    assert check_tie_tracks(parse(bent(3.0)))            # too long once bent
    assert check_tie_tracks(parse(text.replace(old, old.replace(f"(end {c[0]:g} {c[1]:g})",
                                                                f"(end {a[0]:g} {a[1] + 1:g})"))))


def test_the_board_carries_the_netlist():
    """Review 1, M-9. Every part of juicer.net is on the board once, with its footprint and value,
    and every pad is on the netlist's net. The only parts the netlist lacks are board-only: the
    fiducials and the mounting holes. This outlives the generator."""
    root = sexpr(NETLIST.read_text())
    want = {kid(c, "ref")[1]: (kid(c, "footprint")[1], kid(c, "value")[1])
            for c in kids(kid(root, "components"), "comp")}
    pin_net = {(kid(n, "ref")[1], kid(n, "pin")[1]): kid(net, "name")[1]
               for net in kids(kid(root, "nets"), "net") for n in kids(net, "node")}
    assert parity(parse(PCB.read_text()), want, pin_net) == []
    for name, broken in {
            "a pad on the wrong net": PCB.read_text().replace(f'"PRIME_PNL")', '"PURGE_PNL")', 2),
            "a part missing": (lambda t: t[:_fp_span(t, "R13")[0]] + t[_fp_span(t, "R13")[1]:])(PCB.read_text()),
            "a wrong value": with_value(PCB.read_text(), "R117", "47"),
            "a part too many": PCB.read_text().replace('"Reference" "FID1"', '"Reference" "R999"', 1),
    }.items():
        assert parity(parse(broken), want, pin_net), name


def with_value(text: str, ref: str, value: str) -> str:
    a, c = _fp_span(text, ref)
    new, n = re.subn(r'\(property "Value" "[^"]*"', f'(property "Value" "{value}"', text[a:c], count=1)
    assert n == 1
    return text[:a] + new + text[c:]


def parity(b: Board, want, pin_net) -> list[str]:
    extra = {r for r in b.fps if r not in want}
    out = [f"not in the netlist: {sorted(x for x in extra if not re.match(r'(FID|H)[0-9]+$', x))}"
           ] if any(not re.match(r"(FID|H)[0-9]+$", x) for x in extra) else []
    for ref, (footprint, value) in want.items():
        if ref not in b.fps:
            out.append(f"{ref} is not on the board")
            continue
        f = b.fps[ref]
        if f.lib != footprint:
            out.append(f"{ref}: {f.lib}, netlist says {footprint}")
        if f.value != value:
            out.append(f"{ref}: value {f.value!r}, netlist says {value!r}")
        for p in f.pads:
            if p.num and p.net != pin_net.get((ref, p.num), ""):
                out.append(f"{ref}.{p.num}: {p.net!r}, netlist says {pin_net.get((ref, p.num))!r}")
        missing = {n for r, n in pin_net if r == ref} - {p.num for p in f.pads}
        if missing:
            out.append(f"{ref}: no pad for pins {sorted(missing)}")
    return out


def _drc_errors(tmp_path, text: str) -> list[tuple[str, str]]:
    """KiCad's own DRC, with the project's rules, on a copy of the board. It sees a pour only once
    the pour is filled."""
    for f in PCB.parent.glob("juicer.kicad_*"):
        if f.suffix in (".kicad_pro", ".kicad_dru"):
            shutil.copy(f, tmp_path / f.name)
    shutil.copy(PCB.parent / "fp-lib-table", tmp_path / "fp-lib-table")
    (tmp_path / "juicer.kicad_pcb").write_text(text)
    out = tmp_path / "drc.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--severity-error", "--format", "json", "-o", str(out),
                    str(tmp_path / "juicer.kicad_pcb")], check=True, capture_output=True)
    return [(v["type"], v["description"] + " | " + " | ".join(i["description"] for i in v["items"]))
            for v in json.loads(out.read_text())["violations"]]


@pytest.mark.skipif(shutil.which("kicad-cli") is None, reason="kicad-cli not installed")
def test_drc_passes_and_exempts_only_the_mated_pairs(tmp_path):
    """The rules in juicer.kicad_dru work in KiCad itself, not only in this file: they are what
    the owner sees while routing. Step 9o Part A: the "cable side" rule went with the cable side
    (the BNC loops); its three controls (a GND via, a GND plane, a GND track inside it) went with
    it, and the DRU names no retired net (test_the_dru_names_no_retired_net)."""
    text = PCB.read_text()

    def errors(name, t):
        d = tmp_path / name
        d.mkdir()
        return _drc_errors(d, t)
    assert errors("real", text) == []
    a, c = _real().fps["Q12"], _real().fps["Q19"]
    got = errors("swap", moved(moved(text, "Q12", c.x, c.y), "Q19", a.x, a.y))
    assert {k for k, _ in got} >= {"courtyards_overlap", "pth_inside_courtyard"}, got


RETIRED_NETS = ("RWD_IN_BNC", "RWD_IN_L", "RWD_IN_PROT", "RWD_LED_A", "RWD_RTN", "WIT_RTN",
                "WITNESS_DRV", "WITNESS_L", "WITNESS_BNC", "WITNESS_LED_A", "GND_ISO",
                "STATUS_TXD_ISO", "STATUS_VCC_ISO", "STATUS_VCC2_ISO", "STATUS_OUT_ISO")


def _dru_retired(dru: str) -> list[str]:
    return [n for n in RETIRED_NETS if f"'{n}'" in dru or f'"{n}"' in dru] + \
        (["cable side"] if "cable side" in dru else [])


def test_the_dru_names_no_retired_net():
    assert _dru_retired(DRU.read_text()) == []


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_the_dru_check_sees_the_step_9n_rules():
    """NEGATIVE CONTROL: the Step 9n DRU's cable-side rule is found."""
    r = subprocess.run(["git", "show", f"{BASE_9N}:hardware/juicer/juicer.kicad_dru"], cwd=REPO_ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"{BASE_9N} is not in this clone")
    assert "cable side" in _dru_retired(r.stdout)


def test_dru_carries_pcbway_minimums():
    """The fab's floor is in the board's own DRC rules, so a route below it fails DRC."""
    dru = DRU.read_text()
    for needle in ("track_width (min 0.09mm)", "hole_size (min 0.15mm)",
                   "annular_width (min 0.15mm)", "edge_clearance (min 0.3mm)"):
        assert needle in dru, needle


# =============================================================================================
# The floorplan's numbers, measured (printed by `pytest -s -k report` for floorplan.md)
# =============================================================================================
def measurements(b: Board) -> dict[str, float]:
    m: dict[str, float] = {}
    b = on_board(b)
    for tie, bnc in (_bnc_pairs(b) if any(is_bnc(f) for f in b.fps.values()) else ()):
        for a, c, w, lay, net in b.segments:
            if net == "CHASSIS" and any(inside(e, p.poly) for e in (a, c) for p in tie.pads):
                m[f"{tie.ref}->{bnc.ref} track"] = math.hypot(c[0] - a[0], c[1] - a[1])
    for j, f in _protection(b):
        m[f"{f.ref}->{j}"] = _clamp_distance(b, j, f)
    for t in _timing(b):
        m[f"{t.ref}->heat (nearest)"] = min(bbox_gap(t.crtyd, h.crtyd) for h in _hot(b))
    for pack in ("PACK_A", "PACK_B"):
        ctrl, fet, d, r = _pack(b, pack)
        dk = [p for p in d.pads if p.net == pack]
        m[f"{d.ref}->{ctrl.ref}.7"] = copper_gap(dk, b.pad(ctrl.ref, "7"))
        m[f"{d.ref}->{fet.ref} drain"] = copper_gap(dk, [p for p in fet.pads if p.net == pack])
        m[f"{d.ref} GND->header GND"] = _surge_return(b, pack)
        m[f"{r.ref}->{ctrl.ref}.8"] = copper_gap([p for p in r.pads if p.net == f"{pack}_GATE"],
                                                 b.pad(ctrl.ref, "8"))
        m[f"{ctrl.ref}.7->{fet.ref} drain"] = copper_gap(b.pad(ctrl.ref, "7"),
                                                         [p for p in fet.pads if p.net == pack])
        m[f"{ctrl.ref}.6->{fet.ref} source"] = copper_gap(b.pad(ctrl.ref, "6"),
                                                          [p for p in fet.pads if p.net == "VCELL"])
    for net in (*STEP_NETS, *OSC_NETS, "LDO3_IN", "REWARD_IN_RAW", "HOLD_TRIG"):
        if len(b.on_net(net)) > 1:
            m[f"{net} pad tree"] = tree(b, net)
    for c, u in LDO_CAPS.items():
        m[f"{c}->{u}.4 (OUT)"] = _cap_to_out(b, c, u)
    m["DIP_BIT pad tree (longest)"] = max(tree(b, f"DIP_BIT{i}") for i in range(16))
    for tie, _ in (_bnc_pairs(b) if any(is_bnc(f) for f in b.fps.values()) else ()):
        rtn = [p for p in tie.pads if p.net != "CHASSIS"]
        for f in b.fps.values():
            if re.match(r"(D|TVS)\d", f.ref) and any(p.net == rtn[0].net for p in f.pads):
                m[f"{f.ref} anode->{tie.ref}"] = copper_gap([p for p in f.pads if p.net == rtn[0].net], rtn)
    for q, hs in MATED.items():
        m[f"{q} tab->{hs} web"] = b.fps[q].y - b.fps[hs].y - TAB_TO_LEAD - HS_WEB_FACE
    tp1, tp2 = _test_points(b)
    m["TP1-TP2"] = math.hypot(tp1.x - tp2.x, tp1.y - tp2.y)
    if any(is_bnc(f) for f in b.fps.values()):
        m["TP1->nearest BNC"] = min(math.hypot(f.x - tp1.x, f.y - tp1.y) for f in b.fps.values()
                                    if is_bnc(f))
    r = next(f for f in b.fps.values() if {p.net for p in f.pads} == {"TP_BENCH", "TP_BENCH_MCU"})
    m[f"{r.ref}->MCU pad"] = copper_gap([p for p in r.pads if p.net == "TP_BENCH_MCU"],
                                        [p for p in b.on_net("TP_BENCH_MCU") if p.ref != r.ref])
    for f in _couplers(b):
        z = next(z for z in b.zones if z.name.startswith(f"{f.ref} isolation gap"))
        x0, y0, x1, y1 = bbox(z.pts)
        m[f"{f.ref} gap rule area, across the barrier"] = min(x1 - x0, y1 - y0)
    for lay in COPPER:
        (a, c), = _moat_openings(b, lay)
        m[f"moat opening {lay}"] = c - a
    return m


def test_report(board, capsys):
    with capsys.disabled():
        for k, v in measurements(board).items():
            print(f"  {k}: {v:.2f} mm")


FROZEN = REPO_ROOT / "hardware" / "juicer" / "placement-frozen.json"
GENERATOR = REPO_ROOT / "hardware" / "gen" / "gen_juicer_pcb.py"


def frozen_moves(b: Board, frozen: dict) -> list[str]:
    """Every part whose place on the board differs from the committed frozen placement: moved,
    turned, flipped to the other side, or gone (review 1, I-1 and M-14)."""
    out = []
    for ref, (x, y, rot, side) in frozen.items():
        f = b.fps.get(ref)
        if f is None:
            out.append(f"{ref}: frozen, not on the board")
        elif abs(f.x - x) > 1e-6 or abs(f.y - y) > 1e-6 or abs((f.rot - rot + 180) % 360 - 180) > 1e-6 \
                or f.side != side:
            out.append(f"{ref}: on the board at ({f.x}, {f.y}, {f.rot}, {f.side}), "
                       f"frozen at ({x}, {y}, {rot}, {side})")
    return out


def flipped(text: str, ref: str) -> str:
    """The part turned over onto the back, as KiCad's flip leaves its own layer."""
    s, e = _fp_span(text, ref)
    block = text[s:e]
    assert '\n\t\t(layer "F.Cu")' in block
    return text[:s] + block.replace('\n\t\t(layer "F.Cu")', '\n\t\t(layer "B.Cu")', 1) + text[e:]


def deleted(text: str, ref: str) -> str:
    s, e = _fp_span(text, ref)
    return text[:s] + text[e:]


def test_no_frozen_part_has_moved(board):
    """Step 9n Part 2: the placement is frozen, so that a regeneration cannot undo hand routing.
    Every part stands where placement-frozen.json says, on the side it says; a part moved, turned,
    flipped or deleted by hand fails here until the change is taken into the file on purpose
    (gen_juicer_pcb.py --freeze-from-board)."""
    frozen = json.loads(FROZEN.read_text())["parts"]
    root = sexpr(NETLIST.read_text())
    # Step 9o Part A: the file keeps the retired parts (it is not rewritten until Part B) and lacks
    # the parked ones; everything else is exactly the netlist.
    netlist = {kid(c, "ref")[1] for c in kids(kid(root, "components"), "comp")}
    assert set(frozen) - RETIRED == netlist - set(PARKED)
    assert RETIRED <= set(frozen) and not set(PARKED) & set(frozen)
    frozen = {r: v for r, v in frozen.items() if r not in RETIRED}
    assert frozen_moves(board, frozen) == []
    text = PCB.read_text()
    u, c = board.fps["U201"], board.fps["C104"]
    broken = {"moved 0.1 mm": moved(text, "U201", u.x + 0.1, u.y),
              "turned": moved(text, "C104", c.x, c.y, (c.rot + 90) % 360),
              "flipped": flipped(text, "R92"),
              "deleted": deleted(text, "C205")}
    for what, t in broken.items():
        assert frozen_moves(parse(t), frozen), f"a part {what} was not caught"


def _gen_module():
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("gen_juicer_pcb", GENERATOR)
    gen = importlib.util.module_from_spec(spec)
    sys.modules["gen_juicer_pcb"] = gen              # its dataclasses look themselves up there
    spec.loader.exec_module(gen)
    return gen


def test_committed_board_is_the_generators_output():
    """The board in the repository is what hardware/gen/gen_juicer_pcb.py writes now, from the
    frozen placement: nobody edited one without the other. (This test and the next import the
    generator; the checks above do not.) Once the owner starts routing in KiCad (Step 4), this
    test is retired with the generator, as hardware/juicer/floorplan.md says; the frozen-placement
    test above stays."""
    gen = _gen_module()
    board, _, _ = gen.build()
    assert gen.with_descriptions(board.render(), gen.read_descriptions()) == PCB.read_text()
    assert gen.DRU == DRU.read_text()


@pytest.mark.skip(reason=PART_B)
def test_the_placer_still_gives_the_frozen_placement():
    """Running the placer again (--refreeze) reproduces the committed frozen file today, so the
    frozen positions are the reviewed placer's and nothing was frozen by accident. Once the
    owner has moved parts by hand this stops holding, and is retired with the generator."""
    gen = _gen_module()
    _, P, _ = gen.build("place")
    frozen = json.loads(FROZEN.read_text())
    assert frozen["enclosure"] == ENC
    assert {r: list(v) for r, v in P.at.items()} == {r: [float(a) for a in v[:3]] for r, v in frozen["parts"].items()}
    assert {v[3] for v in frozen["parts"].values()} == {"F"}


# --- The generator on a scratch copy of hardware/: what it refuses, and what it moves ----------
def _scratch(tmp_path: Path) -> Path:
    for d in ("gen", "juicer", "lib"):
        shutil.copytree(REPO_ROOT / "hardware" / d, tmp_path / "hardware" / d,
                        ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    import sys
    return subprocess.run([sys.executable, str(root / "hardware" / "gen" / "gen_juicer_pcb.py"), *args],
                          capture_output=True, text=True, timeout=300)


def _edit_table(root: Path, fn) -> dict:
    f = root / "hardware" / "juicer" / "enclosure.json"
    d = json.loads(f.read_text())
    fn(d["table"])
    f.write_text(json.dumps(d, indent=2))
    return d["table"]


def _notch_bottoms(b: Board) -> list[float]:
    return sorted({round(y, 3) for x, y in b.outline if 5.0 < x < BOARD_W - 5.0 and BOARD_H - 3.0 < y < BOARD_H})


@pytest.mark.skip(reason=PART_B)
def test_apply_box_moves_the_panel_row_notches_and_holes_together(tmp_path, monkeypatch):
    """Review 1, I-2. The owner measures the panel face 0.4 mm further out (M7) and enters it in the
    table. A plain run refuses (the frozen placement was made for the old wall); --apply-box moves
    J4, J5 and J12 0.4 mm to the new wall and the notches with the BNCs, keeps the flange margin,
    and moves nothing else. A post measurement (M6) then moves H2/H4/H6 onto the posts, and nothing
    else. Every check that reads the table passes on the result, against the new table."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    before = parse(pcb.read_text())
    table = _edit_table(root, lambda E: E.__setitem__("panel_face_y", E["panel_face_y"] + 0.4))
    r = _run(root)
    assert r.returncode != 0 and "--apply-box" in r.stderr, r.stderr
    assert parse(pcb.read_text()).fps["J4"].y == before.fps["J4"].y      # nothing written
    r = _run(root, "--apply-box")
    assert r.returncode == 0, r.stderr
    after = parse(pcb.read_text())
    for j in ("J4", "J5", "J12"):
        a, b = after.fps[j], before.fps[j]
        assert (a.x, round(a.y - b.y, 3), a.rot) == (b.x, 0.4, b.rot), j
    assert _notch_bottoms(after) == [round(y + 0.4, 3) for y in _notch_bottoms(before)]
    for j in ("J4", "J5"):                         # the flange margin: notch bottom at pin + 6.42
        assert round(after.fps[j].y + BNC_FLANGE_REAR_MIN - 0.5, 3) in _notch_bottoms(after)
    unmoved = [r_ for r_, f in after.fps.items() if r_ not in ("J4", "J5", "J12")
               and (f.x, f.y, f.rot) != (before.fps[r_].x, before.fps[r_].y, before.fps[r_].rot)]
    assert unmoved == []
    monkeypatch.setitem(globals(), "ENC", table)
    for check in (check_panel_connectors_seat_on_one_wall, check_j12_seats_first,
                  check_board_stops_behind_the_bnc_flanges, check_holes_on_the_posts, check_board_edge, check_board_clears_the_box_corners,
                  check_holes_float_to_the_seat, check_no_courtyards_overlap, check_tie_tracks):
        assert check(after) == [], check.__name__
    assert check_panel_connectors_seat_on_one_wall(before)      # the old row is off the new wall
    assert _run(root).returncode == 0                             # the file now matches the table
    # M6: the right wall's posts 0.3 mm further from the feedthrough wall.
    table = _edit_table(root, lambda E: E.__setitem__(
        "posts_short", [[X, Y + 0.3] if X > E["inside"][0] / 2 else [X, Y] for X, Y in E["posts_short"]]))
    assert _run(root, "--apply-box").returncode == 0
    again = parse(pcb.read_text())
    for h in ("H2", "H4", "H6"):
        assert round(again.fps[h].y - after.fps[h].y, 3) == 0.3, h
    assert [r_ for r_, f in again.fps.items() if r_ not in ("H2", "H4", "H6")
            and (f.x, f.y, f.rot) != (after.fps[r_].x, after.fps[r_].y, after.fps[r_].rot)] == []
    monkeypatch.setitem(globals(), "ENC", table)
    assert check_holes_on_the_posts(again) == []
    assert check_holes_on_the_posts(after)                         # the old holes are off the posts
    # The plate follows (fix round 2): its standoff holes under the moved slots, its post holes on
    # the moved posts; the committed plate no longer fits the measured box.
    from tests.test_plate import plate_faults
    juicer = root / "hardware" / "juicer"
    assert plate_faults((juicer / "plate.dxf").read_text(), pcb.read_text(), table) == []
    assert plate_faults((REPO_ROOT / "hardware" / "juicer" / "plate.dxf").read_text(), pcb.read_text(), table)
    # Fix round 3: J12's lead over the BNCs is in the table too. A smaller one moves J4, J5 and
    # their notches towards the wall, J12 stays on it, and nothing else moves.
    table = _edit_table(root, lambda E: E.__setitem__("j12_lead", round(E["j12_lead"] - 0.2, 3)))
    assert _run(root, "--apply-box").returncode == 0
    led = parse(pcb.read_text())
    assert sorted(r_ for r_, f in led.fps.items()
                  if (f.x, f.y, f.rot) != (again.fps[r_].x, again.fps[r_].y, again.fps[r_].rot)) == ["J4", "J5"]
    assert {j: round(led.fps[j].y - again.fps[j].y, 3) for j in ("J4", "J5", "J12")} == {"J4": 0.2, "J5": 0.2, "J12": 0.0}
    assert _notch_bottoms(led) == [round(y + 0.2, 3) for y in _notch_bottoms(again)]
    monkeypatch.setitem(globals(), "ENC", table)
    assert check_panel_connectors_seat_on_one_wall(led) == []
    assert check_j12_seats_first(led)                   # a 1.0 lead lets a BNC touch first: refused by the check


@pytest.mark.skip(reason=PART_B)
def test_the_board_inserts_with_its_connectors_soldered():
    """Re-review 2, I-6; fix round 5 (the owner, 2026-12-13: the board 138 mm deep, cut from the
    feedthrough edge; the panel row and J12's lead as they were). With J4, J5 and J12 soldered
    (PCBWay) the board slides level about 10 mm towards the panel wall; at every corner of the
    tolerances its back edge stays off the feedthrough wall, and its panel edge off the panel wall,
    at the box drawing's +-0.3: J12 +0.975, a BNC at g = 0 +1.025, the panel edge +0.875. The same
    holds for the second insertion, after shimming. Negative controls: the 140 mm board of e438a20
    (J12 -1.025, BNC -0.975), and a tight box, 150.0 inside (J12 -0.025)."""
    b = _real()
    Y = ENC["panel_face_y"]
    assert b.edge[1] == round(BOARD_H - ENC["depth"], 3) == 2.0
    room = insertion_room(b, Y, BOX_SPAN_TOL)
    assert insertion_faults(room) == [], room
    assert room == {"bnc": 1.025, "j12": 0.975, "gap": 0.875}, room            # floorplan Sec.2
    assert min(room.values()) >= 0.8                                          # the margin, stated
    assert insertion_faults(insertion_room(b, Y, BOX_SPAN_TOL_MEASURED)) == []
    old = insertion_room(b, Y, BOX_SPAN_TOL, edge=(0.0, BOARD_H))           # the 140 mm board
    assert old == {"bnc": -0.975, "j12": -1.025, "gap": 0.875}, old
    assert insertion_faults(old)
    tight = insertion_room(b, Y - 1.0, BOX_SPAN_TOL)
    assert tight["j12"] == -0.025 and insertion_faults(tight), tight


@pytest.mark.skip(reason=PART_B)
def test_apply_box_takes_the_depth_and_refuses_a_cut_into_parts(tmp_path):
    """Fix round 5: the board's depth is the box table's. 1 mm more (139) moves the feedthrough
    edge and H1 back by 1 and nothing else; 1 mm less (137) would cut into J1, J3, HS1 and HS2,
    which stand 0.6 from the edge, so --apply-box refuses and writes nothing."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    before = parse(pcb.read_text())
    _edit_table(root, lambda E: E.__setitem__("depth", 139.0))
    assert _run(root, "--apply-box").returncode == 0
    after = parse(pcb.read_text())
    assert after.edge == (0.0, 1.0, BOARD_W, BOARD_H)
    moved = sorted(r for r, f in after.fps.items() if (f.x, f.y, f.rot) != (before.fps[r].x, before.fps[r].y, before.fps[r].rot))
    assert moved == ["H1"] and round(after.fps["H1"].y - before.fps["H1"].y, 3) == -1.0, moved
    text = pcb.read_text()
    _edit_table(root, lambda E: E.__setitem__("depth", 137.0))
    r = _run(root, "--apply-box")
    assert r.returncode != 0 and "within 0.6 mm of the feedthrough edge" in r.stderr, r.stderr
    for ref in ("HS1", "HS2", "J1", "J3"):
        assert ref in r.stderr
    assert pcb.read_text() == text


@pytest.mark.skip(reason=PART_B)
@pytest.mark.parametrize("dy, says", [(-1.6, "(at least 0.2)"), (+0.8, "(at most 2.4)")])
def test_apply_box_refuses_a_wall_the_board_no_longer_fits(tmp_path, dy, says):
    """Review 1, I-2, and fix round 2, N-2: --apply-box refuses a panel wall closer than 0.2 mm to
    the board's edge, or further than 1.2 beyond the BNCs' own 0.5 and J12's lead (2.4 since fix
    round 3; past it the notches near tabs), and writes nothing."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    before = pcb.read_text()
    _edit_table(root, lambda E: E.__setitem__("panel_face_y", E["panel_face_y"] + dy))
    r = _run(root, "--apply-box")
    assert r.returncode != 0 and says in r.stderr, r.stderr
    assert pcb.read_text() == before


def test_freeze_from_board_takes_moves_turns_and_flips_and_leaves_the_board(tmp_path):
    """Review 1, I-1. A hand edit in KiCad -- a part moved, one turned, one flipped, a track drawn --
    is taken into placement-frozen.json with --freeze-from-board, side included, and the board file
    is not touched: the track is still there. A plain run then refuses rather than put the flipped
    part back on the front."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    b = parse(pcb.read_text())
    u, c = b.fps["U201"], b.fps["C104"]
    text = flipped(moved(moved(pcb.read_text(), "U201", u.x + 1.0, u.y), "C104", c.x, c.y,
                         (c.rot + 90) % 360), "R92")
    seg = (f'\t(segment\n\t\t(start 100 100)\n\t\t(end 105 100)\n\t\t(width 0.25)\n'
           f'\t\t(layer "F.Cu")\n\t\t(net {_net_no(text, "GND")})\n\t)\n')
    text = text[:text.rindex(")")] + seg + ")\n"
    pcb.write_text(text)
    r = _run(root, "--freeze-from-board")
    assert r.returncode == 0, r.stderr
    assert pcb.read_text() == text
    parts = json.loads((root / "hardware" / "juicer" / "placement-frozen.json").read_text())["parts"]
    assert parts["U201"][:2] == [round(u.x + 1.0, 3), u.y]
    assert parts["C104"][2] == (c.rot + 90) % 360
    assert parts["R92"][3] == "B" and parts["U201"][3] == "F"
    r = _run(root)
    assert r.returncode != 0 and "R92" in r.stderr and "back" in r.stderr, r.stderr
    assert pcb.read_text() == text


def test_the_generator_will_not_overwrite_hand_work(tmp_path):
    """Review 1, I-1. A board carrying copper the generator did not draw, or a part moved by hand and
    not frozen, is not overwritten; --force overwrites it and says what was lost."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    base = pcb.read_text()
    with_track = base[:base.rindex(")")] + (
        f'\t(segment\n\t\t(start 100 100)\n\t\t(end 105 100)\n\t\t(width 0.25)\n'
        f'\t\t(layer "F.Cu")\n\t\t(net {_net_no(base, "GND")})\n\t)\n)\n')
    for what, text in (("track", with_via(with_track, 101.0, 101.0, "GND")),
                       ("U201", moved(base, "U201", parse(base).fps["U201"].x + 1.0, parse(base).fps["U201"].y))):
        pcb.write_text(text)
        r = _run(root)
        assert r.returncode != 0 and "refusing to overwrite" in r.stderr and what in r.stderr, r.stderr
        assert pcb.read_text() == text
    pcb.write_text(with_via(with_track, 101.0, 101.0, "GND"))
    r = _run(root, "--force")
    assert r.returncode == 0 and "LOST" in r.stdout and "1 vias" in r.stdout and "1 track segments" in r.stdout, r.stdout
    assert pcb.read_text() == base


def test_the_guard_sees_holes_fiducials_and_graphics(tmp_path):
    """Fix round 2, N-1. A mounting hole or fiducial moved by hand, a silkscreen line and an extra
    Edge.Cuts line are all work this generator did not make: a plain run refuses and names them."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    base = pcb.read_text()
    b = parse(base)
    line = ('\t(gr_line\n\t\t(start 60 60)\n\t\t(end 70 60)\n\t\t(stroke\n\t\t\t(width 0.12)\n'
            '\t\t\t(type solid)\n\t\t)\n\t\t(layer "{}")\n\t\t(uuid "00000000-0000-0000-0000-00000000beef")\n\t)\n')
    cases = {"H1": moved(base, "H1", b.fps["H1"].x + 0.5, b.fps["H1"].y),
             "FID3": moved(base, "FID3", b.fps["FID3"].x, b.fps["FID3"].y - 0.5),
             "graphic items": base[:base.rindex(")")] + line.format("F.SilkS") + ")\n",
             "graphic items ": base[:base.rindex(")")] + line.format("Edge.Cuts") + ")\n"}
    for says, text in cases.items():
        pcb.write_text(text)
        r = _run(root)
        assert r.returncode != 0 and says.strip() in r.stderr, (says, r.stderr)
        assert pcb.read_text() == text


KICAD_PYTHON = Path("/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3")


def _kicad_spelling(text: str) -> str:
    """The committed board's graphics re-spelt the way KiCad's own save writes them (re-review 2,
    N-6, found on a pcbnew load-and-save): `(fill no)`, lists broken over lines, trailing zeros
    and float noise dropped. The meaning is unchanged."""
    text = text.replace("(fill none)", "(fill no)")
    text = re.sub(r"\(stroke \(width ([\d.]+)\) \(type (\w+)\)\)",
                  r"(stroke\n\t\t\t(width \1)\n\t\t\t(type \2)\n\t\t)", text)
    text = re.sub(r"\(effects \(font \(size ([\d.]+) ([\d.]+)\) \(thickness ([\d.]+)\)\)",
                  lambda m: "(effects\n\t\t\t(font\n\t\t\t\t(size {:g} {:g})\n\t\t\t\t(thickness {:g})\n\t\t\t)".format(
                      *(float(v) for v in m.groups())), text)
    return re.sub(r"(\d+\.\d{3})\d{6,}", lambda m: f"{float(m[0]):g}", text)


def test_the_guard_takes_a_kicad_save_and_still_sees_new_graphics(tmp_path):
    """Re-review 2, N-6. A board KiCad has only loaded and saved holds no work of anyone's, so a
    plain run takes it: graphics are compared as KiCad means them (`_norm_graphic`), not as they
    are spelt. A silkscreen line added to that board is still refused (the negative control). With
    KiCad's own Python on this machine the save is KiCad's; without it, `_kicad_spelling`."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    saved = pcb.with_name("resaved.kicad_pcb")
    if KICAD_PYTHON.exists():
        r = subprocess.run([str(KICAD_PYTHON), "-c", "import pcbnew, sys; "
                            "pcbnew.SaveBoard(sys.argv[2], pcbnew.LoadBoard(sys.argv[1]))", str(pcb), str(saved)],
                           capture_output=True, text=True, timeout=300)
        assert saved.exists(), r.stderr
        text = saved.read_text()
    else:
        text = _kicad_spelling(pcb.read_text())
    assert text != pcb.read_text()
    pcb.write_text(text)
    r = _run(root)
    assert r.returncode == 0, r.stderr
    line = ('\t(gr_line\n\t\t(start 60 60)\n\t\t(end 70 60)\n\t\t(stroke\n\t\t\t(width 0.12)\n'
            '\t\t\t(type solid)\n\t\t)\n\t\t(layer "F.SilkS")\n\t\t(uuid "00000000-0000-0000-0000-00000000beef")\n\t)\n')
    text = _kicad_spelling(pcb.read_text())
    pcb.write_text(text[:text.rindex(")")] + line + ")\n")
    r = _run(root)
    assert r.returncode != 0 and "1 graphic items" in r.stderr, r.stderr


@pytest.mark.skip(reason=PART_B)
def test_refreeze_says_what_it_discards(tmp_path):
    """Fix round 2, N-1. --refreeze puts every part where the placer puts it, so it discards the
    frozen file's hand places and flips; it refuses without --force and names them."""
    root = _scratch(tmp_path)
    f = root / "hardware" / "juicer" / "placement-frozen.json"
    d = json.loads(f.read_text())
    d["parts"]["R92"][3] = "B"
    f.write_text(json.dumps(d))
    r = _run(root, "--refreeze")
    assert r.returncode != 0 and "discards: 1 parts, 1 of them flipped to the back (R92)" in r.stderr, r.stderr


@pytest.mark.parametrize("flag", ["--apply-box", "--refreeze"])
def test_apply_box_and_refreeze_refuse_until_part_b(tmp_path, flag):
    """Step 9o Part A must not re-place or re-freeze: both paths that move parts refuse, name
    Part B, and write nothing."""
    root = _scratch(tmp_path)
    pcb = root / "hardware" / "juicer" / "juicer.kicad_pcb"
    frozen = root / "hardware" / "juicer" / "placement-frozen.json"
    before = (pcb.read_text(), frozen.read_text())
    r = _run(root, flag)
    assert r.returncode != 0 and "Part B" in r.stderr, r.stderr
    assert (pcb.read_text(), frozen.read_text()) == before
