"""Behavioural simulation of the witness generator **as placed**, against the case table
design spec §6.1 commits the board to.

WHY SIMULATE RATHER THAN REASON. The rest of this suite proves structural things: that the
supervisor cannot reach the witness path, that pins land on pads, that no two nets merged
on a coordinate. None of that says the circuit does the right thing. `kicad-cli sch erc`
says less still -- it checks pin types, never behaviour, and it passed cleanly on the
build where `DOSE_PULSE` came from an MCU pin. The case table in §6.1 is the thing that
actually has to be true, and until this file it was checked by one person reading a
docstring.

WHAT IS SIMULATED. Every device and every connection is read out of this project's own
schematics (via `test_netlist.build_graph()`), so a change to the generator changes what
this file tests without anyone remembering to update it. Device behaviour comes from the
Nexperia datasheets `_place_witness()` cites:

  * 74HC86 Y = A XOR B; 74HC02 Y = NOR(A, B); 74HC10 Y = NAND(A, B, C).
  * 74HC74 ("74HC74; 74HCT74", Rev. 9, 2 April 2024), positive-edge D flip-flop with
    asynchronous active-LOW set and reset. Table 3: nSD LOW -> Q=H; nRD LOW -> Q=L; BOTH
    LOW -> Q = H and Q-bar = H. That last row is not a curiosity here, it is load-bearing
    at power-on.
  * 74HC193 ("74HC193; 74HCT193", Rev. 8, 14 March 2024), Section 1: MR HIGH overrides
    both clocks and the parallel load and sets the outputs LOW; PL LOW loads
    asynchronously; counting up happens on CPU's LOW-to-HIGH edge while CPD is held HIGH;
    and TCU goes LOW when the count has reached 15, on CPU's next HIGH-to-LOW transition.

THE ROTOR MODEL. A shaft angle in quadrature counts drives A, B and Z: the standard
00-10-11-01 state sequence, and an index window ONE COUNT wide (the AMT112S datasheet's
own `I = P/2`) at a settable angle. `idx_start = CPR - 1` puts that window immediately
before the rest angle -- the commissioned "zero aligned to the rotor's rest position" of
§6.1; any other value is an uncommissioned unit. Time is sampled at 32 sub-ticks per
commanded step, comfortably finer than the 8 quadrature counts a step produces at 400 PPR:
sampling once per step aliases every transition away, because 8 is even, and the circuit
then looks stalled when it is not. That is a simulation artefact worth naming, since
somebody will eventually try to make this file faster by coarsening it.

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
COUNTS_PER_STEP = CPR / 200.0   # 200 full steps per revolution (spec §5.2)
NSUB = 32                       # sub-ticks per commanded step; see module docstring
IDX_WIDTH = 1                   # one quadrature count (datasheet: index width I = P/2)
ALIGNED = CPR - 1               # index window immediately before the rotor's rest angle
UNALIGNED = int(0.30 * CPR)     # an uncommissioned unit: index a third of a turn away

SIM_PARTS = {"74HC86", "74HC02", "74LS10", "74HC74", "74HC193"}
WITNESS_NETS = {
    "ENC_XOR", "ENC_XOR_N", "ENC_DIFF", "ENC_REF", "MOVED_N", "IDX_SEEN", "IDX_ARM",
    "WIT_IDLE", "STALL", "STALL_N", "STALL_R_N", "WD_CO0_N", "WD_CO1_N", "DA_N",
    "DOSE_PULSE_RESET_N", "DOSE_PULSE",
}
GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
NOR4 = {1: ("2", "3", "1"), 2: ("5", "6", "4"), 3: ("8", "9", "10"), 4: ("11", "12", "13")}
NAND3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
DFF = {1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
       2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"}}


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
        for _ in range(60):
            before = dict(self.net)
            for ref, part in self.part.items():
                have = self.pin[ref]
                if part == "74HC86":
                    for a, b, y in GATE4.values():
                        if y in have:
                            self.s(ref, y, self.g(ref, a) ^ self.g(ref, b))
                elif part == "74HC02":
                    for a, b, y in NOR4.values():
                        if y in have:
                            self.s(ref, y, not (self.g(ref, a) or self.g(ref, b)))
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
                        self.ctr[ref] = (self.g(ref, "15") * 1 + self.g(ref, "1") * 2
                                         + self.g(ref, "10") * 4 + self.g(ref, "9") * 8)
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
        for _ in range(8):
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


def run_dose(graph, revolutions, idx_start, stall_at=None, slip=0.0,
             encoder_present=True, idle_tail=250):
    """One dose. `stall_at` is the commanded step at which the rotor stops dead; `slip` is
    the fraction of commanded motion lost throughout. Returns (rise, fall, turned), all in
    commanded steps except `turned`, which is in revolutions."""
    sim, shaft = Sim(graph), 0.0
    a, b, z = encoder(0, idx_start, encoder_present)
    sim.tick(POR=True, POR_N=False, DOSE_ACTIVE=False, STEP=False,
             ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z)
    sim.tick(POR=False, POR_N=True)
    assert sim.net["DOSE_PULSE"] is False, (
        "DOSE_PULSE is not LOW after power-on reset -- the armed-idle baseline of §2.2 is "
        "the whole basis of the dose/config encoding, and a board that comes up with it "
        "HIGH reads as a permanent fault once armed"
    )
    steps = revolutions * 200
    sim.tick(DOSE_ACTIVE=True)
    rise = fall = None
    for step in range(1, steps + idle_tail + 1):
        in_dose = step <= steps
        turning = in_dose and (stall_at is None or step < stall_at)
        for sub in range(NSUB):
            if turning:
                shaft += COUNTS_PER_STEP * (1.0 - slip) / NSUB
            a, b, z = encoder(shaft, idx_start, encoder_present)
            sim.tick(STEP=(sub < NSUB // 2), ENCODER_A=a, ENCODER_B=b, ENCODER_Z=z,
                     DOSE_ACTIVE=in_dose)
            now = step - 1 + sub / NSUB
            if rise is None and sim.net["DOSE_PULSE"]:
                rise = now
            elif rise is not None and fall is None and not sim.net["DOSE_PULSE"]:
                fall = now
    return rise, fall, shaft / CPR


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.mark.parametrize("revolutions,idx_start,label", [
    (1, ALIGNED, "1 revolution, encoder zero aligned to the rest angle"),
    (4, ALIGNED, "4 revolutions, encoder zero aligned"),
    (1, UNALIGNED, "1 revolution, encoder zero NOT aligned"),
    (4, UNALIGNED, "4 revolutions, encoder zero NOT aligned"),
])
def test_a_healthy_dose_produces_one_pulse_of_the_right_width(graph, revolutions,
                                                              idx_start, label):
    """§2.2: one HIGH pulse whose RISING edge is encoder-confirmed rotor onset within
    ±1 ms, whose FALLING edge is encoder-confirmed completion, and whose WIDTH is the true
    delivery interval. Four revolutions must give ONE pulse, not four."""
    rise, fall, turned = run_dose(graph, revolutions, idx_start)
    steps = revolutions * 200
    assert rise is not None and fall is not None, f"{label}: no complete pulse"
    assert rise < 1.0, (
        f"{label}: the pulse rose {rise:.3f} commanded steps ({rise:.3f} ms at 1 kHz) "
        f"after the dose began -- §2.2 allows ±1 ms"
    )
    assert fall == pytest.approx(steps, abs=1.0), (
        f"{label}: fell at step {fall}, expected the last commanded step ({steps})"
    )
    assert turned == pytest.approx(revolutions, abs=0.01)


@pytest.mark.parametrize("revolutions,idx_start,stall_at,label", [
    (1, ALIGNED, 1, "rotor never moves at all"),
    (1, ALIGNED, 100, "rotor stalls mid-dose, 1 revolution"),
    (4, ALIGNED, 500, "rotor stalls mid-dose, 4 revolutions"),
    (4, UNALIGNED, 500, "rotor stalls mid-dose, 4 revolutions, zero not aligned"),
])
def test_a_stalled_rotor_holds_the_line_high(graph, revolutions, idx_start,
                                             stall_at, label):
    """§2.2: "a dose that started and failed to complete" is HIGH for longer than
    `T_fault`. §5.1: "the encoder never confirms a completed revolution, and the witness
    line decays into FAULT."

    The 4-revolution rows are the ones that matter most: a design that required only ONE
    index crossing per dose would have latched it during revolution 1 and reported a
    stall in revolution 3 as a perfectly normal dose.
    """
    rise, fall, _turned = run_dose(graph, revolutions, idx_start, stall_at=stall_at)
    assert rise is not None, (
        f"{label}: the line never went HIGH, so a commanded dose that delivered nothing "
        f"is indistinguishable from 'armed, healthy, idle' (§2.2)"
    )
    assert fall is None, f"{label}: the line fell at step {fall} -- it claimed a delivery"


def test_a_rotor_that_never_moves_raises_the_line_on_the_stall_watchdog(graph):
    """The rise in that case comes from the stall watchdog, not from the encoder, and it
    has to land where the 74HC193 datasheet says: the counter reaches 15 on the 15th
    LOW-to-HIGH CPU transition and TCU falls on the next HIGH-to-LOW one."""
    rise, fall, _ = run_dose(graph, 1, ALIGNED, stall_at=1)
    assert fall is None
    assert 14.0 <= rise <= 15.0, (
        f"the stall watchdog fired at step {rise}, not at the 15 commanded steps the "
        f"74HC193's own terminal-count behaviour gives"
    )


def test_an_unplugged_encoder_reads_as_a_fault_and_not_as_silence(graph):
    """The three 100k pull-downs give A, B and Z a defined LOW when the cable is absent,
    so the stall watchdog sees no motion and the line goes HIGH. Without it, an unplugged
    encoder -- or a dead drive, or an open motor coil -- would deliver juice (or not) and
    record nothing at all."""
    rise, fall, _ = run_dose(graph, 1, ALIGNED, encoder_present=False)
    assert rise is not None and fall is None


def test_step_loss_is_caught_when_the_zero_is_aligned_and_not_when_it_is_not(graph):
    """§6.1's own claim about what commissioning buys, tested rather than asserted.

    With the encoder zero on the rotor's rest angle, the final index crossing sits one
    index width before the end of the revolution, so a rotor that loses 2% of its steps
    never reaches it and the dose correctly fails to complete. With the zero left
    wherever it happened to be, the crossing is passed early and the same 2% loss is
    reported as a normal delivery. That asymmetry IS the reason §6.1 puts the zero
    setting on the build checklist, and this test is what keeps the claim honest.
    """
    _rise_a, fall_a, turned_a = run_dose(graph, 1, ALIGNED, slip=0.02)
    _rise_u, fall_u, turned_u = run_dose(graph, 1, UNALIGNED, slip=0.02)
    assert turned_a == pytest.approx(0.98, abs=0.005)
    assert fall_a is None, (
        "a 2% step loss completed the dose even with the encoder zero aligned -- §6.1 "
        "claims the aligned geometry catches exactly this"
    )
    assert fall_u is not None, (
        "a 2% step loss with the zero UNALIGNED did not complete -- §6.1 records this as "
        "a known limitation, and if it has stopped being true the section is now wrong"
    )
