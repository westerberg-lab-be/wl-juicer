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
    print("CLEAR while a check has failed")
    waits = [(8.0 * n, 8.0 * n + 2.5) for n in range(9)]              # looks 5.5 s for the light, presses again
    check("somebody who waits for the result never starts run anyway", clear(waits)[1] == 0)
    check("three presses with 1 s between them start it", clear([(0, 2.5), (3.5, 6), (7, 9.5)])[1] == 1)
    check("CLEAR works while PRIME is stuck", clear([(0, 3)], prime_low=True)[0] == 1)
    check("a short between the two wires clears nothing", clear([(5, 8)], prime_changes=[5.0, 8.0])[0] == 0)
    print("planted faults")
    check("no rule of two fills, found", prime_total(bad, limit=False)[0] > 10 * two)
    check("PRIME comes back by itself after 10 minutes, found", prime_total(bad, latch=False)[0] > 5 * two)
    check("10 s between the presses, found", clear(waits, window=10)[1] > 0)
    check("no 1 s of release, found", worst_old > 3 * prime(flicker(random.Random(6), 0.3, 0.1), 1e9) and worst_old > 40)
    check("any pressed PRIME blocks CLEAR, found", clear([(0, 3)], prime_low=True, any_level=True)[0] == 0)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
