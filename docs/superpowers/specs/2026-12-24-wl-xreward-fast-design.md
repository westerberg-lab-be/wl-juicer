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

**The owner's principle for every safeguard, typed on 2026-12-24:** "I want as many safeguards built into software, not hardware, as possible. I don't want to encounter a safety check that causes the device to be useless does that make sense?"

What follows from it, in the whole design:
- **In hardware only four things stay** [O]: the fuses (one in each motor phase since the third review, 7.1), the current limit of each motor phase, the power switch, and the rule that both chips must agree before the motor turns.
- **The pump locks only when the animal may have had too much juice** [O]: minute limit, stuck reward line, extra movement, deliberate stop. Everything else alerts, and the pump tries again by itself.
- **If a self-test, a sensor or the memory fails, a named person can let it run anyway,** up to 12 hours [O] (5.5). That passes over *readings* that are out of range, never over a guard that ends a movement [K].
- **The limits can be changed from Xcon** [O], up to a fixed bound (5.6).
- The states that still give no juice, each with its way out: 7.3.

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

**Rewritten on 2026-12-24 after the owner's principle.** The tables below this one are history: where they name cut-offs, timers, a latch, straps, a thermal switch or a lock after a failed check, that is gone.

| Gone | Instead |
|---|---|
| Both hardware timers (2.2 s and 25 s) | Nothing in hardware [O: "Drop the timer too", **against the recommendation**]. What that risks: 7.2 |
| Comparators for current and supplies, trip latch, supervisor, injected test voltage | The microcontroller reads the same values and stops the movement (5.1) |
| Thermal switch | A temperature sensor, read by the firmware |
| Straps for the counts; link and input for the bench | Settings, changed from Xcon (5.6) |
| The lock `trip` with the power off for 10 s; the locks `stall`, `cuts`, `count`, `current`, `clock`, `memory`; the word `preset` | An alert and a new try (5.2), or "run anyway" (5.5) |
| `lock=1`, which only the box could clear | Every lock has a number, so Xcon can clear all of them (5.3) |
| Air sensor and its plug | Nothing: the owner chose looking only [K, recommended here] |
| One 3.3 V regulator for both chips | One for each chip (3.1) |

**Changed after the fourth review** (2026-12-25, [K] unless marked): slow windows for PRIME and PURGE [O], and buttons without effect once the fills are used up (4.2); "run" may come on only with a reason, and confirmed doses add no lateness (5.1); the start test repeats one count (4.3); the warning `phase` (5.4).

**Changed after the short look at that** (2026-12-25, [K]): a held button must be let go before it counts again (4.2, property 27); `ALIGN` is expected once at each arming (5.1); doses up to about twice the size aren't seen with a failed encoder, not two thirds too large (5.1). **From wl-xcon's answer:** one end time for all checks that are run anyway (5.5).

**Changed with the pin plan** (2026-12-25, [K]): the microcontroller counts the commanded steps itself, without the encoder (5.1). Single doses up to about twice the size no longer go unseen with a failed encoder. The word `watch` also stands for this count (5.4).

**Changed after sheets 1 and 2 were drawn** (2026-12-25, [K]): one 3.3 V regulator that passes 5 V on no longer reaches the other chip's pins above their limit (3.1.1, 7.2); two parts more in the power path (2); 400 ms for the rail's fall (5.1); what a shorted supply does (7.2, 8, 12). Figures: `hardware/fast/kicad/power.md`.

**Changed after the fifth review** (2026-12-25, [K]): what the step count is judged against, the check of the leg states, how the count is copied (5.1); the FPGA can't raise a permission (3.1.1); two manuals read (4.3, 5.7).

**Changed after the sixth review** (2026-12-25, [K]): each permission reaches the FPGA behind 33 kΩ, not 47, and has 10 kΩ to ground at both ends (3.1.1); the FPGA acts on a missing permission after 10 µs, not after one clock (4.2, 4.4); the lines with pull-ups at the FPGA's 3.3 V aren't believed while its heartbeat is missing (5.1); two rules more for PROGRAMN (4.3).

**Changed after sheets 1 to 3 and the seventh review** (2026-12-25, [K]): the fiber ports have a 5 V of their own, and what follows if it fails (3.1, 7.3); the FPGA is restarted once after every start of the microcontroller, whose brown-out reset is switched on (4.3, 5.7); the warning `switch` (5.1, 5.4); figures of the phase drive from sheet 3 (3.3, 3.4, 7.1); sense resistors of 5 W (2, 7.1, 8); what follows when count and levels can't be read (5.1). Figures: `hardware/fast/kicad/power.md` and `phase.md`. Sheet 3 passed its review (the eighth). **From that review:** more rail current than the phases show is now `current` (5.1); what is left with three faults, and what the layout must do (7.1, 8).

**Changed after sheets 4 to 6 were drawn and sheet 4 was reviewed** (2026-12-25, [K] unless marked): 68 kΩ at the microcontroller's pins on both "run" lines and the light, so that it can't give the FPGA's yes (3.1.1); no pull inside the FPGA at the permissions (3.1.1); two resistors ahead of the supply switch's transistor (3.1.1); the run current and its sense peak (3.4); 2 W at the damping resistor (3.2); a motor rail that doesn't come up is `supply` (5.1); "ready but dark" for the reader (8). [O]: "run anyway" stays allowed while `switch` stands (14).

**Changed after the tenth review and sheet 6** (2026-12-25, [K]): the microcontroller reads the fiber ports' 5 V; what it reads decides what the pump does (next paragraph); the FPGA reads buttons, request and fourth fiber behind 10 kΩ (3.1.1); which frame counts at the restart (4.3); a warning when the FPGA doesn't hear requests, `input` (5.1), from the eleventh review; when the rail is judged against the phases (5.1). **[O]:** rewards go on, with an alert, when the pump is ready but its light can't be seen (8, 14).

**Changed after the twelfth and thirteenth review and sheets 7 to 10** (2026-12-25, [K]): the reading of the ports' 5 V: in between, 0.3 to 4.6 V, the pump isn't ready, `supply`; about 0 V only warns, `ports`; what is left (3.1, 5.1); light and status go dark if that supply is far too high (5.1); 1 kΩ pull-ups at three buttons (3.1.1); a BSS138 in the line as clamp (15.1); 16.8 V on a button's wire (8); the sounder's gain (3.7). **After the fourteenth review:** two resistors in parallel hold the request line and PRIME's line (3.1.1); a pump that has every permission and doesn't get ready says `logic`; the microcontroller's own clock stopped: `clock` (5.1); the faults that had no row (8). **After the fifteenth:** light is watched for 50 ms after a return, 0.3 instead of 0.5 V, 0.1 % resistors for that reading, limits for the interrupts, and a pass mark for the receivers (3.1, 5.1, 12). **A shorted motor rail** is cut within the first milliseconds and can't be run anyway; how fast the rail falls decides, not the current reading (5.1, 5.5, 8).

**Changed on 2026-12-26** ([K] unless marked): how long a soft short heats that begins in a run or in PRIME, a pack that goes or comes, and an option for runs (5.1, 8); reward and stop fiber swapped, and the rule for the senders (4.3.1, 8); the kiosk gets a sender for the fourth fiber, decided by the owner as wl-xarcade reports (4.3.1, 14).

**Changed after the review of that rewrite** (2026-12-24, [K] unless marked): "run anyway" passes over readings only, so the words `current` and `clock` are split and `short` and `logic` are new (5.1, 5.5); the microcontroller checks both "run" lines without the encoder (5.1); PRIME counts only after 1 s of release (4.2); phase current, rail comparison and temperature sensor only warn (5.1); a fuse in each phase (7.1); a count in each frame and a test of that watch (4.3); CLEAR three times only within 2 s of each other (5.2).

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
| N3: healthy 127-222 ms | 118-400 ms, because I also allow for drivers that draw nothing [C]. The limit of 60 ms stays; from 0.1 A it always catches, at 0.06 A not always |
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
| R9 | No single fault gives more than the table in section 8; the microcontroller can't start a dose | [K] |
| R10 | PRIME and PURGE: at most **15.7 mL** a press, what 5 m of tube with a 2 mm bore holds. **Until the weighing 216 quarter turns.** Hold buttons and the latching PURGE stay; both active = stop | [O]; "2 mm" read as the bore [K] |
| R11 | Air inside the box at most 45 °C (the head's limit) | [V] |
| R12 | **Rotation clockwise, seen from the head's front:** the maker's advice for low pressure, tube life and low torque (p. 13). Tube holder in the inner position | [V2] [10b] |
| R13 | Adjustable where unsure; no bench test first | [O] |
| **R14** | **Safeguards in software where possible; no safety check may make the pump useless** | [O] |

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
- The counts are **settings** (5.6), changed from Xcon by a named person. Fixed upper bounds in the FPGA's logic: 330 doses a minute, 260 quarter turns per press; and 165 doses per reward, which the pump only stores and shows, because the sender keeps that limit.
- **Weigh** rewards of 1, 2, 3, 15 and 137 doses with water, once per juicer before the first animal; small ones many times over (1 dose × 100, 2 × 50, 3 × 33), each with the pump at rest in between. **At a tube change it is only looked at, not weighed** [K]: my reading of the owner's "Visual inspection only", not the owner's words. The one weighing stays, because raising the counts rests on it.
- **Calibration** (agreed with wl-xcon): volume = **a + b × N**, a fixed part per reward plus a part per dose. It is weighed **through each rig's own reward path, with the sender's own pacing** (about 70.8 ms on the chair rig, one waiting ahead at the kiosk), and the pacing is stored with the figures.
- **Settings after the weighing:** 20 mL divided by the larger of `b` and `a + b`, rounded down. So neither long runs nor many single doses can pass 20 mL. Largest reward: the largest N with a + b × N at most 10 mL. PRIME: 15.7 mL divided by `b`, rounded down.
- **The limit counts doses when they are accepted.** With a full queue up to 15 more can still be under way from before, so up to 15 more than the count can *come* in one 60 s window: about 19 mL now, **about 21 mL after the weighing** [C]. **Accepted by the owner** ("Accept 21 mL"), against the recommendation to take 15 off: the count stays at the full limit.
- **Direction in the build:** the motor turns clockwise seen from its front shaft end. The maker's step table is for anticlockwise, so it runs backwards.

## 2. Main parts
| Part | Choice | What was read |
|---|---|---|
| Pump head | Watson-Marlow 114DV, 013.5000.00A | 64 × 64 × 42 mm, 0.29 mL/turn with Bioprene, 400 rpm, 45 °C, 0.25 N·m [V, V2]. One maker's brochure calls the 114DV 013.6000.00A [V] |
| Motor, encoder | Same Sky NEMA23-22-02PD-AMT112S | 4.2 A, 0.5 Ω, 1.2 mH, holding torque 170 oz-in = 1.20 N·m; shaft 6.345 mm, 20.6 ±0.5 long, flat 5.84 ±0.13 over 15 mm; encoder 0.2° typical, plug at its side [V] |
| **Shaft adapter, motor block** | Own parts, CNC (9.1) | - |
| Tube | Pumpsil 913.A024.016, **bore 2.4 mm, wall 1.6 mm** | Code [V]; EU 1935/2004 declaration [V2] |
| Pass transistor, 2 | IXTH75N10L2 | Linear use guaranteed, 240 W for 5 s; 0.31 K/W; 150 °C; threshold 2.5-4.5 V [V] |
| Bridge, low side, 4 | IRLZ44NPBF, on the heat bracket | 55 V, gate at most ±16 V, threshold 1.0-2.0 V [V] |
| Bridge, high side, 4 | IRF4905PBF, on the board | 55 V, 0.02 Ω at 10 V, threshold 2-4 V, gate ±20 V, 62 K/W without heat sink [V]: about 0.4 W, 25 K, no heat sink [C] |
| Series resistor, 2 | Vishay RH0501R000FE02, 1 Ω, 50 W | 5 × rated power for 5 s; 71 × 29 × 15.5 mm; 50 W only on a 305 mm square panel [V]. Here 6 W, 24 W with a fault |
| **Phase fuse, 2** (new) | **Littelfuse 0287005.PXCN**, ATOF blade fuse, 5 A, 32 V, in series with the 1 Ω. Holder: **Keystone 3557-2**, through-hole | Fuse [V, sheet of 2022]: series 287, which replaced the obsolete 257; cold 17.85 mΩ, melting 26 A²s; times and temperature: 7.1. Holder [V]: for ATOF 287, 30 A, up to 145 °C, 19.8 × 6.8 mm. In stock at DigiKey: 77,674 and 233,826 |
| **Sense resistors, 2 × 2** | **Vishay WSR5R1000FEA, 0.10 Ω, 5 W, two in series per phase** (sheet read twice) | 15 W for 5 s; 5 W without end if the board holds their terminals at 120 °C or below [V]. Each takes 0.73 W while running and 1.26 W at the start setting [S]. The limiter sees 0.20 Ω as before. They replace two of 0.40 Ω and 1 W in parallel, which a shorted pass transistor would have taken far beyond their rating |
| Limiter transistor, 2 | MMBT3904LT1G | Turn-on voltage 0.65-0.85 V at 10 mA, saturated [V]; simulated with onsemi's own model (3.4) |
| FPGA | LCMXO2-1200HC-4TG100C | 64 kbit block memory, own flash, internal oscillator only 5.5 % accurate, outputs off with a weak pull-down when blank [V, 2013 edition] |
| Clock of the FPGA | ECS-2520MV-250-BN, 25 MHz | ±50 ppm all in, 1.6-3.6 V, output can be switched off by pin 1: tie it high [V] |
| **Clock of the microcontroller** | **ECS-2520MV-080-BN, 8 MHz, its own part** | Same sheet, ±50 ppm. Never shared with the FPGA: a shared one would hide its own error. The internal oscillator is off by up to 1.75 % [10c], which could lock a healthy juicer |
| **Current amplifier, 1 per phase** | TLV9001 (single; the double TLV9002 is no longer needed) | Input may go to 0.5 V below ground, beyond that at most 10 mA; offset 0.4 mV typical, 0-5 V supply [V: TLV900x sheet] |
| Microcontroller | **STM32G081RBT6, 64 pins** (pins read twice [V]; in stock at Farnell on 2026-12-24, not at DigiKey). The count from the signal list is 43: 36 signals between the sheets and 7 for memory, clock and programming (`hardware/fast/gen/check_signals.py`). Pin plans of both chips: `hardware/fast/pins-microcontroller.csv` and `pins-fpga.csv`, 16 and 41 pins free | True random-number generator, two 12-bit analog outputs [V]; same family as the G071, whose sheet says "Random number generator: No" [V]. **Erasing a flash page takes 22-40 ms** (G071 sheet), so nothing is written to flash in use |
| **Memory for the lock and totals** | FM25CL64B-G, 64 kbit FRAM, SPI | **Sheet read** (Cypress rev. G) [V]: 2.7-3.65 V, 20 MHz, no write delay, never busy, 10^14 writes, first access 1 ms after power-up. Supply may not rise or fall faster than 30 µs per volt |
| Supply switch | SQM120P04-04L, P-channel, 40 V | 4-6 mΩ, gate ±20 V, 0.40 K/W [V]: 0.3 W at 7 A [C] |
| Battery switch | LTC4414 (today's part) | 3-36 V; gate clamp 8-9 V [V] |
| 9 V rail | TPS7A4901 | 3-35 V in, 150 mA [V] |
| **5 V, two regulators:** `+5V` for the chips, logic, encoder and amplifiers, `+5V_PORTS` for the four fiber ports alone | TPS7A4501KTTR, 2 | 20 V maximum input [V]. One regulator would reach 143 °C; two stay at 99 and 115 °C [C]. Each needs its own copper, 1000 mm² on top and 2500 below |
| **3.3 V, two: one for each chip** | TPS7A4533, made from 5 V | Input may be up to 20 V [V] |
| Bridge driver, 2 | TC4427A, one per phase | 4.5-18 V, at most 22 V; switches at 0.8 / 2.4 V, so the FPGA drives it directly [V] |
| Sounder, knob, op-amp | CPT-1495C-300, P16NP103MLB15, TLV9001 | 3.7 |
| **Capacitors of the power path** | Rubycon ZLH: 35ZLH2200MEFC16X25 and 35ZLH470MEFC10X16 | 2200 µF, 35 V: 16 × 25 mm, 13 mΩ, 2.54 A ripple at 120 Hz. 470 µF, 35 V: 10 × 16 mm, 28 mΩ [V]. Replaces EEU-FR1V222B: 35 left, and its sheet can't be loaded |
| **Main switch** | SQM120P04-04L, as the supply switch | **Heat:** at 9 A at most 0.48 W, about 19 K on 6.5 cm² of copper [V, C]. **Gate:** 12 V Zener (MMSZ5242B) and a resistor from gate to source, a resistor in series to the button; the pack's 16.8 V stay below its ±20 V. **Filling 2200 µF:** 2 to 3 A, full after 41 to 99 ms; in the worst corner 4.3 A and 16 K warmer [S]. **Slow only when switching on:** switched off under 8 A it is off in 8 to 14 ms, 23 ms at worst; it must be off within 50 ms, or it takes more than its sheet allows for long [S]. **Two 220 nF in series from drain to gate,** at the supply switch too: a single one that fails short would hold the transistor half on |
| **3.3 V regulators, 2** | TPS7A4533DCQR | **The output may stand above the input:** with 0 V at the input at most 1 mA flows back at 3.3 V. Stable from 10 µF up. 3.2-3.4 V from 4.3 V in; 1.5 A [V] |
| **Both must agree** | SN74HCT08DR, one case | High from 2.0 V [V]. Its four gates are all used: both "run", the light, and "start" as the 5 V driver of the offset (3.3) |
| **Encoder filter** | SN74AHCT14DR, one case | Schmitt gates for A, B, Z; the buffers behind it need fast edges. High at 2.1 V at the latest [V]. It inverts: with two gates in a row, all six are used and nothing is turned over |
| **Buffers 5 V to 3.3 V, 2** | SN74LVC541A, one for each chip | Takes 5.5 V at its inputs, also without its own supply [V] |
| **Rail amplifier** | INA180A2, gain 50 | 5 mΩ × 50 = 0.25 V per ampere [V, C] |
| **Rail current resistor** | WSL25125L000FEA18, 5 mΩ, 2 W | 0.4 W at 9 A [V, C] |
| **Clamps** | Rail SMCJ20A, **and one at each pack** (new); lines SM05T1G; gates 12 V MMSZ5242BT1G and 18 V SZMMSZ5248BT1G; **BAT54 from the output of the 9 V regulator to its input and in the gate network of each switch** (new) | SMCJ20A: conducts from 22.2-24.5 V, at most 32.4 V at 46 A: below the 35 V of the capacitors and the 40 V of the switches [V]. At a pack wired the wrong way round it blows the fuse; without it the LTC4414 would see -16.8 V, and it takes -14 V. BAT54 at the regulator: its output may stand only 0.3 V above its input [V]. In the switches: off within 8 to 14 ms instead of 100 ms [S] |
| **Temperature sensor, chosen** | Vishay NTCALUG01T103FA, 10 kΩ ±1 %, B 3984 K | On the heat bracket; replaces the switch 67L075; read by the firmware. -55 to +150 °C, lug for M3, 2.7 kV between leads and lug, two leads of 150 mm, AWG 26 [V] |
| **Fuse holder** | Keystone 3557-2 | Four holes, 13.5 × 3.4 mm. The sheet prints 1.6 mm for legs 1.57 mm wide; ours are 1.7 mm, so that PCBWay's tolerance leaves 1.62 mm [V, C] |
| **Connectors** | Motor: JST VH, 4-pin, 10 A. Packs and series resistors: On Shore OSTTC022162, 15 A. Encoder: JST PH, 5-pin. **Temperature sensor: JST PHD, two rows of 4,** two pins used. All other plugs: JST XH, 3 A | Replace Molex and Phoenix, whose sites refuse their drawings. XH is too weak for the motor's 3.5 A. The temperature sensor's plug is of a kind used nowhere else on the board, so it can't be exchanged |
| CLEAR button | APEM ISR3SAD200, as PRIME | Hole 13.6 mm, at least 20 mm apart [V] |
| Box | **Hammond 1550N** | 240.3 × 240.3 × 96.3 mm inside, 8 screw bosses [V] |
| Packs | SWIT PB-S98S | 100 W, 8 A in total [10a, V2]; 121 × 95 × 59 mm [10b] |

**Packs:** I found no 98 Wh pack with a *published* 12 A from a named maker: Bebob V98 8 A, V98Micro 10 A but another mount, and one unbranded pack claims 13 A [V2]. So PB-S98S stays, with the 3.5 A start.

All sheets named here are now read, except those marked [distributor]. The 67L075 and FM25CL64B sheets came from distributors' copies, because the makers' sites refuse downloads.

## 3. Circuits
### 3.1 Power path
Pack plates → 10 A fuse at each plate → feedthroughs → LTC4414 pair → **main switch** → 2200 µF → **supply switch** → **rail current resistor (5 mΩ) with its own amplifier to the microcontroller** → 470 µF + clamp (24 V class) + 1 kΩ bleeder → motor bridge. The 9 V rail and both 5 V rails branch off **before** the supply switch. **3.3 V is made from the chips' 5 V,** so it never exists without it.
- **The power button works the main switch** (new, 2026-12-24) [K]: a P-channel transistor of the type of the supply switch, with a slow gate so that the 2200 µF fills gently. The button carries only its gate current. Everything in the box is behind it. The LTC4414's own control input can't do this: the body diodes of its transistors would go on conducting.
- **Two readings:** each pack ahead of the main switch, for the status line; and the voltage at the 2200 µF, to tell a power cut from another fault.
- **Two 3.3 V regulators, one for each chip** [K]. One that fails and passes 5 V on can then destroy only its own chip, not both (7.2). Each chip's input buffer runs on its own chip's 3.3 V. **At least 1 kΩ in series with every line between the two chips, and from a chip to 5 V logic,** against shorts. Against 5 V on one chip it isn't enough: 3.1.1.
- **Two 5 V regulators** [K]: `+5V` for the chips and all else, `+5V_PORTS` for the four fiber ports. **"5 V" in this text, "5 V good" and `V5_SENSE` always mean the chips' `+5V`.** The ports' 5 V has a reading of its own, `V5P_SENSE` (5.1).
  - **`+5V_PORTS` missing:** the light and the status line are dark, and the receivers read "no request, no stop" [A: an unpowered receiver reads dark; measured on the first board]. **The pump notices, but can't tell anybody:** its line is dead too. It goes on as usual, because the reading alone could be broken, and no request arrives. So the alert has to come from the reader: **a silent line and a dark light together raise the alert** that a pump without power raises. Once the ports have their supply again, the line says what happened: `warn=ports` (5.4). The speaker stays silent [K]. The alert's text names the three causes, and staff tell them apart at the box (7.3).
  - **`+5V` missing, `+5V_PORTS` there:** both chips are off. The transmitters still have a supply, so **only the 10 kΩ at their transistors keep light and status dark.** Sheet 7 has to show it: a light that stays on would mean "ready". The same with 16.8 V on the ports' rail.
  - **`+5V_PORTS` sagging while the pump is ready:** the receiver is specified from 4.75 V up [V]. Below that nobody knows what it reads, and light for 2.9 ms is a dose. **The value of the reading tells a real sag from a broken reading** [K]:

    | Reading | Meaning | The pump |
    |---|---|---|
    | 4.6 to 6 V | in order | works |
    | **0.3 to 4.6 V, in between** | a real sag, or a slow fall or return. An open joint can't read this | **not ready at once, dark;** `supply` in `why`, `ports` in `warn`. Ready again by itself, about 5 s after it reads good, or about 0 V, for 1 s |
    | **Good again after any lower reading, and light on the request line that begins within 50 ms after it** and has lasted 1 ms | the receiver may not be itself again yet | the same; that request isn't taken |
    | below 0.3 V | supply gone, or the reading's joint open | works on, only `ports` |
    | 6 to 20 V | far too high | dark as long as it lasts (5.1) |
    | above 20 V | the reading is broken | works on, only `ports` |

    - **How "in between" is judged:** a reading every 0.1 ms counts up if it lies in between, down if not; at 18 the ready permission goes, **in the converter's own interrupt, not at the next pass.** So a clean jump of a loose contact, at most about 12 readings, stops nothing while no request is on the line. *Why 0.3 V:* an open joint reads 0.12 V at most, and a rail is surely read as in between from 0.42 V up; light is thought possible from 0.6 V.
    - **In time** [C, `hardware/fast/sim/ports_supply.py`]: at most 2.74 ms from 4.75 V to "not ready", with every error against it and the interrupt 0.1 ms late; a request needs 2.9 ms of light. This holds for every sag below 4.42 V. Of 4000 random sags below 4.4 V, single and in rows, with light at the return or up to 45 ms after it, 10 gave doses, all of them very short dips, held for 0.3 ms or less; without the rule 3238.
    - **Light after the return: looked at, not held back** [K]. The request is seen after 1 ms of light, and 1.2 ms later at most the ready permission is gone, before the FPGA has its 2.9 ms. Light that begins 0 to 49 ms after the supply is back gave no dose in 48 corners each. *Why not take the permission for those 50 ms:* the FPGA then empties its queue and goes through its dark, so every return would cost 5 s, also without a request.
    - **What the interrupts must keep** [K; task M1]: the reading is judged at most 0.1 ms late; nothing keeps interrupts off longer; nothing is written to the chip's own flash while the pump is ready; the row of readings never pauses, and the reading that the end of "run" starts (5.1) takes its value from that row.
    - **What happens to doses:** waiting ones are `cancelled`. One that turns is `unknown` and counts as cut off by the supply: `cuts`, with the growing intervals of 5.2. So a loose supply can't fill the record with doses that the animal didn't get.
    - **Run anyway** for `supply` passes over all this but the dark at 6 to 20 V.
    - **How exact the reading is** [C]: one step of the converter is 18 mV. The two resistors are 0.1 % parts. All errors added up are 5.2 %: converter 6.5 steps [V], the chip's own reference, resistors with 25 ppm/K and 0.5 % of ageing each [A]. **After one calibration at the build, against a meter at the test point of that rail, 2.1 %, with ageing 3.1 %.** A healthy rail, 4.80 V at least, then reads 4.65 V at least, 1 % above the limit, with ageing counted. With 1 % resistors that age by 1 % a healthy pump could stop. **A calibration that corrects by more than 7 % is refused.** The value stands in the FRAM. If it is missing or refused, the limit is 4.45 V: a healthy rail then reads 4.55 V at least. "Not ready" comes after at most 2.94 ms with a slow fall, against 2.9: one dose may come in that corner.
    - **What is left:**
      - **the supply stays between about 4.4 and 4.75 V** (from about 4.2 without calibration), too little below the healthy 4.80 to tell. If the receiver flickers there, dose after dose comes, up to the minute limit after about 20 s; below that limit nothing locks. A single false light is one dose;
      - it falls so slowly through that band (11 ms or longer for 5 V) that a false light comes first: one dose;
      - a dip shorter than about 1 ms, after which the receiver reads light for 3 ms or longer: one dose for each dip, and dips can come in a row;
      - light that begins later than 50 ms after the supply is back: a dose each time;
      - the receiver reads light at about 0 V. Its sheet says nothing about that. Its output needs current to pull the line down, and below about 0.6 V no silicon transistor gets any [A];
      - run anyway, or a reading that is broken as well;
      - **false light that lasts also locks:** 2 s on the fourth fiber is `stop`, 1 s on the request line three times within 10 minutes is `stuck` (4.3.1, 5.2). No exception is made for a low supply.
    - **A healthy pump is stopped needlessly** when the joint of the reading has about 4 to 760 kΩ (at worst from 0.6 kΩ): it then reads in between for good, and somebody has to let it run anyway. A contact that bounces for 2 ms or longer costs about 5 s. **So do about four of five returns that fall into a running reward,** with a pulse every 70 ms: the price of the 50 ms (with 1 ms it was one in ten). A return without a request within 50 ms costs nothing. A contact that never rests for 1 s keeps the pump out until somebody lets it run anyway.
    - **For each pump, before any animal,** both receivers are measured with no light in the fiber (12). **If one reads light for 1 ms or longer between 0 and 0.6 V, between 4.4 and 4.75 V or after a return, no animal gets juice from the pump before that is cured** [K].
- **Why the main switch stays a transistor:** I looked for a power switch that carries the 8-9 A itself. Sealed ones with 15-20 A at 12-30 V exist [distributors' texts]. None that I found states how it bears closing onto 2200 µF: about 150 A for some 0.2 ms [C, with 0.1 Ω assumed]. That can weld the contacts, and then it fails just like a shorted transistor; it can also make a pack cut out. The transistor fills the capacitor gently.
- **If the main switch fails closed, the power button does nothing.** Staff then take the packs off their plates (section 8).

### 3.1.1 Levels between the supplies
Decided 2026-12-24 for the signal list (`hardware/fast/signals.csv`). Parts and limits come from the makers' sheets (plan, task 1).
- **A digital 5 V signal reaches a 3.3 V chip only through a buffer** that runs on 3.3 V, takes 5 V at its input and is specified for its own supply missing.
- **An analog signal reaches it only through a divider.** The pin stays inside its limits at the highest input, 5.25 V from an amplifier, also with the chip unpowered; the current into the pin stays below the sheet's figure.
  - **The ports' 5 V is read at PA4,** the only converter input left. That pin bears only 0.3 V while the chip has no supply [V], so its divider is 47 and 2.2 kΩ: 0.22 V, at most 0.24 V [C]. One step of the converter is 18 mV on the rail; all errors together 5.2 %, 3.1 % after a calibration at the build, ageing included [C]; so both resistors are 0.1 % parts (3.1).
- **A 3.3 V signal enters 5 V logic only where 2.0 V counts as high.**
- **If one 3.3 V rises to 5 V, no pin of the other chip gets more than it may bear** [K, C; checked by `hardware/fast/gen/check_pins.py` with 5.3 V, the most that still passes as a good 5 V]. A series resistor alone can't do that: it only works against a clamp.
  - **Microcontroller at 5.3 V, its lines to the FPGA:** the FPGA bears 3.75 V [V]. Its bottom bank has clamps, but a clamp holds the pin at the FPGA's supply and a diode's drop: **about 3.9 to 4.2 V behind 1 kΩ,** too much, and a larger resistor changes little. (The drop, 0.5 to 0.7 V, isn't in the sheet [A].) **So the number line has a divider at the FPGA: 1 kΩ and 2.2 kΩ to ground, 1 %. At most 3.67 V;** a high level still gives at least 2.08 V, and 2.0 V is enough. Delay about 10 ns. **Each permission has 33 kΩ and a BAT54 to the FPGA's 3.3 V:** with a sound regulator there, 3.4 V at most [V], the pin gets at most 3.66 V, even at 0 °C, where the diode drops most [C]. **Only with a second fault,** the FPGA's 3.3 V at 3.5 V, the edge of the firmware's window, is it 3.72 V at 25 °C and 3.76 V at 0 °C. A high level is at least 2.72 V. The three lines stand in the bottom bank with the clamps on as well; those work only while the FPGA has its supply and its settings.
  - **Lines that both chips read (the buttons for PRIME and PURGE, the request, the fourth fiber):** pull-ups to the *FPGA's* 3.3 V, and **22 kΩ ahead of the microcontroller's pin.** Even if the broken microcontroller drives its input with 5.3 V, at most 3.65 V are on the line.
    - **The FPGA reads these five lines behind 10 kΩ of its own, not 1** [K, from sheet 6]. If it is broken and drives such a pin low, the microcontroller still reads at least 2.71 V at PRIME and 2.79 V at the two PURGE lines, the request and the fourth fiber, all with 1 kΩ as pull-up [C]. **At the request and at PRIME that is two resistors of 2 kΩ in parallel** [K]: with a single one open, the line would float, both chips would read the same false requests, and `extra` couldn't act. With one of two open the other holds the line; then a broken FPGA leaves 2.47 V at PRIME, still enough [C]. PRIME has the least, because its pin PD3 may leak 4.5 µA [V]. From 2.45 V up the microcontroller surely reads high [V: 0.7 of its supply]. **So a broken FPGA can't show the microcontroller a press or a request that nobody made.** With 1 kΩ it could: about 1 V.
  - **The low level of a permission at 60 °C:** the leakage of the BAT54 and of the pin lifts it. Together at most 19 µA: 10 for the pin [V], 9 for the diode [C: the sheet gives a maximum only at 25 °C; its typical curve, read by eye and interpolated, gives 0.8 µA at 60 °C, and at 25 °C the maximum is ten times the typical value]. **That makes at most 0.73 V; below 0.8 V is low.** The worst case is the microcontroller in reset, when only the resistors to ground hold the line. With 47 kΩ it would be about 1 V there; 39 kΩ and one resistor to ground would give 0.96 V.
    - *Why not a diode that leaks less:* BAS40 and BAS70 leak much less when hot, about a sixth and a twentieth at 85 °C, but drop more. At 0.1 mA and 25 °C their curves show about 0.26 and 0.30 V, typical, more when cold, and their sheets give no maximum below 1 mA (0.38 and 0.41 V) [V: onsemi]. With 3.5 V at the FPGA a drop above 0.25 V is too much, already without the cold. The BAT54 has at most 0.24 V at 0.1 mA and 25 °C [V]; here about 50 µA flow.
  - **The FPGA can't give a permission itself.** If it drives such a pin high by mistake while the microcontroller is in reset or blank, the line reaches at most **0.49 V** behind the 33 kΩ [C]. If at the same time its own supply is at 5.3 V, **0.74 V.** On `PERM_MOTOR` it is less, 0.36 and **0.55 V,** because the two resistors at the supply switch's transistor are one more way to ground. The AND gate takes everything below 0.8 V as low. With 1 kΩ the FPGA alone would hold both yeses. A solder bridge can't do it either: beside a permission's pin stand only spare pins, ground, and outputs that are low in reset.
  - **The microcontroller can't give the FPGA's yes either** (new, from the review of sheet 4). It reads `RUN_A`, `RUN_B` and `LIGHT`. If it drove these pins high by mistake while the FPGA is blank or in reset, 1 kΩ would let it say both yeses. That pumps nothing, because the FPGA's steps are missing, but up to 3.6 A stand in a phase and 35 W in its pass transistor [S], with nobody left to end it; and the light says "ready". **So each of the three pins has 68 kΩ of its own, at the microcontroller:** the line reaches at most 0.46 V, and 0.69 V if that chip has 5.3 V [C, without the FPGA's own weak pull-down]. The delay is about 1 µs [C, 15 pF]; the shortest step is 250 µs.
  - **The supply switch's transistor hangs on `PERM_MOTOR` and must be surely off, also at 60 °C.** So no bipolar transistor; it turns on near 0.6 V. **A BSS138 behind 3.3 kΩ, with 10 kΩ to ground:** at 0.55 V on the line its gate gets 0.42 V. Even the weakest one by its sheet then lets 90 µA through, 0.42 V at the supply switch, which begins at 1.5 V [C, ninth review]. Without the two resistors it wouldn't be sure. With the permission it gets at least 2.28 V; the worst one needs about 1.7 V [C].
  - **No pull inside the FPGA at the permissions and the number line, `PULLMODE=NONE`.** The pull-down inside draws 30 to 305 µA [V]. Behind 33 kΩ that takes 1 to 10 V: the permission would never read high, **and the pump would never start.** A pull-up could read a yes by itself. The other inputs get none either; each has its level from outside.
  - **The 33 kΩ make these two inputs slow, about 2 µs, and open to disturbances.** So both have the large hysteresis (450 mV typical [V]), the resistor and the diode stand close to the FPGA's pin, and **the FPGA acts only when the input has been low for 10 µs without a break** (4.2). The motor doesn't wait for that: the AND gates cut "run" at once.
  - **Restart:** through a transistor (BSS138) that can only pull PROGRAMN low. A microcontroller at 5 V may hold the FPGA in restart: no "run".
  - **The FPGA's own outputs** hold their level against 5.3 V behind 1 kΩ: about 3.6 V at most [C, 0.4 V at 12 mA]. **Left:** while the FPGA loads its settings they don't drive, and the pins can go above 3.75 V for those milliseconds.
  - **FPGA at 5.3 V:** the microcontroller's digital pins bear 4.0 V above their own supply, so 7.1 V, as long as their internal pull resistors are off [V]. **They stay off at all lines from the FPGA** (task M1). **Left, a double fault:** the FPGA at 5.3 V while the microcontroller has no supply at all. Then 5.3 V stand at pins that bear 4.0 V, behind 1 kΩ. The microcontroller may break. Without its supply it gives no permission; whether a broken one could, nobody can say.
- **10 kΩ to ground at the receiving end** (at the two permissions a second one at the microcontroller) of both "run", the start signal, both permissions, the drive lines behind the AND gates, the supply switch's transistor, light and status. The four bridge lines get none: behind their 10 kΩ in series it would halve the level to 1.65 V, between the driver's 0.8 and 2.4 V. They need none.
### 3.2 Phase drive (twice)
Motor rail → high-side bridge pair → coil → low-side bridge pair → **5 A fuse** → 1 Ω → pass transistor → 0.20 Ω (two of 0.10 Ω in series) → ground.
- **Series resistors:** they stand on the floor plate; two 2-pole screw terminals on the board take their four wires.
- **Phase fuse:** in its holder on the board, between bridge and terminal. It adds 18 mΩ cold and about 26 mΩ warm [V: 128 mV at 5 A], 2 to 3 % of the 1 Ω: at 2.7 A 0.07 V and 0.2 W [C]. It changes no current by more than 0.1 A [S, sheet 3].
- **Bridge gates:** each leg has one driver output (half a TC4427A, fed from the motor rail) and 1 kΩ to each gate. One signal per leg, so logic can't switch both transistors on; the short overlap while switching goes through the limiter. **`LEG` high puts that coil end to ground,** low puts it to the motor rail.
- **A 12 V zener from gate to source on all 8 bridge transistors.** The low-side sources swing to -4.4 V at each reversal [S]; with 16.8 V at the gate that makes about 21 V, and the IRLZ44N may have 16 V.
- **Damping across the bridge output: 33 Ω, 2 W (Yageo RC2512FK-7W33RL) + 2.2 µF, 100 V. Must be fitted** (3.4). It loses up to 0.5 W [C]; with the capacitor shorted up to 2.2 W [S].
- **Limiter:** pass gate pulled up to 9 V through 1 kΩ, with 10 Ω at the gate. MMBT3904: collector on that gate node, emitter to ground, base to the top of the sense resistor through 100 Ω.
- **Both chips must agree. Default off:** a transistor holds each pass gate at 0 V unless "run" from the FPGA **and** the motor permission of the microcontroller are both present (one AND gate per phase, 5 V logic). The permission also opens and closes the supply switch.
- **Reading the sense voltage:** at each reversal the coil current runs backwards for a moment and the top of the sense resistor goes to **-0.6 V** [10c, S]. So nothing but the limiter's base touches this node directly. One **1 kΩ** resistor and a Schottky diode to ground (BAT54) per amplifier input, then the TLV9001, which bears -0.5 V. The diode holds the input at about -0.3 V [C from its sheet: 0.22-0.29 V typical at 0.1-1 mA]. The diode's leakage makes the current read a little low: 0.02 A at 4 µA in a warm box [A]; with 4.7 kΩ it would be 0.09 A.
- **The legs when "run" goes off:**
  1. For **5 ms the legs keep their last state.** One is high and one low, so a shorted pass transistor would still carry current.
  2. Between 4 and 5 ms the microcontroller reads both phases and the rail (5.1).
  3. **Then both legs go high** (high-side transistors off, low-side on). Otherwise a leg at 0 V pulls about 14 mA from the rail through a 12 V clamp and its 1 kΩ, past the sense resistor [10c, S].
  4. Before "run" comes on again, the legs return to their last state, 10 µs earlier. **The first step comes at least 50 µs after "run"** [K], so that the count of the commanded steps (5.1) has its start.

  Simulated here (`hardware/fast/sim/leg_test.py`, coil at rest, legs apart, read at 4-5 ms):

  | Rail | Healthy, per phase | Pass transistor shorted | Shorted, both legs high at once |
  |---|---|---|---|
  | 10.5 V | 0.00 A | 5.8 A | 0.00 A: **hidden** |
  | 14.4 V | 0.00 A | 8.1 A | 0.00 A: hidden |
  | 16.8 V | 0.00 A | 9.4 A | 0.01 A: hidden |

  On the netlist of sheet 3 the shorted one gives 5.6 A at 10.5 V to 9.1 A at 16.8 V, the healthy one 0.00 A [S].

  The review found 2.1-3.2 A for the short. I don't know what makes the difference; both are far above the limit of 0.2 A. From 6 A the check for too much current may act first (`current`); the leg test then finds it at rest (`short`).
- **10 kΩ in series with each of the four driver inputs,** close to the driver. Its input may be at most 0.3 V above its own supply [V], and that supply is 0 V whenever the supply switch is open, while the FPGA holds the inputs high.
  - Current then: at most 0.34 mA per input; it lifts the switched-off rail to 0.45 V [S]. The input still passes the 0.3 V by a diode drop, but at a current too small to harm [A: the maker gives no figure].
  - Delay: 12 pF in the driver [V] plus about 4 pF of wiring [A] gives **0.16-0.24 µs** per edge [C]. A step lasts 1.2 ms, and both transistors of a leg get the same edge, so it changes nothing.
- **The four low-side 1 kΩ resistors: 0.5 W, size 1210** (up to 0.26 W by hand calculation [10c]).
- **Each driver has its own supply:** 47 Ω, 1 µF and an 18 V zener. The rail's 24 V clamp doesn't protect it: 18 V in use, 22 V at most [V].
- **"Off" needs no logic:** the transistor that holds the pass gate at 0 V gets its gate from the **9 V rail** through 10 kΩ. Only "run" and the permission together pull it down. So the pass gate stays low while 9 V is there and 5 V or 3.3 V isn't yet. **It must be a logic-level type: BSS138LT1G,** threshold 0.85-1.5 V [V]. While 9 V rises, the pass gate then reaches at most 1.2 V; with a type that needs 2.5 V it reaches 2.0 V [S]. The pass transistor may conduct from 2.5 V. No 2N7002 here.
- **Reading for the microcontroller:** gain 3, then a divider and 100 nF: **0.327 V per ampere, up to about 8 A,** at most 2.86 V; time constant 0.55 ms. The motor rail's current: 0.25 V per ampere, 0.136 V behind its divider.
- Link across the pass transistor (fallback "resistors only"), not fitted. **With it there is no current limit, and "run" no longer stops the current.**
### 3.3 Start and run current
- **Start 3.5 A:** no offset. The transistor turns on at about 0.70 V, so 0.70 / 0.20.
- **Run 2.5 A:** a 5 V gate feeds the base through a resistor, 1 %, and a BAT54; about 2 mA through 100 Ω adds 0.2 V. **How the resistor follows:** what the gate really gives under its load, less the diode's drop, less the 0.7 V at the base, divided by those 2 mA. The first value left out the diode. The gate feeds both phases. Its sheet states the output voltage at 4 mA, so the design value stays just below that. **That is no limit:** the gate bears 25 mA [V], and a trim at build may go below the value. **The value and the current it gives stand in one place only:** `hardware/fast/kicad/phase.md`.
- **It fails safely:** offset lost = 3.5 A, offset stuck on = 2.5 A [S].
- **Move the knobs together:** a 5 A start reaches 5.5-6 A when cold, so the firmware's 6.0 A must then go to 7.5-8 A.
- **Trim at build:** measure the standing current at both settings, choose the resistor. A smaller one lowers the current.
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
- **Spread** (turn-on voltage ±28 mV): sense peak 5.5 A at start. In the run about 3.8 A (in one of the 56 corners 3.85 A, for 1.7 µs), and up to 4.8 A with every spread and twice the pass transistor's capacitance [S, sheet 4 and its review]; the microcontroller's reading stays near 2.4 A. All still under the 6.0 A at which the firmware stops the movement.
- **Standing current against temperature:** 3.75 / 3.56 / 3.36 / 3.22 A at 5 / 25 / 45 / 60 °C; run 2.80 / 2.60 / 2.40 / 2.25 A [S, sheets 3 and 4]. Slope -10 mA/K. Spread adds about ±0.2 A. The sheet's full range, 0.65-0.85 V, would be about ±0.5 A: **trim each board.**
- **Braking** (motor pushed by its load): coil up to 6.2 A, but only 4.0 A in the sense resistor, so no false stop. The low-side pair then takes up to 12 W, for the 20 ms of a ramp.
- **Gate rail** at 7.5 V, source lead of 40 nH, gate resistors of 220 Ω, no series resistor: no relevant change.

**Correction: the damping network is not optional.** The earlier runs used a calculation method that hides ringing. The loop itself, with the coil in place **and little voltage across the pass transistor:**

| | Crossover | Phase margin |
|---|---|---|
| **Without damping** | 11 kHz | **3°**: rings for over a millisecond after each disturbance |
| Same, with ten times the iron loss | 11 kHz | 11° |
| 33 Ω + 1 µF | 25 kHz | 93° |
| **33 Ω + 2.2 µF (chosen)** | 25 kHz | 88° |
| 33 Ω + 1 µF, transistor capacitance ×2 | 11 kHz | 90° |

**On the netlist of sheet 3, with 8 V across the pass transistor, the loop is faster and the margin smaller** [S: `hardware/fast/sim/phase.py loop`]:

| | Crossover | Phase margin |
|---|---|---|
| **33 Ω + 2.2 µF, start / run** | 81 / 100 kHz | **71° / 77°** |
| Same, transistor capacitance ×1.4, start / run | 63 / 78 kHz | 64° / 70° |
| Same, ×2, start / run | 50 / 61 kHz | 56° / 63° |
| Without damping | | −55° |


- **The margin depends on the pass transistor's capacitance,** and the maker's model is missing. The factor 2 is a guess to cover that; at least 45° are asked for with it, 60° up to 1.4. The first board is measured (12).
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
| 20 PRIMEs, 10 s apart | 109 °C | 75 °C: the pump pauses, `hot` |
| Standing at start current, 20 s | 101 °C | 52 °C |

Low-side bridge transistors lose 2-4 W per phase and belong on the bracket. The series resistors take 6 W each while running, 24 W with a shorted pass transistor; they sit on the floor plate, away from the bracket.

### 3.7 Speaker
Decided by the owner, 2026-12-24: it sounds while juice is pumped, and is for staff at the box. No wires into the booth.

**Circuit:** microcontroller's analog output (sine) → 10 kΩ → volume knob → op-amp with a gain of 2.8 (18 and 10 kΩ) → 1 kΩ → sealed piezo sounder. No switching amplifier, no coil and no magnet.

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

**Loudness** [C from the sheet]: about 4.1 V peak to peak, so **about 53 dB at 1 m** with the knob fully up: 51 to 54 with the spread of knob and supplies, and the sounder's own spread on top. **The firmware sets the tone's size once per board,** so that the op-amp doesn't clip. In a lab at 50 dBA of steady noise a pure 4 kHz tone is heard from about 30 dB [A]: clearly audible at the box and across the room. The knob goes down to silent.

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

- About 53 dB is the limit of a sound board. **With one open resistor (18 kΩ) it is a square wave of about 56 dB,** which the knob hardly turns down; staff hear that. The test in the booth allows for these 3 dB. **More isn't advisable.**
- **Test, before the first session:** someone with good hearing sits in the closed booth, everything on as in a session. Turn the knob up until they hear the tone, then back by a clear margin, and mark the highest allowed position. Monkeys hear about as well as we do at 4 kHz, so this test is fair [from memory].
- Don't stand the box on or against the booth: sound travels through the frame.
- **The pump itself makes a sound at every reward too, and no knob turns that down.** Listen for it in the same test.

**It can't affect a dose**
- Nothing goes to the FPGA in the circuit. **In the wiring one path exists: a speaker wire that touches the PRIME wire** works like a shorted PRIME wire (about 14-16 mL, once; section 8). So: separate plugs far apart, the speaker's cable to the right-hand side of the box, the buttons' to the left, **the power button's apart from the other buttons' (section 8),** and the sounder's ends insulated.
- The microcontroller only reads its own copy of the encoder signal and makes the tone in a hardware timer; no check waits for it.
- 10 kΩ and 1 kΩ limit any short, to 0 V, 5 V or the box, to 5 mA. Two Schottky diodes (BAT54S) guard the microcontroller's analog pin, which bears no current from above its supply [10c], and 1 kΩ stands between the knob's wiper and the op-amp. The op-amp has its own 100 Ω feed from 5 V, 0.5 W: a dead short takes at most 50 mA from a rail that can give 1.5 A.
- If the microcontroller stops, the pump stops, as today.

## 4. FPGA
### 4.1 Settings
**`q250` is the only preset for the kiosk and the chair rig** until another one has its own agreed light times, pacing and calibration (4.1.1). Speed 250 rpm; ramp 20 ms; boost = ramp + 5 ms; stop after each dose 0 (option 50 ms); rest 50 ms after 16 doses (**14 at 200 rpm**; one setting changes both); standstill rule 45 ms; current off 20 ms after standstill; light 22.5 ms; confirm at 49.5 steps, **or at 49.0 once 10 ms have passed since the last step**; dark 3.5 s; quiet line 1.0 s; queue 15. **From the microcontroller (5.6):** minute limit (275, at most 330) and PRIME length (216, at most 260). The two bounds are fixed in the FPGA's logic. Everything else in this line needs a new build.

**4.1.1 Why only `q250`** [S, `hardware/fast/sim/kiosk_presets.py`]. At 200 rpm the pump rests after 14 doses, not 16, and the kiosk then reports a false stall in every reward of 17 doses or more. With the 50 ms stop, and in long rewards at 200 rpm, pulses 70.8 ms apart come faster than the pump turns: doses pile up and are refused (`q200`: 15 of 255; `q250s50`: 47 of 137). The settings stay in the logic for the bench.
### 4.2 States
`LOADING` (all outputs off) → `DARK` (3.5 s; power-on tests) → `QUIET` (request line low for 1.0 s, still dark) → `ALIGN` (at most 2 steps; both phases held 30 ms at start current and measured; encoder reference taken) → `READY` (light on) ↔ `RUN` ↔ `REST`.

| Leaves to | When |
|---|---|
| `STOPPED` | Any fault, any stop, **a permission is low for 10 µs without a break** (then latched; a shorter dip does nothing here, and the AND gates cut the current for as long as it lasts), or **no valid frame with a new count from the microcontroller for 0.5 s** (4.3). Dark |
| `MANUAL` | PRIME or PURGE, by the rules in "MANUAL" below. Dark. **It always leaves through `DARK` and `QUIET`**, however short the press |
| `LIMIT` | The volume limit. Dark. **While doses from before a restart are part of the count,** it isn't a lock: it ends by itself, if the request line is quiet for 1 s (5.3) |
| `STOPPED` or `LIMIT` → `DARK` | Only when the microcontroller gives its permission again (5.2) |

- **Request filter:** a count in the FPGA from its 25 MHz crystal: 75,000 clocks in a row high, then one request. **It falls back only after 75,000 clocks in a row low,** so a short break inside a pulse can't make two doses of it.

  | Pulse at the receiver | |
  |---|---|
  | Nominal | 3.000 ms |
  | Crystal ±50 ppm; two clocks of synchronising; receiver's distortion (26 ns typical [V], no maximum published, 1 µs assumed [A]) | ±0.0013 ms |
  | Clock wrong by up to 2 % and not yet noticed (the microcontroller reports 1 % and more, `clock`, and above 2 % `logic`, which can't be run anyway; its own crystal adds next to nothing; the rest is reserve) | ±0.06 ms |
  | **Never counts / always counts, as promised to peers** | **below 2.9 ms / from 3.1 ms** |
- **Request:** rising edge of the filtered line only. In any state but `READY`, `RUN` or `REST` it is refused and counted. A line that stays high gives one dose; after 1 s the juicer goes dark and not ready (`why=quiet`) until the line has been low for 1 s. wl-xcon no longer plans to use this as a stop; the rule stays. **The third time within 10 minutes locks the pump, `stuck`** [O], 5.2.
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
  5. A button counts only when *pressed* in `READY`, `RUN`, `REST` or `DARK`, **and only after it has read released for 1 s without a break** [K]. So a held PRIME doesn't start again by itself after a retry, and a wire that flickers gives nothing.
     - **What is left:** a wire that closes for long and opens for 1 s or more each time. At worst, 13 s closed and 1 s open, that is **about 60 mL a minute, again and again,** without the rule below [S: `hardware/fast/sim/buttons.py`; the review said 47, with 5 s between two presses, and the owner was asked with 47]. Without the 1 s any flicker gave up to about 59.
     - **CLEAR is needed before a third fill within 10 minutes** [O: "Yes, CLEAR after two (Recommended)", 2026-12-24], **before a fifth within an hour and before a seventh within 4 hours** [O: "Yes, add both (Recommended)", 2026-12-25]. **It is no lock: rewards go on** (`warn=fill`). A software setting. How it works [K]:
       - The microcontroller adds up the quarter turns of both buttons over the last 10 minutes, hour and 4 hours. The length it hands the FPGA for the next press is never more than what is left of two, four and six fills. Shorter presses count with what they gave.
       - **Used-up fills alone set nothing.** Without another press the count ages out by itself. So a tube change (a purge and a fill) doesn't hold up the purge at the end.
       - **Only a press that asks for more than is left sets `fill`.** It gets the rest, or nothing if nothing is left; then `fill` and the alert stand, and PRIME and PURGE do nothing. A press that is let go before it reaches the end of the rest sets nothing. *Why a press that is cut short counts too:* otherwise a wire with 12 s of contact every 200 s would never be caught.
       - **With a length of 0 the FPGA ignores both buttons:** no `MANUAL`, no dark, no dose cancelled (property 27). **It goes on watching the real buttons:** a PURGE that is still latched in, or a stuck wire, starts nothing by itself after CLEAR or at a start; it must first be let go for 1 s [S]. The microcontroller reads the buttons itself and sets `fill`. *Why:* otherwise a wire that closes every few seconds would keep the pump dark and cancel waiting doses, although it gives no juice.
       - **`fill` stays until CLEAR,** also over a restart (FRAM). Only the button at the box ends it: an unlock from Xcon doesn't. CLEAR also empties the count.
       - **The count survives a restart** (FRAM). The whole length is written when the microcontroller sees the contact, and corrected at the end of the press. **Not when the length is handed over:** then every switching-off would count as a fill. A power cut in the first few milliseconds of a press can lose about a quarter turn; later ones can only make the count too large. **Only time with power counts** (as in 5.5), so after a pause without power the last fills look younger than they are, and CLEAR may be needed once more than necessary. If the memory can't be read, two fills count as just given.
       - At most 64 presses are kept. If there are more, the two oldest become one with the later time, so the count can only become too large.
       - **What always holds,** for every wire: at most 28 mL in any 10 minutes, **56 in any hour and 85 in any 4 hours; after the weighing 31, 63 and 94** [S: `hardware/fast/sim/buttons.py`, C].
       - **The worst wire above ends after about 28 mL (31).** One with 12.9 s of contact every 5 minutes ends after 56 mL (63), about 20 minutes. Regular wires that are caught gave at most 85 mL (94).
       - **Not caught: a patient wire** that never asks for more than is left. It can go on **without end at about 21 mL an hour, 23.5 after the weighing;** six fills every 4 hours for a day make about 508 mL (564). So "at most 95 mL", as the owner was told with the question, holds for the regular wires tried, not for every wire. Without the slow windows it was 169 mL an hour (188).

         | | Worst uncaught wire (after the weighing) | More CLEARs |
         |---|---|---|
         | 10 minutes alone | 169 mL an hour (188) | - |
         | and 4 fills in 1 h | 56 mL an hour (63) | none in the sessions tried |
         | and 6 fills in 4 h | 21 mL an hour (23.5) | one with four animals one after the other |
         | **both: the design** | **21 mL an hour (23.5)** | **the same** |

       - **When staff need CLEAR** [S, with sessions made up here]: never for a fill, one tube change and a purge, nor for three animals one after the other. **Once for four animals** with a fill and a purge each, at 30 minutes or at an hour each. Once for a tube change if every fill takes two presses, as with a 5 m line of 2.4 mm bore; that needs it already with the 10 minutes alone. **If the pump is switched off after each session,** the pauses don't count, and short sessions of four to six fills need about one CLEAR a day more.
  6. **A button that stays pressed doesn't make the pump useless.** 30 s after its movement has ended, or 30 s after a start with it pressed, it is ignored: `warn=button`, and the pump gets ready. It counts again once it has read released for 1 s. While PRIME is ignored, PURGE works, and the other way round.
     - The PURGE that stays in is no exception: after its one press it stops, and 30 s later the pump gets ready although it is still in. `button` says so. Staff press it out before the next use.

  Checked by running through every order of events for up to 4 pulses (`hardware/fast/sim/prime_totals.py`): the four totals and `queued` always add up to the pulses seen. A deliberately wrong rule is found.
- **If the motor permission goes during a movement, the movement ends there and never resumes.** The FPGA reads the permission on a pin.
  - "Run" off at once, without the 20 ms of holding, which needs a rail. Then `STOPPED`, queue emptied.
  - **A dose** that had begun ends as `unknown`; waiting ones are `cancelled` (property 18). **PRIME and PURGE** end and need a new press.
  - **The motor coasts:** about 5 to 11 steps, up to 26 ms [C: 250 rpm, 0.05-0.09 N·m, inertia 3.7-5.0 × 10⁻⁵ kg·m²]. So for 100 ms up to 15 steps count as coasting, in both chips. **15 steps are 0.020 mL,** and they are in no total if they come after a confirmed dose. This holds only if a movement was under way.
  - **The leg test after it is void:** without a rail it always reads zero. It counts neither as passed nor as failed.
  - "Run" comes on only when the permission has been there for 10 ms, and only for a new movement.
  - The permission also falls at every arming, for the rail test (5.1). Nothing moves then, so it is no fault.
- **MANUAL:** 216 quarter turns (240 after the weighing, never more than 260), or until release, in one go. Both buttons active: stop until both are released. **The microcontroller counts the turns too** and takes the permission away 10 quarter turns above the number in force. **It also counts the time of "run",** which needs no encoder: the same number of turns at 60 ms each, and 0.6 s more (5.1). A lock and the permission apply to it as to a dose. While the pump waits for a new try, or a check has failed, PRIME and PURGE work, so a tube can be freed and filled.
### 4.3 Interfaces
In: request, encoder A/B/Z, PRIME, PURGE, both permissions, **the number line** (below), the fourth fiber, restart. Out: bridge ×4, run ×2, start current, light, heartbeat, **one 100 µs pulse for each accepted request**, `ready`, status to the microcontroller (one direction). The light goes to the microcontroller too: the check "own reading of a dose against the light" (5.1) can't wait for the 10 ms frame.
- **Snapshot:** every 10 ms one clock edge copies the four totals, `queued`, the count of the minute, `up`, the state and the bit "just started" into a holding register, which goes out as one frame with a checksum. The microcontroller uses a frame whole or not at all; a line never mixes two frames, and its first byte leaves at most 20 ms after the snapshot (design value). It is only put together when the fiber is free.
- **`up`:** milliseconds since the FPGA started, 32 bits, from its crystal. It wraps after 49.7 days and starts again at 0 with `fboot`, not with `boot`.
- **"Just started"** is 1 from the FPGA's start until its first permission `ready` (5.3). The FPGA has no memory of its own: `fboot` is counted by the microcontroller.
- **Both "run" lines also go to the microcontroller,** as the start signal for the leg test. Read singly, a fault in the other would stay unseen.
- **Number line, microcontroller to FPGA:** one frame every 100 ms, with its complement and a checksum. It carries the minute limit, the PRIME length, whether the encoder is run anyway (5.5), and, until the first permission `ready` after a start, the doses of the last minute (5.3); a count that changes (below); and the request for the one test of 5.1, "can the permission stop the motor?". **It can't ask for a dose, go above the fixed bounds or clear a lock.**
- **Each chip watches the other, in software:**
  - The microcontroller sees heartbeat and frames of the FPGA. Without them it takes both permissions away within 0.1 s and **restarts the FPGA** through one line to its PROGRAMN pin (55 ns low or longer [V]): the FPGA loads its own flash again. The line can't program it. (The pin must stay reserved for this in the FPGA's settings.)
  - The FPGA stops if no valid frame **with a new count** has come for 0.5 s. So a microcontroller that hangs with its permissions still high is noticed too.
  - **The count is made by the pass of the loop that has finished all checks,** and nowhere else. So a hanging program whose serial hardware goes on sending the last frame is noticed after 0.5 s as well; without the count never [S: `hardware/fast/sim/run_watch.py`].
  - **The microcontroller's watchdog is served at the same single place.**
  - **This watch is tested at every start:** in the first dark, before its first normal frame, the microcontroller sends frames **with the same count** for 0.6 s and looks whether the FPGA reports "no new frame". That tests the clock and the look at the count together; frames held back would test only the first [S]. During this test the report isn't `logic`. It costs no time: the dark lasts 3.4 s anyway. **If the test fails: `warn=watch`,** the pump goes on [K]. Left then: the watchdog alone.
- **After every start of its own the microcontroller restarts the FPGA once** [K]. **Why:** when the only pack is off for 119 to 145 ms (full) or 65 to 90 ms (at 10.5 V), the 3.3 V sag and don't reach 0 [S: `hardware/fast/kicad/power.md`], and the FPGA doesn't get the clean start its sheet asks for. It could then run with spoilt settings.
  1. In reset the microcontroller gives no permission, so the FPGA is in `STOPPED` 10 µs after the reset began. **A dose that was turning has already ended as `unknown`, and the queue is empty: the restart can't end a dose.**
  2. It waits up to 40 ms for a valid frame **that shows `STOPPED` and `queued=0`,** and passes over any other. A frame may leave up to 20 ms after its snapshot, so the first one can still show an open dose and a full queue; the restart would wipe them, and they would be in no total.
     - **It compares the frame with the FRAM,** because the FPGA may have run on with spoilt contents, and a good checksum doesn't prove those. It takes the totals only if none is below the stored one; if `given`, `unknown` and `cancelled` together are at most 20 above it (16 can be open at once; in the 0.1 s before the watchdog acts at most two more are finished; the rest is reserve) [C]; and if `refused` has grown by no more than `up` allows, one for each 5.8 ms.
     - **If the frame is taken, its result stands.** The FPGA has already booked the dose that was turning, so the mark "a dose is open" is only cleared. Totals and mark go into the FRAM in one record.
     - **Otherwise the FRAM counts,** as after a power cut (5.3), and only then does the microcontroller itself book the open dose as `unknown`. So it is booked once either way.
     - **For the minute always the larger number of the two.**
  3. **10 ms after the FPGA's 3.3 V has come into its window,** after 100 ms in any case, it pulls the restart once. Not at once: Lattice wants no falling edge at PROGRAMN before the chip has had the time it needs to raise INITN [V: FPGA-TN-02154-2.2, table 16.1; `hardware/fast/kicad/chips.md`]. The 10 ms are ours [K]. The FPGA loads its flash in about 2 ms [V, typical].
  4. The first frame must show `up` begun afresh. If not, the restart line doesn't work: `warn=watch`, the pump goes on.
  5. Then the test of the watch (above) and the rest of the dark. All of it fits into the 3.4 s.
  - **It can't repeat a dose either:** the FPGA starts with an empty queue and the minute used up, and wants the request line low for 1 s. A pulse that is under way is lost, not kept.
  - So `boot` and `fboot` both rise at every start of the microcontroller. If the FPGA alone restarts, only `fboot` does.
  - **The same once more whenever the FPGA's 3.3 V was out of its window** and is back, but not while `supply` is run anyway. It belongs to the failed check `supply`: **one restart for each new try, at the growing intervals of 5.2,** in the end one a minute. So a reading at the edge of its window can't restart the FPGA again and again.
  - **It works only if the microcontroller itself resets when its 3.3 V sag.** From the factory it does so only below 1.60 to 1.69 V [V]. So its brown-out reset is switched on, at the highest level (5.7).
- Programming pins on an inside connector only; none but PROGRAMN is wired to the microcontroller.
- **PROGRAMN** [V: FPGA-TN-02155 5.1]:
  - **By default it is an ordinary port once the FPGA runs, and then the restart does nothing.** The setting SDM_PORT must be PROGRAMN. JTAG_PORT stays enabled; the SPI and I²C ports are disabled.
  - Held low it keeps the FPGA from starting. Pulled low while the FPGA loads its settings, it starts them afresh. So the microcontroller pulls it low once, lets go, and waits for the heartbeat before it tries again.
  - **At every power-up it is active, whatever the setting says,** and while the settings are erased or written it must be high [V: 5.14.1]. The BSS138 is off then, and the pull-up holds it. **So the FPGA isn't restarted while somebody programs it:** the microcontroller, which misses the heartbeat, must be held in reset or be blank meanwhile (task J1).
- **The other pins of its settings:** TCK 4.7 kΩ to ground, TMS, TDI and TDO 4.7 kΩ up, **and 4.7 kΩ up at CSSPIN, SN, SCL, SDA, DONE, INITN and PROGRAMN too** [all V: FPGA-TN-02154, p. 12; the first two and the last three had 10 kΩ until 2026-12-25]. A blank chip listens on the SPI and I²C ports. DONE has a test pad [K]. **Once the FPGA runs, DONE is an ordinary port** [V], so the pad doesn't show that the chip has started; the heartbeat does. **The FPGA's 3.3 V has 60 µF,** as Lattice asks: 4 × 10 on sheet 5, three of them new, and 2 × 10 on sheet 2; and 100 nF at each supply pin. MCLK has only its pull-up inside. JTAGENB does nothing while the JTAG port is enabled.
- **A fourth fiber port for unlock and stop from Xcon, planned as fitted** [K], 4.3.1. The owner said yes to the stop, as wl-sync reports; to be confirmed with the owner before anything is ordered.
  - It takes the receiver, one FPGA pin, one microcontroller pin and the place in the front wall, X 142 mm. Both chips read it. **Without a fiber or a receiver it reads "no stop".** A port without a fiber wears an opaque cap.
#### 4.3.1 The fourth fiber: unlock, stop, run anyway and new limits from Xcon. Planned as fitted
The owner wants a lock to be cleared by the button at the box "or a switch in xcon" (2026-12-24). wl-xcon proposed a serial message, and both peers prefer a separate fiber to the reward line. **wl-xcon and wl-sync agreed on paper on 2026-12-24** to the message, `HELLO`, the stop, `lock=` and `rx=`. **The stop, and the lock after 2 s of it: the owner said yes in wl-sync's session, as wl-sync reports;** the owner's exact words aren't here, and it is confirmed with the owner before anything is ordered. The button at the box stays.

**`RUN`, `SET` and `CONFIRM` are new** (the owner's answers of the same day). **wl-xcon accepts them, on paper, as it reports on 2026-12-24,** with a name, a second confirmation and a record.

**The port is on every pump; no sender is built yet.** For the kiosk **the owner decided on 2026-12-26 that it gets one, as wl-xarcade reports:** on its board's revision 2, fed from the kiosk computer's USB. **When the kiosk may stop or unlock the pump is open;** the owner decides it, with wl-xcon. Until a rig has its sender, Xcon can't clear a lock there, let the pump run anyway, change limits or stop PRIME. The box itself can do all of it but one: from there only the standard limits can be put back (5.6).

**Why not the reward fiber:** a message there would be logged as reward commands, a pulse over 100 ms raises wl-sync's stuck-line alarm, and "may dose again" would share the wire whose faults the lock guards against. The fourth fiber comes from Xcon's computer and doesn't pass through the sync box, so it also works when that box has failed.

**The line:** 9600 baud, 8N1. **Dark is idle.** Light is a 0 bit, as on the status fiber. A dark, cut or unplugged fiber, an unfitted receiver and a sender without power all mean: no stop, no unlock.

**The messages, read by the microcontroller only**

| Message | Does |
|---|---|
| `UNLOCK lock=2718281829 why=limit *HH` | What CLEAR does |
| `RUN fail=3141592653 why=memory hours=12 *HH` | Lets the pump run although these checks failed (5.5). `hours` 1 to 12. **Refused if the number or the words aren't those of the line at that moment** |
| `RUN fail=3141592653 hours=0 *HH` | **Ends it early.** Needs the number only; so not while `short` or `logic` stands, because `fail` is 0 then: CLEAR at the box. May be repeated until the line shows `force=0`: a second one finds a new number and does nothing |
| `SET new=306,153,240 *HH` | Asks for new limits: minute, reward, PRIME (5.6). Nothing changes yet. **Refused while the pump is pumping or doses wait** |
| `CONFIRM new=306,153,240,1618033988 *HH` | Puts them in force: the values and the number exactly as the line shows them. Refused in the same cases |
| `HELLO *HH` | Only counted: the test that the fiber works |

The rules below are written for `UNLOCK`; checksum, times and the way the result is learnt hold for all. **Old, repeated or late messages do nothing,** because each acts only on a number that the pump has drawn afresh and shows at that moment [S: `hardware/fast/sim/fourth_fiber.py`]. An old `SET` can at most show a waiting value, which lapses after 60 s.

`UNLOCK lock=2718281829 why=limit *HH`

| Part | Rule |
|---|---|
| `lock` | **The pump's own number for this lock** (new field in the status line, below). The sender copies it |
| `why` | The locking words exactly as the status line shows them, in the same order (`limit`, `extra`, `stop`, `stuck`). In `RUN`: **every one of the words `current`, `clock`, `encoder`, `memory`, `supply` that the line shows,** those in `why` first, then those in `warn`. So checks that are run anyway already are named again. **Both stand complete in every line** (5.4), so they can always be copied |
| `*HH`, line end | Checksum as in the status line |

- **The number comes from the pump, not from the sender** (changed against the proposal). A sender's own counter would have to survive restarts, a new computer and a new memory chip on two sides, and would either lock staff out or let an old message count again. Here the sender stores nothing.
  - 32 bits, in the FRAM in the same record as the lock, read back like it (5.3). **A new random number for every lock and every reason added to one,** from the chip's own generator. **Both copies are stored and read back before the first line shows it.** So nothing depends on the last number, which a power cut could lose. It survives a restart together with the lock.
  - So a recording, a repeat or a late message never fits a later lock, and a message for another pump doesn't fit this one. "Once per lock" follows by itself.
  - An old message fits by chance once in 4 billion.
  - **If the generator fails,** the number is made from the chip's own fixed 96-bit number, the restart count and the time since the start. **If the memory fails,** the number lives in the chip alone. So there is always a number, and "All from Xcon" holds for every lock.
  - If a second reason comes while a person is looking, the number changes and the unlock is refused: the person confirmed something else.
- **Accepted only if everything fits:** the pump is locked; number and reason match; checksum right; at least 20 ms of dark before the first letter; the whole message within 500 ms; no framing error. One mistake discards all of it.
- **It does what CLEAR does, no more.** The count of the minute, the dark, the quiet line and the self-test stay.
- **How the sender learns the result:** only from the status line. Accepted: `lock=0` within 100 ms, `armed=1` about 5 s later. **No change within 2 s: refused or lost.** The sender says so and **doesn't repeat by itself;** a person looks and confirms again.

**Stop: steady light, seen by both chips without reading text**

| Light without a break | What happens |
|---|---|
| up to 1 ms | Part of a letter (at most 9 bits, 0.94 ms) |
| **50 ms.** Dark shorter than about 50 µs is no break; the shortest real gap in a message is 104 µs | **Pause:** the FPGA goes to `STOPPED` and empties its queue; the microcontroller takes `ready` away and, 30 ms later, the motor permission. A dose that is turning ends as `unknown` |
| **2 s** | **Locked, `why=stop`** (new word), kept in the FRAM like every lock. CLEAR or an unlock ends it. The owner's yes, as wl-sync reports; to be confirmed |

- **Why 50 ms:** 50 times longer than any letter, and less than one dose. A shorter flicker does nothing. A longer one costs a pause of about 5 s and the rest of that reward, never juice. **Both times are to be checked against wl-xcon's arrival tests.**
- **Why a deliberate stop locks** (changed against the proposal, and against the earlier text here): the light can end without anybody wanting it, when the sender's computer restarts, its cable is pulled or its USB port sleeps. **Then a pump that gets ready by itself would let the same fault pour again, with nobody having looked.** With the lock the sender needn't hold the light, a dead sender can't undo a stop, and the look and the name come with the unlock. The price: a sender stuck at light locks the pump until somebody comes. It needs somebody anyway. After it the animal gets no juice until a person unlocks.
- **After a pause below 2 s** the pump gets ready by itself: dark for at least 3.4 s, then the quiet line and the self-test. A pause is treated as a disturbance, not as a decision. So the sender holds a stop for at least 3 s, then checks for `why=stop` with a `lock` number, and sends it again **until** it stands: a repeated one can be lost as well (5.1). When it ends the stops all the same: below, with the `HELLO`.
- **It stops PRIME and PURGE too** (changed: they were to go on). The motor permission falls, which opens the supply switch apart from the FPGA. So it also ends a pump whose dose logic runs away. The button must be pressed again afterwards.
- **A stop while locked** adds the word `stop`, once, and so gives a new number after 2 s. An unlock on its way then no longer fits.
- **An unlock during a stop** can't arrive: the light is steady, no letter gets through. While the light is on, nothing unlocks for long: after CLEAR the lock comes back in 2 s. Staff unplug the fiber.
- A stop may be repeated at any time and needs no confirmation. **Between two stops at least 1 s of dark, never more than 3 s** [K, C]. With a `HELLO` in it (below) it is about 1.3 s:
  - After the light ends the pump needs at least 3.4 s of dark and 1 s of quiet line, 4.4 s, before it is ready. So it never gets ready between two stops, wherever a restart of either chip falls. From 4.4 s on it could.
  - A restart keeps the microcontroller from believing the line for about 0.2 s. The light still there after it counts from then on (5.1). So one restart can cost at most one stop; the second one locks.
  - Any dark above 50 µs starts the 2 s afresh: **two short stops don't add up to a lock.** Steady light is a letter with a framing error and discards the message, so two stops are never a message, let alone an `UNLOCK` with the right number and checksum.
  - A stop while `stop` already stands changes nothing, nor the number.
- **If the line is silent during a stop:** the sender repeats until a line shows `why=stop` or a named person confirms having looked. Staff switch the pump off at the box at once; if it doesn't go off, they take the packs off their plates.

**Its weak side: a dead fiber isn't noticed when a stop is needed.** So the message `HELLO *HH` changes nothing and is only counted. Xcon sends it at the start of each session, and again about once a minute if it likes, and sees the count rise.

**Its plug also fits the reward port.** With the two swapped no request and no message gets through, and a stop gives a dose instead of stopping (8). **So a rule for the senders, wherever a stop fiber is used** (agreed on paper on 2026-12-26 by wl-xcon, for chair rigs and kiosks, and by wl-xarcade):
- **No reward until this session's own `HELLO` has counted, and again after any plug was pulled and put back.** Counted means: the first number of `rx` is another one than just before the `HELLO`, it isn't 0, and `boot` is the same. A number from before proves nothing.
- **It is no dead end** (wl-xcon's condition). `HELLO` changes nothing, so the sender repeats it a few times. If it still hasn't counted, **a named person who has looked at the fibers may go on for that session,** with a standing alert: the pump can't be stopped from there; it is switched off at the box. What a kiosk with nobody near does is open; wl-xcon asks the owner.
- **Both numbers of `rx` go on from 9999 to 1, never back to 0** (new, 2026-12-26). 0 only means "nothing since `boot`". If they stayed at 9999, after about 7 days with one `HELLO` a minute, it could never count again.
- **If the `HELLO` didn't count, the sender doesn't try to stop over the fiber at all.** It tells staff to switch the pump off at the box.
- **When repeated stops end** (new, 2026-12-26; wl-xcon and wl-xarcade haven't answered yet; it replaces a rule by the totals): **If `why=stop` doesn't stand after a stop, send `HELLO` in the dark before the next one,** at least 20 ms after the light. If it counts, the fiber is right: go on with the stops. If two in a row don't count although new lines arrive with the same `boot`, end the stops and tell staff to switch the pump off at the box. A rise of the totals alone ends nothing: when pulses go on by themselves, a right stop also ends a dose as `unknown`.
  - **It fits into the dark between two stops** [C]: 20 ms, the message 12 ms, 100 ms until the line surely shows it, at most 1.1 s until the next line begins, 43 ms for that line: **about 1.3 s of the 3 s.** The sender judges only a line that began at least 100 ms after its `HELLO`. A line with a new `boot`, or none, counts neither way.
  - Doses that stops gave count as given, toward the upper limits only, not toward the daily minimum (agreed by wl-xcon).
- **Names:** printed beside our four ports (9). The stop fiber wears a sleeve in the lab's magenta (`#C9187B`) with the word STOP at both ends (the owner, 2026-12-26).

**In the status line:** `fail=`, `force=`, `set=` and `new=` (5.4); `lock=` (0 = not locked; **any other number = locked,** one rule for every reader), `rx=good,bad` (messages with a right checksum, messages refused or damaged; each starts at 0 with `boot` and goes on from 9999 to 1), and the word `stop`. With them the longest line has 500 bytes (5.4). **That is the ceiling: anything longer needs wl-xcon's word.**

**It stays with Xcon** [O]
- **Before it unlocks** ("In person or on camera"): a person confirms with their name that they looked at the animal and the juicer, there or on camera. The name and the reason for the lock are recorded.
- **Which locks** ("All from Xcon", against the recommendation): every lock, also after the minute limit or an extra dose.
- **One message per confirmation.** The program never unlocks by itself, nor after a restart. The pump can't check any of this. A program that reads the number and answers alone would pass; nothing at the pump can tell.

**Our earlier proposal is withdrawn:** after a stray pattern or a second lock within 10 minutes, only CLEAR at the box. The pump's own number already stops a sender that repeats itself, and "All from Xcon" stays whole.

**An unlock doesn't end pulses that go on** (section 11, point 10): below 20 mL a minute they never lock the pump, and an unlock after another lock lets them go on. A line that sticks again and again locks after about 3 doses (`stuck`, 5.2), and each unlock allows about 3 more while the fault is there. **A stop does end both,** and it also locks.

**At the pump:** HFBR-2412TZ, as the reward input; pull-up to 3.3 V, dark = high = idle. One pin at each chip; the microcontroller's must be a serial receive pin. The port gets an opaque cap when no fiber is in it: room light can read as light, which here means a false stop, never an unlock.
**The sender** (by wl-xcon, calculated, neither built nor simulated, about $65): the plan, task X2.
### 4.4 Properties to be proven formally
1. The light rises only (a) at the confirmation of an accepted dose: 50 steps issued since its start and the shaft at the threshold; or (b) on entering `READY` after at least 3.5 s of dark; or (c) with "run anyway" for the encoder, when 50 steps have been issued and the step time has passed; that dose is `unknown`, never `given`.
2. Dose rises never exceed accepted requests, and each increment of `given`, and in case (c) of `unknown`, makes exactly one dose rise, followed by at least 22.5 ms of light unless the permission drops.
3. One rising edge of the request gives at most one dose; a constant level gives none.
4. Outside `READY`, `RUN`, `REST` and `MANUAL` no step is ever issued, except the 2 of `ALIGN`. `MANUAL` leaves only through `DARK`.
5. After any stop the queue is empty before the light can return.
6. After any stop, fault, reset or `MANUAL` the light stays dark for at least 3.5 s of clock time.
7. In any 60 s at most the number in force are accepted and not cancelled, the block from before a restart included.
8. A light period between two doses is never shorter than 22.5 ms.
9. **The numbers in force are never above 330 and 260,** and change only while nothing is waiting or running. One press of PRIME or PURGE never gives more than the number in force, and none at all when the microcontroller hands over 0.
10. PRIME and PURGE together give no step. Never both transistors of one bridge leg on.
11. Requests = given + refused + cancelled + unknown + waiting + running, at every clock edge.
12. Counters never go down. Every state is left or is a declared resting state.
13. The dark before a dose rise is never shorter than 35 ms.
14. Every accepted dose ends as given, cancelled or unknown within a fixed time.
15. Loss of a permission leads to `STOPPED`. **Lost means: low at the input for 10 µs without a break.** Shorter dips change nothing.
16. **In every snapshot sent to the microcontroller, given + refused + cancelled + unknown + queued = the requests seen up to that same clock edge.** No dose is in none of them, none is in two.
17. `armed` never falls between the start of a run and its last dose, unless the pump leaves for `STOPPED`, `LIMIT` or `MANUAL`.
18. **`cancelled` means that no step of this dose was issued.** One step or more, and it ends as `unknown` or `given`.
19. `up` rises by one every 25,000 clocks and is never copied apart from the totals.
20. After "run" falls no leg changes for 5 ms, unless "run" is wanted again; then both legs are high until 10 µs before the next "run". No leg changes while "run" is on except by a step.
21. **No step in `MANUAL` changes a total or raises the light, and `MANUAL` is only entered with nothing waiting or running.**
22. "Just started" falls only at a permission `ready`, and rises only at the FPGA's start.
23. **The FPGA starts with the minute used up.** Only a valid frame changes that, only before the first `ready`, and never to more than the limit less that number. If the FPGA has run on, a number can only make the count larger. No number issues a step, raises the light or changes a total.
24. **No step and no "run" without 10 ms of motor permission before it. When it falls at the FPGA's input and stays low, "run" is off within 15 µs (10 of them the filter; the AND gates cut the current at once), and that dose, PRIME or PURGE never goes on.** A button needs a new press. **One exception:** when a frame asks for the test of 5.1, "run" goes on once for 10 ms without the permission, in `DARK` and without a step.
25. **0.5 s without a valid frame that has a new count leads to `STOPPED`.** In the first dark after a start it only sets the reported bit.
26. **A button starts `MANUAL` only after 1 s of unbroken release.**
27. **While the length handed over is 0, PRIME and PURGE change nothing:** no state, no light, no waiting dose, no total. **The 1 s of release (26) is always measured at the real button, also during this time.** A button that is held when the length stops being 0 must first be let go for 1 s.

## 5. Microcontroller
**It can only stop, or give back what it took away.** It can't start a dose. It hands the FPGA the limits and, after a restart, how many doses the last minute held (5.3). Two permissions: **motor** (missing = supply switch open and pass gates off) and **ready** (missing = light off by an AND gate *and* `STOPPED` in the FPGA). Inputs: raw request line, accepted-request pulse, `ready`, "run", each of the buttons, encoder, heartbeat, FPGA status, the light, the fourth fiber, one leg signal of each phase, temperature, float, the voltage behind the main switch, pack voltages, 9 V, 5 V, the ports' 5 V and the FPGA's 3.3 V, current of each phase, current of the motor rail.

### 5.1 Checks
**Three results are possible.** *Lock*: a person must clear it. *Try again*: the movement stops, dark, an alert, and a new try by itself at growing intervals (5.2); a named person can let it run anyway (5.5), **but only for the checks marked "reading"; a "guard" is never passed over** [K]. *Warn*: the word stands in `warn`, the pump goes on.

| Check | Limit | Result |
|---|---|---|
| Turn without a request or button | 3 steps, added up over the whole pause: the movement is stopped. If the permission goes in a movement, 15 steps in 100 ms are coasting (4.2) | **Warn `moved`**, try again. **From 50 steps (one dose) within 10 minutes: lock `extra`** [K] |
| Turns above accepted requests (one-sided; slack cleared at each idle) | 25 steps: warn `moved`. **1 dose: lock `extra`** | as said |
| Accepted requests above raw edges, confirmed by the FPGA's own count | 1 | **Lock `extra`:** a dose nobody asked for |
| Own volume count | limit + 5 doses in 60 s | **Lock `limit`** |
| Reward line stays high again and again | third time in 10 minutes (5.2) | **Lock `stuck`** |
| PRIME or PURGE turns further than it may | 10 quarter turns above the number in force | Motor permission away; warn `moved` |
| **"Run" *comes on* with no open dose, no button and no `ALIGN`** (new; needs no encoder) | At once: the edge is caught in hardware and judged at the next pass, 1 ms later. A button counts only if its length isn't 0. For `ALIGN` see below. Exception: the 10 ms the microcontroller itself asks for (property 24) | **Guard.** Motor permission away; try again, `logic`. **While the encoder is run anyway: lock `extra`,** because nobody can see whether it turned |
| **"Run" *stays on* with no open dose, no button and no `ALIGN`** (new; needs no encoder) | more than 50 ms | The same |
| **"Run" on for longer than the open doses need** (new; needs no encoder). A motor that stands under current is found here too | Each dose is due 62 ms after the one before, or 84 ms after its request or after "run" came on, whichever is latest; 10 ms more are allowed. **All delays of 10 minutes together: 40 ms.** While the encoder works, a dose it has confirmed adds nothing, nor does a missing one: a stiff pump isn't a broken one, and the encoder's own checks find extra turns. **While the encoder is run anyway every dose counts,** although it is booked as `unknown`. PRIME and PURGE: 60 ms a quarter turn and 0.6 s | The same |
| Record in the FRAM read back from the chip after every write (5.3) | Not the same, or not written and read within 20 ms | Reading: try again, `memory` |
| **Commanded steps, counted at the legs** (new; needs no encoder; below) | While the encoder is run anyway: more than 2 steps above 50 for each dose accepted and not cancelled, added up over 10 minutes; more than 3 above at a light; or more than 12 ahead of the lights. PRIME and PURGE: 50 steps for each quarter turn in force, and 10 quarter turns more. In `ALIGN`: more than 2 | **Guard.** Motor permission away; lock `extra`. In `ALIGN` as for "run" with nothing asked |
| **Count and leg states don't fit:** both phases switched at the same moment (new; below) | two readings, 1 ms apart or more, in one movement | While the encoder is run anyway: the same. Otherwise warn `watch` |
| Does the step count itself still work? | **Encoder in use: a *confirmed* dose** where count and shaft differ by 3 steps or more. Missing, cut-off and `unknown` doses decide nothing. **Encoder run anyway:** 3 or more forward steps too few against 50 | Warn `watch`. The count then decides nothing until 100 doses in a row have fitted (below) |
| Rate of the heartbeat, against the microcontroller's **own** crystal | off by 1 to 2 % | Reading: try again, `clock` |
| **The microcontroller's own 8 MHz stopped, or missing at the start** (new) | At once: the chip then goes on with its internal clock and gets an interrupt [V] | Reading: try again, `clock`. Run anyway it uses the internal clock, up to 1.75 % off, so a healthy FPGA can also look 1 to 2 % off: the same word |
| **Heartbeat missing for 10 ms, or rate off by more than 2 %** | | **Guard:** try again, `logic`; the FPGA is restarted |
| **Never ready** (new) | No `READY` for 8 s [K; the way there takes 3.5 + 1.0 + 0.1 s], with both permissions given and nothing else the matter. **The 8 s start afresh** with every light on the request line, every press or release of PRIME, PURGE or CLEAR, the end of a movement, every lost permission, a start of the FPGA, and the end of `history` or `hot` | **Guard:** `logic`, and the FPGA is restarted. **The pump tries again by itself at the growing intervals of 5.2,** `logic` stands meanwhile. One such time alone needs no repair. For example a permission that doesn't reach the FPGA |
| **No new valid frame from the FPGA: `up` stands still** | 100 ms (ten frames): reading, `clock`. **500 ms, or the FPGA reports that it gets no frame: guard,** `logic` | Try again. Until then and after it the line shows the old totals **with their own old `up`**, never as new |
| Own reading of a dose against the FPGA's light | 12 ms (10 ms net + 2) | Warn `count` |
| Shaft total, without `MANUAL`, against 50 steps × `given`, at each idle | 25 steps too few | Warn `count`. An `unknown` dose sets the comparison afresh |
| Encoder: no change at all while `ALIGN` moves the shaft; **or two missing doses in a row** (not cut off by the supply, nor by a test of the supply), because it can also fail only in motion | 2 steps; 2 doses | Reading: try again, `encoder`. **From the second missing dose on "run anyway" is offered.** A blocked shaft, a jam and a weak pack look the same |
| Current of each phase in `ALIGN` | 2.7-4.3 A | **Warn `phase`** [K]. Shows an open limiter from 12 to 14 V up, an open coil, a blown phase fuse. **It doesn't show a sense resistor that is bridged or open:** the reading stays normal (next rows) |
| Rail current in `ALIGN`, **more than 20 % below** the sum of the phases | mean over 5 ms, three times in a row | **Warn `phase`** [K]. A sense resistor is open, or a reading is wrong. That phase is dead and doses miss |
| **Rail current more than 20 % above that sum** (new; "Rail against phases" below) | The same. In a movement: more than 30 % above, mean over 20 ms, three times in a row | Movement ends. Reading: try again, `current`; may be run anyway |
| **Too much current, in a movement or in `ALIGN`** | the reading above 6.0 A in one phase for 0.5 ms, sampled at least every 0.1 ms. The reading lags the current by 0.55 ms (3.2) | Movement ends, the dose is `unknown`. Reading: try again, `current`. Run anyway, the limiter and the phase fuse stay |
| Current with "run" off, legs still apart, read 4-5 ms after "run" falls (timer and converter started by the edge, not by the loop) | **Each phase: below 0.2 A is zero** (the amplifier's offset looks like about 0.01 A). **Rail: below 0.3 A counts as zero.** Bleeder, drivers and clamp path take up to about 55 mA, and the amplifier's offset (0.5 mV at most on 5 mΩ [V: INA180]) alone looks like 0.1 A | **Guard:** try again, `short`. Finds a shorted pass transistor, which gives amperes. **If the same reading stays while the supply switch is open and the rail at 0 V, no current can flow and the reading is wrong:** warn `sensor`, and that amplifier no longer counts. For the rail's reading a healthy fall at the next arming shows the same |
| **Rail fall, timed at every arming, before `ALIGN`** (supply switch opened during the dark) | From full to half through the bleeder. **Healthy 118 to 552 ms, the longest with every error at once** [S: `hardware/fast/sim/power.py`]. With a leak of 0.1 A 17-56 ms, of 0.3 A 6-21 ms; with 0.06 A 26-86 ms, so found only sometimes [C, capacitor ±20 %]. With a short of 0.3 to 3 Ω 2 to 4 ms [S] | **Below half in less than 10 ms, twice in a row: the rail is shorted. Guard, `short`** [K]; tried again at the growing intervals, so a pump whose fault has gone comes back by itself. Once, or 10 to 60 ms: reading, `current`. **Not at half after 600 ms: the test in the next row** |
| **Rail current while the rail fills** (new) | First 10 ms after the motor permission, by the converter's own limit, sampled every 0.1 ms: above 10 A. A healthy start reads at most 5.7 A, also with a loose plate contact or a pack snapped on [S] | Its interrupt takes the permission away. Reading: try again, `current`. **The fall of the rail is timed right after it, from whatever voltage it had reached:** half in less than 10 ms counts as in the row above. **The reading is also taken before the permission, with the supply switch open and the rail at 0 V. Above 2 A there, it is wrong:** `current`. **If it is wrong there, or if the cut came before the rail reached 1 V, then at each arming while `current` is run anyway the pump first tests without the current reading, by permissions that grow:** the first 0.25 ms, each next one 12 % longer, 20 ms of pause, at most 25. **Healthy:** the rail reaches 1 V, and more than half of it is left 10 ms later. The reading is wrong, and the cut is passed over. **A sign of a short:** the rail reaches 1 V, but less than half is left; or it stays below 1 V, is below 0.3 V 10 ms later, and the 2200 µF sags by 0.15 V or more with its lowest point no later than 2 ms after the permission's end. A sag that is lowest later doesn't count: a pack's contact opened. **After a sign the same length again; four signs in a row: `short`.** Anything else in between starts the count afresh; a permission put off or not counted leaves it as it is. **A look over the whole pause,** from 5 ms after the last permission's end: if the 2200 µF falls by more than 0.05 V, the permission is put off to the next slot. **20 put off or not counted, together: `supply`.** None of these after the last length: the switch doesn't close, `supply`. The sag is taken from means of three readings, one each 0.1 ms, up to 4 ms after the permission. [S: `hardware/fast/sim/power.py`, `feel` and `loose`; `hardware/fast/kicad/power.md`]: right in every case tried, and Q104 warms by at most 40 K, up to about 64 K if noise hides the first signs; 110 are allowed. **`supply` from this test may be run anyway, but the test is repeated first at every arming; without a healthy verdict the switch stays open** [K]. **Left:** a pack's contact that opens for about 1.7 to 2.2 ms, at four permissions in a row, beginning with the permission or up to 0.5 ms before it, still ends as `short`, which tries again by itself. Packs are taken as no stiffer than 40 mΩ with their lead [A] |
| **Rail current while `current` is run anyway** (new) | Mean over 20 ms: above 12 A in a movement, above 2 A with "run" off | Ends the movement and makes the pump arm anew, so the fall is timed. Shorted: `short`, no more run anyway. **Healthy fall: the reading is what is broken. The pump goes on, and this forced test comes at most once in 10 minutes** [K] |
| **Voltage at the 2200 µF while `current` is run anyway** (new; for a soft short that begins then) | Compared with itself over time, so the divider's 1 % doesn't count. **Reading:** mean over the last 20 ms before a movement begins, or every 0.25 s at rest; at least 40 ms after a movement; the median of the last 32. So it works between doses too. **Reference:** follows the median, down by 1 mV/s at most, up by 10 mV/s at most. **Alarm:** the median is below the reference by more than 1.2 times the sag of the pump's own doses, and by 50 mV at least | The pump arms anew and times the fall. The first step of that takes the permission away, which already ends the heat. Shorted: `short`. Healthy: new reference, and no new alarm for 60 s. **The dark says `test`, as in the row above and the row below.** A dose that was turning is `unknown`, waiting ones are `cancelled`. **It isn't a missing dose:** no `miss`, no growing interval, no step towards `encoder` [K]. **A sudden short of 1 to 3 Ω is found within 5.3 s, counted from the end of a movement, if only single doses follow:** within a run, PRIME or PURGE there is no reading, because the motor doesn't rest. **The check needs about 4 s of rest in all, and doesn't find it in three cases: the short takes one of two packs with it, a pack was changed just before, or a contact is loose (below); a movement that starts sooner lets the heating go on,** up to 35 s in the cases simulated and 72 s by calculation (tables below). **No false alarm in 1200 simulated hours for each kind of pack** [S: `hardware/fast/sim/power.py`, `sag`]. **A pack that goes or comes** starts the check afresh and asks for the test (below). **Assumed [A], to be measured on the first pump:** 15 mV rms of noise in one 20 ms mean; a drift of ±50 mV in an hour; a pack that recovers from a load by a third of its resistance in 1 s and by two thirds in 60 s; 25 W from the rail in a dose. With 35 W the 3 Ω at a weak pack took 22 s, and at two stiff packs of 10.5 V they weren't found; with 45 W neither were. **It doesn't find:** a short that takes less than about 1.2 times a dose's power; one that grows by less than 1 mV/s at the 2200 µF; one during a run, PRIME or PURGE, until it ends. The first two wait for the next arming |
| **Same, no arming for 10 minutes, or a pack went or came since the last test** (new) | The first pause of 10 s without a request; **after 60 s of waiting the next 90 ms with nothing turning, nothing waiting and no new request** (below) | The pump arms anew by itself, about 5 s dark, `test`: the fall is timed again [K] |
| **Can the permission still stop the motor?** Only after a rail that didn't fall | "Run" on for 10 ms with the permission off, no step (exception in property 24) | **No current:** only the switch is shorted or the bleeder open. Reading, `current`; it may be run anyway. **Current: the permission doesn't stop the motor. Guard, `short`** |
| 9 V, the chips' 5 V, the FPGA's 3.3 V | 8.0-10, 4.7-5.3, 3.1-3.5 V, for 1 ms. **The 5 V window needs 0.1 % resistors** at the regulator and in the reading, and the converter corrected with the chip's own reference value: a good 5 V lies between 4.80 and 5.13 V [C] | Movement ends. Reading: try again, `supply` |
| **The fiber ports' 5 V** (new; 3.1) | Read every 0.1 ms. **In between, 0.3 to 4.6 V** (4.45 without calibration): counted up, otherwise down, 18. Or light on the request line that begins within 50 ms after the reading is good again, for 1 ms. **Judged at most 0.1 ms late** (3.1). **Far too high, 6 to 20 V:** three readings in a row; a healthy one reads 5.5 V at most, and 16.8 V read 15.9 to 17.7 [C]. Above 20 V the reading can't be true: an open divider reads about 70 | **In between: not `ready` at once, in the converter's interrupt.** `supply`, try again about 5 s after it reads good or about 0 V for 1 s, without growing intervals; may be run anyway. **6 to 20 V: light and status dark within 100 ms, and not ready, as long as it reads so** [K]. Not to be run anyway. *Why:* the 43 Ω of a transmitter would take 5.4 W and is made for 1 W; and with 16.8 V there the receivers are destroyed anyway, so a pump that goes dark loses nothing. PRIME doesn't turn while the pump isn't ready for one of these (4.2, rule 5). **Below 0.3 V, or above 20 V: only the warning.** All of them set `ports`, kept in the FRAM |
| **The FPGA doesn't hear requests** (new) | Three clear pulses in a row at the microcontroller's own pin, and the FPGA's count of requests hasn't moved at all ("Requests that nobody answers" below) | **Warn `input`** [K]. Never a stop or a lock |
| **The motor rail doesn't come up at arming** (new) | 50 ms after the motor permission: more than 3 V below the 2200 µF, three readings in a row, 5 ms apart. Healthy it is there after 3 to 4 ms, after 4 to 7 ms with one capacitor at the switch shorted [S]; the dividers together may be wrong by about 0.5 V [C] | No `ready`, so no `ALIGN`. Reading: try again, `supply`; may be run anyway. **Otherwise it would show as `phase` and `encoder`** and point to the fuse and the plug |
| Heat bracket, **reading believable** (below) | 75 °C; back at 65 °C | `hot`: pause, ends by itself. **`hot` also takes the motor permission away** |
| Temperature that isn't believable, or an open or shorted sensor; an amplifier off zero at rest | below | **Warn `sensor`** [K] |
| PRIME or PURGE still pressed 30 s after its movement or after a start | - | Warn `button`; ignored until released for 1 s (4.2) |
| PRIME and PURGE together | a press for more than two fills in 10 minutes, four in an hour or six in 4 hours [O] | Warn `fill`; both wait for CLEAR, rewards go on (4.2) |
| The FPGA didn't notice the missing frames at the start | 0.6 s (4.3) | Warn `watch` |
| Pack under load | 12.0 V | Warn `battery`. If the voltage breaks down, doses miss or the supply cuts out, and 5.2 applies |
| **A power switch that is half on** (new) | Under load, from readings that exist already: more than 1 V between the higher pack and the 2200 µF, or between these and the motor rail, as the mean over 30 ms of a movement; the shortest lasts about 40 ms. Healthy below 0.1 V at 6 A [S]; the dividers together may be wrong by about 0.5 V [C] | **Warn `switch`** [K], until a movement reads right. The transistor heats: 8 W at 3 A, 17 to 18 W at 6 A. **"Run anyway" for another check stays allowed meanwhile** [O: "Yes, with the warning (Recommended)"] (14) |
| Bottle, if a float is fitted | - | Warn `float` |
| Drift at rest | 2 steps | Report only |

**How long a soft short heats when it begins while the motor turns,** with `current` run anyway [S: `hardware/fast/sim/power.py`, `runs`; 1, 2 and 3 Ω, five kinds of pack; noise, recovery and the power of a run assumed: 0.8 to 1.3 times that of the usual dose]

| The short begins in | Found after, at the latest | Heat in the short until then, at most (1 Ω, 264 W) |
|---|---|---|
| Rewards of 1.5 s, one every 5 s | 6.8 s | 1.7 kJ |
| Rewards of 1.5 s, 0.3 s apart, up to the minute limit | 16 s | 3.8 kJ |
| Rewards of 4 s, one every 15 s | 8.0 s | 2.0 kJ |
| Rewards of 4 s, 0.3 s apart, up to the minute limit | 19 s | 5.0 kJ |
| 265 doses in a row, the queue always full, or 255 paced; then one every 8 s | 22 s | 5.8 kJ |
| PRIME or PURGE of 16 s | 20 s | 5.2 kJ |
| PRIME, 3.5 s dark, PURGE | 35 s | **9.3 kJ** |

**By calculation it can be longer** [C, independent review; without noise]. A reading needs 60 ms of rest, and in a row of doses 0.10 to 0.147 s apart there is none. The cases above are the longest simulated, not a limit.

| The short begins with | Found after |
|---|---|
| 153 doses, 70.8 or 140 ms apart | 15 or 25 s |
| 274 doses, 70.8 or 140 ms apart | 24 or **42 s** |
| 274 doses at 70.8 ms, PRIME of 15 s, 3.5 s dark, PURGE of 15 s | **54 s** |
| The same at 140 ms | **72 s, 19 kJ at 264 W** |

- The pack's fuse isn't counted; it may open earlier. No false alarm in 200 simulated hours for each row.
- **A prepared option, not part of the rule:** read each dose of a run too. In the simulation the alarm then comes within 5 s, with at most 1.0 kJ; one exception, 3 Ω at 10.5 V in a row of 255 doses and more, took up to 45 s and 1.6 kJ. It rests on two things nobody has measured: the noise while the motor turns, and the power of long runs and of PRIME against one dose. A false alarm would cut a reward. **Decided after that measurement on the first pump** (plan, task M1).

**A pack that goes or comes while `current` is run anyway** (new) [K]
- **When a pack's own reading falls below 7 V or comes back above it,** the 32 readings, the reference and the usual sag in a dose start afresh. By the voltage at the 2200 µF alone, a step down to the other pack can't be told from a short. The pack's reading tells it within 70 ms, and with the fresh start taking a pack off, 0.05 to 1 V higher than the other, gave no false alarm [S: `packoff`].
- **It also forces the test,** as 10 minutes without an arming do, **but at most one in 10 minutes because of packs.** A further change waits until these are over; changes before or during the test ask for no second one. *Why:* for about 8 s of rest the check is blind then, and a short that is there already becomes part of the reference, for instance one that opened that pack's fuse itself.
- **When a test that is due begins** [K], after a change of pack or after 10 minutes:
  - In the first pause of 10 s without a request.
  - **After 60 s of waiting, in the next 90 ms with nothing turning, nothing waiting and no new request.** An empty queue alone isn't enough: at 70.8 ms from pulse to pulse it is empty for a few ms again and again within a reward. With 90 ms no reward paced that way was cut [S].
  - **Such 90 ms always come:** at 275 doses a minute the motor stands still for at least 36 s of any 60, in at most 275 pieces, so one of them has 130 ms or more; at the bound of 330 doses 98 ms [C]. So the 90 ms mustn't be made longer.
  - **The longest wait is about 120 s** [C]: up to 105 s with a row of 270 doses 0.17 s apart, then single ones [S, independent review], and a PRIME of 15 s. Doses 0.12 to 0.17 s apart leave no gap of 90 ms either; at 70.8 ms it is 59 s.
  - **What it can cut:** a reward whose pulses are more than about 0.17 s apart. The pump can't tell those from single doses.
- **What it finds** [S: `hardware/fast/sim/power.py`, `packon`, `packlost`; the same assumptions]:

| Case | Result |
|---|---|
| Healthy pump, a pack put on, up to 1 V higher, or lower | No false alarm; one test, also when it bounces for 90 ms |
| A short of 3 Ω 20 s after a pack was put on | Found after 8 s at the latest |
| **A short takes one of two packs with it,** by its fuse or its protection; the other pack goes on feeding it; pauses of 10 s come | Found after 26 s at the latest; up to 6.7 kJ |
| The same, requests never pause for 10 s | Found 78 s after the pack went at the latest; up to 21 kJ |
| A short that the check doesn't see, requests never pause for 10 s (`regular`) | Found by the regular test after 675 s at the latest; by calculation after 720 s. **If it takes 264 W, that is about 190 kJ** [C] |
| Healthy, requests never pause for 10 s (`regular`) | Dark for 25 to 27 s an hour, 5 s about every 11 minutes. A sender that doesn't watch the light loses 6 to 115 of about 16,000 requests an hour |
| A healthy contact that comes and goes every 2 to 20 s | Dark for 0.8 % of the time; without the limit of 10 minutes 25 to 75 % |
| A short of 3 Ω while the contact does that every 2 or 7 s | Only by the next test: after up to 10 minutes and the wait above, about 50 kJ |

- **What the check doesn't find, then:** a short that begins within about 8 s of rest after a change of pack or after a test, or while a contact keeps coming and going. **The regular test finds it:** after up to 10 minutes and the wait above, so within about 12 minutes. The remaining pack's fuse isn't counted; at 1 Ω it carries about 15 A and may open.

**The motor rail without a permission is no fault by itself, whatever it reads.** When the only pack comes back after about 0.1 s, it jumps to 4.3 V, to 7.5 V in the worst corner and to 10.6 V if a capacitor at the switch has failed as well [S]. The pass gates are off, so nothing turns. The firmware neither locks nor warns for it.

If the microcontroller itself stops, its hardware watchdog restarts it; both permissions are away within 0.1 s.

**Requests that nobody answers** (new, from the eleventh review) [K]
- **What for:** one open resistor or one bad joint at the FPGA's request input. The pump looks ready, swallows every request and says nothing.
- **How:** every frame tells how many requests the FPGA has seen: `given` + `refused` + `cancelled` + `unknown` + `queued` (4.4, property 16). A request that it rightly refuses, because it isn't ready, the minute is full or the queue is, counts in `refused`. **So the sum moves with every request it hears, and stands still only if it hears none.** Nothing else is needed to tell the two apart.
- **A clear pulse:** the line is seen high at five passes in a row, so for 4 ms at least, and low at five passes before and after it; the counter in hardware has counted exactly one edge. The FPGA counts from 3.1 ms. A sender's pulses are 5.9 ms long and more. A slow pass only makes a pulse not count here.
- **Judged** 50 ms after the third pulse, on a new frame; a frame is at most 20 ms old. Any movement of the sum begins the count afresh.
- **Not counted:** pulses while the FPGA restarts, its heartbeat or its frames are missing, its 3.3 V is out of the window, or the ports' 5 V doesn't read good or hasn't for 1 s.
- **The warning stands** until the sum moves with a request. The pump stays ready and goes on: it can't do more, and if only the microcontroller's own pin sees false pulses, rewards aren't disturbed.
- **Not found:** an input that hears some requests and misses others. The reader sees that in the totals.

**The check of the "run" lines** [S: `hardware/fast/sim/run_watch.py`; commanded steps only, in a timer interrupt every 1 ms]
- It never stops a healthy pump: 395 patterns of requests, 56 to 416 ms apart and at random. Nor a stiff one whose doses are confirmed up to 30 ms after their last step, while the encoder works. If such doses added up, 20 ms each would stop it after 8 single doses, and nobody could run it anyway.
- **If the FPGA steps with nothing asked,** steadily or in short bursts, it ends within 1 ms and the coasting, about 0.02 mL. Before the rule for coming on, bursts of 50 ms and less went on without end, at 26 to 44 mL a minute. If "run" stays on after a dose, it ends after at most 0.07 mL. If a dose doesn't end, after about 0.1 mL too much. **Each once, then locked.** These figures are for the time limits alone; the step count (below) ends most of it sooner.
- **Rail against phases** (new, after the review of sheet 3) [K]. The two sense resistors of a phase are in series, and limiter and amplifier read them together. **With one bridged, for example by solder, twice the current flows and a normal one is read:** up to 7.4 A flow in `ALIGN` and 3.7 A are read [S]. The 6.0 A cut then acts only at about 12 A, and that phase of the motor gets two to four times its heat. Only the rail current shows it.
  - **The limit** [S: `hardware/fast/sim/sense_short.py`; errors from the makers' sheets, C]:

    | Rail over the sum of the phases | Healthy | Every error at its largest | One resistor bridged | Every error against it |
    |---|---|---|---|---|
    | `ALIGN`, limit +20 % | 0 to +3 % | +13 % | +41 to +54 % | +30 % |
    | Movement, limit +30 % | −8 to +3 % | +15 % | +16 to +50 % | +3 % |

  - **50 % would miss it in `ALIGN`:** both phases are held, and the healthy one counts in the sum too.
  - **In a movement it isn't always seen.** The next `ALIGN` finds it.
  - **When it is judged:** only while "run" is on, and only if the phases together read at least 1 A. Otherwise the sum is about 0, and the rail amplifier's offset alone, 0.1 A and more, would be far above 30 % of it.
  - **What can't trip it:** the filling of the 2200 µF and the ports' supply, since both branch off before the rail resistor. The first 10 ms of `ALIGN` don't count, so the coils have settled. Filling the motor rail's own 470 µF from empty takes 7 mC, 0.35 A over one mean of 20 ms; three in a row are asked for. Braking lowers the rail current.
  - **What counts as given:** in `ALIGN` no dose is open. A dose in which it is seen is cut off and `unknown`, so it counts as given like every other (5.3). It is never more than was asked for: the steps and the shaft are counted as always.
- **`ALIGN` is expected, not read from the FPGA** [K]. The FPGA's state comes only every 10 ms, and the edge is judged after 1 ms: waiting for the frame would give a false `logic` at every start, which nobody can run anyway.
  - At each arming the microcontroller gives the motor permission back after the rail test. From then on, and only until the light comes on, it allows "run" **once, for at most 100 ms.** `ALIGN` must be shorter (F1); the figure may be changed with it.
  - It counts armings, not new permissions `ready`: after PRIME, PURGE or a held request line the FPGA goes through its dark by itself, without a new `ready`.
  - A second "run", a longer one, or one without an arming is `logic`. **An FPGA that turns in this time is stopped at the third step,** by the step count: about 0.02 mL, coasting included, once an arming. If that count has failed too, about 0.12 mL.
- **What these time limits alone can't see without the encoder:** each dose up to about a quarter too far, and **the motor turning on for up to 50 ms after each single dose:** up to 83 % of a dose more, 93 to 105 % with the 5 to 11 steps of coasting, so about twice the size. **The count of the commanded steps finds both** (next). They are left only if that count has failed too. **The 50 ms stay until the time from confirmation to standstill is measured,** about 25 ms by calculation.

**The count of the commanded steps** [K; S: `hardware/fast/sim/step_count.py`, commanded steps only; nothing is measured]
- **How:** `LEG_A1` and `LEG_B1`, one line of each phase, go to a timer of the microcontroller in encoder mode. Each full step changes exactly one of them. Every 1 ms the program adds up how far the count has moved, forward or back. It needs no encoder.
- **It can't move a leg:** 1 kΩ in series of its own for each line, at the FPGA. A shorted or wrongly set pin draws at most 3.3 mA, and the level at the driver stays on its side of 0.8 and 2.4 V. The pins bear 3.3 V while the microcontroller has no supply.
- **Only while "run" is on.** After a movement both legs go high and later come back (3.2). That moves the count without a step. So hardware copies the count at both edges of "run"; the program is up to 1 ms late, and too late for that. The leg test and the 10 ms of property 24 count 0 steps.
  - **How it is copied** [V: RM0444 rev. 6, table 56 in 11.3.2 for the trigger inputs, 11.4.5 and 11.6.4 for the function and the edges]: each "run" pin is also an interrupt line, PC1 line 1 and PC2 line 2. Each line triggers one channel of the DMA request generator, at both edges, and that DMA channel reads the count of TIM3 into the memory.
  - **Not by the capture of TIM15:** that stores TIM15's own count. Its channel 2 can't start a DMA transfer either: the register has no bit for it, although the list of DMA requests names one [V, 25.5.4 and table 55].
  - **The time is enough:** the legs are back 10 µs before "run", and their filter takes about 4 µs; the first step comes 50 µs after "run", and at the end the legs hold for 5 ms. The transfer takes far less than 1 µs, unless other transfers wait [C]: these two channels get the highest priority. **To be shown on the bench** that the lines trigger it without an interrupt of the program.
- **Two sums from one count.** *Amount*, forward and back both counted as more: it finds too much. *Forward steps*, back counted as less: a healthy dose is +50. So a motor that is driven backwards for a dose shows as too few: `watch`, and juice that didn't come isn't hidden behind a right amount.
- **Doses that end early free no steps.** For a cancelled dose its 50 steps are taken off again, for one that was cut off the steps it didn't make. Otherwise they could be turned unseen for up to 10 minutes.
- **While the encoder is run anyway** a dose is exactly 50 steps, so the count is the judge. If the motor turns with nothing asked, or a single dose is too long, it is stopped after 15 to 19 steps in all, coasting included: about 0.025 mL. In a row of doses after at most 29 steps, about 0.04 mL. Once, then locked. A healthy pump was never stopped.
- **A dose that ends without braking** has the right count, but the motor coasts 5 to 11 steps further. So: "run" may fall only when the last step is at least 10 ms old (it stays on for 20 ms). Otherwise 11 steps are added to the sum, and the pump locks [C]. Not after the microcontroller itself took the permission away.
- **While the encoder works** it is the judge, because a dose after drift may rightly make fewer or more than 50 steps; 47 are healthy after 3 steps of drift. The two are only compared, and only for confirmed doses. So a wrong step count alone never stops the pump, **and an encoder that is failing, or a blocked tube, can't take the count out of use** just before "run anyway" needs it.
- **When does the count decide?** From the first dose of a new pump. After `watch` not until 100 doses in a row have fitted: with the encoder in use against the shaft, with the encoder run anyway against 50 forward steps. That state and the number are kept in the FRAM (5.3), so a restart changes neither. If both copies are lost, the count decides again.
- **Count and leg states** [S: 3,000 healthy doses, no false alarm]: every 1 ms the program also reads the two leg levels. They give the place in the ring of four states. **Count minus place must stay the same, modulo 4.** If both phases switch at once, the place moves by 2 and the count doesn't. Two readings that don't fit decide. **Count and levels are read again, 10 µs apart, until two readings in a row are the same, at most five times:** the timer's filter shows a step about 4 µs later than the level does. Without that a healthy pump would be stopped [S]. **If all five differ,** a line chatters; steps are at least 250 µs apart, so they can't cause it. Then this comparison is left out, `watch` stands, and the next pass, 1 ms later, reads afresh. The pump doesn't stop for it [K], and the count goes on deciding: a line that spoils it shows at the next dose. Found after at most 6 steps, at 100 to 1,200 rpm, if the timer counts 0 for it; if it counts 2 now and then, within one dose.
  - **From one movement to the next** the legs must come back as they left (3.2), as long as the encoder is run anyway. If not, the 1 or 2 steps are added to the sum. With the encoder in use a dose after drift may start elsewhere.
- **What is still not seen, with a failed encoder:**
  - a missing turn, or a blocked shaft: the steps are made, no juice comes (5.5);
  - up to 2 steps in 10 minutes, about 0.003 mL;
  - an FPGA that switches both phases at the very same moment, for the first steps: about 0.03 mL, coasting included, if the timer counts nothing for it. No single stuck or shorted line does this; it takes a wrong logic (F1 proves that it can't);
  - **the count itself has failed.** A stuck or broken line reads at most 25 of 50 steps, so the first dose shows it: `watch`. From then on only the time limits are left, with the old figures: doses up to about twice the size. That takes three faults: encoder, count and FPGA.
- With a failed encoder a count that reads too *much* locks the pump (`extra`), although nothing turned too far. Two faults.

**When is a hot reading believed?** All three must hold; otherwise it is `sensor`, a warning, and the pump goes on:
1. The value lies between -10 and 130 °C.
2. It got there by at most 2 K a second, measured over 2 s [K], so that noise doesn't trip it. Real heat makes at most about 0.3 K a second on the bracket [C: 75 W on 270 J/K].
3. "Run" was on for at least 40 s in the last 10 minutes. In less, the bracket warms by at most 11 K.

**And `hot` ends after 10 minutes without a movement at the latest,** as `sensor`: by itself the bracket falls from 75 to 65 °C in about 1.5 minutes, in a box at 60 °C in about 4 [C]. (The review proposed 30 minutes; that much isn't needed.) A sensor judged wrong is believed again when it has read below 65 °C for 10 minutes, or after CLEAR.
- **If the firmware takes a false reading for true:** at most 10 minutes without juice each time.
- **Two gaps, where real heat isn't believed:** after a restart the running time and the last reading are gone; and after one bad contact the sensor stays "wrong" until it has read below 65 °C for 10 minutes, or until CLEAR. At 20 mL a minute and 60 °C inside, the junction then reaches about 112 °C [the reviewer's calculation]. Only a motor that never stops would pass 150 °C there (about 152), and other checks end that.
- **If it takes real heat for false, or the sensor reads too low:** no pause. At 20 mL a minute without end the bracket settles at 61 °C and the pass junction at 97 °C; PRIME again and again 88 and 122 °C; a motor that never stops 103 and 137 °C, against 150 °C allowed [C, with the assumptions of 3.6, 45 °C inside]. So it holds up to about 55 °C inside. The box gets hot to the touch.

**What a slow program might miss** (lessons of the slow design's firmware):
- Requests and turns are counted in hardware timers, not in the loop. "Not ready since you last looked" is the input's own latch, set by the falling edge of `ready`, read before the counters and cleared after them. Currents and supplies are watched by the converter's own limits, which raise an interrupt [V].
- Its request count is the FPGA's **accepted** pulse. A request that fell into a closed moment was refused by the FPGA and is not expected as a dose, so the slow design's false stop can't happen. The raw line only serves to catch invented requests.
- **Filters:** every counter input ignores pulses under about 15 µs, except the legs and "run" (about 4 µs, above). Where the timer has no filter that long, 1 kΩ and 15 nF ahead of the pin do it; no check acts on a single edge: 3 steps, or two sources that agree.
- **Without the FPGA's 3.3 V the buttons read pressed, and the request and the fourth fiber read light,** because their pull-ups hang on it (3.1.1). So the microcontroller doesn't believe these five lines while that 3.3 V is out of its window; it notices this after 1 ms, long before the 50 ms of a stop. **Nor while the FPGA's heartbeat is missing, whatever is run anyway** [K]. If `supply` is run anyway, the heartbeat alone decides, because then the reading is what is wrong. Without the heartbeat both permissions are away (4.3), so nothing is driven: only what was turning runs out, for the 10 ms until the heartbeat is missed and the coasting, about 0.02 mL.
- **When they count again, each must first be seen at rest for 50 ms,** released or dark. Before that it is no press, no request and no message. **`button` and `quiet` come all the same:** a button that never comes to rest is `button` after 30 s, a request line that never does is `quiet`. So a stuck line never keeps the pump dark without a word.
- **An exception for PURGE held at switch-on** (5.2): after a start of the microcontroller a PURGE that is already pressed when the lines count again still counts for this one purpose, timed from then. It starts no movement. Otherwise the restart of the FPGA (4.3) would take away the only way to clear a lock at the box when CLEAR is broken.
- **Another, so that no real stop gets lost: light on the fourth fiber that is still there.** It keeps both permissions away from the first moment: the pump stays dark and doesn't get ready. After 2 s, counted from that moment, it is the lock `stop` as always (4.3.1). It is real light then: the FPGA runs, so its 3.3 V and the pull-up are there. **A stop that begins and ends while the heartbeat is missing sets no lock.** The pump stood still all that time, and the sender sees that `why=stop` is missing and sends it again until it stands (4.3.1).

### 5.2 Lock, or try again
**The rule** [O: "Not useless: alert, keep trying (Recommended)", 2026-12-24]: the pump locks only when the animal may have had too much juice. **This replaces two answers of the same day:** the locks after a second missing dose and after a second dose cut off by the supply.

| | What happens |
|---|---|
| **`limit`, `extra`, `stuck`, `stop`** | **Locked until a person clears it:** CLEAR for 2 s, then let go, or Xcon (4.3.1). Switching off doesn't clear it |
| **A missing dose, or a dose cut off by the supply** | The dose is `unknown`, the queue is emptied, dark, an alert, a new try by itself |
| **A small movement nobody asked for** (`moved`, below one dose) | Dark, an alert, a new try by itself, with the same intervals. Word: `retry` |
| **A failed check** | The same, until the check passes or, if it is only a reading, a person lets it run anyway |
| Limit reached while doses from before a restart are counted | Refuses, dark, `why=history`; ends by itself at most about 65 s after the restart, if the request line is quiet for 1 s (5.3) |
| `hot` | Ends by itself at 65 °C |

**The new tries come at growing intervals** [K]

| Miss, or failed check | Ready again after |
|---|---|
| 1st | about 5 s (3.4 s of dark, 1 s of quiet line, self-test) |
| 2nd, 3rd, 4th | 10, 20, 40 s |
| every further one | 60 s |

- **The first step comes back after 100 confirmed doses in a row,** or when somebody holds CLEAR for 2 s.
- The step is kept in the FRAM, so a power cut doesn't start it afresh. **After a first power cut the pump starts at once, as the owner chose;** only cuts that swallow doses again and again make it wait.
- **Only a dose that had started counts.** A refused request is no miss, and waiting is none either.
- A failed check is tested again at each step without any juice. A missing dose is only found with a request: the pump gets ready, and the next request is the test.
- **The alert stands as long as it goes on:** `warn=miss` (or `cuts`) from the first miss until 100 doses in a row were confirmed; through every light, every restart.
- **A dose cut off by the supply** is noticed from the FRAM: "a dose is open" is written when it is accepted and taken away with its result. If it still stands after a power-on, the dose was cut off: `unknown`, `cuts`. The same dose never counts twice.

**What it costs the animal** [S: `hardware/fast/sim/retry_ladder.py`]
- If every dose misses, up to 64 tries in the first hour, then 60 an hour: **about 4 mL an hour are booked that the animal didn't get** (4.6 mL with the largest likely dose). The owner was told "up to about 4 mL".
- If only some doses miss, the steps limit it the same way, or it stays below about 2 % of what was given. **That can be more in mL:** with one miss in 200, 9.9 mL an hour, about 0.5 % of the record.
- **Because an unknown dose counts as given, also toward the daily minimum, an animal can look as if it had drunk when it had little.** So the alert never goes quiet, and `given` and `unknown` stay apart on the line.
- Without the growing intervals a loose battery contact could swallow about 14 doses a minute.

**At the kiosk two programs try again:** the pump, and wl-xcon's program. **Decided by the owner on 2026-12-25 in wl-xcon's dialog, as wl-xcon reports, for the kiosk only:** after any short reward an alert, then 60 s and until the pump is ready, then it goes on by itself. After three short rewards in a row, across all animals, no juice until a named person presses "Pump checked". Rewards given by hand count toward the three; one fully confirmed reward sets them back to 0. An alert only, when 5 of the last 20 rewards couldn't be confirmed. **Not decided for the chair rig.**
- **Both waits begin at the miss and run side by side.** The kiosk's program asks again when its own wait is over *and* the pump is ready *and* its board is. Then the time from try to try is the longer of the two waits, not their sum.
- What the pump refuses while it waits is no miss, for the pump nor for the kiosk.
- That stop after three short rewards belongs to the kiosk's program. The pump has none, and the chair rig gets none from it.

**A reward line that sticks again and again: `stuck`** [O: "Yes, lock after the third (Recommended)", 2026-12-24; the rules are mine, K]
- **What it is for:** a reward line that sticks again and again: a fault at the kiosk, a loose plug, a task program that dies in the middle of a pulse. Each time one dose can come, far below the minute limit. **It was first asked for** because of a double fault in an earlier design of the sync box, never built: one dose about every 5 s with nobody pressing (section 11, point 10). The sync box's own stop ends that too, after 3 doses at most; it is in its board's design and reviewed there, as wl-sync reports, but no board exists. The lock stays for the other causes, and for what that stop can't end: a third failure, or its output gate failing on.
- **A time counts, once,** when the FPGA reports that it went dark because of a high line, **or** when the microcontroller itself has seen the line high for 1 s: whichever comes first. Each chip has its own clock; with only one of the two the lock could miss its own fault, if the line falls together with the light.
- **The next one can count once the line has been low for 1 s, or the pump is ready again,** whichever comes first. So one long hold counts once, also with short breaks in it.
- **At the third within 10 minutes the pump locks,** 1 s after the third dose began.
- Not in the FRAM. **After a restart or an unlock the count starts afresh:** while the fault is there, about 3 more doses, then the lock again.
- **Simulated** (`hardware/fast/sim/stuck_line.py`): 11 doses a minute without the lock; with it 3 doses, about 0.2 mL, locked 12 s after the first. It holds with a line that falls with the light or up to 2.96 s later, and with a microcontroller's second that is wrong by up to 40 %. The earlier rule missed the line that falls with the light as soon as the clocks differ by 2 %.
- **Confirmed by wl-sync's simulation of that earlier design, never built, and independently reviewed there, as it reports** (960 runs with our rule): in all 8 pairs the line falls 1.94 to 2.96 s after our light goes out, is high for 2.94 to 3.96 s without a break, then low for at least about 1.2 s (lowest seen 1.22); the pump locks at the third long high, about 10 to 15 s after the line's first rise (10.3 to 14.8 s, 624 simulated runs), and no dose follows the lock. That is about 3 doses (the first is not counted separately in 456 of the runs). **The 0.2 s or so to spare on the low side no longer matter:** the next dose needs a pump that is ready again, and that alone lets the next time count.
- **What it doesn't see:** a line that is high for just under 1 s each time, with about 60 doses a minute. That meets no fault we know; the minute limit isn't reached either (about 4 mL a minute).
- If the line falls together with the light and a dose misses in the same moment, that time isn't counted: 4 doses instead of 3.

| Can this reach three by accident? | |
|---|---|
| Kiosk, chair rig, staff button at the sync box, all healthy | No. Their pulses last 3 to 13.3 ms |
| Staff button at the sync box, with one fault there | **Yes, at the third press within 10 minutes:** the line then stays high for about 3 to 4 s after a press [wl-sync's simulation]. The lock is right |
| Reward fiber unplugged, steady room light | No: it counts once, the pump stays dark. One dose may come |
| Same, lamps that flicker at 100 Hz | No: never 1 s high, or high without a break. **But each flicker can be a dose,** until the minute limit locks. That is why the port wears a cap |
| **Room light switched, or a hand or a door in front of an open fiber,** 1 s or longer each time | **Yes, at the third.** Somebody is there then, and the cap prevents it |
| **A bad plug that comes and goes; a computer that restarts again and again with its output high** | **Yes.** The lock is right |
| Staff who test the `quiet` rule | Yes, at the third try |

**The CLEAR button**

| State | CLEAR held for 2 to 10 s and let go |
|---|---|
| Locked | Clears the lock |
| Waiting after a miss or a failed check | Tries again at once, from the first step |
| Failed reading (`fail` isn't 0) and no lock, **three times in a row; each press begins within 2 s of the last release** | **Run anyway for 12 hours** (5.5). One tone after the first, two after the second, a long one after the third |
| Running anyway | Ends it |
| `warn=fill` stands (a press asked for too much) | PRIME and PURGE work again. **The first CLEAR does only this,** and clears a lock if there is one; ending "run anyway", or starting it, needs further presses. **So staff press PRIME or PURGE first, wait for `fill`, then hold CLEAR:** without `fill`, CLEAR ends "run anyway" |

- **It counts only like this,** afresh after each start (the one exception is CLEAR held at switch-on for the standard limits, 5.6; that clears no lock): 9 V, 5 V and 3.3 V are inside their windows (not asked for if `supply` is what failed); the button is seen **released**; then it is pressed for 2 to 10 s without a break, **and let go** (steadily for 20 ms). **It counts at the release.** After more than 10 s: nothing.
- **It doesn't count if PRIME, PURGE or the latching PURGE *changes* during it,** or up to 0.1 s before and after. Otherwise a short between two button wires would let PRIME clear a lock. A button that simply stays pressed doesn't matter: it blocks nothing.
- **Why 2 s between the three presses:** the pump needs about 5 s to show whether one CLEAR has worked. Somebody who waits for that and presses again never starts "run anyway" [S: `hardware/fast/sim/buttons.py`; with the earlier 10 s they did]. With a lock standing, the first press clears only the lock, and three more are needed.
- **CLEAR never switches off a stop that is still being sent.** While the light is on, the lock `stop` comes back after 2 s, however often CLEAR is pressed.
- So a stuck button clears nothing. **If the button or its wire is broken:** Xcon; or hold PURGE while switching on, for 5 to 10 s, then let go. That counts as one CLEAR and turns nothing.
- **CLEAR doesn't empty the count of the minute.** After `limit`, the next request may lock the pump again until the oldest doses are 60 s old. So wait a minute, and look for the cause.

### 5.3 What is remembered
- Kept in the **FRAM**, written over the bus without erasing, so no write blocks the checks. **Never in flash:** a page takes 22-40 ms, a third of a dose. New firmware is only loaded with the box open.
- Kept: the lock and its cause, the totals, the number of doses in the last minute, configuration number, restart counts, "a dose is open", the step and the alert of 5.2, the time left of "run anyway" (5.5), the limits (5.6), whether `ports` stands (5.4), the calibration of the ports' 5 V (3.1), the turns of PRIME and PURGE in the last 4 hours and whether they wait for CLEAR (4.2; only time with power counts), whether the step count decides, and how many doses have fitted since `watch` (5.1). Two copies with sequence number and checksum, written in turn after each dose and *before* a permission returns.
- **Every record is read back from the chip after writing.** If it doesn't match, or isn't written and read within 20 ms: `memory`, try again. This also holds for `boot` at the start.
  - **Why:** if writing hangs and a restart cures it, both copies are valid but old. Without the read-back up to 548 doses came in 60 s, twice the limit, in the reviewer's model [S].
  - **20 ms fits:** the next dose starts at the earliest 60 ms after this one, so at most one dose turns that isn't in the memory, and the margin of 2 below covers it. Writing and reading a record takes well under 1 ms on the bus [C]; the design value for both is 10 ms.
- **`conf` starts at a random 32-bit number** from the microcontroller's own true random-number generator (STM32G081) [V], drawn when the memory holds no valid copy. After that it only goes up by one. If the generator reports a fault, the number is made from the chip's own 96-bit number, the restart count and the time since the start.
- **Both copies empty or unreadable, but the chip can be written:** the pump starts afresh by itself: new `conf`, totals at 0, the standard limits (275, 137, 216), the minute counted as used up for 60 s, `warn=lost` until somebody holds CLEAR. A lock from before is forgotten then. A new board begins like this. A reader sees `conf` jump and starts a new chain.
- **The chip can't be written:** `memory`. The pump tries again; a person can let it run anyway. Then, until it is repaired:
  - each start begins with 60 s without juice, because nobody knows what the last minute held;
  - a lock, the step of 5.2 and "run anyway" itself are forgotten when the power goes.
- **Every increase of `conf` or `boot`** is written to both copies and read back before the first line. A torn write can't repeat a number.
- **Joining the totals when only one chip restarts:** the memory holds, in one record, the totals sent, the FPGA's own counts and `up` at that moment, and whether this start of the FPGA is already "taken in".
  - Normal: the line shows *stored total + (FPGA count now - FPGA count stored)*.
  - **The FPGA's bit "just started" is on and not yet taken in, or `up` is lower than stored:** the FPGA has started afresh. Its counts are added whole, `fboot` goes up by one, "taken in" is stored and read back. Only then may the permission `ready` be given, and that clears the bit.
  - So nothing is lost or added twice, also when only refusals were counted. After a restart the box is dark and disarmed, so no dose runs meanwhile.
  - Left over: both chips restart again between storing and the first `ready`. Then a few **refusals** may be missing, never a dose.
- **After a restart: no wait, and the minute limit still holds** [O: "No, start again at once"; the way is mine, K]. The dark of at least 3.4 s, the quiet line and the self-test stay, so the pump is ready about 5 s after the power returns.
  - **The rule:** the doses of the last minute count as if they had been given at the restart. The rest of the limit is free at once. After 60 s that block is gone.
  - **The number:** the microcontroller writes the count to the FRAM each time a dose is accepted and each time the count falls. After a restart it adds 2: one dose that was turning and not yet written, and one if the newest copy is torn. It counts two sources, its own and the FPGA's, and stores the larger. **The number handed over is stored and read back before `ready`.**
  - **The FPGA starts with the minute used up.** Only a frame with a good checksum frees the rest. It shows the number in its report, and the microcontroller gives `ready` only if that is the same number or a larger one.
  - **What a wrong number can do:** missing or damaged: nothing is free for 60 s (`history`). Too high: tighter. **Too low needs a second fault,** now that every record is read back, and even 0 can't give more than one full limit too much per restart. **One exception: wrong arithmetic in the firmware.** Nothing in the pump finds that; only the tests do (plan, task M1; section 12).

  | What restarts | What happens |
  |---|---|
  | Both chips (power cut) | As above |
  | The FPGA alone | The lost heartbeat takes the permissions away (`logic`). The microcontroller has the number, and the pump gets ready again by itself |
  | The microcontroller alone | It restarts the FPGA as well (4.3), after taking over its totals and its count of the minute. From there as above. **If that restart fails,** the FPGA has run on: it takes the larger of its own count and the number, dated now. So both chips count alike, and no false lock follows |
  | Both memory copies unreadable | The minute counts as used up for 60 s from the FPGA's start |
  | Cut after cut | The limit holds. With less than 60 s between cuts the block never ends and grows by at least 2 each time, so in the end the pump gives nothing until it has had 60 s without a cut |

  - **If the limit was nearly used up,** the pump gives what is left. Then it refuses, goes dark with `why=history`, and is ready again by itself **at most about 65 s after the restart, if the request line is quiet for 1 s. No lock** [K]: the block is dated later than its doses really were, so this isn't proof of too much juice.
    - **A sender that never pauses for 1 s** keeps the pump dark with `why=quiet` for as long as it asks: no juice, no lock. That is safe against too much, but the animal gets nothing. So wl-xcon is asked for an alert (interface, 8.5).
    - A sender that pauses and then runs away meets the ordinary limit, and its lock.
  - **Simulated** (`hardware/fast/sim/minute_after_restart.py`): 1,500 random series of up to 12 cuts and restarts, with a sender that always wants more: never more than 275 (306) doses in any 60 s. Without the 2 doses of margin it was 281, so the check finds a wrong rule. **With every count starting afresh it was about 815, almost three times the limit;** that is why the plain way wasn't taken. With writing that hangs unseen it was 537; with the read-back it never passed the limit. The reviewer's own model of both chips gave the same.

### 5.4 Status line
Fiber to the USB adapter and to wl-sync's box. 115200 baud, 8N1, ASCII, checksum as agreed at 02098ba.

`XREWARD seq= armed= why= warn= vbat= packs= revs= ovf= gen= fw= cfg= conf= dose= given= refused= cancelled= unknown= queued= limit= set= new= staff= boot= fboot= up= lock= fail= force= rx= *HH`

Example (306 bytes with its line end; `HH` stands for the checksum):
```
XREWARD seq=1043 armed=1 why=none warn=none vbat=15.21 packs=15.21,15.34 revs=12873 ovf=0 gen=3 fw=2.0.0+abc1234 cfg=q250,float conf=57 dose=65nom given=20411 refused=3 cancelled=1 unknown=0 queued=0 limit=260 set=275,137,216 new=0 staff=9120 boot=41 fboot=44 up=86213040 lock=0 fail=0 force=0 rx=3,0 *HH
```
**The line begins with `XREWARD`** [O]. The slow pump's begins with `JUICER` and stays so. A reader of both tells them apart by the first word.

**Against 02098ba.** The order of the old fields is kept; `warn` follows `why`, the other new ones follow `cfg`.

| Field | |
|---|---|
| `seq` | Unchanged |
| `armed` | 1 in `READY`, `RUN` and `REST`, otherwise 0. **It stays 1 through a whole run, rests included**, also when the queue is full |
| `why` | Every reason since the line before. **The words changed: full list below** |
| **`warn`** | New: what is wrong while the pump goes on, and what is run anyway. `none` if nothing |
| `ovf` | Requests dropped because 15 were waiting. Now an exact count, kept through a restart; it is part of `refused`. **Gone:** `,stuck` (it was a hardware latch) |
| `cfg` | First item changed from `<N>rev` to the **preset's name**, because a dose is now a quarter turn: `q250` (250 rpm, doses run on), `q250s50` (with the 50 ms stop), `q200`. Then `float` or `nofloat`; the air sensor's item is gone |
| `vbat`, `packs` | Two digits before the point (14.4 V packs) |
| `revs` | Unchanged; `,unsaved` gone (no flash) |
| `gen`, `fw` | `gen` **3** (2 is already planned for the present box); `fw` also carries the FPGA's build |
| **`conf`** | New: configuration number. One higher after **any** change of limits, setting, firmware or FPGA build, and after any restart of either chip. Never used twice |
| **`dose`** | New: the preset's **nominal** µL per dose, always with `nom` |
| `given` … `unknown` | New: 32 bit, only rising |
| **`queued`** | New: doses accepted and not finished, **the running one included**: 0 to 16. Read at the same instant as the four totals, so every dose is in exactly one of the five |
| `limit` | New: doses left in this minute |
| **`set`** | New: the limits in force: doses a minute, doses per reward, quarter turns per press. **Fixed upper bounds: 330, 165, 260** (never on the line) |
| **`new`** | New: 0, or a new setting that waits for its confirmation: the three values and a number (5.6) |
| `staff` | New: µL by PRIME and PURGE, nominal. **Only here, in none of the four totals** |
| `boot`, `fboot` | New: restarts of the two chips |
| **`up`** | New: the FPGA's running time in ms at the snapshot (4.3). Shows how old the totals are |
| **`lock`** | New: the number of the lock, 0 = not locked |
| **`fail`** | New: the number of the failed check that a person may run anyway, 0 = none. The words stand in `why`, or in `warn` while the pump runs anyway (5.5) |
| **`force`** | New: minutes left of "run anyway" and where it was chosen: `b` at the box, `x` from Xcon. 0 = not running anyway |
| **`rx`** | New: good and bad messages on the fourth fiber (4.3.1) |

**All `why` words** (the pump isn't ready), in this order

| Word | Old or new | Meaning now | What ends it |
|---|---|---|---|
| `limit` | New | Volume limit of the minute reached | **Locked. A person: CLEAR for 2 s, or Xcon** |
| `extra` | New | The pump turned one dose or more without a request, or more than requested; or, without an encoder, it may have | **Locked, the same** |
| `stop` | New | A stop from Xcon held for 2 s (4.3.1) | **Locked, the same** |
| `stuck` | New | The reward line stayed high for 1 s or longer, for the third time in 10 minutes (5.2) | **Locked: find the cause first** |
| **`short`** | New | Current flows although the motor should be off, or the permission can't stop it, or the motor's supply is shorted | Tries again by itself. **Can't be run anyway:** repair |
| **`logic`** | New | The dose logic stopped, never gets ready, runs far off its speed, or leaves the motor on without a reason; or the number line is broken | The same |
| `current` | New | Too much motor current was read, **or more current flows than the two phases show,** or the motor rail falls too fast or too slowly | Tries again by itself; **or run anyway** |
| `clock` | New | The dose logic runs 1 to 2 % off its speed, or reports late; or the second chip's own clock has stopped | The same |
| `encoder` | New | The encoder shows no movement; or two doses in a row are missing. Or the shaft is blocked, **or the phase drive has a fault** | The same |
| `memory` | New | The memory can't be written | The same |
| `supply` | New | 9 V, the chips' 5 V or 3.3 V isn't in order, **or the motor rail doesn't come up,** or the ports' 5 V reads in between, 0.3 to 4.6 V (3.1; `ports` stands with it). If it reads about 0 V: `ports` alone, a warning | The same |
| `retry` | New | Waiting after a missing dose, one cut off by the supply, or a small movement; `warn` says which | By itself, after 5 to 60 s |
| **`gate`** | Old, **meaning narrowed** | **Only** PRIME or PURGE is being held | By itself, after release; at the latest 30 s after its movement (`button`) |
| `hot` | New | Heat bracket too hot | By itself, when cool; at the latest after 10 minutes without a movement |
| `history` | New | After a restart, the minute is used up by doses from before it | By itself, at most about 65 s after the restart, if the request line is quiet for 1 s |
| `quiet` | New | The request line isn't low, or never stays low for 1 s | By itself, 1 s after it goes low |
| `wait` | New | The normal dark time and self-test before arming | By itself, about 5 s |
| `test` | New | The same dark, because the pump tests its supply while `current` is run anyway (5.1). **No fault** | By itself, about 5 s |
| `air`, `preset`, `stall`, `announcing` | Old or planned, **gone** | - | - |

**All `warn` words** (the pump goes on)

| Word | Meaning | What to do |
|---|---|---|
| `miss` | A dose was missing. Stands until 100 doses in a row were confirmed | **Look at the pump and the animal** |
| `cuts` | The supply cut off a dose. Stands as long as `miss` does | Check plugs and packs |
| `moved` | The shaft moved without a request, less than one dose | Watch it. For 10 minutes |
| `count` | Fewer turns than booked, or shaft and light disagree | Look at the pump. Until CLEAR |
| `phase` | A phase current or the rail current reads out of its range at the start. **It says nothing about a dose:** neither "possibly one dose more" nor a wrong dose size | Look at the pump soon: phase fuse and its holder, motor plug. Until it reads right |
| `sensor` | The temperature sensor or a current amplifier reads something that can't be true. **It no longer stops the pump** | Repair it soon |
| `button` | PRIME or PURGE has stayed pressed and is ignored | Press it out, or repair it |
| `fill` | PRIME or PURGE was pressed for more than two fills within 10 minutes, four within an hour or six within 4 hours. Both wait for CLEAR; **rewards go on** | More tube to fill: CLEAR. **Nobody pressed? Switch the pump off: a wire is broken** |
| `watch` | At the start, the dose logic didn't notice missing reports; or the second chip's own count of the motor steps doesn't fit, or can't be read; or the restart of the dose logic at the start had no effect | Repair it soon: one of two guards is gone |
| `battery` | Packs low. **It no longer stops the pump** | Change them |
| **`ports`** | New since 2026-12-25, agreed on paper: the supply of the pump's own fiber ports reads wrong, or did. If it was really gone, the line was silent then. Too low but not gone: with `supply` in `why`. Compare the totals. Stands while the reading is wrong, and after that until 100 doses in a row were confirmed, or until CLEAR | Look at the pump soon. If the line falls silent again, use the slow pump and have it repaired; if everything works, only the reading is wrong |
| **`input`** | New since 2026-12-25, agreed on paper: three requests came, and the dose logic heard none of them. **The pump looks ready and gives no juice.** Stands until a request is heard | **Use the slow pump and have this one repaired** |
| **`switch`** | New since 2026-12-25: a switch between packs and motor is only half on, and heats | Switch the pump off after the session and have it repaired. If the box is hot, at once |
| `float` | Bottle low, or the float's wire broken. **It no longer stops the pump** | Fill it |
| `lost` | The memory was empty, or somebody put the standard limits back at the box | Set the limits again. Until CLEAR |
| `current`, `clock`, `encoder`, `memory`, `supply`, **with `force` not 0** | **This check failed, and the pump runs anyway.** `current` in `warn` never means anything else; the reading at the start is `phase` | Repair it before the time is up |
| `encoder`, with `force=0` | Two doses in a row are missing; the pump is trying again | A person may let it run anyway |
- **One rule for staff: any `lock` number other than 0 needs a person before there is juice.** Any `fail` number other than 0: the pump tries again by itself, or a person may let it run anyway. **`short` and `logic` have no `fail` number** and can't be run anyway; while one of them stands, `fail` is 0.
- **An alert belongs to every `warn` word and to every `why` that lasts for more than about 70 s.**
- A line names every reason since the line before. **The locking words and the failed checks come first and always stand complete in one line,** in `why`, or in `warn` while they are run anyway. At least one warning always fits too. Further words follow only while the line stays within 500 bytes; the rest comes in the next line, within 100 ms for `why`, and by turns for the warnings. **So a warning is over only when no line has named it for 15 s.** No word stands in both. `wait` and `test` stand only alone.
- `armed=0` never comes with `why=none`. `armed=1` always comes with `why=none`; `warn` can say something then.
- At 02098ba the present box reports a jam as `gate`, as it does PRIME, PURGE, the index park and power-on. Here a jam reads `retry` with `warn=miss`, power-on reads `wait`, and there is no index park.
- "CLEAR" is the button at the box: hold for 2 s, then let go (5.2).
**The rest of the line**
- **Why the weighed dose isn't sent:** it belongs to wl-xcon. It would go stale after a tube change without anyone seeing it.
- **Length:** about 300 bytes normally, at most 500 with every counter full and as many words as fit (43 ms); locks, failed checks and one warning alone take at most 498 [C: `hardware/fast/sim/status_length.py`], with `fw` at no more than **28** characters and `rx` up to 9999. **500 is the ceiling agreed with wl-xcon; anything longer needs its word.** Nothing is left over: a new field must take its place from another. That is above the agreed cap of 256: **readers need a buffer of 512.** One line is kept because its figures then belong to the same moment, and because wl-sync wants preset, firmware and configuration number on every line.
- **When:** on a change within 100 ms, **once more 350 ms after the last change** (so that a reward can be settled at once); at least every 250 ms during a run; otherwise every 1.0 s (at most 1.1 s). **Silence of more than 2.5 s is a fault.** If the light is dark too, the pump is off, has no power, or its ports have no 5 V (7.3); in the last case it says so afterwards, `ports`.
- **Before every arming:** the permission `ready` is only given after a complete line with the current `cfg`, `fw` and `conf` has left. The dark lasts at least 3.4 s, so at least two such lines come before the light, and so before the first dose.
- **Settling a reward:** the final rule, agreed with wl-xcon for both rigs on 2026-12-24. Exact text: `docs/fast-interface.md`, section 6. In short:
  - The reader proves a line's age from `up` and its own clock, with three pairs of times. Nothing is booked "not given" on a line that isn't proved new.
  - A break in `conf`, `boot`, `fboot` or `up` starts a new chain; what was open is "unknown".
  - `extra`, `moved`, `count`, `clock`, `logic` or `short`, in `why` or `warn`: "possibly one dose more". It counts toward the upper limits only, never toward the daily minimum. (`current` is out: it is now a reading, no movement.) wl-xcon has agreed.
  - **Chair rig:** without a promised delay from the sync box, more doses than sent may be staff doses: "possibly one dose more", not "a dose nobody sent". wl-xcon asks wl-sync for a maximum delay and a running count.
  - **Kiosk:** no staff doses; a hand reward from the console is a normal order with its own number. After a lost result: Stop, then Hello, otherwise 90 s of waiting. Only one reward is ever open.
  - **PRIME and PURGE are in none of the four totals, only in `staff`** (4.2, property 21), so they never look like extra doses.
- **A `conf` that differs from the last one seen** means: check `cfg`, `set` and the calibration again before the next reward.

### 5.5 Run anyway
[O: "Yes, up to 12 hours (Recommended)", 2026-12-24]. After a failed self-test, sensor or memory a named person can let the pump run for up to 12 hours at a time. It is recorded.

**How:** `RUN` from Xcon, with the number `fail` and the words the line shows (4.3.1); or at the box, CLEAR three times in a row, 2 s each (5.2).
- **The box can't record a name,** only that it happened there: `force=720b`. wl-xcon sees that and can ask for the name afterwards.
- A new number for every failed check and every word added to one, **when "run anyway" begins, and when it ends.** So an old message can neither start it again nor lengthen it.
- It holds only for the checks that were named. **If another one fails, the pump stops, draws a new number, tries again, and shows it.** A yes that was given just before doesn't fit any more [S: `hardware/fast/sim/fourth_fiber.py`]. The new yes names all of them, the older ones too.
- **There is one end time for all named checks,** counted from the newest yes.
- **It passes over readings, never over guards** [K]. The readings are the five words below; everything called a guard in 5.1 goes on.

**What it lets pass**

| Check | How the pump runs then |
|---|---|
| `current` | Without the stop at 6 A, with more current than the phases show, and with a rail that falls in 10 to 60 ms or too slowly. **Never with a shorted motor rail:** the timed fall decides that, not the current reading (5.1). The limiter and the fuse of each phase stay. **With a bridged sense resistor that limiter allows twice the current:** the motor and the bracket get hotter, `hot` still pauses |
| `clock` | With the internal clock if its own has stopped; with a speed that is 1 to 2 % off, or a report up to 0.5 s late |
| `encoder` | 50 steps per dose without looking. The light comes when they are done, and **each dose is booked as `unknown`,** because nobody knows whether it was given. **A missing turn isn't seen: with a blocked shaft the animal gets nothing, and the record, also the daily minimum, fills up for up to 12 hours.** An extra turn ends after about 0.04 mL at most and locks, by the count of the commanded steps (5.1) |
| `memory` | 5.3: 60 s without juice after each start; a lock doesn't survive a power cut |
| `supply` | The chips' supplies (3.1), the motor rail, and the ports' 5 V if it reads in between: it only warns then. If it really sags and a receiver flickers, juice comes up to the minute limit. **All of them together:** whoever lets it run because of a wrong reading of the rail also passes over the check for a 5 V that is too high, and over a weak supply of the ports, for up to 12 hours. Without the motor rail doses only miss. As long as both chips work at all. **One exception:** if `supply` comes from the growing permissions (5.1), they are repeated at every arming, and the supply switch closes only after a healthy verdict. A pack's contact that never rests must be repaired, or the pump used with the other pack. **Kept on purpose, also for 5 V** [K]: a 5 V that is really too high hurts the chips whether anybody runs anyway or not (7.2), and a wrong reading must not be a dead end |

`sensor` is no longer in this table: it only warns.
**What it never lets pass:** the minute limit, one pulse = one dose, the locks `limit`, `extra`, `stuck` and `stop`, the dark of at least 3.4 s, "both chips must agree", a missing heartbeat (`logic`), a motor left on without steps or without a reason (`logic`), current while "run" is off, a shorted motor rail, and a motor that the permission can't stop (all three `short`).

**The 12 hours**
- **It survives a restart. Neither a restart nor a repeated message starts the hours afresh;** only a new yes with the number shown at that moment does. Each accepted `RUN` draws a new number, so the same message never counts twice. The time left is taken off each second and stored **before** that second is used.
- **The pump has no clock while the power is off. So only time with power counts.** Against the clock on the wall it errs to the long side: with the pump switched off in between, the 12 hours can last for days. Against running time it errs to the short side, by at most about 1 s per restart [S: `hardware/fast/sim/run_anyway.py`].
- **So wl-xcon is asked to end it 12 hours after the person's yes,** by its own clock, with `hours=0`. The pump alone can't.
- If the memory itself has failed, it ends with every restart, and a person must choose again.
- **It ends early** only with `RUN ... hours=0` or with CLEAR at the box. While `short` or `logic` stands, only with CLEAR, because `fail` is 0; the pump gives nothing then anyway. **It stands for its hours even if the check passes in between** [K]: otherwise a fault that comes and goes would end it at the first good test and stop the pump at the next bad one.

### 5.6 Limits, changed from Xcon
[O: "Yes, from Xcon (Recommended)", 2026-12-24]: a named person enters a value and confirms it.

| | Until the weighing | Fixed upper bound | Who keeps it |
|---|---|---|---|
| Doses in any 60 s | 275 | **330** | FPGA |
| Doses in one reward | 137 | **165** | **The sender.** The pump can't tell where a reward ends; it only stores and shows the number |
| Quarter turns per press of PRIME or PURGE | 216 | **260** | FPGA |

1. `SET` with three values. The pump shows them in `new=`, with a fresh random number. Nothing has changed.
2. The person sees the pump's own answer and confirms. `CONFIRM` copies values and number.
3. The pump writes both copies, reads them back, hands them to the FPGA, and compares what the FPGA reports. Then `set=` shows them, `new=0`, and `conf` is one higher.

- A waiting value lapses after 60 s, at a restart, a lock, a failed check, **or as soon as a dose is accepted.** (Otherwise a `CONFIRM` refused while pumping could count when it is repeated later: found by the simulation.)
- **`SET` and `CONFIRM` are refused while the pump is pumping or doses wait,** while it is locked, and while a check has failed. **While it runs anyway they work,** except with `memory`, because nothing could be stored.
- **A value above its bound is refused, never trimmed.** The upper bounds are in the FPGA's logic, not in the microcontroller; changing them needs a new build and an open box.
- **Smallest values: 30, 15 and 50,** kept by the microcontroller [K]. They catch a slip of the finger that would make the pump useless; 0 was refused before, 1 wasn't.
- **The way back at the box:** hold CLEAR while switching on, for 5 to 10 s, then let go. The standard limits (275, 137, 216) are back, `conf` is one higher, and `warn=lost` stands. It clears no lock. **So somebody at the box can undo a lower limit that was set for a small animal.** `set=` shows it at once. **wl-xcon has agreed to hold rewards while `set=` isn't what it last put in force:** it tells staff both sets of values, and goes on once a named person accepts the pump's values or sends its own again. At the first contact a person confirms the values shown. Without Xcon only the warning is left.
- The count of the minute goes on through a change.
- **What a wrong value can do** [C, largest likely dose 0.0725 mL]: up to about 24 mL a minute, as the owner was told; 12 mL in one reward; 18.9 mL per press. **With a tube of 3.2 mm bore as well, about 38 mL a minute.**
- wl-xcon refuses a session until its own largest reward fits the pump's.
- If both copies are lost, the standard values come back, never larger ones.

### 5.7 Loading the program for the first time
Read in RM0444 rev. 6, 2.5 and 3.4 [V].
- **The boot pin PA14 doesn't count in a new chip:** the option bit nBOOT_SEL is 1 from the factory, so nBOOT0 decides, also 1: the chip starts from its flash.
- **While the flash is empty it starts the maker's boot loader instead.** It goes on doing so after the first programming, also after a reset, until the option bytes are loaded again.
- **So after the first programming: take the power away and give it back** (or set OBL_LAUNCH). Then check that the status line comes.
- **With the first programming the brown-out reset is switched on:** BOR_EN = 1, BORR_LEV and BORF_LEV = 11. It is off from the factory [V]. The chip then resets when its 3.3 V fall below 2.70 to 2.90 V and starts above 2.80 to 3.00 V [V: data sheet, table 23]; a good 3.3 V is at least 3.1 V. So no sag leaves it running with spoilt contents (4.3), and it doesn't write to the FRAM below that chip's 2.7 V. **Read back and written down when the board is built** (task J1).
- Until then the boot loader may drive some pins; neither permission, nor the restart of the FPGA, nor the status line is among them [V: AN2606 rev. 71, table 108; `hardware/fast/kicad/chips.md`]. **To be checked on the first board:** both permissions stay low with a blank chip.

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
| Longest time motor on, any spacing 60-400 ms | 1.82 s | no cut-off any more |
| Idle | - | 200 ms of light and nothing outstanding |

**The longest dark** holds for a dose that only the safety net accepts, right after a rest and with none behind it: 117.2 ms simulated (132.1 at 200 rpm). With more doses behind it 107.3 (122.3). The other rows are without the net. The first draft said 110 and 130 ms: it had missed a reward that ends with the dose after the rest.

**`T_fault` = 500 ms, fixed for every preset.** Dark for 500 ms or more is never a dose. wl-sync's own rule (a return after more than 2.96 s is not a dose) has 2.84 s of room above the longest healthy dark, and 0.44 s below the shortest fault dark. wl-sync's button pulse goes from 2.7-6.2 ms to 5.9-13.3 ms (simulated in two separate sets of runs, not measured); its task sends 12.5 ms. Between 120 ms and 3.4 s a healthy juicer never goes dark: that points to the fiber or receiver.

**Against the earlier drafts, for wl-sync:** single 79-83 and 69-78 become **79-84**; last 45-50 and 40-50 become **46-51**; after a rest 145-155 and 90-110 become **94-99**, or **105-109** for a reward that ends there; middle is **36-39**, inside its present figure.

What each project relies on is in `docs/fast-interface.md`.

## 7. Protection
### 7.1 What stays in hardware
[O]: the owner chose the smallest set, and took one part more out of it than recommended.

| | What it does |
|---|---|
| Fuse at each pack, 10 A | Protects the wiring. Spares lie at the box |
| **Fuse in each phase, 5 A** (new, among the owner's "fuses") | Ends the current of a shorted pass transistor, if nothing else does. Below |
| Current limit of each phase, 3.5 / 2.5 A (3.3) | Protects motor and transistors |
| **Both chips must agree** | Without "run" from the FPGA *and* the permission of the microcontroller the pass gates are at 0 V. Blank, unpowered or restarting chips mean no |
| Power button with its main switch | A person can always switch off; if the switch itself has failed, by taking the packs off |

**The phase fuse** [V: Littelfuse's sheet of 2022; currents with a shorted pass transistor S, on the netlist of sheet 3; the earlier hand calculation gave 0.2 to 0.3 A more]. One fuse in the common motor supply can't do it: healthy it carries 5 A and up to 7.8 A at the start, too close to the fault.

| | Current | Of 5 A | What the sheet promises |
|---|---|---|---|
| Healthy, running | 2.5-2.7 A | 54 % | Allowed without end: 5 A at 20 °C, 4 A at 65 and 85 °C, 3 A at 110 °C |
| Healthy, start, 25 ms | up to 3.9 A | 78 % | 0.4 A²s, against 26 A²s to melt |
| Shorted pass transistor, 10.5 V | 5.6 A | 113 % | **May never open** (110 %: at least 100 hours) |
| Same, 12 V | 6.5 A | 129 % | **No upper limit** (from 135 %, about 12.5 V: 0.75 s to 10 minutes) |
| Same, 14.4 V | 7.8 A | 156 % | at most 10 minutes (from 160 %, about 14.8 V: 50 s) |
| Same, 16.8 V | 9.1 A | 182 % | at most 50 s (from 200 %: 5 s) |
| Bridge and pass transistor both shorted, 16.8 V | 13.5 A, 184 W | 270 % | at most 5 s |

- **So a healthy pump never opens it, also not in a warm box.** With a start limit above 3.9 A (section 10) it must be chosen again.
- **Until it opens** the 1 Ω takes 32 to 83 W and each sense resistor the figures below. They are 5 W parts whose sheet promises 15 W for 5 s, and 5 W without end if the board holds their terminals at 120 °C or below [V].

  | Pack | Each sense resistor [S] | |
  |---|---|---|
  | 10.5 and 12 V | 3.2 and 4.2 W | Below the rating, **but not safe without end either:** the 5 W hold only with terminals at 120 °C or below. With the 68 K/W of the smaller part, in a box at 60 °C, they head for about 280 and 345 °C [C]; solder melts at 217 |
  | 14.4 V | 6.1 W | Above it. The energy of 15 W for 5 s is reached after 12 s [C] |
  | 16.8 V | 8.3 W; 8.8 by hand calculation | The same, 75 J, after about 9 s [C]. The fuse may come before or after |

  - **If a chip ends the fault, within 0.5 s, it does them no harm.** That they last until the fuse opens, for 50 s and at 14.4 V perhaps longer, **is not promised.**
  - **A fire can't be excluded then, but only with three faults** (8). So for the layout: board material of flame class V-0, nothing that burns near the sense resistors and the 1 Ω, and about 7 cm² of copper for **each** sense resistor, not shared. The resistors' sheet promises nothing about flame.
  - If one opens, the current stops there. The top of the resistors then rises to the motor rail: the limiter's transistor and its 100 Ω burn, and up to 11 mA reach the amplifier's input. The microcontroller's pin stays at 2.9 V at most [C]. The board needs repair.
- **Below about 12.5 V the fuse doesn't cover the fault.** What does: the `short` guard of the microcontroller; if that chip has failed, the FPGA, which stops after 0.5 s without a frame and sets both legs high, so that no current flows (3.2). Only a third fault, legs that stay apart, leaves 32 to 42 W standing in the 1 Ω. **Nothing covers that but a person or the empty pack.**
- **A blown one:** that phase is dead, doses miss, `warn=phase`. Spares lie at the box; the fuse sits on the board, so the lid must come off. Find the short first.
- **A poor contact in the holder** weakens the motor when the pack is low: missing doses, `phase`. 0.1 Ω there makes about 0.7 W. It can't raise the current. A contact that opens and closes, once or for 5 ms, harms nothing: 31 V at the pass transistor, which bears 100; the sense resistors carry up to 7.2 A for less than 1 µs in all, and the microcontroller sees 3.3 A [S, sheet 3].

Everything else is software: the checks of 5.1, the new tries of 5.2, and each chip watching the other (4.3).

### 7.2 If both chips fail: a risk accepted against the recommendation
**Without the 2.2 s timer nothing in hardware ends a motor that runs on.** If both chips fail in the wrong way, **about 65 mL a minute can come until somebody switches off or the bottle is empty.** With the timer it would have been about 2.5 mL, once. The recommendation was to keep it; the owner chose "Drop the timer too".

**What has to come together:** the FPGA steps the motor with nobody asking, *and* the microcontroller doesn't take its permission away, *and* it goes on sending frames with a new count, because otherwise the FPGA stops after 0.5 s. So a microcontroller that merely hangs isn't enough; it must go through all its checks and find nothing. A motor that only stands under current pumps nothing: juice needs about 830 ordered steps a second.

**Can one part cause both?**

| Shared part | If it fails |
|---|---|
| A 3.3 V regulator that passes 5 V on | **No longer both:** each chip has its own. The other chip still has to agree, and the parts in the lines between them keep its pins within their limits (3.1.1) |
| **The chips' 5 V regulator, passing up to 16.8 V on** | **Still both, possibly. One fault is enough to start it:** a shorted regulator, or only R201 open, the resistor that tells it its own voltage; one bad solder joint does that. The microcontroller sees more than 5.3 V within 1 ms and takes the permission away. The two 3.3 V regulators may have 20 V at their input [V] and go on giving 3.3 V. But the AND gates, the encoder and the amplifiers get far more than they may, and through them both chips can be hurt: behind 1 kΩ up to 16.8 V can stand at a pin, against 3.75 V at the FPGA and about 7 V at the microcontroller. If a pin gives way, up to about 16 mA flow in each line; the microcontroller's sheet allows 5 mA of injected current at most. An AND gate that breaks to "yes" pumps nothing by itself; the FPGA would still have to go on stepping in order. I can't give a probability, only say that it isn't excluded |
| The ports' 5 V regulator, passing 16.8 V on | **Only the ports:** they are destroyed, the chips keep their 5 V. A broken receiver could put that voltage on the request or the fourth line, which go to both chips. **A BSS138 in each line holds it at 3.4 V** (15.1). Light and status go dark, so that the transmitters' 43 Ω don't burn (5.1). Left: a transmitter's transistor that is shorted as well |
| **16.8 V on the encoder's 5 V wire** (a pack's or motor's wire touches it) | **One more way into the case above** [argued, not calculated]: the encoder's limiter bears 6 V at most [V] and may break, and the chips' 5 V may then rise |
| The board itself: juice, a loose strand | The same: not excluded |
| Clock | No: each has its own |
| A mistake in the firmware or the logic | One in each, at the same time. Only the tests find that (12) |

**What is left over after this:** the case is rarer than with one regulator, not gone. Nothing in the pump ends it.

### 7.3 Every state without juice, and the way out

| State | Way out |
|---|---|
| `limit`, `extra`, `stuck`, `stop` | CLEAR, or Xcon after a look. Nothing else |
| CLEAR's button broken | Xcon; or PURGE held at switch-on (5.2) |
| `retry` | By itself, 60 s at most |
| `current`, `encoder`, `memory`, `supply`, `clock` | By itself if the check passes; otherwise a person: run anyway |
| **`short`, `logic`** | By itself if the check passes; the pump goes on trying at growing intervals. If the word stays or comes back: **repair, or the slow pump:** the pump can't be stopped safely, or can't count |
| Encoder that fails only in motion | Two missing doses in a row, then run anyway |
| `hot` | By itself, when cool; at the latest after 10 minutes without a movement (5.1) |
| `history` | By itself, about 65 s |
| `quiet`: line stuck high, or a sender that never pauses | Let the line go low. If it can't: unplug the reward fiber and put the cap on |
| **The fourth fiber stuck at light** (a false stop) | Unplug it and put the cap on, then CLEAR. The port without a fiber reads "no stop" |
| The fourth receiver itself stuck at light: `stop` comes back although the fiber is unplugged and the cap is on | **Pull its link inside the box:** the input then reads "no stop". Xcon can't reach this pump then; `rx` stays still. **No button does this,** because the pump can't tell a broken receiver from a stop that is still being sent |
| PRIME's or PURGE's button stuck | By itself after 30 s: ignored, `warn=button` (4.2) |
| PRIME and PURGE wait after a press for too much (`fill`, 4.2); rewards go on | CLEAR; if its button is broken, PURGE held at switch-on |
| **PRIME's or PURGE's wire flickers all the time:** every change voids a CLEAR (5.2) | Switch off and repair the wire. Until then Xcon can clear a lock |
| Limits set so low that the pump is useless | Xcon; or CLEAR held at switch-on: standard limits (5.6) |
| Every dose misses | The pump goes on trying. Look at tube, head and motor |
| **Reward receiver broken.** Stuck at light: `quiet`. Stuck dark: the pump looks ready, no dose comes, and no warning either; only the sender's count shows it (8) | **Repair, or the slow pump** |
| **The FPGA's own request input broken** (one resistor, one joint): the pump looks ready, and no dose comes | `warn=input` after three requests (5.1). **Repair, or the slow pump** |
| **Number line broken** | `logic`: the FPGA reports that it gets no frames. **Repair, or the slow pump** |
| **Main switch or its button failed open** | The pump stays off and its line is silent, which has an alert. **Repair, or the slow pump** |
| **The ports' 5 V missing, all else working:** light dark, line silent, no request arrives | The pump can't say so before the ports work again (`ports`); the silent line has an alert, and its text names this case. **At the box, with no animal at the spout, press PRIME:** if the motor turns, the pump has power and its ports don't. **Repair, or the slow pump.** If nothing turns, that proves nothing: check the power button and the packs; the pump may also be locked, or PRIME may wait for CLEAR (`fill`) |
| **Broken for good:** a dead FPGA or microcontroller, a dead regulator, motor, driver or light output, a blown fuse (spares at the box), empty packs | **Repair, or the slow pump.** No software can help |


## 8. What one fault can do
Extra juice beyond what was asked [C].

| Fault | Found by | Extra |
|---|---|---|
| FPGA steps by itself | Microcontroller: movement stopped after 3 steps; `extra` from one dose in 10 minutes | about 0.02 mL each time; at most about one dose until the lock |
| **Same, but below 50 steps in 10 minutes** | `moved`: a warning, and the pump goes on | **up to about 0.4 mL an hour,** for as long as nobody looks |
| **Same, while the encoder is run anyway** (two faults) | "Run" comes on, or stays on, with nothing asked, or steps too many: locked, `extra` (5.1). Also in short bursts | about 0.02 mL, once |
| **A dose that doesn't end,** encoder run anyway | Steps counted at the legs: locked, `extra` | about 0.025 mL, in a row of doses 0.04 mL, once |
| **Each dose turned too far,** encoder run anyway | The same, from the third step on, added up over 10 minutes | about 0.025 mL, once |
| **Same, and the step count has failed too** (three faults) | `watch` at the first dose. Above about a quarter: "run" on too long. Below: **not seen,** nor is a motor that turns on for up to 50 ms after a dose | up to a quarter more than recorded; **after single doses up to about one dose more, twice the size** |
| **FPGA switches both phases at the same moment,** encoder run anyway | Count against the leg states: locked, `extra` | about 0.03 mL, at most about one dose, once |
| Step count reads wrong, encoder working | Compared with the shaft at confirmed doses: `watch` | none |
| **FPGA drives a permission line high,** microcontroller in reset or blank | Nobody needs to: 33 kΩ hold it at 0.49 V at most, 0.74 V if the FPGA has 5.3 V (`PERM_MOTOR` 0.36 and 0.55 V); low is below 0.8 V | none |
| **Microcontroller drives "run" or the light high,** FPGA blank or in reset | Nobody needs to: 68 kΩ hold it at 0.46 V at most, 0.69 V if that chip has 5.3 V (3.1.1) | none |
| **Same, and the microcontroller fails too** (two faults) | **Nobody** | **about 65 mL a minute, until switched off or the bottle is empty** (7.2) |
| Microcontroller hangs, its permissions stay high, **also if its serial hardware goes on sending** | Its own watchdog; the FPGA gets no frame with a new count for 0.5 s | none; the running dose is `unknown` |
| Same, and the FPGA doesn't notice missing frames | Warned of at the start (`watch`); the watchdog is left | none |
| **Microcontroller hands over a wrong limit** | The FPGA's fixed bound | up to 330 doses, about 24 mL in a minute; 260 quarter turns a press |
| FPGA invents requests | Accepted pulses against the raw line: locked, `extra` | at most 1 dose |
| FPGA clock stops, or its report freezes | Heartbeat, `up`: `logic`, FPGA restarted | none; totals aren't shown as new |
| **The FPGA doesn't get one of its permissions:** a resistor or a joint open | Never ready: `logic` (5.1) | none; **no juice until it is repaired** |
| Same, it always reads the permission: a clamp diode shorted | **Not seen.** The AND gates still obey the microcontroller, so nothing turns without it | none; one of two guards is gone |
| `HEARTBEAT`, `FRAME` or `READY` open, one alone | `logic` or `clock` | none; no juice until it is repaired |
| **`ACCEPTED` open** | The motor turns for a real request, but the microcontroller sees no accepted one. It stops each such movement after about 1 ms, `logic`; **after about one dose in all within 10 minutes: locked, `extra`** (5.1) | none beyond what was asked; **no juice until a person comes, and then the same again** |
| The microcontroller's 8 MHz clock dead | `clock`; may be run anyway (5.1) | none |
| Limiter transistor open | At arming, with the motor held: 7.3 A at 16.8 V, `current`. **At 14.4 V 6.1 A, too close to the cut at 6.0 A to promise it:** a reading 3 % low gives only `phase`. At 10.5 V only 4.2 A, which passes and does no harm. While the motor turns the 6.0 A cut can miss it: 5.7 A are read at most | none; coil peaks to 8.8 A, and the phase fuse needn't open soon [S, eighth review] |
| Pass transistor shorted, **or its gate held on:** the AND gate's output stuck high, or the small transistors or the resistor that hold the gate off | At arming, and by the leg test after a run (at the latest after 16 doses): `short`, can't be run anyway | none |
| **Same, and the microcontroller has failed too** (two faults) | The FPGA stops 0.5 s after the last frame and sets both legs high: no current | none. Its series resistor takes 24 W, but only while doses turn. The 0.5 s don't harm the sense resistors (7.1) |
| **Same, and the legs stay apart as well,** for example because the FPGA hangs too (three faults) | **The phase fuse:** at most 50 s from about 14.8 V up, at most 10 minutes from about 12.5 V; **below that perhaps never** (7.1) | none. Up to 9.1 A at 16.8 V: 83 W in the 1 Ω, 8.3 W in each sense resistor of 5 W. At 14.4 V 61 W and 6.1 W. At 10.5-12 V 32-42 W and 3.2-4.2 W standing. **The box can get hot enough to be damaged. The sense resistors are not promised to last until the fuse opens:** at 16.8 V their 75 J are used up after about 9 s. If one goes, small parts beside it burn. **A fire can't be excluded** (7.1) |
| Bridge and pass transistor both shorted | `short`; the phase fuse, at most 5 s at 16.8 V | none; up to 184 W until then |
| One bridge transistor shorted, alone | Missing doses, then `encoder`; the limiter holds the current | doses `unknown`; no juice |
| **Coil shorted, in the motor or at its plug** | The current can read normal: missing doses, then `encoder` | doses `unknown`; no juice |
| **Phase fuse blown** | Phase current at arming: `warn=phase`; doses miss | none; **no juice until it is replaced** |
| **Leak from the motor rail, 0.1 A or more** (with 14.4 V about 1.4 W and more) | Timed rail fall at each arming | none |
| **Coil wire leaking to the box while running** | Not seen: the rail test runs with the coils off. Yearly insulation check | none; noise, heat |
| **One sense resistor bridged** | More rail current than the phases show, at arming or in a movement: `current`; may be run anyway | none; twice the current in that phase, up to 7.4 A |
| One sense resistor open, or its wiring | Rail current against the phases, at arming: `warn=phase`; missing doses, then `encoder` | doses `unknown`; no juice |
| Damping capacitor shorted | **Not seen:** the currents look normal. The 33 Ω get up to 2.2 W and are rated 2 W | none. If the resistor then opens, only the damping is missing; the first board shows how the drive runs without it |
| Broken coil wire | Phase current at arming: `warn=phase`; missing doses | doses `unknown`; no juice |
| Supply switch shorted | At the next arming: `current`, after the test that the permission still stops the motor. May be run anyway | none by itself |
| **The motor rail doesn't come up:** the transistor of the supply switch or a resistor at it has failed | `supply` at arming (5.1); may be run anyway, but nothing turns | none; no juice |
| **Motor rail shorted to ground:** its clamp or a capacitor | Above 10 A while the rail fills: cut within 0.1 ms, `current`; the timed fall then says `short` at the second try (5.1). **With the cut the supply switch Q104 warms by 59 to 89 K and stays within its sheet; without it by 223 K and more** [S: `hardware/fast/sim/power.py`]. If Q104 fails, most likely shorted [A], the fuse at each pack's plate opens within 8 to 26 ms | none; no juice |
| **Same, but a soft short of about 0.3 to 3 Ω** | The timed fall at each arming: `short`, can't be run anyway | none; no juice. 32 to 755 W in the shorted part, only while the rail is on for the test |
| **Same, beginning while `current` is run anyway** | "Run" off: above 2 A, within about 20 ms. In a movement: above 12 A within 20 ms, below that when it ends. Then the timed fall: `short` | none. **About 90 to 260 W in the shorted part for as long as the movement lasts,** at most about 16 s with PRIME |
| **Same, and the current reading is broken too** (two faults) | The voltage at the 2200 µF, compared with itself: a sudden short of 1 to 3 Ω, once the motor has rested for about 4 s in all: within 5.3 s if only single doses follow [S, with assumed noise] (5.1). What that doesn't find: the next arming; one is forced after 10 minutes and at most about 120 s of waiting (5.1) | none. **88 to 264 W in the shorted part until then. One that begins in a run, PRIME or PURGE heats on until the motor rests, and a movement that starts sooner lets it go on:** up to 22 s with rewards close together or very long ones, 20 s with PRIME, 35 s with PRIME and PURGE one after the other [S]; **those are the longest cases simulated, not limits. By calculation 72 s, if a full row of doses, PRIME and PURGE follow each other** (5.1). **That is 9.3 kJ in one small part, by calculation up to 19,** not about 1, as was written here. **A small or slowly growing short heats on until the regular test,** at most about 12 minutes. At 2 to 3 Ω the pack's fuse never opens. **A fire can't be excluded.** The owner keeps "run anyway" allowed here, with the heating shortened [O] (14). **The check is simulated, not measured. It must be measured before the first animal** (plan, task M1) |
| **Same, and the short takes one of two packs with it:** it opens that pack's fuse or its protection, and the other pack goes on feeding it | The check of the row above starts afresh when the pack goes, so the short becomes part of its reference. **The test that the change forces finds it:** within 26 s if pauses of 10 s come, otherwise within 78 s in the simulation, by calculation within about 120 s (5.1) | none. **6.7 kJ in the shorted part, 21 without such pauses** [S]; **by calculation up to about 32.** The other pack's fuse may open at 1 Ω, not at 2 to 3 Ω. **A fire can't be excluded.** **A short just after a change of pack or after a test, or with a loose pack contact, is found by the regular test only:** within about 12 minutes; at 264 W about 190 kJ [C] |
| **Motor permission stuck high** | The same test: `short`, can't be run anyway | none by itself |
| **Main switch or power button fails closed** | A person: the pump doesn't go off | none by itself. **But the power button can't stop the pump then: take the packs off their plates** |
| Same, fails open | The pump is off; alert, silent line | none; **no juice** |
| 9 V low or high (its regulator passes the pack voltage on) | `supply` | none; stall if low. The gates bear ±20 V |
| One 3.3 V regulator fails, too high or too low | `supply`, or that chip is dead; the other one no longer agrees | none; no juice |
| **One 3.3 V shorted to ground** | It pulls 5 V down to about 2 V, and the other 3.3 V with it: both chips are off, the motor stands [S]. Silent line, alert | none; no juice |
| **A pack shorted on the board, at its own terminal** | 320 to 340 A flow back for a few µs, against the 330 A its transistor may take [S]: **no promise; it may be destroyed.** A short at the plate is harmless, 27 A | none; the board may be damaged |
| **The only pack taken off and put back with the pump switched on** | After 119 to 145 ms (full pack) or 65 to 90 ms (at 10.5 V) the 3.3 V dip and don't reach 0 [S]. The microcontroller resets at 2.7 to 2.9 V and restarts the FPGA (4.3, 5.7). **For staff: "One pack only: switch the pump off, change the pack, switch it on again. With two packs on, one can be changed while the pump runs."** | none; a dose that was turning is `unknown` (`cuts`) |
| **The ports' 5 V missing** | The microcontroller; but light and line are dead, so the alert is the reader's (7.3). `ports` once they work again | none; **no juice, and no stop from Xcon** |
| Same, sagging, or coming and going | The microcontroller: not ready within 2.8 ms, `supply` and `ports` (3.1) | none. **Left:** the supply stays between about 4.4 and 4.75 V, or falls slowly through it, and the request receiver reads false light there: one dose; if it flickers, dose after dose up to the minute limit. Or a dip shorter than about 1 ms with false light for 3 ms after it: one dose for each dip. Or light that begins more than 50 ms after a return: one dose. **Light that lasts can lock:** `stop`, `stuck`. To be measured (12) |
| **The reading of the ports' 5 V:** open, or shorted to ground | `ports` | none; the pump works on |
| Same, a joint of about 4 to 760 kΩ | `supply` and `ports` | none; **no juice until somebody lets it run anyway** |
| **The FPGA's request input open or dead** | Three requests without any answer: `warn=input` (5.1) | none; **no juice, although the light says ready.** An open input may invent one request: one dose, then `extra` |
| **The reward receiver dead, or its transistor or joint open** | **The pump doesn't notice:** both chips hear nothing, so `input` can't come. It says ready, `warn=none`. **Only the sender sees it:** requests without a dose, and the totals stand still (interface note, 8.5) | none; **no juice, although pump and light say ready** |
| One of the two pull-ups at the request line, or at PRIME, open | Not seen; the other one holds the line | none |
| **Both at the request line open** (two faults) | The line floats. At rest low: `quiet`. If it wanders, both chips read the same requests, so `extra` can't come; above the minute limit `limit`. **Below it nothing in the pump stops it;** only the comparison of sent and given shows it | **up to 20 mL in a minute, then locked; below that without end** |
| **The chips' 5 V missing, the ports' there** | Both chips are off, silent line. 10 kΩ hold light and status dark (3.1) | none |
| **A power switch half on,** both its small capacitors shorted or its gate parts failed | More than 1 V across it in a movement: `warn=switch` (5.1) | none; it heats, 8 to 18 W |
| One of these two capacitors shorted | **Not seen.** The switch works as before, only slower. The time the rail takes to rise at each arming might show it, but healthy and faulty times touch (3 to 4 ms, 4 to 7 ms); it would need a value stored for each board. Left | none |
| The chips' 5 V regulator passes the pack voltage on | Perhaps nobody: 7.2 | usually none; no juice |
| Encoder dead, cable off, encoder slips, **or only one chip's buffer for it dead** | `encoder` at the next arming, or after two missing doses in a row. With one buffer dead the two chips disagree | none; doses booked `unknown` |
| **Same, run anyway, and the shaft blocked** | **Not seen** | none; **no juice for up to 12 hours, while the record and the daily minimum fill up** |
| Temperature sensor broken, open, or reading nonsense | `warn=sensor`; the pump goes on (5.1) | none |
| Temperature sensor reads too low | Not seen | none; no pause when hot (5.1) |
| **Tongue or rotor broken** | **Not seen**: confirmed, not given | none; **too little juice** |
| Clamp screw of the adapter loose | The pin drives after at most 12° | none; one dose may be short by up to 9 µL |
| Empty bottle, air in the line | Bottle: float switch if fitted, a warning. Air: only looking | none; too little juice |
| **Every dose misses** (jam, weak pack) | Alert, new tries at growing intervals (5.2) | none; **about 4 mL an hour booked that weren't given** |
| CLEAR stuck, or a supply lost or back | It must be seen released, then pressed for 2 to 10 s and let go (5.2) | none |
| CLEAR's wire shorted to ground after the lock, and staying so | More than 10 s don't count (5.2) | none; the lock stays |
| **Same, but the short opens again after 2 to 10 s** | **Not seen:** it looks like a press | none; the lock is gone without a look |
| Same, three times, each 2 to 10 s long and within 2 s of the last, while a reading has failed | Not seen: it looks like "run anyway". `force=...b` and the alert show it | none by itself |
| CLEAR's wire touches PRIME's or PURGE's | CLEAR doesn't count if one of them changes during the press (5.2) | none |
| PRIME or PURGE stuck pressed | One press, then ignored after 30 s: `button` | about 14-16 mL, once |
| Motor rail lost in a movement | The movement ends and never resumes (4.2) | at most 0.020 mL from coasting |
| Plug of the encoder or temperature sensor shorted | Its own series resistor or limiter keeps 5 V up; `encoder`, or `sensor` | doses booked `unknown` |
| Supply comes and goes | `cuts`, new tries at growing intervals | at most 0.020 mL a time; about 4 mL an hour booked that weren't given |
| Number line broken or stuck | No valid frame: the FPGA stops, `logic` | none; no juice until it is repaired |
| Writing to the memory hangs | Read-back, within 20 ms: `memory` | none; one dose may be unfinished |
| Wrong number, at a power cut (two faults, or wrong arithmetic in the firmware) | Tests only | at most one full limit too much **per restart** |
| **A wrong limit, entered and confirmed** | Nobody: a person confirmed it. The line shows it | up to about 24 mL a minute instead of 20; the bound is fixed in the logic |
| **Sender never pauses for 1 s after a dark** | `why=quiet`, no lock | none; **no juice** until it pauses |
| Fourth fiber (4.3.1) broken or dark | `rx` doesn't change at the session's test message | none; no unlock, **no stop** |
| Same, flickering or stuck at light | Not a message, so it does nothing. 50 ms of light = pause, 2 s = locked, `stop` | none |
| **Reward and stop fiber swapped** (both plugs fit both ports) | Not seen by the pump. **The sender sees it before the first reward:** `rx` doesn't change at its own `HELLO` (4.3.1). It then sends no stop, and staff switch the pump off at the box | **No juice from requests,** and no message arrives. **A stop gives one dose** and makes the pump dark (`quiet`) while its light lasts; it isn't a lock. **During PRIME or PURGE a stop gives no dose, and they go on** until they end by themselves or the third stop locks. Repeated stops: at most one dose each, about 0.2 mL in all. The third within 10 minutes locks, `stuck`, surely only from about 1.1 s of dark between them; with exactly 1 s it may never lock [S, with the rules of `hardware/fast/sim/stuck_line.py`]. A sender that follows 4.3.1 ends after two |
| **The sync box's reward fiber in the stop port** | Its pulses, at most 13.3 ms in health, are no stop and no message: the pump looks ready and hears no request. **If that fiber's light sticks on, the pump locks after 2 s,** `why=stop`, though nobody sent a stop | none; no juice. **For staff, at a `stop` that nobody sent:** look which fiber is in the stop port, and whether its sender is stuck. While the light is on, the lock comes back 2 s after each unlock |
| An old or repeated message | Its number no longer fits | none |
| FPGA restarts alone | Heartbeat, `fboot`. The doses of the last minute count as just given (5.3) | none; the running dose is unknown |
| Power or FPGA fails between shaft and counter | Restart counts | at most 1 dose given, not counted |
| Light output stuck on | AND with the microcontroller; no dark, so no count | none |
| **Light path broken:** LED, fiber, receiver, the light's gate or a resistor at it | The pump doesn't notice; its line says `armed=1`. The reader sees "ready but dark" for 3 s and alerts (new, agreed on paper; interface note, 8.5) | none by itself. **The pump still takes requests,** and its totals count them right: `given` comes from the encoder, not from the light. **Decided by the owner on 2026-12-25, agreed on paper by the readers:** the reader alerts and goes on by the totals, one reward at a time. Lost then: the exact time of each dose, and one of two confirmations. Until the readers can do that, they stop and alert. **At the kiosk the alert is needed from the first day:** its board refuses every reward without light, a refusal is no short reward, so nothing else shows it (as wl-xarcade reports) |
| **Status path broken alone:** LED, transistor or fiber | The line is silent while the light works: the reader's alert (7.3) | none by itself; nothing tells the totals or the reason of a stop |
| **False light on the fiber** | Kiosk rules; totals compared | none; a dose may go uncounted |
| **Pulse seen twice** | Sent and given differ | **1 dose** |
| Request line stuck at "request" | One dose, then not ready (`why=quiet`) | 1 dose |
| **Request line sticks again and again** (a fault at the kiosk or in the sync box, a loose plug, a dead task program) | The third time within 10 minutes: locked, `stuck` (5.2) | about 3 doses, 0.2 mL |
| Sender repeats | Volume limit | up to 20 mL in a minute, then locked |
| **Sender asks steadily for less than 20 mL a minute** | **Not seen.** The owner wants no longer limit in the pump; the sync box's own stop covers only its own button (section 11, point 10) | without end, until a person stops it |
| PRIME wire shorted, **also by touching a speaker wire** | 216 quarter turns (240 after the weighing), then stop. Speaker and buttons have separate plugs, 80 mm apart on the board, and separate cables along different walls | about 14-16 mL, once, **if the short stays** |
| **16.8 V on a button's wire** (a pack's or motor's wire touches it) | The chips bear it. The clamp SM05 breaks down at 6.2 to 7.3 V and burns, mostly to a short. **At PRIME that reads as pressed:** as in the row above | about 14-16 mL, once |
| **Same, but the wire makes and breaks** (one fault) | It counts as a new press after each 1 s of release (4.2); after two fills in 10 minutes, four in an hour or six in 4 hours the next contact makes both buttons wait for CLEAR, `fill` | **about 28 mL, 31 after the weighing,** at up to 60 mL a minute. Never more than 56 (63) in an hour or 85 (94) in 4 hours. **A patient wire isn't caught: about 21 mL an hour (23.5)** |
| Same, and the FPGA's count fails (two faults) | The microcontroller's count and its time of "run", 10 quarter turns later | about 15 mL, once; about 16 after the weighing |
| **Same, and the microcontroller fails too** (three faults) | **Nobody** | without end, until switched off or the bottle is empty; it was 30 mL with the 25 s timer |
| **The power button's wire touches a button's wire** | Not seen as such. **The main switch stays on, so the power button no longer switches the pump off: take the packs off their plates.** And the power button then works as that button too: at PRIME, switching off and on again starts a fill; **at PURGE the pump runs backwards;** the rules for two, four and six fills hold. **At CLEAR, switching it on for 2 to 10 s and off again clears a lock, without a look at the animal.** **The cure is in the placement and the build:** that plug stands alone, at least 40 mm from the next one; its cable takes its own route, its wires twisted, sleeves on the lugs | PRIME: about 14-16 mL each time |
| Wrong tube | Not seen by the pump. Only one type in stock, size checked at every change [O] | bore 3.2 mm instead of 2.4: 1.6 times the record; bore 1.6 mm: about half |
| Tube burst or open | Not seen by the pump | bay fills; none at the spout, or a siphon if the bottle is higher |
| **Damping part open** | Not seen; current rings at 11 kHz | none; more noise |
| Sounder shorted, open or wired to the box | Not seen | none; no tone, at most 5 mA |
| Volume knob or its wires shorted or open | Not seen | none; tone silent, or fixed at full volume (53 dB) |
| The op-amp's 18 kΩ open, or its 10 kΩ shorted | Staff hear it | none; a square wave, about 56 dB, that the knob hardly turns down |
| Sound op-amp shorted across its supply | Not seen | none; at most 50 mA from 5 V |
| Tone stuck on, or missing | Heard by staff | none; the light and the counts don't depend on it |
| Pack cuts out at start | `cuts` | none; dose unknown |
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
| Fiber ports | Front wall, X 164, 186, 208. **The fourth sits at X 142,** below the CLEAR button. **Each port has its name printed beside it** [K]: reward, light, status, stop (4.3.1). It overlaps nothing in the placement trial and leaves 3 mm to the nearest part; 55 % becomes about 56 % [C]. The drawings don't show it yet |
| Buttons | Front wall, 62 mm up: PRIME, PURGE, PURGE that stays in, CLEAR, power. 36 mm above the board: only low parts under them. **Depth behind the wall, from the makers' drawings:** PRIME, PURGE, CLEAR 10.5 mm (13.0 less the wall); PURGE that stays in 19.1 mm [R, V]; power about 22 mm [V in part, lug A]. With 30 mm kept free, 8 mm or more remain for the wires |
| Volume knob, sounder | Front wall, 62 mm up, X 192 and 216, right of the power button. Knob 10 mm hole; sounder flush in a 14.6 mm hole (it is 14 ±0.5 mm) in a printed holder with a sealing ring, its closed face outside |
| Battery feedthroughs | Right wall, 60 mm up |
| **Packs** | **On their own carrier plate, 206 × 131 mm, beside the box**, with a 10 A fuse at each plate and at most 0.3 m of twisted, shielded cable. They don't fit on a wall |

- **Order of assembly:** wall with block; board with heat bracket, level, then forward into the port holes; motor with its adapter; resistors; pump head; feedthroughs last. The heat bracket no longer has to pass a tilt.
- **Not proven:** the board's filling (only a placement does that), the box's real wall taper, the tube's slope.

### 9.4 Placement trial (Step 10c)
**The board holds, with room to route.** 462 footprints on 175 × 138 mm with the notch, KiCad's own and those made from the makers' sheets: `hardware/fast/placement/placement.png`. The circuits aren't drawn yet, so the numbers of small parts are my estimate [A], on the generous side; the types and sizes are real.

| | Before the rewrite of 2026-12-24 | **Now** | Today's board, finished and routed [R] |
|---|---|---|---|
| Size | 175 × 138 mm | 175 × 138 mm | 175 × 138 mm |
| Footprints | 556 | **462** | - |
| Pads | 1,662 | **1,299** | 1,626 |
| Area taken, parts with 0.25 mm around | 56 % | **47 %** | 53 % |
| Copper layers | 4 | 4 | 4 |

- **My own check and KiCad's design check both find no overlap** and nothing over the edge or in the notch. Tall parts (over 35 mm) stay out from under the buttons. The capacitor is 25 mm high; the trial allows it 27.
- **Before the rewrite it was over 50 %,** at which the review wanted the Hammond. The choice stays right, and **no larger board fits this box**.
- **Why it should route:** today's board is fuller, has more pads and is routed on 4 layers. Place both motor drives first: their wide tracks decide. **It isn't proof:** the wide 7 A tracks need area too. If it gets tight, 20 of the test posts can become flat pads.
- **Watch the edge at the bracket:** the leads of its six transistors come through the board only 3 mm above the bracket's foot, which is bonded to the box. Cut them to 1.5 mm and put an insulating sheet between.
- KiCad's check was tested with one chip put on top of another: it found it.
- The mounting hole beside the right-hand pass transistor had to move 2 mm.

## 10. Knobs and test points
Resistors or links: start limit 2.5-5 A; run limit 2.0-3.5 A; series resistor 0-3 Ω; link across the pass transistor; gate pull-up; gate and base resistors; damping network.
Constants in the firmware: too much current 5-10 A and 0.1-2 ms; low pack 11-13 V; heat 65-80 °C; the intervals of 5.2.
FPGA: section 4.1. **Three pairs change together:** speed and rest count; start current and the firmware's current limit; weighed dose and the limits.
Test points: sense, gate and drain of both phases; four coil ends; motor rail before and after the switch; 9 and 5 V, both 3.3 V; both permissions, both drive lines; encoder; clock; heartbeat; light; request. Current-probe loops in both phases and the pack lead. The spare pins of both chips. The rest after 16 doses stays, although no timer asks for it any more: the leg test needs it, and the peers' light times contain it.

## 11. Welfare points for the owner
1. **Limits as decided by the owner:** 20 mL a minute, 10 mL per reward, 15.7 mL per press of PRIME or PURGE. Until the weighing they are about 18, 9 and 14 mL; then the counts are raised to the limits. The new review must cover all three. After the weighing up to about 21 mL can come in one minute with a full queue (1.1); accepted by the owner. PRIME never with an animal at the spout.
2. The smallest reward is **about 0.065 mL** instead of today's 0.05 mL.
3. **1 mL comes in about 0.92 s**, about six times faster than today (1.1 against 0.17 mL/s; about seven times against the slow pump's sustained 2.88 doses a second, 0.144 mL/s [C]): **full speed from the first session** [O], against the recommendation. A person watches at the spout in each animal's first session only [O]; any coughing or choking stops the session.
4. A pulse seen twice gives one extra dose.
5. A broken pump tongue, a wrong tube, a burst tube and an empty bottle are not seen by the pump. **The owner chose looking only,** against the recommendation; a weight sensor may come with a later revision. A tube of 3.2 mm bore makes every limit 1.6 times too high until someone notices it: about 16 mL per reward, 32 mL a minute. Accepted by the owner, with a protection: the lab stocks only the right pump tube, and staff check the size printed on it at every change. **Not verified: that the size is printed on this tube.** None of our sources says so. It is looked at when the first tube arrives (plan, task P2).
6. After a lock the animal gets nothing until a person holds CLEAR for 2 s [O] and lets go, or uses Xcon (4.3.1). Switching off doesn't help. **Nobody near:** Xcon alerts, and a named person looks at animal and juicer within 30 minutes [O]. **Only four things lock now:** minute limit, extra movement, stuck reward line, deliberate stop.
7. **Decided last:** after a missing dose, or one cut off by the supply, the pump alerts and tries again by itself, at growing intervals, without end. The dose is `unknown` and never given again. **It counts as given in the animal's daily juice** [O]. **Both answers together: up to about 4 mL an hour can be booked, also toward the daily minimum, that the animal didn't get** (5.2). The alert stands for as long as it goes on. Somebody has to react to it.
8. After a power cut the pump is ready again in about 5 s [O], and the 20 mL a minute still hold. Only if the minute was nearly used up does it refuse, for at most about 65 s if the request line is quiet for 1 s (5.3).
9. **If both chips fail, about 65 mL a minute can come until somebody switches off or the bottle is empty** (7.2). Accepted by the owner against the recommendation; with a timer it would have been about 2.5 mL once. A PRIME button stuck *and* the counter broken now gives about 16 mL instead of 30, because the second chip counts too; if that chip has failed as well, it doesn't end by itself. **One fault alone can give juice again and again:** a PRIME wire that makes and breaks, at worst about 60 mL a minute, until two fills, about 30 mL; then PRIME and PURGE wait for CLEAR while rewards go on [O]. **A patient wire isn't caught: about 21 mL an hour (23.5 after the weighing), without end** (4.2).
10. **Anything that asks steadily for less than 20 mL a minute isn't stopped by the pump.** The owner wants Xcon to add up the total per animal and day and to **warn only**. So the warning, and a person who reacts, are the whole protection against a slow total that is too high; nothing stops by itself. The owner wants no limit on a longer-term total in the pump (2026-12-24). **Example: the sync box.** No breakout board of it has been made yet. All figures here are wl-sync's: simulated, not measured.
    - **In an earlier design, never built,** 206 pairs of failures never stopped: 198 fast ones, with at most 208 doses or 13.6 mL a minute (another kind up to 135 doses, about 9 mL), and 8 slow ones, which appear only with this pump: about 11 doses a minute, up to 44 mL an hour, with nobody pressing. (Two separate sets of runs; that review is closed.) The owner's answers on this point and on `stuck` were given with these figures.
    - **The first board will be made with a stop of its own.** wl-sync reports it as reviewed there and approved by the owner in its session; to be confirmed with the owner before anything is ordered. **A third counter lets out at most 8 pulses per press of the button,** about 0.5 mL. None of about 69,000 pairs of failures runs on. Pressing again and again still gives up to 8 each time. The 8 slow pairs end after 3 doses at most, also without our `stuck`.
    - It cuts after the 8th pulse has ended, so it makes no short pulse: the shortest is 5.9 ms. It needs nothing special from this pump.
    - **How long its line can be high:** 13.3 ms in health; about 3 to 4 s after a press with one fault; **for good if its output gate, or anything after it, fails high.** High for 1 s at a start comes only from a task program that dies in the middle of a pulse.
    - **Its dose dial is not read back;** the owner prefers to keep the spare fibers. Software compares each press with the number staff enter.
    - **The staff steps stay, because that stop can't end every fault:** not an output gate that fails on, nor a fault after it. The reward line can then stay on, or pulses can go on. **In this order:** switch the pump off at the front (**if it doesn't go off, take the packs off their plates**); **unplug the reward fiber and put the cap on the pump's open port before switching on again;** don't press that box's reward button, also not while the pump is off or dark; take the box out of use until it is repaired. A person or the task software has to notice it. Unplugging alone also stops it, after at most the 16 doses already accepted. In wl-sync's simulation of the earlier design these steps, in this order, ended every run: 1,672 runs, no dose afterwards.
11. Each arming may move up to 0.003 mL.
12. **The spout is a piece of its own, with a welfare point of its own.** It is stainless steel, no longer plastic: decided by the owner on 2026-12-25, as wl-xspectator's session reports, which designs it with its holder and the breath sensor's mount (its `docs/decisions.md`). **For this pump, our proposal, not decided:** 316L, insulated from everything else and tied to nothing, also when wet; bore at least 2 mm. **Before any animal:** noise with a dummy, and the dose weighed with the finished piece. Juice in a line of 2 mm bore has about 1.1 MΩ a metre (0.5 to 2.4) [C]. A qualified person judges the electrical safety, also the path through the juice to the grounded union at the booth wall. Reasons and figures: the slow pump's specification, sections 8 and 8.1.
12. **The speaker and the pump make a sound at each reward.** If the animal can hear either, it may learn from it. **The owner accepts the pump's own sound;** it is noted as part of the setup. The listening test in the booth before the first session stays (3.7).
13. **Run anyway** [O]: for up to 12 hours the pump may run with a failed reading. **With a failed encoder it can't see a missing turn: if the shaft is blocked, the animal gets nothing, while every dose is booked as `unknown` and fills the daily minimum. It can look met for up to 12 hours.** Accepted by the owner: "Count them, but mark them"; Xcon warns before the confirmation and marks the time as unproven. An extra turn ends after about 0.04 mL at most and locks (5.1). If the count of the steps has failed too, doses up to a quarter too large aren't seen, nor single doses up to about twice the size, if the motor turns on after each. The 12 hours count only while it has power, so by the clock on the wall they can last much longer, unless Xcon ends them (5.5). It stands for its hours even if the check passes in between.
14. **Limits from Xcon** [O]: a wrong value that somebody confirms can give up to about 24 mL a minute (5.6). At the box the standard limits can be put back, also over a lower limit set for a small animal; without Xcon nothing holds the rewards then (5.6).
15. **The box can get hot, or a part on the board can burn,** if a pass transistor is shorted, the microcontroller has failed and the legs stay apart: three faults, up to about 85 W. A fuse in each phase ends it within 50 s with a full pack (about 14.8 V and more) and within 10 minutes above about 12.5 V, but perhaps never below that (7.1). **A fire can't be excluded then.** With two faults it is 24 W, and only while doses turn.
16. **Small movements that nobody asked for,** below one dose in 10 minutes, only warn: up to about 0.4 mL an hour.

## 12. Verification plan
| Step | What must be shown |
|---|---|
| Before the board is ordered, not before the schematic | **Slot measured, then the lever test** (`hardware/fast/mech/lever-test.pdf`). Done in 10c: data sheets, placement trial, limiter with the makers' models |
| FPGA and microcontroller | Section 4.4 proven; each property also shown to fail when the logic is broken on purpose; simulation against the peers' models. **Microcontroller and FPGA simulated together, with slow passes of the loop, single false edges, and requests during a closure** (the cases that found false stops in the slow design's firmware); every check also removed once, to see that a test fails |
| Board, no motor | **The two 5 V, each taken away alone and brought back, slowly and fast:** without the chips' 5 V light and status stay dark; without the ports' 5 V both receivers read dark, and `ports` stands afterwards; with it between 0.5 and 4.5 V the pump isn't ready. **That rail is calibrated once against a meter. What both receivers read, with and without light in the fiber, is written down** while it is gone, falls and rises within 0.1 to 30 ms, stays at each 0.1 V from 0 to 4.75 V, and is gone for 0.05 to 1 ms; also for 1 s after a return. **Pass mark, for each pump, cold and warm, with no light in the fiber: no light for 1 ms or longer between 0 and 0.6 V, between 4.4 and 4.75 V, and after a quick or slow return** (3.1): light for 3 ms with the pump ready is a dose (3.1). **9 V up before 5 V: pass gates stay below 2 V.** Rail off, driver inputs high: rail below 1 V. A resistor of 100 Ω on the rail: found at arming. **The growing permissions (5.1):** the sag of the 2200 µF at a healthy start, and with 50 mΩ across the rail, both measured against the mark of 0.15 V. **Each 3.3 V taken away, and one raised to 5 V: the other chip lives and the pass gates stay low.** "Taken away" means opened, not shorted: a short on one 3.3 V takes both chips off. **With one at 5 V, measure the lines at the other chip: at most 3.75 V at the FPGA.** Both permissions at the FPGA with the microcontroller in reset, the box warm: below 0.8 V. The FPGA's clamp's drop is measured too. Each supply out of its window: the movement ends, the pump comes back by itself. **Power cuts of 1 ms to 2 s, and 100 times off and on: no lock, no dead pump.** **Also a 3.3 V that dips to 2 V and comes back** (the only pack off for 0.05 to 0.3 s, at 10.5 and 16.8 V): both chips start cleanly, `boot` and `fboot` both rise, no dose is counted twice. With the restart line cut: `watch`. The motor permission taken away in a dose and in PRIME: nothing resumes. Each chip stopped by its programming plug: the other one ends the movement within 0.1 and 0.5 s. **The main switch bridged: the pump doesn't go off, and taking the packs off does it; at build and once a year** |
| Board and motor | Both currents, 5-45 °C; no oscillation, and the limiter's answer to a disturbance measured (3.4); torque with the disc and weights; 1,000 single doses and 100 runs at 12.0 V. **For the check of the 2200 µF (5.1):** its noise in 20 ms means, **at rest and while the motor turns,** its drift in an hour, the packs' recovery after a load, the power of a dose, **and of long runs and PRIME against it;** a pack taken off and put on; then a short of 1 and of 3 Ω put on the motor rail with `current` run anyway: how long it heats is written down |
| Faults provoked | Every row of section 8 that can be made. **A link across a pass transistor: found by the leg test after the first run.** PRIME pressed during a run and after a missing dose: totals unchanged by it. **The motor blocked for an hour: the intervals of 5.2, the alert standing all the time.** Each failed reading: run anyway from the box and from Xcon; `short` and `logic`: it is refused. **Encoder unplugged and run anyway, and the FPGA made to step by itself: locked within 0.1 mL.** PRIME's wire made to flicker. PRIME stuck: CLEAR works, and the pump gets ready after 30 s. **A shorted pass transistor with both legs held apart: the phase fuse opens within 50 s, at 15 and 16.8 V, in a warm box; at 14.4 and 12 V the time is written down, and whether the sense resistors last.** FPGA's report stopped: `logic` within 0.6 s, and the pump comes back by itself. The microcontroller's program stopped while its serial hardware goes on: the FPGA stops within 0.6 s |
| Volume | Once per juicer: 1, 2, 3, 15 and 137 doses weighed, a + b × N fitted, limits set. Pass: every point within 5 % of the line |
| Power cuts | Off during a dose, in the lock, while running anyway and during a memory write, 100 times: lock kept, totals at most 1 dose behind. **Again with a steady sender, each chip restarted alone, the number line cut, the memory spoiled and its writing blocked: never more than the limit in any 60 s** |
| Rest | Tube clamped overnight, then start. Drift over 10 minutes |
| Pack | Old, cold, 20 % charge: 100 starts |
| Fiber | Kiosk receiver at 22.4 ms of light and 36 ms of dark. Reward line held for 2 s three times in 10 minutes: locked, `stuck`; twice, or once with short breaks: no lock. All messages and the stop on the fourth fiber (4.3.1) |
| Noise | Recording setup, pump on and off, volume knob up and down, at the real distance. **With the steel spout and a dummy in place of the animal, the line full of juice, before any animal** |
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
- **The rewrite of 2026-12-24 makes the board cheaper,** by about 100 small parts, two timers and two strap blocks; the two phase fuses and holders cost a few euros. Not worked into the total: the parts are not priced again yet.

**Low stock:** motor 5, buffer capacitor 35, box 32, knob 84.

**Three ways to save**

| | Gives up |
|---|---|
| **1. One battery pack** instead of two (outside the €1,350) | Changing packs without stopping, half the running time, and the reserve if one pack is weak at start |
| **2. Shaft parts for 4-5 juicers in one order,** or from a workshop you can use | Money tied up. If the first head shows a wrong dimension, all sets are wrong: so only after the first juicer works |
| **3. Series resistors in transistor size** (1 Ω, 30 W, MP930) instead of the large ones | Reserve in a fault. Its sheet [V]: 30 W with the case at 25 °C, down to nothing at 150 °C. The 24 W of a shorted pass transistor is allowed only up to a 50 °C case, which a warm floor plate can pass |

I advise none for the first juicer, and number 2 from the second on.

## 14. Open questions
**Decided by the owner, 2026-12-24:** the Hammond box with the packs on a plate beside it, at about €1,310 (without packs, plates, charger and assembly); a speaker with a volume knob for staff at the box; PRIME and PURGE at most as much as 5 m of 2 mm tube hold; the counts raised to the limits after the weighing; the status line begins with `XREWARD`; **no limit on a longer-term total** in the pump ("No, the minute limit is enough"). **Later the same day, on the welfare draft's questions:** no wait after a power cut; CLEAR for every lock, or a switch in Xcon; looking only, no weighing at a tube change; Xcon adds up the daily total and warns only; an alert and a person within 30 minutes after a lock; an unknown dose counts as given; full speed from the start; a watcher in the first session only; 30 mL in the double fault and the pump's sound accepted; one tube type in stock and its size checked by eye; about 21 mL in a minute accepted; every lock may be cleared from Xcon, once a person has looked, in person or on camera, and confirmed it by name; a lock at the third stuck reward line in 10 minutes. **Last, after the principle at the top:** no hardware timer; locks only when the animal may have had too much, otherwise alert and keep trying (this replaces the locks at a second missing dose and at a second dose cut off by the supply); run anyway for up to 12 hours; limits changed from Xcon. Words and what was said with each: `docs/animal-welfare-review-fast.md`.

**Owner**
0. The estimate is now about €1,350 with the speaker, €40 more than agreed, **and the fourth fiber isn't in it yet** (section 13).
1. Machined parts: measure the slot in the first pump head, then order the test set with the block (it is used in both), and the adapter once the rod fits?
2. The points still open in `docs/animal-welfare-review-fast.md`, and its signature.
3. **To be confirmed, before anything is ordered:** the answers that wl-sync reports: the stop on the fourth fiber, the lock after 2 s of it, and the sync box's own stop (at most 8 pulses per press). Its dose dial is not read back.
4. **To be told:** what is worse than was said with the questions:
   - the 12 hours of "run anyway" count only while the pump has power (5.5);
   - (told and accepted: no juice behind a blocked shaft with "run anyway", while the daily minimum looks met for 12 hours); with a failed encoder, doses up to a quarter too large, and single doses up to about twice the size, aren't seen **if the second chip's count of the steps has failed too** (5.1; since 2026-12-25, before that without this condition);
   - one broken PRIME wire gives up to 60 mL a minute, not 47 as told, until the two fills are used up; and with the slow windows a patient wire can still go on at about 21 mL an hour (23.5 after the weighing) without being caught. "At most 95 mL", as told on 2026-12-25, holds only for the regular wires tried; what always holds is 56 mL (63) in any hour and 85 (94) in any 4 hours (4.2);
   - a stuck PRIME with *both* counters failed doesn't end by itself;
   - three faults can burn the board; the new phase fuses don't cover a pack below about 12.5 V (7.1);
   - an unknown dose also fills the daily minimum, up to about 4 mL an hour;
   - at the box somebody can put the standard limits back (5.6).
5. **The air sensor is taken out,** with its plug and its word. My recommendation, because the owner chose "Visual inspection only", and a later weight sensor needs a new board anyway. The float for the bottle stays, as a warning only.
6. **Answered on 2026-12-24:** CLEAR before a third fill of PRIME or PURGE within 10 minutes (4.2); unknown doses with a failed encoder: "Count them, but mark them". **Answered on 2026-12-25:** CLEAR also before a fifth fill within an hour and a seventh within 4 hours, "Yes, add both (Recommended)" (4.2); and in wl-xcon's dialog, as it reports, the kiosk's rules after short rewards (5.2).
7. **Still to decide:** when the kiosk may stop or unlock the pump, and what it does when the `HELLO` doesn't count and nobody is near, both with wl-xcon. **Decided on 2026-12-26:** the sleeve on the stop fiber is lab magenta (4.3.1), "Lab magenta", not the recommended red. **As wl-xarcade reports:** the kiosk gets a sender for the fourth fiber. **Answered on 2026-12-25, with the list of 12 new or changed welfare points before the owner:** publishing the draft, "Yes, publish it (Recommended)", which is no signature; rewards when the pump is ready but its light can't be seen (8), "Yes, go on with an alert (Recommended)"; run anyway with a broken current reading (8), "Yes, and shorten the heating (Recommended)"; Lattice's guide to the I/O pins, its hardware checklist and ST's AN2606 may be downloaded, "Yes, download all three (Recommended)". They stay out of the repository. Read since (`hardware/fast/kicad/chips.md`).
8. **Answered on 2026-12-25:** may a person let the pump "run anyway" for another fault while `switch` stands? "Yes, with the warning (Recommended)" [O]. Told with the question: more heat damage in the box is possible, the amount of juice doesn't change. The other choice was "No, repair it first".

**Peers**
Agreed on 2026-12-24: wl-sync and wl-xcon accept the status fields and the 512-byte buffer. wl-sync logs unknown `why` words and passes them on. wl-xarcade's receiver samples every 0.1 ms and separates 18 and 30 ms with about 0.2 ms of error (its calculation), so 30/18 ms stands.

1. wl-xcon: the limits after the weighing with a + b × N (1.1).
2. **Agreed on paper on 2026-12-24 by wl-xcon and wl-sync:** `UNLOCK`, `HELLO`, the stop, `lock=` and `rx=` (4.3.1); 500 bytes as the ceiling of the line. wl-xcon also agrees to our two alerts, on a silent line and on a pump not ready for 70 s; they are our proposals, not the owner's words. **Agreed on paper by wl-xcon the same day, as it reports:** `RUN`, `SET`, `CONFIRM`; `warn=`, `fail=`, `force=`, `set=`, `new=`; the end of "run anyway" after 12 hours by its clock; locks and failed checks always complete in one line; `SET` and `CONFIRM` refused while pumping. **Agreed since, as wl-xcon reports:** rewards held while `set=` isn't what it last put in force (5.6); "possibly one dose more" with `logic` and `short` and without `current`; time marked as unproven while the encoder is run anyway. **Agreed on paper by wl-xcon on 2026-12-25, as it reports:** the words `phase`, `fill`, `short`, `logic`, `button` and `watch`; that `phase` says nothing about a dose; that `RUN` names every failed check the line shows, those in `why` first, then those in `warn`; one end time for all of them. **Agreed on paper by wl-xcon and wl-sync since, as they report; `input` and `ports` by wl-xarcade too:** these words; `watch` now also means that the second chip's step count doesn't fit or can't be read, or that the restart of the dose logic had no effect (5.4); the new warnings `switch`, `ports` and `input`; the way on when the pump is ready but its light can't be seen (interface, 8.5); what a silent line together with a dark light can mean (7.3); that a stop is repeated until `why=stop` stands (4.3.1). **Agreed on paper by wl-sync on 2026-12-25 and by wl-xcon on 2026-12-26, as they report:** `test` in `why`, the supply test at once (5.1), 1 s between two stops (4.3.1). **By wl-xcon on 2026-12-26:** the alert for repeated tests that cut doses, at the kiosk too once its reader of the status line exists (interface, 8.5); the test after a pack went or came, and its wait of at most 60 s for a pause (5.1); no reward before the `HELLO` has counted, at chair rigs and kiosks, with its condition; `rx` goes on from 9999 to 1; doses that stops gave count toward the upper limits only (4.3.1). **By wl-xarcade on 2026-12-26:** the rule for `HELLO`, the named person who may go on, and `rx`. **New, not answered yet by wl-xcon and wl-xarcade:** a `HELLO` between two stops decides when they end (4.3.1). **wl-sync reports on 2026-12-26 that nothing changes there;** its box never sends a stop. **To both:** `fail=0` for `short` and `logic`; `fw` at most 28 characters; `encoder` in `warn` with `force=0`; the smallest limits. wl-sync relies on at least 3.4 s of dark after any stop or power cut; that stays.
3. wl-sync: reran its faults with these figures, nothing worse in kind. It lengthens its button's pulse to 5.9-13.3 ms (simulated in two separate sets of runs, not measured); our limits are in 4.2.

**Bench, or first board**
1. Start torque after a night's rest (lever test). 2. Noise. 3. Pack at start. 4. Dose by weight. 5. Short against long rewards. 6. Drift without hold. 7. The drive with the damping parts taken out: does it still run (8)? 8. One sense resistor bridged with a wire: `current` at the next arming (5.1).

**Before the board is ordered** (the schematic can start now)
1. Slot measurement, then the lever test. 2. Part number 013.5000 or 013.6000: read it on the first head's label.

**Delivered with the firmware, before wl-xarcade's bench day**
- **A decoder of the fast pump's light, for wl-xarcade:** turns the light's times into doses by section 6. With test recordings: single doses, runs, a rest, a missing dose, dark after a stop, a ready light that is not a dose, light flicker. Real time, so in Rust.

**During the schematic and layout**
1. Real number of small parts against the 462 of the trial. 2. The limiter again with the real layout. 3. Ringing at the first board: measured with a disturbed current, damping fitted.

**Later, not designed now:** a weight sensor, as a revision (the owner: "Weigh sensor as a revision down the road").

## 15. What the schematic step needs
KiCad 10, one top sheet and ten sheets below it; the phase drive is one drawing used twice. Every part gets its order number, maker and DigiKey number when it is placed.

### 15.1 Sheets and blocks
| Sheet | Blocks |
|---|---|
| 0 Top | The sheets below, board-to-box ground point, mounting holes |
| 1 Packs and motor rail | Two pack inputs, LTC4414 pair, main switch, 2200 µF, reading of its voltage, supply switch, 5 mΩ with INA180, 470 µF, 24 V clamp, bleeder, rail voltage reading |
| 2 Small rails | 9 V, two 5 V (chips; ports), and two 3.3 V, one for each chip, each with test point. 9 and 5 V branch off before the supply switch; both 3.3 V are made from the chips' 5 V |
| 3 Phase drive (A and B) | Driver with 47 Ω, 1 µF, 18 V zener and **10 kΩ at each input**; bridge with 12 V zeners; damping; terminals for 1 Ω and coil; 5 A fuse in its holder; pass transistor; limiter; sense resistors; start/run offset; hold transistor BSS138; 1 kΩ and BAT54 to the TLV9001 |
| 4 Both must agree | One AND gate per phase, one for the light, one as 5 V driver of the start/run offset for both phases; the transistor of the supply switch |
| 5 FPGA | Its own 3.3 V buffer, 25 MHz clock, programming plug, both permissions and the number line behind their dividers (3.1.1), 10 kΩ ahead of the inputs for the three buttons, the request and the fourth fiber (3.1.1), restart, the fourth fiber's input, spare pins |
| 6 Microcontroller | Its own 3.3 V buffer, 8 MHz clock, FRAM, analog inputs behind their dividers, the ports' 5 V at PA4 behind 47 and 2.2 kΩ, both "run" inputs and the light behind 68 kΩ each (3.1.1), the number line and restart (out, through a BSS138), the pin of the fourth fiber's input, programming plug |
| 7 Fibers, on the ports' own 5 V | Request in, light out, status out, the fourth fiber in with its link (7.3). **Has to show:** with the chips' 5 V gone and the ports' there, light and status stay dark; the transmitters' transistors bear the ports' rail missing; with 16.8 V on that rail a broken driver can't keep the light on, and **a BSS138 in the line, its gate at the FPGA's 3.3 V,** keeps a broken receiver from putting it on the lines of both chips. Not a resistor with a diode: that would lift the 3.3 V |
| 8 Encoder and buttons | Encoder plug and buffer, PRIME, PURGE, latching PURGE, CLEAR, power button; 1 kΩ pull-ups at the first three; in each button's line, and the float's, an SM05, 100 Ω and a BSS138 as on sheet 7 |
| 9 Sensors | Float and temperature |
| 10 Speaker | Knob, op-amp, sounder, clamps (3.7) |

### 15.2 Order of work, and the test that closes each block
| # | Work | Closed when |
|---|---|---|
| 1 | Symbols and footprints: all pins of all chips and power transistors against the sheets | A second reading of every pin table agrees. Placeholders of the placement trial replaced |
| 2 | Signal list: name, from, to, level, state when blank or without supply. Pin plan of FPGA and microcontroller | Every signal between 9 V, 5 V, both 3.3 V and rail has a safe state for "one supply missing" |
| 3 | Sheets 1 and 2 | Simulated: switch-on current, rail fall 118-552 ms healthy and under 60 ms at 0.1 A, one pack pulled out. Voltage limits listed at 16.8 V |
| 4 | Sheet 3 | Netlist from KiCad simulated with the makers' models: currents within 0.1 A of 3.4; phase margin at least 60° up to 1.4 times the pass transistor's capacitance, at least 45° at twice; leg test 0.00 A healthy, above 2 A shorted; 9 V first: gate below 2 V; heat per part |
| 5 | Sheet 4 | Truth table: motor on only if both chips say yes, for each single supply missing, too high, and each chip blank or stuck |
| 6 | Sheets 5 and 6 | The FPGA's pin file and the microcontroller's pin map made from the schematic, not by hand. Blank chips: pass gates low, light off |
| 7 | Sheets 7 to 10 | Fiber current and levels; each outside wire shorted to 0 V, 5 V, the box and its neighbour, on paper; each 5 V missing alone (15.1); speaker plug far from the PRIME plug |
| 8 | Top sheet, KiCad's electrical check | No error, each warning explained. Every row of section 8 traced to a net. Part count against the 462 of the trial |
| 9 | Independent review of the schematic | No serious finding open. Then the parts list with stock, then the placement |

- **Work that can run beside it:** the FPGA's logic with the proofs of 4.4, and the microcontroller's code. Both need only the signal list (2).
- **Needs the pump head first:** nothing in the schematic. The lever test can only change the start current (one resistor), the ramp (a setting) or, above 0.48 N·m, the motor. So the board isn't *ordered* before the test.
