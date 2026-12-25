# Sheet 3: phase drive, used twice

Task 4 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [S] simulated with `../sim/phase.py` from KiCad's own netlist, [V] read in the maker's sheet, [C] calculated, [A] assumed.

Sheets: `3a-phase-a.kicad_sch`, `3b-phase-b.kicad_sch`. One generator, `../gen/gen_sheet3.py`, makes both; only the letter in the net names differs. The motor plug is drawn on 3a and carries both phases.

## Values, and why
| Where | Value | Reason |
|---|---|---|
| Fuse and holder | Littelfuse 0287005.PXCN in Keystone 3557-2, between the low-side bridge and the 1 Ω's terminal | It changes no current by more than 0.1 A [S] |
| Offset resistor for the run | **1.8 kΩ, 1 %, behind a BAT54** | The specification's 2.15 kΩ leaves out the diode's drop. Gives 2.46 A at 25 °C, against 2.53 A in 3.4 [S]. Trim at build: a smaller resistor lowers the current |
| Low-side gate and pass gate pull-up, 1 kΩ | 1210, 0.5 W | Up to 0.27 W and 0.09 W |
| 10 kΩ at each driver input | | 0.28 mA into a driver without supply; the rail then stands at 0.46 V [S] |
| Hold transistor and its driver | BSS138, both | With 9 V rising the pass gate reaches 1.15 V [S]; no 2N7002 here |
| Reading | gain 3, then 10 kΩ / 12 kΩ and 100 nF | **0.327 V per ampere, up to about 8 A,** at most 2.86 V; time constant 0.55 ms |
| 1 kΩ and BAT54 at the amplifier's input | | The sense node swings below ground; the input sees −0.06 V [S] |
| Link across the pass transistor | not fitted | The fallback with resistors alone. **With it there is no current limit, and "run" no longer stops the current** |

**`LEG` high puts that coil end to ground,** low puts it to the motor rail: the driver doesn't invert, the bridge does.

**`START_5V` feeds both phases:** about 2 mA each, 4.2 mA in all [C]. The SN74HCT08 of sheet 4 is specified at 4 mA; its output drops slightly more, which the trim covers.

**On the heat bracket, insulated: the IXTH75N10L2 and the IRLZ44N.** The tab of both is the drain. The four IRLZ44N drains are the four coil ends: one bare tab shorts a phase.

## Simulated
Makers' models of MMBT3904, IRF4905 and IRLZ44N; our own fit for the IXTH75N10L2. Fuse with holder 40 mΩ, leads of the 1 Ω 0.5 µH [A].

| Case | Result | Limit or section 3.4 |
|---|---|---|
| Start, 56 corners | 2.89-3.80 A at the end of a step, mean 1.17-3.27; coil peak 4.1, sense peak 5.1 A | 2.9-3.8; 1.2-3.2; 4.1; 5.2 |
| Run, 56 corners | 2.05-2.71 A, mean 1.32-2.53; coil peak 3.3, sense peak 3.4 A | 2.1-2.8; 1.3-2.6; 3.4; 3.5 |
| Standing current, start, 5 / 25 / 45 / 60 °C | 3.75 / 3.56 / 3.36 / 3.22 A | 3.71 / 3.51 / 3.32 / 3.17 |
| Standing current, run | 2.66 / 2.46 / 2.25 / 2.10 A | 2.73 / 2.53 / 2.33 / 2.17 |
| Cold start with tolerances, also braking | 4.7 A for a moment in the sense resistors; the microcontroller sees 4.0 A | 6.0 A |
| Phase margin of the limiter | 69° at the start, 75° in the run; 62° with 1.4 × the pass transistor's capacitance | 60° |
| The same with 2 × the capacitance | **55°** at the start, 62° in the run | see below |
| Leg test, healthy | 0.000 A | 0.2 A |
| Leg test, pass transistor shorted | 5.6 A at 10.5 V to 9.1 A at 16.8 V; 0 A once both legs are high | above 2 A |
| 9 V up first, motor rail there | pass gate 1.15 V | 2 V |
| 0.1 Ω more in the fuse's contact, 10.5 V | mean current 1.26 → 1.23 A | |

**Phase margin.** 3.4 gives 88° at 25 kHz. That was with little voltage across the pass transistor; with 8 V there the loop is faster, 81 to 126 kHz, and the margin smaller. Without the damping parts it is −55°: they must be fitted. Doubling the capacitance is a guess to cover the missing maker's model; 55° is still well damped.

### A fuse contact that opens and closes
Open for 1 ms, or bouncing for 5 ms; also with the load pushing the motor.

| | Largest | Limit |
|---|---|---|
| Coil ends, bridge | 17.5 V | 55 V |
| Drain of the pass transistor | 31 V | 100 V |
| Bridge gates | 12.1 V | 16 V |
| Pass gate | 15.5 V | 20 V |
| Coil | 6.1 A, the same as in ordinary braking | |
| **Sense resistors** | **7.5 A, but above 6.0 A for less than 1 µs in all** | plan: 6.0 A |
| What the microcontroller sees | 3.3 A | 6.0 A |

While the contact is open the limiter reads no current and turns the pass gate fully on. On closing it needs a fraction of a microsecond to take it back. **So the plan's "below 6.0 A" isn't met to the letter;** the firmware can't see it, and no part comes near a limit.

### Pass transistor shorted, legs apart
| Pack | Current [S] | 7.1 [C] | Of the fuse's 5 A | 1 Ω | Each sense resistor |
|---|---|---|---|---|---|
| 10.5 V | 5.6 A | 5.8 | 113 % | 32 W | 3.2 W |
| 12 V | 6.5 A | 6.7 | 129 % | 42 W | 4.2 W |
| 14.4 V | 7.8 A | 8.1 | 156 % | 61 W | 6.1 W |
| 16.8 V | 9.1 A | 9.4 | 182 % | 83 W | 8.3 W |

**What the sense resistors bear: not 50 s. Calculated, not measured.** The sheet gives 0.85 W at 0.4 Ω, falling to zero from 70 to 170 °C, so about 118 K/W; and a weight of 64 mg, so about 0.03 J/K [A: 0.42 J/gK], or 0.08 with some of the board [A]. From 60 °C:

| Heat | 170 °C, the sheet's limit | 217 °C, solder melts | It would end at |
|---|---|---|---|
| 8.8 W | after 0.4 to 1.1 s | after 0.5 to 1.6 s | about 1100 °C |
| 4.2 W, 12 V | 0.8 to 2.4 s | 1.2 to 3.6 s | about 550 °C |
| 3.2 W, 10.5 V | 1.1 to 3.3 s | 1.7 to 5.1 s | about 440 °C |

- **They most likely fail before the 5 A fuse opens, at every pack voltage.** If the `short` guard or the FPGA's 0.5 s ends the fault, they stay whole or nearly so.
- When one opens, the other takes four times its heat and follows. Then the sense node rises to the motor rail: the MMBT3904 and its 100 Ω burn, up to 11 mA reach the TLV9001's input through 1 kΩ (sheet: 10 mA). **The microcontroller's pin stays at 2.9 V at most,** behind amplifier and divider [C].
- It takes the three faults of section 8. The board then needs repair, and it can char: keep other parts away from the sense resistors.

## Heat
Largest means in the 56 corners [S], unless marked.

| Part | Running | Bears |
|---|---|---|
| IXTH75N10L2 | 28 W start, 25 W run; peak 42 W; 30 W braking | on the bracket, 3.6 |
| IRLZ44N, two of a phase together | 3.1 W; 10 W braking, for a ramp | on the bracket |
| IRF4905, two together | about 0.4 W; 1.4 W braking | on the board, 62 K/W |
| 1 Ω | 6.6 W; 12.6 W at the start setting | 50 W on a large plate |
| Each sense resistor | 0.66 W; **1.26 W at the start setting,** 25 ms at a time | 0.85 W |
| Fuse | 0.17 W; 0.33 W | |
| 33 Ω | 0.35 W | 1 W |
| 1 kΩ at a low-side gate | 0.08 W; 0.27 W at most [C] | 0.5 W |
| 1 kΩ at a high-side gate | 0.011 W | 0.125 W |
| 1 kΩ at the pass gate | 0.03 W; 0.09 W whenever the motor is off [C] | 0.5 W |
| 47 Ω, driver, amplifier, small transistors | below 0.05 W each [C] | |

**If `START_5V` is lost, the start current holds for as long as the motor turns.** The 1.26 W belong to a limiter at 5 °C. In a box at 60 °C the limiter gives about 3.1 A, 0.96 W in each sense resistor: about 173 °C if it went on without end, against 170 °C [C]. So it stays the safe state the signal list calls it.

## Voltage on every part
Rail at 24.5 V, the clamp's top; the resistors are in `../gen/check_phase.py --table`.

| Part | What | V | Limit |
|---|---|---|---|
| IRF4905 | drain to source / gate to source | 24.5 / 12.6 | 55 / 20 |
| IRLZ44N | drain to source / gate to source | 25.5 / 12.6 | 55 / **16** |
| IXTH75N10L2 | drain to source / gate to source | 31 / 15.5 | 100 / 20 |
| TC4427A | supply, 18 V Zener | 18.9 | 22 |
| MMBT3904 / BSS138 | | 9.5 | 40 / 50, gate 20 |
| TLV9001 | supply | 5.13 | 5.5 |
| Capacitors of 2.2 µF / 1 µF / 100 nF | | 25.5 / 18.9 / 5.1 | 100 / 50 / 50 |

## Not drawn, not covered
- **The "unfitted op-amp loop" of section 3.2:** there is no design for it anywhere, so no footprints for it.
- The real layout, the real coil's iron loss, a maker's model of the pass transistor. The lead lengths and the holder's contact are assumed.
