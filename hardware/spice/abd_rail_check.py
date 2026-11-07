#!/usr/bin/env python3
"""Read abd_rail_loop.cir / abd_rail_startup.cir / tps7a4501_fig34.cir output and judge it.

    ngspice -b tps7a4501_fig34.cir && ngspice -b abd_rail_loop.cir \
        && ngspice -b abd_rail_startup.cir && python3 abd_rail_check.py

Exits non-zero if any check fails, like loop_margin.py, so it works as a gate. Every number
comes from tps7a4501_generic.lib -- a GENERIC LDO calibrated to TI SLVS720F Figure 34, not
TI's model -- so the phase margins are a sensitivity study across a stated crossover range
(x0.5 / x1 / x2), not a certification of the TPS7A4501's own loop.

PHASE CONVENTION. T = v(adj)/v(adjin) starts near +/-180 degrees (the error amplifier
inverts) and ngspice's cph() may unwrap it from either branch. What matters is the distance
from 0 degrees (mod 360) -- the loop is unstable when the phase reaches 0 with |T| > 1 -- so
every phase here is reduced to that distance: margin(p) = min(p mod 360, 360 - p mod 360).
"""
import glob
import os
import sys

# Gates. The negative controls must FAIL these, or the bench is not checking anything.
PM_MIN_DEG = 45.0             # Option A, every R_F1 / crossover scale / load
COND_MIN_DEG = 3.0            # no mid-band approach to 0 deg while |T| > 1
LIT_PM_MAX_DEG = 30.0         # negative control (option 3 as worded) must sit below this
OVERSHOOT_MAX_V = 0.010       # +5V_ABD may not exceed its settled value by more than 10 mV
NEG_OVERSHOOT_MIN_V = 0.300   # negative control (10 nF C14) must overshoot at least this
ADJ_ABS_MIN_V = -7.0          # TI SLVS720F Sec.7.1: ADJ -7..+7 V
SETTLE_BAND_V = 0.010
SETTLE_MAX_S = 0.040          # cold start to within 10 mV; QUIET's guard alone is ~50 ms


def _margin(p):
    m = p % 360.0
    return min(m, 360.0 - m)


def read_cols(path):
    rows = []
    with open(path) as fh:
        for line in fh:
            c = line.split()
            if not c:
                continue
            try:
                rows.append([float(x) for x in c])
            except ValueError:
                continue
    return rows


def loop_margin(path):
    """(fc_hz, pm_deg, cond_min_deg) from a wrdata file of [f, tdb, tph] (wr_singlescale)."""
    rows = read_cols(path)
    fc = pm = None
    for (f0, d0, p0), (f1, d1, p1) in zip(rows, rows[1:]):
        if d0 > 0 >= d1:
            t = (0 - d0) / (d1 - d0)
            fc = f0 * (f1 / f0) ** t
            pm = _margin(p0 + t * (p1 - p0))
    above = [_margin(p) for f, d, p in rows if d > 0]
    return fc, pm, (min(above) if above else None)


def startup_metrics(path):
    """Cold start and every restart of the qctl sequence in abd_rail_startup.cir."""
    rows = read_cols(path)  # t, v(abd), v(pre), v(adj), v(qctl)
    t = [r[0] for r in rows]
    abd = [r[1] for r in rows]
    pre = [r[2] for r in rows]
    adj = [r[3] for r in rows]
    end = t[-1]

    def window(a, b):
        return [i for i, x in enumerate(t) if a <= x <= b]

    def settle(a, b):
        idx = window(a, b)
        final = abd[idx[-1]]
        last_out = a
        for i in idx:
            if abs(abd[i] - final) > SETTLE_BAND_V:
                last_out = t[i]
        return last_out - a, final

    cold_settle, cold_final = settle(1e-3, 100e-3)
    last_settle, last_final = settle(1126e-3, end)
    on_windows = [(1e-3, 100e-3), (350e-3, 351e-3), (601e-3, 606e-3), (856e-3, 876e-3), (1126e-3, end)]
    ref = max(cold_final, last_final)
    peaks = [max(abd[i] for i in window(a, b + 2e-3)) for a, b in on_windows]
    return dict(final=last_final, cold_final=cold_final, overshoot=max(abd) - ref,
                max_abd=max(abd), max_pre=max(pre), min_adj=min(adj),
                cold_settle_s=cold_settle, last_settle_s=last_settle, window_peaks=peaks)


def check(workdir="."):
    fails, lines = [], []

    def need(ok, msg):
        lines.append(("ok  " if ok else "FAIL") + "  " + msg)
        if not ok:
            fails.append(msg)

    f34 = os.path.join(workdir, "fig34.txt")
    if os.path.exists(f34):
        dip = float(open(f34).read().split()[-1])
        need(0.025 <= dip <= 0.055, f"model calibration: TI Fig.34 1 A step dip {dip*1e3:.1f} mV (TI shows ~40 mV)")

    a_files = sorted(glob.glob(os.path.join(workdir, "loopA_*.txt")))
    lit_files = sorted(glob.glob(os.path.join(workdir, "loopLIT_*.txt")))
    for p in a_files:
        fc, pm, cond = loop_margin(p)
        tag = os.path.basename(p)[6:-4]
        need(fc is not None and pm >= PM_MIN_DEG and cond >= COND_MIN_DEG,
             f"loop A  {tag:18s} fc {fc/1e3 if fc else 0:7.1f} kHz  PM {pm or 0:5.1f} deg  mid-band min {cond or 0:5.1f} deg")
    for p in lit_files:
        fc, pm, cond = loop_margin(p)
        tag = os.path.basename(p)[8:-4]
        need(fc is not None and pm < LIT_PM_MAX_DEG,
             f"NEG ctl LIT {tag:14s} fc {fc/1e3 if fc else 0:7.1f} kHz  PM {pm or 0:5.1f} deg (must be < {LIT_PM_MAX_DEG:.0f})")

    for p in sorted(glob.glob(os.path.join(workdir, "startA_*.txt"))):
        m = startup_metrics(p)
        tag = os.path.basename(p)[7:-4]
        need(m["overshoot"] <= OVERSHOOT_MAX_V and m["min_adj"] >= ADJ_ABS_MIN_V
             and m["cold_settle_s"] <= SETTLE_MAX_S and m["last_settle_s"] <= SETTLE_MAX_S,
             f"start A {tag:18s} final {m['final']:.4f} V  overshoot {m['overshoot']*1e3:+6.1f} mV  "
             f"settle {m['cold_settle_s']*1e3:4.1f}/{m['last_settle_s']*1e3:4.1f} ms  "
             f"max PRE {m['max_pre']:.3f} V  min ADJ {m['min_adj']:+.2f} V")
    for p in sorted(glob.glob(os.path.join(workdir, "startNEG_*.txt"))):
        rows = read_cols(p)
        abd = [r[1] for r in rows]
        over = max(abd) - abd[-1]
        tag = os.path.basename(p)[9:-4]
        need(over >= NEG_OVERSHOOT_MIN_V,
             f"NEG ctl 10nF {tag:13s} peak +5V_ABD {max(abd):.3f} V, overshoot {over*1e3:6.0f} mV (must be >= {NEG_OVERSHOOT_MIN_V*1e3:.0f})")
    need(len(a_files) > 0 and len(lit_files) > 0, f"loop outputs present ({len(a_files)} A, {len(lit_files)} LIT)")
    return fails, lines


if __name__ == "__main__":
    fails, lines = check(sys.argv[1] if len(sys.argv) > 1 else ".")
    print("\n".join(lines))
    print(f"\n{len(lines) - len(fails)} ok, {len(fails)} failed")
    sys.exit(1 if fails else 0)
