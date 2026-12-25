"""Sheet 4: both chips must agree. One case of four AND gates and the transistor of the supply switch. Values are explained in kicad/agree.md."""
from sheetlib import Sheet


def build():
    s = Sheet(4)
    s.row("Permissions of the microcontroller. 1 kohm ahead of the 5 V logic, 10 kohm to ground: a pin that doesn't drive means no")
    for line, gate in (("PERM_MOTOR", "PM_GATE"), ("PERM_READY", "PR_GATE")):
        s.part("R1k", [line, gate])
        s.part("R0805_10k", [gate, "GND"])
    s.row("Lines of the FPGA, each with 10 kohm to ground. Their 1 kohm in series stands at the FPGA, sheet 5")
    for line in ("RUN_A", "RUN_B", "LIGHT", "I_START"):
        s.part("R0805_10k", [line, "GND"])
    s.row("Current only if the FPGA says run and the microcontroller permits it. The light only if both say so. START_5V is a driver, no agreement")
    u = s.part("SN74HCT08", {"1": "RUN_A", "2": "PM_GATE", "3": "DRIVE_A"})
    s.part("SN74HCT08", {"4": "PM_GATE", "5": "RUN_B", "6": "DRIVE_B"}, unit=2, ref=u)
    s.part("SN74HCT08", {"9": "PR_GATE", "10": "LIGHT", "8": "LIGHT_OUT"}, unit=3, ref=u)
    s.part("SN74HCT08", {"12": "I_START", "13": "I_START", "11": "START_5V"}, unit=4, ref=u)
    s.part("SN74HCT08", {"14": "+5V", "7": "GND"}, unit=5, ref=u)
    s.part("C0603_100n_50V", ["+5V", "GND"])
    s.row("Supply switch: the transistor pulls SW_GATE down when the motor permission is given. The divider keeps it off at the highest low level, also hot")
    s.part("R3k3", ["PERM_MOTOR", "SWITCH_ON"])
    s.part("R0805_10k", ["SWITCH_ON", "GND"])
    s.part("BSS138", {"1": "SWITCH_ON", "2": "GND", "3": "SW_GATE"}, "no bipolar transistor here")
    s.row("Test points")
    for net in ("DRIVE_A", "DRIVE_B", "START_5V", "PM_GATE"):
        s.part("TestPoint_5000", [net])
    s.note(["No timer, no comparator, no latch: the owner decided so. The 10 kohm of DRIVE_A and DRIVE_B stand on sheet 3, that of LIGHT_OUT on sheet 7.",
            "Truth table, levels and reasons: hardware/fast/kicad/agree.md."])
    return s


if __name__ == "__main__":
    build().write()
