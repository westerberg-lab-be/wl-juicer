"""The fiber ports' 5 V comes and goes: can that give a dose nobody asked for? (specification, 3.1, 5.1)

Nobody knows what a receiver reads while its supply is out of range. So here it reads "light"
all the time from the moment the supply leaves 4.75 V, the sheet's lower limit, until `after`
ms after it is back. The FPGA counts a request after 2.9 ms of light without a break.
The microcontroller reads the supply behind 47 and 2.2 kohm and 100 nF every 0.1 ms; two
readings in a row below 4.0 V, and its next pass, at most 1 ms later, takes "ready" away.
Calculated, nothing is measured.   python3 hardware/fast/sim/ports_supply.py
"""
import itertools
import sys

STEP = 0.01                       # ms
GOOD, SHEET, LIMIT = 5.0, 4.75, 4.0
RC = 2.1 * 0.1 * 1.2              # ms: 47 and 2.2 kohm side by side, 100 nF, 20 % high
COUNTS, PASS, ACTS = 2.9, 1.0, 0.012   # ms: request; one pass of the loop; the FPGA's 10 us and the 33 kohm
ERROR = (0.9, 1.0, 1.1)           # the reading, all errors together [A: kicad/chips.md]
CAP, LIGHT_ON, LIGHT_OFF = 20e-6, 0.076, 0.016   # F; A with the pump's light on, and receivers alone (kicad/power.md)


def dose(low, fall, hold, after, error, readings=2, limit=LIMIT, limited=True):
    """True if a request is counted while the pump is still ready. fall: ms per volt; the return is at once."""
    seen, below, light, off = GOOD, 0, 0.0, None
    back = (GOOD - low) * fall + hold
    end = back + after
    n = 0
    while n * STEP <= end + STEP:
        t = n * STEP
        rail = max(low, GOOD - t / fall) if t < back else GOOD
        seen += (rail - seen) * STEP / RC
        if limited and off is None and n % 10 == 0:
            below = below + 1 if seen * error < limit else 0
            if below >= readings:
                off = t + PASS + ACTS     # the pass has just gone by: the longest wait
        false_light = rail < SHEET or back <= t < end
        light = light + STEP if false_light else 0.0
        if light >= COUNTS and (off is None or t < off):
            return True
        n += 1
    return False


def slope(amps):
    return CAP / amps * 1e3               # ms per volt


def main():
    ok = True
    deep = list(itertools.product((0.0, 1.0, 2.0, 3.0), (0.5, 1, 3, 10, 100), (0, 1, 3, 10, 100), ERROR))
    for name, amps in (("the pump's light on, as when it is ready", LIGHT_ON), ("receivers alone", LIGHT_OFF)):
        n = sum(dose(low, slope(amps), h, a, e) for low, h, a, e in deep)
        bare = sum(dose(low, slope(amps), h, a, e, limited=False) for low, h, a, e in deep)
        ok &= n == 0 and bare > 0
        print(f"supply below 3 V for 0.5 ms or longer, {name}: {n} of {len(deep)} cases give a dose; without the rule {bare}")
    short = max(h / 100 for h in range(1, 100) if any(dose(v, 0.001, h / 100, 100, e) for e in ERROR for v in (0.0, 1.0, 2.0, 3.0)))
    print(f"left, a gap below 3 V of at most {short:.2f} ms, if the receiver then reads light for about 3 ms")
    lows = [v / 100 for v in range(300, 476) if any(dose(v / 100, slope(LIGHT_ON), 100, 0, e) for e in ERROR)]
    print(f"left, a supply that stays between {min(lows):.1f} and {SHEET} V, if the receiver reads light there")
    healthy = min(ERROR) * 4.80
    print(f"a healthy supply reads at least {healthy:.2f} V; the limit is {LIMIT} V")
    ok &= healthy > LIMIT and 0.1 < short < 0.5 and 3.5 < min(lows) < 4.0
    faults = {
        "no reading at all": any(dose(0.0, slope(LIGHT_ON), 3, 1, e, limited=False) for e in ERROR),
        "20 readings in a row": any(dose(0.0, slope(LIGHT_ON), 3, 1, e, readings=20) for e in ERROR),
        "a limit of 1 V for a supply that falls to 1.5 V": any(dose(1.5, slope(LIGHT_ON), 10, 1, e, limit=1.0) for e in ERROR),
    }
    for name, found in faults.items():
        print(f"planted fault {'found' if found else 'NOT found'}: {name}")
    return 0 if ok and all(faults.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
