"""The decode-to-fit seam (Task M2a).

Every record here is built as VOLTS, because the seam under test starts at the
wire. Every record carries noise: `fit_doses`' re-tare guard degenerates at
exactly zero plateau scatter (see wl_xreward.mass_session), and the module refuses
such a plateau by design, so a noiseless record would test that refusal instead.

Tolerances on recovered doses are MEASURED, not chosen: each scenario below is a
function of its seed, and the figure beside each tolerance is the largest
absolute error, over seeds 1-40, of the quantity that tolerance bounds in the
test that uses it (a recovered step against its true dose, or a total against
the sum of the doses kept), found by running that scn_* function at every seed.
A tolerance is that measured maximum rounded up to the next whole milligram;
for TOL_LSB_DOSE0_MEAN the measured quantity is |mean error|, not a maximum.
"""
import math
import random

import pytest

from wl_xreward.mass import (
    MIN_VALID_G, V_ZERO, VOLTS_PER_GRAM, FaultCode, Status, decode, encode_fault,
)
from wl_xreward.mass_fit import fit_doses
from wl_xreward.mass_session import segment_session

FS = 250.0
STEP = 0.050
BIG = 0.200         # a dose far above the noise, so a leak cannot hide in it
NOISE = 0.001
TAU = 0.3
LSB_NOISE_G = 0.0156    # spec SS6.5 DESIGN RULE 2: about 1 LSB, 15.6 mg


def _regular(n, ito_s):
    """Windows and record length of n doses of 0.2 s, one every 0.2 + ito_s,
    the first at 1.0 s, with one ITI after the last."""
    windows, t0 = [], 1.0
    for _ in range(n):
        windows.append((t0, t0 + 0.2))
        t0 += 0.2 + ito_s
    return windows, t0 + ito_s


def _staircase(windows, step_g, t_end, *, ring_g=0.0, ring_hz=42.0, ring_tau_s=TAU):
    """Noiseless delivered mass: each dose ramps in over its window, then rings."""
    t = [i / FS for i in range(int(t_end * FS))]
    mass = []
    for ti in t:
        m = 0.0
        for (ws, we) in windows:
            if ti >= we:
                m += step_g
                if ring_g:
                    dt = ti - we
                    m += ring_g * math.exp(-dt / ring_tau_s) * math.cos(2 * math.pi * ring_hz * dt)
            elif ti > ws:
                m += step_g * (ti - ws) / (we - ws)
        mass.append(m)
    return t, mass


def _volts(t, mass, *, noise_g=NOISE, seed=7, faults=(), retares=()):
    """Mass (g) to the recorded wire.

    A reading below zero delivered is encoded as it is, never clamped: the codec
    carries those down to MIN_VALID_G (Task M2b), and the firmware must not clamp
    them (a clamp lifts a zero-mean baseline by sigma/sqrt(2*pi), silently).

    `faults`: (t0, t1, FaultCode) overwrites samples in [t0, t1) with the code.
    `retares`: (t0, t1, FaultCode) does the same AND zeroes every later sample by
    the mass delivered so far, which is what a re-tare does.
    """
    rng = random.Random(seed)
    mass = list(mass)
    for (_t0, t1, _code) in retares:
        i1 = next(i for i, ti in enumerate(t) if ti >= t1)
        origin = mass[i1]
        for i in range(i1, len(mass)):
            mass[i] -= origin
    grams = [m + rng.gauss(0.0, noise_g) for m in mass]
    volts = [V_ZERO + g * VOLTS_PER_GRAM for g in grams]
    for (t0, t1, code) in list(faults) + list(retares):
        for i, ti in enumerate(t):
            if t0 <= ti < t1:
                volts[i] = encode_fault(code)
    return volts


def _accounted(res):
    """Every dose index, from the dropped list and from every segment."""
    return sorted([d.index for d in res.dropped]
                  + [k for s in res.segments for k in s.dose_indices])


def _steps(res):
    return [x for s in res.segments if s.fit for x in s.fit.steps_g]


# --- scenarios, each a function of the seed so the report can measure them -------

def scn_refill(seed):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    gap = (w[2][1] + 1.2, w[2][1] + 1.6)
    v = _volts(t, mass, seed=seed, retares=[(*gap, FaultCode.REFILL_RETARE)])
    return gap, w, segment_session(t, v, w, ring_tau_s=None)


def scn_burst(seed):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    ws, _ = w[2]
    v = _volts(t, mass, seed=seed, faults=[(ws + 0.05, ws + 0.12, FaultCode.CELL_W_FAULT)])
    return w, segment_session(t, v, w, ring_tau_s=None)


def scn_hanging(seed):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, BIG, t_end)
    ws, _ = w[2]
    v = _volts(t, mass, seed=seed, faults=[(ws + 0.05, ws + 0.15, FaultCode.CELL_W_FAULT)])
    return w, segment_session(t, v, w, ring_tau_s=None)


def scn_inside(seed):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, BIG, t_end)
    ws, we = w[3]
    v = _volts(t, mass, seed=seed, faults=[(ws - 0.1, we + 0.1, FaultCode.CELL_R_FAULT)])
    return w, segment_session(t, v, w, ring_tau_s=None)


def scn_first(seed):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, BIG, t_end)
    return w, segment_session(t, _volts(t, mass, seed=seed), w, ring_tau_s=TAU)


def scn_tail(seed, off=0.5):
    w, t_end = _regular(12, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    gap = (w[4][1] + off, w[4][1] + off + 0.4)
    v = _volts(t, mass, seed=seed, retares=[(*gap, FaultCode.REFILL_RETARE)])
    return w, segment_session(t, v, w, ring_tau_s=TAU)


def scn_short_gap(seed):
    """A dose 20 ms after a dropped dose: closer than settle_s (0.05 s)."""
    w = [(1.0, 1.2), (1.22, 1.42), (4.0, 4.2)]
    t, mass = _staircase(w, BIG, 8.0)
    v = _volts(t, mass, seed=seed, faults=[(0.9, 1.05, FaultCode.CELL_W_FAULT)])
    return w, segment_session(t, v, w, ring_tau_s=None)


def scn_refused(seed):
    """Segment 0's doses are 0.5 s apart under a 1.5 s floor; segment 1 is clean."""
    w = [(3.0, 3.2), (3.7, 3.9), (4.4, 4.6), (9.0, 9.2), (11.4, 11.6), (13.8, 14.0)]
    t, mass = _staircase(w, STEP, 16.0)
    v = _volts(t, mass, seed=seed, retares=[(6.5, 6.9, FaultCode.REFILL_RETARE)])
    return segment_session(t, v, w, ring_tau_s=TAU)


# Tolerances (g): the largest absolute error over seeds 1-40 of the scn_* scenario
# each is used with, as the module docstring says, rounded up to the next whole mg.
TOL_REFILL_STEP = 0.003     # measured 2.88 mg
TOL_REFILL_TOTAL = 0.004    # measured 3.41 mg
TOL_BURST_TOTAL = 0.003     # measured 2.78 mg (step 1.41 mg)
TOL_BIG_STEP = 0.002        # measured 1.41 mg, for scn_hanging and scn_inside
TOL_FIRST_STEP = 0.002      # measured 1.41 mg
TOL_TAIL_STEP = 0.002       # measured 1.49 mg
TOL_REFUSED_TOTAL = 0.002   # measured 1.61 mg (scn_refused, total of the 3 kept doses)
TOL_SHORT_GAP_STEP = 0.001  # measured 0.68 mg (at BIG)
# The next two are for the 15.6 mg trace (LSB_NOISE_G), not the 1 mg one.
TOL_LSB_DOSE0 = 0.013       # measured 12.86 mg, dose 0 of 6, |error| per seed
TOL_LSB_DOSE0_MEAN = 0.003  # measured 2.17 mg, |mean error| over the 40 seeds


def test_no_faults_is_one_segment_and_the_answer_fit_doses_gives():
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    volts = _volts(t, mass)
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 1
    seg = res.segments[0]
    assert seg.refused is None and seg.ended_by is None
    assert res.n_dropped == 0 and res.n_refused == 0 and res.complete

    grams = [decode(v).grams for v in volts]
    direct = fit_doses(t, grams, w, ring_tau_s=None)
    assert seg.fit.steps_g == direct.steps_g
    assert res.total_g == direct.cumulative_g


def test_no_faults_is_transparent_with_a_ring_and_a_first_window_that_passes_the_floor():
    """Transparency where the floor is live: ring_tau 0.1 s -> 0.5 s floor, and
    the first pre-window is 1.0 s, so nothing may be dropped or changed."""
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end, ring_g=1.0, ring_tau_s=0.1)
    volts = _volts(t, mass)
    res = segment_session(t, volts, w, ring_tau_s=0.1)
    assert res.ring_floor_applied and res.complete and len(res.segments) == 1
    grams = [decode(v).grams for v in volts]
    direct = fit_doses(t, grams, w, ring_tau_s=0.1)
    assert res.segments[0].fit.steps_g == direct.steps_g
    assert res.total_g == direct.cumulative_g


def test_a_mid_run_refill_gives_two_segments_summing_to_the_truth():
    gap, w, res = scn_refill(7)
    assert len(res.segments) == 2
    assert res.complete
    # Never one segment spanning the re-tare: no segment contains the gap.
    for seg in res.segments:
        assert seg.t_end_s <= gap[0] or seg.t_start_s >= gap[1]
    assert res.segments[0].ended_by_fault is FaultCode.REFILL_RETARE
    assert res.segments[0].retare_follows
    assert res.segments[0].dose_indices == [0, 1, 2]
    assert res.segments[1].dose_indices == [3, 4, 5]
    for step in _steps(res):
        assert step == pytest.approx(STEP, abs=TOL_REFILL_STEP)
    assert res.total_g == pytest.approx(6 * STEP, abs=TOL_REFILL_TOTAL)


def test_a_fault_burst_across_a_dose_drops_that_dose_and_says_so():
    w, res = scn_burst(7)
    ws, we = w[2]
    assert res.n_dropped == 1 and not res.complete
    d = res.dropped[0]
    assert d.index == 2 and d.window == (ws, we)
    assert "non-valid" in d.reason and "CELL_W_FAULT" in d.reason
    assert d.at_s == ws
    assert res.n_doses_total == 6 and res.n_doses_fitted == 5
    assert res.total_g == pytest.approx(5 * STEP, abs=TOL_BURST_TOTAL)


def test_a_dropped_dose_never_becomes_a_level_shift_inside_a_neighbours_plateau():
    """R17. Same tare either side (a cell fault, not a re-tare), so the dropped
    dose's mass is genuinely in the data; it must stay out of the neighbours'
    plateaus. The burst begins and ends mid-ramp, so both edges of the dose hang
    into the valid samples either side."""
    w, res = scn_hanging(7)
    ws, we = w[2]
    assert res.n_dropped == 1 and res.n_refused == 0
    for step in _steps(res):
        assert step == pytest.approx(BIG, abs=TOL_BIG_STEP)
    assert res.segments[0].t_end_s <= ws
    assert res.segments[1].t_start_s >= we


def test_a_dose_wholly_inside_a_fault_is_dropped_and_its_neighbours_are_unaffected():
    """The gap alone removes this dose's samples, so this does NOT exercise the
    R17 cut (the hanging-dose test above does). What it pins: the dose is
    reported with the fault named, and no segment lists it."""
    w, res = scn_inside(7)
    assert [d.index for d in res.dropped] == [3]
    assert "CELL_R_FAULT" in res.dropped[0].reason
    assert [s.dose_indices for s in res.segments] == [[0, 1, 2], [4, 5]]
    for step in _steps(res):
        assert step == pytest.approx(BIG, abs=TOL_BIG_STEP)


def test_first_dose_failing_the_ring_floor_is_dropped_reported_and_kept_out_of_the_next_plateau():
    """R16 + R17. Trace starts 1.0 s before dose 0; the floor is 5 * 0.3 = 1.5 s."""
    w, res = scn_first(7)
    assert [d.index for d in res.dropped] == [0]
    assert "first pre-window" in res.dropped[0].reason
    assert res.n_refused == 0
    assert res.segments[0].dose_indices == [1, 2, 3, 4, 5]
    for step in res.segments[0].fit.steps_g:
        assert step == pytest.approx(BIG, abs=TOL_FIRST_STEP)
    assert res.segments[0].t_start_s >= w[0][1]


def test_ring_tau_none_applies_no_floor_and_says_so():
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    volts = _volts(t, mass)
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert res.n_dropped == 0
    assert res.ring_floor_applied is False
    assert segment_session(t, volts, w, ring_tau_s=0.05).ring_floor_applied is True


def test_a_last_dose_with_a_short_post_window_costs_that_dose_not_the_segment():
    """I-3. A refill 0.5 s after dose 4 leaves a post-window under the 1.5 s floor.
    fit_doses would refuse the whole preceding segment; the tail check drops dose 4
    instead and cuts the segment at its window."""
    w, res = scn_tail(7)
    assert res.n_refused == 0
    d4 = [d for d in res.dropped if d.index == 4]
    assert d4 and "last post-window" in d4[0].reason
    assert res.segments[0].t_end_s <= w[4][0]
    assert res.segments[0].dose_indices == [1, 2, 3]
    for step in _steps(res):
        assert step == pytest.approx(STEP, abs=TOL_TAIL_STEP)
    assert _accounted(res) == list(range(12))


def test_a_refill_at_any_offset_after_the_last_dose_never_refuses_the_segment():
    for off in [round(0.1 * k, 1) for k in range(1, 20)]:
        w, res = scn_tail(5, off)
        assert res.n_refused == 0, f"offset {off} s refused: {[s.refused for s in res.segments if s.refused]}"
        assert _accounted(res) == list(range(12))


def test_a_refused_segment_is_a_record_not_a_zero_and_not_a_crash():
    """R20. Segment 0's doses are 0.5 s apart under a 1.5 s floor, so fit_doses
    refuses it (its edges pass, so the edge checks do not pre-empt it). Segment 1
    must still be reported, and the total must say it is partial."""
    res = scn_refused(7)
    assert res.n_dropped == 0
    assert res.n_refused == 1 and not res.complete
    refused = [s for s in res.segments if s.refused]
    assert len(refused) == 1 and refused[0].fit is None
    assert refused[0].dose_indices == [0, 1, 2]
    assert "ring time constants" in refused[0].refused
    assert res.n_doses_unfitted == 3 and res.n_doses_fitted == 3
    ok = [s for s in res.segments if not s.refused]
    assert [s.dose_indices for s in ok if s.dose_indices] == [[3, 4, 5]]
    assert res.total_g == pytest.approx(sum(s.fit.cumulative_g for s in ok))
    assert res.total_g == pytest.approx(3 * STEP, abs=TOL_REFUSED_TOTAL)


def test_a_fully_refused_session_has_no_total_and_is_not_zero_delivered():
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    res = segment_session(t, _volts(t, mass), w, ring_tau_s=None,
                          retare_sigmas=-1e9)     # fit_doses refuses every step
    assert res.n_refused == 1 and not res.complete
    assert res.segments[0].fit is None
    assert res.n_doses_fitted == 0 and res.n_doses_unfitted == 6
    assert res.total_g is None


def test_no_valid_samples_drops_every_dose_and_has_no_total():
    w, t_end = _regular(3, 2.0)
    t, _ = _staircase(w, STEP, t_end)
    volts = [encode_fault(FaultCode.WARMING_UP)] * len(t)
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert res.segments == [] and res.n_dropped == 3 and not res.complete
    assert res.total_g is None


@pytest.mark.parametrize("volts_level, status", [(0.0, Status.ABSENT), (0.07, Status.GUARD)])
def test_absent_and_guard_samples_end_segments_too(volts_level, status):
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    volts = _volts(t, mass)
    a0 = w[2][1] + 1.2
    for i, ti in enumerate(t):
        if a0 <= ti < a0 + 0.4:
            volts[i] = volts_level
    assert decode(volts_level).status is status
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 2
    assert res.segments[0].ended_by is status
    assert not res.segments[0].retare_follows


def test_bad_input_is_an_error_not_a_record():
    w, t_end = _regular(3, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    with pytest.raises(ValueError):
        segment_session(t, [0.5], w, ring_tau_s=None)
    with pytest.raises(ValueError):
        segment_session(t, _volts(t, mass), list(reversed(w)), ring_tau_s=None)


def test_a_dose_closer_than_settle_s_after_a_dropped_dose_is_dropped_not_lost():
    """I-5. Dose 0 is cut by a fault; dose 1 starts 20 ms after dose 0 ends, inside
    the settle_s that the cut adds. It must be reported, and its mass must not
    land in dose 2's pre-plateau."""
    w, res = scn_short_gap(7)
    assert [d.index for d in res.dropped] == [0, 1]
    assert "settle_s" in res.dropped[1].reason
    assert _accounted(res) == [0, 1, 2]
    assert res.n_doses_unfitted == 2
    assert _steps(res)[0] == pytest.approx(BIG, abs=TOL_SHORT_GAP_STEP)
    assert res.segments[-1].t_start_s >= w[1][1]


def test_every_dose_is_accounted_for_exactly_once():
    """dropped union every segment's dose_indices == range(n), nothing twice."""
    cases = [scn_short_gap(1)[1], scn_burst(1)[1], scn_hanging(1)[1],
             scn_inside(1)[1], scn_first(1)[1], scn_tail(1)[1], scn_refill(1)[2]]
    for s in range(1, 31):
        rng = random.Random(s)
        w, t_end = _regular(8, 2.0)
        t, mass = _staircase(w, STEP, t_end)
        faults = []
        for _ in range(rng.randint(0, 3)):
            t0 = rng.uniform(0.5, t_end - 1.0)
            faults.append((t0, t0 + rng.uniform(0.02, 0.8),
                           rng.choice([FaultCode.CELL_W_FAULT, FaultCode.WARMING_UP,
                                       FaultCode.REFILL_RETARE])))
        v = _volts(t, mass, seed=s, faults=faults)
        cases.append(segment_session(t, v, w, ring_tau_s=rng.choice([None, TAU])))
    for res in cases:
        assert _accounted(res) == list(range(res.n_doses_total)), res


def test_an_end_of_record_pre_window_is_a_record_not_an_index_error():
    """m-1/m-2. Windows (1.0, 1.96) and (1.965, 1.99) on a record ending at 1.996:
    dose 0 fails the floor, the cut moves the segment past the last sample."""
    t = [i / FS for i in range(int(2.0 * FS))]
    w = [(1.0, 1.96), (1.965, 1.99)]
    rng = random.Random(1)
    v = [V_ZERO + (0.01 + rng.gauss(0, NOISE)) * VOLTS_PER_GRAM for _ in t]
    res = segment_session(t, v, w, ring_tau_s=TAU)
    assert _accounted(res) == [0, 1]
    assert "first pre-window" in res.dropped[0].reason
    assert "first pre-window -" not in res.dropped[1].reason
    assert not res.complete and res.total_g is None


def test_a_record_with_no_valid_sample_is_never_complete():
    """m-3. All-0 V is 'never fitted' (SS3.3): not 'valid, zero delivered'."""
    t = [i / FS for i in range(500)]
    for volts, t_s in (([0.0] * 500, t), ([], [])):
        res = segment_session(t_s, volts, [], ring_tau_s=None)
        assert not res.complete and res.total_g is None and res.n_valid_samples == 0


def test_a_segment_trimmed_to_nothing_keeps_what_ended_it():
    """m-4. A 0.1 s valid run lies wholly under one dose's window."""
    w = [(0.5, 0.7)]
    t, mass = _staircase(w, STEP, 3.0)
    v = _volts(t, mass, faults=[(0.0, 0.55, FaultCode.WARMING_UP),
                                (0.65, 0.9, FaultCode.REFILL_RETARE)])
    res = segment_session(t, v, w, ring_tau_s=None)
    first = res.segments[0]
    assert first.n_samples == 0 and first.dose_indices == []
    assert first.ended_by is Status.INVALID and first.retare_follows
    assert [d.index for d in res.dropped] == [0]


def test_an_undithered_trace_refuses_its_segment_naming_design_rule_2():
    """I-2. A quantised noiseless staircase (16-bit over 10 V) fits positive steps
    that are 8% off with nothing refused, unless this check exists."""
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    lsb = 10.0 / 65536
    v = [round((V_ZERO + m * VOLTS_PER_GRAM) / lsb) * lsb for m in mass]
    res = segment_session(t, v, w, ring_tau_s=None)
    assert res.n_refused >= 1 and not res.complete
    reasons = [s.refused for s in res.segments if s.refused]
    assert reasons and all("DESIGN RULE 2" in r for r in reasons)
    assert res.total_g is None


def test_a_correct_reading_below_zero_no_longer_costs_the_first_dose_after_a_tare():
    """I-1, resolved by Task M2b. At spec SS6.5's 15.6 mg of dither and NO clamp, about
    half the baseline's samples are correct readings below zero delivered. They used
    to decode GUARD and drop the first dose after every tare; the codec now carries
    them down to MIN_VALID_G, so dose 0 is fitted, nothing is flagged, and nothing
    is clamped.

    At ring_tau_s=None, because this trace's first dose is 1.0 s in, under the 1.5 s
    ring floor that tau 0.3 would apply: at tau 0.3 the floor drops dose 0 whatever
    the codec does. The tolerances are the largest errors over seeds 1-40, rounded up
    to the next mg (for the mean, the |mean| over the 40 seeds); 15.6 mg of per-sample noise on 2 s plateaus is why they are
    large against a 50 mg dose (fit_doses' own precision, not the codec's)."""
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    dose0_errors = []
    for seed in range(1, 41):
        v = _volts(t, mass, noise_g=LSB_NOISE_G, seed=seed)
        readings = [decode(x) for x in v]
        assert not any(r.status is Status.GUARD for r in readings)
        assert any(r.grams < 0.0 for r in readings if r.grams is not None)
        res = segment_session(t, v, w, ring_tau_s=None)
        assert res.complete and res.n_dropped == 0 and res.n_refused == 0
        assert res.segments[0].dose_indices == list(range(6))
        dose0_errors.append(_steps(res)[0] - STEP)
    assert max(abs(e) for e in dose0_errors) <= TOL_LSB_DOSE0
    assert abs(sum(dose0_errors) / len(dose0_errors)) <= TOL_LSB_DOSE0_MEAN


def test_a_reading_below_the_floor_still_ends_a_segment_as_guard():
    """MIN_VALID_G is a floor, not a clamp. A run at -2.5 g (0.0755 V, under
    V_VALID_MIN) is GUARD and splits the record, so the firmware must emit a fault
    below the floor rather than clamp to it."""
    w, t_end = _regular(6, 2.0)
    t, mass = _staircase(w, STEP, t_end)
    volts = _volts(t, mass)
    a0 = w[2][1] + 1.2
    for i, ti in enumerate(t):
        if a0 <= ti < a0 + 0.4:
            volts[i] = V_ZERO + (MIN_VALID_G - 0.5) * VOLTS_PER_GRAM
    assert decode(volts[int(a0 * FS) + 1]).status is Status.GUARD
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 2
    assert res.segments[0].ended_by is Status.GUARD
    assert not res.segments[0].retare_follows


def _flat_interior_plateau(n_samples):
    """Three dithered doses whose one interior plateau, between doses 0 and 1, holds
    `n_samples` samples that are all exactly equal -- what a few correctly dithered
    16-bit samples can be by chance. Dose 0 starts 2.0 s in, so the first pre-window
    clears tau 0.3's 1.5 s floor, and every other plateau is at least 2 s long."""
    pl0 = 2.2 + 0.05                  # dose 0 ends at 2.2; + settle_s, half a sample off grid
    ws1 = pl0 + n_samples / FS        # so is this: no sample sits on a plateau's edge
    w = [(2.0, 2.2), (ws1, ws1 + 0.2), (5.0, 5.2)]
    t, mass = _staircase(w, STEP, 8.0)
    v = _volts(t, mass)
    flat = [i for i, ti in enumerate(t) if pl0 <= ti <= ws1]
    assert len(flat) == n_samples
    for i in flat:
        v[i] = V_ZERO + STEP * VOLTS_PER_GRAM
    return t, v, w


@pytest.mark.parametrize("n_samples, ring_tau_s, fit_doses_says", [
    (4, None, "late half too short"),     # passes the count, fails the late half
    (5, None, "late half too short"),
    (8, TAU, "ring time constants"),      # passes both counts, fails the ring floor
])
def test_a_plateau_too_short_for_fit_doses_is_refused_for_fit_doses_reason(
        n_samples, ring_tau_s, fit_doses_says):
    """m-4. The zero-scatter check judges only a plateau fit_doses would accept on
    length. A shorter one is fit_doses' to refuse, and the reason recorded must be
    fit_doses' own, verbatim: blaming DESIGN RULE 2 for it would send someone to the
    firmware's dither for a fault that is the paradigm's timing."""
    t, v, w = _flat_interior_plateau(n_samples)
    grams = [decode(x).grams for x in v]
    with pytest.raises(ValueError, match=fit_doses_says) as direct:
        fit_doses(t, grams, w, ring_tau_s=ring_tau_s)
    res = segment_session(t, v, w, ring_tau_s=ring_tau_s)
    assert res.n_dropped == 0 and res.n_refused == 1 and len(res.segments) == 1
    assert res.segments[0].refused == str(direct.value)
    assert "DESIGN RULE 2" not in res.segments[0].refused


def test_a_flat_plateau_long_enough_for_fit_doses_is_still_refused_naming_design_rule_2():
    """m-4's control: the same construction with 8 samples and no ring floor, which
    fit_doses accepts on length, so the gate above must not have switched the check
    off."""
    t, v, w = _flat_interior_plateau(8)
    fit_doses(t, [decode(x).grams for x in v], w, ring_tau_s=None)     # accepted
    res = segment_session(t, v, w, ring_tau_s=None)
    assert res.n_refused == 1 and "DESIGN RULE 2" in res.segments[0].refused
