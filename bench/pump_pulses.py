"""Step pulses for the pump bench test (docs/pump-bench-test.md). MicroPython, Raspberry Pi Pico.

GP2 -> driver STEP, GP3 -> driver DIR, GND -> driver GND. Runs nothing until you call it:

    doses(100)                      100 doses of one revolution, 200 ms each, 50 ms apart
    doses(100, ms=300)              the 300 ms fallback
    doses(20, gap_ms=1000)          slower, for weighing
    doses(100, reverse=True)        the PURGE direction
    run(10)                         10 s of continuous turning, to fill the tube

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
HIGH_US = 10         # the DRV8834 carrier needs at least 1.9 us


def _pins(reverse):
    step, direction = Pin(2, Pin.OUT, value=0), Pin(3, Pin.OUT, value=0)
    direction.value(1 if reverse else 0)
    time.sleep_us(50)
    return step


def _burst(step, n, period_us):
    """n pulses, one every period_us, the first at once."""
    due = time.ticks_us()
    for _ in range(n):
        while time.ticks_diff(due, time.ticks_us()) > 0:
            pass
        step.value(1)
        time.sleep_us(HIGH_US)
        step.value(0)
        due = time.ticks_add(due, period_us)
    while time.ticks_diff(due, time.ticks_us()) > 0:
        pass


def doses(n, ms=200, gap_ms=50, reverse=False):
    step = _pins(reverse)
    period_us = ms * 1000 // STEPS_PER_REV
    for _ in range(n):
        gc.collect()         # between doses, so it never lands inside one
        _burst(step, STEPS_PER_REV, period_us)
        time.sleep_ms(gap_ms)
    print(n, "doses sent,", n * STEPS_PER_REV, "steps")


def run(seconds, ms=200, reverse=False):
    step = _pins(reverse)
    _burst(step, seconds * 1000 // ms * STEPS_PER_REV, ms * 1000 // STEPS_PER_REV)
