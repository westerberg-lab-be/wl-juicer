"""The isolation boundary at the two BNCs, checked as topology (Step 9f, ruling R-L60).

WHY THIS FILE EXISTS. Spec Sec.7.2 makes the internal circuitry float: internal 0 V
(`GND`) meets the enclosure (`CHASSIS`, every BNC shell, and through the braid wl-sync's
DGND) only through R13, 1 Mohm. Until Step 9f the interface sheet returned BOTH cable loops
through `GND`: the input optocoupler's LED cathode and the witness optocoupler's emitter
sat on `GND`, and both BAT54S clamps went to `+5V`/`GND`. In a floating, battery-only box
neither loop had a DC return except 1 Mohm, so the input LED got ~4 uA steady, the witness
LOW existed only through a clamp diode into the reward cable, and a reward command lifted
`GND` ~4.9 V and drove the witness HIGH for the command's length -- one forged dose per
manual press (ngspice, the independent check of 2026-12-06). On a bench, any earthed cable
(SWD, a scope probe) supplies the missing return and hides all of it, so commissioning
would have passed. ERC passed, the netlist exported, and every other test here passed.

These checks read connectivity with test_netlist.build_graph() (the house idiom: a net is
every pin carrying the same global label) and need no kicad-cli.

THE DC MODEL, stated because the result is only as honest as the model:

  * A capacitor (Device:C, Device:C_Feedthrough's case pin) and a crystal are open at DC.
    C_Feedthrough's two line pins (1, 3) are one conductor; its case (2) is the capacitor.
  * A connector is open between its pins (what lies beyond it is off the board) -- EXCEPT
    a coaxial connector. With its cable plugged in, which is how the box runs, the far
    end is wl-sync's driver or pull-up, referenced to the shell: a low-impedance DC path
    between centre and shield. That far-end path is exactly the return the old topology
    depended on without knowing it, so a model that left the coax open could not see the
    defect at all.
  * A TLP291 is two parts: LED (pins 1, 2) and phototransistor (pins 3, 4). Nothing
    conducts across the barrier between them; that is what the part is for.
  * Every other part (resistor, ferrite, diode, net tie, IC, switch, battery) joins all of
    its pins. That is conservative for an IC -- it makes the whole logic one DC domain --
    and it is the right direction for an isolation check: it can only find extra paths.
    It is blind to direction, so the clamps', TVSs' and optocouplers' orientation is
    checked pin by pin at the end of this file (fix round 1, review I-6).
"""
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import SHEETS, _symbol_blocks, build_graph  # noqa: E402

INTERNAL = frozenset({"GND", "+5V"})
CHASSIS = "CHASSIS"
OPTO_LIB = "Isolator:TLP291"
COAX_LIB = "Connector:Conn_Coaxial"
NET_TIE_LIB = "Device:NetTie_2"
OPTO_SIDES = (frozenset({"1", "2"}), frozenset({"3", "4"}))   # LED, phototransistor
OPEN_LIBS = frozenset({"Device:C", "Device:C_Polarized", "Device:Crystal"})
CLAMP_LIB = "Diode:BAT54W"      # BAT54,215: 1 = A, 2 = NC, 3 = K (Nexperia Table 2)
TVS_LIB = "Device:D_Zener"      # CDSOD323-T08L: 1 = K (the band), 2 = A (Bourns note 3)


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def values():
    """ref -> Value, read from the same sheets build_graph() reads."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            out[ref] = re.search(r'\(property "Value" "([^"]*)"', block).group(1)
    return out


def _dc_groups(g, ref):
    """The sets of this part's pins that are DC-joined to each other (the model above)."""
    lib = g.lib_id[ref]
    pins = set(g.comp_pins[ref])
    if lib in OPEN_LIBS:
        return []
    if lib == "Device:C_Feedthrough":
        return [pins & {"1", "3"}]
    if lib == OPTO_LIB:
        return [pins & side for side in OPTO_SIDES]
    if lib.startswith("Connector") and lib != COAX_LIB:
        return []
    return [pins]


def _dc_adjacency(g, skip=()):
    adj = defaultdict(set)
    for ref in g.comp_pins:
        if ref in skip:
            continue
        for group in _dc_groups(g, ref):
            nets = {g.pin_net[(ref, p)] for p in group}
            for a in nets:
                adj[a] |= nets - {a}
    return adj


def _component(adj, start):
    seen, queue = {start}, deque([start])
    while queue:
        for nxt in adj[queue.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def _refs_by_lib(g, lib):
    return sorted({r for r, l in g.lib_id.items() if l == lib})


def _cable_side(g, bnc):
    """Walk the BNC's signal loop outward from its centre pin: through every part on the
    board that touches it, crossing a TLP291 only within one side of its barrier, and
    stopping at CHASSIS (the loop's own return; past it is the enclosure). Returns
    (loop nets, the parts met, every internal-rail contact as (ref, pin, net))."""
    centre = g.pin_net[(bnc, "1")]
    nets, parts, contacts = {centre}, set(), []
    queue = deque([centre])
    while queue:
        net = queue.popleft()
        for ref, pin in g.net_pins[net]:
            if ref == bnc:
                continue
            if g.lib_id[ref] == OPTO_LIB:
                same_side = next(s for s in OPTO_SIDES if pin in s)
                others = [p for p in g.comp_pins[ref] if p in same_side]
            else:
                others = list(g.comp_pins[ref])
            parts.add(ref)
            for p in others:
                nxt = g.pin_net[(ref, p)]
                if nxt in INTERNAL:
                    contacts.append((ref, p, nxt))
                    continue
                if nxt == CHASSIS or nxt in nets:
                    nets.add(nxt)
                    continue
                nets.add(nxt)
                queue.append(nxt)
    return nets, parts, contacts


def test_the_board_has_the_two_bncs_and_two_optocouplers_this_file_is_about(graph):
    """Self-integrity: every check below is vacuous if these are not found."""
    assert len(_refs_by_lib(graph, COAX_LIB)) == 2, _refs_by_lib(graph, COAX_LIB)
    assert len(_refs_by_lib(graph, OPTO_LIB)) == 2, _refs_by_lib(graph, OPTO_LIB)
    for bnc in _refs_by_lib(graph, COAX_LIB):
        assert graph.pin_net[(bnc, "2")] == CHASSIS, f"{bnc}'s shell is not on CHASSIS"


@pytest.mark.parametrize("which", [0, 1], ids=["first BNC", "second BNC"])
def test_each_bnc_signal_loop_never_touches_the_internal_rails(graph, which):
    """No cable-side net may touch +5V or GND (ruling R-L60 (2)). The old clamps and the
    old LED/emitter returns all did."""
    bnc = _refs_by_lib(graph, COAX_LIB)[which]
    nets, parts, contacts = _cable_side(graph, bnc)
    assert len(nets) >= 3, f"self-integrity: {bnc}'s loop is only {sorted(nets)}"
    assert not contacts, (
        f"{bnc}'s signal loop ({sorted(nets)}) touches the internal rails through "
        f"{contacts} -- the cable side must be CHASSIS-referenced (spec Sec.7.2), or a "
        f"floating box has no return but R13's 1 Mohm"
    )
    assert CHASSIS in nets, f"{bnc}'s signal loop never closes on CHASSIS: {sorted(nets)}"
    ics = sorted(r for r in parts if graph.lib_id[r].startswith("74xx"))
    assert not ics, f"{bnc}'s signal loop reaches logic directly: {ics}"


@pytest.mark.parametrize("which", [0, 1], ids=["first BNC", "second BNC"])
def test_every_node_of_each_bnc_loop_reaches_chassis_without_passing_through_gnd(
        graph, which):
    """Every net in the loop has a DC path to CHASSIS that never enters GND or +5V. A node
    that can return only through GND returns through R13 in a floating box."""
    bnc = _refs_by_lib(graph, COAX_LIB)[which]
    nets, _parts, _contacts = _cable_side(graph, bnc)
    assert CHASSIS in nets, f"{bnc}'s signal loop never closes on CHASSIS: {sorted(nets)}"
    stranded = {}
    for net in sorted(nets - {CHASSIS} - INTERNAL):
        # The coax's own far-end path joins the centre to the shell; that is the cable,
        # not the board. Ask the question with the board alone.
        adj_path = _reaches_chassis_avoiding_internal_without(graph, net, skip={bnc})
        if adj_path is None:
            stranded[net] = "no path"
    assert not stranded, (
        f"{bnc}: these loop nodes reach CHASSIS only through GND or +5V: {stranded}"
    )


def _reaches_chassis_avoiding_internal_without(g, start, skip):
    adj = _dc_adjacency(g, skip=skip)
    seen, queue = {start}, deque([start])
    while queue:
        net = queue.popleft()
        if net == CHASSIS:
            return True
        for nxt in adj[net]:
            if nxt not in seen and nxt not in INTERNAL:
                seen.add(nxt)
                queue.append(nxt)
    return None


def test_the_only_dc_path_between_gnd_and_chassis_is_the_one_megohm_bond(graph, values):
    """Spec Sec.7.2: internal 0 V meets chassis at one point, through 1 Mohm (R13 on the
    power sheet). Every other GND-CHASSIS element is a capacitor (C22, FL1-FL4's cases).
    With the cables plugged in -- the coax far ends modelled as DC paths, see the module
    docstring -- removing that one resistor must leave GND and CHASSIS in separate DC
    domains. The old interface sheet failed this through both optocouplers."""
    bridges = sorted(
        r for r in graph.comp_pins
        if any({graph.pin_net[(r, p)] for p in grp} >= {"GND", CHASSIS}
               for grp in _dc_groups(graph, r))
    )
    assert len(bridges) == 1, f"direct DC bridges GND-CHASSIS: {bridges}, expected one"
    bond = bridges[0]
    assert graph.lib_id[bond] == "Device:R" and values[bond] in ("1M", "1Meg", "1MEG"), (
        f"the one direct GND-CHASSIS DC bridge is {bond} ({graph.lib_id[bond]}, "
        f"{values.get(bond)}), not the 1 Mohm bond"
    )
    domain = _component(_dc_adjacency(graph, skip={bond}), "GND")
    assert CHASSIS not in domain, (
        f"with {bond} removed GND still reaches CHASSIS at DC -- a second path through "
        f"the board and the cables. The return path: "
        f"{_path(_dc_adjacency(graph, skip={bond}), 'GND', CHASSIS)}"
    )
    assert CHASSIS in _component(_dc_adjacency(graph), "GND"), (
        "self-integrity: GND does not reach CHASSIS even with the bond in place"
    )


def _path(adj, a, b):
    seen, trace, queue = {a}, {}, deque([a])
    while queue:
        net = queue.popleft()
        if net == b:
            out = [b]
            while out[-1] in trace:
                out.append(trace[out[-1]])
            return " <- ".join(out)
        for nxt in adj[net]:
            if nxt not in seen:
                seen.add(nxt)
                trace[nxt] = net
                queue.append(nxt)
    return None


@pytest.mark.parametrize("which", [0, 1], ids=["first TLP291", "second TLP291"])
def test_each_optocoupler_has_its_two_sides_in_different_dc_domains(graph, values, which):
    """Each TLP291's LED side and transistor side share no net, and -- R13 aside -- no DC
    path joins them anywhere else on the board or through the cables. An optocoupler
    whose two sides meet at a common net isolates nothing (the old U6 had GND on both
    sides; the old U9's emitter was on GND while its LED hung off the GND-referenced mux)."""
    opto = _refs_by_lib(graph, OPTO_LIB)[which]
    led = {graph.pin_net[(opto, p)] for p in ("1", "2")}
    pt = {graph.pin_net[(opto, p)] for p in ("3", "4")}
    assert not (led & pt), f"{opto}'s LED side {sorted(led)} and transistor side {sorted(pt)} share {sorted(led & pt)}"
    bonds = [r for r in graph.comp_pins
             if graph.lib_id[r] == "Device:R"
             and {graph.pin_net[(r, p)] for p in graph.comp_pins[r]} == {"GND", CHASSIS}]
    adj = _dc_adjacency(graph, skip=set(bonds))
    domain = _component(adj, next(iter(led)))
    joined = sorted(domain & pt)
    assert not joined, (
        f"{opto}'s LED side reaches its transistor side at DC through {joined}: "
        f"{_path(adj, next(iter(led)), joined[0])}"
    )


@pytest.mark.parametrize("which", [0, 1], ids=["first BNC", "second BNC"])
def test_each_loop_returns_to_chassis_at_its_own_shell_through_one_net_tie(graph, which):
    """Ruling R-L60 (1): each loop lands at its OWN connector's shell. A plain CHASSIS label
    would let layout return the loop anywhere on the chassis copper; a dedicated return
    net joined to CHASSIS by one net tie gives layout a separate net to hold to. DRC then
    confines the return to touching CHASSIS at the tie's pads -- and no more: WHERE the
    tie lands is plan Task 12's geometric rule (a dedicated track of <= 5 mm to its own
    shell pad), checked by tests/test_placement.py once the board exists, not here. The
    optocoupler pin, the clamp's anode and the TVS's anode (ruling R-L62) sit on that
    return net; nothing else does."""
    bnc = _refs_by_lib(graph, COAX_LIB)[which]
    nets, parts, _ = _cable_side(graph, bnc)
    ties = sorted(r for r in parts if graph.lib_id[r] == NET_TIE_LIB)
    assert len(ties) == 1, f"{bnc}'s loop has net ties {ties}, expected exactly one"
    tie = ties[0]
    tie_nets = {graph.pin_net[(tie, p)] for p in graph.comp_pins[tie]}
    assert CHASSIS in tie_nets and len(tie_nets) == 2, f"{tie} joins {sorted(tie_nets)}"
    rtn = next(iter(tie_nets - {CHASSIS}))
    on_rtn = sorted({r for r, _p in graph.net_pins[rtn]})
    kinds = sorted(graph.lib_id[r] for r in on_rtn)
    assert kinds == sorted([NET_TIE_LIB, OPTO_LIB, CLAMP_LIB, TVS_LIB]), (
        f"{bnc}'s return net {rtn} carries {list(zip(on_rtn, kinds))} -- expected only "
        f"its net tie, its optocoupler's cable-side pin, its clamp's anode and its TVS's anode"
    )


def test_the_two_loops_have_separate_return_nets(graph):
    """Two BNCs, two shells, two return nets: one shared return net would let the two
    loops' currents share copper on the way to whichever shell is nearer."""
    rtns = []
    for bnc in _refs_by_lib(graph, COAX_LIB):
        nets, parts, _ = _cable_side(graph, bnc)
        ties = [r for r in parts if graph.lib_id[r] == NET_TIE_LIB]
        rtns.append({graph.pin_net[(t, p)] for t in ties for p in graph.comp_pins[t]} - {CHASSIS})
    assert rtns[0] and rtns[1] and not (rtns[0] & rtns[1]), rtns


# ---------------------------------------------------------------------------------------
# ORIENTATION (fix round 1, review I-6). The DC model above joins every pin of a diode and
# both pins of each optocoupler side, so nothing above can tell a part from its reverse:
# the review reversed D4, D5, U6's LED and U9's collector/emitter and all eleven checks
# still passed. A reversed D5 is the dangerous one -- wl-sync's pull-up forward-biases
# it, and the witness reads LOW ("armed, healthy, idle") whenever the cable is plugged in,
# disarmed, faulted or unpowered. So each polarised part's pins are pinned here, one net
# per pin, from the parts' own documents:
#   BAT54,215 (Nexperia BAT54 series Rev. 5, Table 2): 1 anode, 2 NC, 3 cathode.
#   CDSOD323-T08L (Bourns REV. 04/25/23, note 3 and the band): 1 cathode, 2 anode.
#   TLP291 (Toshiba 2014-09-22, p.1): 1 LED anode, 2 LED cathode, 3 emitter, 4 collector.
# A clamp or TVS conducts from the return to the line only when the line goes below the
# shell; the input LED conducts from R18 to its return; the witness transistor sinks the
# line (collector) to its return (emitter).
# ---------------------------------------------------------------------------------------
ORIENTATION = {
    ("D4", "1"): "RWD_RTN", ("D4", "3"): "RWD_IN_PROT",
    ("TVS1", "1"): "RWD_IN_PROT", ("TVS1", "2"): "RWD_RTN",
    ("U6", "1"): "RWD_LED_A", ("U6", "2"): "RWD_RTN", ("U6", "3"): "GND", ("U6", "4"): "REWARD_IN_RAW",
    ("D5", "1"): "WIT_RTN", ("D5", "3"): "WITNESS_DRV",
    ("TVS2", "1"): "WITNESS_DRV", ("TVS2", "2"): "WIT_RTN",
    ("U9", "1"): "WITNESS_LED_A", ("U9", "2"): "WITNESS_OUT", ("U9", "3"): "WIT_RTN", ("U9", "4"): "WITNESS_DRV",
}
ORIENTATION_LIBS = {"D4": CLAMP_LIB, "D5": CLAMP_LIB, "TVS1": TVS_LIB, "TVS2": TVS_LIB,
                    "U6": OPTO_LIB, "U9": OPTO_LIB}
# The library's own pin names, where the symbol has them (TLP291's are blank; its
# numbering is checked against the data sheet in gen_juicer_interface.place_tlp291()).
LIB_PIN_NAMES = {CLAMP_LIB: {"1": "A", "3": "K"}, TVS_LIB: {"1": "K", "2": "A"}}


def _embedded_pin_names(lib_id):
    """pin number -> pin name, from the symbol as the sheets embed it in lib_symbols."""
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        text = path.read_text()
        i = text.find(f'(symbol "{lib_id}"')
        if i < 0:
            continue
        block = text[i:text.index("\n\t)", i)]   # the symbol's own closing line
        return {re.search(r'\(number "([^"]*)"', pin).group(1):
                re.search(r'\(name "([^"]*)"', pin).group(1)
                for pin in block.split("(pin ")[1:]}
    raise AssertionError(f"no sheet embeds {lib_id}")


def test_the_polarised_boundary_parts_are_the_parts_these_checks_name(graph):
    """Self-integrity: the references below are the clamps, TVSs and optocouplers, so a
    renumbering fails here, by name, rather than as a confusing pin mismatch."""
    got = {r: graph.lib_id.get(r) for r in ORIENTATION_LIBS}
    assert got == ORIENTATION_LIBS, got


@pytest.mark.parametrize("lib_id", sorted(LIB_PIN_NAMES))
def test_the_library_symbols_name_their_pins_as_the_data_sheets_do(lib_id):
    names = _embedded_pin_names(lib_id)
    assert {n: names.get(n) for n in LIB_PIN_NAMES[lib_id]} == LIB_PIN_NAMES[lib_id], names


@pytest.mark.parametrize("ref_pin", sorted(ORIENTATION), ids=lambda rp: f"{rp[0]}.{rp[1]}")
def test_each_polarised_boundary_part_faces_the_right_way(graph, ref_pin):
    got = graph.pin_net.get(ref_pin)
    assert got == ORIENTATION[ref_pin], (
        f"{ref_pin[0]} pin {ref_pin[1]} is on {got}, expected {ORIENTATION[ref_pin]} -- "
        f"a reversed part here passes every DC-topology check above")


@pytest.mark.parametrize("ref", ["D4", "D5"])
def test_each_clamps_unused_pin_is_left_unconnected(graph, ref):
    """BAT54,215's pin 2 is NC (Table 2). Before Step 9f the BAT54S's pin 2 was the +5V
    side; on a single BAT54 anything on it is a wiring error."""
    assert "2" not in graph.comp_pins[ref], f"{ref} pin 2 is on {graph.pin_net.get((ref, '2'))}"


def test_the_spice_bench_takes_its_values_from_the_sheet(graph, values):
    """hardware/spice/bnc_loops.py is a hand transcription; this ties it to the netlist
    (review I-6). Every part it models from the sheet must carry the same Value and sit
    between the same two nets, so the bench cannot drift from the schematic unnoticed."""
    spice = REPO_ROOT / "hardware" / "spice"
    if str(spice) not in sys.path:
        sys.path.insert(0, str(spice))
    import bnc_loops

    bad = []
    for ref, (value, nets) in sorted(bnc_loops.SHEET.items()):
        on = {graph.pin_net[(ref, p)] for p in graph.comp_pins.get(ref, ())}
        if values.get(ref) != value or on != nets:
            bad.append(f"{ref}: sheet {values.get(ref)!r} on {sorted(on)}, "
                       f"bench {value!r} on {sorted(nets)}")
    assert not bad, "\n".join(bad)
    assert bnc_loops.ohms("3.6k") == 3600.0 and bnc_loops.ohms("100") == 100.0
    assert bnc_loops.ohms("3.6k 1%") == 3600.0 and bnc_loops.tolerance("3.6k 1%") == 0.01
    assert bnc_loops.tolerance("100") is None
