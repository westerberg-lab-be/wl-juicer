"""Task 11 (BOM lock): every placed unit of a part carries that part's footprint, and every
on-board part has one.

Two defects this closes, both found at BOM lock (hardware/juicer/design-review.md):

- A multi-unit IC's power unit was often placed without a footprint while its logic units
  had one. KiCad takes the part's footprint from whichever unit carries it, so the netlist
  was right, but kicad-cli's BOM grouped the power unit as a separate, footprint-less line.
- U52 (74HC86), U53 (LM2904), U54 and U55 (74HCT04) had no footprint on any unit, so the
  board would have had no land for them. Those are fixed where they are placed; this pass
  makes a recurrence a generation-time failure rather than a BOM-time surprise.

Local to this project, like gen_juicer_power.py's _place_off_board(): the vendored
kicad_sch.py is not edited. It reads and rewrites only the "Footprint" property of symbol
instances in `sch.body`, the text Sch.place() itself wrote.
"""
from __future__ import annotations

import re

_REF_RE = re.compile(r'\(property "Reference" "([^"]*)"')
_FP_RE = re.compile(r'\(property "Footprint" "([^"]*)"')


def lock_unit_footprints(sch) -> None:
    by_ref: dict[str, set[str]] = {}
    symbols = []
    for i, block in enumerate(sch.body):
        if not block.startswith("\t(symbol\n") or "(lib_id " not in block:
            continue
        ref = _REF_RE.search(block).group(1)
        if ref.startswith("#"):
            continue
        fp = _FP_RE.search(block).group(1)
        on_board = "(on_board yes)" in block
        symbols.append((i, ref, fp, on_board))
        if fp:
            by_ref.setdefault(ref, set()).add(fp)
    clash = {r: f for r, f in by_ref.items() if len(f) > 1}
    assert not clash, f"units of one part disagree on footprint: {clash}"
    for i, ref, fp, on_board in symbols:
        want = next(iter(by_ref.get(ref, {""})))
        if not fp and want:
            sch.body[i] = _FP_RE.sub(f'(property "Footprint" "{want}"', sch.body[i], count=1)
            sch.footprints[ref] = want
    missing = sorted({ref for _i, ref, _fp, on_board in symbols
                      if on_board and not by_ref.get(ref)})
    assert not missing, f"on-board parts with no footprint on any unit: {missing}"
