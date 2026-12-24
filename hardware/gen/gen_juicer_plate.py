"""Generator for the juicer's chassis plate and pump bracket (Step 9n Part 2, fix round 2).

The owner's mounting (2026-12-13, option A): a 2 mm aluminium plate on the box's ten floor posts,
the board on six 6 mm M3 standoffs (Keystone 24431) on it, and the Boxer 9QX pump on the same
plate. The 9QX is a panel-mount pump (Boxer drawing 9802.7[X]0 rev 00, "Panel Cut Out"): its
three holes and its 37 x 44 mm cut-out lie in a plane square to the motor's axis, and its axis lies
across the box, so it stands on a 2 mm aluminium L-bracket screwed to the plate.

    python3 hardware/gen/gen_juicer_plate.py        writes hardware/juicer/plate.dxf and plate.step

Every figure that comes from the box -- the post holes, the plate's outline against the walls,
and the standoff holes under the board's H1-H6 -- is computed from hardware/juicer/enclosure.json
through gen_juicer_pcb.walls(), the same table and function the board uses, so the plate and the
board cannot disagree. They are the manufacturer's drawing's, and the plate takes its
full tolerances (floorplan.md Sec.1.1; Step 9q, ruling R-L107: the box is not measured first); gen_juicer_pcb.py --apply-box rewrites the plate with the board.

THE DRAWING (plate.dxf, millimetres, the box frame: X along the box from the left short wall's inner
face, Y across it from the feedthrough wall's, as the posts are dimensioned; viewed from above):
    PLATE            the plate's outline
    PLATE_THRU       through holes: 4.8 mm for the M3.5 thread-forming screws into seven posts
    PLATE_CSK        3.4 mm holes countersunk 90 deg FROM BELOW for M3 countersunk screws (DIN 965):
                     to 5.7 mm under the standoffs (fix round 4, I-7), to 6.6 mm at the bracket's nuts
    BRACKET          the bracket's flat pattern, drawn below the plate (its own origin is noted)
    BRACKET_HOLES    its holes and the pump's cut-out
    BRACKET_BEND     its bend line (fold up 90 deg, inner radius 2)
    BOX_REFERENCE    the walls and posts, for checking only: not cut
    NOTES            material, finish, tolerances and the screws
plate.step holds the plate and the folded bracket in place, the plate's underside at the posts'
tops. Its header carries the box table's SHA-256, so a stale file is detectable.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_juicer_pcb as G  # noqa: E402  walls(), PLATE_HOLES, the box table

DXF_OUT = ROOT / "hardware" / "juicer" / "plate.dxf"
STEP_OUT = ROOT / "hardware" / "juicer" / "plate.step"

# --- The plate ---------------------------------------------------------------------------------
WALL_CLEAR = 1.0          # [A] plate edge to the walls' inner faces at the floor (the walls draft outwards)
PLATE_CORNER_R = 3.0      # inside the box's corner radius with WALL_CLEAR (test_plate checks it)
# Step 9q (R-L107): 4.8, was 4.0 (ISO 273 medium). The drawing's +-0.3 on a post's place, in X and in Y, and
# the plate's own +-0.1 come to 0.566 on the diagonal; 4.8 gives an M3.5 0.65. The 7.0 pan head still covers it.
POST_HOLE = 4.8           # posts are 3.2 mm x 8 deep, "accept M3.5 x 6 grounding screw"
POST_SCREW = "M3.5 x 8 pan head, thread-forming (for metal; DIN 7500 form)"   # N-9: 6.0 into the 8 mm hole
CSK_HOLE, CSK_DIA = 3.4, 6.6   # ISO 273 medium for M3; 90 deg countersink: a DIN 965 M3 head (5.5) sits
                               # 0.55 inside the underside, an ISO 10642 head (6.72 max) about flush
# The standoffs' own countersink (fix round 4, I-7): shallower, so that the two screws in each 6 mm
# standoff never meet. A DIN 965 M3 head (5.2-5.5) in a 90 deg sink of 5.7 +-0.1 sits 0.05-0.3 inside
# the underside, never proud of it (the plate rests on posts under H2, H4, H6 and H5).
STANDOFF_CSK_DIA = 5.7
BOARD_SCREW, PLATE_SCREW = 4.0, 4.0   # M3 x 4 pan head from above, M3 x 4 countersunk from below
                                      # (fix round 6, N-11: M3 x 5 met at the standoff's -0.1 [A])
ON_POST = 0.01            # a board hole within this of a post's axis stands on that post

# --- The pump and its bracket (Boxer 9802.7[X]0 rev 00; the floorplan's fluid bay) ----------------
PUMP_X0, PUMP_W = 12.5, 50.0      # box X of the pump's left side; its width (drawing: 50)
PUMP_FLANGE_Y = 15.0 + 49.0       # box Y of the flange's rear face: motor + encoder 49 from Y 15
PUMP_HOLE_PITCH = 32.0            # the two lower holes, 32 apart
PUMP_HOLE_RISE = 52.0             # the upper hole, 52 above them, on the centre line
PUMP_HOLE = 3.6                   # "3x 3.6" in the panel cut-out (3.5 in the flange, for M3)
PUMP_CUT_W, PUMP_CUT_H = 37.0, 44.0
PUMP_CUT_BELOW = 4.0              # the cut-out's lower edge 4 above the lower holes
PUMP_HOLE_V = 8.0                 # [A] the lower holes' height above the plate's top face: 4 mm of
                                  # flat above the bend, so the pump's base (about 5 below them,
                                  # scaled) stands about 3 above the plate
T = 2.0                           # bracket sheet, as the plate
BEND_R = 2.0                      # [A] inner bend radius
K_FACTOR = 0.33                   # [A] for the flat pattern; the shop may use its own
LEG_H = PUMP_HOLE_V + PUMP_HOLE_RISE + 6.0       # outer height above the plate's top face: 66
FOOT_D = 20.0                                    # outer depth of the foot, behind the flange plane
FOOT_HOLES_DY = 12.0                             # foot holes this far behind the flange plane
FOOT_HOLE_DX = 17.0                              # +- from the pump's centre line


def table() -> dict:
    return G.load_enclosure()


def table_sha(E: dict) -> str:
    return hashlib.sha256(json.dumps(E, sort_keys=True).encode()).hexdigest()


def geometry(E: dict) -> dict:
    """Everything the drawing and the model need, in the box frame (mm)."""
    w = G.walls(E)
    ox, oy = w["origin"]
    X1, Y1 = E["inside"]
    standoffs = {h: (round(x + ox, 3), round(y + oy, 3)) for h, (x, y) in w["holes"].items()}
    posts = [tuple(p) for p in E["posts_long"] + E["posts_short"]]
    post_holes = [p for p in posts
                  if not any(math.hypot(p[0] - s[0], p[1] - s[1]) < ON_POST for s in standoffs.values())]
    cx = PUMP_X0 + PUMP_W / 2
    foot_y = PUMP_FLANGE_Y - FOOT_HOLES_DY
    return {
        "outline": (WALL_CLEAR, WALL_CLEAR, X1 - WALL_CLEAR, Y1 - WALL_CLEAR, PLATE_CORNER_R),
        "post_holes": post_holes,                     # M3.5 x 8 thread-forming into the post
        "standoffs": standoffs,                       # M3 x 5 countersunk up into the standoff
        "bracket_screws": [(cx - FOOT_HOLE_DX, foot_y), (cx + FOOT_HOLE_DX, foot_y)],
        "pump_cx": cx,
        "plate_z": E["post_h"],                       # the plate's underside, on the posts
        "plate_t": E["plate"],
        "sha": table_sha(E),
    }


def bracket_flat() -> dict:
    """The bracket's flat pattern: u across (X, 0 at the pump's left side), s along the developed
    length from the foot's free edge. The leg's figures are measured from its top edge, the foot's
    from its free edge, so the bend allowance falls in between."""
    ba = math.pi / 2 * (BEND_R + K_FACTOR * T)
    length = FOOT_D + LEG_H - 2 * (BEND_R + T) + ba
    top = length
    cx = PUMP_W / 2

    def leg(v):                       # a height v above the plate's top face -> s on the flat
        return round(top - (LEG_H - v), 3)
    holes = [(cx - PUMP_HOLE_PITCH / 2, leg(PUMP_HOLE_V)), (cx + PUMP_HOLE_PITCH / 2, leg(PUMP_HOLE_V)),
             (cx, leg(PUMP_HOLE_V + PUMP_HOLE_RISE))]
    cut = (cx - PUMP_CUT_W / 2, leg(PUMP_HOLE_V + PUMP_CUT_BELOW),
           cx + PUMP_CUT_W / 2, leg(PUMP_HOLE_V + PUMP_CUT_BELOW + PUMP_CUT_H))
    foot = [(cx - FOOT_HOLE_DX, FOOT_D - FOOT_HOLES_DY), (cx + FOOT_HOLE_DX, FOOT_D - FOOT_HOLES_DY)]
    bend_s = round(FOOT_D - (BEND_R + T) + ba / 2, 3)
    return {"w": PUMP_W, "length": round(length, 3), "pump_holes": holes, "cut": cut,
            "foot_holes": foot, "bend_s": bend_s}


# --- DXF (R12, written by hand so that it is byte-for-byte reproducible) ----------------------------
LAYERS = {"PLATE": 7, "PLATE_THRU": 1, "PLATE_CSK": 5, "BRACKET": 7, "BRACKET_HOLES": 1,
          "BRACKET_BEND": 3, "BOX_REFERENCE": 8, "NOTES": 7}


def _f(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") if v != 0 else "0"


class Dxf:
    def __init__(self):
        self.ents: list[str] = []

    def _e(self, kind, layer, *pairs):
        self.ents.append("\n".join([f"0\n{kind}", f"8\n{layer}"] + [f"{c}\n{v}" for c, v in pairs]))

    def line(self, layer, a, b):
        self._e("LINE", layer, (10, _f(a[0])), (20, _f(a[1])), (30, 0), (11, _f(b[0])), (21, _f(b[1])), (31, 0))

    def circle(self, layer, c, d):
        self._e("CIRCLE", layer, (10, _f(c[0])), (20, _f(c[1])), (30, 0), (40, _f(d / 2)))

    def arc(self, layer, c, r, a0, a1):
        self._e("ARC", layer, (10, _f(c[0])), (20, _f(c[1])), (30, 0), (40, _f(r)), (50, _f(a0)), (51, _f(a1)))

    def text(self, layer, at, h, s):
        self._e("TEXT", layer, (10, _f(at[0])), (20, _f(at[1])), (30, 0), (40, _f(h)), (1, s))

    def rect(self, layer, x0, y0, x1, y1):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self.line(layer, a, b)

    def round_rect(self, layer, x0, y0, x1, y1, r):
        self.line(layer, (x0 + r, y0), (x1 - r, y0))
        self.line(layer, (x1, y0 + r), (x1, y1 - r))
        self.line(layer, (x1 - r, y1), (x0 + r, y1))
        self.line(layer, (x0, y1 - r), (x0, y0 + r))
        self.arc(layer, (x1 - r, y0 + r), r, 270, 360)
        self.arc(layer, (x1 - r, y1 - r), r, 0, 90)
        self.arc(layer, (x0 + r, y1 - r), r, 90, 180)
        self.arc(layer, (x0 + r, y0 + r), r, 180, 270)

    def render(self) -> str:
        layers = "\n".join(f"0\nLAYER\n2\n{n}\n70\n0\n62\n{c}\n6\nCONTINUOUS" for n, c in LAYERS.items())
        return ("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n"
                f"0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLAYER\n70\n{len(LAYERS)}\n{layers}\n0\nENDTAB\n0\nENDSEC\n"
                "0\nSECTION\n2\nENTITIES\n" + "\n".join(self.ents) + "\n0\nENDSEC\n0\nEOF\n")


def dxf_text(E: dict) -> str:
    g, bf = geometry(E), bracket_flat()
    d = Dxf()
    # The drawing is in the box frame seen from above; Y is drawn downwards from the feedthrough
    # wall, as on the board, so the drawing reads like the floorplan: DXF y = -Y.
    def p(X, Y):
        return (X, -Y)
    x0, y0, x1, y1, r = g["outline"]
    d.round_rect("PLATE", x0, -y1, x1, -y0, r)
    for X, Y in g["post_holes"]:
        d.circle("PLATE_THRU", p(X, Y), POST_HOLE)
    for X, Y in g["standoffs"].values():
        d.circle("PLATE_CSK", p(X, Y), CSK_HOLE)
        d.circle("PLATE_CSK", p(X, Y), STANDOFF_CSK_DIA)
    for X, Y in g["bracket_screws"]:
        d.circle("PLATE_CSK", p(X, Y), CSK_HOLE)
        d.circle("PLATE_CSK", p(X, Y), CSK_DIA)
    for h, (X, Y) in g["standoffs"].items():
        d.text("NOTES", (X + 4.0, -Y - 1.0), 2.0, f"{h}")
    X1, Y1 = E["inside"]
    d.rect("BOX_REFERENCE", 0, -Y1, X1, 0)
    for X, Y in E["posts_long"]:
        d.rect("BOX_REFERENCE", X - 4.0, -Y - 5.5, X + 4.0, -Y + 5.5)
    for X, Y in E["posts_short"]:
        d.rect("BOX_REFERENCE", X - 4.0, -Y - 8.0, X + 4.0, -Y + 8.0)
    for X, Y in E["posts_corner"]:
        d.rect("BOX_REFERENCE", X - 5.0, -Y - 5.0, X + 5.0, -Y + 5.0)
    # The bracket's flat pattern, drawn below the plate: its origin (u, s) = (0, 0) at DXF
    # (PUMP_X0, -(Y1 + 30)) -- the foot's free edge at the bottom, the leg's top edge at the top.
    bx, by = PUMP_X0, -(Y1 + 30.0 + bf["length"])
    def q(u, s):
        return (bx + u, by + s)
    d.rect("BRACKET", *q(0, 0), *q(bf["w"], bf["length"]))
    for u, s in bf["pump_holes"]:
        d.circle("BRACKET_HOLES", q(u, s), PUMP_HOLE)
    cu0, cs0, cu1, cs1 = bf["cut"]
    d.rect("BRACKET_HOLES", *q(cu0, cs0), *q(cu1, cs1))
    for u, s in bf["foot_holes"]:
        d.circle("BRACKET_HOLES", q(u, s), CSK_HOLE)
    d.line("BRACKET_BEND", q(-3, bf["bend_s"]), q(bf["w"] + 3, bf["bend_s"]))
    d.text("BRACKET_BEND", q(bf["w"] + 4, bf["bend_s"] - 1), 2.0,
           f"BEND UP 90 deg, inner R{_f(BEND_R)}; flat {_f(bf['length'])} at K {K_FACTOR} [A]")
    notes = [
        "WL-JUICER CHASSIS PLATE AND PUMP BRACKET (gen_juicer_plate.py; floorplan.md Sec.1.2). mm. Box frame: X from the left wall, Y from the feedthrough wall (drawn downwards).",
        "Every post, wall and standoff figure is from hardware/juicer/enclosure.json (Gainta drawing HQ011, +-0.3) "
        f"(sha256 {g['sha'][:16]}); the post holes take that tolerance.",
        f"PLATE: aluminium 5052-H32 or 6061-T6, {_f(E['plate'])} mm. BARE or chromate conversion coat "
        "(MIL-DTL-5541 Type II Class 3, conductive): NOT anodised, NOT painted -- it bonds the pump and the "
        "standoffs to the box through the posts.",
        "BRACKET: the same sheet and finish, bent up 90 deg. Tolerances: holes +-0.1, outline +-0.2, "
        "hole positions +-0.1.",
        f"PLATE_THRU {_f(POST_HOLE)}: {POST_SCREW} into the post's 3.2 x 8 hole, "
        f"{len(g['post_holes'])} places.",
        f"PLATE_CSK {_f(CSK_HOLE)}, countersunk 90 deg FROM BELOW: at H1-H6 to {_f(STANDOFF_CSK_DIA)} +-0.1 "
        f"(the head never proud), M3 x {_f(PLATE_SCREW)} countersunk (DIN 965) up into each 6 mm standoff "
        f"(Keystone 24431), the board on top with M3 x {_f(BOARD_SCREW)} pan head and washer: the two "
        f"screws never meet; at the bracket's foot to {_f(CSK_DIA)}, M3 x 8 countersunk with an M3 nyloc "
        "nut (2 places).",
        "The standoffs at H2, H4, H6 stand over posts: no screw into those posts; the plate is screwed to the other seven.",
        "Pump: 3 x M3 x 10 pan head and M3 nyloc nuts through the 9QX flange and the bracket (Boxer: head max 6.0 dia, 5.0 high).",
    ]
    for i, s in enumerate(notes):
        d.text("NOTES", (0, 20.0 + 5.0 * (len(notes) - i)), 2.5, s)
    return d.render()


# --- STEP -------------------------------------------------------------------------------------
def step_model(E: dict):
    import build123d as bd
    g, bf = geometry(E), bracket_flat()
    x0, y0, x1, y1, r = g["outline"]
    z0, t = g["plate_z"], g["plate_t"]
    # The model's Y is the box frame's Y (from the feedthrough wall), Z up from the floor.
    plate = bd.Box(x1 - x0, y1 - y0, t, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN))
    plate = plate.moved(bd.Location((x0, y0, z0)))
    plate = bd.fillet(plate.edges().filter_by(bd.Axis.Z), r)
    cuts = []
    for X, Y in g["post_holes"]:
        cuts.append(bd.Cylinder(POST_HOLE / 2, t * 3).moved(bd.Location((X, Y, z0 + t / 2))))
    for (X, Y), sink in ([(xy, STANDOFF_CSK_DIA) for xy in g["standoffs"].values()]
                         + [(xy, CSK_DIA) for xy in g["bracket_screws"]]):
        cuts.append(bd.Cylinder(CSK_HOLE / 2, t * 3).moved(bd.Location((X, Y, z0 + t / 2))))
        cone_h = (sink - CSK_HOLE) / 2
        cuts.append(bd.Cone(sink / 2, CSK_HOLE / 2, cone_h,
                            align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((X, Y, z0))))
    for c in cuts:
        plate = plate - c
    # The bracket: an L, its outer faces on the flange plane (Y = PUMP_FLANGE_Y) and on the plate.
    ztop = z0 + t
    leg = bd.Box(PUMP_W, T, LEG_H - BEND_R - T, align=(bd.Align.MIN, bd.Align.MAX, bd.Align.MIN)).moved(
        bd.Location((PUMP_X0, PUMP_FLANGE_Y, ztop + BEND_R + T)))
    foot = bd.Box(PUMP_W, FOOT_D - BEND_R - T, T, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)).moved(
        bd.Location((PUMP_X0, PUMP_FLANGE_Y - FOOT_D, ztop)))
    ro, ri = BEND_R + T, BEND_R
    axis_y, axis_z = PUMP_FLANGE_Y - ro, ztop + ro
    outer = bd.Cylinder(ro, PUMP_W, rotation=(0, 90, 0), align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    inner = bd.Cylinder(ri, PUMP_W, rotation=(0, 90, 0), align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN))
    quad = bd.Box(PUMP_W, ro, ro, align=(bd.Align.MIN, bd.Align.MIN, bd.Align.MAX))
    loc = bd.Location((PUMP_X0, axis_y, axis_z))
    bend = (outer.moved(loc) - inner.moved(loc)) & quad.moved(loc)
    bracket = leg + foot + bend
    cx = g["pump_cx"]
    for dx, v in ((-PUMP_HOLE_PITCH / 2, PUMP_HOLE_V), (PUMP_HOLE_PITCH / 2, PUMP_HOLE_V),
                  (0.0, PUMP_HOLE_V + PUMP_HOLE_RISE)):
        bracket = bracket - bd.Cylinder(PUMP_HOLE / 2, T * 3, rotation=(90, 0, 0)).moved(
            bd.Location((cx + dx, PUMP_FLANGE_Y - T / 2, ztop + v)))
    bracket = bracket - bd.Box(PUMP_CUT_W, T * 3, PUMP_CUT_H,
                               align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
        bd.Location((cx, PUMP_FLANGE_Y - T / 2, ztop + PUMP_HOLE_V + PUMP_CUT_BELOW)))
    for X, Y in g["bracket_screws"]:
        bracket = bracket - bd.Cylinder(CSK_HOLE / 2, T * 3).moved(bd.Location((X, Y, ztop + T / 2)))
    plate.label, bracket.label = "chassis plate", "pump bracket"
    return bd.Compound(children=[plate, bracket]), g["sha"]


def write_step(E: dict, path: Path = STEP_OUT) -> None:
    import build123d as bd
    model, sha = step_model(E)
    bd.export_step(model, str(path))
    text = path.read_text()
    # Reproducible: no time stamp, and the box table's hash in the description.
    text = re.sub(r"FILE_NAME\('[^']*','[^']*'", f"FILE_NAME('plate.step','2026-12-13T00:00:00'", text, count=1)
    text = re.sub(r"FILE_DESCRIPTION\(\('[^']*'\)", f"FILE_DESCRIPTION(('wl-juicer chassis plate and pump bracket; "
                  f"enclosure.json sha256 {sha}')", text, count=1)
    path.write_text(text)


def write_all(E: dict | None = None, step: bool = True) -> None:
    E = table() if E is None else E
    DXF_OUT.write_text(dxf_text(E))
    print(f"wrote {DXF_OUT}")
    if step:
        write_step(E)
        print(f"wrote {STEP_OUT}")


if __name__ == "__main__":
    write_all()
