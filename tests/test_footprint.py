"""Footprint-level geometry checks -- Task 4's own scope, split from wl-shook's original
tests/test_placement.py by the coordinator's ruling (this dispatch's own "A scope ruling"
section): Task 4 owns the FOOTPRINT-level assertion below (a property of a footprint
alone, checkable with no board in existence, and the precondition every later collision
check silently depends on). Task 12 owns the BOARD-level ones (pad overlap between
placed components, nothing inside another part's hole) -- both need a placement to exist,
so putting them here would have them pass vacuously against no board, the exact failure
mode this project's lessons document opens with. They are deliberately NOT ported here.

WHY THIS CHECK EXISTS. wl-shook's own placement self_check() compared courtyards and
reported "0 unexpected collisions" while Connector_Coaxial:BNC_PanelMountable_Vertical's
pad 2 -- a 15.24mm annular ring around a 9.65mm drill -- sat 12.7mm outside that same
footprint's own courtyard. The check was not wrong; it was handed a footprint whose
courtyard was not its extent, so it compared the wrong rectangle. That is the precondition
every courtyard-based collision check on this project (and on wl-sync's own
gen_mule_pcb.py/kicad_pcb.py) silently depends on. See wl-shook/docs/wl-sync-bnc-warning.md
for the full account this file's second test is grounded in.

WHICH EXTENT THIS FILE COMPARES. wl-shook/docs/lessons-for-future-projects.md Sec.3a: "A
shape has at least three different extents -- copper, courtyard, bounding box -- and they
are not interchangeable. Name which one each check uses, in the check." The vendored
hardware/gen/kicad_pcb.py's own footprint_pads() returns only each pad's ANCHOR point (x,
y, angle) -- never its size, shape or drill -- so a naive "is the anchor inside the
courtyard" comparison actually guarantees only that, not "the courtyard encloses the
copper". Every containment check in this file (kicad_pcb.py is vendored and not edited
here) instead computes each pad's real COPPER bounding box from its own `size`, `shape`
and rotation (_pad_copper_bbox() below) and compares THAT against the courtyard. A round
or oval pad is bounded by its own size rectangle rather than its true (smaller) footprint
-- correct here, not a shortcut: this is an ENCLOSES check, so over-stating a pad's extent
is the safe direction (if the bounding rectangle fits inside the courtyard, the real,
smaller shape certainly does too) in exactly the way the same lesson's own second rule
describes for the opposite case (a router choosing connection points, where over-stating
would be wrong).
"""
import math
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import hardware.gen.kicad_pcb as kicad_pcb  # noqa: E402
from hardware.gen.kicad_pcb import footprint_courtyard, footprint_pads  # noqa: E402
from hardware.gen.gen_wl_juicer_footprints import (  # noqa: E402
    BNC_FOOTPRINT, BNC_FOOTPRINT_FORBIDDEN,
)

LOCAL_PRETTY = REPO_ROOT / "hardware" / "lib" / "wl-juicer.pretty"


def _custom_footprints() -> list[tuple[str, str]]:
    """Every footprint actually on disk in this project's own custom library -- read
    from the real directory, not a hand-maintained list that could silently drift from
    it as later tasks add their own custom footprints here."""
    assert LOCAL_PRETTY.is_dir(), (
        f"{LOCAL_PRETTY} does not exist -- run "
        f"hardware/gen/gen_wl_juicer_footprints.py first"
    )
    mods = sorted(p.stem for p in LOCAL_PRETTY.glob("*.kicad_mod"))
    assert mods, (
        f"no .kicad_mod files under {LOCAL_PRETTY} -- run "
        f"hardware/gen/gen_wl_juicer_footprints.py first"
    )
    return [("wl-juicer", m) for m in mods]


_PAD_HEAD_RE = re.compile(r'^\(pad\s+"([^"]*)"\s+\S+\s+(\S+)')
_AT_RE = re.compile(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\s*\)")
_SIZE_RE = re.compile(r"\(size\s+(-?[\d.]+)\s+(-?[\d.]+)\)")


class _Pad:
    """One pad's raw geometry, straight out of the library master: anchor (x, y),
    rotation, shape, and (w, h) -- the `size` field, itself a BOUNDING BOX per
    wl-shook's own lesson (a circle's `size` is its bounding SQUARE, not its area)."""

    __slots__ = ("number", "shape", "x", "y", "rot", "w", "h")

    def __init__(self, number, shape, x, y, rot, w, h):
        self.number, self.shape = number, shape
        self.x, self.y, self.rot, self.w, self.h = x, y, rot, w, h


def _pad_geometry(lib: str, mod: str) -> list[_Pad]:
    """Every pad's real geometry (shape, size, rotation) -- richer than the vendored
    hardware/gen/kicad_pcb.py's own footprint_pads(), which returns only the anchor.
    Parsed directly from the library master text using kicad_pcb.py's own quote-aware
    splitters (_split_children/_child_tag), not by editing that vendored file."""
    pads = []
    for child in kicad_pcb._split_children(kicad_pcb.extract_footprint(lib, mod)):
        if kicad_pcb._child_tag(child) != "pad":
            continue
        head = _PAD_HEAD_RE.match(child)
        assert head, f"{lib}:{mod}: malformed pad block: {child[:60]!r}"
        at = _AT_RE.search(child)
        size = _SIZE_RE.search(child)
        assert at and size, f"{lib}:{mod}: pad {head.group(1)!r} missing at/size"
        pads.append(_Pad(
            number=head.group(1), shape=head.group(2),
            x=float(at.group(1)), y=float(at.group(2)), rot=float(at.group(3) or 0.0),
            w=float(size.group(1)), h=float(size.group(2)),
        ))
    return pads


def _pad_copper_bbox(pad: _Pad) -> tuple[float, float, float, float]:
    """`(x0, y0, x1, y1)`: this pad's real COPPER bounding box in the footprint's own
    local frame -- NOT its anchor point, and NOT its unrotated `size` -- accounting for
    shape and rotation. See this module's own docstring ("WHICH EXTENT") for why a round
    or oval pad is bounded by its own size rectangle here rather than its true (smaller)
    shape: over-stating extent is the safe direction for an ENCLOSES check.

    circle: radius = w/2, rotation-invariant.
    rect / roundrect / trapezoid / oval: the axis-aligned bounding box of a (w x h)
    rectangle rotated by `rot` degrees --
        half-extent x = |w/2*cos(rot)| + |h/2*sin(rot)|
        half-extent y = |w/2*sin(rot)| + |h/2*cos(rot)|
    """
    if pad.shape == "circle":
        hx = hy = pad.w / 2
    else:
        theta = math.radians(pad.rot)
        c, s = abs(math.cos(theta)), abs(math.sin(theta))
        hx = (pad.w / 2) * c + (pad.h / 2) * s
        hy = (pad.w / 2) * s + (pad.h / 2) * c
    return (pad.x - hx, pad.y - hy, pad.x + hx, pad.y + hy)


def _pads_whose_copper_extent_is_outside_courtyard(lib: str, mod: str) -> list[str]:
    """Every pad whose real COPPER bounding box (not its bare anchor point -- see
    _pad_copper_bbox()) is not fully enclosed by its own footprint's courtyard. The one
    comparison every test below is built from."""
    courtyard = footprint_courtyard(lib, mod)
    if not courtyard:
        return []
    cx0, cy0, cx1, cy1 = courtyard
    bad = []
    for pad in _pad_geometry(lib, mod):
        px0, py0, px1, py1 = _pad_copper_bbox(pad)
        if not (cx0 - 1e-6 <= px0 and px1 <= cx1 + 1e-6 and cy0 - 1e-6 <= py0 and py1 <= cy1 + 1e-6):
            bad.append(
                f"{lib}:{mod}: pad {pad.number} copper extent ({px0:.3f}, {py0:.3f})-"
                f"({px1:.3f}, {py1:.3f}) [anchor ({pad.x}, {pad.y}), shape {pad.shape}, "
                f"size {pad.w}x{pad.h}] lies outside its own courtyard {courtyard}"
            )
    return bad


def test_every_footprints_courtyard_encloses_its_own_pads():
    """The precondition every courtyard-based collision check silently depends on.

    When a courtyard does not enclose its own pads' real COPPER (not merely their
    anchor points -- see this module's own "WHICH EXTENT" docstring section), every
    check downstream is comparing a rectangle that is not the part. On wl-shook this
    exact defect put a 9.65 mm drill through two op-amps and no check caught it until
    an autorouter could not connect two adjacent pins on one package.
    """
    footprints = _custom_footprints() + [tuple(BNC_FOOTPRINT.split(":", 1))]
    checked = sum(len(insts) for lib, mod in footprints for insts in footprint_pads(lib, mod).values())
    assert checked > 0, (
        f"self-integrity: swept zero pads across {footprints} -- this test would pass "
        f"vacuously"
    )
    bad = [
        msg for lib, mod in footprints
        for msg in _pads_whose_copper_extent_is_outside_courtyard(lib, mod)
    ]
    assert not bad, (
        "footprints whose courtyard understates their real COPPER extent -- every "
        "courtyard-based collision check is blind to the difference:\n  " + "\n  ".join(bad)
    )


def test_the_forbidden_bnc_footprint_is_actually_caught_by_this_same_check():
    """Permanent negative control, using the REAL historical defect rather than a
    synthetic one. Connector_Coaxial:BNC_PanelMountable_Vertical is never placed by this
    project (see gen_wl_juicer_footprints.py's BNC_FOOTPRINT_FORBIDDEN guard) -- but if
    it ever were, this is the exact check that would have to catch it. Proves that it
    does, against the real, installed stock footprint wl-shook's own board was built
    with, not a hand-rolled stand-in.
    """
    lib, mod = BNC_FOOTPRINT_FORBIDDEN.split(":", 1)
    assert footprint_courtyard(lib, mod), f"{lib}:{mod}: no courtyard drawn -- cannot verify"
    offenders = _pads_whose_copper_extent_is_outside_courtyard(lib, mod)
    assert offenders, (
        f"{lib}:{mod} is supposed to fail this project's own courtyard check (its pad 2 "
        f"is a 15.24mm ring at local (-12.7, 0), outside its (-4.75,-4.5)-(4.5,4.5) "
        f"courtyard -- wl-shook/docs/wl-sync-bnc-warning.md); it did not, which means "
        f"either the installed KiCad stock library changed underneath this test or the "
        f"check itself has stopped catching this defect"
    )


def test_a_footprint_whose_courtyard_is_too_small_is_actually_caught(monkeypatch):
    """Deliberate negative control, committed rather than only run once by hand --
    required by the task's own test discipline: a courtyard check that cannot fail is
    the exact defect this file exists to catch, one level up.

    Shrinks ONE of this project's own real footprints' courtyard (via a monkeypatched
    cache entry, restored automatically at teardown -- nothing on disk is touched) so it
    no longer reaches its own last pad, and confirms the same inside-courtyard logic the
    test above uses actually reports it.
    """
    lib, mod = "wl-juicer", "Encoder_4W_Keyed"
    key = f"{lib}:{mod}"
    good = kicad_pcb.extract_footprint(lib, mod)  # also populates/confirms the cache entry

    last_x = max(x for insts in footprint_pads(lib, mod).values() for (x, _y, _r) in insts)
    block = kicad_pcb._find_balanced(good, 0)
    crtyd = next(
        c for c in kicad_pcb._split_children(block)
        if kicad_pcb._child_tag(c) == "fp_rect" and '"F.CrtYd"' in c
    )
    shrunk = re.sub(
        r"\(end [-\d.]+ ([-\d.]+)\)",
        lambda m: f"(end {last_x - 1.0} {m.group(1)})",
        crtyd, count=1,
    )
    assert shrunk != crtyd, "self-test setup: courtyard rewrite changed nothing"
    corrupted = good.replace(crtyd, shrunk, 1)
    assert corrupted != good

    monkeypatch.setitem(kicad_pcb._FOOTPRINT_CACHE, key, corrupted)

    offenders = _pads_whose_copper_extent_is_outside_courtyard(lib, mod)
    assert offenders, (
        "self-test setup failed to produce a too-small courtyard -- every pad still "
        "reads as inside it, so this negative control proves nothing"
    )


def test_a_pad_whose_anchor_is_inside_but_copper_is_not_is_caught(monkeypatch):
    """The exact gap this fix closes (coordinator fix round 2), kept as a permanent
    regression control -- not hypothetical, the reviewer's own counter-example.

    A pad's ANCHOR point can sit comfortably inside a courtyard while its real COPPER
    extent -- which depends on `size`, `shape` and rotation, none of which the vendored
    hardware/gen/kicad_pcb.py's own footprint_pads() returns -- pokes outside it.
    Courtyard (-5,-5)-(5,5); one pad anchored at (4.9, 0), a 5.0x5.0 circle: the anchor
    is 0.1mm inside the courtyard's right edge, but the pad's real copper spans
    x in [2.4, 7.4] -- 2.4mm past it.
    """
    lib, mod = "wl-juicer", "_CounterexampleAnchorInsideCopperOutside"
    key = f"{lib}:{mod}"
    synthetic = (
        f'(footprint "{mod}"\n'
        '\t(version 20241229)\n'
        '\t(generator "wl-juicer-gen")\n'
        '\t(generator_version "10.0")\n'
        '\t(layer "F.Cu")\n'
        '\t(descr "synthetic negative control -- never placed on any board")\n'
        '\t(tags "test")\n'
        '\t(attr through_hole)\n'
        '\t(duplicate_pad_numbers_are_jumpers no)\n'
        '\t(pad "1" thru_hole circle\n'
        '\t\t(at 4.9 0)\n'
        '\t\t(size 5.0 5.0)\n'
        '\t\t(drill 1.0)\n'
        '\t\t(layers "*.Cu" "*.Mask")\n'
        '\t)\n'
        '\t(fp_rect\n'
        '\t\t(start -5 -5)\n'
        '\t\t(end 5 5)\n'
        '\t\t(stroke (width 0.05) (type solid))\n'
        '\t\t(fill no)\n'
        '\t\t(layer "F.CrtYd")\n'
        '\t)\n'
        '\t(embedded_fonts no)\n'
        ')'
    )
    monkeypatch.setitem(kicad_pcb._FOOTPRINT_CACHE, key, synthetic)

    # The ANCHOR alone (hardware/gen/kicad_pcb.py's own footprint_pads(), vendored and
    # unedited) reads this pad as safely inside -- the exact blindness this test exists
    # to close, demonstrated here rather than only asserted in prose.
    x0, y0, x1, y1 = footprint_courtyard(lib, mod)
    (ax, ay, _rot), = footprint_pads(lib, mod)["1"]
    assert x0 <= ax <= x1 and y0 <= ay <= y1, (
        "self-test setup: this counter-example is supposed to have its ANCHOR read as "
        "inside the courtyard by the old, anchor-only comparison -- if this assertion "
        "fails the counter-example itself is wrong, not the fix"
    )

    offenders = _pads_whose_copper_extent_is_outside_courtyard(lib, mod)
    assert offenders, (
        "a pad anchored inside its courtyard but with copper (accounting for size/shape/"
        "rotation) extending outside it was not caught -- this is exactly the gap "
        "between 'encloses the anchor' and 'encloses the copper'"
    )
