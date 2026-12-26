# Fast pump: schematic plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a complete, reviewed KiCad schematic of the fast reward pump, and what runs beside it: the FPGA's logic, the
microcontroller's code and the light decoder for wl-xarcade.

**Spec:** [`../specs/2026-12-24-wl-xreward-fast-design.md`](../specs/2026-12-24-wl-xreward-fast-design.md). This plan is its section 15 as separate
tasks. "(3.2)" means a section of it. **Interface:** [`../../fast-interface.md`](../../fast-interface.md).

**Status, 2026-12-25:** on paper only. Task 1 is done (symbols, footprints, pin table), and the first half of task 2 (the signal list and its rules). Next: the pin plans.
**Changed on 2026-12-24 after the owner's principle** (top of the specification): no hardware cut-offs, timers or latch; two 3.3 V regulators; the checks moved to task M1. Task 1's parts table has followed.

## Rules

1. **No circuit board is ordered before both are true:** the lever test (task P2) is done and its result fits the table in 3.5; and
   the owner has agreed to a firm price. The owner places or approves every order.
2. Nothing of this pump is used with an animal before the welfare review ([`../../animal-welfare-review-fast.md`](../../animal-welfare-review-fast.md)) is finished and signed.
3. The spec is the source. If a task shows that it is wrong, change the spec first, in the same commit, and say why.
4. A change that a peer can see (light, requests, status line) goes to that project first.
5. Every closing test is also shown to **fail** on a planted fault. Record both results.
6. The makers' sheets and model files stay outside the repository. Lab standard for the board: PCBWay, 5 boards, 1 assembled.
7. The slow design's files in `hardware/juicer/` and its generators are not changed.
8. New files go to `hardware/fast/`: schematic in `kicad/`, its generators in `gen/`, logic in `fpga/`. The firmware goes to `firmware/fast/`.

## Order

| Group | Tasks | May run side by side | Waits for |
|---|---|---|---|
| A | 1, 2 | Yes, but the pin plan of 2 waits for the pin table of 1 | nothing |
| B | 3, 4, 5, 6, 7 | Yes | 1 and 2 |
| C | 8, then 9, then 10 | No | all of B |
| D | F1, M1 | Yes, also beside B and C | 2 |
| E | X1, X2 | Yes, beside everything | nothing; X2's order waits for the owner's confirmation of the stop |
| P | P1, then P2 | Beside everything | **the first pump head in the lab** |
| Later | J1 | - | F1, M1 **and an assembled board:** task 10, P2, the routing, the owner's yes to the price |

**Which tasks need the pump head first?** Only P1 and P2, and everything that is *ordered*: the shaft parts after P1, the board after P2. **No schematic task needs it.**
The lever test can change one resistor (start current), one setting (ramp) or, above 0.48 N·m, the motor (3.5).

## Group A

### Task 1: Symbols and footprints. Done, 2026-12-25
- **Out:** [`hardware/fast/kicad/`](../../../hardware/fast/kicad/README.md): 56 parts with symbol, footprint, maker, order number and DigiKey number; the table of all pins, each with the page of the sheet; the list of the sheets, which stay outside the repository.
- [x] Make the pin table from the sheets.
- [x] Make symbols and footprints; replace the trial's placeholders.
- [x] Have a second reader make the pin table again without seeing the first. **Every part was read twice, independently, and both readings agree on every pin.** The sense resistor WSR5R1000FEA, new since 2026-12-25, was read a second time in the review of sheet 3.
- [x] Follow the rewrite of 2026-12-24: the parts without a use are gone, among them the button B3F-1002 and the 3-pin header. One SN74AHCT14 stays, as the encoder's filter.
- **Closed:** both tables agree; no placeholder is left; the placement trial with the real footprints shows no overlap (9.4). `gen/check_parts.py --plant` finds its 21 planted faults.
- **Still true:** the fuse holder is Keystone 3557-2, **not the similar 3568, which takes only the smaller Mini fuses.** SQM120P04-04L is there three or four times on purpose, the main switch among them (3.1). STM32G081RBT6 is bought at Farnell; DigiKey has none.

### Task 2: Signal list and pin plan
- **In:** spec sections 3, 4.3, 5, 7; for the pin plans also the pin table of task 1 and the makers' sheets.
- **Out:** one list: name, from, to, level, state when the chip is blank, state when a supply is missing. Pin plans of the FPGA and the microcontroller.
- [x] List every signal that crosses a sheet: `hardware/fast/signals.csv`, checked by `hardware/fast/gen/check_signals.py`.
- [x] Give each a safe state for 9 V, 5 V, each chip's 3.3 V and the motor rail missing, one at a time. On paper; the rules are in the specification, 3.1.1 and 4.2.
- [x] **Before the pin plan: agree with wl-xcon and wl-sync on the fourth fiber** (4.3.1). `UNLOCK`, the stop and `HELLO` agreed on paper on 2026-12-24; `RUN`, `SET` and `CONFIRM` too, by wl-xcon (same wire, no change for the pins). The owner's yes to the stop and its lock is reported by wl-sync; **confirm it with the owner before anything is ordered.** The port is planned as fitted.
- [x] Compare the signal list with the pin table by script: `hardware/fast/gen/check_pins.py`. Every chip pin that a signal names exists, with a fitting type, and there are enough of each kind. It found that the gate for the start/run offset has to be on sheet 4: `START_5V` is new.
- [x] **The microcontroller counts the commanded steps itself** (5.1): `LEG_A1` and `LEG_B1` at TIM3 in encoder mode, 43 of 59 pins. Shown by `hardware/fast/sim/step_count.py`. Levels, load on the FPGA, a resistor of its own for each line, the legs at rest, `ALIGN` and the leg test are answered in 5.1. Commanded steps only; nothing is measured.
- [x] **The pin plans:** `hardware/fast/pins-microcontroller.csv` and `pins-fpga.csv`; the reasons are in `hardware/fast/signals.md`. `check_pins.py --selftest` checks them against the signal list, the pin table and the rules, and finds 65 planted faults. It also calculates the pin voltages of one chip when the other one's 3.3 V rises to 5 V (specification, 3.1.1).
- [x] Read the alternate functions a second time, independently: both readings agree (2026-12-25).
- [x] The fourth fiber is at a serial receive pin of the microcontroller, PC0, and at an ordinary input of the FPGA. The number line is planned.
- [x] The FPGA maker's guide read for the kept pins (specification, 4.3), and RM0444 for the boot pin and for copying the step count (5.1, 5.7), 2026-12-25.
- **Closed when:** every signal between 9 V, 5 V, both 3.3 V and rail has a safe state for "one supply missing"; the pins fit the 64-pin microcontroller (43 counted, 59 usable). **Closed on paper, 2026-12-25,** but for the two readings above.

## Group B

### Task 3: Packs, motor rail, small rails (sheets 1 and 2)
- **In:** tasks 1, 2; sections 3.1, 5.1 (rail fall), 7.
- **Out:** two sheets; simulation of switch-on and rail fall.
- [x] Draw sheet 1: pack inputs, LTC4414 pair, main switch with the power button, 2200 µF and its reading, supply switch, 5 mΩ with INA180, 470 µF, clamp, bleeder, reading.
- [x] Draw sheet 2: 9 V, 5 V and two 3.3 V, one for each chip, each with a test point. 9 and 5 V branch off before the supply switch; both 3.3 V are made from 5 V. Check that no 3.3 V stands above 5 V by more than its regulator allows while all fall.
- [x] Show that the motor rail is up within 10 ms of the motor permission, within the parts' limits (4.2).
- [x] Read the real load on the small rails.
- [x] **One regulator passing its input on:** list what each part on 5 V, and on each 3.3 V, sees then, and what the 1 kΩ between the chips let through (7.2).
- [x] Main switch bridged: what stays on? That is the text of the staff step "take the packs off".
- **Closed when, simulated:** switch-on current within the parts' limits; rail to half in 118-552 ms healthy, and under 60 ms with a leak of 0.1 A; one pack pulled out without a reset. The voltage on every part at 16.8 V is listed against its limit.

### Task 4: Phase drive (sheet 3, used twice)
- **In:** tasks 1, 2; sections 3.2 to 3.6; the makers' models from outside the repository; `hardware/fast/sim/limiter*.py`, `leg_test.py`.
- **Out:** one sheet, placed twice; the simulation run on the netlist that KiCad exports.
- [x] Draw the sheet, with **the 5 A phase fuse in its holder between low-side bridge and the 1 Ω's terminal,** 10 kΩ at each driver input, all 12 V clamps, the damping parts, and BSS138 as hold transistor.
- [x] **Insulate the tab of the IRLZ44N on the bracket: it is the drain,** as with the IXTH75N10L2.
- [x] Choose the start/run offset resistor with the diode's drop included.
- [x] Run the corners of 3.4 on the exported netlist, **with the fuse's 18 to 26 mΩ and the holder's leads.** Start current above 3.9 A: choose the fuse again (7.1).
- [x] **A fuse contact that opens and closes again** while the motor runs, at 2.7 A and at the start current: once, and bouncing for 5 ms. The voltage at the coil, the pass transistor and the clamps stays within their limits; the sense resistors carry more than 6.0 A for at most 5 µs in all, and the microcontroller sees less than 6.0 A. Also 0.1 Ω in the contact at 10.5 V.
  - Changed 2026-12-25 from "below 6.0 A": that is the level at which the firmware stops the pump. The sense resistors carry up to 7.5 A for less than 1 µs in all, the microcontroller sees 3.3 A, and every part stays within its limits (`hardware/fast/kicad/phase.md`).
- [x] Pass transistor shorted, legs held apart, 10.5 to 16.8 V: current through fuse, 1 Ω and sense resistors against 7.1. **What the sense resistors bear for 50 s at 8.8 W: their sheet gives no figure, so measure or calculate it.**
- [x] Current of each phase, cold, at the start: below the firmware's 6.0 A with tolerances, so that a healthy pump never stops for it (5.1).
- **Closed when:** currents within 0.1 A of 3.4; phase margin at least 60° up to 1.4 times the pass transistor's capacitance and at least 45° at twice (that factor is a guess, because there is no maker's model); leg test 0.00 A healthy and above 2 A with a shorted pass transistor; with 9 V up first the pass gate stays below 2 V; heat of each part listed.

### Task 5: Both must agree (sheet 4)
- **In:** tasks 1, 2; sections 3.2, 7.
- **Out:** one small sheet; truth table.
- [x] Draw one AND gate per phase ("run" and motor permission), one for the light, the fourth as 5 V driver of the start/run offset, and the transistor of the supply switch. **No timer, no comparator, no latch: the owner decided so.**
- [x] Check each 10 kΩ of 3.1.1 against its driver and its filter.
- [x] **The supply switch's transistor stays surely off at 60 °C** (3.1.1): no bipolar transistor. A BSS138 behind 3.3 and 10 kΩ; with them the line reaches at most 0.55 V, the transistor's gate 0.42 V.
- [x] Write the truth table: each chip blank, in reset, unpowered, stuck high; each supply missing; each 3.3 V at 5 V.
- **Closed when:** in every line where only one chip says yes, no current flows in the motor; what happens with 5 V at 16.8 V is written down as it is, not as safe.

### Task 6: FPGA and microcontroller (sheets 5 and 6)
- **In:** tasks 1, 2; sections 2, 4.3, 5.
- **Out:** two sheets; the FPGA's pin file and the microcontroller's pin map, **made from the schematic by a script**.
- [x] Draw both sheets, each chip with its own 3.3 V, buffer and crystal clock; the restart line from the microcontroller to PROGRAMN; programming plugs inside only.
- [x] The two permissions: 33 kΩ, 1 %, and BAT54 close to the FPGA's pins 40 and 42; 10 kΩ to ground at the microcontroller's pins 48 and 56, besides those on sheet 4.
- [x] **68 kΩ at the microcontroller's pins 14, 15 and 43** (`RUN_A`, `RUN_B`, `LIGHT`), each on its own branch: this chip can't give the FPGA's yes (3.1.1). 10 kΩ up at INITN.
- [x] **`PULLMODE=NONE` at the FPGA's inputs** in its pin file, above all at the two permissions; else the pump never starts (3.1.1).
- [x] **Check the directions of the programming plug by hand,** line by line against the sheet: TMS, TCK, TDI into the FPGA, TDO out of it. KiCad doesn't notice a swapped JTAG line, because these four pins are also ordinary ports and stand as bidirectional in the symbol.
- [x] **The restart after every start of the microcontroller** (specification, 4.3): nothing new on the sheet. Check that a restart line that is cut or held low can't turn the motor.
- [x] Write the script that makes both pin files.
- [x] 10 kΩ, not 1, at the FPGA ahead of `REQ`, `FOURTH` and the three buttons (3.1.1).
- **Closed when:** the two files match the plan of task 2; with blank chips the pass gates are low and the light is off; no wire lets the microcontroller program the FPGA; pulling PROGRAMN low can only make it load its own flash again.

### Task 7: Fibers, encoder, buttons, sensors, speaker (sheets 7 to 10)
- **In:** tasks 1, 2; sections 3.7, 4.2 (request filter), 9.3; the interface.
- **Out:** four sheets; a table of every outside wire shorted.
- [x] **Before the fiber sheet:** the fourth fiber's message is agreed on paper (task 2), and it is fitted.
- [x] Draw the sheets. The fourth fiber's receiver is fitted, **with a link in its output that staff can pull (7.3)**; without a fiber, or without the part, it must read dark: no stop, no unlock. Pull-up by the rule for receivers in `docs/fiber-interface-draft.md`, 2.2.
- [x] **The ports have their own 5 V, `+5V_PORTS`** (specification, 3.1, 15.1). Show: with +5V gone and +5V_PORTS there, light and status stay dark; the transmitters' transistors bear 5 V at the gate while +5V_PORTS is missing; with 16.8 V on +5V_PORTS a broken driver can't keep the light on. **A BSS138 in the request line and in the fourth line, its gate at the FPGA's 3.3 V,** so that a broken receiver can't put 16.8 V on both chips: at most 3.75 V at the FPGA; drawn, 3.4 V. Not a resistor with a diode: its current would lift the 3.3 V.
- [ ] What a receiver reads while +5V_PORTS is missing, rises and falls: its sheet says nothing below 4.75 V, so on the first board (specification, 12).
- [x] **To decide with sheet 8:** 1 kΩ instead of 2 as pull-up of PRIME and both PURGE lines, as the eleventh review suggests. A broken FPGA then leaves about 2.7 V at the microcontroller instead of 2.47; 3 mA flow while a button is pressed. **Decided 2026-12-25: 1 kΩ;** `PRIME` keeps 2.71 V, 2.45 V needed.
- [x] Give the encoder's and the temperature sensor's plug each its own series resistor or limiter, so that a short there doesn't pull 5 V down.
- [x] For each wire that leaves the box: short to 0 V, 5 V, the box and its neighbour, on paper.
- **Closed when:** light level and current are inside the makers' limits at both ends; each 5 V missing alone is dark and gives no request; no short harms a part or gives more than section 8 allows; the speaker's plug is far from PRIME's.

## Group C

### Task 8: Top sheet and electrical check
- **In:** tasks 3 to 7.
- **Out:** the complete schematic, its netlist, the parts list.
- [x] Join the sheets: ground point, mounting holes.
- [x] Run KiCad's electrical check.
- [x] Trace every row of section 8 to a net and a part.
- **Closed when:** no error, each warning explained; every row of section 8 traced; part count compared with the 462 of the trial (1,299 pads, 47 % of the area; 9.4).

### Task 9: Independent review
- **In:** task 8, the spec, the makers' sheets. The reviewer didn't draw any sheet.
- **Out:** findings, each settled.
- [ ] Review; fix; review the fixes.
- **Closed when:** no serious finding is open.

### Task 10: Parts list, placement, firm price
- **In:** task 9; section 13; `hardware/fast/placement/`.
- **Out:** parts list with stock; the placement with the real parts; a quote.
- [x] Check the stock of every part; name a second source for motor, buffer capacitor, box and knob, which were low on 2026-12-24.
- [x] Repeat the placement with the real part count and the fourth fiber port at X 142; add that port to the floor plan. (`hardware/fast/kicad/parts-list.md`. The motor has no second source.)
- [ ] Get a firm price for board, assembly and machined parts and **put it to the owner.** The spec's estimate, about €1,350, is already about €40 above what the owner agreed to.
- [ ] **Confirm the price again after P2:** the lever test can change the motor or the pack.
- **Closed when:** the placement has no overlap, also in KiCad's check; the owner has answered on the price. **The board is still not ordered before P2.** Routing gets its own plan.

### Task 11: The lab's board protocol, before the layout
**The rules are in wl-pcbr, `docs/board-protocol.md`, at commit ede3130;** they aren't copied here. If that page moves on, compare it and change the commit here.
- **In:** task 10, the netlist, `hardware/fast/kicad/bom.csv`, `power.md`, `phase.md`.
- **Out:** a report for each gate, with what was checked by hand and how.
- [ ] **Check A for every order code,** now and again on the day of the order. The motor has no second source: the owner is told before the order.
- [ ] **The limits for check E are declared before the layout** (its gate 1): for each supply net and its return the currents that can run together, the lowest voltage at each load, the allowed heating of the copper, the air in the box. **Faults below the fuse's current are among them:** the soft short of 1 to 3 Ω at the motor rail (specification, 5.1 and 8), with its watts, what ends it, and how long: 72 s by calculation if the check sees it, about 12 minutes if it doesn't.
- [ ] **Check B, the rough wiring trial, while all parts can still move.**
- [ ] After the layout: gate 6 with check E on the finished copper, then gate 7. Rules C and D hold during the routing.
- [ ] At every gate a separate reviewer, and a planted fault for each new check.
- **Closed when:** A passes, E's limits are written down, B passes. Gates 6 and 7 belong to the plan for the routing, which refers to the same page.

## Group P: needs the pump head

### Task P1: Measure the slot
- **Needs first: the pump head.**
- **In:** the head; [`lever-test.pdf`](../../../hardware/fast/mech/lever-test.pdf); section 9.1.
- **Out:** depth and width of the slot; the part number on the label (013.5000 or 013.6000).
- [ ] Measure, minutes of work by a person in the lab.
- [ ] Compare with the tongue in `hardware/fast/mech/shaft_parts.py`; correct the solids if needed.
- **Closed when:** the tongue's tip, 7.7 to 8.8 mm from the head's seat with all tolerances, fits the measured slot. Then the owner is asked about ordering the test set and the block; **the adapter only after the test rod has fitted the slot.**

### Task P2: Lever test
- **Needs first: the pump head, the tube and the test set.**
- **In:** P1; the measuring guide.
- **Out:** highest starting torque, also after a night with the tube clamped; highest slow turning torque.
- [ ] **When the tube arrives: is its size printed on it, and can it be read?** The owner's protection against a wrong tube rests on that. If not, tell the owner and agree on another sure sign.
- [ ] Measure as the guide says.
- [ ] Read the settings from the two tables in 3.5.
- **Closed when:** both values are in the tables. **0.38 to 0.48 N·m to start: stop and ask the owner;** it needs a pack with 12 A published, and none from a named maker was found. Above 0.48 N·m to start, or 0.28 N·m turning: **stop, no board is ordered,** and the motor or tube is looked at again.

## Later tasks

### Task F1: FPGA logic
- **In:** task 2; section 4, all of it.
- **Out:** the logic, its proofs, a simulation against models of the motor, the encoder and the peers.
- [ ] Write the logic of 4.1 to 4.3.
- [ ] Prove the 27 properties of 4.4.
- [ ] **For the step count of the microcontroller (5.1):** the first step comes at least 50 µs after "run"; `LEG_A1` and `LEG_B1` never change in the same clock while "run" is on. **The states of both phases are registers in Gray code, one of which changes for each step,** not a counter with a decoder behind it. After a movement the legs come back as they left, unless a dose starts after drift; "run" falls by itself only when the last step is at least 10 ms old. One planted fault for each.
- [ ] **The two permissions (properties 15 and 24):** hysteresis large; lows of 9 µs do nothing, however often, and lows of 11 µs stop. **Planted faults:** no filter; a filter that adds up separate dips; a filter of 100 µs.
- [ ] Break the logic on purpose once per property.
- [ ] **The pin file `hardware/fast/pins/fpga.lpf`, before the first build:**
  - Add the clock: 25 MHz at `CLOCK`. Without it Lattice's software doesn't check the timing against our clock.
  - **All names are read in Lattice's guides** (`hardware/fast/kicad/chips.md`). At NUMBER, PERM_READY and PERM_MOTOR the clamp is called `PCI`, because the bottom edge doesn't know `ON`; at the other inputs it is `ON`. The file hasn't been through Lattice's software yet.
  - **At every build a script compares Lattice's pin report with the file, line by line:** pin, name, pull, clamp, hysteresis, voltage, and SDM_PORT. A name the software doesn't accept may only give a message and fall back to the pull-down [A]. Then the permissions never read high and the request reads light for ever: safe, but a useless pump. **Planted faults:** a wrong word for each setting; a signal name in other letters than in the logic. The build fails.
- [ ] **PRIME and PURGE with a length of 0 (property 27):** the wire closes every 1 to 5 s for an hour while doses are requested. No dose is cancelled, the light never goes dark for it, and the four totals are the same as without the wire. **A button held when the length stops being 0** (PURGE latched in, PRIME stuck; after CLEAR, and at a start before the first frame) starts nothing until it was let go for 1 s; compare with `hardware/fast/sim/buttons.py`. **Planted faults:** a press of length 0 still goes through `MANUAL`; the button counts as released while the length is 0.
- **Closed when:** all 27 are proven, and each proof fails on its broken version; the simulated light times lie in the "Specified" column of section 6 for `q250`. A reward of 17 is among the cases. **Only `q250` is supported with the kiosk and the chair rig.** Light times and pacing for `q200` and `q250s50` can be made here; each needs the peers' agreement and its own calibration before it may be used.

### Task M1: Microcontroller code
- **In:** task 2; section 5; the interface, sections 4 and 5.
- **Out:** the code; tests on the computer, with the FPGA's logic simulated beside it.
- [ ] Write checks, locks, new tries, "run anyway", limits, memory, status line, tone.
- [ ] **Too much current:** the converter's own limit stops the movement within 0.6 ms after the reading has passed 6.0 A. The reading is 0.327 V per ampere up to about 8 A and lags the current by 0.55 ms, so a current of 8 A is stopped after about 1.2 ms, one of 6.5 A after about 1.7 ms [C, from 2.5 A]. The filling of the 470 µF and of the 2200 µF after a bouncing plug isn't too much current: ignore it while no phase carries current. **Planted fault:** the check runs only in the loop, and a slow pass hides it.
- [ ] **Each chip watching the other (4.3):** each one frozen, reset, blank, and hanging with its outputs high, in a dose, in PRIME and at rest; the FPGA restarted through PROGRAMN. The pump comes back by itself. **The program stopped while the serial hardware goes on sending:** the FPGA stops within 0.6 s. The watch's own test at the start (the same count for 0.6 s) fails: `watch`, no lock, and no `logic` during it. **The restart is pulled 10 ms after the FPGA's 3.3 V has come into its window,** also when it rises slowly or late. **Planted faults:** the restart pulled without that pause; frames without a count; an FPGA that doesn't look at the count, which the start test must find; a count made in an interrupt instead of by the pass that finished all checks; a watchdog served in an interrupt.
- [ ] **The five lines with pull-ups at the FPGA's 3.3 V (5.1):** that supply cut for 0.01 to 10 s, in a dose and at rest, also with `supply` run anyway: no lock, and the pump comes back by itself. A stop light that begins before, during or after the cut and lasts: the pump stays dark, and locks 2 s after the heartbeat is back. One that ends during the cut: no lock. A button held through the cut starts nothing. **Planted faults:** the lines are believed when `supply` is run anyway; light at the return counts as "not yet at rest" and is ignored.
- [ ] **The restart after every own start (4.3):** by watchdog, brown-out and power; in a dose, in PRIME, with a full queue, with a pulse under way, with the FRAM record half written. No dose is given or counted twice, the totals add up, no lock. The FPGA's 3.3 V alone sagging to 2 V: restarted once; the same with `supply` run anyway: not. The restart line cut: `watch`, and the pump goes on. PURGE held at switch-on for 7 s clears a lock; a stop light at the start keeps the pump dark. **Planted faults:** the restart before the totals are stored; a restart at each pass while the reading is wrong, or more often than the new tries of 5.2; **the first frame taken although it shows an open dose or a queue; totals taken from an FPGA with spoilt contents (one lower than stored, one 21 higher, refusals beyond what `up` allows); the open dose booked by both chips;** the smaller number for the minute; PURGE at switch-on ignored; the brown-out reset off.
- [ ] **Rail current against the phases (5.1):** readings from `hardware/fast/sim/sense_short.py`, healthy with every error at its largest: never `current`, also at arming, with a pack exchanged in a movement and while braking. One sense resistor bridged: `current` in `ALIGN`. One open: `phase` only. A dose cut off by it is `unknown` and counted once. **Planted fault:** a limit of 50 % in `ALIGN`.
- [ ] **The motor rail at arming (5.1):** rising in 3 to 10 ms, with packs exchanged and bouncing meanwhile, 10.5 to 16.8 V, both dividers wrong by 0.5 V in all: no `supply`. The supply switch never closing: `supply`, no `ALIGN`, and neither `phase` nor `encoder`. **Planted fault:** the reading taken 1 ms after the permission.
- [ ] **The motor rail shorted (5.1, 5.5),** with the readings of `hardware/fast/sim/power.py`: 1 mΩ to 3 Ω, one and two packs, full and weak, at arming, at rest and in a movement. A hard short is cut within 0.1 ms after 10 A. Half in less than 10 ms twice: `short`, and "run anyway" is refused; the short taken away: ready again by itself. **The current reading alone wrong (twice too high; 15 A for good from the first sample, before the permission; 15 A for good only once the rail is on; stuck):** `current`, and with "run anyway" the pump gives its doses, with at most one forced test in 10 minutes and one after a pack went or came. **The growing permissions while `current` is run anyway (5.1):** VBUS_SENSE caught every 0.1 ms through the pause, during each one and up to 4 ms after it, the sag as the mean of three readings; every case of `power.py feel` and `loose` with its verdict; three signs of a short, something else, a sign: not `short`; 20 put off: `supply`; none of these for all 25: `supply`, and the switch stays open. **The same with `supply` run anyway:** the test comes again at every arming, and the switch closes only after a healthy verdict, also with a real short behind a contact that never rests. No arming for 10 minutes while `current` is run anyway: one in the next pause of 10 s, or after 60 s of waiting (below). **Planted faults:** the cut in the loop instead of the interrupt; run anyway passes over the cut before a fall was timed; the sag of the 2200 µF not looked at; the first permission 1.6 ms long; no look over the pause; a late sag counts; one sign is enough; no end after 20 put off; **the switch closes without a healthy verdict because `supply` is run anyway;** one fast fall is enough; the forced test without its 10 minutes.
- [ ] **A must before the first animal [O]: the voltage against the heat of a soft short (5.1, 8).** The rule of 5.1, simulated in `hardware/fast/sim/power.py`, cases `sag`, `runs`, `packoff`, `packon` and `packlost`. Shorts of 1 to 3 Ω, sudden, while `current` is run anyway, with rare doses, with many, and in turns: found within 5.3 s, counted from the end of a movement; in runs, PRIME and PURGE within the times of the tables in 5.1, the calculated ones included (doses 140 ms apart, then PRIME and PURGE); and the permission goes first. A healthy pump for hours: no alarm. After a healthy fall none for 60 s. **`why=test` in the dark; the cut dose is `unknown`, the waiting ones `cancelled`, the totals add up; no `miss`, also after two in a row, and no `encoder`.** **A pack taken off and a pack put on,** at rest, in a dose and in a run, 0.05 to 1 V apart: no alarm; readings, reference and usual sag start afresh; one test, by the rule below. The same with a short that is already there: found by that test. **Measured on the first pump, before any animal:** the noise, at rest and while the motor turns; the drift; the packs' recovery; the power of a dose, and of long runs and PRIME against it. All that is assumed so far. Then a real short. **If they are worse than assumed, the rule is simulated again.** **Planted faults:** the reference follows down without a limit; the mark without the sag of the pump's own doses; readings taken straight after a movement; the pack readings not looked at; no test after a pack went.
- [ ] **When a test that is due begins (5.1),** against `power.py`, `regular`, `packon`, `packlost`: in the first pause of 10 s; after 60 s in the next 90 ms with nothing turning, waiting or asked for. Requests that never pause for 10 s, up to the minute limit, also 270 doses 0.12 to 0.17 s apart and a PRIME after them: begun within 125 s. A reward at 70.8 ms from pulse to pulse, the rest after 16 doses included, is never cut. **Planted faults:** no end to the wait; an empty queue alone is enough; 200 ms instead of 90.
- [ ] **Before the first animal: wl-xcon's alert for repeated tests is provoked and seen** (interface, 8.5; agreed on paper by wl-xcon on 2026-12-26). It comes when more than three times within an hour `why=test` came together with a rise of `unknown`. **Only tests that cut a dose count:** a healthy pump can reach six tests an hour, all in pauses, and they must not raise it. *Why:* a false alarm of the check can come once a minute, and each can book one dose as `unknown`, which counts as given without any `miss`. Over 12 hours that could be up to about 47 mL on paper that the animal didn't get [the reviewer's calculation].
- [ ] **A pack put on, lost to a short, or with a contact that comes and goes,** against the cases `packon` and `packlost` of `power.py`: one test for a pack that bounces, at most one in 10 minutes because of packs, and a further change isn't forgotten. **Planted fault:** without that limit a loose contact keeps the pump dark.
- [ ] **A prepared option: read each dose of a run too** (5.1; `hardware/fast/kicad/power.md`). Decided after the noise with the motor turning and the power of long runs are measured on the first pump, not before.
- [ ] **A power switch half on (5.1):** 0.8 and 1.2 V across each switch, in movements of 40 and 400 ms; packs exchanged and bouncing in a movement: no false `switch`. **Rail against phases:** with "run" off, in the first 10 ms of `ALIGN`, and with both phases near 0, offsets at their largest: no `current`. The motor rail at 0 to 11 V without a permission: no lock, no warning. **Planted fault:** a limit of 3.8 V.
- [ ] **The fiber ports' 5 V (3.1, 5.1),** compared with `hardware/fast/sim/ports_supply.py`: sags to every depth, single and in rows, at rest, in a dose, in PRIME, in `DARK` and `QUIET`, with the receiver that reads light all the time or flickers: light that begins 0 to 49 ms after a return included: "ready" gone within 2.8 ms, no dose, no `input`; ready again by itself about 5 s after; `ports` stands afterwards, also after a power cut; a cut dose is `cuts`. **The reading at 0 V, from the start or later, or jumping cleanly between 0 V and good, with the pump healthy: every dose is given.** Stuck in between: `supply`, and "run anyway" works. A healthy 4.80 V read 3.1 % low, and 5.2 % low without the calibration: nothing. A calibration of 7.1 %: refused, the old one stays. **The interrupts (3.1), measured with every other job at its busiest:** the reading judged at most 0.1 ms late, interrupts never off longer, no write to the chip's flash while ready, no reading left out, also at the end of "run". **Planted faults:** those of the simulation; judged at the pass instead of the interrupt; interrupts off for 0.5 ms; a write to the flash while ready; the limit of 4.6 V without calibration.
- [ ] **The ports' 5 V far too high (5.1):** 6 to 20 V three times in a row: light and status dark within 100 ms, not ready, until it reads less; then as after a sag. Above 20 V: only the warning, every dose is given. A healthy 5.25 V read 10 % high: nothing. **Planted faults:** only a warning; dark above 20 V too; one reading is enough.
- [ ] **Never ready (5.1):** one permission or `READY` cut: `logic` after 8 s, no motor, new tries at growing intervals; cured in between: ready by itself. Request pulses late in the quiet second, twice; the dark after PRIME; a sender that never pauses, a held button, `history`, `hot`: never `logic`. **The microcontroller's 8 MHz taken away, at rest and in a dose:** `clock`, and "run anyway" gives every dose. **On the first board:** what the request line does with both pull-ups lifted.
- [ ] **Requests that nobody answers (5.1):** the FPGA's request input open, with the microcontroller's own pin working: `input` after the third pulse, no stop, no lock. No warning for requests refused in every state (dark, `STOPPED`, `LIMIT`, `MANUAL`, full minute, full queue), at 70 ms pacing over 255 doses, for pulses of 2.9 to 3.1 ms, during a restart of either chip, or with the ports' 5 V going and coming. **Planted faults:** only accepted requests counted; judged on an old frame.
- [ ] **A stuck line still shows (5.1):** each of the five lines never at rest after a start: `button`, `quiet` or `stop`, never a dark pump without a word. A leg line that chatters without end: five tries, `watch`, no stop, and the watchdog doesn't act.
- [ ] PC13: TAMP1E and the RTC output stay off.
- [ ] **The check of the "run" lines (5.1),** with and without the encoder, compared with `hardware/fast/sim/run_watch.py`: the FPGA steps with nothing asked; a dose, PRIME, `ALIGN` that doesn't end; **bursts of 1 to 50 ms with pauses of 1 to 50 ms, at rest and between doses;** doses 1 to 40 steps too long; the motor turning on for up to 50 ms after a dose; every healthy pattern of section 6, missing doses included; **a stiff pump with every dose confirmed 5 to 30 ms late, never stopped while the encoder works;** `ALIGN`, buttons and the test of property 24 give no false alarm. **Measure the time from confirmation to standstill,** then choose the 50 ms again (with 30, single doses 60 to 72 % too large would go unseen, instead of about 100). **`ALIGN`: allowed once at each arming, for at most 100 ms** (5.1): after a start, a new try, an unlock, PRIME, PURGE and a held line; slow frames; a second one and a longer one are found. **Planted faults:** no comparison with the accepted doses; no rule for coming on; `ALIGN` known only from the FPGA's frame; `ALIGN` allowed only after a new `ready`; no longest time for it; late confirmed doses add up; the check only in the loop; 20 ms instead of 50.
- [ ] **The count of the commanded steps (5.1),** compared with `hardware/fast/sim/step_count.py`: exact over thousands of movements with the legs going high and back between them; 1 to 40 and 300 steps too many, single and in rows; a dose that ends without braking; each line stuck high, stuck low, open, and both on one phase; noise on one line; the encoder working, failed, and correcting drift. **Show that the timers copy the count at the edges of "run" without the program,** also while the program is busy. **Both phases at once,** at 100 to 1,200 rpm. **A dying encoder and a blocked tube:** the count goes on deciding. A dose of 47 steps after drift: no `watch`. A dose backwards. Cancelled and cut-off doses, then extra steps. `watch`, then restarts and "run anyway": 100 doses that fit. Planted faults: the program reads it instead; the end read after the legs have gone high; missing doses compared with the shaft; cancelled doses not taken off.
- [ ] **Guards and readings (5.1, 5.5):** each of the two guards alone and together with each reading: `fail=0`, and `RUN` and CLEAR three times do nothing. Rail that doesn't fall: permission stuck high (`short`), switch shorted, bleeder open (`current`). A phase out of range at the start: `phase`, never `current`. A current reading that stays with the switch open: `sensor`, no stop.
- [ ] **Temperature:** steps, noise, open, shorted, slow damp drift, and real heat of 3.6; hot for 9 and 11 minutes without a movement. False readings stop it for at most 10 minutes.
- [ ] Simulate both chips together: slow passes of the loop, single false edges, requests during a closure, power cuts during a memory write.
- [ ] The minute limit across restarts (5.3): both chips, each alone, a torn or unreadable memory, **a silent write failure that the restart cures (for the number and for the lock)**, a broken number line, cut after cut, a sender that never pauses. Compare with `hardware/fast/sim/minute_after_restart.py`.
- [ ] **The arithmetic of the minute's number, on its own:** compare it with a plain list of the times of all doses, over random series. Nothing in the pump would find a mistake there. **Planted faults:** one dose too few, and a dose dropped 1 s too early; the test must find both.
- [ ] **The lock `stuck` (5.2),** compared with `hardware/fast/sim/stuck_line.py`: a line high for 0.9 and 1.1 s; **a line that falls together with the light, with the two clocks 2 % apart both ways;** wl-sync's times (falls 1.94 to 2.96 s after the light, low for 1.2 s); three times in 9.9 and 10.1 minutes; one hold of 5 minutes with breaks; in every state; with a missing dose in between; after a restart and an unlock. **Planted faults:** a break counts as a new time; counts to four; never forgets; counts only its own second; counts only while ready.
- [ ] **New tries (5.2),** compared with `hardware/fast/sim/retry_ladder.py`: every dose missing for hours; every second and every fiftieth; doses cut off by the supply at every step, with bounces and with the power lost while the record is written; a failed check that heals; CLEAR in between; requests while it waits. The alert stands from the first miss to the 100th good dose. **Planted faults:** no growing intervals; the step only in RAM; a refusal counted as a miss; one cut dose counted twice; an alert that ends with the next light.
- [ ] **Run anyway (5.5),** compared with `hardware/fast/sim/run_anyway.py`: each failed check alone and two together; a new one while it runs; restarts every second to every hour, a torn record; one end time for all, from the newest yes; wrong words with the right number; a yes from just before the new failure; the same `RUN` again after hours; the end at 12 hours, by message, by CLEAR, by a check that passes; the memory itself broken. It never passes a lock or the minute limit. It stands when the check passes in between; `encoder` is offered after two missing doses in a row, not after two cut off by the supply. **Planted faults:** a restart begins the 12 hours afresh; time taken off after it was used; the number stays the same; no new number for a check that fails later.
- [ ] **Limits (5.6):** every message in every order (`hardware/fast/sim/fourth_fiber.py`); 0, both bounds and one beyond them; while pumping and with doses queued; standard limits put back at switch-on; power lost at every step between `CONFIRM` and `set=`; a change in a full minute; both copies lost. **Planted faults:** no bound; no second message; the limit shown before the FPGA has it.
- [ ] **Buttons (4.2, 5.2),** compared with `hardware/fast/sim/buttons.py`. CLEAR three times: 1.9 and 2.1 s between them; one of them too long; PRIME changed in between; locked first; `fail=0`; with a stop still being sent. PURGE and CLEAR held at switch-on for 4, 7 and 11 s. PRIME: released for 0.9 and 1.1 s; random flicker for hours; stuck, also at the start, then CLEAR and PURGE. **Two fills in 10 minutes, four in an hour, six in 4 hours:** each just below and just above, in long and short presses, PRIME and PURGE mixed, 9.9 and 10.1 minutes apart, over a restart, with the power cut in the first milliseconds and later in a press. **Ten restarts without a press count nothing.** More than 64 presses. Two fills alone set nothing, and a purge hours later works; a third press gets nothing, or only the rest, and sets `fill`. Then presses do nothing, **a flickering wire included,** and rewards go on; CLEAR frees it and does nothing else, also with "run anyway" on; an unlock from Xcon doesn't. **Planted faults:** no rule of two fills; each slow window left out; the count written when the length is handed over; `fill` as soon as two fills are used up; a press that is cut short doesn't count; `fill` ends by itself after 10 minutes; it stops rewards; 10 s between the presses; no 1 s of release; any pressed PRIME blocks CLEAR.
- [ ] **The longest line:** made by the code itself with every counter full, against `hardware/fast/sim/status_length.py`. Locks, failed checks and one warning always complete in one line; nothing gets lost, the rest comes in the next line; `wait` and `test` only alone; no word in both. **Planted fault:** without these rules the line is too long.
- [ ] **The fourth fiber (4.3.1):**
  - Unlocks: right message; wrong number, reason or checksum; one bit flipped at every place; the same message twice; a recording from an earlier lock; a second reason added while the message is on its way; not locked; both chips restarted between lock and message; memory replaced.
  - Stop: light of 1, 49, 51 ms, 1.9 and 2.1 s; in a dose, in PRIME, while locked; light that ends when the sender restarts; light still on at CLEAR. **Two and three stops of 3 s with 1 and 3 s of dark, a restart of either chip at every moment:** never ready in between, locked at the second one at the latest; two of 1.9 s: no lock; a stop while `stop` stands: the number stays.
  - Noise: random light and dark for hours unlocks nothing. **Planted faults:** a pump that takes any number, and one that keeps the old number when a reason is added, and one that shows the number before it is stored; the test must find all three. Power lost at every step between lock, storing and first line: no number comes twice. Generator or memory failed: there is still a new number, and it unlocks.
  - **`rx`:** 9998, 9999, then 1, for both numbers, and 0 only after a start; a `HELLO` at 9999 changes the first one. **Planted fault:** the counter stays at 9999.
  - **A `HELLO` 20 ms after a stop's light,** with the lock standing, without it, and right after a restart: counted, and shown in a line that begins within 100 ms or in the next one.
  - Reward pulses of 3 to 13.3 ms in the stop port: nothing but `rx`'s second number. Their light stuck on: `stop` after 2 s.
  - Gaps of 40 µs in the light of a stop don't end it; the gaps in a message are never bridged.
- [ ] **CLEAR (5.2):** held through the lock, through a restart, through a rail that fails and returns; a break of 1 ms in the 2 s; never seen released; let go after 1.9 s and after 10.1 s; held for good; **PRIME or PURGE pressed or let go during it;** the power lost while it is held. None may clear. Let go after 2.1 s and 9.9 s clears. **Planted faults:** a pump that doesn't ask for "released", one that clears at 2 s without waiting for the release, and one that ignores a change of PRIME.
- [ ] The motor permission lost at every step of a dose and of PRIME: nothing resumes, the totals add up, 15 steps of coasting give no warning, 16 do; without a movement 3 do. **50 steps without a request within 10 minutes lock, 49 warn.** After an `unknown` dose the comparison with the shaft starts afresh.
- [ ] **Every row of 7.3:** each state without juice is reached, and its way out works.
- [ ] Remove each check once.
- **Closed when:** every row of 5.1 is found within its time; a test fails for each removed check; the longest line is at most 500 bytes, the ceiling agreed with wl-xcon, and begins with `XREWARD`; **no state is left without a way out except those of 7.3;** no power cut loses the lock, repeats a `conf` or lets more than the limit through in any 60 s.

### Task X1: Light decoder for wl-xarcade
- **In:** the interface, sections 1 and 7, for `q250` only.
- **Out:** a decoder in Rust (it runs in real time) that turns the light's times into doses; test recordings: single doses, runs, a rest, a reward of 17 (rest and last dose together), a missing dose, dark after a stop, a ready light that isn't a dose, flicker.
- [ ] Make the recordings from `hardware/fast/sim/`, marked as simulated.
- [ ] Write the decoder; agree its form with wl-xarcade before it is delivered.
- **Closed when:** every recording gives the right count; with noise added it never counts more doses than were given. Delivered **with the firmware, before wl-xarcade's bench day.** Repeated with recordings from the first real board, before any animal.

### Task X2: The sender of the fourth fiber
**Designed by wl-xcon, calculated, neither built nor simulated.** About $65 in parts, one per rig. It is a USB serial cable (FTDI TTL-232R-5V) and an HFBR-1414TZ with a constant-current driver, so that the light doesn't follow the USB voltage.
- **Circuit:** LED from +5 V to the collector of Q2 (2N4401BU), its emitter through 18.7 Ω to ground. A TLV431ALPRAG holds that resistor's voltage: reference at Q2's emitter, cathode at Q2's base, 1 kΩ from there to +5 V. Q1 (2N4401) pulls Q2's base low; its own base sits at TXD through 4.75 kΩ, with 10 kΩ to ground. 4.75 kΩ from TXD to +5 V. So TXD high, open or absent = dark; TXD low (a 0 bit or a break) = light.
- **Figures** [C, wl-xcon]: 63.5-68.3 mA, launched power -19.8 to -10.8 dBm, about 73 mA of the 75 mA the cable may give.
- **In:** 4.3.1; the maker's sheets of the cable and its chip, **in their current editions** (not confirmed: chip 2.15, cable 2.02).
- **Out:** simulation, a judgment, a test record.
- [ ] **We owe, before any order: simulate the TLV431's loop** through Q2 and the LED: phase margin, overshoot of the light at each edge, light at switch-on, over 4.5-5.25 V, 5-45 °C and the parts' spread. Show that the simulation finds a loop that rings.
- [ ] **We owe, before any order: judge the 2 mA left under the 75 mA,** with all tolerances and the cable's own current. The alternative is 19.6 Ω instead of 18.7 Ω: about 5 % less light and current. Check the received power with it.
- [ ] wl-xcon switches off USB suspend for this port.
- [ ] The owner places or approves the order.
- [ ] **On arrival, with a scope at the receiver's output:**
  - rising and falling edges, and no ringing (ours);
  - flicker at plug-in, at unplugging, and at a restart of the computer: **its longest light must stay below 50 ms,** otherwise the pause time of 4.3.1 goes up;
  - TXD when idle and with no program running: dark;
  - a break held for minutes: light steady, parts not hot, and the break doesn't end by itself;
  - light power at the pump's receiver, through the real cable: between -24 and -10 dBm.
- **Closed when:** all of it is recorded, and the 50 ms and 2 s of 4.3.1 are confirmed or changed.

**Task S1 (a rotation sensor in the head) is dropped:** the owner chose "Visual inspection only. Weigh sensor as a revision down the road" on 2026-12-24.

### Task J1: Both chips on the first board
- **In:** F1, M1, an ordered and assembled board.
- **Out:** the results of section 12, line by line.
- [ ] **The order of programming** (eleventh review), motor unplugged:
  1. **The FPGA first,** while the microcontroller is still blank.
  2. Then the microcontroller, with its brown-out setting. **Power off and on.**
  3. **Any later programming of the FPGA: the microcontroller held in reset** (programming plug, NRST to ground). During JTAG the test cells of the FPGA's pins set its outputs, not the logic; the microcontroller in reset keeps the motor off by itself. A running one would also pull PROGRAMN.
  4. Once, during JTAG programming: `RUN_A`, `RUN_B` and both permissions are measured low.
- [ ] **First programming of the microcontroller** (specification, 5.7): load it, then take the power away and give it back; without that it goes on starting the boot loader. **Switch on the brown-out reset, both levels 4, read the option bytes back and write them down;** show it with the 3.3 V lowered to 2.1 V and back: a restart, and one of the FPGA (4.3). FPGA: SDM_PORT = PROGRAMN, clamps on at pins 30, 40 and 42, hysteresis large at 40 and 42; **the microcontroller blank or held in reset while the FPGA is being programmed,** so that it doesn't restart it (4.3); show that the restart line restarts it. **With the microcontroller blank both permissions stay low** (5.7).
- **Closed when:** section 12 is passed. It gets its own plan.

## Not in this plan
Routing, ordering, the chassis drawings, the bench plan, and any change in another repository.
