# Fast pump: schematic plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a complete, reviewed KiCad schematic of the fast reward pump, and what runs beside it: the FPGA's logic, the
microcontroller's code and the light decoder for wl-xarcade.

**Spec:** [`../specs/2026-12-24-wl-xreward-fast-design.md`](../specs/2026-12-24-wl-xreward-fast-design.md). This plan is its section 15 as separate
tasks. "(3.2)" means a section of it. **Interface:** [`../../fast-interface.md`](../../fast-interface.md).

**Status, 2026-12-24:** on paper only. Only the first half of task 2 is written (the signal list and its rules).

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

### Task 1: Symbols and footprints
- **In:** spec sections 2 and 3; the makers' sheets, fetched from the makers into one folder outside the repository, whose list (part, edition, date) goes into the pin table; the placeholders in `hardware/fast/placement/place.py`.
- **Out:** a symbol and a footprint for every part, with maker, order number and DigiKey number; a table of all pins of all chips and power transistors, each with the page of the sheet.
- [ ] Make the pin table from the sheets.
- [ ] Make symbols and footprints; replace the trial's placeholders.
- [ ] Have a second reader make the pin table again without seeing the first.
- **Closed when:** both pin tables agree, line by line; no placeholder is left; the placement trial with the real footprints still shows no overlap.

### Task 2: Signal list and pin plan
- **In:** spec sections 3, 4.3, 5, 7; for the pin plans also the pin table of task 1 and the makers' sheets.
- **Out:** one list: name, from, to, level, state when the chip is blank, state when a supply is missing. Pin plans of the FPGA and the microcontroller.
- [x] List every signal that crosses a sheet: `hardware/fast/signals.csv`, checked by `hardware/fast/gen/check_signals.py`.
- [x] Give each a safe state for 9 V, 5 V, 3.3 V and the motor rail missing, one at a time. On paper; the rules are in the specification, 3.1.1, 4.2 and 7.2.
- [x] **Before the pin plan: agree with wl-xcon and wl-sync on the fourth fiber** (4.3.1). Agreed on paper on 2026-12-24. The owner's yes to the stop and its lock is reported by wl-sync; **confirm it with the owner before anything is ordered.** The port is planned as fitted.
- [ ] **Start the pin plans once the rest of task 1 is checked.** Both pin tables agree on all 30 parts read so far.
- [ ] The microcontroller's pin for the fourth fiber must be a serial receive pin; the FPGA's may be any input.
- [ ] Plan the pins, the fourth fiber's input and the number line (4.3) included; count them.
- **Closed when:** every signal between 9 V, 5 V, 3.3 V and rail has a safe state for "one supply missing"; the pins fit the 64-pin microcontroller (48 counted). Its sheet and stock confirm the type; otherwise back to 48 pins, with 44 usable, and four signals must go.

## Group B

### Task 3: Packs, motor rail, small rails (sheets 1 and 2)
- **In:** tasks 1, 2; sections 3.1, 5.1 (rail fall), 7.
- **Out:** two sheets; simulation of switch-on and rail fall.
- [ ] Draw sheet 1: pack inputs, LTC4414 pair, main switch with the power button, 2200 µF and its reading, supply switch, 5 mΩ with INA180, 470 µF, clamp, bleeder, reading.
- [ ] Draw sheet 2: 9, 5 and 3.3 V, each with a test point. 9 and 5 V branch off before the supply switch; 3.3 V is made from 5 V. Check that 3.3 V never stands above 5 V by more than its regulator allows while both fall.
- [ ] Show that the motor rail is up within 10 ms of "permit", within the parts' limits (4.2).
- [ ] Read the real load on the small rails; the model of 7.2 assumes 0.3 A.
- [ ] **3.3 V outliving 5 V by 3 ms:** is there a simple regulator whose sheet allows its output above its input, with 250 µF behind it? If not, leave it out and mark the gap of 7.2 as accepted.
- **Closed when, simulated:** switch-on current within the parts' limits; rail to half in 118-391 ms healthy, and under 60 ms with a leak of 0.1 A; one pack pulled out without a reset. The voltage on every part at 16.8 V is listed against its limit.

### Task 4: Phase drive (sheet 3, used twice)
- **In:** tasks 1, 2; sections 3.2 to 3.6; the makers' models from outside the repository; `hardware/fast/sim/limiter*.py`, `leg_test.py`.
- **Out:** one sheet, placed twice; the simulation run on the netlist that KiCad exports.
- [ ] Draw the sheet, with 10 kΩ at each driver input, all 12 V clamps, the damping parts, and BSS138 as hold transistor.
- [ ] Choose the start/run offset resistor with the diode's drop included.
- [ ] Run the corners of 3.4 on the exported netlist.
- [ ] Rail current with both phases, cold, at the start: the mean over 1 ms stays below 8.5 A (7.2).
- **Closed when:** currents within 0.1 A of 3.4; phase margin at least 60°; leg test 0.00 A healthy and above 2 A with a shorted pass transistor; with 9 V up first the pass gate stays below 2 V; heat of each part listed.

### Task 5: Cut-offs (sheet 4)
- **In:** tasks 1, 2; section 7.
- **Out:** one sheet; truth table; list of thresholds with tolerances.
- [ ] Draw the cut-offs, the button mask at the timer's **input**, the trip latch, the injected test voltage, "permit".
- [ ] Draw the latch of 7.2: "enabled" and "tripped" in one part, the supervisor on 5 V (at most 4.6 V), the lines "cut-off now" and "rails in order". The windows, the thermal switch and the permission go straight into "permit", not into the latch.
- [ ] Check each 10 kΩ of 3.1.1 against its driver and its filter, and the test voltage behind its diode against the highest threshold.
- [ ] Write the truth table of every cut-off and the latch, from switch-on to switch-off, and of each single supply missing.
- [ ] Simulate dips of 5 V, slow, fast and very short: the supervisor acts before the latch can lose its state by itself. The review left this race open.
- **Closed when:** every line of the table is safe; thresholds with tolerances are 6.0 A for 0.5 ms, 3.2 A for 60 ms, 2.09-2.31 s, 23.75-26.25 s; a PRIME of 14.4 s (18.0 s at 200 rpm) doesn't trip; every latched trip stays until the power is switched off.

### Task 6: FPGA and microcontroller (sheets 5 and 6)
- **In:** tasks 1, 2; sections 2, 4.3, 5.
- **Out:** two sheets; the FPGA's pin file and the microcontroller's pin map, **made from the schematic by a script**.
- [ ] Draw both sheets, each chip with its own crystal clock; programming plugs inside only.
- [ ] Write the script that makes both pin files.
- **Closed when:** the two files match the plan of task 2; with blank chips the pass gates are low and the light is off; no wire lets the microcontroller program the FPGA.

### Task 7: Fibers, encoder, buttons, sensors, speaker (sheets 7 to 10)
- **In:** tasks 1, 2; sections 3.7, 4.2 (request filter), 9.3; the interface.
- **Out:** four sheets; a table of every outside wire shorted.
- [x] **Before the fiber sheet:** the fourth fiber's message is agreed on paper (task 2), and it is fitted.
- [ ] Draw the sheets. The fourth fiber's receiver is fitted; without a fiber, or without the part, it must read dark: no stop, no unlock. Pull-up by the rule for receivers in `docs/fiber-interface-draft.md`, 2.2.
- [ ] Give the encoder's and the thermal switch's plug each its own series resistor or limiter, so that a short there doesn't pull 5 V down.
- [ ] For each wire that leaves the box: short to 0 V, 5 V, the box and its neighbour, on paper.
- **Closed when:** light level and current are inside the makers' limits at both ends; no short harms a part or gives more than section 8 allows; the speaker's plug is far from PRIME's.

## Group C

### Task 8: Top sheet and electrical check
- **In:** tasks 3 to 7.
- **Out:** the complete schematic, its netlist, the parts list.
- [ ] Join the sheets: lid link, ground point, mounting holes.
- [ ] Run KiCad's electrical check.
- [ ] Trace every row of section 8 to a net and a part.
- **Closed when:** no error, each warning explained; every row of section 8 traced; part count compared with the 551 of the trial (555 with the four 10 kΩ; the main switch, the latch's parts and the 10 kΩ of 3.1.1 come on top).

### Task 9: Independent review
- **In:** task 8, the spec, the makers' sheets. The reviewer didn't draw any sheet.
- **Out:** findings, each settled.
- [ ] Review; fix; review the fixes.
- **Closed when:** no serious finding is open.

### Task 10: Parts list, placement, firm price
- **In:** task 9; section 13; `hardware/fast/placement/`.
- **Out:** parts list with stock; the placement with the real parts; a quote.
- [ ] Check the stock of every part; name a second source for motor, buffer capacitor, box and knob, which were low on 2026-12-24.
- [ ] Repeat the placement with the real part count and the fourth fiber port at X 142; add that port to the floor plan.
- [ ] Get a firm price for board, assembly and machined parts and **put it to the owner.** The spec's estimate, about €1,350, is already about €40 above what the owner agreed to.
- [ ] **Confirm the price again after P2:** the lever test can change the motor or the pack.
- **Closed when:** the placement has no overlap, also in KiCad's check; the owner has answered on the price. **The board is still not ordered before P2.** Routing gets its own plan.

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
- [ ] Prove the 24 properties of 4.4.
- [ ] Break the logic on purpose once per property.
- **Closed when:** all 24 are proven, and each proof fails on its broken version; the simulated light times lie in the "Specified" column of section 6 for `q250`. A reward of 17 is among the cases. **Only `q250` is supported with the kiosk and the chair rig.** Light times and pacing for `q200` and `q250s50` can be made here; each needs the peers' agreement and its own calibration before it may be used.

### Task M1: Microcontroller code
- **In:** task 2; section 5; the interface, sections 4 and 5.
- **Out:** the code; tests on the computer, with the FPGA's logic simulated beside it.
- [ ] Write checks, lock and retry, memory, status line, tone.
- [ ] Simulate both chips together: slow passes of the loop, single false edges, requests during a closure, power cuts during a memory write.
- [ ] The minute limit across restarts (5.3): both chips, each alone, a torn or unreadable memory, **a silent write failure that the restart cures (for the number and for the lock)**, a broken number line, cut after cut, a sender that never pauses. Compare with `hardware/fast/sim/minute_after_restart.py`.
- [ ] **The arithmetic of the minute's number, on its own:** compare it with a plain list of the times of all doses, over random series. Nothing in the pump would find a mistake there. **Planted faults:** one dose too few, and a dose dropped 1 s too early; the test must find both.
- [ ] **The lock `stuck` (5.2),** compared with `hardware/fast/sim/stuck_line.py`: a line high for 0.9 and 1.1 s; three times in 9.9 and 10.1 minutes; lows of 0.9 and 1.1 s between them; one hold of 5 minutes with breaks; in every state; with a missing dose in between; after a restart and an unlock. **Planted faults:** a break counts as a new time; counts to four; never forgets; counts only while ready.
- [ ] **The lock `cuts` (5.2),** compared with `hardware/fast/sim/trip_latch.py`: one cut of 1 ms to 2 s at every step of a dose, with bounces and with the power lost while the record is written: never a lock. Two cuts with 59 and 61 s of running between them, short and long; PRIME cut off; a restart by the watchdog. **Planted faults:** the mark only in RAM; one dose counted twice; a restart by the watchdog counted; never forgotten.
- [ ] **The longest line:** made by the code itself with every counter full, against `hardware/fast/sim/status_length.py`. `wait` only alone, `retry` never beside `stall`. **Planted fault:** without these two rules the line is too long.
- [ ] **The fourth fiber (4.3.1):**
  - Unlocks: right message; wrong number, reason or checksum; one bit flipped at every place; the same message twice; a recording from an earlier lock; a second reason added while the message is on its way; not locked; `trip` without the power off; both chips restarted between lock and message; memory replaced.
  - Stop: light of 1, 49, 51 ms, 1.9 and 2.1 s; in a dose, in PRIME, while locked; light that ends when the sender restarts; light still on at CLEAR.
  - Noise: random light and dark for hours unlocks nothing. **Planted faults:** a pump that takes any number, and one that keeps the old number when a reason is added, and one that shows the number before it is stored; the test must find all three. Power lost at every step between lock, storing and first line: no number comes twice. Generator or memory failed: `lock=1`, and no message unlocks.
  - Gaps of 40 µs in the light of a stop don't end it; the gaps in a message are never bridged.
- [ ] **CLEAR (5.2):** held through the lock, through a restart, through a rail that fails and returns; a break of 1 ms in the 2 s; never seen released; let go after 1.9 s and after 10.1 s; held for good; **PRIME or PURGE pressed at any time during it;** the power lost while it is held. None may clear. Let go after 2.1 s and 9.9 s clears. **Planted faults:** a pump that doesn't ask for "released", one that clears at 2 s without waiting for the release, and one that ignores PRIME.
- [ ] **The trip (7.2):** a fall of the line of 1 µs; 5 V lost before, during and after the writing of the lock, at every step of it; every row of the table in 7.2; switching off and power cuts of 1 to 200 ms, with and without a movement, leave no lock and no dead pump; the microcontroller restarting alone doesn't trip the latch. Compare with `hardware/fast/sim/trip_latch.py`. **Planted faults:** a line high at power-on taken as "already enabled"; enable held as a level; the packs' voltage read ahead of the button; no lock when a window opens with good packs; no rule for 9 A; no restart of its own after a dip; the thermal switch or the permission taken for a cut-off.
- [ ] "Permit" lost at every step of a dose and of PRIME: nothing resumes, the totals add up, 15 steps of coasting don't lock, 16 do; without a movement 3 do. After an `unknown` dose the comparison with the shaft starts afresh and doesn't lock.
- [ ] Remove each check once.
- **Closed when:** every row of 5.1 is found within its time; a test fails for each removed check; the longest line is at most 500 bytes, the ceiling agreed with wl-xcon, and begins with `XREWARD`; no power cut loses the lock, repeats a `conf` or lets more than the limit through in any 60 s.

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
- **Closed when:** section 12 is passed. It gets its own plan.

## Not in this plan
Routing, ordering, the chassis drawings, the bench plan, and any change in another repository.
