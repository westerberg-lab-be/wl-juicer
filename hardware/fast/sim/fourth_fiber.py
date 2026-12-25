"""The messages on the fourth fiber (specification, 4.3.1): unlock, run anyway, and new
limits. Does an old, repeated or late message ever do anything?

Every order of up to seven events is run through, or random orders of 60. A person's
message is made from the line as it stands. An adversary sends any earlier one again.

"Run anyway" has one end time for all checks it names, counted from the newest confirmation.
"""
import itertools
import random
import sys

BOUND = 330, 165, 260
LEAST = 30, 15, 50
START = 275, 137, 216


HOURS = 12


class Pump:
    def __init__(self, keep_number=False, no_echo=False, no_bound=False, while_busy=False,
                 same_number=False, no_words=False):
        self.keep, self.no_echo, self.no_bound = keep_number, no_echo, no_bound
        self.same_number, self.no_words = same_number, no_words
        self.while_busy, self.busy = while_busy, False
        self.r = random.Random(1)
        self.lock = self.fail = self.left = 0
        self.why = self.failed = self.force = ()               # force: the checks that are run anyway
        self.set, self.new = START, None

    def number(self):
        return self.r.getrandbits(32) or 1

    def runs(self):
        """No check has failed that isn't run anyway."""
        return set(self.failed) <= set(self.force)

    def event(self, name):
        if name == "lock":
            self.why, self.lock, self.new = self.why + ("limit",), self.number(), None
        elif name in ("memory", "encoder") and name not in self.failed:
            self.failed, self.new = tuple(sorted(self.failed + (name,))), None
            if not (self.same_number and self.fail):
                self.fail = self.number()                        # a new number for every word added
        elif name == "cured":                                   # run anyway stands for its hours
            self.failed = self.force
            self.fail = self.fail if self.force else 0
        elif name in ("doses", "idle"):
            self.busy = name == "doses"
            if self.busy and not self.while_busy:
                self.new = None                                  # else a refused CONFIRM could count later
        elif name == "hour" and self.force:
            self.left -= 1
            if not self.left:
                self.force, self.fail = (), self.number()
        elif name in ("minute", "restart"):                     # `left` survives a restart (run_anyway.py)
            self.new = None

    def message(self, m):
        """True if the message changed something."""
        kind = m[0]
        busy = self.busy and not self.while_busy
        if kind == "UNLOCK" and self.lock and m[1:] == (self.lock, self.why):
            self.lock, self.why = 0, ()
        elif kind == "RUN" and self.fail and m[1] == self.fail and (
                self.force if not m[3] else m[2] == self.failed or self.no_words):
            self.force, self.left = self.failed if m[3] else (), m[3]     # ending it needs the number only
            self.fail = self.fail if self.keep else self.number()
        elif kind == "SET" and not self.lock and not busy and self.runs():
            new = m[1]
            if not self.no_bound and not all(a <= n <= b for a, n, b in zip(LEAST, new, BOUND)):
                return False                                   # outside the bounds: refused, never trimmed
            if self.no_echo:
                self.set = new
            else:
                self.new = new, self.number()
        elif kind == "CONFIRM" and not busy and self.new and m[1:] == self.new:
            self.set, self.new = self.new[0], None
        else:
            return False
        return True


def person(p, kind, r):
    """What a person sends, copied from the line."""
    if kind == "UNLOCK":
        return ("UNLOCK", p.lock, p.why)
    if kind == "RUN":
        return ("RUN", p.fail, p.failed, r.choice((0, HOURS)) if p.force else HOURS)
    if kind == "SET":
        return ("SET", r.choice(((306, 153, 240), (330, 165, 260), (400, 165, 260), (1, 1, 1))))
    return ("CONFIRM", *(p.new or ((0, 0, 0), 0)))


EVENTS = "lock memory encoder cured hour minute restart doses idle".split()
KINDS = "UNLOCK RUN SET CONFIRM".split()


def play(steps, r, **k):
    """Counts what old messages changed: a waiting value alone (harmless), or more."""
    p, old, harmless, bad = Pump(**k), [], 0, 0
    for s in steps:
        if s in EVENTS:
            p.event(s)
        elif s in KINDS:
            m = person(p, s, r)
            limits = p.set
            p.message(m)
            bad += p.busy and p.set != limits
            old.append(m)
        else:
            for m in old if s == "all again" else old[-1:]:
                before = p.set, p.lock, p.force, p.left
                p.message(m)
                bad += before != (p.set, p.lock, p.force, p.left)
                harmless += p.new is not None
        bad += any(a > b for a, b in zip(p.set, BOUND)) or any(a < b for a, b in zip(p.set, LEAST))
    return harmless, bad


def late(**k):
    """A yes for `memory` is on its way when `encoder` fails too. True: it starts both."""
    p = Pump(**k)
    p.event("memory")
    m = ("RUN", p.fail, p.failed, HOURS)
    p.event("encoder")
    return p.message(m)


def main():
    wrong = []

    def run(**k):
        r, total, bad, waiting = random.Random(2), 0, 0, 0
        for steps in itertools.product(["lock", "memory", "encoder", "hour", *KINDS, "all again"], repeat=5):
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

    def check(name, ok):
        print(f"  {name}: {'yes' if ok else 'NO'}")
        if not ok:
            wrong.append(name)

    print("run anyway")
    p = Pump()
    p.event("memory")
    first = ("RUN", p.fail, p.failed, HOURS)
    check("right number, wrong words: refused", not p.message(("RUN", p.fail, ("encoder",), HOURS)))
    check("right words, wrong number: refused", not p.message(("RUN", p.fail ^ 1, p.failed, HOURS)))
    check("both right: accepted", p.message(first) and p.force == ("memory",) and p.left == HOURS)
    for _ in range(5):
        p.event("hour")
    check("the same message again after 5 h: refused, the end stays", not p.message(first) and p.left == 7)
    waiting = ("RUN", p.fail, p.failed, HOURS)                   # a second yes, still on its way
    p.event("encoder")
    check("a check that fails now draws a new number and stops the pump", p.fail != waiting[1] and not p.runs())
    check("a message from just before is refused", not p.message(waiting))
    check("so is the new number with the new word alone", not p.message(("RUN", p.fail, ("encoder",), HOURS)))
    check("a yes with both words: one end for both, 12 h from now",
          p.message(("RUN", p.fail, p.failed, HOURS)) and p.runs() and p.force == ("encoder", "memory") and p.left == HOURS)
    p.event("hour")
    check("a new yes with the number shown now starts the hours again",
          p.message(("RUN", p.fail, p.failed, HOURS)) and p.left == HOURS)
    p.event("cured")
    number = p.fail
    check("it stands when the checks pass", bool(p.force))
    check("`hours=0` with the number alone ends it", p.message(("RUN", number, ("other",), 0)) and not p.force)
    check("sent again it does nothing", not p.message(("RUN", number, (), 0)))
    print("\nplanted faults")
    for name, k in (("the number stays the same when run anyway begins", dict(keep_number=True)),
                    ("a new limit counts without the second message", dict(no_echo=True)),
                    ("no fixed bounds", dict(no_bound=True)),
                    ("limits change while doses are open", dict(while_busy=True))):
        found = run(**k)[2] > 0
        print(f"  {name}: {'found' if found else 'NOT FOUND'}")
        if not found:
            wrong.append(name)
    found = late(same_number=True, no_words=True) and not late(same_number=True) and not late(no_words=True)
    print(f"  no new number for a check that fails later, and the words not looked at (either alone is enough): {'found' if found else 'NOT FOUND'}")
    if not found:
        wrong.append("a late yes")
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
