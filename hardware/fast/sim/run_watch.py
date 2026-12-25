"""Each chip watches the other without the encoder (specification, 4.3 and 5.1).

The microcontroller compares both "run" lines with the doses it saw accepted, every
millisecond. Does it ever stop a healthy pump, and how much juice comes if the FPGA
goes wrong while the encoder has failed and is passed over? "Run" may come on only while
a dose is open, or for the one `ALIGN` of each arming (second part), or for a button (not
simulated here). The third part:
does the FPGA notice a hanging microcontroller whose serial hardware goes on sending, and
does the test at the start find an FPGA that doesn't look at the count?

Commanded steps only: a motor that follows. Times in ms.
"""
import math
import random
import sys

FULL, RAMP, HOLD, REST, STILL, LIT = 250 / 300, 20, 20, 50, 45, 22.5     # steps a ms; ms
ML = 0.0653 / 50                     # a step
COAST = 15                           # steps after the permission is gone, at most
COASTS = 5, 11                       # steps, if "run" is cut at full speed (4.2)
NEXT, FIRST, SLACK = 62, 84, 10      # a dose after another one; from its pulse or from "run"
SPARE, IDLE = 40, 50                 # lateness added up over 10 min; "run" with nothing open
DT = 0.25
FREE = 2                             # steps the step count lets pass, added up over 10 min; 1 more at a light
AHEAD = 12                           # steps the motor may be ahead of the lights within a run of doses, 12 ms at full speed


def pump(pulses, end, over=0, endless=False, runs_at=None, watch=True, idle=IDLE,
         burst=None, tail=0, straight=False, edge=True, stiff=0, encoder=False, forgive=True, count=False):
    """Doses asked for at `pulses`. over: steps too many in each dose; endless: no dose ends;
    runs_at: the FPGA begins to step with nothing asked; burst (on, off): then not steadily, but
    in bursts; tail: it turns on for so many ms after the last dose of a run;
    straight: without braking at the end of that dose, else it stops and starts again.
    edge: "run" may come on only while a dose is open. encoder: it works, and each dose is
    confirmed `stiff` ms after its last step; forgive: such a dose adds no lateness.
    count: the microcontroller also counts the commanded steps (step_count.py).
    Returns the watch's time or None, steps, doses."""
    reached, false_start, ended, extra = [], False, -1e9, 0.0
    acc = FULL / RAMP
    c = v = goal = 0.0
    queue = since = i = closed = accepted = 0
    moving, stop, rest_until, on, run_on = False, -1e9, -1e9, False, 0.0
    accept, last_close, alone, late = [], -1e9, 0.0, 0.0
    t = 0.0
    while t < end:
        while i < len(pulses) and pulses[i] + 3 <= t:
            if accepted - closed < 16:
                accept.append(t)
                accepted += 1
                queue += 1
            i += 1
        # the FPGA
        if not moving and t - stop >= STILL:
            since = 0
        rogue = runs_at is not None and t >= runs_at and (not burst or (t - runs_at) % sum(burst) < burst[0])
        rogue = rogue or bool(tail and closed and closed == accepted and t - ended < tail)
        if (burst or tail) and not rogue and closed == accepted and c > goal:
            moving, v, stop = False, 0.0, -1e9          # the extra turn is over, "run" goes off at once
            extra, goal = extra + c - goal, c
        if queue and t >= rest_until and since < 16 and (not moving or goal - c <= v * v / (2 * acc) + v * DT):
            queue, since, goal, moving = queue - 1, since + 1, goal + 50 + over, True
        if endless and moving or rogue:
            v = min(v + acc * DT, FULL)
            c += v * DT
            moving = True
        elif moving and straight and not queue:
            v = min(v + acc * DT, FULL)                  # runs past the end of the dose
            c += v * DT
            if c >= (len(reached) + 1) * 50 + extra - 1e-6 and len(reached) < accepted:
                reached.append(t)
        elif moving:
            v = max(min(v + acc * DT, FULL, math.sqrt(2 * acc * max(goal - c, 0))), 0.008)
            c = min(c + v * DT, goal)
            if c >= (len(reached) + 1) * (50 + over) + extra - 1e-6 and len(reached) < accepted:
                reached.append(t)
            if c >= goal - 1e-9:
                moving, v, stop = False, 0.0, t
                if since >= 16:
                    rest_until = t + REST
        before = closed
        while closed < len(reached) and t >= reached[closed] + stiff:
            # the microcontroller sees the light rise
            due = max(last_close + NEXT, accept[closed] + FIRST, run_on + FIRST) + SLACK
            late += 0.0 if encoder and forgive else max(0.0, t - due)
            closed, last_close, ended = closed + 1, t, t
        was, on = on, moving or t - stop < HOLD or closed < len(reached)
        if on and not was:
            run_on = t
            false_start = edge and closed == accepted
        # the microcontroller, every millisecond
        if watch and t % 1 == 0:
            if on and closed == accepted:
                alone += 1
            else:
                alone = 0
            now = 0.0
            if on and closed < accepted:
                now = max(0.0, t - max(last_close + NEXT, accept[closed] + FIRST, run_on + FIRST) - SLACK)
            if false_start or alone > idle or late + now > SPARE:
                return t, c + COAST, closed
        if count and watch:
            n = int(c + 1e-6)
            if t % 1 == 0 and (n > 50 * accepted + FREE or n > 50 * (closed + 1) + AHEAD) or closed > before and n > 50 * closed + FREE + 1:
                return t, c + COAST, closed
        t += DT
    return None, c, closed


def healthy(**k):
    r, worst = random.Random(5), None
    cases = [[0], [0] * 16, [70.8 * n for n in range(255)], [60 * n for n in range(137)]]
    cases += [[g * n for n in range(20)] for g in range(56, 420, 4)]
    for _ in range(300):
        t, p = 0.0, []
        for _ in range(60):
            t += r.choice((1, 61, r.uniform(20, 140), r.uniform(60, 400)))
            p.append(t)
        cases.append(p)
    for p in cases:
        worst = worst or pump(p, p[-1] + 1500, **k)[0]
    return worst


def bursts(on, off, minutes=1, **k):
    """mL in a minute from an FPGA that turns the motor again and again with nothing asked."""
    t, c, _ = pump([], 60000 * minutes, runs_at=0, burst=(on, off), **k)
    return t, c * ML


def turning_on(pulses, straight, **k):
    """The most steps too many a dose that are never noticed, if the motor turns on after each."""
    most = 0
    for tail in range(1, 80):
        t, c, n = pump(pulses, 24500, tail=tail, straight=straight, **k)
        if t is None:
            most = max(most, c / n - 50)
    return most


ALIGN_MAX = 100                      # ms "run" may be on for it, from its first edge


def align(events, rule="arming", longest=ALIGN_MAX):
    """The microcontroller's side while the light is off. events, in order of time:
    ("start",): a start, a new try or an unlock; it gives both permissions;
    ("dark",): PRIME, PURGE or a held line has ended; the FPGA goes through its dark by itself,
    and the microcontroller only gives the motor permission back after the rail test;
    ("run", ms): "run" comes on for so long with nothing open.
    rule "arming": one ALIGN after each of the two (the design);
    rule "ready":  only after a new permission `ready`, so not after "dark";
    rule "frame":  only if the FPGA's last frame said ALIGN; the edge is judged after 1 ms, the
                   frame comes 10 to 30 ms later.
    Returns the number of the event that gives `logic`, or None."""
    left = 0
    for n, (what, *ms) in enumerate(events):
        if what == "start":
            left = 1
        elif what == "dark":
            left = 1 if rule == "arming" else 0
        else:
            if rule == "frame" or not left or ms[0] > longest:
                return n
            left -= 1
    return None


def start_test(same_count, looks_at_count, looks_at_all=True):
    """The first 0.6 s after a start. Does the FPGA report "no new frame"?"""
    seen, last = None, 0
    for t in range(600):
        if same_count and t % 100 == 0 and (not looks_at_count or seen is None):
            seen, last = 0, t
        if looks_at_all and t - last > 500:
            return True
    return False


def frames(hang_at, hardware_sends_on, count_checked, end=5000):
    """The FPGA's side: when it stops after the microcontroller hangs. None: never."""
    seen, last = None, 0
    for t in range(end):
        if t % 100 == 0 and (t < hang_at or hardware_sends_on):
            count = min(t, hang_at) // 100
            if not count_checked or count != seen:
                seen, last = count, t
        if t - last > 500:
            return t - hang_at
    return None


def main():
    wrong = []

    def check(name, ok):
        print(f"  {name}: {'yes' if ok else 'NO'}")
        if not ok:
            wrong.append(name)

    print("microcontroller")
    check("a healthy pump is never stopped", healthy() is None)
    t, c, _ = pump([], 5000, runs_at=0)
    print(f"  FPGA steps with nothing asked: ends after {t:.0f} ms, {c:.0f} steps, {c * ML:.2f} mL")
    check("it ends, below 0.1 mL", c * ML < 0.1)
    t, c, _ = pump([0], 5000, endless=True)
    print(f"  a dose that doesn't end: ends after {t:.0f} ms, {(c - 50) * ML:.2f} mL too much")
    check("it ends, below 0.15 mL", (c - 50) * ML < 0.15)
    most = 0
    for over in range(1, 41):
        for p in ([400 * n for n in range(60)], [0] * 16):
            t, c, n = pump(p, 24500, over=over)
            if t is None:
                most = max(most, over / 50)
    print(f"  doses that turn too far and are never noticed: up to {most:.0%} too much")
    check("at most a quarter", most <= 0.25)
    for on, off in ((50, 50), (50, 10), (20, 20), (5, 5), (1, 1)):
        (t, ml), old = bursts(on, off), bursts(on, off, edge=False)
        print(f"  bursts, {on} ms on, {off} off: ends within 1 ms, {ml:.3f} mL; without the rule for coming on "
              + ("never" if old[0] is None else f"{old[0]:.0f} ms") + f", {old[1]:.1f} mL a minute")
        check("it ends, below 0.03 mL", t is not None and ml < 0.03)
    t, c, n = pump([0, 400, 800], 60000, runs_at=1500, burst=(40, 40))
    print(f"  bursts after three doses: ends within {t - 1500 + 1:.0f} ms, {(c - 150) * ML:.3f} mL too much")
    check("so too after doses", (c - 150) * ML < 0.03)
    singles = [400 * n for n in range(60)]
    again, on = (turning_on(singles, s) / 50 for s in (False, True))
    low, high = (on + n / 50 for n in COASTS)
    print(f"  turning on after each single dose, never noticed: up to {again:.0%} too much if it stops and starts again,")
    print(f"    {on:.0%} if it runs straight on, {low:.0%} to {high:.0%} with the coasting: about one dose more")
    check("as the text says, up to about twice the size", 0.6 < again < on and 0.8 < on < 0.87 and 0.9 < low < high < 1.1)
    for idle in (30, 40):
        w = turning_on(singles, True, idle=idle) / 50
        print(f"    with {idle} ms instead of 50 (not in the design): {w:.0%}, {w + COASTS[0] / 50:.0%} to {w + COASTS[1] / 50:.0%} with the coasting")
    rows = [singles, [0] * 16, [70.8 * n for n in range(200)], [0, 150, 300] + [600 + 300 * n for n in range(50)]]
    check("a stiff pump, each dose confirmed up to 30 ms late, is never stopped while the encoder works", all(
        pump(p, p[-1] + 1500, stiff=s, encoder=True)[0] is None for p in rows for s in (5, 10, 20, 30)))
    for s in (20, 30):
        t, _, n = pump(singles, 24500, stiff=s, encoder=True, forgive=False)
        print(f"  if these doses added up: stopped after {n} single doses at {s} ms")
    print("ALIGN: \"run\" comes on in the dark, with nothing open")
    day = [("start",), ("run", 70), ("dark",), ("run", 70), ("dark",), ("run", 70), ("start",), ("run", 70)]
    check("a start, PRIME, a held line, a new try: no false `logic`", align(day) is None)
    check("a second one in the same arming is found", align([("start",), ("run", 70), ("run", 1)]) == 2)
    check("one without an arming is found", align([("run", 1)]) == 0)
    check("one that doesn't end is found", align([("start",), ("run", 5000)]) == 1)
    most = (ALIGN_MAX - RAMP / 2) * FULL
    print(f"  steps at full speed for its whole {ALIGN_MAX} ms: {most + COAST:.0f} with the coasting, {(most + COAST) * ML:.2f} mL, once an arming")
    check("as the text says, about 0.12 mL", 0.10 < (most + COAST) * ML < 0.125)
    print("FPGA, microcontroller hangs")
    for name, on in (("it falls silent", False), ("its serial hardware sends the last frame again and again", True)):
        s = frames(1000, on, True)
        print(f"  {name}: stops after {s} ms")
        check("at most 0.6 s", s is not None and s <= 600)
    check("the test at the start, the same count for 0.6 s: a good FPGA passes", start_test(True, True))
    check("one that doesn't look at the count is found", not start_test(True, False))
    check("one that doesn't look at all is found", not start_test(True, True, False))
    print("planted faults")
    for name, bad in (
        ("no comparison with the accepted doses", pump([], 5000, runs_at=0, watch=False)[1] * ML > 1),
        ("20 ms instead of 50 stop a healthy pump", healthy(idle=18) is not None),
        ("no rule for coming on", bursts(50, 10, edge=False)[0] is None),
        ("late doses add up although the encoder confirmed them",
         pump(singles, 24500, stiff=20, encoder=True, forgive=False)[0] is not None),
        ("ALIGN known only from the FPGA's frame: false `logic` at every start", align(day, "frame") == 1),
        ("ALIGN allowed only after a new permission `ready`: false `logic` after PRIME", align(day, "ready") == 3),
        ("no longest time for ALIGN", align([("start",), ("run", 5000)], longest=1e9) is None),
        ("frames held back at the start test only half the watch", start_test(False, False)),
        ("frames without a count", frames(1000, True, False) is None),
    ):
        check(name + ", found", bad)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
