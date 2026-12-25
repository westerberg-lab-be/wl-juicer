"""The top sheet, kicad/fast.kicad_sch: every sheet of sheetlib.SHEETS, the board-to-box point and the mounting holes. Also the project file.

    python3 hardware/fast/gen/gen_top.py     writes all sheets
"""
import importlib
import re

import sheetlib as L

K = L.K
PLAIN = ["5, 12", "170, 12.5", "170, 133.2", "54, 133", "106, 49.3"]   # mm, as in placement/place.py


def holes(top, y):
    """Six M3 holes. One has a pad and is the only place where the board's metal meets the box; five have neither pad nor net."""
    pins = K.unit_pins
    K.unit_pins = lambda block, name, unit: {} if name == "MountingHole" else pins(block, name, unit)   # KiCad's plain hole has no pin
    try:
        p = top.sch.place("Mechanical", "MountingHole_Pad", "H1", "M3, to the box", 40.64, y, footprint="MountingHole:MountingHole_3.2mm_M3_Pad", extra_props={"Note": "at 5, 133"})["1"]
        px, py = (round(c, 2) for c in K.pin_pos(40.64, y, p))
        top.label("CHASSIS", px, py, p.rot)
        top.nets["H1", "1"] = "CHASSIS"
        for i, at in enumerate(PLAIN):
            top.sch.place("Mechanical", "MountingHole", f"H{i + 2}", "M3", round(81.28 + i * 25.4, 2), y, footprint="MountingHole:MountingHole_3.2mm_M3", extra_props={"Note": f"at {at}"})
        for i, b in enumerate(top.sch.body):   # the texts beside the holes, not on them
            if '(lib_id "Mechanical:' in b:
                top.sch.body[i] = re.sub(r'(\(property "(?:Reference|Value)" "[^"]*"\n\t+\(at )(\S+) (\S+) 0\)(\n\t+\(effects \(font \(size 1.27 1.27\)\))',
                                         lambda m: f"{m[1]}{float(m[2]) + 1.27:g} {float(m[3]) - 3.81:g} 0){m[4]} (justify left)", b)
    finally:
        K.unit_pins = pins


def main():
    sheets = {n: importlib.import_module(f"gen_sheet{n.rstrip('ab')}").build(*n.lstrip("0123456789").upper()) for n in L.SHEETS}
    for s in sheets.values():
        s.write()
    top = L.Sheet(0)
    top.sch.root_uuid = L.ROOT_UUID
    for i, (n, (file, title)) in enumerate(L.SHEETS.items()):
        u = top.sch.sheet(f"{n} {title}", f"{file}.kicad_sch", 25.4 + i % 4 * 88.9, 38.1 + i // 4 * 45.72, 63.5, 25.4)
        top.sch.body[-1] = top.sch.body[-1].replace(u, L.sheet_uuid(n), 1)
    top.column(25.4, 203.2)
    top.row("Board to box, at one point only: 1 Mohm and 10 nF, beside hole H1")
    top.part("R1206_1M_800V", ["GND", "CHASSIS"])
    top.part("C1206_10n_1kV", ["GND", "CHASSIS"])
    top.flag("CHASSIS")
    top.text("Holes for M3. Only H1 has a pad; places in mm from the board's corner, as in the placement trial", 17.78, 228.6, 1.778)
    holes(top, 243.84)
    (L.KICAD / "fast.kicad_sch").write_text(top.sch.render("A3").replace('(generator "wl-sync-gen")', '(generator "wl-fast-gen")', 1))
    K.write_project_stub(L.KICAD / "fast.kicad_pro")
    return sheets | {"0": top}


if __name__ == "__main__":
    for n, s in main().items():
        print(f"sheet {n}: {len({r for r, _ in s.nets})} parts, {len(set(s.nets.values()) - {L.NC})} nets")
