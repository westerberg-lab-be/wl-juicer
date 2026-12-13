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
here) instead compares each pad's real COPPER bounding box against the courtyard.

ONE IMPLEMENTATION, NOT TWO (coordinator fix round 3). The copper-extent geometry itself
(Pad, pad_geometry(), pad_copper_bbox(), pads_whose_copper_extent_is_outside_courtyard())
lives in hardware/gen/gen_wl_juicer_footprints.py -- imported here, not duplicated --
because that generator's own _verify_bnc_registration() needs the identical comparison,
and wl-shook/docs/lessons-for-future-projects.md Sec.3a's own account is of exactly this
shape of defect: an earlier fix tested one shape class, "the area looked solved", and a
second, shallower copy of the same logic elsewhere disagreed only on the shapes nobody
had tried yet. See gen_wl_juicer_footprints.py's own module-level comment on why sharing
this needs `kicad_pcb` imported there as a whole module (`import kicad_pcb`, not `from
kicad_pcb import names`) rather than the dotted `hardware.gen.kicad_pcb` this file used
to import directly for the same reason -- there is exactly one `_FOOTPRINT_CACHE` in play
throughout this file now, reached via that generator's own re-exported reference.
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from hardware.gen.gen_wl_juicer_footprints import (  # noqa: E402
    BNC_FOOTPRINT, BNC_FOOTPRINT_FORBIDDEN, CustomPadShapeNotSupported, Pad,
    kicad_pcb, pad_copper_bbox, pad_geometry, pads_whose_copper_extent_is_outside_courtyard,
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


def test_every_footprints_courtyard_encloses_its_own_pads():
    """The precondition every courtyard-based collision check silently depends on.

    When a courtyard does not enclose its own pads' real COPPER (not merely their
    anchor points -- see this module's own "WHICH EXTENT" docstring section), every
    check downstream is comparing a rectangle that is not the part. On wl-shook this
    exact defect put a 9.65 mm drill through two op-amps and no check caught it until
    an autorouter could not connect two adjacent pins on one package.
    """
    footprints = _custom_footprints()
    assert tuple(BNC_FOOTPRINT.split(":", 1)) in footprints, BNC_FOOTPRINT
    checked = sum(len(insts) for lib, mod in footprints for insts in kicad_pcb.footprint_pads(lib, mod).values())
    assert checked > 0, (
        f"self-integrity: swept zero pads across {footprints} -- this test would pass "
        f"vacuously"
    )
    bad = [
        msg for lib, mod in footprints
        for msg in pads_whose_copper_extent_is_outside_courtyard(lib, mod)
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
    assert kicad_pcb.footprint_courtyard(lib, mod), f"{lib}:{mod}: no courtyard drawn -- cannot verify"
    offenders = pads_whose_copper_extent_is_outside_courtyard(lib, mod)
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
    lib, mod = "wl-juicer", "Encoder_5W_Keyed"
    key = f"{lib}:{mod}"
    good = kicad_pcb.extract_footprint(lib, mod)  # also populates/confirms the cache entry

    last_x = max(x for insts in kicad_pcb.footprint_pads(lib, mod).values() for (x, _y, _r) in insts)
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

    offenders = pads_whose_copper_extent_is_outside_courtyard(lib, mod)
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
    x0, y0, x1, y1 = kicad_pcb.footprint_courtyard(lib, mod)
    (ax, ay, _rot), = kicad_pcb.footprint_pads(lib, mod)["1"]
    assert x0 <= ax <= x1 and y0 <= ay <= y1, (
        "self-test setup: this counter-example is supposed to have its ANCHOR read as "
        "inside the courtyard by the old, anchor-only comparison -- if this assertion "
        "fails the counter-example itself is wrong, not the fix"
    )

    offenders = pads_whose_copper_extent_is_outside_courtyard(lib, mod)
    assert offenders, (
        "a pad anchored inside its courtyard but with copper (accounting for size/shape/"
        "rotation) extending outside it was not caught -- this is exactly the gap "
        "between 'encloses the anchor' and 'encloses the copper'"
    )


def test_a_trapezoid_pads_rect_delta_widens_its_copper_extent():
    """The 3a pattern one class down: `_pad_geometry()` (fix round 2) never parsed
    `rect_delta`, so a trapezoid pad fell through to the plain rotated-rect branch and
    silently UNDER-stated its real extent.

    Ground truth from a real stock footprint (RF_Antenna:Texas_SWRA416_868MHz_915MHz,
    pad 1: size 0.4x0.8mm, `rect_delta (0 0.3)`, rot 180deg), read directly off it rather
    than hand-built: pcbnew's own GetEffectivePolygon() gives half-extent-x 0.35mm. A
    plain rotated-rect reading of the same pad (ignoring rect_delta) gives 0.20mm -- the
    75% under-statement the coordinator's re-review found.
    """
    pads = pad_geometry("RF_Antenna", "Texas_SWRA416_868MHz_915MHz")
    pad1 = next(p for p in pads if p.number == "1")
    assert pad1.shape == "trapezoid", f"ground-truth fixture pad 1 is {pad1.shape!r}, expected trapezoid"
    assert (pad1.w, pad1.h) == (0.4, 0.8), (pad1.w, pad1.h)
    assert (pad1.delta_x, pad1.delta_y) == (0.0, 0.3), (
        f"rect_delta parsed as ({pad1.delta_x}, {pad1.delta_y}), expected (0.0, 0.3) -- "
        f"either the stock footprint changed or rect_delta parsing regressed"
    )

    x0, y0, x1, y1 = pad_copper_bbox(pad1)
    half_x = (x1 - x0) / 2
    assert half_x == pytest.approx(0.35, abs=1e-6), (
        f"half-extent-x {half_x}, expected 0.35mm (pcbnew's own GetEffectivePolygon() "
        f"ground truth) -- a plain rotated-rect reading (ignoring rect_delta) gives "
        f"0.20mm here, a 75% under-statement"
    )


def test_a_custom_shape_pad_raises_instead_of_being_graded_wrong():
    """A custom pad's `size` is only an anchor/bookkeeping field; its real copper lives
    in `(primitives ...)`, which this check does not parse. Grading it against `size`
    would silently under-state its extent (confirmed against a real example,
    BatteryHolder_Keystone_1057_1x2032 pad 1: `size (1 1)` while its actual polygon
    spans roughly 3.1 x 3.5mm) -- exactly the failure mode this whole fix exists to
    close, one shape class further. This check must refuse rather than guess.
    """
    with pytest.raises(CustomPadShapeNotSupported, match="custom"):
        pad_geometry("Battery", "BatteryHolder_Keystone_1057_1x2032")


def test_the_bnc_land_is_the_makers_drawing():
    """Vitelec drawing VBM511-1502 issue 6 (15 May 15), "RECOMMENDED PCB LAYOUT", mating end
    towards +y: one 1.0 mm hole for the centre contact at the centre of a 6.35 x 6.35 square of
    four 1.7 mm holes. The centre contact is pad 1; every leg is the shell, pad 2 (Step 9n Part 2)."""
    lib, mod = BNC_FOOTPRINT.split(":", 1)
    assert mod == "BNC_Cinch_VBM511-1502_RightAngle_Bulkhead"
    text = (LOCAL_PRETTY / f"{mod}.kicad_mod").read_text()
    got = sorted((m[1], float(m[2]), float(m[3]), float(m[4])) for m in re.finditer(
        r'\(pad "(\d)" thru_hole \w+\s+\(at (-?[\d.]+) (-?[\d.]+)\)\s+\(size [\d. ]+\)\s+'
        r'\(drill ([\d.]+)\)', text))
    assert got == [("1", 0.0, 0.0, 1.0), ("2", -3.175, -3.175, 1.7), ("2", -3.175, 3.175, 1.7),
                   ("2", 3.175, -3.175, 1.7), ("2", 3.175, 3.175, 1.7)]
    # The seat is printed: 7.12 to the flange's rear face, plus the 1.3 flange.
    assert "y = 8.42 mm" in text and "y < 6.92" in text
    assert not (LOCAL_PRETTY / "BNC_Amphenol_112487_RightAngle_Bulkhead.kicad_mod").exists()
