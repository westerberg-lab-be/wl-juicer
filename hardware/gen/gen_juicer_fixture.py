"""Generator for the ports' seating fixture, SF1 (Step 9p Part B; design-review BL-43).

PCBWay solders U204, U206 and U207 with their faces clamped to a copy of the panel wall, so that the
three faces lie on one plane and their axes on the wall's cut-outs. The owner's answer of 2026-12-19:
"PCBWay, with our fixture". This draws that fixture.

    python3 hardware/gen/gen_juicer_fixture.py      writes hardware/juicer/fixture.dxf and fixture.step

TWO PARTS, both 5052 aluminium, both cut from this drawing (floorplan.md Sec.2.2, remedy 1):
    BASE   6.0 mm. The board stands on six Keystone 24431 standoffs on it, as on the chassis plate. Its
           END FACE is the seating plane: it lies where the wall's inner face lies, wall_y in the board
           frame, so the plane and the standoffs' holes are cut in one part.
    WALL   2.5 mm, the box's nominal wall, so the C&K nut sits on the thread as it will in the box
           (2.5 + 2.29 <= 5.1). Three keyed cut-outs, Ø9.80 with flats 8.0 apart (enclosure.json
           st_cutout), at the ports' x and at the board top + st_axis. Screwed to the base's end
           face with two M3 x 6 countersunk screws; its inner face bears on that face.

THE TWO LOCATING FEATURES TO THE BOARD are the standoffs under H3 and H5, the two slots along the panel
edge, with the board's own M3 x 4 pan-head screws in them. They stand DATUM_SHIFT nearer the back
edge than the slots' centres: when the three nuts pull the ports, and the board with them, towards the
wall, each screw's shank bears on its slot's back end, and the board then stands where the box puts it,
the slots' centres on the screws. So the fixture references the slots, as the box does, and not the
board's outline. The other four standoffs (H1, H2, H4, H6) only carry the board: no screw.

The board frame throughout (gen_juicer_pcb.py): x right, y from the back edge towards the panel; z up
from the base's underside. Every box figure comes from hardware/juicer/enclosure.json through
gen_juicer_pcb.walls(), as the plate's does; `stack()` gives the tolerance stack that the tests hold.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_juicer_pcb as G  # noqa: E402
from gen_juicer_plate import CSK_HOLE, STANDOFF_CSK_DIA, Dxf, _f, table, table_sha  # noqa: E402

DXF_OUT = ROOT / "hardware" / "juicer" / "fixture.dxf"
STEP_OUT = ROOT / "hardware" / "juicer" / "fixture.step"

BOARD_T = 1.61                 # the board, as gen_juicer_pcb's BOARD_TOP_Z takes it
BASE_T = 6.0                   # 5052-H32, 6.0 mm: thick enough to tap the wall's two M3 into its end face
WALL_T = 2.5                   # the box's nominal wall (enclosure.json "wall")
WALL_X = (100.0, 172.0)        # the wall's extent along the panel, board frame
WALL_H = 30.0                  # above the base's underside: the nuts' corners reach 18.71 + 7.15
WALL_SCREWS_X = (125.0, 147.0)  # between the ports' nuts (14.29 across corners)
WALL_SCREW_Z = BASE_T / 2      # in the end face's mid-thickness
WALL_TAP, WALL_TAP_DEPTH = 2.5, 5.0       # M3 tapping drill; 5 deep, clear of H5's countersink
WALL_CSK = (3.4, 6.6)          # M3 clearance, 90 deg countersink from outside: M3 x 6 DIN 965
BASE_MARGIN = 2.0              # the base's outline round the board's own, at the sides and back

# The datum (the slots' back ends). Slot 4.9 long in y (gen_juicer_pcb MountingHole_3.7x4.9mm_SlotY);
# an M3 6g screw's major diameter 2.874-2.980 (ISO 965-2), so its shank bears on the back end with its
# centre 4.9/2 - 2.98/2 = 0.96 behind the slot's centre.
SLOT_L, SLOT_W = 4.9, 3.7
M3_MAJOR = (2.874, 2.980)
DATUM_SHIFT = round(SLOT_L / 2 - M3_MAJOR[1] / 2, 3)     # 0.96
DATUM_HOLES = ("H3", "H5")

# Soldering windows through the base under each port's pins: x +-6.5 round the axis (the pins span
# +-3.81 and their pads +-4.66), y from 128.0 to 3.5 short of the end face.
WINDOW_HALF_X = 6.5
WINDOW_Y0 = 128.0
WINDOW_WEB = 3.5

# --- the tolerance stack, y (the faces' common offset against the slots' centres) ----------------
# Each term is half a band, mm. [A] assumed, [C] calculated, [P] printed.
STACK = {
    "faces on the wall plate (nut snug; a 0.05 feeler must not enter) [A]": 0.05,
    "base: end face to the datum standoffs' holes, milled (CNC) in one setup [A]": 0.05,
    "standoff on its countersunk hole [A]": 0.05,
    "slot's back end to its centre: half PCBWay's +-0.1 on the slot's length [A]": 0.05,
    "M3 shank radius: 6g major 2.874-2.980 [C]": round((M3_MAJOR[1] - M3_MAJOR[0]) / 2, 3),
}


def stack(wall_pos_tol: float, plate_tol: float = 0.1) -> dict:
    """The fixture's own band, and the common offset the box's slots must take with it: the fixture's
    terms + the panel face's place (M7: the drawing's 0.3; nobody measures it, ruling R-L107) + the chassis plate and its standoffs
    (test_placement PLATE_TOL)."""
    placed = round(sum(STACK.values()), 3)
    return {"placed": placed, "common": round(placed + wall_pos_tol + plate_tol, 3)}


def axis_z(E: dict) -> float:
    """The ports' axis above the base's underside: base, standoff, board, the part's 5.1."""
    return round(BASE_T + E["standoff"] + BOARD_T + E["st_axis"], 3)


def geometry(E: dict) -> dict:
    w = G.walls(E)
    holes = dict(w["holes"])
    standoffs = {h: (x, round(y - DATUM_SHIFT, 3) if h in DATUM_HOLES else y) for h, (x, y) in holes.items()}
    ports = {u: x for u, (x, _y, _r) in w["panel"].items()}
    plane = w["wall_y"]
    back = w["back"]
    windows = {u: (x - WINDOW_HALF_X, WINDOW_Y0, x + WINDOW_HALF_X, round(plane - WINDOW_WEB, 3))
               for u, x in ports.items()}
    return {
        "base": (-BASE_MARGIN, round(back - BASE_MARGIN, 3), G.W + BASE_MARGIN, plane),
        "plane": plane, "standoffs": standoffs, "slots": holes, "ports": ports, "windows": windows,
        "axis_z": axis_z(E), "cutout": tuple(E["st_cutout"]), "sha": table_sha(E),
    }


def keyed(d: Dxf, layer: str, cx: float, cy: float, dia: float, flats: float) -> None:
    """A Ø`dia` hole with two vertical flats `flats` apart (enclosure.json st_cutout)."""
    r, h = dia / 2, flats / 2
    a = math.degrees(math.acos(h / r))
    y0 = r * math.sin(math.radians(a))
    d.arc(layer, (cx, cy), r, a, 180 - a)
    d.arc(layer, (cx, cy), r, 180 + a, 360 - a)
    d.line(layer, (cx + h, cy - y0), (cx + h, cy + y0))
    d.line(layer, (cx - h, cy - y0), (cx - h, cy + y0))


LAYERS = {"BASE": 7, "BASE_CSK": 5, "BASE_WINDOW": 1, "WALL": 7, "WALL_KEYED": 1, "WALL_CSK": 5,
          "BOARD_REFERENCE": 8, "NOTES": 7}


class FixtureDxf(Dxf):
    """plate.dxf's writer with this drawing's layers."""

    def render(self) -> str:
        layers = "\n".join(f"0\nLAYER\n2\n{n}\n70\n0\n62\n{c}\n6\nCONTINUOUS" for n, c in LAYERS.items())
        return ("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n"
                f"0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLAYER\n70\n{len(LAYERS)}\n{layers}\n0\nENDTAB\n0\nENDSEC\n"
                "0\nSECTION\n2\nENTITIES\n" + "\n".join(self.ents) + "\n0\nENDSEC\n0\nEOF\n")


def dxf_text(E: dict) -> str:
    g = geometry(E)
    d = FixtureDxf()
    x0, y0, x1, y1 = g["base"]
    # The base, from above, in the board frame drawn downwards (DXF y = -y), as plate.dxf is.
    d.rect("BASE", x0, -y1, x1, -y0)
    for h, (x, y) in g["standoffs"].items():
        d.circle("BASE_CSK", (x, -y), CSK_HOLE)
        d.circle("BASE_CSK", (x, -y), STANDOFF_CSK_DIA)
        tag = "DATUM" if h in DATUM_HOLES else "support"
        d.text("NOTES", (x + 4.0, -y - 1.0), 2.0, f"{h} {tag}")
    for u, (wx0, wy0, wx1, wy1) in g["windows"].items():
        d.rect("BASE_WINDOW", wx0, -wy1, wx1, -wy0)
    for x in WALL_SCREWS_X:
        d.line("BASE_WINDOW", (x - WALL_TAP / 2, -y1), (x - WALL_TAP / 2, -(y1 - WALL_TAP_DEPTH)))
        d.line("BASE_WINDOW", (x + WALL_TAP / 2, -y1), (x + WALL_TAP / 2, -(y1 - WALL_TAP_DEPTH)))
        d.text("NOTES", (x - 6.0, -y1 + 1.0), 1.5, f"M3 x {_f(WALL_TAP_DEPTH)} in end face")
    # The board, for checking only: its outline, its slots and the ports' bodies.
    d.rect("BOARD_REFERENCE", 0.0, -140.0, G.W, -g["base"][1] - BASE_MARGIN)
    for h, (x, y) in g["slots"].items():
        d.rect("BOARD_REFERENCE", x - SLOT_W / 2, -y - SLOT_L / 2, x + SLOT_W / 2, -y + SLOT_L / 2)
    for u, x in g["ports"].items():
        d.rect("BOARD_REFERENCE", x - 6.35, -g["plane"], x + 6.35, -(g["plane"] - 12.7))
        d.text("NOTES", (x - 4.0, -g["plane"] + 14.5), 2.0, u)
    # The wall, seen from inside the box (x as the board's, z up), drawn below the base.
    oz = -(g["plane"] + 30.0 + WALL_H)
    d.rect("WALL", WALL_X[0], oz, WALL_X[1], oz + WALL_H)
    dia, flats = g["cutout"]
    for u, x in g["ports"].items():
        keyed(d, "WALL_KEYED", x, oz + g["axis_z"], dia, flats)
        d.text("NOTES", (x - 4.0, oz + g["axis_z"] + 7.5), 2.0, u)
    for x in WALL_SCREWS_X:
        d.circle("WALL_CSK", (x, oz + WALL_SCREW_Z), WALL_CSK[0])
        d.circle("WALL_CSK", (x, oz + WALL_SCREW_Z), WALL_CSK[1])
    st = stack(0.3)          # the drawing's tolerance on the panel face (floorplan.md Sec.1.1, M7)
    notes = [
        "WL-JUICER PORT SEATING FIXTURE SF1 (gen_juicer_fixture.py; floorplan.md Sec.2.2; design-review BL-43). mm.",
        f"From hardware/juicer/enclosure.json (sha256 {g['sha'][:16]}). Board frame: x right, y towards the panel (drawn downwards).",
        f"BASE: 5052-H32 aluminium {_f(BASE_T)}, bare. Its END FACE (y {_f(g['plane'])}) is the seating plane: square to the top face "
        "within 0.05, straight within 0.05. Holes +-0.05 to the end face. MILLED (CNC): the end face and the six "
        "holes in one setup; a laser-cut part does not hold +-0.05.",
        f"BASE_CSK {_f(CSK_HOLE)}, countersunk 90 deg from below to {_f(STANDOFF_CSK_DIA)}: M3 x 8 countersunk (DIN 965) up into a "
        "Keystone 24431 standoff (6 mm, M3 F-F), six places.",
        f"H3 and H5 are the DATUM: {_f(DATUM_SHIFT)} behind the slots' centres. The board's own M3 x 4 pan head + washer go "
        "through those two slots only; H1, H2, H4, H6 carry the board, no screw.",
        f"BASE_WINDOW: through, for the iron, under each port's pins. Two M3 tapped {_f(WALL_TAP_DEPTH)} deep in the end face "
        f"at x {', '.join(_f(x) for x in WALL_SCREWS_X)}, z {_f(WALL_SCREW_Z)}.",
        f"WALL: 5052-H32 {_f(WALL_T)}, bare, flat within 0.05 over the three cut-outs. WALL_KEYED: dia {_f(dia)} with flats "
        f"{_f(flats)} apart, vertical; centres {_f(g['axis_z'])} above the wall's lower edge; +-0.05, MILLED (CNC).",
        f"WALL_CSK {_f(WALL_CSK[0])}, countersunk 90 deg from outside to {_f(WALL_CSK[1])}: M3 x 6 countersunk into the base's "
        "end face. The wall's lower edge flush with the base's underside; its inner face on the end face.",
        "USE: board on the standoffs, the three ports in their holes, threads through the wall; C&K 472706201 nuts "
        "finger-tight; push the board to the wall by hand until both datum screws bear, and snug them; only then "
        "the nuts to 0.3 N.m (the nut must not pull the board through the unsoldered pins).",
        "Then a 0.05 mm feeler must not enter at any port's face, nor between either datum screw and its slot's back end: "
        "if it does, STOP and ask the lab. Solder from below through the windows.",
        f"Stack: the fixture places the faces +-{_f(st['placed'])} against the slots' centres; in the box +-{_f(st['common'])} "
        "at the box drawing's +-0.3, inside the slots' +-0.9.",
    ]
    for i, s in enumerate(notes):
        d.text("NOTES", (0, 20.0 + 5.0 * (len(notes) - i)), 2.5, s)
    return d.render()


def step_model(E: dict):
    import build123d as bd
    g = geometry(E)
    x0, y0, x1, y1 = g["base"]
    A = (bd.Align.MIN, bd.Align.MIN, bd.Align.MIN)
    base = bd.Box(x1 - x0, y1 - y0, BASE_T, align=A).moved(bd.Location((x0, y0, 0.0)))
    for x, y in g["standoffs"].values():
        base = base - bd.Cylinder(CSK_HOLE / 2, BASE_T * 3).moved(bd.Location((x, y, BASE_T / 2)))
        cone_h = (STANDOFF_CSK_DIA - CSK_HOLE) / 2
        base = base - bd.Cone(STANDOFF_CSK_DIA / 2, CSK_HOLE / 2, cone_h,
                              align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(bd.Location((x, y, 0.0)))
    for wx0, wy0, wx1, wy1 in g["windows"].values():
        base = base - bd.Box(wx1 - wx0, wy1 - wy0, BASE_T * 3,
                             align=(bd.Align.MIN, bd.Align.MIN, bd.Align.CENTER)).moved(bd.Location((wx0, wy0, BASE_T / 2)))
    for x in WALL_SCREWS_X:
        base = base - bd.Cylinder(WALL_TAP / 2, WALL_TAP_DEPTH, rotation=(90, 0, 0),
                                  align=(bd.Align.CENTER, bd.Align.CENTER, bd.Align.MIN)).moved(
            bd.Location((x, y1, WALL_SCREW_Z)))
    wall = bd.Box(WALL_X[1] - WALL_X[0], WALL_T, WALL_H, align=A).moved(bd.Location((WALL_X[0], y1, 0.0)))
    dia, flats = g["cutout"]
    for x in g["ports"].values():
        key = bd.Cylinder(dia / 2, WALL_T * 3, rotation=(90, 0, 0)) & bd.Box(flats, WALL_T * 3, dia)
        wall = wall - key.moved(bd.Location((x, y1 + WALL_T / 2, g["axis_z"])))
    for x in WALL_SCREWS_X:
        wall = wall - bd.Cylinder(WALL_CSK[0] / 2, WALL_T * 3, rotation=(90, 0, 0)).moved(
            bd.Location((x, y1 + WALL_T / 2, WALL_SCREW_Z)))
    base.label, wall.label = "fixture base", "fixture wall"
    return bd.Compound(children=[base, wall]), g["sha"]


def write_step(E: dict, path: Path = STEP_OUT) -> None:
    import build123d as bd
    model, sha = step_model(E)
    bd.export_step(model, str(path))
    text = path.read_text()
    text = re.sub(r"FILE_NAME\('[^']*','[^']*'", "FILE_NAME('fixture.step','2026-12-19T00:00:00'", text, count=1)
    text = re.sub(r"FILE_DESCRIPTION\(\('[^']*'\)", "FILE_DESCRIPTION(('wl-juicer port seating fixture SF1; "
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
