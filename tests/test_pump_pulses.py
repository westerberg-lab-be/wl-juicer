"""bench/pump_pulses.py: the pulse count is the pump-alone check's whole claim, so check it on a
fake clock. A dose that sent 199 or 201 pulses would read as a slipped or a good pump. Its rate must
be the board's own step clock, or it would test another dose."""
import importlib.util
import pathlib

import pytest

from wl_xreward import witness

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


@pytest.mark.parametrize("hz, reverse", [(675, False), (500, False), (675, True)])
def test_every_dose_is_200_steps_at_constant_rate(bench, hz, reverse):
    mod, log = bench
    mod.doses(3, hz=hz, reverse=reverse)
    rises = [t for t, v in log[2] if v == 1]
    assert len(rises) == 3 * 200
    period = 1e6 / hz
    for d in range(3):
        dose = rises[d * 200:(d + 1) * 200]
        assert all(abs(b - a - period) <= 3 for a, b in zip(dose, dose[1:]))  # no ramp
        assert abs(dose[-1] - dose[0] - 199 * period) <= 3                    # and no drift
    for d in (1, 2):
        assert rises[d * 200] - rises[d * 200 - 1] >= 50_000 + period - 3     # the 50 ms gap
    assert log[3][-1][1] == (1 if reverse else 0)


def test_the_default_rate_is_the_boards_step_clock(bench):
    mod, log = bench
    mod.doses(1)
    rises = [t for t, v in log[2] if v == 1]
    turn_ms = (rises[-1] - rises[0]) / 199 * 200 / 1000
    assert abs(turn_ms - witness.BOARD_REVOLUTION_PERIOD_MS) < 0.05
    mod.doses(1, hz=1000)                                  # control: the old rate fails the same check
    old = [t for t, v in log[2] if v == 1][200:]
    assert abs((old[-1] - old[0]) / 199 * 200 / 1000 - witness.BOARD_REVOLUTION_PERIOD_MS) > 90


def test_run_turns_whole_revolutions(bench):
    mod, log = bench
    mod.run(10)
    assert sum(v for _, v in log[2]) == 33 * 200           # 10 s at 296.3 ms a turn, whole turns
