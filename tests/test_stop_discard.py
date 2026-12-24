"""Step 9t: NOTHING IS GIVEN LATE. A stop empties the dose queue, ends the dose in flight and accepts
nothing until the re-arm (the owner's answer of 2026-12-23, "Throw them away when stopped").

    QUEUE_CLR  = NOT(ARM)               U54 unit 6 -> U11 pin 14 (the queue's CLR; it was POR)
    DOSE_END_N = DOSE_DONE_CLK AND ARM  U208 pin 6 (it was ARM_GATE_X)

ARM is HIGH only while the box is running, so one net carries both. Every claim runs on the placed
netlist (tests/queue_sim.py; the witness stage in tests/test_witness_logic.py), and `step_9p` -- the
same netlist with those two pins moved back -- is the control that must fail it.
"""
import pytest

from hardware.gen import fiber_links as F
from tests.queue_sim import MS, STEP_NS, US, QueueSim
from tests.test_stall_hold import evaluate, rewire
from tests.test_witness_logic import (ALIGNED_BEFORE, ALIGNED_ON, COUNTS_PER_STEP, CPR, NSUB,
                                      STEPS_PER_REV, Bench, _driver, build_graph)

DELAYS = ["typ", "max"]


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def step_9p(graph):
    """The box as Step 9p left it: CLR on POR, the dose latch's reset on ARM_GATE_X."""
    return rewire(rewire(graph, "U11", "14", "POR"), "U208", "6", "ARM_GATE_X")


@pytest.fixture(scope="module")
def old(graph):
    return step_9p(graph)


def whole(doses, steps):
    """One dose of `steps`, all of it. A dose that starts while STEP_CLK is HIGH gets a runt first
    step the counter does not see (spec Sec.2.2, before this step and unchanged), so steps + 1."""
    return len(doses) == 1 and doses[0] in (steps, steps + 1)


# ------------------------------------------------------------------------------- structure

def test_one_net_clears_the_queue_and_ends_the_dose(graph):
    assert graph.lib_id["U11"].split(":", 1)[1] == "74HC193"
    assert graph.pin_net[("U11", "14")] == "QUEUE_CLR"
    ref, pin = next((r, p) for (r, p), n in graph.pin_net.items()
                    if n == "QUEUE_CLR" and graph.pin_type[(r, p)] == "output")
    assert (ref, pin, graph.lib_id[ref]) == ("U54", "12", "74xx:74HCT04")
    assert graph.pin_net[("U54", "13")] == "ARM"
    assert _driver(graph, "DOSE_END_N") == ("74LVC2G08", ["ARM", "DOSE_DONE_CLK"])
    assert len(graph.net_pins["QUEUE_CLR"]) == 2


def test_the_mcu_reaches_the_clear_only_through_arm_sw(graph):
    """The clear works with the MCU dead or in reset: nothing of the MCU's is on QUEUE_CLR or ARM but
    ARM_SW, which reads LOW undriven (100k to GND on the MCU's own pin and on ARM_SW)."""
    assert _driver(graph, "ARM") == ("74LS08", ["ARM_GATE_X", "ARM_SW"])
    pulls = {frozenset(graph.pin_net[(r, p)] for p in graph.comp_pins[r])
             for r, lib in graph.lib_id.items() if lib == "Device:R"}
    assert {frozenset(("ARM_SW", "GND")), frozenset(("ARM_SW_MCU", "GND"))} <= pulls


@pytest.mark.parametrize("low", ["ARM_SW", "STALL_N", "RUN_PERMIT", "PARK_N"])
def test_every_way_to_stop_is_a_term_of_arm(graph, low):
    """POR, PRIME and PURGE are RUN_PERMIT's three terms; the park is PARK_N."""
    v = dict(RUN_PERMIT=True, PARK_N=True, STALL_N=True, ARM_SW=True, DOSE_DONE_CLK=True)
    assert evaluate(graph, "DOSE_END_N", v) is True
    assert evaluate(graph, "DOSE_END_N", dict(v, **{low: False})) is False
    assert set(_driver(graph, "RUN_PERMIT")[1]) == {"POR", "PRIME_ACTIVE", "PURGE_ACTIVE"}


# ------------------------------------------------------------ the stops, whole (event model)

def armed(graph, steps=200, **kw):
    s = QueueSim(graph, steps=steps, **kw)
    s.drive(ARM_SW=True)
    s.run(100 * MS)
    return s


def stop(s, how):
    s.drive(**{"arm_sw": {"ARM_SW": False}, "stall": {"STALL_N": False},
               "prime": {"PRIME_RAW": False, "PARK": True},
               "purge": {"PURGE_RAW": False, "PARK": True}, "por": {"POR_RC_RAW": False}}[how])


def restart(s, how):
    if how in ("prime", "purge"):               # the button up, then the park to the index
        s.drive(PRIME_RAW=True, PURGE_RAW=True)
        s.run(150 * MS)
        s.drive(PARK=False)
    else:
        s.drive(**{"arm_sw": {"ARM_SW": True}, "stall": {"STALL_N": True},
                   "por": {"POR_RC_RAW": True}}[how])


STOPS = ["arm_sw", "stall", "prime", "purge", "por"]


def stopped_with_requests(graph, how, delays="typ"):
    """Four requests (one runs, three wait), a stop 60 steps into the dose, five more requests while
    stopped, then the re-arm and 3 s of nothing, then one request."""
    s = armed(graph, delays=delays)
    s.request(4, width=5 * MS, gap=5 * MS)
    s.run(60 * STEP_NS - 40 * MS)
    out = {"waiting": s.queued}
    stop(s, how)
    s.run(1 * MS)
    out["steps_at_stop"] = len(s.rises("GATED_STEP"))
    s.run(200 * MS)
    s.request(5)
    out["while_stopped"] = s.queued
    restart(s, how)
    t = s.t
    s.run(3000 * MS)
    out["late_doses"], out["late_steps"] = s.doses(t), s.steps_since(t)
    t = s.t
    s.request(1)
    s.run(1000 * MS)
    out["next"] = s.doses(t)
    out["overflow"] = s.net["QUEUE_OVERFLOW"]
    return out


@pytest.mark.parametrize("delays", DELAYS)
@pytest.mark.parametrize("how", STOPS)
def test_nothing_is_given_after_a_stop_but_what_is_asked_for_after_it(graph, how, delays):
    out = stopped_with_requests(graph, how, delays)
    assert out["waiting"] == 3 and out["steps_at_stop"] < 200, out
    assert out["while_stopped"] == 0, out
    assert out["late_doses"] == [] and out["late_steps"] == 0, out
    assert whole(out["next"], 200), out
    assert out["overflow"] is False, out


@pytest.mark.parametrize("how", ["arm_sw", "stall", "prime", "purge"])
def test_negative_control_the_old_circuit_gives_them_late(old, how):
    """The HELD REQUESTS given late (the queue; for the dose in flight see test_stop_whole_box.py). POR
    is not here: it always cleared the queue."""
    out = stopped_with_requests(old, how)
    assert out["while_stopped"] == 8, out                      # 3 waiting + 5 asked for while stopped
    assert out["late_steps"] > 200 and out["late_doses"], out


def test_negative_control_the_old_circuit_finished_the_cut_dose_after_a_short_stop(old, graph):
    """3c on its own: one dose, cut by ARM_SW, with nothing queued. The stop is 100 ms, so the watchdog,
    which this model does not have (STALL_N is held HIGH), would still be silent at 128 steps. Every
    real supervisor stop is over 3.4 s, and what decides those is in test_stop_whole_box.py."""
    late = {}
    for name, g in (("old", old), ("new", graph)):
        s = armed(g)
        s.request(1)
        s.run(60 * STEP_NS)
        s.drive(ARM_SW=False)
        s.run(100 * MS)
        given = len(s.rises("GATED_STEP"))
        t = s.t
        s.drive(ARM_SW=True)
        s.run(1000 * MS)
        late[name] = (given, s.steps_since(t))
    assert sum(late["old"]) in (200, 201) and late["old"][1] > 100, late
    assert late["new"][1] == 0 and 0 < late["new"][0] < 200, late


def test_a_stuck_request_line_stores_nothing_while_stopped(graph, old):
    """The fault that raised this step: every press while stopped used to save one dose."""
    for g, stored in ((graph, 0), (old, 15)):
        s = QueueSim(g)
        s.request(20)
        assert s.queued == stored


def test_a_stop_at_any_step_leaves_no_steps_for_the_re_arm(graph):
    """ARM_SW dropped at each step of a 40-step dose, and between steps; then 500 ms armed."""
    for half in range(1, 2 * 40 + 4):
        s = armed(graph, steps=40)
        s.request(1, width=1 * MS, gap=0)
        s.run(half * STEP_NS / 2)
        s.drive(ARM_SW=False)
        s.run(100 * MS)
        t = s.t
        assert len(s.rises("GATED_STEP")) <= 41
        s.drive(ARM_SW=True)
        s.run(500 * MS)
        assert s.steps_since(t) == 0 and s.doses(t) == [], half
        s.request(1)
        s.run(300 * MS)
        assert whole(s.doses(t), 40), half                        # a full reload, not the remainder


# ------------------------------------------------------------------------- the races (3d)

EDGE_NS = sorted({x for c in (0, 10 * US) for x in range(int(c) - 400, int(c) + 401, 8)}
                 | {-40 * US, -20 * US, 3 * US, 6 * US, 20 * US, 40 * US})


@pytest.mark.parametrize("delays", DELAYS)
@pytest.mark.parametrize("recovery", ["count", "ignore"])
def test_a_request_at_the_re_arm_gives_one_dose_or_none(graph, delays, recovery):
    """The request's edge swept past ARM's rise in 8 ns steps, at both places they can collide: the
    edge itself and the count 10 us behind it. Whatever the counter does with an edge inside its
    recovery time, the answer is one whole dose or none."""
    violated, seen = 0, {}
    for off in EDGE_NS:                          # ARM_SW rises `off` ns after the request's edge
        s = QueueSim(graph, steps=20, delays=delays, recovery=recovery)
        s.at(100 * US, REWARD_IN=True)
        s.at(100 * US + off, ARM_SW=True)
        s.at(5 * MS, REWARD_IN=False)
        s.run(200 * MS)
        violated += bool(s.violations)
        seen[off] = s.doses()
        assert seen[off] == [] or whole(seen[off], 20), (off, seen[off])
        assert s.queued == 0 and s.net["QUEUE_OVERFLOW"] is False
    assert violated, "the sweep never put an UP edge inside CLR's recovery time"
    assert whole(seen[-40 * US], 20) and seen[40 * US] == []


@pytest.mark.parametrize("delays", DELAYS)
def test_a_request_at_a_stop_is_given_whole_never(graph, delays):
    """The request's edge swept past ARM's fall. Up to a few steps can be given (the dose had begun);
    nothing is left for the re-arm."""
    for off in EDGE_NS[::3]:                     # ARM_SW falls `off` ns after the request's edge
        s = armed(graph, steps=20, delays=delays)
        s.at(100 * US, REWARD_IN=True)
        s.at(100 * US + off, ARM_SW=False)
        s.at(5 * MS, REWARD_IN=False)
        s.run(50 * MS)
        assert len(s.rises("GATED_STEP")) <= 1 and s.queued == 0, off
        t = s.t
        s.drive(ARM_SW=True)
        s.run(200 * MS)
        assert s.doses(t) == [] and s.steps_since(t) == 0 and not s.net["QUEUE_OVERFLOW"], off


def test_a_request_held_across_the_re_arm_is_not_a_request(graph, old):
    """REWARD_IN rises while stopped and stays HIGH: only its edge counts, and that was discarded."""
    for g, given in ((graph, 0), (old, 1)):
        s = QueueSim(g, steps=20)
        s.drive(REWARD_IN=True)
        s.run(50 * MS)
        s.drive(ARM_SW=True)
        s.run(300 * MS)
        s.drive(REWARD_IN=False)
        s.run(300 * MS)
        assert len(s.doses()) == given


@pytest.mark.parametrize("delays", DELAYS)
@pytest.mark.parametrize("period_ns", [150, 1000, 7000, 90_000, 900_000])
def test_arm_chatter_with_a_full_queue_gives_nothing_late(graph, delays, period_ns):
    """ARM_SW_MCU is a floating pin on 100k when the MCU resets, read by a gate without hysteresis, so
    it can chatter through its threshold. It ends LOW, and the first LOW empties the queue."""
    s = armed(graph, steps=200, delays=delays)
    s.request(6)
    assert s.queued == 5
    for k in range(12):
        s.at(period_ns * (k + 1) / 2, ARM_SW=bool(k % 2))
    s.at(period_ns * 7, ARM_SW=False)
    s.run(20 * MS)
    assert s.queued == 0
    t = s.t
    s.drive(ARM_SW=True)
    s.run(1000 * MS)
    assert s.doses(t) == [] and s.steps_since(t) == 0


@pytest.mark.parametrize("requests", [1, 3])
def test_a_stop_inside_the_decrement_pulse_cannot_wrap_the_count(graph, requests):
    """The queue counts down on the trailing edge of the 10 us load pulse. A stop inside the pulse
    clears the count first, and the edge then finds 0000: under CLR it is ignored. It would wrap to 15
    only if ARM came back inside the same 10 us. The control shows that it then does, so the
    shortest real closure matters: a supervisor stop lasts a whole frame (over 4 s with its lead),
    and a stall, a button or a park at least one 1.48 ms step."""
    def run(low_ns, off):
        s = armed(graph, steps=20)
        s.request(requests - 1, width=1 * MS, gap=1 * MS) if requests > 1 else None
        s.run(400 * MS)                                        # idle again
        s.at(100 * US, REWARD_IN=True)
        s.at(110 * US + off, ARM_SW=False)
        s.at(110 * US + off + low_ns, ARM_SW=True)
        s.run(1 * MS)
        return s.queued
    for off in (1 * US, 3 * US, 6 * US, 9 * US):
        for low in (12 * US, 100 * US):
            assert run(low, off) == 0, (off, low)
    assert run(0.5 * US, 3 * US) == 15                         # the control


# ------------------------------------------------------------- power-up and the supply (3d)

def test_nothing_survives_por_or_a_supply_dip(graph):
    s = QueueSim(graph, power_up=False)
    s.request(3)                                   # inside POR
    s.drive(POR_RC_RAW=True)
    s.request(3)                                   # after POR, before the supervisor arms
    assert s.queued == 0 and s.doses() == []
    s.drive(ARM_SW=True)
    s.run(500 * MS)
    assert s.doses() == []
    s.request(3)
    s.run(20 * MS)
    s.drive(POR_RC_RAW=False)                      # a brown-out with ARM_SW still HIGH
    s.run(1 * MS)
    assert s.queued == 0 and s.net["DOSE_ACTIVE"] is False
    t = s.t
    s.request(2)
    s.drive(POR_RC_RAW=True)
    s.run(1000 * MS)
    assert s.doses(t) == [] and s.steps_since(t) == 0


def test_the_queue_is_clear_however_the_counter_powers_up(graph):
    """CLR is held from the first valid supply to the re-arm, seconds, against 33 ns needed."""
    for count in range(16):
        s = QueueSim(graph, power_up=False)
        s.ctr["U11"] = count
        for key in [k for k in s.cells if k[0] == "U11"]:
            s._eval(key, None)
        s.run(60 * MS)
        assert s.net["QUEUE_CLR"] is True and s.queued == 0


# --------------------------------------------------------------------- QUEUE_OVERFLOW (3e)

def test_a_clear_never_looks_like_an_overflow(graph):
    """Exhaustive over the counter's own skew. The overflow pulse needs QUEUE_ROOM to FALL (or a
    request edge with it LOW). Clearing takes bits from 1 to 0 in any order, and no order makes a
    count other than 15 read 15, so QUEUE_ROOM can only rise."""
    assert _driver(graph, "QUEUE_ROOM") == ("74HC00", ["QUEUE_AND_AB", "QUEUE_AND_CD"])
    for count in range(16):
        for cleared in range(16):
            part_way = count & ~cleared
            assert part_way != 15 or count == 15


@pytest.mark.parametrize("delays", DELAYS)
def test_overflow_stays_silent_through_a_stop_and_requests_during_it(graph, delays):
    """Fourteen waiting, a stop, forty requests while stopped, a re-arm: no overflow. A discard is
    not an overflow; the host sees it as armed=0 with its reason, and the witness dark."""
    s = armed(graph, steps=800, delays=delays)
    s.request(15, width=1 * MS, gap=1 * MS)
    assert s.queued == 14 and s.net["QUEUE_OVERFLOW"] is False
    s.drive(ARM_SW=False)
    s.request(40, width=1 * MS, gap=1 * MS)
    s.drive(ARM_SW=True)
    s.run(200 * MS)
    assert s.queued == 0 and s.rises("QUEUE_OVERFLOW") == [] and s.rises("QUEUE_ROOM") == []


def old_overflow(graph):
    """The overflow monostable as it was until Step 9t fix round 1: B on the shaper's ~Q."""
    g = rewire(graph, "U20", "2", "REWARD_EDGE_N")
    g.pin_net[("U16", "4")] = "REWARD_EDGE_N"                 # a no-connect on the sheet now
    g.pin_type[("U16", "4")] = "output"
    g.net_pins["REWARD_EDGE_N"].append(("U16", "4"))
    return g


def test_the_overflow_monostable_reads_the_start_of_a_request(graph):
    assert graph.pin_net[("U20", "1")] == "QUEUE_ROOM"
    assert graph.pin_net[("U20", "2")] == graph.pin_net[("U16", "13")] == "REWARD_EDGE_P"
    assert ("U16", "4") not in graph.pin_net                                    # ~Q, unread


@pytest.mark.parametrize("delays", DELAYS)
def test_overflow_sets_on_a_refused_request_and_on_no_other(graph, delays):
    """Every count from 0 to 15 on the way up, then a refusal, then every count on the way down. The
    control is the old wiring, which set the latch as the 15th waiting request was ACCEPTED: the '123
    also triggers on ~A falling with B HIGH, and QUEUE_ROOM falls just after the count."""
    s = armed(graph, steps=800, delays=delays)
    s.request(1, width=1 * MS, gap=1 * MS)
    for n in range(1, 16):
        s.request(1, width=1 * MS, gap=1 * MS)
        assert s.queued == n and s.rises("OVERFLOW_EVENT_N") == [] and not s.net["QUEUE_OVERFLOW"], n
    s.request(1, width=1 * MS, gap=1 * MS)
    assert s.queued == 15 and s.net["QUEUE_OVERFLOW"] and len(s.rises("OVERFLOW_EVENT_N")) == 1
    s.run(16 * 900 * STEP_NS)
    assert s.queued == 0 and len(s.doses()) == 16 and len(s.rises("OVERFLOW_EVENT_N")) == 1

    c = armed(old_overflow(graph), steps=800, delays=delays)
    c.request(16, width=1 * MS, gap=1 * MS)
    assert c.queued == 15 and c.net["QUEUE_OVERFLOW"]                             # and nothing refused


@pytest.mark.parametrize("delays", DELAYS)
def test_a_reader_that_keeps_fifteen_outstanding_never_sets_overflow(graph, delays):
    """Fifteen sent, then one more as each dose ends, inside the 50 ms before the next starts: 15 wait
    at once. Nothing is refused and nothing is flagged. On the old wiring every such top-up set it."""
    for g, flagged in ((graph, False), (old_overflow(graph), True)):
        s = armed(g, steps=20, delays=delays)
        s.request(15, width=0.2 * MS, gap=0.2 * MS)
        for after_ms in (0.05, 1, 20, 45):
            while s.net["DOSE_ACTIVE"]:
                s.run(20 * US)
            s.run(after_ms * MS)
            s.request(1, width=0.2 * MS, gap=0.2 * MS)
            assert s.queued == 15, after_ms
            while not s.net["DOSE_ACTIVE"]:
                s.run(1 * MS)
        assert s.net["QUEUE_OVERFLOW"] is flagged
        s.run(16 * 60 * STEP_NS)
        assert len(s.doses()) == 19 and s.queued == 0


def test_the_one_accepted_request_that_still_sets_overflow(graph):
    """THE LIMIT, stated: a request at a FULL queue (so a 16th waiting, 17 outstanding) that comes less
    than 10 us before the next dose takes one off it. It is flagged at its start and counted at its end.
    Any earlier it is refused, any later it is accepted unflagged. The old wiring flagged all three."""
    def full():
        s = armed(graph, steps=20)
        s.request(16, width=0.2 * MS, gap=0.2 * MS)
        assert s.queued == 15 and not s.net["QUEUE_OVERFLOW"]
        return s
    s = full()
    while s.queued == 15:
        s.run(0.5 * US)
    falls = s.t
    for off_us, count, flagged in ((-30, 14, True), (-12, 14, True), (-8, 15, True), (-2, 15, True),
                                   (0.5, 15, False), (20, 15, False)):
        q = full()
        q.run(falls + off_us * US - q.t)
        q.request(1, width=0.1 * MS, gap=0.1 * MS)
        assert (q.queued, q.net["QUEUE_OVERFLOW"]) == (count, flagged), off_us


# -------------------------------------------------- the witness after a mid-dose stop (3c)

def cut_dose(graph, revs, at, idx_start=ALIGNED_ON, rest_offset=0.0, stopped=900):
    """The witness bench: ARM_SW withdrawn `at` steps into a dose, `stopped` steps (1.3 s; a real
    supervisor stop is longer) with the head still, then ARM_SW back. No PRIME."""
    b = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    sim, pos = b.sim, b.commanded
    sim.tick(DOSE_ACTIVE=True)
    for k in range(int(at * NSUB)):
        pos += COUNTS_PER_STEP / NSUB
        b._sub(k % NSUB < NSUB // 2, True, True, pos)
    sim.tick(ARM_SW=False)
    ended = not sim.net["DOSE_END_N"]
    for _ in range(stopped):
        for k in range(NSUB):
            b._sub(k < NSUB // 2, False, not ended, pos)
    sim.tick(ARM_SW=True)
    return b, ended


CUTS = [(1, k) for k in (1, 8, 31, 33, 60, 95, 97, 120, 150, 199)] + [(4, k) for k in (230, 310, 555, 790)]


@pytest.mark.parametrize("idx_start", [ALIGNED_ON, ALIGNED_BEFORE])
def test_a_dose_cut_by_arm_sw_is_never_certified_and_one_prime_recovers(graph, idx_start):
    """What a supervisor stop leaves, at ten steps of one revolution and four of a four-revolution
    dose. It has no park, so the rotor rests off the index, and one of two things follows:

      * "asks at once": the watchdog runs on while the witness is dark and latches the stall, so the
        gate is closed when the supervisor would re-arm (armed=0 why=gate): PRIME first;
      * "asks one dose later": the box re-arms lit. The next dose (1 to 4 revolutions, in turn) is given
        whole but is not certified, and it latches the stall: PRIME then.

    Neither certifies the cut dose, and one PRIME puts both right."""
    seen = {}
    for revs, at in CUTS:
        b, ended = cut_dose(graph, revs, at, idx_start)
        assert ended, at
        if not b.sim.net["ARM_GATE_X"]:
            assert b.sim.net["STALL_N"] is False and b.sim.net["DOSE_PULSE"] is True
            seen.setdefault("asks at once", []).append((revs, at))
        else:
            assert b.sim.net["DOSE_PULSE"] is False, "armed with the witness stuck dark"
            before = b.commanded
            n = 1 + len(seen.get("asks one dose later", [])) % 4          # the next dose, 1 to 4 turns
            _rise, fall, _turned = b.dose(n)
            assert b.commanded - before == pytest.approx(n * CPR, abs=1), "the next dose was not whole"
            assert not (fall is not None and b.fall_gate_open), "an off-index dose was certified"
            assert b.sim.net["STALL_N"] is False, (revs, at)
            seen.setdefault("asks one dose later", []).append((revs, at))
        assert b.prime(release_phase=0.5) < 400
        assert b.sim.net["ARM"] is True
        b.idle()
        _rise, fall, turned = b.dose(1)
        assert fall is not None and turned == pytest.approx(1.0, abs=0.05), (revs, at)
    assert set(seen) == {"asks at once", "asks one dose later"}, seen
    assert STEPS_PER_REV == 200


# ------------------------------------- the supervisor: when ARM falls, and "ready" (3a, 3b)

def _wire(board):
    """[(level, start, end)] of the box's witness line over the run."""
    out = [(x.level, x.t_ms, None) for x in board.tr]
    return [(lv, t, (out[i + 1][1] if i + 1 < len(out) else board.t))
            for i, (lv, t, _) in enumerate(out)]


def _arm_at(board, t):
    level = 0
    for at, v in board.arm_writes:
        if at <= t:
            level = v
    return level


@pytest.mark.parametrize("revs", [1, 2, 3, 4])
def test_arm_never_falls_in_normal_dosing(revs):
    """3a, the supervisor's half: 200 doses at the hardware's highest rate, at each preset, and ARM_SW is
    written once, at the arm. (The hardware's half is
    test_stall_hold.py::test_the_gate_stays_open_through_every_healthy_dose.) There is no park between
    doses, no announcement while armed, and the watchdog acts only on a hung core."""
    from tests.supervisor_board import ARMED_MS, RATE_GAP_MS, STEP_MS, BoardModel
    board = BoardModel(None)
    board.at(0, dip=revs * STEPS_PER_REV)
    at = ARMED_MS + 3000.5                      # a longer preset's frame is longer
    for _ in range(200):
        board.request_dose(at, revs)
        at += revs * STEPS_PER_REV * STEP_MS + RATE_GAP_MS + 1
    board.run(at + 1000)
    assert [v for _, v in board.arm_writes] == [1] and len(board.doses) == 200
    assert {n for _, n in board.doses} == {revs}


def test_an_mcu_reset_is_a_stop():
    """3a, what is lost: a reset of the MCU (the IWDG's, or any) drops ARM_SW, so the queue is emptied;
    before Step 9t it was not. The witness is dark from then to the re-arm, two frames later."""
    from tests.supervisor_board import ARMED_MS, BoardModel
    board = BoardModel(None)
    board.run(ARMED_MS + 500.5)
    board.reset_mcu()
    board.run(ARMED_MS + 15000)
    assert [v for _, v in board.arm_writes] == [1, 0, 1]
    fell, rose = board.arm_writes[1][0], board.arm_writes[2][0]
    assert rose - fell > 7000


READY_MS = 60.0


def ready_while_stopped(board):
    """Every instant range in which a far end reads "ready" (lit over 60 ms) with ARM LOW."""
    bad = []
    for level, a, b in _wire(board):
        if level == 0 and b - a > READY_MS and not _arm_at(board, a + READY_MS):
            bad.append((a, b))
    return bad


def _late_tick(board):
    return bool(getattr(board, "_stalls", None))


@pytest.mark.parametrize("into, stalled", [(45, 30), (30, 76), (49, 60)])
def test_a_stalled_tick_in_the_terminator_abandons_the_frame_and_the_reader_goes_on(into, stalled):
    """3b's residual, simulated (fix round 1, I-1). The MCU's loop stalls `into` ms into the terminator.
    The line stays lit past 60 ms with ARM LOW, so a reader can send. ARM is not late: the frame is
    abandoned, the line goes dark, and the whole frame replays before the arm. The request is lost;
    the dark explains it, so the reader logs one "unwitnessed" and does not stop."""
    from tests.supervisor_board import ARMED_MS, BoardModel
    lit = ARMED_MS - 50
    board = BoardModel(None)
    board.stall(lit + into, lit + into + stalled)
    board.run(ARMED_MS + 9000)
    (a, b), = ready_while_stopped(board)
    assert a == lit and 60 < b - a <= F.disarmed_lit_max() * 1e3
    (armed_at, level), = board.arm_writes
    assert level == 1 and 3000 < armed_at - ARMED_MS < 4000
    dark = [(s / 1e3, e / 1e3) for lv, s, e in _wire(board) if lv == 1]
    out = F.run_reader(dark, [(a + READY_MS + 1) / 1e3], board.t / 1e3, record_starts_dark=True)
    assert out["stopped"] is None and out["count"] == 0
    assert [e[0] for e in out["log"]] == ["unwitnessed"] and out["log"][0][2] == 1


def test_no_scenario_reads_ready_before_arm(monkeypatch):
    """3b on the board model, over every registered scenario. A scenario that stalls the MCU's loop can
    stretch a lit run (the residual, tested above: at most 50 + 76 ms before the watchdog resets it),
    so those are left out. The control is the 100 ms terminator: "ready" shows 40 ms before ARM."""
    from tests import supervisor_board as SB
    from tests.test_supervisor_tick import scenario_board
    from wl_juicer import supervisor
    clean = [n for n in sorted(SB.SCENARIOS) if not _late_tick(scenario_board(n))]
    assert len(clean) > 20, len(clean)
    armed = 0
    for name in clean:
        board = scenario_board(name)
        assert ready_while_stopped(board) == [], name
        armed += any(v for _, v in board.arm_writes)
    assert armed > 10
    monkeypatch.setattr(supervisor, "CONFIG_TERMINATOR_MS", 100.0)
    board = SB.BoardModel(None)
    board.run(SB.ARMED_MS + 1000)
    assert ready_while_stopped(board), "the 100 ms terminator did not fail the check"
