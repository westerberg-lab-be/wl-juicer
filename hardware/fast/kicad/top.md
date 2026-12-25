# The top sheet and the complete schematic

Task 8 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** Written by `../gen/gen_top.py`, checked by `../gen/check_top.py`.

## Board to box
**One point only: 1 MΩ and 10 nF in parallel, beside hole H1** [K: the slow design's, the same two parts and the same reasons: a floating battery box on an insulated mount, one single point. Confirmed 2026-12-25].

- H1 is the only hole with a pad. The other five have neither pad nor net, so no screw joins ground to the box a second time.
- **A leak from a coil to the box therefore finds no way back** except through 1 MΩ. The yearly insulation check stays the only way to see it.
- 1 kV and 800 V parts: a spark of 15 kV from a person puts about 225 V on them [C, slow design].

**For the layout, from the slow design (BL-39):**
- **Around H1, under washer and standoff: only `CHASSIS` tracks,** on every layer. No other net's copper, no pour, no via. R1 and C1 stand beside it.
- Around the other five holes: no copper at all.
- The leads of the six transistors come through 3 mm above the bracket's foot, which is bonded to the box: cut them to 1.5 mm, insulating sheet between (specification, 9.4).

**Does anything tie 0 V to the box a second time? Not on the board,** by the netlist and the makers' sheets:

| What meets the box or the bracket | Why it doesn't |
|---|---|
| Tabs of the six transistors at the bracket | Insulated, and all are drains, not 0 V. **A torn insulator puts a coil or a pass transistor's drain on the box,** through 1 MΩ to 0 V |
| Temperature sensor's lug | 2.7 kV from its leads [V] |
| Fiber ports, option T | Plastic; only options C and M conduct [V]. Their pins 1, 4, 5 and 8 are open here |
| Knob | 2,500 V [V] |
| Plugs | No pin on `CHASSIS` |

**Outside the board, to be kept so when the box is built:** the shield of the pack cable goes to the box or to 0 V, never to both; motor, encoder, buttons and feedthroughs give 0 V no way to the box. **Measure it on the first box:** 1 MΩ between 0 V and the box, not less.

## KiCad's electrical check
**No message, with every rule on,** also the four that KiCad leaves out by default. So there is no warning to explain.

## What joins the sheets
- **220 nets, 421 parts, 1,189 pins.** 116 pins are open, each with a reason: 42 at the FPGA and 13 at the microcontroller as their pin plans say, the rest unused outputs, empty contacts and pins the maker leaves open.
- Each signal of `signals.csv` lies on exactly the sheets named there. Apart from them only eight supplies join sheets, and `COIL_B1` and `COIL_B2`, which run from 3b to the motor's plug on 3a (the script counts 3a and 3b as one sheet).
- **No net is driven from two places,** also not through resistors, except the gate of each pass transistor. There limiter and hold transistor both pull down, on purpose.

## Section 8 of the specification
`faults.csv` names nets and parts for each of its 92 rows and one more, which the specification gets next (the power button's wire on a button's wire). The script checks that they exist and that no row is missing. **It can't check that the choice is right:** that is for the review.

- Six rows lie outside the board: tongue or rotor, clamp screw, wrong tube, tube burst, false light, pulse seen twice.
- **No row asks for a part that isn't drawn.**

## Number of parts
**421 footprints. The placement trial now takes exactly these parts,** from the netlist by way of [`bom.csv`](bom.csv): 48 % of the board, no overlap ([`parts-list.md`](parts-list.md)). The first trial of the specification (9.4) had 462, counted by hand.
