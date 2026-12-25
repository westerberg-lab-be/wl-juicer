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
| `RUN_A`, `RUN_B`, `LIGHT` at the microcontroller, which only reads them | 68 kΩ, sheet 6 | It can't say the FPGA's yes. With 1 kΩ it could: see below |
| Permissions, ahead of the gates | 1 kΩ, then 10 kΩ to ground | No pin of a 3.3 V chip meets the 5 V logic without a resistor. The second 10 kΩ stands at the microcontroller, sheet 6 |
| `RUN_A`, `RUN_B`, `LIGHT`, `I_START` | 10 kΩ to ground | Their 1 kΩ stands at the FPGA, sheet 5 |
| Supply switch's transistor | BSS138 behind 3.3 kΩ and 10 kΩ, straight from `PERM_MOTOR` | See below. It doesn't share the gates' 1 kΩ, so a bridge at the gates reaches it only through 1 kΩ, 3.3 kΩ and against the microcontroller; see "Bridges" |
| Offset resistor on sheet 3 | **2.1 kΩ instead of 1.8** | `START_5V` then gives at most 3.95 mA to both phases, with 5 V at its highest and the output's typical drop [C]. The sheet states the output's voltage at 4 mA, so below that the level is known. **That is no limit:** the gate bears 25 mA [V], and a trim at build may go below 2.1 kΩ. The price: the sense peak of the run is about 3.8 A in one corner, up to 4.8 A with every spread, see [`phase.md`](phase.md) |

The resistors on sheets 5 and 6 that these levels need are read from the netlist too: 33 kΩ at the FPGA, 68 and 10 kΩ at the microcontroller, 1 kΩ in each "run".

## Levels
| | Highest without permission | Lowest with it | Wanted |
|---|---|---|---|
| Line `PERM_MOTOR` | 0.55 V | | |
| At the AND gate | 0.50 V | 2.77 V | below 0.8, above 2.0 V [V] |
| At the BSS138 | 0.42 V | 2.28 V | see below |
| `RUN_A`, `RUN_B`, `LIGHT`, without the FPGA's yes | 0.46 V; 0.69 V if the microcontroller has 5.3 V | | below 0.8 V |

The highest case for a permission is the FPGA at 5.3 V driving its input pin high, with the microcontroller in reset. For "run" and the light it is the other way round.

**Each 10 kΩ against its driver:** `PERM_MOTOR` loads the microcontroller with 0.9 mA (two 10 kΩ paths and the divider), `RUN`, `LIGHT` and `I_START` load the FPGA with 0.3 mA each [C]. No filter hangs on these lines on sheet 4; the filters behind 33 kΩ and at the request line belong to sheets 5 and 6 and are checked there.

**The supply switch's transistor is surely off.** The BSS138 carries 1 mA at 0.85 V at the least at 25 °C, so at 0.80 V at 60 °C [V, figure 4]. Below that the sheet gives no curve. These figures come from the independent review: a model with the sheet's lowest gain, at 60 °C [C].

| At its gate | At the supply switch's gate, typical | With the worst gain |
|---|---|---|
| **0.42 V, as drawn** | 0.02 V, from 4 µA | **0.42 V, from 90 µA** |
| 0.56 V, if the line were at 0.74 V; can't occur with the divider | 0.17 V | **1.0 to 1.24 V: not sure any more** |
| 0.74 V, without the divider | 2.4 V | 3.6 V: on |

The switch conducts from 1.5 V at 25 °C, about 1.2 V hot. **So the divider is needed.** With the permission the transistor gets 2.28 V and must carry 3.6 mA; the worst one, cold, needs about 1.7 V [C].

## Truth table
Every state of one chip against every state of the other, worst levels, 60 °C. "Yes" means "run", light and start for the FPGA, both permissions for the microcontroller.

| FPGA | Microcontroller | `DRIVE` | Light | Supply switch | Motor current |
|---|---|---|---|---|---|
| **yes, or all pins stuck high, at 3.3 or 5.3 V** | **yes, or all pins stuck high, at 3.3 or 5.3 V** | on | on | on | **possible** |
| the same | no, in reset, blank, without supply | off | off | off | none |
| no, in reset, blank, without supply | yes, or stuck high, at 3.3 or 5.3 V | off | off | on | none |
| the same | no, in reset, blank, without supply | off | off | off | none |

The table in full, 36 lines: `check_agree.py --table`. **No line in which only one chip says yes gives current.** "All pins" includes the pins that are meant as inputs. Until the review of this sheet the check left them out, and the statement was wrong. The script reads sheets 4 to 10; review 11 followed every line through the resistors of sheets 1 to 3 as well and found no further "yes".

**Can one chip drive the other one's yes?** Every pin of both chips, from the netlist (`--reach`):

| Chip | Pins on lines that count for a yes | What holds it |
|---|---|---|
| Microcontroller | `RUN_A`, `RUN_B`, `LIGHT`: its inputs PC1, PC2, PA11 | **68 kΩ each against 10 kΩ to ground.** With 1 kΩ, a blank FPGA and all three driven high, up to 3.6 A stood in a phase, 35 W in its pass transistor, and the light said "ready". No juice: the steps are missing |
| Microcontroller | `LEG_A1`, `LEG_B1`: its inputs PC6, PC7, behind 1 kΩ | Not a yes. Without "run" a leg does nothing |
| FPGA | `PERM_MOTOR`, `PERM_READY`: its inputs 42, 40 | 33 kΩ each against two times 10 kΩ |
| Both | No others reach a gate or the supply switch | |

**Lines that both chips only read** (three buttons, request, fourth fiber) carry no yes. Still, one broken chip shouldn't fake them for the other. The microcontroller can't: 22 kΩ. **Nor can the FPGA, since 2026-12-25: 10 kΩ instead of 1.** With 1 kΩ it left 1.1 to 1.7 V at the microcontroller, neither high nor low. Now at least 2.7 V, with 1 kΩ pull-ups; the figures are in [`chips.md`](chips.md).

## Bridges and a shorted transistor
With the microcontroller driving low, nothing below turns anything on but what the table says. **While it is in reset or blank, two single faults give the permission.** For movement the FPGA must run by itself as well.

| Fault | Result | Found |
|---|---|---|
| Solder bridge at pins 1-2 or 4-5 of the SN74HCT08, "run" to the permission | The gate gets 2.4 V, the line 2.07 V, **the BSS138 1.55 V: the supply switch may turn on.** With the microcontroller driving low: 0.03 V | Measured at the build |
| `LIGHT` to the permission, pins 9-10 | Light on (2.7 V) with a blank FPGA, once `ready` is given | Measured at the build |
| BSS138 shorted, drain to gate | 5.1 V on `PERM_MOTOR`, 4.6 V at the gates, supply switch on. With the microcontroller driving low the line stays at 0.05 V, but the supply switch stays on | At arming, `current` |

**At the build, without power: measure pins 1-2, 4-5 and 9-10 of the SN74HCT08.** A bridge shows a few ohms; without one it is above 1 kΩ. All figures: independent review [C].

A supply missing or too high, argued from the drawing, not calculated:

| Supply | Result |
|---|---|
| 9 V missing | The pass gates have nothing to rise to: no current |
| 5 V missing | The gates are off, and both 3.3 V are gone with it: no current |
| FPGA's 3.3 V missing | "Run" is low: no current. The supply switch stays as the microcontroller sets it |
| Microcontroller's 3.3 V missing | No permission: no current, supply switch open |
| Motor rail missing | No current |
| One 3.3 V at 5 V | That chip may say anything; the other still decides |
| **5 V at up to 16.8 V** | **Not safe in every case.** The SN74HCT08 takes 7 V and is destroyed; its outputs may give anything, also both `DRIVE` high. **One open resistor starts it: R201,** which tells the regulator its own voltage. Through 1 kΩ about 16 mA can reach pins of both chips; the microcontroller's sheet allows 5 mA. A gate that breaks to "yes" pumps nothing by itself: the FPGA would have to go on stepping. The specification, section 7, says the same: not excluded |

**What one case for all four gates means:** if the SN74HCT08 itself fails with its outputs high, "run" no longer counts and the pass transistors stay on. The motor then only turns if the FPGA steps the legs, and the supply switch still obeys the microcontroller. The leg test looks for current while "run" is off, so it should find it like a shorted pass transistor [C, not simulated for this fault].
