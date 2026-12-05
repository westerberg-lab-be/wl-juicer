"""U3 (+5V_ABD) with its divider sensing after the polyfuse -- Task 5c, Option A -- simulated.

Runs hardware/spice/tps7a4501_fig34.cir, abd_rail_loop.cir and abd_rail_startup.cir with
ngspice in a temporary copy of hardware/spice (so no output lands in the repo), then judges
them with hardware/spice/abd_rail_check.py, the same gate `python3 abd_rail_check.py` applies
by hand. The two simulation tests skip when ngspice is not installed; the bench-versus-sheet
value check never needs ngspice and always runs (fix round 1, review M3).

What it checks (abd_rail_check.py has the thresholds):
  - the GENERIC LDO model still reproduces TI SLVS720F Figure 34 -- measured at fix round 1 as
    a 43.3-46.4 mV dip on a 10.6 us edge; the model gives 44.6 mV -- and is not TI's model
    (TI's PSpice model is encrypted, its TINA model has no loop);
  - Option A's SIGNED phase margin >= 45 deg for R_F1 0.6-8.5 ohm, C19 4.7-22 uF, crossover
    x0.5/x1/x2 about the calibrated point, sensor present and absent, with the signed phase
    never below 3 deg while |T| > 1;
  - no start-up or per-dose-restart overshoot on +5V_ABD, settling inside 40 ms, ADJ inside
    TI's -7 V, and the tripped-polyfuse ADJ excursion inside -7 V too;
  - BOTH negative controls fail as they should: the divider and a 10 nF cap both after F1
    (option 3 as worded) sitting >= 30 deg below Option A everywhere, failing 45 deg at the
    calibrated point, and reading NEGATIVE somewhere; and Option A with C14 back at 10 nF
    overshooting.
And that the benches' component values are the committed power sheet's, so the simulation
cannot drift from the design it claims to be about.

TASK 5d: the start-up bench no longer switches Q3 as an ideal 85 mOhm switch. It drives Q3 through
the gate network the sheets draw (QUIET -> 74HCT04 -> 47k -> 2N3904 -> R8/R7 -> AO3401A), with a
VBAT source that is not stiff, and its GATE block gates Q3's Vgs off (within +/-0.2 V of 0) and on
(<= -4.5 V), its turn-off (<= 5 ms) and turn-on (<= 1 ms) against QUIET's ~50 ms guard, and the
restart inrush (<= 13.5 A, half of AOS's 27 A IDM) at VBAT 6.0/8.4 V and VGS(th) -0.5/-1.3 V. Its
GATENEG controls must fail those gates: Task 5c's own drive (QUIET -> 1k -> gate) reads Vgs -3.35 V
with QUIET high, and R7 at 1k peaks at ~54 A. The per-dose overshoot and settling checks above now
run on that drive. The gate network's R7, R8 and
base resistor, and C15/C16, are checked against the sheets too.

The SPICE skill this project uses (kicad-happy:spice) states that it does not simulate
regulator control-loop stability; these benches are hand-written for exactly that reason.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
SPICE = REPO_ROOT / "hardware" / "spice"
if str(SPICE) not in sys.path:
    sys.path.insert(0, str(SPICE))
sys.path.insert(0, str(Path(__file__).parent))

import test_ldo_feedback as tlf  # noqa: E402

NGSPICE = shutil.which("ngspice")
BENCHES = ("tps7a4501_fig34.cir", "abd_rail_loop.cir", "abd_rail_startup.cir")
needs_ngspice = pytest.mark.skipif(NGSPICE is None, reason="ngspice not installed")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    work = tmp_path_factory.mktemp("abd_rail")
    for f in ("tps7a4501_generic.lib",) + BENCHES:
        shutil.copy(SPICE / f, work / f)
    for bench in BENCHES:
        r = subprocess.run([NGSPICE, "-b", bench], cwd=work, capture_output=True, text=True,
                           timeout=600)
        assert r.returncode == 0, f"{bench}: ngspice exit {r.returncode}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
        assert "singular matrix" not in r.stdout + r.stderr, f"{bench}: singular matrix"
    import abd_rail_check
    fails, lines = abd_rail_check.check(str(work))
    return fails, lines


@needs_ngspice
def test_every_abd_rail_check_passes(results):
    fails, lines = results
    assert not fails, "\n".join(lines)


@needs_ngspice
def test_the_negative_controls_were_actually_run(results):
    """A gate whose controls silently produced no output would pass for the wrong reason."""
    _, lines = results
    assert sum(l.startswith("ok    NEG ctl LIT ") for l in lines) == 12, lines
    assert sum(l.startswith("ok    NEG ctl LIT: at least one") for l in lines) == 1, lines
    assert sum(l.startswith("ok    NEG ctl 10nF") for l in lines) == 2, lines
    assert sum(l.startswith("ok    loop A") for l in lines) == 126, lines
    assert sum(l.startswith("ok    start A") for l in lines) == 24, lines
    assert sum(l.startswith("ok    F1 tripped") for l in lines) == 1, lines
    assert sum(l.startswith("ok    gate ") for l in lines) == 4, lines
    assert sum(l.startswith("ok    NEG ctl gate ") for l in lines) == 2, lines


def _bench_params(name):
    text = (SPICE / name).read_text()
    params = {}
    for line in text.splitlines():
        if line.lower().startswith(".param"):
            for k, v in re.findall(r"(\w+)=([^\s]+)", line):
                params[k] = v
    return params


def _num(v):
    m = re.fullmatch(r"([\d.]+)([pnumkKM]?)", v)
    return float(m.group(1)) * {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3,
                                 "K": 1e3, "M": 1e6}[m.group(2)]


@pytest.mark.parametrize("bench", ["abd_rail_loop.cir", "abd_rail_startup.cir"])
def test_bench_values_are_the_committed_sheets(bench):
    """R9/R10 and the caps around U3, found on the sheet by topology, not by refdes."""
    p = _bench_params(bench)
    d = tlf._u3()
    parts = d["parts"]

    def caps_between(a, b):
        return sorted(tlf._farads(v) for ref, (lib, v, nets) in parts.items()
                      if lib == "Device:C" and set(nets.values()) == {a, b})

    assert _num(p["R9"]) == pytest.approx(d["top"]), (p["R9"], d["top_value"])
    assert _num(p["R10"]) == pytest.approx(d["bottom"]), (p["R10"], d["bottom_value"])
    assert _num(p["C14"]) == pytest.approx(tlf._farads(d["cff"][1])), (p["C14"], d["cff"])
    assert caps_between("+5V_ABD_PRE", "GND") == pytest.approx(sorted([_num(p["C18"]), _num(p["C17"])]))
    assert caps_between("+5V_ABD", "GND") == pytest.approx(sorted([_num(p["C20"]), _num(p["C19"])]))


def test_startup_bench_gate_drive_is_the_committed_sheets():
    """Task 5d: the start-up bench drives Q3 through R7/R8 and the shifter's base resistor, and
    charges C15/C16 at every restart. Found on the sheets by topology (Q3's gate network, as
    tests/test_q3_gate_drive.py walks it), not by reference designator."""
    import test_q3_gate_drive as tq
    p = _bench_params("abd_rail_startup.cir")
    gate, resistors, npns, _ = tq.gate_network(tq.BOARD, tq.Q3)
    q = next(iter(npns.values()))
    coll, base = q.pins["3"][3], q.pins["2"][3]

    def r_between(a, b):
        found = [r for r in resistors.values() if {n for (_, _, _, n) in r.pins.values()} == {a, b}]
        assert len(found) == 1, (a, b, [r.ref for r in found])
        return _num(found[0].value)

    base_r = [r for r in resistors.values() if base in {n for (_, _, _, n) in r.pins.values()}]
    assert len(base_r) == 1, [r.ref for r in base_r]
    assert _num(p["R7"]) == pytest.approx(r_between(coll, gate))
    assert _num(p["R8"]) == pytest.approx(r_between(coll, "VBAT"))
    assert _num(p["R11"]) == pytest.approx(_num(base_r[0].value))
    ldo3_in = next(n for (nm, _, _, n) in tq.Q3.pins.values() if nm == "D")
    caps = sorted(tlf._farads(v) for ref, (lib, v, nets) in tlf._u3()["parts"].items()
                  if lib == "Device:C" and set(nets.values()) == {ldo3_in, "GND"})
    assert caps == pytest.approx(sorted([_num(p["C15"]), _num(p["C16"])]))
