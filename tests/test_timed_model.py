"""THE WITNESS STAGE'S P-RING CLAIMS, RUN AGAINST A MODEL THAT HAS GATE DELAYS IN IT.

WHY THIS FILE EXISTS. `tests/test_witness_logic.py`'s `Sim` settles every combinational
output to a fixed point before any latch reads an asynchronous input. For the class of
defect it was written against that is a correctness fix and its docstring says so. For a
circuit whose correctness turns on WHICH OF TWO PATHS OUT OF ONE ENCODER EDGE ARRIVES
FIRST it is the wrong tool, and not because it resolves the race the wrong way: **it
abolishes the race**, so no check written against it can see one, whatever the iteration
order. Fix round 4 shipped "the trip path is the shorter of the two ... and the model
resolves it that way" as an assumption it flagged; it was false (the counter load is on
the RESET side, and the reset wins by 26 ns at datasheet typicals), and 18 of 600 ring
configurations the committed model refused were certified once the delays were put in.

SO THE ZERO-DELAY MODEL IS KEPT FOR WHAT IT IS GOOD AT -- logic, state, the case table --
AND THIS FILE ADDS THE TIMED ONE WHERE THE PROPERTY LIVES. The two are held together by
the equivalence tests below: everything the board is supposed to do identically under both
models is ASSERTED to be identical, so a divergence is a finding about the board rather
than a silent bug in `tests/timedsim.py`. The race-ring claim is then run against the
timed model across SIX delay sets -- datasheet typ, datasheet max (-40 to +85 C) and a
uniform 12 ns stress, each with and without the 74HC74's guaranteed 20 ns minimum
asynchronous pulse width -- and the other timed checks at fewer: datasheet typ alone, or
the models section 6 and the slow under-delivery sweep name. A claim that holds across all
six does not rest on any one part type's datasheet number. It is not free of per-device
timing, though: every set gives a part ONE delay for all of its outputs, so the skew
between two outputs of one package is an axis none of them varies, and Task 9d Step 8e
found that axis -- U42's Q2-to-Q3 skew -- deciding whether a healthy dose certifies. Task
9d found two more things that make "all six" weaker than it reads: until then the
pulse-width filter did nothing, so the three filtered sets re-ran the other three (section
7 tests it now); and under `uniform12` without the filter the placed board refuses a
HEALTHY dose, so a refusal there is not evidence of anything (section 6).

AND ONE AXIS EVERY TEST BUT SECTION 6 HOLDS AT ZERO: encoder-to-clock skew. At zero
skew a one-stage freshness synchroniser refuses every race ring the placed board does, so
section 6 moves the step-clock edge off the encoder edge. When Task 9d deleted a stage from
the generator, section 6 was the only place in the DEFAULT suite where the two boards
behaved differently (the slow 2400-configuration sweep was not run on that board).
"""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import test_witness_logic as W          # noqa: E402
from tests.test_netlist import build_graph          # noqa: E402
from tests.timedsim import (DELAY_MODELS, TICK_GAP_NS, TW_MIN_ASYNC,  # noqa: E402
                            TimedSim)


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def timed(name="typ", skew=0):
    """A `Sim`-shaped class the harness can be pointed at, for one named delay set.
    `skew` is in ns, the time by which every sub-tick's encoder edges lead its other
    inputs (see section 6); 0, the default, is the model every other test here runs."""
    delays, tw = DELAY_MODELS[name]

    class _Timed(TimedSim):
        def __init__(self, g):
            super().__init__(g, W.WITNESS_NETS, delays=delays, tw_min=tw, skew=skew)
            self.initialize()

    _Timed.__name__ = f"TimedSim[{name}]" if not skew else f"TimedSim[{name}, skew={skew}]"
    return _Timed


class using:
    """`with using(model):` swaps the model every `Bench` in `test_witness_logic` builds.
    The harness reads `W.Sim` at construction time, which is what makes one harness able
    to drive two models over one netlist -- and what makes the equivalence below an
    equivalence rather than two different experiments."""

    def __init__(self, model):
        self.model = model

    def __enter__(self):
        self.saved = W.Sim
        W.Sim = self.model

    def __exit__(self, *exc):
        W.Sim = self.saved
        return False


# ---------------------------------------------------------------------------
# 1. THE STRUCTURAL FACT ROUND 4 GOT BACKWARDS, asserted off the netlist so that it
#    cannot be got backwards again.
# ---------------------------------------------------------------------------

def _drivers(graph):
    out = {}
    for (r, p), n in graph.pin_net.items():
        if graph.pin_type[(r, p)] == "output":
            out.setdefault(n, []).append((r, p))
    return out


def _shortest_device_path(graph, drv, start_net, stop_nets, depth=0, seen=()):
    """Fewest devices from a driven net back to any of `stop_nets`, walking inputs."""
    if depth > 9:
        return None
    best = None
    for (ref, pin) in drv.get(start_net, []):
        unit = graph.pin_unit[(ref, pin)]
        for ip in (p for p in graph.comp_pins[ref]
                   if graph.pin_unit[(ref, p)] == unit
                   and graph.pin_type[(ref, p)] == "input"):
            n = graph.pin_net[(ref, ip)]
            if n in stop_nets:
                cand = 1
            elif n in ("+5V", "GND") or n in seen:
                continue
            else:
                sub = _shortest_device_path(graph, drv, n, stop_nets, depth + 1,
                                            seen + (start_net,))
                cand = None if sub is None else sub + 1
            if cand is not None and (best is None or cand < best):
                best = cand
    return best


def test_the_reset_path_is_shorter_than_the_trip_path(graph):
    """THE FACT FIX ROUND 4 ASSERTED THE WRONG WAY ROUND, and the reason its own diagram
    disagreed with its own prose: the diagram counted six devices against four and the
    sentence said "five stages each".

    A backward entry into the index window produces the `Z` edge and the `A`/`B` edge that
    reveals it AT THE SAME INSTANT, because the window is one quadrature count wide and
    both its edges are count boundaries. From that one instant, `IDX_FRESH` is THREE
    devices away (index latch, counter parallel load, the XOR used as an inverter) and
    `STALL_N` is SIX (channel inverter, sampler, collapse NAND, two ORs, the inverting
    NAND, the latch's own ~SD). **The counter load is on the reset side.** No arrangement
    of per-device delays in which the parts are of one logic family makes a six-device
    path beat a three-device one, which is why fix round 5 does not try to shorten the
    trip path -- it moves the reset path into the step clock's domain instead.

    This is asserted off the placed netlist rather than restated, so that an edit which
    changes either depth has to come back and read the fix-round-5 argument."""
    drv = _drivers(graph)
    reset = _shortest_device_path(graph, drv, "IDX_FRESH", {"ENCODER_Z"})
    trip = _shortest_device_path(graph, drv, "STALL_N",
                                 {"ENCODER_A", "ENCODER_B"})
    assert reset is not None and trip is not None, (reset, trip)
    assert reset < trip, (
        f"the reset path (ENCODER_Z -> IDX_FRESH) is {reset} devices deep and the trip "
        f"path (ENCODER_A/B -> STALL_N) is {trip}. Fix round 5's whole argument is that "
        f"the reset is the SHORTER of the two and therefore cannot be out-raced by "
        f"shortening the trip; if that has changed, the synchroniser's justification has "
        f"to be re-derived rather than merely re-run"
    )
    assert reset == 3 and trip == 6, (
        f"the two paths are now {reset} and {trip} devices deep, not 3 and 6. The "
        f"fix-round-5 block in `_place_witness()` quotes both numbers and the nanoseconds "
        f"that go with them; update it from the datasheets rather than editing this test"
    )


def test_the_completion_gate_reads_the_synchronised_freshness_and_the_rise_reads_the_raw(
        graph):
    """The synchroniser is on the FALL and only on the fall. `MOVED`'s `~SD` is still the
    raw `IDX_FRESH`, so the rise of last resort still happens at v = 96 with no added
    latency and spec Sec.2.2's +-1 ms rising-edge guarantee is untouched; the completion
    gate's freshness term is the synchronised one, which is where the race was."""
    drv = _drivers(graph)
    gate = [r for (r, p) in drv["DOSE_PULSE_RESET_N"]]
    assert len(gate) == 1
    ref = gate[0]
    nets = {graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]
            if graph.pin_type[(ref, p)] == "input"}
    assert "IDX_FRESH_SYNC" in nets and "IDX_FRESH" not in nets, (
        f"the completion gate reads {sorted(nets)}; it must read IDX_FRESH_SYNC and not "
        f"the raw IDX_FRESH, which is the whole of fix round 5"
    )
    moved_ref, m = W.dff_unit(graph, "MOVED_N")
    assert graph.pin_net[(moved_ref, m["S"])] == "IDX_FRESH", (
        "MOVED's ~SD must stay on the RAW IDX_FRESH -- it is the rise of last resort and "
        "the rise carries the +-1 ms guarantee"
    )


# ---------------------------------------------------------------------------
# 2. EQUIVALENCE. Everything the two models must agree about, asserted.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rest_offset", [0.0, 2.5, 7.5])
@pytest.mark.parametrize("release_phase", [0.0, 0.37, 0.81])
@pytest.mark.parametrize("purge", [False, True])
def test_the_two_models_agree_on_every_park(graph, purge, release_phase, rest_offset):
    """A park is pure state machine -- a button, a latch, a step train and a crossing --
    so the two models must produce the same number of commanded steps and leave the shaft
    in the same place. If they do not, the timed model is wrong and every measurement
    below is worthless, so this runs first."""
    out = []
    for model in (W.Sim, timed("typ")):
        with using(model):
            bench = W.Bench(graph, W.ALIGNED_ON, park=False, rest_offset=rest_offset)
            parked = bench.prime(release_phase=release_phase, purge=purge)
            out.append((parked, round(bench.shaft, 6), round(bench.park_travel, 6),
                        sorted(bench.park_dirs)))
    assert out[0] == out[1], (
        f"zero-delay park {out[0]} vs timed park {out[1]} at "
        f"purge={purge} release_phase={release_phase} rest_offset={rest_offset}"
    )


@pytest.mark.parametrize("rest_offset", [0.0, 1.0, 3.0])
@pytest.mark.parametrize("idx_start", [W.ALIGNED_ON, W.ALIGNED_BEFORE])
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_the_two_models_agree_on_every_healthy_dose(graph, revolutions, idx_start,
                                                    rest_offset):
    """A healthy dose has no simultaneous encoder edges to race, so the rise, the fall and
    the delivered rotation must be identical to the sub-tick. This is what makes a
    DIVERGENCE anywhere below a statement about the circuit rather than about the model."""
    out = []
    for model in (W.Sim, timed("typ")):
        with using(model):
            bench = W.Bench(graph, idx_start, release_phase=0.37,
                            rest_offset=rest_offset)
            out.append(bench.dose(revolutions, rotor=W.rotor_uniform(revolutions),
                                  idle_tail=260))
    (r0, f0, t0), (r1, f1, t1) = out
    assert (r0, f0) == (r1, f1) and abs(t0 - t1) < 1e-9, (
        f"N={revolutions} idx={idx_start} off={rest_offset}: zero-delay "
        f"{out[0]} vs timed {out[1]}"
    )


@pytest.mark.parametrize("half_period", W.RING_PERIODS_CAUGHT)
def test_the_two_models_agree_on_every_ring_the_zero_delay_model_already_refused(
        graph, half_period):
    """Every half-period in `RING_PERIODS_CAUGHT` is refused by the zero-delay model. Each
    one must also be refused by the timed model: the direction samplers' argument has no
    rate in it, so a rate at which the timed board certified and the zero-delay board did
    not would be a hole the committed sweep cannot see."""
    out = []
    for model in (W.Sim, timed("typ")):
        with using(model):
            out.append(W.certifies_a_ring(graph, half_period, amplitude=8.0))
    assert out == [False, False], (
        f"half-period {half_period}: zero-delay certified={out[0]}, timed certified="
        f"{out[1]}"
    )


# ---------------------------------------------------------------------------
# 3. THE CLAIM THE RACE WAS ABOUT, under every delay model.
# ---------------------------------------------------------------------------

# The residual fix round 4 left and could not measure: a ring confined inside two adjacent
# counts straddling the index window's edge, at N = 1, whose FIRST backward boundary
# crossing of the whole dose is also the crossing that would certify it. Reachability, so
# the severity is legible: the rotor must rest within roughly a quarter-count above the
# window's upper edge, which is about one assembly in thirty.
RACE_HALF_PERIODS = [196, 200, 205, 210, 215, 220]
RACE_AMPLITUDES = [0.3, 0.5, 0.8]
RACE_OFFSETS = [1.0, 1.25]


@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_p_ring_the_race_ring_is_refused_under_every_delay_model(graph, model_name):
    """THE CRITICAL FIX ROUND 5 CLOSES, MEASURED RATHER THAN ARGUED.

    Before the freshness synchroniser these configurations were refused by the committed
    zero-delay model and CERTIFIED by the timed one, in every delay set: the reset arrives
    at the completion gate 26 ns (typ) to 84 ns (max) before the reverse trip does, the
    gate emits a LOW glitch of that width onto `DOSE_PULSE`'s `~RD`, and the 74HC74's
    guaranteed minimum ~RD pulse width is 20 ns. The rotor had turned 0.0001 to 0.0006
    revolutions and the line fell inside `T_fault`, so spec Sec.2.2 scores it as a
    delivered dose -- and the board then reads STALL and DOSE_PULSE LOW together: it counts
    the phantom dose and faults on the next one.

    Six delay models, because a fix whose justification is "26 ns beats 24 ns" is not a
    fix. The synchroniser's margin is one step-clock period against tens of nanoseconds,
    so the same result has to come out of typ, of max, and of a uniform 12 ns in which
    per-device numbers carry no information at all.

    WHAT THIS TEST CANNOT SEE: it runs at zero encoder-to-clock skew, and at zero skew a
    ONE-stage synchroniser refuses all of these rings too, at typ and at max (section 6
    pins that). It shows the race is closed; it does not show why the second stage is
    needed. Section 6 does.

    THE REFUSAL IS NOT ALLOWED TO BE FREE. Under every model but `uniform12` the placed
    board must first certify a healthy N = 1 dose (asserted), so a model under which it
    refuses everything fails here rather than passing. Task 9d made `typ+tw` distinct from
    `typ` for the first time, and this is the only healthy-dose control it has.
    `uniform12` is the exception, and the refusal under it shows nothing at all: the
    placed board refuses a healthy dose too under that model, which
    `test_skew_uniform12_refuses_a_healthy_dose_so_it_is_left_out` pins, saying what to do
    when it changes."""
    model = timed(model_name)
    if model_name != "uniform12":
        healthy = healthy_dose(graph, model)
        assert healthy[1] is not None, (
            f"delay model {model_name!r}: the placed board refused a HEALTHY N = 1 dose "
            f"({healthy}), so its refusal of the race rings below would be free"
        )
    certified = []
    for half in RACE_HALF_PERIODS:
        for amp in RACE_AMPLITUDES:
            for off in RACE_OFFSETS:
                with using(model):
                    bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37,
                                    rest_offset=off)
                    _r, fall, turned = bench.dose(
                        1, rotor=W.rotor_ringing(1, 1, amp, 2 * half), idle_tail=320)
                if fall is not None:
                    certified.append((half, amp, off, round(turned, 6)))
    assert not certified, (
        f"delay model {model_name!r}: {len(certified)} of "
        f"{len(RACE_HALF_PERIODS) * len(RACE_AMPLITUDES) * len(RACE_OFFSETS)} race-ring "
        f"configurations were CERTIFIED, having turned this many revolutions: "
        f"{certified[:6]}"
    )


def test_negative_control_without_the_freshness_synchroniser_the_race_certifies(graph):
    """THE NEGATIVE CONTROL FOR FIX ROUND 5, and it is the round-4 board exactly: put the
    completion gate's freshness term back on the RAW `IDX_FRESH` and the reset beats the
    reverse trip to `DOSE_PULSE`'s `~RD` again.

    It must fail under the timed model and it must PASS under the zero-delay one -- which
    is the second half of the point and is asserted here rather than remembered: the
    zero-delay model cannot distinguish the two boards at all, so a suite built only on it
    would have gone green on either."""
    ref, pins = W.gate_pins(graph, "DOSE_PULSE_RESET_N")
    target = [p for p in pins if graph.pin_net[(ref, p)] == "IDX_FRESH_SYNC"]
    assert len(target) == 1, (
        f"expected exactly one IDX_FRESH_SYNC input on the completion gate, found "
        f"{target}"
    )
    unsynced = W.rewired(graph, {(ref, target[0]): "IDX_FRESH"})

    def certified(board, model):
        out = []
        for half in RACE_HALF_PERIODS:
            with using(model):
                bench = W.Bench(board, W.ALIGNED_ON, release_phase=0.37, rest_offset=1.0)
                _r, fall, _t = bench.dose(1, rotor=W.rotor_ringing(1, 1, 0.5, 2 * half),
                                          idle_tail=320)
            out.append(fall is not None)
        return out

    timed_unsynced = certified(unsynced, timed("typ"))
    assert any(timed_unsynced), (
        "with the freshness synchroniser removed the TIMED model refused every race ring "
        "as well, so this control is not exercising the race it names. Do not delete it "
        "to make it pass -- find out why the trip is now winning"
    )
    assert not any(certified(graph, timed("typ"))), (
        "the placed board certified a race ring under the timed model"
    )
    zero_unsynced = certified(unsynced, W.Sim)
    assert not any(zero_unsynced), (
        "the ZERO-DELAY model distinguished the board with the synchroniser from the "
        "board without it. It is not supposed to be able to: it settles every gate before "
        "any latch reads an asynchronous input, so it has no transient to see. If this "
        "starts failing, `Sim` has changed and the argument for keeping two models has to "
        "be re-read"
    )


def test_negative_control_the_synchroniser_alone_is_not_what_refuses_the_ring(graph):
    """THE MASKING CHECK, which the control above is worthless without. The synchroniser
    delays the fall; it does not decide anything. If it were ALSO what refuses these
    rings, the control above would be measuring the wrong mechanism -- so: disable the
    four direction samplers and leave the synchroniser in place, and the race rings must
    come back. They do, which says the refusal is the samplers' and the synchroniser only
    stops the reset from out-racing them."""
    blind = W.without_samplers(graph, *W.ALL_SAMPLERS)
    certified = []
    for half in RACE_HALF_PERIODS:
        with using(timed("typ")):
            bench = W.Bench(blind, W.ALIGNED_ON, release_phase=0.37, rest_offset=1.0)
            _r, fall, turned = bench.dose(1, rotor=W.rotor_ringing(1, 1, 0.5, 2 * half),
                                          idle_tail=320)
        if fall is not None:
            certified.append((half, round(turned, 6)))
    assert certified, (
        "with all four direction samplers switched off, the timed model still refused "
        "every race ring -- so something OTHER than the samplers is doing the refusing "
        "and fix round 5's negative control is masked. Find out what before trusting it"
    )


# ---------------------------------------------------------------------------
# 4. THE FULL UNDER-DELIVERY SWEEP, under the timed model.
# ---------------------------------------------------------------------------

@pytest.mark.slow  # 2400-config sweep; ~33 min. See pyproject "slow" marker.
@pytest.mark.parametrize("model_name", ["typ", "max"])
def test_the_under_delivery_bound_is_zero_under_the_timed_model_too(graph, model_name):
    """THE SAME 2400-CONFIGURATION SWEEP `test_witness_logic` runs, run against a model
    that has gate delays in it. Not a sweep that resembles it -- the same function, called
    from the other file, because round 4's headline "0.0000% over 2736 configurations" was
    produced by a model that could not represent the defect round 5 found, and a second
    sweep written from a description of the first would have inherited the same blind spot.

    Run at datasheet typ and at the -40 to +85 C maxima. The uniform-12 ns stress is not
    run here: it is a PATH-DEPTH probe, and the depth argument is exercised where it
    matters, on the race rings above."""
    with using(timed(model_name)):
        runs, offsets, worst, worst_case, blind = W.under_delivery_sweep(graph)
    W._assert_under_delivery(runs, offsets, worst, worst_case, blind)


# ---------------------------------------------------------------------------
# 5. THE COMMITTED ASSERTIONS THAT INVERTED UNDER DELAYS, re-run where they live.
#    Each of these passed on the zero-delay model and failed on the timed one before
#    the synchroniser. They are here rather than converted in place because the
#    zero-delay versions are still worth running: two models, one netlist.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rest_offset", [0.0, 1.0, 2.5, 6.0])
@pytest.mark.parametrize("amplitude", [0.5, 1.0, 2.0, 8.0])
def test_p_ring_the_amplitude_axis_holds_under_the_timed_model(graph, amplitude,
                                                               rest_offset):
    """`test_p_ring_the_closure_does_not_depend_on_the_rings_amplitude`, timed. The
    `[rest_offset=1.0, amplitude=0.5]` cell of that test is one of the four committed
    assertions that inverted once the delays were in: the argument has no amplitude in it,
    and neither does the result, but the *reset* beat the trip at amplitudes small enough
    that the certifying crossing was also the dose's first backward boundary crossing."""
    with using(timed("typ")):
        certified = W.certifies_a_ring(graph, 210, amplitude=amplitude,
                                       rest_offset=rest_offset)
    assert not certified, (
        f"a ring of ±{amplitude} quadrature counts at rest offset {rest_offset} was "
        f"certified under the timed model having turned nothing"
    )


def test_the_four_sampler_decode_leaks_at_no_alignment_under_the_timed_model(graph):
    """The `x4` cell of `test_the_cheaper_direction_decodes_all_leave_a_hole`, timed.
    Under the timed model on the round-4 board that cell leaked at three of the four index
    alignments — the cost argument for the three packages was sound and the property they
    bought was not being delivered. Only the `x4` row is re-run here: the cheaper decodes'
    holes are an argument about which quadrature boundary the index sits on, which no gate
    delay touches, and re-measuring them costs minutes."""
    offsets, amplitudes, halves = [0.5, 1.0, 2.0], [0.5, 2.0], [200, 210]
    for idx_mod_4 in (0, 1, 2, 3):
        idx_start = (W.CPR + idx_mod_4) % W.CPR
        with using(timed("typ")):
            hits = [(o, a, h) for o in offsets for a in amplitudes for h in halves
                    if W.certifies_a_ring(graph, h, amplitude=a, rest_offset=o,
                                          idx_start=idx_start)]
        assert hits == [], (
            f"under the timed model the placed four-sampler decode certified {len(hits)} "
            f"rings at index alignment {idx_mod_4} (mod 4): {hits[:6]}"
        )


@pytest.mark.parametrize("rest_offset", [0.0, 1.0, 2.0])
def test_arming_the_samplers_on_dose_active_still_separates_under_the_timed_model(
        graph, rest_offset):
    """`test_negative_control_arming_the_samplers_on_dose_active_misses_the_tail`, timed.
    Its PLACED-BOARD half — "the placed board refuses the same ring" — is the third of the
    four assertions that inverted: the broken board and the placed board both certified,
    so the control proved nothing about the arming term. It has to hold under both models
    or the arming term's justification rests on a model that cannot see the failure."""
    ref, pins = W.gate_pins(graph, "REV_ARM")
    broken = W.rewired(graph, {(ref, p): "DOSE_ACTIVE" for p in pins})
    with using(timed("typ")):
        blind = [h for h in (200, 210, 220)
                 if W.certifies_a_ring(broken, h, amplitude=0.5, rest_offset=rest_offset)]
        placed = [h for h in (200, 210, 220)
                  if W.certifies_a_ring(graph, h, amplitude=0.5, rest_offset=rest_offset)]
    if rest_offset == 1.0:
        assert blind, (
            "under the timed model, arming on DOSE_ACTIVE alone no longer lets a ring "
            "through, so this control no longer shows why the arm is DOSE_PULSE"
        )
    assert placed == [], (
        f"the placed board certified {placed} under the timed model at rest offset "
        f"{rest_offset}, so the arming term is not what separates the two boards"
    )


# ---------------------------------------------------------------------------
# 6. ENCODER-TO-CLOCK SKEW: the one axis on which a one-stage freshness synchroniser and
#    the placed two-stage one behave differently -- and the axis every test above holds
#    at zero.
#
#    `TimedSim.tick()` applies every input of a sub-tick at t = 0 unless it is given a
#    `skew`, so an encoder edge and the step-clock edge that shares its sub-tick are
#    EXACTLY simultaneous. At that one clock phase a single flip-flop on `IDX_FRESH`
#    already refuses every race ring: `WD_CLK` reaches it before the reset path has moved
#    `IDX_FRESH`, it takes the old value, and the new one waits a whole step-clock
#    period. So the race-ring refusals above hold on the board fix round 5 rejected as
#    well (`test_skew_at_zero_skew_the_suite_cannot_tell_one_stage_from_two` pins it),
#    and a round that deleted the second stage could run them green. On the board the
#    encoder knows nothing of the step clock, so every phase between the two happens.
#    These tests move the clock edge off the encoder edge.
#
#    Four delay models: datasheet typ and max, and -- since Task 9d made `tw_min` work --
#    `max+tw` and `uniform12+tw`, each with its own measured window. Not `typ+tw`: one
#    stage leaves at most 26 - 17 = 9 ns of glitch at typ (spec Sec.6.1), far under the
#    filter's 20, and swept from 30 to 60 ns in 1 ns steps (the span holding typ's window)
#    the one-stage board under `typ+tw` certifies none of the race grid, so there is no
#    skew at which this guard could bite. And not `uniform12`, because under it the
#    placed board refuses a HEALTHY dose too, so its refusal of a race ring there is not
#    evidence of anything -- `test_skew_uniform12_refuses_a_healthy_dose_so_it_is_left_out`
#    pins that, and says what to do when it stops being true.
# ---------------------------------------------------------------------------

# Per delay model, a skew (ns, encoder edge AHEAD of the clock edge) that lands the
# `WD_CLK` edge INSIDE the race: after the reset path has raised `IDX_FRESH`, before the
# trip has latched `STALL`. From tests/timedsim.py's own tables, with `WD_CLK` two 74HC00
# behind `STEP_CLK` in the tail: the first stage sees the new `IDX_FRESH` once
# skew + 2*tPD(74HC00) reaches the reset path (56 ns typ, 129 ns max), and passes it on
# before `STALL_N` falls while skew + 2*tPD(74HC00) + tCP is short of the trip path (82 ns
# typ, 213 ns max). That is 38-46 ns at typ and 83-122 ns at max. The filtered windows are
# MEASURED rather than derived, on the one-stage board in 1 ns steps: the filter narrows
# each to the phases whose glitch is at least 20 ns, which leaves 83-103 ns under `max+tw`
# and 13-36 ns under `uniform12+tw`, with the same 15 configurations certified throughout.
# Each value below is the middle of its window, not its edge.
SKEW_INSIDE_THE_RACE = {"typ": 42, "max": 103, "max+tw": 93, "uniform12+tw": 25}

# The span the placed board is swept across. Every window above lies inside it, and the
# 10 ns steps put at least one point inside each.
SKEW_SWEEP = list(range(-60, 201, 10))

# How many of the race grid's 36 configurations the board with NO synchroniser -- the
# round-4 board, completion gate on the raw `IDX_FRESH` -- certifies at zero skew. Pinned
# because spec Sec.6.1 and `_place_witness()` quote it; if it moves, they move with it.
ROUND4_RACE_CERTIFIED = 15


def _freshness_input(graph):
    """(ref, pin): the completion gate's freshness input, which the placed board wires to
    the second synchroniser stage."""
    ref, pins = W.gate_pins(graph, "DOSE_PULSE_RESET_N")
    target = [p for p in pins if graph.pin_net[(ref, p)] == "IDX_FRESH_SYNC"]
    assert len(target) == 1, (
        f"expected exactly one IDX_FRESH_SYNC input on the completion gate, found {target}"
    )
    return ref, target[0]


def one_stage(graph):
    """THE ONE-STAGE BOARD: the placed board with the completion gate's freshness input
    moved from the second stage's output (`IDX_FRESH_SYNC`) to the first's
    (`IDX_FRESH_S1`). Both flip-flops stay placed; only what the gate reads moves.

    It first checks the placed board HAS two stages in series, because rewiring the gate
    to a net nothing drives would leave its input floating LOW and make every control
    below refuse for the wrong reason."""
    drivers = [(r, p) for (r, p), n in graph.pin_net.items()
               if n == "IDX_FRESH_S1" and graph.pin_type[(r, p)] == "output"]
    assert drivers, (
        "nothing drives IDX_FRESH_S1, so the placed board has no first synchroniser stage "
        "feeding a second. If a stage was deleted this is the board fix round 5 rejected "
        "-- see spec Sec.6.1 and `_place_witness()` before going further"
    )
    s1_ref, s1 = W.dff_unit(graph, "IDX_FRESH_S1")
    s2_ref, s2 = W.dff_unit(graph, "IDX_FRESH_SYNC")
    assert (graph.pin_net[(s1_ref, s1["D"])], graph.pin_net[(s2_ref, s2["D"])]) == (
        "IDX_FRESH", "IDX_FRESH_S1"), (
        "the synchroniser is not IDX_FRESH -> IDX_FRESH_S1 -> IDX_FRESH_SYNC any more"
    )
    return W.rewired(graph, {_freshness_input(graph): "IDX_FRESH_S1"})


def no_synchroniser(graph):
    """The round-4 board: the completion gate on the raw `IDX_FRESH`."""
    return W.rewired(graph, {_freshness_input(graph): "IDX_FRESH"})


def race_rings_certified(board, model):
    """Every configuration of section 3's race grid that `board` certifies under `model`,
    as (half-period, amplitude, rest offset, fall, revolutions turned)."""
    out = []
    for half in RACE_HALF_PERIODS:
        for amp in RACE_AMPLITUDES:
            for off in RACE_OFFSETS:
                with using(model):
                    bench = W.Bench(board, W.ALIGNED_ON, release_phase=0.37,
                                    rest_offset=off)
                    _r, fall, turned = bench.dose(
                        1, rotor=W.rotor_ringing(1, 1, amp, 2 * half), idle_tail=320)
                if fall is not None:
                    out.append((half, amp, off, fall, round(turned, 6)))
    return out


def healthy_dose(board, model, idx_start=W.ALIGNED_ON):
    """(rise, fall, turned) of one healthy N = 1 dose: what a refusal is measured
    against, so that a skew which refused everything could not pass for free."""
    with using(model):
        bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=1.0)
        return bench.dose(1, rotor=W.rotor_uniform(1), idle_tail=260)


@pytest.mark.parametrize("model_name", sorted(SKEW_INSIDE_THE_RACE))
def test_skew_at_zero_skew_the_suite_cannot_tell_one_stage_from_two(graph, model_name):
    """THE BLIND SPOT, PINNED SO IT CANNOT CLOSE OR WIDEN UNNOTICED. At zero skew -- the
    only clock phase any test above runs at -- the one-stage board certifies none of the
    race grid, exactly as the placed board does in
    `test_p_ring_the_race_ring_is_refused_under_every_delay_model`. The board with no
    synchroniser at all certifies `ROUND4_RACE_CERTIFIED` of the 36 under the same
    model: the committed negative control's result, reproduced on the full grid.

    The refusal is not allowed to be free: the one-stage board certifies a healthy dose
    under the same model at the same skew, so "certifies none of the race grid" means it
    told a ring from a dose rather than refusing everything.

    If the first assertion fails, zero skew can now tell one stage from two and the
    reason has to be found before the skew tests below are trusted or thinned. If the
    third does, the grid or the delays have moved, and so have the figures spec Sec.6.1
    and `_place_witness()` quote."""
    one = race_rings_certified(one_stage(graph), timed(model_name))
    assert one == [], (
        f"{model_name}: at zero skew the ONE-STAGE board certified {len(one)} race rings: "
        f"{one[:6]}. Every other timed test runs at zero skew, and they were written "
        f"knowing that one stage passes them; find out what changed before trusting any"
    )
    healthy = healthy_dose(one_stage(graph), timed(model_name))
    assert healthy[1] is not None, (
        f"{model_name}: at zero skew the one-stage board refused a HEALTHY dose too "
        f"({healthy}), so its refusal of the race grid above is not evidence of anything"
    )
    unsynced = race_rings_certified(no_synchroniser(graph), timed(model_name))
    assert len(unsynced) == ROUND4_RACE_CERTIFIED, (
        f"{model_name}: the board with no synchroniser certified {len(unsynced)} of "
        f"{len(RACE_HALF_PERIODS) * len(RACE_AMPLITUDES) * len(RACE_OFFSETS)} race rings "
        f"at zero skew, not {ROUND4_RACE_CERTIFIED}: {unsynced}"
    )


@pytest.mark.parametrize("model_name, refused", [
    pytest.param("uniform12", True, id="uniform12"),
    pytest.param("uniform12+tw", False, id="uniform12+tw"),
])
def test_skew_uniform12_refuses_a_healthy_dose_so_it_is_left_out(graph, model_name, refused):
    """WHY THIS SECTION DOES NOT RUN `uniform12`, pinned rather than remembered. Under it the
    placed board refuses a healthy N = 1 dose at zero skew, so it refuses race rings for
    free and a refusal under it says nothing about the synchroniser. It latches `STALL`
    without any reverse (asserted below), at the honest index crossing: the counter
    reload drops `WD_HI` Q2 and Q3 together (Q1 stays HIGH), and `V_LT_192` (an SN74HC20)
    rising and `V_GE_32` (an SN74HC32) falling both feed `EARLY_N`. In tests/timedsim.py's
    tables those two gates are 14 and 10 ns at typ, 28 and 25 ns at max -- the OR first,
    so `EARLY_N` never moves -- and 12 and 12 ns under uniform12, a tie the transport model
    turns into a zero-width LOW pulse on `EARLY_N`. Three gates later it reaches the
    `STALL` latch's ~SD (U32 pin 10) still zero-width, and sets it.

    UNDER `uniform12+tw` THE SAME DOSE CERTIFIES, and the pair is a measurement: the two
    models differ only by the 74HC74 pulse-width filter, which ignores that zero-width
    pulse. Until Task 9d the filter did nothing and this test asserted a refusal under
    `uniform12+tw` as well -- that half was measuring the broken filter, not the board --
    so `uniform12+tw` is now in `SKEW_INSIDE_THE_RACE` instead. Neither half says how
    silicon orders the two gates, and the plan's Task 9d Step 8e records that no
    datasheet does either.

    If the `uniform12` half fails, it has become a model under which a healthy dose
    certifies. Add it to `SKEW_INSIDE_THE_RACE`, at the middle of its window (13-48 ns,
    measured on the one-stage board in 1 ns steps), rather than deleting this test. If the
    `uniform12+tw` half fails, a pulse the filter should ignore is setting `STALL`, or the
    board is refusing for some other reason, and section 6's `uniform12+tw` cases are
    suspect until it is found."""
    with using(timed(model_name)):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=1.0)
        rise, fall, turned = bench.dose(1, rotor=W.rotor_uniform(1), idle_tail=260)
    stall, rev = bench.sim.net["STALL"], bench.sim.net["REVERSED"]
    if refused:
        assert fall is None and stall and not rev, (
            f"{model_name}: the healthy dose gave ({rise}, {fall}, {turned}) with STALL="
            f"{stall} REVERSED={rev}. If it certified, this model is no longer vacuous "
            f"here and section 6 should run it; if it was refused some other way, the "
            f"explanation above is stale"
        )
    else:
        assert fall is not None and not stall and not rev, (
            f"{model_name}: the healthy dose gave ({rise}, {fall}, {turned}) with STALL="
            f"{stall} REVERSED={rev}; with the pulse-width filter working it certifies"
        )


@pytest.mark.parametrize("model_name", sorted(SKEW_INSIDE_THE_RACE))
def test_skew_one_stage_certifies_the_race_rings_the_placed_board_refuses(graph,
                                                                          model_name):
    """THE REGRESSION GUARD FOR THE SECOND STAGE: the test that fails if a round deletes
    it. With the encoder edge `SKEW_INSIDE_THE_RACE[model]` ns ahead of the clock edge,
    `WD_CLK` reaches the first stage after the reset path has raised `IDX_FRESH` and
    before the trip has latched `STALL`. The first stage passes the reset through one
    clock-to-Q later and the race is back: the one-stage board certifies exactly what
    the board with no synchroniser certifies -- the same configurations, falling at the
    same commanded step, having turned the same fraction of a revolution. The placed
    board's second stage samples the first stage's output from BEFORE that edge, so it
    cannot rise until the next one, a step-clock period later, and it refuses them all.

    The placed board is asserted FIRST, so that a board with a stage deleted fails on
    what it does rather than on the shape `one_stage()` checks for. The refusal is not
    allowed to be free: at the same skew the placed board certifies a healthy dose exactly
    as it does at zero skew. And the control is not allowed to be vacuous: the one-stage
    board, at the same skew, certifies."""
    skew = SKEW_INSIDE_THE_RACE[model_name]
    placed = race_rings_certified(graph, timed(model_name, skew))
    assert placed == [], (
        f"{model_name}: with the encoder {skew} ns ahead of the clock the PLACED board "
        f"certified {len(placed)} race rings: {placed[:6]}. The second synchroniser stage "
        f"is not doing what spec Sec.6.1 says it does -- if it has been deleted, this is "
        f"the Critical fix round 5 closed, back"
    )
    at_skew, at_zero = (healthy_dose(graph, timed(model_name, skew)),
                        healthy_dose(graph, timed(model_name)))
    assert at_skew == at_zero and at_skew[1] is not None, (
        f"{model_name}: a healthy dose gave {at_skew} at {skew} ns of skew and {at_zero} "
        f"at zero, so the placed board's refusal above may be the skew refusing "
        f"everything rather than the second stage refusing the race"
    )
    reference = race_rings_certified(no_synchroniser(graph), timed(model_name))
    assert len(reference) == ROUND4_RACE_CERTIFIED, (
        f"{model_name}: the board with no synchroniser certified {len(reference)} race "
        f"rings at zero skew, not {ROUND4_RACE_CERTIFIED}, so the reference this control "
        f"is compared with has moved"
    )
    one = race_rings_certified(one_stage(graph), timed(model_name, skew))
    assert one, (
        f"{model_name}: with the encoder {skew} ns ahead of the clock the ONE-STAGE "
        f"board refused every race ring, so this control no longer reaches the race and "
        f"nothing in the suite can tell one synchroniser stage from two. Re-measure the "
        f"window (sweep the skew on the one-stage board) and move SKEW_INSIDE_THE_RACE "
        f"into it; do not delete this test to make it pass"
    )
    assert one == reference, (
        f"{model_name}, skew {skew} ns: the one-stage board certified {len(one)} race "
        f"rings and the board with no synchroniser {len(reference)}: {one} vs "
        f"{reference}. The guard still bites, but spec Sec.6.1 and `_place_witness()` "
        f"say the two sets are the same, so re-measure and correct them"
    )


@pytest.mark.slow  # 108 cases; at 54 (two models) 5:01 serial, 262 s CPU, 2026-11-06
@pytest.mark.parametrize("skew", SKEW_SWEEP)
@pytest.mark.parametrize("model_name", sorted(SKEW_INSIDE_THE_RACE))
def test_skew_the_placed_board_refuses_the_race_at_every_skew(graph, model_name, skew):
    """THE SWEEP: the placed board refuses the whole race grid at every skew from -60 ns
    (clock edge first) to +200 ns (encoder edge first), in 10 ns steps that put at least
    one point inside every model's one-stage window, and certifies a healthy dose at
    every one of them exactly as it does at zero skew -- at both index alignments, so
    the refusal cannot be the skew refusing everything."""
    placed = race_rings_certified(graph, timed(model_name, skew))
    assert placed == [], (
        f"{model_name}, skew {skew} ns: the placed board certified {len(placed)} race "
        f"rings: {placed[:6]}"
    )
    for idx_start in (W.ALIGNED_ON, W.ALIGNED_BEFORE):
        at_skew = healthy_dose(graph, timed(model_name, skew), idx_start)
        at_zero = healthy_dose(graph, timed(model_name), idx_start)
        assert at_skew == at_zero and at_skew[1] is not None, (
            f"{model_name}, skew {skew} ns, idx_start {idx_start}: a healthy dose gave "
            f"{at_skew}, and {at_zero} at zero skew"
        )


# ---------------------------------------------------------------------------
# 7. THE MODEL'S OWN 74HC74 PULSE-WIDTH FILTER, ON ONE FLIP-FLOP.
#
#    Three of the six delay models differ from the other three only by `tw_min`, which
#    says a 74HC74 ignores an asynchronous pulse narrower than its guaranteed 20 ns. Until
#    Task 9d it did nothing: it withdrew the pending change from a table the event loop
#    never read, so with `tw_min = 20` a 0 ns or a 5 ns `~RD` glitch cleared the flip-flop
#    in every model, and each `+tw` model re-ran its partner. Every glitch the committed
#    race checks produced was wider than 20 ns, so none of their results moved when it was
#    fixed -- which is why nothing caught it. These tests put a pulse of a chosen width on
#    one flip-flop on a netlist of its own, so the filter is checked on the part rather
#    than through the circuit.
# ---------------------------------------------------------------------------

_FF_PINS = {"1": "RD_N", "2": "D", "3": "CLK", "4": "SD_N", "5": "DOSE_PULSE", "6": "QN"}


def one_flip_flop(model_name):
    """A `TimedSim` of one 74HC74 (unit 1) and nothing else, ~SD and ~RD released. Its Q
    is called `DOSE_PULSE` only because `tick()` returns that net."""
    graph = SimpleNamespace(comp_pins={"U1": list(_FF_PINS)},
                            pin_net={("U1", p): n for p, n in _FF_PINS.items()},
                            lib_id={"U1": "74xx:74HC74"})
    delays, tw = DELAY_MODELS[model_name]
    sim = TimedSim(graph, set(_FF_PINS.values()), delays=delays, tw_min=tw)
    sim.initialize()
    sim.tick(RD_N=True, SD_N=True, D=False, CLK=False)
    return sim


def q_after_a_pulse(model_name, net, width, start):
    """Q after a `width` ns LOW pulse on `net` ('RD_N' or 'SD_N'), applied inside one
    tick, to a flip-flop first put into Q = `start` by a long pulse on the other input."""
    sim = one_flip_flop(model_name)
    other = "SD_N" if start else "RD_N"
    sim.tick(**{other: False})
    sim.tick(**{other: True})
    assert sim.net["DOSE_PULSE"] is start
    sim.tick_timed((0, {net: False}), (width, {net: True}))
    return sim.net["DOSE_PULSE"]


@pytest.mark.parametrize("table", ["typ", "max", "uniform12"])
@pytest.mark.parametrize("net, arc", [("RD_N", "FF_RD"), ("SD_N", "FF_SD")])
def test_tw_min_a_5_ns_asynchronous_glitch_does_not_move_a_74hc74(table, net, arc):
    """THE REQUIREMENT: with `tw_min = 20`, a 5 ns glitch on `~RD` does not clear a 74HC74,
    and one on `~SD` does not set it.

    Three controls keep it from passing for free. Without `tw_min` the same 5 ns glitch
    DOES move the flip-flop, so the glitch reaches the part. A pulse exactly `tw_min` wide
    still moves it, so the filter is not swallowing what the part must answer. And where
    the arc's own delay is shorter than `tw_min` (typ 18/19 ns, uniform12 12 ns), a pulse
    between the two is still ignored: a filter that decided when the output was due to
    change, rather than waiting `tw_min`, would let it through."""
    start = net == "RD_N"           # ~RD can only clear a Q that is HIGH, ~SD set a LOW one
    assert q_after_a_pulse(table + "+tw", net, 5, start) is start, (
        f"{table}+tw: a 5 ns LOW on {net} moved the flip-flop although tw_min is "
        f"{TW_MIN_ASYNC} ns -- the filter is not filtering"
    )
    assert q_after_a_pulse(table, net, 5, start) is (not start), (
        f"{table}: without tw_min a 5 ns LOW on {net} did NOT move the flip-flop, so the "
        f"transport model is no longer passing narrow pulses and the check above is free"
    )
    assert q_after_a_pulse(table + "+tw", net, TW_MIN_ASYNC, start) is (not start), (
        f"{table}+tw: a LOW on {net} exactly tw_min = {TW_MIN_ASYNC} ns wide did not move "
        f"the flip-flop, which the datasheet requires it to"
    )
    tpd = DELAY_MODELS[table][0][arc]
    if tpd < TW_MIN_ASYNC:
        between = (tpd + TW_MIN_ASYNC) / 2
        assert q_after_a_pulse(table + "+tw", net, between, start) is start, (
            f"{table}+tw: a {between} ns LOW on {net} -- wider than the {tpd} ns arc, "
            f"narrower than tw_min -- moved the flip-flop"
        )


def test_tw_min_a_narrow_set_while_reset_is_held_leaves_no_trace():
    """The release of one asynchronous input while the other is still LOW. Unfiltered, a
    5 ns `~SD` glitch during a held `~RD` passes through the both-LOW row (Q and Q-bar both
    HIGH) and back; filtered it must not move either output at all. Before Task 9d the
    width was looked at only once BOTH inputs had been released, so this case never was."""
    def through_the_glitch(model_name):
        sim = one_flip_flop(model_name)
        sim.tick(RD_N=False)
        assert (sim.net["DOSE_PULSE"], sim.net["QN"]) == (False, True)
        states, drive = [], sim.drive_ff_outputs

        def spy(ref, u, t):
            states.append(sim.ff[(ref, u)])
            return drive(ref, u, t)

        sim.drive_ff_outputs = spy
        sim.tick_timed((0, {"SD_N": False}), (5, {"SD_N": True}))
        return states, (sim.net["DOSE_PULSE"], sim.net["QN"])

    states, outputs = through_the_glitch("typ+tw")
    assert states == [] and outputs == (False, True), (
        f"a 5 ns ~SD glitch under a held ~RD changed the flip-flop: states {states}, "
        f"(Q, Q-bar) = {outputs}"
    )
    states, _outputs = through_the_glitch("typ")
    assert (True, True) in states, (
        f"without tw_min the same glitch never reached the both-LOW row ({states}), so the "
        f"check above is not exercising it"
    )


def test_tw_min_a_pulse_that_spans_a_tick_boundary_is_measured_across_it():
    """THE SECOND DEFECT. Every tick used to restart its clock at t = 0 while the filter
    stored the time each pulse fell, so a `~RD` that fell 30 ns into one tick and rose at
    the start of the next measured -30 ns. Now one clock runs across ticks, each starting
    `TICK_GAP_NS` after the last came to rest. White-box: it reads the filter's own record
    of when the pulse fell, because the pulse's effect lands before the next tick begins
    whichever clock is used."""
    sim = one_flip_flop("typ+tw")
    sim.tick(SD_N=False)
    sim.tick(SD_N=True)
    sim.tick_timed((30, {"RD_N": False}))
    fell = sim.async_low_since[("U1", 1, "R")]
    assert fell == sim.t + 30 and sim.net["DOSE_PULSE"] is False
    sim.tick(RD_N=True)
    assert sim.t - fell >= TICK_GAP_NS, (
        f"the ~RD LOW that spanned a tick boundary measured {sim.t - fell} ns"
    )
    assert sim.net["DOSE_PULSE"] is False


# ---------------------------------------------------------------------------
# 8. THE DOSE'S FIRST EDGE (Task 9d Step 8f), under every delay model.
# ---------------------------------------------------------------------------

# `uniform12` at 195.5 is left out. The board before Step 8f refused it there, but only
# because the honoured crossing pulses `EARLY_N` under that model (Step 8e), which says
# nothing about the direction samplers. At 215.5 the crossing is in the tail,
# `DOSE_ACTIVE` is LOW, `EARLY_N` cannot pulse, and that board certified under all six.
FIRST_EDGE_TIMED = ([(m, 215.5) for m in sorted(DELAY_MODELS)]
                    + [(m, 195.5) for m in sorted(DELAY_MODELS) if m != "uniform12"])


@pytest.mark.parametrize("model_name, t_re", FIRST_EDGE_TIMED)
def test_a_dose_whose_first_edge_is_backwards_is_refused_under_every_delay_model(
        graph, model_name, t_re):
    """`test_witness_logic`'s case of the same name, at `ALIGNED_ON`, rest offset 0.0,
    under gate delays. Committed failing in `a30a34e`, when all 11 cases certified: the
    sampler clocked by the first edge was held by its asynchronous input for the whole of
    that edge, because `REV_ARM` rose out of that same edge (73 ns later at typ), under
    any delays. There was no race in it to abolish. Since Step 8f `REV_ARM` rises with
    `DOSE_ACTIVE` -- two gates after it, before the dose's first step can move the rotor,
    which takes a mechanical response -- and every case is refused through `REVERSED`."""
    with using(timed(model_name)):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=0.0)
        _r, fall, turned = bench.dose(1, rotor=W.rotor_first_edge_back(t_re),
                                      idle_tail=260)
    assert turned == pytest.approx(0.0, abs=1e-9)
    assert fall is None, (
        f"under {model_name}, a dose whose first edge went one count backwards and which "
        f"stepped back at {t_re} commanded steps was certified (fall at {fall}) having "
        f"turned nothing"
    )
    assert bench.sim.net["STALL"] and bench.sim.net["REVERSED"], (
        f"under {model_name} the dose was refused, but not because the first edge was "
        f"sampled: STALL {bench.sim.net['STALL']}, REVERSED {bench.sim.net['REVERSED']}"
    )


@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_negative_control_without_the_first_edge_arm_the_timed_model_certifies_it(
        graph, model_name):
    """The same case with the samplers armed on the line alone (`W.armed_on_the_line_alone`:
    Step 8f's `DOSE_ACTIVE` arm taken back off, and since Task 9d Step 8g the index hold
    too, which watches a rotor resting in the window and would refuse this from rest 0.0):
    certified under every delay model, at t_re 215.5, where no model's `EARLY_N` can refuse
    it for another reason. With only Step 8f's arm removed the hold refuses it, through
    `REVERSED`. So the refusal above is the arms' doing under delays as well, and not
    something a delay model adds."""
    with using(timed(model_name)):
        bench = W.Bench(W.armed_on_the_line_alone(graph), W.ALIGNED_ON,
                        release_phase=0.37, rest_offset=0.0)
        _r, fall, turned = bench.dose(1, rotor=W.rotor_first_edge_back(215.5),
                                      idle_tail=260)
        held = W.Bench(W.without_the_first_edge_arm(graph), W.ALIGNED_ON,
                       release_phase=0.37, rest_offset=0.0)
        _r, held_fall, _t = held.dose(1, rotor=W.rotor_first_edge_back(215.5),
                                      idle_tail=260)
    assert turned == pytest.approx(0.0, abs=1e-9)
    assert fall is not None, (
        f"under {model_name}, the board with neither arm refused the dose, so this control "
        f"no longer shows what the arms are for"
    )
    assert held_fall is None and held.sim.net["REVERSED"], (
        f"under {model_name}, the board with the index hold but not Step 8f's arm "
        f"{'certified' if held_fall is not None else 'refused without REVERSED'} a dose "
        f"that started in the window and stepped back out of it"
    )


# ---------------------------------------------------------------------------
# 9. A ROTOR THAT STARTS THE DOSE BEHIND THE INDEX WINDOW (Task 9d Step 8g), under every
#    delay model. Committed FAILING (22 strict xfails) before any circuit work; refused
#    since Step 8g's fix, the index hold (W'), and certified again without it.
# ---------------------------------------------------------------------------

# `uniform12` at 195.5 is left out for the same reason as section 8: an in-dose re-entry
# under that model is refused only by `EARLY_N`'s zero-width pulse at the honoured reload
# (Step 8e), which says nothing about where the rotor started. In the tail (215.5) no model
# can pulse `EARLY_N`, and the placed board certifies under all six.
BEHIND_TIMED = ([(m, 215.5) for m in sorted(DELAY_MODELS)]
                + [(m, 195.5) for m in sorted(DELAY_MODELS) if m != "uniform12"])


@pytest.mark.parametrize("model_name, t_re", BEHIND_TIMED)
def test_family_b_a_settle_between_doses_then_a_late_creep_is_refused_under_every_model(
        graph, model_name, t_re):
    """`test_witness_logic`'s family b at `ALIGNED_ON`, rest offset 0.0, one count, under
    gate delays: a PRIME, a one-count settle back between doses, then a dose that sits
    still and creeps the count back in at `t_re`. Committed as a strict xfail: the board
    Step 8g started from certified it under every model here. Nothing in it is a race; the
    backward count was simply before the samplers were ever armed. Since the fix the index
    hold arms them while the rotor rests in the window, so the settle latches `STALL`."""
    with using(timed(model_name)):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=0.0)
        W.settle_back_between_doses(bench, 1)
        assert W.counts_behind_the_window(bench) == 1, (
            "the settle did not leave the rotor one count behind the window"
        )
        stalled = bench.sim.net["STALL"]
        _r, fall, turned = bench.dose(1, rotor=W.rotor_creep_in(1, t_re), idle_tail=260)
    assert fall is None, (
        f"under {model_name}, a rotor that settled one count back between doses and crept "
        f"back in at {t_re} was CERTIFIED (fall at {fall}) having turned {turned:.4f} rev"
    )
    assert stalled, f"under {model_name} the settle out of the window did not latch STALL"


@pytest.mark.parametrize("model_name, t_re", BEHIND_TIMED)
def test_family_c_a_purge_then_a_late_creep_is_refused_under_every_model(graph,
                                                                        model_name, t_re):
    """`test_witness_logic`'s family c at `ALIGNED_ON`, rest offset 1.0 (the PURGE leaves
    the rotor seven counts behind the window), under gate delays. Committed as a strict
    xfail: the board Step 8g started from certified it under every model here. Since the
    fix `STALL` latches at the PURGE's own last step."""
    with using(timed(model_name)):
        bench = W.Bench(graph, W.ALIGNED_ON, park=False, rest_offset=1.0)
        bench.prime(release_phase=0.37, purge=True)
        behind = W.counts_behind_the_window(bench)
        assert behind == 7, f"the PURGE left the rotor {behind} counts behind, not 7"
        stalled = bench.sim.net["STALL"]
        _r, fall, turned = bench.dose(1, rotor=W.rotor_creep_in(behind, t_re),
                                      idle_tail=260)
    assert fall is None, (
        f"under {model_name}, after a PURGE, a dose that crept seven counts in at {t_re} "
        f"was CERTIFIED (fall at {fall}) having turned {turned:.4f} rev"
    )
    assert stalled, f"under {model_name} the PURGE's last step did not latch STALL"


@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_families_b_and_c_controls_are_refused_under_every_model(graph, model_name):
    """The two controls under gate delays, at t_re 215.5: family b's creep with no settle
    before it, and family c's creep after the PURGE and a PRIME. Both refused under every
    model on the placed board, and on any fix."""
    with using(timed(model_name)):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=0.0)
        _r, fall_b, _t = bench.dose(1, rotor=W.rotor_creep_in(1, 215.5), idle_tail=260)
        bench = W.Bench(graph, W.ALIGNED_ON, park=False, rest_offset=1.0)
        bench.prime(release_phase=0.37, purge=True)
        bench.prime(release_phase=0.37)
        _r, fall_c, _t = bench.dose(1, rotor=W.rotor_creep_in(7, 215.5), idle_tail=260)
    assert fall_b is None and fall_c is None, (
        f"under {model_name}: family b's control {'certified' if fall_b else 'refused'}, "
        f"family c's control {'certified' if fall_c else 'refused'}"
    )


@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_negative_control_without_the_index_hold_the_timed_model_certifies_both_families(
        graph, model_name):
    """Step 8g's own control under gate delays: with the index hold's input tied off
    (`W.without_the_index_hold`, logically the board Step 8g started from), family b and
    family c -- the two cases above, at t_re 215.5 -- are CERTIFIED under every delay model.
    So the refusals above are the hold's doing under delays too, not something a delay
    model adds."""
    board = W.without_the_index_hold(graph)
    with using(timed(model_name)):
        got_b = W.family_b(board, W.ALIGNED_ON, 0.0, 1, 215.5)
        got_c = W.family_c(board, W.ALIGNED_ON, 1.0, 215.5)
    assert got_b is not None and got_c is not None and got_c[3] == 7
    assert got_b[1] is not None and got_c[1] is not None, (
        f"under {model_name}, without the index hold, family b was "
        f"{'certified' if got_b[1] is not None else 'refused'} and family c "
        f"{'certified' if got_c[1] is not None else 'refused'}; both must certify for this "
        f"control to show what the hold is for"
    )


# ---------------------------------------------------------------------------
# 10. THE INDEX HOLD'S PRICE ON A LAGGING ROTOR (Task 9d Step 8g's fix, W'). The price pin
#     its fix commit owed, written only after the rotor-lag axis existed
#     (`W.Bench(rotor_lag=...)`, `W.test_the_rotor_lag_axis_is_real`), because on the
#     instant rotor that existed before it the price is invisible.
# ---------------------------------------------------------------------------

def arming_on_the_index_tick(graph):
    """Step 8g's option B, as a netlist copy of the placed board, for comparison only: the
    hold's input to `DA_OR_ZHOLD` moved from `ZHOLD_N` to `IDX_TICK_N`, so the samplers stay
    armed for as long as the honoured crossing's tick stands -- across the whole gap between
    doses. Not placed (Jake chose W', 2026-11-07); kept so the price W' was chosen on stays a
    measured comparison."""
    return W.rewired(graph, {W._arm_input(graph, "ZHOLD_N"): "IDX_TICK_N"})


def stop_ring(amp, period):
    """A healthy N = 1 dose with a stop ring added from the last commanded step (Step 8g
    report section 5.2's model): `amp * sin(2 pi s / P) * exp(-max(0, s - P) / P)` for six
    periods of P commanded steps, so the first cycle swings exactly `amp` counts forward and
    then `amp` back, and it ends at rest. The drive is full-step with no deceleration ramp,
    so a ring follows every stop; its amplitude in counts is unmeasured (spec Sec.12's
    pre-order gate) and is an axis here, not an estimate."""
    healthy = W.rotor_uniform(1)

    def traj(t):
        s = t - W.STEPS_PER_REV
        if s < 0 or s >= 6 * period:
            return healthy(t)
        return healthy(t) + amp * math.sin(2 * math.pi * s / period) * math.exp(
            -max(0.0, s - period) / period)
    return traj


def ring_then_next_dose(board, model, idx_start, rest_offset, lag, amp, period):
    """One run of the price: PRIME, 50 ms for a lagging rotor to finish its last park step,
    a ringing N = 1 dose, the 50 ms gap, then a healthy N = 1 dose. Returns (first certified,
    next certified)."""
    with using(model):
        bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                        rotor_lag=lag)
        bench.idle(50)
        first = bench.dose(1, rotor=stop_ring(amp, period), idle_tail=int(6 * period) + 60)
        bench.idle(50)
        second = bench.dose(1, idle_tail=60)
    return first[1] is not None, second[1] is not None


RING_RESTS = [(name, idx, off) for name, idx in (("on", W.ALIGNED_ON),
                                                  ("before", W.ALIGNED_BEFORE))
              for off in W.REST_OFFSETS_UNIFORM]
# MEASURED, Step 8g's fix: the (alignment, rest) points at which the placed board loses a dose
# to a fast (2 ms) one-count stop ring that the board without the hold does not, per rotor lag
# (typ). They are the rests whose final window transit straddles a STEP_CLK edge, or ends
# exactly on one -- where, under gate delays, ENC_Z_N rises a Schmitt delay after the edge,
# so the edge is inhibited and the hold runs a period longer -- and they move with the lag.
HOLD_PRICE_REST_POINTS = {
    0: [],
    8: [("before", 1.75), ("on", 2.75)],
    16: [("before", 3.25), ("before", 3.75), ("on", 4.25), ("on", 4.75)],
    24: [("before", 5.25), ("before", 5.75), ("on", 6.25), ("on", 6.75)],
}


@pytest.mark.parametrize("lag", W.ROTOR_LAGS)
def test_the_price_of_the_index_hold_on_a_lagging_rotor_is_one_rest_in_eight(graph, lag):
    """WHAT W' COSTS, AGAINST WHAT IT WAS CHOSEN OVER. A one-count stop ring with a 2 ms period
    -- fast enough to cross a count boundary backwards within a step-clock period of the
    line's fall -- after a healthy dose, at every uniform rest offset at both alignments,
    under datasheet typicals, with the rotor answering `lag` sub-ticks late. Three boards:
    the placed one, the same board without the hold (`W.without_the_index_hold`, logically
    the board Step 8g started from), and option B (`arming_on_the_index_tick`).

    WHAT IS PINNED.
      * W' never certifies a dose the board without the hold refuses -- the hold can only
        add refusals, which is the C1 amendment's whole argument.
      * At lag 0 W' loses exactly the doses the board without the hold loses, and nothing
        else: the blind spot that made "W is free" look structural, pinned so it cannot
        close or widen unnoticed. On the instant rotor no window transit straddles a
        STEP_CLK edge, so the hold always ends where the placed board's own arm ends.
      * At lags 8, 16 and 24 W' loses MORE, at exactly the pinned rests: the ones whose
        final transit straddles a STEP_CLK edge or ends exactly on one, so the hold
        outlasts the fall by a period and the ring's backward count latches STALL, refusing
        the next dose. That is about one rest in eight, set by the assembly (rest offset and
        the encoder's zero), not by chance.
      * B loses the next dose at every rest and every lag: a ring of a count or more always
        crosses some boundary backwards while the tick stands.
    The full grid (amplitudes 0.5-4 counts, periods 2, 4 and 10 ms) is the slow test
    below; this is its fastest ring."""
    boards = {"placed": graph, "no hold": W.without_the_index_hold(graph),
              "B": arming_on_the_index_tick(graph)}
    lost = {name: [] for name in boards}
    for name, idx_start, rest_offset in RING_RESTS:
        verdicts = {}
        for bname, board in boards.items():
            verdicts[bname] = ring_then_next_dose(board, timed("typ"), idx_start, rest_offset,
                                                  lag, 1.0, 2.0)
            if not all(verdicts[bname]):
                lost[bname].append((name, rest_offset))
        for i, which in enumerate(("ringing", "next")):
            assert not (verdicts["placed"][i] and not verdicts["no hold"][i]), (
                f"lag {lag}, {name} {rest_offset}: the placed board CERTIFIED the {which} dose "
                f"that the board without the hold refused -- the hold must only add refusals"
            )
    extra = sorted(set(lost["placed"]) - set(lost["no hold"]))
    assert extra == HOLD_PRICE_REST_POINTS[lag], (
        f"lag {lag}: the index hold loses a dose the board without it keeps at {extra}, not "
        f"the pinned {HOLD_PRICE_REST_POINTS[lag]}"
    )
    every_rest = [(name, off) for name, _idx, off in RING_RESTS]
    assert lost["B"] == every_rest, (
        f"lag {lag}: option B kept a dose at {sorted(set(every_rest) - set(lost['B']))}"
    )


RING_AMPS = [0.5, 1.0, 2.0, 4.0]
RING_PERIODS = [2.0, 4.0, 10.0]
# MEASURED, Step 8g's fix, typ: of 384 runs per lag (4 amplitudes x 3 periods x 32 rests),
# how many lose the ringing dose or the next one, per board. The Step 8g report's fix-round-1
# table measured these on a scratch copy of the harness (placed 54/26/3/0%, B 100%, W 54/28/
# 7/5% at lags 0/8/16/24); this is the same table from committed code.
STOP_RING_LOST = {
    0: {"placed": 208, "no hold": 208, "B": 384},     # 54% / 54% / 100%
    8: {"placed": 108, "no hold": 98, "B": 384},      # 28% / 26% / 100%
    16: {"placed": 28, "no hold": 12, "B": 384},      #  7% /  3% / 100%
    24: {"placed": 18, "no hold": 0, "B": 384},       #  5% /  0% / 100%
}
# Every ring shape together reaches both rests of each straddling pair at every lag (the
# fast ring alone misses on 2.25 / before 1.25 at lag 8): 4 of 32 rests, one in eight.
HOLD_PRICE_REST_POINTS_ANY_RING = {
    0: [],
    8: [("before", 1.25), ("before", 1.75), ("on", 2.25), ("on", 2.75)],
    16: [("before", 3.25), ("before", 3.75), ("on", 4.25), ("on", 4.75)],
    24: [("before", 5.25), ("before", 5.75), ("on", 6.25), ("on", 6.75)],
}


@pytest.mark.slow  # 4 x 1152 timed ring runs; ~6 min per lag at -n auto on a loaded machine
@pytest.mark.parametrize("lag", W.ROTOR_LAGS)
def test_the_stop_ring_price_table_on_a_lagging_rotor(graph, lag):
    """THE OPTIONS TABLE'S LAG-DEPENDENT CELLS, RE-DERIVED FROM COMMITTED TESTS (Step 8g
    plan note: they were measured on a scratch copy and had to be). The whole stop-ring grid
    -- amplitudes 0.5, 1, 2 and 4 counts, periods 2, 4 and 10 ms, 16 uniform rests at both
    alignments -- on the placed board, the board without the hold and option B, under
    datasheet typicals, with the rotor `lag` sub-ticks late. Pinned: how many runs each
    board loses a dose in; that the placed board never certifies a dose the board without
    the hold refuses; and that every run the placed board loses and the board without the
    hold keeps is at one of the pinned rests -- the ones whose final window transit
    straddles a STEP_CLK edge or ends on one."""
    boards = {"placed": graph, "no hold": W.without_the_index_hold(graph),
              "B": arming_on_the_index_tick(graph)}
    lost = {name: 0 for name in boards}
    extra_rests = set()
    for name, idx_start, rest_offset in RING_RESTS:
        for amp in RING_AMPS:
            for period in RING_PERIODS:
                v = {b: ring_then_next_dose(board, timed("typ"), idx_start, rest_offset, lag,
                                            amp, period) for b, board in boards.items()}
                for b in boards:
                    lost[b] += not all(v[b])
                for i in (0, 1):
                    assert not (v["placed"][i] and not v["no hold"][i]), (
                        f"lag {lag}, {name} {rest_offset}, {amp} counts, {period} ms: the "
                        f"placed board certified a dose the board without the hold refused"
                    )
                if not all(v["placed"]) and all(v["no hold"]):
                    extra_rests.add((name, rest_offset))
    assert lost == STOP_RING_LOST[lag], (
        f"lag {lag}: doses lost, of {len(RING_RESTS) * len(RING_AMPS) * len(RING_PERIODS)}: "
        f"{lost}, not the pinned {STOP_RING_LOST[lag]}"
    )
    assert sorted(extra_rests) == HOLD_PRICE_REST_POINTS_ANY_RING[lag], (
        f"lag {lag}: the hold's extra refusals fall at {sorted(extra_rests)}, not the pinned "
        f"{HOLD_PRICE_REST_POINTS_ANY_RING[lag]}"
    )


# ---------------------------------------------------------------------------
# 11. THE CASES W' FAILS AND NB PASSES (Task 9d Step 8g, NB, ruling R-L43), committed FAILING
#     on W' before NB's circuit: two in the certify direction (the dwell in the lower gap
#     and the NB review's random hunt), one in the cost direction (the PRIME park's ring).
# ---------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason="Task 9d Step 8g, NB: W' certifies a rotor that dwells "
                   "in the lower gap past its hold, then leaves backwards (fix review 1, I2)")
@pytest.mark.parametrize("idx_start, rest_offset, lo, wait", W.INDEX_EDGE_DWELL_CASES)
def test_a_dwell_in_the_lower_gap_then_a_backward_exit_is_refused_under_typ(
        graph, idx_start, rest_offset, lo, wait):
    """`test_witness_logic`'s two-stage dwell (fix review 1, I2) under datasheet typicals:
    W' certifies every case, having turned 1/1600 rev."""
    with using(timed("typ")):
        _bench, fall, turned = W.two_stage_dwell(graph, idx_start, rest_offset, lo, wait)
    assert fall is None, (
        f"under typ, Z's lower edge {lo} inside the window's count: a {wait} ms dwell in the "
        f"gap and a backward exit was CERTIFIED having turned {turned:.6f} rev"
    )


# The NB review's random hunt (`revNB/work/fuzz.py`, 2 100 scenarios) found five scenarios W'
# certifies with the rotor short. Three were harness moves of a whole count per sub-tick,
# faster than the motor can turn; capped at full speed (`W.FULL_SPEED`) two of them still
# certify on W', and these are those two, as recorded (seeds 1269 and 1592), under the delay
# model the hunt drew (max+tw). `start` is the operation that sets the rest; each segment
# moves the rotor to `target` counts from the window count's lower A/B boundary at `step`
# counts per sub-tick and then rests `wait` ms; the dose sits still and creeps to 0.02 count
# inside `Z`'s lower edge, landing at `t_re`.
HUNT_CASES = {
    1269: dict(lag=1, lo=0.02, hi=-0.125, idx=W.ALIGNED_ON, rest=0.0, start="purge",
               rp=0.6561787651833042,
               segs=[(-0.45995395285230467, 0.02, 0), (-1.059042010338299, 0.05, 1)],
               t_re=192.5),
    1592: dict(lag=1, lo=0.02, hi=0.0, idx=W.ALIGNED_BEFORE, rest=7.5, start="prime_purge",
               rp=0.12922388654141748,
               segs=[(0.8400254637697384, 0.25, 0), (0.005573139520488546, 0.25, 50),
                     (-2.45897268109953, 0.25, 50), (-1.6776582695826279, 0.02, 1),
                     (-0.045144943096937507, 0.02, 50)],
               t_re=207.84721254751838),
}


def hunt_case(board, sc, model="max+tw"):
    """Run one recorded hunt scenario on `board`. Returns (bench, fall, turned) with
    `bench.stall_before_the_dose` and `bench.rel_start` (counts from the window's count)."""
    with using(timed(model)):
        edges = (sc["lo"], sc["hi"])
        if sc["start"] == "prime_purge":
            bench = W.Bench(board, sc["idx"], release_phase=sc["rp"], rest_offset=sc["rest"],
                            rotor_lag=sc["lag"], index_edges=edges)
            bench.idle(20)
        else:
            bench = W.Bench(board, sc["idx"], park=False, rest_offset=sc["rest"],
                            rotor_lag=sc["lag"], index_edges=edges)
        bench.prime(release_phase=(sc["rp"] * 0.7 + 0.15) % 1.0, purge=True)
        if sc["lag"]:
            bench.idle(50)
        for target, step, wait in sc["segs"]:
            W.move_between_doses(bench, W.window_start(bench) + target, step=step)
            bench.idle(wait)
        bench.idle(50)
        bench.stall_before_the_dose = bench.sim.net["STALL"]
        rel = (bench.shaft - bench.idx_start) % W.CPR
        bench.rel_start = rel - W.CPR if rel > W.CPR / 2 else rel
        creep = (sc["lo"] + 0.02) - bench.rel_start
        assert 0 < creep < 2, f"the scenario left the rotor {bench.rel_start} counts off"
        _r, fall, turned = bench.dose(1, rotor=W.rotor_creep_fraction(creep, sc["t_re"]),
                                      idle_tail=260)
    return bench, fall, turned


@pytest.mark.xfail(strict=True, reason="Task 9d Step 8g, NB: W' certifies these two recorded "
                   "hunt scenarios at full speed (NB review, item 3)")
@pytest.mark.parametrize("seed", sorted(HUNT_CASES))
def test_the_nb_reviews_hunt_cases_are_refused(graph, seed):
    """THE TWO RECORDED SCENARIOS of the NB review's hunt that W' certifies at full speed,
    each with `Z`'s lower edge 0.02 count inside the window's count. Seed 1592: a PRIME, a
    PURGE whose park ends in `Z`, a short move up and back into the lower gap, 50 ms there
    (W''s hold expires), then a slow walk back across the window's lower A/B boundary and
    in again to just below it. Seed 1269: a PURGE from power-on whose park ends in the lower
    gap, then the same backward walk. A dose that creeps a tenth of a count into `Z` late is
    then CERTIFIED on W', having turned about 1/1600 rev."""
    _bench, fall, turned = hunt_case(graph, HUNT_CASES[seed])
    assert turned < 0.01
    assert fall is None, (
        f"hunt seed {seed}: a dose that turned {turned:.6f} rev was CERTIFIED (fall at {fall})"
    )


def park_ring(bench, amp, period):
    """The stop ring of the Step 8g report's section 5.2 model, started at the end of the last
    step of a PRIME (or PURGE) park rather than a dose's: `amp * sin(2 pi s / P) *
    exp(-max(0, s - P) / P)` for six periods, STEP_CLK running, no STEP, ending at rest,
    then the 50 ms gap. Step 8g fix review 1's I1 found W' losing the next dose to it."""
    rest = bench.commanded
    n = int(6 * period * W.NSUB)
    for j in range(1, n + 1):
        s = j / W.NSUB
        bench._sub((j - 1) % W.NSUB < W.NSUB // 2, False, False,
                   rest + amp * math.sin(2 * math.pi * s / period)
                   * math.exp(-max(0.0, s - period) / period))
    bench._sub((n % W.NSUB) < W.NSUB // 2, False, False, rest)
    bench.idle(50)


def prime_ring_then_dose(board, model, idx_start, rest_offset, lag, amp, period,
                         purge_first=False):
    """PRIME from power-on, the park's stop ring, 50 ms, a healthy N = 1 dose. With
    `purge_first`, a PURGE (with the same ring at its park) comes first and its own dose
    straight after is recorded too. Returns (STALL after the ring, next dose certified)."""
    with using(model):
        bench = W.Bench(board, idx_start, park=False, rest_offset=rest_offset, rotor_lag=lag)
        bench.prime(release_phase=0.37)
        park_ring(bench, amp, period)
        stalled = bench.sim.net["STALL"]
        nxt = bench.dose(1, idle_tail=60)
    return stalled, nxt[1] is not None


# Where W' loses the next dose to a one-count, 2 ms ring at the PRIME park's stop and the
# board before Step 8g keeps it (fix review 1, I1; measured at lags 0 and 8, typ).
PRIME_RING_W_PRIME_LOSES = [
    pytest.param(idx, off, lag, id=f"{name}-{off}-lag{lag}")
    for name, idx, off, lag in (("on", W.ALIGNED_ON, 2.25, 0), ("on", W.ALIGNED_ON, 4.75, 0),
                                ("before", W.ALIGNED_BEFORE, 1.25, 0),
                                ("before", W.ALIGNED_BEFORE, 3.75, 0),
                                ("on", W.ALIGNED_ON, 0.25, 8),
                                ("before", W.ALIGNED_BEFORE, 2.25, 8))]


@pytest.mark.xfail(strict=True, reason="Task 9d Step 8g, NB: W' loses the next dose to the PRIME "
                   "park's own stop ring (fix review 1, I1)")
@pytest.mark.parametrize("idx_start, rest_offset, lag", PRIME_RING_W_PRIME_LOSES)
def test_a_one_count_ring_at_the_prime_parks_stop_costs_no_dose(graph, idx_start,
                                                                 rest_offset, lag):
    """THE COST CASE W' FAILS (Step 8g fix review 1, I1): a one-count, 2 ms stop ring at the
    end of a PRIME park -- the stop every session starts from -- then a healthy dose. The
    board before Step 8g keeps it (it is not armed after a standalone park); W' arms from the
    park's crossing until the second STEP_CLK edge after `Z` falls, the ring's backward count
    latches `STALL`, and the dose is refused. A second PRIME rings the same way, so on W' the
    box cannot be primed into a certifying state at these rests."""
    _stalled, certified = prime_ring_then_dose(graph, timed("typ"), idx_start, rest_offset,
                                               lag, 1.0, 2.0)
    assert certified, (
        f"lag {lag}: a one-count 2 ms ring at the PRIME park's stop lost the next healthy dose"
    )
