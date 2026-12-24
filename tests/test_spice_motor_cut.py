"""hardware/spice/motor_cut.py: the motor cut-off does no harm in health, and stops the motor (Step 9t fix round 5)."""
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "hardware" / "spice"), str(ROOT / "hardware" / "gen")]
import motor_cut as M  # noqa: E402
from check_juicer_netlist import parse_netlist  # noqa: E402

needs_ngspice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not installed")


def test_the_bench_is_the_sheets_circuit():
    net = parse_netlist(ROOT / "hardware" / "juicer" / "juicer.net")
    assert sorted(set(net.components_on_net("MOTOR_CUT_MCU"))) == ["Q203", "R223", "U56"]
    assert (net.value_of("Q203"), net.value_of("R223")) == (M.SHEET["fet"], "100k") and M.SHEET["gate_r"] == 100e3
    assert "470nF" in {net.value_of(c).split()[0] for c in net.components_on_net("VREF") if c.startswith("C")}


def test_the_hot_leakage_costs_about_the_op_amps_own_offset():
    """1.0 % of the current at the data sheet's 55 C row and 2.1 % at 66 C, less current and never
    more; the MCP6002's offset is 2.0 %. Torque only: a dose is a count of steps."""
    assert M.leak_error(55) == pytest.approx(0.010, abs=0.001)
    assert M.leak_error(M.HOT_C) < 0.022 and M.leak_error(M.HOT_C, hold=True) < 0.022
    assert M.VREF_OFFSET / M.pd.VREF == pytest.approx(0.020, abs=0.001)


@needs_ngspice
def test_an_undriven_gate_track_does_not_move_vref():
    """The MCU in reset: R223 alone holds a 110 mm track, all of whose capacitance couples to both
    aggressors. Ten times that coupling, the control, would switch Q203 on."""
    assert 9 < M.track_pf() < 12
    got = M.pickup()
    assert got["gate"] < 0.40 and got["excursion"] < 0.002 and abs(got["mean"]) < 0.001, got
    assert M.pickup(cm_pf=100)["excursion"] > 0.5


@needs_ngspice
@pytest.mark.parametrize("vbat,coil", [(8.4, "nominal"), (6.4, "slowest"), (8.4, "fastest")])
def test_the_cut_takes_the_current_away_and_gives_it_back(vbat, coil):
    """Under 0.05 A in 5 ms with the op-amp's worst offset, against 0.35 A at hold; released, no
    peak above the 1.2 A an ordinary reversal makes."""
    got = M.cut(vbat, coil, M.VREF_OFFSET)
    assert got["run"] > 0.6 and got["cut"] < 0.05 and got["rel"] < 1.2, got
