# Sheets 5 and 6: the two chips

Task 6 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [V] read in the maker's sheet, [C] calculated, [K] our choice, [A] assumed.

Sheets: `5-fpga.kicad_sch`, `6-microcontroller.kicad_sch`, written by `../gen/gen_sheet5.py` and `gen_sheet6.py`. **The authority for every pin is `../pins-fpga.csv` and `../pins-microcontroller.csv`;** `../gen/check_chips.py` compares KiCad's netlist with both.

**Names:** behind a resistor or a buffer the line gets `_F` at the FPGA and `_M` at the microcontroller. `RUN_A_F` is the FPGA's pin, `RUN_A` the line.

## Where each resistor stands
| Line | Parts | Sheet |
|---|---|---|
| Outputs of the FPGA to the other chip or to 5 V logic; inputs from outside | 1 kΩ in series | 5 |
| `PERM_MOTOR`, `PERM_READY` at the FPGA | 33 kΩ, 1 %, and BAT54 to its 3.3 V | 5 |
| `NUMBER` | 1 kΩ and 2.2 kΩ to ground, 1 % | 5 |
| The same two permissions at the microcontroller | 10 kΩ to ground each | 6 |
| `LEG_A1`, `LEG_B1` to the microcontroller | 1 kΩ each. Drawn on sheet 6, so that no new signal name is needed. **In the layout they stand at the FPGA** | 6 |
| Lines both chips read | 22 kΩ at the microcontroller; `REQ` also 680 pF | 6 |
| `ACCEPTED` | 15 nF at the microcontroller | 6 |
| Encoder | Each chip has its own buffer. 10 kΩ to ground at both, so 5 kΩ for the gate on sheet 8 | 5, 6 |
| Pull-ups of `REQ`, `FOURTH`, buttons, float; divider of `TEMP`; 10 kΩ of `TONE` | **not drawn yet** | 7 to 10 |

## Settings the FPGA's pins need
`../pins/fpga.lpf` holds them. Not yet run through Lattice's software.
- **No pull inside at the two permissions, `PULLMODE=NONE`.** The inside pull-down draws 30 to 305 µA [V]. Behind 33 kΩ that is 1 to 10 V: **the permission would never read high,** and the pump would never start. A pull-up would do the opposite: the pin could read yes by itself. The other inputs have none either; each has its level from outside.
- **`SDM_PORT=PROGRAMN`,** or the restart does nothing. JTAG stays on; SPI and I²C are off.
- Clamps and the large hysteresis at the three lines from the microcontroller (3.1.1).
- With `SDM_PORT=PROGRAMN` the DONE pin is an ordinary port once the FPGA runs [V]. Its test point then shows only the 10 kΩ, not that the chip has started. **The heartbeat shows that.**

- **INITN stays open.** The guide says in 5.2 that it must be pulled high by an external resistor. By 5.14.1 and table 5.7 that concerns the pin when it is enabled as a status pin, or several FPGAs in a chain. With our setting it isn't enabled and has its pull-up inside [V, our reading of the two places].

## Programming plugs, inside the box
| Pin | FPGA | Way | Microcontroller |
|---|---|---|---|
| 1 | its 3.3 V, for the programmer to read | | its 3.3 V |
| 2 | TDO, pin 95 | **out of the FPGA** | SWCLK |
| 3 | TDI, pin 94 | into it | ground |
| 4 | open | | SWDIO |
| 5 | open | | NRST |
| 6 | TMS, pin 90 | into it | |
| 7 | ground | | |
| 8 | TCK, pin 91 | into it | |

**Checked by hand against FPGA-TN-02155 rev. 5.1, section 5.14.4:** TDI, TMS and TCK are inputs, TDO is the output. Wire each to the programmer's signal *of the same name*. Lattice's revision history says that two figures of an earlier edition had TDI and TDO swapped on the host's side.

**The order of the pins is ours** [K]; no sheet of a programming cable was read. So compare the names, not the positions.

**Resistors:** 4.7 kΩ to ground at TCK, 4.7 kΩ up at TMS, TDI and TDO, 10 kΩ up at CSSPIN [V]. SN, SCL and SDA are pulled up [V], with 10 and 4.7 kΩ [K]. DONE 10 kΩ [K]. PROGRAMN 10 kΩ [K].

## The restart can't do more than restart
The microcontroller's pin drives the gate of a BSS138, whose drain is PROGRAMN. It can pull it low, nothing else. `check_chips.py` follows every line of the microcontroller through all resistors and reports it if one reaches PROGRAMN or another programming pin.

## Pins nobody uses
| Chip | Rule | Source |
|---|---|---|
| FPGA, 41 spare pins | Open; the pull-down inside is on, also in a blank chip | FPGA-DS-02056 [V] |
| FPGA, INITN, MCLK, SI, SO, JTAGENB | Open | FPGA-TN-02155 [V] |
| Microcontroller, 16 spare pins | Open; the firmware sets them to analog, no pull. After reset they are so anyway | RM0444, DS12231 [V] |
| Buffers, 5 of 8 inputs | To ground; the outputs open | SCAS298O [V] |
| Memory, write protection and hold | To 3.3 V | 001-84477 [V] |

Test points at the spare pins 70, 71, 96, 97 and PF1, PB8.

## Supplies
| Where | Capacitors | Source |
|---|---|---|
| FPGA, 11 supply pins | 100 nF each, 10 µF for all | our reading of common practice [A]; Lattice's hardware checklist wasn't read |
| Microcontroller, VDD | 100 nF and 10 µF; the sheet asks for 4.7 | DS12231, figure 13 [V] |
| VBAT | 3.3 V and 100 nF | [K] |
| VREF+ | 10 Ω, 1 µF, 100 nF | 100 nF [V], the rest [K] |
| Oscillators, buffers, memory | 100 nF each | buffer [V], the others [K] |

**With blank chips:** both permissions are held low by 10 kΩ at each end, both "run" and the light by 10 kΩ. The levels for that are in [`agree.md`](agree.md); `check_chips.py` compares the resistors used there with the ones drawn here.

## The pin files
`../pins/fpga.lpf` and `../pins/pins.h`, written by `check_chips.py --write` from the netlist. Which pin comes from the drawing; direction and function come from the plans. The check fails if a file is older than the drawing. `pins.h` is a list for a C compiler, in the form `X(signal, port, pin, direction, function)`.
