# Signals between the sheets

First half of task 2 of [the schematic plan](../../docs/superpowers/plans/2026-12-24-fast-schematic.md). The list is `signals.csv`; `gen/check_signals.py` checks its form and rules. **No pin plan yet:** that waits for the checked pin table of task 1. Nothing is drawn, simulated or measured.

**How to read it**
- One row per signal that crosses a sheet. Supplies are not rows; they are the columns.
- Each column of a supply says what happens when it is at 0 V and the others are up.
- `default` is the level the line takes when nothing drives it, and what makes it.
- **Safe** means: no juice, no light that isn't a dose, no lock cleared, no part harmed.

**The result, on paper: no single missing supply turns the motor.** Without 9 V the pass gates have nothing to rise to. Without 5 V or 3.3 V "permit" is missing.

**The case "3.3 V without 5 V" isn't in the list.** 3.3 V is made from 5 V, so losing 5 V always takes both: one column, `no_5V_no_3V3`. Losing only 3.3 V, by its own regulator, stays: `no_3V3`.

## The rules
Decided on 2026-12-24. The specification has them in full.

| | Rule | Specification |
|---|---|---|
| F1 | Trip line: high = in order; low, open or unpowered = tripped | 7.2 |
| F2 | 5 V reaches a 3.3 V chip only through a buffer on 3.3 V (digital) or a divider (analog) | 3.1.1 |
| F3 | 10 kΩ to ground at the receiving end wherever a floating line could allow something | 3.1.1 |
| F4 | A 3.3 V signal enters 5 V logic only with a 2.0 V threshold | 3.1.1 |
| F5 | "Permit" goes back to the FPGA. A movement that loses it ends and never resumes | 4.2 |
| F6 | The trip latch is cleared only by the start of 5 V, and enabled once, by a pulse. It holds the current cuts and timers only | 7.2 |
| F7 | Button pull-ups to 3.3 V. CLEAR must be seen released, then, without PRIME or PURGE, held for 2 to 10 s and let go, with all rails in order | 5.2 |
| F8 | 3.3 V is made from 5 V | 3.1 |

**First check of the 10 kΩ:** 0.33 mA at 3.3 V and 0.5 mA at 5 V, far below what logic gives; about 6 µs with the 0.6 nF gate of a transmitter transistor [A]. A filter resistor ahead of one must stay below 330 Ω, so that it takes less than about 3 % of the level. To be repeated with the real parts (plan, task 5).

**Assumption to measure on the first board:** an unpowered fiber receiver reads dark.
