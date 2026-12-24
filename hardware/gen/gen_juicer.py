"""Generator for hardware/juicer/juicer.kicad_sch -- the root sheet of wl-xreward's own
schematic hierarchy. Task 4 (.superpowers/sdd/2026-09-12-wl-juicer/task-4-brief.md).

Places the five hierarchical sheet symbols the plan's own file structure names
(hardware/juicer/sheets/*.kicad_sch, task order 5-9 respectively) and nothing else: no
components, no nets, no lib_symbols -- the same division of labour wl-sync's own
hardware/gen/gen_breakout.py established for its own root sheet. Confirmed empirically
there (and re-confirmed here, see task-4-report.md): a `(sheet ...)` referencing a
not-yet-existing child file produces zero `kicad-cli sch erc` violations, so nothing here
needs Tasks 5-9's own child files to exist yet -- each of those tasks creates its own
child file when it populates that sheet, per the plan's own division of labour.

Global labels connect across the whole project by name regardless of sheet boundaries
(hardware/gen/kicad_sch.py's own house idiom -- see gen_breakout_power.py in wl-sync for
the worked example), which is what lets a net declared on one child sheet be consumed by
another with no hierarchical sheet pins -- so this root sheet needs none either.
"""
from pathlib import Path

from kicad_sch import Sch
from juicer_routing import write_project

OUT = Path(__file__).resolve().parent.parent / "juicer"

# Task order 5-9 respectively (task-4-brief.md's own "Context the brief cannot know").
SHEET_NAMES = ["power", "interface", "sequencer", "drive", "sensors"]
assert len(SHEET_NAMES) == 5

# Same per-cell box size and column pitch as wl-sync's own gen_breakout.py, reused rather
# than reinvented -- this project's five sheets all fit in one row of that same grid.
BOX_W, BOX_H = 76.2, 38.1
X0, Y0 = 20.32, 20.32
COL_PITCH = 88.9
N_COLS = 5


def build() -> Sch:
    sch = Sch(project="juicer")
    for i, name in enumerate(SHEET_NAMES):
        x = X0 + (i % N_COLS) * COL_PITCH
        y = Y0
        sch.sheet(name, f"sheets/{name}.kicad_sch", x, y, BOX_W, BOX_H)
    return sch


def main() -> None:
    sch = build()
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "juicer.kicad_sch"
    sch_path.write_text(sch.render(paper="A2"))
    write_project(OUT / "juicer.kicad_pro")
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"{len(SHEET_NAMES)} sheet symbols placed: {SHEET_NAMES}")


if __name__ == "__main__":
    main()
