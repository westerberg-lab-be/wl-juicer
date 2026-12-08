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

- The BOM is `hardware/juicer/juicer-bom.csv` (114 lines). PCBWay's turnkey upload is
  `juicer-bom-pcbway.csv` (the 94 assembled lines).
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

### Open questions: one row per question

**Status key.**

- **Closed**: answered, with the citation.
- **Carried**: the owner decides at sign-off, or it cannot close before a board or a part
  exists.

Rows BL-03 to BL-07 are plan Task 11 Step 3's five questions, in its order.

| Row | Question | Status | Basis |
|---|---|---|---|
| BL-01 | C1, C2, C84, C87 (22 µF 25 V X7R 1210, GRM32ER71E226ME15K): capacitance retained at 8.4 V | **Carried** | The schematic says ~85 %, from general X7R-1210 data, not this MPN's curve (Task 5 concern 2). Read Murata's DC-bias curve for this MPN. Bulk on VBAT is not timing-critical |
| BL-02 | D1, the sensor-rail TVS (Nexperia PTVS5V0Z1USK) | **Carried** | Every orderable code is Discontinued or Obsolete at DigiKey. PCBWay cannot source it. Choose a part against the ABD05's absolute maximum (PTVS5V0S1UR,115 needs a SOD-123W land), or leave D1 unfitted while the slot is empty (§6.4) |
| BL-03 | Step 3 Q1: did `wl-sync` accept J5B? | **Carried** | Yes, by their own documents: ruling 93 (line 107 of their routing rulings), on `wl-sync` branch `breakout-rev-b`, re-read 2026-12-08. That branch is local and **not merged to their `main`** (8a0cdeb is not an ancestor of `main`; the branch head is now 9904921). Rev B is not built. Spec §2.3 records the same. It gates only which connector the witness lands on (ledger, Task 0→12), not this board |
| BL-04 | Step 3 Q2: pump head µL/rev from the vendor's datasheet | **Carried** | No head is chosen, so there is no datasheet to read. The motor is locked (NEMA11-13-01D-AMT112S). §12's gravimetric rows measure delivered volume regardless. The head must mount on a NEMA 11 5 mm shaft |
| BL-05 | Step 3 Q3: motor τ against the step period | **Closed** | τ = L/R = 3.08 mH / 5.6 Ω = **0.55 ms** against a **1 ms** step at 1000 steps/s (spec §5.1; part-selection §3.1). The current reaches its setpoint in 0.33–0.49 ms off 6.4–8.4 V (spec §5 table). §12's "Hold transition, measured" row confirms it on the board |
| BL-06 | Step 3 Q4: ABD05 fitted, or the slot empty? | **Closed** | Slot empty for the first build: J8 fitted, no sensor bought, dummy block in the line, bypass link J10 set (Jake, 2026-12-05; spec §6.4). The BOM carries J8 and the shunt, and no ABD05 |
| BL-07 | Step 3 Q5: heatsink transient thermal impedance against 11 W for 200 ms | **Closed, by bound** | The question is superseded. 11 W is the box's total during a dose, motor I²R included (spec §5: 8.6–11.3 W). Each pass device dissipates at most **3.1 W** during a dose and **2.2 W** at hold. Since Step 9e (R-L55d) each heatsink is sized for **2.9 W continuous**: Boyd 531002B02500G, 13.4 °C/W, on Sil-Pad 900S. Z_th(200 ms) ≤ R_th, so the worst case is 3.1 W × 20.31 K/W = 63 K, Ta_inside ≤ 62 °C for Tj ≤ 125 °C. §12's "Thermal, lid closed" row measures it |
| BL-08 | TLP291(SE data sheet re-read for U6/U9 (R-L66) | **Closed** | part-selection §13.2, against TLP291(SE Rev.3.0, 2026-09-30: every guaranteed figure the rulings rely on is unchanged. That section's heading still reads "OPEN"; its result closes it. The BOM orders TLP291(GB,SE |
| BL-09 | Charger: boost topology (Task 5 concern 4); backfeed into VBUS_RAW (Task 5 minor) | **Closed** | There has been no charger on the board since Step 9e (R-L55(c); spec §5, §7.3): packs are charged off the box. `VBUS_RAW` does not exist in `juicer.net` |
| BL-10 | Task 5d's false-"liquid" exposure until firmware goal 7 (ledger: "record as a BOM-lock blocker") | **Carried** | It cannot arise on the first build: the sensor is not fitted and the bypass is set (BL-06). It returns the day an ABD05 is fitted. The owner accepts it, or makes goal 7 a condition of fitting |
| BL-11 | J8's crimp range against the ABD05 pigtail (Task 5c fix round 3) | **Closed for this build** | J8 stays empty (BL-06). It reopens with the sensor, together with §12's three ABD05 build rows |
| BL-12 | AMT encoder resolution: the AMT11 series sheet defaults to 2048 PPR; the spec uses 400 | **Closed** | The motor assembly's own drawing: Same Sky NEMA11-AMT112S rev 1.03 p.2, note 1, "Default resolution set to 400 PPR". §12's bench self-test turns the shaft and counts |
| BL-13 | Keystone catalogue M65 p.56 and ST RM0454 are cited but not in the repo (Step 9j review minor) | **Closed** | Vendor documents are not committed; the repo is public. Each citation names its revision and page (RM0454 Rev 5 at part-selection.md:668; Keystone at gen_juicer_sensors.py:1168). TP1/TP2 are Keystone 5000/5001, Active at DigiKey |
| BL-14 | Conductive lid gasket: profile and length | **Carried** | Parker Chomerics 77-12-3648-02400 is on the BOM (fabric over foam; spec §7.5). Profile and cut length follow the enclosure, which is not chosen |
| BL-15 | Stainless barb unions and bonding tabs (spec §7.2) | **Carried** | On the BOM as 2 × "no MPN yet". No SKU, because McMaster's catalogue cannot be read by script (part-selection §5.5). The bonding tab is the union's ring-lug strap, sized by the enclosure drawing |
| BL-16 | Reservoir float switch (spec §6.3; J9) | **Carried** | J9's header is on the BOM; the switch is not chosen (§13: ~€4). It must be a normally-closed or normally-open dry contact, matching the firmware's polarity |
| BL-17 | Task 5b's two-faults-deep ADJ edge case (recorded, not handled) | **Carried** | Accept it or not; the owner decides. The ledger records it as a concern, with no ruling |
| BL-18 | Schematic values SN74HC08N, SN74HC32N, SN74HC27N, SN74HC20N, SN74HC157N carry TI's DIP code on SOIC footprints | **Closed** | The BOM orders the SOIC "DR" parts, and every line lists the schematic value it covers. This is a deviation from the values, not a different part. Renaming the values would churn five sheets for no electrical change |
| BL-19 | F1's value reads "MPN BOM-locked later" | **Closed** | Bel Fuse 0ZCJ0016FF2E (160 mA hold, 48 V max, 1206), one of the ledger's named candidates. The BOM is where the MPN lives |
| BL-20 | Harness crimp contacts (SVH-21T-P1.1, SXH-001T-P0.6, SPH-002T-P0.5S) and JST's crimp tools | **Carried** | DigiKey sells these contacts on reels only (MOQ 4,500–8,000). Buy cut strips elsewhere, or use lab stock. Neither the contacts nor the tools are in §13 |
| BL-21 | PCBWay assembly | **Carried** | PCBWay quotes by hand. No quote was requested (the dispatch forbids submitting). The assembly fee, and PCBWay's own part prices and attrition, are not in §13 |
| BL-22 | Stock on the order day | **Carried** | DigiKey reported no stock figure for six Active parts (procurement-check §2). SN74HC74DR is Newark-only. Re-check everything the day the order goes in |
| BL-23 | Cost against spec §13 | **Carried** | €378.78 is priced today. With §13's own figures for what is still unpriced, the base build is at least about €553–648, before the pump head, the charger, the fluid parts and PCBWay's fee. §13's base is €320–420. The figures are presented, not absorbed: the signer decides (procurement-check §5) |
| BL-24 | DS12991 Rev 6: Table 12 FT for the seven pins, Table 18's FT_xx maximum, Table 21's 3.6 V ceiling | **Carried** | An agent confirmed all three against Rev 6 (procurement-check §6, with pages and the file's SHA-256). A person signs it off. The brief's pin list is stale (Task 9c, firmware Task 8); the facts hold for the pins in use now |
| BL-25 | Motor header (XH-4, J7) next to the ABD05 header (XH-5, J8): mis-mating risk | **Closed → Task 12** | Low: the housings differ in width, and J8 is empty on the first build. Task 12 places J7 and J8 apart and labels both on silkscreen |
| BL-26 | TO-220 mounting screws and nuts for the two heatsinks (HS1, HS2; Q12, Q19) | **Carried** | Not on the BOM. The size follows the heatsink's hole and the #4 shoulder washer (Keystone 3049, on the BOM). Choose them with the enclosure hardware |
| BL-27 | SW1 shorting VCELL to GND | **Closed** | Fixed in this task (above); `test_sw1s_common_is_the_parts_common` |
| BL-28 | On-board parts with no footprint | **Closed** | Fixed in this task (above); `juicer_footprint_lock.py`, `test_bom.py` |
| BL-29 | part-selection.md:482,498, IRLZ44N C_iss "max" | **Closed** | Corrected to "typ". The table's typ/max column was re-read against all three makers' sheets, and every capacitance is typical: Vishay 91015 Rev. D; Infineon IRF520NPbF and IRLZ44NPbF Rev. 2.1 (part-selection §6) |
| BL-30 | PumpMotor_4W_Keyed and Encoder_5W_Keyed rebuilt from real drawings | **Closed** | Now JST XH-4 and PH-5 lands. Their pads are asserted equal to KiCad's stock B4B-XH-A and B5B-PH-K at generation. Sources: Same Sky NEMA11-AMT112S rev 1.03 p.5 (26 AWG leads); AMT-17C-1-036, FI-W17S at the encoder end. `tests/test_footprint.py` (courtyards) re-run |
| BL-31 | Amphenol RF 112404 for both BNCs | **Closed** | J4 and J5 are 112404 (part-selection; `test_the_rulings_parts`). Active, DigiKey ACX1051-ND |
| BL-32 | Y1's load capacitors | **Closed** | 27 pF C0G: ABL-4.096MHZ-B2's CL = 18 pF = 27/2 + ~4.5 pF stray. The board measures the frequency at bring-up |
| BL-33 | C3, 100 nF C0G 50 V | **Closed** | 1206, GRM31C5C1H104JA01L (no 0603 part exists at DigiKey) |
| BL-34 | TH-001: bulk MLCC on VBAT rated ≥ 25 V | **Closed** | Every capacitor on VBAT, VCELL, PACK_A/B, LDO3_IN and their sense taps, read off `juicer.net`, is 25 V or more: GRM32ER71E 25 V, GRM21BR61E 25 V, GCM188R71H 50 V, GRM31C5C1H 50 V |

**15 rows are carried to sign-off:** BL-01, -02, -03, -04, -10, -14, -15, -16, -17, -20, -21,
-22, -23, -24 and -26. Nineteen are closed, BL-25 into Task 12.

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
- **RM-1, parked.** `tests/test_mass_session.py:497,:512` label tests "m-4.", a label that
  resolves only in a gitignored file. Rename it when that file is next touched. Not touched
  here.
- **The EMC rules that need a PCB** (spec §7.5; pass 1 above).
  - Task 12's layout run must exercise: GP-005, DC-001/2/3, IO-001/2, CK-001/2/3, ES-001/002,
    VS-001, BE-002/003, TH-002 (no ferrite within 10 mm of the pass devices) and PD-001/003.
  - TH-001 is closed by the BOM (BL-34).
