"""The minute limit across power cuts and restarts (specification 4.2 and 5.3).
Rule checked: after a restart the doses of the last minute count as if just given; the rest of the limit is free at once.
Worst case throughout: the sender always wants more, doses 60 ms apart, power off for as short as it can be, a dose that was turning at
the cut counts as given in full and isn't in the memory yet, and the newest copy in the memory may be torn (then the one before is used).
Writing to the memory may hang from any dose on, until the next restart; the read-back stops the pump at that dose.
Also run with that hang unseen, with the margin left out and with each count started afresh, to see that the check finds a wrong rule."""
import random, sys
from collections import deque
STEP, WIN = .0605, 60.
READY = 5.0        # s from a restart to the first possible dose: dark 3.5, quiet line 1.0, self-test

class Pump:
    def __init__(s, L, margin, rule):
        s.L, s.margin, s.rule = L, margin, rule
        s.t = 0.; s.real = []            # every dose that may have reached the animal
        s.carry = 0; s.t0 = -1e9; s.own = deque()   # the FPGA's account
        s.mem = [0, 0]                    # the two copies: newest, the one before
        s.ready = 0.
        s.hang = False; s.locked = False
    def count(s):
        while s.own and s.own[0] <= s.t - WIN: s.own.popleft()
        return len(s.own) + (s.carry if s.t < s.t0 + WIN else 0)
    def dose(s, stored=True):
        s.own.append(s.t); s.real.append(s.t)
        if s.hang: s.locked = s.rule != 'unseen'; return
        if stored: s.mem = [s.count(), s.mem[0]]
    def run(s, until):
        """Steady requests up to a moment."""
        s.t = max(s.t, s.ready)
        while s.t < until and not s.locked:
            if s.count() < s.L: s.dose(); s.t += STEP
            else:
                if not s.hang: s.mem = [s.count(), s.mem[0]]
                nxt = min([s.own[0] + WIN] if s.own else [1e18])
                if s.carry and s.t < s.t0 + WIN: nxt = min(nxt, s.t0 + WIN)
                if nxt >= until: break
                s.t = nxt + 1e-6
                if not s.hang: s.mem = [s.count(), s.mem[0]]
        s.t = max(s.t, until)
    def restart(s, kind, torn, turning, off=.1):
        if turning and not s.locked and not s.hang and s.t >= s.ready and s.count() < s.L: s.dose(stored=False)   # it turned, the memory doesn't know
        s.t += off
        if s.rule == 'afresh': n = 0
        elif kind == 'unreadable': n = s.L           # the FPGA's own start value: all used up
        else: n = min(s.L, (s.mem[1] if torn else s.mem[0]) + s.margin)
        if kind == 'micro': n = max(n, s.count())    # the FPGA ran on: the larger of the two
        s.carry, s.t0 = n, s.t; s.own.clear()
        s.mem = [n, n]; s.ready = s.t + READY; s.hang = s.locked = False
def worst(real):
    m = 0; q = deque()
    for t in sorted(real):
        q.append(t)
        while q[0] <= t - WIN: q.popleft()
        m = max(m, len(q))
    return m
def trial(rng, L, margin, rule):
    p = Pump(L, margin, rule); gap = rng.choice((8, 22, 30, 60, 120))
    for _ in range(rng.randint(1, 12)):
        p.run(p.t + rng.uniform(0, gap)); p.hang = rule != 'afresh' and rng.random() < .3
        if p.hang: p.run(p.t + rng.uniform(0, gap))
        p.restart(rng.choice(('both', 'fpga', 'micro', 'unreadable') if rule != 'afresh' else ('both',)), rng.random() < .5, rng.random() < .7)
    p.run(p.t + 70)
    return worst(p.real)
if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    for L in (275, 306):
        for name, margin, rule in (('the rule, 2 doses of margin', 2, 'carry'), ('planted fault: no margin', 0, 'carry'), ('planted fault: hang not seen', 2, 'unseen'), ('every count starts afresh', 0, 'afresh')):
            rng = random.Random(1); m = max(trial(rng, L, margin, rule) for _ in range(n))
            print(f"limit {L}: {name:32s} most doses in any 60 s: {m:4d}  {'within the limit' if m <= L else 'OVER, x%.2f' % (m / L)}")
    for before in (15, 137, 274):
        p = Pump(275, 2, 'carry'); p.run(before * STEP - .01); p.restart('both', False, False); print(f"cut right after {before} doses: {p.L - p.count()} of 275 free about 5 s after the power returns")
    p = Pump(275, 2, 'carry'); p.run(10)
    for i in range(1, 200):
        p.restart('both', False, False); p.run(p.ready + .001)
        if p.count() >= 275: print(f"power cut again and again, one dose between: nothing left after {i} cuts, until 60 s without a cut"); break
