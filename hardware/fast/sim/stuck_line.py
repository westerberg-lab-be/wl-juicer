"""The lock `stuck`: the reward line high for 1 s or longer, for the third time in
10 minutes (specification, 5.2). Steps of 1 ms; the rules of the text, not a circuit.

A time counts when the FPGA reports that it went dark because of a high line, or when
the microcontroller itself has seen the line high for 1 s: whichever comes first, once
per time. The next one can count after 1 s of low line, or once the pump is ready again.
Each chip has its own clock. Breaks and flashes under 3 ms are ignored.
"""
import random
import sys

DARK, LOW, TEST = 3400, 1000, 100        # ms: dark, quiet line, rest of the self-test
WINDOW = 600_000


class Pump:
    def __init__(self, need_low=True, only_ready=False, times=3, window=WINDOW, report=True, rearm=True,
                 slow=1.0):
        self.k = need_low, only_ready, times, window
        self.report, self.rearm, self.second = report, rearm, 1000 * slow   # the microcontroller's own second
        self.lows = []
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
        if self.line and self.low:
            self.lows.append(self.low)
        self.low = 0 if self.line else self.low + 1
        if edge and self.ready and not self.locked:
            self.doses += 1
        if self.low >= self.second or not need_low and self.low or self.rearm and self.ready and not self.line:
            self.free = True
        if self.report and self.high >= 1000 and self.ready or self.high >= self.second:
            if self.free and (self.ready or not only_ready) and not self.locked:
                self.free = False
                self.events = [e for e in self.events if self.t - e < window] + [self.t]
                if len(self.events) >= times:
                    self.locked = self.t
        if self.high >= 1000:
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
    """wl-sync's slow pairs: high as soon as the light is on, until `extra` ms after the
    pump has gone dark. Its simulation, reviewed there: 1.94 to 2.96 s, then low for about 1.2 s or longer."""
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
    "slow pair, line falls 1.94 s later": (slow_pair(1940), True),
    "slow pair, line falls 2.96 s later": (slow_pair(2960), True),
    "high 2.94 s, low only 1.2 s, again and again": (bursts(5000, 2940, 4140, 100), True),
    "high 3.96 s, low only 1.2 s, again and again": (bursts(5000, 3960, 5160, 100), True),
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
    print("two clocks: the microcontroller's second is longer than the FPGA's; slow pairs, locked at")
    for slow in (1.0, 1.0001, 1.02, 1.2, 1.4):
        row = [play(slow_pair(e), 2, slow=slow) for e in (0, 1940, 2960)]
        old = [play(slow_pair(e), 2, slow=slow, report=False, rearm=False) for e in (0, 1940, 2960)]
        show = lambda ps: " ".join(f"{q.locked / 1000:5.1f}" if q.locked else "never" for q in ps)
        print(f"  {slow - 1:6.2%}: {show(row)} | with the earlier rule {show(old)}")
        if any(q.doses != 3 or not q.locked for q in row):
            wrong.append(f"two clocks {slow}")
    p = play(slow_pair(2960), 2, times=99)
    print(f"shortest low between two times in our model: {min(p.lows[1:]) / 1000:.2f} s")
    p = play(slow_pair(0), minutes=1, times=99)
    print(f"slow pair without the lock: {p.doses} doses in a minute")
    print("\nplanted faults")
    for name, change, case in (
        ("a break counts as a new time", dict(need_low=False), "one hold with a break of 0.5 s every 2 s"),
        ("counts only to four", dict(times=4), "slow pair, line falls with the light"),
        ("never forgets a time", dict(window=10**9), "three holds, one every 5.1 min"),
        ("own second only, clock 2 % slow", dict(report=False, slow=1.02), "slow pair, line falls with the light"),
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
