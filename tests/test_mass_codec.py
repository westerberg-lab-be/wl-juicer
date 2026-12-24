import math

import pytest
from wl_xreward.mass import (
    Status, FaultCode, decode, encode_valid, encode_fault,
    FULL_SCALE_G, MIN_VALID_G, VOLTS_PER_GRAM, V_ZERO, V_MAX, V_VALID_MIN,
    V_ABSENT_TOL, V_FAULT_TOL, V_OVER_TOL,
)


def test_scale_is_the_spec_value():
    """SS3.3: (5.0 - 0.1) / 500 = 9.8 mV/g, and one 50 mg dose is 0.49 mV."""
    assert VOLTS_PER_GRAM == pytest.approx(0.0098, rel=1e-6)
    assert encode_valid(0.050) - encode_valid(0.0) == pytest.approx(0.00049, rel=1e-6)


def test_valid_round_trip_across_the_range():
    for grams in (MIN_VALID_G, -1.0, -0.05, 0.0, 0.05, 1.0, 250.0, FULL_SCALE_G):
        r = decode(encode_valid(grams))
        assert r.status is Status.VALID
        assert r.grams == pytest.approx(grams, abs=1e-6)
        assert r.fault is None


def test_zero_delivered_is_not_zero_volts():
    """The whole point of SS3.3: absent and valid-zero must not collide."""
    assert encode_valid(0.0) == pytest.approx(V_ZERO)
    assert decode(0.0).status is Status.ABSENT


def test_no_failure_decodes_as_valid_zero_delivered():
    """SS3.3's central property, and SS10's matrix row.

    Every failure state -- dead, unpowered, never fitted, and every fault code --
    must be distinguishable from 'valid, nothing was delivered'.
    """
    failures = [0.0] + [encode_fault(f) for f in FaultCode]
    for v in failures:
        r = decode(v)
        assert r.status is not Status.VALID, f"{v} V decoded as VALID"
        assert r.grams is None


def test_no_failure_decodes_as_valid_zero_delivered_anywhere_in_the_range():
    """SS3.3's central property again -- swept, not sampled.

    Ten discrete points let two real mutations through. Returning
    MassReading(Status.VALID, grams=0.0) from the unnamed-invalid fall-through --
    exactly what SS3.3 forbids -- kept all nine tests green, and so did moving the
    VALID gate from `volts >= V_ZERO` to `volts > V_GUARD_HI`, which decoded the
    (0.05, 0.1) V band as VALID with NEGATIVE grams. (Task M2b made negative grams
    legitimate down to MIN_VALID_G, so the sweep now holds the gate at V_VALID_MIN
    instead: below it nothing is VALID, and a VALID reading is negative exactly
    when its voltage is below V_ZERO.) -6 V to +6 V in 0.1 mV steps
    is 120001 points and runs in ~0.2 s, and it includes -0.5 V and 0.05 V
    exactly, the two boundary points nothing else touched. Both edges are
    EXCLUSIVE, which is not obvious from the constants: -0.5 V is not guard but
    unnamed-invalid, and +0.05 V is not guard but absent.
    """
    zero_grams_at = []
    for i in range(120001):
        v = round(-6.0 + i * 1e-4, 4)
        r = decode(v)
        if v < V_VALID_MIN:
            assert r.status is not Status.VALID, f"{v} V decoded as VALID"
        if r.status is Status.VALID:
            assert r.grams is not None and r.grams >= MIN_VALID_G - 1e-9, \
                f"{v} V -> {r.grams} g"
            assert (r.grams < 0.0) == (v < V_ZERO), f"{v} V -> {r.grams} g"
            if r.grams == 0.0:
                zero_grams_at.append(v)
        else:
            assert r.grams is None, f"{v} V -> {r.grams} g as {r.status}"
    assert zero_grams_at == [V_ZERO]
    assert decode(-0.5).status is Status.INVALID
    assert decode(-0.5).fault is FaultCode.UNKNOWN
    assert decode(-0.4999).status is Status.GUARD
    assert decode(0.05).status is Status.ABSENT
    assert decode(0.0501).status is Status.GUARD


def test_every_fault_code_round_trips():
    for f in FaultCode:
        r = decode(encode_fault(f))
        assert r.status is Status.INVALID
        assert r.fault is f


def test_fault_codes_are_separated_by_more_than_decode_tolerance():
    """A code table whose entries can be confused by noise is not a code table.

    The hard-coded 0.4 that stood here could not fail for the reason the name
    gives: it never read the tolerance. Raising V_FAULT_TOL from 0.2 to 0.25 makes
    every adjacent pair of decode windows touch, so the eight midpoints satisfy two
    codes at once and the loop silently returns whichever comes first in FaultCode
    order -- and all nine tests stayed green. The comparison is strict because two
    closed +-tol windows are disjoint only when the gap EXCEEDS 2*tol; `>=` still
    passes at 0.25.
    """
    volts = sorted(encode_fault(f) for f in FaultCode)
    gaps = [b - a for a, b in zip(volts, volts[1:])]
    assert min(gaps) > 2 * V_FAULT_TOL


def test_guard_band_is_its_own_answer():
    assert decode(-0.25).status is Status.GUARD


def test_out_of_range_is_never_valid():
    for v in (-9.0, 5.5, 12.0):
        assert decode(v).status is not Status.VALID


def test_the_clamp_above_full_scale_is_bounded_and_named():
    """SS3.3 defines nothing above +5.0 V; `V_OVER_TOL` is what the decoder allows.

    Inside that margin the reading is CLAMPED rather than refused, so 5.2 V reports
    exactly 500.0 g where the scale says 520.408 -- 20.4 g, 408 doses of 50 mg,
    absorbed with no status change. Removing the clamp left every other test green,
    so this pins both edges: the margin cannot be widened, and the clamp cannot be
    dropped, without someone deciding to. M17 Step 1 carries the spec gap.
    """
    assert decode(V_MAX).grams == pytest.approx(FULL_SCALE_G, abs=1e-9)
    edge = decode(V_MAX + V_OVER_TOL)
    assert edge.status is Status.VALID
    assert edge.grams == FULL_SCALE_G
    raw = (V_MAX + V_OVER_TOL - V_ZERO) / VOLTS_PER_GRAM
    assert raw - FULL_SCALE_G == pytest.approx(20.408, abs=0.001)
    assert decode(V_MAX + V_OVER_TOL + 1e-5).status is Status.OUT_OF_RANGE


def test_encode_valid_refuses_out_of_range_mass():
    with pytest.raises(ValueError):
        encode_valid(MIN_VALID_G - 0.001)
    with pytest.raises(ValueError):
        encode_valid(FULL_SCALE_G + 1.0)


def test_the_valid_band_has_headroom_below_zero():
    """Task M2b. A measurement of zero delivered is not monotonic: dither, creep and
    condensation put correct readings below zero, and the codec used to have no value
    for them. MIN_VALID_G is that headroom, and it costs no resolution because it
    takes band SS3.3 left undefined."""
    assert MIN_VALID_G == -2.0
    assert V_VALID_MIN == V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM
    assert V_VALID_MIN == pytest.approx(0.0804, abs=1e-12)
    assert encode_valid(MIN_VALID_G) == V_VALID_MIN
    assert V_VALID_MIN - V_ABSENT_TOL == pytest.approx(0.0304, abs=1e-12)


def test_the_valid_band_boundary_is_exact():
    edge = decode(V_VALID_MIN)
    assert edge.status is Status.VALID
    assert edge.grams == pytest.approx(MIN_VALID_G, abs=1e-9)
    assert decode(math.nextafter(V_VALID_MIN, 0.0)).status is Status.GUARD
    assert decode(V_VALID_MIN - 1e-6).status is Status.GUARD
    assert decode(V_ABSENT_TOL + 1e-6).status is Status.GUARD
    assert decode(V_ABSENT_TOL).status is Status.ABSENT


def test_a_negative_reading_is_returned_as_is_not_clamped_to_zero():
    for grams in (-0.0156, -0.5, -1.999):
        r = decode(V_ZERO + grams * VOLTS_PER_GRAM)
        assert r.status is Status.VALID
        assert r.grams == pytest.approx(grams, abs=1e-9)
        assert r.grams < 0.0
    assert encode_valid(-0.0156) < V_ZERO


def test_valid_zero_delivered_is_still_exactly_v_zero():
    """The headroom must not let anything else read 0.0 g: only V_ZERO does."""
    assert decode(V_ZERO).grams == 0.0
    for v in (math.nextafter(V_ZERO, 0.0), math.nextafter(V_ZERO, 1.0), V_VALID_MIN):
        assert decode(v).grams != 0.0
