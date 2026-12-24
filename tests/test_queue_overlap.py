"""Step 9t fix round 2 (ruling R-L111): a request that overlaps a dose start is counted once, and so is
the dose.

The queue counter (U11, a 74HC193) counts a request on UP and a dose on DOWN, and each count needs the
other clock HIGH (TI SCLS122, note B). The board before this step pulsed both for ~10 us at unrelated
times, so 20 us of phases round every dose start lost a request or invented a dose. The cure is
gen_juicer_sequencer.py _place_request_hold_off(): WAIT, then the count, with dose starts held off.

Every sweep is the placed netlist in tests/queue_sim.py. `before_the_hold_off` is the control.
"""
import importlib.util
import re
import shutil
from pathlib import Path

import pytest

from hardware.gen import fiber_links as F
from tests.queue_sim import (MONO_WIDTH, MS, START_RC, STEP_NS, US, QueueSim, before_the_hold_off,
                             moved)
from tests.test_stop_discard import armed, stop
from tests.test_witness_logic import _driver, build_graph

HW = Path(__file__).resolve().parent.parent / "hardware"
W, B, L = "REQ_WAIT_RC", "REWARD_EDGE_N_RC", "PRESET_LOAD_N_RC"
# hardware/spice/request_hold_off.py's extremes, rounded outward, us. Each pulse is taken at its own.
SPAN = {L: (7.7, 12.6), W: (16.4, 27.1), B: (34.3, 58.8)}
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
    assert [graph.pin_net[("U20", p)] for p in ("9", "10", "11", "5", "12")] == [
        "GND", "REWARD_IN", "+5V", "REQ_WAIT_P", "REQ_WAIT_N"]
    assert [graph.pin_net[("U16", p)] for p in ("1", "2", "3", "13", "4")] == [
        "GND", "REQ_WAIT_P", "+5V", "REWARD_EDGE_P", "REQ_BUSY_N"]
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
        assert 0.45 * ohm[between(graph, net + "B", "+5V")] == pytest.approx(MONO_WIDTH[net], rel=0.02)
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
    assert len(lost) == 20 and -10.1 <= min(lost) and max(lost) <= 0.1, lost
    assert len(invented) == 20 and -0.1 <= min(invented) and max(invented) <= 10.1, invented


@pytest.mark.parametrize("delays", ["typ", "max"])
@pytest.mark.parametrize("n", range(1, 15))
def test_a_request_at_any_phase_of_a_dose_start_counts_once(graph, n, delays):
    base, start = waiting(graph, n, delays=delays)
    bad = [o for o in phases(-80, 40, 0.5) if not right(one_request(base, start + o * US), n)]
    assert bad == []


@pytest.mark.parametrize("delays, rc", [("typ", "quick"), ("typ", "narrow"), ("max", "narrow"),
                                        ("max", "slow")])
@pytest.mark.parametrize("corner", CORNERS)
def test_it_holds_at_every_corner_of_the_three_pulses(graph, corner, delays, rc):
    base, start = waiting(graph, 7, delays=delays, start_rc=rc, widths=CORNERS[corner])
    bad = [o for o in phases(-90, 30, 0.5) if not right(one_request(base, start + o * US), 7)]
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
    for o in phases(-80, 40, 0.5) + [5000]:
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
    for o in phases(-90, 30, 0.5):
        s = one_request(base, start + o * US)
        assert not s.overlaps and len(s.rises("PRESET_LOAD_N")) == 1
        seen.add((s.queued, s.net["QUEUE_OVERFLOW"]))
    assert seen == {(14, True), (15, False)}

    base, start = waiting(before_the_hold_off(graph), 14, delays=delays)
    base.request(1, width=0.2 * MS, gap=0.2 * MS)
    assert (15, True) in {(s.queued, s.net["QUEUE_OVERFLOW"])
                          for s in (one_request(base, start + o * US) for o in phases(-12, 1, 0.5))}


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


def test_two_edges_are_two_counts_at_any_spacing_the_filter_can_give(graph):
    """Contract commands are 1 ms or more. This is stray light: even its closest edges are longer apart
    than the longest WAIT, so a second edge never eats the first one's count."""
    closest = shortest_rise_to_rise() * 1e9
    assert closest > SPAN[W][1] * US * 1.15, closest
    for corner in CORNERS.values():
        base, start = waiting(graph, 3, widths=corner)
        for gap in [closest + k * 2.5 * US for k in range(20)]:
            for o in (-200, -70, -45, -20, 0, 15):
                s = base.fork()
                s.run(start + o * US - s.t)
                for k in range(2):
                    s.at(k * gap, REWARD_IN=True)
                    s.at(k * gap + 12 * US, REWARD_IN=False)
                s.run(1 * MS)
                assert s.queued == 4 and not s.overlaps and len(s.rises("DOSE_ACTIVE")) == 1, (gap, o)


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
        for o in phases(-10, 80, 2):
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
    assert slowest < F.REQUEST_HOLD_OFF * 1e9 + 1 * US and F.REQUEST_HOLD_OFF < F.EDGE_PATH_ALLOWANCE
    assert STEP_NS > 10 * slowest
