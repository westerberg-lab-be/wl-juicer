# tests/test_encoder_inputs.py
"""The encoder's three channels between J6 and the logic (Step 9n fix round 1, review I-2, ruling
R-L85).

Boxer's 300 mm encoder leads run beside the motor's inside the box. Each channel now reaches the
logic as

    J6 -> *_IN (100k to GND, TPD2E1B06 line) -> 1k -> *_RC (27 pF to GND) -> Schmitt -> Schmitt
       -> ENCODER_A / ENCODER_B / ENCODER_Z_RAW

and this file reads that chain off the netlist, so a channel that loses a part, gains a reader on
an unfiltered node, or differs from the other two in R or C fails here. The timing it adds is
tests/timedsim.py's (ENC_RC, "74LS14"); the clamp's distance from J6 is tests/test_placement.py's.
"""
import copy

import pytest

from tests.test_placement import NETLIST, kid, kids, sexpr

CHANNELS = {"A": ("3", "ENCODER_A"), "B": ("4", "ENCODER_B"), "Z": ("5", "ENCODER_Z_RAW")}
SERIES_R, FILTER_C = "1k", "27pF"
SCHMITT = "74HC14"          # the "74LS14" symbol, CD74HC14M96 on the BOM


def _atom(node, tag):
    k = kid(node, tag)
    return k[1].strip('"') if k and len(k) > 1 else ""


def read_netlist():
    """({ref: (value, part)}, {net: [(ref, pin)]}) from the exported netlist."""
    root = sexpr(NETLIST.read_text())
    comps = {}
    for c in kids(kid(root, "components"), "comp"):
        comps[_atom(c, "ref")] = (_atom(c, "value"), _atom(kid(c, "libsource"), "part"))
    nets = {}
    for n in kids(kid(root, "nets"), "net"):
        nets[_atom(n, "name").lstrip("/")] = [(_atom(m, "ref"), _atom(m, "pin"))
                                             for m in kids(n, "node")]
    return comps, nets


@pytest.fixture(scope="module")
def netlist():
    return read_netlist()


def chain_faults(comps, nets):
    """Everything wrong with the three channels' chains, as text; [] when each is built as the
    module docstring draws it and the three are alike."""
    out, rc_values = [], {}
    pin_net = {m: n for n, ms in nets.items() for m in ms}
    for ch, (pin, logic) in CHANNELS.items():
        lead, node = f"ENCODER_{ch}_IN", f"ENCODER_{ch}_RC"
        if pin_net.get(("J6", pin)) != lead:
            out.append(f"J6.{pin} is on {pin_net.get(('J6', pin))}, not {lead}")
            continue
        on_lead = {r for r, _ in nets.get(lead, [])} - {"J6"}
        esd = [r for r in on_lead if comps[r][0] == "TPD2E1B06DRLR"]
        pulls = [r for r in on_lead if comps[r][0] == "100k"
                 and ("GND" in {pin_net.get((r, "1")), pin_net.get((r, "2"))})]
        series = [r for r in on_lead if comps[r][1] == "R" and comps[r][0] == SERIES_R
                  and node in {pin_net.get((r, "1")), pin_net.get((r, "2"))}]
        if len(esd) != 1 or len(pulls) != 1 or len(series) != 1 or len(on_lead) != 3:
            out.append(f"{lead}: ESD {esd}, pull-down {pulls}, series 1k {series}; all {sorted(on_lead)}")
            continue
        on_node = {r for r, _ in nets.get(node, [])} - set(series)
        caps = [r for r in on_node if comps[r][1] == "C"
                and "GND" in {pin_net.get((r, "1")), pin_net.get((r, "2"))}]
        gates = [(r, p) for r, p in nets.get(node, []) if comps[r][0] == SCHMITT]
        if len(caps) != 1 or len(gates) != 1 or len(on_node) != 2:
            out.append(f"{node}: capacitor {caps}, Schmitt inputs {gates}; all {sorted(on_node)}")
            continue
        rc_values[ch] = (comps[series[0]][0], comps[caps[0]][0])
        inv = f"ENCODER_{ch}_INV"
        readers = [(r, p) for r, p in nets.get(inv, [])]
        if len(readers) != 2 or any(comps[r][0] != SCHMITT for r, _ in readers):
            out.append(f"{inv} is {readers}, not one Schmitt output into another's input")
        drivers = [(r, p) for r, p in nets.get(logic, []) if comps[r][0] == SCHMITT]
        if len(drivers) != 1:
            out.append(f"{logic} is driven by {drivers}, not one Schmitt output")
    if len(set(rc_values.values())) > 1:
        out.append(f"the channels' filters differ: {rc_values}")
    if any(v != (SERIES_R, FILTER_C) for v in rc_values.values()):
        out.append(f"the filters are {rc_values}, not {SERIES_R} and {FILTER_C}")
    return out


def test_each_channel_reaches_the_logic_through_esd_rc_and_two_schmitts(netlist):
    assert chain_faults(*netlist) == []


def _moved(netlist, ref, pin, to):
    comps, nets = copy.deepcopy(netlist)
    for n, ms in nets.items():
        if (ref, pin) in ms:
            ms.remove((ref, pin))
    nets.setdefault(to, []).append((ref, pin))
    return comps, nets


def _series_on(netlist, lead):
    comps, nets = netlist
    return next(r for r, _ in nets[lead] if comps[r][0] == SERIES_R)


@pytest.mark.parametrize("breaker", [
    pytest.param(lambda nl: _moved(nl, "J6", "3", "ENCODER_A"), id="lead-straight-to-logic"),
    pytest.param(lambda nl: _moved(nl, next(r for r, _ in nl[1]["ENCODER_B_IN"]
                                            if nl[0][r][0] == "TPD2E1B06DRLR"), "5", "GND"),
                 id="no-esd-on-B"),
    pytest.param(lambda nl: (dict(nl[0], **{next(r for r, _ in nl[1]["ENCODER_Z_RC"]
                                                  if nl[0][r][1] == "C"): ("100pF", "C")}), nl[1]),
                 id="Z-filter-differs"),
    pytest.param(lambda nl: _moved(nl, _series_on(nl, "ENCODER_A_IN"), "1", "ENCODER_A_INV"),
                 id="series-r-bypassed"),
])
def test_negative_control_a_broken_chain_is_caught(netlist, breaker):
    assert chain_faults(*breaker(netlist)), "the broken chain passed"
