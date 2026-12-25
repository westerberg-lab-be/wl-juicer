# Parts of the fast pump: symbols, footprints, pins

Task 1 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). 60 parts have a symbol, a footprint and pins read from the maker's sheet. **56 of them have been read twice, independently, and both readings agree on every pin (2026-12-25). AO3400A, MIC2091-1 and the two parts from board to box came later and have been read once;** the second reading is open. Parts dropped with the rewrite of 2026-12-24 are out of all tables.

| File | What |
|---|---|
| `pin-table.csv` | Every pin of every part whose sheet was read: number, name, function, type, sheet and page. The pages are those of the PDF. Parts with `on_board` = no are wired, not soldered, and have no symbol |
| `sheets.csv` | The sheets: edition, date, the maker's address, and the checksum of the copy that was read. The sheets stay out of the repository |
| `parts.csv` | Per part: maker, order number, DigiKey number, where the drawing and the footprint come from |
| `wl-fast.kicad_sym`, `wl-fast.pretty` | The library. Written by `../gen/gen_parts.py`; don't edit by hand |

**Checks, all from any folder:**
| Script | Shows |
|---|---|
| `../gen/check_parts.py` | Symbols and footprints against the pin table and the makers' land patterns. `--plant` plants 21 faults and shows that each is found |
| `../gen/kicad_check.py` | KiCad's own electrical and board check with every part placed once |

## The two readings
The second reader made each pin table from the sheets without seeing this one; the two were compared by script.
| Read | Parts | Result |
|---|---|---|
| 2026-12-24 | 30, some of them dropped since | Same on every pin |
| 2026-12-25 | The 38 that came later | Same on every pin. Also the hole patterns of the JST plugs, the screw terminal and the fuse holder: pin 1, side and pitch |

Differences only in spelling, in our own numbers where the maker prints none, and in tabs listed as rows of their own. Changed after its reading, pins the same in the sheet: BAT54 (order number NSVBAT54LT1G), IRF4905 (newer sheet, Rev. 2.2), temperature sensor (NTCALUG01T103FA instead of ...F, same sheet and table).

**JTAG pins of the FPGA:** TMS, TCK, TDI and TDO stand in the table as bidirectional, although as JTAG pins each has one direction (TDO out, the others in). That is on purpose: they are also ordinary ports of bank 0, and the symbol needs a type that fits both uses. KiCad's check therefore won't notice a JTAG line wired the wrong way round; check the programming plug by hand.

**Tabs and lugs:** the IRLZ44N's tab is its drain, as with the IXTH75N10L2, so both need insulation on the heat bracket. The temperature sensor's lug is insulated from both leads.

**Where the maker prints no pin numbers, they are ours,** and the row says so: the tab of the TPS7A4501, two-lead diodes and capacitors, screw terminal, pin headers, fuse and its holder, temperature sensor.

## Footprints of our own, and why
KiCad's own is used unchanged where it fits the sheet (`parts.csv`). These differ:
| Part | Reason |
|---|---|
| IXTH75N10L2, TO-247 | Hole 1.8 mm. The largest lead is 1.61 mm across its corners; KiCad's hole is 1.5 mm |
| IRF4905, IRLZ44N, TO-220 | Hole 1.3 mm. Lead up to 1.18 mm across, KiCad's hole 1.1 mm |
| SQM120P04-04L, TO-263 | Lead pads 1.26 mm wide. Vishay asks for at least 1.257 mm, KiCad has 1.1 mm |
| TPS7A4901, HVSSOP-8 | Pads 0.45 mm wide as printed. KiCad's 0.5 mm leave a gap of only 0.15 mm. TI prints two drawings, DGN0008D and DGN0008G: their lands are the same, 1.57 × 1.89 mm in the middle |
| WSL2512, 5 mΩ | Pads as printed; KiCad's general 2512 is smaller |
| WSR5, 0.10 Ω, 4527 | KiCad has none |
| TPS7A4533, SOT-223-6 | Lead pads 0.65 mm wide as printed, KiCad's 0.6 mm |
| LTST-C170KGKT | Pads 1.2 × 1.2 mm as printed |
| OSTTC022162 | KiCad has none |
| **3557-2, fuse holder** | KiCad has none. Hole 1.7 mm: Keystone prints 1.6 mm for legs that are 1.57 mm wide, and 0.08 mm of tolerance would leave 1.52 mm |
| **Fiber ports, HFBR** | **Hole 1.15 mm.** Broadcom asks for at least 1.02 mm finished, PCBWay holds ±0.08 mm: 1.07 mm at least |
| JST plugs | Holes 0.1 mm above JST's smallest (XH 1.0 and with 2 pins 1.05, PH and PHD 0.8, VH 1.75 mm), so that JST's smallest hole stays after the same tolerance |

**Bottom views:** ECS and Broadcom number their pins as seen from below. The footprints are the mirror image, checked by hand against ECS Figure 1 and the Broadcom sheet, pages 9, 19, 25. With the port to the right, pin 1 is at the top on the back row, 8 beside it toward the port.

## What the inputs take
Limits from the sheets, for the rules in 3.1.1 of the specification.

**FPGA, LCMXO2-1200HC (FPGA-DS-02056 v4.7, July 2026, PDF pages 49 and 50): no input takes 5 V.** Same limits as in the edition of 2013.
- Absolute maximum −0.5 to 3.75 V on supplies, inputs and pins switched off; on SCL and SDA (pins 86, 85) −0.25 V at the low end. Beyond that only for less than 20 ns.
- Without supply it is made for a signal at its inputs: at most ±1 mA leaks for 0 V up to the highest valid high level, in any order of the supplies, if they rise steadily. The internal clamp diode must be off.
- After a supply dip the supplies should stay at 0 V for 200 µs before they rise again.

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

## The buffer and the 5 V logic
- **5 V to 3.3 V: SN74LVC541A,** eight channels, one chip. Inputs up to 5.5 V at any supply, 0 V included; without supply at most ±10 µA flows at an input or output with 5.5 V on it (SCAS298O, `Ioff`). Two chips, one for each of FPGA and microcontroller, each on its own chip's 3.3 V. Three channels are used in each: encoder A, B, Z.
- **It needs fast edges.** A slow input can make it oscillate. So the encoder's lines, with their filter, go through a Schmitt gate first. **One SN74AHCT14 is enough:** three gates, or six with two in a row so that nothing is inverted.
- **3.3 V into 5 V logic: SN74HCT08,** which takes 2.0 V as high. One case is enough, with none of its four gates spare: "run" A, "run" B, the light, and "start" as the 5 V driver of the current offset.
- **SN74AHCT14 is at the edge of the rule:** it switches at 1.9 V at the latest on 4.5 V, but at 2.1 V on 5.5 V. A 3.3 V signal has room enough; a signal of exactly 2.0 V has none.

## Plugs that must not be exchanged
**The temperature sensor has its own kind of plug,** B8B-PHDSS: two rows of 4 at 2.0 mm, two pins used. All other plugs have one row, at 2.0, 2.5 or 3.96 mm. The mating half is PHDR-08VS with SPHD-002T-P0.5 contacts (AWG 28-24, insulation 0.9-1.5 mm). The sensor's leads are AWG 26 with 0.93 ± 0.1 mm insulation, so a thin one can lie just below the contact's range: put a sleeve over it before crimping.

## Off the board
| Part | Order | Note |
|---|---|---|
| Phase fuse, 2 and spares | Littelfuse 0287005.PXCN, F4197-ND, 77,664 | Sits in the 3557-2 holder (36-3557-2-ND, 233,826). Littelfuse's site refused the download; the copy read is the one the author of the specification had |
| Temperature sensor | Vishay NTCALUG01T103FA, 56-NTCALUG01T103FA-ND, 4,265 | The version Vishay prefers, without a RoHS exemption. NTCALUG01T103F has the same data and only another finish on the wire ends. 10 kΩ ±1 %, up to 150 °C, lug for an M3 screw, leads 150 mm. The same with 500 mm leads and ±2 %: NTCALUG01T103G501A, 1,985 |
| Cap for the link of the fourth receiver | Sullins SPC02SYAN, S9001-ND, 1,164,569 | On PRPC002SAAN-RC, 2.54 mm |

## Sense resistors that fail safely: none found
Wanted: 2512, 0.40 Ω, opening without flame at about 8.8 W. The nearest is Stackpole FRC2512 (sheet of 2026-11-24): made to fuse, but it promises that only from 15 W, within 30 s; it starts at 0.47 Ω, drifts by up to 800 ppm/K, and its sheet says nothing about flame. None in stock. **Since 2026-12-25: two WSR5R1000FEA in series,** 5 W, whose sheet promises 15 W for 5 s (`phase.md`). The second, independent reading agrees.

## Stock, read 2026-12-24
| Wanted | Order | Why |
|---|---|---|
| SN74HCT14DR | SN74AHCT14DR, DigiKey, 197,337 | Own sheet read: same pins, same thresholds |
| STM32G081RBT6 | Itself, **Farnell 2980913, 8,112.** DigiKey has none | The symbol keeps DigiKey's number; buy it at Farnell |
| BAT54LT1G | NSVBAT54LT1G, DigiKey, 89,219 | Same sheet, automotive version |

## Sheets that could not be had
The sites of Phoenix, Molex, Würth and Nexperia refuse the download, Panasonic's timed out, and DigiKey has no copy. So these parts were replaced: screw terminal by On Shore, Micro-Fit by JST XH, headers by Sullins, SN74HCT14 by TI's SN74AHCT14, 2200 µF by Rubycon.
