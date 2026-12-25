"""Sheet 6: the microcontroller with its own clock, buffer and memory. Pins as in pins-microcontroller.csv; check_chips.py compares. Reasons in kicad/chips.md."""
from sheetlib import NC, K, Sheet

V = "+3V3_MCU"
PINS = {6: V, 7: "VREF", 8: V, 9: "GND", 2: "REQ_M", 3: "BTN_PURGE_M", 10: "CLOCK_M", 11: "SPARE_PF1", 12: "NRST", 13: "FOURTH_M", 14: "RUN_A_M", 15: "RUN_B_M",
        16: "ENC_Z_M", 17: "ENC_A_M", 18: "ENC_B_M", 19: "VPACK_B", 20: "VPACK_A", 21: "V5P_SENSE", 22: "TONE", 23: "V3F_SENSE", 24: "V9_SENSE", 25: "V5_SENSE", 26: "VBUS_SENSE",
        27: "ISENSE_B_MCU", 28: "ACCEPTED", 29: "VMOT_SENSE", 30: "IMOT", 31: "ISENSE_A_MCU", 32: "TEMP", 37: "BTN_CLEAR_M", 38: "LEG_A1_M", 39: "LEG_B1_M",
        40: "NUMBER", 41: "FRAME", 42: "FLOAT_M", 43: "LIGHT_M", 44: "READY", 45: "SWDIO", 46: "SWCLK", 47: "RESTART_GATE", 48: "PERM_MOTOR", 51: "HEARTBEAT",
        53: "BTN_PRIME_M", 54: "BTN_PURGE_LATCH_M", 55: "STATUS_TX", 56: "PERM_READY", 57: "MEM_SCK", 58: "MEM_MISO", 59: "MEM_MOSI", 62: "SPARE_PB8", 63: "MEM_CS"}


def build():
    s = Sheet(6)
    s.row("The microcontroller. Every pin named here is in pins-microcontroller.csv. An open pin is set to analog, no pull")
    s.y += 45.72
    s.part("STM32G081RBT6", {n: PINS.get(int(n), NC) for n in K.unit_pins(K.extract_symbol("wl-fast", "STM32G081RBT6"), "STM32G081RBT6", 1)})
    s.y -= 45.72
    for net in ("VDD", "VBAT"):
        s.part("C0603_100n_50V", [V, "GND"], f"close to {net}")
    s.part("C0805_10u_25V", [V, "GND"])
    s.part("R10_1", [V, "VREF"], "filters the reference of the converter")
    s.part("C0805_1u_50V", ["VREF", "GND"])
    s.part("C0603_100n_50V", ["VREF", "GND"])
    s.part("R0805_10k", [V, "NRST"])
    s.part("C0603_100n_50V", ["NRST", "GND"])
    s.part("R0805_10k", ["SWCLK", "GND"])
    s.part("PRPC005SAAN-RC", {"1": V, "2": "SWCLK", "3": "GND", "4": "SWDIO", "5": "NRST"}, "programming, inside the box only")
    s.column(25.4, 177.8)
    s.row("Buffer 5 V to 3.3 V for the encoder. It bears 5 V without supply")
    s.part("SN74LVC541A", {"1": "GND", "19": "GND", "2": "ENC_A", "3": "ENC_B", "4": "ENC_Z", **{str(n): "GND" for n in range(5, 11)},
                           "18": "ENC_A_M", "17": "ENC_B_M", "16": "ENC_Z_M", **{str(n): NC for n in range(11, 16)}, "20": V})
    s.part("C0603_100n_50V", [V, "GND"])
    for line in ("ENC_A", "ENC_B", "ENC_Z"):
        s.part("R0805_10k", [line, "GND"])
    s.row("Memory for the lock and the totals")
    s.part("FM25CL64B", {"1": "MEM_CS", "2": "MEM_MISO", "3": V, "4": "GND", "5": "MEM_MOSI", "6": "MEM_SCK", "7": V, "8": V})
    s.part("C0603_100n_50V", [V, "GND"])
    s.part("R0805_10k", [V, "MEM_CS"])
    s.row("Outputs that must be low while this chip is blank or in reset. The transistor can only pull the FPGA's PROGRAMN low")
    for line in ("PERM_MOTOR", "PERM_READY", "STATUS_TX", "RESTART_GATE"):
        s.part("R0805_10k", [line, "GND"])
    s.part("BSS138", {"1": "RESTART_GATE", "2": "GND", "3": "FPGA_RESTART"})
    s.part("TestPoint_5000", ["PERM_MOTOR"])
    s.part("TestPoint_5000", ["PERM_READY"])
    s.column(248.92, 109.22)
    s.row("Its own clock, 8 MHz")
    s.part("ECS-2520MV-080", {"1": V, "2": "GND", "3": "CLOCK_M", "4": V})
    s.part("C0603_100n_50V", [V, "GND"])
    s.part("TestPoint_5000", ["CLOCK_M"])
    s.part("TestPoint_5000", ["SPARE_PF1"])
    s.part("TestPoint_5000", ["SPARE_PB8"])
    s.row("Lines both chips read: 22 kohm, so that this chip can't hold them, even with 5 V on its supply. REQ and ACCEPTED go to counters: the filter stands here")
    for line in ("BTN_PRIME", "BTN_PURGE", "BTN_PURGE_LATCH", "FOURTH", "REQ"):
        s.part("R22k", [line, line + "_M"])
    s.part("C680p", ["REQ_M", "GND"])
    s.part("C15n", ["ACCEPTED", "GND"])
    s.row("Copies of the FPGA's three yeses: 68 kohm, so that this chip can't say them itself, even with 5 V on its supply")
    for line in ("RUN_A", "RUN_B", "LIGHT"):
        s.part("R68k", [line, line + "_M"])
    s.row("5 V of the fiber ports: is it there? The pin bears only 0.3 V without its supply, so the divider gives 0.22 V")
    s.part("R47k_01", ["+5V_PORTS", "V5P_SENSE"], "0.1 %, 25 ppm/K: ageing of 1 % parts could use up the room below a healthy 4.80 V")
    s.part("R2k2_01", ["V5P_SENSE", "GND"], "0.1 %, 25 ppm/K")
    s.part("C0603_100n_50V", ["V5P_SENSE", "GND"])
    s.row("Lines of this chip alone. The 1 kohm of LEG_A1 and LEG_B1 stand close to the FPGA")
    for line in ("BTN_CLEAR", "FLOAT", "LEG_A1", "LEG_B1"):
        s.part("R1k", [line, line + "_M"])
    s.note(["Dividers of the analog inputs stand where the voltage is: sheets 1, 2, 3 and 9. 1 kohm in RUN, FRAME, READY, HEARTBEAT, ACCEPTED and LIGHT: at the FPGA, sheet 5.",
            "Pull-ups of the buttons, REQ and FOURTH: sheets 7 and 8. TONE's 10 kohm: sheet 10."])
    return s


if __name__ == "__main__":
    build().write()
