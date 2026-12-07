"""The two BNC loops simulated in a floating box (Step 9f, ruling R-L60): hardware/spice/
bnc_loops.py, run under ngspice. Skips without ngspice; the topology itself is checked
without a simulator in tests/test_isolation_boundary.py.

After the fix: 1.01 mA in the input LED for the whole command (the TVS's worst-case
leakage included), a typical witness LOW of 0.22 V at the 10k floor (a requirement since
ruling R-L65), and GND at 0 V against CHASSIS floating, on an earthed bench and with the
reward cable unplugged. At 10k the LOW is 0.40 V at VCE(sat)'s 0.3 V guarantee (25 C), 0.46 V
scaled to the 66 C interior limit, and 0.51 V aged ten years (Toshiba's Dt 0.5) at 66 C --
all held to 0.65 V: wl-sync's 0.8 V V_IL less a 0.15 V guard band. Aged, the retired 4.7k
floor loses the LOW (1.9 V), which is why the floor is 10k. The kiosk's bounded drive puts
0.613 mA in the input LED (ruling R-L66): >= 0.61 mA, 1.23x the 0.5 mA per-board screen,
CTR >= 8.2 % for R19's 50 uA. The negative control re-runs the sheet as it was before
Step 9f and must show the defect the independent check found: GND lifted ~4.9 V and the
witness HIGH for the command's length while armed -- and must show it vanish on an earthed
bench, which is why commissioning would not have caught it.
"""
import shutil
import sys
from pathlib import Path

import pytest

SPICE = Path(__file__).parents[1] / "hardware" / "spice"
if str(SPICE) not in sys.path:
    sys.path.insert(0, str(SPICE))

import bnc_loops  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not installed")


@pytest.fixture(scope="module")
def after():
    return bnc_loops.sweep(fixed=True)


@pytest.fixture(scope="module")
def before():
    return bnc_loops.sweep(fixed=False)


def test_the_fixed_loops_meet_every_check(after):
    bad = bnc_loops.failures(after)
    assert not bad, "\n".join(bad)


def test_the_old_loops_forge_a_dose_while_floating(before):
    """Negative control: the topology before Step 9f, armed, floating, 10k pull-up."""
    r = before["A_armed_10k"]
    assert r["VG_MID"] > 4.0, r
    assert r["VWS_MID"] > 2.0, f"the witness did not go HIGH under a reward command: {r}"
    assert abs(r["ILED_MID"]) < 10e-6, r
    assert bnc_loops.failures(before), "the checks pass on the defective topology"


def test_an_earthed_bench_hides_the_old_defect(before):
    """The reason the defect would have survived commissioning."""
    r = before["E_bench_earthed"]
    assert 0.95e-3 < r["ILED_MID"] < 1.10e-3 and r["VWS_MID"] < 0.25, r


def test_the_kiosks_bounded_drive_clears_the_per_board_screen(after):
    """Ruling R-L66: VOH 3.8 V, VF 1.4285 V, the kiosk's 100 ohm and R17/R18 at +1 %, its
    47k at -1 %. >= 0.61 mA; 0.613 mA needs CTR 8.2 % for R19's 50 uA, and is 1.23x the
    0.5 mA at which spec Sec.12 requires every board to switch."""
    i = after["I_kiosk_bounded"]["ILED_MID"]
    assert i >= 0.61e-3, i
    assert i == pytest.approx(0.613e-3, abs=0.002e-3)
    assert 100 * bnc_loops.ctr_needed(i) == pytest.approx(8.2, abs=0.05)
    assert i / bnc_loops.I_SCREEN == pytest.approx(1.23, abs=0.01)


def test_the_bounded_drive_needs_the_one_percent_parts():
    """Why R17/R18's Value carries 1 %: at 5 % the bounded drive falls under 0.61 mA."""
    assert bnc_loops.TOL_INPUT == 0.01
    kw = dict(bnc_loops.KIOSK_BOUNDED, rtol=0.05)
    import tempfile
    with tempfile.TemporaryDirectory() as wd:
        i = bnc_loops.run(wd, "k5", armed=True, **kw)["ILED_MID"]
    assert 0.5e-3 < i < 0.61e-3, i


def test_the_aged_sink_sets_the_10k_floor(after):
    """Ruling R-L65: Toshiba's saturated-CTR guarantee x Dt 0.5 (AKX00788 p.12) x 66 C
    x0.75 leaves 0.71 mA -- a design figure, not a guarantee (review 1, M-2); 10k asks
    0.49 mA (1.46x; tolerates Dt down to ~0.34), 4.7k asks 1.0 mA. AKX00788 p.16 counts
    temperature once; counted twice (W7, knee x1.20 as well) the LOW is 0.589 V, still
    inside LOW_REQ (review 1, M-3)."""
    assert bnc_loops.ISINK_AGED == pytest.approx(0.709e-3, abs=0.001e-3)
    assert bnc_loops.pullup_demand(bnc_loops.FLOOR_PULLUP) == pytest.approx(0.485e-3, abs=0.001e-3)
    assert bnc_loops.pullup_demand(4.7e3) > bnc_loops.ISINK_AGED
    assert bnc_loops.dt_tolerated(bnc_loops.FLOOR_PULLUP) == pytest.approx(0.34, abs=0.005)
    assert bnc_loops.ISINK_AGED / bnc_loops.pullup_demand(bnc_loops.FLOOR_PULLUP) == \
        pytest.approx(1.46, abs=0.005)
    assert after["W6_aged_10k_66C"]["VWS_MID"] <= bnc_loops.LOW_REQ
    # Ruling R-L71: the floor is 10k nominal, +-1 % allowed. At 9.90k: 0.490 mA, 1.45x.
    assert bnc_loops.pullup_demand(bnc_loops.FLOOR_PULLUP_MIN) == \
        pytest.approx(0.490e-3, abs=0.001e-3)
    assert bnc_loops.ISINK_AGED / bnc_loops.pullup_demand(bnc_loops.FLOOR_PULLUP_MIN) == \
        pytest.approx(1.45, abs=0.005)
    assert after["W6m_aged_9k9_66C"]["VWS_MID"] <= bnc_loops.LOW_REQ
    assert after["W7_aged_10k_66C_knee"]["VWS_MID"] == pytest.approx(0.589, abs=0.003)
    assert after["W7_aged_10k_66C_knee"]["VWS_MID"] <= bnc_loops.LOW_REQ
    assert after["Y_aged_4k7_66C"]["VWS_MID"] > bnc_loops.VIL_WSYNC


def test_the_pullup_ceiling_holds_the_released_high_against_the_leak_budget(after):
    """Rulings R-L70, R-L71: wl-sync's pull-up to +5V is asked for as 10k-47k. At 47k, a
    4.75 V rail and the whole 43 uA promise leaking, the released HIGH clears V_IH 2.0 V +
    0.15 V; at 68k it does not. (4.75 - 2.15) / 43 uA = 60.5 kOhm."""
    assert bnc_loops.LEAK_BUDGET == pytest.approx(43e-6)
    # wl-touchtrain's Sec.15.4 (main 3e11dcf): R34 10k 0.1 % (its R71), taken at 10.01k,
    # 51.00 uA in all, 44.00 uA ours less its 7 uA, 43.95 uA after its ESD321's 50 nA; our
    # 43 uA leaves it ~0.95 uA, ~9.5 mV at its node.
    theirs = (3.2505 - 2.74) / 10.01e3 - 7e-6
    assert theirs == pytest.approx(44.00e-6, abs=0.005e-6)
    headroom = theirs - 0.05e-6 - bnc_loops.LEAK_BUDGET
    assert headroom == pytest.approx(0.95e-6, abs=0.005e-6)
    assert headroom * 10.01e3 == pytest.approx(9.5e-3, abs=0.05e-3)
    assert 5.00 - 10e3 * bnc_loops.LEAK_BUDGET == pytest.approx(4.57)   # the Sec.12 fixture
    limit = (bnc_loops.VPU_LOW - bnc_loops.HIGH_REQ) / bnc_loops.LEAK_BUDGET
    assert limit == pytest.approx(60.5e3, abs=0.1e3)
    assert bnc_loops.CEILING_PULLUP < limit < 68e3
    assert after["Z_released_47k_43uA"]["VWS_MID"] >= bnc_loops.HIGH_REQ
    assert after["Z_released_68k_43uA"]["VWS_MID"] < bnc_loops.HIGH_REQ
    # wl-sync's own bound at the 10k floor, reported beside the 43 uA promise in spec Sec.12.
    assert (bnc_loops.VPU_LOW - bnc_loops.HIGH_REQ) / bnc_loops.FLOOR_PULLUP == \
        pytest.approx(260e-6, abs=1e-6)


def test_the_ceiling_names_the_rail(after):
    """Rulings R-L70a, R-L71: to +3V3 (3.135 V at -5 %) the 43 uA limit is 22.9k; the ask is
    18k (2.36 V), not 22k (39 mV over); 47k, the +5V ceiling, loses the released HIGH there."""
    limit = (bnc_loops.VPU_LOW_3V3 - bnc_loops.HIGH_REQ) / bnc_loops.LEAK_BUDGET
    assert limit == pytest.approx(22.9e3, abs=0.1e3)
    assert bnc_loops.CEILING_PULLUP_3V3 < 22e3 < limit
    assert bnc_loops.VPU_LOW_3V3 - 18e3 * bnc_loops.LEAK_BUDGET == pytest.approx(2.361, abs=0.001)
    assert bnc_loops.VPU_LOW_3V3 - 22e3 * bnc_loops.LEAK_BUDGET - bnc_loops.HIGH_REQ == \
        pytest.approx(0.039, abs=0.001)
    assert after["Z3_released_18k_43uA"]["VWS_MID"] >= bnc_loops.HIGH_REQ
    assert after["Z3_released_47k_43uA"]["VWS_MID"] < bnc_loops.HIGH_REQ
