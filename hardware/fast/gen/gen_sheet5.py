"""Sheet 5: the FPGA with its own clock and buffer. Pins as in pins-fpga.csv; check_chips.py compares. Reasons in kicad/chips.md."""
from sheetlib import NC, K, Sheet

V = "+3V3_FPGA"
SERIES = ("HEARTBEAT", "READY", "FRAME", "ACCEPTED", "RUN_A", "RUN_B", "I_START", "LIGHT")
READS = ("BTN_PRIME", "BTN_PURGE", "BTN_PURGE_LATCH", "REQ", "FOURTH")   # read by both chips
# pin: net. What isn't here stays open: the pin has its pull-down inside
PINS = {n: "GND" for n in (6, 22, 33, 44, 56, 72, 79, 92)} | {n: V for n in (5, 11, 23, 26, 46, 50, 55, 73, 80, 93, 100)} | {
    1: "HEARTBEAT_F", 2: "READY_F", 3: "FRAME_F", 7: "ACCEPTED_F", 20: "ENC_B_F", 21: "ENC_A_F", 24: "ENC_Z_F",
    27: "CSSPIN", 28: "LEG_B1", 29: "LEG_B2", 30: "NUMBER_F", 40: "PERM_READY_F", 42: "PERM_MOTOR_F", 48: "SN",
    51: "LEG_A2", 52: "LEG_A1", 53: "RUN_A_F", 54: "RUN_B_F", 57: "I_START_F", 58: "LIGHT_F", 70: "SPARE_70", 71: "SPARE_71",
    74: "BTN_PRIME_F", 75: "BTN_PURGE_F", 76: "DONE", 77: "INITN", 78: "BTN_PURGE_LATCH_F", 81: "FPGA_RESTART", 85: "SDA", 86: "SCL", 88: "CLOCK_F",
    90: "TMS", 91: "TCK", 94: "TDI", 95: "TDO", 96: "SPARE_96", 97: "SPARE_97", 98: "FOURTH_F", 99: "REQ_F"}


def build():
    s = Sheet(5)
    s.row("The FPGA. Every pin named here is in pins-fpga.csv. An open pin keeps its pull-down inside", height=58.42)
    u, block = None, K.extract_symbol("wl-fast", "LCMXO2-1200HC")
    for unit in range(1, 6):
        u = s.part("LCMXO2-1200HC", {n: PINS.get(int(n), NC) for n in K.unit_pins(block, "LCMXO2-1200HC", unit)}, unit=unit, ref=u)
    s.row("100 nF close to each supply pin, 10 uF for all", height=63.5)
    s.part("C0805_10u_25V", [V, "GND"])
    for _ in range(11):
        s.part("C0603_100n_50V", [V, "GND"])
    s.row("Its own clock, 25 MHz")
    s.part("ECS-2520MV-250", {"1": V, "2": "GND", "3": "CLOCK_F", "4": V})
    s.part("C0603_100n_50V", [V, "GND"])
    s.part("TestPoint_5000", ["CLOCK_F"])
    s.row("Buffer 5 V to 3.3 V for the encoder. It bears 5 V without supply")
    s.part("SN74LVC541A", {"1": "GND", "19": "GND", "2": "ENC_A", "3": "ENC_B", "4": "ENC_Z", **{str(n): "GND" for n in range(5, 11)},
                           "18": "ENC_A_F", "17": "ENC_B_F", "16": "ENC_Z_F", **{str(n): NC for n in range(11, 16)}, "20": V})
    s.part("C0603_100n_50V", [V, "GND"])
    for line in ("ENC_A", "ENC_B", "ENC_Z"):
        s.part("R0805_10k", [line, "GND"])
    s.row("1 kohm in every line to the other chip and to 5 V logic. 10 kohm in the five that both chips read: this chip can't fake them. Close to the FPGA", height=63.5)
    for line in SERIES + READS:
        s.part("R1k" if line in SERIES else "R0805_10k", [line + "_F", line])
    s.column(248.92, 106.68)
    s.row("From the microcontroller. Close to the FPGA's pins 40, 42 and 30. 33 kohm: this chip can't raise a permission itself")
    for line in ("PERM_MOTOR", "PERM_READY"):
        s.part("R33k", [line, line + "_F"])
        s.part("BAT54", {"1": line + "_F", "2": NC, "3": V})
    s.part("R1k", ["NUMBER", "NUMBER_F"])
    s.part("R2k2", ["NUMBER_F", "GND"])
    s.row("Start-up and programming pins, by Lattice's guide FPGA-TN-02155. Open: MCLK, SI, SO, JTAGENB")
    for line in ("TMS", "TDI", "TDO", "SCL", "SDA"):
        s.part("R4k7", [V, line])
    s.part("R4k7", ["TCK", "GND"])
    for line in ("CSSPIN", "SN", "DONE", "INITN", "FPGA_RESTART"):
        s.part("R0805_10k", [V, line])
    s.row("Programming, inside the box only. The names are those of the FPGA's pins: TDO comes out of it, TDI, TMS and TCK go into it")
    s.part("PRPC008SAAN-RC", {"1": V, "2": "TDO", "3": "TDI", "4": NC, "5": NC, "6": "TMS", "7": "GND", "8": "TCK"})
    for net in ("DONE", "HEARTBEAT", "SPARE_70", "SPARE_71", "SPARE_96", "SPARE_97"):
        s.part("TestPoint_5000", [net])
    s.note(["The pull-ups of REQ, FOURTH and the buttons stand on sheets 7 and 8, at this chip's 3.3 V. The 10 kohm in series of the LEG lines stand on sheet 3.",
            "FPGA_RESTART comes from a transistor on sheet 6 that can only pull it low. Settings the pins need: hardware/fast/kicad/chips.md."])
    return s


if __name__ == "__main__":
    build().write()
