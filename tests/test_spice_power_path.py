"""The battery power path simulated (Step 9g, ruling R-L63): hardware/spice/power_path.py,
run under ngspice. Skips without ngspice; the topology itself is checked without a simulator
in tests/test_power_path.py, which also ties the bench's values to the netlist.

After the fix: switch-on inrush ~1.3 A (was 58 A as drawn here, 63-85 A in the
verification), Q1 cut ~20 ms after SW1 leaves ON at under 7 W; a plate short peaks at 97 A at
10 nH (92 A at 25 nH, 78 A at 0.1 uH) in the ideal-diode FET against the SiRA01DP's 150 A
IDM, every FET's junction stays under 125 C from 66 C, and PACK_x stays above -0.8 V at every
lead inductance; with no GATE junction the slow corner recovers. The BEFORE cases re-run the
Step 9e sheet and must show each defect the verification found, and the REJECTED cases the
round-0 SiR167DP's latch (fix round 1, ruling R-L67): the negative controls that the bench
can fail.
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


def test_the_panel_switch_leads_keep_every_switching_limit():
    """Task 12 fix round 1: SW1 on J14, with R119 and R120. A cut lead still ends OFF."""
    res = power_path.sweep(power_path.PANEL_CASES)
    bad = power_path.failures(res, power_path.PANEL_CASES)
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


@pytest.fixture(scope="module")
def rejected():
    return power_path.sweep(power_path.REJECTED_CASES)


def test_without_the_gate_junction_the_sira01dp_recovers_at_every_inductance(after):
    """Fix round 1 (ruling R-L67): the slow corner without the GATE junction, where the
    SiR167DP latched, recovers with the SiRA01DP -- pack B's fuse current back to zero and
    pack A's back to the load."""
    for name in (n for n in after if n.endswith("_slow_noclamp")):
        r = after[name]
        assert abs(r["IB_END"]) < 0.5 and r["IA_END"] < 2.5, (name, r)


def test_the_rejected_sir167dp_latches_past_its_derated_pulse_rating(rejected):
    """The negative control for the FET choice: on this same sheet the SiR167DP latches
    (both fuses at >= 600 % of 3 A), and Q2's latched dissipation -- ~18 W, not the ~10 W
    round 0 claimed (review 1, I-2) -- takes its junction past 150 C from 66 C within the
    fuse's 0.1 s maximum opening time, by Vishay's own RC networks."""
    r = rejected["rejected_ps_Bsup_L200_slow_noclamp"]
    assert r["IA_END"] >= 6 * power_path.FUSE_RATING and r["IB_END"] < -6 * power_path.FUSE_RATING, r
    assert 15.0 < r["PQ2_END"] < 21.0, r["PQ2_END"]
    assert power_path.latch_tj(power_path.FET_REJECTED, r["PQ2_END"], 0.1) > 150.0
    assert power_path.latch_tj(power_path.FET_REJECTED, r["PQ2_END"], 18e-3) < 150.0


def test_every_fet_stays_cool_through_the_plate_short(after):
    """Review 1, I-3: the operative limit is the junction, not IDM: Q5 conducts the peak at
    VGS ~-3.5 V, outside the |VGS| >= 4.5 V the SOA charts are drawn for. Vishay's RC
    networks, from the 66 C interior, keep every FET under 125 C."""
    for name, r in after.items():
        if name.startswith("ps_"):
            assert max(r["TJ_Q1_MAX"], r["TJ_A_MAX"], r["TJ_B_MAX"]) < 125.0, (name, r)
