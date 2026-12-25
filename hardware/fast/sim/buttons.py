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
    """The owner's rule: two fills within 10 minutes, then CLEAR first. Only a third press that
    really comes and asks for more than is left makes PRIME wait. Returns the mL in all,
    the time, and the most mL in any 10 minutes (by the start of each press)."""
    t, seen_open, waits, last = 0.0, 1.0, False, []
    total = most = 0.0
    for closed, opened in contact:
        last = [(at, n) for at, n in last if at > t - 600]
        left = 2 * TURNS - sum(n for _, n in last)
        if waits and not latch and left > 0:
            waits = False
        if seen_open >= 1.0 and not waits:
            want = min(closed / TURN, TURNS)
            n = min(want, left) if limit else want
            total += n * ML
            last.append((t, n))
            most = max(most, sum(n for _, n in last) * ML)
            waits = limit and n < want - 1e-6
        seen_open = opened
        t += closed + opened
    return total, t, most


def windows(contact, slow=(), turns=TURNS, clears=(), rule="press", log=None):
    """The owner's rule: two fills in 10 minutes, and the slow windows `slow` = ((fills, s), ...).
    In the design (the owner, 2026-12-25): 4 in 1 h and 6 in 4 h.
    contact: (start, closed), in seconds with power. CLEAR at the times `clears` empties
    every count [assumed]. PRIME begins to wait
      rule "press":  when a press asks for more than is left (the design);
      rule "used":   as soon as two fills are used up (until 2026-12-25);
      rule "whole":  only when a press gets nothing at all.
    Returns the mL in all, the most mL in any hour, when PRIME begins to wait, and the
    presses that gave less than they asked for."""
    rules = [(2, 600), *slow]
    keep = max(s for _, s in rules)
    clears, given, live, waits, first, cut = sorted(clears), [], [], False, None, 0
    since, end = -1e9, -1e9
    for at, closed in contact:
        while clears and clears[0] <= at:
            since, waits = clears.pop(0), False
        fresh, end = at - end >= 1.0, at + closed
        if not fresh:
            continue
        live = [(a, q) for a, q in live if a > max(at - keep, since)]
        left = min(n * turns - sum(q for a, q in live if a > at - s) for n, s in rules)
        want = min(closed / TURN, turns)
        q = 0 if waits else min(want, left)
        short = q < want - 1e-6
        cut += short
        if q:
            given.append((at, q))
            live.append((at, q))
            if log is not None:
                log.append((at, q))
        if not waits and {"press": short, "used": q >= left - 1e-6, "whole": short and q < 1e-6}[rule]:
            waits, first = True, at if first is None else first
    hour = max((sum(q for a, q in given if at <= a < at + 3600) for at, _ in given), default=0)
    return sum(q for _, q in given) * ML, hour * ML, first, cut


def worst_wire(slow, turns=TURNS, hours=24, rule="press"):
    """Regular wires: contacts of any length, in groups, one group each period. Returns the
    most mL an hour from one that is never caught, and the most mL in all from one that is."""
    on = caught = 0
    full = turns * TURN
    for closed in (full / 4, full / 2, full - 0.06, full):
        for group in (1, 2, 3, 4, 6):
            for gap in (1.0, 301.0, 601.0):
                for period in (200, 301, 601, 901, 1201, 2401, 3601, 7201, 14401):
                    if group * (closed + gap) > period:
                        continue
                    c = [(k * period + g * (closed + gap), closed)
                         for k in range(int(hours * 3600 / period)) for g in range(group)]
                    ml, _, first, _ = windows(c, slow, turns, rule=rule)
                    if first is None:
                        on = max(on, ml / hours)
                    else:
                        caught = max(caught, ml)
    return on, caught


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
    "four animals, 30 min each, fill and purge each time": [0, 28, 30, 58, 60, 88, 90, 118],
    "four animals, an hour each, fill and purge each time": [0, 58, 60, 118, 120, 178, 180, 238],
    "2.4 mm line, every fill and purge takes two presses; one tube change": [0, 1, 90, 91, 93, 94, 180, 181],
    "not normal: five whole fills, 12 min apart": [0, 12, 24, 36, 48],
}


def session(minutes, slow, rule="press", days=1, off=False):
    """How often CLEAR is needed. Staff clear as soon as a press gives nothing or too little.
    off: the pump is switched off 1 minute after the last press of the day and on again 1 minute
    before the first of the next. It can't know the time in between, so that counts as none."""
    day = minutes[-1] + 2 if off else 1440
    presses = [(60.0 * (m + d * day), TURNS * TURN) for d in range(days) for m in minutes]
    clears = []
    for n in range(1, len(presses) + 1):
        if windows(presses[:n], slow, clears=clears, rule=rule)[3]:
            clears.append(presses[n - 1][0] - 1)
    return len(clears)


HOUR4, LONG6 = (4, 3600), (6, 14400)
FORMS = {"10 minutes alone": (), "and 4 fills in 1 h": (HOUR4,), "and 6 fills in 4 h": (LONG6,),
         "and both": (HOUR4, LONG6)}


def slow_window(check):
    print("the owner's rule with and without the slow windows; the design has both")
    wire = [(300.9 * k, 12.9) for k in range(400)]
    out = {}
    for name, slow in FORMS.items():
        (on, caught), (on2, caught2) = worst_wire(slow), worst_wire(slow, 240)
        ml, _, first, _ = windows(wire, slow)
        need = [session(m, slow) for m in SESSIONS.values()]
        week = [session(m, slow, days=5, off=True) for m in SESSIONS.values()]
        out[name] = on, on2, caught, caught2, need, week, ml, first
        ends = f"ends after {ml:.0f} mL, {first / 60:.0f} min" if first is not None else "goes on"
        print(f"  {name}: a caught wire gives at most {caught:.0f} mL ({caught2:.0f} after the weighing); one that isn't "
              f"caught {on:.0f} mL an hour ({on2:.0f}); 12.9 s every 5 min {ends}")
        print(f"    CLEARs in each session {need}; in five days, pump off in between {week}")
    for n, name in enumerate(SESSIONS):
        print(f"    session {n + 1}: {name}")
    print(f"    as before 2026-12-25, one day: {[session(m, (), 'used') for m in SESSIONS.values()]}")
    alone, hour4, long6, both = out.values()
    cap = 12 * TURNS * ML
    fast = [[(k * (closed + opened), closed) for k in range(400)] for closed in (13.0, 14.4, 20.0) for opened in (1, 5, 60, 270)]
    check("the 10 minutes alone: a wire with three whole contacts in 10 minutes ends after 28 mL, 31 after the weighing", all(
        windows(c)[2] is not None and windows(c)[0] < 28.3 and windows(c, turns=240)[0] < 31.4 for c in fast))
    old, old2 = worst_wire((), rule="used"), worst_wire((), 240, rule="used")
    print(f"    the rule before 2026-12-25: caught at most {old[1]:.0f} mL ({old2[1]:.0f}), not caught {old[0]:.0f} mL an hour ({old2[0]:.0f})")
    pairs = [(601.0 * k + g * 14.0, 12.96) for k in range(100) for g in (0, 1)]
    print(f"    two whole contacts every 10 min: before {windows(pairs, rule='used')[0]:.0f} mL in all, now {windows(pairs)[1]:.0f} mL an hour, not caught")
    check("and at most 169 mL an hour, 188 after the weighing, from one that isn't", 165 < alone[0] <= cap and alone[1] <= 188.1)
    check("random wires too: never more than twelve fills in an hour", all(
        windows(list(random_wire(random.Random(s), m)))[1] <= cap + 0.01 for s in range(60) for m in (5, 60, 300, 900)))
    check("4 in 1 h: never more than four fills in any hour", all(
        windows(list(random_wire(random.Random(s), m)), (HOUR4,))[1] <= 4 * TURNS * ML + 0.01
        for s in range(60) for m in (5, 60, 300, 900)))
    check("a tube change doesn't block the final purge", alone[4][1] == alone[4][3] == 0)
    check("it did before", session(SESSIONS["45 min with a tube change"], (), "used") == 1)
    both_ = FORMS["and both"]
    for turns in (TURNS, 240):
        most = {600: 0, 3600: 0, 14400: 0}
        for s in range(1000):
            for m in (30, 400, 1500):
                given = []
                windows(list(random_wire(random.Random(s), m)), both_, turns, log=given)
                for width in most:
                    most[width] = max(most[width], ML * max(
                        (sum(q for a, q in given if at <= a < at + width) for at, _ in given), default=0))
        print("    3,000 random wires, " + ", ".join(f"{v:.1f} mL in any {w // 60} min" for w, v in most.items()))
        check("both: never more than 2, 4 and 6 fills", all(
            most[w] <= n * turns * ML + 0.01 for w, n in ((600, 2), (3600, 4), (14400, 6))))
    patient = [(14400.0 * d + 601.0 * k + (1800 if k > 3 else 0), 12.96) for d in range(6) for k in range(6)]
    ml, hour, first, _ = windows(patient + [(patient[-1][0] + 60.0 * k, 12.96) for k in (1, 2)], both_)
    print(f"    a patient wire, six fills every 4 hours for a day: {windows(patient, both_)[0]:.0f} mL, "
          f"{'not caught' if windows(patient, both_)[2] is None else 'caught'}; caught only when it asks for more, {ml:.0f} mL")
    check("a patient wire isn't caught", windows(patient, both_)[2] is None and ml > 500 and first is not None)
    check("four animals need one CLEAR more, three don't", [both[4][n] - alone[4][n] for n in (5, 8, 9)] == [0, 1, 1])
    row = [(200.0 * k, 12.0) for k in range(400)]
    check("12 s every 200 s: caught when a press that is cut short counts as refused", windows(row)[2] is not None)
    check("without that it is never caught, found", windows(row, rule="whole")[2] is None)
    return out


def held(presses, length_from, length=TURNS, real=True, end=60.0, dt=0.01):
    """The FPGA's side of a length that is 0 until `length_from` s (property 27): after `fill` until
    CLEAR, or after a start until the first frame. presses: (down, up).
    real: the 1 s of release is measured at the real button; else a button counts as released
    while the length is 0. Returns the mL given."""
    released, last, turning, turns = 0.0, False, False, 0.0
    for k in range(int(end / dt)):
        t = k * dt
        down = any(a <= t < b for a, b in presses)
        if not real and t < length_from:
            down = False
        if down and not last and released >= 1.0 and t >= length_from:
            turning = True
        turning = turning and down and turns < length
        turns += dt / TURN if turning else 0
        released = 0.0 if down else released + dt
        last = down
    return turns * ML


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
    print("a button held when the length stops being 0")
    check("latched PURGE or a stuck wire at CLEAR: nothing starts", held([(5, 60)], 20) == 0)
    check("nor at a start with PRIME stuck, before the first frame", held([(0, 60)], 0.7) == 0)
    check("nor if it was let go for less than 1 s", held([(5, 19.5), (20.4, 60)], 20) == 0)
    check("let go for 1 s and pressed again, it gives its fill", 14 < held([(5, 19.5), (21, 60)], 20) < 14.3)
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
    check("a slow window that isn't there, found", windows(rare)[0] > 1000 and windows(rare, ((2, 3600),))[0] < 50)
    check("10 s between the presses, found", clear(waits, window=10)[1] > 0)
    check("released while the length is 0: a whole fill by itself, found", min(held([(5, 60)], 20, real=False), held([(0, 60)], 1.5, real=False)) > 14)
    check("no 1 s of release, found", worst_old > 3 * prime(flicker(random.Random(6), 0.3, 0.1), 1e9) and worst_old > 40)
    check("any pressed PRIME blocks CLEAR, found", clear([(0, 3)], prime_low=True, any_level=True)[0] == 0)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
