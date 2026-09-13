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
which leaves `ENCODER_Z` **LOW** at rest. §6.1 and the sheet's own NOTE10 instruct the
builder to put the window **ON** the rest angle, which leaves `ENCODER_Z` **HIGH** at rest
-- the opposite side of a one-count boundary, and the side on which the first build's
`STALL_R_N = NOR(ENCODER_Z, POR)` held the stall watchdog's reset asserted forever. The
suite therefore never once ran the configuration the design tells a builder to create, and
a defect that disabled the entire stall watchdog on every correctly commissioned board
passed it. That is the same shape of defect the whole task existed to fix: a check that
defines the property slightly differently from the thing it checks.

So every behavioural case below is parametrised over BOTH alignments, and
`test_the_two_alignments_are_actually_different` asserts that they still straddle that
boundary -- if someone collapses them, or redefines one to equal the other, that test
fails rather than the suite quietly shrinking back to one case.

WHAT IS SIMULATED. Every device and every connection is read out of this project's own
schematics (via `test_netlist.build_graph()`), so a change to the generator changes what
this file tests without anyone remembering to update it. Device behaviour comes from the
Nexperia datasheets `_place_witness()` cites:

  * 74HC86 Y = A XOR B; 74HC10 Y = NAND(A, B, C).
  * 74HC74 ("74HC74; 74HCT74", Rev. 9, 2 April 2024), positive-edge D flip-flop with
    asynchronous active-LOW set and reset. Table 3: nSD LOW -> Q=H; nRD LOW -> Q=L; BOTH
    LOW -> Q = H and Q-bar = H. That last row is not a curiosity here, it is load-bearing
    at power-on and again at the end of every dose.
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

POR_N IS AN INPUT HERE. It is produced off-stage by the sequencer sheet's shared Schmitt
package -- the exact complement of POR at one threshold crossing -- so this file drives it
rather than modelling that package.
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

# The two alignments every behavioural case below is run against. `p` is the rotor's REST
# PHASE: the fraction of a revolution it sits PAST the index when stopped, which is what
# the placed circuit's 96-commanded-step freshness threshold actually constrains.
ALIGNED_ON = 0                  # window ON the rest angle -- what §6.1/NOTE10 instruct.
#                                 Z is HIGH at rest. p = 0.
ALIGNED_BEFORE = CPR - 1        # window one count BEFORE the rest angle -- the ONLY case
#                                 the first build's tests modelled. Z is LOW at rest.
#                                 p = 1/CPR.
ALIGNMENTS = [
    pytest.param(ALIGNED_ON, id="window-on-rest-angle"),
    pytest.param(ALIGNED_BEFORE, id="window-before-rest-angle"),
]
# Two more, used only by the commissioning-band test: the circuit accepts any rest phase
# under 0.48 revolutions and faults outside it, and both halves of that are checked.
IN_BAND = int(0.75 * CPR)       # p = 0.25 -- inside the band
OUT_OF_BAND = int(0.30 * CPR)   # p = 0.70 -- outside it; must fault, never mis-certify

# Thresholds the placed counters implement, restated here so a failure message can name
# them. They are NOT inputs to the model -- the model reads them out of the schematic.
V_FRESH = 96                    # WD_HI Q3 asserts at v >= 96 commanded steps
V_TRIP = 223                    # WD_HI TCU asserts at v = 223

SIM_PARTS = {"74HC86", "74LS10", "74HC74", "74HC193"}
WITNESS_NETS = {
    "ENC_XOR", "ENC_DIFF", "ENC_REF", "MOVED_N", "IDX_TICK", "IDX_TICK_N", "IDX_ACK_N",
    "IDX_FRESH", "WD_CARRY_N", "WD_TRIP_N", "WD_HI_Q3", "STALL_CLR", "STALL_R_N",
    "STALL_N", "DA_N", "DOSE_PULSE_RESET_N", "DOSE_PULSE",
}
GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
NAND3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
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
        assert len(self.pin) == 7, (
            f"expected the witness stage's seven devices, found {sorted(self.pin)} -- "
            f"if the stage was redesigned this file has to be read again, not just re-run"
        )
        counters = sorted(r for r, p in self.part.items() if p == "74HC193")
        assert len(counters) == 2 and sum(
            1 for r in self.part if self.part[r] == "74HC74") == 3, (
            "the witness stage is expected to be 1x74HC86 + 3x74HC74 + 1x74HC10 + "
            "2x74HC193; it is not, so this file's device models may no longer cover it"
        )
        self.net = {"+5V": True}
        self.ff, self.ffclk, self.ctr, self.ctrclk = {}, {}, {}, {}
        for ref, part in self.part.items():
            if part == "74HC74":
                for u in (1, 2):
                    self.ff[(ref, u)] = (False, True)
                    self.ffclk[(ref, u)] = False
            elif part == "74HC193":
                self.ctr[ref], self.ctrclk[ref] = 0, False

    def g(self, ref, pin):
        return self.net.get(self.pin[ref][pin], False)

    def s(self, ref, pin, value):
        self.net[self.pin[ref][pin]] = value

    def _settle(self):
        for _ in range(80):
            before = dict(self.net)
            for ref, part in self.part.items():
                have = self.pin[ref]
                if part == "74HC86":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) ^ self.g(ref, b))
                elif part == "74LS10":
                    for a, b, c, y in NAND3.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) and self.g(ref, b)
                                                and self.g(ref, c)))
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


class Bench:
    """One powered board plus one rotor, held across doses so back-to-back behaviour and
    a carried-over rotor phase are expressible rather than assumed away."""

    def __init__(self, graph, idx_start, encoder_present=True):
        self.sim = Sim(graph)
        self.idx_start = idx_start
        self.present = encoder_present
        self.shaft = 0.0
        a, b, z = encoder(self.shaft, idx_start, encoder_present)
        self.sim.tick(POR=True, POR_N=False, DOSE_ACTIVE=False, STEP=False,
                      PRIME_RAW=True, PURGE_RAW=True,
                      ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z)
        self.sim.tick(POR=False, POR_N=True)
        assert self.sim.net["DOSE_PULSE"] is False, (
            "DOSE_PULSE is not LOW after power-on reset -- the armed-idle baseline of "
            "§2.2 is the whole basis of the dose/config encoding, and a board that comes "
            "up with it HIGH reads as a permanent fault once armed"
        )

    def _sub(self, step_high, dose_active, advance):
        self.shaft += advance
        a, b, z = encoder(self.shaft, self.idx_start, self.present)
        self.sim.tick(STEP=step_high, ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                      DOSE_ACTIVE=dose_active)
        return self.sim.net["DOSE_PULSE"]

    def dose(self, revolutions, stall_at=None, slip=0.0, idle_tail=300, coast=0.0):
        """One dose. `stall_at` is the commanded step at which the rotor stops dead;
        `slip` is the fraction of commanded motion lost throughout; `coast` is extra
        rotation, in revolutions, the rotor makes during the idle tail AFTER the step
        train has stopped (a rotor settling out its load angle).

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
                # PRIME/PURGE -- the only other STEP source -- is not held here. The
                # freezing of the freshness counter in the tail is therefore real
                # circuit behaviour, not a modelling convenience, and it is what lets a
                # late final crossing still complete the dose.
                high = self._sub((sub < NSUB // 2) and in_dose, in_dose, adv)
                now = step - 1 + sub / NSUB
                if rise is None and high and not was_high:
                    rise = now
                elif (rise is not None or was_high) and fall is None and not high:
                    fall = now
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
    return Bench(graph, idx_start, kw.pop("encoder_present", True)).dose(revolutions, **kw)


# ---------------------------------------------------------------------------
# The guard that makes the parametrisation hard to collapse
# ---------------------------------------------------------------------------

def test_the_two_alignments_are_actually_different():
    """`ALIGNED_ON` and `ALIGNED_BEFORE` are one quadrature count apart and sit on
    OPPOSITE sides of the boundary that decides whether `ENCODER_Z` is HIGH while the
    rotor is stopped. Every behavioural test below runs against both. If a future edit
    makes them agree -- or quietly drops one -- the suite stops covering the
    configuration §6.1 instructs a builder to create, which is exactly how the first
    build shipped a disabled stall watchdog."""
    _a, _b, z_on = encoder(0.0, ALIGNED_ON)
    _a, _b, z_before = encoder(0.0, ALIGNED_BEFORE)
    assert z_on is True, (
        "the ALIGNED_ON case no longer leaves ENCODER_Z HIGH at the rotor's rest angle, "
        "so it is no longer the configuration §6.1 and NOTE10 instruct"
    )
    assert z_before is False, (
        "the ALIGNED_BEFORE case no longer leaves ENCODER_Z LOW at rest, so the two "
        "parametrisations no longer straddle the boundary"
    )
    assert (ALIGNED_ON - ALIGNED_BEFORE) % CPR == IDX_WIDTH


def test_nothing_in_the_placed_stage_reads_the_index_as_a_level(graph):
    """The direct structural statement of the C1 fix: `ENCODER_Z` may reach exactly one
    pin on the board, the CLOCK of the index-edge latch. Any other connection -- a gate
    input, a counter's ~LOAD or MR -- would be reading the index as a level, which is what
    let a commissioned board hold its stall watchdog permanently reset."""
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

    `rotor never moves at all` IS THE C1 CASE. On the first build, at the alignment §6.1
    instructs (`ALIGNED_ON`), `STALL_R_N = NOR(ENCODER_Z, POR)` held the stall latch's
    reset asserted for the whole dose because Z is HIGH while the rotor sits in the index
    window -- so the line never rose at all and a seized head read as "armed, healthy,
    idle". Nothing reads Z as a level now; the freshness counter forces the line HIGH
    within 96 commanded steps instead.
    """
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
    """THE C2 CASE, and the worst one: the rotor completes a whole number of revolutions
    and then stops dead, which parks it exactly where a healthy dose would end.

    On the first build the fall required ONE index crossing, so this returned a
    perfectly normal-looking pulse of the commanded full length after delivering
    `at_rev/revolutions` of the dose -- 50% short at N=2, 75% short at N=4. With the zero
    aligned as §6.1 instructs, the rotor also stops INSIDE the index window here, so no
    test that looks at `Z` alone can tell this case from a completed dose either."""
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
    would deliver juice (or not) and record nothing at all."""
    rise, fall, _ = run_dose(graph, 1, idx_start, encoder_present=False)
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
    it, so dose n+1 starts from a reloaded counter with no carried-over debt."""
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
# The under-delivery bound, swept rather than argued
# ---------------------------------------------------------------------------

SLIPS = [0.0, 0.002, 0.005, 0.01, 0.02, 0.05, 0.10, 0.25]


@pytest.mark.parametrize("idx_start", ALIGNMENTS)
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
@pytest.mark.parametrize("slip", SLIPS)
def test_cumulative_slip_never_certifies_a_short_dose(graph, revolutions, slip,
                                                      idx_start):
    """Cumulative slip -- a rotor that keeps turning but loses ground, never actually
    stopping -- was the case the first build's stall watchdog could not see at all, and
    the case §6.1 recorded as a bound rather than closing. Swept here across every
    revolution count §4.2 permits.

    The claim is one-directional and that is the point: the pulse may fail to fall on a
    dose that was very nearly complete (fail-safe), but it may never fall on one that was
    not."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start, slip=slip)
    assert rise is not None, "a commanded dose produced no rising edge at all"
    if fall is not None:
        assert turned >= revolutions - 0.01, (
            f"N={revolutions}, slip={slip}: the pulse fell after {turned:.4f} "
            f"revolutions -- {100.0 * (revolutions - turned) / revolutions:.2f}% "
            f"under-delivery certified as a complete dose"
        )


def test_the_under_delivery_bound_is_zero_across_the_whole_legal_range(graph):
    """The bound §6.1 states, measured rather than asserted. Sweeps every revolution
    count §4.2 permits against every failure mode that can shorten a dose -- a stall at
    any point including the exact revolution boundaries, and cumulative slip -- at both
    index alignments, and reports the largest under-delivery any of them managed to get
    certified as a complete dose.

    The first build's answer to this sweep was 75%: a 4-revolution dose whose rotor
    stopped after one."""
    worst = 0.0
    worst_case = None
    for idx_start in (ALIGNED_ON, ALIGNED_BEFORE):
        for revolutions in (1, 2, 3, 4):
            steps = revolutions * STEPS_PER_REV
            stalls = [None, 1, steps // 2, steps - 5]
            stalls += [r * STEPS_PER_REV + 1 for r in range(1, revolutions)]
            for stall_at in stalls:
                for slip in (0.0, 0.01, 0.05):
                    _rise, fall, turned = run_dose(
                        graph, revolutions, idx_start, stall_at=stall_at, slip=slip)
                    if fall is None:
                        continue
                    shortfall = (revolutions - turned) / revolutions
                    if shortfall > worst:
                        worst, worst_case = shortfall, (
                            idx_start, revolutions, stall_at, slip, turned)
    assert worst <= 0.01, (
        f"the largest under-delivery certified as a complete dose is {100 * worst:.1f}% "
        f"(idx_start, N, stall_at, slip, revolutions turned) = {worst_case}"
    )


# ---------------------------------------------------------------------------
# The commissioning band, both sides of it
# ---------------------------------------------------------------------------

def test_a_rest_phase_inside_the_commissioning_band_completes(graph):
    """§6.1 requirement 2 no longer asks for a 0.225° placement. It asks for the index to
    lie within the 0.48 revolutions preceding the rotor's rest angle, and this is a unit a
    quarter of a revolution off that still works -- 173° of tolerance where the first
    build had one index width."""
    rise, fall, turned = run_dose(graph, 1, IN_BAND)
    assert rise is not None and fall is not None, (
        "a unit whose rest phase is 0.25 revolutions past the index did not complete a "
        "healthy dose -- the commissioning band in §6.1 is narrower than it claims"
    )
    assert turned == pytest.approx(1.0, abs=0.01)


@pytest.mark.parametrize("revolutions", [1, 4])
def test_a_rest_phase_outside_the_band_faults_rather_than_mis_certifying(graph,
                                                                        revolutions):
    """The other half, and the reason the band is allowed to exist at all: a unit
    commissioned outside it FAULTS on every dose -- visibly, on the first test dose,
    fail-safe -- rather than silently certifying a fraction of a revolution, which is what
    the first build did. The board tells the bench which side of the boundary it got."""
    rise, fall, turned = run_dose(graph, revolutions, OUT_OF_BAND)
    assert rise is not None
    assert fall is None, (
        f"a unit with a 0.70-revolution rest phase certified a dose after {turned:.3f} "
        f"revolutions -- the fault is meant to be the visible, self-verifying signal that "
        f"the encoder zero was never set"
    )
