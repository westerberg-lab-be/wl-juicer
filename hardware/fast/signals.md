# Signals between the sheets

First half of task 2 of [the schematic plan](../../docs/superpowers/plans/2026-12-24-fast-schematic.md). The list is `signals.csv`; `gen/check_signals.py` checks its form. **No pin plan yet:** that waits for the checked pin table of task 1. Nothing is drawn or measured.

**How to read it**
- One row per signal that crosses a sheet. Supplies are not rows; they are the columns.
- "Missing" means that one supply is at 0 V while the others are up. Each cell begins with `safe:` or with the number of an open point below.
- **Safe** means: no juice, no light that isn't a dose, no lock cleared, no part harmed.
- Levels marked "as drawn so far" follow from the specification's supplies; it doesn't state them.

**The main result: no single missing supply turns the motor,** if the open points below are settled. With 9 V missing the pass gates have nothing to rise to. With 5 V or 3.3 V missing "permit" is missing, provided its line has a pull-down (point 3).

## Open points: proposals, not yet in the specification

| | What is missing | Why it matters | Proposal |
|---|---|---|---|
| F1 | **Trip latch to both chips:** no level, no sense | The latch runs on 5 V. Without 5 V it can read "not tripped". No juice (the motor is off), but a wrong report | High = "all cut-offs in order"; low, open or unpowered = tripped. Through a buffer on 3.3 V, with a pull-down at its input |
| F2 | **5 V signals into the 3.3 V chips:** both phase currents, rail current, trip, thermal switch, encoder | With 3.3 V missing they push into unpowered chips. In use, 5 V may exceed what the FPGA and the analog inputs bear (to be read in the makers' sheets, task 1) | Rule: no 5 V signal reaches a chip directly. Analog: divider, at most 3.0 V at 5.25 V. Digital: a buffer on 3.3 V whose inputs bear 5 V, also while unpowered |
| F3 | **Lines with no level of their own when the driver is blank or off:** both "run", "permit", both permissions, supply switch gate, light, status, test voltage | A blank microcontroller's pins float. The FPGA's weak pull-down is promised for a blank chip, not for an unpowered one | 10 kΩ to ground at the receiving end of each. The test voltage goes through a diode, so it can only raise a reading |
| F4 | **3.3 V signals into 5 V logic:** motor permission, start current, buttons | Common 5 V logic asks for 3.5 V as "high". Not a matter of a missing supply, but the permission might never be seen | Only 5 V logic with a 2.0 V input threshold |
| F5 | **The FPGA doesn't know when the motor rail is off** | It sees "ready" and the trip, not the motor permission or the thermal switch. In PRIME it would keep stepping without a rail. When the rail returns, it meets a running drive and undefined bridge drivers. The limiter holds the current, but no state was designed for it | "Permit" also goes to the FPGA, on one of the 6 spare pins (5 left), through the buffer of F2. If it falls: `STOPPED`, "run" off. "Run" only 10 ms after "permit" is back. A held button must be let go first |
| F6 | **The trip latch at switch-on:** its first state is not stated | The windows see missing supplies at every switch-on and would trip it, and only switching off clears it | A supervisor holds the latch cleared until all rails are in their windows, and **"permit" stays off for as long as it does** |
| F7 | **The buttons' pull-up isn't stated** | With a pull-up to 5 V, losing 5 V reads as "pressed". For CLEAR that is a press that begins after the lock and lasts over 2 s: **a supply fault could clear a lock** | All button pull-ups go to 3.3 V, never 5 V. And CLEAR counts only while 9 V, 5 V and 3.3 V are all in their windows |
| F8 | **Where 3.3 V comes from isn't stated** | If it is made from 5 V, both always fail together. The list holds in both cases | State it on sheet 2. From 5 V is simpler and removes the case "3.3 V without 5 V" |

F6 and F8 belong to no single signal, so the list doesn't name them. F4 is about levels, not about a missing supply.

**For the pin plan:** the FPGA has two "run" outputs, one per phase, but the specification counts one pin for "run" at the microcontroller. If only one is read, a fault in the other isn't seen there.

**Assumption to measure on the first board:** an unpowered fiber receiver reads dark.
