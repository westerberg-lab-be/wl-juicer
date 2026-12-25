"""The longest status line (specification, 5.4): every counter full, the longest words.

Ceiling agreed with the readers: 500 bytes, line end included; their buffer has 512.
Locking words and failed checks always stand complete in one line. So does at least one
warning. Further words come only while they fit; the rest in the next line, by turns.
Every set of locks and failed checks is run through, run anyway or not.
"""
import itertools
import sys

CEILING = 500
FULL = str(2**32 - 1)
LOCKS = "limit extra stop stuck".split()
NEVER = "short logic".split()                             # can't be run anyway: `fail` is 0
FAILS = "current clock encoder memory supply".split()     # a person can let it run anyway
OTHER = "retry gate hot history quiet".split()            # `wait` and `test` stand only alone
WARN = "miss cuts moved count phase encoder sensor battery float lost button fill watch switch ports input".split()
FW, RX = 28, "9999,9999"                                  # longest `fw`: both builds together


def line(why, warn, forced=(), pending=False, fw=FW):
    failed = any(w in FAILS for w in (*why, *forced)) and not any(w in NEVER for w in why)
    f = dict(seq=FULL, armed=0, why=",".join(why) or "none", warn=",".join((*forced, *warn)) or "none",
             vbat="16.80", packs="16.80,16.80", revs=FULL, ovf=FULL, gen=3, fw="x" * fw,
             cfg="q250s50,nofloat", conf=FULL, dose="65nom", given=FULL, refused=FULL, cancelled=FULL,
             unknown=FULL, queued=16, limit=330, set="330,165,260",
             new=f"330,165,260,{FULL}" if pending else 0, staff=FULL, boot=FULL, fboot=FULL, up=FULL,
             lock=FULL if any(w in LOCKS for w in why) else 0, fail=FULL if failed else 0,
             force="720x" if forced else 0, rx=RX)
    return "XREWARD " + " ".join(f"{k}={v}" for k, v in f.items()) + " *HH\r\n"


def shared(warn):
    """Warnings that would read like a check that is run anyway. `encoder` means the same in both."""
    return [w for w in warn if w in FAILS and w != "encoder"]


def subsets(words):
    return itertools.chain.from_iterable(itertools.combinations(words, n) for n in range(len(words) + 1))


def states():
    """(why, forced, a new setting waits) of every state that can be."""
    for locks in subsets(LOCKS):
        for bad in subsets(NEVER + FAILS):
            for forced in subsets([w for w in FAILS if w not in bad]):
                yield (*locks, *bad), forced, False
                if not locks and not bad:
                    yield (), forced, True


def fill(why, forced, pending, fw=FW):
    """What the firmware does: one warning, then more words while they fit."""
    why, warn = list(why), []
    todo = [w for w in WARN if w not in why and w not in forced]
    todo.sort(key=len, reverse=True)
    if todo:
        warn.append(todo.pop(0))
    for w in OTHER:
        if len(line(why + [w], warn, forced, pending, fw)) <= CEILING:
            why.append(w)
    for w in todo:
        if len(line(why, warn + [w], forced, pending, fw)) <= CEILING:
            warn.append(w)
    return why, warn


def main():
    must = most = pend = 0
    fewest = 99
    for why, forced, pending in states():
        one = max((w for w in WARN if w not in why and w not in forced), key=len)
        n = len(line(why, [one], forced, pending))
        must = max(must, n)
        pend = max(pend, n if pending else 0)
        w, x = fill(why, forced, pending)
        fewest = min(fewest, len(w) + len(x) + len(forced))
        most = max(most, len(line(w, x, forced, pending)))
    print(f"locks, failed checks and one warning, complete: at most {must} bytes; while a new setting waits {pend}")
    print(f"filled up with further words: at most {most}; ceiling {CEILING}; {most * 10 / 115.2:.0f} ms")
    ok = must <= CEILING and most <= CEILING
    everything = len(line(LOCKS + NEVER + FAILS + OTHER, [w for w in WARN if w != "encoder"]))
    old = max(len(line(why, [max((w for w in WARN if w not in why and w not in forced), key=len)], forced, p, 32))
              for why, forced, p in states())
    six = (LOCKS + NEVER + FAILS)[:6]
    faults = {
        f"every word at once: {everything}": everything > CEILING,
        f"`fw` of 32 characters: {old}": old > CEILING,
        "`current` as a warning too, as before: two meanings": shared(WARN) == [] and shared(WARN + ["current"]) != [],
        "the old rule of six words cuts off a failed check": not set(FAILS) <= set(six),
    }
    for name, found in faults.items():
        print(f"planted: {name}: {'found' if found else 'NOT FOUND'}")
    return not (ok and all(faults.values()))


if __name__ == "__main__":
    sys.exit(main())
