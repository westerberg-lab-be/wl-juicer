# Signals between the sheets

First half of task 2 of [the schematic plan](../../docs/superpowers/plans/2026-12-24-fast-schematic.md). The list is `signals.csv`; `gen/check_signals.py` checks its form and rules. `gen/check_pins.py` compares it with the checked pin table of task 1. **No pin plan yet;** it can start now. Nothing is drawn, simulated or measured.

**How to read it**
- One row per signal that crosses a sheet. Supplies are not rows; they are the columns.
- Each column of a supply says what happens when it is at 0 V and the others are up.
- `default` is the level the line takes when nothing drives it, and what makes it.
- **Safe** means: no juice, no light that isn't a dose, no lock cleared, no part harmed.

**The result, on paper: no single missing supply turns the motor.** Without 9 V the pass gates have nothing to rise to. Without 5 V the AND gates are off. Without its own 3.3 V a chip can't agree.

**Rewritten on 2026-12-24** after the owner's principle: no cut-offs, latch, timers, test voltage, straps, bench link or air sensor. `check_signals.py` reports a line that comes back.

**Found by the comparison with the pin table, 2026-12-25:** the fourth gate of the one SN74HCT08 drives the start/run offset. It sits on sheet 4, because sheet 3 is used twice. So `I_START` ends at sheet 4, and `START_5V` is new. `I_START` has 10 kΩ to ground, because a gate's input must not float when the FPGA has no supply.

**The case "3.3 V without 5 V" isn't in the list.** Both 3.3 V are made from 5 V, so losing 5 V always takes them too: one column, `no_5V_no_3V3`. Losing one of them by its own regulator: `no_3V3_FPGA`, `no_3V3_MCU`.

**Not in the list: a supply that is too high.** One 3.3 V at 5 V: that chip may die, the other one still has to agree. 5 V at the pack voltage: not safe in every case, see the specification, 7.2. 1 kΩ in series stands in every line between the chips and from a chip to 5 V logic.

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
| F7 | Button pull-ups to 3.3 V. CLEAR must be seen released, then held for 2 to 10 s and let go, while PRIME and PURGE don't change, with all rails in order (not asked for if `supply` is what failed). PRIME and PURGE count only after 1 s of release | 4.2, 5.2 |
| F8 | Each chip has its own 3.3 V regulator, both fed from 5 V | 3.1 |

**First check of the 10 kΩ:** 0.33 mA at 3.3 V and 0.5 mA at 5 V, far below what logic gives; about 6 µs with the 0.6 nF gate of a transmitter transistor [A]. A filter resistor ahead of one must stay below 330 Ω, so that it takes less than about 3 % of the level. To be repeated with the real parts (plan, task 5).

**Assumption to measure on the first board:** an unpowered fiber receiver reads dark.
