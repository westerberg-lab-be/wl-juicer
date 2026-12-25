# Parts of the fast pump: symbols, footprints, pins

Task 1 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **Not finished:** 26 parts are done, others wait for a maker's sheet (below), and the second, separate pin table is still to be made.

| File | What |
|---|---|
| `pin-table.csv` | Every pin of every part whose sheet was read: number, name, function, type, sheet and page. The pages are those of the PDF. Parts with `on_board` = no are wired, not soldered, and have no symbol |
| `sheets.csv` | The sheets: edition, date, the maker's address, and the checksum of the copy that was read. The sheets stay out of the repository |
| `parts.csv` | Per part: maker, order number, DigiKey number, where the drawing and the footprint come from |
| `wl-fast.kicad_sym`, `wl-fast.pretty` | The library. Written by `../gen/gen_parts.py`; don't edit by hand |

**Checks, all from any folder:**
| Script | Shows |
|---|---|
| `../gen/check_parts.py` | Symbols and footprints against the pin table and the makers' land patterns. `--plant` plants 14 faults and shows that each is found |
| `../gen/kicad_check.py` | KiCad's own electrical and board check with every part placed once |

## Footprints of our own, and why
KiCad's own is used unchanged where it fits the sheet (`parts.csv`). Six differ:
| Part | Reason |
|---|---|
| IXTH75N10L2, TO-247 | Hole 1.8 mm. The largest lead is 1.61 mm across its corners; KiCad's hole is 1.5 mm |
| IRF4905, TO-220 | Hole 1.3 mm. Lead 1.08 mm across, KiCad's hole 1.1 mm |
| SQM120P04-04L, TO-263 | Lead pads 1.26 mm wide. Vishay asks for at least 1.257 mm, KiCad has 1.1 mm |
| LTC6994, TSOT-23-6 | Pads as printed by the maker; KiCad's reach too far under the body |
| TPS7A4901, HVSSOP-8 | Pads 0.45 mm wide as printed. KiCad's 0.5 mm leave a gap of only 0.15 mm |
| WSL2512 | Pads as printed; KiCad's general 2512 is smaller |

## What the inputs take
Limits from the sheets, for the rules in 3.1.1 of the specification.

**FPGA, LCMXO2-1200HC (DS1035, June 2013, PDF pages 42 and 43): no input takes 5 V.**
- Never above 3.75 V, on any pin.
- Without supply it is made for a signal at its inputs: at most ±1 mA leaks for 0 V up to the highest valid high level, in any order of the supplies, if they rise steadily.
- To be read again in the current edition, FPGA-DS-02056.

**Microcontroller, STM32G081RBT6 (DS12231 Rev 5, pages 43-49, 56, 57):**
| Pins | With 3.3 V supply | Without supply |
|---|---|---|
| PA4, PA5 (the analog outputs) | 3.6 V, **not 5 V** | **0.3 V** |
| Reset, PF2 | 3.6 V | **0.3 V** |
| PA8, PB15, PD0, PD2 | 5 V | 5 V, never above 5.5 V |
| All other port pins | 5 V, only with the internal pull resistors off. As an **analog** input less: never above 4 V, and no more than the converter's reference to be read | **3.6 V, not 5 V**; damage above 4.0 V |

- So a 5 V signal must not go straight to the microcontroller, although its pins are called 5 V tolerant: with 3.3 V missing it is above the limit. That confirms the rule with the buffer.
- No pin may take current above its supply. Below ground at most 5 mA, and none at PA6, PB0, PB3, PC0.
- PC13, PC14, PC15: at most 3 mA, slow, never as a source.

**Others**
| Part | Input |
|---|---|
| FRAM FM25CL64B, both oscillators | At most their own supply plus 0.3 V: only from chips on the same 3.3 V |
| TC4427A | At most its supply plus 0.3 V; high from 2.4 V |
| LTC6994 | High only from 0.7 × its supply, **3.5 V on 5 V. A 3.3 V signal doesn't switch it** |

## The buffer and the 5 V logic
- **5 V to 3.3 V: SN74LVC541A,** eight channels, one chip. Inputs up to 5.5 V at any supply, 0 V included; without supply at most ±10 µA flows at an input or output with 5.5 V on it (SCAS298O, `Ioff`). Seven channels are needed: "permit" back, "cut-off now", trip line, encoder A, B, Z, thermal switch.
- **It needs fast edges.** A slow input can make it oscillate. So the thermal switch, with its filter, goes through a Schmitt gate (SN74HCT14) first.
- **3.3 V into 5 V logic: 74HCT74, SN74HCT32, SN74HCT14.** The first two take 2.0 V as high.
- **SN74HCT14 is at the edge of the rule:** it switches at 1.9 V at the latest on 4.5 V, but at 2.1 V on 5.5 V. A 3.3 V signal has room enough; a signal of exactly 2.0 V has none.

## Waiting for a sheet
FPGA, IRLZ44N, 5 V regulator TPS7A4501, AND gate SN74HCT08, 12 V Zener, 2200 µF capacitor, and all connectors, switches and test posts. Until then the placement trial uses KiCad's own footprints for them.

**Not chosen yet:** 3.3 V regulator, reference, 470 µF, 5 mΩ rail resistor with its order number, clamps, lamps, small parts.
