# The top sheet and the complete schematic

Task 8 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** Written by `../gen/gen_top.py`, checked by `../gen/check_top.py`.

## Board to box
**One point only: 1 MΩ and 10 nF in parallel, beside hole H1** [K: taken from the slow design, the same two parts; the specification asks for the point and doesn't say how].

- H1 is the only hole with a pad. The other five have neither pad nor net, so no screw joins ground to the box a second time.
- **A leak from a coil to the box therefore finds no way back** except through 1 MΩ. The yearly insulation check stays the only way to see it.
- 1 kV and 800 V parts: a spark of 15 kV from a person puts about 225 V on them [C, slow design].

## KiCad's electrical check
**No message, with every rule on,** also the four that KiCad leaves out by default. So there is no warning to explain.

## What joins the sheets
- **219 nets, 414 parts, 1,175 pins.** 116 pins are open, each with a reason: 42 at the FPGA and 13 at the microcontroller as their pin plans say, the rest unused outputs, empty contacts and pins the maker leaves open.
- Each signal of `signals.csv` lies on exactly the sheets named there. Apart from them only eight supplies join sheets.
- **No net is driven from two places,** also not through resistors, except the gate of each pass transistor. There limiter and hold transistor both pull down, on purpose.

## Section 8 of the specification
`faults.csv` names nets and parts for each of its 91 rows. The script checks that they exist and that no row is missing. **It can't check that the choice is right:** that is for the review.

- Six rows lie outside the board: tongue or rotor, clamp screw, wrong tube, tube burst, false light, pulse seen twice.
- **No row asks for a part that isn't drawn.**

## Number of parts
| | Drawn | Trial | First trial, 9.4 |
|---|---|---|---|
| Footprints | 414 | 447 | 462 |

The trial has more parts in all. Drawn more often than placed: capacitors 0603 51 (26, but 0805 20 instead of 63), test posts 39 (35), 1210 resistors 9 (5), 2512 resistors 7 (5), 5 V regulators in TO-263 2 (1), clamps SMC 3 (2) and 1210 capacitors 15 (14). Three lamps and four 2-pin headers of the trial are in no document, so they aren't drawn. **Task 10 repeats the trial with the real list.**
