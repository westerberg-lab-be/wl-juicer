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
POST_SCREW_HOLE = (3.8, 4.2)  # for a 3.5 mm screw
CSK = (3.4, 6.6)              # M3 clearance, countersunk for ISO 10642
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
        assert plate_faults(_move_circle(dxf, "PLATE_THRU", 4.0, 0.3), pcb, E)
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


def test_the_table_carries_the_owners_stack():
    """The heights the board's cut-outs follow are the owner's parts: a 2 mm plate and the
    Keystone 24431's 6 mm (owner, 2026-12-13, option A)."""
    E = table()
    assert (E["plate"], E["standoff"]) == (2.0, 6.0)
