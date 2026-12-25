"""Sheet 7: the four fibers, on the ports' own 5 V. Reasons and limits in kicad/ports.md; check_ports.py compares."""
from sheetlib import NC, Sheet

V = "+5V_PORTS"


def receiver(s, data, line, title, link=False, pulls=("R1k",)):
    s.row(title)
    s.part("HFBR-2412TZ", {"1": NC, "2": V, "3": "GND", "4": NC, "5": NC, "6": data, "7": "GND", "8": NC})
    s.part("C0603_100n_50V", [V, "GND"], "at pins 2 and 3, leads 20 mm at most")
    if link:
        s.part("PRPC002SAAN-RC", {"1": data, "2": "FOURTH_LINK"}, "link, to be pulled by staff; cap Sullins SPC02SYAN")
        data = "FOURTH_LINK"
    s.part("BSS138", {"1": "+3V3_FPGA", "2": line, "3": data})
    for r in pulls:
        s.part(r, ["+3V3_FPGA", line], "one of two: if one opens, the other holds the line" if len(pulls) > 1 else "")
    s.part("TestPoint_5000", [line])


def transmitter(s, line, name, title):
    s.row(title)
    s.part("R1k", [line, name + "_GATE"])
    s.part("R0805_10k", [name + "_GATE", "GND"])
    s.part("AO3400A", {"1": name + "_GATE", "2": "GND", "3": name + "_K"})
    s.part("HFBR-1414TZ", {"1": NC, "2": name + "_A", "3": name + "_K", "4": NC, "5": NC, "6": name + "_A", "7": name + "_A", "8": NC})
    s.part("R2512_43R", [V, name + "_A"])
    s.part("C0603_100n_50V", [V, "GND"])
    s.part("TestPoint_5000", [line])


def build():
    s = Sheet(7)
    receiver(s, "REQ_RX", "REQ", "Reward request. Light = low. The transistor passes a low, but nothing above the FPGA's 3.3 V less its threshold: it is the clamp. Two pull-ups", pulls=("R2k", "R2k"))
    receiver(s, "FOURTH_RX", "FOURTH", "Fourth fiber: stop and unlock. Link pulled: dark for both chips", link=True)
    transmitter(s, "LIGHT_OUT", "LIGHT", "Light. 10 kohm hold the transistor off, also when only the ports have their 5 V")
    transmitter(s, "STATUS_TX", "STATUS", "Status line, 115200 baud")
    s.row("For all four ports")
    s.part("C0805_10u_25V", [V, "GND"])
    s.part("C0805_10u_25V", [V, "GND"])
    s.note(["The ports' 5 V reaches the chips nowhere but at REQ_RX, FOURTH_RX and FOURTH_LINK, and there the two BSS138 stand between.",
            "Layout: the two 2 kohm at REQ apart from each other, each with its own copper to the line and to 3.3 V. One open joint must not leave the line floating.",
            "43 ohm, 1 W: 62 to 86 mA. The sheet of the transmitter states its light from 60 mA and allows 100 mA."])
    return s


if __name__ == "__main__":
    build().write()
