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
) -> DoseFit:
    """Fit each dose's step as the difference between the plateaus either side.

    Plateau-to-plateau by construction (spec SS6.2): every transient that returns
    to baseline -- fluid momentum, dose-synchronous tube tension, ring-down --
    cancels out of a difference of two identically-shaped windows.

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
    for (pre_lo, pre_hi, post_lo, post_hi) in bounds:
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

        steps.append((l_b - l_a) - slope * (c_b - c_a))
        slopes.append(slope)

    return DoseFit(steps, sum(steps), slopes, len(steps))
