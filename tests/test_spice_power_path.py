"""The battery power path simulated (Step 9g, ruling R-L63): hardware/spice/power_path.py,
run under ngspice. Skips without ngspice; the topology itself is checked without a simulator
in tests/test_power_path.py, which also ties the bench's values to the netlist.

After the fix: switch-on inrush ~1.3 A (was 58 A as drawn here, 63-85 A in the
verification), Q1 cut ~21 ms after SW1 leaves ON at under 7 W; a plate short peaks at 78 A in
the ideal-diode FET against the SiR167DP's 120 A IDM and PACK_x stays above -0.8 V at every
lead inductance; with no GATE junction the slow corner either recovers or latches at a
current that opens a fuse within 0.1 s. The BEFORE cases re-run the Step 9e sheet and must
show each defect the verification found: the negative control that the bench can fail.
"""
import shutil
import sys
from pathlib import Path

import pytest

SPICE = Path(__file__).parents[1] / "hardware" / "spice"
if str(SPICE) not in sys.path:
    sys.path.insert(0, str(SPICE))

import power_path  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not installed")


@pytest.fixture(scope="module")
def after():
    return power_path.sweep(power_path.CASES)


@pytest.fixture(scope="module")
def before():
    return power_path.sweep(power_path.BEFORE_CASES)


def test_the_step_9g_power_path_meets_every_check(after):
    bad = power_path.failures(after, power_path.CASES)
    assert not bad, "\n".join(bad)


def test_the_step_9e_sheet_shows_every_defect_the_verification_found(before):
    """Negative control: hard-switched Q1 past the SI4435DDY's 50 A IDM, the plate short past
    it too, and PACK_B below the LTC4412HV's -14 V at 2 uH without the Schottky."""
    bad = power_path.failures(before, power_path.BEFORE_CASES)
    assert not bad, "a defect the bench should reproduce is missing:\n" + "\n".join(bad)


def test_the_after_checks_reject_the_before_sheet(before):
    """The same limits that pass the Step 9g sheet must fail the Step 9e one."""
    assert before["before_on_hold"]["IQ1_MAX"] > 3.0
    assert before["before_ps_Bsup_L2000_slow"]["PACKB_MIN"] < -2.0


def test_the_plate_short_peak_keeps_its_margin_to_idm(after):
    worst = min(r["IB_MIN"] for name, r in after.items() if name.startswith("ps_"))
    assert -worst * power_path.IDM_MARGIN <= power_path.IDM[power_path.FET_AFTER], worst


def test_without_the_gate_junction_the_slow_corner_latches_and_a_fuse_ends_it(after):
    """The docstring's argument, pinned: at 0.2 uH the slow corner latches (the healthy
    pack feeds both fuses) at a current that is >= 600 % of their 3 A rating."""
    r = after["ps_Bsup_L200_slow_noclamp"]
    assert r["IA_END"] >= 6 * power_path.FUSE_RATING and r["IB_END"] < -6 * power_path.FUSE_RATING, r
