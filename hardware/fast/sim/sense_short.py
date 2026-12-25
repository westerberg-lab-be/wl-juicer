"""One of a phase's two sense resistors bridged: what the rail current shows against the phases (specification, 5.1).

Each phase is simulated by itself on the netlist of sheet 3 (phase.py), healthy and bridged; the rail carries both.
Usage: sense_short.py [plant]; needs ngspice and WLX_SPICE_MODELS, as phase.py does.
"""
import sys

import phase

ALIGN, MOVING = 1.20, 1.30  # limits of 5.1, rail over the sum of the phases
# Largest errors by the makers' sheets. Rail: resistor, amplifier and divider 1 % each; offset 0.5 mV and 0.3 mV for 5 V
# more on the inputs, over 5 mohm. Phase: 3.5 % in all, as in phase.py's cold start.
RAIL, OFFSET, PHASE = 0.029, 0.16, 0.035
SUPPLY = 0.03  # A: the bleeder and the two bridge drivers


def one(parts, still, V, T, R, start, phi):
    kw = dict(E=0, phi=0, h=30e-3, tran="20u 60m 0 5u", leg1="0", leg2="3.3") if still else dict(E=5.3, phi=phi, h=2.4e-3)
    a, b = (20e-3, 30e-3) if still else (9.6e-3, 19.2e-3)
    meas = f"meas tran real AVG is from={a} to={b}\nmeas tran seen AVG v(isense_a_mcu) from={a} to={b}"
    o = phase.run(parts, V=V, tq=T, tb=T, tf=max(T, 25), R=R, start=start, meas=meas, **kw)
    return o["real"], o["seen"] / .32727


def main(plant):
    good = phase.netlist()
    lower = next(r for r, (k, v, p) in good.items() if k == "WSR5R1000FEA" and "half_a" in p.values() and "sense_a" not in p.values())
    bad = good if plant else good | {lower: [good[lower][0], "0.0005", good[lower][2]]}
    fine = True
    for name, still, limit, cases in (
        ("ALIGN, both phases held", True, ALIGN, [(V, T, R, "0", 0) for V in (9.5, 10.5, 14.4, 16.8) for T in (5, 60) for R in (.45, .6)]),
        ("movement", False, MOVING, [(V, T, .5, phase.RUN, phi) for V in (10.5, 14.4, 16.8) for T in (5, 60) for phi in (-1.2, -.6, .4)]),
    ):
        healthy, bridged = [], []
        for c in cases:
            h, f = one(good, still, *c), one(bad, still, *c)
            for rows, real, seen in ((healthy, 2 * h[0], 2 * h[1]), (bridged, h[0] + f[0], h[1] + f[1])):
                rail = real + SUPPLY
                rows.append((rail / seen, (rail * (1 + RAIL) + OFFSET) / (seen * (1 - PHASE)), (rail * (1 - RAIL) - OFFSET) / (seen * (1 + PHASE)), f[0], f[1]))
        top, low = max(r[1] for r in healthy), min(r[2] for r in bridged)
        print(f"{name}, limit {limit - 1:+.0%}")
        print(f"  healthy: {min(r[0] for r in healthy) - 1:+.0%} to {max(r[0] for r in healthy) - 1:+.0%}; with every error at its largest {top - 1:+.0%}")
        print(f"  one resistor bridged: {min(r[0] for r in bridged) - 1:+.0%} to {max(r[0] for r in bridged) - 1:+.0%}; with every error against it {low - 1:+.0%}; "
              f"up to {max(r[3] for r in bridged):.1f} A flow, {max(r[4] for r in bridged):.1f} A are read")
        fine &= top < limit
        if still:
            fine &= low > limit
        else:
            print(f"  seen by itself in {sum(r[0] > limit for r in bridged)} of {len(bridged)} cases; the rest is found at the next arming")
    print("in order" if fine else "NOT in order")
    if plant:
        print("the planted fault, no bridge at all, is missed" if fine else "the planted fault, no bridge at all, fails the test")
        return fine
    return not fine


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] == ["plant"]))
