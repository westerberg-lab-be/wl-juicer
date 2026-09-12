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
ngspice -b current_source_loop.cir
```

Loop gain is `T = v(s)/v(sbrk)`. Phase margin is the phase of `T` at the frequency where `|T|`
crosses 0 dB. Sweeping `CC` and reading the crossover is the whole procedure; `VCELL` should be
checked at both 8.4 V and 6.4 V, though the compensated loop proved insensitive to it.
