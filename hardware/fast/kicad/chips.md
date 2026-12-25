# Sheets 5 and 6: the two chips

Task 6 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [V] read in the maker's sheet, [C] calculated, [K] our choice, [A] assumed.

Sheets: `5-fpga.kicad_sch`, `6-microcontroller.kicad_sch`, written by `../gen/gen_sheet5.py` and `gen_sheet6.py`. **The authority for every pin is `../pins-fpga.csv` and `../pins-microcontroller.csv`;** `../gen/check_chips.py` compares KiCad's netlist with both.

**Names:** behind a resistor or a buffer the line gets `_F` at the FPGA and `_M` at the microcontroller. `RUN_A_F` is the FPGA's pin, `RUN_A` the line.

## Where each resistor stands
| Line | Parts | Sheet |
|---|---|---|
| Outputs of the FPGA to the other chip or to 5 V logic | 1 kΩ in series | 5 |
| The five lines both chips read, at the FPGA: `PRIME`, `PURGE`, `PURGE_LATCH`, `REQ`, `FOURTH` | **10 kΩ in series:** a broken FPGA can't fake a press or a request for the microcontroller. See below | 5 |
| `PERM_MOTOR`, `PERM_READY` at the FPGA | 33 kΩ, 1 %, and BAT54 to its 3.3 V | 5 |
| `NUMBER` | 1 kΩ and 2.2 kΩ to ground, 1 % | 5 |
| The same two permissions at the microcontroller | 10 kΩ to ground each | 6 |
| `LEG_A1`, `LEG_B1` to the microcontroller | 1 kΩ each. Drawn on sheet 6, so that no new signal name is needed. **In the layout they stand at the FPGA** | 6 |
| `RUN_A`, `RUN_B`, `LIGHT` at the microcontroller | **68 kΩ each, on a branch of its own:** this chip can't say the FPGA's yes, see [`agree.md`](agree.md). With 15 pF about 1 µs late [C]; the shortest step is 250 µs | 6 |
| The buttons `PRIME`, `PURGE`, `PURGE_LATCH`, `REQ` and `FOURTH` at the microcontroller | 22 kΩ; `REQ` also 680 pF | 6 |
| `V5P_SENSE`: is the fiber ports' 5 V there? | 47 kΩ and 2.2 kΩ, both 0.1 %, 100 nF. See below | 6 |
| `ACCEPTED` | 15 nF at the microcontroller | 6 |
| Encoder | Each chip has its own buffer. 10 kΩ to ground at both, so 5 kΩ for the gate on sheet 8 | 5, 6 |
| Pull-ups of `REQ`, `FOURTH`, buttons, float; divider of `TEMP`; 10 kΩ of `TONE` | See [`ports.md`](ports.md) | 7 to 10 |

## The five lines that both chips read
Worst supplies, resistors and leaks, calculated by `check_chips.py` [C]. **All five have 1 kΩ to the FPGA's 3.3 V, at `REQ` and `PRIME` made of two 2 kΩ side by side ([`ports.md`](ports.md)):** the buttons too, because `PRIME` stands at PD3, which may leak 4.5 µA [V]. With 2 kΩ it had 2.47 V where 2.45 V are needed; now 0.26 V are to spare.

| | At the pin | Wanted |
|---|---|---|
| Microcontroller, while a broken FPGA pulls its pin to 0 V | 2.79 V; `PRIME` 2.71 V, resistors at their worst (`check_pins.py`) | 2.45 V, high at 3.5 V supply, the edge of the firmware's window [V] |
| FPGA, while a broken microcontroller does the same | 2.86 V | 2.0 V [V] |
| FPGA with the line low, 0.5 V | 0.60 V | 0.8 V [V] |

- **The FPGA's own leak:** at most 10 µA over the whole temperature range [V, FPGA-DS-02056 table 3.7], so 0.1 V across 10 kΩ. That holds only with `PULLMODE=NONE`, which `fpga.lpf` sets at all five. Within 0.97 V of its supply the pin may give 175 µA, but outwards, so it only lifts a high line.
- **The filters** are 3 ms and longer. 10 kΩ and 10 pF add about 0.07 µs.
- With 1 kΩ at `REQ`, or 68 kΩ at `PURGE`, the check fails.

## Settings the FPGA's pins need
`../pins/fpga.lpf` holds them. Not yet run through Lattice's software.
- **No pull inside at the two permissions, `PULLMODE=NONE`.** The inside pull-down draws 30 to 305 µA [V]. Behind 33 kΩ that is 1 to 10 V: **the permission would never read high,** and the pump would never start. A pull-up would do the opposite: the pin could read yes by itself. The number line and all other inputs have none either; each has its level from outside.
- **`SDM_PORT=PROGRAMN`,** or the restart does nothing. JTAG stays on; SPI and I²C are off.
- Clamps and the large hysteresis at the three lines from the microcontroller (3.1.1). **At these three pins the clamp is called `PCI`, not `ON`:** they stand at the bottom edge, bank 2, which knows only `PCI` and `OFF` [V, FPGA-TN-02158-2.4, 9.1.5, p. 22]. The file said `ON` until 2026-12-25.
- **Every setting, read in Lattice's guides** [V]. `check_chips.py` refuses a value they don't name for that pin:

| Setting | Guide | Page |
|---|---|---|
| `PULLMODE=NONE` | One of UP, DOWN, NONE, KEEPER, FAILSAFE. **The software's own choice is DOWN** | 02158, 22 |
| `CLAMP=PCI` at pins 30, 40, 42; `CLAMP=ON` at the other inputs | Bottom edge PCI or OFF, elsewhere ON or OFF. The software's own choice for these inputs is ON, so writing it changes nothing and gives the pin report something to be compared with | 02158, 22 |
| `HYSTERESIS=LARGE` | One of SMALL, LARGE, NA; SMALL if nothing is said. 450 against 250 mV, typical | 02158, 22; FPGA-DS-02056, 51 |
| `JTAG_PORT`, `SDM_PORT=PROGRAMN`, the two SPI ports, `I2C_PORT` | All values as written; `SDM_PORT` is off if nothing is said | FPGA-TN-02155-5.1, 42 |

- **Still open:** the file hasn't been through Lattice's software, and the guides refer to its help for the exact form of a line. **So compare its pin report with the file at every build,** line by line: pull, clamp, hysteresis, `SDM_PORT`, every port name.
- The clock's 25 MHz, so that the software checks the timing against it. The figure comes from the oscillator in the drawing.
- With `SDM_PORT=PROGRAMN` the DONE pin is an ordinary port once the FPGA runs [V]. Its test point then shows only its pull-up, not that the chip has started. **The heartbeat shows that.**
- **INITN has 4.7 kΩ to 3.3 V.** The guide asks for an external resistor in 5.2; by 5.14.1 and table 5.7 it matters only when the pin is in use. One resistor ends the question.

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

**Resistors:** 4.7 kΩ to ground at TCK, 4.7 kΩ up at TMS, TDI and TDO, and 4.7 kΩ up at CSSPIN, SN, SCL, SDA, DONE, INITN and PROGRAMN too [V, FPGA-TN-02154 p. 12]. **The last five had 10 kΩ until 2026-12-25** (CSSPIN, SN, DONE, INITN, PROGRAMN); specification and pin plan still say so.

**Order at the first board** (review 11):
1. Motor unplugged. **The FPGA first,** while the microcontroller is still blank.
2. Then the microcontroller, with its brown-out setting. **Power off and on;** a reset isn't enough.
3. **For any later programming of the FPGA, hold the microcontroller in reset:** pin 5 of its plug to pin 3. During JTAG programming the FPGA's pins follow its test cells, not its logic, so a wrong file could drive "run" high. The microcontroller in reset then keeps motor and light off by itself. A running one would also miss the heartbeat and pull PROGRAMN.
4. Measure once during JTAG programming: `RUN_A`, `RUN_B` and both permissions low.
5. A debugger that only halts the microcontroller leaves its pins as they are, so a permission may stay on. The FPGA then stops because the number no longer changes.

**Measure at the build, without power, for solder bridges between neighbours.** Beside the pins of the SN74HCT08 in [`agree.md`](agree.md):

| Chip | Pins | Lines |
|---|---|---|
| FPGA | 52-53, 53-54 | `LEG_A1`, `RUN_A`, `RUN_B` |
| | 57-58 | `I_START`, `LIGHT` |
| | 74-75 | `PRIME`, `PURGE` |
| | 98-99 | `FOURTH`, `REQ` |
| Microcontroller | 2-3 | `REQ`, `PURGE` |
| | 47-48 | restart, `PERM_MOTOR` |
| | 55-56 | status, `PERM_READY` |

## The boot loader of a blank microcontroller
**It touches 18 pins and none that can turn the motor, light the lamp or restart the FPGA** [V, AN2606 rev. 71, table 108, p. 259-261]. It runs only while the flash is empty: from the factory its other ways in need option bytes that nobody sets (p. 36).

| It does | Pins | There |
|---|---|---|
| Drives them, high at rest | PA2, PA6, PA9 | A pack's divider, the divider of the FPGA's 3.3 V, CLEAR behind 1 kΩ |
| The same | PB14, PC10 | Spare |
| Pulls up, may pull low | PB10, PB11 | Dividers of the motor currents |
| The same | PB6, PB7 | Spare |
| Reads, with a pull-up | PA3, PA10; PC11 | The other pack's divider, float; spare |
| Reads, with a pull-down | PA4, PA5, PA7, PB12; PB13, PB15 | Dividers and the tone; spare |

- PC8 (`PERM_MOTOR`), PD6 (`PERM_READY`), PA15 (restart of the FPGA), PD5 (status) and PD8 (number) aren't among them. They stay without a level of their own, and the resistors hold them low.
- **The tone's pin is only read,** so not even a click comes from it.
- **Leave PC11 open:** tied to ground it blocks one edition of the boot loader (p. 263).
- **On a blank chip don't use reset,** only power off and on (p. 264): newer editions clear the mark "empty", and the chip then starts into an empty flash. No pin is driven then either.

## Lattice's hardware checklist against sheet 5
FPGA-TN-02154-2.2, table 16.1, p. 27 [V].

| Item | Sheet 5 | |
|---|---|---|
| 1.1, 1.2 Core supply | 3.3 V, HC version | met |
| 1.3, 1.7, 1.8 Bank supplies | All four banks at 3.3 V, none open | met |
| 1.4 Power estimate | Not made with Lattice's tool; it needs the finished design. At rest 3.5 mA typical | **open** |
| 1.5 Filter: 100 nF at each pin; 2 × 10 µF for the core, 10 µF for each bank | 11 × 100 nF. 60 µF on the one 3.3 V: 4 × 10 on sheet 5, one at each side of the chip, and 2 × 10 on sheet 2 | met |
| 1.6 Grounds | All 8 | met |
| 1.9, 2.7, 4.1, 4.2 Outside flash, LVDS, reference voltages | Not used | - |
| 2.1, 2.5 Ways in, JTAG levels | JTAG; TDI, TMS, TDO 4.7 kΩ up, TCK 4.7 kΩ down | met |
| 2.2 Pull-ups at PROGRAMN, INITN, DONE | 4.7 kΩ, as table 6.1 asks; its figures show 1 kΩ at DONE, where nothing listens here | met |
| 2.3 SPI pins | SN and CSSPIN 4.7 kΩ. MCLK open: its 1 kΩ is only for an outside flash | met |
| 2.4, 3.1 I²C pins, filter | 4.7 kΩ up; no filter, nothing is connected | met |
| 2.6 No falling edge at PROGRAMN sooner after the supply is good than the chip needs to raise INITN | A matter of the firmware: the microcontroller pulls it "as soon as the 3.3 V is in its window" (4.3). Loading takes 1.9 ms, typical | **wants a pause** |
| 4.3 Clamps at bank 2 | Pins 30, 40 and 42 stand there | met |
| 4.4 Clock at a PCLKT pin | Pin 88, PCLKT0_1; checked by `check_chips.py` | met |
| 5.1, 5.2 Inputs that feed a chip without supply through their clamps | Below | met |
| 6 Layout | With the layout | open |

- **Feeding through the clamps:** only the microcontroller has a supply of its own. The number line can bring 2.7 mA through its 1 kΩ, 4.7 mA with 5.3 V there; the two permissions 0.1 mA each. Lattice allows 8 mA for each pin (p. 24) [C]. Encoder, clock and all pull-ups hang on the FPGA's own 3.3 V. **At the first board:** the FPGA's 3.3 V taken away with the microcontroller running; it should fall below 1 V.
- **The oscillator** has 100 nF; Lattice's figure 13.1 shows a ferrite and 1 µF as well, against jitter. Nothing here needs that.

## The restart can't do more than restart
The microcontroller's pin drives the gate of a BSS138, whose drain is PROGRAMN. It can pull it low, nothing else. **Against 4.7 kΩ that is easy:** 0.75 mA, with the FPGA's own pull-up 1.1 mA at most. The transistor has 10 Ω at most with 2.75 V at its gate [V], so the pin stands at about 0.01 V; 0.8 V are allowed [C]. `check_chips.py` follows every line of the microcontroller through all resistors and reports it if one reaches PROGRAMN or another programming pin.

## The fiber ports' 5 V is read at PA4
`+5V_PORTS` has its own regulator. If it fails, light, status and both receivers are dead, and until now the pump didn't notice. **Pin 21, PA4, reads it.** It can't tell a reader, because its ports are dead. **It keeps the event in its memory and reports it when the line speaks again, `ports`.** About 0 V only warns, because the reading alone may be broken; in between, 0.3 to 4.6 V, the pump isn't ready; at 6 to 20 V light and status go dark. The reading is calibrated once at the build (specification, 3.1, 5.1). For staff the press on PRIME stays the test: if the motor turns, the pump has power and its ports don't. The speaker says nothing; it sounds only while juice is pumped. No other new part.

- **Why PA4:** it is the only free pin with a converter input. All others with one are taken [V, DS12231 table 12].
- **Why such a small divider:** PA4 is of the kind TT_a. It takes no current from above its supply and bears 0.3 V while the chip has none [V]. The ports' 5 V can be there without the chip's 3.3 V. 47 and 2.2 kΩ give 0.22 V, at most 0.24 V at 5.25 V [C].
- **What it can tell:** there or not, and roughly right. One step of the converter is 18 mV on the rail. Errors: below.
- **Both resistors are 0.1 %, 25 ppm/K,** Yageo RT, one series [V]. After the calibration all errors add up to 2.1 %; with 1 %, 100 ppm/K parts 2.6 %. Ageing comes on top: the sheet allows ±0.5 % for each in 1000 h of full load at 70 °C, 1 % for the 1 % parts. Worst sum 3.1 %: a rail of 4.80 V then reads 4.65, still above 4.6. With 1 % parts it could read 4.58, and a healthy pump would stop [C]. `check_chips.py` finds a 1 % part there, and at both regulators and the reading of the chips' 5 V.
- **At 16.8 V on that rail** the pin gets 0.77 V. Harmless with the chip running. In the few ms at power-on it is above the 0.3 V, with at most 0.4 mA behind 47 kΩ. That needs a broken regulator first.

## Pins nobody uses
| Chip | Rule | Source |
|---|---|---|
| FPGA, 41 spare pins | Open; the pull-down inside is on, also in a blank chip | FPGA-DS-02056 [V] |
| FPGA, MCLK, SI, SO, JTAGENB | Open | FPGA-TN-02155 [V] |
| Microcontroller, 15 spare pins | Open; the firmware sets them to analog, no pull. After reset they are so anyway | RM0444, DS12231 [V] |
| Buffers, 5 of 8 inputs | To ground; the outputs open | SCAS298O [V] |
| Memory, write protection and hold | To 3.3 V | 001-84477 [V] |

Test points at the spare pins 70, 71, 96, 97 and PF1, PB8.

## Supplies
| Where | Capacitors | Source |
|---|---|---|
| FPGA, 11 supply pins | 100 nF each, 4 × 10 µF, beside the 20 µF on sheet 2 | FPGA-TN-02154, table 3.1 [V] |
| Microcontroller, VDD | 100 nF and 10 µF; the sheet asks for 4.7 | DS12231, figure 13 [V] |
| VBAT | 3.3 V and 100 nF | [K] |
| VREF+ | 10 Ω, 1 µF, 100 nF | 100 nF [V], the rest [K] |
| Oscillators, buffers, memory | 100 nF each | buffer [V], the others [K] |

**With blank chips:** both permissions are held low by 10 kΩ at each end, both "run" and the light by 10 kΩ. The levels for that are in [`agree.md`](agree.md); `check_chips.py` compares the resistors used there with the ones drawn here.

## The pin files
`../pins/fpga.lpf` and `../pins/pins.h`, written by `check_chips.py --write` from the netlist. Which pin comes from the drawing; direction and function come from the plans. The check fails if a file is older than the drawing. `pins.h` is a list for a C compiler, in the form `X(signal, port, pin, direction, function)`.
