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
LTC4412HV GATE to its FET's gate. These checks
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
def test_each_ltc4412_gate_reaches_its_fet_through_1k_and_nothing_else(graph, props, pack):
    """Fix round 1 (ruling R-L67, review I-5): PACK_x_GATE is the controller's GATE pin and
    one 1k, nothing else; PACK_x_FET_G is that 1k and the FET's gate, nothing else. The 1k
    limits the current a collapsing rail pulls out of the pin below GND; it adds no leakage
    to GND, and the data sheet's guarantees (VG(OFF) at -5 uA, IG(SRC) of 1 uA minimum)
    assume none, which is why there is still no clamp (power_path.py)."""
    on_pin = _parts_on(graph, f"{pack}_GATE")
    on_fet = _parts_on(graph, f"{pack}_FET_G")
    (r,) = _two_pin_between(graph, f"{pack}_GATE", f"{pack}_FET_G", "Device:R")
    assert props[r]["Value"] == "1k", props[r]["Value"]
    assert sorted(graph.lib_id[x] for x in on_pin) == ["Device:R", "Power_Management:LTC4412xS6"], on_pin
    assert sorted(graph.lib_id[x] for x in on_fet) == ["Device:R", FET_LIB], on_fet
    (u,) = [x for x in on_pin if x != r]
    assert graph.pin_net[(u, "5")] == f"{pack}_GATE", "the controller's GATE is pin 5"
    (q,) = [x for x in on_fet if x != r]
    assert graph.pin_net[(q, "4")] == f"{pack}_FET_G", "the FET's gate is pin 4"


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
