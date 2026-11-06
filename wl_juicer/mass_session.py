"""The seam between `mass.decode` and `mass_fit.fit_doses`.

`fit_doses` requires ONE validity-clean, single-tare interval and cannot check
it: it works in grams and never sees volts. This module is the caller that makes
the precondition true. It decodes the recorded channel, splits it at every
non-VALID sample, fits each piece on its own, and returns a record in which
nothing is silently absent.

THE RULES IT KEEPS

* Every non-VALID sample ends a segment, and the fault that ended it travels
  with the segment. Nothing is interpolated across a gap, and the segments
  either side of a REFILL_RETARE or TARING are never differenced (spec SS3.3).
  The session total is the sum of the segments: the only place a refill adds up.
* A dose whose window overlaps a non-VALID interval is DROPPED AND REPORTED,
  with its index, window, time and reason. A dropped dose is a number the
  caller reads (`n_dropped`), never an omission.
* A dropped dose's samples never stay in a neighbour's plateau. The segment on
  either side is cut at the dose's window (end at its start; begin after its end
  plus `settle_s`). Dropping the window but keeping the samples would turn the
  dose's mass into a level shift inside a plateau, and `fit_doses`' re-tare
  guard (`retare_sigmas`) only catches shifts of hundreds of milligrams, so a
  50 mg dose would be absorbed silently. See
  test_a_dropped_dose_never_becomes_a_level_shift_inside_a_neighbours_plateau.
* A segment that `fit_doses` refuses is a record (`Segment.refused` holds the
  reason; `fit` is None), not a crash and never 0 g. The rest of the session
  survives. The total is then visibly partial: `complete` is False, and
  `n_dropped`, `n_refused` and `n_doses_unfitted` say how much is missing.
  `total_g` is the sum of the fitted segments ONLY and must not be read as
  "delivered" unless `complete` is True.

THE FIRST PRE-WINDOW. `fit_doses` applies its `min_plateau_taus * ring_tau_s`
floor to every post-dose plateau but never to the first dose's pre-window, which
at a segment's start holds no ring-down. This module applies the same floor to
each segment's first pre-window. A first dose that fails it is dropped and
reported (its samples cut out per the rule above), and the check repeats on the
dose that becomes first. `ring_tau_s=None` applies no floor, and
`SessionResult.ring_floor_applied` says so. The first dose's edge asymmetry (see
`mass_fit`'s EDGE ASYMMETRY section, 1.77 mg against 0.99 mg for interior doses)
is documented there and is NOT corrected here.

DEPENDENCY ON FIRMWARE, STATED NOT FIXED. `fit_doses`' re-tare guard compares a
step with its own standard error, and when a plateau's scatter is exactly zero
that standard error is zero, so the guard degenerates to "reject any negative
step". Real records escape this only because spec SS6.5's DESIGN RULE 2 holds:
the module must leave at least 1 LSB of dither on the output. That rule is
enforced by future firmware, not here. If it is broken the failure is a refused
segment (a record, never a zero), which is why no check is added.

LIMITS. The sample immediately beside a gap is trusted as valid. A dose lost
inside a gap may leave ring-down in the first pre-window after it; that is not
corrected. Time is one clock for samples and windows; windows are plain
`(start_s, end_s)` tuples, sorted and non-overlapping.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field

from wl_juicer.mass import FaultCode, Status, decode
from wl_juicer.mass_fit import DoseFit, fit_doses

_NEW_TARE = (FaultCode.REFILL_RETARE, FaultCode.TARING)
_INF = float("inf")


@dataclass(frozen=True)
class DroppedDose:
    index: int                          # position in the caller's dose_windows
    window: tuple[float, float]
    at_s: float                         # when it was (start of its window)
    reason: str


@dataclass(frozen=True)
class Segment:
    t_start_s: float                    # first / last sample actually fitted
    t_end_s: float
    n_samples: int
    dose_indices: list[int]             # caller's indices of the doses it covers
    fit: DoseFit | None                 # None exactly when refused
    refused: str | None                 # fit_doses' reason, verbatim
    ended_by: Status | None             # first non-VALID status after it; None at end of record
    ended_by_fault: FaultCode | None    # that sample's fault code, if INVALID
    gap_faults: tuple[FaultCode, ...]   # every distinct fault code in the gap after it
    retare_follows: bool                # gap held REFILL_RETARE or TARING


@dataclass(frozen=True)
class SessionResult:
    segments: list[Segment]
    dropped: list[DroppedDose]
    total_g: float                      # sum of FITTED segments only
    n_doses_total: int
    ring_floor_applied: bool
    n_dropped: int = field(init=False)
    n_refused: int = field(init=False)
    n_doses_fitted: int = field(init=False)
    n_doses_unfitted: int = field(init=False)
    complete: bool = field(init=False)

    def __post_init__(self):
        sets = object.__setattr__
        sets(self, "n_dropped", len(self.dropped))
        sets(self, "n_refused", sum(1 for s in self.segments if s.refused))
        sets(self, "n_doses_fitted",
             sum(s.fit.n_doses for s in self.segments if s.fit is not None))
        sets(self, "n_doses_unfitted", self.n_doses_total - self.n_doses_fitted)
        sets(self, "complete", self.n_dropped == 0 and self.n_refused == 0)


def segment_session(
    t_s: list[float],
    volts: list[float],
    dose_windows: list[tuple[float, float]],
    *,
    ring_tau_s: float | None,
    settle_s: float = 0.05,
    min_plateau_samples: int = 4,
    min_plateau_taus: float = 5.0,
    retare_sigmas: float = 8.0,
) -> SessionResult:
    """Decode `volts`, split at every non-VALID sample, fit each segment.

    The keyword arguments are `fit_doses`' own, with its defaults; `ring_tau_s`
    is required for the same reason it is there.
    """
    if len(t_s) != len(volts):
        raise ValueError(f"{len(t_s)} times but {len(volts)} samples")
    if any(b < a for a, b in zip(t_s, t_s[1:])):
        raise ValueError("t_s must be non-decreasing")
    for i, (ws, we) in enumerate(dose_windows):
        if we < ws or (i and ws < dose_windows[i - 1][1]):
            raise ValueError("dose_windows must be sorted, non-overlapping (start, end)")

    floor = None if ring_tau_s is None else min_plateau_taus * ring_tau_s
    readings = [decode(v) for v in volts]

    # Valid runs as (first_idx, last_idx), and the gaps between them as
    # (g0, g1, faults, first_reading): g0/g1 are the bracketing VALID sample times.
    runs, gaps, i, n = [], [], 0, len(readings)
    while i < n:
        if readings[i].status is Status.VALID:
            j = i
            while j + 1 < n and readings[j + 1].status is Status.VALID:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            j = i
            while j < n and readings[j].status is not Status.VALID:
                j += 1
            faults = tuple(dict.fromkeys(
                r.fault for r in readings[i:j] if r.fault is not None))
            g0 = t_s[i - 1] if i > 0 else -_INF
            g1 = t_s[j] if j < n else _INF
            gaps.append((g0, g1, faults, readings[i]))
            i = j

    dropped: dict[int, DroppedDose] = {}
    for k, (ws, we) in enumerate(dose_windows):
        for (g0, g1, faults, first) in gaps:
            if ws < g1 and we > g0:
                names = ", ".join(f.name for f in faults) or first.status.value
                dropped[k] = DroppedDose(
                    k, (ws, we), ws,
                    f"window overlaps a non-valid interval ({names}) "
                    f"between {g0:.3f} s and {g1:.3f} s")
                break

    # [a, b, ended_by status, its fault, every fault in the gap, retare?]
    seg_specs = []
    for (i0, i1) in runs:
        nxt = next((g for g in gaps if g[0] == t_s[i1]), None)
        if nxt is None:
            seg_specs.append([t_s[i0], t_s[i1], None, None, (), False])
        else:
            seg_specs.append([t_s[i0], t_s[i1], nxt[3].status, nxt[3].fault,
                              nxt[2], any(f in _NEW_TARE for f in nxt[2])])

    # A dose in no segment's span at all (before / after the record) is dropped.
    for k, (ws, we) in enumerate(dose_windows):
        if k not in dropped and not any(s[0] <= ws and we <= s[1] for s in seg_specs):
            dropped[k] = DroppedDose(k, (ws, we), ws,
                                     "window lies outside the valid samples of the record")

    segments = []
    for (a, b, ended, fault, faults, retare) in seg_specs:
        # A dropped dose hanging into this segment: cut the segment at its window.
        for d in dropped.values():
            ws, we = d.window
            if a <= ws <= b and we > b:
                b = ws
            elif ws < a <= we:
                a = we + settle_s
        mine = [k for k, (ws, we) in enumerate(dose_windows)
                if k not in dropped and a <= ws and we <= b]

        # The first pre-window has no ring-down, so fit_doses never floors it.
        while floor is not None and mine:
            ws, we = dose_windows[mine[0]]
            first_t = t_s[bisect_left(t_s, a)]
            if ws - first_t >= floor:
                break
            k = mine.pop(0)
            dropped[k] = DroppedDose(
                k, (ws, we), ws,
                f"first pre-window {ws - first_t:.3f} s is shorter than "
                f"{min_plateau_taus} ring time constants ({floor:.3f} s)")
            a = we + settle_s

        lo, hi = bisect_left(t_s, a), bisect_right(t_s, b)
        ts = t_s[lo:hi]
        if not ts:
            continue
        # Every sample in [a, b] is VALID: runs are contiguous and a, b only shrink.
        grams = [r.grams for r in readings[lo:hi]]
        windows = [dose_windows[k] for k in mine]
        try:
            fit = fit_doses(
                ts, grams, windows, ring_tau_s=ring_tau_s, settle_s=settle_s,
                min_plateau_samples=min_plateau_samples,
                min_plateau_taus=min_plateau_taus, retare_sigmas=retare_sigmas,
            )
            why = None
        except ValueError as e:
            fit, why = None, str(e)
        segments.append(Segment(ts[0], ts[-1], len(ts), mine, fit, why,
                                ended, fault, faults, retare))

    total = sum(s.fit.cumulative_g for s in segments if s.fit is not None)
    return SessionResult(
        segments, [dropped[k] for k in sorted(dropped)], total,
        len(dose_windows), floor is not None)
