"""\"Run anyway\" (specification, 5.5): its 12 hours survive a restart, which
never starts them afresh. The pump has no clock while the power is off, so it counts running time only.

Each second is taken off and stored BEFORE it is used. Two copies are written in turn;
a power cut can tear the one being written. Then the older one counts. Times in s.
"""
import random
import sys

FULL = 12 * 3600


class Memory:
    def __init__(self):
        self.copies, self.seq = [(0, 0), (0, 0)], 0

    def write(self, value, torn=False):
        self.seq += 1
        self.copies[self.seq % 2] = None if torn else (self.seq, value)

    def read(self):
        good = [c for c in self.copies if c]
        self.seq = max(good)[0] if good else 0
        return max(good)[1] if good else 0


def play(seed, mean_on, mean_off, afresh=False, after=False, every=1):
    """Until the time is used up. Returns running time, time on the wall, restarts."""
    r, m = random.Random(seed), Memory()
    m.write(FULL)
    m.write(FULL)
    on = wall = cuts = 0.0
    while cuts < 40_000:
        left = FULL if afresh else m.read()
        if left <= 0:
            return on, wall, cuts
        life, used = r.expovariate(1 / mean_on), 0.0
        if after:
            used_up = left <= every * int(life / every)
            on, wall = on + life, wall + life
            m.write(max(0, left - every * int(life / every)))   # wrong: taken off only when used up
            if used_up:
                return on, wall, cuts
            cuts += 1
            continue
        while left > 0 and used < life:
            step = min(every, left)
            left -= step
            m.write(left, torn=used + 0.001 > life)
            used += step
        on += min(used, life)
        wall += min(used, life)
        if left <= 0:
            return on, wall, cuts
        off = r.expovariate(1 / mean_off)
        wall += off
        cuts += 1
    return on, wall, cuts                              # it would never end


def main():
    wrong = []
    print("restart about every   running time   on the wall   restarts")
    for mean_on, mean_off, n in ((10**9, 1, 1), (3600, 600, 20), (60, 5, 20), (10, 2, 3), (3600, 12 * 3600, 20)):
        runs = [play(s, mean_on, mean_off) for s in range(n)]
        on, wall, cuts = (max(x[i] for x in runs) for i in range(3))
        low = min(x[0] for x in runs)
        label = "never" if mean_on > 1e6 else f"{mean_on} s, off {mean_off} s"
        print(f"{label:21s} {low / 3600:5.2f}-{on / 3600:5.2f} h   up to {wall / 3600:6.1f} h   up to {cuts:.0f}")
        if on > FULL + 1.01 or cuts < 40_000 and any(x[0] < FULL - 1.01 * x[2] - 1 for x in runs):
            wrong.append(label)
    print("\nplanted faults")
    for name, bad in (
        ("a restart begins the 12 hours afresh", play(1, 3600, 60, afresh=True)[0] > 2 * FULL),
        ("a minute at a time, taken off afterwards", play(1, 3, 2, after=True, every=60)[0] > 2 * FULL),
    ):
        print(f"  {name}: {'found' if bad else 'NOT FOUND'}")
        if not bad:
            wrong.append(name)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
