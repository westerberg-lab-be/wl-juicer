import math
import pytest
from wl_xreward.mass_fit import fit_doses, DoseFit

FS = 250.0


def _trace(step_g, n_doses, ito_s, drift_g_per_s=0.0, ring_g=0.0, ring_hz=42.0,
           ring_tau_s=0.3, noise_g=0.0, seed=1, ito_jitter_s=0.0):
    """Synthetic staircase. Dose at t=1.0, then every (0.2 + ito_s).

    `ito_jitter_s` draws each inter-dose interval uniformly from
    ito_s +- ito_jitter_s, so consecutive plateaus stop being the same length.
    That is the precondition the ring cancellation rests on, and primate rigs
    jitter their ITIs by design.
    """
    import random
    rng = random.Random(seed)
    dose_dur = 0.2
    windows, t0 = [], 1.0
    for _ in range(n_doses):
        windows.append((t0, t0 + dose_dur))
        t0 += dose_dur + ito_s
        if ito_jitter_s:
            t0 += rng.uniform(-ito_jitter_s, ito_jitter_s)
    total = t0 + ito_s
    n = int(total * FS)
    t = [i / FS for i in range(n)]
    mass = []
    for ti in t:
        m = drift_g_per_s * ti
        for (ws, we) in windows:
            if ti >= we:
                m += step_g
                if ring_g:
                    dt = ti - we
                    m += ring_g * math.exp(-dt / ring_tau_s) * math.cos(2 * math.pi * ring_hz * dt)
            elif ti > ws:
                m += step_g * (ti - ws) / dose_dur
        if noise_g:
            m += rng.gauss(0.0, noise_g)
        mass.append(m)
    return t, mass, windows


def _retare(t, mass, windows, after_dose, step_g, frac=0.25):
    """Splice SS3.3's refill re-tare into a trace.

    Mass returns to a new zero `frac` of the way through the plateau that follows
    dose index `after_dose` -- what the module does on a refill, minus the invalid
    interval that marks it, which is exactly what a caller loses by not splitting
    the record there.
    """
    gap_start = windows[after_dose][1]
    gap_end = windows[after_dose + 1][0]
    t_re = gap_start + frac * (gap_end - gap_start)
    delivered = (after_dose + 1) * step_g
    return [m - delivered if ti >= t_re else m for ti, m in zip(t, mass)]


def test_clean_staircase_recovers_every_step():
    t, mass, w = _trace(0.050, 5, ito_s=2.0)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    assert fit.n_doses == 5
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=1e-4)
    assert fit.cumulative_g == pytest.approx(0.250, abs=5e-4)


def test_the_fit_does_not_hallucinate_the_expected_dose():
    """SS10's control. A worn tube delivering 30% low must report 30% low.

    This is the test that would have caught juicer SS6.1's original defect class:
    a mechanism certifying what it expected rather than what happened.
    """
    t, mass, w = _trace(0.035, 5, ito_s=2.0, noise_g=0.002)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    mean_step = sum(fit.steps_g) / len(fit.steps_g)
    assert mean_step == pytest.approx(0.035, abs=0.002)
    assert abs(mean_step - 0.050) > 0.010


def test_injected_drift_appears_in_the_plateau_slopes():
    """SS6.1: plateau slope is how residual drift becomes observable.

    A fit that detrends plateaus by construction absorbs the drift and the
    diagnostic is worthless, so this asserts the drift SURVIVES into the report.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, drift_g_per_s=0.004)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    mean_slope = sum(fit.plateau_slopes_g_per_s) / len(fit.plateau_slopes_g_per_s)
    assert mean_slope == pytest.approx(0.004, rel=1e-12)


def test_steps_survive_the_drift_that_the_slopes_report():
    t, mass, w = _trace(0.050, 5, ito_s=2.0, drift_g_per_s=0.004)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.002)


def test_ring_down_does_not_corrupt_the_step():
    """A 42 Hz cell mode (SS4) ringing at 20x a dose must not move the answer."""
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.003)


def test_short_plateaus_are_refused_rather_than_guessed():
    """A gap shorter than settle_s leaves no post-dose plateau at all.

    With ito_s=0.008 s against the default settle_s=0.05 s, the post-window
    [dose_end + settle_s, next_dose_start] runs from +0.050 s to +0.008 s --
    negative duration -- so it holds 0 samples and the raise reads
    "plateau too short: 251/0 samples, need 4". The 251 is dose 0's pre-window,
    the 1 s of trace before the first dose. juicer SS3.1's 50 ms sustained
    maximum is the exact boundary of this case: there gap == settle_s and the
    window is empty too. The estimator must decline, not invent.
    """
    t, mass, w = _trace(0.050, 5, ito_s=0.008)
    with pytest.raises(ValueError, match="plateau"):
        fit_doses(t, mass, w, ring_tau_s=None, min_plateau_samples=4)


def test_no_doses_is_a_valid_answer_not_an_error():
    t = [i / FS for i in range(500)]
    fit = fit_doses(t, [0.0] * 500, [], ring_tau_s=None)
    assert fit.n_doses == 0
    assert fit.cumulative_g == 0.0


def test_ring_tau_s_must_be_chosen_rather_than_inherited():
    """The unguarded path used to be the default, and it is the dangerous one.

    Six of the ten tests here reached it by not typing anything, so the
    best-tested path was the one with no ring floor. On this trace -- 0.5 s ITI,
    1 g / 42 Hz ring, tau 0.3 s -- the unguarded fit returns 4.4, 26.6, 81.6,
    27.4 and 59.9 mg per dose on a true 50 mg dose: 199.9 mg cumulative against
    250 mg, a 20% under-report of fluid an animal received, raising nothing. The
    same call with the real tau refuses. Both remain reachable; neither is
    reachable by omission.
    """
    t, mass, w = _trace(0.050, 5, ito_s=0.5, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(TypeError, match="ring_tau_s"):
        fit_doses(t, mass, w)
    unguarded = fit_doses(t, mass, w, ring_tau_s=None)
    assert [round(x * 1000, 1) for x in unguarded.steps_g] == [4.4, 26.6, 81.6, 27.4, 59.9]
    assert unguarded.cumulative_g == pytest.approx(0.1999, abs=1e-4)
    with pytest.raises(ValueError, match="ring"):
        fit_doses(t, mass, w, ring_tau_s=0.3)


def test_a_ring_that_outlasts_the_plateau_is_refused_rather_than_fitted():
    """At 0.5 s ITI with a 0.3 s ring-down there is no ring-free portion of the
    plateau to take the drift slope from, and the estimator does not merely get
    noisy -- measured per-dose results ran from 4 mg to 82 mg on a true 50 mg
    dose. Refusing is the only honest answer; SS4's mode identification is what
    supplies ring_tau_s."""
    t, mass, w = _trace(0.050, 5, ito_s=0.5, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(ValueError, match="ring"):
        fit_doses(t, mass, w, ring_tau_s=0.3)


def test_the_same_ring_is_fitted_happily_when_the_plateau_is_long_enough():
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.003)


def test_a_re_tare_sized_plateau_drop_is_refused():
    """SS3.3 marks a refill by going invalid, re-taring and re-entering at a new
    zero. `fit_doses` cannot see that marker -- it works in grams -- so a caller
    that did not split the record there hands it a trace with the drop inside a
    plateau. Measured with the guard off: steps of 50.0, 50.0, 50.0, -104.1, 4.1
    and 50.0 mg, cumulating to 100.0 mg against 300 mg truly delivered -- a 67%
    under-report of fluid an animal received. The drop is 104.1 mg where the
    quieter bounding plateau has no scatter at all, so it is refused.
    """
    t, mass, w = _trace(0.050, 6, ito_s=2.0)
    mass = _retare(t, mass, w, after_dose=3, step_g=0.050)

    unguarded = fit_doses(t, mass, w, ring_tau_s=None, retare_sigmas=float("inf"))
    assert [round(s * 1000, 1) for s in unguarded.steps_g] == [
        50.0, 50.0, 50.0, -104.1, 4.1, 50.0]
    assert unguarded.cumulative_g == pytest.approx(0.100, abs=1e-4)

    with pytest.raises(ValueError, match="re-tare"):
        fit_doses(t, mass, w, ring_tau_s=None)


def test_a_true_zero_dose_may_measure_negative_and_is_still_reported():
    """SS10's tube-out control, and the trap in the test above.

    Pump with the inlet tube out of the bottle: the witness reports N complete
    doses while the module must read zero delivered. That is the single test
    justifying this subsystem, and it only works if a genuinely-zero dose is free
    to come out negative -- at SS6.4's precision the measurement scatters about
    zero. Measured here at 2 mg per-sample noise: -1.29 to +0.73 mg per dose, one
    of them negative. A blanket "delivered mass is monotonic, reject negatives"
    would refuse this trace and turn "nothing was delivered" into an error rather
    than a measurement. The guard is scaled to the plateaus' own scatter for
    exactly this reason: -1.29 mg is 1.7 sigma, not 8.
    """
    t, mass, w = _trace(0.0, 5, ito_s=2.0, noise_g=0.002)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    assert fit.n_doses == 5
    assert [round(s * 1000, 2) for s in fit.steps_g] == [-1.29, 0.49, 0.73, 0.06, 0.21]
    assert min(fit.steps_g) < 0.0
    assert fit.cumulative_g == pytest.approx(0.0, abs=0.002)


def test_iti_jitter_costs_per_dose_accuracy_but_not_the_session_total():
    """The ring cancellation's one precondition that nothing varied.

    mass_fit's docstring says the contamination cancels "when each is evaluated at
    the same offset within its own window" -- consecutive plateaus being the same
    shape. Every other test here passes one scalar ito_s, so every window is
    identical by construction, and primate rigs jitter ITIs by design.

    Measured on the same 1 g / 42 Hz / 0.3 s ring at 2 s mean ITI with +-0.5 s of
    jitter: worst per-dose error 3.77 mg on this trace and 5.60 mg over seeds
    1-40, five more of which the ring floor refuses outright, against 1.77 mg for
    the uniform-ITI trace -- past the +-3 mg that test enforces. The session total
    is not what suffers: cumulative error is -2.43 mg on 250 mg here, 1.0%, and
    -7.5 to +9.0 mg over those seeds, because the per-dose errors are not
    one-signed. The per-dose number is what a calibration-drift claim rests on.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    uniform = max(abs(s - 0.050) for s in fit_doses(t, mass, w, ring_tau_s=0.3).steps_g)

    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0,
                        ring_tau_s=0.3, ito_jitter_s=0.5)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    jittered = max(abs(s - 0.050) for s in fit.steps_g)

    assert uniform == pytest.approx(0.00177, abs=1e-5)
    assert jittered == pytest.approx(0.00377, abs=1e-5)
    assert jittered > 0.003
    assert jittered < 0.006
    assert fit.cumulative_g == pytest.approx(0.250, abs=0.010)


def test_the_first_and_last_dose_carry_an_edge_bias_the_interior_doses_do_not():
    """The first pre-window contains no ring; the last post-window is longer.

    Measured on a 1 g / 42 Hz / 0.3 s ring at a uniform 2 s ITI: dose 1 reads
    1.772 mg low, dose 5 reads 0.513 mg high, and the three interior doses all
    read 0.990 mg low. The interior figure is what the cancellation is worth; the
    two edges are what it cannot reach. Task M2a owns the first window, because
    only the caller knows where a segment begins.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    errs = [s - 0.050 for s in fit_doses(t, mass, w, ring_tau_s=0.3).steps_g]
    assert errs[0] == pytest.approx(-0.001772, abs=1e-6)
    assert errs[-1] == pytest.approx(+0.000513, abs=1e-6)
    for e in errs[1:-1]:
        assert e == pytest.approx(-0.000990, abs=1e-6)
    assert abs(errs[0]) > max(abs(e) for e in errs[1:-1])


def test_late_half_plateau_too_short_is_refused():
    """The late-half plateau (from midpoint to end) must also meet min_plateau_samples.

    A full plateau can pass the `ring_tau_s` duration floor yet have a late half too
    short to measure drift from. Without this check, the estimator silently falls back
    to the ring-contaminated full plateau. Measured on a 1 g / 42 Hz ring with 0.3 s
    tau: a 1.5 s plateau passing the 1.5 s floor at min_plateau_samples=250 puts
    the step from 48.6 mg to 40.6 mg on a true 50 mg dose -- an 8 mg / 19% silent
    swing. This refusal enforces the promise in fit_doses's docstring: no ring-free
    portion = refusal, not substitution.
    """
    t, mass, w = _trace(0.050, 5, ito_s=1.6, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(ValueError, match="late half"):
        fit_doses(t, mass, w, ring_tau_s=0.3, min_plateau_samples=250)
