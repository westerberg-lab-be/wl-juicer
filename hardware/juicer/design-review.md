# wl-juicer design review

Two passes so far: the schematic-only EMC pass (plan Task 10 Step 4), then BOM lock and the
pre-layout review (plan Task 11), whose open-question table the owner signs.

## EMC pass 1: schematic only (plan Task 10 Step 4, 2026-12-08)

**Tools.** kicad-happy 2.1.0 (`skills/kicad/scripts/analyze_schematic.py`,
`skills/emc/scripts/analyze_emc.py`), at commit 47510eb plus the Task 10 changes. The
schematic is unchanged by Task 10. Run folder `analysis/2026-12-08_1026/` (its JSON is
gitignored, and `analysis/manifest.json` records the run):

    python3 <kicad>/scripts/analyze_schematic.py hardware/juicer/juicer.kicad_sch --analysis-dir analysis/
    python3 <emc>/scripts/analyze_emc.py --analysis-dir analysis/ --standard cispr-25 --text

**Why CISPR 25.** This device is not going to an EMC lab. CISPR 25 is the strictest limit line
the tool offers, and it was written for our situation: an emitter co-located with a sensitive
receiver, not measured at 3 m in a chamber. Our receiver is a Neuropixels headstage 1.5 m away,
which is more sensitive than any regulatory limit contemplates. We borrow the limit line as a
design target. We do not claim compliance.

**Input check.** The schematic analyzer saw 345 components: the netlist's 339 on-board parts,
plus the six marked `on_board no` (the packs BT1/BT2 and the feedthroughs FL1–FL4). It saw
402 nets.

### Result: 0 findings, from 3 checks

The plan expected the schematic-stage run to exercise decoupling (DC-001/2/3), I/O filtering
(IO-001/2) and ground domains (GP-005). **In kicad-happy 2.1.0 it does not.**
`emc_rules.run_all_checks()` gates all three, and every other ground, decoupling and
connector rule, on the PCB JSON. They sit under `if pcb:`.

With a schematic alone, only these three run:

| Check | Rule | Result |
|---|---|---|
| `check_switching_harmonics` | SW-001 | silent, and silent for the right reason (below) |
| `estimate_switching_emissions` | EE-00x | silent: there is no switching source |
| `check_emi_filter_effectiveness` | — | silent |

So the "0 findings, risk score 100/100" this run prints is **not** a clean bill for
decoupling, I/O filtering or ground domains. Those rules have not run yet. They run at plan
Task 12, on the layout, and this section must not be read as having passed them.

**SW-001 is live, not vacuous.** The analyzer classifies U1, U2 and U3 (TPS7A4501KTT) as
`LDO`, and SW-001 skips LDOs. Negative control: the same schematic JSON with U1's regulator
finding changed to a `buck` named TPS62130. SW-001 then fires three times (one per FCC band)
and EE-002 fires once. On the real board it fires zero times.

This control was **a one-off**, run by hand on 2026-12-08 and not scripted; the schematic JSON
it edited is regenerable output and is gitignored. To repeat it: run the kicad-happy 2.1.0
schematic analyzer on `hardware/juicer/juicer.kicad_sch`, then, in its JSON, change the
`findings` entry with `category` `regulator_voltage` and `component` `U1` from `topology`
`LDO`, `value` `TPS7A4501KTT` to `buck`, `TPS62130`. Run `analyze_emc.py` on the edited
JSON. SW-001 must fire.

This is the expected result since Step 9e (R-L55(c)): there is no switcher in the box
(spec §7.5 SW-001). The netlist test `test_no_switching_regulator_anywhere` holds the same
fact independently of this tool.

### The expected findings: accepted, with reason

These are recorded now so that, when the layout run raises them, they are not mistaken for open
items.

- **GP-005, multiple ground domains. ACCEPTED (spec §7.2, §7.5).** Not raised at this stage,
  because the rule needs the PCB. `GND` and `CHASSIS` are deliberately separate, bonded at
  exactly one point on the board through 1 MΩ ∥ 10 nF (R13, C22). A second bond is the defect;
  the finding is not.
  - Since Step 9f (R-L60), `RWD_RTN` and `WIT_RTN` are domains too. Each joins `CHASSIS` only
    through its own net tie (NT1, NT2) at its own BNC shell. This is also deliberate.
  - Since Step 9e, the two pack-negative feedthroughs (FL2, FL4, off the board, case to the
    wall) also join `GND` to `CHASSIS`, at RF only.
  - Two test files hold all of the above structurally. `tests/test_netlist.py` holds the
    `GND`–`CHASSIS` bond: the board's pair is exactly R13 and C22, at 1M and 10nF, and off the
    board the only other parts are the two feedthroughs. `tests/test_isolation_boundary.py`
    holds the `RWD_RTN`/NT1 and `WIT_RTN`/NT2 ties at the shells.
- **SW-001, switching harmonics. Must NOT fire, and does not.** This is superseded at
  Step 9e (R-L55(c)): the charger was removed and the ideal-diode controllers are linear. If it
  ever fires, it is a finding (spec §7.5).

### The schematic analyzer's own errors and warnings, triaged

These are not EMC rules. They came from the same run and are recorded so that nobody triages
them twice. None is a design defect. Each was checked against the exported netlist.

| Rule | What it says | Disposition |
|---|---|---|
| DS-001, SS-001 | no datasheets directory; 0/116 parts carry an `MPN` field | **Expected before BOM lock.** Part numbers are in `Value`; BOM lock is plan Task 11. Until then every analyzer claim here is a consistency check only |
| VM-001 ×6 | `ARM_SW_MCU`, `CFG_PULSE_MCU`, `PRESET_LOAD_MCU`, `PRESET_CLK_MCU`, `QUEUE_OVERFLOW_CLR_N_MCU`, `QUIET_SW_MCU`: "5 V / 3.3 V crossing without level shifter" | **False positive.** Each net is one MCU pin, a 100k pull-down and a **74HCT04** input (U54/U55). An HCT input's VIH of 2.0 V is the level shift: a 3.3 V output drives it with margin. The analyzer does not count an HCT gate as a shifter |
| PP-001 ×4 | U3.IN (`LDO3_IN`), U4.VIN (`PACK_A`), U5.VIN (`PACK_B`), U57.VCC2 (`STATUS_VCC2_ISO`): no DC path to a power rail | **By design.** `LDO3_IN` is the sensor rail behind Q3's switch (Task 5d). `PACK_A`/`PACK_B` are fed by the off-board packs through F2/F3. `STATUS_VCC2_ISO` is fed by the host adapter through the reverse-cable Schottky (firmware plan Task 10, F-R20). The rule looks for a `power_out` pin or a `PWR_FLAG` within two hops |
| PU-001 ×2 | U4/U5 STAT has no pull-up | **By design.** The LTC4414's open-drain STAT is unused and no-connect flagged (Step 9m, 4414fc Figure 5) |
| RS-001 ×4 | `PWR_GATE`, `PWR_SW`, `VBAT_ADC`, `VBAT_SENSE`: no declared source | **False positive.** These are signal nets whose names resemble rails: Q1's gate drive, SW1's switch node, and two VBAT divider taps |

## BOM lock and pre-layout review (plan Task 11, 2026-12-08)

**What was locked.**

- The BOM is `hardware/juicer/juicer-bom.csv` (116 lines since fix round 1; 117 since Task 12
  gave R13 its own line, BL-37). PCBWay's turnkey
  upload is `juicer-bom-pcbway.csv` (the 92 lines PCBWay assembled at the lock, 93 since; Q12, Q19, HS1 and HS2 are
  hand-fit, BL-26).
- Both are generated by `hardware/gen/gen_juicer_bom.py` from kicad-cli's BOM export, and
  `tests/test_bom.py` holds them to the sheets.
- `hardware/procurement-check.md` has the per-line MPN, lifecycle, stock and price; the cost
  against spec §13; and the DS12991 confirmation.
- ERC after every change: 0 violations (`erc.rpt`, `--severity-all`).

**Tools, run for real.**

- kicad-happy 2.1.0 `bom_manager.py analyze --recursive`: 110 value/footprint lines, 339
  components, 0 DNP, 0 lines with an `MPN` property. That last figure is expected: the MPN is
  the BOM's (spec §13).
- `analyze_schematic.py` (2026-12-08 12:07): 345 components, 402 nets, 113 unique parts. It
  raised the same ten errors and six warnings triaged above (DS-001, SS-001, VM-001 ×6,
  PP-001 ×4, RS-001 ×4, PU-001 ×2), with the same dispositions, and three info findings:
  - FS-001, "U3 feedback divider impedance too low (812R)": by design. Task 5b brought the
    bottom resistors inside TI's own 4.17k recommendation (ledger, plan amendment 56a6621).
  - PS-001, "U2: PG status unknown": the TPS7A4501KTT has no power-good pin (its five are
    ~SHDN, IN, GND, OUT, ADJ).
  - XL-DET, "Crystal U10": the analyzer's name for the 74HC4060's oscillator; Y1 is the crystal.
- The `digikey` API (read-only) for every MPN, at both the US and DE sites.
- The `pcbway` skill's turnkey format for the upload file.
- Nothing was submitted to DigiKey or PCBWay.

**Defects found by the lock, fixed in this task** (detail in procurement-check §4):

- SW1's DPDT symbol on a three-pad SPDT land put GND on the switch's COM, so one position
  shorted VCELL to GND. Now SPDT, on a pad-swapped land, with a test.
- U52, U53, U54 and U55 had no footprint. Now `juicer_footprint_lock.py` fails generation on any
  on-board part without one.
- C3's 0603 C0G 100 nF 50 V does not exist. Now 1206.
- Y1's load caps were 18 pF against CL = 18 pF. Now 27 pF.

**Fixed in fix round 1** (review 1, ruling R-L79):

- C7, C12 and C17, the TPS7A4501 output capacitors, were 10 µF 0805, under TI's 10 µF minimum
  once biased. Now 22 µF 25 V X7R 1210 (BL-35).
- D1 had no orderable code. Now Nexperia PTVS5V0S1UR,115 on SOD-123W (BL-02).
- C22 had no rating chosen for its role. Now 1 kV (BL-36).
- The pass devices could have been fitted with their tabs bare on the heatsinks. Now hand-fit
  with the insulator stack (BL-26).

### Open questions: one row per question

**Status key.**

- **Closed**: answered, with the citation.
- **Carried**: the owner decides at sign-off, or it cannot close before a board or a part
  exists.

Rows BL-03 to BL-07 are plan Task 11 Step 3's five questions, in its order.

| Row | Question | Status | Basis |
|---|---|---|---|
| BL-01 | C1, C2, C84, C87 (22 µF 25 V X7R 1210): capacitance retained at 8.4 V | **Carried** | Answered from the maker's own data in fix round 1, and the schematic's "~85 %" was wrong. The line is now Samsung CL32B226KAJNNNE (one part for every 22 µF position, BL-35). Samsung's characteristics sheet (2020-08-04; 0.12 kHz, 0.5 Vrms) reads **−44.7 % at 8.45 V**: about 12.2 µF per part, 24 µF on VBAT, not the ~37 µF the schematic assumed. Murata's curve for the former GRM32ER71E226ME15K is behind a JavaScript tool and was not read. Bulk on VBAT does not set the dose sag (Step 4: 134 mV at 100 µF–2200 µF alike); it sets the HF decoupling at C84/C87 beside each phase. The owner accepts ~12 µF per part, or asks for more there |
| BL-02 | D1, the sensor-rail TVS | **Closed** (fix round 1, R-L79) | PTVS5V0Z1USK had no Active code. D1 is now **Nexperia PTVS5V0S1UR,115** on KiCad's stock `Nexperia_CFP3_SOD-123W` land. From Nexperia's PTVSxS1UR series data sheet, Rev. 3 (10 January 2011): Table 9 (Tj = 25 °C) VRWM 5.0 V; VBR 6.40 / 6.70 / 7.00 V min/typ/max at IR = 10 mA; IRM 5 µA typ, 400 µA max at VRWM; VCL 9.2 V max at IPPM 43.5 A. Table 5: PPPM 400 W (10/1000 µs). Table 2: pin 1 cathode. Active at DigiKey, 66,242 in stock. VBR min equals the old part's 6.4 V, so the start-up claim stands for every case the generator records except the negative control's 8.5 Ω corner at C17 = 22 µF (6.55 V), which the generator now states. The ABD05's own absolute maximum is still not in the design spec; that judgment is the same as for the old part, and with the slot empty (§6.4) nothing depends on it yet |
| BL-03 | Step 3 Q1: did `wl-sync` accept J5B? | **Carried** | Yes, by their own documents: ruling 93 (line 107 of their routing rulings), on `wl-sync` branch `breakout-rev-b`, re-read 2026-12-08. That branch is local and **not merged to their `main`** (8a0cdeb is not an ancestor of `main`; the branch head is now 9904921). Rev B is not built. Spec §2.3 records the same. It gates only which connector the witness lands on (ledger, Task 0→12), not this board. **Action when rev B merges:** re-pin the seven places that cite `8a0cdeb` to the merged hash (`docs/learnings.md`, "Say whether a cited commit is pushed"): spec:574; plan:270 and plan:3896; `docs/wl-sync-interface-note.md`:7 and :184; `docs/wl-xcon-interface-note.md`:16; `wl.yaml`:91 (and `tests/test_interface_note.py`:307, which pins the note's text) |
| BL-04 | Step 3 Q2: pump head µL/rev from the vendor's datasheet | **Closed by the owner's choice** (2026-12-13, Step 9n) | Boxer 9QX **9802.740**, pump, NEMA 14 motor and encoder in one. Boxer gives 50 µL a revolution with 1.0 mm tube (D9032.003). Nothing has been measured: there is no bench test, and the first assembled board is the test (§12's Step 9n rows). §12's gravimetric rows measure the volume |
| BL-05 | Step 3 Q3: motor τ against the step period | **Closed**, by spec §5.1's criterion | τ = L/R = 3.08 mH / 5.6 Ω = **0.55 ms** against a **1 ms** step at 1000 steps/s. Part-selection §3.1's table marks 0.550 ms as **failing** both ⅓-period rules; that is not what closes the row. Spec §5.1 replaced those rules with the current actually reached: t_rise 0.485 ms and 79 % average current at 6.4 V (spec:1126–1162), 0.33–0.49 ms off 6.4–8.4 V (spec §5 table). **T_fault is unchanged**: spec:190, "§5.1's 300 ms fallback was never invoked on this board". §12's "Hold transition, measured" row confirms it on the board. *Step 9n (the 9QX stepper; its motor taken to be a SOYO SY35ST36-1004A, which is **inferred**, not stated): τ = 4.3 mH / 2.7 Ω = **1.59 ms** against a **1.48 ms** step at 675 steps/s, so τ is now longer than the step. Closed the same way, by spec §5.1's reversal criterion, which the 300 ms dose (now the design, published as 300 ms; `T_fault` 500 ms) meets at every corner of `hardware/spice/motor_start.py`* |
| BL-06 | Step 3 Q4: ABD05 fitted, or the slot empty? | **Closed** | Slot empty for the first build: J8 fitted, no sensor bought, dummy block in the line, bypass link J10 set (Jake, 2026-12-05; spec §6.4). The BOM carries J8 and the shunt, and no ABD05 |
| BL-07 | Step 3 Q5: heatsink transient thermal impedance against 11 W for 200 ms | **Closed, by bound** | The question is superseded. 11 W is the box's total during a dose, motor I²R included (spec §5: 8.6–11.3 W). Each pass device dissipates at most **3.1 W** during a dose and **2.2 W** at hold. Since Step 9e (R-L55d) each heatsink is sized for **2.9 W continuous**: Boyd 531002B02500G, 13.4 °C/W, on Sil-Pad 900S, 20.31 K/W junction to air in all. The interior is rated to **66 °C** (spec §5, §14). At hold: 2.2 W × 20.31 K/W = 44.7 K. The dose's extra 0.9 W lasts 200 ms, which the heatsink (time constant minutes) does not see; only junction-to-case and the pad do, about 6.9 K/W: ≈ 6 K. So **Tj ≈ 66 + 44.7 + 6 ≈ 117 °C**, under 125 °C. (The first text multiplied the full 3.1 W by 20.31 K/W and concluded a 62 °C interior limit, which is not the spec's figure; review M-1.) §12's "Thermal, lid closed" row measures it. **Worked again at Step 9n:** the Boxer coil is 2.7 Ω, so 4.26 W with VREF stuck at full, 2.54 W at hold, and the 531102B02500G at 10.4 °C/W, 17.3 K/W in all. Tj ≤ 125 °C holds to 51 °C inside. The interior limit is now the motor's 50 °C (R-L81) |
| BL-08 | TLP291(SE data sheet re-read for U6/U9 (R-L66) | **Closed** | part-selection §13.2, against TLP291(SE Rev.3.0, 2026-09-30: every guaranteed figure the rulings rely on is unchanged. That section's heading still reads "OPEN"; its result closes it. The BOM orders TLP291(GB,SE |
| BL-09 | Charger: boost topology (Task 5 concern 4); backfeed into VBUS_RAW (Task 5 minor) | **Closed** | There has been no charger on the board since Step 9e (R-L55(c); spec §5, §7.3): packs are charged off the box. `VBUS_RAW` does not exist in `juicer.net` |
| BL-10 | Task 5d's false-"liquid" exposure until firmware goal 7 (ledger: "record as a BOM-lock blocker") | **Carried** | It cannot arise on the first build: the sensor is not fitted and the bypass is set (BL-06). It returns the day an ABD05 is fitted. The owner accepts it, or makes goal 7 a condition of fitting |
| BL-11 | J8's crimp range against the ABD05 pigtail (Task 5c fix round 3) | **Closed for this build** | J8 stays empty (BL-06). It reopens with the sensor, together with §12's three ABD05 build rows |
| BL-12 | AMT encoder resolution: the AMT11 series sheet defaults to 2048 PPR; the spec uses 400 | **Closed** | The motor assembly's own drawing: Same Sky NEMA11-AMT112S rev 1.03 p.2, note 1, "Default resolution set to 400 PPR". §12's bench self-test turns the shaft and counts. **Step 9n:** this encoder is gone. The Boxer 9QX's is fixed at 200 PPR (D9032.003 p.7), and §6.1 is re-derived for it. Its `Z` width is not stated; spec §12 measures it |
| BL-13 | Keystone catalogue M65 p.56 and ST RM0454 are cited but not in the repo (Step 9j review minor) | **Closed** | Vendor documents are not committed; the repo is public. Each citation names its revision and page (RM0454 Rev 5 at part-selection.md:668; Keystone at gen_juicer_sensors.py:1168). TP1/TP2 are Keystone 5000/5001, Active at DigiKey |
| BL-14 | Conductive lid gasket: profile and length | **Closed on the choice; M9 verifies it on the finished box** (Step 9n Part 2, 2026-12-13; fix round 1; Step 9q) | The owner chose the Multicomp Pro HQ011EMS (2026-12-12), and it is a BOM line now (Farnell 1857172, €54.57). It comes with its own silicone and shielded lid gaskets in two 2.8 × 3 mm grooves (Gainta's table: "with the silicon & shielded gasket"). That shielded gasket is the lid seal: the Parker Chomerics 77-12-3648-02400 the lock carried is 3.81 mm wide and fits no groove of the box, so its line is removed (sdd enclosure-shortlist.md §3.1). The gasket's material and performance are not published, so the bench measures it: resistance lid to base on arrival and after ten openings (floorplan.md §1.1, M9); if it does not bond, the fallback is a conductive-elastomer solid O-strip 2.62 mm across (0.103"), which fits the 2.8 mm groove: Parker Chomerics 10-04-1720-S6305 (Ni/C silicone, DigiKey 1944-10-04-1720-S6305-DS-ND, €6.11 a foot, about 3 ft for the 0.83 m seam [A]) or, better matched to bare aluminium, 10-04-1720-1298 (Ag/Al fluorosilicone, €35.28 a foot, 570 in stock), read-only 2026-12-13. Whether the lid compresses a 2.62 mm cord in the 3 mm-deep groove is unknown until the box is in hand [A]. The board is fitted to the box: 175 × 140 mm, every wall-derived figure the drawing's, at its tolerances (floorplan.md §1.1; Step 9q, R-L107). Height: the board top is 17.61 mm above the floor and HS1/HS2's tips 55.7, of 95 |
| BL-15 | Stainless barb unions and bonding tabs (spec §7.2) | **Carried** | On the BOM as 2 × "no MPN yet". No SKU, because McMaster's catalogue cannot be read by script (part-selection §5.5). The bonding tab is the union's ring-lug strap, sized by the enclosure drawing. **Step 9n:** in mounting case A the union at the booth wall is required, not optional (spec §8.1, corrected). It has its own BOM line as a mounting item; its size waits for the passthrough |
| BL-16 | Reservoir float switch (spec §6.3; J9) | **Carried** | J9's header is on the BOM; the switch is not chosen (§13: ~€4). It must be a normally-closed or normally-open dry contact, matching the firmware's polarity |
| BL-17 | Task 5b's two-faults-deep ADJ edge case (recorded, not handled) | **Carried** | Accept it or not; the owner decides. The ledger records it as a concern, with no ruling |
| BL-18 | Schematic values SN74HC08N, SN74HC32N, SN74HC27N, SN74HC20N, SN74HC157N carry TI's DIP code on SOIC footprints | **Closed** | The BOM orders the SOIC "DR" parts, and every line lists the schematic value it covers. This is a deviation from the values, not a different part. Renaming the values would churn five sheets for no electrical change |
| BL-19 | F1's value reads "MPN BOM-locked later" | **Closed** | Bel Fuse 0ZCJ0016FF2E, one of the ledger's named candidates. Bel's 0ZCJ series sheet (Rev. 0ZCJ Sep2025), at 23 °C: IH 0.16 A, IT 0.45 A, Vmax 48 V, Rmin 1.100 Ω, R1max 5.000 Ω (inside the benches' 0.6–8.5 Ω). Its derating table: 60 % at 70 °C, so hold ≈ 0.10 A at the 66 °C interior, above the sensor's ~60 mA. The trip current, 0.45 A, is above the ABD05's 200 mA rating, so a fault between the two may not trip F1; that was true of Bourns' MF-NSMF016 too (0.37 A). `gen_juicer_power.py` now cites Bel, not Bourns (review M-10) |
| BL-20 | Harness crimp contacts (SVH-21T-P1.1, SXH-001T-P0.6, SPH-002T-P0.5S) and JST's crimp tools | **Carried** | Corrected in fix round 1 (review M-6): DigiKey sells SPH-002T-P0.5S and SVH-21T-P1.1 as strips of 100 (455-1127-100-ND, 2,100 in stock; 455-1133-100-ND, 12,600), and the BOM now names them. SXH-001T-P0.6's strip (455-1135-100-ND) had 0 in stock; only its reel (MOQ 8,000) is stocked. Buy the XH contacts elsewhere or from lab stock. The crimp tools are not on the BOM or in §13 |
| BL-21 | PCBWay assembly | **Carried** | PCBWay quotes by hand. No quote was requested (the dispatch forbids submitting). The assembly fee, and PCBWay's own part prices and attrition, are not in §13 |
| BL-22 | Stock on the order day | **Carried** | Seven assembled lines had **zero** stock at DigiKey on 2026-12-08 (procurement-check §2.1; first misread as "not reported"). By name: **U56, STM32G030C8T6** (52-week lead at DigiKey; Farnell 1,378, Newark 1,648, LCSC 44,656: sourced); **SN74HC74DR** (26 weeks; Newark 847, R-L49's source; LCSC 21,622); **BAT54,215** (30 weeks; 0 at Newark/Farnell; LCSC 58,350); **R10, TNPW06031K07BEEA** (13 weeks; no stock anywhere checked); and three generic lines (ERJ-3EKF1002V, ERJ-3EKF1003V, 1N4148W-7-F) where an equivalent is acceptable. Recommended: consign U56, the SN74HC74DRs and the BAT54,215s. Every ruling-fixed line is marked NO SUBSTITUTION in the PCBWay upload. The owner decides consignment and R10; re-check everything the day the order goes in |
| BL-23 | Cost against spec §13 | **Carried** | €382.17 is priced today (€378.78 at 79cfabc). With §13's own figures for what is still unpriced, the base build is at least about €556–651, before the pump head, the charger, the fluid parts and PCBWay's fee. §13's base is €320–420. The figures are presented, not absorbed: the signer decides (procurement-check §5) |
| BL-24 | DS12991 Rev 6: Table 12 FT for the seven pins, Table 18's FT_xx maximum, Table 21's 3.6 V ceiling | **Carried** | An agent confirmed all three against Rev 6 (procurement-check §6, with pages and the file's SHA-256). A person signs it off. The brief's pin list is stale (Task 9c, firmware Task 8); the facts hold for the pins in use now |
| BL-25 | Motor header (XH-4, J7) next to the ABD05 header (XH-5, J8): mis-mating risk | **Carried**, owner Task 12 | Low: the housings differ in width, and J8 is empty on the first build. Task 12 places J7 and J8 apart and labels both on silkscreen; it is not closed until that placement exists (review M-3). **Task 12 draft placement (2026-12-08):** J7 in the motor corner and J8 at the sensor rail, ≥ 20 mm apart courtyard to courtyard, silkscreen "MOTOR J7" and "ABD05 J8 (not motor)"; `tests/test_placement.py::check_motor_and_sensor_headers_apart` holds both. Closes when the owner accepts the placement |
| BL-26 | TO-220 mounting for the two pass devices (Q12, Q19 on HS1, HS2) | **Closed** (fix round 1, review M-8) | Q12, Q19, HS1 and HS2 are **hand-fit at build**, not fitted by PCBWay, so no one bolts the IRF510's drain tab bare to a heatsink. The stack is on the BOM, two of each: Sil-Pad 900S, Keystone 3049 #4 nylon shoulder washer, Keystone 9901 #4-40 × 3/8 in stainless pan screw, Keystone 4694 #4-40 nut. *(Step 9n: the parts are now the IRL510PBF and the 38.1 mm 531102B02500G, on the same stack; the IRL510's tab is its drain too.)* The screw length covers tab, pad, washer and nut; the heatsink's base thickness was not read, so the first build confirms the fit |
| BL-27 | SW1 shorting VCELL to GND | **Closed** | Fixed in this task (above); `test_sw1s_common_is_the_parts_common` **2026-12-12:** SW1 is now a panel toggle (E-Switch 100SP1T1B1M1REH) on J14, so the slide switch, its land and that test are gone. `tests/test_panel_leads.py::test_sw1_is_the_panel_toggle_on_j14` holds the common on PWR_SW |
| BL-28 | On-board parts with no footprint | **Closed** | Fixed in this task (above); `juicer_footprint_lock.py`, `test_bom.py` |
| BL-29 | part-selection.md:482,498, IRLZ44N C_iss "max" | **Closed** | Corrected to "typ". The table's typ/max column was re-read against all three makers' sheets, and every capacitance is typical: Vishay 91015 Rev. D; Infineon IRF520NPbF and IRLZ44NPbF Rev. 2.1 (part-selection §6) |
| BL-30 | PumpMotor_4W_Keyed and Encoder_5W_Keyed rebuilt from real drawings | **Closed** | Now JST XH-4 and PH-5 lands. Their pads are asserted equal to KiCad's stock B4B-XH-A and B5B-PH-K at generation. Sources: Same Sky NEMA11-AMT112S rev 1.03 p.5 (26 AWG leads); AMT-17C-1-036, FI-W17S at the encoder end. `tests/test_footprint.py` (courtyards) re-run. **Step 9n:** the lands are unchanged. The Boxer pump's own leads are crimped into the same plugs (part-selection §18.1) |
| BL-31 | The BNCs, J4 and J5 | **Closed** (Step 9n Part 2, 2026-12-13), on the printed figure | Was closed with Amphenol RF 112404, then reopened on the 112487, whose drawing did not dimension the shoulder that seats on the wall (three sources gave 12.0–12.6 mm). The owner chose the **Cinch/Vitelec VBM511-1502** (2026-12-13), whose drawing prints it: issue 6, 15 May 15, centre pin to the flange's rear face 7.12, flange 1.3, so the seat is **8.42 mm** in front of the centre pin (± 0.2 each). The land is built from the same drawing (one 1.0 mm hole, four 1.7 mm on 6.35 × 6.35; pad 1 the centre contact, pad 2 the four shell legs on CHASSIS), and `tests/test_footprint.py` holds it. The flange reaches 1.7 mm below the board's top, so the board is notched under each flange (floorplan.md §2; `board_stops_behind_the_bnc_flanges`). The nut and lock washer are items 5 and 4 of the part's own parts list, so they ship with it. J12's "pcb thickness max: 1.6mm": the 1.61 mm board is kept and J12 is held by its nut or a jig while soldering (R-L83). No sample was bought. DigiKey 2111-VBM511-1502-ND, Active, 496 in stock, €14.57 at 1 (2026-12-13); element14 does not list it |
| BL-32 | Y1's load capacitors | **Closed** | 27 pF C0G: ABL-4.096MHZ-B2's CL = 18 pF = 27/2 + ~4.5 pF stray. The board measures the frequency at bring-up. **Step 9n:** Y1 is now ABL-11.0592MHZ-B2, also CL = 18 pF, so the 27 pF parts stay; R24 and R25 changed (spec §4.2) |
| BL-33 | C3, 100 nF C0G 50 V | **Closed** | 1206, GRM31C5C1H104JA01L (no 0603 part exists at DigiKey) |
| BL-34 | TH-001: bulk MLCC on VBAT rated ≥ 25 V | **Closed** | Every capacitor on VBAT, VCELL, PACK_A/B, LDO3_IN and their sense taps, read off `juicer.net`, is 25 V or more: CL32B226KAJ 25 V, GRM21BR61E 25 V, GCM188R71H 50 V, GRM31C5C1H 50 V |
| BL-35 | TPS7A4501 output capacitance, C7 (+5V), C12 (+3V3), C17 (+5V_ABD_PRE), against TI's ≥ 10 µF ceramic minimum (review I-2) | **Closed** (fix round 1, R-L79) | SLVS720F pin table: "A minimum output capacitor (ceramic) of 10 μF is required to prevent oscillations" (§9.1.1, §11.1 item 3). Each was 10 µF 0805: a ±10 % part starts at 9 µF, and Samsung's sheet for C17's CL21B106KOQNNN reads −51.3 % at 5.3 V (about 4.9 µF). All three are now **22 µF 25 V X7R 1210, Samsung CL32B226KAJNNNE**. From its own sheet (DC bias at 0.12 kHz, 0.5 Vrms; TCC −15 % at 125 °C; about −10 % more at small AC amplitude), worst case = 22 µF × (1 − DC bias) × 0.9 tolerance × 0.85 temperature × 0.9 AC: **+3V3 at 3.3 V (−7.6 %): 14.0 µF. +5V at 5.0 V (−20.7 %): 12.0 µF. +5V_ABD_PRE at up to 5.7 V (about −26 %, between the sheet's 5.3 V and 8.45 V readings): 11.2 µF.** Each ≥ 10 µF before the rails' 100 nF and 1 µF bypasses, which §9.1.1 lets count. With F1 tripped U3 is in dropout at ~8.4 V, not regulating. The ABD rail benches (`abd_rail_loop.cir`, `abd_rail_startup.cir`) now carry C17 = 22 µF and pass, 176 checks; a manual run at 12.9 µF also passes (PM ≥ +71.0°). The generic model is stable at 10 µF too, so it cannot show TI's minimum: the data sheet governs. U1 and U2 have no bench |
| BL-36 | C22, the GND–CHASSIS bond capacitor: rating for its role (review M-9) | **Closed** (fix round 1) | 10 nF X7R **1 kV**, 1206, KEMET C1206C103KDRACTU. IEC 61000-4-2 is 150 pF at 8 kV contact or 15 kV air: 1.2 µC or 2.25 µC. C22 is the only fast path from CHASSIS to GND, so in the limit it takes all of it: about 120 V or 225 V, decaying through R13 (τ = 10 ms). 1 kV keeps ≥ 4× over the air case |
| BL-37 | R13 (1 MΩ 0603, in parallel with C22) during the same ESD event | **Closed** (main-plan Task 12, by the owner's sign-off ruling) | It sees C22's ~225 V for milliseconds. R13 is now **Bourns CHV1206-FX-1004ELF**, 1 MΩ 1 % 1206 thick-film high-voltage: Bourns CHV series data sheet REV. 03/21, p.1, "Electrical Characteristics": CHV1206 maximum working voltage **800 V**, maximum overload 1600 V, 0.25 W at 70 °C. At 1 MΩ the power rating governs first, √(0.25 W × 1 MΩ) = **500 V**, still ≥ 250 V and > 2× the 225 V event. DigiKey (read-only, 2026-12-08): Active, 173,689 in stock, CHV1206-FX-1004ELFCT-ND, US$0.20 at 1. Footprint `R_1206_3216Metric` in `gen_juicer_power.py`; BOM line 52 and PCBWay upload line 48, NO SUBSTITUTION. R86 keeps ERJ-3EKF1004V (line 64) |
| BL-38 | SW1's contact sequence (review M-14) | **Closed** (fix round 1) | Its throws go to GND and VCELL, so a make-before-break part would short the pack on every flip. Würth 450301014042 data sheet rev 001.003 (2025-10-28) marks it **"non-shorting"** (p.1) with switching function "On-On" (p.2): break before make. Recorded in `gen_juicer_power.py` at SW1 **2026-12-12:** E-Switch does not state the new SW1's contact sequence. Its 100 series closure table, shared by SP1 to SP5, reads 2–3, OPEN, 2–1, and SP1's middle position is "NONE", so break before make is an inference. Nothing rests on it: the 10 kΩ in the VCELL throw (R119) limits a bridged contact to 0.85 mA |
| BL-39 | `CHASSIS` has no conductor to the enclosure (Step 9o Part A) | **Closed** (Step 9o Part B, 2026-12-16) | **The conductor is a clamped plated hole.** `H5` is now a plated 3.7 × 4.9 slot on `CHASSIS` (`MountingHole_3.7x4.9mm_SlotY_PlatedBond`), bare pad 7.1 × 8.3 mm on F.Cu and B.Cu: the washer and M3 pan head clamp it from above, the Keystone 24431 (aluminium, Iridite) from below, then the M3 countersunk screw, the plate (bare or Class 3 chromate) and its M3.5 thread-forming screws to the posts and the box. `R13`/`C22` moved beside it (their `CHASSIS` pads 2.0 and 4.0 mm from its pad). **Single point:** `CHASSIS` reaches `R13`, `C22` and `H5` only; `H1`–`H4`, `H6` stay unplated, no net; a rule area bars vias and pour round `H5` on every layer, and a DRU rule bars other nets' tracks there. **Against the insulated mount:** the bond joins `CHASSIS` to the box, the Keystone 25534 nylon standoffs keep the box off the booth; neither reaches `GND` but through 1 MΩ ∥ 10 nF. `check_chassis_bond` (three negative controls); spec §12's bond and single-point rows measure it. Spec §7.2, §8.1; floorplan §1.2 |
| BL-40 | Ambient light into an open reward port (Step 9o Part A) | **Open**, on spec §12's test (the guard settled by the controller, R-L95: the cap and unplug-first) | **Fix round 1 (review I-1):** the receiver is guaranteed dark only below **0.1 µW (−40 dBm)**; from there to 4 µW (−24 dBm) its output is unspecified and may chatter. Part A's "4 µW" understated the hazard 40×. The reward port wears a metal cap on a lanyard (L-com DSTCP-RSTADPTN); no maker publishes an 820 nm opacity, so metal is chosen for its material. Broadcom's shipped plug is not a cap. The reward fiber is unplugged at the box first. A lit-width filter (`R218`/`C214`) rejects flashes under 55 µs, not slow light. Spec §4.1, §12's "Ambient light" row; whether to add a further guard is the owner's |
| BL-41 | The HFBR-2412TZ's power-up behaviour (Step 9o Part A) | **Carried**, needs a board | AV02-0176EN publishes no start-up time or output state. A glitch longer than 55 µs after POR (about 27–58 ms, calculated) was queued and delivered at ARM; since Step 9t it is discarded, unless it comes while armed; a shorter one is filtered (fix round 1). Spec §12's "Receiver power-up" row, with its positive control at ≥ 200 ms and POR measured |
| BL-42 | The peers' pull-ups and transmitter currents (Step 9o Part A) | **Open**, peers | wl-sync's planned 15 kΩ and wl-touchtrain's 10 kΩ may both read a dark fiber as LOW at the guaranteed leakage. `docs/fiber-interface-draft.md` §2 and §12 |
| BL-43 | The three ST ports' seat on the wall at every tolerance corner (Step 9o Part B) | **Closed** (Step 9p): the owner chose "PCBWay, with our fixture" (2026-12-19); the fixture SF1 is drawn (`fixture.dxf`, `fixture.step`) and the PCBWay note is final | Three ports soldered rigidly to one board: a middle port can stand **1.23 mm** off the wall soldered by hand (body ± 0.25 [A], land ± 0.075, pin float ± 0.19, wall face ± 0.1), **0.30** against a seating bar; the slots take only the common offset (± 0.965 / ± 0.45). It seats at every corner only with the bar, M7 measured and M4 ≤ 2.50 mm (a ≤ 0.30 shim under the face). Remedies: the bar (PCBWay or the lab), or its better form, a fixture that copies the wall and references the slots (± 0.45 with M7 unmeasured; fix round 1, m-5b); a spot-face (against R-L96); carrier boards; or who solders. Until he chooses, the BOM marks seating pending and PCBWay is told nothing about it; the choice then goes on the PCBWay upload's port lines and in the order's assembly remarks (fix round 1, m-1). `test_the_ports_seat_at_the_tolerance_corners`; floorplan §2.2; spec §12's seating row  **Step 9p:** SF1 copies the wall and references the slots through the H3 and H5 standoffs; its stack is ± 0.253 placed, **± 0.453 in the box with M7 measured** (inside ± 0.6) and ± 0.653 without, so M7 is required (m-5b's ± 0.45 "unmeasured" took the fixture's own reference as exact). Residual: whether each port reaches the plate inside its pins' ± 0.19 float at every corner is not shown; the 0.05 feeler check before soldering is the gate, and PCBWay stops if it fails. `tests/test_fixture.py`; floorplan §2.2; `pcbway-assembly-remarks.txt`. **Step 9q (R-L107):** M7 is no longer required: the slots' washer float is ± 0.9, so ± 0.653 at the box drawing's ± 0.3 is inside; a port standing back on a wall over 2.50 is fitted by facing the inner wall (floorplan §2.5 step 3) |
| BL-44 | Whether the ports' bayonet lugs pass the keyed cut-out (Step 9o Part B, fix round 1, review I-1) | **Closed** (Step 9p): the owner's "Keep Broadcom's 8.0" (2026-12-19); ruling R-L102 drops M12 and its loose port (−€29.32) | AV02-3593EN's end view draws the nose's two lugs **8.4** across, at 3 and 9 o'clock, **in line with** the thread's 7.6 flats; the top view puts them 4.9 MAX from the tip, so they pass through the wall on the way in. The cut-out (Fig. 2) is Ø9.80 with flats **8.0** apart: read literally, each lug meets a flat by 0.2 mm. The drawing is not to scale and prints no lug tolerance or height, so it does not show whether the part does. **Two options, the owner's (the controller's question, re-review 1):** **(a)** M12 with Broadcom's 8.0 (R-L96, unchanged): a scrap hole and the BOM's loose HFBR-1414TZ (€29.32), calipers on the lugs first; a stop goes to him. **(b)** Flats **8.8** apart in the same Ø9.80. The window: above 8.4 for the lugs as drawn, plus each port's lateral error against its hole (unbudgeted; the thread has 0.2 a side at 8.0, and 8.8 gives the lugs the same); below 9.346, the thread's least major diameter [C, ASME B1.1 2A limits], above which the corners pass and nothing keys the port; and ≤ 9.80. At 8.8 the port turns **14.8–15.9°** before a corner of its 7.6 flats bears (8.0: 4.2–4.5°; 8.6: 11.7–12.5°, with only 0.1 a side for the lugs). The nut's bearing is unchanged: the hole never passes its Ø9.80 circle, so the C&K nut (12.37 across flats [P]) keeps 1.285 mm a side at its flats, and the port's face keeps its bearing inside. **Recommended, not decided:** (a), with a second hole at 8.8 in the same scrap, so that one M12 settles both: 8.0 passes, keep Broadcom's; 8.0 stops and 8.8 passes, (b) is his to adopt. **Noted for him:** at either width the soldered port cannot turn the few degrees it takes a corner to bear, so the flats are a backstop; the nut's clamp of the face on the wall carries a plug's twist. `test_the_bayonet_lugs_pass_through_the_cut_out_and_the_drawing_does_not_show_they_clear`, `test_a_wider_keyed_flat_clears_the_lugs_as_drawn_and_still_keys_the_port`; floorplan §1.1 (M12), §2.4; spec §12's M12 row  **Step 9p (R-L102):** the cut-outs are cut at 8.0; the fallback, if a port's lugs stop at the first fit, is to file that cut-out's flats to 8.8 (14.8–15.9° of play, the nut's bearing unchanged, no new part; floorplan §2.4, §2.5) |
| BL-45 | **Proposed: a hardware stall hold** (Step 9o Part A fix round 5, C-1; ruling R-L99) | **Closed** (Step 9p; the owner's "Design the hold", 2026-12-19; built, and its three behaviours **confirmed** by the owner the same day: "Confirm", "Owner's answers since the sign-off (2026-12-19, second set)") | ~~**A dose fault does not hold the queue today.** `ARM = RUN_PERMIT · PARK_N · ARM_SW` has no stall term, so after a stall `armed=1` stays, `ovf` never rises, and every queued and new request still starts, one per about 347 ms, stepped into the jam or delivered unwitnessed, with the witness dark, until `PRIME`. The proposal: `STALL_N` joins the ARM gate (`ARM_GATE_X = RUN_PERMIT · PARK_N · STALL_N`), so a latched stall holds the queue until `PRIME`, the existing `ARM_GATE_TAP` reports `armed=0` with no new MCU pin, and the witness reads disarmed. The design must analyse the stall latched at power-on (the first `PRIME` clears it), ARM falling mid-dose, and the announcements. Recommended to the owner; not on this board, and nothing here is decided.~~ *(Until Step 9p; superseded.)* `docs/fiber-interface-draft.md` §6 ("For the chair rig") and §12; spec §2.2. **Step 9p:** built as `ARM_GATE_X = ARM_PERMIT_PARK · STALL_N` and, because the gate alone was found unsafe (the recovery `PRIME` re-latches the stall or resumes the dose unwitnessed), a second gate on the dose latch's reset, which ends the dose: `DOSE_END_N = DOSE_DONE_CLK · ARM` since Step 9t (`· ARM_GATE_X` from Step 9p fix round 1; ruling R-L103; `· STALL_N` at 3a3347d), so any closure of the gate (a stall, `PRIME`, `PURGE`, the park) abandons the dose in flight. `tests/test_stall_hold.py`; spec §4.2, §6.1, §9, §12 |

**15 rows are carried to sign-off:** BL-01, -03, -04, -10, -14, -15, -16, -17, -20, -21, -22, -23, -24, -25 and -37.
Twenty-three are closed. BL-25 is carried with Task 12 as its owner.

**Since sign-off (main-plan Task 12, 2026-12-08):** BL-37 is closed (R13 is CHV1206-FX-1004ELF,
800 V working); 24 rows are closed. BL-25 has a draft placement and awaits the owner's acceptance
of it.

**Since sign-off (Task 12 fix round 1, 2026-12-12):** BL-31 is open again, on the BNC's shoulder and J12's board thickness; 23
rows are closed.

**Since sign-off (Step 9n Part 2, 2026-12-13):** BL-14 and BL-31 are closed: the box is chosen and on the BOM, its own
gasket is the lid seal, and the BNC is one whose seat is printed. 26 rows are closed, 12 carried.

**Since Step 9o Part A (2026-12-14).**

- **Moot, and closed as superseded:**
  - BL-08: the TLP291 is gone.
  - BL-31: the BNCs are gone. The ST ports' seat and cut-outs are Part B's.
- **BL-03 changes form.** J5B's BNC no longer receives the witness: a fiber receiver on wl-sync
  does. The rest of the row stands.
- **BL-23:** the cost is above, €696.61 priced; **€754.16 after fix round 1** (below).
- **BL-36 and BL-37** (C22 and R13) stay closed on their parts. Their ESD source was the BNC shells,
  and those are gone. Whether the parts stay is BL-39's question.
- **New:** BL-39 to BL-42.

**Step 9o Part A, fix round 1 (2026-12-14; review 1, ruling R-L94).**

- **BL-39** is now "a bond is required"; Part B fits it.
- **BL-40** restated against the 0.1 µW threshold; the cap is chosen (metal).
- **BL-41**'s row gains its positive control and the POR measurement.
- **Added:** the lit-width filter `R218` 10 kΩ 1 % / `C214` 10 nF C0G (+€0.27); the caps,
  L-com DSTCP-RSTADPTN on the reward port (+€51.84) and 2 × Essentra EFA02-43-002 (+€5.44).
- **Locked:** `Q201`/`Q202`, Alpha & Omega AO3400A, NO SUBSTITUTION (review I-6); `C214`, C0G, NO
  SUBSTITUTION.
- **The nut kit stays:** no single 3/8-32 UNEF-2B nut ≤ 1.65 mm thick was found (C&K 472706201 is
  2.29 mm). Farnell's €104.66 is now the BOM's source. A spot-face option is the owner's.
- **Priced: €696.61 → €754.16 (+€57.55)** on the DigiKey basis; €732.20 with the kit from Farnell.

**Step 9o Part A, fix round 2 (2026-12-14; re-review 1, ruling R-L95).**

- **Settled by the controller, not the owner (R-L95, on review 1's triage):**
  - keep the ≥ 5 ms command gap;
  - 50/125 µm fiber (wl-xcon to agree);
  - "ready" is the witness level (A), with the status line's `armed` / `why` as the reason channel
    (B);
  - three fibers;
  - ambient light: the metal cap and unplugging the reward fiber at the box first, no further
    guard (BL-40's question closed; the row stays open on its §12 test);
  - the receiver's start-up: accepted on spec §12's bench row (BL-41 stays carried);
  - the runtime (6–9 % less) and the heat (~0.8 W): accepted;
  - the insulated mount's part: chosen in Part B;
  - the earth check: spec §7.2's form, with the DMM read over range on its highest range (m-2);
  - `CHASSIS` bonded to the enclosure: required (BL-39);
  - **no** bond from the enclosure to the booth shield: it would undo the insulated mount.
- **The nut is decided by M4's wall measurement.** ≤ about 2.4 mm at the ports: three C&K
  472706201, no washer, no spot-face. Thicker: the owner chooses the kit or a spot-face (spec §13,
  part-selection §19.1, floorplan Part B item 1). *(Superseded by R-L96: the C&K nut fits any wall
  ≤ 2.81 mm; no spot-face. Nobody measures M4 since Step 9q: the drawing's 2.80 passes.)*
- **The "ready" rule (re-review 1, I-7):** ready = lit > 60 ms; queue empty = lit > 200 ms *(350 ms
  since fix round 5, I-9, ruling R-L99: below, "Changes since sign-off, Step 9o Part A fix round 5")*; "ready"
  never zeroes a reader's count (`docs/fiber-interface-draft.md` §6, §9; spec §2.2, §12).
- **Left to the owner:** the cost (€754.16 priced) and the welfare review's signature. *(The cost
  was accepted on 2026-12-16, at €732.20 on the Farnell kit basis: "Owner's answers since the
  sign-off, 2026-12-16".)*
- **Fix round 3 (2026-12-16; re-review 2, I-8):** the resync timer starts at the later of the last
  dark and the last request sent; 200 ms still holds counted that way. *(It does not at a re-arm with doses
  held, lit up to 319.7 ms: the resync is 350 ms since fix round 5, I-9.)*
- **Ruling R-L96 (the controller, 2026-12-16), the nut** (from `step-9o-nut-research.md`): Broadcom
  AV02-3593EN allows wall + nut + washer ≤ 5.1 mm. Three C&K 472706201 (DigiKey CKN1828-ND, €0.75),
  no washer, ≤ 0.8 N·m, torque stripe, no thread retainer; the HFBR-4411Z kit only for
  a wall above 2.81 mm (the drawing's thickest: 2.80, Step 9q); the spot-face option dropped. Part B: Broadcom's keyed cut-out (Ø 9.80 mm,
  flats 8.0 mm), every housing seated on the wall. **Priced €629.79**: the accepted €732.20 less the
  kit (€104.66) plus the nuts (€2.25), a reduction of €102.41 on the figure the owner accepted.
- Nothing priced changes.

**Step 9o Part B (2026-12-16; with its fix round 1, review 1).**

- **BL-39 closed:** `H5` is plated on `CHASSIS` and its screw is the bond (floorplan §1.2).
- **BL-43 opened**, the owner's: the ports' seat at every tolerance corner is not shown without a seating
  bar or fixture (floorplan §2.2). The BOM marks seating pending his choice and sends PCBWay nothing about it.
- **BL-44 opened** (fix round 1, I-1), carried to M12: whether the nose's bayonet lugs pass the keyed cut-out.
- **Priced €669.79** (+€40.00: the insulated mount and its screws, and M12's loose port; the table under "Step 9o
  Part B").
- **BL-45 opened** (Part A fix round 5, ruling R-L99): the proposed hardware stall hold, for the owner's
  welfare review.
- **27 rows are closed; 14 are carried** (BL-41 and BL-44 among them); **BL-40, BL-42, BL-43 and BL-45 are
  open.**

**Step 9p (2026-12-19; the owner's answers of that day).**

- **BL-45 closed:** the stall hold is built (`U208`), with three behaviours for the owner to confirm ("Changes
  since sign-off, Step 9p").
- **BL-44 closed:** "Keep Broadcom's 8.0"; M12 dropped (ruling R-L102), with the file-to-8.8 fallback.
- **BL-43 closed:** "PCBWay, with our fixture"; the fixture SF1 drawn, the PCBWay note final.
- **Priced €641.50** (−€29.32 for M12's port, +€1.03 for the hold; the fixture unpriced).
- **29 rows are closed; 13 are carried** (BL-41 among them); **BL-40 and BL-42 are open; BL-45 is built and
  open for the owner's confirmation of three behaviours** (review 1, M-2). *Later the same day the owner
  confirmed them ("Confirm"): **BL-45 is closed, so 30 rows are closed, 13 carried, and BL-40 and BL-42
  open** (below, "second set").*

### Changes since sign-off (2026-12-12)

The sign-off below stands as it was given and is not edited. These lines differ from the BOM it
covered. The owner accepted them on 2026-12-13 (below). Two owner decisions of 2026-12-12 caused all of them but R13: right-angle bulkhead BNCs, and
PRIME, PURGE and power on the panel. Costs are DigiKey's, € excluding VAT: the new price on
2026-12-12 less the lock's price on 2026-12-08, for one board.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed** | J4, J5 | Amphenol RF 112404 × 2 (6.92) | Amphenol RF **112487** × 2 (19.08), NO SUBSTITUTION | +12.16 |
| **Changed, moved off the board** | SW1 | Würth 450301014042 slide switch, fitted by PCBWay (1.91) | E-Switch **100SP1T1B1M1REH** panel toggle, wired at build (4.18) | +2.27 |
| **Added**, off-board | SW8, SW9 | — | APEM **ISR3SAD200** × 2, PRIME and PURGE | +20.56 |
| **Added** | J13 | — | Molex **0430450413**, PRIME/PURGE leads | +1.58 |
| **Added** | J14 | — | Molex **0436500316**, power leads | +1.35 |
| **Added**, harness | — | — | Molex **0430250400**, **0436450300**, and **0430300008** × 7 | +2.67 |
| **Quantity** | D12 | TPD2E1B06DRLR × 1 | × 2 | +0.85 |
| **Quantity** | C104, C105 | GCM1885C1H102JA16D × 3 | × 5 | +0.37 |
| **Quantity** | R117, R118 | ERJ-3EKF4700V × 3 | × 5 | +0.18 |
| **Quantity** | R119 | ERJ-3EKF1002V × 42 | × 43 | +0.06 |
| **Quantity** | R120 | ERJ-3EKF1003V × 22 | × 23 | +0.06 |
| **Total, this round** | | 382.26 | **424.37** | **+42.11** (US$45.32) |
| **Changed earlier**, Task 12 | R13 | ERJ-3EKF1004V, 0603 | Bourns CHV1206-FX-1004ELF, 1206: the sign-off's own ruling (BL-37) | +0.09 |

- **Nothing was removed** except the two parts in the "Was" column of J4/J5 and SW1.
- **No existing reference designator moved.** The new parts take the next free numbers: J13, J14,
  D12, R117–R120, C104, C105, SW8, SW9.
- **Counts.** 123 lines (117), 94 assembled lines (93), 341 parts fitted by PCBWay (333).
- **The base build** is now at least about **€598–693**, where BL-23's accepted figure was €556–651.
- **The NO SUBSTITUTION lines** are 20 (19): 112487 is added.

### Changes since sign-off, Step 9n Part 1 (2026-12-13): **accepted by the owner on 2026-12-13** (€440.95 plus the extra SN74HC74DR; "Owner's answers since the sign-off")

The owner chose the pump and the 300 ms dose (2026-12-13). These lines follow from that. He accepted the cost on
2026-12-13. Prices are DigiKey DE, € excluding VAT, 2026-12-13, against the lock's price for
what they replace; the pump and tube are Boxer's own list price, excluding VAT and shipping.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed**, off the board | pump | Same Sky NEMA11-13-01D-AMT112S motor (125.66), **with no pump head chosen or priced** | Boxer **9802.740**: head, motor and encoder (180.99) | +55.33 |
| **Removed**, harness | — | Same Sky AMT-17C-1-036 encoder cable (40.49) | the pump comes with its own leads | −40.49 |
| **Added** | tube | not a BOM line | Boxer **81010.601**, Innovaprene, 1 m | +4.94 |
| **Changed** | Q12, Q19 | IRF510PBF × 2 (5.04) | **IRL510PBF** × 2 (4.88) | −0.16 |
| **Changed** | HS1, HS2 | 531002B02500G × 2 (11.78) | **531102B02500G** × 2 (3.60) | −8.18 |
| **Changed** | U53 | LM2904DR2G (0.20) | **MCP6002T-I/SN** (0.39), NO SUBSTITUTION | +0.19 |
| **Changed** | C86, C89 | 470 pF × 2 (0.34) | **C0603C152J5GACTU**, 1.5 nF C0G × 2 (1.04), NO SUBSTITUTION | +0.70 |
| **Changed** | Y1 | ABL-4.096MHZ-B2 (0.28) | **ABL-11.0592MHZ-B2** (0.31), NO SUBSTITUTION | +0.03 |
| **Added** | U201 | — | **SN74HC11DR**, the index gate, NO SUBSTITUTION | +0.44 |
| **Added** | R201, R205, R204, R208, C201 | — | 0 Ω × 2, 100 kΩ × 2, 100 nF (by MPN already on the BOM) | +0.32 |
| **Added, not fitted** | R202, R203, R206, R207 | — | 0 Ω lands for the gate's links | 0 |
| **Value only** | R25 | 10 MΩ | 1 MΩ, a part already on the BOM (the crystal's bias resistor, spec §4.2) | 0 |
| **Added, no part number yet** | booth-wall union | a note | a BOM line, a mounting item (case A) | open |
| *Subtotal, Part 1 as first reported* | | 424.37 | 437.49 | +13.12 |
| **Fix round 1, removed** | R201, R205 (and the not-fitted R202, R203, R206, R207) | 0 Ω × 2 (0.18) | the index gate's selects are headers now (review I-1) | −0.18 |
| **Fix round 1, added** | J201, J202 | — | Würth **61300311121**, 1×3 header × 2 (0.24) | +0.24 |
| **Fix round 1, changed**, hand-fit | shunt | **60900213421** × 1, J10 (0.28) | × 3: J10, J201, J202 (0.84) | +0.56 |
| **Fix round 1, added** | U202 | — | TI **CD74HC14M96**, the encoder input Schmitt (0.48), NO SUBSTITUTION (review I-2, ruling R-L85) | +0.48 |
| **Fix round 1, added** | D201, D202 | — | **TPD2E1B06DRLR** × 2, the encoder's ESD at J6, by MPN already on the BOM (2 → 4: 1.64 → 3.28) | +1.64 |
| **Fix round 1, value only** | R71, R82 | 100 Ω × 2 | 470 Ω × 2, the MCP6002's gate isolating resistor (review minor 3), a part already on the BOM | 0.00 |
| **Fix round 1, added** | R209–R211, C203–C205, C202 | — | 1 kΩ × 3, 27 pF C0G × 3, 100 nF, by MPN already on the BOM (marginal, at the lines' new quantities) | +0.45 |
| *Subtotal, Part 1 with fix round 1* | | 424.37 | 440.68 | +16.31 |
| **Part 1b (GL), added** | C206, C207, R212 | — | 100 nF (GCM188R71H104KA57D, 0.072), 1 nF C0G (GCM1885C1H102JA16D, 0.17), 10 kΩ (ERJ-3EKF1002V, 0.026), by MPN already on the BOM (5 → 6 and 43 → 44) | +0.27 |
| **Part 1b (GL), added**, Newark | U203 | — | **SN74HC74DR**, PCBWay turnkey under NO SUBSTITUTION like the other nine (BL-22; the owner's answer of 2026-12-13 keeps it there); priced in US$ outside this € total, as they are: US$0.42 at 10 (Newark 33AH4877, 2026-12-13), the ten US$4.22 against the nine's US$3.63 at the lock | (US$ +0.59) |
| **Total** | | 424.37 | **440.95** | **+16.58** |

- **The accepted board would not have worked.** The pass device and its op-amp could not deliver the set
  current from a 5 V supply: the simulation is 1.57 V short at 0.68 A, with the old motor or the new (spec
  §5). It was found here, before anything was made. Q12, Q19 and U53 change because of it.
- **What the total now includes that it did not:** the pump head. The base build is about **€614–709** (€611–706 before fix round 1, €598–693 before Step 9n).
- **Reference designators.** None moved. The new parts are numbered from 201.
- **Part 1b (2026-12-13), why.** The owner ruled "fix it now": GL, the design held in reserve until then that refuses the
  sub-count residual, is placed after its design pass (spec §6.1; `step-9n-part1b-report.md`). One package (`U203`) and three
  passives; its gates are spare units of `U7` and `U201`. Counts: 127 lines and 97 assembled lines (unchanged),
  361 parts fitted by PCBWay (357), packages 46 → 47. It also needs C1 amended a second time (spec §6.1), which
  the owner allowed on 2026-12-13.
- **Counts.** 127 lines (123), 97 assembled lines (94), 357 parts fitted by PCBWay (341), no DNP line. 25 NO SUBSTITUTION lines (20).
  Fix round 1's own change: 96 → 97 assembled lines, 347 → 357 parts, 24 → 25 NO SUBSTITUTION lines (+3.19).
- **Fix round 1 (2026-12-13), why.** The index gate's six 0 Ω lands let a second link short an encoder output to
  +5 V (review I-1); each select is now a 1×3 header with one shunt, parked on pin 1 for the bypass, with a 100 kΩ
  pull-up. The encoder's three leads had no clamp, filter or Schmitt (review I-2, ruling R-L85); each now has a
  TPD2E1B06 at J6, 1 kΩ, 27 pF and two gates of a CD74HC14M96. TI's SN74HC14DR, the first choice, has no stock
  (DigiKey 0, 26 weeks; Farnell 0; 2026-12-13); the CD74HC14M96 has 21,083 at DigiKey and its sheet, SCHS129G, gives
  the thresholds and delays the timed model uses.
- **To have in hand for the first board:** 698 Ω (ERJ-3EKF6980V) for the 1.0 A fallback, €0.09. It is not a BOM line.

### Changes since sign-off, Step 9n Part 2 (2026-12-13): **accepted by the owner on 2026-12-13** (€501.07 plus the extra SN74HC74DR)

The owner chose the BNC (2026-12-13) and the box (2026-12-12). These lines follow. Prices are € excluding
VAT on 2026-12-13, against the lines they replace at the prices the accepted tables carry.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed** | J4, J5 | Amphenol RF 112487 × 2 (19.08; DigiKey ACX1969-ND, US$10.38 each) | Cinch/Vitelec **VBM511-1502** × 2 (29.14; DigiKey 2111-VBM511-1502-ND, €14.57 / US$15.86 each), NO SUBSTITUTION. Nut and lock washer included | **+10.06** |
| **Added**, mechanical | enclosure | §13's estimate, €35–55, not a BOM line | Multicomp Pro **HQ011EMS** (Farnell 1857172, €54.57, 36 in stock), with its own gaskets | **+54.57** |
| **Removed**, mechanical | lid gasket | Parker Chomerics 77-12-3648-02400 (4.51) | the box's own shielded gasket (BL-14) | **−4.51** |
| **Total** (each plus the extra SN74HC74DR) | | 440.95 | **501.07** | **+60.12** |

- **What the board itself costs more: €10.06**, the BNCs. The enclosure was always going to be bought; it moves from
  §13's estimate into the priced total. Against the base build: about **€614–709 → €639–714** (the enclosure's
  €35–55 estimate replaced by €54.57; the BNCs +10.06; the gasket −4.51). The lid's six M4 screws come with the box;
  the knurled ones the enclosure shortlist suggests are not on the BOM.
- **Counts.** 127 lines, 97 assembled lines, 361 parts fitted by PCBWay, 25 NO SUBSTITUTION lines: unchanged (the
  BNC line keeps its place and its NO SUBSTITUTION; the box replaces the gasket's line).
- **Reference designators.** None moved and none added.

### Changes since sign-off, Step 9n Part 2 fix round 2 (2026-12-13): the mounting, **accepted by the owner on 2026-12-13** (€545.55 plus the extra SN74HC74DR; the plate and bracket unpriced until quoted)

The owner chose mounting A (2026-12-13). Its parts are BOM lines now (floorplan.md §1.2; drawn by
`gen_juicer_plate.py` as `plate.dxf` and `plate.step`). Prices are € excluding VAT, read-only on 2026-12-13, for what
one build buys: a pack where the part is sold by the pack (each pack covers all five boards).

| Change | Reference | Is | € |
|---|---|---|---|
| **Added**, mechanical | chassis plate | aluminium 2 mm, bare or chromate Class 3, **cut to drawing, unpriced [A]** | — |
| **Added**, mechanical | pump bracket | the same, **cut and bent to drawing, unpriced [A]** | — |
| **Added**, mechanical | standoffs × 6 | Keystone 24431, M3 × 6 mm F-F, Iridite (DigiKey 36-24431-ND, €0.56 each) | **+3.36** |
| **Added**, mechanical | M3 × 6 countersunk × 6 | TR Fastenings M36 KRA2MCS100- (Farnell 1420421), pack of 100 | **+7.54** |
| **Added**, mechanical | M3 × 6 pan head × 6 | TR Fastenings M36 PRA2MCS100- (Farnell 1420032), pack of 100 | **+8.44** |
| **Added**, mechanical | M3 washers × 6 | Duratool M3 stainless form A (Farnell 1377551), pack of 100 | **+2.17** |
| **Added**, mechanical | ST3.5 × 9.5 × 7 | Würth 70995ST33 (Farnell 3757967), €0.0768 each | **+0.54** |
| **Added**, mechanical | M3 × 8 countersunk × 2 | TR Fastenings TR00008225-000 (Farnell 4156269), pack of 100 | **+7.65** |
| **Added**, mechanical | M3 × 10 pan head × 3 | TR Fastenings M310 PRA2MCS100- (Farnell 1420034), pack of 100 | **+6.72** |
| **Added**, mechanical | M3 nyloc nuts × 5 | TR Fastenings M3- N5A2-S100- (Farnell 1420440), pack of 100 | **+8.06** |
| **Total** (plus the extra SN74HC74DR) | | 501.07 → **545.55**, the plate and bracket not priced | **+44.48** |

- **What the board itself costs more: nothing.** The holes keep their places and size; the keep-outs are copper rules.
- **Counts.** 137 lines (127 + 10 mechanical), 97 assembled lines, 361 parts fitted by PCBWay, 25 NO SUBSTITUTION lines.
- **Shims for I-5** (floorplan §2): the owner chose option (a) (2026-12-13), and fix round 3 adds them (next section).

### Changes since sign-off, Step 9n Part 2 fix round 3 (2026-12-13): J12 seats first, the BNCs' shims

The owner chose option (a) for J12 (2026-12-13): its land moves 1.2 mm towards the wall, so it always seats first and
its O-ring seals, and the BNCs take metal shims of up to 2.4 mm (floorplan.md §2). The board moved 1.2 mm towards the
panel on its posts (`board_origin` y 10.5 → 9.3); J12 and its island moved 1.2 mm on the board; the BNCs did not.

| Change | Reference | Is | € |
|---|---|---|---|
| **Moved** | J12, U57, C101, C102, D10, D11, R113 | + 1.2 mm in y (J12 pad 1 at y 133.9); H2, H4, H6 + 1.2 with their posts | — |
| **Added**, mechanical | shim rings × 12 | stainless steel, bare, 13 × 18 mm: 0.1 × 4, 0.2 × 2, 0.5 × 4, 1.0 × 2 (per BNC 0.1 × 2, 0.2, 0.5 × 2, 1.0); **not listed at DigiKey or Farnell, unpriced [A]** | — |
| **Total** (plus the extra SN74HC74DR) | | **545.55**, the plate, bracket and shims not priced | **0.00** |

- **What the board itself costs more: nothing.** No part changes; J12's island moves on the board.
- **Counts.** 141 lines (137 + 4 shim lines), 97 assembled lines, 361 parts fitted by PCBWay, 25 NO SUBSTITUTION lines.
- **Reference designators.** None added and none renumbered.

### Changes since sign-off, Step 9n Part 2 fix round 4 (2026-12-13): the standoff and post screws, **accepted by the owner on 2026-12-13**

Re-review 2 found the two M3 × 6 screws in each 6 mm standoff needed 8.4 mm of thread (I-7), and ST3.5 self-tappers
in the posts' 3.2 mm holes (N-9). Prices are € excluding VAT, read-only on 2026-12-13, a pack per line as before.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed**, mechanical | screws up into the standoffs × 6 | M3 × 6 countersunk (Farnell 1420421, 7.54) | M3 × 5 countersunk, DIN 965, A2, TR Fastenings TR00008223-000 (Farnell 4156268), into a 5.7 mm sink | **+0.31** |
| **Changed**, mechanical | screws into the board × 6 | M3 × 6 pan head (Farnell 1420032, 8.44) | M3 × 4 pan head, ISO 7045, A2, TR Fastenings TR00009645-000 (Farnell 4156489) | **+1.85** |
| **Changed**, mechanical | screws into the posts × 7 | ST3.5 × 9.5 self-tapping (Farnell 3757967, 0.54) | M3.5 × 8 pan head, thread-forming, TR Fastenings 3.58PRST30TC1D (Farnell 2474946), pack of 100, 3.75 | **+3.21** |
| **Total** (plus the extra SN74HC74DR) | | 545.55 | **550.92**, the plate, bracket and shims not priced | **+5.37** |

- **What the board itself costs more: nothing.** The plate's standoff countersinks go from 6.6 to 5.7 mm.
- **Counts.** 141 lines, 97 assembled lines, 361 parts fitted by PCBWay, 25 NO SUBSTITUTION lines: unchanged.
- **I-6** was open at fix round 4 (no position of the panel row cleared both the insertion and the panel edge);
  the owner closed it on 2026-12-13 with a 138 mm board (fix round 5, below).

### Changes since sign-off, Step 9n Part 2 fix round 5 (2026-12-13): the board 138 mm deep

The owner's answer to I-6. The board loses 2 mm at its feedthrough edge (floorplan.md §2, "Insertion room"):
HS1/Q12/R70/R71, HS2/Q19/R81/R82, J1 and J3 move 2.0 mm with it, F2 and F3 0.52 mm, H1 and its plate hole
2.0 mm. Nothing priced changes.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed**, the bare board | 4-layer PCB, 5 off | 175 × 140 mm, 245.0 cm² | 175 × 138 mm, 241.5 cm² (−1.4 %) | **0.00** (§13's ~€30 estimate is kept: no PCBWay quote) |
| **Total** (plus the extra SN74HC74DR) | | 550.92 | **550.92**, the plate, bracket and shims not priced | **0.00** |

- **The board line.** The BOM carries no line for the bare board: PCBWay prices it by area, layers and quantity in
  its own quote, which was not taken (no vendor contact). §13 carries it as ~€30 for 5. A 1.4 % smaller area does
  not move that estimate; the price is read from PCBWay's quote at order time (BL-21).
- **Counts.** 141 lines, 97 assembled lines, 361 parts fitted by PCBWay: unchanged.

### Changes since sign-off, Step 9n Part 2 fix round 6 (2026-12-13): the countersunk screw, and the feedthroughs fitted last

Re-review 3. Keystone prints no length tolerance for the 24431; at ISO 2768-m's ± 0.1 [A] fix round 4's pair could
meet by 0.06 mm (N-11). And the board's tilted entry, about 20°, sweeps the feedthrough wall from about 16 to
71 mm up, so FL1–FL4 are fitted after the board (I-8; floorplan.md §2). The board, netlist and placement do not change.

| Change | Reference | Was | Is | € |
|---|---|---|---|---|
| **Changed**, mechanical | screws up into the standoffs × 6 | M3 × 5 countersunk (Farnell 4156268, 7.85) | M3 × 4 countersunk, DIN 965 / ISO 7046-1, A2, to specification: not listed at Farnell, not found at DigiKey | **−7.85**, and the line **unpriced [A]** |
| **Total** (plus the extra SN74HC74DR) | | 550.92 | **543.07**, the plate, bracket, shims and M3 × 4 countersunk screws not priced | **−7.85** |

- **The screws now stand 0.94 mm apart** at the worst corner, the standoff at its shortest (5.9); least thread 1.44 mm
  above and 1.73 below. The pan heads are tightened lightly, about 0.3–0.4 N·m [A].
- **Counts.** 141 lines, 97 assembled lines, 361 parts fitted by PCBWay: unchanged.

### Changes since sign-off, Step 9o Part A (2026-12-14): the links go to fiber, **accepted by the owner on 2026-12-16 (€732.20; €629.79 after R-L96)**

The owner's five decisions of 2026-12-14 are in the section after this one.

- **What changes.** The BNCs, the M8 and the ISO7710 come off. The reward, the witness and the
  status line each leave the box on a glass fiber.
- **Where it is recorded.**
  - Parts: `part-selection.md` §19. Contract for the peers: `docs/fiber-interface-draft.md`
    (DRAFT). Welfare review, unsigned: `docs/fiber-welfare-review.md`.
  - Arithmetic: `hardware/gen/fiber_links.py`; `tests/test_fiber_links.py` checks it.
- **Placement is not changed (Part B's).**
  - The 17 new parts are parked off the board, to its right.
  - The retired parts are dropped from the board; `placement-frozen.json` is untouched.
  - `--apply-box` and `--refreeze` refuse until Part B.

| Change | References | Was | Is | € (DigiKey BE, at 1) |
|---|---|---|---|---|
| **Removed**, reward input | J4, FB1, R17, R18, D4, TVS1, NT1, U6 | BNC, bead, 100 Ω, 3.6 kΩ, BAT54, CDSOD323, net tie, TLP291 | — | −14.57 −0.13 −0.09 −0.09 −0.12 −1.08 −0.47 |
| **Removed**, witness output | J5, FB2, R23, D5, TVS2, NT2, U9, R22 | BNC, bead, 100 Ω, BAT54, CDSOD323, net tie, TLP291, LED resistor | — | −14.57 −0.13 −0.09 −0.12 −1.08 −0.47 −0.09 |
| **Removed**, status link | U57, C101, C102, J12, R113, D10, D11; the M8 cordset | ISO7710DWR, 100 nF, 1 µF, M8 receptacle, 1 kΩ series R, BAT54C reverse-cable guard, TPD2E1B06 ESD | — | −1.90 −0.07 −0.13 −10.02 −0.04 −0.13 −0.82 −12.10 |
| **Removed**, mechanical | 2 × clip-on ferrite (0443164251); 12 shim rings | per coax; the BNCs' shims | — | −4.90; the shims were unpriced |
| **Added**, reward input | U204 HFBR-2412TZ, C208, U205 CD74HC14M96, C209 | — | fiber receiver; 74HC14 for the input and the witness switch | +28.67 +0.07 +0.48 +0.07 |
| **Changed** | R19 | 100 kΩ (ERJ-3EKF1003V) | 2.2 kΩ 1 %, ERJ-3EKF2201V | +0.09 −0.04 |
| **Added**, witness output | U206 HFBR-1414TZ, R213 43 Ω 1 W, Q201 AO3400A, R214 100 kΩ, C210 10 µF, C211 100 nF | — | — | +29.32 +0.32 +0.48 +0.04 +0.15 +0.07 |
| **Added**, status link | U207 HFBR-1414TZ, R215, Q202, R216, R217, C212, C213; U55 unit 6 used | — | — | +29.32 +0.32 +0.48 +0.04 +0.04 +0.15 +0.07 |
| **Changed**, +5V divider | R3, R4 | 12.7 kΩ / 4.02 kΩ 1 % | 12.4 kΩ / 4.02 kΩ 0.1 % 25 ppm, ERA-3AEB1242V / ERA-3AEB4021V | +0.18 −0.19 |
| **Added**, mechanical | HFBR-4411Z | — | nut and washer kit, 100 each | +126.62 |
| **Added, unpriced** | dust caps × 3, ST–ST fibers × 3, insulated mount | — | "no MPN yet" | unpriced [A] |
| **Total** (plus the extra SN74HC74DR) | | 543.07 | **696.61** | **+153.54** (+€26.92 without the nut kit) |
| **Fix round 1, added**, reward input | R218 10 kΩ 1 % (ERJ-3EKF1002V), C214 10 nF C0G (GCM1885C1H103JA16D) | — | the lit-width filter | +0.09 +0.18 |
| **Fix round 1, added**, mechanical | L-com DSTCP-RSTADPTN × 1; Essentra EFA02-43-002 × 2 | dust caps × 3, "no MPN yet" | the reward port's metal cap; the transmitter ports' dust caps | +51.84 +5.44 |
| **Fix round 1, Total** (plus the extra SN74HC74DR) | | 696.61 | **754.16** (€732.20 with the nut kit from Farnell) | **+57.55** |
| **R-L96, changed**, mechanical | HFBR-4411Z kit → 3 × C&K 472706201 (CKN1828-ND) | nut and washer kit, 100 each (Farnell €104.66) | three nuts, no washer | −104.66 +2.25 |
| **R-L96, Total** (plus the extra SN74HC74DR) | | 732.20 (accepted 2026-12-16) | **629.79** | **−102.41** |

- **The total is the class sums** (spec §13, procurement-check §10). Rounding in the rows above
  may differ by a few cents.
- **Counts.** 136 lines (141 before), 94 assembled lines (97), 357 parts fitted by PCBWay (361). After fix round 1: 138 lines, 95 assembled lines (C214's), 359 parts fitted (R218, C214); the
  two cap lines replace the one "no MPN yet" cap line.
  `RETIRED_REFS` in `hardware/gen/juicer_refs.py` lists every reference retired, so none is
  reused.
- **Checks.** ERC 0. DRC: 0 rule errors and 0 parity errors; unrouted, as expected.
  - The retired copper checks of `tests/test_placement.py` are kept in `RETIRED_CHECKS`, each with
    its reason, and a control proves they still fail on the Step 9n board at 3edcce1.
  - `test_isolation_boundary.py`, `test_link_designators.py` and `test_fiber_links.py` replace the
    BNC, coupler and isolator tests. Each removed check has a fiber equivalent or a written reason.

### Changes since sign-off, Step 9o Part B (2026-12-16): the ports in the wall, the parts placed, the bond, **for the owner to accept**

- **The panel row is the three threaded ST ports** (floorplan §2): U204 (REWARD IN), U206 (WITNESS OUT) and
  U207 (STATUS OUT) at board x 158, 136, 114 (box X 233, 211, 189), rotation 270, each face on the wall's
  inner face (pin 1 at y 132.81, the face 8.89 in front of it). Keyed cut-outs Ø9.80 with flats 8.0 apart,
  centres 22.71 mm above the floor (M11 measures the stack). 22 mm apart: room for the nuts and a 1/2-inch
  torque socket; the nuts about 47 mm under the lid's rim. The lanyard screw is an M3 × 4 in an M3 tapping
  14.0 above U204's axis, never under a nut.
- **Removed:** the BNC notches (the panel edge is straight), `j12_lead`, the J12-first logic and their
  tests. Each removed check has a fiber equivalent or a written reason (floorplan §2.6; `RETIRED_CHECKS`).
  `enclosure.json` gains `st_cutout`, `st_axis` and `lanyard_above`.
- **The 19 parked parts are placed** by a scoped `--place-new` (it moved R13, C22 and R19, nothing else),
  and the placement is frozen again: `placement-frozen.json` is the netlist, 363 parts. `--refreeze` is
  refused for good; the old placer is retired (git 3edcce1). `--apply-box` moves the ports, the holes
  and the plate together, and refuses a panel gap outside 1.0–2.3 mm (3.0 until fix round 1, m-5a).
- **New rules, each with a test and negative controls:** the lit-width filter at U204's output (R218
  7.3 mm, C214 1.1 mm from U205's input); the LED drivers at their ports (Q201 3.7, R213 3.8, Q202 6.2,
  R215 7.9 mm); the transmitters' anode copper (a zone on both outer layers, 132 mm² each); the ports'
  labels; U204's bypass within 5.0 (C208 3.7; its supply pin is under the body).
  The earlier properties hold: the heatsink pairs, the crystal and step clock, the LDO caps, the encoder
  chain, GL/U203, the J201/J202 shunts and the remaining clamps.
- **BL-39 closed** (above): H5 is the CHASSIS bond. **BL-43 opened**: the ports' seat at every tolerance
  corner is **not shown** without a seating bar (floorplan §2.2).
- **The insertion is redone** for the ST noses and threads (floorplan §2.4): at 138 mm, 4.7 mm to spare
  behind the board and a tilt window of 16.8–29.8°; a 140 mm board also inserts (2.7 mm, 19.4–29.8°).
  **138 is no longer needed for insertion; it is kept** (the owner's figure).
- **The insulated mount is chosen:** 4 × Keystone 25534 (nylon 6/6, UL94V-2, M4 × 20 F-F), 8 × M4 × 10
  A2. Its holes through the box's floor are the owner's to place.
- **Minors.** r3-1: `fiber_links.resync_fires_while_owed` now models the re-trigger inhibit for requests
  in its first 51 ms (`dark_after_request`); r3-2 (R-L97): no adhesive near the optics, a torque stripe
  inspected at each tube change (spec §9, §12), and part-selection §19.1 corrected on LOCTITE 425; r3-3:
  three stale "for the owner to accept" labels corrected.
- **Fix round 1 (review 1, 2026-12-16).**
  - **I-1, the bayonet lugs:** not settled by AV02-3593EN's drawing; **BL-44** opened, and M12, a scrap
    test hole, comes before M11 (floorplan §1.1, §2.4; spec §12). The cut-out is unchanged.
  - **I-2:** `--place-new`'s three moves (R13, C22, R19) are one-shot: each applies only while its part
    stands at its Step 9o Part A place, and every other part is inside the "would move" refusal.
    `test_place_new_is_one_shot_for_its_moves` (a hand-moved R13 keeps its place) and
    `test_place_new_refuses_to_move_a_part_it_was_not_asked_to` (the negative control).
  - **m-1:** the BOM's seating note is pending BL-43; the HFBR handling notes (the plug in while
    soldering, no solvents) are now on the PCBWay upload's own two port lines.
  - **m-2:** spec §12's bond row's negative control can now read open (Kapton over H5's pad, its screw out).
  - **m-3:** stale `--refreeze` text in the frozen file's header and floorplan "Hand edits"; this tally.
  - **m-4:** spec §9's tube-change list gains the H5 bond and insulated-mount readings.
  - **m-5:** the panel gap's upper limit is 2.3 (the housing's front feet); the fixture form of remedy 1;
    §2.5 step 3 checks each screw within ± 0.6 of its slot's centre.
  - **R-L100:** `docs/fiber-interface-draft.md` §6 says every juicer runs at 675 Hz until a revision of
    the draft and a firmware version identify the 10 MHz fallback crystal.
  - Nothing priced changes.

| Change | References | Was | Is | € |
|---|---|---|---|---|
| **Added**, mechanical | insulated mount | "no MPN yet" | 4 × Keystone 25534, DigiKey 36-25534-ND, €1.04 | +4.16 |
| **Added**, mechanical | its screws | — | 8 × M4 × 10 A2 pan head, Farnell 1420039, a pack of 100 | +6.52 |
| **Changed**, mechanical | M3 × 4 pan head, M3 washer | 6 each | 7 each (the lanyard), from the same packs | 0.00 |
| **Changed**, board | H5 | unplated slot, no net | plated slot on `CHASSIS` (BL-39) | 0.00 |
| **Added**, lab-bought | M12's test port (re-review 1, R2-m2) | — | 1 × HFBR-1414TZ, loose, DigiKey 516-2039-ND, €29.32 | +29.32 |
| **Total** (plus the extra SN74HC74DR) | | 629.79 | **669.79** | **+40.00** |

- **Counts.** 140 BOM lines (138), 95 assembled lines, 359 parts fitted by PCBWay: unchanged on the board.
- **Checks.** ERC 0. DRC (`--schematic-parity --severity-all`): 0 rule errors, 0 parity issues; 354 warnings,
  all silkscreen (199 silk over copper, 149 silk overlap, 6 silk past the edge: the three ports' bodies
  drawn over the panel edge, as J12's were, accepted); 499 unconnected (unrouted).

### Changes since sign-off, Step 9o Part A fix round 5 (2026-12-16): the merged fiber draft's rules (ruling R-L99), and R-L100

The sign-off below stands as given. These change the spec's text to match `docs/fiber-interface-draft.md` as merged
from `step9o-a2` (its changelog, "Step 9o Part A fix round 5"); ruling R-L98 put them in Part B's merge.

- **Resync: lit > 350 ms** since the later of the end of the last dark and the last request sent (200 ms until
  then; I-9). A re-arm with doses held is lit 243.7–319.7 ms before a stalled first dose goes dark, so 200 ms
  could write off three held doses; 350 keeps 30.3 ms over 319.7 (`fiber_links.RESYNC_LIT`). Spec §2.2, §12's
  "longest lit gap" row (with a re-arm case added) and §14. `ARM_LIT` (200 ms) is a different rule, unchanged.
- **Rule 3:** a reader sends nothing while the witness has been dark for `T_fault` or longer, timed across lit
  pulses of 35 ms or less. **Rule 4:** at a resync, a count no higher than its lowest since the last non-dose
  dark of at least `min_dose` is zeroed and logged "unwitnessed: delivered or not", never "lost"; any other is a
  silent loss, and the reader **stops until the session is reset**. Spec §2.2.
- **C-1: a dose fault does not hold the queue** *(true until Step 9p; the stall hold, BL-45, now holds it)*. `armed=1` stays and later doses run, uncertified, until `PRIME`.
  Spec §2.2 and §6.1's table row "A dose after a dose that faulted". Neither the spec nor this review had said
  a fault held it; the draft had (its fix round 4), and is corrected.
- **BL-45 opened:** the proposed hardware stall hold, intended, pending design, for the owner's welfare review.
- **R-L100:** spec §4.2's fallback crystal: every juicer runs at 675 Hz until a revision of the draft and a
  firmware version identify a 10 MHz box (the draft's §6 carries the same sentence).
- Nothing on the board or the BOM changes; nothing priced changes.

### Changes since sign-off, Step 9p (2026-12-19): the stall hold, the seating fixture, and R-L102

The sign-off below stands as given. These follow the owner's answers of 2026-12-19 (below).

**The stall hold (BL-45, closed).**

- **What is built.** `U208`, an SN74LVC2G08IDCTRQ1 (DCT, beside `U50`), with `C215` 100 nF:
  - unit 1, `ARM_GATE_X = ARM_PERMIT_PARK · STALL_N`: U26 unit 3's output is renamed `ARM_PERMIT_PARK`
    (`RUN_PERMIT · PARK_N`), so `ARM = RUN_PERMIT · PARK_N · STALL_N · ARM_SW`. No spare unit on the board
    can make an AND: the free units are inverters (`U7`, `U54`, four of `U205`'s 74HC14), one XOR (`U52`), three
    74LS157 sections whose select and strobe are shared, one monostable (`U20`), and `U50`'s third buffer
    (reserved for the QUIET tap). So this is the smallest addition: one dual AND package and its capacitor;
  - unit 2, `DOSE_END_N = DOSE_DONE_CLK · ARM_GATE_X`, in place of `DOSE_DONE_CLK` at `U29` pin 4, so the
    dose latch is reset while the gate is closed. **Fix round 1, ruling R-L103:** pin 6 moved from `STALL_N`
    (3a3347d) to `ARM_GATE_X`; no part added. `DOSE_END_N = DOSE_DONE_CLK · RUN_PERMIT · PARK_N · STALL_N`.
  - Levels: 5 V LVC, V_IH 0.7 × VCC, from HC outputs; active-HIGH permits, so `STALL_N` LOW closes both.
    Delay 1–3.8 ns (SCES557E): the timed model takes 4 ns, and `tests/test_timed_model.py` passes.
- **What it does.** A latched stall closes the ARM gate: no dose starts until `PRIME` clears the latch;
  requests queue (past 15, `ovf`) *(until Step 9t, below: a stop now discards them)*; `ARM_GATE_TAP` gives the supervisor `armed=0` with no new MCU pin, so the
  status line reads `armed=0 why=gate`; the witness reads disarmed. The rig's pacing with its pause on
  `armed=0` is now enough on its own (the draft's §6).
- **Why unit 2 (found by the analysis, and for the owner to confirm).** With unit 1 alone a stall inside a
  2–4 revolution dose **freezes** it (`DOSE_ACTIVE` stays HIGH). The `PRIME` meant to clear the latch then
  crosses the index with `DOSE_ACTIVE` HIGH, and `EARLY_N` re-latches the stall at that crossing in 3 of 4
  release points swept, so the box stays disarmed `PRIME` after `PRIME`; at the others the gate opens and
  the frozen remainder **resumes**, unrequested at that moment and unwitnessed. Unit 2 ends the dose at the
  stall: **the remainder is abandoned**, and one `PRIME` recovers every case swept; the next dose is
  certified. The animal gets what was pumped before the trip (a jam: up to the jam; a dead encoder: at most
  223 steps past the last believed crossing), never certified: an uncertain dose (the draft's §9). The
  hold-only board is `tests/test_stall_hold.py`'s negative control, and shows both failures.
- **Shown by** `tests/test_stall_hold.py`: the gate's structure (STALL_N on both units; `DOSE_DONE_CLK`'s
  only load is `U208` pin 5; the tap reads `ARM_GATE_X`); stall → `DOSE_START_POS` LOW with the old gate as
  negative control (a dose starts there); jams at 50, 250 and 450 steps of a 4-revolution dose (gate closed,
  dose ended, nothing certified); `PRIME` recovers at four release holds, with the hold-only control
  showing "locked" and "resumed unwitnessed"; a button mid-dose. `tests/test_witness_logic.py` and
  `tests/test_timed_model.py` are updated where a dose behind a latched stall is now held, not run
  (`Bench(stall_clear=...)`, the power-on cases).
- **Fix round 1 (review 1, I-1; ruling R-L103): every closure of the gate ends the dose.** At 3a3347d a
  `PRIME` or `PURGE` pressed mid-dose froze the dose; where the park's crossing did not latch the stall (the
  review's sweep: `PRIME` at 150 and 350 steps, `PURGE` at 50 and 250) the gate reopened and the remainder
  ran, unrequested and unwitnessed, until the stall latched behind it. With unit 2 on `ARM_GATE_X`:
  - **the park:** `PARK` is set only by `PANEL_CLEAR` (a held button), with D and clock tied off, and a dose
    cannot start while it is set; `RUN_PERMIT` falls only on a button or POR. So a normal dose never sees the
    gate close: shown on 40 healthy doses of 1–4 revolutions at two alignments and five rests;
  - **POR** holds the dose latch reset (RUN_PERMIT LOW), in both stall-latch states;
  - **glitches:** on the timed model (typ, max, both with the 20 ns filter) a press or a jam gives `DOSE_END_N`
    one clean fall and one clean rise, one LVC delay after the gate; at the reopening the reset is released
    before any set can arrive; a press as a dose starts ends it at once, with no step;
  - **presses:** every step of every preset (`-m slow`), `PRIME` and `PURGE`: **3992 of 3992** end the
    dose at the press; one `PRIME` recovers (the press itself, or the procedure's `PRIME` after a `PURGE`); 3a3347d's
    wiring is the negative control at the review's four resuming points;
  - **the witness and the status line:** `armed=0 why=gate` while the gate is closed (at least a whole step,
    longer than the supervisor's 1 ms tick); dark from the dose's onset through the re-arm's frame lead;
    `DOSE_PULSE` LOW at the reopening. One residual, M-5's mechanism inside the IWDG bound that excludes
    M-5 (F-R13b; the first gate-closure forgery that bound does not exclude): a `PURGE` 51.5–52.6 steps into a dose's
    last revolution with a 76.3–77.97 ms MCU stall laid over its closure could be counted as one dose with
    one revolution less turned (spec §6.1; closed by the owner's "Shorten the watchdog", 2026-12-19, built in firmware by ruling R-L104: RL 66 keeps the gate unread under 74.71 ms);
  - **an `ARM_SW` disarm** (DIP, float, battery, air) is not a term of `ARM_GATE_X`: those doses freeze and
    resume, as before. *(Until Step 9t, below: every stop now ends the dose.)*
- **Three behaviours for the owner to confirm:**
  1. **a stalled dose's remainder is abandoned**, never resumed (unit 2);
  2. *(changed in fix round 1, ruling R-L103)* **a `PRIME` or `PURGE` pressed during a dose ends that dose at
     the press, every time, and one `PRIME` recovers** (a `PRIME` press is itself that `PRIME`; after a
     `PURGE`, the procedure's `PRIME`). At 3a3347d it usually ended there and needed a second `PRIME`, and
     sometimes resumed; before the hold the dose resumed dark, and later doses were uncertified until the
     next `PRIME`;
  3. **power-up:** the stall latch is cleared during POR (`~RD = RUN_PERMIT`, which POR holds LOW) and comes
     up set only if a trip (`STALL_S_N`) is still asserted as POR releases: NEAR, or a direction sampler's
     power-up state (spec §6.1, consequence 2; always, in the harness). Set, the box stays disarmed,
     announcing nothing, until the session's first `PRIME`; clear, it arms and `HOMED` refuses its first
     dose. Both are safe. Spec §9 now says so: a session already starts with a `PRIME`, and a `PURGE` alone
     does not clear it.
- **The `why`.** The status line cannot tell a stall from `PRIME`, `PURGE` or the park: all read `why=gate`,
  and the supervisor has no pin on `STALL`. **No MCU pin was added.** Two ways to tell it apart, neither built,
  each a status-line contract change for the three peers: firmware inference (a closed gate with no
  `STEP_TAP` edge for a few step periods; no hardware, a new reason and a policy-generation bump), or a
  `STALL_N` read-back (a one-way buffer unit and one MCU pin). The draft's §12, under wl-sync.
- **Records:** spec §2.2, §4.2, §4.3, §5, §6.1, §9, §12 (four bench rows: jam the head, a dead encoder,
  power-up, a button mid-dose), §13; the draft's §4, §6, §9, §12 and changelog; the welfare review; the
  wl-xcon note's §6. Both BOMs gain `U208` and `C215`. ERC 0; DRC 0 errors, 0 parity issues.

**The seating fixture (BL-43, closed).** SF1, `hardware/gen/gen_juicer_fixture.py` → `hardware/juicer/fixture.dxf`
and `fixture.step` (the table's sha in both): a 6.0 mm 5052 base whose end face is the seating plane, six Keystone
24431 standoffs at the board's holes, and a 2.5 mm wall plate with the three keyed cut-outs (Ø9.80, flats 8.0) at the
ports' x and 18.71 above the base. **The two locating features to the board are the H3 and H5 standoffs**, 0.96 behind
the slots' centres, so the screws bear on the slots' back ends as the nuts pull the ports out. Stack: ± 0.253 placed;
**± 0.453 with M7 measured** (inside the slots' ± 0.6), ± 0.653 without (inside their ± 0.9 since Step 9q,
which drops the measurement); residual 0.30. The BOM's two port lines and
`pcbway-assembly-remarks.txt` carry the procedure, with the 0.05 feeler gate before soldering. **How it reaches PCBWay
is the owner's choice** (below); it is listed as unpriced tooling.

**R-L102 (the controller, 2026-12-19).** BL-44 closed at Broadcom's 8.0. M12, its test row, the loose HFBR-1414TZ and
its €29.32 are dropped; the fallback is to file a cut-out's flats to 8.8 if a port's lugs stop. Spec §12, §13, §14;
floorplan §1.1, §2.1, §2.4, §2.5; procurement §12, §13; `wl.yaml`.

**The fiber draft (a DRAFT; the controller tells the peers).** Its §2.2 says the pull-up bound depends on the reader's
V_IH (an MCP2221A at 0.8 × VDD: ≤ 1.91 kΩ). Its §11 ends the rig's status fiber on the sync box's CM5 (wl-sync's
owner, 2026-12-19). Its §12 records wl-touchtrain's R77 and R78 (their owner, 2026-12-19, wl-touchtrain `feab07b`) as
theirs. Its §2.2 now requires an opaque cap (metal or black, never clear) on a far end's witness receiver
whenever its fiber is out (the controller, from wl-touchtrain's carrier): uncapped, room light can read
"armed, idle"; asked of wl-sync and wl-touchtrain in §12, and a row in the welfare review. Its §2.1 now states
the transmitter's requirement (60–100 mA at the far end's own rail corners, a 1 % resistor of adequate wattage;
43 Ω for a 5 V ± 5 % rail) and the overdrive note (a launch near −10.8 dBm is 0.8 dB under the receiver's
ceiling: never on OM1); §12 records wl-sync's Task 6 figures (`R324` 39 Ω, 62.1–98.7 mA, −19.8 to −10.8 dBm),
as relayed. The box's own 43 Ω is unchanged.

| Change | Part | Price |
|---|---|---|
| The stall hold | `U208` SN74LVC2G08IDCTRQ1, DigiKey 296-36980-1-ND, 517 in stock | +€0.85 |
| Its bypass | `C215` GCM188R71H104KA57D (the 100 nF line) | +€0.18 |
| R-L102 | M12's loose HFBR-1414TZ, dropped | −€29.32 |
| The fixture SF1 | made from `fixture.step` | unpriced |
| **Total** | €669.79 − €29.32 = €640.47, + €1.03 | **€641.50** plus the extra SN74HC74DR |

### Changes since sign-off, Step 9q (2026-12-23): the box fit at the drawing's tolerances, and the routing

**The owner's decisions.** 2026-12-23: "I will not get box measurements." 2026-12-21: the board is autorouted
(KiCadRoutingTools), sensitive nets first. **Ruling R-L107 (the controller):** the design works at Gainta drawing
HQ011's full tolerances (± 0.3, hole diameters ± 0.1), and what the drawing cannot settle is a fit-up step at
assembly, not a measurement the owner owes.

**Part A, the box** (floorplan §1.1, §2.2, §2.5; `tests/test_box_corners.py`):

- **M7: the board's float is ± 0.9 in y, was ± 0.6.** The slots are unchanged (3.7 × 4.9); the washer's courtyard,
  the copper keep-outs and H5's bare pad (7.1 × 8.9, was 8.3) follow. The ports' common offset of ± 0.653 now fits
  with 0.247 to spare. No part moved.
- **M6: the plate's seven post holes are 4.8 mm, were 4.0.** The drawing's ± 0.3 applies to the posts' places (its
  ± 0.1 is for hole diameters only), so 4.0 did not pass an M3.5 at every corner.
- **M4: the C&K nut fits the drawing's thickest wall** (5.09 of 5.1). A port standing back on a wall over 2.50 mm
  takes no shim. If a finished box has one, the build stops and the owner is asked. R-L96's "no spot-face" stands: facing
  the inner wall at the ports that touch is an option to put to the owner then, not an approved remedy.
- **M11: the cut-outs are marked from the stack at assembly**, with SF1's returned wall plate as the template.
- **M9 stays** a check on the finished box. M1, M2, M5, M8 and M10 pass at every corner; M3 passes for the board,
  and the pump's height (scaled [S]) is a dry fit.

**Part B, the routing** (floorplan §7, §9; `tests/test_routing.py`; `hardware/gen/juicer_routing.py`):

- **Status (2026-12-24): the fallback.** This board is routed and its DRC with schematic parity is clean. It is the finished slow
  version, kept because the owner has chosen a faster design with a different pump. It is **not ordered, not independently
  reviewed, and not for use with an animal**.

- **The board is routed** on four layers: signals and power on F.Cu and B.Cu, In1 and In2 whole GND planes, GND
  poured on all four. DRC on the committed board, with schematic parity: 0 errors, 0 unconnected, 0 parity; no loose
  end, no starved pad; 360 silkscreen warnings, none on a label a builder needs. 2160 vias, 13,643 tracks (19.1 m).
- **No part of the frozen placement moved.** Step 9t's 1f949d9 has the same places for U209, C217, Q203 and R223.
- **The motor cut-off is routed.** `MOTOR_CUT_MCU`: 108.3 mm with 2 vias, 22.4 mm of it within 2 mm of a direction line and none near a motor lead. Step 9t's margin assumes 110 mm beside each (10.2 pF each, a gate peak of 0.32 V), so the board is no worse. R223 is joined
  to Q203's gate by its own 3 mm track (`check_motor_cut`).
- **+5V at the reward receiver was a fault, and is fixed.** U204 needs 4.75 V; on the first routed board 0.5 mm tracks left it
  4.58 V and the fiber LEDs 57 mA. A drawn 1.5 mm trunk with 1.2 / 0.7 vias now gives it 4.770 V with every load at its
  worst at once (20 mV over) and 4.776 V at the realistic peak of 0.49 A. `check_supplies` holds every IC with a published minimum to it; the
  next smallest margins are U54 258 mV and U7 277 mV. The margin at U204 is measured on the bench (spec §12).
- **Ruling R-L109 (the controller):** a +5V or +3V3 stretch under 0.3 mm is judged by calculation, not by length: at most 25 mV,
  under 10 °C, and each IC past it with its own capacitor on its side. The worst is 2.2 mm of 0.15 at (89.5, 39.6), 0.4 mV.
- **0.2 mm holes.** PCBWay allows them to 1.6 mm of board and a depth ratio of 8, which this board meets with nothing to spare. All but 110
  such vias were enlarged; those had no room. `pcbway-assembly-remarks.txt` asks PCBWay about those with the quote.
- **Two routers.** KiCadRoutingTools could not join the last nets; `push_route.py`, this repository's own, did, and about a fifth of the
  signal copper is its. Every check runs on the finished board and does not ask which program laid a track.
- **Drawn, not autorouted:** the pack, VCELL and VBAT copper, both Kelvin pairs, the FETs' gate leads, the motor's
  phases and their return, the moat's crossings, the crystal, CHASSIS and the regulators' thermal vias.
- **The moat's opening is y 2–10** (y 2–9 on the 138 mm board; R-L80 ruled 9 mm). It is still one opening, at the
  battery entry, under the 10 mm limit.
- **The routing is kept.** `routing.json` and `routing-fill.json` are replayed by the generator, keyed to the
  netlist and the placement; a plain run writes the same routed board and refuses anything else.

### Changes since sign-off, Step 9t (2026-12-23): a stop throws the waiting rewards away

**The owner's decision (2026-12-23): "Throw them away when stopped (Recommended)."** Until now up to 15
requests made while the box was stopped were kept and given at the re-arm. **The cost accepted:** rewards
earned but not yet received at a stop are lost, and staff make them up. **The welfare review waits for his
re-confirmation, and the fiber contract for the peers' new agreement.**

- **The queue.** `QUEUE_CLR = NOT(ARM)` drives the queue counter's clear (`U11` pin 14, was `POR`). The gate is
  `U54` unit 6, a spare SN74HCT04 inverter. `ARM` is LOW in every stop, in POR and with the MCU dead or in reset,
  so the queue is emptied at a stop and held empty until the re-arm.
- **The dose in flight.** `U208` pin 6 moves from `ARM_GATE_X` to `ARM`, so `DOSE_END_N = DOSE_DONE_CLK · ARM` and a
  supervisor disarm (DIP, float, battery, air, or an MCU reset) ends the dose, as a stall, `PRIME` and `PURGE`
  already did. The head is left off its index, so the box needs one `PRIME`. **It needed that `PRIME` before this
  step too,** and asked for it at once, because the frozen dose let the watchdog latch the stall. **Now, if the stop came
  under 96 steps past the last crossing, the box first re-arms and gives one whole dose that is not
  certified** (spec §6.1).
- **Why pin 6 stays on `ARM` (fix round 1, ruling R-L108).** Both wirings ran with the queue, the dose and the
  watchdog in one model of the netlist (`tests/test_stop_whole_box.py`), cut at every step of 1 to 4 revolutions.
  On `ARM`, nothing is ever given late. On `ARM_GATE_X`, a whole dose is given late when the stop comes before the dose's
  first step (or while a slow rotor has not started), and the turns that were left are given late when it comes on an
  index crossing: the watchdog does not run there. **With one failed part** (the stall not reaching the gate),
  `ARM_GATE_X` gives the rest of every cut dose late; `ARM` still gives nothing.
- **"Ready" before `ARM`.** The frame's lit terminator is 50 ms, was 100: `ARM` now rises at most 52.5 ms after the
  light, before the peers' 60 ms "ready". A request in that window is now lost, not held. The arming policy's
  **generation is 2** (firmware and Python). Residual: a stalled MCU tick can keep
  the line lit to at most 126 ms with `ARM` LOW; the frame is then abandoned and replayed, and `ARM` rises about 3.5 s later.
- **What it costs in hardware:** no part, no price, no moved part. **Five nets change, and two more in fix round 1:** `QUEUE_CLR` (new, `U54.12` to
  `U11.14`), `ARM` (+ `U54.13`, `U208.6`), `ARM_GATE_X` (− `U208.6`), `POR` (− `U11.14`), GND (− `U54.13`, which was tied
  off); then `REWARD_EDGE_P` (+ `U20.2`) and `REWARD_EDGE_N` (gone: `U16.4` is unused). The board needs those pins' tracks routed again.
- **Not changed:** the stall hold (BL-45) still stops the box; `QUEUE_OVERFLOW` cannot be set by a stop or a
  re-arm. **An older fault, fixed in fix round 1:** it also set when the 15th waiting request was accepted, so
  `ovf` rose with nothing lost. `U20` pin 2 now reads `REWARD_EDGE_P`, and it sets only on a refused request
  (its one 12 µs exception went in fix round 2, below).
- **Fix round 2 (ruling R-L111): a request that meets a dose start is counted once.** An older fault, found by the
  reviewer: the queue counter's two clocks could be LOW together, which its data sheet forbids. A request in the
  12 µs before a dose start was lost; one in the 12 µs after it added a dose nobody asked for; `ovf` showed neither.
  A request now waits 26 µs, counts at 55 µs, and holds dose starts off until then (spec §3.1).
  - **Parts:** one package, `U209` SN74LVC1G08DBVR (SOT-23-5), with `C217` 100 nF; `R219` 47 kΩ and `C216` 1 nF; `R220` 10 kΩ
    and `C218` 1 nF; `R42` goes from 22 to 100 kΩ in place. 48 → 49 packages, 365 → 371 parts (373 with fix round 3's tap). Nothing moved. +€0.68, to €642.18 priced with the tap
    (€642.69 with fix round 5's cut-off, below). Two spare halves are used up: `U20`'s second monostable and `U8`'s second section.
  - **Pins** (as of fix round 3)**:** `U16.1` reads `REQ_WAIT_N`, `U16.2` is on +5V, `U20.5` is unconnected, `U16.4` gives `REQ_BUSY_N`, `U19.13` and `U20.2` read `REWARD_COUNT_P`, `U25.4` reads
    `ARM_NO_REQ`, `U30.9` reads `DOSE_START_RC`. ERC 0.
  - **No substitution:** `U30` (its 0.4 V hysteresis sets the shortest start pulse) and `U209`.
  - **Evidence:** `tests/test_queue_overlap.py` (the old circuit fails it) and `hardware/spice/request_hold_off.py`.
  - **A defect of this step's own, fixed:** in rounds 0 and 1 two sheets (sequencer, sensors) carried the sheet path of a
    temporary copy. The netlist was right. They carry this project's path again.
- **Fix round 3 (ruling R-L112): one race of fix round 2's own, removed.** BUSY was started by one output of the WAIT
  monostable while the other held the count shut. On a board where the second is the slower, every request counted
  twice: 16 of the reviewer's 120 random boards. BUSY is now started by the output that holds the count shut. No part, no price, nothing moved.
  - **The same race elsewhere:** the other '123 and gate pairs on this path were run with every output's delay independent, at
    0.2 to 2 times (240 random boards): none wrong. Fix round 2's wiring fails the same test.
  - **Widths corrected:** the '123's constant at 1 nF is about 0.55, not 0.45 (spec §3.1). The in-step lit gap is 54.2 ms, published as 54.1.
- **BL-46: single faults in the queue, the dose and the prime logic (fix round 3; made complete in fix round 4, review 4).** *Simulated:* each of the
  62 nets of the model, forced LOW and HIGH on the placed netlist (`tests/test_single_faults.py`, which fails if a net is missing here), and five
  nets of the park latch on the whole-box model. Rows marked *reasoned* are not simulated. **Corrected:** `PRESET_LOAD_N` HIGH gives a dose without end. Until
  fix round 4 this table said "no dose at all", because the test helper left the net at the wrong level.
  - **Check** is spec §12's check on every new board, with its item number. It finds a fault that is there on the day, not one that comes later.
  - **Limit** is Step 9u's firmware, as its brief states it. **It is built and simulated since 2026-12-24 (merge `8a835de`), never run on hardware;** its open items are in spec §3.1, "Fix before this design is ever built".

  | Fault | What it does | What shows it | Check | Limit |
  |---|---|---|---|---|
  | **The pump runs, and dropping `ARM_SW` does not stop it. The motor cut-off can (fix round 5)** | | | | |
  | **`PRIME_OR_PURGE_OR_PARK`, `PRIME_OR_PURGE` or `PARK` HIGH** (`U28.11`, `U27.6`, `U28.13`; R4-5) | **steps without end, armed or stopped. The box reads armed and lit.** Until Step 9u drives the cut-off, only the power switch stops it. Older than Step 9t | the sound of the pump, juice with no request. **No reader sees it** | 1 | sees it; **with the cut-off, can stop it** |
  | `PRIME_RAW` or `PURGE_RAW` LOW; `PRIME_ACTIVE` or `PURGE_ACTIVE` HIGH; `PANEL_CLEAR` LOW | the same, with the gate closed: as if the button were held. The owner accepted this for a stuck or shorted lead (2026-12-13) | the pump; `why=gate`; the witness reads disarmed | 1 | cannot tell it from a held button; **the time limit stops it at 81 000 steps: 120 s, 20.25 mL** (the owner, 2026-12-24) |
  | `SW10`, the `PURGE` button that stays in, left or stuck in (Step 9v) | the same, backwards only: about 20 mL, away from the animal. The box does not get ready, and purges again at each switch-on | the button is seen to be in; `why=gate`, then `why=prime` | 8 | the same limit |
  | `PARK_R_N` HIGH or `IDX_TICK` LOW | healthy until a `PRIME`; then the park never ends | the pump runs on after the button is up; `why=gate` | 4 | as above |
  | **Doses nobody asked for; a stop ends them** | | | | |
  | `QUEUE_NOT_EMPTY`, `QUEUE_OR_AB`, `QUEUE_OR_CD`, `QUEUE_QA`, `QUEUE_QB`, `QUEUE_QC` or `QUEUE_QD` HIGH; `DOSE_START_X` HIGH | dose after dose while armed, with no request; for `DOSE_START_X` with no pause between them | a reader sees more darks than requests, or one long dark | 1 | stops it |
  | `DOSE_START_POS`, `DOSE_START_RC` or `DOSE_ACTIVE` HIGH; `SET_BAR` or `DOSE_ACTIVE_BAR` LOW | steps without end while armed | one long dark, past `T_fault` | 1 | stops it |
  | **`PRESET_LOAD_N`, `DOSE_DONE_CLK`, `DOWN_BORROW_1` or `DOWN_BORROW_2` HIGH; `DOWN_BORROW_0` either way** | nothing until a request; then **one dose without end**: 13,502 steps in 20 s, about 67 turns or 3.4 mL at 50 µL a turn. Older than fix round 2 | the same | 1 | stops it, **by its cap on one run only** (R4-2); counting doses misses it |
  | **`DOSE_END_N` HIGH** | the same, **and it goes on by itself after a stop and re-arm** | the same | 1 | stops it, again at each re-arm |
  | `REWARD_EDGE_P` HIGH (`U16.13`, its ~Q still working) | nothing until a request; then dose after dose: the counter can no longer count down. New with fix round 2 | more darks than requests | 1 | stops it |
  | **Rewards given late or at the wrong time** | | | | |
  | **`QUEUE_CLR` LOW** (R4-6) | **undoes this step unseen:** requests made while stopped are kept, and given at the re-arm | nothing, until doses come at a re-arm | **4** | stops it, if credit is cleared at every stop |
  | `ARM` or `ARM_SW` HIGH | requests are given while the MCU says stopped, also inside the re-arm's frame | the witness's darks while `armed=0` | 4 | sees it; **with the cut-off, can stop it** |
  | `ARM_GATE_X` HIGH | no button, park or stall closes the gate: a dose can run during a `PRIME` or after a jam | the status line stays `armed=1` while `PRIME` is held | 4 | nothing |
  | `ARM_PERMIT_PARK` HIGH | the same for the buttons and the park; a stall still closes it | the same | 4 | nothing |
  | **`STALL_N` HIGH** (`U34.8`; new in fix round 4) | nothing until the pump jams. **Then the jammed dose reads as a good one:** dark for 193 or 334 ms, then lit and armed (a reader takes 152.6 to 500 ms as one dose). The box goes on trying against the jam. Two faults at once, but the first is hidden. Older than Step 9t | **nothing on any line.** The animal gets no juice and the record says it did | **6** | nothing |
  | `PARK_N` HIGH | the park runs past the index into a stall | the box does not re-arm after a `PRIME` | 4 | nothing |
  | `RUN_PERMIT` HIGH, `PRIME_OR_PURGE` LOW | nothing: the park latch covers for them | nothing, and it is harmless alone | none | nothing |
  | **`RATE_LIMIT_READY_BAR` HIGH** (new in fix round 4) | a start waits for the rate counter to come round, **up to 379 ms** | a reader's 350 ms rule can report a dose not taken that then comes | 1 | may stop it |
  | `RATE_LIMIT_READY` HIGH; `RATE_BO_N` or `RATE_LIMIT_READY_BAR` LOW | waiting doses run with **no 50 ms pause**; the number is right | two doses read as one long dark | 5 | stops the box (the run is too long): safe, a false alarm in volume |
  | **A dose lost or added now and then** | | | | |
  | **`REQ_BUSY_N`, `ARM_NO_REQ` or `DOSE_START_Y` HIGH; `C216` open** | right until a request meets a dose start; then the old race is back | **nothing** | 2 | *reasoned:* an added dose, not a lost one |
  | `C218` open | a start can be cut short in a window of 84 to 160 ns | **nothing** at bench steps; the start pulse's shape on a scope | none | nothing |
  | `QUEUE_AND_AB` or `QUEUE_AND_CD` either way; `QUEUE_ROOM` HIGH; `QUEUE_OR_CD`, `QUEUE_QC` or `QUEUE_QD` LOW | right for a few requests; a long or full queue loses doses | fewer darks than requests | 5 | nothing |
  | `QUEUE_QA`, `QUEUE_QB` or `QUEUE_OR_AB` LOW | a request waits for later ones, or is lost | the same | 1; `QUEUE_QB` 5 | stops it when a request has no steps; `QUEUE_QB`: nothing |
  | `QUEUE_OVERFLOW`, `OVERFLOW_RESET_N`, `QUEUE_OVERFLOW_CLR_N` or `POR_N` LOW; `OVERFLOW_EVENT_N` or `QUEUE_OVERFLOW_BAR` HIGH | a refused request is not reported | nothing | 5 | nothing |
  | `QUEUE_OVERFLOW` HIGH; `OVERFLOW_EVENT_N` or `QUEUE_OVERFLOW_BAR` LOW | `ovf` always shows; doses are right | the status line | 5 | nothing |
  | **No reward, or almost none: safe for volume, and seen at the first request** | | | | |
  | `REQ_WAIT_N`, `REWARD_COUNT_P` or `GATED_UP` either way; `REWARD_EDGE_P`, `QUEUE_ROOM`, `QUEUE_NOT_EMPTY`, `ARM_NO_REQ`, `REQ_BUSY_N`, `RATE_LIMIT_READY`, `PRESET_LOAD_N`, `DOSE_START_X`, `DOSE_START_Y`, `DOSE_START_POS`, `DOSE_START_RC`, `DOSE_ACTIVE`, `REWARD_IN`, `ARM` or `ARM_SW` LOW; `SET_BAR` or `QUEUE_CLR` HIGH; `R219`, `C41` or `R42` open | no dose at all | armed and lit, and no dark follows a request: rule 4 stops the reader. A person sees no juice | 1 | stops it (a request with no steps); `REWARD_IN` LOW: nothing, the MCU sees no request either |
  | `ARM_GATE_X`, `ARM_PERMIT_PARK`, `RUN_PERMIT`, `STALL_N`, `PARK_N` or `POR_RC_RAW` LOW; `POR` HIGH | no dose at all: the gate never opens | `why=gate` | 1 | not needed |
  | `STEP`, `GATED_STEP`, `STEP_CLK` or `STEP_CLK_AND_ARM` either way; `PRIME_BYPASS_STEP` HIGH | the pump does not turn | the dose shows as a fault | 1 | stops it |
  | `RATE_BORROW_0` either way; `RATE_BO_N` or `REWARD_IN` HIGH | one dose (for `REWARD_IN` at the moment of the fault), then none | as "no dose at all" | 1 | stops it; `REWARD_IN`: nothing |
  | `DOSE_ACTIVE_BAR` HIGH; `DOSE_END_N`, `DOSE_DONE_CLK`, `DOWN_BORROW_1` or `DOWN_BORROW_2` LOW | each dose is one step or none | the dose shows as a fault | 1 | nothing |
  | `PRIME_ACTIVE`, `PURGE_ACTIVE`, `PRIME_BYPASS_STEP` or `PRIME_OR_PURGE_OR_PARK` LOW; `PRIME_RAW` or `PURGE_RAW` HIGH | that button does nothing, or the pump does not turn | the person pressing it | 4; `PURGE` by the daily checklist | not needed |
  | `PARK` or `PARK_R_N` LOW; `PANEL_CLEAR` or `IDX_TICK` HIGH | no park: the head stops off the index | the next dose ends early as a fault, or the box does not re-arm | 4 | not needed |
  | **The motor cut-off's own faults (fix round 5; *reasoned*, not in the 62 nets)** | | | | |
  | **`MOTOR_CUT_MCU` LOW or its track open; `Q203` open; PB5 dead** | **nothing: the cut-off is gone,** and with it the time limit and the stop for R4-5 | **nothing** | **7** | is lost |
  | `MOTOR_CUT_MCU` HIGH; `Q203` shorted drain to source | no torque: no doses, no `PRIME` | each dose shows as a fault; the pump does not turn | 1 | not needed |
  | `R223` open | nothing while the MCU drives the pin. In a reset the gate floats: doses are stopped then anyway, and a `PRIME` may be weak | nothing | none | not needed |
  | `Q203` leaking more than its data sheet allows | less torque, then stalls | jams with nothing in the line | 1, if large | nothing |
  | `Q203` shorted drain to gate | PB5's LOW pulls `VREF` down: no torque, as the row above. **But asserting the cut then drives `VREF` to about 3 V: the coils limit the current, at 2 to 3 A a phase instead of 0.68, and a held `PRIME` runs.** A pump that does not turn under `PRIME` must be switched off, not held | each dose shows as a fault; the pump does not turn | 1 | **makes it worse:** see left |
  | **The rest** | | | | |
  | `PARK_REV` HIGH, `DIR` LOW | a dose turns backwards and the stall latch stops it within two steps | `why=gate` | 1 | not needed |
  | **`PARK_REV` LOW, `DIR` HIGH** | **`PURGE` pumps towards the animal** | the person pressing it, if they watch the line | the daily checklist | nothing |
  | `POR` LOW; `POR_N`, `POR_RC_RAW`, `OVERFLOW_RESET_N` or `QUEUE_OVERFLOW_CLR_N` HIGH | nothing once running. *Reasoned:* a latch may power up set; `ARM_SW` LOW still clears the queue and the dose | `why=gate` at some switch-ons, or an `ovf` that does not clear | none | nothing |
  | A `DIP_BIT` line stuck | *reasoned:* a wrong preset, the same every time; the MCU reads the same line, so its cap follows the wrong value | the volume; `cfg` against the switches | none | nothing |
  | `R220` open | *reasoned:* `U30.9` floats on `C218`: no dose, or as `DOSE_START_RC` HIGH | as those rows | 1 | as those rows |

  **New parts that alone can stop every dose:** `U20` unit 2, `U209`, `U8` section 2, and their R and C. They fail to no reward.
  **For the owner (R4-5):** the first row has the effect accepted on 2026-12-13 for a stuck `PRIME` lead, but that answer covered the lead, not these gates, and
  here the box also reads healthy. `STALL_N` HIGH is also new to the owner: it is the one fault found here that makes a missed reward read as given. **The owner approved the cut-off for the first row on 2026-12-24 (fix round 5, below).** It does nothing for `STALL_N` HIGH.
- **A limit on doses, whatever the cause (ruling R-L113).** The controller did not accept doses without end as a documented fault. The MCU will count
  requests against doses and stop the box. **The wiring is on this board** (`U50`'s spare section, `R221`, `R222`, PA8; spec §3.1). **The firmware is
  its own step: until it is done, nothing below is caught.** The rule was tried on the netlist model as a prototype (doses of 20 steps):

  | Cause | The planned limit |
  |---|---|
  | `REWARD_EDGE_P`, `QUEUE_NOT_EMPTY`, `DOSE_START_POS`, `DOSE_START_RC` or `DOSE_ACTIVE` stuck HIGH | **caught** in the first steps of the first extra dose, also with ticks up to 44 ms late |
  | the same after refused requests or chatter | **caught late:** each refused request leaves a credit. 60 requests in 12 ms, then the fault: about 16 extra doses. The step must cap the credit |
  | the count race back (`REQ_BUSY_N`, `ARM_NO_REQ` HIGH, `C216` open) | reasoned: an added dose is caught, a lost one is not |
  | `REWARD_IN` or `REQUEST_TAP` noisy, or a far end sending requests nobody meant | **not caught:** each edge counts as a request |
  | `STEP_TAP` open or stuck | **not caught:** the MCU sees no dose. Spec §12's STEP tap row finds it |
  | `ARM` or `ARM_SW` stuck HIGH after the MCU | `ARM_SW` cannot stop it; **the cut-off can** (fix round 5), if the step drives it when doses run while it withholds `ARM_SW` |
  | `PRIME_OR_PURGE_OR_PARK`, `PRIME_OR_PURGE` or `PARK` stuck HIGH (R4-5) | `ARM_SW` is not in that path; **the cut-off can stop it** (fix round 5), if the step drives it |
  | a dose without end (`PRESET_LOAD_N`, `DOSE_END_N`, `DOSE_DONE_CLK`, `DOWN_BORROW_*`; R4-2) | caught **only if** the step adds a cap on one unbroken run: the preset plus a small margin |
  | `QUEUE_CLR` stuck LOW (R4-6) | caught **only if** credit is cleared at every stop and requests while stopped earn none |
  | `U50` dead (R4-7) | **all three taps at once:** the limit is blind and nothing shows. The step must treat "armed, requests counted, no steps" as a fault; with the request tap dead too, only a dose with no request is left to see. Its own failure is found by the check's item 3 |
  | the MCU dead | its watchdog resets it and `ARM_SW` falls. An MCU that runs but no longer counts is **not caught** |

  **Where it is not caught, only these limit the doses:** a person (`PRIME`, the DIP or the power switch; for `ARM` stuck HIGH without the cut-off, the power
  switch), a reader that sees more darks than requests, and in the end an empty reservoir. The float switch acts through `ARM_SW` too.
  - **The dose count must use the gap between doses.** A dose is 200 or 201 `STEP` edges (spec §2.2's runt first step). A plain division
    stopped 12 of 150 healthy runs; counting by the gap stopped 0 of 400, and 0 of 130 requests placed round the arm edge.
- **Fix round 5 (2026-12-24): the motor cut-off, approved by the owner that day.** `Q203` (AO3400A) shorts `VREF` to GND when the MCU drives
  `MOTOR_CUT_MCU` (`U56.44`, PB5) HIGH; `R223` 100 kΩ holds its gate LOW otherwise (spec §4.2). 373 → 375 parts, no new part number, +€0.52, to **€642.69** priced.
  **The hardware is built (1f949d9). The firmware that uses it is Step 9u's and is not:** until then BL-46's first group stands as before.
  - **Pins:** `Q203` 1 `MOTOR_CUT_MCU`, 2 GND, 3 `VREF`; `R223` 1 `MOTOR_CUT_MCU`, 2 GND. No reference and no other net changed. ERC 0.
  - **Placed** inside the motor corner, on the GND `VREF` refers to (floorplan §7 item 15). `U209` and `C217` take the places Step 9q's routing gave them.
  - **No harm in health** (`hardware/spice/motor_cut.py`, `tests/test_spice_motor_cut.py`; nothing measured): the hot leakage lowers `VREF`, so the current, by at most
    1.0 % at 55 °C (the data sheet's row) and 2.1 % scaled to 66 °C; `Q203`'s capacitance is 0.11 % of `C91`'s. With the MCU in reset, all of a 110 mm gate track's 10 pF coupled to `PHASE_A_DIR`
    and as much again to a motor lead: the gate peaks at 0.32 V and `VREF` moves by 0.09 %. Ten times that coupling, the control, turns `Q203` on. `R223` stays 100 kΩ, with no capacitor.
  - **It works in simulation:** 0.68 A to at most 0.04 A a phase within 5 ms, over the coils, packs and op-amp offset; the peak on release is at most 1.18 A, as in an ordinary reversal.
  - **What it does not do:** help with the MCU dead; show its own silent failure (spec §12's item 7 tests each new board); stop anything before Step 9u's firmware exists.
  - **For Step 9u:** after a cut the rotor is free, so the box needs a `PRIME` before the next certified dose; and see `Q203`'s drain-to-gate row in BL-46.
- **Step 9v (2026-12-24): `SW10`, a `PURGE` button that stays in,** APEM IPR1SAD2, off the board and across `SW9` at its terminals (spec §7.3, §8, §9; part-selection §17). +€15.81, to **€658.50** priced.
  The exported netlist, the board file and the frozen placement are the same as at 1f949d9; ERC 0.
  - **It departs from `SW8`/`SW9` in one point:** the case and actuator are plastic, but the bezel and bushing are painted zinc, as `SW1`'s are metal. The contacts stand 1,000 V RMS from them.
- **Evidence:** `tests/test_stop_discard.py` on the placed netlist, with Step 9p's wiring as the failing control. ERC 0.
  Simulated and calculated, not measured: spec §12's rows carry the bench checks.

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-13)

- **The BOM change of +€42.11 is accepted** (the table above).
- **A stuck or shorted PRIME or PURGE lead runs the pump until the box is switched off. He accepts
  that risk.** There is no hardware time limit. The control is the daily checklist: watch the line
  while priming, and check both buttons when the box is switched on (spec §7.3, §11.3).
- **No sample connectors are agreed.** The makers' published dimensions are being searched for, and
  BL-31 stays open until they are found or he decides otherwise.
- **C1's second amendment is allowed (2026-12-13).** `ENCODER_Z`'s level may reach U33's `D` only
  through `U203`'s presets and GL's RC (`R212`/`C207`), where it can only withhold an honour (spec
  §6.1, the C1 rule). The C1 walk's second pass, with those parts as terminals, enforces the path.
- **The Step 9n cost is accepted (2026-12-13):** +€3.19 (encoder ESD, filters and shunt headers) and
  +€0.27 (GL's passives), for a total of **€440.95** plus the extra `SN74HC74DR` (the table under
  "Changes since sign-off, Step 9n Part 1").
- **`SN74HC74DR` supply (2026-12-13):** the line has been turnkey under NO SUBSTITUTION since the sign-off
  (BL-22); this answer, given the stock, keeps the tenth part (`U203`) on the same footing. A shortage, or a
  substitute PCBWay proposes, goes back to him. Stock that day: Newark 442, DigiKey 0; ten per board
  (`hardware/procurement-check.md` §9).

- **Mounting (Step 9n Part 2, 2026-12-13): option A**: a 2 mm aluminium plate on the ten floor posts, the board on six 6 mm standoffs (Keystone 24431), the pump on the same plate; the plate cut to a drawing this project provides (`hardware/juicer/plate.dxf`, `plate.step`).
- **Step 9n Part 2's +€60.12 (to €501.07 plus the extra SN74HC74DR): accepted.**
- **J4, J5 and J12 are soldered by PCBWay** (re-review 1, I-5): not fitted by hand. The assembly order accepts the difference between them (floorplan.md §2).
- **J12's seal (Step 9n Part 2 fix round 2, 2026-12-13): option (a).** J12's land moves 1.2 mm towards the wall, so J12 always seats first and its O-ring seals. The BNCs take metal shims of up to 2.4 mm. Done in fix round 3 (the section above).
- **Fix round 2's +€44.48 for the mounting hardware (2026-12-13): accepted**, giving **€545.55** plus the extra `SN74HC74DR`. The plate and bracket stay unpriced until they are quoted.
- **I-6, the insertion room (2026-12-13): the board goes from 140 to 138 mm deep.** The panel row and J12's 1.2 mm lead stay as they are. Done in fix round 5 (the section above): the cut is at the feedthrough edge.
- **Fix round 4's +€5.37 for the screws (2026-12-13): accepted**, giving **€550.92** plus the extra `SN74HC74DR`.

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-14)

Given to the controller on 2026-12-14, and carried into Step 9o's brief.

1. **Mounting case A.** The box sits outside the booth, at the juice passthrough.
2. **All three signals go on fiber:** the reward in, the witness out, and the status line.
3. **One interface everywhere.** The Touchtrain kiosk is fiber too. The BNCs, the M8 and the
   ISO7710 come off, and there is no BNC variant.
4. **The mount is insulated**: nylon standoffs or a plastic bracket. An install check confirms open
   circuit from the enclosure to earth. *(Fix round 1, review I-5: a filled juice line joins the
   box to the booth through a few MΩ, so the check is specified with the line dry or the box's
   union disconnected, no animal present, and a low test voltage; spec §7.2, §12. The owner is
   asked to confirm that form.)*
5. **"Why 4 fiber lines. Surely 1 is enough."** The owner's remark on Part A's early plan, which
   had proposed a fourth fiber for a "ready" line. **Source:** relayed verbatim by the controller to
   the Step 9o implementer on 2026-12-14, during Part A; recorded here because the review (M-7)
   found it in no repository record. It is the reason the fourth fiber was rejected
   (`docs/fiber-interface-draft.md` §8, §9: "ready" comes from the witness). The question of one
   fiber against three is answered in the draft's §8 and stays open for the owner (two is
   possible only by dropping the status line).
6. **Unchanged:**
   - Boxer 9QX, the 300 ms dose, the HQ011EMS and the 175 × 138 outline;
   - GL, and mounting plate option A;
   - PCBWay turnkey, 5 boards with 1 assembled.

**Not yet answered:** the welfare review (`docs/fiber-welfare-review.md`, unsigned). The cost was
answered on 2026-12-16 (below). The technical questions were settled by the controller (ruling
R-L95), not by the owner: "Changes since sign-off", fix round 2, above.

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-16)

Given through the controller's question dialog on 2026-12-16, and relayed to the Step 9o
implementer.

1. **The Step 9o cost.** His answer, verbatim: "accept, but look for a different nut or alternative port first, that seems excessively expensive (unless it includes nuts for more than one device)".
   - **Recorded as:** the cost is accepted at **€732.20 priced** (the HFBR-4411Z kit from Farnell,
     €104.66; €754.16 on the DigiKey basis). Spec §13 records it.
   - **The nut stays open.** A separate task looks for a cheaper nut or another port; its result
     comes as a later change. The kit is 100 nuts and 100 washers, so one kit serves about 33 boxes
     at three ports each.
   - *(Followed the same day by the controller's ruling R-L96, not an owner answer: three C&K
     472706201 nuts replace the kit, €629.79 priced, €102.41 under the accepted figure. "Changes
     since sign-off", above.)*

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-19)

Given to the controller on 2026-12-19 and carried into Step 9p's brief (`step-9p-brief.md`, "Already
decided"), verbatim:

1. **BL-45:** "Design the hold". Done in Step 9p (above); three behaviours waited on his confirmation
   (given: answer 8, second set).
2. **BL-44:** "Keep Broadcom's 8.0". The brief's gloss: trust the cut-out and skip the scrap test. The
   controller's ruling R-L102 drops M12 and adds the file-to-8.8 fallback.
3. **BL-43:** "PCBWay, with our fixture". The brief's gloss: PCBWay solders the ports against a seating
   fixture that the lab supplies. Whether the lab cuts it and ships it, or PCBWay makes it from the drawing on
   the same order, was not yet his answer (Step 9p's open question; answered: answer 10, second set).
4. **"Accept and push"**, given for the cost and the push together: the €669.79 of Step 9o Part B's figure
   accepted, and 9e935a2 pushed (progress record, 2026-12-19). Step 9p brings the cost to €641.50.

**Through wl-xcon's question dialog, 2026-12-19.** Source: the controller's relay to the Step 9p
implementer of wl-xcon's dialog record; this repository has not read that record itself, so the words below
are the relay's.

5. **"Both A and B"**: the juicer's stall hold (A), and the sync box reporting to wl-xcon both a witness
   that stays dark and a sync board that cannot send rewards (B). Two layers he has decided on. B is wl-sync's
   and wl-xcon's to build. Recorded in the draft's §6 and §12 and the welfare review.
6. **"Show apart, err to safety"**, for uncertain doses (requested, never witnessed): a host shows them as a
   separate "uncertain" amount; counts them as given when checking any upper limit and as not given when
   checking the minimum; staff settle them with the reservoir reading in mL. Recorded in the draft's §9, beside
   rule 4, and in the welfare review.

7. **The welfare review: signed.** "Signed by the PI (Jake Westerberg), 2026-12-19: 'Sign as written'. Given in
   wl-xcon's dialog on the text at 9e935a2, and confirmed for recording in wl-juicer's dialog the same day."
   (Source: the controller's relay of that confirmation.) Recorded in `docs/fiber-welfare-review.md`'s signature
   block. Step 9p changed the review after that text; each change is marked in place and listed under the
   signature for him to re-confirm (re-confirmed: answer 8, second set).

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-19, second set)

Given in the controller's question dialog on 2026-12-19, after Step 9p was merged (`5fd58f7`), and
relayed to the implementer verbatim. Source: the controller's relay.

8. **"Confirm"**, on the changed button behaviour (a `PRIME` or `PURGE` pressed mid-dose ends that dose at the
   press, every time, and one `PRIME` recovers; ruling R-L103) and on Step 9p's changes listed under his
   welfare-review signature. **The welfare review's "Changes since the signature" are re-confirmed**
   (`docs/fiber-welfare-review.md`; the per-row change marks stay). With answer 1, **BL-45 closes**: the
   hold's three behaviours are confirmed.
9. **"Shorten the watchdog"**, for the `PURGE` residual (Step 9p fix round 1, re-review 1 N-1): firmware plan
   Task 13 rule 1 becomes **RL 66 at PR = 3**, so the gate is never unread for more than 74.71 ms at the
   slowest LSI, under the residual's 76.3 ms floor; the fastest-LSI timeout becomes 63.03 ms, against a
   43.71 ms longest kick-to-kick. **Built by ruling R-L104:** `firmware/platform/g030/iwdg.c` programs RL 66, so
   the residual is **closed in firmware.** The spec §12 watchdog rows carry the new figures; the image's
   gate-sample-to-kick bound is 0.91 ms, under 3.59 ms. Rule 2's cushion is 1.44× (1.5× cannot hold under
   the 76.3 ms floor); **ruling R-L105 accepts it: breaking rule 2 only resets the MCU (outputs safe, disarmed), no PR/RL reaches 1.5× with rule 1 under 76.3 ms, and 19.3 ms are spare**. The 1.5× stays for the mount at boot.
10. **"PCBWay machines it"**, for the fixture SF1 (answer 3's open part): PCBWay's CNC service makes it from
    `fixture.step` on the same order as the boards, uses it, and returns it with the boards. Unpriced until
    quoted; the owner sees the quote before the order is paid. *That last step is process, not his answer:
    it is the route as the controller's question stated it in its option text ("You'll see the quote before
    paying").* The assembly remarks and the BOM's tooling line say so.
11. **"Firmware inference (i)"**, for telling a stall apart on the status line: a new reason, `stall`, inferred
    by the firmware. No hardware change. *The rule is the planned implementation of his option, not his words*
    (revised by ruling R-L106, the scoped review's I-1): `stall` in place of `gate` when `STEP_TAP` has had no
    edge since the gate's closure began and the closure is at least 10 ms old, so a `PURGE` whose own park
    latches the stall stays `gate`; the first form (silent for the last 10 ms only) would have named it
    `stall`. **A status-line contract change, planned** for the firmware with a policy-generation
    bump (1 → 2; 2 → 3 since Step 9t took 2); not built. The rule and its failure modes are the fiber draft's §12 item 8, and the
    contract is `docs/wl-xcon-interface-note.md` §6.

**Dated, for the record: "Accept and push" (2026-12-19)** is answer 4 of the first set above: the €669.79 of
Step 9o Part B accepted, and `9e935a2` pushed.

**Also of 2026-12-19, recorded as other repositories' decisions, not his answers here:** wl-sync's owner ends
the status fiber on the sync box's CM5 (a GPIO19 PIO UART behind an SN74LVC541A on +3V3, `R321` 2.2 kΩ 1 % to
+3V3, `U99`, the MCP2221A, removed; final: wl-sync's review closed 2026-12-19, dark ≥ 2.58 V at the draft's corner and ≥ 2.67 V at their board's, both tested; their commit local); wl-touchtrain's owner's R77 and R78 (wl-touchtrain `feab07b`). The draft's §11 and §12.

### Owner's answers since the sign-off (Jake Westerberg, 2026-12-24)

Given through the controller's question dialog on 2026-12-24, and relayed to the Step 9t implementer.

1. **The motor cut-off: "Add it (Recommended)".** The question gave its cost as about €0.52 and the total as about €642.69, up from €641.50, and said that it needs the
   safety software, does not help if the processor itself fails, and is tested on each new board because its own failure shows nowhere. The computed total is the same.
2. **A time limit on `PRIME` and `PURGE` in software: "Yes, with a generous limit (Recommended)".** This changes the answer of 2026-12-13 (a stuck or shorted lead runs the pump until the box
   is switched off; no limit). The daily checklist stays.
   **The time, asked separately the same day: "2 minutes is fine".** So 81 000 steps, 120 s, 20.25 mL. The figures are calculated, not measured on a pump. The firmware is Step 9u's, not merged here.
3. **A one-press `PURGE`: "Add a button that stays in (Recommended)".** The owner had asked for "a button that runs for 2 min to do a 1 button purge in addition to the hold". The question said: `PURGE` only,
   a second panel button wired alongside, running until the 2-minute limit or a second press, with no change to the board. It named no price. Built as `SW10` (Step 9v, below).

### Owner sign-off (Jake Westerberg, 2026-12-08)

Given through the session's question dialog, after reading the carried rows' summaries. It
is recorded here because Task 12 is gated on it.

- **Signed off.** Task 12 (placement) may start.
- **BL-24.** The agent's confirmation of DS12991 Rev 6 is accepted: Table 12's FT pins,
  Table 18's FT_xx maximum and Table 21's 3.6 V ceiling (procurement-check §6).
- **BL-22.** **All turnkey.** PCBWay sources every assembled line by MPN. This includes the
  seven lines at zero DigiKey stock, U56, the nine SN74HC74DR and the four BAT54,215. The
  recommendation to consign those was **not** taken. The 18 NO SUBSTITUTION lines in the
  upload are the guard. If PCBWay's quote proposes a substitute or an unworkable lead time
  for any of them, that goes back to the owner; it is not accepted at order time.
- **BL-23.** **The cost is accepted.** The base build is at least about €556–651, against
  §13's former €320–420. Spec §13 records the decision.
- **BL-17.** **Accepted as a two-fault case.** F1 tripped and +5V_ABD_PRE shorted together
  could take ADJ to about −8.4 V, beyond TI's −7 V. Not handled.
- **BL-37.** **R13 moves to a 1206 high-voltage 1 MΩ part at layout (Task 12).** The BOM line
  changes then, and its line in this lock is re-checked.
- **Every other carried row stays carried,** with the owner each row names.

### Carried forward to the board (not sign-off rows)

These cannot close before copper or a built board exists. They are listed so that nobody
reads the BOM lock as having closed them.

- **§12 bench rows this lock depends on.**
  - "Plate short with the other pack powering" and "Pack A's takeover after a plate short,
    LTC4414": the LTC4414's gate turn-off and the VBAT dip.
  - "Two packs sharing, LTC4414".
  - "Thermal, lid closed": the hot soak, which also measures BL-07's bound.
  - J5B timing: J_edge + r_rec ≤ 0.6 ms, met by design and confirmed at bring-up on the real
    recorder (§2.3). It needs a `wl-sync` software change to log GPIO18, which they have not
    written.
  - The first build's "unfitted, bypassed build" row.
- **RM-1, parked.** `tests/test_mass_session.py:426`, `:522` and `:537` label tests "m-4.", a
  label that resolves only in a gitignored file. Rename it when that file is next touched. Not
  touched here. (The first text cited `:497,:512`, copied from the ledger: the drift the next
  item exists to remove.)
- **The stale line-citation pass** (R-L59 N-5, parked). About one in four `gen_juicer_*.py:<line>`
  citations is stale; `wl.yaml`'s `next` schedules a pass replacing them with symbol names
  before layout.
- **wl-xcon adopts `packs=`'s 3.00 V no-pack threshold** (ruling R-L76), which `wl.yaml`'s
  `next` still lists. It is wl-xcon's change, not this board's.
- **Re-pin `8a0cdeb` when `wl-sync` rev B merges** (BL-03 lists the seven places).
- **Step 9n Part 2's placement** (Step 9n Part 1 re-review, N2 and N4): keep `J201`'s and `J202`'s in-line
  shunt parking sites (beyond pin 1) clear of other parts — on the draft, `J201`'s is beside `R20` and `J202`'s over `U201` — and re-measure
  `floorplan.md`'s millimetre figures, which date from 09d066e.
- **`U203` (GL's latch) in Step 9n Part 2's placement** (Part 1b review, M-8). The draft puts it at (41, 121.5),
  by NEAR's `U49`, and `U201` at (171, 77), so `L_R_N` and `L_F_N` cross the board. Timing does not care (µs of
  margin) and noise on `A`/`B` cannot clear L, but place `U203` beside `U201`/`U7` (with `R212`, `C207` by
  `U7`), or keep it by `U49` deliberately and say why.
- **The EMC rules that need a PCB** (spec §7.5; pass 1 above).
  - Task 12's layout run must exercise: GP-005, DC-001/2/3, IO-001/2, CK-001/2/3, ES-001/002,
    VS-001, BE-002/003, TH-002 (no ferrite within 10 mm of the pass devices) and PD-001/003.
  - TH-001 is closed by the BOM (BL-34).

### Carried forward to the board: where each stands after Step 9n Part 2 (2026-12-13)

The list above, item by item, on the placement Part 2 froze:

- **§12 bench rows.** Unchanged: each needs a built board. The box is now chosen, so "Thermal, lid closed" runs in
  the HQ011EMS; the board top is 17.61 mm above the floor and the heatsinks' tips 55.7, of 95 (floorplan.md §1).
- **RM-1.** Still parked; `tests/test_mass_session.py` was not touched.
- **The stale line-citation pass.** Not done here; it stays in `wl.yaml`'s `next`. Part 2 added no
  `gen_juicer_*.py:<line>` citation.
- **wl-xcon and `packs=`'s 3.00 V threshold.** wl-xcon's change, not this board's; untouched.
- **Re-pin `8a0cdeb` when wl-sync rev B merges.** Untouched; the board does not depend on it.
- **Part 2's placement (Part 1 re-review N2, N4).** **Done.** J201's and J202's parking sites, beyond pin 1, are kept
  clear by the placer, drawn on the silkscreen and tested (`shunt_parking_sites`); every millimetre figure in
  floorplan.md is re-measured on this placement.
- **U203 (Part 1b review M-8).** **Done: beside U201**, the reviewer's first option, at (150.1, 109.4) against U201
  at (145.0, 96.2). L_R_N and L_F_N are 13.0 and 16.1 mm as minimum trees; its four encoder inputs are the nets
  J201 and J202 already bring there. R212 and C207 stay at U7's pin 9 (floorplan.md §6.9).
- **The EMC rules that need a PCB.** `analyze_emc.py` was run on this placement: 18 findings, risk score 65.5
  (floorplan.md §9). Of the list: GP-005 (two domains, by design), DC-001 (U2's C12 at 4.38 mm, inside the
  5 mm the tests hold; U9 a false positive), VS-001 (no vias yet) and the IO rows evaluated. TH-002 by
  measurement: FB1 and FB2, the only ferrites, are 131.6 and 119.0 mm from the nearest pass device or heatsink.
  DC-002, DC-003, CK-001…003, BE-002/003, IO-001's filtering on the BNCs, ES-001/002 and PD-001/003 cannot be
  judged before routing, or the analyzer did not evaluate them; the placement tests hold ES-001 for every clamp
  and BE-003's cable side. They stay carried to the routed pass (Step 5).

