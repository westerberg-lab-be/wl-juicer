"""Estimate delivered mass from a recorded trace and known dose times.

The dose times come from the witness record (juicer SS2.2), so this is not step
DETECTION -- it is amplitude estimation for a staircase whose step times are
already known. That is why precision goes as noise/sqrt(N) rather than as a
threshold, and it is the whole reason the two subsystems are worth having
together (spec SS2.4).

The estimator must never be given the nominal dose size. See
tests/test_mass_fit.py::test_the_fit_does_not_hallucinate_the_expected_dose.

WHY EACH PLATEAU IS DIFFERENCED AT ITS OWN CENTROID, rather than both being
extrapolated to the dose boundary. The obvious formulation -- fit a line to each
plateau, evaluate both at the midpoint of the dose gap -- is wrong in a way that
looks right and passes every noise-free test. Consecutive plateaus contain the
SAME ring-down shape measured from their own preceding dose, so the contamination
cancels exactly when each is evaluated at the same offset within its own window.
Evaluating both at an absolute midpoint instead puts them ~one dose period apart
in dose-relative coordinates, so any ring-induced slope error is multiplied by
that lever arm. Measured on a 1 g / 42 Hz ring at 2 s ITI: 6.7 mg of bias on a
50 mg dose -- 13%, silent, and in the direction of under-reporting delivery.

EDGE ASYMMETRY, AND WHAT IT COSTS. That cancellation needs consecutive windows to
be the same shape, and two of them are not. The FIRST dose's pre-window is
whatever precedes it, which at the start of a record holds no ring at all; the
LAST dose's post-window runs to the end of the trace rather than to the next
dose. Measured on a 1 g / 42 Hz / 0.3 s ring at a uniform 2 s ITI: dose 1 reads
1.77 mg low and dose 5 reads 0.51 mg high, against 0.99 mg low for the three
interior doses. Jitter the ITI and the same mechanism reaches every dose: at 2 s
mean with +-0.5 s of jitter the worst per-dose error measured 3.77 mg on the
trace test_iti_jitter_costs_per_dose_accuracy_but_not_the_session_total uses and
5.60 mg over seeds 1-40, past the +-3 mg the uniform-ITI ring test enforces.
Primate rigs jitter ITIs by design, so this is the ordinary case, not an edge one.

The welfare total is not what is at risk: cumulative error over those same 40
jittered traces ran -7.5 to +9.0 mg on 250 mg delivered, because the per-dose
errors are not one-signed and largely cancel in the sum. What is at risk is the
per-dose number, and the per-dose number is what any calibration-drift claim
rests on. Task M2a owns the first window's missing ring.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DoseFit:
    steps_g: list[float]
    cumulative_g: float
    plateau_slopes_g_per_s: list[float]
    n_doses: int


def _linfit(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Least-squares y = a + b*x. Returns (a, b)."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0.0:
        return my, 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b


def _residual_sd(xs: list[float], ys: list[float]) -> float:
    """Scatter of a plateau about its own fitted line."""
    a, b = _linfit(xs, ys)
    ss = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    return (ss / len(xs)) ** 0.5


def _slice(t_s, mass_g, lo, hi):
    xs, ys = [], []
    for ti, mi in zip(t_s, mass_g):
        if lo <= ti <= hi:
            xs.append(ti)
            ys.append(mi)
    return xs, ys


def fit_doses(
    t_s: list[float],
    mass_g: list[float],
    dose_windows: list[tuple[float, float]],
    *,
    ring_tau_s: float | None,
    settle_s: float = 0.05,
    min_plateau_samples: int = 4,
    min_plateau_taus: float = 5.0,
    retare_sigmas: float = 8.0,
) -> DoseFit:
    """Fit each dose's step as the difference between the plateaus either side.

    Plateau-to-plateau by construction (spec SS6.2): every transient that returns
    to baseline -- fluid momentum, dose-synchronous tube tension, ring-down --
    cancels out of a difference of two identically-shaped windows.

    PRECONDITION: `t_s`/`mass_g` must be ONE validity-clean, single-tare interval.
    The caller decodes the channel first (`wl_xreward.mass.decode`), drops every
    non-VALID sample and splits the record at each re-tare; `fit_doses` works in
    grams, never sees volts, and so cannot see SS3.3's refill marker itself.

    `ring_tau_s` is REQUIRED and keyword-only, because its absence is a decision
    and must be made where it can be read. It is the ring-down time constant the
    module identifies from the dose impulses (spec SS4). When given, plateaus
    shorter than `min_plateau_taus * ring_tau_s` are REFUSED rather than fitted:
    below that there is no ring-free portion of the plateau from which to take
    the drift slope, and the result is not merely noisy but wrong by tens of
    percent in both directions. Measured at 0.5 s ITI with a 1 g / 42 Hz / 0.3 s
    ring: per-dose estimates of 4.4, 26.6, 81.6, 27.4 and 59.9 mg on a true
    50 mg dose, cumulating to 199.9 mg against 250 mg -- a 20% under-report that
    raises nothing. A caller with no identified ring writes `ring_tau_s=None`
    and takes that risk visibly; it must not inherit it by omission.

    `settle_s` is the time allowed after each dose's end before the post-dose
    plateau begins. The 0.05 s default is a conservative choice and nothing more.
    It is NOT derived from the spec's 50 ms figure: that figure is an inter-dose
    GAP (SS6.4), not a settling time, and SS4 declines to require settling at all
    -- "what the ring-down removal needs is not that the structure settle".
    Against a 0.3 s ring, 0.05 s is 0.17 time constants, so the window opens with
    the ring still at 85% of its amplitude, which is the opposite of settled.
    What the default does have is a hard consequence: at an inter-dose gap
    <= `settle_s` the post-window has zero or negative duration, so the estimator
    REFUSES. SS10's "per-dose precision degrades with rate, as predicted" control
    must therefore pass `settle_s` explicitly to reach its most informative
    point, juicer SS3.1's 50 ms sustained maximum; at the default it is refused
    there rather than measured.

    `min_plateau_samples` is the minimum number of samples required in each plateau.
    Both the full plateau and the late-half plateau (from the plateau's midpoint)
    must meet this threshold; otherwise the fit is refused rather than attempted.

    `retare_sigmas` is the backstop for the precondition above being broken. SS3.3
    signals a refill by dropping into the invalid region, re-taring and re-entering
    at a new zero, "rather than emit a downward jump that preprocessing must guess
    at" -- but a trace not split there puts that jump inside a plateau. Measured on
    a 6-dose trace re-tared a quarter of the way through the plateau after dose 4:
    steps of 50.0, 50.0, 50.0, -104.1, 4.1 and 50.0 mg, cumulating to 100.0 mg
    against 300 mg true -- a 67% under-report.

    This is NOT "delivered mass is monotonic, so reject negative steps". SS10's
    tube-out control -- the single test that justifies this subsystem -- feeds a
    true 0 mg dose, and at SS6.4's precision a genuinely-zero dose must be free to
    measure negative: -1.29 to +0.73 mg per dose, measured at 2 mg per-sample
    noise. Refusing those would turn "nothing was delivered" into an error rather
    than a measurement, which is this project's recurring defect wearing a safety
    check's clothes.

    So the yardstick is the step's own standard error, propagated from plateau
    scatter -- residual SD about each plateau's own fitted line -- taking the
    QUIETER of the two plateaus bounding the step, because a plateau inflated by
    the very discontinuity under test must not be allowed to excuse it. Measured,
    step/SE has RMS ~1.05 and a worst excursion of -3.9 over 1000 true-zero doses
    spanning 0.5-5 s ITI, while the re-tare above reaches -104.6 noiseless and
    -12.2 at 17 mg per-sample noise. The 8.0 default sits between: 2x clear of the
    worst noise excursion measured, 1.5x inside the worst re-tare measured.

    It is a backstop and is deliberately bounded, and the bound is a MAGNITUDE,
    not a placement. A level shift inside a plateau moves that plateau's mean by
    the shift times the fraction of the plateau after it, so a small shift lands
    inside the step's own noise however it is placed. Bisected to 1 mg, sweeping
    placement 0.05-0.95 over three seeds, the smallest shift caught at EVERY
    placement is:

        ITI 0.5 s  110 mg at 2 mg/sample noise,  546 mg at 17 mg
        ITI 2.0 s  115 mg                        242 mg
        ITI 5.0 s  110 mg                        188 mg

    17 mg was the twin build's differential figure. The single cell built under
    ruling R-M1 is ~12 mg per sample (class), between the two columns, and its
    band was not measured.

    Below that band a spurious shift is absorbed silently. That is acceptable
    only because it is not what this guard is for: SS3.3's re-tare follows a
    REFILL of a 1 L reservoir, so it is hundreds of grams. Checked at 5 g, 50 g
    and 400 g across all four cadences and every placement -- 228/228 caught,
    with no false refusal in 1200 true-zero traces. Buying the sub-gram band
    back would cost the tube-out control its margin, so the precondition above,
    not this, is what must hold for anything smaller than a refill.
    """
    if not dose_windows:
        return DoseFit([], 0.0, [], 0)

    bounds = []
    prev_end = t_s[0]
    for i, (ws, we) in enumerate(dose_windows):
        nxt = dose_windows[i + 1][0] if i + 1 < len(dose_windows) else t_s[-1]
        bounds.append((prev_end, ws, we + settle_s, nxt))
        prev_end = we + settle_s

    if ring_tau_s is not None:
        floor = min_plateau_taus * ring_tau_s
        for (_, _, bl, bh) in bounds:
            if bh - bl < floor:
                raise ValueError(
                    f"plateau {bh - bl:.3f} s is shorter than "
                    f"{min_plateau_taus} ring time constants ({floor:.3f} s); "
                    "no ring-free portion to take the drift slope from"
                )

    steps, slopes = [], []
    for i, (pre_lo, pre_hi, post_lo, post_hi) in enumerate(bounds):
        xs_a, ys_a = _slice(t_s, mass_g, pre_lo, pre_hi)
        xs_b, ys_b = _slice(t_s, mass_g, post_lo, post_hi)
        if len(xs_a) < min_plateau_samples or len(xs_b) < min_plateau_samples:
            raise ValueError(
                f"plateau too short: {len(xs_a)}/{len(xs_b)} samples, "
                f"need {min_plateau_samples}"
            )

        # Drift slope from the LATE half of the plateau, where the ring has decayed.
        xs_l, ys_l = _slice(t_s, mass_g, (post_lo + post_hi) / 2.0, post_hi)
        if len(xs_l) < min_plateau_samples:
            raise ValueError(
                f"plateau late half too short: {len(xs_l)} samples, "
                f"need {min_plateau_samples}; no ring-free portion to take the drift slope from"
            )
        _, slope = _linfit(xs_l, ys_l)

        c_a = sum(xs_a) / len(xs_a)
        c_b = sum(xs_b) / len(xs_b)
        l_a = sum(ys_a) / len(ys_a)
        l_b = sum(ys_b) / len(ys_b)

        step = (l_b - l_a) - slope * (c_b - c_a)

        # Standard error of that step, from the quieter plateau's own scatter.
        sd = min(_residual_sd(xs_a, ys_a), _residual_sd(xs_b, ys_b))
        m_l = sum(xs_l) / len(xs_l)
        sxx_l = sum((x - m_l) ** 2 for x in xs_l)
        var = sd * sd * (1.0 / len(xs_a) + 1.0 / len(xs_b))
        if sxx_l:
            var += (c_b - c_a) ** 2 * sd * sd / sxx_l
        se = var ** 0.5
        if step < -retare_sigmas * se:
            sigmas = abs(step) / se if se else float("inf")
            raise ValueError(
                f"dose {i}: step {step * 1000:.1f} mg is {sigmas:.1f} sigma below "
                f"zero, past the {retare_sigmas} allowed. Delivered mass does not "
                "fall, so this trace spans a re-tare (spec SS3.3) the caller did "
                "not split it at"
            )

        steps.append(step)
        slopes.append(slope)

    return DoseFit(steps, sum(steps), slopes, len(steps))
