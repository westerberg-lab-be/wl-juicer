"""The chassis plate and pump bracket (Step 9n Part 2, fix round 2; the owner's mounting A).

hardware/juicer/plate.dxf is read with this file's own small DXF reader, and checked against the
board (hardware/juicer/juicer.kicad_pcb, its H1-H6) and the box table (hardware/juicer/enclosure.json),
not against the generator's own figures: the standoff holes must stand under the board's slots,
and the post holes on the table's posts. The last tests regenerate the drawing and compare it,
and check that plate.step was made from today's table.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
JUICER = REPO_ROOT / "hardware" / "juicer"
DXF = JUICER / "plate.dxf"
STEP = JUICER / "plate.step"
PCB = JUICER / "juicer.kicad_pcb"
TABLE = JUICER / "enclosure.json"

WALL_CLEAR_MIN = 0.8          # the plate's edge at least this far inside the walls at the floor
CORNER_CLEAR_MIN = 0.5        # and this far inside the box's corner radius
POST_SCREW_HOLE = (4.65, 5.0)  # Step 9q: an M3.5 at the drawing's post tolerance (test_box_corners), under a 7.0 head
CSK = (3.4, 5.7)              # M3 clearance; the standoffs' countersink (fix round 4, I-7)
# I-7: the two M3 screws in each 6 mm standoff, at every corner of their tolerances. ISO 4759-1 grade A
# lengths js15 (+-0.24 up to 6 mm); ISO 7089 M3 washer 0.45-0.55; DIN 965 M3 head 5.2-5.5; PCBWay's
# board 1.61 +-10 %; EN 485-4 2 mm sheet +-0.08; the countersink cut to +-0.1 [A].
SCREW_LEN_TOL, WASHER_T, CSK_HEAD = 0.24, (0.45, 0.55), (5.2, 5.5)
BOARD_T, PLATE_T_TOL, SINK_TOL = (1.45, 1.77), 0.08, 0.1
# Re-review 3, N-11: the standoff's own length. Keystone's drawing (catalogue M65/K75 p.87, the
# DigiKey datasheet for 24431) prints no tolerance, nor do its standoff pages 70-88; ISO 2768-m
# for a 6 mm length, +-0.1, is taken [A]. At +-0.1 the fix-round-4 pair (M3 x 4 pan, M3 x 5
# countersunk) meets by 0.06, so fix round 6 shortens the countersunk screw to M3 x 4.
STANDOFF_LEN_TOL = 0.1
SCREW_GAP_MIN = 0.0           # the two screw ends never meet
ENGAGE_MIN = 1.4              # mm of thread in the standoff, each screw, thinnest corner [A]: ~3 pitches
BOXER = {"pitch": 32.0, "rise": 52.0, "hole": 3.6, "cut": (37.0, 44.0), "below": 4.0}   # 9802.7[X]0


def table() -> dict:
    return json.loads(TABLE.read_text())["table"]


def read_dxf(text: str) -> list[dict]:
    """Entities of an R12 DXF: {"type", "layer", codes...} (numbers as floats)."""
    lines = text.splitlines()
    pairs = [(lines[i].strip(), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    out, cur, in_ent = [], None, False
    for code, val in pairs:
        if code == "2" and val == "ENTITIES":
            in_ent = True
            continue
        if not in_ent:
            continue
        if code == "0":
            if cur:
                out.append(cur)
            cur = None if val in ("ENDSEC", "EOF") else {"type": val}
            if val == "ENDSEC":
                in_ent = False
        elif cur is not None:
            cur["layer" if code == "8" else code] = val if code in ("8", "1") else float(val)
    return out


def circles(ents, layer, d=None):
    return [(e["10"], -e["20"], 2 * e["40"]) for e in ents
            if e["type"] == "CIRCLE" and e["layer"] == layer and (d is None or abs(2 * e["40"] - d) < 1e-6)]


def board_holes(pcb_text: str) -> dict[str, tuple[float, float]]:
    out = {}
    for m in re.finditer(r'\n\t\(footprint "[^"]*MountingHole[^"]*"\n(.*?)\n\t\)\n', pcb_text, re.S):
        blk = m.group(1)
        at = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)", blk)
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        out[ref[1]] = (float(at[1]), float(at[2]))
    return out


def plate_faults(dxf_text: str, pcb_text: str, E: dict) -> list[str]:
    """Everything that would make the plate disagree with the board or the box."""
    ents = read_dxf(dxf_text)
    out = []
    ox, oy = E["board_origin"]
    holes = board_holes(pcb_text)
    if len(holes) != 6:
        out.append(f"{len(holes)} mounting holes on the board")
    csk = circles(ents, "PLATE_CSK", CSK[0])
    sinks = circles(ents, "PLATE_CSK", CSK[1])
    for h, (x, y) in holes.items():
        X, Y = x + ox, y + oy
        if not any(math.hypot(X - a, Y - b) < 0.01 for a, b, _ in csk):
            out.append(f"no standoff hole under {h} at box ({X:.2f}, {Y:.2f})")
        if not any(math.hypot(X - a, Y - b) < 0.01 for a, b, _ in sinks):
            out.append(f"the standoff hole under {h} is not countersunk")
    thru = circles(ents, "PLATE_THRU")
    for X, Y, d in thru:
        if not POST_SCREW_HOLE[0] <= d <= POST_SCREW_HOLE[1]:
            out.append(f"post hole at ({X}, {Y}) is {d} mm")
    posts = [tuple(p) for p in E["posts_long"] + E["posts_short"]]
    for X, Y in posts:
        on_hole = any(math.hypot(X - a, Y - b) < 0.01 for a, b, _ in thru)
        under = any(math.hypot(X - a, Y - b) < 0.01 for a, b, _ in csk)
        if on_hole == under:
            out.append(f"post ({X}, {Y}): {'both a screw and a standoff' if on_hole else 'neither a screw nor a standoff'}")
    for X, Y, _ in thru:
        if not any(math.hypot(X - a, Y - b) < 0.01 for a, b in posts):
            out.append(f"post hole at ({X}, {Y}) is on no post")
    if len(thru) < 7:
        out.append(f"the plate is screwed to {len(thru)} posts")
    # The outline: inside the walls, and inside each corner's radius.
    pts = []
    for e in ents:
        if e["layer"] != "PLATE":
            continue
        if e["type"] == "LINE":
            pts += [(e["10"], -e["20"]), (e["11"], -e["21"])]
        elif e["type"] == "ARC":
            a0, a1 = e["50"], e["51"] if e["51"] > e["50"] else e["51"] + 360
            pts += [(e["10"] + e["40"] * math.cos(math.radians(a)), -(e["20"] + e["40"] * math.sin(math.radians(a))))
                    for a in [a0 + (a1 - a0) * i / 16 for i in range(17)]]
    X1, Y1 = E["inside"]
    r = E["corner_r"]
    for X, Y in pts:
        if min(X, Y, X1 - X, Y1 - Y) < WALL_CLEAR_MIN - 1e-6:
            out.append(f"the plate at ({X:.2f}, {Y:.2f}) is within {WALL_CLEAR_MIN} of a wall")
            break
    for cx, cy in ((r, r), (X1 - r, r), (r, Y1 - r), (X1 - r, Y1 - r)):
        for X, Y in pts:
            if (X - cx) * (cx - X1 / 2) > 0 and (Y - cy) * (cy - Y1 / 2) > 0 and \
                    math.hypot(X - cx, Y - cy) > r - CORNER_CLEAR_MIN + 1e-6:
                out.append(f"the plate at ({X:.2f}, {Y:.2f}) reaches into the box's R{r:g} corner")
                break
    return out


def bracket_faults(dxf_text: str) -> list[str]:
    """The bracket's flat pattern carries Boxer's panel cut-out (9802.7[X]0, "Panel Cut Out")."""
    ents = read_dxf(dxf_text)
    out = []
    holes = sorted(circles(ents, "BRACKET_HOLES", BOXER["hole"]), key=lambda c: c[1])
    if len(holes) != 3:
        return [f"{len(holes)} pump holes"]
    top, a, b = holes                       # DXF y is negated: the top hole has the least Y
    if abs(abs(a[0] - b[0]) - BOXER["pitch"]) > 1e-6 or abs(a[1] - b[1]) > 1e-6:
        out.append("the lower pump holes are not 32 apart on one line")
    if abs((a[1] - top[1]) - BOXER["rise"]) > 1e-6 or abs(top[0] - (a[0] + b[0]) / 2) > 1e-6:
        out.append("the upper pump hole is not 52 above them, on the centre line")
    xs = [(e["10"], -e["20"]) for e in ents if e["type"] == "LINE" and e["layer"] == "BRACKET_HOLES"]
    xs += [(e["11"], -e["21"]) for e in ents if e["type"] == "LINE" and e["layer"] == "BRACKET_HOLES"]
    w = max(x for x, _ in xs) - min(x for x, _ in xs)
    h = max(y for _, y in xs) - min(y for _, y in xs)
    if (round(w, 3), round(h, 3)) != BOXER["cut"]:
        out.append(f"the cut-out is {w:.2f} x {h:.2f}")
    if abs(a[1] - max(y for _, y in xs) - BOXER["below"]) > 1e-6:
        out.append("the cut-out's lower edge is not 4 above the lower holes")
    return out


def test_the_plate_fits_the_board_and_the_box():
    assert plate_faults(DXF.read_text(), PCB.read_text(), table()) == []
    assert bracket_faults(DXF.read_text()) == []


def _move_circle(text: str, layer: str, d: float, dx: float) -> str:
    """The first circle of diameter d on layer, moved dx in x."""
    pat = re.compile(rf"0\nCIRCLE\n8\n{layer}\n10\n([-\d.]+)\n20\n([-\d.]+)\n30\n0\n40\n{re.escape(f'{d / 2:g}')}\n")
    m = pat.search(text)
    assert m, (layer, d)
    new = m.group(0).replace(f"10\n{m[1]}\n", f"10\n{float(m[1]) + dx:g}\n", 1)
    return text[:m.start()] + new + text[m.end():]


@pytest.mark.parametrize("what", ["standoff", "post", "post table", "board", "pump hole"])
def test_negative_controls(what):
    """Each fault the checks above look for, made on purpose, is caught."""
    dxf, pcb, E = DXF.read_text(), PCB.read_text(), table()
    if what == "standoff":
        assert plate_faults(_move_circle(dxf, "PLATE_CSK", CSK[0], 0.3), pcb, E)
    elif what == "post":
        assert plate_faults(_move_circle(dxf, "PLATE_THRU", 4.8, 0.3), pcb, E)
    elif what == "post table":
        E = dict(E, posts_long=[[x + 0.3, y] for x, y in E["posts_long"]])
        assert plate_faults(dxf, pcb, E)
    elif what == "board":
        E = dict(E, board_origin=[E["board_origin"][0] + 0.5, E["board_origin"][1]])
        assert plate_faults(dxf, pcb, E)
    else:
        assert bracket_faults(_move_circle(dxf, "BRACKET_HOLES", 3.6, 0.5))


def test_the_drawing_is_the_generators_and_the_model_is_todays():
    """plate.dxf is what gen_juicer_plate.py writes from today's table, byte for byte, and
    plate.step names today's table's SHA-256 (gen_juicer_pcb.py --apply-box rewrites both)."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO_ROOT / "hardware" / "gen"))
    spec = importlib.util.spec_from_file_location("gen_juicer_plate", REPO_ROOT / "hardware" / "gen" / "gen_juicer_plate.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    E = table()
    assert gen.dxf_text(E) == DXF.read_text()
    sha = hashlib.sha256(json.dumps(E, sort_keys=True).encode()).hexdigest()
    head = STEP.read_text()[:2000]
    assert f"enclosure.json sha256 {sha}" in head
    assert "2026-12-13T00:00:00" in head                 # no time stamp to churn the file


def screw_stack(board_screw: float, plate_screw: float, sink: float, E: dict) -> dict:
    """Thread each screw puts into the standoff: the board's pan head through its washer and the
    board; the countersunk head from below, sitting (sink - head) / 2 inside the plate's underside.
    Returns the nominal sum, the worst-case sum and each screw's least engagement."""
    plate, standoff = E["plate"], E["standoff"]
    top = (board_screw - 0.5 - 1.61, board_screw + SCREW_LEN_TOL - WASHER_T[0] - BOARD_T[0],
           board_screw - SCREW_LEN_TOL - WASHER_T[1] - BOARD_T[1])
    bottom = (plate_screw + (sink - CSK_HEAD[1]) / 2 - plate,
              plate_screw + SCREW_LEN_TOL + (sink + SINK_TOL - CSK_HEAD[0]) / 2 - (plate - PLATE_T_TOL),
              plate_screw - SCREW_LEN_TOL + (sink - SINK_TOL - CSK_HEAD[1]) / 2 - (plate + PLATE_T_TOL))
    return {"nominal": round(top[0] + bottom[0], 3), "worst": round(top[1] + bottom[1], 3),
            "gap": round(standoff - STANDOFF_LEN_TOL - (top[1] + bottom[1]), 3), "top_min": round(top[2], 3),
            "bottom_min": round(bottom[2], 3), "proud": (sink - SINK_TOL) < CSK_HEAD[1]}


def stack_faults(s: dict) -> list[str]:
    out = []
    if s["nominal"] > 5.5:
        out.append(f"{s['nominal']} mm of screw in the 6 mm standoff, nominal (at most 5.5)")
    if s["gap"] < SCREW_GAP_MIN:
        out.append(f"the screw ends meet at the worst corner ({s['worst']} mm in {6 - STANDOFF_LEN_TOL:g})")
    if min(s["top_min"], s["bottom_min"]) < ENGAGE_MIN:
        out.append(f"a screw engages {min(s['top_min'], s['bottom_min'])} mm at the thinnest corner")
    if s["proud"]:
        out.append("the countersunk head can stand proud of the plate's underside")
    return out


def _bom_screw(word: str) -> float:
    import csv
    rows = list(csv.DictReader((JUICER / "juicer-bom.csv").open()))
    hits = [r for r in rows if r["Schematic value"].startswith("Screw M3 x ") and word in r["Schematic value"]
            and "standoff" in r["Notes"]]
    assert len(hits) == 1, [r["Schematic value"] for r in hits]
    return float(re.match(r"Screw M3 x ([\d.]+)", hits[0]["Schematic value"])[1])


def test_the_standoff_screws_never_meet():
    """Re-review 2, I-7; re-review 3, N-11. The board's pan head from above and the plate's
    countersunk screw from below share each 6 mm Keystone 24431, itself 6 +-0.1 [A]. From the BOM's
    two lines and the drawing's countersink: at most 5.5 mm of screw in the standoff nominally, the
    ends apart at every tolerance corner (M3 x 4 and M3 x 4: 4.96 at most in 5.9, 0.94 apart), each
    screw at least ENGAGE_MIN into the thread (1.44 above, 1.73 below), and the head never proud of
    the plate. Negative controls: fix round 2's M3 x 6 pair (8.44 mm), the review's M3 x 5 pan with
    M3 x 4 countersunk in the old 6.6 mm sink, fix round 4's M3 x 4 pan with M3 x 5 countersunk
    (5.96 in 5.9: they meet), and a 5.4 mm sink (the head proud)."""
    E = table()
    sinks = sorted({round(d, 3) for _, _, d in circles(read_dxf(DXF.read_text()), "PLATE_CSK") if d > CSK[0]})
    board_holes_sink = CSK[1]
    assert board_holes_sink in sinks, sinks
    s = screw_stack(_bom_screw("pan head"), _bom_screw("countersunk"), board_holes_sink, E)
    assert stack_faults(s) == [], s
    assert stack_faults(screw_stack(6.0, 6.0, 6.6, E))
    assert stack_faults(screw_stack(5.0, 4.0, 6.6, E))
    assert stack_faults(screw_stack(4.0, 5.0, 5.4, E))
    assert stack_faults(screw_stack(4.0, 5.0, 5.7, E)) == ["the screw ends meet at the worst corner (5.96 mm in 5.9)"]
    assert s["gap"] == 0.94 and (s["top_min"], s["bottom_min"]) == (1.44, 1.73), s


def test_the_table_carries_the_owners_stack():
    """The heights the board's cut-outs follow are the owner's parts: a 2 mm plate and the
    Keystone 24431's 6 mm (owner, 2026-12-13, option A)."""
    E = table()
    assert (E["plate"], E["standoff"]) == (2.0, 6.0)
