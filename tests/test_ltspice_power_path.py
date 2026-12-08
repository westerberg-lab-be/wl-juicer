"""Step 9g round 2 (ruling R-L67 (5)): the plate short on ADI's own controller models.

hardware/spice/power_path.py runs ADI's encrypted LTC4412, LTC4414 and LTC4416 models in
LTspice (the CONTROLLERS registry; LTspice 26 for macOS in its CrossOver bottle, batch mode).
Skips where LTspice is not installed. The behavioural model's figures, which these are read
against, come from tests/test_spice_power_path.py (ngspice).

What these pin:
  * each ADI model reproduces its own data sheet's gate timing at that sheet's test
    conditions -- a model that does not is evidence of nothing;
  * what each model ASSUMES below its documented supply range: ADI's LTC4412 still turns the
    FET off with its SENSE at 1.8 V (not at 1.5 V); the LTC4416's channel does not below
    3.5 V even with its other input at 6 V;
  * on the sheet (SiRA01DP, 1k gate resistors), a plate short on the supplying pack at
    0.5 uH takes VCELL below 2.5 V on ADI's LTC4412 too (2.27 V on its typical part) -- the
    residual is in the maker's model, not only in ours -- and it recovers. (The "slow-
    equivalent" gate-load stand-in gives 2.29 V: it RAISES the minimum against the typical
    part, so it does not bound a slow part; review 1, I-2.) Round 0's SiR167DP, which latched
    on the behavioural slow corner, recovers on ADI's model;
  * on the same bench the LTC4414 turns the FET off with VCELL near 5.8 V, far inside its
    3.0 V minimum, and the check that passes it fails the LTC4412HV (the negative control).
    Since Step 9m (ruling R-L75) the LTC4414 is the sheet's controller (U4, U5) and
    power_path.CONTROLLER; tests/test_power_path.py pins that.

Runtime: ~30 LTspice characterisation runs and four plate shorts, several minutes.
"""
import os
import sys
from pathlib import Path

import pytest

from tests import toolchains

SPICE = Path(__file__).parents[1] / "hardware" / "spice"
if str(SPICE) not in sys.path:
    sys.path.insert(0, str(SPICE))

import power_path  # noqa: E402

# The only executable evidence for spec sec.14's LTC4414 recommendation (review 1, M-9): it
# skips where LTspice 26's CrossOver bottle is missing, and FAILS instead under
# WLJ_REQUIRE_TOOLCHAINS=1 (tests/toolchains.py), so a skip can be refused.
#
# One xdist group (Task 11 review 1, M-15): the module-scoped fixtures run six concurrent
# LTspice/CrossOver runs each, capped at 600 s wall clock (hardware/spice/power_path.py). Spread
# over several workers beside the rest of the suite they were STOPPED at -n 8 (842 s setup);
# grouped, one worker runs the whole module. The root conftest.py sets --dist loadgroup under -n
# and passes it to the workers.
pytestmark = [toolchains.needs(not power_path.ltspice_available(),
                               "LTspice 26 (CrossOver bottle 'ltspice') is wl.yaml's third_party"),
              pytest.mark.xdist_group("ltspice_power_path")]

CASES = ("r2_ltc4412_adi_Bsup_L500", "r2_ltc4412_adi_Bsup_L500_sloweq",
         "r2_ltc4414_adi_Bsup_L500_sloweq", "r2_ltc4412_adi_Bsup_L200_sir167dp")


@pytest.fixture(scope="module")
def timing():
    t = power_path.characterise()
    stopped = [k for k, v in t.items() if v == power_path.STOPPED]
    assert not stopped, f"LTspice runs that did not complete: {stopped}"
    return t


@pytest.fixture(scope="module")
def r2_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("round2")


@pytest.fixture(scope="module")
def r2(r2_dir):
    cases = [c for c in power_path.ROUND2_CASES if c[0] in CASES]
    assert len(cases) == len(CASES)
    keep = os.environ.get("POWER_PATH_KEEP_RAW")
    os.environ["POWER_PATH_KEEP_RAW"] = "1"     # the negative control re-reads a waveform
    try:
        return power_path.round2(cases, jobs=len(cases), workdir=str(r2_dir))
    finally:
        if keep is None:
            os.environ.pop("POWER_PATH_KEEP_RAW")


def test_each_adi_model_reproduces_its_data_sheets_gate_timing(timing):
    """4412hvfs p.3 (1 nF: tG(OFF) 13 typ / 22 max us, tG(ON) 110 / 175 us); 4414fc p.3
    (17 nF: <= 20 us, <= 600 us); 4416fa p.3 (17 nF: <= 30 us, <= 60 us)."""
    for part, (_lib, _i, _cg, _von, (off_typ, off_max), (on_typ, on_max)) in \
            power_path.DATASHEET_TIMING.items():
        off, on = timing[(part, "off")], timing[(part, "on")]
        assert off is not None and on is not None, (part, off, on)
        assert off <= off_max and on <= on_max, (part, off, on)
        if off_typ:
            assert abs(off / off_typ - 1) < 0.15 and abs(on / on_typ - 1) < 0.15, (part, off, on)
    # pinned: what the slow-equivalent gate load is scaled from
    for ctl, part in (("ltc4412_adi", "LTC4412"), ("ltc4414_adi", "LTC4414"),
                      ("ltc4416_adi", "LTC4416")):
        assert timing[(part, "off")] == pytest.approx(power_path.TG_OFF_MODEL[ctl], rel=0.02)


def test_what_the_adi_models_assume_below_their_documented_range(timing):
    """The reverse turn-off a plate short asks for, SENSE (VS) held low while the controller's
    own input collapses. ADI's LTC4412 model still turns the FET off at 1.8 V -- below the
    2.5 V its data sheet documents (4412hvfs p.2), so its recovery below 2.5 V is the model's
    assumption, not a guarantee -- and not at 1.5 V. The LTC4416's channel needs VS above
    3.5 V even with V1 at 6 V (its channel rail is the higher of Vn and VS, 4416fa p.6)."""
    assert timing[("LTC4412", 1.8)] is not None and timing[("LTC4412", 1.5)] is None
    assert timing[("LTC4414", 1.8)] is not None and timing[("LTC4414", 1.5)] is None
    assert timing[("LTC4416", 3.5)] is None and timing[("LTC4416", 4.0)] is not None


def test_every_round2_run_answered_its_case(r2):
    """LTspice's timestep collapses on these models, so a stopped run is common and must not
    pass silently. An LTC4412 run counts only under power_path._covered (the event and pack
    A's takeover); an LTC4414 run, which stalls at the takeover, counts only for the turn-off,
    under power_path.turn_off (ruling R-L74)."""
    for name, r in r2.items():
        if "ltc4412_adi" in name:
            assert r["ABORTED"] == 0.0, (name, r)
        else:
            assert r["TURNED_OFF"] == 1.0, (name, r)


def test_adis_ltc4412_takes_vcell_below_its_range_and_recovers(r2):
    """The residual is in the maker's model too: 2.27 V on ADI's typical part (behavioural
    typ 2.87 V, slow 1.98 V at the same 0.5 uH), below 2.5 V for ~5-6 us. It recovers: pack
    B's current back to ~0, pack A carrying the load. The pin is not pulled below -0.3 V on
    ADI's model (the behavioural slow corner put it at -0.63 V)."""
    for name in ("r2_ltc4412_adi_Bsup_L500", "r2_ltc4412_adi_Bsup_L500_sloweq"):
        r = r2[name]
        assert 2.0 < r["VCELL_MIN"] < 2.5, (name, r["VCELL_MIN"])     # non-vacuous: below 2.5
        assert r["VCELL_BELOW_25_US"] > 1.0, (name, r)
        assert abs(r["IB_END"]) < 0.5 and 0.5 < r["IA_END"] < 2.5, (name, r)
        assert r["GATEB_MIN"] > -0.3, (name, r["GATEB_MIN"])


def test_the_rejected_sir167dp_recovers_on_adis_model(r2):
    """Round 0's SiR167DP latched on the behavioural model's slow corner without the GATE
    junction (tests/test_spice_power_path.py's REJECTED cases). ADI's model takes VCELL to
    ~2.1 V with it and still turns it off: the latch was the behavioural model's assumption
    below the range, and so is this recovery."""
    r = r2["r2_ltc4412_adi_Bsup_L200_sir167dp"]
    assert r["VCELL_MIN"] < 2.5 and abs(r["IB_END"]) < 0.5 and 0.5 < r["IA_END"] < 2.5, r


def test_the_ltc4414_keeps_vcell_inside_its_range_and_the_check_can_fail(r2):
    """The LTC4414 (4414fc: 3.0 V minimum, tG(OFF) <= 20 us at 17 nF) with the gate load that
    stretches ADI's model to that maximum turns the shorted pack's FET off (feed above 1 A for
    ~15 us, then pack B's current ~0, its gate off) with VCELL above 5 V throughout. The run
    stops where pack A's LTC4414 starts conducting (~80 us later, LTspice's timestep collapse):
    the takeover itself is not simulated, so this pins the turn-off, not the recovery. The same
    >= 3.0 V check fails the LTC4412HV (the negative control)."""
    r = r2["r2_ltc4414_adi_Bsup_L500_sloweq"]
    assert r["TURNED_OFF"] == 1.0, r                 # power_path.turn_off(): ruling R-L74
    assert r["VCELL_MIN"] >= 5.0, r["VCELL_MIN"]
    assert r.get("VCELL_BELOW_30_US", 0.0) == 0.0
    assert "TREV2" in r and r["REV_US"] < 20.0, r
    assert r2["r2_ltc4412_adi_Bsup_L500_sloweq"]["VCELL_MIN"] < 3.0


def test_a_run_cut_before_the_turn_off_does_not_count(r2, r2_dir):
    """The negative control for turn_off() (ruling R-L74): the same LTC4414 waveform, cut
    3 us after the short -- with pack B's FET still carrying the reverse feed -- must not
    count as turned off; whole, it does. And the LTC4412HV's own run, which does recover,
    counts under the same rule, so the rule is not one only the LTC4414 can pass."""
    d = power_path.read_raw(str(r2_dir / "r2_ltc4414_adi_Bsup_L500_sloweq.raw"))
    t0, tstop = power_path.T_EV, 0.8e-3
    whole = power_path.raw_measures(d, t0, tstop)
    assert whole["TURNED_OFF"] == 1.0, whole
    k = next(i for i, x in enumerate(d["t"]) if x >= t0 + 3e-6)
    cut = power_path.raw_measures({n: v[:k] for n, v in d.items()}, t0, tstop)
    assert "TREV1" in cut and cut["TURNED_OFF"] == 0.0, cut
    assert r2["r2_ltc4412_adi_Bsup_L500"]["TURNED_OFF"] == 1.0
