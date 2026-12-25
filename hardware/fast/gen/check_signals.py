"""Check the form and the level rules of hardware/fast/signals.csv.

It can't tell whether a state is really safe. It finds empty cells, sheets that
don't exist, signals that don't cross a sheet, double names, states not called
safe, lines that break rules F1 to F4 and F7 of signals.md, and readings that a
check of the specification needs but the microcontroller doesn't get.
`--selftest` plants one fault of each kind.
"""
import copy, csv, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent.parent
SUPPLY = ["no_9V", "no_5V_no_3V3", "no_5V_PORTS", "no_3V3_FPGA", "no_3V3_MCU", "no_motor_rail"]
CHIPS = {"5", "6"}  # sheets of the two 3.3 V chips
PULLED_DOWN = ["RUN_A", "RUN_B", "I_START", "DRIVE_A", "DRIVE_B", "PERM_MOTOR", "PERM_READY", "LIGHT", "LIGHT_OUT", "STATUS_TX"]
INTO_5V = ["PERM_MOTOR", "PERM_READY", "RUN_A", "RUN_B", "LIGHT", "I_START"]
BOTH = {"DRIVE_A": ["RUN_A", "PERM_MOTOR"], "DRIVE_B": ["RUN_B", "PERM_MOTOR"]}  # both chips must agree (F1)
GONE = "PERMIT PERMIT_BACK TRIP_OK CUT_NOW RAILS_OK LATCH_EN TEST_V THERMAL AIR LID_LINK".split()  # taken out 2026-12-24

# what the checks of the specification (5.1, 5.2, 4.2, 7) read at the microcontroller
READS = {
    "turns without a request (5.1)": ["ENC_A", "ENC_B", "ACCEPTED", "REQ"],
    "heartbeat, frame, not ready (5.1)": ["HEARTBEAT", "FRAME", "READY"],
    "own reading of a dose against the light (5.1)": ["ENC_A", "LIGHT"],
    "phase and rail currents, leg test (5.1)": ["ISENSE_A_MCU", "ISENSE_B_MCU", "IMOT", "RUN_A", "RUN_B"],
    "count of the commanded steps (5.1)": ["LEG_A1", "LEG_B1", "RUN_A", "RUN_B"],
    "fall of the rail (5.1)": ["VMOT_SENSE"],
    "pack under load (5.1)": ["VPACK_A", "VPACK_B"],
    "clearing a lock (5.2)": ["BTN_CLEAR", "BTN_PRIME", "BTN_PURGE", "BTN_PURGE_LATCH", "V9_SENSE", "V5_SENSE"],
    "supplies, power cut (5.1, 7)": ["VBUS_SENSE", "V9_SENSE", "V5_SENSE", "V3F_SENSE"],
    "the fiber ports' supply (5.1)": ["V5P_SENSE"],
    "hot, empty (5.1)": ["TEMP", "FLOAT"],
}
OWN_PINS = {"memory, SPI": 4, "clock": 1, "programming plug": 2}  # not signals between sheets
OTHERS = ["PWR_BTN"]  # signals no chip reads, but that must be listed


def faults(rows):
    out, by_name = [], {}
    for row in rows:
        name, level = row["signal"], row["level"] or ""
        for key, cell in row.items():
            if not (cell or "").strip():
                out.append(f"{name}: {key} is empty")
        for one in name.split(", "):
            if one in by_name:
                out.append(f"{one}: listed twice")
            by_name[one] = row
        to = {s.strip() for s in row["to_sheet"].split(",")}
        for sheet in [row["from_sheet"], *sorted(to)]:
            if sheet not in map(str, range(11)):
                out.append(f"{name}: no sheet {sheet!r}")
        if row["from_sheet"] in to:
            out.append(f"{name}: doesn't cross a sheet")
        for key in SUPPLY:
            if not re.match(r"safe: \S", row[key] or ""):
                out.append(f"{name}: {key} isn't safe")
        if to & CHIPS and re.search(r"(?<!\.)\b5 V", level) and not re.search(r"buffer on 3\.3 V|divider|2\.0 V", level):
            out.append(f"{name}: 5 V reaches a 3.3 V chip directly (F2)")
        if row["to_sheet"] in ("4, 6", "7") and "light" in row["to"] and "transmitter has no supply" in (row["no_5V_no_3V3"] or ""):
            out.append(f"{name}: without 5 V only a resistor keeps the light dark; the ports have their own 5 V")
        if name.startswith("BTN") and "pull-up to 3.3 V" not in row["default"]:
            out.append(f"{name}: a button's pull-up must go to 3.3 V (F7)")
    for one in PULLED_DOWN:
        if one not in by_name or "10 kohm to ground" not in by_name[one]["default"]:
            out.append(f"{one}: no 10 kohm to ground (F1, F3)")
    for one in INTO_5V:
        if one not in by_name or "2.0 V threshold" not in by_name[one]["level"]:
            out.append(f"{one}: 3.3 V into 5 V logic without the 2.0 V threshold (F4)")
    for drive, sources in BOTH.items():
        logic = by_name.get(drive, {}).get("from_sheet")
        for one in sources:
            if one not in by_name or logic not in re.split(r",\s*", by_name[one]["to_sheet"]):
                out.append(f"{drive}: {one} doesn't reach its AND gate (F1)")
    for one in GONE:
        if one in by_name:
            out.append(f"{one}: was taken out")
    for check, wanted in READS.items():
        for one in wanted:
            if one not in by_name or "6" not in re.split(r",\s*", by_name[one]["to_sheet"]):
                out.append(f"{one}: the microcontroller needs it for: {check}")
    for one in OTHERS:
        if one not in by_name:
            out.append(f"{one}: isn't in the list")
    return out


def pins(rows):
    """Pins of the microcontroller: its signals between sheets, and its own."""
    names = sum(len(r["signal"].split(", ")) for r in rows
                if "6" in re.split(r",\s*", r["to_sheet"]) + [r["from_sheet"]])
    return names, sum(OWN_PINS.values())


PLANTS = [  # signal, column, wrong value, words the finding must contain
    ("RUN_A", "no_9V", "", "is empty"),
    ("RUN_A", "no_3V3_MCU", "unknown", "isn't safe"),
    ("REQ", "no_5V_PORTS", "the receiver is off", "no_5V_PORTS isn't safe"),
    ("LIGHT_OUT", "no_5V_no_3V3", "safe: the transmitter has no supply: dark", "the ports have their own 5 V"),
    ("RUN_A", "to_sheet", "11", "no sheet"),
    ("RUN_A", "to_sheet", "5", "doesn't cross"),
    ("DRIVE_A", "signal", "IMOT", "listed twice"),
    ("DRIVE_A", "signal", "TRIP_OK", "was taken out"),
    ("PERM_MOTOR", "to_sheet", "5", "AND gate"),
    ("ENC_A", "level", "5 V from the encoder", "(F2)"),
    ("IMOT", "level", "0-5 V", "(F2)"),
    ("BTN_CLEAR", "default", "pull-up to 5 V", "(F7)"),
    ("PERM_MOTOR", "default", "none", "(F1, F3)"),
    ("LIGHT", "to_sheet", "4", "(5.1)"),
    ("LEG_A1", "to_sheet", "3", "count of the commanded steps"),
    ("V5P_SENSE", "signal", "SPARE", "the fiber ports' supply"),
    ("PWR_BTN", "signal", "BUTTON", "isn't in the list"),
    ("RUN_A", "level", "3.3 V into 5 V logic", "(F4)"),
]


def selftest(rows):
    missed = []
    for signal, key, value, words in PLANTS:
        bad = copy.deepcopy(rows)
        next(r for r in bad if signal in r["signal"].split(", "))[key] = value
        if not any(words in f for f in faults(bad)):
            missed.append(f"planted fault not found: {signal}, {key} = {value!r}")
    return missed


if __name__ == "__main__":
    with open(HERE / "signals.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    found = faults(rows)
    if "--selftest" in sys.argv:
        found += selftest(rows)
    names = sum(len(r["signal"].split(", ")) for r in rows)
    print("\n".join(found) or f"{names} signals in {len(rows)} rows, form and rules in order")
    crossing, own = pins(rows)
    print(f"Microcontroller: {crossing} + {own} = {crossing + own} pins")
    if "--selftest" in sys.argv and not found:
        print(f"{len(PLANTS)} planted faults found")
    sys.exit(bool(found))
