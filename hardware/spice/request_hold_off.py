#!/usr/bin/env python3
"""The three pulses that keep the dose queue's two clocks apart (Step 9t fix round 2, R-L111), in
SPICE over their corners. Run: python3 hardware/spice/request_hold_off.py   (needs ngspice)

    LOAD   U16 unit 2, 22k / 1 nF    the queue's DOWN clock is LOW for this long at a dose start
    WAIT   U20 unit 2, 47k / 1 nF    a request waits this long before UP may go LOW
    BUSY   U16 unit 1, 100k / 1 nF   no dose may start for this long after a request

The counter is right if LOAD ends before WAIT does, and WAIT ends before BUSY does. UP is LOW from
WAIT's end to BUSY's end.

THE MODEL, and its limit. No maker publishes a SPICE model of the 74HC123. Each unit here is its
timing node: C charged through R toward VCC, from a lower to an upper threshold that are fixed
fractions of VCC, with the pin's leakage and the board's stray capacitance on it. The thresholds
are set so that the ideal width is K R C, and moved together to give the spread.

K AT 1 nF IS NOT 0.45 (fix round 3, review F-2). 0.45 holds above 10 nF only. The Philips sheet
(74HC123, Rev. 03, 11 May 2004, Fig 10) plots width against C at 5 V: its curves, read as vectors, give
1.17 to 1.28 times their own 9.5 nF value at 1 nF, for 2, 10, 50 and 100 kohm. So K is 0.45 times
that, 0.55 in the middle. Typical curves of another year's sheet; the placed part is Nexperia's.

WHAT IS STATED: 38.2 to 51.8 us over -55 to 125 C where K R C is 45 us (SCHS142's output
pulse width row), so +-15.1 % for the part and temperature; input leakage 1 uA, -40 to 85 C (the
same sheet); R 1 % and 100 ppm/K; C 5 % C0G and 30 ppm/K; the rail 4.788 to 5.184 V.
WHAT IS ASSUMED: 0 to 20 pF of stray; the same spread at 1 nF as at 10 nF.
Every corner is taken independently for the three pulses, which is worse than one board can be.
"""
from __future__ import annotations

import itertools
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

NGSPICE = shutil.which("ngspice")
C_EXT = 1e-9
PULSES = {"LOAD": 22e3, "WAIT": 47e3, "BUSY": 100e3}
K_10NF, K_SPREAD = 0.45, 0.151
K_RATIO = (1.17, 1.28)                   # K at 1 nF over K at 10 nF: Philips Fig 10
K = K_10NF * sum(K_RATIO) / 2            # 0.55
R_TOL = 0.01 + 100e-6 * 60
C_TOL = 0.05 + 30e-6 * 60
LEAK = 1e-6
STRAY = 20e-12
RAIL = (4.788, 5.184)
LOW = 0.30                               # the lower threshold as a fraction of VCC; the upper follows from K


def deck(r_nom: float) -> tuple[str, int]:
    """Every corner of one pulse as its own RC in one deck."""
    lines, n = ["* 74HC123 timing nodes"], 0
    for v, dk, dr, dc, leak, stray in itertools.product(
            RAIL, (K_RATIO[0] * (1 - K_SPREAD), K_RATIO[1] * (1 + K_SPREAD)), (-R_TOL, R_TOL), (-C_TOL, C_TOL), (-LEAK, LEAK), (0.0, STRAY)):
        high = 1 - (1 - LOW) * math.exp(-K_10NF * dk)
        lines += [f"V{n} v{n} 0 {v}", f"R{n} v{n} x{n} {r_nom * (1 + dr)}",
                  f"C{n} x{n} 0 {C_EXT * (1 + dc) + stray} ic={LOW * v}", f"I{n} x{n} 0 {leak}",
                  f".meas tran w{n} when v(x{n})={high * v} rise=1"]
        n += 1
    return "\n".join(lines + [".tran 0.05u 150u uic", ".end", ""]), n


def widths(name: str) -> tuple[float, float]:
    """(shortest, longest) width of one pulse over every corner, seconds, from ngspice."""
    text, n = deck(PULSES[name])
    with tempfile.TemporaryDirectory() as d:
        cir = Path(d) / "mono.cir"
        cir.write_text(text)
        out = subprocess.run([NGSPICE, "-b", str(cir)], capture_output=True, text=True, timeout=120)
    got = [float(m) for m in re.findall(r"^w\d+\s*=\s*([-\d.eE+]+)", out.stdout, re.M)]
    if len(got) != n:
        raise RuntimeError(f"{len(got)} of {n} corners measured\n{out.stdout[-2000:]}{out.stderr[-2000:]}")
    return min(got), max(got)


if __name__ == "__main__":
    w = {name: widths(name) for name in PULSES}
    for name, (lo, hi) in w.items():
        print(f"{name}  nominal {K * PULSES[name] * C_EXT * 1e6:5.1f} us   {lo * 1e6:5.1f} to {hi * 1e6:5.1f} us")
    print(f"WAIT outlasts LOAD by at least {(w['WAIT'][0] - w['LOAD'][1]) * 1e6:.1f} us")
    print(f"BUSY outlasts WAIT by at least {(w['BUSY'][0] - w['WAIT'][1]) * 1e6:.1f} us (UP's LOW time)")
