"""Step 9u (ruling R-L113): the supervisor counts requests and doses and stops the box at the first dose
nobody asked for. On the placed netlist with the real tick (tests/limit_bench.py), so a wrong count here
is a wrong count on the board. `no_rule` is the control: the same runs with the limit taken out.
"""
import ctypes
import random
from dataclasses import astuple, replace

import pytest

from tests.ccore import ClosureC, CTick, LimitC, LimitInC, load_core, to_c_build

from tests.limit_bench import BUILD, LONGEST_LATE_MS, SCALES, VREFINT_CAL, LimitBench, raw
from tests.queue_sim import MS, STEP_NS, US
from tests.test_queue_overlap import CORNERS, B, Stuck, W, shortest_rise_to_rise
from tests.test_witness_logic import build_graph
from wl_xreward import supervisor as S

# (net, level): BL-46's rows that give doses, or one dose, without end; the second group are review 4's.
ENDLESS = [("REWARD_EDGE_P", 1), ("QUEUE_NOT_EMPTY", 1), ("DOSE_START_POS", 1), ("DOSE_START_RC", 1),
           ("DOSE_ACTIVE", 1),
           ("DOSE_END_N", 1), ("DOSE_DONE_CLK", 1), ("DOWN_BORROW_2", 1), ("PRESET_LOAD_N", 1),
           ("QUEUE_QA", 1), ("QUEUE_QD", 1), ("QUEUE_OR_AB", 1), ("QUEUE_OR_CD", 1),
           ("DOSE_START_X", 1), ("SET_BAR", 0), ("DOSE_ACTIVE_BAR", 0)]
NAMES = [f"{n}={v}" for n, v in ENDLESS]
NO_DOSE = [("REQ_WAIT_N", 0), ("REQ_WAIT_N", 1), ("REWARD_EDGE_P", 0), ("REWARD_COUNT_P", 0),
           ("REWARD_COUNT_P", 1), ("REQ_BUSY_N", 0), ("ARM_NO_REQ", 0), ("DOSE_START_POS", 0),
           ("DOSE_START_RC", 0), ("PRESET_LOAD_N", 0)]
STEP_LAG = 3                  # steps from the first of a dose to ARM_SW LOW, the ticks on time
# 45 ms of a slow MCU is 31 steps, all in one tick, and one more in the next. A stall over the dose's start
# as well leaves them uncharged too, since no late tick latches.
STEP_LAG_LATE = 32 + 32
RUN_SLACK = S.DOSE_STEPS_SLACK


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture
def no_rule(monkeypatch):
    real = S.dose_limit_step
    monkeypatch.setattr(S, "dose_limit_step", lambda *a: replace(real(*a), latched=False))


def armed(graph, sim=Stuck, **kw):
    b = LimitBench(graph, sim=sim, **kw)
    b.run(200)
    assert b.armed_at and not b.tripped
    return b


def stick(b, net, value=1):
    """`net` stuck from now on, with no time passing (Stuck.stick runs 200 ms)."""
    b.q.hold(net, bool(value))


def steps_past(b, doses):
    """Steps given beyond `doses` whole doses of the preset (201 edges at most each)."""
    return len(b.q.rises("GATED_STEP")) - doses * (b.preset + 1)


def always_late(b):
    """A stall of the longest length at every fourth pass, never two in a row."""
    return LONGEST_LATE_MS - 1 if len(b.vector) % 4 == 0 else 0


# ------------------------------------------------------------------------- the faults it is for

def faulty(graph, net, value, late=None, scale=1.0, ms=2500):
    """Two doses asked for; the net sticks 100 steps into the second; then a third is asked for."""
    b = armed(graph, scale=scale)
    b.request_at(0)
    b.request_at(5 * MS)
    b.run(500, late)
    stick(b, net, value)
    b.request_at(0)
    b.run(ms, late)
    return b


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("late", [None, always_late], ids=["on time", "late"])
@pytest.mark.parametrize("net, value", ENDLESS, ids=NAMES)
def test_each_stuck_net_is_stopped_in_the_first_extra_dose(graph, net, value, late, scale):
    """Whether the fault makes dose after dose or one that never ends, and whatever credit is left."""
    b = faulty(graph, net, value, late, scale)
    assert b.tripped and not b.q.net["ARM_SW"]
    lag = (STEP_LAG if late is None else STEP_LAG_LATE) + RUN_SLACK
    assert steps_past(b, 3) <= lag, steps_past(b, 3)
    given = len(b.q.rises("GATED_STEP"))
    b.run(1000, late)
    assert len(b.q.rises("GATED_STEP")) == given and "limit" in b.why()[-1]


@pytest.mark.parametrize("net, value", ENDLESS, ids=NAMES)
def test_negative_control_without_the_rule_they_run_on(graph, net, value, no_rule):
    b = faulty(graph, net, value, ms=4500)
    assert b.q.net["ARM_SW"] and steps_past(b, 3) > 3 * b.preset


@pytest.mark.parametrize("late", [None, always_late], ids=["on time", "late"])
@pytest.mark.parametrize("preset", [200, 400, 600, 800])
@pytest.mark.parametrize("net", ["DOSE_END_N", "DOWN_BORROW_2"])
def test_a_dose_without_end_is_stopped_with_requests_still_waiting(graph, net, preset, late):
    """Rule 2: ten more are owed, and it stops at the end of the one under way."""
    b = armed(graph, preset=preset)
    for k in range(11):
        b.request_at(k * 3 * MS, 1 * MS)
    b.run(60, late)
    stick(b, net)
    b.run(preset * 2, late)
    assert b.tripped
    assert 0 <= steps_past(b, 1) <= RUN_SLACK + (STEP_LAG if late is None else STEP_LAG_LATE)


@pytest.mark.parametrize("net", ["QUEUE_NOT_EMPTY", "DOSE_START_POS", "DOSE_ACTIVE"])
def test_with_no_request_at_all_the_first_dose_is_the_extra_one(graph, net):
    b = armed(graph)
    stick(b, net)
    b.run(300)
    assert b.tripped and 1 <= len(b.q.rises("GATED_STEP")) <= 3


@pytest.mark.parametrize("net", ["REWARD_EDGE_P", "QUEUE_NOT_EMPTY", "DOSE_ACTIVE"])
@pytest.mark.parametrize("wait_ms, whole", [(0, 1), (300, 1)])
def test_after_an_overflow_one_whole_extra_dose_at_most(graph, net, wait_ms, whole):
    """The queue holds 15. A refused request leaves one credit, and only one: 60 requests in 12 ms, then
    the fault. Without the cap this gave about 16 (step-9u-input.md)."""
    b = armed(graph)
    for k in range(60):
        b.request_at(k * 200 * US, width=100 * US)
    b.run(20 + wait_ms)
    held = b.q.queued + len(b.q.rises("DOSE_ACTIVE"))
    assert held == 16 and b.q.net["QUEUE_OVERFLOW"]
    b.run(14 * 347 - wait_ms)                  # the last of the sixteen is waiting or under way
    stick(b, net)
    b.run(2500)
    assert b.tripped and steps_past(b, 16 + whole) <= STEP_LAG + RUN_SLACK


def test_a_credit_nobody_used_expires(graph):
    """Two edges inside one WAIT are two requests to the tap and none to the queue. 100 ms of nothing
    later the box owes nothing, so the count does not carry them."""
    b = armed(graph, widths={W: 34 * US})
    for k in range(2):
        b.request_at(k * 33 * US, width=12 * US)
    b.run(5)
    assert b.s.limit.credit == 2 and b.q.queued == 0 and not b.q.rises("DOSE_ACTIVE")
    b.run(110)
    assert b.s.limit.credit == 0
    stick(b, "QUEUE_NOT_EMPTY")
    b.run(300)
    assert b.tripped and len(b.q.rises("GATED_STEP")) <= 3


def test_the_worst_case_sixteen_after_uncounted_edges(graph):
    """STATED LIMIT. The same pairs, sixteen edges of them, and the fault before they expire."""
    b = armed(graph, widths={W: 34 * US})
    for k in range(16):
        b.request_at(k * 33 * US, width=12 * US)
    b.run(5)
    assert b.s.limit.credit == 16 and b.q.queued == 0
    stick(b, "QUEUE_NOT_EMPTY")
    b.run(17 * 400)
    assert b.tripped and len(b.q.rises("DOSE_ACTIVE")) == 17


# ------------------------------------------------------------------------------------- the latch

def test_only_a_power_cycle_releases_it(graph):
    """PRIME, PURGE, a stall, a DIP change, ten more seconds and an MCU reset each leave it stopped, and the
    motor without current: PRIME and PURGE pump nothing either."""
    b = armed(graph)
    stick(b, "DOSE_START_POS")
    b.run(300)
    assert b.tripped
    given, pumped = len(b.q.rises("GATED_STEP")), b.pumped()
    for button in ("PRIME_RAW", "PURGE_RAW", "STALL_N"):
        b.q.drive(**{button: False})
        b.run(300)
        b.q.drive(**{button: True})
        b.run(300)
        assert b.tripped
    b.preset = 400
    b.run(10_000)
    assert b.tripped and not b.q.net["ARM_SW"] and b.why()[-1] == "limit"
    for _ in range(3):
        b.reset()
        assert b.cut and b.tripped
        b.run(3000)
    assert b.cuts[1:] == [] and b.cut and b.pumped() == pumped
    assert len(b.q.rises("GATED_STEP")) == given and len(b.q.rises("STEP")) > given + 300
    b.q.stuck = {}
    b.q.hold("DOSE_START_POS", False)
    b.q.stuck = {}
    b.power_cycle()
    b.run(9000)
    assert not b.cut and b.q.net["ARM_SW"]


@pytest.mark.parametrize("net, steps", [("QUEUE_NOT_EMPTY", 3), ("DOSE_START_POS", 3), ("DOSE_ACTIVE", 3),
                                        ("REWARD_EDGE_P", 0)])
def test_each_power_cycle_into_the_same_fault_gives_the_first_steps_of_one_dose(graph, net, steps):
    """A power cycle clears the latch (a reset does not); the box announces again (over 8 s) and arms, and the limit stops it again.
    REWARD_EDGE_P stuck gives nothing until somebody asks, and then the dose they asked for."""
    b = armed(graph)
    b.request_at(0)
    b.run(200)
    stick(b, net)
    b.request_at(0)
    b.run(1500)
    assert b.tripped
    for _ in range(3):
        given = len(b.q.rises("GATED_STEP"))
        was = b.tripped
        b.reset()
        assert b.tripped is b.cut is was
        b.run(20)
        assert len(b.q.rises("GATED_STEP")) == given
        b.power_cycle()
        assert not b.tripped
        b.run(9000)
        assert b.tripped is (steps > 0)
        assert (steps > 0) <= len(b.q.rises("GATED_STEP")) - given <= steps


# ----------------------------------------------------------------------- a healthy box (but for spec 3.1's R1)

def contract_requests(rng, b, ms):
    """Requests as the contract allows them, HIGH and LOW each 1 ms or more, in bursts and gaps: up to a
    full queue and past it."""
    t, n = 0.0, 0
    while t < ms:
        for _ in range(rng.choice((1, 1, 1, 2, 5, 16, 20))):
            width = rng.uniform(1, 6) * MS
            b.request_at(t * MS, width)
            t += width / MS + rng.uniform(1, 4)
            n += 1
        t += rng.choice((0, 20, 45, 55, 350, 1500)) * rng.random()
    return n


def stray_edges(rng, b, ms):
    """Edges down to the filter's closest, so some fall inside one WAIT and are not queued."""
    closest = shortest_rise_to_rise() * 1e9
    t = 0.0
    while t < ms * MS:
        for _ in range(rng.randint(1, 30)):
            b.request_at(t, closest * 0.35)
            t += closest * rng.uniform(1, 4)
        t += rng.uniform(0, 400) * MS


def rare_stalls(rng):
    """Persists are 100 revolutions apart; this has one every 0.3 s or so, of any length to the longest."""
    last = [0]

    def late(b):
        if len(b.vector) - last[0] > 60 and rng.random() < 1 / 250:
            last[0] = len(b.vector)
            return rng.randint(1, LONGEST_LATE_MS - 1)
        return 0
    return late


def healthy_box(graph, seed, ms=4000):
    rng = random.Random(seed)
    corner = rng.choice(list(CORNERS.values()))
    b = LimitBench(graph, preset=200 * (1 + seed % 4), scale=SCALES[seed // 4 % 3], phase=rng.random() * 1.5,
                   delays=rng.choice(("typ", "max")), widths=corner,
                   count0=rng.choice(((0, 0), (65_400, 65_530), (65_535, 65_535))))
    # Round the arm edge: ARM_SW rises 0.75 ms into the first tick.
    for _ in range(rng.randint(0, 3)):
        b.request_at(rng.uniform(0, 1.0) * MS, rng.uniform(12, 300) * US)
    b.run(3)
    (contract_requests if seed % 5 else stray_edges)(rng, b, ms - 500)
    b.run(ms, rare_stalls(rng))
    return b


@pytest.mark.parametrize("block", range(10))
def test_no_healthy_box_is_ever_stopped(graph, block):
    """400 boxes of 4 s: every preset, the clock's corners, stalls to the longest, 0 to 16 waiting,
    refused requests, stray edges the queue does not count, requests round the arm, counters that wrap."""
    doses = 0
    for seed in range(block * 40, block * 40 + 40):
        b = healthy_box(graph, seed)
        assert not b.tripped and b.stopped_at is None and not b.cuts, seed
        doses += len(b.q.rises("DOSE_ACTIVE"))
    assert doses > 40


def test_requests_at_the_arm_edge(graph):
    """Every 2 us from 0.2 ms before ARM_SW rises to 20 us after: a dose or none, never a stop."""
    given = 0
    for scale in SCALES:
        for k in range(110):
            b = LimitBench(graph, scale=scale)
            b.request_at(b.next_tick - b.q.t + (750 * scale - 200 + 2 * k) * US)
            b.run(420)
            assert not b.tripped and b.stopped_at is None, (scale, k)
            given += len(b.q.rises("DOSE_ACTIVE"))
    assert 0 < given < 330


@pytest.mark.parametrize("spacing", [33, 40, 54, 70])
@pytest.mark.parametrize("late", [None, always_late], ids=["on time", "late"])
def test_chatter_that_holds_starts_off_is_not_a_missing_dose(graph, spacing, late):
    """0.4 s of edges closer than BUSY behind one request: no dose starts while they last (spec section 3.1),
    and the request is owed all that time."""
    b = armed(graph)
    b.request_at(0)
    for k in range(int(400e3 / spacing)):
        b.request_at(3 * MS + k * spacing * US, spacing * US / 2)
    b.run(1500, late)
    assert not b.tripped and b.stopped_at is None and len(b.q.rises("DOSE_ACTIVE")) >= 3


@pytest.mark.parametrize("before, after", [(200, 800), (800, 200), (400, 401)])
def test_a_preset_change_disarms_and_is_not_a_fault(graph, before, after):
    """The DIP moved at 60 moments over a dose, its end and the next one's start, some inside a 44 ms stall
    (so the next dose loads the new count before a tick reads it)."""
    for k in range(60):
        b = armed(graph, preset=before)
        for j in range(3):
            b.request_at(j * 3 * MS, 1 * MS)
        b.run(before * 1.4815 - 30 + k * 2)
        b.tick(LONGEST_LATE_MS - 1 if k % 2 else 0)
        for i in range(16):
            b.q.net[f"DIP_BIT{i}"] = bool(after >> i & 1)
        b.preset = after
        b.run(9000 if k % 20 == 0 else 200)
        assert not b.tripped and b.stopped_at is not None and not b.cuts, k


@pytest.mark.parametrize("button", ["PRIME_RAW", "PURGE_RAW"])
def test_button_and_park_steps_are_not_doses(graph, button):
    """Pressed at 24 phases of the tick while armed and idle, and in the middle of a dose."""
    for k in range(24):
        for dosing in (False, True):
            b = armed(graph, phase=k / 24)
            if dosing:
                b.request_at(0)
                b.run(50)
            b.q.at(k / 24 * MS, **{button: False})
            b.run(400)
            b.q.drive(PARK=True)
            b.q.drive(**{button: True})
            b.run(150)
            b.q.drive(PARK=False)
            b.run(20)
            assert not b.tripped and not b.q.net["ARM_SW"] and not b.cuts
            assert len(b.q.rises("STEP")) > 200


@pytest.mark.parametrize("button", ["PRIME_RAW", "PURGE_RAW"])
@pytest.mark.parametrize("scale", SCALES)
def test_a_press_that_no_tick_sees_is_not_a_dose(graph, button, scale):
    """A press and its release both inside one 45 ms stall: up to 30 steps, and the gate open at both reads.
    At rest, and at 12 places in a dose, its last steps among them."""
    unseen = 0
    for hold in (5, 20, 32, 38, 42):
        for at in (None, 5, 150, *range(262, 298, 4)):
            b = armed(graph, scale=scale)
            if at is not None:
                b.request_at(0)
                b.run(at)
            start = b.next_tick - b.q.t + 0.8 * MS * scale
            b.q.at(start, **{button: False})
            b.q.at(start + hold * MS * scale, **{button: True})
            b.tick(LONGEST_LATE_MS - 1)
            b.run(300)
            assert not b.tripped and not b.cuts, (hold, at)
            unseen += b.stopped_at is None
    assert unseen > 40


def test_a_reset_while_armed_and_dosing_is_not_a_fault(graph):
    for at in (3, 40, 100, 297, 310, 345):
        b = armed(graph)
        for k in range(4):
            b.request_at(k * 3 * MS, 1 * MS)
        b.run(at)
        b.reset()
        b.run(9000)
        assert b.q.net["ARM_SW"] and not b.tripped
        given = len(b.q.rises("DOSE_ACTIVE"))
        b.request_at(0)
        b.run(400)
        assert len(b.q.rises("DOSE_ACTIVE")) == given + 1 and not b.tripped and not b.cuts


def test_a_long_session_wraps_both_counters(graph):
    """340 doses of 200 (68 000 steps), and a request count that starts 100 under its wrap."""
    b = LimitBench(graph, count0=(0, 65_436))
    b.run(5)
    for _ in range(34):
        for k in range(10):
            b.request_at(k * 2 * MS, 1 * MS)
        b.run(10 * 347 + 60, rare_stalls(random.Random(9)))
    assert len(b.q.rises("DOSE_ACTIVE")) == 340 and not b.tripped and not b.cuts
    assert b.steps > 65_536 and b.requests > 65_536


# ----------------------------------------------------------------------------- a dead tap

@pytest.mark.parametrize("scale", SCALES)
def test_a_dead_request_tap_stops_the_first_dose(graph, scale):
    """No request is counted, so the first dose is one too many: it fails to a stop."""
    b = armed(graph, scale=scale, dead_requests=True)
    b.request_at(0)
    b.run(400)
    assert b.tripped and 1 <= len(b.q.rises("GATED_STEP")) <= 3


@pytest.mark.parametrize("scale", SCALES)
def test_a_dead_step_tap_stops_the_first_dose_asked_for(graph, scale):
    """Rule 3. The dose runs unseen until 100 ms after its request: about 70 steps."""
    b = armed(graph, scale=scale, dead_steps=True)
    b.request_at(0.3 * MS)
    b.run(300)
    assert b.tripped and 60 <= len(b.q.rises("GATED_STEP")) <= 72


def test_a_dead_step_tap_with_no_request_is_no_limit(graph):
    """STATED LIMIT: two faults, and nobody asking."""
    b = armed(graph, dead_steps=True)
    stick(b, "DOSE_START_POS")
    b.run(1500)
    assert not b.tripped and b.q.net["ARM_SW"]


@pytest.mark.parametrize("net, value", NO_DOSE, ids=[f"{n}={v}" for n, v in NO_DOSE])
def test_a_request_that_gives_no_dose_is_a_fault(graph, net, value):
    """Rule 3 on BL-46's rows where the box reads armed and gives nothing."""
    b = armed(graph)
    stick(b, net, value)
    b.request_at(0.3 * MS)
    b.run(95)
    assert not b.tripped
    b.run(60)
    assert b.tripped and "limit" in b.why()[-1] and not b.q.rises("GATED_STEP")


def test_a_queue_that_is_not_cleared_is_caught_at_the_re_arm(graph):
    """R4-6: QUEUE_CLR stuck LOW keeps requests made while stopped. They carry no credit."""
    b = armed(graph)
    stick(b, "QUEUE_CLR", 0)
    b.reset()
    b.run(100)
    for k in range(2):
        b.request_at(k * 5 * MS, 1 * MS)
    b.run(9000)
    assert b.tripped and 1 <= len(b.q.rises("GATED_STEP")) <= STEP_LAG


# -------------------------------------------------------------- steps that ARM_SW cannot stop

# The nets of PRIME's bypass round ARM. Stuck, each steps the motor with the gate open (R4-5).
BYPASS = ["PRIME_OR_PURGE_OR_PARK", "PRIME_OR_PURGE", "PARK"]


def bypass_box(graph, net, when, scale=1.0, late=None):
    b = armed(graph, scale=scale)
    if when == "disarmed":
        b.power_cycle()
        b.run(500)
    if when == "dosing":
        b.request_at(0)
        b.run(100)
    stick(b, net)
    b.since = b.q.t
    b.run(400, late)
    return b


@pytest.mark.parametrize("scale", SCALES)
@pytest.mark.parametrize("late", [None, always_late], ids=["on time", "late"])
@pytest.mark.parametrize("when", ["armed", "disarmed", "dosing"])
@pytest.mark.parametrize("net", BYPASS)
def test_steps_past_the_gate_are_stopped_by_the_cut(graph, net, when, late, scale):
    """ARM_SW does not stop these. The motor's cut does; the steps go on, and turn nothing."""
    b = bypass_box(graph, net, when, scale, late)
    # Eight ticks on time with a step, and what falls in the stalls between them: 31 steps each, and at
    # most three at this pace. A real box has one stall in 100 revolutions, so 45 steps.
    most = (14 if late is None else 14 + 3 * 31) + (200 if when == "dosing" else 0)
    assert b.q.net["ARM_GATE_X"] and b.tripped and b.cut and not b.q.net["ARM_SW"]
    assert 0 < b.pumped(b.since) <= most, b.pumped(b.since)
    pumped, steps = b.pumped(), len(b.q.rises("STEP"))
    b.run(3000, late)
    b.reset()
    b.run(3000, late)
    assert b.pumped() == pumped and len(b.q.rises("STEP")) > steps + 3000 and "limit" in b.why()[-1]


@pytest.mark.parametrize("net", ["ARM", "ARM_SW"])
@pytest.mark.parametrize("cause", ["a DIP change", "the limit"])
def test_arm_stuck_high_after_the_mcu_is_stopped_by_the_cut(graph, net, cause):
    """The MCU withholds ARM and the queue doses on. Rule 4 sees it; a limit already latched has cut."""
    b = armed(graph)
    for k in range(6):
        b.request_at(k * 3 * MS, 1 * MS)
    b.run(100)
    b.q.hold(net, True)
    if cause == "the limit":
        b.dead_requests = True                 # the tap dies, and the next dose is one too many
        b.s = replace(b.s, limit=replace(b.s.limit, credit=0))
    else:
        b.preset = 800                         # read as another preset: disarmed, and announced again
    since = b.q.t
    b.run(1500)
    assert b.tripped and b.cut and len(b.q.rises("DOSE_ACTIVE")) > 3
    most = 14 if cause == "a DIP change" else 205          # the dose under way was asked for
    assert b.pumped(since) <= most, b.pumped(since)


@pytest.mark.parametrize("net", BYPASS)
def test_negative_control_without_the_rule_the_bypass_pumps_on(graph, net, no_rule):
    b = bypass_box(graph, net, "disarmed")
    b.run(1000)
    assert b.pumped(b.since) > 600 and not b.cut


def test_a_reset_before_the_latch_finds_the_same_fault_again_at_once(graph):
    """The MCU resets with the bypass stuck and nothing kept (the fault began in the pass that hung): the
    count from the first tick to the cut."""
    b = bypass_box(graph, "PRIME_OR_PURGE_OR_PARK", "disarmed")
    for _ in range(3):
        b.power_cycle()
        since = b.q.t
        b.run(100)
        assert b.tripped and b.cut and 6 <= b.pumped(since) <= 14, b.pumped(since)


# ------------------------------------------------------------------------------- why=stall

def test_a_stall_reads_stall_and_prime_reads_gate(graph):
    """Draft section 12 item 8's table: a jam mid-dose, then PRIME, its park, and the announcement."""
    b = armed(graph)
    b.request_at(0)
    b.run(100)
    b.q.drive(STALL_N=False)
    b.run(1500)
    assert b.why()[-1] == "stall"
    b.q.drive(PRIME_RAW=False, STALL_N=True)
    b.run(1500)
    assert b.why()[-1] == "gate"
    b.q.drive(PARK=True)
    b.q.drive(PRIME_RAW=True)
    b.run(1200)
    assert b.why()[-1] == "gate"
    b.q.drive(PARK=False)
    b.run(1200)
    assert b.why()[-1] == "announcing" and not b.tripped


def test_the_step_that_lands_between_the_two_reads_is_not_motion(graph):
    """The STEP count is read just before the gate, so a jam's last step can reach the count one tick after
    the gate reads closed. 60 phases of the jam against the tick, one of them across the reads."""
    for k in range(60):
        b = armed(graph, phase=0.37)
        b.request_at(0)
        b.run(100)
        edge = b.q.rises("GATED_STEP")[-1] + 3 * STEP_NS
        b._to(edge - 1)
        b.q.at(k * 25, STALL_N=False)
        b.run(1200)
        assert b.why()[-1] == "stall", k


# ----------------------------------------------------------------------------------- the C core

def as_python(c) -> S.DoseLimit:
    return S.DoseLimit(c.req_last, c.credit, c.left, c.between, c.last_req_ms if c.has_last_req else None,
                       c.single, c.req_quiet, c.due_ms if c.has_due else None, c.stray, c.was_open, c.latched)


@pytest.mark.parametrize("seed", range(8))
def test_the_c_limit_is_the_pythons_on_random_inputs(seed):
    """Both step functions on their own, 40 000 ticks a seed, every state field after each. The inputs are
    not a box's: any count, any gap to 65 535 ms, both clocks wrapping."""
    core, rng = load_core(), random.Random(seed)
    c, g = LimitC(), ClosureC()
    seen, stops = set(), 0
    now, req, last_step, dose = 2**32 - 5000, 65_500, None, 200
    p, q = S.DoseLimit.at_power_up(), S.GateClosure.at_power_up()
    core.wlj_limit_at_power_up(ctypes.byref(c), False)
    core.wlj_closure_at_power_up(ctypes.byref(g))
    arm = gate = True
    burst = 0
    for _ in range(40_000):
        gap = 1 if rng.random() < 0.98 else rng.choice((2, 13, 14, 20, 44, 99, 100, 65_535))
        now = (now + gap) & S.MS_CLOCK_MASK
        if rng.random() < 0.01:
            burst = rng.choice((0, 5, 200, 205, 206, 400))
        steps = min(burst, rng.choice((0, 0, 1, gap))) if burst else 0
        burst -= steps
        req = (req + rng.choice((0,) * 40 + (1, 1, 1, 2, 17))) & 0xFFFF
        if rng.random() < 0.003:
            arm, dose = rng.random() < 0.8, rng.choice((0, 200, 800))
        if rng.random() < 0.003:
            gate = rng.random() < 0.8
        last_step = now if steps else last_step
        a = (req, steps, last_step, arm, gate, dose, gap)
        p = S.dose_limit_step(p, *a, now)
        core.wlj_limit_step(ctypes.byref(c), ctypes.byref(LimitInC(
            req, steps, last_step is not None, last_step or 0, arm, gate, dose, gap)), now)
        assert as_python(c) == p, a
        q = S.gate_closure_step(q, gate, steps, now)
        core.wlj_closure_step(ctypes.byref(g), gate, steps, now)
        assert (g.closed, g.since_ms, g.second_next, g.moved, g.open_ticks) == astuple(q)
        assert core.wlj_gate_silent_at(ctypes.byref(g), now) == S.gate_silent_at(q, now)
        seen.add((p.credit, p.between, p.due_ms is None, p.stray))
        if p.latched:                                       # go on: a reset
            stops += 1
            p = S.DoseLimit.at_power_up()
            core.wlj_limit_at_power_up(ctypes.byref(c), False)
    assert stops > 20 and len(seen) > 30


def test_the_c_core_drives_the_bench_as_the_python_does(graph):
    """Whole ticks: a good session and each fault, replayed through wlj_tick from power-up."""
    core = load_core()
    runs = [healthy_box(graph, seed, 2000) for seed in range(12)]
    runs += [bypass_box(graph, "PRIME_OR_PURGE_OR_PARK", when) for when in ("armed", "dosing")]
    runs += [faulty(graph, net, value) for net, value in ENDLESS + NO_DOSE]
    for b in runs[-len(NO_DOSE):]:
        b.request_at(0)                        # one on its own, which rule 3 is about
        b.run(300)
    stopped = 0
    for b in runs:
        c, build = CTick(core), to_c_build(BUILD)
        c.init(0, 0, VREFINT_CAL)
        r = raw(b.first_preset, steps=b.count0[0], requests=b.count0[1])
        for now in range(b.vector[0][0]):
            c.tick(r, now, build)
        for now, r, out in b.vector:
            got = c.tick(r, now, build)
            assert all(got[f] == getattr(out, f) for f in got), (now, got, out)
        stopped += b.tripped
    assert stopped == len(ENDLESS + NO_DOSE) + 2
