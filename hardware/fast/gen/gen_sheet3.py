"""Sheet 3: phase drive, one drawing made twice: kicad/3a-phase-a.kicad_sch and 3b-phase-b.kicad_sch. Values are explained in kicad/phase.md."""
from sheetlib import NC, Sheet


def build(x):
    s = Sheet("3" + x.lower())
    n = lambda name: f"{name}_{x}"  # noqa: E731
    legs = [(f"LEG_{x}{i}", f"DIN_{x}{i}", f"DOUT_{x}{i}", f"COIL_{x}{i}", f"GH_{x}{i}", f"GL_{x}{i}") for i in (1, 2)]
    s.row("Driver with its own supply. 10 kohm at each input: the FPGA may hold it high while the rail is off")
    s.part("R1210_47R", ["VMOT", n("VDRV")])
    s.part("C0805_1u_50V", [n("VDRV"), "GND"])
    s.part("MMSZ5248B", {"1": n("VDRV"), "2": "GND"})
    for leg, din, *_ in legs:
        s.part("R0805_10k", [leg, din])
    s.part("TC4427A", {"1": NC, "2": legs[0][1], "3": "GND", "4": legs[1][1], "5": legs[1][2], "6": n("VDRV"), "7": legs[0][2], "8": NC})
    s.flag(n("VDRV"))
    for i, (_, _, out, coil, gh, gl) in enumerate(legs, 1):
        s.row(f"Bridge, leg {i}. One driver output for both gates. Zeners: gate at most 12 V. IRLZ44N on the heat bracket: its tab is the drain, insulate it")
        s.part("R1k", [out, gh])
        s.part("MMSZ5242B", {"1": "VMOT", "2": gh})
        s.part("IRF4905", {"1": gh, "2": coil, "3": "VMOT"})
        s.part("R1210_1k", [out, gl], "up to 0.26 W")
        s.part("MMSZ5242B", {"1": gl, "2": n("RTN")})
        s.part("IRLZ44N", {"1": gl, "2": coil, "3": n("RTN")})
        s.part("TestPoint_5000", [coil])
    s.row("Damping: must be fitted, or the limiter rings at 11 kHz. Then motor plug, 5 A phase fuse in its holder, terminal of the 1 ohm on the floor plate")
    s.part("C1210_2u2_100V", ["VMOT", "GND"])
    s.part("R2512_33R", [legs[0][3], n("DAMP")])
    s.part("C1210_2u2_100V", [n("DAMP"), legs[1][3]])
    if x == "A":
        s.part("B4P-VH", ["COIL_A1", "COIL_A2", "COIL_B1", "COIL_B2"], "motor, both phases")
    s.part("3557-2", {"1": n("RTN"), "2": n("RTN"), "3": n("FUSED"), "4": n("FUSED")}, "fuse Littelfuse 0287005.PXCN")
    s.part("OSTTC022162", [n("FUSED"), n("DPASS")], "to the 1 ohm, 50 W")
    s.row("Pass transistor on the heat bracket, insulated. Limiter: at about 0.7 V on the sense resistors the MMBT3904 takes the gate back")
    s.part("IXTH75N10L2", {"1": n("GPASS"), "2": n("DPASS"), "3": n("SENSE")})
    s.part("WSR5R1000FEA", [n("SENSE"), n("HALF")], "in series with the next: 1.26 W of 5 at most in use")
    s.part("WSR5R1000FEA", [n("HALF"), "GND"])
    s.part("R1210_1k", ["+9V", n("GNODE")], "0.09 W whenever the motor is off")
    s.part("R10_1", [n("GNODE"), n("GPASS")])
    s.part("MMBT3904", {"1": n("BASE"), "2": "GND", "3": n("GNODE")})
    s.part("R100_1", [n("SENSE"), n("BASE")])
    s.part("R2k1", [n("OFFSET"), n("BASE")], "sets the run current; trim at build. Not below 2.1k: START_5V feeds both phases and gives 4 mA")
    s.part("BAT54", {"1": "START_5V", "2": NC, "3": n("OFFSET")})
    for t in ("SENSE", "GPASS", "DPASS"):
        s.part("TestPoint_5000", [n(t)])
    s.part("LINK_2512", [n("DPASS"), n("SENSE")], "NOT FITTED. Wire link: no current limit any more, only for the fallback with resistors alone", fitted=False)
    s.row("Off without DRIVE: the hold transistor gets its gate from 9 V. Both must be BSS138")
    s.part("BSS138", {"1": n("HOLD"), "2": "GND", "3": n("GNODE")})
    s.part("R0805_10k", ["+9V", n("HOLD")])
    s.part("BSS138", {"1": n("DRIVE"), "2": "GND", "3": n("HOLD")})
    s.part("R0805_10k", [n("DRIVE"), "GND"])
    s.row("Phase current to the microcontroller: 0.2 ohm x 3, then the divider: 0.327 V per ampere, up to 8 A")
    s.part("R1k", [n("SENSE"), n("AMP_IN")])
    s.part("BAT54", {"1": "GND", "2": NC, "3": n("AMP_IN")}, "the sense node swings to -0.6 V")
    s.part("TLV9001", {"1": n("AMP_OUT"), "2": "GND", "3": n("AMP_IN"), "4": n("AMP_FB"), "5": "+5V"})
    s.part("C0603_100n_50V", ["+5V", "GND"])
    s.part("R20k", [n("AMP_OUT"), n("AMP_FB")])
    s.part("R0805_10k", [n("AMP_FB"), "GND"])
    s.part("R0805_10k", [n("AMP_OUT"), f"ISENSE_{x}_MCU"])
    s.part("R12k", [f"ISENSE_{x}_MCU", "GND"])
    s.part("C0603_100n_50V", [f"ISENSE_{x}_MCU", "GND"])
    s.note(["The same drawing serves both phases; only the letter in the net names differs. Edit gen/gen_sheet3.py, never one sheet alone.",
            "Reasons for the values, heat, and what was simulated: hardware/fast/kicad/phase.md."])
    return s


if __name__ == "__main__":
    for x in "AB":
        build(x).write()
