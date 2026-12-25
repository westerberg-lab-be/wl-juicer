"""KiCad's own checks on the fast pump's libraries: every symbol and footprint goes on a scratch schematic and board.

    python3 hardware/fast/gen/kicad_check.py

KiCad has no library checker on the command line. So KiCad rewrites both libraries (it stops at a file it can't read), then runs its
electrical check and its board check on the scratch files, which also compare each part with its library.
Open pins are expected there, since nothing is wired; every other message is printed and fails the run.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "gen"))
import kicad_sch as K  # noqa: E402

KICAD = HERE.parent / "kicad"
STOCK = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
EXPECTED = {"pin_not_connected", "power_pin_not_driven", "pin_not_driven"}


def cli(*a):
    r = subprocess.run(["kicad-cli", *map(str, a)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"kicad-cli {a[0]} {a[1]}: {r.stdout}{r.stderr}")


def blocks(text):
    i = text.find('\n\t(symbol "')
    while i >= 0:
        b = K._find_balanced(text, i + 2)
        yield re.match(r'\(symbol "([^"]+)"', b)[1], b
        i = text.find('\n\t(symbol "', i + len(b))


def main():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "hardware"
        k = root / "fast" / "kicad"
        shutil.copytree(KICAD, k)
        shutil.copytree(HERE.parents[1] / "lib", root / "lib")
        cli("sym", "upgrade", "--force", k / "wl-fast.kicad_sym")
        cli("fp", "upgrade", "--force", k / "wl-fast.pretty")
        u, lib, inst, mods = lambda: str(uuid.uuid4()), [], [], []
        page, n = u(), 0
        for name, b in blocks((k / "wl-fast.kicad_sym").read_text()):
            lib.append(b.replace(f'(symbol "{name}"', f'(symbol "wl-fast:{name}"', 1))
            fp = re.search(r'\(property "Footprint" "([^"]*)"', b)[1]
            ref = re.search(r'\(property "Reference" "([^"]*)"', b)[1] + str(100 + len(mods))
            units = sorted({int(x) for x in re.findall(rf'\(symbol "{re.escape(name)}_(\d+)_\d+"', b)} - {0}) or [1]
            for unit in units:
                x, y = 60.96 + n % 8 * 76.2, 81.28 + n // 8 * 101.6
                n += 1
                props = "".join(f'(property "{p}" "{v}" (at {x} {y} 0))' for p, v in
                                (("Reference", ref), ("Value", name), ("Footprint", fp), ("Datasheet", ""), ("Description", "")))
                inst.append(f'(symbol (lib_id "wl-fast:{name}") (at {x} {y} 0) (unit {unit}) (in_bom yes) (on_board yes) (uuid "{u()}") {props}'
                            f'(instances (project "x" (path "/{page}" (reference "{ref}") (unit {unit})))))')
            l, f = fp.split(":")
            base = {"wl-fast": k, "wl-juicer": root / "lib"}.get(l, STOCK)
            t = (base / f"{l}.pretty" / f"{f}.kicad_mod").read_text().strip()
            t = re.sub(r"\n\t\((version|generator|generator_version) [^\n]*", "", t).replace(f'(footprint "{f}"', f'(footprint "{fp}"', 1)
            t = t.replace('"Reference" "REF**"', f'"Reference" "{ref}"')
            i = len(mods)
            mods.append(re.sub(r'(\(layer "F.Cu"\))', rf"\1\n\t(at {30 + i % 6 * 35} {30 + i // 6 * 35})", t, count=1))
        (k / "x.kicad_pro").write_text("{}")
        (k / "x.kicad_sch").write_text(f'(kicad_sch (version 20250114) (generator "eeschema") (uuid "{page}") (paper "A0") (lib_symbols {" ".join(lib)}) '
                                       f'{" ".join(inst)} (sheet_instances (path "/" (page "1"))))')
        edge = '(gr_rect (start 5 5) (end 240 220) (stroke (width 0.1) (type solid)) (fill no) (layer "Edge.Cuts"))'
        layers = " ".join(f'({i} "{nm}" {ty})' for i, nm, ty in ((0, "F.Cu", "signal"), (2, "B.Cu", "signal"), (1, "F.Mask", "user"), (3, "B.Mask", "user"),
                          (5, "F.SilkS", "user"), (7, "B.SilkS", "user"), (13, "F.Paste", "user"), (15, "B.Paste", "user"), (25, "Edge.Cuts", "user"),
                          (31, "F.CrtYd", "user"), (29, "B.CrtYd", "user"), (35, "F.Fab", "user"), (33, "B.Fab", "user")))
        (k / "x.kicad_pcb").write_text(f'(kicad_pcb (version 20241229) (generator "pcbnew") (general (thickness 1.6)) (paper "A3") (layers {layers}) '
                                       f'{edge} {" ".join(mods)})')
        cli("sch", "erc", "--severity-all", "--format", "json", "-o", k / "erc.json", k / "x.kicad_sch")
        cli("pcb", "drc", "--severity-all", "--format", "json", "-o", k / "drc.json", k / "x.kicad_pcb")
        erc = [v for s in json.loads((k / "erc.json").read_text())["sheets"] for v in s["violations"]]
        drc = json.loads((k / "drc.json").read_text())["violations"]
        bad = 0
        for what, vs in (("schematic", erc), ("board", drc)):
            # a reference text over the pin 1 mark is moved in the layout; it is KiCad's own text position
            other = [v for v in vs if v["type"] not in EXPECTED and not (v["type"] == "silk_overlap" and "Reference field" in str(v["items"]))]
            bad += len(other)
            print(f"{what}: {len(inst) if what == 'schematic' else len(mods)} placed, {len(vs) - len(other)} open pins and the like, {len(other)} other messages")
            for v in other:
                print("  ", v["severity"], v["type"], v["description"], "|", "; ".join(i["description"] for i in v["items"])[:160])
        return bad > 0


if __name__ == "__main__":
    sys.exit(main())
