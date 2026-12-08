#!/usr/bin/env python3
"""Read abd_rail_loop.cir / abd_rail_startup.cir / tps7a4501_fig34.cir output and judge it.

    ngspice -b tps7a4501_fig34.cir && ngspice -b abd_rail_loop.cir \
        && ngspice -b abd_rail_startup.cir && python3 abd_rail_check.py

Exits non-zero if any check fails, like loop_margin.py, so it works as a gate. Every number
comes from tps7a4501_generic.lib -- a GENERIC LDO calibrated to TI SLVS720F Figure 34, not
TI's model -- so the phase margins are a sensitivity study across a stated crossover range
(x0.5 / x1 / x2 about the calibrated point), not a certification of the TPS7A4501's own loop.

PHASE CONVENTION (fix round 1 -- review I2). T = v(adj)/v(adjin) starts near +180 degrees
(the error amplifier inverts) and ngspice's cph() may land on any 360-degree branch. The
phase is therefore unwrapped continuously from the LOWEST frequency and shifted by a
multiple of 360 so that its first point is nearest +180. The phase margin is that SIGNED
phase at the last 0 dB crossing: positive is stable, NEGATIVE IS UNSTABLE. (The first version
reported the distance to 0 mod 360, which reads +20 and -20 as the same 20 degrees and so
could not see an unstable loop -- the LIT control below was really -10.3/-19.7 deg, reported
as 10.3/19.7.)
"""
import glob
import os
import sys

# Gates. The negative controls must FAIL Option A's gates, or the bench is not checking anything.
PM_MIN_DEG = 45.0             # Option A, every case: signed phase at crossover
COND_MIN_DEG = 3.0            # Option A, every case: signed phase never below this while |T| > 1
LIT_BELOW_A_DEG = 30.0        # each LIT case must ALSO sit this far below Option A at the same point
OVERSHOOT_MAX_V = 0.010       # +5V_ABD may not exceed its settled value by more than 10 mV
NEG_OVERSHOOT_MIN_V = 0.300   # negative control (10 nF C14) must overshoot at least this
ADJ_ABS_MIN_V = -7.0          # TI SLVS720F Sec.7.1: ADJ -7..+7 V
SETTLE_BAND_V = 0.010
SETTLE_MAX_S = 0.040          # cold start to within 10 mV; QUIET's guard alone is ~50 ms
FIG34_DIP_V = (0.038, 0.055)  # TI Fig.34 measured 43.3-46.4 mV (Task 5c fix round 1)

# Task 5d -- Q3 driven through the sheet's gate network (abd_rail_startup.cir header). AOS
# AO3401A Rev 3.1: VGS(th) -0.5..-1.3 V, RDS(on) < 85 mOhm at -2.5 V, < 60 mOhm at -4.5 V,
# VGS +/-12 V, IDM -27 A (p.1-2). The guard is ~50 ms (gen_juicer_sequencer.py NOTE5).
VGS_OFF_BAND_V = 0.2          # Q3 off: Vgs within +/-0.2 V of 0 (the task's ruling)
GATE_ON_MAX_V = 0.2           # Q3 on: its gate within 0.2 V of GND...
VGS_ON_MAX_V = -4.5           # ...so Vgs is past -4.5 V, where AOS guarantees < 60 mOhm
VGS_TH_MIN_V = -0.5           # Q3 counts as off once Vgs is above AOS's VGS(th) minimum
VGS_RDSON_V = -2.5            # Q3 counts as on once Vgs passes AOS's -2.5 V RDS(on) point
T_OFF_MAX_S = 0.005           # a tenth of the guard
T_ON_MAX_S = 0.001
IDM_A = 27.0
INRUSH_MAX_A = IDM_A / 2      # half of IDM: the model and the VBAT bank are both estimates
QUIET_RISE_S, QUIET_FALL_S = 0.100, 0.350   # first off / on edges, every bench
RESTARTS_S = (0.001, 0.350, 0.601, 0.856, 1.126)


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


def signed_phase(rows):
    """Continuous phase from the lowest frequency, on the branch whose first point is nearest
    +180 degrees. rows are [f, tdb, tph] (wr_singlescale)."""
    ph = [rows[0][2]]
    for _, _, p in rows[1:]:
        x = p
        while x - ph[-1] > 180:
            x -= 360
        while x - ph[-1] < -180:
            x += 360
        ph.append(x)
    shift = round((180 - ph[0]) / 360) * 360
    return [x + shift for x in ph]


def loop_margin(path):
    """(fc_hz, signed_pm_deg, signed_midband_min_deg)."""
    rows = read_cols(path)
    ph = signed_phase(rows)
    fc = pm = None
    for i in range(len(rows) - 1):
        d0, d1 = rows[i][1], rows[i + 1][1]
        if d0 > 0 >= d1:
            t = (0 - d0) / (d1 - d0)
            fc = rows[i][0] * (rows[i + 1][0] / rows[i][0]) ** t
            pm = ph[i] + t * (ph[i + 1] - ph[i])
    above = [p for (f, d, _), p in zip(rows, ph) if d > 0]
    return fc, pm, (min(above) if above else None)


def gate_metrics(rows):
    """Task 5d: Q3's gate levels, its switching times and its inrush, from a start-up or GATE
    output. rows are t, abd, pre, adj, quiet, q3g, bat, i(viq), ldo3in."""
    t = [r[0] for r in rows]
    vgs = [r[5] - r[6] for r in rows]

    def span(a, b):
        return [i for i, x in enumerate(t) if a <= x <= b]

    def first(cond, a, b):
        for i in span(a, b):
            if cond(i):
                return t[i] - a
        return float("inf")

    off = span(QUIET_FALL_S - 0.050, QUIET_FALL_S - 1e-4)      # QUIET HIGH, settled
    on = span(QUIET_RISE_S - 0.050, QUIET_RISE_S - 1e-4)       # QUIET LOW, settled
    restarts = [span(s, s + 0.001) for s in RESTARTS_S if s < t[-1]]
    return dict(
        vgs_off=max((vgs[i] for i in off), key=abs),
        gate_on=max(rows[i][5] for i in on),
        vgs_on=max(vgs[i] for i in on),
        vgs_max_abs=max(abs(v) for v in vgs),
        t_off=first(lambda i: vgs[i] > VGS_TH_MIN_V, QUIET_RISE_S, QUIET_FALL_S),
        t_abd_off=first(lambda i: rows[i][1] < 4.5, QUIET_RISE_S, QUIET_FALL_S),
        t_on=first(lambda i: vgs[i] < VGS_RDSON_V, QUIET_FALL_S, QUIET_FALL_S + 0.001),
        inrush=max(max(rows[i][7] for i in w) for w in restarts if w),
        vbat_min=min(min(rows[i][6] for i in w) for w in restarts if w),
        vbat=rows[0][6],
    )


def startup_metrics(path):
    """Cold start and every restart of the QUIET sequence in abd_rail_startup.cir."""
    rows = read_cols(path)  # t, v(abd), v(pre), v(adj), v(quiet)[, v(q3g), v(bat), i(viq), v(ldo3in)]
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
    ref = max(cold_final, last_final)
    m = dict(final=last_final, cold_final=cold_final, overshoot=max(abd) - ref,
             max_abd=max(abd), max_pre=max(pre), min_adj=min(adj),
             cold_settle_s=cold_settle, last_settle_s=last_settle)
    if len(rows[0]) >= 9:
        m.update(gate_metrics(rows))
    return m


def gate_ok(g):
    """Task 5d's gates on one gate_metrics() result."""
    return (abs(g["vgs_off"]) <= VGS_OFF_BAND_V and g["gate_on"] <= GATE_ON_MAX_V
            and g["vgs_on"] <= VGS_ON_MAX_V and g["vgs_max_abs"] <= 12.0
            and g["t_off"] <= T_OFF_MAX_S and g["t_on"] <= T_ON_MAX_S
            and g["inrush"] <= INRUSH_MAX_A)


def _kv(path):
    """'trip premax_V 8.39 adjmin_V -1.6' -> {'premax_V': '8.39', 'adjmin_V': '-1.6'}."""
    tok = open(path).read().split()
    return dict(zip(tok[1::2], tok[2::2]))


def check(workdir="."):
    fails, lines = [], []

    def need(ok, msg):
        lines.append(("ok  " if ok else "FAIL") + "  " + msg)
        if not ok:
            fails.append(msg)

    def info(msg):
        lines.append("info  " + msg)

    f34 = os.path.join(workdir, "fig34.txt")
    need(os.path.exists(f34), "calibration output fig34.txt present")
    if os.path.exists(f34):
        dip = float(open(f34).read().split()[-1])
        need(FIG34_DIP_V[0] <= dip <= FIG34_DIP_V[1],
             f"model calibration: TI Fig.34 1 A step (10.6 us edge) dip {dip*1e3:.1f} mV "
             f"(TI measured 43.3-46.4 mV; gate {FIG34_DIP_V[0]*1e3:.0f}-{FIG34_DIP_V[1]*1e3:.0f})")

    a = {}
    a_files = sorted(glob.glob(os.path.join(workdir, "loopA_*.txt")))
    for p in a_files:
        tag = os.path.basename(p)[6:-4]          # fcs_c19_rf_rl
        fc, pm, cond = loop_margin(p)
        a[tag] = pm
        need(fc is not None and pm >= PM_MIN_DEG and cond is not None and cond >= COND_MIN_DEG,
             f"loop A  {tag:22s} fc {fc/1e3 if fc else 0:7.1f} kHz  PM {pm if pm is not None else float('nan'):+6.1f} deg"
             f"  mid-band min {cond if cond is not None else float('nan'):+6.1f} deg")
    # LIT negative control (fix round 1 -- review I1/I2). Three conditions, chosen so they still
    # discriminate after recalibration: (1) every case sits >= LIT_BELOW_A_DEG below Option A at
    # the same operating point -- the robust one, 38.3 deg at its tightest (43.7 with C17 at 10uF); (2) every case at the
    # calibrated point (FCS=1) fails Option A's own 45-deg gate; (3) at least one case reads
    # NEGATIVE, so a judge that cannot report instability fails here. An absolute "< 45" on every
    # case is NOT used: at FCS=0.5 and R_F1 0.6 ohm LIT reads +51.2 deg (C17 22uF; +44.8 at 10uF).
    lit_files = sorted(glob.glob(os.path.join(workdir, "loopLIT_*.txt")))
    lit_pms = []
    for p in lit_files:
        tag = os.path.basename(p)[8:-4]
        fc, pm, cond = loop_margin(p)
        lit_pms.append(pm)
        ref = a.get(tag)
        verdict = "UNSTABLE" if pm is not None and pm < 0 else "stable, low margin"
        ok = fc is not None and ref is not None and pm <= ref - LIT_BELOW_A_DEG
        if tag.startswith("1_"):
            ok = ok and pm < PM_MIN_DEG
        need(ok, f"NEG ctl LIT {tag:20s} fc {fc/1e3 if fc else 0:7.1f} kHz  PM {pm:+6.1f} deg ({verdict}); "
                 f"Option A here {ref if ref is not None else float('nan'):+6.1f} deg, "
                 f"{(ref - pm) if ref is not None else float('nan'):5.1f} below"
                 + (f"; at the calibrated point must also fail {PM_MIN_DEG:.0f}" if tag.startswith("1_") else ""))
    need(any(pm is not None and pm < 0 for pm in lit_pms),
         f"NEG ctl LIT: at least one case reads negative (unstable) -- min {min(lit_pms):+.1f} deg")

    s_files = sorted(glob.glob(os.path.join(workdir, "startA_*.txt")))
    for p in s_files:
        m = startup_metrics(p)
        tag = os.path.basename(p)[7:-4]
        need(m["overshoot"] <= OVERSHOOT_MAX_V and m["min_adj"] >= ADJ_ABS_MIN_V
             and m["cold_settle_s"] <= SETTLE_MAX_S and m["last_settle_s"] <= SETTLE_MAX_S
             and "vgs_off" in m and gate_ok(m),
             f"start A {tag:22s} final {m['final']:.4f} V  overshoot {m['overshoot']*1e3:+6.1f} mV  "
             f"settle {m['cold_settle_s']*1e3:4.1f}/{m['last_settle_s']*1e3:4.1f} ms  "
             f"max PRE {m['max_pre']:.3f} V  min ADJ {m['min_adj']:+.2f} V  "
             f"Q3 Vgs off {m.get('vgs_off', float('nan')):+.3f} / on {m.get('vgs_on', float('nan')):+.2f} V  "
             f"inrush {m.get('inrush', float('nan')):.1f} A")
    n_files = sorted(glob.glob(os.path.join(workdir, "startNEG_*.txt")))
    for p in n_files:
        rows = read_cols(p)
        abd = [r[1] for r in rows]
        over = max(abd) - abd[-1]
        tag = os.path.basename(p)[9:-4]
        need(over >= NEG_OVERSHOOT_MIN_V,
             f"NEG ctl 10nF {tag:19s} peak +5V_ABD {max(abd):.3f} V, overshoot {over*1e3:6.0f} mV "
             f"(must be >= {NEG_OVERSHOOT_MIN_V*1e3:.0f})")

    trip = os.path.join(workdir, "trip.txt")
    need(os.path.exists(trip), "tripped-F1 output trip.txt present")
    if os.path.exists(trip):
        kv = _kv(trip)
        need(float(kv["adjmin_V"]) >= ADJ_ABS_MIN_V,
             f"F1 tripped, +5V_ABD shorted, Q3 off: max PRE {float(kv['premax_V']):.3f} V, "
             f"min ADJ {float(kv['adjmin_V']):+.2f} V (TI abs max -7 V)")
    for p in sorted(glob.glob(os.path.join(workdir, "thr_*.txt"))):
        info(open(p).read().strip())
    for p in sorted(glob.glob(os.path.join(workdir, "step_*.txt"))):
        info(open(p).read().strip())

    # GATE (Task 5d): Q3's own drive at VBAT 6.0/8.4 V x AO3401A VGS(th) -0.5/-1.3 V.
    g_files = sorted(glob.glob(os.path.join(workdir, "gate_*.txt")))
    for p in g_files:
        g = gate_metrics(read_cols(p))
        tag = os.path.basename(p)[5:-4]                  # vbat_vto
        need(gate_ok(g),
             f"gate {tag:9s} Vgs off {g['vgs_off']:+.3f} V (|<= {VGS_OFF_BAND_V}|)  gate on "
             f"{g['gate_on']:.3f} V, Vgs {g['vgs_on']:+.2f} V (<= {VGS_ON_MAX_V})  "
             f"off in {g['t_off']*1e3:.2f} ms, on in {g['t_on']*1e6:.0f} us  "
             f"inrush {g['inrush']:.2f} A (<= {INRUSH_MAX_A:.1f}; IDM {IDM_A:.0f})")
        info(f"gate {tag}: +5V_ABD below 4.5 V {g['t_abd_off']*1e3:.2f} ms after QUIET rises; "
             f"VBAT {g['vbat']:.2f} V dips to {g['vbat_min']:.2f} V at a restart")

    # GATENEG (Task 5d): the GATE gates must FAIL on these, or they are not checking anything.
    gn_old = os.path.join(workdir, "gateneg_old.txt")
    gn_r7 = os.path.join(workdir, "gateneg_r7_1k.txt")
    gn_present = [p for p in (gn_old, gn_r7) if os.path.exists(p)]
    if os.path.exists(gn_old):
        g = gate_metrics(read_cols(gn_old))
        t_off = "never" if g["t_off"] == float("inf") else f"{g['t_off'] * 1e3:.2f} ms"
        need(abs(g["vgs_off"]) > VGS_OFF_BAND_V and not gate_ok(g),
             f"NEG ctl gate OLD (Task 5c's drive: QUIET -> 1k -> gate) Vgs off {g['vgs_off']:+.2f} V "
             f"(must miss +/-{VGS_OFF_BAND_V}); Q3 off after: {t_off}")
    if os.path.exists(gn_r7):
        g = gate_metrics(read_cols(gn_r7))
        need(g["inrush"] > INRUSH_MAX_A and not gate_ok(g),
             f"NEG ctl gate R7=1k inrush {g['inrush']:.1f} A (must exceed {INRUSH_MAX_A:.1f}); "
             f"VBAT {g['vbat']:.2f} -> {g['vbat_min']:.2f} V")

    need(len(a_files) == 126 and len(lit_files) == 12 and len(s_files) == 24 and len(n_files) == 2
         and len(g_files) == 4 and len(gn_present) == 2,
         f"outputs present ({len(a_files)}/126 loop A, {len(lit_files)}/12 LIT, "
         f"{len(s_files)}/24 start A, {len(n_files)}/2 NEG, {len(g_files)}/4 GATE, "
         f"{len(gn_present)}/2 GATENEG)")
    return fails, lines


if __name__ == "__main__":
    fails, lines = check(sys.argv[1] if len(sys.argv) > 1 else ".")
    print("\n".join(lines))
    print(f"\n{sum(1 for l in lines if not l.startswith('info'))  - len(fails)} ok, {len(fails)} failed")
    sys.exit(1 if fails else 0)
