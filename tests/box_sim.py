"""The dose queue AND the witness stage in one model (Step 9t fix round 1; ruling R-L108).

`queue_sim.QueueSim` runs a request to a dose but is told STALL_N and PARK; `test_witness_logic.Sim`
runs the watchdog, the stall latch and the park but is told DOSE_ACTIVE and STEP. Neither alone can say
what a supervisor stop does to a dose, because the watchdog decides it. `BoxSim` runs both on the same
netlist and wires each one's outputs to the other's inputs:

    queue -> witness   STEP_CLK, STEP, DOSE_ACTIVE, DOSE_DONE_CLK
    witness -> queue   STALL_N, PARK
    the caller         ARM_SW, PRIME_RAW, PURGE_RAW, POR_RC_RAW to both; REWARD_IN to the queue

A step is NSUB (32) sub-ticks. The queue half runs in nanoseconds to 2 us past each sub-tick; the witness
half is then ticked, and what it changed reaches the queue half at once: a stall or a park is seen at
most 46 us late, against a 1481 us step. The rotor follows each STEP edge over the next step, in the DIR
latched at the edge, unless `jam_at` stops it.
"""
import copy

from tests.queue_sim import STEP_NS, QueueSim
from tests.test_witness_logic import (ALIGNED_ON, COUNTS_PER_STEP, NSUB, STEPS_PER_REV, Bench,
                                      encoder)

SUB_NS = STEP_NS / NSUB


class Memo:
    """`Sim`, with every (state, inputs) -> state transition remembered: the tail of one cut is the tail
    of the next. The states are interned, so equal states are one object and `state` can be compared."""

    def __init__(self, sim):
        self.sim, self.states, self.next = sim, {}, {}
        self.state = self._intern()

    def _intern(self):
        s = self.sim
        key = (tuple(sorted(s.net.items())), tuple(s.ff.items()), tuple(s.ffclk.items()),
               tuple(s.ctr.items()), tuple(s.ctrclk.items()))
        if key not in self.states:
            self.states[key] = (len(self.states), dict(s.net), dict(s.ff), dict(s.ffclk), dict(s.ctr),
                                dict(s.ctrclk))
        return self.states[key]

    def tick(self, state, inputs):
        hit = self.next.get((state[0], inputs))
        if hit is None:
            s = self.sim
            s.net, s.ff, s.ffclk, s.ctr, s.ctrclk = (dict(x) for x in state[1:])
            s.tick(**dict(inputs))
            hit = self.next[(state[0], inputs)] = self._intern()
        return hit


class BoxSim:
    def __init__(self, graph, revs=1, idx_start=ALIGNED_ON, rest_offset=0.0, jam_at=None):
        """A box PRIMEd, armed and idle."""
        bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
        self.memo = Memo(bench.sim)
        self.w, self.pos, self.idx = self.memo.state, bench.commanded, idx_start
        self.q = QueueSim(graph, steps=revs * STEPS_PER_REV)
        self.jam_at, self.steps = jam_at, 0
        self.moving, self.dir, self.step_was = 0, 1.0, False
        self.raw = dict(ARM_SW=True, PRIME_RAW=True, PURGE_RAW=True, POR_RC_RAW=True)
        self.q.run(-self.q.t % STEP_NS)
        self.k = round(self.q.t / SUB_NS)
        self.set(ARM_SW=True)
        self.run(100)
        assert self.net("ARM") and not self.net("DOSE_PULSE")

    def fork(self):
        c = copy.copy(self)
        c.raw = dict(self.raw)
        q = c.q = copy.copy(self.q)
        for name in ("net", "due", "last", "ctr", "mr_fell", "mono"):
            setattr(q, name, dict(getattr(q, name)))
        q.q, q.dead, q.log, q.violations = list(q.q), set(q.dead), [], []
        return c

    def net(self, name):
        """The queue half's net if it has one, else the witness half's."""
        return self.q.net[name] if name in self.q.net else self.w[1][name]

    def set(self, **raw):
        self.raw.update(raw)
        self.q.drive(**raw)

    def request(self):
        """A 0.1 ms command. Returns at once; the dose starts in the sub-ticks after."""
        self.q.drive(REWARD_IN=True)
        self.q.at(1e5, REWARD_IN=False)

    def sub(self):
        q = self.q
        self.k += 1
        q.run(self.k * SUB_NS + 2000 - q.t)
        step = q.net["STEP"]
        if step and not self.step_was:
            self.steps += 1
            self.moving, self.dir = NSUB, 1.0 if self.w[1]["DIR"] else -1.0
            if self.jam_at is not None and self.steps > self.jam_at:
                self.moving = 0
        self.step_was = step
        if self.moving:
            self.moving -= 1
            self.pos += self.dir * COUNTS_PER_STEP / NSUB
        a, b, z = encoder(self.pos, self.idx)
        self.w = self.memo.tick(self.w, tuple(sorted(dict(
            self.raw, STEP=step, STEP_CLK=q.net["STEP_CLK"], DOSE_ACTIVE=q.net["DOSE_ACTIVE"],
            DOSE_DONE_CLK=q.net["DOSE_DONE_CLK"], ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z).items())))
        for n in ("STALL_N", "PARK"):
            if q.net[n] != self.w[1][n]:
                q.drive(**{n: self.w[1][n]})

    def run(self, steps):
        for _ in range(round(steps * NSUB)):
            self.sub()

    SEEN = ("DOSE_ACTIVE", "ARM", "ARM_GATE_X", "STALL_N", "PARK", "DOSE_PULSE", "HOMED_N")

    def settle(self, most=6000):
        """Run until a longer wait can change nothing, and return the steps it took: the nets above, the
        queue, the rotor and the step count hold for 40 whole steps (the rate counter needs 34), and the
        witness half is in a state it has been in before during that hold. Its inputs then repeat too, so
        all it can do is go round (the watchdog counts on behind a latched stall)."""
        been, was = set(), None
        for ran in range(1, most):
            self.run(1)
            now = [self.net(n) for n in self.SEEN] + [self.q.queued, self.pos, self.given()]
            if now != was:
                been, was, since = set(), now, ran
            elif self.w[0] in been and ran - since >= 40:
                return ran
            been.add(self.w[0])
        raise AssertionError("the box did not settle")

    def given(self):
        return len(self.q.rises("GATED_STEP"))
