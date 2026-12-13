# First board: does the Boxer 9QX give our dose?

**This is a bring-up check, not a purchase gate.** The owner decided on 2026-12-13 that there is no
bench test before the board: the first assembled board tests the pump (Step 9n). An earlier
version of this file was that bench test.

**The question.** A dose is one revolution in 296.3 ms: 200 full steps at 675 steps/s, from rest,
with no ramp (spec §4.2). Does the pump do that at 6.4 V and 0.68 A without losing a step?

**What is known.**
- Boxer says to start below 300 rpm (D9032.003 p.4). Our dose is 202.5 rpm.
- Boxer states no torque for the motor, and none for the pump head's load. Neither has been measured for this project (spec §14).
- Simulation gives the motor 81 % of its set current on average at 6.4 V, and 75 % with the slowest coil Boxer's tolerance allows (spec §5.1).

Spec §12 has the pass limits and controls. This file has the order of work, and what to do if the
pump fails.

## On the board

Supply `VBAT` at 6.4 V from a bench supply. **Switch it off before touching the motor's plug.**

**Mark the rotor.** Put a fine line on the rotor and one on the body, lined up at rest. A stepper
that slips lands 4 full steps away, 7.2°, or a multiple of that. After any whole number of doses
the lines must meet again. The witness should say the same; if the two disagree, the fault is in the
witness circuit, and that matters more than the pump.

| # | Do | Pass | Spec §12 row |
|---|---|---|---|
| 1 | Drive off, turn the rotor slowly by hand both ways through the index. Log `A`, `B` and `ENCODER_Z_RAW` | `Z` is one count wide, on `A`/`B` edges. If it is 2–4, move the index gate's shunts (`J201`, `J202`) as that row says. Over 4, stop | "`Z`'s width and edges" |
| 2 | `STEP_CLK` on a counter | 675.0 ± 0.1 Hz | "The step clock starts" |
| 3 | Fit the tube, then `PRIME` | Water moves towards the spout, no stall reported | "The pump turns the right way" |
| 4 | Leave the tube clamped overnight with the power off. Then one dose | Lines meet, dose reported. This is the hardest start the box sees | "The motor starts and keeps step" |
| 5 | 1000 single doses, then 100 bursts of 15 | Lines meet, every dose reported | the same |
| 6 | Lower VREF until doses fail | Record the current. The margin is 0.68 A over that | the same |
| 7 | Weigh 100 doses, five times | Near 5.0 g each; note the spread | "Dose repeatability" |
| 8 | Power off, bottle 30 cm above the outlet, one hour | No water at the outlet | — |

If Pharm-a-line tube is also bought, repeat 4 to 7 with it.

## If doses are lost

1. **Find out whether it is the pump or the board**, with the pump-alone check below.
2. **More current.** Change `R84` from 470 Ω to 698 Ω (ERJ-3EKF6980V): 1.0 A, the motor's rating. The pass devices then
   need the inside of the box at 34 °C or less (spec §5.1), so it is a diagnosis, not a finished fix.
3. **A slower clock.** A 10.000 MHz crystal at `Y1` gives 610 steps/s and a 328 ms dose. This changes
   the published dose time, the fault time and the longest dose (3 revolutions), which other lab
   packages read. It is the owner's decision (spec §5.1).
4. **A ramp** at the start of each dose changes the step circuit, so it is a new board.

## The pump alone

This runs the pump from a commercial driver, with the same steps at the same rate. If it passes here and fails on the board, the fault is in the board's drive. It needs a supply that gives 6.4 V at 2 A; a Raspberry Pi Pico with MicroPython and
`bench/pump_pulses.py`; a 100 µF, 16 V capacitor across the driver's motor supply; and a stepper driver that works at
6.4 V. The Pololu DRV8834 carrier (2134) takes 2.5–10.8 V; many common drivers need 8 V or more.

| From | To |
|---|---|
| Supply 6.4 V and GND | driver VMOT and GND, with the capacitor across them |
| Pico GP2, GP3, GND | driver STEP, DIR, GND |
| Pico 3V3 | driver SLEEP (it is off until this is high) |
| Driver M0 **and** M1 | GND. Left open, the driver quarter-steps and every dose is a quarter turn |
| Motor black and green | driver A1 and A2 |
| Motor red and blue | driver B1 and B2 |

In full-step mode each coil gets about 70 % of this driver's limit, and the limit is 2 × VREF. So
for a coil current I, set **VREF = I ÷ 1.4**: 0.49 V gives 0.68 A, and 0.32 V gives 0.45 A.

Run `doses(100)` ten times at 0.49 V, checking the lines each time, then again at 0.43, 0.39, 0.35 and
0.32 V. Write down the first that slips. This driver is kinder than the box: it holds full current
between doses, and it wastes less of the battery voltage.

## Results

| # | Date | Box | Tube | `VBAT` | Coil current | Result |
|---|---|---|---|---|---|---|
| | | | | | | |
