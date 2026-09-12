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
"""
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


def _pads_outside_courtyard(lib: str, mod: str) -> list[str]:
    """Every `pad N at (x, y)` string for a pad lying outside its own footprint's
    courtyard -- the one comparison every test below is built from."""
    courtyard = footprint_courtyard(lib, mod)
    if not courtyard:
        return []
    x0, y0, x1, y1 = courtyard
    return [
        f"{lib}:{mod}: pad {num} at ({px}, {py}) lies outside its own courtyard {courtyard}"
        for num, instances in footprint_pads(lib, mod).items()
        for (px, py, _rot) in instances
        if not (x0 - 1e-6 <= px <= x1 + 1e-6 and y0 - 1e-6 <= py <= y1 + 1e-6)
    ]


def test_every_footprints_courtyard_encloses_its_own_pads():
    """The precondition every courtyard-based collision check silently depends on.

    When a courtyard does not enclose its own pads, every check downstream is
    comparing a rectangle that is not the part. On wl-shook this exact defect put a
    9.65 mm drill through two op-amps and no check caught it until an autorouter
    could not connect two adjacent pins on one package.
    """
    footprints = _custom_footprints() + [tuple(BNC_FOOTPRINT.split(":", 1))]
    checked = sum(len(insts) for lib, mod in footprints for insts in footprint_pads(lib, mod).values())
    assert checked > 0, (
        f"self-integrity: swept zero pads across {footprints} -- this test would pass "
        f"vacuously"
    )
    bad = [msg for lib, mod in footprints for msg in _pads_outside_courtyard(lib, mod)]
    assert not bad, (
        "footprints whose courtyard understates their real extent -- every "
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
    offenders = _pads_outside_courtyard(lib, mod)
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

    offenders = _pads_outside_courtyard(lib, mod)
    assert offenders, (
        "self-test setup failed to produce a too-small courtyard -- every pad still "
        "reads as inside it, so this negative control proves nothing"
    )
