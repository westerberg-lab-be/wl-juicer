"""The welfare property, measured rather than asserted: the supervisor MCU cannot reach
`STEP`, `DIR`, `DOSE_PULSE` or `WITNESS_OUT` through any chain of components and nets.

WHY THIS FILE EXISTS, AND WHAT IT REPLACES. Design spec Sec.4.3 promises that in the
armed state "the supervisor's driver is **physically disconnected**" from the witness
line, and that the distinction is "enforced by the multiplexer, not by firmware
discipline". Through Task 9 that was false: `DOSE_PULSE` -- the mux's armed-state data
input, and therefore `WITNESS_OUT` itself whenever `ARM` is asserted -- originated at MCU
pin PB10 and reached the mux through two 74HCT04 stages. A supervisor that simply lowered
PB10 on schedule forged a complete, well-formed dose pulse with the rotor stationary, and
with no lick detector anywhere in this design nothing could contradict it.

**The check that let that through was net-name membership**: nothing on the supervisor's
sheet was labelled `WITNESS_OUT`, so the sheet's own self_check() passed. It is still
there (gen_juicer_sensors.py's FORBIDDEN_NETS, widened at Task 9c), and it is still
worth having as a cheap guard that fires at generation time -- but it is NOT the
property, and `test_name_membership_alone_does_not_catch_the_historical_defect` below
proves it by showing the name check passing on a graph that carries the defect.

WHAT "REACHES" MEANS HERE -- the device model, stated because a reachability result is
only as honest as its model:

  * A net joins every pin labelled with its text (the house idiom: a global label at each
    pin's own coordinate, no wires). Connectivity is read from this project's OWN
    schematics, not from an exported netlist, so the test needs no kicad-cli.
  * A PASSIVE multi-terminal part -- resistor, capacitor, ferrite, connector, switch,
    optocoupler, transistor, anything whose pins are all passive/unspecified -- is
    traversed BETWEEN ANY TWO OF ITS TERMINALS, in either direction. That is what those
    parts physically do, and it is the conservative choice: it is how the MCU reaches
    `DOSE_ACTIVE` through a 33 k divider, which is exactly the kind of "it is only a
    monitoring tap" path this test is meant to refuse.
  * An ACTIVE device is traversed only from the INPUT pins of one unit to the OUTPUT
    pins of THAT SAME UNIT. Two things fall out, and both matter:
      - never input-to-input. Two inputs of one gate are not connected to each other.
      - never across units of one package. Unit 4 of a 74HCT04 and unit 3 of the same
        74HCT04 share a die and a supply, not a signal path. Treating a package as one
        node produces spectacular false positives -- it "finds" a path from ARM_SW_MCU to
        CFG_PULSE through the level-shifter package, routing around the CFG_PULSE_MCU cut
        entirely -- and a check that cries wolf on every design is a check nobody runs.
    Unit membership is read from each placed symbol instance, which lists exactly the
    pins of its own unit.
  * A DISCRETE TRANSISTOR (any `Transistor_*` symbol) is an active device whose control
    pin is an input, but its other terminals -- drain and source, collector and emitter --
    are a channel that conducts, so the walk crosses between them in either direction, as
    it would a passive part. Step 9g added this: the stock IRF7404 symbol it replaced on
    the power path marked its gate passive, so its channel was walked by accident; the
    power-path FETs' symbol (Si7141DP) marks the gate an input, as every other transistor here
    does, and without this rule `VCELL` silently left the walk. The rule only adds edges,
    so it cannot hide a path.
  * Traversal is CUT at the power rails, and at `ARM_SW` and `CFG_PULSE_MCU`. Those two
    are where the supervisor's authority legitimately ends: it may request arming
    (Sec.4.3, "can only ever subtract") and it may drive the configuration announcement
    onto the line while DISARMED (Sec.2.2.1). Everything past those cuts is the hardware's
    own.

The model is deliberately NOT symmetric through active devices. Walking backwards from a
gate's output to its own inputs would model something a CMOS output stage cannot do (it
connects to the rails, not to its own gate inputs), and it would condemn the supervisor
merely for READING `PRESET_DATA` -- which is a 74HC165 output it is supposed to read.
"""
import re
import sys
from collections import defaultdict, deque
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

GEN = REPO_ROOT / "hardware" / "gen"
if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

from kicad_sch import extract_symbol, pin_pos, unit_pins  # noqa: E402

SHEETS = REPO_ROOT / "hardware" / "juicer" / "sheets"

# The three targets the supervisor must not be able to command, plus the one it must not
# be able to report on. Spec Sec.4.2 (no path to generate a step pulse) and Sec.4.3 (nor
# to forge a dose on the witness line).
TARGETS = ("STEP", "DIR", "DOSE_PULSE", "WITNESS_OUT")

# Cuts. Power rails first: every device on the board shares them, so a walk that crossed
# them would reach everything and prove nothing.
# CHASSIS too (Step 9e fix round 1, review 1 M-6; ruling R-L57). It is the enclosure and every
# BNC shield, bonded to 0 V at one point and, since Step 9e, reached at RF through the four
# battery-entry feedthrough capacitors. Those are passive, so the walk treats them as
# conducting though they block DC; uncut, it runs from the supervisor's pack taps (PA1/PA7)
# through R1/R2, the fuse and a feedthrough onto CHASSIS, then across J4 (the walk treats a
# BNC's shield and centre as one part) into the reward input -- a model artefact through the
# shield, not a signal path. Cutting CHASSIS rather than PACK_A/PACK_B keeps the pack nodes,
# VCELL, PWR_SW, the ideal-diode gates and the EXT nets inside the walk, so a future tap onto
# a pack net stays visible.
RAILS = frozenset({"GND", "+5V", "+3V3", "+5V_ABD", "VBAT", "CHASSIS"})
# Then the two signals the supervisor is SUPPOSED to drive, cut at the point where its
# authority ends rather than pretended away.
CUTS = frozenset({"ARM_SW", "CFG_PULSE_MCU"})

_PASSIVE_TYPES = frozenset({"passive", "unspecified", "no_connect", "free"})
_DRIVER_TYPES = frozenset({"output", "tri_state", "open_collector", "open_emitter",
                           "bidirectional", "power_out"})
_SINK_TYPES = frozenset({"input", "bidirectional"})


class Graph:
    """Components, units, pins, nets -- everything the walk needs, and nothing else."""

    def __init__(self):
        self.pin_net = {}        # (ref, pin) -> net name
        self.pin_type = {}       # (ref, pin) -> electrical type
        self.pin_unit = {}       # (ref, pin) -> unit number (as a string)
        self.lib_id = {}         # ref -> lib_id
        self.net_pins = defaultdict(list)   # net -> [(ref, pin)]
        self.comp_pins = defaultdict(list)  # ref -> [pin]

    def add(self, ref, pin, unit, etype, net, lib_id):
        self.pin_net[(ref, pin)] = net
        self.pin_type[(ref, pin)] = etype
        self.pin_unit[(ref, pin)] = unit
        self.lib_id[ref] = lib_id
        self.net_pins[net].append((ref, pin))
        self.comp_pins[ref].append(pin)


def _symbol_blocks(text):
    """Yield each placed symbol instance's s-expression block, by brace matching -- the
    same technique every generator in hardware/gen uses to read a symbol back."""
    i = 0
    needle = "\t(symbol\n\t\t(lib_id "
    while True:
        i = text.find(needle, i)
        if i < 0:
            return
        depth, j = 0, i
        while True:
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        yield text[i:j + 1]
        i = j + 1


def build_graph(sheets_dir=None):
    """Reconstruct the project's connectivity from its own .kicad_sch files -- or, given
    `sheets_dir`, from another copy of them (an earlier commit's, for a comparison board).

    Two pins share a net iff a global label with the same text sits at each of their
    exact coordinates -- the house idiom, so this is not an approximation of the netlist,
    it is the same rule the netlist exporter applies.
    """
    g = Graph()
    sheets_dir = SHEETS if sheets_dir is None else sheets_dir
    sheets = sorted(sheets_dir.glob("*.kicad_sch"))
    assert sheets, f"no sheets under {sheets_dir} -- run the generators in hardware/gen first"
    for path in sheets:
        text = path.read_text()
        labels = {}
        for m in re.finditer(
            r'\(global_label "([^"]+)"\n\t\t\(shape \w+\)\n\t\t\(at ([-\d.]+) ([-\d.]+)', text
        ):
            labels[(round(float(m.group(2)), 3), round(float(m.group(3)), 3))] = m.group(1)
        for block in _symbol_blocks(text):
            lib_id = re.search(r'\(lib_id "([^"]+)"\)', block).group(1)
            at = re.search(r"\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block)
            x, y = float(at.group(1)), float(at.group(2))
            unit = re.search(r"\(unit (\d+)\)", block).group(1)
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            lib, sym = lib_id.split(":", 1)
            geom = unit_pins(extract_symbol(lib, sym), sym, int(unit))
            for num in re.findall(r'\n\t\t\(pin "([^"]+)"', block):
                if num not in geom:
                    continue
                px, py = pin_pos(x, y, geom[num])
                net = labels.get((round(px, 3), round(py, 3)))
                if net is None:
                    continue   # no_connect, or an intentionally dangling pin
                g.add(ref, num, unit, geom[num].etype, net, lib_id)
    return g


def reachable(g, seed_nets, cuts=CUTS, rails=RAILS, extra_edges=()):
    """Every net reachable from `seed_nets` under the device model in this file's
    docstring. `extra_edges` injects (ref, pin, net) nodes -- used only by the negative
    controls below, to put the historical defect back and watch this check refuse it."""
    net_pins = {k: list(v) for k, v in g.net_pins.items()}
    pin_net = dict(g.pin_net)
    comp_pins = {k: list(v) for k, v in g.comp_pins.items()}
    for ref, pin, net in extra_edges:
        net_pins.setdefault(net, []).append((ref, pin))
        pin_net[(ref, pin)] = net
        comp_pins.setdefault(ref, []).append(pin)
        # An injected MCU pin is a real GPIO: give it a real electrical type and unit so
        # the model treats it exactly as it treats every other pin on that part, rather
        # than falling through to a default.
        g.pin_type.setdefault((ref, pin), "bidirectional")
        g.pin_unit.setdefault((ref, pin), g.pin_unit.get((ref, comp_pins[ref][0]), "1"))

    seen, trace, queue = set(), {}, deque()
    for n in seed_nets:
        if n not in cuts and n not in rails:
            seen.add(n)
            queue.append(n)
    while queue:
        net = queue.popleft()
        for ref, pin in net_pins.get(net, ()):
            etype = g.pin_type.get((ref, pin), "passive")
            passive_part = all(g.pin_type.get((ref, p), "passive") in _PASSIVE_TYPES
                               for p in comp_pins[ref])
            if passive_part:
                outs = [p for p in comp_pins[ref] if p != pin]
            elif g.lib_id.get(ref, "").startswith("Transistor_") and etype in _PASSIVE_TYPES:
                outs = [p for p in comp_pins[ref] if p != pin
                        and g.pin_type.get((ref, p), "passive") in _PASSIVE_TYPES]
            else:
                if etype not in _SINK_TYPES:
                    continue
                unit = g.pin_unit.get((ref, pin))
                outs = [p for p in comp_pins[ref]
                        if g.pin_type.get((ref, p)) in _DRIVER_TYPES
                        and g.pin_unit.get((ref, p)) == unit]
            for p in outs:
                nxt = pin_net[(ref, p)]
                if nxt in cuts or nxt in rails or nxt in seen:
                    continue
                seen.add(nxt)
                trace[nxt] = (net, ref, pin, p)
                queue.append(nxt)
    return seen, trace


def format_path(trace, target):
    out, cur = [], target
    while cur in trace:
        src, ref, in_pin, out_pin = trace[cur]
        out.append(f"    {src} --[{ref} pin {in_pin} -> pin {out_pin}]--> {cur}")
        cur = src
    out.append(f"    (seed) {cur}")
    return "\n".join(reversed(out))


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def supervisor(graph):
    """The supervisor MCU, found by its library id rather than by a reference designator.
    Every refdes on this project is assigned by placement order against a find_max_refs()
    seed, so it shifts whenever any earlier sheet gains or loses a part -- naming one here
    would be a claim this file cannot keep."""
    refs = sorted({r for r, lib in graph.lib_id.items() if "STM32" in lib})
    assert len(refs) == 1, f"expected exactly one STM32 on the board, found {refs}"
    ref = refs[0]
    nets = sorted({graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]})
    return ref, nets


def test_supervisor_cannot_reach_the_step_or_witness_path(graph, supervisor):
    """THE welfare property. Spec Sec.4.2: the supervisor "has no path to generate a step
    pulse". Spec Sec.4.3: "Nor can it forge a dose on the witness line ... the
    supervisor's driver is physically disconnected [in the armed state]."."""
    ref, seeds = supervisor
    seen, trace = reachable(graph, seeds)
    hits = [t for t in TARGETS if t in seen]
    assert not hits, (
        f"the supervisor ({ref}) REACHES {hits} -- design spec Sec.4.3 requires its driver "
        f"to be physically disconnected from the witness line in the armed state, and "
        f"Sec.4.2 that it have no path to a step pulse:\n"
        + "\n\n".join(format_path(trace, t) for t in hits)
    )


def test_the_supervisor_still_reaches_what_it_is_supposed_to(graph, supervisor):
    """A property test that only ever passes is a property test that has stopped
    measuring. The supervisor DOES legitimately reach the things it reads and the
    inhibits it drives, and if this ever stops being true the test above has become
    vacuous -- most likely because build_graph() silently produced an empty or
    disconnected graph."""
    _ref, seeds = supervisor
    seen, _ = reachable(graph, seeds)
    for expected in ("ABD_OUT", "VBAT_SENSE", "PRESET_DATA", "QUEUE_OVERFLOW",
                     "QUIET_SW", "PRESET_CLK", "PACK_A_SENSE", "PACK_B_SENSE",
                     # Step 9e re-review 1, N-4: the pack nodes stay inside the walk
                     # because CHASSIS, not PACK_A/PACK_B, is the cut (RAILS above).
                     "PACK_A", "PACK_B", "VCELL",
                     # Task 9: the two one-way taps. The walk reaches each through its 1k
                     # series resistor and stops at the buffer's output pin, which is what
                     # keeps STEP and ARM_GATE_X out of `seen` in the test above.
                     "STEP_TAP_MCU", "ARM_GATE_TAP_MCU", "STEP_TAP", "ARM_GATE_TAP",
                     # Task 10: the status TX reaches the isolator's output (input pin to
                     # output pin of one active unit), and the tube-reset input is read.
                     "STATUS_TX_MCU", "STATUS_OUT_ISO", "STATUS_TXD_ISO", "TUBE_RESET_N",
                     # Step 9j: the bench timing pin, through its 1k to the test point.
                     "TP_BENCH_MCU", "TP_BENCH"):
        assert expected in seen, (
            f"the supervisor no longer reaches {expected!r}, which it is supposed to read "
            f"or drive -- this test guards against the reachability check passing "
            f"vacuously on a broken graph"
        )


def test_reachability_catches_a_spare_mcu_pin_wired_into_the_witness_input(graph, supervisor):
    """NEGATIVE CONTROL, committed rather than run once by hand: wire a spare MCU pin
    into the witness generator's own input stage and confirm this check refuses it.

    PB10 is the pin that carried the historical defect (it drove `DOSE_PULSE_MCU` into
    two 74HCT04 stages and onto the mux), and it is deliberately left unassigned on the
    supervisor sheet, so it is the honest pin to use. `ENCODER_A` is the first net in the
    DOSE_PULSE generation chain."""
    ref, seeds = supervisor
    seen, trace = reachable(graph, seeds + ["ENCODER_A"],
                            extra_edges=[(ref, "22", "ENCODER_A")])
    hits = [t for t in TARGETS if t in seen]
    assert hits, (
        "an MCU pin wired straight into ENCODER_A did NOT make this check fail -- the "
        "check has stopped measuring the property it exists to measure"
    )
    assert "DOSE_PULSE" in hits, (
        f"the injected defect was caught, but not on DOSE_PULSE ({hits}) -- the path this "
        f"test is about is the one from the encoder input to the witness line"
    )


@pytest.mark.parametrize("net,target", [
    # Every net fix round 3 of Task 9c added, with the contract net it can reach. All but
    # one are inside the DOSE_PULSE generation chain; PARK_REV is not -- it drives DIR
    # only, which is why it is listed against DIR and not quietly left out.
    ("IDX_RAW", "DOSE_PULSE"), ("IDX_HONOUR", "DOSE_PULSE"), ("V_LT_192", "DOSE_PULSE"),
    ("EARLY_N", "DOSE_PULSE"), ("STALL_S_X", "DOSE_PULSE"), ("STALL_S_N", "DOSE_PULSE"),
    ("WD_MR", "DOSE_PULSE"), ("WD_CLK", "DOSE_PULSE"), ("WD_RUN_N", "DOSE_PULSE"),
    ("STEP_N", "DOSE_PULSE"), ("WD_HI_Q1", "DOSE_PULSE"), ("WD_HI_Q2", "DOSE_PULSE"),
    ("V_GE_32", "DOSE_PULSE"),
    ("PARK_REV", "DIR"),
    # fix round 4 -- the direction samplers. Every one of these is inside the DOSE_PULSE
    # generation chain: they reach the stall latch, which gates the fall. `REV_ARM` is in
    # the list too even though it only holds the samplers cleared, because a supervisor
    # that could hold it LOW could disable the reverse trip without touching a data path,
    # which is exactly the shape of the Task 9 defect this walk exists to catch.
    ("ENCODER_A_N", "DOSE_PULSE"), ("ENCODER_B_N", "DOSE_PULSE"),
    ("REV_ARM", "DOSE_PULSE"),
    ("REV_A_UP_N", "DOSE_PULSE"), ("REV_A_DN_N", "DOSE_PULSE"),
    ("REV_B_UP_N", "DOSE_PULSE"), ("REV_B_DN_N", "DOSE_PULSE"),
    ("REV_A", "DOSE_PULSE"), ("REV_B", "DOSE_PULSE"),
    ("REVERSED", "DOSE_PULSE"), ("STALL_S_ANY", "DOSE_PULSE"),
    # fix round 5 -- the freshness synchroniser. Both stages sit directly in the fall
    # path: `IDX_FRESH_SYNC` IS the completion gate's freshness term, and `IDX_FRESH_S1`
    # is the only thing that drives it. A supervisor pin able to hold either one HIGH
    # could certify a dose outright, which makes them the two most consequential nets
    # added in this round.
    ("IDX_FRESH_S1", "DOSE_PULSE"), ("IDX_FRESH_SYNC", "DOSE_PULSE"),
    # Task 9d Step 8g -- NEAR (NB, ruling R-L43; W''s index hold on the same parts until
    # then). Every one reaches the samplers' arming input and so the stall latch. `ENC_Z_N`
    # is the one net in the witness chain whose driver sits on the INTERFACE sheet (a spare
    # unit of its input Schmitt), which is exactly where a walk that had stopped crossing
    # sheets would lose it. A supervisor able to hold `NEAR_N` HIGH would quietly reopen
    # Step 8g's hole, so it is listed like `REV_ARM` above; NEAR_1 and NEAR_2 hold each
    # other's reset, so either one held LOW would do the same.
    ("ENC_Z_N", "DOSE_PULSE"), ("NEAR_1", "DOSE_PULSE"), ("NEAR_2", "DOSE_PULSE"),
    ("NEAR_N", "DOSE_PULSE"), ("DA_OR_NEAR", "DOSE_PULSE"),
])
def test_reachability_catches_a_spare_mcu_pin_on_any_net_the_witness_stage_gained(
        graph, supervisor, net, target):
    """The control above, extended to every net fix round 3 added. A welfare property
    that is checked only on the nets somebody remembered to list is a name check wearing
    a reachability check's clothes; this asserts that each new node really is inside the
    transitive walk, one net at a time, so a future edit that accidentally isolates one
    of them shows up here rather than in a review."""
    ref, seeds = supervisor
    assert net in graph.net_pins, f"{net} is not a net on this board"
    seen, _trace = reachable(graph, seeds + [net], extra_edges=[(ref, "22", net)])
    assert target in seen, (
        f"an MCU pin wired straight onto {net} did NOT reach {target} -- either that net "
        f"is not actually in the path any more, or the walk has stopped traversing it"
    )
    assert target in TARGETS, f"{target} is not one of the guarded contract nets"


# ------------------------------------------------------------------ the one-way taps (Task 9)
#
# Plan 2026-11-07 Task 9: two buffered taps feed the supervisor MCU, and only it. `STEP_TAP` is
# STEP, which the MCU counts as revolutions (TIM3_ETR on PD2); `ARM_GATE_TAP` is the hardware
# ARM gate's own output, `ARM_GATE_X` = AND(RUN_PERMIT, PARK_N), so the MCU reports `armed`
# from the real gate (plan reading R1). Each tap is one unit of a +3V3 SN74LVC3G34 on the
# sequencer sheet, beside the net it taps, then a 1k series resistor on the supervisor's sheet
# to the MCU pin. What keeps the MCU from back-driving STEP or the ARM gate is the buffer, and
# the walk knows that only because the buffer's symbol pins are typed input and output. The
# controls below put a resistor where the buffer is and watch the walk reach the step path.

TAPS = {"STEP_TAP": "STEP", "ARM_GATE_TAP": "ARM_GATE_X"}


def passive_between(net_a, net_b, ref="R_TAP_STANDIN"):
    """A two-terminal passive part from `net_a` to `net_b`, as `reachable()`'s extra_edges.
    Its pins are typed passive here, before the walk's own setdefault() could type them
    bidirectional, so the model crosses it in both directions as it crosses a real resistor."""
    return [(ref, "1", net_a), (ref, "2", net_b)]


@pytest.mark.parametrize("tap,source,target", [
    ("STEP_TAP", "STEP", "STEP"), ("ARM_GATE_TAP", "ARM_GATE_X", "STEP")])
def test_a_resistor_in_place_of_a_tap_buffer_would_reach_the_step_path(
        graph, supervisor, tap, source, target):
    """NEGATIVE CONTROL for each tap. The supervisor walk does not reach STEP today
    (test_supervisor_cannot_reach_the_step_or_witness_path); with a resistor in the
    buffer's place it must, or the walk is not measuring the tap at all. ARM_GATE_X reaches
    STEP through ARM -> GATED_STEP, so a back-driven gate tap is a step-path defect too."""
    _ref, seeds = supervisor
    assert tap in graph.net_pins and source in graph.net_pins, (tap, source)
    standin = f"R_TAP_STANDIN_{tap}"
    graph.pin_type.update({(standin, "1"): "passive", (standin, "2"): "passive"})
    try:
        seen, _ = reachable(graph, seeds)
        assert target not in seen, f"{target} is reached with the buffer in place"
        seen, trace = reachable(graph, seeds,
                                extra_edges=passive_between(tap, source, ref=standin))
        assert target in seen, (
            f"a resistor from {tap} to {source} did NOT let the supervisor reach {target} -- "
            f"the walk is not crossing the tap, so its one-wayness is untested"
        )
    finally:
        for key in [k for k in graph.pin_type if k[0] == standin]:
            del graph.pin_type[key]
        for key in [k for k in graph.pin_unit if k[0] == standin]:
            del graph.pin_unit[key]


def _net_parts(graph, net):
    return sorted({r for r, _p in graph.net_pins[net]})


def test_each_tap_is_driven_by_one_buffer_output_and_read_only_by_the_mcu(graph, supervisor):
    """Each tap net: one driver, the buffer's OUTPUT pin (typed output, never bidirectional);
    one reader, a series resistor whose other end is `<tap>_MCU`, which carries nothing but
    that resistor and one MCU pin. The buffer's input on the tapped net is typed input."""
    mcu, _seeds = supervisor
    for tap, source in TAPS.items():
        pins = graph.net_pins[tap]
        drivers = [(r, p) for r, p in pins if graph.pin_type[(r, p)] in _DRIVER_TYPES]
        assert len(drivers) == 1, (tap, drivers)
        (buf, out_pin), = drivers
        assert graph.pin_type[(buf, out_pin)] == "output", (tap, graph.pin_type[(buf, out_pin)])
        assert graph.lib_id[buf] == "74xGxx:74LVC3G34", (tap, graph.lib_id[buf])
        unit = graph.pin_unit[(buf, out_pin)]
        unit_pins = [p for p in graph.comp_pins[buf] if graph.pin_unit[(buf, p)] == unit]
        assert sorted(graph.pin_type[(buf, p)] for p in unit_pins) == ["input", "output"]
        (in_pin,) = [p for p in unit_pins if p != out_pin]
        assert graph.pin_net[(buf, in_pin)] == source, (tap, graph.pin_net[(buf, in_pin)])
        readers = [(r, p) for r, p in pins if (r, p) != (buf, out_pin)]
        assert len(readers) == 1 and graph.lib_id[readers[0][0]] == "Device:R", (tap, readers)
        res = readers[0][0]
        assert {graph.pin_net[(res, p)] for p in graph.comp_pins[res]} == {tap, f"{tap}_MCU"}
        assert _net_parts(graph, f"{tap}_MCU") == sorted([res, mcu]), (
            f"{tap}_MCU is read by something other than the MCU: "
            f"{_net_parts(graph, f'{tap}_MCU')}")


# --------------------------------------------------- the isolated status link (Task 10)
#
# Plan 2026-11-07 Task 10: a one-way UART from the MCU (STATUS_TX_MCU) through a digital isolator
# (TI ISO7710DWR) to a shielded M8 receptacle. The host's side -- STATUS_VCC_ISO, STATUS_TXD_ISO
# and GND_ISO -- must have no receive path back to any MCU pin (plan, Global Constraints: "no
# receive path"; anti-goal: "no path, electrical or logical, from the host to ARM"). What makes it
# one-way is the isolator, and the walk knows that only because its symbol types IN as input and
# OUT as output. The control puts a resistor where the isolator is and watches the walk get in.

# Every net on the host side of the isolator: J12's three contacts, and since fix round 1
# (ruling F-R20) the isolator's own VCC2 (behind the reverse-cable Schottky) and OUT (behind the
# 1k). GND_ISO is walked like the rest, never treated as a rail: reachable() drops a seed that is
# also a rail, so passing it in `rails` left it unwalked (review 1, M-5a).
STATUS_ISO_NETS = ["STATUS_TXD_ISO", "STATUS_VCC_ISO", "GND_ISO", "STATUS_VCC2_ISO",
                   "STATUS_OUT_ISO"]


def test_nothing_on_the_status_connector_reaches_the_mcu(graph, supervisor):
    assert set(STATUS_ISO_NETS) <= set(graph.net_pins), "the status link is not on the board"
    seen, trace = reachable(graph, STATUS_ISO_NETS)
    hits = sorted(seen & set(supervisor[1]))
    assert not hits, (
        f"the status connector reaches MCU net(s) {hits}:\n"
        + "\n\n".join(format_path(trace, h) for h in hits)
    )
    # what it does reach is the host side and nothing else: the isolator is not crossed backwards
    assert seen == set(STATUS_ISO_NETS), sorted(seen)


def _with_standin(graph, ref, net_a, net_b, check):
    graph.pin_type.update({(ref, "1"): "passive", (ref, "2"): "passive"})
    try:
        seen, _ = reachable(graph, STATUS_ISO_NETS,
                            extra_edges=passive_between(net_a, net_b, ref=ref))
        check(seen)
    finally:
        for key in [k for k in graph.pin_type if k[0] == ref]:
            del graph.pin_type[key]
        for key in [k for k in graph.pin_unit if k[0] == ref]:
            del graph.pin_unit[key]


def test_a_resistor_in_place_of_the_isolator_would_give_the_host_a_receive_path(graph, supervisor):
    """NEGATIVE CONTROL: with a two-terminal passive from STATUS_OUT_ISO to STATUS_TX_MCU (an
    isolator that conducted both ways) the walk from the connector must reach the MCU pin."""
    def check(seen):
        assert "STATUS_TX_MCU" in seen and "STATUS_TX_MCU" in supervisor[1]
    _with_standin(graph, "R_ISOLATOR_STANDIN", "STATUS_OUT_ISO", "STATUS_TX_MCU", check)


def test_a_resistor_from_gnd_iso_to_an_mcu_net_is_seen(graph, supervisor):
    """NEGATIVE CONTROL (review 1, mutant M10): a resistor from GND_ISO to ABD_OUT_MCU passed
    this file's test while GND_ISO was a rail. Walked as a seed, the walk must reach the pin."""
    def check(seen):
        assert "ABD_OUT_MCU" in seen and "ABD_OUT_MCU" in supervisor[1]
    _with_standin(graph, "R_GND_ISO_MUTANT", "GND_ISO", "ABD_OUT_MCU", check)


def test_name_membership_alone_does_not_catch_the_historical_defect(graph, supervisor):
    """The check that DID let the defect through, run against the defect, so the record
    shows why the reachability check had to replace it.

    Reconstructs the Task 9 topology exactly: MCU pin PB10 on `DOSE_PULSE_MCU`, two
    inverter stages to `DOSE_PULSE`, which the mux selects onto `WITNESS_OUT` whenever
    ARM is asserted. Net-name membership -- "is any MCU pin labelled STEP, DIR or
    WITNESS_OUT?" -- reports the board clean. Reachability does not.
    """
    ref, seeds = supervisor
    inv = "U_HISTORICAL_74HCT04"
    edges = [
        (ref, "22", "DOSE_PULSE_MCU"),
        (inv, "11", "DOSE_PULSE_MCU"), (inv, "10", "DOSE_PULSE_MID"),
        (inv, "13", "DOSE_PULSE_MID"), (inv, "12", "DOSE_PULSE"),
    ]
    # The historical package is a stand-in, so give it the same shape the real one has:
    # a passive-free part whose pins are inputs and outputs, unit-paired.
    graph.pin_type.update({(inv, "11"): "input", (inv, "10"): "output",
                           (inv, "13"): "input", (inv, "12"): "output"})
    graph.pin_unit.update({(inv, "11"): "5", (inv, "10"): "5",
                           (inv, "13"): "6", (inv, "12"): "6"})
    graph.comp_pins[inv] = ["11", "10", "13", "12"]
    try:
        mcu_labels = {graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]}
        mcu_labels.add("DOSE_PULSE_MCU")
        name_check_says = sorted(set(TARGETS) & mcu_labels)
        assert not name_check_says, (
            "setup error: the name check was supposed to pass on the historical defect"
        )

        seen, trace = reachable(graph, seeds + ["DOSE_PULSE_MCU"], extra_edges=edges)
        assert "DOSE_PULSE" in seen and "WITNESS_OUT" in seen, (
            "reachability did not catch the historical defect -- this test is the reason "
            "the name check was replaced, and it has stopped demonstrating that:\n"
            + format_path(trace, "DOSE_PULSE")
        )
    finally:
        for key in list(graph.pin_type):
            if key[0] == inv:
                del graph.pin_type[key]
        for key in list(graph.pin_unit):
            if key[0] == inv:
                del graph.pin_unit[key]
        graph.comp_pins.pop(inv, None)


def test_no_two_components_share_a_pin_coordinate():
    """Connectivity here is by coordinate, so two DIFFERENT components' pins landing on
    one point merge two nets silently. It has happened twice on this project (the level
    shifter's decoupling cap onto a pull-down, and four gates of one package placed at
    one origin) and ERC caught it both times -- but ERC catches it as a confusing
    pin_to_pin error, and this reports the coordinate.

    Pins of the SAME component may legitimately coincide: the stock
    Transistor_FET:Si7141DP symbol (the power path's three PowerPAK P-FETs since Step 9g;
    the IRF7404 symbol before it did the same) draws its three source pins on one point, by
    design. (Until Step 9e the example was the USB-C sink's VBUS and GND pairs; that
    connector is gone.)

    SO THIS SCAN DOES NOT COVER THE HISTORICAL "four gates of one package at one origin"
    BUG -- those pins share a refdes, and excluding same-refdes collisions is what lets
    the SO-8 FET symbol through. That case is covered only by `kicad-cli sch erc`, which
    reports it as a pile of pin_to_pin "Output and Output are connected" violations.
    Stated here because the docstring names the bug and a reader could otherwise take
    this test to be the thing that catches it.
    """
    offenders = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        text = path.read_text()
        points = defaultdict(list)
        for block in _symbol_blocks(text):
            lib_id = re.search(r'\(lib_id "([^"]+)"\)', block).group(1)
            at = re.search(r"\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block)
            x, y = float(at.group(1)), float(at.group(2))
            unit = re.search(r"\(unit (\d+)\)", block).group(1)
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            lib, sym = lib_id.split(":", 1)
            geom = unit_pins(extract_symbol(lib, sym), sym, int(unit))
            for num in re.findall(r'\n\t\t\(pin "([^"]+)"', block):
                if num not in geom:
                    continue
                px, py = pin_pos(x, y, geom[num])
                points[(round(px, 3), round(py, 3))].append(f"{ref}.{num}")
        for point, refs in points.items():
            if len({r.split(".")[0] for r in refs}) > 1:
                offenders[f"{path.name} {point}"] = refs
    assert not offenders, f"two components' pins on one coordinate: {offenders}"


def test_every_global_label_and_no_connect_sits_on_a_real_pin():
    """A label placed anywhere but on a pin connects nothing, and a no_connect placed
    anywhere but on a pin marks nothing -- both are silent in ERC and in the netlist."""
    orphans = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        text = path.read_text()
        pins = set()
        for block in _symbol_blocks(text):
            lib_id = re.search(r'\(lib_id "([^"]+)"\)', block).group(1)
            at = re.search(r"\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block)
            x, y = float(at.group(1)), float(at.group(2))
            unit = re.search(r"\(unit (\d+)\)", block).group(1)
            lib, sym = lib_id.split(":", 1)
            geom = unit_pins(extract_symbol(lib, sym), sym, int(unit))
            for num in re.findall(r'\n\t\t\(pin "([^"]+)"', block):
                if num in geom:
                    px, py = pin_pos(x, y, geom[num])
                    pins.add((round(px, 3), round(py, 3)))
        bad = []
        for m in re.finditer(
            r'\(global_label "([^"]+)"\n\t\t\(shape \w+\)\n\t\t\(at ([-\d.]+) ([-\d.]+)', text
        ):
            pt = (round(float(m.group(2)), 3), round(float(m.group(3)), 3))
            if pt not in pins:
                bad.append(f"label {m.group(1)} at {pt}")
        for m in re.finditer(r"\(no_connect\n\t\t\(at ([-\d.]+) ([-\d.]+)\)", text):
            pt = (round(float(m.group(1)), 3), round(float(m.group(2)), 3))
            if pt not in pins:
                bad.append(f"no_connect at {pt}")
        if bad:
            orphans[path.name] = bad
    assert not orphans, f"labels/no-connects not on any pin: {orphans}"


def test_no_net_has_only_one_pin(graph):
    """`kicad-cli sch erc` on this project has "Global label only appears once in the
    schematic" in its IGNORED list, so a net with exactly one pin on it -- a typo in a
    label, a producer that was removed, a consumer that was never placed -- passes ERC
    silently. This is the check that does not."""
    singles = {net: pins[0] for net, pins in graph.net_pins.items() if len(pins) == 1}
    assert not singles, (
        f"nets with exactly one pin -- each is a signal that goes nowhere: {singles}"
    )


def test_the_witness_chain_carries_no_supervisor_net(graph):
    """The sheet-level guards in both generators expressed as one project-wide check:
    no net whose name ends in `_MCU` may touch any component that also touches a net in
    the DOSE_PULSE generation chain. Cheaper than the reachability walk, narrower, and
    it fails with a name a reader can act on."""
    # FIX ROUND 2 of Task 9c: `STALL_CLR`/`STALL_R_N` are renamed `RUN_PERMIT_N`(gone, the
    # NOR makes RUN_PERMIT in one gate)/`RUN_PERMIT`, and the index park adds
    # PANEL_CLEAR/PARK/PARK_N/PARK_R_N/HOMED_N/HOMED_OR_PARK. Listed explicitly, as the
    # docstring says, so that renaming a net empties this set loudly rather than quietly --
    # which is exactly what this round's rename did.
    chain = {"ENCODER_A", "ENCODER_B", "ENCODER_Z", "ENC_XOR", "ENC_REF", "ENC_DIFF",
             "MOVED_N", "IDX_TICK", "IDX_TICK_N", "IDX_ACK_N", "IDX_FRESH", "RUN_PERMIT",
             "PANEL_CLEAR", "PARK_R_N", "PARK", "PARK_N", "HOMED_N", "HOMED_OR_PARK",
             "STALL", "STALL_N", "WD_CARRY_N", "WD_TRIP_N", "WD_HI_Q3", "DA_N",
             "DOSE_PULSE_RESET_N", "DOSE_PULSE"}
    missing = chain - set(graph.net_pins)
    assert not missing, (
        f"{sorted(missing)} do not exist in the schematic -- this test names the witness "
        f"chain explicitly so that renaming a net cannot silently empty it"
    )
    offenders = {}
    for ref, pins in graph.comp_pins.items():
        nets = {graph.pin_net[(ref, p)] for p in pins}
        if nets & chain:
            mcu = sorted(n for n in nets if n.endswith("_MCU"))
            if mcu:
                offenders[ref] = mcu
    assert not offenders, (
        f"supervisor nets on a component in the DOSE_PULSE chain: {offenders}"
    )


def test_no_two_sheets_use_the_same_reference_designator():
    """Every sheet generator seeds its own `ref_start` from `find_max_refs()` on the
    sheets generated BEFORE it, so the numbering is only unique if the sheets are
    regenerated in order after any sheet grows. Nothing checked that until fix round 3
    of task 9c, when the witness stage grew by four packages, the sequencer's `U`
    counter ran from 37 to 41, and U38-U40 collided with three real parts on
    drive.kicad_sch -- two different components sharing one reference designator on one
    board, which `build_graph()` above then silently MERGED into single components with
    pins on both sheets' nets. ERC did not see it (each sheet is internally consistent),
    the reachability walk did not see it, and the only reason it surfaced at all is that
    a behavioural test started reading nets from the wrong sheet.

    `#PWR` symbols are excluded: they are per-sheet power-flag pseudo-components and
    KiCad numbers them independently on every sheet by design."""
    owners = defaultdict(set)
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        text = path.read_text()
        for block in _symbol_blocks(text):
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            if ref.startswith("#"):
                continue
            owners[ref].add(path.name)
    clashes = {ref: sorted(sheets) for ref, sheets in owners.items() if len(sheets) > 1}
    assert not clashes, (
        f"these reference designators name a different physical part on more than one "
        f"sheet: {clashes}. Re-run the generators in build order "
        f"(power, interface, sequencer, drive, sensors) -- each seeds its numbering from "
        f"the ones before it"
    )
