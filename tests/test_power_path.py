"""The battery power path after Step 9g (ruling R-L63), checked as topology.

WHY THIS FILE EXISTS. The power-path verification of 2026-12-06 (ngspice, Vishay's own
SI4435DDY model, a behavioural LTC4412HV) found three things the sheet could not show:

  * SW1 hard-switched Q1's gate, so every switch-on charged VBAT's bulk through Q1 at
    63-85 A, at or past the SI4435DDY's pulsed rating (IMPORTANT-2; ~118 A estimated for a
    hard-switched SiR167DP);
  * a short across the supplying pack's plate fed 55-78 A backwards through its ideal-diode
    FET and Q1 for 10-120 us, past the SI4435DDY's IDM of 50 A (IMPORTANT-1);
  * at 2 uH of pack lead the same event rang PACK_x to -14.6 V, past the LTC4412HV's -14 V
    VIN limit (Minor-3).

Step 9g answers them with (a) an RC soft-start on Q1's gate (series R from SW1, C to the
source, C to the drain), (b) the three P-FETs changed to the Vishay SiRA01DP (IDM -150 A at
100 us, PowerPAK SO-8; fix round 1, ruling R-L67, replaced round 0's SiR167DP) and (c) a
Schottky from GND to each fused pack node; fix round 1 added (d) 1k in series from each
LTC4412HV GATE to its FET's gate. Step 9m (ruling R-L75) replaced both LTC4412HVs with ADI's
LTC4414 (U4, U5; MS8), wired as 4414fc's Figure 5, and kept (d). These checks
read connectivity with test_netlist.build_graph() (the house idiom: a net is every pin
carrying the same global label) and find every part by its role, not its reference, so a
renumbering cannot make them check the wrong part. The waveforms are
hardware/spice/power_path.py's (tests/test_spice_power_path.py runs it).
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import SHEETS, _symbol_blocks, build_graph  # noqa: E402

FET_LIB = "Transistor_FET:Si7141DP"      # stock P-channel PowerPAK SO-8: S 1-3, G 4, D 5
FET_VALUE = "SIRA01DP-T1-GE3"           # fix round 1 (ruling R-L67); was SIR167DP-T1-GE3
FET_FOOTPRINT = "Package_SO:PowerPAK_SO-8_Single"
SCHOTTKY_LIB = "Device:D_Schottky"       # 1 = K, 2 = A
SCHOTTKY_VALUE = "MBRS540T3G"
SCHOTTKY_FOOTPRINT = "Diode_SMD:D_SMC"
# Step 9m (ruling R-L75): the per-pack controller. Was Power_Management:LTC4412xS6,
# LTC4412HVIS6#TRMPBF, on Package_TO_SOT_SMD:TSOT-23-6 (GATE pin 5).
CTL_LIB = "wl-juicer:LTC4414"
CTL_RETIRED_LIB = "Power_Management:LTC4412xS6"
CTL_VALUE = "LTC4414IMS8#TRPBF"
CTL_FOOTPRINT = "wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8"
CTL_GATE_PIN = "8"


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def props():
    """ref -> {property: value}, read from the same sheets build_graph() reads."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            p = dict(re.findall(r'\(property "([^"]+)" "([^"]*)"', block))
            out[p["Reference"]] = p
    return out


def _parts_on(g, net):
    return sorted({ref for ref, _ in g.net_pins.get(net, ())})


def _two_pin_between(g, a, b, lib):
    """Every part of `lib` with one pin on `a` and the other on `b`."""
    out = []
    for ref, lid in g.lib_id.items():
        if lid != lib:
            continue
        nets = {g.pin_net[(ref, p)] for p in g.comp_pins[ref]}
        if nets == {a, b}:
            out.append(ref)
    return sorted(out)


def _fets(g):
    """The P-FETs on the power path: every FET with a pin on VCELL."""
    return sorted({ref for ref, _ in g.net_pins["VCELL"] if g.lib_id[ref].startswith("Transistor_FET:")})


def _fet_nets(g, ref):
    return {"S": g.pin_net[(ref, "1")], "G": g.pin_net[(ref, "4")], "D": g.pin_net[(ref, "5")]}


def test_the_three_power_path_fets_are_the_sira01dp(graph, props):
    fets = _fets(graph)
    assert len(fets) == 3, f"expected Q1 and two ideal-diode FETs on VCELL, found {fets}"
    for ref in fets:
        assert graph.lib_id[ref] == FET_LIB, (ref, graph.lib_id[ref])
        assert props[ref]["Value"] == FET_VALUE, (ref, props[ref]["Value"])
        assert props[ref]["Footprint"] == FET_FOOTPRINT, (ref, props[ref]["Footprint"])
        assert sorted(graph.comp_pins[ref]) == ["1", "2", "3", "4", "5"], ref


def test_each_fet_sits_the_right_way_round(graph):
    """Q1: S = VCELL, D = VBAT. Each ideal-diode FET: S = VCELL, D = its fused pack node,
    G = PACK_x_FET_G, its controller's GATE through the series 1k (fix round 1) -- the body
    diode conducts pack -> VCELL (Step 9e)."""
    roles = {}
    for ref in _fets(graph):
        n = _fet_nets(graph, ref)
        assert n["S"] == "VCELL", (ref, n)
        assert all(graph.pin_net[(ref, p)] == "VCELL" for p in ("1", "2", "3")), ref
        roles[n["D"]] = n["G"]
    assert roles == {"VBAT": "PWR_GATE", "PACK_A": "PACK_A_FET_G", "PACK_B": "PACK_B_FET_G"}, roles


def test_q1s_gate_is_soft_started_through_its_own_rc(graph, props):
    """(a): SW1 no longer drives Q1's gate directly. PWR_SW reaches PWR_GATE only through
    the 100k; PWR_GATE carries 100 nF to the source (VCELL) and 10 nF to the drain (VBAT)."""
    r = _two_pin_between(graph, "PWR_SW", "PWR_GATE", "Device:R")
    cgs = _two_pin_between(graph, "PWR_GATE", "VCELL", "Device:C")
    cgd = _two_pin_between(graph, "PWR_GATE", "VBAT", "Device:C")
    assert len(r) == 1 and props[r[0]]["Value"] == "100k", r
    assert len(cgs) == 1 and props[cgs[0]]["Value"].startswith("100nF"), cgs
    assert len(cgd) == 1 and props[cgd[0]]["Value"].startswith("10nF"), cgd
    on_sw = _parts_on(graph, "PWR_SW")
    sw = [ref for ref in on_sw if graph.lib_id[ref] == "Switch:SW_Slide_DPDT"]
    assert len(sw) == 1 and set(on_sw) == {sw[0], r[0]}, on_sw
    assert set(_parts_on(graph, "PWR_GATE")) == {r[0], cgs[0], cgd[0]} | {
        ref for ref in _fets(graph) if _fet_nets(graph, ref)["D"] == "VBAT"}


def test_the_soft_start_caps_are_rated_for_the_rail(props, graph):
    """Both caps see up to VCELL (8.45 V), and VGS(Q1) reaches -8.3 V (power_path.py, every
    case): rated 50 V, X7R, the house small-cap footprint."""
    for a, b in (("PWR_GATE", "VCELL"), ("PWR_GATE", "VBAT")):
        (ref,) = _two_pin_between(graph, a, b, "Device:C")
        assert "50V" in props[ref]["Value"], (ref, props[ref]["Value"])


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_pack_node_has_its_surge_schottky_to_gnd(graph, props, pack):
    """(c): anode on GND, cathode on the fused pack node, so the lead's current has a path
    when the ideal-diode FET turns off and PACK_x cannot ring below about -1 V (the
    LTC4412HV's VIN absolute minimum is -14 V)."""
    found = _two_pin_between(graph, pack, "GND", SCHOTTKY_LIB)
    assert len(found) == 1, (pack, found)
    (ref,) = found
    assert graph.pin_net[(ref, "1")] == pack and graph.pin_net[(ref, "2")] == "GND", ref
    assert props[ref]["Value"] == SCHOTTKY_VALUE, props[ref]["Value"]
    assert props[ref]["Footprint"] == SCHOTTKY_FOOTPRINT, props[ref]["Footprint"]


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_controller_gate_reaches_its_fet_through_1k_and_nothing_else(graph, props, pack):
    """Fix round 1 (ruling R-L67, review I-5), kept at Step 9m (ruling R-L75): PACK_x_GATE is
    the controller's GATE pin and one 1k, nothing else; PACK_x_FET_G is that 1k and the FET's
    gate, nothing else. Fitted for the LTC4412HV's pin below GND; with the LTC4414 it is kept
    on the evidence gen_juicer_power.py's (d) gives. It adds no leakage to GND, which is why
    there is still no clamp (power_path.py)."""
    on_pin = _parts_on(graph, f"{pack}_GATE")
    on_fet = _parts_on(graph, f"{pack}_FET_G")
    (r,) = _two_pin_between(graph, f"{pack}_GATE", f"{pack}_FET_G", "Device:R")
    assert props[r]["Value"] == "1k", props[r]["Value"]
    assert sorted(graph.lib_id[x] for x in on_pin) == ["Device:R", CTL_LIB], on_pin
    assert sorted(graph.lib_id[x] for x in on_fet) == ["Device:R", FET_LIB], on_fet
    (u,) = [x for x in on_pin if x != r]
    assert graph.pin_net[(u, CTL_GATE_PIN)] == f"{pack}_GATE", "the LTC4414's GATE is pin 8"
    (q,) = [x for x in on_fet if x != r]
    assert graph.pin_net[(q, "4")] == f"{pack}_FET_G", "the FET's gate is pin 4"


def _controllers(graph):
    return sorted({ref for (ref, _p) in graph.pin_net if graph.lib_id.get(ref) == CTL_LIB})


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_pack_has_one_ltc4414_wired_as_its_data_sheets_figure_5(graph, props, pack):
    """Step 9m (ruling R-L75). 4414fc p.2 (MS8: 1 STAT, 2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE,
    7 VIN, 8 GATE) and Figure 5, "Dual Battery Load Sharing" (p.11): VIN on the pack, SENSE on
    the load (VCELL), CTL and GND on GND. STAT is left open (open drain, p.5; nothing reads
    it) and pins 4/5 are NC: none of the three may land on a net."""
    mine = [u for u in _controllers(graph) if graph.pin_net.get((u, "7")) == pack]
    assert len(mine) == 1, (pack, mine)
    (u,) = mine
    want = {"2": "GND", "3": "GND", "6": "VCELL", "7": pack, "8": f"{pack}_GATE"}
    got = {p: graph.pin_net.get((u, p)) for p in ("1", "2", "3", "4", "5", "6", "7", "8")}
    assert got == dict(want, **{"1": None, "4": None, "5": None}), (u, got)
    assert props[u]["Value"] == CTL_VALUE, props[u]["Value"]
    assert props[u]["Footprint"] == CTL_FOOTPRINT, props[u]["Footprint"]


def test_there_are_exactly_two_controllers_and_no_ltc4412_is_left(graph, props):
    """The negative control for the two checks above: they find the controller by its pins,
    so a sheet that still carried an LTC4412xS6 (pin 1 VIN, pin 5 GATE) beside the LTC4414s
    would not trip them. Exactly two LTC4414s, and no LTC4412 symbol or value on any sheet."""
    assert _controllers(graph) == ["U4", "U5"], _controllers(graph)
    stale = sorted(ref for ref, p in props.items()
                   if "LTC4412" in p.get("Value", "") or ref in graph.lib_id
                   and graph.lib_id[ref] == CTL_RETIRED_LIB)
    assert not stale, stale
    assert not any(CTL_RETIRED_LIB in p.read_text() for p in SHEETS.glob("*.kicad_sch"))


def test_the_bench_runs_the_sheets_controller(graph):
    """power_path.CONTROLLER is the bench's controller of record and netlist()'s default:
    since Step 9m ADI's LTC4414 model, the part U4/U5 carry. The Step 9g bench (CASES,
    BEFORE_CASES, REJECTED_CASES, the r2_behavioural rows) keeps the behavioural LTC4412HV it
    ran, named explicitly, so its figures stay the ones the spec quotes; a case that lost its
    explicit controller would silently move to the LTC4414 and fail to run in ngspice."""
    spice = REPO_ROOT / "hardware" / "spice"
    if str(spice) not in sys.path:
        sys.path.insert(0, str(spice))
    import power_path

    assert power_path.CONTROLLER == "ltc4414_adi"
    assert graph.lib_id["U4"] == graph.lib_id["U5"] == f"wl-juicer:{power_path.SHEET_CONTROLLER_PART}"
    default = power_path.netlist("default", **power_path._plate_short("Bsup", 0.5e-6, "typ"))
    assert "LTC4414.sub" in default and " LTC4414\n" in default + "\n", "default is not the LTC4414"
    assert "ltc4412hv_behavioural" not in default and "LTC4412B" not in default
    step9g = [kw for _n, kw, _c in power_path.CASES + power_path.BEFORE_CASES
              + power_path.REJECTED_CASES]
    step9g += [kw for n, kw in power_path.ROUND2_CASES if n.startswith("r2_behavioural_")]
    assert step9g and all(kw.get("controller") == power_path.STEP9G_CONTROLLER for kw in step9g)


def test_the_spice_bench_takes_its_values_from_the_sheet(graph, props):
    """hardware/spice/power_path.py is a hand transcription; this ties it to the netlist, so
    the bench cannot drift from the schematic unnoticed (the bnc_loops.py idiom)."""
    spice = REPO_ROOT / "hardware" / "spice"
    if str(spice) not in sys.path:
        sys.path.insert(0, str(spice))
    import power_path

    bad = []
    for ref, (value, nets) in sorted(power_path.SHEET.items()):
        on = {graph.pin_net[(ref, p)] for p in graph.comp_pins.get(ref, ())}
        got = props.get(ref, {}).get("Value")
        if got != value or on != nets:
            bad.append(f"{ref}: sheet {got!r} on {sorted(on)}, bench {value!r} on {sorted(nets)}")
    assert not bad, "\n".join(bad)
