"""The dose limit's bench (Step 9u): the placed netlist's dose queue (tests/queue_sim.py) closed through
the real supervisor_tick, with the MCU's own clock.

The MCU's milliseconds are `scale` of the board's (HSI16 against the step clock's crystal). A pass reads
as firmware/platform/g030/io.c does, in its order: the STEP count, then the request count, then the gate,
`READ_NS` into the millisecond; and drives ARM_SW and the motor's cut `WRITE_NS` in. A late tick is a pass whose end stalls
(a flash append): its outputs are already written, and the next read comes `late` ms later.

The box is taken from the last tick before it arms (`about_to_arm`), so the arm edge is in every run.
Everything but the queue is held at a good board's levels: battery, reservoir, bypass link set.
"""
from functools import lru_cache

from tests.queue_sim import MS, QueueSim
from tests.supervisor_board import adc_reading, cascade_read, pack_samples
from wl_xreward import supervisor as S
from wl_xreward.status_link import parse_status_line, why_text

READ_NS, READ_STEP_NS, WRITE_NS = 80e3, 1e3, 750e3
BUILD = S.BuildInfo(3, "0.0.0-test")
VREFINT_CAL = 1654
# HSI16 over 0-85 C, -1.85 / +1.55 % (spec section 4.2): a fast MCU clock has short milliseconds.
SCALES = (1 / 1.0155, 1.0, 1 / 0.9815)
# Sample to sample over a persist's stall, in the MCU's milliseconds. test_firmware_build.py's kick to kick,
# 43.65 ms, and a read, about 44.1; and the flash's 40.625 ms are the board's, up to 41.3 of a fast MCU's.
LONGEST_LATE_MS = 45


def raw(preset, gate=1, steps=0, requests=0, ovf=0, button=1):
    vbat, vref = adc_reading(7400, 3300)
    return S.RawInputs(abd_out=1, float_sw=0, bypass=0, preset_samples=pack_samples(cascade_read(preset)),
                       vbat_raw=vbat, vrefint_raw=vref, gate=gate, step_count=steps & 0xFFFF,
                       tube_button=button, queue_overflow=ovf, request_count=requests & 0xFFFF)


@lru_cache(maxsize=None)
def about_to_arm(preset, steps=0, requests=0):
    """(the state before the tick that arms, that tick's now_ms), the two counters standing still."""
    s, now = S.SupervisorState.at_power_up(0, 0, VREFINT_CAL), 0
    r = raw(preset, steps=steps, requests=requests)
    while True:
        after, out = S.supervisor_tick(s, r, now, BUILD)
        if out.arm_sw_mcu:
            return s, now
        s, now = after, now + 1
        assert now < 20_000


class LimitBench:
    def __init__(self, graph, preset=200, scale=1.0, phase=0.0, sim=QueueSim, count0=(0, 0),
                 dead_steps=False, dead_requests=False, **kw):
        self.q = sim(graph, steps=preset, **kw)
        self.q.run(phase * MS + 5 * MS)
        self.preset, self.first_preset, self.scale = preset, preset, scale
        self.s, self.now = about_to_arm(preset, *count0)
        self.count0, self.seen = count0, len(self.q.log)
        self.steps, self.requests = count0
        self.next_tick = self.q.t                # the board time of the tick at self.now
        self.vector = []
        self.dead_steps, self.dead_requests = dead_steps, dead_requests
        self.armed_at = self.stopped_at = None
        self.ticks = 0
        self.cut, self.cuts = False, []          # MOTOR_CUT_MCU, and each change of it: (board time, level)

    # -- the pins
    def _count(self):
        log = self.q.log
        for t, net, v in log[self.seen:]:
            if v and net == "STEP" and not self.dead_steps:
                self.steps += 1
            elif v and net == "REWARD_IN" and not self.dead_requests:
                self.requests += 1
        self.seen = len(log)

    def _to(self, t):
        if t > self.q.t:
            self.q.run(t - self.q.t)

    def tick(self, late=0):
        """One pass, then `late` more ms with no tick (its stall)."""
        t0 = self.next_tick
        self._to(t0 + READ_NS * self.scale)
        self._count()
        steps = self.steps
        self._to(self.q.t + READ_STEP_NS)
        self._count()
        requests = self.requests                 # a STEP edge since the first read is the next tick's
        self._to(self.q.t + READ_STEP_NS)
        gate = int(self.q.net["ARM_GATE_X"])
        r = raw(self.preset, gate, steps, requests, int(self.q.net["QUEUE_OVERFLOW"]))
        self.s, out = S.supervisor_tick(self.s, r, self.now, BUILD)
        self.vector.append((self.now, r, out))
        self._to(t0 + WRITE_NS * self.scale)
        if out.arm_sw_mcu != int(self.q.net["ARM_SW"]):
            self.q.drive(ARM_SW=bool(out.arm_sw_mcu))
            if out.arm_sw_mcu:
                self.armed_at = self.q.t
            elif self.stopped_at is None:
                self.stopped_at = self.q.t
        self._drive_cut(bool(out.motor_cut_mcu))
        self.now = (self.now + 1 + late) & S.MS_CLOCK_MASK
        self.next_tick = t0 + (1 + late) * MS * self.scale
        self.ticks += 1
        self.out = out
        return out

    def run(self, ms, late=None):
        """`ms` MCU milliseconds. `late(bench)` gives each pass's stall in ms, or 0."""
        end = self.now + ms
        while self.now < end:
            self.tick(late(self) if late else 0)
        return self

    def reset(self, kept=None):
        """The MCU resets now: ARM_SW falls to its pull, both timers restart at 0, the RAM is new but for the
        kept word (`kept` in its place, if given). The cut falls to its pull too, and is driven again within
        the start-up if the word asks for it (safe.c): no time passes here."""
        self._count()
        self.q.drive(ARM_SW=False)
        self.steps = self.requests = 0
        if kept is None:
            kept = self.out.kept
        self.s = S.SupervisorState.at_power_up(self.now, 0, VREFINT_CAL, kept)
        self._drive_cut(bool(kept & (S.KEPT_LIMIT | S.KEPT_PRESS)))

    def power_cycle(self):
        """As a reset, and nothing kept."""
        self.reset(kept=0)

    def _drive_cut(self, cut):
        if cut != self.cut:
            self.cut = cut
            self.cuts.append((self.q.t, cut))

    def request_at(self, dt_ns, width=200e3):
        self.q.at(dt_ns, REWARD_IN=True)
        self.q.at(dt_ns + width, REWARD_IN=False)

    # -- what happened
    @property
    def tripped(self):
        return self.s.limit.latched

    def pumped(self, since=0.0):
        """The STEP edges the motor could follow: those with no cut."""
        def is_cut(t):
            return next((v for at, v in reversed(self.cuts) if at <= t), False)
        return sum(not is_cut(t) for t in self.q.rises("STEP") if t >= since)

    def doses(self):
        return self.q.doses()

    def why(self):
        """Each status line's reasons, in order, as names."""
        return [why_text(parse_status_line(o.report).why) for _, _, o in self.vector
                if o.report is not None]
