"""Step 9p, BL-45: THE STALL HOLD (spec Sec.6.1; gen_juicer_sequencer.py _place_stall_hold()).

A latched stall closes the ARM gate and ends the dose in flight:

    ARM_GATE_X = AND(ARM_PERMIT_PARK, STALL_N)       U208 unit 1, ARM_PERMIT_PARK = RUN_PERMIT AND PARK_N
    DOSE_END_N = AND(DOSE_DONE_CLK, STALL_N)         U208 unit 2, the dose latch's reset (U29 pin 4)

Each claim is checked on the placed netlist and then against a NEGATIVE CONTROL, the same
netlist with the one U208 input that makes the claim tied to +5V instead of STALL_N. A claim
that the control also satisfies is not a claim about the hold, and the control proves the
check can fail:

  * the OLD GATE (U208 pin 2 tied HIGH, ARM_GATE_X = RUN_PERMIT AND PARK_N, as at 9e935a2) lets
    a dose start with a stall latched;
  * the HOLD ALONE (U208 pin 6 tied HIGH, no end-of-dose term) freezes a stalled dose with
    DOSE_ACTIVE HIGH, and the PRIME meant to clear it re-latches the stall on its own park, or
    lets the dose resume unwitnessed. That is why the hold has its second gate.
"""
import copy

import pytest

from tests.test_witness_logic import (ALIGNED_ON, COUNTS_PER_STEP, NSUB, STEPS_PER_REV, Bench,
                                      _driver, build_graph)

HOLD = "U208"


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def tie_high(graph, ref, pin):
    """A copy of `graph` with one input pin moved to +5V: the negative controls."""
    g = copy.deepcopy(graph)
    old = g.pin_net[(ref, pin)]
    g.pin_net[(ref, pin)] = "+5V"
    if hasattr(g, "net_pins"):
        g.net_pins[old] = [rp for rp in g.net_pins[old] if rp != (ref, pin)]
        g.net_pins.setdefault("+5V", []).append((ref, pin))
    return g


def old_gate(graph):
    return tie_high(graph, HOLD, "2")


def hold_only(graph):
    return tie_high(graph, HOLD, "6")


# ------------------------------------------------------------------------------- structure

def test_the_hold_is_one_lvc2g08_on_stall_n(graph):
    assert graph.lib_id[HOLD].split(":", 1)[1] == "74LVC2G08"
    assert _driver(graph, "ARM_GATE_X") == ("74LVC2G08", ["ARM_PERMIT_PARK", "STALL_N"])
    assert _driver(graph, "ARM_PERMIT_PARK") == ("74LS08", ["PARK_N", "RUN_PERMIT"])
    assert _driver(graph, "DOSE_END_N") == ("74LVC2G08", ["DOSE_DONE_CLK", "STALL_N"])
    # The dose latch's reset is DOSE_END_N, not the counter's borrow directly.
    assert _driver(graph, "DOSE_ACTIVE_BAR") == ("74HC00", ["DOSE_ACTIVE", "DOSE_END_N"])
    # DOSE_DONE_CLK's one load is the hold: nothing else can end a dose behind its back.
    loads = [(r, p) for (r, p), n in graph.pin_net.items()
             if n == "DOSE_DONE_CLK" and graph.pin_type[(r, p)] == "input"]
    assert loads == [(HOLD, "5")], loads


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
         "ARM_SW": True, "RUN_PERMIT": True, "PARK_N": True}


def test_dose_start_pos_is_the_gate_and_its_ready_terms(graph):
    part, ins = _driver(graph, "DOSE_START_POS")
    assert part == "74LS08"
    terms = set()
    for n in ins:
        terms |= set(_driver(graph, n)[1])
    assert terms == {"QUEUE_NOT_EMPTY", "RATE_LIMIT_READY", "ARM", "DOSE_ACTIVE_BAR"}, terms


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


@pytest.mark.parametrize("stall_n,done,expect", [
    (True, True, True),      # dosing, no borrow: the latch holds
    (True, False, False),    # the counter's borrow ends the dose, as before
    (False, True, False),    # a stall ends it too (Step 9p)
])
def test_the_dose_latch_reset(graph, stall_n, done, expect):
    assert evaluate(graph, "DOSE_END_N", {"STALL_N": stall_n, "DOSE_DONE_CLK": done}) is expect


def test_negative_control_without_the_second_gate_a_stall_does_not_end_the_dose(graph):
    g = hold_only(graph)
    assert evaluate(g, "DOSE_END_N", {"STALL_N": False, "DOSE_DONE_CLK": True}) is True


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


# ---------------------------------------------------------- a button pressed mid-dose

@pytest.mark.parametrize("kind,at", [("prime_at", 100), ("purge_at", 100), ("prime_at", 250)])
def test_a_button_pressed_mid_dose_abandons_it_and_a_second_prime_recovers(graph, kind, at):
    """A PRIME or PURGE pressed while a dose runs has always latched a stall when its park
    crosses the index with DOSE_ACTIVE HIGH and the watchdog count past 32 (EARLY_N). Before
    Step 9p that dose resumed after the park, unwitnessed, and every later dose went
    unwitnessed until the next PRIME. With the hold the stall ends the dose and closes the
    gate; a second PRIME, with DOSE_ACTIVE now LOW, clears it."""
    b = Bench(graph, ALIGNED_ON)
    _rise, fall, _turned = b.dose(2, idle_tail=60, **{kind: at})
    assert fall is None
    assert b.abandoned_at is not None and abs(b.abandoned_at - at) < 1.0
    assert b.sim.net["ARM_GATE_X"] is False
    b.prime(release_phase=0.5)
    assert b.sim.net["STALL_N"] is True and b.sim.net["ARM_GATE_X"] is True
    b.idle()
    rise, fall, turned = b.dose(1)
    assert rise is not None and fall is not None and abs(turned - 1.0) < 0.05
