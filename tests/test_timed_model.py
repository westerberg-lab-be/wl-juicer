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
than a silent bug in `tests/timedsim.py`. The claims that are about the race are then run
against the timed model across SIX delay sets -- datasheet typ, datasheet max
(-40 to +85 C) and a uniform 12 ns stress, each with and without the 74HC74's guaranteed
20 ns minimum asynchronous pulse width. A claim that holds across all six does not depend
on a per-device number anybody has to keep re-checking.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import test_witness_logic as W          # noqa: E402
from tests.test_netlist import build_graph          # noqa: E402
from tests.timedsim import DELAY_MODELS, TimedSim   # noqa: E402


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def timed(name="typ"):
    """A `Sim`-shaped class the harness can be pointed at, for one named delay set."""
    delays, tw = DELAY_MODELS[name]

    class _Timed(TimedSim):
        def __init__(self, g):
            super().__init__(g, W.WITNESS_NETS, delays=delays, tw_min=tw)
            self.initialize()

    _Timed.__name__ = f"TimedSim[{name}]"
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
    per-device numbers carry no information at all."""
    model = timed(model_name)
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
