"""The fiber ports' 5 V goes and comes back: can that give a dose nobody asked for? (specification, 3.1, 5.1)

Nobody knows what a receiver reads while its supply is out of range. Here it is dark below 1.5 V [A],
reads "light" all the time from there to 4.75 V, the sheet's lower limit, and goes on for `after` ms
once the supply is back. The FPGA counts a request after 2.9 ms of light without a break.
The microcontroller reads the supply behind 47 and 2.2 kohm and 100 nF every 0.1 ms, two readings in
a row below or above 4.0 V. While it is missing the pump stays ready. When it is good again, the next
pass, at most 1 ms later, takes "ready" away until the line has been dark for 1 s. From the fourth
return within 10 minutes on it is a failed check: new tries after 5, 10, 20, 40, then 60 s (5.2).
The second part runs whole hours: a receiver that flickers while the supply sags, and a loose contact
at the reading alone, with a healthy supply.
Calculated, nothing is measured.   python3 hardware/fast/sim/ports_supply.py
"""
import itertools
import sys

STEP = 0.01                       # ms
GOOD, SHEET, DEAD, LIMIT = 5.0, 4.75, 1.5, 4.0
HIGH, BROKEN = 6.0, 20.0         # V: dark between these; above, the divider is broken
RC = 2.1 * 0.1 * 1.2              # ms: 47 and 2.2 kohm side by side, 100 nF, 20 % high
COUNTS, PASS, ACTS = 2.9, 1.0, 0.012   # ms: request; one pass of the loop; the FPGA's 10 us and the 33 kohm
ERROR = (0.9, 1.0, 1.1)           # the reading, all errors together [A: kicad/chips.md]
CAP, LIGHT_ON, LIGHT_OFF = 20e-6, 0.076, 0.016   # F; A with the pump's light on, and receivers alone (kicad/power.md)
FALL = CAP / LIGHT_ON * 1e3 * GOOD     # ms from 5 V to 0 with the pump's light on


def dose(low, fall, hold, rise, after, error, readings=2, rule=True, dead=DEAD, late=0.0):
    """True if a request is counted while the pump is ready. fall, rise: ms for 5 V. late: ms the firmware waits."""
    t1 = (GOOD - low) / GOOD * fall
    t2 = t1 + hold
    t3 = t2 + (GOOD - low) / GOOD * rise
    seen, same, state, light, off, back, n = GOOD, 0, True, 0.0, None, None, 0
    while n * STEP <= t3 + after + STEP:
        t = n * STEP
        rail = GOOD - GOOD * t / fall if t < t1 else low if t < t2 else low + GOOD * (t - t2) / rise if t < t3 else GOOD
        seen += (rail - seen) * STEP / RC
        if back is None and rail >= SHEET and t >= t2:
            back = t
        if rule and off is None and n % 10 == 0:
            good = seen * error >= LIMIT
            same = same + 1 if good != state else 0
            if same >= readings:
                state, same = good, 0
                if good:
                    off = t + PASS + ACTS + late      # the pass has just gone by: the longest wait
        light = light + STEP if dead <= rail < SHEET or back is not None and t < back + after else 0.0
        if light >= COUNTS and (off is None or t < off):
            return True
        n += 1
    return False


WAITS = (5, 10, 20, 40, 60)       # s, 5.2
ARM, DOSE, ML, MINUTE = 4.4, 0.070, 0.065, 275   # s dark and quiet; s and mL per dose; doses a minute, then `limit`


def hour(sag, good, flicker, rule="retry", length=3600.0):
    """The supply (flicker) or only its reading (not flicker) is bad for `sag` s, good for `good` s, and so on.
    The worst flicker: a new request is always there. rule: retry, warn (from the fourth return on only
    a warning, as before) or none (also: run anyway). Returns doses, most doses in a minute, time of the
    lock or None, s not ready, longest pause."""
    given, returns, step, ready, down = [], [], 0, 0.0, None
    out = longest = 0.0
    a = 1.0
    while a < length:
        b = a + sag
        if down is not None and ready <= a:                  # it was ready again before this
            out, longest, down = out + ready - down, max(longest, ready - down), None
        elif down is not None and ready - a < 1.0 and step:  # the test wants the reading steady for 1 s
            step, ready = step + 1, ready + WAITS[min(step, 4)]
        if flicker and down is None:
            t = a + 0.003
            while t < min(b, length):
                if len(given) >= MINUTE and t - given[-MINUTE] < 60:
                    return len(given), most(given), t, out, longest
                given.append(t)
                t += DOSE
        if rule != "none" and b < length:
            returns = [x for x in returns[-3:] if x > b - 600] + [b]
            if down is not None and ready <= b:              # not flicker: ready again while the reading was bad
                if not flicker:
                    out, longest, down = out + ready - down, max(longest, ready - down), None
            if len(returns) <= 3:
                down = b if down is None else down
                ready = max(ready, b + ARM)
            elif rule == "retry" and (down is None or ready <= b or ready - b < 1.0 or not step):
                down = b if down is None else down
                ready, step = b + WAITS[min(step, 4)], step + 1
        a = b + good
    if down is not None:
        end = min(ready, length)
        out, longest = out + end - down, max(longest, end - down)
    return len(given), most(given), None, out, longest


def most(times):
    """Most doses within one minute."""
    best = i = 0
    for j, t in enumerate(times):
        while t - times[i] >= 60:
            i += 1
        best = max(best, j - i + 1)
    return best


def hours():
    """Prints the second part; returns what the text rests on."""
    goods = (0.2, 0.5, 1, 2, 5, 6, 11, 21, 41, 61, 120, 190, 210, 300)
    show = lambda r: f"{r[0]:5d} doses, {r[0] * ML:5.1f} mL, at most {r[1] * ML:4.1f} in a minute" + (f", locked after {r[2]:.0f} s" if r[2] else "")
    top = {}
    print("one hour, the supply sags again and again and the receiver flickers meanwhile; the worst time between:")
    for sag in (0.01, 0.1, 0.5, 1, 2, 4, 5, 10, 30):
        for rule in ("retry", "warn"):
            top[sag, rule] = max((hour(sag, g, True, rule) for g in goods), key=lambda r: (r[1], r[0]))
        print(f"  sags of {sag:g} s: {show(top[sag, 'retry'])}; if it only warned: {show(top[sag, 'warn'])}")
    print("  (below the minute limit nothing locks, so an hour can bring more than a flicker that reaches it)")
    low = hour(3000, 1, True)
    print(f"  stays low, the reading only warns or doesn't see it: {show(low)}")
    print("one hour, only the reading has a loose contact, the pump is healthy; bad for 0.1 s each time:")
    rest = {g: hour(0.1, g, False) for g in goods}
    for g, r in rest.items():
        print(f"  every {g + 0.1:g} s: not ready {r[3] / 36:.0f} % of the time, longest pause {r[4]:.0f} s")
    return top, low, rest


def main():
    ok = True
    cases = list(itertools.product((0.0, 1.0), (1, 3, 10, 100), (0.1, 0.5, 1.0, 2.0), (0, 1, 3, 10, 100), ERROR))
    n = sum(dose(low, FALL, h, r, a, e) for low, h, r, a, e in cases)
    bare = sum(dose(low, FALL, h, r, a, e, rule=False) for low, h, r, a, e in cases)
    print(f"gone for 1 ms or longer, back within 2 ms: {n} of {len(cases)} cases give a dose; without the rule {bare}")
    ok &= n == 0 and bare > 0
    slow = next(r / 10 for r in range(1, 100) if any(dose(0.0, FALL, 10, r / 10, 100, e) for e in ERROR))
    short = max(h / 100 for h in range(1, 100) if any(dose(0.0, 0.001, h / 100, 0.001, 100, e) for e in ERROR))
    lows = [v / 100 for v in range(300, 476) if any(dose(v / 100, FALL, 100, 0.1, 0, e) for e in ERROR)]
    fall = next(f / 10 for f in range(1, 200) if any(dose(0.0, f / 10, 10, 0.1, 0, e) for e in ERROR))
    lit = dose(0.0, FALL, 10, 0.1, 0, 1.0, dead=0.0)
    print("left, if the receiver reads light at the wrong moment:")
    print(f"  the supply takes {slow:.1f} ms or longer to come back, or {fall:.1f} ms or longer to fall "
          f"(with the pump's light on {FALL:.1f}, with the receivers alone {FALL * LIGHT_ON / LIGHT_OFF:.1f})")
    print(f"  a gap of at most {short:.2f} ms")
    print(f"  a supply that stays between {DEAD} and {SHEET} V; not noticed at all from {LIMIT / max(ERROR):.1f} V up")
    print(f"  a receiver that reads light without any supply: {'one dose' if lit else 'nothing'}")
    print(f"a healthy supply reads at least {min(ERROR) * 4.80:.2f} V; the limit is {LIMIT} V")
    print(f"and at most {max(ERROR) * 5.25:.2f} V, dark from {HIGH} V up; 16.8 V read {min(ERROR) * 16.8:.1f} to {max(ERROR) * 16.8:.1f} V, only a warning above {BROKEN}")
    ok &= max(ERROR) * 5.25 < HIGH < min(ERROR) * 16.8 and max(ERROR) * 16.8 < BROKEN
    ok &= min(ERROR) * 4.80 > LIMIT and 2.0 < slow < 4 and 0 < short < 0.5 and fall > FALL and bool(lows) and lit
    top, low, rest = hours()
    ok &= all(top[k, "retry"][1] <= top[k, "warn"][1] for k, _ in top) and low[2] is not None
    ok &= rest[210][4] < 5 and rest[0.2][4] > 3000 and hour(0.1, 0.2, False, "none")[3] == 0 and hour(0.5, 0.2, True, "none")[2] is not None
    faults = {
        "from the fourth return on only a warning": hour(0.5, 0.2, True, "warn")[1] > 5 * hour(0.5, 0.2, True)[1],
        "no reading at all": any(dose(0.0, FALL, 3, 0.5, 10, e, rule=False) for e in ERROR),
        "20 readings in a row": any(dose(0.0, FALL, 10, 0.5, 10, e, readings=20) for e in ERROR),
        "\"ready\" taken away 3 ms late": any(dose(0.0, FALL, 10, 0.5, 10, e, late=3) for e in ERROR),
    }
    for name, found in faults.items():
        print(f"planted fault {'found' if found else 'NOT found'}: {name}")
    return 0 if ok and all(faults.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
