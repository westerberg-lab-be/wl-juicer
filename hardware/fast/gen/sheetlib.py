"""Helper for the sheets of the fast pump: a part, its pins and their nets in one line.

Uses the repository's writer, hardware/gen/kicad_sch.py, unchanged. Connections are by name: a label sits on every pin.
Two things differ from the slow design's generators: every number KiCad needs (uuid) follows from the sheet and the part,
so the same script always writes the same file; and each sheet numbers its parts from its own hundred (R101 on sheet 1).

Order numbers come from the library (gen_parts.py) or, for other values of the same series, from values.csv.
"""
import csv
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
KICAD = HERE.parent / "kicad"
sys.path.insert(0, str(HERE.parents[1] / "gen"))
import kicad_sch as K  # noqa: E402

K.LOCAL_SYMDIR = KICAD
SPACE = uuid.UUID("5f0b6c1e-8f0e-5d0c-9a53-6a0f1f2c7d11")
PROJECT = "fast"
ROOT_UUID = str(uuid.uuid5(SPACE, "root"))
NC = "NC"  # a pin left open on purpose
# number, file, title; the order of section 15.1. A sheet is on the top sheet once its file exists.
# A letter behind the number: one drawing, made twice, with its own first part number and its own net names.
SHEETS = {"1": ("1-packs-motor-rail", "Packs and motor rail"), "2": ("2-small-rails", "Small rails"),
          "3a": ("3a-phase-a", "Phase drive A"), "3b": ("3b-phase-b", "Phase drive B"),
          "4": ("4-both-must-agree", "Both must agree"), "5": ("5-fpga", "FPGA"), "6": ("6-microcontroller", "Microcontroller"),
          "7": ("7-fibers", "Fibers"), "8": ("8-encoder-buttons", "Encoder and buttons"), "9": ("9-sensors", "Sensors"), "10": ("10-speaker", "Speaker")}
FIRST = {"0": 0, "1": 100, "2": 200, "3a": 300, "3b": 350, "4": 400, "5": 500, "6": 600, "7": 700, "8": 800, "9": 900, "10": 950}   # sheet 10: from 950, so that the first digit of a number stays the sheet for all others
VALUES = {r["name"]: r for r in csv.DictReader(open(HERE / "values.csv", newline=""))}
SHEET_URL = {"RC": "https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L",
             "M220": "https://pim.murata.com/asset/pim4/ceramicCapacitorSMD/GCM188R71H224KA64-01A-EN_PDF_CERAMICCAPACITORSMD",
             "M15": "https://pim.murata.com/asset/pim4/ceramicCapacitorSMD/GCM188R71H153KA37-01A-EN_PDF_CERAMICCAPACITORSMD",
             "M680": "https://pim.murata.com/asset/pim4/ceramicCapacitorSMD/GCM1885C1H681JA16-01A-EN_PDF_CERAMICCAPACITORSMD",
             "RT": "https://yageogroup.com/content/datasheet/asset/file/PYU-RT_1-TO-0-01_ROHS_L"}


def stable_ids(name):
    """Make kicad_sch's uid() give the same series for the same sheet."""
    n = iter(range(10 ** 9))
    K.uid = lambda: str(uuid.uuid5(SPACE, f"{name}/{next(n)}"))


def sheet_uuid(number):
    return str(uuid.uuid5(SPACE, f"sheet {number}"))


def _props(symbol):
    block = K.extract_symbol("wl-fast", symbol)
    return {k: re.match(r'\(property "[^"]*" "((?:[^"\\]|\\.)*)"', v)[1] for k, v in K._top_properties(block).items()}


class Sheet:
    def __init__(self, number):
        self.number, (self.file, self.title) = number, SHEETS[str(number)] if number else ("fast", "Top")
        stable_ids(self.file)
        number = str(number)
        first = FIRST[number]
        self.sch = K.Sch(project=PROJECT, instance_path_prefix=f"/{ROOT_UUID}/{sheet_uuid(number)}" if number != "0" else f"/{ROOT_UUID}",
                         ref_start={p: first for p in ("R", "C", "D", "Q", "U", "J", "TP", "F", "Y", "SW")} | {"#PWR": first})
        self.nets = {}  # (ref, pin) -> net
        self.x = self.y = 0
        self.row_y, self.col = 43.18, 25.4
        self.text(f"Sheet {number}: {self.title}" if first else "Fast reward pump. On paper only: nothing is built or measured.", 17.78, 15.24, 2.54)

    def text(self, line, x, y, size):
        self.sch.text(line, x, y, size)
        self.sch.body[-1] = self.sch.body[-1].replace(f"(size {size} {size})))", f"(size {size} {size})) (justify left))", 1)

    def row(self, title, height=53.34, first=False):
        """Start a new row of parts with its own heading."""
        if self.x:
            self.row_y += height
        self.x = self.col
        self.y = self.row_y
        self.text(title, self.col - 7.62, self.y - 21.59, 1.778)

    def column(self, x, y):
        """Go on with the next row at another place of the sheet."""
        self.col, self.row_y, self.x = x, y, 0

    def label(self, net, x, y, rot):
        # rot is the direction the pin points into the body: 0 = body to the right, so the label goes left
        angle, just = {0: (180, "right"), 180: (0, "left"), 270: (90, "left"), 90: (270, "right")}[int(rot) % 360]
        self.sch.label(net, x, y)
        s = self.sch.body[-1]
        self.sch.body[-1] = s.replace(f"(at {x} {y} 0)\n\t\t(effects (font (size 1.27 1.27)) (justify left))",
                                      f"(at {x} {y} {angle})\n\t\t(effects (font (size 1.27 1.27)) (justify {just}))", 1)

    def part(self, kind, nets, note="", fitted=True, unit=1, ref=None):
        """Place `kind` (a library part or a name in values.csv) at the next place. nets: pin number -> net, or one net per pin in order.
        A case with several gates is placed gate by gate: `unit`, and `ref` of the first one."""
        v = VALUES.get(kind)
        symbol = v["library_part"] if v else kind
        props = _props(symbol)
        value = v["value"] if v else props["Value"]
        if v:
            props |= {"MPN": v["MPN"], "Supplier PN": v["digikey"], "Datasheet": SHEET_URL[v["datasheet"]],
                      "Description": "wire link" if v["MPN"] == "none" else f"{v['value'][:-1]} {v['value'][-1]}F, 50 V, {'C0G' if v['value'][-1] == 'p' else 'X7R'}, 0603" if symbol[0] == "C" else f"{v['value']}, {symbol[1:5]}, Yageo {v['datasheet']} series"}
        ref = ref or self.sch.next_ref(props["Reference"])
        extra = {k: props[k] for k in ("Description", "Manufacturer", "MPN", "Supplier", "Supplier PN") if k in props}
        if note:
            extra["Note"] = note
        K_pins = K.unit_pins(K.extract_symbol("wl-fast", symbol), symbol, unit)
        if not isinstance(nets, dict):
            nets = dict(zip(sorted(K_pins, key=int), nets, strict=True))
        assert set(nets) == set(K_pins), f"{ref} {kind}: nets for {sorted(nets)}, pins are {sorted(K_pins)}"
        left = max((9 * 1.27 + len(nets[n]) * 1.15 for n, p in K_pins.items() if int(p.rot) == 0 and nets[n] != NC), default=2.54)
        right = max((9 * 1.27 + len(nets[n]) * 1.15 for n, p in K_pins.items() if int(p.rot) == 180 and nets[n] != NC), default=8.89 + len(value) * .9)
        half = max(abs(p.x) for p in K_pins.values())
        x = round((self.x + left + half) / 2.54) * 2.54
        self.x = x + half + right
        y = self.y
        x, y = round(x, 2), round(round(y / 2.54) * 2.54, 2)
        pins = self.sch.place("wl-fast", symbol, ref, value, x, y, footprint=props["Footprint"], extra_props=extra, dnp=not fitted, unit=unit)
        # reference and value: beside an upright part, above any other
        upright = {int(p.rot) for p in pins.values()} <= {90, 270} and len(pins) == 2
        top = max(p.y for p in pins.values())
        tx, ty = x - 2.54, y - top - (10.16 if symbol == "TestPoint_5000" else 7.62 if len(pins) > 4 else 6.35)
        if upright:
            tx, ty = x + 2.54, y - 1.27
        elif any(int(p.rot) == 270 for p in pins.values()):
            tx, ty = x + (10.16 if len(pins) > 6 else 5.08), y - (10.16 if len(pins) > 6 else 5.08)
        body = self.sch.body[-1]
        for dy, old, name in ((0, y, ref), (2.54, y + 2.54, value)):
            was = f'"{name}"\n\t\t\t(at {x + 2.032} {old} 0)\n\t\t\t(effects (font (size 1.27 1.27)))'
            assert was in body, was
            body = body.replace(was, f'"{name}"\n\t\t\t(at {round(tx, 2)} {round(ty + dy, 2)} 0)\n\t\t\t(effects (font (size 1.27 1.27)) (justify left))', 1)
        self.sch.body[-1] = body
        self.sch.body[-1] = self.sch.body[-1].replace('(property "Datasheet" ""', f'(property "Datasheet" "{props["Datasheet"]}"', 1)
        for n, p in pins.items():
            px, py = (round(c, 2) for c in K.pin_pos(x, y, p))
            if nets[n] == NC:
                self.sch.no_connect(px, py)
            else:
                self.label(nets[n], px, py, p.rot)
            self.nets[ref, n] = nets[n]
        return ref

    def flag(self, *nets):
        """PWR_FLAG: for a net that feeds supply pins but gets its power through passive parts."""
        for net in nets:
            self.sch.power_flag(net, round(round((self.x + 12.7) / 2.54) * 2.54, 2), round(round(self.y / 2.54) * 2.54, 2))
            self.x += 25.4

    def note(self, lines):
        self.row_y += 30.48
        for i, line in enumerate(lines):
            self.text(line, self.col - 7.62, self.row_y + i * 2.54, 1.524)
        self.row_y += len(lines) * 2.54

    def write(self, paper="A2"):
        (KICAD / f"{self.file}.kicad_sch").write_text(re.sub(r'\(generator "[^"]*"\)', '(generator "wl-fast-gen")', self.sch.render(paper), count=1))
        return self
