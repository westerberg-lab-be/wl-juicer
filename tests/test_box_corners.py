"""Step 9q Part A (ruling R-L107): the box fit at the manufacturer's drawing alone.

The owner will not measure the box, so M1-M11 (floorplan.md Sec.1.1) are Gainta drawing HQ011's
figures at its full tolerances: +-0.3 on every dimension, +-0.1 on hole diameters. Each test takes one
or more of them to every corner and has a negative control. What the drawing cannot settle is a fit-up
step at assembly (floorplan.md Sec.2.5), named here where a corner needs it.
"""
from __future__ import annotations

import itertools
import math

import pytest

import tests.test_placement as TP
from tests.test_placement import BOARD_T, NUT_T, OUTLINE_TOL, PLATE_TOL, SCREW_D, ST_AXIS, ST_STACK
from tests.test_plate import circles, read_dxf, DXF as PLATE_DXF

BOX_TOL = 0.3                 # HQ011's note 2: all dimensions but hole diameters
POST_SCREW, POST_HEAD = 3.5, 7.0          # the plate's M3.5 pan head into the posts
SPREAD_MAX = 0.30             # SF1: a port may stand this far behind the plane of the others
WALL_CORNER_MIN = 2.2         # the drawing's thinnest wall: facing never goes below it
E = TP.ENC
# The board in the box, from its plate: the post's place, the plate's holes; the board's slots across.
SLOT_X = (3.7 - SCREW_D) / 2


@pytest.fixture(scope="module")
def board():
    return TP._real()


def post_hole() -> float:
    (d,) = {round(c[2], 3) for c in circles(read_dxf(PLATE_DXF.read_text()), "PLATE_THRU")}
    return d


# --- M6: the posts' places, against the plate's seven screw holes -----------------------------
def post_faults(hole: float) -> list[str]:
    out = []
    need = math.hypot(BOX_TOL, BOX_TOL) + math.hypot(PLATE_TOL, PLATE_TOL)       # post, and the plate's hole
    have = (hole - 0.1 - POST_SCREW) / 2                                         # the hole's own +-0.1
    if have < need - 1e-9:
        out.append(f"a post {need:.3f} off meets the {hole} hole's {have:.3f}")
    if POST_HEAD / 2 - (hole / 2 + (hole - POST_SCREW) / 2) < 0.4:               # the head at the hole's side
        out.append(f"the {POST_HEAD} head does not cover the {hole} hole")
    return out


def test_m6_the_plate_takes_the_posts_wherever_the_drawing_lets_them_stand():
    assert post_faults(post_hole()) == []
    assert len(post_faults(4.0)) == 1                        # the hole until Step 9q
    assert len(post_faults(5.6)) == 1                        # and one too wide for the head


# --- M4: the wall, the nut, and a port that stands back ---------------------------------------
def thread_faults(wall: float, back: float) -> list[str]:
    """A port `back` behind the wall's inner face: its nut has all its thread only if wall + shim + nut
    stay within Broadcom's 5.1."""
    return [] if wall + back + NUT_T <= ST_STACK + 1e-9 else [f"{wall + back + NUT_T:.2f} > {ST_STACK}"]


def test_m4_the_nut_fits_the_drawings_thickest_wall_and_past_2_5_a_shim_does_not():
    thick, thin = E["wall"] + BOX_TOL, E["wall"] - BOX_TOL
    assert thread_faults(thick, 0.0) == [] and round(ST_STACK - thick - NUT_T, 3) == 0.01
    assert thread_faults(2.82, 0.0)                          # past the C&K nut's 2.81
    # A port SPREAD_MAX back: shimmed at <= 2.50; past that a shim does not fit and the owner is
    # asked (R-L96: no spot-face). The option to put to them, facing the inner wall by the gap, would work at every wall.
    assert thread_faults(2.5, SPREAD_MAX) == [] and thread_faults(thick, SPREAD_MAX)
    for wall in (2.51, 2.6, 2.7, thick):
        faced = wall - SPREAD_MAX
        assert faced >= WALL_CORNER_MIN and thread_faults(faced, 0.0) == [] == thread_faults(wall, 0.0)
    assert 2.4 - SPREAD_MAX < WALL_CORNER_MIN <= thin        # a thin wall is shimmed


# --- M7: the panel face, against the slots ----------------------------------------------------
def test_m7_the_slots_leave_room_past_the_drawings_common_offset(board):
    common = TP.seat_budget(board, jig=True, wall_pos_tol=BOX_TOL)["common"] + 0.003      # SF1's own 0.253
    assert round(common, 3) == 0.653 and TP.check_holes_float_to_the_seat(board) == []
    spare = TP.SLOT_FLOAT_MIN - common
    assert spare == pytest.approx(0.247)
    # An undrawn draft moves the wall outwards at the ports' height. The slots alone take 0.62 degrees;
    # past that the plate slides on its seven screws (floorplan Sec.2.5, step 4).
    z = E["post_h"] + E["plate"] + E["standoff"] + BOARD_T + ST_AXIS
    assert 0.6 < math.degrees(math.atan(spare / z)) < 0.7
    slide = (post_hole() - POST_SCREW) / 2 - BOX_TOL - PLATE_TOL
    assert z * math.tan(math.radians(1.0)) <= spare + slide  # a 1 degree casting draft


# --- M1, M2, M8, M10: the walls and the corner ------------------------------------------------
def wall_faults(b: TP.Board, tol: float, x_play: float) -> list[str]:
    """The board against the right wall, the panel wall and the R3 corner between them, with the walls
    `tol` nearer, the radius `tol` larger, and the board x_play off its place towards the wall."""
    x1, y1 = b.edge[2] + OUTLINE_TOL, b.edge[3] + OUTLINE_TOL
    gx = TP.right_wall_x() - tol - PLATE_TOL - x_play - x1
    gy = TP.wall_y() - y1 - (TP.ST_BODY_TOL + TP.ST_LAND_TOL + TP.ST_PIN_FLOAT)
    out = [f"{n} wall {g:.2f}" for n, g in (("right", gx), ("panel", gy)) if g < 0.2]
    R = E["corner_r"] + tol
    cx, cy = x1 + gx - R, y1 + gy - R                        # the corner's centre, in the board's frame
    shift = OUTLINE_TOL
    pts = [p for e in TP._edges(b.outline) for p in e]
    if any(x + shift > cx and y + shift > cy and math.hypot(x + shift - cx, y + shift - cy) > R for x, y in pts):
        out.append("the board reaches into the corner radius")
    return out


def test_m8_m10_the_board_clears_the_right_wall_and_the_corner(board):
    slide = (post_hole() - POST_SCREW) / 2
    assert wall_faults(board, BOX_TOL, SLOT_X + slide) == []         # everything against it at once
    assert wall_faults(board, 1.0, SLOT_X + slide)                   # negative control


def test_m1_m2_the_plate_and_the_board_go_in(board):
    xs = [v for e in read_dxf(PLATE_DXF.read_text()) if e["layer"] == "PLATE" and e["type"] == "LINE"
          for v in (e["10"], e["11"])]
    ys = [-v for e in read_dxf(PLATE_DXF.read_text()) if e["layer"] == "PLATE" and e["type"] == "LINE"
          for v in (e["20"], e["21"])]
    for i, v in enumerate((xs, ys)):
        size = max(v) - min(v) + 2 * OUTLINE_TOL
        assert size <= E["inside"][i] - BOX_TOL
        assert size > E["inside"][i] - 2.0                          # control: a 2 mm short box refuses it
    assert TP.insertion_faults_st(TP.port_insertion(board, E["inside"][1], BOX_TOL)) == []
    assert TP.insertion_faults_st(TP.port_insertion(board, E["inside"][1] - 5.0, BOX_TOL))


# --- M3, M5, M11: heights ---------------------------------------------------------------------
def test_m3_m5_the_board_clears_the_lid_at_every_corner():
    """The board side only: HS1/HS2 (38.1) under the lid's 8 mm posts. The pump's top is scaled [S], so
    it stays a dry-fit check with the lid on (floorplan Sec.2.5, step 0)."""
    top = E["post_h"] + E["plate"] + E["standoff"] + BOARD_T + 38.1
    lid = E["height"] - BOX_TOL - 8.0 - BOX_TOL              # the lid's posts' ends
    assert top + axis_spread() < lid
    assert top + 35.0 + axis_spread() > lid                  # control: a 73 mm heatsink would not clear


def axis_spread() -> float:
    """What moves the ports' axes off 22.71 above the floor: post, plate, standoff, board, each +-."""
    return BOX_TOL + 0.08 + 0.1 + 0.16


def test_m5_m11_a_fixed_height_does_not_enter_so_the_cut_outs_are_marked_from_the_stack():
    """The thread has 0.14 mm a side; the stack moves 0.64. Cut-outs at the nominal 22.71 would miss."""
    room = (E["st_cutout"][0] - TP.ST_THREAD_D) / 2
    assert round(room, 3) == 0.138 and axis_spread() > room
    # Marked from the stack the post's and the board's terms go; a cut-out marked 0.3 off is filed
    # round: the nut's across-flats still bears on >= 0.9 mm a side.
    assert (TP.NUT_AF - E["st_cutout"][0]) / 2 - 0.3 >= 0.9
    assert (TP.NUT_AF - E["st_cutout"][0]) / 2 - 1.0 < 0.9


def test_no_document_waits_for_the_owner_to_measure():
    root = TP.REPO_ROOT
    for f in ("hardware/juicer/enclosure.json", "hardware/juicer/floorplan.md", "hardware/procurement-check.md",
              "hardware/juicer/plate.dxf", "hardware/juicer/fixture.dxf", "hardware/juicer/juicer-bom.csv",
              "docs/superpowers/specs/2026-09-12-wl-juicer-design.md", "wl.yaml", "hardware/part-selection.md"):
        text = " ".join((root / f).read_text().split())
        for phrase in ("until the owner measures", "after the box is measured", "until M4 measures",
                       "M7 must be measured", "the owner measures his box"):
            assert phrase not in text, f"{f}: '{phrase}'"
