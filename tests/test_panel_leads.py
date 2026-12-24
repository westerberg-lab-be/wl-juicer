"""PRIME, PURGE and power on the panel (Task 12 fix round 1; owner's decision, 2026-12-12).

The three panel switches hang off the board on two keyed headers, J13 and J14. A lead can be
cut, shorted to its neighbour, or shorted to the panel. This file reads the circuit off the
committed sheets and works out, for every such single fault, what the three switch nodes do: the
table in the design spec, Sec.7.3. Nothing here is typed from the generator.

The DC solver is deliberately small: resistors and ideal switches, the rails as sources, every
logic input and FET gate open. That is all these nodes have.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_netlist import SHEETS, _symbol_blocks, build_graph  # noqa: E402

VCELL, V5 = 8.45, 5.0
HCT14_VT_NEG_MIN, HCT14_VT_POS_MAX = 0.5, 2.1   # TI SCLS225, 4.5 to 5.5 V
HC74_VIL, HC74_VIH = 1.35, 3.5                   # TI SCLS094, 4.5 V and 5 V (0.7 VCC)
Q1_VGS_OFF = -1.0                                # SiRA01DP VGS(th): -1.0 V min magnitude
J13_NETS = {"1": "PRIME_PNL", "2": "GND", "3": "PURGE_PNL", "4": "GND"}
J14_NETS = {"1": "GND", "2": "PWR_SW", "3": "VCELL_SW"}


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def props():
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            p = dict(re.findall(r'\(property "([^"]+)" "([^"]*)"', block))
            p["on_board"] = "(on_board yes)" in block
            out[p["Reference"]] = p
    return out


def _nets(graph, ref):
    return {p: graph.pin_net[(ref, p)] for p in graph.comp_pins[ref] if (ref, p) in graph.pin_net}


def _si(v):
    m = re.match(r"([\d.]+)\s*([kMR]?)", v)
    return float(m[1]) * {"": 1, "R": 1, "k": 1e3, "M": 1e6}[m[2]]


def _parts(graph, net):
    return {r for r, _p in graph.net_pins[net]}


# ------------------------------------------------------------------------- topology
def test_the_headers_carry_the_leads(graph, props):
    assert _nets(graph, "J13") == J13_NETS
    assert _nets(graph, "J14") == J14_NETS
    # Different shells, and neither is any other connector's: no plug fits the wrong header.
    lands = {r: p["Footprint"] for r, p in props.items() if re.fullmatch(r"J\d+", r)}
    for j in ("J13", "J14"):
        assert lands[j].startswith("Connector_Molex:Molex_Micro-Fit_3.0_"), lands[j]
        assert [r for r, f in lands.items() if f == lands[j]] == [j]


def test_the_panel_buttons_parallel_the_bench_buttons(graph, props):
    """SW8 || SW4 and SW9 || SW5, each through 470R, with the sequencer's own pull-up and Schmitt
    input still on the node."""
    for name, bench, panel in (("PRIME", "SW4", "SW8"), ("PURGE", "SW5", "SW9")):
        raw, pnl = f"{name}_RAW", f"{name}_PNL"
        assert set(_nets(graph, bench).values()) == {raw, "GND"}
        assert set(_nets(graph, panel).values()) == {pnl, "GND"}
        assert props[bench]["on_board"] and not props[panel]["on_board"]
        r = [x for x in _parts(graph, pnl) if x.startswith("R")]
        assert len(r) == 1 and set(_nets(graph, r[0]).values()) == {raw, pnl}
        assert props[r[0]]["Value"] == "470"
        pull = [x for x in _parts(graph, raw) if x.startswith("R") and "+5V" in _nets(graph, x).values()]
        assert len(pull) == 1 and props[pull[0]]["Value"] == "10k"
        cap = [x for x in _parts(graph, raw) if x.startswith("C")]
        assert len(cap) == 1 and props[cap[0]]["Value"] == "1nF"
        assert any(graph.lib_id[x].endswith("74HC14") or "HCT14" in props[x]["Value"]
                   for x in _parts(graph, raw)), _parts(graph, raw)
        clamp = [x for x in _parts(graph, pnl) if x.startswith("D")]
        assert len(clamp) == 1 and props[clamp[0]]["Value"] == "TPD2E1B06DRLR"


def test_the_stay_in_purge_button_is_across_sw9_and_touches_nothing_else(graph, props):
    """Step 9v (the owner, 2026-12-24): SW10 parallels SW9 at the switch, off the board. It is on
    PURGE only: on PRIME, a press left alone could pump the limit's 20 mL out of the spout."""
    assert set(_nets(graph, "SW10").values()) == {"PURGE_PNL", "GND"} == set(_nets(graph, "SW9").values())
    assert not props["SW10"]["on_board"] and "stays in" in props["SW10"]["Value"]
    assert {x for x in _parts(graph, "PRIME_PNL") if x.startswith("SW")} == {"SW8"}
    assert {x for x in _parts(graph, "PURGE_PNL") if x.startswith("SW")} == {"SW9", "SW10"}


def test_sw1_is_the_panel_toggle_on_j14(graph, props):
    """Terminal 2 is the common on the 100SP1 (its closure table) and on Switch:SW_SPDT."""
    assert graph.lib_id["SW1"] == "Switch:SW_SPDT" and not props["SW1"]["on_board"]
    assert _nets(graph, "SW1") == {"1": "GND", "2": "PWR_SW", "3": "VCELL_SW"}
    for a, b, want in (("VCELL", "VCELL_SW", "10k"), ("VCELL", "PWR_SW", "100k")):
        r = [x for x in _parts(graph, a) & _parts(graph, b) if x.startswith("R")]
        assert len(r) == 1 and props[r[0]]["Value"] == want, (a, b, r)


# --------------------------------------------------------------- single-fault analysis
def solve(graph, props, *, held=(), power="OFF", cut=(), short=(), v5=V5):
    """DC node voltages. `held`: panel buttons pressed. `power`: ON, OFF or OPEN (travelling).
    `cut`: (header, pin) leads open. `short`: pairs of lead nets joined at the harness.
    Lead-side nodes are named <net>@p, so a cut lead separates the two sides."""
    res = []
    for ref, p in props.items():
        if re.fullmatch(r"R\d+", ref):
            n = list(_nets(graph, ref).values())
            if len(n) == 2 and ({"PRIME_RAW", "PURGE_RAW", "PWR_SW", "VCELL_SW"} & set(n)):
                if "PWR_GATE" in n:
                    continue                     # Q1's gate takes no DC
                res.append((n[0], n[1], _si(p["Value"])))
    lead = lambda header, pin: f"{header}.{pin}@p"
    for header, nets in (("J13", J13_NETS), ("J14", J14_NETS)):
        for pin, net in nets.items():
            res.append((net, lead(header, pin), 1e12 if (header, pin) in cut else 0.05))
    res.append((lead("J13", "1"), lead("J13", "2"), 0.1 if "PRIME" in held else 1e12))
    res.append((lead("J13", "3"), lead("J13", "4"), 0.1 if "PURGE" in held else 1e12))
    res.append((lead("J14", "2"), lead("J14", "1"), 0.1 if power == "ON" else 1e12))
    res.append((lead("J14", "2"), lead("J14", "3"), 0.1 if power == "OFF" else 1e12))
    for a, b in short:
        res.append((lead(*a), b if isinstance(b, str) else lead(*b), 0.05))
    fixed = {"GND": 0.0, "VCELL": VCELL, "+5V": v5}
    nodes = sorted({n for a, b, _ in res for n in (a, b)} - set(fixed))
    v = dict(fixed, **{n: 1.0 for n in nodes})
    idx = {n: i for i, n in enumerate(nodes)}
    m = [[0.0] * (len(nodes) + 1) for _ in nodes]
    for a, b, r in res:
        for x, y in ((a, b), (b, a)):
            if x in idx:
                m[idx[x]][idx[x]] += 1 / r
                if y in idx:
                    m[idx[x]][idx[y]] -= 1 / r
                else:
                    m[idx[x]][-1] += fixed[y] / r
    for i in range(len(m)):
        m[i][i] += 1e-15
        piv = max(range(i, len(m)), key=lambda k: abs(m[k][i]))
        m[i], m[piv] = m[piv], m[i]
        for k in range(len(m)):
            if k != i and m[k][i]:
                f = m[k][i] / m[i][i]
                m[k] = [p - f * q for p, q in zip(m[k], m[i])]
    for n, i in idx.items():
        v[n] = m[i][-1] / m[i][i]
    v["I_VCELL"] = sum((VCELL - v[b if a == "VCELL" else a]) / r for a, b, r in res
                       if "VCELL" in (a, b))
    return v


def state(v):
    def button(net):
        if v[net] < min(HCT14_VT_NEG_MIN, HC74_VIL):
            return "pressed"
        assert v[net] > max(HCT14_VT_POS_MAX, HC74_VIH), (net, v[net])
        return "idle"
    vgs = v["PWR_SW"] - VCELL
    box = "OFF" if vgs > Q1_VGS_OFF else "ON"
    if box == "ON":
        assert vgs < -4.5, vgs                   # enhanced at its RDS(on) test point
    return button("PRIME_RAW"), button("PURGE_RAW"), box


def test_no_fault_behaves(graph, props):
    for power in ("ON", "OFF"):
        assert state(solve(graph, props, power=power)) == ("idle", "idle", power)
        assert state(solve(graph, props, power=power, held=("PRIME",))) == ("pressed", "idle", power)
        assert state(solve(graph, props, power=power, held=("PURGE",))) == ("idle", "pressed", power)
    assert state(solve(graph, props, power="OPEN"))[2] == "OFF"   # between the throws


@pytest.mark.parametrize("pin", ["1", "2", "3", "4"])
def test_a_cut_button_lead_never_starts_the_pump(graph, props, pin):
    v = solve(graph, props, power="ON", cut=[("J13", pin)])
    assert state(v) == ("idle", "idle", "ON")
    # and the button on the cut lead does nothing
    dead = "PRIME" if pin in "12" else "PURGE"
    assert state(solve(graph, props, power="ON", cut=[("J13", pin)], held=(dead,)))[:2] == ("idle", "idle")


@pytest.mark.parametrize("power", ["ON", "OFF"])
@pytest.mark.parametrize("pin", ["1", "2", "3"])
def test_any_cut_power_lead_turns_the_box_off_or_leaves_it_off(graph, props, pin, power):
    got = state(solve(graph, props, power=power, cut=[("J14", pin)]))[2]
    assert got == ("ON" if (power, pin) == ("ON", "3") else "OFF")   # the OFF throw is idle when ON


SHORTS = {
    # (a, b): (state with the box switched ON, state switched OFF)
    "PRIME-GND": ((("J13", "1"), "GND"), ("pressed", "idle", "ON"), ("pressed", "idle", "OFF")),
    "PURGE-GND": ((("J13", "3"), "GND"), ("idle", "pressed", "ON"), ("idle", "pressed", "OFF")),
    "PRIME-PURGE": ((("J13", "1"), ("J13", "3")), ("idle", "idle", "ON"), ("idle", "idle", "OFF")),
    "PWR_SW-GND": ((("J14", "2"), "GND"), ("idle", "idle", "ON"), ("idle", "idle", "ON")),
    "PWR_SW-VCELL_SW": ((("J14", "2"), ("J14", "3")), ("idle", "idle", "ON"), ("idle", "idle", "OFF")),
    "VCELL_SW-GND": ((("J14", "3"), "GND"), ("idle", "idle", "ON"), ("idle", "idle", "ON")),
}


@pytest.mark.parametrize("name", SHORTS)
def test_each_shorted_pair(graph, props, name):
    """The table in spec Sec.7.3. A shorted power lead never passes more than 1 mA from the packs."""
    pair, on, off = SHORTS[name]
    for power, want in (("ON", on), ("OFF", off)):
        v = solve(graph, props, power=power, short=[pair])
        assert state(v) == want, (power, v)
        assert v["I_VCELL"] < 1e-3, v["I_VCELL"]


# ------------------------------------------------ shorts between the two panel harnesses
@pytest.mark.parametrize("name,pin", [("PRIME", "1"), ("PURGE", "3")])
def test_a_power_lead_on_a_button_lead(graph, props, name, pin):
    """Re-review 1, N-5; the last rows of spec Sec.7.3's table. PWR_SW on a button lead: with SW1 ON the
    lead is at GND, so the pump runs; pressing that button with SW1 OFF switches the box on. With
    SW1 OFF and nothing pressed Q1 is PARTLY on. VCELL_SW on a button lead is the same with SW1 OFF
    (the switch joins the two) and does nothing with it ON."""
    held = ("pressed", "idle") if name == "PRIME" else ("idle", "pressed")
    button = ("J13", pin)
    for lead in ("2", "3"):                                     # PWR_SW, VCELL_SW
        short = [(("J14", lead), button)]
        on = solve(graph, props, power="ON", short=short)
        assert state(on) == ((*held, "ON") if lead == "2" else ("idle", "idle", "ON"))
        assert state(solve(graph, props, power="OFF", short=short, held=(name,))) == (*held, "ON")
        # Q1 is past its minimum threshold whatever +5V is doing, and not at its -4.5 V test point.
        for v5, vgs in ((0.0, -3.9), (5.0, -1.6)):
            v = solve(graph, props, power="OFF", short=short, v5=v5)
            assert v["PWR_SW"] - VCELL == pytest.approx(vgs, abs=0.05)
            assert -4.5 < v["PWR_SW"] - VCELL < Q1_VGS_OFF
        assert all(solve(graph, props, power=p, short=short)["I_VCELL"] < 1e-3 for p in ("ON", "OFF"))


def q1_partly_on(vcell, vth, load, clamped):
    """(VBAT, watts in Q1) for PWR_SW on an idle button lead with SW1 OFF. Q1 is a square-law P-FET
    of threshold `vth`, scaled to 8.2 mohm at -4.5 V (Vishay 75510); +5V follows VBAT down, 0.35 V
    below it; `clamped` lets the button's logic input conduct into +5V above +5V + 0.6 V."""
    r_top = 1 / (1 / 10e3 + 1 / 100e3)
    k = 1 / (8.2e-3 * (4.5 - vth))

    def drive(vbat):
        v5 = max(0.0, min(5.0, vbat - 0.35))
        i = (vcell - v5) / (r_top + 470 + 10e3)
        if clamped and i * 10e3 > 0.6:
            i = (vcell - v5 - 0.6) / (r_top + 470)
        return i * r_top                                        # |VGS|
    for mv in range(int(vcell * 1000), -1, -1):
        vbat = mv / 1000
        over, vds = drive(vbat) - vth, vcell - vbat
        if over > 0 and k * (over * min(vds, over) - min(vds, over) ** 2 / 2) >= load:
            return vbat, load * vds
    raise AssertionError("no operating point")


def test_q1_can_overheat_partly_on():
    """Why the harnesses are kept apart: at the box's 0.88 A average, a Q1 at the top of its -1.0 to
    -2.2 V threshold range drops several volts. It is not harmless, so the table does not say so."""
    watts = {(vc, vth, c): q1_partly_on(vc, vth, 0.88, c)[1]
             for vc in (6.4, 7.4, 8.45) for vth in (1.0, 2.2) for c in (False, True)}
    assert 3.5 < max(watts.values()) < 4.5, watts
    assert min(watts.values()) < 0.1                            # or the box simply stays on


def test_negative_control_without_the_pull_up_a_cut_lead_floats(graph, props):
    """The 100k is what makes a cut lead read OFF: without it PWR_SW has no DC path at all."""
    r = next(x for x in _parts(graph, "VCELL") & _parts(graph, "PWR_SW") if x.startswith("R"))
    bare = {k: v for k, v in props.items() if k != r}
    v = solve(graph, bare, power="ON", cut=[("J14", "2")])
    assert abs(v["PWR_SW"] - VCELL) > 1.0, v["PWR_SW"]


def test_negative_control_without_the_10k_a_shorted_lead_is_a_pack_short(graph, props):
    r = next(x for x in _parts(graph, "VCELL") & _parts(graph, "VCELL_SW") if x.startswith("R"))
    bare = {k: dict(v, Value="0.01") if k == r else v for k, v in props.items()}
    assert solve(graph, bare, power="ON", short=[(("J14", "3"), "GND")])["I_VCELL"] > 10


# ------------------------------------------------------ a shorted button lead is announced
@pytest.mark.parametrize("node", ["prime_raw", "purge_raw"])
def test_a_button_lead_shorted_from_power_up_runs_disarmed_and_never_counts_a_dose(node):
    """A lead shorted to its GND before the box is switched on. The pump runs, as it does for a
    held button, and the board says so: ARM's RUN_PERMIT stays LOW for as long as the short
    lasts, so WITNESS_OUT shows FAULT (Sec.2.2), and DOSE_PULSE never rises."""
    from test_witness_logic import Bench, build_graph as linked_graph
    b = Bench(linked_graph(), idx_start=0, park=False)
    setattr(b, node, False)
    for _ in range(450):                          # more than two revolutions
        b._one_step()
        assert b.sim.net["RUN_PERMIT"] is False
        assert b.sim.net["DOSE_PULSE"] is False
    assert b.direction == (-1.0 if node == "purge_raw" else 1.0)
