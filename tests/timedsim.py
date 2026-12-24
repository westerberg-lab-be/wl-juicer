"""A DELAY-ANNOTATED EVENT SIMULATOR over the same placed netlist `test_witness_logic.py`
reads, because a zero-delay model is the wrong tool for a circuit whose correctness turns
on which of two paths arrives first.

WHY THIS FILE EXISTS, AND WHY IT IS NOT A TIDY-UP.
`Sim` in tests/test_witness_logic.py settles every combinational output to a fixed point
BEFORE any latch reads an asynchronous input -- its own docstring states that as a
correctness fix, and it is one, for the class of defect it was written against. But it
does not resolve a race between two paths out of one event in favour of one of them: **it
abolishes the race.** Iteration order is irrelevant; no ordering of gate evaluations can
produce a transient at all, so no glitch can exist, so no check written against that model
can see one. Fix round 4 shipped a claim -- "the trip path is the shorter of the two by
roughly one counter-load time, and the model resolves it that way" -- whose truth the
model could not have tested either way, and which was false: the counter load is on the
RESET side, and the reset wins by 26 ns at datasheet typicals.
THE CHECK AND THE CLAIM SHARED AN ASSUMPTION, SO THEY FAILED TOGETHER. That is the fifth
time in this task; see `_place_witness()`'s fix-round-3 block for the other four. The
remedy is not a better zero-delay model. It is a second model whose assumptions are
different, run against the same netlist, with the equivalence between them asserted
(tests/test_timed_model.py) so that a divergence is a finding rather than a bug in this
file.

WHAT IT MODELS AND WHAT IT DOES NOT.
  * TRANSPORT DELAY, NOT INERTIAL. Every device output is scheduled at `t + tpd`
    regardless of how narrow the resulting pulse is, so a glitch of any width propagates.
    That is deliberate and it is conservative in the direction that matters: real 74HC
    does attenuate very narrow pulses, so a glitch this model shows may be narrower or
    absent on silicon -- but a glitch it does NOT show cannot appear on silicon either.
    `tw_min` adds the opposite bound (below).
  * `tw_min`, OPTIONAL: a LOW pulse on a 74HC74's asynchronous ~SD or ~RD narrower than
    this has no effect at all -- when it ends, every change it scheduled is cancelled. A
    pulse that lasts takes effect at the later of the arc's tPD and `tw_min` after the input
    fell, because a part that ignores every narrower pulse cannot know sooner that this one
    is wide enough. So under typ the nSD/nRD arcs become 20 ns rather than 18/19, under
    uniform12 20 rather than 12, and under max nothing moves (50 > 20). Set it to the
    datasheet's guaranteed minimum pulse width (20 ns at VCC = 4.5 V, -40 to +85 C) to model
    the OTHER extreme from transport delay -- a part that ignores everything it is not
    required to respond to.
    WHAT THE PAIR SHOWS, AND WHAT IT DOES NOT. A claim that holds with and without it holds
    at those two extremes. That does not make it hold for every part between them: a real
    part honours some narrower pulses and not others (typically from about 7 ns, in the
    table below), separately for each input of each package, and a claim that turns on
    WHICH of two narrow pulses a part honours can hold at both extremes and fail between.
    The clock inhibit (an edge is ignored while ~SD or ~RD is LOW) reads the raw level with
    or without the filter. Until Task 9d the filter did nothing: it withdrew a pending
    change from a table the event loop never read, so each `+tw` model re-ran its partner.
  * ONE CLOCK ACROSS TICKS. Each tick's t = 0 is `TICK_GAP_NS` after the previous tick came
    to rest, so a pulse that spans a tick boundary measures at least that wide. Until Task
    9d every tick restarted at t = 0 and such a pulse measured as a negative width.
  * NO setup/hold checking and no metastability model. A `D` input that changes inside a
    flip-flop's setup window is simply sampled at its value at the clock edge. Where that
    matters it is stated in the design (`_place_witness()`, fix round 5) rather than
    simulated, because a simulator cannot settle a metastable resolution time either.
  * NO wire delay, no load-dependent derating, no supply or temperature gradient across
    the board. Every instance of a part type gets the same number.
  * ONE INSTANT PER SUB-TICK UNLESS TOLD OTHERWISE. By default `tick()` applies every
    input at t = 0, so an encoder edge and the step-clock edge that shares its sub-tick
    are exactly simultaneous: encoder-to-clock skew is structurally zero. On the board
    the encoder knows nothing of the step clock and every skew happens, and at zero skew
    a ONE-stage freshness synchroniser refuses every race ring the two-stage one does --
    so a suite run only at zero skew cannot tell the board fix round 5 placed from the
    board it rejected. `skew` (ns, default 0) applies the three encoder channels at
    t = 0 and every other input at t = skew, or the other way round when it is negative;
    tests/test_timed_model.py section 6 is where it is used.

THE DELAYS ARE THE PLACED PARTS' OWN, FROM THE MANUFACTURERS' OWN DATASHEETS, read out of
the PDF rather than from memory of the 7400 family. All figures VCC = 4.5 V, CL = 50 pF.
`TYP` is the 25 C typical column; `MAX` is the -40 C to +85 C maximum column, which is the
commercial temperature range this box is specified over:

  part placed        parameter            typ   max   datasheet
  74HC00             nA,nB -> nY            9    23   Nexperia 74HC_HCT00 Rev.11, 2025-04-29
  74HC86             nA,nB -> nY           14    30   Nexperia 74HC_HCT86 Rev.7,  2024-04-02
  74HC74             nCP -> nQ,nQbar       17    44   Nexperia 74HC_HCT74 Rev.9,  2024-04-02
  74HC74             nSD -> nQ,nQbar       18    58   " / TI SCLS094F p.7 (envelope, below)
  74HC74             nRD -> nQ,nQbar       19    58   " / TI SCLS094F p.7 (envelope, below)
  74HC74             tW(nSD,nRD LOW) min   (7)   20   "   -- a MINIMUM, used as `tw_min`
  74HC193            PL -> Qn              25    55   Nexperia 74HC_HCT193 Rev.8, 2024-03-14
  74HC193            MR -> Qn              21    50   "
  74HC193            CPU -> Qn             23    54   "
  74HC193            CPU -> TCU            14    31   "
  SN74HC32N          A,B -> Y              10    25   TI SCLS200F, revised 2021-04
  SN74HC08N          A,B -> Y              10    25   TI SCLS081J, revised 2025-02
  SN74HC20N          A..D -> Y             14    28   TI SCLS086G, revised 2021-04
  SN74HC27N          A,B,C -> Y            10    23   TI SCLS088E, revised 2021-06
  SN74HCT14D         A -> Y                20    40   TI SCLS225G, revised 2016-11
                                                       (re-extracted at Task 9d Step 8g's
                                                       fix, below)

TASK 9d STEP 8g's FIX RE-READ THE TWO PARTS IT USES, through the kicad-happy:datasheets
extraction pipeline (its planner and merger on a scratch project; the PDFs fetched through
kicad-happy:digikey). Each figure is at VCC = 4.5 V, CL = 50 pF:
  * SN74HCT14D, TI SCLS225G (rev. Nov 2016), p.6, 6.6 Switching Characteristics: tpd A->Y
    20 ns typ and 32 ns max at 25 C, 40 ns max for the SN74HCT14 at -40 to 85 C. The row
    above, unchanged. It now covers TWO placed packages, both this part: the sequencer's
    shared inverter (DIR, PRIME_ACTIVE, PURGE_ACTIVE, SET_BAR, POR, POR_N) and the interface
    sheet's input Schmitt, whose spare second unit is NEAR's inverter (W''s index hold's
    until Task 9d Step 8g's NB). A
    combinational part, so it has no pulse-width, setup or hold figure. Its input
    thresholds (p.5: VT+ 1.2-1.9 V, VT- 0.5-1.2 V at 25 C) are far inside the encoder's
    rail-to-rail Z.
  * THE 74HC74 ROWS ARE STILL NEXPERIA's Rev.9, as cited, AND WERE NOT RE-READ: at Step
    8g's fix Nexperia's server answered "Access Denied" to every fetch from this
    environment, through the DigiKey skill's script and by hand. The 74HC74 the schematic
    places had no MPN, so which manufacturer's figures govern was open; ruling R-L47 fixes it,
    and the owner confirmed it (ruling R-L50), as TI's SN74HC74 (SOIC: SN74HC74DR, sourced
    from Newark, 33AH4877) at every position, U49 included -- re-read at R-L47 from SCLS094F via the DigiKey skill: th = 0 at 2, 4.5
    and 6 V, 25 C and -40 to 85 C, and the figures below unchanged. What WAS extracted
    is TI's SN74HC74 (SCLS094F, rev. June 2021): p.7, 6.9 Switching Characteristics, CLK
    -> Q 20 ns typ / 44 ns max (-40 to 85 C), PRE or CLR -> Q 20 / 58; p.6, 6.7 Timing
    Requirements, tW(PRE or CLR LOW) >= 20 ns at 25 C and >= 25 ns at -40 to 85 C,
    tW(CLK) >= 16 / 20, tsu(data) >= 20 / 25, tsu(PRE or CLR inactive) >= 5 / 6,
    th = 0. Against Nexperia's figures: typicals 1-3 ns slower, CLK -> Q max equal, async
    max 8 ns slower, and the async pulse-width floor 5 ns wider at temperature.
  * RULING R-L40 (Step 8g fix review 1, escalation 1): `MAX` IS THE PER-ARC ENVELOPE OF THE
    TWO VENDORS, because the board places 74HC74 with no MPN and "max" must be a worst case
    over every part that may be fitted. So nSD/nRD -> Q is TI's 58 ns (Nexperia 50) and
    CLK -> Q 44 ns (both). Typicals stay Nexperia's. Measured with the 58 ns arcs in:
    tests/test_timed_model.py passes in full and Step 8e's thresholds do not move. Fix round
    5's maxima arithmetic (in `_place_witness()` and spec Sec.6.1) was written with Nexperia's
    50 ns: the reset 84 ns ahead of the trip, a one-stage residual of 40 ns, and a race band of
    83-122 ns. With the 58 ns arc the trip path is 8 ns longer, so they become 92, 48 and
    83-130 ns -- each in the direction that strengthens that block's conclusion, and
    SKEW_INSIDE_THE_RACE's 103 ns is still inside the band.
  * THE PULSE-WIDTH FLOOR STAYS 20 ns (Nexperia) IN max+tw, AND THAT IS ALSO PART OF THE
    RULING. TI's 25 ns floor at -40 to 85 C was run as well: tests/test_timed_model.py
    still passes in full (167 tests), and Step 8e's p8e search then gives max+tw = 28 ns
    instead of 23. Until ruling R-L47 Step 8e's quoted threshold was the conservative 23 ns;
    WITH TI's PART FIXED (R-L47, confirmed at R-L50) IT IS 28 ns, TI's floor being the fitted
    part's own (re-run at R-L47 on the committed board: first refusal at 28.0 ns on Q3 and Q2
    with the 25 ns floor, 23.0 with 20). The MODEL's floor stays 20 ns. For 8e's figure a
    wider floor is the LENIENT one: that figure is a CRY-WOLF threshold -- the Q3/Q2 lateness
    at which a HEALTHY dose is first refused, through an EARLY_N LOW that sets STALL -- and a
    wider floor ignores more of that LOW, so it raises the lateness a healthy dose survives;
    20 ns gives the more pessimistic 23 ns, and a fitted part that answers pulses narrower
    than its guaranteed 25 ns may refuse sooner still. (Until ruling R-L50 this paragraph
    called 8e's glitch one that "must be seen", which reads the other way round; the R-L47
    review, M8.) Fix round 5's reset glitch is the other case, where a wider floor is
    conservative, so no single floor is "worse" for every check.
  * Before the ruling the step's claims were also run under a full TI set (scratch, not
    committed): healthy doses, the race grid, the first-edge case and families b and c all
    came out as they do here.

`UNIFORM` is not a datasheet: it is a stress model that gives every device the same 12 ns,
which is what a path-DEPTH argument looks like when the per-device numbers stop helping.
It is the model under which "shorten the trip path by two gates" stops working, and it is
in the suite for exactly that reason.

PROVENANCE. This file is the reviewer's own working simulator, taken as it stood at
`.superpowers/sdd/2026-09-12-wl-juicer/reviewer-timedsim/timedsim.py` and extended with
the MAX/UNIFORM tables and their citations, and in Task 9d with the optional `skew`. At
its zero default `tick()` runs the statements it always ran, in the same order -- the
old body is `_apply()` verbatim, called once at the tick's t = 0 -- so no zero-skew result
can move. Step 8b of the same task then made `tw_min` work and gave the ticks one clock.
Without `tw_min` neither can move a result: the clock adds one constant to every time in a
tick, which keeps the event order, and the cancellation and the deferral act only when
`tw_min` is set.
**Do not rewrite it from a description of what it does.** Rewriting a model from prose
is how a model drifts back to its author's assumptions, which is the whole failure this
file exists to break.

STEP 9n PART 1b (GL): AN RC NODE. GL delays its latch L into the index latch's D through
10 kOhm, 1 nF C0G and a spare Schmitt inverter (`find_rc_nodes`, `RC_NODE` below). The node is
modelled as what it is, an exponential towards the driving gate's output with the Schmitt's
two thresholds, not as a fixed delay: a node that has only partly charged when its source
turns round reaches the other threshold sooner, and the hysteresis is what bounds how soon.
Every other device is unchanged, and a board without such a node runs exactly as before.
"""
import heapq
import math

GATE4 = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
GATE2G = {1: ("1", "2", "7"), 2: ("5", "6", "3")}    # SN74LVC2G08, TI SCES557E Sec.5 (Step 9p)
NOR3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
AND3 = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
NAND4 = {1: ("1", "2", "4", "5", "6"), 2: ("9", "10", "12", "13", "8")}
INV6 = {1: ("1", "2"), 2: ("3", "4"), 3: ("5", "6"),
        4: ("9", "8"), 5: ("11", "10"), 6: ("13", "12")}
DFF = {1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
       2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"}}
CTR_Q = ["3", "2", "6", "7"]
CTR_D = ["15", "1", "10", "9"]

# The keys are the KiCad symbol names this project places, plus one key per 74HC74 and
# 74HC193 timing arc, because those parts have materially different delays per arc and the
# race is decided by exactly which arc each path uses.
TYP = {
    "74HC00": 9,
    "74HC86": 14,
    "74LS32": 10,      # placed as SN74HC32N
    "74LS08": 10,      # placed as SN74HC08N
    "74LS20": 14,      # placed as SN74HC20N
    "74LS27": 10,      # placed as SN74HC27N
    "74HC14": 20,      # placed as SN74HCT14D, twice (sequencer and interface sheets)
    "FF_CP": 17,
    "FF_SD": 18,
    "FF_RD": 19,
    "CTR_PL": 25,
    "CTR_MR": 21,
    "CTR_CP": 23,
    "CTR_TC": 14,
    # 74HC11, TI SCLS084E Sec.6.6: 10 typ, and 25 at most over -40 to +85 C, at 4.5 V
    "74LS11": 10,
    # Step 9n fix round 1: the encoder input Schmitt, CD74HC14M96 (TI SCHS129G Sec.6.6 p.6):
    # 11 ns typical at 5 V and 15 pF, 34 at most at 4.5 V and 50 pF over -40 to +85 C.
    "74LS14": 11,
    # ...and the 1k / 27 pF filter ahead of it: the time from an encoder edge to the Schmitt's
    # threshold (ENC_RC below), rising and falling. Typical: tau 32 ns, thresholds mid-range.
    "RC_RISE": 24,
    "RC_FALL": 39,
    # Step 9p: the stall hold, SN74LVC2G08IDCTRQ1 (TI SCES557E Sec.6.6): 1-3.8 ns at VCC 5 V +- 0.5 V,
    # -40 to +85 C, 50 pF. No typical is published at 5 V, so both tables take the maximum, rounded up. Its two
    # outputs are ARM_GATE_X (which fed unit 2 too until Step 9t moved that input to ARM) and DOSE_END_N, which reaches no
    # device this model times; the harness reads both.
    "74LVC2G08": 4,
}
MAX = {
    "74HC00": 23,
    "74HC86": 30,
    "74LS32": 25,
    "74LS08": 25,
    "74LS20": 28,
    "74LS27": 23,
    "74HC14": 40,
    # 74HC74, -40 to +85 C: the per-arc envelope of Nexperia Rev.9 and TI SCLS094F (ruling
    # R-L40, Task 9d Step 8g fix review 1): CLK -> Q 44 (both), PRE/CLR -> Q 58 (TI; Nexperia
    # 50). The pulse-width floor below stays Nexperia's 20 -- see the module docstring.
    "FF_CP": 44,
    "FF_SD": 58,
    "FF_RD": 58,
    "CTR_PL": 55,
    "CTR_MR": 50,
    "CTR_CP": 54,
    "CTR_TC": 31,
    "74LS11": 25,
    "74LS14": 34,
    "RC_RISE": 68,
    "RC_FALL": 112,
    "74LVC2G08": 4,
}
UNIFORM = {k: 12 for k in TYP}

# STEP 9n PART 1b (GL): THE RC NODE AHEAD OF U7's SPARE SCHMITT, CALCULATED. A 74HC11 output
# (TI SCLS084E) drives 10 kOhm 1 % (Panasonic ERJ-3EKF1002V) into 1 nF 5 % C0G (Murata
# GCM1885C1H102JA16D), the SN74HCT14's input (Ci 3 pF typ, 10 max, SCLS225G Sec.6.5 p.5) and
# 1-3 pF of board (assumed): tau = 9.42-10.74 us, 10.05 typical. The thresholds are SCLS225G
# Sec.6.5 p.5 over VCC 4.5-5.5 V: VT+ 1.2-2.1 V, VT- 0.5-1.4 V, hysteresis at least 0.4 V. The
# gate's output is VCC and GND to within 0.1 V at this load (SCLS084E Sec.6.5, 20 uA rows; the
# node draws at most 0.55 mA, so 0.1 V is assumed for it). Three corners, as (tau ns, VOH, VOL,
# VT+, VT-):
#   short: the shortest L-SET delay, which is GL's race: tau min, VCC 4.5 V, VT- at its 1.2 V
#          maximum and VT+ 0.4 V above it. Full set 12.4 us; a set that starts the moment a
#          clear has crossed VT+ 2.7 us (hysteresis-limited); clear 4.1 us. This is the 4.5 V
#          row. At 5.5 V (VT- 1.4 V, VT+ 1.8 V) the full set is 12.9 us but the any-state floor
#          is 2.37 us, ln(1.8/1.4) tau: the lowest of either row, and the one section 13 tests.
#   typ:   VCC 5 V, thresholds typical (interpolated between the 4.5 and 5.5 V rows). Set 16.7 us,
#          clear 3.9 us.
#   long:  the longest set and clear: tau max, VOH 4.4, VOL 0.1, VT+ 1.9, VT- 0.5. Set 25.5 us,
#          clear 5.8 us from the node's 0.1 V (6.1 us from a node settled nearer 0 V).
# Every one is shorter than a sub-tick (TICK_GAP_NS, 46.3 us), which is what lets the zero-delay
# model treat the node as following its source at the end of each tick.
RC_NODE = {
    "short": (9415.0, 4.5, 0.0, 1.6, 1.2),
    "typ": (10050.0, 5.0, 0.0, 1.6, 0.95),
    "long": (10736.0, 4.4, 0.1, 1.9, 0.5),
}


def find_rc_nodes(graph, parts):
    """{node net: source net} for every RC delay in the simulated stage: a two-pin resistor from
    a net an output of a simulated part drives (`parts`: ref -> part) to a net that carries
    only that resistor, one capacitor to GND and inputs of simulated parts. The encoder's input
    filters are not among them (their resistors' far side is the cable, which nothing drives)."""
    out = {}
    for ref, pins in graph.comp_pins.items():
        if graph.lib_id[ref] != "Device:R" or len(pins) != 2:
            continue
        nets = [graph.pin_net[(ref, p)] for p in pins]
        for src, dst in (nets, nets[::-1]):
            driven = any(r in parts and graph.pin_type[(r, p)] == "output"
                         for r, p in graph.net_pins[src])
            caps, readers, other = [], [], []
            for r, p in graph.net_pins[dst]:
                if r == ref:
                    continue
                if graph.lib_id[r] == "Device:C" and len(graph.comp_pins[r]) == 2:
                    caps.append({graph.pin_net[(r, q)] for q in graph.comp_pins[r]})
                elif r in parts and graph.pin_type[(r, p)] == "input":
                    readers.append((r, p))
                else:
                    other.append((r, p))
            if driven and readers and not other and caps == [{dst, "GND"}]:
                out[dst] = src
    return out

# STEP 9n FIX ROUND 1 (review I-2, ruling R-L85): THE ENCODER INPUT FILTER, CALCULATED.
# Boxer drives each channel from 0.5 V to supply - 0.5 V (D9032.003 p.7, stated; the edge itself
# and the output resistance are not stated: an ideal step and 0-200 ohm are ASSUMED) through a
# 1k 1 % (ERJ-3EKF1001V) into 27 pF 5 % C0G (C0603C270J5GACTU), the Schmitt's Ci (10 pF max,
# SCHS129G Sec.6.5) and 1-3 pF of board (assumed): tau = 26-49 ns, 32 nominal. The thresholds
# are SCHS129G Sec.6.5 p.5 at 4.5 V (VT+ 1.7-3.15 V, VT- 0.9-2.2 V), widened to 3.5 V and
# 2.47 V for VT+ and VT- max at 5 V by interpolating to the 6 V row (calculated). Edge to
# threshold, with V from 0.5 V to 4.5 V on +5 V:
#     rise  t = tau ln(4.0 / (4.5 - VT+))   0.357 to 1.386 tau    9 to 68 ns
#     fall  t = tau ln(4.0 / (VT- - 0.5))    0.708 to 2.303 tau   19 to 112 ns
# so each channel reaches its Schmitt 9-112 ns after the encoder's edge, and two channels can
# differ by up to 103 ns: one at the fastest rise, the other at the slowest fall. ENC_RC holds
# the corners as (rise, fall); `enc_rc` gives TimedSim one channel's own pair.
ENC_RC = {"min": (9, 19), "typ": (24, 39), "max": (68, 112)}
# 74HC74 tW(nSD, nRD LOW), VCC = 4.5 V, -40 to +85 C: 20 ns minimum (Nexperia Rev.9
# Table 8). A part is only GUARANTEED to respond to an asynchronous pulse at least this
# wide; it is permitted to respond to narrower ones and typically does above ~7 ns.
TW_MIN_ASYNC = 20

# The time between one tick coming to rest and the next tick's t = 0. `Bench` ticks
# NSUB = 32 times per commanded step (tests/test_witness_logic.py) of the 675 Hz crystal step
# clock (spec Sec.4.2), so on the board consecutive sub-ticks are 1.4815 ms / 32 = 46 296 ns
# apart (31 250 ns at the 1 kHz of before Step 9n); the ticks that are not sub-ticks (power-on, a button) are further apart than that.
# Only the 74HC74 pulse-width filter reads time across ticks, and it gives the same answer
# for every gap of at least `tw_min`.
TICK_GAP_NS = 46296

DELAY_MODELS = {
    "typ": (TYP, None),
    "max": (MAX, None),
    "uniform12": (UNIFORM, None),
    "typ+tw": (TYP, TW_MIN_ASYNC),
    "max+tw": (MAX, TW_MIN_ASYNC),
    "uniform12+tw": (UNIFORM, TW_MIN_ASYNC),
}

SIM_PARTS = {"74HC86", "74HC00", "74HC14", "74LS27", "74LS20", "74LS32", "74HC74",
             "74HC193", "74LS08", "74LS11", "74LS14", "74LVC2G08"}

# The harness inputs `skew` separates from the rest of a tick: the three encoder channels.
# Everything else a `Bench` drives -- STEP_CLK and STEP above all -- is on the other side.
ENCODER_INPUTS = ("ENCODER_A", "ENCODER_B", "ENCODER_Z", "ENCODER_Z_RAW")


class TimedSim:
    """Drop-in replacement for `test_witness_logic.Sim`: same constructor signature from
    the harness's point of view (a graph), same `tick(**inputs) -> DOSE_PULSE`, same
    `.net` dict. Everything else is different on purpose."""

    def __init__(self, graph, witness_nets, delays=None, tw_min=None, skew=0, enc_rc=None,
                 rc_node="typ"):
        self.D = dict(TYP)
        if delays:
            self.D.update(delays)
        # (rise, fall) ns from the harness's edge to the Schmitt's threshold, per channel
        # ("A", "B", "Z"); a channel not named takes the delay table's RC_RISE / RC_FALL.
        self.enc_rc = {ch: (self.D["RC_RISE"], self.D["RC_FALL"]) for ch in "ABZ"}
        self.enc_rc.update(enc_rc or {})
        self.tw_min = tw_min          # if set, async pulses narrower than this are ignored
        self.skew = skew              # ns the non-encoder inputs of a tick trail the encoder
        self.pin, self.part = {}, {}
        for ref, pins in graph.comp_pins.items():
            nets = {graph.pin_net[(ref, p)] for p in pins}
            part = graph.lib_id[ref].split(":", 1)[1]
            if part in SIM_PARTS and nets & witness_nets:
                self.pin[ref] = {p: graph.pin_net[(ref, p)] for p in pins}
                self.part[ref] = part
        self.net = {"+5V": True, "GND": False}
        # The nets the harness's ENCODER_A/B/Z land on (test_witness_logic.harness_nets(); the
        # same rule, restated here so that this file imports nothing from the harness).
        parts = set(self.part.values())
        if "74LS14" in parts:
            self.in_net = {"ENCODER_A": "ENCODER_A_RC", "ENCODER_B": "ENCODER_B_RC",
                           "ENCODER_Z": "ENCODER_Z_RC"}
        else:
            self.in_net = {"ENCODER_Z": "ENCODER_Z_RAW" if "74LS11" in parts else "ENCODER_Z"}
        self.rc_net = {net: ch[-1] for ch, net in self.in_net.items() if net.endswith("_RC")}
        self.ff, self.ffclk, self.ctr, self.ctrclk = {}, {}, {}, {}
        for ref, part in self.part.items():
            if part == "74HC74":
                for u in (1, 2):
                    self.ff[(ref, u)] = (True, False)
                    self.ffclk[(ref, u)] = False
            elif part == "74HC193":
                self.ctr[ref], self.ctrclk[ref] = 0, False
        # sensitivity list: net -> [(ref, pin)]
        self.sens = {}
        for ref, pins in self.pin.items():
            for p, n in pins.items():
                self.sens.setdefault(n, set()).add((ref, p))
        # RC nodes (Step 9n Part 1b): node -> source; each starts discharged, as at power-on.
        self.rc = find_rc_nodes(graph, self.part)
        self.rc_by_src = {}
        for dst, src in self.rc.items():
            self.rc_by_src.setdefault(src, []).append(dst)
        self.rc_param = RC_NODE[rc_node]
        vol = self.rc_param[2]
        self.rc_state = {dst: {"v0": vol, "t0": 0.0, "target": vol, "out": False, "tok": 0}
                         for dst in self.rc}
        self.pending = {}             # net -> last scheduled value
        self.ffpend = {}              # (ref,u) -> last scheduled state
        self.ctrpend = {}
        self.q = []
        self.seq = 0
        self.t = 0                    # the current tick's t = 0, on the one clock (ns)
        self.now = 0                  # the latest time the model has reached (ns)
        self.async_low_since = {}     # (ref,u,'S'/'R') -> time it went low
        # (ref,u,'S'/'R') -> seqs of the `ffstate` events scheduled while that input's
        # current LOW pulse was still narrower than `tw_min`: what it cancels if it ends
        # narrow. And the seqs it has cancelled, which `_drain()` skips.
        self.async_tok = {}
        self.cancelled = set()
        self.events = 0

    # -- helpers ---------------------------------------------------------
    def g(self, ref, pin):
        return self.net.get(self.pin[ref][pin], False)

    def push(self, t, kind, payload):
        self.seq += 1
        heapq.heappush(self.q, (t, self.seq, kind, payload))

    def set_net(self, t, net, val):
        """Schedule a net to take `val` at time t (transport delay already applied)."""
        if self.pending.get(net, self.net.get(net, False)) == val:
            return
        self.pending[net] = val
        self.push(t, "net", (net, val))

    # -- device evaluation ------------------------------------------------
    def eval_comb(self, ref, t):
        part = self.part[ref]
        have = self.pin[ref]
        d = self.D[part]
        if part in ("74HC00", "74HC86", "74LS32", "74LS08"):
            for a, b, y in GATE4.values():
                if y in have:
                    va, vb = self.g(ref, a), self.g(ref, b)
                    r = {"74HC00": not (va and vb), "74HC86": va ^ vb,
                         "74LS32": va or vb, "74LS08": va and vb}[part]
                    self.set_net(t + d, have[y], r)
        elif part == "74LVC2G08":
            for a, b, y in GATE2G.values():
                if y in have:
                    self.set_net(t + d, have[y], self.g(ref, a) and self.g(ref, b))
        elif part in ("74HC14", "74LS14"):
            for a, y in INV6.values():
                if y in have:
                    self.set_net(t + d, have[y], not self.g(ref, a))
        elif part == "74LS27":
            for a, b, c, y in NOR3.values():
                if y in have:
                    self.set_net(t + d, have[y],
                                 not (self.g(ref, a) or self.g(ref, b) or self.g(ref, c)))
        elif part == "74LS11":
            for a, b, c, y in AND3.values():
                if y in have:
                    self.set_net(t + d, have[y],
                                 self.g(ref, a) and self.g(ref, b) and self.g(ref, c))
        elif part == "74LS20":
            for a, b, c, e, y in NAND4.values():
                if y in have:
                    self.set_net(t + d, have[y], not (self.g(ref, a) and self.g(ref, b)
                                                      and self.g(ref, c) and self.g(ref, e)))

    def drive_ff_outputs(self, ref, u, t):
        m = DFF[u]
        q, qn = self.ff[(ref, u)]
        if m["Q"] in self.pin[ref]:
            self.set_net(t, self.pin[ref][m["Q"]], q)
        if m["QN"] in self.pin[ref]:
            self.set_net(t, self.pin[ref][m["QN"]], qn)

    def drive_ctr_outputs(self, ref, t):
        have = self.pin[ref]
        for i, qn in enumerate(CTR_Q):
            if qn in have:
                self.set_net(t, have[qn], bool(self.ctr[ref] >> i & 1))

    def _rc_drive(self, dst, t):
        """The source of RC node `dst` has just changed: the node heads for the new level from
        wherever it is, and the Schmitt sees it cross the threshold it is moving towards at the
        time the exponential gives. A crossing still pending from before is withdrawn."""
        tau, voh, vol, vtp, vtm = self.rc_param
        st = self.rc_state[dst]
        v = st["target"] + (st["v0"] - st["target"]) * math.exp(-(t - st["t0"]) / tau)
        high = self.net.get(self.rc[dst], False)
        st.update(v0=v, t0=t, target=voh if high else vol, tok=st["tok"] + 1)
        if high and not st["out"]:
            when = t if v >= vtp else t + tau * math.log((voh - v) / (voh - vtp))
        elif not high and st["out"]:
            when = t if v <= vtm else t + tau * math.log((v - vol) / (vtm - vol))
        else:
            return
        self.push(when, "rc", (dst, st["tok"], high))

    def eval_ctr_tcu(self, ref, t):
        have = self.pin[ref]
        if "12" in have:
            self.set_net(t + self.D["CTR_TC"], have["12"],
                         not (self.ctr[ref] == 15 and not self.g(ref, "5")))

    def notify(self, ref, pin, t):
        part = self.part[ref]
        if part == "74HC74":
            for u, m in DFF.items():
                if pin == m["C"]:
                    clk = self.g(ref, pin)
                    prev = self.ffclk[(ref, u)]
                    self.ffclk[(ref, u)] = clk
                    if clk and not prev and self.g(ref, m["S"]) and self.g(ref, m["R"]):
                        dval = self.g(ref, m["D"])
                        st = (dval, not dval)
                        self.ffpend[(ref, u)] = st
                        self.push(t + self.D["FF_CP"], "ffstate", (ref, u, st))
                elif pin in (m["S"], m["R"]):
                    key = (ref, u, "S" if pin == m["S"] else "R")
                    if self.g(ref, pin):
                        # THIS input was released, whatever the other one is doing. A pulse
                        # narrower than `tw_min` had no effect at all, so every change it
                        # scheduled is withdrawn -- and because none of them can land
                        # before `tw_min` (below), every one is still on the heap.
                        t0 = self.async_low_since.pop(key, None)
                        toks = self.async_tok.pop(key, ())
                        if (self.tw_min is not None and t0 is not None
                                and t - t0 < self.tw_min):
                            self._cancel(ref, u, toks)
                    else:
                        self.async_low_since.setdefault(key, t)
                    s, r = self.g(ref, m["S"]), self.g(ref, m["R"])
                    if not s and not r:
                        st, d = (True, True), self.D["FF_SD"]
                    elif not s:
                        st, d = (True, False), self.D["FF_SD"]
                    elif not r:
                        st, d = (False, True), self.D["FF_RD"]
                    else:
                        continue              # released: nothing to do
                    when = t + d
                    young = []
                    if self.tw_min is not None:
                        # The inputs holding this state LOW whose pulses are not yet
                        # `tw_min` wide: the change waits for the youngest of them, and is
                        # theirs to cancel if one ends narrow.
                        young = [k for k in ((ref, u, "S"), (ref, u, "R"))
                                 if k in self.async_low_since
                                 and self.async_low_since[k] + self.tw_min > t]
                        when = max([when] + [self.async_low_since[k] + self.tw_min
                                             for k in young])
                    if self.ffpend.get((ref, u), self.ff[(ref, u)]) != st:
                        self.ffpend[(ref, u)] = st
                        self.push(when, "ffstate", (ref, u, st))
                        for k in young:
                            self.async_tok.setdefault(k, []).append(self.seq)
        elif part == "74HC193":
            if pin == "14" or pin == "11" or pin in CTR_D:
                if self.g(ref, "14"):
                    new, d = 0, self.D["CTR_MR"]
                elif not self.g(ref, "11"):
                    new = sum(self.g(ref, dd) << i for i, dd in enumerate(CTR_D))
                    d = self.D["CTR_PL"]
                else:
                    return
                if self.ctrpend.get(ref, self.ctr[ref]) != new:
                    self.ctrpend[ref] = new
                    self.push(t + d, "ctrstate", (ref, new))
            elif pin == "5":
                clk = self.g(ref, "5")
                prev = self.ctrclk[ref]
                self.ctrclk[ref] = clk
                if clk and not prev and not self.g(ref, "14") and self.g(ref, "11"):
                    new = (self.ctrpend.get(ref, self.ctr[ref]) + 1) % 16
                    self.ctrpend[ref] = new
                    self.push(t + self.D["CTR_CP"], "ctrstate", (ref, new))
                self.eval_ctr_tcu(ref, t)
        else:
            self.eval_comb(ref, t)

    def _cancel(self, ref, u, toks):
        """Withdraw the `ffstate` events in `toks` -- the changes a too-narrow asynchronous
        pulse scheduled -- and put `ffpend[(ref, u)]` back to what is still scheduled: the
        last of this flip-flop's events left on the heap, or else its present state."""
        if not toks:
            return
        self.cancelled.update(toks)
        left = [(s, p[2]) for (_t, s, kind, p) in self.q
                if kind == "ffstate" and p[0] == ref and p[1] == u
                and s not in self.cancelled]
        if left:
            self.ffpend[(ref, u)] = max(left)[1]
        else:
            self.ffpend.pop((ref, u), None)

    def initialize(self):
        """Evaluate every device once, from the seeded state, so that nets nothing has
        driven yet reach their real values (the zero-delay model's `_comb()` does this
        implicitly by scanning every device on every pass)."""
        for _ in range(30):
            before = (dict(self.net), dict(self.ff), dict(self.ctr))
            t = self.now
            for ref, part in self.part.items():
                if part == "74HC74":
                    for u in (1, 2):
                        self.drive_ff_outputs(ref, u, t)
                elif part == "74HC193":
                    self.drive_ctr_outputs(ref, t)
                    self.eval_ctr_tcu(ref, t)
                else:
                    self.eval_comb(ref, t)
            self._drain()
            # level-sensitive inputs that were already at their asserted value when the
            # model was seeded never produce a net CHANGE, so force one evaluation of
            # every asynchronous input and every counter load/clear.
            t = self.now
            for ref, part in self.part.items():
                if part == "74HC74":
                    for u, m in DFF.items():
                        for role in ("S", "R"):
                            if m[role] in self.pin[ref]:
                                self.notify(ref, m[role], t)
                elif part == "74HC193":
                    for p in ("14", "11"):
                        if p in self.pin[ref]:
                            self.notify(ref, p, t)
            self._drain()
            if (self.net, self.ff, self.ctr) == before:
                break

    def _drain(self):
        guard = 0
        while self.q:
            guard += 1
            self.events += 1
            if guard > 400000:
                raise AssertionError("timed model did not settle")
            t, _s, kind, payload = heapq.heappop(self.q)
            self.now = t
            if kind == "net":
                net, val = payload
                if self.net.get(net) == val:
                    continue
                self.net[net] = val
                for (ref, pin) in self.sens.get(net, ()):
                    self.notify(ref, pin, t)
                for dst in self.rc_by_src.get(net, ()):
                    self._rc_drive(dst, t)
            elif kind == "rc":
                dst, tok, val = payload
                st = self.rc_state[dst]
                if tok != st["tok"]:
                    continue
                st["out"] = val
                self.set_net(t, dst, val)
            elif kind == "ffstate":
                if _s in self.cancelled:
                    self.cancelled.discard(_s)
                    continue
                ref, u, st = payload
                if self.ff[(ref, u)] == st:
                    continue
                self.ff[(ref, u)] = st
                self.drive_ff_outputs(ref, u, t)
            elif kind == "ctrstate":
                ref, new = payload
                if self.ctr[ref] == new:
                    continue
                self.ctr[ref] = new
                self.drive_ctr_outputs(ref, t)
                self.eval_ctr_tcu(ref, t)
            elif kind == "inputs":
                self._apply(payload, t)

    # -- the outer interface, matching Sim ---------------------------------
    def _apply(self, inputs, t):
        """Drive a batch of harness inputs at `t`: set every one, THEN notify, so the
        inputs of one batch are simultaneous with each other. This is the body `tick()`
        always had, moved here unchanged so a skewed tick can apply it twice."""
        changed = []
        inputs = {self.in_net.get(n, n): v for n, v in inputs.items()}
        for n, v in list(inputs.items()):
            if n in self.rc_net:
                # Through the channel's RC: the Schmitt sees the edge its own delay later.
                rise, fall = self.enc_rc[self.rc_net[n]]
                self.set_net(t + (rise if v else fall), n, v)
                del inputs[n]
        for n, v in inputs.items():
            if self.net.get(n) != v:
                changed.append((n, v))
            self.net[n] = v
            self.pending[n] = v
        for n, v in changed:
            for (ref, pin) in self.sens.get(n, ()):
                self.notify(ref, pin, t)

    def _begin_tick(self):
        """Start a tick `TICK_GAP_NS` after the last one came to rest, on the one clock."""
        self.t = self.now + TICK_GAP_NS
        self.now = self.t

    def tick(self, **inputs):
        """Apply one sub-tick's inputs and run the board to rest. With `skew == 0` (the
        default) every input is applied at the tick's t = 0, exactly as before `skew`
        existed. With `skew > 0` the encoder channels are applied at t = 0 and everything
        else -- the step clock with it -- at t = skew; with `skew < 0` the other way round."""
        self._begin_tick()
        first, later = inputs, {}
        if self.skew:
            enc = {n: v for n, v in inputs.items() if n in ENCODER_INPUTS}
            rest = {n: v for n, v in inputs.items() if n not in ENCODER_INPUTS}
            first, later = (enc, rest) if self.skew > 0 else (rest, enc)
        self._apply(first, self.t)
        if later:
            self.push(self.t + abs(self.skew), "inputs", later)
        self._drain()
        return self.net["DOSE_PULSE"]

    def tick_timed(self, *batches):
        """One tick whose inputs arrive at stated times: each batch is `(offset_ns,
        {net: value})`, applied at the tick's t = 0 plus its offset, batches at one offset
        in the order given. No harness drives this; it exists so that a device model can
        be tested at a pulse width no sub-tick produces (tests/test_timed_model.py)."""
        self._begin_tick()
        for offset, inputs in batches:
            if offset:
                self.push(self.t + offset, "inputs", inputs)
            else:
                self._apply(inputs, self.t)
        self._drain()
