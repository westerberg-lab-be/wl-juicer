"""The trip latch and its lock through switching on and off, power cuts and dips
(specification, 7.2). Steps of 0.25 ms; the rules of the text, not a circuit.

After a model by the independent reviewer (2026-12-24). A sender asks for juice
all the time, so the motor starts whenever it may.
C  locked by `cuts`, the rule below
F  "permit" again after a real trip that no lock remembers
T  "permit" in a run of 5 V whose cut-offs were not tested
N  a lock although nothing was wrong but the supply from outside
S  the pump is dead without a lock that says why
"starts": how often the motor started. Planted faults must be found.

Second part of the rules: a dose cut off by the supply for the second time within a
minute locks (`cuts`). Kept in the FRAM: "dose open" and "one was cut off", the
second for 60 s of running time that begin again at each start.
"""
import sys

DT = 0.25                    # ms
DROP = 0.3 / 1760e-6 / 1000  # V per ms: 0.3 A from 2200 uF less 20 %
BASE = dict(latch_windows=False, window_lock=True, keep33=3, stuck=None, sup=200,
            por_check=True, at_packs=False, amps=True, v5_rule=True,
            self_restart=True, cuts=True, fram=True, one_record=True, own_counts=False,
            forget=60000)


def run(events, end=16000, **change):
    k = {**BASE, **change}
    todo = sorted(events)
    on = False
    bus = 0.0
    bad5 = bad9 = bad33 = short = short_cut = killed = cut_until = -1.0
    enabled = tripped = locked = tested = real = fault = False
    sup_t = 0.0
    died5 = up33_since = None
    m = None
    pulse_until = -1.0
    flags, starts, hot_amps, ready_at, moving = set(), 0, -99.0, None, False
    permit = gone = False
    dose_open = cut_once = by_cuts = False    # in the FRAM
    left = 0.0
    for i in range(int(end / DT)):
        t = i * DT
        while todo and todo[0][0] <= t:
            _, what, *arg = todo.pop(0)
            if what in ("on", "off"):
                on = what == "on"
            elif what == "trip":              # a cut-off acts for 3 ms
                cut_until, fault = t + 3, True
                real = real or (enabled and permit)
            elif what == "short":             # a fault on the rail; packs down 24 V per ms
                short, fault = t + arg[0], True
                short_cut = t + arg[1]        # when a cut-off acts
                real = real or permit
            elif what == "v5":
                bad5, fault = t + arg[0], True
            elif what == "v9":
                bad9, fault = t + arg[0], True
            elif what == "v33":
                bad33, fault = t + arg[0], True
            elif what == "watchdog":
                killed = t + 5
        # supplies
        if t < short and (enabled and not tripped):
            hot_amps = t                      # over 9 A while the switch is closed
            if t >= short_cut:
                cut_until = t + 1
            bus = max(0.0, bus - 24 * DT)
        elif t < short:
            bus = max(0.0, bus - DROP * DT)
        elif on:
            bus = 15.0
        else:
            bus = max(0.0, bus - DROP * DT)
        v5 = 0.0 if t < bad5 else min(5.0, max(0.0, bus - 0.5))
        v9 = bus > 8 and t >= bad9
        if v5 > 3.6:
            died5 = t
        alive33 = died5 is not None and t - died5 <= k["keep33"] and t >= bad33
        if not alive33:
            up33_since = None
        elif up33_since is None:
            up33_since = t
        up33 = up33_since is not None and t - up33_since >= 3
        if v5 < 4.5:
            enabled = tripped = tested = False
            sup_t = t + k["sup"]
        sup_ok = v5 >= 4.5 and t >= sup_t
        windows = v9 and up33
        cut = t < cut_until
        cut_now = cut or (k["latch_windows"] and not windows)
        line = enabled and not tripped and sup_ok
        # microcontroller
        if up33_since is None:
            m = None                          # its next start is a power-on reset
        elif t < killed or (m and m.get("again")):
            m = dict(own=True, dip=bool(m and m.get("again")))
        ready = False
        if up33 and t >= killed:
            m = m if m and "t" in m else dict(t=t, own=bool(m), dip=bool(m and m["dip"]), done=False, was=False, rails=False, low=None, locked=locked)
            sense = 15.0 if k["at_packs"] else bus
            strong = k["amps"] and t - hot_amps <= 10
            if not m["done"] and windows and sup_ok and t - m["t"] > 20:
                if line:
                    m["done"] = True
                    if k["por_check"] and not m["own"]:
                        locked = True
                elif t - m["t"] > 320:
                    tested, m["done"], pulse_until = True, True, t + 1
                    m["check"] = t + 2
            elif m["done"] and t >= m.get("check", 0):
                if m["was"] and not line or cut_now and m["was"]:
                    going = sense < 10 and (v5 < 4.7 or not k["v5_rule"]) and not strong
                    if going:
                        m["low"] = t if m["low"] is None else m["low"]
                    else:
                        locked = True
                elif not m["was"] and not line and m["low"] is None:
                    locked = True             # enabling did not work
                if m["rails"] and not windows and k["window_lock"] and (sense >= 10 or strong):
                    locked = True
                if m["low"] is not None:
                    if sense >= 10 and v5 >= 4.7:
                        if k["self_restart"]:
                            m["again"] = True
                        else:
                            locked = True
                    elif t - m["low"] > 1000:
                        locked = True
                m["was"], m["rails"] = line, windows
                ready = line and not locked and m["low"] is None
        pulse = t < pulse_until
        if k["stuck"] is not None:
            pulse = k["stuck"]
        if sup_ok and pulse:
            enabled = True
        if enabled and cut_now:
            tripped = True
        permit = sup_ok and enabled and not tripped and not cut and windows and ready
        # a dose cut off by the supply; the microcontroller is awake here
        if m and "t" in m and up33 and t >= killed:
            if m["t"] == t:                   # it has just started
                left = k["forget"]
                if not k["fram"]:
                    cut_once = False
                if m["own"] and not m.get("dip") and not k["own_counts"]:
                    dose_open = False         # its own restart: the supply is good
            left -= DT
            if left <= 0:
                cut_once = False
            if dose_open and not permit:
                if sense < 10 or m["t"] == t:
                    if cut_once and k["cuts"] and not locked:
                        locked = by_cuts = True
                    cut_once, left = True, k["forget"]
                    dose_open = not k["one_record"] and m["t"] != t
                else:
                    dose_open = False         # another cause, with its own rule
        # the pump: ready 4.5 s after "permit" is back, then the sender's next request
        gone = gone or (real and not permit)
        if not permit:
            moving, ready_at = False, None
        else:
            ready_at = t + 4500 if ready_at is None else ready_at
            if t >= ready_at and not moving:
                moving, starts, dose_open = True, starts + 1, True
            if real and gone and not locked:
                flags.add("F")
            if not tested:
                flags.add("T")
    if locked and not fault and not by_cuts:
        flags.add("N")
    if on and not permit and not locked:
        flags.add("S")
    if by_cuts:
        flags.add("C")
    return "".join(sorted(flags)) or "-", starts, locked


ON = [(0, "on")]


def blink(off, every, first=6000, end=66000):
    ev, t = list(ON), first
    while t < end:
        ev += [(t, "off"), (t + off, "on")]
        t += every
    return ev


CASES = {
    "off, then on after 1.5 s": ON + [(6000, "off"), (7500, "on")],
    **{f"power cut {ms} ms": ON + [(6000, "off"), (6000 + ms, "on")] for ms in (20, 45, 50, 55, 60, 65, 80, 200)},
    "trip, then off and on": ON + [(6000, "trip"), (7000, "off"), (8000, "on")],
    "trip, power off 1 ms later": ON + [(6000, "trip"), (6001, "off"), (7500, "on")],
    "trip, 5 V gone 1 ms later": ON + [(6000, "trip"), (6001, "v5", 30)],
    "trip and 5 V gone at once": ON + [(6000, "trip"), (6000, "v5", 30)],
    "5 V dip 30 ms": ON + [(6000, "v5", 30)],
    "5 V dip 2 ms": ON + [(6000, "v5", 2)],
    "9 V dip 1 ms": ON + [(6000, "v9", 1)],
    "3.3 V dip 1 ms": ON + [(6000, "v33", 1)],
    "short, cut off after 0.25 ms": ON + [(6000, "short", 40, 0.25)],
    "short, 5 V gone before a cut-off": ON + [(6000, "short", 40, 5)],
    "one cut, contact bounces 5 times": ON + [e for i in range(5) for e in ((6000 + 90 * i, "off"), (6070 + 90 * i, "on"))],
    "one long cut, contact bounces": ON + [(6000, "off"), (9000, "on"), (9060, "off"), (9700, "on")],
    "two cuts 70 s apart": ON + [(6000, "off"), (6060, "on"), (76000, "off"), (76060, "on")],
    "two long cuts 70 s apart": ON + [(6000, "off"), (7000, "on"), (78000, "off"), (79000, "on")],
    "two cuts 10 s apart": ON + [(6000, "off"), (6060, "on"), (16000, "off"), (16060, "on")],
    "two cuts 50 s apart": ON + [(6000, "off"), (6060, "on"), (56000, "off"), (56060, "on")],
    "two long cuts 10 s apart": ON + [(6000, "off"), (7500, "on"), (17500, "off"), (19000, "on")],
    "30 s without power, then a cut": ON + [(6000, "off"), (36000, "on"), (56000, "off"), (57000, "on")],
    "40 s without power, then a cut": ON + [(6000, "off"), (46000, "on"), (66000, "off"), (67000, "on")],
    "microcontroller restarts twice": ON + [(6000, "watchdog"), (15000, "watchdog")],
    "microcontroller restarts": ON + [(6000, "watchdog")],
    "trip while it restarts": ON + [(6000, "watchdog"), (6002, "trip")],
}
MUST_LOCK = [n for n in CASES if n.startswith(("trip", "5 V", "9 V", "3.3 V", "short"))]
BY_CUTS = ["two cuts 10 s apart", "two cuts 50 s apart", "two long cuts 10 s apart",
           "30 s without power, then a cut", "40 s without power, then a cut"]
PLANTS = {   # change: the case that must go wrong, and how
    "supply windows in the latch, no restart of its own": (dict(latch_windows=True, self_restart=False, v5_rule=False), "power cut 50 ms", "N"),
    "voltage read ahead of the button": (dict(at_packs=True), "off, then on after 1.5 s", "N"),
    "3.3 V doesn't outlive 5 V": (dict(keep33=0), "trip and 5 V gone at once", "F"),
    "enable stuck high, not checked at power-on": (dict(stuck=True, por_check=False), "microcontroller restarts", "T"),
    "no lock for a window with good packs": (dict(window_lock=False), "9 V dip 1 ms", "unlocked"),
    "no rule for 9 A": (dict(amps=False), "short, 5 V gone before a cut-off", "F"),
    "stays dead after a power cut": (dict(self_restart=False), "power cut 60 ms", "N"),
    "`cuts` not kept in the FRAM": (dict(fram=False), "two long cuts 10 s apart", "unlocked"),
    "one cut dose counted twice": (dict(one_record=False), "one cut, contact bounces 5 times", "C"),
    "its own restart taken for a power cut": (dict(own_counts=True), "microcontroller restarts twice", "C"),
    "a cut never forgotten": (dict(forget=10**9), "two cuts 70 s apart", "C"),
    "no rule for cut doses": (dict(cuts=False), "two cuts 10 s apart", "unlocked"),
}


def main():
    wrong = []
    print(f"{'case':32s} result  starts  locked")
    for name, ev in CASES.items():
        flags, starts, locked = run(ev, end=max(16000, ev[-1][0] + 8000))
        print(f"{name:32s} {flags:6s} {starts:6d}  {'yes' if locked else 'no'}")
        if flags != ("C" if name in BY_CUTS else "-") or (name in MUST_LOCK + BY_CUTS) != locked:
            wrong.append(name)
    print("\nenable stuck high / low:", [run(ON, stuck=s) for s in (True, False)])
    if not all(run(ON, stuck=s)[2] for s in (True, False)):
        wrong.append("enable stuck")
    print("\nA supply that comes and goes for a minute, steady sender")
    for off in (45, 50, 60, 500):
        for every in (1000, 4700, 5200, 10000):
            flags, starts, locked = run(blink(off, every), end=70000)
            print(f"  {off:3d} ms off every {every / 1000:4.1f} s: {starts:2d} starts, {'locked' if locked else 'no lock'} {flags}")
            if set(flags) - {"-", "S", "C"} or starts > 2:
                wrong.append(f"blink {off}/{every}")
    print("\nplanted faults")
    for name, (change, case, want) in PLANTS.items():
        flags, _, locked = run(CASES[case], end=max(16000, CASES[case][-1][0] + 8000), **change)
        ok = want in flags or (want == "unlocked" and not locked)
        print(f"  {name}: {case}: {flags}, {'locked' if locked else 'no lock'}: {'found' if ok else 'NOT FOUND'}")
        if not ok:
            wrong.append(name)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
