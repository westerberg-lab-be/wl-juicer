# Sheet 3: phase drive, used twice

Task 4 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [S] simulated with `../sim/phase.py` from KiCad's own netlist, [V] read in the maker's sheet, [C] calculated, [A] assumed.

Sheets: `3a-phase-a.kicad_sch`, `3b-phase-b.kicad_sch`. One generator, `../gen/gen_sheet3.py`, makes both; only the letter in the net names differs. The motor plug is drawn on 3a and carries both phases.

## Values, and why
| Where | Value | Reason |
|---|---|---|
| Fuse and holder | Littelfuse 0287005.PXCN in Keystone 3557-2, between the low-side bridge and the 1 Ω's terminal | It changes no current by more than 0.1 A [S] |
| Offset resistor for the run | **2.1 kΩ, 1 %, behind a BAT54** | Not smaller, because `START_5V` feeds both phases, see below. Gives 2.60 A at 25 °C, against 2.53 A in 3.4 [S]. Trim at build: a smaller resistor lowers the current |
| Low-side gate and pass gate pull-up, 1 kΩ | 1210, 0.5 W | Up to 0.27 W and 0.09 W |
| 10 kΩ at each driver input | | 0.28 mA into a driver without supply; the rail then stands at 0.46 V [S] |
| Sense resistors | 2 × 0.10 Ω in series, WSR5R1000FEA | 0.20 Ω as before, so the limiter is unchanged; five times the rating. **For the layout:** base resistor and amplifier tap the upper pad of the first, the MMBT3904's emitter the lower pad of the second |
| Hold transistor and its driver | BSS138, both | With 9 V rising the pass gate reaches 1.15 V [S]; no 2N7002 here |
| Reading | gain 3, then 10 kΩ / 12 kΩ and 100 nF | **0.327 V per ampere, up to about 8 A,** at most 2.86 V; time constant 0.55 ms |
| 1 kΩ and BAT54 at the amplifier's input | | The sense node swings below ground; the input sees −0.06 V [S] |
| Link across the pass transistor | not fitted | The fallback with resistors alone. **With it there is no current limit, and "run" no longer stops the current** |

**`LEG` high puts that coil end to ground,** low puts it to the motor rail: the driver doesn't invert, the bridge does.

**`START_5V` feeds both phases:** at most 3.95 mA in all [C, with the output's typical drop]. The SN74HCT08 of sheet 4 is specified at 4 mA. With 1.8 kΩ it was 4.2 mA; a trim below 2.1 kΩ goes over 4 mA again.

**On the heat bracket, insulated: the IXTH75N10L2 and the IRLZ44N.** The tab of both is the drain. The four IRLZ44N drains are the four coil ends: one bare tab shorts a phase.

## Simulated
Makers' models of MMBT3904, IRF4905 and IRLZ44N; our own fit for the IXTH75N10L2. Fuse with holder 40 mΩ, leads of the 1 Ω 0.5 µH [A]; each sense resistor with the 5 nH its sheet gives at most [V].

| Case | Result | Limit or section 3.4 |
|---|---|---|
| Start, 56 corners | 2.89-3.80 A at the end of a step, mean 1.17-3.27; coil peak 4.1, sense peak 5.1 A | 2.9-3.8; 1.2-3.2; 4.1; 5.2 |
| Run, 56 corners | 2.20-2.85 A, mean 1.34-2.63; coil peak 3.4, sense peak **3.8 A** | 2.1-2.8; 1.3-2.6; 3.4; 3.5 |
| Standing current, start, 5 / 25 / 45 / 60 °C | 3.75 / 3.56 / 3.36 / 3.22 A | 3.71 / 3.51 / 3.32 / 3.17 |
| Standing current, run | 2.80 / 2.60 / 2.40 / 2.25 A | 2.73 / 2.53 / 2.33 / 2.17 |
| Cold start with tolerances, also braking | 4.6 A for a moment in the sense resistors; the microcontroller sees 4.0 A | 6.0 A |
| Phase margin of the limiter | 71° at the start, 76° in the run; 64° with 1.4 × the pass transistor's capacitance | 60° |
| The same with 2 × the capacitance | **56°** at the start, 62° in the run | see below |
| Leg test, healthy | 0.000 A | 0.2 A |
| Leg test, pass transistor shorted | 5.6 A at 10.5 V to 9.1 A at 16.8 V; 0 A once both legs are high | above 2 A |
| 9 V up first, motor rail there | pass gate 1.15 V | 2 V |
| 0.1 Ω more in the fuse's contact, 10.5 V | mean current 1.26 → 1.23 A | |

**Sense peak of the run.** 3.4 says 3.5 A. **It is about 3.8 A, and up to 4.8 A with every spread** (twice the pass transistor's capacitance and the limiter's own spread; independent review [S]). One corner of the 56 goes there for 1.7 µs at the start of a step: 10.5 V, coil of 1.44 mH and 0.6 Ω, box at 5 °C. All others stay below 3.3 A. The start setting reaches 5.1 A, and the firmware stops at 6.0 A, so nothing comes near a limit. With 1.8 kΩ this corner gave 3.3 A.

**Phase margin.** 3.4 gives 88° at 25 kHz. That was with little voltage across the pass transistor; with 8 V there the loop is faster, 81 to 124 kHz, and the margin smaller. Without the damping parts it is −55°: they must be fitted. Doubling the capacitance is a guess to cover the missing maker's model; 56° is still well damped.

### A fuse contact that opens and closes
Open for 1 ms, or bouncing for 5 ms; also with the load pushing the motor.

| | Largest | Limit |
|---|---|---|
| Coil ends, bridge | 17.5 V | 55 V |
| Drain of the pass transistor | 31 V | 100 V |
| Bridge gates | 12.1 V | 16 V |
| Pass gate | 15.5 V | 20 V |
| Coil | 6.1 A, the same as in ordinary braking | |
| **Sense resistors** | 7.2 A, above 6.0 A for less than 1 µs in all | at most 5 µs above 6.0 A |
| What the microcontroller sees | 3.3 A | 6.0 A |

While the contact is open the limiter reads no current and turns the pass gate fully on. On closing it needs a fraction of a microsecond to take it back. The 6.0 A are the level at which the firmware stops the pump; it can't see this, and no part comes near a limit.

### Pass transistor shorted, legs apart
| Pack | Current [S] | 7.1 [C] | Of the fuse's 5 A | 1 Ω | Each sense resistor |
|---|---|---|---|---|---|
| 10.5 V | 5.6 A | 5.8 | 113 % | 32 W | 3.2 W |
| 12 V | 6.5 A | 6.7 | 129 % | 42 W | 4.2 W |
| 14.4 V | 7.8 A | 8.1 | 156 % | 61 W | 6.1 W |
| 16.8 V | 9.1 A | 9.4 | 182 % | 83 W | 8.3 W |

**What the sense resistors bear.** They are now WSR5R1000FEA: 0.10 Ω, 5 W, two in series. The sheet promises 15 W for 5 s, and 5 W without end **only while the board holds their terminals at 120 °C or below** [V]. In a box at 60 °C it won't do that at these loads.

| Pack | Each | Against the sheet |
|---|---|---|
| 10.5 and 12 V | 3.2 and 4.2 W | **Not safe without end either:** they head for about 280 and 345 °C [C, 68 K/W, 60 °C]. They bear 275 °C, and solder melts at 217 °C |
| 14.4 V | 6.1 W | Above 5 W, far below 15 W. The energy of 15 W for 5 s is reached after 12 s [C] |
| 16.8 V | 8.3 W; 8.8 W by 7.1 | The same energy, 75 J, is used up after about 9 s [C] |

- **The faults that a chip ends within 0.5 s don't hurt them.** If nobody ends it, which takes three faults, the fuse may need up to 50 s from about 14.8 V on (160 % [V]), **up to 10 minutes at 14.4 V** (the sheet promises that from 135 %), perhaps longer at 12 V, which gives 129 %, and at 10.5 V it may never open. Then a resistor or its solder may go first, and fire can't be excluded.
- If one opens, the current stops there. The sense node then rises to the motor rail: the MMBT3904 and its 100 Ω burn, up to 11 mA reach the TLV9001's input through 1 kΩ (sheet: 10 mA). **The microcontroller's pin stays at 2.9 V at most,** behind amplifier and divider [C].

**Before:** two WSL2512, 0.40 Ω, 1 W, in parallel, each with the same heat. In a box at 60 °C with `START_5V` lost they came to about 173 °C, against 170 °C; and at 8.8 W they would have passed 170 °C in about a second [C].

## Heat
Largest means in the 56 corners [S], unless marked.

| Part | Running | Bears |
|---|---|---|
| IXTH75N10L2 | 28 W start, 26 W run; peak 42 W; 30 W braking | on the bracket, 3.6 |
| IRLZ44N, two of a phase together | 3.1 W; 10 W braking, for a ramp | on the bracket |
| IRF4905, two together | about 0.4 W; 1.4 W braking | on the board, 62 K/W |
| 1 Ω | 7.3 W; 12.6 W at the start setting | 50 W on a large plate |
| Each sense resistor | 0.73 W; 1.26 W at the start setting | 5 W, 3 W for the same case without heat spreader |
| Fuse | 0.19 W; 0.33 W | |
| 33 Ω | 0.35 W; **up to 2.2 W if the damping capacitor is shorted** [S, by the review] | 2 W |
| 1 kΩ at a low-side gate | 0.08 W; 0.27 W at most [C] | 0.5 W |
| 1 kΩ at a high-side gate | 0.011 W | 0.125 W |
| 1 kΩ at the pass gate | 0.03 W; 0.09 W whenever the motor is off [C] | 0.5 W |
| 47 Ω, driver, amplifier, small transistors | below 0.05 W each [C] | |

**If `START_5V` is lost, the start current holds for as long as the motor turns.** In a box at 60 °C the limiter then gives about 3.1 A, 0.96 W in each sense resistor: **about 125 °C, against 275 °C** [C, with the 68 K/W of the smaller WSR3 in the same case, on about 7 cm² of copper for each resistor, not shared]. The WSR3's sheet says "1050 sq. mil. circuit traces"; literally that is 0.68 mm², less than the pad. That it means 1.05 square inches, 6.8 cm², is our reading [A]. If the two shared one such area, it would be about 190 °C [C]. So one fault costs nothing.

**Damping capacitor shorted:** the 33 Ω gets up to 2.2 W, rated 2 W at 70 °C (RC2512FK-7W33RL), while the drive goes on and nothing reports it. If it then opens, only the damping is gone.

**For the layout:**
- **About 7 cm² of copper for each of the four sense resistors, not shared.** In the placement trial it fits on the board as it is, if one outer layer around them is kept for it: 10.3 to 11.0 cm² each within 25 mm, clear of through-hole parts. Without the strip under the heat bracket's foot, which may not be free, about 1 cm² less [review 11]. Parts on that layer or tracks through it take their share off.
- Nothing that burns near them: no plug, no cable, no electrolytic capacitor. The trial keeps plugs, fuse holders, headers and electrolytic capacitors at least 10 mm away; `place.py` checks both.
- **The high-side bridge transistors and the 33 Ω at least 3 mm from a sense resistor.** They stood 0.5 mm away until review 11; `place.py` now keeps and checks the 3 mm. More is better: this is the hottest place on the board.
- The fuse holders now stand beside the terminals of the 1 Ω resistors. Board material of flame class V-0.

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
