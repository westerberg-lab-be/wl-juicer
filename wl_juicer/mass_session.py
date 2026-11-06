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
  caller reads (`n_dropped`), never an omission. Every dose index ends up in
  exactly one of `SessionResult.dropped` or some `Segment.dose_indices`.
* A dropped dose's samples never stay in a neighbour's plateau. The segment on
  either side is cut at the dose's window (end at its start; begin after its end
  plus `settle_s`), and a dose that the cut leaves with no room (starting before
  the new beginning) is dropped too. Dropping the window but keeping the samples
  would turn the dose's mass into a level shift inside a plateau, and
  `fit_doses`' re-tare guard (`retare_sigmas`) only catches shifts of hundreds of
  milligrams, so a 50 mg dose would be absorbed silently.
* A segment that `fit_doses` refuses is a record (`Segment.refused` holds the
  reason; `fit` is None), not a crash and never 0 g. The rest of the session
  survives.
* The total is `None`, not 0.0, when doses existed and none was fitted, or when
  the record holds no VALID sample at all (spec SS3.3: nothing may decode as
  "valid, zero delivered"). Otherwise `total_g` is the sum of the fitted
  segments ONLY and must not be read as "delivered" unless `complete` is True.
  `complete` is False when any dose was dropped, any segment refused, or the
  record held no VALID sample.

THE EDGES OF A SEGMENT. `fit_doses` floors (`min_plateau_taus * ring_tau_s`)
every post-dose plateau but never the first dose's pre-window, which at a
segment's start holds no ring-down; and it refuses a WHOLE segment when its last
post-window is short. This module checks both ends itself. A first dose whose
pre-window fails the floor or `min_plateau_samples` is dropped and reported; so
is a last dose whose post-window fails the floor, `min_plateau_samples` or the
late-half sample count. Each drop cuts the segment at that dose's window and the
check repeats on the dose that becomes first or last. A refill shortly after a
segment's last dose therefore costs that dose, not the segment. Interior
plateaus are `fit_doses`' to refuse, and a refusal is a record.
`ring_tau_s=None` applies no floor, and `SessionResult.ring_floor_applied` says
so. The first dose's edge asymmetry (see `mass_fit`'s EDGE ASYMMETRY section,
1.77 mg against 0.99 mg for interior doses) is documented there and is NOT
corrected here.

DEPENDENCY ON FIRMWARE: DESIGN RULE 2. `fit_doses`' re-tare guard compares a
step with its own standard error, and when a plateau's scatter is exactly zero
that standard error is zero, so the guard degenerates to "reject any negative
step" -- positive steps PASS. An undithered output (spec SS6.5 DESIGN RULE 2
requires at least 1 LSB of dither, about 15.6 mg) therefore does not fail
loudly: a quantised noiseless 50 mg staircase read 46.71, 46.71, 46.71, 46.71
and 62.28 mg with nothing refused. The one exact check that is cheap is made
here: a plateau whose samples are ALL identical refuses its segment, with a
reason naming DESIGN RULE 2. There is no threshold in it. It judges only a
plateau that `fit_doses` accepts on length (`min_plateau_samples`, the late
half's count, the ring floor). A shorter plateau is `fit_doses`' to refuse, and
the reason recorded is its own, because a handful of correctly dithered samples
can be identical by chance: with 15.6 mg of dither on a 16-bit, 10 V record
tared 94 mg up, 20 doses of 50 mg 66 ms apart (about 4 samples per interior
plateau) and ring_tau_s=None, an ungated check named DESIGN RULE 2 on 55 of
seeds 1-200, all of which `fit_doses` refuses for a short late half (27 of 200
at 70 ms; none at 80 or 90 ms). Dither of less than 1 LSB but more than none
still passes unflagged and carries quantisation bias; that stays a documented
limit, enforced only by future firmware.

LIMITS

* The tare zero sits on the VALID/GUARD boundary, and the encoding cannot carry
  a valid reading below zero (spec SS3.3: the negative half is "unreachable by
  any valid measurement"; DESIGN RULE 2's dither makes a correct reading at
  zero delivered negative about half the time). `decode` puts (0.05, 0.1) V in
  GUARD, so a sub-zero baseline sample ends a segment. Every figure in this
  item is on a 6-dose, 50 mg, 2 s ITI trace (first dose 1.0 s in) with 15.6 mg
  per-sample noise, and at ring_tau_s=None unless it says tau 0.3. With no
  clamp (seeds 1-40): 107 to 147 GUARD samples, dose 0 dropped as GUARD on all
  40 seeds and no other dose dropped, complete=False on 40 of 40. Loud, but the
  first dose after every tare (session start and every refill) is lost. If the
  firmware instead clamps at 0 g, nothing is dropped and the failure is silent:
  the clamp lifts the baseline by sigma/sqrt(2*pi) = 6.22 mg at 15.6 mg, so
  dose 0 reads about 6.2 mg low, about 12% of a 50 mg dose, with complete=True.
  Measured PAIRED (same noise draws, clamp on versus tare offset 94 mg
  unclamped): the clamp's own effect on dose 0 is -6.01 mg (SE 0.08) over seeds
  1-40 and -6.25 mg (SE 0.03) over seeds 41-400. Absolute dose-0 errors in a
  40-seed run (-8.18 mg clamped) carry about 2 mg of seed noise that every
  condition shares, and are not the clamp's effect. The two firmware options
  compare as: clamp, silent -6.2 mg on the first dose after every tare;
  positive tare offset (94 mg), no guard samples in 40 seeds and a dose-0 error
  of +0.35 mg (SE 0.34) over seeds 41-400, so unbiased for the doses it keeps,
  at the cost of a constant absolute-mass offset. At tau 0.3 this trace cannot
  tell the options apart: its first dose is under the 1.5 s ring floor, so dose
  0 is dropped whatever the firmware does (as GUARD with neither, by the floor
  with the clamp or the offset) and complete=False on 40 of 40 in each case.
  This is a spec/encoding question that this module cannot settle; see Task
  M17.
* The sample immediately beside a gap is trusted as valid. A dose lost inside a
  gap may leave ring-down in the first pre-window after it; that is not
  corrected.
* Time is one clock for samples and windows; windows are plain `(start_s,
  end_s)` tuples, sorted and non-overlapping.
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
    t_start_s: float                    # first / last sample actually fitted; the
    t_end_s: float                      # run's own bounds when n_samples == 0
    n_samples: int
    dose_indices: list[int]             # caller's indices of the doses it covers
    fit: DoseFit | None                 # None exactly when refused
    refused: str | None                 # why, verbatim from fit_doses where it refused
    ended_by: Status | None             # first non-VALID status after it; None at end of record
    ended_by_fault: FaultCode | None    # that sample's fault code, if INVALID
    gap_faults: tuple[FaultCode, ...]   # every distinct fault code in the gap after it
    retare_follows: bool                # gap held REFILL_RETARE or TARING


@dataclass(frozen=True)
class SessionResult:
    segments: list[Segment]
    dropped: list[DroppedDose]
    total_g: float | None               # sum of FITTED segments only; None, see module docstring
    n_doses_total: int
    ring_floor_applied: bool
    n_valid_samples: int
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
        sets(self, "complete", self.n_dropped == 0 and self.n_refused == 0
             and self.n_valid_samples > 0)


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
    n = len(readings)

    # One pass: valid runs [first_idx, last_idx, gap_after], and every gap as
    # (g0, g1, faults, first_reading), g0/g1 being the bracketing VALID times.
    runs, gaps, i, last_run = [], [], 0, None
    while i < n:
        if readings[i].status is Status.VALID:
            j = i
            while j + 1 < n and readings[j + 1].status is Status.VALID:
                j += 1
            last_run = [i, j, None]
            runs.append(last_run)
            i = j + 1
        else:
            j = i
            while j < n and readings[j].status is not Status.VALID:
                j += 1
            faults = tuple(dict.fromkeys(
                r.fault for r in readings[i:j] if r.fault is not None))
            gap = (t_s[i - 1] if i > 0 else -_INF, t_s[j] if j < n else _INF,
                   faults, readings[i])
            gaps.append(gap)
            if last_run is not None and last_run[2] is None:
                last_run[2] = gap
            i = j
    n_valid = sum(r[1] - r[0] + 1 for r in runs)

    dropped: dict[int, DroppedDose] = {}

    def drop(k, reason):
        ws, we = dose_windows[k]
        dropped[k] = DroppedDose(k, (ws, we), ws, reason)

    for k, (ws, we) in enumerate(dose_windows):
        for (g0, g1, faults, first) in gaps:
            if ws < g1 and we > g0:
                names = ", ".join(f.name for f in faults) or first.status.value
                drop(k, f"window overlaps a non-valid interval ({names}) "
                        f"between {g0:.3f} s and {g1:.3f} s")
                break
        else:
            if not any(t_s[r[0]] <= ws and we <= t_s[r[1]] for r in runs):
                drop(k, "window lies outside the valid samples of the record")

    segments = []
    for (i0, i1, gap) in runs:
        a0, b0 = t_s[i0], t_s[i1]
        a, b = a0, b0
        # A dropped dose hanging into this segment: cut the segment at its window.
        for d in dropped.values():
            ws, we = d.window
            if a <= ws <= b and we > b:
                b = ws
            elif ws < a <= we:
                a = we + settle_s
        mine = [k for k, (ws, we) in enumerate(dose_windows)
                if k not in dropped and a0 <= ws and we <= b0]

        # Head: the first pre-window has no ring-down, so fit_doses never floors it.
        while mine:
            ws, we = dose_windows[mine[0]]
            lo, hi = bisect_left(t_s, a), bisect_right(t_s, b)
            if ws < a:
                drop(mine.pop(0), f"starts {a - ws:.3f} s before the segment can "
                     f"begin: it follows a dropped dose by less than settle_s "
                     f"({settle_s} s)")
                a = max(a, we + settle_s)       # its mass must not enter a plateau either
                continue
            if lo >= hi:
                drop(mine.pop(0), "no samples remain in the segment")
                continue
            pre_s = ws - t_s[lo]
            pre_n = min(bisect_right(t_s, ws), hi) - lo
            if floor is not None and pre_s < floor:
                why = (f"first pre-window {pre_s:.3f} s is shorter than "
                       f"{min_plateau_taus} ring time constants ({floor:.3f} s)")
            elif pre_n < min_plateau_samples:
                why = (f"first pre-window holds {pre_n} samples, "
                       f"need {min_plateau_samples}")
            else:
                break
            drop(mine.pop(0), why)
            a = we + settle_s

        # Tail: fit_doses would refuse the WHOLE segment for a short last post-window.
        while mine:
            ws, we = dose_windows[mine[-1]]
            if we > b:
                drop(mine.pop(), "window extends past the end of the segment")
                b = min(b, ws)
                continue
            bl = we + settle_s
            lo, hi = bisect_left(t_s, bl), bisect_right(t_s, b)
            if lo >= hi:
                why = f"no samples after the dose within the segment (ends {b:.3f} s)"
            else:
                post_s = t_s[hi - 1] - bl
                post_n = hi - lo
                late_n = hi - bisect_left(t_s, (bl + t_s[hi - 1]) / 2.0)
                if floor is not None and post_s < floor:
                    why = (f"last post-window {post_s:.3f} s is shorter than "
                           f"{min_plateau_taus} ring time constants ({floor:.3f} s)")
                elif post_n < min_plateau_samples:
                    why = (f"last post-window holds {post_n} samples, "
                           f"need {min_plateau_samples}")
                elif late_n < min_plateau_samples:
                    why = (f"last post-window's late half holds {late_n} samples, "
                           f"need {min_plateau_samples}")
                else:
                    break
            drop(mine.pop(), why)
            b = ws

        lo, hi = bisect_left(t_s, a), bisect_right(t_s, b)
        ts = t_s[lo:hi]
        # Every sample in [a, b] is VALID: runs are contiguous and a, b only shrink.
        grams = [r.grams for r in readings[lo:hi]]
        windows = [dose_windows[k] for k in mine]

        refused = None
        fit = None
        if windows:
            # Plateaus as fit_doses cuts them: [start, ws0], [we_k+settle, ws_k+1], ..., [we_last+settle, end].
            edges = [(ts[0], windows[0][0])]
            edges += [(windows[q][1] + settle_s,
                       windows[q + 1][0] if q + 1 < len(windows) else ts[-1])
                      for q in range(len(windows))]
            for q, (x, y) in enumerate(edges):
                p_lo, p_hi = bisect_left(ts, x), bisect_right(ts, y)
                ys = grams[p_lo:p_hi]
                # Judge only a plateau fit_doses accepts on length: a shorter one is
                # fit_doses' to refuse, for its own reason. q == 0 is the first
                # pre-window, which fit_doses only counts; every later one is a
                # post-window, which it also floors and whose late half it counts.
                # Two samples is the least that can show zero scatter at all.
                late_n = p_hi - bisect_left(ts, (x + y) / 2.0)
                if len(ys) < max(2, min_plateau_samples) or (q and (
                        (floor is not None and y - x < floor)
                        or late_n < min_plateau_samples)):
                    continue
                if min(ys) == max(ys):
                    refused = (
                        f"plateau {x:.3f}-{y:.3f} s holds {len(ys)} identical samples "
                        f"({ys[0]:.6f} g): zero scatter means the output is undithered, "
                        "which breaks spec SS6.5 DESIGN RULE 2 (at least 1 LSB of "
                        "dither). The step would carry an unmeasured quantisation bias")
                    break
        if refused is None:
            try:
                fit = fit_doses(
                    ts, grams, windows, ring_tau_s=ring_tau_s, settle_s=settle_s,
                    min_plateau_samples=min_plateau_samples,
                    min_plateau_taus=min_plateau_taus, retare_sigmas=retare_sigmas,
                )
            except ValueError as e:
                refused = str(e)

        ended, fault, gfaults, retare = None, None, (), False
        if gap is not None:
            ended, fault, gfaults = gap[3].status, gap[3].fault, gap[2]
            retare = any(f in _NEW_TARE for f in gfaults)
        segments.append(Segment(
            ts[0] if ts else a0, ts[-1] if ts else b0, len(ts), mine, fit, refused,
            ended, fault, gfaults, retare))

    fitted = sum(s.fit.n_doses for s in segments if s.fit is not None)
    if n_valid == 0 or (fitted == 0 and dose_windows):
        total = None
    else:
        total = sum(s.fit.cumulative_g for s in segments if s.fit is not None)
    return SessionResult(
        segments, [dropped[k] for k in sorted(dropped)], total,
        len(dose_windows), floor is not None, n_valid)
