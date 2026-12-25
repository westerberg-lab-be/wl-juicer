"""Sheet 1: packs and motor rail. Writes kicad/1-packs-motor-rail.kicad_sch. Values are explained on the sheet and in kicad/power.md."""
from sheetlib import NC, Sheet


def switch(s, src, gate, node, drain, slow, holds):
    """P-channel switch that fills the capacitor behind it slowly and lets go fast. `node` is pulled to ground to switch on.

    On: the gate falls through `slow`; 2 x 220 nF in series from drain to gate set how fast the drain rises.
    Off: 4.7 kohm and the BAT54 bring the gate up about 25 times as fast.
    """
    q = s.part("SQM120P04-04L", {"1": gate, "2": drain, "3": src})
    s.part(slow, [node, gate], "slow on")
    s.part("R4k7", [src, node], "off, together with the BAT54")
    s.part("BAT54", {"1": node, "2": NC, "3": gate}, "fast off")
    s.part("R220k", [src, gate], "holds the switch off if the BAT54 is open")
    s.part("MMSZ5242B", {"1": src, "2": gate}, "gate at most 12 V")
    # one capacitor that fails short here would hold the transistor half on, at 8 to 18 W: so two in series
    mid = f"SLOPE_{gate[5:]}"
    s.part("C220n", [drain, mid], "sets the slope, with the next one")
    s.part("C220n", [mid, gate], "in series, so that one short changes little")
    for _ in range(holds):
        s.part("C0805_1u_50V", [src, gate], "keeps the switch off when a pack snaps on")
    return q


def build():
    s = Sheet("1")
    for p in "AB":
        pack, sense = f"PACK_{p}", f"VPACK_{p}"
        s.row(f"Pack {p}: 10 A fuse at the plate, off the board. Clamp: a pack wired the wrong way round blows its fuse. LTC4414: ideal diode")
        s.part("OSTTC022162", [pack, "GND"])
        s.part("SMCJ20A", [pack, "GND"])
        s.part("C0805_1u_50V", [pack, "GND"])
        s.part("LTC4414", {"1": NC, "2": "GND", "3": "GND", "4": NC, "5": NC, "6": "VPACKS", "7": pack, "8": f"GATE_{p}"})
        s.part("SQM120P04-04L", {"1": f"GATE_{p}", "2": pack, "3": "VPACKS"})
        s.part("R120k", [pack, sense])
        s.part("R22k", [sense, "GND"])
        s.part("C0603_100n_50V", [sense, "GND"])
        s.flag(pack)
    s.row("Main switch: the power button pulls PWR_BTN to ground. Slow on (2200 uF at about 2 A), fast off")
    s.part("C1210_10u_50V", ["VPACKS", "GND"])
    switch(s, "VPACKS", "GATE_MAIN", "PWR_BTN", "VBUS", "R120k", 2)
    s.row("Behind the main switch: 2200 uF and its reading. Sheet 2 branches off here")
    s.part("C_2200u_35V", {"1": "VBUS", "2": "GND"})
    s.part("C1210_2u2_100V", ["VBUS", "GND"])
    s.part("R47k", ["VBUS", "VBUS_SENSE"])
    s.part("R0805_10k", ["VBUS_SENSE", "GND"])
    s.part("C0603_100n_50V", ["VBUS_SENSE", "GND"])
    s.part("TestPoint_5000", ["VBUS"])
    s.part("TestPoint_5000", ["GND"])
    s.flag("VBUS", "GND")
    s.row("Supply switch: SW_GATE is pulled to ground by the transistor on sheet 4 when the motor permission is given")
    switch(s, "VBUS", "GATE_SW", "SW_GATE", "VMOT_SW", "R22k", 0)
    s.row("Rail current: 5 mohm x 50 = 0.25 V per ampere")
    s.part("WSL2512_5m", ["VMOT_SW", "VMOT"])
    s.part("INA180A2", {"1": "IMOT_RAW", "2": "GND", "3": "VMOT_SW", "4": "VMOT", "5": "+5V"})
    s.part("C0603_100n_50V", ["+5V", "GND"])
    s.part("R0805_10k", ["IMOT_RAW", "IMOT"])
    s.part("R12k", ["IMOT", "GND"])
    s.part("C0603_100n_50V", ["IMOT", "GND"])
    s.row("Motor rail: 470 uF, clamp, 1 kohm bleeder, reading")
    s.part("C_470u_35V", {"1": "VMOT", "2": "GND"})
    s.part("C1210_2u2_100V", ["VMOT", "GND"])
    s.part("SMCJ20A", {"1": "VMOT", "2": "GND"})
    s.part("R2512_1k", ["VMOT", "GND"])
    s.part("R120k", ["VMOT", "VMOT_SENSE"])
    s.part("R12k", ["VMOT_SENSE", "GND"])
    s.part("C0603_100n_50V", ["VMOT_SENSE", "GND"])
    s.part("TestPoint_5000", ["VMOT"])
    s.part("TestPoint_5000", ["GND"])
    s.note([
        "PWR_BTN and SW_GATE reach the pack voltage, up to 16.8 V, through 4.7 kohm: 3.6 mA into the button. No 5 V clamp (SM05) on them.",
        "Nets with their name from signals.csv: VPACK_A, VPACK_B, VBUS_SENSE, PWR_BTN, VMOT_SENSE, IMOT, SW_GATE.",
        "Supplies for the other sheets: VMOT (motor bridge), VBUS (sheet 2 only), GND.",
        "Reasons for the values, and what was simulated: hardware/fast/kicad/power.md.",
    ])
    return s


if __name__ == "__main__":
    build().write()
