# Parts list

Task 10 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **Nothing is ordered, and no quote has been asked for.** The board isn't ordered before the lever test (P2).

| File | What |
|---|---|
| [`bom.csv`](bom.csv) | **The board, from the netlist:** 89 lines, 410 fitted parts for one board, how each is mounted. DigiKey first; the microcontroller from Farnell |
| [`off-board.csv`](off-board.csv) | Everything else in and on the box, written by hand, with the place where each part was chosen |
| [`stock.csv`](stock.csv) | Stock and state of every order number, **read 2026-12-25** |

`../gen/gen_bom.py` writes the first and the last (`--stock` asks DigiKey and Farnell). It finds a part without an order number, a number that belongs to another part, a part that is sold out or no longer made, and compares its count with kicad-happy's. `--selftest` plants 6 faults.

**Order by the lab's standard:** 5 boards, 1 of them assembled, at PCBWay. So `per_board` is also the quantity for the first order; the assembler's extra pieces for small parts are not in it.

## Cost, one juicer, without VAT
**About €1,470, ±€150; comparable with the earlier €1,350: about €1,390.** No firm price: nothing was quoted.

| | | How sure |
|---|---|---|
| Parts on the board | about €340 | Read at DigiKey and Farnell, 2026-12-25; the two 0.1 % resistors of that day's change are missing, well under €1 |
| Off the board, as far as DigiKey and Farnell have it | about €514 | The same, with whole strips of 100 crimp contacts; the box is in it |
| Pump head and tube | about €343 | **From the documents,** a distributor's price of 2026-12-24, not read again; 5 m of tube |
| Shaft adapter, block, heat bracket, pack carrier, gasket | about €165 | **From the documents, estimated** |
| Bare boards (5), wire, screws, insulating sheets, unions | about €110 | **Estimated here** |
| **Total** | **about €1,470, ±€150** | Nearly all of the ±€150 comes from the estimated lines |
| Of that for the fourth fiber's port, which the €1,350 leaves out | about €80 | |
| **Comparable with the €1,350 (±€150) of the specification (13)** | **about €1,390** | €40 more, inside both uncertainties |

**In neither total:**

| | |
|---|---|
| Two packs, two plates, one charger | about €595, **from the documents,** dealers' prices, not read again |
| Four fiber cables | about €70, estimated |
| **Assembly of one board at PCBWay** | **Not known.** 410 parts, 73 of them through hole or by hand; needs a quote, and the owner's word first |

With packs, plates, charger and cables about **€2,140, plus the assembly.** Single prices stay out of this public document.

## Mounting
- **By hand, after the heat bracket is screwed on:** 2 pass transistors, 4 low-side bridge transistors.
- **The four fiber ports** are soldered with their faces held in one plane, as in the slow design. **Its fixture has three places; the fast pump needs one with four.** Not drawn yet.
- Not fitted: the two links beside the phase fuses (for the bench).

## Low stock, and second sources
| Part | In stock | Second source |
|---|---|---|
| **Motor NEMA23-22-02PD-AMT112S** | **DigiKey 5,** Farnell 0 (from 10 pieces) | **None.** The longer 31-01PD (11 in stock) has 1.1 Ω, 3.82 mH and 2.8 A instead of 0.5 Ω, 1.2 mH and 4.2 A: another drive design. **One juicer needs 1; a spare would have to be bought with it** |
| Buffer capacitor | 157,428 | No longer low: Rubycon ZLH instead of Panasonic (35) |
| Pump head and tube | not at DigiKey or Farnell; stock not read | None looked for: another head has other dimensions and another dose |
| Box Hammond 1550N | DigiKey 30, Farnell 52 (1823043) | Two sellers of the same box. The black 1550NBK (26 and 10) is painted, so the lid and wall wouldn't make contact without scraping |
| Volume knob P16NP103MLB15 | 84 | **P16NP103MAB15, 2,035:** same sheet and size, linear instead of logarithmic. Quiet settings then lie closer together |
| Microcontroller STM32G081RBT6 | **DigiKey 0, Farnell 8,112** (2980913) | The G071 has the same case but no random-number generator, which `conf` needs (specification, 5) |
| **Metal fiber cap DSTCP-RSTADPTN** | **5;** one juicer needs 2 | DSTCP-RSTADPTS, stainless steel, dearer |
| 10 µF 50 V CL32B106KBJNNNE | 50; one board needs 7 | The same part at Farnell, 47,269 (4539182) |
| Pass transistor IXTH75N10L2 | 113 | The same part at Farnell, 40 (4757900) |

All other lines have enough for five juicers.

## Still open before an order
1. **Feedthroughs for the packs' wires:** the slow design's 4400-093LF bears 10 A; the fast pump draws up to 9 A. Not decided for this pump.
2. Holder of the 10 A fuses at the packs, pack plates, charger: not chosen.
3. Power switch and latching PURGE button: taken from the slow design; the specification gives no numbers.
4. Insulated feet: not checked against this box's weight.
5. **The conductive gasket for the lid:** Hammond's own two are EVA foam and silicone [Farnell's description], so neither conducts.
6. Parts to drawing: heat bracket, wall, adapter, block, sounder's holder, pack carrier, the seating fixture.

## Fiber
**Four cables ST to ST, 50/125 µm only (OM2, OM3 or OM4), never 62.5/125.** At the far end 2.7 dB are left for the length and all plugs together ([`ports.md`](ports.md)).

## Placement with this list
`../placement/place.py` takes its parts from `bom.csv`, so from the netlist: **all 418 footprints are placed, none overlaps, and KiCad's own check agrees** (it reports only silkscreen, which isn't part of a placement). A resistor pushed onto its neighbour is found (`plant`).

| | |
|---|---|
| Filling | 48 % of 24,030 mm², 1,216 pads, 5.1 per cm² |
| Hottest parts to the sense resistors | 3.0 mm |
| Copper of each sense resistor, one outer layer | 10.4 to 11.0 cm² |
| The two pull-ups at the request line, and at PRIME | 39 and 67 mm apart (10 wanted), checked; `plantpair` puts one pair side by side |
| Free copper on top round each 5 V regulator | 16.3 and 17.5 cm² (10 wanted); 74 mm apart |
| Speaker's plug to the buttons' plugs | at least 80 mm, checked |
| Power button's plug to the other buttons' and the float's | at least 40 mm, checked |

**It is a trial, not a layout:** parts are sorted by sheet and size, capacitors don't stand at their pins, nothing is routed. The 2500 mm² below each 5 V regulator aren't checked.
