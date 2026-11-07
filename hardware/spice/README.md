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
| `abd_rail_startup.cir` | Does `+5V_ABD` overshoot at start-up, or at every per-dose `QUIET` restart? (Task 5c) |
| `tps7a4501_fig34.cir` | Does the generic LDO model still reproduce TI's Figure 34? (calibration) |
| `tps7a4501_generic.lib` | The **generic** behavioural LDO the three benches above use — not TI's model |
| `abd_rail_check.py` | Judges all three outputs; exits non-zero on any failed check |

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
  margin would collapse: about 8–20° in this model, and ≤ 16–41° even if U3's own loop were an
  ideal integrator. With C14 at the pin, Option A measures **54.8–77.8°** over R_F1 0.6–8.5 Ω,
  crossover ×0.5 / ×1 / ×2, and the sensor present or absent.
- **Start-up.** The TPS7A4501 has no soft-start (SLVS720F §8.3.3) and cannot sink current. If the
  sense point lags, U3's pin runs ahead, and its charge then empties into the sensor's feed. The
  bench runs a cold start and then `QUIET` restarts after ≥ 250 ms off, with on-times as short as
  1 ms. Option A shows **no overshoot** and settles to 10 mV in about 20–22 ms.

**Confirm it can fail**, as for the current-source loop. Each bench ends with a negative control,
and `abd_rail_check.py` fails if either control *passes*:

- the divider and a 10 nF cap both after F1 must come out under 30°; it measures 8.0–19.7°;
- Option A with C14 back at 10 nF must overshoot by ≥ 300 mV; it peaks at 5.70 V and 6.31 V.

`tests/test_spice_abd_rail.py` runs all of this whenever ngspice is installed. It also checks that
the benches' R9, R10, C14 and C17–C20 match the committed power sheet.

**The model is generic, and these numbers are a sensitivity study, not TI's loop.**

- TI's PSpice model (SLVM641A) is Cadence-encrypted.
- TI's TINA model (SLVM642) has no error amplifier.
- `kicad-happy:spice` says outright that it does not simulate regulator control-loop stability.

So `tps7a4501_generic.lib` is built to TI's published behaviour instead: an output-cap-dominant
loop calibrated to Figure 34's ~40 mV dip (it reproduces 34.8 mV), a 2 A current limit, and no
sinking. The bench result to look for at Task 16 is `+5V_ABD`'s turn-on after a `QUIET` release.
