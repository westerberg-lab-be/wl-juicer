"""Sheet 2: small rails. Writes kicad/2-small-rails.kicad_sch. Values are explained on the sheet and in kicad/power.md."""
from sheetlib import NC, Sheet


def build():
    s = Sheet("2")
    for rail, adj, what in (("+5V", "V5_ADJ", "5 V for chips, logic, encoder and amplifiers"),
                            ("+5V_PORTS", "V5P_ADJ", "5 V for the four fiber ports alone: their heat and their faults stay away from the chips")):
        s.row(f"{what}. From ahead of the supply switch. Copper: at least 1000 mm2 on top and 2500 mm2 below")
        s.part("C1210_10u_50V", ["VBUS", "GND"])
        s.part("TPS7A4501", {"1": "VBUS", "2": "VBUS", "3": "GND", "4": rail, "5": adj, "6": "GND"})
        s.part("R3k09_01", [rail, adj])
        s.part("R1k_01", [adj, "GND"])
        s.part("C1210_10u_50V", [rail, "GND"])
        s.part("C1210_10u_50V", [rail, "GND"])
        s.part("TestPoint_5000", [rail])
    s.row("9 V for the bridge drivers and the pass gates, from ahead of the supply switch")
    s.part("C1210_2u2_100V", ["VBUS", "GND"])
    s.part("TPS7A4901", {"1": "+9V", "2": "V9_FB", "3": NC, "4": "GND", "5": "VBUS", "6": NC, "7": NC, "8": "VBUS", "9": "GND"})
    s.part("R120k", ["+9V", "V9_FB"])
    s.part("R18k", ["V9_FB", "GND"])
    s.part("C1210_2u2_100V", ["+9V", "GND"])
    s.part("BAT54", {"1": "+9V", "2": NC, "3": "VBUS"}, "output may not stand above the input")
    s.part("TestPoint_5000", ["+9V"])
    for chip in ("FPGA", "MCU"):
        rail = f"+3V3_{chip}"
        s.row(f"3.3 V for the {'FPGA' if chip == 'FPGA' else 'microcontroller'} alone, made from 5 V")
        s.part("C0805_10u_25V", ["+5V", "GND"])
        s.part("TPS7A4533", {"1": "+5V", "2": "+5V", "3": "GND", "4": rail, "5": rail, "6": "GND"})
        s.part("C0805_10u_25V", [rail, "GND"])
        s.part("C0805_10u_25V", [rail, "GND"])
        s.part("TestPoint_5000", [rail])
    s.row("Readings for the microcontroller. 5 V with 0.1 %, or a good rail could read outside 4.7-5.3 V")
    s.part("R47k", ["+9V", "V9_SENSE"])
    s.part("R0805_10k", ["V9_SENSE", "GND"])
    s.part("C0603_100n_50V", ["V9_SENSE", "GND"])
    s.part("R49k9_01", ["+5V", "V5_SENSE"])
    s.part("R10k_01", ["V5_SENSE", "GND"])
    s.part("C0603_100n_50V", ["V5_SENSE", "GND"])
    s.part("R0805_10k", ["+3V3_FPGA", "V3F_SENSE"])
    s.part("R12k", ["V3F_SENSE", "GND"])
    s.part("C0603_100n_50V", ["V3F_SENSE", "GND"])
    s.note([
        "Nets with their name from signals.csv: V9_SENSE, V5_SENSE, V3F_SENSE. The dividers for 9 and 5 V stay below 3.0 V even with 16.8 V on the rail.",
        "Supplies for the other sheets: +9V, +5V, +5V_PORTS (sheet 7 only), +3V3_FPGA (sheet 5 only), +3V3_MCU (sheet 6 only), GND.",
        "Reasons for the values, load, and what was simulated: hardware/fast/kicad/power.md.",
    ])
    return s


if __name__ == "__main__":
    build().write()
