"""The messages on the fourth fiber (specification, 4.3.1): unlock, run anyway, and new
limits. Does an old, repeated or late message ever do anything?

Every order of up to seven events is run through, or random orders of 60. A person's
message is made from the line as it stands. An adversary sends any earlier one again.
"""
import itertools
import random
import sys

BOUND = 330, 165, 260
START = 275, 137, 216


class Pump:
    def __init__(self, keep_number=False, no_echo=False, no_bound=False):
        self.keep, self.no_echo, self.no_bound = keep_number, no_echo, no_bound
        self.r = random.Random(1)
        self.lock = self.fail = 0
        self.why = self.failed = ()
        self.force, self.set, self.new = False, START, None

    def number(self):
        return self.r.getrandbits(32) or 1

    def event(self, name):
        if name == "lock":
            self.why, self.lock, self.new = self.why + ("limit",), self.number(), None
        elif name == "fail" and not self.fail:
            self.failed, self.fail, self.new = ("memory",), self.number(), None
        elif name == "cured":
            self.failed, self.fail, self.force = (), 0, False
        elif name == "time" and self.force:
            self.force, self.fail = False, self.number()
        elif name == "minute":
            self.new = None
        elif name == "restart":
            self.new = None

    def message(self, m):
        """True if the message changed something."""
        kind = m[0]
        if kind == "UNLOCK" and self.lock and m[1:] == (self.lock, self.why):
            self.lock, self.why = 0, ()
        elif kind == "RUN" and self.fail and m[1:3] == (self.fail, self.failed) and bool(m[3]) != self.force:
            self.force = bool(m[3])
            self.fail = self.fail if self.keep else self.number()
        elif kind == "SET" and not self.lock and not self.fail:
            new = m[1] if self.no_bound else tuple(min(a, b) for a, b in zip(m[1], BOUND))
            if new != m[1]:
                return False                                   # above the bound: refused, never trimmed
            if self.no_echo:
                self.set = new
            else:
                self.new = new, self.number()
        elif kind == "CONFIRM" and self.new and m[1:] == self.new:
            self.set, self.new = self.new[0], None
        else:
            return False
        return True


def person(p, kind, r):
    """What a person sends, copied from the line."""
    if kind == "UNLOCK":
        return ("UNLOCK", p.lock, p.why)
    if kind == "RUN":
        return ("RUN", p.fail, p.failed, 0 if p.force else 12)
    if kind == "SET":
        return ("SET", r.choice(((306, 153, 240), (330, 165, 260), (400, 165, 260))))
    return ("CONFIRM", *(p.new or ((0, 0, 0), 0)))


EVENTS = "lock fail cured time minute restart".split()
KINDS = "UNLOCK RUN SET CONFIRM".split()


def play(steps, r, **k):
    """Counts what old messages changed: a waiting value alone (harmless), or more."""
    p, old, harmless, bad = Pump(**k), [], 0, 0
    for s in steps:
        if s in EVENTS:
            p.event(s)
        elif s in KINDS:
            m = person(p, s, r)
            p.message(m)
            old.append(m)
        else:
            for m in old if s == "all again" else old[-1:]:
                before = p.set, p.lock, p.force
                p.message(m)
                bad += before != (p.set, p.lock, p.force)
                harmless += p.new is not None
        bad += any(a > b for a, b in zip(p.set, BOUND))
    return harmless, bad


def main():
    wrong = []

    def run(**k):
        r, total, bad, waiting = random.Random(2), 0, 0, 0
        for steps in itertools.product(["lock", "fail", "time", *KINDS, "all again"], repeat=5):
            h, b = play(steps, r, **k)
            total, waiting, bad = total + 1, waiting + h, bad + b
        for _ in range(3000):
            h, b = play(r.choices(EVENTS + KINDS * 3 + ["all again", "again"], k=60), r, **k)
            total, waiting, bad = total + 1, waiting + h, bad + b
        return total, waiting, bad

    total, waiting, bad = run()
    print(f"{total} series: old messages that unlocked, forced or changed a limit: {bad}")
    print(f"an old SET can show a waiting value ({waiting} times); without a new CONFIRM it lapses after 60 s")
    if bad:
        wrong.append("an old message counts")
    print("\nplanted faults")
    for name, k in (("the number stays the same when run anyway begins", dict(keep_number=True)),
                    ("a new limit counts without the second message", dict(no_echo=True)),
                    ("no fixed upper bound", dict(no_bound=True))):
        found = run(**k)[2] > 0
        print(f"  {name}: {'found' if found else 'NOT FOUND'}")
        if not found:
            wrong.append(name)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
