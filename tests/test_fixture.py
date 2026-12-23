"""The ports' seating fixture SF1 (Step 9p Part B; design-review BL-43; floorplan.md Sec.2.2).

hardware/juicer/fixture.dxf is read with test_plate's DXF reader and checked against the board as
placed (juicer.kicad_pcb: the ports' axes and H1-H6) and the box table (enclosure.json), not against
the generator's own figures. The stack is checked against test_placement's own terms: the slots'
+-0.9 and the seating bar's JIG_TOL.
"""
from __future__ import annotations

import importlib.util
import math
import re
import sys

import pytest

from tests.test_placement import JIG_TOL, NUT_T, PLATE_TOL, SLOT_FLOAT_MIN, ST_STACK
from tests.test_placement import WALL_POS_TOL, WALL_POS_TOL_MEASURED
from tests.test_plate import JUICER, PCB, REPO_ROOT, board_holes, read_dxf, table

DXF = JUICER / "fixture.dxf"
STEP = JUICER / "fixture.step"
PORTS = ("U204", "U206", "U207")


def gen():
    sys.path.insert(0, str(REPO_ROOT / "hardware" / "gen"))
    spec = importlib.util.spec_from_file_location(
        "gen_juicer_fixture", REPO_ROOT / "hardware" / "gen" / "gen_juicer_fixture.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def port_axes(pcb_text: str) -> dict[str, float]:
    out = {}
    for m in re.finditer(r'\n\t\(footprint "[^"]*HFBR[^"]*"\n(.*?)\n\t\)\n', pcb_text, re.S):
        blk = m.group(1)
        at = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)", blk)
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        out[ref[1]] = float(at[1])
    return out


@pytest.fixture(scope="module")
def ents():
    return read_dxf(DXF.read_text())


@pytest.fixture(scope="module")
def pcb():
    return PCB.read_text()


def test_the_drawing_is_the_generators_and_the_model_is_todays():
    g = gen()
    E = table()
    assert g.dxf_text(E) == DXF.read_text()
    assert g.table_sha(E) in STEP.read_text()[:2000]


def test_the_keyed_cut_outs_copy_the_wall_at_the_ports(ents, pcb):
    """Three keyed holes, Ø9.80 with flats 8.0 (enclosure.json st_cutout), on the ports' axes as
    placed, at the board top + st_axis above the base's underside: base, standoff, board."""
    E = table()
    g = gen()
    arcs = [e for e in ents if e["type"] == "ARC" and e["layer"] == "WALL_KEYED"]
    flats = [e for e in ents if e["type"] == "LINE" and e["layer"] == "WALL_KEYED"]
    assert len(arcs) == 6 and len(flats) == 6
    centres = sorted({(round(e["10"], 3), round(e["20"], 3)) for e in arcs})
    radii = {round(e["40"], 3) for e in arcs}
    assert radii == {E["st_cutout"][0] / 2}
    widths = {round(abs(a["10"] - b["10"]), 3) for a in flats for b in flats
              if a is not b and abs(a["10"] - b["10"]) < E["st_cutout"][0]}
    assert widths == {E["st_cutout"][1]}
    axes = port_axes(pcb)
    assert sorted(x for x, _ in centres) == sorted(axes[u] for u in PORTS)
    wall_bottom = min(e["20"] for e in ents if e["layer"] == "WALL" and e["type"] == "LINE")
    heights = {round(z - wall_bottom, 3) for _, z in centres}
    assert heights == {round(g.BASE_T + E["standoff"] + 1.61 + E["st_axis"], 3)} == {18.71}


def test_the_datum_standoffs_stand_behind_h3_and_h5_by_the_screws_play(ents, pcb):
    """Every standoff under its hole, H3 and H5 0.96 behind their slots' centres (the board frame's
    y towards the wall; the drawing's y is -y): the screws bear on the slots' back ends when the
    nuts pull the ports to the wall, and the slots' centres then stand where the box's screws do."""
    g = gen()
    holes = board_holes(pcb)
    assert set(holes) == {f"H{i}" for i in range(1, 7)}
    csk = [(e["10"], -e["20"]) for e in ents if e["type"] == "CIRCLE" and e["layer"] == "BASE_CSK"
           and abs(2 * e["40"] - g.CSK_HOLE) < 1e-6]
    assert len(csk) == 6
    assert g.DATUM_SHIFT == pytest.approx(4.9 / 2 - 2.98 / 2) == 0.96
    for h, (x, y) in holes.items():
        want = (x, y - g.DATUM_SHIFT) if h in ("H3", "H5") else (x, y)
        assert any(math.hypot(a - want[0], b - want[1]) < 0.01 for a, b in csk), (h, want)


def test_the_seating_plane_is_the_wall_and_the_nut_fits(ents):
    """The base's end face is the wall's inner face (wall_y), the wall is the box's nominal 2.5, and
    the C&K nut sits on the thread with it as in the box: 2.5 + 2.29 <= 5.1."""
    g = gen()
    E = table()
    plane = E["panel_face_y"] - E["board_origin"][1]
    base_y = [-e[k] for e in ents if e["layer"] == "BASE" and e["type"] == "LINE" for k in ("20", "21")]
    assert max(base_y) == pytest.approx(plane)
    assert g.WALL_T == E["wall"] and g.WALL_T + NUT_T <= ST_STACK


def test_the_windows_open_every_port_pin_and_the_screws_miss_them(pcb):
    """The iron reaches every pin of the three ports through the base; the wall's two tapped holes
    in the end face miss the windows and H5's countersink."""
    g = gen()
    geo = g.geometry(table())
    for u, x in port_axes(pcb).items():
        x0, y0, x1, y1 = geo["windows"][u]
        # the pads: 1.7 square on 2.54 x 2.54, pin 1 at 132.81, rotated: x +-4.66, y 131.96-136.2
        assert x0 <= x - 4.66 - 1.5 and x + 4.66 + 1.5 <= x1
        assert y0 <= 131.96 - 1.5 and 136.2 + 1.5 <= y1
        assert geo["plane"] - y1 >= g.WINDOW_WEB - 1e-9
    h5 = geo["standoffs"]["H5"]
    for sx in g.WALL_SCREWS_X:
        tap = (sx - g.WALL_TAP / 2, geo["plane"] - g.WALL_TAP_DEPTH, sx + g.WALL_TAP / 2, geo["plane"])
        for x0, y0, x1, y1 in geo["windows"].values():
            assert tap[2] < x0 or tap[0] > x1 or tap[3] < y0 or tap[1] > y1
        assert h5[0] - g.STANDOFF_CSK_DIA / 2 > tap[2] or tap[1] > h5[1] + g.STANDOFF_CSK_DIA / 2


def test_the_stack_holds_against_the_slots_at_the_drawings_tolerance():
    """The faces' common offset against the slots' centres, in the box: the fixture's own terms
    (faces on its wall; its end face to its datum holes; the standoffs on them; the slot's back end;
    the screw's diameter) + the panel face's place + the chassis plate. Inside the slots' +-0.9 at the
    drawing's +-0.3 on the wall (Step 9q, R-L107); outside the +-0.6 the slots gave before it (floorplan Sec.2.2). The faces' term is the
    seating bar's JIG_TOL, so the seat budget's 0.30 residual is the fixture's."""
    g = gen()
    assert list(g.STACK.values())[0] == JIG_TOL
    measured = g.stack(WALL_POS_TOL_MEASURED, PLATE_TOL)
    unmeasured = g.stack(WALL_POS_TOL, PLATE_TOL)
    assert measured == {"placed": 0.253, "common": 0.453}
    assert unmeasured["common"] == 0.653 and 0.6 < unmeasured["common"] <= SLOT_FLOAT_MIN
    assert "M7 measured" not in DXF.read_text()
