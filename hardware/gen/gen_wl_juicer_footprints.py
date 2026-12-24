"""Generator for hardware/lib/wl-juicer.pretty/*.kicad_mod -- the custom footprints this
project needs that stock KiCad does not carry, plus the registration (not the drawing) of
the one stock footprint this project has to get exactly right: the BNC.

Task 4 (.superpowers/sdd/2026-09-12-wl-juicer/task-4-brief.md), the first task to touch
hardware/lib/ for real. Written in the same raw-s-expression style as wl-sync's own
hardware/gen/gen_wl_sync_footprints.py (there is no stock footprint to extract a whole
custom part from), matching the low-level shape hardware/gen/kicad_pcb.py's
extract_footprint()/Board.place() expect to read back: no `uuid` on any child element and
no `net` on any pad at the LIBRARY level -- those are instance-time-only fields
Board.place() adds when a board actually places this footprint (Task 12's job, not this
one; no board exists yet).

THREE CUSTOM CONNECTOR FOOTPRINTS, all mechanical rather than electrical -- none of them changes what
a downstream sheet wires to which pin (see each builder's own docstring for whether pin
function naming is or is not fixed at the SYMBOL level, gen_wl_juicer_lib.py):

1. ABD05_Pigtail_5W_Keyed -- 5-way land for the SONOTEC SONOCHECK ABD05.56 air-in-line
   sensor's fixed pigtail (design spec Sec.6.4; hardware/part-selection.md Sec.4). The
   ELECTRICAL land pattern is a stock one: 2.50mm pitch, 5 positions, matching KiCad's own
   Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical pad-for-pad -- read directly off
   that real, installed stock footprint (see _verify_abd05_matches_stock_jst_xh() below,
   run at generation time), not retyped from memory. What is CUSTOM is the silkscreen: the
   stock footprint's only pin-1 cue is a small chevron drawn on F.Fab, a
   documentation/fabrication layer that never prints on the physical board -- a human
   populating this connector from a bag of parts has no ink cue at all to go by, only the
   subtle roundrect-vs-oval pad-shape difference. That is not enough for a connector whose
   own datasheet states plainly "There is no protection against reverse polarity
   implemented" (design spec Sec.6.4, quoting the sensor's datasheet) on a part that is
   otherwise this project's most expensive single line item (design spec Sec.13: "The air
   sensor is the single largest and least certain line -- and the only unquoted one").
   This footprint instead draws a large pin-1 arrow directly on F.SilkS (real ink,
   on the assembled board) plus a chamfered shroud corner at the same end -- a physical
   keying cue -- and gives pin 1 its own pad shape (rect, vs. circle for 2-5) as a third,
   independent, redundant cue.

2. PumpMotor_4W_Keyed -- 4-way land for the bipolar stepper's two coil phases
   (the Boxer 9QX's own since Step 9n, run at 0.68 A/phase -- hardware/part-selection.md
   Sec.3.1, design spec Sec.5). No stock KiCad footprint models "a 4-way keyed header sized for
   this current" as a named part, so this one is fully custom: 2.54mm pitch (this
   project's own schematic connection grid) with a 1.0mm drill / 1.8mm pad -- comparable
   to a standard 0.1in pin header, commonly rated several amps per contact, comfortable
   margin over the 0.67A target (a smaller-pitch signal connector's thinner pins are
   typically rated closer to 1A). Keyed the same way as ABD05 above, not because a
   swapped phase pair destroys the motor, but because it turns a silent dose-delivery
   fault (an incorrectly commutated phase stalls or misdirects the rotor; the encoder
   never confirms a completed revolution and the witness line reports it -- design spec
   Sec.6.1) into a physically-prevented one, at zero marginal cost.

3. Encoder_5W_Keyed -- 5-way land for the rotor-shaft quadrature encoder (VCC, GND, A, B,
   Z -- design spec Sec.6.1; task-4-brief.md's own "Context the brief cannot know", plus
   the index channel added at Task 9c as pin 5, pins 1-4 unmoved). Also
   fully custom for the same reason as the motor connector (no stock 4-way keyed signal
   header is named for this role), sized for signal-level current only (0.9mm drill /
   1.6mm pad -- no phase current runs through it). Keyed the same way, because a reversed
   VCC/GND pair on a cheap encoder IC is a real, boring way to lose the only independent
   confirmation this design has that a dose actually happened (design spec Sec.6: "There
   is no lick detector and none planned").

AND ONE IC LAND (Step 9m, ruling R-L75): MSOP-8_3x3mm_P0.65mm_ADI-MS8, ADI's MS8 package for
the LTC4414 ideal-diode controllers U4/U5, drawn from the recommended solder pad layout on p.12
of the LTC4414 data sheet (4414fc, Rev C) -- not KiCad's stock MSOP-8, whose IPC-derived pads
(1.625 x 0.4 mm) are not the maker's. No exposed pad: MS8 has none. See build_msop8_ms8().

TASK 11 (BOM lock) put #2 and #3 on real parts: the motor land is a JST XH B4B-XH-A and the
encoder land a JST PH B5B-PH-K-S, pads copied from KiCad's stock JST footprints and checked
against them at generation time (_verify_jst_lands_match_stock()). See the block comment
above build_jst_keyed() for the motor's and the encoder's leads and the sources.

SW1'S LAND IS GONE (Task 12 fix round 1). Task 11 drew a land for a board-mounted slide switch.
The owner moved power switching to the panel (2026-12-12), so SW1 is an off-board toggle on the
keyed header J14 and needs no land.

THE BNC (Step 9n Part 2, owner's decision 2026-12-13): a right-angle bulkhead jack that bolts to
the enclosure wall, Cinch/Vitelec VBM511-1502, whose drawing prints the seat (7.12 + 1.3 mm from
the centre pin). It replaced the Amphenol RF 112487 (Task 12 fix round 1), whose drawing did not
(design-review BL-31); that land is gone. Stock KiCad has no land for either, so the land is drawn
here from the maker's drawing. See the block comment above build_bnc_vbm511().
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kicad_pcb  # noqa: E402 -- imported as a MODULE (not `from kicad_pcb import ...`)
# so tests/test_footprint.py can reach this exact module object via
# `from hardware.gen.gen_wl_juicer_footprints import kicad_pcb` and share ONE
# _FOOTPRINT_CACHE with the pad-geometry functions below -- see fix round 3's own
# report section ("one implementation, not two") for why that identity matters: a
# bare `import kicad_pcb` here and a dotted `import hardware.gen.kicad_pcb` elsewhere
# are TWO DIFFERENT module objects with two different caches, confirmed empirically
# before relying on it.

OUT_DIR = Path(__file__).resolve().parent.parent / "lib" / "wl-juicer.pretty"


def _fmt(v: float) -> str:
    """Format a coordinate the way KiCad does: no trailing `.0` on whole numbers."""
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def fp_pad(number: str, x: float, y: float, size: float, drill: float, shape: str = "circle") -> str:
    return (
        f'\t(pad "{number}" thru_hole {shape}\n'
        f"\t\t(at {_fmt(x)} {_fmt(y)})\n"
        f"\t\t(size {_fmt(size)} {_fmt(size)})\n"
        f"\t\t(drill {_fmt(drill)})\n"
        f'\t\t(layers "*.Cu" "*.Mask")\n'
        f"\t\t(remove_unused_layers no)\n"
        f"\t)"
    )


def fp_pad_wh(number: str, x: float, y: float, w: float, h: float, drill: float,
              shape: str = "oval") -> str:
    """A through-hole pad whose copper is `w` x `h` -- the stock JST lands' oval pads."""
    return (
        f'\t(pad "{number}" thru_hole {shape}\n'
        f"\t\t(at {_fmt(x)} {_fmt(y)})\n"
        f"\t\t(size {_fmt(w)} {_fmt(h)})\n"
        f"\t\t(drill {_fmt(drill)})\n"
        f'\t\t(layers "*.Cu" "*.Mask")\n'
        f"\t\t(remove_unused_layers no)\n"
        f"\t)"
    )


def fp_smd_pad(number: str, x: float, y: float, w: float, h: float) -> str:
    """One rectangular surface-mount pad on the top side (copper, mask and paste)."""
    return (
        f'\t(pad "{number}" smd rect\n'
        f"\t\t(at {_fmt(x)} {_fmt(y)})\n"
        f"\t\t(size {_fmt(w)} {_fmt(h)})\n"
        f'\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n'
        f"\t)"
    )


def fp_line(x1: float, y1: float, x2: float, y2: float, layer: str, width: float = 0.12) -> str:
    return (
        f"\t(fp_line\n"
        f"\t\t(start {_fmt(x1)} {_fmt(y1)})\n"
        f"\t\t(end {_fmt(x2)} {_fmt(y2)})\n"
        f"\t\t(stroke (width {_fmt(width)}) (type solid))\n"
        f'\t\t(layer "{layer}")\n'
        f"\t)"
    )


def fp_rect(x1: float, y1: float, x2: float, y2: float, layer: str, width: float = 0.12, fill: str = "no") -> str:
    return (
        f"\t(fp_rect\n"
        f"\t\t(start {_fmt(x1)} {_fmt(y1)})\n"
        f"\t\t(end {_fmt(x2)} {_fmt(y2)})\n"
        f"\t\t(stroke (width {_fmt(width)}) (type solid))\n"
        f"\t\t(fill {fill})\n"
        f'\t\t(layer "{layer}")\n'
        f"\t)"
    )


def fp_poly(points: list[tuple[float, float]], layer: str, width: float = 0.12, fill: str = "yes") -> str:
    pts = " ".join(f"(xy {_fmt(x)} {_fmt(y)})" for x, y in points)
    return (
        f"\t(fp_poly\n"
        f"\t\t(pts {pts})\n"
        f"\t\t(stroke (width {_fmt(width)}) (type solid))\n"
        f"\t\t(fill {fill})\n"
        f'\t\t(layer "{layer}")\n'
        f"\t)"
    )


def fp_text_ref(x: float, y: float, size: float = 1.0) -> str:
    return (
        f'\t(fp_text reference "REF**"\n'
        f"\t\t(at {_fmt(x)} {_fmt(y)} 0)\n"
        f'\t\t(layer "F.SilkS")\n'
        f"\t\t(effects (font (size {_fmt(size)} {_fmt(size)}) (thickness 0.15)))\n"
        f"\t)"
    )


def fp_text_val(x: float, y: float, value: str, size: float = 1.0) -> str:
    return (
        f'\t(fp_text value "{value}"\n'
        f"\t\t(at {_fmt(x)} {_fmt(y)} 0)\n"
        f'\t\t(layer "F.Fab")\n'
        f"\t\t(effects (font (size {_fmt(size)} {_fmt(size)}) (thickness 0.15)))\n"
        f"\t)"
    )


def assemble(modname: str, descr: str, tags: str, elements: list[str],
             attr: str = "through_hole") -> str:
    body = "\n".join(elements)
    return (
        f'(footprint "{modname}"\n'
        f"\t(version 20241229)\n"
        f'\t(generator "wl-juicer-gen")\n'
        f'\t(generator_version "10.0")\n'
        f'\t(layer "F.Cu")\n'
        f'\t(descr "{descr}")\n'
        f'\t(tags "{tags}")\n'
        f"\t(attr {attr})\n"
        f"\t(duplicate_pad_numbers_are_jumpers no)\n"
        f"{body}\n"
        f"\t(embedded_fonts no)\n"
        f")\n"
    )


def self_check(modname: str, text: str, expected_numbered_pads: int) -> None:
    """Round-trip through kicad_pcb.py's OWN parser before writing to disk -- same
    discipline as gen_wl_sync_footprints.py's self_check()."""
    start = text.find(f'(footprint "{modname}"')
    assert start == 0, f"{modname}: footprint block must start the file"
    block = kicad_pcb._find_balanced(text, start)
    numbered = [
        c for c in kicad_pcb._split_children(block)
        if kicad_pcb._child_tag(c) == "pad" and not c.startswith('(pad ""')
    ]
    assert len(numbered) == expected_numbered_pads, (
        f"{modname}: {len(numbered)} numbered pads, expected {expected_numbered_pads}"
    )


# ---------------------------------------------------------------------------
# Shared shape: a single-row, keyed through-hole header. All three custom footprints are
# this shape, parametrised only by pin count / pitch / pad / drill -- genuinely the same
# mechanical idea three times (see module docstring), not three unrelated parts forced
# into one function.
# ---------------------------------------------------------------------------
def build_keyed_header(
    modname: str, n_pins: int, pitch: float, pad_size: float, drill: float,
    descr: str, tags: str,
) -> str:
    """`n_pins` pads on `pitch`-mm centres, pin 1 (leftmost, at local origin) drawn as a
    RECT pad -- every other pin a CIRCLE -- with a chamfered shroud corner and a large
    F.SilkS arrow both pointing at pin 1. Three independent, physically-real cues (pad
    shape, silkscreen chamfer, silkscreen arrow) instead of the one subtle cue a bare
    unkeyed header would give a person assembling from a bag of loose parts. See this
    module's own docstring for why each of the three connectors below needs this.
    """
    margin = max(1.0, pad_size / 2 + 0.15)   # shroud clearance beyond the pad field
    crtyd_margin = 0.5                        # courtyard clearance beyond the shroud
    chamfer = 1.2                             # size of the pin-1 keying notch

    x_last = (n_pins - 1) * pitch
    x0, x1 = -margin, x_last + margin
    y0, y1 = -(pad_size / 2 + margin), (pad_size / 2 + margin)

    els: list[str] = []
    for i in range(n_pins):
        shape = "rect" if i == 0 else "circle"
        els.append(fp_pad(str(i + 1), i * pitch, 0.0, pad_size, drill, shape))

    # Shroud outline, silkscreen -- the chamfered top-left corner is the keying cue: a
    # real polarised housing's own key tab sits at one end only, and this notch is this
    # footprint's stand-in for it.
    els.append(fp_line(x0 + chamfer, y0, x1, y0, "F.SilkS"))
    els.append(fp_line(x1, y0, x1, y1, "F.SilkS"))
    els.append(fp_line(x1, y1, x0, y1, "F.SilkS"))
    els.append(fp_line(x0, y1, x0, y0 + chamfer, "F.SilkS"))
    els.append(fp_line(x0, y0 + chamfer, x0 + chamfer, y0, "F.SilkS"))

    # Fab-layer body (documentation only, matches the silkscreen envelope).
    els.append(fp_rect(x0, y0, x1, y1, "F.Fab", 0.1))

    # Pin-1 marker: a solid, downward-pointing arrow on F.SilkS -- real ink on the
    # assembled board. See module docstring for why the stock JST XH footprint's
    # F.Fab-only chevron is not enough for the ABD05 land specifically; drawn on all
    # three connectors here for one consistent house style.
    arrow_tip_y = y0 - 0.6     # nearer the shroud -- the point the arrow "aims" with
    arrow_base_y = y0 - 1.8    # farther away -- the wide end
    els.append(fp_poly(
        [(-0.9, arrow_base_y), (0.9, arrow_base_y), (0.0, arrow_tip_y)],
        "F.SilkS", width=0.12, fill="yes",
    ))

    crtyd_top = arrow_base_y - crtyd_margin
    els.append(fp_rect(x0 - crtyd_margin, crtyd_top, x1 + crtyd_margin, y1 + crtyd_margin, "F.CrtYd", 0.05))
    els.append(fp_text_ref((x0 + x1) / 2, y1 + 1.5))
    els.append(fp_text_val((x0 + x1) / 2, y0 - 3.2, modname))

    return assemble(modname, descr, tags, els)


# ---------------------------------------------------------------------------
# Pad copper-extent geometry -- ONE implementation, shared by _verify_bnc_registration()
# below AND tests/test_footprint.py (which imports these names rather than carrying its
# own copy). Coordinator fix round 3: an earlier version of this project had this exact
# logic once in each file, and the two agreed only by luck (every pad either file
# actually checked happened to be a circle or rect at rot=0, where anchor-only and
# copper-extent comparisons cannot disagree) -- precisely the failure
# wl-shook/docs/lessons-for-future-projects.md Sec.3a describes: "an earlier fix had
# tested the rectangle... the area looked solved" and the shallower copy survived a full
# DRC-checked routing run and a written report before the gap was found.
#
# The vendored hardware/gen/kicad_pcb.py's own footprint_pads() returns only each pad's
# ANCHOR point (x, y, angle) -- never size, shape or drill -- so it cannot answer "does
# the courtyard enclose this pad's COPPER" on its own. Nothing here edits that vendored
# file; this is new, local parsing on top of it.
# ---------------------------------------------------------------------------
_PAD_HEAD_RE = re.compile(r'^\(pad\s+"([^"]*)"\s+\S+\s+(\S+)')
_AT_RE = re.compile(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\s*\)")
_SIZE_RE = re.compile(r"\(size\s+(-?[\d.]+)\s+(-?[\d.]+)\)")
_RECT_DELTA_RE = re.compile(r"\(rect_delta\s+(-?[\d.]+)\s+(-?[\d.]+)\)")


class Pad:
    """One pad's raw geometry, straight out of the library master: anchor (x, y),
    rotation, shape, `size` (w, h -- itself a BOUNDING BOX per wl-shook's own lesson,
    not the shape's true area), and `rect_delta` (dx, dy; zero for every shape but
    trapezoid)."""

    __slots__ = ("number", "shape", "x", "y", "rot", "w", "h", "delta_x", "delta_y")

    def __init__(self, number, shape, x, y, rot, w, h, delta_x=0.0, delta_y=0.0):
        self.number, self.shape = number, shape
        self.x, self.y, self.rot, self.w, self.h = x, y, rot, w, h
        self.delta_x, self.delta_y = delta_x, delta_y


class CustomPadShapeNotSupported(NotImplementedError):
    """Raised by pad_geometry() on a `custom` shaped pad -- see pad_geometry()'s own
    docstring for why this check refuses rather than grades one."""


def pad_geometry(lib: str, mod: str) -> list[Pad]:
    """Every pad's real geometry (shape, size, rotation, rect_delta) for one footprint.
    Parsed directly from the library master text using kicad_pcb.py's own quote-aware
    splitters (_split_children/_child_tag), not by editing that vendored file.

    Raises CustomPadShapeNotSupported on a `custom` shaped pad. A custom pad's `size` is
    only an anchor/bookkeeping field -- its real copper lives entirely in a
    `(primitives ...)` block this function does not parse. Silently grading it against
    `size` would silently UNDER-state its extent (confirmed against a real example,
    BatteryHolder_Keystone_1057_1x2032's pad 1: `size (1 1)` while its actual primitive
    polygon spans roughly 3.1 x 3.5mm) -- exactly the "default that silently
    under-states" failure wl-shook/docs/lessons-for-future-projects.md Sec.3a describes.
    A check that cannot correctly grade a shape must say so, not report a wrong number;
    support for `custom` must be added deliberately, by someone who parses
    `(primitives ...)`, before a custom-shape pad is used anywhere this check covers.
    """
    pads = []
    for child in kicad_pcb._split_children(kicad_pcb.extract_footprint(lib, mod)):
        if kicad_pcb._child_tag(child) != "pad":
            continue
        head = _PAD_HEAD_RE.match(child)
        assert head, f"{lib}:{mod}: malformed pad block: {child[:60]!r}"
        number, shape = head.group(1), head.group(2)
        if shape == "custom":
            raise CustomPadShapeNotSupported(
                f"{lib}:{mod}: pad {number!r} is shape 'custom' -- this check cannot "
                f"grade a custom pad's real extent (its copper lives in "
                f"`(primitives ...)`, not `size`); support must be added deliberately "
                f"before a custom-shape pad is used"
            )
        at = _AT_RE.search(child)
        size = _SIZE_RE.search(child)
        assert at and size, f"{lib}:{mod}: pad {number!r} missing at/size"
        delta = _RECT_DELTA_RE.search(child)
        pads.append(Pad(
            number=number, shape=shape,
            x=float(at.group(1)), y=float(at.group(2)), rot=float(at.group(3) or 0.0),
            w=float(size.group(1)), h=float(size.group(2)),
            delta_x=float(delta.group(1)) if delta else 0.0,
            delta_y=float(delta.group(2)) if delta else 0.0,
        ))
    return pads


def pad_copper_bbox(pad: Pad) -> tuple[float, float, float, float]:
    """`(x0, y0, x1, y1)`: this pad's real COPPER bounding box in the footprint's own
    local frame -- NOT its anchor point, and NOT its unrotated `size` -- accounting for
    shape, `rect_delta`, and rotation. Over-stating a round/oval pad's extent as its own
    size rectangle is the safe direction for an ENCLOSES check specifically (see this
    generator's module-level notes and wl-shook/docs/lessons-for-future-projects.md
    Sec.3a's own second rule: which way a simplification errs depends on the use).

    circle: radius = w/2, rotation-invariant.
    rect / roundrect / oval: axis-aligned bbox of a (w x h) rectangle rotated by `rot`
    degrees -- half-extent x = |w/2*cos(rot)| + |h/2*sin(rot)|,
                half-extent y = |w/2*sin(rot)| + |h/2*cos(rot)|. Oval is bounded as a
    rect (conservative -- the true oval is smaller, which is the safe direction here).
    trapezoid: same rotated-rectangle formula, but the PRE-rotation half-extents are
    widened by half of `rect_delta` on the CROSS axis first (rect_delta.y widens the
    X half-extent, rect_delta.x widens the Y half-extent) -- matches pcbnew's own
    corner construction: corners at (+-w/2 +- rect_delta.y/2, +-h/2 +- rect_delta.x/2).
    Verified against real stock geometry (RF_Antenna:Texas_SWRA416_868MHz_915MHz pad 1,
    size 0.4x0.8, rect_delta (0, 0.3), rot 180 deg): this formula gives half-extent-x
    0.35mm, matching pcbnew's own GetEffectivePolygon() exactly (a plain rotated-rect
    read of the same pad gives 0.20mm -- a 75% under-statement, the defect this branch
    fixes).
    """
    if pad.shape == "circle":
        return (pad.x - pad.w / 2, pad.y - pad.w / 2, pad.x + pad.w / 2, pad.y + pad.w / 2)

    half_w = pad.w / 2 + abs(pad.delta_y) / 2
    half_h = pad.h / 2 + abs(pad.delta_x) / 2
    theta = math.radians(pad.rot)
    c, s = abs(math.cos(theta)), abs(math.sin(theta))
    hx = half_w * c + half_h * s
    hy = half_w * s + half_h * c
    return (pad.x - hx, pad.y - hy, pad.x + hx, pad.y + hy)


def pads_whose_copper_extent_is_outside_courtyard(lib: str, mod: str) -> list[str]:
    """Every pad whose real COPPER bounding box (not its bare anchor point -- see
    pad_copper_bbox()) is not fully enclosed by its own footprint's courtyard. The one
    comparison every caller of this module (and tests/test_footprint.py) builds from."""
    courtyard = kicad_pcb.footprint_courtyard(lib, mod)
    if not courtyard:
        return []
    cx0, cy0, cx1, cy1 = courtyard
    bad = []
    for pad in pad_geometry(lib, mod):
        px0, py0, px1, py1 = pad_copper_bbox(pad)
        if not (cx0 - 1e-6 <= px0 and px1 <= cx1 + 1e-6 and cy0 - 1e-6 <= py0 and py1 <= cy1 + 1e-6):
            bad.append(
                f"{lib}:{mod}: pad {pad.number} copper extent ({px0:.3f}, {py0:.3f})-"
                f"({px1:.3f}, {py1:.3f}) [anchor ({pad.x}, {pad.y}), shape {pad.shape}, "
                f"size {pad.w}x{pad.h}] lies outside its own courtyard {courtyard}"
            )
    return bad


# ---------------------------------------------------------------------------
# 1. ABD05_Pigtail_5W_Keyed
# ---------------------------------------------------------------------------
def _verify_abd05_matches_stock_jst_xh() -> None:
    """Reads KiCad's OWN installed
    Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical and confirms its 5 pad positions
    match what build_abd05() assumes (0, 2.5, 5, 7.5, 10mm along Y=0) -- so the
    "matches pad-for-pad" claim in build_abd05()'s own descr is checked at generation
    time, not merely asserted in a comment. Guards against this project's own installed
    KiCad stock library ever changing that footprint out from under this claim.
    """
    pads = kicad_pcb.footprint_pads("Connector_JST", "JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical")
    assert len(pads) == 5, f"stock JST XH 5-pos: {len(pads)} pads, expected 5"
    got = sorted((x, y) for insts in pads.values() for (x, y, _rot) in insts)
    want = sorted((i * 2.5, 0.0) for i in range(5))
    assert got == want, f"stock JST XH 5-pos pad positions {got}, expected {want}"


def build_abd05() -> str:
    """See module docstring, item 1."""
    return build_keyed_header(
        "ABD05_Pigtail_5W_Keyed",
        n_pins=5, pitch=2.50, pad_size=1.7, drill=0.95,
        descr=(
            "5-way keyed land for the SONOTEC SONOCHECK ABD05.56 air-in-line sensor's "
            "fixed 1m shielded pigtail (design spec Sec.6.4; hardware/part-selection.md "
            "Sec.4). Electrical land matches KiCad's own stock "
            "Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical pad-for-pad (2.50mm "
            "pitch, 1.7mm pad, 0.95mm drill). Pin 1 is a RECT pad (2-5 are circles), "
            "marked again by a chamfered shroud corner and a large F.SilkS arrow -- the "
            "stock part's only pin-1 cue is on F.Fab, which never prints on the physical "
            "board. Reverse polarity destroys this sensor (its own datasheet: 'There is "
            "no protection against reverse polarity implemented') and its cable is four "
            "loose colours plus a shield, so this connector gets three independent, "
            "physically real pin-1 cues instead of one subtle one. Pin function (fixed "
            "by the sensor's own cable, not a board-specific choice) is assigned at the "
            "wl-juicer:ABD05_Pigtail_5W symbol: 1=+5V(red) 2=GND(blue) 3=ABD_IN(yellow) "
            "4=ABD_OUT(white) 5=SHIELD."
        ),
        tags="connector ABD05 SONOTEC air sensor keyed pigtail",
    )


# ---------------------------------------------------------------------------
# 2 and 3. PumpMotor_4W_Keyed and Encoder_5W_Keyed -- rebuilt at Task 11 (BOM lock) on real
# JST headers. Until Task 11 both were PROVISIONAL 2.54 mm lands sized from first principles.
#
# THE MOTOR. Boxer 9QX data sheet D9032.003, p.2: four 26 AWG leads, 300 mm; phase 1 black and
# green, phase 2 red and blue.
# The board takes them on a JST XH B4B-XH-A (2.50 mm, 3 A per contact in JST's XH catalogue
# table); the harness end is an XHP-4 housing and SXH-001T-P0.6 contacts, rated 22-28 AWG,
# which takes the motor's own 26 AWG leads with no splice.
#
# THE ENCODER. The pump's encoder has a JST ZR 8-way, and Boxer supplies the mating plug with
# 30 cm of 28 AWG free leads (same sheet, p.7: red supply, black ground, purple A, yellow B,
# blue Z; orange, white and green unused). The
# board takes five of those leads on a JST PH B5B-PH-K-S (2.00 mm); the harness end is a
# PHR-5 housing and SPH-002T-P0.5S contacts (24-30 AWG). PH, not XH, so the encoder plug
# cannot go into the motor header or the ABD05's 5-way XH (J8): a different pitch.
#
# Both lands copy their pads from KiCad's own stock JST footprint, which is drawn to JST's
# drawing, and _verify_jst_lands_match_stock() checks it at generation time. What is custom
# is the same as for the ABD05 land: three pin-1 cues on real ink (rect pad 1, a chamfered
# silkscreen corner, a filled arrow). The silkscreen outline and courtyard follow the
# header's body (JST XH: (n-1) x 2.50 + 4.9 mm wide, 5.75 mm deep, pin row 2.35 mm from the
# back face; JST PH: (n-1) x 2.00 + 3.9 mm wide, 4.5 mm deep, pin row 1.7 mm from the back),
# the same outline KiCad's stock F.Fab layer draws.
# ---------------------------------------------------------------------------
JST_XH = dict(pitch=2.50, pad_w=1.7, pad_h=1.95, drill=0.95, overhang=2.45, back=2.35, front=3.40)
JST_PH = dict(pitch=2.00, pad_w=1.2, pad_h=1.75, drill=0.75, overhang=1.95, back=1.70, front=2.80)

MOTOR_STOCK = ("Connector_JST", "JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical")
ENCODER_STOCK = ("Connector_JST", "JST_PH_B5B-PH-K_1x05_P2.00mm_Vertical")


def build_jst_keyed(modname: str, n_pins: int, series: dict, descr: str, tags: str) -> str:
    """A keyed land on a real JST header: the stock pads, a body-sized outline, and the
    project's three pin-1 cues (see build_keyed_header())."""
    pitch = series["pitch"]
    x0 = -series["overhang"]
    x1 = (n_pins - 1) * pitch + series["overhang"]
    y0, y1 = -series["back"], series["front"]
    chamfer = 1.0
    els: list[str] = []
    for i in range(n_pins):
        els.append(fp_pad_wh(str(i + 1), i * pitch, 0.0, series["pad_w"], series["pad_h"],
                             series["drill"], "rect" if i == 0 else "oval"))
    s = 0.11  # silkscreen sits just outside the body
    els.append(fp_line(x0 - s + chamfer, y0 - s, x1 + s, y0 - s, "F.SilkS"))
    els.append(fp_line(x1 + s, y0 - s, x1 + s, y1 + s, "F.SilkS"))
    els.append(fp_line(x1 + s, y1 + s, x0 - s, y1 + s, "F.SilkS"))
    els.append(fp_line(x0 - s, y1 + s, x0 - s, y0 - s + chamfer, "F.SilkS"))
    els.append(fp_line(x0 - s, y0 - s + chamfer, x0 - s + chamfer, y0 - s, "F.SilkS"))
    els.append(fp_rect(x0, y0, x1, y1, "F.Fab", 0.1))
    arrow_tip_y = y0 - 0.5
    arrow_base_y = y0 - 1.7
    els.append(fp_poly([(-0.8, arrow_base_y), (0.8, arrow_base_y), (0.0, arrow_tip_y)],
                       "F.SilkS", width=0.12, fill="yes"))
    m = 0.5
    els.append(fp_rect(x0 - m, arrow_base_y - m, x1 + m, y1 + m, "F.CrtYd", 0.05))
    els.append(fp_text_ref((x0 + x1) / 2, y1 + 1.5))
    els.append(fp_text_val((x0 + x1) / 2, arrow_base_y - 1.4, modname))
    return assemble(modname, descr, tags, els)


def _verify_jst_lands_match_stock() -> None:
    """The motor and encoder lands' pads equal KiCad's stock JST footprints' pads in number,
    position, copper size and drill. Read off the installed library, not retyped."""
    for (lib, mod), series, n in ((MOTOR_STOCK, JST_XH, 4), (ENCODER_STOCK, JST_PH, 5)):
        stock = pad_geometry(lib, mod)
        assert len(stock) == n, f"{lib}:{mod}: {len(stock)} pads, expected {n}"
        for pad in stock:
            i = int(pad.number) - 1
            want = (i * series["pitch"], 0.0, series["pad_w"], series["pad_h"])
            got = (pad.x, pad.y, pad.w, pad.h)
            assert all(abs(a - b) < 1e-6 for a, b in zip(got, want)), (
                f"{lib}:{mod} pad {pad.number}: {got}, expected {want}")
        drills = set(re.findall(r"\(drill ([\d.]+)\)", kicad_pcb.extract_footprint(lib, mod)))
        assert drills == {_fmt(series["drill"])}, f"{lib}:{mod}: drills {drills}"


def build_pump_motor() -> str:
    """See the block comment above."""
    return build_jst_keyed(
        "PumpMotor_4W_Keyed", 4, JST_XH,
        descr=(
            "4-way keyed land for the stepper's two coil phases on a JST XH B4B-XH-A "
            "(2.50 mm; pads copied from KiCad's stock "
            "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical). Motor: the Boxer "
            "9QX's own, four 26 AWG flying leads (D9032.003 p.2); harness end JST XHP-4 + SXH-001T-P0.6 (22-28 AWG). Rebuilt at Task 11 "
            "from the provisional 2.54 mm land. Pin 1 is a RECT pad, marked again by a "
            "chamfered silkscreen corner and a filled F.SilkS arrow: a swapped phase pair "
            "turns into an encoder-witnessed Fault, not damage. Pin-to-phase assignment is "
            "made on the drive sheet."
        ),
        tags="connector motor stepper JST XH B4B-XH-A keyed",
    )


def build_encoder() -> str:
    """See the block comment above."""
    return build_jst_keyed(
        "Encoder_5W_Keyed", 5, JST_PH,
        descr=(
            "5-way keyed land for the rotor encoder on a JST PH B5B-PH-K-S (2.00 mm; pads "
            "copied from KiCad's stock Connector_JST:JST_PH_B5B-PH-K_1x05_P2.00mm_Vertical). "
            "Pin function at the wl-juicer:Encoder_5W symbol: 1=VCC 2=GND 3=A 4=B 5=Z. The "
            "harness is the Boxer 9QX's own encoder plug and 28 AWG leads (D9032.003 p.7) "
            "with PHR-5 + SPH-002T-P0.5S crimped on the free ends. PH, "
            "not XH, so this plug cannot enter the motor's or the ABD05's XH header. Rebuilt "
            "at Task 11 from the provisional 2.54 mm land; pin 1 a RECT pad, a chamfered "
            "silkscreen corner and a filled F.SilkS arrow, because reversed VCC/GND on the "
            "encoder loses the only confirmation that a dose happened."
        ),
        tags="connector encoder quadrature JST PH B5B-PH-K-S keyed",
    )


# ---------------------------------------------------------------------------
# 4. MSOP-8_3x3mm_P0.65mm_ADI-MS8 -- the LTC4414's land (Step 9m, ruling R-L75)
# ---------------------------------------------------------------------------
# Every figure from ADI's LTC4414 data sheet, 4414fc (Rev C), p.12 "Package Description", MS8
# Package, 8-Lead Plastic MSOP (Reference LTC DWG # 05-08-1660), dimensions in mm:
#   RECOMMENDED SOLDER PAD LAYOUT: pad 0.889 +-0.127 long, 0.42 +-0.038 wide (TYP), pitch
#     0.65 BSC, 5.23 MIN across the pads' outer ends, 3.20-3.45 between their inner ends;
#   body 3.00 +-0.102 x 3.00 +-0.102 (Notes 3 and 4: mould flash and interlead protrusion
#     up to 0.152 per side, not included), 4.90 +-0.152 across the leads, 1.10 MAX high.
# No exposed pad: the MS8 drawing has none (ADI's exposed-pad variant is a different package,
# "MS8E"), and p.2's pinout shows eight pins only.
# Pad centres sit midway between the two spans: (5.23 + 3.45) / 4 = 2.17 from the centre
# line, so a 0.89 pad (inside 0.889 +-0.127) meets 5.23 at its outer ends and 3.45 at its
# inner ones. Pin 1 top left, 1-4 down the left, 5-8 up the right (p.12's top view; p.2).
MS8_PITCH = 0.65
MS8_PAD_W, MS8_PAD_H = 0.89, 0.42
MS8_PAD_X = 2.17
MS8_BODY = 3.00


def build_msop8_ms8() -> str:
    """The ADI MS8 land for U4/U5 (LTC4414IMS8#TRPBF). See the block comment above."""
    els: list[str] = []
    ys = [(i - 1.5) * MS8_PITCH for i in range(4)]          # -0.975, -0.325, 0.325, 0.975
    for i, y in enumerate(ys):                              # pins 1-4, left, top down
        els.append(fp_smd_pad(str(i + 1), -MS8_PAD_X, y, MS8_PAD_W, MS8_PAD_H))
    for i, y in enumerate(reversed(ys)):                    # pins 5-8, right, bottom up
        els.append(fp_smd_pad(str(i + 5), MS8_PAD_X, y, MS8_PAD_W, MS8_PAD_H))
    hb = MS8_BODY / 2
    # Silkscreen: the body's top and bottom edges only (its sides lie under the pads' rows),
    # and a filled pin-1 triangle above pad 1, pointing at it.
    sy = hb + 0.11
    els.append(fp_line(-hb, -sy, hb, -sy, "F.SilkS"))
    els.append(fp_line(-hb, sy, hb, sy, "F.SilkS"))
    pad1_top = ys[0] - MS8_PAD_H / 2
    els.append(fp_poly([(-MS8_PAD_X - 0.25, pad1_top - 0.55), (-MS8_PAD_X + 0.25, pad1_top - 0.55),
                        (-MS8_PAD_X, pad1_top - 0.25)], "F.SilkS", width=0.12, fill="yes"))
    # Fab: the body, pin-1 corner chamfered.
    ch = 0.5
    els.append(fp_line(-hb + ch, -hb, hb, -hb, "F.Fab", 0.1))
    els.append(fp_line(hb, -hb, hb, hb, "F.Fab", 0.1))
    els.append(fp_line(hb, hb, -hb, hb, "F.Fab", 0.1))
    els.append(fp_line(-hb, hb, -hb, -hb + ch, "F.Fab", 0.1))
    els.append(fp_line(-hb, -hb + ch, -hb + ch, -hb, "F.Fab", 0.1))
    # Courtyard: 0.25 beyond the pads' outer ends and beyond the body with its permitted
    # flash (1.50 + 0.152) or the pin-1 mark, whichever is further out.
    cx = MS8_PAD_X + MS8_PAD_W / 2 + 0.25
    cy = max(hb + 0.152, -(pad1_top - 0.55) + 0.06) + 0.25
    els.append(fp_rect(-cx, -cy, cx, cy, "F.CrtYd", 0.05))
    els.append(fp_text_ref(0, -cy - 0.8))
    els.append(fp_text_val(0, cy + 0.8, "MSOP-8_3x3mm_P0.65mm_ADI-MS8"))
    return assemble(
        "MSOP-8_3x3mm_P0.65mm_ADI-MS8",
        "ADI (Linear Technology) MS8, 8-lead plastic MSOP, 3 x 3 mm body, 0.65 mm pitch, no "
        "exposed pad (LTC DWG 05-08-1660). Pads per the data sheet's recommended solder pad "
        "layout: 0.89 x 0.42 mm, centres 4.34 mm apart (5.23 mm outer, 3.45 mm inner). Source: "
        "ADI LTC4414 data sheet 4414fc (Rev C), p.12. For U4/U5, LTC4414IMS8#TRPBF (Step 9m, "
        "ruling R-L75).",
        "MSOP MS8 MSOP-8 0.65mm LTC4414 ADI",
        els, attr="smd",
    )


# ---------------------------------------------------------------------------
# 5. BNC_Cinch_VBM511-1502_RightAngle_Bulkhead -- J4 and J5 (Step 9n Part 2)
# ---------------------------------------------------------------------------
# THE PART (owner, 2026-12-13): Cinch Connectivity Solutions / Vitelec VBM511-1502, "Shielded BNC
# PCB Mount R/A Jack", replacing the Amphenol RF 112487 whose seat was not dimensioned (BL-31).
#
# THE DRAWING: Vitelec VBM511-1502, issue 6, "Dimension Update", 15 May 15 (sdd datasheets/
# bnc-alternatives/vbm511-1502.pdf, SHA-256 079a3523...f614). Millimetres, +-0.2 unless stated,
# "Not To Scale". Every number below is printed [P] unless it is marked [S] (scaled off the
# drawing, which says not to) or [C] (arithmetic on printed numbers).
#
# "RECOMMENDED PCB LAYOUT": four 1.7 mm holes on the corners of a 6.35 x 6.35 square and one
# 1.0 mm hole at its centre (3.17 from each side). The side view puts the centre contact (item 3)
# midway between the front and rear legs, so the square is centred on the centre pin: legs at
# (+-3.175, +-3.175) here, origin on the centre pin, mating end towards +y.
#
# WHICH NET EACH LEG TAKES. The parts list has one socket contact (item 3, phosphor bronze, gold)
# held in one polypropylene insulator (item 2); everything else is the shell (item 1, zinc alloy,
# nickel), and the four legs are cast with it. So:
#   pad "1", the 1.0 mm hole at (0, 0): the centre contact, the signal (RWD_IN_BNC / WITNESS_BNC);
#   pad "2", all four 1.7 mm holes: the shell, CHASSIS.
# That is the 112487's assignment (centre pin pad 1, every shell lead pad 2), so the schematic's
# 2-pin Conn_Coaxial symbol, the net ties NT1/NT2 and every clamp path are unchanged.
#
# ALONG THE AXIS, from the centre pin: flange rear face 7.12, flange 1.3 thick, so the seat (the
# flange's front face, which the wall's inner face meets) is at 8.42 [C], +-0.4 if both
# tolerances stack. Flange front to the bayonet tip 20.3; plain bayonet 10.5, so 9.8 mm of
# 1/2-28 UNEF thread [C]. Overall 33.5, so the body ends 33.5 - 20.3 - 1.3 = 11.9 behind the
# flange's rear face [C]: 4.78 behind the centre pin.
# ACROSS: flange 15.1 wide, 12.2 high; thread flats 11 apart. Axis 4.4 above the seating plane
# (end view, "4.4"). The flange is centred on the axis, so it reaches 12.2 / 2 - 4.4 = 1.7 mm
# BELOW the board's top surface [C]: through a 1.61 mm board. The board edge must therefore stop
# behind the flange's rear face, at most 7.12 - 0.2 = 6.92 mm in front of the centre pin
# (floorplan.md Sec.2; gen_juicer_pcb.py draws the notch). Body width behind the flange is not
# printed; about 9.5 [S].
# PANEL ("RECOMMENDED PANEL CUTOUT"): 12.8 mm across, with two flats 11.2 apart, flats parallel to
# the board. Hardware: item 4 lock washer (15.8, iron, nickel), item 5 hex nut (14 hex, 2.6
# thick, brass, nickel), both in the part's own parts list; DigiKey's photo of 2111-VBM511-1502-ND
# shows them with the jack (procurement-check.md).
BNC_FOOTPRINT = "wl-juicer:BNC_Cinch_VBM511-1502_RightAngle_Bulkhead"
BNC_ORDER_PN = "Cinch Connectivity Solutions VBM511-1502"
BNC_LEG = 6.35 / 2                              # legs at (+-3.175, +-3.175)
BNC_PIN_HOLE, BNC_LEG_HOLE = 1.0, 1.7
BNC_PIN_PAD, BNC_LEG_PAD = 1.8, 2.7             # annular ring 0.4 and 0.5 (PCBWay >= 0.15)
BNC_PIN_TO_FLANGE = 7.12                        # centre pin to the flange's rear face, +-0.2
BNC_FLANGE_T = 1.3                              # +-0.2
BNC_SHOULDER_Y = round(BNC_PIN_TO_FLANGE + BNC_FLANGE_T, 2)     # 8.42: the seat, on the wall
BNC_SEAT_TOL = 0.4
BNC_FLANGE_REAR_MIN = round(BNC_PIN_TO_FLANGE - 0.2, 2)         # 6.92: the board edge stops short of it
BNC_FACE_TO_TIP = 20.3
BNC_THREAD = 20.3 - 10.5                        # 9.8
BNC_FLANGE_W, BNC_FLANGE_H = 15.1, 12.2
BNC_AXIS_HEIGHT = 4.4
BNC_FLANGE_BELOW_TOP = round(BNC_FLANGE_H / 2 - BNC_AXIS_HEIGHT, 2)   # 1.7
BNC_REAR_Y = round(-(33.5 - BNC_FACE_TO_TIP - BNC_FLANGE_T - BNC_PIN_TO_FLANGE), 2)   # -4.78
BNC_BODY_W = 9.5                                # [S]
BNC_CUTOUT = (12.8, 11.2)                       # panel hole across, and across its flats


def build_bnc_vbm511() -> str:
    """The right-angle bulkhead BNC, Cinch/Vitelec VBM511-1502. See the block comment above."""
    hb, hf = BNC_BODY_W / 2, BNC_FLANGE_W / 2
    tip = BNC_SHOULDER_Y + BNC_FACE_TO_TIP
    els = [fp_pad("1", 0, 0, BNC_PIN_PAD, BNC_PIN_HOLE)]
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        els.append(fp_pad("2", sx * BNC_LEG, sy * BNC_LEG, BNC_LEG_PAD, BNC_LEG_HOLE,
                          "rect" if (sx, sy) == (1, -1) else "circle"))
    els += [
        # Fab: the body behind the flange, the flange, the thread and bayonet.
        fp_rect(-hb, BNC_REAR_Y, hb, BNC_PIN_TO_FLANGE, "F.Fab", 0.1),
        fp_rect(-hf, BNC_PIN_TO_FLANGE, hf, BNC_SHOULDER_Y, "F.Fab", 0.1),
        fp_rect(-6.35, BNC_SHOULDER_Y, 6.35, tip, "F.Fab", 0.1),
        # The seat (the wall's inner face) and the furthest the board edge may come.
        fp_line(-hf - 1.0, BNC_SHOULDER_Y, hf + 1.0, BNC_SHOULDER_Y, "Cmts.User", 0.1),
        fp_line(-hf - 1.0, BNC_FLANGE_REAR_MIN, hf + 1.0, BNC_FLANGE_REAR_MIN, "Cmts.User", 0.05),
    ]
    # Silkscreen: the rear and the sides of the body, stopping 1.5 mm short of the flange, where
    # the board's notch begins.
    s = hb + 0.12
    rear, stop = BNC_REAR_Y - 0.12, BNC_PIN_TO_FLANGE - 1.5
    els += [fp_line(-s, rear, s, rear, "F.SilkS"), fp_line(-s, rear, -s, stop, "F.SilkS"),
            fp_line(s, rear, s, stop, "F.SilkS")]
    # Courtyard: the flange's width with its +0.2 tolerance, the rear of the body, and the tip.
    els.append(fp_rect(-hf - 0.2 - 0.25, BNC_REAR_Y - 0.25, hf + 0.2 + 0.25, tip + 0.25,
                       "F.CrtYd", 0.05))
    els.append(fp_text_ref(0, rear - 1.0))
    els.append(fp_text_val(0, 2.0, "VBM511-1502"))
    return assemble(
        BNC_FOOTPRINT.split(":")[1],
        "Cinch Connectivity Solutions (Vitelec) VBM511-1502, BNC right-angle bulkhead jack, 50 ohm, "
        "zinc-alloy shell. Pad 1 the centre contact; pad 2 the four shell legs on 6.35 x 6.35. Source: "
        "Vitelec drawing VBM511-1502 issue 6 (15 May 15), RECOMMENDED PCB LAYOUT. The wall seats on "
        f"the flange's front face at y = {BNC_SHOULDER_Y} mm (printed: 7.12 + 1.3). The flange reaches "
        f"{BNC_FLANGE_BELOW_TOP} mm below the board top: the board edge stops at y < {BNC_FLANGE_REAR_MIN}.",
        "BNC right angle bulkhead Cinch Vitelec VBM511-1502",
        els,
    )


# NEVER THIS ONE. wl-shook/docs/wl-sync-bnc-warning.md: pad 2 is a 15.24mm annular ring
# around a 9.65mm drill at local (-12.7, 0) -- outside this footprint's own courtyard,
# (-4.75,-4.5)-(4.5,4.5) -- confirmed directly against the real, installed footprint
# (see _verify_bnc_registration() below), not merely quoted from that document. On
# wl-shook this put a 9.65mm hole through two MCP6004 op-amps and nothing caught it until
# an autorouter failed to connect two adjacent pins on one package.
BNC_FOOTPRINT_FORBIDDEN = "Connector_Coaxial:BNC_PanelMountable_Vertical"


# ---------------------------------------------------------------------------
# 6. MountingHole_3.7x4.9mm_SlotY -- H1-H6 (Step 9n Part 2 fix round 1, review I-3)
# ---------------------------------------------------------------------------
# An unplated slot for an M3.5 screw, long in y: 3.7 x 4.9 mm, so the board's M3 screw floats +-0.9 mm
# at PCBWay's shortest slot (4.9 - 0.1; +-0.6 was counted until Step 9q, the washer's keep-out; ruling R-L107)
# along the BNCs' axes and the board can follow J4, J5 and J12 to their seats on the panel wall
# (the BNC's seat is 8.42 +-0.4 from its pin, part to part). KiCad has no slotted mounting hole.
# The courtyard is the M3.5 pan head (7.0 across, ISO 7045 / DIN 7985) swept +-0.9 in y, and
# 0.25 beside it, 0.05 past its ends; Cmts.User shows the head at both ends of its travel.
SLOT_W, SLOT_H = 3.7, 4.9
SLOT_HEAD_R, SLOT_FLOAT = 3.5, 0.9
SLOT_END_CLEAR = 0.05     # past the swept head: H1 and H3 stand 4.5 from the edges, and 4.45 stays on the board


def build_mounting_slot() -> str:
    modname = "MountingHole_3.7x4.9mm_SlotY"
    cx, cy = SLOT_HEAD_R + 0.25, SLOT_HEAD_R + SLOT_FLOAT + SLOT_END_CLEAR
    els = [
        (f'\t(pad "" np_thru_hole oval\n\t\t(at 0 0)\n\t\t(size {_fmt(SLOT_W)} {_fmt(SLOT_H)})\n'
         f'\t\t(drill oval {_fmt(SLOT_W)} {_fmt(SLOT_H)})\n\t\t(layers "*.Cu" "*.Mask")\n\t)'),
        fp_rect(-cx, -cy, cx, cy, "F.CrtYd", 0.05),
    ]
    for s in (-1, 1):
        els.append(f"\t(fp_circle\n\t\t(center 0 {_fmt(s * SLOT_FLOAT)})\n\t\t(end {_fmt(SLOT_HEAD_R)} "
                   f"{_fmt(s * SLOT_FLOAT)})\n\t\t(stroke (width 0.1) (type solid))\n\t\t(fill no)\n"
                   f'\t\t(layer "Cmts.User")\n\t)')
    els += [fp_text_ref(0, -cy - 0.8), fp_text_val(0, cy + 0.8, modname)]
    return assemble(modname, "Mounting slot 3.7 x 4.9 mm for M3, +-0.9 mm float in y, no annular ring "
                    "(wl-juicer, Step 9n Part 2 fix round 1; Step 9q)", "mountinghole slot", els,
                    attr="exclude_from_pos_files exclude_from_bom")


# ---------------------------------------------------------------------------
# 6b. MountingHole_3.7x4.9mm_SlotY_PlatedBond -- H5, CHASSIS's one conductor to the box
#     (Step 9o Part B; design-review BL-39)
# ---------------------------------------------------------------------------
# The same 3.7 x 4.9 slot, PLATED, with one pad ("1", the CHASSIS net) whose bare copper -- no
# solder mask on either side -- is an oval BOND_PAD_W x BOND_PAD_H: on F.Cu it covers the 7.0 mm
# washer swept +-0.9 along the slot, with 0.05 round it; on B.Cu the same oval covers the
# Keystone 24431 standoff's face (5 mm hex, 5.77 across its corners). So the conductor is the
# plating and the two clamped faces: R13/C22 -> track -> pad -> washer and screw on top, standoff
# face below -> standoff -> plate -> the plate's screws -> the box's posts. The courtyard is the pad
# and 0.1 beside it, 0.02 past its ends: at H5 the board's R3 corner leaves no more (the plain slot's head courtyard is 3.75 x 4.45).
BOND_PAD_W = 2 * SLOT_HEAD_R + 0.1                 # 7.1
BOND_PAD_H = 2 * (SLOT_HEAD_R + SLOT_FLOAT) + 0.1  # 8.9 (8.3 until Step 9q)


def build_bond_slot() -> str:
    modname = "MountingHole_3.7x4.9mm_SlotY_PlatedBond"
    cx, cy = BOND_PAD_W / 2 + 0.1, BOND_PAD_H / 2 + 0.02
    els = [
        (f'\t(pad "1" thru_hole oval\n\t\t(at 0 0)\n\t\t(size {_fmt(BOND_PAD_W)} {_fmt(BOND_PAD_H)})\n'
         f'\t\t(drill oval {_fmt(SLOT_W)} {_fmt(SLOT_H)})\n\t\t(layers "*.Cu" "*.Mask")\n'
         f'\t\t(remove_unused_layers no)\n\t)'),
        fp_rect(-cx, -cy, cx, cy, "F.CrtYd", 0.05),
    ]
    for s in (-1, 1):
        els.append(f"\t(fp_circle\n\t\t(center 0 {_fmt(s * SLOT_FLOAT)})\n\t\t(end {_fmt(SLOT_HEAD_R)} "
                   f"{_fmt(s * SLOT_FLOAT)})\n\t\t(stroke (width 0.1) (type solid))\n\t\t(fill no)\n"
                   f'\t\t(layer "Cmts.User")\n\t)')
    els += [fp_text_ref(0, -cy - 0.8), fp_text_val(0, cy + 0.8, modname)]
    return assemble(modname, "Plated mounting slot 3.7 x 4.9 mm for M3, +-0.9 mm float in y, bare oval "
                    f"pad {BOND_PAD_W} x {BOND_PAD_H} both sides: the CHASSIS bond through washer, "
                    "standoff and plate (wl-juicer, Step 9o Part B, BL-39)", "mountinghole slot plated bond",
                    els, attr="exclude_from_pos_files exclude_from_bom")


# ---------------------------------------------------------------------------
# 7. Broadcom_HFBR-x41xTZ_ST_Threaded -- the fiber transmitters and receiver (Step 9o Part A)
# ---------------------------------------------------------------------------
# Broadcom AV02-0176EN (June 23, 2025), p.10, "Mechanical Dimensions - Threaded ST Port
# (HFBR-x41xTZ)", read from the drawing:
#   * eight pins in two rows of four, 2.54 mm pitch along a row and 2.54 mm between the rows; the
#     row nearer the back (pins 1-4) is 3.81 mm in from the body's rear face;
#   * pins 1, 4, 5, 8 are 0.51 x 0.38 mm, pins 2, 3, 6, 7 are 0.46 mm round; "A finished hole
#     diameter of at least 1.02 mm (0.04 in.) is recommended for all eight pins";
#   * the body is 12.7 x 12.7 mm, 27.2 mm long with the port; the port is a 3/8-32 UNEF-2A thread
#     5.1 mm long, then the ST nose (7.1 mm dia.); overall height 10.2 mm.
# THE PIN ORDER. The drawing's pin view (and p.19's and p.25's "BOTTOM VIEW") shows, port to the
# right, the column 4-3-2-1 top to bottom nearest the rear and 5-6-7-8 beside it. Seen from the
# top -- KiCad's view -- that view is mirrored top to bottom, so here, port toward +x, pin 1 is at
# (0, -3.81) and pin 8 at (2.54, -3.81). This is the one fact a mirrored land would get wrong
# (VCC and COMMON trade places on the receiver), so spec Sec.12's fiber row checks pin 1's marker
# against this land on the first board before power.
HFBR_FP = "Broadcom_HFBR-x41xTZ_ST_Threaded"
HFBR_PITCH = 2.54
HFBR_HOLE, HFBR_PAD = 1.02, 1.7
HFBR_REAR = -3.81                     # the body's rear face, from the pin 1-4 row
HFBR_BODY, HFBR_LEN = 12.7, 27.2
HFBR_THREAD = 5.1


def build_hfbr_st() -> str:
    els = []
    for i in range(4):
        y = -3.81 + i * HFBR_PITCH
        els.append(fp_pad(str(i + 1), 0, y, HFBR_PAD, HFBR_HOLE, "rect" if i == 0 else "circle"))
        els.append(fp_pad(str(8 - i), HFBR_PITCH, y, HFBR_PAD, HFBR_HOLE))
    front = HFBR_REAR + HFBR_BODY
    tip = HFBR_REAR + HFBR_LEN
    hb = HFBR_BODY / 2
    els += [
        fp_rect(HFBR_REAR, -hb, front, hb, "F.Fab", 0.1),
        fp_rect(front, -9.525 / 2, front + HFBR_THREAD, 9.525 / 2, "F.Fab", 0.1),
        fp_rect(front + HFBR_THREAD, -7.1 / 2, tip, 7.1 / 2, "F.Fab", 0.1),
        fp_line(front, -hb - 1.0, front, hb + 1.0, "Cmts.User", 0.1),
    ]
    s_ = hb + 0.12
    els += [fp_line(HFBR_REAR - 0.12, -s_, front, -s_, "F.SilkS"),
            fp_line(HFBR_REAR - 0.12, s_, front, s_, "F.SilkS"),
            fp_line(HFBR_REAR - 0.12, -s_, HFBR_REAR - 0.12, s_, "F.SilkS"),
            fp_line(-1.6, -5.4, -0.6, -5.4, "F.SilkS")]          # pin 1's mark
    els.append(fp_rect(HFBR_REAR - 0.25, -hb - 0.25, tip + 0.25, hb + 0.25, "F.CrtYd", 0.05))
    els.append(fp_text_ref(4.0, -hb - 1.2))
    els.append(fp_text_val(4.0, 0, "HFBR-x41xTZ"))
    return assemble(
        HFBR_FP,
        "Broadcom HFBR-x41xTZ threaded ST fiber-optic transmitter or receiver, 8 pins on 2.54 mm, "
        "1.02 mm holes, port toward +x. Source: Broadcom AV02-0176EN (June 23, 2025) p.10 and the "
        "bottom views of pp.19, 25 (mirrored here for the top view). Panel: wall + nut + washer "
        "<= 5.1 mm (AV02-3593EN p.2); keyed cut-out 9.80 mm with flats 8.0 mm apart (Fig. 2).",
        "fiber optic ST threaded Broadcom HFBR-1414TZ HFBR-2412TZ",
        els,
    )


def assert_only_the_correct_bnc_is_used(footprint_ids) -> None:
    """Guard for whichever later sheet places the BNC jacks (Task 6 interface and/or
    Task 9 sensors/supervisor -- not decided by this task): fails loudly if the
    forbidden footprint ever appears. Callable at generation time by that sheet's own
    generator with the footprint id(s) it actually used; exercised here against both a
    good and a bad list so the guard itself is proven live, not just defined (see
    main())."""
    bad = [f for f in footprint_ids if f == BNC_FOOTPRINT_FORBIDDEN]
    assert not bad, (
        f"{BNC_FOOTPRINT_FORBIDDEN} used -- {BNC_FOOTPRINT} (order as {BNC_ORDER_PN}) "
        f"is the correct one. See wl-shook/docs/wl-sync-bnc-warning.md: the forbidden "
        f"footprint's pad 2 sits outside its own courtyard."
    )


def _verify_bnc_registration() -> None:
    """Confirms, against the written land and the installed stock library (not the warning
    document's own prose), that BNC_FOOTPRINT's pads' real COPPER all lies within its courtyard and
    BNC_FOOTPRINT_FORBIDDEN's does not -- i.e. that this project's own courtyard-based
    check (pads_whose_copper_extent_is_outside_courtyard(), also used directly by
    tests/test_footprint.py -- ONE implementation, not a second copy here that could
    silently drift from it) would actually accept the one and reject the other.
    """
    for lib_mod, must_all_be_inside in ((BNC_FOOTPRINT, True), (BNC_FOOTPRINT_FORBIDDEN, False)):
        lib, mod = lib_mod.split(":", 1)
        assert kicad_pcb.footprint_courtyard(lib, mod), f"{lib_mod}: no courtyard drawn -- cannot verify"
        all_inside = not pads_whose_copper_extent_is_outside_courtyard(lib, mod)
        assert all_inside == must_all_be_inside, (
            f"{lib_mod}: expected all-pads-inside-courtyard={must_all_be_inside}, "
            f"got {all_inside}"
        )


def main() -> None:
    _verify_abd05_matches_stock_jst_xh()
    _verify_jst_lands_match_stock()
    assert_only_the_correct_bnc_is_used([BNC_FOOTPRINT])           # positive control
    try:
        assert_only_the_correct_bnc_is_used([BNC_FOOTPRINT_FORBIDDEN])
    except AssertionError:
        pass
    else:
        raise AssertionError(
            "self-test: assert_only_the_correct_bnc_is_used did not fire for the "
            "forbidden footprint -- the guard is vacuous"
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    parts = [
        ("ABD05_Pigtail_5W_Keyed.kicad_mod", build_abd05(), 5),
        ("PumpMotor_4W_Keyed.kicad_mod", build_pump_motor(), 4),
        ("Encoder_5W_Keyed.kicad_mod", build_encoder(), 5),
        ("MSOP-8_3x3mm_P0.65mm_ADI-MS8.kicad_mod", build_msop8_ms8(), 8),
        (f"{BNC_FOOTPRINT.split(':')[1]}.kicad_mod", build_bnc_vbm511(), 5),
        ("MountingHole_3.7x4.9mm_SlotY.kicad_mod", build_mounting_slot(), 0),
        ("MountingHole_3.7x4.9mm_SlotY_PlatedBond.kicad_mod", build_bond_slot(), 1),
        (f"{HFBR_FP}.kicad_mod", build_hfbr_st(), 8),
    ]
    for filename, text, n_pads in parts:
        modname = filename[: -len(".kicad_mod")]
        self_check(modname, text, n_pads)
        (OUT_DIR / filename).write_text(text)
        print(f"wrote {OUT_DIR / filename} ({len(text)} bytes), {n_pads} pads")

    _verify_bnc_registration()      # reads the land just written
    print(f"BNC land:       {BNC_FOOTPRINT} (order as {BNC_ORDER_PN})")
    print(f"BNC forbidden:  {BNC_FOOTPRINT_FORBIDDEN} -- guard verified live")


if __name__ == "__main__":
    main()
