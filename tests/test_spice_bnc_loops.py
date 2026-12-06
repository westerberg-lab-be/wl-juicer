"""The two BNC loops simulated in a floating box (Step 9f, ruling R-L60): hardware/spice/
bnc_loops.py, run under ngspice. Skips without ngspice; the topology itself is checked
without a simulator in tests/test_isolation_boundary.py.

After the fix: 1.01 mA in the input LED for the whole command (the TVS's worst-case
leakage included), a typical witness LOW of 0.22 V at a 10k pull-up and 0.32 V at the 4.7k
floor (ruling R-L64), and GND at 0 V against CHASSIS floating, on an earthed bench and with
the reward cable unplugged. At VCE(sat)'s 0.3 V guarantee (25 C) the LOW is 0.40 V at 10k
and 0.505 V at 4.7k; scaled to the 66 C interior limit, 0.46 V and 0.56 V -- all held to
0.65 V: wl-sync's 0.8 V V_IL less a 0.15 V guard band. The negative control re-runs the sheet as it was before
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
