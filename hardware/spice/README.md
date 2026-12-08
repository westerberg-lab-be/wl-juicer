# SPICE testbenches

Hand-written, not generated. The `kicad-happy:spice` skill auto-generates testbenches from the
schematic analyzer's subcircuit detections, but it lists **"regulator control loop stability"**
among the things it explicitly does not simulate — behavioural models cover DC feedback only. That
is the one question that mattered most here, so these two testbenches were written directly
against its simulator backend (ngspice 47).

| File | Answers |
|---|---|
| `current_source_loop.cir` | Does the linear phase current source oscillate? (design spec §5.3) |
| `vbat_pdn.cir` | How far does `VBAT` sag under a dose, and does the `+5V` LDO survive it? (§5.4) |
| `abd_rail_loop.cir` | Is U3 stable with its divider sensing `+5V_ABD` after the polyfuse F1? (Task 5c) |
| `abd_rail_startup.cir` | Does `+5V_ABD` overshoot at start-up, or at every per-dose `QUIET` restart? (Task 5c) Does Q3's gate drive turn it off and on, and at what inrush? (Task 5d) |
| `hold_ramp.cir` | Step 9e: the 50 % hold on `VREF` -- hold level, how slowly it ramps down, and how fast a dose gets full current back, at both 2N7002 threshold corners |
| `tps7a4501_fig34.cir` | Does the generic LDO model still reproduce TI's Figure 34? (calibration) |
| `tps7a4501_generic.lib` | The **generic** behavioural LDO the three benches above use — not TI's model |
| `abd_rail_check.py` | Judges all three outputs; exits non-zero on any failed check |
| `bnc_loops.py` | Step 9f: do the two BNC loops work in a floating, battery-only box? Writes and runs its own benches, before and after ruling R-L60, with the TVSs of R-L62 and a worst case at VCE(sat)'s 0.3 V guarantee (cases W1-W5, against wl-sync's 0.8 V V_IL less a 0.15 V guard band). Step 9h: the witness LOW aged ten years at 66 C (W6, Y; Toshiba's Dt 0.5), which sets the 10 kOhm pull-up floor (ruling R-L65), and the kiosk's bounded drive with R17/R18 at 1 %, >= 0.61 mA (I_kiosk_bounded, R-L66). Exits non-zero if the fixed loops miss a check (`tests/test_spice_bnc_loops.py`). Its `SHEET` values are checked against the netlist by `tests/test_isolation_boundary.py`, and its designators come from `hardware/gen/bnc_designators.py` (`tests/test_bnc_designators.py`) |
| `power_path.py` | Step 9g (rulings R-L63, R-L67): the battery power path, BEFORE (Step 9e sheet), AFTER (SiRA01DP, 1 kΩ gate resistors) and REJECTED (round 0's SiR167DP, which must latch). Q1's soft-start inrush and switch-off time, hot-plug, a pack seated with SW1 off, a plate short swept over lead inductance (10 nH-2 uH) and LTC4412HV corners with and without its GATE junction, every FET's junction temperature from Vishay's RC networks at 66 C, high-into-low hot-plug, hot removal and the dose-end reverse transient; exits non-zero if an AFTER check fails or a BEFORE defect or REJECTED latch is missing (`tests/test_spice_power_path.py`). `--compare` runs the FET comparison of ruling R-L67 (3). `--round2` (Step 9g round 2, R-L67 (5)) runs the plate short, latch and switch-on cases on **ADI's own encrypted LTC4412, LTC4414 and LTC4416 models in LTspice** (`CONTROLLERS`; `tests/test_ltspice_power_path.py`, which skips without LTspice), beside the behavioural model under ngspice; `characterise()` first checks each ADI model against its own data sheet's tG(OFF)/tG(ON) test conditions and probes what it does below its operating range. Its `SHEET` values are checked against the netlist by `tests/test_power_path.py`. **Step 9m (ruling R-L75):** the sheet's controller is now the LTC4414, so `CONTROLLER`, the default of `netlist()` and `run()`, is ADI's LTC4414 model (LTspice); the Step 9g bench (`CASES`, `BEFORE_CASES`, `REJECTED_CASES`, `--compare`, the `r2_behavioural` rows) keeps the behavioural LTC4412HV it ran, named as `STEP9G_CONTROLLER`, and every one of its netlists is unchanged byte for byte |
| LTspice (round 2) | LTspice 26 for macOS is the Windows program in a CrossOver bottle: `power_path.py` runs it from the bottle's own wine, `-b`, and reads the waveform from the `.raw` (`read_raw()`, `raw_measures()`). Two LTspice quirks shape the runner, both in `_run_ltspice()`'s docstring: the transient cannot find this bench's operating point, so a `.op` run writes it with `.savebias` and the transient loads it; and with ADI's models the transient's timestep collapses (sub-mA ringing between the Vishay FETs and the bulk) at random in its first ~20 ns, and deterministically where pack A's controller starts turning its FET on after a plate short: ~101 µs after it with the LTC4412, and with the LTC4414/LTC4416 15–140 µs after it, as VCELL falls through ~6 V, before pack A takes over. So a watchdog stops a run that stops advancing, retries it at other maximum steps and keeps the attempt that got furthest. **Two coverage rules, for two claims.** `_covered()` (LTC4412 rows, `ABORTED`): the run reached the event plus 80 µs (95 µs for the high-into-low hot-plug, 30 ms for switch-on, 25 ms for dose-end), or it stopped recovered, pack A carrying the box. `turn_off()` (LTC4414/LTC4416 rows, `TURNED_OFF`, ruling R-L74): the shorted pack's FET current fell below 0.1 A and its VGS stayed above −1.5 V for ≥ 5 µs before the run stopped; VCELL's minimum is over the whole window to that point. Those rows claim the turn-off, never the takeover (`SIM_END`, `COMPLETE`, `OFF_HOLD_US`) |
| `vishay_sira01dp.lib`, `vishay_sir167dp.lib`, `vishay_si4435ddy.lib` | Vishay's own PSpice models, adapted for ngspice by syntax (and, in the SiRA01DP's, one immaterial value: its body diode's M = 1 -> 0.999, which ngspice requires); headers give source, SHA-256 and the edits |
| `vishay_sira01dp_zth.lib`, `vishay_sir167dp_zth.lib` | Vishay's own junction-temperature RC networks (from the same zips), values unchanged; each driven by the FET's dissipation |
| `proxy_sir1309dp.lib` | **Not a maker's model**: the SiR167DP's scaled to the SiR1309DP's data sheet (Vishay publishes none), used only to rank that part in `power_path.py --compare` |
| `ltc4412hv_behavioural.lib` | A **behavioural** LTC4412HV written from ADI's data sheet -- not ADI's model, which is encrypted and runs only in LTspice (round 2 runs that one too, through `CONTROLLERS`). The sheet's controller until Step 9m; the Step 9g bench still runs it |

## Re-run against the real MOSFET — done at Task 8 Step 2b

`current_source_loop.cir` now carries the **real** Vishay IRF510PBF `C_gs`/`C_gd`, read off
the vendor's own Fig. 5 ("Typical Capacitance vs. Drain-to-Source Voltage") **at the real
in-circuit V_DS** (4.43 V at the committed default `VBAT=8.4`, confirmed by this file's own
`op` analysis printing `v(d)-v(s)`) rather than the 25 V headline table or the placeholder
`C_iss=500p`/`C_rss=50p` this file used before Task 1 selected a part. Full reading method
and the empty-battery (`VBAT=6.4`, `V_DS=2.43V`) cross-check are in
`hardware/part-selection.md` §6.1.

**Finding: `C_c` does not move much either.** `C_c=470p` still gives ≥ 60° at both battery
corners (61.9° at 8.4 V, 61.6° at 6.4 V) — matching spec §5.3's own quoted 5.4 kHz/61.8°/558 µs
almost exactly, confirming that result already used realistic figures. Sweeping `C_gd` from
10–56 pF at fixed `C_c` moved the margin under 1.5°: **this loop's margin is governed by
`R_fb`/`C_c` and the coil's own impedance, not by MOSFET selection among reasonable
low-`C_rss` parts** — a lower-`C_rss` part than IRF510 would not have bought the margin
back. **No `C_c` achieves both ≥ 60° phase margin and < 300 µs settling simultaneously**
with `R_fb` fixed at 10 kΩ (they trade off directly and monotonically through `C_c`); the
design keeps 470 pF and accepts the margin side, per spec §5.3's own resolution.

## Reading the result

```bash
ngspice -b current_source_loop.cir && python3 loop_margin.py
```

```
crossover        5.37 kHz
phase margin     61.9 deg
settling ~3/fc    559 us  (step period is 1000 us)
```

`loop_margin.py` exits non-zero below 60 degrees, so it works as a gate rather than as a number to
eyeball. **Confirm it can fail** before trusting it — set `CC=0.001p` (removing the compensation)
and re-run; it should report **-30.7 deg** (real `C_gs`/`C_gd`; the file's older placeholder
capacitances gave -50.1 deg — both clearly negative, which is what this control checks) and exit 1.
A stability check that passes at every value is not checking anything.

Loop gain is `T = v(s)/v(sbrk)`. `T` starts near 180 degrees because the op-amp inverts, and lags
as frequency rises; the loop is unstable when the phase reaches zero with `|T|` still above unity.
`VBAT` should be checked at both 8.4 V and 6.4 V (edit `.param VBAT=` and, per Task 8 Step 2b, the
matching `Cgs`/`Cgd` corner — see `hardware/part-selection.md` §6.1 for both); the compensated loop
proved insensitive to it (61.9 vs 61.6 degrees).

## U3 and the polyfuse inside its loop — Task 5c

Option A (Jake, 2026-11-07) moves U3's divider top (R9) to `+5V_ABD`, on the load side of F1, so
the sensor's own feed is what U3 regulates at DC. The feed-forward cap C14 stays at U3's own OUT
pin, and at 1 µF it doubles as a soft start (`R9·C14` = 3.4 ms). Two things can go wrong with
sensing after a resistor, and each has a bench:

```bash
ngspice -b tps7a4501_fig34.cir && ngspice -b abd_rail_loop.cir \
  && ngspice -b abd_rail_startup.cir && python3 abd_rail_check.py
```

- **Stability.** F1 × C19 is a pole at 1.9–26 kHz. If the AC loop closed through it, the phase
  margin would collapse.
  - This model, at the calibrated point: **+28.2 / +20.6 / +7.3 / −3.8°** at R_F1 0.6 / 1 / 3 /
    8.5 Ω, and down to **−20.9°** at twice the crossover (C17 22 µF since Task 11 fix round 1;
    +25.4 / +18.9 / +7.9 / −0.7° and −18.3° at 10 µF). The margins are **signed**: negative is
    unstable.
  - Even an ideal-integrator loop would get ≤ 18–45°.
  - With C14 at the pin, Option A measures **+79.3 to +90.3°** over R_F1 0.6–8.5 Ω, C19 4.7–22 µF,
    crossover ×0.5 / ×1 / ×2 about the calibrated point, and sensor present or absent. The
    mid-band minimum is ≥ +14.2°. That is with C17 at 22 µF (Task 11 fix round 1); at 10 µF it
    read +65.7 to +88.6° (mid-band ≥ +14.8°), and at 12.9 µF, 22 µF's derated worst case, +71.0°
    minimum (a manual run). The model is generic and is stable at 10 µF too: TI's 10 µF minimum
    output capacitance (SLVS720F) is the data sheet's rule, which this model does not reproduce.
  - **Why it holds:** above about 200 Hz, C14 makes the feedback factor ≈ 1 at U3's own pin,
    which is what the old 10 nF already did above about 5 kHz. At crossover it is today's loop,
    and F1 only sets the DC point.
- **Start-up.** The TPS7A4501 has no soft-start (SLVS720F §8.3.3) and cannot sink current. If the
  sense point lags, U3's pin runs ahead, and its charge then empties into the sensor's feed.
  - The bench runs a cold start and then `QUIET` restarts after ≥ 250 ms off, with on-times as
    short as 1 ms, across C19 4.7–22 µF.
  - Option A shows **no overshoot**, and settles to 10 mV in 17.8–22.0 ms (7.8–9.4 ms with C14 at
    0.47 µF; 18.3–22.0 and 8.0–9.4 ms with C17 at 10 µF). Since Task 5d these figures come from Q3 driven through the sheet's own gate network
    (next section); with the idealised switch Task 5c measured 18.3–21.9 ms.
  - The same file also:
    - finds the soft start's threshold, between 0.10 and 0.22 µF at the worst corner;
    - gates the tripped-polyfuse ADJ excursion against TI's −7 V (it reads −1.17 V; −1.62 V with
      C17 at 10 µF);
    - reports a 30 mA load step's dip and recovery.

**Confirm it can fail**, as for the current-source loop. Each bench ends with a negative control,
and `abd_rail_check.py` fails if either control *passes*:

- **The divider and a 10 nF cap both after F1 (LIT).** Every case must sit ≥ 30° below Option A at
  the same operating point (it sits 38.3–100.3° below; 43.7–84.0° with C17 at 10 µF). Every case at the calibrated point must
  also fail Option A's own 45° gate. At least one case must read **negative**, so a judge that
  cannot report instability fails here.
- **Option A with C14 back at 10 nF** must overshoot by ≥ 300 mV. It peaks at 5.59 V and 6.55 V
  with C17 at 22 µF (5.73 V and 6.28 V at 10 µF; 6.34 V with Task 5c's idealised 2 µs switch).

`tests/test_spice_abd_rail.py` runs all of this whenever ngspice is installed. Without ngspice it
still checks that the benches' R9, R10, C14 and C17–C20 match the committed power sheet, and, for
`abd_rail_startup.cir`, C15/C16 and Q3's gate drive (R7, R8 and the shifter's base resistor).

## Q3's gate drive in the start-up bench — Task 5d

Through Task 5c, `QUIET` (5 V logic) drove Q3's gate directly, and a P-FET whose source sits at
VBAT cannot be turned off that way: the gate sat near 5 V, Vgs −1.0 to −3.4 V. The bench switched
Q3 as an ideal 85 mΩ switch with 2 µs edges, and said so. Since Task 5d the sheet drives Q3 through
a level shifter, and `abd_rail_startup.cir` carries that network instead of the ideal switch:
`QUIET` → 74HCT04 → 47 k → 2N3904 → collector node pulled to VBAT by R8 (100 k) → R7 (100 k) →
Q3's gate. `tests/test_q3_gate_drive.py` solves the same network at DC from the sheet itself.

- **The models**, each stated in the file's header with its source:
  - the 2N3904 is bounded by onsemi's Rev 3 sheet (October 2024, p.2: hFE 40 at 0.1 mA,
    VBE(sat) 0.85 V, Cobo 4 pF, Cibo 8 pF), with fT at 250 MHz, the obsolete MCC sheet's
    minimum, below onsemi's 300 MHz;
  - the AO3401A is a VDMOS fitted to AOS Rev 3.1: RDS(on) within 2 mΩ of AOS's typicals at all
    three VGS points, Qg 7.6 / 15.3 nC at −4.5 / −10 V (AOS 7 / 14), Qgd 1.9 nC (AOS 2.5), Ciss
    659 pF and Crss 69 pF (AOS 645 / 55). The light Qgd errs toward faster edges, so toward more
    inrush;
  - VBAT is a 0.25 Ω, 200 nH source behind a 60 µF bank, below the board's ~85 µF of derated
    X7R. A stiff VBAT would hide the inrush this task introduces.
- **The GATE block** sweeps VBAT 6.0 / 8.4 V × the AO3401A's VGS(th) −0.5 / −1.3 V at the worst
  C19 / R_F1 corner, and gates the gate levels, both switching times and the inrush:

  | VBAT, VGS(th) | Vgs off | Vgs on | Q3 off after QUIET rises | on after QUIET falls | inrush | VBAT dip |
  |---|---|---|---|---|---|---|
  | 6.0 V, −0.5 V | 0.000 V | −5.91 V | 0.68 ms | 102 µs | 3.8 A | to 5.46 V |
  | 6.0 V, −1.3 V | 0.000 V | −5.91 V | 0.76 ms | 111 µs | 3.2 A | to 5.54 V |
  | 8.4 V, −0.5 V | 0.000 V | −8.31 V | 0.77 ms | 72 µs | 5.9 A | to 7.62 V |
  | 8.4 V, −1.3 V | 0.000 V | −8.31 V | 0.94 ms | 73 µs | 5.2 A | to 7.71 V |

  "Off" is Vgs above −0.5 V (AOS's threshold minimum); "on" is Vgs past −2.5 V (AOS's RDS(on)
  point). Gates: Vgs off within ±0.2 V; gate on ≤ 0.2 V and Vgs ≤ −4.5 V; off ≤ 5 ms and on ≤ 1 ms
  against the ~50 ms guard; inrush ≤ 13.5 A, half of AOS's 27 A IDM. `+5V_ABD` is below 4.5 V
  0.98–1.83 ms after `QUIET` rises, so the sensor runs about that long into each dose.
- **Confirm the GATE gates can fail (GATENEG).** Two controls at VBAT 8.4 V, and
  `abd_rail_check.py` fails if either *passes*:
  - **OLD** rebuilds Task 5c's drive (`QUIET` → 1 k → Q3's gate, 100 k to VBAT, the shifter
    open). It reads Vgs **−3.35 V** with `QUIET` high: Q3 never turns off and `+5V_ABD` never
    falls. That is the defect this task fixed, reproduced in the bench.
  - **R7 = 1 k** with today's drive must exceed the inrush gate. It peaks at **53.7 A** and dips
    VBAT to 7.25 V.
- **Why R7 is 100 k.** It sets Q3's turn-on: the gate falls through Q3's Miller plateau at about
  VBAT/R7. At VBAT 8.4 V and the typical −0.9 V threshold it peaks at 53.7 A with R7 at 1 k and
  dips VBAT by 1.1 V (the GATENEG control above), at 22 A with 10 k (a scratch sweep, not
  committed), and at 5.5 A with 100 k, as the committed A block reads.
- **Every transient starts from `.ic` with `uic`.** With the real gate drive, ngspice's own
  transient operating point does not converge at VBAT 8.4 V (gmin and source stepping both fail)
  and started from VBAT 4.5 V with 2.5 A in Q3, although a plain `.op` converges. The `.ic` values
  are the QUIET-HIGH steady state: Q3 off, its gate at VBAT, everything downstream discharged.
  That is what Task 5c's "cold start" meant, and its THR figures (0.17–0.32 V over at 0.1 µF)
  reappear exactly.

**Fix round 1 corrected two things in this evidence:**

- **The phase margin was sign-blind.** It printed the distance from 0° (mod 360), so the LIT
  control's −10.3° and −19.7° read as 10.3 and 19.7. It is now unwrapped from 0.1 Hz and signed.
- **The calibration was too fast.** It drove a 1 µs edge at a "~40 mV" target. TI's Figure 34,
  measured off its own scope image, has a **10.6 µs** 10–90 % edge and a **43.3–46.4 mV** dip.
  The model reproduces **44.6 mV** with that edge, which puts the crossover about 0.47× the first
  calibration's.

**The model is generic, and these numbers are a sensitivity study, not TI's loop.**

- TI's PSpice model (SLVM641A) is Cadence-encrypted.
- TI's TINA model (SLVM642) has no error amplifier.
- `kicad-happy:spice` says outright that it does not simulate regulator control-loop stability.

So `tps7a4501_generic.lib` is built to TI's published behaviour instead: an output-cap-dominant
loop calibrated to Figure 34, a 2 A current limit, and no sinking. The bench result to look for at
Task 16 is `+5V_ABD`'s turn-on after a `QUIET` release.
