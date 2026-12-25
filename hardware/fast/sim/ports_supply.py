"""The fiber ports' 5 V sags, goes and comes back: can that give doses nobody asked for? (specification, 3.1, 5.1)

Nobody knows what a receiver reads while its supply is below 4.75 V, the sheet's limit. Here the worst: below that,
and for `after` ms once it is back, there is always a new request ready, light for 2.9 ms, dark for 3. Only below
0.6 V there is no light: no silicon transistor conducts there [A; to be measured].
The microcontroller reads the supply behind 47 and 2.2 kohm and 100 nF every 0.1 ms and judges it at once:
  in between, 0.5 to 4.6 V, counts up, anything else down; at 18 "ready" is taken away;
  good again after any lower reading, and the request line then reads light for 1 ms: "ready" is taken away too;
  a reading of about 0 V alone only warns.
Calculated, nothing is measured.   python3 hardware/fast/sim/ports_supply.py
"""
import random
import sys

DT = 0.02                                 # ms
SHEET, DEAD = 4.75, 0.6                   # V: the receiver's lower limit [V]; no light below [A]
LOW, GOOD, PLAIN = 0.5, 4.6, 4.45         # V: "in between" from LOW to GOOD; PLAIN instead of GOOD without calibration
COUNT, ACTS, LIGHT = 18, 0.112, 1.0       # readings; ms: one more reading, the FPGA's 10 us; ms of light after a return
UP, LO, C = 47.0, 2.2, 0.1                # kohm, kohm, uF
RAIL = (4.80, 5.13)                       # V, a healthy one [C: kicad/power.md]
HIGH, BROKEN = 6.0, 20.0
STEP = 3.3 / 4096 * (UP + LO) / LO        # V on the rail for one step of the converter


def errors():
    """Largest error of the reading as a part of itself, all added up: plain, and after one calibration at 25 C."""
    at = 4.80 / STEP                                                   # steps at the lowest healthy rail
    ref = 0.010 / 3.0 + 0.0075 / 1.212 + 0.001 + 6.5 / 1504            # VREFINT: ST's own calibration, temperature, ageing, reading
    ohms = 2 * 0.01 * UP / (UP + LO)
    warm = 2 * 100e-6 * 35 * UP / (UP + LO)                            # 100 ppm/K each, 35 K [A]
    plain = 6.5 / at + ohms + warm + ref                               # total unadjusted error 6.5 steps [V: table 60]
    # calibrated: resistors and the fixed part of the converter are gone; its change with temperature taken as 2.5 steps [A], meter 0.3 %
    return plain, 2.5 / at + warm + 0.0075 / 1.212 + 0.001 + 0.003


PLAIN_ERROR, ERROR = errors()


def run(rail, end, after=0.0, joint=lambda t: 0.0, error=0.0, c=1.0, rule="value", count=COUNT, limit=GOOD, sender=None, late=0.0):
    """rail(t) in V, joint(t) in kohm in series with the 47 (None: open). Returns doses nobody asked for, and when "ready" went (or None)."""
    x = joint(0.0)
    seen = 0.0 if x is None else rail(0.0) * (UP + LO) / (UP + x + LO)
    n = light = lit = 0
    low, watch, off, doses, bad = seen < limit, None, None, 0, -1e9
    for i in range(int(end / DT)):
        t = i * DT
        v, x = rail(t), joint(t)
        aim, r = (0.0, LO) if x is None else (v * (UP + LO) / (UP + x + LO), LO * (UP + x) / (UP + x + LO))
        seen += (aim - seen) * DT / (r * C * c + DT)
        if DEAD <= v < SHEET:
            bad = t
        false = v >= DEAD and t - bad <= after
        light = light + DT if false and light >= 0 else light + DT if light < 0 else 0.0
        real = sender is not None and sender(t)
        lit = lit + DT if (false and light >= 0) or real else 0.0
        if light >= 2.9:
            if off is None or t < off:
                doses += 1
            light = -3.0
        if i % 5 == 0 and off is None and rule != "none":
            u = seen * (1 + error)
            n = min(n + 1, count) if LOW <= u < limit else max(n - 1, 0)
            if u < limit:
                low = True
            elif low:
                low, watch = False, t
            if n >= count or rule == "value" and watch is not None and t - watch <= 1.0 + LIGHT and lit >= LIGHT:
                off = t + ACTS + late
    return doses, off


def sag(start, level, fall, hold, rise, times=1, gap=0.0):
    """Falls from `start` to `level`; fall and rise in ms for 5 V; `times` in a row, `gap` ms between."""
    a, b = (start - level) / 5 * fall, (start - level) / 5 * rise
    whole = a + hold + b + gap

    def rail(t):
        t -= 1.0
        if t < 0 or t >= whole * times:
            return start
        t %= whole
        return start - (start - level) * t / a if t < a else level if t < a + hold else level + (start - level) * (t - a - hold) / b if t < a + hold + b else start
    return rail, 1.0 + whole * times


def search(cases, seed=5, **how):
    """Random sags with the worst receiver. Returns the cases that give a dose, and how many there were."""
    rnd, hits = random.Random(seed), []
    for _ in range(cases):
        p = dict(start=rnd.choice(RAIL), level=rnd.uniform(0, GOOD / (1 + ERROR) - 0.02), fall=rnd.choice((0.02, 0.3, 1.3, 6.2)),
                 hold=rnd.choice((0.05, 0.3, 1, 1.7, 3, 10, 30)), rise=rnd.choice((0.02, 0.1, 1, 3, 10, 30)),
                 times=rnd.choice((1, 3, 8)), gap=rnd.choice((0.3, 1, 3, 10)))
        after, e, c = rnd.choice((0, 0.3, 1, 3, 20)), rnd.choice((-ERROR, 0, ERROR)), rnd.choice((0.8, 1.2))
        rail, end = sag(**p)
        end = min(end + after + 5, 80)
        got = run(rail, end, after, error=e, c=c, **how)
        if got[0]:
            hits.append((got[0], after, e, c, p))
    return hits


def main():
    ok = True
    print(f"one step of the converter is {STEP * 1e3:.0f} mV on the rail; all errors together {PLAIN_ERROR:.1%}, after one calibration {ERROR:.1%}")
    for name, limit, e in (("without calibration", PLAIN, PLAIN_ERROR), ("calibrated", GOOD, ERROR)):
        print(f"  {name}: limit {limit} V; the lowest healthy rail, {RAIL[0]:.2f} V, reads at least {RAIL[0] * (1 - e):.2f}; a sag is seen for certain below {limit / (1 + e):.2f} V, the sheet ends at {SHEET}")
        ok &= RAIL[0] * (1 - e) > limit
    print(f"  the most a healthy rail reads: {5.25 * (1 + PLAIN_ERROR):.2f} V, dark from {HIGH}; 16.8 V read {16.8 * (1 - PLAIN_ERROR):.1f} to {16.8 * (1 + PLAIN_ERROR):.1f}, only a warning above {BROKEN}")
    ok &= 5.25 * (1 + PLAIN_ERROR) < HIGH and 16.8 * (1 + PLAIN_ERROR) < BROKEN

    total = 4000
    hits, bare = search(total), search(total, rule="none")
    print(f"sags to any level below {GOOD / (1 + ERROR):.2f} V, one or several, every edge, the worst receiver: {len(hits)} of {total} give a dose; without the rule {len(bare)}")
    long = [h for h in hits if h[4]["hold"] > 0.5]
    print(f"  of these with the supply down for 1 ms or longer: {len(long)}")
    dips = [max([w / 100 for w in range(2, 200, 4) for s in RAIL for e in (-ERROR, ERROR) for c in (0.8, 1.2) if run(sag(s, level, 0.02, w / 100, 0.02)[0], 12, 5, error=e, c=c)[0]], default=0) for level in (0, 3, 4, 4.4)]
    print("  longest dip that slips through, if the receiver then goes on reading light for 3 ms, to 0, 3, 4 and 4.4 V: " + ", ".join(f"{d:.2f}" for d in dips) + " ms")
    worst = 0.0
    for start in RAIL:
        for level in (0.7, 2, 4, 4.4):
            for fall in (0.02, 1.3, 6.2):
                for c in (0.8, 1.2):
                    rail, _ = sag(start, level, fall, 50, 1)
                    began = 1.0 + (start - SHEET) / 5 * fall
                    worst = max(worst, run(rail, 12, error=ERROR, c=c)[1] - began)
    print(f"from 4.75 V to \"not ready\": at most {worst:.2f} ms, against 2.9 ms of light for a request")
    rail, _ = sag(5.13, 4.1, 6.2, 50, 1)
    plain = run(rail, 12, error=PLAIN_ERROR, c=1.2, limit=PLAIN)[1] - 1.0 - (5.13 - SHEET) / 5 * 6.2
    print(f"  without the calibration, slow fall: {plain:.2f} ms, too late for the worst receiver")
    slow = next(f for f in range(5, 400) if any(run(sag(s, 0.0, f, 5, 0.1)[0], f + 8, error=ERROR, c=1.2)[0] for s in RAIL))
    print(f"  a fall that takes {slow} ms or longer for 5 V may give one dose before it is seen")
    ok &= worst < 2.6 and slow > 6.2

    print("the reading alone, with a healthy supply:")
    clean = [run(lambda t, s=s: s, 60, joint=lambda t, p=p: None if int(t / p) % 2 else 0.0, error=e, c=c)[1] for s in RAIL for p in (2, 3, 5, 10, 20) for e in (-ERROR, ERROR) for c in (0.8, 1.2)]
    print(f"  an open joint that jumps cleanly, every 2 to 20 ms: {sum(x is not None for x in clean)} of {len(clean)} cases stop the pump")

    def burst(length, seed):
        rnd, edges, t = random.Random(seed), [], 1.0
        while t < 1.0 + length:
            t += rnd.uniform(0.05, 0.6)
            edges.append(t)
        return lambda t: None if sum(e < t for e in edges) % 2 else 0.0
    share = {n: sum(run(lambda t: 4.96, n + 6, joint=burst(n, k), c=1.2)[1] is not None for k in range(40)) / 40 for n in (0.5, 1, 2, 3, 5, 10)}
    print("  a contact that bounces for some ms stops it, share of the tries: " + ", ".join(f"{n:g} ms {s:.0%}" for n, s in share.items()))
    pulse = lambda t: t % 70 < 6  # noqa: E731
    hit = sum(run(lambda t: 4.96, 80, joint=lambda t, a=a: None if 3 < t < a else 0.0, sender=pulse)[1] is not None for a in range(6, 76)) / 70
    print(f"  one return in the middle of a reward of healthy pulses stops it in {hit:.0%} of the cases")

    def ohms(start, e, reads):
        return (UP + LO) * (start * (1 + e) / reads - 1)
    print(f"  a joint of {ohms(4.96, 0, GOOD):.1f} to {ohms(4.96, 0, LOW):.0f} kohm reads in between for good (at the worst from {ohms(4.80, -ERROR, GOOD):.1f}): not ready until somebody lets it run anyway")
    steady = {x: run(lambda t: 4.96, 20, joint=lambda t, x=x: x)[1] is not None for x in (0.5, 10, 100, 1000)}
    ok &= steady == {0.5: False, 10: True, 100: True, 1000: False}
    ok &= not any(x is not None for x in clean) and not long and max(dips) < 0.7 and len(bare) > total / 4

    stay, _ = sag(4.96, 4.6, 0.1, 1e6, 1)
    print(f"left: the supply stays between {GOOD / (1 + ERROR):.2f} and {SHEET} V: {run(stay, 1000, error=ERROR)[0]} doses in 1 s if the receiver flickers there; the pump gives at most 14, and `limit` comes after about 20 s")
    ok &= run(stay, 100, error=ERROR)[1] is None

    faults = {
        "no rule": bool(bare),
        "30 readings instead of 18": bool(search(300, count=30)),
        "judged one pass of 1 ms later": bool(search(1500, late=1.0)),
        "light right after a return not looked at": bool(search(300, rule="between")),
        "8 readings: a clean jump stops a healthy pump": any(run(lambda t: 4.80, 30, joint=lambda t: None if int(t / 5) % 2 else 0.0, error=-ERROR, c=1.2, count=8)[1] is not None for _ in (0,)),
        "4.6 V without calibration": RAIL[0] * (1 - PLAIN_ERROR) < GOOD,
    }
    for name, found in faults.items():
        print(f"planted fault {'found' if found else 'NOT found'}: {name}")
    return 0 if ok and all(faults.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
