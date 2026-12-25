"""Each chip watches the other without the encoder (specification, 4.3 and 5.1).

The microcontroller compares both "run" lines with the doses it saw accepted, every
millisecond. Does it ever stop a healthy pump, and how much juice comes if the FPGA
goes wrong while the encoder has failed and is passed over? The second part: does the
FPGA notice a hanging microcontroller whose serial hardware goes on sending?

Commanded steps only: a motor that follows. Times in ms.
"""
import math
import random
import sys

FULL, RAMP, HOLD, REST, STILL, LIT = 250 / 300, 20, 20, 50, 45, 22.5     # steps a ms; ms
ML = 0.0653 / 50                     # a step
COAST = 15                           # steps after the permission is gone, at most
NEXT, FIRST, SLACK = 62, 84, 10      # a dose after another one; from its pulse or from "run"
SPARE, IDLE = 40, 50                 # lateness added up over 10 min; "run" with nothing open
DT = 0.25


def pump(pulses, end, over=0, endless=False, runs_at=None, watch=True, idle=IDLE):
    """Doses asked for at `pulses`. over: steps too many in each dose; endless: no dose ends;
    runs_at: the FPGA begins to step with nothing asked. Returns the watch's time or None, steps, doses."""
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
        rogue = runs_at is not None and t >= runs_at
        if queue and t >= rest_until and since < 16 and (not moving or goal - c <= v * v / (2 * acc) + v * DT):
            queue, since, goal, moving = queue - 1, since + 1, goal + 50 + over, True
        if endless and moving or rogue:
            v = min(v + acc * DT, FULL)
            c += v * DT
            moving = True
        elif moving:
            v = max(min(v + acc * DT, FULL, math.sqrt(2 * acc * max(goal - c, 0))), 0.008)
            c = min(c + v * DT, goal)
            if c >= (closed + 1) * (50 + over) - 1e-6 and closed < accepted:
                # the microcontroller sees the light rise
                due = max(last_close + NEXT, accept[closed] + FIRST, run_on + FIRST) + SLACK
                late += max(0.0, t - due)
                closed, last_close = closed + 1, t
            if c >= goal - 1e-9:
                moving, v, stop = False, 0.0, t
                if since >= 16:
                    rest_until = t + REST
        was, on = on, moving or t - stop < HOLD
        if on and not was:
            run_on = t
        # the microcontroller, every millisecond
        if watch and t % 1 == 0:
            if on and closed == accepted:
                alone += 1
            else:
                alone = 0
            now = 0.0
            if on and closed < accepted:
                now = max(0.0, t - max(last_close + NEXT, accept[closed] + FIRST, run_on + FIRST) - SLACK)
            if alone > idle or late + now > SPARE:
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
    print("FPGA, microcontroller hangs")
    for name, on in (("it falls silent", False), ("its serial hardware sends the last frame again and again", True)):
        s = frames(1000, on, True)
        print(f"  {name}: stops after {s} ms")
        check("at most 0.6 s", s is not None and s <= 600)
    print("planted faults")
    for name, bad in (
        ("no comparison with the accepted doses", pump([], 5000, runs_at=0, watch=False)[1] * ML > 1),
        ("20 ms instead of 50 stop a healthy pump", healthy(idle=18) is not None),
        ("frames without a count", frames(1000, True, False) is None),
    ):
        check(name + ", found", bad)
    print("\n" + ("WRONG: " + "; ".join(wrong) if wrong else "all as wanted, every planted fault found"))
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
