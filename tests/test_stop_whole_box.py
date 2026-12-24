"""Step 9t fix round 1, ruling R-L108: which net should U208 pin 6 (the dose latch's reset) read?

    A   ARM           as built: any stop ends the dose in flight
    B   ARM_GATE_X    as Step 9p had it: a supervisor stop freezes the dose, and the watchdog must end it
Both keep QUEUE_CLR = NOT(ARM). Every case runs on tests/box_sim.py: queue, dose, watchdog and stall latch
together on the placed netlist. B leans on the watchdog to end the dose, and the watchdog does not run in two
places: before the witness goes dark (its clock is gated by DOSE_PULSE), and with the rotor at rest on the
index (Z holds it in load). There B gives a whole dose, or the turns that were left, late. A gives nothing
late anywhere. What B does better: past the first step it asks for PRIME at once, where A sometimes re-arms
and spends one whole uncertified dose first. So A.

An MCU reset is `arm_sw` here: ARM_SW is the MCU's only way into this logic (test_stop_discard.py), and it
stays LOW over 7 s (test_an_mcu_reset_is_a_stop). "long" below is settle(): run until a longer stop could
change nothing, so it stands for every real supervisor stop, the shortest being one frame (over 3.4 s).
"""
import collections
import functools

import pytest

from tests.box_sim import NSUB, BoxSim
from tests.test_stall_hold import rewire
from tests.test_witness_logic import ALIGNED_BEFORE, ALIGNED_ON, CPR, build_graph

KINDS = ["arm_sw", "stall", "prime", "purge", "por"]


@functools.cache
def board(wiring):
    a = build_graph()
    return {"A": a, "B": rewire(a, "U208", "6", "ARM_GATE_X"),
            "9p": rewire(rewire(a, "U208", "6", "ARM_GATE_X"), "U11", "14", "POR")}[wiring]


@functools.cache
def idle_box(wiring, revs=1, idx=ALIGNED_ON, rest=0.0):
    return BoxSim(board(wiring), revs, idx, rest)




def cuts(box, last, every):
    """Forks of one dose at sub-step phases 0.05, 0.3, 0.55, 0.8 of its first two steps, then at 0.3 of every
    `every`-th step."""
    b = box.fork()
    b.request()
    while not b.net("DOSE_ACTIVE"):
        b.sub()
    b.q.at(0.2e6, REWARD_IN=True)                        # 0.14 step in: one more, waiting behind it
    b.q.at(0.3e6, REWARD_IN=False)
    points = [s + f for s in (0, 1) for f in (0.05, 0.3, 0.55, 0.8)] + [
        s + 0.3 for s in range(2, last, every)]
    k0 = b.k
    for at in points:
        while b.k - k0 < at * NSUB:
            b.sub()
        yield at, b.fork()


def stop_and_rearm(b, kind, length):
    """One stop, and what follows it with nothing asked for: (steps given late, gate open, dose ended by
    the end of the stop). `length` in steps, or None for a stop long enough that longer is the same."""
    def wait():
        if length is None or length >= 1:
            b.request()                                  # asked for while stopped
        b.settle() if length is None else b.run(length)
    if kind == "arm_sw":
        b.set(ARM_SW=False)
        b.q.run(1000)
        at_stop = b.given()
        wait()
        ended = not b.net("DOSE_ACTIVE")
        b.set(ARM_SW=True)
    elif kind == "por":
        b.set(POR_RC_RAW=False)
        b.q.run(1000)
        at_stop = b.given()
        b.request()
        b.run(40)
        ended = not b.net("DOSE_ACTIVE")
        b.set(POR_RC_RAW=True)
    elif kind == "stall":
        b.jam_at = b.steps
        for _ in range(260 * NSUB):
            b.sub()
            if not b.net("STALL_N"):
                break
        assert not b.net("STALL_N"), "a jam did not latch the stall"
        at_stop = b.given()
        b.request()
        b.run(5)
        ended = not b.net("DOSE_ACTIVE")
        b.jam_at = None
        press(b, "prime")
    else:
        b.set(**{f"{kind.upper()}_RAW": False})
        b.q.run(1000)
        at_stop = b.given()
        b.request()
        b.run(10)
        ended = not b.net("DOSE_ACTIVE")
        b.set(**{f"{kind.upper()}_RAW": True})
    b.run(1)
    b.settle()
    assert b.q.queued == 0 or wiring_holds(b)
    return b.given() - at_stop, b.net("ARM"), ended


def wiring_holds(b):
    """Step 9p's queue, which keeps its requests: not a wiring under test."""
    return b.q.g.pin_net[("U11", "14")] == "POR"


def press(b, button, hold=10):
    b.set(**{f"{button.upper()}_RAW": False})
    b.run(hold)
    b.set(**{f"{button.upper()}_RAW": True})
    b.settle()


def next_dose(b):
    """One request into a re-armed box: (steps given, certified)."""
    before, was = b.given(), b.net("DOSE_PULSE")
    assert not was
    b.request()
    rose = certified = False
    for _ in range((b.q_revs * 200 + 300) * NSUB):
        b.sub()
        now = b.net("DOSE_PULSE")
        rose |= now
        certified |= rose and not now and b.net("ARM")
        if b.given() > before and not b.net("DOSE_ACTIVE") and (certified or not b.net("STALL_N")):
            break
    return b.given() - before, certified


def sweep(wiring, kind, revs=1, every=1, length=None, idx=ALIGNED_ON, rest=0.0, follow=False):
    """{cut: outcome} over one dose."""
    out = {}
    for at, b in cuts(idle_box(wiring, revs, idx, rest), 200 * revs, every):
        b.q_revs = revs
        given_before = b.given()
        late, open_, ended = stop_and_rearm(b, kind, length)
        r = dict(late=late, open=open_, ended=ended)
        if follow and open_ and not late:
            r["next"], r["certified"] = next_dose(b)
            r["asks"] = not b.net("STALL_N")
        out[at] = r
    return out


# --------------------------------------------------------------------------- the model's own checks

@pytest.mark.parametrize("revs", [1, 2, 4])
def test_the_combined_model_runs_healthy_doses(revs):
    b = idle_box("A", revs).fork()
    b.q_revs = revs
    for _ in range(3):
        steps, certified = next_dose(b)
        assert steps - 200 * revs in (0, 1) and certified and b.net("STALL_N") and b.net("ARM")
        b.settle()


def test_the_combined_model_agrees_with_the_bench_about_a_jam():
    b = idle_box("A").fork()
    b.jam_at = b.steps + 40
    b.request()
    b.run(300)
    assert not b.net("STALL_N") and not b.net("ARM") and not b.net("DOSE_ACTIVE")
    # STALL at 223 on a watchdog that the last crossing loaded, or a step or two either side.
    assert 215 <= b.given() <= 226 or b.given() == 200, b.given()


# --------------------------------------------------------------------------- A, as built

LENGTHS = [None, 0.05, 1, 40, 150, 250]


def check_a(kind, revs, every, length, **kw):
    out = sweep("A", kind, revs, every, length, **kw)
    if length is not None and length < 1:
        del out[0.05]        # the waiting request comes after this dip: a new request, rightly given
    assert all(r["ended"] and r["late"] == 0 for r in out.values()), {
        k: r for k, r in out.items() if r["late"] or not r["ended"]}
    return out


@pytest.mark.parametrize("length", LENGTHS)
def test_a_gives_nothing_late_after_a_supervisor_stop_of_any_length(length):
    check_a("arm_sw", 1, 23, length)


@pytest.mark.parametrize("kind", KINDS[1:])
def test_a_gives_nothing_late_after_any_other_stop(kind):
    check_a(kind, 1, 23, None)


@pytest.mark.slow
@pytest.mark.parametrize("revs", [1, 2, 3, 4])
@pytest.mark.parametrize("kind,length", [("arm_sw", n) for n in LENGTHS] + [(k, None) for k in KINDS[1:]])
def test_a_at_every_step_of_every_preset(kind, length, revs):
    check_a(kind, revs, 1, length)


def check_follow(out, revs):
    """After a long supervisor stop in A: PRIME is asked for at once, or one whole dose later."""
    seen = collections.Counter()
    for at, r in out.items():
        if not r["open"]:
            seen["asks at once"] += 1
        elif r["certified"]:
            seen["the next dose is good"] += 1
            assert at < 2 or at > 200 * revs - 2, (at, r)    # nothing given, or all of it
        else:
            seen["asks one dose later"] += 1
            assert r["next"] - 200 * revs in (0, 1) and r["asks"], (at, r)   # 1: the runt, spec Sec.2.2
    return seen


@pytest.mark.parametrize("idx", [ALIGNED_ON, ALIGNED_BEFORE])
def test_a_asks_for_prime_at_once_or_one_whole_dose_later(idx):
    seen = check_follow(sweep("A", "arm_sw", 1, 11, None, idx=idx, follow=True), 1)
    assert seen["asks at once"] and seen["asks one dose later"], seen


# --------------------------------------------------------------------------- B, and Step 9p

def test_b_gives_a_whole_dose_late():
    """THE REASON FOR A. The stop comes after the dose is latched and before its first step. DOSE_PULSE is
    LOW, so the watchdog has no clock, the dose waits as long as the stop does, and the re-arm runs it."""
    out = sweep("B", "arm_sw", 1, 40, None)
    late = {at: r["late"] for at, r in out.items() if r["late"]}
    assert late and all(at < 1 for at in late) and set(late.values()) <= {200, 201}, late
    assert not sweep("A", "arm_sw", 1, 40, None)[0.05]["late"]


def test_b_gives_the_turns_that_were_left_when_stopped_on_an_index_crossing():
    """The second window. A multi-revolution dose stopped as the rotor crosses the index leaves Z HIGH,
    which holds the watchdog in load for as long as the stop lasts: no stall, and the re-arm resumes."""
    for wiring, expect in (("A", 0), ("B", 200)):
        b = idle_box(wiring, 2).fork()
        b.request()
        while b.given() < 200:
            b.sub()
        while b.pos % CPR:                                # the rotor follows its 200th step
            b.sub()
        b.set(ARM_SW=False)
        b.run(1)
        given = b.given()
        b.settle()
        assert b.net("STALL_N")
        b.set(ARM_SW=True)
        b.run(1)
        b.settle()
        assert abs(b.given() - given - expect) <= 1, (wiring, given, b.given())


def test_b_asks_for_prime_at_once_everywhere_else():
    """B's merit, stated: past the first step and off the index, the watchdog ends the dose inside the stop, and the gate is
    closed at the re-arm. So Step 9p's box already needed PRIME after a supervisor stop in mid-dose."""
    for wiring in ("B", "9p"):
        out = sweep(wiring, "arm_sw", 1, 23, None)
        for at, r in out.items():
            if 1 <= at < 199:
                assert not r["open"] and not r["late"] and r["ended"], (wiring, at, r)


def test_b_gives_the_rest_of_a_dose_late_when_its_rotor_was_slow_to_start():
    """The same window, 96 steps wide: a rotor that has not moved keeps DOSE_PULSE LOW until the forced
    rise. A stop there freezes the dose, and the re-arm gives the rest."""
    for wiring, expect in (("A", False), ("B", True)):
        b = idle_box(wiring).fork()
        b.jam_at = b.steps
        b.request()
        b.run(60)
        assert not b.net("DOSE_PULSE")
        b.set(ARM_SW=False)
        b.run(1)
        given = b.given()
        b.settle()
        b.jam_at = None
        b.set(ARM_SW=True)
        b.run(1)
        b.settle()
        assert (b.given() - given > 100) is expect, (wiring, b.given() - given)


def test_b_resumes_after_a_short_dip_of_arm_sw():
    """Shorter than any real stop (chatter): under the watchdog's allowance B resumes the dose."""
    out = sweep("B", "arm_sw", 1, 40, 1)
    assert sum(r["late"] > 0 for r in out.values()) > len(out) // 2


def test_one_failed_part_the_watchdog():
    """With the stall not reaching the gate (an open at U208 pin 2 that reads HIGH), A still gives nothing
    late. B gives the remainder of every cut dose after the re-arm."""
    for wiring, late in (("A", False), ("B", True)):
        g = rewire(board(wiring), "U208", "2", "RUN_PERMIT")       # the gate no longer sees STALL_N
        for at, b in cuts(BoxSim(g), 200, 60):
            n, _open, ended = stop_and_rearm(b, "arm_sw", None)
            if 2 <= at < 190:
                assert (n > 0) is late and ended is not late, (wiring, at, n)
