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
found that axis -- U44's Q2-to-Q3 skew -- deciding whether a healthy dose certifies. Task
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
from tests.test_witness_logic import build_graph    # noqa: E402
from tests.timedsim import (DELAY_MODELS, ENC_RC, TICK_GAP_NS, TW_MIN_ASYNC,  # noqa: E402
                            TimedSim)


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def timed(name="typ", skew=0, enc_rc=None, rc_node="typ"):
    """A `Sim`-shaped class the harness can be pointed at, for one named delay set.
    `skew` is in ns, the time by which every sub-tick's encoder edges lead its other
    inputs (see section 6); 0, the default, is the model every other test here runs.
    `enc_rc` (Step 9n fix round 1) gives channels "A", "B" and "Z" their own (rise, fall)
    through the input filter; a channel not named takes the delay set's own. `rc_node` (Step 9n
    Part 1b) is GL's RC corner, a key of `timedsim.RC_NODE`."""
    delays, tw = DELAY_MODELS[name]

    class _Timed(TimedSim):
        def __init__(self, g):
            super().__init__(g, W.WITNESS_NETS, delays=delays, tw_min=tw, skew=skew,
                             enc_rc=enc_rc, rc_node=rc_node)
            self.initialize()

    _Timed.__name__ = (f"TimedSim[{name}]" if not (skew or enc_rc or rc_node != "typ")
                       else f"TimedSim[{name}, skew={skew}, rc={enc_rc}, gl={rc_node}]")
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

@pytest.mark.parametrize("rest_offset", [0.0, 2.5, 3.5])
@pytest.mark.parametrize("release_phase", [0.0, 0.37, 0.81])
@pytest.mark.parametrize("purge", [False, True])
def test_the_two_models_agree_on_every_park(graph, purge, release_phase, rest_offset):
    """A park is pure state machine -- a button, a latch, a step train and a crossing --
    so the two models must produce the same number of commanded steps and leave the shaft
    in the same place. If they do not, the timed model is wrong and every measurement
    below is worthless, so this runs first."""
    out = []
    # STEP 9n FIX ROUND 1: A PURGE FROM REST OFFSET 0.0, RELEASED AT 0.37 OR 0.81, CROSSES THE INDEX
    # ON A STEP-CLOCK EDGE,
    # and there the outcome is the encoder-to-clock phase's. Under `typ` the board parks (74 or 162
    # steps) with the encoder edge up to 82 ns ahead of the clock edge and ends without its park
    # from 84 ns on, which is what the zero-delay model gives. Until the encoder input filter
    # (46-61 ns at typ) the boundary sat about 30 ns ahead of zero skew, so zero skew agreed. The
    # comparison is therefore made at 100 ns there, and the disagreement at zero is pinned.
    on_the_edge = purge and rest_offset == 0.0 and release_phase in (0.37, 0.81)
    for model in (W.Sim, timed("typ", 100 if on_the_edge else 0)):
        with using(model):
            bench = W.Bench(graph, W.ALIGNED_ON, park=False, rest_offset=rest_offset)
            parked = bench.prime(release_phase=release_phase, purge=purge)
            out.append((parked, round(bench.shaft, 6), round(bench.park_travel, 6),
                        sorted(bench.park_dirs)))
    assert out[0] == out[1], (
        f"zero-delay park {out[0]} vs timed park {out[1]} at "
        f"purge={purge} release_phase={release_phase} rest_offset={rest_offset}"
    )
    if on_the_edge:
        with using(timed("typ")):
            bench = W.Bench(graph, W.ALIGNED_ON, park=False, rest_offset=rest_offset)
            parked = bench.prime(release_phase=release_phase, purge=purge)
        assert parked > 0 and out[0][0] == 0, (
            f"at zero skew the timed PURGE parked {parked} steps and the zero-delay one "
            f"{out[0][0]}: the phase boundary described above has moved")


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
    unsynced = W.rewired(W.without_gl(graph), {(ref, target[0]): "IDX_FRESH"})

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
    broken = W.rewired(W.without_gl(graph), {(ref, p): "DOSE_ACTIVE" for p in pins})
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
#    `max+tw` and `uniform12+tw`, each with its own measured window. `typ` was left out at
#    Step 9n, whose index gate took the reset's head start to 16 ns, short of one clock-to-Q,
#    and came back at its fix round 1 (review I-2): THE ENCODER INPUT FILTER. Each channel
#    now reaches the logic through a 1k / 27 pF and two Schmitt inverters, and the filter
#    is slower falling than rising (tests/timedsim.py ENC_RC). The race's Z edge rises and
#    its A/B edge falls, so the filter alone gives the reset a further 15 ns at typ and 44
#    at max: the head start, measured as the LOW glitch on `DOSE_PULSE_RESET_N` on the board
#    with no synchroniser, is 31 ns at typ, 111 at max and 44 under uniform12. With Z's
#    filter at its fastest and A/B's at their slowest (the spread, ENC_RC "min" and "max")
#    it is 119, 170 and 147; the other way round there is none, or 18 ns at max, which the
#    20 ns floor refuses. The one-stage windows move with the filter's delay and widen with
#    the head start; they are measured below. The second stage stays, and holds at every
#    skew and at both ends of the spread (`test_skew_the_placed_board_refuses_the_race_at_
#    every_skew_and_spread`). And not `uniform12`, because under it the
#    placed board refuses a HEALTHY dose too, so its refusal of a race ring there is not
#    evidence of anything -- `test_skew_uniform12_refuses_a_healthy_dose_so_it_is_left_out`
#    pins that, and says what to do when it stops being true.
# ---------------------------------------------------------------------------

# Per delay model, a skew (ns, encoder edge AHEAD of the clock edge, both at the encoder and
# the crystal, before the input filter) that lands the `WD_CLK` edge INSIDE the race: after
# the reset path has raised `IDX_FRESH`, before the trip has latched `STALL`. The encoder's
# edge now reaches the logic through the filter and two Schmitts (68-112 ns + 2 x 34 at max),
# so the windows sit that much later than Step 9n's 108-130 ns. All four are MEASURED, on the
# one-stage board in 1 ns steps at their ends (Step 9n fix round 1): 244-310 ns at max,
# 244-291 under `max+tw` (the 20 ns floor trims the late end), 94-107 at typ and 61-72 under
# `uniform12+tw`, with the 15 configurations certified at the middle. At the spread's worst
# end (Z fastest, A/B slowest) they widen to 185-310, 185-291, 79-180 and 58-172.
# Each value below is the middle of its window, not its edge.
SKEW_INSIDE_THE_RACE = {"max": 277, "max+tw": 267, "typ": 100, "uniform12+tw": 66}

# The span the placed board is swept across. Every window above lies inside it, at both ends of
# the spread, and the steps put at least one point inside each.
SKEW_SWEEP = list(range(-60, 401, 10))

# The input filter's spread at its two ends (Step 9n fix round 1, review I-2): one channel at the
# fastest rise and fall the filter can give, the others at the slowest (tests/timedsim.py ENC_RC).
SPREADS = {"Z early": {"Z": ENC_RC["min"], "A": ENC_RC["max"], "B": ENC_RC["max"]},
           "Z late": {"Z": ENC_RC["max"], "A": ENC_RC["min"], "B": ENC_RC["min"]}}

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
    return W.rewired(W.without_gl(graph), {_freshness_input(graph): "IDX_FRESH_S1"})


def no_synchroniser(graph):
    """The round-4 board: the completion gate on the raw `IDX_FRESH`."""
    return W.rewired(W.without_gl(graph), {_freshness_input(graph): "IDX_FRESH"})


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
    `STALL` latch's ~SD (U34 pin 10) still zero-width, and sets it.

    UNDER `uniform12+tw` THE SAME DOSE CERTIFIES, and the pair is a measurement: the two
    models differ only by the 74HC74 pulse-width filter, which ignores that zero-width
    pulse. Until Task 9d the filter did nothing and this test asserted a refusal under
    `uniform12+tw` as well -- that half was measuring the broken filter, not the board --
    so `uniform12+tw` is now in `SKEW_INSIDE_THE_RACE` instead. Neither half says how
    silicon orders the two gates, and the plan's Task 9d Step 8e records that no
    datasheet does either.

    If the `uniform12` half fails, it has become a model under which a healthy dose
    certifies. Add it to `SKEW_INSIDE_THE_RACE`, at the middle of its window (26-48 ns,
    measured on the one-stage board in 2 ns steps), rather than deleting this test. If the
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


@pytest.mark.slow  # 564 cases (4 models x 47 skews x 3 spreads); see the timing note in the report
@pytest.mark.parametrize("spread", [None, "Z early", "Z late"])
@pytest.mark.parametrize("skew", SKEW_SWEEP)
@pytest.mark.parametrize("model_name", sorted(SKEW_INSIDE_THE_RACE))
def test_skew_the_placed_board_refuses_the_race_at_every_skew_and_spread(graph, model_name,
                                                                         skew, spread):
    """THE SWEEP: the placed board refuses the whole race grid at every skew from -60 ns
    (clock edge first) to +400 ns (encoder edge first), in 10 ns steps that put at least
    one point inside every model's one-stage window, with the three channels' filters alike
    or at either end of their spread (Step 9n fix round 1), and certifies a healthy dose at
    every one of them exactly as it does at zero skew with the same filters -- at both index
    alignments, so the refusal cannot be the skew refusing everything."""
    rc = SPREADS.get(spread)
    placed = race_rings_certified(graph, timed(model_name, skew, rc))
    assert placed == [], (
        f"{model_name}, skew {skew} ns, spread {spread}: the placed board certified "
        f"{len(placed)} race rings: {placed[:6]}"
    )
    for idx_start in (W.ALIGNED_ON, W.ALIGNED_BEFORE):
        at_skew = healthy_dose(graph, timed(model_name, skew, rc), idx_start)
        at_zero = healthy_dose(graph, timed(model_name, 0, rc), idx_start)
        assert at_skew == at_zero and at_skew[1] is not None, (
            f"{model_name}, skew {skew} ns, spread {spread}, idx_start {idx_start}: a "
            f"healthy dose gave {at_skew}, and {at_zero} at zero skew"
        )


@pytest.mark.parametrize("model_name", sorted(SKEW_INSIDE_THE_RACE))
def test_the_input_filters_spread_widens_the_one_stage_window_and_the_second_stage_holds(
        graph, model_name):
    """STEP 9n FIX ROUND 1 (review I-2): THE SPREAD IS ON THE RACE, and the regression guard
    for it. With Z's filter at its fastest and A/B's at their slowest, the reset gains up to
    103 ns on the trip, and the one-stage board certifies the race at a skew where, with the
    three filters alike, it certified nothing (the window's early end moves from 244 to 185 ns
    at max). The placed board refuses at that skew, and certifies a healthy dose there as at
    zero skew."""
    early = {"max": 200, "max+tw": 200, "typ": 140, "uniform12+tw": 120}[model_name]
    rc = SPREADS["Z early"]
    alike = race_rings_certified(one_stage(graph), timed(model_name, early))
    spread = race_rings_certified(one_stage(graph), timed(model_name, early, rc))
    assert alike == [] and spread, (
        f"{model_name}, skew {early} ns: the one-stage board certified {len(alike)} race "
        f"rings with the filters alike and {len(spread)} with Z's early, so this skew is no "
        f"longer inside the spread's widening of the window; re-measure it")
    assert race_rings_certified(graph, timed(model_name, early, rc)) == []
    healthy = healthy_dose(graph, timed(model_name, early, rc))
    assert healthy == healthy_dose(graph, timed(model_name, 0, rc)) and healthy[1] is not None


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
    # Step 9p (BL-45): STALL now ends the dose at the backward edge, so the rotor stays there.
    assert turned == pytest.approx(0.0 if bench.abandoned_at is None else -1.0 / W.CPR, abs=1e-9)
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
    Step 8f's `DOSE_ACTIVE` arm taken back off, and since Task 9d Step 8g NEAR too, which
    watches a rotor resting in the window and would refuse this from rest 0.0):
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
        f"under {model_name}, the board with NEAR but not Step 8f's arm "
        f"{'certified' if held_fall is not None else 'refused without REVERSED'} a dose "
        f"that started in the window and stepped back out of it"
    )




# ---------------------------------------------------------------------------
# 9. A ROTOR THAT STARTS THE DOSE BEHIND THE INDEX WINDOW (Task 9d Step 8g), under every
#    delay model. Committed FAILING (22 strict xfails) before any circuit work; refused
#    since Step 8g's fix -- W', then NB on the same parts (ruling R-L43) -- and certified
#    again without it.
# ---------------------------------------------------------------------------

# `uniform12` at 195.5 is left out for the same reason as section 8: an in-dose re-entry
# under that model is refused only by `EARLY_N`'s zero-width pulse at the honoured reload
# (Step 8e), which says nothing about where the rotor started. In the tail (215.5) no model
# can pulse `EARLY_N`, and the board without NEAR certifies under all six.
BEHIND_TIMED = ([(m, 215.5) for m in sorted(DELAY_MODELS)]
                + [(m, 195.5) for m in sorted(DELAY_MODELS) if m != "uniform12"])


@pytest.mark.parametrize("spread", [None, "Z early", "Z late"])
@pytest.mark.parametrize("model_name, t_re", BEHIND_TIMED)
def test_family_b_a_settle_between_doses_then_a_late_creep_is_refused_under_every_model(
        graph, model_name, t_re, spread):
    """`test_witness_logic`'s family b at `ALIGNED_ON`, rest offset 0.0, one count, under
    gate delays: a PRIME, a one-count settle back between doses, then a dose that sits
    still and creeps the count back in at `t_re`. Committed as a strict xfail: the board
    Step 8g started from certified it under every model here. Nothing in it is a race; the
    backward count was simply before the samplers were ever armed. Since the fix NEAR arms
    them while the rotor rests in the window, so the settle latches `STALL`. Since Step 9n
    fix round 1 also with the input filters at either end of their spread (`SPREADS`)."""
    with using(timed(model_name, 0, SPREADS.get(spread))):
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


@pytest.mark.parametrize("spread", [None, "Z early", "Z late"])
@pytest.mark.parametrize("model_name, t_re", BEHIND_TIMED)
def test_family_c_a_purge_then_a_late_creep_is_refused_under_every_model(graph,
                                                                        model_name, t_re,
                                                                        spread):
    """`test_witness_logic`'s family c at `ALIGNED_ON`, rest offset 1.0 (the PURGE leaves
    the rotor three counts behind the window), under gate delays. Committed as a strict
    xfail: the board Step 8g started from certified it under every model here. Since the
    fix `STALL` latches at the PURGE's own last step. Since NB the PURGE is family c's
    5-step tap after the session's PRIME (`W.purge_tap`): on NB a PURGE held through the
    index from power-on ends without its park, so it never forms family c. Since Step 9n fix
    round 1 also with the input filters at either end of their spread."""
    with using(timed(model_name, 0, SPREADS.get(spread))):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=1.0)
        W.purge_tap(bench)
        behind = W.counts_behind_the_window(bench)
        assert behind == 3, f"the PURGE left the rotor {behind} counts behind, not 3"
        stalled = bench.sim.net["STALL"]
        _r, fall, turned = bench.dose(1, rotor=W.rotor_creep_in(behind, t_re),
                                      idle_tail=260)
    assert fall is None, (
        f"under {model_name}, after a PURGE, a dose that crept three counts in at {t_re} "
        f"was CERTIFIED (fall at {fall}) having turned {turned:.4f} rev"
    )
    assert stalled, f"under {model_name} the PURGE's last step did not latch STALL"


@pytest.mark.parametrize("spread", [None, "Z early", "Z late"])
@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_families_b_and_c_controls_are_refused_under_every_model(graph, model_name, spread):
    """The two controls under gate delays, at t_re 215.5: family b's creep with no settle
    before it, and family c's creep after the PURGE and a PRIME. Both refused under every
    model on the placed board, and on any fix, with the filters alike or spread."""
    with using(timed(model_name, 0, SPREADS.get(spread))):
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=0.0)
        _r, fall_b, _t = bench.dose(1, rotor=W.rotor_creep_in(1, 215.5), idle_tail=260)
        bench = W.Bench(graph, W.ALIGNED_ON, release_phase=0.37, rest_offset=1.0)
        W.purge_tap(bench)
        bench.prime(release_phase=0.37)
        _r, fall_c, _t = bench.dose(1, rotor=W.rotor_creep_in(3, 215.5), idle_tail=260)
    assert fall_b is None and fall_c is None, (
        f"under {model_name}: family b's control {'certified' if fall_b else 'refused'}, "
        f"family c's control {'certified' if fall_c else 'refused'}"
    )


@pytest.mark.parametrize("model_name", sorted(DELAY_MODELS))
def test_negative_control_without_near_the_timed_model_certifies_both_families(
        graph, model_name):
    """Step 8g's own control under gate delays: with NEAR's input tied off
    (`W.without_near`, logically the board Step 8g started from), family b and family c --
    the two cases above, at t_re 215.5 -- are CERTIFIED under every delay model. So the
    refusals above are NEAR's doing under delays too, not something a delay model adds."""
    board = W.without_near(graph)
    with using(timed(model_name)):
        got_b = W.family_b(board, W.ALIGNED_ON, 0.0, 1, 215.5)
        got_c = W.family_c(board, W.ALIGNED_ON, 1.0, 215.5)
    assert got_b is not None and got_c is not None and got_c[3] == 3
    assert got_b[1] is not None and got_c[1] is not None, (
        f"under {model_name}, without NEAR, family b was "
        f"{'certified' if got_b[1] is not None else 'refused'} and family c "
        f"{'certified' if got_c[1] is not None else 'refused'}; both must certify for this "
        f"control to show what NEAR is for"
    )


# MEASURED (NB placement review 1, M6, and fix round 1): where a healthy dose straight after
# the session's PRIME and a 5-step PURGE tap is REFUSED, under the timed models. The zero-delay
# pin (`W.test_p_prime_after_purge_a_healthy_dose_straight_after_a_purge_is_refused`) refuses
# at every rest but on 0.5 / before 3.5: there the tap from a rest IN the window (on 0.0,
# before 3.0) wins the race between its first reverse step and PARK's set, so `STALL` latches
# and the park is aborted. Under every timed model that race goes the other way: the tap's
# park runs (195 steps) and ends in the window, and the dose straight after is certified.
PURGE_TAP_REFUSED_TIMED = {W.ALIGNED_ON: [1.0, 1.5, 2.0, 2.5, 3.0, 3.5],
                           W.ALIGNED_BEFORE: [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]}


@pytest.mark.parametrize("model_name", ["typ", "max+tw", "uniform12+tw"])
@pytest.mark.parametrize("idx_start", [W.ALIGNED_ON, W.ALIGNED_BEFORE])
def test_p_prime_after_purge_under_the_timed_models(graph, model_name, idx_start):
    """P-PRIME-AFTER-PURGE's pin, timed (NB placement review 1, M6). A healthy dose straight
    after the session's PRIME and a 5-step PURGE tap is refused exactly where the tap left
    `STALL` latched, at the pinned rests, and the PRIME the premise requires recovers every
    one. The rests differ from the zero-delay pin at on 0.0 and before 3.0 only, where a
    zero-delay settle decides a race the timed models decide the other way -- the
    "Wrong model" class of docs/verifying-the-witness.md, recorded here so that neither
    model's answer is reported as the board's alone."""
    refused = []
    with using(timed(model_name)):
        for rest_offset in W.REST_OFFSETS:
            bench = W.Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
            W.purge_tap(bench)
            stalled = bench.sim.net["STALL"]
            _r, fall, turned = bench.dose(1)
            # Step 9p (BL-45): where the tap left STALL latched the ARM gate is closed and the
            # dose is held, never started; elsewhere it runs its revolution.
            assert turned == pytest.approx(0.0 if stalled else 1.0, abs=0.001)
            assert (fall is None) == stalled, (
                f"{model_name}, rest {rest_offset}: refused {fall is None} but STALL {stalled}")
            if fall is None:
                refused.append(rest_offset)
            bench.prime(release_phase=0.37)
            _r, fall, turned = bench.dose(1)
            assert fall is not None, f"{model_name}, rest {rest_offset}: the PRIME did not recover"
    assert refused == PURGE_TAP_REFUSED_TIMED[idx_start], (
        f"{model_name}: a healthy dose straight after a PURGE tap is refused at {refused}, "
        f"not the pinned {PURGE_TAP_REFUSED_TIMED[idx_start]}"
    )


# ---------------------------------------------------------------------------
# 10. NEAR's PRICE (Task 9d Step 8g, NB, ruling R-L43), on the committed rotor-lag axis, at
#     the three stops a ring follows -- a dose's, a PRIME park's and a PURGE's park followed
#     by the PRIME P-PRIME-AFTER-PURGE requires -- with monotone settles as well as rings
#     (the NB review, I3 and condition 3), and the PURGE behaviour NB changes (condition 4).
#     W''s price pin stood here until NB; W' is now `W.with_w_prime`, a negative control.
# ---------------------------------------------------------------------------

def arming_on_the_index_tick(graph):
    """Step 8g's option B, as a netlist copy of the placed board, for comparison only:
    NEAR's input to `DA_OR_NEAR` moved from `NEAR_N` to `IDX_TICK_N`, so the samplers stay
    armed for as long as the honoured crossing's tick stands -- across the whole gap between
    doses. Not placed (Jake chose W' on 2026-11-07, and NB replaced it under R-L43); kept so
    the price NB was chosen on stays a measured comparison."""
    return W.rewired(W.without_gl(graph), {W._arm_input(graph, "NEAR_N"): "IDX_TICK_N"})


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
    """THE DOSE STOP: PRIME, 50 ms for a lagging rotor to finish its last park step, a
    ringing N = 1 dose, the 50 ms gap, then a healthy N = 1 dose. Returns (first certified,
    next certified)."""
    with using(model):
        bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                        rotor_lag=lag)
        bench.idle(50)
        first = bench.dose(1, rotor=stop_ring(amp, period), idle_tail=int(6 * period) + 60)
        bench.idle(50)
        second = bench.dose(1, idle_tail=60)
    return first[1] is not None, second[1] is not None


def park_ring(bench, amp, period):
    """The same ring, started at the end of the last step of a PRIME (or PURGE) park rather
    than a dose's: STEP_CLK running, no STEP, ending at rest, then the 50 ms gap. Step 8g fix
    review 1's I1 found W' losing the next dose to it at nearly every rest."""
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
    """THE PRIME PARK STOP (and, with `purge_first`, THE PURGE PARK STOP THEN THE PRIME):
    power on, [a PURGE held through the index, with the same ring at its stop, and the
    PRIME P-PRIME-AFTER-PURGE requires,] a PRIME released at 0.37, the park's stop ring,
    50 ms, a healthy N = 1 dose. Returns (STALL after the ring, next dose certified)."""
    with using(model):
        bench = W.Bench(board, idx_start, park=False, rest_offset=rest_offset, rotor_lag=lag)
        if purge_first:
            bench.prime(release_phase=0.37, purge=True)
            park_ring(bench, amp, period)
        bench.prime(release_phase=0.37)
        park_ring(bench, amp, period)
        stalled = bench.sim.net["STALL"]
        nxt = bench.dose(1, idle_tail=60)
    return stalled, nxt[1] is not None


def settle_back(bench, counts):
    """The rotor drifts back `counts` over 5 ms from where it rests and stays there, then the
    50 ms gap: STEP_CLK running, no STEP."""
    rest = bench.commanded
    n = 5 * W.NSUB
    for j in range(1, n + 1):
        bench._sub((j - 1) % W.NSUB < W.NSUB // 2, False, False, rest - counts * j / n)
    bench.idle(50)


def settle_then_next_dose(board, model, idx_start, rest_offset, lag, counts, stop):
    """A MONOTONE SETTLE rather than a ring (the NB review, I3), at the three stops the rings
    are priced at: after a dose's stop (`stop` "d"), after the PRIME park's ("p"), or ("u")
    from power-on after a PURGE held through the index AND after the PRIME
    P-PRIME-AFTER-PURGE requires -- the same settle at both stops, as `prime_ring_then_dose`
    rings at both. The rotor drifts back `counts` over 5 ms and stays there; 50 ms later a
    healthy dose. Returns (next certified, where the rotor rested at the last stop before
    its settle, in counts past the window's start)."""
    with using(model):
        if stop == "u":
            bench = W.Bench(board, idx_start, park=False, rest_offset=rest_offset,
                            rotor_lag=lag)
            bench.prime(release_phase=0.37, purge=True)
            settle_back(bench, counts)
            bench.prime(release_phase=0.37)
            bench.idle(50)
        else:
            bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                            rotor_lag=lag)
            bench.idle(50)
            if stop == "d":
                bench.dose(1, idle_tail=60)
        rest = bench.shaft - W.window_start(bench)
        settle_back(bench, counts)
        nxt = bench.dose(1, idle_tail=60)
    return nxt[1] is not None, rest


RING_RESTS = [(name, idx, off) for name, idx in (("on", W.ALIGNED_ON),
                                                  ("before", W.ALIGNED_BEFORE))
              for off in W.REST_OFFSETS_UNIFORM]
NEAR_LAGS = [0, 8, 16]
SMALL_RING_AMPS = [0.25, 0.5, 0.75, 1.0]
# MEASURED on the placed board, typ: the (alignment, rest) points at which NB loses the next
# dose to a 2-step ring of 0.25-1 count at the dose stop or the PRIME park's stop, and the
# board without NEAR keeps it. Never at `ALIGNED_ON`, whose window state is A = B: there channel B's first forward edge after the window is one count
# above it, and any backward crossing from there re-enters the window, which every board
# refuses. At `ALIGNED_BEFORE` (A != B) that edge coincides with Z's fall and is ignored, so
# NEAR's reach is a count longer -- the "U-half" band of the design pass.
NEAR_RING_EXTRA = {
    0: [("before", 0.625), ("before", 0.875), ("before", 1.125), ("before", 1.375)],
    8: [("before", 0.625), ("before", 0.875), ("before", 1.125), ("before", 1.375)],
    16: [("before", 1.125), ("before", 1.375)]}


@pytest.mark.parametrize("lag", NEAR_LAGS)
def test_the_price_of_near_is_nothing_at_an_a_equals_b_index_and_a_band_elsewhere(graph,
                                                                                  lag):
    """WHAT NB COSTS, against the board Step 8g started from (`W.without_near`), at the dose
    stop and at the PRIME park's stop: a 2 ms stop ring of 0.25, 0.5, 0.75 and 1 count, at
    every uniform rest offset at both alignments, typ, with the rotor `lag` sub-ticks late.
    PINNED:
      * NB never certifies a dose the board without NEAR refuses: NEAR only adds arming.
      * At `ALIGNED_ON` (A = B at the index) NB loses nothing the board without NEAR keeps,
        at either stop and every lag.
      * At `ALIGNED_BEFORE` (A != B) NB loses more only at the pinned rests: 1.625 to 2.375
        counts past the window, for rings of under a count. That band also needs the
        encoder's Z to fall no more than a few ns ahead of B at the window's upper edge
        (the NB review, M1); if it leads by more, the band is not there.
      * The PRIME park's ring is where W' lost the next dose at nearly every rest (fix
        review 1, I1, in section 11's control); on NB it costs the same band as the dose's.
    The full grid (amplitudes to 2 counts, periods 2 and 4 ms, the PURGE stop too, and
    option B) is the slow test below."""
    boards = {"placed": graph, "no near": W.without_near(graph)}
    extra = set()
    for name, idx_start, rest_offset in RING_RESTS:
        for amp in SMALL_RING_AMPS:
            v = {}
            for bname, board in boards.items():
                dose = ring_then_next_dose(board, timed("typ"), idx_start, rest_offset, lag,
                                           amp, 2.0)
                park = prime_ring_then_dose(board, timed("typ"), idx_start, rest_offset, lag,
                                            amp, 2.0)[1]
                v[bname] = dose + (park,)
            for i, which in enumerate(("ringing", "next after the dose stop",
                                       "next after the PRIME park stop")):
                assert not (v["placed"][i] and not v["no near"][i]), (
                    f"lag {lag}, {name} {rest_offset}, {amp}: the placed board CERTIFIED the "
                    f"{which} dose that the board without NEAR refused"
                )
                if v["no near"][i] and not v["placed"][i]:
                    extra.add((name, rest_offset))
    assert sorted(extra) == NEAR_RING_EXTRA[lag], (
        f"lag {lag}: NEAR loses a dose the board without it keeps at {sorted(extra)}, not "
        f"the pinned {NEAR_RING_EXTRA[lag]}"
    )


# MEASURED, typ (fix round 1, M3: three stops at lags 0, 8 and 16): where a monotone settle of
# 0.5-1.5 counts after the stop costs NB a dose the board without NEAR keeps (the NB review,
# I3), as (alignment, rest offset) per (lag, stop). NEAR stays armed over the counts above the
# window that its reach covers for as long as the rotor stays there, so a later backward drift
# across the next count boundary latches STALL. W' had expired by then. The "u" stop's rest
# OFFSETS differ because the PURGE's own settle moves the rotor's sub-count offset before the
# PRIME; the REST each one is lost from is the same at every stop and lag: 2.125 to 2.875 counts
# past the window's start (NEAR_SETTLE_BAND), half a count beyond the rings' band
# (1.625-2.375, `NEAR_RING_EXTRA`). The same at every lag: at 4 counts a step (Step 9n) a
# rotor 16 sub-ticks late rests one count further on and is still within NEAR's reach. At 8
# counts a step nothing was lost at lag 16.
NEAR_SETTLE_EXTRA = {
    (lag, stop): [("before", off) for off in
                  ((1.625, 1.875, 2.125, 2.375, 2.625, 2.875, 3.125, 3.375) if stop == "u"
                   else (1.125, 1.375, 1.625, 1.875))]
    for lag in (0, 8, 16) for stop in "dpu"}
NEAR_SETTLE_BAND = (2.125, 2.375, 2.625, 2.875)


@pytest.mark.parametrize("stop", ["d", "p", "u"])
@pytest.mark.parametrize("lag", NEAR_LAGS)
def test_the_price_of_near_on_a_slow_settle_is_the_same_before_band(graph, lag, stop):
    """The NB review's monotone settle (I3), at the three stops the rings are priced at (its
    condition 3; NB placement review 1, M3): after the dose's stop, the PRIME park's, or a
    PURGE's then the PRIME's, the rotor drifts back 0.5, 1.0 or 1.5 counts over 5 ms and
    stays; 50 ms later a healthy dose. At `ALIGNED_ON` NB costs nothing the board without
    NEAR does not; at `ALIGNED_BEFORE` it costs the pinned rest offsets, every one of them a
    rest 2.125 to 2.875 counts past the window's start, and it never certifies a dose that
    board refuses."""
    extra = set()
    for name, idx_start, rest_offset in RING_RESTS:
        for counts in (0.5, 1.0, 1.5):
            placed, rest = settle_then_next_dose(graph, timed("typ"), idx_start, rest_offset,
                                                 lag, counts, stop)
            no_near, _r = settle_then_next_dose(W.without_near(graph), timed("typ"),
                                                idx_start, rest_offset, lag, counts, stop)
            assert not (placed and not no_near), (
                f"lag {lag}, {name} {rest_offset}, settle {counts} at {stop}: the placed "
                f"board certified a dose the board without NEAR refused"
            )
            if no_near and not placed:
                extra.add((name, rest_offset))
                assert round(rest, 6) in NEAR_SETTLE_BAND, (
                    f"lag {lag}, {name} {rest_offset}, stop {stop}: a settle from a rest "
                    f"{rest} counts past the window's start cost a dose, outside the band "
                    f"{NEAR_SETTLE_BAND}"
                )
    assert sorted(extra) == NEAR_SETTLE_EXTRA[(lag, stop)], (
        f"lag {lag}, stop {stop}: a slow settle costs NEAR a dose at {sorted(extra)}, not the "
        f"pinned {NEAR_SETTLE_EXTRA[(lag, stop)]}"
    )


RING_AMPS = [0.25, 0.5, 0.75, 1.0, 2.0]
RING_PERIODS = [2.0, 4.0]
# MEASURED, typ, the NB review's grid (`revNB/work/ringspot.py`) on committed code: of 320 runs
# per stop per lag (5 amplitudes x 2 periods x 32 rests), how many lose a dose, per board, and
# the (alignment, rest) points of NB's extra losses against the board without NEAR.
STOP_RING_LOST = {
    0: {"d": {"placed": 212, "no near": 200, "B": 288},     # 66% / 63% / 90%
        "p": {"placed": 160, "no near": 144, "B": 288},     # 50% / 45% / 90%
        "u": {"placed": 160, "no near": 144, "B": 288}},
    8: {"d": {"placed": 119, "no near": 104, "B": 288},
        "p": {"placed": 88, "no near": 72, "B": 288},
        "u": {"placed": 88, "no near": 72, "B": 288}},
    16: {"d": {"placed": 24, "no near": 16, "B": 288},
         "p": {"placed": 24, "no near": 16, "B": 288},
         "u": {"placed": 24, "no near": 16, "B": 288}},
}
# Re-measured at 200 PPR (Step 9n). The amplitudes are in counts, so they are twice the angle they
# were at 400 PPR, where the PRIME stop lost 76 / 10 / 0 at lags 0 / 8 / 16. NB's extra losses: 12 to 16
# runs a stop at lags 0 and 8, 8 at lag 16, all of them at these BEFORE rests.
NEAR_EXTRA_ANY_RING = dict(NEAR_RING_EXTRA)


@pytest.mark.slow  # 3 boards x 3 stops x 320 timed ring runs per lag
@pytest.mark.parametrize("lag", NEAR_LAGS)
def test_the_stop_ring_price_table_at_three_stops(graph, lag):
    """THE PRICE TABLE NB WAS CHOSEN ON, RE-DERIVED FROM COMMITTED CODE: the NB review's ring
    grid (amplitudes 0.25-2 counts, periods 2 and 4 ms, 16 uniform rests at both alignments,
    typ) at the dose stop ("d"), the PRIME park's stop ("p") and a PURGE's park followed by
    the PRIME the procedure requires ("u"), on the placed board, the board without NEAR and
    option B. Pinned: how many runs each loses a dose in; that NB never certifies a dose
    the board without NEAR refuses; and where NB's extra losses fall -- at
    `ALIGNED_BEFORE` only."""
    boards = {"placed": graph, "no near": W.without_near(graph),
              "B": arming_on_the_index_tick(graph)}
    lost = {stop: {b: 0 for b in boards} for stop in "dpu"}
    extra = set()
    for name, idx_start, rest_offset in RING_RESTS:
        for amp in RING_AMPS:
            for period in RING_PERIODS:
                for stop in "dpu":
                    v = {}
                    for b, board in boards.items():
                        if stop == "d":
                            v[b] = all(ring_then_next_dose(board, timed("typ"), idx_start,
                                                           rest_offset, lag, amp, period))
                        else:
                            v[b] = prime_ring_then_dose(board, timed("typ"), idx_start,
                                                        rest_offset, lag, amp, period,
                                                        purge_first=(stop == "u"))[1]
                        lost[stop][b] += not v[b]
                    assert not (v["placed"] and not v["no near"]), (
                        f"lag {lag}, {name} {rest_offset}, {amp}, {period} ms, stop {stop}: "
                        f"the placed board certified a dose the board without NEAR refused"
                    )
                    if v["no near"] and not v["placed"]:
                        extra.add((name, rest_offset))
    assert lost == STOP_RING_LOST[lag], (
        f"lag {lag}: doses lost, of {len(RING_RESTS) * len(RING_AMPS) * len(RING_PERIODS)} "
        f"per stop: {lost}, not the pinned {STOP_RING_LOST[lag]}"
    )
    assert sorted(extra) == NEAR_EXTRA_ANY_RING[lag], (
        f"lag {lag}: NEAR's extra losses fall at {sorted(extra)}, not the pinned "
        f"{NEAR_EXTRA_ANY_RING[lag]}"
    )


# THE SAME GRID AT THE OLD ANGLES (Step 9n Part 1 review, minor 10): the amplitudes halved in counts,
# so each ring turns the rotor through the angle it did at 400 PPR. MEASURED, typ, the PRIME park's
# stop on the placed board: runs of 320 that lose a dose, at lags 0 / 8 / 16. At 400 PPR the same
# angles lost 76 / 10 / 0. So the refusal price rose at equal angle, not only with the grid's units;
# the lag is still in sub-ticks, which are 46.3 us now and were 31.25, so the lags are not equal in
# time, and that part of the comparison stays confounded.
STOP_RING_LOST_OLD_ANGLES = {0: 108, 8: 52, 16: 8}


@pytest.mark.slow  # 3 lags x 320 timed ring runs; about 20 s with -n 12
@pytest.mark.parametrize("lag", NEAR_LAGS)
def test_the_prime_stop_ring_price_at_the_400_ppr_angles(graph, lag):
    lost = 0
    for _name, idx_start, rest_offset in RING_RESTS:
        for amp in [a / 2 for a in RING_AMPS]:
            for period in RING_PERIODS:
                lost += not prime_ring_then_dose(graph, timed("typ"), idx_start, rest_offset, lag,
                                                 amp, period)[1]
    assert lost == STOP_RING_LOST_OLD_ANGLES[lag], (lag, lost)


def purge_run(board, model, idx_start, rest_offset, lag, release_phase, hold_steps):
    """The NB review's PURGE experiment (`revNB/work/purge_mine.py`): the session's PRIME,
    50 ms, then a PURGE -- a tap of `hold_steps` steps, or (None) held for at least a
    revolution to `release_phase` -- and 50 ms for a lagging rotor. Then, on copies: a
    healthy dose straight away, a family-c creep in late if the rotor is within 16 counts
    behind the window, and the PRIME P-PRIME-AFTER-PURGE requires followed by a healthy
    dose. Returns a dict."""
    import copy
    with using(model):
        bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                        rotor_lag=lag)
        bench.idle(50)
        out = {"park": bench.prime(release_phase=release_phase, purge=True,
                                   hold_steps=hold_steps)}
        if lag:
            bench.idle(50)
        out["stall"] = bench.sim.net["STALL"]
        rel = (bench.shaft - idx_start) % W.CPR
        rel = rel - W.CPR if rel > W.CPR / 2 else rel
        b1, b2 = copy.deepcopy(bench), copy.deepcopy(bench)
        out["healthy"] = b1.dose(1, idle_tail=260)[1] is not None
        if -16 < rel < 0:
            r = b2.dose(1, rotor=W.rotor_creep_fraction(0.02 - rel, 215.5), idle_tail=260)
            out["creep"] = r[1] is not None
        bench.idle(50)
        bench.prime(release_phase=0.37)
        bench.idle(50)
        out["stall_after_prime"] = bench.sim.net["STALL"]
        out["recovered"] = bench.dose(1, idle_tail=260)[1] is not None
    return out


# A PURGE ENDS WITHOUT ITS PARK (STALL latched, head stopped where the button was let go)
# whenever its hold carries the rotor back through the index window with NEAR set: PARK's
# both-LOW row (the honoured crossing while the button holds PARK set) holds PARK_N HIGH,
# NEAR arms the samplers, the hold's own reverse out of the window latches STALL in ITS
# both-LOW row, which keeps PARK_R_N LOW -- a loop that lasts until release, when STALL
# sets and clears PARK. On W' the loop ended when the hold expired; NEAR has no time term.
# MEASURED at 200 PPR (Step 9n), typ: of the PURGEs below, how many end aborted, by lag.
# Holds 42 / 46 / 50 of 64 (66 / 72 / 78 %), taps 0 / 8 / 24 of 32 (0 / 25 / 75 %) at lags
# 0 / 8 / 16, since Step 9n fix round 1's encoder input filter (42 / 44 / 48 and 0 / 4 / 20 before
# it). Where the crossing falls on a step-clock edge the outcome depends on the encoder-to-clock
# phase, which nothing on the board sets, and the filter's 46-61 ns (typ) moved that phase; see
# test_the_two_models_agree_on_every_park. At 400 PPR, the NB review's figures, they were
# 69 / 82 / 88 % and 0 / 40 / 80 %. THESE ARE ONE PHASE'S COUNTS (Step 9n Part 1 re-review, N3):
# they are measured at zero skew, and on a board the PURGEs whose crossing falls on a clock edge
# split by phase, either way. Both ways are safe: the PURGE parks at the index with STALL clear,
# or it ends without its park with STALL latched, the next dose is refused, and the PRIME clears
# it (the re-review's sweep of 3 987 runs found no third outcome).
PURGE_ABORTED = {0: {"hold": 42, "tap": 0}, 8: {"hold": 46, "tap": 8},
                 16: {"hold": 50, "tap": 24}}


@pytest.mark.parametrize("lag", NEAR_LAGS)
def test_a_purge_whose_hold_passes_the_index_ends_without_its_park(graph, lag):
    """NB's ONE PANEL-BEHAVIOUR CHANGE, PINNED ACROSS LAG (the NB review, I2 and condition 4).
    From a PRIMEd box, PURGEs held for at least a revolution (released at 0.0, 0.15, 0.47
    and 0.8) and taps of 5 and 50 steps, at both alignments and every `REST_OFFSETS` value,
    typ, the rotor `lag` sub-ticks late.
      * Aborted PURGEs (the park did not run and STALL is latched) are pinned per lag. They
        rise with the lag, and taps join holds: a lagging rotor answers the tap after the
        crossing, so even a short tap carries it back through the window.
      * Nothing under-delivered is certified straight after any PURGE: every family-c creep
        is refused.
      * The PRIME that P-PRIME-AFTER-PURGE requires recovers every one: no STALL left, and a
        healthy dose certified.
    The same at lag 0 under max+tw is the slow test below."""
    aborted = {"hold": 0, "tap": 0}
    for idx_start in (W.ALIGNED_ON, W.ALIGNED_BEFORE):
        for rest_offset in W.REST_OFFSETS:
            for kind, rp, hold in (("hold", 0.0, None), ("hold", 0.15, None),
                                   ("hold", 0.47, None), ("hold", 0.8, None),
                                   ("tap", 0.0, 5), ("tap", 0.0, 50)):
                o = purge_run(graph, timed("typ"), idx_start, rest_offset, lag, rp, hold)
                aborted[kind] += o["park"] == 0 and o["stall"]
                assert not o.get("creep"), (
                    f"lag {lag}, {idx_start} {rest_offset}, {kind} {rp}: a family-c creep "
                    f"straight after the PURGE was CERTIFIED"
                )
                assert o["recovered"] and not o["stall_after_prime"], (
                    f"lag {lag}, {idx_start} {rest_offset}, {kind} {rp}: the PRIME after the "
                    f"PURGE did not recover the box (STALL {o['stall_after_prime']})"
                )
    assert aborted == PURGE_ABORTED[lag], (
        f"lag {lag}: of 64 held PURGEs and 32 taps, {aborted} ended without their park, not "
        f"the pinned {PURGE_ABORTED[lag]}"
    )


@pytest.mark.slow  # 120 PURGEs under the slowest delay model, each with three doses after it
def test_a_purge_whose_hold_passes_the_index_ends_without_its_park_at_the_maxima(graph):
    """The test above, at lag 0, under datasheet maxima with the 20 ns pulse-width floor
    (max+tw): the same 42 of 64 held PURGEs and 0 of 32 taps end without their park, no family-c creep is
    certified, and the PRIME recovers every one."""
    aborted = {"hold": 0, "tap": 0}
    for idx_start in (W.ALIGNED_ON, W.ALIGNED_BEFORE):
        for rest_offset in W.REST_OFFSETS:
            for kind, rp, hold in (("hold", 0.0, None), ("hold", 0.15, None),
                                   ("hold", 0.47, None), ("hold", 0.8, None),
                                   ("tap", 0.0, 5), ("tap", 0.0, 50)):
                o = purge_run(graph, timed("max+tw"), idx_start, rest_offset, 0, rp, hold)
                aborted[kind] += o["park"] == 0 and o["stall"]
                assert not o.get("creep"), f"{idx_start} {rest_offset} {kind} {rp}: creep certified"
                assert o["recovered"] and not o["stall_after_prime"]
    assert aborted == {"hold": 42, "tap": 0}, f"max+tw, lag 0: {aborted} ended without the park"


# ---------------------------------------------------------------------------
# 11. THE CASES W' FAILED AND NB PASSES (Task 9d Step 8g, NB, ruling R-L43), committed as
#     strict xfails on W' before NB's circuit, and passing since -- two in the certify
#     direction (the dwell in the lower gap and the NB review's random hunt), one in the cost
#     direction (the PRIME park's ring) -- with their negative controls.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("idx_start, rest_offset, lo, wait", W.INDEX_EDGE_DWELL_CASES)
def test_a_dwell_in_the_lower_gap_then_a_backward_exit_is_refused_under_typ(
        graph, idx_start, rest_offset, lo, wait):
    """`test_witness_logic`'s two-stage dwell (fix review 1, I2) under datasheet typicals:
    W' certified every case, having turned 1/800 rev. NB refuses each with `STALL` latched
    by the backward exit, before the dose."""
    with using(timed("typ")):
        bench, fall, turned = W.two_stage_dwell(graph, idx_start, rest_offset, lo, wait)
    assert fall is None, (
        f"under typ, Z's lower edge {lo} inside the window's count: a {wait} ms dwell in the "
        f"gap and a backward exit was CERTIFIED having turned {turned:.6f} rev"
    )
    assert bench.stall_before_the_dose, "refused, but the backward exit did not latch STALL"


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
    1592: dict(lag=1, lo=0.02, hi=0.0, idx=W.ALIGNED_BEFORE, rest=3.5, start="prime_purge",
               rp=0.12922388654141748,
               segs=[(0.8400254637697384, 0.125, 0), (0.005573139520488546, 0.125, 50),
                     (-2.45897268109953, 0.125, 50), (-1.6776582695826279, 0.02, 1),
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


@pytest.mark.parametrize("seed", sorted(HUNT_CASES))
def test_the_nb_reviews_hunt_cases_are_refused(graph, seed):
    """THE TWO RECORDED SCENARIOS of the NB review's hunt that W' certified at full speed,
    each with `Z`'s lower edge 0.02 count inside the window's count. Seed 1592: a PRIME, a
    PURGE whose park ends in `Z`, a short move up and back into the lower gap, 50 ms there
    (W''s hold expired), then a slow walk back across the window's lower A/B boundary and
    in again to just below it. Seed 1269: a PURGE from power-on whose park ended in the
    lower gap, then the same backward walk. A dose that creeps a tenth of a count into `Z`
    late was then CERTIFIED on W', having turned about 1/1000 rev. NB refuses both with
    `STALL` latched before the dose: seed 1592 by the backward walk across the boundary
    (NEAR still set from the PURGE's park), seed 1269 already at power-on (NEAR seeded set),
    which its PURGE -- held through the index -- does not clear."""
    bench, fall, turned = hunt_case(graph, HUNT_CASES[seed])
    assert turned < 0.01
    assert fall is None, (
        f"hunt seed {seed}: a dose that turned {turned:.6f} rev was CERTIFIED (fall at {fall})"
    )
    assert bench.stall_before_the_dose, f"hunt seed {seed}: refused, but not by STALL"


# Where W' lost the next dose to a one-count, 2 ms ring at the PRIME park's stop and the
# board before Step 8g keeps it (fix review 1, I1; measured at lags 0 and 8, typ).
PRIME_RING_W_PRIME_LOSES = [
    pytest.param(idx, off, lag, id=f"{name}-{off}-lag{lag}")
    for name, idx, off, lag in (("on", W.ALIGNED_ON, 2.375, 0), ("on", W.ALIGNED_ON, 3.625, 0),
                                ("before", W.ALIGNED_BEFORE, 1.375, 0),
                                ("before", W.ALIGNED_BEFORE, 2.625, 0),
                                ("on", W.ALIGNED_ON, 0.125, 8),
                                ("before", W.ALIGNED_BEFORE, 2.125, 8))]


@pytest.mark.parametrize("idx_start, rest_offset, lag", PRIME_RING_W_PRIME_LOSES)
def test_a_one_count_ring_at_the_prime_parks_stop_costs_no_dose(graph, idx_start,
                                                                 rest_offset, lag):
    """THE COST CASE W' FAILED (Step 8g fix review 1, I1): a one-count, 2 ms stop ring at
    the end of a PRIME park -- the stop every session starts from -- then a healthy dose.
    The board before Step 8g keeps it (it is not armed after a standalone park), and so does
    NB: the ring's backward excursion re-enters or stays above the window and never crosses
    the window's lower boundary, and NEAR is cleared only by forward motion, not consulted
    by time. W' armed from the park's crossing until the second STEP_CLK edge after `Z`
    fell, the ring's backward count latched `STALL`, and the dose was refused -- and a second
    PRIME rang the same way, so on W' the box could not be primed into a certifying state."""
    stalled, certified = prime_ring_then_dose(graph, timed("typ"), idx_start, rest_offset,
                                              lag, 1.0, 2.0)
    assert certified and not stalled, (
        f"lag {lag}: a one-count 2 ms ring at the PRIME park's stop lost the next healthy dose"
    )


def test_negative_control_w_prime_and_a_near_that_never_clears_fail_the_new_cases(graph):
    """NB's OWN NEGATIVE CONTROLS for section 11. On W' rebuilt from the same parts
    (`W.with_w_prime`), every case above fails again: the dwell in the lower gap and both
    hunt scenarios are CERTIFIED having turned a fraction of a count, and the PRIME park's
    ring loses the next dose. With NB's clear path removed (`W.near_never_clears`: NEAR's
    clocks on GND), the certify cases stay refused -- that board arms more, never less --
    but the PRIME park's ring loses the dose again, so the cost case is NB's clear path's
    doing. Without NEAR at all (`W.without_near`) the certify cases are certified too."""
    w_prime, never, without = (W.with_w_prime(graph), W.near_never_clears(graph),
                               W.without_near(graph))
    for idx_start, rest_offset, lo, wait in [p.values for p in W.INDEX_EDGE_DWELL_CASES]:
        for board, label in ((w_prime, "W'"), (without, "without NEAR")):
            with using(timed("typ")):
                _b, fall, _t = W.two_stage_dwell(board, idx_start, rest_offset, lo, wait)
            assert fall is not None, (
                f"{label}: the dwell case {idx_start} {rest_offset} lo {lo} {wait} ms was "
                f"refused, so this control no longer reproduces what NB closes"
            )
        with using(timed("typ")):
            _b, fall, _t = W.two_stage_dwell(never, idx_start, rest_offset, lo, wait)
        assert fall is None, "a NEAR that never clears certified a dwell case"
    for seed, sc in HUNT_CASES.items():
        for board, label in ((w_prime, "W'"), (without, "without NEAR")):
            _b, fall, _t = hunt_case(board, sc)
            assert fall is not None, f"{label}: hunt seed {seed} was refused"
    for idx_start, rest_offset, lag in [p.values for p in PRIME_RING_W_PRIME_LOSES]:
        for board, label in ((w_prime, "W'"), (never, "NEAR never clearing")):
            _s, certified = prime_ring_then_dose(board, timed("typ"), idx_start, rest_offset,
                                                 lag, 1.0, 2.0)
            assert not certified, (
                f"{label}: the PRIME park's ring at {idx_start} {rest_offset} lag {lag} cost "
                f"no dose, so this control no longer shows what NB's clear path buys"
            )
        # and the point's other premise (NB placement review 1's nit): the board without
        # NEAR keeps the dose here, so a loss at this point is the arming's doing
        _s, certified = prime_ring_then_dose(without, timed("typ"), idx_start, rest_offset,
                                             lag, 1.0, 2.0)
        assert certified, (
            f"without NEAR: the PRIME park's ring at {idx_start} {rest_offset} lag {lag} lost "
            f"the dose, so the point does not isolate what NEAR's arming costs"
        )


# ---------------------------------------------------------------------------
# 12. THE SUB-COUNT RESIDUAL REACHED BY A PARK ALONE (NB placement review 1, I2; its fix
#     round 1). P-INDEX's residual needs only the rotor at rest INSIDE the window's A/B count
#     with `Z` LOW, and a creep of a fraction of a count into `Z` at v >= 192. test_witness_logic's
#     `test_the_sub_count_residual_is_refused_by_gl_and_certified_without_it` pins the
#     SETTLE route (`sub_count_settle`). The board's own parks
#     reach it too, with no motion between doses at all:
#       "prime"  the session's PRIME park stops on the step in which the rotor reaches the
#                window, and with `Z`'s UPPER edge inside the window's count that step can
#                end in the UPPER GAP (`Z` has already fallen, no A/B edge yet). A stalled
#                rotor that sags BACK a fraction of a count re-enters `Z`.
#       "purge"  a PURGE's reverse park (here a 5-step tap after the PRIME) can end in the
#                LOWER GAP, with `Z`'s lower edge inside the count; a stalled rotor that
#                creeps FORWARD a fraction of a count re-enters `Z`.
#     Every board before Step 9n Part 1b certified both: NB (`W.without_gl`), the board
#     without NEAR, and the real netlist Step 8g started from. NEAR cannot see them -- no count
#     boundary is crossed -- and they were not NB's: the size is the residual's. Both parks leave the rotor there at rotor lags of
#     0-7 sub-ticks at 200 PPR (Step 9n; at 400 PPR it was 0-3, NB fix round 1's re-review
#     having swept 0-16), none at 8 or more, where the park issues one more step -- and the
#     generator puts a real rotor at 3-29, so lags 3 to 7 are in range. Pinned at lags 0, 3,
#     4, 7, 8, 9 and 16 (Step 9n Part 1 review, minor 8: the reviewer's sweep found 5 and 6
#     forming as 4 does and 9-15 forming none; 9 is the guard on the range's end). G (spec
#     Sec.6.1) was simulated against them, not placed. GL IS PLACED (Step 9n Part 1b, the
#     owner's ruling of 2026-12-13) and refuses every formed point: the park left Z with no
#     forward B edge of each polarity after it, so L is still set when the creep raises Z, and
#     the v >= 192 term is withheld. The fourth route, the approach from above with NEAR
#     clear, is pinned in test_witness_logic. These tests pin both halves: GL refuses, and the
#     same board without GL (and the real pre-8g netlist) certifies.
# ---------------------------------------------------------------------------

pre_8g = W.pre_8g        # the real a4ce7c0 netlist, read out of git (module-scoped fixture)


def park_into_a_gap(board, model, route, offset, idx_start, rest_offset, lag):
    """The board's own park(s), from the Bench's PRIME at `rest_offset`: "prime" stops there;
    "purge" adds `W.purge_tap`. `Z`'s upper (prime) or lower (purge) edge sits `offset` counts
    inside the window's A/B count. Returns (bench, rel), `rel` the rotor's rest in counts
    from the window's lower A/B boundary, with the bench at rest 50 ms later."""
    edges = (offset, 0.0) if route == "purge" else (0.0, -offset)
    with using(model):
        bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                        rotor_lag=lag, index_edges=edges)
        if lag:
            bench.idle(50)
        if route == "purge":
            W.purge_tap(bench, lag)
        bench.idle(50)
    return bench, bench.shaft - W.window_start(bench)


def in_the_gap(bench, rel, route, offset):
    """At rest inside the window's A/B count with `Z` LOW, in the gap `route` reaches."""
    if W.in_index(bench):
        return False
    return (1 - offset) <= rel < 1 if route == "prime" else 0 <= rel < offset


def creep_into_z(bench, rel, route, offset, t_re=215.5):
    """A stalled dose whose rotor, at `t_re`, creeps 0.02 count past the `Z` edge of the gap
    it rests in: BACKWARD out of the upper gap, FORWARD out of the lower. Returns (fall,
    turned); the creep is under one count, so a fall certifies an under-delivered dose."""
    d = -((rel - (1 - offset)) + 0.02) if route == "prime" else (offset - rel) + 0.02
    bench.stall_before_the_dose = bench.sim.net["STALL"]
    bench.homed_before_the_dose = bench.sim.net["IDX_TICK"]
    _r, fall, turned = bench.dose(1, rotor=lambda t: 0.0 if t < t_re else d, idle_tail=260)
    assert abs(turned) < 1.0 / W.CPR
    return fall, turned


PARK_GAP_RESTS = [(name, idx, off) for name, idx in (("on", W.ALIGNED_ON),
                                                      ("before", W.ALIGNED_BEFORE))
                  for off in sorted(set(W.REST_OFFSETS_UNIFORM + [0.0, 0.5, 0.9, 3.0, 3.5,
                                                                  3.9]))]
# MEASURED at 200 PPR (Step 9n), typ: (route, offset) -> {lag: the (alignment, rest) points at
# which the park leaves the rotor in the gap}. Every formed point is REFUSED by GL and CERTIFIED
# on the board without it and on the pre-8g board (Step 9n Part 1b).
# IT FORMS AT LAGS 0 TO 7, and at 8 and 16 nowhere; at 400 PPR it stopped at 3, because the
# window was crossed in half the time. The PRIME park leaves the rotor at 0.875 or 0.9 count
# into the window's count at those rests, so it needs the upper edge at least 0.1 count early;
# the PURGE tap leaves it on or 0.125 above the window's lower A/B boundary, so any late lower
# edge is enough.
_GAP_LAGS = (0, 3, 4, 7)
_NONE = {8: [], 9: [], 16: []}
PARK_GAP_FORMS = {
    ("prime", 0.125): {lag: [("before", 3.875), ("before", 3.9), ("on", 0.875), ("on", 0.9)]
                       for lag in _GAP_LAGS} | _NONE,
    ("prime", 0.25): {lag: [("before", 3.875), ("before", 3.9), ("on", 0.875), ("on", 0.9)]
                      for lag in _GAP_LAGS} | _NONE,
    ("purge", 0.02): {lag: [("before", 3.0), ("on", 0.0)] for lag in _GAP_LAGS} | _NONE,
    ("purge", 0.125): {lag: [("before", 3.0), ("on", 0.0)] for lag in _GAP_LAGS} | _NONE,
    ("purge", 0.25): {lag: [("before", 3.0), ("before", 3.125), ("on", 0.0), ("on", 0.125)]
                      for lag in (0, 3, 4)}
    | {7: [("before", 3.0), ("on", 0.0)]} | _NONE,
}


@pytest.mark.parametrize("route, offset", sorted(PARK_GAP_FORMS))
def test_the_sub_count_residual_reached_by_a_park_is_refused_by_gl(graph, pre_8g, route,
                                                                   offset):
    """THE RESIDUAL WITH NO SETTLE (NB placement review 1, I2), CLOSED BY GL (Step 9n Part 1b).
    At rotor lags 0, 3, 4, 7, 8, 9 and 16, typ: where the park leaves the rotor in the gap,
    `STALL` is clear, `IDX_TICK` stands (HOMED reads true), and a creep of a fraction of a
    count into `Z` -- under one count turned -- is REFUSED by the placed board. The same board
    without GL (`W.without_gl`, logically ba9a1fa's NB), the board without NEAR or GL, and the
    real netlist Step 8g started from (`W.PRE_8G`, where this checkout has git history)
    CERTIFY it at every formed point: that pair is the control showing the refusal is GL's.
    Where the pinned lists say the park does not leave the rotor in the gap (lags 8, 9 and 16),
    it does not, on any board. On the PURGE route, the PRIME that P-PRIME-AFTER-PURGE requires
    still refuses the same creep, so that premise is no longer load-bearing for this route."""
    no_gl = W.without_gl(graph)
    others = [("without GL", no_gl, W.EXPECTED_PARTS),
              ("without NEAR or GL", W.without_near(no_gl), W.EXPECTED_PARTS)]
    if pre_8g is not None:
        others.append(("pre-8g " + W.PRE_8G, pre_8g, W.PRE_8G_PARTS))
    formed = {}
    for lag in sorted(PARK_GAP_FORMS[(route, offset)]):
        formed[lag] = []
        for name, idx_start, rest_offset in PARK_GAP_RESTS:
            bench, rel = park_into_a_gap(graph, timed("typ"), route, offset, idx_start,
                                         rest_offset, lag)
            if not in_the_gap(bench, rel, route, offset):
                continue
            formed[lag].append((name, rest_offset))
            fall, turned = creep_into_z(bench, rel, route, offset)
            assert fall is None, (
                f"{route} {offset}, lag {lag}, {name} {rest_offset}: the park left the rotor "
                f"in the gap and GL CERTIFIED the creep into Z, turned {turned:.6f} rev"
            )
            assert not bench.stall_before_the_dose and bench.homed_before_the_dose
            for label, board, parts in others:
                with W.simulating(parts):
                    b2, rel2 = park_into_a_gap(board, timed("typ"), route, offset, idx_start,
                                               rest_offset, lag)
                assert rel2 == pytest.approx(rel) and in_the_gap(b2, rel2, route, offset), (
                    f"{label}: the park did not leave the rotor where GL's did")
                fall2, _t = creep_into_z(b2, rel2, route, offset)
                assert fall2 is not None, (
                    f"{route} {offset}, lag {lag}, {name} {rest_offset}: {label} refused "
                    f"the residual too, so this point does not show what GL closes"
                )
            if route == "purge":
                bench, rel = park_into_a_gap(graph, timed("typ"), route, offset, idx_start,
                                             rest_offset, lag)
                bench.prime(release_phase=0.37)
                bench.idle(50)
                d = (offset - rel) + 0.02
                _r, fall, _t = bench.dose(1, rotor=lambda t: 0.0 if t < 215.5 else d,
                                          idle_tail=260)
                assert fall is None, (
                    f"{route} {offset}, lag {lag}, {name} {rest_offset}: after the PURGE "
                    f"and the PRIME P-PRIME-AFTER-PURGE requires, the same creep was "
                    f"certified"
                )
    formed = {lag: sorted(points) for lag, points in formed.items()}
    assert formed == PARK_GAP_FORMS[(route, offset)], (
        f"{route} {offset}: the park leaves the rotor in the gap at {formed}, not the pinned "
        f"{PARK_GAP_FORMS[(route, offset)]}"
    )


def seeded_timed(model, near_seed):
    """`timed(model)` with NEAR's two stages powering up in `near_seed` (Q of stage 1, Q of
    stage 2) instead of the all-HIGH seed -- the timed twin of `W.seeded`."""
    base = timed(model)

    class _Seeded(base):
        def __init__(self, g):
            TimedSim.__init__(self, g, W.WITNESS_NETS, delays=DELAY_MODELS[model][0],
                              tw_min=DELAY_MODELS[model][1])
            ref1, _m = W.dff_unit(g, "NEAR_1")
            for unit, q in zip((1, 2), near_seed):
                self.ff[(ref1, unit)] = (q, not q)
            self.initialize()
    return _Seeded


# NB placement review 1's family-c hunt (`famc_hunt.py`, 3 000 seeds): 19 runs certified an
# under-delivered dose on NB, all by the PURGE route, and the real pre-8g netlist certified
# the same 19. A representative nine, by seed, covering every PURGE shape that produced one
# (taps, holds, an aborted hold then a tap, two taps, tap-PRIME-tap), both starts (the
# session's PRIME, and power-on with NEAR seeded clear), lags 0 and 2, every delay model that
# produced one, and one with a 0.5-count settle after the PURGE. Each scenario's fields are
# the hunt's own.
PARK_HUNT_CASES = {
    570: dict(model="typ", lag=0, align="ON", rest=0.0, start="primed", op=("tap", 20),
              edges=(0.125, 0.0), settle=0, t_re=215.5),
    1907: dict(model="typ", lag=0, align="BEFORE", rest=3.0, start="pon_CC", op=("tap", 20),
               edges=(0.02, 0.0), settle=0, t_re=215.5),
    1059: dict(model="typ", lag=0, align="ON", rest=0.0, start="pon_CC",
               op=("abort_tap", 5), rp2=0.6980815503923955, edges=(0.02, 0.0), settle=0,
               t_re=193.5),
    2832: dict(model="typ", lag=2, align="BEFORE", rest=3.0, start="primed",
               op=("abort_tap", 5), rp2=0.5161421409253532, edges=(0.125, 0.0), settle=0,
               t_re=193.5),
    730: dict(model="max+tw", lag=0, align="BEFORE", rest=3.0, start="pon_CC", op=("tap", 3),
              edges=(0.02, 0.0), settle=0, t_re=222.5),
    1410: dict(model="max+tw", lag=2, align="BEFORE", rest=3.0, start="primed",
               op=("tap_tap", 5), edges=(0.02, 0.0), settle=0, t_re=222.5),
    2280: dict(model="max+tw", lag=0, align="ON", rest=0.5, start="primed", op=("hold", 0.47),
               edges=(0.125, -0.125), settle=0.5, t_re=215.5),
    330: dict(model="uniform12+tw", lag=0, align="ON", rest=0.0, start="primed",
              op=("hold", 0.9), edges=(0.125, 0.0), settle=0, t_re=205.5),
    1954: dict(model="zero", lag=2, align="BEFORE", rest=3.0, start="primed",
               op=("tap_prime_tap", 5), edges=(0.125, 0.0), settle=0, t_re=205.5),
}


def park_hunt_case(board, sc, lag=None, seed_near=False):
    """One recorded family-c hunt scenario (NB placement review 1's `famc_hunt.run`), on
    `board`, optionally at another rotor `lag`. `seed_near` seeds NEAR clear at power-on for
    a "pon_CC" start (only NB has NEAR to seed). Returns (fall, turned, bench)."""
    lag = sc["lag"] if lag is None else lag
    idx_start = W.ALIGNED_ON if sc["align"] == "ON" else W.ALIGNED_BEFORE
    if sc["start"] == "pon_CC" and seed_near:
        model = seeded_timed(sc["model"], (False, False))
    else:
        model = W.Sim if sc["model"] == "zero" else timed(sc["model"])
    with using(model):
        if sc["start"] == "primed":
            bench = W.Bench(board, idx_start, release_phase=0.37, rest_offset=sc["rest"],
                            rotor_lag=lag, index_edges=sc["edges"])
        else:
            bench = W.Bench(board, idx_start, park=False, rest_offset=sc["rest"],
                            rotor_lag=lag, index_edges=sc["edges"])
        if lag:
            bench.idle(50)

        def tap(n):
            bench.prime(purge=True, hold_steps=n)
            if lag:
                bench.idle(50)
        kind, arg = sc["op"]
        if kind == "tap":
            tap(arg)
        elif kind == "hold":
            bench.prime(release_phase=arg, purge=True)
            if lag:
                bench.idle(50)
        elif kind == "abort_tap":
            bench.prime(release_phase=sc["rp2"], purge=True)
            bench.idle(50)
            tap(arg)
        elif kind == "tap_tap":
            tap(arg)
            bench.idle(50)
            tap(arg)
        elif kind == "tap_prime_tap":
            tap(arg)
            bench.idle(50)
            bench.prime(release_phase=0.37)
            if lag:
                bench.idle(50)
            tap(arg)
        bench.idle(50)
        if sc["settle"]:
            W.move_between_doses(bench, bench.commanded - sc["settle"], step=0.02)
            bench.idle(50)
        rel = bench.shaft - W.window_start(bench)
        bench.stall_before_the_dose = bench.sim.net["STALL"]
        bench.homed_before_the_dose = bench.sim.net["IDX_TICK"]
        d = (sc["edges"][0] + 0.02) - rel
        rotor = W.rotor_creep_fraction(d, sc["t_re"]) if 0 < d < 64 else (lambda t: 0.0)
        _r, fall, turned = bench.dose(1, rotor=rotor, idle_tail=260)
    bench.rel_start = rel
    return fall, turned, bench


@pytest.mark.parametrize("seed", sorted(PARK_HUNT_CASES))
def test_the_reviews_hunt_reaches_the_residual_by_a_purge_park_and_gl_refuses_it(graph,
                                                                                 pre_8g, seed):
    """THE PURGE ROUTE AS THE REVIEW'S HUNT FOUND IT (NB placement review 1, I2: 19 of 3 000
    family-c scenarios), nine of them by seed, CLOSED BY GL (Step 9n Part 1b). At the
    scenario's own lag the PURGE's park leaves the rotor in the lower gap -- `Z` LOW, `STALL`
    clear, HOMED true, under a tenth of a count above the window's lower boundary -- and the
    creep into `Z` is REFUSED by the placed board. The same board without GL, the board
    without NEAR or GL, and the real netlist Step 8g started from CERTIFY it, having turned
    under one count: the control. At a rotor lag of 8 sub-ticks the placed board refuses the
    same scenario as well."""
    sc = PARK_HUNT_CASES[seed]
    fall, turned, bench = park_hunt_case(graph, sc, seed_near=True)
    assert fall is None, (
        f"seed {seed}: GL CERTIFIED the hunt's residual case, turned {turned:.6f} rev")
    assert 0 <= bench.rel_start < sc["edges"][0], "the PURGE did not leave the rotor in the gap"
    assert not bench.stall_before_the_dose and bench.homed_before_the_dose
    no_gl = W.without_gl(graph)
    boards = [("without GL", no_gl, W.EXPECTED_PARTS),
              ("without NEAR or GL", W.without_near(no_gl), W.EXPECTED_PARTS)]
    if pre_8g is not None:
        boards.append(("pre-8g " + W.PRE_8G, pre_8g, W.PRE_8G_PARTS))
    for label, board, parts in boards:
        with W.simulating(parts):
            fall2, turned2, _b = park_hunt_case(board, sc)
        assert fall2 is not None and abs(turned2) < 1.0 / W.CPR, (
            f"seed {seed}: {label} refused the residual case too, so it does not show what "
            f"GL closes")
    fall8, turned8, _b = park_hunt_case(graph, sc, lag=8, seed_near=True)
    assert fall8 is None, (
        f"seed {seed} at a rotor lag of 8: CERTIFIED (turned {turned8:.6f} rev)")


# ---------------------------------------------------------------------------
# 13. GL's RACE (Step 9n Part 1b). L is set while `Z` is HIGH (both stages' ~SD on ENC_Z_N), and `Z` rises at the very edge
#     U33 samples on. What keeps a healthy crossing honoured is that U33 latches D before L's
#     set reaches it: L's ~Q falls within one HC74 delay of `Z`, but `L_D` cannot rise until
#     the RC node (R212 10k, C207 1 nF C0G) charges from its settled LOW to U7's VT+ -- at
#     least 12.4 us at the short corner as modelled (tau 9.415 us, VOH 4.5 V, VT+ 1.6 V; see
#     `timedsim.RC_NODE`).
#     The envelope that has to fit inside that is the skew between U33's clock and every other
#     reader of `ENCODER_Z` (at most one HC11 transition, 19 ns, TI SCLS084E) plus U33's hold
#     time (0, TI SN74HC74). Measured by moving U33's clock alone LATE by `late` ns: a healthy
#     dose and its successor certify at 2.3 us late -- the floor of the RC's set time from ANY
#     node state, hysteresis-limited: 2.37 us on the 5.5 V row (VT- 1.4 V, VT+ 1.8 V), 2.71 us
#     on the 4.5 V row the short corner models -- under typ, max, max+tw and uniform12+tw, at
#     the short corner. (uniform12 without the pulse-width filter refuses healthy doses at 0 ns
#     on the board with GL and without it alike, as Step 8e found: a property of that delay
#     set, not of GL, so it is not among them.) And the same
#     board with the RC removed (U7's input on L_N directly) refuses at 392 ns late, the old
#     skew-plus-hold envelope, which is why the RC is there. (Swept, first refusal: 13 us at the
#     short corner, 18 us typ, 30 us long; without the RC, 200 ns typ and 392 ns max.)
# ---------------------------------------------------------------------------

GL_LATE_FLOOR_NS = 2300.0


def _late_clock(graph):
    ref, m = W.dff_unit(graph, "IDX_TICK")
    assert graph.pin_net[(ref, m["C"])] == "ENCODER_Z"
    return W.rewired(graph, {(ref, m["C"]): "ZCLK_LATE"})


def _late(model, late, rc_node="short", spread=None):
    base = timed(model, rc_node=rc_node, enc_rc=SPREADS[spread] if spread else None)

    class _Late(base):
        def notify(self, ref, pin, t):
            if self.pin[ref][pin] == "ENCODER_Z":
                self.set_net(t + late, "ZCLK_LATE", self.net.get("ENCODER_Z", False))
            return super().notify(ref, pin, t)
    _Late.__name__ = f"{base.__name__}[U33 clock +{late} ns]"
    return _Late


def _healthy_pair(board, model):
    out = []
    with using(model):
        for idx_start in (W.ALIGNED_ON, W.ALIGNED_BEFORE):
            for rest_offset in (0.5, 2.5):
                for lag in (0, 16):
                    bench = W.Bench(board, idx_start, release_phase=0.37,
                                    rest_offset=rest_offset, rotor_lag=lag)
                    bench.idle(50)
                    r1 = bench.dose(1, idle_tail=60)[1] is not None
                    bench.idle(50)
                    r2 = bench.dose(2, idle_tail=60)[1] is not None
                    out.append(((idx_start, rest_offset, lag), r1 and r2))
    return out


@pytest.fixture(scope="module")
def late_witness_nets():
    W.WITNESS_NETS.add("ZCLK_LATE")
    yield
    W.WITNESS_NETS.discard("ZCLK_LATE")


@pytest.mark.parametrize("spread", [None, "Z early", "Z late"])
@pytest.mark.parametrize("model", ["typ", "max", "max+tw", "uniform12+tw"])
def test_gl_s_rc_holds_l_off_the_index_latch_past_the_race(graph, late_witness_nets, model,
                                                            spread):
    """GL's RACE, MEASURED (section 13): with U33's clock 2.3 us late against every other
    reader of `ENCODER_Z` -- just under the RC's floor from any node state, 2.37 us at 5.5 V
    (2.71 us on the 4.5 V row this short corner models), which is the race margin: 2.37 us /
    19 ns, about 125 times the skew-plus-hold envelope (spec Sec.6.1) -- a healthy dose
    and its successor certify at every point, at the RC's short corner, with the input filters
    alike and at both ends of their spread (the re-review's point for GL: the spread moves the
    encoder-to-clock phase by up to 103 ns, which L's clear by the B edges also sees)."""
    got = _healthy_pair(_late_clock(graph), _late(model, GL_LATE_FLOOR_NS, spread=spread))
    bad = [k for k, ok in got if not ok]
    assert not bad, f"{model}: U33's clock {GL_LATE_FLOOR_NS} ns late lost healthy doses at {bad}"


def test_negative_control_gl_without_its_rc_loses_healthy_doses_to_the_race(
        graph, late_witness_nets):
    """THE CONTROL: the same board with GL's RC bypassed (U7's Schmitt input moved from L_RC to
    L_N, so L reaches U201 and U39 through gates alone) loses healthy doses with U33's clock
    392 ns late, the old envelope -- so the RC is what the race margin rests on."""
    ref_pin = [(r, p) for r, p in graph.net_pins["L_RC"] if graph.pin_type[(r, p)] == "input"]
    assert len(ref_pin) == 1
    no_rc = W.rewired(_late_clock(graph), {ref_pin[0]: "L_N"})
    got = _healthy_pair(no_rc, _late("max", 392.0))
    assert any(not ok for _k, ok in got), (
        "without its RC GL still certified every healthy dose with U33's clock 392 ns late, "
        "so this test does not measure the RC")
