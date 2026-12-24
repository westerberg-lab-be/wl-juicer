"""Generator for hardware/juicer/juicer.kicad_pcb -- main-plan Task 12, Steps 1-3: the stackup,
a DRAFT placement, and the keep-outs that carry the floorplan's rules. No routing, no fill.

    python3 hardware/gen/gen_juicer_pcb.py

The task is human-led (plan Task 12): this file produces a placement for the owner to review
and move. Every rule the floorplan states that a placement can carry is either built in here
AND asserted on the written board by tests/test_placement.py, or recorded in
hardware/juicer/floorplan.md as a routing rule for Step 4. The test reads the .kicad_pcb back
(it shares no arithmetic with this file), so a hand edit in pcbnew is checked as well.

WHERE THE PARTS AND NETS COME FROM. The committed schematic's own export,
hardware/juicer/juicer.net (`kicad-cli sch export netlist`), read with the parser Task 10 wrote
(check_juicer_netlist.py): every on-board part, its footprint, its sheet path and every pad's
net. Nothing is retyped. The netlist cannot see the off-board parts (BT1, BT2, FL1-FL4;
docs/learnings.md), nor the panel switches SW1, SW8, SW9 and SW10: their connectors are placed (J1, J3,
J13, J14), and where the parts themselves go is
drawn on User.Drawings and recorded in floorplan.md.

HOW THE BOARD IS WRITTEN. KiCad 10's own Python (pcbnew) is not importable from this
workstation's python3, and kicad-cli has no netlist import (kicad_pcb.py's docstring), so the
s-expression is written directly by the vendored hardware/gen/kicad_pcb.py, as wl-sync's boards
are, and kicad_sch.py writes the schematics. The two things that module lacks -- a track, and a
zone rule area on chosen layers with chosen permissions -- are written here, in the same format.

THE PLACEMENT, AS IT WAS MADE. Steps 1-3 placed the board with three kinds of placer: anchored parts at
written coordinates, the logic packages on a grid assigned by a seeded annealing run, and the passives
at the nearest free spot to the pad they share a net with. That placer is retired (Step 9o Part B; it is
in git 3edcce1): the placement is frozen (below), and parts new to the netlist go in with the scoped
--place-new, which moves nothing else.

THE BOX AND THE OUTLINE (Step 9n Part 2; fix round 1). The board is 175 x 138 mm (fix round 5) in the owner's
Multicomp Pro HQ011EMS, drawn from Gainta's drawing HQ011. That drawing leaves out the wall taper,
so every figure taken from the box's walls and posts is the drawing's, and the design is held to the
drawing's full tolerances (Step 9q, ruling R-L107: the owner will not measure the box). They live in ONE table, hardware/juicer/enclosure.json, which tests/test_placement.py reads
too; walls() derives from it the panel row's places (the three ST ports' faces on the wall),
H2/H4/H6 (on the right wall's posts), the rounded corner (the box's R3), and from "depth" the
feedthrough edge with H1. floorplan.md Sec.1.1 takes M1-M11 one by one: the drawing's figure, the corner, and what is fitted at assembly. The chassis
plate and pump bracket (gen_juicer_plate.py: plate.dxf, plate.step) are drawn from the same table
and walls(), and --apply-box rewrites them with the board (fix round 2).

STEP 9o (the owner's decisions of 2026-12-14): THE LINKS ARE FIBER. Part A retired J4, J5, J12, U6,
U9, U57 and their loop and island parts (RETIRED), with the tie tracks, the U6/U9 gap, U57's ISO-KO
areas, the GND_ISO cut-backs and the "cable side" area and rule, and parked the new fiber parts off
the board. Part B (2026-12-16):
  * the three Broadcom threaded ST ports U204 (REWARD IN), U206 (WITNESS OUT) and U207 (STATUS OUT)
    stand in the panel wall (ST_PORTS), rotation 270, each face on the wall's inner face (ruling
    R-L96); the panel edge is straight (no notches); the cut-outs (9.80, flats 8.0) and their heights
    are drawn on Dwgs.User from the table;
  * the parked parts are placed by --place-new (PART_B_PLACES), which also moved R13, C22 and R19;
  * H5 is the CHASSIS bond (BL-39): a plated slot whose bare pad the washer and the standoff clamp,
    R13/C22 beside it, a rule area round it with no pour, no vias and no other net's tracks;
  * each transmitter's anode net has a copper zone on both outer layers (AV02-0176EN p.10 note 2);
  * --refreeze is refused for good.

THE PLACEMENT IS FROZEN (Step 9n Part 2; fix round 1, review I-1 and I-2). The annealer and the packer
move parts whenever they run, which would undo the owner's work. So every part's place -- x, y,
rotation and side -- is committed in hardware/juicer/placement-frozen.json, with the box table it was
made for, and a plain run places every part from that file and nothing else:

    python3 hardware/gen/gen_juicer_pcb.py                      the frozen placement (default)
    python3 hardware/gen/gen_juicer_pcb.py --freeze-from-board  take hand moves, turns and flips
                                                                in the .kicad_pcb into the file;
                                                                writes ONLY the file, never the board
    python3 hardware/gen/gen_juicer_pcb.py --apply-box          take a changed enclosure.json in:
                                                                moves the ST ports and the holes,
                                                                nothing else; no placer; refuses a
                                                                panel gap outside 1.0-2.3; rewrites
                                                                plate.dxf and plate.step
    python3 hardware/gen/gen_juicer_pcb.py --place-new          place the parts the netlist has and
                                                                the frozen file lacks, by their rules;
                                                                refuses if it would move another part
    python3 hardware/gen/gen_juicer_pcb.py --refreeze           refused (Step 9o Part B)
    ... --force                                                 overwrite a board carrying work this
                                                                generator did not make (says what)

A plain run refuses if the box table has changed since the freeze (use --apply-box), if a part is
frozen on the back (this generator writes front-side parts only), or if the board on disk carries
tracks, vias, zones, graphics or hand moves (of parts, holes or fiducials) it did not make. tests/test_placement.py::test_no_frozen_part_has_moved
fails if a part on the board is moved, turned, flipped or missing against the file. Once the owner
starts routing, the board is edited in KiCad only and this generator is not run on it again.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import juicer_routing as R  # noqa: E402
import kicad_pcb as K  # noqa: E402
from check_juicer_netlist import _atom, _child, _children, _sexpr  # noqa: E402

ROOT = HERE.parents[1]
NETLIST = ROOT / "hardware" / "juicer" / "juicer.net"
SHEETS = ROOT / "hardware" / "juicer" / "sheets"
OUT = ROOT / "hardware" / "juicer" / "juicer.kicad_pcb"

# ---------------------------------------------------------------------------------------------
# Step 1: the stackup. PCBWay's own standard 4-layer build at 1.6 mm, 1 oz outer (0.5 oz base
# plated up) and 1 oz inner, the "70 % inner residual copper" variant (#1), which their page
# recommends above 60 % -- both inner layers here are planes. Read 2026-12-08 from
# https://www.pcbway.com/multi-layer-laminated-structure.html: 7628 RC46 % prepreg, DK 4.74,
# 0.1855 mm after lamination; core DK 4.6, 1.030 mm; inner copper 0.035 mm; 1.61 mm finished.
# The page gives no loss tangent: 0.02 is FR-4's customary figure, not PCBWay's. The finish is
# not chosen (PCBWay offers HASL, ENIG and others); "None" is written rather than a guess.
# ---------------------------------------------------------------------------------------------
STACKUP = (
    "\t\t(stackup\n"
    '\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))\n'
    '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))\n'
    '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))\n'
    '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))\n'
    '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.1855) (material "7628 RC46%") '
    "(epsilon_r 4.74) (loss_tangent 0.02))\n"
    '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.035))\n'
    '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.03) (material "FR4") '
    "(epsilon_r 4.6) (loss_tangent 0.02))\n"
    '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.035))\n'
    '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.1855) (material "7628 RC46%") '
    "(epsilon_r 4.74) (loss_tangent 0.02))\n"
    '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))\n'
    '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))\n'
    '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))\n'
    '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))\n'
    '\t\t\t(copper_finish "None")\n'
    "\t\t\t(dielectric_constraints no)\n"
    "\t\t)\n"
)
COPPER = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")

# ---------------------------------------------------------------------------------------------
# THE ENCLOSURE: Multicomp Pro HQ011EMS (Gainta drawing HQ011, base HQ011B; +-0.3, hole
# diameters +-0.1). THE DRAWING DECIDES (Step 9q, ruling R-L107): no box measurement is owed, the board and
# plate work at its full tolerances, and it draws no wall taper. The figures are in ONE table,
# hardware/juicer/enclosure.json, which tests/test_placement.py reads too; floorplan.md Sec.1.1
# numbers the box's figures (M1-M11) and checks each one's corner. walls() derives every wall figure on the
# board from it: the panel row (J4, J5, J12) on the wall, the BNC notches behind their flanges
# (from the BNCs' own places), H2/H4/H6 on the right wall's posts and the rounded corner.
#
# Box frame: X along the box's length (252), Y across it (151), from the inside of the left wall
# and of the feedthrough wall; the panel wall is the long wall at Y = panel_face_y.
# ---------------------------------------------------------------------------------------------
ENCLOSURE_FILE = ROOT / "hardware" / "juicer" / "enclosure.json"


def load_enclosure(path: Path = ENCLOSURE_FILE) -> dict:
    return json.loads(path.read_text())["table"]


ENCLOSURE = load_enclosure()
W, H = 175.0, 140.0
# The board's depth is the box table's "depth" (fix round 5, I-6; the owner, 2026-12-13: 138). The
# frame stays where it was -- y = H is the panel edge -- and the cut comes off the FEEDTHROUGH edge,
# which then lies at y = H - depth (walls()["back"]). Step 9o Part B: the BNCs that needed the cut are
# gone. The ST ports' insertion needs less room (floorplan.md Sec.2, "Insertion room"), so 138 is no
# longer needed for it; it is kept, because changing it is the owner's.
EDGE = 0.6           # least courtyard-to-edge distance for a part not on a wall
# STEP 9o PART B: THE PANEL ROW IS THE THREE THREADED ST PORTS (Broadcom HFBR-x41xTZ, AV02-0176EN
# p.10; AV02-3593EN). Each housing's front face seats on the panel wall's inner face, and its 3/8-32
# thread goes through the wall's keyed cut-out (the table's "st_cutout": 9.80 mm with flats 8.0 apart)
# to the C&K 472706201 nut outside. The footprint (wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded) puts
# pin 1's column 3.81 in front of the body's rear face, so the face is ST_FACE = 12.7 - 3.81 = 8.89 in
# front of that column; at rotation 270 the port points to +y, so a seated port's anchor (pin 1's
# column) stands at y = wall_y - 8.89. The axis is the table's "st_axis" (5.1) above the board top.
# The three stand 22 mm apart, in the old BNCs' corner, clear of H5 and of J13/J14 (floorplan.md Sec.2):
# 22 mm leaves 7.7 mm between the nuts' corners (14.29), room for a 1/2-inch torque socket (about 17-18
# across [A]) on one nut beside the next, and for the reward cap's lanyard.
ST_FACE = 8.89
ST_ROT = 270.0
ST_PORTS = {"U204": (158.0, "REWARD IN"), "U206": (136.0, "WITNESS OUT"), "U207": (114.0, "STATUS OUT")}
PANEL_ROW = tuple(ST_PORTS)             # the parts that seat on the panel wall (Step 9o Part B)
# The retired parts (juicer_refs.RETIRED_REFS). Part B dropped them from placement-frozen.json.
from juicer_refs import RETIRED_REFS  # noqa: E402
RETIRED = frozenset(RETIRED_REFS["interface"]) | frozenset(RETIRED_REFS["sensors"])
PARKED: tuple[str, ...] = ()            # Part A parked 19 parts off the board; Part B placed them
PORT_LABEL_Y = 136.2                    # the ports' silkscreen names, in the gap beside each body
# Where the board's three left holes and H5 stand. H2, H4 and H6 come from the posts (walls()).
# H5 stands 5 mm in from both edges: the R3 corner (review 1, I-4) leaves no room for the head's
# swept courtyard at 4.5.
PLATE_HOLES = {"H1": (4.5, 4.5), "H3": (4.5, H - 4.5), "H5": (W - 5.0, H - 5.0)}   # H1: from the back edge
CORNER_ROUND_WITHIN = 1.0               # round a board corner within 1 mm of a box corner's radius


def walls(E: dict) -> dict:
    """Every figure on the board that comes from the box, from the table E (enclosure.json)."""
    ox, oy = E["board_origin"]
    wall_y = round(E["panel_face_y"] - oy, 3)          # the panel wall's inner face, board frame
    right_x = round(E["right_face_x"] - ox, 3)         # the right short wall's, board frame

    def to_board(X, Y):
        return (round(X - ox, 3), round(Y - oy, 3))
    right = sorted((to_board(X, Y) for X, Y in E["posts_short"] if X > E["inside"][0] / 2),
                   key=lambda p: p[1])
    back = round(H - E.get("depth", H), 3)            # the feedthrough edge, board frame
    holes = dict(PLATE_HOLES)
    holes["H1"] = (PLATE_HOLES["H1"][0], round(back + PLATE_HOLES["H1"][1], 3))
    holes.update({"H2": right[0], "H4": right[1], "H6": right[2]})
    holes = {k: holes[k] for k in sorted(holes)}
    # The ST ports seat on the wall (Step 9o Part B): each port's face on the wall's inner face.
    panel = {u: (x, round(wall_y - ST_FACE, 3), ST_ROT) for u, (x, _label) in ST_PORTS.items()}
    # A board corner within CORNER_ROUND_WITHIN of a box corner's radius is rounded to that radius
    # (review 1, I-4): the casting's inside corners are R3 (drawing), and at the lower right the
    # board stands 2.0 and 1.7 mm off the two walls (0.5 until fix round 3).
    r = E["corner_r"]
    faces_x, faces_y = (0.0 - ox, right_x), (0.0 - oy, wall_y)
    corners = {}
    for cx, cy in ((0.0, back), (W, back), (W, H), (0.0, H)):
        dx = min(abs(cx - f) for f in faces_x)
        dy = min(abs(cy - f) for f in faces_y)
        if dx < r + CORNER_ROUND_WITHIN and dy < r + CORNER_ROUND_WITHIN:
            corners[(cx, cy)] = r
    return {"origin": (ox, oy), "back": back, "wall_y": wall_y, "right_x": right_x, "holes": holes,
            "panel": panel, "corners": corners,
            "panel_gap": round(wall_y - H, 3), "right_gap": round(right_x - W, 3)}


WALLS = walls(ENCLOSURE)
BOX_X0, BOX_Y0 = WALLS["origin"]                                             # 75.0, 9.3
BACK = WALLS["back"]                    # the feedthrough edge: 2.0 at the owner's 138 mm depth
BOARD_TOP_Z = (ENCLOSURE["post_h"] + ENCLOSURE["plate"] + ENCLOSURE["standoff"] + 1.61)   # 17.61


def st_axis_z(E: dict) -> float:
    """The ST ports' axis above the box's inside floor: the board top plus the part's axis height
    (AV02-0176EN p.10: 5.1 above the seating plane). Where the cut-outs' centres are marked."""
    return round(E["post_h"] + E["plate"] + E["standoff"] + 1.61 + E["st_axis"], 3)


def box_to_board(X: float, Y: float) -> tuple[float, float]:
    return (round(X - BOX_X0, 3), round(Y - BOX_Y0, 3))


# Motor-drive corner (Step 1): top-left, its own return, joined to the rest of GND at one point.
MOTOR = (0.0, 0.0, 84.0, 60.0)          # x0, y0, x1, y1
MOAT_W = 1.5                            # plane cut between the corner and the logic ground
# The one join: the moat's vertical leg starts at y = 10, so the opening is y 2-10. (R-L80's was 9 mm long,
# y 0-9; the 138 mm board left 7 of it. Step 9q gives back 1 for what crosses there: juicer_routing.CROSSINGS.)
BRIDGE = (0.0, 10.0)

# Panel-side regions. The PANEL WALL is the bottom edge (y = H): the three ST ports and the outlet
# union are on it. The FEEDTHROUGH WALL is the top edge: the packs' four feedthrough capacitors land
# on J1/J3 there. The FLUID BAY (pump, ABD05 slot, tube) is off the board's LEFT edge (x < 0), so the
# motor, encoder and sensor connectors are on the left edge.
Y_PANEL = H
WALL_Y = WALLS["wall_y"]                # the panel wall's inner face, where the ports' faces seat
WALL_GAP = WALLS["panel_gap"]
CORNER_STEPS = 12                       # segments in a rounded corner's quarter circle


def _arc(cx: float, cy: float, r: float, a0: float) -> list[tuple[float, float]]:
    """A quarter circle about (cx, cy) from angle a0 to a0 + 90 degrees (y down, clockwise on
    screen), as polygon points."""
    return [(round(cx + r * math.cos(math.radians(a0 + 90.0 * i / CORNER_STEPS)), 4),
             round(cy + r * math.sin(math.radians(a0 + 90.0 * i / CORNER_STEPS)), 4))
            for i in range(CORNER_STEPS + 1)]


def outline(corners: dict | None = None, back: float | None = None) -> list[tuple[float, float]]:
    """The board outline, clockwise from the top-left corner (y = back, the feedthrough edge), with
    the rounded corners walls() asks for. Step 9o Part B: the panel edge is straight -- the BNC
    notches went with the BNCs (the ST body has no flange below the board)."""
    corners = WALLS["corners"] if corners is None else corners
    back = WALLS["back"] if back is None else back

    def corner(cx, cy, a0, ccx, ccy):
        r = corners.get((cx, cy))
        return _arc(ccx(r), ccy(r), r, a0) if r else [(cx, cy)]
    pts = corner(0.0, back, 180.0, lambda r: r, lambda r: back + r)
    pts += corner(W, back, 270.0, lambda r: W - r, lambda r: back + r)
    pts += corner(W, H, 0.0, lambda r: W - r, lambda r: H - r)
    pts += corner(0.0, H, 90.0, lambda r: r, lambda r: H - r)
    return pts


@dataclass
class Comp:
    ref: str
    value: str
    footprint: str
    sheet: str
    path: str
    sheetfile: str
    dnp: bool = False
    fields: dict = field(default_factory=dict)  # the symbol's own non-standard fields
    pads: dict = field(default_factory=dict)   # pad number -> net


# Symbol fields carried onto the footprint, so that DRC's schematic parity finds them (Step 9n fix
# round 1: the index-gate selects' shunt position).
SYMBOL_FIELDS = ("Shunt",)


class Board(K.Board):
    """kicad_pcb.Board, plus `sym_fields`: a symbol's own fields beyond KiCad's standard four,
    written onto its footprint as hidden F.Fab properties after "Description", so that schematic
    parity finds them on the footprint as well (SYMBOL_FIELDS).

    Local to this project: the vendored kicad_pcb.py is not edited (tests/test_vendored.py holds
    it to wl-sync's copy). Step 9n fix round 1 first wrote this into the vendored place(), and
    R-L92 moved it here. Each field's uuid is drawn right after place()'s own last one, the same
    point in the seeded sequence as before, so the board is unchanged."""

    _DESCRIPTION_RE = re.compile(r'\t\t\(property "Description" ""\n\t\t\t\(at 0 0 ([^)]*)\)\n'
                                 r'(?:\t\t\t.*\n)*?\t\t\)')

    def place(self, *args, sym_fields: dict[str, str] | None = None, **kwargs) -> None:
        super().place(*args, **kwargs)
        if not sym_fields:
            return
        text = self.footprints_text[-1]
        m = self._DESCRIPTION_RE.search(text)
        assert m, "kicad_pcb.Board.place() no longer writes the Description property this follows"
        prot = m.group(1)
        props = "".join(
            f'\n\t\t(property "{K._escape(name)}" "{K._escape(val)}"\n'
            f'\t\t\t(at 0 0 {prot})\n'
            f'\t\t\t(layer "F.Fab")\n'
            f'\t\t\t(hide yes)\n'
            f'\t\t\t(uuid "{K.uid()}")\n'
            f'\t\t\t(effects (font (size 1 1) (thickness 0.15)))\n'
            f'\t\t)'
            for name, val in sym_fields.items())
        self.footprints_text[-1] = text[:m.end()] + props + text[m.end():]


def read_netlist(path: Path = NETLIST) -> dict[str, Comp]:
    root = _sexpr(path.read_text())
    comps: dict[str, Comp] = {}
    for c in _children(_child(root, "components"), "comp"):
        ref = _atom(c, "ref")
        sp = _child(c, "sheetpath")
        props = {_atom(p, "name"): _atom(p, "value") for p in _children(c, "property")}
        comps[ref] = Comp(ref, _atom(c, "value"), _atom(c, "footprint"),
                          _atom(sp, "names").strip("/"),
                          _atom(sp, "tstamps") + _atom(c, "tstamps"),
                          props.get("Sheetfile", ""), dnp="dnp" in props,
                          fields={k: v for k, v in props.items() if k in SYMBOL_FIELDS})
    for n in _children(_child(root, "nets"), "net"):
        name = _atom(n, "name")
        for node in _children(n, "node"):
            comps[_atom(node, "ref")].pads[_atom(node, "pin")] = name
    return comps


def read_descriptions(path: Path = NETLIST) -> dict[str, str]:
    root = _sexpr(path.read_text())
    return {_atom(c, "ref"): (_atom(c, "description") or "")
            for c in _children(_child(root, "components"), "comp")}


def with_descriptions(text: str, descs: dict[str, str]) -> str:
    """The vendored Board writes every footprint's Description as "", which DRC's schematic
    parity reports as 53 field mismatches; carry the schematic's own text instead."""
    parts = text.split("\t(footprint ")
    for i, chunk in enumerate(parts[1:], 1):
        m = _REF_RE.search(chunk)
        d = descs.get(m.group(1), "") if m else ""
        if d:
            parts[i] = chunk.replace('(property "Description" ""',
                                     f'(property "Description" "{K._escape(d)}"', 1)
    return "\t(footprint ".join(parts)


_SYM_RE = re.compile(r'\n\t\(symbol\n\t\t\(lib_id "[^"]*"\)\n\t\t\(at ([-\d.]+) ([-\d.]+)')
_REF_RE = re.compile(r'\(property "Reference" "([^"]+)"')


def schematic_positions() -> dict[str, tuple[str, float, float]]:
    """{ref: (sheet, x, y)} of each part's first unit on its sheet -- the order the schematic
    draws a stage in, which the packer keeps."""
    out = {}
    for f in sorted(SHEETS.glob("*.kicad_sch")):
        text = f.read_text()
        for m in _SYM_RE.finditer(text):
            end = text.find("\n\t)", m.end())
            r = _REF_RE.search(text, m.end(), end)
            if r and not r.group(1).startswith("#") and r.group(1) not in out:
                out[r.group(1)] = (f.stem, float(m.group(1)), float(m.group(2)))
    return out


# ---------------------------------------------------------------------------------------------
# Geometry of a placed footprint, for the placer (the tests read the written file instead).
# ---------------------------------------------------------------------------------------------
def _split(fp: str) -> tuple[str, str]:
    return tuple(fp.split(":", 1))  # type: ignore[return-value]


_PAD_SIZE_RE = re.compile(r"\(size\s+([-\d.]+)\s+([-\d.]+)\)")


_ARC_RE = re.compile(r"\((start|mid|end)\s+(-?[\d.]+)\s+(-?[\d.]+)\)")


def arc_points(arc: str, n: int = 32) -> list[tuple[float, float]]:
    """Points along an `(fp_arc (start) (mid) (end))`, through the circle the three define."""
    pt = {m.group(1): (float(m.group(2)), float(m.group(3))) for m in _ARC_RE.finditer(arc)}
    (ax, ay), (bx, by), (cx, cy) = pt["start"], pt["mid"], pt["end"]
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [pt["start"], pt["mid"], pt["end"]]
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, am, a1 = (math.atan2(y - uy, x - ux) for x, y in (pt["start"], pt["mid"], pt["end"]))
    # sweep from start to end through mid
    def ccw(a, b):
        return (b - a) % (2 * math.pi)
    sweep = ccw(a0, a1) if ccw(a0, am) <= ccw(a0, a1) else -ccw(a1, a0)
    return [(ux + r * math.cos(a0 + sweep * i / n), uy + r * math.sin(a0 + sweep * i / n))
            for i in range(n + 1)]


def local_extent(fp: str) -> tuple[float, float, float, float]:
    """The footprint's keep-clear box in its own frame: its courtyard, or (a part drawn with
    none, the net ties) its pads' copper."""
    lib, mod = _split(fp)
    cy = K.footprint_courtyard_bbox(lib, mod)
    if cy:
        # The vendored reader takes an fp_arc's start and end but not its bulge (the HC49
        # crystal's courtyard is two arcs, 2.83 mm proud of its lines): add the arc's points.
        xs, ys = [cy[0], cy[2]], [cy[1], cy[3]]
        for child in K._split_children(K.extract_footprint(lib, mod)):
            if K._child_tag(child) == "fp_arc" and "CrtYd" in child:
                for x, y in arc_points(child):
                    xs.append(x)
                    ys.append(y)
        return (min(xs), min(ys), max(xs), max(ys))
    xs, ys = [], []
    for child in K._split_children(K.extract_footprint(lib, mod)):
        if K._child_tag(child) != "pad":
            continue
        x, y, _ = K._child_at(child)
        w, h = (float(v) for v in _PAD_SIZE_RE.search(child).groups())
        xs += [x - w / 2, x + w / 2]
        ys += [y - h / 2, y + h / 2]
    return (min(xs), min(ys), max(xs), max(ys))


def placed_box(fp: str, x: float, y: float, rot: float) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = local_extent(fp)
    pts = [K.place_point(x, y, rot, a, b) for a in (x0, x1) for b in (y0, y1)]
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts))


def pad_xy(fp: str, x: float, y: float, rot: float, num: str) -> list[tuple[float, float]]:
    lib, mod = _split(fp)
    return [K.place_point(x, y, rot, lx, ly) for lx, ly, _ in K.footprint_pads(lib, mod)[num]]


def _overlap(a, b, gap=0.0) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


class Placer:
    """Holds every placement and refuses one whose keep-clear box overlaps another's or leaves
    its region. `CLEAR` is the least gap between two courtyards. Boxes are indexed on a 5 mm
    grid so that the nearest-free-spot search stays fast."""
    CLEAR = 0.25
    CELL = 5.0

    def __init__(self, comps: dict[str, Comp]):
        self.comps = comps
        self.at: dict[str, tuple[float, float, float]] = {}
        self.boxes: dict[str, tuple[float, float, float, float]] = {}
        self._grid: dict[tuple[int, int], list] = defaultdict(list)

    def _cells(self, b, pad=0.0):
        c = self.CELL
        for i in range(int((b[0] - pad) // c), int((b[2] + pad) // c) + 1):
            for j in range(int((b[1] - pad) // c), int((b[3] + pad) // c) + 1):
                yield (i, j)

    def block(self, b, tag="blocked"):
        """An area no part may enter (a mounting hole's head, a keep-out)."""
        for cell in self._cells(b):
            self._grid[cell].append((b, tag))

    def unblock(self, tag):
        for k in self._grid:
            self._grid[k] = [e for e in self._grid[k] if e[1] != tag]

    def box(self, ref, x, y, rot):
        return placed_box(self.comps[ref].footprint, x, y, rot)

    def hits(self, b, gap=None):
        gap = self.CLEAR if gap is None else gap
        out = set()
        for cell in self._cells(b, gap):
            for o, tag in self._grid.get(cell, ()):
                if _overlap(b, o, gap):
                    out.add(tag)
        return out

    def free(self, b, region=None, gap=None) -> bool:
        if region and not (region[0] - 1e-6 <= b[0] and b[2] <= region[2] + 1e-6
                           and region[1] - 1e-6 <= b[1] and b[3] <= region[3] + 1e-6):
            return False
        return not self.hits(b, gap)

    def put(self, ref, x, y, rot=0.0, *, check=True, box=None, mated=None):
        """`mated`: the one part this one is bolted to, whose courtyard it may enter."""
        assert ref in self.comps, f"{ref}: not in the netlist"
        assert ref not in self.at, f"{ref}: placed twice"
        x, y, rot = float(round(x, 3)), float(round(y, 3)), float(rot)
        b = box or self.box(ref, x, y, rot)
        if check:
            hit = self.hits(b) - {mated}
            assert not hit, f"{ref} at ({x}, {y}, {rot}) overlaps {sorted(hit)}"
            assert EDGE - 1e-6 <= b[0] and b[2] <= W - EDGE + 1e-6 and \
                EDGE - 1e-6 <= b[1] and b[3] <= H - EDGE + 1e-6, f"{ref}: off the board {b}"
        self.at[ref] = (x, y, rot)
        self.boxes[ref] = b
        self.block(b, ref)

    def unput(self, ref):
        del self.at[ref], self.boxes[ref]
        self.unblock(ref)

    def put_edge(self, ref, side, along, rot=0.0, inset=EDGE):
        """Put `ref` with its keep-clear box `inset` from the `side` edge ("left", "right",
        "top", "bottom"), its box centred on `along` in the other axis."""
        b = self.box(ref, 0, 0, rot)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if side == "left":
            self.put(ref, inset - b[0], along - cy, rot)
        elif side == "right":
            self.put(ref, W - inset - b[2], along - cy, rot)
        elif side == "top":
            self.put(ref, along - cx, BACK + inset - b[1], rot)       # from the feedthrough edge
        else:
            self.put(ref, along - cx, H - inset - b[3], rot)

    def pad(self, ref, num) -> tuple[float, float]:
        x, y, r = self.at[ref]
        return pad_xy(self.comps[ref].footprint, x, y, r, num)[0]

    def near(self, ref, tx, ty, region, rots=(0.0, 90.0), step=0.5, rmax=80.0, pad=None):
        """Put `ref` at the free spot inside `region` whose centre -- or whose pad `pad`, if
        given -- is nearest (tx, ty)."""
        tx = min(max(tx, region[0]), region[2])
        ty = min(max(ty, region[1]), region[3])
        shapes = []
        for rot in rots:
            b0 = placed_box(self.comps[ref].footprint, 0, 0, rot)
            if pad is None:
                shapes.append((rot, b0, (b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2))
            else:
                shapes.append((rot, b0, *pad_xy(self.comps[ref].footprint, 0, 0, rot, pad)[0]))
        best = None
        for ring in range(int(rmax / step) + 1):
            if best and ring * step > best[0] + step:
                break
            cands = ([(0, 0)] if ring == 0 else
                     [(i, -ring) for i in range(-ring, ring + 1)] +
                     [(i, ring) for i in range(-ring, ring + 1)] +
                     [(-ring, j) for j in range(-ring + 1, ring)] +
                     [(ring, j) for j in range(-ring + 1, ring)])
            for i, j in cands:
                for rot, b0, cx, cy in shapes:
                    x, y = tx + i * step - cx, ty + j * step - cy
                    b = (b0[0] + x, b0[1] + y, b0[2] + x, b0[3] + y)
                    if self.free(b, region):
                        d = math.hypot(i, j) * step
                        if best is None or d < best[0]:
                            best = (d, x, y, rot, b)
        assert best, f"{ref}: no free spot within {rmax} mm of ({tx:.1f}, {ty:.1f}) in {region}"
        self.put(ref, best[1], best[2], best[3])

    def slot(self, ref, region, px=10.0, py=13.0, rot=0.0):
        """Put `ref` centred in the first free cell of a regular `px` x `py` grid laid over
        `region`, row by row. Regular rows leave even channels for the passives and the routes."""
        x0, y0, x1, y1 = region
        b0 = self.box(ref, 0, 0, rot)
        cx, cy = (b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2
        ny = int((y1 - y0) // py)
        nx = int((x1 - x0) // px)
        for j in range(ny):
            for i in range(nx):
                sx, sy = x0 + (i + 0.5) * px, y0 + (j + 0.5) * py
                b = (b0[0] + sx - cx, b0[1] + sy - cy, b0[2] + sx - cx, b0[3] + sy - cy)
                if self.free(b, region, gap=1.0):
                    self.put(ref, sx - cx, sy - cy, rot)
                    return
        raise AssertionError(f"{ref}: region {region} is full")

    def shelf(self, refs, region, gap=2.0, rot=0.0):
        """Pack `refs` left to right, top to bottom, `gap` between boxes."""
        x0, y0, x1, y1 = region
        for ref in refs:
            b0 = self.box(ref, 0, 0, rot)
            w, h = b0[2] - b0[0], b0[3] - b0[1]
            done = False
            yy = y0
            while yy + h <= y1 + 1e-6 and not done:
                xx = x0
                while xx + w <= x1 + 1e-6:
                    bx = (xx, yy, xx + w, yy + h)
                    hit = [o for cell in self._cells(bx, gap) for o, _t in self._grid.get(cell, ())
                           if _overlap(bx, o, gap)]
                    if not hit:
                        self.put(ref, xx - b0[0], yy - b0[1], rot)
                        done = True
                        break
                    xx = max(xx + 0.5, max(o[2] for o in hit) + gap)
                yy += 0.5
            assert done, f"{ref}: region {region} is full"


# ---------------------------------------------------------------------------------------------
# Rule areas and tracks: the two items kicad_pcb.Board does not write.
# ---------------------------------------------------------------------------------------------
def rule_area(name: str, pts, layers, *, tracks=False, vias=False, pour=False) -> str:
    def word(ok):
        return "allowed" if ok else "not_allowed"
    body = " ".join(f"(xy {K._fmt(x)} {K._fmt(y)})" for x, y in pts)
    lay = " ".join(f'"{name}"' for name in layers)
    return (f'\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layers {lay})\n'
            f'\t\t(uuid "{K.uid()}")\n\t\t(name "{K._escape(name)}")\n\t\t(hatch edge 0.5)\n'
            f'\t\t(connect_pads (clearance 0))\n\t\t(min_thickness 0.254)\n'
            f'\t\t(filled_areas_thickness no)\n\t\t(keepout\n\t\t\t(tracks {word(tracks)})\n'
            f'\t\t\t(vias {word(vias)})\n\t\t\t(pads allowed)\n'
            f'\t\t\t(copperpour {word(pour)})\n\t\t\t(footprints allowed)\n\t\t)\n'
            f'\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
            f'\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)')


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def screw_keepout(hx: float, hy: float, steps: int = 12, r: float | None = None) -> list[tuple[float, float]]:
    """The stadium a washer of radius SCREW_KEEPOUT_R (or `r`) covers, swept +-SLOT_FLOAT in y."""
    r = SCREW_KEEPOUT_R if r is None else r
    top = [(hx + r * math.cos(math.pi + math.pi * i / steps), hy - SLOT_FLOAT + r * math.sin(math.pi + math.pi * i / steps))
           for i in range(steps + 1)]
    bot = [(hx + r * math.cos(math.pi * i / steps), hy + SLOT_FLOAT + r * math.sin(math.pi * i / steps))
           for i in range(steps + 1)]
    return [(round(x, 4), round(y, 4)) for x, y in top + bot]


def segment(board: K.Board, a, b, width: float, layer: str, net: str) -> str:
    code = board.net_code(net)
    return (f'\t(segment\n\t\t(start {K._fmt(a[0])} {K._fmt(a[1])})\n'
            f'\t\t(end {K._fmt(b[0])} {K._fmt(b[1])})\n\t\t(width {K._fmt(width)})\n'
            f'\t\t(layer "{layer}")\n\t\t(net {code})\n\t\t(uuid "{K.uid()}")\n\t)')


# ---------------------------------------------------------------------------------------------
# The placement.
# ---------------------------------------------------------------------------------------------
TO220 = ("Q8", "Q9", "Q10", "Q11", "Q15", "Q16", "Q17", "Q18")
# Mounting holes (Step 9n Part 2; fix rounds 1 and 2). The owner's mounting (2026-12-13, option A):
# a 2 mm aluminium plate on the box's ten floor posts, the board on six 6 mm M3 female-female
# standoffs (Keystone 24431) on it, each held to the plate by an M3 countersunk screw from below,
# and the board held to them by an M3 pan-head screw over an ISO 7089 washer (7.0 mm across). The
# plate is drawn by gen_juicer_plate.py from the same box table. Where a post lies under the board
# -- the three on the right-hand short wall -- the hole is on the post's axis (walls()), so the
# standoff stands straight over the post and its load goes into it: DERIVED FROM THE BOX
# table. H1, H3 and H5 stand on the plate only; H5 is over the corner post at box
# (247, 146), 2.06 mm off its axis, where the plate's countersunk screw lies flush on the post.
# EVERY HOLE IS A SLOT IN Y, 3.7 x 4.9 mm: the M3 screw has +-0.95 mm in it, +-0.9 at PCBWay's -0.1, and
# since Step 9q (ruling R-L107) the washer's courtyard, its copper keep-out and H5's bare pad all allow
# that +-0.9, where they allowed +-0.6: with no box measurement the ports' common offset is +-0.653
# (floorplan.md Sec.2.2). The slot stays sized for M3.5 so that
# PCBWay's routed fallback (3.9 x 5.1, +-0.2) still passes an M3 (fix round 2, N-3). The slots take up
# the error J4, J5 and J12 share; each connector's own difference is taken at its nut (floorplan.md
# Sec.2, the assembly order, fix round 2, I-5). No hole has a net or plating: the plate and the
# standoffs are at the box's potential, and GND may meet it only at the single point (spec Sec.7.2),
# so a keep-out on every copper layer clears the washer's swept face and the standoff's (N-4).
MOUNT_HOLES = WALLS["holes"]
MOUNT_HOLE_FP = ("wl-juicer", "MountingHole_3.7x4.9mm_SlotY")
SCREW_HEAD_R = 3.5                      # the M3 screw's ISO 7089 washer, 7.0 mm across (an M3.5 pan head is the same)
SLOT_FLOAT = 0.9                        # +-, in y: (4.9 - 0.1 - 3.0) / 2 (Step 9q; 0.6 before)
# The head's keep-clear box: 0.3 mm round it across the slot, 0.2 along it at the ends of its travel
# (the placer adds its own 0.25 courtyard clearance to both). 0.2 keeps D7, frozen 0.48 mm from
# H6's swept head, where the placer put it before the holes were slotted.
MOUNT_HOLE_KEEP = (SCREW_HEAD_R + 0.3, SCREW_HEAD_R + SLOT_FLOAT + 0.2)
# The copper keep-out round each hole (fix round 2, N-4): the washer swept +-0.9 along the slot, and
# 0.2 round it, on every copper layer. The standoff's face (5 mm hex, 5.8 across corners) is inside it.
SCREW_KEEPOUT_R = SCREW_HEAD_R + 0.2
# --apply-box's limits on the panel-wall gap (Step 9o Part B; N-2 before it). The ports' faces seat on
# the wall and the board edge stands the gap behind it. At least 1.0: a port's face may stand 0.72
# nearer the board edge than nominal (body 0.25 [A], land 0.075, pin float 0.19, outline 0.2), and the
# edge must not reach the wall first. At most 2.3 (review 1 of Part B, m-5a): the housing's front
# standoff feet span about 0.5-3.3 mm behind its face [S: scaled from AV02-3593EN's bottom view, not
# printed], so at a gap g about 3.3 - g of each front foot stands on the board: 1.6 at the nominal 1.7,
# and at least 1.0 at 2.3, which keeps the housing from sitting nose-down while it is soldered. (3.0
# until then, which counted only the front pin row, 6.35 behind the face.)
PANEL_GAP_MIN, PANEL_GAP_MAX = 1.0, 2.3
# CHASSIS's one conductor to the box (Step 9o Part B; design-review BL-39; spec Sec.7.2). H5 is plated,
# on the CHASSIS net, its bare pad clamped by the washer on top and the standoff's face below; the
# standoff (Keystone 24431, aluminium, Iridite: conductive), its countersunk screw, the plate (bare or
# chromate) and the plate's screws into the box's posts carry it to the box. The other five holes stay
# unplated with no net, so the box meets CHASSIS at H5 alone and GND only through R13/C22.
BOND_HOLE = "H5"
BOND_HOLE_FP = ("wl-juicer", "MountingHole_3.7x4.9mm_SlotY_PlatedBond")
BOND_AREA = "H5 bond: CHASSIS only (BL-39)"
BOND_KEEPOUT_R = SCREW_HEAD_R + 0.6     # the bond pad's 7.1 x 8.9 oval and 0.55 round it, swept as the washer
REFREEZE_REFUSED = ("--refreeze refused, for good (Step 9o Part B): it re-ran the placer, which re-anneals "
                    "every part and would undo the frozen placement. Move parts by hand in KiCad and run "
                    "--freeze-from-board; take parts new to the netlist in with --place-new")
# Three global fiducials on F.Cu for PCBWay's assembled board (kicad-happy:kicad FD-001: an SMT
# line wants three, non-collinear, near the corners). 1 mm copper, 2 mm mask opening.
FIDUCIALS = {"FID1": (W - 4.5, 12.0), "FID2": (4.5, H - 12.0), "FID3": (100.0, H - 4.0)}


# Q12 on HS1, Q19 on HS2 (review 1, C-1). The stack from the heatsink's web outwards: the web's
# face is 0.785 mm below the footprint's centre line (Boyd 5310xx/5311xx's extrusion, the stock
# footprint's outline), the Sil-Pad 900S is 0.23 mm, and the lead row stands J(1) = 2.41-2.92 mm
# in front of the tab's back (Vishay TO-220AB, doc 66542; its middle is used, and the leads
# take up the +-0.26 mm). KiCad's TO-220 outline draws 3.15 mm there, so its tab overlaps the web
# by 0.25 mm on F.Fab; the part does not.
WEB_FACE = 0.785
SIL_PAD = 0.23
TAB_TO_LEAD = (2.41 + 2.92) / 2


# The placer that made the Step 9n placement (place_all, assign_logic, pack_rest) was removed in
# Step 9o Part B: --refreeze is refused for good, because it re-anneals every part. It is in git at
# 3edcce1 (hardware/gen/gen_juicer_pcb.py) for the record.


# A select header's shunt is parked on pin 1 alone for the bypass (Step 9n fix round 1): its other
# socket then hangs beyond pin 1, in line with the header. That spot -- the PARKING SITE -- is kept
# clear of every part (Part 1 re-review, N2): from the header's own end to SHUNT_REACH past pin 1's
# centre, SHUNT_HALF to each side. Wuerth 60900213421: 2.54 pitch, body 5.08 x 2.5 [A: the jumper
# family's drawing was not read], so its far end is 2.54 + 1.27 = 3.81 mm past pin 1, and 0.25 more.
SHUNT_REACH, SHUNT_HALF = 4.06, 1.5


def _site(fp: str, x: float, y: float, rot: float) -> tuple[float, float, float, float]:
    (x1, y1), (x2, y2) = pad_xy(fp, x, y, rot, "1")[0], pad_xy(fp, x, y, rot, "2")[0]
    ux, uy = (x1 - x2) / 2.54, (y1 - y2) / 2.54          # from pin 2 toward pin 1, unit length
    near = (x1 + ux * 1.27, y1 + uy * 1.27)
    far = (x1 + ux * SHUNT_REACH, y1 + uy * SHUNT_REACH)
    hx, hy = abs(uy) * SHUNT_HALF, abs(ux) * SHUNT_HALF
    return (round(min(near[0], far[0]) - hx, 3), round(min(near[1], far[1]) - hy, 3),
            round(max(near[0], far[0]) + hx, 3), round(max(near[1], far[1]) + hy, 3))


def parking_site(P: Placer, j: str) -> tuple[float, float, float, float]:
    return _site(P.comps[j].footprint, *P.at[j])


FROZEN = ROOT / "hardware" / "juicer" / "placement-frozen.json"


class Refused(SystemExit):
    """The generator will not do what was asked; the message says why and what to do instead."""


def _ref_key(r: str):
    return (re.match(r"[A-Z]+", r).group(), int(re.search(r"\d+", r).group()))


def read_frozen(path: Path = FROZEN) -> dict:
    """{"enclosure": the table the placement was frozen with, "parts": {ref: (x, y, rot, side)}}."""
    d = json.loads(path.read_text())
    parts = {}
    for r, v in d["parts"].items():
        assert len(v) == 4 and v[3] in ("F", "B"), f"{r}: {v} is not [x, y, rotation, side]"
        parts[r] = (float(v[0]), float(v[1]), float(v[2]), v[3])
    return {"enclosure": d["enclosure"], "parts": parts}


def write_frozen(parts: dict, enclosure: dict, how: str, path: Path = FROZEN) -> None:
    body = ",\n".join(f'    "{r}": [{K._fmt(v[0])}, {K._fmt(v[1])}, {K._fmt(v[2] % 360)}, "{v[3]}"]'
                      for r, v in sorted(parts.items(), key=lambda kv: _ref_key(kv[0])))
    enc = json.dumps(enclosure, separators=(", ", ": "))
    path.write_text('{\n  "about": "The committed placement of hardware/juicer/juicer.kicad_pcb: ref -> [x, y, '
                    'rotation, side], mm and degrees, side F or B. gen_juicer_pcb.py places every part from '
                    'here and runs no placer, so a regeneration cannot move a part. \\"enclosure\\" is the '
                    'box table (enclosure.json) the placement was made for; a plain run refuses if the table '
                    'has changed since (use --apply-box). Rewrite it only with --freeze-from-board, '
                    '--apply-box or --place-new (the module docstring); --refreeze is refused.",\n'
                    f'  "written_by": "{how}",\n  "enclosure": {enc},\n  "parts": {{\n{body}\n  }}\n}}\n')


def _footprints(text: str):
    """(ref, x, y, rot, side, block) for every footprint in a board file, as KiCad or this
    generator writes it."""
    i = 0
    while True:
        i = text.find("\n\t(footprint ", i)
        if i < 0:
            return
        block = K._find_balanced(text, i + 2)
        i += 2 + len(block)
        at = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)", block)
        layer = re.search(r'\n\t\t\(layer "([FB])\.Cu"\)', block)
        ref = re.search(r'\(property "Reference" "([^"]+)"', block)
        if at and layer and ref:
            yield (ref.group(1), float(at.group(1)), float(at.group(2)), float(at.group(3) or 0.0),
                   layer.group(1), block)


def board_positions(path: Path = OUT) -> dict[str, tuple[float, float, float, str]]:
    """{ref: (x, y, rot, side)} of every footprint on a board file (a hand-edited board)."""
    return {r: (x, y, rot % 360, s) for r, x, y, rot, s, _ in _footprints(path.read_text())}


def panel_row(E: dict, frozen_parts: dict) -> dict:
    """The panel row's places for the box table E: each part keeps its frozen x (the cut-out is
    drilled where the part is) and takes the y at which it seats on E's wall."""
    want = walls(E)["panel"]
    return {j: (frozen_parts[j][0], want[j][1], frozen_parts[j][2], frozen_parts[j][3]) for j in PANEL_ROW}


def check_frozen(comps: dict, frozen: dict, E: dict) -> None:
    """A plain (frozen) run places only from the file, so the file must agree with the netlist, the
    box table and this generator. Each refusal says what to do."""
    parts = frozen["parts"]
    missing = set(comps) - set(parts)
    extra = set(parts) - set(comps)
    if missing or extra:
        raise Refused(f"the frozen placement does not match the netlist: not frozen {sorted(missing)}, "
                      f"frozen but gone {sorted(extra)}. Place the new parts by hand in KiCad and run "
                      f"--freeze-from-board (or, for parts new to the netlist, --place-new)")
    old = frozen["enclosure"]
    if old != E:
        changed = sorted(k for k in set(E) | set(old) if E.get(k) != old.get(k))
        what = ", ".join(f"{k} {old.get(k)} -> {E.get(k)}" for k in changed)
        raise Refused(f"the box table (enclosure.json) has changed since the placement was frozen: {what}. "
                      f"Run --apply-box: it moves the ST ports and the holes to the new figures and "
                      f"nothing else, and redraws the plate")
    back = sorted(r for r, v in parts.items() if v[3] != "F")
    if back:
        raise Refused(f"{back} are on the back (B.Cu) in placement-frozen.json. This generator writes "
                      f"front-side parts only, so it would put them back on the front: the board is the "
                      f"owner's now. Keep editing it in KiCad and do not regenerate it (floorplan.md, "
                      f"'Hand edits')")
    want = panel_row(E, parts)
    off = [f"{j} at y {parts[j][1]} rotation {parts[j][2]}, the wall wants y {want[j][1]} rotation {ST_ROT}"
           for j in PANEL_ROW if abs(parts[j][1] - want[j][1]) > 1e-3 or parts[j][2] % 360 != ST_ROT]
    if off:
        raise Refused(f"the ST ports do not seat on the table's wall: {'; '.join(off)}. "
                      f"Move them by hand in KiCad, or run --apply-box")


def _box_faults(E: dict, P: "Placer", moved_rows: dict, old_E: dict) -> list[str]:
    """What stops the table E from taking the placement in P: the panel gap outside its limits, the
    right gap, a part within EDGE of the feedthrough edge, a moved port or hole landing on a part."""
    w = walls(E)
    trouble = []
    if w["panel_gap"] < PANEL_GAP_MIN - 1e-9:
        trouble.append(f"the board edge would be {w['panel_gap']} mm from the panel wall (at least "
                       f"{PANEL_GAP_MIN}): change board_origin, which moves the board on its posts")
    if w["panel_gap"] > PANEL_GAP_MAX + 1e-9:
        trouble.append(f"the board edge would be {w['panel_gap']} mm from the panel wall (at most "
                       f"{PANEL_GAP_MAX}): change board_origin, which moves the board on its posts, "
                       f"towards the wall")
    if w["right_gap"] < 0.5:
        trouble.append(f"the board's right edge is {w['right_gap']} mm from the short wall (at least 0.5)")
    behind = sorted((r for r, bx in P.boxes.items() if bx[1] < w["back"] + EDGE - 1e-6), key=_ref_key)
    if behind:
        trouble.append(f"{behind} would lie within {EDGE} mm of the feedthrough edge at y {w['back']}")
    for j, moved in moved_rows.items():
        if moved:
            hit = P.hits(P.boxes[j], gap=0.0) - {j}
            if hit:
                trouble.append(f"{j} at y {P.at[j][1]} would overlap {sorted(hit)}")
    old_holes = walls(old_E)["holes"]
    kx, ky = MOUNT_HOLE_KEEP
    for h, (hx, hy) in w["holes"].items():
        if (hx, hy) != old_holes.get(h):
            hit = P.hits((hx - kx, hy - ky, hx + kx, hy + ky), gap=0.0)
            if hit:
                trouble.append(f"{h} at ({hx}, {hy}) would land on {sorted(hit)}")
    return trouble


def apply_box(comps: dict, frozen: dict, E: dict) -> dict:
    """--apply-box (review 1, I-2; Step 9o Part B): take a changed box table into a frozen placement
    WITHOUT running a placer. Only the panel row moves -- each ST port to where its face seats on the
    new wall, x and rotation kept -- and the holes H1 (with the depth) and H2/H4/H6 (with the posts).
    The plate follows (main()). Every other part keeps its frozen place. Refuses, saying what to move
    by hand, if a moved port or hole would land on another part or the board would no longer fit."""
    parts = dict(frozen["parts"])
    missing, extra = set(comps) - set(parts), set(parts) - set(comps)
    if missing or extra:
        raise Refused(f"the frozen placement does not match the netlist ({sorted(missing)}, "
                      f"{sorted(extra)}): settle that first")
    parts.update(panel_row(E, parts))
    P, _ = place_frozen(comps, parts)
    trouble = _box_faults(E, P, {j: parts[j][:2] != frozen["parts"][j][:2] for j in PANEL_ROW},
                          frozen["enclosure"])
    if trouble:
        raise Refused("--apply-box refused, nothing written: " + "; ".join(trouble)
                      + ". Move the parts by hand in KiCad, --freeze-from-board, then run --apply-box again")
    return {"enclosure": E, "parts": parts}


# STEP 9o PART B: the scoped placement (--place-new). It places the parts the netlist has and the
# frozen file does not, and moves only the parts named in PART_B_MOVES, once each; every other frozen part stays
# exactly where it is, and nothing is annealed. Each new part goes to an explicit place or to the
# nearest free spot to the pad it serves (Placer.near), with every frozen part, hole and fiducial
# blocked. The places are the floorplan's (floorplan.md Sec.2 and Sec.4); test_placement.py holds each rule.
PART_B_MOVES = {
    # R13/C22 (GND to CHASSIS, the single point) beside H5, the CHASSIS bond (BL-39): they stood
    # 55 mm from it on the retired CHASSIS island. R19, REWARD_IN_RAW's pull-up, beside U204's filter
    # (floorplan Part B item 5): it stood 24 mm from the receiver's output.
    "R13": ("near-hole", "2"), "C22": ("near-hole", "2"), "R19": (153.4, 126.0, 270.0),
}
# Review 1 of Part B, I-2: each move is ONE-SHOT. It applies only while its part still stands where the
# Step 9o Part A board (1274040) had it; once moved -- by --place-new, or by hand and --freeze-from-board --
# the part is frozen like any other, and --place-new refuses to move it.
PART_B_MOVES_FROM = {"R13": (119.5, 114.5, 270.0, "F"), "C22": (123.5, 114.5, 270.0, "F"),
                     "R19": (158.365, 108.75, 0.0, "F")}
PART_B_REGION = (100.0, 108.0, W - EDGE, 128.5)     # behind the port row: y < its rear courtyard
STEP_9P_REGION = (95.0, 30.0, 165.0, 105.0)         # the sequencer's logic field round U25-U37
STEP_9T_REGION = (20.0, 25.0, 165.0, 140.0)         # the whole logic field: each part goes nearest its pin
PART_B_PLACES = [
    # (ref, explicit (x, y, rot) or (target ref, target pad, own pad, region or None, rotations))
    ("C208", (158.0, 127.75, 180.0)),                 # U204's 100 nF, pin 2 to pin 3, behind the body
    ("R218", (155.4, 126.0, 90.0)),                   # the lit-width filter's R, at U204's output
    ("U205", ("R218", "2", "1", (140.0, 108.0, W - EDGE, 128.5), (0.0, 90.0, 180.0, 270.0))),
    ("C214", ("U205", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),   # the filter's C, at U205's input
    ("C209", ("U205", "14", "1", None, (0.0, 90.0, 180.0, 270.0))),  # U205's 100 nF
    ("Q201", ("U206", "3", "3", None, (0.0, 90.0, 180.0, 270.0))),   # the witness LED's switch
    ("R213", ("U206", "2", "2", None, (0.0, 180.0, 90.0, 270.0))),   # its 43 R, off the anode copper
    ("R214", ("Q201", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("C211", ("R213", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("C210", ("R213", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("Q202", ("U207", "3", "3", None, (0.0, 90.0, 180.0, 270.0))),   # the status LED's switch
    ("R215", ("U207", "2", "2", None, (0.0, 180.0, 90.0, 270.0))),
    ("R216", ("Q202", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("C213", ("R215", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("C212", ("R215", "1", "1", None, (0.0, 90.0, 180.0, 270.0))),
    ("R217", ("Q202", "1", "2", None, (0.0, 90.0, 180.0, 270.0))),   # STATUS_TX_MCU's pull-up
    # STEP 9p (BL-45): the stall hold, U208 (SN74LVC2G08, SM8), at U26's ARM_GATE_X output side, which
    # it now drives, and its own 100 nF at its VCC pin. Placed in the logic field, nothing moved.
    ("U208", ("U26", "8", "7", STEP_9P_REGION, (0.0, 90.0, 180.0, 270.0))),
    ("C215", ("U208", "8", "1", STEP_9P_REGION, (0.0, 90.0, 180.0, 270.0))),
    # STEP 9t fix round 2 (R-L111): the request hold-off. U209 (SN74LVC1G08, SOT-23-5) between U20 and U19,
    # whose pins it joins (Step 9q: at its first place, (86.75, 94), its nets were three times as long);
    # its 100 nF at pin 5; U20 unit 2's timing R and C at U20; the dose start's R and C at U30's input.
    # Nothing moved.
    ("U209", (57.113, 118.91, 270.0)),
    ("C217", (60.563, 120.048, 0.0)),                  # its 100 nF, 1.7 mm from pin 5
    ("C216", ("U20", "7", "2", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    ("R219", ("U20", "7", "1", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    ("C218", ("U30", "9", "1", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    ("R220", ("U30", "9", "2", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    # STEP 9t fix round 3 (R-L113): the request tap's 1k at U56's PA8, and REWARD_IN's 100k at U50.6
    ("R221", ("U56", "28", "2", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    ("R222", ("U50", "6", "1", STEP_9T_REGION, (0.0, 90.0, 180.0, 270.0))),
    # STEP 9t fix round 5: the motor cut-off, inside the motor corner (spec Sec.7 rule 5), checked against
    # Step 9q's routed board 2d8f157; R223 at Q203's gate, so an open gate track leaves the cut-off off
    ("Q203", (81.25, 37.0, 0.0)),
    ("R223", (81.75, 33.35, 90.0)),
]
BOND_PART_REGION = (160.0, 112.0, W - EDGE, H - EDGE)


def place_new(comps: dict, frozen: dict, E: dict) -> tuple[dict, list[str]]:
    """--place-new: (the new frozen parts, what moved). Drops the RETIRED parts from the file,
    places the ports and every part missing from the file, and makes each move in PART_B_MOVES whose
    part still stands at its PART_B_MOVES_FROM place (one-shot). Refuses if there is nothing to place,
    if the box table E differs from the one the placement was frozen for (run --apply-box first),
    if any other frozen part would move, or if a part will not fit."""
    old = frozen["parts"]
    new_refs = sorted(set(comps) - set(old), key=_ref_key)
    if not new_refs:
        raise Refused("--place-new refused: every part in the netlist is already frozen. Move parts by "
                      "hand in KiCad and run --freeze-from-board")
    moves = {r: how for r, how in PART_B_MOVES.items()          # one-shot (review 1, I-2)
             if r in comps and r in old and not _differs(old[r], PART_B_MOVES_FROM[r])}
    if frozen["enclosure"] != E:                   # re-review 1, R2-m1: never take a new table in silently
        was = frozen["enclosure"]
        changed = sorted(k for k in set(E) | set(was) if E.get(k) != was.get(k))
        raise Refused("--place-new refused, nothing written: the box table (enclosure.json) has changed "
                      "since the placement was frozen (" + ", ".join(f"{k} {was.get(k)} -> {E.get(k)}"
                      for k in changed) + "). Run --apply-box first: it moves the ST ports and the holes")
    keep = {r: v for r, v in old.items() if r in comps and r not in moves}
    P = Placer(comps)
    for r, (x, y, rot, _s) in keep.items():
        P.put(r, x, y, rot, check=False)
    kx, ky = MOUNT_HOLE_KEEP
    w = walls(E)
    for h, (hx, hy) in w["holes"].items():
        P.block((hx - kx, hy - ky, hx + kx, hy + ky), h)
    for f, (fx, fy) in FIDUCIALS.items():
        P.block((fx - 1.5, fy - 1.5, fx + 1.5, fy + 1.5), f)
    for u, (x, y, rot) in w["panel"].items():
        if u in comps and u not in keep:
            b = P.box(u, x, y, rot)
            hit = P.hits(b)
            if hit:
                raise Refused(f"--place-new refused: {u} at ({x}, {y}) would overlap {sorted(hit)}")
            P.put(u, x, y, rot, check=False)
    for ref, how in moves.items():                   # the explicit moves first: the places use them
        if how[0] != "near-hole":
            P.put(ref, *how)
    for ref, how in PART_B_PLACES:
        if ref not in comps or ref in P.at:
            continue
        if len(how) == 3 and not isinstance(how[0], str):
            P.put(ref, *how)
        else:
            t_ref, t_pad, own, region, rots = how
            P.near(ref, *P.pad(t_ref, t_pad), region or PART_B_REGION, rots=rots, pad=own)
    hx, hy = w["holes"][BOND_HOLE]
    for ref, how in moves.items():
        if how[0] == "near-hole":
            P.near(ref, hx, hy - 7.0, BOND_PART_REGION, rots=(0.0, 90.0), pad=how[1])
    left = sorted(set(comps) - set(P.at), key=_ref_key)
    if left:
        raise Refused(f"--place-new refused: no place written for {left} (PART_B_PLACES)")
    parts = {r: (*P.at[r], "F") for r in P.at}
    unasked = sorted((r for r in old if r in comps and r not in moves
                      and _differs(old[r], parts[r])), key=_ref_key)
    if unasked:
        raise Refused(f"--place-new refused: it would move {unasked}, which it was not asked to move")
    trouble = _box_faults(E, P, {j: True for j in PANEL_ROW if j in comps}, frozen["enclosure"])
    if trouble:
        raise Refused("--place-new refused, nothing written: " + "; ".join(trouble))
    moved = [f"{r} {tuple(old[r][:3])} -> {parts[r][:3]}" for r in moves if _differs(old[r], parts[r])]
    dropped = sorted((r for r in old if r not in comps), key=_ref_key)
    return parts, [f"placed {len(new_refs)} new parts: {', '.join(new_refs)}",
                   f"moved (PART_B_MOVES): {'; '.join(moved) or 'none'}",
                   f"dropped from the file (retired): {len(dropped)} parts"]


def _blocks(text: str, tag: str):
    i = 0
    key = f"\n\t({tag}"
    while True:
        i = text.find(key, i)
        if i < 0:
            return
        if text[i + len(key)] in " \n":
            block = K._find_balanced(text, i + 2)
            yield block
            i += 2 + len(block)
        else:
            i += len(key)


def _differs(a, b) -> bool:
    """Two (x, y, rot, side) places differ: by more than 1 um, a rotation, or a side."""
    d = (a[2] - b[2]) % 360
    return abs(a[0] - b[0]) > 1e-3 or abs(a[1] - b[1]) > 1e-3 or min(d, 360 - d) > 1e-3 or a[3] != b[3]


def _seg_key(block: str):
    s = re.search(r"\(start ([-\d.]+) ([-\d.]+)\)", block)
    e = re.search(r"\(end ([-\d.]+) ([-\d.]+)\)", block)
    layer = re.search(r'\(layer "([^"]+)"\)', block)
    pts = sorted([(round(float(s[1]), 3), round(float(s[2]), 3)), (round(float(e[1]), 3), round(float(e[2]), 3))])
    return (tuple(pts), layer[1] if layer else "")


GRAPHICS = ("gr_line", "gr_rect", "gr_circle", "gr_arc", "gr_poly", "gr_curve", "gr_text",
            "gr_text_box", "dimension", "image", "group", "target")


_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+')


def _norm_graphic(blk: str) -> str:
    """One graphic item as KiCad means it, not as it is spelled (fix round 4, N-6): KiCad's own
    save writes `(fill no)` for `(fill none)`, breaks lists over lines, and drops trailing zeros
    (`1.0` -> `1`, `63.13799999999999` -> `63.138`). So compare tokens, numbers rounded to 4
    places, with the uuid dropped."""
    toks = _TOKEN.findall(re.sub(r'\(uuid "[^"]*"\)', "", blk))
    out = []
    for i, tok in enumerate(toks):
        if tok == "none" and i and toks[i - 1] == "fill":
            tok = "no"
        elif re.fullmatch(r"-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?", tok):
            tok = f"{round(float(tok), 4):g}"
        out.append(tok)
    return " ".join(out).replace("( ", "(").replace(" )", ")")


def _graphics(text: str) -> dict[str, list[str]]:
    """Board-level graphics by layer, each normalised by _norm_graphic (a group's members are
    listed by uuid, which it drops)."""
    out: dict[str, list[str]] = {}
    for tag in GRAPHICS:
        for blk in _blocks(text, tag):
            layer = re.search(r'\(layer "([^"]+)"', blk)
            out.setdefault(layer[1] if layer else "", []).append(_norm_graphic(blk))
    return out


def foreign_work(old_text: str, frozen: dict, comps: dict, new_zone_names: set[str],
                 new_text: str | None = None) -> list[str]:
    """What a regeneration would destroy on the board file `old_text` that this generator did not
    write (review 1, I-1): tracks other than the two tie tracks it draws for the frozen placement,
    any via, any zone it does not write or any filled zone, and any part that stands elsewhere
    than the frozen file says (a hand move not yet taken in with --freeze-from-board). Fix round 2,
    N-1: also a mounting hole or fiducial moved, turned, flipped or deleted against where the
    generator puts it for the frozen file's box table, and graphics it did not draw -- compared
    with `new_text`, the board about to be written: an outline other than its one polygon, and on
    every other layer any item beyond its own (on Dwgs.User, whose text follows the box, by count)."""
    lost = []
    want = {**walls(frozen["enclosure"])["holes"], **FIDUCIALS}
    seen = {}
    for r, x, y, rot, side, _ in _footprints(old_text):
        if r in want:
            seen[r] = (x, y, rot, side)
    off = sorted(r for r in want if r not in seen or _differs((*want[r], 0.0, "F"), seen[r]))
    if off:
        lost.append(f"holes or fiducials moved, flipped or deleted by hand: {', '.join(off)}")
    if new_text is not None:
        old_g, new_g = _graphics(old_text), _graphics(new_text)
        extra = 0
        for layer, items in old_g.items():
            mine = new_g.get(layer, [])
            if layer == "Edge.Cuts":
                extra += max(0, len(items) - 1) + sum(1 for i in items if not i.startswith("(gr_poly"))
            elif layer == "Dwgs.User":
                extra += max(0, len(items) - len(mine))
            else:
                pool = list(mine)
                for i in items:
                    if i in pool:
                        pool.remove(i)
                    else:
                        extra += 1
        if extra:
            lost.append(f"{extra} graphic items this generator did not draw (silkscreen, outline or other)")
    # Step 9q: the copper recorded in routing.json is this generator's to write again; any other is not.
    rec = R.read_routing()
    tracks, vias, _ = read_copper(old_text)
    known_t, known_v = {_track_key(q) for q in rec["tracks"]}, {_via_key(q) for q in rec["vias"]}
    own = {_seg_key(f"(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (layer \"F.Cu\"))")
           for a, b in retired_tie_tracks(frozen["parts"]).values()}
    n = sum(1 for blk, q in zip(_blocks(old_text, "segment"), tracks)
            if _track_key(q) not in known_t and _seg_key(blk) not in own)
    if n:
        lost.append(f"{n} track segments")
    n = sum(1 for _ in _blocks(old_text, "arc"))
    if n:
        lost.append(f"{n} track arcs")
    n = sum(1 for q in vias if _via_key(q) not in known_v)
    if n:
        lost.append(f"{n} vias")
    for blk in _blocks(old_text, "zone"):
        name = re.search(r'\(name "([^"]*)"\)', blk)
        name = name[1] if name else ""
        if name not in new_zone_names and name not in RETIRED_ZONES:
            lost.append(f"zone '{name or 'unnamed'}'")
    moved = []
    for r, x, y, rot, side, _ in _footprints(old_text):
        f = frozen["parts"].get(r)
        if f and _differs(f, (x, y, rot, side)):
            moved.append(r)
    if moved:
        lost.append(f"hand moves not taken into placement-frozen.json: {', '.join(sorted(moved, key=_ref_key))}")
    return lost


# STEP 9o PART A: what the Step 9n generator drew for the retired parts. A board that carries
# exactly these is carrying this generator's own earlier work, not the owner's, so a regeneration
# may drop it (foreign_work()).
RETIRED_ZONES = frozenset({"U6 isolation gap (R-L60)", "U9 isolation gap (R-L60)",
                           "U57 between pin rows (ISO-KO)",
                           "GND_ISO island: inner planes cut back 8 mm (ISO-KO)",
                           "GND_ISO island: no pour within 8 mm (ISO-KO)", "cable side",
                           "H5 washer and standoff: no copper (N-4)"})   # H5 is the bond hole since Part B
NET_TIE_FP = "NetTie:NetTie-2_SMD_Pad2.0mm"
BNC_FP = "wl-juicer:BNC_Cinch_VBM511-1502_RightAngle_Bulkhead"


def retired_tie_tracks(parts: dict) -> dict:
    """The two tie tracks the Step 9n generator drew (NT1 -> J4's, NT2 -> J5's nearest shell pad),
    from the frozen places of those retired parts."""
    out = {}
    for nt, j in (("NT1", "J4"), ("NT2", "J5")):
        if nt in parts and j in parts:
            a = pad_xy(NET_TIE_FP, *parts[nt][:3], "2")[0]
            shells = pad_xy(BNC_FP, *parts[j][:3], "2")
            out[nt] = (a, min(shells, key=lambda q: math.hypot(q[0] - a[0], q[1] - a[1])))
    return out


def place_frozen(comps: dict[str, Comp], parts: dict) -> tuple[Placer, dict]:
    P = Placer(comps)
    for ref, (x, y, rot, _side) in parts.items():
        if ref not in comps:
            continue
        P.put(ref, float(x), float(y), float(rot), check=False)
    return P, {}


# The witness and status LEDs' anode copper (Step 9o Part A fix round 1, review I-4; AV02-0176EN
# p.10 note 2: "pins 2, 6 and 7 are electrically connected to the header. To minimize the thermal
# resistance, the anode trace should be made as large as is consistent with good RF circuit design").
# A solid-connected zone on the anode net on BOTH outer layers under the port's whole body -- the
# body's 12.7 x 12.7 less the part over the panel gap, to 0.6 from the board edge -- which carries the
# three anode pins. R213/R215 (the 43 R, about 0.33 W) stand off it: their heat is not the LED's.
ANODE_NETS = {"U206": "WIT_LED_A", "U207": "STAT_LED_A"}
ANODE_LAYERS = ("F.Cu", "B.Cu")


def anode_area(x: float, y: float) -> list[tuple[float, float]]:
    """The anode zone under a port anchored at (x, y), rotation 270: its body's footprint on the board."""
    return rect(round(x - 6.35, 3), round(y - 3.81, 3), round(x + 6.35, 3), round(H - EDGE, 3))


def copper_zone(board: K.Board, name: str, net: str, pts, layers, priority: int = 1,
                solid: bool = True, fills: dict | None = None) -> str:
    """A copper zone on `net`: pads connected solid (KiCad's 'yes') or by thermal spokes, and with KiCad's
    own fill replayed from routing-fill.json (Step 9q)."""
    filled = "".join(
        f'\n\t\t(filled_polygon\n\t\t\t(layer "{l}")\n\t\t\t(pts\n\t\t\t\t'
        + " ".join(f"(xy {K._fmt(x)} {K._fmt(y)})" for x, y in poly) + "\n\t\t\t)\n\t\t)"
        for l in layers for poly in (fills or {}).get(name, {}).get(l, []))
    pads = "connect_pads yes" if solid else "connect_pads"
    body = " ".join(f"(xy {K._fmt(x)} {K._fmt(y)})" for x, y in pts)
    lay = " ".join(f'"{n}"' for n in layers)
    return (f'\t(zone\n\t\t(net {board.net_code(net)})\n\t\t(net_name "{net}")\n\t\t(layers {lay})\n'
            f'\t\t(uuid "{K.uid()}")\n\t\t(name "{K._escape(name)}")\n\t\t(hatch edge 0.5)\n'
            f'\t\t(priority {priority})\n\t\t({pads}\n\t\t\t(clearance 0.2)\n\t\t)\n'
            f'\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.4)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t){filled}\n\t)')


def via(board: K.Board, net: str, x: float, y: float, size: float, drill: float) -> str:
    return (f'\t(via\n\t\t(at {K._fmt(x)} {K._fmt(y)})\n\t\t(size {K._fmt(size)})\n'
            f'\t\t(drill {K._fmt(drill)})\n\t\t(layers "F.Cu" "B.Cu")\n'
            f'\t\t(net {board.net_code(net)})\n\t\t(uuid "{K.uid()}")\n\t)')


def routing_key(comps: dict, at: dict) -> str:
    """The netlist and every part's and hole's place: what the routed copper was laid for (Step 9q)."""
    pads = [(r, n, net) for r, c in comps.items() for n, net in dict(c.pads).items()]
    return R.routing_key(pads, {**{r: at[r][:3] for r in comps}, **MOUNT_HOLES, **FIDUCIALS})


def check_routing(routing: dict, comps: dict, at: dict) -> None:
    """routing.json is replayed only onto the netlist and placement it was routed for."""
    if (routing["tracks"] or routing["vias"]) and routing["key"] != routing_key(comps, at):
        raise Refused("the netlist or a part's place has changed since the board was routed, so "
                      "hardware/juicer/routing.json does not fit it: route it again (hardware/gen/route_juicer.py), "
                      "or --force to write the board without its routed copper")


def read_copper(text: str) -> tuple[list, list, dict]:
    """The tracks, vias and zone fills on a board file, as routing.json and routing-fill.json hold them.
    KiCad 10 names a net on each item; this generator writes its code: both are read."""
    names = {m[1]: m[2] for m in re.finditer(r'\n\t\(net (\d+) "([^"]*)"\)', text)}

    def net(blk):
        m = re.search(r'\(net (?:(\d+)|"([^"]*)")\)', blk)
        return names[m[1]] if m[1] else m[2]

    def num(blk, tag):
        return [round(float(v), 4) for v in re.search(rf"\({tag} ([-\d. ]+)\)", blk)[1].split()]
    tracks, vias, fills = [], [], {}
    for blk in _blocks(text, "segment"):
        tracks.append([net(blk), re.search(r'\(layer "([^"]+)"\)', blk)[1], num(blk, "width")[0],
                       *num(blk, "start"), *num(blk, "end")])
    for blk in _blocks(text, "via"):
        vias.append([net(blk), *num(blk, "at"), num(blk, "size")[0], num(blk, "drill")[0]])
    for blk in _blocks(text, "zone"):
        name = re.search(r'\(name "([^"]*)"\)', blk)
        for m in re.finditer(r'\(filled_polygon', blk):
            sub = K._find_balanced(blk, m.start())
            lay = re.search(r'\(layer "([^"]+)"\)', sub)[1]
            # to KiCad's own nm: at 4 decimals an outline's slit may cross itself, and a hole in the pour is copper
            pts = [[round(float(x), 6), round(float(y), 6)] for x, y in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", sub)]
            fills.setdefault(name[1] if name else "", {}).setdefault(lay, []).append(pts)
    return tracks, vias, fills


def _track_key(t) -> tuple:
    return (t[0], t[1], round(t[2], 3), *sorted([(round(t[3], 3), round(t[4], 3)), (round(t[5], 3), round(t[6], 3))]))


def _via_key(v) -> tuple:
    return (v[0], *(round(q, 3) for q in v[1:]))


def build(mode: str = "frozen", frozen: dict | None = None, routed: bool = True) -> tuple[K.Board, Placer, dict]:
    """Every part from placement-frozen.json (or `frozen`), and the routed copper from routing.json. There is no other mode: the placer was
    removed in Step 9o Part B (--refreeze is refused for good)."""
    K.seed_uuids("juicer")
    comps = read_netlist()
    if mode != "frozen":
        raise Refused(REFREEZE_REFUSED)
    frozen = read_frozen() if frozen is None else frozen
    check_frozen(comps, frozen, ENCLOSURE)
    P, notes = place_frozen(comps, frozen["parts"])
    routing, fills = (R.read_routing(), R.read_fills()) if routed else ({"tracks": [], "vias": []}, {})
    check_routing(routing, comps, P.at)
    missing = set(comps) - set(P.at)
    assert not missing, f"unplaced: {sorted(missing)}"

    board = Board(project="juicer", width=W, height=H, sch_filename="juicer.kicad_sch",
                  copper_layers=4, stackup=STACKUP)
    for ref in sorted(P.at, key=lambda r: (re.match(r"[A-Z]+", r).group(), int(re.search(r"\d+", r).group()))):
        c = comps[ref]
        x, y, rot = P.at[ref]
        lib, mod = _split(c.footprint)
        b = P.boxes[ref]
        ref_at = None
        if b[1] < BACK + 3.0:       # a part on the top edge: its reference below its body
            ref_at = ((b[0] + b[2]) / 2, b[3] + 1.2)
        elif ref in PANEL_ROW:      # a port: its reference behind its body, clear of the edge
            ref_at = ((b[0] + b[2]) / 2, b[1] - 0.9)
        ref_at = LABEL_AT.get(ref, ref_at)
        board.place(lib, mod, ref, c.value, x, y, rot, pad_nets=dict(c.pads),
                    sch_path=c.path, sheetname=c.sheet, sheetfile=c.sheetfile,
                    ref_at=ref_at, dnp=c.dnp, sym_fields=c.fields)
    for name, (fx, fy) in FIDUCIALS.items():
        board.place("Fiducial", "Fiducial_1mm_Mask2mm", name, "Fiducial", fx, fy, 0,
                    board_only=True, ref_at=(fx, fy + 2.6 if fy < H / 2 else fy - 2.6))
    for name, (hx, hy) in MOUNT_HOLES.items():
        ref_at = (hx, hy + 4.6 if hy < H / 2 else hy - 4.6)
        if name == BOND_HOLE:
            board.place(*BOND_HOLE_FP, name, "M3 + washer, CHASSIS bond (BL-39)", hx, hy, 0,
                        pad_nets={"1": "CHASSIS"}, board_only=True, ref_at=(hx, hy - 5.6))
        else:
            board.place(*MOUNT_HOLE_FP, name, "M3 + washer, no net", hx, hy, 0,
                        board_only=True, ref_at=ref_at)
    board.edge_poly(outline())
    extra = []
    zones = []
    # The motor corner's moat: every layer's pour is cut along the corner's
    # right and bottom sides, except the bridge at the top edge, so the corner's return joins
    # the rest of GND at one point, next to the battery entry.
    x1, y1 = MOTOR[2], MOTOR[3]
    moat = [rect(x1, BRIDGE[1], x1 + MOAT_W, y1 + MOAT_W), rect(0, y1, x1 + MOAT_W, y1 + MOAT_W)]
    for i, pts in enumerate(moat):
        zones.append(rule_area(f"motor-corner moat {i + 1}: single-point return",
                               pts, COPPER, tracks=True, vias=True))
    # Under each mounting screw's washer and its standoff's face: no copper on any layer (N-4) -- except
    # at the bond hole, where CHASSIS's tracks may reach its pad (the DRU allows no other net's) and
    # nothing else may: no pour and no via on any layer (Step 9o Part B, BL-39).
    for name, (hx, hy) in MOUNT_HOLES.items():
        if name == BOND_HOLE:
            zones.append(rule_area(BOND_AREA, screw_keepout(hx, hy, r=BOND_KEEPOUT_R), COPPER, tracks=True))
        else:
            zones.append(rule_area(f"{name} washer and standoff: no copper (N-4)",
                                   screw_keepout(hx, hy), COPPER))
    for u, net in ANODE_NETS.items():
        if u in P.at:
            zones.append(copper_zone(board, f"{u} anode copper: heat (I-4)", net,
                                     anode_area(*P.at[u][:2]), ANODE_LAYERS, fills=fills))
    # Step 9q: the GND planes and the power copper, then the routed copper replayed from routing.json.
    for name, net, layers, prio, solid, pts in R.zones(outline()):
        zones.append(copper_zone(board, name, net, pts, layers, prio, solid, fills))
    zones = [segment(board, (x0, y0), (x1, y1), w, layer, net)
             for net, layer, w, x0, y0, x1, y1 in routing["tracks"]] + [
             via(board, *v) for v in routing["vias"]] + zones
    board.zones_text.extend(zones)
    board.graphics_text.extend(extra)
    _documentation(board, P, notes)
    return board, P, notes


# The references a person reads with the board in hand (fuses, gate selects, the DIP switch), where the usual
# place just above the part falls on a neighbour's pad or outline. The others follow the usual rule.
LABEL_AT = {"F2": (97.5, 10.5), "F3": (129.5, 10.5), "J201": (139.0, 110.5), "J202": (162.4, 92.4),
            "SW2": (96.5, 93.75)}
BOARD_NAME, BOARD_NAME_AT = "wl-xreward rev A 2026-12", (30.0, 58.5)


def _documentation(board: K.Board, P: Placer, notes) -> None:
    """Off-board parts and walls on User.Drawings, labels on the silkscreen."""
    L = "Dwgs.User"
    E = ENCLOSURE
    xl, yt = box_to_board(0.0, 0.0)                       # the walls' inner faces, from the drawing
    xr, yb = box_to_board(*E["inside"])
    board.drawing_rect(xl, yt, xr, yb, L, 0.2)
    board.drawing_line(0, WALL_Y, W, WALL_Y, L, 0.1)            # panel wall's inner face
    board.silk_text(f"PANEL WALL, inner face {WALL_GAP} mm off the edge: the three ST ports seat on it; "
                    f"outlet union. HQ011EMS, Gainta's drawing +-0.3: floorplan.md Sec.1", W / 2 - 40, H + 4, 1.2, layer=L)
    # Each port's cut-out (Step 9o Part B): Broadcom's keyed hole, its centre on the port's axis, height
    # from the table (st_axis_z). Marked at assembly from the stack itself (floorplan.md Sec.2.5, M11).
    dia, flats = E["st_cutout"]
    z = st_axis_z(E)
    for i, (u, (_x, label)) in enumerate(ST_PORTS.items()):
        if u not in P.at:
            continue
        x = P.at[u][0]
        board.drawing_line(x, WALL_Y - 1.0, x, WALL_Y + E["wall"] + 1.0, L, 0.1)
        board.silk_text(f"{u} {label}: cut-out {dia:g} dia, flats {flats:g} apart (vertical), centre box X "
                        f"{x + BOX_X0:.1f}, {z:.2f} above the floor", W / 2 - 40, H + 6.5 + 2.0 * i, 1.0,
                        layer=L)
    rx = P.at[PANEL_ROW[0]][0] if PANEL_ROW[0] in P.at else 0.0
    board.silk_text(f"reward cap's lanyard: M3 tapped through the wall, box X {rx + BOX_X0:.1f}, "
                    f"{z + E['lanyard_above']:.2f} above the floor; M3 x 4 and washer (floorplan.md Sec.2)",
                    W / 2 - 40, H + 6.5 + 2.0 * len(ST_PORTS), 1.0, layer=L)
    board.silk_text(f"FEEDTHROUGH WALL, {BACK - yt:.1f} mm off the edge: FL1/FL2 -> J1, FL3/FL4 -> J3 "
                    f"(off-board, tapped M3 into the wall)", W / 2, yt - 3, 1.2, layer=L)
    # The box's floor posts (8 mm tall; the chassis plate stands on them).
    for X, Y in E["posts_long"] + E["posts_short"]:
        x, y = box_to_board(X, Y)
        board.drawing_rect(x - 2.5, y - 2.5, x + 2.5, y + 2.5, L, 0.1)
    for X, Y in E["posts_corner"]:
        x, y = box_to_board(X, Y)
        board.drawing_rect(x - 5.0, y - 5.0, x + 5.0, y + 5.0, L, 0.1)
    # The fluid bay, off the left edge (box X 0-75): the Boxer 9QX on the plate, its axis across
    # the box, motor towards the feedthrough wall and head towards the panel; ABD05 slot and the
    # outlet union between the head and the panel wall. All from the box table.
    px0, py0 = box_to_board(12.5, 15.0)
    board.drawing_rect(px0, py0, px0 + 50.0, py0 + 49.0, L)              # motor and encoder, 49
    board.drawing_rect(px0, py0 + 49.0, px0 + 50.0, py0 + 79.0, L)       # pump head, 30
    board.silk_text("BOXER 9QX: 50 x 71 high (85 flip-top open) x 79; motor + encoder (J7, J6)",
                    px0 + 25.0, py0 + 24.5, 1.0, layer=L)
    board.silk_text("head", px0 + 25.0, py0 + 64.0, 1.0, layer=L)
    for side in (-1, 1):                                                  # tube out of both sides
        tx = px0 + 25.0 + side * 25.0
        board.drawing_rect(min(tx, tx + side * 12.0), py0 + 58.0, max(tx, tx + side * 12.0),
                           py0 + 70.0, L, 0.1)
    board.silk_text("tube bends, 12 mm", px0 - 6.0, py0 + 72.0, 0.8, layer=L)
    ax, ay = box_to_board(20.0, 100.0)
    board.drawing_rect(ax, ay, ax + 35.0, ay + 35.0, L)                  # ABD05 35 x 35 envelope
    board.silk_text("ABD05 slot 35x35x30, 2xM4 on 27 mm (J8)", ax + 17.5, ay + 17.5, 1.0, layer=L)
    ux, uy = box_to_board(31.5, E["panel_face_y"])
    board.drawing_rect(ux, uy - 7.5, ux + 12.0, uy + E["wall"], L)       # SS union at the panel
    board.silk_text("SS union, bonded to wall", ux + 6.0, uy - 9.5, 1.0, layer=L)
    board.drawing_rect(60, yt - 40, 115, yt - 8, L)                       # NP-F plate A, outside
    board.drawing_rect(125, yt - 40, 170, yt - 8, L)                      # NP-F plate B, outside
    board.silk_text("BT1 on S-7000F plate A (outside)", 87, yt - 24, 1.0, layer=L)
    board.silk_text("BT2 on S-7000F plate B (outside)", 147, yt - 24, 1.0, layer=L)
    # The index-gate selects' parking sites (Part 1 re-review, N2), on the silkscreen for the builder.
    for j in ("J201", "J202"):
        s = parking_site(P, j)
        board.drawing_rect(*s, "F.SilkS", 0.12)
    # The board's name (the owner, 2026-12-23: the project becomes wl-xreward once this build is merged). Change
    # the revision and the date with the board. Stroke 0.225: PCBWay's least is 0.8 high, 0.15 wide.
    board.silk_text(BOARD_NAME, *BOARD_NAME_AT, 1.5)
    # Silkscreen labels the owner and the builder need.
    jx, jy, _ = P.at["J7"]
    board.silk_text("MOTOR J7", jx + 5.0, jy - 7.5, 1.2, justify="left")
    ex, ey, _ = P.at["J8"]
    # in the clear strip under J8, on two lines: D1, F1 and U3 fill the space beside it
    board.silk_text("ABD05 J8", ex + 3.5, ey + 15.6, 1.0, justify="left")
    board.silk_text("(not motor)", ex + 3.5, ey + 17.2, 1.0, justify="left")
    tx, ty, _ = P.at["TP1"]
    board.silk_text("TP1 TP2", tx + 3.0, ty - 3.2, 1.0)
    # The ports' names (Step 9o Part B), each in the gap to its left, pointing at it.
    for u, (_x, label) in ST_PORTS.items():
        if u not in P.at:
            continue
        x, y = P.at[u][0] - 10.0, PORT_LABEL_Y
        top, bottom = label.split(" ")
        board.silk_text(top, x, y, 0.9)
        board.silk_text(f"{bottom} ->", x, y + 1.6, 0.9)


# PCBWay's multilayer minimums (kicad-happy:pcbway, "Multi-layer (4+ layers)" and "Tips"; read
# 2026-12-08): 0.09 mm track and space, 0.15 mm drill, 0.15 mm annular ring, copper >= 0.3 mm
# from the board edge. These are the fab's floor, written as DRC rules so that a route below
# it fails; the net classes' own 0.2 mm default clearance stays above it.
# The nets a BNC loop is made of, from the BNC to its optocoupler. Only these and CHASSIS may have
# copper on the cable side.
CABLE_AREA = "cable side"
CABLE_NETS = ("CHASSIS", "RWD_IN_BNC", "RWD_IN_L", "RWD_IN_PROT", "RWD_LED_A", "RWD_RTN",
              "WITNESS_BNC", "WITNESS_L", "WITNESS_DRV", "WIT_RTN")

DRU = """(version 1)

# Written by hardware/gen/gen_juicer_pcb.py -- do not edit by hand.
# PCBWay 4-layer capability (kicad-happy:pcbway skill, read 2026-12-08).
(rule "PCBWay 4L: track width >= 0.09 mm"
  (constraint track_width (min 0.09mm)))
(rule "PCBWay 4L: hole >= 0.15 mm"
  (constraint hole_size (min 0.15mm)))
(rule "PCBWay 4L: annular ring >= 0.15 mm"
  (layer outer)
  (condition "A.Type == 'Via'")
  (constraint annular_width (min 0.15mm)))
(rule "PCBWay 4L: copper to board edge >= 0.3 mm"
  (constraint edge_clearance (min 0.3mm)))

# D12, D201 and D202 are TPD2E1B06s in SOT-563 (D11 retired in Step 9o) (Package_TO_SOT_SMD:SOT-563): the land pattern's own pads
# are 0.15 mm apart, under the 0.2 mm default and over PCBWay's 0.09 mm. Pad to pad inside
# that one footprint only.
(rule "SOT-563 land pattern: pad to pad 0.15 mm (D12)"
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.memberOfFootprint('D12') && B.memberOfFootprint('D12')")
  (constraint clearance (min 0.15mm)))
(rule "SOT-563 land pattern: pad to pad 0.15 mm (D201)"
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.memberOfFootprint('D201') && B.memberOfFootprint('D201')")
  (constraint clearance (min 0.15mm)))
(rule "SOT-563 land pattern: pad to pad 0.15 mm (D202)"
  (condition "A.Type == 'Pad' && B.Type == 'Pad' && A.memberOfFootprint('D202') && B.memberOfFootprint('D202')")
  (constraint clearance (min 0.15mm)))

# H5 is CHASSIS's one conductor to the box (Step 9o Part B, BL-39). Inside its rule area only CHASSIS
# may have a track; the area itself forbids any via and any pour on every layer.
(rule "H5 bond area: CHASSIS tracks only (BL-39)"
  (condition "A.Type == 'Track' && A.intersectsArea('H5 bond: CHASSIS only (BL-39)') && A.NetName != 'CHASSIS'")
  (constraint disallow track))

# Q12 is bolted inside HS1 and Q19 inside HS2 (review 1, C-1): these two pairs, and no other, may
# share a courtyard.
(rule "Q12 sits in HS1's pocket"
  (severity ignore)
  (condition "(A.Reference == 'Q12' && B.Reference == 'HS1') || (A.Reference == 'HS1' && B.Reference == 'Q12')")
  (constraint courtyard_clearance (min 0mm)))
(rule "Q19 sits in HS2's pocket"
  (severity ignore)
  (condition "(A.Reference == 'Q19' && B.Reference == 'HS2') || (A.Reference == 'HS2' && B.Reference == 'Q19')")
  (constraint courtyard_clearance (min 0mm)))
"""


def write_board(board: K.Board, frozen_before: dict, force: bool, discarded: tuple = ()) -> None:
    """Write juicer.kicad_pcb, unless the board there carries work this generator did not make.
    `frozen_before` is the frozen placement the board on disk was made from."""
    text = with_descriptions(board.render(), read_descriptions())
    if OUT.exists():
        names = {m[1] for m in re.finditer(r'\(name "([^"]*)"\)', "\n".join(board.zones_text))}
        lost = foreign_work(OUT.read_text(), frozen_before, read_netlist(), names, text) + list(discarded)
        if lost and not force:
            raise Refused(f"refusing to overwrite {OUT.name}: it carries work this generator did not "
                          f"make, which a regeneration would delete -- {'; '.join(lost)}. Take routed copper "
                          f"in with --freeze-routing and moved parts with --freeze-from-board first "
                          f"(floorplan.md, 'Hand edits'). "
                          f"--force overwrites it anyway")
        if lost:
            print(f"--force: overwriting {OUT.name}; LOST: {'; '.join(lost)}")
    OUT.write_text(text)
    OUT.with_suffix(".kicad_dru").write_text(DRU)
    R.write_project(OUT.with_suffix(".kicad_pro"))


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    force = "--force" in args
    modes = [m for m in ("--freeze-from-board", "--freeze-routing", "--apply-box", "--place-new",
                         "--refreeze") if m in args]
    if len(modes) > 1:
        raise Refused(f"one of {modes} at a time")
    if modes == ["--refreeze"]:
        raise Refused(REFREEZE_REFUSED)
    comps = read_netlist()
    before = read_frozen()
    if modes == ["--freeze-from-board"]:
        # Hand moves, rotations and flips in KiCad into the frozen file. The board file is the
        # owner's and is NOT rewritten (review 1, I-1); the box table it was made for is kept.
        pos = board_positions()
        missing = sorted(set(comps) - set(pos), key=_ref_key)
        if missing:
            raise Refused(f"parts in the netlist but not on the board: {missing}. Place them in KiCad first")
        write_frozen({r: v for r, v in pos.items() if r in comps}, before["enclosure"], "--freeze-from-board")
        print(f"wrote {FROZEN}: {len(comps)} parts from {OUT.name} (the board was not touched)")
        return
    if modes == ["--freeze-routing"]:
        # The board's tracks, vias and fills into routing.json and routing-fill.json (Step 9q). The board
        # is not rewritten. Its parts must stand where the frozen file says.
        text = OUT.read_text()
        lost = [w for w in foreign_work(text, before, comps, set(), None) if "hand moves" in w or "holes" in w or "arc" in w]
        if lost:
            raise Refused(f"--freeze-routing refused: {'; '.join(lost)}")
        tracks, vias, fills = read_copper(text)
        P, _ = place_frozen(comps, before["parts"])
        R.write_routing(routing_key(comps, P.at), tracks, vias, "--freeze-routing")
        R.write_fills(fills)
        print(f"wrote {R.ROUTING.name} ({len(tracks)} tracks, {len(vias)} vias) and {R.FILLS.name} "
              f"({len(fills)} zones) from {OUT.name} (the board was not touched)")
        return
    # --force on a changed netlist or placement writes the board without its routed copper, and says so.
    def build_for(fr):
        try:
            return build("frozen", fr)
        except Refused as e:
            if not force or "routing.json" not in str(e):
                raise
            print("--force: writing the board WITHOUT its routed copper (routing.json no longer fits it)")
            return build("frozen", fr, routed=False)
    if modes == ["--apply-box"]:
        frozen = apply_box(comps, before, ENCLOSURE)
        board, P, notes = build_for(frozen)
        write_board(board, before, force)
        write_frozen(frozen["parts"], ENCLOSURE, "--apply-box")
        # The chassis plate is drawn from the same table (fix round 2): it follows the box too.
        import gen_juicer_plate
        gen_juicer_plate.write_all(ENCLOSURE)
    elif modes == ["--place-new"]:
        parts, said = place_new(comps, before, ENCLOSURE)
        frozen = {"enclosure": ENCLOSURE, "parts": parts}
        board, P, notes = build_for(frozen)
        write_board(board, before, force)
        write_frozen(parts, ENCLOSURE, "--place-new")
        import gen_juicer_plate
        gen_juicer_plate.write_all(ENCLOSURE)
        for line in said:
            print(f"  --place-new: {line}")
    else:
        board, P, notes = build_for(before)
        write_board(board, before, force)
    print(f"wrote {OUT}: {len(P.at)} parts + {len(MOUNT_HOLES)} holes + {len(FIDUCIALS)} fiducials, "
          f"{W} x {round(H - BACK, 3)} mm, 4 layers")


if __name__ == "__main__":
    main()
