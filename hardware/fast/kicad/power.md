# Sheets 1 and 2: packs, motor rail, small rails

Task 3 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** Figures marked [S] are simulated with `../sim/power.py`, [V] read in the maker's sheet, [C] calculated, [A] assumed.

Sheets: `1-packs-motor-rail.kicad_sch`, `2-small-rails.kicad_sch`, under the top sheet `fast.kicad_sch`. Written by `../gen/gen_top.py`; don't edit them by hand.

## Values, and why
| Where | Value | Reason |
|---|---|---|
| Main switch, on | 120 kΩ to the gate, 100 nF drain to gate | Fills the 2200 µF at about 2 to 3 A |
| Main switch, off | 4.7 kΩ and a BAT54 past the 120 kΩ | Off in 8 to 13 ms [S]. Without the BAT54: 100 ms |
| Main switch, 2 × 1 µF gate to source | | Without them a pack that snaps on pulls the switch on through the 100 nF: 114 A [S] |
| Supply switch | The same with 22 kΩ, no 1 µF | Rail up in 2.4 to 3.4 ms [S] |
| Both, 220 kΩ gate to source | | Switch stays off if the BAT54 is open |
| SMCJ20A at each pack | | **Added.** A pack wired the wrong way round would put −16.8 V on the LTC4414, which takes −14 V. The clamp blows the fuse instead |
| BAT54 from 9 V to its input | | **Added.** The regulator's output may stand only 0.3 V above its input [V] |
| 5 V feedback and reading | 0.1 % resistors | 4.80-5.13 V [C]. With 1 % a good rail could read outside 4.7-5.3 V. The converter must also be corrected with the chip's own reference value |
| 9 V feedback | 120 kΩ / 18 kΩ | 9.1 V, 8.7-9.5 V [C] |

PWR_BTN and SW_GATE carry up to 16.8 V; the button carries 3.6 mA.

## Simulated
ngspice, from KiCad's own netlist. The models are our own fits to the makers' sheets; threshold of the transistors ±0.5 V. Pack 60 mΩ, lead and fuse 15 mΩ and 1 µH [A]. Junction from the sheet's thermal curves.

| Case | Result | Limit |
|---|---|---|
| Main switch on, 10.5-16.8 V | at most 3.1 A; 0.33 J; junction +12 K; full after 40 to 97 ms | 8 A, +40 K |
| 3.3 V rising | 480 µs per volt at the fastest | 30 µs per volt (FRAM) |
| Main switch off under 8 A | off in 8 to 13 ms, +1.4 K | 50 ms |
| Motor rail after the permission | 95 % in 2.4 to 3.4 ms, at most 3.8 A | 10 ms |
| Supply switch, on or off under 8 A | +17 K | +40 K |
| Rail to half, healthy | 325 ms; 261 and 390 ms with the capacitor at −20 and +20 %. With the bleeder 1 % high too, about 394 ms [C] | 118-391 ms |
| Rail to half, 0.1 A leak, capacitor +20 % | 37 ms at 14.4 V, 43 ms at 16.8 V | 60 ms |
| Pack pulled under 8 A, and put back | 3.3 V stays at 3.30, 5 V at 4.95 V; 2200 µF at least 10.4 V | 3.1 V, 4.7 V |
| Fuller pack put back (4 to 6 V higher) | 43 to 55 A for a moment | 330 A, one pulse |
| Pack shorted at its plate | 27 A back through its transistor; 3.3 V stays | 330 A |
| Pack shorted on the board, at the terminal | **319 A for a few µs: at the limit,** so no promise | 330 A |
| Pack the wrong way round | −2.6 V at the LTC4414 | −14 V |
| One regulator taken out | The others stay. Without 5 V both 3.3 V go too | |
| 3.3 V above 5 V while all falls | 0.04 V; 3.3 V if 5 V is shorted | 20 V |

`power.py plant` plants 11 faults, at least one per closing test. Each makes its test fail.

**Shorted is not the same as missing.** A short on **one** 3.3 V pulls 5 V down to about 2 V, and the other 3.3 V with it: both chips go off, the motor stands. For the bench test "each 3.3 V taken away" open the rail, don't short it.

**The only pack taken off and put back with the button on:**
| Off for | 2200 µF | Surge | 3.3 V |
|---|---|---|---|
| 50 ms | 11.7 V | 42 A | stays |
| 100 ms | 6.7 V | 88 A | stays |
| 150 ms | 2.2 V | 20 A | dips to about 2.1 V, not to 0 |
| 200 ms and more | under 2 V | 3 A | 0 V, a clean start |

At about 150 ms the FPGA doesn't get the 200 µs at 0 V its sheet asks for. The start tests must cope with that.

## Load on the small rails
| On 5 V | Largest, mA |
|---|---|
| Two lights, HFBR-1414 | 120 [A: 60 each; sheet 7 sets it] |
| Two receivers | 16 [V] |
| Encoder | 16 [V] |
| 5 V logic with 3.3 V at its inputs | about 15 [C] |
| Sounder's amplifier, small amplifiers | about 6 [A] |
| FPGA, its clock and buffer | about 27 [A] |
| Microcontroller, its clock, memory, buffer | about 27 [A] |
| **Sum** | **about 230; typical 150** |

9 V: about 10 mA, 0.08 W.

**The 5 V regulator gets hot:** at 16.8 V and 230 mA it takes 2.7 W, +76 K at 28 K/W [V]. Its sheet allows 125 °C. **With 60 °C in the box 5 V may give at most 195 mA** [C]. So the two lights together may take about 85 mA, or the board needs more copper than the sheet's test board. Sheet 7 and the layout have to meet this.
Series resistors ahead of the regulator were drawn and taken out again: with 5 V shorted they would get about 25 W, while the regulator protects itself.

## One regulator passing its input on
**5 V at up to 16.8 V**
| Part on 5 V | Takes | Then |
|---|---|---|
| Both TPS7A4533 | 20 V | Hold; 3.3 V stays. About 0.6 W each |
| INA180A2 | 6 V | Destroyed; its output can put up to 9 V behind the divider, through 5.5 kΩ, on the microcontroller's pin |
| SN74HCT08, SN74AHCT14, TLV9001, receivers | 7 V | Destroyed |
| Encoder | made for 4.5 to 5.5 V | Destroyed |
| Lights | their series resistor sets the current | About 5 times the current |
| V5_SENSE | | 2.8 V: read, safe for the pin |

Through 1 kΩ then come up to (16.8 − 3.6) V / 1 kΩ = 13 mA per line; the microcontroller's sheet allows 5 mA per pin at most.

**One 3.3 V at 5.1 V**
| Part | Takes |
|---|---|
| Microcontroller | 4.0 V: destroyed, possibly |
| FPGA | 3.75 V: destroyed, possibly |
| FRAM | 5.0 V: just above it |
| Clocks | made for up to 3.6 V |
| SN74LVC541A | 6.5 V: holds |

- **FPGA's rail high:** the microcontroller's 5 V tolerant pins take it while it has its own supply.
- **Microcontroller's rail high:** up to 5.1 V reach the FPGA's inputs, above their 3.75 V. **The 1 kΩ limits the current only where the pin has a clamp, and the FPGA has clamps on its bottom side only.** So on other pins it does not protect the FPGA.

## Main switch bridged: what stays on
Everything behind it: 9 V, 5 V, both 3.3 V, both chips, the lights, all readings. The pump goes on answering rewards. The motor rail still follows the motor permission. **The power button does nothing.** Text for staff: "The pump doesn't go off: take **both** packs off their plates."
After that the 2200 µF hold the supplies up for about 0.15 s.

## Voltage on every part at 16.8 V
Transistors, diodes and circuits. All capacitors and resistors are in `../gen/check_power.py --table`; the nearest is 16.8 V on the 35 V capacitors, and 60 of 125 mW on the two 4.7 kΩ. The Zeners at the gates conduct there on purpose, at under 1 mA.

| Part | What | V | Limit |
|---|---|---|---|
| D101 | SMCJ20A, stand-off, PACK_A | 16.8 | 20 (stand-off voltage) |
| D102 | SMCJ20A, stand-off, PACK_B | 16.8 | 20 (stand-off voltage) |
| D103 | BAT54, reverse, GATE_MAIN | 16.8 | 30 (reverse voltage) |
| D105 | BAT54, reverse, GATE_SW | 16.8 | 30 (reverse voltage) |
| D107 | SMCJ20A, stand-off, VMOT | 16.8 | 20 (stand-off voltage) |
| Q101 | SQM120P04-04L, drain to source, PACK_A | 16.8 | 40 (abs. max) |
| Q101 | SQM120P04-04L, gate to source, GATE_A | 9 | 20 (abs. max; Zener 12 V, LTC4414 9 V) |
| Q102 | SQM120P04-04L, drain to source, PACK_B | 16.8 | 40 (abs. max) |
| Q102 | SQM120P04-04L, gate to source, GATE_B | 9 | 20 (abs. max; Zener 12 V, LTC4414 9 V) |
| Q103 | SQM120P04-04L, drain to source, VBUS | 16.8 | 40 (abs. max) |
| Q103 | SQM120P04-04L, gate to source, GATE_MAIN | 12.6 | 20 (abs. max; Zener 12 V, LTC4414 9 V) |
| Q104 | SQM120P04-04L, drain to source, VMOT_SW | 16.8 | 40 (abs. max) |
| Q104 | SQM120P04-04L, gate to source, GATE_SW | 12.6 | 20 (abs. max; Zener 12 V, LTC4414 9 V) |
| U101 | LTC4414, VIN, PACK_A | 16.8 | 36 (in use; 40 abs. max) |
| U101, U102 | LTC4414, SENSE, VPACKS | 16.8 | 36 (in use; 40 abs. max) |
| U102 | LTC4414, VIN, PACK_B | 16.8 | 36 (in use; 40 abs. max) |
| U103 | INA180A2, inputs, VMOT_SW | 16.8 | 26 (abs. max) |
| U103 | INA180A2, supply, +5V | 5.13 | 5.5 (in use; 6 abs. max) |
| D201 | BAT54, reverse, VBUS | 16.8 | 30 (reverse voltage) |
| U201 | TPS7A4501, input, VBUS | 16.8 | 20 (abs. max) |
| U201 | TPS7A4501, input to output, VBUS | 16.8 | 20 (abs. max) |
| U201 | TPS7A4501, ~SHDN, VBUS | 16.8 | 20 (abs. max) |
| U202 | TPS7A4901, input, VBUS | 16.8 | 35 (in use; 36 abs. max) |
| U202 | TPS7A4901, EN, VBUS | 16.8 | 35 (in use) |
| U202 | TPS7A4901, output, +9V | 9.5 | 33 (abs. max) |
| U203, U204 | TPS7A4533, input, +5V | 5.13 | 20 (abs. max) |
| U203, U204 | TPS7A4533, ~SHDN, +5V | 5.13 | 20 (abs. max) |

**The rail clamp and the INA180 don't fit together in one case.** The clamp conducts from 22.2-24.5 V and reaches 32.4 V at 46 A; the INA180's inputs take 26 V. That matters only if the motor pushes amperes back into a full rail while the supply switch is open. The coils' own energy lifts the 470 µF to about 18.6 V [C].
