"""PRIME and CLEAR (specification, 4.2 and 5.2) with broken wires and with people who
press again. PRIME: how much juice can a wire give that makes and breaks? CLEAR: who
starts "run anyway" without wanting it? Times in s.
"""
import random
import sys

TURNS, TURN, ML = 216, 0.060, 0.0653          # quarter turns a press, s and mL each


def prime(contact, end, released=1.0):
    """mL in `end` s. contact: (closed, open) times one after the other. A press counts only
    after `released` s without a break of being open; opening ends the movement."""
    t, ml, seen_open = 0.0, 0.0, released
    for closed, opened in contact:
        if t >= end:
            break
        if seen_open >= released:
            ml += min(closed, TURNS * TURN) / TURN * ML
        seen_open = opened
        t += closed + opened
    return ml / t * 60 if t else 0


def prime_total(contact, limit=True, latch=True):
    """The owner's rule: two fills within 10 minutes, then CLEAR first. Returns the mL in all,
    the time, and the most mL in any 10 minutes (by the start of each press)."""
    t, seen_open, waits, last = 0.0, 1.0, False, []
    total = most = 0.0
    for closed, opened in contact:
        last = [(at, n) for at, n in last if at > t - 600]
        left = 2 * TURNS - sum(n for _, n in last)
        if waits and not latch and left > 0:
            waits = False
        if seen_open >= 1.0 and not waits:
            n = min(closed / TURN, TURNS, left if limit else TURNS)
            total += n * ML
            last.append((t, n))
            most = max(most, sum(n for _, n in last) * ML)
            waits = limit and n >= left - 1e-6
        seen_open = opened
        t += closed + opened
    return total, t, most


def two_windows(contact, slow=None, turns=TURNS, clears=()):
    """The owner's rule and, NOT IN THE DESIGN, a second, slow window: `slow` = (fills, s).
    contact: (start, closed). CLEAR at the times `clears` empties both counts [assumed].
    Returns the mL in all, the most mL in any hour, when PRIME begins to wait, and the
    presses that gave less than they asked for."""
    rules = [(2, 600)] + ([slow] if slow else [])
    clears, given, waits, first, cut = sorted(clears), [], False, None, 0
    since, end = -1e9, -1e9
    for at, closed in contact:
        while clears and clears[0] <= at:
            since, waits = clears.pop(0), False
        if at - end < 1.0:
            end = at + closed
            continue
        end = at + closed
        lefts = [n * turns - sum(q for a, q in given if a > max(at - s, since)) for n, s in rules]
        want = min(closed / TURN, turns)
        q = 0 if waits else min(want, *lefts)
        cut += q < want - 1e-6
        if q:
            given.append((at, q))
        if not waits and q >= min(lefts) - 1e-6:
            waits, first = True, at if first is None else first
    hour = max((sum(q for a, q in given if at <= a < at + 3600) for at, _ in given), default=0)
    return sum(q for _, q in given) * ML, hour * ML, first, cut


def worst_wire(slow, turns=TURNS, hours=48):
    """The most mL an hour that a regular wire can go on giving without ever being caught:
    contacts of any length, in groups, one group each period."""
    best = 0, None
    full = turns * TURN
    for closed in (full / 4, full / 2 - 0.06, full / 2, full - 0.06, full):
        for group in (1, 2, 3, 4, 7, 8):
            for gap in (1.0, 120.0, 301.0, 601.0):
                for period in (301, 601, 901, 1201, 1801, 3601, 7201, 14401):
                    if group * (closed + gap) > period:
                        continue
                    c = [(k * period + g * (closed + gap), closed)
                         for k in range(int(hours * 3600 / period)) for g in range(group)]
                    ml, _, first, _ = two_windows(c, slow, turns)
                    if first is None and ml / hours > best[0]:
                        best = ml / hours, (round(closed, 1), group, gap, period)
    return best


# What staff do with PRIME and PURGE: minutes. Every press a whole fill, the most it can be.
SESSIONS = {
    "fill, 3 h of work, purge": [0, 180],
    "same, with a tube change (purge, fill) in the middle": [0, 90, 92, 180],
    "same, and every fill pressed twice": [0, 1, 90, 92, 93, 180],
    "45 min with a tube change": [0, 20, 22, 45],
    "45 min with a tube change, every fill pressed twice": [0, 1, 20, 22, 23, 45],
    "three animals, 30 min each, fill and purge each time": [0, 28, 30, 58, 60, 88],
    "rinse after the session: purge, fill, purge, fill, purge": [0, 2, 4, 6, 8],
    "one hour: fill, topped up after 15 and 30 min, purge": [0, 15, 30, 45],
    "not normal: five whole fills, 12 min apart": [0, 12, 24, 36, 48],
}


def session(minutes, slow):
    """How often CLEAR is needed. Staff clear as soon as a press gives nothing or too little."""
    clears = []
    while True:
        presses = [(60.0 * m, TURNS * TURN) for m in minutes]
        for n in range(1, len(presses) + 1):
            if two_windows(presses[:n], slow, clears=clears)[3]:
                clears.append(presses[n - 1][0] - 5)
                break
        else:
            return len(clears)


def slow_window(check):
    print("a second, slow window (NOT in the design, a question for the owner)")
    out = {}
    for slow in (None, (3, 3600), (4, 3600), (6, 3600), (6, 14400)):
        (a, how), (b, _) = worst_wire(slow), worst_wire(slow, 240)
        name = f"{slow[0]} fills in {slow[1] // 3600} h" if slow else "as designed, 2 in 10 min only"
        need = [session(m, slow) for m in SESSIONS.values()]
        out[slow] = a, need
        print(f"  {name}: at most {a:.0f} mL an hour go on ({b:.0f} after the weighing), {a / 60:.2f} a minute; "
              f"CLEARs per session {need}; worst wire {how}")
    for n, name in enumerate(SESSIONS):
        print(f"    session {n + 1}: {name}")
    ml, _, first, _ = two_windows([(300.9 * k, 12.9) for k in range(500)], (4, 3600))
    print(f"  the wire that isn't caught today, with 4 fills in an hour: {ml:.0f} mL, then PRIME waits, after {first / 60:.0f} min")
    old, new = out[None], out[(4, 3600)]
    check("today about 170 mL an hour", 165 < old[0] < 171)
    check("with four fills in an hour never more than four fills in any hour", all(
        two_windows(c, (4, 3600))[1] <= 4 * TURNS * ML + 0.01 for c in (
            list(random_wire(random.Random(s), m)) for s in range(60) for m in (60, 300, 900))))
    check("and about 56 mL an hour can still go on", 55 < new[0] < 57)
    check("with four in an hour no normal session needs one CLEAR more", new[1][:-1] == old[1][:-1])
    check("five whole fills 12 minutes apart do need one", new[1][-1] == old[1][-1] + 1)
    check("with three in an hour a session topped up twice needs one", out[(3, 3600)][1][7] == old[1][7] + 1)
    return out


def random_wire(r, mean):
    at = 0.0
    for _ in range(200):
        closed = min(r.expovariate(1 / 8), 40)
        yield at, closed
        at += closed + r.expovariate(1 / mean)


def flicker(r, closed, opened, n=4000):
    return [(r.expovariate(1 / closed), r.expovariate(1 / opened)) for _ in range(n)]


def clear(presses, window=2.0, prime_changes=(), any_level=False, prime_low=False):
    """presses: (down, up). Returns single clears and "run anyway"s; a check has failed all the time."""
    single = forced = row = 0
    last = -1e9
    for down, up in presses:
        void = any(down - 0.1 <= x <= up + 0.1 for x in prime_changes) or any_level and prime_low
        if not 2 <= up - down <= 10 or void:
            row = 0
            continue
        row = row + 1 if row and down - last <= window else 1
        last, single = up, single + 1
        if row == 3:
            forced, row = forced + 1, 0
    return single, forced


def main():
    wrong = []

    def check(name, ok):
        print(f"  {name}: {'yes' if ok else 'NO'}")
        if not ok:
            wrong.append(name)

    r = random.Random(4)
    print("PRIME wire that makes and breaks, mL a minute")
    worst_new = worst_old = 0
    for closed, opened in ((0.05, 0.05), (0.3, 0.1), (1, 0.1), (5, 0.1), (5, 1), (13, 0.1), (13, 2)):
        w = flicker(r, closed, opened)
        a, b = prime(w, 1e9), prime(w, 1e9, released=0)
        worst_new, worst_old = max(worst_new, a), max(worst_old, b)
        print(f"  closed {closed:5.2f}, open {opened:4.2f} on average: {a:5.1f}, without the 1 s rule {b:5.1f}")
    least = prime([(13.0, 1.0)] * 100, 1e9)
    print(f"  worst: closed 13 s, open 1 s, again and again: {least:.1f}")
    check("a fast flicker gives less than 2 mL a minute", prime(flicker(random.Random(6), 0.05, 0.05), 1e9) < 2)
    check("the worst wire still gives juice again and again", least > 50)
    bad = [(13.0, 1.0)] * 1000
    two = prime_total(bad)[0]
    print(f"  the same with the owner's rule, CLEAR after two fills: {two:.1f} mL, then nothing until CLEAR")
    check("at most two fills", two <= 2 * TURNS * ML + 0.01)
    check("and so for every random wire, in any 10 minutes", all(
        prime_total(flicker(random.Random(s), a, b, 300))[2] <= 2 * TURNS * ML + 0.01
        for s in range(200) for a, b in ((5, 1), (13, 2), (13, 20), (8, 200))))
    ml, t, _ = prime_total([(12.9, 288.0)] * 100)
    print(f"  not caught: one contact of 12.9 s about every 5 minutes: {ml / t * 60:.1f} mL a minute, {ml / t * 3600:.0f} mL an hour")
    check("as the text says, 2.8 mL a minute", 2.7 < ml / t * 60 < 2.9)
    slow_window(check)
    print("CLEAR while a check has failed")
    waits = [(8.0 * n, 8.0 * n + 2.5) for n in range(9)]              # looks 5.5 s for the light, presses again
    check("somebody who waits for the result never starts run anyway", clear(waits)[1] == 0)
    check("three presses with 1 s between them start it", clear([(0, 2.5), (3.5, 6), (7, 9.5)])[1] == 1)
    check("CLEAR works while PRIME is stuck", clear([(0, 3)], prime_low=True)[0] == 1)
    check("a short between the two wires clears nothing", clear([(5, 8)], prime_changes=[5.0, 8.0])[0] == 0)
    print("planted faults")
    check("no rule of two fills, found", prime_total(bad, limit=False)[0] > 10 * two)
    check("PRIME comes back by itself after 10 minutes, found", prime_total(bad, latch=False)[0] > 5 * two)
    rare = [(1201.0 * k, TURNS * TURN) for k in range(100)]
    check("a slow window that isn't there, found", two_windows(rare)[0] > 1000 and two_windows(rare, (3, 3600))[0] < 50)
    check("10 s between the presses, found", clear(waits, window=10)[1] > 0)
    check("no 1 s of release, found", worst_old > 3 * prime(flicker(random.Random(6), 0.3, 0.1), 1e9) and worst_old > 40)
    check("any pressed PRIME blocks CLEAR, found", clear([(0, 3)], prime_low=True, any_level=True)[0] == 0)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
