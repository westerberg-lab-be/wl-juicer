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
V_TRIP = 223                    # WD_HI TCU asserts at v = 223

SIM_PARTS = {"74HC86", "74LS27", "74LS20", "74HC74", "74HC193"}
WITNESS_NETS = {
    "ENC_XOR", "ENC_DIFF", "ENC_REF", "MOVED_N", "IDX_TICK", "IDX_TICK_N", "IDX_ACK_N",
    "IDX_FRESH", "WD_CARRY_N", "WD_TRIP_N", "WD_HI_Q3", "RUN_PERMIT", "PANEL_CLEAR",
    "PARK_R_N", "STALL", "STALL_N", "PARK", "PARK_N", "HOMED_N", "HOMED_OR_PARK",
    "DA_N", "DOSE_PULSE_RESET_N", "DOSE_PULSE",
}
GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
NOR3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
NAND4 = {1: ("1", "2", "4", "5", "6"), 2: ("9", "10", "12", "13", "8")}
DFF = {1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
       2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"}}
CTR_Q = ["3", "2", "6", "7"]    # Q0..Q3, 74HC193 Table 2
CTR_D = ["15", "1", "10", "9"]  # D0..D3


class Sim:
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
        assert len(self.pin) == 9, (
            f"expected the witness stage's nine devices, found {sorted(self.pin)} -- "
            f"if the stage was redesigned this file has to be read again, not just re-run"
        )
        counts = {p: sum(1 for r in self.part if self.part[r] == p) for p in SIM_PARTS}
        assert counts == {"74HC86": 1, "74HC74": 4, "74LS27": 1, "74LS20": 1,
                          "74HC193": 2}, (
            f"the witness stage is expected to be 1x74HC86 + 4x74HC74 + 1x74HC27 + "
            f"1x74HC20 + 2x74HC193; it is {counts}, so this file's device models may no "
            f"longer cover it"
        )
        self.net = {"+5V": True}
        self.ff, self.ffclk, self.ctr, self.ctrclk = {}, {}, {}, {}
        for ref, part in self.part.items():
            if part == "74HC74":
                # Deliberately the WRONG-for-safety power-up state on every flip-flop:
                # Q = 1. Every one of the eight is supposed to be driven to a defined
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

    def _settle(self):
        for _ in range(120):
            before = dict(self.net)
            for ref, part in self.part.items():
                have = self.pin[ref]
                if part == "74HC86":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) ^ self.g(ref, b))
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
                        set_n, reset_n = self.g(ref, m["S"]), self.g(ref, m["R"])
                        q, qn = self.ff[(ref, u)]
                        if not set_n and not reset_n:
                            q, qn = True, True          # datasheet Table 3, row 3
                        elif not set_n:
                            q, qn = True, False
                        elif not reset_n:
                            q, qn = False, True
                        self.ff[(ref, u)] = (q, qn)
                        if m["Q"] in have:
                            self.s(ref, m["Q"], q)
                        if m["QN"] in have:
                            self.s(ref, m["QN"], qn)
                elif part == "74HC193":
                    if self.g(ref, "14"):               # MR, asynchronous, overrides all
                        self.ctr[ref] = 0
                    elif not self.g(ref, "11"):         # PL, asynchronous parallel load
                        self.ctr[ref] = sum(
                            self.g(ref, d) << i for i, d in enumerate(CTR_D))
                    for i, qn in enumerate(CTR_Q):      # Q0..Q3 are real outputs
                        if qn in have:
                            self.s(ref, qn, bool(self.ctr[ref] >> i & 1))
                    if "12" in have:                    # TCU
                        self.s(ref, "12",
                               not (self.ctr[ref] == 15 and not self.g(ref, "5")))
            if self.net == before:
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


def encoder(position, idx_start, present=True):
    if not present:
        return False, False, False           # three 100k pull-downs, cable absent
    s = int(position) % CPR
    a, b = [(0, 0), (1, 0), (1, 1), (0, 1)][s % 4]
    return bool(a), bool(b), bool(((s - idx_start) % CPR) < IDX_WIDTH)


def rest_phase(shaft, idx_start):
    """Where the rotor is sitting, as a fraction of a revolution PAST the index. This is
    `p` in `_place_witness()`'s own closure, and the whole point of the index park is
    that it drives this to ~0 from wherever the operator let go."""
    return ((int(shaft) - idx_start) % CPR) / float(CPR)


class Bench:
    """One powered board plus one rotor, held across primes and doses so that back-to-back
    behaviour, a carried-over rotor phase and the index park are expressible rather than
    assumed away.

    `park=True` (the default) runs the start-of-session PRIME the board now needs: power
    on, hold PRIME, let go at `release_phase`, and let the board's own PARK latch take the
    head to the index. `park=False` leaves the board exactly as power-on left it, which is
    a state in which NO dose may be certified -- see
    `test_a_dose_before_the_first_prime_cannot_be_certified`.
    """

    def __init__(self, graph, idx_start, encoder_present=True, park=True,
                 release_phase=0.0, hold_revs=1.0):
        self.sim = Sim(graph)
        self.idx_start = idx_start
        self.present = encoder_present
        self.shaft = 0.0
        self.prime_active = False
        self.purge_active = False
        a, b, z = encoder(self.shaft, idx_start, encoder_present)
        self.sim.tick(POR=True, POR_N=False, DOSE_ACTIVE=False, STEP=False,
                      PRIME_ACTIVE=False, PURGE_ACTIVE=False,
                      ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z)
        self.sim.tick(POR=False, POR_N=True)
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
        if park:
            self.park_steps = self.prime(release_phase=release_phase, hold_revs=hold_revs)

    # -- primitives ----------------------------------------------------------
    def _sub(self, step_high, dose_active, advance):
        self.shaft += advance
        a, b, z = encoder(self.shaft, self.idx_start, self.present)
        self.sim.tick(STEP=step_high, ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                      DOSE_ACTIVE=dose_active,
                      PRIME_ACTIVE=self.prime_active, PURGE_ACTIVE=self.purge_active)
        return self.sim.net["DOSE_PULSE"]

    def _one_step(self, advance_per_sub):
        """One commanded step of the PRIME/PURGE bypass train: STEP HIGH for the first
        half of the period, LOW for the second, DOSE_ACTIVE low throughout."""
        for sub in range(NSUB):
            self._sub(sub < NSUB // 2, False, advance_per_sub)

    # -- operations ----------------------------------------------------------
    def prime(self, release_phase=0.0, hold_revs=1.0, purge=False, max_park=400):
        """Hold PRIME (or PURGE) until the rotor sits `release_phase` revolutions past the
        index, release it, then let the board's own PARK latch run the step train on.

        Returns the number of commanded steps the PARK itself ran for -- 0 if the release
        happened to land within one step of a crossing, up to a revolution otherwise, and
        `max_park` only if the park never ended, which is a failure.
        """
        direction = -1.0 if purge else 1.0
        per_sub = direction * COUNTS_PER_STEP / NSUB
        target = (self.idx_start + release_phase * CPR) % CPR
        delta = ((target - self.shaft) * direction) % CPR
        hold = int(round((delta + hold_revs * CPR) / COUNTS_PER_STEP))
        if purge:
            self.purge_active = True
        else:
            self.prime_active = True
        self.sim.tick(PRIME_ACTIVE=self.prime_active, PURGE_ACTIVE=self.purge_active)
        for _ in range(hold):
            self._one_step(per_sub)
        self.prime_active = self.purge_active = False
        self.sim.tick(PRIME_ACTIVE=False, PURGE_ACTIVE=False)
        parked = 0
        while self.sim.net["PARK"] and parked < max_park:
            self._one_step(per_sub)
            parked += 1
        return parked

    def dose(self, revolutions, stall_at=None, slip=0.0, idle_tail=300, coast=0.0,
             prime_at=None):
        """One dose. `stall_at` is the commanded step at which the rotor stops dead;
        `slip` is the fraction of commanded motion lost throughout; `coast` is extra
        rotation, in revolutions, the rotor makes during the idle tail AFTER the step
        train has stopped (a rotor settling out its load angle); `prime_at` is a commanded
        step at which somebody presses PRIME for 10 steps in the middle of the dose.

        Returns (rise, fall, turned): the two edges in commanded steps from this dose's
        start, and the rotation this dose produced, in revolutions."""
        start_shaft = self.shaft
        steps = revolutions * STEPS_PER_REV
        was_high = self.sim.net["DOSE_PULSE"]
        self.sim.tick(DOSE_ACTIVE=True)
        rise = fall = None
        coast_per_sub = coast * CPR / float(idle_tail * NSUB) if idle_tail else 0.0
        for step in range(1, steps + idle_tail + 1):
            in_dose = step <= steps
            if prime_at is not None:
                self.prime_active = prime_at <= step < prime_at + 10
            turning = in_dose and (stall_at is None or step < stall_at)
            for sub in range(NSUB):
                if turning:
                    adv = COUNTS_PER_STEP * (1.0 - slip) / NSUB
                elif in_dose:
                    adv = 0.0
                else:
                    adv = coast_per_sub
                # STEP stops when the dose does: `GATED_STEP` is cut by the same
                # latch reset that drops DOSE_ACTIVE (_place_control_logic()), and
                # PRIME/PURGE -- the only other STEP source -- is not held here except
                # where `prime_at` says so, in which case the bypass keeps it running.
                stepping = ((sub < NSUB // 2)
                            and (in_dose or self.prime_active or self.sim.net["PARK"]))
                high = self._sub(stepping, in_dose, adv)
                now = step - 1 + sub / NSUB
                if rise is None and high and not was_high:
                    rise = now
                elif (rise is not None or was_high) and fall is None and not high:
                    fall = now
        self.prime_active = False
        return rise, fall, (self.shaft - start_shaft) / CPR

    def idle(self, steps=50):
        """The 50 ms minimum LOW between dose pulses (§3.1): DOSE_ACTIVE low, no STEP."""
        for _ in range(steps):
            for _sub in range(NSUB):
                self._sub(False, False, 0.0)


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
    """The direct structural statement of round 1's C1 fix, unchanged at round 2:
    `ENCODER_Z` may reach exactly one pin on the board, the CLOCK of the index-edge latch.
    Any other connection -- a gate input, a counter's ~LOAD or MR -- would be reading the
    index as a level, which is what let a commissioned board hold its stall watchdog
    permanently reset. Note that the park's own clear term is `IDX_TICK`, the latched
    EDGE, and not `Z`: that is what this test is here to keep true."""
    consumers = sorted((ref, pin) for (ref, pin), net in graph.pin_net.items()
                       if net == "ENCODER_Z")
    active = [(r, p) for r, p in consumers
              if graph.lib_id[r].split(":", 1)[1] in SIM_PARTS]
    assert len(active) == 1, (
        f"ENCODER_Z reaches {active} -- it must reach exactly one active-device pin"
    )
    ref, pin = active[0]
    assert graph.lib_id[ref].split(":", 1)[1] == "74HC74" and pin == DFF[1]["C"], (
        f"ENCODER_Z lands on {graph.lib_id[ref]} pin {pin}, not a 74HC74 clock input"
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


def test_a_purge_parks_the_same_way_running_backwards(graph):
    """PURGE runs the head in reverse (`DIR = NOT PURGE_ACTIVE`). The witness stage is
    direction-blind by construction -- it sees index crossings, not a sign -- so the park
    has to work identically, and the rotor has to end on the index from the other side."""
    bench = Bench(graph, ALIGNED_ON, park=False)
    parked = bench.prime(release_phase=0.4, purge=True)
    assert parked <= STEPS_PER_REV + 2, f"the reverse park ran {parked} steps"
    p = rest_phase(bench.shaft, bench.idx_start)
    assert p < 1.0 / STEPS_PER_REV or p > 1 - 1.0 / STEPS_PER_REV, (
        f"after a PURGE the rotor sits {p:.4f} revolutions from the index"
    )
    rise, fall, turned = bench.dose(1)
    assert rise is not None and fall is not None and turned == pytest.approx(1.0, abs=0.01)


def test_a_park_with_a_dead_encoder_stops_on_the_watchdog_instead_of_running_forever(graph):
    """The one thing that could have made the park worse than the problem it solves: a
    park whose terminating crossing never arrives. The stall latch is the bound -- 223
    commanded steps without an index, `STALL` clears `PARK`, the head stops, and the
    latched stall is the correct report rather than a puddle on the bench."""
    bench = Bench(graph, ALIGNED_ON, encoder_present=False, park=False)
    parked = bench.prime(release_phase=0.0, hold_revs=0.0, max_park=600)
    assert parked < 600, "the park never ended -- with no encoder it would run the head dry"
    # 255, not 223, and the difference is worth stating rather than rounding away: MR is
    # tied to POR, so at power-up both counters read 0000 instead of the (h=2, 0) preset
    # an index crossing loads, and TCU is therefore 2 nibbles -- 32 commanded steps --
    # further off. It applies only before the first crossing of a board's life, it is the
    # price of a DETERMINISTIC power-up rather than a bounded-undefined one, and it cannot
    # reach the closure: a dose needs HOMED, HOMED needs a crossing, and that crossing
    # loads the preset.
    assert parked <= 255 + 2, (
        f"the park ran {parked} commanded steps. Before the first index crossing of a "
        f"board's life the trip sits at 255 rather than {V_TRIP}, because POR clears the "
        f"counters rather than loading their preset; after any crossing it is {V_TRIP}"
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


def test_the_under_delivery_bound_is_zero_across_the_whole_legal_range(graph):
    """The bound §6.1 states, measured rather than asserted, over the axes that matter.

    ROUND 1's VERSION OF THIS SWEEP RETURNED 0.0000% ON A CIRCUIT THAT CERTIFIED 46.5%.
    It swept N, stall point, slip and index alignment -- and no rest phase, because its
    two alignments were 1/1600 of a revolution apart. The axis added here is the PRIME
    RELEASE PHASE, which is how a real box acquires a rest phase, and it is swept across
    the whole circle. If a future edit deletes it, `test_the_release_phase_sweep_is_
    actually_a_circle` fails first."""
    worst = 0.0
    worst_case = None
    runs = 0
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for release_phase in (0.0, 0.25, 0.47, 0.62, 0.90):
            for revolutions in (1, 2, 3, 4):
                bench = Bench(graph, idx_start, release_phase=release_phase)
                steps = revolutions * STEPS_PER_REV
                stalls = [None, 1, steps // 2, steps - 5]
                stalls += [r * STEPS_PER_REV + 1 for r in range(1, revolutions)]
                for stall_at in stalls:
                    for slip in (0.0, 0.01, 0.05):
                        _r, fall, turned = bench.dose(
                            revolutions, stall_at=stall_at, slip=slip, idle_tail=120)
                        runs += 1
                        if fall is None:
                            bench.prime(release_phase=release_phase, hold_revs=0.0)
                            continue
                        shortfall = (revolutions - turned) / revolutions
                        if shortfall > worst:
                            worst, worst_case = shortfall, (
                                idx_start, release_phase, revolutions, stall_at, slip,
                                turned)
    assert runs >= 400, f"the sweep shrank to {runs} configurations"
    assert worst <= 0.0001, (
        f"the largest under-delivery certified as a complete dose is {100 * worst:.2f}% "
        f"(idx_start, release_phase, N, stall_at, slip, revolutions turned) = {worst_case}"
    )
