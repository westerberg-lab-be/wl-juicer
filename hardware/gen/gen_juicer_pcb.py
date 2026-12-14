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
docs/learnings.md), nor the panel switches SW1, SW8 and SW9: their connectors are placed (J1, J3,
J13, J14), and where the parts themselves go is
drawn on User.Drawings and recorded in floorplan.md.

HOW THE BOARD IS WRITTEN. KiCad 10's own Python (pcbnew) is not importable from this
workstation's python3, and kicad-cli has no netlist import (kicad_pcb.py's docstring), so the
s-expression is written directly by the vendored hardware/gen/kicad_pcb.py, as wl-sync's boards
are, and kicad_sch.py writes the schematics. The two things that module lacks -- a track, and a
zone rule area on chosen layers with chosen permissions -- are written here, in the same format.

THE PLACEMENT, IN THREE KINDS.
  1. Anchored parts, at coordinates written below, each with the rule it serves: the connectors
     on their walls, the two BNC loops and their ties, the optocouplers on the copper gap, the
     status isolator's island, the battery path, the motor-drive corner, the MCU and the test
     points, the timing parts kept away from the heatsinks.
  2. The 14- and 16-pin logic packages on a regular grid of slots, assigned by a seeded annealing
     run that minimises total net length, the step-clock nets weighted most (`assign_logic`);
     other ICs packed into their sheet's region, row by row.
  3. Every remaining passive placed at the nearest free spot to the pad it shares a net with
     (a decoupling capacitor at its IC's supply pin, a pull-up at its input).
All three avoid each other's courtyards by construction (`Placer`), and the tests check the
result independently.

THE BOX AND THE OUTLINE (Step 9n Part 2; fix round 1). The board is 175 x 138 mm (fix round 5) in the owner's
Multicomp Pro HQ011EMS, drawn from Gainta's drawing HQ011. That drawing leaves out the wall taper,
so every figure taken from the box's walls and posts is PROVISIONAL until the owner measures his
box. They live in ONE table, hardware/juicer/enclosure.json, which tests/test_placement.py reads
too; walls() derives from it the panel row's places (J4, J5, J12 seat on the wall), H2/H4/H6 (on the
right wall's posts) and the rounded corner (the box's R3), and the notches follow the BNCs' own
places. floorplan.md Sec.1.1 lists the measurements and how each goes into the table. The chassis
plate and pump bracket (gen_juicer_plate.py: plate.dxf, plate.step) are drawn from the same table
and walls(), and --apply-box rewrites them with the board (fix round 2).

STEP 9o PART A (the owner's decisions of 2026-12-14): THE BNCs, J12 AND THEIR PARTS ARE RETIRED, AND
THE FIBER PARTS ARE PARKED. The netlist no longer has J4, J5, J12, U6, U9, U57 or their loop and
island parts (RETIRED). placement-frozen.json still lists them and is NOT rewritten: Part A must not
re-place or re-freeze the board, and the outline is not moved -- the notches still stand where the
frozen J4 and J5 stood. A plain run places every frozen part that is still in the netlist, skips the
retired ones, and puts each new Step 9o part (PARKED) OFF the board, right of its right edge, in a
grid, so the board carries its footprint and its nets for DRC's parity check and nothing on the
board moves. The tie tracks, the U6/U9 gap, U57's ISO-KO areas, the GND_ISO cut-backs and the
"cable side" area and rule went with the parts they served. --apply-box and --refreeze refuse
until Part B re-places the panel (the ST bulkheads), which is where the notches, the J12-first
seat and the shims are replaced (docs/fiber-interface-draft.md; Step 9o Part A report).

THE PLACEMENT IS FROZEN (Step 9n Part 2; fix round 1, review I-1 and I-2). The annealer and the packer
move parts whenever they run, which would undo the owner's work. So every part's place -- x, y,
rotation and side -- is committed in hardware/juicer/placement-frozen.json, with the box table it was
made for, and a plain run places every part from that file and nothing else:

    python3 hardware/gen/gen_juicer_pcb.py                      the frozen placement (default)
    python3 hardware/gen/gen_juicer_pcb.py --freeze-from-board  take hand moves, turns and flips
                                                                in the .kicad_pcb into the file;
                                                                writes ONLY the file, never the board
    python3 hardware/gen/gen_juicer_pcb.py --apply-box          take a changed enclosure.json in:
                                                                moves the panel row, the notches and
                                                                the holes, nothing else; no placer;
                                                                refuses a panel gap outside 0.2-1.2;
                                                                rewrites plate.dxf and plate.step
    python3 hardware/gen/gen_juicer_pcb.py --refreeze           run the placer again (re-anneals
                                                                every part; before hand work only)
    ... --force                                                 overwrite a board carrying work this
                                                                generator did not make (says what)

A plain run refuses if the box table has changed since the freeze (use --apply-box), if a part is
frozen on the back (this generator writes front-side parts only), or if the board on disk carries
tracks, vias, zones, graphics or hand moves (of parts, holes or fiducials) it did not make; --refreeze
also counts the frozen places it would discard (fix round 2, N-1). tests/test_placement.py::test_no_frozen_part_has_moved
fails if a part on the board is moved, turned, flipped or missing against the file. Once the owner
starts routing, the board is edited in KiCad only and this generator is not run on it again.
"""
from __future__ import annotations

import json
import math
import random
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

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
# THE ENCLOSURE: Multicomp Pro HQ011EMS (Gainta drawing HQ011, base HQ011B; +-0.3, holes +-0.1).
# PROVISIONAL: the drawing gives no wall taper. The figures are in ONE table,
# hardware/juicer/enclosure.json, which tests/test_placement.py reads too; floorplan.md Sec.1.1
# numbers the measurements (M1-M10) that replace them. walls() derives every wall figure on the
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
# frame stays where it was -- y = H is the panel edge, and the panel row, the notches and every part
# keep their coordinates -- and the cut comes off the FEEDTHROUGH edge, which then lies at
# y = H - depth (walls()["back"]). That edge is the one that gives the insertion its room: with the
# connectors soldered the board slides about 10 mm towards the panel wall, and its back edge must
# clear the feedthrough wall while J12 still seats; the panel edge's gap is set by J12's seat and
# would not change (floorplan.md Sec.2, "Insertion room").
EDGE = 0.6           # least courtyard-to-edge distance for a part not on a wall
# The BNC, Cinch/Vitelec VBM511-1502 (drawing issue 6): the wall seats on the flange's front face,
# 7.12 + 1.3 = 8.42 mm in front of the centre pin (printed). The flange is 15.1 wide and reaches
# 1.7 mm below the board's top surface, so under each BNC the board edge steps back: a NOTCH
# 17.0 mm wide whose bottom is 6.42 mm in front of the centre pin -- 0.5 mm short of the flange's
# rear face at its worst (7.12 - 0.2 = 6.92), and 2.0 mm from the wall (at least 1.3, brief).
# Across, the notch is 17.0 against the flange's 15.1 + 2 x 0.2 = 15.5: 0.75 mm each side, 0.55
# after PCBWay's +-0.2 mm outline tolerance; behind, 0.5 mm, 0.3 after it (review 1, M-9).
BNC_SHOULDER_Y = 8.42
BNC_FLANGE_REAR_MIN = 6.92
BNC_FLANGE_HALF = 15.1 / 2 + 0.2        # 7.75, with the drawing's +-0.2
NOTCH_HALF = 8.5                        # 0.75 mm clear of the flange each side
NOTCH_FROM_PIN = round(BNC_FLANGE_REAR_MIN - 0.5, 2)                            # 6.42
J12_FLANGE = 7.8
J4_X, J5_X = W - 18.0, W - 44.0         # reward in, witness out, 26 mm apart
J12_X = 74.0                            # the M8's pad 1; the island is around it
PANEL_ROW = ("J4", "J5", "J12")         # the parts that seat on the panel wall (until Step 9o)
# STEP 9o PART A: the parts retired with the BNCs and the status M8 (juicer_refs.RETIRED_REFS), and
# the new fiber parts, parked off the board until Part B places them (module docstring).
from juicer_refs import RETIRED_REFS  # noqa: E402
RETIRED = frozenset(RETIRED_REFS["interface"]) | frozenset(RETIRED_REFS["sensors"])
PARKED = ("U204", "C208", "U205", "C209", "U206", "R213", "Q201", "R214", "C210", "C211",
          "U207", "R215", "Q202", "R216", "R217", "C212", "C213", "R218", "C214")
PARK_X0, PARK_Y0, PARK_DX, PARK_DY, PARK_COLS = W + 20.0, 20.0, 34.0, 18.0, 3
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
    # J12 is the connector that seats (fix round 3; the owner, 2026-12-13, option (a)): its flange is
    # on the wall, and the BNCs' seats stand j12_lead behind it, so that J12 touches first at every
    # tolerance corner and its panel O-ring is squeezed; each BNC's stand-off is shimmed.
    bnc_y = round(wall_y - BNC_SHOULDER_Y - E.get("j12_lead", 0.0), 3)
    panel = {"J4": (J4_X, bnc_y, 0.0), "J5": (J5_X, bnc_y, 0.0),
             "J12": (J12_X, round(wall_y - J12_FLANGE, 3), 90.0)}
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


def box_to_board(X: float, Y: float) -> tuple[float, float]:
    return (round(X - BOX_X0, 3), round(Y - BOX_Y0, 3))


# Motor-drive corner (Step 1): top-left, its own return, joined to the rest of GND at one point.
MOTOR = (0.0, 0.0, 84.0, 60.0)          # x0, y0, x1, y1
MOAT_W = 1.5                            # plane cut between the corner and the logic ground
BRIDGE = (0.0, 9.0)                     # the one join: the moat's vertical leg starts at y = 9

# Panel-side regions. The PANEL WALL is the bottom edge (y = H): the two BNCs, the M8 status
# receptacle and the outlet union are on it. The FEEDTHROUGH WALL is the top edge: the packs'
# four feedthrough capacitors land on J1/J3 there. The FLUID BAY (pump, ABD05 slot, tube) is off
# the board's LEFT edge (x < 0), so the motor, encoder and sensor connectors are on the left edge.
Y_PANEL = H
# The wall's inner face, from the table. J12 seats against it; J4 and J5 j12_lead behind it, shimmed.
WALL_Y = WALLS["wall_y"]
WALL_GAP = WALLS["panel_gap"]
BNC_Y = WALLS["panel"]["J4"][1]         # the BNCs' centre pins: 132.08
NOTCH_Y = round(BNC_Y + NOTCH_FROM_PIN, 3)       # 138.5
LOOP_Y0 = 125.55                        # the BNC loops' net ties (the row's lowest part)
GAP_Y = 114.5                           # the U6/U9 copper gap's centre line (horizontal)
CABLE_X0 = J5_X - 13.5                  # the CHASSIS island's left side: it takes in R13 and C22
GAP_HALF = 1.0                          # the gap band is GAP_Y +- 1.0 (>= 1.0 mm wide; R-L60)
PL_X = 97.0                             # J13, the panel leads' header (J14 beside it)
CORNER_STEPS = 12                       # segments in a rounded corner's quarter circle


def _arc(cx: float, cy: float, r: float, a0: float) -> list[tuple[float, float]]:
    """A quarter circle about (cx, cy) from angle a0 to a0 + 90 degrees (y down, clockwise on
    screen), as polygon points."""
    return [(round(cx + r * math.cos(math.radians(a0 + 90.0 * i / CORNER_STEPS)), 4),
             round(cy + r * math.sin(math.radians(a0 + 90.0 * i / CORNER_STEPS)), 4))
            for i in range(CORNER_STEPS + 1)]


def outline(bncs: list[tuple[float, float]], corners: dict | None = None,
            back: float | None = None) -> list[tuple[float, float]]:
    """The board outline, clockwise from the top-left corner (y = back, the feedthrough edge): a
    notch under each BNC, taken from the BNC's own place (centre pin (x, y)), and the rounded
    corners walls() asks for."""
    corners = WALLS["corners"] if corners is None else corners
    back = WALLS["back"] if back is None else back

    def corner(cx, cy, a0, ccx, ccy):
        r = corners.get((cx, cy))
        return _arc(ccx(r), ccy(r), r, a0) if r else [(cx, cy)]
    pts = corner(0.0, back, 180.0, lambda r: r, lambda r: back + r)
    pts += corner(W, back, 270.0, lambda r: W - r, lambda r: back + r)
    pts += corner(W, H, 0.0, lambda r: W - r, lambda r: H - r)
    for xb, yb in sorted(bncs, reverse=True):
        ny = round(yb + NOTCH_FROM_PIN, 3)
        pts += [(xb + NOTCH_HALF, H), (xb + NOTCH_HALF, ny), (xb - NOTCH_HALF, ny), (xb - NOTCH_HALF, H)]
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


def screw_keepout(hx: float, hy: float, steps: int = 12) -> list[tuple[float, float]]:
    """The stadium a washer of radius SCREW_KEEPOUT_R covers, swept +-SLOT_FLOAT in y."""
    r = SCREW_KEEPOUT_R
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
# standoff stands straight over the post and its load goes into it: DERIVED FROM THE BOX, and
# provisional with it. H1, H3 and H5 stand on the plate only; H5 is over the corner post at box
# (247, 146), 2.06 mm off its axis, where the plate's countersunk screw lies flush on the post.
# EVERY HOLE IS A SLOT IN Y, 3.7 x 4.9 mm: the M3 screw has +-0.95 mm in it, but the washer's keep-out
# allows +-0.6, and +-0.6 is the float the floorplan counts on. The slot stays sized for M3.5 so that
# PCBWay's routed fallback (3.9 x 5.1, +-0.2) still passes an M3 (fix round 2, N-3). The slots take up
# the error J4, J5 and J12 share; each connector's own difference is taken at its nut (floorplan.md
# Sec.2, the assembly order, fix round 2, I-5). No hole has a net or plating: the plate and the
# standoffs are at the box's potential, and GND may meet it only at the single point (spec Sec.7.2),
# so a keep-out on every copper layer clears the washer's swept face and the standoff's (N-4).
MOUNT_HOLES = WALLS["holes"]
MOUNT_HOLE_FP = ("wl-juicer", "MountingHole_3.7x4.9mm_SlotY")
SCREW_HEAD_R = 3.5                      # the M3 screw's ISO 7089 washer, 7.0 mm across (an M3.5 pan head is the same)
SLOT_FLOAT = 0.6                        # +-, in y
# The head's keep-clear box: 0.3 mm round it across the slot, 0.2 along it at the ends of its travel
# (the placer adds its own 0.25 courtyard clearance to both). 0.2 keeps D7, frozen 0.48 mm from
# H6's swept head, where the placer put it before the holes were slotted.
MOUNT_HOLE_KEEP = (SCREW_HEAD_R + 0.3, SCREW_HEAD_R + SLOT_FLOAT + 0.2)
# The copper keep-out round each hole (fix round 2, N-4): the washer swept +-0.6 along the slot, and
# 0.2 round it, on every copper layer. The standoff's face (5 mm hex, 5.8 across corners) is inside it.
SCREW_KEEPOUT_R = SCREW_HEAD_R + 0.2
# --apply-box's limits on the panel-wall gap (fix round 2, N-2): at least 0.2 (the edge off the wall);
# at most 1.2 beyond the BNCs' own 0.5 (j12_lead further since fix round 3), past which the notch
# bottom nears the edge and J12's land nears its limit.
PANEL_GAP_MIN, PANEL_GAP_OVER = 0.2, 1.2
NOTCH_MIN_DEPTH = 0.3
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


def place_all(comps: dict[str, Comp]) -> tuple[Placer, dict]:
    P = Placer(comps)
    notes: dict = {}
    # Mounting holes (board-only, unplated, no net): keep everything 1 mm off their heads.
    kx, ky = MOUNT_HOLE_KEEP
    for (hx, hy) in MOUNT_HOLES.values():
        P.block((hx - kx, hy - ky, hx + kx, hy + ky), "hole")
    # Under each BNC's flange the board is cut away (the notch), and EDGE more.
    for xb in (J4_X, J5_X):
        P.block((xb - NOTCH_HALF - EDGE, NOTCH_Y - EDGE, xb + NOTCH_HALF + EDGE, H), "notch")
    for (fx, fy) in FIDUCIALS.values():
        P.block((fx - 2.0, fy - 2.0, fx + 2.0, fy + 2.0), "fiducial")

    # ---------------- Motor-drive corner (top-left), Step 1 ----------------
    # Two pass devices on their heatsinks along the top edge; each phase's H-bridge below its own
    # heatsink; sense resistors and VBAT bulk at the bridge; the motor connector on the left edge.
    hs_y = BACK + 7.6                   # 7.6 below the feedthrough edge (fix round 5: y 2 + 7.6)
    for hs, q, cx in (("HS1", "Q12", 27.0), ("HS2", "Q19", 64.0)):
        P.put(hs, cx, hs_y, 0)
        # TO-220 vertical: the tab on the local -y side, flat on the web between the fins.
        P.put(q, cx - 2.54, hs_y + WEB_FACE + SIL_PAD + TAB_TO_LEAD, 0, mated=hs)
    for qs, cx in ((("Q8", "Q9", "Q10", "Q11"), 27.0), (("Q15", "Q16", "Q17", "Q18"), 64.0)):
        for i, q in enumerate(qs):
            P.put(q, cx - 13.5 + i * 9.0, 32.2, 90)
    P.put("R69", 36.5, 22.0, 0)
    P.put("R80", 74.0, 22.0, 0)
    P.put("C84", 14.5, 22.0, 0)
    P.put("C87", 52.0, 22.0, 0)
    P.put_edge("J7", "left", 46.0, 90)             # motor phases, on the left edge
    P.put("U53", 35.0, 46.0, 0)                     # the two current-source op-amps
    for i, q in enumerate(("Q6", "Q7", "Q13", "Q14")):
        P.put(q, 46.0 + i * 8.0, 46.0, 0)

    # ---------------- Power entry (top edge, feedthrough wall) ----------------
    # Each pack: J -> fuse -> pack node, where the surge Schottky, the controller's VIN and
    # the ideal-diode FET's drain meet (Step 9g, M-5); GATE resistor at the controller's pin 8.
    def pack(j, f, d, u, q, r, px):
        P.put_edge(j, "top", px - 18.0, 0)                     # VH-2, pins along the top edge
        P.put(f, px - 8.5, max(4.0, BACK + EDGE + 1.92), 0)   # mini blade fuse holder (courtyard 1.92 up)
        P.put(q, px, 17.0, 180)                         # SiRA01DP: drain pads on the left
        P.put(d, px - 9.2, 17.0, 180)                   # MBRS540: cathode (pad 1) to the right
        P.put(u, px, 23.0, 90)                          # LTC4414: pins 8,7,6,5 left to right
        P.put(r, px - 3.1, 22.8, 270)                   # 1 k at GATE (pin 8), pad 1 up
    pack("J1", "F2", "D2", "U4", "Q2", "R15", 108.0)
    pack("J3", "F3", "D3", "U5", "Q5", "R16", 140.0)
    P.put("Q1", W - 25.0, 17.0, 0)                      # VCELL -> VBAT switch
    # The two LDOs and their 22 uF output capacitors at OUT (pin 4), before the logic grid can take
    # the space (Step 9n Part 2: on the 175 mm board C12 ended 7.6 mm off). R-L79, LDO_CAP_MAX.
    for u, c_, x in (("U1", "C7", 131.2), ("U2", "C12", 150.25)):
        P.put(u, x, 34.15, 0)
        P.near(c_, *P.pad(u, "4"), (MOTOR[2] + MOAT_W, BACK + EDGE, W - EDGE, 60.0),
               rots=(0.0, 90.0, 180.0, 270.0), pad="1")

    # ---------------- Panel: BNC loops (bottom right), R-L60 / ES-001 / ES-002 ----------------
    # From the BNC inwards, above its body: the ferrite over the centre pin, the series resistor,
    # then the TVS and the BAT54 across the line and the loop's return. The net tie stands over
    # the BNC's rear right shell leg, CHASSIS pad toward it, so that a strike's path is TVS anode ->
    # tie -> shell, a few mm long and crossing nothing (review 1, I-2). Step 9n Part 2: the
    # VBM511-1502's rear legs are 3.175 mm behind the centre pin, so the row stands LOOP_Y0 above
    # the body's courtyard (y = BNC_Y - 5.03).
    def bnc(j, nt, fb, fb_rot, rs, rs_rot, tvs, clamp, rled, opto, opto_rot, xb):
        y0 = LOOP_Y0
        P.put(j, xb, BNC_Y, 0, check=False)     # the barrel overhangs the edge by design
        P.boxes[j] = (P.boxes[j][0], P.boxes[j][1], P.boxes[j][2], H)
        P.block(P.boxes[j], j)
        P.put(nt, xb + 4.54, y0 + 0.0, 180)
        P.put(fb, xb - 0.4, y0 - 0.55, fb_rot)
        P.put(rs, xb + 0.5, y0 - 3.15, rs_rot)
        P.put(tvs, xb + 4.0, y0 - 2.85, 0)
        P.put(clamp, xb + 7.9, y0 - 3.05, 180)
        P.put(opto, xb + 2.0, GAP_Y, opto_rot)
        if rled:
            P.put(rled, xb + 6.9, y0 - 5.85, 180)
    bnc("J4", "NT1", "FB1", 90, "R17", 0, "TVS1", "D4", "R18", "U6", 90, J4_X)
    bnc("J5", "NT2", "FB2", 270, "R23", 180, "TVS2", "D5", None, "U9", 270, J5_X)
    # The single GND-CHASSIS bond (spec Sec.7.2), across the split line at the island's left end:
    # GND pads up, on the logic side; CHASSIS pads down, in the island.
    P.put("R13", J5_X - 11.5, GAP_Y, 270)
    P.put("C22", J5_X - 7.5, GAP_Y, 270)

    # ---------------- Status link island (bottom middle), ISO-KO ----------------
    j12y = WALL_Y - J12_FLANGE           # its flange (Fab x = -7.8) seats on the wall
    P.put("J12", J12_X, j12y, 90, check=False)   # its barrel overhangs the edge by design
    P.boxes["J12"] = (J12_X - 7.5, j12y - 3.45, J12_X + 11.0, H)
    u57x, u57y = J12_X + 1.75, j12y - 15.5
    P.put("U57", u57x, u57y, 270)        # side 1 (pins 1-8) up, side 2 (9-16) toward J12
    P.put("D11", J12_X + 1.0, j12y - 6.6, 0)   # TPD2E1B06 at J12 (ES-001)
    P.put("D10", J12_X + 6.2, j12y - 6.6, 0)   # BAT54C into VCC2
    P.put("R113", J12_X - 4.0, j12y - 6.6, 90)  # TXD series 1 k
    P.put("C102", J12_X + 9.4, j12y - 9.8, 90)  # VCC2 1 uF

    # ---------------- MCU and the bench test points ----------------
    P.put("U56", 74.0, 80.0, 0)                 # TP1/TP2 above it clear the moat (y 60-61.5)
    tb = P.pad("U56", "38")
    P.put("R116", tb[0] + 0.0, tb[1] - 3.0, 90)
    P.put("TP1", tb[0] - 3.0, tb[1] - 9.5, 0)
    P.put("TP2", tb[0] + 3.0, tb[1] - 9.5, 0)
    P.put("J11", 56.0, 64.0, 0)                 # SWD, off the session (spec Sec.7.2)
    P.put("SW7", 92.0, 64.0, 0)                 # tube reset, reachable with the lid open

    # ---------------- Left edge: encoder, ABD05 slot, float switch, bypass ----------------
    P.put_edge("J6", "left", 68.0, 270)   # encoder (PH-5) beside the motor bay
    P.put_edge("J8", "left", 86.0, 270)   # ABD05 pigtail (XH-5)
    P.put("D1", 9.6, 84.6, 270)                 # sensor-rail TVS within 10 mm of J8
    P.put_edge("J9", "left", 104.0, 0)           # float switch
    P.put("J10", 9.0, 104.0, 0)                 # air-sensor bypass link
    P.put("U3", 30.0, 82.0, 0)                  # +5V_ABD_PRE LDO beside the sensor rail
    # Its switch Q3 and level shifter Q4 beside it, so LDO3_IN stays short (review 1, M-4).
    left = (EDGE, MOTOR[3] + MOAT_W, 60.0, 110.0)
    P.near("Q3", *P.pad("U3", "2"), left, rots=(0.0, 90.0, 180.0, 270.0), pad="3")
    # U3's own capacitors before the logic slots can take their places.
    for c, pin in (("C17", "4"), ("C15", "2"), ("C16", "2")):
        P.near(c, *P.pad("U3", pin), left, rots=(0.0, 90.0, 180.0, 270.0), pad="1")
    P.near("Q4", *P.pad("Q3", "1"), left)
    # The encoder's inputs (Step 9n fix round 1, review I-2): each lead meets its ESD array at J6,
    # then its 1k, its 27 pF and the Schmitt, in that order (spec Sec.7.5 ES-001).
    def pin_of(ref, net):
        return next(p_ for p_, n in comps[ref].pads.items() if n == net)
    four = (0.0, 90.0, 180.0, 270.0)
    for d_, net in (("D201", "ENCODER_A_IN"), ("D202", "ENCODER_Z_IN")):
        P.near(d_, *P.pad("J6", pin_of("J6", net)), left, rots=four, pad=pin_of(d_, net))
    P.near("U202", *P.pad("J6", pin_of("J6", "ENCODER_B_IN")), (14.0, MOTOR[3] + MOAT_W, 60.0, 110.0),
           rots=(90.0, 270.0))
    P.near("C202", *P.pad("U202", "14"), left, rots=four, pad="1")
    for i, ch in enumerate("ABZ"):
        rc = f"ENCODER_{ch}_RC"
        P.near(f"R{209 + i}", *P.pad("U202", pin_of("U202", rc)), left, rots=four, pad=pin_of(f"R{209 + i}", rc))
        P.near(f"C{203 + i}", *P.pad("U202", pin_of("U202", rc)), left, rots=four, pad=pin_of(f"C{203 + i}", rc))

    # ---------------- The preset DIP switches, against the counters they load (M-5) -------
    P.put("SW2", 96.9, 97.2, 0)
    P.put("SW3", 108.5, 97.2, 0)

    # ---------------- Panel leads, bottom middle: PRIME/PURGE and power ----------------
    # J13's pins 1 and 3 (PRIME, PURGE) face up the board, and the leads' ESD array is between them
    # and the 470R resistors: a lead meets its clamp first (re-review 1, N-2).
    P.put("J13", PL_X, 126.0, 270)
    P.put("D12", PL_X - 1.5, 120.65, 180)
    P.put("J14", PL_X + 8.9, 123.0, 0)
    for r, (j, pin) in {"R117": ("D12", "2"), "R118": ("D12", "5"), "R119": ("J14", "3"),
                        "R120": ("J14", "2")}.items():
        P.near(r, *P.pad(j, pin), (PL_X - 7.0, 94.0, CABLE_X0 - 0.5, 119.7 if j == "D12" else H - EDGE), rots=(0.0, 90.0, 180.0, 270.0),
               pad=next(p_ for p_, n in comps[r].pads.items() if n == comps[j].pads[pin]))
    # Q1's soft-start at its gate, not at the far end of the PWR_SW run.
    for r in ("R14", "C29", "C30"):
        P.near(r, *P.pad("Q1", "4"), (W - 45.0, BACK + EDGE, W - EDGE, 27.0))

    # ---------------- The step clock: U10 and its crystal (review 1, I-3) ----------------
    # OSC_OUT and OSC_IN are pins 10 and 11, on the right; everything on those two nets stands
    # against them, the crystal last.
    P.put("U10", 113.0, 60.5, 0)
    osc = (116.0, 50.0, 136.0, 72.0)
    P.near("R25", *P.pad("U10", "11"), osc, rots=(90.0, 270.0))
    P.near("C33", *P.pad("U10", "11"), osc, rots=(0.0, 180.0), pad="1")
    P.near("C34", *P.pad("U10", "10"), osc, rots=(0.0, 180.0), pad="1")
    P.near("R24", *P.pad("U10", "10"), osc, rots=(0.0, 90.0, 180.0, 270.0), pad="2")
    P.near("Y1", *P.pad("U10", "11"), osc, rots=(0.0, 90.0, 180.0, 270.0), pad="1")

    # ---------------- Hold and guard timers, away from the heatsinks (R-L59) ----------------
    # and from the regulators too: U1, U2 (DDPAK) fill the right edge down to y = 38.
    P.put("U17", W - 22.0, 100.0, 0)

    notes["j12y"] = j12y
    notes["u57"] = (u57x, u57y)
    return P, notes


# Where the packed (unanchored) parts go. Each sheet's ICs fill their region row by row; each
# passive then goes to the free spot nearest the pad it shares a net with, inside its ZONE.
SEQ_MAIN = (88.0, 41.0, W - EDGE, 93.0)
SEQ_LEFT = (16.0, 102.0, 62.0, H - EDGE)
IC_REGION = {
    "drive": [(38.0, 39.0, MOTOR[2] - 0.5, MOTOR[3] - 0.5)],
    "drivelogic": [(86.5, 27.0, 120.5, 40.5)],
    "power": [(121.0, 27.0, W - EDGE, 40.5), (16.0, 102.0, 62.0, H - EDGE)],
    "sequencer": [SEQ_MAIN, (16.0, 62.5, 112.0, 101.5), (86.0, 93.0, J5_X - 20.0, H - EDGE),
                  SEQ_LEFT],
    "operator": [(16.0, 102.0, 62.0, H - EDGE), SEQ_MAIN],
    "interface": [(J5_X - 20.0, 94.0, W - EDGE, GAP_Y - GAP_HALF - 0.6)],
    "sensors": [(16.0, 62.5, 112.0, 101.5)],
}
IC_GROUP = {"U51": "drivelogic", "U52": "drivelogic",   # phase logic: GND side of the bridge
            # what the operator sets or presses with the lid open, kept together
            "SW2": "operator", "SW3": "operator", "SW4": "operator", "SW5": "operator",
            "SW6": "operator"}

POWER_NETS = {"+5V", "+3V3", "GND", "VBAT", "+5V_ABD", "+5V_ABD_PRE", "VCELL", "CHASSIS",
              "GND_ISO", "STATUS_VCC2_ISO", "LDO3_IN"}
ISO_NETS = {"GND_ISO", "STATUS_VCC_ISO", "STATUS_TXD_ISO", "STATUS_OUT_ISO", "STATUS_VCC2_ISO"}
ISO_CLEAR = 8.0       # SLLSER9E Sec.5.6, CLR/CPG for DW (spec Sec.7.5 ISO-KO)
DRIVE_KEEP_IN = (EDGE, BACK + EDGE, MOTOR[2], MOTOR[3])


def is_ic(c: Comp) -> bool:
    return c.ref.startswith(("U", "SW", "J", "Q")) or len(c.pads) > 4


def in_corner(c: Comp) -> bool:
    """A part of the motor drive's power stage (the drive sheet, less the phase logic)."""
    return c.sheet == "drive" and c.ref not in IC_GROUP


def supply_pins(path: Path = NETLIST) -> dict[str, str]:
    """{IC: its supply pin on +5V or +3V3}, by the symbol's pin type, so that a logic input
    strapped high is not taken for one. With several (the MCU's VBAT/VREF+/VDD), the last."""
    out: dict[str, str] = {}
    for net in _children(_child(_sexpr(path.read_text()), "nets"), "net"):
        if _atom(net, "name") not in ("+5V", "+3V3"):
            continue
        for node in _children(net, "node"):
            ref, pin = _atom(node, "ref"), _atom(node, "pin")
            if ref.startswith("U") and _atom(node, "pintype").startswith("power_in"):
                out[ref] = max(out.get(ref, "0"), pin, key=int)
    return out


def bypass_of(comps: dict[str, Comp], sch: dict) -> dict[str, tuple[str, str]]:
    """{100 nF capacitor: (the one IC it serves, that IC's supply pin)}. The schematic draws one
    beside each IC; pair them off, closest first, within a sheet and a rail."""
    pins = supply_pins()
    pairs = []
    for c in comps.values():
        if c.ref.startswith("C") and c.value == "100nF" and c.ref in sch:
            for u, pin in pins.items():
                if comps[u].sheet == c.sheet and {comps[u].pads[pin], "GND"} == set(c.pads.values()):
                    d = math.hypot(sch[u][1] - sch[c.ref][1], sch[u][2] - sch[c.ref][2])
                    pairs.append((d, c.ref, u))
    out, served = {}, set()
    for _, c, u in sorted(pairs):
        if c not in out and u not in served:
            out[c] = (u, pins[u])
            served.add(u)
    assert served == set(pins), f"no 100 nF for {sorted(set(pins) - served)}"
    return out


def island_rect(P: Placer) -> tuple[float, float, float, float]:
    """The status-link island: every pad on an isolated net, grown by 2 mm, to the panel."""
    pts = []
    for ref, c in P.comps.items():
        if ref in P.at:
            for num, net in c.pads.items():
                if net in ISO_NETS:
                    pts += pad_xy(c.footprint, *P.at[ref], num)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs) - 2.0, min(ys) - 2.0, max(xs) + 2.0, H)


LOGIC_RE = re.compile(r"(SOIC|SSOP)-1[46]")
# Slots for the logic packages: 10 x 13 mm cells over each area. A cell is used only if it is free.
LOGIC_AREAS = [SEQ_MAIN, (86.5, 27.5, 120.5, 40.5), (122.0, 94.0, W - EDGE, 112.5),
               (16.0, 62.5, 112.0, 101.5), SEQ_LEFT]
# Net weights: the step clock's three nets must stay under 100 mm (spec Sec.7.5 CK-002).
# REWARD_IN_RAW, the dose request off U6, has a 100k pull-up and no capacitor: keep it short.
# Its weight was 16 until Step 9n Part 2; on the 175 mm board that gave 30.2 mm, over the test's
# 30, and 24 gave 30.2 too and pushed the DIP_BIT nets out. 32 gives 28.7.
NET_WEIGHT = {"STEP": 12.0, "STEP_CLK": 12.0, "GATED_STEP": 8.0, "REWARD_IN_RAW": 32.0}


def assign_logic(P: Placer, refs: list[str]) -> None:
    """Assign each logic package to a slot so that the total half-perimeter net length is least:
    simulated annealing from a fixed seed, so the board stays reproducible. Fixed ends are the
    parts already placed."""
    px, py = 10.0, 13.0
    slots = []
    probe = placed_box(P.comps["U10"].footprint, 0, 0, 0)         # SOIC-16, the largest
    for x0, y0, x1, y1 in LOGIC_AREAS:
        for j in range(int((y1 - y0) // py)):
            for i in range(int((x1 - x0) // px)):
                x, y = x0 + (i + 0.5) * px, y0 + (j + 0.5) * py
                b = (probe[0] + x, probe[1] + y, probe[2] + x, probe[3] + y)
                if P.free(b, gap=1.0) and all(math.hypot(x - a, y - c) > 9.9 for a, c in slots):
                    slots.append((x, y))
    n = len(slots)
    assert n >= len(refs), f"{len(refs)} logic packages, {n} slots"
    nets: dict[str, tuple[list, list]] = defaultdict(lambda: ([], []))
    for k, r in enumerate(refs):
        c = P.comps[r]
        for num, net in c.pads.items():
            if net not in POWER_NETS and not net.startswith("unconnected"):
                nets[net][0].append((k, *pad_xy(c.footprint, 0, 0, 0, num)[0]))
    for r, c in P.comps.items():
        if r in P.at:
            for num, net in c.pads.items():
                if net in nets:
                    nets[net][1].append(P.pad(r, num))
    names = [m for m, (mov, fix) in nets.items() if len(mov) + len(fix) > 1]
    data = [(NET_WEIGHT.get(m, 1.0), *nets[m]) for m in names]
    touch = [[] for _ in range(n)]
    for i, (_w, mov, _f) in enumerate(data):
        for k in {m[0] for m in mov}:
            touch[k].append(i)
    at = list(range(n))                       # at[k]: item k's slot; k >= len(refs) is empty

    def cost(i):
        w, mov, fix = data[i]
        xs = [slots[at[k]][0] + a for k, a, _ in mov] + [f[0] for f in fix]
        ys = [slots[at[k]][1] + c for k, _, c in mov] + [f[1] for f in fix]
        return w * (max(xs) - min(xs) + max(ys) - min(ys))

    now = [cost(i) for i in range(len(data))]
    rng = random.Random(12)
    steps, t0, t1 = 60000, 150.0, 1.0
    for s in range(steps):
        a, c = rng.randrange(len(refs)), rng.randrange(n)
        if a == c:
            continue
        hit = set(touch[a]) | set(touch[c])
        at[a], at[c] = at[c], at[a]
        new = {i: cost(i) for i in sorted(hit)}
        d = sum(v - now[i] for i, v in new.items())
        if d <= 0 or rng.random() < math.exp(-d / (t0 * (t1 / t0) ** (s / steps))):
            for i, v in new.items():
                now[i] = v
        else:
            at[a], at[c] = at[c], at[a]
    for k, r in enumerate(refs):
        b = P.box(r, 0, 0, 0)
        x, y = slots[at[k]]
        P.put(r, x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2, 0)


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


def place_select_header(P: Placer, j: str, target, region, step=0.5, rmax=30.0) -> None:
    """The header with its pin 2 nearest `target`, its parking site clear as well."""
    fp = P.comps[j].footprint
    best = None
    for ring in range(int(rmax / step) + 1):
        if best and ring * step > best[0] + step:
            break
        cands = ([(0, 0)] if ring == 0 else
                 [(i, -ring) for i in range(-ring, ring + 1)] + [(i, ring) for i in range(-ring, ring + 1)] +
                 [(-ring, k) for k in range(-ring + 1, ring)] + [(ring, k) for k in range(-ring + 1, ring)])
        for i, k in cands:
            for rot in (0.0, 90.0, 180.0, 270.0):
                px, py = pad_xy(fp, 0, 0, rot, "2")[0]
                x, y = target[0] + i * step - px, target[1] + k * step - py
                b = placed_box(fp, x, y, rot)
                s = _site(fp, x, y, rot)
                if P.free(b, region) and P.free(s, region):
                    d = math.hypot(i, k) * step
                    if best is None or d < best[0]:
                        best = (d, x, y, rot)
    assert best, f"{j}: no place with a clear parking site"
    P.put(j, best[1], best[2], best[3])
    P.block(parking_site(P, j), f"{j} parking site")


def pack_rest(P: Placer, notes: dict) -> None:
    comps = P.comps
    sch = schematic_positions()

    def order(r):
        s = sch.get(r, ("", 0.0, 0.0))
        return (s[2] // 40, s[1], r)

    # Keep-outs for everything packed from here on: the isolated island and its 8 mm, the BNC
    # cable side below the gap, and (for parts not in the corner) the motor corner and its moat.
    isl = notes["island"]
    P.block((isl[0] - ISO_CLEAR, isl[1] - ISO_CLEAR, isl[2] + ISO_CLEAR, H), "island")
    P.block(notes["cable"], "cable")

    unplaced = sorted((r for r in comps if r not in P.at), key=order)
    ics = [r for r in unplaced if is_ic(comps[r])]
    passives = [r for r in unplaced if r not in ics]

    corner = (0.0, 0.0, MOTOR[2] + MOAT_W, MOTOR[3] + MOAT_W)
    outside = [(MOTOR[2], 0.0, W, H), (0.0, MOTOR[3], W, H)]

    bypass = bypass_of(comps, sch)
    beside_logic = {r for r, (u, _) in bypass.items() if u in IC_GROUP}   # U51/U52's, outside

    def with_zone(c: Comp, fn):
        if in_corner(c) and c.ref not in beside_logic:
            for b in outside:
                P.block(b, "zone")
        else:
            P.block(corner, "zone")
        try:
            fn()
        finally:
            P.unblock("zone")

    # 1) ICs and other multi-pin parts, region by region, in schematic order; the logic
    #    packages first, on the grid, then everything else.
    logic = sorted((r for r in ics if LOGIC_RE.match(_split(comps[r].footprint)[1])
                    and r not in ("U201", "U202", "U203")), key=order)   # placed at their own pins
    P.block(corner, "zone")
    assign_logic(P, logic)
    P.unblock("zone")
    # U7's 100 nF at U7's supply pin before the index gate's parts are placed near U38 (Step 9n
    # Part 1b: with U203 added the grid moved, and J201 then took U7's decoupler's place).
    for r_, (u_, pin_) in bypass.items():
        if u_ in ("U7", "U57") and r_ not in P.at:     # U57: the isolator's side-1 supply (Part 2)
            rail_ = next(p_ for p_, n in comps[r_].pads.items() if n != "GND")
            P.block(corner, "zone")
            P.near(r_, *P.pad(u_, pin_), (EDGE, BACK + EDGE, W - EDGE, H - EDGE),
                   rots=(0.0, 90.0, 180.0, 270.0), pad=rail_)
            P.unblock("zone")
    # HOLD's trigger resistor where STEP already is, so STEP does not run on to U17 (N-3).
    P.near("R59", *P.pad("U34", next(p_ for p_, n in comps["U34"].pads.items() if n == "STEP")),
           (MOTOR[2] + MOAT_W, 27.0, W - EDGE, H - EDGE), rots=(0.0, 90.0, 180.0, 270.0),
           pad=next(p_ for p_, n in comps["R59"].pads.items() if n == "STEP"))
    # The STEP tap's buffer at the gate that drives STEP: a stub, not another end of the net.
    P.near("U50", *P.pad("U27", next(p_ for p_, n in comps["U27"].pads.items() if n == "STEP")),
           (MOTOR[2] + MOAT_W, 27.0, W - EDGE, H - EDGE),
           pad=next(p_ for p_, n in comps["U50"].pads.items() if n == "STEP"))
    # The index gate at the index latches it feeds, its selects and its 100 nF at its own pins, so
    # that a shunt is found and moved in one place (Step 9n; spec Sec.12).
    # The whole board, with the motor corner and its moat blocked (Step 9n Part 2: the earlier
    # region started at the moat's y, below U30's and U201's own supply pins -- N-10).
    seq = (EDGE, BACK + EDGE, W - EDGE, H - EDGE)
    P.block(corner, "zone")
    P.near("U201", *P.pad("U38", next(p_ for p_, n in comps["U38"].pads.items()
                                      if n == "ENCODER_Z")), seq)
    P.near("C201", *P.pad("U201", "14"), seq, rots=(0.0, 90.0, 180.0, 270.0), pad="1")
    for j_, r_, pin in (("J201", "R204", "2"), ("J202", "R208", "13")):
        place_select_header(P, j_, P.pad("U201", pin), seq)
        P.near(r_, *P.pad("U201", pin), seq, rots=(0.0, 90.0, 180.0, 270.0),
               pad=next(p_ for p_, n in comps[r_].pads.items() if n.startswith("IDX_SEL")))
    # GL's latch U203 beside the gate it feeds (Part 1b review, M-8): L_R_N and L_F_N run a few mm
    # to U201's pins 3 and 4, and its inputs ENCODER_A/_N and ENCODER_B/_N are the nets J201 and
    # J202 already bring to U201, so only ENC_Z_N comes from further off. (By U49, its twin, the
    # inputs would be shorter and both outputs would cross the board.)
    P.near("U203", *P.pad("U201", "3"), seq, rots=(0.0, 90.0, 180.0, 270.0), pad="6")
    # The PRIME/PURGE lead filters at the Schmitt inputs that read them.
    for c_, net in (("C104", "PRIME_RAW"), ("C105", "PURGE_RAW")):
        P.near(c_, *P.pad("U30", next(p_ for p_, n in comps["U30"].pads.items() if n == net)),
               seq, rots=(0.0, 90.0, 180.0, 270.0), pad="1")
    P.unblock("zone")
    passives = [r for r in passives if r not in P.at]
    for r in sorted((r for r in ics if r not in P.at), key=order):
        c = comps[r]
        group = IC_GROUP.get(r, c.sheet)

        def go(r=r, group=group):
            for reg in IC_REGION[group]:
                try:
                    P.shelf([r], reg, gap=2.4)
                    return
                except AssertionError:
                    continue
            raise AssertionError(f"{r}: no room in {IC_REGION[group]}")
        with_zone(c, go)

    # U1's and U2's output capacitors at their OUT pins, before anything can stand there.
    for c_, u in (("C7", "U1"), ("C12", "U2")):
        if c_ in P.at:
            continue
        P.near(c_, *P.pad(u, "4"), (MOTOR[2] + MOAT_W, BACK + EDGE, W - EDGE, 60.0),
               rots=(0.0, 90.0, 180.0, 270.0), pad="1")

    # 2) Each IC's own 100 nF, before any other passive, its supply pad at the IC's supply pin.
    for r, (u, pin) in sorted(bypass.items(), key=lambda kv: order(kv[0])):
        if r in P.at:
            continue
        rail = next(p_ for p_, n in comps[r].pads.items() if n != "GND")
        tx, ty = P.pad(u, pin)
        reg = (DRIVE_KEEP_IN if in_corner(comps[r]) and r not in beside_logic
               else (EDGE, BACK + EDGE, W - EDGE, H - EDGE))
        with_zone(comps[r], lambda r=r, tx=tx, ty=ty, reg=reg, rail=rail:
                  P.near(r, tx, ty, reg, rots=(0.0, 90.0, 180.0, 270.0), pad=rail))
    # GL's RC (Step 9n Part 1b) at the Schmitt input it feeds, U7 pin 9: the 10k node is high
    # impedance, so it stays a short stub there, with the capacitor first --
    # after the decouplers, so that U7's own 100 nF keeps its place at U7's supply pin.
    P.block(corner, "zone")
    for r_ in ("C207", "R212"):
        P.near(r_, *P.pad("U7", "9"), (EDGE, BACK + EDGE, W - EDGE, H - EDGE),
               rots=(0.0, 90.0, 180.0, 270.0),
               pad=next(p_ for p_, n in comps[r_].pads.items() if n == "L_RC"))
    P.unblock("zone")
    passives = [r for r in passives if r not in P.at]

    # 3) The other two-pin parts at the nearest free spot to the pad they serve.
    pad_of_net: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for c in comps.values():
        for p_, n in c.pads.items():
            pad_of_net[n].append((c.ref, p_))

    def target(r):
        c = comps[r]
        sig = [n for n in c.pads.values() if n not in POWER_NETS and not n.startswith("unconnected")]
        best = None
        for n in sig:
            for (o, p_) in pad_of_net[n]:
                if o == r or o not in P.at:
                    continue
                score = (0 if is_ic(comps[o]) else 1, len(pad_of_net[n]), o, p_)
                if best is None or score < best:
                    best = score
        if best:
            return best[2], best[3]
        # A supply capacitor: the nearest IC on its own sheet (schematic distance) with the same
        # rail, at that IC's rail pin.
        rails = [n for n in c.pads.values() if n in POWER_NETS and n != "GND"]
        s = sch.get(r)
        cands = []
        for o in P.at:
            oc = comps[o]
            if not s or o not in sch or sch[o][0] != s[0] or not is_ic(oc):
                continue
            pins = sorted(p_ for p_, n in oc.pads.items() if n in rails)
            if pins:
                # an IC before a connector: the MCU's 1 uF is not the SWD header's
                cands.append((o.startswith("J"), math.hypot(sch[o][1] - s[1], sch[o][2] - s[2]),
                              o, pins[0]))
        if cands:
            return min(cands)[2:]
        # No IC on that rail (C19/C20 on +5V_ABD): the rail's connector or protection part.
        on_rail = sorted((o, p_) for n in rails for (o, p_) in pad_of_net[n]
                         if o != r and o in P.at and is_ic(comps[o]))
        return on_rail[0] if on_rail else None

    pending = passives
    for _ in range(4):
        later = []
        for r in pending:
            t = target(r)
            if t is None:
                later.append(r)
                continue
            tx, ty = P.pad(*t)
            reg = DRIVE_KEEP_IN if in_corner(comps[r]) else (EDGE, BACK + EDGE, W - EDGE, H - EDGE)
            with_zone(comps[r], lambda r=r, tx=tx, ty=ty, reg=reg: P.near(r, tx, ty, reg))
        if not later:
            break
        pending = later
    assert not later, f"no target for {later}"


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
                    '--apply-box or --refreeze (the module docstring).",\n'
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
    box table and this generator. Each refusal says what to do. Step 9o Part A: a RETIRED part may
    stay in the file, and a PARKED part may be missing from it; nothing else may differ."""
    parts = frozen["parts"]
    missing = set(comps) - set(parts) - set(PARKED)
    extra = set(parts) - set(comps) - RETIRED
    if missing or extra:
        raise Refused(f"the frozen placement does not match the netlist: not frozen {sorted(missing)}, "
                      f"frozen but gone {sorted(extra)}. Place the new parts by hand in KiCad and run "
                      f"--freeze-from-board, or --refreeze")
    old = frozen["enclosure"]
    if old != E:
        changed = sorted(k for k in set(E) | set(old) if E.get(k) != old.get(k))
        what = ", ".join(f"{k} {old.get(k)} -> {E.get(k)}" for k in changed)
        raise Refused(f"the box table (enclosure.json) has changed since the placement was frozen: {what}. "
                      f"Run --apply-box: it moves the panel row, the notches and the holes to the new "
                      f"figures and nothing else")
    back = sorted(r for r, v in parts.items() if v[3] != "F")
    if back:
        raise Refused(f"{back} are on the back (B.Cu) in placement-frozen.json. This generator writes "
                      f"front-side parts only, so it would put them back on the front: the board is the "
                      f"owner's now. Keep editing it in KiCad and do not regenerate it (floorplan.md, "
                      f"'Hand edits')")
    # The panel row's seat on the wall (Step 9n) is checked for the BNC-era rows the frozen file still
    # carries: the outline's notches are drawn from J4's and J5's frozen places until Part B.
    want = panel_row(E, parts)
    off = [f"{j} at y {parts[j][1]}, the wall wants {want[j][1]}" for j in PANEL_ROW
           if abs(parts[j][1] - want[j][1]) > 1e-3]
    if off:
        raise Refused(f"the panel row does not seat on the table's wall: {'; '.join(off)}. "
                      f"Move it by hand in KiCad, or run --apply-box")


def tie_tracks(P: Placer) -> dict[str, tuple[tuple[float, float], tuple[float, float]]]:
    """RETIRED IN STEP 9o with NT1/NT2; kept for the --refreeze path, which refuses until Part B."""
    return _tie_tracks(P)


def _tie_tracks(P: Placer) -> dict[str, tuple[tuple[float, float], tuple[float, float]]]:
    """The only copper this generator draws: each net tie's CHASSIS pad to its own BNC's nearest
    shell pad (R-L60, test 1)."""
    out = {}
    for nt, j in (("NT1", "J4"), ("NT2", "J5")):
        a = P.pad(nt, "2")
        shells = pad_xy(P.comps[j].footprint, *P.at[j], "2")
        out[nt] = (a, min(shells, key=lambda s: math.hypot(s[0] - a[0], s[1] - a[1])))
    return out


def apply_box(comps: dict, frozen: dict, E: dict) -> dict:
    """--apply-box (review 1, I-2): take a changed box table into a frozen placement WITHOUT
    running the placer. Only the panel row moves (each of J4, J5 and J12 to where it seats on the
    new wall; x and rotation kept), and with it the notches, which follow the BNCs, and the holes
    H2/H4/H6, which follow the posts. Every other part keeps its frozen place. Refuses, saying
    what to move by hand, if a moved part or hole would land on another part or the board would no
    longer fit the box."""
    raise Refused("--apply-box refused (Step 9o Part A): the panel row it moves, J4, J5 and J12, is "
                  "retired, and the fiber bulkheads that replace it are Part B's to place. Run it "
                  "again once Part B has re-placed the panel")
    parts = dict(frozen["parts"])
    missing, extra = set(comps) - set(parts), set(parts) - set(comps)
    if missing or extra:
        raise Refused(f"the frozen placement does not match the netlist ({sorted(missing)}, "
                      f"{sorted(extra)}): settle that first")
    w = walls(E)
    trouble = []
    if w["panel_gap"] < PANEL_GAP_MIN:
        trouble.append(f"the board edge is {w['panel_gap']} mm from the panel wall (at least {PANEL_GAP_MIN}): "
                       f"change board_origin, which moves the board on its posts")
    gap_max = round(PANEL_GAP_OVER + E.get("j12_lead", 0.0), 3)
    if w["panel_gap"] > gap_max:
        trouble.append(f"the board edge would be {w['panel_gap']} mm from the panel wall (at most "
                       f"{gap_max}): change board_origin, which moves the board on its posts, "
                       f"towards the wall")
    if H - (w["panel"]["J4"][1] + NOTCH_FROM_PIN) < NOTCH_MIN_DEPTH:
        trouble.append(f"the notches would be under {NOTCH_MIN_DEPTH} mm deep")
    if w["right_gap"] < 0.5:
        trouble.append(f"the board's right edge is {w['right_gap']} mm from the short wall (at least 0.5)")
    parts.update(panel_row(E, parts))
    P, _ = place_frozen(comps, parts)
    # The board's depth (fix round 5): no part's courtyard within EDGE of the feedthrough edge. The
    # parts the cut reaches are moved by hand (or by a scoped edit) and frozen first.
    behind = sorted((r for r, bx in P.boxes.items() if bx[1] < w["back"] + EDGE - 1e-6), key=_ref_key)
    if behind:
        trouble.append(f"{behind} would lie within {EDGE} mm of the feedthrough edge at y {w['back']}")
    for j in PANEL_ROW:
        if parts[j][:2] != frozen["parts"][j][:2]:
            hit = P.hits(P.boxes[j], gap=0.0) - {j}
            if hit:
                trouble.append(f"{j} at y {parts[j][1]} would overlap {sorted(hit)}")
    old_holes = walls(frozen["enclosure"])["holes"]
    kx, ky = MOUNT_HOLE_KEEP
    for h, (hx, hy) in w["holes"].items():
        if (hx, hy) != old_holes.get(h):
            hit = P.hits((hx - kx, hy - ky, hx + kx, hy + ky), gap=0.0)
            if hit:
                trouble.append(f"{h} at ({hx}, {hy}) would land on {sorted(hit)}")
    if trouble:
        raise Refused("--apply-box refused, nothing written: " + "; ".join(trouble)
                      + ". Move the parts by hand in KiCad, --freeze-from-board, then run --apply-box again")
    return {"enclosure": E, "parts": parts}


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
    own = {_seg_key(f"(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (layer \"F.Cu\"))")
           for a, b in retired_tie_tracks(frozen["parts"]).values()}
    for tag in ("segment", "arc"):
        n = sum(1 for blk in _blocks(old_text, tag) if tag == "arc" or _seg_key(blk) not in own)
        if n:
            lost.append(f"{n} track {tag}s")
    n = sum(1 for _ in _blocks(old_text, "via"))
    if n:
        lost.append(f"{n} vias")
    for blk in _blocks(old_text, "zone"):
        name = re.search(r'\(name "([^"]*)"\)', blk)
        name = name[1] if name else ""
        if "(filled_polygon" in blk:
            lost.append(f"the fill of zone '{name or 'unnamed'}'")
        elif name not in new_zone_names and name not in RETIRED_ZONES:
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
                           "GND_ISO island: no pour within 8 mm (ISO-KO)", "cable side"})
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


def park_site(i: int) -> tuple[float, float]:
    """The i-th PARKED part's place, off the board's right edge (Step 9o Part A)."""
    return (PARK_X0 + (i % PARK_COLS) * PARK_DX, PARK_Y0 + (i // PARK_COLS) * PARK_DY)


def place_frozen(comps: dict[str, Comp], parts: dict) -> tuple[Placer, dict]:
    P = Placer(comps)
    for ref, (x, y, rot, _side) in parts.items():
        if ref in RETIRED and ref not in comps:
            continue
        P.put(ref, float(x), float(y), float(rot), check=False)
    for i, ref in enumerate(r for r in PARKED if r in comps and r not in parts):
        P.put(ref, *park_site(i), 0.0, check=False)
    # The notches follow the BNCs' frozen places, which the outline keeps until Part B.
    return P, {"notch_bncs": [tuple(parts[j][:2]) for j in ("J4", "J5")]}


def build(mode: str = "frozen", frozen: dict | None = None) -> tuple[K.Board, Placer, dict]:
    """mode "frozen": every part from placement-frozen.json (or `frozen`). "place": run the placer."""
    K.seed_uuids("juicer")
    comps = read_netlist()
    if mode == "frozen":
        frozen = read_frozen() if frozen is None else frozen
        check_frozen(comps, frozen, ENCLOSURE)
        P, notes = place_frozen(comps, frozen["parts"])
    else:
        raise Refused("--refreeze refused (Step 9o Part A): place_all() still anchors the retired BNC "
                      "loops and the status island; Part B rewrites it with the fiber bulkheads")
        P, notes = place_all(comps)
        notes["island"] = island_rect(P)
        notes["cable"] = (CABLE_X0, GAP_Y - GAP_HALF, W, H)
        pack_rest(P, notes)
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
        board.place(lib, mod, ref, c.value, x, y, rot, pad_nets=dict(c.pads),
                    sch_path=c.path, sheetname=c.sheet, sheetfile=c.sheetfile,
                    ref_at=ref_at, dnp=c.dnp, sym_fields=c.fields)
    for name, (fx, fy) in FIDUCIALS.items():
        board.place("Fiducial", "Fiducial_1mm_Mask2mm", name, "Fiducial", fx, fy, 0,
                    board_only=True, ref_at=(fx, fy + 2.6 if fy < H / 2 else fy - 2.6))
    for name, (hx, hy) in MOUNT_HOLES.items():
        board.place(*MOUNT_HOLE_FP, name, "M3 + washer, no net", hx, hy, 0,
                    board_only=True, ref_at=(hx, hy + 4.6 if hy < H / 2 else hy - 4.6))
    board.edge_poly(outline(notes["notch_bncs"]))
    extra = []
    # STEP 9o PART A: no tie tracks (NT1/NT2 retired), no U6/U9 copper gap, no U57 ISO-KO areas, no
    # GND_ISO cut-backs and no "cable side" area: the parts they served are gone. Part B decides
    # what the ST bulkheads need (nothing conducts through their plastic ports).
    zones = []
    # The motor corner's moat: every layer's pour is cut along the corner's
    # right and bottom sides, except the bridge at the top edge, so the corner's return joins
    # the rest of GND at one point, next to the battery entry.
    x1, y1 = MOTOR[2], MOTOR[3]
    moat = [rect(x1, BRIDGE[1], x1 + MOAT_W, y1 + MOAT_W), rect(0, y1, x1 + MOAT_W, y1 + MOAT_W)]
    for i, pts in enumerate(moat):
        zones.append(rule_area(f"motor-corner moat {i + 1}: single-point return",
                               pts, COPPER, tracks=True, vias=True))
    # Under each mounting screw's washer and its standoff's face: no copper on any layer (N-4).
    for name, (hx, hy) in MOUNT_HOLES.items():
        zones.append(rule_area(f"{name} washer and standoff: no copper (N-4)",
                               screw_keepout(hx, hy), COPPER))
    board.zones_text.extend(zones)
    board.graphics_text.extend(extra)
    _documentation(board, P, notes)
    return board, P, notes


def _documentation(board: K.Board, P: Placer, notes) -> None:
    """Off-board parts and walls on User.Drawings, labels on the silkscreen."""
    L = "Dwgs.User"
    E = ENCLOSURE
    xl, yt = box_to_board(0.0, 0.0)                       # the walls' inner faces, PROVISIONAL
    xr, yb = box_to_board(*E["inside"])
    board.drawing_rect(xl, yt, xr, yb, L, 0.2)
    board.drawing_line(0, WALL_Y, W, WALL_Y, L, 0.1)            # panel wall's inner face
    board.silk_text(f"PANEL WALL, inner face {WALL_GAP} mm off the edge: outlet union; the fiber ST "
                    f"bulkheads are Part B's (Step 9o). HQ011EMS, provisional: floorplan.md Sec.1",
                    W / 2 - 40, H + 4, 1.2, layer=L)
    board.silk_text("STEP 9o PART A: fiber parts PARKED here, off the board, until Part B places them",
                    PARK_X0 + PARK_DX, PARK_Y0 - 10.0, 1.2, layer=L)
    board.silk_text(f"FEEDTHROUGH WALL, {BACK - yt:.1f} mm off the edge: FL1/FL2 -> J1, FL3/FL4 -> J3 "
                    f"(off-board, tapped M3 into the wall)", W / 2, yt - 3, 1.2, layer=L)
    # The box's floor posts (8 mm tall; the chassis plate stands on them).
    for X, Y in E["posts_long"] + E["posts_short"]:
        x, y = box_to_board(X, Y)
        board.drawing_rect(x - 2.5, y - 2.5, x + 2.5, y + 2.5, L, 0.1)
    for X, Y in E["posts_corner"]:
        x, y = box_to_board(X, Y)
        board.drawing_rect(x - 5.0, y - 5.0, x + 5.0, y + 5.0, L, 0.1)
    # The notches: cut for the retired BNCs' flanges; kept, unmoved, until Part B (Step 9o).
    for xb, yb in notes["notch_bncs"]:
        board.silk_text(f"notch {2 * NOTCH_HALF:.1f} x {H - yb - NOTCH_FROM_PIN:.2f}: cut for a retired BNC "
                        f"(Step 9o); Part B decides it", xb, H + 1.8, 0.8, layer=L)
    # The fluid bay, off the left edge (box X 0-75): the Boxer 9QX on the plate, its axis across
    # the box, motor towards the feedthrough wall and head towards the panel; ABD05 slot and the
    # outlet union between the head and the panel wall. All provisional with the box.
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
    # Silkscreen labels the owner and the builder need.
    jx, jy, _ = P.at["J7"]
    board.silk_text("MOTOR J7", jx + 5.0, jy - 7.5, 1.2, justify="left")
    ex, ey, _ = P.at["J8"]
    # in the clear strip under J8, on two lines: D1, F1 and U3 fill the space beside it
    board.silk_text("ABD05 J8", ex + 3.5, ey + 15.6, 1.0, justify="left")
    board.silk_text("(not motor)", ex + 3.5, ey + 17.2, 1.0, justify="left")
    tx, ty, _ = P.at["TP1"]
    board.silk_text("TP1 TP2", tx + 3.0, ty - 3.2, 1.0)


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
                          f"make, which a regeneration would delete -- {'; '.join(lost)}. Once routing "
                          f"starts the board is edited in KiCad only (floorplan.md, 'Hand edits'). "
                          f"--force overwrites it anyway")
        if lost:
            print(f"--force: overwriting {OUT.name}; LOST: {'; '.join(lost)}")
    OUT.write_text(text)
    OUT.with_suffix(".kicad_dru").write_text(DRU)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    force = "--force" in args
    modes = [m for m in ("--freeze-from-board", "--apply-box", "--refreeze") if m in args]
    if len(modes) > 1:
        raise Refused(f"one of {modes} at a time")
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
    if modes == ["--apply-box"]:
        frozen = apply_box(comps, before, ENCLOSURE)
        board, P, notes = build("frozen", frozen)
        write_board(board, before, force)
        write_frozen(frozen["parts"], ENCLOSURE, "--apply-box")
        # The chassis plate is drawn from the same table (fix round 2): it follows the box too.
        import gen_juicer_plate
        gen_juicer_plate.write_all(ENCLOSURE)
    elif modes == ["--refreeze"]:
        board, P, notes = build("place")
        # What the placer discards of the frozen file (fix round 2, N-1): every part it places
        # elsewhere, and every flip it puts back on the front.
        gone = [r for r, v in before["parts"].items() if r in P.at and _differs(v, (*P.at[r], "F"))]
        flips = [r for r, v in before["parts"].items() if v[3] == "B"]
        discarded = ()
        if gone:
            discarded = (f"frozen places the placer discards: {len(gone)} parts"
                         + (f", {len(flips)} of them flipped to the back ({', '.join(sorted(flips, key=_ref_key))})"
                            if flips else "") + f" ({', '.join(sorted(gone, key=_ref_key)[:12])}"
                         + (", ..." if len(gone) > 12 else "") + ")",)
        write_board(board, before, force, discarded)
        write_frozen({r: (*v, "F") for r, v in P.at.items()}, ENCLOSURE, "--refreeze")
    else:
        board, P, notes = build("frozen", before)
        write_board(board, before, force)
    print(f"wrote {OUT}: {len(P.at)} parts + {len(MOUNT_HOLES)} holes + {len(FIDUCIALS)} fiducials, "
          f"{W} x {round(H - BACK, 3)} mm, 4 layers")
    print(f"  parked off the board (Step 9o Part A): {', '.join(r for r in PARKED if r in P.at)}")


if __name__ == "__main__":
    main()
