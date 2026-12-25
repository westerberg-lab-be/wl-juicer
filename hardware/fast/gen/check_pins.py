"""Compare the signals between the sheets (signals.csv) with the pins of the parts
(kicad/pin-table.csv): does every chip pin that a signal names exist, with a fitting type,
and are there enough pins of each kind?

The pin table doesn't say which pin of the microcontroller is a converter input, a serial
line or a timer input. Those are in PORTS below, from the maker's sheet, read once
(DS12231 Rev 5: Table 12, pages 43-49, and Tables 13-17, pages 50-53); the second reading
comes with the pin plan. The last part looks for one assignment in which all signals fit at
the same time. It shows that one exists. It is not the pin plan.
`--selftest` plants one fault of each kind.
"""
import copy, csv, itertools, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
MCU, FPGA, AND, BUF = "STM32G081RBT6", "LCMXO2-1200HC", "SN74HCT08", "SN74LVC541A"

# pins that a signal ends at, besides the two big chips: signals, part, pin names, type
ENDS = [
    ("LEG_A1 LEG_A2 LEG_B1 LEG_B2", "TC4427A", r"IN[AB]", "input"),
    ("RUN_A RUN_B PERM_MOTOR PERM_READY LIGHT I_START", AND, r"\d[AB]", "input"),
    ("DRIVE_A DRIVE_B LIGHT_OUT START_5V", AND, r"\dY", "output"),
    ("IMOT", "INA180A2", "OUT", "output"),
    ("ISENSE_A_MCU ISENSE_B_MCU", "TLV9001", "OUT", "output"),
    ("TONE", "TLV9001", r"IN\+", "input"),
    ("ENC_A ENC_B ENC_Z", BUF, r"Y\d", "tri_state"),
    ("REQ FOURTH", "HFBR-2412TZ", "DATA", "open_collector"),
    ("LIGHT_OUT STATUS_TX", "HFBR-1414TZ", "ANODE", "passive"),
    ("TEMP", "NTCALUG01T103FA", ".*", "passive"),
    ("FPGA_RESTART", FPGA, r".*PROGRAMN", "bidirectional"),
]
# what is needed of a kind that comes several to a case: pins, part, cases, signals
COUNTS = [
    (r"\dY", AND, 1, "DRIVE_A DRIVE_B LIGHT_OUT START_5V"),
    (r"Y\d", BUF, 1, "ENC_A ENC_B ENC_Z"),
    (r"IN[AB]", "TC4427A", 2, "LEG_A1 LEG_A2 LEG_B1 LEG_B2"),
]
ANALOG = "VPACK_A VPACK_B VBUS_SENSE VMOT_SENSE IMOT ISENSE_A_MCU ISENSE_B_MCU TEMP V9_SENSE V5_SENSE V3F_SENSE".split()
DRIVEN = ["PERM_MOTOR", "PERM_READY", "MEM_CS"]  # not at PC13-15, which can't source

PORTS = {
    "adc": "PA0 PA1 PA2 PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 PB11 PB12 PC4 PC5",
    "dac": "PA4 PA5", "clock": "PF0", "SWDIO": "PA13", "SWCLK": "PA14", "reset": "PF2",
    "weak": "PC13 PC14 PC15",
    # timers with encoder mode: channels 1 and 2, external trigger
    "TIM1 1": "PA8 PC8", "TIM1 2": "PA9 PB3 PC9", "TIM1 E": "PA12",
    "TIM2 1": "PA0 PA5 PA15 PC4", "TIM2 2": "PA1 PB3 PC5", "TIM2 E": "PA0 PA5 PA15 PC4",
    "TIM3 1": "PA6 PB4 PC6", "TIM3 2": "PA7 PB5 PC7", "TIM3 E": "PD2",
    "TIM15 1": "PA2 PB14 PC1", "TIM15 2": "PA3 PB15 PC2",
    "LPTIM1 1": "PB5 PC0 PC12", "LPTIM2 1": "PB1 PC0",
    "USART1 TX": "PA9 PB6 PC4", "USART1 RX": "PA10 PB7 PC5", "USART2 TX": "PA2 PD5", "USART2 RX": "PA3 PA15 PD6",
    "USART3 TX": "PA5 PB2 PB8 PB10 PC4 PC10 PD8", "USART3 RX": "PB0 PB9 PB11 PC5 PC11 PD9",
    "USART4 TX": "PA0 PC10", "USART4 RX": "PA1 PC11", "LPUART1 TX": "PA2 PB11 PC1", "LPUART1 RX": "PA3 PB10 PC0",
    "SPI1 SCK": "PA1 PA5 PB3 PD8", "SPI1 MISO": "PA6 PA11 PB4 PD5", "SPI1 MOSI": "PA2 PA7 PA12 PB5 PD6",
    "SPI2 SCK": "PA0 PB8 PB10 PB13 PD1", "SPI2 MISO": "PA3 PA9 PB2 PB6 PB14 PC2 PD3", "SPI2 MOSI": "PA4 PA10 PB7 PB11 PB15 PC3 PD4",
}
PORTS = {k: set(v.split()) for k, v in PORTS.items()}
CODER = ["TIM1", "TIM2", "TIM3"]
UARTS = ["USART1", "USART2", "USART3", "USART4", "LPUART1"]
# FPGA ports left free: programming plug, start-up and flash pins
FPGA_KEPT = re.compile(r"TMS|TCK|TDI|TDO|JTAGENB|PROGRAMN|INITN|DONE|CSSPIN|MCLK|SPISO|SISPI|/SN$")


def names(rows, sheet):
    """Signals that begin or end at this sheet."""
    return [n for r in rows if sheet in [r["from_sheet"], *re.split(r",\s*", r["to_sheet"])] for n in r["signal"].split(", ")]


def port(name):
    return re.match(r"P[A-F]\d+", name)[0]


def match(want):
    """Every signal its own pin, or None. want: {signal: set of ports}"""
    held = {}

    def seat(s, seen):
        for p in sorted(want[s]):
            if p not in seen:
                seen.add(p)
                if p not in held or seat(held[p], seen):
                    held[p] = s
                    return True
        return False

    return {s: p for p, s in held.items()} if all(seat(s, set()) for s in sorted(want, key=lambda s: len(want[s]))) else None


def assign(signals, free, steps=False):
    """One assignment in which every signal of the microcontroller has a pin of its kind, or None.
    steps: also LEG_A1 and LEG_B1 at a timer in encoder mode (plan, task 2)."""
    ordinary = free - PORTS["dac"] - PORTS["reset"] - PORTS["SWDIO"] - PORTS["SWCLK"] - PORTS["clock"]
    fixed = {s: ordinary - (PORTS["weak"] if s in DRIVEN else set()) for s in [*signals, "MEM_CS"]}
    for s in ANALOG:
        if s in fixed:
            fixed[s] = (PORTS["adc"] - PORTS["dac"]) & free        # PA4, PA5: at most 0.3 V without supply
    fixed.update({"TONE": PORTS["dac"] & free, "CLOCK": PORTS["clock"] & free,
                  "SWDIO": PORTS["SWDIO"] & free, "SWCLK": PORTS["SWCLK"] & free})
    counters = CODER + ["TIM15", "LPTIM1", "LPTIM2"]
    for enc, run, req, leg in itertools.product(CODER, CODER + ["TIM15"], counters, CODER if steps else [None]):
        if len({enc, run, req, leg}) < 4:
            continue
        for uarts in itertools.permutations(UARTS, 3):
            for spi in ("SPI1", "SPI2"):
                want = dict(fixed)
                want.update({"ENC_A": PORTS[enc + " 1"], "ENC_B": PORTS[enc + " 2"], "RUN_A": PORTS[run + " 1"], "RUN_B": PORTS[run + " 2"],
                             "REQ": set().union(*(PORTS.get(f"{req} {k}", set()) for k in "12E")),
                             "STATUS_TX": PORTS[uarts[0] + " TX"], "FOURTH": PORTS[uarts[1] + " RX"], "NUMBER": PORTS[uarts[2] + " TX"],
                             "MEM_SCK": PORTS[spi + " SCK"], "MEM_MISO": PORTS[spi + " MISO"], "MEM_MOSI": PORTS[spi + " MOSI"]})
                if steps:
                    want.update({"LEG_A1": PORTS[leg + " 1"], "LEG_B1": PORTS[leg + " 2"]})
                got = match({s: (p & free) - (PORTS["dac"] if s != "TONE" else set()) for s, p in want.items()})
                if got:
                    return got
    return None


def check(rows, pins):
    out, said = [], []
    listed = {n for r in rows for n in r["signal"].split(", ")}
    by_part = {}
    for p in pins:
        by_part.setdefault(p["part"], []).append(p)
    for signals, part, pattern, kind in ENDS:
        hits = [p for p in by_part.get(part, []) if re.fullmatch(pattern, p["name"])]
        for s in signals.split():
            if s not in listed:
                out.append(f"{s}: isn't in the signal list, but {part} needs it")
        if not hits:
            out.append(f"{signals}: {part} has no pin {pattern}")
        for p in hits:
            if p["type"] != kind:
                out.append(f"{signals}: {part} pin {p['pin']} ({p['name']}) is {p['type']}, not {kind}")
    for pattern, part, cases, signals in COUNTS:
        there = cases * sum(bool(re.fullmatch(pattern, p["name"])) for p in by_part.get(part, []))
        need = len(signals.split())
        said.append(f"{part}: {need} of {there} used")
        if need > there:
            out.append(f"{part}: {need} needed, {there} there")
    # one gate can't be on the sheet that is used twice, nor in two cases
    for r in rows:
        for s in r["signal"].split(", "):
            if s in "DRIVE_A DRIVE_B LIGHT_OUT START_5V".split() and r["from_sheet"] != "4":
                out.append(f"{s}: its gate is in the one case on sheet 4, not on sheet {r['from_sheet']}")
            if s in "RUN_A RUN_B PERM_MOTOR PERM_READY LIGHT I_START".split() and "4" not in re.split(r",\s*", r["to_sheet"]):
                out.append(f"{s}: doesn't reach its gate on sheet 4")

    ports = [p for p in by_part.get(FPGA, []) if p["name"].startswith("P")]
    usable = [p for p in ports if not FPGA_KEPT.search(p["name"]) and p["type"] == "bidirectional"]
    clocks = [p for p in usable if "PCLKT" in p["name"]]
    need = [s for s in names(rows, "5") if s != "FPGA_RESTART"]
    said.append(f"FPGA: {len(need)} signals and the clock, {len(usable)} free ports, {len(clocks)} of them clock inputs")
    if len(need) + 1 > len(usable) or not clocks:
        out.append("FPGA: not enough ports")

    free = {port(p["name"]) for p in by_part.get(MCU, []) if re.match(r"P[A-F]\d", p["name"]) and p["type"] == "bidirectional"}
    signals = names(rows, "6")
    for kind, pattern in (("adc", r"_f?a\b"), ("dac", r"TT_a")):       # the two readings of the same pin must agree
        for p in by_part.get(MCU, []):
            if re.match(r"P[A-F]\d", p["name"]) and port(p["name"]) in PORTS[kind] and not re.search(pattern, p["function"]):
                out.append(f"{MCU}: {p['name']} isn't analog in the pin table")
    for name in sorted(set().union(*PORTS.values()) - free):
        out.append(f"{MCU}: no pin {name} in the table")
    analog = [s for s in signals if s in ANALOG]
    for r in rows:
        for s in r["signal"].split(", "):
            if "analog input" in r["to"] and s not in ANALOG:
                out.append(f"{s}: analog, but not in this script's list")
    said.append(f"Microcontroller: {len(analog)} analog inputs, {len((PORTS['adc'] - PORTS['dac']) & free)} pins for them; "
                f"{len(signals)} signals + 7 of its own, {len(free) - 1} ports without the reset pin")
    got = assign(signals, free)
    if got:
        said.append("  one assignment with timers, serial lines and memory at the same time exists")
    else:
        out.append(f"{MCU}: no assignment in which every signal has a pin of its kind")
    if not out:
        more = assign(signals, free, steps=True)
        said.append("  with LEG_A1 and LEG_B1 at a third timer in encoder mode (plan, task 2): " + ("one exists too" if more else "none"))
    return out, said


def plants(rows, pins):
    def pin(part, which, **new):
        bad = copy.deepcopy(pins)
        hits = [p for p in bad if p["part"] == part and re.fullmatch(which, p["name"])]
        assert hits
        for p in hits:
            p.update(new)
        return rows, bad

    def row(which, **new):
        bad = copy.deepcopy(rows)
        next(r for r in bad if which in r["signal"].split(", ")).update(new)
        return bad, pins

    extra = dict(rows[0], signal=", ".join(f"X{n}" for n in range(18)), to="microcontroller", to_sheet="6")
    many = dict(rows[0], signal=", ".join(f"Y{n}" for n in range(60)), to="FPGA", to_sheet="5")
    return [
        ("PROGRAMN isn't in the table", *pin(FPGA, r".*PROGRAMN", name="PT15D"), "has no pin"),
        ("a gate's output is an input", *pin(AND, "4Y", type="input"), "not output"),
        ("a gate less", *pin(AND, "4Y", name="NC"), "4 needed, 3 there"),
        ("the start gate on the sheet that is used twice", *row("START_5V", from_sheet="3"), "not on sheet 3"),
        ("the start signal goes past its gate", *row("I_START", to_sheet="3"), "doesn't reach its gate"),
        ("a signal is missing", *row("START_5V", signal="OTHER"), "isn't in the signal list"),
        ("a new analog input nobody counted", *row("FLOAT", to="analog input"), "analog, but not"),
        ("PA4 and PA5 aren't in the table: no analog output", *pin(MCU, "PA[45]", name="NC"), "no assignment"),
        ("18 signals more at the microcontroller than it has pins", rows + [extra], pins, "no assignment"),
        ("60 signals more at the FPGA", rows + [many], pins, "not enough ports"),
        ("a converter pin that isn't analog", *pin(MCU, "PB12", function="Port pin, structure FT"), "isn't analog"),
    ]


def main():
    with open(HERE / "signals.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    with open(HERE / "kicad/pin-table.csv", newline="") as f:
        pins = list(csv.DictReader(f))
    out, said = check(rows, pins)
    print(*said, sep="\n")
    print("\n".join(out) or "every pin that a signal names exists, with a fitting type; enough of each kind")
    if "--selftest" in sys.argv:
        todo = plants(rows, pins)
        missed = [what for what, r, p, words in todo if not any(words in f for f in check(r, p)[0])]
        print(*(f"planted fault not found: {m}" for m in missed), sep="\n", end="\n" if missed else "")
        print(f"{len(todo) - len(missed)} of {len(todo)} planted faults found")
        out += missed
    return bool(out)


if __name__ == "__main__":
    sys.exit(main())
