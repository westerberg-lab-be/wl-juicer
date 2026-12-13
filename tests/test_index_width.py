# tests/test_index_width.py
"""How wide may the encoder's index be? (Step 9n.)

The witness stage was designed on an index ONE quadrature count wide, which the AMT112S's sheet
stated. Boxer's 9QX sheet (D9032.003 p.7) says only that Z comes once a revolution. These sweeps
answer, at the 9QX's 200 pulses a revolution (800 counts, 4 counts a commanded step), and through
the index gate gen_juicer_sequencer.py `_place_index_gate()` places:

  * CERTIFY: no width from 1 count to half a revolution lets a rotor that did not turn be counted
    as a dose, with the gate bypassed and Z's edges on A/B edges.
  * REFUSE: the narrow part. From 3 counts up, a ring at a stop loses the next dose at nearly
    every rest. With the gate on one count of the window, an index of 2 to 4 counts costs what 1
    count costs.
  * THE GATE'S OWN LIMIT: selected on an index wider than 4 counts, it opens twice a revolution
    and certifies a rotor that never turned. So it is fitted as a bypass, and the links move only
    on a measured width (spec section 12).

Nothing here is measured. The sweeps are the zero-delay model's (tests/test_witness_logic.py); the
gate's delay is in tests/timedsim.py and the timed suite runs through it."""
import math

import pytest

from tests import test_witness_logic as W

CHANNEL_STATES = [(False, False), (True, False), (True, True), (False, True)]   # forward order
LEVEL = {("A", True): "ENCODER_A", ("A", False): "ENCODER_A_N",
         ("B", True): "ENCODER_B", ("B", False): "ENCODER_B_N"}
BYPASS = {"IDX_SEL_A": "+5V", "IDX_SEL_B": "+5V"}


def links_for(state):
    """The links that pass the count where (A, B) == state."""
    return {"IDX_SEL_A": LEVEL[("A", state[0])], "IDX_SEL_B": LEVEL[("B", state[1])]}


class MemoSim(W.Sim):
    """`Sim`, remembering every (state, inputs) -> state it has already computed. The same device
    model with the same answers; a sweep revisits few states."""
    tables = {}

    def __init__(self, graph):
        super().__init__(graph)
        self.next, self.ids, self.states, self._graph = MemoSim.tables.setdefault(
            id(graph), ({}, {}, [], graph))
        self.sid = self._intern()

    def _intern(self):
        key = (tuple(sorted(self.net.items())), tuple(self.ff.values()),
               tuple(self.ffclk.values()), tuple(self.ctr.values()),
               tuple(self.ctrclk.values()))
        if key not in self.ids:
            self.ids[key] = len(self.states)
            self.states.append((dict(self.net), dict(self.ff), dict(self.ffclk),
                                dict(self.ctr), dict(self.ctrclk)))
        return self.ids[key]

    def goto(self, sid):
        self.sid, self.net = sid, self.states[sid][0]

    def tick(self, **inputs):
        key = (self.sid, tuple(inputs.items()))
        if key not in self.next:
            self.net, self.ff, self.ffclk, self.ctr, self.ctrclk = (
                dict(x) for x in self.states[self.sid])
            super().tick(**inputs)
            self.next[key] = self._intern()
        self.goto(self.next[key])
        return self.net["DOSE_PULSE"]


@pytest.fixture(scope="module")
def placed():
    return W.build_placed_graph()


@pytest.fixture(scope="module")
def boards(placed):
    """{name: the placed board with those links}. `state k` selects the window's k-th count."""
    out = {"bypass": W.with_index_links(placed, BYPASS)}
    for state in CHANNEL_STATES:
        out[state] = W.with_index_links(placed, links_for(state))
    return out


@pytest.fixture(autouse=True)
def memo(monkeypatch):
    monkeypatch.setattr(W, "Sim", MemoSim)


def board_for(boards, gate, idx_start):
    """The board whose gate passes count `gate` of an index that starts at count idx_start."""
    if gate is None:
        return boards["bypass"]
    return boards[CHANNEL_STATES[(idx_start + gate) % 4]]


# --- the gate, as placed --------------------------------------------------------------------

def gate_output(graph, a, b, z):
    sim = W.Sim(graph)
    sim.tick(ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z, POR_RC_RAW=False, PRIME_RAW=True,
             PURGE_RAW=True, DOSE_ACTIVE=False, STEP=False, STEP_CLK=False)
    return sim.net["ENCODER_Z"]


EVERY_INPUT = [(a, b, z) for a, b in CHANNEL_STATES for z in (False, True)]


def test_the_gate_is_fitted_as_a_bypass(boards):
    assert W.fitted_index_links() == BYPASS
    for a, b, z in EVERY_INPUT:
        assert gate_output(boards["bypass"], a, b, z) is z


@pytest.mark.parametrize("state", CHANNEL_STATES)
def test_each_pair_of_links_passes_one_count_of_the_index(boards, state):
    for a, b, z in EVERY_INPUT:
        assert gate_output(boards[state], a, b, z) is (z and (a, b) == state)


def test_a_missing_link_gives_no_index(placed):
    """Each IDX_SEL net has a 100k to GND, so an input with no link reads LOW: no index, which the
    board refuses (`test_a_wrong_link_refuses_every_dose`)."""
    for sel in BYPASS:
        pulls = [r for r, _ in placed.net_pins[sel] if r.startswith("R")
                 and "GND" in {placed.pin_net[(r, "1")], placed.pin_net[(r, "2")]}]
        assert len(pulls) == 1
        one_missing = W.with_index_links(placed, {k: v for k, v in BYPASS.items() if k != sel})
        assert not any(gate_output(one_missing, *i) for i in EVERY_INPUT)


def test_the_encoders_own_z_reaches_nothing_but_the_gate(placed):
    """Everything that reads the index reads it after the gate. A reader on the raw net would see
    the other counts of a wide index whatever the links say."""
    readers = {(placed.lib_id[r].split(":")[1], p) for r, p in placed.net_pins["ENCODER_Z_RAW"]}
    assert {part for part, _ in readers} == {"Encoder_5W", "R", "74LS11"}
    drivers = [(r, p) for r, p in placed.net_pins["ENCODER_Z"]
               if placed.pin_type[(r, p)] == "output"]
    assert [placed.lib_id[r] for r, _ in drivers] == ["74xx:74LS11"]
    assert not any(placed.lib_id[r].endswith("Encoder_5W") for r, _ in placed.net_pins["ENCODER_Z"])


# --- certify: a rotor that did not turn ------------------------------------------------------

class Parked:
    """A parked board moved by hand: whole stretches of rest are stepped once and remembered, so a
    sweep can afford every combination. Positions are in counts, motion in quarter counts."""

    def __init__(self, graph, idx_start, rest, prep, width, edges):
        self.enc = dict(idx_start=idx_start, idx_width=width, index_edges=edges)
        b = W.Bench(graph, idx_start, release_phase=0.37, rest_offset=rest, idx_width=width,
                    index_edges=edges)
        if prep != "prime":
            b.prime(purge=True, hold_steps=5)
        if prep == "purge then prime":
            b.prime(release_phase=0.37)
        b.idle(3)
        self.sim, self.pos, self.rests = b.sim, b.commanded, {}

    def put(self, clk, step, active):
        a, b, z = W.encoder(self.pos, **self.enc)
        return self.sim.tick(STEP_CLK=clk, STEP=step, ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                             DOSE_ACTIVE=active, PRIME_RAW=True, PURGE_RAW=True)

    def rest(self, steps, active):
        """`steps` commanded steps with the rotor still. True if the line fell after the train."""
        key = (self.sim.sid, math.floor(self.pos * 4), steps, active)
        if key not in self.rests:
            fell = False
            for _ in range(steps):
                for phase in (True, False):
                    high = self.put(phase, phase and active, active)
                    fell |= not active and not high
            self.rests[key] = self.sim.sid, fell
        sid, fell = self.rests[key]
        self.sim.goto(sid)
        return fell

    def settle(self, counts):
        for _ in range(int(abs(counts) * 4)):
            self.pos += math.copysign(.25, counts)
            for phase in (True, False):
                self.put(phase, False, False)
        self.rest(4, False)

    def dose(self, moves, tail=40):
        """A 200-step dose on a rotor that only ever moves by `moves`, [(step, counts)], at up to
        a full step a step. True if the board reports it complete."""
        self.sim.tick(DOSE_ACTIVE=True)
        n = 0
        for at, counts in moves:
            if n < 200 and at > n:
                self.rest(min(at, 200) - n, True)
            if at > max(n, 200) and self.rest(at - max(n, 200), False):
                return True
            n = max(n, at)
            quarters = int(abs(counts) * 4)
            while quarters > 0:
                active = n < 200
                for phase in (True, True, False, False):
                    if quarters > 0:
                        self.pos += math.copysign(.25, counts)
                        quarters -= 1
                    if not self.put(phase, phase and active, active) and not active:
                        return True
                n += 1
        if n < 200:
            self.rest(200 - n, True)
            n = 200
        return self.rest(200 + tail - n, False)


def false_doses(board_of, width, edges=(0.0, 0.0)):
    """Doses reported complete by a rotor that moved a few counts and never turned: every
    alignment, four rests, three ways of getting parked, a settle of up to 6 counts either way
    between doses, then a push of up to 8 counts either way late in the dose or just after it,
    with and without the opposite push before it."""
    bad, runs = [], 0
    for idx_start in range(4):
        graph = board_of(idx_start)
        for rest in (0.25, 1.25, 2.75, 3.75):
            for prep in ("prime", "purge", "purge then prime"):
                p = Parked(graph, idx_start, rest, prep, width, edges)
                sid0, pos0 = p.sim.sid, p.pos
                for settle in (-6, -3.5, -2, -1, -.5, 0, .5, 1, 2, 3, 4.5, 6):
                    p.sim.goto(sid0)
                    p.pos = pos0
                    p.settle(settle)
                    sid1, pos1 = p.sim.sid, p.pos
                    for counts in (.25, .5, 1, 2, 3, 4, 6, 8):
                        for sign in (1, -1):
                            for at in (194, 206):
                                for before in ([], [(100, -sign * counts)]):
                                    p.sim.goto(sid1)
                                    p.pos = pos1
                                    runs += 1
                                    if p.dose(before + [(at, sign * counts)]):
                                        bad.append((idx_start, rest, prep, settle,
                                                    sign * counts, at, before))
    return bad, runs


@pytest.mark.parametrize("width", [1, 2, 3, 4, 8, 16, 400])
def test_no_index_width_certifies_a_rotor_that_never_turned(boards, width):
    bad, runs = false_doses(lambda idx: boards["bypass"], width)
    assert runs == 36864
    assert not bad, f"{len(bad)} of {runs}: {bad[:3]}"


def test_the_certify_sweep_sees_the_hole_near_closed(boards):
    """Control: the board without NEAR certifies, so the sweep can."""
    without = W.without_near(boards["bypass"])
    bad, _ = false_doses(lambda idx: without, 1)
    assert len(bad) > 100


@pytest.mark.parametrize("width", [1, 2, 4])
def test_the_gate_on_the_windows_first_count_certifies_nothing_either(boards, width):
    bad, runs = false_doses(lambda idx: board_for(boards, 0, idx), width)
    assert not bad, f"{len(bad)} of {runs}: {bad[:3]}"


def test_the_gate_must_not_be_selected_on_an_index_wider_than_four_counts(boards):
    """The gate's safety limit, and why it is fitted as a bypass. Eight counts wide, the selected
    pair of levels comes twice while Z is HIGH, and a stalled rotor that is nudged, even a quarter
    count, at the end of the dose is certified."""
    bad, runs = false_doses(lambda idx: board_for(boards, 0, idx), 8)
    assert len(bad) > 1000, f"{len(bad)} of {runs}"


def test_the_gate_removes_the_z_edges_own_position(boards):
    """The sub-count residual (P-INDEX): a Z edge a quarter count off its A/B edge certifies a
    stalled rotor on every ungated board. On an index 3 counts wide, the gate on the middle
    count, which Z covers from end to end, leaves no Z edge in the circuit."""
    edges = (-0.25, 0.25)
    ungated, _ = false_doses(lambda idx: boards["bypass"], 3, edges)
    gated, _ = false_doses(lambda idx: board_for(boards, 1, idx), 3, edges)
    assert ungated and not gated


def test_the_gate_does_not_cure_a_one_count_index_that_sits_off_its_edges(boards):
    """So the gated count must be one that Z covers from end to end. An index one count wide and a
    quarter count late covers no count completely: gated or not, a Z edge stands inside a count and
    the residual stays. That is GL's case (ruling R-L47), not the gate's."""
    edges = (0.25, 0.25)
    gated, _ = false_doses(lambda idx: board_for(boards, 0, idx), 1, edges)
    ungated, _ = false_doses(lambda idx: boards["bypass"], 1, edges)
    assert gated and ungated


# --- refuse: what a width costs --------------------------------------------------------------

def doses_lost_to_a_ring(boards, gate, width, degrees):
    """The share of rests, over every alignment, at which a stop ring of this amplitude after a
    PRIME loses the next dose; and the doses lost with no ring at all."""
    lost = healthy = n = 0
    for idx_start in range(4):
        graph = board_for(boards, gate, idx_start)
        for k in range(8):
            n += 1
            for ring in (degrees, 0.0):
                b = W.Bench(graph, idx_start, release_phase=0.37, rest_offset=.25 + k / 2,
                            idx_width=width)
                rest, period = b.commanded, 4.0
                for j in range(int(6 * period * W.NSUB) if ring else 0):
                    t = (j + 1) / W.NSUB
                    b._sub(j % W.NSUB < W.NSUB // 2, False, False,
                           rest + ring / 360 * W.CPR * math.sin(2 * math.pi * t / period)
                           * math.exp(-max(0.0, t - period) / period))
                b.idle(10)
                refused = b.dose(1, idle_tail=30)[1] is None
                lost += refused and bool(ring)
                healthy += refused and not ring
    return lost / n, healthy


PRICE = {}


@pytest.fixture(scope="module")
def price(boards):
    def get(gate, width, degrees=0.45):
        key = (gate, width, degrees)
        if key not in PRICE:
            PRICE[key] = doses_lost_to_a_ring(boards, gate, width, degrees)
        return PRICE[key]
    return get


@pytest.mark.parametrize("gate, width", [(None, 1), (None, 2), (None, 3), (None, 4), (None, 8),
                                         (0, 2), (1, 3), (0, 4)])
def test_a_rotor_at_rest_loses_no_dose_at_any_of_these_widths(price, gate, width):
    assert price(gate, width)[1] == 0


def test_an_index_of_three_counts_or_more_loses_nearly_every_dose_after_a_ring(price):
    """0.45 degree is one count. One count wide costs half the rests (this is NEAR's known price at
    200 PPR, spec section 12's gate); three and up cost nearly all of them."""
    assert price(None, 1)[0] == pytest.approx(0.5, abs=0.02)
    assert price(None, 1)[0] < price(None, 2)[0] < price(None, 3)[0]
    assert all(price(None, w)[0] > 0.9 for w in (3, 4, 8))


@pytest.mark.parametrize("gate, width", [(0, 2), (1, 2), (0, 3), (1, 3), (0, 4), (3, 4)])
def test_the_gate_brings_two_to_four_counts_back_to_the_price_of_one(price, gate, width):
    assert price(gate, width)[0] <= price(None, 1)[0] + 1e-9


def test_a_wrong_link_refuses_every_dose(boards):
    """The gate on a pair of levels the window does not have: no index, so a PRIME runs to its
    trip, and the dose after it is refused."""
    for wrong in (1, 2, 3):
        b = W.Bench(board_for(boards, wrong, 0), 0, release_phase=0.37, park=False)
        b.prime(release_phase=0.37)
        assert b.sim.net["HOMED_N"] is True
        assert b.dose(1, idle_tail=60)[1] is None


def test_the_sweeps_use_the_encoders_own_resolution():
    assert (W.CPR, W.COUNTS_PER_STEP) == (800, 4)
