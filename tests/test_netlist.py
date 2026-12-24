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
  * A DISCRETE TRANSISTOR is recognised by its pins' library electrical types, never by a
    name (`check_juicer_netlist.is_controlled_channel`): no driving pin, an `input` control
    pin (gate or base) and at least two passive pins (drain and source, collector and
    emitter). Its channel conducts, so the walk crosses between the channel pins in either
    direction, as it would a passive part (Step 9g: the power-path FETs' symbol types the
    gate an input, and without this `VCELL` silently left the walk). AND the walk crosses
    from the control pin into the channel: a supervisor pin on a FET's gate moves whatever
    net its drain is on, which is a path to that net whether the FET pulls it down (N-FET)
    or drives it HIGH (a P-FET from a rail, Q3's shape). That second edge was missing until
    Task 10 fix round 1 (review 1, I-2, 2026-12-08), though docs/verifying-the-witness.md row 2
    named exactly this case; `test_the_walk_crosses_a_transistor_from_its_control_pin` and
    the FET forges below are its controls. Both rules only add edges, so they cannot hide a
    path.
  * Traversal is CUT at the power rails, and at `ARM_SW` and `CFG_PULSE_MCU`. Those two
    are where the supervisor's authority legitimately ends: it may request arming
    (Sec.4.3, "can only ever subtract") and it may drive the configuration announcement
    onto the line while DISARMED (Sec.2.2.1). Everything past those cuts is the hardware's
    own.

The model is deliberately NOT symmetric through active devices. Walking backwards from a
gate's output to its own inputs would model something a CMOS output stage cannot do (it
connects to the rails, not to its own gate inputs), and it would condemn the supervisor
merely for READING `PRESET_DATA` -- which is a 74HC165 output it is supposed to read.

A SECOND READING (main plan Task 10). The last section of this file reads the committed
`hardware/juicer/juicer.net`, KiCad's own export, through `check_juicer_netlist.parse_netlist`.
The walk is one function, `check_juicer_netlist.walk`, shared by both readings. The section
opens by holding the two readings equal, pin by pin: every pin on the same net in both. The netlist cannot see
parts marked `on_board no` (the packs and their feedthroughs), so those stay with this reading.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

GEN = REPO_ROOT / "hardware" / "gen"
if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

from kicad_sch import extract_symbol, pin_pos, unit_pins  # noqa: E402
# The device model the walk applies lives with the exported-netlist parser, so this file's walk
# over the sheets and the netlist's walk (`Netlist.signal_reachable_from`) are one function.
from hardware.gen.check_juicer_netlist import (  # noqa: E402
    DRIVER_TYPES as _DRIVER_TYPES, is_controlled_channel, parse_netlist, walk)

SHEETS = REPO_ROOT / "hardware" / "juicer" / "sheets"

# The three targets the supervisor must not be able to command, plus the one it must not
# be able to report on. Spec Sec.4.2 (no path to generate a step pulse) and Sec.4.3 (nor
# to forge a dose on the witness line).
TARGETS = ("STEP", "DIR", "DOSE_PULSE", "WITNESS_OUT")

# Cuts. Power rails first: every device on the board shares them, so a walk that crossed
# them would reach everything and prove nothing.
# CHASSIS too (Step 9e fix round 1, review 1 M-6; ruling R-L57). It is the enclosure, bonded
# to 0 V at one point and reached at RF through the four battery-entry feedthrough capacitors.
# Those are passive, so the walk treats them as conducting though they block DC; uncut, it ran
# from the supervisor's pack taps (PA1/PA7) through R1/R2, the fuse and a feedthrough onto
# CHASSIS, then across J4 (a BNC's shield and centre as one part) into the reward input -- a
# model artefact through the shield, not a signal path. Step 9o removed J4 (the links are
# fiber), so that route is gone; CHASSIS stays cut because it is still a model artefact. Cutting CHASSIS rather than PACK_A/PACK_B keeps the pack nodes,
# VCELL, PWR_SW, the ideal-diode gates and the EXT nets inside the walk, so a future tap onto
# a pack net stays visible.
RAILS = frozenset({"GND", "+5V", "+3V3", "+5V_ABD", "VBAT", "CHASSIS"})
# Then the two signals the supervisor is SUPPOSED to drive, cut at the point where its
# authority ends rather than pretended away.
CUTS = frozenset({"ARM_SW", "CFG_PULSE_MCU"})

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

    seeds = [n for n in seed_nets if n not in cuts and n not in rails]
    return walk(seeds, set(cuts) | set(rails), net_pins, pin_net, comp_pins, g.pin_type,
                g.pin_unit)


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
                     "REQUEST_TAP_MCU", "REQUEST_TAP",
                     # Task 10: the status TX, and since Step 9o its fiber transmitter: the
                     # inverter (input pin to output pin), Q202 (gate to channel) and the LED
                     # (U207, passive) -- and the tube-reset input is read.
                     "STATUS_TX_MCU", "STAT_TX_ON", "STAT_LED_K", "STAT_LED_A", "TUBE_RESET_N",
                     # Step 9j: the bench timing pin, through its 1k to the test point.
                     "TP_BENCH_MCU", "TP_BENCH",
                     # Step 9t fix round 5: the motor cut-off, Q203 from VREF to GND.
                     "MOTOR_CUT_MCU", "VREF"):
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
    # Step 9n Part 1b -- GL. Every one reaches the index latch's D and so the fall. A
    # supervisor pin able to hold `L_N_D` or `HONOUR_EN` HIGH would quietly reopen the
    # sub-count residual GL closes, and one on `L_RC` would do it through the RC's resistor.
    # Five of them (`L_RC`, `L_D`, `L_N_D`, `V_GE_192_G`, `V_LT_OR_L`) are driven on the
    # INTERFACE sheet, by U7's spare units, like `ENC_Z_N`.
    ("L_R_N", "DOSE_PULSE"), ("L_F_N", "DOSE_PULSE"), ("L_N", "DOSE_PULSE"),
    ("L_RC", "DOSE_PULSE"), ("L_D", "DOSE_PULSE"), ("L_N_D", "DOSE_PULSE"),
    ("V_GE_192_G", "DOSE_PULSE"), ("HONOUR_EN", "DOSE_PULSE"), ("V_LT_OR_L", "DOSE_PULSE"),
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
# ARM gate's own output, `ARM_GATE_X` = AND(RUN_PERMIT, PARK_N, STALL_N) (STALL_N since Step 9p),
# so the MCU reports `armed`
# from the real gate (plan reading R1). Each tap is one unit of a +3V3 SN74LVC3G34 on the
# sequencer sheet, beside the net it taps, then a 1k series resistor on the supervisor's sheet
# to the MCU pin. What keeps the MCU from back-driving STEP or the ARM gate is the buffer, and
# the walk knows that only because the buffer's symbol pins are typed input and output. The
# controls below put a resistor where the buffer is and watch the walk reach the step path.

TAPS = {"STEP_TAP": "STEP", "ARM_GATE_TAP": "ARM_GATE_X", "REQUEST_TAP": "REWARD_IN"}


def passive_between(net_a, net_b, ref="R_TAP_STANDIN"):
    """A two-terminal passive part from `net_a` to `net_b`, as `reachable()`'s extra_edges.
    Its pins are typed passive here, before the walk's own setdefault() could type them
    bidirectional, so the model crosses it in both directions as it crosses a real resistor."""
    return [(ref, "1", net_a), (ref, "2", net_b)]


@pytest.mark.parametrize("tap,source,target", [
    ("STEP_TAP", "STEP", "STEP"), ("ARM_GATE_TAP", "ARM_GATE_X", "STEP"),
    ("REQUEST_TAP", "REWARD_IN", "REWARD_IN")])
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


# --------------------------------------------------- the status link (Task 10; fiber since Step 9o)
#
# Plan 2026-11-07 Task 10: a one-way UART from the MCU (STATUS_TX_MCU) to the host, with no receive
# path back (plan, Global Constraints: "no receive path"; anti-goal: "no path, electrical or
# logical, from the host to ARM"). Until Step 9o a digital isolator (ISO7710) made it one-way and
# this walk knew that only from the isolator's pin types. Since Step 9o the line leaves as light from
# an LED (U207, HFBR-1414TZ): the box has no part that can receive on that fiber, so one-way is a
# property of the parts, and the walk checks the electrical side of it: from the transmitter's own
# nets, nothing reaches an MCU pin. The controls put a conducting part where the LED switch is.
STATUS_LINK_NETS = ["STAT_LED_A", "STAT_LED_K"]


def test_nothing_on_the_status_transmitter_reaches_the_mcu(graph, supervisor):
    assert set(STATUS_LINK_NETS) <= set(graph.net_pins), "the status link is not on the board"
    seen, trace = reachable(graph, STATUS_LINK_NETS)
    hits = sorted(seen & set(supervisor[1]))
    assert not hits, (
        f"the status transmitter reaches MCU net(s) {hits}:\n"
        + "\n\n".join(format_path(trace, h) for h in hits)
    )
    # what it does reach is its own two nets: Q202 is not crossed from its drain to its gate
    assert seen == set(STATUS_LINK_NETS), sorted(seen)


def test_the_box_has_one_fiber_receiver_and_it_is_the_reward_input(graph):
    """The other half of one-way: the only part on the board that can turn light into a signal
    is the reward receiver, and its output is REWARD_IN_RAW -- nothing that the supervisor's
    status line shares. A second HFBR-2412TZ (a 'status back-channel') fails here."""
    rx = sorted(r for r, lib in graph.lib_id.items() if lib == "wl-juicer:HFBR-2412TZ")
    assert len(rx) == 1, rx
    assert {graph.pin_net[(rx[0], p)] for p in graph.comp_pins[rx[0]]} == {"+5V", "GND", "REWARD_IN_RAW"}


def _with_standin(graph, ref, net_a, net_b, check):
    graph.pin_type.update({(ref, "1"): "passive", (ref, "2"): "passive"})
    try:
        seen, _ = reachable(graph, STATUS_LINK_NETS,
                            extra_edges=passive_between(net_a, net_b, ref=ref))
        check(seen)
    finally:
        for key in [k for k in graph.pin_type if k[0] == ref]:
            del graph.pin_type[key]
        for key in [k for k in graph.pin_unit if k[0] == ref]:
            del graph.pin_unit[key]


def test_a_resistor_in_place_of_the_led_switch_would_give_the_link_a_path_back(graph, supervisor):
    """NEGATIVE CONTROL (the isolator control's successor): a two-terminal passive from
    STAT_LED_K to STATUS_TX_MCU (a switch that conducted both ways, or a bodge across it) must
    let the walk from the transmitter reach the MCU pin."""
    def check(seen):
        assert "STATUS_TX_MCU" in seen and "STATUS_TX_MCU" in supervisor[1]
    _with_standin(graph, "R_SWITCH_STANDIN", "STAT_LED_K", "STATUS_TX_MCU", check)


def test_a_resistor_from_the_led_to_an_mcu_net_is_seen(graph, supervisor):
    """NEGATIVE CONTROL (review 1, mutant M10's successor): a resistor from STAT_LED_A to
    ABD_OUT_MCU must be reached."""
    def check(seen):
        assert "ABD_OUT_MCU" in seen and "ABD_OUT_MCU" in supervisor[1]
    _with_standin(graph, "R_LED_MUTANT", "STAT_LED_A", "ABD_OUT_MCU", check)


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


# ============================================ the exported netlist's contract (main plan Task 10)
#
# Everything above reads the sheets. What follows reads `hardware/juicer/juicer.net`, the file
# `kicad-cli sch export netlist` wrote from them: KiCad's connectivity, not this file's
# reconstruction of it. Two readings of one board are only worth having if something holds them
# to the same answer, so the first test here does, and every later test then states a number the
# design documents give -- never one read back from the netlist it checks.
#
# Regenerate after any sheet changes (the agreement test fails until you do); the sed only makes
# KiCad's absolute `(source ...)` path repo-relative, so the committed file names no checkout:
#   kicad-cli sch export netlist --output hardware/juicer/juicer.net hardware/juicer/juicer.kicad_sch
#   sed -i '' -E '4s#\(source "[^"]*/(hardware/juicer/juicer\.kicad_sch)"\)#(source "\1")#' \
#       hardware/juicer/juicer.net

from link_designators import ref as link_ref  # noqa: E402  (hardware/gen is on sys.path above)
import fiber_links  # noqa: E402

NETLIST = REPO_ROOT / "hardware" / "juicer" / "juicer.net"
UNCONNECTED = "unconnected-("   # KiCad's own name for a pin left unconnected on purpose

# The contract nets, each cited to a document that says it is one. Written out, not computed:
# the generators' own declarations are checked AGAINST this set below, so a generator that
# drops a contract net fails here rather than redefining it.
CONTRACT = {
    # the main plan's Net-naming table (docs/superpowers/plans/2026-09-12-wl-juicer.md, the
    # table under "Cross-sheet consistency is asserted in Task 10"): its 23 original rows
    "VBAT", "+5V", "+3V3", "GND", "CHASSIS", "+5V_ABD", "VBAT_SENSE",
    "REWARD_IN", "WITNESS_OUT", "DOSE_PULSE", "CFG_PULSE",
    "ARM", "ARM_SW", "QUIET", "QUIET_SW", "DOSE_ACTIVE", "STEP", "DIR",
    "PRESET_CLK", "PRESET_DATA", "PRESET_LOAD",
    "QUEUE_OVERFLOW", "QUEUE_OVERFLOW_CLR_N",
    # the same table's "Supervisor taps" row: "24th and 25th added 2026-12-06 by the firmware
    # plan's Task 9"
    "STEP_TAP", "ARM_GATE_TAP",
    # Step 9t fix round 3 (ruling R-L113): REWARD_IN's tap, for the MCU's count of requests
    "REQUEST_TAP",
    # Step 9t fix round 5: the motor cut-off, PB5 to the drive sheet's Q203 (owner, 2026-12-24)
    "MOTOR_CUT_MCU",
    # Contract status from the GENERATORS, not from a ruling. Step 9e put HOLD in
    # gen_juicer_sequencer.CONTRACT_NETS and PACK_A/B_SENSE in gen_juicer_power.CONTRACT_NETS;
    # the only other document that counts them is the firmware plan's count note (plan
    # 2026-11-07, "15 since Step 9e's HOLD", "12 since Step 9e's pack taps"). Ruling R-L55
    # decides the circuits behind them -- (a) the 50 % hold, (b) per-pack sense -- but names
    # neither net and makes neither a contract net. The main plan's table gained them at
    # Task 10 fix round 1 (its "26th to 28th" note), recording what the generators had done.
    "HOLD", "PACK_A_SENSE", "PACK_B_SENSE",
    # Step 9t fix round 2 (ruling R-L111): the request hold-off crosses to U8's spare section, which
    # is on the interface sheet, and comes back
    "REQ_BUSY_N", "ARM_NO_REQ",
}

# The brief's cut, as the brief writes it -- held equal to this file's RAILS | CUTS below, so the
# walk over the sheets and the walk over the netlist cannot be cut in different places.
CUT = {
    "GND", "+5V", "+3V3", "+5V_ABD", "VBAT", "CHASSIS",
    "ARM_SW",          # the inhibit-only select, spec 4.3 "can only ever subtract"
    "CFG_PULSE_MCU",   # the DISARMED-state mux input, spec 2.2.1's announcement
}
FORBIDDEN = {"STEP", "DIR", "DOSE_PULSE", "WITNESS_OUT"}


@pytest.fixture(scope="module")
def net():
    return parse_netlist(NETLIST)


def _named(nets):
    return {n for n in nets if not n.startswith(UNCONNECTED)}


def _sheet_symbols():
    """ref -> (Value, on the board?), read from the sheets themselves."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            if not ref.startswith("#"):
                value = re.search(r'\(property "Value" "([^"]*)"', block).group(1)
                out[ref] = (value, "\t\t(on_board no)\n" not in block)
    return out


def _off_board():
    return {r: v for r, (v, on) in _sheet_symbols().items() if not on}


def _without(g, refs):
    """A copy of `g` with `refs` removed, and any net left with no pin dropped."""
    h = Graph()
    for (ref, pin), net_name in g.pin_net.items():
        if ref not in refs:
            h.add(ref, pin, g.pin_unit[(ref, pin)], g.pin_type[(ref, pin)], net_name,
                  g.lib_id[ref])
    return h


def _ohms(value):
    """'3.6k 1%' -> 3600.0, '100 1%' -> 100.0, '1M' -> 1e6. The first word is the value."""
    m = re.fullmatch(r"([\d.]+)([kMR]?)", value.split()[0])
    assert m, f"not a resistance: {value!r}"
    return float(m.group(1)) * {"": 1, "R": 1, "k": 1e3, "M": 1e6}[m.group(2)]


def test_the_netlist_parser_actually_parsed_something(net):
    """wl-shook's lessons open with a netlist regex that matched 0 nets in a file containing
    89, and reported success. Assert the floor, on named nets: KiCad's `unconnected-(...)`
    nets are one per spare pin and would hold the floor up on their own."""
    assert len(_named(net.nets)) > 40, len(_named(net.nets))
    assert len(net.components()) > 40, len(net.components())


def test_the_off_board_parts_are_the_packs_feedthroughs_and_panel_switches():
    """`kicad-cli sch export netlist` leaves out every symbol marked `on_board no`, so the
    netlist cannot see them and the agreement test below has to set them aside. They are
    exactly the two NP-F packs and the four battery-entry feedthrough capacitors, one per
    pack conductor, and since Task 12 fix round 1 the panel switches SW1, SW8 and SW9 (and SW10,
    across SW9, since Step 9v), whose leads land on J13 and J14 (spec Sec.7.3: "Two NP-F L-series 2S packs"; "Each pack conductor enters
    through its own feedthrough capacitor ... CTS Tusonix 4400-093LF"). An eleventh part marked
    off the board would vanish from the netlist checks; this names it. Only those spec facts
    are asserted -- the part-number prefixes and the counts -- not the sheets' full Value
    strings, which would be the artifact checking itself."""
    values = list(_off_board().values())
    assert len(values) == 10, values
    assert sum("panel" in v for v in values) == 4, values
    assert sum(v.startswith("4400-093LF") for v in values) == 4, values
    assert sum(v.startswith("NP-F") for v in values) == 2, values


def assert_netlist_is_schematic(n, graph):
    """The netlist `n` and `build_graph()` are two readings of one board; on the parts that
    are on the board they must agree pin by pin -- every (refdes, pin) on the same net in
    both, and no pin in one that the other lacks -- on every part's value, and on what the
    walk reaches from every part. Comparing pins, not each net's set of parts, is what sees a
    reversed polarized part: D2 flipped keeps PACK_A's and GND's part sets, and puts both of
    its pins on the other net (Task 10 review 1, I-1)."""
    board = _without(graph, set(_off_board()))
    sheet_pins = {k: v for k, v in board.pin_net.items() if not k[0].startswith("#")}
    export_pins = {k: v for k, v in n.pin_nets().items() if not v.startswith(UNCONNECTED)}
    only_export = sorted(set(export_pins) - set(sheet_pins))
    only_sheet = sorted(set(sheet_pins) - set(export_pins))
    assert not (only_export or only_sheet), (
        f"pins only in juicer.net: {only_export[:20]}; only in the sheets: {only_sheet[:20]}")
    moved = {f"{r}.{p}": (export_pins[(r, p)], sheet_pins[(r, p)])
             for (r, p) in sorted(sheet_pins) if export_pins[(r, p)] != sheet_pins[(r, p)]}
    assert not moved, f"pins on different nets (juicer.net, sheets): {moved}"
    on_board = {r: v for r, (v, on) in _sheet_symbols().items() if on}
    assert dict(n.components()) == on_board
    # Both walks are stopped at exactly the welfare tests' stop set, RAILS | CUTS (which
    # test_the_brief_cut_is_this_files_cut holds equal to the brief's CUT), so narrowing one
    # of them cannot leave this comparison checking a different walk.
    walked = set()
    for ref in sorted(r for r in board.comp_pins if not r.startswith("#")):
        seeds = {board.pin_net[(ref, p)] for p in board.comp_pins[ref]}
        sheet_reach, _ = reachable(board, sorted(seeds), cuts=CUTS, rails=RAILS)
        export_reach = _named(n.signal_reachable_from(ref, RAILS | CUTS))
        assert export_reach == sheet_reach, (ref, sorted(export_reach ^ sheet_reach))
        walked.add(ref)
    # every part with a connected pin was walked both ways (the heatsinks have none)
    assert walked == {r for r, _v in n.components() if _named(n.nets_on_component(r))}


def test_the_exported_netlist_is_the_schematic(net, graph):
    """A stale `juicer.net` (a sheet regenerated, the netlist not re-exported) fails here, and
    so does a parser that has drifted from KiCad's format -- the case the plan names: "two
    netlist parsers that disagree is a defect neither can detect". See
    `assert_netlist_is_schematic` for what "agree" means."""
    assert_netlist_is_schematic(net, graph)


def test_the_agreement_test_sees_a_reversed_diode(tmp_path, net, graph):
    """NEGATIVE CONTROL (Task 10 review 1, I-1): D2, the MBRS540T3G across PACK_A and GND,
    reversed in a copy of juicer.net. Every net keeps the same parts, so a per-net part
    comparison passes it -- the first assertion shows that -- and a reversed D2 is a dead
    short across a seated pack. The pin-level comparison must refuse it."""
    d2 = mutated(tmp_path, ("D2", "1", "GND"), ("D2", "2", "PACK_A"))
    for n in ("PACK_A", "GND"):
        assert d2.components_on_net(n) == net.components_on_net(n)
    with pytest.raises(AssertionError, match="pins on different nets"):
        assert_netlist_is_schematic(d2, graph)


def test_contract_nets_are_exactly_thirty_two(net):
    """The main plan's table: 23 as written, the two supervisor taps (firmware plan Task 9),
    the three Step 9e generator declarations its fix-round-1 note records, and Step 9t's four (see CONTRACT
    for each one's source). The count is the union verified against the generators, not a
    number to keep."""
    assert len(CONTRACT) == 32
    assert CONTRACT <= net.nets, sorted(CONTRACT - net.nets)


def test_the_contract_is_what_the_five_generators_declare():
    """Each sheet generator declares the contract nets it produces or consumes, and its
    self_check() holds its own sheet to them. Their union must be this file's CONTRACT: a
    generator that stops declaring a net (and so stops checking it) fails here."""
    import gen_juicer_drive, gen_juicer_interface, gen_juicer_power  # noqa: E401
    import gen_juicer_sensors, gen_juicer_sequencer  # noqa: E401
    union = set().union(*(m.CONTRACT_NETS for m in (
        gen_juicer_power, gen_juicer_interface, gen_juicer_sequencer, gen_juicer_drive,
        gen_juicer_sensors)))
    assert union == CONTRACT, (sorted(union - CONTRACT), sorted(CONTRACT - union))


def test_the_brief_cut_is_this_files_cut():
    assert CUT == RAILS | CUTS


def test_supervisor_cannot_reach_step_dir_or_the_armed_witness_source(net):
    """Spec Sec.4.2 and Sec.4.3, on KiCad's connectivity rather than this file's: the
    supervisor reaches none of STEP, DIR, DOSE_PULSE (the mux's armed-state input, and so
    WITNESS_OUT whenever the box is armed) or WITNESS_OUT. Reachability, not membership --
    see this file's docstring for the Task 9 defect membership passed. The non-vacuity half:
    it does reach what it reads and the inhibits it drives (spec Sec.4.3), so an empty walk
    cannot pass."""
    mcu = net.refs_by_value_prefix("STM32G0")
    assert len(mcu) == 1, f"expected exactly one supervisor MCU, found {mcu}"
    reach = net.signal_reachable_from(mcu[0], cut=CUT)
    assert not (FORBIDDEN & reach), \
        f"supervisor reaches {sorted(FORBIDDEN & reach)} -- spec 4.3 forbids it"
    assert {"VBAT_SENSE", "PRESET_DATA", "QUIET_SW", "STEP_TAP_MCU", "STAT_LED_K"} <= reach


# --- negative controls for the netlist walk: each puts a defect into a copy of juicer.net ---

def _node_re(ref, pin):
    return re.compile(r'\t\t\t\(node\n\t\t\t\t\(ref "%s"\)\n\t\t\t\t\(pin "%s"\)\n'
                      r'(?:\t\t\t\t\([^\n]*\n)+\t\t\t\)\n' % (re.escape(ref), re.escape(pin)))


def rewire(text, ref, pin, to_net):
    """Move one pin to `to_net` (made if absent) in a netlist's text -- a schematic edit
    reduced to the file it produces."""
    m = _node_re(ref, pin).search(text)
    assert m, f"{ref}.{pin} is not in the netlist"
    node, text = m.group(0), text[:m.start()] + text[m.end():]
    head = f'\t\t\t(name "{to_net}")\n\t\t\t(class "Default")\n'
    if head in text:
        i = text.index(head) + len(head)
        return text[:i] + node + text[i:]
    i = text.rindex("\t)\n)")
    return text[:i] + f'\t\t(net\n\t\t\t(code "99999")\n{head}{node}\t\t)\n' + text[i:]


def mutated(tmp_path, *edits, values=()):
    """A copy of juicer.net with `edits` ((ref, pin, net), ...) and `values` ((ref, new), ...)."""
    text = NETLIST.read_text()
    for ref, pin, to_net in edits:
        text = rewire(text, ref, pin, to_net)
    for ref, new in values:
        text, n = re.subn(r'(\(ref "%s"\)\n\t\t\t\(value ")[^"]*"' % re.escape(ref),
                          lambda m: m.group(1) + new + '"', text)
        assert n == 1, ref
    path = tmp_path / "mutant.net"
    path.write_text(text)
    return parse_netlist(path)


MCU_SPARE = "22"   # PB10 -- the pin that carried the Task 9 defect, unassigned since

# Task 10 review 1, I-2: a supervisor pin on a transistor's control terminal moves whatever
# net the transistor's channel is on. Each forge moves an existing transistor's gate onto a
# spare MCU pin's net and its drain onto DOSE_PULSE.
FET_FORGES = {
    # an N-FET (Q20, 2N7002; pin 1 G, 3 D, source on GND): the MCU pulls the line LOW
    "N-FET gate, drain on DOSE_PULSE": {("Q20", "1"): "FORGE_IN", ("Q20", "3"): "DOSE_PULSE"},
    # Q3's own shape: a P-FET (AO3401A; pin 1 G, 3 D) whose source is on VBAT. The MCU drives
    # the line HIGH -- a forged dose, not a subtraction.
    "P-FET from VBAT, drain on DOSE_PULSE": {("Q3", "1"): "FORGE_IN", ("Q3", "3"): "DOSE_PULSE"},
}


def _supervisor_reach(n):
    (mcu,) = n.refs_by_value_prefix("STM32G0")
    return n.signal_reachable_from(mcu, cut=CUT)


@pytest.mark.parametrize("name,edits,expect", [
    # The brief's required case, the Task 9 shape: a spare MCU pin into a buffer input whose
    # output drives DOSE_PULSE -- here two spare Schmitt inverters of U7 in series (their inputs
    # are tied to GND today and their outputs unconnected), as the historical two-74HCT04 path.
    ("two-buffer forge into DOSE_PULSE",
     [("U56", MCU_SPARE, "FORGE_IN"), ("U7", "5", "FORGE_IN"), ("U7", "6", "FORGE_MID"),
      ("U7", "9", "FORGE_MID"), ("U7", "8", "DOSE_PULSE")], {"DOSE_PULSE", "WITNESS_OUT"}),
    # one gate: the MCU on an input of the flip-flop unit whose Q is DOSE_PULSE (U33B's ~CLR)
    ("MCU on the DOSE_PULSE flip-flop's clear",
     [("U56", MCU_SPARE, "DOSE_PULSE_RESET_N")], {"DOSE_PULSE", "WITNESS_OUT"}),
    # the brief's direct case
    ("MCU pin on STEP", [("U56", MCU_SPARE, "STEP")], {"STEP"}),
] + [
    # through a transistor, control pin to channel (review 1, I-2)
    (name, [("U56", MCU_SPARE, "FORGE_IN")] + [(r, p, n) for (r, p), n in moves.items()],
     {"DOSE_PULSE", "WITNESS_OUT"})
    for name, moves in sorted(FET_FORGES.items())
])
def test_the_netlist_walk_refuses_a_forged_path(tmp_path, name, edits, expect):
    assert not (FORBIDDEN & _supervisor_reach(parse_netlist(NETLIST)))
    reach = _supervisor_reach(mutated(tmp_path, *edits))
    assert expect <= reach, (name, sorted(FORBIDDEN & reach))


def _rewired(g, moves):
    """A copy of the sheet graph `g` with each (ref, pin) in `moves` on its new net."""
    h = Graph()
    for (ref, pin), net_name in g.pin_net.items():
        h.add(ref, pin, g.pin_unit[(ref, pin)], g.pin_type[(ref, pin)],
              moves.get((ref, pin), net_name), g.lib_id[ref])
    return h


@pytest.mark.parametrize("name", sorted(FET_FORGES))
def test_the_walk_crosses_a_transistor_from_its_control_pin(graph, supervisor, name):
    """The sheet walk's twin of the FET forges above, and the case
    docs/verifying-the-witness.md row 2 names: an MCU pin on a FET gate with the drain on
    DOSE_PULSE. Until Task 10 fix round 1 the walk crossed a transistor only channel to
    channel, and this read clean. The trace must go through the transistor, gate to drain."""
    ref, seeds = supervisor
    clean, _ = reachable(graph, seeds)
    assert "DOSE_PULSE" not in clean
    moves = FET_FORGES[name]
    fet = {r for r, _p in moves}.pop()
    seen, trace = reachable(_rewired(graph, moves), seeds + ["FORGE_IN"],
                            extra_edges=[(ref, MCU_SPARE, "FORGE_IN")])
    assert "DOSE_PULSE" in seen, f"{name}: the MCU on {fet}'s gate does not reach DOSE_PULSE"
    gate = next(p for (r, p), n in moves.items() if n == "FORGE_IN")
    drain = next(p for (r, p), n in moves.items() if n == "DOSE_PULSE")
    assert trace["DOSE_PULSE"] == ("FORGE_IN", fet, gate, drain), format_path(trace, "DOSE_PULSE")


def test_the_controlled_channels_are_the_transistors(graph):
    """`is_controlled_channel` reads the pins' library electrical types, not names. On this
    board it must select exactly the discrete transistors (the `Transistor_*` library
    symbols): a transistor whose symbol types its gate some other way drops out of the
    gate-to-channel rule and shows up here, and so does a new non-transistor part typed like
    one, to be judged. A change detector over the current symbols, not a spec value."""
    refs = [r for r in graph.comp_pins if not r.startswith("#")]
    picked = {r for r in refs
              if is_controlled_channel(graph.pin_type[(r, p)] for p in graph.comp_pins[r])}
    transistors = {r for r in refs if graph.lib_id[r].startswith("Transistor_")}
    assert transistors, "no transistor on the sheets -- the comparison tests nothing"
    assert picked == transistors, (sorted(picked - transistors), sorted(transistors - picked))


def test_the_parser_refuses_a_duplicated_refdes(tmp_path):
    """NEGATIVE CONTROL (Task 10 review 1, M-8): two parts under one refdes would merge in
    the parser -- one Value kept, both parts' pins pooled -- so the file is refused."""
    text = NETLIST.read_text()
    m = re.search(r'\t\t\(comp\n\t\t\t\(ref "R20"\)\n.*?\n\t\t\)\n', text, re.S)
    assert m, "R20's comp block is not in the netlist"
    path = tmp_path / "dup.net"
    path.write_text(text[:m.end()] + m.group(0) + text[m.end():])
    with pytest.raises(ValueError, match="R20 appears twice"):
        parse_netlist(path)


def assert_one_chassis_bond(n):
    ties = n.components_bridging("GND", "CHASSIS")
    assert ties == sorted([link_ref("chassis_bond_r"), link_ref("chassis_bond_c")]), \
        f"expected exactly the 1M and the 10nF, got {ties}"
    assert n.value_of(link_ref("chassis_bond_r")) == "1M"
    assert n.value_of(link_ref("chassis_bond_c")) == "10nF"


def test_exactly_one_gnd_to_chassis_connection(net):
    """Spec Sec.7.2: internal 0 V meets chassis "at a single point through 1 MOhm || 10 nF".
    A second bond is a ground loop, and the netlist reads as connected either way. The two
    parts are the published bond pair (link_designators, ruling R-L66) at the spec's values."""
    assert_one_chassis_bond(net)


def test_off_the_board_gnd_meets_chassis_only_through_the_pack_feedthroughs(graph):
    """The netlist above cannot see parts marked `on_board no`, so the same question is put to
    the sheets: besides the board's pair, GND meets CHASSIS only through the two pack-negative
    battery-entry feedthroughs. Spec Sec.7.3: "Each pack conductor enters through its own
    feedthrough capacitor in the enclosure wall (CTS Tusonix 4400-093LF, 10 nF, 10 A, case
    bonded to the wall)", and "pack - is GND through the feedthrough". So of the four (two
    packs, two conductors each), the two on the packs' negatives join GND to CHASSIS; the
    other two carry the packs' positives."""
    both = sorted(r for r, pins in graph.comp_pins.items()
                  if {"GND", "CHASSIS"} <= {graph.pin_net[(r, p)] for p in pins})
    off = _off_board()
    board = sorted(r for r in both if r not in off)
    assert board == sorted([link_ref("chassis_bond_r"), link_ref("chassis_bond_c")]), both
    bridging_off = [off[r] for r in both if r in off]
    assert len(bridging_off) == 2 and all(v.startswith("4400-093LF") for v in bridging_off), both


def test_a_second_gnd_chassis_bond_is_seen(tmp_path):
    """NEGATIVE CONTROL: R20 (DOSE_PULSE's 100k pull-down to GND) moved onto CHASSIS is a
    third part across GND and CHASSIS."""
    n = mutated(tmp_path, ("R20", "1", "CHASSIS"))
    with pytest.raises(AssertionError, match="expected exactly the 1M and the 10nF"):
        assert_one_chassis_bond(n)


# ------------------------------------------- the reward receiver and the panel (Step 9o Part A)
#
# WHAT BECAME OF THE BNC-ERA CHECKS HERE:
#   * the input optocoupler's LED stage (R18 3.6k 1 %, 1.03 mA, and the 360R negative control)
#     -> the reward receiver's pull-up: R19 2.2k 1 % on +5V, the only part besides the receiver
#     and the filter's R218 on REWARD_IN_RAW (fix round 1: R218/C214 then feed the Schmitt), with the worst-case dark and lit levels from
#     hardware/gen/fiber_links.py; negative control 22k, whose dark leakage reads as a command;
#   * series R plus clamp at every BNC net, a clamp in the wrong role, every BNC centre is a panel
#     net, and the panel checks seeing a broken panel -> REASON: no conductor leaves the box at a
#     link, so a link has no panel pin to protect. What remains of "series R at every panel pin"
#     (spec Sec.7.5) is the panel switch leads; the series-R half is held here on J13's leads,
#     with the removed-resistor control. Their clamp is a TPD2E1B06 array, which
#     has_clamp_diode() does not model; tests/test_supervisor_sheet.py counts those arrays.
#     And no link net may reach a connector (with its control), and no coax remains.
LINK_NETS = ("REWARD_IN_RAW", "REWARD_IN_FILT", "WIT_LED_A", "WIT_LED_K", "WIT_TX_ON", "STAT_LED_A", "STAT_LED_K",
             "STAT_TX_ON")


def assert_reward_receiver(n):
    on = n.components_on_net("REWARD_IN_RAW")
    want = sorted([link_ref("reward_rx_u"), link_ref("input_pullup_r"), link_ref("reward_filter_r")])
    assert on == want, on
    # The lit-width filter (fix round 1, I-2): R218 to REWARD_IN_FILT, C214 to GND, then U205.
    filt = n.components_on_net("REWARD_IN_FILT")
    assert filt == sorted([link_ref("reward_filter_r"), link_ref("reward_filter_c"),
                           link_ref("link_schmitt_u")]), filt
    r19 = link_ref("input_pullup_r")
    value = n.value_of(r19)
    assert value.endswith(" 1%"), f"pull-up is {value!r}"
    r = _ohms(value)
    dark = fiber_links.V5_MIN - fiber_links.IOH_MAX * r * 1.01
    assert dark >= fiber_links.HC14_VT_PLUS_MAX + 0.15, f"pull-up is {value!r}: dark reads {dark:.2f} V"
    lit = fiber_links.V5_MAX / (r * 0.99)
    assert lit <= fiber_links.IOL_TEST, f"pull-up is {value!r}: lit asks {lit * 1e3:.1f} mA"


def test_the_reward_receiver_reads_dark_as_no_command(net):
    """Dark (no light, a cut fiber, the far end off) is the receiver's output OFF, leaking at most
    250 uA (AV02-0176EN, IOH); R19 must hold REWARD_IN_RAW above the 74HC14's VT+ max (3.15 V at
    4.5 V, SCHS129G) with a 0.15 V guard, so REWARD_IN stays LOW: no command. Lit, the output must
    sink R19's current within the 8 mA its VOL <= 0.5 V is stated at."""
    assert_reward_receiver(net)


def test_a_large_pull_up_is_refused(tmp_path):
    """NEGATIVE CONTROL: R19 at 22k reads dark as 4.79 - 250 uA x 22.2k < 0 V -- a dark fiber
    would read as a reward command. It must be refused."""
    n = mutated(tmp_path, values=[(link_ref("input_pullup_r"), "22k 1%")])
    with pytest.raises(AssertionError, match="dark reads"):
        assert_reward_receiver(n)


def _link_connectors(n):
    return sorted({r for net in LINK_NETS for r in n.components_on_net(net) if r.startswith("J")})


def test_no_link_net_reaches_a_connector(net):
    """The links leave the box as light only: no connector has a pin on any link net."""
    assert set(LINK_NETS) <= net.nets, sorted(set(LINK_NETS) - net.nets)
    assert not _link_connectors(net)


def test_the_connector_check_sees_a_wire_on_a_link(tmp_path):
    """NEGATIVE CONTROL: J13's PRIME lead moved onto WIT_LED_K must be named."""
    assert _link_connectors(mutated(tmp_path, ("J13", "1", "WIT_LED_K"))) == ["J13"]


def test_no_coax_remains(net):
    coax = [r for r, v in net.components() if "BNC" in v or "Coax" in v]
    assert not coax, coax


@pytest.mark.parametrize("lead", ["PRIME_PNL", "PURGE_PNL"])
def test_the_panel_switch_leads_have_series_resistance(net, lead):
    """"Series R plus clamp is this lab's panel convention" (spec Sec.4.1, Sec.7.5): from J13's
    contact the line meets a resistor before any semiconductor."""
    assert net.has_series_resistor(lead), lead


def test_the_panel_check_sees_a_removed_series_resistor(tmp_path, net):
    """NEGATIVE CONTROL: R117 lifted off PRIME_PNL leaves only the ESD array and the contact."""
    assert net.has_series_resistor("PRIME_PNL")
    pin = next(p for p in ("1", "2") if (("R117", p) in net.pin_nets()
                                          and net.pin_nets()[("R117", p)] == "PRIME_PNL"))
    assert not mutated(tmp_path, ("R117", pin, "R117_LIFTED")).has_series_resistor("PRIME_PNL")


def test_no_switching_regulator_anywhere(net):
    """Global Constraint (plan; spec Sec.5 "Battery -> LDOs -> logic; battery -> linear current
    sources -> motor", Sec.7.5 SW-001 since Step 9e / R-L55(c): no switcher in the box at all).
    The plan's part-number denylist, and the structural half a denylist cannot give: no
    inductor, the energy store every buck and boost needs (ferrite beads are FB, not L)."""
    banned = ("TPS6", "LM257", "MP15", "TMC2", "TMC5", "A4988", "DRV88")
    for ref, value in net.components():
        assert not value.upper().startswith(banned), f"{ref} = {value}"
    inductors = [r for r, _v in net.components() if re.fullmatch(r"L\d+", r)]
    assert not inductors, inductors
