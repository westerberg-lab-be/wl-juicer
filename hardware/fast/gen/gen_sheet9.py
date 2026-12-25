"""Sheet 9: temperature and float. Reasons and the table of shorted wires in kicad/ports.md; check_ports.py compares."""
from sheetlib import NC, Sheet

V = "+3V3_MCU"


def build():
    s = Sheet(9)
    s.row("Temperature of the heat bracket: 10 kohm at 25 C, two of the plug's eight pins. Open reads 3.3 V, shorted 0 V")
    s.part("B8B-PHDSS", {"1": "TEMP_W", "7": "GND", **dict.fromkeys("234568", NC)}, "sensor NTCALUG01T103FA at 1 and 7")
    s.part("R0805_10k", [V, "TEMP_W"])
    s.part("R2k2", ["TEMP_W", "TEMP"])
    s.part("C0603_100n_50V", ["TEMP", "GND"])
    s.part("BAT54S", {"1": "GND", "2": V, "3": "TEMP"})
    s.row("Float switch in the bottle, if fitted. Closed = low = juice there; open or no plug = empty, a warning only")
    s.part("B2B-XH-A", {"1": "FLOAT_W", "2": "GND"}, "float switch")
    s.part("SM05", {"1": "FLOAT_W", "2": "FLOAT_W", "3": "GND"})
    s.part("R100_1", ["FLOAT_W", "FLOAT_D"])
    s.part("BSS138", {"1": V, "2": "FLOAT", "3": "FLOAT_D"})
    s.part("R2k", [V, "FLOAT"])
    return s


if __name__ == "__main__":
    build().write(paper="A3")
