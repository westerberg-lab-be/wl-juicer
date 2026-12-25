"""The longest status line (specification, 5.4): every counter full, every reason named.

Ceiling agreed with the readers: 500 bytes, line end included; their buffer has 512.
"""
import sys

CEILING = 500
FULL = str(2**32 - 1)
WORDS = ("air float battery preset gate stall retry limit extra count current clock trip "
         "hot memory stop stuck cuts history quiet wait").split()
FW = 32          # longest `fw`: both builds together


def allowed(words):
    """`wait` stands only alone; `retry` isn't named beside `stall`."""
    return [w for w in words if not (w == "wait" and len(words) > 1 or w == "retry" and "stall" in words)]


def line(words):
    f = dict(seq=FULL, armed=0, why=",".join(words), vbat="16.80", packs="16.80,16.80", revs=FULL,
             ovf=FULL, gen=3, fw="x" * FW, cfg="q250s50,noair,nofloat", conf=FULL, dose="65nom",
             given=FULL, refused=FULL, cancelled=FULL, unknown=FULL, queued=16, limit=306,
             staff=FULL, boot=FULL, fboot=FULL, up=FULL, lock=FULL, rx="65535,65535")
    return "XREWARD " + " ".join(f"{k}={v}" for k, v in f.items()) + " *HH\r\n"


def main():
    n, plain = len(line(allowed(WORDS))), len(line(WORDS))
    print(f"longest line {n} bytes, ceiling {CEILING}, {n * 10 / 115.2:.0f} ms")
    print(f"without the two rules for `wait` and `retry`: {plain}: {'too long, found' if plain > CEILING else 'NOT FOUND'}")
    return n > CEILING or plain <= CEILING


if __name__ == "__main__":
    sys.exit(main())
