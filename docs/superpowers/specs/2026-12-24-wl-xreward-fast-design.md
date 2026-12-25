# wl-xreward fast pump: design specification

> **ON PAPER ONLY, 2026-12-24. Nothing here is built or measured. Not for use with an animal.** No part and no board
> has been ordered under this document, and no circuit is drawn yet.
>
> **Relation to the slow design.** This is a second pump design for the same task: about 1 mL a second instead of about 0.17. The
> slow design ([`2026-09-12-wl-juicer-design.md`](2026-09-12-wl-juicer-design.md), board in `hardware/juicer/`) is complete and
> routed. It is **parked as the fallback** and not ordered. "Today's", "the present" box, board or pump below mean the slow design.
>
> **Still needed before an animal:** a built and tested pump, the weighing of its doses, and the owner's signature under a new welfare
> review. Its draft is [`docs/animal-welfare-review-fast.md`](../../animal-welfare-review-fast.md), **not signed**.

**Other documents**
- [`docs/fast-interface.md`](../../fast-interface.md): what the other projects see and rely on (light, requests, status line, settling).
- [`../plans/2026-12-24-fast-schematic.md`](../plans/2026-12-24-fast-schematic.md): the work plan made from section 15.
- [`hardware/fast/`](../../../hardware/fast/README.md): the scripts behind the figures, the floor plan, the shaft parts and the measuring guide.

**Marks.** Every figure keeps the label of where it comes from.

| Mark | Meaning |
|---|---|
| **[V]** | Read in the maker's document |
| **[V2]** | Second-hand. For the pump head: a third party's copy of the maker's manual, "p." = its page |
| **[R]** | This repository |
| **[S]** | Simulated; the script is in `hardware/fast/` |
| **[C]** | Calculated |
| **[A]** | Assumed |
| **[O]** | Decided by the owner |
| **[K]** | Ruled by the session that coordinates the work, not by the owner |
| **[10a]**, **[10b]**, **[10c]** | The independent reviews of the concept, of the first draft and of the desk work after it. They are working papers and not in this repository |

"I" is the author of the draft, a Claude session. The makers' sheets and models are licensed and not in this repository.
**Prices and stock** were read on 2026-12-24. Single prices are left out here; section 13 keeps the totals the owner was told.

## 0. How the draft changed

For readers who want the reasons. "9y" is the concept study before this specification.

**Against the study and the first review**

| Point | 10a or the ruling | Here, and why |
|---|---|---|
| **Moment of confirmation** | 1 step before the target | **When the last step has been issued and the shaft is at 49.5 steps or more.** One step early is where the rotor rests between its last two steps, so ringing decides the moment: a single dose's dark spread over 72-82 ms. Halfway through the last step the shaft moves fast: 80-83 ms [S] |
| **Over-current cut** | 7.5 A per phase | **6.0 A.** With the 1 Ω resistor a shorted pass transistor gives only 5.5 A at 10.5 V, 6.4 A at 12 V and 7.7 A at 14.4 V [C], so 7.5 A would miss it on a low pack. Normal peaks reach 5.3 A, far shorter than 0.5 ms [S] |
| **Fallback speed 200 rpm** | "then 200 rpm" | Only **with the rest after 14 doses.** With 16, the motor stays on for up to 2.06 s, against a cut-off that may act at 2.09 s [S] |
| **Two current levels** | Two sense resistors named, no way to switch | One 0.20 Ω resistor; a small offset current into the transistor's base lowers the limit for running (3.3) |
| **Bay 115 mm, board about 135 mm** | - | **Pump turned by 90°**: tube in at the rear, out at the front, no sharp bend (9) |
| **30 ms dark / 18 ms light "closes" the kiosk's gap** | 30 + 18 + 30 = 78 | Not by that sum: a single dose is dark for up to 84 ms. The rule "60 ms after more than 30 ms of light" closes it: 60 + 18 = 78 ms, when the dose is all but finished |

**Against the review of the first draft (10b): all findings are worked in.** Where I did it differently:
| Finding | Here, and why |
|---|---|
| B1: countersunk motor screws | **No motor screw lies under the head at all.** The motor stands on a 20 mm block and is screwed from its own side; only two flush screws join wall and block |
| B1: tongue tip 10.5 mm "beyond the plate's motor side" | The drawing doesn't give that plate's thickness (scaled: about 1 mm). With our 3 mm wall the literal reading would put the tongue 2 mm less deep than drawn. The tip is set so that it fits **both** readings (9.1) |
| B4: after a restart, `limit` starts from the stored doses | **The review's first way** (changed 2026-12-24). The owner wants no wait after a power cut, so the doses of the last minute are handed to the FPGA and count as if just given (5.3) |
| B5: long timer 25 s | Yes, but as a **second timer chip**, not a second resistor. The sheet says the time can be wrong while a setting changes |
| B6: resistors on the motor bracket or the floor | On the floor. **The present box no longer fits; the Hammond is now the choice** (9) |
| B9: "wl-sync has no status line" | Corrected by wl-sync: it does. It agrees to no configuration message on the light |
| Section 8: one missing dose locks the box | **One retry after a missing dose, then the lock** (5.2) [O]; an extra dose always does |

**The desk work before the schematic (10c) changed this:**
| Point | Result |
|---|---|
| Damping across the coil | **Required, no longer an option** (3.4). Without it the limiter rings at 11 kHz |
| Low-side bridge gates | **Need a 12 V clamp each.** Without it they would see about 20 V, against the 16 V they may have (3.2) |
| Thermal switch | Read. It may close again just 4 °C below opening, not only at 50 °C (7) |
| Memory | Read. It fits |
| Microcontroller | **STM32G081 (now the 64-pin RBT6) instead of STM32G071:** the G071 has no random-number source |
| Board | Holds: 55 % of the area, against 53 % on today's finished board of the same size (9.4) |
| New | Speaker with a volume knob (3.7) [O] |

**Re-check of 10c: all findings are worked in** (S1-S5, P1-P5, L1-L4, B1-B4). Two differences:
| Finding | Here, and why |
|---|---|
| P1: second equal line that *arrives* 0.9 s later | **Settled by the review's final rule** (5.4; text in `docs/fast-interface.md`, section 6). It uses the new field `up` |
| L1: grooved disc | Yes, **plus a second bearing for the rod.** The block guides it over only 4 mm; the disc's weight would press the tongue sideways and add about 0.03 N·m of friction [C] |

**Second re-check of 10c: N1 to N6 are worked in.** Differences:
| Point | Here |
|---|---|
| N2: delay about 0.1 µs | 0.16-0.24 µs [C]; harmless (3.2) |
| N3: healthy 127-222 ms | 118-391 ms, because I also allow for drivers that draw nothing [C]. The limit of 60 ms stays; from 0.1 A it always catches, at 0.06 A not always |
| N6: "until the microcontroller has seen it" | The link is one-way, so the FPGA can't know that. It clears the bit at the first permission `ready`, which the microcontroller gives only after storing (5.3) |

**Confirmed from 10a:** the memoryless limiter, 1 Ω in series, 9 V gate rail, 3.5 / 2.5 A, 50 ms rest with the 45 ms rule, 2.2 s timer, no hold, extra inputs to the microcontroller, 3.4 s dark.

## 1. Requirements
| # | Requirement | Source |
|---|---|---|
| R1 | 1 mL in at most 1 s; 0.2 mL in about 0.2 s; smallest dose at most 0.08 mL | [O] for a faster pump, [K] for these figures |
| R2 | Pump 114DV; linear drive; no switching converter; 14.4 V packs; FPGA | [O] |
| R3 | A light rise = one quarter turn confirmed at the shaft | [O], peers |
| R4 | At most **20 mL** in any rolling 60 s; a person clears it with a 2 s press. In doses: 20 / weighed dose, rounded down. **Until the weighing 275** | [O] |
| R5 | Largest single reward **10 mL**; the sender keeps it. **Until the weighing 137 doses** | [O] [K] |
| R6 | Doses run on; a stop of 50 ms after each dose is a setting | [O] |
| R7 | One request = one dose; held high = one dose; not ready = refused, counted, never stored | [K] |
| R8 | Every stop empties the queue; dark at least 3.4 s after any fault, stop, disarm, power-up, PRIME or PURGE | [K], wl-sync |
| R9 | No single fault gives more than the table in section 8; software can't start a dose | [K] |
| R10 | PRIME and PURGE: at most **15.7 mL** a press, what 5 m of tube with a 2 mm bore holds. **Until the weighing 216 quarter turns.** Hold buttons and the latching PURGE stay; both active = stop | [O]; "2 mm" read as the bore [K] |
| R11 | Air inside the box at most 45 °C (the head's limit) | [V] |
| R12 | **Rotation clockwise, seen from the head's front:** the maker's advice for low pressure, tube life and low torque (p. 13). Tube holder in the inner position | [V2] [10b] |
| R13 | Adjustable where unsure; no bench test first | [O] |

### 1.1 Volume
The maker's 0.29 mL a turn was measured with Bioprene tube; with Pumpsil it is 10 % less (p. 12) [V2].

| | Until the weighing | Expected after it [C] |
|---|---|---|
| One dose (quarter turn) | **about 0.065 mL** | the weighed value |
| 1 mL | 15 doses (0.98 mL), **0.92-0.93 s**: R1 is met | the same |
| Largest reward | 137 doses (about 8.9 mL) | 153 doses |
| Minute limit | 275 doses (about 17.9 mL) | 306 doses |
| PRIME, per press | 216 quarter turns (about 14.1 mL), 13.0 s | 240 (about 15.7 mL), 14.4 s |

- The present counts give less than the owner's mL figures, so they are safe. They assume the largest likely dose, 0.0725 mL (without the 10 % of Pumpsil): 20, 10 and 15.7 mL divided by it, rounded down.
- **After the weighing the counts are raised to the owner's limits** [O]. The owner sees the weighed figures first.
- **One press fills exactly 5 m of 2 mm tube and leaves nothing in reserve.** Until the weighing it gives about 14.1 mL and doesn't quite fill it. A longer or wider line needs a second press. The chosen pump tube has a 2.4 mm bore: 5 m of that hold 22.6 mL, two presses [C].
- The two FPGA counts are **straps on the board** (steps of 1 dose from 200 to 330), read at power-up, never set by software.
- **Weigh** rewards of 1, 2, 3, 15 and 137 doses with water, once per juicer before the first animal; small ones many times over (1 dose × 100, 2 × 50, 3 × 33), each with the pump at rest in between. **At a tube change it is only looked at, not weighed** [K]: my reading of the owner's "Visual inspection only", not the owner's words. The one weighing stays, because raising the counts rests on it.
- **Calibration** (agreed with wl-xcon): volume = **a + b × N**, a fixed part per reward plus a part per dose. It is weighed **through each rig's own reward path, with the sender's own pacing** (about 70.8 ms on the chair rig, one waiting ahead at the kiosk), and the pacing is stored with the figures.
- **Straps after the weighing:** 20 mL divided by the larger of `b` and `a + b`, rounded down. So neither long runs nor many single doses can pass 20 mL. Largest reward: the largest N with a + b × N at most 10 mL. PRIME: 15.7 mL divided by `b`, rounded down.
- **The limit counts doses when they are accepted.** With a full queue up to 15 more can still be under way from before, so up to 15 more than the count can *come* in one 60 s window: about 19 mL now, **about 21 mL after the weighing** [C]. **Accepted by the owner** ("Accept 21 mL"), against the recommendation to take 15 off the strap: the count stays at the full limit.
- **Direction in the build:** the motor turns clockwise seen from its front shaft end. The maker's step table is for anticlockwise, so it runs backwards.

## 2. Main parts
| Part | Choice | What was read |
|---|---|---|
| Pump head | Watson-Marlow 114DV, 013.5000.00A | 64 × 64 × 42 mm, 0.29 mL/turn with Bioprene, 400 rpm, 45 °C, 0.25 N·m [V, V2]. One maker's brochure calls the 114DV 013.6000.00A [V] |
| Motor, encoder | Same Sky NEMA23-22-02PD-AMT112S | 4.2 A, 0.5 Ω, 1.2 mH, holding torque 170 oz-in = 1.20 N·m; shaft 6.345 mm, 20.6 ±0.5 long, flat 5.84 ±0.13 over 15 mm; encoder 0.2° typical, plug at its side [V] |
| **Shaft adapter, motor block** | Own parts, CNC (9.1) | - |
| Tube | Pumpsil 913.A024.016, **bore 2.4 mm, wall 1.6 mm** | Code [V]; EU 1935/2004 declaration [V2] |
| Pass transistor, 2 | IXTH75N10L2 | Linear use guaranteed, 240 W for 5 s; 0.31 K/W; 150 °C; threshold 2.5-4.5 V [V] |
| Bridge, low side, 4 | IRLZ44NPBF, on the heat bracket | Threshold 1-2 V [R] |
| Bridge, high side, 4 | IRF4905PBF, on the board | 55 V, 0.02 Ω at 10 V, threshold 2-4 V, gate ±20 V, 62 K/W without heat sink [V]: about 0.4 W, 25 K, no heat sink [C] |
| Series resistor, 2 | Vishay RH0501R000FE02, 1 Ω, 50 W | 5 × rated power for 5 s; 71 × 29 × 15.5 mm; 50 W only on a 305 mm square panel [V]. Here 6 W, 24 W with a fault |
| **Sense resistors, 2 × 2** | **WSL2512R4000FEA, 0.40 Ω, 1 W, two in parallel per phase** | Metal strip; derate to 80 % at 0.5 Ω [V]. Load 1.25 W per pair while running, 2.5 W for 25 ms [C]. Replaces CSRN2512, whose maker refuses the download |
| Limiter transistor, 2 | MMBT3904LT1G | Turn-on voltage 0.65-0.85 V at 10 mA, saturated [V]; simulated with onsemi's own model (3.4) |
| FPGA | LCMXO2-1200HC-4TG100C | 64 kbit block memory, own flash, internal oscillator only 5.5 % accurate, outputs off with a weak pull-down when blank [V, 2013 edition] |
| Clock of the FPGA | ECS-2520MV-250-BN, 25 MHz | ±50 ppm all in, 1.6-3.6 V, output can be switched off by pin 1: tie it high [V] |
| **Clock of the microcontroller** | **ECS-2520MV-080-BN, 8 MHz, its own part** | Same sheet, ±50 ppm. Never shared with the FPGA: a shared one would hide its own error. The internal oscillator is off by up to 1.75 % [10c], which could lock a healthy juicer |
| **Current amplifier, 1 per phase** | TLV9002 (two in one case) | Input may go to 0.5 V below ground, beyond that at most 10 mA; offset 0.4 mV typical, 0-5 V supply [V: TLV900x sheet] |
| Microcontroller | **STM32G081RBT6, 64 pins** (pins and stock to be confirmed; none was shown in stock). The count from the signal list is 48: 41 signals between the sheets, among them both "run" inputs, and 7 for memory, clock and programming (`hardware/fast/gen/check_signals.py`). The 64-pin type should have 60 usable [R]. The 48-pin type, STM32G081CBT6, has 44 usable [V]. The placement trial has room for 64 | True random-number generator, two 12-bit analog outputs [V]; same family as the G071, whose sheet says "Random number generator: No" [V]. **Erasing a flash page takes 22-40 ms** (G071 sheet), so nothing is written to flash in use |
| **Memory for the lock and totals** | FM25CL64B-G, 64 kbit FRAM, SPI | **Sheet read** (Cypress rev. G) [V]: 2.7-3.65 V, 20 MHz, no write delay, never busy, 10^14 writes, first access 1 ms after power-up. Supply may not rise or fall faster than 30 µs per volt |
| Hardware timers, **2** | LTC6994CS6-1 | Restart behaviour as needed (7.1); error at most ±3.0 % over temperature, ±0.6 % supply; up to 33.55 s; 2.25-5.5 V [V] |
| Supply switch | SQM120P04-04L, P-channel, 40 V | 4-6 mΩ, gate ±20 V, 0.40 K/W [V]: 0.3 W at 7 A [C] |
| Battery switch | LTC4414 (today's part) | 3-36 V; gate clamp 8-9 V [V] |
| 9 V rail | TPS7A4901 | 3-35 V in, 150 mA [V] |
| 5 V rail | TPS7A4501KTTR (today's part) | 20 V maximum input [R] |
| Thermal switch | 67L075 | **Sheet read** (Sensata 6700 series, 2018) [V]: opens at 75 ±5 °C; closes again **anywhere from 4 °C below that down to 50 °C**; 0.5 A at 48 V, or 1-20 mA at 5 V on gold contacts; 20,000 or 100,000 operations; bounce 3 ms; bracket insulated from the contacts |
| Bridge driver, 2 | TC4427A, one per phase | 4.5-18 V, at most 22 V; switches at 0.8 / 2.4 V, so the FPGA drives it directly [V] |
| Sounder, knob, op-amp | CPT-1495C-300, P16NP103MLB15, TLV9001 | 3.7 |
| Buffer capacitor | EEU-FR1V222B, 2200 µF, 35 V | 16 × 27 mm, 14 mΩ, 3 A ripple at 120 Hz [distributor] |
| CLEAR button | APEM ISR3SAD200, as PRIME | Hole 13.6 mm, at least 20 mm apart [V] |
| Box | **Hammond 1550N** | 240.3 × 240.3 × 96.3 mm inside, 8 screw bosses [V] |
| Packs | SWIT PB-S98S | 100 W, 8 A in total [10a, V2]; 121 × 95 × 59 mm [10b] |

**Packs:** I found no 98 Wh pack with a *published* 12 A from a named maker: Bebob V98 8 A, V98Micro 10 A but another mount, and one unbranded pack claims 13 A [V2]. So PB-S98S stays, with the 3.5 A start.

All sheets named here are now read, except those marked [distributor]. The 67L075 and FM25CL64B sheets came from distributors' copies, because the makers' sites refuse downloads.

## 3. Circuits
### 3.1 Power path
Pack plates → 10 A fuse at each plate → feedthroughs → LTC4414 pair → **main switch** → 2200 µF → **supply switch** → **rail current resistor (5 mΩ) with its own amplifier to the microcontroller** → 470 µF + clamp (24 V class) + 1 kΩ bleeder → motor bridge. The 9 V and 5 V rails branch off **before** the supply switch. **3.3 V is made from 5 V,** so it never exists without 5 V, except for about 3 ms while both fall (7.2).
- **The power button works the main switch** (new, 2026-12-24) [K]: a P-channel transistor of the type of the supply switch, with a slow gate so that the 2200 µF fills gently. The button carries only its gate current. Everything in the box is behind it. The LTC4414's own control input can't do this: the body diodes of its transistors would go on conducting.
- **Two readings:** each pack ahead of the main switch, for the status line; and the voltage at the 2200 µF, for 7.2.

### 3.1.1 Levels between the supplies
Decided 2026-12-24 for the signal list (`hardware/fast/signals.csv`). Parts and limits come from the makers' sheets (plan, task 1).
- **A digital 5 V signal reaches a 3.3 V chip only through a buffer** that runs on 3.3 V, takes 5 V at its input and is specified for its own supply missing.
- **An analog signal reaches it only through a divider.** The pin stays inside its limits at the highest input, 5.25 V from an amplifier, also with the chip unpowered; the current into the pin stays below the sheet's figure.
- **A 3.3 V signal enters 5 V logic only where 2.0 V counts as high.**
- **10 kΩ to ground at the receiving end** of both "run", "permit", both permissions, "latch enable", the supply switch's transistor, light and status. The four bridge lines get none: behind their 10 kΩ in series it would halve the level to 1.65 V, between the driver's 0.8 and 2.4 V. They need none.
- **The test voltage goes in through a diode,** so it can only raise a reading.
### 3.2 Phase drive (twice)
Motor rail → high-side bridge pair → coil → low-side bridge pair → 1 Ω → pass transistor → 0.20 Ω → ground.
- **Series resistors:** they stand on the floor plate; two 2-pole screw terminals on the board take their four wires.
- **Bridge gates:** each leg has one driver output (half a TC4427A, fed from the motor rail) and 1 kΩ to each gate. One signal per leg, so logic can't switch both transistors on; the short overlap while switching goes through the limiter.
- **A 12 V zener from gate to source on all 8 bridge transistors.** The low-side sources swing to -4.4 V at each reversal [S]; with 16.8 V at the gate that makes about 21 V, and the IRLZ44N may have 16 V.
- **Damping across the bridge output: 33 Ω, 1 W + 2.2 µF, 100 V. Must be fitted** (3.4). It loses up to 0.5 W [C].
- **Limiter:** pass gate pulled up to 9 V through 1 kΩ, with 10 Ω at the gate. MMBT3904: collector on that gate node, emitter to ground, base to the top of the sense resistor through 100 Ω.
- **Default off:** a transistor holds each pass gate at 0 V unless "run" from the FPGA **and** "permit" from the 5 V cut-off logic are both present.
- **Reading the sense voltage:** at each reversal the coil current runs backwards for a moment and the top of the sense resistor goes to **-0.6 V** [10c, S]. So nothing but the limiter's base touches this node directly. One **1 kΩ** resistor and a Schottky diode to ground (BAT54) per amplifier input, then the TLV9002, which bears -0.5 V. The diode holds the input at about -0.3 V [C from its sheet: 0.22-0.29 V typical at 0.1-1 mA]. **Comparators and timers only see amplifier outputs.** One half of each TLV9002 serves the microcontroller, the other half the cut-offs. The diode's leakage makes the current read a little low: 0.02 A at 4 µA in a warm box [A]; with 4.7 kΩ it would be 0.09 A.
- **The legs when "run" goes off:**
  1. For **5 ms the legs keep their last state.** One is high and one low, so a shorted pass transistor would still carry current.
  2. Between 4 and 5 ms the microcontroller reads both phases and the rail (5.1).
  3. **Then both legs go high** (high-side transistors off, low-side on). Otherwise a leg at 0 V pulls about 14 mA from the rail through a 12 V clamp and its 1 kΩ, past the sense resistor [10c, S].
  4. Before "run" comes on again, the legs return to their last state, 10 µs earlier.

  Simulated here (`hardware/fast/sim/leg_test.py`, coil at rest, legs apart, read at 4-5 ms):

  | Rail | Healthy, per phase | Pass transistor shorted | Shorted, both legs high at once |
  |---|---|---|---|
  | 10.5 V | 0.00 A | 5.8 A | 0.00 A: **hidden** |
  | 14.4 V | 0.00 A | 8.1 A | 0.00 A: hidden |
  | 16.8 V | 0.00 A | 9.4 A | 0.01 A: hidden |

  The review found 2.1-3.2 A for the short. I don't know what makes the difference; both are far above the limit of 0.2 A. From 6 A the over-current cut may act first: then `trip` instead of `current`, locked either way.
- **10 kΩ in series with each of the four driver inputs,** close to the driver. Its input may be at most 0.3 V above its own supply [V], and that supply is 0 V before the supply switch closes and after a cut-off, while the FPGA holds the inputs high.
  - Current then: at most 0.34 mA per input; it lifts the switched-off rail to 0.45 V [S]. The input still passes the 0.3 V by a diode drop, but at a current too small to harm [A: the maker gives no figure].
  - Delay: 12 pF in the driver [V] plus about 4 pF of wiring [A] gives **0.16-0.24 µs** per edge [C]. A step lasts 1.2 ms, and both transistors of a leg get the same edge, so it changes nothing.
- **The four low-side 1 kΩ resistors: 0.5 W, size 1210** (up to 0.26 W by hand calculation [10c]).
- **Each driver has its own supply:** 47 Ω, 1 µF and an 18 V zener. The rail's 24 V clamp doesn't protect it: 18 V in use, 22 V at most [V].
- **"Off" needs no logic:** the transistor that holds the pass gate at 0 V gets its gate from the **9 V rail** through 10 kΩ. Only "run" and "permit" together pull it down. So the pass gate stays low while 9 V is there and 5 V or 3.3 V isn't yet. **It must be a logic-level type: BSS138LT1G,** threshold 0.85-1.5 V [V]. While 9 V rises, the pass gate then reaches at most 1.2 V; with a type that needs 2.5 V it reaches 2.0 V [S]. The pass transistor may conduct from 2.5 V. No 2N7002 here.
- Links and footprints: a bridge across the pass transistor (fallback "resistors only"), an unfitted op-amp loop.
### 3.3 Start and run current
- **Start 3.5 A:** no offset. The transistor turns on at about 0.70 V, so 0.70 / 0.20.
- **Run 2.5 A:** a 5 V gate feeds the base through 2.15 kΩ and a blocking diode; about 2 mA through 100 Ω adds 0.2 V. (The diode's drop must be allowed for when the resistor is chosen.)
- **It fails safely:** offset lost = 3.5 A, offset stuck on = 2.5 A [S].
- **Move the knobs together:** a 5 A start reaches 5.5-6 A when cold, so the 6.0 A cut must then go to 7.5-8 A.
- **Trim at build:** measure the standing current at both settings, choose the resistor.
### 3.4 Limiter, with the makers' models (Step 10c, ngspice)
| Part | Model used |
|---|---|
| MMBT3904LT1G | **onsemi's own file** (2014). Against its sheet: 0.757 V at 10 mA (0.65-0.85 allowed), current gain 201 (100-300) |
| IRF4905, IRLZ44N | **Infineon's own files** (1996) |
| IXTH75N10L2 | **I found no maker's model;** the maker's site refuses automatic reading. My model, fitted to the sheet, with threshold 2.5-4.4 V, gain ×0.4 and ×2, capacitance ×0.4 and ×2 |

7 corners (10.5-16.8 V, coil ±20 %) × 4 motor phases × limiter at 5 and 60 °C.

| | Start | Run |
|---|---|---|
| Current at the end of a step | 2.9-3.8 A | 2.1-2.8 A |
| Mean over a step, 14.4 V and above | 2.3-3.2 A | 1.8-2.6 A |
| Mean at 10.5-12 V, worst motor phase | from 1.2 A | from 1.3 A |
| Coil peak / sense peak | 4.1 / 5.2 A | 3.4 / 3.5 A |
| Pass transistor, average / peak | 29 / 44 W | 26 / 37 W |
| Low-side bridge pair, average | 3 W | 3 W |

- **The earlier figures hold.** No operating figure moved by more than about 0.1 A, except the run's sense peak, which is lower. With 33 Ω + 2.2 µF instead of the 1 µF used in this table they are the same within 0.1 A.
- **Spread** (turn-on voltage ±28 mV): sense peak 5.5 A at start and 4.5 A in the run, still under the 6.0 A cut.
- **Standing current against temperature:** 3.71 / 3.51 / 3.32 / 3.17 A at 5 / 25 / 45 / 60 °C; run 2.73 / 2.53 / 2.33 / 2.17 A. Slope -10 mA/K. Spread adds about ±0.2 A. The sheet's full range, 0.65-0.85 V, would be about ±0.5 A: **trim each board.**
- **Braking** (motor pushed by its load): coil up to 6.2 A, but only 4.0 A in the sense resistor, so no false cut. The low-side pair then takes up to 12 W, for the 20 ms of a ramp.
- **Gate rail** at 7.5 V, source lead of 40 nH, gate resistors of 220 Ω, no series resistor: no relevant change.

**Correction: the damping network is not optional.** The earlier runs used a calculation method that hides ringing. The loop itself, with the coil in place:

| | Crossover | Phase margin |
|---|---|---|
| **Without damping** | 11 kHz | **3°**: rings for over a millisecond after each disturbance |
| Same, with ten times the iron loss | 11 kHz | 11° |
| 33 Ω + 1 µF | 25 kHz | 93° |
| **33 Ω + 2.2 µF (chosen)** | 25 kHz | 88° |
| 33 Ω + 1 µF, transistor capacitance ×2 | 11 kHz | 90° |

- The margin barely depends on the pass transistor's data, so the missing maker's model matters little here.
- Ringing at 11 kHz would also reach the recordings.
- **Not covered:** the real layout, the real coil's iron loss, a sine as back-EMF.
- **The makers' files are licensed:** they are not in this repository. The scripts read them from a folder outside it (`hardware/fast/README.md`).

### 3.5 Torque [S]
Largest running torque the drive carries; motor constant ×0.79, or ×0.71 for a weak motor. The tube needs 0.09-0.18 N·m [10a].

| | Running | Start doubled for 10 steps |
|---|---|---|
| 3.5 / 2.5 A, 10.5-16.8 V | 0.48 | 0.26-0.30 |
| Hot limiter (3.0 / 2.2 A) | 0.40 | 0.24 |
| **Hot limiter and weak motor** | 0.34 | **0.20-0.22: 1.1-1.2 times the worst tube** |
| 4.2 / 2.5 A | 0.42-0.46 | 0.30-0.36 |

The last-but-one row is thin, but it is the worst of everything. With Pumpsil, clockwise and normal squeeze the review expects 0.09-0.13 N·m, so a margin of 1.6 or more [10b]. **3.5 A stays:** a stall is seen and gives no juice, while a pack that cuts out takes the whole box down. The new adapter adds 13 % to the rotor's inertia [C]; the simulation already allowed three times that for adapter and pump rotor.

**What the lever test changes** (method: `hardware/fast/mech/lever-test.pdf`)

| Highest starting torque, N·m | Setting |
|---|---|
| below 0.09 | Something is wrong in the test: repeat it |
| 0.09-0.30 | Keep 3.5 A and 20 ms |
| 0.30-0.38 | Ramp 30 ms; then 4.2 A after the pack test |
| 0.38-0.48 | **Stop and ask.** It needs 4.2 A **and** a pack with at least 12 A published, and none from a named maker was found (section 2) |
| above 0.48 | **Stop. Another motor or tube before the board is ordered** |

| Highest slow turning torque, N·m | Setting |
|---|---|
| up to 0.22 | Keep 2.5 A |
| 0.22-0.28 | Run at 3.0 A |
| above 0.28 | Stop and rethink |

The test doesn't show the torque at 250 rpm; these limits leave about 20 % for it [A].
### 3.6 Heat [S] (45 °C inside, 16.8 V, pad 1.0 K/W and box 1.3 W/K assumed)
| Case | Pass junction | Bracket |
|---|---|---|
| 1 mL | 58 °C | 45 °C |
| PRIME (14.4 s) | 81 °C | 48 °C |
| Two 10 mL rewards in a row | 83 °C | 50 °C |
| 20 PRIMEs, 10 s apart | 109 °C | 75 °C: the thermal switch may open |
| Standing at start current, 20 s | 101 °C | 52 °C |

Low-side bridge transistors lose 2-4 W per phase and belong on the bracket. The series resistors take 6 W each while running, 24 W with a shorted pass transistor; they sit on the floor plate, away from the bracket.

### 3.7 Speaker
Decided by the owner, 2026-12-24: it sounds while juice is pumped, and is for staff at the box. No wires into the booth.

**Circuit:** microcontroller's analog output (sine) → 10 kΩ → volume knob → op-amp follower → 1 kΩ → sealed piezo sounder. No switching amplifier, no coil and no magnet.

| Part | What was read |
|---|---|
| Sounder Same Sky **CPT-1495C-300** (the version with wires) | IP67, 14 mm, 14-26 nF, resonance 4,250 Hz, 84 dB at 10 cm with a 10 V square wave [V] |
| Knob Vishay P16NP103MLB15 | Knob and potentiometer in one, logarithmic, IP67 and sealed to the panel, 10 mm hole, 15.5 mm behind the panel [V] |
| Op-amp TLV9001 | Rail to rail, 5.5 V, output may be shorted continuously [V] |

**When it sounds**
- **From the encoder's movement only.** On once the shaft has gone 3 steps forward (or back, for PURGE), off 10 ms after it stops. So a refused pulse is silent, a motor that doesn't start is silent, and one that jams halfway stops sounding.
- It also sounds with a broken pump tongue: it shows that the motor turns, not that juice comes.
- Arming moves at most 2 steps and is silent.
- **One dose: a blip of about 80 ms. A run: one continuous tone,** because the motor doesn't stop between its doses. Marking each dose would need gaps of a few ms at 16 doses a second: a rattle that hides the length. Separate doses are heard apart.
- **After every 16th dose there is a gap of about 45 ms,** about once a second: the motor really rests then. Rewards up to 1 mL (15 doses) have none. One constant bridges it if staff find it annoying, but then the tone no longer follows the pump exactly.
- PRIME and PURGE sound the whole time.

**Loudness** [C from the sheet]: at most 4 V peak to peak, so **about 53 dB at 1 m** with the knob fully up (45-58, because the resonance varies). In a lab at 50 dBA of steady noise a pure 4 kHz tone is heard from about 30 dB [A]: clearly audible at the box and across the room. The knob goes down to silent.

**Recordings**

| | Speaker | Motor |
|---|---|---|
| Current | 1 mA | 2.5-3.5 A |
| Frequency | A sine at 4,250 Hz, smoothed on and off over 5 ms; harmonics about 1 % or less [A] | 833 steps a second; each coil reverses 417 times a second, with harmonics far past 4 kHz |
| Loop | about 1 cm², twisted leads [A] | about 5 cm² [A] |

- **Its magnetic field is more than 10,000 times weaker than the motor's** [C from these areas].
- 4,250 Hz does lie inside the usual spike band (300-6,000 Hz). It would be one sharp line, easy to recognise. The noise test must run once with the knob up and once down.

**Can the animal hear it?** An estimate; the booth's walls are unknown to me [A throughout].

| Wall | In the booth, full volume | Heard? |
|---|---|---|
| Sound booth, 45 dB at 4 kHz | about 8 dB | Probably not, with a fan at 35 dBA (limit about 20 dB). In full silence perhaps |
| Ordinary wall or door, 25 dB | about 28 dB | **Yes** |

- 53 dB is the electrical limit; it can't be turned louder. **More isn't advisable.**
- **Test, before the first session:** someone with good hearing sits in the closed booth, everything on as in a session. Turn the knob up until they hear the tone, then back by a clear margin, and mark the highest allowed position. Monkeys hear about as well as we do at 4 kHz, so this test is fair [from memory].
- Don't stand the box on or against the booth: sound travels through the frame.
- **The pump itself makes a sound at every reward too, and no knob turns that down.** Listen for it in the same test.

**It can't affect a dose**
- Nothing goes to the FPGA in the circuit. **In the wiring one path exists: a speaker wire that touches the PRIME wire** works like a shorted PRIME wire (about 14-16 mL, once; section 8). So: separate plugs far apart, the speaker's cable to the right-hand side of the box, the buttons' to the left, and the sounder's ends insulated.
- The microcontroller only reads its own copy of the encoder signal and makes the tone in a hardware timer; no check waits for it.
- 10 kΩ and 1 kΩ limit any short, to 0 V, 5 V or the box, to 5 mA. Two Schottky diodes (BAT54S) guard the microcontroller's analog pin, which bears no current from above its supply [10c], and 1 kΩ stands between the knob's wiper and the op-amp. The op-amp has its own 100 Ω feed from 5 V, 0.5 W: a dead short takes at most 50 mA from a rail that can give 1.5 A.
- If the microcontroller stops, the pump stops, as today.

## 4. FPGA
### 4.1 Settings (rebuild or straps, never software)
**`q250` is the only preset for the kiosk and the chair rig** until another one has its own agreed light times, pacing and calibration (4.1.1). Speed 250 rpm; ramp 20 ms; boost = ramp + 5 ms; stop after each dose 0 (option 50 ms); rest 50 ms after 16 doses (**14 at 200 rpm**; one setting changes both); standstill rule 45 ms; current off 20 ms after standstill; light 22.5 ms; confirm at 49.5 steps, **or at 49.0 once 10 ms have passed since the last step**; dark 3.5 s; quiet line 1.0 s; queue 15. By strap: minute limit (275) and PRIME length (216).

**4.1.1 Why only `q250`** [S, `hardware/fast/sim/kiosk_presets.py`]. At 200 rpm the pump rests after 14 doses, not 16, and the kiosk then reports a false stall in every reward of 17 doses or more. With the 50 ms stop, and in long rewards at 200 rpm, pulses 70.8 ms apart come faster than the pump turns: doses pile up and are refused (`q200`: 15 of 255; `q250s50`: 47 of 137). The settings stay in the logic for the bench.
### 4.2 States
`LOADING` (all outputs off) → `DARK` (3.5 s; power-on tests) → `QUIET` (request line low for 1.0 s, still dark) → `ALIGN` (at most 2 steps; both phases held 30 ms at start current and measured; encoder reference taken) → `READY` (light on) ↔ `RUN` ↔ `REST`.

| Leaves to | When |
|---|---|
| `STOPPED` | Any fault, any stop, or **the permission drops, even for one clock** (caught by an asynchronous latch). Dark |
| `MANUAL` | PRIME or PURGE, by the rules in "MANUAL" below. Dark. **It always leaves through `DARK` and `QUIET`**, however short the press |
| `LIMIT` | The volume limit. Dark. **While doses from before a restart are part of the count,** it isn't a lock: it ends by itself, if the request line is quiet for 1 s (5.3) |
| `STOPPED` or `LIMIT` → `DARK` | Only when the microcontroller gives its permission again (5.2) |

- **Request filter:** a count in the FPGA from its 25 MHz crystal: 75,000 clocks in a row high, then one request. **It falls back only after 75,000 clocks in a row low,** so a short break inside a pulse can't make two doses of it.

  | Pulse at the receiver | |
  |---|---|
  | Nominal | 3.000 ms |
  | Crystal ±50 ppm; two clocks of synchronising; receiver's distortion (26 ns typical [V], no maximum published, 1 µs assumed [A]) | ±0.0013 ms |
  | Clock wrong by up to 2 % and not yet noticed (the microcontroller locks at 1 %; its own crystal adds next to nothing; the rest is reserve) | ±0.06 ms |
  | **Never counts / always counts, as promised to peers** | **below 2.9 ms / from 3.1 ms** |
- **Request:** rising edge of the filtered line only. In any state but `READY`, `RUN` or `REST` it is refused and counted. A line that stays high gives one dose; after 1 s the juicer goes dark and not ready (`why=quiet`) until the line has been low for 1 s. **wl-xcon may use this as a deliberate stop at the chair rig: don't change it without its yes** (`docs/fast-interface.md`, 8.3). What a hold ends and what it doesn't: section 11, point 10. **New: the third time within 10 minutes locks the pump, `stuck`** [O], 5.2.
- **Speed profile:** by distance to go, so a late request speeds the motor up again. A queued dose is taken only when the motor would otherwise begin to brake.
- **Rest:** after the 16th dose (14th at 200 rpm) since the motor last stood still for 45 ms. The light stays 22.5 ms, then goes dark if a request is waiting.
- **Light:** goes on at a confirmation; stays on for at least 22.5 ms; then goes dark as soon as another accepted dose exists.
- **Start after drift:** if the resting shaft is more than 1 step off, the dose starts at the coil state nearest to the shaft and still ends at the planned position.
- **Safety net at 49.0:** encoder and reference errors of up to 0.6 step never missed a dose, 0.7 did in 12 of 96 cases [10b, S]; 0.35-0.45 is expected. A dose accepted at 49.0 is short by less than 2 µL.
- **Missing dose:** shaft more than 2 steps from the command, or no confirmation 30 ms after the last step. The dose is `unknown`.
- **Volume:** the acceptance times of the last 275 (later 306) doses, in ms (about 5 kbit of the 64). A new request is refused if the 275th before it is less than 60 s old. A cancelled dose is taken off again. **After a restart** the doses of the last minute count as one block, given at the restart (5.3).
- **Stop:** steps freeze; hold 20 ms; off; queue emptied; a dose confirmed just before still shows its full light.
- **After the last dose, "run" goes off 20 ms after standstill; the leg test follows (3.2).**
  - It ends 25 ms after standstill. **The light isn't touched:** it follows its own 22.5 ms.
  - **A dose accepted during these 5 ms starts at once and ends the test early;** an unfinished test counts neither as passed nor as failed. So no time in section 6 changes.
  - It can't be put off for long: the rest after at most 16 doses lasts 50 ms and isn't shortened by a request, so the test always finishes there.
  - After a stop: hold 20 ms, off, then the same test.
- **PRIME or PURGE while doses are open** (new; it wasn't written down before):
  1. New pulses are refused. Waiting doses, and one without a step yet, become `cancelled`.
  2. A dose that is already turning is finished first: `given`, or `unknown`. If given, its light shows for the full 22.5 ms; then it is dark.
  3. The motor stands still for 45 ms, so that the microcontroller closes the dose account. Only then does `MANUAL` begin, with `queued=0`.
  4. **What turns in `MANUAL` goes only into `staff`, never into the four totals,** and makes no light.
  5. A button counts only when *pressed* in `READY`, `RUN`, `REST` or `DARK`. Held through a stop, it must be let go first. So a held PRIME doesn't start again by itself after a retry.

  Checked by running through every order of events for up to 4 pulses (`hardware/fast/sim/prime_totals.py`): the four totals and `queued` always add up to the pulses seen. A deliberately wrong rule is found.
- **"Permit"** (new, 2026-12-24). **A movement that loses "permit" ends there and never resumes.**
  - "Run" off at once, without the 20 ms of holding, which needs a rail. Then `STOPPED`, queue emptied.
  - **A dose** that had begun ends as `unknown`; waiting ones are `cancelled` (property 18). **PRIME and PURGE** end and need a new press.
  - After a cut-off the pump is locked (`trip`). After the thermal switch it is `hot`, which ends by itself. That isn't a missing dose and doesn't count towards the second one in 100.
  - **The motor coasts:** about 5 to 11 steps, up to 26 ms [C: 250 rpm, 0.05-0.09 N·m, inertia 3.7-5.0 × 10⁻⁵ kg·m²]. So for 100 ms after "permit" falls, up to 15 steps count as coasting, in both chips; more is `extra`. **15 steps are 0.020 mL,** and they are in no total if they come after a confirmed dose. **This holds only if a movement was under way;** otherwise, as in the rail test, the 3 steps of 5.1 stay. Otherwise the 3-step rule of 5.1 would lock a pump that was only hot.
  - **The leg test after it is void:** without a rail it always reads zero. It counts neither as passed nor as failed.
  - "Run" comes on only when "permit" has been there for 10 ms, and only for a new movement. A button pressed while "permit" is off may wait for it as long as it is held, because nothing had begun.
  - "Permit" also falls at every arming, for the rail test (5.1). Nothing moves then, so it is no fault.
- **MANUAL:** 216 quarter turns (240 after the weighing), or until release. Both buttons active: stop until both are released. **Every cut-off, the lock and the microcontroller's motor permission apply to it as to a dose.** Low battery, air and float hold back doses only, so a dry tube can still be filled.
### 4.3 Interfaces
In: request, encoder A/B/Z, PRIME, PURGE, the permission, trip latch, straps, **the number line** (below). Out: bridge ×4, run ×2, start current, light, heartbeat, **one 100 µs pulse for each accepted request**, `ready`, status to the microcontroller (one direction). The light goes to the microcontroller too: the check "own reading of a dose against the light" (5.1) can't wait for the 10 ms frame.
- **Snapshot:** every 10 ms one clock edge copies the four totals, `queued`, the count of the minute, `up`, the state and the bit "just started" into a holding register, which goes out as one frame with a checksum. The microcontroller uses a frame whole or not at all; a line never mixes two frames, and its first byte leaves at most 20 ms after the snapshot (design value). It is only put together when the fiber is free.
- **`up`:** milliseconds since the FPGA started, 32 bits, from its crystal. It wraps after 49.7 days and starts again at 0 with `fboot`, not with `boot`.
- **"Just started"** is 1 from the FPGA's start until its first permission `ready` (5.3). The FPGA has no memory of its own: `fboot` is counted by the microcontroller.
- **Both "run" lines also go to the microcontroller,** as the start signal for the leg test. Read singly, a fault in the other would stay unseen.
- **"Permit" comes back to both chips** (new, 2026-12-24), at the FPGA on one of its spare pins. The microcontroller needs it for the coasting (4.2). Without it the FPGA wouldn't know that the motor rail is off: it sees `ready` and the trip, not the motor permission or the thermal switch. Rules: 4.2, "Permit".
- **Number line, microcontroller to FPGA** (new, 2026-12-24): after a restart, and only before the next permission `ready`, it hands over one number: the doses of the last minute (5.3). One wire, one pin on each side, sent with its complement and a checksum. **It can't ask for a dose, raise the limit or clear a lock.**
- Programming pins on an inside connector only; none wired to the microcontroller.
- **A fourth fiber port for unlock and stop from Xcon, planned as fitted** [K], 4.3.1. The owner said yes to the stop, as wl-sync reports; to be confirmed with the owner before anything is ordered.
  - It takes the receiver, one FPGA pin (5 spare left, the number line and "permit" counted), one microcontroller pin and the place in the front wall, X 142 mm. Both chips read it. **Without a fiber or a receiver it reads "no stop".** A port without a fiber wears an opaque cap.
#### 4.3.1 The fourth fiber: unlock and stop from Xcon. Agreed on paper, planned as fitted
The owner wants a lock to be cleared by the button at the box "or a switch in xcon" (2026-12-24). wl-xcon proposed a serial message, and both peers prefer a separate fiber to the reward line. **wl-xcon and wl-sync agreed on paper on 2026-12-24** to the message, `HELLO`, the stop, `lock=` and `rx=`. **The stop, and the lock after 2 s of it: the owner said yes in wl-sync's session, as wl-sync reports;** the owner's exact words aren't here, and it is confirmed with the owner before anything is ordered. The button at the box stays.

**Why not the reward fiber:** a message there would be logged as reward commands, a pulse over 100 ms raises wl-sync's stuck-line alarm, and "may dose again" would share the wire whose faults the lock guards against. The fourth fiber comes from Xcon's computer and doesn't pass through the sync box, so it also works when that box has failed.

**The line:** 9600 baud, 8N1. **Dark is idle.** Light is a 0 bit, as on the status fiber. A dark, cut or unplugged fiber, an unfitted receiver and a sender without power all mean: no stop, no unlock.

**Unlock: one message, read by the microcontroller only**

`UNLOCK lock=2718281829 why=limit *HH`

| Part | Rule |
|---|---|
| `lock` | **The pump's own number for this lock** (new field in the status line, below). The sender copies it |
| `why` | The locking words exactly as the status line shows them, in the same order |
| `*HH`, line end | Checksum as in the status line |

- **The number comes from the pump, not from the sender** (changed against the proposal). A sender's own counter would have to survive restarts, a new computer and a new memory chip on two sides, and would either lock staff out or let an old message count again. Here the sender stores nothing.
  - 32 bits, in the FRAM in the same record as the lock, read back like it (5.3). **A new random number for every lock and every reason added to one,** from the chip's own generator. **Both copies are stored and read back before the first line shows it.** So nothing depends on the last number, which a power cut could lose. It survives a restart together with the lock.
  - So a recording, a repeat or a late message never fits a later lock, and a message for another pump doesn't fit this one. "Once per lock" follows by itself.
  - An old message fits by chance once in 4 billion.
  - **If the generator or the memory fails, there is no number.** The line shows `lock=1`, which is never drawn and never accepted: only CLEAR at the box. **This narrows the owner's "All from Xcon"** for these two failures; the owner hasn't been told yet (section 14).
  - If a second reason comes while a person is looking, the number changes and the unlock is refused: the person confirmed something else.
- **Accepted only if everything fits:** the pump is locked; number and reason match; checksum right; at least 20 ms of dark before the first letter; the whole message within 500 ms; no framing error. One mistake discards all of it.
- **It does what CLEAR does, no more.** `trip` still needs the power off for 10 s first. The count of the minute, the dark, the quiet line and the self-test stay.
- **How the sender learns the result:** only from the status line. Accepted: `lock=0` within 100 ms, `armed=1` about 5 s later. **No change within 2 s: refused or lost.** The sender says so and **doesn't repeat by itself;** a person looks and confirms again.

**Stop: steady light, seen by both chips without reading text**

| Light without a break | What happens |
|---|---|
| up to 1 ms | Part of a letter (at most 9 bits, 0.94 ms) |
| **50 ms.** Dark shorter than about 50 µs is no break; the shortest real gap in a message is 104 µs | **Pause:** the FPGA goes to `STOPPED` and empties its queue; the microcontroller takes `ready` away and, 30 ms later, the motor permission. A dose that is turning ends as `unknown` |
| **2 s** | **Locked, `why=stop`** (new word), kept in the FRAM like every lock. CLEAR or an unlock ends it. The owner's yes, as wl-sync reports; to be confirmed |

- **Why 50 ms:** 50 times longer than any letter, and less than one dose. A shorter flicker does nothing. A longer one costs a pause of about 5 s and the rest of that reward, never juice. **Both times are to be checked against wl-xcon's arrival tests.**
- **Why a deliberate stop locks** (changed against the proposal, and against the earlier text here): the light can end without anybody wanting it, when the sender's computer restarts, its cable is pulled or its USB port sleeps. **Then a pump that gets ready by itself would let the same fault pour again, with nobody having looked.** With the lock the sender needn't hold the light, a dead sender can't undo a stop, and the look and the name come with the unlock. The price: a sender stuck at light locks the pump until somebody comes. It needs somebody anyway. After it the animal gets no juice until a person unlocks.
- **After a pause below 2 s** the pump gets ready by itself: dark for at least 3.4 s, then the quiet line and the self-test. A pause is treated as a disturbance, not as a decision. So the sender holds a stop for at least 3 s, then checks for `why=stop` with a `lock` number, and sends it again if that is missing.
- **It stops PRIME and PURGE too** (changed: they were to go on). The motor permission falls, which opens the supply switch apart from the FPGA. So it also ends a pump whose dose logic runs away. The button must be pressed again afterwards.
- **A stop while locked** adds the word `stop`, once, and so gives a new number after 2 s. An unlock on its way then no longer fits.
- **An unlock during a stop** can't arrive: the light is steady, no letter gets through. While the light is on, nothing unlocks for long: after CLEAR the lock comes back in 2 s. Staff unplug the fiber.
- A stop may be repeated at any time and needs no confirmation.

**Its weak side: a dead fiber isn't noticed when a stop is needed.** So a third message, `HELLO *HH`, changes nothing and is only counted. Xcon sends it at the start of each session, and again about once a minute if it likes, and sees the count rise.

**New in the status line:** `lock=` (0 = not locked; **any other number = locked,** one rule for every reader), `rx=good,bad` (messages with a right checksum, messages refused or damaged; each stops counting at 65535, and starts at 0 with `boot`), and the word `stop`. With them the longest line has 500 bytes (5.4). **That is the ceiling: anything longer needs wl-xcon's word.**

**It stays with Xcon** [O]
- **Before it unlocks** ("In person or on camera"): a person confirms with their name that they looked at the animal and the juicer, there or on camera. The name and the reason for the lock are recorded.
- **Which locks** ("All from Xcon", against the recommendation): every lock, also after the minute limit or an extra dose; after `trip` with the power off at the box first.
- **One message per confirmation.** The program never unlocks by itself, nor after a restart. The pump can't check any of this. A program that reads the number and answers alone would pass; nothing at the pump can tell.

**Our earlier proposal is withdrawn:** after a stray pattern or a second lock within 10 minutes, only CLEAR at the box. The pump's own number already stops a sender that repeats itself, and "All from Xcon" stays whole.

**An unlock doesn't help against the double fault of section 11, point 10:** its fast kind never locks the pump, and an unlock after another lock lets it go on. Its slow kind locks after about 3 doses (`stuck`, 5.2), and each unlock allows about 3 more while the fault is there. **A stop does end both,** and it also locks.

**At the pump:** HFBR-2412TZ, as the reward input; pull-up to 3.3 V, dark = high = idle. One pin at each chip; the microcontroller's must be a serial receive pin. The port gets an opaque cap when no fiber is in it: room light can read as light, which here means a false stop, never an unlock.
**The sender** (by wl-xcon, calculated, neither built nor simulated, about $65): the plan, task X2.
### 4.4 Properties to be proven formally
1. The light rises only (a) at the confirmation of an accepted dose: 50 steps issued since its start and the shaft at the threshold; or (b) on entering `READY` after at least 3.5 s of dark.
2. Dose rises never exceed accepted requests, and each increment of `given` makes exactly one dose rise, followed by at least 22.5 ms of light unless the permission drops.
3. One rising edge of the request gives at most one dose; a constant level gives none.
4. Outside `READY`, `RUN`, `REST` and `MANUAL` no step is ever issued, except the 2 of `ALIGN`. `MANUAL` leaves only through `DARK`.
5. After any stop the queue is empty before the light can return.
6. After any stop, fault, reset or `MANUAL` the light stays dark for at least 3.5 s of clock time.
7. In any 60 s at most 275 doses (the strap's number) are accepted and not cancelled, the block from before a restart included.
8. A light period between two doses is never shorter than 22.5 ms.
9. The motor never runs longer than 2.0 s without 45 ms of standstill, except in `MANUAL`.
10. PRIME and PURGE together give no step. Never both transistors of one bridge leg on.
11. Requests = given + refused + cancelled + unknown + waiting + running, at every clock edge.
12. Counters never go down. Every state is left or is a declared resting state.
13. The dark before a dose rise is never shorter than 35 ms.
14. Every accepted dose ends as given, cancelled or unknown within a fixed time.
15. Loss of the permission, even for one clock, leads to `STOPPED`.
16. **In every snapshot sent to the microcontroller, given + refused + cancelled + unknown + queued = the requests seen up to that same clock edge.** No dose is in none of them, none is in two.
17. `armed` never falls between the start of a run and its last dose, unless the pump leaves for `STOPPED`, `LIMIT` or `MANUAL`.
18. **`cancelled` means that no step of this dose was issued.** One step or more, and it ends as `unknown` or `given`.
19. `up` rises by one every 25,000 clocks and is never copied apart from the totals.
20. After "run" falls no leg changes for 5 ms, unless "run" is wanted again; then both legs are high until 10 µs before the next "run". No leg changes while "run" is on except by a step.
21. **No step in `MANUAL` changes a total or raises the light, and `MANUAL` is only entered with nothing waiting or running.**
22. "Just started" falls only at a permission `ready`, and rises only at the FPGA's start.
23. **The FPGA starts with the minute used up.** Only a valid number changes that, only before the first `ready`, and never to more than the limit less that number. If the FPGA has run on, a number can only make the count larger. No number issues a step, raises the light or changes a total.
24. **No step and no "run" without 10 ms of "permit" before it. When "permit" falls, "run" is off within 1 µs, and that dose, PRIME or PURGE never goes on.** A button needs a new press.

## 5. Microcontroller
**It can only stop,** and after a restart hand over how many doses the last minute held (5.3). Two permissions: **motor** (missing = supply switch open) and **ready** (missing = light off by an AND gate *and* `STOPPED` in the FPGA). Inputs: raw request line, accepted-request pulse, `ready`, "run", each of the buttons, encoder, heartbeat, FPGA status, the light, "permit", trip latch, "cut-off now", "rails in order" (7.2), thermal switch, the voltage behind the power button, pack voltages, rails, current of each phase, **current of the motor rail**.

### 5.1 Checks
| Check | Limit | Result |
|---|---|---|
| Turn without a request or button | 3 steps, **added up over the whole pause**, not restarted by a rest. If "permit" goes in a movement, 15 steps in 100 ms are coasting (4.2) | Lock |
| Turns above accepted requests (one-sided; slack cleared at each idle) | 1 dose | Lock |
| Accepted requests above raw edges, confirmed by the FPGA's own count | 1 | Lock |
| Own volume count | limit + 5 doses in 60 s | Lock |
| **Record in the FRAM read back from the chip after every write** (5.3) | Not the same, or not written and read within 20 ms | Lock (`memory`) |
| Heartbeat missing or wrong rate, against the microcontroller's **own** crystal | 10 ms; 1 % | Lock |
| **No new valid frame from the FPGA: `up` stands still** | 100 ms (ten frames) | Lock (`count`). Until then and after it the line shows the old totals **with their own old `up`**, never as new |
| Own reading of a dose against the FPGA's light | 12 ms (10 ms net + 2) | Lock |
| Current of each phase in `ALIGN` | 2.7-4.3 A | Lock. Finds an open limiter, a wrong sense resistor, an open coil |
| Rail current in `ALIGN` against the sum of the phases | ±20 % | Lock. Finds a sense fault |
| Current with "run" off, legs still apart, read 4-5 ms after "run" falls (timer and converter started by the edge, not by the loop) | **Each phase: below 0.2 A is zero** (the amplifier's offset looks like about 0.01 A). **Rail: below 0.3 A counts as zero.** Bleeder, drivers and clamp path take up to about 55 mA, and the amplifier's offset (0.5 mV at most on 5 mΩ [V: INA180]) alone looks like 0.1 A | Lock. Finds a shorted pass transistor, which gives amperes |
| **Rail fall, timed at every arming** (supply switch opened during the dark) | From full to half through the bleeder. Healthy 118-391 ms. With a leak of 0.1 A 17-56 ms, of 0.3 A 6-21 ms; with 0.06 A 26-86 ms, so found only sometimes [C, capacitor ±20 %] | **Below half in less than 60 ms: lock, `current`.** Not at half after 600 ms: lock, `current` (switch shorted, or bleeder open) |
| Shaft total, without `MANUAL`, against 50 steps × `given`, at each idle | 25 steps **too few or too many** | Lock (`count`). The dose is already in `given`, which can't be taken back; so no longer treated as a missing dose. **An `unknown` dose sets the comparison afresh,** because nobody knows how far it turned |
| Drift at rest | 2 steps | Report only |
| Pack under load | 12.0 V | Finish the dose, then not ready |

If the microcontroller itself stops, its hardware watchdog releases both permissions within 0.1 s.

**What it might miss, hardware keeps** (lessons of the slow design's firmware):
- Requests and turns are counted in hardware timers, not in the loop. "Not ready since you last looked" is the input's own latch, set by the falling edge of `ready`, read before the counters and cleared after them. A slow pass can't hide it.
- Its request count is the FPGA's **accepted** pulse. A request that fell into a closed moment was refused by the FPGA and is not expected as a dose, so the slow design's false stop can't happen. The raw line only serves to catch invented requests.
- **Filters:** every counter input ignores pulses under about 15 µs; no check locks on a single edge: 3 steps, or two sources that agree.

### 5.2 Lock, or try again
| | What happens |
|---|---|
| **Extra dose, extra movement, volume limit, any failed check, any tripped cut-off** | **Locked until a person holds CLEAR for 2 s, then lets go.** Switching off doesn't clear it |
| **First missing dose** (the rotor didn't arrive) | That dose is `unknown`, the queue is emptied, dark for at least 3.4 s, `ALIGN` measures both currents, then ready again |
| **Second missing dose within 100 doses** | Locked, as above |
| **Third time within 10 minutes that the reward line stays high for 1 s or longer** | Locked, `stuck` [O]. Rules below |
| **The supply cuts off a dose for the second time within a minute** | Locked, `cuts` [O]. Rules below. One power cut never locks |
| **Limit reached while doses from before a restart are counted** | Refuses, dark, `why=history`; ends by itself at most about 65 s after the restart, if the request line is quiet for 1 s; otherwise it stays dark with `quiet`, without a lock (5.3) |
| Low battery, air, empty bottle, hot bracket | Ends by itself when the cause is gone; dark for at least 3.4 s |

- **Why a missing dose is milder:** it can't give too much, and a false alarm would otherwise leave an animal without juice until someone comes. A jam comes back at the next dose and then locks. **Decided by the owner, 2026-12-24: try once more, then lock.** On by default; a build setting can make it lock at once.

**The recovery, step by step**

| Time | What happens | Light | Status line |
|---|---|---|---|
| 0 | The dose isn't confirmed: the motor stops, the dose counts as `unknown`, waiting doses as `cancelled` | dark | within 100 ms: `armed=0 why=retry` |
| 0 to about 5 s | At least 3.4 s of dark, 1 s of quiet request line, motor self-test. Requests are refused and counted | dark | `armed=0 why=retry` |
| about 5 s | Ready again. **This light is not a dose**, and the missing dose is never given later | on | `armed=1` |
| A second missing dose within the next 100 doses | **Locked** | stays dark | `armed=0 why=stall` until CLEAR is held for 2 s and let go |

- If the self-test fails, the pump locks at once: `current`. If the request line isn't low, the recovery takes longer: `retry,quiet`.
- The count of 100 doses survives a power cut. Holding CLEAR starts it afresh.
- An extra dose never gets a retry: `extra`, locked at once.

**A reward line that sticks again and again: `stuck`** [O: "Yes, lock after the third (Recommended)", 2026-12-24; the rules are mine, K]
- **What it is for:** a double fault in the sync box that gives one dose about every 5 s with nobody pressing (section 11, point 10). It stays far below the minute limit.
- **The microcontroller counts,** from the raw request line with its own 3 ms filter. **A time counts once the line has been high for 1 s,** in every state of the pump except locked.
- **The next one can count only after the line has been low for 1 s,** the same condition as for getting ready. So one long hold counts once, also with short breaks in it. Every dose of this fault needs the pump to be ready, so each has its own time.
- **At the third within 10 minutes the pump locks,** at once: 1 s after the third dose began. The times are dated when they count.
- Kept in the microcontroller only, not in the FRAM. **After a restart or an unlock the count starts afresh:** while the fault is there, about 3 more doses, then the lock again.
- **Against our own rules** [S: `hardware/fast/sim/stuck_line.py`]: 11 doses a minute without the lock; with it 3 doses, about 0.2 mL, locked 12 s after the first. The 3.4 s of dark change nothing, because the count goes on in the dark. A retry changes nothing either: a missing dose leaves the line high, and that time still counts; a second missing dose locks before, with `stall`.
- **It rests on one point that wl-sync has to confirm:** that the line stays high for 1 s or longer each time, and then low for 1 s. Our reading, because one dose in about 5.5 s fits only a pump that goes through `quiet` each time.

| Can this reach three by accident? | |
|---|---|
| Kiosk, chair rig, staff button at the sync box | No. Their pulses last 3 to 13 ms |
| Reward fiber unplugged, steady room light | No: it counts once, the pump stays dark. One dose may come |
| Same, lamps that flicker at 100 Hz | No: never 1 s high, or high without a break. **But each flicker can be a dose,** until the minute limit locks. That is why the port wears a cap |
| **Room light switched, or a hand or a door in front of an open fiber,** 1 s or longer each time | **Yes, at the third.** Somebody is there then, and the cap prevents it |
| **A bad plug that comes and goes** | **Yes, probably.** The lock is right |
| **A computer that restarts again and again with its output high** for 1 s or longer | **Yes.** The lock is right |
| **wl-xcon's deliberate holds** | One hold counts once. **The third within 10 minutes locks.** So at most two; for more there is the stop on the fourth fiber |
| Staff who test the `quiet` rule | Yes, at the third try |

**A supply that cuts off doses: `cuts`** [O: "Yes, lock the second time (Recommended)", 2026-12-24; the rules are mine, K]
- **Only a dose counts, and only one that was turning or just accepted.** Not PRIME or PURGE, not a cut while the pump is idle, dark or locked.
- **Kept in the FRAM:** "a dose is open", written when it is accepted and taken away with its result; and "one was cut off".
- **How a cut is noticed**
  - The microcontroller stays awake: "permit" has gone in a dose, and the voltage behind the power button is below 10 V (7.2).
  - Both chips restart: "a dose is open" still stands in the FRAM, and the start was a power-on or followed a supply dip. A restart by the watchdog doesn't count.
- **The same dose never counts twice:** "cut off" is set and "open" taken away in one record. So one cut never locks, also with a plug that bounces for a while: the pump needs about 5 s before it can give a dose again.
- **How "within a minute" is judged:** the pump can't know how long it had no power. **Only time with power counts,** and the 60 s begin again at every start. After 60 s of running the mark is taken away.
- **It errs towards locking.** Two cut doses with hours of no power between them lock, if the pump ran for less than 60 s in between. The animal then gets no juice until a person comes; the alert says so. The other way it can only miss a dose cut off in the first millisecond, before its record is written, or one whose record is torn.
- **By accident:** staff who switch off in the middle of a dose twice, with less than a minute of running between.
- A worn pack that gives way at each dose also locks at the second. That is right.
- **Not caught, on purpose:** a supply that fails so often that the pump never gets ready, every 5 s or faster. Then no dose comes and none is lost; the alert "not ready for 70 s" covers it (interface, 8.5).
- The dose that locks stays `unknown` and doesn't count as a missing dose.
- Simulated with the latch (7.2): `hardware/fast/sim/trip_latch.py`.
- An unlock takes the mark away.

- **A jam during PRIME or PURGE** (shaft more than 2 steps behind) counts as a missing dose: `retry` the first time, `stall` and locked the second time within 100 doses. It adds nothing to `unknown`, because nobody sent a request; `staff` only counts what the shaft turned.

- **CLEAR counts only like this,** all of it after the lock, and afresh after each start:
  1. 9 V, 5 V and 3.3 V are inside their windows, and stay there to the end.
  2. The button is seen **released**.
  3. Then it is pressed for 2 to 10 s without a break, **and let go** (steadily for 20 ms). **It counts at the release.**

  **After more than 10 s: nothing.** Let go and press again. The same after less than 2 s. So a wire that shorts to ground and stays so clears nothing.

  **It doesn't count if PRIME, PURGE or the latching PURGE reads pressed at any time during it.** Otherwise a short between two button wires would let PRIME clear a lock.

  So a stuck button clears nothing, and neither does a supply that fails or returns. The buttons' pull-ups go to 3.3 V, which also feeds the chip that reads them. An unlock from Xcon needs point 1 too. A tripped cut-off also needs the power off for 10 s first. **For every lock** [O]. The owner also wants a switch in Xcon for it: agreed on paper with the peers (4.3.1).
- **CLEAR doesn't empty the count of the minute.** After `limit`, the next request may lock the pump again until the oldest doses are 60 s old. So wait a minute, and look for the cause.

### 5.3 What is remembered
- Kept in the **FRAM**, written over the bus without erasing, so no write blocks the checks. **Never in flash:** a page takes 22-40 ms, a third of a dose. New firmware is only loaded with the box open.
- Kept: the lock and its cause, the totals, the number of doses in the last minute, configuration number, restart counts, **"a dose is open" and "one was cut off"** (5.2, `cuts`). Two copies with sequence number and checksum, written in turn after each dose and *before* a permission returns.
- **Every record, the lock and the minute's number included, is read back from the chip after writing.** If it doesn't match, or isn't written and read within 20 ms, the pump locks (`memory`). This also holds for `boot` at the start.
  - **Why:** if writing hangs and a restart cures it, both copies are valid but old. Without the read-back up to 548 doses came in 60 s, twice the limit, in the reviewer's model [S].
  - **20 ms fits:** the next dose starts at the earliest 60 ms after this one, so at most one dose turns that isn't in the memory, and the margin of 2 below covers it. Writing and reading a record takes well under 1 ms on the bus [C]; the design value for both is 10 ms.
  - **What is left:** a lock whose own record can't be written holds only until the power is switched off. That takes two faults: the one that locks, and the memory's.
- **`conf` starts at a random 32-bit number** from the microcontroller's own true random-number generator (STM32G081) [V].
  - **Drawn once in the box's life:** at the first power-up, when the memory holds no valid copy. It is stored in both copies and read back before the first line is sent. After that it only goes up by one.
  - **If the generator reports a fault,** the box stays locked (`memory`); it never uses a fixed number instead.
  - **Memory chip replaced or both copies lost:** a new number is drawn, the totals start at 0, and the box is locked until CLEAR. A reader sees `conf` jump and starts a new chain.
  - **Microcontroller replaced, memory kept:** number and totals continue, one higher.
  - Two boxes with the same number by chance: about 1 in 4 billion.
- **Both copies bad: stay locked** (`why=memory`). A new board therefore starts locked once.
- **Every increase of `conf` or `boot`** is written to both copies and read back before the first line, not only the first draw. A torn write can't repeat a number.
- **Joining the totals when only one chip restarts:** the memory holds, in one record, the totals sent, the FPGA's own counts and `up` at that moment, and whether this start of the FPGA is already "taken in".
  - Normal: the line shows *stored total + (FPGA count now - FPGA count stored)*.
  - **The FPGA's bit "just started" is on and not yet taken in, or `up` is lower than stored:** the FPGA has started afresh. Its counts are added whole, `fboot` goes up by one, "taken in" is stored and read back. Only then may the permission `ready` be given, and that clears the bit.
  - So nothing is lost or added twice, also when only refusals were counted. After a restart the box is dark and disarmed, so no dose runs meanwhile.
  - Left over: both chips restart again between storing and the first `ready`. Then a few **refusals** may be missing, never a dose.
- **After a restart: no wait, and the minute limit still holds** [O: "No, start again at once"; the way is mine, K]. The dark of at least 3.4 s, the quiet line and the self-test stay, so the pump is ready about 5 s after the power returns.
  - **The rule:** the doses of the last minute count as if they had been given at the restart. The rest of the limit is free at once. After 60 s that block is gone.
  - **The number:** the microcontroller writes the count to the FRAM each time a dose is accepted and each time the count falls. After a restart it adds 2: one dose that was turning and not yet written, and one if the newest copy is torn. It counts two sources, its own and the FPGA's, and stores the larger. **The number handed over is stored and read back before `ready`.**
  - **The FPGA starts with the minute used up.** Only a number with a good checksum frees the rest. It shows the number in its report, and the microcontroller gives `ready` only if that is the same number or a larger one.
  - **What a wrong number can do:** missing or damaged: nothing is free for 60 s (`history`). Too high: tighter. **Too low needs a second fault,** now that every record is read back, and even 0 can't give more than one full limit too much per restart. **One exception: wrong arithmetic in the firmware.** Nothing in the pump finds that; only the tests do (plan, task M1; section 12).

  | What restarts | What happens |
  |---|---|
  | Both chips (power cut) | As above |
  | The FPGA alone | The lost heartbeat locks the pump (`clock`, 5.1). After CLEAR the same rule; the microcontroller has the number |
  | The microcontroller alone | The FPGA has run on. It takes the larger of its own count and the number, dated now. So both chips count alike, and no false lock follows |
  | Both memory copies unreadable | Locked (`memory`). The minute counts as used up for 60 s from the FPGA's start; by the time someone has held CLEAR, that is usually over |
  | Cut after cut | The limit holds. With less than 60 s between cuts the block never ends and grows by at least 2 each time, so in the end the pump gives nothing until it has had 60 s without a cut |

  - **If the limit was nearly used up,** the pump gives what is left. Then it refuses, goes dark with `why=history`, and is ready again by itself **at most about 65 s after the restart, if the request line is quiet for 1 s. No lock** [K]: the block is dated later than its doses really were, so this isn't proof of too much juice.
    - **A sender that never pauses for 1 s** keeps the pump dark with `why=quiet` for as long as it asks: no juice, no lock. That is safe against too much, but the animal gets nothing. So wl-xcon is asked for an alert (interface, 8.5).
    - A sender that pauses and then runs away meets the ordinary limit, and its lock.
  - **Simulated** (`hardware/fast/sim/minute_after_restart.py`): 1,500 random series of up to 12 cuts and restarts, with a sender that always wants more: never more than 275 (306) doses in any 60 s. Without the 2 doses of margin it was 281, so the check finds a wrong rule. **With every count starting afresh it was about 815, almost three times the limit;** that is why the plain way wasn't taken. With writing that hangs unseen it was 537; with the read-back it never passed the limit. The reviewer's own model of both chips gave the same.

### 5.4 Status line
Fiber to the USB adapter and to wl-sync's box. 115200 baud, 8N1, ASCII, checksum as agreed at 02098ba.

`XREWARD seq= armed= why= vbat= packs= revs= ovf= gen= fw= cfg= conf= dose= given= refused= cancelled= unknown= queued= limit= staff= boot= fboot= up= lock= rx= *HH`

Example (265 bytes with its line end; `HH` stands for the checksum):
```
XREWARD seq=1043 armed=1 why=none vbat=15.21 packs=15.21,15.34 revs=12873 ovf=0 gen=3 fw=2.0.0+abc1234 cfg=q250,noair,float conf=57 dose=65nom given=20411 refused=3 cancelled=1 unknown=0 queued=0 limit=260 staff=9120 boot=41 fboot=44 up=86213040 lock=0 rx=3,0 *HH
```
**The line begins with `XREWARD`** [O]. The slow pump's begins with `JUICER` and stays so. A reader of both tells them apart by the first word.

**Against 02098ba.** The order of the old fields is kept; the new ones follow `cfg`.

| Field | |
|---|---|
| `seq` | Unchanged |
| `armed` | 1 in `READY`, `RUN` and `REST`, otherwise 0. **It stays 1 through a whole run, rests included**, also when the queue is full |
| `why` | Same rule: every reason since the line before. **Some words changed: full list below** |
| `ovf` | Requests dropped because 15 were waiting. Now an exact count, kept through a restart; it is part of `refused`. **Gone:** `,stuck` (it was a hardware latch) |
| `cfg` | First item changed from `<N>rev` to the **preset's name**, because a dose is now a quarter turn: `q250` (250 rpm, doses run on), `q250s50` (with the 50 ms stop), `q200`. Air and float as before |
| `vbat`, `packs` | Two digits before the point (14.4 V packs) |
| `revs` | Unchanged; `,unsaved` gone (no flash) |
| `gen`, `fw` | `gen` **3** (2 is already planned for the present box); `fw` also carries the FPGA's build |
| **`conf`** | New: configuration number. One higher after **any** change of strap, link, firmware or FPGA build, and after any restart of either chip. Never used twice |
| **`dose`** | New: the preset's **nominal** µL per dose, always with `nom` |
| `given` … `unknown` | New: 32 bit, only rising |
| **`queued`** | New: doses accepted and not finished, **the running one included**: 0 to 16. Read at the same instant as the four totals, so every dose is in exactly one of the five |
| `limit` | New: doses left in this minute |
| `staff` | New: µL by PRIME and PURGE, nominal. **Only here, in none of the four totals** |
| `boot`, `fboot` | New: restarts of the two chips |
| **`up`** | New: the FPGA's running time in ms at the snapshot (4.3). Shows how old the totals are |
| **`lock`**, **`rx`** | New: the number of the lock, 0 = not locked; good and bad messages on the fourth fiber (4.3.1) |

**All `why` words**

| Word | Old or new | Meaning now | What ends it |
|---|---|---|---|
| `air` | Old, same | Air in the line, or no signal from the air sensor | Ends when the cause is fixed |
| `float` | Old, same | Bottle low, or the float's wire broken | Ends when the cause is fixed |
| `battery` | Old, same | Packs too low, or not yet measured | Ends when the cause is fixed |
| `preset` | Old, same | A setting on the board isn't legal | Switch off, correct it, switch on |
| **`gate`** | Old, **meaning narrowed** | **Only** PRIME or PURGE is being held | By itself, after release |
| **`stall`** | Planned for the present box; **now "locked"** | Second missing dose within 100 doses | **A person: CLEAR for 2 s** |
| **`retry`** | New | First missing dose. **Recovering by itself** | By itself, about 5 s |
| `limit` | New | Volume limit of the minute reached | **A person: CLEAR for 2 s** |
| `extra` | New | The pump turned without a request, or more than requested | **A person: CLEAR for 2 s** |
| `count` | New | Two counts of the same thing disagree | **A person: CLEAR for 2 s** |
| `current` | New | A motor current test failed | **A person: CLEAR for 2 s** |
| `clock` | New | The dose logic stopped or runs at the wrong speed | **A person: CLEAR for 2 s** |
| `trip` | New | A hardware cut-off acted | **A person: power off for 10 s, then CLEAR for 2 s** |
| `hot` | New | Heat bracket too hot | By itself, when cool |
| `memory` | New | The stored lock and totals can't be read, or a record can't be written | **A person: CLEAR for 2 s** |
| **`stop`** | New | A stop from Xcon held for 2 s (4.3.1) | **A person: CLEAR for 2 s** |
| **`stuck`** | New | The reward line stayed high for 1 s or longer, for the third time in 10 minutes (5.2) | **A person: find the cause first, then CLEAR for 2 s** |
| **`cuts`** | New | The supply cut off a dose for the second time within a minute (5.2) | **A person: check plugs and packs, then CLEAR for 2 s** |
| `history` | New | After a restart, the minute is used up by doses from before it | By itself, at most about 65 s after the restart, if the request line is quiet for 1 s |
| `quiet` | New | The request line isn't low, or never stays low for 1 s | By itself, 1 s after it goes low |
| `wait` | New | The normal dark time and self-test before arming | By itself, about 5 s |
| `announcing` | Old, **gone** | - | - |

- **`gate` no longer means a pump jam.** At 02098ba the present box reports a jam as `gate`, as it does PRIME, PURGE, the index park and power-on. Here a jam reads `retry` the first time and `stall` when it locks. Power-on reads `wait`. There is no index park.
- **`stall` always means locked.** The present box clears it with PRIME; here only CLEAR does, and PRIME is blocked while locked.
- **One rule for staff:** `armed=0` with `stall`, `limit`, `extra`, `count`, `current`, `clock`, `trip`, `memory`, `stop`, `stuck` or `cuts` needs a person. If such a word stands beside another, it wins. **The simplest rule: any `lock` number other than 0.**
- As before, a line names every reason since the line before, in the order of this table. **Two exceptions, new:** `wait` stands only alone, and `retry` isn't named beside `stall`, which already says that it was the second missing dose. They make room for the two new words. The lasting state is in the next line, at most 1.1 s later.
- `armed=0` never comes with `why=none`.
- "CLEAR" is the button at the box: hold for 2 s, then let go. More than 10 s does nothing (5.2). The switch in Xcon is agreed on paper (4.3.1).

**The rest of the line**
- **Why the weighed dose isn't sent:** it belongs to wl-xcon. To store it the juicer would need a way in, and its fibers have none: the light only asks for doses. It could also go stale after a tube change without anyone seeing it.
- **Length:** about 250 bytes normally, at most 500 with every counter full and every reason named (43 ms) [C: `hardware/fast/sim/status_length.py`], with `fw` at no more than 32 characters. **500 is the ceiling agreed with wl-xcon; anything longer needs its word.** Nothing is left over: a new word or field must take its place from another. That is above the agreed cap of 256: **readers need a buffer of 512.** One line is kept because its figures then belong to the same moment, and because wl-sync wants preset, firmware and configuration number on every line.
- **When:** on a change within 100 ms, **once more 350 ms after the last change** (so that a reward can be settled at once); at least every 250 ms during a run; otherwise every 1.0 s (at most 1.1 s). **Silence of more than 2.5 s is a fault.**
- **Before every arming:** the permission `ready` is only given after a complete line with the current `cfg`, `fw` and `conf` has left. The dark lasts at least 3.4 s, so at least two such lines come before the light, and so before the first dose.
- **Settling a reward:** the final rule, agreed with wl-xcon for both rigs on 2026-12-24. Exact text: `docs/fast-interface.md`, section 6. In short:
  - The reader proves a line's age from `up` and its own clock, with three pairs of times. Nothing is booked "not given" on a line that isn't proved new.
  - A break in `conf`, `boot`, `fboot` or `up` starts a new chain; what was open is "unknown".
  - `extra`, `count`, `clock`, `current` or `trip`: "possibly one dose more".
  - **Chair rig:** without a promised delay from the sync box, more doses than sent may be staff doses: "possibly one dose more", not "a dose nobody sent". wl-xcon asks wl-sync for a maximum delay and a running count.
  - **Kiosk:** no staff doses; a hand reward from the console is a normal order with its own number. After a lost result: Stop, then Hello, otherwise 90 s of waiting. Only one reward is ever open.
  - **PRIME and PURGE are in none of the four totals, only in `staff`** (4.2, property 21), so they never look like extra doses.
- **A `conf` that differs from the last one seen** means: check `cfg` and the calibration again before the next reward.

## 6. Timing
250 rpm, 20 ms ramps, 3 ms request filter. "Simulated" covers 12-16.8 V, load 0.05-0.18 N·m with doubled start, and ±0.35 step of encoder error. "Specified" adds 1 step of friction lag and the clocks; **peers use this column.**

| | Simulated | **Specified** |
|---|---|---|
| Dark: single dose, or first after more than 30 ms of light | 79.7-82.5 | **79-84 ms** |
| Dark: first of a run | 69.8-70.9 | **69-72 ms** |
| Dark: middle | 37.5 | **36-39 ms** |
| Dark: last of a run | 47.1-49.4 | **46-51 ms** |
| Dark: second dose, command late | 47-82.5 | **46-84 ms** |
| Dark: first after a rest | 95.4-97.6 | **94-99 ms** |
| Light inside a run | 22.5 | **22.4-22.6 ms** |
| Dark: first after a rest that is also the last of the run (a reward of 17) | 107.1-107.2 | **105-109 ms** |
| **Longest dark of any healthy dose** | 117 | **120 ms** (135 ms at 200 rpm) |
| Dark after stop, fault, disarm, power-up, PRIME, PURGE | - | **at least 3.4 s** (set 3.5), plus 1 s quiet line |
| Pulse to dark, idle | 3 | **at most 5 ms** |
| Pulse to confirmation, idle | 82.7-85.5 | **82-88 ms** |
| 3 / 15 / 137 / 153 doses, one waiting ahead | 0.20 / 0.93 / 8.8 / 9.8 s | |
| 15 doses at 70.8 ms spacing (chair rig) | 1.07 s | |
| Longest time motor on, any spacing 60-400 ms | 1.82 s | cut-off at least 2.09 s |
| Idle | - | 200 ms of light and nothing outstanding |

**The longest dark** holds for a dose that only the safety net accepts, right after a rest and with none behind it: 117.2 ms simulated (132.1 at 200 rpm). With more doses behind it 107.3 (122.3). The other rows are without the net. The first draft said 110 and 130 ms: it had missed a reward that ends with the dose after the rest.

**`T_fault` = 500 ms, fixed for every preset.** Dark for 500 ms or more is never a dose. wl-sync's own rule (a return after more than 2.96 s is not a dose) has 2.84 s of room above the longest healthy dark, and 0.44 s below the shortest fault dark. wl-sync's button pulse goes from 2.7-6.2 ms to 5.9-13.3 ms; its task sends 12.5 ms. Between 120 ms and 3.4 s a healthy juicer never goes dark: that points to the fiber or receiver.

**Against the earlier drafts, for wl-sync:** single 79-83 and 69-78 become **79-84**; last 45-50 and 40-50 become **46-51**; after a rest 145-155 and 90-110 become **94-99**, or **105-109** for a reward that ends there; middle is **36-39**, inside its present figure.

What each project relies on is in `docs/fast-interface.md`.

## 7. Protection and power-on tests
All cut-offs, their logic and the supply switch run on **5 V**. Any one opens the supply switch and pulls both pass gates to 0 V. **Each trip is held by a latch** (cleared only by switching off; the supply windows and the thermal switch are not held): cutting the motor ends the current, so without a latch the timers would let go at once and the motor would restart. How the latch starts: 7.2. The thermal switch lets go by itself, **possibly only 4 °C below opening**. So the microcontroller keeps `hot` for at least 60 s after it closes. It carries 5 mA from 5 V, inside its gold contacts' range.

| Cut-off | Setting | Tested at every power-on? |
|---|---|---|
| Current per phase | **6.0 A for 0.5 ms** | Yes, by an injected voltage |
| Current too high for too long | Filtered (20 ms) above 3.2 A for 60 ms | Yes, the same way |
| Motor on too long | 2.2 s ±5 %. **While a button is held, the mask holds the timer's input low,** not only its output. Otherwise it would have run out during PRIME, and the 20 ms of current after release would trip the latch | Yes |
| Motor on much too long | **25 s ±5 %**, a second chip, never masked. The longest PRIME takes 14.4 s, at 200 rpm 18.0 s; it may act from 23.75 s, so 5.75 s stay free | No: 25 s is too long for each start. Tested at build and once a year |
| 3.3 V window, 9 V below 7.5 V: not held by the latch (7.2) | - | **Window: no. An accepted gap:** it is a second barrier |
| Bracket above 75 °C | Thermal switch in series | Wire break only |
| Permission from the microcontroller | - | Yes |
| Shorted pass transistor | Legs apart, gate off: each phase below 0.2 A | Yes, and after every run |
| Supply switch, and leaks on the motor rail | Rail falls to half through the bleeder in 60-600 ms | Yes, timed at every arming |

- **Timers:** both start from the measured motor current of **either** phase, not from an FPGA signal. They reset after at most 15 ms of zero current; short dips at each reversal are bridged for 5 ms.
- **What the 6.0 A cut and the 60 ms rule do and don't do** [10b, S]: at standstill a shorted pass transistor is cut after 60-100 ms. **While stepping, neither is certain to act,** because the current reverses every 2.4 ms. There is no danger (peaks to 11.7 A at 16.8 V, 24 W in the series resistor, no extra juice), but the fault would stay hidden. The two tests in 5.1 find it: at every arming and after every run.
- The fuses protect wiring, not transistors.

### 7.1 The LTC6994, read
From its data sheet (Linear Technology, edition fb) [V]:
- "If the input doesn't remain high long enough for OUT to transition high then the timing will restart on each successive rising edge." **So it restarts as we need.** When the input falls, the output follows at once: hence the trip latch.
- At power-up it passes the input's state on **without delay**. If current already flows then, it trips at once: the safe side.
- While its setting changes, "the actual delay can take on a value between the two settings". Hence two chips with fixed resistors: 2.2 s (NDIV 2^18, 420 kΩ) and 25 s (NDIV 2^21, 596 kΩ).
- Error ±3.0 % over temperature, ±0.6 % supply, 1 % resistor: ±4.6 %, so ±5 % holds [C].

### 7.2 The trip latch, from switch-on to switch-off
New, 2026-12-24; changed the same day after the independent review. **On paper; the rules were run in a model** (`hardware/fast/sim/trip_latch.py`), which is not a circuit simulation.

**What it holds:** the two current cuts and the two timers, nothing else. "Cut-off now" shows the same four, ahead of the latch.

| Takes "permit" away | Held by the latch? | Afterwards |
|---|---|---|
| The two current cuts, the two timers | **Yes** | Lock `trip` |
| Supply windows (9 V, 3.3 V) | No, only while they are open | Depends on the supply from outside, see below |
| Thermal switch | No | `hot`, ends by itself |
| Permission of the microcontroller | No | As the microcontroller says. It goes at every start for the rail test |

The movement ends in every case and never resumes (4.2).

**How the latch starts.** Two halves of one part, both on 5 V: "enabled" and "tripped". A supervisor on 5 V (at most 4.6 V) clears both, only when 5 V itself starts or falls too low. ("Enable" is used for the latch only, "arming" for the pump getting ready.)

| | "Permit" | Latch |
|---|---|---|
| 5 V starts | off | both halves cleared |
| **Not enabled:** the microcontroller waits for the rails, tests each cut-off and reads it on "cut-off now" | **off, by hardware** | held cleared |
| **Enabled, once,** after all tests, by **a pulse of about 1 ms, then low** | as the table above says | the first cut-off sets it, and it stays |
| 5 V has been off | off | from the beginning |

- **The microcontroller can enable but never disable,** so it can't clear a trip. If it is dead, nothing is ever enabled. A level held high would enable the latch again by itself after a dip of 5 V; hence the pulse.
- **The line to both chips: high = in order; low, open, unpowered or not enabled = tripped.**
- **The line must be low before the latch is enabled, if the microcontroller comes from a power-on reset.** If it is high: locked, `trip`. Otherwise an "enable" stuck high, or a supervisor that clears nothing, would switch the tests off for good, unseen.
- **Only after a reset of its own** (watchdog, software) does a high line mean "already enabled". Then it skips the tests, which would trip the latch.
- If the line is still low after enabling: locked, `trip`.
- A button held at switch-on masks the 2.2 s timer. The test waits until it is released.
- **Not tested at every power-on: the latch itself.** Tested at build and once a year, like the 25 s timer. Once enabled, the microcontroller also locks on "cut-off now", so it notices a trip that the latch missed.

**What the microcontroller does when "permit" goes.** The line, "cut-off now" and "rails in order" each have a flag in hardware that catches any fall, however short. A lock is written first of all, in under 1 ms, then read back. **"The voltage" is the one at the 2200 µF, behind the power button (3.1),** never the packs'.

| What fell | 5 V | The voltage | Result |
|---|---|---|---|
| The line or "cut-off now" | in order | any | **`trip` at once** |
| The same | below 4.7 V | 10 V or more | **`trip` at once:** 5 V itself failed |
| The same | below 4.7 V | below 10 V | Supply gone from outside: **no lock** |
| "Rails in order" only | - | 10 V or more | **`trip` at once:** a regulator failed |
| "Rails in order" only | - | below 10 V | Supply gone from outside: **no lock** |
| **Any of these, and the rail took more than 9 A in the last 10 ms** | any | any | **`trip` at once** |

- **If the supply returns while the microcontroller still runs** and 5 V had dipped, it restarts itself and begins as after any power cut. If 5 V had held, the latch is still enabled and the pump only goes dark, at least 3.4 s. Without this rule a cut of about 60 ms would leave it dead or locked.
- If it still runs after 1 s without the supply: `trip`. That can only be a wrong reading.
- **So switching off and power cuts of any length leave no lock,** as the owner wants ("start again at once").

**3.3 V outlives 5 V by about 3 ms,** so that a trip in the same moment as the loss of 5 V is still stored.
- About 250 µF at 3.3 V [C: 50 mA assumed, from 3.3 to 2.7 V].
- **Only with a regulator whose sheet allows its output above its input.** Otherwise the capacitor pushes current backwards through it. If no such part fits simply, this is left out. **Then the gap is accepted:** a trip in the same millisecond as a failure of 5 V isn't remembered. The dose is `unknown`, the minute's doses are counted, all tests run, no extra juice; what is lost is the person's look.

**The 9 A**
- The mean over 1 ms, only while "run" is on. Filling the 470 µF when the supply switch closes doesn't count.
- **Healthy: at most about 7.8 A** [C: two phases at 3.7 A when cold, plus 0.2 A spread each]. Single peaks can touch 9 A for a moment: 5.5 A in one phase and 3.9 A in the other. Hence the mean.
- **The reading:** INA180 with 50 V/V on 5 mΩ, 0.25 V per ampere, full scale 20 A. Tolerance at 9 A about ±0.5 A [C: offset 0.1 A; gain, resistor, divider and converter together 4 %]. So it acts between 8.5 and 9.5 A, 0.7 A above the healthy start.
- **With a 4.2 A start (3.5) this no longer holds:** healthy would be about 9.2 A. Then the figure goes to 11 A.
- To be shown on the drawn circuit, both phases together (plan, task 4).

**What is left over**
- A fault ahead of the 5 mΩ. There the fuse acts and the motor can't run.
- A fault between about 8 and 9.5 A at which the packs cut out by themselves: it looks like a power cut.
- Both restart as after a power cut; a fault that is still there is found by the tests or trips again.

**A supply that comes and goes** (loose plug, worn pack)
- It can make the pump ready again and again. Without a rule of its own that gave up to 14 starts in a minute in the model, with a steady sender and a cut every 4.7 s. **Each start needs a new request;** none happens by itself.
- Juice: the minute limit counts on through every cut. Beyond the counts only the coasting, at most 0.020 mL a time, about 0.3 mL a minute.
- **The harm is the other way round:** each cut can leave a dose `unknown`, and that counts as given. The animal gets less than recorded.
- With the windows in the latch only cuts of about 42 to 63 ms would have locked; longer ones never did. So the latch was no protection against this.
- **Now the second dose cut off within a minute locks the pump, `cuts`** [O], rules in 5.2. In the model none of the 16 series tried gives more than 2 starts any more, and a single cut of 20 ms to 1.5 s, bouncing or not, never locks.

## 8. What one fault can do
Extra juice beyond what was asked [C].

| Fault | Found by | Extra |
|---|---|---|
| FPGA steps by itself | Microcontroller | about 0.01 mL |
| Same, microcontroller dead (two faults) | 2.2 s timer | about 2.5 mL |
| FPGA invents requests | Accepted pulses against the raw line | at most 1 dose |
| FPGA clock stops | Heartbeat | none |
| Limiter transistor open | Current test at arming; when standing the current cuts. **While stepping perhaps only the 2.2 s timer or the next arming** | none; peaks to 11.7 A |
| Pass transistor shorted | At arming, and by the leg test after a run (at the latest after 16 doses) | none |
| **Leak from the motor rail, 0.1 A or more** (with 14.4 V about 1.4 W and more) | Timed rail fall at each arming | none |
| **Coil wire leaking to the box while running** | Not seen: the rail test runs with the coils off. Yearly insulation check | none; noise, heat |
| Sense resistor or its wiring, one phase | Rail current against the phases, at arming. Meanwhile the timers use the other phase | none |
| Broken coil wire | Current test at arming; otherwise a missing dose | at most 1 dose unknown |
| Supply switch shorted | Only at power-on | none by itself |
| Gate rail low | 7.5 V cut | none; stall |
| Encoder dead, cable off, encoder slips | No confirmation: missing dose, tried once more, then locked | at most 2 doses, booked `unknown` |
| **Tongue or rotor broken** | **Not seen**: confirmed, not given | none; **too little juice** |
| Clamp screw of the adapter loose | The pin drives after at most 12° | none; one dose may be short by up to 9 µL |
| Empty bottle, air in the line | Float switch and air sensor if fitted, otherwise not | none; too little juice |
| CLEAR stuck, or a supply lost or back | It must be seen released, then pressed for 2 to 10 s and let go, with all rails in order (5.2) | none |
| CLEAR's wire shorted to ground after the lock, and staying so | More than 10 s don't count (5.2) | none; the lock stays |
| **Same, but the short opens again after 2 to 10 s** | **Not seen:** it looks like a press | none; the lock is gone without a look |
| Motor rail lost in a movement (cut-off, thermal switch, permission) | "Permit" at the FPGA: the movement ends and never resumes (4.2) | at most 0.020 mL from coasting |
| 5 V dips, the trip latch is lost | The lock in the FRAM; the line's fall is caught (7.2) | none |
| "Latch enable" stuck high, or the supervisor clears nothing | The line is high at a power-on: locked, `trip` (7.2) | none |
| "Latch enable" stuck low | The line stays low: locked, `trip` | none |
| CLEAR's wire touches PRIME's or PURGE's | CLEAR doesn't count while one of them reads pressed (5.2) | none |
| Plug of the encoder or thermal switch shorted | Its own series resistor or limiter keeps 5 V up; missing dose, or `hot` | at most 2 doses, booked `unknown` |
| Supply comes and goes | The second dose cut off within a minute: locked, `cuts` (5.2) | at most 0.020 mL a time; at most 2 doses `unknown` |
| Number line broken or stuck | Checksum; the FPGA's report. The minute counts as used up for 60 s after each start | none |
| **Writing to the memory hangs** | Read-back, within 20 ms: locked, `memory` | none; one dose may be unfinished |
| Wrong number, at a power cut (two faults, or wrong arithmetic in the firmware) | Tests only | at most one full limit too much **per restart** |
| **Sender never pauses for 1 s after a dark** | `why=quiet`, no lock | none; **no juice** until it pauses |
| Fourth fiber (4.3.1) broken or dark | `rx` doesn't rise at the session's test message | none; no unlock, **no stop** |
| Same, flickering or stuck at light | Not a message, so it unlocks nothing. 50 ms of light = pause, 2 s = locked, `stop` | none |
| An old or repeated unlock message | The number no longer fits | none |
| FPGA restarts alone | Heartbeat: locked, `clock`; `fboot`. The doses of the last minute count as just given (5.3) | none; the running dose is unknown |
| Power or FPGA fails between shaft and counter | Restart counts | at most 1 dose given, not counted |
| Light output stuck on | AND with the microcontroller; no dark, so no count | none |
| Light LED or fiber dead | Always dark: not ready | none |
| **False light on the fiber** | Kiosk rules; totals compared | none; a dose may go uncounted |
| **Pulse seen twice** | Sent and given differ | **1 dose** |
| Request line stuck high | One dose, then not ready (`why=quiet`) | 1 dose |
| **Request line sticks again and again** (slow kind of the sync box's double fault) | The third time within 10 minutes: locked, `stuck` (5.2) | about 3 doses, 0.2 mL |
| Sender repeats | Volume limit | up to 20 mL in a minute, then locked |
| **Sender asks steadily for less than 20 mL a minute** | **Not seen.** The owner wants no longer limit in the pump; the sync box is to get a stop of its own, not designed yet (section 11, point 10) | without end, until a person stops it |
| PRIME wire shorted, **also by touching a speaker wire** | 216 quarter turns (240 after the weighing), then stop. Speaker and buttons have separate plugs, 80 mm apart on the board, and separate cables along different walls | about 14-16 mL, once |
| Same, and the FPGA's count fails (two faults) | 25 s timer, at the latest after 26.25 s | up to about 30 mL, once: the timer sets this, not the count |
| Wrong tube | Not seen by the pump. Only one type in stock, size checked at every change [O] | bore 3.2 mm instead of 2.4: 1.6 times the record; bore 1.6 mm: about half |
| Tube burst or open | Not seen by the pump | bay fills; none at the spout, or a siphon if the bottle is higher |
| **Damping part open** | Not seen; current rings at 11 kHz | none; more noise |
| **FPGA's report freezes** | `up` stands still for 100 ms: locked, `count` | none; totals aren't shown as new |
| Sounder shorted, open or wired to the box | Not seen | none; no tone, at most 5 mA |
| Volume knob or its wires shorted or open | Not seen | none; tone silent, or fixed at full volume (53 dB) |
| Sound op-amp shorted across its supply | Not seen | none; at most 50 mA from 5 V |
| Tone stuck on, or missing | Heard by staff | none; the light and the counts don't depend on it |
| Pack cuts out at start | Restart counter | none; dose unknown |

Broken tongue: **only looking finds it,** when no juice comes at the spout (the owner, 2026-12-24: "Visual inspection only. Weigh sensor as a revision down the road"). The maker offers a rotation sensor in the head [V]; not planned.

## 9. Mechanics
### 9.1 Pump shaft, block and lever test
**Drawings: `hardware/fast/mech/shaft-parts.pdf`; solids: `hardware/fast/mech/cad/*.step`.** Checked in the 3D model: no part touches another where it shouldn't, also with ±0.5 mm along the shaft; two planted clashes were found.

- **No ready-made part found.** The maker's manual lists none, and I found no shaft, adapter or coupling for this head on sale. The maker's own pages refuse automatic reading, so a question to them could still turn one up.
- **Adapter** (stainless 316L, 48 g): a clamp on the 6.35 mm shaft that ends in the 3.40 +0/-0.05 mm tongue. The motor's shaft isn't machined.
- **Block** (aluminium, 60 × 60 × 20 mm): holds the motor 23 mm behind the head's seat, because its shaft is about 10 mm too long. The same part carries the 22 mm centring ring and the 38.15 mm recess, so head and motor are in line within 0.05 mm.
- **Test set for the starting force:** a rod with the same tongue, a second bearing in the motor's place, a grooved disc (string at 100 mm) with marks every 15°, and a plate. It uses the juicer's own block. A lever would only pull fully at one angle; the disc pulls the same at every angle. **Order the test set first, the juicer's adapter after the rod has fitted the slot.** The empty set may take up to 20 g (0.02 N·m); it isn't subtracted. Marks are always approached in the pumping direction, because a rotor turned back rests differently on the tube.

**Can it slip or loosen?** [C, by hand; friction 0.10, half the screw's force lost in bending the clamp, both A]

| | |
|---|---|
| Clamp carries | at least 1.9 N·m. The motor can't give more than 1.20; the pump needs 0.18-0.36 at start |
| If the screw loosens | A pin across the shaft's flat drives by shape after 2-12° |
| If it wants to travel | The block's web in front and the motor's boss behind stop it after 0.8 mm |
| Tongue at 0.5 N·m | 25 MPa shear, 49 with the notch; at the motor's 1.20 N·m 118. I assume 316L bears about 100 MPa endlessly, so 2 times at the design load. A stalled motor loads it far less often |
| Thousands of starts | The screw isn't in the torque's path; thread locker and a paint mark. Look at it at each yearly check |

**Uncertain:** where the tongue's tip belongs. Tip at 8.25 mm (7.7-8.8 with all tolerances) from the head's seat; allowed 6.0-8.5 if the drawing is read literally with our 3 mm wall, 8.0-10.5 if scaled. **Measure the slot in the first head before the parts are ordered**; that takes minutes.

### 9.2 Does the box hold?
**No. With everything drawn, the present Gainta box no longer holds; use the Hammond 1550N** [O]. It costs about the same.

| | Gainta | **Hammond** |
|---|---|---|
| Board | L-shaped, 20,500 mm² | **175 × 138 mm with one notch, 24,000 mm²** |
| Filling, counted part by part [A] | 47 %; **54 % with 15 % for what I forgot**: above the limit of 50 | 40 %; **46 %** |
| Resistors | No place off the heat bracket without covering the board | Free floor beside the motor |
| Putting the board in | Must be tilted; not proven | Goes in level and slides forward |

The Hammond costs: a new hole plan, a conductive gasket to be added, only IP54 [R], 250 × 250 mm on the shelf instead of about 257 × 156.

### 9.3 Floor plan
See `hardware/fast/mech/floorplan.png`. A script checks every part drawn against the others, the box, its screw bosses and the board: **no clash**; a planted one is found.

| Item | Size and place (box X, Y in mm) |
|---|---|
| Board | X 52-227, Y 100.6-238.6 |
| Head | X 4.5-46.5, Y 14-78, height 12-76; axis 42.6 high |
| Wall between wet and dry | X 46.5-49.5, to 86 mm high; its foot lies under the board |
| Block, motor, encoder | X 49.5-69.5, to 125.9, to 141.8. Encoder plug and motor leads leave upwards. The 22 mm longer motor would still fit, but only with the resistors moved |
| Heat bracket | 152 × 70 mm at Y 88: 2 pass and 4 bridge transistors in one row at the board's edge |
| Series resistors | On the floor plate, X 150-221, Y 4-63 |
| Tube | Leaves the head **downwards on both sides**, about 20° [scaled from the maker's photos]. So the inlet gland is 37 mm up and the outlet union 30 mm; no sharp bend |
| Drain | In the wet strip's floor |
| Fiber ports | Front wall, X 164, 186, 208. **The fourth sits at X 142,** below the CLEAR button. It overlaps nothing in the placement trial and leaves 3 mm to the nearest part; 55 % becomes about 56 % [C]. The drawings don't show it yet |
| Buttons | Front wall, 62 mm up: PRIME, PURGE, PURGE that stays in, CLEAR, power. 36 mm above the board: only low parts under them. **Depth behind the wall, from the makers' drawings:** PRIME, PURGE, CLEAR 10.5 mm (13.0 less the wall); PURGE that stays in 19.1 mm [R, V]; power about 22 mm [V in part, lug A]. With 30 mm kept free, 8 mm or more remain for the wires |
| Volume knob, sounder | Front wall, 62 mm up, X 192 and 216, right of the power button. Knob 10 mm hole; sounder flush in a 14.6 mm hole (it is 14 ±0.5 mm) in a printed holder with a sealing ring, its closed face outside |
| Battery feedthroughs | Right wall, 60 mm up |
| **Packs** | **On their own carrier plate, 206 × 131 mm, beside the box**, with a 10 A fuse at each plate and at most 0.3 m of twisted, shielded cable. They don't fit on a wall |

- **Order of assembly:** wall with block; board with heat bracket, level, then forward into the port holes; motor with its adapter; resistors; pump head; feedthroughs last. The heat bracket no longer has to pass a tilt.
- **Not proven:** the board's filling (only a placement does that), the box's real wall taper, the tube's slope.

### 9.4 Placement trial (Step 10c)
**The board holds, with room to route.** 551 real KiCad footprints on 175 × 138 mm with the notch: `hardware/fast/placement/placement.png`. The circuits aren't drawn yet, so the numbers of small parts are my estimate [A], on the generous side; the types and sizes are real.

| | New board | Today's board, finished and routed [R] |
|---|---|---|
| Size | 175 × 138 mm | 175 × 138 mm |
| Area taken, parts with 0.25 mm around | **55 %** (52 % before the re-check's parts) | 53 % |
| Pads | 1,629 | 1,626 |
| Copper layers | 4 | 4 |

- **My own check and KiCad's design check both find no overlap** and nothing over the edge or in the notch. Tall parts (over 35 mm) stay out from under the buttons. The capacitor is 27 mm.
- **This is over my earlier 46 %**, which was counted without the test posts, straps and clearances now in it. It also passes the 50 % at which the review wanted the Hammond: right choice, and **no larger board fits this box**.
- **Why it should route:** today's board is as full, has as many pads and is routed on 4 layers. Place both motor drives first: their wide tracks decide. **It isn't proof:** the wide 7 A tracks need area too. If it gets tight, 20 of the test posts can become flat pads.
- **Watch the edge at the bracket:** the leads of its six transistors come through the board only 3 mm above the bracket's foot, which is bonded to the box. Cut them to 1.5 mm and put an insulating sheet between.
- KiCad's check was tested with one chip put on top of another: it found it.
- The mounting hole beside the right-hand pass transistor had to move 2 mm.

## 10. Knobs and test points
Resistors or links: start limit 2.5-5 A; run limit 2.0-3.5 A; series resistor 0-3 Ω; link across the pass transistor; gate pull-up; gate and base resistors; damping network; op-amp loop unfitted; over-current 5-10 A and 0.1-2 ms; long-current rule 30-150 ms; timers 1.5-3 s and 20-30 s; low pack 11-13 V; thermal switch on a plug.
FPGA: section 4.1. **Three pairs change together:** speed and rest count; start current and over-current cut; weighed dose and the two volume straps.
Test points: sense, gate and drain of both phases; four coil ends; motor rail before and after the switch; 9, 5 and 3.3 V; each cut-off; encoder; clock; heartbeat; light; request. Current-probe loops in both phases and the pack lead. 5 spare FPGA pins, after the fourth fiber's input, the number line and "permit" (4.3), and the spare pins of the 64-pin microcontroller; a bench input for steps, disabled when the lid link is out.

## 11. Welfare points for the owner
1. **Limits as decided by the owner:** 20 mL a minute, 10 mL per reward, 15.7 mL per press of PRIME or PURGE. Until the weighing they are about 18, 9 and 14 mL; then the counts are raised to the limits. The new review must cover all three. After the weighing up to about 21 mL can come in one minute with a full queue (1.1); accepted by the owner. PRIME never with an animal at the spout.
2. The smallest reward is **about 0.065 mL** instead of today's 0.05 mL.
3. **1 mL comes in about 0.92 s**, about six times faster than today (1.1 against 0.17 mL/s; about seven times against the slow pump's sustained 2.88 doses a second, 0.144 mL/s [C]): **full speed from the first session** [O], against the recommendation. A person watches at the spout in each animal's first session only [O]; any coughing or choking stops the session.
4. A pulse seen twice gives one extra dose.
5. A broken pump tongue, a wrong tube, a burst tube and an empty bottle are not seen by the pump. **The owner chose looking only,** against the recommendation; a weight sensor may come with a later revision. A tube of 3.2 mm bore makes every limit 1.6 times too high until someone notices it: about 16 mL per reward, 32 mL a minute. Accepted by the owner, with a protection: the lab stocks only the right pump tube, and staff check the size printed on it at every change. **Not verified: that the size is printed on this tube.** None of our sources says so. It is looked at when the first tube arrives (plan, task P2).
6. After every lock the animal gets nothing until a person holds CLEAR for 2 s [O] and lets go, or uses the switch in Xcon the owner wants (4.3.1). Switching off doesn't help. **Nobody near:** Xcon alerts, and a named person looks at animal and juicer within 30 minutes [O].
7. **Decided:** after one missing dose the pump is ready again by itself after about 5 s. A second one within 100 doses locks it. The missing dose is recorded as unknown and never given again. **It counts as given in the animal's daily juice** [O]; the animal may have had slightly less.
8. After a power cut the pump is ready again in about 5 s [O], and the 20 mL a minute still hold. Only if the minute was nearly used up does it refuse, for at most about 65 s if the request line is quiet for 1 s (5.3).
9. With a PRIME button stuck *and* the counter broken, up to about 30 mL once: accepted by the owner. With the dose logic *and* the watching microcontroller broken, about 2.5 mL.
10. **Anything that asks steadily for less than 20 mL a minute isn't stopped by the pump.** The owner wants Xcon to add up the total per animal and day and to **warn only**. So the warning, and a person who reacts, are the whole protection against a slow total that is too high; nothing stops by itself. The owner wants no limit on a longer-term total in the pump (2026-12-24). **Example: a double fault in the sync box** (wl-sync's simulation, corrected by its own review on 2026-12-24; the figures for the 206 pairs and for ending them are being repeated there).
    - **206 pairs of failures never stop: 198 fast ones and 8 slow ones.** The fast ones: the circuit that counts the commands sent (U125 there) and the first "pump ready" timer, U123, stuck at ready give at most 208 doses or 13.6 mL a minute; the other kind, U121 and U125, up to 135 doses, about 9 mL. The timer's failure reaches one of wl-sync's four alarm lines, but no software reads them yet; U125's reaches none.
    - **The 8 slow ones appear only with this pump:** about 11 doses a minute, up to 44 mL an hour, with nobody pressing. Neither holding the line nor switching off and on ends them; unplugging the reward fiber does. **With the lock `stuck` they end after about 3 doses** (5.2) [S: our rules; not yet in wl-sync's model].
    - **Holding the line, or switching off and on, ends the 198 only if nobody presses that box's reward button meanwhile.** A press from about 1.6 s before the release on starts the run again in 42 of the 198. The same goes for a press while the pump is off or still dark. A hold must last 0.75 s or longer.
    - **To stop it, in this order:** switch the pump off at the front; **unplug the reward fiber before switching on again;** don't press that box's reward button, also not while the pump is off or dark; take the box out of use until it is repaired. Unplugging alone also stops it, after at most the 16 doses already accepted. A person or the task software has to notice it.
    - **Planned on the sync box's side, as wl-sync reports the owner's answers** (to be confirmed with the owner before anything is ordered): a stop of its own, so that no pulse comes without an open sequence and none lasts longer than about 6 s; **not designed yet.** It also reads its dose dial back and compares it with the number staff enter. **Until its stop and the fourth fiber are built, the staff steps apply.**
11. Each arming may move up to 0.003 mL.
12. **The speaker and the pump make a sound at each reward.** If the animal can hear either, it may learn from it. **The owner accepts the pump's own sound;** it is noted as part of the setup. The listening test in the booth before the first session stays (3.7).

## 12. Verification plan
| Step | What must be shown |
|---|---|
| Before the board is ordered, not before the schematic | **Slot measured, then the lever test** (`hardware/fast/mech/lever-test.pdf`). Done in 10c: data sheets, placement trial, limiter with the makers' models |
| FPGA and microcontroller | Section 4.4 proven; each property also shown to fail when the logic is broken on purpose; simulation against the peers' models. **Microcontroller and FPGA simulated together, with slow passes of the loop, single false edges, and requests during a closure** (the cases that found false stops in the slow design's firmware); every check also removed once, to see that a test fails |
| Board, no motor | **9 V up before 5 V: pass gates stay below 2 V.** Rail off, driver inputs high: rail below 1 V. A resistor of 100 Ω on the rail: found at arming. Every cut-off, every power-on test, each supply fault. **The latch (7.2):** 9 V and 3.3 V out of their windows for a moment, with good packs: locked. **Power cuts of 20 to 200 ms: no lock.** Latch enable held high at switch-on: locked. 5 V dipped to 0-4.5 V for 10 µs to 1 s, before, with and after a trip: `trip` kept, except in the one case named there. Switched off 100 times: no lock. "Permit" taken away in a dose and in PRIME: nothing resumes. **Supply cut in two doses 10 s apart, and with the power off for an hour between them: locked, `cuts`. Once, with a bouncing plug: no lock** |
| Board and motor | Both currents, 5-45 °C; no oscillation; torque with the disc and weights; 1,000 single doses and 100 runs at 12.0 V |
| Faults provoked | Every row of section 8 that can be made. **A link across a pass transistor: found by the leg test after the first run.** PRIME pressed during a run and after a missing dose: totals unchanged by it. **PRIME for longer than 2.2 s must not end in `trip`.** FPGA's report stopped: `count` within 0.2 s |
| Volume | Once per juicer: 1, 2, 3, 15 and 137 doses weighed, a + b × N fitted, straps set. Pass: every point within 5 % of the line |
| Power cuts | Off during a dose, in the lock and during a memory write, 100 times: lock kept, totals at most 1 dose behind. **Again with a steady sender, each chip restarted alone, the number line cut, the memory spoiled and its writing blocked: never more than the limit in any 60 s** |
| Rest | Tube clamped overnight, then start. Drift over 10 minutes |
| Pack | Old, cold, 20 % charge: 100 starts |
| Fiber | Kiosk receiver at 22.4 ms of light and 36 ms of dark. Reward line held for 2 s three times in 10 minutes: locked, `stuck`; twice, or once with short breaks: no lock. Stop and unlock on the fourth fiber (4.3.1) |
| Noise | Recording setup, pump on and off, volume knob up and down, at the real distance |
| Sound | Listening test in the closed booth (3.7); highest knob position marked |
| Heat | Two 10 mL rewards, then an hour of normal use, at the warmest room |

## 13. Cost per juicer
Without VAT, from prices read on 2026-12-24. Single prices are left out of this public document.

| | |
|---|---|
| **Total** | **about €1,350, ±€150** |
| The owner agreed to | about €1,310 |
| Difference | **€40 more:** about €31 for the speaker, the rest for the drivers and the day's box price |
| Not included | **The fourth fiber: receiver, cap, cable, and its sender at Xcon's computer** (new); assembly, two pack plates, two packs, a charger; and once for the lab the test set with disc |

- The total starts from the slow design's priced parts [R], takes out its pump, drive and logic, and adds the parts of section 2.
- Estimated, not read: brackets, capacitors, fuses, wiring, the shaft adapter and block, the larger heat bracket, the pack carrier, the gasket [A].
- I assumed that the slow design's figure includes its pump. If it doesn't, the total is about €180 higher.

**Low stock:** motor 5, buffer capacitor 35, box 32, knob 84.

**Three ways to save**

| | Gives up |
|---|---|
| **1. One battery pack** instead of two (outside the €1,350) | Changing packs without stopping, half the running time, and the reserve if one pack is weak at start |
| **2. Shaft parts for 4-5 juicers in one order,** or from a workshop you can use | Money tied up. If the first head shows a wrong dimension, all sets are wrong: so only after the first juicer works |
| **3. Series resistors in transistor size** (1 Ω, 30 W, MP930) instead of the large ones | Reserve in a fault. Its sheet [V]: 30 W with the case at 25 °C, down to nothing at 150 °C. The 24 W of a shorted pass transistor is allowed only up to a 50 °C case, which a warm floor plate can pass |

I advise none for the first juicer, and number 2 from the second on.

## 14. Open questions
**Decided by the owner, 2026-12-24:** the Hammond box with the packs on a plate beside it, at about €1,310 (without packs, plates, charger and assembly); one retry after a missing dose, then the lock; a speaker with a volume knob for staff at the box; PRIME and PURGE at most as much as 5 m of 2 mm tube hold; the counts raised to the limits after the weighing; the status line begins with `XREWARD`; **no limit on a longer-term total** in the pump ("No, the minute limit is enough"). **Later the same day, on the welfare draft's questions:** no wait after a power cut; CLEAR for every lock, or a switch in Xcon; looking only, no weighing at a tube change; Xcon adds up the daily total and warns only; an alert and a person within 30 minutes after a lock; an unknown dose counts as given; full speed from the start; a watcher in the first session only; 30 mL in the double fault and the pump's sound accepted; one tube type in stock and its size checked by eye; about 21 mL in a minute accepted; every lock may be cleared from Xcon (after `trip` with the power off first), once a person has looked, in person or on camera, and confirmed it by name; **a lock at the third stuck reward line in 10 minutes, and at the second dose cut off by the supply within a minute.** Words and what was said with each: `docs/animal-welfare-review-fast.md`.

**Owner**
0. The estimate is now about €1,350 with the speaker, €40 more than agreed, **and the fourth fiber isn't in it yet** (section 13).
1. Machined parts: measure the slot in the first pump head, then order the test set with the block (it is used in both), and the adapter once the rod fits?
2. The points still open in `docs/animal-welfare-review-fast.md`, and its signature.
3. **To be confirmed, before anything is ordered:** the answers that wl-sync reports: the stop on the fourth fiber, the lock after 2 s of it, a stop of the sync box's own, and the dose dial read back.
4. **To be told:** if the random generator or the memory fails, the lock has no number, and only CLEAR at the box ends it. That is one more exception to "All from Xcon", besides `trip`.

**Peers**
Agreed on 2026-12-24: wl-sync and wl-xcon accept the status fields and the 512-byte buffer. wl-sync logs unknown `why` words and passes them on. wl-xarcade's receiver samples every 0.1 ms and separates 18 and 30 ms with about 0.2 ms of error (its calculation), so 30/18 ms stands.

1. wl-xcon: the limits after the weighing with a + b × N (1.1).
2. **Agreed on paper on 2026-12-24 by wl-xcon and wl-sync:** the serial message (4.3.1) with `lock=`, `rx=`, `HELLO` and the stop; 500 bytes as the ceiling of the line. wl-xcon also agrees to our two alerts, on a silent line and on a pump not ready for 70 s; they are our proposals, not the owner's words. **Still to be told:** random lock numbers, `lock=1`, `stop` among the staff words, the locks `stuck` and `cuts`, `wait` only alone, at most two holds in 10 minutes. wl-sync relies on at least 3.4 s of dark after any stop or power cut; that stays.
   **To be answered by wl-sync:** does the line stay high for 1 s or longer, then low for 1 s, in each round of its 8 slow pairs?
3. wl-sync: reran its faults with these figures, nothing worse in kind. It lengthens its button's pulse to 5.9-13.3 ms; our limits are in 4.2.

**Bench, or first board**
1. Start torque after a night's rest (lever test). 2. Noise. 3. Pack at start. 4. Dose by weight. 5. Short against long rewards. 6. Drift without hold.

**Before the board is ordered** (the schematic can start now)
1. Slot measurement, then the lever test. 2. Part number 013.5000 or 013.6000: read it on the first head's label.

**Delivered with the firmware, before wl-xarcade's bench day**
- **A decoder of the fast pump's light, for wl-xarcade:** turns the light's times into doses by section 6. With test recordings: single doses, runs, a rest, a missing dose, dark after a stop, a ready light that is not a dose, light flicker. Real time, so in Rust.

**During the schematic and layout**
1. Real number of small parts against the 551 of the trial. 2. The limiter again with the real layout. 3. Ringing at the first board: measured with a disturbed current, damping fitted. 4. **The 25 s timer could be shorter now:** set to 20 s it acts from 19.0 s, and the double fault gives about 23 mL instead of 30 [C]. One resistor. **At 250 rpm only:** if the weighed dose is 10 % smaller, PRIME takes 16.0 s, but 20.0 s at 200 rpm, and the timer could cut it off. The 25 s timer is right for both.

**Later, not designed now:** a weight sensor, as a revision (the owner: "Weigh sensor as a revision down the road").

## 15. What the schematic step needs
KiCad 10, one top sheet and ten sheets below it; the phase drive is one drawing used twice. Every part gets its order number, maker and DigiKey number when it is placed.

### 15.1 Sheets and blocks
| Sheet | Blocks |
|---|---|
| 0 Top | The sheets below, lid link, board-to-box ground point, mounting holes |
| 1 Packs and motor rail | Two pack inputs, LTC4414 pair, main switch, 2200 µF, reading of its voltage, supply switch, 5 mΩ with INA180, 470 µF, 24 V clamp, bleeder, rail voltage reading |
| 2 Small rails | 9 V, 5 V, 3.3 V, each with test point. 9 and 5 V branch off before the supply switch; 3.3 V is made from 5 V, with about 250 µF if its regulator allows it (7.2) |
| 3 Phase drive (A and B) | Driver with 47 Ω, 1 µF, 18 V zener and **10 kΩ at each input**; bridge with 12 V zeners; damping; terminals for 1 Ω and coil; pass transistor; limiter; sense resistors; start/run offset; hold transistor BSS138; 1 kΩ and BAT54 to the TLV9002 |
| 4 Cut-offs | 6.0 A, 3.2 A long, 2.2 s and 25 s timers with the button mask, supply windows, thermal switch, permission, trip latch with its "enabled" half and the supervisor of 5 V (7.2), injected test voltage, "permit" and the switch's gate |
| 5 FPGA | Supply, 25 MHz clock, straps, programming plug, 5 spare pins, the number line, "permit", the fourth fiber's input, bench input |
| 6 Microcontroller | Supply, 8 MHz clock, FRAM, analog inputs behind their dividers, both "run" inputs, "cut-off now", "rails in order", "permit", the light, "latch enable" (out), the number line (out), the pin of the fourth fiber's input, watchdog, programming plug |
| 7 Fibers | Request in, light out with its AND gate, status out, unlock and stop in (the fourth fiber) |
| 8 Encoder and buttons | Encoder plug and buffer, PRIME, PURGE, latching PURGE, CLEAR, power button; filters and clamps |
| 9 Sensors | Air and float with their straps, thermal plug |
| 10 Speaker | Knob, op-amp, sounder, clamps (3.7) |

### 15.2 Order of work, and the test that closes each block
| # | Work | Closed when |
|---|---|---|
| 1 | Symbols and footprints: all pins of all chips and power transistors against the sheets | A second reading of every pin table agrees. Placeholders of the placement trial replaced |
| 2 | Signal list: name, from, to, level, state when blank or without supply. Pin plan of FPGA and microcontroller | Every signal between 9 V, 5 V, 3.3 V and rail has a safe state for "one supply missing". Microcontroller: the 64-pin type |
| 3 | Sheets 1 and 2 | Simulated: switch-on current, rail fall 118-391 ms healthy and under 60 ms at 0.1 A, one pack pulled out. Voltage limits listed at 16.8 V |
| 4 | Sheet 3 | Netlist from KiCad simulated with the makers' models: currents within 0.1 A of 3.4; phase margin at least 60°; leg test 0.00 A healthy, above 2 A shorted; 9 V first: gate below 2 V; heat per part |
| 5 | Sheet 4 | Truth table of every cut-off and the latch, and each single supply missing, from switch-on to switch-off (7.2). Thresholds with tolerances: 6.0 A, 3.2 A for 60 ms, 2.09-2.31 s, 23.75-26.25 s. PRIME for 14.4 s (18.0 s at 200 rpm) doesn't trip; each trip stays until switched off |
| 6 | Sheets 5 and 6 | The FPGA's pin file and the microcontroller's pin map made from the schematic, not by hand. Blank chips: pass gates low, light off |
| 7 | Sheets 7 to 10 | Fiber current and levels; each outside wire shorted to 0 V, 5 V, the box and its neighbour, on paper; speaker plug far from the PRIME plug |
| 8 | Top sheet, KiCad's electrical check | No error, each warning explained. Every row of section 8 traced to a net. Part count against the 551 of the trial (now 555 with the four 10 kΩ) |
| 9 | Independent review of the schematic | No serious finding open. Then the parts list with stock, then the placement |

- **Work that can run beside it:** the FPGA's logic with the proofs of 4.4, and the microcontroller's code. Both need only the signal list (2).
- **Needs the pump head first:** nothing in the schematic. The lever test can only change the start current (one resistor), the ramp (a setting) or, above 0.48 N·m, the motor. So the board isn't *ordered* before the test.
