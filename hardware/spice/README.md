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
