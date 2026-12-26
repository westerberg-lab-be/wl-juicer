# Fast pump: scripts, drawings and parts behind the paper specification

Everything here belongs to [the specification](../../docs/superpowers/specs/2026-12-24-wl-xreward-fast-design.md). **On paper only: nothing is built or measured.**

Run each script from anywhere, one at a time. Times are from the lab's Mac under heavy load.

## `sim/`: the figures
Needs Python with numpy and numba.

| Script | Shows | Section | Time |
|---|---|---|---|
| `heat.py` | Temperatures of pass transistors and bracket | 3.6 | 1 s |
| `torque.py` | Largest torque the drive carries | 3.5 | 23 s |
| `timing.py` | Light and dark times, longest motor-on time, chair-rig pacing | 6 | 54 s |
| `longest_dark.py` | Longest dark with the safety net, also for a reward that ends right after the rest; time for 3 to 153 doses | 6 | 4 s |
| `kiosk_presets.py` | Why only `q250` is allowed: false stalls and refused doses at the other presets. Late replies of the kiosk | interface 1, 7.2; 4.1.1 | 40 s |
| `kiosk_rules.py` | Counting rules of the kiosk against five faults | interface 7.2 | 10 s |
| `settle_chair.py` | Settling rule at the chair rig (rule C is the agreed one) | interface 6 | 7 s |
| `settle_kiosk.py` | The same at the kiosk; `settle_kiosk_out.txt` is the full run | interface 6 | 2 s |
| `minute_after_restart.py` | The minute limit holds across power cuts and restarts; two wrong rules are found | 5.3 | 6 s |
| `prime_totals.py` | PRIME and PURGE never change the four totals; a planted wrong rule is found | 4.2 | 1 s |
| `retry_ladder.py` | New tries after missing or cut-off doses: about 4 mL an hour booked but not given if every dose misses, up to 9.9 mL (0.5 % of the record) if one in 200 does; the kiosk's wait and the pump's run side by side; three planted faults are found | 5.2 | 1 s |
| `run_anyway.py` | The 12 hours survive restarts, which never start them afresh; how far they can stretch on the wall clock; two planted faults are found | 5.5 | 20 s |
| `fourth_fiber.py` | Old, repeated or late messages unlock, force or change nothing; `RUN` needs the number and the words of the moment, and one end time holds for all checks; five planted faults are found | 4.3.1, 5.5 | 8 s |
| `stuck_line.py` | The lock after the third stuck reward line, also with two clocks that differ, and what can reach it by accident; five planted faults are found | 5.2 | 90 s |
| `status_length.py` | The longest status line: 500 bytes, the agreed ceiling; locks, failed checks and one warning always fit complete; no warning reads like a check that is run anyway; four planted faults are found | 5.4 | under 1 s |
| `ports_supply.py` | The fiber ports' 5 V sags, goes and comes back: the value of the reading tells a real sag from a broken reading; in time before a false light becomes a dose; what is left, how exact the reading is, and when a healthy pump is stopped needlessly; nine planted faults are found | 3.1, 5.1 | 30 s |
| `run_watch.py` | Each chip watches the other without the encoder: never stops a healthy or a stiff pump, ends extra steps, also in bursts, after at most about 0.1 mL; what it can't see: up to about one dose more after single doses; `ALIGN` gives no false alarm; frames need a count, and the start test finds an FPGA that ignores it; nine planted faults are found | 4.3, 5.1 | 20 s |
| `step_count.py` | The microcontroller counts the commanded steps at `LEG_A1` and `LEG_B1`: every pattern on the legs that turns the motor is counted, but for both phases switched at the same moment, and that is found by the leg states; the legs' way up and back at rest doesn't disturb it; extra juice with a failed encoder at most about 0.04 mL; a stuck line shows at the first dose; five planted faults are found | 5.1 | 20 s |
| `buttons.py` | A PRIME wire that makes and breaks: at worst about 60 mL a minute, about 28 mL in all, because a third fill within 10 minutes needs CLEAR; the two slow windows, never more than 56 mL in an hour and 85 in 4 hours, and the patient wire they don't catch; which sessions need CLEAR; a button held when the length stops being 0 starts nothing; CLEAR three times isn't started by waiting people; seven planted faults are found | 4.2, 5.2 | 15 s |

`drive.py` (motor, drive, load), `fsm.py` (dose logic) and `kiosk_model.py` are used by the others.

The two settling scripts run short by default. A short run shows that they work; **the agreed result rests on the long runs:**
`settle_chair.py 2500 4 '' 5000` and `settle_kiosk.py 500 4 2000`.

### The limiter: needs ngspice and the makers' models
`limiter.py` is the model; `limiter_corners.py` makes the table of 3.4 (add `all` for the variations), `limiter_chosen.py` the chosen damping, `limiter_loop_coil.py` and
`limiter_loop.py` the phase margins, `leg_test.py` the leg test of 3.2.

**The makers' models** are licensed and not in this repository. Get them from the makers, put them into one folder and name it in `WLX_SPICE_MODELS`:

| File name | Model |
|---|---|
| `mmbt3904lt1g.lib` | onsemi, MMBT3904LT1G (2014) |
| `irf4905.spi`, `irlz44n.spi` | Infineon, IRF4905 and IRLZ44N (1996) |

Without them the scripts stop and say so. The IXTH75N10L2 model is our own fit to its data sheet and is in `limiter.py`.

| Script | Time |
|---|---|
| `leg_test.py` | 30 s |
| `limiter_chosen.py` | 40 s |
| `limiter_corners.py` | 27 s |
| `limiter_loop_coil.py` | 4 s |
| `limiter_loop.py` | 3 s |

## Signals between the sheets
`signals.csv` is the list, `signals.md` explains it. `gen/check_signals.py` checks the list's form and level rules; with `--selftest` it also shows that it finds planted faults. Under 1 s.

`pins-microcontroller.csv` and `pins-fpga.csv` are the pin plans, one row for each pin.

`gen/check_pins.py` compares the list with `kicad/pin-table.csv` and checks both plans: every signal at one pin, no pin twice, the pin able to do it, timers and serial lines of the right unit, bank voltage, a resistor for each safe state, no permission at a pin that the maker's sheet warns of, and the voltage at the other chip's pins when one 3.3 V rises to 5 V. It also checks that neither chip can give the other's yes, and that a broken FPGA can't show the microcontroller a press or a request. `--selftest` plants 65 faults. 1 s.

## `mech/`: floor plan and shaft parts
| File | What | Time |
|---|---|---|
| `floorplan.py` → `floorplan.png`, `.pdf` | Every part drawn to scale in the box, checked for clashes (9.3) | 1 s |
| `shaft_parts.py` → `cad/*.step` | Adapter, motor block and the test set as solids, checked for clashes (9.1). Needs cadquery | 13 s |
| `shaft_drawings.py` → `shaft-parts.pdf` | The drawings of these parts. Needs cadquery | 13 s |
| **`lever-test.pdf`** | **The measuring guide:** slot and starting force. Printed from `lever-test.html` with a browser | - |

**Order nothing from these drawings before the slot of the first pump head is measured; the adapter only after the test rod fits.**

## `placement/`: does the board hold?
| File | What | Time |
|---|---|---|
| `place.py` → `trial.json` | Places all 421 parts of `kicad/bom.csv`, so of the netlist. Checks overlap (9.4), the copper of the sense resistors, that neither plastic nor hot parts stand near them, 80 mm between the speaker's plug and the buttons', and that the two pull-ups of a pair stand 10 mm apart. `plant` and `plantpair` each plant a fault. Runs with KiCad's own Python | 30 s |
| `draw.py` → `placement.png` | Draws the result | 2 s |

It is a trial, not a layout. Also KiCad's own check runs on it, and each 5 V regulator must have its copper; `plant` shows that KiCad finds an overlap.

## `kicad/` and `gen/`: the schematic's parts
Symbols, footprints and the pin table: [`kicad/README.md`](kicad/README.md).

### The sheets
| File | What | Time |
|---|---|---|
| `gen/gen_top.py` | Writes all sheets and the top sheet, `kicad/fast.kicad_sch`. One generator per sheet, `gen_sheet1.py` and so on; `sheetlib.py` places parts, `values.csv` has the order numbers of other resistor values | 1 s |
| `gen/check_power.py` | Sheets 1 and 2 against `signals.csv`, a second list of their connections, and the voltage limits of every part; KiCad's check. `--selftest` plants 14 faults | 5 s |
| `sim/power.py` | Sheets 1 and 2 simulated from KiCad's netlist; needs ngspice, no maker's model. `plant` plants 36 faults, `plant WORDS` only those with these words in their name | 45 min, 15 of them `feel`, 8 `loose`, 5 `sag`, 6 `runs`, 4 `packon`, `packlost` and `regular`; `plant` 8 min |
| `gen/check_phase.py` | Sheet 3: every connection of both phases against a second list, the reading, voltages and heat. `--selftest` plants 12 faults | 3 s |
| `gen/check_agree.py` | Sheet 4: connections, levels of the permissions, the truth table with every state of both chips, the load of `START_5V`. A broken chip may drive its own inputs too. `--reach` lists the inputs that the other chip can move; `--selftest` plants 12 faults | 2 s |
| `gen/check_chips.py` | Sheets 5 and 6: every part, all 164 pins against both pin plans, the JTAG lines, the restart. Writes `pins/fpga.lpf` and `pins/pins.h` with `--write`. `--selftest` plants 34 faults | 3 s |
| `gen/check_ports.py` | Sheets 7 to 10: connections, light, each 5 V missing alone, a destroyed receiver, every outside wire shorted, plugs exchanged, the speaker's level, both pull-up pairs. `--selftest` plants 25 faults | 3 s |
| `gen/check_top.py` | The complete schematic: KiCad's check with every rule on; each signal on exactly the sheets `signals.csv` names, driven from the right one; no net driven twice; two ends for every net; every row of section 8 traced, `kicad/faults.csv`. `--parts` compares with the placement trial, `--selftest` plants 15 faults | 4 s, `--selftest` 12 s |
| `gen/gen_bom.py` | The parts list, [`kicad/parts-list.md`](kicad/parts-list.md): writes `kicad/bom.csv`; `--stock` reads stock at DigiKey and Farnell with the keys in the environment (3 minutes). `--selftest` plants 6 faults | 5 s |
| `sim/sense_short.py` | One of a phase's two sense resistors bridged: the rail current shows it, and a healthy pump stays below the limits of 5.1; built on `sim/phase.py`, needs the same; `plant` leaves the bridge out | 50 s |
| `sim/phase.py` | Sheet 3 simulated from KiCad's netlist; needs ngspice and the makers' models. One case at a time: `corners`, `cold`, `standing`, `fuse`, `legs`, `hold`, `loop`; `plant` plants 10 faults, `plant WORDS` only those with these words in their name | 10 to 100 s each |

Values, results and limits: sheets 1 and 2 in [`kicad/power.md`](kicad/power.md), sheet 3 in [`kicad/phase.md`](kicad/phase.md), sheet 4 with its truth table in [`kicad/agree.md`](kicad/agree.md), sheets 5 and 6 in [`kicad/chips.md`](kicad/chips.md), sheets 7 to 10 with the table of shorted wires in [`kicad/ports.md`](kicad/ports.md), the top sheet in [`kicad/top.md`](kicad/top.md).

| Script | What | Time |
|---|---|---|
| `gen/gen_parts.py` | Writes the library | 1 s |
| `gen/check_parts.py` | Checks it against the pin table; `--plant` shows that it finds faults | 1 s |
| `gen/kicad_check.py` | KiCad's own checks on it | 4 s |
