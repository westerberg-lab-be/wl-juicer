"""Compare every symbol and footprint of the fast pump with the pin table and with the land patterns in the makers' sheets.

    python3 hardware/fast/gen/check_parts.py            the check; exit 1 on any fault
    python3 hardware/fast/gen/check_parts.py --plant    plants one fault at a time in a copy and shows that each is found

It reads the files as KiCad does and shares no code or list with gen_parts.py.
What it can't see: a pin table that is wrong itself. That is what the second, separate pin table is for.
"""
import csv
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
KICAD = HERE.parent / "kicad"
STOCK = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
SLOW = HERE.parents[1] / "lib"


def sexp(text):
    stack, cur = [], []
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text):
        if m[2] == "(":
            stack.append(cur)
            cur = []
        elif m[2] == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(m[1] if m[1] is not None else m[3])
    assert not stack and len(cur) == 1, "unbalanced file"
    return cur[0]


def kids(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def rows(step, first, n, x, w, h):
    """n pads in a column at x, from `first` in steps of `step`."""
    return [(x, first + i * step, w, h) for i in range(n)]


def dual(n, pitch, x, w, h):
    m = n // 2
    y = -(m - 1) / 2 * pitch
    return dict(enumerate(rows(pitch, y, m, -x, w, h) + rows(-pitch, -y, m, x, w, h), 1))


def quad(n, pitch, r, w, h):
    m = n // 4
    a = (m - 1) / 2 * pitch
    s = [-a + i * pitch for i in range(m)]
    return dict(enumerate([(-r, v, w, h) for v in s] + [(v, r, h, w) for v in s] + [(r, -v, w, h) for v in s] + [(-v, -r, h, w) for v in s], 1))


# Land patterns as the sheets print them, seen from above: pin -> x, y, width, height in mm (y downwards)
SOT23 = {1: (-.975, -.95, .95, .56), 2: (-.975, .95, .95, .56), 3: (.975, 0, .95, .56)}
SOT235 = {1: (-1.3, -.95, 1.1, .6), 2: (-1.3, 0, 1.1, .6), 3: (-1.3, .95, 1.1, .6), 4: (1.3, .95, 1.1, .6), 5: (1.3, -.95, 1.1, .6)}
ECS = {1: (-.725, -.925, .8, .9), 2: (-.725, .925, .8, .9), 3: (.725, .925, .8, .9), 4: (.725, -.925, .8, .9)}
SO8, SO14 = dual(8, 1.27, 2.7, 1.55, .6), dual(14, 1.27, 2.7, 1.55, .6)
def two(gap, w, h):
    """Two pads, `gap` apart."""
    return {1: (-(gap + w) / 2, 0, w, h), 2: ((gap + w) / 2, 0, w, h)}


def row(n, pitch):
    return {i: (pitch * (i - 1), 0) for i in range(1, n + 1)}


KEMET = {"0603": two(.65, .95, 1.0), "0805": two(.65, 1.15, 1.45), "1210": two(1.85, 1.15, 2.7)}     # C1002, table 3, nominal: C is a pad's middle from the centre
LANDS = {
    "MMBT3904": SOT23, "BSS138": SOT23, "BAT54": SOT23, "BAT54S": SOT23, "AO3400A": SOT23,   # AOS prints no land: the same body
    "SQM120P04-04L": {1: (-6.35, -2.54, 3.429, 1.257), 2: (3.556, 0, 9.017, 10.668), 3: (-6.35, 2.54, 3.429, 1.257)},   # 73397
    "LTC4414": dual(8, .65, 2.17, .889, .42),
    "TPS7A4901": {**dual(8, .65, 2.2, 1.4, .45), 9: (0, 0, 1.57, 1.89)},
    "TC4427A": SO8, "INA180A2": SOT235, "TLV9001": SOT235, "SN74AHCT14": SO14, "SN74HCT08": SO14,
    "FM25CL64B": SO8,   # the sheet prints only the body, to JEDEC MS-012: land of the same body from TI
    "ECS-2520MV-250": ECS, "ECS-2520MV-080": ECS, "STM32G081RBT6": quad(64, .5, 5.75, 1.2, .3),
    "WSR5R1000FEA": two(5.21, 3.94, 5.84), "SN74LVC541A": dual(20, .65, 3.5, 1.85, .45),
    "MIC2091-1": {n: (x / 1.3 * 1.315, y, 1.0, .66) for n, (x, y, w, h) in SOT235.items()},   # DS20006611A, page 21
    # second round
    "LCMXO2-1200HC": quad(100, .5, 7.625, .75, .27),    # the sheet prints no land: the largest foot, 16 mm over the leads (FPGA-DS-02053, page 68)
    "TPS7A4501": {**{i: (-10.6, 1.7 * (i - 3), 3.4, 1.0) for i in range(1, 6)}, 6: (0, 0, 8.6, 10.7)},     # 4208208-3/C
    "TPS7A4533": {**{i: (-3, 1.27 * (i - 3), 2.05, .65) for i in range(1, 6)}, 6: (3, 0, 2.05, 3.2)},      # 4214845/C
    "SM05": SOT23,
    "MMSZ5242B": two(2.36, .91, 1.22), "MMSZ5248B": two(2.36, .91, 1.22), "SMCJ20A": two(4.69, 1.52, 3.07), "LTST-C170KGKT": two(.9, 1.2, 1.2),
    "WSL2512_5m": two(3.18, 2.11, 3.68), "C1210_2u2_100V": KEMET["1210"], "C1210_10u_50V": KEMET["1210"], "C0805_10u_25V": KEMET["0805"],
    "C0805_1u_50V": KEMET["0805"], "C0603_100n_50V": KEMET["0603"],
    "C1206_10n_1kV": two(1.85, 1.15, 1.8),   # C1010, page 9, nominal
    "R1206_1M_800V": two(2.1, 1.3, 1.8),     # Bourns CHV, page 2
    # Yageo prints no land: the largest end faces of the part (V.14, table 1)
    "R2512_33R": two(4.75, .8, 3.1), "R2512_1k": two(4.75, .8, 3.1), "R1210_47R": two(1.7, .7, 2.6), "R0805_10k": two(.9, .55, 1.25),
}
# Leads through the board: pin -> x, y seen from above; smallest hole. TO: the largest lead's diagonal plus 0.1 mm
HOLES = {
    "IXTH75N10L2": ({1: (0, 0), 2: (5.45, 0), 3: (10.9, 0)}, 1.71), **dict.fromkeys(("IRF4905", "IRLZ44N"), (row(3, 2.54), 1.28)),
    **dict.fromkeys(("HFBR-1414TZ", "HFBR-2412TZ"), ({i: (0, 2.54 * (i - 1)) if i < 5 else (2.54, 2.54 * (8 - i)) for i in range(1, 9)}, 1.10)),    # 1.02 mm + 0.08 mm tolerance
    "C_2200u_35V": (row(2, 7.5), .98), "C_470u_35V": (row(2, 5.0), .78),      # lead + 0.08 + 0.1 mm
    "OSTTC022162": (row(2, 5.08), 1.30), "B2B-XH-A": (row(2, 2.5), 1.03), "B3B-XH-A": (row(3, 2.5), .98), "B4B-XH-A": (row(4, 2.5), .98),
    "B8B-PHDSS": ({i: ((i - 1) // 2 * 2.0, (i - 1) % 2 * 2.0) for i in range(1, 9)}, .78),      # ePHD page 1, turned by 180 degrees
    "B5B-XH-A": (row(5, 2.5), .98), "B5B-PH-K-S": (row(5, 2.0), .78), "B4P-VH": (row(4, 3.96), 1.73),   # JST's smallest hole + 0.08 mm
    **{f"PRPC{n:03d}SAAN-RC": (row(n, 2.54), 1.0) for n in (2, 5, 8)},
    "3557-2": ({1: (0, 0), 2: (0, 3.4), 3: (13.5, 0), 4: (13.5, 3.4)}, 1.68),     # K75 page 47: hole 1.6 mm + 0.08 mm
    "TestPoint_5000": ({1: (0, 0)}, 1.0),
}
# A single row looks the same from both ends. So also the body's edges above and below the pins, with pin 1 left and the last pin right (mm)
SIDE = {"B5B-PH-K-S": (-1.7, 2.8), "OSTTC022162": (-4.2, 3.3), "B4P-VH": (None, 4.8)}     # ePH pages 1 and 3; OSTTCXX2162; eVH page 4

COVER = .9      # share of the sheet's pad that the footprint's pad must cover
LESS = {"C0805_10u_25V": .86, "C0805_1u_50V": .86,   # KiCad's pad is 1.0 mm long, KEMET's 1.15; it still reaches from 0.45 mm to 0.45 mm beyond the chip
        "MIC2091-1": .88,       # KiCad's pad is 0.60 mm wide, Microchip's 0.66, the lead at most 0.50
        "R1206_1M_800V": .72,   # KiCad's pad is 1.15 mm long and Bourns' 1.30, further out; it still reaches 0.45 mm beyond the chip, as in the slow design
        "SN74LVC541A": .88}     # KiCad's pad is 0.40 mm wide, TI's example 0.45, the lead at most 0.38 (4214851/B): still wider than the lead
SHIFT = .15     # mm, a pin's largest distance from its place, across the row or for a hole


def symbols(path):
    out = {}
    for s in kids(sexp(path.read_text()), "symbol"):
        assert s[1] not in out, f"symbol {s[1]} twice"
        pins, signs = [], []
        for u in kids(s, "symbol"):
            unit, style = u[1].rsplit("_", 2)[1:]
            for p in kids(u, "pin"):
                at = kids(p, "at")[0]
                pins.append((unit, style, kids(p, "number")[0][1], kids(p, "name")[0][1], p[1], float(at[1]), float(at[2])))
            signs += [(unit, t[1], float(kids(t, "at")[0][1]), float(kids(t, "at")[0][2])) for t in kids(u, "text")]
        out[s[1]] = pins, signs, {p[1]: p[2] for p in kids(s, "property")}
    return out


def footprint(kicad, ref):
    lib, name = ref.split(":")
    base = {"wl-fast": kicad, "wl-juicer": SLOW}.get(lib, STOCK)
    pads = []
    for p in kids(sexp((base / f"{lib}.pretty" / f"{name}.kicad_mod").read_text()), "pad"):
        at, size, drill = kids(p, "at")[0], kids(p, "size")[0], kids(p, "drill")
        x, y, w, h = float(at[1]), float(at[2]), float(size[1]), float(size[2])
        if len(at) > 3 and float(at[3]) % 180 == 90:
            w, h = h, w
        d = min(float(v) for v in drill[0][1:] if isinstance(v, str) and v != "oval") if drill else 0
        pads.append((p[1], p[2], x, y, w, h, d, kids(p, "layers")[0][1:]))
    return pads


def side(kicad, ref):
    """Upper and lower edge of the body drawing, y."""
    lib, name = ref.split(":")
    base = {"wl-fast": kicad, "wl-juicer": SLOW}.get(lib, STOCK)
    ys = []
    fp = sexp((base / f"{lib}.pretty" / f"{name}.kicad_mod").read_text())
    for kind in ("fp_line", "fp_rect"):
        ys += [float(kids(g, e)[0][2]) for g in kids(fp, kind) if kids(g, "layer")[0][1] == "F.Fab" for e in ("start", "end")]
    return min(ys), max(ys)


def turn(v, k):
    x, y, *wh = v
    for _ in range(k):
        x, y, wh = -y, x, wh[::-1]
    return (x, y, *wh)


def middle(items):
    e = [(x - w / 2, x + w / 2, y - h / 2, y + h / 2) for x, y, w, h in items]
    return (min(v[0] for v in e) + max(v[1] for v in e)) / 2, (min(v[2] for v in e) + max(v[3] for v in e)) / 2


def land_faults(part, pads):
    have = {int(n): (x, y, w, h) for n, _, x, y, w, h, _, _ in pads if n}
    if part in HOLES:
        want, hole = HOLES[part]
        want = {k: (*v, 0, 0) for k, v in want.items()}
        have = {k: (v[0], v[1], 0, 0) for k, v in have.items()}
        small = [n for n, _, _, _, _, _, d, _ in pads if n and d < hole]
        if small:
            return [f"holes of pins {small} are below {hole} mm"]
    elif part in LANDS:
        want = LANDS[part]
    else:
        return ["no land pattern from a sheet"]
    if set(want) != set(have):
        return ["pads differ from the land pattern"]
    best = None
    for k in range(4):      # a footprint may lie turned, never mirrored
        w = {n: turn(v, k) for n, v in want.items()}
        (ax, ay), (bx, by) = middle(w.values()), middle(have.values())
        bad = []
        for n, (x, y, pw, ph) in w.items():
            x, y = x + bx - ax, y + by - ay
            hx, hy, hw, hh = have[n]
            if part in HOLES:
                if abs(hx - x) > SHIFT or abs(hy - y) > SHIFT:
                    bad.append(f"pin {n} is off by {hx - x:.2f}, {hy - y:.2f} mm")
                continue
            ox = min(x + pw / 2, hx + hw / 2) - max(x - pw / 2, hx - hw / 2)
            oy = min(y + ph / 2, hy + hh / 2) - max(y - ph / 2, hy - hh / 2)
            share = max(ox, 0) * max(oy, 0) / (pw * ph)
            if share < LESS.get(part, COVER):
                bad.append(f"pad {n} covers {share:.0%} of the sheet's pad")
        if best is None or len(bad) < len(best):
            best = bad
    return best


def check(kicad, stage=None):
    faults = []
    table = defaultdict(dict)
    info = {}
    sheets = {r["sheet"] for r in csv.DictReader(open(kicad / "sheets.csv"))}
    for r in csv.DictReader(open(kicad / "pin-table.csv")):
        p = r["part"]
        if r["pin"] in table[p]:
            faults.append(f"{p}: pin {r['pin']} twice in the pin table")
        if not all(r[k] for k in ("order_number", "maker", "name", "function", "type", "page")) or r["sheet"] not in sheets:
            faults.append(f"{p}: pin {r['pin']} has an empty field or an unknown sheet")
        table[p][r["pin"]] = r["name"], r["type"]
        info[p] = r
    board = [p for p in table if info[p]["on_board"] == "yes"]
    syms = symbols(kicad / "wl-fast.kicad_sym")
    for p in sorted(set(syms) ^ set(board)):
        faults.append(f"{p}: only in the {'library' if p in syms else 'pin table'}")
    for p in board:
        if p not in syms:
            continue
        pins, signs, prop = syms[p]
        want = table[p]
        for style in sorted({s for _, s, *_ in pins} - {"0"}):
            mine = [q for q in pins if q[1] in (style, "0")]
            if style != "1":    # a second drawing of the same gate leaves out the supply unit
                mine += [q for q in pins if q[0] not in {m[0] for m in mine}]
            for n, c in Counter(q[2] for q in mine).items():
                if c > 1:
                    faults.append(f"{p}: symbol has pin {n} {c} times")
            if {q[2] for q in mine} != set(want):
                faults.append(f"{p}: symbol pins {sorted({q[2] for q in mine} ^ set(want))} don't match the pin table")
            for unit, _, n, name, kind, *_ in mine:
                if n in want and (name, kind) != want[n]:
                    faults.append(f"{p}: symbol pin {n} is {name} ({kind}), the pin table says {want[n][0]} ({want[n][1]})")
        units = defaultdict(set)
        for unit, _, n, name, *_ in pins:
            m = re.fullmatch(r"~?\{?(\d)[A-Z]+\}?|(?:IN|OUT)(\d)[+-]?", name)
            units[unit].add((m[1] or m[2]) if m else "")
        if len(units) > 1:
            for unit, ch in units.items():
                if len(ch) > 1:
                    faults.append(f"{p}: unit {unit} mixes channels {sorted(ch)}")
        for unit, _, n, name, kind, x, y in pins:       # a triangle hides its names: the drawn + or - must sit at the right lead
            if re.fullmatch(r"IN\d?[+-]", name) and signs:
                near = min((s for s in signs if s[0] == unit), key=lambda s: abs(s[2] - x) + abs(s[3] - y))
                if near[1] != name[-1]:
                    faults.append(f"{p}: pin {n} {name} is drawn at '{near[1]}'")
        i = info[p]
        if (prop.get("Manufacturer"), prop.get("MPN"), prop.get("Supplier")) != (i["maker"], i["order_number"], "DigiKey"):
            faults.append(f"{p}: maker, order number or supplier field differs from the pin table")
        if not prop.get("Supplier PN", "").endswith("-ND") or not prop.get("Datasheet", "").startswith("https://"):
            faults.append(f"{p}: DigiKey number or sheet address missing")
        try:
            pads = footprint(kicad, prop["Footprint"])
        except FileNotFoundError:
            faults.append(f"{p}: footprint {prop['Footprint']} not found")
            continue
        nums = Counter(q[0] for q in pads if q[0])
        dup = [n for n, c in nums.items() if c > 1]
        if dup:
            faults.append(f"{p}: footprint has pads {dup} more than once")
        if set(nums) != set(want):
            faults.append(f"{p}: footprint has {len(nums)} numbered pads, the pin table {len(want)} pins; {sorted(set(nums) ^ set(want))}")
        if any(not q[0] and any(lay.endswith(".Cu") for lay in q[7]) for q in pads):
            faults.append(f"{p}: footprint has copper without a number")
        faults += [f"{p}: {f}" for f in land_faults(p, pads)]
        if p in SIDE:
            last = max(pads, key=lambda q: int(q[0] or 0))
            edges = side(kicad, prop["Footprint"])
            if last[2] <= 0 or abs(last[3]) > .01 or any(w is not None and abs(w - y) > SHIFT for w, y in zip(SIDE[p], edges)):
                faults.append(f"{p}: the body lies on the wrong side of the pins (edges {edges}, the sheet {SIDE[p]})")
    return faults, len(board), sum(len(table[p]) for p in board)


def plant():
    """(what, file, change) and the words the check must answer with."""
    def sub(a, b, count=1):
        return lambda t: re.sub(a, b, t, count=count, flags=re.S)

    def in_symbol(part, a, b):
        def f(t):
            s = t.index(f'(symbol "{part}"')
            e = t.find("\n\t(symbol ", s)
            e = len(t) if e < 0 else e
            return t[:s] + re.sub(a, b, t[s:e], count=1, flags=re.S) + t[e:]
        return f

    def swap(part, a, b):
        def f(t):
            s = t.index(f'(symbol "{part}"')
            e = t.find("\n\t(symbol ", s)
            body = t[s:e].replace(f'(number "{a}"', "@@").replace(f'(number "{b}"', f'(number "{a}"').replace("@@", f'(number "{b}"')
            return t[:s] + body + t[e:]
        return f
    lib, tab, pre = "wl-fast.kicad_sym", "pin-table.csv", "wl-fast.pretty/"
    return [
        ("two symbol pins swapped (BSS138 source and drain)", lib, swap("BSS138", 2, 3), "BSS138: symbol pin"),
        ("two microcontroller pins swapped (12 and 13)", lib, swap("STM32G081RBT6", 12, 13), "STM32G081RBT6: symbol pin"),
        ("one wrong pin name (LTC4414 GATE)", lib, in_symbol("LTC4414", r'\(name "GATE"', '(name "SENSE"'), "LTC4414: symbol pin 8"),
        ("one wrong pin type (SN74HCT08 output as input)", lib, in_symbol("SN74HCT08", r"\(pin output", "(pin input"), "SN74HCT08: symbol pin"),
        ("a pin number used twice (TC4427A)", lib, in_symbol("TC4427A", r'\(number "7"', '(number "5"'), "TC4427A: symbol has pin 5 2 times"),
        ("op-amp inputs drawn the wrong way (TLV9001)", lib, in_symbol("TLV9001", r'\(text "\+"', '(text "-"'), "TLV9001: pin 3 IN+ is drawn at '-'"),
        ("a wrong order number (MMBT3904)", lib, in_symbol("MMBT3904", r'"MPN" "[^"]*"', '"MPN" "MMBT3906LT1G"'), "MMBT3904: maker, order number"),
        ("a footprint for another package (INA180A2)", lib, in_symbol("INA180A2", "SOT-23-5", "SOT-23-6"), "INA180A2: footprint has 6"),
        ("the wide body for the narrow one (FM25CL64B)", lib, in_symbol("FM25CL64B", "SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-8_5.3x5.3mm_P1.27mm"),
         "FM25CL64B: pad 1 covers"),
        ("two pads swapped (TPS7A4533)", pre + "SOT-223-6_TI-DCQ_Pad0.65mm.kicad_mod", lambda t: t.replace('pad "4"', "@").replace('pad "3"', 'pad "4"')
         .replace("@", 'pad "3"'), "TPS7A4533: pad"),
        ("the fuse holder's holes as printed, without tolerance", pre + "Fuseholder_Keystone_3557-2_Drill1.7mm.kicad_mod", sub(r"\(drill 1\.7\)", "(drill 1.6)", 0),
         "3557-2: holes"),
        ("a pad left out (WSR)", pre + "R_4527_WSR.kicad_mod", sub('pad "2"', 'pad ""'), "WSR5R1000FEA: footprint has 1"),
        ("holes too small (TO-247)", pre + "TO-247-3_Vertical_Drill1.8mm.kicad_mod", sub(r"\(drill 1\.8\)", "(drill 1.5)", 0), "IXTH75N10L2: holes"),
        ("the slow design's fiber holes (HFBR)", pre + "Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm.kicad_mod", sub(r"\(drill 1\.15\)", "(drill 1.02)", 0),
         "HFBR-1414TZ: holes"),
        ("two FPGA pins swapped (1 and 2)", lib, swap("LCMXO2-1200HC", 1, 2), "LCMXO2-1200HC: symbol pin"),
        ("a Zener drawn the wrong way round (MMSZ5242B)", lib, swap("MMSZ5242B", 1, 2), "MMSZ5242B: symbol pin"),
        ("a capacitor's plus and minus swapped (2200 uF)", lib, swap("C_2200u_35V", 1, 2), "C_2200u_35V: symbol pin"),
        ("a plug turned round (encoder)", pre + "Encoder_5W_Keyed_Drill0.8mm.kicad_mod", lambda t: re.sub(r'pad "(\d)"', lambda m: f'pad "{6 - int(m[1])}"', t),
         "B5B-PH-K-S: the body lies"),
        ("the temperature sensor's two rows swapped (PHD)", pre + "JST_PHD_B8B-PHDSS_2x04_Drill0.8mm.kicad_mod",
         lambda t: re.sub(r'pad "(\d)"', lambda m: f'pad "{int(m[1]) + 1 if int(m[1]) % 2 else int(m[1]) - 1}"', t), "B8B-PHDSS: pin"),
        ("a pin wrong in the table (TPS7A4901)", tab, sub(r"(TPS7A4901DGNR[^\n]*,)1,OUT,", r"\g<1>1,FB,"), "TPS7A4901: symbol pin 1"),
        ("a mirrored footprint (SQM120P04)", pre + "TO-263-2_Vishay_73397.kicad_mod", lambda t: t.replace('pad "1"', "@").replace('pad "3"', 'pad "1"')
         .replace("@", 'pad "3"'), "SQM120P04-04L: pad"),
    ]


def main():
    faults, parts, pins = check(KICAD)
    print(*faults, sep="\n")
    print(f"{parts} parts, {pins} pins: {'as in the pin table' if not faults else f'{len(faults)} faults'}")
    if "--plant" in sys.argv and not faults:
        missed = 0
        for what, name, change, words in plant():
            with tempfile.TemporaryDirectory() as d:
                k = Path(d) / "kicad"
                shutil.copytree(KICAD, k)
                old = (k / name).read_text()
                new = change(old)
                assert new != old, f"nothing planted: {what}"
                (k / name).write_text(new)
                got = [f for f in check(k)[0] if words in f]
            missed += not got
            print(f"{'found ' if got else 'MISSED'}  {what}: {got[0] if got else '-'}")
        print(f"{len(plant()) - missed} of {len(plant())} planted faults found")
        return missed > 0
    return bool(faults)


if __name__ == "__main__":
    sys.exit(main())
