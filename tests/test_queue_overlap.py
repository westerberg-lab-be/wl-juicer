"""Step 9t fix round 2 (ruling R-L111): a request that overlaps a dose start is counted once, and so is
the dose.

The queue counter (U11, a 74HC193) counts a request on UP and a dose on DOWN, and each count needs the
other clock HIGH (TI SCLS122, note B). The board before this step pulsed both for ~12 us at unrelated
times, so 24 us of phases round every dose start lost a request or invented a dose. The cure is
gen_juicer_sequencer.py _place_request_hold_off(): WAIT, then the count, with dose starts held off.

Every sweep is the placed netlist in tests/queue_sim.py. `before_the_hold_off` is the control.
"""
import heapq
import importlib.util
import random
import re
import shutil
from pathlib import Path

import pytest

from hardware.gen import fiber_links as F
from tests.queue_sim import (MONO_PD, MONO_WIDTH, MS, START_RC, STEP_NS, US, QueueSim, before_the_hold_off,
                             moved)
from tests.test_stop_discard import armed, stop
from tests.test_witness_logic import _driver, build_graph

HW = Path(__file__).resolve().parent.parent / "hardware"
W, B, L = "REQ_WAIT_RC", "REWARD_EDGE_N_RC", "PRESET_LOAD_N_RC"
# hardware/spice/request_hold_off.py's extremes, rounded outward, us. Each pulse is taken at its own.
SPAN = {L: (9.0, 16.1), W: (19.2, 34.7), B: (40.1, 75.5)}
CORNERS = {"nominal": {}, **{f"{'<>'[a]}{'<>'[b]}{'<>'[c]}": {L: SPAN[L][a] * US, W: SPAN[W][b] * US,
                                                            B: SPAN[B][c] * US}
                             for a in (0, 1) for b in (0, 1) for c in (0, 1)}}
UP_DOWN_MIN = 36                          # ns: SCLS122's largest pulse width and set-up figure at 4.5 V


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def waiting(graph, n, steps=20, **kw):
    """(a box with `n` requests waiting and no dose running, when its next dose starts)."""
    s = armed(graph, steps=steps, **kw)
    s.request(n + 1, width=0.2 * MS, gap=0.1 * MS)
    while s.net["DOSE_ACTIVE"]:
        s.run(10 * US)
    assert s.queued == n
    ahead = s.fork()
    ahead.run(60 * MS)
    return s.fork(), ahead.rises("DOSE_ACTIVE")[0]


def one_request(base, at, run=1 * MS):
    s = base.fork()
    s.run(at - s.t)
    s.drive(REWARD_IN=True)
    s.at(200 * US, REWARD_IN=False)
    s.run(run)
    return s


def right(s, n):
    """One count, one dose begun, one load, and neither clock moved while the other was LOW."""
    dose = [v for _, k, v in s.log if k == "DOSE_ACTIVE"]
    return (s.queued == n and dose == [True] and len(s.rises("PRESET_LOAD_N")) == 1
            and not s.overlaps and not s.violations and not s.net["QUEUE_OVERFLOW"])


def phases(lo, hi, step):
    return [lo + k * step for k in range(int(round((hi - lo) / step)) + 1)]


# ------------------------------------------------------------------------------- structure

def test_the_wiring(graph):
    def drives(net, part, ins):
        assert _driver(graph, net) == (part, sorted(ins)), net
    drives("REWARD_COUNT_P", "74LVC1G08", ["REWARD_EDGE_P", "REQ_WAIT_N"])
    drives("GATED_UP", "74HC00", ["QUEUE_ROOM", "REWARD_COUNT_P"])
    drives("DOSE_START_Y", "74LS08", ["ARM_NO_REQ", "DOSE_ACTIVE_BAR"])
    assert [graph.pin_net.get(("U20", p)) for p in ("9", "10", "11", "5", "12")] == [
        "GND", "REWARD_IN", "+5V", None, "REQ_WAIT_N"]
    assert [graph.pin_net[("U16", p)] for p in ("1", "2", "3", "13", "4")] == [
        "REQ_WAIT_N", "+5V", "+5V", "REWARD_EDGE_P", "REQ_BUSY_N"]
    # U8, a 74HC157: select, ~E, I0b, I1b, Zb
    assert [graph.pin_net[("U8", p)] for p in ("1", "15", "5", "6", "7")] == [
        "ARM", "GND", "GND", "REQ_BUSY_N", "ARM_NO_REQ"]
    assert graph.pin_net[("U20", "2")] == "REWARD_COUNT_P"
    assert graph.pin_net[("U11", "5")] == "GATED_UP" and graph.pin_net[("U11", "4")] == "PRESET_LOAD_N"


def placed_value(ref):
    text = (HW / "juicer" / "juicer.net").read_text()
    return re.search(rf'\(ref "{ref}"\)\s*\(value "([^"]+)"\)', text)[1]


def between(graph, a, b):
    """The value of the one R or C across two nets."""
    (ref,) = [r for r, pins in graph.comp_pins.items() if r[0] in "RC" and len(pins) == 2
              and {graph.pin_net[(r, p)] for p in pins} == {a, b}]
    return placed_value(ref)


def test_the_placed_values_are_the_modelled_widths(graph):
    ohm = {"22k": 22e3, "47k": 47e3, "100k": 100e3}
    for net in (L, W, B, "OVERFLOW_EVENT_N_RC"):
        assert between(graph, net, net + "B") == "1nF"
        assert 0.55 * ohm[between(graph, net + "B", "+5V")] == pytest.approx(MONO_WIDTH[net], rel=0.02)
    assert between(graph, "DOSE_START_POS", "DOSE_START_RC") == "10k"
    assert between(graph, "DOSE_START_RC", "GND") == "1nF"
    assert START_RC["typ"][0] == 10e3                                           # 10k x 1 nF, in ns


# -------------------------------------------------------------- the fault, then the cure

@pytest.mark.parametrize("delays", ["typ", "max"])
def test_negative_control_the_old_circuit_loses_and_invents(graph, delays):
    base, start = waiting(before_the_hold_off(graph), 7, delays=delays)
    count = {o: one_request(base, start + o * US).queued for o in phases(-20, 20, 0.5)}
    lost = [o for o, q in count.items() if q == 6]
    invented = [o for o, q in count.items() if q == 8]
    assert len(lost) in (24, 25) and -12.2 <= min(lost) and max(lost) <= 0.1, lost
    assert len(invented) in (24, 25) and -0.1 <= min(invented) and max(invented) <= 12.2, invented


@pytest.mark.parametrize("delays", ["typ", "max"])
@pytest.mark.parametrize("n", range(1, 15))
def test_a_request_at_any_phase_of_a_dose_start_counts_once(graph, n, delays):
    base, start = waiting(graph, n, delays=delays)
    bad = [o for o in phases(-90, 40, 0.5) if not right(one_request(base, start + o * US), n)]
    assert bad == []


@pytest.mark.parametrize("delays, rc", [("typ", "quick"), ("typ", "narrow"), ("max", "narrow"),
                                        ("max", "slow")])
@pytest.mark.parametrize("corner", CORNERS)
def test_it_holds_at_every_corner_of_the_three_pulses(graph, corner, delays, rc):
    base, start = waiting(graph, 7, delays=delays, start_rc=rc, widths=CORNERS[corner])
    bad = [o for o in phases(-110, 30, 0.5) if not right(one_request(base, start + o * US), 7)]
    assert bad == []


@pytest.mark.parametrize("delays, rc", [("typ", "typ"), ("typ", "narrow"), ("max", "narrow"),
                                        ("max", "slow")])
def test_the_moment_a_request_and_a_start_contend(graph, delays, rc):
    """At 2 ns, across every phase at which the hold-off closes on a start already under way. The
    control is the same board with U30 on DOSE_START_POS, no RC: the set pulse is cut short, the load
    runs, the latch does not take, and the dose is counted twice."""
    base, start = waiting(graph, 3, delays=delays, start_rc=rc)
    closest = 1e9
    for o in phases(-9000, 400, 2) if rc == "slow" else phases(-7000, 400, 2):
        s = one_request(base, start + o, run=0.1 * MS)
        assert right(s, 3), o
        up, down = s.rises("GATED_UP"), [t for t, k, v in s.log if k == "PRESET_LOAD_N" and not v]
        closest = min([closest] + [abs(a - b) for a in up for b in down])
    assert closest > 50 * UP_DOWN_MIN

    bare = moved(graph, {("U30", "9"): "DOSE_START_POS"})
    base, start = waiting(bare, 3, delays=delays)
    assert any(not right(one_request(base, start + o, run=0.1 * MS), 3) for o in phases(-400, 0, 2))


# ---------------------------------------- every delay its own (fix round 3, ruling R-L112)

def on_q(graph):
    """Fix round 2's wiring (ac112b7): BUSY triggered by U20's Q, beside the ~Q that gates the count."""
    return moved(graph, {("U20", "5"): "REQ_WAIT_P", ("U16", "2"): "REQ_WAIT_P", ("U16", "1"): "GND"})


def one_board(graph, seed, shots=60):
    """[wrong phases] of one random board: every output's delay (so Q and ~Q apart) 0.2 to 2 times its
    data sheet's figure, each pulse anywhere in its range, any START_RC corner, 1 to 14 waiting."""
    r = random.Random(seed)
    f = {}
    kw = dict(delays=r.choice(["typ", "max"]), start_rc=r.choice(sorted(START_RC)),
              widths={k: r.uniform(*SPAN[k]) * US for k in sorted(SPAN)},
              factor=lambda ref, pin: f.setdefault((ref, pin), r.uniform(0.2, 2.0)))
    n = r.choice([1, 3, 7, 14])
    s = armed(graph, steps=20, **kw)
    s.request(n + 1, width=0.2 * MS, gap=0.1 * MS)
    while s.net["DOSE_ACTIVE"]:
        s.run(10 * US)
    if s.queued != n:
        return ["every request"]
    ahead = s.fork()
    ahead.run(60 * MS)
    start = ahead.rises("DOSE_ACTIVE")[0]
    at = [r.uniform(-110, 30) * US for _ in range(shots)] + [r.uniform(-9, 0.5) * US for _ in range(shots)]
    return [o for o in at if not right(one_request(s, start + o, run=0.4 * MS), n)]


@pytest.mark.parametrize("block", range(12))
def test_no_order_of_the_gate_delays_breaks_it(graph, block):
    """240 random boards. The count cannot rise until the net that holds it shut has fallen."""
    assert {k: b for k in range(20 * block, 20 * block + 20) if (b := one_board(graph, k))} == {}


def test_negative_control_busy_on_q_fails_on_some_boards(graph):
    """The same boards on ac112b7's wiring: where ~Q lags Q, every request counts twice."""
    bad = [k for k in range(60) if one_board(on_q(graph), k, shots=4)]
    assert len(bad) >= 3, bad


@pytest.mark.parametrize("delays, lag", [("typ", 35), ("max", 90)])
def test_a_late_not_q_on_the_wait_counts_once(graph, delays, lag):
    """U20's ~Q `lag` ns behind its Q, all else nominal: one count now, two on ac112b7's wiring."""
    pd = MONO_PD[delays]

    def counts(g):
        s = armed(g, steps=20, delays=delays,
                  factor=lambda ref, pin: 1 + lag / pd if (ref, pin) == ("U20", "12") else 1.0)
        s.request(1, width=0.2 * MS, gap=1 * MS)
        return len(s.rises("GATED_UP"))
    assert counts(graph) == 1
    assert counts(on_q(graph)) == 2


# ---------------------------------------- single faults (review 3; design-review BL-46)

class Stuck(QueueSim):
    """A box with one net stuck from `stick()` on."""
    stuck = {}

    def hold(self, net, value):
        """Force `net` now. A net already at `value` stays there: writing its opposite first (as this did
        until fix round 4) let the simulator drop the write and leave the net at the wrong level."""
        self.stuck, self.last[net] = {net: value}, value
        heapq.heappush(self.q, (self.t, next(self._n), net, value))
        self._drain(self.t)
        assert self.net[net] == value, net

    def stick(self, net, value):
        self.hold(net, value)
        self.run(200 * MS)
        assert self.net[net] == value, net

    def _fire(self, net, value):
        super()._fire(net, self.stuck.get(net, value) if isinstance(net, str) else value)


def doses_with(graph, net, value, requests=3, widths=None):
    """(doses given before any request, doses for `requests`, steps while stopped)."""
    s = Stuck(graph, steps=20, widths=widths)
    s.drive(ARM_SW=True)
    s.run(100 * MS)
    t = s.t
    if net:
        s.stick(net, value)
    before = len(s.rises("DOSE_ACTIVE", t))
    s.request(requests, width=1 * MS, gap=150 * MS)
    s.run(1000 * MS)
    after = len(s.rises("DOSE_ACTIVE", t)) - before
    s.drive(ARM_SW=False)
    s.run(1 * MS)
    stopped = s.t
    s.run(200 * MS)
    return before, after, s.steps_since(stopped)


@pytest.mark.parametrize("net, value", [
    ("REQ_WAIT_N", False), ("REQ_WAIT_N", True), ("REWARD_EDGE_P", False), ("REQ_BUSY_N", False),
    ("REWARD_COUNT_P", False), ("REWARD_COUNT_P", True), ("ARM_NO_REQ", False), ("DOSE_START_RC", False)])
def test_a_single_fault_that_stops_every_dose(graph, net, value):
    """The box still reads armed. A request with no dark after it is what shows it."""
    assert doses_with(graph, net, value) == (0, 0, 0)


@pytest.mark.parametrize("net", ["REQ_BUSY_N", "ARM_NO_REQ"])
def test_a_single_fault_nothing_shows(graph, net):
    """Doses are right until a request meets a start: only the bench row finds these."""
    assert doses_with(graph, net, True) == (0, 3, 0)


def test_c216_open_brings_the_race_back_unseen(graph):
    short = {W: 0.3 * US}
    assert doses_with(graph, None, None, widths=short) == (0, 3, 0)
    base, start = waiting(graph, 7, widths=short)
    assert any(not right(one_request(base, start + o * US), 7) for o in phases(-20, 20, 0.5))


def test_a_stuck_high_count_input_gives_doses_until_the_box_is_stopped(graph):
    """REWARD_EDGE_P stuck HIGH holds UP LOW, so DOWN no longer counts: one request, doses without end.
    A stop ends them, and none follows the re-arm by itself. QUEUE_NOT_EMPTY stuck HIGH always did
    the same; the board before fix round 2 gave nothing with REWARD_EDGE_P stuck."""
    before, after, stopped = doses_with(graph, "REWARD_EDGE_P", True, requests=1)
    assert before == 0 and after > 10 and stopped == 0
    assert doses_with(before_the_hold_off(graph), "REWARD_EDGE_P", True, requests=1) == (0, 0, 0)
    assert doses_with(before_the_hold_off(graph), "QUEUE_NOT_EMPTY", True, requests=1)[1] > 10


def test_a_stuck_high_start_steps_while_armed_only(graph):
    for g, net in ((graph, "DOSE_START_RC"), (before_the_hold_off(graph), "DOSE_START_POS")):
        s = Stuck(g, steps=20)
        s.drive(ARM_SW=True)
        s.run(100 * MS)
        s.stick(net, True)
        s.run(500 * MS)
        assert len(s.rises("GATED_STEP")) > 400                    # a dose is 20 steps here
        s.drive(ARM_SW=False)
        s.run(1 * MS)
        t = s.t
        s.run(200 * MS)
        assert s.steps_since(t) == 0


def test_negative_control_without_the_start_hold_off_it_still_fails(graph):
    """U25 back on ARM: the wait alone does not keep a dose from starting inside the count."""
    base, start = waiting(moved(graph, {("U25", "4"): "ARM"}), 7)
    assert any(not right(one_request(base, start + o * US), 7) for o in phases(-60, 0, 0.5))


@pytest.mark.parametrize("delays", ["typ", "max"])
def test_the_clock_pulses_are_long_enough(graph, delays):
    for corner in CORNERS.values():
        base, start = waiting(graph, 7, delays=delays, widths=corner)
        for o in (-60 * US, -30 * US, -5 * US, 5 * US, 30 * US):
            s = one_request(base, start + o)
            for net in ("GATED_UP", "PRESET_LOAD_N"):
                edges = [(t, v) for t, k, v in s.log if k == net]
                assert [v for _, v in edges] == [False, True]
                assert edges[1][0] - edges[0][0] > 100 * UP_DOWN_MIN


# ------------------------------------------------------------- the ends of the queue

@pytest.mark.parametrize("delays", ["typ", "max"])
def test_an_idle_box_gives_one_dose_for_one_request(graph, delays):
    """Nothing waiting: at rest, and at every phase of the re-trigger inhibit's end."""
    s = armed(graph, steps=20, delays=delays)
    s.request(1, width=0.2 * MS, gap=0)
    while s.net["DOSE_ACTIVE"]:
        s.run(10 * US)
    ready = s.fork()
    ready.run(60 * MS)
    at = ready.rises("RATE_LIMIT_READY")[0]
    for o in phases(-90, 40, 0.5) + [5000]:
        q = one_request(s.fork(), at + o * US, run=100 * MS if o % 20 == 0 else 1 * MS)
        assert q.queued == 0 and len(q.rises("DOSE_ACTIVE")) == 1 and not q.overlaps, o
        assert q.rises("DOSE_ACTIVE")[0] - (at + o * US) < 0.1 * MS          # EDGE_PATH_ALLOWANCE


@pytest.mark.parametrize("delays", ["typ", "max"])
@pytest.mark.parametrize("corner", ["nominal", "<<<", ">>>", "><>"])
def test_the_overflow_latch_says_refused_exactly_when_it_was(graph, corner, delays):
    """A 16th waiting request at every phase of the dose start that makes room: refused and flagged, or
    counted and not. The control is the old circuit, which flagged requests it then counted."""
    base, start = waiting(graph, 14, delays=delays, widths=CORNERS[corner])
    base.request(1, width=0.2 * MS, gap=0.2 * MS)
    assert base.queued == 15
    seen = set()
    for o in phases(-110, 30, 0.5):
        s = one_request(base, start + o * US)
        assert not s.overlaps and len(s.rises("PRESET_LOAD_N")) == 1
        seen.add((s.queued, s.net["QUEUE_OVERFLOW"]))
    assert seen == {(14, True), (15, False)}

    base, start = waiting(before_the_hold_off(graph), 14, delays=delays)
    base.request(1, width=0.2 * MS, gap=0.2 * MS)
    assert (15, True) in {(s.queued, s.net["QUEUE_OVERFLOW"])
                          for s in (one_request(base, start + o * US) for o in phases(-14, 1, 0.5))}


# ---------------------------------------------------------- requests close together

def shortest_rise_to_rise():
    """The closest two REWARD_IN rises the lit-width filter can give, s: C214 must fall from VT+ to VT-
    and climb back, and TI's HC14 keeps them 0.4 V apart at least (SCLS085, 4.5 V). Every VT+ tried."""
    import math
    best = 1.0
    for v5 in (F.V5_MIN, F.V5_MAX):
        for k in range(37):
            up = 1.7 + 0.05 * k
            down = up - 0.4
            fall = F.R_FLT * (1 - F.R_FLT_TOL) * F.C_FLT * (1 - F.C_FLT_TOL)
            rise = (F.R19 * (1 - F.R19_TOL) + F.R_FLT * (1 - F.R_FLT_TOL)) * F.C_FLT * (1 - F.C_FLT_TOL)
            best = min(best, fall * math.log(up / down)
                       + rise * math.log((v5 - down) / (v5 - up)))
    return best


def pair(base, at, gap):
    s = base.fork()
    s.run(at - s.t)
    for k in range(2):
        s.at(k * gap, REWARD_IN=True)
        s.at(k * gap + 12 * US, REWARD_IN=False)
    s.run(1 * MS)
    return s


def test_two_edges_are_two_counts_once_they_are_further_apart_than_the_wait(graph):
    """Contract commands are 1 ms or more, so this is stray light only. The filter's closest edges,
    32.2 us, are further apart than a WAIT of 26 us but not than the longest, 34.7 us."""
    closest = shortest_rise_to_rise() * 1e9
    assert MONO_WIDTH[W] * 1.2 < closest < SPAN[W][1] * US, closest
    for corner in CORNERS.values():
        first = max(closest, corner.get(W, 0) + 1 * US)
        base, start = waiting(graph, 3, widths=corner)
        for gap in [first + k * 2.5 * US for k in range(20)]:
            for o in (-200, -70, -45, -20, 0, 15):
                s = pair(base, start + o * US, gap)
                assert s.queued == 4 and not s.overlaps and len(s.rises("DOSE_ACTIVE")) == 1, (gap, o)


def test_the_limit_two_edges_inside_one_wait_are_not_counted(graph):
    """STATED LIMIT. Each edge restarts WAIT; BUSY is not restarted and ends first. So on a board with
    a WAIT of 34 us, two edges 33 us apart give no dose, and never an extra one."""
    s = armed(graph, steps=20, widths={W: 34 * US})
    q = pair(s, s.t + 1 * US, 33 * US)
    assert (q.queued, len(q.rises("DOSE_ACTIVE"))) == (0, 0) and not q.overlaps


@pytest.mark.parametrize("spacing, held", [(33, True), (40, True), (54, True), (70, False), (100, False)])
def test_the_limit_chatter_holds_dose_starts_off(graph, spacing, held):
    """STATED LIMIT (review 3, F-3). Edges closer than BUSY keep it running, and no dose starts while
    they last: 0.3 s of chatter behind three requests gives one dose, not four. Doses resume 0.1 s after it stops, and
    the queue fills and flags as it always did."""
    s = armed(graph, steps=20)
    s.request(3, width=1 * MS, gap=1 * MS)
    for _ in range(int(300 / spacing * 1e3)):
        s.request(1, width=spacing * US / 2, gap=spacing * US / 2)
    assert (len(s.rises("DOSE_ACTIVE")) == 1) is held
    assert s.net["QUEUE_OVERFLOW"]
    t = s.t
    s.run(100 * MS)
    assert s.rises("DOSE_ACTIVE", t)


def test_a_session_gives_as_many_doses_as_requests(graph):
    """Sixty doses, each with one more request sent within 40 us of its start, then the queue runs out. The
    old circuit is the control: its doses are not the requests it was sent."""
    def run(g):
        s = armed(g, steps=20)
        s.request(4, width=0.2 * MS, gap=0.1 * MS)
        sent = 4
        for k in range(60):
            while s.net["DOSE_ACTIVE"]:
                s.run(50 * US)
            ahead = s.fork()
            ahead.run(60 * MS)
            if not ahead.rises("DOSE_ACTIVE"):              # the control's queue ran dry early
                break
            s.run(ahead.rises("DOSE_ACTIVE")[0] + (k * 7 % 41 - 30) * US - s.t)
            s.request(1, width=0.2 * MS, gap=0.1 * MS)
            sent += 1
            while not s.net["DOSE_ACTIVE"]:
                s.run(50 * US)
        s.run(12 * 60 * STEP_NS)
        return sent, len(s.doses())
    assert run(graph) == (64, 64)
    sent, given = run(before_the_hold_off(graph))
    assert given != sent


# ------------------------------------------------------------------- stops (9t's results)

@pytest.mark.parametrize("delays", ["typ", "max"])
@pytest.mark.parametrize("how", ["arm_sw", "stall", "prime"])
def test_a_stop_at_any_phase_of_a_request_or_a_start_leaves_nothing(graph, how, delays):
    """The stop swept across WAIT, the count, the start and the load, with a dose waiting and without."""
    for n in (0, 2):
        if n:
            base, start = waiting(graph, n, delays=delays)
        else:
            base = armed(graph, steps=20, delays=delays).fork()
            start = base.t + 100 * US
        for o in phases(-10, 100, 2):
            s = base.fork()
            s.run(start - 30 * US - s.t)
            s.drive(REWARD_IN=True)
            s.at(200 * US, REWARD_IN=False)
            s.run(o * US + 10 * US)
            stop(s, how)
            s.run(2 * MS)
            assert s.queued == 0 and not s.net["DOSE_ACTIVE"], (n, o)
            assert len(s.rises("GATED_STEP")) == 0 and not s.net["QUEUE_OVERFLOW"], (n, o)
            t = s.t
            if how == "arm_sw":
                s.drive(ARM_SW=True)
                s.run(100 * MS)
                assert s.doses(t) == [] and s.steps_since(t) == 0, (n, o)


@pytest.mark.parametrize("low", [1.48 * MS, 5 * MS])
def test_the_shortest_real_closure_cannot_wrap_the_count(graph, low):
    """ARM back after one step period, the shortest a park or a stall allows, at every phase."""
    base, start = waiting(graph, 1)
    for o in phases(-70, 20, 2):
        s = base.fork()
        s.run(start - 80 * US - s.t)
        s.at(10 * US, REWARD_IN=True)
        s.at(300 * US, REWARD_IN=False)
        s.at((80 + o) * US, ARM_SW=False)
        s.at((80 + o) * US + low, ARM_SW=True)
        s.run(3 * MS + low)
        assert s.queued == 0 and s.steps_since(start + o * US + low) == 0, o


# ---------------------------------------------------------------------- the RC, in SPICE

def test_the_three_pulses_keep_their_order_in_spice():
    spec = importlib.util.spec_from_file_location("request_hold_off", HW / "spice" / "request_hold_off.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not shutil.which("ngspice"):
        pytest.skip("ngspice is not installed")
    got = {k: m.widths(k) for k in m.PULSES}
    for name, net in (("LOAD", L), ("WAIT", W), ("BUSY", B)):
        lo, hi = got[name]
        assert SPAN[net][0] < lo * 1e6 < hi * 1e6 < SPAN[net][1], (name, lo, hi)
    assert got["LOAD"][1] + 3e-6 < got["WAIT"][0] and got["WAIT"][1] + 5e-6 < got["BUSY"][0]


def test_a_requests_whole_path_is_inside_the_published_allowance():
    """fiber_links.EDGE_PATH_ALLOWANCE, which the peers' figures are built on."""
    tau, vcc, up, _ = START_RC["slow"]
    import math
    slowest = SPAN[B][1] * US + tau * math.log(vcc / (vcc - up)) + 1 * US          # 1 us for every gate
    assert slowest < F.REQUEST_HOLD_OFF * 1e9 + 0.5 * US and F.REQUEST_HOLD_OFF < F.EDGE_PATH_ALLOWANCE
    assert STEP_NS > 10 * slowest
