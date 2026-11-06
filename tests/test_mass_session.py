"""The decode-to-fit seam (Task M2a).

Every record here is built as VOLTS, because the seam under test starts at the
wire. Noise is added to every record: fit_doses' re-tare guard degenerates at
exactly zero plateau scatter (see wl_juicer.mass_session), and a noiseless test
would exercise that degenerate case rather than the one the rig produces.
"""
import random

import pytest

from wl_juicer.mass import FaultCode, Status, encode_fault, encode_valid
from wl_juicer.mass_fit import fit_doses
from wl_juicer.mass_session import segment_session
from tests.test_mass_fit import FS, _trace

STEP = 0.050
NOISE = 0.001
TAU = 0.3


def _volts(t, mass, *, noise_g=NOISE, seed=7, faults=(), retares=()):
    """Mass (g) to the recorded wire.

    `faults`: (t0, t1, FaultCode) overwrites samples in [t0, t1) with the code.
    `retares`: (t0, t1, FaultCode) does the same AND zeroes every later sample
    by the mass delivered so far, which is what a re-tare does.
    """
    rng = random.Random(seed)
    mass = list(mass)
    for (t0, t1, _code) in retares:
        i1 = next(i for i, ti in enumerate(t) if ti >= t1)
        origin = mass[i1]
        for i in range(i1, len(mass)):
            mass[i] -= origin
    out = [max(0.0, m + rng.gauss(0.0, noise_g)) for m in mass]
    volts = [encode_valid(m) for m in out]
    for (t0, t1, code) in list(faults) + list(retares):
        for i, ti in enumerate(t):
            if t0 <= ti < t1:
                volts[i] = encode_fault(code)
    return volts


def test_no_faults_is_one_segment_and_the_answer_fit_doses_gives():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    volts = _volts(t, mass)
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 1
    seg = res.segments[0]
    assert seg.refused is None and seg.ended_by is None
    assert res.n_dropped == 0 and res.n_refused == 0 and res.complete

    from wl_juicer.mass import decode
    grams = [decode(v).grams for v in volts]
    direct = fit_doses(t, grams, w, ring_tau_s=None)
    assert seg.fit.steps_g == direct.steps_g
    assert res.total_g == direct.cumulative_g


def test_a_mid_run_refill_gives_two_segments_summing_to_the_truth():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    gap = (w[2][1] + 1.2, w[2][1] + 1.6)
    volts = _volts(t, mass, retares=[(*gap, FaultCode.REFILL_RETARE)])
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 2
    assert res.complete
    # Never one segment spanning the re-tare: no segment contains the gap.
    for seg in res.segments:
        assert seg.t_end_s <= gap[0] or seg.t_start_s >= gap[1]
    assert res.segments[0].ended_by_fault is FaultCode.REFILL_RETARE
    assert res.segments[0].retare_follows
    assert res.segments[0].dose_indices == [0, 1, 2]
    assert res.segments[1].dose_indices == [3, 4, 5]
    for s in res.segments:
        for step in s.fit.steps_g:
            assert step == pytest.approx(STEP, abs=0.004)
    assert res.total_g == pytest.approx(6 * STEP, abs=0.005)


def test_a_fault_burst_across_a_dose_drops_that_dose_and_says_so():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    ws, we = w[2]
    burst = (ws + 0.05, ws + 0.12, FaultCode.CELL_W_FAULT)
    volts = _volts(t, mass, faults=[burst])
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert res.n_dropped == 1 and not res.complete
    d = res.dropped[0]
    assert d.index == 2 and d.window == (ws, we)
    assert "non-valid" in d.reason
    assert d.at_s == ws
    assert res.n_doses_total == 6 and res.n_doses_fitted == 5
    assert res.total_g == pytest.approx(5 * STEP, abs=0.005)


def test_a_dropped_dose_never_becomes_a_level_shift_inside_a_neighbours_plateau():
    """R17. Same tare either side (a cell fault, not a re-tare), so the dropped
    dose's mass is genuinely in the data; it must stay out of the neighbours'
    plateaus. A 200 mg dose is used so a leak is far above the noise."""
    big = 0.200
    t, mass, w = _trace(big, 6, ito_s=2.0)
    ws, we = w[2]
    # The burst begins mid-ramp and ends mid-ramp: both edges of the dose
    # hang into the valid samples either side.
    volts = _volts(t, mass, faults=[(ws + 0.05, ws + 0.15, FaultCode.CELL_W_FAULT)])
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert res.n_dropped == 1 and res.n_refused == 0
    for s in res.segments:
        for step in s.fit.steps_g:
            assert step == pytest.approx(big, abs=0.002)
    # And the segments stop at the dose's window rather than inside it.
    assert res.segments[0].t_end_s <= ws
    assert res.segments[1].t_start_s >= we


def test_a_dose_wholly_inside_a_fault_is_dropped_and_its_samples_do_not_leak():
    big = 0.200
    t, mass, w = _trace(big, 6, ito_s=2.0)
    ws, we = w[3]
    volts = _volts(t, mass, faults=[(ws - 0.1, we + 0.1, FaultCode.CELL_R_FAULT)])
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert [d.index for d in res.dropped] == [3]
    for s in res.segments:
        for step in s.fit.steps_g:
            assert step == pytest.approx(big, abs=0.002)


def test_first_dose_failing_the_ring_floor_is_dropped_reported_and_kept_out_of_the_next_plateau():
    """R16 + R17. Trace starts 1.0 s before dose 0; the floor is 5 * 0.3 = 1.5 s."""
    big = 0.200
    t, mass, w = _trace(big, 6, ito_s=2.0)
    volts = _volts(t, mass)
    res = segment_session(t, volts, w, ring_tau_s=TAU)
    assert [d.index for d in res.dropped] == [0]
    assert "pre-window" in res.dropped[0].reason
    assert res.n_refused == 0
    assert res.segments[0].dose_indices == [1, 2, 3, 4, 5]
    for step in res.segments[0].fit.steps_g:
        assert step == pytest.approx(big, abs=0.003)
    assert res.segments[0].t_start_s >= w[0][1]


def test_ring_tau_none_applies_no_floor_and_says_so():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    res = segment_session(t, _volts(t, mass), w, ring_tau_s=None)
    assert res.n_dropped == 0
    assert res.ring_floor_applied is False
    res2 = segment_session(t, _volts(t, mass), w, ring_tau_s=0.05)
    assert res2.ring_floor_applied is True


def test_a_refused_segment_is_a_record_not_a_zero_and_not_a_crash():
    """R20. The refill comes 0.3 s after dose 2, so segment 0's last post-plateau
    is shorter than the ring floor and fit_doses refuses it. Segment 1 must
    still be reported, and the total must say it is partial."""
    t, mass, w = _trace(STEP, 8, ito_s=3.0)
    g0 = w[3][1] + 0.3
    volts = _volts(t, mass, retares=[(g0, g0 + 0.5, FaultCode.REFILL_RETARE)])
    res = segment_session(t, volts, w, ring_tau_s=TAU)
    assert res.n_refused == 1 and not res.complete
    refused = [s for s in res.segments if s.refused]
    assert len(refused) == 1 and refused[0].fit is None
    assert "ring time constants" in refused[0].refused
    assert res.n_doses_unfitted >= len(refused[0].dose_indices) > 0
    ok = [s for s in res.segments if not s.refused]
    assert ok, "the rest of the session's record must survive"
    assert res.total_g == pytest.approx(sum(s.fit.cumulative_g for s in ok))
    assert res.total_g > 0.0


def test_a_fully_refused_session_is_not_zero_delivered():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    res = segment_session(t, _volts(t, mass), w, ring_tau_s=None,
                          min_plateau_samples=10**6)
    assert res.n_refused == 1 and not res.complete
    assert res.segments[0].fit is None
    assert res.n_doses_fitted == 0 and res.n_doses_unfitted == 6


def test_no_valid_samples_drops_every_dose():
    t, mass, w = _trace(STEP, 3, ito_s=2.0)
    volts = [encode_fault(FaultCode.WARMING_UP)] * len(t)
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert res.segments == [] and res.n_dropped == 3 and not res.complete


def test_absent_and_guard_samples_end_segments_too():
    t, mass, w = _trace(STEP, 6, ito_s=2.0)
    volts = _volts(t, mass)
    a0 = w[2][1] + 0.5
    for i, ti in enumerate(t):
        if a0 <= ti < a0 + 0.4:
            volts[i] = 0.0
    res = segment_session(t, volts, w, ring_tau_s=None)
    assert len(res.segments) == 2
    assert res.segments[0].ended_by is Status.ABSENT
    assert not res.segments[0].retare_follows


def test_bad_input_is_an_error_not_a_record():
    t, mass, w = _trace(STEP, 3, ito_s=2.0)
    with pytest.raises(ValueError):
        segment_session(t, [0.5], w, ring_tau_s=None)
    with pytest.raises(ValueError):
        segment_session(t, _volts(t, mass), list(reversed(w)), ring_tau_s=None)
