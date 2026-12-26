# Signals between the sheets

Task 2 of [the schematic plan](../../docs/superpowers/plans/2026-12-24-fast-schematic.md). The list is `signals.csv`; `gen/check_signals.py` checks its form and rules. `gen/check_pins.py` compares it with the checked pin table of task 1, and checks the pin plans (below). Nothing is drawn, simulated or measured.

**How to read it**
- One row per signal that crosses a sheet. Supplies are not rows; they are the columns.
- Each column of a supply says what happens when it is at 0 V and the others are up. **`no_5V_no_3V3` is the chips' 5 V, `no_5V_PORTS` the fiber ports' own.**
- `default` is the level the line takes when nothing drives it, and what makes it.
- **Safe** means: no juice, no light that isn't a dose, no lock cleared, no part harmed.

**The result, on paper: no single missing supply turns the motor.** Without 9 V the pass gates have nothing to rise to. Without 5 V the AND gates are off. Without its own 3.3 V a chip can't agree. Without the ports' 5 V no request arrives.

**The ports have their own 5 V since 2026-12-25** (`kicad/power.md`; specification, 3.1). Two consequences: if only the ports' 5 V fails, light and status are dark. The microcontroller notices (`V5P_SENSE`), but it can say so only once the ports work again; until then the alert comes from the reader. If it reads 0.3 to 4.6 V, the pump isn't ready; at 6 to 20 V light and status go dark (specification, 3.1, 5.1). If only the chips' 5 V fails, the transmitters still have a supply, and **nothing but the 10 kΩ at their transistors keeps light and status dark.** Sheet 7 has to show it.

**Rewritten on 2026-12-24** after the owner's principle: no cut-offs, latch, timers, test voltage, straps, bench link or air sensor. `check_signals.py` reports a line that comes back.

**Found by the comparison with the pin table, 2026-12-25:** the fourth gate of the one SN74HCT08 drives the start/run offset. It sits on sheet 4, because sheet 3 is used twice. So `I_START` ends at sheet 4, and `START_5V` is new. `I_START` has 10 kΩ to ground, because a gate's input must not float when the FPGA has no supply.

**`LEG_A1` and `LEG_B1` also go to the microcontroller,** 2026-12-25: it counts the commanded steps (specification, 5.1). Each through 1 kΩ of its own at the FPGA.

## The pin plans
`pins-microcontroller.csv` and `pins-fpga.csv`, one row for each pin, 2026-12-25. On paper; nothing is routed. The pins were chosen for the shortest ways to the parts in the placement trial, with **both chips turned by 180°**. If they are turned otherwise, only the ways get longer.

| | Used | Free |
|---|---|---|
| Microcontroller, 60 ports | 44 and the reset pin | 15: PC11, PC14, PC15, PF1, PB13 to PB15, PA8, PC9, PD0, PD2, PB6 to PB8, PC10. **Good for an output that must be safe: only PB8 and PF1.** PC9 stays free: it is beside `PERM_MOTOR` |
| FPGA, 80 ports | 24, the restart, 14 kept for programming and start-up | 41, in all four banks |

**Rules for the microcontroller,** from its sheet (read twice, independently):
- **Encoder mode at TIM2 and TIM3.** TIM1 has it too [RM0444]; it isn't needed.
- **Both "run" pins have an interrupt line of their own, 1 and 2,** because these start the copy of the step count (specification, 5.1).
- **Beside a permission's pin stand only spare pins, ground, or outputs that are low in reset.** At the FPGA only spare pins and ground: 39, 41 and 43 stay free.
- No analog input at PA4 or PA5, which bear 0.3 V at most without supply. **One exception: the fiber ports' 5 V, `V5P_SENSE`, at PA4,** the only converter pin left. Its divider of 47 and 2.2 kΩ gives 0.24 V at most; `check_pins.py` calculates it.
- **No line from outside the board at PA6, PB0, PB3 or PC0:** they bear no current below ground.
- **No output at PA8, PB15, PD0 or PD2:** a pull-down may be on after reset. None at PC13 to PC15: they can't source.
- **The built-in boot loader runs in a blank chip and touches 18 of the pins:** it drives 5 of them, and pulls or reads the others [V: AN2606 rev. 71, table 108; list in `kicad/chips.md`]. There stand only analog inputs behind dividers, CLEAR, the float and the tone, or nothing. The tone's pin is only read, so a new board doesn't click.
- All other pins begin as analog inputs, so each output has its resistor for the safe state.
- `FRAME` needs a serial receive pin, of the same unit as `NUMBER`.
- `REQ` and `ACCEPTED` go to counters without a long enough filter: 22 kΩ and 680 pF, and 1 kΩ and 15 nF, ahead of the pins. The requests' filter stands behind the branch to the FPGA.
- No internal pull resistor at a line from the FPGA: without it the pin bears 5.3 V. **Not without the chip's own supply:** then 4.0 V. Left, a double fault.
- **Each permission has 10 kΩ to ground at the pin and again at the receiving end.**
- **68 kΩ of its own at `RUN_A`, `RUN_B` and `LIGHT`,** at this chip's pins: it reads the FPGA's yeses and can't give them.
- **At the FPGA 10 kΩ, not 1, ahead of the three buttons, `REQ` and `FOURTH`:** a broken FPGA can then pull these lines only to 2.71 V at this chip, with 1 kΩ as pull-up; that still reads as high. So it can't fake a press or a request. `BTN_PRIME` has the least room: its pin PD3 may leak 4.5 µA.
- `BTN_PURGE` at PC13: the tamper input and the RTC output stay off.
- **`VPACK_A` and `VPACK_B` put up to 2.6 V on the unpowered chip,** whenever a pack is on and the pump is off. PA2 and PA3 bear it: 4.0 V are allowed there without supply, also for a converter pin, and no current flows in.

**Rules for the FPGA:** all four banks at 3.3 V; the clock at a clock input; the programming, start-up, SPI and I²C pins stay free; PROGRAMN is only the restart. **The lines from the microcontroller stand in the bottom bank, the only one with clamps:** the number line behind a divider, each permission behind 33 kΩ with a BAT54, both close to the pin, with the large hysteresis on. **No pull inside, `PULLMODE=NONE`, at these three (checked by `check_pins.py`) and at every other input (written into `pins/fpga.lpf` by `check_chips.py`):** behind 33 kΩ the pull-down would keep the permission low for ever. The clamps must be on in the settings: without them a pin may leak too much for 33 kΩ. Buttons, request and fourth fiber have their pull-ups at the FPGA's 3.3 V.

**One 3.3 V at 5.3 V:** at the FPGA at most 3.66 V on the permissions, at 0 °C, where the diode drops most, and with a sound regulator (3.4 V at most). Only with a second fault, its 3.3 V at 3.5 V, 3.72 V at 25 °C and 3.76 V at 0 °C. At most 3.67 V on the number line and 3.65 V on the lines both read; allowed are 3.75 V. How: specification, 3.1.1. The other way round, the FPGA can raise `PERM_READY` to 0.49 V, with 5.3 V at that chip to 0.74 V, and `PERM_MOTOR` to 0.36 and 0.55 V, because the resistors at the supply switch's transistor pull there too; below 0.8 V is low. **The microcontroller can raise "run" and the light to 0.46 V, with 5.3 V at that chip to 0.69 V:** it reads them behind 68 kΩ each. At 60 °C leakage lifts a missing permission to at most 0.73 V at the FPGA. `check_pins.py` calculates all this from the resistors in the plans.

**Read since** (2026-12-25): the FPGA maker's guide FPGA-TN-02155 5.1 for the resistors at the kept pins (specification, 4.3), and RM0444 rev. 6: a new chip ignores the boot pin PA14 (specification, 5.7).

**Still open**
- With a blank chip both permissions stay low: neither is among the boot loader's pins [V]. To be seen on the first board.

**The case "3.3 V without 5 V" isn't in the list.** Both 3.3 V are made from 5 V, so losing 5 V always takes them too: one column, `no_5V_no_3V3`. Losing one of them by its own regulator: `no_3V3_FPGA`, `no_3V3_MCU`.

**Not in the list: a supply that is too high.** One 3.3 V at 5 V: that chip may die, the other one stays within its limits and still has to agree. 5 V at the pack voltage: not safe in every case, see the specification, 7.2. At least 1 kΩ in series stands in every line between the chips and from a chip to 5 V logic.

## The rules
Decided on 2026-12-24. The specification has them in full.

| | Rule | Specification |
|---|---|---|
| F1 | Both chips must agree: `DRIVE_A` and `DRIVE_B` are high only with "run" of the FPGA and the motor permission of the microcontroller | 3.2, 7.1 |
| F2 | 5 V reaches a 3.3 V chip only through a buffer on that chip's own 3.3 V (digital) or a divider (analog) | 3.1.1 |
| F3 | 10 kΩ to ground at the receiving end wherever a floating line could allow something | 3.1.1 |
| F4 | A 3.3 V signal enters 5 V logic only with a 2.0 V threshold | 3.1.1 |
| F5 | The motor permission also goes to the FPGA. A movement that loses it ends and never resumes | 4.2 |
| F6 | The microcontroller can restart the FPGA, not program it. The FPGA stops without a valid frame with a new count for 0.5 s | 4.3 |
| F7 | Button pull-ups to 3.3 V, never 5 V: of the FPGA, for CLEAR of the microcontroller. CLEAR must be seen released, then held for 2 to 10 s and let go, while PRIME and PURGE don't change, with all rails in order (not asked for if `supply` is what failed). PRIME and PURGE count only after 1 s of release | 4.2, 5.2 |
| F8 | Each chip has its own 3.3 V regulator, both fed from 5 V | 3.1 |

**First check of the 10 kΩ:** 0.33 mA at 3.3 V and 0.5 mA at 5 V, far below what logic gives; about 6 µs with the 0.6 nF gate of a transmitter transistor [A]. The filter resistor ahead of a transmitter's transistor is 1 kΩ (sheet 7): it takes about 10 % of the level, and the gate still gets at least 4.0 V (light) and 2.77 V (status); 2.5 V are enough [V].

**Assumption to measure on the first board:** a fiber receiver without supply reads dark, and doesn't read light for 3 ms while its supply rises or falls.
