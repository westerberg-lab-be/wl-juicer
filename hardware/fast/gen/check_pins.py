"""Compare the signals between the sheets (signals.csv) with the pins of the parts
(kicad/pin-table.csv), and check the pin plans of the two big chips (pins-microcontroller.csv,
pins-fpga.csv).

1. Does every chip pin that a signal names exist, with a fitting type? Enough of each kind?
2. The plans: every pin of the chip in one row, every signal at one pin, the pin able to do it,
   timers and serial lines of the same unit where they must be, bank voltage, a resistor outside
   for every state that must be safe, and the pins the maker's sheet warns of kept for harmless lines.
3. One chip's 3.3 V at 5 V: the voltage at the other chip's pins, calculated from the resistors in the plans.

The pin table doesn't say which pin of the microcontroller is a converter input, a serial line
or a timer input. Those are in PORTS, from the maker's sheet (DS12231 Rev 5: Table 12, pages
43-49, and Tables 13-17, pages 50-53), read twice, independently, 2026-12-25. The numbers of the
functions (AF) in the plan come from the second reading and aren't checked here.
`--selftest` plants faults of each kind.
"""
import copy, csv, math, pathlib, re, sys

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
ANALOG = "VPACK_A VPACK_B VBUS_SENSE VMOT_SENSE IMOT ISENSE_A_MCU ISENSE_B_MCU TEMP V9_SENSE V5_SENSE V5P_SENSE V3F_SENSE".split()
# lines that leave the board: they may go below ground
OUTSIDE = "VPACK_A VPACK_B TEMP FLOAT BTN_PRIME BTN_PURGE BTN_PURGE_LATCH BTN_CLEAR".split()
# what each signal needs of its pin; the part in brackets is the unit: the same within a group, no other group on it
UNITS = [
    ("encoder mode", {"ENC_A": r"(TIM[23])_CH1", "ENC_B": r"(TIM[23])_CH2"}),   # TIM1 could do it too (RM0444)
    ("encoder mode", {"LEG_A1": r"(TIM[23])_CH1", "LEG_B1": r"(TIM[23])_CH2"}),
    ("capture", {"RUN_A": r"(TIM15)_CH1", "RUN_B": r"(TIM15)_CH2"}),
    ("capture", {"HEARTBEAT": r"(TIM1[4567])_CH1"}),
    ("counter", {"REQ": r"(LPTIM[12])_IN1"}),
    ("counter", {"ACCEPTED": r"(LPTIM[12])_IN1"}),
    ("serial", {"NUMBER": r"(\w*USART\d|LPUART1)_TX", "FRAME": r"(\w*USART\d|LPUART1)_RX"}),
    ("serial", {"STATUS_TX": r"(\w*USART\d|LPUART1)_TX"}),
    ("serial", {"FOURTH": r"(\w*USART\d|LPUART1)_RX"}),
    ("memory", {"MEM_SCK": r"(SPI\d)_SCK", "MEM_MISO": r"(SPI\d)_MISO", "MEM_MOSI": r"(SPI\d)_MOSI"}),
    ("tone", {"TONE": r"(DAC)_OUT\d"}),
    ("clock", {"CLOCK": r"(OSC)_IN"}),
    ("programming", {"SWDIO": r"(SW)DIO", "SWCLK": r"(SW)CLK"}),
]
EDGES = ["ENC_Z", "LIGHT", "READY"]        # an interrupt line each, so that no edge is lost
COPIES = ["RUN_A", "RUN_B"]                # their interrupt lines start the copy of the step count (5.1)
PERMISSIONS = ["PERM_MOTOR", "PERM_READY"]
YESES = ["RUN_A", "RUN_B", "LIGHT"]       # the FPGA's yeses that the microcontroller also reads
OWN = ["MEM_CS", "MEM_SCK", "MEM_MISO", "MEM_MOSI", "CLOCK", "SWDIO", "SWCLK"]
# words the plan must have for the parts around the pin: the safe state while the chip doesn't drive it
MUST = {
    MCU: {"PERM_MOTOR PERM_READY": "10 kohm to ground at this pin", "STATUS_TX": "10 kohm to ground", "MEM_CS": "10 kohm pull-up", "FPGA_RESTART": "gate of a BSS138, 10 kohm to ground", "NRST": "10 kohm pull-up",
          "REQ": "680 pF", "ACCEPTED": "15 nF", "LEG_A1 LEG_B1 HEARTBEAT READY FRAME ACCEPTED": "1 kohm in series", "RUN_A RUN_B LIGHT": "kohm in series of its own", "NUMBER": "divider at the FPGA",
          "BTN_CLEAR FLOAT": "pull-up to 3.3 V of this chip", "BTN_PRIME BTN_PURGE BTN_PURGE_LATCH REQ FOURTH": "pull-up to the FPGA's 3.3 V", "SWCLK": "10 kohm to ground"},
    FPGA: {"RUN_A RUN_B I_START LIGHT": "10 kohm to ground", "FPGA_RESTART": "4.7 kohm pull-up to the FPGA's 3.3 V; drain", "PERM_MOTOR PERM_READY NUMBER": "clamp on", "PERM_MOTOR PERM_READY": "BAT54 to the FPGA's 3.3 V", "PERM_MOTOR NUMBER PERM_READY": "PULLMODE=NONE",
           "LEG_A1 LEG_B1": "1 kohm in series of its own", "LEG_A1 LEG_A2 LEG_B1 LEG_B2": "10 kohm in series",
           "RUN_A RUN_B I_START LIGHT HEARTBEAT ACCEPTED FRAME READY": "1 kohm in series",
           "BTN_PRIME BTN_PURGE BTN_PURGE_LATCH REQ FOURTH": "pull-up to the FPGA's 3.3 V"},
}

# One 3.3 V regulator passes 5 V on: what then reaches the other chip (specification, 7.2)
HIGH, RAIL = 5.3, (3.1, 3.5)               # V: the most that passes as good 5 V; the window of a good 3.3 V (5.1)
SOUND, COLD = 3.4, 0                       # V: the most a sound 3.3 V regulator gives [TPS7A45 sheet]; C: the cold end, where a diode drops most
FPGA_MAX, FPGA_HIGH = 3.75, 2.0            # V: absolute maximum at a pin; high from here (LVCMOS33) [XO2 sheet]
MCU_HIGH = 0.7 * RAIL[1]                   # V: surely high for the microcontroller, at its highest supply [Table 51]
LEAK_MCU = {False: 1e-6, True: 4.5e-6}      # A into a pin; the second for the kind FT_d [Table 51], the first more than the 150 nA of the others
SMALL = {"V5P_SENSE": 5.25}                # V: the only analog input allowed where a pin bears 0.3 V without supply, and the most ahead of its divider
MCU_ABOVE = 4.0                            # V above its supply at an FT pin, internal pulls off [Table 18]
DROP, LEAK, PART = 0.05, 10e-6, 0.01       # V lost in an output at 1 mA [C, 0.4 V at 8 mA]; A into a pin with its clamp on; resistors
SCHOTTKY, CLAMPED = 0.24, 1e-4             # V across a BAT54 at 0.1 mA, the most at 25 C [its sheet]
DECADE, COLDER = 0.07, 1.77e-3             # V less for a tenth of the current; V more for each K colder [its curves, a typical part]
# A back through a BAT54 at 60 C. Its sheet gives the curves of a typical part (figure 3, read by eye at 3.3 V: 0.05 uA
# at 25 C, 5 uA at 85 C, so about 0.8 uA at 60 C) and a maximum only at 25 C, ten times the typical value. Ten times and a little [C].
BACK = 9e-6
LOW = 0.8                                  # V: low for an SN74HCT08 and for the FPGA
TO_GROUND = 1 / (1 / 10 + 1 / 11)          # kohm on a permission line: 10 at the microcontroller, 1 + 10 at the gate
SWITCH = "3.3 and 10 kohm to ground at the supply switch's transistor"   # one more way to ground, on PERM_MOTOR only

PORTS = {
    "adc": "PA0 PA1 PA2 PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 PB11 PB12 PC4 PC5",
    "dac": "PA4 PA5", "clock": "PF0", "SWDIO": "PA13", "SWCLK": "PA14", "reset": "PF2",
    # what the sheet warns of (Tables 12, 19, 20, 50; 3.5 boot modes)
    "weak": "PC13 PC14 PC15",                      # 3 mA for all three, no source
    "no current below ground": "PA6 PB0 PB3 PC0",
    "pull-down after reset": "PA8 PB15 PD0 PD2",   # until the firmware switches it off; 2 mA
    "leaky": "PA9 PA10 PD1 PD3",                         # kind FT_d, Table 12
    "boot loader": "PA2 PA3 PA4 PA5 PA6 PA7 PA9 PA10 PB6 PB7 PB10 PB11 PB12 PB13 PB14 PB15 PC10 PC11",  # runs in a blank chip
    # timers with encoder mode: channels 1 and 2, external trigger (TIM1 has it too: RM0444, 21.3.22)
    "TIM1 1": "PA8 PC8", "TIM1 2": "PA9 PB3 PC9", "TIM1 E": "PA12",
    "TIM2 1": "PA0 PA5 PA15 PC4", "TIM2 2": "PA1 PB3 PC5", "TIM2 E": "PA0 PA5 PA15 PC4",
    "TIM3 1": "PA6 PB4 PC6", "TIM3 2": "PA7 PB5 PC7", "TIM3 E": "PD2",
    "TIM15 1": "PA2 PB14 PC1", "TIM15 2": "PA3 PB15 PC2",
    "TIM14 1": "PA4 PA7 PB1 PC12 PF0", "TIM16 1": "PA6 PB8 PD0", "TIM17 1": "PA7 PB9 PD1",
    "LPTIM1 1": "PB5 PC0 PC12", "LPTIM2 1": "PB1 PC0",
    "USART1 TX": "PA9 PB6 PC4", "USART1 RX": "PA10 PB7 PC5", "USART2 TX": "PA2 PD5", "USART2 RX": "PA3 PA15 PD6",
    "USART3 TX": "PA5 PB2 PB8 PB10 PC4 PC10 PD8", "USART3 RX": "PB0 PB9 PB11 PC5 PC11 PD9",
    "USART4 TX": "PA0 PC10", "USART4 RX": "PA1 PC11", "LPUART1 TX": "PA2 PB11 PC1", "LPUART1 RX": "PA3 PB10 PC0",
    "SPI1 SCK": "PA1 PA5 PB3 PD8", "SPI1 MISO": "PA6 PA11 PB4 PD5", "SPI1 MOSI": "PA2 PA7 PA12 PB5 PD6",
    "SPI2 SCK": "PA0 PB8 PB10 PB13 PD1", "SPI2 MISO": "PA3 PA9 PB2 PB6 PB14 PC2 PD3", "SPI2 MOSI": "PA4 PA10 PB7 PB11 PB15 PC3 PD4",
}
PORTS = {k: set(v.split()) for k, v in PORTS.items()}
# FPGA ports left free: programming plug, start-up and flash pins
FPGA_KEPT = re.compile(r"TMS|TCK|TDI|TDO|JTAGENB|PROGRAMN|INITN|DONE|CSSPIN|MCLK|SPISO|SISPI|SDA|SCL|/SN$")


def names(rows, sheet):
    """Signals that begin or end at this sheet."""
    return [n for r in rows if sheet in [r["from_sheet"], *re.split(r",\s*", r["to_sheet"])] for n in r["signal"].split(", ")]


def port(name):
    return re.match(r"P[A-F]\d+", name)[0]


def able(name, function):
    """Can this port do it? function: as in the plan, for example "TIM2_CH1 (AF2)"."""
    word = function.split(" ")[0]
    if word in ("GPIO", "EXTI"):
        return True
    kind = {"ADC": "adc", "OSC_IN": "clock", "SWDIO": "SWDIO", "SWCLK": "SWCLK", "reset": "reset"}.get(word)
    if word.startswith("DAC_OUT"):
        return name == {"1": "PA4", "2": "PA5"}.get(word[-1])
    kind = kind or re.sub(r"_(CH|IN)?", " ", word, count=1)
    return name in PORTS.get(kind, set())


def plan(rows, pins, part, table):
    """The plan of one chip against the signal list, the pin table and the rules."""
    out, sheet = [], {MCU: "6", FPGA: "5"}[part]
    real = {p["pin"]: p for p in pins if p["part"] == part}
    if sorted(r["pin"] for r in table) != sorted(real):
        out.append(f"{part}: not every pin has one row")
    at, comes = {}, {s: r for r in rows for s in r["signal"].split(", ")}
    for r in table:
        if r["pin"] in real and r["name"] != real[r["pin"]]["name"]:
            out.append(f"{part} pin {r['pin']}: called {r['name']}, {real[r['pin']]['name']} in the pin table")
        if any(not (v or "").strip() for v in r.values()):
            out.append(f"{part} pin {r['pin']}: an empty cell")
        if (r["signal"] != "-") == (r["direction"] in ("spare", "supply", "kept", "open")):
            out.append(f"{part} pin {r['pin']}: signal and direction don't fit")
        if r["signal"] != "-":
            if r["signal"] in at:
                out.append(f"{r['signal']}: at two pins of {part}")
            at[r["signal"]] = r
    want = set(names(rows, sheet)) | (set(OWN) | {"NRST"} if part == MCU else {"CLOCK"})
    out += [f"{s}: no pin at {part}" for s in sorted(want - set(at))] + [f"{s}: at {part}, but not in the signal list" for s in sorted(set(at) - want)]
    for s, r in at.items():
        if s in comes and (comes[s]["from_sheet"] == sheet) != (r["direction"] in ("out", "open drain")):
            out.append(f"{s}: wrong direction at {part}")
    for signals, words in MUST[part].items():
        out += [f"{s}: no {words} at {part}" for s in signals.split() if s in at and words not in at[s]["outside"]]
    return out + (plan_mcu if part == MCU else plan_fpga)(at, comes, real, table)


def behind_divider(series, ground):
    """Volts at an FPGA pin behind a divider: the most with 5 V on the microcontroller, the least high level."""
    most = HIGH * ground * (1 + PART) / (ground * (1 + PART) + series * (1 - PART))
    part = ground * (1 - PART) / (ground * (1 - PART) + series * (1 + PART))
    return most, (RAIL[0] - DROP) * part - LEAK * 1e3 * series * part


def to_ground(outside):
    """kohm from a permission line to ground, by the parts the plan names."""
    return 1 / (1 / TO_GROUND + (1 / 13.3 if SWITCH in outside else 0))


def behind_schottky(series, supply=SOUND, celsius=COLD, ground=TO_GROUND):
    """A permission at the FPGA: the most with 5 V on the microcontroller and the current then, the least high level,
    and the most low level at 60 C, with the microcontroller in reset: only the resistors to ground hold the line."""
    ohms, most = 1e3 * series, supply + SCHOTTKY
    for _ in range(50):                    # the drop follows the current, the current the drop
        most = supply + SCHOTTKY + DECADE * math.log10((HIGH - most) / (ohms * (1 - PART)) / 1e-4) + COLDER * (25 - celsius)
    low = (LEAK + BACK) * (ohms + 1e3 * ground) * (1 + PART)
    return most, (HIGH - most) / (ohms * (1 - PART)), RAIL[0] - DROP - LEAK * ohms * (1 + PART), low


def raised(series, supply, ground):
    """Volts on a line if one chip, at this supply, drives its input high through its resistor and the other one doesn't drive."""
    ground *= 1 + PART
    return supply * ground / (ground + series * (1 - PART))


def beside(at, table, near_ok):
    """Nothing that can pull a permission high may stand at the next pin."""
    out, by = [], {int(r["pin"]): r for r in table}
    for s in PERMISSIONS:
        for n in (int(at[s]["pin"]) - 1, int(at[s]["pin"]) + 1) if s in at else ():
            if n in by and not near_ok(by[n]):
                out.append(f"{s}: {by[n]['signal'] if by[n]['signal'] != '-' else by[n]['name']} at the next pin can raise it")
    return out


def pushed_back(pull, series):
    """Volts on a line that both chips read, if the microcontroller has 5 V and drives its input high."""
    return RAIL[1] + (HIGH - RAIL[1]) * pull * (1 + PART) / (pull * (1 + PART) + series * (1 - PART))


def pulled_low(pull, series, own, leak):
    """Volts at the microcontroller's pin behind its own resistor, if a broken FPGA drives its input low."""
    return RAIL[0] * series * (1 - PART) / (series * (1 - PART) + pull * (1 + PART)) - leak * 1e3 * own * (1 + PART)


def crossing(rows, plans, supply=SOUND):
    """One chip's 3.3 V at 5 V: does any line harm the other chip? Returns findings and figures."""
    out, volts = [], {}
    mcu, fpga = ({r["signal"]: r for r in plans[p] if r["signal"] != "-"} for p in (MCU, FPGA))
    for row in rows:
        for s in row["signal"].split(", "):
            if s not in mcu or s not in fpga:
                continue
            near, far = mcu[s]["outside"], fpga[s]["outside"]
            if row["from_sheet"] == "6" and s != "FPGA_RESTART":         # its transistor can only pull down
                if fpga[s]["bank"] != "2":
                    out.append(f"{s}: from the microcontroller, but not in the FPGA's bottom bank, the only one with clamps")
                if s in PERMISSIONS:
                    m = re.match(r"([\d.]+) kohm in series; BAT54", far)
                    if not m:
                        out.append(f"{s}: no resistor and BAT54 ahead of the FPGA")
                        continue
                    ground = to_ground(near)
                    (most, amps, least, low), up = behind_schottky(float(m[1]), supply, ground=ground), [raised(float(m[1]), v, ground) for v in (RAIL[1], HIGH)]
                    volts[s] = (f"{most:.2f} V at {COLD} C, high level at least {least:.2f} V, low level at most {low:.2f} V, "
                                f"raised by the FPGA to {up[0]:.2f} V, to {up[1]:.2f} V if that chip has {HIGH} V")
                    if least < FPGA_HIGH:
                        out.append(f"{s}: {least:.2f} V isn't high for the FPGA")
                    if low > LOW:
                        out.append(f"{s}: at 60 C {low:.2f} V isn't low for the FPGA")
                    if amps > CLAMPED:
                        out.append(f"{s}: {amps * 1e6:.0f} uA through its BAT54")
                    if up[1] > LOW:
                        out.append(f"{s}: the FPGA alone can raise it to {up[1]:.2f} V")
                    if most > FPGA_MAX:
                        out.append(f"{s}: {most:.2f} V at the FPGA at {COLD} C, {FPGA_MAX} V allowed")
                    continue
                m = re.search(r"([\d.]+) kohm in series and ([\d.]+) kohm to ground", far)
                if not m:
                    out.append(f"{s}: no divider ahead of the FPGA")
                    continue
                most, least = behind_divider(float(m[1]), float(m[2]))
                volts[s] = f"{most:.2f} V, high level at least {least:.2f} V"
                if least < FPGA_HIGH:
                    out.append(f"{s}: {least:.2f} V isn't high for the FPGA")
            elif row["from_sheet"] not in ("5", "6") and not s.startswith("ENC"):   # the encoder has a buffer for each chip
                m = re.search(r"([\d.]+) kohm pull-up to the FPGA's 3\.3 V; ([\d.]+) kohm in series", near)
                if not m:
                    out.append(f"{s}: its pull-up isn't at the FPGA's 3.3 V")
                    continue
                most = pushed_back(float(m[1]), float(m[2]))
                own = re.search(r"3\.3 V; ([\d.]+) kohm in series", far)
                leak = LEAK_MCU[port(mcu[s]["name"]) in PORTS["leaky"]]
                least = pulled_low(float(m[1]), float(own[1]), float(m[2]), leak) if own else 0
                volts[s] = f"{most:.2f} V, with the FPGA pulling low still {least:.2f} V at the microcontroller"
                if least < MCU_HIGH:
                    out.append(f"{s}: a broken FPGA alone can make a press or request, {least:.2f} V")
            else:
                if s in YESES:                                               # the other way round: this chip must not say yes for the FPGA
                    m = re.search(r"10 kohm to ground at the AND gate; ([\d.]+) kohm in series of its own", near)
                    up = [raised(float(m[1]), v, 10) for v in (RAIL[1], HIGH)] if m else [HIGH, HIGH]
                    volts[s] = f"raised by the microcontroller to {up[0]:.2f} V, to {up[1]:.2f} V if that chip has {HIGH} V"
                    if up[1] > LOW:
                        out.append(f"{s}: the microcontroller alone can raise it to {up[1]:.2f} V")
                if HIGH > RAIL[0] + MCU_ABOVE or port(mcu[s]["name"]) in PORTS["dac"]:
                    out.append(f"{s}: too much for the microcontroller")
                continue
            if most > FPGA_MAX:
                out.append(f"{s}: {most:.2f} V at the FPGA with 5 V on the microcontroller, {FPGA_MAX} V allowed")
    return out, volts


def plan_mcu(at, comes, real, table):
    out = []
    used, lines = {}, {}
    for s, r in at.items():
        p = port(r["name"])
        drives = r["direction"] in ("out", "open drain")
        if not able(p, r["function"]):
            out.append(f"{s}: {p} can't be {r['function']}")
        if (s in ANALOG) != (r["function"] == "ADC"):
            out.append(f"{s}: analog at one place, not at the other")
        if s in ANALOG and p in PORTS["dac"]:
            m = re.match(r"divider, ([\d.]+) kohm in series and ([\d.]+) kohm to ground", r["outside"])
            if s not in SMALL or not m or SMALL[s] * float(m[2]) / (float(m[2]) + float(m[1]) * (1 - 2 * PART)) > 0.3:
                out.append(f"{s}: {p} bears only 0.3 V without supply")
        if s in OUTSIDE and p in PORTS["no current below ground"]:
            out.append(f"{s}: comes from outside the board, and {p} bears no current below ground")
        if drives and p in PORTS["pull-down after reset"]:
            out.append(f"{s}: {p} may have a pull-down after reset")
        if drives and p in PORTS["weak"]:
            out.append(f"{s}: {p} can't source")
        shared = s in comes and comes[s]["to_sheet"] != "6"          # somebody else reads this line too
        if (drives and s != "TONE" or shared and not drives) and p in PORTS["boot loader"]:
            out.append(f"{s}: the boot loader of a blank chip may drive {p}")
    for kind, group in UNITS:
        found = {s: re.fullmatch(p, at[s]["function"].split(" ")[0]) for s, p in group.items() if s in at}
        out += [f"{s}: {at[s]['function']} isn't a pin for {kind}" for s, m in found.items() if not m]
        units = {m[1] for m in found.values() if m}
        if len(units) > 1:
            out.append(f"{', '.join(group)}: not the same unit")
        for u in units - {"SW"}:
            if u in used:
                out.append(f"{', '.join(group)}: {u} is taken by {used[u]}")
            used[u] = ", ".join(group)
    out += beside(at, table, lambda r: "pull-up" not in r["outside"] and (r["direction"] == "spare" or r["outside"] == "ground"
                  or r["direction"] == "out" and r["signal"] not in PERMISSIONS))
    for s in EDGES + COPIES:
        if s in at:
            n = re.search(r"\d+", port(at[s]["name"]))[0]
            if s in EDGES and at[s]["function"] != "EXTI" or n in lines:
                out.append(f"{s}: no interrupt line of its own")
            lines[n] = s
    return out


def plan_fpga(at, comes, real, table):
    out = []
    for r in table:
        name = r["name"]
        bank = re.search(r"bank (?:of )?(\d)", real.get(r["pin"], {}).get("function", ""), re.I)
        if r["bank"] != (bank[1] if bank else "-"):
            out.append(f"FPGA pin {r['pin']}: bank {r['bank']}, not as in the pin table")
        if bank and r["bank_supply"] != "3.3 V":
            out.append(f"FPGA pin {r['pin']}: its bank isn't at 3.3 V")
        if name.startswith("P") and FPGA_KEPT.search(name) and r["signal"] not in ("-", "FPGA_RESTART"):
            out.append(f"{r['signal']}: at a pin kept for programming or start-up")
        if r["signal"] != "-" and not name.startswith("P"):
            out.append(f"{r['signal']}: {name} isn't a port")
        if r["direction"] == "out" and not r["blank"].startswith("low"):
            out.append(f"{r['signal']}: not low while the FPGA is blank")
    out += beside(at, table, lambda r: r["direction"] == "spare" or r["outside"] == "ground")
    if "CLOCK" in at and "PCLKT" not in at["CLOCK"]["name"]:
        out.append("CLOCK: not at a clock input of the FPGA")
    if "FPGA_RESTART" in at and "PROGRAMN" not in at["FPGA_RESTART"]["name"]:
        out.append("FPGA_RESTART: not at PROGRAMN")
    return out


def check(rows, pins, plans):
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
    for part in (MCU, FPGA):
        out += plan(rows, pins, part, plans[part])
        spare = [port(r["name"]) if part == MCU else r["pin"] for r in plans[part] if r["direction"] == "spare"]
        said.append(f"Plan of the {'microcontroller' if part == MCU else 'FPGA'}: {len(spare)} pins free" + (": " + " ".join(spare) if part == MCU else ""))
    found, volts = crossing(rows, plans)
    out += found
    said.append("At the FPGA's pins with 5.3 V on the microcontroller (3.75 V allowed): " + "; ".join(f"{s} {v}" for s, v in volts.items() if s not in YESES))
    said.append("The FPGA's yeses, that chip blank or in reset (0.8 V is low): " + "; ".join(f"{s} {volts[s]}" for s in YESES if s in volts))
    edge = [behind_schottky(33, RAIL[1], c)[0] for c in (25, COLD)]
    said.append(f"Second fault, the FPGA's supply at {RAIL[1]} V, the edge of the firmware's window: {edge[0]:.2f} V on a permission at 25 C, {edge[1]:.2f} V at {COLD} C")
    return out, said


def plants(rows, pins, plans):
    def pin(part, which, **new):
        bad = copy.deepcopy(pins)
        hits = [p for p in bad if p["part"] == part and re.fullmatch(which, p["name"])]
        assert hits
        for p in hits:
            p.update(new)
        return rows, bad, plans

    def row(which, **new):
        bad = copy.deepcopy(rows)
        next(r for r in bad if which in r["signal"].split(", ")).update(new)
        return bad, pins, plans

    def at(part, which, **new):
        """Change the row of a signal in the plan."""
        bad = copy.deepcopy(plans)
        next(r for r in bad[part] if r["signal"] == which).update(new)
        return rows, pins, bad

    def swap(part, which, name, function=None):
        """Move a signal to another pin; what was there goes to the signal's old one."""
        bad = copy.deepcopy(plans)
        a = next(r for r in bad[part] if r["signal"] == which)
        b = next(r for r in bad[part] if re.split(r"[-/\[]", r["name"])[0] == name)
        for key in a:
            if key not in ("pin", "name", "bank", "bank_supply"):
                a[key], b[key] = b[key], a[key]
        if function:
            b["function"] = function
        return rows, pins, bad

    def without(part, number):
        return rows, pins, {**plans, part: [r for r in plans[part] if r["pin"] != number]}

    many = dict(rows[0], signal=", ".join(f"Y{n}" for n in range(60)), to="FPGA", to_sheet="5")
    return [
        ("PROGRAMN isn't in the table", *pin(FPGA, r".*PROGRAMN", name="PT15D"), "has no pin"),
        ("a gate's output is an input", *pin(AND, "4Y", type="input"), "not output"),
        ("a gate less", *pin(AND, "4Y", name="NC"), "4 needed, 3 there"),
        ("the start gate on the sheet that is used twice", *row("START_5V", from_sheet="3"), "not on sheet 3"),
        ("the start signal goes past its gate", *row("I_START", to_sheet="3"), "doesn't reach its gate"),
        ("a signal is missing", *row("START_5V", signal="OTHER"), "isn't in the signal list"),
        ("a new analog input nobody counted", *row("FLOAT", to="analog input"), "analog, but not"),
        ("a port isn't in the table", *pin(MCU, "PA5", name="NC"), "no pin PA5"),
        ("60 signals more at the FPGA", rows + [many], pins, plans, "not enough ports"),
        ("a converter pin that isn't analog", *pin(MCU, "PB12", function="Port pin, structure FT"), "isn't analog"),
        ("a signal without a pin", *at(MCU, "LEG_B1", signal="-", direction="spare"), "LEG_B1: no pin"),
        ("a signal at two pins", *at(FPGA, "RUN_B", signal="RUN_A"), "at two pins"),
        ("a pin left out of the plan", *without(MCU, "36"), "not every pin has one row"),
        ("a pin with a wrong name", *at(MCU, "FLOAT", name="PA11"), "in the pin table"),
        ("a signal nobody knows", *at(MCU, "FLOAT", signal="AIR"), "not in the signal list"),
        ("a permission as an input", *at(MCU, "PERM_READY", direction="in"), "wrong direction"),
        ("the encoder at a pin without that timer", *swap(MCU, "ENC_A", "PC10"), "can't be TIM2_CH1"),
        ("the encoder at TIM1, which the plan doesn't use", *swap(MCU, "ENC_A", "PA8", "TIM1_CH1"), "isn't a pin for encoder mode"),
        ("the encoder at two timers", *swap(MCU, "ENC_A", "PB4", "TIM3_CH1"), "not the same unit"),
        ("the encoder at the timer of the step count", *swap(MCU, "ENC_A", "PB4", "TIM3_CH1"), "is taken by"),
        ("the FPGA's frame at an ordinary pin", *swap(MCU, "FRAME", "PB8", "GPIO"), "isn't a pin for serial"),
        ("an analog input at PA4", *swap(MCU, "V9_SENSE", "PA4"), "only 0.3 V"),
        ("the ports' 5 V at PA4 behind a divider like that of the other 5 V", *at(MCU, "V5P_SENSE", outside="divider, 10 kohm in series and 10 kohm to ground, 100 nF"), "only 0.3 V"),
        ("the ports' 5 V at PA4 without its divider", *at(MCU, "V5P_SENSE", outside="1 kohm in series"), "only 0.3 V"),
        ("1 kohm from the request to the FPGA: broken, it alone makes a request", *at(FPGA, "REQ", outside="1 kohm pull-up to the FPGA's 3.3 V; 1 kohm in series"), "a broken FPGA alone"),
        ("2.2 kohm from a button to the FPGA", *at(FPGA, "BTN_PRIME", outside="1 kohm pull-up to the FPGA's 3.3 V; 2.2 kohm in series"), "a broken FPGA alone"),
        ("33 kohm from BTN_PRIME to the microcontroller, whose pin may leak 4.5 uA", *at(MCU, "BTN_PRIME", outside="2 kohm pull-up to the FPGA's 3.3 V; 33 kohm in series"), "a broken FPGA alone"),
        ("a pack reading at PB0", *swap(MCU, "VPACK_A", "PB0"), "no current below ground"),
        ("a permission at PD0", *swap(MCU, "PERM_MOTOR", "PD0"), "pull-down after reset"),
        ("a permission at PC13", *swap(MCU, "PERM_MOTOR", "PC13"), "can't source"),
        ("a permission at a pin of the boot loader", *swap(MCU, "PERM_MOTOR", "PB6"), "boot loader"),
        ("a line the FPGA reads too at a pin of the boot loader", *swap(MCU, "BTN_PRIME", "PB6"), "boot loader"),
        ("two edges at one interrupt line", *swap(MCU, "ENC_Z", "PB12"), "no interrupt line of its own"),
        ("the requests without a filter", *at(MCU, "REQ", outside="1 kohm pull-up to 3.3 V; 1 kohm in series"), "no 680 pF"),
        ("the number line in a bank without clamps", *swap(FPGA, "NUMBER", "PL2C"), "bottom bank"),
        ("the number line without its divider", *at(FPGA, "NUMBER", outside="1 kohm in series; clamp on"), "no divider"),
        ("a permission without its BAT54", *at(FPGA, "PERM_MOTOR", outside="33 kohm in series; clamp on"), "no resistor and BAT54"),
        ("1 kohm at a permission: the FPGA alone can give it", *at(FPGA, "PERM_MOTOR", outside="1 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "alone can raise it"),
        ("47 kohm at a permission: low enough at 25 C, not at 60 C", *at(FPGA, "PERM_MOTOR", outside="47 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "at 60 C"),
        ("22 kohm at a permission: the FPGA with 5.3 V can give it", *at(FPGA, "PERM_READY", outside="22 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "alone can raise it"),
        ("10 kohm at a permission", *at(FPGA, "PERM_READY", outside="10 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "through its BAT54"),
        ("1 kohm at a run line: the microcontroller alone can say both yeses", *at(MCU, "RUN_A", outside="10 kohm to ground at the AND gate; 1 kohm in series of its own"), "microcontroller alone can raise"),
        ("47 kohm at the light: the microcontroller with 5.3 V can raise it", *at(MCU, "LIGHT", outside="10 kohm to ground at the AND gate; 47 kohm in series of its own"), "microcontroller alone can raise"),
        ("a run line that shares the FPGA's resistor", *at(MCU, "RUN_B", outside="10 kohm to ground at the AND gate; 1 kohm in series"), "in series of its own"),
        ("a pull inside the FPGA at a permission", *at(FPGA, "PERM_MOTOR", outside="33 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "PULLMODE=NONE"),
        ("a permission with the resistor at its gate only", *at(MCU, "PERM_READY", outside="10 kohm to ground at the gate"), "at this pin"),
        ("150 kohm at a permission", *at(FPGA, "PERM_READY", outside="150 kohm in series; BAT54 to the FPGA's 3.3 V; clamp on"), "isn't high"),
        ("a pulled-up button beside a permission", *swap(MCU, "BTN_PURGE", "PC9"), "BTN_PURGE at the next pin"),
        ("a permission of the FPGA beside a supply pin", *swap(FPGA, "PERM_MOTOR", "PB18C"), "at the next pin can raise it"),
        ("an edge at the interrupt line of RUN_B", *swap(MCU, "ENC_Z", "PB2"), "no interrupt line of its own"),
        ("a divider that lets too much through", *at(FPGA, "NUMBER", outside="1 kohm in series and 3.3 kohm to ground; clamp on"), "V allowed"),
        ("a divider that takes too much", *at(FPGA, "NUMBER", outside="1 kohm in series and 1.5 kohm to ground; clamp on"), "isn't high"),
        ("a clamp left off", *at(FPGA, "NUMBER", outside="1 kohm in series and 2.2 kohm to ground"), "no clamp on"),
        ("the request pulled up to the microcontroller's 3.3 V", *at(MCU, "REQ", outside="1 kohm pull-up to 3.3 V of this chip; 22 kohm in series and 680 pF"), "isn't at the FPGA's"),
        ("a button with 1 kohm to the microcontroller", *at(MCU, "BTN_PRIME", outside="2 kohm pull-up to the FPGA's 3.3 V; 1 kohm in series"), "V allowed"),
        ("the restart driven without its transistor", *at(MCU, "FPGA_RESTART", outside="1 kohm in series"), "no gate of a BSS138"),
        ("a permission without its resistor", *at(MCU, "PERM_MOTOR", outside="-"), "no 10 kohm to ground"),
        ("the step count without its own resistor", *at(FPGA, "LEG_A1", outside="10 kohm in series at the driver"), "1 kohm in series of its own"),
        ("a bank at 2.5 V", *at(FPGA, "RUN_A", bank_supply="2.5 V"), "isn't at 3.3 V"),
        ("a wrong bank", *at(FPGA, "RUN_A", bank="3"), "not as in the pin table"),
        ("the clock at an ordinary pin", *swap(FPGA, "CLOCK", "PT15B"), "not at a clock input"),
        ("a signal at a programming pin", *swap(FPGA, "READY", "PT10D"), "kept for programming"),
        ("the restart at an ordinary pin", *swap(FPGA, "FPGA_RESTART", "PT15B"), "not at PROGRAMN"),
        ("run high while the FPGA is blank", *at(FPGA, "RUN_A", blank="high"), "not low while"),
    ]


def main():
    with open(HERE / "signals.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    with open(HERE / "kicad/pin-table.csv", newline="") as f:
        pins = list(csv.DictReader(f))
    plans = {}
    for part, name in ((MCU, "pins-microcontroller.csv"), (FPGA, "pins-fpga.csv")):
        with open(HERE / name, newline="") as f:
            plans[part] = list(csv.DictReader(f))
    out, said = check(rows, pins, plans)
    print(*said, sep="\n")
    print("\n".join(out) or "every pin that a signal names exists, with a fitting type; enough of each kind; both plans keep the rules")
    if "--selftest" in sys.argv:
        todo = plants(rows, pins, plans)
        missed = [what for what, r, p, q, words in todo if not any(words in f for f in check(r, p, q)[0])]
        todo.append("the FPGA's regulator at 3.5 V: too much for a permission's pin, but only in the cold")
        if behind_schottky(33, 3.5, 25)[0] > FPGA_MAX or not any("at 0 C" in f for f in crossing(rows, plans, 3.5)[0]):
            missed.append(todo[-1])
        print(*(f"planted fault not found: {m}" for m in missed), sep="\n", end="\n" if missed else "")
        print(f"{len(todo) - len(missed)} of {len(todo)} planted faults found")
        out += missed
    return bool(out)


if __name__ == "__main__":
    sys.exit(main())
