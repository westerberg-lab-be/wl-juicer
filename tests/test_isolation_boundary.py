"""The isolation boundary at the box's external links, checked as topology (Step 9f, ruling
R-L60; rewritten for fiber in Step 9o Part A, the owner's decisions of 2026-12-14).

WHY THIS FILE EXISTS. Spec Sec.7.2 makes the internal circuitry float: internal 0 V (`GND`)
meets the enclosure (`CHASSIS`) only through R13, 1 Mohm (and, at RF, C22 and FL1-FL4's cases).
Until Step 9f the BNC loops returned through `GND`, and a floating box forged one dose per manual
press (ngspice, 2026-12-06); Step 9f moved each loop onto its own shell. STEP 9o REMOVES THE
LOOPS: the reward, the witness and the status line are light on glass fiber, and no conductor
leaves the box at them. The question this file asks is the same one -- can anything at a link
put a second DC path between GND and CHASSIS, or tie the box to the far end's ground? -- and the
answer it now has to hold is that the link parts carry no CHASSIS and no far-end net at all.

These checks read connectivity with test_netlist.build_graph() (the house idiom: a net is every
pin carrying the same global label) and need no kicad-cli.

THE DC MODEL, stated because the result is only as honest as the model:

  * A capacitor (Device:C, Device:C_Feedthrough's case pin) and a crystal are open at DC.
    C_Feedthrough's two line pins (1, 3) are one conductor; its case (2) is the capacitor.
  * A connector is open between its pins (what lies beyond it is off the board). There is no
    coaxial connector any more, so the Step 9f exception (a coax's far end as a DC path between
    centre and shell) has nothing left to apply to; a coax put back fails the census below.
  * An HFBR fiber part joins its electrical pins (it is an LED, or a photodiode-and-amplifier IC)
    and has NO pin at the far end: its optical port is plastic (Broadcom AV02-0176EN: the "T"
    port option is the non-conductive one), and the fiber is glass. So a link adds no path.
  * Every other part (resistor, ferrite, diode, IC, switch, battery) joins all of its pins.
    That is conservative for an IC and the right direction for an isolation check: it can only
    find extra paths. It is blind to direction, so the fiber parts' orientation is pinned pin
    by pin at the end of this file.

WHAT BECAME OF EACH STEP 9f CHECK (none deleted without a reason):
  * the board has two BNCs and two optocouplers -> the board has the three HFBR parts and no
    coax, optocoupler, net tie or shielded connector (the census);
  * each BNC loop never touches the internal rails, and each loop node reaches CHASSIS without
    GND -> REVERSED by design: a fiber link is entirely internal, so no net on a link part may be
    CHASSIS, and the link parts' nets reach CHASSIS only through R13 (negative control: a link
    pin moved onto CHASSIS is seen);
  * the only DC path between GND and CHASSIS is the 1 Mohm bond -> kept as it was, with a
    negative control added (a second bond is seen);
  * each optocoupler's two sides are in different DC domains -> no optocoupler; the fiber is the
    barrier. Its equivalent: every pin of every link part is on the box's own domain;
  * each loop returns at its own shell through one net tie, and the two loops' return nets are
    separate -> REASON: there is no loop, shell or net tie. What replaces them is the census
    (no net tie) and the CHASSIS-membership test below (CHASSIS is the power sheet's only);
  * orientation of the clamps, TVSs and optocouplers -> orientation of the receiver, the two
    transmitters and the two LED switches, from AV02-0176EN and the AO3400A sheet;
  * the clamps' unused pin is left unconnected -> the HFBR parts' NC pins are;
  * the SPICE bench takes its values from the sheet (hardware/spice/bnc_loops.py, RETIRED) ->
    the fiber arithmetic (hardware/gen/fiber_links.py) takes its values from the sheet.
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

if str(REPO_ROOT / "hardware" / "gen") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "hardware" / "gen"))

import fiber_links  # noqa: E402

INTERNAL = frozenset({"GND", "+5V"})
CHASSIS = "CHASSIS"
RX_LIB = "wl-juicer:HFBR-2412TZ"
TX_LIB = "wl-juicer:HFBR-1414TZ"
FET_LIB = "Transistor_FET:Q_NMOS_GSD"
OPEN_LIBS = frozenset({"Device:C", "Device:C_Polarized", "Device:Crystal"})
# What Step 9o took off the board. Any of these back on a sheet is a conductor at a link again.
RETIRED_LIBS = frozenset({"Connector:Conn_Coaxial", "Isolator:TLP291", "Device:NetTie_2",
                          "wl-juicer:ISO7710DW",
                          "Connector_Generic_Shielded:Conn_01x03_Shielded"})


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
    if lib.startswith("Connector"):
        return []
    return [pins]


def _dc_adjacency(g, skip=(), extra=()):
    """net -> nets joined to it at DC. `extra` adds stand-in two-terminal resistors, (net_a,
    net_b), for the negative controls."""
    adj = defaultdict(set)
    for a, b in extra:
        adj[a].add(b)
        adj[b].add(a)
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


def _link_parts(g):
    return _refs_by_lib(g, RX_LIB) + _refs_by_lib(g, TX_LIB)


def _link_nets(g, pins_of=None):
    """Every net on a pin of an HFBR part, and of the parts that sit between it and the logic
    (its LED resistor, its switch, its pull-up), as {ref: {pin: net}}."""
    out = {}
    for ref in _link_parts(g):
        out[ref] = {p: g.pin_net[(ref, p)] for p in g.comp_pins[ref]}
    return out


def test_the_board_has_the_three_fiber_parts_and_none_of_the_retired_ones(graph):
    """Self-integrity, and the census: one receiver (reward), two transmitters (witness,
    status), and no coax, optocoupler, net tie, isolator or shielded connector anywhere."""
    assert len(_refs_by_lib(graph, RX_LIB)) == 1, _refs_by_lib(graph, RX_LIB)
    assert len(_refs_by_lib(graph, TX_LIB)) == 2, _refs_by_lib(graph, TX_LIB)
    back = sorted((r, l) for r, l in graph.lib_id.items() if l in RETIRED_LIBS)
    assert not back, f"retired link parts on the sheets: {back}"


def _chassis_on_links(pins_of):
    return sorted(f"{r}.{p}" for r, pins in pins_of.items() for p, n in pins.items() if n == CHASSIS)


def test_no_fiber_part_has_a_pin_on_chassis(graph):
    """The fiber is glass and the ports are plastic, so a link has no reason to touch CHASSIS;
    a link pin on CHASSIS would be a second GND-CHASSIS path through the part's supply."""
    assert not _chassis_on_links(_link_nets(graph))


def test_the_chassis_check_sees_a_link_pin_moved_onto_chassis(graph):
    """NEGATIVE CONTROL: the receiver's COMMON (pin 3) on CHASSIS must be named."""
    pins_of = _link_nets(graph)
    rx = _refs_by_lib(graph, RX_LIB)[0]
    pins_of[rx] = dict(pins_of[rx], **{"3": CHASSIS})
    assert _chassis_on_links(pins_of) == [f"{rx}.3"]


def test_chassis_is_only_the_power_sheets_bond_and_feedthroughs(graph):
    """Every part with a pin on CHASSIS is the 1 Mohm bond, its 10 nF, or one of the four
    battery-entry feedthroughs (spec Sec.7.2, Sec.7.3). Until Step 9o the BNC shells, NT1/NT2 and
    J12's shell were on it too."""
    on = sorted({r for r, _p in graph.net_pins[CHASSIS]})
    kinds = sorted(graph.lib_id[r] for r in on)
    assert kinds == sorted(["Device:R", "Device:C"] + ["Device:C_Feedthrough"] * 4), list(zip(on, kinds))


def _gnd_chassis_bridges(graph, extra_parts=()):
    pins_of = {r: [{graph.pin_net[(r, p)] for p in grp} for grp in _dc_groups(graph, r)]
               for r in graph.comp_pins}
    for name, a, b in extra_parts:
        pins_of[name] = [{a, b}]
    return sorted(r for r, groups in pins_of.items() if any(g >= {"GND", CHASSIS} for g in groups))


def test_the_only_dc_path_between_gnd_and_chassis_is_the_one_megohm_bond(graph, values):
    """Spec Sec.7.2: internal 0 V meets chassis at one point, through 1 Mohm (R13 on the
    power sheet). Every other GND-CHASSIS element is a capacitor (C22, FL1-FL4's cases).
    Removing that one resistor must leave GND and CHASSIS in separate DC domains."""
    bridges = _gnd_chassis_bridges(graph)
    assert len(bridges) == 1, f"direct DC bridges GND-CHASSIS: {bridges}, expected one"
    bond = bridges[0]
    assert graph.lib_id[bond] == "Device:R" and values[bond] in ("1M", "1Meg", "1MEG"), (
        f"the one direct GND-CHASSIS DC bridge is {bond} ({graph.lib_id[bond]}, "
        f"{values.get(bond)}), not the 1 Mohm bond"
    )
    domain = _component(_dc_adjacency(graph, skip={bond}), "GND")
    assert CHASSIS not in domain, (
        f"with {bond} removed GND still reaches CHASSIS at DC -- a second path. The return "
        f"path: {_path(_dc_adjacency(graph, skip={bond}), 'GND', CHASSIS)}"
    )
    assert CHASSIS in _component(_dc_adjacency(graph), "GND"), (
        "self-integrity: GND does not reach CHASSIS even with the bond in place"
    )


def test_the_bond_check_sees_a_second_bond(graph):
    """NEGATIVE CONTROL: a stand-in resistor from GND to CHASSIS is a second bridge, and a
    stand-in from a link net (WIT_LED_K) to CHASSIS joins the domains with R13 removed."""
    assert len(_gnd_chassis_bridges(graph, [("R_MUTANT", "GND", CHASSIS)])) == 2
    bond = _gnd_chassis_bridges(graph)[0]
    adj = _dc_adjacency(graph, skip={bond}, extra=[("WIT_LED_K", CHASSIS)])
    assert CHASSIS in _component(adj, "GND")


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


def test_every_link_part_is_on_the_boxs_own_domain(graph):
    """The optocouplers' replacement: the barrier is the fiber, so every electrical pin of every
    link part is on the box's side -- in GND's DC domain with R13 removed, and never on CHASSIS."""
    bond = _gnd_chassis_bridges(graph)[0]
    domain = _component(_dc_adjacency(graph, skip={bond}), "GND")
    off = {r: sorted(set(p.values()) - domain) for r, p in _link_nets(graph).items()
           if set(p.values()) - domain}
    assert not off, off
    assert CHASSIS not in domain


# ---------------------------------------------------------------------------------------
# ORIENTATION. The DC model above joins every pin of a part, so nothing above can tell a part
# from its reverse. Each polarised link part's pins are pinned here, one net per pin, from the
# parts' own documents:
#   HFBR-2412TZ (Broadcom AV02-0176EN, receiver pinout, pp.25-26): 2 VCC, 3 and 7 COMMON,
#     6 DATA (open collector), 1/4/5/8 NC.
#   HFBR-1414TZ (same, transmitter pinout, p.19): 2, 6 and 7 ANODE, 3 CATHODE, 1/4/5/8 NC.
#   AO3400A on KiCad's Q_NMOS_GSD (Alpha & Omega data sheet, SOT-23): 1 G, 2 S, 3 D.
# A transmitter reversed is dark always -- on the witness that reads "dose, fault or off"
# forever, which fails safe but blinds the recording; a receiver's DATA and VCC swapped is
# a dead link. A switch with drain and source swapped conducts through its body diode only
# the wrong way, so the LED never lights. None is dangerous; each is a board that does not
# work, which this catches before the boards are made.
# ---------------------------------------------------------------------------------------
ORIENTATION = {
    ("U204", "2"): "+5V", ("U204", "3"): "GND", ("U204", "7"): "GND", ("U204", "6"): "REWARD_IN_RAW",
    ("U206", "2"): "WIT_LED_A", ("U206", "6"): "WIT_LED_A", ("U206", "7"): "WIT_LED_A",
    ("U206", "3"): "WIT_LED_K",
    ("Q201", "1"): "WIT_TX_ON", ("Q201", "2"): "GND", ("Q201", "3"): "WIT_LED_K",
    ("U207", "2"): "STAT_LED_A", ("U207", "6"): "STAT_LED_A", ("U207", "7"): "STAT_LED_A",
    ("U207", "3"): "STAT_LED_K",
    ("Q202", "1"): "STAT_TX_ON", ("Q202", "2"): "GND", ("Q202", "3"): "STAT_LED_K",
}
ORIENTATION_LIBS = {"U204": RX_LIB, "U206": TX_LIB, "U207": TX_LIB, "Q201": FET_LIB, "Q202": FET_LIB}
# The library's own pin names, as the sheets embed them.
LIB_PIN_NAMES = {
    RX_LIB: {"2": "VCC", "3": "COMMON", "7": "COMMON", "6": "DATA",
             "1": "NC", "4": "NC", "5": "NC", "8": "NC"},
    TX_LIB: {"2": "ANODE", "6": "ANODE", "7": "ANODE", "3": "CATHODE",
             "1": "NC", "4": "NC", "5": "NC", "8": "NC"},
    FET_LIB: {"1": "G", "2": "S", "3": "D"},
}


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


def test_the_polarised_link_parts_are_the_parts_these_checks_name(graph):
    """Self-integrity: the references below are the receiver, the transmitters and the
    switches, so a renumbering fails here, by name, rather than as a confusing pin mismatch."""
    got = {r: graph.lib_id.get(r) for r in ORIENTATION_LIBS}
    assert got == ORIENTATION_LIBS, got


@pytest.mark.parametrize("lib_id", sorted(LIB_PIN_NAMES))
def test_the_library_symbols_name_their_pins_as_the_data_sheets_do(lib_id):
    names = _embedded_pin_names(lib_id)
    assert {n: names.get(n) for n in LIB_PIN_NAMES[lib_id]} == LIB_PIN_NAMES[lib_id], names


def _misoriented(pin_net):
    return sorted(f"{r}.{p}: {pin_net.get((r, p))} (want {n})"
                  for (r, p), n in ORIENTATION.items() if pin_net.get((r, p)) != n)


def test_each_polarised_link_part_faces_the_right_way(graph):
    bad = _misoriented(graph.pin_net)
    assert not bad, "a reversed part here passes every DC-topology check above:\n" + "\n".join(bad)


def test_the_orientation_check_sees_a_reversed_transmitter(graph):
    """NEGATIVE CONTROL: U206's anode and cathode swapped must be named."""
    pin_net = dict(graph.pin_net)
    for p in ("2", "6", "7"):
        pin_net[("U206", p)] = "WIT_LED_K"
    pin_net[("U206", "3")] = "WIT_LED_A"
    assert len(_misoriented(pin_net)) == 4


@pytest.mark.parametrize("ref", ["U204", "U206", "U207"])
def test_each_fiber_parts_nc_pins_are_left_unconnected(graph, ref):
    """Pins 1, 4, 5 and 8 are NC on both parts (AV02-0176EN). Anything on one is a wiring error."""
    on = sorted(p for p in ("1", "4", "5", "8") if p in graph.comp_pins[ref])
    assert not on, f"{ref} NC pins {on} are on {[graph.pin_net[(ref, p)] for p in on]}"


def _sheet_value_faults(graph, values):
    """Every part fiber_links.py rests on must carry the Value it assumes and sit between the nets
    it assumes. Returns the faults."""
    want = {
        "R19": (f"{fiber_links.R19 / 1e3:g}k 1%", {"+5V", "REWARD_IN_RAW"}),
        "R218": (f"{fiber_links.R_FLT / 1e3:g}k 1%", {"REWARD_IN_RAW", "REWARD_IN_FILT"}),
        "C214": (f"{fiber_links.C_FLT * 1e9:g}nF C0G", {"REWARD_IN_FILT", "GND"}),
        "R213": ("43R 1% 1W", {"+5V", "WIT_LED_A"}),
        "R215": ("43R 1% 1W", {"+5V", "STAT_LED_A"}),
        "Q201": ("AO3400A", {"WIT_TX_ON", "GND", "WIT_LED_K"}),
        "Q202": ("AO3400A", {"STAT_TX_ON", "GND", "STAT_LED_K"}),
        "U205": ("74HC14", None),
    }
    bad = []
    for ref, (value, nets) in sorted(want.items()):
        on = {graph.pin_net[(ref, p)] for p in graph.comp_pins.get(ref, ())}
        if values.get(ref) != value or (nets is not None and on != nets):
            bad.append(f"{ref}: sheet {values.get(ref)!r} on {sorted(on)}, assumed {value!r} on {nets}")
    return bad


def test_the_fiber_arithmetic_takes_its_values_from_the_sheet(graph, values):
    """hardware/gen/fiber_links.py holds the links' worst-case arithmetic; this ties it to the
    sheets, as the retired SPICE bench's SHEET was tied (review I-6): every part it rests on must
    carry the Value it assumes and sit between the nets it assumes."""
    assert fiber_links.R_LED == 43.0 and fiber_links.R_LED_TOL == 0.01
    bad = _sheet_value_faults(graph, values)
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("ref,mutant", [("R19", "22k 1%"), ("R213", "33R 1% 1W"), ("C214", "1nF C0G"),
                                        ("U205", "74HCT14")])
def test_the_sheet_value_check_sees_a_changed_part(graph, values, ref, mutant):
    """NEGATIVE CONTROL (fix round 1, M-6): a sheet whose part differs from the arithmetic's --
    R19 at 22k (a dark fiber then reads LOW), R213 at 33R (over 100 mA), C214 at 1 nF (the filter
    passes a 50 us glitch), U205 an HCT14 (no margin lit) -- fails the check."""
    mutated = dict(values)
    mutated[ref] = mutant
    assert any(f.startswith(ref + ":") for f in _sheet_value_faults(graph, mutated))
