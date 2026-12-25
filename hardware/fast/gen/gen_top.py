"""The top sheet, kicad/fast.kicad_sch, with every sheet of sheetlib.SHEETS, and the project file. The board-to-box point and the holes come with task 8.

    python3 hardware/fast/gen/gen_top.py     writes all sheets
"""
import importlib

import sheetlib as L


def main():
    sheets = {n: importlib.import_module(f"gen_sheet{n.rstrip('ab')}").build(*n.lstrip("0123456789").upper()) for n in L.SHEETS}
    for s in sheets.values():
        s.write()
    L.stable_ids("top")
    top = L.K.Sch(project=L.PROJECT, root_uuid=L.ROOT_UUID)
    top.root_uuid, top.instance_path_prefix = L.ROOT_UUID, f"/{L.ROOT_UUID}"
    for i, (n, (file, title)) in enumerate(L.SHEETS.items()):
        u = top.sheet(f"{n} {title}", f"{file}.kicad_sch", 25.4 + i % 4 * 88.9, 38.1 + i // 4 * 63.5, 63.5, 25.4)
        top.body[-1] = top.body[-1].replace(u, L.sheet_uuid(n), 1)
    top.text("Fast reward pump. On paper only: nothing is built or measured.", 25.4, 20.32, 2.54)
    (L.KICAD / "fast.kicad_sch").write_text(top.render("A3").replace('(generator "wl-sync-gen")', '(generator "wl-fast-gen")', 1))
    L.K.write_project_stub(L.KICAD / "fast.kicad_pro")
    return sheets


if __name__ == "__main__":
    for n, s in main().items():
        print(f"sheet {n}: {len({r for r, _ in s.nets})} parts, {len(set(s.nets.values()) - {L.NC})} nets")
