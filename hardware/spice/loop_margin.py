#!/usr/bin/env python3
"""Read loop_gain.txt from current_source_loop.cir and report crossover + phase margin.

Loop gain T = v(s)/v(sbrk). Phase margin is the phase of T at |T| = 0 dB: T starts
near 180 degrees (the op-amp inverts) and lags as frequency rises, so the loop is
unstable when the phase reaches zero with |T| still above unity.
"""
import sys

rows = []
with open(sys.argv[1] if len(sys.argv) > 1 else "loop_gain.txt") as fh:
    for line in fh:
        c = line.split()
        if len(c) >= 4:
            rows.append((float(c[0]), float(c[1]), float(c[3])))

for (f0, db0, p0), (f1, db1, p1) in zip(rows, rows[1:]):
    if db0 > 0 >= db1:
        t = (0 - db0) / (db1 - db0)
        fc = f0 * (f1 / f0) ** t
        pm = p0 + t * (p1 - p0)
        print(f"crossover    {fc/1e3:8.2f} kHz")
        print(f"phase margin {pm:8.1f} deg")
        print(f"settling ~3/fc {3/fc*1e6:6.0f} us  (step period is 1000 us)")
        sys.exit(0 if pm >= 60 else 1)
print("no 0 dB crossover found")
sys.exit(1)
