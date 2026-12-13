"""hardware/spice/motor_start.py: the rotor model behind spec Sec.5.1's comparison of step rates. Its
motor torque is inferred, so these tests hold the comparison, not the pump."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "hardware" / "spice"))
import motor_start as M  # noqa: E402

HEAVY = 3e-6        # twice the bare rotor's inertia: a stand-in for the pump head's


def test_a_dose_at_675_hz_keeps_step_and_never_moves_backwards():
    turned, back, _ = M.dose([0.0, 0.02, 0.04, 0.05], 675, HEAVY)
    assert all(abs(t - 200) < 0.5 for t in turned), turned
    assert all(b < 0.05 for b in back), back


def test_the_old_rate_loses_step_at_a_load_the_new_one_carries():
    """The control for the test above: the same loads, at 1000 Hz."""
    turned, _back, _ = M.dose([0.02, 0.04, 0.05], 1000, HEAVY)
    assert abs(turned[0] - 200) < 0.5
    assert turned[1] < 100 and turned[2] < 100, turned


def test_a_load_over_the_motors_torque_stalls_it_and_shows_backward_motion():
    turned, back, _ = M.dose([0.07], 675, HEAVY)
    assert turned[0] < 5 and back[0] > 0.1
