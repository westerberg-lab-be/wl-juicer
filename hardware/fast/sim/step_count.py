"""The microcontroller counts the commanded steps itself (specification, 5.1).

LEG_A1 and LEG_B1 go to a timer in encoder mode; every ms the program adds up how far the
count has moved, forward or back. That needs no encoder. Shown here:
1. Which patterns on the four legs can turn the motor without being counted? Every pattern.
2. The legs go high together after a movement and come back before the next. Does that
   disturb the count? The count at both edges of "run" is copied by the timers themselves.
3. What is left of the extra juice when the encoder has failed (with run_watch.py).
4. Does the count notice that it has failed itself?
5. Both phases switched at the same moment: count minus place in the ring, modulo 4 (ring()).

Commanded steps only; nothing is measured.
"""
import itertools
import random
import sys

from run_watch import AHEAD, COAST, ML, healthy, pump, turning_on

LEGS = list(itertools.product((0, 1), repeat=4))              # A1, A2, B1, B2
RING = [(1, 0, 1, 0), (0, 1, 1, 0), (0, 1, 0, 1), (1, 0, 0, 1)]   # full steps, forward
ANGLE = {(1, 0): 0, (1, 1): 1, (0, 1): 2, (-1, 1): 3, (-1, 0): 4, (-1, -1): 5, (0, -1): 6, (1, -1): 7}


def field(legs):
    """Where the field points, in half steps, or None without current."""
    return ANGLE.get((legs[0] - legs[1], legs[2] - legs[3]))


def least_counted(half_turns, at_once, one_in=1):
    """The motor follows the field, to the nearer side. Is there a pattern that turns it on and on
    with fewer counts than steps? Returns the most steps turned above the steps counted, or None if
    that has no end. half_turns: the field may jump to the opposite side and the motor goes on
    [possible only if it is turning already]; then only one step in `one_in` must be counted.
    at_once: both lines may change within the same clock, and nothing is counted then."""
    nodes = [(legs, r) for legs in LEGS for r in range(8) if field(legs) in (None, r)]
    best = {n: 0.0 for n in nodes}
    for _ in range(len(nodes) + 1):
        changed = False
        for (legs, r), have in list(best.items()):
            for new in LEGS:
                goal = field(new)
                move = 0 if goal is None else (goal - r + 4) % 8 - 4
                if move == -4:
                    if not half_turns:
                        continue
                    move = 4
                a, b = legs[0] != new[0], legs[2] != new[2]
                seen = 0 if at_once and a and b else a + b
                gain = move / 2 - seen * one_in
                n = (new, r if goal is None else goal)
                if have + gain > best[n] + 1e-9:
                    best[n], changed = have + gain, True
        if not changed:
            return max(best.values())
    return None


class Counter:
    """A timer in encoder mode on two lines. stuck: a line that never moves, or None."""
    def __init__(self, a, b, stuck=None):
        self.stuck = stuck
        self.level, self.n = self.see(a, b), 0

    def see(self, a, b):
        return (0 if self.stuck == "A" else a, 0 if self.stuck == "B" else b)

    def go(self, a, b, r):
        """Both at once: one of them is taken first, or neither is counted."""
        a, b = self.see(a, b)
        ring = [(1, 1), (0, 1), (0, 0), (1, 0)]
        move = (ring.index((a, b)) - ring.index(self.level)) % 4
        self.n += {0: 0, 1: 1, 3: -1}[move] if move != 2 else r.choice((-2, 0, 2))
        self.level = a, b


def movements(r, turns, lag_legs=4, lag_run=4, late_end=0.0, copied=True, stuck=None):
    """Movements with rests in between. Times in us. lag_*: the filters of the inputs. late_end: how
    long after the end of "run" the count is read. copied: the timers copy the count at the edges;
    else the program does, up to 1 ms later. Returns the count of each movement."""
    at, out = 0, []
    count = Counter(RING[0][0], RING[0][2], stuck)
    for steps in turns:
        # what the counter's input sees: legs back 10 us before "run", first step 50 us after it
        events, t = [(-10.0 + lag_legs, at)], 50.0
        for _ in range(steps):
            at = (at + 1) % 4
            events.append((t + lag_legs, at))
            t += r.uniform(1150, 7000)
        off = t + 20000
        events.append((off + 5000 + lag_legs, None))               # both legs of each phase go high
        start = lag_run if copied else r.uniform(0, 1000)
        end = off + (lag_run if copied else r.uniform(0, 1000)) + late_end
        # adds up every ms, forward or back, from the copy at the start to the copy at the end
        moved, last, ticks, i = 0, None, 0, 0
        while True:
            now = min(start + 1000 * ticks, end)
            while i < len(events) and events[i][0] <= now:
                legs = (1, 1, 1, 1) if events[i][1] is None else RING[events[i][1]]
                count.go(legs[0], legs[2], r)
                i += 1
            moved, last = moved + (abs(count.n - last) if last is not None else 0), count.n
            if now >= end:
                break
            ticks += 1
        for _, k in events[i:]:
            legs = (1, 1, 1, 1) if k is None else RING[k]
            count.go(legs[0], legs[2], r)
        out.append(moved)
    return out


def ring(r, speed, doubles, counted, noise=0.02, twice=True):
    """One movement of 50 steps, or one that only switches both phases at once (2 steps each time).
    Every ms the program reads the count and the two levels. Count minus place must stay the same
    modulo 4; the second reading that differs decides. counted: what the timer makes of a double
    switch. noise: chance that a reading falls just behind an edge: the level is new, but the
    counter's filter still holds the step back for about 4 us. twice: the program reads count and
    levels again 10 us later, until two readings are the same. Returns the steps made when a fault
    is found, or None. speed: steps a ms."""
    count = place = r.randrange(4)
    size, steps, t, v, seen = 2 if doubles else 1, 0.0, 0.0, 0.0, 0
    made, tick, before = 0, r.random(), count
    while made < (400 if doubles else 50):
        v = min(v + speed / 20 * 0.01, speed)
        steps, t = steps + v * 0.01, t + 0.01
        while made + size <= steps:
            made, place, before = made + size, (place + size) % 4, count
            count += r.choice(counted) if doubles else 1
        if t >= tick:
            tick += 1
            looks = [(before if r.random() < noise else count, place)]
            while twice and (len(looks) < 2 or looks[-1] != looks[-2]):
                looks.append((count, place))
            seen += (looks[-1][0] - looks[-1][1]) % 4 != 0
            if seen == 2:
                return made
    return None


def ahead_needed():
    """Extra steps of a dose in a queue that doesn't end, without the rule for being ahead of the lights."""
    import run_watch
    kept, run_watch.AHEAD = run_watch.AHEAD, 10 ** 6
    try:
        return pump([0] * 16, 5000, endless=True, count=True)[1] - 50
    finally:
        run_watch.AHEAD = kept


def one_phase():
    """LEG_A1 and LEG_A2 instead of LEG_A1 and LEG_B1: both always change at once."""
    return all((x[0] != y[0]) == (x[1] != y[1]) for x, y in zip(RING, RING[1:]))


def main():
    wrong = []

    def check(name, ok):
        print(f"  {name}: {'yes' if ok else 'NO'}")
        if not ok:
            wrong.append(name)

    print("every pattern on the four legs")
    most = least_counted(False, False)
    check(f"what the field pulls round is counted; at most {most} steps are missed, once", most is not None and most <= 3)
    most = least_counted(True, False, 3)
    check(f"one phase alone, the motor already turning: one step in three at least is counted, but for {most}", most is not None)
    check("both phases switched within the same clock: can turn uncounted, as the text says", least_counted(True, True, 1000) is None)
    r = random.Random(3)
    turns = [r.choice((0, 1, 2, 50, 50, 50, 100)) for _ in range(400)]
    print("the legs' way up and back at rest")
    check("every movement counted exactly", movements(r, turns) == turns)
    print("the encoder has failed and is run anyway")
    check("a healthy pump is never stopped", healthy(count=True) is None)
    singles = [400 * n for n in range(60)]
    alone = pump([], 5000, runs_at=0, count=True)[1]
    endless = max(pump(p, 5000, endless=True, count=True)[1] - 50 for p in ([0], [0] * 16))
    over = queued = 0
    for extra in (*range(1, 41), 60, 80, 150, 300):
        for p in (singles, [0] * 16):
            t, c, n = pump(p, 24500, over=extra, count=True)
            if t is None:
                wrong.append("a dose that is too long isn't found")
            elif len(p) == 16:
                queued = max(queued, c - 50 * (n + (c > 50 * n + 50)))   # the doses still waiting are cancelled
            else:
                over = max(over, c - 50 * (n + (c > 50 * n + 50)))
    print(f"  extra until it stops, coasting of {COAST} steps included: nothing asked {alone:.0f} steps, a dose that doesn't end {endless:.0f}, "
          f"single doses too long {over:.0f}: {over * ML:.3f} mL; in a queue {queued:.0f}: {queued * ML:.3f} mL")
    check("alone at most 0.03 mL, in a queue 0.04, once", max(alone, over) * ML < 0.03 and max(queued, endless) * ML < 0.04)
    check(f"without the look at the lights ({AHEAD} steps) more in a queue: that rule is needed", ahead_needed() > queued + 10)
    free = max(turning_on(singles, s, count=True) for s in (False, True)) * 60
    print(f"  turning on after single doses, never noticed: {free:.0f} steps in all of 60 doses")
    check("at most 3 steps", free <= 3.01)
    print("the count fails")
    for line in "AB":
        got = movements(r, [50] * 20, stuck=line)
        check(f"line {line} stuck: a dose of 50 reads at most {max(got)}, seen at the first", max(got) <= 47)
    print("both phases at the same moment")
    speeds = [rpm * 200 / 60000 for rpm in (100, 250, 300, 600, 900, 1200)]
    check("never in 3000 healthy doses, one reading in 50 just behind an edge", all(ring(r, v, False, (1,)) is None for v in speeds for _ in range(500)))
    for counted in ((0,), (0, 2)):
        got = [ring(r, v, True, counted) for v in speeds for _ in range(100)]
        late = sum(g is None for g in got)
        check(f"timer makes {counted} of it: found after at most {max(g or 0 for g in got)} steps", not late and max(got) <= (6 if counted == (0,) else 50))
    print("planted faults")
    for name, bad in (
        ("no count of the steps", turning_on(singles, True) > 40),
        ("the program reads the count instead of the timers", movements(r, turns, copied=False) != turns),
        ("legs filtered 16 us, run not at all", movements(r, turns, lag_legs=16, lag_run=0) != turns),
        ("the end read 6 ms late", movements(r, turns, late_end=6000) != turns),
        ("both lines from one phase", one_phase()),
        ("count and levels read only once", any(ring(r, v, False, (1,), twice=False) for v in speeds for _ in range(100))),
    ):
        check(name + ", found", bad)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
