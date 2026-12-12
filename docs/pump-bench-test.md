# Bench test: can the Boxer 9QX give our dose?

The owner decided on 2026-12-12 to buy one Boxer 9QX and test it before it replaces the motor
this design is drawn around (design-review BL-04). The enclosure is held until this test passes,
because the pump sets how much room the box needs.

**The question.** A dose is one revolution in 200 ms, 200 full steps at 1000 steps/s, starting
from rest with no ramp (spec §4.2). Does the pump do that at 6.4 V and 0.67 A without losing a
step?

**Why it is in doubt.** Boxer states 50 µL per revolution at 1.0 mm bore, but no torque. Its data
sheet (D9032.003) says to start "at slow to medium speed (less than 300 rpm) to avoid stalling".
Our dose is 300 rpm from the first step. No pump head's load has ever been measured for this
project (spec §14).

## What to order

Prices are Boxer's, excluding VAT, read 2026-12-12. Order from boxerpumps.com.

| Part | Number | Price |
|---|---|---|
| 9QX pump, 4 rollers, stepper motor and encoder | **9802.740** | €180.99 |
| Innovaprene tube, 1.0 mm bore, 1 m | 81010.601 | €4.94 |
| Pharm-a-line tube, 1.0 mm bore, 1 m | 9000.535 | €19.07 |
| Shipping to Belgium | | €11.60 |
| **Total** | | **€216.60** |

Check the part number on the order. 9800.740 is the same pump without the encoder, and 9802.730
and 9802.760 have 3 and 6 rollers, which change the volume per turn.

Also needed, if the lab does not have them:
- a bench supply that gives 6.4 V at 2 A;
- a stepper driver that works at 6.4 V. The Pololu DRV8834 carrier (2134, US$9.95) takes
  2.5–10.8 V. Many common drivers need 8 V or more and will not do;
- a 100 µF capacitor, 16 V or more, across the driver's motor supply;
- a Raspberry Pi Pico running MicroPython, with `bench/pump_pulses.py` on it;
- a multimeter, a 0.01 g balance, a beaker of water and a bottle.

## Wiring

**Switch the supply off before connecting or disconnecting the motor.** Doing it live can destroy
the driver.

| From | To |
|---|---|
| Supply 6.4 V and GND | driver VMOT and GND, with the capacitor across them |
| Pico GP2, GP3, GND | driver STEP, DIR, GND |
| Pico 3V3 | driver SLEEP (it is off until this is high) |
| Driver M0 **and** M1 | GND. Left open, the driver quarter-steps and every dose is a quarter turn |
| Motor black and green | driver A1 and A2 |
| Motor red and blue | driver B1 and B2 |

If the pump turns the wrong way, swap black and green.

**Set the current.** In full-step mode each coil gets about 70 % of this driver's limit, and the
limit is 2 × VREF. So for a coil current I, set **VREF = I ÷ 1.4**: 0.48 V gives 0.67 A, and
0.32 V gives 0.45 A.

**Mark the rotor.** Put a fine line on the rotor and one on the body, lined up at rest. A stepper
that slips lands 4 full steps away, 7.2°, or a multiple of that. After any whole number of doses
the lines must meet again. A miss means lost steps.

## The test

Fit a new Innovaprene tube, fill it with water with `run(10)`, and leave it clamped overnight with
the power off. That is the hardest start the box will see.

| # | Do | Pass |
|---|---|---|
| 1 | First dose after the night: `doses(1)` at 6.4 V, VREF 0.48 V | Lines meet |
| 2 | `doses(100)`, ten times, checking the lines each time | Lines meet all ten times |
| 3 | `doses(100)` again at lower current, VREF 0.43, 0.39, 0.35 and 0.32 V, and write down the first that slips | **No slip down to 0.32 V** (0.45 A), a margin of 1.5 |
| 4 | Back at 0.48 V: `doses(100)` with the supply at 6.0 V | Lines meet |
| 5 | `doses(100, reverse=True)` | Lines meet |
| 6 | Weigh `doses(100, gap_ms=1000)` five times | Near 5.0 g each; note the spread |
| 7 | Power off, bottle 30 cm above the outlet, one hour | No water at the outlet |
| 8 | Fit Pharm-a-line and repeat 1 to 6 | As above |
| 9 | On a scope: encoder powered at 3.3 V (red +, black GND), channels A (purple), B (yellow) and Z (blue), turning slowly both ways | Record how wide Z is against A, in quarter cycles, and the levels of A and B while Z is high |

Measure the 6.4 V at the driver's pins while the pump is turning.

**Step 3 is the one that matters most.** The bench driver is kinder than the box in two ways:
- it holds full current between doses. The box holds half and needs up to 0.7 ms to return to full
  as a dose starts (spec §12, "Hold transition");
- it wastes less of the battery voltage than the box's linear drive does.

The margin at 0.45 A is there to cover both. 1.5 is a judgement, not a calculated figure.

**Step 9 decides something too.** The circuit that checks each dose was designed around an index
pulse one count wide. Boxer does not state the width of this one.

## If it fails

1. Run steps 1 to 5 with `ms=300`, a 300 ms dose. That is the first fallback. It changes `T_fault`
   from 400 to 500 ms, which other lab packages read, so it is a decision for the owner.
2. Next is a higher current, up to Boxer's 1.0 A (VREF 0.71 V). It means more heat and a larger
   heatsink, and it shortens battery life.
3. Last is a ramp at the start of each dose, which changes the step circuit on the board.

## If it passes

The pump replaces NEMA11-13-01D-AMT112S, and this follows before the board is frozen:
- the drive's current margin and the heatsinks, re-derived for a 2.7 Ω, 4.3 mH motor;
- the dose-checking circuit, re-run at 200 pulses per turn with the measured Z width;
- the encoder connector and cable, for Boxer's 8-pin plug;
- the parts list, the cost and the spec;
- the enclosure, then the board outline.

## Tube material

The owner accepted Boxer's food-contact tubes on 2026-12-12 in place of the Saint-Gobain Pharmed
BPT named in the spec. Boxer lists Innovaprene as USP Class VI and FDA 21 CFR 177.2600. Boxer also
states that its pumps are "not suitable for in-vivo applications" and leaves suitability to whoever
builds the device.

## Results

| # | Date | Tube | Supply at driver | VREF | Result |
|---|---|---|---|---|---|
| | | | | | |
