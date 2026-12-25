"""Sheet 8: encoder and buttons. Reasons and the table of shorted wires in kicad/ports.md; check_ports.py compares."""
from sheetlib import NC, Sheet

F, M = "+3V3_FPGA", "+3V3_MCU"


def button(s, line, supply, *pulls):
    """Wire, 100 ohm, transistor, line with its pull-up. A wire at any voltage up to 50 V can't lift the line above its supply."""
    s.part("R100_1", [line + "_W", line + "_D"])
    s.part("BSS138", {"1": supply, "2": line, "3": line + "_D"})
    for r in pulls or ("R1k",):
        s.part(r, [supply, line], "one of two: if one opens, the other holds the line" if len(pulls) > 1 else "")


def build():
    s = Sheet(8)
    s.row("Encoder plug. The switch limits its 5 V to 100 to 250 mA and tries again after 30 to 90 ms: a short can't pull the chips' 5 V down")
    s.part("C0805_1u_50V", ["+5V", "GND"])
    s.part("MIC2091-1", {"1": "+5V", "2": "GND", "3": "+5V", "4": NC, "5": "ENC_5V"})
    s.part("C0805_10u_25V", ["ENC_5V", "GND"])
    s.part("B5B-PH-K-S", {"1": "ENC_5V", "2": "GND", "3": "ENC_A_W", "4": "ENC_B_W", "5": "ENC_Z_W"}, "encoder: 5 V, ground, A, B, Z")
    s.part("SM05", {"1": "ENC_A_W", "2": "ENC_B_W", "3": "GND"})
    s.part("SM05", {"1": "ENC_Z_W", "2": "ENC_5V", "3": "GND"})
    s.row("Encoder lines: 1 kohm and 680 pF, then two Schmitt inverters in a row. Plug out: 10 kohm hold all three low")
    for x in "ABZ":
        s.part("R0805_10k", [f"ENC_{x}_W", "GND"])
        s.part("R1k", [f"ENC_{x}_W", f"ENC_{x}_IN"])
        s.part("C680p", [f"ENC_{x}_IN", "GND"])
    s.row("Out to both chips' buffers at 5 V")
    u = None
    for unit, pins in enumerate((("1", "ENC_A_IN", "2", "ENC_A_N"), ("3", "ENC_A_N", "4", "ENC_A"), ("5", "ENC_B_IN", "6", "ENC_B_N"), ("9", "ENC_B_N", "8", "ENC_B"),
                                 ("11", "ENC_Z_IN", "10", "ENC_Z_N"), ("13", "ENC_Z_N", "12", "ENC_Z")), 1):
        u = s.part("SN74AHCT14", {pins[0]: pins[1], pins[2]: pins[3]}, unit=unit, ref=u)
    s.part("SN74AHCT14", {"7": "GND", "14": "+5V"}, unit=7, ref=u)
    s.part("C0603_100n_50V", ["+5V", "GND"])
    s.row("PRIME and PURGE. Pressed = low. The transistor passes a low, but nothing above its 3.3 V")
    s.part("B4B-XH-A", {"1": "BTN_PRIME_W", "2": "GND", "3": "GND", "4": "BTN_PURGE_W"}, "PRIME at 1 and 2, PURGE at 3 and 4")
    s.part("SM05", {"1": "BTN_PRIME_W", "2": "BTN_PURGE_W", "3": "GND"})
    button(s, "BTN_PRIME", F, "R2k", "R2k")
    button(s, "BTN_PURGE", F)
    s.row("PURGE that stays in, and CLEAR. CLEAR belongs to the microcontroller alone")
    s.part("B3B-XH-A", {"1": NC, "2": "BTN_PURGE_LATCH_W", "3": "GND"}, "PURGE that stays in, at 2 and 3")
    s.part("B4B-XH-A", {"1": NC, "2": "BTN_CLEAR_W", "3": "GND", "4": NC}, "CLEAR at 2 and 3")
    s.part("SM05", {"1": "BTN_PURGE_LATCH_W", "2": "BTN_CLEAR_W", "3": "GND"})
    button(s, "BTN_PURGE_LATCH", F)
    button(s, "BTN_CLEAR", M, "R2k")
    s.row("Power button: closes the gate network of the main switch to ground, up to 16.8 V and 3.6 mA")
    s.part("B3B-XH-A", {"1": "PWR_BTN", "2": NC, "3": "GND"}, "power button at 1 and 3")
    s.note(["Layout: the two 2 kohm at BTN_PRIME apart from each other, each with its own copper to the line and to 3.3 V.",
            "Plugs of one size have their contacts at different pins: two of them exchanged do nothing, and no button can work as another.",
            "Far from the speaker's plug on sheet 10: at least 80 mm (specification, section 8).",
            "The power button's plug stands apart from the other buttons' plugs, at least 40 mm, and its cable too: its wire on theirs keeps the box on and works as that button."])
    return s


if __name__ == "__main__":
    build().write()
