"""Behavioural simulation of the witness generator **as placed**, against the case table
design spec §6.1 commits the board to.

WHY SIMULATE RATHER THAN REASON. The rest of this suite proves structural things: that the
supervisor cannot reach the witness path, that pins land on pads, that no two nets merged
on a coordinate. None of that says the circuit does the right thing. `kicad-cli sch erc`
says less still -- it checks pin types, never behaviour, and it passed cleanly on the
build where `DOSE_PULSE` came from an MCU pin. The case table in §6.1 is the thing that
actually has to be true, and until this file it was checked by one person reading a
docstring.

WHY THE FILE WAS REBUILT AT FIX ROUND 1 -- READ THIS BEFORE CHANGING `ALIGNMENTS`.
The first version of this file exercised exactly one index alignment, `idx_start = CPR-1`,
and its docstring called that "the commissioned zero aligned to the rotor's rest position
of §6.1". It is not. It puts the one-count index window IMMEDIATELY BEFORE the rest angle,
which leaves `ENCODER_Z` **LOW** at rest. §6.1 and the sheet's own NOTE10 then instructed
the builder to put the window **ON** the rest angle, which leaves `ENCODER_Z` **HIGH** at
rest -- the opposite side of a one-count boundary, and the side on which the first build's
`STALL_R_N = NOR(ENCODER_Z, POR)` held the stall watchdog's reset asserted forever. The
suite therefore never once ran the configuration the design told a builder to create, and
a defect that disabled the entire stall watchdog on every correctly commissioned board
passed it.

WHY IT WAS REBUILT AGAIN AT FIX ROUND 2 -- READ THIS BEFORE TOUCHING `RELEASE_PHASES`.
Round 1 fixed that and then made the same mistake one level up. Its circuit was correct
only for a rotor whose rest phase `p` was ~0; it said so, called `p < 0.48` a
commissioning band, and swept **nothing inside that band**. Both of its alignments are
`p ~ 0` -- they are one quadrature count apart, 1/800 of a revolution -- so the 260-
configuration under-delivery sweep it reported as "0.0000%" had no axis that entered the
region the design was documenting as acceptable. Run at `p = 0.47` with the rotor stalling
two steps after its single index crossing, that circuit emits a full-length, entirely
normal-looking pulse after 0.535 revolutions: **46.5% under-delivery, certified**. The
alignment axis was never the axis that mattered. The rotor's REST PHASE was, and the way
the box gets a rest phase is `PRIME`/`PURGE` -- which round 1's harness never once pressed.

So this file now drives `PRIME_ACTIVE`/`PURGE_ACTIVE` as real inputs, performs the index
park through the board's own `PARK` latch rather than assuming a starting condition, and
parametrises the behavioural cases over **the phase at which the button was released**,
swept across the whole circle. `test_the_release_phase_sweep_is_actually_a_circle` and
`test_the_two_alignments_are_actually_different` both fail if a future edit collapses
either axis, because both axes have now each hidden a Critical exactly once.

WHY IT GREW AN AXIS AT FIX ROUND 4 -- READ THIS BEFORE TOUCHING `REST_OFFSETS`.
Round 3 reported the P-RING blind set as "10 of 2280 configurations" and, in the same
paragraph, that whether a ring is blind turns on the rotor's SUB-COUNT REST OFFSET. Both
were true; together they said the number meant nothing, because no axis in that sweep
varied the offset. It moved at all only because the sweep ran doses in SEQUENCE and a ring
trajectory leaves the shaft at a fractional position -- an accident of ordering. Every
`Bench` in the file started at shaft 0, so the whole 2280-configuration sweep visited TWO
offsets, both integers, and only two because the alignments are one count apart.
The offset is a property of the ASSEMBLY: every commanded step moves the shaft exactly
`COUNTS_PER_STEP` counts and the park stops on a step boundary, so the shaft's position
modulo one commanded step is fixed at power-on by where the rotor physically sits relative
to the encoder's zero, and nothing the board can do changes it. It is now
`Bench(rest_offset=...)`, an axis of every sweep, and `test_the_rest_offset_axis_is_real`
fails if it collapses. Swept properly, the round-3 circuit is blind in 38 of 200 ring
configurations rather than 10 of 2280 -- the blind band does not disappear at other
offsets, it MOVES.

WHY THE DOSE WINDOW WAS REBUILT AT FIX ROUND 5 -- READ THIS BEFORE MAKING `Bench.dose()`
COUNT WALL-CLOCK STEPS AGAIN. Rounds 2-4 drove `DOSE_ACTIVE` HIGH for exactly `200N`
WALL-CLOCK commanded steps. The board does not do that. Its dose down-counter counts
`GATED_STEP = STEP_CLK AND ARM AND DOSE_ACTIVE` with `ARM = RUN_PERMIT AND PARK_N AND
ARM_SW` (AND STALL_N since Step 9p), so **a button press freezes the dose counter** -- `RUN_PERMIT` goes LOW while the
button is held and `PARK_N` goes LOW for the park that follows -- and `DOSE_ACTIVE` stays
HIGH until the head has actually been commanded its `200N` steps. Every mid-dose button
case in this file therefore ran on a timeline the board cannot produce, and one of them
reported a delivered rotation of 0.0005 revolutions where the board delivers 0.5. The
window is now counted in DOSE STEPS CONSUMED with `RUN_PERMIT` and `PARK_N` read out of
the netlist, and `prime_at`/`purge_at` are in those units. Two consequences worth knowing:
`REV_ARM`'s `PARK_N` term is not distinguishable at all on "(stall latched, dose
certified)" once the window is right -- it is distinguishable on THE PARK, which is what
its claim was always about -- and a mid-dose PRIME now MOVES THE HEAD, which round 4's
harness did not do while the test that used it described a prime that does.
AND ONE TRAP THE REBUILD FELL INTO ON THE WAY, RECORDED BECAUSE IT DELETED A CRITICAL
WITHOUT ANY TEST NOTICING: the rotor trajectory's argument is NOT the dose counter. The
first version of the rebuilt loop passed `rotor(consumed)`, which freezes the rotor the
instant the last commanded step is issued -- so a lagging rotor could not catch up and a
jammed one stopped ringing, in exactly the interval ("late, not absent") where both of
those are the behaviour under test. The under-delivery sweep stayed green and the round-5
negative control silently stopped reproducing its own defect. `phase` is a separate
accumulator that advances whenever the PRIME/PURGE bypass is NOT driving the head, so it
runs through the idle tail and freezes only while the bypass moves the rotor instead.

WHAT IS SIMULATED. Every device and every connection is read out of this project's own
schematics (via `test_netlist.build_graph()`), so a change to the generator changes what
this file tests without anyone remembering to update it. Device behaviour comes from the
manufacturer datasheets `_place_witness()` cites:

  * 74HC86 Y = A XOR B.
  * 74HC27 (TI SCLS088E, rev. June 2021) Y = NOR(A, B, C); 74HC20 (TI SCLS086G, rev.
    April 2021) Y = NAND(A, B, C, D). These replaced the 74HC10 at fix round 2.
  * 74HC74 ("74HC74; 74HCT74", Rev. 9, 2 April 2024), positive-edge D flip-flop with
    asynchronous active-LOW set and reset. Table 3: nSD LOW -> Q=H; nRD LOW -> Q=L; BOTH
    LOW -> Q = H and Q-bar = H. That last row is not a curiosity here, it is load-bearing
    at power-on, at the end of every dose, and once per revolution during a prime.
  * 74HC193 ("74HC193; 74HCT193", Rev. 8, 14 March 2024), Section 1: MR HIGH overrides
    both clocks and the parallel load and sets the outputs LOW; PL LOW loads
    asynchronously and inhibits counting; counting up happens on CPU's LOW-to-HIGH edge
    while CPD is held HIGH; and TCU goes LOW when the count has reached 15, on CPU's next
    HIGH-to-LOW transition. Q0..Q3 are modelled as real outputs because the placed circuit
    reads WD_HI's Q3 as its 96-step threshold.

THE ROTOR MODEL. A shaft angle in quadrature counts drives A, B and Z: the standard
00-10-11-01 state sequence, and an index window ONE COUNT wide (the AMT112S datasheet's
own `I = P/2`) starting at `idx_start`. The rotor never outruns the step train -- a
stepper's rotor cannot lead the commanded phase by more than the load angle, and the
closure argument in `_place_witness()` depends on that, so the model does not let it.
Time is sampled at 32 sub-ticks per commanded step, comfortably finer than the 8
quadrature counts a step produces at 400 PPR: sampling once per step aliases every
transition away, because 8 is even, and the circuit then looks stalled when it is not.
That is a simulation artefact worth naming, since somebody will eventually try to make
this file faster by coarsening it.
Until Task 9d Step 8g's fix the rotor also reached every commanded position in that
position's own sub-tick, which no loaded stepper does. `Bench(rotor_lag=d)` makes it answer
`d` sub-ticks late (`ROTOR_LAGS`, `test_the_rotor_lag_axis_is_real`); every test that does
not name a lag runs at 0, the value the suite had before the axis existed.

WHAT IS DRIVEN FROM OUTSIDE. `POR`/`POR_N`, `DOSE_ACTIVE`, `STEP` and
`PRIME_ACTIVE`/`PURGE_ACTIVE` are produced off-stage (the sequencer's control row and its
shared Schmitt package), so this file drives them and models the one gate between them
that the park depends on: `STEP` runs while a button is held **or while the board's own
`PARK` latch is set**, which is `PRIME_BYPASS_STEP = AND(STEP_CLK, OR(PRIME_OR_PURGE,
PARK))`. That OR and that AND are real placed gates on the control row, not an assumption:
`test_the_park_latch_gates_the_prime_step_bypass` reads them out of the netlist, so the
harness cannot keep modelling a connection that the schematic has lost.
"""
import collections
import contextlib
import copy
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import SHEETS, _symbol_blocks  # noqa: E402
from tests.test_netlist import build_graph as build_placed_graph  # noqa: E402
from tests.timedsim import find_rc_nodes  # noqa: E402

PPR = 200                       # Boxer 9QX (D9032.003 p.7); the AMT112S ran at 400 until Step 9n
CPR = 4 * PPR                   # quadrature counts per revolution
STEPS_PER_REV = 200             # spec §5.2
COUNTS_PER_STEP = CPR / float(STEPS_PER_REV)
NSUB = 32                       # sub-ticks per commanded step; see module docstring
IDX_WIDTH = 1                   # one quadrature count. ASSUMED for the 9QX, whose sheet does not
#                                 state it (the AMT112S's did); tests/test_index_width.py sweeps it

# The two index alignments every behavioural case below is run against. They differ by
# one quadrature count -- which is ALL the encoder's zero setting can still change, now
# that the index park sets the rotor's rest phase instead of a bench instruction. Kept
# because round 1's defect lived on exactly this boundary and a regression would put it
# back.
ALIGNED_ON = 0                  # window ON count 0. Z HIGH when the shaft sits at 0.
ALIGNED_BEFORE = CPR - 1        # window one count BEFORE it. Z LOW at the same shaft
#                                 angle. The only case the first build's tests modelled.
ALIGNMENTS = [
    pytest.param(ALIGNED_ON, id="window-on-zero"),
    pytest.param(ALIGNED_BEFORE, id="window-before-zero"),
]

# THE AXIS FIX ROUND 2 ADDED. `PRIME`/`PURGE` run the head uncounted and the operator lets
# go wherever; this is the fraction of a revolution past the index at which they let go.
# Round 1 had no such axis at all, and its Critical lived at 0.47. The park has to make
# every one of these land the rotor back on the index.
RELEASE_PHASES = [round(i / 20.0, 2) for i in range(20)]
# A coarser subset, for cases parametrised over several other axes as well.
RELEASE_PHASES_COARSE = [0.0, 0.15, 0.35, 0.47, 0.55, 0.80, 0.95]

# Thresholds the placed counters implement, restated here so a failure message can name
# them. They are NOT inputs to the model -- the model reads them out of the schematic.
V_FRESH = 96                    # WD_HI Q3 asserts at v >= 96 commanded steps
V_ARM = 32                      # WD_HI Q2+Q3 asserts at v >= 32 (fix round 3): below it
#                                 a crossing is the rotor leaving the window it parked in
V_FLOOR = 192                   # WD_HI Q3.Q2.Q1 asserts at v >= 192 (fix round 3): below
#                                 it a crossing is not a revolution mark
V_TRIP = 223                    # WD_HI TCU asserts at v = 223

# FIX ROUND 5. The completion gate's freshness term is `IDX_FRESH_SYNC`, two flip-flops
# clocked by `WD_CLK` downstream of `IDX_FRESH`, so the fall can land up to TWO commanded
# steps after the crossing that causes it. It is bounded ABOVE only -- every assertion on
# the fall below is `steps <= fall <= steps + FALL_SYNC_STEPS`, which is STRICTER than the
# `approx(steps, abs=1.0)` it replaces on the side that matters: the pulse must never fall
# EARLY. See `_place_witness()`'s fix-round-5 block for why the synchroniser is what closes
# the trip/reset race, and for the two-order-of-magnitude margin this latency buys against
# spec Sec.2.2's own T_fault budget.
FALL_SYNC_STEPS = 2

SIM_PARTS = {"74HC86", "74HC00", "74HC14", "74LS27", "74LS20", "74LS32", "74HC74",
             "74HC193", "74LS08", "74LS11", "74LS14", "74LVC2G08"}
# FIX ROUND 3 ADDED TWO PART TYPES TO THE MODEL, and both additions are the point rather
# than housekeeping. The 74HC00 carries the new honour/trip logic. The 74HC14 is the
# sequencer's shared inverter package, and it is here so that `DIR` -- which decides
# WHICH WAY the harness turns the rotor during a park -- is READ OUT OF THE SCHEMATIC
# instead of assumed. Round 2's purge test kept `direction = -1` through the park by hand
# and passed while the board ran the head forwards; a harness that supplies the answer it
# is checking cannot fail.
INV6 = {1: ("1", "2"), 2: ("3", "4"), 3: ("5", "6"),
        4: ("9", "8"), 5: ("11", "10"), 6: ("13", "12")}
WITNESS_NETS = {
    "ENC_XOR", "ENC_DIFF", "ENC_REF", "MOVED_N", "IDX_TICK", "IDX_TICK_N", "IDX_ACK_N",
    "IDX_FRESH", "WD_CARRY_N", "WD_TRIP_N", "WD_HI_Q3", "RUN_PERMIT", "PANEL_CLEAR",
    "PARK_R_N", "STALL", "STALL_N", "PARK", "PARK_N", "HOMED_N", "HOMED_OR_PARK",
    "DA_N", "DOSE_PULSE_RESET_N", "DOSE_PULSE",
    # fix round 3
    "IDX_RAW", "WD_HI_Q1", "WD_HI_Q2", "V_LT_192", "IDX_HONOUR", "EARLY_N",
    "STALL_S_X", "STALL_S_N", "WD_MR", "PARK_REV", "DIR",
    "WD_RUN_N", "STEP_N", "WD_CLK", "V_GE_32",
    # fix round 4 -- the direction samplers
    "ENCODER_A_N", "ENCODER_B_N", "REV_ARM", "REV_A_UP_N", "REV_A_DN_N",
    "REV_B_UP_N", "REV_B_DN_N", "REV_A", "REV_B", "REVERSED", "STALL_S_ANY",
    # Task 9d Step 8f -- the samplers arm from DOSE_ACTIVE as well as DOSE_PULSE
    "REV_ARM_EN",
    # fix round 5 -- the freshness synchroniser
    "IDX_FRESH_S1", "IDX_FRESH_SYNC",
    # Step 9n -- the index gate, between the encoder's Z and every reader of ENCODER_Z
    "ENCODER_Z_RAW",
    # Step 9n fix round 1 -- the encoder's input Schmitts (review I-2, ruling R-L85): the harness
    # drives each channel's filtered node, and two inverters bring it to the logic
    "ENCODER_A_RC", "ENCODER_B_RC", "ENCODER_Z_RC",
    "ENCODER_A_INV", "ENCODER_B_INV", "ENCODER_Z_INV",
    # Task 9d Step 8g -- NEAR (NB, ruling R-L43; W' until then): the samplers also arm
    # while the rotor is in the index window, and after it, until channel B moves forward
    # with the rotor out of the window
    "ENC_Z_N", "NEAR_1", "NEAR_2", "NEAR_N", "DA_OR_NEAR",
    # Step 9n Part 1b -- GL: L's two stages (U203), L_N = AND(L_R_N, L_F_N), the RC node and
    # U7's Schmitt (L_D), and the gate into IDX_HONOUR: V_LT_OR_L = V_LT_192 OR L_D
    "L_R_N", "L_F_N", "L_N", "L_RC", "L_D", "L_N_D", "V_GE_192_G", "HONOUR_EN", "V_LT_OR_L",
}
GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
# Step 9p: the SN74LVC2G08's two AND gates (TI SCES557E Sec.5: 1A 1, 1B 2, 1Y 7; 2A 5, 2B 6, 2Y 3).
GATE2G = {1: ("1", "2", "7"), 2: ("5", "6", "3")}
NOR3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
AND3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
NAND4 = {1: ("1", "2", "4", "5", "6"), 2: ("9", "10", "12", "13", "8")}
DFF = {1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
       2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"}}
CTR_Q = ["3", "2", "6", "7"]    # Q0..Q3, 74HC193 Table 2
CTR_D = ["15", "1", "10", "9"]  # D0..D3

# The devices the witness stage is expected to be built from, checked in Sim.__init__ so
# that a redesign forces this file to be read again rather than merely re-run.
# TWENTY-FOUR devices, of which NINETEEN are the witness stage (Task 9d Step 8g added the
# 74HC74 that is now NEAR, the latch NB placed on W''s parts; it was 22 and 18). The other five are here because they carry a
# witness net and the model must therefore cover them -- and covering them is the point
# rather than an inconvenience:
#   * the INTERFACE sheet's input Schmitt package (Task 9d Step 8g), whose spare second
#     unit is NEAR's inverter, ENCODER_Z -> ENC_Z_N. Its first unit is
#     REWARD_IN's gate and is modelled too, harmlessly: nothing here drives REWARD_IN_RAW
#     and nothing modelled reads REWARD_IN.
#   * the shared 74HC14 inverter package, which produces DIR, PRIME_ACTIVE, PURGE_ACTIVE,
#     POR and POR_N. Modelling it is what lets the harness READ the park's direction out of
#     the schematic instead of supplying it.
#   * one of the control row's two 74LS32 OR packages, whose fourth unit is
#     OR(PRIME_OR_PURGE, PARK) -- the park's own step bypass.
#   * both 74LS08 AND packages, as of fix round 4. One carries the control row's own
#     ARM/step-bypass gates; the other carries the queue guard's formerly tied-off fourth
#     unit, which now produces `REV_ARM` = AND(REV_ARM_EN, PARK_N) -- the window in which
#     the direction samplers are allowed to latch a reverse. `REV_ARM_EN` =
#     OR(DOSE_PULSE, DOSE_ACTIVE) is the witness stage's own 74LS32 (Task 9d Step 8f; it
#     was AND(DOSE_PULSE, PARK_N) until then). Reading that gate out of the schematic is
#     the whole reason it is placed as a gate rather than modelled: the arming term is the
#     part of fix round 4 that was wrong twice before it was right, and wrong a third time
#     until Step 8f. Since Step 8g `REV_ARM_EN` = OR(DOSE_PULSE, DA_OR_NEAR), where
#     DA_OR_NEAR = NAND(DA_N, NEAR_N) = DOSE_ACTIVE OR NEAR, on the witness stage's
#     second 74HC00, whose fourth unit was tied off until then.
#   * (Step 9n fix round 1) the encoder input Schmitt, the "74LS14" symbol placed as a
#     CD74HC14M96: two inverters a channel between each filtered node and the logic.
#   * (Step 9n Part 1b) GL: a tenth 74HC74, U203 (L, NEAR's two stages without the lock); its
#     gates are spare units of U7 and U201, already counted, and its RC is an RC node (`Sim`).
#   * (Step 9p) the stall hold, U208, an SN74LVC2G08: ARM_GATE_X = AND(ARM_PERMIT_PARK, STALL_N)
#     and DOSE_END_N = AND(DOSE_DONE_CLK, ARM) (Step 9t; ARM_GATE_X at R-L103, STALL_N at 3a3347d). The
#     harness reads both (`Bench.dose`): ARM_GATE_X decides whether a sub-tick gives a dose step,
#     and DOSE_END_N LOW ends the dose.
EXPECTED_PARTS = {"74HC86": 1, "74HC74": 10, "74LS27": 1, "74LS20": 2,
                  "74HC00": 3, "74HC14": 2, "74LS32": 2, "74HC193": 2,
                  "74LS08": 2, "74LS11": 1, "74LS14": 1, "74LVC2G08": 1}


def harness_nets(parts):
    """{the channel a harness names: the net it drives} for a board whose parts are `parts`.
    Since Step 9n the encoder's Z is the index gate's input; since its fix round 1 each channel
    enters through a 1k/27 pF filter and two Schmitt inverters, and the harness drives the
    filtered node (tests/timedsim.py adds the filter's delay). An older board keeps its own."""
    if "74LS14" in parts:
        return {"ENCODER_A": "ENCODER_A_RC", "ENCODER_B": "ENCODER_B_RC",
                "ENCODER_Z": "ENCODER_Z_RC"}
    return {"ENCODER_Z": "ENCODER_Z_RAW" if "74LS11" in parts else "ENCODER_Z"}


# The index gate's select headers (Step 9n fix round 1, review I-1): the shunt's position is a
# field on the header, since KiCad cannot draw a shunt. Parked on pin 1 alone is the bypass.
SHUNT_POSITIONS = {"parked on pin 1 (bypass)": None, "1-2": "1", "2-3": "3"}


def fitted_index_links(sheets_dir=SHEETS):
    """{IDX_SEL_x: the net the index gate's input is on}, read from the sheet. Since fix round 1
    each select is a 1x3 header, channel / IDX_SEL / inverse, with one shunt, and its "Shunt"
    field says where: "1-2" or "2-3" ties IDX_SEL to pin 1's or pin 3's net, and a shunt parked
    on pin 1 alone leaves it on its 100k pull-up, which this model reads as +5V. A board from
    Step 9n before the fix had 0R links: one fitted (not DNP) link per input."""
    g = build_placed_graph(sheets_dir)
    text = (sheets_dir / "sequencer.kicad_sch").read_text()
    out = collections.defaultdict(list)
    for block in _symbol_blocks(text):
        ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
        shunt = re.search(r'\(property "Shunt" "([^"]+)"', block)
        if shunt:
            sel = g.pin_net[(ref, "2")]
            assert sel.startswith("IDX_SEL_"), f"{ref}'s pin 2 is {sel}, not an index select"
            assert shunt.group(1) in SHUNT_POSITIONS, f"{ref}: no such shunt position {shunt.group(1)!r}"
            pin = SHUNT_POSITIONS[shunt.group(1)]
            out[sel].append("+5V" if pin is None else g.pin_net[(ref, pin)])
        elif '(property "Value" "0R"' in block and "(dnp yes)" not in block:
            nets = {g.pin_net[(ref, "1")], g.pin_net[(ref, "2")]}
            sels = [n for n in nets if n.startswith("IDX_SEL_")]
            if sels:
                out[sels[0]] += nets - {sels[0]}
    assert sorted(out) == ["IDX_SEL_A", "IDX_SEL_B"] and all(len(v) == 1 for v in out.values()), (
        f"each index gate input needs exactly one select: {dict(out)}")
    return {sel: source for sel, (source,) in out.items()}


def with_index_links(graph, links):
    """The board with the index gate's inputs on the nets `links` names: a fitted 0R link is a
    wire, and this model has no resistors."""
    g = copy.deepcopy(graph)
    for (ref, pin), net in list(g.pin_net.items()):
        if net in links and g.lib_id[ref].endswith(":74LS11"):
            g.net_pins[net].remove((ref, pin))
            g.pin_net[(ref, pin)] = links[net]
            g.net_pins[links[net]].append((ref, pin))
    return g


def build_graph(sheets_dir=None):
    """`test_netlist.build_graph`, with the index gate's fitted links as wires (a board from
    before Step 9n has no gate and no links)."""
    g = build_placed_graph(sheets_dir)
    if "ENCODER_Z_RAW" in g.net_pins:
        g = with_index_links(g, fitted_index_links(sheets_dir or SHEETS))
    return g


class Sim:
    """A two-phase gate-level model of the placed witness stage.

    WHY TWO PHASES, AND WHY IT IS A CORRECTNESS FIX RATHER THAN A TIDY-UP. Round 2's
    model settled the whole circuit in ONE loop: gates and latches were re-evaluated in
    dict order, so a flip-flop could capture a gate output that had not yet been
    recomputed from the inputs that were about to change it. That is not a hazard the
    real board has -- its gate delays are nanoseconds and POR release is 80 ms -- and it
    silently supplied the answer one of round 2's own checks was supposed to test: with
    `DOSE_PULSE`'s clock rewired from `POR_N` back to `GND` (round 1's build, the exact
    defect round 2 says it caught) a one-iteration transient drove all four completion
    inputs HIGH, the asynchronous reset latched Q LOW, and `Bench.__init__`'s power-up
    assertion passed on the un-fixed circuit.
    `test_the_power_up_clear_check_can_actually_fail` is the negative control; this
    structure is what lets it fail. `_comb()` drives every combinational output from the
    CURRENT stored state of the flip-flops and counters and iterates to a fixed point;
    `_async()` then applies the level-sensitive state changes (74HC74 ~SD/~RD, 74HC193
    MR/~PL) ONCE, against settled inputs; `_settle()` alternates the two until nothing
    moves. No latch ever sees an unsettled gate.
    """

    def __init__(self, graph):
        self.pin = {}          # ref -> {pin: net}
        self.part = {}
        for ref, pins in graph.comp_pins.items():
            nets = {graph.pin_net[(ref, p)] for p in pins}
            part = graph.lib_id[ref].split(":", 1)[1]
            if part in SIM_PARTS and nets & WITNESS_NETS:
                self.pin.setdefault(ref, {}).update(
                    {p: graph.pin_net[(ref, p)] for p in pins})
                self.part[ref] = part
        counts = {}
        for r in self.part:
            counts[self.part[r]] = counts.get(self.part[r], 0) + 1
        assert counts == EXPECTED_PARTS, (
            f"the witness stage is expected to be {EXPECTED_PARTS}; it is {counts}, so "
            f"this file's device models may no longer cover it"
        )
        assert len(self.pin) == sum(EXPECTED_PARTS.values()), (
            f"expected {sum(EXPECTED_PARTS.values())} devices, found {sorted(self.pin)}"
        )
        self.net = {"+5V": True}
        # RC nodes (Step 9n Part 1b, GL): node -> source. A node FOLLOWS ITS SOURCE AT THE END
        # OF EACH TICK, after the tick's clocks, because every RC on the board is shorter than a
        # sub-tick (tests/timedsim.py RC_NODE gives 2.7-25.5 us against 46.3 us) and longer
        # than any gate path inside one: a flip-flop clocked in the same tick as the source
        # changes sees the node's old level, which is the race the RC exists to win. A node
        # starts discharged (absent from `net`, so LOW), as a capacitor does at power-on.
        self.rc = find_rc_nodes(graph, self.part)
        # The nets the harness's ENCODER_A/B/Z land on (harness_nets()).
        self.in_net = harness_nets(set(self.part.values()))
        self.ff, self.ffclk, self.ctr, self.ctrclk = {}, {}, {}, {}
        for ref, part in self.part.items():
            if part == "74HC74":
                # Deliberately the WRONG-for-safety power-up state on every flip-flop:
                # Q = 1. Every one of the ten is supposed to be driven to a defined
                # state by POR (DOSE_PULSE via POR_N's own rising edge, the rest through
                # an asynchronous input), and seeding them all HIGH means a flip-flop
                # that has quietly lost its reset shows up as a failure here rather than
                # inheriting a convenient default. ENC_REF is the one exception the
                # circuit does not claim to define, and nothing reads it before its own
                # capture edge. NEAR's two stages (Task 9d Step 8g) are the other: they
                # have no POR because either state is safe in the certify direction, and
                # Q = 1 seeds them SET, the state that ARMS the samplers. That seed is not
                # free: armed with the samplers' own seeded state, STALL latches AT POWER-ON
                # (the NB review, M4), which a real board does too whenever NEAR comes up
                # set. A PRIME clears it (its forward motion clears NEAR); a PURGE as the
                # very first action does not (`test_near_s_power_up_state_is_safe_either_way`).
                for u in (1, 2):
                    self.ff[(ref, u)] = (True, False)
                    self.ffclk[(ref, u)] = False
            elif part == "74HC193":
                self.ctr[ref], self.ctrclk[ref] = 0, False

    def g(self, ref, pin):
        return self.net.get(self.pin[ref][pin], False)

    def s(self, ref, pin, value):
        self.net[self.pin[ref][pin]] = value

    def _comb(self):
        """Every combinational output, from the CURRENT stored latch/counter state."""
        for _ in range(200):
            before = dict(self.net)
            for ref, part in self.part.items():
                have = self.pin[ref]
                if part == "74HC86":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) ^ self.g(ref, b))
                elif part == "74HC00":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) and self.g(ref, b)))
                elif part == "74LS32":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) or self.g(ref, b))
                elif part == "74LS08":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) and self.g(ref, b))
                elif part == "74LVC2G08":
                    for a, b, y in GATE2G.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) and self.g(ref, b))
                elif part in ("74HC14", "74LS14"):
                    for a, y in INV6.values():
                        if y in have:
                            self.s(ref, y, not self.g(ref, a))
                elif part == "74LS27":
                    for a, b, c, y in NOR3.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) or self.g(ref, b)
                                                or self.g(ref, c)))
                elif part == "74LS11":
                    for a, b, c, y in AND3.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) and self.g(ref, b)
                                   and self.g(ref, c))
                elif part == "74LS20":
                    for a, b, c, d, y in NAND4.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) and self.g(ref, b)
                                                and self.g(ref, c) and self.g(ref, d)))
                elif part == "74HC74":
                    for u, m in DFF.items():
                        q, qn = self.ff[(ref, u)]
                        if m["Q"] in have:
                            self.s(ref, m["Q"], q)
                        if m["QN"] in have:
                            self.s(ref, m["QN"], qn)
                elif part == "74HC193":
                    for i, qn in enumerate(CTR_Q):      # Q0..Q3 are real outputs
                        if qn in have:
                            self.s(ref, qn, bool(self.ctr[ref] >> i & 1))
                    if "12" in have:                    # TCU
                        self.s(ref, "12",
                               not (self.ctr[ref] == 15 and not self.g(ref, "5")))
            if self.net == before:
                return
        raise AssertionError("the witness logic did not settle -- it oscillates")

    def _async(self):
        """The level-sensitive state changes, applied once against settled inputs."""
        moved = False
        for ref, part in self.part.items():
            if part == "74HC74":
                for u, m in DFF.items():
                    set_n, reset_n = self.g(ref, m["S"]), self.g(ref, m["R"])
                    q, qn = self.ff[(ref, u)]
                    if not set_n and not reset_n:
                        new = (True, True)              # datasheet Table 3, row 3
                    elif not set_n:
                        new = (True, False)
                    elif not reset_n:
                        new = (False, True)
                    else:
                        new = (q, qn)
                    if new != (q, qn):
                        self.ff[(ref, u)] = new
                        moved = True
            elif part == "74HC193":
                if self.g(ref, "14"):                   # MR, overrides everything
                    new = 0
                elif not self.g(ref, "11"):             # PL, asynchronous parallel load
                    new = sum(self.g(ref, d) << i for i, d in enumerate(CTR_D))
                else:
                    new = self.ctr[ref]
                if new != self.ctr[ref]:
                    self.ctr[ref] = new
                    moved = True
        return moved

    def _settle(self):
        for _ in range(200):
            self._comb()
            if not self._async():
                return
        raise AssertionError("the witness logic did not settle -- it oscillates")

    def _clocks(self):
        moved = False
        for ref, part in self.part.items():
            if part == "74HC74":
                for u, m in DFF.items():
                    clk = self.g(ref, m["C"])
                    if (clk and not self.ffclk[(ref, u)]
                            and self.g(ref, m["S"]) and self.g(ref, m["R"])):
                        d = self.g(ref, m["D"])
                        self.ff[(ref, u)] = (d, not d)
                        moved = True
                    self.ffclk[(ref, u)] = clk
            elif part == "74HC193":
                clk = self.g(ref, "5")                  # CPU, count-up clock
                if (clk and not self.ctrclk[ref]
                        and not self.g(ref, "14") and self.g(ref, "11")):
                    self.ctr[ref] = (self.ctr[ref] + 1) % 16
                    moved = True
                self.ctrclk[ref] = clk
        return moved

    def tick(self, **inputs):
        self.net.update({self.in_net.get(n, n): v for n, v in inputs.items()})
        self._settle()
        for _ in range(12):
            if not self._clocks():
                break
            self._settle()
        if self.rc and self._rc_follow():
            self._settle()
            for _ in range(12):
                if not self._clocks():
                    break
                self._settle()
        return self.net["DOSE_PULSE"]

    def _rc_follow(self):
        """Every RC node takes its source's level (the end of a tick: see `__init__`)."""
        moved = False
        for dst, src in self.rc.items():
            v = self.net.get(src, False)
            if self.net.get(dst, False) != v:
                self.net[dst] = v
                moved = True
        return moved


def encoder(position, idx_start, present=True, idx_width=IDX_WIDTH, index_edges=(0.0, 0.0)):
    """A, B and Z from a shaft angle. `idx_width` is a PREMISE (P-INDEX) rather than a
    constant of nature: the AMT112S datasheet's own `I = P/2` makes the index exactly one
    quadrature count wide, and `test_p_index_a_wider_index_window_changes_nothing`
    violates that to show what the stage does and does not depend on it for.

    `index_edges` = (lo, hi) IS THE INDEX-EDGE OFFSET AXIS (Task 9d Step 8g, NB). At
    (0, 0), the default and every test written before it, `Z` is derived from the same
    floored count as A and B, so both of its edges sit exactly on A/B count boundaries --
    which is P-INDEX in position, and which this function could not violate. Step 8g fix
    review 1 (I2) found W' certifying again once `Z`'s lower edge sat 0.02 count inside the
    window's A/B count, a premise the harness shared with the claim. Otherwise `Z` is
    computed from the REAL shaft position: HIGH for `position - idx_start` in
    [lo, idx_width + hi) (mod CPR). `lo` moves the window's LOWER edge, where `Z` rises
    going forward: lo > 0 leaves a "lower gap" [0, lo) where `Z` is LOW and A/B already
    read the window's count; lo < 0 a "lower overlap" [lo, 0) where `Z` is HIGH and A/B
    still read the count below. `hi` moves the UPPER edge the same way. A and B are
    unchanged. `test_the_index_edge_offset_axis_is_real` guards it."""
    if not present:
        return False, False, False           # three 100k pull-downs, cable absent
    lo, hi = index_edges
    if lo or hi:
        s = math.floor(position) % CPR
        a, b = [(0, 0), (1, 0), (1, 1), (0, 1)][s % 4]
        rel = (position - idx_start) % CPR
        z = (lo <= rel < idx_width + hi) or (lo < 0 and rel >= CPR + lo)
        return bool(a), bool(b), bool(z)
    # FLOOR, NOT int() (Task 9d Step 8g). `int()` truncates toward zero, so until Step 8g
    # every non-integer NEGATIVE shaft angle read one count higher than its position, and
    # the count containing shaft 0 was two counts wide ([-1, 1)). Only a PURGE takes the
    # shaft negative, so only purge-then-dose cases ever saw it; Step 8f's region map found
    # it as two odd cells (healthy doses of 3-4 revolutions after a PURGE, refused where
    # the shaft crossed 0).
    s = math.floor(position) % CPR
    a, b = [(0, 0), (1, 0), (1, 1), (0, 1)][s % 4]
    return bool(a), bool(b), bool(((s - idx_start) % CPR) < idx_width)


def rest_phase(shaft, idx_start):
    """Where the rotor is sitting, as a fraction of a revolution PAST the index. This is
    `p` in `_place_witness()`'s own closure, and the whole point of the index park is
    that it drives this to ~0 from wherever the operator let go. The count is labelled
    exactly as `encoder()` labels it (floor, Task 9d Step 8g), or the two would disagree
    about where a rotor parked by a PURGE is sitting."""
    return ((math.floor(shaft) - idx_start) % CPR) / float(CPR)


# ---------------------------------------------------------------------------
# ROTOR TRAJECTORIES -- the premises, made into objects a test can pick up.
#
# THE LESSON OF FIVE ROUNDS, IN ONE PARAGRAPH. Every defect that survived a round did so
# because the CHECK encoded the same mental model as the CLAIM, so the two failed
# together and the suite stayed green. The rotor model is the last place that was still
# true: round 2's `Bench.dose()` advanced the shaft by a non-negative amount, once per
# sub-tick, at a rate that changed only at a stall. That is three premises --
#
#   P-FORWARD   the rotor never turns backwards
#   P-UNIFORM   the rotor turns at one rate for the whole of a phase
#   P-EXACT     a stalled rotor is EXACTLY still
#
# -- and none of them was written down. `_place_witness()`'s closure needed only the
# weaker "the rotor cannot OUTRUN the step train", but the model enforced monotone motion
# instead, which is strictly stronger, and the difference is exactly the Critical fix
# round 3 closes: crossings are not monotone in rotation, so a rotor that rings across
# the index window produces revolution marks it never earned.
#
# A trajectory is `traj(t) -> shaft displacement in quadrature counts`, where `t` is the
# time since the dose started in commanded steps (1 ms each). Every factory below is
# named for the premise it keeps or breaks, and every premise-breaking one has a test.
# ---------------------------------------------------------------------------

def rotor_uniform(revolutions, stall_at=None, slip=0.0, coast=0.0, coast_steps=15):
    """KEEPS all three premises: forward, uniform, exact. The healthy rotor, plus the two
    faults that can be expressed without breaking any of them -- a proportional loss of
    ground (`slip`) and a dead stop at a commanded step (`stall_at`) -- plus `coast`, the
    load angle settling out over `coast_steps` after the step train stops.

    `coast_steps` IS A SEPARATE KNOB FROM THE IDLE TAIL AS OF FIX ROUND 3, and the
    separation is the point: round 2 spread the coast over the whole observation window,
    so a test could ask for a rotor that took 240 ms to settle 7 degrees of load angle
    without anyone noticing that is not a settling transient, it is a second dose. The
    board now has a deadline (the watchdog keeps counting while the line is HIGH), so how
    LONG the rotor takes to arrive is a real quantity and gets its own name."""
    steps = revolutions * STEPS_PER_REV
    limit = float(steps if stall_at is None else max(stall_at - 1, 0))

    def traj(t):
        d = min(t, limit) * COUNTS_PER_STEP * (1.0 - slip)
        if coast and t > steps:
            d += coast * CPR * min((t - steps) / float(coast_steps), 1.0)
        return d
    return traj


def rotor_ringing(revolutions, jam_at, amplitude, period, slip=0.0):
    """BREAKS P-FORWARD and P-EXACT. The rotor advances normally to `jam_at`, then jams
    and oscillates about that point with `amplitude` quadrature counts and a period of
    `period` commanded steps.

    THIS IS THE CRITICAL. A stepper that loses sync does not stop; it rings against the
    stator field. If the jam lands near the index -- which after a park is where EVERY
    dose starts -- each swing re-enters the one-count index window and produces another
    `Z` rising edge. Under the round-2 circuit every one of those was a revolution mark,
    so a rotor that turned 0.000 revolutions was certified as a complete dose at any N.
    """
    jam_t = float(max(jam_at - 1, 0))

    def traj(t):
        d = min(t, jam_t) * COUNTS_PER_STEP * (1.0 - slip)
        if t > jam_t:
            d += amplitude * math.sin(2.0 * math.pi * (t - jam_t) / period)
        return d
    return traj


def rotor_ratcheting(revolutions, creep, amplitude, period):
    """BREAKS P-FORWARD in the shape a jammed head is likeliest to break it: not a
    symmetric ring about a fixed point, but a rotor CREEPING forward at `creep` times the
    commanded rate with an oscillation superimposed, so it goes forward and falls back
    while making net progress. It never leads the commanded phase, so P-POWERED holds.

    This exists because `rotor_ringing` alone only exercises a sine about a stationary
    jam, and the question the fix has to answer is about ANY trajectory the physics
    allows, not about one family of them."""
    steps = revolutions * STEPS_PER_REV

    def traj(t):
        t = min(t, float(steps))
        base = t * creep
        osc = amplitude * math.sin(2.0 * math.pi * t / period) / COUNTS_PER_STEP
        return min(base + osc, t) * COUNTS_PER_STEP
    return traj


def rotor_backlash(revolutions, at, counts):
    """KEEPS the delivery, BREAKS P-FORWARD by exactly `counts` quadrature counts once.
    The rotor turns normally, gives back `counts` at commanded step `at` over four steps,
    takes it straight back, and finishes the full commanded rotation on time.

    THIS IS WHAT FIX ROUND 4 COSTS, expressed as a trajectory rather than as a worry. The
    direction samplers fire on ONE backward count boundary, so this is the knob that says
    where the line actually is: under one count nothing happens, at one count the dose
    faults. It is here so the threshold is a measured number in both directions rather
    than a claim that healthy rotors never reverse.

    `counts` IS THE BACKWARD EXCURSION ITSELF, not a rate: the rotor holds the position it
    had reached at `at` for eight commanded steps, dips `counts` below it and comes back,
    and then carries on at the commanded rate -- so it delivers the whole rotation eight
    commanded steps LATE, which is inside the lag budget and is what a real recovery looks
    like. TWO EARLIER DRAFTS OF THIS FUNCTION WERE WRONG IN THE SAME DIRECTION and both are
    worth recording. The first subtracted a ramp from the uniform trajectory, which against
    8 counts/step of commanded motion (400 PPR then) never went backwards at all and reported a clean
    sweep to 16 counts. The second made the lost ground up over the rest of the dose, which
    at N = 1 is an 8.7% overspeed -- so it arrived EARLY, landed under the 192-step floor,
    and was refused for a reason that had nothing to do with direction. A trajectory that
    probes one mechanism has to leave the others alone."""
    steps = revolutions * STEPS_PER_REV
    dwell = 8.0
    assert at + dwell < steps, "the backlash has to finish inside the dose"

    def traj(t):
        if t <= at:
            return t * COUNTS_PER_STEP
        if t <= at + dwell:
            return at * COUNTS_PER_STEP - counts * math.sin(
                math.pi * (t - at) / dwell)
        return min(t - dwell, float(steps)) * COUNTS_PER_STEP
    return traj


def rotor_resonant(revolutions, amplitude, period):
    """BREAKS P-UNIFORM, and breaks P-FORWARD only above a threshold this makes explicit.
    A stepper rotor in sync does not track the commanded phase smoothly -- it oscillates
    about it at its own natural frequency, tens to hundreds of hertz. This delivers the
    full rotation with that oscillation superimposed.

    The instantaneous velocity goes negative -- which is the only thing a direction decode
    can see -- exactly when `2*pi*amplitude/period` exceeds `COUNTS_PER_STEP`, i.e. when
    the oscillation's peak speed exceeds the commanded speed. That is the same statement as
    "the rotor is no longer in sync", and it is why a direction decode is not a threshold
    somebody chose: it fires on the physics, not on a number."""
    steps = revolutions * STEPS_PER_REV

    def traj(t):
        ring = amplitude * math.sin(2.0 * math.pi * min(t, steps) / period)
        if t > steps:
            ring *= max(0.0, 1.0 - (t - steps) / 15.0)
        return min(t, float(steps)) * COUNTS_PER_STEP + ring
    return traj


def rotor_leading(revolutions, excess):
    """BREAKS the closure's fact (a), "the rotor cannot outrun the step train": this one
    turns `excess` faster than commanded, so it arrives at each index crossing EARLY.

    A stepper under power cannot do this -- its rotor trails the field by the load angle,
    it never leads it -- so fact (a) is a physical premise, not a checked one. What this
    trajectory establishes is which way the circuit fails if the premise is ever wrong:
    an early arrival lands the crossing below the 192-step floor and is refused, so the
    board under-reports rather than over-reports. The margin is explicit -- 8 commanded
    steps, 4% -- and this rotor is run either side of it."""
    steps = revolutions * STEPS_PER_REV

    def traj(t):
        return min(t * (1.0 + excess), float(steps) * (1.0 + excess)) * COUNTS_PER_STEP
    return traj


def rotor_lagging(revolutions, lags):
    """KEEPS P-FORWARD and fact (a); BREAKS P-UNIFORM in the one way the 192-step floor
    actually cares about. `lags` gives the rotor's LAG behind the commanded phase, in
    commanded steps, at each revolution boundary (so `len(lags) == revolutions + 1` and
    `lags[0]` is 0, the rotor being parked and at rest when the dose starts).

    The gap between index crossings k and k+1 is exactly `200 + lags[k+1] - lags[k]`, so
    this is the trajectory that puts the floor's margin under test directly rather than
    hoping a burst pattern happens to land off a revolution boundary."""
    steps = revolutions * STEPS_PER_REV
    assert len(lags) == revolutions + 1 and lags[0] == 0

    def lag(t):
        t = min(max(t, 0.0), float(steps))
        k, frac = divmod(t, float(STEPS_PER_REV))
        k = int(k)
        if k >= revolutions:
            return float(lags[revolutions])
        return lags[k] + (lags[k + 1] - lags[k]) * frac / STEPS_PER_REV

    def traj(t):
        if t <= steps:
            return max(t - lag(t), 0.0) * COUNTS_PER_STEP
        # the step train has stopped; the remaining lag settles out over 15 steps
        settled = min((t - steps) / 15.0, 1.0)
        return (steps - lag(steps) * (1.0 - settled)) * COUNTS_PER_STEP
    return traj


def rotor_bursty(revolutions, off_steps, cycle):
    """BREAKS P-UNIFORM while keeping fact (a): the rotor stands still for `off_steps` at
    the start of every `cycle` commanded steps and then catches back up, exactly, by the
    end of it. It therefore lags the commanded phase by between 0 and `off_steps` at all
    times, never leads it, and delivers the full commanded rotation.

    Nothing in the closure depends on uniformity -- but the 192-step floor is a statement
    about the gap between consecutive crossings, and that gap is `200 + (the change in
    lag across the revolution)`. So this trajectory is what puts a number on the floor's
    margin: a lag swing inside 8 commanded steps completes, and one outside it faults."""
    steps = revolutions * STEPS_PER_REV
    on_steps = float(cycle - off_steps)

    def traj(t):
        t = min(t, float(steps))
        whole, frac = divmod(t, float(cycle))
        if frac <= off_steps:
            moved = whole * cycle
        else:
            moved = whole * cycle + (frac - off_steps) * cycle / on_steps
        return min(moved, t) * COUNTS_PER_STEP
    return traj

class Bench:
    """One powered board plus one rotor, held across primes and doses so that back-to-back
    behaviour, a carried-over rotor phase and the index park are expressible rather than
    assumed away.

    `park=True` (the default) runs the start-of-session PRIME the board now needs: power
    on, hold PRIME, let go at `release_phase`, and let the board's own PARK latch take the
    head to the index. `park=False` leaves the board exactly as power-on left it, which is
    a state in which NO dose may be certified -- see
    `test_a_dose_before_the_first_prime_cannot_be_certified`.

    WHAT THIS HARNESS DRIVES, AND WHAT IT NO LONGER DECIDES FOR ITSELF (fix round 3). The
    inputs are the two panel switch NODES (`PRIME_RAW`/`PURGE_RAW`, which idle HIGH and
    are pulled LOW while held), the power-on RC (`POR_RC_RAW`), `DOSE_ACTIVE`, `STEP` and
    the three encoder channels. `PRIME_ACTIVE`, `PURGE_ACTIVE`, `POR`, `POR_N` and -- the
    one that matters -- `DIR` are now OUTPUTS of the simulated 74HC14, read back rather
    than supplied. The rotor turns whichever way `DIR` said at the step's STEP edge, as the
    translator latches it (Task 9d Step 8g; until then "at that instant", which let a
    modelled rotor turn round partway through a step), so a park's direction is the
    board's decision and not this file's opinion of it.

    `rotor_lag` IS THE AXIS TASK 9d STEP 8g's FIX ADDS (see `ROTOR_LAGS` below the class).
    Every position this harness commands -- a step of the park's train, a dose trajectory,
    a settle between doses -- is `self.commanded`, and the rotor the encoder reads,
    `self.shaft`, answers it `rotor_lag` sub-ticks later: a pure transport delay, the
    rotor following its commanded trajectory late. `DIR` is still latched at the
    electrical STEP edge, so a lag moves where the rotor is relative to the step clock and
    nothing else. At the default 0, `self.shaft` IS `self.commanded`, sub-tick for
    sub-tick, so no result committed before the axis existed can move.
    """

    def __init__(self, graph, idx_start, encoder_present=True, park=True,
                 release_phase=0.0, hold_revs=1.0, idx_width=IDX_WIDTH, rest_offset=0.0,
                 rotor_lag=0, index_edges=(0.0, 0.0), stall_clear=False):
        self.sim = Sim(graph)
        self.idx_start = idx_start
        self.present = encoder_present
        self.idx_width = idx_width
        # THE INDEX-EDGE OFFSET AXIS (Task 9d Step 8g, NB; see `encoder()`): where `Z`'s two
        # edges sit against the A/B count boundaries, in counts. (0, 0) is every test before it.
        self.index_edges = (float(index_edges[0]), float(index_edges[1]))
        # THE AXIS FIX ROUND 4 ADDS, AND THE REASON IT IS AN INPUT RATHER THAN A RESULT.
        # Every commanded step moves the shaft exactly COUNTS_PER_STEP quadrature counts,
        # and the park stops on a STEP boundary -- so the shaft's position modulo one
        # commanded step is an INVARIANT of the whole session, fixed at power-on by where
        # the rotor physically happened to be sitting relative to the encoder's zero. It
        # is a property of the assembly. Nothing on the board sets it, nothing reads it,
        # and no prime or purge can change it.
        # It is also what decides whether a ring is blind (fix round 3's own measurement:
        # the same 3.1 Hz ring certifies 0.0000 revolutions at one offset and faults at
        # another), and until this round it was not an axis at all -- every Bench in the
        # suite started at shaft 0, so the 2280-configuration sweep visited exactly TWO
        # of its values, both of them integers, and both only because the two index
        # alignments are one count apart. `test_the_rest_offset_axis_is_real` is the
        # guard that stops it collapsing back.
        self.shaft = float(rest_offset)
        # THE ROTOR-LAG AXIS (Task 9d Step 8g's fix). Until it, the rotor reached every
        # commanded position in that position's own sub-tick, so a step's motion and the
        # STEP edge that commanded it were simultaneous. A real rotor answers a step
        # mechanically, by its load angle -- a sizeable fraction of a step, which is 3 to
        # 29 sub-ticks here -- and the one-count index window's transit then lands at a
        # phase of the step clock that the instant rotor never produced: about one rest
        # offset in eight has its final transit STRADDLE a STEP_CLK edge
        # (`test_the_rotor_lag_axis_is_real`). Step 8g's candidate W looked free of cost
        # on every stop-ring run because no transit ever straddled, and on a lagging rotor
        # it was not (Step 8g report, fix round 1).
        # `self.commanded` is where the harness has told the rotor to be; the FIFO holds
        # the last `rotor_lag` commanded positions, and `self.shaft` is the oldest.
        assert rotor_lag >= 0 and rotor_lag == int(rotor_lag), rotor_lag
        self.rotor_lag = int(rotor_lag)
        self.commanded = self.shaft
        self._answering = collections.deque([self.shaft] * self.rotor_lag)
        self.prime_raw = True          # switch node idles HIGH (10k pull-up)
        self.purge_raw = True
        a, b, z = encoder(self.shaft, idx_start, encoder_present, idx_width,
                          self.index_edges)
        # DOSE_DONE_CLK is the dose down-counter's ~BO: a LEVEL, LOW between normal doses (count zero,
        # DOWN LOW) and HIGH from a dose's load until its last counted step (NOTE9), not a pulse. The
        # harness counts the dose itself (`Bench.dose`), so it holds DOSE_DONE_CLK HIGH -- the level
        # it has throughout a dose -- and reads the board's DOSE_END_N, which is then the ARM gate
        # (Step 9p; ruling R-L103).
        # ARM_SW is the supervisor's, asserted throughout here. Since Step 9t it is a term of
        # DOSE_END_N (through ARM), so it has to be driven: LOW, it would end every dose.
        self.sim.tick(POR_RC_RAW=False, DOSE_ACTIVE=False, STEP=False, STEP_CLK=False,
                      PRIME_RAW=True, PURGE_RAW=True, DOSE_DONE_CLK=True, ARM_SW=True,
                      ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z)
        assert self.sim.net["POR"] is True and self.sim.net["POR_N"] is False, (
            "the modelled inverter package did not produce POR/POR_N from POR_RC_RAW"
        )
        self.sim.tick(POR_RC_RAW=True)
        assert self.sim.net["DOSE_PULSE"] is False, (
            "DOSE_PULSE is not LOW after power-on reset -- the armed-idle baseline of "
            "§2.2 is the whole basis of the dose/config encoding, and a board that comes "
            "up with it HIGH reads as a permanent fault once armed. Fix round 2 added a "
            "fourth input (HOMED) to the completion gate, which reads LOW at power-on by "
            "design, so this latch no longer gets its power-up clear from that gate -- it "
            "gets it from POR_N's own rising edge on the flip-flop's clock"
        )
        assert self.sim.net["HOMED_N"] is True, (
            "the HOMED latch reads 'started at the index' at power-on. The rotor's phase "
            "is unknown at power-up, and a board that claims otherwise certifies its "
            "first dose against a start position it never observed"
        )
        assert self.sim.net["DIR"] is True, (
            "DIR is not the forward (dose) direction at power-on"
        )
        # `stall_clear` (Step 9p): THE OTHER POWER-UP. In this harness the stall latch reads SET
        # after power-on, every board and every NEAR seed (`test_near_s_power_up_state_is_safe_
        # either_way`), and since the stall hold a SET latch closes the ARM gate: no dose can start
        # before the first PRIME. The latch itself is cleared during POR (~RD = RUN_PERMIT =
        # NOR3(PRIME_ACTIVE, PURGE_ACTIVE, POR)); it comes up set only because a trip (STALL_S_N) is
        # still asserted as POR releases -- here the four direction samplers' seeded power-up state,
        # which has no POR (spec Sec.6.1, consequence 2; review 1, M-1). A real board's samplers can
        # equally come up at their forward values, so it can come up with the stall latch clear, the
        # gate open and HOMED still LOW. That is the state in which HOMED, not the hold, is what
        # refuses an unhomed dose, and the tests of HOMED's refusal run in it. (NEAR is left as it
        # came up: with the rotor in the index window, Z holds it set.)
        if stall_clear:
            for net, hold in SAMPLER_HOLD.items():
                ref, m = dff_unit(graph, net)
                unit = 1 if m["Q"] == "5" else 2
                q = hold == "S"                       # the value a disarmed sampler is held at
                self.sim.ff[(ref, unit)] = (q, not q)
            ref, m = dff_unit(graph, "STALL_N")
            self.sim.ff[(ref, 1 if m["Q"] == "5" else 2)] = (False, True)
            self.sim.tick()
            assert self.sim.net["STALL_N"] and self.sim.net["ARM_GATE_X"], (
                "the board did not stay clear after a clear power-up")
            assert self.sim.net["HOMED_N"] is True
        if park:
            self.park_steps = self.prime(release_phase=release_phase, hold_revs=hold_revs)

    # -- primitives ----------------------------------------------------------
    @property
    def direction(self):
        """+1 or -1, READ OUT OF THE BOARD. `DIR` HIGH is the dose (forward) direction."""
        return 1.0 if self.sim.net["DIR"] else -1.0

    def _sub(self, clk_high, gated, dose_active, commanded):
        """One sub-tick. `clk_high` is the FREE-RUNNING step clock -- it toggles whether
        or not the head is being driven, because the 74HC4060 does not stop -- and
        `gated` is whether this sheet's own AND/OR tree is letting it through to `STEP`.
        Fix round 3 needs the distinction: the watchdog's clock is
        `STEP OR (STEP_CLK AND DOSE_PULSE)`, so a harness that only ever drove `STEP`
        would silently remove the completion deadline it is supposed to be testing.

        `commanded` is where the rotor is told to be in this sub-tick. The encoder reads
        where it IS: the same position at `rotor_lag` 0, and the position commanded
        `rotor_lag` sub-ticks ago otherwise. Every caller computes its next position from
        `self.commanded`, never from `self.shaft`: a rotor that is still answering the last
        step must not make the harness command the next one from where it has got to."""
        self.commanded = commanded
        if self.rotor_lag:
            self._answering.append(commanded)
            self.shaft = self._answering.popleft()
        else:
            self.shaft = commanded
        a, b, z = encoder(self.shaft, self.idx_start, self.present, self.idx_width,
                          self.index_edges)
        self.sim.tick(STEP_CLK=clk_high, STEP=(clk_high and gated),
                      ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                      DOSE_ACTIVE=dose_active,
                      PRIME_RAW=self.prime_raw, PURGE_RAW=self.purge_raw)
        return self.sim.net["DOSE_PULSE"]

    def _one_step(self):
        """One commanded step of the PRIME/PURGE bypass train: STEP HIGH for the first
        half of the period, LOW for the second, DOSE_ACTIVE low throughout, the rotor
        taking the whole step in the direction the board asked for AT THIS STEP'S STEP
        EDGE.

        WHY `DIR` IS READ ONCE, AT THE EDGE (Task 9d Step 8g). The translator is a '191
        synchronous up/down counter (SN74HC191, `gen_juicer_drive.py`): CLK <- STEP
        directly, D/U <- DIR directly, and its outputs -- the motor's phase -- change only
        at a rising CLK edge. TI SCLS121D (SN74HC191, rev. Oct 2003), read for this:
        "Change at the control (CTEN and D/U) inputs that modifies the operating mode have
        no effect on the contents of the counter until clocking occurs", with D/U setup
        41 ns before CLK rising and hold 5 ns (4.5 V, 25 C). So the rotor finishes each
        step in the direction D/U had at that edge, whatever `DIR` does afterwards. Until Step 8g this method read `DIR` on
        every sub-tick, so when a PURGE park's last crossing cleared `PARK` (and with it
        `PARK_REV`, so `DIR` went forward) partway through a step, the modelled rotor
        turned round for the rest of that step -- a reversal the board cannot command.
        It hid where a PURGE really leaves the rotor: up to three counts (a step less one) BEHIND the index
        window, not on it."""
        d = self.direction                  # D/U as the translator samples it, at STEP's rise
        for sub in range(NSUB):
            self._sub(sub < NSUB // 2, True, False,
                      self.commanded + d * COUNTS_PER_STEP / NSUB)

    # -- operations ----------------------------------------------------------
    def prime(self, release_phase=0.0, hold_revs=1.0, purge=False, max_park=400,
              hold_steps=None):
        """Hold PRIME (or PURGE) until the rotor sits `release_phase` revolutions past the
        index, release it, then let the board's own PARK latch run the step train on.
        `hold_steps` overrides the phase-seeking entirely and holds the button for exactly
        that many commanded steps -- which is what a TAP is, and what round 2's stranding
        defect needed to be expressed at all.

        Returns the number of commanded steps the PARK itself ran for -- 0 if the release
        happened to land within one step of a crossing, up to a revolution otherwise, and
        `max_park` only if the park never ended, which is a failure.
        """
        if purge:
            self.purge_raw = False
        else:
            self.prime_raw = False
        self.sim.tick(PRIME_RAW=self.prime_raw, PURGE_RAW=self.purge_raw)
        direction = self.direction          # the board's, not ours
        assert direction == (-1.0 if purge else 1.0), (
            f"the board drove DIR the wrong way for a {'PURGE' if purge else 'PRIME'}"
        )
        if hold_steps is None:
            target = (self.idx_start + release_phase * CPR) % CPR
            delta = ((target - self.commanded) * direction) % CPR
            hold = int(round((delta + hold_revs * CPR) / COUNTS_PER_STEP))
        else:
            hold = hold_steps
        for _ in range(hold):
            self._one_step()
        self.prime_raw = self.purge_raw = True
        self.sim.tick(PRIME_RAW=True, PURGE_RAW=True)
        parked = 0
        self.park_travel = 0.0
        self.park_dirs = set()
        while self.sim.net["PARK"] and parked < max_park:
            self.park_dirs.add(self.direction)
            before = self.shaft
            self._one_step()
            self.park_travel += self.shaft - before
            parked += 1
        return parked

    def dose(self, revolutions, rotor=None, stall_at=None, slip=0.0, idle_tail=300,
             coast=0.0, coast_steps=15, prime_at=None, purge_at=None, max_wall=None):
        """One dose. `rotor` is a trajectory (see the ROTOR TRAJECTORIES block above);
        when it is omitted the premise-keeping `rotor_uniform` is built from `stall_at`,
        `slip` and `coast`, which is exactly what every round-2 caller meant.

        WHY THE DOSE WINDOW IS COUNTED THE WAY IT IS (FIX ROUND 5) -- READ THIS BEFORE
        CHANGING IT BACK. Rounds 2-4 drove `DOSE_ACTIVE` HIGH for exactly `200N`
        WALL-CLOCK commanded steps. The board does not do that. The dose down-counter
        counts `GATED_STEP = STEP_CLK AND ARM AND DOSE_ACTIVE` with
        `ARM = RUN_PERMIT AND PARK_N AND ARM_SW` (_place_control_logic(); AND STALL_N since
        Step 9p, which also ends the dose: see the loop below), so **a button
        press FREEZES the dose counter** -- `RUN_PERMIT` goes LOW while the button is
        held and `PARK_N` goes LOW for the park that follows -- and `DOSE_ACTIVE` stays
        HIGH until the head has actually been commanded its `200N` steps. Every
        `prime_at`/`purge_at` case in this file therefore ran on a timeline the board
        cannot produce: the dose "ended" during the park, and the delivered-rotation
        figure one of them reported (0.0005 rev) was an artefact of the window closing
        while the counter was standing still, not a board behaviour.
        So the dose window is now counted in DOSE STEPS CONSUMED, and `RUN_PERMIT` and
        `PARK_N` are read OUT OF THE BOARD to decide whether this sub-tick consumed one:
        exactly the two terms of `ARM` this sheet produces. `prime_at`/`purge_at` are in
        dose steps consumed -- what the board counts -- and the button is then held for
        ten WALL-CLOCK steps, because an operator holds a button for a DURATION while the
        counter is frozen underneath them.
        `rise`/`fall` stay in WALL-CLOCK steps from the dose's start, which is the
        physical timeline a scope would see, and which is identical to the old meaning in
        every case where no button is pressed (then `consumed == wall` exactly).

        `prime_at` AND `purge_at` BOTH MOVE THE HEAD, and `prime_at` did not until fix
        round 5. Round 4's docstring for this method said in as many words that a
        mid-flight PRIME "deliberately does not" move the head, while
        `test_a_dose_contaminated_by_a_mid_flight_prime_is_not_certified` described a
        prime that does -- a prime that does not prime is not a prime, and the one real
        thing a mid-dose button does to the welfare count is run the head UNCOUNTED. It
        now runs in the board's own `DIR` for as long as the button or its park holds the
        step train, forwards for a PRIME and backwards for a PURGE.

        Returns (rise, fall, turned): the two edges in WALL-CLOCK commanded steps from
        this dose's start, and the NET rotation this dose produced, in revolutions."""
        if rotor is None:
            rotor = rotor_uniform(revolutions, stall_at=stall_at, slip=slip, coast=coast,
                                  coast_steps=coast_steps)
        else:
            assert stall_at is None and slip == 0.0 and coast == 0.0, (
                "pass a trajectory or the uniform-rotor shorthand, not both"
            )
        start_shaft = self.commanded     # == self.shaft at rotor_lag 0
        uncounted = 0.0
        steps = revolutions * STEPS_PER_REV
        was_high = self.sim.net["DOSE_PULSE"]
        self.sim.tick(DOSE_ACTIVE=True)
        rise = fall = None
        consumed = 0.0
        # `phase` is the argument the TRAJECTORY is a function of, and it is NOT the same
        # quantity as `consumed`. It advances on every sub-tick in which the head is not
        # being driven by the PRIME/PURGE bypass instead -- so it keeps running through
        # the IDLE TAIL, where there is no step train at all but a lagging rotor is still
        # catching up and a jammed one is still ringing. "Late, not absent" is a statement
        # about exactly that interval. `consumed` stops at `steps`; `phase` does not.
        phase = 0.0
        pressed_at = None
        tail_left = idle_tail
        # WHAT THE MID-DOSE BUTTON CASES ACTUALLY HAVE TO OBSERVE (fix round 5). Whether
        # a stall is latched does not separate the placed board from the board with
        # `REV_ARM`'s `PARK_N` term removed -- BOTH latch one, and on the placed board it
        # is the early-crossing trip doing it, which is correct behaviour for a dose
        # somebody purged in mid-flight. What separates them is WHERE THE HEAD STOPS:
        # with `PARK_N` the purge's index park runs to completion, and without it the
        # samplers fire on the purge's own deliberate reverse, `STALL` clears `PARK`, and
        # the park is aborted within a step or two of the button coming up -- leaving the
        # head off the index. So the harness records the park, not just the latch.
        self.dose_park_steps = 0          # wall-clock steps for which PARK was set
        self.park_end_offset = None       # counts from the index when PARK last cleared
        park_was = self.sim.net["PARK"]
        # The ceiling is a harness guard, not a board behaviour: a frozen dose counter
        # plus a park that can run for up to 255 commanded steps has to terminate
        # somewhere. `self.dose_wall` reports what it actually took, so a case that
        # silently hit the ceiling is visible rather than quietly truncated.
        if max_wall is None:
            max_wall = steps + idle_tail + 600
        # The direction the translator latched at the most recent STEP edge (Task 9d Step
        # 8g; see `_one_step`). A bypass step moves the head this way for the whole step.
        step_dir = self.direction
        step_was = False
        bypass_step = False     # the step in progress began on a BYPASS (button/park) edge
        buttons_were = (self.prime_raw, self.purge_raw)
        wall = 0
        # STEP 9p: A CLOSED ARM GATE ENDS THE DOSE. The dose latch's reset is DOSE_END_N =
        # AND(DOSE_DONE_CLK, ARM_GATE_X) (U208 unit 2; ruling R-L103), so once the board's
        # DOSE_END_N reads LOW the dose is over, its remainder abandoned, and it never restarts.
        # The harness holds DOSE_DONE_CLK HIGH (it counts the dose itself), so here DOSE_END_N is
        # the gate: a latched stall, a PRIME or PURGE, or the park they start. Read out of the
        # board, as ARM is: a board without the hold has no DOSE_END_N and reads HIGH here.
        # `abandoned_by` says which of the gate's terms was LOW when it happened.
        self.abandoned_at = self.abandoned_by = None
        # Whether the ARM gate was open when DOSE_PULSE fell: a fall behind a closed gate is not on
        # the witness line (the mux shows the disarmed CFG_PULSE), so it certifies nothing.
        self.fall_gate_open = None
        while wall < max_wall:
            wall += 1
            if self.abandoned_at is None and not self.sim.net.get("DOSE_END_N", True):
                self._abandon(consumed)
            in_dose = consumed < steps and self.abandoned_at is None
            for at, attr in ((prime_at, "prime_raw"), (purge_at, "purge_raw")):
                if at is None:
                    continue
                if pressed_at is None and consumed >= at:
                    pressed_at = wall
                setattr(self, attr, not (pressed_at is not None
                                         and pressed_at <= wall < pressed_at + 10))
            # A BUTTON CHANGE IS APPLIED BEFORE THE STEP EDGE IT CAUSES (Task 9d Step 8g),
            # as `prime()` has always ticked its press before stepping. A press lands at a
            # random phase of the free-running step clock. In the common case it lands
            # while STEP_CLK is LOW, and the next bypass edge, up to half a period later,
            # samples the press's own `DIR`. Applying the press inside the same tick as that
            # edge, with `DIR` latched from before the tick, made a PURGE's first held step
            # run FORWARD every time. The board can do that, but only for a press that
            # lands while STEP_CLK is HIGH: the bypass edge is then produced by the press
            # itself, five gate stages behind it, while `DIR` is two (PURGE_RAW -> PARK_REV
            # -> DIR), so `DIR` leads STEP by about 20 ns at typ -- short of the '191's
            # 41-51 ns D/U setup. Step 8g's review moved the press to sub-ticks 1, 8 and 20
            # after the edge over 96 mid-dose cases: no verdict moved, only park lengths,
            # by 1-2 steps. So this models the common case and hides no certify-direction
            # one.
            if (self.prime_raw, self.purge_raw) != buttons_were:
                self.sim.tick(PRIME_RAW=self.prime_raw, PURGE_RAW=self.purge_raw)
                buttons_were = (self.prime_raw, self.purge_raw)
            for sub in range(NSUB):
                # The two step sources, exactly as the control row builds them:
                #   bypass     = PRIME_BYPASS_STEP = STEP_CLK AND (PRIME OR PURGE OR PARK)
                #   dose_step  = GATED_STEP        = STEP_CLK AND ARM AND DOSE_ACTIVE,
                #                with ARM = ARM_GATE_X AND ARM_SW (ARM_SW is the
                #                supervisor's and is asserted throughout here), and since
                #                Step 9p ARM_GATE_X = RUN_PERMIT AND PARK_N AND STALL_N.
                # Both are READ OUT OF THE BOARD rather than assumed: `PARK` and
                # `ARM_GATE_X` are nets of the simulated netlist.
                if self.abandoned_at is None and not self.sim.net.get("DOSE_END_N", True):
                    self._abandon(consumed)           # the latch resets within the sub-tick
                    in_dose = False
                bypass = (not self.prime_raw or not self.purge_raw
                          or self.sim.net["PARK"])
                armed = self.sim.net["ARM_GATE_X"]
                dose_step = in_dose and armed
                gated = dose_step or bypass
                # `DIR` AS THE TRANSLATOR LATCHED IT (Task 9d Step 8g). `STEP` is
                # `clk_high AND gated` below; at its rising edge the '191 samples D/U, and
                # its outputs do not change again until the next one. Read before this
                # sub-tick's own tick, which is the level D/U had going into the edge.
                step_now = sub < NSUB // 2 and gated
                if sub == 0:
                    bypass_step = False
                if step_now and not step_was:
                    step_dir = self.direction
                    bypass_step = bypass
                step_was = step_now
                # A BYPASS STEP IS FINISHED IN ITS LATCHED DIRECTION (Task 9d Step 8g review
                # 1, M1). When a park ends partway through a step during a dose -- `PARK`
                # clears on the index crossing -- `bypass` goes False for the rest of that
                # step, but the translator has already taken it, so the rotor completes it
                # the way `DIR` stood at its edge. Until this, the rest of that step took the
                # forward dose trajectory instead: the same turn-round `_one_step` used to
                # make, at a mid-dose park's end.
                finishing = bypass_step and not bypass
                # A BYPASS STEP MOVES THE HEAD UNCOUNTED, in the board's own direction --
                # forwards for a PRIME and its park, backwards for a PURGE and its park.
                # The offset accumulates ON TOP of the dose trajectory so the dose
                # resumes from wherever the button left the rotor rather than teleporting
                # back onto the commanded curve. Until Step 8g this read `DIR` on every
                # sub-tick instead of at the step's edge.
                if bypass or finishing:
                    uncounted += step_dir * COUNTS_PER_STEP / NSUB
                elif self.abandoned_at is None:
                    # Step 9p: a dose the stall hold ended issues no more steps, so its
                    # commanded curve stops where the counter stopped.
                    phase += 1.0 / NSUB
                if dose_step:
                    consumed += 1.0 / NSUB
                high = self._sub(sub < NSUB // 2, gated, in_dose,
                                 start_shaft + rotor(phase) + uncounted)
                now = wall - 1 + sub / NSUB
                if rise is None and high and not was_high:
                    rise = now
                elif (rise is not None or was_high) and fall is None and not high:
                    fall = now
                    self.fall_gate_open = self.sim.net["ARM_GATE_X"]
                park_now = self.sim.net["PARK"]
                if park_was and not park_now:
                    self.park_end_offset = (self.shaft - self.idx_start) % CPR
                park_was = park_now
            if self.sim.net["PARK"]:
                self.dose_park_steps += 1
            if not in_dose:
                tail_left -= 1
                if tail_left <= 0:
                    break
        self.dose_wall = wall
        self.prime_raw = self.purge_raw = True
        return rise, fall, (self.shaft - start_shaft) / CPR

    def _abandon(self, consumed):
        """Record the dose's end by the gate (Step 9p): where, and which term closed it."""
        net = self.sim.net
        assert net["ARM_GATE_X"] is False, (
            "DOSE_END_N fell with the ARM gate open: something other than the gate ended the dose")
        self.abandoned_at = consumed
        self.abandoned_by = ("stall" if not net["STALL_N"] else
                             "button" if not net["RUN_PERMIT"] else
                             "park" if net["PARK"] else "unknown")

    def idle(self, steps=50):
        """The 50 ms minimum LOW between dose pulses (§3.1): DOSE_ACTIVE low, no STEP."""
        for _ in range(steps):
            for sub in range(NSUB):
                self._sub(sub < NSUB // 2, False, False, self.commanded)

    def turn_by_hand(self, revolutions):
        """PREMISE P-POWERED, VIOLATED. Every bound in the closure rests on the rotor
        being under power and therefore unable to lead the commanded phase. A shaft
        somebody turns with the drive off is outside all of them, and
        `_place_witness()`'s "WHAT THIS DOES NOT CERTIFY" says so. This exists so that
        statement is a measured one."""
        target = self.commanded + revolutions * CPR
        n = max(int(abs(revolutions) * CPR * 4), 1)
        for i in range(1, n + 1):
            self._sub(i % 2 == 0, False, False,
                      self.commanded + (target - self.commanded) / (n - i + 1))


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def run_dose(graph, revolutions, idx_start, **kw):
    bench_kw = {k: kw.pop(k) for k in ("encoder_present", "park", "release_phase",
                                       "hold_revs", "rest_offset", "stall_clear") if k in kw}
    run_dose.last = Bench(graph, idx_start, **bench_kw)
    return run_dose.last.dose(revolutions, **kw)


def trajectory_ran(bench, by=("stall",)):
    """Whether `bench`'s last dose ran its whole step train, so that its rotor trajectory's own
    check (the turn it scripts) applies. Step 9p (BL-45; ruling R-L103): a closed ARM gate holds a
    dose (it never starts) or ends it (`DOSE_END_N`); either way no further step is commanded and
    the rotor stops where the trajectory had reached, so `turned` is not the scripted turn. Such a
    dose can never be certified: every caller still asserts the refusal.

    A dose that did not run must have been ended by the gate, and by one of the terms in `by`:
    the STALL latch unless the caller says otherwise (review 1, M-8). So a self-check this skips
    is skipped only because the stall the case is about held or ended the dose, never because
    something else stopped the step train. `test_trajectory_ran_is_true_for_a_healthy_dose` is
    the control: a healthy dose runs its train and turns exactly one revolution."""
    if bench.abandoned_at is None:
        return True
    assert bench.abandoned_by in by, (
        f"the dose was ended at {bench.abandoned_at} by {bench.abandoned_by!r}, not by {by}")
    return False


def test_trajectory_ran_is_true_for_a_healthy_dose(graph):
    """trajectory_ran's control (Step 9p review 1, M-8): a healthy uniform dose runs its whole
    train, is certified, and turns exactly the revolution it scripts -- so the guard it puts on the
    self-checks can be True, and the check behind it can bind."""
    _rise, fall, turned = run_dose(graph, 1, ALIGNED_ON)
    assert trajectory_ran(run_dose.last)
    assert fall is not None
    assert turned == pytest.approx(1.0, abs=1e-9)


_OLD_GATE_BOARDS = {}


def old_gate_board(graph):
    """The placed board with U208 pin 2 moved off STALL_N: ARM_GATE_X = RUN_PERMIT AND PARK_N, the
    gate as it was before Step 9p, with no stall term (tests/test_stall_hold.py's `old_gate`, which
    ties it to +5V). Here it goes to RUN_PERMIT instead, the same logic (ARM_PERMIT_PARK already has
    RUN_PERMIT in it), because `Sim` models only the parts on the witness stage's nets and U208 with
    no STALL_N would drop out of it. A latched
    stall then neither holds nor ends a dose, so a case whose stall the placed board holds can run
    its scripted motion here, and the witness's own refusal of it is exercised again (Step 9p
    review 1, M-8). Cached per graph: a deep copy of the netlist is not free."""
    key = id(graph)
    if key not in _OLD_GATE_BOARDS:
        g = copy.deepcopy(graph)
        old = g.pin_net[("U208", "2")]
        g.pin_net[("U208", "2")] = "RUN_PERMIT"
        g.net_pins[old] = [rp for rp in g.net_pins[old] if rp != ("U208", "2")]
        g.net_pins.setdefault("RUN_PERMIT", []).append(("U208", "2"))
        _OLD_GATE_BOARDS[key] = (graph, g)
    return _OLD_GATE_BOARDS[key][1]


# THE REST OFFSET, AS AN AXIS. The shaft's position modulo one commanded step is fixed by
# the assembly and nothing on the board can change it; see `Bench.__init__`. A PRIME's
# forward park leaves the rotor `rest_offset` counts past the index window's start, and a
# PURGE's reverse park finishes its last step backwards and leaves it in the window (offset
# under one count) or `4 - floor(rest_offset)` counts BEHIND it, so the two operations
# sample the rotor's rest from opposite sides of the window and both have to be swept.
# (Until Task 9d Step 8g this said a PURGE left `-rest_offset`. That was the harness
# turning the rotor round mid-step, not the board: see `Bench._one_step`.)
# SINCE STEP 9n A STEP IS 4 COUNTS (the Boxer's 200 PPR; 8 at the AMT112S's 400), so the rests
# are the half counts of [0, 4). A rest of 4 or more is the same shaft one step on.
REST_OFFSETS = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]
REST_OFFSETS_COARSE = [0.0, 0.5, 1.0, 2.0, 2.5, 3.5]
# Sixteen rests at the centre of each quarter-count, so none sits on a count boundary.
REST_OFFSETS_UNIFORM = [(i + 0.5) / 4.0 for i in range(16)]

# THE ROTOR LAG, AS AN AXIS (Task 9d Step 8g's fix): how many sub-ticks after the STEP edge
# that commands a position the rotor reaches it (`Bench(rotor_lag=...)`). 0, a quarter, a
# half and three quarters of a commanded step. A loaded stepper trails its field by its load
# angle, a sizeable fraction of a step, so 0 -- every test written before this axis -- is
# the one value a real rotor does not have. `test_the_rotor_lag_axis_is_real` guards it.
ROTOR_LAGS = [0, 8, 16, 24]


# ---------------------------------------------------------------------------
# Guards that make the two axes hard to collapse. Each of them has hidden a Critical
# exactly once, which is why both are asserted rather than merely used.
# ---------------------------------------------------------------------------

def test_the_two_alignments_are_actually_different():
    """`ALIGNED_ON` and `ALIGNED_BEFORE` are one quadrature count apart and sit on
    OPPOSITE sides of the boundary that decides whether `ENCODER_Z` is HIGH while the
    rotor sits at shaft angle 0. Round 1's Critical lived on exactly that boundary."""
    _a, _b, z_on = encoder(0.0, ALIGNED_ON)
    _a, _b, z_before = encoder(0.0, ALIGNED_BEFORE)
    assert z_on is True and z_before is False, (
        "the two alignments no longer straddle the boundary that decides whether Z is "
        "HIGH at a given shaft angle, so the suite has stopped covering the case that "
        "hid the first build's disabled stall watchdog"
    )
    assert (ALIGNED_ON - ALIGNED_BEFORE) % CPR == IDX_WIDTH


def test_the_release_phase_sweep_is_actually_a_circle():
    """THE AXIS ROUND 1 DID NOT HAVE. `RELEASE_PHASES` must cover the whole revolution,
    not a neighbourhood of zero: round 1's sweep ran two points 1/800 of a revolution
    apart and reported 0.0000% under-delivery while the circuit certified 46.5% at
    p = 0.47. A sweep clustered near zero is how that happened; this test refuses one."""
    assert min(RELEASE_PHASES) < 0.05 and max(RELEASE_PHASES) > 0.9, (
        "RELEASE_PHASES no longer spans the circle"
    )
    assert len(RELEASE_PHASES) >= 12
    gaps = [b - a for a, b in zip(RELEASE_PHASES, RELEASE_PHASES[1:])]
    assert max(gaps) <= 0.1, (
        f"the release-phase sweep has a {max(gaps):.2f}-revolution hole in it; round 1's "
        f"defect sat in a hole of exactly this kind"
    )
    assert any(0.4 < p < 0.5 for p in RELEASE_PHASES_COARSE), (
        "the coarse sweep no longer visits the phase at which round 1 mis-certified"
    )


@pytest.mark.parametrize("purge", [False, True])
def test_the_rest_offset_axis_is_real(graph, purge):
    """THE AXIS FIX ROUND 4 ADDS, guarded the way the other two are, and for the same
    reason: it has hidden something exactly once.

    Round 3 measured the P-RING blind set at 10 of 2280 configurations and said, in the
    same paragraph, that whether a ring is blind turns on the rotor's sub-count rest
    offset -- a quantity no axis in that sweep varied. Both statements were true and
    together they said the number was meaningless. The offset only moved at all because
    the sweep ran doses in SEQUENCE and a ring trajectory leaves the shaft at a fractional
    position; nothing chose it.

    This asserts the two facts the axis rests on. First, the offset is exactly
    `rest_offset` modulo one commanded step after either park. Second, it SURVIVES the
    park, which is what makes it a property of the assembly rather than of the operator:
    every commanded step is exactly `COUNTS_PER_STEP` counts and the park stops on a step
    boundary, so nothing the board can do changes it.

    THE PURGE HALF WAS REWRITTEN AT TASK 9d STEP 8g, because it asserted the harness's
    error rather than the board. It required `-rest_offset` after a PURGE. That value was
    the per-sub-tick `DIR` read in `Bench._one_step()`: when the park's last crossing
    cleared `PARK` partway through a step, the modelled rotor turned round for the rest of
    it, so the last step was not a step and the invariant above was broken by exactly the
    park this test was guarding. The translator latches `DIR` at the STEP edge, so a PURGE
    leaves the offset where it found it, like a PRIME -- which is what the paragraph above
    always said. What the two parks differ in is which SIDE of the index window they
    leave the rotor on, and that is now asserted too: a PRIME's forward park stops at or
    past the window's start, `floor(rest_offset)` counts past it; a PURGE's reverse park
    finishes its last step backwards, so it stops IN the window only when the offset is
    under one count, and otherwise `8 - floor(rest_offset)` counts BEHIND it. That second
    fact is Task 9d Step 8g's family c, and the reason for premise P-PRIME-AFTER-PURGE.

    SINCE NB THE PURGE HALF RUNS ON THE BOARD WITHOUT NEAR (`without_near`), for a board
    reason. On NB a PURGE held from power-on does not park: NEAR, set at power-up or by the
    rotor's own window, keeps the samplers armed through the press, and a hold through the
    index ends without its park (tests/test_timed_model.py,
    `test_a_purge_whose_hold_passes_the_index_ends_without_its_park`). The invariant is
    the translator's and the park's, not the detector's, and the board without NEAR has the
    same translator, park and PARK latch."""
    seen = set()
    for offset in REST_OFFSETS:
        bench = Bench(without_near(graph) if purge else graph, ALIGNED_ON, park=False,
                      rest_offset=offset)
        bench.prime(release_phase=0.25, purge=purge)
        landed = (bench.shaft - ALIGNED_ON) % COUNTS_PER_STEP
        want = offset % COUNTS_PER_STEP
        assert landed == pytest.approx(want, abs=1e-6), (
            f"a {'PURGE' if purge else 'PRIME'} park from rest offset {offset} left the "
            f"rotor {landed} counts into its commanded step, not {want} -- the offset is "
            f"supposed to be an invariant of the assembly that no park can move"
        )
        count = (math.floor(bench.shaft) - ALIGNED_ON) % CPR
        if purge:
            behind = (-math.floor(offset)) % int(COUNTS_PER_STEP)
            want_count = (CPR - behind) % CPR
        else:
            want_count = math.floor(offset)
        assert count == want_count, (
            f"a {'PURGE' if purge else 'PRIME'} park from rest offset {offset} left the "
            f"rotor in count {count} of the revolution (the window is count 0), not "
            f"{want_count}"
        )
        seen.add(round(landed, 6))
    assert len(seen) >= 8, (
        f"the rest-offset axis only reaches {sorted(seen)}; it is the variable that "
        f"decides whether a ring is blind and it must be swept across a whole commanded "
        f"step, not collapsed onto the integers"
    )
    assert any(s != int(s) for s in seen), "the axis has no sub-count values in it"


def index_windows_during(bench, run):
    """Call `run()` -- one of the bench's own operations -- and return every interval
    during it for which the rotor was inside the index window, as (first, last) sub-tick
    indices counted from the operation's first sub-tick. Sub-tick `k` is `k / NSUB`
    commanded steps after the start, and the free-running STEP_CLK rises at every multiple
    of `NSUB`. Read off the rotor the ENCODER sees (`bench.shaft`), not the commanded one."""
    z_trace = []
    real_sub = bench._sub

    def logged(*args):
        out = real_sub(*args)
        z_trace.append(encoder(bench.shaft, bench.idx_start, bench.present,
                               bench.idx_width, bench.index_edges)[2])
        return out
    bench._sub = logged
    try:
        result = run()
    finally:
        del bench._sub
    runs, k = [], 0
    while k < len(z_trace):
        if z_trace[k]:
            j = k
            while j + 1 < len(z_trace) and z_trace[j + 1]:
                j += 1
            runs.append((k, j))
            k = j + 1
        else:
            k += 1
    return result, runs, (bool(z_trace[-1]) if z_trace else False)


def final_transit_straddles_a_clock_edge(runs, rests_in_window):
    """True if the last index-window transit in `runs` was in progress across a STEP_CLK
    rising edge: the rotor in the window in some sub-tick before a multiple of `NSUB` and
    still in it at that multiple. A rotor that comes to rest IN the window has no final
    transit to straddle."""
    if not runs or rests_in_window:
        return False
    first, last = runs[-1]
    return any(first < m * NSUB <= last for m in range(first // NSUB, last // NSUB + 2))


@pytest.mark.parametrize("lag", ROTOR_LAGS)
def test_the_rotor_lag_axis_is_real(graph, lag):
    """THE AXIS TASK 9d STEP 8g's FIX ADDS, guarded the way the alignment, release-phase
    and rest-offset axes are, and for the same reason: it has hidden something once.

    Until it, the rotor reached every commanded position in that position's own sub-tick.
    So a step's motion began at the STEP edge that commanded it, and a one-count index
    window -- an eighth of a step -- was always crossed between two STEP_CLK edges, never
    across one. Step 8g's candidate W was measured identical to the placed board on 5 580
    of 5 580 stop-ring runs on that rotor, and the report called it structural. W's hold
    clears on STEP_CLK edges counted from the transit's END, the placed board's arm on
    edges counted from its START, so the two coincide exactly when the transit does not
    straddle an edge -- and on the instant rotor it never did. With the rotor answering
    8 to 24 sub-ticks late W refused like B at about one rest in eight (Step 8g report,
    fix round 1; review 1, I2).

    This asserts three things at each lag. The rotor the encoder reads is the commanded
    trajectory delayed by exactly `lag` sub-ticks, and at 0 it IS the commanded one, so
    nothing committed before the axis can move. And the axis does what it is for: a
    healthy dose's final window transit straddles a STEP_CLK edge at no rest offset at
    lag 0 and at one per alignment at every other lag here, moving with the lag. If the
    harness ever stops producing a straddle at a non-zero lag, every lag-swept result in
    this file has lost the case it exists to reach."""
    # 1. a pure transport delay, read off the rotor the encoder sees
    bench = Bench(graph, ALIGNED_ON, park=False, rest_offset=0.25, rotor_lag=lag)
    trace = []
    real_sub = bench._sub

    def logged(*args):
        out = real_sub(*args)
        trace.append((bench.commanded, bench.shaft))
        return out
    bench._sub = logged
    for _ in range(3):
        bench._one_step()
    bench.idle(1)
    del bench._sub
    commanded = [c for c, _s in trace]
    shaft = [s for _c, s in trace]
    assert shaft == [0.25] * lag + commanded[:len(commanded) - lag], (
        f"at rotor_lag {lag} the encoder's rotor is not the commanded trajectory delayed by "
        f"{lag} sub-ticks"
    )
    if lag == 0:
        assert shaft == commanded, "at rotor_lag 0 the rotor is not the commanded one"
    # 2. where a healthy dose's last window transit falls against the step clock
    straddling = []
    for idx_name, idx_start in (("on", ALIGNED_ON), ("before", ALIGNED_BEFORE)):
        for rest_offset in REST_OFFSETS_UNIFORM:
            bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset,
                          rotor_lag=lag)
            bench.idle(50)
            (_r, fall, turned), runs, rests_in = index_windows_during(
                bench, lambda: bench.dose(1, idle_tail=60))
            assert fall is not None and turned == pytest.approx(1.0, abs=1e-9), (
                f"rotor_lag {lag}, {idx_name} {rest_offset}: a healthy dose was refused, so "
                f"the axis is refusing something rather than moving a transit"
            )
            if final_transit_straddles_a_clock_edge(runs, rests_in):
                straddling.append((idx_name, rest_offset))
    want = [("on", lag / 8 + d) for d in (0.125, 0.375, 0.625)] + [
        ("before", lag / 8 - 1 + d) for d in (0.125, 0.375, 0.625)] if lag else []
    assert straddling == want, (
        f"at rotor_lag {lag} a healthy dose's final index transit straddles a STEP_CLK edge "
        f"at {straddling}, not the pinned {want}"
    )


# ---------------------------------------------------------------------------
# Structural checks -- read out of the netlist, not the simulation
# ---------------------------------------------------------------------------

def _driver(graph, net):
    """(part name, sorted input nets of the driving unit) for the single active device
    unit that drives `net`."""
    drivers = [(r, p) for (r, p), n in graph.pin_net.items()
               if n == net and graph.pin_type[(r, p)] == "output"]
    assert len(drivers) == 1, f"{net} is driven by {drivers}, expected exactly one output"
    ref, pin = drivers[0]
    unit = graph.pin_unit[(ref, pin)]
    ins = sorted(graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]
                 if graph.pin_unit[(ref, p)] == unit
                 and graph.pin_type[(ref, p)] == "input")
    return graph.lib_id[ref].split(":", 1)[1], ins


# The four direction samplers, by the net each drives, and which asynchronous input holds a
# DISARMED one at its forward value -- the pin `REV_ARM` lands on. Read out of the netlist
# by `test_p_forward_is_now_read_off_the_encoder_instead_of_assumed` as well.
SAMPLER_HOLD = {"REV_A_UP_N": "R", "REV_A_DN_N": "S", "REV_B_UP_N": "S", "REV_B_DN_N": "R"}


def _is_passive_part(graph, ref):
    return all(graph.pin_type.get((ref, p), "passive") in
               ("passive", "unspecified", "no_connect", "free")
               for p in graph.comp_pins[ref])


def index_level_reads(graph, stops=()):
    """Every way `ENCODER_Z`'s LEVEL, as opposed to its rising edge, can propagate through
    the placed netlist. Returns (edge_reads, direct_level_reads, endpoints, path):
      * edge_reads -- the 74HC74 CLOCK pins `ENCODER_Z` drives directly. An edge-triggered
        input observes only the rising edge, so the walk stops there;
      * direct_level_reads -- every other active-device input pin on `ENCODER_Z` itself;
      * endpoints -- where a LEVEL path ends: a direction sampler's arming input (its ~SD
        or ~RD on `REV_ARM`), where the walk stops by rule; ANY pin from which the walk
        cannot go on (a unit with no connected output); and, as ("net", name), any net the
        level reaches that no active device reads -- a level that leaves the board on a
        connector or an optocoupler has ended somewhere too;
      * path -- every (ref, pin) a level path passed through on the way.
    A level path goes from an input pin to the outputs of that pin's own unit, as the
    reachability walk in tests/test_netlist.py does, and stops at the power rails. Every
    input type counts -- a gate input, a flip-flop's D, ~SD or ~RD, and a clock pin that
    a LEVEL path reaches through a gate, which turns the level into an edge somewhere
    else.
    PASSIVE PARTS ARE TRAVERSED (Task 9d Step 8g; fix review 1, I3, carried to NB). Until
    then they were dead ends, so C1 rebuilt through one series resistor -- the ordinary
    way to bring a cable signal to a gate -- passed this walk. A two-pin passive part
    (resistor, capacitor, ferrite) carries the level to its other pin's net, as
    test_netlist.py's walk carries it, stopping at the rails: ENCODER_Z's 100k pull-down
    ends on GND. A passive part with more pins is a connector, whose pins are separate
    conductors: on `ENCODER_Z` itself it is the cable the level comes from, and anywhere
    else on a level path it is a level leaving the board, and is recorded as an
    endpoint.
    `stops` (Step 9n Part 1b fix round 1, the review's M-2) are TERMINALS: input pins the walk
    does not enter, and passive parts (by ref) it does not cross. Walking with GL's own parts
    as terminals asks whether the level can reach a pin WITHOUT going through them."""
    stops = set(stops)
    arming = set(level_endpoints_allowed(graph))
    clocks = {DFF[u]["C"] for u in DFF}
    edge_reads, direct, endpoints, path = set(), set(), set(), set()
    seen, frontier = {"ENCODER_Z"}, ["ENCODER_Z"]
    while frontier:
        net = frontier.pop()
        readers = [(r, p) for r, p in graph.net_pins[net]
                   if not _is_passive_part(graph, r) and graph.pin_type[(r, p)] == "input"]
        passives = [(r, p) for r, p in graph.net_pins[net] if _is_passive_part(graph, r)]
        for ref, pin in passives:
            if ref in stops:
                continue
            others = [q for q in graph.comp_pins[ref] if q != pin]
            if len(others) != 1:
                if net != "ENCODER_Z":
                    endpoints.add((ref, pin))
                continue
            nxt = graph.pin_net[(ref, others[0])]
            path.add((ref, pin))
            if nxt in ("GND", "+5V") or nxt in seen:
                continue
            seen.add(nxt)
            frontier.append(nxt)
        if not readers and not passives:
            endpoints.add(("net", net))
        for ref, pin in readers:
            if (ref, pin) in stops:
                continue
            part = graph.lib_id[ref].split(":", 1)[1]
            if net == "ENCODER_Z" and part == "74HC74" and pin in clocks:
                edge_reads.add((ref, pin))
                continue
            if net == "ENCODER_Z":
                direct.add((ref, pin))
            if (ref, pin) in arming:
                endpoints.add((ref, pin))
                continue
            path.add((ref, pin))
            unit = graph.pin_unit[(ref, pin)]
            outs = [p for p in graph.comp_pins[ref] if graph.pin_unit[(ref, p)] == unit
                    and graph.pin_type[(ref, p)] == "output"]
            if not outs:
                endpoints.add((ref, pin))
            for p in outs:
                nxt = graph.pin_net[(ref, p)]
                if nxt in ("GND", "+5V") or nxt in seen:
                    continue
                seen.add(nxt)
                frontier.append(nxt)
    return edge_reads, direct, endpoints, path


def level_endpoints_allowed(graph):
    """Where C1's amended rule lets `ENCODER_Z`'s LEVEL end, and the walk stop: the four direction
    samplers' arming inputs (Task 9d Step 8g) and, since Step 9n Part 1b, the index latch's D
    (GL: `IDX_HONOUR` = PARK OR (v >= 192 AND NOT L_D), and L is set while Z is HIGH). Both can
    only ADD refusals: an armed sampler only latches STALL, and L only withholds an honour from
    a crossing the board would otherwise have honoured."""
    out = []
    for net, hold in SAMPLER_HOLD.items():
        ref, m = dff_unit(graph, net)
        out.append((ref, m[hold]))
    if gl_level_terminals(graph):
        ref, m = dff_unit(graph, "IDX_TICK")
        out.append((ref, m["D"]))
    return out


def gl_level_terminals(graph):
    """GL's parts that every level path from `ENCODER_Z` to the index latch's D must cross (the
    C1 second amendment, spec Sec.6.1): L's two asynchronous-set inputs (U203 ~SD, on
    `ENC_Z_N`) and the RC's resistor (R212, the one resistor on GL's RC node). Returns
    (the ~SD pins, the resistor's ref), or None on a board without L."""
    if "L_R_N" not in graph.net_pins or "L_F_N" not in graph.net_pins:
        return None
    sd = []
    for q in ("L_R_N", "L_F_N"):
        ref, m = dff_unit(graph, q)
        sd.append((ref, m["S"]))
    rs = [r for r, _p in graph.net_pins.get(GL_RC_NODE, ())
          if graph.lib_id[r] == "Device:R"]
    assert len(rs) == 1, f"GL's RC node {GL_RC_NODE} carries resistors {rs}, not one"
    return sd, rs[0]


def check_the_index_level_reaches_only_the_samplers_arming(graph):
    """C1's rule as amended by Jake (2026-11-07, Task 9d Step 8g), as an assertion that a
    negative control can make fail: EVERY NON-CLOCK PATH FROM `ENCODER_Z` ENDS AT THE FOUR
    DIRECTION SAMPLERS' ARMING INPUTS. Plus the two pins that keep it narrow: the index
    latches are still the only edge reads, and the Schmitt inverter is the only level read
    on the cable signal itself (review 1, M4)."""
    edge_reads, direct, endpoints, path = index_level_reads(graph)
    latches = set()
    for q in ("IDX_TICK", "IDX_RAW"):
        ref, m = dff_unit(graph, q)
        latches.add((ref, m["C"]))
    assert edge_reads == latches, (
        f"ENCODER_Z's edge reads are {sorted(edge_reads)}, not the two index latches' clocks "
        f"{sorted(latches)}"
    )
    assert len(direct) == 1 and all(graph.lib_id[r].endswith(":74HC14") for r, _p in direct), (
        f"ENCODER_Z is read as a level directly by {sorted(direct)}; the only level read on "
        f"the cable signal is NEAR's Schmitt inverter"
    )
    arming = set(level_endpoints_allowed(graph))
    assert endpoints == arming, (
        f"ENCODER_Z's LEVEL reaches {sorted(endpoints - arming)} as well as, or instead of, "
        f"the four direction samplers' arming inputs and the index latch's D {sorted(arming)}. "
        f"Anywhere else the level could hold a check off, enable a fall or clear a fault -- "
        f"which is what C1 was -- so the amended rule forbids it. Level paths walked: "
        f"{sorted(path)}"
    )
    # THE SECOND AMENDMENT'S SCOPE (Step 9n Part 1b fix round 1, the review's M-2): the level
    # may reach the index latch's D only THROUGH L's preset and GL's resistor. Walk again with
    # each as a terminal; the latch's D must then be out of reach.
    terminals = gl_level_terminals(graph)
    if terminals:
        sd, r_gl = terminals
        tick_ref, tm = dff_unit(graph, "IDX_TICK")
        for what, stop in (("L's preset (U203 ~SD)", sd), (f"GL's resistor ({r_gl})", [r_gl])):
            _e, _d, ends, _p = index_level_reads(graph, stops=stop)
            assert (tick_ref, tm["D"]) not in ends, (
                f"ENCODER_Z's LEVEL reaches the index latch's D by a path that does not pass "
                f"through {what}; the second amendment admits it only through L and its RC")


def test_nothing_reads_the_index_as_a_level_except_the_samplers_arming(graph):
    """Round 1's C1 fix, restated as the PROPERTY rather than as a proxy for it -- AND
    AMENDED AT TASK 9d STEP 8g, by Jake's ruling (2026-11-07). Until then the rule was
    that every active-device pin `ENCODER_Z` reaches is a 74HC74 CLOCK input, so only its
    rising edge is ever observed, and this test was
    `test_nothing_in_the_placed_stage_reads_the_index_as_a_level`.

    WHY THE RULE EXISTS. Round 1's stall latch reset on `NOR(ENCODER_Z, POR)`, and the
    commissioning instruction put the rest angle inside the index window, so on a correctly
    commissioned board `Z` was HIGH at rest and held the stall watchdog permanently reset: a
    seized head delivered nothing while the line read healthy. A level read of `Z` there
    DISABLED a check. Fix round 3 made it two clock pins (`IDX_TICK`, which sets only on an
    honoured crossing, and `IDX_RAW`, on every crossing) and weakened nothing.

    WHY IT IS AMENDED. Step 8g's detector must know the rotor is IN the window: a rotor
    resting there can get behind it only across the window's lower edge, backwards, and the
    samplers have to be armed to see that. So `Z`'s level now reaches one place, through
    the Schmitt inverter and NEAR's two stages (W''s hold until ruling R-L43 rewired the
    same parts): `REV_ARM`, the four samplers' arming inputs. `REV_ARM` HIGH only releases a sampler to record a backward count, and a backward
    count can only latch `STALL`, which blocks the fall and ends a park. It enables nothing,
    clears nothing and cannot hold the watchdog reset, so this level can only ADD refusals.
    The rule is therefore "every non-clock path from `ENCODER_Z` ends at the samplers'
    arming inputs", checked by walking the graph (`index_level_reads`), and the negative
    control below rebuilds C1 itself through the new inverter to show the walk refuses it.
    What the amendment does NOT cover is commissioning dependence, which C1's reasoning was
    also about (review 1): NEAR's PRICE depends on the index's A/B state and on where the
    rest sits relative to the window, and tests/test_timed_model.py section 10 pins it.
    The walk crosses passive parts as well (fix review 1, I3), so the resistor the
    negative control below puts in the path is seen."""
    check_the_index_level_reaches_only_the_samplers_arming(graph)
    _edge, _direct, endpoints, path = index_level_reads(graph)
    near_ref, m = dff_unit(graph, "NEAR_N")
    assert (near_ref, m["S"]) in path, (
        "the walk passed without going through NEAR, so it is not walking the path the "
        "amendment is about"
    )
    # THE SECOND AMENDMENT (Step 9n Part 1b, GL; spec Sec.6.1): Z's level also sets L, and L,
    # through its RC, U7's Schmitt and U201's AND3, reaches the index latch's D. The walk must
    # go that way -- through U203's ~SD and the RC's resistor -- and end there.
    l_ref, lm = dff_unit(graph, "L_R_N")
    tick_ref, tm = dff_unit(graph, "IDX_TICK")
    assert (l_ref, lm["S"]) in path and (tick_ref, tm["D"]) in endpoints, (
        "the walk did not go through L's set input to the index latch's D")
    assert any(graph.lib_id[r] == "Device:R" for r, _p in path), (
        "the walk did not cross GL's RC resistor")


def test_negative_control_the_index_level_walk_refuses_c1_rebuilt_through_the_inverter_or_a_resistor(
        graph):
    """THE AMENDED RULE CAN FAIL, on the three boards it exists to refuse.
      * C1 ITSELF, rebuilt through Step 8g's own inverter: the STALL latch's ~RD moved from
        `RUN_PERMIT` to `ENC_Z_N`, so a rotor resting in the index window holds the stall
        latch reset -- round 1's defect exactly, by a new route. The walk finds `Z`'s level
        on the stall latch and refuses.
      * C1 THROUGH A RESISTOR (Step 8g fix review 1, I3, which applies to NB unchanged):
        the cable pull-down moved to `ENCODER_Z` and a new net (it stands on
        `ENCODER_Z_RAW` since Step 9n's index gate, and on `ENCODER_Z_IN` at J6 since its fix
        round 1), and the STALL latch's ~RD moved onto
        that net -- C1 through one series resistor, the ordinary way to
        bring a cable signal to a gate. Until the walk crossed passive parts it PASSED this.
      * A second direct level read on the cable: NEAR's stage 1 D moved onto `ENCODER_Z`
        (as W, the version Jake did not choose, had it). The walk refuses it on that pin
        (review 1, M4).
      * GL's level on the stall latch, and Z's level fed to the index latch's D past L's
        preset or past GL's resistor (Step 9n Part 1b and its fix round 1): the second
        walk, with those parts as terminals, refuses both bypasses."""
    stall_ref, m = dff_unit(graph, "STALL")
    c1 = rewired(graph, {(stall_ref, m["R"]): "ENC_Z_N"})
    with pytest.raises(AssertionError, match="LEVEL reaches"):
        check_the_index_level_reaches_only_the_samplers_arming(c1)
    assert not [r for r, _p in graph.net_pins["ENCODER_Z"] if _is_passive_part(graph, r)]
    # The cable pull-down: on ENCODER_Z_IN, at J6, since Step 9n fix round 1's input filter.
    cable = "ENCODER_Z_IN" if "ENCODER_Z_IN" in graph.net_pins else "ENCODER_Z_RAW"
    pulldown = [(r, p) for r, p in graph.net_pins[cable]
                if _is_passive_part(graph, r) and len(graph.comp_pins[r]) == 2
                and "GND" in {graph.pin_net[(r, q)] for q in graph.comp_pins[r]}]
    assert len(pulldown) == 1, f"{cable}'s two-pin passive parts to GND are {pulldown}"
    pd_ref, pd_pin = pulldown[0]
    pd_gnd = [q for q in graph.comp_pins[pd_ref] if graph.pin_net[(pd_ref, q)] == "GND"]
    assert len(pd_gnd) == 1, f"{pd_ref} is not {cable}'s pull-down to GND"
    through_r = rewired(graph, {(pd_ref, pd_pin): "ENCODER_Z", (pd_ref, pd_gnd[0]): "Z_VIA_R",
                                (stall_ref, m["R"]): "Z_VIA_R"})
    with pytest.raises(AssertionError, match="LEVEL reaches"):
        check_the_index_level_reaches_only_the_samplers_arming(through_r)
    stage1, m1 = dff_unit(graph, "NEAR_1")
    second = rewired(graph, {(stage1, m1["D"]): "ENCODER_Z"})
    with pytest.raises(AssertionError, match="read as a level directly"):
        check_the_index_level_reaches_only_the_samplers_arming(second)
    # GL's level taken somewhere it may not go (Step 9n Part 1b): L_N_D, NOT L delayed, on the
    # STALL latch's ~RD instead of U201's AND3, so a rotor resting in Z holds the stall latch
    # reset -- C1 again, through GL. The walk refuses it.
    gl_c1 = rewired(graph, {(stall_ref, m["R"]): "L_N_D"})
    with pytest.raises(AssertionError, match="LEVEL reaches"):
        check_the_index_level_reaches_only_the_samplers_arming(gl_c1)
    # BYPASSES OF GL's OWN PARTS (Step 9n Part 1b fix round 1, the review's M-2). The spare
    # input of HONOUR_EN's AND3 (U201 unit 3, on +5V) moved onto `ENC_Z_N`, so Z's level reaches
    # the index latch's D past L and its RC; and moved onto `L_N`, so it arrives through L but
    # past the RC. Every net keeps its readers, so nothing dangles and the first walk ends where
    # it always did (the review's probes on U7.11 or U201.10 were caught only by a dangling net);
    # the second walk, with L's preset or GL's resistor as a terminal, still reaches the latch.
    h_ref, h_pin = [(r, p) for r, p in graph.net_pins["HONOUR_EN"]
                    if graph.pin_type[(r, p)] == "output"][0]
    spare = [p for p in graph.comp_pins[h_ref]
             if graph.pin_unit[(h_ref, p)] == graph.pin_unit[(h_ref, h_pin)]
             and graph.pin_type[(h_ref, p)] == "input" and graph.pin_net[(h_ref, p)] == "+5V"]
    assert len(spare) == 1, f"HONOUR_EN's gate {h_ref} has spare inputs {spare}, not one"
    for net, what in (("ENC_Z_N", "L's preset"), ("L_N", "GL's resistor")):
        bypass = rewired(graph, {(h_ref, spare[0]): net})
        _e, _d, ends, _p = index_level_reads(bypass)
        assert ends == set(level_endpoints_allowed(bypass)), (
            f"the bypass onto {net} changed the first walk's endpoints ({sorted(ends)}), so "
            f"it does not test the second walk")
        with pytest.raises(AssertionError, match=f"does not pass through {what}"):
            check_the_index_level_reaches_only_the_samplers_arming(bypass)


def test_the_park_latch_gates_the_prime_step_bypass(graph):
    """The harness runs the park by keeping `STEP` going while `PARK` is set. That is only
    an honest model if the board really does it, and the board does it with two gates on
    the control row. If either is rewired the simulation would keep passing while the
    hardware stopped parking, so it is checked here rather than assumed."""
    part, ins = _driver(graph, "PRIME_BYPASS_STEP")
    assert (part, ins) == ("74LS08", ["PRIME_OR_PURGE_OR_PARK", "STEP_CLK"]), (
        f"the PRIME/PURGE step bypass is AND{tuple(ins)} on a {part} -- the park's own "
        f"term is gone, so a prime would stop wherever the button was released"
    )
    part, ins = _driver(graph, "PRIME_OR_PURGE_OR_PARK")
    assert (part, ins) == ("74LS32", ["PARK", "PRIME_OR_PURGE"]), (
        f"PRIME_OR_PURGE_OR_PARK is OR{tuple(ins)} on a {part}"
    )


def test_arm_is_held_low_for_the_whole_of_an_index_park(graph):
    """NOTE6 requires PRIME/PURGE to hold the witness line in FAULT for their whole
    duration, and the park is part of that duration -- the head is still turning. ARM LOW
    is what does it (it selects CFG_PULSE onto WITNESS_OUT, which idles HIGH), and it is
    also what stops a queued dose starting on top of the park's own step train."""
    part, ins = _driver(graph, "ARM")
    assert part == "74LS08" and "ARM_SW" in ins, f"ARM is {part}{tuple(ins)}"
    other = [n for n in ins if n != "ARM_SW"]
    assert len(other) == 1
    part, gate_ins = _driver(graph, other[0])
    # Step 9p: the gate is AND(ARM_PERMIT_PARK, STALL_N) on U208, and ARM_PERMIT_PARK is the
    # old gate, AND(RUN_PERMIT, PARK_N) (tests/test_stall_hold.py holds the hold itself).
    assert (part, gate_ins) == ("74LVC2G08", ["ARM_PERMIT_PARK", "STALL_N"]), (
        f"ARM's other term is {part}{tuple(gate_ins)}, so the stall hold has been lost"
    )
    part, gate_ins = _driver(graph, "ARM_PERMIT_PARK")
    assert (part, gate_ins) == ("74LS08", ["PARK_N", "RUN_PERMIT"]), (
        f"ARM_PERMIT_PARK is {part}{tuple(gate_ins)}, so either the park no longer "
        f"disarms the box or the PRIME/PURGE/POR term has been lost"
    )


def test_the_dose_counter_is_frozen_by_a_button_and_so_is_the_harness(graph):
    """THE STRUCTURAL FACT THE FIX-ROUND-5 HARNESS REBUILD RESTS ON, and then the harness
    behaviour that is supposed to follow from it -- asserted in that order, because for
    three rounds the harness modelled a dose window the board cannot produce and nothing
    said so.

    STRUCTURALLY: the dose down-counter's DOWN input is `GATED_STEP`, and `GATED_STEP` is
    `AND(AND(STEP_CLK, ARM), DOSE_ACTIVE)`. With `ARM = AND(AND(RUN_PERMIT, PARK_N),
    ARM_SW)` (the test above), holding a panel button takes `RUN_PERMIT` LOW and the park
    that follows takes `PARK_N` LOW, so **no commanded step is issued and the dose counter
    does not move** -- while `DOSE_ACTIVE` stays latched HIGH, because the thing that drops
    it is the counter reaching zero.

    BEHAVIOURALLY: the same dose therefore takes LONGER IN WALL-CLOCK TIME when somebody
    presses a button, by the button hold plus its whole index park, and still delivers its
    full complement of commanded steps. Round 4's harness instead ended the dose window on
    schedule and reported the rotation the head had managed by then.

    THE PRESS IS AT STEP 100, NOT 200, AS OF TASK 9d STEP 8g, and the reason is not this
    test's claim. Step 200 of a two-revolution dose is a REVOLUTION BOUNDARY: the press
    lands within a step of an honoured crossing, and a purge pressed there and held for 10
    steps carries the rotor back across the window from above, which aborts its own park
    (`test_a_mid_dose_purge_held_back_through_the_index_window_aborts_its_own_park`).
    Whether this harness shows it at step 200 depends on how far the rotor lags its
    commanded phase: Step 8g's review ran the press at 200 with the rotor answering 0 to
    31 sub-ticks late and the park aborted at most of them, at rest 0.0 and at 0.5 alike --
    and a real rotor lags by its load angle, a sizeable fraction of a step. So a press at a
    revolution boundary reaches that abort at most lags (the review's exceptions: lags of
    1-4 sub-ticks at rest 0.0, and 0-2 and 31 at 0.5, still ran the park). Step 100 is
    half a revolution from any crossing; Step 8g fix round 1's lag check (`lag_i1.py`, on
    a copy of this harness whose rotor answers 0 to 31 sub-ticks late) measured its park
    running and ending on the index at every one of those lags. (Step 8g first moved the
    rest offset to 0.5 instead, on a reason the lag measurement showed false; that is
    recorded in its report.)"""
    part, ins = _driver(graph, "GATED_STEP")
    assert part == "74LS08" and "DOSE_ACTIVE" in ins, f"GATED_STEP is {part}{tuple(ins)}"
    other = [n for n in ins if n != "DOSE_ACTIVE"]
    assert len(other) == 1
    part, gate_ins = _driver(graph, other[0])
    assert (part, gate_ins) == ("74LS08", ["ARM", "STEP_CLK"]), (
        f"GATED_STEP's other term is {part}{tuple(gate_ins)} -- the dose counter is no "
        f"longer gated by ARM, so a button press would no longer freeze it and "
        f"`Bench.dose()`'s window model has to be re-derived"
    )
    free = Bench(graph, ALIGNED_ON)
    free.dose(2, idle_tail=100)
    pressed = Bench(graph, ALIGNED_ON)
    pressed.dose(2, purge_at=100, idle_tail=100)
    assert free.dose_wall == 2 * STEPS_PER_REV + 100, (
        f"an uninterrupted dose took {free.dose_wall} wall-clock steps, not "
        f"{2 * STEPS_PER_REV + 100} -- with no button held the two counts must coincide"
    )
    # STEP 9p: the purge's park crosses the index with DOSE_ACTIVE HIGH and latches a stall
    # (EARLY_N), which now ends the dose (`Bench.abandoned_at`). The freeze shows either way:
    # a dose that resumes takes the hold and the park longer in wall-clock steps, and one that
    # the stall ends is ended exactly where the press froze its counter, not 10 + park later.
    if pressed.abandoned_at is not None:
        assert pressed.abandoned_at == pytest.approx(100.0, abs=0.5), (
            f"the purged dose ended at commanded step {pressed.abandoned_at}, not at the press "
            f"(100): the counter ran on through the hold or the park"
        )
    else:
        assert pressed.dose_wall >= free.dose_wall + 10 + 40, (
            f"a dose interrupted by a PURGE at step 100 took {pressed.dose_wall} wall-clock "
            f"steps against {free.dose_wall} uninterrupted. The board freezes its dose counter "
            f"for the button hold AND the whole of the park that follows, so the interrupted "
            f"one has to be materially longer; if it is not, the harness is back to counting "
            f"the dose window in wall-clock steps"
        )
    assert pressed.dose_park_steps >= 40, (
        f"the purge's park ran {pressed.dose_park_steps} commanded steps, so this case is "
        f"not reaching the park at all"
    )


def test_the_completion_gate_requires_the_dose_to_have_started_at_the_index(graph):
    """The one-line structural statement of the fix: `HOMED` is a term of the gate that
    resets `DOSE_PULSE`. Without it the fall is a claim about where the rotor STOPPED
    relative to the index, which bounds how far it turned only if it also STARTED
    there.

    FIX ROUND 5 CHANGES ONE OF THE FOUR TERMS AND NOT THEIR NUMBER: the freshness term is
    `IDX_FRESH_SYNC`, the raw read through two flip-flops clocked by `WD_CLK`, because the
    raw one is three devices downstream of `ENCODER_Z` and the reverse trip that must block
    this gate is six downstream of `ENCODER_A`/`ENCODER_B` -- so on a backward entry into
    the index window the reset arrived first and the gate glitched a certified dose out of
    a rotor that had turned 0.0001 revolutions. `tests/test_timed_model.py` is where that
    is measured; this is the structural half."""
    part, ins = _driver(graph, "DOSE_PULSE_RESET_N")
    assert (part, ins) == ("74LS20",
                           ["DA_N", "HOMED_OR_PARK", "IDX_FRESH_SYNC", "STALL_N"]), (
        f"the completion gate is {part}{tuple(ins)} -- fix round 2 requires all four "
        f"terms, on a 4-input NAND, the HOMED one closes the phase hole, and fix round 5 "
        f"requires the freshness term to be the SYNCHRONISED one"
    )
    part, ins = _driver(graph, "HOMED_OR_PARK")
    assert (part, ins) == ("74LS20", ["+5V", "+5V", "HOMED_N", "PARK_N"]), (
        f"HOMED_OR_PARK is {part}{tuple(ins)}. It must be exactly NAND(HOMED_N, PARK_N) "
        f"-- De Morgan for HOMED OR PARK. The PARK half only ever matters between doses "
        f"(DA_N blocks the gate while one is running); it is what lets a PRIME clear a "
        f"stale fault, which round 1 got for free and HOMED would otherwise have taken "
        f"away"
    )


def check_gl(graph):
    """GL as placed (Step 9n Part 1b; spec Sec.6.1), read out of the schematic gate by gate.
    Each assertion is one thing the closure argument rests on."""
    for net, d, clk in (("L_R_N", "ENCODER_A_N", "ENCODER_B"),
                        ("L_F_N", "ENCODER_A", "ENCODER_B_N")):
        ref, m = dff_unit(graph, net)
        got = {k: graph.pin_net.get((ref, pin)) for k, pin in m.items()}
        assert m["QN"] and got["QN"] == net and got["Q"] is None, (
            f"{net} must be L's ~Q, with Q unused: {got}")
        assert (got["D"], got["C"], got["S"], got["R"]) == (d, clk, "ENC_Z_N", "+5V"), (
            f"{net}'s stage is D={got['D']} CLK={got['C']} ~SD={got['S']} ~RD={got['R']}; "
            f"it must be D={d} CLK={clk} ~SD=ENC_Z_N ~RD=+5V -- set while Z is HIGH, cleared "
            f"by the forward B edge of its polarity, and NOT locked as NEAR's stages are")
    want = {"L_N": ("74LS11", ["+5V", "L_F_N", "L_R_N"]),
            "L_D": ("74HC14", [GL_RC_NODE]),
            "L_N_D": ("74HC14", ["L_D"]),
            "V_GE_192_G": ("74HC14", ["V_LT_192"]),
            "HONOUR_EN": ("74LS11", ["+5V", "L_N_D", "V_GE_192_G"]),
            "V_LT_OR_L": ("74HC14", ["HONOUR_EN"]),
            "IDX_HONOUR": ("74HC00", ["PARK_N", "V_LT_OR_L"])}
    for net, (part, ins) in want.items():
        got = _driver(graph, net)
        assert got == (part, ins), f"{net} is {got[0]}{tuple(got[1])}, not {part}{tuple(ins)}"
    rc = find_rc_nodes(graph, Sim(graph).part)
    assert rc == {GL_RC_NODE: "L_N"}, f"GL's RC node is {rc}, not {{L_RC: L_N}}"
    assert len(graph.net_pins[GL_RC_NODE]) == 3, (
        f"L_RC carries {graph.net_pins[GL_RC_NODE]}: R212, C207 and U7's input, nothing else")
    # EARLY_N still reads V_LT_192 itself, not GL's delayed copy
    assert "V_LT_192" in _driver(graph, "EARLY_N")[1], "EARLY_N no longer reads V_LT_192"


GL_RC_NODE = "L_RC"


def test_gl_is_the_v_ge_192_term_and_nothing_else(graph):
    """GL, STRUCTURALLY (Step 9n Part 1b). L = two 74HC74 stages (U203) set while `Z` is HIGH
    and cleared only by a FORWARD B edge of each polarity -- NEAR's stages without NEAR's lock
    -- so L stays set from the moment the rotor is in `Z` until it has gone a count forward past
    `Z`'s fall. L_N = AND(L_R_N, L_F_N) on U201's spare AND3, through R212/C207 (10 k, 1 nF C0G)
    and U7's spare Schmitt to L_D; and the honour term is (v >= 192) AND NOT L_D, so
    `IDX_HONOUR` = PARK OR (v >= 192 AND NOT L_D). A crossing whose rotor reached `Z` without
    going a count forward past it since the last one is not honoured, whatever v reads."""
    check_gl(graph)


def test_negative_control_gl_check_refuses_a_locked_or_ungated_l(graph):
    """THE CONTROLS: the check fails on L wired with NEAR's lock (stage 2's ~RD on stage 1's Q
    -- the form that cannot see the approach from above), and on the board without GL."""
    ref, m = dff_unit(graph, "L_F_N")
    locked = rewired(graph, {(ref, m["R"]): "L_R_N"})
    with pytest.raises(AssertionError, match="NOT locked"):
        check_gl(locked)
    with pytest.raises(AssertionError, match="IDX_HONOUR"):
        check_gl(without_gl(graph))


GL_HEALTHY_POINTS = ((ALIGNED_ON, 0.5), (ALIGNED_BEFORE, 2.5), (ALIGNED_ON, 2.5))


def gl_healthy_pairs(board):
    """At each of `GL_HEALTHY_POINTS`: the session's PRIME, then a dose of N = 1 and one of
    N = 2 -- whether both certify."""
    out = []
    for idx_start, rest_offset in GL_HEALTHY_POINTS:
        bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset)
        bench.idle(50)
        r1 = bench.dose(1, idle_tail=60)[1] is not None
        bench.idle(50)
        out.append(r1 and bench.dose(2, idle_tail=60)[1] is not None)
    return out


def test_negative_control_gl_without_its_rc_refuses_healthy_doses_in_the_zero_delay_model(graph):
    """THE ZERO-DELAY CONTROL FOR GL's RC (Step 9n Part 1b fix round 1, the review's M-6). The
    zero-delay model has no gate delays, so the only thing that keeps L's set off the index
    latch on a healthy crossing is the RC node, which follows its source at the END of the tick
    (`Sim._rc_follow`). With U7's Schmitt input moved from L_RC to L_N -- the RC bypassed --
    L reaches U33's D in the same tick as the Z rise that clocks it, and every healthy pair is
    refused; on the placed board every one certifies. If `find_rc_nodes` stopped finding the
    node, or the follower were removed, this test fails by name rather than as a scatter of
    healthy-dose failures. The timed control is
    `test_negative_control_gl_without_its_rc_loses_healthy_doses_to_the_race`."""
    assert gl_healthy_pairs(graph) == [True] * len(GL_HEALTHY_POINTS), (
        "the placed board refused a healthy pair, so the control below would prove nothing")
    reader = [(r, p) for r, p in graph.net_pins[GL_RC_NODE] if graph.pin_type[(r, p)] == "input"]
    assert len(reader) == 1, f"{GL_RC_NODE}'s readers are {reader}, not U7's input alone"
    no_rc = rewired(graph, {reader[0]: "L_N"})
    assert not find_rc_nodes(no_rc, Sim(no_rc).part), "the RC node survived the bypass"
    got = gl_healthy_pairs(no_rc)
    assert got == [False] * len(GL_HEALTHY_POINTS), (
        f"without its RC GL still certified healthy pairs {got} in the zero-delay model, so the "
        "model's RC node is not what keeps L off the index latch")


def test_a_crossing_below_the_floor_is_neither_a_revolution_mark_nor_ignored(graph):
    """THE STRUCTURAL STATEMENT OF FIX ROUND 3's CRITICAL FIX, in four gates.

    `IDX_TICK` -- the tick that reloads the watchdog, ends a park and feeds `HOMED` -- is
    no longer set by every index crossing. Its `D` is `IDX_HONOUR`, so the crossing's own
    clock edge latches the DECISION rather than the event, which is also what keeps the
    reload out of a combinational loop with the counter it reloads.

    And a crossing below the floor is not merely ignored: `IDX_RAW` sets on every
    crossing, and `EARLY_N` turns "a crossing arrived during a dose, it was not going to
    be honoured, and `v` was already past the freshness threshold" into a stall. Ignoring
    is not enough, and `test_negative_control_without_the_early_crossing_trip_a_ring_is_
    certified` is why: a ring that is merely ignored simply waits for the floor."""
    part, ins = _driver(graph, "IDX_HONOUR")
    assert (part, ins) == ("74HC00", ["PARK_N", "V_LT_OR_L"]), (
        f"IDX_HONOUR is {part}{tuple(ins)}; it must be NAND(V_LT_OR_L, PARK_N), i.e. "
        f"(v >= {V_FLOOR} AND NOT L_D) OR (a park is running) -- GL since Step 9n Part 1b; "
        f"`test_gl_is_the_v_ge_192_term_and_nothing_else` reads the GL half"
    )
    part, ins = _driver(graph, "V_LT_192")
    assert (part, ins) == ("74LS20", ["+5V", "WD_HI_Q1", "WD_HI_Q2", "WD_HI_Q3"]), (
        f"V_LT_192 is {part}{tuple(ins)}; the {V_FLOOR}-step floor is WD_HI's own "
        f"Q3.Q2.Q1, with the preset of 2 that makes Q3 alone the {V_FRESH}-step read"
    )
    part, ins = _driver(graph, "EARLY_N")
    assert (part, ins) == ("74LS20", ["DOSE_ACTIVE", "IDX_RAW", "V_GE_32",
                                      "V_LT_192"]), (
        f"EARLY_N is {part}{tuple(ins)}. All four terms are load-bearing: IDX_RAW is the "
        f"crossing, V_LT_192 says it will not be honoured, V_GE_32 arms the check only "
        f"once the rotor has had {V_ARM} commanded steps to leave the window it was "
        f"parked in, and DOSE_ACTIVE keeps primes and parks out of it"
    )
    part, ins = _driver(graph, "V_GE_32")
    assert (part, ins) == ("74LS32", ["WD_HI_Q2", "WD_HI_Q3"]), (
        f"V_GE_32 is {part}{tuple(ins)}; it must be OR(Q2, Q3), the only monotone read of "
        f"'v >= {V_ARM}' the high nibble offers. At the {V_FRESH}-step arming threshold "
        f"WD_HI's Q3 gives for free, a ring's two rising edges per cycle can STRADDLE the "
        f"fault band -- measured, a 5 Hz ring of +-2 quadrature counts puts them at v = 83 "
        f"and v = 200 and certifies a dose that turned nothing"
    )
    ref, m = dff_unit(graph, "IDX_TICK")
    assert graph.pin_net[(ref, m["D"])] == "IDX_HONOUR", (
        "the index latch's D is not the honour decision, so every crossing is a "
        "revolution mark again"
    )
    ref, m = dff_unit(graph, "STALL")
    assert graph.pin_net[(ref, m["S"])] == "STALL_S_N"
    # FIX ROUND 4 PUT A THIRD TRIP ON THIS LATCH, so the inverter's input is
    # `STALL_S_ANY` and not `STALL_S_X`. The two active-LOW trips are still collapsed
    # together first, which is what this checks; the reverse trip joins them on the OR
    # package and is checked in `test_p_forward_is_now_read_off_the_encoder_instead_of_
    # assumed`.
    part, ins = _driver(graph, "STALL_S_N")
    assert (part, ins) == ("74HC00", ["STALL_S_ANY", "STALL_S_ANY"])
    part, ins = _driver(graph, "STALL_S_ANY")
    assert (part, ins) == ("74LS32", ["REVERSED", "STALL_S_X"])
    part, ins = _driver(graph, "STALL_S_X")
    assert (part, ins) == ("74HC00", ["EARLY_N", "WD_TRIP_N"]), (
        f"the stall latch's set is {part}{tuple(ins)}; it must be the AND of BOTH "
        f"active-LOW trips -- the {V_TRIP}-step watchdog and the early crossing"
    )


def test_the_completion_test_has_a_deadline(graph):
    """`WD_CLK = STEP OR (STEP_CLK AND DOSE_PULSE)`. Round 2 clocked the watchdog from
    `STEP` alone, so `v` froze when the last commanded step was issued and "late, not
    absent" had no deadline at all -- a rotor that wandered into the index window at any
    later time reloaded the counter and completed the dose. The counter now keeps
    counting for as long as the line is still HIGH, which makes the 23-step lag budget
    `_place_witness()` claims into an actual bound."""
    lo, hi = counter_refs(graph)
    assert graph.pin_net[(lo, "5")] == "WD_CLK", (
        "the watchdog's low nibble is not clocked from WD_CLK, so the completion test "
        "has no deadline"
    )
    assert graph.pin_net[(hi, "5")] == "WD_CARRY_N"
    part, ins = _driver(graph, "WD_CLK")
    assert (part, ins) == ("74HC00", ["STEP_N", "WD_RUN_N"])
    part, ins = _driver(graph, "WD_RUN_N")
    assert (part, ins) == ("74HC00", ["DOSE_PULSE", "STEP_CLK"])
    part, ins = _driver(graph, "STEP_N")
    assert (part, ins) == ("74HC00", ["STEP", "STEP"])


def test_the_watchdog_is_zeroed_by_either_panel_button(graph):
    """`WD_MR = NAND(POR_N, PANEL_CLEAR)` = POR OR PRIME OR PURGE. It does two jobs, and
    both were defects round 2 shipped: the stale HIGH line a faulted dose leaves behind
    is cleared the instant a button goes down rather than only when a crossing eventually
    arrives, and the park that follows the release always starts from a zeroed counter,
    so it has its full allowance to reach the index rather than however much of one the
    previous fault happened to leave."""
    lo, hi = counter_refs(graph)
    for ref in (lo, hi):
        assert graph.pin_net[(ref, "14")] == "WD_MR", f"{ref}'s MR is not WD_MR"
    part, ins = _driver(graph, "WD_MR")
    assert (part, ins) == ("74HC00", ["PANEL_CLEAR", "POR_N"])


def test_p_forward_is_now_read_off_the_encoder_instead_of_assumed(graph):
    """THE STRUCTURAL STATEMENT OF FIX ROUND 4, and of why it is a closure rather than a
    fourth threshold.

    Rounds 1-3 each closed a hole with a statement about the TIMING of index crossings --
    a level became an edge, then a start position, then a floor and a deadline. A single
    index pulse per revolution yields CROSSINGS, and crossings do not determine rotation
    without a SIGN, which is why every round's residual had the same shape: some ring rate
    defeats it. `P-FORWARD` -- the rotor does not reverse across the index -- was named as
    a premise at round 3 and left unchecked, and `P-RING` is exactly the set of
    trajectories that violate it undetectably.

    The sign was on the board the whole time. `A` and `B` are landed. Four flip-flops
    sample one channel on each edge of the other -- the textbook race-free quadrature
    decode, since A and B never change together -- so EVERY backward count boundary is
    seen, whichever of the four the encoder's programmed zero happens to put the index on.
    (Every one crossed while the samplers are armed, that is. Until Task 9d Step 8f they
    armed on the edge that raises the line, so the dose's FIRST transition was the one
    they never saw; they now arm from DOSE_ACTIVE. A rotor already behind the window when
    the dose starts needs no backward crossing during it; since Task 9d Step 8g the index
    detector, NEAR, arms them between doses too, so the crossing that put it there is seen.)

    This test reads all four out of the netlist, because the whole value of the fix is that
    it is four and not one: with fewer samplers the guarantee depends on the commissioning
    setting again, and `test_the_cheaper_direction_decodes_all_leave_a_hole` measures what
    that costs."""
    part, ins = _driver(graph, "REV_ARM")
    assert (part, ins) == ("74LS08", ["PARK_N", "REV_ARM_EN"]), (
        f"REV_ARM is {part}{tuple(ins)}; it must be AND(REV_ARM_EN, PARK_N). PARK_N "
        f"because a PURGE's park is a deliberate reverse that also drives the line HIGH "
        f"once v passes {V_FRESH}; it has its own negative control below"
    )
    part, ins = _driver(graph, "REV_ARM_EN")
    assert (part, ins) == ("74LS32", ["DA_OR_NEAR", "DOSE_PULSE"]), (
        f"REV_ARM_EN is {part}{tuple(ins)}; it must be OR(DOSE_PULSE, DA_OR_NEAR). "
        f"DOSE_PULSE because the crossing that certifies a dose routinely lands in the "
        f"tail AFTER DOSE_ACTIVE has fallen; DOSE_ACTIVE (Task 9d Step 8f) because "
        f"DOSE_PULSE rises ON the dose's first quadrature transition, so arming on it "
        f"alone never samples that one; NEAR (Task 9d Step 8g) so a rotor in or just above "
        f"the index window cannot get behind it unseen between doses. Each term has its "
        f"own negative control below"
    )
    part, ins = _driver(graph, "DA_OR_NEAR")
    assert (part, ins) == ("74HC00", ["DA_N", "NEAR_N"]), (
        f"DA_OR_NEAR is {part}{tuple(ins)}; it must be NAND(DA_N, NEAR_N), i.e. "
        f"DOSE_ACTIVE OR NEAR"
    )
    part, ins = _driver(graph, "ENCODER_A_N")
    assert (part, ins) == ("74HC00", ["ENCODER_A", "ENCODER_A"])
    part, ins = _driver(graph, "ENCODER_B_N")
    assert (part, ins) == ("74HC00", ["ENCODER_B", "ENCODER_B"])
    # clock, D, the asynchronous input that holds a DISARMED sampler, and which output
    # carries the active-LOW "this edge was backwards" sense.
    for net, clock, data, hold, sense in (
        ("REV_A_UP_N", "ENCODER_A", "ENCODER_B", "R", "QN"),
        ("REV_A_DN_N", "ENCODER_A_N", "ENCODER_B", "S", "Q"),
        ("REV_B_UP_N", "ENCODER_B", "ENCODER_A", "S", "Q"),
        ("REV_B_DN_N", "ENCODER_B_N", "ENCODER_A", "R", "QN"),
    ):
        ref, m = dff_unit(graph, net)
        assert graph.pin_net[(ref, m["C"])] == clock, (
            f"{net}'s sampler is clocked by {graph.pin_net[(ref, m['C'])]}, not {clock}"
        )
        assert graph.pin_net[(ref, m["D"])] == data, (
            f"{net}'s sampler reads {graph.pin_net[(ref, m['D'])]}; a quadrature decode "
            f"must sample the OTHER channel, which is the half that makes it race-free"
        )
        assert graph.pin_net[(ref, m[hold])] == "REV_ARM", (
            f"{net}'s sampler is not held in the FORWARD state by REV_ARM on its "
            f"{'~RD' if hold == 'R' else '~SD'}, so a disarmed stage does not read forward"
        )
        assert graph.pin_net[(ref, m[sense])] == net, (
            f"{net} does not come off the output whose HIGH means 'no reverse'"
        )
    part, ins = _driver(graph, "REV_A")
    assert (part, ins) == ("74HC00", ["REV_A_DN_N", "REV_A_UP_N"])
    part, ins = _driver(graph, "REV_B")
    assert (part, ins) == ("74HC00", ["REV_B_DN_N", "REV_B_UP_N"])
    part, ins = _driver(graph, "REVERSED")
    assert (part, ins) == ("74LS32", ["REV_A", "REV_B"])
    part, ins = _driver(graph, "STALL_S_ANY")
    assert (part, ins) == ("74LS32", ["REVERSED", "STALL_S_X"]), (
        f"STALL_S_ANY is {part}{tuple(ins)}; the reverse trip must join the other two on "
        f"the stall latch's asynchronous set"
    )
    part, ins = _driver(graph, "STALL_S_N")
    assert (part, ins) == ("74HC00", ["STALL_S_ANY", "STALL_S_ANY"]), (
        "the stall latch's set no longer inverts STALL_S_ANY, so one of the three trips "
        "does not reach it"
    )


def test_a_purge_keeps_the_head_in_reverse_for_the_whole_of_its_park(graph):
    """`DIR = NOT(PARK_REV)`, and `PARK_REV` is set while PURGE's own switch node is held
    LOW and cleared exactly when `PARK` clears. Round 2's `DIR = NOT(PURGE_ACTIVE)`
    returned the head to the DOSE direction at the button's release, while the park was
    still running it -- up to 200 uncounted commanded steps, 50 uL, forward into a line
    the operator had just emptied."""
    part, ins = _driver(graph, "DIR")
    assert (part, ins) == ("74HC14", ["PARK_REV"]), (
        f"DIR is {part}{tuple(ins)}; it must be the inverse of PARK_REV"
    )
    ref, m = dff_unit(graph, "PARK_REV")
    assert graph.pin_net[(ref, m["S"])] == "PURGE_RAW", (
        "PARK_REV is not set by the PURGE switch node"
    )
    assert graph.pin_net[(ref, m["R"])] == "PARK", (
        "PARK_REV's clear is not PARK itself, so the purge direction can outlive the "
        "park it belongs to -- or fail to cover it"
    )


def test_near_is_two_stages_set_by_the_index_and_cleared_only_by_forward_b_motion(graph):
    """THE STRUCTURAL STATEMENT OF TASK 9d STEP 8g's FIX, NB (ruling R-L43; it replaced W',
    which used the same three parts). NEAR is one 74HC74, both stages SET asynchronously
    while `ENCODER_Z` is HIGH (through one Schmitt inverter), each CLOCKED BY ONE EDGE OF
    CHANNEL B, with D chosen so that a FORWARD B edge loads 0 and a backward one loads 1:
      stage 1  C = ENCODER_B (B rising),   D = ENCODER_A_N
      stage 2  C = ENCODER_B_N (B falling), D = ENCODER_A
    (forward is 00 -> 10 -> 11 -> 01 -> 00, the samplers' convention: B rises forward with A
    HIGH and falls forward with A LOW). Each stage's ~RD is the OTHER stage's Q, so the
    first forward B edge taken with `Z` LOW clears that stage, which holds the other clear,
    and both stay locked clear (a 74HC74 ignores its clock while ~RD is LOW) until `Z` is
    HIGH again. A backward edge loads 1 and an edge while `Z` is HIGH is ignored (TI
    SCLS094F Table 8-1: PRE L -> CLK X). Nothing clears it by time. `NEAR_N` is stage 1's ~Q
    and is the only thing NEAR drives; stage 2's ~Q is no-connected. The behaviour is in the
    families' tests, the offset axis's tests and their negative controls; the edge table is
    checked just below this one."""
    part, ins = _driver(graph, "ENC_Z_N")
    assert (part, ins) == ("74HC14", ["ENCODER_Z"]), f"ENC_Z_N is {part}{tuple(ins)}"
    for net, a in (("ENCODER_A_N", "ENCODER_A"), ("ENCODER_B_N", "ENCODER_B")):
        assert _driver(graph, net) == ("74HC00", [a, a]), f"{net} is not NOT({a})"
    ref1, m1 = dff_unit(graph, "NEAR_1")
    ref2, m2 = dff_unit(graph, "NEAR_2")
    want = {(ref1, m1["D"]): "ENCODER_A_N", (ref1, m1["C"]): "ENCODER_B",
            (ref1, m1["S"]): "ENC_Z_N", (ref1, m1["R"]): "NEAR_2",
            (ref1, m1["Q"]): "NEAR_1", (ref1, m1["QN"]): "NEAR_N",
            (ref2, m2["D"]): "ENCODER_A", (ref2, m2["C"]): "ENCODER_B_N",
            (ref2, m2["S"]): "ENC_Z_N", (ref2, m2["R"]): "NEAR_1",
            (ref2, m2["Q"]): "NEAR_2"}
    got = {pin: graph.pin_net.get(pin) for pin in want}
    assert got == want, f"NEAR is wired {got}, not {want}"
    assert ref1 == ref2, "NEAR's two stages are not the two units of one package"
    assert (ref2, m2["QN"]) not in graph.pin_net, "stage 2's ~Q is not no-connected"
    gate_ref, gate_ins = gate_pins(graph, "DA_OR_NEAR")
    near_in = [(gate_ref, p) for p in gate_ins if graph.pin_net[(gate_ref, p)] == "NEAR_N"]
    assert sorted(graph.net_pins["NEAR_N"]) == sorted([(ref1, m1["QN"])] + near_in), (
        f"NEAR_N reaches {graph.net_pins['NEAR_N']}; NEAR must drive only DA_OR_NEAR's gate"
    )


def test_near_is_cleared_by_forward_b_motion_out_of_the_window_and_by_nothing_else(graph):
    """NEAR's edge table, as behaviour, on the zero-delay model. At `ALIGNED_ON` the window's
    A/B state is 00 (AMT11 Figure 1's drawing: Z HIGH with A = B = 0), so channel B's first
    forward edge after the window is its rise into count 2, and NEAR covers the window and
    the count above it. A PRIME parks the rotor in the window, setting NEAR.
      * Backward out of the window, through counts -1 to -4: two backward B edges (they load
        1) and no clear. Waiting 50 ms there clears nothing: NEAR has no time term.
      * Forward from the window: still set in count 1 (that boundary is an A edge), cleared
        on entering count 2 (B rises forward with `Z` LOW), and still clear after a backward
        walk to count 1 (the stages are locked clear until `Z` is HIGH again)."""
    def near(bench):
        return not bench.sim.net["NEAR_N"]
    back = Bench(graph, ALIGNED_ON, release_phase=0.37, rest_offset=0.5)
    assert in_index(back) and near(back), "the PRIME did not leave NEAR set in the window"
    ws = window_start(back)
    for k in range(1, 5):
        move_between_doses(back, ws - k + 0.5)
        assert near(back), f"NEAR cleared {k} count(s) BEHIND the window"
    back.idle(50)
    assert near(back), "NEAR cleared with time"
    fwd = Bench(graph, ALIGNED_ON, release_phase=0.37, rest_offset=0.5)
    ws = window_start(fwd)
    move_between_doses(fwd, ws + 1.5)
    assert near(fwd), "NEAR cleared on the window's upper boundary, an A edge"
    move_between_doses(fwd, ws + 2.5)
    assert not near(fwd), "NEAR did not clear when B rose forward into count 2"
    move_between_doses(fwd, ws + 1.5)
    assert not near(fwd), "a backward B edge out of count 2 set NEAR again"


# ---------------------------------------------------------------------------
# §6.1 case table, every row against both alignments
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_a_healthy_dose_produces_one_pulse_of_the_right_width(graph, revolutions,
                                                              idx_start):
    """§2.2: one HIGH pulse whose RISING edge is encoder-confirmed rotor onset within
    ±1 ms, whose FALLING edge is encoder-confirmed completion, and whose WIDTH is the true
    delivery interval. Four revolutions must give ONE pulse, not four."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start)
    steps = revolutions * STEPS_PER_REV
    assert rise is not None and fall is not None, f"N={revolutions}: no complete pulse"
    assert rise < 1.0, (
        f"N={revolutions}: the pulse rose {rise:.3f} commanded steps ({rise:.3f} ms at "
        f"1 kHz) after the dose began -- §2.2 allows ±1 ms"
    )
    assert steps <= fall <= steps + FALL_SYNC_STEPS, (
        f"N={revolutions}: fell at step {fall}, expected the last commanded step ({steps}) "
        f"plus at most {FALL_SYNC_STEPS} for the freshness synchroniser"
    )
    assert turned == pytest.approx(revolutions, abs=0.01)


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions,stall_at,label", [
    (1, 1, "rotor never moves at all"),
    (4, 1, "rotor never moves at all, 4 revolutions"),
    (1, 100, "stalls mid-dose, 1 revolution"),
    (2, 100, "stalls mid-dose, 2 revolutions"),
    (4, 500, "stalls mid-dose, 4 revolutions"),
    (4, 790, "stalls in the last 10 steps of a 4-revolution dose"),
])
def test_a_stalled_rotor_holds_the_line_high(graph, revolutions, stall_at, label,
                                             idx_start):
    """§2.2: "a dose that started and failed to complete" is HIGH for longer than
    `T_fault`. §5.1: "the encoder never confirms a completed revolution, and the witness
    line decays into FAULT."

    `rotor never moves at all` IS ROUND 1's C1 CASE: on the first build, at the alignment
    §6.1 then instructed, the stall latch's reset was held asserted for the whole dose
    because Z is HIGH while the rotor sits in the index window -- so the line never rose
    and a seized head read as "armed, healthy, idle"."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start, stall_at=stall_at)
    assert rise is not None, (
        f"{label}: the line never went HIGH, so a commanded dose that delivered nothing "
        f"is indistinguishable from 'armed, healthy, idle' (§2.2)"
    )
    assert fall is None, (
        f"{label}: the line fell at step {fall} after turning {turned:.3f} rev of "
        f"{revolutions} -- it claimed a delivery it cannot support"
    )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions,at_rev", [
    (2, 1), (3, 1), (3, 2), (4, 1), (4, 2), (4, 3),
])
def test_a_stall_on_an_exact_revolution_boundary_is_not_a_complete_dose(graph, revolutions,
                                                                       at_rev, idx_start):
    """ROUND 1's C2 CASE, and the worst one: the rotor completes a whole number of
    revolutions and then stops dead, which parks it exactly where a healthy dose would
    end -- inside the index window. No test that looks at `Z` alone can tell this case
    from a completed dose."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start,
                                  stall_at=at_rev * STEPS_PER_REV + 1)
    assert turned == pytest.approx(at_rev, abs=0.01), "the rotor model did not stall where asked"
    assert rise is not None, "the line never went HIGH on a dose that began and failed"
    assert fall is None, (
        f"a {revolutions}-revolution dose was certified complete after {turned:.3f} "
        f"revolutions -- {100.0 * (revolutions - turned) / revolutions:.0f}% "
        f"under-delivery reported as success"
    )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_an_unplugged_encoder_reads_as_a_fault_and_not_as_silence(graph, idx_start):
    """The three 100k pull-downs give A, B and Z a defined LOW when the cable is absent,
    so no index edge ever arrives, the freshness counter runs past 96 and the line goes
    HIGH. Without it, an unplugged encoder -- or a dead drive, or an open motor coil --
    would deliver juice (or not) and record nothing at all.

    `park=False` because a board whose encoder is unplugged cannot park; that path is its
    own test below."""
    rise, fall, _ = run_dose(graph, 1, idx_start, encoder_present=False, park=False,
                             stall_clear=True)
    assert rise is not None and fall is None


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_a_dead_rotor_raises_the_line_on_the_freshness_threshold(graph, idx_start):
    """The rise in that case comes from the watchdog counter, not from the encoder, and it
    has to land where WD_HI's own Q3 puts it: 96 commanded steps after the last index
    crossing, ±1 step of the reload slop `_place_witness()` documents."""
    rise, fall, _ = run_dose(graph, 1, idx_start, stall_at=1)
    assert fall is None
    assert V_FRESH - 2 <= rise <= V_FRESH + 2, (
        f"the line rose at step {rise}, not at the {V_FRESH} commanded steps WD_HI's Q3 "
        f"gives -- the threshold moved, or something else is forcing the rise"
    )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_back_to_back_doses_each_complete_on_their_own_evidence(graph, idx_start):
    """§3.1's sustained maximum is four doses a second. The freshness counter is reloaded
    by the final index crossing of each dose and there is no STEP in the gap to advance
    it, so dose n+1 starts from a reloaded counter -- and, since IDX_TICK is cleared only
    by a commanded step, it also starts HOMED."""
    bench = Bench(graph, idx_start)
    for i in range(4):
        rise, fall, turned = bench.dose(1, idle_tail=60)
        assert rise is not None and fall is not None, f"dose {i + 1} did not complete"
        assert STEPS_PER_REV <= fall <= STEPS_PER_REV + FALL_SYNC_STEPS, (
            f"dose {i + 1} fell at {fall}")
        assert turned == pytest.approx(1.0, abs=0.01)
        bench.idle(50)


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_a_late_final_crossing_makes_the_pulse_late_not_absent(graph, idx_start):
    """§6.1: "the pulse is late, not absent". A loaded stepper's rotor lags the commanded
    phase and generally reaches its Nth revolution a few milliseconds after the last
    step, with the step train already stopped. STEP stopping freezes the freshness
    counter, so the crossing still reloads it and the pulse still falls."""
    rise, fall, turned = run_dose(graph, 1, idx_start, slip=0.02, coast=0.025,
                                  idle_tail=300)
    assert rise is not None, "no rise"
    assert fall is not None, (
        "a rotor that reached its full revolution during the settling tail did not "
        "complete -- §6.1 promises late, not absent"
    )
    assert fall > STEPS_PER_REV, f"fell at {fall}, which is not late"
    assert turned >= 1.0, f"the rotor only reached {turned:.4f} revolutions"


# ---------------------------------------------------------------------------
# The index park -- the mechanism fix round 2 adds
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("release_phase", RELEASE_PHASES)
def test_the_park_lands_the_rotor_on_the_index_from_any_release_phase(graph,
                                                                     release_phase):
    """THE PROPERTY THE WHOLE FIX EXISTS FOR. Wherever the operator lets go of PRIME, the
    board's own PARK latch runs the head on to the next index crossing and stops there --
    so the rotor's rest phase is ~0 for the next dose no matter what, and the commissioning
    band round 1 documented has nothing left to be outside of."""
    bench = Bench(graph, ALIGNED_ON, release_phase=release_phase)
    p = rest_phase(bench.shaft, bench.idx_start)
    assert p < 1.0 / STEPS_PER_REV or p > 1 - 1.0 / STEPS_PER_REV, (
        f"released at {release_phase:.2f}, the park left the rotor {p:.4f} revolutions "
        f"past the index -- it is supposed to stop ON it"
    )
    assert bench.sim.net["IDX_TICK"] is True, (
        "the park ended without IDX_TICK standing, so the next dose will not read HOMED"
    )
    assert bench.park_steps <= STEPS_PER_REV + 2, (
        f"the park ran {bench.park_steps} commanded steps; one revolution is the most it "
        f"should ever need"
    )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("release_phase", RELEASE_PHASES_COARSE)
@pytest.mark.parametrize("revolutions", [1, 4])
def test_a_dose_after_a_prime_released_anywhere_completes_normally(graph, release_phase,
                                                                   revolutions, idx_start):
    """Round 1's concern, closed. Above `p = 0.48` its circuit faulted on every dose until
    the head was jogged back by hand, with no phase indicator anywhere; below it, it
    mis-certified. Now the release phase does not reach the dose at all."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start,
                                  release_phase=release_phase)
    assert rise is not None and fall is not None, (
        f"a healthy {revolutions}-revolution dose after a PRIME released at "
        f"p = {release_phase:.2f} did not complete"
    )
    assert (revolutions * STEPS_PER_REV <= fall
            <= revolutions * STEPS_PER_REV + FALL_SYNC_STEPS)
    assert turned == pytest.approx(revolutions, abs=0.01)


def test_a_park_with_a_dead_encoder_stops_on_the_watchdog_instead_of_running_forever(graph):
    """The one thing that could have made the park worse than the problem it solves: a
    park whose terminating crossing never arrives. The stall latch is the bound -- 223
    commanded steps without an index, `STALL` clears `PARK`, the head stops, and the
    latched stall is the correct report rather than a puddle on the bench."""
    bench = Bench(graph, ALIGNED_ON, encoder_present=False, park=False)
    parked = bench.prime(release_phase=0.0, hold_revs=0.0, max_park=600)
    assert parked < 600, "the park never ended -- with no encoder it would run the head dry"
    # 255, not 223, and the difference is worth stating rather than rounding away: MR
    # is asserted by POR *and, as of fix round 3, by either panel button*, so a park
    # always starts from counters holding 0000 rather than the (h=2, 0) preset an index
    # crossing loads -- and TCU is therefore 2 nibbles, 32 commanded steps, further off.
    # That is deliberate: 255 is the allowance the park needs to be sure of reaching an
    # index one revolution away from wherever the last dose left `v`, which is exactly
    # what round 2's tapped-PRIME stranding was short of.
    assert parked <= 255 + 2, (
        f"the park ran {parked} commanded steps. A park's trip sits at 255 rather than "
        f"{V_TRIP} because MR (POR or either panel button) clears the counters rather "
        f"than loading their preset; within a dose it is {V_TRIP}"
    )
    assert bench.sim.net["STALL"] is True, "the park ended but no stall was latched"
    rise, fall, _ = bench.dose(1)
    assert rise is not None and fall is None, (
        "a board whose encoder never answered during a park certified the next dose"
    )


# ---------------------------------------------------------------------------
# The phase hole round 1 shipped -- pinned as a regression, both halves
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("p", [0.10, 0.20, 0.30, 0.40, 0.45, 0.47])
@pytest.mark.parametrize("revolutions", [1, 2, 4])
def test_a_dose_that_did_not_start_at_the_index_is_never_certified(graph, p, revolutions):
    """THE ROUND-1 CRITICAL, PINNED. Put the rotor at rest phase `p` WITHOUT a park -- the
    state round 1's circuit treated as the normal, documented, in-band case -- and stall
    it two steps after its last reachable index crossing. Round 1 emitted a full-length
    pulse here, certifying up to 46.5% under-delivery at N = 1 and 11.6% at N = 4. HOMED
    is what refuses it now: the dose did not begin at the index, so nothing this stage can
    measure bounds how far the rotor turned.

    `hold_revs=0.0` and a doctored index position are how the rotor is placed at `p` with
    no park: the board is left exactly as power-on found it, which is the honest model of
    "somebody moved the head and the box does not know"."""
    idx_start = int(round((1.0 - p) * CPR)) % CPR
    # Since Step 9p the harness's own power-up (the stall latch SET) closes the ARM gate, so no
    # dose starts at all (`test_a_dose_before_the_first_prime_cannot_be_certified`); HOMED's
    # refusal is tested from the other power-up, the stall latch clear.
    bench = Bench(graph, idx_start, park=False, stall_clear=True)
    steps = revolutions * STEPS_PER_REV
    # From rest phase `p` the k-th index crossing happens after exactly `k - p`
    # revolutions of shaft rotation, so the LAST crossing a dose of N revolutions can
    # reach is k = floor(N + p) -- NOT floor(N - p), which is what this line said until
    # the figures for the report were collected and showed the rotor stalling at step 1
    # instead. It still failed, for the wrong reason. The point of this test is the case
    # where the rotor gets ALL the way to its final reachable crossing and stops two steps
    # later, which is the shape round 1 certified.
    last_cross = int(round((int(revolutions + p + 1e-9) - p) * STEPS_PER_REV))
    assert 1 <= last_cross <= steps, (
        f"p={p}, N={revolutions}: computed last crossing at step {last_cross}, outside "
        f"the dose -- the arithmetic, not the circuit, is wrong"
    )
    rise, fall, turned = bench.dose(revolutions, stall_at=last_cross + 2)
    assert rise is not None, "the line never went HIGH on a dose that began and failed"
    assert fall is None, (
        f"p={p}, N={revolutions}: the pulse fell after {turned:.3f} revolutions -- "
        f"{100.0 * (revolutions - turned) / revolutions:.1f}% under-delivery certified as "
        f"a complete dose. This is round 1's defect, back"
    )


def test_a_dose_before_the_first_prime_cannot_be_certified(graph):
    """At power-on the rotor's phase is genuinely unknown, and POR clears IDX_TICK rather
    than setting it, so HOMED reads LOW and the first dose faults until a prime has parked
    the head. That is a real behaviour change and it is deliberate: round 1's POR SET
    IDX_TICK, which would have made the board claim "the rotor is at the index" at the one
    moment it cannot know. Fail-safe, self-announcing, and one PRIME to recover -- which
    is the start-of-session operation anyway.

    STEP 9p: TWO POWER-UPS. With the stall latch SET at power-up (this harness's own, and one
    a real board can have) the stall hold closes the ARM gate and the dose never starts: no
    step, the latch held reset, the gate closed until the PRIME. With it clear (`stall_clear`)
    the dose runs, and HOMED refuses it as before."""
    bench = Bench(graph, ALIGNED_ON, park=False)
    assert bench.sim.net["STALL_N"] is False and bench.sim.net["ARM_GATE_X"] is False
    rise, fall, turned = bench.dose(1)
    assert bench.abandoned_at == 0 and fall is None and turned == pytest.approx(0.0, abs=0.01), (
        "a dose started with the stall latch set at power-up")
    rise, fall, turned = run_dose(graph, 1, ALIGNED_ON, park=False, stall_clear=True)
    assert turned == pytest.approx(1.0, abs=0.01), "the rotor model did not turn"
    assert rise is not None
    assert fall is None, (
        "the first dose after power-on was certified without the board ever having "
        "observed where the rotor started"
    )
    # ... and the recovery is exactly one prime.
    bench = Bench(graph, ALIGNED_ON, park=False)
    bench.prime(release_phase=0.33)
    rise, fall, turned = bench.dose(1)
    assert rise is not None and fall is not None and turned == pytest.approx(1.0, abs=0.01), (
        "a PRIME did not restore the board to a state in which a dose can be certified"
    )


def test_a_dose_contaminated_by_a_mid_flight_prime_is_not_certified(graph):
    """Holding PRIME during a dose runs the head uncounted and then resumes the dose from
    wherever the rotor ended up. Round 1 could certify that -- and could certify it having
    delivered MORE than the commanded volume, since the prime's own rotation counted
    toward nothing. HOMED's reset is RUN_PERMIT, so pressing either button clears it for
    the remainder of the dose in flight.

    FIX ROUND 5: THIS TEST DESCRIBED A HARNESS THAT DID NOT EXIST UNTIL NOW. `prime_at`
    pressed the button without running the head -- `Bench.dose()`'s own docstring said so
    in as many words, "`purge_at` MOVES THE HEAD, which `prime_at` deliberately does not"
    -- so the "uncounted motion" this test names was zero and the OVER-delivery it exists
    to refuse could not happen in the model. Both buttons now run the head in the board's
    own `DIR`, and the first assertion below is that the uncounted motion is real, because
    a test whose premise is not established is not testing anything.

    STEP 9p FIX ROUND 1 (ruling R-L103): ON THE PLACED BOARD THE PRESS ENDS THE DOSE. The PRIME
    closes the ARM gate, which is a term of the dose latch's reset (through ARM since Step 9t), so the dose is abandoned at the
    press and never resumes: the head turns only the PRIME's own way to the next index, one
    revolution in all, and the witness's dark from the onset is under a 2-revolution min_dose even
    with ARM_SW never withdrawn. The premise below -- the dose RESUMES after the PRIME, over-
    delivering uncounted, and HOMED alone refuses it -- is run on 3a3347d's wiring (U208 pin 6 on
    STALL_N), where it still happens, so HOMED's refusal keeps its moving test."""
    from tests.test_stall_hold import as_3a3347d, config, press
    placed, out = press(graph, 2, "prime_at", 150, tail=200)
    assert placed.abandoned_by == "button" and abs(placed.abandoned_at - 150) < 1.0
    assert out["turned"] == pytest.approx(1.0, abs=0.01), out
    assert out["dark_ms"] < config(2).min_dose_ms and out["pulse_at_reopen"] is False, out
    bench = Bench(as_3a3347d(graph), ALIGNED_ON)
    rise, fall, turned = bench.dose(2, prime_at=150)
    assert rise is not None
    assert turned > 2.0 + 0.05, (
        f"the mid-flight PRIME delivered {turned:.4f} revolutions against a commanded 2.0 "
        f"-- it is supposed to run the head UNCOUNTED and OVER-deliver, which is the whole "
        f"reason the dose must not be certified. A prime that does not prime is not a prime"
    )
    assert fall is None, (
        f"a dose interrupted by a PRIME was certified after {turned:.3f} revolutions of "
        f"largely uncounted motion"
    )
    # And the next dose, after a fresh prime, is judged cleanly.
    bench.prime(release_phase=0.6)
    rise, fall, turned = bench.dose(2)
    assert rise is not None and fall is not None and turned == pytest.approx(2.0, abs=0.01)


# ---------------------------------------------------------------------------
# The under-delivery bound, swept rather than argued
# ---------------------------------------------------------------------------

SLIPS = [0.0, 0.002, 0.005, 0.01, 0.02, 0.05, 0.10, 0.25]


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
@pytest.mark.parametrize("slip", SLIPS)
def test_cumulative_slip_never_certifies_a_short_dose(graph, revolutions, slip,
                                                      idx_start):
    """Cumulative slip -- a rotor that keeps turning but loses ground, never actually
    stopping. The claim is one-directional and that is the point: the pulse may fail to
    fall on a dose that was very nearly complete (fail-safe), but it may never fall on one
    that was not."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start, slip=slip)
    assert rise is not None, "a commanded dose produced no rising edge at all"
    if fall is not None:
        assert turned >= revolutions - 0.01, (
            f"N={revolutions}, slip={slip}: the pulse fell after {turned:.4f} "
            f"revolutions -- {100.0 * (revolutions - turned) / revolutions:.2f}% "
            f"under-delivery certified as a complete dose"
        )


@pytest.mark.slow  # 2400-config sweep; ~33 min. See pyproject "slow" marker.
def test_the_under_delivery_bound_is_zero_for_every_forward_trajectory(graph):
    """The bound §6.1 states, measured rather than asserted, over the axes that matter --
    AND, since fix round 3, split honestly in two, because the two halves are no longer
    the same claim.

    THE HISTORY OF THIS SWEEP IS THE HISTORY OF THE TASK. Round 1's version returned
    0.0000% on a circuit that certified 46.5%: it swept N, stall point, slip and index
    alignment and had no REST PHASE axis, because its two alignments were 1/800 of a
    revolution apart. Round 2 added the prime release phase and returned 0.0000% on a
    circuit that certified 100%: it had no axis on which the rotor could move BACKWARDS,
    and no DIRECTION axis either -- every prime in it ran forwards.

    Fix round 3 adds both, and they are asserted as axes rather than merely used:
      * the PRIMING OPERATION -- PRIME (forward) and PURGE (reverse), so a dose that
        follows a purge's own reverse park is covered;
      * the ROTOR TRAJECTORY -- uniform, and RINGING.
    `test_the_release_phase_sweep_is_actually_a_circle` and
    `test_the_ring_sweep_spans_the_band_no_timing_test_could_catch` fail first if either
    is collapsed -- and fix round 4 adds a third, the REST OFFSET, guarded by
    `test_the_rest_offset_axis_is_real`, which is the axis round 3's own residual turned
    on and which no sweep varied.

    WHY TWO ASSERTIONS AND NOT ONE. The 0% claim is a claim about rotors for which
    P-FORWARD holds -- ones that do not reverse across the index. It is FALSE as a claim
    about ringing rotors and always will be, because of P-RING: a ring one of whose
    crossings lands in the honest [192, 223] acceptance band, with none in [32, 192), is
    indistinguishable from a revolution by index timing alone. Writing one assertion over
    both families would have forced a choice between a green suite and a true statement,
    and round 2 is what that choice looks like from the other side.

    THE SECOND ASSERTION IS A BUDGET, NOT A ZERO. It pins how many of these configurations
    are blind so the residual cannot grow silently; `test_p_ring_...` pins that it still
    exists at all.

    FIX ROUND 5 SPLITS THE SWEEP FROM ITS ASSERTIONS, so that the identical sweep can be
    run against the DELAY-ANNOTATED model as well (tests/test_timed_model.py). It is the
    same function, not a second sweep that resembles it: round 4's headline "0.0000%" was
    produced by a model that cannot represent the defect round 5 found, and the answer to
    that is to run the sweep somewhere else, not to write another one."""
    runs, offsets_seen, worst, worst_case, blind = under_delivery_sweep(graph)
    _assert_under_delivery(runs, offsets_seen, worst, worst_case, blind)


def under_delivery_sweep(graph):
    """The sweep itself, with no assertions in it -- see the caller above for what it is
    and why each axis is there. Returns (runs, offsets_seen, worst, worst_case, blind)."""
    worst = 0.0
    worst_case = None
    blind = []
    runs = 0
    offsets_seen = set()
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
      # THREE REST OFFSETS. This comment used to say they were "CHOSEN SO A PURGE MIRRORS
      # EACH ONE ONTO A DIFFERENT VALUE (a purge's reverse park lands at -offset mod one
      # commanded step), so the two priming operations between them reach SIX distinct
      # offsets rather than three". The mirroring was the harness turning the rotor round
      # mid-step (Task 9d Step 8g, `Bench._one_step`): the translator latches `DIR`, so a
      # PURGE leaves the offset where it found it. The six distinct values `offsets_seen`
      # guards now come from the two alignments, which are one count apart. What a PURGE
      # contributes instead is the OTHER SIDE of the window: from 2.0 and 6.5 it leaves the
      # rotor six and two counts behind it at ALIGNED_ON, and all three offsets leave it
      # behind at ALIGNED_BEFORE; there a healthy dose straight after the PURGE is refused
      # (premise P-PRIME-AFTER-PURGE), which this sweep, counting only under-delivery
      # among CERTIFIED doses, does not register as a change.
      # The release-phase axis is three rather than round 3's five to pay for it; the
      # park makes the release phase irrelevant by construction and two dedicated tests
      # sweep it across the whole circle, whereas nothing else sweeps the offset.
      for rest_offset in (0.5, 2.0, 6.5):
        for release_phase in (0.0, 0.47, 0.90):
            for purge in (False, True):
                for revolutions in (1, 2, 3, 4):
                    bench = Bench(graph, idx_start, park=False,
                                  rest_offset=rest_offset)
                    bench.prime(release_phase=release_phase, purge=purge)
                    offsets_seen.add(round((bench.shaft - idx_start)
                                           % COUNTS_PER_STEP, 6))
                    steps = revolutions * STEPS_PER_REV
                    trajectories = [
                        ("uniform", None, None, None),
                        ("uniform", None, 1, None),
                        ("uniform", None, steps // 2, None),
                        ("uniform", None, steps - 5, None),
                        ("ring", 1, None, 64),
                        ("ring", 1, None, 160),
                        ("ring", steps // 2, None, 96),
                        ("ring", steps // 2, None, 300),
                    ]
                    trajectories += [("uniform", None, r * STEPS_PER_REV + 1, None)
                                     for r in range(1, revolutions)]
                    for kind, jam, stall_at, half in trajectories:
                        for slip in (0.0, 0.05):
                            if kind == "uniform":
                                rotor = rotor_uniform(revolutions, stall_at=stall_at,
                                                      slip=slip)
                            else:
                                rotor = rotor_ringing(revolutions, jam, 8.0, 2 * half,
                                                      slip=slip)
                            _r, fall, turned = bench.dose(revolutions, rotor=rotor,
                                                          idle_tail=120)
                            runs += 1
                            if fall is None:
                                bench.prime(release_phase=release_phase, hold_revs=0.0,
                                            purge=purge)
                                continue
                            shortfall = (revolutions - turned) / revolutions
                            if shortfall <= 0.0001:
                                continue
                            if kind == "ring":
                                blind.append((idx_start, release_phase, purge, revolutions,
                                              jam, half, slip, round(turned, 4)))
                            elif shortfall > worst:
                                worst, worst_case = shortfall, (
                                    idx_start, release_phase, purge, revolutions, stall_at,
                                    slip, turned)
    return runs, offsets_seen, worst, worst_case, blind


def _assert_under_delivery(runs, offsets_seen, worst, worst_case, blind):
    assert runs >= 2400, f"the sweep shrank to {runs} configurations"
    assert len(offsets_seen) >= 6, (
        f"the sweep only reached rest offsets {sorted(offsets_seen)}. That is the axis "
        f"fix round 4 added and the one that decided blindness before it was an axis at "
        f"all; a sweep that collapses it is round 3's sweep with more rows"
    )
    assert worst <= 0.0001, (
        f"the largest under-delivery certified as a complete dose, among rotors that do "
        f"not reverse across the index, is {100 * worst:.2f}% "
        f"(idx_start, release_phase, purge, N, stall_at, slip, revolutions turned) = "
        f"{worst_case}"
    )
    # RING_BLIND_BUDGET and RING_PERIODS_CAUGHT are defined with the premise tests
    # further down, next to the measurement that produced them. The budget is ZERO as of
    # fix round 4; it was 10 at round 3, on a sweep with no rest-offset axis.
    assert len(blind) <= RING_BLIND_BUDGET, (
        f"{len(blind)} of {runs} configurations are P-RING blind spots, against a budget "
        f"of {RING_BLIND_BUDGET}. Read `_place_witness()`'s P-RING entry before assuming "
        f"this is a test to retune -- a non-zero value here is a welfare claim:\n  "
        + "\n  ".join(str(b) for b in blind[:12])
    )


def test_the_ring_sweep_spans_the_band_no_timing_test_could_catch(graph):
    """THE AXIS FIX ROUND 3 ADDED, guarded the same way the other three are -- and the
    guard is a different one now, because the thing it was guarding has gone.

    Round 3's version asserted that the ring sweep visited BOTH SIDES of a documented blind
    band and, crucially, that no half-period INSIDE that band appeared in the caught list:
    with a timing-only closure, a ring at ~200 commanded steps per crossing is
    indistinguishable from a revolution, so a caught case in there would have meant the
    measurement was wrong. Fix round 4 does not distinguish them by timing, so the band is
    now in the caught list on purpose, and the guard that matters is that it is IN it --
    plus the fast and slow ends, which the floor and the deadline are still the only things
    catching."""
    assert min(RING_PERIODS_CAUGHT) <= 4, "the ring sweep has no fast rings in it"
    assert max(RING_PERIODS_CAUGHT) >= 600, "the ring sweep has no slow rings in it"
    for p in RING_PERIODS_ROUND3_BLIND:
        assert p in RING_PERIODS_CAUGHT, (
            f"half-period {p} was blind at fix round 3 and is not in the caught list, so "
            f"nothing here checks that round 4 closed it"
        )
    assert any(p < 192 for p in RING_PERIODS_CAUGHT), "no sub-floor ring in the sweep"
    assert any(p > 223 for p in RING_PERIODS_CAUGHT), "no past-the-deadline ring"



# ---------------------------------------------------------------------------
# NEGATIVE CONTROLS -- the machinery, and then one per fix.
#
# A CHECK THAT CANNOT FAIL IS NOT A CHECK. Round 2 added the `DOSE_PULSE` power-up clock
# and an assertion that the line comes up LOW; the review then rebuilt round 1's circuit
# underneath that assertion and it still passed. Every structural fix below therefore
# ships with the un-fixed wiring as a test: put the defect back, watch the check that is
# supposed to catch it actually catch it.
# ---------------------------------------------------------------------------

def rewired(graph, patches):
    """A COPY of the netlist graph with individual pins moved to other nets.

    `patches` is {(ref, pin): net}. Nothing mutates the shared `graph` fixture."""
    g = copy.deepcopy(graph)
    for (ref, pin), net in patches.items():
        assert (ref, pin) in g.pin_net, f"{ref}.{pin} is not a placed pin"
        old = g.pin_net[(ref, pin)]
        g.net_pins[old].remove((ref, pin))
        g.pin_net[(ref, pin)] = net
        g.net_pins[net].append((ref, pin))
    return g


def dff_unit(graph, q_net):
    """(ref, {role: pin}) for the 74HC74 unit whose Q or ~Q drives `q_net`."""
    drivers = [(r, p) for (r, p), n in graph.pin_net.items()
               if n == q_net and graph.pin_type[(r, p)] == "output"
               and graph.lib_id[r].endswith("74HC74")]
    assert len(drivers) == 1, f"{q_net} is driven by {drivers}"
    ref, pin = drivers[0]
    return ref, DFF[int(graph.pin_unit[(ref, pin)])]


def gate_pins(graph, net):
    """(ref, [input pin numbers]) of the single gate unit that drives `net` -- what a
    negative control needs in order to re-wire one gate's inputs rather than a whole net."""
    drivers = [(r, p) for (r, p), n in graph.pin_net.items()
               if n == net and graph.pin_type[(r, p)] == "output"]
    assert len(drivers) == 1, f"{net} is driven by {drivers}"
    ref, pin = drivers[0]
    unit = graph.pin_unit[(ref, pin)]
    return ref, sorted((p for p in graph.comp_pins[ref]
                        if graph.pin_unit[(ref, p)] == unit
                        and graph.pin_type[(ref, p)] == "input"), key=int)


def counter_refs(graph):
    """(low nibble ref, high nibble ref) of the per-revolution watchdog."""
    hi = [r for r in graph.comp_pins
          if graph.lib_id[r].endswith("74HC193")
          and "WD_HI_Q3" in {graph.pin_net[(r, p)] for p in graph.comp_pins[r]}]
    lo = [r for r in graph.comp_pins
          if graph.lib_id[r].endswith("74HC193")
          and "WD_CARRY_N" in {graph.pin_net[(r, p)] for p in graph.comp_pins[r]}
          and r not in hi]
    assert len(hi) == 1 and len(lo) == 1, (hi, lo)
    return lo[0], hi[0]


def without_samplers(graph, *nets):
    """A copy of the netlist with the named direction samplers switched off, by tying
    each one's CLOCK to GND so it never captures and its output sits at the FORWARD value
    `REV_ARM` holds it to. That is what a board built with fewer flip-flops would do, so
    it is how the cheaper versions of fix round 4 are measured rather than argued about."""
    graph = without_gl(graph)        # Step 9n Part 1b: see `without_gl`
    patches = {}
    for net in nets:
        ref, m = dff_unit(graph, net)
        patches[(ref, m["C"])] = "GND"
    return rewired(graph, patches)


# The four samplers, by the net each one drives. `x1` is one flip-flop (channel A's
# rising edge only), `x2` two on one channel, `x2b` two on different channels, `x4` all
# four. See `test_the_cheaper_direction_decodes_all_leave_a_hole`.
SAMPLER_SETS = {
    "x1": ("REV_A_DN_N", "REV_B_UP_N", "REV_B_DN_N"),
    "x2": ("REV_B_UP_N", "REV_B_DN_N"),
    "x2b": ("REV_A_DN_N", "REV_B_DN_N"),
    "x4": (),
}
ALL_SAMPLERS = ("REV_A_UP_N", "REV_A_DN_N", "REV_B_UP_N", "REV_B_DN_N")


def certifies_a_ring(graph, half_period, amplitude=8.0, revolutions=1, jam_at=1,
                     idx_start=ALIGNED_ON, idle_tail=260, rest_offset=0.0):
    """Does this (possibly sabotaged) board certify a dose in which the rotor jammed at
    `jam_at` and merely oscillated about the index from then on?"""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    _rise, fall, turned = bench.dose(
        revolutions, rotor=rotor_ringing(revolutions, jam_at, amplitude, 2 * half_period),
        idle_tail=idle_tail)
    assert turned < revolutions - 0.01, (
        f"the ring trajectory turned {turned:.4f} of {revolutions} revolutions, so it is "
        f"not the SHORT dose this helper exists to ask about. A jam at commanded step "
        f"{jam_at} leaves the rotor at {(jam_at - 1) / float(STEPS_PER_REV):.4f} "
        f"revolutions and it rings there; if that is a whole dose the trajectory is wrong"
    )
    return fall is not None


# ---------------------------------------------------------------------------
# THE PREMISES. Each one is named in `_place_witness()`'s own closure argument, and each
# one has a test here that VIOLATES it. A premise no test can violate is not a premise,
# it is an assumption -- which is how round 2 shipped a closure whose fact (a) bounded
# NET ROTATION and whose conclusion counted CROSSINGS.
# ---------------------------------------------------------------------------

# FIX ROUND 4: THE BAND THAT USED TO BE BLIND IS IN THIS LIST NOW. Round 3's list stopped
# at 176 and resumed at 256, with the interval between them carried as a measured residual
# -- a ring whose crossings land where an honest revolution's land, which no index-TIMING
# test at any threshold can separate from a revolution. The direction samplers do not
# separate it by timing; they refuse it because the rotor went backwards, which is true of
# every ring at every rate.
RING_PERIODS_CAUGHT = [1, 2, 4, 8, 16, 32, 64, 96, 128, 160, 176,
                       184, 192, 200, 210, 220, 240,
                       256, 300, 400, 600, 800]
# The half-periods round 3 measured as BLIND, kept as their own list so that the claim
# "this round closed exactly that band" is checkable rather than implied by an edit.
RING_PERIODS_ROUND3_BLIND = [184, 192, 200, 210, 220, 240]
# The under-delivery sweep's budget for ring configurations it certifies. Round 3's was
# 10, measured, on a sweep with no rest-offset axis; with the axis added and the samplers
# placed it is ZERO, which is the first time in this task a residual has been a zero
# rather than a number. If this ever needs raising again, read `_place_witness()`'s P-RING
# entry first: a non-zero value here is a welfare claim, not a tuning parameter.
RING_BLIND_BUDGET = 0


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 4])
@pytest.mark.parametrize("half_period", RING_PERIODS_CAUGHT)
def test_p_forward_a_rotor_that_rings_about_the_index_is_not_a_dose(graph, half_period,
                                                                   revolutions, idx_start):
    """PREMISE P-FORWARD, VIOLATED -- and this is round 2's Critical.

    A stepper that loses sync rings against the stator field; it does not stop. Park the
    head on the index, jam it there on the first commanded step, and let it oscillate.
    Every swing re-enters the one-count index window, and under round 2's circuit every
    one of those `Z` edges reloaded the watchdog, so `IDX_FRESH` never dropped, `STALL`
    never latched, `HOMED` was true because the park really had put the rotor on the
    index -- and all four terms of the completion NAND4 were satisfied at the last
    commanded step. 100% under-delivery, certified, at N = 1, 2 and 4, from an
    oscillation of +-0.135 degrees: one thirteenth of one full motor step.

    The closure's fact (a) bounds NET ROTATION from above. It was then used to conclude
    `K <= N` for `K` = the number of CROSSINGS, and crossings are not monotone in
    rotation. What closes it is a floor under the gap between crossings (192 commanded
    steps) plus a fault -- not a shrug -- when a crossing arrives inside the band that is
    too late to be the rotor leaving the window it was parked in and too early to be a
    revolution."""
    assert not certifies_a_ring(graph, half_period, revolutions=revolutions,
                                idx_start=idx_start), (
        f"a rotor that turned nothing at all, ringing about the index with a half-period "
        f"of {half_period} commanded steps, was certified as a complete "
        f"{revolutions}-revolution dose"
    )


@pytest.mark.parametrize("amplitude", [0.6, 0.8, 1.0, 1.2, 2.0, 4.0, 8.0, 16.0, 64.0])
def test_p_exact_any_residual_motion_at_a_stall_is_still_a_stall(graph, amplitude):
    """PREMISE P-EXACT, VIOLATED. Round 2's rotor model set the advance to zero at a
    stall, which made "stalled" and "perfectly still" the same thing. They are not, and
    the difference was worth 100% of a dose: +-0.6 quadrature counts (0.135 degrees) was
    enough. Swept from a third of one quadrature count to four full motor steps, at the
    ring rate a jammed stepper actually has."""
    assert not certifies_a_ring(graph, 64, amplitude=amplitude), (
        f"a stalled rotor with +-{amplitude} quadrature counts of residual motion "
        f"({amplitude * 360.0 / CPR:.3f} degrees) was certified as a complete dose"
    )


@pytest.mark.parametrize("creep", [0.0, 0.25, 0.5, 0.75, 0.9])
@pytest.mark.parametrize("period", [40.0, 300.0, 420.0, 600.0, 1200.0])
@pytest.mark.parametrize("revolutions", [1, 2])
def test_p_forward_a_ratcheting_rotor_never_certifies_a_short_dose(graph, creep, period,
                                                                   revolutions):
    """PREMISE P-FORWARD, VIOLATED IN THE OTHER SHAPE. `rotor_ringing` oscillates about a
    stationary jam; this one CREEPS FORWARD while falling back, which is what an
    intermittently seizing head actually does and which the pure ring does not cover. The
    claim is the usual one-directional one: the pulse may fail to fall on a dose that was
    nearly complete, but it may never fall on one that was short."""
    _r, fall, turned = run_dose(graph, revolutions, ALIGNED_ON,
                                rotor=rotor_ratcheting(revolutions, creep, 8.0, period))
    if fall is not None:
        assert turned >= revolutions - 0.01, (
            f"creep={creep}, period={period}, N={revolutions}: the pulse fell after "
            f"{turned:.4f} revolutions -- "
            f"{100.0 * (revolutions - turned) / revolutions:.2f}% under-delivery certified"
        )


@pytest.mark.parametrize("jam_at", [1, 2, 5, 20, 100, 180])
def test_p_forward_the_jam_may_land_anywhere_including_the_first_step(graph, jam_at):
    """The park puts the rotor ON the index at the start of every dose, so the region
    where a ring is most dangerous is exactly where the most likely mechanical failure
    lands: a head that jams as it starts. Swept across the dose rather than assumed."""
    assert not certifies_a_ring(graph, 64, jam_at=jam_at), (
        f"a head that jammed at commanded step {jam_at} and rang there was certified"
    )


@pytest.mark.parametrize("half_period", RING_PERIODS_ROUND3_BLIND)
@pytest.mark.parametrize("rest_offset", REST_OFFSETS)
def test_p_ring_the_band_round_3_could_not_see_is_refused_at_every_rest_offset(
        graph, half_period, rest_offset):
    """PREMISE P-RING, CLOSED -- and this test replaces one that asserted the opposite.

    Round 3 shipped `test_p_ring_a_ring_inside_the_honest_revolution_band_is_still_
    certified`, a CHARACTERISATION test whose assertion was that the board is fooled. It
    was the honest thing to write at the time and it is the right thing to delete now: the
    residual it pinned was a ring one of whose crossings lands where an honest revolution's
    index-to-index gap lands, which no index-TIMING test at any threshold can separate from
    a revolution. That argument was correct and it is not the argument this round makes.
    The direction samplers do not separate the two by timing. They refuse the ring because
    the rotor WENT BACKWARDS, which is true of every ring at every rate and is false of
    every revolution.

    Swept across the whole of that band AND across the rest offset, because the offset is
    what decided blindness before and a fix that closed the band at one offset and not
    another would look identical to this one at the offset round 3 happened to run."""
    assert not certifies_a_ring(graph, half_period, rest_offset=rest_offset), (
        f"a rotor that turned nothing, ringing with a half-period of {half_period} "
        f"commanded steps at rest offset {rest_offset}, was certified as a complete dose. "
        f"This is exactly round 3's residual and this round exists to close it"
    )


@pytest.mark.parametrize("amplitude", [0.5, 1.0, 2.0, 8.0, 64.0])
@pytest.mark.parametrize("rest_offset", REST_OFFSETS_COARSE)
def test_p_ring_the_closure_does_not_depend_on_the_rings_amplitude(graph, amplitude,
                                                                   rest_offset):
    """AND THE OTHER AXIS, because "it works at +-8 counts" is what round 3's sweep could
    have said about a fix that only works at +-8 counts.

    THE ARGUMENT THIS IS TESTING, stated so a failure can be read against it: the index
    window is ONE quadrature count wide (datasheet I = P/2), so BOTH of its edges are count
    boundaries. A ring that never crosses a count boundary therefore produces no index edge
    at all and cannot certify anything; a ring that does cross one, crosses it backwards
    once per cycle, and all four samplers together see every count boundary crossed during
    the dose -- every one but the dose's first transition until Task 9d Step 8f, which is
    what `test_a_dose_whose_first_edge_is_backwards_and_that_turned_nothing_is_refused`
    pins. A rotor already behind the window when the dose starts needs no backward
    crossing during it; since Task 9d Step 8g NEAR arms the samplers for the one that put
    it there (to within the sub-count residual, P-INDEX, which GL refuses). There is no amplitude in that argument, which is why there is no amplitude in
    the result."""
    assert not certifies_a_ring(graph, 210, amplitude=amplitude,
                                rest_offset=rest_offset), (
        f"a ring of +-{amplitude} quadrature counts ({amplitude * 360.0 / CPR:.3f} deg) "
        f"at rest offset {rest_offset} was certified having turned nothing"
    )


# THE DOSE'S FIRST EDGE (Task 9d Step 8f). Every case below rests the rotor INSIDE the
# one-count index window, which is where the park leaves it at `ALIGNED_ON` for a rest
# offset under one count and at `ALIGNED_BEFORE` for one of three or more (the window
# there is one count earlier, so the park's last step ends in it). Every other rest
# offset leaves the rotor past the window, and this trajectory cannot reach the window
# from there.
FIRST_EDGE_IN_WINDOW = [
    pytest.param(ALIGNED_ON, 0.0, id="on-0.0"),
    pytest.param(ALIGNED_ON, 0.5, id="on-0.5"),
    pytest.param(ALIGNED_BEFORE, 3.0, id="before-3.0"),
    pytest.param(ALIGNED_BEFORE, 3.5, id="before-3.5"),
]


def rotor_first_edge_back(t_re):
    """BREAKS P-FORWARD by one quadrature count, ON THE DOSE'S FIRST TRANSITION, and turns
    nothing. On the dose's first sub-tick the rotor steps one count back -- out of the
    index window it was parked in, across the window's own lower edge -- and stalls. At
    `t_re` commanded steps it steps one count forward again, back into the window, which
    is a `Z` rising edge. Net rotation zero."""
    def traj(t):
        return 0.0 if t >= t_re else -1.0
    return traj


def _arm_input(graph, net):
    """(ref, pin) of `DA_OR_NEAR`'s gate input that carries `net` -- `DA_N` (Step 8f's
    first-edge arm, as DOSE_ACTIVE OR ...) or `NEAR_N` (Step 8g's detector, NEAR)."""
    ref, pins = gate_pins(graph, "DA_OR_NEAR")
    hit = [p for p in pins if graph.pin_net[(ref, p)] == net]
    assert len(hit) == 1, f"DA_OR_NEAR's gate has no single {net} input: {pins}"
    return ref, hit[0]


def without_the_first_edge_arm(graph):
    """Task 9d Step 8f's DOSE_ACTIVE arm removed, and nothing else: `DA_OR_NEAR`'s `DA_N`
    input tied HIGH, so it is NAND(1, NEAR_N) = NEAR and `REV_ARM_EN` = OR(DOSE_PULSE,
    NEAR). Until Step 8g this helper put `REV_ARM_EN`'s own DOSE_ACTIVE input on GND.
    NEAR STAYS, and it covers part of what the arm covers: a rotor that starts the dose
    IN the index window, or in the count above it, is watched by NEAR as well, so its first
    edge backwards is refused on this board too. A control that needs the samplers blind to
    the dose's first edge from an in-window rest needs `armed_on_the_line_alone`."""
    return rewired(without_gl(graph), {_arm_input(graph, "DA_N"): "+5V"})


def without_near(graph):
    """Task 9d Step 8g's detector removed, and nothing else: `DA_OR_NEAR`'s `NEAR_N` input
    tied HIGH, so NEAR can never arm the samplers and `DA_OR_NEAR` = NAND(DA_N, 1) =
    DOSE_ACTIVE. Logically this is the board Step 8g started from (Step 8f's A); under
    delays its DOSE_ACTIVE arm runs through DA_N's 74HC86 and one more 74HC00 than that
    board's did -- 23 ns typ, 53 ns max more (Step 8g fix review 1, M2) -- which still arms
    well before any commanded step can move the rotor. The real board is BASE `a4ce7c0`,
    where families b and c were committed as 48 strict xfails. (Until NB this helper was
    `without_the_index_hold`, tying W''s `ZHOLD_N` at the same pin.)"""
    return rewired(without_gl(graph), {_arm_input(graph, "NEAR_N"): "+5V"})


def without_gl(graph):
    """GL (Step 9n Part 1b) removed, and nothing else: U39's input back on `V_LT_192`, so
    `IDX_HONOUR` = NAND(V_LT_192, PARK_N), the board of ba9a1fa. L, its RC and its gates stay
    placed and read by nothing. Under delays this board's v >= 192 term reaches U39 two
    inverters and an AND3 sooner than GL's, as ba9a1fa's did. The control every GL pin is
    measured against: where it certifies an under-delivered dose and the placed board does not,
    the refusal is GL's.

    EVERY OLDER NEGATIVE CONTROL TAKES GL OUT TOO (rule 4 of docs/verifying-the-witness.md:
    disable the fix, and disable everything else). GL refuses many of the cases the earlier
    mechanisms were added for -- families b and c, rings across the index, the race rings --
    so a control that removed only its own mechanism would be refused by GL and stop showing
    what that mechanism does. `without_near`, `without_the_first_edge_arm`,
    `armed_on_the_line_alone`, `with_w_prime`, `without_samplers` and test_timed_model's
    `one_stage` all start from this board, and so do the inline rewires of the controls."""
    readers = [(r, p) for r, p in graph.net_pins.get("V_LT_OR_L", ())
               if graph.pin_type[(r, p)] == "input"]
    if not readers:          # already without GL (or a board from before it): idempotent
        return graph
    (ref, pin), = readers
    return rewired(graph, {(ref, pin): "V_LT_192"})


def armed_on_the_line_alone(graph):
    """Both of `DA_OR_NEAR`'s inputs tied HIGH, so it is NAND(1, 1) = 0 and `REV_ARM_EN` =
    OR(DOSE_PULSE, 0) = DOSE_PULSE: the samplers armed on the line alone, which is the
    board before Task 9d Step 8f, logically. That unit's inputs were tied to GND until Step
    8f; under delays this one arms one OR delay later than the pre-8f board did, which is
    the lenient direction for a control that has to certify. The real pre-8f board is on
    record separately, in `a30a34e`, where the first-edge cases failed as strict xfails."""
    return rewired(without_gl(graph), {_arm_input(graph, "DA_N"): "+5V",
                                       _arm_input(graph, "NEAR_N"): "+5V"})


def with_w_prime(graph):
    """NB's NEGATIVE CONTROL BY REVERSION: the same 74HC74 rewired back to W', the board
    placed before ruling R-L43 -- both stages set while `Z` is HIGH, both clocked by the
    free-running STEP_CLK, stage 1's D on GND and stage 2's on stage 1, both ~RD on +5V,
    stage 2's ~Q into `DA_OR_NEAR`'s gate. The cases W' failed (the dwell in the lower gap,
    the NB review's hunt cases, the PRIME park's ring) must fail on this board again, or
    they no longer show what NB changed."""
    ref1, m1 = dff_unit(graph, "NEAR_1")
    ref2, m2 = dff_unit(graph, "NEAR_2")
    gate_ref, gate_pin = _arm_input(graph, "NEAR_N")
    g = rewired(without_gl(graph), {(ref1, m1["D"]): "GND", (ref1, m1["C"]): "STEP_CLK",
                        (ref1, m1["R"]): "+5V", (ref1, m1["Q"]): "ZHOLD_1",
                        (ref2, m2["D"]): "ZHOLD_1", (ref2, m2["C"]): "STEP_CLK",
                        (ref2, m2["R"]): "+5V", (gate_ref, gate_pin): "ZHOLD_N"})
    for ref, pin in ((ref1, m1["QN"]), (ref2, m2["Q"])):      # W' no-connected these
        net = g.pin_net.pop((ref, pin))
        g.net_pins[net].remove((ref, pin))
        g.comp_pins[ref].remove(pin)
        g.pin_type.pop((ref, pin))
        g.pin_unit.pop((ref, pin))
    g.add(ref2, m2["QN"], g.pin_unit[(ref2, m2["D"])], "output", "ZHOLD_N", g.lib_id[ref2])
    return g


def near_never_clears(graph):
    """NB's CLEAR PATH REMOVED, and nothing else: both of NEAR's clocks tied to GND, so it is
    set by `Z` and never cleared -- the samplers stay armed from the first index passage on.
    That refuses more, never less (it is a superset of NB's arming), so it is the negative
    control for NB's COST claims, not its certify ones: the PRIME park's ring costs a dose
    again on it."""
    ref1, m1 = dff_unit(graph, "NEAR_1")
    ref2, m2 = dff_unit(graph, "NEAR_2")
    return rewired(without_gl(graph), {(ref1, m1["C"]): "GND", (ref2, m2["C"]): "GND"})


PRE_8G = "a4ce7c0"      # Task 9d Step 8f done: the board Step 8g started from
PRE_8G_PARTS = {"74HC86": 1, "74HC74": 8, "74LS27": 1, "74LS20": 2, "74HC00": 3,
                "74HC14": 1, "74LS32": 2, "74HC193": 2, "74LS08": 2}


def the_board_before_step_8g(sheets_dir):
    """THE REAL NETLIST STEP 8g STARTED FROM, read out of git rather than rebuilt: commit
    `a4ce7c0`'s own six sheets, written into `sheets_dir` and read by the same
    `build_graph()`. Step 8f's A only -- `REV_ARM_EN` = OR(`DOSE_PULSE`, `DOSE_ACTIVE`), no
    NEAR, no W' -- with that board's own gates and so its own delays, which `without_near`
    (a rewire of the placed board, logically the same) does not have (Step 8g fix review 1,
    M2; NB placement review 1, M5). Asserted to be that board before it is returned.
    Returns None where this checkout has no git history (a `git archive` copy); the tests
    that use it then compare against `without_near` alone, and
    `test_the_real_board_before_step_8g_is_available` is skipped, so the gap shows."""
    try:
        names = subprocess.run(
            ["git", "ls-tree", "--name-only", PRE_8G, "hardware/juicer/sheets/"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.split()
        for name in names:
            (sheets_dir / Path(name).name).write_bytes(subprocess.run(
                ["git", "show", f"{PRE_8G}:{name}"], cwd=REPO_ROOT, capture_output=True,
                check=True).stdout)
    except (OSError, subprocess.CalledProcessError):
        return None
    g = build_graph(sheets_dir)
    assert "NEAR_N" not in g.net_pins and "ZHOLD_N" not in g.net_pins
    arm = [pin for pin in g.net_pins["REV_ARM_EN"]
           if g.pin_type[pin] == "output"]
    assert len(arm) == 1
    ref, out = arm[0]
    ins = {g.pin_net[(ref, p)] for p in g.comp_pins[ref]
           if g.pin_unit[(ref, p)] == g.pin_unit[(ref, out)] and p != out}
    assert ins == {"DOSE_PULSE", "DOSE_ACTIVE"}, (
        f"{PRE_8G}'s REV_ARM_EN is OR{sorted(ins)}, not OR(DOSE_PULSE, DOSE_ACTIVE)")
    return g


@contextlib.contextmanager
def simulating(board_parts):
    """`Sim` checks that its device models cover exactly the placed witness stage
    (`EXPECTED_PARTS`); a comparison board from another commit has a different stage. This
    swaps the expectation for the duration, and restores it."""
    saved, wanted = dict(EXPECTED_PARTS), dict(board_parts)
    EXPECTED_PARTS.clear()
    EXPECTED_PARTS.update(wanted)
    try:
        yield
    finally:
        EXPECTED_PARTS.clear()
        EXPECTED_PARTS.update(saved)


@pytest.fixture(scope="module")
def pre_8g(tmp_path_factory):
    """`the_board_before_step_8g`, once per module (None without git history)."""
    return the_board_before_step_8g(tmp_path_factory.mktemp("pre_8g_sheets"))


def test_the_real_board_before_step_8g_is_available(pre_8g):
    """The comparison board the residual pins use is the real one. SKIPPED, visibly, in a
    checkout with no git history (a `git archive` copy): the residual pins then compare NB
    against `without_near` alone."""
    if pre_8g is None:
        pytest.skip(f"no git history here, so the netlist of {PRE_8G} cannot be read")
    with simulating(PRE_8G_PARTS):
        bench = Bench(pre_8g, ALIGNED_ON, release_phase=0.37, rest_offset=0.5)
        _r, fall, turned = bench.dose(1)
    assert fall is not None and turned == pytest.approx(1.0, abs=0.001)


def rotor_first_edge_twitch(revolutions):
    """A FULL delivery whose FIRST transition is a one-count backward twitch: one count
    back on the dose's first sub-tick, still until half a commanded step, then forward at
    the commanded rate to the whole rotation. It lags the commanded phase by 3 counts
    throughout, so it ends 3/4 of a commanded step late (t = 200.75 at N = 1), inside
    every budget. It never leads the commanded phase."""
    steps = revolutions * STEPS_PER_REV

    def traj(t):
        if t < 0.5:
            return -1.0
        return min((t - 0.5) * COUNTS_PER_STEP - 1.0, float(steps) * COUNTS_PER_STEP)
    return traj


@pytest.mark.parametrize("t_re", [195.5, 215.5])
@pytest.mark.parametrize("idx_start, rest_offset", FIRST_EDGE_IN_WINDOW)
def test_a_dose_whose_first_edge_is_backwards_and_that_turned_nothing_is_refused(
        graph, idx_start, rest_offset, t_re):
    """THE CASE TASK 9c's CLOSURE GRID NEVER TRIED: the dose's FIRST quadrature
    transition is the one that goes backwards. Task 9d Step 8f; committed failing in
    `a30a34e` before the circuit changed, and kept.

    UNTIL STEP 8f THE BOARD CERTIFIED IT, all 8 cases here. The first transition is what
    sets `MOVED`, so it was the edge that raised `DOSE_PULSE` and, through what was then
    `REV_ARM = AND(DOSE_PULSE, PARK_N)`, armed the four direction samplers. The sampler
    clocked by that very edge was still held FORWARD by its asynchronous input when the
    edge arrived (73 ns before `REV_ARM` rose, at typ), so the one backward count was never
    seen. The rotor then sat one count behind the window until `t_re`, stepped back into
    it, and that `Z` edge landed at v >= 192 and was HONOURED: a revolution mark for a
    rotor that turned nothing. `t_re` 195.5 is inside the dose (the line fell at the last
    commanded step) and 215.5 is in the tail, before the 223 deadline.

    NOW `REV_ARM = AND(OR(DOSE_PULSE, DOSE_ACTIVE), PARK_N)`: the samplers are armed from
    the dose's start, before its first commanded step can move the rotor, so the first
    edge is sampled and the dose is refused through `REVERSED`. At N = 1 nothing re-clocks
    that sampler afterwards, so `REVERSED` still reads HIGH when the dose is judged.

    WHAT THIS DID NOT CLOSE, AND TASK 9d STEP 8g DOES. A rotor that gets behind the window
    some OTHER way -- a backward settle between doses, or a PURGE's last step finished in
    reverse -- starts the dose behind it with `HOMED` true and needs no backward
    transition during the dose at all. Step 8g's detector, NEAR, arms the samplers while
    the rotor is in the window and until it has moved forward out of it, so that other way
    latches `STALL` too (families b and c, below), and the closure has p >= 0."""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    assert encoder(bench.shaft, idx_start)[2], (
        "the park did not leave the rotor inside the index window, so this is not the "
        "case under test"
    )
    _r, fall, turned = bench.dose(1, rotor=rotor_first_edge_back(t_re), idle_tail=260)
    # Step 9p (BL-45): the backward first edge latches STALL, which now ends the dose there, so
    # the step forward at t_re is never commanded and the rotor stays one count back.
    assert turned == pytest.approx(0.0 if bench.abandoned_at is None else -1.0 / CPR,
                                   abs=1e-9), "the trajectory itself moved the rotor"
    assert fall is None, (
        f"a dose whose first edge went one count backwards, and which then stepped one "
        f"count forward at {t_re} commanded steps, was certified (fall at {fall}) having "
        f"turned {turned:.4f} revolutions -- STALL {bench.sim.net['STALL']}, REVERSED "
        f"{bench.sim.net['REVERSED']}"
    )
    assert bench.sim.net["STALL"] and bench.sim.net["REVERSED"], (
        f"the dose was refused, but not because the first edge was sampled: STALL "
        f"{bench.sim.net['STALL']}, REVERSED {bench.sim.net['REVERSED']}"
    )


@pytest.mark.parametrize("idx_start, rest_offset", FIRST_EDGE_IN_WINDOW)
def test_the_same_backward_count_is_refused_once_the_samplers_are_armed(
        graph, idx_start, rest_offset):
    """THE CONTROL FOR THE CASE ABOVE, and it must hold on BOTH boards: put ONE forward
    count in front of the same excursion, so the backward count is the dose's second and
    third transitions rather than its first, and the samplers see it -- on the board
    before Task 9d Step 8f, which armed them on that first forward transition, and on the
    placed board, which arms them from `DOSE_ACTIVE`. It was committed with the failing
    case in `a30a34e` to show that the samplers see a backward count once armed, so that
    the only thing separating the two cases on the old board was which transition armed
    them. Since Step 8f both cases are refused on the placed board; this one is the half
    that was never in doubt, and it stays to keep that so."""
    def traj(t):
        if t >= 195.5:
            return 0.0
        if t < 1.0:
            return 1.0
        if t < 1.0 + 1.0 / NSUB:
            return 0.0
        return -1.0
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    _r, fall, turned = bench.dose(1, rotor=traj, idle_tail=260)
    assert turned == pytest.approx(0.0, abs=1e-9)
    assert fall is None and bench.sim.net["REVERSED"], (
        f"one forward count followed by the same one-count excursion was "
        f"{'certified' if fall is not None else 'refused without REVERSED'}, so the "
        f"samplers do not see a backward count even once they are armed"
    )


@pytest.mark.parametrize("idx_start, rest_offset", FIRST_EDGE_IN_WINDOW)
def test_negative_control_arming_the_samplers_on_dose_pulse_alone_misses_the_first_edge(
        graph, idx_start, rest_offset):
    """TASK 9d STEP 8f's OWN CONTROL: arm the samplers on the line alone, which is the board
    before Step 8f (`armed_on_the_line_alone`), and the dose whose first edge goes one count
    back is certified again having turned nothing. With the arms connected, the same dose is
    refused through `REVERSED`.
    SINCE TASK 9d STEP 8g THERE ARE TWO ARMS THAT SEE IT, and the control says so rather
    than passing on the wrong one. Every case here starts with the rotor IN the index
    window, and NEAR arms the samplers for as long as it is there -- so taking away Step
    8f's DOSE_ACTIVE arm alone (`without_the_first_edge_arm`) still refuses the dose,
    through NEAR. Only with both removed is it certified, so each is shown to be
    sufficient here and nothing else on the board can be what refuses it. (From a rest
    past the window this trajectory cannot reach the window at all; the twitch price test
    below is where Step 8f's arm is the only one.)"""
    for board, want, label in ((armed_on_the_line_alone(graph), True, "neither arm"),
                               (without_the_first_edge_arm(graph), False,
                                "NEAR alone"),
                               (graph, False, "both arms")):
        bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset)
        _r, fall, turned = bench.dose(1, rotor=rotor_first_edge_back(195.5), idle_tail=260)
        assert not trajectory_ran(bench) or turned == pytest.approx(0.0, abs=1e-9)
        assert (fall is not None) is want, (
            f"with {label} the dose was {'refused' if fall is None else 'certified'}, so "
            f"this control no longer isolates what the arms are for"
        )
        if not want:
            assert bench.sim.net["REVERSED"], (
                f"with {label} the dose was refused, but not by the direction samplers"
            )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_the_price_of_sampling_the_first_edge_is_a_refused_first_transition_twitch(
        graph, idx_start):
    """WHAT TASK 9d STEP 8f COSTS, pinned the way fix round 4's own price is
    (`test_the_price_of_the_direction_samplers_is_one_quadrature_count`): a dose that
    DELIVERED its whole revolution, but whose FIRST quadrature transition was a one-count
    backward twitch, is now REFUSED -- at every rest offset, at both alignments. The board
    before Step 8f certified every one of these, because the first transition was the one
    the samplers never saw, and that is checked here too, so this stays a statement about
    Step 8f's arm rather than about anything else.

    IT IS THE PRICE AND IT IS ACCEPTED, for three reasons. It is the same one-count price
    the samplers already charge on every other transition of a dose; Step 8f removes the
    one exception, it does not add a new kind of refusal. A rotor under power that holds
    sync does not move backwards when it is commanded forwards from rest, so a backward
    first transition means something moved it against the field. And the failure is loud
    and recoverable with one PRIME, where the alternative -- leaving the first transition
    unsampled -- certified a dose that turned nothing.
    The board before Step 8f is `armed_on_the_line_alone` (both of `DA_OR_NEAR`'s inputs
    tied off since Task 9d Step 8g).
    FOUR BOARDS SINCE NB (Step 8g fix review 1, I4, which applies to NB unchanged: no test
    showed Step 8f's arm to be needed once a Step 8g detector was placed). The dose comes
    50 ms after the PRIME (the minimum gap, spec Sec.3.1), and:
      * the placed board refuses at every rest;
      * Step 8f's arm alone (`without_near`) refuses at every rest -- it is what charges
        the price;
      * NEAR alone (`without_the_first_edge_arm`) refuses only at the pinned rests, the ones
        that leave the rotor within NEAR's reach of the window (it has no time term, so the
        50 ms changes nothing for it) -- everywhere else Step 8f's arm is the only arm;
      * neither certifies at every rest."""
    boards = {"placed": graph, "Step 8f's arm only": without_near(graph),
              "NEAR only": without_the_first_edge_arm(graph),
              "neither": armed_on_the_line_alone(graph)}
    refused = {name: [] for name in boards}
    for rest_offset in REST_OFFSETS:
        for name, board in boards.items():
            bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset)
            bench.idle(50)
            _r, fall, turned = bench.dose(1, rotor=rotor_first_edge_twitch(1))
            assert not trajectory_ran(bench) or turned == pytest.approx(1.0, abs=0.001), (
                f"the twitch trajectory itself under-delivered ({turned:.4f} rev)"
            )
            if fall is None:
                refused[name].append(rest_offset)
    near_only = ([0.0, 0.5, 1.0, 1.5] if idx_start == ALIGNED_ON else [0.0, 0.5, 3.0, 3.5])
    want = {"placed": REST_OFFSETS, "Step 8f's arm only": REST_OFFSETS,
            "NEAR only": near_only, "neither": []}
    assert refused == want, (
        f"a full delivery whose first transition was a one-count backward twitch was refused "
        f"at {refused}; the pinned price is {want}"
    )


# ROTORS THAT START THE DOSE BEHIND THE INDEX WINDOW WITH `HOMED` TRUE (Task 9d Step 8g).
# Step 8f closed one route there, the dose's own first edge (family a, above). Two more
# were open on the board Step 8g started from, and were committed FAILING, as 48 strict
# xfails, before any circuit work:
#   family b  the rotor settles back between doses, while the samplers were disarmed, and
#             the dose itself has no backward motion in it at all;
#   family c  a PURGE, whose index park finishes its last step backwards (the translator
#             latches `DIR` at the STEP edge, `Bench._one_step`) and so leaves the rotor
#             1 to 3 counts behind the window, with the park's own crossing honoured.
# In both the dose is then still for ~192 commanded steps and creeps those counts back in
# late, so the re-entry is a fresh forward `Z` edge at v in [192, 223) and is honoured as
# a revolution mark. Closure step (c) took p = 0 from P-POWERED, which gives p <= 0 only.
# STEP 8g's FIX CLOSES BOTH. It was placed as W' (Jake's decision 2026-11-07) and replaced by
# NB on the same parts (ruling R-L43): NEAR arms the samplers from the moment `Z` is HIGH
# until channel B moves forward with `Z` LOW, so the only way from in the window to behind
# it -- across its lower A/B boundary, backwards -- is sampled and latches `STALL`, however
# long the rotor dwells first and wherever `Z`'s edge sits. The markers are off; the board
# without NEAR certifies them again
# (`test_negative_control_without_near_families_b_and_c_are_certified`).
# FAMILY c's PURGE IS A TAP FROM A PRIMED BOX SINCE NB. Until NB it was a PURGE held for a
# revolution from power-on. On NB that PURGE does not park: NEAR seeded set latches `STALL`
# at power-on, and a hold that passes the index loops `STALL` and `PARK`'s both-LOW rows
# until release, so the head stops where the button is let go
# (`test_a_purge_whose_hold_passes_the_index_ends_without_its_park`). Family c needs the
# park to run and finish its last step behind the window, and a 5-step tap after the
# session's PRIME does that, at the same rests and the same counts behind.

def settle_back_between_doses(bench, counts):
    """KEEPS P-POWERED -- it moves backwards, so it cannot lead the commanded phase -- and
    happens between doses: `DOSE_ACTIVE` LOW, no STEP. The rotor gives back `counts`
    quadrature counts, one per sub-tick, then rests for the 50 ms minimum gap (§3.1). On
    the board before Step 8g's fix the samplers were disarmed throughout, because
    `REV_ARM_EN` was OR(`DOSE_PULSE`, `DOSE_ACTIVE`) and both are LOW; on the placed board
    NEAR arms them while the rotor rests in the window, so the first count back out of it
    latches `STALL`."""
    for _ in range(counts):
        bench._sub(False, False, False, bench.commanded - 1.0)
    bench.idle(50)


def rotor_creep_in(counts, t_re):
    """STILL from the dose's start, then `counts` quadrature counts forward, one per
    sub-tick, the last landing at `t_re` commanded steps. It turns counts/800 of a
    revolution and never leads the commanded phase. From `counts` behind the window, that
    last count is a `Z` rising edge at v = t_re."""
    start = t_re - (counts - 1) / NSUB

    def traj(t):
        if t < start - 1e-12:
            return 0.0
        return float(min(counts, int(round((t - start) * NSUB)) + 1))
    return traj


def counts_behind_the_window(bench):
    """How many quadrature counts FORWARD the rotor has to turn to reach the index
    window's first count: 0 if it is in the window. Labelled as `encoder()` labels it."""
    return (bench.idx_start - math.floor(bench.shaft)) % CPR


# Where a PURGE leaves the rotor BEHIND the window (the window's own count is not here):
# at `ALIGNED_ON` every rest offset of one count or more, `4 - floor(offset)` counts
# behind; at `ALIGNED_BEFORE` every offset under three, `3 - floor(offset)` behind.
PURGE_LEAVES_IT_BEHIND = [
    pytest.param(ALIGNED_ON, 1.0, 3, id="on-1.0-3behind"),
    pytest.param(ALIGNED_ON, 2.0, 2, id="on-2.0-2behind"),
    pytest.param(ALIGNED_ON, 3.5, 1, id="on-3.5-1behind"),
    pytest.param(ALIGNED_BEFORE, 0.5, 3, id="before-0.5-3behind"),
    pytest.param(ALIGNED_BEFORE, 2.5, 1, id="before-2.5-1behind"),
]

def family_b(board, idx_start, rest_offset, counts, t_re, rotor_lag=0):
    """FAMILY b on `board`: a PRIME, a `counts`-count settle back between doses, and a dose
    that sits still and creeps the same counts back in at `t_re`. Returns (bench, fall,
    turned), or None if the PRIME did not leave the rotor in the window -- where there is
    no family b to make: from a rest past the window, any route behind it passes through
    it, and a re-entry from above BETWEEN DOSES is an unhonoured `Z` edge that clears
    `IDX_TICK`. (A sub-count re-entry from above DURING the dose is the residual's approach
    from above, ruling R-L47: `test_the_approach_from_above_is_refused_by_gl_and_certified_without_it`.)
    With `rotor_lag` the rotor gets the 50 ms minimum gap to finish its last park step."""
    bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                  rotor_lag=rotor_lag)
    if rotor_lag:
        bench.idle(50)
    if not encoder(bench.shaft, idx_start)[2]:
        return None
    settle_back_between_doses(bench, counts)
    assert counts_behind_the_window(bench) == counts, (
        f"the settle left the rotor {counts_behind_the_window(bench)} counts behind the "
        f"window; the case needs it {counts} behind"
    )
    bench.stall_before_the_dose = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_in(counts, t_re), idle_tail=260)
    assert not trajectory_ran(bench) or turned == pytest.approx(counts / CPR, abs=1e-9), (
        f"the trajectory turned {turned:.6f} rev, not {counts}/800"
    )
    return bench, fall, turned


def purge_tap(bench, rotor_lag=0):
    """The PURGE family c is made from since NB: the session's PRIME has run (the Bench's
    own park), then PURGE is tapped for 5 commanded steps and released, and the board's
    reverse park runs back to the index. With `rotor_lag` the rotor gets the 50 ms gap to
    finish its last PRIME park step before the tap, and after the PURGE's."""
    if rotor_lag:
        bench.idle(50)
    bench.prime(purge=True, hold_steps=5)
    if rotor_lag:
        bench.idle(50)


def family_c(board, idx_start, rest_offset, t_re, rotor_lag=0):
    """FAMILY c on `board`: the session's PRIME, a PURGE tapped (`purge_tap`), then a dose
    that sits still and creeps in late at `t_re` from wherever the PURGE's park left the
    rotor. Returns (bench, fall, turned, behind), or None if the PURGE left the rotor in the
    window or did not park (on NB a tap from a rest in the window, or on a lagging rotor,
    can end without its park). With `rotor_lag` the rotor gets the 50 ms minimum gap to
    finish its last step."""
    bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                  rotor_lag=rotor_lag)
    purge_tap(bench, rotor_lag)
    behind = counts_behind_the_window(bench)
    if not 1 <= behind <= 15:
        return None
    bench.stall_before_the_dose = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_in(behind, t_re), idle_tail=260)
    assert not trajectory_ran(bench) or turned == pytest.approx(behind / CPR, abs=1e-9), (
        f"the trajectory turned {turned:.6f} rev, not {behind}/800"
    )
    return bench, fall, turned, behind


@pytest.mark.parametrize("counts", [1, 4])
@pytest.mark.parametrize("t_re", [195.5, 215.5])
@pytest.mark.parametrize("idx_start, rest_offset", FIRST_EDGE_IN_WINDOW)
def test_a_rotor_that_settles_back_between_doses_and_creeps_in_late_is_refused(
        graph, idx_start, rest_offset, t_re, counts):
    """FAMILY b (Task 9d Step 8g). Committed FAILING, as a strict xfail, on the board Step
    8g started from, and refused since its fix.

    A PRIME parks the rotor in the window. Between doses -- nothing commanded -- it settles
    back `counts` counts, out across the window's lower edge. That is lagging, not leading,
    so it is inside every premise the closure lists. The next dose starts with `HOMED` true
    (the park's crossing set `IDX_TICK`, and the settle produced no `Z` rising edge to clear
    it), the rotor sits still, and then creeps the same `counts` back in at `t_re`: a
    forward `Z` edge at v >= 192, honoured. The board before the fix certified it having
    turned `counts`/800 of a revolution: the samplers were disarmed between doses, and
    Step 8f's arm watches only from `DOSE_ACTIVE`'s rise. The controller reproduced it
    independently at `ALIGNED_ON` 0.0 and 0.5, one count, t_re 195.5 and 215.5, under the
    zero-delay model, typ and max+tw.

    SINCE THE FIX NEAR arms the samplers while the rotor rests in the window, so the
    settle's first backward count out of it latches `STALL` before the dose begins, and
    the dose is refused. Asserted here as well as the refusal, so that this case stays a
    statement about NEAR."""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    assert encoder(bench.shaft, idx_start)[2], (
        "the PRIME did not leave the rotor in the index window, so this is not family b"
    )
    settle_back_between_doses(bench, counts)
    assert counts_behind_the_window(bench) == counts, (
        f"the settle left the rotor {counts_behind_the_window(bench)} counts behind the "
        f"window; the case needs it {counts} behind"
    )
    stall_before_the_dose = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_in(counts, t_re), idle_tail=260)
    assert not trajectory_ran(bench) or turned == pytest.approx(counts / CPR, abs=1e-9), (
        f"the trajectory turned {turned:.6f} rev, not {counts}/800"
    )
    assert fall is None, (
        f"a rotor that settled {counts} count(s) back between doses and crept back in at "
        f"{t_re} commanded steps was CERTIFIED (fall at {fall}) having turned "
        f"{turned:.4f} revolutions -- STALL {bench.sim.net['STALL']}, REVERSED "
        f"{bench.sim.net['REVERSED']}"
    )
    assert stall_before_the_dose, (
        "the dose was refused, but the settle out of the window did not latch STALL, so "
        "NEAR is not what refused it"
    )
    # Step 9p review 1, M-8: on the placed board that stall HOLDS the dose -- it never starts, so
    # the creep never runs. The same case on the old gate runs the creep, and NEAR's refusal of
    # the motion itself is still what this test checks.
    assert bench.abandoned_at == 0 and bench.abandoned_by == "stall"
    old = Bench(old_gate_board(graph), idx_start, release_phase=0.37, rest_offset=rest_offset)
    settle_back_between_doses(old, counts)
    _r, fall, turned = old.dose(1, rotor=rotor_creep_in(counts, t_re), idle_tail=260)
    assert trajectory_ran(old) and turned == pytest.approx(counts / CPR, abs=1e-9)
    assert fall is None and old.sim.net["STALL"], (
        f"on the old gate the creep ran and was CERTIFIED (fall at {fall})")


@pytest.mark.parametrize("counts", [1, 4])
@pytest.mark.parametrize("t_re", [195.5, 215.5])
@pytest.mark.parametrize("idx_start, rest_offset", FIRST_EDGE_IN_WINDOW)
def test_the_same_creep_without_the_settle_is_refused(graph, idx_start, rest_offset,
                                                      t_re, counts):
    """FAMILY b's CONTROL, which must pass on the placed board and on any fix: the same
    dose with no settle before it. The rotor starts IN the window, so creeping forward
    carries it OUT across the upper edge -- a `Z` FALLING edge -- and there is no honoured
    crossing in the dose at all. Refused. So the only thing that separates this from the
    case above is the `counts` the rotor gave back before the dose started."""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    if not encoder(bench.shaft, idx_start)[2]:
        pytest.fail("the PRIME did not leave the rotor in the index window")
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_in(counts, t_re), idle_tail=260)
    assert turned == pytest.approx(counts / CPR, abs=1e-9)
    assert fall is None, (
        f"the same {counts}-count creep with no settle before it was certified (fall at "
        f"{fall}), so the failing case above is not isolating the settle"
    )


@pytest.mark.parametrize("t_re", [195.5, 215.5])
@pytest.mark.parametrize("idx_start, rest_offset, behind_want", PURGE_LEAVES_IT_BEHIND)
def test_a_dose_after_a_purge_that_creeps_into_the_window_late_is_refused(
        graph, idx_start, rest_offset, behind_want, t_re):
    """FAMILY c (Task 9d Step 8g). Committed FAILING, as a strict xfail, on the board Step
    8g started from, and refused since its fix.

    A PURGE's park runs the head backwards to the index and clears `PARK` on the crossing,
    which is honoured (`IDX_HONOUR` is HIGH while `PARK_N` is LOW), so `IDX_TICK` is set
    and the next dose reads `HOMED` true. But the translator latched `DIR` at the STEP
    edge of the step that reached the window, so the rotor finishes that step BACKWARDS
    and rests 1 to 3 counts behind the window. The harness hid this until Step 8g by
    turning the rotor round mid-step. The next dose is still, then creeps those counts in
    at `t_re`: honoured, and on the board before the fix certified, having turned under
    0.005 revolution. P-PRIME-AFTER-PURGE says a PRIME always follows a PURGE, which makes
    this rare. It does not make it harmless, so it must be refused.

    SINCE THE FIX it is refused at the PURGE's own last step: the crossing that clears
    `PARK` also sets NEAR (`Z` is HIGH), so `REV_ARM` rises with `PARK_N`, and the rest of
    that reverse step carries the rotor out of the window's lower edge, backwards, in front
    of armed samplers. `STALL` latches there, before any dose. Asserted as well.
    THE PURGE IS A 5-STEP TAP AFTER THE SESSION's PRIME SINCE NB (`purge_tap`; the block
    comment above the families says why): it leaves the rotor at the same rests and the
    same counts behind as the held PURGE from power-on did."""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    purge_tap(bench)
    behind = counts_behind_the_window(bench)
    # The count is pinned exactly, as the case's id states it (Step 8g review 1, M6).
    assert behind == behind_want, (
        f"the PURGE left the rotor {behind} counts behind the window, not the "
        f"{behind_want} this case is for"
    )
    stall_at_the_purge = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_in(behind, t_re), idle_tail=260)
    assert not trajectory_ran(bench) or turned == pytest.approx(behind / CPR, abs=1e-9), (
        f"the trajectory turned {turned:.6f} rev, not {behind}/800"
    )
    assert fall is None, (
        f"after a PURGE that left the rotor {behind} count(s) behind the window, a dose "
        f"that crept in at {t_re} commanded steps was CERTIFIED (fall at {fall}) having "
        f"turned {turned:.4f} revolutions -- STALL {bench.sim.net['STALL']}"
    )
    assert stall_at_the_purge, (
        "the dose was refused, but the PURGE's last step out of the window did not latch "
        "STALL, so NEAR is not what refused it"
    )
    # Step 9p review 1, M-8: the placed board holds this dose at its start; the old gate runs
    # the creep, and the witness refuses the motion itself.
    assert bench.abandoned_at == 0 and bench.abandoned_by == "stall"
    old = Bench(old_gate_board(graph), idx_start, release_phase=0.37, rest_offset=rest_offset)
    purge_tap(old)
    assert counts_behind_the_window(old) == behind
    _r, fall, turned = old.dose(1, rotor=rotor_creep_in(behind, t_re), idle_tail=260)
    assert trajectory_ran(old) and turned == pytest.approx(behind / CPR, abs=1e-9)
    assert fall is None and old.sim.net["STALL"], (
        f"on the old gate the creep ran and was CERTIFIED (fall at {fall})")


@pytest.mark.parametrize("t_re", [195.5, 215.5])
@pytest.mark.parametrize("idx_start, rest_offset, behind_want", PURGE_LEAVES_IT_BEHIND)
def test_the_same_creep_after_the_purge_and_a_prime_is_refused(graph, idx_start,
                                                               rest_offset, behind_want,
                                                               t_re):
    """FAMILY c's CONTROL, which must pass on the placed board and on any fix: the same
    PURGE, then the PRIME that P-PRIME-AFTER-PURGE requires, then the same creep. The
    PRIME's forward park ends on or past the window, so the creep carries the rotor
    forward and away from it and nothing is honoured. Refused. (The PURGE is family c's
    tap since NB.)"""
    bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
    purge_tap(bench)
    behind = counts_behind_the_window(bench)
    if behind != behind_want:
        pytest.fail(f"the PURGE left the rotor {behind} counts behind, not {behind_want}")
    bench.prime(release_phase=0.37)
    if 1 <= counts_behind_the_window(bench) <= 3:
        pytest.fail("the PRIME left the rotor behind the window")
    _r, fall, _turned = bench.dose(1, rotor=rotor_creep_in(behind, t_re), idle_tail=260)
    assert fall is None, (
        f"after a PURGE and a PRIME, the same {behind}-count creep was certified (fall at "
        f"{fall})"
    )


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
def test_p_prime_after_purge_a_healthy_dose_straight_after_a_purge_is_refused(graph,
                                                                             idx_start):
    """WHAT PREMISE P-PRIME-AFTER-PURGE ACCEPTS, PINNED (Task 9d Step 8g). If a PRIME does
    NOT follow a PURGE, the next HEALTHY dose -- a full revolution, on time -- is refused
    wherever the PURGE left the rotor behind the window, and certified only where it left
    it in the window. After the PRIME the premise requires, the same dose is certified at
    every rest offset.

    WHY IT IS REFUSED, SINCE TASK 9d STEP 8g's FIX: `STALL` LATCHES AT THE PURGE'S OWN LAST
    STEP, before any dose. The crossing that clears `PARK` sets NEAR as well (`Z` is HIGH),
    so the samplers are armed the moment `PARK_N` rises, and the rest of that
    reverse step carries the rotor out of the window's lower edge backwards -- exactly where
    the PURGE leaves it behind the window, and nowhere else. The latched stall then refuses
    the dose. (On the board before the fix the reason was the trip: the rotor starts k
    counts behind the window, its window entry comes in the dose's first commanded step,
    where `IDX_ACK_N` holds `IDX_TICK` clear, so it is not honoured, and a revolution later
    the rotor stops k counts SHORT of the window and the 223 trip latches. The same rest
    offsets either way.) The board fails SAFE here -- a delivered dose refused, loudly,
    recoverable with the PRIME -- and Jake's decision (2026-11-06) is that it costs nothing
    in use, because a PRIME always follows a PURGE by procedure.

    SINCE NB THE PURGE HERE IS family c's TAP AFTER THE SESSION's PRIME (`purge_tap`), and
    the pinned rests moved, for a board reason. UNDER THIS ZERO-DELAY MODEL, a tap from a
    rest IN the window (on 0.0, before 3.0) carries the rotor backwards out of it with NEAR
    set, so `STALL` latches during the tap and the park is aborted 40 counts behind (five
    steps); the tap from on 0.5 and before 3.5 happens to park and end in the window. So
    the healthy dose straight after is refused at every rest but those two, and `STALL` is
    latched exactly where it is refused. THAT IS THE ZERO-DELAY MODEL's ANSWER, NOT THE
    BOARD's (NB placement review 1, M6): at on 0.0 and before 3.0 a zero-delay settle
    decides the race between the tap's first reverse step and PARK's set. Under typ,
    max+tw and uniform12+tw the tap's park runs (195 steps) and ends in the window, and the
    dose straight after is CERTIFIED there too -- refused at every rest but two per
    alignment, on 0.0 and 0.5, before 3.0 and 3.5
    (`test_p_prime_after_purge_under_the_timed_models`, tests/test_timed_model.py). Cost
    direction only either way. (A PURGE HELD past the index usually ends without its park
    and with `STALL` -- 66 / 69 / 75 % of holds at rotor lags 0 / 8 / 16, typ, not every
    one: `test_a_purge_whose_hold_passes_the_index_ends_without_its_park`.)

    The harness could not show this until Step 8g: it read `DIR` on every sub-tick, so the
    park's last step turned round and left the rotor ON the window. IF A LATER CHANGE MOVES
    ANY POINT HERE, this test fails and says which: update P-PRIME-AFTER-PURGE's RESULT in
    `_place_witness()` and spec §6.1 with it."""
    refused_where = []
    for rest_offset in REST_OFFSETS:
        bench = Bench(graph, idx_start, release_phase=0.37, rest_offset=rest_offset)
        purge_tap(bench)
        behind = counts_behind_the_window(bench)
        assert bench.sim.net["STALL"] == (behind > 0), (
            f"rest offset {rest_offset}: a PURGE that left the rotor {behind} counts behind "
            f"the window {'latched' if bench.sim.net['STALL'] else 'did not latch'} STALL at "
            f"its own last step; the pinned behaviour is that it latches exactly where the "
            f"rotor ends up behind"
        )
        _r, fall, turned = bench.dose(1)
        assert not trajectory_ran(bench) or turned == pytest.approx(1.0, abs=0.001), "the healthy dose under-delivered"
        assert (fall is None) == (behind > 0), (
            f"rest offset {rest_offset}: straight after a PURGE that left the rotor "
            f"{behind} counts behind the window, a healthy dose was "
            f"{'refused' if fall is None else 'certified'}; the pinned behaviour is "
            f"refused exactly where the rotor is behind"
        )
        if fall is None:
            refused_where.append(rest_offset)
            assert bench.sim.net["STALL"], (
                f"rest offset {rest_offset}: refused, but not by the trip"
            )
        bench.prime(release_phase=0.37)
        _r, fall, turned = bench.dose(1)
        assert fall is not None and turned == pytest.approx(1.0, abs=0.001), (
            f"rest offset {rest_offset}: after the PURGE and then a PRIME, a healthy dose "
            f"was refused -- the PRIME P-PRIME-AFTER-PURGE requires does not recover it"
        )
    want = [o for o in REST_OFFSETS if o != (0.5 if idx_start == ALIGNED_ON else 3.5)]
    assert refused_where == want, (
        f"a healthy dose straight after a PURGE is refused at rest offsets "
        f"{refused_where}, not the pinned {want}"
    )


FAMILY_B_CASES = [(ALIGNED_ON, 0.0), (ALIGNED_ON, 0.5), (ALIGNED_BEFORE, 3.0),
                  (ALIGNED_BEFORE, 3.5)]          # FIRST_EDGE_IN_WINDOW's four rests
FAMILY_C_CASES = [(ALIGNED_ON, 1.0, 3), (ALIGNED_ON, 2.0, 2), (ALIGNED_ON, 3.5, 1),
                  (ALIGNED_BEFORE, 0.5, 3), (ALIGNED_BEFORE, 2.5, 1)]  # PURGE_LEAVES_IT_BEHIND


@pytest.mark.parametrize("family", ["b", "c"])
def test_negative_control_without_near_families_b_and_c_are_certified(graph, family):
    """TASK 9d STEP 8g's OWN CONTROL: tie `DA_OR_NEAR`'s `NEAR_N` input HIGH, so NEAR can
    never arm the samplers (`without_near` -- logically the board Step 8g started from), and
    every family b and family c case above is CERTIFIED again, having turned a few counts.
    The placed board refuses each of them (the two tests above), and nothing else differs
    between the two boards, so nothing else can be what refuses them. If this stops
    certifying, the refusals above have become some other mechanism's and NEAR is no longer
    shown to be what closes the hole. (Until NB this tied W''s `ZHOLD_N` at the same pin.)"""
    board = without_near(graph)
    certified = []
    if family == "b":
        cases = [(i, o, c, t) for i, o in FAMILY_B_CASES for c in (1, 4)
                 for t in (195.5, 215.5)]
        for idx_start, rest_offset, counts, t_re in cases:
            got = family_b(board, idx_start, rest_offset, counts, t_re)
            assert got is not None, f"{idx_start}, {rest_offset}: family b did not form"
            certified.append(got[1] is not None)
    else:
        cases = [(i, o, t) for i, o, _b in FAMILY_C_CASES for t in (195.5, 215.5)]
        for idx_start, rest_offset, t_re in cases:
            got = family_c(board, idx_start, rest_offset, t_re)
            assert got is not None, f"{idx_start}, {rest_offset}: family c did not form"
            certified.append(got[1] is not None)
    assert all(certified), (
        f"without NEAR, family {family} was certified in {sum(certified)} of "
        f"{len(cases)} cases, not all: {[c for c, ok in zip(cases, certified) if not ok]}"
    )


# The lag axis plus the two small lags at which family b still forms on a lagging rotor
# (Step 8g fix review 1, M3): on ROTOR_LAGS' own 8-24 it forms nowhere.
FAMILY_LAGS = [0, 1, 2, 8, 16, 24]
# Family c's tap (`purge_tap`) on NB, per lag: (rests where it forms and is refused, rests
# where it forms only on the board without NEAR because NB's PURGE ended without its park).
FAMILY_C_FORMS = {0: (12, 0), 1: (12, 0), 2: (12, 0), 8: (14, 2), 16: (10, 6), 24: (8, 8)}


@pytest.mark.parametrize("lag", FAMILY_LAGS)
def test_families_b_and_c_are_refused_on_a_lagging_rotor(graph, lag):
    """FAMILIES b AND c WITH THE ROTOR ANSWERING `lag` SUB-TICKS LATE (the axis Step 8g's fix
    adds), at both alignments and every `REST_OFFSETS` value, creeping in at t_re 215.5 --
    in the tail, where no delay model's `EARLY_N` could refuse it for another reason.
    Wherever a family forms, the placed board refuses it, with `STALL` latched before the
    dose by NEAR, and the board without NEAR certifies it.

    WHERE EACH FAMILY FORMS DEPENDS ON THE LAG, and that is pinned, because it is a finding
    about the board rather than about the harness. Family b needs the PRIME to leave the
    rotor resting IN the window, and at lag 0 it does at four of these rests. At lags of 1
    and 2 sub-ticks it still does at two (on 0.5, before 3.5: the rests whose window count
    the park's last step enters earliest), and at 8, 16 and 24 at none: the park's crossing
    lands after the NEXT STEP edge, so the park issues one more step and the rotor rests a
    step past the window (Step 8g review 1, I1's trace). From there every route behind the
    window passes through it, and a re-entry from above between doses is an unhonoured `Z`
    edge that clears `IDX_TICK`, so there is no family b to make. (A sub-count re-entry from
    above during the dose is the residual's approach from above, ruling R-L47, which forms at
    every lag and is pinned as a known residual.) Lags 1 and 2 are here so that the
    family-b mechanism is exercised on a lagging rotor at all (Step 8g fix review 1, M3).
    Family c forms at every rest a PURGE leaves the rotor behind: 12 of 16 at lags 0, 1 and
    2, and all 16 at 8, 16 and 24, where the extra step leaves it further behind. Step 8g's fix closes both at every lag: its argument has no lag in it.
    SINCE NB, FAMILY c's PURGE IS A TAP AFTER THE SESSION's PRIME (`purge_tap`), and on a
    lagging rotor NB's tap often ends WITHOUT ITS PARK (STALL latched, the head where the
    tap left it: the PURGE change, pinned across lag in tests/test_timed_model.py). There
    family c does not form on NB at all while it does on the board without NEAR; both
    counts are pinned (`FAMILY_C_FORMS`), and together they are the rests the board without
    NEAR forms it at."""
    no_hold = without_near(graph)
    formed = {"b": [], "c": []}
    aborted_c = []
    for idx_name, idx_start in (("on", ALIGNED_ON), ("before", ALIGNED_BEFORE)):
        for rest_offset in REST_OFFSETS:
            cell = (idx_name, rest_offset)
            for family in ("b", "c"):
                runs = {}
                for name, board in (("placed", graph), ("without NEAR", no_hold)):
                    if family == "b":
                        runs[name] = family_b(board, idx_start, rest_offset, 1, 215.5,
                                              rotor_lag=lag)
                    else:
                        runs[name] = family_c(board, idx_start, rest_offset, 215.5,
                                              rotor_lag=lag)
                if family == "b" or runs["without NEAR"] is None:
                    assert (runs["placed"] is None) == (runs["without NEAR"] is None), (
                        f"lag {lag}, {cell}: family {family} formed on one board and not the "
                        f"other, so the two runs are not the same case"
                    )
                if runs["placed"] is None:
                    if runs["without NEAR"] is not None:
                        aborted_c.append(cell)
                    continue
                formed[family].append(cell)
                bench, fall = runs["placed"][0], runs["placed"][1]
                assert fall is None and bench.stall_before_the_dose, (
                    f"lag {lag}, {cell}: family {family} was "
                    f"{'CERTIFIED' if fall is not None else 'refused, but STALL had not latched before the dose'} "
                    f"on the placed board"
                )
                assert runs["without NEAR"][1] is not None, (
                    f"lag {lag}, {cell}: without NEAR family {family} was refused, "
                    f"so the placed board's refusal is not shown to be NEAR's"
                )
    want_b = {0: [("on", 0.0), ("on", 0.5), ("before", 3.0), ("before", 3.5)],
              1: [("on", 0.5), ("before", 3.5)],
              2: [("on", 0.5), ("before", 3.5)]}.get(lag, [])
    assert sorted(formed["b"]) == sorted(want_b), (
        f"at lag {lag} family b formed at {formed['b']}, not the pinned {want_b}"
    )
    want_c = {0: 12, 1: 12, 2: 12}.get(lag, 16)
    assert (len(formed["c"]), len(aborted_c)) == FAMILY_C_FORMS[lag], (
        f"at lag {lag} family c formed on NB at {len(formed['c'])} of 16 rests and on the "
        f"board without NEAR only at {len(aborted_c)} ({aborted_c}), not the pinned "
        f"{FAMILY_C_FORMS[lag]}; on the board without NEAR it forms at {want_c}"
    )
    assert len(formed["c"]) + len(aborted_c) == want_c

# ---------------------------------------------------------------------------
# THE INDEX-EDGE OFFSET AXIS (Task 9d Step 8g, NB). `Bench(index_edges=(lo, hi))` moves `Z`'s
# lower and upper edges off the A/B count boundaries by a fraction of a count (`encoder()`).
# Committed before NB's circuit, as the rotor-lag axis was committed before W''s price pin,
# because the case that sank W' (Step 8g fix review 1, I2) lives on it and nowhere else.
# ---------------------------------------------------------------------------

# Full speed: one commanded step is COUNTS_PER_STEP counts in NSUB sub-ticks, 0.125 count per
# sub-tick. A move between doses must not be faster. The NB review's random hunt moved the
# rotor up to a whole count per sub-tick; in its two hits on NB (seeds 5263 and 5801, and in
# one of W''s, 1459) the rotor jumped clean over a narrowed `Z` without ever presenting an
# edge, and "certified" on every board: a harness artefact, not a rotor. `move_between_doses` refuses to do that.
FULL_SPEED = COUNTS_PER_STEP / NSUB
INDEX_EDGE_OFFSETS = [0.02, 0.125, 0.25]


def window_start(bench):
    """Absolute position of the lower A/B boundary of the index window's count nearest to
    where the rotor is commanded: the point the offsets are measured from."""
    rel = (bench.commanded - bench.idx_start) % CPR
    if rel > CPR / 2:
        rel -= CPR
    return bench.commanded - rel


def in_index(bench):
    """`Z` as the encoder presents it at the rotor's present position, offsets included."""
    return encoder(bench.shaft, bench.idx_start, bench.present, bench.idx_width,
                   bench.index_edges)[2]


def move_between_doses(bench, target, step=0.05):
    """Between doses -- no STEP, `DOSE_ACTIVE` LOW, STEP_CLK running -- move the commanded
    position to `target` in increments of at most `step` counts per sub-tick, which must
    not exceed full speed (`FULL_SPEED`)."""
    assert 0.0 < step <= FULL_SPEED, (
        f"a {step}-count-per-sub-tick move is faster than the motor's full speed "
        f"({FULL_SPEED}); it can skip a narrowed index window without presenting an edge"
    )
    j = 0
    while abs(target - bench.commanded) > 1e-12:
        d = max(-step, min(step, target - bench.commanded))
        bench._sub(j % NSUB < NSUB // 2, False, False, bench.commanded + d)
        j += 1


def rotor_creep_fraction(counts, t_re):
    """Still from the dose's start, then `counts` (any fraction) forward in steps of at most
    one count per sub-tick, the last landing at `t_re` commanded steps."""
    nsteps = max(1, math.ceil(counts - 1e-9))
    start = t_re - (nsteps - 1) / NSUB

    def traj(t):
        if t < start - 1e-12:
            return 0.0
        j = int(round((t - start) * NSUB)) + 1
        if j >= nsteps:
            return counts
        return counts - (nsteps - j)
    return traj


def test_the_index_edge_offset_axis_is_real(graph):
    """THE AXIS NB's PLACEMENT ADDS, guarded as the others are. At (0, 0) `Z` is exactly the
    floored-count window every test before it used. Each offset opens the band it is named
    for, with A and B untouched: a lower GAP (lo > 0: `Z` LOW while A/B already read the
    window's count), a lower OVERLAP (lo < 0: `Z` HIGH while A/B still read the count
    below), and the same two at the upper edge. And the move helper refuses a move faster
    than full speed, the harness artefact the NB review's hunt found."""
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE, 5):
        for i in range(-40, 40):
            pos = idx_start + i / 8.0
            want = ((math.floor(pos) - idx_start) % CPR) < IDX_WIDTH
            assert encoder(pos, idx_start, index_edges=(0.0, 0.0))[2] == want
            assert encoder(pos, idx_start)[:2] == encoder(pos, idx_start,
                                                          index_edges=(0.25, -0.25))[:2]
        for off in INDEX_EDGE_OFFSETS:
            at = lambda rel, lo=0.0, hi=0.0: encoder(idx_start + rel, idx_start,
                                                     index_edges=(lo, hi))
            ref = lambda rel: encoder(idx_start + rel, idx_start)
            assert at(off / 2, lo=off)[2] is False and ref(off / 2)[2] is True, "lower gap"
            assert at((1 + off) / 2, lo=off)[2] is True
            assert at(-off / 2, lo=-off)[2] is True and ref(-off / 2)[2] is False, (
                "lower overlap")
            assert at(1 - off / 2, hi=-off)[2] is False and ref(1 - off / 2)[2] is True, (
                "upper gap")
            assert at(1 + off / 2, hi=off)[2] is True and ref(1 + off / 2)[2] is False, (
                "upper overlap")
    bench = Bench(graph, ALIGNED_ON, park=False)
    with pytest.raises(AssertionError, match="faster than the motor's full speed"):
        move_between_doses(bench, 4.0, step=1.0)


def two_stage_dwell(board, idx_start, rest_offset, lo, wait):
    """Step 8g fix review 1's I2, with `Z`'s lower edge `lo` counts INSIDE the window's A/B
    count. A PRIME parks the rotor in `Z`. Between doses it settles back into the lower gap
    (to lo/2: `Z` falls, A and B do not move, no A/B transition at all), rests there `wait`
    ms, then settles on back across the window's lower A/B boundary, half a count, and rests
    50 ms. The dose sits still and creeps one count back in at t_re 215.5, a forward `Z` edge
    at v >= 192. The rotor started the dose behind the window having turned 1/800 rev.
    Returns (bench, fall, turned), with `bench.stall_before_the_dose`."""
    bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                  index_edges=(lo, 0.0))
    assert in_index(bench), "the PRIME did not leave the rotor in Z, so this is not the case"
    ws = window_start(bench)
    move_between_doses(bench, ws + lo / 2.0)
    assert not in_index(bench) and math.floor(bench.shaft) == math.floor(ws), (
        "the first settle did not leave the rotor in the lower gap")
    bench.idle(wait)
    move_between_doses(bench, ws - 0.5)
    bench.idle(50)
    bench.stall_before_the_dose = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=rotor_creep_fraction(1.0, 215.5), idle_tail=260)
    # Step 9p (BL-45): a STALL latched before the dose closes the ARM gate, so the dose is held
    # and never starts; otherwise it starts and the rotor creeps its one count.
    assert turned == pytest.approx(0.0 if bench.stall_before_the_dose else 1.0 / CPR, abs=1e-9)
    return bench, fall, turned


# W' certifies these (the hold has expired during the dwell, and the crossing out of the
# window is an A/B edge with `Z` already LOW); a dwell of 0-1 ms is still inside the hold.
INDEX_EDGE_DWELL_CASES = [
    pytest.param(idx, off, lo, wait, id=f"{name}-{off}-lo{lo}-{wait}ms")
    for name, idx, off in (("on", ALIGNED_ON, 0.5), ("before", ALIGNED_BEFORE, 3.5))
    for lo in INDEX_EDGE_OFFSETS for wait in (3, 50)]


@pytest.mark.parametrize("idx_start, rest_offset, lo, wait", INDEX_EDGE_DWELL_CASES)
def test_a_rotor_that_dwells_in_the_lower_gap_then_leaves_backwards_is_refused(
        graph, idx_start, rest_offset, lo, wait):
    """FAMILY b WITH `Z`'s LOWER EDGE INSIDE THE WINDOW's A/B COUNT (Step 8g fix review 1, I2;
    the design pass's family i2). Committed FAILING on W', which certifies every case here
    having turned 1/800 rev: W' arms for one to two STEP_CLK periods after `Z` falls, so a
    rotor that rests in the gap between `Z`'s edge and the A/B boundary for longer than that
    crosses the boundary unarmed. W' needed `Z`'s lower edge to coincide with the A/B
    boundary in POSITION, which P-INDEX did not state and this harness could not violate.
    NB REFUSES EVERY CASE, by position rather than time: NEAR, set while `Z` was HIGH, is
    cleared only by a forward B edge with `Z` LOW, and nothing in the dwell moves the rotor
    forward, so the backward exit across the A/B boundary is sampled however long the rotor
    waited first. Asserted: `STALL` latched by that exit, before the dose. The board without
    NEAR and W' rebuilt from the same parts certify every case
    (`test_negative_control_w_prime_and_a_near_that_never_clears_fail_the_new_cases`,
    tests/test_timed_model.py)."""
    bench, fall, turned = two_stage_dwell(graph, idx_start, rest_offset, lo, wait)
    assert fall is None, (
        f"Z's lower edge {lo} count inside the window's A/B count: a rotor that dwelt {wait} "
        f"ms in the gap and then left backwards was CERTIFIED (fall at {fall}) having turned "
        f"{turned:.6f} rev"
    )
    assert bench.stall_before_the_dose, "refused, but the backward exit did not latch STALL"


def sub_count_settle(board, idx_start, rest_offset, edge, offset, t_re):
    """THE SUB-COUNT RESIDUAL (P-INDEX), on `board`, with one of `Z`'s edges `offset` counts
    off its A/B boundary:
      "lower"   Z's lower edge at lo = offset (> 0: a lower GAP inside the window's count;
                < 0: a lower OVERLAP in the count below). From a PRIME rest in Z (lo > 0) or
                in the overlap (lo < 0), settle back to 0.05 below Z's lower edge, 50 ms,
                then a stalled dose that creeps 0.10 count FORWARD at `t_re`.
      "upper"   Z's upper edge at 1 + hi, hi = offset < 0 (an upper GAP). From a PRIME rest
                in Z, settle forward to 0.05 past Z's upper edge, 50 ms, then a stalled dose
                that creeps 0.10 count BACKWARD into Z at `t_re`. With hi = offset > 0 (the
                UPPER OVERLAP, ruling R-L47) the same settle ends in the count ABOVE the
                window: it crosses the window's upper A/B boundary forwards while Z is still
                HIGH (so NEAR stays set), and `crossed` is True; a creep that then stays
                inside that count is the residual
                (`test_the_upper_overlap_settle_is_refused_by_gl_and_certified_without_it`).
    Returns None where the PRIME does not leave the rotor where the case starts; otherwise
    (bench, fall, turned, crossed), `crossed` meaning the settle crossed an A/B boundary."""
    edges = (offset, 0.0) if edge == "lower" else (0.0, offset)
    bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                  index_edges=edges)
    ws = window_start(bench)
    rel = bench.commanded - ws
    if edge == "lower" and offset < 0:
        if not offset <= rel < 0:
            return None
    elif not in_index(bench):
        return None
    if edge == "lower":
        target, creep = ws + offset - 0.05, 0.10
    else:
        target, creep = ws + 1 + offset + 0.05, -0.10
    move_between_doses(bench, target)
    crossed = math.floor(bench.shaft) != math.floor(ws + rel)
    bench.idle(50)
    bench.stall_before_the_dose = bench.sim.net["STALL"]
    _r, fall, turned = bench.dose(1, rotor=lambda t: 0.0 if t < t_re else creep,
                                  idle_tail=260)
    assert abs(turned) < 1.0 / CPR
    return bench, fall, turned, crossed


# MEASURED (zero-delay; the NB review's `residual.py` measured the same cells under typ):
# (edge, offset) -> (runs that form, of 11 rests x 2 alignments x 2 t_re; and whether the
# settle crosses an A/B boundary). Where it does not cross one, the case is the residual: every
# board before Step 9n Part 1b CERTIFIED it, and GL refuses it. Where it does (offsets of 0.02,
# under the settle's 0.05), NB refused it already.
RESIDUAL_CELLS = {("lower", 0.02): (10, True), ("lower", 0.125): (10, False),
                  ("lower", 0.25): (10, False), ("lower", -0.02): (0, None),
                  ("lower", -0.125): (2, False), ("lower", -0.25): (2, False),
                  ("upper", -0.02): (14, True), ("upper", -0.125): (10, False),
                  ("upper", -0.25): (10, False)}
RESIDUAL_RESTS = [0.0, 0.25, 0.5, 0.9, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 3.9]


@pytest.mark.parametrize("edge, offset", sorted(RESIDUAL_CELLS))
def test_the_sub_count_residual_is_refused_by_gl_and_certified_without_it(
        graph, pre_8g, edge, offset):
    """THE SUB-COUNT RESIDUAL BY ITS SETTLE ROUTE, CLOSED BY GL (Step 9n Part 1b; the owner's
    ruling of 2026-12-13). If one of `Z`'s edges sits a fraction of a count off its A/B
    boundary, a rotor resting in `Z` can settle across that `Z` edge without crossing any A/B
    boundary, and a stalled dose that creeps the fraction back into `Z` -- FORWARD at the lower
    edge (gap or overlap), BACKWARD at the upper edge -- raises `Z` at v >= 192. No sampler can
    see it, because no count boundary was crossed. Until GL that crossing was honoured and the
    dose CERTIFIED having turned under one count, on NB and on the boards before it.
    GL refuses it: the settle left Z with no forward B edge of each polarity after it, so L is
    still set when Z rises again and the v >= 192 term is withheld. PINNED BOTH WAYS, cell for
    cell: the placed board REFUSES every formed run, and the same board with GL taken out
    (`without_gl`, logically ba9a1fa) and the real netlist Step 8g started from (`a4ce7c0`,
    where this checkout has git history) CERTIFY every one -- so the refusal is GL's.
    The other half of each pair: at an offset of 0.02 the 0.05-count settle DOES cross an A/B
    boundary, and NB refuses it with `STALL` latched by that crossing, with or without GL."""
    nogl = without_gl(graph)
    want_formed, want_crossed = RESIDUAL_CELLS[(edge, offset)]
    formed = 0
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for rest_offset in RESIDUAL_RESTS:
            for t_re in (193.5, 215.5):
                got = sub_count_settle(graph, idx_start, rest_offset, edge, offset, t_re)
                ref = sub_count_settle(nogl, idx_start, rest_offset, edge, offset, t_re)
                assert (got is None) == (ref is None)
                real = None
                if pre_8g is not None:
                    with simulating(PRE_8G_PARTS):
                        real = sub_count_settle(pre_8g, idx_start, rest_offset, edge, offset,
                                                t_re)
                    assert (got is None) == (real is None)
                if got is None:
                    continue
                formed += 1
                bench, fall, turned, crossed = got
                assert crossed is want_crossed, (
                    f"{edge} {offset}, {idx_start} {rest_offset}: the settle "
                    f"{'crossed' if crossed else 'did not cross'} an A/B boundary"
                )
                if crossed:
                    assert fall is None and bench.sim.net["STALL"], (
                        f"{edge} edge {offset}, {idx_start} {rest_offset}, t_re {t_re}: a "
                        f"settle across an A/B boundary was not refused by STALL"
                    )
                    assert bench.stall_before_the_dose is (edge == "lower")
                else:
                    assert fall is None, (
                        f"{edge} edge {offset}, {idx_start} {rest_offset}, t_re {t_re}: GL "
                        f"CERTIFIED the sub-count residual, turned {turned:.6f} rev"
                    )
                    assert ref[1] is not None, (
                        f"{edge} edge {offset}, {idx_start} {rest_offset}, t_re {t_re}: the "
                        f"board without GL refused the residual too, so this run does not show "
                        f"what GL closes"
                    )
                    assert real is None or real[1] is not None, (
                        f"{edge} edge {offset}, {idx_start} {rest_offset}, t_re {t_re}: the "
                        f"real pre-8g netlist ({PRE_8G}) refused the residual"
                    )
    assert formed == want_formed, (
        f"{edge} edge {offset}: the case formed {formed} times, not the pinned {want_formed}"
    )


# ---------------------------------------------------------------------------
# THE RESIDUAL's UPPER OVERLAP AND ITS APPROACH FROM ABOVE (ruling R-L47). The Gd design pass's
# hunt found the route (seed 71746) and its independent review characterised it and found the
# band: with `Z`'s upper edge LATE (hi > 0) the residual's rest can be in the count ABOVE the
# window, the band (1 + hi, 2) -- the UPPER OVERLAP, which P-INDEX did not list -- and a rotor
# can reach the upper gap or the upper overlap FROM ABOVE with NEAR clear, which closure step
# c4 as first written said re-enters `Z` with v < 192. It does, between doses; a stalled dose's
# sub-count sag DURING the dose does not.
# Until Step 9n Part 1b these were pinned as known residuals: NB and the board Step 8g started
# from CERTIFIED an under-delivered dose. GL is placed now (the owner's ruling of 2026-12-13), and
# they are pinned the other way: GL REFUSES every formed run, and the same board with GL taken
# out (`without_gl`) and the real pre-8g netlist still certify it, which is the control.
# ---------------------------------------------------------------------------

def rotor_sag_fraction(counts, t_re):
    """Still from the dose's start, then `counts` (any fraction; negative is BACKWARD) at no
    more than full speed (`FULL_SPEED` per sub-tick), the last sub-tick landing at `t_re`
    commanded steps. The stalled dose's slow sub-count sag the residual needs."""
    n = max(1, math.ceil(abs(counts) / FULL_SPEED - 1e-9))
    start = t_re - (n - 1) / NSUB

    def traj(t):
        if t < start - 1e-12:
            return 0.0
        j = int(round((t - start) * NSUB)) + 1
        return counts if j >= n else counts * j / n
    return traj


def approach_from_above(board, idx_start, rest_offset, hi, stop, rotor_lag=0, t_re=215.5):
    """THE APPROACH FROM ABOVE WITH NEAR CLEAR (P-INDEX's fourth route; ruling R-L47), on
    `board`, with `Z`'s upper edge `hi` counts off the window's upper A/B boundary (hi > 0:
    late, a rest in the UPPER OVERLAP; hi < 0: early, a rest in the UPPER GAP):
      1. The session's PRIME (the Bench's own park) and 50 ms; with `stop` = "dose", also a
         healthy N = 1 dose and 50 ms. A dose's stop leaves the rotor at the same rest offset
         modulo one step as the park's, so the route is set up again after every stop.
      2. Between doses, move back (`move_between_doses`, 0.05 count per sub-tick) to the middle
         of the band beside `Z`'s upper edge: 1.5 + hi/2 counts past the window's start for
         hi > 0, 1 + hi/2 for hi < 0. This crosses A/B boundaries backwards but does not enter
         `Z`; with NEAR clear and no dose running, nothing is armed to see it -- by design.
      3. 50 ms; then a stalled N = 1 dose whose rotor sags back to 0.02 count inside `Z`,
         crossing no A/B boundary, the last sub-tick at `t_re`.
    Returns None where the stop left the rotor at or below that target (no approach from above
    to make). Otherwise (bench, fall, turned), with `bench.rel` (the rest after the move, in
    counts past the window's start) and `bench.formed`: `Z` LOW, `STALL` clear, `IDX_TICK`
    standing (HOMED) and, on a board that has NEAR, NEAR clear -- the route as the review
    defines it. Where NEAR is still set the samplers see the move (NB working) or the case is
    one of the through-`Z` routes; neither is this one."""
    bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset,
                  rotor_lag=rotor_lag, index_edges=(0.0, hi))
    bench.idle(50)
    if stop == "dose":
        _r, fall, _t = bench.dose(1, idle_tail=60)
        assert fall is not None, "the healthy dose before the route was refused"
        bench.idle(50)
    ws = window_start(bench)
    target = 1.5 + hi / 2 if hi > 0 else 1 + hi / 2
    if bench.commanded - ws <= target:
        return None
    move_between_doses(bench, ws + target)
    bench.idle(50)
    bench.rel = bench.shaft - ws
    near_clear = bench.sim.net.get("NEAR_N", True)
    bench.formed = (not in_index(bench) and not bench.sim.net["STALL"]
                    and bench.sim.net["IDX_TICK"] and near_clear is True)
    sag = (1 + hi - 0.02) - bench.rel
    assert -1.0 < sag < 0.0
    _r, fall, turned = bench.dose(1, rotor=rotor_sag_fraction(sag, t_re), idle_tail=260)
    assert not trajectory_ran(bench) or turned == pytest.approx(sag / CPR, abs=1e-9)
    return bench, fall, turned


APPROACH_RESTS = [0.5, 0.9, 1.75, 2.75, 3.9]
# MEASURED (zero-delay; R-L47's reproduction ran typ as well, with the same formed points except
# a few BEFORE rests at lag 0 where the PRIME's last step leaves NEAR set under typ): (hi, lag)
# -> the (alignment, rest) points of APPROACH_RESTS at which the route forms, the same after
# the PRIME park's stop and after a dose's. Every formed point is REFUSED by GL, and CERTIFIED
# on the board without GL and on the real pre-8g netlist, having turned under one count
# backwards: one revolution short.
APPROACH_FROM_ABOVE_FORMS = {
    (-0.125, 0): [("before", 0.5), ("before", 0.9), ("before", 1.75), ("before", 2.75),
                  ("on", 2.75), ("on", 3.9)],
    (0.125, 0): [("before", 2.75), ("on", 2.75), ("on", 3.9)],
    (-0.125, 16): [(name, rest) for name in ("before", "on") for rest in APPROACH_RESTS],
    (0.125, 16): [(name, rest) for name in ("before", "on") for rest in APPROACH_RESTS
                  if (name, rest) != ("before", 1.75)],
}
# The same over every rest of the park-gap grid (22 rests x 2 alignments), formed counts:
# pinned in the slow test below.
APPROACH_FROM_ABOVE_ALL = {(-0.125, 0): 26, (0.125, 0): 15, (-0.125, 16): 44, (0.125, 16): 40}
APPROACH_ALL_RESTS = sorted(set(REST_OFFSETS_UNIFORM + [0.0, 0.5, 0.9, 3.0, 3.5, 3.9]))


def _approach_from_above_cell(graph, pre_8g, hi, lag, stop, rests):
    """Run the route at every (alignment, rest) of `rests` on the placed board, on the same board
    without GL and on the board Step 8g started from (where this checkout has no git history,
    the first two only). Assert that every formed point is REFUSED by GL and CERTIFIED by each
    of the others, and return the formed points. The route forms by the same test on every
    board -- `formed` reads NEAR, and GL does not touch NEAR -- so the points are the same."""
    others = [("without GL", without_gl(graph), EXPECTED_PARTS)]
    if pre_8g is not None:
        others.append(("pre-8g " + PRE_8G, pre_8g, PRE_8G_PARTS))
    formed = []
    for name, idx_start in (("on", ALIGNED_ON), ("before", ALIGNED_BEFORE)):
        for rest_offset in rests:
            got = approach_from_above(graph, idx_start, rest_offset, hi, stop, rotor_lag=lag)
            if got is None or not got[0].formed:
                continue
            bench, fall, turned = got
            formed.append((name, rest_offset))
            assert fall is None, (
                f"hi {hi}, lag {lag}, {stop} stop, {name} {rest_offset}: GL CERTIFIED the "
                f"approach from above, turned {turned:.6f} rev"
            )
            for label, other, other_parts in others:
                with simulating(other_parts):
                    ref = approach_from_above(other, idx_start, rest_offset, hi, stop,
                                              rotor_lag=lag)
                assert ref is not None and ref[0].rel == pytest.approx(bench.rel), (
                    f"{label}: the stop and the move did not leave the rotor where GL's did")
                assert ref[1] is not None and ref[2] < 0, (
                    f"hi {hi}, lag {lag}, {stop} stop, {name} {rest_offset}: {label} refused "
                    f"the approach from above too, so this point does not show what GL closes"
                )
    return sorted(formed)


@pytest.mark.parametrize("stop", ["prime", "dose"])
@pytest.mark.parametrize("hi, lag", sorted(APPROACH_FROM_ABOVE_FORMS))
def test_the_approach_from_above_is_refused_by_gl_and_certified_without_it(graph, pre_8g, hi,
                                                                             lag, stop):
    """P-INDEX's fourth route (ruling R-L47), CLOSED BY GL (Step 9n Part 1b). After a stop that
    left the rotor past channel B's first forward edge after `Z` fell -- NEAR clear and locked
    clear -- the rotor moves back between doses, unarmed by design, to rest beside `Z`'s upper
    edge without re-entering `Z`: in the upper overlap with the edge 0.125 count late, in the
    upper gap with it 0.125 early. A stalled dose whose rotor then sags back into `Z` by under a
    count crosses no A/B boundary and raises `Z` at v >= 192. Until GL it was CERTIFIED: the
    dose turned under one count BACKWARDS, one revolution short. GL refuses it: the move back
    re-crossed a B edge backwards, which set L, and L is still set when Z rises. PINNED BOTH
    WAYS at rotor lags 0 and 16, after the PRIME park's stop and after a dose's: the placed board
    refuses every formed point; the same board without GL and the real netlist Step 8g started
    from certify every one. G could not see it, because NEAR is clear. Unmeasured on hardware:
    the backward move between doses is scripted here (spec Sec.12's stop-ring and back-drive rows
    measure whether a real head makes it)."""
    formed = _approach_from_above_cell(graph, pre_8g, hi, lag, stop, APPROACH_RESTS)
    assert formed == APPROACH_FROM_ABOVE_FORMS[(hi, lag)], (
        f"hi {hi}, lag {lag}, {stop} stop: the route formed at {formed}, not the pinned "
        f"{APPROACH_FROM_ABOVE_FORMS[(hi, lag)]}"
    )


# THE PIN'S NEGATIVE CONTROL (ruling R-L50; the R-L47 review, M6): the same procedure with
# `Z`'s upper edge ON its A/B boundary (hi = 0). The move ends on that boundary, so the sag
# back into `Z` crosses it, the dose's samplers see the crossing, and NB refuses. MEASURED
# (zero-delay): lag -> the (alignment, rest) points at which the route forms, the same after
# the PRIME park's stop and after a dose's; NB refuses all 16.
APPROACH_FROM_ABOVE_AT_HI_0 = {
    0: [("before", 0.5), ("before", 0.9), ("before", 1.75), ("before", 2.75),
        ("on", 2.75), ("on", 3.9)],
    16: [(name, rest) for name in ("before", "on") for rest in APPROACH_RESTS],
}


@pytest.mark.parametrize("stop", ["prime", "dose"])
@pytest.mark.parametrize("lag", sorted(APPROACH_FROM_ABOVE_AT_HI_0))
def test_the_approach_from_above_is_refused_with_the_upper_edge_on_its_boundary(graph, lag,
                                                                                 stop):
    """The approach-from-above pin can fail: with `Z`'s upper edge on its A/B boundary (hi = 0)
    the same stop, the same backward move between doses and the same stalled dose form the
    route -- `Z` LOW, `STALL` clear, `IDX_TICK` standing, NEAR clear -- at the pinned points,
    and NB REFUSES every one, with `STALL` latched by the sag's backward A/B crossing. So the
    certifications pinned above come from the edge being off its boundary, not from the
    procedure; the band the residual needs is exactly the sub-count one."""
    formed = []
    for name, idx_start in (("on", ALIGNED_ON), ("before", ALIGNED_BEFORE)):
        for rest_offset in APPROACH_RESTS:
            got = approach_from_above(graph, idx_start, rest_offset, 0.0, stop, rotor_lag=lag)
            if got is None or not got[0].formed:
                continue
            bench, fall, turned = got
            formed.append((name, rest_offset))
            assert fall is None and bench.sim.net["STALL"], (
                f"hi 0, lag {lag}, {stop} stop, {name} {rest_offset}: NB CERTIFIED a dose that "
                f"turned {turned:.6f} rev with Z's upper edge on its boundary")
            # Step 9p review 1, M-8: the placed board ends this dose at the stall the sag
            # latches, so the sag is cut short; the old gate runs the whole sag, and NB still
            # refuses it.
            assert bench.abandoned_by == "stall", bench.abandoned_by
            old = approach_from_above(old_gate_board(graph), idx_start, rest_offset, 0.0, stop,
                                      rotor_lag=lag)
            assert old is not None and old[0].formed
            ob, ofall, oturned = old
            assert trajectory_ran(ob) and ofall is None and ob.sim.net["STALL"], (
                f"hi 0, lag {lag}, {stop} stop, {name} {rest_offset}: on the old gate the whole "
                f"sag ran (turned {oturned:.6f}) and was certified (fall at {ofall})")
    assert sorted(formed) == APPROACH_FROM_ABOVE_AT_HI_0[lag], (
        f"hi 0, lag {lag}, {stop} stop: the route formed at {sorted(formed)}, not the pinned "
        f"{APPROACH_FROM_ABOVE_AT_HI_0[lag]}")


@pytest.mark.slow  # 22 rests x 2 alignments x 3 boards x 8 cells, zero-delay: about 20 CPU-min
@pytest.mark.parametrize("stop", ["prime", "dose"])
@pytest.mark.parametrize("hi, lag", sorted(APPROACH_FROM_ABOVE_ALL))
def test_the_approach_from_above_at_every_rest_of_the_park_grid(graph, pre_8g, hi, lag, stop):
    """The same pin over every rest of the park-gap grid: how many of the 44 (alignment, rest)
    points form the route, every one of them refused by GL and certified on the board without
    it and on the pre-8g board. At lag 16
    every rest forms it with the edge early, and all but four with it late (the park's extra step
    leaves the rotor past channel B's first forward edge); at lag 0 the rests the park leaves inside or just above the window do not."""
    formed = _approach_from_above_cell(graph, pre_8g, hi, lag, stop, APPROACH_ALL_RESTS)
    assert len(formed) == APPROACH_FROM_ABOVE_ALL[(hi, lag)], (
        f"hi {hi}, lag {lag}, {stop} stop: the route formed at {len(formed)} of 44 points, not "
        f"the pinned {APPROACH_FROM_ABOVE_ALL[(hi, lag)]}: {formed}"
    )


# MEASURED (zero-delay; typ gives the same): offset -> (runs that form, of 11 rests x 2
# alignments x 2 t_re, and whether the board without GL certifies them). The settle ends in the
# count above the window, crossing its upper A/B boundary forwards with `Z` still HIGH (NEAR set)
# at 14 of the 18 (at the other 4 the PRIME left the rotor already past that boundary, in `Z`);
# at 0.02 the 0.10-count creep back then crosses the boundary backwards during the dose and is
# refused by STALL on every board.
UPPER_OVERLAP_CELLS = {0.02: (18, False), 0.125: (18, True), 0.25: (18, True)}


@pytest.mark.parametrize("offset", sorted(UPPER_OVERLAP_CELLS))
def test_the_upper_overlap_settle_is_refused_by_gl_and_certified_without_it(graph, pre_8g,
                                                                             offset):
    """The UPPER OVERLAP reached through `Z` (ruling R-L47), CLOSED BY GL (Step 9n Part 1b). With
    `Z`'s upper edge `offset` count LATE, the committed settle (`sub_count_settle(..., "upper",
    offset)`) carries the rotor from a PRIME rest in `Z` forward to 0.05 past `Z`'s upper edge --
    into the count above the window, across its upper A/B boundary while `Z` is still HIGH -- and
    a stalled dose creeps 0.10 count back into `Z` without crossing that boundary. Until GL it was
    CERTIFIED having turned under one count. GL refuses it: no forward B edge followed Z's fall,
    so L is still set. PINNED BOTH WAYS: the placed board refuses every formed run; the same board
    without GL, and the real netlist Step 8g started from (where there is git history), certify
    every one. The other half: at 0.02 the creep back crosses the boundary, the samplers (armed by
    `DOSE_ACTIVE`) see it, and every board refuses with `STALL` latched during the dose."""
    want_formed, want_cert = UPPER_OVERLAP_CELLS[offset]
    others = [("without GL", without_gl(graph), EXPECTED_PARTS)]
    if pre_8g is not None:
        others.append(("pre-8g " + PRE_8G, pre_8g, PRE_8G_PARTS))
    formed = 0
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for rest_offset in RESIDUAL_RESTS:
            for t_re in (193.5, 215.5):
                got = sub_count_settle(graph, idx_start, rest_offset, "upper", offset, t_re)
                refs = []
                for label, other, other_parts in others:
                    with simulating(other_parts):
                        refs.append((label, sub_count_settle(other, idx_start, rest_offset,
                                                             "upper", offset, t_re)))
                assert all((got is None) == (r is None) for _l, r in refs)
                if got is None:
                    continue
                formed += 1
                bench, fall, turned, _crossed = got
                # the settle ended 0.05 past Z's upper edge, in the count above the window;
                # the creep has taken the rotor 0.10 back from there
                assert bench.shaft - window_start(bench) == pytest.approx(1 + offset - 0.05)
                assert fall is None, (
                    f"upper overlap {offset}, {idx_start} {rest_offset}, t_re {t_re}: GL "
                    f"CERTIFIED it, turned {turned:.6f} rev"
                )
                if want_cert:
                    for label, r in refs:
                        assert r[1] is not None, (
                            f"upper overlap {offset}, {idx_start} {rest_offset}, t_re {t_re}: "
                            f"{label} refused it too, so this run does not show what GL closes"
                        )
                else:
                    assert bench.sim.net["STALL"] and not bench.stall_before_the_dose, (
                        f"upper overlap {offset}, {idx_start} {rest_offset}, t_re {t_re}: a "
                        f"creep back across the window's upper boundary was not refused by STALL"
                    )
    assert formed == want_formed, (
        f"upper overlap {offset}: the case formed {formed} times, not the pinned {want_formed}"
    )


# Both of `Z`'s edges, independently, at +-0.02, +-0.125 and +-0.25 count (the NB review's
# condition 2).
EDGE_OFFSETS = ([(lo, 0.0) for lo in (-0.25, -0.125, -0.02, 0.02, 0.125, 0.25)]
                + [(0.0, hi) for hi in (-0.25, -0.125, -0.02, 0.02, 0.125, 0.25)])


@pytest.mark.parametrize("edges", EDGE_OFFSETS, ids=lambda e: f"lo{e[0]}-hi{e[1]}")
def test_family_b_is_refused_at_every_index_edge_offset(graph, edges):
    """FAMILY b ON THE INDEX-EDGE OFFSET AXIS: a PRIME, a settle back of 1, 2 or 4 WHOLE
    counts between doses, and a dose that sits still and creeps the same counts back in at
    t_re 215.5, with `Z`'s lower or upper edge off its A/B boundary. Wherever the PRIME
    leaves the rotor in `Z`, NB refuses it with `STALL` latched by the settle -- at every
    offset. (A whole-count settle always crosses the window's lower A/B boundary, so this
    is family b, not the residual.) The board without NEAR certifies it wherever the creep
    back in is a fresh `Z` rising edge; at a few cells it is not (a lower overlap that the
    settle ends inside, or an upper overlap the rest starts in), and those are refused on
    both boards. At least four cells per offset are certified without NEAR, so every
    offset carries live cases."""
    without = without_near(graph)
    formed = live = 0
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for rest_offset in (0.0, 0.25, 0.5, 0.9, 3.0, 3.25, 3.5, 3.9):
            for counts in (1, 2, 4):
                runs = []
                for board in (graph, without):
                    bench = Bench(board, idx_start, release_phase=0.37,
                                  rest_offset=rest_offset, index_edges=edges)
                    if not in_index(bench):
                        runs.append(None)
                        continue
                    settle_back_between_doses(bench, counts)
                    stalled = bench.sim.net["STALL"]
                    _r, fall, _t = bench.dose(1, rotor=rotor_creep_in(counts, 215.5),
                                              idle_tail=260)
                    runs.append((fall, stalled))
                if runs[0] is None:
                    continue
                formed += 1
                assert runs[0][0] is None and runs[0][1], (
                    f"edges {edges}, {idx_start} {rest_offset}, {counts} counts: family b was "
                    f"{'CERTIFIED' if runs[0][0] is not None else 'refused without STALL'}"
                )
                live += runs[1][0] is not None
    assert formed >= 6 and live >= 4, (
        f"edges {edges}: family b formed {formed} times and the board without NEAR certified "
        f"{live} of them; the axis has stopped producing live cases"
    )


class SeededSim(Sim):
    """`Sim` with NEAR's two stages powering up in a chosen state instead of the all-HIGH
    seed (a real 74HC74 powers up indeterminate; the NB review, condition 5)."""
    near_seed = None

    def __init__(self, graph):
        super().__init__(graph)
        if self.near_seed is not None:
            ref1, _m = dff_unit(graph, "NEAR_1")
            for unit, q in zip((1, 2), self.near_seed):
                self.ff[(ref1, unit)] = (q, not q)


def seeded(near_seed):
    return type(f"SeededSim{near_seed}", (SeededSim,), {"near_seed": near_seed})


NEAR_SEEDS = {"set": (True, True), "clear": (False, False), "1 only": (True, False),
              "2 only": (False, True)}


@pytest.mark.parametrize("seed", sorted(NEAR_SEEDS))
def test_near_s_power_up_state_is_safe_either_way(graph, seed):
    """NEAR HAS NO POR, AND EVERY POWER-UP STATE IS SAFE IN THE CERTIFY DIRECTION (the NB
    review, M4 and condition 5). With NEAR seeded in each of its four power-up states:
      * a dose before any PRIME is refused (HOMED reads LOW until a park);
      * family c from POWER-ON -- a PURGE held through the index, or tapped, then a creep in
        late wherever it left the rotor behind -- is never certified;
      * after the session's PRIME, family b is refused and a healthy dose certified.
    AND THE COST, PINNED. In this harness the stall latch reads SET after power-on on every
    board and every seed, NB's and the board without NEAR's alike: the samplers' all-HIGH
    seed and POR release in the same settle, a power-up artefact the boards share (a real
    board's power-up states are indeterminate; HOMED reads LOW either way, so nothing can
    certify). What NEAR adds is that, coming up SET, it keeps the samplers armed after POR
    -- POR does not reset it -- so a sampler that powers up "reversed" holds STALL latched
    (the NB review, M4), and a PURGE cannot clear that: it moves only backwards, which never
    clears NEAR, and its press puts PARK and STALL in their both-LOW rows. So a PURGE
    released at once from power-on parks at every rest pinned below with NEAR clear (the
    two mixed seeds resolve to clear: each stage's Q holds the other's reset), and at
    fewer with NEAR set. The session's PRIME clears it whatever the seed: its forward
    motion clears NEAR."""
    near = NEAR_SEEDS[seed]
    saved = globals()["Sim"]
    globals()["Sim"] = seeded(near)
    try:
        for board in (graph, without_near(graph)):
            bench = Bench(board, ALIGNED_ON, park=False, rest_offset=2.0)
            assert bench.sim.net["STALL"], "the harness's power-up STALL has changed"
            _r, fall, _t = bench.dose(1)
            assert fall is None, f"NEAR {seed} at power-up: a dose before any PRIME certified"
        parked = []
        for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
            for rest_offset in (0.5, 1.5, 2.5, 3.5):
                bench = Bench(graph, idx_start, park=False, rest_offset=rest_offset)
                bench.prime(purge=True, hold_steps=0)
                if bench.park_travel:
                    parked.append((idx_start, rest_offset))
        want = ([(ALIGNED_ON, 2.5), (ALIGNED_BEFORE, 0.5), (ALIGNED_BEFORE, 2.5)]
                if near == (True, True) else
                [(i, o) for i in (ALIGNED_ON, ALIGNED_BEFORE) for o in (0.5, 1.5, 2.5, 3.5)
                 if (i, o) != (ALIGNED_ON, 0.5)])
        assert parked == want, (
            f"NEAR {seed} at power-up: a PURGE released at once parked at {parked}, not the "
            f"pinned {want}"
        )
        formed = 0
        for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
            for rest_offset in (0.5, 1.5, 2.5, 3.5):
                for hold in (None, 0, 5):
                    bench = Bench(graph, idx_start, park=False, rest_offset=rest_offset)
                    bench.prime(release_phase=0.37, purge=True, hold_steps=hold)
                    behind = counts_behind_the_window(bench)
                    if not 1 <= behind <= 15:
                        continue
                    formed += 1
                    _r, fall, _t = bench.dose(1, rotor=rotor_creep_in(behind, 215.5),
                                              idle_tail=260)
                    assert fall is None, (
                        f"NEAR {seed} at power-up, {idx_start} {rest_offset}, PURGE "
                        f"{hold}: family c from power-on was CERTIFIED"
                    )
        if not (near[0] and near[1]):
            assert formed, f"NEAR {seed} at power-up: family c never formed from power-on"
        got = family_b(graph, ALIGNED_ON, 0.5, 1, 215.5)
        assert got is not None and got[1] is None, f"NEAR {seed}: family b after the PRIME"
        bench = Bench(graph, ALIGNED_ON, release_phase=0.37, rest_offset=2.0)
        assert not bench.sim.net["STALL"], f"NEAR {seed}: the PRIME left STALL latched"
        assert bench.dose(1)[1] is not None, f"NEAR {seed}: a healthy dose after the PRIME"
    finally:
        globals()["Sim"] = saved


def seed_l(bench, ref, seed):
    """Put GL's L (`ref`, U203) into `seed` on a bench that has ALREADY POWERED UP, and let the
    board settle (`Sim.tick()` with no input change: gates, clocks, then the RC node). L has no
    defined power-up state, so this is the state it may hold when the harness's power-on is
    over. Seeding it in `Sim`'s constructor instead, as Step 9n Part 1b first did, puts it
    BEFORE the bench's power-on, whose first tick clocks stage 1 at rests where `B` is HIGH:
    at ALIGNED_ON, rest 2.0, the four seeds left only two states of L (the Part 1b review,
    I-2). Returns L's two stages as they stand afterwards."""
    for unit, q in zip((1, 2), seed):
        bench.sim.ff[(ref, unit)] = (q, not q)
    bench.sim.tick()
    return tuple(bench.sim.ff[(ref, u)][0] for u in (1, 2))


# Where the PRIME's park leaves the rotor decides whether L is still set when it stops: at
# ALIGNED_ON, rest 2.0, the park ends in the window with L set; at ALIGNED_BEFORE, rest 2.0, its
# last steps carry the rotor past a forward B edge of each polarity after Z falls, and L ends
# clear. That is this (zero-delay) model's answer: under typ the same stop ends with L set, and
# across all stops L ends clear after 26 % (typ) to 45 % (zero-delay), always at least 2 counts
# above Z, where any return into Z sets L first (spec Sec.6.1, Power-up). Either way the PRIME
# passed Z, which preset L, so the seed is gone.
L_AFTER_THE_PRIME = ((ALIGNED_ON, 2.0, True), (ALIGNED_BEFORE, 2.0, False))


def l_power_up_case(board, seed):
    """What L's power-up state does on `board`, seeded `seed` after power-on (`seed_l`)."""
    ref = dff_unit(board, "L_R_N")[0]
    got = {}
    # C207 starts discharged: before the RC node has followed anything, L_D reads HIGH (the
    # refuse direction) whatever L holds.
    sim = Sim(board)
    for unit, q in zip((1, 2), seed):
        sim.ff[(ref, unit)] = (q, not q)
    sim._settle()
    got["l_d_before_the_rc"] = sim.net["L_D"]
    # ~SD is ENC_Z_N: released unless the rotor rests in Z, where it presets L.
    bench = Bench(board, ALIGNED_ON, park=False, rest_offset=0.5)
    got["in_z"] = (bench.sim.net["ENCODER_Z"], seed_l(bench, ref, seed))
    # Outside Z the seed holds, and nothing is certified before a park: HOMED reads LOW.
    got["refused"] = []
    for b in (board, without_gl(board)):
        bench = Bench(b, ALIGNED_ON, park=False, rest_offset=2.0)
        held = seed_l(bench, ref, seed)
        got["refused"].append((held, bench.sim.net["HOMED_N"], bench.dose(1)[1] is None))
    # The session's PRIME passes Z, which presets L: L is set at every tick with Z HIGH, and
    # afterwards the board is in the state it is in with no seed at all.
    got["prime"] = []
    for idx_start, rest_offset, _l_after in L_AFTER_THE_PRIME:
        ref_bench = Bench(board, idx_start, release_phase=0.37, rest_offset=rest_offset)
        bench = Bench(board, idx_start, park=False, rest_offset=rest_offset)
        seed_l(bench, ref, seed)
        at_z, tick = [], bench.sim.tick

        def watched(**inputs):
            out = tick(**inputs)
            if bench.sim.net["ENCODER_Z"]:
                at_z.append(not bench.sim.net["L_N"])
            return out
        bench.sim.tick = watched
        bench.prime(release_phase=0.37)
        bench.sim.tick = tick
        same = ((bench.sim.ff, bench.sim.ctr, bench.sim.net, bench.shaft)
                == (ref_bench.sim.ff, ref_bench.sim.ctr, ref_bench.sim.net, ref_bench.shaft))
        l_after = not bench.sim.net["L_N"]
        bench.idle(50)
        got["prime"].append((at_z, same, l_after, bench.dose(1, idle_tail=60)[1] is not None))
    return got


@pytest.mark.parametrize("seed", sorted(NEAR_SEEDS))
def test_l_s_power_up_state_changes_nothing(graph, seed):
    """L HAS NO DEFINED POWER-UP STATE (Step 9n Part 1b; the Part 1b review, I-2). The
    SN74HC74 states none, U203 has no POR, and its ~SD (ENC_Z_N) is released unless the rotor
    rests in Z. Nothing depends on it, and with L seeded AFTER power-on in each of its four
    states this pins what is true for every one:
      * C207 starts discharged, so L_D reads HIGH -- the refuse direction -- until the RC node
        follows L (the clear time, at most 6.1 us), whatever L holds;
      * resting in Z, the preset sets L whatever it held;
      * resting outside Z the seed holds, and a dose before any park is refused, on this board
        and on the board without GL alike: HOMED reads LOW until a park, so it is HOMED, not
        L, that refuses it;
      * the session's PRIME passes Z, which PRESETS L: L reads set at every tick of the PRIME
        with Z HIGH, and when the PRIME ends the board -- every flip-flop, counter and net --
        is in the state the same PRIME leaves with no seed at all. Whether L is still set
        when the park stops depends on where it stops (`L_AFTER_THE_PRIME`: set at one
        point, clear at the other), not on the seed; and a healthy dose then certifies.
    `test_negative_control_l_without_its_preset_keeps_its_seed_through_the_prime` is the
    control. (Step 9n Part 1b asserted here that the PRIME CLEARS L; it presets it.)"""
    seed_q = NEAR_SEEDS[seed]
    got = l_power_up_case(graph, seed_q)
    assert got["l_d_before_the_rc"], f"L {seed}: L_D did not read HIGH before C207 charged"
    assert got["in_z"] == (True, (True, True)), (
        f"L {seed}: resting in Z, the preset did not set L: {got['in_z']}")
    for board, (held, homed_n, refused) in zip(("GL", "without GL"), got["refused"]):
        assert held == seed_q, f"L {seed} on the board {board}: the seed did not hold ({held})"
        assert homed_n, f"L {seed} on the board {board}: HOMED read HIGH before any park"
        assert refused, f"L {seed} on the board {board}: a dose before any PRIME certified"
    for (idx_start, rest_offset, l_after), (at_z, same, l_got, ok) in zip(
            L_AFTER_THE_PRIME, got["prime"]):
        where = f"L {seed}, {idx_start} rest {rest_offset}"
        assert at_z and all(at_z), f"{where}: L was not set while the PRIME had Z HIGH: {at_z}"
        assert same, f"{where}: after the PRIME the board still differs from an unseeded one"
        assert l_got is l_after, f"{where}: L after the PRIME is {l_got}, not {l_after}"
        assert ok, f"{where}: a healthy dose after the PRIME was refused"


@pytest.mark.parametrize("seed", sorted(NEAR_SEEDS))
def test_negative_control_l_without_its_preset_keeps_its_seed_through_the_prime(graph, seed):
    """THE CONTROL: U203's two ~SD tied to +5V, so nothing presets L. The seed still holds and
    HOMED still refuses a dose before any park -- those do not depend on the preset -- but the
    test above fails, and for its own reason: L is NOT set while the PRIME has Z HIGH (its
    forward motion has cleared L, or the seed left it clear, and Z no longer sets it)."""
    ref, m = dff_unit(graph, "L_R_N")
    no_preset = rewired(graph, {(ref, m["S"]): "+5V", (ref, DFF[2]["S"]): "+5V"})
    seed_q = NEAR_SEEDS[seed]
    got = l_power_up_case(no_preset, seed_q)
    for held, homed_n, refused in got["refused"]:
        assert held == seed_q and homed_n and refused, (
            f"L {seed} without its preset: the parts of the test that do not depend on the "
            f"preset changed ({got['refused']}), so this control is not isolating it")
    for at_z, _same, _l, _ok in got["prime"]:
        assert at_z and not all(at_z), (
            f"L {seed} without its preset: L read set at every tick with Z HIGH ({at_z}), so "
            "the test above does not see the preset")


def test_the_cheaper_direction_decodes_all_leave_a_hole(graph):
    """WHY FIX ROUND 4 IS THREE PACKAGES AND NOT ONE, measured rather than argued -- this
    is the test the cost question is actually about, and the answer is not "four is more
    thorough", it is "fewer than four re-creates a commissioning dependence".

    MEASURED ON THE BOARD WITHOUT GL (Step 9n Part 1b): `without_samplers` starts from it. With
    GL placed, the x1 decode left no hole at any alignment on this grid -- GL refuses these
    rings too. That is recorded, not acted on: the samplers are what refuse a ring that crosses
    a count boundary backwards anywhere, and GL only at `Z`.

    Each sampler sees ONE of the four quadrature boundaries in the backward direction.
    WHICH boundary the index sits on is `idx_start mod 4`, set by the encoder's programmed
    zero at commissioning -- an AMT Viewpoint bench operation this board cannot read. So a
    cheaper decode is not uniformly worse. It is worse AT SOME ALIGNMENTS, which is the
    failure mode that gets built, passes its own bench test, and is never seen again.

    MEASURED, by tying the unwanted samplers' clocks to GND so the netlist itself supplies
    the cheaper board rather than an argument about one:

        idx_start mod 4:    x1   x2   x2b   x4      rings certified, of 36
                    0:       3    0     3    0
                    1:       2    2     2    0
                    2:       0    0     0    0
                    3:       0    0     0    0

    Every cheaper decode leaks at SOME alignment; none of them leaks at all four; and
    reading any single row would have justified shipping one of them.

    THE GRID BELOW IS TRIMMED to three offsets, two amplitudes and two half-periods per
    alignment -- 12 rings per cell rather than the 36 the table was measured over -- because
    the full version is six minutes on its own. It keeps the ALIGNMENT axis whole, which is
    the axis the argument is about. THE REST OFFSET COULD NOT BE TRIMMED AS FAR AS THE FIRST
    DRAFT TRIMMED IT: x2's only leaks in the whole table are at alignment 1, rest offset 2.0,
    and a grid of offsets {0.5, 1.0} therefore reported x2 as clean -- which would have
    turned this test's own cost argument upside down while passing. Offset 2.0 is in the list
    because a measurement found it there, not because the list looks tidy."""
    offsets = [0.5, 1.0, 2.0]
    amplitudes = [0.5, 2.0]
    halves = [200, 210]
    leaks = {name: {} for name in SAMPLER_SETS}
    for idx_mod_4 in (0, 1, 2, 3):
        idx_start = (CPR + idx_mod_4) % CPR
        for name, disabled in SAMPLER_SETS.items():
            board = without_samplers(graph, *disabled) if disabled else graph
            leaks[name][idx_mod_4] = [
                (o, a, h) for o in offsets for a in amplitudes for h in halves
                if certifies_a_ring(board, h, amplitude=a, rest_offset=o,
                                    idx_start=idx_start)]
    for idx_mod_4, hits in leaks["x4"].items():
        assert hits == [], (
            f"the placed four-sampler decode certified {len(hits)} rings at index "
            f"alignment {idx_mod_4} (mod 4): {hits[:6]}"
        )
    for name in ("x1", "x2", "x2b"):
        assert any(leaks[name].values()), (
            f"the {name} decode left no hole at ANY index alignment "
            f"({ {k: len(v) for k, v in leaks[name].items()} }). That is not a failure of "
            f"the board -- it is this test no longer justifying the packages the extra "
            f"samplers cost, and the cost argument in `_place_witness()` needs re-measuring"
        )


@pytest.mark.parametrize("revolutions", [1, 2, 4])
@pytest.mark.parametrize("off_steps,cycle", [(1, 40), (2, 50), (5, 100)])
def test_p_uniform_a_rotor_that_moves_in_bursts_still_completes(graph, revolutions,
                                                               off_steps, cycle):
    """PREMISE P-UNIFORM, VIOLATED -- and nothing in the closure needs it, so a dose that
    delivers the full commanded rotation in fits and starts must still complete. This is
    the side of the 192-step floor that can CRY WOLF."""
    rise, fall, turned = run_dose(graph, revolutions, ALIGNED_ON,
                                  rotor=rotor_bursty(revolutions, off_steps, cycle))
    assert turned == pytest.approx(revolutions, abs=0.01), "the trajectory under-delivered"
    assert rise is not None and fall is not None, (
        f"a rotor that delivered all {revolutions} revolutions while pausing for "
        f"{off_steps} commanded steps in every {cycle} was refused -- the floor is "
        f"crying wolf"
    )


@pytest.mark.parametrize("lag,expect_fall", [(0, True), (2, True), (4, True), (6, True),
                                             (7, True), (8, False), (12, False),
                                             (30, False)])
def test_the_floors_margin_against_a_lag_swing_is_seven_commanded_steps(graph, lag,
                                                                        expect_fall):
    """THE FLOOR'S MARGIN, MEASURED IN BOTH DIRECTIONS. The gap between index crossings
    k and k+1 is exactly `200 + lag(k+1) - lag(k)`, so a rotor that lags by `lag` at its
    first crossing and has caught up by its second puts a gap of `200 - lag` there. The
    192-step floor therefore tolerates a lag SWING of 7 commanded steps and refuses 8 --
    one step tighter than the nominal 8 because of the +-1 step of reload slop
    `_place_witness()` documents, and measured here rather than reasoned about.

    Refusing the larger swing is right, not merely safe: a rotor whose lag collapses by
    more than 7 commanded steps inside one revolution has lost and regained more than 12
    degrees of shaft, which is three times the pull-out angle of a 1.8-degree hybrid. It
    did not stay in sync."""
    _r, fall, turned = run_dose(graph, 2, ALIGNED_ON, rotor=rotor_lagging(2, [0, lag, 0]))
    assert not trajectory_ran(run_dose.last) or turned == pytest.approx(2.0, abs=0.01), "the trajectory under-delivered"
    assert (fall is not None) is expect_fall, (
        f"a lag swing of {lag} commanded steps (crossing gap {200 - lag}) "
        f"{'completed' if fall is not None else 'faulted'}; the floor is at "
        f"{V_FLOOR} steps"
    )


@pytest.mark.parametrize("excess,expect_fall", [(0.01, True), (0.02, True),
                                                (0.05, False), (0.20, False)])
def test_p_cannot_outrun_a_leading_rotor_is_refused_not_certified(graph, excess,
                                                                  expect_fall):
    """THE CLOSURE'S FACT (a), VIOLATED. `_place_witness()` uses "the rotor cannot outrun
    the step train" to bound how far it turned. A stepper under power cannot lead the
    field, so the premise is physical rather than checked -- but it is load-bearing, and
    this pins which way the board fails if it is ever wrong. A rotor running fast arrives
    at the index EARLY, lands below the 192-step floor and is refused: the board
    under-reports. It never certifies MORE than the rotor turned, which is the direction
    that matters for a welfare record."""
    _r, fall, turned = run_dose(graph, 1, ALIGNED_ON, rotor=rotor_leading(1, excess))
    assert turned > 1.0, "the leading rotor did not actually lead"
    assert (fall is not None) is expect_fall, (
        f"a rotor running {100 * excess:.0f}% fast turned {turned:.3f} revolutions and "
        f"{'completed' if fall is not None else 'faulted'}; expected "
        f"{'completed' if expect_fall else 'faulted'} -- the floor's margin is 8 "
        f"commanded steps out of 200, i.e. 4%"
    )


@pytest.mark.parametrize("delta,expect_fall", [(0.01, True), (0.03, True),
                                              (0.05, False), (0.25, False),
                                              (0.90, False)])
def test_p_powered_a_hand_turned_shaft_is_bounded_now_rather_than_unbounded(graph, delta,
                                                                           expect_fall):
    """PREMISE P-POWERED, VIOLATED. Every bound in the closure rests on the rotor being
    under power and therefore unable to lead the commanded phase; a shaft somebody turns
    with the drive off is outside all of them. Round 2's entry under "WHAT THIS DOES NOT
    CERTIFY" said the board is simply fooled -- the hand turn sets `IDX_TICK`, `HOMED`
    reads true, and the closure's `p = 0` premise is false by however far the shaft was
    moved.

    THE 192-STEP FLOOR BOUNDS IT AS A SIDE EFFECT, WHICH IS WORTH HAVING WRITTEN DOWN. A
    shaft moved forward by `p` of a revolution reaches the index after `200(1 - p)`
    commanded steps of the next dose, and that crossing is refused below 192 -- so any
    hand turn beyond 4% of a revolution faults the next dose outright, and the residual
    error a hand turn can hide is at most that same 4%.
    `test_a_hand_turn_inside_the_floors_margin_is_the_whole_residual` measures it."""
    bench = Bench(graph, ALIGNED_ON)
    bench.turn_by_hand(delta)
    _r, fall, turned = bench.dose(1)
    assert not trajectory_ran(bench) or turned == pytest.approx(1.0, abs=0.01), "the dose itself under-delivered"
    assert (fall is not None) is expect_fall, (
        f"a shaft hand-turned {delta:.2f} revolutions off the index "
        f"{'completed' if fall is not None else 'faulted'} its next dose"
    )


@pytest.mark.parametrize("idx_width", [1, 2, 4, 8])
@pytest.mark.parametrize("revolutions", [1, 4])
def test_p_index_a_wider_index_window_changes_nothing(graph, idx_width, revolutions):
    """PREMISE P-INDEX, VIOLATED. The datasheet makes the index exactly one quadrature
    count wide (`I = P/2`), and this stage reads only its RISING edge -- so the WIDTH
    ought not to appear in any statement it makes. That is a claim, and this is the test
    of it: a window up to eight counts wide (3.6 degrees at 200 PPR, two full motor
    steps) must leave both a healthy dose and a stalled one behaving exactly as they do at
    one count. If a future edit ever starts reading the index as a level, this is one of
    the tests that notices."""
    bench = Bench(graph, ALIGNED_ON, idx_width=idx_width)
    rise, fall, turned = bench.dose(revolutions)
    assert rise is not None and fall is not None, (
        f"a healthy dose failed with a {idx_width}-count index window"
    )
    assert turned == pytest.approx(revolutions, abs=0.01)
    bench.prime(release_phase=0.3)
    _r, fall, _t = bench.dose(revolutions, stall_at=STEPS_PER_REV // 2)
    assert fall is None, (
        f"a stalled dose was certified with a {idx_width}-count index window"
    )


@pytest.mark.parametrize("steps", [100, 150, 199, 250, 350, 399, 500])
def test_p_geometry_a_preset_that_is_not_a_whole_revolution_never_over_reports(graph,
                                                                              steps):
    """PREMISE P-GEOMETRY, VIOLATED. The closure's arithmetic is built on spec §5.2's 200
    commanded steps per revolution and on §4.2's rule that a preset is a whole number of
    them. §4.2 makes that the SUPERVISOR's check and nothing on this sheet enforces it, so
    the honest question is what this stage does when the rule is broken.

    The answer, measured: a preset below one revolution is NEVER certified -- the rotor
    never reaches the index, `v` ends at the preset and the fall is blocked. Above one
    revolution it MAY be certified, and when it is the rotor has turned at least
    `floor(steps/200)` whole revolutions and generally more, because the last crossing has
    to be inside the final 96 steps. So the failure direction is over-delivery reported as
    a whole number of doses, never under-delivery -- which is the direction a welfare
    record can survive, and it is the direction this test pins."""
    bench = Bench(graph, ALIGNED_ON)
    start = bench.commanded
    was_high = bench.sim.net["DOSE_PULSE"]
    bench.sim.tick(DOSE_ACTIVE=True)
    rise = fall = None
    for step in range(1, steps + 300 + 1):
        in_dose = step <= steps
        for sub in range(NSUB):
            adv = COUNTS_PER_STEP / NSUB if in_dose else 0.0
            high = bench._sub(sub < NSUB // 2, in_dose, in_dose, bench.commanded + adv)
            now = step - 1 + sub / NSUB
            if rise is None and high and not was_high:
                rise = now
            elif (rise is not None or was_high) and fall is None and not high:
                fall = now
    turned = (bench.shaft - start) / CPR
    assert turned == pytest.approx(steps / float(STEPS_PER_REV), abs=0.01)
    assert rise is not None, "a commanded partial dose produced no rising edge"
    whole = steps // STEPS_PER_REV
    if whole == 0:
        assert fall is None, (
            f"a {steps}-step preset -- {steps / float(STEPS_PER_REV):.3f} revolutions, "
            f"less than one, which §4.2 forbids and this sheet cannot enforce -- was "
            f"certified as a complete dose"
        )
    elif fall is not None:
        assert turned >= whole - 0.01, (
            f"a {steps}-step preset fell after {turned:.3f} revolutions, fewer than the "
            f"{whole} whole revolutions the pulse implies"
        )


@pytest.mark.parametrize("counts,any_certify", [(0.0, True), (0.1, True), (0.5, True),
                                                (0.75, False), (1.0, False),
                                                (2.0, False), (8.0, False)])
def test_the_price_of_the_direction_samplers_is_one_quadrature_count(graph, counts,
                                                                     any_certify):
    """WHAT FIX ROUND 4 COSTS, AS A NUMBER, in the direction that matters for an animal:
    how much backward shaft motion makes the board refuse a dose it actually delivered.

    The rotor here loses sync briefly, gives `counts` quadrature counts of ground back and
    takes it straight home, and finishes the full commanded revolution eight commanded
    steps late -- comfortably inside the 23-step lag budget. The dose is genuinely
    complete; the only question is whether the board says so.

    THE ANSWER IS SHARP AND IT IS NOT A THRESHOLD ANYBODY CHOSE. The samplers fire on a
    backward COUNT BOUNDARY, so a retreat of one full quadrature count always crosses one
    and always faults, and a retreat smaller than that faults only when it happens to
    straddle a boundary -- which is a coin whose bias is the retreat itself. One quadrature
    count is 0.45 deg at the Boxer's 200 PPR and 0.9375 deg at the 96 PPR floor,
    so the tolerance is a COMMISSIONING LEVER, and it moves the right way: programming the
    encoder coarser makes the board more forgiving of a twitch and blinder to a small ring,
    programming it finer does the reverse. That trade is now explicit, which it was not
    when the same setting only controlled onset latency.

    `test_a_rotor_that_stays_in_sync_is_never_refused` is the other half: an in-sync rotor
    does not retreat at all, at any resolution."""
    results = []
    for rest_offset in REST_OFFSETS:
        bench = Bench(graph, ALIGNED_ON, release_phase=0.37, rest_offset=rest_offset)
        _r, fall, turned = bench.dose(1, rotor=rotor_backlash(1, 100, counts))
        assert not trajectory_ran(bench) or turned == pytest.approx(1.0, abs=0.01), (
            f"the backlash trajectory itself under-delivered ({turned:.4f} rev), so this "
            f"is not measuring what it claims to"
        )
        results.append(fall is not None)
    assert any(results) is any_certify, (
        f"a rotor that delivered the whole revolution while giving back {counts} "
        f"quadrature counts ({counts * 360.0 / CPR:.3f} deg) completed at "
        f"{sum(results)}/{len(results)} rest offsets. A retreat of a full count must "
        f"ALWAYS be refused and a retreat under half a count must sometimes be tolerated"
    )


@pytest.mark.parametrize("period,amplitude,expect_fall", [
    (6.75, 2.0, True), (6.75, 4.0, True), (6.75, 5.5, False), (6.75, 10.0, False),
    (13.5, 8.0, True), (13.5, 15.0, False),
])
def test_a_rotor_that_stays_in_sync_is_never_refused_for_reversing(graph, period,
                                                                   amplitude,
                                                                   expect_fall):
    """THE OTHER HALF OF THE PRICE, and the reason the samplers are not a heuristic.

    A stepper rotor does not track the commanded phase smoothly -- it oscillates about it
    at its own natural frequency, tens to hundreds of hertz -- so "the rotor never goes
    backwards" is a claim about a real oscillating body and deserves a number rather than
    an assurance. The shaft's instantaneous velocity goes negative exactly when the
    oscillation's peak speed exceeds the commanded speed, i.e. when
    `2*pi*amplitude/period > COUNTS_PER_STEP`; below that the rotor is always moving
    forwards however much it wobbles, and the samplers cannot fire.

    Measured here at 100 Hz (period 6.75 commanded steps at 675 steps/s), where that
    threshold is 4.3 quadrature counts = **1.07 full motor steps of oscillation amplitude**,
    and at 50 Hz, where it is 8.6 counts = 2.1 full steps. IT FELL AT STEP 9n: in steps it is
    `step rate / (2*pi*f)`, so at 1000 steps/s it was 1.59 steps at 100 Hz. A 1.8 deg hybrid's
    pull-out angle is two full steps: a rotor oscillating by more than that has lost sync by
    definition, and a dose it was part of SHOULD fault. An oscillation of 1.07 to 2 steps at
    100 Hz keeps sync and is refused. Whether the loaded rotor does that is not known; spec
    Sec.12's velocity-ripple row measures it."""
    _r, fall, turned = run_dose(graph, 1, ALIGNED_ON,
                                rotor=rotor_resonant(1, amplitude, period))
    assert not trajectory_ran(run_dose.last) or turned == pytest.approx(1.0, abs=0.01), "the trajectory under-delivered"
    assert (fall is not None) is expect_fall, (
        f"a rotor delivering the full revolution while oscillating +-{amplitude} counts "
        f"({amplitude / COUNTS_PER_STEP:.2f} full steps) at a period of {period} commanded "
        f"steps {'completed' if fall is not None else 'faulted'}; its peak oscillation "
        f"speed is {2 * math.pi * amplitude / period:.2f} counts/step against a commanded "
        f"{COUNTS_PER_STEP:.0f}, so it does "
        f"{'' if 2 * math.pi * amplitude / period > COUNTS_PER_STEP else 'not '}reverse"
    )


def test_a_hand_turn_inside_the_floors_margin_is_the_whole_residual(graph):
    """The exact size of what a hand-turned shaft can still hide: `p` up to the floor's
    margin, so `phi >= K - p` gives at most 4% under-delivery at N = 1 -- against the
    unbounded hole round 2 had here. The motor's holding current is what prevents the
    hand turn in the first place; nothing on this sheet does, and nothing on it could."""
    bench = Bench(graph, ALIGNED_ON)
    bench.turn_by_hand(0.03)
    _r, fall, turned = bench.dose(1, stall_at=196)
    assert fall is not None, (
        "this test documents a KNOWN and now BOUNDED blind spot; if the board has stopped "
        "certifying it, re-read the docstring's list of what it cannot certify"
    )
    assert 0.95 < turned < 1.0, f"turned {turned:.4f}"
    assert (1.0 - turned) <= 0.04 + 0.005, (
        f"a hand-turned shaft hid {100 * (1 - turned):.1f}% of a dose; the floor's own "
        f"margin bounds it at 4%"
    )


# ---------------------------------------------------------------------------
# One negative control per fix. Each puts the PREVIOUS build's wiring back and asserts
# that the check which is supposed to notice does notice.
# ---------------------------------------------------------------------------

def test_negative_control_the_power_up_clear_check_can_actually_fail(graph):
    """ROUND 2's CHECK THAT COULD NOT FAIL. `DOSE_PULSE`'s clock is `POR_N`, so the
    latch is driven LOW by the one clock edge of its life. Round 1 had that clock tied to
    `GND` and got its power-up LOW from the completion gate instead -- which stopped
    working the moment `HOMED` became a fourth input, because `HOMED` reads LOW at
    power-on by design. Round 2 fixed the circuit and added the assertion, and the
    assertion passed on the UN-fixed circuit as well: its one-loop settle produced a
    transient in which all four completion inputs read HIGH, the asynchronous reset
    latched Q LOW, and the model never recovered it. `Sim`'s two-phase settle is what
    makes this test able to fail; this is it failing."""
    broken = rewired(graph, {(dff_unit(graph, "DOSE_PULSE")[0],
                              dff_unit(graph, "DOSE_PULSE")[1]["C"]): "GND"})
    with pytest.raises(AssertionError, match="DOSE_PULSE is not LOW after power-on"):
        Bench(broken, ALIGNED_ON, park=False)


def test_negative_control_without_the_192_step_floor_a_ring_is_certified(graph):
    """Put round 2's index latch back -- `D` tied HIGH, so EVERY crossing is a revolution
    mark -- and the Critical returns exactly as the review measured it.

    The two mechanisms are INDEPENDENT, which this control has to work around rather than
    hide: the early-crossing trip reads `V_LT_192` and not `IDX_TICK`, so it still fires on
    a mid-rate ring even with the floor disconnected. Only a ring fast enough to reload `v`
    below the arming threshold isolates the floor.

    FIX ROUND 4 ADDED A THIRD INDEPENDENT MECHANISM AND THIS CONTROL FAILED BECAUSE OF IT,
    WHICH IS WORTH THE PARAGRAPH. With only the floor disconnected the ring is now refused
    anyway -- the direction samplers catch it, because it is a ring and every ring reverses.
    The control was therefore passing-by-accident in waiting: had it been written today it
    would have "confirmed" the floor while measuring something else entirely. So the
    samplers are disabled here TOO, which is what isolating the floor now means. That three
    mechanisms overlap on this case is the point rather than an inconvenience; a control
    that quietly passes because a NEWER mechanism caught the defect is the same failure as a
    check that cannot fail."""
    ref, m = dff_unit(graph, "IDX_TICK")
    broken = rewired(without_samplers(graph, *ALL_SAMPLERS), {(ref, m["D"]): "+5V"})
    # A FAST ring, deliberately: with every crossing honoured, `v` is reloaded before it
    # ever reaches the 32-step arming threshold, so the early-crossing trip never arms and
    # the floor is the only thing left that could refuse the dose. At a SLOWER ring the
    # two mechanisms overlap and this control would pass for the wrong reason -- which is
    # exactly the failure mode the whole round is about.
    assert certifies_a_ring(broken, 8), (
        "with every index crossing honoured, a rotor that turned nothing was NOT "
        "certified -- so this negative control no longer reproduces round 2's defect and "
        "the test above is no longer evidence of anything"
    )


def test_negative_control_without_the_early_crossing_trip_a_ring_is_certified(graph):
    """The floor alone is not enough, and this is why. Leave the 192-step floor in place
    but take the early-crossing detector off the stall latch, so a crossing below the
    floor is merely IGNORED rather than treated as a fault. A ring then simply waits:
    crossings keep arriving, the first one after `v` passes 192 is honoured, and the dose
    is certified. Ignoring the evidence is not the same as acting on it."""
    ref, m = dff_unit(graph, "STALL")
    broken = rewired(without_gl(graph), {(ref, m["S"]): "WD_TRIP_N"})
    assert certifies_a_ring(broken, 16), (
        "a ring was refused even with the early-crossing trip disconnected, so this "
        "control no longer isolates what that trip is for"
    )


def test_negative_control_without_the_completion_deadline_a_slow_ring_is_certified(graph):
    """Clock the watchdog from `STEP` alone, as round 2 did, and `v` freezes the instant
    the last commanded step is issued -- so the completion test waits for its final index
    crossing for ever. A rotor that wanders into the window a second later then reloads
    the counter and certifies the dose. `WD_CLK` is what puts a deadline on "late, not
    absent".

    FIX ROUND 4's SAMPLERS ARE DISABLED HERE TOO, for the same reason as the floor control
    above: with only the deadline removed a slow ring is now refused anyway, because it is
    still a ring and every ring reverses. Isolating the deadline means taking the newer
    mechanism out of the way first."""
    lo, _hi = counter_refs(graph)
    broken = rewired(without_samplers(graph, *ALL_SAMPLERS), {(lo, "5"): "STEP"})
    assert certifies_a_ring(broken, 600, idle_tail=800), (
        "a ring with a 600-step half-period was refused even with the watchdog clocked "
        "from STEP alone, so this control no longer isolates the deadline"
    )


def test_negative_control_without_the_direction_samplers_the_ring_returns(graph):
    """FIX ROUND 4's OWN CONTROL. Take the reverse trip off the stall latch -- put
    `STALL_S_N` back on `STALL_S_X`, which is round 3's wiring exactly -- and the ring at a
    half-period of 210 commanded steps is certified again, having turned nothing.

    That ring is the one round 3 shipped a passing test for, asserting it IS certified. So
    this control is also the regression proof that the round-3 residual was real and that
    this round's fix is what removed it, rather than some other edit having moved the band
    somewhere the new tests do not look."""
    ref, pins = gate_pins(graph, "STALL_S_N")
    broken = rewired(without_gl(graph), {(ref, p): "STALL_S_X" for p in pins})
    assert certifies_a_ring(broken, 210), (
        "with the reverse trip disconnected a ring that turned nothing was still refused, "
        "so this control no longer isolates what the direction samplers are for"
    )
    assert not certifies_a_ring(graph, 210), "and with it connected, it is refused"


@pytest.mark.parametrize("rest_offset", [0.0, 1.0, 2.0])
def test_negative_control_arming_the_samplers_on_dose_active_misses_the_tail(
        graph, rest_offset):
    """THE FIRST OF TWO THINGS I GOT WRONG ABOUT `REV_ARM` BEFORE MEASURING, kept as a
    test because the wrong version looks completely reasonable.

    Arming the samplers on `DOSE_ACTIVE` -- "watch the direction while the dose is
    running" -- is the obvious choice and it leaves the hole open. The crossing that
    certifies a ring routinely lands in the TAIL, after the last commanded step and after
    `DOSE_ACTIVE` has fallen: the whole point of the completion deadline is that the board
    waits there for a late crossing. A sampler cleared at that moment cannot see the
    reversal that produced the crossing it is waiting for. Measured: with `REV_ARM` on
    `DOSE_ACTIVE`, rings that the placed board refuses are certified again."""
    ref, pins = gate_pins(graph, "REV_ARM")
    broken = rewired(without_gl(graph), {(ref, p): "DOSE_ACTIVE" for p in pins})
    blind = [h for h in (200, 210, 220)
             if certifies_a_ring(broken, h, amplitude=0.5, rest_offset=rest_offset)]
    if rest_offset == 1.0:
        assert blind, (
            "arming on DOSE_ACTIVE alone no longer lets a ring through, so this control "
            "no longer shows why the arm is DOSE_PULSE"
        )
    for h in blind:
        assert not certifies_a_ring(graph, h, amplitude=0.5, rest_offset=rest_offset), (
            f"the placed board certifies the same ring (half-period {h}), so the arming "
            f"term is not what separates them"
        )


def test_negative_control_arming_the_samplers_without_the_park_term_breaks_a_mid_dose_purge(
        graph):
    """THE SECOND ONE, AND I HAD THE MECHANISM WRONG UNTIL THE SWEEP SAID SO -- which is
    recorded here rather than quietly corrected, because the wrong version is the more
    plausible-sounding of the two.

    WHAT I WROTE FIRST, AND WHY IT IS FALSE. "`REV_ARM = AND(DOSE_PULSE, PARK_N)`; drop the
    `PARK_N` term and a PURGE breaks, because a purge's park is a deliberate reverse and the
    line goes HIGH partway through any park longer than 96 commanded steps." The first half
    is right and the second is not. During a STANDALONE park `DOSE_ACTIVE` is LOW, which
    asserts `MOVED`'s `~RD` while `IDX_FRESH` asserts its `~SD`, and 74HC74 Table 3's
    both-inputs-LOW row then gives Q-bar = H -- so `DOSE_PULSE`'s own `~SD` is NOT asserted,
    the line stays LOW, and the samplers are disarmed whether or not `PARK_N` is in the
    term. Measured: with the term removed, no standalone purge at any release phase latches
    anything. The control failed and the claim was wrong.

    WHAT IT IS ACTUALLY FOR, measured. The line can be HIGH with `PARK` set only while
    `DOSE_ACTIVE` is also HIGH -- i.e. a button pressed DURING a dose, where `DA_N` LOW
    holds the completion gate off and `MOVED` is already set. A mid-flight PURGE is then a
    deliberate reverse with the witness line HIGH, and without `PARK_N` the samplers latch a
    stall on it; `STALL` clears `PARK`, and the purge's park is aborted off the index.
    THAT case needed a second correction before it could be seen at all: round 3's
    `prime_at` never moved the head, it only pressed the button, so a mid-flight PURGE
    modelled that way is a purge that does not purge. `Bench.dose(purge_at=...)` runs the
    head in the board's own `DIR` for as long as the button or its park holds the step
    train, and accumulates that motion on top of the dose trajectory.

    FIX ROUND 5 -- THE MECHANISM ABOVE IS RIGHT AND THIS TEST WAS MEASURING THE WRONG
    THING, WHICH IS WORTH MORE THAN THE RESULT. Round 4 compared `(STALL, fall is not
    None)` between the two boards and found a difference only because the dose window was
    wall-clock: `Bench.dose()` drove `DOSE_ACTIVE` for 200N WALL-CLOCK steps, so the dose
    "ended" while the park was still running and the comparison was made on a timeline the
    board cannot produce. Counted the way the board counts it -- `GATED_STEP` is frozen
    while `ARM` is LOW, so a button press STOPS the dose counter -- **0 of 8 purge points
    separate the two boards on that pair**. BOTH latch a stall, and on the placed board it
    is the EARLY-CROSSING trip doing it, which is the correct response to a dose somebody
    purged in mid-flight.
    WHAT SEPARATES THEM IS THE PARK, which is what the claim was always about: with
    `PARK_N` the purge's index park runs 49-199 commanded steps and ends ON the index;
    without it the samplers fire on the purge's own deliberate reverse, `STALL` clears
    `PARK`, and the park is aborted after the 10 steps of the button hold, leaving the head
    80 to 720 quadrature counts from the index. 10 of 10 purge points separate them on
    that, at N = 1, 2 and 4.

    TASK 9d STEP 8g: (4, 500) REPLACES (4, 400), and `PARK_N` IS NOT LOW FOR THE WHOLE OF A
    HELD BUTTON. Step 400 of a four-revolution dose is a revolution boundary, and a purge
    pressed within a step of an honoured crossing and held for 10 steps carries the rotor
    back across the window from above. There, while the button holds `PARK`'s ~SD LOW, the
    honoured `IDX_TICK` pulls its ~RD LOW too, 74HC74 Table 3's both-LOW row drives
    `PARK_N` HIGH, the samplers are armed, the purge's own reverse count out of the
    window's lower edge latches `STALL`, and the placed board aborts its park exactly as the
    board without `PARK_N` does:
    `test_a_mid_dose_purge_held_back_through_the_index_window_aborts_its_own_park`. Whether
    this harness reaches that at the boundary depends on the rotor's lag (Step 8g's review:
    at most lags from 0 to 31 sub-ticks it does), and a real rotor lags, so a press at a
    revolution boundary reaches it at most lags. Step 500 is half a revolution from any
    crossing, and Step 8g fix round 1's lag check (`lag_i1.py`) measured every point here
    parking on the placed board and aborting without `PARK_N` at every lag from 0 to 31
    sub-ticks. So this test's claim is "PARK_N
    keeps a mid-dose purge's park running unless the purge itself carries the rotor back
    through the window", and every point here is off that. (Step 8g first moved the rest
    offset to 0.5 instead, on a reason the lag measurement showed false.)

    STEP 9p FIX ROUND 1 (ruling R-L103): THE PRESS NOW ENDS THE DOSE, so `DOSE_ACTIVE` no longer
    holds `REV_ARM_EN` up through a mid-dose purge. Measured on the placed board: at six of the
    eight points the board without `PARK_N` still aborts the purge's park after the 10-step hold,
    and the placed board parks on the index; at (1, 50) and (2, 250) both boards park on the index,
    because nothing is left to arm the samplers once the dose has ended. So the term stays
    load-bearing, at the six; the two are pinned as the same on both."""
    ref, pins = gate_pins(graph, "REV_ARM")
    broken = rewired(graph, {(ref, p): "DOSE_PULSE" for p in pins})
    placed_rows, without_rows = [], []
    for revolutions, purge_at in ((1, 50), (1, 150), (1, 195), (2, 100), (2, 250),
                                  (2, 395), (4, 500), (4, 700)):
        for board, rows in ((graph, placed_rows), (broken, without_rows)):
            bench = Bench(board, ALIGNED_ON)
            bench.dose(revolutions, purge_at=purge_at, idle_tail=300)
            assert bench.park_end_offset is not None, (
                f"N={revolutions} purge_at={purge_at}: no park ran at all, so this case "
                f"never reached the state it is aiming at (line HIGH, PARK set, head "
                f"running backwards)"
            )
            off = min(bench.park_end_offset, CPR - bench.park_end_offset)
            rows.append((revolutions, purge_at, bench.dose_park_steps, off))
    same = {(1, 50), (2, 250)}
    differs = [(a, b) for a, b in zip(placed_rows, without_rows) if a != b]
    assert {a[:2] for a, _ in differs} == {r[:2] for r in placed_rows} - same, (
        f"the points at which the PARK_N term changes a mid-dose purge moved: "
        f"{sorted(a[:2] for a, _ in differs)}; "
        f"{len(differs)} of {len(placed_rows)} mid-dose purges behaved differently "
        f"with the PARK_N term removed. Either the term has stopped being load-bearing -- "
        f"in which case `_place_witness()`'s claim for it is now wrong and should be "
        f"deleted along with the gate -- or this scenario no longer reaches the state it "
        f"is aiming at. Do not delete this test to make it pass"
    )
    for (n, at, steps_p, off_p), (_n, _at, steps_w, off_w) in zip(placed_rows,
                                                                  without_rows):
        if (n, at) in same:
            assert off_p <= COUNTS_PER_STEP and off_w <= COUNTS_PER_STEP
            continue
        assert off_p <= COUNTS_PER_STEP, (
            f"N={n} purge_at={at}: the PLACED board's purge park ended {off_p:.1f} counts "
            f"from the index after {steps_p} steps -- it is supposed to end ON it"
        )
        assert off_w > COUNTS_PER_STEP and steps_w < steps_p, (
            f"N={n} purge_at={at}: without PARK_N the park ran {steps_w} steps and ended "
            f"{off_w:.1f} counts from the index; the term is supposed to be what stops the "
            f"samplers firing on the purge's own reverse and aborting its park"
        )


def test_a_mid_dose_purge_held_back_through_the_index_window_aborts_its_own_park(graph):
    """PINNED, NOT ENDORSED (Task 9d Step 8g): a PURGE pressed DURING a dose, whose hold
    carries the rotor back through the index window from above, aborts its own park on the
    placed board -- and did before Step 8g's harness correction too, at the same points.

    THE MECHANISM, read out of the placed netlist. While a button is held, `PANEL_CLEAR`
    holds `PARK`'s ~SD LOW. Entering the window from above clocks `IDX_TICK` with
    `IDX_HONOUR` HIGH (`PARK_N` is LOW), so `PARK_R_N` = NOR(`IDX_TICK`, `STALL`, `POR`)
    takes `PARK`'s ~RD LOW as well, and 74HC74 Table 3's both-LOW row drives `PARK_N`
    HIGH. `REV_ARM` = AND(`REV_ARM_EN`, `PARK_N`) is then HIGH -- `DOSE_ACTIVE` holds
    `REV_ARM_EN` up for the whole of a mid-dose press -- so the purge's own reverse count
    out of the window's lower edge, one count later and usually before the next STEP edge
    acknowledges `IDX_TICK`, is sampled. `STALL` goes to its own both-LOW row
    (`RUN_PERMIT` is LOW), which keeps `PARK_R_N` LOW, which keeps `PARK_N` HIGH: the loop
    holds the samplers armed for the rest of the hold, and at release `STALL` sets and
    clears `PARK`. The park is aborted where the hold left the head.

    IT IS NOT RARE ON A ROTOR THAT LAGS. A purge pressed within the hold's distance after
    an honoured crossing -- at a revolution boundary, for instance -- carries the rotor back
    across the window from above in the same way. Step 8g's review ran a press at a
    revolution boundary (step 200 of 2 revolutions, step 400 of 4) with the rotor answering
    0 to 31 sub-ticks late, and it aborted at most of those lags; a real rotor lags by its
    load angle. So a press at a revolution boundary reaches this at most lags (lags of 1-4
    sub-ticks at rest 0.0, and 0-2 and 31 at 0.5, still ran the park).

    WHY IT IS PINNED AND NOT FIXED HERE. It refuses; it cannot certify (`STALL` blocks
    the fall), and the dose it ends was purged in mid-flight and is refused anyway. The
    head is left off the index with `STALL` set, so the next dose is refused until a PRIME
    -- which premise P-PRIME-AFTER-PURGE says always follows a PURGE. It also means
    `PARK_N`'s claim ("the samplers are disarmed for a park") has an exception during a
    held button, which `test_negative_control_arming_the_samplers_without_the_park_term_breaks_a_mid_dose_purge`
    now states. If a later change makes these parks run, this test says so.

    STEP 9p FIX ROUND 1 (ruling R-L103): the press now ends the dose, so `DOSE_ACTIVE` is LOW for
    the hold; the samplers are held armed through `NEAR` instead, set as the hold carries the
    rotor into `Z`, and the six parks still abort, measured. `DOSE_PULSE` falls at the press behind
    the closed gate, off the witness line, so the refusal is asserted as "no fall with the gate
    open"."""
    aborted = []
    for revolutions, purge_at in ((2, 201), (2, 203), (2, 205), (2, 208), (4, 403),
                                  (4, 605)):
        bench = Bench(graph, ALIGNED_ON, rest_offset=3.0)
        _rise, fall, _turned = bench.dose(revolutions, purge_at=purge_at, idle_tail=100)
        off = min(bench.park_end_offset, CPR - bench.park_end_offset)
        # Since ruling R-L103 the press ends the dose, and DOSE_PULSE then falls behind the closed
        # gate, off the witness line: refused all the same.
        assert bench.abandoned_by == "button" and abs(bench.abandoned_at - purge_at) < 1.0
        assert (fall is None or bench.fall_gate_open is False) and bench.sim.net["STALL"], (
            f"N={revolutions} purge_at={purge_at}: a dose purged in mid-flight was not "
            f"refused (fall {fall}, STALL {bench.sim.net['STALL']})"
        )
        aborted.append(bench.dose_park_steps == 10 and off > COUNTS_PER_STEP)
    assert all(aborted), (
        f"a mid-dose purge held back through the index window now parks at "
        f"{aborted.count(False)} of {len(aborted)} points -- `PARK`'s both-LOW row no "
        f"longer arms the samplers during a held button. Update this test, the PARK_N "
        f"control's docstring and P-PRIME-AFTER-PURGE's RESULT to say what changed"
    )
    # The control: the same press four steps BEFORE the crossing, so the hold runs the
    # rotor away from the window and never reaches it. The park runs and ends on it.
    bench = Bench(graph, ALIGNED_ON, rest_offset=3.0)
    bench.dose(2, purge_at=196, idle_tail=300)     # the dose ends at the press (R-L103): the tail
                                                   # must outlast the park, ~186 steps
    off = min(bench.park_end_offset, CPR - bench.park_end_offset)
    assert bench.dose_park_steps > 100 and off <= COUNTS_PER_STEP, (
        f"the control purge, whose hold never reaches the window, ran a park of "
        f"{bench.dose_park_steps} steps ending {off:.2f} counts from the index"
    )


def test_negative_control_without_park_rev_a_purge_parks_forward(graph):
    """Put `DIR = NOT(PURGE_ACTIVE)` back and the head runs FORWARD for the whole of a
    purge's index park -- up to 200 uncounted commanded steps, 50 uL, into the line the
    operator has just emptied."""
    inv = [r for r in graph.comp_pins if graph.lib_id[r].endswith("74HC14")
           and "DIR" in {graph.pin_net[(r, p)] for p in graph.comp_pins[r]}]
    assert len(inv) == 1
    pin = [p for p in graph.comp_pins[inv[0]] if graph.pin_net[(inv[0], p)] == "PARK_REV"]
    assert len(pin) == 1, "DIR's inverter no longer reads PARK_REV"
    # Since NB, on the board without NEAR: a PURGE held from power-on does not park on NB
    # at all (`test_the_rest_offset_axis_is_real`'s docstring says why), and this control is
    # about DIR, which NEAR does not touch.
    broken = rewired(without_near(graph), {(inv[0], pin[0]): "PURGE_ACTIVE"})
    bench = Bench(broken, ALIGNED_ON, park=False)
    bench.prime(release_phase=0.4, purge=True)
    assert bench.park_travel > 0, (
        "with DIR back on PURGE_ACTIVE the purge park did not run forwards, so this "
        "control no longer reproduces the defect"
    )


def test_negative_control_without_the_button_clearing_the_watchdog_a_tap_strands_the_box(graph):
    """Take `WD_MR` back to bare `POR` -- round 2's wiring -- and a PRIME TAPPED after a
    faulted dose latches a stall a few steps into the park, clears `PARK` off the index,
    and leaves the box with a stale HIGH line that no dose can clear. Whether it does so
    depends on how long the operator happened to wait before pressing the button, because
    `v` is wherever the previous fault left it: the control sweeps that wait and asserts
    that at least one value strands the box. With the fix, none does -- the companion
    `test_a_tapped_prime_after_a_fault_recovers_the_box` sweeps the same axis."""
    lo, hi = counter_refs(graph)
    broken = rewired(graph, {(lo, "14"): "POR", (hi, "14"): "POR"})
    stranded = []
    for waited in (100, 150, 200, 250, 300, 350, 400, 450):
        bench = Bench(broken, ALIGNED_ON)
        _r, fall, _t = bench.dose(1, stall_at=50, idle_tail=waited)
        assert fall is None, "the stalled dose was certified"
        bench.prime(hold_steps=5)                     # a 5 ms tap
        if bench.sim.net["STALL"] or bench.sim.net["DOSE_PULSE"]:
            stranded.append(waited)
    assert stranded, (
        "with WD_MR back on bare POR no tapped prime stranded the box, so this control "
        "no longer reproduces the defect"
    )


# ---------------------------------------------------------------------------
# The two Importants of fix round 3, as behaviour
# ---------------------------------------------------------------------------

def test_a_purge_and_its_park_run_backwards_from_end_to_end(graph):
    """PURGE runs the head in reverse, and fix round 3 makes that include the index park
    it now ends with. Round 2's `DIR = NOT(PURGE_ACTIVE)` returned to the dose direction
    the instant the button came up, so the park then ran the head FORWARD for up to 200
    uncounted steps -- 50 uL into a line the operator had just deliberately emptied, and
    §8's "prime and purge can never contaminate the welfare count" was false in the one
    direction that matters.

    ROUND 2'S VERSION OF THIS TEST KEPT `direction = -1` THROUGH THE PARK BY HAND. It
    modelled a reverse park the board did not perform and asserted a behaviour the
    schematic contradicted -- the sixth instance of a check encoding the claim it was
    checking, in the test named for the case. The harness now reads `DIR` out of the
    simulated inverter at every step's STEP edge, as the translator latches it (on every
    sub-tick until Task 9d Step 8g), so it cannot do that again.

    THE DOSE AT THE END CERTIFIES HERE BECAUSE OF THE REST OFFSET, 0.5 (Task 9d Step 8g):
    at that offset the purge's last step ends inside the index window. At any offset of
    one count or more the purge leaves the rotor behind the window and the next healthy
    dose is refused -- the behaviour premise P-PRIME-AFTER-PURGE accepts, pinned in
    `test_p_prime_after_purge_a_healthy_dose_straight_after_a_purge_is_refused`.
    SINCE NB THIS IS A 5-STEP PURGE TAP AFTER THE SESSION's PRIME, at rest offset 0.5, for
    a board reason: until NB it was a PURGE held from power-on at rest 0.0, and on NB that
    one does not park (NEAR set at power-up latches STALL at power-on, and a hold through
    the index ends without its park), so it could not show the park's direction at all."""
    bench = Bench(graph, ALIGNED_ON, release_phase=0.37, rest_offset=0.5)
    parked = bench.prime(purge=True, hold_steps=5)
    assert parked <= STEPS_PER_REV + 2, f"the reverse park ran {parked} steps"
    assert bench.park_dirs <= {-1.0}, (
        f"the board drove DIR forward during a purge's park (directions seen: "
        f"{sorted(bench.park_dirs)}) -- that is uncounted delivery into a purged line"
    )
    assert bench.park_travel < 0, (
        f"the purge park moved the rotor {bench.park_travel:+.1f} quadrature counts; it "
        f"must run in the purge's own direction"
    )
    p = rest_phase(bench.shaft, bench.idx_start)
    assert p < 1.0 / STEPS_PER_REV or p > 1 - 1.0 / STEPS_PER_REV, (
        f"after a PURGE the rotor sits {p:.4f} revolutions from the index"
    )
    assert bench.sim.net["DIR"] is True, "DIR did not return forward when the park ended"
    rise, fall, turned = bench.dose(1)
    assert rise is not None and fall is not None and turned == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("waited", [100, 250, 400])
@pytest.mark.parametrize("tap_steps", [0, 1, 5, 20, 50, 150, 200])
def test_a_tapped_prime_after_a_fault_recovers_the_box(graph, tap_steps, waited):
    """§6.1 and NOTE10 both say the recovery from a latched fault is ONE PRIME. Round 2
    made that false: after a dose that stalled with `v` already near the 223 trip, a PRIME
    held for 5-20 ms tripped the stall a few steps into the park, `STALL` cleared `PARK`,
    and the head stopped OFF the index with the line stale-HIGH and the stall latched --
    a state in which no dose can complete, so the stated mitigation ("the next completed
    dose clears it") could not happen. Recovery needed the button HELD for up to 200 ms,
    which neither document says.

    `WD_MR` is the fix: either panel button clears the watchdog outright, so the stale
    line drops the moment the button goes down and the park that follows always has its
    full allowance to reach the index in."""
    bench = Bench(graph, ALIGNED_ON)
    _r, fall, _t = bench.dose(1, stall_at=50, idle_tail=waited)
    assert fall is None, "the stalled dose was certified"
    assert bench.sim.net["DOSE_PULSE"] is True, "the faulted dose left the line LOW"
    parked = bench.prime(hold_steps=tap_steps)
    assert bench.sim.net["STALL"] is False, (
        f"a {tap_steps}-step PRIME {waited} ms after the fault left a latched stall behind"
    )
    assert bench.sim.net["DOSE_PULSE"] is False, (
        f"a {tap_steps}-step PRIME {waited} ms after the fault left the line stale-HIGH"
    )
    assert parked <= 256, f"the park ran {parked} commanded steps"
    p = rest_phase(bench.shaft, bench.idx_start)
    assert p < 1.0 / STEPS_PER_REV or p > 1 - 1.0 / STEPS_PER_REV, (
        f"the park after a {tap_steps}-step tap left the rotor {p:.4f} rev off the index"
    )
    rise, fall, turned = bench.dose(1)
    assert rise is not None and fall is not None, (
        f"the dose after a {tap_steps}-step recovery PRIME did not complete"
    )
    assert turned == pytest.approx(1.0, abs=0.01)
