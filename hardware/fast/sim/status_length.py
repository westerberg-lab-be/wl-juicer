"""The longest status line (specification, 5.4): every counter full, the longest words.

Ceiling agreed with the readers: 500 bytes, line end included; their buffer has 512.
At most six words in `why`, three in `warn`, no word in both; what doesn't fit comes in
the next line. While a new setting waits, the pump is neither locked nor failed.
"""
import sys

CEILING = 500
FULL = str(2**32 - 1)
LOCKS = "limit extra stop stuck".split()
FAILS = "current clock encoder sensor memory supply".split()
OTHER = "gate retry hot history quiet".split()          # `wait` stands only alone
WARN = "miss cuts battery float count moved lost".split()
FW = 32          # longest `fw`: both builds together


def words(whys, warns):
    """The longest choice: a failed check may stand in `why` or, while run anyway, in `warn`."""
    left = sorted(LOCKS + FAILS + OTHER, key=len, reverse=True)
    why = left[:whys]
    warn = sorted(WARN + [f for f in FAILS if f not in why], key=len, reverse=True)[:warns]
    return why, warn


def line(why, warn, pending=False):
    zero = lambda full: 0 if pending else full
    f = dict(seq=FULL, armed=0, why=",".join(why), warn=",".join(warn), vbat="16.80", packs="16.80,16.80",
             revs=FULL, ovf=FULL, gen=3, fw="x" * FW, cfg="q250s50,nofloat", conf=FULL, dose="65nom",
             given=FULL, refused=FULL, cancelled=FULL, unknown=FULL, queued=16, limit=330,
             set="330,165,260", new=f"330,165,260,{FULL}" if pending else 0, staff=FULL, boot=FULL,
             fboot=FULL, up=FULL, lock=zero(FULL), fail=zero(FULL), force=zero("720x"), rx="65535,65535")
    return "XREWARD " + " ".join(f"{k}={v}" for k, v in f.items()) + " *HH\r\n"


def main():
    n = len(line(*words(6, 3)))
    # a waiting value is dropped by any lock or failed check, so neither word can stand beside it
    short = sorted(OTHER, key=len)[-5:], sorted(WARN, key=len)[-3:]
    p = len(line(*short, pending=True))
    plain = len(line(*words(99, 99)))
    print(f"longest line {n} bytes; while a new setting waits {p}; ceiling {CEILING}; {max(n, p) * 10 / 115.2:.0f} ms")
    print(f"without the limit of six and three words: {plain}: {'too long, found' if plain > CEILING else 'NOT FOUND'}")
    return max(n, p) > CEILING or plain <= CEILING


if __name__ == "__main__":
    sys.exit(main())
