"""Step 9p, BL-45: THE STALL HOLD (spec Sec.6.1; gen_juicer_sequencer.py _place_stall_hold()).

A latched stall closes the ARM gate, and any closure of the gate ends the dose in flight:

    ARM_GATE_X = AND(ARM_PERMIT_PARK, STALL_N)       U208 unit 1, ARM_PERMIT_PARK = RUN_PERMIT AND PARK_N
    DOSE_END_N = AND(DOSE_DONE_CLK, ARM)             U208 unit 2, the dose latch's reset (U29 pin 4)

Unit 2's second input was STALL_N at 3a3347d; ruling R-L103 (Step 9p review 1, I-1) moved it to
ARM_GATE_X, so DOSE_END_N = DOSE_DONE_CLK AND RUN_PERMIT AND PARK_N AND STALL_N. A stall, a PRIME,
a PURGE and the park they start each abandon the dose in flight at once. STEP 9t moved that input to
ARM = ARM_GATE_X AND ARM_SW, so a disarm through ARM_SW (the supervisor: DIP, float, battery, air)
ends the dose too, where it froze and resumed it before (tests/test_stop_discard.py).

Each claim is checked on the placed netlist and then against a NEGATIVE CONTROL, the same
netlist with the one U208 input that makes the claim moved. A claim that the control also
satisfies is not a claim about the hold, and the control proves the check can fail:

  * the OLD GATE (U208 pin 2 tied HIGH, ARM_GATE_X = RUN_PERMIT AND PARK_N, as at 9e935a2) lets
    a dose start with a stall latched;
  * the HOLD ALONE (U208 pin 6 tied HIGH, no end-of-dose term) freezes a stalled dose with
    DOSE_ACTIVE HIGH, and the PRIME meant to clear it re-latches the stall on its own park, or
    lets the dose resume unwitnessed. That is why the hold has its second gate;
  * 3a3347d's WIRING (U208 pin 6 on STALL_N) ends a dose only at a stall, so a PRIME or PURGE
    pressed mid-dose freezes it, and at some press points the remainder resumes after the park,
    unwitnessed, before the stall latches (review 1, I-1). That is why the second gate reads the
    whole gate.
"""
import copy

import pytest

from tests.queue_sim import MUX
from tests.test_witness_logic import (ALIGNED_BEFORE, ALIGNED_ON, COUNTS_PER_STEP, NSUB,
                                      STEPS_PER_REV, Bench, _driver, build_graph,
                                      dff_unit)
from wl_xreward import supervisor as S
from wl_xreward.witness import JuicerConfig

HOLD = "U208"
STEP_MS = 1000.0 / 675          # the step clock's period (Step 9n: 675 Hz)
# The longest the supervisor can go without reading the gate and not be reset: the IWDG's timeout
# at the slowest LSI, from the last gate sample. A gate closure shorter than this can fall between
# two reads if the MCU stalls across it. RL 66 since ruling R-L104 (the owner's "Shorten the
# watchdog", 2026-12-19): 2.0 + 72.68 + one LSI period = 74.71 ms, tests/test_supervisor_abandon.py
# rule 1. IWDG_MAX_MS_RL69 is the figure until then (77.97 ms), kept for the history control.
IWDG_MAX_MS = 74.71
IWDG_MAX_MS_RL69 = 77.97


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def rewire(graph, ref, pin, net):
    """A copy of `graph` with one input pin moved to `net`: the negative controls."""
    g = copy.deepcopy(graph)
    old = g.pin_net[(ref, pin)]
    g.pin_net[(ref, pin)] = net
    if hasattr(g, "net_pins"):
        g.net_pins[old] = [rp for rp in g.net_pins[old] if rp != (ref, pin)]
        g.net_pins.setdefault(net, []).append((ref, pin))
    return g


def tie_high(graph, ref, pin):
    return rewire(graph, ref, pin, "+5V")


def old_gate(graph):
    return tie_high(graph, HOLD, "2")


def hold_only(graph):
    return tie_high(graph, HOLD, "6")


def as_3a3347d(graph):
    """The hold as 3a3347d built it: DOSE_END_N = AND(DOSE_DONE_CLK, STALL_N)."""
    return rewire(graph, HOLD, "6", "STALL_N")


# ------------------------------------------------------------------------------- structure

def test_the_hold_is_one_lvc2g08_on_the_gate(graph):
    assert graph.lib_id[HOLD].split(":", 1)[1] == "74LVC2G08"
    assert _driver(graph, "ARM_GATE_X") == ("74LVC2G08", ["ARM_PERMIT_PARK", "STALL_N"])
    assert _driver(graph, "ARM_PERMIT_PARK") == ("74LS08", ["PARK_N", "RUN_PERMIT"])
    # Ruling R-L103: the dose latch's reset reads the whole gate, not the stall alone; since Step 9t
    # it reads ARM, the gate with the supervisor's ARM_SW in it.
    assert _driver(graph, "DOSE_END_N") == ("74LVC2G08", ["ARM", "DOSE_DONE_CLK"])
    # The dose latch's reset is DOSE_END_N, not the counter's borrow directly.
    assert _driver(graph, "DOSE_ACTIVE_BAR") == ("74HC00", ["DOSE_ACTIVE", "DOSE_END_N"])
    # DOSE_DONE_CLK's one load is the hold: nothing else can end a dose behind its back.
    loads = [(r, p) for (r, p), n in graph.pin_net.items()
             if n == "DOSE_DONE_CLK" and graph.pin_type[(r, p)] == "input"]
    assert loads == [(HOLD, "5")], loads
    # ARM_GATE_X's loads: ARM's AND and the supervisor's tap (and the 100k). Unit 2 reads ARM.
    loads = sorted(r for (r, p), n in graph.pin_net.items()
                   if n == "ARM_GATE_X" and graph.pin_type[(r, p)] == "input")
    assert len(loads) == 2 and HOLD not in loads, loads


def test_the_tap_reads_the_gate_with_the_hold_in_it(graph):
    """ARM_GATE_TAP buffers ARM_GATE_X, so the supervisor reads a stall as a closed gate
    (armed=0) with no new MCU pin."""
    assert _driver(graph, "ARM_GATE_TAP") == ("74LVC3G34", ["ARM_GATE_X"])
    assert _driver(graph, "ARM")[1] == ["ARM_GATE_X", "ARM_SW"]


def test_the_hold_is_powered_and_decoupled_from_plus_5v(graph):
    assert graph.pin_net[(HOLD, "8")] == "+5V" and graph.pin_net[(HOLD, "4")] == "GND"
    caps = {r for (r, p), n in graph.pin_net.items() if n == "+5V" and r == "C215"}
    assert caps == {"C215"}


# ------------------------------------------------------- stall -> ARM low -> no DOSE_START

def evaluate(graph, net, inputs, depth=0):
    """Zero-delay value of a net in the combinational cone above it, with `inputs` forced."""
    if net in inputs:
        return inputs[net]
    if net == "+5V":
        return True
    if net == "GND":
        return False
    assert depth < 20, f"{net}: no forced input reached"
    ref, pin = next((r, p) for r, p in graph.net_pins[net] if graph.pin_type[(r, p)] == "output")
    if graph.lib_id[ref].endswith(":74LS157"):                  # one symbol, four sections
        s, i0, i1 = (graph.pin_net[(ref, p)] for p in MUX[pin])
        return evaluate(graph, i1 if evaluate(graph, s, inputs, depth + 1) else i0, inputs, depth + 1)
    part, ins = _driver(graph, net)
    v = [evaluate(graph, n, inputs, depth + 1) for n in ins]
    if part in ("74LS08", "74LVC2G08", "74LS11"):
        return all(v)
    if part in ("74HC00", "74LS20"):
        return not all(v)
    if part == "74LS27":
        return not any(v)
    if part == "74LS32":
        return any(v)
    raise AssertionError(f"{net} is driven by {part}, which this evaluator does not model")


# Every term of DOSE_START_POS other than the gate, at the value that lets a dose start.
READY = {"QUEUE_NOT_EMPTY": True, "RATE_LIMIT_READY": True, "DOSE_ACTIVE_BAR": True,
         "ARM_SW": True, "RUN_PERMIT": True, "PARK_N": True,
         "REQ_BUSY_N": True}                                    # no request being counted (Step 9t)


def test_dose_start_pos_is_the_gate_and_its_ready_terms(graph):
    part, ins = _driver(graph, "DOSE_START_POS")
    assert part == "74LS08"
    terms = set()
    for n in ins:
        terms |= set(_driver(graph, n)[1])
    assert terms == {"QUEUE_NOT_EMPTY", "RATE_LIMIT_READY", "ARM_NO_REQ", "DOSE_ACTIVE_BAR"}, terms
    for arm in (True, False):                                  # ARM_NO_REQ = ARM AND REQ_BUSY_N, U8
        for free in (True, False):
            assert evaluate(graph, "ARM_NO_REQ", {"ARM": arm, "REQ_BUSY_N": free}) is (arm and free)


@pytest.mark.parametrize("stall_n", [True, False])
def test_a_latched_stall_starts_no_dose(graph, stall_n):
    inputs = dict(READY, STALL_N=stall_n)
    assert evaluate(graph, "ARM_GATE_X", inputs) is stall_n
    assert evaluate(graph, "ARM", inputs) is stall_n
    assert evaluate(graph, "DOSE_START_POS", inputs) is stall_n


def test_negative_control_the_old_gate_starts_a_dose_with_a_stall_latched(graph):
    g = old_gate(graph)
    inputs = dict(READY, STALL_N=False)
    assert evaluate(g, "ARM_GATE_X", inputs) is True
    assert evaluate(g, "DOSE_START_POS", inputs) is True


# Every term of the gate at its open value.
GATE_OPEN = {"RUN_PERMIT": True, "PARK_N": True, "STALL_N": True, "ARM_SW": True}


@pytest.mark.parametrize("term", [None, "STALL_N", "RUN_PERMIT", "PARK_N", "ARM_SW"])
@pytest.mark.parametrize("done", [True, False])
def test_the_dose_latch_reset(graph, term, done):
    """DOSE_END_N = DOSE_DONE_CLK AND RUN_PERMIT AND PARK_N AND STALL_N AND ARM_SW (R-L103; ARM_SW
    since Step 9t): the counter's borrow ends a dose as before, and so does any one of ARM's terms
    going LOW -- a stall, PRIME or PURGE (RUN_PERMIT), the park they start (PARK_N), or the
    supervisor's own stop (ARM_SW)."""
    inputs = dict(GATE_OPEN, DOSE_DONE_CLK=done)
    if term:
        inputs[term] = False
    assert evaluate(graph, "DOSE_END_N", inputs) is (done and term is None)


def test_negative_control_before_step_9t_arm_sw_froze_the_dose(graph):
    """With U208 pin 6 on ARM_GATE_X (Step 9p) a disarm through ARM_SW stopped GATED_STEP and left the
    dose latch set, so the remainder ran at the re-arm."""
    g = rewire(graph, HOLD, "6", "ARM_GATE_X")
    inputs = dict(GATE_OPEN, DOSE_DONE_CLK=True, ARM_SW=False)
    assert evaluate(g, "ARM", inputs) is False and evaluate(g, "DOSE_END_N", inputs) is True
    assert evaluate(graph, "DOSE_END_N", inputs) is False


def test_negative_control_without_the_second_gate_a_stall_does_not_end_the_dose(graph):
    g = hold_only(graph)
    assert evaluate(g, "DOSE_END_N", dict(GATE_OPEN, STALL_N=False, DOSE_DONE_CLK=True)) is True


@pytest.mark.parametrize("term", ["RUN_PERMIT", "PARK_N"])
def test_negative_control_3a3347d_ended_a_dose_only_at_a_stall(graph, term):
    g = as_3a3347d(graph)
    assert evaluate(g, "DOSE_END_N", dict(GATE_OPEN, DOSE_DONE_CLK=True, **{term: False})) is True
    assert evaluate(g, "DOSE_END_N", dict(GATE_OPEN, DOSE_DONE_CLK=True, STALL_N=False)) is False


# --------------------------------------------------------------- the park, and POR (R-L103)

def test_the_park_is_set_only_by_a_button(graph):
    """THE PARK DURING A DOSE (R-L103's first question). PARK_N is a term of DOSE_END_N now, so a
    park that fell during a normal dose would end every dose. It cannot. PARK is a 74HC74 used as
    an SR latch whose only set is ~SD = PANEL_CLEAR = NOR3(PRIME_ACTIVE, PURGE_ACTIVE, GND): its D
    and clock are tied off, so nothing but a held PRIME or PURGE sets it, and a dose cannot start
    while it is set (DOSE_START_POS needs ARM, and ARM needs PARK_N). RUN_PERMIT = NOR3(
    PRIME_ACTIVE, PURGE_ACTIVE, POR) likewise falls only on a button or at POR. So with no button
    and no POR, ARM_GATE_X is STALL_N and DOSE_END_N is DOSE_DONE_CLK AND STALL_N -- 3a3347d's
    reset exactly."""
    ref, m = dff_unit(graph, "PARK")
    roles = {role: graph.pin_net[(ref, pin)] for role, pin in m.items()}
    assert roles["S"] == "PANEL_CLEAR" and roles["R"] == "PARK_R_N"
    assert roles["D"] in ("GND", "+5V") and roles["C"] in ("GND", "+5V"), roles
    assert _driver(graph, "PANEL_CLEAR") == ("74LS27", ["GND", "PRIME_ACTIVE", "PURGE_ACTIVE"])
    assert _driver(graph, "RUN_PERMIT") == ("74LS27", ["POR", "PRIME_ACTIVE", "PURGE_ACTIVE"])
    for stall_n in (True, False):
        for done in (True, False):
            inputs = {"PRIME_ACTIVE": False, "PURGE_ACTIVE": False, "POR": False,
                      "PARK_N": True, "STALL_N": stall_n, "ARM_SW": True, "DOSE_DONE_CLK": done}
            assert evaluate(graph, "DOSE_END_N", inputs) is (stall_n and done)


HEALTHY = [(revs, idx, rest) for revs in (1, 2, 3, 4)
           for idx in (ALIGNED_ON, ALIGNED_BEFORE) for rest in (0.0, 0.9, 1.75, 2.75, 3.9)]


@pytest.mark.parametrize("revs, idx_start, rest_offset", HEALTHY)
def test_the_gate_stays_open_through_every_healthy_dose(graph, revs, idx_start, rest_offset):
    """The same, simulated: healthy doses of 1-4 revolutions, after the session's PRIME park,
    at both index alignments and five rest offsets, two in a row. ARM_GATE_X, PARK_N and
    DOSE_END_N read HIGH at every sub-tick of each dose, and each is certified having turned
    its whole revolutions."""
    b = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    seen = []
    sub = b._sub

    def watch(*a):
        out = sub(*a)
        n = b.sim.net
        seen.append((n["ARM_GATE_X"], n["PARK"], n["DOSE_END_N"]))
        return out
    b._sub = watch
    for _ in range(2):
        b.idle()
        seen.clear()
        _rise, fall, turned = b.dose(revs)
        assert b.abandoned_at is None and fall is not None
        assert turned == pytest.approx(revs, abs=0.05)
        assert all(g and not park and end for g, park, end in seen), (
            f"the gate closed during a healthy {revs}-revolution dose")


@pytest.mark.parametrize("stall_clear", [False, True])
def test_por_holds_the_dose_latch_reset_in_both_latch_states(graph, stall_clear):
    """POR (R-L103's second question). While POR is asserted RUN_PERMIT is LOW, so ARM_GATE_X is
    LOW and DOSE_END_N is LOW whatever the stall latch and PARK hold: the dose latch is held reset
    through POR, which it was not before (it relied on DOSE_DONE_CLK, LOW from the cleared
    counter, alone). After POR the gate opens only if the stall latch came up clear. Up set (NEAR
    or a sampler's power-up state still asserting STALL_S_N as POR releases), it holds DOSE_END_N
    LOW until the first PRIME. Up clear, DOSE_END_N follows DOSE_DONE_CLK, which POR left LOW
    (the cleared down-counter, NOTE9), so no dose is active either way and the queue is empty."""
    for stall_n in (True, False):
        for park_n in (True, False):
            inputs = {"POR": True, "PRIME_ACTIVE": False, "PURGE_ACTIVE": False,
                      "PARK_N": park_n, "STALL_N": stall_n, "ARM_SW": True, "DOSE_DONE_CLK": True}
            assert evaluate(graph, "DOSE_END_N", inputs) is False
    b = Bench(graph, ALIGNED_ON, park=False, stall_clear=stall_clear)
    assert b.sim.net["POR"] is False
    assert b.sim.net["STALL_N"] is stall_clear
    assert b.sim.net["DOSE_END_N"] is stall_clear     # the harness holds DOSE_DONE_CLK HIGH
    b.sim.tick(POR_RC_RAW=False)                       # a brown-out: POR again
    assert b.sim.net["POR"] is True and b.sim.net["DOSE_END_N"] is False


# ----------------------------------------------------- a jam in the middle of a dose (Bench)

JAMS = [50, 250, 450]           # commanded steps into a 4-revolution dose


def jammed_dose(graph, jam_at):
    b = Bench(graph, ALIGNED_ON)
    rise, fall, turned = b.dose(4, stall_at=jam_at, idle_tail=60)
    return b, rise, fall, turned


@pytest.mark.parametrize("jam_at", JAMS)
def test_a_mid_dose_jam_closes_the_gate_and_ends_the_dose(graph, jam_at):
    b, _rise, fall, turned = jammed_dose(graph, jam_at)
    assert b.sim.net["STALL_N"] is False, "the jam did not latch a stall"
    assert b.sim.net["ARM_GATE_X"] is False, "a latched stall left the ARM gate open"
    assert b.abandoned_at is not None, "the stall did not end the dose"
    # The watchdog trips at v = 223 step periods without a believed crossing, so the dose is
    # abandoned that far past the last crossing before the jam, never at its full 800 steps.
    assert b.abandoned_at < 4 * STEPS_PER_REV
    assert fall is None, "a jammed dose certified"
    assert b.sim.net["DOSE_PULSE"] is True, "the witness line is not held at FAULT"
    assert turned < 4


@pytest.mark.parametrize("jam_at", JAMS)
def test_prime_recovers_and_the_next_dose_certifies(graph, jam_at):
    b, *_ = jammed_dose(graph, jam_at)
    parked = b.prime(release_phase=0.5)
    assert parked < 400, "the PRIME's park never ended"
    assert b.sim.net["STALL_N"] is True, "PRIME did not clear the stall, or the park re-latched it"
    assert b.sim.net["ARM_GATE_X"] is True, "the gate did not reopen after PRIME"
    assert b.sim.net["DOSE_PULSE"] is False, "the stalled dose's FAULT outlived the PRIME"
    b.idle()
    rise, fall, turned = b.dose(1)
    assert b.abandoned_at is None
    assert rise is not None and fall is not None, "the first dose after recovery did not certify"
    assert abs(turned - 1.0) < 0.05


def jam_then_prime(graph, jam_at, hold_steps, revolutions=4):
    """A jam at commanded step `jam_at` of a dose, then PRIME held `hold_steps` with the jam
    cleared, then the park. The dose latch is the harness's, and it follows the board: it
    resets when the board's DOSE_END_N reads LOW (the placed hold) and stays set while it
    reads HIGH (the hold alone, whose latch only the dose counter's borrow can reset). Then
    whatever remains of the dose runs if the gate lets it. Returns what each stage showed."""
    b = Bench(graph, ALIGNED_ON)
    sim, n = b.sim, NSUB
    steps, consumed, active, pos = revolutions * STEPS_PER_REV, 0.0, True, b.commanded
    sim.tick(DOSE_ACTIVE=True)

    def sub(k, gated):
        nonlocal active
        b._sub(k < n // 2, gated, active, pos)
        if not sim.net["DOSE_END_N"]:
            active = False

    for _ in range(steps + 400):                       # the jam: the head stops moving
        for k in range(n):
            gated = active and sim.net["ARM_GATE_X"] and consumed < steps
            if gated:
                consumed += 1.0 / n
                if consumed < jam_at:
                    pos += COUNTS_PER_STEP / n
            sub(k, gated)
        if not sim.net["STALL_N"]:
            break
    out = {"stalled_at": round(consumed, 2), "active_after_stall": active}
    b.prime_raw = False
    sim.tick(PRIME_RAW=False, DOSE_ACTIVE=active)
    for _ in range(hold_steps):                        # PRIME, the jam cleared
        d = b.direction
        for k in range(n):
            pos += d * COUNTS_PER_STEP / n
            sub(k, True)
    b.prime_raw = True
    sim.tick(PRIME_RAW=True)
    park = 0
    while sim.net["PARK"] and park < 400:
        d = b.direction
        for k in range(n):
            pos += d * COUNTS_PER_STEP / n
            sub(k, True)
        park += 1
    out.update(park=park, stall_after_prime=not sim.net["STALL_N"],
               gate_after_prime=sim.net["ARM_GATE_X"], active_after_prime=active)
    resumed = 0.0
    for _ in range(steps + 400):                       # whatever the gate lets through
        for k in range(n):
            gated = active and sim.net["ARM_GATE_X"] and consumed < steps
            if gated:
                consumed += 1.0 / n
                resumed += 1.0 / n
                pos += COUNTS_PER_STEP / n
            sub(k, gated)
            if consumed >= steps:
                active = False
    b.commanded = pos
    out.update(resumed=round(resumed, 1), witness_fault_at_end=sim.net["DOSE_PULSE"],
               stall_at_end=not sim.net["STALL_N"], gate_at_end=sim.net["ARM_GATE_X"])
    return b, out


HOLDS = [20, 60, 120, 180]     # PRIME held this many steps: parks of about 180, 140, 80 and 20


@pytest.mark.parametrize("jam_at", JAMS)
def test_with_the_placed_hold_every_prime_recovers(graph, jam_at):
    for hold in HOLDS:
        b, out = jam_then_prime(graph, jam_at, hold)
        assert out["active_after_stall"] is False, out
        assert not out["stall_after_prime"] and out["gate_after_prime"], (hold, out)
        assert out["resumed"] == 0.0 and not out["witness_fault_at_end"], (hold, out)
        b.idle()
        rise, fall, turned = b.dose(1)
        assert fall is not None and abs(turned - 1.0) < 0.05, (hold, out, rise, fall, turned)


@pytest.mark.parametrize("jam_at", JAMS)
def test_negative_control_the_hold_alone_does_not_recover(graph, jam_at):
    """Without DOSE_END_N the stalled dose keeps DOSE_ACTIVE HIGH. A PRIME then either
    re-latches the stall on its own park's index crossing (EARLY_N: DOSE_ACTIVE HIGH and the
    watchdog past 32), and the box stays disarmed, or it reopens the gate on a dose that
    resumes with the witness held at FAULT. Neither is a recovery; both happen."""
    g = hold_only(graph)
    seen = set()
    for hold in HOLDS:
        _b, out = jam_then_prime(g, jam_at, hold)
        assert out["active_after_stall"] is True, out
        if out["stall_after_prime"]:
            seen.add("locked")
        elif out["resumed"] > 0:
            assert out["witness_fault_at_end"], (hold, out)
            seen.add("resumed unwitnessed")
    assert seen == {"locked", "resumed unwitnessed"}, seen


# ---------------------------------------------------------- a button pressed mid-dose (R-L103)

def config(revs):
    """The witness reader's figures for a preset (wl_xreward.witness.JuicerConfig)."""
    return JuicerConfig(revolutions_per_dose=revs, revolution_period_ms=STEPS_PER_REV * STEP_MS,
                        ul_per_dose=50.0 * revs, air_sensor_fitted=False,
                        float_switch_fitted=False)


def press(graph, revs, kind, at, tail=400, idx_start=ALIGNED_ON, rest_offset=0.0):
    """A `revs`-revolution dose with PRIME or PURGE (`kind` "prime_at" or "purge_at") pressed
    `at` commanded steps in and held 10 steps, then `tail` steps of idle. Returns the bench and
    what the gate and the witness did:

      * `closed`, `reopened`: the first sub-tick ARM_GATE_X read LOW, and the first after it that
        read HIGH again (None if it never did);
      * `dark_ms`: the witness line's first dark run, from the dose's onset, ON A BOARD WHOSE
        ARM_SW NEVER FALLS -- the line is DOSE_PULSE while the gate is open and the disarmed
        CFG_PULSE (idle HIGH, dark) while it is closed. That is the worst case: the supervisor
        withdraws ARM_SW on the first tick that reads the gate closed, and then the re-arm's
        configuration frame keeps the line dark for its 1450 ms lead. None if the run is still
        dark at the end;
      * `pulse_at_reopen`: DOSE_PULSE as the gate reopened (LOW: the line goes lit, the idle
        baseline, when ARM returns)."""
    b = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    trace = []
    sub = b._sub

    def watch(*a):
        out = sub(*a)
        trace.append((b.sim.net["ARM_GATE_X"], b.sim.net["DOSE_PULSE"]))
        return out
    b._sub = watch
    _rise, _fall, turned = b.dose(revs, idle_tail=tail, **{kind: at})
    b._sub = sub
    closed = next((i for i, (g, _) in enumerate(trace) if not g), None)
    reopened = (None if closed is None else
                next((i for i in range(closed, len(trace)) if trace[i][0]), None))
    dark = [(not g) or p for g, p in trace]
    onset = next((i for i, d in enumerate(dark) if d), None)
    end = (None if onset is None else
           next((i for i in range(onset, len(dark)) if not dark[i]), None))
    return b, dict(
        turned=turned, closed=closed, reopened=reopened,
        dark_ms=None if end is None else (end - onset) / NSUB * STEP_MS,
        pulse_at_reopen=None if reopened is None else trace[reopened][1],
        gate_at_end=b.sim.net["ARM_GATE_X"], stall_at_end=not b.sim.net["STALL_N"])


def check_press(graph, revs, kind, at, iwdg_max_ms=IWDG_MAX_MS, **kw):
    """Every claim R-L103 makes for one press, asserted; returns what it saw. `iwdg_max_ms` is
    the longest gate closure a stalled MCU can miss (the history control passes RL 69's)."""
    b, out = press(graph, revs, kind, at, **kw)
    where = f"{kind} {at} into {revs} rev"
    # The dose ends AT the press, by the button, and is never resumed.
    assert b.abandoned_at is not None and abs(b.abandoned_at - at) < 1.0, (where, b.abandoned_at)
    assert b.abandoned_by == "button", (where, b.abandoned_by)
    # The supervisor sees it: the gate stays closed for at least a whole step (1.48 ms), longer
    # than its 1 ms tick, so the status line says armed=0 why=gate and ARM_SW is withdrawn.
    assert out["closed"] is not None and (out["reopened"] or 10 ** 9) - out["closed"] >= NSUB
    reasons = S.withheld_by(S.ArmInputs(abd_out_high=False, air_sensor_bypassed=True,
                                        reservoir_above_float=True, dip_preset_steps=200 * revs,
                                        battery_ok=True, gate_open=False,
                                        gate_silent=False, doses_within_limit=True,
                                        press_within_limit=True))
    assert reasons == S.REASON_GATE
    # The witness cannot certify an abandoned dose. Even with ARM_SW never withdrawn (the worst
    # case), a dark run a reader would count as a dose (min_dose to T_fault) occurs only where
    # the head did turn the whole dose -- a PRIME in the dose's last revolution, whose park
    # carries it on to the index.
    cfg = config(revs)
    closure_ms = (None if out["reopened"] is None
                  else (out["reopened"] - out["closed"]) / NSUB * STEP_MS)
    out["closure_ms"] = closure_ms
    out["residual"] = False
    if out["dark_ms"] is not None and cfg.min_dose_ms <= out["dark_ms"] < cfg.t_fault_ms:
        if out["turned"] < revs - 0.01 and (closure_ms is None or closure_ms < iwdg_max_ms):
            # THE RESIDUAL (M-5's mechanism, inside the IWDG bound that excludes M-5): counted as a dose only if no supervisor tick read the
            # gate closed, which needs a closure shorter than iwdg_max_ms inside one MCU stall.
            # A longer closure is always read: ARM_SW falls and the frame's lead keeps the line
            # dark. Pinned by `test_the_purge_residual_*`; any other is a failure.
            assert kind == "purge_at" and closure_ms is not None, (where, out)
            out["residual"] = True
    if out["reopened"] is not None:
        assert out["pulse_at_reopen"] is False, (where, out)
    # One PRIME recovers: a PRIME press is itself that PRIME; after a PURGE the procedure's PRIME
    # (P-PRIME-AFTER-PURGE) clears the stall a PURGE's park can latch.
    if kind == "prime_at":
        assert out["gate_at_end"] and not out["stall_at_end"], (where, out)
    else:
        b.prime(release_phase=0.5)
    assert b.sim.net["STALL_N"] is True and b.sim.net["ARM_GATE_X"] is True, where
    b.idle()
    rise, fall, turned = b.dose(1)
    assert b.abandoned_at is None and fall is not None and abs(turned - 1.0) < 0.05, where
    return out


# The reviewer's grid (review 1, I-1): 50-350 steps into 2- and 4-revolution doses.
REVIEW_PRESSES = [(revs, kind, at) for revs in (2, 4) for kind in ("prime_at", "purge_at")
                  for at in (50, 100, 150, 250, 350)]
# Every 50 steps of every preset, offset from the reviewer's points.
GRID_PRESSES = [(revs, kind, at) for revs in (1, 2, 3, 4) for kind in ("prime_at", "purge_at")
                for at in range(25, 200 * revs, 50)]


@pytest.mark.parametrize("revs, kind, at", REVIEW_PRESSES + GRID_PRESSES)
def test_a_button_pressed_mid_dose_ends_it_and_one_prime_recovers(graph, revs, kind, at):
    assert not check_press(graph, revs, kind, at)["residual"]


@pytest.mark.parametrize("kind", ["prime_at", "purge_at"])
@pytest.mark.parametrize("idx_start, rest_offset", [(ALIGNED_ON, r) for r in (0.5, 1.75, 2.75, 3.9)]
                         + [(ALIGNED_BEFORE, r) for r in (0.0, 1.75)])
def test_a_button_mid_dose_at_other_rests_and_alignments(graph, kind, idx_start, rest_offset):
    assert not check_press(graph, 2, kind, 150, idx_start=idx_start,
                           rest_offset=rest_offset)["residual"]


# THE SWEEP R-L103 ASKED FOR: a press at every commanded step of every preset (steps 1 to 200N-1;
# a press at step 0 is a press before the dose, the start-coincidence test's case). 3992 presses,
# about 3 CPU-hours; run with -m slow. Each chunk is 100 consecutive press points.
EVERY_STEP = [(revs, kind, lo) for revs in (1, 2, 3, 4) for kind in ("prime_at", "purge_at")
              for lo in range(0, 200 * revs, 100)]


@pytest.mark.slow
@pytest.mark.parametrize("revs, kind, lo", EVERY_STEP)
def test_a_button_at_every_step_of_every_preset(graph, revs, kind, lo):
    for at in range(max(lo, 1), lo + 100):
        out = check_press(graph, revs, kind, at)
        # Since R-L104 (RL 66) no press leaves a residual: every closure long enough to forge a
        # dose is read before the IWDG would let it pass. Fix round 1's run at RL 69 found exactly
        # one per preset (PURGE 52 steps into the last revolution, closure 76.67 ms).
        assert not out["residual"], (revs, kind, at, out)


# THE PURGE RESIDUAL (found in fix round 1 under R-L103; spec Sec.4.2). It has M-5's mechanism, a
# gate closure no supervisor tick reads, but it lies INSIDE the IWDG bound that excludes M-5
# (firmware plan F-R13b: M-5 needs 103 ms unread, the IWDG capped it at 77.97 ms at RL 69): it forges at
# 76.3 ms, the first gate-closure forgery that bound does not exclude. A PURGE
# pressed early in a revolution after the first runs the head back to the index behind it, and
# its park's end reopens the gate with DOSE_PULSE already cleared. If no supervisor tick reads
# the gate closed across that closure -- one MCU stall covering it -- ARM_SW stays HIGH, and the
# line shows one dark from the dose's onset to the reopening, then lit. That dark is 2p - 200k
# steps for a press at step p in revolution k + 1, and the closure p - 200k steps; it reaches the
# preset's min_dose (200 N - 97 steps) at k = N - 1 only when the closure is at least 51.5 steps,
# 76.3 ms, and at RL 69 the IWDG reset an MCU stalled over 77.97 ms at the slowest LSI (65.8 ms at
# the fastest). So it needed a 76.3-77.97 ms stall laid exactly over a PURGE pressed 51.5-52.6 steps
# into a dose's last revolution, on a board whose LSI runs within 2 % of its slowest. The head
# has then turned N - 1 revolutions and a reader counts one dose of N. Before R-L103 the same
# press froze the dose and the line stayed dark, so no dose could be counted; the remainder
# resumed instead, unrequested (review 1, I-1). A PRIME's park runs FORWARD to the next index,
# so a PRIME's dark long enough to count is a dose the head did turn whole.
#
# CLOSED IN FIRMWARE, RULING R-L104 (the owner's "Shorten the watchdog", 2026-12-19): iwdg.c programs
# RL 66, so the gate is never unread for more than 74.71 ms, under the residual's 76.3 ms floor. The
# band (76.3, 74.71) is empty; the points below are the residual's at RL 69 (history control).
PURGE_RESIDUAL_FLOOR_MS = 76.3
PURGE_RESIDUAL_MS_RL69 = (PURGE_RESIDUAL_FLOOR_MS, IWDG_MAX_MS_RL69)


def test_the_purge_residual_band_is_empty_at_rl_66():
    assert IWDG_MAX_MS < PURGE_RESIDUAL_FLOOR_MS < IWDG_MAX_MS_RL69


@pytest.mark.parametrize("revs, at", [(1, 52), (2, 252)])
def test_the_purge_residual_is_closed_by_rl_66_and_existed_at_rl_69(graph, revs, at):
    out = check_press(graph, revs, "purge_at", at)
    assert not out["residual"] and out["closure_ms"] >= IWDG_MAX_MS, out
    old = check_press(graph, revs, "purge_at", at, iwdg_max_ms=IWDG_MAX_MS_RL69)
    assert old["residual"]
    assert PURGE_RESIDUAL_MS_RL69[0] <= old["closure_ms"] < PURGE_RESIDUAL_MS_RL69[1], old
    assert old["turned"] == pytest.approx(revs - 1, abs=0.01)


@pytest.mark.parametrize("revs, at", [(1, 50), (1, 54), (2, 250), (2, 254)])
def test_the_purge_residual_needs_its_closure_band(graph, revs, at):
    """Either side of the band: two steps earlier the dark is under min_dose (ShortHigh, which
    stops a reader); two steps later the closure is longer than any stall the IWDG allows, so a
    supervisor tick reads it, withdraws ARM_SW, and the re-arm's frame lead keeps the line dark.
    (Judged at RL 69's bound, where the band existed; at RL 66 it is empty.)"""
    out = check_press(graph, revs, "purge_at", at, iwdg_max_ms=IWDG_MAX_MS_RL69)
    cfg = config(revs)
    assert out["dark_ms"] < cfg.min_dose_ms or out["closure_ms"] >= IWDG_MAX_MS_RL69, out


# The negative control: 3a3347d's wiring at the reviewer's resuming points.
RESUMED_UNDER_3A3347D = [("prime_at", 150), ("prime_at", 350), ("purge_at", 50), ("purge_at", 250)]


@pytest.mark.parametrize("kind, at", RESUMED_UNDER_3A3347D)
def test_negative_control_under_3a3347d_these_presses_resumed(graph, kind, at):
    """Under 3a3347d (DOSE_END_N = DOSE_DONE_CLK AND STALL_N) these presses into a 4-revolution
    dose froze it, and after the park the remainder RESUMED, unrequested and unwitnessed, until
    the stall latched behind it. The placed board ends every one at the press."""
    b, out = press(as_3a3347d(graph), 4, kind, at)
    # The whole remainder ran (the counter reached 800) before the stall latched behind it, and
    # the witness was dark throughout: the remainder was never witnessed.
    assert b.abandoned_at is not None and b.abandoned_at >= 4 * STEPS_PER_REV - 1, (
        b.abandoned_at, out)
    assert out["reopened"] is not None and out["dark_ms"] is None, out
    assert out["turned"] > 3.5, out
    placed, pout = press(graph, 4, kind, at)
    assert placed.abandoned_at is not None and abs(placed.abandoned_at - at) < 1.0
    assert pout["turned"] < out["turned"] - 2.0, (pout, out)


# ------------------------------------------------------- glitches at ARM's edges (timed) -

def watched(model_name, nets):
    """A timed model (tests/timedsim.py) that logs every change of `nets`, with its time in ns."""
    from tests import test_timed_model as TM
    base = TM.timed(model_name)

    class Watched(base):
        def __init__(self, g):
            super().__init__(g)
            self.log = []
            for n in nets:
                self.sens.setdefault(n, set()).add(("__watch__", n))

        def notify(self, ref, pin, t):
            if ref == "__watch__":
                self.log.append((t, pin, self.net[pin]))
                return
            super().notify(ref, pin, t)
    return Watched


TIMED_SETS = ["typ", "max", "typ+tw", "max+tw"]


def edges(log, net):
    return [(t, v) for t, n, v in log if n == net]


@pytest.mark.parametrize("model", TIMED_SETS)
@pytest.mark.parametrize("kind, at", [("prime_at", 150), ("purge_at", 250)])
def test_a_press_mid_dose_gives_dose_end_n_one_clean_fall_and_rise(graph, model, kind, at):
    """GLITCHES (R-L103's third question), on the timed model at four delay sets. A press
    mid-dose: DOSE_END_N falls once, one LVC delay after ARM, and rises once, one LVC delay after
    ARM returns, with no runt on either edge (ARM is an HC08 after ARM_GATE_X). A new dose's set comes
    through two more HC08s and an inverter after ARM, so the reset is always released before a set
    can arrive: the latch never sees both at once."""
    from tests import test_timed_model as TM
    cls = watched(model, ["ARM", "DOSE_END_N"])
    with TM.using(cls):
        b = Bench(graph, ALIGNED_ON, release_phase=0.37)
        b.sim.log.clear()
        b.dose(2, idle_tail=400, **{kind: at})
    log = b.sim.log
    gate, end = edges(log, "ARM"), edges(log, "DOSE_END_N")
    assert [v for _, v in gate] == [False, True], gate
    assert [v for _, v in end] == [False, True], end
    d = b.sim.D["74LVC2G08"]
    assert end[0][0] - gate[0][0] == pytest.approx(d) and end[1][0] - gate[1][0] == pytest.approx(d)
    assert b.sim.D["74LVC2G08"] < b.sim.D["74LS08"]


@pytest.mark.parametrize("model", TIMED_SETS)
def test_a_jam_gives_dose_end_n_one_clean_fall(graph, model):
    from tests import test_timed_model as TM
    cls = watched(model, ["ARM", "DOSE_END_N"])
    with TM.using(cls):
        b = Bench(graph, ALIGNED_ON)
        b.sim.log.clear()
        b.dose(4, stall_at=250, idle_tail=60)
    assert [v for _, v in edges(b.sim.log, "DOSE_END_N")] == [False]
    assert [v for _, v in edges(b.sim.log, "ARM")] == [False]


@pytest.mark.parametrize("model", TIMED_SETS)
def test_a_press_as_a_dose_starts(graph, model):
    """The one place ARM and DOSE_DONE_CLK can move in opposite directions together: a
    press (or a stall) as a dose starts, when the down-counter's load raises DOSE_DONE_CLK. Swept
    over 80 ns either way of the load. DOSE_END_N may rise for a moment, a runt as wide as the
    two edges are apart, but it always ends LOW, and its last fall comes one LVC delay after
    ARM's, while the set it must outlast is withdrawn only after ARM falls (an HC08), then two
    more HC08s and an inverter: so the latch resets and the dose ends at once, with no step -- the
    existing "a dose in flight when ARM falls" row, now ended rather than frozen."""
    from tests import test_timed_model as TM
    cls = watched(model, ["ARM", "DOSE_END_N"])
    for off in range(-80, 81, 8):
        with TM.using(cls):
            b = Bench(graph, ALIGNED_ON)
        b.sim.tick(DOSE_DONE_CLK=False)          # between doses: the borrow is LOW (NOTE9)
        b.sim.log.clear()
        b.sim.tick_timed((80, {"DOSE_DONE_CLK": True}), (80 + off, {"PRIME_RAW": False}))
        assert b.sim.net["DOSE_END_N"] is False and b.sim.net["ARM_GATE_X"] is False
        gate = edges(b.sim.log, "ARM")
        end = edges(b.sim.log, "DOSE_END_N")
        assert [v for _, v in gate] == [False], (off, gate)
        if end:                                   # empty: DOSE_END_N never left LOW
            assert end[-1][1] is False and len(end) == 2, (off, end)
            assert end[-1][0] - gate[-1][0] <= b.sim.D["74LVC2G08"] + 1e-9, (off, gate, end)
