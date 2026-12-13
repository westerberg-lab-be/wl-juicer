"""Step pulses for a pump on its own (docs/pump-bench-test.md). MicroPython, Raspberry Pi Pico.

The board makes these pulses itself. This script is for telling a pump fault from a board fault.
GP2 -> driver STEP, GP3 -> driver DIR, GND -> driver GND. Runs nothing until you call it:

    doses(100)                      100 doses of one revolution, 296.3 ms each, 50 ms apart
    doses(100, hz=500)              slower: 400 ms each
    doses(20, gap_ms=1000)          for weighing
    doses(100, reverse=True)        the PURGE direction
    run(10)                         about 10 s of continuous turning, to fill the tube

Every dose starts at full speed with no ramp, as the box does. The pulse count is exact; the
timing is a software loop, so check it once on a scope if you have one.
"""
import gc
import time

try:
    from machine import Pin
except ImportError:  # on a computer, for the repository's test
    Pin = None

STEPS_PER_REV = 200
STEP_HZ = 675        # the board's step clock (spec Sec.4.2)
HIGH_US = 10         # the DRV8834 carrier needs at least 1.9 us


def _pins(reverse):
    step, direction = Pin(2, Pin.OUT, value=0), Pin(3, Pin.OUT, value=0)
    direction.value(1 if reverse else 0)
    time.sleep_us(50)
    return step


def _burst(step, n, hz):
    """n pulses at hz, the first at once. Each is timed from the first, so nothing accumulates."""
    start = time.ticks_us()
    for k in range(n + 1):
        due = time.ticks_add(start, k * 1000000 // hz)
        while time.ticks_diff(due, time.ticks_us()) > 0:
            pass
        if k < n:
            step.value(1)
            time.sleep_us(HIGH_US)
            step.value(0)


def doses(n, hz=STEP_HZ, gap_ms=50, reverse=False):
    step = _pins(reverse)
    for _ in range(n):
        gc.collect()         # between doses, so it never lands inside one
        _burst(step, STEPS_PER_REV, hz)
        time.sleep_ms(gap_ms)
    print(n, "doses sent,", n * STEPS_PER_REV, "steps")


def run(seconds, hz=STEP_HZ, reverse=False):
    step = _pins(reverse)
    for _ in range(seconds * hz // STEPS_PER_REV):      # a turn at a time
        _burst(step, STEPS_PER_REV, hz)
