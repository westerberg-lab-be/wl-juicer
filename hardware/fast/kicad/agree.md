# Sheet 4: both chips must agree

Task 5 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [V] read in the maker's sheet, [C] calculated by `../gen/check_agree.py`, [A] assumed.

Sheet: `4-both-must-agree.kicad_sch`, written by `../gen/gen_sheet4.py`.

| Output | On when |
|---|---|
| `DRIVE_A`, `DRIVE_B` | the FPGA gives "run" of that phase **and** the microcontroller gives the motor permission |
| `LIGHT_OUT` | the FPGA gives the light **and** the microcontroller gives `ready` |
| `SW_GATE`, supply switch | the microcontroller gives the motor permission |
| `START_5V` | the FPGA alone: start or run current, both safe |

No timer, no comparator, no latch: the owner decided so.

## Values, and why
| Where | Value | Reason |
|---|---|---|
| Permissions, ahead of the gates | 1 kΩ, then 10 kΩ to ground | No pin of a 3.3 V chip meets the 5 V logic without a resistor. The second 10 kΩ stands at the microcontroller, sheet 6 |
| `RUN_A`, `RUN_B`, `LIGHT`, `I_START` | 10 kΩ to ground | Their 1 kΩ stands at the FPGA, sheet 5 |
| Supply switch's transistor | BSS138 behind 3.3 kΩ and 10 kΩ, straight from `PERM_MOTOR` | See below. It doesn't share the gates' 1 kΩ, so a bridge between a "run" and the permission at the gates can't reach it |
| Offset resistor on sheet 3 | **2.1 kΩ instead of 1.8** | `START_5V` then gives at most 3.95 mA to both phases, with 5 V at its highest and the output's typical drop [C]. The sheet states the output at 4 mA. The price: in one corner the sense peak of the run is 3.85 A instead of 3.3, see [`phase.md`](phase.md) |

**The parts on sheets 5 and 6 that these levels need (33 kΩ at the FPGA, 10 kΩ at the microcontroller, 1 kΩ in each "run") are still in review.** They stand in one place, `AT_THE_CHIPS` in `check_agree.py`, taken from commit bb63e06.

## Levels
| | Highest without permission | Lowest with it | Wanted |
|---|---|---|---|
| Line `PERM_MOTOR` | 0.55 V | | |
| At the AND gate | 0.50 V | 2.77 V | below 0.8, above 2.0 V [V] |
| At the BSS138 | 0.42 V | 2.28 V | see below |

The highest case is the FPGA at 5.3 V driving its input pin high, with the microcontroller in reset. The specification says 0.74 V for it; the divider here is one more path to ground.

**Each 10 kΩ against its driver:** `PERM_MOTOR` loads the microcontroller with 0.9 mA (two 10 kΩ paths and the divider), `RUN`, `LIGHT` and `I_START` load the FPGA with 0.3 mA each [C]. No filter hangs on these lines on sheet 4; the filters behind 33 kΩ and at the request line belong to sheets 5 and 6 and are checked there.

**The supply switch's transistor is surely off.** The BSS138 carries 1 mA at 0.85 V at the least at 25 °C, so at 0.80 V at 60 °C [V, figure 4]. Below that the current falls by e for every 57 mV [A, a factor of 2 on the ideal slope].

| At its gate | Current | At the supply switch's gate |
|---|---|---|
| 0.42 V, as drawn | 1 µA | 6 mV |
| 0.56 V, if the line were at 0.74 V | 15 µA | 0.07 V |
| 0.74 V, without the divider | 0.36 mA | **1.7 V: it could turn on** |

The switch conducts from 1.5 V at 25 °C, a little less when hot. **So the divider is needed.** With the permission the transistor gets 2.28 V and must carry 3.6 mA; the worst one, cold, needs about 1.7 V [C].

## Truth table
Every state of one chip against every state of the other, worst levels, 60 °C. "Yes" means "run", light and start for the FPGA, both permissions for the microcontroller.

| FPGA | Microcontroller | `DRIVE` | Light | Supply switch | Motor current |
|---|---|---|---|---|---|
| **yes, or all pins stuck high, at 3.3 or 5.3 V** | **yes, or all pins stuck high, at 3.3 or 5.3 V** | on | on | on | **possible** |
| the same | no, in reset, blank, without supply | off | off | off | none |
| no, in reset, blank, without supply | yes, or stuck high, at 3.3 or 5.3 V | off | off | on | none |
| the same | no, in reset, blank, without supply | off | off | off | none |

The table in full, 36 lines: `check_agree.py --table`. **No line in which only one chip says yes gives current.**

A supply missing or too high, argued from the drawing, not calculated:

| Supply | Result |
|---|---|
| 9 V missing | The pass gates have nothing to rise to: no current |
| 5 V missing | The gates are off, and both 3.3 V are gone with it: no current |
| FPGA's 3.3 V missing | "Run" is low: no current. The supply switch stays as the microcontroller sets it |
| Microcontroller's 3.3 V missing | No permission: no current, supply switch open |
| Motor rail missing | No current |
| One 3.3 V at 5 V | That chip may say anything; the other still decides |
| **5 V at up to 16.8 V** | **Not safe in every case.** The SN74HCT08 takes 7 V and is destroyed; its outputs may give anything, also both `DRIVE` high. Through 1 kΩ up to 13 mA can reach pins of both chips; the microcontroller's sheet allows 5 mA. A gate that breaks to "yes" pumps nothing by itself: the FPGA would have to go on stepping. The specification, section 7, says the same: not excluded |

**What one case for all four gates means:** if the SN74HCT08 itself fails with its outputs high, "run" no longer counts and the pass transistors stay on. The motor then only turns if the FPGA steps the legs, and the supply switch still obeys the microcontroller. The leg test looks for current while "run" is off, so it should find it like a shorted pass transistor [C, not simulated for this fault].
