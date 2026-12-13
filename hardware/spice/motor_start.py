"""Does the rotor keep step, and does it ever move backwards, in one dose from rest? (Step 9n)

CALCULATED, FROM AN INFERRED MOTOR. Boxer states the winding (D9032.003 p.2: 2.7 ohm, 4.3 mH) but no
torque. The torque and the rotor's inertia are SOYO's for the SY35ST36-1004A (1.4 kg.cm holding at 1.0 A,
14 g.cm2), and that Boxer's motor is that one is an inference from the name in Boxer's STEP file. The pump
head's inertia and load are unknown, so they are the axes. Use this to see which way the step rate
moves the margin, not as proof that the pump works: spec Sec.12's first-board rows are that.

The model: two phases at the set current, reversed at each step, each slewing through the winding from
(VBAT - drops) less its own back-EMF; torque from both; viscous damping; a Coulomb load that always
opposes motion. No ramp: the board has none.
"""
import math
import sys

import numpy as np

NR, STEP = 50, math.pi / 100
R_OHM, L_H = 2.7 + 0.45, 4.3e-3              # the coil plus the sense resistor and the switches
HOLDING_NM, J_MOTOR = 1.4 * 0.0980665, 1.4e-6  # SOYO, inferred
KM = HOLDING_NM / math.sqrt(2)               # N.m/A per phase at 1.0 A
I_RUN, I_HOLD, V_DROP = 0.68, 0.34, 0.5
SEQ = [(1, 1), (-1, 1), (-1, -1), (1, -1)]


def dose(loads_nm, hz=675, j=J_MOTOR, zeta=0.05, vbat=6.4, steps=200, dt=2e-6):
    """For each Coulomb load: (full steps turned, the furthest backwards motion in A/B counts, the
    mean of |phase current| over the set current)."""
    load = np.asarray(loads_nm, float)
    th, w, share = (np.zeros(len(load)) for _ in range(3))
    peak, back = th.copy(), th.copy()
    i = [np.full(len(load), I_HOLD), np.full(len(load), I_HOLD)]
    visc = 2 * zeta * math.sqrt(NR * math.sqrt(2) * KM * I_RUN * j)
    running = int(round(steps / hz / dt))
    for k in range(running + int(0.03 / dt)):
        sign = SEQ[min(int(k * dt * hz) + 1, steps) % 4]
        sin, cos = np.sin(NR * th + math.pi / 4), np.cos(NR * th + math.pi / 4)
        for p, per_rad in enumerate((-sin, cos)):
            up = np.sign(sign[p] * I_RUN - i[p])
            new = i[p] + (up * (vbat - V_DROP) - i[p] * R_OHM - KM * w * per_rad) / L_H * dt
            i[p] = np.where((new - sign[p] * I_RUN) * up > 0, sign[p] * I_RUN, new)
        torque = KM * (-i[0] * sin + i[1] * cos) - visc * w
        still = (w == 0) & (np.abs(torque) <= load)
        new = w + np.where(still, 0, torque - np.where(w, np.sign(w), np.sign(torque)) * load) / j * dt
        w = np.where(w * new < 0, 0, new)
        th = th + w * dt
        if k < running:
            share += (np.abs(i[0]) + np.abs(i[1])) / 2 / I_RUN / running
            peak = np.maximum(peak, th)
            back = np.maximum(back, peak - th)
    return th / STEP, back / STEP * 4, share


def main():
    loads = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07]
    print("steps turned of 200 (backwards, counts) against load, mN.m:", [int(1e3 * x) for x in loads])
    for j in (J_MOTOR, 3e-6):
        for zeta in (0.02, 0.1):
            for hz in (1000, 675):
                turned, back, share = dose(loads, hz, j, zeta)
                print(f"J {j * 1e7:.0f} g.cm2, damping {zeta}, {hz} Hz: " + " ".join(
                    f"{t:.0f}({b:.1f})" for t, b in zip(turned, back)) + f"; mean |I| {share[2]:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
