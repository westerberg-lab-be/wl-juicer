"""The lock `stuck`: the reward line high for 1 s or longer, for the third time in
10 minutes (specification, 5.2). Steps of 1 ms; the rules of the text, not a circuit.

A time counts when the line has been high for 1 s, whatever the pump is doing. The
next one can count only after the line has been low for 1 s. Breaks and flashes under
3 ms are ignored, as in the request filter.
"""
import random
import sys

DARK, LOW, TEST = 3400, 1000, 100        # ms: dark, quiet line, rest of the self-test
WINDOW = 600_000


class Pump:
    def __init__(self, need_low=True, only_ready=False, times=3, window=WINDOW):
        self.k = need_low, only_ready, times, window
        self.t = 0
        self.raw_run, self.raw, self.line = 0, False, False
        self.high = self.low = 0
        self.ready, self.dark = True, 0
        self.free, self.events, self.doses, self.locked = True, [], 0, None

    def step(self, raw):
        need_low, only_ready, times, window = self.k
        self.t += 1
        self.raw_run = self.raw_run + 1 if raw == self.raw else 1
        self.raw = raw
        edge = False
        if self.raw_run >= 3 and self.line != raw:
            self.line, edge = raw, raw
        self.high = self.high + 1 if self.line else 0
        self.low = 0 if self.line else self.low + 1
        if edge and self.ready and not self.locked:
            self.doses += 1
        if self.low >= LOW or not need_low and self.low:
            self.free = True
        if self.high >= 1000:
            if self.free and (self.ready or not only_ready) and not self.locked:
                self.free = False
                self.events = [e for e in self.events if self.t - e < window] + [self.t]
                if len(self.events) >= times:
                    self.locked = self.t
            self.ready, self.dark = False, self.t if self.ready else self.dark
        if not self.ready and not self.locked and self.t - self.dark >= DARK + LOW + TEST \
                and self.low >= LOW + TEST:
            self.ready = True


def play(pattern, minutes=12, **k):
    p = Pump(**k)
    for t in range(int(minutes * 60_000)):
        p.step(pattern(t, p))
    return p


def slow_pair(extra):
    """wl-sync's slow pairs as we read them: high as soon as the light is on, until
    `extra` ms after the pump has gone dark."""
    def f(t, p):
        return p.ready or t - p.dark < extra
    return f


def bursts(start, high, period, n):
    return lambda t, p: any(0 <= t - start - i * period < high for i in range(n))


def room(level, seed=1):
    """An open receiver in lamps at 100 Hz: high for `level` of each 10 ms, 0.5 ms jitter."""
    r = random.Random(seed)
    return lambda t, p: (t + r.random() - 0.5) % 10 < 10 * level


def flicker(seed):
    """A bad plug: highs and lows of random length, 1 ms to 4 s, for 12 minutes."""
    r, state = random.Random(seed), dict(until=0, v=False)

    def f(t, p):
        if t >= state["until"]:
            state["v"], state["until"] = not state["v"], t + 10 ** r.uniform(0, 3.6)
        return state["v"]
    return f


CASES = {        # pattern, must it lock (None: either)
    "slow pair, line falls with the light": (slow_pair(0), True),
    "slow pair, line falls 2.9 s later": (slow_pair(2900), True),
    "line stuck high for good": (lambda t, p: t > 5000, False),
    "one hold of 5 min": (bursts(5000, 300_000, 1, 1), False),
    "one hold with a break of 0.5 s every 2 s": (bursts(5000, 1500, 2000, 100), False),
    "two holds of 10 s in 10 min": (bursts(5000, 10_000, 200_000, 2), False),
    "three holds of 10 s in 10 min": (bursts(5000, 10_000, 200_000, 3), True),
    "three holds, one every 5.1 min": (bursts(5000, 10_000, 306_000, 3), False),
    "three holds of 0.9 s": (bursts(5000, 900, 20_000, 3), False),
    "kiosk: 10 ms every 70 ms": (bursts(5000, 10, 70, 137), False),
    "staff button: 13 ms, 200 presses": (bursts(5000, 13, 500, 200), False),
    "room light, steady": (lambda t, p: t > 5000, False),
    "room light, lamps at 100 Hz, half": (room(0.5), False),
    "room light, lamps at 100 Hz, nearly all": (room(0.9), False),
    "room light switched three times, 30 s each": (bursts(5000, 30_000, 60_000, 3), True),
}


def main():
    wrong = []
    print(f"{'case':46s} doses  locked at")
    for name, (pattern, want) in CASES.items():
        p = play(pattern)
        print(f"{name:46s} {p.doses:5d}  {f'{p.locked / 1000:.1f} s' if p.locked else '-'}")
        if bool(p.locked) != want or want and name.startswith("slow") and p.doses != 3:
            wrong.append(name)
    print("(the queue and the minute limit aren't in this model: lamps that flicker end in `limit`)")
    runs = [play(flicker(s)) for s in range(12)]
    print("bad plug, 12 random series: locked in", sum(bool(p.locked) for p in runs),
          "| doses", min(p.doses for p in runs), "to", max(p.doses for p in runs))
    p = play(slow_pair(0), minutes=1, times=99)
    print(f"slow pair without the lock: {p.doses} doses in a minute")
    print("\nplanted faults")
    for name, change, case in (
        ("a break counts as a new time", dict(need_low=False), "one hold with a break of 0.5 s every 2 s"),
        ("counts only to four", dict(times=4), "slow pair, line falls with the light"),
        ("never forgets a time", dict(window=10**9), "three holds, one every 5.1 min"),
        ("counts only while ready, forgets after 60 s", dict(only_ready=True, window=60_000), "three holds of 10 s in 10 min"),
    ):
        pattern, want = CASES[case]
        q = play(pattern, **change)
        found = bool(q.locked) != want or q.doses != play(pattern).doses
        print(f"  {name}: {case}: {'found' if found else 'NOT FOUND'}")
        if not found:
            wrong.append(name)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
