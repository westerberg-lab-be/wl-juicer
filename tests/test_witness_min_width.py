"""The decoder's minimum dose width (Task 9e item 1), held against the placed witness stage.

`wl_xreward/witness.py` refuses a completed HIGH shorter than `JuicerConfig.min_dose_ms` =
(200N - 97) step periods. That number is not a tolerance: it is derived from
`hardware/gen/gen_juicer_sequencer.py` (the derivation is at `DOSE_SHORTFALL_STEPS`). The
line has risen by a dose's 97th commanded step edge, because `IDX_FRESH` forces it at
v = 96, and it cannot fall before `DOSE_ACTIVE` does. So the coupling between the decoder
and the circuit is invisible from either file. If the circuit ever certifies a narrower
pulse, the decoder would silently refuse a dose the board delivered. This file is the
check that would notice.

It drives the gate-level model of `tests/test_witness_logic.py` and adds no model of its
own. It measures:
  * the narrowest pulse the placed board certifies, with a rotor that sits still until
    the forced rise at v = 96 and then catches up without ever leading the commanded
    phase. It turns all N revolutions and is certified, 200N - 95 steps wide. It does not
    depend on Task 9d Step 8g's open hole, a rotor that starts behind the index window,
    which certifies a pulse one step narrower (200N - 96) one revolution short. That case
    is measured by the strict xfails of families b and c, and it stops being certified
    once Step 8g's fix lands;
  * a healthy dose at every N, which must clear the minimum by about 96 steps.
The model's step period is 1 ms, so its widths are in milliseconds at 1 kHz. The model
holds `DOSE_ACTIVE` for whole steps, half a step longer than the board's down-counter
does, so the board's extreme is half a step narrower than the model's: 200N - 96.5
against a minimum of 200N - 97.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import test_witness_logic as W           # noqa: E402
from tests.test_witness_logic import build_graph    # noqa: E402
from wl_xreward.witness import JuicerConfig           # noqa: E402

V_FORCED_RISE = 96          # IDX_FRESH, WD_HI's Q3: the line is HIGH by here regardless


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def at_1khz(revolutions):
    return JuicerConfig(revolutions, 200.0, 50.0 * revolutions, True, True)


def rotor_still_then_catches_up(revolutions):
    """Still until v = 96, then fast enough to reach one revolution exactly at v = 200,
    then on the commanded phase. It never leads, (t - 96) * 200/104 <= t for t <= 200,
    so it keeps P-POWERED. It never reverses, so the direction samplers stay quiet. Its
    first crossing is at v = 200, inside the honoured band, and it turns all N
    revolutions. No stepper in sync moves like this: a rotor 96 steps behind has pulled
    out. The circuit's premises allow it, and the decoder's minimum must too."""
    total = revolutions * W.STEPS_PER_REV

    def traj(t):
        if t <= V_FORCED_RISE:
            s = 0.0
        elif t < W.STEPS_PER_REV:
            s = (t - V_FORCED_RISE) * W.STEPS_PER_REV / (W.STEPS_PER_REV - V_FORCED_RISE)
        else:
            s = min(t, total)
        return s * W.COUNTS_PER_STEP
    return traj


@pytest.mark.parametrize("idx_start", W.ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_the_narrowest_pulse_the_placed_board_certifies_is_not_under_the_minimum(
        graph, revolutions, idx_start):
    rise, fall, turned = W.Bench(graph, idx_start).dose(
        revolutions, rotor=rotor_still_then_catches_up(revolutions))
    assert rise is not None and fall is not None, (
        f"N={revolutions}: the still-then-catch-up dose was not certified, so this test "
        f"no longer measures the narrowest certified pulse. Find the trajectory that does "
        f"before trusting witness.DOSE_SHORTFALL_STEPS again"
    )
    assert turned == pytest.approx(revolutions, abs=0.001)
    width = fall - rise
    minimum = at_1khz(revolutions).min_dose_ms
    assert rise == pytest.approx(V_FORCED_RISE, abs=0.05), (
        f"N={revolutions}: the line rose at {rise}, not at the forced v = 96"
    )
    assert width >= minimum, (
        f"N={revolutions}: the placed board certified a {width:.3f} ms pulse, under the "
        f"decoder's {minimum} ms minimum. witness.py would refuse this dose as a ShortHigh "
        f"although the board says it delivered"
    )
    # Tight, not padded: the extreme lands within the synchroniser's two steps of
    # (200N - 96). If it moves further, re-derive the minimum, which could then rise.
    assert width <= minimum + 1.0 + W.FALL_SYNC_STEPS, (
        f"N={revolutions}: the narrowest certified pulse is {width:.3f} ms, more than "
        f"{1.0 + W.FALL_SYNC_STEPS} ms above the {minimum} ms minimum. The circuit has "
        f"changed under the derivation at witness.DOSE_SHORTFALL_STEPS"
    )


@pytest.mark.parametrize("idx_start", W.ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_a_healthy_dose_clears_the_minimum_by_most_of_the_forced_rise(
        graph, revolutions, idx_start):
    rise, fall, turned = W.run_dose(graph, revolutions, idx_start)
    assert rise is not None and fall is not None
    margin = (fall - rise) - at_1khz(revolutions).min_dose_ms
    assert 95.0 <= margin <= 97.0 + W.FALL_SYNC_STEPS, (
        f"N={revolutions}: a healthy dose's pulse sits {margin:.3f} ms above the minimum"
    )
