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
`p ~ 0` -- they are one quadrature count apart, 1/1600 of a revolution -- so the 260-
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

WHAT IS DRIVEN FROM OUTSIDE. `POR`/`POR_N`, `DOSE_ACTIVE`, `STEP` and
`PRIME_ACTIVE`/`PURGE_ACTIVE` are produced off-stage (the sequencer's control row and its
shared Schmitt package), so this file drives them and models the one gate between them
that the park depends on: `STEP` runs while a button is held **or while the board's own
`PARK` latch is set**, which is `PRIME_BYPASS_STEP = AND(STEP_CLK, OR(PRIME_OR_PURGE,
PARK))`. That OR and that AND are real placed gates on the control row, not an assumption:
`test_the_park_latch_gates_the_prime_step_bypass` reads them out of the netlist, so the
harness cannot keep modelling a connection that the schematic has lost.
"""
import copy
import math
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import build_graph  # noqa: E402

PPR = 400                       # the AMT112S factory default
CPR = 4 * PPR                   # quadrature counts per revolution
STEPS_PER_REV = 200             # spec §5.2
COUNTS_PER_STEP = CPR / float(STEPS_PER_REV)
NSUB = 32                       # sub-ticks per commanded step; see module docstring
IDX_WIDTH = 1                   # one quadrature count (datasheet: index width I = P/2)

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

SIM_PARTS = {"74HC86", "74HC00", "74HC14", "74LS27", "74LS20", "74LS32", "74HC74",
             "74HC193"}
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
}
GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
NOR3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
NAND4 = {1: ("1", "2", "4", "5", "6"), 2: ("9", "10", "12", "13", "8")}
DFF = {1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
       2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"}}
CTR_Q = ["3", "2", "6", "7"]    # Q0..Q3, 74HC193 Table 2
CTR_D = ["15", "1", "10", "9"]  # D0..D3

# The devices the witness stage is expected to be built from, checked in Sim.__init__ so
# that a redesign forces this file to be read again rather than merely re-run.
# SIXTEEN devices, of which FOURTEEN are the witness stage. The other two are here because
# they carry a witness net and the model must therefore cover them -- and covering them is
# the point rather than an inconvenience:
#   * the shared 74HC14 inverter package, which produces DIR, PRIME_ACTIVE, PURGE_ACTIVE,
#     POR and POR_N. Modelling it is what lets the harness READ the park's direction out of
#     the schematic instead of supplying it.
#   * one of the control row's two 74LS32 OR packages, whose fourth unit is
#     OR(PRIME_OR_PURGE, PARK) -- the park's own step bypass.
EXPECTED_PARTS = {"74HC86": 1, "74HC74": 5, "74LS27": 1, "74LS20": 2,
                  "74HC00": 2, "74HC14": 1, "74LS32": 2, "74HC193": 2}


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
                # capture edge.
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
                elif part == "74HC14":
                    for a, y in INV6.values():
                        if y in have:
                            self.s(ref, y, not self.g(ref, a))
                elif part == "74LS27":
                    for a, b, c, y in NOR3.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) or self.g(ref, b)
                                                or self.g(ref, c)))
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
        self.net.update(inputs)
        self._settle()
        for _ in range(12):
            if not self._clocks():
                break
            self._settle()
        return self.net["DOSE_PULSE"]


def encoder(position, idx_start, present=True, idx_width=IDX_WIDTH):
    """A, B and Z from a shaft angle. `idx_width` is a PREMISE (P-INDEX) rather than a
    constant of nature: the AMT112S datasheet's own `I = P/2` makes the index exactly one
    quadrature count wide, and `test_p_index_a_wider_index_window_changes_nothing`
    violates that to show what the stage does and does not depend on it for."""
    if not present:
        return False, False, False           # three 100k pull-downs, cable absent
    s = int(position) % CPR
    a, b = [(0, 0), (1, 0), (1, 1), (0, 1)][s % 4]
    return bool(a), bool(b), bool(((s - idx_start) % CPR) < idx_width)


def rest_phase(shaft, idx_start):
    """Where the rotor is sitting, as a fraction of a revolution PAST the index. This is
    `p` in `_place_witness()`'s own closure, and the whole point of the index park is
    that it drives this to ~0 from wherever the operator let go."""
    return ((int(shaft) - idx_start) % CPR) / float(CPR)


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
    than supplied. The rotor turns whichever way `DIR` says at that instant, so a park's
    direction is the board's decision and not this file's opinion of it.
    """

    def __init__(self, graph, idx_start, encoder_present=True, park=True,
                 release_phase=0.0, hold_revs=1.0, idx_width=IDX_WIDTH):
        self.sim = Sim(graph)
        self.idx_start = idx_start
        self.present = encoder_present
        self.idx_width = idx_width
        self.shaft = 0.0
        self.prime_raw = True          # switch node idles HIGH (10k pull-up)
        self.purge_raw = True
        a, b, z = encoder(self.shaft, idx_start, encoder_present, idx_width)
        self.sim.tick(POR_RC_RAW=False, DOSE_ACTIVE=False, STEP=False, STEP_CLK=False,
                      PRIME_RAW=True, PURGE_RAW=True,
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
        if park:
            self.park_steps = self.prime(release_phase=release_phase, hold_revs=hold_revs)

    # -- primitives ----------------------------------------------------------
    @property
    def direction(self):
        """+1 or -1, READ OUT OF THE BOARD. `DIR` HIGH is the dose (forward) direction."""
        return 1.0 if self.sim.net["DIR"] else -1.0

    def _sub(self, clk_high, gated, dose_active, shaft):
        """One sub-tick. `clk_high` is the FREE-RUNNING step clock -- it toggles whether
        or not the head is being driven, because the 74HC4060 does not stop -- and
        `gated` is whether this sheet's own AND/OR tree is letting it through to `STEP`.
        Fix round 3 needs the distinction: the watchdog's clock is
        `STEP OR (STEP_CLK AND DOSE_PULSE)`, so a harness that only ever drove `STEP`
        would silently remove the completion deadline it is supposed to be testing."""
        self.shaft = shaft
        a, b, z = encoder(self.shaft, self.idx_start, self.present, self.idx_width)
        self.sim.tick(STEP_CLK=clk_high, STEP=(clk_high and gated),
                      ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                      DOSE_ACTIVE=dose_active,
                      PRIME_RAW=self.prime_raw, PURGE_RAW=self.purge_raw)
        return self.sim.net["DOSE_PULSE"]

    def _one_step(self):
        """One commanded step of the PRIME/PURGE bypass train: STEP HIGH for the first
        half of the period, LOW for the second, DOSE_ACTIVE low throughout, the rotor
        following whichever direction the board is asking for."""
        for sub in range(NSUB):
            per_sub = self.direction * COUNTS_PER_STEP / NSUB
            self._sub(sub < NSUB // 2, True, False, self.shaft + per_sub)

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
            delta = ((target - self.shaft) * direction) % CPR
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
             coast=0.0, coast_steps=15, prime_at=None):
        """One dose. `rotor` is a trajectory (see the ROTOR TRAJECTORIES block above);
        when it is omitted the premise-keeping `rotor_uniform` is built from `stall_at`,
        `slip` and `coast`, which is exactly what every round-2 caller meant. `prime_at`
        is a commanded step at which somebody presses PRIME for 10 steps mid-dose.

        Returns (rise, fall, turned): the two edges in commanded steps from this dose's
        start, and the NET rotation this dose produced, in revolutions."""
        if rotor is None:
            rotor = rotor_uniform(revolutions, stall_at=stall_at, slip=slip, coast=coast,
                                  coast_steps=coast_steps)
        else:
            assert stall_at is None and slip == 0.0 and coast == 0.0, (
                "pass a trajectory or the uniform-rotor shorthand, not both"
            )
        start_shaft = self.shaft
        steps = revolutions * STEPS_PER_REV
        was_high = self.sim.net["DOSE_PULSE"]
        self.sim.tick(DOSE_ACTIVE=True)
        rise = fall = None
        for step in range(1, steps + idle_tail + 1):
            in_dose = step <= steps
            if prime_at is not None:
                self.prime_raw = not (prime_at <= step < prime_at + 10)
            for sub in range(NSUB):
                # STEP stops when the dose does: `GATED_STEP` is cut by the same
                # latch reset that drops DOSE_ACTIVE (_place_control_logic()), and
                # PRIME/PURGE -- the only other STEP source -- is not held here except
                # where `prime_at` says so, in which case the bypass keeps it running.
                gated = in_dose or not self.prime_raw or self.sim.net["PARK"]
                t = step - 1 + (sub + 1) / float(NSUB)
                high = self._sub(sub < NSUB // 2, gated, in_dose,
                                 start_shaft + rotor(t))
                now = step - 1 + sub / NSUB
                if rise is None and high and not was_high:
                    rise = now
                elif (rise is not None or was_high) and fall is None and not high:
                    fall = now
        self.prime_raw = True
        return rise, fall, (self.shaft - start_shaft) / CPR

    def idle(self, steps=50):
        """The 50 ms minimum LOW between dose pulses (§3.1): DOSE_ACTIVE low, no STEP."""
        for _ in range(steps):
            for sub in range(NSUB):
                self._sub(sub < NSUB // 2, False, False, self.shaft)

    def turn_by_hand(self, revolutions):
        """PREMISE P-POWERED, VIOLATED. Every bound in the closure rests on the rotor
        being under power and therefore unable to lead the commanded phase. A shaft
        somebody turns with the drive off is outside all of them, and
        `_place_witness()`'s "WHAT THIS DOES NOT CERTIFY" says so. This exists so that
        statement is a measured one."""
        target = self.shaft + revolutions * CPR
        n = max(int(abs(revolutions) * CPR * 4), 1)
        for i in range(1, n + 1):
            self._sub(i % 2 == 0, False, False,
                      self.shaft + (target - self.shaft) / (n - i + 1))


@pytest.fixture(scope="module")
def graph():
    return build_graph()


def run_dose(graph, revolutions, idx_start, **kw):
    bench_kw = {k: kw.pop(k) for k in ("encoder_present", "park", "release_phase",
                                       "hold_revs") if k in kw}
    return Bench(graph, idx_start, **bench_kw).dose(revolutions, **kw)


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
    not a neighbourhood of zero: round 1's sweep ran two points 1/1600 of a revolution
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


def test_nothing_in_the_placed_stage_reads_the_index_as_a_level(graph):
    """Round 1's C1 fix, restated as the PROPERTY rather than as a proxy for it. Every
    active-device pin `ENCODER_Z` reaches must be a 74HC74 CLOCK input, so only its
    RISING EDGE is ever observed and the level standing at a dose start is invisible to
    every gate downstream. Reading the index as a LEVEL is what let a correctly
    commissioned board hold its stall watchdog permanently reset.

    FIX ROUND 3 CHANGED THE COUNT FROM ONE PIN TO TWO, AND WEAKENED NOTHING. There are
    now two index latches -- `IDX_TICK`, which sets only when the crossing is honoured as
    a revolution mark, and `IDX_RAW`, which sets on every crossing so that an unhonoured
    one can be treated as a fault -- and both are clocked by `Z`. "Exactly one pin" was
    always a stand-in for "nothing reads it as a level"; this is the statement itself,
    and it is the stronger of the two because it also constrains the pin that is added.
    The park's own clear term is `IDX_TICK`, the latched EDGE, and not `Z`: still true,
    and still what this test is here to keep true."""
    consumers = sorted((ref, pin) for (ref, pin), net in graph.pin_net.items()
                       if net == "ENCODER_Z")
    active = [(r, p) for r, p in consumers
              if graph.lib_id[r].split(":", 1)[1] in SIM_PARTS]
    assert len(active) == 2, (
        f"ENCODER_Z reaches {active} -- fix round 3 expects exactly the two index latches"
    )
    for ref, pin in active:
        part = graph.lib_id[ref].split(":", 1)[1]
        clocks = {DFF[u]["C"] for u in DFF}
        assert part == "74HC74" and pin in clocks, (
            f"ENCODER_Z lands on {graph.lib_id[ref]} pin {pin}, which is not a 74HC74 "
            f"clock input -- something is reading the index as a level"
        )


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
    assert (part, gate_ins) == ("74LS08", ["PARK_N", "RUN_PERMIT"]), (
        f"ARM's other term is {part}{tuple(gate_ins)}, so either the park no longer "
        f"disarms the box or the PRIME/PURGE/POR term has been lost"
    )


def test_the_completion_gate_requires_the_dose_to_have_started_at_the_index(graph):
    """The one-line structural statement of the fix: `HOMED` is a term of the gate that
    resets `DOSE_PULSE`. Without it the fall is a claim about where the rotor STOPPED
    relative to the index, which bounds how far it turned only if it also STARTED
    there."""
    part, ins = _driver(graph, "DOSE_PULSE_RESET_N")
    assert (part, ins) == ("74LS20", ["DA_N", "HOMED_OR_PARK", "IDX_FRESH", "STALL_N"]), (
        f"the completion gate is {part}{tuple(ins)} -- fix round 2 requires all four "
        f"terms, on a 4-input NAND, and the HOMED one closes the phase hole"
    )
    part, ins = _driver(graph, "HOMED_OR_PARK")
    assert (part, ins) == ("74LS20", ["+5V", "+5V", "HOMED_N", "PARK_N"]), (
        f"HOMED_OR_PARK is {part}{tuple(ins)}. It must be exactly NAND(HOMED_N, PARK_N) "
        f"-- De Morgan for HOMED OR PARK. The PARK half only ever matters between doses "
        f"(DA_N blocks the gate while one is running); it is what lets a PRIME clear a "
        f"stale fault, which round 1 got for free and HOMED would otherwise have taken "
        f"away"
    )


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
    assert (part, ins) == ("74HC00", ["PARK_N", "V_LT_192"]), (
        f"IDX_HONOUR is {part}{tuple(ins)}; it must be NAND(V_LT_192, PARK_N), i.e. "
        f"(v >= {V_FLOOR}) OR (a park is running)"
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
    part, ins = _driver(graph, "STALL_S_N")
    assert (part, ins) == ("74HC00", ["STALL_S_X", "STALL_S_X"])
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
    assert fall == pytest.approx(steps, abs=1.0), (
        f"N={revolutions}: fell at step {fall}, expected the last commanded step ({steps})"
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
    rise, fall, _ = run_dose(graph, 1, idx_start, encoder_present=False, park=False)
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
        assert fall == pytest.approx(STEPS_PER_REV, abs=1.0), f"dose {i + 1} fell at {fall}"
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
    assert fall == pytest.approx(revolutions * STEPS_PER_REV, abs=1.0)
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
    bench = Bench(graph, idx_start, park=False)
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
    is the start-of-session operation anyway."""
    rise, fall, turned = run_dose(graph, 1, ALIGNED_ON, park=False)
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
    the remainder of the dose in flight."""
    bench = Bench(graph, ALIGNED_ON)
    rise, fall, turned = bench.dose(2, prime_at=150)
    assert rise is not None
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


def test_the_under_delivery_bound_is_zero_for_every_forward_trajectory(graph):
    """The bound §6.1 states, measured rather than asserted, over the axes that matter --
    AND, since fix round 3, split honestly in two, because the two halves are no longer
    the same claim.

    THE HISTORY OF THIS SWEEP IS THE HISTORY OF THE TASK. Round 1's version returned
    0.0000% on a circuit that certified 46.5%: it swept N, stall point, slip and index
    alignment and had no REST PHASE axis, because its two alignments were 1/1600 of a
    revolution apart. Round 2 added the prime release phase and returned 0.0000% on a
    circuit that certified 100%: it had no axis on which the rotor could move BACKWARDS,
    and no DIRECTION axis either -- every prime in it ran forwards.

    Fix round 3 adds both, and they are asserted as axes rather than merely used:
      * the PRIMING OPERATION -- PRIME (forward) and PURGE (reverse), so a dose that
        follows a purge's own reverse park is covered;
      * the ROTOR TRAJECTORY -- uniform, and RINGING.
    `test_the_release_phase_sweep_is_actually_a_circle` and
    `test_the_ring_sweep_has_both_sides_of_the_blind_band` fail first if either is
    collapsed.

    WHY TWO ASSERTIONS AND NOT ONE. The 0% claim is a claim about rotors for which
    P-FORWARD holds -- ones that do not reverse across the index. It is FALSE as a claim
    about ringing rotors and always will be, because of P-RING: a ring one of whose
    crossings lands in the honest [192, 223] acceptance band, with none in [32, 192), is
    indistinguishable from a revolution by index timing alone. Writing one assertion over
    both families would have forced a choice between a green suite and a true statement,
    and round 2 is what that choice looks like from the other side.

    THE SECOND ASSERTION IS A BUDGET, NOT A ZERO. It pins how many of these configurations
    are blind so the residual cannot grow silently; `test_p_ring_...` pins that it still
    exists at all."""
    worst = 0.0
    worst_case = None
    blind = []
    runs = 0
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for release_phase in (0.0, 0.25, 0.47, 0.62, 0.90):
            for purge in (False, True):
                for revolutions in (1, 2, 3, 4):
                    bench = Bench(graph, idx_start, park=False)
                    bench.prime(release_phase=release_phase, purge=purge)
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
                        for slip in (0.0, 0.01, 0.05):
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
    assert runs >= 1400, f"the sweep shrank to {runs} configurations"
    assert worst <= 0.0001, (
        f"the largest under-delivery certified as a complete dose, among rotors that do "
        f"not reverse across the index, is {100 * worst:.2f}% "
        f"(idx_start, release_phase, purge, N, stall_at, slip, revolutions turned) = "
        f"{worst_case}"
    )
    # RING_BLIND_BUDGET, RING_PERIODS_CAUGHT and RING_BLIND_LO/HI are defined with the
    # premise tests further down, next to the measurement that produced them.
    assert len(blind) <= RING_BLIND_BUDGET, (
        f"{len(blind)} of {runs} configurations are P-RING blind spots, up from the "
        f"{RING_BLIND_BUDGET} measured at fix round 3. The residual has GROWN -- read "
        f"`_place_witness()`'s P-RING entry before assuming this is a test to retune:\n  "
        + "\n  ".join(str(b) for b in blind[:12])
    )


def test_the_ring_sweep_has_both_sides_of_the_blind_band(graph):
    """THE AXIS FIX ROUND 3 ADDED, guarded the same way the other two are. A ring sweep
    that only visited half-periods inside the blind band would report nothing; one that
    only visited fast rings would miss the slow ones the completion deadline catches.
    Both ends have to be in it."""
    assert min(RING_PERIODS_CAUGHT) <= 4, "the ring sweep has no fast rings in it"
    assert max(RING_PERIODS_CAUGHT) >= 600, "the ring sweep has no slow rings in it"
    assert any(p < RING_BLIND_LO for p in RING_PERIODS_CAUGHT)
    assert any(p > RING_BLIND_HI for p in RING_PERIODS_CAUGHT)
    assert not any(RING_BLIND_LO <= p <= RING_BLIND_HI for p in RING_PERIODS_CAUGHT), (
        "a half-period inside the documented blind band is in the CAUGHT list; either "
        "the band has moved or the list is wrong, and either way one of them is a lie"
    )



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


def certifies_a_ring(graph, half_period, amplitude=8.0, revolutions=1, jam_at=1,
                     idx_start=ALIGNED_ON, idle_tail=260):
    """Does this (possibly sabotaged) board certify a dose in which the rotor jammed at
    `jam_at` and merely oscillated about the index from then on?"""
    bench = Bench(graph, idx_start, release_phase=0.37)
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

RING_PERIODS_CAUGHT = [1, 2, 4, 8, 16, 32, 64, 96, 128, 160, 176,
                       256, 300, 400, 600, 800]
# The blind band, measured. See
# `test_p_ring_a_ring_inside_the_honest_revolution_band_is_still_certified`.
#
# AND THE BUDGET FOR THE UNDER-DELIVERY SWEEP. Measured at fix round 3: 10 of that
# sweep's 2280 configurations are P-RING blind spots, and all ten are the SAME ring --
# N = 1, jammed at the first step, half-period 160 commanded steps -- run after a PURGE,
# at every release phase and both alignments. The prime-parked runs of the identical
# trajectory are all refused. That is the offset sensitivity isolated: the trajectory is
# not what decides it, WHERE INSIDE ONE COMMANDED STEP THE PARK LEFT THE ROTOR is, and
# the purge's reverse park leaves a different sub-count offset from the prime's forward
# one. Two of those ten are also the same rotor motion as their slip = 0.0 neighbours,
# which are refused: with a jam at step 1 there is no pre-jam motion for `slip` to scale,
# so the two are byte-identical trajectories separated only by the state the previous
# dose's recovery prime left behind.
RING_BLIND_LO, RING_BLIND_HI = 184, 240
RING_BLIND_BUDGET = 10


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


def test_p_ring_a_ring_inside_the_honest_revolution_band_is_still_certified(graph):
    """PREMISE P-RING, VIOLATED -- AND THE BOARD IS FOOLED. The residual, pinned rather
    than claimed closed, and named as a premise because that is what it is.

    WHAT THE FIX BOUNDS UNCONDITIONALLY: the gap between two consecutive HONOURED
    crossings is at least 192 and at most 223 commanded steps, for every trajectory
    whatsoever. That is a property of the counter and two gates, not of the rotor.
    WHAT IT DOES NOT BOUND: the step from "K honoured crossings at legal gaps" to "K
    revolutions". Legal gaps are consistent with K revolutions; they do not imply them.

    A ring whose half-period lands where an honest revolution's index-to-index gap lands
    IS still certified, and no threshold choice can change that: the board's only
    phase-exact observation is "the rotor is at the index", an honest revolution puts 200
    commanded steps between two of those, and a rotor that crosses the index every ~200
    commanded steps without going anywhere puts exactly the same thing there. The
    acceptance band IS the lag budget; narrowing it to shrink the blind spot spends the
    tolerance that lets a lagging rotor complete.

    This test exists so the residual cannot silently WIDEN, so that nobody reads the
    tests above as "the ring attack is closed", and so that it fails loudly if the band
    ever MOVES. It is bounded, not closed. See `_place_witness()`'s own P-RING entry for
    why no threshold choice removes it, for what closing it would cost (a quadrature
    travel counter or a direction decode, either of which reintroduces a commissioning
    dependence), and for the bench measurement that would tell us whether the band is
    reachable on real hardware at all."""
    assert certifies_a_ring(graph, 210), (
        "the ring at a half-period of 210 commanded steps is no longer certified. That "
        "is an IMPROVEMENT, not a failure -- but it means the blind band has moved and "
        "this file's own statement of the residual is now wrong; re-measure it"
    )
    assert not certifies_a_ring(graph, RING_BLIND_LO - 8), "the blind band widened below"
    assert not certifies_a_ring(graph, RING_BLIND_HI + 16), "the blind band widened above"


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
    assert turned == pytest.approx(2.0, abs=0.01), "the trajectory under-delivered"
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
    assert turned == pytest.approx(1.0, abs=0.01), "the dose itself under-delivered"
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
    of it: a window up to eight counts wide (2 degrees at 400 PPR, wider than a full motor
    step) must leave both a healthy dose and a stalled one behaving exactly as they do at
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
    start = bench.shaft
    was_high = bench.sim.net["DOSE_PULSE"]
    bench.sim.tick(DOSE_ACTIVE=True)
    rise = fall = None
    for step in range(1, steps + 300 + 1):
        in_dose = step <= steps
        for sub in range(NSUB):
            adv = COUNTS_PER_STEP / NSUB if in_dose else 0.0
            high = bench._sub(sub < NSUB // 2, in_dose, in_dose, bench.shaft + adv)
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
    below the arming threshold isolates the floor."""
    ref, m = dff_unit(graph, "IDX_TICK")
    broken = rewired(graph, {(ref, m["D"]): "+5V"})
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
    broken = rewired(graph, {(ref, m["S"]): "WD_TRIP_N"})
    assert certifies_a_ring(broken, 16), (
        "a ring was refused even with the early-crossing trip disconnected, so this "
        "control no longer isolates what that trip is for"
    )


def test_negative_control_without_the_completion_deadline_a_slow_ring_is_certified(graph):
    """Clock the watchdog from `STEP` alone, as round 2 did, and `v` freezes the instant
    the last commanded step is issued -- so the completion test waits for its final index
    crossing for ever. A rotor that wanders into the window a second later then reloads
    the counter and certifies the dose. `WD_CLK` is what puts a deadline on "late, not
    absent"."""
    lo, _hi = counter_refs(graph)
    broken = rewired(graph, {(lo, "5"): "STEP"})
    assert certifies_a_ring(broken, 600, idle_tail=800), (
        "a ring with a 600-step half-period was refused even with the watchdog clocked "
        "from STEP alone, so this control no longer isolates the deadline"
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
    broken = rewired(graph, {(inv[0], pin[0]): "PURGE_ACTIVE"})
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
    simulated inverter on every sub-tick, so it cannot do that again."""
    bench = Bench(graph, ALIGNED_ON, park=False)
    parked = bench.prime(release_phase=0.4, purge=True)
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
