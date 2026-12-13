# wl-juicer board floorplan (main-plan Task 12, Steps 1–3, 2026-12-08; fix rounds 1 and 2, 2026-12-12 and 2026-12-13; Step 9n Part 1, 2026-12-13)

**Status: a draft placement for the owner to review and adjust.** It is not routed. No zone is
filled, and the layout EMC pass has not been run.
- Step 4 (routing) is the owner's.
- Steps 5–6 come after routing.

> **Step 9n is half done.** Part 1 (2026-12-13) changed the circuit: the pump, the 675 Hz clock, the
> pass devices and their heatsinks, and an index gate. The parts are placed on this same outline. **Part 2 replaces
> the outline** with 175 × 140 mm for the owner's enclosure, the Multicomp Pro HQ011EMS, and moves the BNCs.
>
> **Part 1 moved more than its new parts.** The generator places the logic packages by annealing over the
> nets' lengths, and any change to the netlist runs it again. 110 existing parts therefore moved: the 74HC
> packages, and the passives that follow them. SW5, the board's PURGE button, moved 19 mm with R52. The
> connectors, the drive corner and the BNCs did not move. Every placement test passes on the new placement, and the figures in this file are the
> new placement's. Part 2 places the board again on its new outline.
>
> **Fix round 1 moved them again.** The select headers and the encoder's input parts changed the netlist,
> so the annealing ran again: **146 existing parts moved** against 09d066e (the 74HC packages, U201 among them,
> their passives, SW4, SW5 and SW6; U51 and U52 now at (153, 86.5) and (173, 86.5), U34 at (153, 73.5), R59 at
> (148.0, 71.4)). The connectors, the drive corner, the BNCs and the step clock's U10 did not move. Every placement
> test passes on this placement, J6's new clamp checks with them. **The millimetre figures quoted in the tables below
> are 09d066e's and were not re-measured**; the tests, not this file, hold the limits. Part 2 places the board again.

**What exists:**
- **The board.** `hardware/juicer/juicer.kicad_pcb` is written by `hardware/gen/gen_juicer_pcb.py`
  from the committed netlist (`juicer.net`) and the footprint libraries. It holds 357 parts, 5
  holes and 3 fiducials, with no tracks except the two tie tracks of §6.1.
- **The design rules.** `juicer.kicad_dru` carries PCBWay's 4-layer minimums (§9).
- **The placement tests.** `tests/test_placement.py` checks every rule below that can be measured
  before routing. It reads the board with its own parser, and every check has a negative control.

**Regenerating.** Run `python3 hardware/gen/gen_juicer_pcb.py`; it is deterministic.
`test_committed_board_is_the_generators_output` holds the board to the generator. That test
retires once the owner starts moving parts by hand in KiCad. The rule checks in
`test_placement.py` do not retire: they read the board, whoever placed it.

---

## 1. Board outline: a working assumption (BL-14 is open)

**The enclosure is not chosen (design-review BL-14).** The outline, the hole positions and the
panel edge below are provisional. They are taken from what the spec and part-selection fix:
- the enclosure is die-cast aluminium and is the shield (spec §7.2);
- both BNCs, the M8 status receptacle (§11.3) and the coax route are on one wall;
- the battery conductors enter through four feedthroughs in the enclosure wall (spec §7.3);
- the ABD05 slot is 35 × 35 × 30 mm with 2 × M4 on a 27 mm diagonal (spec §6.4);
- the stainless outlet union is inside the box, bonded to it (spec §7.2, §8).

| | |
|---|---|
| Outline | **185 × 140 mm**, rectangle, origin top-left, y down |
| Layers | **4** (F.Cu, In1.Cu, In2.Cu, B.Cu), 1.6 mm |
| Holes | 5 × M3, unplated, no net (`MountingHole_3.2mm_M3`): H1 (4.5, 4.5), H2 (180.5, 4.5), H3 (4.5, 135.5), H4 (180.5, 70.0), H5 (180.5, 135.5). H5 is 15.3 mm from J4's centre pin and takes the push and twist of a BNC plug in that corner; the next nearest hole was 63 mm away. The nearest courtyard to any hole's centre is 4.5 mm (HS1's, to H1; the others are ≥ 5.7 mm), so H1 takes a screw head or washer up to 9 mm across with nothing to spare; a 7 mm M3 washer leaves 1 mm |
| Fiducials | 3 × 1 mm copper, 2 mm mask (`Fiducial_1mm_Mask2mm`): FID1 (180.5, 12), FID2 (4.5, 128), FID3 (100, 136). They are for PCBWay's assembled board (kicad-happy FD-001) |
| Panel edge | **y = 140** (bottom): J4, J5 and J12 |
| Feedthrough edge | **y = 0** (top): J1 and J3, which receive FL1/FL2 and FL3/FL4 |
| Fluid bay | off the **left** edge (x < 0): pump and motor, ABD05 slot, outlet union |

**Why this size.** The courtyards of the 347 parts of fix round 2, each grown by 0.25 mm a side, total about
12,750 mm² (with the barrels outside the edge). The first try, 170 × 125 mm, could not hold the 47 logic packages in rows with
routing channels between them; 185 × 140 mm can, at about half cover on that measure. The outline is
not tight. A smaller enclosure can take a smaller board by closing up the logic grid (§4).

**What to re-check once an enclosure is picked (BL-14):**
1. **Inner floor.** The board plus the fluid bay on its left (about 65 mm for the pump with its
   own motor and the ABD05 slot, drawn on Dwgs.User) has to fit. So does the cable bend
   room at J6, J7 and J8.
2. **Panel wall.**
   - The board must be able to stand 0.5 mm from the wall's inner face, with the wall flat and
     2.0–4.0 mm thick across all three connectors (§2). A die-cast box's draft angle or a corner
     radius can spoil that.
   - The BNC axis is 6.80 mm above the board. Check it against the wall's lip and the standoffs.
   - The panel also takes SW1, SW8 and SW9 (§6.8), which are not on the board.
3. **Hole positions** against the enclosure's bosses, and the standoff height.
4. **Lid clearance** over the tallest parts. These are the HS1/HS2 heatsinks (38.1 mm since Step 9n, 25.4 before) with Q12/Q19
   standing in them, the TO-220 bridges, and the VH/XH/PH headers. TP1/TP2
   and SW7 must stay reachable with the lid open (§6.7, §6.8).
5. **Feedthrough wall.** The four 4400-093LF feedthroughs sit in the wall above J1 (x 85.6–94.4)
   and J3 (x 117.6–126.4); their leads must reach the VH plugs.
6. **Mounting case.** For mounting case A, check the second stainless union's position at the
   booth wall (spec §7.2).

---

## 2. One wall for J4, J5 and J12 (settled 2026-12-12)

The first draft had vertical BNCs, whose axis could not pass through the M8's wall. The owner chose
right-angle bulkhead BNCs, mounted on the board and fastened to the wall with their nuts. J4 and J5
are now **Amphenol RF 112487** (part-selection §16). All three connectors go through the panel wall.

**Each part's seat is 0.5 mm outside the board edge.** The wall's inner face is therefore at
y = 140.5, and `panel_connectors_seat_on_one_wall` holds the three to it.

| Part | What seats on the wall | From pad 1 to that face | Pad 1 at | Board edge to wall |
|---|---|---|---|---|
| J4, J5 | the body's shoulder | **12.29 mm, estimated**; the drawing does not dimension it (12.0–12.6 in three sources) | y 128.21 | **0.5 mm** (0.16–0.84 over that range) |
| J12 | the flange | 7.8 mm (the stock land's body step; drawing M8S-XXPMMR-SF8001 Rev C) | y 132.7 | **0.5 mm** |

- **The shoulder's true position is needed before the board freezes** (design-review BL-31, open). No
  sample is agreed; the maker's published figures are being searched for. If the shoulder is not at
  12.29 mm, change `BNC_SHOULDER_Y` in the generator; J4 and J5 then move and J12 does not. A
  wrong figure loads the solder joints when the nut is tightened.
- **Wall thickness: 2.0–4.0 mm.** J12 sets it. The BNC's 8.70 mm thread takes that with its washer
  and nut.
- **Cut-outs.** BNC: a hole of **at least** 12.83 mm with a flat **at least** 5.54 mm from its centre
  (the drawing marks both MIN.), centre 6.80 ± 0.5 mm above the board. Make the hole a little larger,
  never smaller. M8: 8.1 mm with a 7.1 mm flat. Both are from the makers' drawings. PRIME and PURGE
  (not on the board): Ø13.60 mm with a flat, 12.90 mm across it (part-selection §17).
- **Tolerance between the parts.** Three connectors fastened to one wall and soldered to one board
  share their errors. Bolt them to the wall, or to a drilled jig, before soldering.
- **J12 and the board's thickness.** Its drawing says "For pcb thickness max: 1.6mm". The stackup is
  1.61 mm nominal, and PCBWay's tolerance adds to that. The figure concerns the ground legs' reach
  through the board. What it rests on is being looked up (BL-31); a 1.2 mm board is the fallback.

---

## 3. Stackup (Step 1), and the domains it separates

PCBWay's standard 4-layer 1.6 mm stackup #1 (70 % residual copper), read on 2026-12-08 at
https://www.pcbway.com/multi-layer-laminated-structure.html. It is written into the board's
`(setup (stackup …))`.

| Layer | Thickness | Material | Use |
|---|---|---|---|
| F.Cu | 0.035 mm (0.5 oz plated to 1 oz) | | parts; signals; local pours |
| prepreg | 0.1855 mm | 7628 RC46 %, εr 4.74 | |
| In1.Cu | 0.035 mm | | **GND plane** (with the cut-outs below) |
| core | 1.030 mm | FR4, εr 4.6 | |
| In2.Cu | 0.035 mm | | **GND plane**, the same cut-outs |
| prepreg | 0.1855 mm | 7628 RC46 %, εr 4.74 | |
| B.Cu | 0.035 mm | | signals; rail pours |

The loss tangent (0.02) is an assumption; PCBWay's page does not give one. The finish is set
to "None" until it is chosen at order.

**Layer use (ruling R-L80).** Both inner layers are GND. Each outer signal layer
then sits 0.19 mm from a solid reference. The 1.03 mm core would make a GND/power pair a poor
capacitor anyway (kicad-happy's SU-003 concern). The rails (+5V, +3V3, VBAT, +5V_ABD) go as
wide traces or local pours on F.Cu/B.Cu. No board signal is faster than the 74HC edges and the
11.0592 MHz crystal.

**CK-001 was amended to fit this** (spec §7.5). It asked for the step clock on an inner layer, which
would cut a plane. The step clock now runs on an outer layer over unbroken GND.

**The domains.** These are nets and regions, not layers:

| Domain | Where | Joined to GND |
|---|---|---|
| **GND**, logic | everywhere not listed below | — |
| **GND**, motor corner | x 0–84, y 0–60: HS1/HS2, Q12/Q19, the eight TO-220 bridge transistors, the drivers, the bulk capacitors and J7 | at one point: the moat's single opening, x 84–85.5 at the top edge (y 0–9), beside J1's GND |
| **CHASSIS** | the cable side, x 122–185, y ≥ 115.5 (below U6/U9's gap), the BNC shells and J12's shell. The island starts at x = 122 so that it takes in R13 and C22's CHASSIS pads | only through R13 ∥ C22, which straddle the gap line at (124–128, 114.5); and at RF through the four feedthroughs |
| **RWD_RTN / WIT_RTN** | each BNC loop | to CHASSIS only through NT1/NT2, at its own shell |
| **GND_ISO** | the status-link island around J12 and U57's side 2, x ≈ 68–85, y ≥ 120 | never (ISO7710) |

---

## 4. The floorplan

```
 y=0  ┌──────────── feedthrough wall: FL1/FL2 → J1   FL3/FL4 → J3 ─────────────────────────┐
      │ H1  HS1 [Q12]   HS2 [Q19]  │o│ J1 F2   J3 F3                             H2       │
      │  C84 R69  C87 R80          │p│  D2 Q2   D3 Q5            Q1             FID1      │
      │  Q8..Q11  Q15..Q18 (bridges│e│  R15 U4  R16 U5                                   │
      │  U53 Q6 Q7 Q13 Q14 Q20     │n│                          U1 (+5V)  U2 (+3V3)       │
      │ J7 MOTOR          ← MOAT ──┘ │  U38 U30 U21 U25 U26 U29 U22 : logic grid         │
 y=60 ├──────────────── moat (all 4 layers) ─┘   U10 Y1 U41 U51 U52 (step clock)             │
      │ J6 enc  U43 U44     J11 SWD   TP1 TP2  SW7  U50 U55 U27 U34 U28 U16           H4    │
      │ J8 ABD05 Q3 U3  U40 U33 U56 (MCU)  U54 U36 U13 U23 U12 U18 U11 U19 U20              │
      │ J9 J10  U45 U47 U42 U39 U37 U35 U8   SW2 SW3 (presets)  U24 U14 U15 U7  U17+timers  │
      │ SW4 SW5 SW6  U46 U49 U31 U48 U32   U57 (ISO7710)   R13 C22 ── U9 ──── U6 ─── │ y=114.5
      │ H3 FID2        [GND_ISO island]  J13 J14 (panel leads)  FB2 TVS2 D5 NT2  FB1 TVS1 D4 NT1 H5 │
 y=140└──────────── panel wall: J12 (M8, x 74)  ············  J5 (x 141)     J4 (x 167) ────┘
```

The board's left edge faces the fluid bay. J6 (encoder), J7 (motor) and J8 (ABD05) are on it,
in that order of distance from the pump. Off-board parts are drawn on Dwgs.User:
- **BT1/BT2** stand on the two S-7000F plates outside the enclosure, beyond the feedthrough
  wall. The plates are drawn above y = 0, with a label saying they are outside.
- **FL1–FL4** sit in the feedthrough wall, directly above J1 and J3.
- **The pump, with its own NEMA 14 motor (Step 9n)** is in the fluid bay, level with J7 and J6.
- **The ABD05 slot** (35 × 35 × 30 mm, 2 × M4 on a 27 mm diagonal) is in the fluid bay, level
  with J8.
  - The first boards ship without the sensor (spec §6.4). A printed dummy block of the same
    footprint holds the tube at the same channel height.
  - The tube drops into the channel on its top face; the cable leaves its bottom face.
- **The tube route.** The bottle is outside. The inlet leads to the pump head, then the ABD05
  channel (or the dummy), then the stainless union at the panel wall, then out of the box.
  - The draft puts the union at the **panel wall, at the fluid bay's lower corner** (x ≈ −24).
    The delivery line then leaves on the coaxes' route (spec §7.2: both coaxes run the same
    route; the delivery line goes to the same booth).
  - The spec does not name the union's wall. This is an assumption to re-check with the
    enclosure.

**Packing.** The anchored parts (§6) are placed by hand-chosen coordinates in the generator.
The rest are packed automatically:
- **Logic packages** go on a regular 10 × 13 mm grid. The regular rows leave even routing channels.
  - Which package takes which slot is chosen by simulated annealing from a fixed seed
    (`assign_logic`), to make the total net length least, with the step clock's three nets
    weighted most, then `REWARD_IN_RAW`.
  - The first draft filled the slots in schematic order. The change cut the sum of all signal
    nets' minimum trees from 11.9 m to 8.8 m. Fix round 2 gave back 0.5 m of fix round 1's 8.3 m to bring
    `REWARD_IN_RAW` and STEP in.
- **Each two-pin part** goes to the free spot nearest the pad it shares a signal net with.
- **Each IC's own 100 nF** is paired with it one to one (the schematic draws one beside each) and
  goes first, its supply pad at the IC's supply pin. All 50 ICs on +5V or +3V3 have theirs within
  1.4 mm.
- **The other supply capacitors** (bulk) go to the rail pin of the nearest IC on their own sheet.

The grid is a starting point, not an optimisation. The owner will move parts for routing.

---

## 5. Placement rules, measured (Step 2)

Every row with a test name is asserted on the written board by `tests/test_placement.py`. Each
of those checks is also run against a copy of the board mutated to break that one rule, and must
fail there (`test_negative_control[…]`; `test_every_check_has_a_negative_control`). Rows marked
**recorded** cannot be measured before routing; §7 lists them for Steps 4–5.

| Rule (source) | Placed | Measured | Test |
|---|---|---|---|
| Board: 4 copper layers, 185 × 140 outline, PCBWay #1 dielectrics (Step 1) | | | `outline_and_stackup` |
| Every pad inside its own courtyard (Task 4 suite) | | | `courtyard_encloses_pads` |
| No pad overlaps another part's pad (Task 4 suite) | | | `no_pad_overlaps_another_parts_pad` |
| Nothing inside another part's hole (Task 4 suite; the `wl-shook` 9.65 mm hole) | | | `nothing_inside_another_parts_hole` |
| No two courtyards overlap, except **Q12 with HS1 and Q19 with HS2**, which are bolted together. The same two pairs, and no others, are exempt in the hole check, in the generator and in KiCad's DRC | | | `no_courtyards_overlap` |
| **Q12 and Q19 on their heatsinks' webs:** tab to web 0–0.5 mm, body inside the pocket, leads inside the web's notch | Q12 (24.46, 11.28), Q19 (61.46, 11.28) | **0.23 mm**, the Sil-Pad's thickness | `pass_devices_sit_on_their_heatsinks` |
| **J4, J5 and J12 seat on one wall** 0.5 mm outside the edge (§2) | J4 (167, 128.21), J5 (141, 128.21), J12 (74, 132.7) | 0.5 mm each | `panel_connectors_seat_on_one_wall` |
| A mounting hole by the BNCs, ≤ 20 mm | H5 (180.5, 135.5) | 15.3 mm from J4 | `mounting_hole_by_the_bncs` |
| Copper ≥ 0.3 mm from the edge (PCBWay); every courtyard on the board except J4, J5 and J12's barrels, over the panel edge only | | | `board_edge` |
| **R-L60 test 1:** each tie's CHASSIS pad tracked ≤ 5 mm to its own BNC's shell pad; no CHASSIS zone on that pad | NT1 → J4, NT2 → J5, 1.0 mm F.Cu tracks; the test adds up bends | **4.16 mm** each | `tie_tracks` |
| **Clamps at the ties:** each BNC clamp's and TVS's anode ≤ 3 mm from its loop's tie pad, so a strike goes TVS → tie → shell | D4, TVS1 at NT1; D5, TVS2 at NT2 | 1.39 mm (BAT54), 1.89 mm (TVS) | `clamp_anodes_at_the_tie` |
| **The GND–CHASSIS bond** stands across the line: R13 and C22's GND pads on the logic side, CHASSIS pads inside the island | R13 (124, 114.5), C22 (128, 114.5), both rot 270 | | `bond_straddles_the_line` |
| **R-L60 test 2:** a gap band ≥ 1.0 mm under U6 and U9, between pins 1–2 and 3–4, with no copper of any net on any layer; a rule area forbidding tracks, vias and pour on all four layers | U6 (169, 114.5) rot 90, U9 (143, 114.5) rot 270, both with their cable side down | band 1.0 mm (tested); rule areas **2.0 mm** across the barrier, 12 mm long | `coupler_gap` |
| **R-L60 test 3 / ES-001, ES-002:** every clamp and TVS ≤ 10 mm, found by net, and **measured from the clamp's pad to the same net's pad on the connector**, the worst of its nets. On J13 the clamp also comes before the 470 Ω | D4 → J4 6.69, TVS1 → J4 5.94; D5 → J5 the same; **D1 (PTVS5V0S1UR,115, CFP3) → J8 5.25**; D11 (TPD2E1B06) → J12 5.20; D10 → J12 7.38; D12 (TPD2E1B06) → J13 **4.45 mm** | as placed. Fix round 1 measured to the nearest pad of any net, which gave D12 1.38 mm from the wrong side of J13 | `clamps_at_connectors` |
| **R-L60 test 4 / BE-003:** no GND via within 10 mm of a BNC's origin | no vias yet | | `no_gnd_via_near_bnc` |
| **Nothing internal on the cable side:** every pad, track, via and zone on every layer, from the gap line to the panel, is CHASSIS or one of the loops' own nets. A rule area named "cable side" and a DRU rule make KiCad's DRC say the same while routing (fill the zones first; DRC does not see an unfilled pour) | x 122–185, y 114.5–140 | | `nothing_internal_on_cable_side` |
| **ISO-KO:** no copper between the ISO7710's pin rows; rule area on all layers | U57 (75.75, 116.7) rot 270; area 10.8 × 7.25 mm | | `isolator_rows` |
| **ISO-KO:** GND_ISO island copper ≥ 8 mm from all other copper but CHASSIS (SLLSER9E §5.6, CLR/CPG for DW) | island around J12, D10, D11, R113, C102, U57 side 2 | | `island_clearance` |
| **ISO-KO:** In1/In2 cut back 8 mm round the island | rule area x 60–93.4, y 112.3–140, In1 and In2, no pour; and on F/B, no pour within 8 mm | | `inner_planes_cut_back` |
| **Motor corner (Step 1):** every drive-sheet power part inside x 0–84, y 0–60; no other part in it | HS1, HS2, Q12, Q19, Q8–Q11, Q15–Q18, the drivers, C84, C87, R69, R80, J7 | | `motor_corner` |
| **Motor corner's own return:** a no-pour moat on all four layers along the corner's right and bottom sides, leaving exactly one opening ≤ 10 mm, at the top edge | moat 1.5 mm wide; opening x 84–85.5, y 0–9, beside J1 | opening **9.0 mm** on each layer | `moat` |
| **R-L59:** D7, D8 and the timing R/C (R58 820k, C80 270n, R44, C43 220n) ≥ 30 mm from HS1/HS2 and the pass devices Q12/Q19, and ≥ 20 mm from the linear regulators U1–U3 | beside U17 at (173, 100), lower right | **121.0 mm** nearest to a heatsink or pass device (C43); **56.3 mm** nearest to a regulator (R58 to U2) | `timing_away_from_heat` |
| **Bypass:** every IC on +5V or +3V3 has a 100 nF of its own (none counted twice) ≤ 3 mm from its supply pin, copper to copper | 50 ICs | **1.38 mm** worst (U50) | `every_ic_has_its_own_bypass` |
| **D2/D3 at their pack nodes** (Step 9g, M-5): Schottky's pack pad ≤ 5 mm from the controller's VIN pin and ≤ 2 mm from its FET's drain | D2 at (98.8, 17), D3 at (130.8, 17) | D2 → U4.7 4.37, D2 → Q2 drain 1.24; D3 → U5.7 4.37, D3 → Q5 drain 1.25 mm | `pack_nodes` |
| **R15/R16 at the GATE pins** (M-5): copper ≤ 3 mm | R15 (104.9, 22.8), R16 (136.9, 22.8) | **1.47 mm** each | `pack_nodes` |
| **Kelvin VIN/SENSE** (4414fc pp.7–8, M-6): placement's share — VIN (pin 7) ≤ 3 mm from its FET's drain, SENSE (pin 6) ≤ 3 mm from its source | U4 under Q2, U5 under Q5 | U4.7 → Q2 drain 1.43, U4.6 → Q2 source 1.91; U5 the same | `kelvin_placement` |
| **D2/D3's GND pad** ≤ 10 mm from its header's GND pin (the surge's return) | D2 to J1, D3 to J3 | **9.42 mm** each; F2 and F3 stand between (§6.5) | `surge_return_to_the_header` |
| **CK-002:** STEP_CLK, GATED_STEP and STEP each < 100 mm. Before routing, the minimum spanning tree over a net's pads stands in for its length | U10, U21, U25, U26, U27, U34, U41, U50, U51; R59 at U34 (138.0, 84.4) | STEP_CLK **47.3**, GATED_STEP **30.9**, STEP **43.2 mm** (142.5, 69.8 and 180.9 in the first draft). The check also holds STEP to 60 mm | `step_clock` |
| **CK-003:** every pad of those nets and of the oscillator ≥ 10 mm from either BNC | | | `step_clock` |
| **The crystal at U10:** Y1, C33, C34, R24, R25 ≤ 8 mm from pins 10 and 11, each net ≤ 15 mm | Y1 (123.5, 62.4), right of U10 | OSC_IN 11.5, OSC_OUT 7.1, XTAL_MID 13.2 mm | `crystal_at_its_oscillator` |
| **Long runs brought in:** LDO3_IN ≤ 20 mm, each preset line DIP_BITn ≤ 70 mm, REWARD_IN_RAW ≤ 30 mm (100 kΩ pull-up, no capacitor, and it requests doses) | Q3, Q4 at U3; SW2, SW3 under the counters; U7 (157, 100.5) near U6 | LDO3_IN 12.0 mm (was 121), presets ≤ 51.0 mm (were 120–137), REWARD_IN_RAW **20.3 mm** (was 140 in fix round 1) | `long_runs` |
| **Regulator output capacitors** C7, C12, C17 ≤ 5 mm from U1's, U2's and U3's OUT pins (TI SLVS720F §11.1 item 4; design-review BL-35). TI gives no distance; 5 mm is this draft's | C7 (141.5, 34.4), C12 (166.0, 41.3), C17 (16.9, 84.2) | 1.12, 4.38 and 1.12 mm; U1's tab keeps C12 from coming closer | `regulator_output_capacitors` |
| **The board carries the netlist:** every part, value, footprint and pad net against `juicer.net`, without the generator | 357 parts | | `test_the_board_carries_the_netlist` |
| Kelvin traces separate, carrying no load current | — | — | **recorded** (§7) |
| **TP1/TP2** (Step 9j): side by side; no tall part within 8 mm; ≥ 25 mm from the BNCs and from U6/U9's cable side; R116 ≤ 5 mm from the MCU's pad | TP1 (73.25, 66.34), TP2 (79.25, 66.34), above U56; R116 at (76.25, 72.84) | 6.0 mm apart; 91.8 mm to the nearest BNC; R116 → U56 pad 38 **1.04 mm** | `test_points` |
| **BL-25:** J7 and J8 ≥ 20 mm apart, both labelled, each label clear of every part | J7 (5.15, 49.75), J8 (2.95, 81.0); silkscreen "MOTOR J7", "ABD05 J8 (not motor)" | ≥ 20 mm (tested) | `motor_and_sensor_headers_apart` |
| PCBWay minimums in DRC | `juicer.kicad_dru` | | `test_dru_carries_pcbway_minimums` |

The numbers come from `pytest tests/test_placement.py -k report -s`, which prints them from the
board.

---

## 6. Rationale, rule by rule

### 6.1 The isolation boundary under U6 and U9 (R-L60; spec §7.2, §4.1, §2.2)

- **One gap line serves both couplers.** U6 and U9 sit on one horizontal line, y = 114.5.
  - U6 is turned so its LED (cable side) faces the panel. U9 is turned so its phototransistor
    (cable side) faces the panel.
  - The cable side is therefore everything below the line between x = 122 and the right edge.
    That is one contiguous region for the CHASSIS island; the GND side lies above the line.
  - R13 and C22 straddle the same line at x 124–128, GND pad up and CHASSIS pad down. The
    single bond sits on the boundary it bonds.
- **Each loop is compact and lands at its own shell.**
  - The BNC's body covers the board from y = 125.3 to the edge, so the loop's parts stand in the
    7 mm between it and the coupler. The order runs centre pin → FB → R → TVS → clamp, then up to
    the coupler's cable-side pins.
  - Each tie (NT1, NT2) sits with its CHASSIS pad straight above its own BNC's ground pin, 4.16 mm
    away. A dedicated 1.0 mm F.Cu track joins them, and the generator writes that track. No
    CHASSIS zone may connect to the tie's pad except through it.
  - The TVS's and the clamp's anodes are at the tie's other pad. A strike's current then runs
    anode → tie → shell in a few millimetres and crosses nothing. In the first draft the tie was at
    the far end of the row.
- **J4 and J5 are 26 mm apart, centre pins 11.8 mm in from the panel edge.** Both coaxes run one
  route (spec §7.2), which keeps the loop between them small. Moving them changes only §6.1's
  rows.

### 6.2 The status link's island (ISO-KO; parent §7.5; part-selection §11.1, §11.4)

- U57 (ISO7710, SOIC-16W) stands with side 1 (pins 1–8) up, towards the logic, and side 2
  (pins 9–16) down, towards J12 and the panel.
- The island holds J12 (pads 1–3), D11 (TPD2E1B06, 5.2 mm from J12), D10, R113 and C102. The
  island's copper is at least 8 mm from all other copper. CHASSIS is the exception: J12's
  shell and the wall it clamps are the screen of the far side, not side 1.
- Rule areas implement the keep-out:
  - all four layers between U57's rows;
  - In1/In2 cut back 8 mm round the island, the cut starting 8 mm above side 2's pad edges;
  - F/B with no pour within the same 8 mm.
  D11's ground pins land on GND_ISO by island-only vias (routing).

### 6.3 The motor corner and its single-point return (Step 1)

- **What is in the corner.** The linear drive dissipates up to 11 W, and its bulk capacitance,
  its heatsinks and its current all stay in the top-left corner. HS1/HS2 lie along the
  feedthrough edge. Q12/Q19 stand inside their pockets, tabs on the webs, with the TO-220 bridges
  below.
  - The lead row is at the web's face + 0.23 mm (Sil-Pad 900S) + 2.665 mm (Vishay TO-220AB J(1),
    2.41–2.92). The leads take up that ± 0.26 mm when the tab is screwed down.
  - KiCad's TO-220 outline puts the tab's back 3.15 mm from the leads, so on F.Fab it overlaps the
    web by about 0.25 mm. The part does not. The drivers and J7 sit at the corner's far side.
- **The moat.** It is a 1.5 mm no-pour cut on all four layers (tracks may cross) along the corner's right side
  (x = 84) and bottom side (y = 60). It has **one opening, at the top edge (x 84–85.5, y 0–9),
  directly beside J1's GND**. The drive's return current therefore reaches the battery entry
  without crossing the logic ground.
- **The trade-off.** Five slow logic signals cross the moat between the
  phase logic and the corner: PHASE_A_DIR, NOT_PHASE_A_DIR, PHASE_B_DIR, NOT_PHASE_B_DIR and
  HOLD. U51/U52 sit right of the moat at (143, 73.5) and (163, 73.5), and U17 is far right. VBAT and +5V cross
  it too. A signal crossing a plane cut returns the long way round. Ruling R-L80 keeps the first
  option:
  - **Keep the opening at the battery entry, and route the five signals through it.** This is
    the draft's intent: route them up beside the moat on F.Cu and into the corner over the
    opening's 9 mm.
  - **Move the opening to y ≈ 27–40, where the signals cross.** The motor's return would then
    pass under the logic ground on its way to J1.
  - The drive current (0.67 A per phase, spec §5.1) against the milliamps of 74HC edges
    favours the first.

### 6.4 The timers away from heat (R-L59; spec §12 hold row, §14)

The BAT54 damping diodes D7 (HOLD_RCB) and D8 (GUARD_PULSE_RCB) leak more as they warm,
roughly doubling every 10 K, and that shortens the hold and guard timers. U17 and its timing
parts (R58 820k, C80 270 nF, R44, C43 220 nF) sit at the lower right, at (173, 100):
- **121–127 mm** from the nearest heatsink or pass device;
- **56 mm or more** from the nearest linear regulator (U2). The regulators are not in R-L59, but
  they dissipate too, and no source states how much. An earlier position, by the right edge at
  y = 50, put D7 beside U2 and was dropped for that reason.

The test's floors (30 mm and 20 mm) are this draft's choice; R-L59 asks for "away" without a
number. The cost is a longer HOLD trace to the motor corner.

### 6.5 The battery path (Step 9g; Step 9m, R-L75; 4414fc pp.7–8)

- **Each pack's cluster is in a row:** J1 → F2 → D2 → Q2 → U4 for pack A, at x ≈ 86–112, and
  J3 → F3 → D3 → Q5 → U5 for pack B, at x ≈ 118–144. Q1 is at x ≈ 160, with its soft-start parts
  (R14, C29, C30) at its gate; PWR_SW comes to R14 from J14.
- **D2/D3 at the pack nodes.**
  - Each MBRS540 (SMC) sits with its cathode on PACK_x, 1.24 mm from its FET's drain and
    4.37 mm from the controller's VIN pin.
  - Its GND anode faces J1/J3's GND pin, for the shortest, widest return. `power_path.py`
    models that return with no inductance, so it must be kept short (§7). It is 9.42 mm pad to pin,
    because the fuse holder takes the place beside the header. At roughly 1 nH/mm for a narrow track
    that is under 10 nH; a wide pour over the GND plane is far less.
- **R15/R16 are 1.47 mm from the GATE pins.** U4/U5 are rotated so that pin 7 (VIN) faces its
  FET's drain pad and pin 6 (SENSE) its source pads. That is what lets the Kelvin traces be
  short and separate.

### 6.6 The sensor rail and J8 (R-L79; BL-25)

- D1 (PTVS5V0S1UR,115, CFP3) is 5.25 mm from J8's +5V_ABD pin, inside ES-001's 10 mm. F1, U3, Q3 and Q4 sit
  beside it.
- J8's centre is 31 mm from J7's (26.8 mm courtyard to courtyard), and each is labelled on
  silkscreen. The housings differ in width
  (XH-4, XH-5), and J8 is empty on the first build.

### 6.7 TP1/TP2 (Step 9j; firmware Task 13 review 1)

- **Placement.**
  - TP1 (TP_BENCH, red 5000) and TP2 (GND, black 5001) stand 6 mm apart, centred above the
    MCU's top row.
  - R116 sits 1.04 mm from U56 pad 38, so the unprotected stretch of TP_BENCH_MCU is short.
- **Clearances.**
  - No connector, heatsink, TO-220, crystal or fuse holder comes within 8 mm. A grabber or an
    EZ-hook fits with the lid open.
  - They are 92 mm from the nearest BNC and far from U6/U9's cable side. An analyser's ground
    clipped to TP2 earths GND, and here it does so away from the CHASSIS side.
- **History.** The first draft put them on the corner's moat line; `motor_corner` caught it,
  and U56 moved down 6 mm.

### 6.8 The tube-reset button and the operator controls (part-selection §11.6, §17)

- **SW7** (B3F-1002-G, 4.3 mm) is at (92, 64). It sits inside the lid, mid-board, reachable
  only with the lid open, as §11.6 requires. Main-plan Task 14 (chassis) makes it recessed.
- **PRIME, PURGE and power are on the panel** (owner, 2026-12-12; spec §7.3).
  - **SW8** (PRIME) and **SW9** (PURGE) wire to **J13** (Micro-Fit 2 × 2) at (102, 126), turned so
    that its PRIME and PURGE pins face up the board. Their ESD array D12 stands there at (100.5, 120.65),
    4.45 mm away, and the 470 Ω resistors R117 and R118 come after it. They are in parallel with SW4 and SW5.
  - **SW1** (the power toggle) wires to **J14** (Micro-Fit 1 × 3) at (110.9, 123).
  - The two go to their switches as two separate cables (spec §7.3).
  - Both headers stand between the GND_ISO island and the CHASSIS island, on the logic side of
    each. Dress their leads away from the motor leads and from the BNCs.
  - The panel layout waits for the enclosure. All three switches go through the same wall as the
    BNCs or through the lid; the leads must let the lid open.
- **SW4–SW6** (PRIME, PURGE, health check) stay on the board, bottom left, for the bench.
- **SW2/SW3** (the DIP presets) are at (97–117, 94–118), under the counters they load.
- **J11** (SWD) is mid-board, not at an edge. Nothing stays on it during a session (spec §7.2).

---

## 7. Rules recorded for routing (Steps 4–5), not testable on an unrouted board

1. **Kelvin VIN/SENSE** (4414fc pp.7–8, M-6).
   - U4/U5 pin 7 is its own trace from its own FET's drain pad, and pin 6 its own trace from
     its own FET's source pad.
   - Neither may be taken from a shared PACK_x or VCELL pour, and neither may carry load
     current.
2. **D2/D3's GND return.** Make it the shortest, widest path to J1/J3's GND, with no
   inductance between (power_path.py's assumption).
3. **Clamp and TVS anodes** to their loop's return: short and wide. No GND via at any of them
   (ES-001/ES-002 as amended).
4. **The CHASSIS island.**
   - On every plane layer, the cable side (below y = 115.5, x ≥ 122, out to the panel) is
     CHASSIS or void. It must reach R13 and C22's CHASSIS pads. GND is pulled back above y = 113.5.
   - Stitching within 10 mm of a BNC is CHASSIS-only (BE-003). Nothing GND or +5V on the
     cable side.
5. **The moat.**
   - The five crossing signals of §6.3, and VBAT and +5V into the corner, cross over the
     opening (or the owner moves the opening; §6.3).
   - The corner's own GND pour on In1/In2 joins the logic GND only at the opening.
6. **GND_ISO island.**
   - Island-only stitching vias for D11's and J12's ground. No side-1 copper within 8 mm.
   - The In1/In2 cut-back stays when planes are poured.
7. **Thermal vias** under Q1, Q2, Q5 (SiRA01DP PowerPAK) and under U1, U2, U3 (TPS7A4501 DDPAK
   tabs). kicad-happy flagged all six (TV-001).
8. **U2's output capacitor.** C12 is 4.4 mm from U2's OUT pin, the longest of the three regulators. Keep its traces short and wide.
9. **Crystal Y1** (11.0592 MHz) and its 27 pF caps: a local GND pour under them (CK-004).
10. **The step clock** (CK-001 as amended): STEP_CLK, GATED_STEP and STEP on an outer layer, over
    unbroken GND, with no plane cut under them. STEP has 57 mm to spare against CK-002 as a minimum
    tree. Route it as a chain through its pads, not as a star.
    **The index gate** (U201, Step 9n) stands at the latches it feeds, with its select headers J201 and
    J202 and their pull-ups R204 and R208 round it (fix round 1: they replaced the 0R links). ENCODER_Z
    is a slow signal; keep it off STEP. A shunt must stay reachable with fingers or tweezers, because
    moving one is a step in spec §12; leave room above J201 and J202 for a shunt's grip.
    **The encoder's inputs** (fix round 1, review I-2): D201 and D202 (TPD2E1B06) within 10 mm of J6,
    each lead meeting its clamp before its 1k (tests/test_placement.py checks both); then R209–R211,
    C203–C205 and the Schmitt U202 with its 100 nF C202, between J6 and the logic. Keep the three
    channels' runs alike, and ENCODER_A/B/Z_RAW off the motor's phase tracks.
11. **Silkscreen.** KiCad reports 331 overlaps: reference text over pads and other references.
    These are library default positions; tidy them once parts stop moving.

---

## 8. Off-board parts and where they go

| Part | Where | Board side |
|---|---|---|
| BT1, BT2 (NP-F L-series 2S, port-less) | on two SWIT S-7000F plates, **outside** the enclosure, beyond the feedthrough wall | J1 (pack A), J3 (pack B), JST VH |
| FL1–FL4 (CTS 4400-093LF, 10 nF, 10 A) | in the feedthrough wall, case bonded to it, one per pack conductor, directly above J1 and J3 | J1, J3 |
| Boxer 9QX 9802.740, the pump with its own motor and encoder (Step 9n) | fluid bay, left of the board, level with J7/J6; motor body bonded to the enclosure (spec §7.2) | J7 (motor, XH-4), J6 (encoder) |
| ABD05 (deferred; dummy block on the first boards) | fluid bay, level with J8; 35 × 35 × 30 mm, 2 × M4 on 27 mm | J8 (XH-5, keyed) |
| Stainless outlet union | at the panel wall, at the fluid bay's lower corner, bonded to the wall (assumed wall; §4) | — |

---

## 9. Checks run on this draft

The DRC figures are for Step 9n Part 1 (2026-12-13). The kicad-happy runs below them are the first
draft's and were not repeated: nothing is routed yet, and Step 5 repeats them.

- **KiCad DRC** (`kicad-cli pcb drc --schematic-parity --severity-all`, KiCad 10):
  - **0 rule violations of error severity.**
  - **333 warnings, all silkscreen:** 197 silk over copper, 134 silk overlap, and 2 silk past
    the edge, which are J12's barrel outline, by design. The count is not
    stable: two regenerations with every part in the same place gave 305 and 333.
  - **499 unconnected items:** the board is unrouted. KiCad gives these error severity, so
    `--exit-code-violations` fails until Step 4 is done.
  - **0 schematic-parity issues.**
  - Two exemptions are in `juicer.kicad_dru`, and they are the only ones: the courtyard checks
    between Q12 and HS1, and between Q19 and HS2 (§6.3).
    `test_drc_enforces_the_cable_side_and_exempts_only_the_mated_pairs` runs KiCad's DRC on
    changed copies: the swapped devices fail it, and so do a GND via, track and plane on the
    cable side.
  - Two first-run errors were fixed in the draft:
    - D11's SOT-563 land has 0.15 mm pad-to-pad gaps, under the 0.2 mm default. The DRU now
      allows 0.15 mm pad to pad inside D11 (and D12, the same part) only; that is above PCBWay's 0.09 mm.
    - Y1's courtyard is drawn with arcs, which the vendored reader missed. The generator now
      adds arc points.
- **PCBWay 4-layer rules** (kicad-happy:pcbway): 0.09 mm track and space, 0.15 mm minimum
  drill, 0.15 mm annular ring, copper ≥ 0.3 mm from the edge. They are in `juicer.kicad_dru`.
  - On the placed parts, the smallest drill is 0.75 mm and the smallest annular ring 0.225 mm
    (J6).
  - Pad copper to the edge is ≥ 0.3 mm everywhere (`board_edge`).
- **kicad-happy:kicad `analyze_pcb.py --full`** found 343 footprints, 4 copper layers and a
  185 × 140 outline. Its 299 findings sort as follows:

| Finding | Count | Disposition |
|---|---|---|
| RT-001 (routing incomplete) | 270 | **Expected:** the board is unrouted |
| FD-001 (no fiducials) | 0 | **Real on the first run.** Fixed: FID1–FID3 added |
| KO-001 (parts inside the keep-outs) | 9 | **False positive.** The rule areas allow pads and footprints by design; they forbid tracks, vias and pour |
| PM-002 (parts at the edge) | 11 | **By design:** connectors at the walls, heatsinks at the feedthrough edge; J12 overhangs through the wall, as J4 and J5 do since fix round 1 |
| TV-001 (thermal vias) | 6 | **For routing** (§7.7) |
| TE-001, OR-001, DFM-001 | 3 | **Informational:** test-point cover, passive orientation, board size over 100 × 100 |

- **kicad-happy:emc `analyze_emc.py`** was run on the schematic and the unrouted PCB. It gave
  17 findings and a risk score of 59.5. All 32 rule functions were called. Which rules actually
  evaluated depends on what an unrouted board can supply:
  - **Evaluated, with findings:**
    - GP-002 (no ground zones: expected before planes are poured);
    - GP-005 (two ground domains: GND and CHASSIS, by design);
    - DC-001 (U2's output capacitor, §7 item 8; and U6, a false positive);
    - DC-002 (U9, a false positive: the TLP291s have no supply pin to decouple). The analyzer
      counts any capacitor near an IC, whatever its net, so it missed that the MCU's supply pin
      was 16.5 mm from a +3V3 capacitor in an earlier draft; `every_ic_has_its_own_bypass`
      checks by net and pin instead;
    - IO-001 (J1/J3: their filtering is the feedthroughs in the wall; J7: motor leads twisted
      and short, spec §7.2; J11: off in a session);
    - IO-002 (J6, J7, J12: informational);
    - CK-004 (Y1: §7.9; U10 is misclassified as a crystal);
    - VS-001 (no vias yet);
    - EE-001 (cavity resonances from 372 MHz).
  - **Evaluated, clean:**
    - SU-001…003 (the stackup is read);
    - ES-001 (it recognised only D11 as protection, at 2.98 mm from J12; it did not recognise
      D1, TVS1 or TVS2, which `clamps_at_connectors` covers).
  - **Called, returned nothing, and not traced further:** PD-001…004, TH-001/TH-002, SH-001.
    Whether each found inputs to evaluate was not confirmed; claim nothing from them.
  - **Not applicable (no switching regulator):** SW-001…003, EF-001/EF-002.
  - **Vacuous until routed (no tracks, vias or zones):** GP-001 (the analyzer says the
    return-path data is absent), GP-003/GP-004, DC-003, CK-001…003, BE-001…003, RP-001,
    XT-001, ES-002, DP-001…004.
  - That leaves ISO-KO, ES-001/002 for every clamp, BE-003 and GP-005's single point to this
    file's tests and to Step 5's routed pass.
