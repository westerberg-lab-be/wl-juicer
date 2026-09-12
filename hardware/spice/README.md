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

## Re-run these when the MOSFET is chosen

`current_source_loop.cir` uses a level-1 NMOS with **assumed** `C_iss` = 500 pF and `C_rss` = 50 pF,
because Task 1 has not selected a part. The topology conclusion does not depend on those numbers —
the uncompensated loop oscillates at every op-amp GBW tried, and `C_gd` feedthrough is the dominant
mechanism — but **`C_c` = 220 pF does**. Substitute the real device's capacitances and re-sweep
`C_c` for ≥ 60° phase margin with settling under ~300 µs. Record the result in
`hardware/part-selection.md`.

## Reading the result

```bash
ngspice -b current_source_loop.cir && python3 loop_margin.py
```

```
crossover       12.41 kHz
phase margin     67.9 deg
settling ~3/fc    242 us  (step period is 1000 us)
```

`loop_margin.py` exits non-zero below 60 degrees, so it works as a gate rather than as a number to
eyeball. **Confirm it can fail** before trusting it — set `CC=0.001p` (removing the compensation)
and re-run; it should report **-50.1 deg** and exit 1. A stability check that passes at every value
is not checking anything.

Loop gain is `T = v(s)/v(sbrk)`. `T` starts near 180 degrees because the op-amp inverts, and lags
as frequency rises; the loop is unstable when the phase reaches zero with `|T|` still above unity.
`VBAT` should be checked at both 8.4 V and 6.4 V, though the compensated loop proved insensitive
to it (67.9 vs 67.7 degrees).
