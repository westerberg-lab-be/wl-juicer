"""After a missing dose, or a dose cut off by the supply, the pump tries again by itself,
at growing intervals (specification, 5.2). How much can be booked as given that the
animal didn't get, and does the kiosk's own waiting add to the pump's?

Steps of one event; the rules of the text, not a circuit. Times in s.
"""
import random
import sys

STEPS = 0, 10, 20, 40, 60        # shortest time from a miss to the next light
READY = 5                        # dark, quiet line, self-test: never shorter
FORGET = 100                     # confirmed doses in a row that start the ladder again
UL = 0.065, 0.0725               # mL per dose: likely, largest


class Pump:
    def __init__(self, ladder=True, stored=True, refusal_is_miss=False):
        self.ladder, self.stored, self.refusal_is_miss = ladder, stored, refusal_is_miss
        self.t = self.ready_at = 0.0
        self.step = self.good = 0
        self.given = self.unknown = self.refused = 0
        self.alert = False

    def miss(self, t, cut=False):
        self.unknown += 1
        self.alert, self.good = True, 0
        if cut and not self.stored:
            self.step = 0
        wait = STEPS[min(self.step, len(STEPS) - 1)] if self.ladder else 0
        self.step += 1
        self.ready_at = t + max(READY, wait)

    def ask(self, t, result):
        """One dose asked for at t. result: 'ok', 'miss', 'cut'."""
        if t < self.ready_at:
            self.refused += 1
            if self.refusal_is_miss:
                self.miss(t)
            return False
        if result == "ok":
            self.given += 1
            self.good += 1
            if self.good >= FORGET:
                self.step, self.alert = 0, False
        else:
            self.miss(t, result == "cut")
        return True


def chair(hours, result, every=0.0708, **k):
    """A sender that wants juice all the time, and waits for the light."""
    p, t, n = Pump(**k), 0.0, 0
    while t < hours * 3600:
        t = max(t, p.ready_at)
        p.ask(t, result(n))
        n += 1
        t += every
    return p


def kiosk(hours, wait, together=True, eager=False, **k):
    """The kiosk's program waits its own time after a miss, then until the pump is ready.
    The minute limit isn't in this model.
    Together: both waits begin at the miss. Eager: it also asks while the pump is dark."""
    p, t = Pump(**k), 0.0
    while t < hours * 3600:
        if eager and t < p.ready_at:
            p.ask(t, "miss")
            t += 1
            continue
        t = max(t, p.ready_at)
        p.ask(t, "miss")
        t = t + 1 if eager else t + wait if together else p.ready_at + wait
    return p


def main():
    wrong = []

    def check(name, ok):
        if not ok:
            wrong.append(name)

    show = lambda p, h: f"{p.unknown / h:6.0f} doses an hour, {p.unknown / h * UL[0]:5.1f} mL ({p.unknown / h * UL[1]:.1f} at the largest dose)"
    always, r = (lambda n: "miss"), random.Random(3)
    p1, p8 = chair(1, always), chair(8, always)
    print("every dose misses, first hour       ", show(p1, 1))
    print("every dose misses, mean of 8 hours  ", show(p8, 8))
    check("about 4 mL an hour", p1.unknown * UL[0] < 4.3 and p1.alert)
    c = chair(1, lambda n: "cut")
    print("every dose cut off by the supply    ", show(c, 1))
    check("cuts like misses", c.unknown == p1.unknown)
    for share in (0.5, 0.1, 0.02, 0.005):
        q = chair(4, lambda n: "miss" if r.random() < share else "ok")
        print(f"one dose in {1 / share:3.0f} misses               ", show(q, 4), f"| {q.unknown / (q.given + q.unknown):.1%} of the record")
        check(f"share {share}", q.unknown / 4 < 62 or q.unknown < 0.03 * q.given)
    print("\nkiosk, every dose misses, its own wait")
    for wait in (0, 30, 60, 120):
        k = kiosk(8, wait)
        s = kiosk(8, wait, together=False)
        print(f"  {wait:3d} s: {3600 * 8 / k.unknown:5.1f} s from try to try, {k.refused} refused | one wait after the other: {3600 * 8 / s.unknown:5.1f} s")
        check(f"kiosk {wait}", k.refused == 0 and 3600 * 8 / k.unknown < max(wait, 60) + 1)
    e = kiosk(8, 60, eager=True)
    print(f"  asks every second while the pump is dark: {e.refused} refused, {e.unknown / 8:.0f} misses an hour")
    check("a refusal is no miss", e.unknown <= p8.unknown)

    print("\nplanted faults")
    for name, bad in (("no growing intervals", chair(1, always, ladder=False).unknown > 2 * p1.unknown),
                      ("the step is lost with the power", chair(1, lambda n: "cut", stored=False).unknown > 2 * c.unknown),
                      ("a refusal counts as a miss", kiosk(8, 60, eager=True, refusal_is_miss=True).unknown > 2 * e.unknown)):
        print(f"  {name}: {'found' if bad else 'NOT FOUND'}")
        check(name, bad)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
