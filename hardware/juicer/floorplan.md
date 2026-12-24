# wl-xreward board floorplan (main-plan Task 12, Steps 1–3, 2026-12-08; fix rounds 1 and 2, 2026-12-12 and 2026-12-13; Step 9n Parts 1 and 2, 2026-12-13, Part 2 fix round 3; Step 9o Part B, 2026-12-16; Step 9p, 2026-12-19; Step 9q, 2026-12-23)

**Status (2026-12-24): placed (FROZEN) and ROUTED (Step 9q), every zone filled; DRC with schematic parity clean. This is
the finished slow version of the juicer, kept as the FALLBACK: the owner has chosen a faster design with a different pump.
It is not ordered, not independently reviewed, and NOT FOR USE WITH AN ANIMAL.** The owner decided on
2026-12-21 that the board is autorouted, not routed by hand. §7 says how each routing rule was met, §9 what the
checks found.

> **Step 9o Part B (2026-12-16): the panel row is the three threaded ST ports.**
>
> - **What Part A retired** (2026-12-14): J4, J5 and J12, the isolation boundary (§6.1) and the status link's
>   island (§6.2). The links leave on fiber (part-selection §19). Its new parts were parked off the board.
> - **What Part B did.**
>   - **U204, U206 and U207 stand in the panel wall** at box X 233, 211 and 189, each face on the wall's
>     inner face, axes 22.71 mm above the floor, in keyed Ø9.80 cut-outs with flats 8.0 apart (§2.1).
>   - **The panel edge is straight**: the notches are gone, with `j12_lead` and the J12-first logic.
>   - **The 19 parked parts are on the board**, placed by the scoped `--place-new`, which also moved R13, C22
>     (to H5) and R19, and nothing else. `placement-frozen.json` is the netlist again: 363 parts (371 since Step 9t).
>   - **H5 is the CHASSIS bond** (design-review BL-39; §1.2).
>   - **The insertion is redone** for the ST noses and threads: 138 mm is no longer needed, and is kept (§2.4).
> - **The seating** was left open here. SF1 (Step 9p) and the ± 0.9 slots (Step 9q) settle it without a box
>   measurement (§2.2).
> - **Superseded, kept as the record:** §2.7 (J4, J5, J12, the notches, the shims, their insertion and
>   assembly order), §6.1, §6.2, and every figure below that names J4, J5 or J12.

> **Step 9n Part 2 (2026-12-13) placed the board again** on its new outline, 175 × 140 mm (138 deep since fix round 5) in the owner's
> Multicomp Pro HQ011EMS, with the BNCs changed to the Cinch/Vitelec VBM511-1502. **Every millimetre figure in
> this file was re-measured on that placement** (Part 1 re-review N4), from
> `pytest tests/test_placement.py -k report -s` and the generator's own output.
>
> **The placement is frozen** (fix round 1, 2026-12-13, review I-1). `hardware/juicer/placement-frozen.json`
> holds every part's x, y, rotation and **side**, and the box table it was made for. The generator places from
> it and runs no placer (the annealer had moved 110 and then 146 parts in Part 1). `test_no_frozen_part_has_moved`
> fails if a part on the board is moved, turned, flipped or missing against the file.

### Hand edits: the owner's workflow (fix round 1, review I-1)

1. **The board is routed for one netlist and one placement.** `hardware/juicer/routing.json` holds every track
   and via with a key over both, and `routing-fill.json` KiCad's fill of every zone. `python3
   hardware/gen/gen_juicer_pcb.py` replays them, so a plain run writes the routed board again. If the netlist or
   a part's place has changed since, it refuses; `--force` then writes the board without its routed copper and
   says so.
2. **To change a track in KiCad:** edit, refill all zones (`B`), save, then run `gen_juicer_pcb.py
   --freeze-routing`. It takes the board's tracks, vias and fills into the two files and does not touch the
   board. Until then a plain run refuses to overwrite the edit, and names it.
3. **To move a part:** move it in KiCad, run `--freeze-from-board` (writes only `placement-frozen.json`, side
   included), mend the tracks, refill, then `--freeze-routing`. Or route again from nothing: `python3
   hardware/gen/route_juicer.py WORKDIR` (KiCadRoutingTools, wl.yaml), which works on a copy.
   The generator also refuses a part, mounting hole or fiducial moved by hand and not frozen, any graphic or
   zone it did not draw, and any part frozen on the back, because it writes front-side parts only. `--force`
   overwrites and prints what was lost. `--place-new` refuses if any part it was not asked to place would move;
   `--refreeze` is refused for good.
4. **A changed box figure** (none is planned: §1.1) goes into `hardware/juicer/enclosure.json`, then
   `gen_juicer_pcb.py --apply-box`, which moves the three ST ports and the holes and nothing else,
   and redraws the plate (`plate.dxf`, `plate.step`). It refuses a panel-wall gap under 1.0 or over 2.3 mm
   (Step 9o Part B, review 1 m-5a: past 2.3 less than 1.0 mm of each port's front feet stands on the board;
   0.2–1.2 for the BNCs, N-2).
   A plain run refuses until that has been done. On the routed board the ports or holes then stand off their
   tracks, so it needs `--force` and a new routing (3).

`--refreeze` is refused for good (Step 9o Part B): the placer it ran is retired (git 3edcce1). Parts new to
the netlist go in with **`--place-new`**, which places only them, by their rules, and refuses if any other part
would move. Its three fixed moves (R13 and C22 to H5, R19 to U204's filter) are one-shot (review 1, I-2):
each applies only while its part stands where the Step 9o Part A board had it, so a part moved since, by
hand or by `--place-new`, keeps its place (`test_place_new_is_one_shot_for_its_moves`). It also refuses, writing
nothing, if the box table has changed since the freeze: run `--apply-box` first (re-review 1, R2-m1;
`test_place_new_refuses_a_changed_box_table`).

**What exists:**
- **The board.** `hardware/juicer/juicer.kicad_pcb` is written by `hardware/gen/gen_juicer_pcb.py`
  from the committed netlist (`juicer.net`), the footprint libraries, the box table and the frozen
  placement. It holds 375 parts (363 until Step 9p), 6 slotted holes (H5 plated, the CHASSIS bond) and 3 fiducials, and since
  Step 9q its routed copper, replayed from `routing.json` and `routing-fill.json`.
- **The design rules.** `juicer.kicad_dru` carries PCBWay's 4-layer minimums (§9). `juicer.kicad_pro` carries the
  net classes (`hardware/gen/juicer_routing.py`, `NET_CLASSES`), with the drawn power copper beside them there.
- **The routing tests.** `tests/test_routing.py` checks §7 on the board file, each rule with a negative control,
  and runs KiCad's DRC and zone refill on it.
- **The placement tests.** `tests/test_placement.py` checks every rule below that can be measured
  before routing. It reads the board with its own parser and the box table, never a hard-coded wall,
  and every check has a negative control.

**Regenerating.** `python3 hardware/gen/gen_juicer_pcb.py` is deterministic and places from the frozen
file. `test_committed_board_is_the_generators_output` holds the board, its routing included, to the generator. (The placer, and the test that held it to the frozen file, are retired.)
The rule checks and the frozen-placement test do not retire: they read the board, whoever placed it.

---

## 1. Board outline, in the HQ011EMS (the manufacturer's drawing decides)

**The enclosure is the owner's Multicomp Pro HQ011EMS** (2026-12-12): die-cast aluminium, natural finish,
inside 252 × 151 × 95 mm, walls 2.5 ± 0.3 mm, ten M3.5 floor posts and four M5 corner posts, all 8 mm tall,
inside vertical corners R3 (Gainta drawing HQ011, base HQ011B; ± 0.3, hole **diameters** ± 0.1). **The drawing decides** (Step 9q, ruling
R-L107; the owner, 2026-12-23: "I will not get box measurements."): the board, the plate and SF1 work at its full
tolerances, and what it cannot settle is a fit-up step at assembly (§2.5). It shows no wall taper. The box's
figures are all in one table,
**`hardware/juicer/enclosure.json`**, which the generator and the tests both read; the generator's `walls()`
derives from it the panel row (the three ST ports), H2/H4/H6 and the rounded corner. Figures
marked *(box)* come from it.

| | |
|---|---|
| Outline | **175 × 138 mm** (fix round 5, the owner's answer to I-6: `depth` in `enclosure.json`, cut from the feedthrough edge, §2). The frame is unchanged: x 0–175, **y 2.0–140**, y down, the panel edge at y = 140. **The panel edge is straight** (Step 9o Part B; the BNCs' two notches are gone, §2.1). **The lower-right corner is R3** (review I-4): there the board is 2.0 mm and 1.7 mm off the two walls (0.5 until fix round 3), inside the casting's R3 corner. The furthest board point in that corner's square is 0.53 mm from the radius' centre, 2.47 mm inside it; `board_clears_the_box_corners` holds it 0.5 mm inside. (At 1.7 mm a square corner would also clear; the rounding stays, since the drawing's ± 0.3 may bring it back.) No other corner is within 1 mm of a box radius |
| Layers | **4** (F.Cu, In1.Cu, In2.Cu, B.Cu), 1.61 mm |
| In the box *(box)* | `board_origin` (75.0, 9.3): board x = box X − 75.0, board y = box Y − 9.3 (10.5 until fix round 3, which moved the board 1.2 mm towards the panel so that J12 seats first, §2). Right edge 2.0 mm from the right-hand short wall; panel edge **1.7 mm** from the panel wall (the three ST ports' faces on the wall, §2.1); feedthrough edge (y 2.0) **11.3 mm** from the feedthrough wall (9.3 until fix round 5); the fluid bay, box X 0–75, off the left edge |
| Heights *(box)* | posts 8.0, chassis plate 2.0, standoffs 6.0 (the owner's option A, §1.2), board 1.61 (± 0.16, PCBWay's ± 10 %): board top **17.61 mm** above the inside floor. The ST ports' axes 5.1 above the board [P], **22.71 mm** above the floor (the cut-outs are marked from the stack, M11). *(Step 9n: BNC axis 22.0, M8 23.9.)* The plate's flatness and the standoffs' ± 0.1 [A] add to these |
| Holes | 6 × **3.7 × 4.9 mm slots, long in y** (`wl-juicer:MountingHole_3.7x4.9mm_SlotY`), unplated, no net, but H5 plated on CHASSIS since Step 9o Part B (§1.2): with the owner's M3 screw and 7.0 mm washer the board floats **± 0.9 mm** (Step 9q; ± 0.6 until then, the washer's keep-out: the courtyard, the copper keep-out and H5's pad now all allow what the slot does at PCBWay's − 0.1) along the ports' axes, so the board can follow the three ports to their seat on the wall (§2.2, review I-3). All six are slotted: a round hole anywhere would pin the board. **H2 (166.1, 28.1), H4 (166.1, 66.2), H6 (166.1, 104.3) are on the axes of the three floor posts on the right-hand short wall** *(box)*: each standoff stands on its post through the plate. H1 (4.5, 6.5; 4.5 from the feedthrough edge, (4.5, 4.5) until fix round 5) and H3 (4.5, 135.5) stand on the plate only: no post is under the left 140 mm (the pump bay is). **H5 (170.0, 135.0)** is 5 mm in from both edges (the R3 corner left no room at 4.5). **Since Step 9o Part B it is plated, on CHASSIS: the bond** (`MountingHole_3.7x4.9mm_SlotY_PlatedBond`, bare pad 7.1 × 8.9 both sides, 8.3 until Step 9q; §1.2, BL-39). (It was placed by J4 to take a BNC plug's push and twist, M-6; an ST plug's go into the wall.) It stands over the corner post at box (247, 146), 10 × 10, 2.6 mm off its axis (2.0 and 1.7), where the standoff's countersunk screw lies flush on the post's top (§1.2; review M-2). The panel-wall post at box (217.1, 144) falls at (142.1, 134.7), on the cable side, and the feedthrough-wall posts fall off the board (y −2.3). |
| Head clearance | The washer under each M3 screw is **Ø7.0** (ISO 7089), as an M3.5 pan head would be (review M-4). Swept ± 0.9 along its slot (Step 9q), it clears every courtyard: by 0.32 mm (C22, at H5: its body, on the bond's own net), 1.0 (HS1, at H1), 1.37 (D7, at H6), 4.87 (C73, at H4), 5.9 (U2, at H2), 8.0 (SW4, at H3). `holes_float_to_the_seat` checks the slot and the washer; a copper keep-out covers it on every layer (N-4) |
| Fiducials | 3 × 1 mm copper, 2 mm mask: FID1 (170.5, 12), FID2 (4.5, 128), FID3 (100, 136) (kicad-happy FD-001) |
| Panel edge | **y = 140** (bottom), straight: U204, U206 and U207 (§2) |
| Feedthrough edge | **y = 2.0** (top; y = 0 until fix round 5): J1 and J3, which receive FL1/FL2 and FL3/FL4 |
| Fluid bay | off the **left** edge, box X 0–75: the pump, the ABD05 slot, the outlet union (§8) |

**Why 175.** The 185 mm board did not fit the HQ011EMS with the 9QX beside it (enclosure shortlist: 252 − 259,
−7 mm); 175 leaves +3 mm. The courtyards of the 367 parts (Step 9n; 363 since Step 9o), each grown by 0.25 mm a side, total about
13,200 mm², **54 %** of the board. Every logic package still sits on the 10 × 13 mm grid.

### 1.1 The box's figures M1–M11, at the drawing's tolerances (Step 9q, ruling R-L107)

**Nobody measures the box before fabrication.** Each figure is Gainta drawing HQ011's (its note 2: hole
diameters ± 0.10, every other dimension ± 0.30, **the posts' places included**), taken to its corners.
`tests/test_box_corners.py` holds each row that is arithmetic, with a negative control. The box frame: X from
the left short wall's inner face, Y from the feedthrough wall's.

| # | The drawing | At every corner? | Fix, or the fit-up step (§2.5) |
|---|---|---|---|
| M1 | inside length 252 ± 0.3 | **works**: the 250 ± 0.2 plate goes in | — |
| M2 | inside width 151 ± 0.3 | **works**: the 149 ± 0.2 plate goes in; the board inserts with 4.7 mm behind it, at 16.8–29.8° (§2.4) | — |
| M3 | inside height 95 ± 0.3 | **board: works** (HS1/HS2 end at 55.7, the lid's posts at 87). **Pump: not settled by any drawing**: its top at about 84 is scaled [S] | dry fit with the lid on, step 0. If it touches: the bracket's three pump holes 1–2 mm lower (the pump's base stands about 3 above the plate) |
| M4 | wall 2.5 ± 0.3 | **the nut works**: 2.80 + 2.29 = 5.09 ≤ Broadcom's 5.1, 0.01 to spare (the C&K nut's limit is 2.81). **A port standing back on a wall over 2.50 does not**: a 0.30 shim there takes 5.39 of 5.1 | read the wall with calipers through a cut-out; shim at ≤ 2.50; above it, **stop and ask the owner** (step 3) |
| M5 | posts 8 ± 0.3 high | **works**: it moves the board's height, and M11 marks from the board. Posts of unequal height rock the plate | shim washers on the low posts, step 1 |
| M6 | posts' places ± 0.3 in X and in Y | **did not work**: 0.566 mm on the diagonal with the plate's own ± 0.1, against the 4.0 holes' 0.25 | **the plate's seven post holes are 4.8** (`POST_HOLE`): 0.60 at the least; the Ø7.0 head still covers them |
| M7 | panel face 151 ± 0.3, against the posts | **did not work**: the ports' common offset is ± 0.653 (§2.2), the washer's float was ± 0.6 | **the float is ± 0.9**: courtyard, copper keep-out and H5's pad widened along the slot. The slots are the same 3.7 × 4.9, no part moved, SF1's datum (the slots' ends) is unchanged. 0.247 to spare |
| M8 | right wall ± 0.3 | **works**: 2.0 mm nominal; clear with the wall, the plate's slide, the slots' play and the outline all against it | — |
| M9 | — (not a dimension) | the lid's bond cannot come from a drawing | **stays a check on the finished box**: ≤ 10 mΩ lid to base, on arrival and after ten openings (spec §12; BL-14) |
| M10 | inside corner R3 ± 0.3 | **works** at R3.3 with the walls in | — |
| M11 | — (the assembled stack; axes 22.71 ± 0.64 above the floor, against 0.14 a side in the cut-out) | **cannot work from a nominal height** | **the cut-outs are marked from the stack at assembly**, step 0a |
| ~~M12~~ | dropped (Step 9p, ruling R-L102: Broadcom's 8.0 is kept; §2.4) | — | — |

**What the drawing leaves out: a wall draft.** Its sections draw the walls straight and print no taper. A draft
opens the box upwards, so at the ports' 22.71 mm the wall would stand further out than at the floor: 0.40 mm at
1°. The slots' 0.247 to spare takes 0.6°; the plate's slide on its 4.8 holes takes the rest (§2.5 step 3).

`gen_juicer_pcb.py --apply-box` stays, for a changed figure in `enclosure.json` (another box, say): it moves the
three ST ports and the holes together and refuses if they would land on another part, or if the panel gap leaves
1.0–2.3 mm. `test_apply_box_moves_the_ports_and_holes_together` holds it.
`board_origin` (75.0, 9.3) is where the board sits in the box, fixed when the placement was frozen.

### 1.2 The mounting: option A, the owner's choice (2026-12-13; fix round 2)

**The owner chose A** (2026-12-13): a 2 mm aluminium plate on the ten floor posts, the board on six 6 mm
standoffs (Keystone 24431), and the pump on the same plate. `hardware/gen/gen_juicer_plate.py` draws it from
`enclosure.json` through the board's own `walls()`, so the plate and the board cannot disagree, and
`gen_juicer_pcb.py --apply-box` redraws it with the board:
- **`hardware/juicer/plate.dxf`** (R12, mm, the box frame seen from above) and **`hardware/juicer/plate.step`**
  (the plate and the folded bracket in place; the box table's SHA-256 in its header).
- **The plate**: 250 × 149 mm, 1.0 mm inside each wall at the floor [A], corners R3. **Seven 4.8 mm holes** (4.0 until Step 9q: M6, §1.1) on
  the long-wall posts and the left short wall's posts, for M3.5 × 8 pan-head thread-forming screws into the
  posts' 3.2 × 8 mm holes (Gainta: "accept M3.5 grounding screw"). **Six 3.4 mm holes countersunk from below**
  to 5.7 mm under H1–H6, for M3 × 4 countersunk screws up into the standoffs (fix round 4, I-7; M3 × 4 since fix round 6, N-11, below). H2, H4 and H6 stand over the right short
  wall's posts: the standoff stands on the post through the plate, and nothing screws into those three posts;
  H5's screw head lies flush on the corner post. The plate rests on all ten posts and is screwed to seven
  (review M-2 is answered this way: no tapped plate hole and no blind standoff are needed).
- **The pump bracket**: the 9QX is a panel-mount pump (Boxer 9802.7[X]0, "Panel Cut Out": 37 × 44 mm and
  3 × Ø3.6, the lower two 32 apart and 4 below the cut-out, the upper one 52 above them). Its axis lies across
  the box, so it stands on a 2 mm L-bracket, 50 wide and 66 high, its front face on the flange plane at box
  Y 64, its 20 mm foot under the motor, held by two M3 × 8 countersunk screws from below and nyloc nuts. The
  lower holes are 8 mm above the plate [A], so the pump's base stands about 3 mm above it [S] and its top
  about 84 mm above the floor, about 3 mm under the lid's posts at box (10.9, 37.4) and (10.9, 75.5) [A]:
  check it with the lid on (M3). The tube then runs about 32 mm above the plate, near the ABD05's 30 mm top.
  The flat pattern is at K 0.33, inner R2 [A]; the shop may use its own.
- **Finish: bare aluminium or a conductive chromate conversion coat** (MIL-DTL-5541 Type II, Class 3), on both
  parts. Not anodised and not painted: the plate is how the pump's body is bonded to the box (spec §7.2), through
  the bracket, the plate and the posts' "grounding" screws. The standoffs are Iridite-finished aluminium [P].
- **Five holes are not bonded to the board; H5 is the bond** (fix round 2, N-4; Step 9o Part B, BL-39). The
  plate, standoffs and screws are at the box's potential. A plated hole on `GND` would be a second `GND`–box
  path, which spec §7.2 forbids (internal 0 V meets chassis only at the single point, R13 1 MΩ ∥ C22 10 nF). So
  H1–H4 and H6 are unplated and on no net, and a rule area on every copper layer keeps tracks, vias and pour
  out of the washer's swept face and the standoff's, 0.2 mm round them (`no_copper_under_the_screws`).
  **With the BNCs gone, `CHASSIS` had no conductor to the box** (Part A's review, I-5). So:
  - **The conductor is a clamped plated hole.** H5 is a plated 3.7 × 4.9 slot on `CHASSIS` whose pad is bare
    copper, **7.1 × 8.9 mm on F.Cu and B.Cu** (8.3 until Step 9q), no mask: it covers the 7.0 mm washer swept ± 0.9 along the slot
    on top, and the Keystone 24431's 5 mm hex face below. The path: R13/C22 → their `CHASSIS` pad → (a track,
    at routing) → H5's pad and plating → **the washer and M3 × 4 pan head on top, the standoff's face below** →
    the aluminium standoff (Iridite: conductive) → the M3 × 4 countersunk screw → the plate (bare or Class 3
    chromate) → its M3.5 thread-forming screws into the posts → the box. Both sides clamp, so the bond does not
    rest on one face.
  - **R13 and C22 stand at H5**: their `CHASSIS` pads 1.7 and 3.7 mm from H5's pad (`chassis_bond`, ≤ 10), so
    the single point is one short track.
  - **The single point holds.** `CHASSIS` reaches R13.2, C22.2 and H5's pad only. H5's area on every copper
    layer forbids vias and pour, and the design rules forbid any other net's track in it ("H5 bond area:
    CHASSIS tracks only (BL-39)"); the other five holes stay on no net. `GND` meets the box only through R13 ∥
    C22. Spec §12 checks it: H5's pad to the box < 0.5 Ω, and GND to the box ≈ 1 MΩ.
  - **It does not defeat the insulated mount.** The bond joins `CHASSIS` to the box; the mount (below) keeps
    the box off the booth. Neither touches `GND` except through the single point.
- **The insulated mount** (owner, 2026-12-14; Step 9o Part B). The box stands on **four Keystone 25534** nylon
  6/6 hex standoffs (M4, 20 mm, female–female, UL94V-2; Keystone catalogue K75 p.87), each held by an M4 × 10
  through the box's floor from inside and an M4 × 10 up through the booth's shelf: about 6 mm of nylon between
  the screws' tips. The HQ011's base has no outside mounting feature, so **four Ø4.5 holes are drilled through
  its floor; where is the owner's** (open question), clear of the plate's posts and of the plate's own outline
  (an M4 pan head inside stands about 2.8 mm, under the plate's 8 mm posts). Spec §12's install check: box to
  booth > 1 MΩ, juice line dry or the box's union disconnected, no animal present.
- **Hardware** (BOM lines, all priced but the two parts cut to the drawing and the countersunk screw): 6 ×
  Keystone 24431; 6 × M3 × 4 countersunk (DIN 965 or ISO 7046-1, A2; unpriced [A], fix round 6); 6 × M3 × 4 pan head (ISO 7045) with 6 × M3 form A washers (7.0 mm, ISO 7089) for the
  board (7 of each since Step 9o Part B: one for the reward cap's lanyard, §2.1); 7 × M3.5 × 8 thread-forming
  pan head; 2 × M3 × 8 countersunk and 5 × M3 nyloc nuts; 3 × M3 × 10 pan head for the pump (Boxer: head at
  most Ø6.0 × 5.0); the insulated mount's 4 × Keystone 25534 and 8 × M4 × 10 (above).
- **The two screws in each standoff never meet** (re-review 2, I-7; fix round 4; re-review 3, N-11, fix round 6).
  The 24431 is 6 mm long and threaded through. **Its length tolerance:** Keystone's drawing (catalogue p.87, the
  24431's datasheet) prints none, nor do its standoff pages 70–88, so ISO 2768-m's **± 0.1** for a 6 mm length is
  taken [A]: 5.9 mm at the shortest. From above, the M3 × 4 pan head passes the washer (0.5) and the board (1.61):
  **1.89 mm** in. From below, the **M3 × 4** countersunk head sits (5.7 − 5.5) / 2 = 0.1 inside the plate's
  underside and passes its 2.0: **2.10 mm** in. **3.99 mm** in all, nominally. At every corner of their
  tolerances (lengths ± 0.24, ISO 4759-1 A; washer 0.45–0.55; head 5.2–5.5; board 1.45–1.77; plate ± 0.08; the
  sink ± 0.1 [A]; the standoff ± 0.1 [A]) the ends stay **0.94 mm** apart at least (4.96 in 5.9), each screw has
  at least 1.44 mm (above) and 1.73 mm (below) of thread, and the head is never proud of the underside that
  rests on the posts. Fix round 4's M3 × 5 countersunk reached 5.96 in the shortest 5.9: they could meet by 0.06.
  No A2 M3 × 4 countersunk is listed at Farnell (TR Fastenings' DIN 965 starts at M3 × 5 there, 2026-12-13) or
  found at DigiKey, so the line is to specification and unpriced [A]: any maker's DIN 965 or ISO 7046-1 M3 × 4 in
  A2. The pan heads are tightened lightly, about 0.3–0.4 N·m [A]: 1.44 mm is three turns of thread in aluminium.
  `test_the_standoff_screws_never_meet` reads the BOM's two lines and the drawing's sink. The bracket's foot
  keeps its 6.6 mm sinks for the M3 × 8.
- **The posts take M3.5 thread-forming screws** (re-review 2, N-9). Gainta's 3.2 × 8 mm holes "accept M3.5":
  a thread-forming M3.5 × 8 forms its thread in the casting, 6.0 mm of it below the 2 mm plate, where an ST3.5's
  1.3 mm pitch would engage about 0.17 mm a side. The better thread is also the plate's grounding path.
- **Every box figure is the drawing's** (§1.1), and the ABD05's two M4 holes are drilled at fit (the
  sensor's orientation in its slot is not drawn yet).

The other two options, kept for the record: **B**, standoffs straight onto the three right-wall posts (no post
under the left 140 mm, so standoffs through the floor and a separate pump mount); **C**, the plate on the four
M5 corner posts (a 242 mm span, so a thicker plate, which would raise the cut-outs unless the standoffs shrink).

---

## 2. The panel row: three threaded ST ports (Step 9o Part B, 2026-12-16)

The links are fiber (Step 9o; part-selection §19). Three Broadcom threaded ST ports stand in the panel wall:
**U204** (HFBR-2412TZ, REWARD IN), **U206** (HFBR-1414TZ, WITNESS OUT) and **U207** (HFBR-1414TZ, STATUS OUT).
Figures: [P] printed (AV02-0176EN p.10, AV02-3593EN), [C] calculated, [A] assumed. `tests/test_placement.py`
holds each rule below; §2.6 lists what replaced each BNC-era check.

### 2.1 Where they stand

| | U204 | U206 | U207 |
|---|---|---|---|
| Board x (axis) | 158.0 | 136.0 | 114.0 |
| Box X of the cut-out's centre | **233.0** | **211.0** | **189.0** |
| Pin 1 at board y | 132.81 | 132.81 | 132.81 |

- **Each face seats on the wall.** The housing is 12.7 × 12.7 × 10.2 [P]; pin 1's column is 3.81 in front of
  its rear face, so the front face is **8.89** in front of pin 1. At rotation 270 the port points out of the box,
  and pin 1 stands at `wall_y` − 8.89 = 141.7 − 8.89 = **132.81**: each face on the wall's inner face, 1.7 mm
  past the board's panel edge (ruling R-L96). `ports_seat_on_the_wall` holds it, from the table.
- **The panel edge is straight** (y = 140, corner to corner). The ST body has no flange below the board, so
  the notches went with the BNCs (`panel_edge_is_straight`).
- **The cut-outs** (`enclosure.json` `st_cutout`): **Ø9.80 mm with two flats 8.0 mm apart**, the flats vertical
  (left and right), on the thread's 7.6 mm flats (AV02-3593EN Fig. 2). **What carries a plug's bayonet twist
  is the nut clamping the port's face to the wall** (≤ 0.8 N·m, §2.3); if the nut is loose, the solder joints
  carry it. The keyed flats are **only a backstop**: the port turns 4.2–4.5° at 8.0 (14.8–15.9° at the
  8.8 file-the-flats fallback, §2.4) before a corner of its flats bears, and a soldered port cannot turn that far without
  loading its pins. So the nut's clamp is what keeps the twist off the pins, and **the torque-stripe inspection
  at each tube change and maintenance (ruling R-L97; §2.3; spec §9, §12) is what shows the nut is still doing
  that job**. The 3/8-32 UNEF-2A thread (Ø9.525 [P]) has **0.14 mm a side** in the hole.
- **Heights** (`st_axis` 5.1 [P] above the board top): post 8.0 + plate 2.0 + standoff 6.0 + board 1.61 +
  5.1 = **22.71 mm above the inside floor**, nominal. The board's ± 0.16 and the stack's tolerances move it,
  so the holes are marked from the assembled stack (**M11**, §2.5 step 0a).
- **Spacing, 22 mm.** It leaves 7.7 mm between the nuts' corners (C&K 472706201: 14.29 across corners
  [P]), room for a 1/2-inch torque socket (about 17–18 across [A]) on one nut beside the next. The nuts'
  tops stand about 30 mm above the floor, 47 mm under the base's 77.5 mm rim: clear of the lid's flange.
- **The lanyard.** The reward cap (L-com DSTCP-RSTADPTN) hangs on a 101.9 mm lanyard with a **Ø3.7 eyelet**
  [P]. Its screw, an **M3 × 4 pan head and washer**, goes into an **M3 tapping in the wall 14.0 mm above
  U204's axis** (`lanyard_above`; box X 233.0, 36.71 above the floor). It is never under a port's nut: the
  5.1 mm rule (wall + nut + washer) has no room for an eyelet.
- **The panel switches** (PRIME, PURGE and power; §6.8) are the owner's layout. On this wall they keep clear
  of **box X 181–241** (the nuts and the lanyard) and of the ports' 820 nm light: their cut-outs go left
  of X 181, or through the lid.
- **The labels.** REWARD IN, WITNESS OUT and STATUS OUT on the silkscreen beside each body
  (`ports_are_labelled`); the cut-outs, their centres and heights are drawn on Dwgs.User from the table.
- **Their parts** (`--place-new`; copper to copper): C208 (U204's 100 nF) **3.7 mm** from its supply pin
  (`HFBR_BYPASS_MAX` 5.0: the pins are under the 12.7 mm body; Broadcom asks ≤ 20 mm); R218 **7.3 mm** from
  U204's output (`receiver_filter`, ≤ 8) and C214 **1.1 mm** from U205's input (≤ 3); Q201 **3.7** and R213
  **3.8** from U206's pins, Q202 **6.2** and R215 **7.9** from U207's (`led_drivers_at_their_ports`, ≤ 10);
  each transmitter's anode net on a copper zone on F.Cu and B.Cu under its body, **132 mm²** a layer on the
  board (≥ 120), with its 43 R off it (`anode_copper`; AV02-0176EN p.10 note 2, review I-4). Broadcom gives no
  figure for "as large as is consistent with good RF circuit design"; this is the area between the port's
  pins and the panel edge, 12.7 wide. U205 stands at (152.9, 119.4), R19 moved to (153.4, 126.0).

### 2.2 Seating at every tolerance corner: the seating fixture SF1 (Step 9p; BL-43 closed)

The three ports are soldered to one board, so their faces' spread is the board's to take. The board can take
the common offset (its slots, ± 0.9 since Step 9q) but **not a middle port that stands back from the two ends**: no slide or
turn of the board brings it to the wall. Each port's face errs from its place on the board by:

- the body, pin 1 to the face: **± 0.25** [A] (Broadcom prints no tolerance);
- the land: **± 0.075** (PCBWay);
- the pins' float in their 1.02 mm holes: **± 0.19** [C] (the 0.51 × 0.38 pins);
- and the wall's face at each cut-out, **± 0.1** [A] (a casting face).

| Soldered | Worst port off the wall | Common offset, at the drawing's ± 0.3 | Seats at every corner? |
|---|---|---|---|
| by hand, no jig | **1.23 mm** | ± 0.965 | **no** |
| **on the fixture SF1, by PCBWay** (Step 9p: the owner's choice) | **0.30 mm** at the bound; 0.15 by SF1's own terms | **± 0.653**, inside the slots' ± 0.9 | **yes**: with no fit-up where the faces touch; else by a ≤ 0.30 shim at a wall ≤ 2.50; above it the owner is asked (§2.5 step 3) |

`test_the_ports_seat_at_the_tolerance_corners` holds these figures (`seat_budget`, `seat_faults`). A port left
off the wall cannot be pulled onto it by its nut: the nut's force would go through the solder joints. The
remedies weighed at Step 9o were a seating bar or a fixture, a spot-face, a carrier board per port, and who solders.

Soldering in place in the box is not possible: the pins are under the body, and the board's underside cannot
be reached there.

**The owner's choice (2026-12-19): "PCBWay, with our fixture"** (design-review BL-43, closed in Step 9p). Remedy
1's better form, drawn by `hardware/gen/gen_juicer_fixture.py` from `enclosure.json` as
`hardware/juicer/fixture.dxf` and `fixture.step` (the table's sha in both), held by `tests/test_fixture.py`:

- **The base**, 6.0 mm 5052 aluminium, the board's outline + 2 mm. The board stands on **six Keystone 24431
  standoffs** at H1–H6's pattern, as on the chassis plate (countersunk Ø3.4/5.7, M3 × 8 countersunk from
  below). Its **end face is the seating plane**, at the wall's inner face (board y 141.7), so the plane and the
  standoffs' holes are cut in one part, **milled (CNC) in one setup**: a laser cutter's ± 0.1 would not hold
  the stack's ± 0.05 (review 1, M-9). The wall's keyed cut-outs are milled too.
- **The wall plate**, 2.5 mm, the box's nominal wall, so the nut sits on the thread as in the box (2.5 + 2.29 ≤
  5.1). Three **keyed cut-outs, Ø9.80 with flats 8.0 apart**, at the ports' x (114, 136, 158) and **18.71 mm**
  above the base's underside (base 6.0 + standoff 6.0 + board 1.61 + the part's 5.1). Two M3 × 6 countersunk
  screws hold it to the base's end face.
- **Two locating features to the board: the standoffs under H3 and H5**, the two slots along the panel edge,
  with the board's own M3 × 4 screws in them. They stand **0.96 mm** (4.9/2 − 2.98/2) behind the slots' centres:
  the board is pushed to the wall by hand until each screw's shank bears on its slot's back end, the two
  screws are snugged, and only then do the three nuts pull the ports' faces to the wall (they must not pull
  the board through the unsoldered pins: review 1, M-10); the slots' centres then lie where the box's screws
  will. The fixture references the slots, not the outline.
  H1, H2, H4 and H6 only carry the board.
- **Windows** through the base under each port's pins (x ± 6.5, to 3.5 short of the end face), so the pins are
  soldered from below with the board on the fixture.

**The stack** (half-bands, mm): the faces on the plate 0.05 (the feeler gate); the end face to the datum holes
0.05 (one milled part); a standoff on its countersink 0.05; a slot's back end 0.05 (half PCBWay's ± 0.1 on its length);
the M3 shank's radius 0.053 (6g major 2.874–2.980). **Placed, ± 0.253.** In the box add the panel face (M7: the
drawing's 0.3) and the plate and its standoffs (0.1): **± 0.653, inside the slots' ± 0.9.** (Until Step 9q the
slots gave ± 0.6, and a measured M7 was required.) The residual, the faces' spread about one plane, is the fixture's 0.05
twice and the plate's flatness, **0.15** in all; **0.30**, the seating check's bar (a gap ≤ 0.30 is shimmed, §2.5),
is kept as the bound (review 1, M-11).

**What it does not show.** Each pin floats ± 0.19 in its hole; the body (± 0.25 [A]), the land (± 0.075) and the
datum terms together can exceed that at a corner, and then a face cannot reach the plate with its pins free. The
**0.05 mm feeler check before soldering** is the gate: PCBWay stops if a face does not seat. And in x, each
port's axis is within ± (0.1375 + 0.05) of the pattern and each box cut-out within ± 0.1 [A] of its place, so at
the worst corners the spread can exceed the thread's 0.14 a side; that is now budgeted, not closed (M11 marks
the box's holes from the board, which removes the box's term).

**How it reaches PCBWay** (the owner, 2026-12-19: "PCBWay machines it"): PCBWay's CNC service makes it from
`fixture.step` on the same order as the boards, uses it at assembly and returns it with the boards. It is unpriced
until PCBWay quotes the CNC by hand, and the owner sees that quote before the order is paid (a process step, not his words: the route as the controller's question put it, "You'll see the quote before paying"). Its bought items (six
standoffs, eight countersunk screws, two pan heads and washers, three C&K nuts) are on the BOM's tooling line, and
PCBWay buys them by part number with the fixture.
The procedure is `hardware/juicer/pcbway-assembly-remarks.txt`, and the two port lines of the PCBWay upload carry
it (`PCBWAY_ASSEMBLY` in `gen_juicer_bom.py`).

### 2.3 The nut, the stripe, and no adhesive (rulings R-L96, R-L97)

- **The nut.** Wall + nut + washer ≤ 5.1 [P]: the C&K 472706201 (2.29) with no washer fits a
  wall ≤ **2.81**, and the drawing's thickest is **2.80** (M4). A wall out of the drawing's tolerance would take the
  HFBR-4411Z kit. No spot-face (R-L96). A port that stands back on a wall over 2.50 has no approved
  remedy: the owner is asked (§2.5 step 3).
- **Torque ≤ 0.8 N·m** [P], with a 1/2-inch socket. Then a **torque stripe** (paint pen) across nut, thread and
  wall, inspected at every tube change and maintenance (spec §9, §12): a broken stripe means the nut has turned.
  The nut's clamp is what carries a plug's twist (§2.1), so the stripe is what keeps the twist off the pins.
- **No thread retainer and no adhesive near the optics** (R-L97). LOCTITE 425 exists, and is not used here.

### 2.4 Insertion room: the board goes in noses first (re-review 2, I-6, for the ST ports)

The threads must enter their cut-outs nearly straight (0.14 mm a side: the board within about 5.5° of level for
the last **5.1 mm**), but the noses (Ø7.1 [P], 14.5 in front of the face) pass the 9.80 hole through a 2.8 mm wall
at up to **29.8°**. So the board goes in **tilted, back edge up, noses first**, is lowered level once the noses
are in, and is then slid **5.35 mm** (thread 5.1 + 0.25 [A]) out towards the wall on the standoff tops.

At every corner of the tolerances (the box's 151 ± 0.3; each wall face ± 0.1; PCBWay's ± 0.2 at the edges; the
nearest port's face +0.515; the nose and thread ± 0.25), `port_insertion`:

| | 138 mm (as built) | 140 mm (e438a20) | 138, box measured (± 0.1) |
|---|---|---|---|
| Room behind the back edge when the threads reach the wall, level | **4.735** | **2.735** | 4.935 |
| Least tilt at which the board, nose tips at the wall, fits the box | **16.8°** | 19.4° | 16.5° |
| Most tilt at which a nose passes the cut-out | 29.8° | 29.8° | 29.8° |

**Both depths insert. 138 mm is no longer needed for insertion.** It was cut for the BNCs' 9.8 mm threads.
It is **kept** (the owner's figure; changing it is his): `depth` stays 138 in `enclosure.json`.
`test_the_board_inserts_with_its_ports_soldered` holds these, with a box 5 mm short and a narrow tilt window
as negative controls.

**The nose's bayonet lugs: not settled by the drawing** (review 1 of Part B, I-1; design-review BL-44).
AV02-3593EN's end view (p. 1, "Package Outline") draws the two lugs at 3 and 9 o'clock, **in line with** the
thread's flats (7.6 across them), and **8.4 across the lugs' tips**; its top view puts them **4.9 MAX** from the
nose's tip, so at least 9.6 mm in front of the face: every lug passes through the cut-out on the way in. The
cut-out (Fig. 2) is Ø9.80 with flats **8.0** apart, keyed to the thread's 7.6, so the port cannot turn to bring
the lugs to the round part of the hole. Read literally, each lug meets a flat by **0.2 mm**. But the drawings are
not to scale, print no tolerance or height for the lugs, and the cut-out is Broadcom's own template for this very
port. **Read literally, the lugs interfere with the flats by 0.2 mm a side; the drawing does not show whether
the part does** (re-review 1, R2-m2). `port_insertion` does not model the lugs;
`test_the_bayonet_lugs_pass_through_the_cut_out_and_the_drawing_does_not_show_they_clear` holds the figures.

**Settled by the owner (2026-12-19): "Keep Broadcom's 8.0"** (design-review BL-44, closed; ruling R-L102). M12,
its scrap test hole and its loose port are dropped. The cut-outs are cut at 8.0. **The fallback, if a port's lugs
stop at its flats at the first fit: file both flats of that cut-out to 8.8 apart**, in the same Ø9.80. That clears
the lugs as drawn by the 0.2 a side the thread has today and still keys the port: it turns **14.8–15.9°** before a
corner bears (4.2–4.5° at 8.0). **The nut's bearing is unchanged**: the hole never reaches past its 9.80 circle
whatever the flats, so the C&K nut (12.37 across flats) keeps 1.285 mm a side. **No new part.** The fixture SF1
is cut at 8.0 and its plate's flats are filed the same way if needed (the plate only locates; the nut carries
the face). `test_a_wider_keyed_flat_clears_the_lugs_as_drawn_and_still_keys_the_port` holds the figures.

**FL1–FL4 are still fitted after the board.** At 16.8° the back edge stands about 45 mm above the noses, by
the feedthrough wall, and sweeps the band where FL1–FL4 would stand as it comes down (the BNC-era reasoning,
§2.7, holds with the smaller angle).

**The board slides on the standoffs' tops** for the last 5.35 mm. H5's standoff (y 135) starts 0.35 mm beyond
the panel edge before the slide, so the edge rides onto it; a standoff 0.1 mm proud of the others stops it
[A]: check at the dry fit.

### 2.5 Assembly order (Step 9o Part B; replaces §2.7's)

**Who:** the person in the lab who builds the box. **With:** calipers, a 0.05 mm feeler set, a height gauge or a
square and scriber, a drill and files, **one of the four spare bare boards**, and **SF1's wall plate**, which
PCBWay returns with the boards (its three keyed Ø9.80 / 8.0 cut-outs are milled at the ports' 22 mm pitch).

0. **Dry fit first.** Plate, bracket and pump in the box, the lid on: the pump's top clears the lid's posts and
   bosses, and its base the two post screws' heads under it (M3). **FL1–FL4 are not fitted yet** (step 8).
0a. **Mark the cut-outs from the stack (M11).** Six standoffs on the plate, the plate on its posts **centred on
   its seven holes**, the bare board on the standoffs with each screw at the middle of its slot. On the panel
   wall's inner face scribe, for each port, the vertical through its pins (board x 158, 136, 114) and the height
   **board top + 5.1**. Take the board and plate out. Clamp SF1's wall plate to the wall with its three
   cut-outs on the marks (it carries the pitch and the vertical flats), pilot, open and file each hole to the
   template. Drill the lanyard's M3 tapping 14.0 above U204's axis. A thread that will not enter: file that
   hole round by ≤ 0.3 (the nut keeps ≥ 0.9 mm of bearing a side).
1. Screw the six standoffs to the plate (M3 × 4 countersunk from below) and the plate to its seven posts
   (M3.5 × 8 thread-forming), **centred, and only finger-tight until step 3**. If it rocks, a post is low: shim
   washers on it (M5). Take Broadcom's protective plugs out of the three ports.
2. **Insert the board** (§2.4): tilted, back edge up, the three noses into their cut-outs; lower it level onto
   the six standoff tops; slide it towards the panel wall until the faces touch. The slots take the common
   offset. **If a nose's lugs stop at its cut-out's flats:** take the board out and file both flats of that
   cut-out to 8.8 apart (§2.4; ruling R-L102), deburr, then insert again.
3. **Check the seat.** With the faces on the wall, each of the six screws must turn freely in its slot, not
   bearing on an end; if one bears, **slide the plate** on its 4.8 holes until it does not. Tighten the plate's
   seven screws. Then, with the board pushed to the wall, read each port's gap with a feeler gauge (0.05 mm blade):
   - **All three at 0** (what SF1 is for): go on.
   - **A gap ≤ 0.30, wall ≤ 2.50** (calipers, through a cut-out): the board comes out and a stainless shim
     ring of that gap, rounded down, goes over that port's thread against its face; step 2 again.
   - **A gap ≤ 0.30, wall > 2.50:** no shim (at a 2.80 wall the nut would have 2.00 mm of thread for its 2.29,
     and Broadcom's 5.1 is exceeded by 0.29). **Stop and ask the owner.** No remedy is approved: R-L96 says no
     spot-face. One option to put to the owner is to face the inner wall by the gap at the ports that touch, a flat pocket
     ≥ 13.5 square round each of those cut-outs; the wall there would stay ≥ 2.20, the drawing's own thinnest.
   - **A gap > 0.30:** SF1 was not held. **Stop.** Never pull a port to the wall with its nut: the force goes
     through its solder joints.
4. **The board's six screws** (M3 × 4 pan head with washer), lightly: about 0.3–0.4 N·m [A]. **H5's washer is
   the CHASSIS bond** (§1.2): bare pad, bare washer, no paint.
5. **The three nuts** (C&K 472706201, no washer) from outside, ≤ 0.8 N·m with a 1/2-inch socket; a torque
   stripe on each (§2.3).
6. **The lanyard**: the reward cap's eyelet on its M3 × 4 and washer into the wall's tapping; cap on U204.
   The transmitter caps on U206 and U207.
7. **The bond and isolation checks** (spec §12): H5's pad to the box; GND to the box through R13.
8. **FL1–FL4 last**, as before (§2.7): each screwed in from outside, its inner lead soldered from above, its
   housing plugged onto J1 or J3.

### 2.6 What replaced each BNC-era check

| Removed | Replaced by, or why not |
|---|---|
| `panel_connectors_seat_on_one_wall` | `ports_seat_on_the_wall` |
| `j12_seats_first` | nothing seats first; `seat_budget` / `test_the_ports_seat_at_the_tolerance_corners` (§2.2) |
| `board_stops_behind_the_bnc_flanges` | `panel_edge_is_straight` |
| `mounting_hole_by_the_bncs` | not replaced: an ST plug's push goes into the seated face, and its twist into the nut's clamp of that face on the wall (the solder joints if the nut is loose; the keyed flats only a backstop at 4–16°, §2.1), kept tight by the torque-stripe inspection (R-L97). Nothing reaches the board while the nut holds. This also rests on the keyed cut-out taking the port at all: Broadcom's 8.0, filed to 8.8 if the lugs stop (§2.4; BL-44 closed, R-L102) |
| `bond_straddles_the_line` | `chassis_bond` (§1.2) |
| `test_the_board_inserts_with_its_connectors_soldered` | `test_the_board_inserts_with_its_ports_soldered` (§2.4) |
| `test_apply_box_moves_the_panel_row_notches_and_holes_together` | `test_apply_box_moves_the_ports_and_holes_together` |
| `test_the_placer_still_gives_the_frozen_placement`, `test_refreeze_says_what_it_discards` | the placer is retired; `test_refreeze_is_refused_for_good`, `test_place_new_places_only_the_new_parts` |

### 2.7 The record: one wall for J4, J5 and J12; the notches (settled 2026-12-13; fix round 1)

> **SUPERSEDED by Step 9o (2026-12-14 and 2026-12-16).** J4, J5 and J12 are retired; §2.1–§2.6 replace this
> section. It is kept as the record of the Step 9n board (git 3edcce1).

J4 and J5 are **Cinch/Vitelec VBM511-1502** right-angle bulkhead jacks (owner, 2026-12-13; part-selection §16),
on a land drawn from the maker's drawing (issue 6, 15 May 15). J12 is the Amphenol M8 receptacle. All three go
through the panel wall. **J12 seats on its inner face**, y = 141.7 from the table, **1.7 mm outside the board edge**;
**the BNCs' seats stand 1.2 mm behind it** (`j12_lead`), y = 140.5, 0.5 mm outside the edge, and each BNC's gap to
the wall is filled with metal shims (fix round 3; the owner's option (a), 2026-12-13; below).
`panel_connectors_seat_on_one_wall` holds the three to these lines and `j12_seats_first` to the order.

| Part | What seats | From its pad 1 to that face | Pad 1 at | Board edge to wall |
|---|---|---|---|---|
| J4, J5 | the flange's front face | **8.42 mm, printed**: 7.12 (centre pin to the flange's rear face) + 1.3 (flange), ± 0.2 each | y 132.08 (seat 140.5) | **1.7 mm** at the panel edge; **3.2 mm** in the notch under the flange |
| J12 | the flange | 7.8 mm (KiCad's stock land's body step; neither Amphenol LTW's Rev C nor Rev D prints a pin-to-flange figure) | **y 133.9** (132.7 until fix round 3; seat 141.7, on the wall) | **1.7 mm** |

**The land.** Pad 1 is the 1.0 mm hole at the centre of a 6.35 × 6.35 mm square: the centre contact, the
signal (RWD_IN_BNC, WITNESS_BNC). Pad 2 is all four 1.7 mm holes at the square's corners, (± 3.175, ± 3.175)
from the centre pin: the shell legs, cast with the zinc-alloy shell, on **CHASSIS**. That is the assignment the
112487 had, so the schematic's 2-pin symbol, NT1/NT2, the clamps and their paths are unchanged (§6.1
re-measures them). Pads 1.8 and 2.7 mm across: annular rings 0.4 and 0.5 mm (PCBWay ≥ 0.15).

**The notches: the board stops behind each flange.** The flange is 15.1 wide and 12.2 high, centred on the
axis, which is 4.4 mm above the board's seating plane. So it reaches **1.7 mm below the board's top surface**
[C: 12.2 / 2 − 4.4], through a 1.61 mm board. Its rear face is 7.12 mm in front of the centre pin, at worst
6.92 (− 0.2), so the board edge must stop short of that. Hence a local notch under each BNC, not a stepped
edge (only the flanges need the room):

```
          wall's inner face, y = 141.7  ── J12's flange seats here ──────────────────────
          the BNC's shims, 0 to 2.4 mm   y = 140.5 to 141.7 at the nominal figures
          flange front face (seat)       y = 140.5     ┌─────────────── 15.1 ───────────────┐
          board edge at the panel        y = 140.0 ────┘ notch 17.0 wide                    └──── board
          flange rear face, worst case   y = 139.0     (pin + 6.92)
          notch bottom (board edge)      y = 138.5     (pin + 6.42): 0.5 mm short of the flange, 3.2 mm from the wall
          front legs' pad copper ends    y = 136.6     (1.89 mm inside the notch's edge, PCBWay ≥ 0.3)
          centre pin                     y = 132.08
```

- **Notch:** **17.0 mm wide**, **1.5 mm deep**, centred on each BNC's axis: x 148.5–165.5 (J4 at 157.0) and
  122.5–139.5 (J5 at 131.0). The generator draws it from the BNC's own place, so it follows the BNC.
- **Margins** (review M-9). Across: the flange's 15.1 + 2 × 0.2 tolerance = 15.5, so **0.75 mm each side**;
  behind, **0.5 mm**. PCBWay's outline tolerance is ± 0.2 mm ("Board Size Tolerance (Outline)", its
  capabilities page), which leaves **0.55 mm** at the sides and **0.3 mm** behind: still clear.
- **The router's inside radius does not matter here**: any radius up to 1.5 mm leaves the flange's worst
  corner (± 7.75 from the axis, pin + 6.92) inside the cut (review M-9: for r = 1.5 the cutter's centre is
  1.25 mm from that corner). PCBWay's standard routing is well under that.
- `board_stops_behind_the_bnc_flanges` samples the flange's footprint from its worst rear face to the wall and
  finds no board there; `board_edge` checks every pad's copper ≥ 0.3 mm from the notched outline. Negative
  controls: a board without notches, and one whose notches are 1.0 mm from the wall.
- **J12's flange and the board edge** (review M-10). Fix round 3 moved J12 1.2 mm towards the wall and left the edge
  where it was, so 1.2 mm less of the flange stands over the board; where any still does, the following holds.
  From the stock land's and Rev D's figures (6.3, 3.35 and 15.9 are on Rev D only; Rev C prints 16.0) the flange's bottom is about
  0.05 mm *above* the board's seat [C: 15.9 − 3.35 − 6.3, two-place figures at ± 0.1]: an inference, and
  it may touch. If it does, it lifts J12 by about 0.1 mm at the edge, which its 2.0–4.0 mm panel range and
  the slotted holes absorb; a shallow relief like the BNCs' can be added at layout if the first board shows it.
- **Panel cut-outs.** BNC: **Ø12.8 mm with two flats 11.2 mm apart**, flats horizontal (parallel to the board),
  centre 22.0 mm above the inside floor *(box)*. M8: 8.1 mm with a 7.1 mm flat (Rev D, as Rev C), centre 23.9 mm *(box)*. PRIME
  and PURGE (not on the board): Ø13.60 mm with a flat, 12.90 mm across it (part-selection §17).
- **Hardware** (review M-6). The BNC's hex nut (14 mm, 2.6 thick, brass, Ni) and lock washer (Ø15.8, Ni) are
  items 5 and 4 of the drawing's own parts list, so they should come with the part: **check on receipt**. (DigiKey's
  "Bulkhead – Front Side Nut" is its mounting-type field, not a statement of what ships.) Wall 2.5 + washer +
  nut leaves most of the 9.8 mm thread [C], and the BNC's shims take up to 2.4 mm of it (below).
- **The bond.** J12's flange, and each BNC's flange through its bare stainless shims, bear on the wall's inner
  face, and the toothed washer and nut clamp the wall from outside. That needs bare metal on both faces: the natural-finish box, not the painted
  -LG or -BK.
- **Assembly order** (fix round 2, I-5; the owner, 2026-12-13: **PCBWay solders J4, J5 and J12**). The board
  arrives with the three connectors soldered, so they cannot be nutted first. The order is:
  0. **FL1–FL4 are not fitted yet** (they go in after the board, step 7; re-review 3, I-8).
  1. Screw the six standoffs to the plate (M3 × 4 countersunk from below) and the plate to its seven posts
     (M3.5 × 8 thread-forming). Take the nuts and washers off J4, J5 and J12.
  2. **First insertion.** Hold the board with its panel edge low and tilted, and pass the BNCs' bayonets and
     J12's nose towards their cut-outs. The bayonets stand 10.5 mm ahead of the threads, so they are already
     about 8–9 mm into the wall when the board can lie level, and the tilt is still needed for them. J12's nose
     (3.0 mm) is then only about 0.7 mm in, nominally, and short of the wall face at the roomier corners: it
     enters level, on its chamfer, as the board slides (re-review 3, N-13). Bring the board level **before any thread
     reaches the wall** (the threads allow about 2°), lay it on the six standoff tops, and slide it straight
     towards the panel wall on them until **J12's flange** touches. J12 touches first at every tolerance corner
     (fix round 3, below). **The slots take up the error the three share** (± 0.6 mm: the box's post-to-wall
     figure and the connectors' common offset). The board's 138 mm depth leaves at least 0.975 mm behind it at
     every corner (I-6, below).
  3. **J12's nut on and tight**, 4–6 kgf·cm (0.39–0.59 N·m; Amphenol LTW's drawing, Rev A sheet 1, the only
     revision that prints it), so that its O-ring is squeezed as it will be (re-review 2, N-8). Then read each
     BNC's gap to the wall with a feeler gauge (0 to 2.4 mm). **If a BNC's flange is on the wall and J12's is
     not**, J12 cannot seat on that board: its 0.0 mm worst-case margin rests on an assumed ± 0.25 on the
     library's 7.8 mm. Stop there: J12 is not sealed on that board. Record J12's gap and each BNC's, and
     tell the owner. The choices are his: J12's joints reworked so it seats, or, for the boards after it, the
     review's 0.2 mm of margin (`j12_lead` 1.4 with a 2.6 mm shim set, 0.8 mm of thread spare).
  4. **The board comes out for shimming.** Undo J12's nut and slide the board back the way it came, level
     until the threads are clear, then tilt it out. Slide each BNC's stack of shims from its set (below) over
     its bayonet onto its thread, against the flange: its gap **rounded down** to 0.1 mm. Never a thicker
     stack: it would hold J12 off the wall and open its seal.
  5. **Second insertion**, as step 2: J12 touches first again. J12's nut tight, then each BNC's lock washer
     and nut.
  6. **Tighten the board's six screws** (M3 × 4 pan head with its washer), lightly: about 0.3–0.4 N·m [A], since
     each has as little as 1.44 mm of thread in the aluminium standoff (re-review 3, N-11).
  7. **FL1–FL4 last**: each screwed into its tapped hole from outside, its inner lead's wire soldered from above,
     and its housing plugged onto J1 or J3 (I-8, below).

  **Why a shim, and not the nut alone.** A nut tightened on a connector whose flange stands off the wall
  does not close the gap: it pulls the connector, so its clamping force passes through the solder joints
  instead of the flange. At J12's own torque that is about 250–370 N [C: F ≈ T / (0.2 d), d = 8 mm] on two
  lugs and three pins; a BNC's nut on 1/2-28 does the same to four cast legs. The nut takes up the
  stand-off only when something fills it.

  **The stand-off, worst case, from the drawings** ([P] printed, [A] assumed; the shared part goes to the
  slots, so only the differences count). Each connector's reach to the wall varies by:
  - J4, J5: the seat **± 0.4** (pin to flange rear 7.12 ± 0.2, flange 1.3 ± 0.2 [P], Vitelec issue 6); the land
    ± 0.075 (PCBWay's hole position); the legs' float in their 1.7 mm holes ± 0.1 [A]: **± 0.58**.
  - J12: the flange face 7.8 mm from its pins is KiCad's library figure; neither Amphenol LTW's Rev C nor Rev D
    (2025-06-19) prints a pin-to-flange figure, so its one-place tolerance, **± 0.25** [A]; the land ± 0.075; the pins' and lugs' float in
    their 1.3 and 3.0 mm holes ± 0.1 [A]: **± 0.43**.
  - The wall's inner face between the three cut-outs: ± 0.1 each [A] (a casting face; measure it).

  **Fix round 2 found** that with the three lands level, J12 could stand 1.2 mm off the wall at the worst
  corner, which opens its panel O-ring and leaves its grip (shim 1.2 + wall 2.8) at the drawing's 4.0 maximum (Rev C and Rev D). It
  offered three answers: (a) make J12 the connector that seats; (b) accept J12's cut-out unsealed, shimmed in
  metal; (c) a rubber shim at J12.

  **The owner chose (a)** (2026-12-13; fix round 3). `enclosure.json`'s **`j12_lead` = 1.2** puts J12's seat
  1.2 mm nearer the wall than the BNCs', which is the worst BNC reach and J12's together with the wall at both
  cut-outs: 0.58 + 0.43 + 2 × 0.1. The board moved 1.2 mm towards the panel on its posts (`board_origin` y
  10.5 → 9.3), so J12's pad 1 is at **y 133.9** (was 132.7), its seat on the wall at 141.7, and the BNCs'
  lands did not move on the board (y 132.08). J12's island moved with it (U57, C101, C102, D10, D11, R113, all
  + 1.2 mm), so its clamp and ESD distances are unchanged (D11 5.2 mm from J12); H2, H4 and H6 follow their
  posts. `walls()` derives both rows from the table, so `--apply-box` keeps the lead.
  `j12_seats_first` takes the lead from the lands on the board and runs every corner of the tolerances
  above: **J12 touches first at every corner**, by 0.0 mm at the worst one and by up to 2.4 mm at the others;
  its negative controls are a 1.1 mm lead, J12 level with the BNCs, and a BNC 0.1 mm further back (2.5 to
  shim).

  | Connector | Stand-off, worst case | Thread or range | Seal | Bond to the box |
  |---|---|---|---|---|
  | J12 (M8S-03PMMR-SF8001) | **none: it seats**, at every corner | grip = the wall alone, **2.2–2.8**, inside Rev D's 2.0–4.0 (Rev C's too) | **seals**: the O-ring on the flange's face bears on the wall as designed | the flange on the wall and the nut outside, metal [P] |
  | J4, J5 (VBM511-1502) | **0 to 2.4 mm** (1.2 ± 1.2), the owner's limit | **Passes.** Shims 2.4 + wall 2.8 + lock washer about 1.0 [A, not printed] + nut 2.6 = **8.8 of the 9.8 mm** thread [P]: 1.0 spare. In front of the wall 20.3 − 2.4 − 2.8 = 15.1 for 10.5 of bayonet and 3.6 of washer and nut: 1.0 spare | none: the VBM511 has no panel seal, so its cut-out is not sealed in any case | **passes with metal shims**: shell → flange → shims → wall, and thread → nut → toothed lock washer → wall |

- **The BNCs' shims** (BOM, four lines; fix round 3). **Stainless steel, bare** (no paint, no anodising, no
  coating: the bond runs through them; nickel-plated brass would do as well). **Bore 13.0 mm**, over the
  1/2-28 UNEF thread (12.7 across, flats 11.0). **Outside 18.0 mm at most:** the BNC's axis is 4.4 mm above the
  board's top, so a ring of radius 9.0 reaches below the top only within ± 7.85 mm of the axis, inside the
  17.0 mm notch less PCBWay's ± 0.2 (± 8.3), which matters once a stack is thicker than the 1.7 mm from the
  board's edge to the wall (1.5 at PCBWay's tolerance) and its rear lies beside the notch; it reaches 4.6 mm below the top, 3.0 under the board, clear of the plate 6 mm down. A 19 mm ring
  (DIN 988's 13 × 19) reaches ± 8.42: not enough margin, so not that size. **Per BNC: 0.1 × 2, 0.2 × 1,
  0.5 × 2, 1.0 × 1**, 2.4 mm in all, which make every 0.1 mm step from 0 to 2.4; 12 rings for the board. A
  residual under 0.1 mm is closed by the nut through the shell's legs [A]. DigiKey and Farnell list no such
  ring (searched 2026-12-13): **unpriced [A]**, from a fastener supplier's DIN 988 shim rings in 13 × 18, or
  cut from stainless shim stock.

  **Insertion room (re-review 2, I-6; closed in fix round 5 by the owner's 138 mm depth).** The threads must go
  through their cut-outs straight: a BNC's 12.7 mm thread in its 12.8 mm cut-out, J12's M8 in its 8.1 mm (both
  about 2° once in the wall). So the board is level, on the standoff tops, when the first thread reaches the
  wall's inner face, and then slides straight in. That is **T = 9.8 − g** behind its final place for a BNC with
  final gap g (the thread, 20.3 − 10.5 [P], ± 0.4 from their ± 0.2), and **8.9 ± 0.3 mm [S]** for J12 (Rev D's
  side view: the seat to the thread's front). The worst is a BNC with g = 0: **10.2 mm**. No maker's STEP model
  was to be had (DigiKey lists the VBM511-1502's drawing and photo only; KiCad 10 has no 3D model for either
  part), so these are the drawings' figures. The board's back edge must then stay off the feedthrough wall; and
  at the panel, J12 seated, its edge must stay off the panel wall, or J12 cannot seat. The two share the box's
  151 mm less the board, and J12's seat fixes where the board's frame stands, so moving the panel row only
  traded one against the other (fix round 4: 11.15 mm needed of 11.0, at the drawing's tolerances).

  **The owner's answer (2026-12-13): the board is 138 mm deep, the panel row and J12's 1.2 mm lead unchanged.**
  The 2 mm come off the **feedthrough edge**, which now lies at **y = 2.0** in the board frame (`enclosure.json`
  `depth`; the frame, the panel edge at y = 140 and every other coordinate are as before). That is the edge that
  gives the insertion its room: J12's seat holds the board's frame where it is, so a cut at the panel edge would
  only have widened the panel gap, while a cut at the back moves the back edge 2 mm off the feedthrough wall
  (box Y 11.3). At every corner of the tolerances (the box's 151 ± 0.3, PCBWay's ± 0.2 at each edge, ± 0.1 at
  each wall face, each connector's reach and thread), for the first insertion and for the second after
  shimming (which ends where J12 seats, the shims riding the thread behind its front):

  | Least margin | 138 mm (as built) | 140 mm (e438a20, negative control) | 138 mm in a 150.0 box (negative control) |
  |---|---|---|---|
  | behind the board, J12's thread at the wall | **+0.975** | −1.025 | −0.025 |
  | behind the board, a BNC's at g = 0 | **+1.025** | −0.975 | +0.025 |
  | panel edge to the panel wall | **+0.875** | +0.875 | +0.875 |

  `test_the_board_inserts_with_its_connectors_soldered` holds these. With the box measured to ± 0.1 the two
  insertion margins grow by 0.2; the panel edge's does not, since J12's seat places both the board and its edge.

  **What moved** (scoped, by `--freeze-from-board` and `--apply-box`; the placer, run again, gives the same
  frozen file): HS1 with Q12, R70 and R71, HS2 with Q19, R81 and R82, and J1 and J3 by +2.0 mm, each keeping its
  0.6 mm from the edge and its place against its neighbours; F2 and F3 by +0.52 to keep their 0.6; H1 from
  (4.5, 4.5) to **(4.5, 6.5)**, and with it the plate's standoff hole under it. Nothing else moved. The R3
  corner, the notches, H2–H6 and the panel row are at the panel side and did not change.

  **FL1–FL4 are fitted after the board is in** (re-review 3, I-8; fix round 6). The tilted entry needs room
  above the feedthrough edge, not only behind it. From the BNCs' bayonet tips at board y 160.8 to the back edge at
  y 2.0 is 158.8 mm along the board, and the BNC axis stands 6.0 mm above the board's underside, so when the tips
  first reach the panel wall's 151 mm the board is tilted **about 20°** (158.8 cos θ + 6.0 sin θ = 151 gives
  20.3°) [C]. Its back edge is then about **71 mm above the floor** and next to the feedthrough wall. Coming down
  to level, the back strip sweeps the band from the feedthrough wall to **about 12 mm in** (the edge, plus J1's and
  J3's 10 mm of depth behind it), from **about 16 mm up to about 71 mm** above the floor, and J1's and J3's tops
  higher still [C]. The HQ011 base wall is 77.5 mm high (the box table's note on M3), so no place on it for
  FL1–FL4 clears the sweep: they are fitted after the board, which the part allows.
  - **Each is screwed in from outside.** The 4400-093LF is a bushing part (CTS catalogue p.22, style 1): hex body
    3.0 long, 4.0 across flats, M3 × 0.5 thread 4.0 long, 11.0 ± 1 and 12.0 ± 1 leads. Its thread goes into the
    feedthrough wall's tapped M3 hole from outside, hex on the outer face, which bonds its case to the wall
    [A: the face bare under it]. Inside, about 12.5 ± 1 mm stands in from the inner face (1.5 of thread past the
    2.5 mm wall and the 11.0 lead), above J1 and J3. The nut and lock washer CTS supplies run onto that 1.5 mm
    from above with the lid off, if used as a lock [A]; the bond does not need them.
  - **Then the inner leads are wired.** Each inner lead's wire is soldered to it in place, from above with the lid
    off (a wire fitted first would turn with the part as it is screwed in, and its JST VH housing would not pass
    the M3 hole), and its housing plugged onto J1 or J3. The packs' outer leads are wired outside.
  - **The battery-lead entry is these four parts.** Each pack conductor enters only through its own feedthrough
    (spec §7.3), so nothing else on the feedthrough wall is fitted before the board. Nothing needs to be fitted
    before the board: the tapped holes are reached from outside, and the inner leads from above.
  - The floor posts by that wall (box Y 7.0) are 8 mm tall, below the sweep.

  **The board slides on the standoffs' tops.** Its height is held by the threads in the cut-outs, so it cannot
  be lifted over them. No through-hole lead lies in any standoff's 10.8 mm path. H3's and H5's standoffs start
  beyond the panel edge, so over the last 7.0–7.5 mm the edge rides onto them: a standoff 0.1 mm proud of the
  other four stops it [A]; check at the dry fit.
- **J12 and the board's thickness** (R-L83): keep the 1.61 mm board; do not rely on J12's snap (Rev D: "pcb thickness
  max: 1.6mm", as Rev C).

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
| **GND**, motor corner | x 0–84, y 0–60: HS1/HS2, Q12/Q19, the eight TO-220 bridge transistors, the drivers, the bulk capacitors and J7 | at one point: the moat's single opening, x 84–85.5 at the top edge (y 2–10 since Step 9q), beside J1's GND |
| **CHASSIS** | the cable side, x 117.5–175, y ≥ 115.5 (below U6/U9's gap), the BNC shells and J12's shell. The island starts at x = 117.5 so that it takes in R13 and C22's CHASSIS pads | only through R13 ∥ C22, which straddle the gap line at (119.5–123.5, 114.5); and at RF through the four feedthroughs |
| **RWD_RTN / WIT_RTN** | each BNC loop | to CHASSIS only through NT1/NT2, at its own shell |
| **GND_ISO** | the status-link island around J12 and U57's side 2, x ≈ 68–85, y ≥ 120 | never (ISO7710) |

---

## 4. The floorplan

```
 y=2  ┌─────────── feedthrough wall (11.3 mm off):  FL1/FL2 → J1   FL3/FL4 → J3 ───────────┐
      │ H1  HS1 [Q12]   HS2 [Q19]  │o│ J1 F2   J3 F3                                FID1   │
      │  C84 R69  C87 R80          │p│  D2 Q2 U4  D3 Q5 U5   Q1 (R14 C29 C30)              │
      │  Q8..Q11  Q15..Q18 (bridges│e│  U22 U29     C7 U1 (+5V)   U2 (+3V3)          H2    │
      │  U53 Q6 Q7 Q13 Q14         │n│  U8 U30 U25 U21 U26  C12  U36 U52   : logic grid    │
 y=60 ├──────────────── moat ──────┘ │  SW7  U10 Y1 U41 U51 U35  (step clock)        H4    │
      │ J6 U202 U48   J11 TP1 TP2    U50 U55 U27 U34 U37                                   │
      │ J8 U3  U44 U43 U56 (MCU)  U54 U13 U23 U24 U12 U33 U38 U7                          │
      │ J9 J10 U32 U31 U42 U40 U39 U11 U28  SW2 SW3  U14 U15 U201 U17 J202  D7       H6    │
      │ U46 U49 U16 U18                        R13 C22 ── U9 ── J201 U203 ── U6 ────── │ y=114.5
      │ U45 U47 U20 U19   U57 (ISO7710)                                                    │
      │ H3 SW4 SW6 SW5   [GND_ISO island]  J13 J14   FB2 TVS2 D5 NT2   FB1 TVS1 D4 NT1  H5 │
 y=140└──────────── panel wall: J12 (M8, x 74)  ··········· J5 (x 131) ⊓   J4 (x 157) ⊓ ───┘
                                                          notches under the BNC flanges
```

The board's left edge faces the fluid bay. J6 (encoder), J7 (motor) and J8 (ABD05) are on it,
in that order of distance from the pump. Off-board parts are drawn on Dwgs.User:
- **BT1/BT2** stand on the two S-7000F plates outside the enclosure, beyond the feedthrough
  wall. The plates are drawn above y = 0, with a label saying they are outside.
- **FL1–FL4** sit in the feedthrough wall, directly above J1 and J3.
- **The Boxer 9QX pump** (Step 9n; drawing 9802.7[X]0 rev 00) stands on the plate in the fluid bay *(box)*:
  50 wide × 71 high (85 with the flip-top open) × 79 deep, its axis across the box, the motor and encoder (49)
  towards the feedthrough wall and the head (30) towards the panel. Box X 12.5–62.5, Y 15–94 (board x −62.5 to
  −12.5, y 4.5 to 83.5), level with J7 and J6. The tube leaves both sides of the head, 29 mm above the pump's
  base; 12.5 mm is left on each side for its bends (Dwgs.User). The tube's bend radius is not on the 9QX drawing: the
  12 mm allowance is [A] (review M-11). Its 300 mm leads reach J7 and J6. The flip-top
  opens only with the lid off (10 + 85 = 95, the whole inside height). It mounts on a bracket through its
  37 × 44 mm cut-out with 3 × M3 (32 apart).
- **The ABD05 slot** (35 × 35 × 30 mm, 2 × M4 on a 27 mm diagonal) is in the fluid bay between the pump
  head and the panel wall, box X 20–55, Y 100–135, level with J8.
  - The first boards ship without the sensor (spec §6.4). A printed dummy block of the same
    footprint holds the tube at the same channel height.
  - The tube drops into the channel on its top face; the cable leaves its bottom face.
- **The tube route.** The bottle is outside. The inlet leads to the pump head, then the ABD05
  channel (or the dummy), then the stainless union at the panel wall, then out of the box.
  - The draft puts the union at the **panel wall, in the fluid bay** (box X 31.5–43.5, board x −43.5 to
    −31.5). The delivery line then leaves on the coaxes' route (spec §7.2: both coaxes run the same
    route; the delivery line goes to the same booth).
  - The spec does not name the union's wall. This is an assumption the owner may change.
  - **The inlet** comes through the **same panel wall**, in the fluid bay beside the union (box X 12.5–25,
    clear of the ABD05 slot), so that both tubes run to the booth with the coaxes and nothing wet crosses the
    feedthrough wall, which carries FL1–FL4 and the battery leads. A second bulkhead union, or a grommet,
    is [A] (review M-11); the owner places it with the union.
  - **Keep drips off the board.** The outlet tube's bend leaves the pump head on the board's side, above J6's
    plug at the left edge (and J7's above it). Clip the tube to the plate below the head's outlet, so that a
    drip runs down the tube to the floor of the bay and not onto J6 or J7 (a drip loop does the same). The
    plate's left edge, under the bay, is the low point.

**Packing.** The anchored parts (§6) are placed by hand-chosen coordinates in the generator.
The rest are packed automatically:
- **Logic packages** go on a regular 10 × 13 mm grid. The regular rows leave even routing channels.
  - Which package takes which slot is chosen by simulated annealing from a fixed seed
    (`assign_logic`), to make the total net length least, with the step clock's three nets
    weighted most, then `REWARD_IN_RAW`.
  - The first draft filled the slots in schematic order. The change cut the sum of all signal
    nets' minimum trees from 11.9 m to 8.8 m. Fix round 2 gave back 0.5 m of fix round 1's 8.3 m to bring
    `REWARD_IN_RAW` and STEP in. Step 9n Part 2 raised `REWARD_IN_RAW`'s weight from 16 to 32: on the
    narrower board it came out at 30.2 mm, over its 30 mm.
  - **The result is frozen** in `placement-frozen.json` (see the top of this file).
- **Each two-pin part** goes to the free spot nearest the pad it shares a signal net with.
- **Each IC's own 100 nF** is paired with it one to one (the schematic draws one beside each) and
  goes first, its supply pad at the IC's supply pin. All 53 ICs on +5V or +3V3 have theirs within
  1.38 mm (U50 the worst). U7's and U57's go before the logic grid, U1's and U2's 22 µF output capacitors
  with the regulators themselves.
- **The other supply capacitors** (bulk) go to the rail pin of the nearest IC on their own sheet.

The grid is a starting point, not an optimisation. The owner will move parts for routing.

---

## 5. Placement rules, measured (Step 2)

Every row with a test name is asserted on the written board by `tests/test_placement.py`. Each
of those checks is also run against a copy of the board mutated to break that one rule, and must
fail there (`test_negative_control[…]`; `test_every_check_has_a_negative_control`). Rows marked
**routed** are measured on the routed copper, by `tests/test_routing.py` (§7, §9).

| Rule (source) | Placed | Measured | Test |
|---|---|---|---|
| Board: 4 copper layers, 175 × 138 outline (y 2–140, the table's `depth`), PCBWay #1 dielectrics (Step 1) | | | `outline_and_stackup` |
| Every pad inside its own courtyard (Task 4 suite) | | | `courtyard_encloses_pads` |
| No pad overlaps another part's pad (Task 4 suite) | | | `no_pad_overlaps_another_parts_pad` |
| Nothing inside another part's hole (Task 4 suite; the `wl-shook` 9.65 mm hole) | | | `nothing_inside_another_parts_hole` |
| No two courtyards overlap, except **Q12 with HS1 and Q19 with HS2**, which are bolted together. The same two pairs, and no others, are exempt in the hole check, in the generator and in KiCad's DRC | | | `no_courtyards_overlap` |
| **Q12 and Q19 on their heatsinks' webs:** tab to web 0–0.5 mm, body inside the pocket, leads inside the web's notch | Q12 (24.46, 11.28), Q19 (61.46, 11.28) | **0.23 mm**, the Sil-Pad's thickness | `pass_devices_sit_on_their_heatsinks` |
| **J4, J5 and J12 on one wall** (§2): J12 seats on it, 1.7 mm outside the edge; the BNCs' seats `j12_lead` (1.2) behind it, 0.5 mm outside the edge | J4 (157, 132.08), J5 (131, 132.08), J12 (74, 133.9) | 0.0 mm each from its line | `panel_connectors_seat_on_one_wall` |
| **J12 seats first** at every tolerance corner (§2, fix round 3), and no BNC stands off more than its 2.4 mm of shims | J12 leads each BNC by 1.2 | 0.0 mm at the worst corner; BNC stand-off 0–2.4, 8.8 of 9.8 mm of thread | `j12_seats_first` |
| **The board stops behind each BNC flange** (§2): no board from the flange's worst rear face (pin + 6.92) to the wall, across its 15.5 mm; the edge there ≥ 1.3 mm from the wall | notches 17.0 × 1.5 mm at x 148.5–165.5 and 122.5–139.5, bottom y 138.5 | edge **3.2 mm** from the wall, **0.5 mm** short of the flange | `board_stops_behind_the_bnc_flanges` |
| A mounting hole by the BNCs, ≤ 20 mm | H5 (170.0, 135.0) | 13.3 mm from J4 | `mounting_hole_by_the_bncs` |
| Copper ≥ 0.3 mm from the edge, notches included (PCBWay); every courtyard on the board except J4, J5 and J12's barrels, over the panel edge only | J4/J5 front legs | **1.89 mm** from the notch's edge | `board_edge` |
| **R-L60 test 1:** each tie's CHASSIS pad tracked ≤ 5 mm to its own BNC's shell pad; no CHASSIS zone on that pad | NT1 → J4, NT2 → J5, to each BNC's rear right shell leg, 1.0 mm F.Cu tracks; the test adds up bends | **3.41 mm** each | `tie_tracks` |
| **Clamps at the ties:** each BNC clamp's and TVS's anode ≤ 3 mm from its loop's tie pad, so a strike goes TVS → tie → shell | D4, TVS1 at NT1; D5, TVS2 at NT2 | 1.39 mm (BAT54), 1.89 mm (TVS) | `clamp_anodes_at_the_tie` |
| **The GND–CHASSIS bond** stands across the line: R13 and C22's GND pads on the logic side, CHASSIS pads inside the island | R13 (119.5, 114.5), C22 (123.5, 114.5), both rot 270 | | `bond_straddles_the_line` |
| **R-L60 test 2:** a gap band ≥ 1.0 mm under U6 and U9, between pins 1–2 and 3–4, with no copper of any net on any layer; a rule area forbidding tracks, vias and pour on all four layers | U6 (159, 114.5) rot 90, U9 (133, 114.5) rot 270, both with their cable side down | band 1.0 mm (tested); rule areas **2.0 mm** across the barrier, 12 mm long | `coupler_gap` |
| **R-L60 test 3 / ES-001, ES-002:** every clamp and TVS ≤ 10 mm, found by net, and **measured from the clamp's pad to the same net's pad on the connector**, the worst of its nets. On J13 the clamp also comes before the 470 Ω | D4 → J4 **5.05**, TVS1 → J4 **4.63** (to the nearest shell leg; the VBM511's rear legs are 3.175 mm behind the pin); D5 → J5 the same; **D1 (PTVS5V0S1UR,115, CFP3) → J8 5.25**; D11 (TPD2E1B06) → J12 5.20; D10 → J12 7.38; D12 (TPD2E1B06) → J13 **4.45**; D201 → J6 3.79 (A) and 5.49 (B), D202 → J6 2.56 mm | as placed | `clamps_at_connectors` |
| **R-L60 test 4 / BE-003:** no GND via within 10 mm of a BNC's origin | retired: no BNC remains (Step 9o) | | `no_gnd_via_near_bnc` |
| **Nothing internal on the cable side:** every pad, track, via and zone on every layer, from the gap line to the panel, is CHASSIS or one of the loops' own nets. A rule area named "cable side" and a DRU rule make KiCad's DRC say the same while routing (fill the zones first; DRC does not see an unfilled pour) | x 117.5–175, y 114.5–140 | | `nothing_internal_on_cable_side` |
| **ISO-KO:** no copper between the ISO7710's pin rows; rule area on all layers | U57 (75.75, 117.2) rot 270; area 10.8 × 7.25 mm | | `isolator_rows` |
| **ISO-KO:** GND_ISO island copper ≥ 8 mm from all other copper but CHASSIS (SLLSER9E §5.6, CLR/CPG for DW) | island around J12, D10, D11, R113, C102, U57 side 2 | | `island_clearance` |
| **ISO-KO:** In1/In2 cut back 8 mm round the island | rule area x 60–93.4, y 112.8–140, In1 and In2, no pour; and on F/B, no pour within 8 mm | | `inner_planes_cut_back` |
| **Motor corner (Step 1):** every drive-sheet power part inside x 0–84, y 0–60; no other part in it | HS1, HS2, Q12, Q19, Q8–Q11, Q15–Q18, the drivers, C84, C87, R69, R80, J7 | | `motor_corner` |
| **Motor corner's own return:** a no-pour moat on all four layers along the corner's right and bottom sides, leaving exactly one opening ≤ 10 mm, at the top edge | moat 1.5 mm wide; opening x 84–85.5, y 2–10, beside J1 | opening **8.0 mm** on each layer (7.0 until Step 9q, 9.0 until fix round 5) | `moat` |
| **R-L59:** D7, D8 and the timing R/C (R58 820k, C80 270n, R44, C43 220n) ≥ 30 mm from HS1/HS2 and the pass devices Q12/Q19, and ≥ 20 mm from the linear regulators U1–U3 | beside U17 at (153, 100), lower right | **106.7 mm** nearest to a heatsink or pass device (D8 to HS2); **55.7 mm** nearest to a regulator (D7 to U2) | `timing_away_from_heat` |
| **Bypass:** every IC on +5V or +3V3 has a 100 nF of its own (none counted twice) ≤ 3 mm from its supply pin, copper to copper | 53 ICs | **1.38 mm** worst (U50) | `every_ic_has_its_own_bypass` |
| **D2/D3 at their pack nodes** (Step 9g, M-5): Schottky's pack pad ≤ 5 mm from the controller's VIN pin and ≤ 2 mm from its FET's drain | D2 at (98.8, 17), D3 at (130.8, 17) | D2 → U4.7 4.37, D2 → Q2 drain 1.24; D3 → U5.7 4.37, D3 → Q5 drain 1.25 mm | `pack_nodes` |
| **R15/R16 at the GATE pins** (M-5): copper ≤ 3 mm | R15 (104.9, 22.8), R16 (136.9, 22.8) | **1.47 mm** each | `pack_nodes` |
| **Kelvin VIN/SENSE** (4414fc pp.7–8, M-6): placement's share — VIN (pin 7) ≤ 3 mm from its FET's drain, SENSE (pin 6) ≤ 3 mm from its source | U4 under Q2, U5 under Q5 | U4.7 → Q2 drain 1.43, U4.6 → Q2 source 1.91; U5 the same | `kelvin_placement` |
| **D2/D3's GND pad** ≤ 10 mm from its header's GND pin (the surge's return) | D2 to J1, D3 to J3 | **9.42 mm** each; F2 and F3 stand between (§6.5) | `surge_return_to_the_header` |
| **CK-002:** STEP_CLK, GATED_STEP and STEP each < 100 mm. Before routing, the minimum spanning tree over a net's pads stands in for its length | U10, U21, U25, U26, U27, U34, U41, U50, U51; R59 at U34 (138.0, 71.4) | STEP_CLK **37.6**, GATED_STEP **39.6**, STEP **50.9 mm** (142.5, 69.8 and 180.9 in the first draft). The check also holds STEP to 60 mm | `step_clock` |
| **CK-003:** every pad of those nets and of the oscillator ≥ 10 mm from either BNC | | | `step_clock` |
| **The crystal at U10:** Y1, C33, C34, R24, R25 ≤ 8 mm from pins 10 and 11, each net ≤ 15 mm | Y1 (123.5, 62.4), right of U10 | OSC_IN 11.5, OSC_OUT 7.1, XTAL_MID 13.2 mm | `crystal_at_its_oscillator` |
| **Long runs brought in:** LDO3_IN ≤ 20 mm, each preset line DIP_BITn ≤ 70 mm, REWARD_IN_RAW ≤ 30 mm (100 kΩ pull-up, no capacitor, and it requests doses) | Q3, Q4 at U3; SW2, SW3 under the counters; U7 (163, 86.5) above U6 | LDO3_IN 12.0 mm (was 121), presets ≤ 54.8 mm (were 120–137), REWARD_IN_RAW **28.7 mm** (was 140 in fix round 1) | `long_runs` |
| **Regulator output capacitors** C7, C12, C17 ≤ 5 mm from U1's, U2's and U3's OUT pins (TI SLVS720F §11.1 item 4; design-review BL-35). TI gives no distance; 5 mm is this draft's | C7 (118.1, 35.9), C12 (142.6, 42.8), C17 (16.9, 84.2) | 1.12, 4.38 and 1.12 mm; U1's and U2's tabs keep C12 from coming closer. They are placed with U1 and U2, before the logic grid | `regulator_output_capacitors` |
| **The board carries the netlist:** every part, value, footprint and pad net against `juicer.net`, without the generator | 367 parts | | `test_the_board_carries_the_netlist` |
| Kelvin traces separate, carrying no load current | met | — | **routed** (`check_kelvin`) |
| **TP1/TP2** (Step 9j): side by side; no tall part within 8 mm; ≥ 25 mm from the BNCs and from U6/U9's cable side; R116 ≤ 5 mm from the MCU's pad | TP1 (73.25, 66.34), TP2 (79.25, 66.34), above U56; R116 at (76.25, 72.84) | 6.0 mm apart; 87.5 mm to the nearest BNC; R116 → U56 pad 38 **1.04 mm** | `test_points` |
| **BL-25:** J7 and J8 ≥ 20 mm apart, both labelled, each label clear of every part | J7 (5.15, 49.75), J8 (2.95, 81.0); silkscreen "MOTOR J7", "ABD05 J8 (not motor)" | **26.8 mm** courtyard to courtyard | `motor_and_sensor_headers_apart` |
| **The encoder's input chain** (Step 9n Part 2 addendum): each lead's clamp ≤ 6.0 mm from J6's pin on its net; each series 1k and 27 pF ≤ 4.0 mm from the CD74HC14 input it feeds. D201 is one SOT-563 for A and B, and J6's pins are 2 mm apart, so B's clamp cannot stand at its pin | D201 (9.6, 68.0), D202 (3.9, 76.2), U202 (19, 70) rot 90 | clamps: A 3.79, B 5.49, Z 2.56; R209/C203 1.30/1.05, R210/C204 3.80/3.79, R211/C205 1.05/1.63 mm. Measured with KiCad's own pad shapes these come out a little larger (review M-12): C204 **3.86** (0.14 mm inside the 4.0 limit), C205 1.79, D201 B 5.52. The parser's figures stand for the test; the margin to watch is C204's | `encoder_chain` |
| **The select headers' parking sites** (Part 1 re-review N2): a shunt parked on pin 1 alone (the bypass) hangs beyond pin 1, in line; that spot, to 4.06 mm past pin 1's centre and 1.5 mm each side, is clear of every part and on the board. Drawn on the silkscreen | J201 (143.05, 108.23) rot 180, site x 141.55–144.55, y 109.5–112.29; J202 (159.0, 98.23) rot 180, site x 157.5–160.5, y 99.5–102.29 | clear | `shunt_parking_sites` |
| **N-10:** C104 and C105, the PRIME/PURGE lead filters, at U30's inputs (pins 3 and 5) | U30 (103, 47.5); C104 (98.0, 45.5), C105 (98.0, 49.5) | **1.05 mm** each (were 20.0 and 17.6: the region they were searched in began below U30) | `lead_filters_at_their_schmitt` |
| **U203 (GL's latch) beside U201** (Part 1b review M-8): see §6.9 | U203 (150.1, 109.4) rot 270, U201 (145.0, 96.2) | L_R_N 13.0, L_F_N 16.1 mm (minimum trees); L_RC (R212, C207 at U7 pin 9) 5.5 mm | recorded |
| **The placement is frozen:** every part where `placement-frozen.json` says, on its side | 367 parts | moved, turned, flipped, deleted: each caught (negative controls) | `test_no_frozen_part_has_moved` |
| **The box** (fix round 1): every wall figure from `enclosure.json`; H2/H4/H6 on the right wall's posts; each hole a slot giving an M3.5 ± 0.6 in y, its head clear of every courtyard; the board 0.5 mm inside the box's R3 corner | H1–H6, the lower-right corner | slots 3.7 × 4.9; corner 1.63 mm from the radius' centre | `holes_on_the_posts`, `holes_float_to_the_seat`, `board_clears_the_box_corners` |
| **The generator protects hand work** (fix round 1, I-1 and I-2) | scratch copies of `hardware/` | a changed table refused, then `--apply-box` moves J4/J5/J12, the notches and H2/H4/H6 only; `--freeze-from-board` leaves the board's bytes; a track or hand move refused, `--force` says what is lost | `test_apply_box_…`, `test_freeze_from_board_…`, `test_the_generator_will_not_overwrite_hand_work` |
| PCBWay minimums in DRC | `juicer.kicad_dru` | | `test_dru_carries_pcbway_minimums` |

The numbers come from `pytest tests/test_placement.py -k report -s`, which prints them from the
board.

---

## 6. Rationale, rule by rule

### 6.1 The isolation boundary under U6 and U9 (R-L60; spec §7.2, §4.1, §2.2)

- **One gap line serves both couplers.** U6 and U9 sit on one horizontal line, y = 114.5.
  - U6 is turned so its LED (cable side) faces the panel. U9 is turned so its phototransistor
    (cable side) faces the panel.
  - The cable side is therefore everything below the line between x = 117.5 and the right edge.
    That is one contiguous region for the CHASSIS island; the GND side lies above the line.
  - R13 and C22 straddle the same line at x 119.5–123.5, GND pad up and CHASSIS pad down. The
    single bond sits on the boundary it bonds.
- **Each loop is compact and lands at its own shell.**
  - The BNC's courtyard covers the board from y = 127.05 to the edge (its rear legs are 3.175 mm behind
    the centre pin, its body 4.78), so the loop's parts stand in the 11 mm between it and the coupler. The order runs centre pin → FB → R → TVS → clamp, then up to
    the coupler's cable-side pins.
  - Each tie (NT1, NT2) sits with its CHASSIS pad above its own BNC's rear right shell leg, 3.41 mm
    away (4.16 mm to the 112487's ground pin before). A dedicated 1.0 mm F.Cu track joins them, and the generator writes that track. No
    CHASSIS zone may connect to the tie's pad except through it.
  - The TVS's and the clamp's anodes are at the tie's other pad. A strike's current then runs
    anode → tie → shell in a few millimetres and crosses nothing. In the first draft the tie was at
    the far end of the row.
- **J4 and J5 are 26 mm apart, centre pins 7.92 mm in from the panel edge** (x 157 and 131). Both coaxes run one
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
  (x = 84) and bottom side (y = 60). It has **one opening, at the top edge (x 84–85.5, y 2–10
  since Step 9q; y 0–9 as ruled, y 2–9 on the 138 mm board), directly beside J1's GND**. The drive's return current therefore reaches the battery entry
  without crossing the logic ground.
- **The trade-off.** Five slow logic signals (six since Step 9t: `MOTOR_CUT_MCU`, §7 item 15) cross the moat between the
  phase logic and the corner: PHASE_A_DIR, NOT_PHASE_A_DIR, PHASE_B_DIR, NOT_PHASE_B_DIR and
  HOLD. U51/U52 sit right of the moat at (143, 60.5) and (163, 47.5), and U17 at (153, 100). VBAT and +5V cross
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
parts (R58 820k, C80 270 nF, R44, C43 220 nF) sit at the lower right, at (153, 100) (H6 took the
right-edge place at (163, 100)):
- **106.7 mm or more** from the nearest heatsink or pass device;
- **55.7 mm or more** from the nearest linear regulator (U2). The regulators are not in R-L59, but
  they dissipate too, and no source states how much. An earlier position, by the right edge at
  y = 50, put D7 beside U2 and was dropped for that reason.

The test's floors (30 mm and 20 mm) are this draft's choice; R-L59 asks for "away" without a
number. The cost is a longer HOLD trace to the motor corner.

### 6.5 The battery path (Step 9g; Step 9m, R-L75; 4414fc pp.7–8)

- **Each pack's cluster is in a row:** J1 → F2 → D2 → Q2 → U4 for pack A, at x ≈ 86–112, and
  J3 → F3 → D3 → Q5 → U5 for pack B, at x ≈ 118–144. Q1 is at x ≈ 150, with its soft-start parts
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
  - **SW8** (PRIME) and **SW9** (PURGE) wire to **J13** (Micro-Fit 2 × 2) at (97, 126), turned so
    that its PRIME and PURGE pins face up the board. Their ESD array D12 stands there at (95.5, 120.65),
    4.45 mm away, and the 470 Ω resistors R117 and R118 come after it. They are in parallel with SW4 and SW5.
  - **SW1** (the power toggle) wires to **J14** (Micro-Fit 1 × 3) at (105.9, 123). Both moved 5 mm left in
    Part 2 to stay off the cable side, which now starts at x = 117.5.
  - The two go to their switches as two separate cables (spec §7.3).
  - Both headers stand between the GND_ISO island and the CHASSIS island, on the logic side of
    each. Dress their leads away from the motor leads and from the BNCs.
  - **SW10** (the `PURGE` button that stays in, Step 9v) has no header: it is wired across SW9 at SW9's lugs. Same hole as SW8 and SW9: Ø13.60 mm with a flat, 12.90 across.
    - **Proposed place** *(box frame; the owner's to settle, like SW8's and SW9's, which have no drawn place either)*: the panel wall, box X 110, 50 mm above the inside floor, with SW9 at X 130 and SW8 at X 150 on the same
      line. The sheet asks for 20 mm between centres. SW1 goes anywhere that SW8 is not beside it, and never beside SW10.
    - **Room** *(calculated)*: the 17.5 mm bezel spans 41.3 to 58.8 mm. The base's wall ends at 77.5, where the lid begins. The body reaches 19.1 mm inside, plus the leads, over the board, whose top is at 17.6: over
      SW4 to SW6, U45 and U47 (box X 92 to 129), all low. J13 and its plug are at box X 172, the ports at 189 to 233 and J12 at 149, 27 mm lower.
    - Fit the switches after the board is in: it tilts in along this wall (§2). The wall, 2.5 ± 0.3, is inside the sheet's 1.5 to 5.5 mm.
  - The panel layout is the owner's (Task 14). All four switches go through the same wall as the
    BNCs or through the lid; the leads must let the lid open.
- **SW4–SW6** (PRIME, PURGE, health check) stay on the board, bottom left, for the bench.
- **SW2/SW3** (the DIP presets) are at (95.6–117.5, 94.5–117.7), under the counters they load.
- **J11** (SWD) is mid-board, not at an edge. Nothing stays on it during a session (spec §7.2).

### 6.9 The index gate, its selects, and GL's latch (Step 9n Part 1, 1b; Part 2)

- **U201** (SN74HC11, the index gate) stands at (145.0, 96.2), by the index latches it feeds (U38's
  ENCODER_Z), with C201 at its supply pin.
- **J201 and J202**, its select headers, stand with pin 2 at U201's select inputs (pins 2 and 13),
  R204/R208 beside them. Each was placed in the first orientation whose **parking site** was free too:
  the shunt sits on pin 1 alone for the bypass, and hangs one pitch beyond it, in line. The sites are
  blocked for every later part and drawn on the silkscreen, so the builder sees where a parked shunt goes
  (Part 1 re-review N2; `shunt_parking_sites`). Moving a shunt is a step in spec §12, so leave finger room
  over the headers and their sites when routing.
- **U203 (GL's latch) is beside U201**, not by its twin U49 (Part 1b review M-8: the reviewer's first option).
  Its two outputs, L_R_N and L_F_N, go only to U201's pins 3 and 4: 13.0 and 16.1 mm as minimum trees, where
  by U49 at (31, 108.5) both would cross the board. Its inputs ENCODER_A/_N and ENCODER_B/_N are the four
  nets J201 and J202 already bring to U201, so only ENC_Z_N comes from further away. GL's RC, R212 and C207,
  stands at U7's pin 9 (L_RC 5.5 mm), U7 at (163, 86.5).
- **The encoder's input chain** (fix round 1, review I-2) is at J6 on the left edge: each lead meets its
  TPD2E1B06 first (D201 for A and B, D202 for Z), then its 1 kΩ, its 27 pF and the CD74HC14 U202 at (19, 70);
  the stated limits are in §5 (`encoder_chain`).

---

## 7. The routing (Step 9q, 2026-12-23): each rule, and how it was met

**How it was routed.** The rules, the planes, the power copper and the nets that must not be left to a router are
drawn in `hardware/gen/juicer_routing.py`. `hardware/gen/route_juicer.py` locks that copper, routes the other
sensitive nets group by group with KiCadRoutingTools 0.24.5, then autoroutes the rest at the board's own net
classes. `hardware/gen/push_route.py`, this repository's own, joins the last nets, which KiCadRoutingTools could not:
it cuts what stands in the way and lays that again, at a price that rises where nets keep fighting. No part moved.
"Drawn" below means laid by hand in `juicer_routing.py`; "router" means either program.

**Stack.** F.Cu signals and power; In1 and In2 whole GND planes (R-L80), with no track on either; B.Cu signals and
two power strips. GND is poured on all four layers.

| Net class | Track / gap (mm) | Via / drill | Why |
|---|---|---|---|
| Default | 0.15 / 0.15 (the sensitive groups 0.2 / 0.2) | 0.5 / 0.2, then 0.6 / 0.3 where it fits | logic; at 0.2 / 0.2, and with 0.6 / 0.3 vias, the sequencer's nets do not all fit |
| Battery (PACK_x, VCELL, VBAT) | 0.5 / 0.2 for taps; pours carry the current | 0.8 / 0.4 | 1.36 A peak, 3 A fuses |
| Motor (phases, returns, senses) | 1.2 / 0.25 | 0.8 / 0.4 | 0.68 A a phase, 1.0 A rated; 2.3 A at 10 °C |
| Rail (+5V, +3V3, ABD05, LDO3_IN) | 0.5 / 0.15 | 0.6 / 0.3 | ≤ 0.4 A |
| FiberLED | 0.6 / 0.2 | 0.6 / 0.3 | inductance |
| Chassis | 2.0 / 0.5 | none used | ESD |
| Clock (oscillator, step clock) | 0.2 / 0.22 | 0.6 / 0.3 | 0.22 is what fits between two SOIC pins |

**PCBWay's published limits** (pcbway.com/capabilities.html, standard process, read 2026-12-12) cover all of it:
least track and gap 0.1 mm; least hole 0.15 mm; least annular ring 0.15 mm, which every via here meets exactly. The
page charges extra for holes **under** 0.2 mm or over 6 mm. It names no charge for 0.15 mm tracks. It is not a
quotation: the order's quote decides. **A 0.2 mm hole has no margin in depth:** the page allows a board of at most
1.6 mm for it, and a depth-to-hole ratio of at most 8 in the normal class; this board is 1.561 mm (7.8 : 1), nominally
1.6 (8.0 : 1), ± 10 %. So the routing's last pass gives each such via a 0.3 mm hole where there is room, else 0.25
(`route_juicer.py`, `grow`), up to 0.5 mm to the side. 110 of 2160 vias keep the 0.2 mm hole for want of room;
108 have 0.25, 1864 have 0.3 and 78 more. `pcbway-assembly-remarks.txt` asks PCBWay about the 110 with the quote.

1. **Kelvin VIN/SENSE** (4414fc pp.7–8, M-6). Drawn. U4/U5 pin 7 has its own 0.25 mm trace from its own FET's drain
   pad, pin 6 its own from its own FET's source pad; both pours stop at the pads' edges, so neither trace leaves a
   pour or carries load current (`check_kelvin`).
2. **D2/D3's GND return.** Drawn: a solid F.Cu pour from each anode pad to its own header's GND pin.
3. **Clamp anodes.** The BNC loops and their ties are retired. D201, D202 and D12 go to GND by the plane.
4. **CHASSIS and the ports.** Drawn: one F.Cu track, C22.2 and R13.2 to H5, 2.0 mm wide (1.1 mm for the 3 mm between
   the two parts), no via and no pour (`check_chassis`). Each LED's cathode is one 0.6 mm F.Cu track; the anode zones
   are filled on both outer layers; `REWARD_IN_RAW` stands over 5 mm from any LED track (`check_led_loops`,
   `check_receiver_apart`).
5. **The moat.** The opening is y 2–10 (y 2–9 before; R-L80 ruled 9 mm, y 0–9, before the 138 mm board). VBAT
   crosses there as a B.Cu strip; the five slow signals of §6.3, `MOTOR_CUT_MCU` and +5V cross there as seven drawn F.Cu lanes beside
   J1's pour. The router's copy of the board closes the rest of the moat to tracks, so nothing crosses elsewhere,
   and GND's fill crosses only at the opening on all four layers (`check_moat`).
6. **GND_ISO island:** retired with the ISO7710 (Step 9o).
7. **Thermal vias.** Drawn: 15 under each tab of U1, U2 and U3, in the gaps of the paste mask. **Q1, Q2 and Q5 have
   none under the pad, by decision:** each dissipates about 15 mW at 1.36 A, and their pads are not on GND.
8. **The supply rails.** Drawn: +5V's 1.5 mm trunk from U1 to the fiber corner (148 mm, eleven 1.2 / 0.7 vias).
   The reward receiver U204 is specified from 4.75 V and U1's low corner is 4.788 V; on 0.5 mm tracks it stood at
   4.58 V, and the fiber LEDs at 57 mA of their 60. `check_supplies` holds every IC, the encoder and the LEDs to their data
   sheets' least supply, with every load at its worst at once. Thin stretches are judged by what they carry
   (`check_rail_stretches`, R-L109: ≤ 25 mV, < 10 °C, each IC past one with its own capacitor on its side).
9. **Crystal Y1.** Drawn: OSC_IN 11.2, OSC_OUT 12.2, XTAL_MID 18.3 mm, all on F.Cu with no via, GND whole under them
   on In1 (`check_crystal`, CK-004).
10. **The step clock** (CK-001 as amended, CK-002): on outer layers over unbroken GND, each under 100 mm
    (`check_step_clock`). **The encoder's inputs** were routed before the autorouter, from J6 past their clamps.
11. **Pours are not cut** (Step 9q). A router calls a net joined when any copper joins it, and DRC agrees, so signal
    tracks cut the motor's return, VBAT at Q1 and the LEDs' anode copper with DRC clean. Those pours are closed to the
    router's tracks, and `check_power_pours`, `check_power_pours_in_one_piece` and `check_led_loops` measure them.
    **GND's outer pours** are stitched to the planes by `hardware/gen/stitch_gnd.py`: a via for each surface GND pad
    and for each piece of pour.
12. **Silkscreen.** The board's name, `wl-xreward rev A 2026-12`, stands in the motor corner, 1.5 mm high
    (`check_board_name`; the owner, 2026-12-23). Overlaps are warnings only and are not tidied (§9).
    **Battery and motor pours** carry their current at 10 °C even etched 20 % under PCBWay's drawing
    (`check_pour_widths`), and each surge and motor return has GND vias enough (`check_ground_returns`).
13. **The motor's phases.** Drawn, through-hole pin to pin with no via: A1 and B1 on F.Cu, A2 and B2 on B.Cu.
14. **The queue's nets (Step 9t).** `U209` stands at (57.113, 118.91), between `U20` and `U19`, with `C217` at its pin 5. The
    timing nodes (`REQ_WAIT_RC`/`RCB`, `DOSE_START_RC`, `U16`'s) and `REWARD_COUNT_P` are routed first and are short; they and
    `REWARD_IN` keep 0.6 mm from the step clock, the encoder's lines and the phases (`check_request_nodes`).
    **The tap** (R-L113): `REWARD_IN` passes `U50.6` and ends at `R222` on a drawn piece nothing else joins, so one broken track
    never leaves `U50`'s input floating (`check_request_tap`).
15. **The motor cut-off (Step 9t fix round 5).** `Q203` (81.25, 37.0, 0°) and `R223` (81.75, 33.35, 90°) stand inside the motor
    corner, on the GND that `VREF` refers to, clear of every courtyard by 0.29 mm or more. `Q203`'s drain joins `VREF` at `R85.1`. `MOTOR_CUT_MCU` crosses at the opening, in the lane between `HOLD` and +5V, the farthest there
    from `PHASE_A_DIR` (+5V moved out by one lane); beside `PHASE_A_DIR` J1's pour leaves no lane. With the MCU in reset only
    R223 holds the gate, so the long track ends in R223's pad and a drawn 3 mm piece with no via goes on to the gate: a break in the
    long track leaves the cut-off off. `check_motor_cut` holds that, and the coupling: the routed track is 108.3 mm with 2 vias, 22.4 mm of it within 2 mm of a direction line and none near a motor lead. Step 9t's margin assumes 110 mm beside each (10.2 pF each, a gate peak of 0.32 V), so the board is no worse. `HOLD` was routed again, for its old track ran through both parts.
    `check_drawn` holds every drawn track and via on the board: the router's clean-up had taken `HOLD`'s lane off once, with DRC clean.
16. **The queue's clear and the request nets, as Step 9t gave them (2026-12-23).** No part was added or moved; five nets changed at three parts'
    pins. `QUEUE_CLR` is new, one track from `U54.12` (93, 86.5) to `U11.14` (71, 95), about 24 mm apart
    part to part. `ARM` gains `U54.13` and `U208.6`; `U208` (140.2, 51) stands beside `U26`, where `ARM` starts.
    `ARM_GATE_X` loses `U208.6`, `POR` loses `U11.14`, and GND loses `U54.13`. `QUEUE_CLR` is a slow level;
    keep it off STEP_CLK and the motor's phase tracks, since a glitch on it empties the queue.
    **Fix round 1:** `U20.2` moves from `REWARD_EDGE_N` to `REWARD_EDGE_P` (`U16.13`, `U19`), and `U16.4` is left
    unconnected, so the old track between `U16.4` and `U20.2` goes.
    **Fix round 2** adds six parts and moves none: `U209` (57.113, 118.91, 270°; at (86.75, 94) until Step 9q's routing) with `C217`, `R219` and `C216`, `R220` and `C218`
    (`STEP_9T_REGION` in `gen_juicer_pcb.py`). `U16.4` is used again (`REQ_BUSY_N`, to `U8.6`), and `U20.2` and `U19.13` read
    `U209`'s output `REWARD_COUNT_P`. Keep `DOSE_START_RC`, `REQ_WAIT_RC` and `REQ_WAIT_RCB` short and away from STEP_CLK and the phase tracks.
    **Fix round 3** moves nothing. `U16.1` goes from GND to `REQ_WAIT_N` (with `U20.12` and `U209.2`), `U16.2` to +5V, and
    `U20.5` is unconnected; `REQ_WAIT_P` is gone. The request tap adds `R221` (80.987, 78.25, 180°) beside `U56.28` and `R222`
    (111.5, 70.83, 180°) near `U50.6`. `REWARD_IN` now also runs from `U205.2` to `U50.6`; `R222` joins it on `U50`'s side, last before the pin.
    **Fix round 5** adds two parts, item 15.

## 8. Off-board parts and where they go

| Part | Where | Board side |
|---|---|---|
| BT1, BT2 (NP-F L-series 2S, port-less) | on two SWIT S-7000F plates, **outside** the enclosure, beyond the feedthrough wall | J1 (pack A), J3 (pack B), JST VH |
| FL1–FL4 (CTS 4400-093LF, 10 nF, 10 A) | in the feedthrough wall, case bonded to it, one per pack conductor, directly above J1 and J3 | J1, J3 |
| Boxer 9QX 9802.740, the pump with its own motor and encoder (Step 9n) | fluid bay on the plate, box X 12.5–62.5, Y 15–94 *(box)*, level with J7/J6; motor body bonded to the enclosure (spec §7.2) | J7 (motor, XH-4), J6 (encoder) |
| ABD05 (deferred; dummy block on the first boards) | fluid bay, box X 20–55, Y 100–135 *(box)*, level with J8; 35 × 35 × 30 mm, 2 × M4 on 27 mm | J8 (XH-5, keyed) |
| Stainless outlet union | at the panel wall in the fluid bay, box X 31.5–43.5, bonded to the wall (assumed wall; §4) | — |

---

## 9. Checks run on this board

**Step 9q, the routed board with the motor cut-off (2026-12-24; the fallback: see the status at the top).** `tests/test_routing.py` holds what follows; each check has a negative control.

| Check | Result |
|---|---|
| DRC, all severities, zones refilled, `--schematic-parity` | 0 errors, 0 unconnected, 0 parity; 360 warnings, all silkscreen: 199 text over copper, 155 text over text or outline, 6 at the edge |
| Labels a builder needs (fuses, connectors, switches) | clear of copper and of other text |
| ERC | 0 |
| KiCadRoutingTools' `check_connected.py` | every net connected |
| KiCadRoutingTools' `check_drc.py` | 6 "soft joints", all false: it compares track ends only, and a third track runs through both. The 19 real ones of the same kind were mended, and `check_joints` holds that |
| Tracks and vias | 13,643 tracks, 19.1 m, of which 351 (0.99 m) drawn; 2160 vias, of which 158 drawn and 433 GND |
| Pack, VBAT and motor pours | the narrowest place is 1.1 mm (VBAT at Q1); 0.38 needed for 1.0 A and 0.57 for 1.36 A at 10 °C, both etched 20 % under |
| +5V | U204 4.770 V at worst (4.75 needed); U54 258 mV over, U7 277 mV over; the encoder about 4.74 V (3.0 needed) |
| GND planes | one piece each; holes run together to over 5 mm at 40 places (36 before the vias were enlarged; counted just before `HOLD` was moved back to its lane), the parts' own rows and mounting holes among them; the longest new one 9.3 mm at (113, 123), by J14, away from every fast net |
| Request nodes | 2.3–12.1 mm; `REWARD_COUNT_P` 15.4, `REQ_WAIT_N` 38.9, `REWARD_IN` 189.7 mm; none within 0.6 mm of a loud net |

**kicad-happy's analyzers** (schematic, PCB, cross, EMC, thermal; run on 2d8f157, before the motor cut-off, and not again since). No finding asks for a change:

| Finding | Verdict |
|---|---|
| KO-001 ×8, a via or hole in a keep-out | false: it tests the keep-out's bounding box, and the holes are the keep-outs' own. DRC and `check_chassis` test the shape |
| PM-001 ×2, PM-002 ×12, courtyards and the edge | by design: each heatsink stands on its own FET, the ports pass through the wall, the headers and heatsinks stand at the edge |
| CC-002 ×20, 0.15 mm signals; TE-001, test points | by design: logic level current; test points are TP1, TP2 and the headers (§5) |
| TV-001 ×5, Q2, Q5, U1–U3 | by decision: Q2 and Q5 dissipate milliwatts; U1–U3 have the vias their own calculation asks (`check_thermal_vias`), not the tool's 50 |
| PS-002, RP-002, power "planes" split | false: +5V, +3V3 and VBAT are tracks and pours here. The reference is GND, whole on two layers |
| XV-001, nine parts not on the board | by design: the batteries, FL1–FL4 and the panel switches are off the board |
| GP-001 ×194, gaps under signals | the tool samples a few points a track and counts each via's own clearance hole as a gap. Measured instead: the GND planes row above, and `check_step_clock` and `check_crystal` on the fast nets |
| CK-001/002/003, "clocks" on outer layers, long, near J11, J201, J202 | by design: no signal layer is inside; `WD_CLK` runs at the 675 Hz step rate and `DOSE_PULSE` once a dose, both over unbroken GND their whole length and 3.9 mm or more from the request nodes; J201 and J202 take jumpers and J11 a cable at the bench only |
| RP-001 ×11, no GND via beside a layer change | accepted: slow logic, its edges returned by two GND planes 433 GND vias join. The step clock's own vias are held by its check |
| DC-001 ×2, DC-003 ×2 | accepted: U2's and U204's capacitors stand 5.5 and 5.1 mm off (placement frozen); C14 is U3's feed-forward capacitor, output to feedback, and needs no GND via |
| DC-002 ×2, U206 and U207 have no capacitor | false: they are LEDs. Their drivers' feeds have C210–C213 |
| Schematic: PP-001, PU-001, RS-001, VM-001, DS-001, SS-001 | as triaged in earlier steps; the netlist is reviewed separately. The tool does not see the MPNs, which are in the BOM's own table |
| Thermal | none |

The figures below, from before the routing, are kept as the record (Step 9n Part 2, 2026-12-13, and Step 9o Part B).

**Step 9o Part B (2026-12-16):** ERC 0 (`--severity-all`). DRC (`--schematic-parity --severity-all`): **0 rule
errors, 0 parity issues**; 354 warnings, all silkscreen: 199 silk over copper, 149 silk overlap, and 6 silk past
the edge, which are the three ports' body outlines drawn over the panel edge (the bodies stand past it by
design, as J12's barrel did): accepted. 499 unconnected (unrouted). A new DRU rule keeps every net but
`CHASSIS` out of H5's bond area. The Step 9n figures below are kept as the record.

- **KiCad DRC** (`kicad-cli pcb drc --schematic-parity --severity-all`, KiCad 10):
  - **0 rule violations of error severity; 0 schematic-parity issues.**
  - **330 warnings, all silkscreen** (fix round 3; 332 before): 199 silk over copper, 129 silk overlap, and 2 silk past the edge,
    which are J12's barrel outline, clipped at the board edge: **accepted** (review M-13). J12's stock land
    draws the barrel on F.SilkS, and the clipped part is not printed. (333 at Part 1; the count is not stable between
    regenerations.)
  - **499 unconnected items:** the board is unrouted. KiCad gives these error severity, so
    `--exit-code-violations` fails until Step 4 is done.
  - Two exemptions are in `juicer.kicad_dru`, and they are the only ones: the courtyard checks
    between Q12 and HS1, and between Q19 and HS2 (§6.3).
    `test_drc_enforces_the_cable_side_and_exempts_only_the_mated_pairs` runs KiCad's DRC on
    changed copies: the swapped devices fail it, and so do a GND via, track and plane on the
    cable side.
  - The DRU also allows 0.15 mm pad to pad inside the four SOT-563s (D11, D12, D201, D202) only; that is
    above PCBWay's 0.09 mm.
- **PCBWay** (kicad-happy:pcbway; 5 boards, 1 assembled, the lab's standard): 0.09 mm track and space,
  0.15 mm minimum drill, 0.15 mm annular ring, copper ≥ 0.3 mm from the edge. They are in
  `juicer.kicad_dru`.
  - The smallest drill on the placed parts is 0.75 mm; the BNCs' are 1.0 and 1.7 mm, with 0.4 and 0.5 mm
    rings. The smallest annular ring is 0.225 mm (J6).
  - Pad copper to the edge, the notches included, is ≥ 0.3 mm everywhere (`board_edge`); the nearest is
    J4's and J5's front legs, 1.89 mm from the notch's edge.
  - The notches need no particular router radius: any inside radius up to 1.5 mm leaves the BNC flange's
    worst corner inside the cut (§2; review M-9). PCBWay's outline tolerance is ± 0.2 mm (CNC routing,
    `pcbway-pages/cap.txt`), which §2's margins include.
  - The six mounting holes are unplated 3.7 × 4.9 mm slots (§1). PCBWay's table allows an unplated slot
    ≥ 0.8 mm wide ("more than 1.0mm, can be slot by machine"), but also lists "Length to width ratio of slot:
    Length to width≥2", and these are 1.32. **Confirm in the quote [A]** that a 3.7 mm-wide slot is milled at
    that ratio. Put a fab note on the order: "NPTH slots 3.7 × 4.9, L/W 1.32: mill them if needed" (re-review 1).
    If PCBWay will not, draw each slot as a cut-out on Edge.Cuts, routed with the outline (± 0.2 mm, no ratio
    rule), **3.9 × 5.1 mm** so that − 0.2 still leaves 3.7 (fix round 2, N-3): an M3 then has ± 0.45 across,
    within `holes_float_to_the_seat`'s 0.9, and the washer and its keep-out are unchanged. A 7.4 mm slot
    (ratio 2) does not fit: its washer would land on J4 at H5.
- **kicad-happy:kicad `analyze_pcb.py --full`** found 376 footprints, 4 copper layers and the notched
  175 × 140 outline (it reads the polygon: 12 vertices). Its 345 findings:

| Finding | Count | Disposition |
|---|---|---|
| RT-001 (routing incomplete) | 294 | **Expected:** the board is unrouted |
| KO-001 (parts inside the keep-outs) | 27 | **False positive.** The rule areas allow pads and footprints by design; they forbid tracks, vias and pour. More than at Part 1 (9) because the cable side and the island now hold more of the loop parts' centres |
| PM-001 (courtyards overlap) | 2 | **By design:** Q12 in HS1 and Q19 in HS2 (§6.3; the DRU exemption) |
| PM-002 (parts at the edge, or past it) | 13 | **By design:** connectors at the walls, heatsinks at the feedthrough edge, H5; J12, J4 and J5 overhang through the wall |
| TV-001 (thermal vias) | 6 | **For routing** (§7.7) |
| TE-001, OR-001, DFM-001 | 3 | **Informational:** test-point cover, passive orientation, board size over 100 × 100 |

- **kicad-happy:emc `analyze_emc.py --market eu`**, run on the new placement (it was not rerun after
  Task 12): **18 findings, risk score 65.5** (17 and 59.5 on the first draft).
  - **Errors (2):**
    - GP-002 (no ground zones): expected before the planes are poured.
    - DC-001, U9 (TLP291) 9.5 mm from C22: **false positive.** The TLP291 has no supply pin; C22 is the
      GND–CHASSIS bond capacitor. The analyzer counts any capacitor near an IC.
  - **Warnings (5):**
    - DC-001, U2: C12 5.5 mm centre to centre (4.38 mm copper to its OUT pin, inside this file's 5 mm; §7.8).
    - GP-005 (two ground domains: GND and CHASSIS, by design).
    - CK-004 × 2: Y1 (§7.9), and U10, which the analyzer takes for a crystal.
    - VS-001 (no vias yet).
  - **Info (11):** IO-001 on J1, J3 (their filtering is the feedthroughs in the wall), J11 (off in a
    session) and J202 (a select header, no cable); IO-002 on J6, J7, J12, J201, J202; GP-001 (no
    return-path data on an unrouted board); EE-001, cavity resonances from **393 MHz** (175 × 140).
  - As before: the rules that need tracks, vias or zones are vacuous until Step 5's routed pass (GP-001,
    GP-003/GP-004, DC-003, CK-001…003, BE-001…003, RP-001, XT-001, ES-002, DP-001…004), and ISO-KO,
    ES-001/002 for every clamp, BE-003 and GP-005's single point are held by this file's tests.
