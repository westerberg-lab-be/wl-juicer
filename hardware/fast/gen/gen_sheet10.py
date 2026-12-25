"""Sheet 10: the speaker. Specification, 3.7, with a gain of 2.8 at the amplifier. The table of shorted wires is in kicad/ports.md; check_ports.py compares."""
from sheetlib import Sheet


def build():
    s = Sheet(10)
    s.row("Tone from the microcontroller, 10 kohm, volume knob, amplifier with a gain of 2.8, 1 kohm, sounder. Nothing here goes to the FPGA")
    s.part("BAT54S", {"1": "GND", "2": "+3V3_MCU", "3": "TONE"}, "close to the microcontroller")
    s.part("R0805_10k", ["TONE", "KNOB_TOP"])
    s.part("B5B-XH-A", {"1": "KNOB_TOP", "2": "KNOB_WIPER", "3": "GND", "4": "SOUND", "5": "GND"}, "knob at 1 (loud end), 2 (wiper), 3; sounder at 4 and 5")
    s.part("SM05", {"1": "KNOB_TOP", "2": "KNOB_WIPER", "3": "GND"})
    s.part("R1k", ["KNOB_WIPER", "AMP_IN"])
    s.part("R220k", ["AMP_IN", "GND"], "wiper open: silent")
    s.part("TLV9001", {"1": "AMP_OUT", "2": "GND", "3": "AMP_IN", "4": "AMP_FB", "5": "AMP_5V"})
    s.part("R1k", ["AMP_OUT", "SOUND"])
    s.part("R18k", ["AMP_OUT", "AMP_FB"], "gain 2.8; open: about 56 dB")
    s.part("R0805_10k", ["AMP_FB", "GND"])
    s.row("The amplifier's own feed: a dead short takes at most 51 mA from 5 V")
    s.part("R1210_100R", ["+5V", "AMP_5V"])
    s.part("C0805_1u_50V", ["AMP_5V", "GND"])
    s.part("C0603_100n_50V", ["AMP_5V", "GND"])
    s.flag("AMP_5V")
    s.note(["The firmware sets the tone's size, once per board, so that its top doesn't clip.", "The plug stands at least 80 mm from the buttons' plugs, and its cable goes along the other wall (specification, section 8)."])
    return s


if __name__ == "__main__":
    build().write(paper="A3")
