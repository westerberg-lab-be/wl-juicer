# wl-juicer design review

Plan Task 11 adds the open-question rows. This first section is plan Task 10 Step 4.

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
