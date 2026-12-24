"""Generator for hardware/juicer/sheets/interface.kicad_sch -- Task 6
(.superpowers/sdd/2026-09-12-wl-juicer/task-6-brief.md), REWORKED FOR FIBER IN STEP 9o PART A.

STEP 9o PART A (the owner's decisions of 2026-12-14; step-9o-brief.md). Both BNC loops are gone:
the reward arrives as light on U204 (Broadcom HFBR-2412TZ, threaded ST) and the witness leaves
as light from U206 (HFBR-1414TZ). There is no copper between this box and anything that touches
the far end, so the isolation boundary of Step 9f, the shell ties, the clamps, the TVSs, the
ferrites and the coax are retired with the BNCs. Their references are burnt, not reused
(juicer_refs.RETIRED_REFS); hardware/gen/link_designators.py publishes the new ones.
  * REWARD: light = a command. U204's open collector pulls REWARD_IN_RAW LOW against R19 (2.2k
    to +5V); U205 unit 1 (74HC14, CMOS thresholds) inverts it onto REWARD_IN, active HIGH as
    before. Dark -- fiber out, far end off, LED dead -- is REWARD_IN LOW: no dose. See
    _place_reward_receiver().
  * WITNESS: light = armed and idle. U205 unit 2 inverts WITNESS_OUT onto Q201's gate, and Q201
    sinks U206's LED through R213 (43R 1 % 1 W) from +5V. WITNESS_OUT HIGH -- a dose, a fault,
    a config pulse -- is dark, and so is this box with no power: the far receiver's pull-up then
    reads HIGH, exactly the level the BNC's released line gave. See _place_witness_transmitter().
  * STATUS: the third link, on the sensors sheet beside the MCU (gen_juicer_sensors.py).
The mux (stage 2 below) is unchanged. The text after this paragraph is the sheet's history
through Step 9n and describes the BNC loops as they were.

THE SHEET AS IT WAS THROUGH STEP 9n: wl-juicer's entire electrical
boundary with the outside world. One BNC in from wl-sync's J6 ("Reward driver out"), one
BNC out reporting every dose to wl-sync's J5B. Everything about the device's
trustworthiness -- that a recorded dose really happened, that a dead or unplugged box
reads as FAULT rather than silence -- passes through this one sheet.

Same house idiom as gen_juicer_power.py (Task 5, read first -- this file matches its
pattern deliberately): every component pin gets a global label at its own exact
schematic coordinate; two pins share a net iff their labels share text; no wires. Global
labels connect project-wide by name, which is what lets REWARD_IN (produced here) reach
Task 8's drive sheet, and ARM/DOSE_PULSE/CFG_PULSE (produced by Task 9, which does not
exist yet in this build) be consumed here, with no hierarchical sheet pins anywhere.

Three stages, matching the brief's own step numbering:

  1. THE INPUT CHAIN: BNC -> ferrite -> 100R -> {BAT54 reverse clamp, 3.6k -> opto LED}
     -> RWD_RTN -> J1's own shell (CHASSIS); isolated side -> pull-up -> 74HCT14 Schmitt ->
     REWARD_IN. The 3.6k/100R pair is not
     a free choice -- it is sized to hold wl-sync's own R203 comment true on THEIR board
     (see _place_input_chain()'s own docstring for the arithmetic and why it matters).

  2. THE WITNESS MULTIPLEXER: WITNESS_OUT = ARM ? DOSE_PULSE : CFG_PULSE, one 74HC157-
     class 2:1 mux. This is the sheet's most important part -- see
     _place_witness_mux()'s own docstring for why a hardware mux, not firmware
     discipline, is what keeps a dishonest supervisor from forging a delivered dose.

  3. THE ISOLATED OUTPUT DRIVER: a second opto, wired so the armed-idle state actively
     SINKS the witness line to J2's own shell (CHASSIS), never to GND -- wl-sync's own
     external pull-up (which this design must ask wl-sync to add, at 10k to 47k to +5V or
     10k to 18k to +3V3, the 10k nominal with +-1 % allowed -- a requirement, rulings R-L65,
     R-L70, R-L70a, R-L71;
     their standard inbound channel has none) is what turns a dead
     or unplugged box into a recorded FAULT rather than silence. See
     _place_output_driver()'s own docstring.

FIX ROUND 1 (coordinator review, task-6-report.md's own "Concerns" section triggered
this): three changes, none touching net topology. (1) R3 (input pull-up) raised 47k ->
100k, and TLP291's CTR rank pinned explicitly (TLP291_RANK) -- see place_tlp291()'s and
_place_input_chain()'s own docstrings and NOTE1 for the closed-not-deferred margin
arithmetic, worked against Toshiba's real datasheet (fetched and read directly, not
assumed, per this repo's own CLAUDE.md rule). (2) The ferrite beads (FB1/FB2) are
relabelled everywhere as differential-mode-only: the coordinator's own review found that
a series bead cannot touch common-mode current on a coax (which flows on the shield's
OUTSIDE), so design spec Sec.7.5's original "common-mode choke" ask was corrected at its
source (spec commit 4ca5163) to a clip-on ferrite on the assembled cable -- a BOM/
assembly item, not a schematic part; NOTE2 says so on-sheet now. (3) place_tlp291()'s own
Description property now states plainly that TLP291 (phototransistor, CTR-dependent) is
a substitution in KIND for TLP2361 (logic-output, CTR-independent), not merely a slower
part in the same class.

STEP 9f (ruling R-L60), "the isolation boundary": THE BOUNDARY RUNS THROUGH U1 AND U4.
Until this step both cable loops returned through GND -- U1's LED cathode and U4's emitter
sat on GND, and both BAT54S clamps went to +5V/GND -- while spec Sec.7.2 makes GND float,
meeting CHASSIS (every BNC shell, and through the braid wl-sync's DGND) only through the
power sheet's 1 Mohm. So in a battery-only box the input LED got ~4 uA steady (1 mA only for
microseconds per edge, through the EMC capacitors), the witness LOW existed only through
the input clamp's low-side diode into the reward cable, and while armed a reward command lifted GND ~4.9
V and drove the witness HIGH for the command's length: a 199 ms manual press decoded as one
dose whether or not the rotor turned (ngspice + netlist, the independent check of
2026-12-06). Any earthed cable on a bench (SWD, a scope) supplies the missing return and
hides all of it. The fix: everything between a BNC's centre pin and its shell -- J1/J2,
FB1/FB2, R1, R2, R8, the clamps, U1's LED, U4's phototransistor -- is CHASSIS-referenced
and touches neither +5V nor GND; each loop returns through its own net (RWD_RTN, WIT_RTN)
to CHASSIS through its own net tie (NT1, NT2) on its own connector's shell; the internal
side (U1's phototransistor, R3, U2, U3, R7, U4's LED) stays on GND. The power sheet's 1
Mohm, its 10 nF and the four feedthroughs are untouched. tests/test_isolation_boundary.py
checks it as topology; NOTE8 says it on-sheet.

FIX ROUND 1 OF STEP 9f (task-9f-review-1.md; rulings R-L61, R-L62): U1 and U4 are Rank GB,
the one rank Toshiba guarantees at the input's ~1 mA (TLP291_RANK); each line carries a
shell-referenced TVS beside its BAT54 (shell_tvs(), CDSOD323-T08L), because spec Sec.7.5
states the 8 kV panel threat and the BAT54's 30 V was otherwise the binding positive
rating; the witness bound is derived from VCE(sat)'s 0.3 V guarantee against wl-sync's
0.8 V V_IL (_place_output_driver()); NT1/NT2 leave the BOM (net_ties_out_of_bom()); and
the net ties' landing at their own shells is a geometric layout rule, not a DRC fact.

CONTRACT_NETS is exactly the five nets task-6-brief.md's coordinator-supplied "Exact
values" section names -- not the brief's own, narrower "Interfaces: Produces: REWARD_IN"
line, which omits WITNESS_OUT (this sheet's OTHER produced net, the mux's output) because
the brief was written before the coordinator caught that gap. RWD_IN_BNC and WITNESS_BNC
(the two panel pins, before their own series resistors) are real nets, deliberately not
contract nets -- nothing outside this sheet ever needs to name them.

Run directly: `python3 hardware/gen/gen_juicer_interface.py` (writes
hardware/juicer/sheets/interface.kicad_sch). Requires hardware/juicer/juicer.kicad_sch to
already exist (Task 4's output) -- build() reads it for this file's real ancestor path,
exactly as gen_juicer_power.py does.
"""
import re
from pathlib import Path

from link_designators import check_generated
from kicad_sch import (
    Sch, find_root_uuid, find_sheet_instance_path, pin_pos,
)
from juicer_routing import write_project
from juicer_refs import burn_retired, find_max_refs  # noqa: E402
from juicer_footprint_lock import lock_unit_footprints  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "juicer" / "sheets"
JUICER_ROOT_SCH = OUT.parent / "juicer.kicad_sch"
POWER_SCH = OUT / "power.kicad_sch"  # Task 5's own already-committed sibling -- read for
# find_max_refs() so this sheet's own next_ref() calls cannot re-mint a reference Task 5
# already used for a different physical part (kicad_sch.py's own Sch.ref_start docstring:
# "WHY THIS EXISTS" -- the exact defect class Task 8 hit against Task 5's own analogue,
# power.kicad_sch, in wl-sync's history). Confirmed necessary here empirically, not just
# theoretically: a first pass of this file, run without seeding, produced J1/R1/C1/U1/D1
# all colliding with power.kicad_sch's own already-used identical references -- caught by
# `kicad-cli sch export netlist`'s own "schematic has annotation errors" warning, exactly
# as kicad_sch.py's own docstring says it would be.
INTERFACE_SHEETFILE = "sheets/interface.kicad_sch"  # exactly as juicer.kicad_sch's own
# (sheet ...) block spells its Sheetfile property (gen_juicer.py's own
# f"sheets/{name}.kicad_sch") -- find_sheet_instance_path() matches on this literal string.

# ---------------------------------------------------------------------------
# Contract nets -- given verbatim by the coordinator's "Exact values" dispatch, NOT
# task-6-brief.md's own narrower "Interfaces" line (see module docstring). Task 10 checks
# the union across all five sheets is exactly 17; a typo here fails there, far from its
# cause, so self_check() below (same pattern gen_juicer_power.py established) catches it
# right here, at this sheet's own point of generation.
# ---------------------------------------------------------------------------
CONTRACT_NETS = {"REWARD_IN", "WITNESS_OUT", "DOSE_PULSE", "CFG_PULSE", "ARM",
                 "REQ_BUSY_N", "ARM_NO_REQ"}         # Step 9t fix round 2: U8's second section
assert len(CONTRACT_NETS) == 7

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad
# footprint libraries (kicad_pcb.footprint_pads() / a raw grep of the .pretty directory --
# see task-6-report.md for the specific commands), matching Task 5's own discipline, not
# assumed from a symbol's own default Footprint property (most of these parts do not even
# have one -- see below).
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"     # 74HC14 -- NO stock Footprint
# property on this symbol (checked: blank) -- same TI SN74HCT14D package wl-sync's own
# gen_breakout_taskpc_digital.py FOOTPRINT_SOIC14 constant uses for the identical part.
FOOTPRINT_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"     # 74LS157 -- also no stock
# Footprint property; confirmed present on disk (Package_SO.pretty) for a real SN74HC157
# family SOIC-16 (D-suffix) part, matching this project's hand-solderable-SOIC convention
# for every other 74-series part on this board (never TSSOP).
# STEP 9o Part A: the fiber parts. The HFBR land is this project's own, drawn from Broadcom
# AV02-0176EN p.10 (gen_wl_juicer_footprints.py build_hfbr_st()).
FOOTPRINT_HFBR = "wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded"
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"                 # AO3400A (1 G, 2 S, 3 D)
FOOTPRINT_R2512 = "Resistor_SMD:R_2512_6332Metric"            # the LED resistors, 1 W
FOOTPRINT_C_0805 = "Capacitor_SMD:C_0805_2012Metric"          # 10 uF, the BOM's existing part

# ---------------------------------------------------------------------------
# Layout grid -- every coordinate an exact multiple of 1.27mm (KiCad's schematic
# connection grid), same GRID() helper as gen_juicer_power.py.
# ---------------------------------------------------------------------------
G = 1.27


def GRID(v: float) -> float:
    return round(round(v / G) * G, 2)


SAT_DX = GRID(38.1)
SAT_DY = GRID(20.32)
GATE_DY = GRID(12.7)  # per-unit vertical spacing when stacking a multi-gate IC's own
# unused units -- same value wl-sync's own gen_breakout_taskpc_digital.py GATE_DY uses
# for its own 74HC14/74LS32 placements.

# EVERY stage below gets its own private ROW (Y values ROW_PITCH apart), never sharing a
# row with another stage's own reach -- gen_juicer_power.py's own ROW_PITCH comment
# documents the real coordinate-collision bug (two different stages' pins landing on an
# IDENTICAL point, silently shorting two unrelated nets) this discipline exists to make
# structurally impossible rather than merely re-checked harder. This sheet's own largest
# single reach is U2 (74HC14, 7 units stacked at GATE_DY=12.7mm -> ~88.9mm tall) and U3
# (74LS157, whose own pins span ~48.26mm) -- both comfortably inside one ROW_PITCH band.
ROW_PITCH = GRID(101.6)

# Row 0: the reward receiver and its bypass (Step 9o). Rows 0-1 were the input BNC chain.
Y_ROW0 = GRID(0)
X_RX, Y_RX = GRID(101.6), Y_ROW0         # U204: HFBR-2412TZ
X_RX_C, Y_RX_C = GRID(60.96), Y_ROW0     # C208: its 100 nF, pins 2-3
X_FLT_R, Y_FLT_R = GRID(142.24), Y_ROW0  # R218: the lit-width filter's series R (fix round 1, I-2)
X_FLT_C, Y_FLT_C = GRID(182.88), Y_ROW0  # C214: its C0G capacitor to GND

# Row 1: U205, the fiber links' 74HC14 (7 units stacked) and its decoupling.
Y_ROW1 = GRID(1 * ROW_PITCH)
X_HC, Y_HC = GRID(101.6), Y_ROW1         # U205
X_HC_C = GRID(60.96)                     # C209, at the power unit's row

# Row 2: pull-up + 74HC14 Schmitt (7 units stacked) -> REWARD_IN. Private row: 7 units at
# GATE_DY=12.7mm reach ~88.9mm, well inside ROW_PITCH=101.6mm before Row 3 begins.
Y_ROW2 = GRID(2 * ROW_PITCH)
X_R3, Y_R3 = GRID(20), Y_ROW2            # R3: 100k pull-up, opto1 collector -> +5V
# (fix round 1: was 47k -- see _place_input_chain()'s own docstring and NOTE1)
X_U2, Y_U2 = GRID(60.96), Y_ROW2         # U2: 74HC14, unit 1 (the real Schmitt gate)

# Row 3: the witness mux + its two remaining defensive pull resistors -- own private
# row. (A third, on ARM, was removed at Task 7 fix round 3 -- ARM now has a real
# low-impedance driver project-wide; see _place_witness_mux()'s own docstring.)
Y_ROW3 = GRID(3 * ROW_PITCH)
X_U3, Y_U3 = GRID(101.6), Y_ROW3 + GRID(25.4)  # U3: 74LS157 (74HC157-class mux)
X_R5, Y_R5 = GRID(20), Y_ROW3 + SAT_DY    # R5: 100k, DOSE_PULSE -> GND (idle-LOW)
X_R6, Y_R6 = GRID(20), Y_ROW3 + 2 * SAT_DY  # R6: 100k, CFG_PULSE -> +5V (idle-HIGH)

# Row 4: the witness transmitter (Step 9o). Rows 4-5 were the output opto and the BNC.
Y_ROW4 = GRID(4 * ROW_PITCH)
X_TX_R, Y_TX_R = GRID(20), Y_ROW4        # R213: 43R 1 % 1 W, +5V -> the LED's anode
X_TX, Y_TX = GRID(60.96), Y_ROW4         # U206: HFBR-1414TZ
X_TX_Q, Y_TX_Q = GRID(101.6), Y_ROW4     # Q201: AO3400A, the LED's low-side switch
X_TX_RG, Y_TX_RG = GRID(142.24), Y_ROW4  # R214: 100k, Q201's gate to GND

# Row 5: the transmitter's local supply capacitors (Broadcom AV02-0176EN Figure 11).
Y_ROW5 = GRID(5 * ROW_PITCH)
X_TX_CB, Y_TX_CB = GRID(20), Y_ROW5      # C210: 10 uF
X_TX_CS, Y_TX_CS = GRID(60.96), Y_ROW5   # C211: 100 nF

# Rows 6+: on-sheet annotation text blocks -- documentation only, no electrical meaning.
X_NOTE = GRID(20)
Y_NOTE1 = GRID(6 * ROW_PITCH)   # Step 9o: the reward receiver
Y_NOTE2 = GRID(7 * ROW_PITCH)   # Step 9o: no copper crosses the panel
Y_NOTE3 = GRID(8 * ROW_PITCH)   # Step 9o: the fiber parts and the fiber
Y_NOTE4 = GRID(9 * ROW_PITCH)   # Step 9o: layout for Part B
Y_NOTE5 = GRID(10 * ROW_PITCH)  # the witness mux (verbatim)
Y_NOTE6 = GRID(11 * ROW_PITCH)  # Step 9o: the witness transmitter, the far pull-up
Y_NOTE7 = GRID(12 * ROW_PITCH)  # build-incompleteness pull resistors + part substitutions
Y_NOTE8 = GRID(13 * ROW_PITCH)  # Step 9o: the isolation boundary retired
NOTE_DY = GRID(5.08)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> float:
    """One multi-line documentation note -- Sch.text() forbids embedded newlines, so a
    paragraph is one call per line, stacked at NOTE_DY -- same convention as
    gen_juicer_power.py's own note_block(). Returns the y at which the next note may start:
    one blank row below this note's last line (gen_juicer_sensors.py's convention).
    _place_annotations() starts each note at max(its Y_NOTEn slot, that y), so a note that
    outgrows its ROW_PITCH band pushes the ones below it down instead of overprinting them
    (Step 9h review 1, M-4: NOTE1 had grown into NOTE2, and NOTE2/6/7 into the next)."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)
    return GRID(y0 + (len(lines) + 1) * NOTE_DY)


# ---------------------------------------------------------------------------
# Shared placement helpers -- duplicated rather than imported, same convention
# gen_juicer_power.py's own module comment gives for this (kicad_sch.py is this
# project's shared machinery; another generator file is not).
# ---------------------------------------------------------------------------


# GL's RC (Step 9n Part 1b): references from the late block (juicer_refs.LATE_REF_BASE), so no
# reference already in a document moves.
GL_R_REF, GL_C_REF, GL_RC_NODE = "R212", "C207", "L_RC"


def two_pin(sch, libname, symname, ref_prefix, value, x, y, net1, net2, footprint=""):
    """Place a 2-pin part between two labelled nets. Identical to gen_juicer_power.py's
    own two_pin()."""
    ref = sch.next_ref(ref_prefix)
    pins = sch.place(libname, symname, ref, value, x, y, footprint=footprint)
    x1, y1 = pin_pos(x, y, pins["1"])
    sch.label(net1, x1, y1)
    x2, y2 = pin_pos(x, y, pins["2"])
    sch.label(net2, x2, y2)
    return ref


# ---------------------------------------------------------------------------
# STEP 9o PART A -- THE FIBER LINKS (the owner's decisions of 2026-12-14)
# ---------------------------------------------------------------------------
# One source for every figure the two links below rest on: Broadcom AV02-0176EN, "HFBR-14xxZ and
# HFBR-24xxZ Series, Low-Cost, 820-nm Miniature Link Fiber-Optic Components with ST, SMA, SC and
# FC Ports", June 23, 2025 (read in full; .superpowers/sdd/2026-09-12-wl-juicer/datasheets/).
# hardware/gen/fiber_links.py does the arithmetic with these numbers, and tests/test_fiber_links.py
# holds it; this block only names them for the placement code.
#
# The late block (juicer_refs.LATE_REF_BASE) carries every new part, by name, so nothing placed
# before or after them moves.
RX_REWARD_U, RX_REWARD_C = "U204", "C208"
HC_U, HC_C = "U205", "C209"
FLT_R, FLT_C = "R218", "C214"
TX_WIT_U, TX_WIT_R, TX_WIT_Q, TX_WIT_RG = "U206", "R213", "Q201", "R214"
TX_WIT_CB, TX_WIT_CS = "C210", "C211"

RX_VALUE = "HFBR-2412TZ"
TX_VALUE = "HFBR-1414TZ"
# R19, the receiver's pull-up. Two bounds (AV02-0176EN p.26):
#   dark, the output must read HIGH: IOH <= 250 uA (VO = 18 V, PR < -40 dBm); 2.2k at +1 % drops
#     <= 0.556 V, so REWARD_IN_RAW >= 4.788 - 0.556 = 4.23 V, over the 74HC14's VT+ max of 3.15 V
#     at 4.5 V (TI SCHS129G Sec.6.5) and over even its 6 V row's 4.2 V;
#   lit, the output must sink it: VOL <= 0.5 V at IO = 8 mA (PR > -24 dBm); 2.2k at -1 % from
#     5.184 V asks <= 2.4 mA, a third of the tested current, and 0.5 V sits 0.4 V under VT- min
#     0.9 V. A 74HCT14 (U7) would have VT- min 0.5 V (SCLS225G): no margin, so U205 is HC.
REWARD_PULLUP_VALUE = "2.2k 1%"
# R213, the witness LED's resistor: (V(+5V) - VF - I x RDS(on)) / R, held inside 60-100 mA over
# the +5V window (4.788-5.184 V, the power sheet's divider), VF 1.48-2.09 V at 60 mA (p.19) and R
# at +-1 %: 61.0-87.0 mA (fiber_links.led_current_window()). At or above 60 mA the launched power
# is the datasheet's guaranteed row; below 100 mA dc is the absolute maximum (p.18). Dissipation
# <= 0.33 W at 87 mA, so a 1 W 2512.
TX_R_VALUE = "43R 1% 1W"
TX_FET_VALUE = "AO3400A"
TX_GATE_PULLDOWN = "100k"
# R218 / C214, the minimum-lit-width filter (fix round 1, review I-2, ruling R-L94): REWARD_IN_RAW
# -> R218 -> REWARD_IN_FILT (C214 to GND) -> U205 unit 1. The receiver answers in ~0.1 us
# (AV02-0176EN: tPLH 72 ns, tPHL 46 ns typical), and between -40 and -24 dBm its output is not
# specified, so it may chatter; U16's monostable (~10 us, retriggerable) would count any lit
# interval over ~10 us. With tau = 10k x 10 nF the node must fall from its dark level to U205's
# VT- before the 74HC14 switches: an ISOLATED lit pulse under 54.9 us is rejected at every corner (tau 1 %/5 %
# low, the dark level low, VT- at its maximum), typically ~85 us; a 1 ms command is detected
# within 238 us at every corner (4.2x margin); release takes <= 0.21 ms, inside the 5 ms gap.
# fiber_links.filter_* holds the arithmetic and tests/test_fiber_links.py the corners, with the
# unfiltered and 1 nF boards as negative controls. It does not stop slow light (lamp flicker,
# daylight), nor a train of short pulses lit more than about half the time (chatter at the
# threshold walks C214 down; re-review 1 m-1): the caps, the unplug-first rule and the link budget
# are the guard there, and the peers' dark power edges stay mandatory.
FLT_R_VALUE = "10k 1%"
FLT_C_VALUE = "10nF C0G"


def _no_connects(sch, x, y, pins, numbers):
    for num in numbers:
        px, py = pin_pos(x, y, pins[num])
        sch.no_connect(px, py)


def _place_reward_receiver(sch, refs):
    """STEP 9o PART A: the reward command arrives as light. U204, HFBR-2412TZ: pin 2 VCC on +5V,
    pins 3 and 7 COMMON on GND, pin 6 DATA (open collector, no internal pull-up) on
    REWARD_IN_RAW, pins 1/4/5/8 NC (connected to each other inside, p.25 note 1). C208, 100 nF
    from pin 2 to pin 3: "a bypass capacitor (100 nF) is required ... with lead lengths ... not
    exceeding 20 mm" (p.26 note; the land puts it beside the pins -- Part B places it). R19
    (2.2k 1 %, placed by the caller where the old 100k sat, so it keeps its reference) pulls
    REWARD_IN_RAW to +5V; R218/C214 (the lit-width filter, fix round 1) feed REWARD_IN_FILT, and
    U205 unit 1 inverts it onto REWARD_IN. A lit interval under ~55 us never reaches U205.

    THE SENSE, AND EVERY STATE OF IT:
      lit   (the far LED on, the fiber in, >= -24 dBm) -> DATA sinks -> REWARD_IN_RAW LOW ->
            REWARD_IN HIGH: a command, as the BNC's HIGH was. The sequencer counts the
            rising edge (spec Sec.2.1), unchanged.
      dark  (far LED off, the fiber pulled or cut, the far end unpowered, the port capped,
            < -40 dBm) -> DATA released -> REWARD_IN_RAW HIGH -> REWARD_IN LOW: no command.
      between -40 and -24 dBm the output is not specified: a damaged fiber or a stray light
            into an open port can toggle it. That is the ambient-light hazard the welfare
            review records (docs/fiber-welfare-review.md): keep the reward port capped when
            no fiber is fitted.
      U204 unpowered: it shares +5V with U205, the counter and the queue, so nothing it does
            then is read; U205's input then sits at R19's +5V, i.e. no command.
      power-up: POR (the sequencer's 100k x 1 uF into an HCT14, VT+ 1.2-2.1 V) holds the queue
            cleared, asynchronously, for about 27-58 ms after +5V rises (calculated; spec Sec.12
            measures it; fix round 1, I-3 -- "75-80 ms" assumed a mid-rail threshold), so any edge U204 makes while settling, or a far
            LED already lit, is cleared, not queued. AN EDGE AFTER POR RELEASES
            AND BEFORE ARM IS DISCARDED (Step 9t): QUEUE_CLR = NOT(ARM) holds the queue at zero
            until ARM rises (spec Sec.2.2). Broadcom publishes no settling time for the receiver, so spec
            Sec.12's fiber row measures it at power-up against the POR window.
    """
    pins = sch.place("wl-juicer", RX_VALUE, RX_REWARD_U, RX_VALUE, X_RX, Y_RX,
                     footprint=FOOTPRINT_HFBR,
                     extra_props={"Description": "Reward command receiver, fiber, threaded ST: "
                                                 "light = command (REWARD_IN HIGH), dark = none"})
    for num, net in (("2", "+5V"), ("3", "GND"), ("7", "GND"), ("6", "REWARD_IN_RAW")):
        px, py = pin_pos(X_RX, Y_RX, pins[num])
        sch.label(net, px, py)
    _no_connects(sch, X_RX, Y_RX, pins, ("1", "4", "5", "8"))
    cp = sch.place("Device", "C", RX_REWARD_C, "100nF", X_RX_C, Y_RX_C, footprint=FOOTPRINT_C_SMALL)
    sch.label("+5V", *pin_pos(X_RX_C, Y_RX_C, cp["1"]))
    sch.label("GND", *pin_pos(X_RX_C, Y_RX_C, cp["2"]))

    # U205: the fiber links' Schmitt inverters. A spare unit of nothing: U7 has none left (unit 1
    # was this input; 2 is the index hold, 3-6 are GL). CD74HC14M96, the BOM's existing line
    # (U202's), TI SCHS129G.
    # The lit-width filter (fix round 1, I-2): R218 and C214 between the receiver and U205 unit 1.
    rp = sch.place("Device", "R", FLT_R, FLT_R_VALUE, X_FLT_R, Y_FLT_R, footprint=FOOTPRINT_R)
    sch.label("REWARD_IN_RAW", *pin_pos(X_FLT_R, Y_FLT_R, rp["1"]))
    sch.label("REWARD_IN_FILT", *pin_pos(X_FLT_R, Y_FLT_R, rp["2"]))
    fc = sch.place("Device", "C", FLT_C, FLT_C_VALUE, X_FLT_C, Y_FLT_C, footprint=FOOTPRINT_C_SMALL)
    sch.label("REWARD_IN_FILT", *pin_pos(X_FLT_C, Y_FLT_C, fc["1"]))
    sch.label("GND", *pin_pos(X_FLT_C, Y_FLT_C, fc["2"]))

    for unum, a, y in ((1, "REWARD_IN_FILT", "REWARD_IN"), (2, "WITNESS_OUT", "WIT_TX_ON")):
        uy = Y_HC + (unum - 1) * GATE_DY
        up = sch.place("74xx", "74HC14", HC_U, "74HC14", X_HC, uy, unit=unum,
                       footprint=FOOTPRINT_SOIC14,
                       extra_props={"Description": "Hex Schmitt-trigger inverter (CMOS thresholds)"})
        in_p, out_p = {1: ("1", "2"), 2: ("3", "4")}[unum]
        sch.label(a, *pin_pos(X_HC, uy, up[in_p]))
        sch.label(y, *pin_pos(X_HC, uy, up[out_p]))
    for unum, in_p, out_p in ((3, "5", "6"), (4, "9", "8"), (5, "11", "10"), (6, "13", "12")):
        uy = Y_HC + (unum - 1) * GATE_DY
        up = sch.place("74xx", "74HC14", HC_U, "74HC14", X_HC, uy, unit=unum, footprint=FOOTPRINT_SOIC14)
        sch.label("GND", *pin_pos(X_HC, uy, up[in_p]))
        sch.no_connect(*pin_pos(X_HC, uy, up[out_p]))
    pwr_y = Y_HC + 6 * GATE_DY
    pp = sch.place("74xx", "74HC14", HC_U, "74HC14", X_HC, pwr_y, unit=7, footprint=FOOTPRINT_SOIC14)
    sch.label("GND", *pin_pos(X_HC, pwr_y, pp["7"]))
    sch.label("+5V", *pin_pos(X_HC, pwr_y, pp["14"]))
    cp = sch.place("Device", "C", HC_C, "100nF", X_HC_C, pwr_y, footprint=FOOTPRINT_C_SMALL)
    sch.label("+5V", *pin_pos(X_HC_C, pwr_y, cp["1"]))
    sch.label("GND", *pin_pos(X_HC_C, pwr_y, cp["2"]))

    refs["reward_rx_u"] = RX_REWARD_U
    refs["reward_rx_c"] = RX_REWARD_C
    refs["link_schmitt_u"] = HC_U
    refs["link_schmitt_c"] = HC_C
    refs["reward_filter_r"] = FLT_R
    refs["reward_filter_c"] = FLT_C


def _place_witness_transmitter(sch, refs):
    """STEP 9o PART A: the witness leaves as light. WITNESS_OUT -> U205 unit 2 (inverter) ->
    WIT_TX_ON -> Q201's gate (AO3400A; R214 100k to GND holds it off whenever U205 is not
    driving). Q201's drain sinks U206's cathode (pin 3, WIT_LED_K); the anode pins 2/6/7 sit on
    WIT_LED_A, fed from +5V through R213 (43R 1 % 1 W). C210 10 uF and C211 100 nF hold +5V
    at the transmitter (Broadcom AV02-0176EN Figure 11: 10 uF + 100 nF on the driver's supply).

    THE SENSE (Xcon's proposal, confirmed; spec Sec.2.3 as amended):
      WITNESS_OUT LOW  (armed, idle)                         -> WIT_TX_ON HIGH -> LED LIT
      WITNESS_OUT HIGH (a dose, a fault, a config pulse)     -> WIT_TX_ON LOW  -> LED DARK
      +5V absent (box off, battery flat)                     -> nothing lit    -> DARK
      U205 unpowered or its output undefined                 -> R214 holds Q201 off -> DARK
    At the far receiver (an HFBR-2412TZ or equivalent, open collector, pull-up to the reader's
    rail): LIT -> LOW, DARK -> HIGH. So the far pin carries the BNC line's levels exactly: LOW
    = armed and healthy, a HIGH pulse = a dose, HIGH beyond T_fault = fault, inhibited, off or
    unplugged. A pulled fiber is dark: fault, as an unplugged coax was. THE FAR PULL-UP HAS A
    NEW CEILING: the receiver leaks up to 250 uA dark (p.26), so the pull-up must hold a HIGH
    against it -- R_pu <= (V_pu,min - V_IH - guard) / 250 uA: 3.94k to a 3.135 V rail for an
    LVC541 (docs/fiber-interface-draft.md). wl-sync's 15k to +3V3 would read a dark fiber as
    LOW -- armed and healthy -- the unsafe reading.

    A SHORTED Q201 (or a far LED driver stuck) holds the far end LOW: doses and faults are
    masked, as a shorted U9 masked them before. The witness-paced kiosk then sees no dose
    complete and stops at its 15 outstanding (docs/fiber-interface-draft.md, "Witness pacing").
    """
    pins = sch.place("wl-juicer", TX_VALUE, TX_WIT_U, TX_VALUE, X_TX, Y_TX,
                     footprint=FOOTPRINT_HFBR,
                     extra_props={"Description": "Witness transmitter, fiber, threaded ST: lit = "
                                                 "armed idle, dark = dose / fault / off"})
    for num, net in (("2", "WIT_LED_A"), ("6", "WIT_LED_A"), ("7", "WIT_LED_A"), ("3", "WIT_LED_K")):
        sch.label(net, *pin_pos(X_TX, Y_TX, pins[num]))
    _no_connects(sch, X_TX, Y_TX, pins, ("1", "4", "5", "8"))
    rp = sch.place("Device", "R", TX_WIT_R, TX_R_VALUE, X_TX_R, Y_TX_R, footprint=FOOTPRINT_R2512)
    sch.label("+5V", *pin_pos(X_TX_R, Y_TX_R, rp["1"]))
    sch.label("WIT_LED_A", *pin_pos(X_TX_R, Y_TX_R, rp["2"]))
    qp = sch.place("Transistor_FET", "Q_NMOS_GSD", TX_WIT_Q, TX_FET_VALUE, X_TX_Q, Y_TX_Q,
                   footprint=FOOTPRINT_SOT23)
    for num, net in (("1", "WIT_TX_ON"), ("2", "GND"), ("3", "WIT_LED_K")):
        sch.label(net, *pin_pos(X_TX_Q, Y_TX_Q, qp[num]))
    gp = sch.place("Device", "R", TX_WIT_RG, TX_GATE_PULLDOWN, X_TX_RG, Y_TX_RG, footprint=FOOTPRINT_R)
    sch.label("WIT_TX_ON", *pin_pos(X_TX_RG, Y_TX_RG, gp["1"]))
    sch.label("GND", *pin_pos(X_TX_RG, Y_TX_RG, gp["2"]))
    for ref, value, x, y, fp in ((TX_WIT_CB, "10uF", X_TX_CB, Y_TX_CB, FOOTPRINT_C_0805),
                                 (TX_WIT_CS, "100nF", X_TX_CS, Y_TX_CS, FOOTPRINT_C_SMALL)):
        cp = sch.place("Device", "C", ref, value, x, y, footprint=fp)
        sch.label("+5V", *pin_pos(x, y, cp["1"]))
        sch.label("GND", *pin_pos(x, y, cp["2"]))

    refs["witness_tx_u"] = TX_WIT_U
    refs["witness_tx_r"] = TX_WIT_R
    refs["witness_tx_q"] = TX_WIT_Q
    refs["witness_tx_gate_r"] = TX_WIT_RG
    refs["witness_tx_c"] = (TX_WIT_CB, TX_WIT_CS)


def _place_input_chain(sch, refs):
    """Step 1, AS OF STEP 9o PART A: the reward receiver (_place_reward_receiver(): U204, C208,
    U205 unit 1), R19 its pull-up, then U7 -- the 74HCT14 whose unit 1 read the TLP291's node
    and is now spare, unit 2 the encoder index's inverter, units 3-6 GL -- with its 100 nF.

    THE RETIRED CHAIN (Task 6 to Step 9n; spec Sec.4.1 before Step 9o): J4 (BNC) -> FB1 -> R17
    100R 1 % -> {D4 BAT54, TVS1} -> R18 3.6k 1 % -> U6 (TLP291 GB) LED -> RWD_RTN -> NT1 ->
    J4's shell. The 3.6k/100R pair was sized to keep wl-sync's R203 premise true; R19 was
    100k for the phototransistor's CTR. None of it applies to light: the receiver's output is
    a logic-level open collector whose two guaranteed states (VOL at 8 mA, IOH at 250 uA) set
    R19 alone (REWARD_PULLUP_VALUE). git history holds the chain's full reasoning
    (gen_juicer_interface.py at 3edcce1).

    UNIT 2 IS NOT THIS SHEET'S (Task 9d Step 8g): it inverts the rotor encoder's index,
    ENCODER_Z -> ENC_Z_N, for the witness stage's NEAR latch on the sequencer sheet.
    """
    # STEP 9o PART A (the owner's decisions of 2026-12-14): the BNC, its ferrite, series R, clamp,
    # TVS, LED resistor, opto and shell tie are retired. Their references are minted and burnt in
    # the order they were placed, so R19, U7 and everything on the later sheets keep theirs
    # (juicer_refs.RETIRED_REFS). The reward now arrives as light on U204.
    burnt = burn_retired(sch, "interface", ("J", "FB", "R", "D", "TVS", "R", "U"))
    _place_reward_receiver(sch, refs)
    r3 = two_pin(sch, "Device", "R", "R", REWARD_PULLUP_VALUE, X_R3, Y_R3, "+5V", "REWARD_IN_RAW",
                 footprint=FOOTPRINT_R)
    burnt += burn_retired(sch, "interface", ("NT",))
    refs["retired_input"] = burnt

    # TASK 11 (BOM lock), recorded at Task 9d Step 8g's fix: THE VALUE "SN74HCT14D" IS AN
    # OBSOLETE ORDERABLE. DigiKey's product-details API (2026-11-07): SN74HCT14D Obsolete,
    # with stock (18 540 at that date), and SN74HCT14DR -- the same TI part on reel, same
    # SOIC-14 package and die -- Active (1 542). Task 11 locks the part number to the -DR
    # orderable; this Value is left alone until then. THE TOOL MISREPORTS IT: kicad-happy's
    # lifecycle_audit.py (kicad skill 2.1.0, line 219) takes the first of three keyword
    # results whose MPN shares the queried one's first six characters, so it returns
    # SN74HCT14DR's "Active" for SN74HCT14D. Check this part by exact product details, not
    # by that audit. Unit 1's HCT (TTL-threshold) input was chosen for the
    # opto's pull-up node (this function's docstring), so keep HCT; unit 2 (the index
    # hold's inverter) reads 5 V CMOS and would work with either. The
    # sequencer's shared inverter is the same part (gen_juicer_sequencer.py,
    # _place_control_logic()).
    u2_ref = sch.next_ref("U")
    # STEP 9o PART A: UNIT 1 IS SPARE. It read the TLP291's pull-up node; the fiber receiver's
    # open collector is read by U205 (a 74HC14, CMOS thresholds), because this HCT part's VT- min
    # of 0.5 V would leave no margin over the receiver's VOL max of 0.5 V (_place_reward_receiver()).
    # Tied off by the project's convention: input on GND, output no_connect.
    p1 = sch.place(
        "74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, Y_U2, unit=1, footprint=FOOTPRINT_SOIC14,
        extra_props={"Description": "Hex Schmitt-trigger inverter"},
    )
    ix, iy = pin_pos(X_U2, Y_U2, p1["1"])
    sch.label("GND", ix, iy)
    ox, oy = pin_pos(X_U2, Y_U2, p1["2"])
    sch.no_connect(ox, oy)

    # UNIT 2 IS THE WITNESS STAGE'S INDEX INVERTER (Task 9d Step 8g; placed for W', and
    # unchanged since ruling R-L43 rewired W''s flip-flop into NB): ENCODER_Z -> ENC_Z_N,
    # both global labels, so the encoder's index crosses from the sequencer sheet (where its
    # connector and every other consumer are) to this package and back. It drives the
    # asynchronous SET of NEAR -- two 74HC74 stages, set while Z is HIGH -- placed in
    # gen_juicer_sequencer.py's _place_witness(). It only SETS them, while the rotor is in
    # the index window; what clears NEAR is a forward B edge with Z LOW, on the sequencer
    # sheet, not anything here. A spare unit of a part already placed, so
    # no package and no BOM line: the same SN74HCT14D (TI SCLS225G) as unit 1 and the
    # sequencer's shared inverter, on the same +5V/GND as the rest of the logic, decoupled
    # by this package's own 100nF. Its input sees the index gate's 74HC
    # output (Step 9n; the encoder's own Z ends at that gate on the sequencer sheet), well clear of the
    # HCT thresholds; the Schmitt action is a bonus on a cable signal, not a requirement.
    up = sch.place("74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, Y_U2 + GATE_DY, unit=2,
                   footprint=FOOTPRINT_SOIC14)
    px, py = pin_pos(X_U2, Y_U2 + GATE_DY, up["3"])
    sch.label("ENCODER_Z", px, py)
    px, py = pin_pos(X_U2, Y_U2 + GATE_DY, up["4"])
    sch.label("ENC_Z_N", px, py)

    # UNITS 3-6 ARE GL's (Step 9n Part 1b; spec Sec.6.1, the owner's ruling of 2026-12-13): the
    # gate that withholds the index latch's v >= 192 term while L -- an unlocked twin of NEAR's
    # two stages, U203 on the sequencer sheet -- is set. Until then they were spare, inputs on
    # GND. Their nets are global labels to the sequencer sheet, where U201's two spare AND3s and
    # the index latch are:
    #   u3  V_LT_192    -> V_GE_192_G   (v >= 192)
    #   u4  L_RC        -> L_D          (L, delayed: the Schmitt reads the RC node below)
    #   u5  L_D         -> L_N_D        (NOT L_D)
    #   u6  HONOUR_EN   -> V_LT_OR_L    (NOT (v >= 192 AND NOT L_D)), into U39 in place of V_LT_192
    # THE RC, AND WHY IT IS HERE. L is set by the same Z rise that clocks the index latch U33, so
    # L must reach U33's D later than U33's hold time after that clock, with the threshold skew
    # between this package's input and U33's clock input on top. 10k 1 % (ERJ-3EKF1002V) and
    # 1 nF C0G (GCM1885C1H102JA16D), both already on the BOM, from U201.u2's output (L_N) to
    # this Schmitt's input: tau 9.4-10.7 us, and the node falls to VT- (SCLS225G Sec.6.5: 0.5-1.4 V
    # over VCC 4.5-5.5 V) no sooner than 12.4 us after a settled node starts, and no sooner than
    # 2.3 us however recently L cleared (0.4 V of hysteresis at least: 2.37 us on the 5.5 V row,
    # 2.7 us on the 4.5 V row). The race is under 19 ns (spec Sec.6.1). The RC is on the falling
    # node of L's set, so the set is the long edge and the clear (2.8-6.1 us) the short one. R and C sit at this pin, so the 10k node is short.
    for unum, in_p, out_p, a, y in ((3, "5", "6", "V_LT_192", "V_GE_192_G"),
                                    (4, "9", "8", GL_RC_NODE, "L_D"),
                                    (5, "11", "10", "L_D", "L_N_D"),
                                    (6, "13", "12", "HONOUR_EN", "V_LT_OR_L")):
        uy = Y_U2 + (unum - 1) * GATE_DY
        up = sch.place("74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, uy, unit=unum, footprint=FOOTPRINT_SOIC14)
        px, py = pin_pos(X_U2, uy, up[in_p])
        sch.label(a, px, py)
        px, py = pin_pos(X_U2, uy, up[out_p])
        sch.label(y, px, py)
    for ref, sym, value, net1, net2, dx in ((GL_R_REF, "R", "10k", "L_N", GL_RC_NODE, 2),
                                           (GL_C_REF, "C", "1nF", GL_RC_NODE, "GND", 3)):
        pins = sch.place("Device", sym, ref, value, X_U2 + dx * SAT_DX, Y_U2 + 3 * GATE_DY,
                         footprint=FOOTPRINT_R if sym == "R" else FOOTPRINT_C_SMALL)
        sch.label(net1, *pin_pos(X_U2 + dx * SAT_DX, Y_U2 + 3 * GATE_DY, pins["1"]))
        sch.label(net2, *pin_pos(X_U2 + dx * SAT_DX, Y_U2 + 3 * GATE_DY, pins["2"]))

    pwr_y = Y_U2 + 6 * GATE_DY
    pp = sch.place("74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, pwr_y, unit=7, footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_U2, pwr_y, pp["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_U2, pwr_y, pp["14"])
    sch.label("+5V", vx, vy)
    cap = two_pin(sch, "Device", "C", "C", "100nF", X_U2 - SAT_DX, Y_U2, "+5V", "GND", footprint=FOOTPRINT_C_SMALL)

    refs["input_pullup_r"] = r3
    refs["input_schmitt_u"] = u2_ref
    refs["input_schmitt_decouple_c"] = cap
    refs["gl_rc"] = (GL_R_REF, GL_C_REF)


def _place_witness_mux(sch, refs):
    """Step 2: WITNESS_OUT = ARM ? DOSE_PULSE : CFG_PULSE -- the sheet's most important
    part (NOTE5 restates the brief's own verbatim reasoning on-sheet).

    U3 (74xx:74LS157, "74HC157-class", real extends-free installed part -- confirmed no
    separate "74HC157" symbol exists at all, so unlike U2 there is no substitution here,
    only a Value override to the intended TTL-compatible part, SN74HC157N/D):
    real 74157 truth table (standard, well-documented industry part, unchanged across
    every logic family in this series) -- output Z = I0 while select S is LOW, Z = I1
    while S is HIGH; /E (active-LOW enable) forces every Z LOW when HIGH. Channel 'a'
    only carries real work: S=ARM, I0a=CFG_PULSE, I1a=DOSE_PULSE, Za=WITNESS_OUT
    [contract net]. So ARM HIGH (armed) selects DOSE_PULSE onto WITNESS_OUT, and ARM LOW
    (disarmed) selects CFG_PULSE -- matching design spec Sec.4.2's own "AND: ARM" framing
    (ARM enables/selects the armed path) and Sec.4.3's mux truth table exactly. /E (pin
    15) -> GND: permanently enabled, same "active-low enable tied permanently enabled"
    convention wl-sync's own place_octal_buffer() uses for its analogous OE pins.

    STEP 9t FIX ROUND 2: channel 'b' makes ARM_NO_REQ = ARM AND REQ_BUSY_N (I0b = GND, I1b =
    REQ_BUSY_N, same select), the sequencer's dose-start permit
    (gen_juicer_sequencer.py _place_request_hold_off()). It was the nearest spare gate.

    Channels c/d are genuinely unused on the same physical die: both data inputs of
    each tied to GND, each Z output no_connect -- same "never leave a CMOS input
    floating" discipline as U2's own unused gates.

    R5/R6: THIS BUILD IS INCOMPLETE -- Task 9 (the sequencer sheet that actually
    drives DOSE_PULSE/CFG_PULSE) does not exist yet, so without these two weak (100k)
    pull resistors, I0a/I1a would float exactly the way gen_juicer_power.py's own
    Q3_GATE would have floated against QUIET before that file's own defensive pull-up
    (same fix, same reasoning, restated in NOTE7): each resistor's DIRECTION matches
    that net's own idle baseline (design spec Sec.2.2/2.2.1), not an arbitrary choice
    -- R5 pulls DOSE_PULSE to GND (its own idle-LOW baseline), R6 pulls CFG_PULSE to
    +5V (its own idle-HIGH baseline). 100k is weak enough that Task 9's real
    push-pull outputs will overpower both trivially once that sheet exists, exactly
    as gen_juicer_power.py's own docstring states for QUIET/Q3_GATE.

    NO DEFENSIVE PULL ON S (ARM) -- REMOVED, Task 7 fix round 3, not merely
    superseded: ARM now has a real, low-impedance driver project-wide (the sequencer
    sheet's own AND gate, gen_juicer_sequencer.py's _place_control_logic(), which
    also carries the disarmed-by-default posture ARM's own weak pull-down used to
    provide -- ARM_SW, one of that gate's own inputs, is itself pulled to GND with no
    supervisor yet, giving the identical power-up-disarmed result Sec.6.2.1 asks for,
    one level removed). A second, independent 100k pull-down on the same net was
    flagged as vestigial dead weight by the coordinator's own review (harmless
    against an HC gate, but unexplained if left in place) -- removed rather than kept
    with a comment, since this project's own precedent (the first build's NPN ARM
    override, similarly superseded) is to remove a part once its job is done by
    construction elsewhere, not to leave it as an artifact needing a footnote.
    """
    u3_ref = sch.next_ref("U")
    pins = sch.place(
        "74xx", "74LS157", u3_ref, "SN74HC157N", X_U3, Y_U3, footprint=FOOTPRINT_SOIC16,
        extra_props={"Description": "Quad 2-to-1 line multiplexer"},
    )
    used_map = {"1": "ARM", "2": "CFG_PULSE", "3": "DOSE_PULSE", "4": "WITNESS_OUT",
                "5": "GND", "6": "REQ_BUSY_N", "7": "ARM_NO_REQ",      # Step 9t fix round 2
                "8": "GND", "15": "GND", "16": "+5V"}
    for num, net in used_map.items():
        px, py = pin_pos(X_U3, Y_U3, pins[num])
        sch.label(net, px, py)
    for in_a, in_b, out_p in (("11", "10", "9"), ("14", "13", "12")):
        for num in (in_a, in_b):
            px, py = pin_pos(X_U3, Y_U3, pins[num])
            sch.label("GND", px, py)
        px, py = pin_pos(X_U3, Y_U3, pins[out_p])
        sch.no_connect(px, py)

    cap = two_pin(sch, "Device", "C", "C", "100nF", X_U3 - SAT_DX, Y_U3, "+5V", "GND", footprint=FOOTPRINT_C_SMALL)
    # FIX ROUND 3 (Task 7, commit a20ea26 series): R4, ARM's own vestigial pull-down,
    # REMOVED here -- see this function's own docstring for why it is no longer
    # needed and why removal (not a "kept, here's why" comment) is the right call.
    r5 = two_pin(sch, "Device", "R", "R", "100k", X_R5, Y_R5, "DOSE_PULSE", "GND", footprint=FOOTPRINT_R)
    r6 = two_pin(sch, "Device", "R", "R", "100k", X_R6, Y_R6, "+5V", "CFG_PULSE", footprint=FOOTPRINT_R)

    refs["witness_mux_u"] = u3_ref
    refs["witness_mux_decouple_c"] = cap
    refs["dose_pulse_pulldown_r"] = r5
    refs["cfg_pulse_pullup_r"] = r6


def _place_output_driver(sch, refs):
    """Step 3, AS OF STEP 9o PART A: the witness transmitter (_place_witness_transmitter()).

    THE RETIRED DRIVER (Task 6 to Step 9n): R22 470R -> U9 (TLP291 GB) LED, cathode on
    WITNESS_OUT; U9's phototransistor sank WITNESS_DRV to WIT_RTN (J5's shell, through NT2),
    with D5 BAT54 and TVS2 across it, R23 100R and FB2 out to J5. Armed idle sank the line;
    anything else released it to the far end's pull-up. The fiber keeps that sense -- lit is
    the sink, dark is the release -- so the far reader's levels do not change; only the pull-up's
    bounds do (_place_witness_transmitter()). git history holds the full reasoning (3edcce1).
    """
    burnt = burn_retired(sch, "interface", ("R", "U", "D", "TVS", "R", "FB", "J", "NT"))
    refs["retired_output"] = burnt
    _place_witness_transmitter(sch, refs)


def _place_annotations(sch, r):
    """Every Sch.text() note on this sheet. STEP 9o PART A rewrote NOTE1-4, NOTE6 and NOTE8 for
    the fiber links; NOTE5 (the mux, the dispatch's verbatim text) and NOTE7's account of the
    defensive pulls are unchanged. The BNC-era notes are in git history (3edcce1).
    """
    y = Y_NOTE1
    y = note_block(sch, [
        f"NOTE1 -- STEP 9o: THE REWARD COMMAND IS LIGHT. {r['reward_rx_u']} (Broadcom HFBR-2412TZ,",
        "threaded ST, 820 nm; AV02-0176EN, June 23, 2025) on +5V. Its DATA pin is an open collector",
        f"with no internal pull-up; {r['input_pullup_r']} (2.2k 1%) pulls REWARD_IN_RAW to +5V and",
        f"{r['reward_filter_r']}/{r['reward_filter_c']} (10k 1%, 10nF C0G) filter it onto REWARD_IN_FILT and",
        f"{r['link_schmitt_u']} unit 1 (74HC14) inverts that onto REWARD_IN.",
        "LIT-WIDTH FILTER (fix round 1, I-2): an isolated lit pulse under 54.9us (worst; ~85us typ)",
        "never reaches the Schmitt; a 1ms command does, within 238us; release <= 0.21ms.",
        "  LIT  (>= -24 dBm)  -> DATA LOW (<= 0.5V at 8mA) -> REWARD_IN HIGH: a command.",
        "  DARK (<= -40 dBm)  -> DATA released (<= 250uA)  -> REWARD_IN LOW: no command.",
        "  Fiber pulled or cut, far end off, far LED dead: DARK. NEVER A DOSE.",
        "  Dark is guaranteed only below 0.1uW (-40dBm); lit above 4uW (-24dBm); between, the output",
        "  is not specified and may chatter. CAP THE PORT (an opaque cap, not the shipped plug).",
        "2.2k: dark, 250uA leaves REWARD_IN_RAW >= 4.23V (74HC14 VT+ max 3.15V at 4.5V); lit,",
        "it asks <= 2.4mA of the 8mA the VOL is tested at, and 0.5V is 0.4V under VT- min 0.9V.",
        "A 74HCT14's VT- min is 0.5V: no margin. That is why this is an HC part.",
        f"{r['reward_rx_c']}: 100nF from pin 2 to pin 3, leads <= 20mm (AV02-0176EN p.26).",
        "POWER-UP: an edge inside POR's ~27-58ms is cleared with the queue; one after it is",
        "discarded until ARM rises (Step 9t). Broadcom gives no settling time: spec Sec.12 measures it.",
    ], X_NOTE, max(Y_NOTE1, y))

    y = note_block(sch, [
        "NOTE2 -- STEP 9o: NO COPPER CROSSES THE PANEL ON THESE LINKS. The two BNCs, their",
        "shields, the 360-degree shell bonds, the series R + clamp panel convention, the",
        "ferrites and the clip-on cable ferrites are retired with the coax. There is no",
        "common-mode current on a fiber and no path for one. GND still meets CHASSIS only at",
        "the power sheet's 1M || 10nF (and the battery feedthroughs), now for the battery leads",
        "and the bonded juice union alone (spec Sec.7.2 as amended).",
    ], X_NOTE, max(Y_NOTE2, y))

    y = note_block(sch, [
        f"NOTE3 -- THE FIBER PARTS: {r['reward_rx_u']} HFBR-2412TZ (receiver), {r['witness_tx_u']} "
        "HFBR-1414TZ (transmitter),",
        "on this project's land wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded (AV02-0176EN p.10; 8 pins",
        "on 2.54mm, 1.02mm holes). The T port is plastic: nothing conducts to the panel. Through the",
        "wall on the 3/8-32 UNEF thread: C&K 472706201 nut, no washer, <= 0.8 N.m, torque stripe;",
        "wall + nut + washer <= 5.1mm (AV02-3593EN), so wall <= 2.81mm (ruling R-L96). Fiber:",
        "50/125um multimode (OM2-OM4) with ST connectors -- 62.5um can overdrive the receiver and",
        "200um PCS does (docs/fiber-interface-draft.md). Panel holes and heights: Step 9o Part B.",
    ], X_NOTE, max(Y_NOTE3, y))

    y = note_block(sch, [
        "NOTE4 -- LAYOUT (Step 9o Part B): each HFBR part's 100nF within 20mm of its pins 2-3;",
        f"{r['witness_tx_c'][0]}/{r['witness_tx_c'][1]} (10uF + 100nF) at the transmitter's "
        f"{r['witness_tx_r']}; {r['witness_tx_r']} is 1W (2512) and dissipates up to 0.33W.",
        "The BNC-era clamp and via rules (ES-001/ES-002 at the BNCs) no longer apply here: no",
        "panel pin on this sheet is copper.",
    ], X_NOTE, max(Y_NOTE4, y))

    y = note_block(sch, [
        "STEP 2 -- THE WITNESS MULTIPLEXER, the sheet's most important part. U3",
        "(74HC157-class 2:1 mux): WITNESS_OUT = ARM ? DOSE_PULSE : CFG_PULSE (S=ARM,",
        "I0a=CFG_PULSE, I1a=DOSE_PULSE, Za=WITNESS_OUT).",
        "",
        "\"A dose pulse is HIGH-going from a LOW baseline, and the LOW baseline exists",
        "only while ARM is asserted -- where this mux sources the line from the encoder",
        "and the supervisor's driver is disconnected. The supervisor can say what the box",
        "IS and never that it DELIVERED. That property is enforced here, by this mux, not",
        "by firmware discipline. Do not add a software path to this net.\"",
    ], X_NOTE, max(Y_NOTE5, y))

    y = note_block(sch, [
        f"NOTE6 -- STEP 9o: THE WITNESS IS LIGHT. {r['link_schmitt_u']} unit 2 inverts WITNESS_OUT "
        f"onto {r['witness_tx_q']} (AO3400A),",
        f"which sinks {r['witness_tx_u']}'s LED through {r['witness_tx_r']} (43R 1% 1W) from +5V: "
        "61-87mA over the +5V window.",
        "  WITNESS_OUT LOW  (armed, idle)               -> LIT  -> the far receiver reads LOW.",
        "  WITNESS_OUT HIGH (dose, fault, config pulse) -> DARK -> the far pull-up reads HIGH.",
        f"  Box off, +5V absent, {r['link_schmitt_u']} not driving ({r['witness_tx_gate_r']} holds "
        "the gate): DARK -> HIGH -> FAULT.",
        "  Fiber pulled or cut: DARK at the far end -> FAULT, as an unplugged coax was.",
        "The far end's levels are the BNC line's: LOW = armed and healthy, a HIGH pulse = a",
        "dose, HIGH beyond T_fault = fault, inhibited, priming, off or unplugged.",
        "THE FAR PULL-UP MUST HOLD A HIGH AGAINST THE RECEIVER'S 250uA DARK LEAKAGE:",
        "  R_pu <= (V_pu,min - V_IH - 0.15V) / 250uA, and R_pu >= V_pu,max / 8mA.",
        "  To a 3.135V rail and an LVC541 (V_IH 2.0V): 3.94k at most; 3.3k gives 2.31V.",
        "  To a 4.75V rail: 10.4k at most. A 10k-47k pull-up (the BNC-era ask) can read a dark",
        "  fiber as LOW -- armed and healthy -- the unsafe reading. docs/fiber-interface-draft.md.",
    ], X_NOTE, max(Y_NOTE6, y))

    y = note_block(sch, [
        "THIS BUILD IS INCOMPLETE: Task 9 (sequencer) does not exist yet, so",
        "DOSE_PULSE and CFG_PULSE are undriven in this commit. Same situation",
        "gen_juicer_power.py's own QUIET/Q3_GATE faced against Task 7 -- same fix, weak",
        "pull resistors matching each net's own idle baseline, overpowered trivially once",
        "Task 9's real push-pull outputs exist:",
        "  100k: DOSE_PULSE -> GND     (matches its own idle-LOW baseline, Sec.2.2)",
        "  100k: +5V -> CFG_PULSE      (matches its own idle-HIGH baseline, Sec.2.2.1)",
        "(Task 9 has since landed; the pulls stay, 100k, deliberately weak.)",
        "",
        "ARM IS DIFFERENT (Task 7 fix round 3): it is driven project-wide by the",
        "sequencer sheet's own AND gate (ARM = ARM_SW AND NOT PRIME AND NOT PURGE) --",
        "a real, low-impedance source, not an undriven net.",
        "",
        f"PARTS (Step 9o): {r['reward_rx_u']} HFBR-2412TZ and {r['witness_tx_u']} HFBR-1414TZ "
        "(wl-juicer library, drawn from AV02-0176EN);",
        f"{r['link_schmitt_u']} 74HC14 (CD74HC14M96, the BOM's existing line); {r['witness_tx_q']} "
        "AO3400A on the stock Transistor_FET symbol.",
        f"Retired, references burnt: {', '.join(r['retired_input'] + r['retired_output'])}.",
    ], X_NOTE, max(Y_NOTE7, y))

    note_block(sch, [
        "NOTE8 -- STEP 9o: THE ISOLATION BOUNDARY OF STEP 9f (ruling R-L60) IS RETIRED, NOT MOVED.",
        "It existed because each coax loop needed a return, and a return through the floating",
        "GND forged a dose (the independent check of 2026-12-06). A fiber has no return: the",
        "reward receiver and the witness transmitter are wholly on +5V/GND, and nothing on this",
        "sheet touches CHASSIS. tests/test_isolation_boundary.py now holds that no net on this",
        "sheet reaches CHASSIS or a panel pin, and keeps its negative control.",
    ], X_NOTE, max(Y_NOTE8, y))


def build() -> tuple[Sch, dict]:
    """Returns (sch, refs) -- same convention gen_juicer_power.py's own build() uses.

    `sch` is constructed with an explicit `instance_path_prefix`, read off the REAL,
    already-committed juicer.kicad_sch, exactly as gen_juicer_power.py does for its own
    parent -- see kicad_sch.py's Sch class docstring for why a child sheet must not fall
    back to Sch's own hierarchy-root default. It also gets an explicit `ref_start`, read
    from power.kicad_sch's own already-committed text via find_max_refs() -- this is the
    SECOND real sheet in this project (Task 8's own situation in kicad_sch.py's history,
    not Task 5's), so next_ref() must be seeded past power.kicad_sch's own J/R/C/U/D
    usage or it silently re-mints an already-used reference for a different physical
    part. See POWER_SCH's own module-level comment for how this was actually caught.

    NO NEW PWR_FLAGs are added here (unlike gen_juicer_power.py's build(), which added
    four). Checked directly, following that file's own rule (only a net with a
    power_in-typed pin somewhere, and no power_out-typed pin anywhere, needs one): every
    +5V/GND pin this sheet adds is either passive (R/C; since Step 9f no diode, ferrite or
    connector here touches +5V or GND) or power_in on 74HC14/74LS157's own VCC/GND pins -- and both +5V and GND already
    carry a real power_out/PWR_FLAG driver from the power sheet (Task 5: +5V from U1's
    own TPS7A4501 OUT pin; GND from that same sheet's own explicit power_flag() call).
    Adding a second flag to either net here would only trip kicad_sch.py's own
    power_flag() "two power outputs on one net" warning for no benefit.
    """
    juicer_text = JUICER_ROOT_SCH.read_text()
    juicer_root_uuid = find_root_uuid(juicer_text)
    instance_path = find_sheet_instance_path(juicer_text, juicer_root_uuid, INTERFACE_SHEETFILE)
    ref_start = find_max_refs(POWER_SCH.read_text())

    sch = Sch(project="juicer", instance_path_prefix=instance_path, ref_start=ref_start)
    refs: dict = {}

    _place_input_chain(sch, refs)
    _place_witness_mux(sch, refs)
    _place_output_driver(sch, refs)
    _place_annotations(sch, refs)

    lock_unit_footprints(sch)       # Task 11: every unit carries its footprint
    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """Confirms every CONTRACT_NETS entry actually appears as a genuine
    `(global_label "...")` in the RENDERED output, before main() writes it to disk --
    identical purpose and pattern to gen_juicer_power.py's own self_check(), the
    generator confirming its own claim about its own output rather than trusting the
    module-scope `assert len(CONTRACT_NETS) == 5` (which checks only cardinality, never
    that the real output agrees with it).
    """
    present = set(_GLOBAL_LABEL_RE.findall(rendered))
    missing = CONTRACT_NETS - present
    assert not missing, (
        f"CONTRACT_NETS declares {sorted(missing)} but no (global_label \"...\") with "
        f"that exact text appears anywhere in the rendered output -- this generator's "
        f"own claim about what it produces does not match what it actually wrote"
    )


_NET_TIE_IN_BOM_RE = re.compile(
    r'(\(lib_id "Device:NetTie_2"\)\n\t\t\(at [^\n]*\n\t\t\(unit \d+\)\n'
    r'\t\t\(exclude_from_sim no\)\n\t\t)\(in_bom yes\)')


def net_ties_out_of_bom(rendered: str, expected: int) -> str:
    """FIX ROUND 1 of Step 9f (review M-4): a net tie is copper, not a part, and the
    library's own Device:NetTie_2 default is in_bom no -- but the vendored Sch.place()
    writes (in_bom yes) for every instance, and kicad_sch.py is not edited here. So the
    rendered text is corrected after the fact, and the count is checked: a silent miss
    would put two "NetTie_2" lines in a schematic BOM export."""
    out, n = _NET_TIE_IN_BOM_RE.subn(r"\1(in_bom no)", rendered)
    assert n == expected, f"expected {expected} NetTie_2 instances to take in_bom no, found {n}"
    return out


def main():
    sch, refs = build()
    # Step 9h (ruling R-L66), Step 9o: the link parts' designators are published
    # (hardware/gen/link_designators.py); refuse to write a sheet that moved any of them.
    check_generated("interface", refs)
    # Step 9o: no net tie is left on this sheet (NT1/NT2 retired with the BNCs).
    rendered = net_ties_out_of_bom(sch.render(paper="A2"), expected=0)
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "interface.kicad_sch"
    sch_path.write_text(rendered)
    write_project(OUT.parent / "juicer.kicad_pro")
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    return refs


if __name__ == "__main__":
    main()
