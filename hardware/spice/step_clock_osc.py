#!/usr/bin/env python3
"""Will the step clock's crystal start? The 74HC4060 oscillator's negative resistance at the
crystal's own frequency, for the network on the board and for the one it replaced (Step 9n).

Run: python3 hardware/spice/step_clock_osc.py

THE METHOD, small-signal and linear. Remove the crystal's motional arm and look into the three
nodes that remain: RS (pin 11), RTC (pin 10) and the crystal's far side (XTAL_MID). The
inverter is a transconductance gm from RS to RTC with an output resistance ro. The real part of
the impedance the crystal sees is negative when the circuit can supply energy; oscillation
grows from noise while its size exceeds the crystal's ESR. The usual rule is a factor of 3 to 5.

WHAT IS STATED (Nexperia 74HC_HCT4060 Rev. 7, 27 March 2024; Abracon ABL rev. 03-31-23):
  gfs 7.8 mA/V min, 11 typ at VCC 5 V, 25 C  Nexperia Fig.13, p.13 (read off the curve)
  ESR 50 ohm max at 10-15.999 MHz, 180 ohm max at 4.096 MHz; C0 7 pF max   ABL Table 1, p.1-2
WHAT IS ASSUMED: ro, which Nexperia does not publish, swept over 1k, 2k and infinite; a 20 %
gm loss for temperature; 5 pF on each node for pin and board. The first board must show that the
clock starts (design spec Sec.12); this says only that the network is the right shape.
"""
from __future__ import annotations

import math

F_XTAL = 11.0592e6
ESR_MAX = 50.0
F_OLD, ESR_OLD = 4.096e6, 180.0
C_LOAD, C_STRAY, C0 = 27e-12, 5e-12, 7e-12
R_SERIES, R_BIAS = 1e3, 1e6
GM_MIN, GM_HOT = 7.8e-3, 0.8 * 7.8e-3
CORNERS = (("gm min, ro infinite", GM_MIN, math.inf), ("gm min, ro 2k", GM_MIN, 2e3),
           ("gm min, ro 1k", GM_MIN, 1e3), ("gm min less 20 %, ro 1k", GM_HOT, 1e3))


def _solve(a, b):
    """Gaussian elimination for the 3 x 3 complex nodal system."""
    n = len(b)
    m = [row[:] + [rhs] for row, rhs in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        for r in range(n):
            if r != i:
                k = m[r][i] / m[i][i]
                m[r] = [x - k * y for x, y in zip(m[r], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def negative_resistance(f, gm, ro, c2_node, r_series=R_SERIES, r_bias=R_BIAS,
                        c_load=C_LOAD):
    """Ohms of negative resistance the crystal's motional arm sees (positive = can start).
    `c2_node` is the net the second load capacitor is on: "XTAL_MID" (the board, Nexperia
    Fig.11) or "OSC_OUT" (the board until Step 9n)."""
    s = 2j * math.pi * f
    node = {"OSC_IN": 0, "OSC_OUT": 1, "XTAL_MID": 2}
    y = [[0j] * 3 for _ in range(3)]

    def add(a, b, g):
        for i in (a, b):
            if i is not None:
                y[i][i] += g
        if a is not None and b is not None:
            y[a][b] -= g
            y[b][a] -= g
    add(0, None, s * (c_load + C_STRAY))
    add(1, None, s * C_STRAY + (0 if math.isinf(ro) else 1 / ro))
    add(2, None, s * 1e-12)
    add(node[c2_node], None, s * c_load)
    add(0, 1, 1 / r_bias)
    add(1, 2, 1 / r_series)
    add(0, 2, s * C0)
    y[1][0] += gm
    v = _solve(y, [-1, 0, 1])
    return -(v[2] - v[0]).real


def drive_level(f=F_XTAL, esr=ESR_MAX, r_series=R_SERIES, vcc=5.0):
    """Watts in the crystal. The inverter is taken as a 0-VCC square wave (its fundamental,
    2 VCC / pi peak) behind R_SERIES into the load capacitor and the crystal at resonance with
    the two load capacitors: an upper bound, because the inverter's own ro is left out."""
    s = 2j * math.pi * f
    c = C_LOAD + C_STRAY
    z2 = 1 / (s * (C_LOAD + 1e-12))
    # At its operating point the crystal is inductive and resonates C1 in series with C2.
    x_l = -(1 / (s * c) + z2).imag
    branch = esr + 1j * x_l + 1 / (s * c)
    z = z2 * branch / (z2 + branch)
    i = (2 * vcc / math.pi) / abs(r_series + z) * abs(z2 / (z2 + branch))
    return i * i / 2 * esr


def main():
    for f, esr, c2, label in ((F_OLD, ESR_OLD, "OSC_OUT", "until Step 9n"),
                              (F_XTAL, ESR_MAX, "OSC_OUT", "new crystal, old network"),
                              (F_XTAL, ESR_MAX, "XTAL_MID", "the board")):
        print(f"{label}: {f / 1e6:g} MHz, ESR max {esr:g} ohm, second capacitor on {c2}")
        for name, gm, ro in CORNERS:
            r = negative_resistance(f, gm, ro, c2)
            print(f"   {name:26s} {r:7.0f} ohm  = {r / esr:5.1f} x ESR")
    print(f"drive level, upper bound: {drive_level() * 1e6:.0f} uW (ABL: 1000 uW max)")


if __name__ == "__main__":
    main()
