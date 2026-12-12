"""bench/pump_pulses.py: the pulse count is the bench test's whole claim, so check it on a fake
clock. A dose that sent 199 or 201 pulses would read as a slipped or a good pump."""
import importlib.util
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent


class FakeTime:
    def __init__(self):
        self.now = 0

    def ticks_us(self):
        self.now += 1
        return self.now

    def ticks_diff(self, a, b):
        return a - b

    def ticks_add(self, a, b):
        return a + b

    def sleep_us(self, n):
        self.now += n

    def sleep_ms(self, n):
        self.now += n * 1000


@pytest.fixture
def bench():
    spec = importlib.util.spec_from_file_location("pump_pulses", REPO / "bench" / "pump_pulses.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    clock, log = FakeTime(), {2: [], 3: []}

    class FakePin:
        OUT = 1

        def __init__(self, n, mode, value=0):
            self.n = n

        def value(self, v):
            log[self.n].append((clock.now, v))

    mod.time, mod.Pin = clock, FakePin
    return mod, log


@pytest.mark.parametrize("ms, reverse", [(200, False), (300, False), (200, True)])
def test_every_dose_is_200_steps_at_constant_rate(bench, ms, reverse):
    mod, log = bench
    mod.doses(3, ms=ms, reverse=reverse)
    rises = [t for t, v in log[2] if v == 1]
    assert len(rises) == 3 * 200
    period = ms * 1000 / 200
    for d in range(3):
        dose = rises[d * 200:(d + 1) * 200]
        assert all(abs(b - a - period) <= 2 for a, b in zip(dose, dose[1:]))  # no ramp
    for d in (1, 2):
        assert rises[d * 200] - rises[d * 200 - 1] >= 50_000 + period         # the 50 ms gap
    assert log[3][-1][1] == (1 if reverse else 0)


def test_run_turns_whole_revolutions(bench):
    mod, log = bench
    mod.run(10)
    assert sum(v for _, v in log[2]) == 10 * 1000 // 200 * 200
