"""Generator for hardware/juicer/sheets/interface.kicad_sch -- Task 6
(.superpowers/sdd/2026-09-12-wl-juicer/task-6-brief.md): wl-juicer's entire electrical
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

from bnc_designators import check_generated
from kicad_sch import (
    Sch, find_root_uuid, find_sheet_instance_path, pin_pos, write_project_stub,
)
from juicer_refs import find_max_refs  # noqa: E402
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
CONTRACT_NETS = {"REWARD_IN", "WITNESS_OUT", "DOSE_PULSE", "CFG_PULSE", "ARM"}
assert len(CONTRACT_NETS) == 5

# STEP 9f (ruling R-L60): each BNC loop's own return. Each meets CHASSIS only through its
# own net tie and touches neither +5V nor GND anywhere -- tests/test_isolation_boundary.py
# holds both, as topology. WHERE the tie lands is not a netlist property: plan Task 12's
# geometric rule (the tie's CHASSIS pad tracked <= 5 mm to its own BNC's shell pad, no
# CHASSIS zone on that pad), checked by tests/test_placement.py (NOTE8).
RWD_RTN = "RWD_RTN"   # J1 (Reward in): the input LED's cathode, the clamp's and TVS1's anodes
WIT_RTN = "WIT_RTN"   # J2 (Witness out): the phototransistor's emitter, the clamp's and TVS2's anodes

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad
# footprint libraries (kicad_pcb.footprint_pads() / a raw grep of the .pretty directory --
# see task-6-report.md for the specific commands), matching Task 5's own discipline, not
# assumed from a symbol's own default Footprint property (most of these parts do not even
# have one -- see below).
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"                 # BAT54,215 (1 A, 2 NC, 3 K)
FOOTPRINT_SOD323 = "Diode_SMD:D_SOD-323"   # CDSOD323-T08L: pad 1 = cathode (the band)
FOOTPRINT_SOIC4 = "Package_SO:SOIC-4_4.55x2.6mm_P1.27mm"      # TLP291 -- its own stock Footprint
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"     # 74HC14 -- NO stock Footprint
# property on this symbol (checked: blank) -- same TI SN74HCT14D package wl-sync's own
# gen_breakout_taskpc_digital.py FOOTPRINT_SOIC14 constant uses for the identical part.
FOOTPRINT_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"     # 74LS157 -- also no stock
# Footprint property; confirmed present on disk (Package_SO.pretty) for a real SN74HC157
# family SOIC-16 (D-suffix) part, matching this project's hand-solderable-SOIC convention
# for every other 74-series part on this board (never TSSOP).
FOOTPRINT_BNC = "wl-juicer:BNC_Cinch_VBM511-1502_RightAngle_Bulkhead"  # Cinch/Vitelec
# VBM511-1502, right-angle, nut to the wall (owner, 2026-12-13, Step 9n Part 2; the Amphenol RF 112487
# before, whose seat was not dimensioned). Drawn from the maker's drawing in
# gen_wl_juicer_footprints.py: pad "1" the centre contact, pad "2" the four shell legs, matching
# Connector:Conn_Coaxial's 2-pin symbol. NEVER BNC_PanelMountable_Vertical, whose pad 2 sits outside
# its own courtyard (wl-shook/docs/wl-sync-bnc-warning.md); tests/test_footprint.py keeps that as a
# control.
FOOTPRINT_FERRITE = "Inductor_SMD:L_0603_1608Metric"          # ferrite bead, 0603 -- see
# build()'s own fp-lib-table note; "Inductor_SMD" is a NEW row this task adds, same
# well-precedented pattern Task 5 used for Fuse/Connector_JST/Connector_USB.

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

# Row 0: input BNC, ferrite, 100R series -- the raw panel entry, small reach.
Y_ROW0 = GRID(0)
X_J1, Y_J1 = GRID(20), Y_ROW0            # J1: RWD_IN_BNC panel jack
X_FB1, Y_FB1 = GRID(60.96), Y_ROW0       # FB1: input ferrite (differential-mode only --
# NOT the common-mode measure; see NOTE2, fix round 1)
X_R1, Y_R1 = GRID(96.52), Y_ROW0         # R1: 100R series (the R203-premise resistor)
X_NT1, Y_NT1 = GRID(132.08), Y_ROW0      # NT1: RWD_RTN -> CHASSIS at J1's shell (Step 9f)

# Row 1: BAT54 reverse clamp, 3.6k, opto1 (LED side of the input isolator) -- own private row.
Y_ROW1 = GRID(1 * ROW_PITCH)
X_D1, Y_D1 = GRID(20), Y_ROW1            # D1: BAT54 reverse clamp on RWD_IN_PROT (Step 9f)
X_R2, Y_R2 = GRID(60.96), Y_ROW1         # R2: 3.6k LED current-set resistor
X_U1, Y_U1 = GRID(101.6), Y_ROW1         # U1: TLP291(GB,E), input opto
X_TVS1, Y_TVS1 = GRID(142.24), Y_ROW1    # TVS1: CDSOD323-T08L beside D1 (Step 9f, R-L62)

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

# Row 4: output driver -- LED series R, opto2, BAT54 reverse clamp. Own private row.
Y_ROW4 = GRID(4 * ROW_PITCH)
X_R7, Y_R7 = GRID(20), Y_ROW4            # R7: 470R LED current-set resistor (output side)
X_U4, Y_U4 = GRID(60.96), Y_ROW4         # U4: TLP291, output opto (isolated driver)
X_D2, Y_D2 = GRID(101.6), Y_ROW4         # D2: BAT54 reverse clamp on WITNESS_DRV (Step 9f)
X_TVS2, Y_TVS2 = GRID(142.24), Y_ROW4    # TVS2: CDSOD323-T08L beside D2 (Step 9f, R-L62)

# Row 5: witness output panel -- series R, ferrite, BNC. Own private row.
Y_ROW5 = GRID(5 * ROW_PITCH)
X_R8, Y_R8 = GRID(20), Y_ROW5            # R8: 100R series (panel convention)
X_FB2, Y_FB2 = GRID(60.96), Y_ROW5       # FB2: output ferrite (differential-mode only --
# NOT the common-mode measure; see NOTE2, fix round 1)
X_J2, Y_J2 = GRID(101.6), Y_ROW5         # J2: WITNESS_BNC panel jack
X_NT2, Y_NT2 = GRID(142.24), Y_ROW5      # NT2: WIT_RTN -> CHASSIS at J2's shell (Step 9f)

# Rows 6+: on-sheet annotation text blocks -- documentation only, no electrical meaning.
X_NOTE = GRID(20)
Y_NOTE1 = GRID(6 * ROW_PITCH)   # Step 1: 1.03mA arithmetic and why it matters
Y_NOTE2 = GRID(7 * ROW_PITCH)   # panel convention, CM choke, and the ferrite substitution
Y_NOTE3 = GRID(8 * ROW_PITCH)   # BNC footprint warning
Y_NOTE4 = GRID(9 * ROW_PITCH)   # layout constraint for Task 12 (verbatim)
Y_NOTE5 = GRID(10 * ROW_PITCH)  # the witness mux (verbatim)
Y_NOTE6 = GRID(11 * ROW_PITCH)  # the isolated output driver (verbatim + correction)
Y_NOTE7 = GRID(12 * ROW_PITCH)  # build-incompleteness pull resistors + part substitutions
Y_NOTE8 = GRID(13 * ROW_PITCH)  # Step 9f: the isolation boundary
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


CLAMP_MPN = "BAT54,215"  # Nexperia, the BAT54 series product data sheet, Rev. 5 (5 October
# 2012) -- the same orderable as the sequencer sheet's two 74HC123 damping diodes, so one
# BOM line. Table 2: SOT23, pin 1 anode, pin 2 not connected, pin 3 cathode. Table 5: VR
# 30 V, IF 200 mA, IFSM 600 mA (square, tp < 10 ms). Table 7: VF <= 320 mV at 1 mA, <= 400
# mV at 10 mA, <= 800 mV at 100 mA; IR <= 2 uA at VR 25 V; Cd <= 10 pF at 1 V.


def reverse_clamp(sch, x, y, net_line, net_rtn):
    """STEP 9f (ruling R-L60): ONE Schottky, anode on the loop's own return (`net_rtn`,
    which meets CHASSIS only through that loop's net tie at its BNC's shell), cathode on
    the line. It replaces the BAT54S that clamped the line to +5V/GND: that part tied the
    cable side to the internal rails, which is half of the defect R-L60 fixes, and a
    clamp to the rails of a floating circuit clamps to nothing the cable can see.

    What it does: if the line goes below the shell, it conducts and holds the line within
    one VF of the shell (Table 7: <= 0.8 V even at 100 mA). On the input that keeps the
    TLP291 LED's reverse voltage under its VR = 5 V (Toshiba TLP291 data sheet 2014-09-22,
    p.3, Absolute Maximum Ratings); on the witness it keeps the phototransistor's
    emitter-collector voltage under VECO = 7 V (same table). In normal operation it is
    reverse-biased by the line's own 0-5 V and leaks at most 2 uA (Table 7, at 25 V) --
    0.2 % of the 1.03 mA LED current.

    POSITIVE TRANSIENTS ARE shell_tvs()'s JOB (fix round 1, ruling R-L62). Normal drive
    never stresses this diode: the input line is wl-sync's 74HCT32 through R203, VO 0 to
    VCC with VCC <= 5.5 V (TI SCLS064G, Oct 2022, recommended operating conditions), and
    the witness line is wl-sync's pull-up to its own +5 V. But spec Sec.7.5 ES-001 states
    the panel threat -- 8 kV IEC 61000-4-2 -- and a positive strike on either centre pin
    meets this diode reverse-biased at VR 30 V (Table 5; no avalanche or ESD rating).
    Without a TVS that 30 V is the binding positive rating on both lines (RWD_IN_PROT
    follows the line through R1's 100 ohm; on the witness this diode is across U4, below
    its 80 V VCEO). An earlier version of this docstring said no source states a threat;
    Sec.7.5 does, so each line now carries a shell-referenced TVS beside this diode.
    Placed with the stock Diode:BAT54W symbol (1 A / 2 NC / 3 K, the same as the SOT23
    part) on a SOT-23 footprint -- the sequencer's damping diodes' precedent.
    """
    ref = sch.next_ref("D")
    pins = sch.place("Diode", "BAT54W", ref, CLAMP_MPN, x, y, footprint=FOOTPRINT_SOT23,
                     extra_props={"Description": "Reverse clamp to this loop's own shell "
                                                 "(Nexperia BAT54 series Rev 5, SOT23 1A/2NC/3K)"})
    px, py = pin_pos(x, y, pins["1"])
    sch.label(net_rtn, px, py)
    px, py = pin_pos(x, y, pins["3"])
    sch.label(net_line, px, py)
    px, py = pin_pos(x, y, pins["2"])
    sch.no_connect(px, py)
    return ref


TVS_MPN = "CDSOD323-T08L"  # Bourns CDSOD323-TxxLC TVS Diode Series data sheet, REV. 04/25/23
# (fetched 2026-12-06 from the URL DigiKey lists; DigiKey 2026-12-06: Active, 11 587 in
# stock). p.1, Electrical & Thermal Characteristics, column "Uni- T08L": working peak
# voltage VWM 8.0 V; minimum breakdown VBR 8.5 V at 1 mA; maximum clamping VC 13.4 V at
# IP = 1 A; typical clamping 18.3 V at 15 A (8/20 us); maximum leakage ID 2 uA at VWM;
# typical capacitance 1.0 pF at 0 V, 1 MHz; peak pulse power 350 W (8/20 us). ESD per IEC
# 61000-4-2: contact +-8 kV minimum (+-30 kV maximum), air +-15 kV minimum. Note 3:
# "Unidirectional only: Positive potential is applied from pin 1 to 2", and p.3: the
# polarity band marks the cathode -- so pin 1 is the cathode, as on KiCad's D_SOD-323
# (pad 1) and Device:D_Zener (pin 1 = K). p.3 recommended land: 0.8 x 0.5 mm pads, 1.4 mm
# apart (KiCad's D_SOD-323: pad centres 2.1 mm apart).


def shell_tvs(sch, x, y, net_line, net_rtn):
    """FIX ROUND 1 (ruling R-L62): one unidirectional TVS per BNC line, beside that line's
    reverse_clamp(), cathode on the line, anode on the loop's own return -- so a strike
    returns to the shell through the same net tie as the clamp, never through GND.

    Chosen against R-L62's four questions, every answer from TVS_MPN's data sheet:
      * standoff: VWM 8.0 V >= 5.5 V, the most either line carries in normal operation
        (the 74HCT32's VCC maximum; wl-sync's pull-up rail is +5 V);
      * IEC 61000-4-2: rated +-8 kV contact, the level spec Sec.7.5 ES-001 names;
      * leakage: <= 2 uA at VWM = 8 V, so no more at the lines' <= 5.5 V. Against the
        input LED's 1.03 mA (0.613 mA at the kiosk) that is <= 0.33 %; on the witness it
        adds <= 2 uA to the pull-up's load while HIGH and nothing measurable while LOW
        (hardware/spice/bnc_loops.py models it as 2 uA at 5.5 V);
      * capacitance: 1.0 pF typical (no maximum is published). Against R1/R8's 100 ohm
        that is a 0.1 ns time constant; neither line has an edge that fast to keep.
    The clamp it buys: 13.4 V maximum at 1 A and 18.3 V typical at 15 A (8/20 us), both
    below the BAT54's 30 V VR and far below U4's 80 V VCEO; on the input the LED is then
    forward-biased through R2's 3.6k (a few mA for nanoseconds). What the sheet does NOT
    have is a clamping voltage under the IEC waveform itself (its first peak is ~30 A at
    8 kV) -- the data sheet states the rating, not the residual, so the BAT54's 30 V during
    that first nanosecond is covered by the TVS's rating and placement (ES-001), not by a
    number. Placed on the stock Device:D_Zener symbol (pin 1 = K, pin 2 = A), the
    unidirectional-suppressor drawing, with the part's own value; reference prefix "TVS"
    so the sequencer sheet's committed D6.. references do not move.
    """
    ref = sch.next_ref("TVS")
    pins = sch.place("Device", "D_Zener", ref, TVS_MPN, x, y, footprint=FOOTPRINT_SOD323,
                     extra_props={"Description": "TVS, line to this loop's own shell "
                                                 "(Bourns CDSOD323-TxxLC REV. 04/25/23; "
                                                 "SOD-323, pin 1 = K = band)"})
    px, py = pin_pos(x, y, pins["1"])
    sch.label(net_line, px, py)
    px, py = pin_pos(x, y, pins["2"])
    sch.label(net_rtn, px, py)
    return ref


FOOTPRINT_NET_TIE = "NetTie:NetTie-2_SMD_Pad2.0mm"  # KiCad 10's stock 2-pad tie, 2 mm
# pads: the clamp's surge current returns through it, so the wider of the two SMD ties.


def shell_tie(sch, x, y, net_rtn):
    """STEP 9f (ruling R-L60 (1)): one loop's return joins CHASSIS here and nowhere else.
    A net tie (Device:NetTie_2) keeps `net_rtn` a separate net in the layout. That is all
    DRC can hold: it confines `net_rtn` copper to touching CHASSIS at this part's pads, and
    says nothing about WHERE those pads sit -- next to the other BNC, by the 1 Mohm bond's
    pad, or in a CHASSIS pour that floods both shells all satisfy it. The landing is a
    geometric rule (plan Task 12, checked by tests/test_placement.py, required there):
    this part's CHASSIS pad joins its own BNC's shell pad by a dedicated track of at most
    5 mm, and no CHASSIS zone connects that pad except through the track. A plain CHASSIS
    label would not even give layout the separate net to hold to that rule. NOT IN THE
    BOM: the tie is copper, not a part -- main() sets the placed instance to in_bom no
    (Sch.place() writes yes for every part, and the vendored kicad_sch.py is not edited).
    """
    ref = sch.next_ref("NT")
    pins = sch.place("Device", "NetTie_2", ref, "NetTie_2", x, y, footprint=FOOTPRINT_NET_TIE,
                     extra_props={"Description": f"{net_rtn} to CHASSIS at its own BNC "
                                                 f"shell pad (plan Task 12)"})
    px, py = pin_pos(x, y, pins["1"])
    sch.label(net_rtn, px, py)
    px, py = pin_pos(x, y, pins["2"])
    sch.label("CHASSIS", px, py)
    return ref


TLP291_RANK = "(GB,E)"  # FIX ROUND 1 of Step 9f (ruling R-L61): U1 AND U4 are Rank GB.
# Toshiba TLP291 data sheet 2014-09-22. p.2, Note1: "Specify both the part number and a
# rank in this format when ordering (e.g.) rank GB: TLP291 (GB,E" -- closed here with a
# trailing ")" for a clean Value field. p.2 rank table: GB is CTR 100-400 % at IF = 5 mA,
# VCE = 5 V (marking "GB"). WHY GB AND NOT Y: p.4, Coupled Electrical Characteristics,
# gives Rank GB -- and only Rank GB -- two production-tested rows at almost exactly U1's
# operating point: saturated CTR IC/IF(sat) >= 30 % at IF = 1 mA, VCE = 0.4 V, and
# VCE(sat) <= 0.3 V at IC = 0.2 mA, IF = 1 mA. Rank Y (this constant until 2026-12-06)
# has no row below IF = 5 mA, which is what used to send the input to a per-board
# measurement in place of a guarantee. Higher CTR only adds margin on U4 too (a sink), so
# both use one part number. The owner's rule: only parts whose documents answer the
# question. "E" = RoHS-compatible. The current orderable is the (SE series
# (TLP291(GB,SE / TLP291(GB-TP,SE, both Active at DigiKey 2026-12-06; spec Sec.14) --
# Task 11 confirms its tables match these before BOM lock.


def place_tlp291(sch, x, y, led_a_net, led_k_net, pt_e_net, pt_c_net):
    """Place one Isolator:TLP291(GB,E), a PHOTOTRANSISTOR coupler: its output current is
    CTR x I_F, so every use of it carries a CTR argument (NOTE1 for the input, the output
    driver's docstring for the witness). HISTORY, kept because the spec used to say
    otherwise: the original brief asked for a "TLP2361-class" part, a LOGIC-OUTPUT coupler
    whose output does not depend on CTR; no TLP2361 symbol is installed, TLP291 was placed
    instead at Task 6, and Step 9f (ruling R-L60) retired the "TLP2361-class" wording in
    spec Sec.4.1 -- the part is TLP291 by design now, not a stand-in. A logic-output part
    stays the fallback if the per-board input row (spec Sec.12) ever fails.

    STEP 9f: pins 1-2 and pins 3-4 are the two sides of the isolation boundary and must
    never share a net. U1 has its LED on the cable side (pin 2 -> RWD_RTN) and its
    transistor inside (pin 3 -> GND); U4 the reverse (LED inside, pin 3 -> WIT_RTN).

    Pin function verified directly against the symbol's own drawn graphic (pin NAMEs are
    blank on this symbol; number alone is not evidence of function) -- see
    task-6-report.md's polarised-part audit for the full walk: pin 1 = LED anode (the
    diode triangle's own apex, on the same lead as pin 1's own wire), pin 2 = LED cathode
    (the triangle's own bar, on pin 2's wire), pin 4 = phototransistor collector (the
    plain, arrow-free lead), pin 3 = phototransistor emitter (the leg carrying the small
    filled arrowhead, standard NPN-emitter convention). This function's own parameter
    order (led_a, led_k, pt_e, pt_c) matches that pin order exactly -- 1,2,3,4. CONFIRMED
    (fix round 1) against Toshiba's own TLP291 datasheet (2014-09-22, p.1 "Pin
    Configuration": "1:ANODE 2:CATHODE 3:EMITTER 4:COLLECTOR") -- the graphic-based read
    and the datasheet's own text agree exactly.
    """
    ref = sch.next_ref("U")
    pins = sch.place(
        "Isolator", "TLP291", ref, f"TLP291{TLP291_RANK}", x, y, footprint=FOOTPRINT_SOIC4,
        extra_props={"Description": "Phototransistor optocoupler (CTR-dependent output); "
                                     "pins 1-2 and 3-4 are opposite sides of the boundary"},
    )
    for num, net in (("1", led_a_net), ("2", led_k_net), ("3", pt_e_net), ("4", pt_c_net)):
        px, py = pin_pos(x, y, pins[num])
        sch.label(net, px, py)
    return ref


def _place_input_chain(sch, refs):
    """Step 1: BNC -> ferrite -> 100R -> {BAT54 reverse clamp, 3.6k -> opto LED} ->
    RWD_RTN -> NT1 -> J1's shell; isolated side -> pull-up -> 74HCT14 Schmitt -> REWARD_IN.

    J1 (Connector:Conn_Coaxial, FOOTPRINT_BNC): pin "In" -> RWD_IN_BNC (the brief's own
    exact panel-pin name), pin "Ext" (the shell) -> CHASSIS, never GND -- the 360 degree
    shield bond (design spec Sec.7.2; NOTE2 restates why a second GND<->CHASSIS path here
    would be a ground loop the netlist cannot distinguish from a correct one).

    FB1 (Device:FerriteBead): RWD_IN_BNC -> RWD_IN_L, in series with the centre
    conductor only. FIX ROUND 1 (coordinator review, spec commit 4ca5163): this is
    DIFFERENTIAL-mode/general HF suppression, NOT the common-mode measure design spec
    Sec.7.5 originally (and wrongly) asked for as a board part -- see NOTE2, which is
    where that correction is now recorded on-sheet.

    R1 (100R): RWD_IN_L -> RWD_IN_PROT. This is wl-sync's own R203 value, reused
    deliberately, not independently chosen -- see NOTE1.

    D1 (reverse_clamp(), STEP 9f): BAT54, cathode on RWD_IN_PROT, anode on RWD_RTN.
    Holds the LED's reverse voltage to one Schottky VF if the line goes below the shell.
    It replaced a BAT54S to +5V/GND, which tied the cable side to the internal rails.

    TVS1 (shell_tvs(), fix round 1, ruling R-L62): CDSOD323-T08L beside D1, cathode on
    RWD_IN_PROT, anode on RWD_RTN -- the positive half D1 cannot do (spec Sec.7.5's 8 kV).

    NT1 (shell_tie(), STEP 9f): RWD_RTN -> CHASSIS, its CHASSIS pad tracked to J1's own
    shell pad (plan Task 12's geometric rule). RWD_RTN carries exactly U1 pin 2, D1's
    anode, TVS1's anode and NT1. The loop is: wl-sync's HCT32 ->
    R203 -> coax centre -> FB1 -> R1 -> R2 -> LED -> RWD_RTN -> NT1 -> J1's shell -> braid
    -> wl-sync's DGND. No part of it is GND, so the box's floating 0 V cannot carry it.

    R2 (3.6k) + U1 (TLP291(GB,E) -- see place_tlp291()): RWD_IN_PROT -> R2 -> LED anode;
    LED cathode -> RWD_RTN (STEP 9f; it was GND). THE ARITHMETIC THIS PAIR EXISTS TO SATISFY
    (NOTE1 restates it on-sheet): (5V - 1.2V) / (3600 + 100) ohm = 1.03 mA -- wl-sync's
    own R203 comment (gen_breakout_taskpc_digital.py:1590, read directly before this was
    written, per this repo's own CLAUDE.md rule) justifies its 100 ohm value on the
    premise that the far end is "a high-impedance logic input"; 103 mV dropped across
    that 100 ohm (~4.9 kOhm equivalent DC load) is what MAKES that premise true. R2/R1
    are therefore fixed by a justification written on ANOTHER team's board, not free
    parameters of this one -- which is exactly why the CTR margin below has to be closed
    on the PULL-UP side, not by touching this current.

    R3 (100k -- FIX ROUND 1, raised from a first-pass 47k on coordinator review): pulls
    U1's phototransistor collector to +5V, feeding the Schmitt input. Required collector
    current to pull the node fully to 0V through 100k is 5V/100k = 0.050 mA; at the FIXED
    1.03 mA LED current this demands CTR >= 4.9%. TLP291 Rank GB (TLP291_RANK, ruling
    R-L61) GUARANTEES saturated CTR >= 30 % at IF = 1 mA, VCE = 0.4 V, and VCE(sat) <= 0.3
    V at IC = 0.2 mA, IF = 1 mA (Toshiba TLP291 data sheet 2014-09-22, p.4, Rank GB rows):
    at 1.03 mA that is >= 0.31 mA available against the 0.050 mA needed -- 6x, production-
    tested, at the operating point -- and REWARD_IN_RAW sits at <= 0.3 V, under the
    74HCT14's VT- minimum of 0.5 V at VCC 4.5 V (TI SCLS225G). (Rank Y has no row below
    IF = 5 mA; that is what an earlier version of this docstring read as "nothing is
    guaranteed for any rank", which was wrong for GB.) The kiosk's bounded worst-case
    drive (wl-touchtrain: 74AHCT1G126 VOH 3.8 V at -8 mA; VF 1.4285 V; its 100 ohm and
    R1/R2 at +1 %, which is why R1/R2 are 1 % parts, ruling R-L66) gives 0.613 mA
    (hardware/spice/bnc_loops.py I_kiosk_bounded), where the same 50 uA needs CTR >= 8.2 %:
    the 1 mA guarantee does not reach that far, but 30 % at 1 mA against 8.2 % at 0.613 mA
    is a short extrapolation, and spec Sec.12's per-board row CONFIRMS it on every board
    (REWARD_IN must switch at <= 0.5 mA, at ambient and at the hot soak; 0.613 mA is 1.23x
    that).

    U2 (74xx:74HC14, unit 1 only carries real work): REWARD_IN_RAW -> REWARD_IN [contract
    net]. 74HCT14 has no distinct installed symbol (checked directly, same situation
    wl-sync's own place_debounce_inverter() docstring records for its identical part) --
    74HC14 is itself the extends-free root (confirmed: 74LS14 extends IT, not the other
    way around), placed here by that real name with Value overridden to the actually-
    intended TTL-compatible part, SN74HCT14D, exactly as wl-sync's own file does for the
    same IC. AN INVERTING GATE IS THE CORRECT CHOICE, not an incidental one: U1's
    phototransistor pulls its collector LOW when the LED is ON (a dose commanded), so an
    inverting Schmitt trigger turns "LED on" into REWARD_IN HIGH -- exactly the
    active-HIGH, idle-LOW polarity design spec Sec.2.1 specifies. Units 3-6 are genuinely
    unused gates on the same physical die: inputs tied to GND, outputs no_connect, same
    discipline wl-sync's own place_octal_buffer()/place_debounce_inverter() establish
    ("never leave a CMOS gate input floating, even on a channel that drives nothing").
    UNIT 2 IS NOT THIS SHEET'S (Task 9d Step 8g): it inverts the rotor encoder's index,
    ENCODER_Z -> ENC_Z_N, for the witness stage's NEAR latch on the sequencer sheet. It
    was spare, and spending it costs no package; see the comment at its placement below.
    It shares this package's die and supply with REWARD_IN's gate and no signal: the two
    units have no net in common.
    """
    j1_ref = sch.next_ref("J")
    j1_pins = sch.place(
        "Connector", "Conn_Coaxial", j1_ref, "Reward in (BNC, from wl-sync J6)",
        X_J1, Y_J1, footprint=FOOTPRINT_BNC,
    )
    x, y = pin_pos(X_J1, Y_J1, j1_pins["1"])  # In -- centre conductor
    sch.label("RWD_IN_BNC", x, y)
    x, y = pin_pos(X_J1, Y_J1, j1_pins["2"])  # Ext -- shell
    sch.label("CHASSIS", x, y)

    fb1 = two_pin(sch, "Device", "FerriteBead", "FB", "600R@100MHz (0603, general EMI)",
                  X_FB1, Y_FB1, "RWD_IN_BNC", "RWD_IN_L", footprint=FOOTPRINT_FERRITE)
    # STEP 9h (ruling R-L66): the input's two resistors are 1 % parts, and the Value says so
    # (part-selection Sec.10.5's precedent for a tolerance the design relies on). The
    # kiosk's bounded drive, 0.613 mA (spec Sec.4.1; hardware/spice/bnc_loops.py
    # I_kiosk_bounded), takes both at +1 %; a 5 % part would put it at ~0.59 mA.
    r1 = two_pin(sch, "Device", "R", "R", "100 1%", X_R1, Y_R1, "RWD_IN_L", "RWD_IN_PROT", footprint=FOOTPRINT_R)
    d1 = reverse_clamp(sch, X_D1, Y_D1, "RWD_IN_PROT", RWD_RTN)
    tvs1 = shell_tvs(sch, X_TVS1, Y_TVS1, "RWD_IN_PROT", RWD_RTN)
    r2 = two_pin(sch, "Device", "R", "R", "3.6k 1%", X_R2, Y_R2, "RWD_IN_PROT", "RWD_LED_A", footprint=FOOTPRINT_R)
    # STEP 9f (ruling R-L60): the LED's cathode returns to J1's own shell through RWD_RTN
    # and NT1, never to GND. The phototransistor (pins 3-4) is the internal side.
    u1 = place_tlp291(sch, X_U1, Y_U1, "RWD_LED_A", RWD_RTN, "GND", "REWARD_IN_RAW")
    r3 = two_pin(sch, "Device", "R", "R", "100k", X_R3, Y_R3, "+5V", "REWARD_IN_RAW", footprint=FOOTPRINT_R)
    nt1 = shell_tie(sch, X_NT1, Y_NT1, RWD_RTN)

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
    p1 = sch.place(
        "74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, Y_U2, unit=1, footprint=FOOTPRINT_SOIC14,
        extra_props={"Description": "Hex Schmitt-trigger inverter"},
    )
    ix, iy = pin_pos(X_U2, Y_U2, p1["1"])
    sch.label("REWARD_IN_RAW", ix, iy)
    ox, oy = pin_pos(X_U2, Y_U2, p1["2"])
    sch.label("REWARD_IN", ox, oy)  # contract net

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

    refs["input_bnc"] = j1_ref
    refs["input_ferrite"] = fb1
    refs["input_series_r"] = r1
    refs["input_clamp_d"] = d1
    refs["input_tvs"] = tvs1
    refs["input_shell_tie"] = nt1
    refs["input_led_r"] = r2
    refs["input_opto"] = u1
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

    Channels b/c/d are genuinely unused on the same physical die: both data inputs of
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
                "8": "GND", "15": "GND", "16": "+5V"}
    for num, net in used_map.items():
        px, py = pin_pos(X_U3, Y_U3, pins[num])
        sch.label(net, px, py)
    for in_a, in_b, out_p in (("5", "6", "7"), ("11", "10", "9"), ("14", "13", "12")):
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
    """Step 3: the isolated output driver onto WITNESS_BNC -- armed-idle must actively
    SINK the line (NOTE6 restates the brief's own verbatim failure table on-sheet).

    U4 (TLP291, same part as U1, wired in the OPPOSITE sense -- here WITNESS_OUT drives
    the LED and the isolated phototransistor drives the panel):
    R7 (470R) -> LED anode (pin 1); LED cathode (pin 2) = WITNESS_OUT directly (a 74HC157
    push-pull output sinks this trivially, no series resistor needed on that side).
    Current: (5V - 1.2V) / 470 ohm = ~8.1mA -- NOT the input side's 3.6k/1.03mA figure,
    and deliberately not copied from it: R2/R1 are fixed by wl-sync's own R203
    justification (NOTE1), which has no counterpart here, so this resistor is instead
    sized for robust phototransistor saturation against the pull-up wl-sync adds, with
    margin. Rank GB (ruling R-L61) guarantees CTR >= 100 % at IF = 5 mA, VCE = 5 V (Toshiba
    TLP291 data sheet 2014-09-22, p.2), so U4 can sink several mA; what sets the LOW is
    saturation, and p.4 guarantees VCE(sat) <= 0.3 V at IC = 2.4 mA, IF = 8 mA (every rank)
    and at IC = 0.2 mA, IF = 1 mA (Rank GB). At the 10k floor U4 runs between those points
    (IC <= 0.49 mA at IF ~6.3-8.1 mA, IC/IF <= 0.08, far deeper in saturation than either
    point's 0.30 or 0.20), so 0.3 V is the worst case used -- an interpolation of two
    guarantees, said as one. AGEING (ruling R-L65): the forced ratio has to survive ten
    years' CTR loss. Toshiba publishes one ageing figure, Dt = 0.5 for 44,000 h at a 50 %
    working ratio (application note AKX00788 Rev.3.0, p.12, a generic example drawn from its
    Fig. 2.14, a life test at IF = 20 mA, Ta = 25 C; U4 runs at 6.3-8.1 mA, up to 66 C).
    Saturated CTR >= 30 % at VCE 0.4 V (Rank GB at IF = 1 mA; the all-rank row at
    IF = 8 mA) x 6.3 mA x Dt 0.5 x 0.75 at 66 C (p.7 IC-Ta) gives 0.71 mA -- a design
    figure, not a guarantee: a saturated-CTR guarantee x an application note's generic Dt
    x a reference curve (AKX00788 p.16's method, temperature counted once). 10k asks
    <= 0.49 mA (1.46x; it tolerates Dt down to 0.34; at the floor's -1 % end, 9.90k, 0.490 mA,
    1.45x, LOW 0.512 V, bnc_loops W6m), 4.7k asks 1.0 mA, more than that figure, so its LOW is
    no longer covered.
    STEP 9h BOUND ON THAT PULL-UP (spec Sec.2.3; rulings R-L65, R-L70, R-L70a, R-L71): 10k
    to 47k to +5V, or 10k to 18k to +3V3, a requirement; the floor is 10k nominal, +-1 %
    allowed (9.90k actual). The ceiling: released, less this side's 43 uA promise, 47k from
    4.75 V leaves 2.73 V and 18k from 3.135 V leaves 2.36 V, over wl-sync's V_IH 2.0 V +
    0.15 V (limits 60.5k and 22.9k; bnc_loops cases Z and Z3). A receiver with a higher
    threshold computes its own (wl-touchtrain's LVC1G17, VT+ 2.74 V: about 10k).
    The LOW at wl-sync's pin is
    VCE(sat) plus the line current through the two series 100 ohms (wl-sync's and R8),
    held to <= 0.65 V: wl-sync's SN74LVC541A V_IL max 0.8 V less a 0.15 V guard band.
    WORST CASE (hardware/spice/bnc_loops.py W2: VCE(sat) 0.3 V, 6.3 mA drive, pull-up rail
    5.25 V), AT 25 C, where p.4 states the guarantee: 0.399 V at the 10k floor (251 mV under
    0.65 V, 401 mV under V_IL). At the box's 66 C interior limit (spec Sec.5), scaled by
    p.7's reference curves (VCE(sat) x1.20, IC x0.75), W5: 0.458 V (192 / 342 mV). Aged as
    well (W6: the 0.71 mA sink above at VCE 0.40 V): 0.511 V (139 / 289 mV). The floor was
    3.3k until R-L64 (0.645 V hot, 5 mV inside) and 4.7k until R-L65 (unaged 0.505 V /
    0.564 V hot, but aged at 66 C the LOW is no longer covered: 1.9 V, case Y). TYPICAL (p.7's
    reference VCE(sat) curve, ~0.13 V): 0.22 V at 10k. At 1k the line asks
    ~4.2 mA and the two 100 ohms alone drop ~0.84 V, past V_IL whatever the rank; the
    bench gives 0.94 V typical, 1.14 V worst. The 1k precedent is struck. Continuous
    dissipation (~8.1mA x ~1.3V =~ 11mW in the LED, ~31mW in R7) is comfortably inside a
    0603's rating -- and this LED genuinely IS on for hours at a time, not a rare pulse:
    LOW is the ARMED/HEALTHY state, expected to be this line's most common condition,
    unlike U1's LED, which is idle OFF and only pulses.

    Phototransistor: emitter (pin 3) -> WIT_RTN (STEP 9f; it was GND) -> NT2 -> J2's own
    shell; collector (pin 4) -> WITNESS_DRV. When the LED is on (WITNESS_OUT LOW, armed),
    the phototransistor saturates WITNESS_DRV toward the shell -- that is, toward wl-sync's
    own DGND through the braid, which is the only reference wl-sync's input can see --
    actively sinking whatever wl-sync's own external pull-up is trying to hold
    HIGH. When the LED is off (WITNESS_OUT HIGH -- a dose pulse, a fault, or simply no
    supervisor asserting anything because the box is unpowered), the phototransistor is
    OFF and WITNESS_DRV is left to wl-sync's own pull-up entirely -- this board's own
    driver neither sources nor fights it, by construction, which is exactly what makes
    "disconnected" and "powered off" read the same as any other HIGH-beyond-T_fault fault
    on wl-sync's side (NOTE6).

    D2 (reverse_clamp(), STEP 9f): BAT54, cathode on WITNESS_DRV, anode on WIT_RTN --
    across U4's collector-emitter, so a line driven below the shell cannot reverse-bias
    the phototransistor past VECO = 7 V. It replaced a BAT54S to +5V/GND, through whose
    low-side diode the old witness LOW existed at all.

    TVS2 (shell_tvs(), fix round 1, ruling R-L62): CDSOD323-T08L beside D2, cathode on
    WITNESS_DRV, anode on WIT_RTN. Its <= 2 uA leakage costs <= 20 mV of the HIGH at a 10k
    pull-up and nothing measurable of the LOW (bench case D: 4.98 V HIGH).

    NT2 (shell_tie(), STEP 9f): WIT_RTN -> CHASSIS, its CHASSIS pad tracked to J2's own
    shell pad (plan Task 12's geometric rule). WIT_RTN carries exactly U4 pin 3, D2's
    anode, TVS2's anode and NT2.

    R8 (100R) + FB2 (ferrite, differential-mode only -- FIX ROUND 1, see NOTE2) + J2:
    WITNESS_DRV -> R8 -> WITNESS_L -> FB2 -> WITNESS_BNC -> J2's centre pin; J2's shell ->
    CHASSIS. Same series-R, clamp and ferrite as the input side, mirrored --
    "every panel connection on this board carries both" (Step 3's own brief text), and
    the 100R reuses this board's own established panel-series value (R1's own value,
    NOTE1) since nothing here calls for a different one. Common-mode suppression on this
    line is a clip-on ferrite on the assembled coax (BOM item, NOTE2) -- FB2 does not
    provide it.
    """
    r7 = two_pin(sch, "Device", "R", "R", "470", X_R7, Y_R7, "+5V", "WITNESS_LED_A", footprint=FOOTPRINT_R)
    # STEP 9f (ruling R-L60): the emitter returns to J2's own shell through WIT_RTN and
    # NT2, never to GND. The LED (pins 1-2) is the internal side.
    u4 = place_tlp291(sch, X_U4, Y_U4, "WITNESS_LED_A", "WITNESS_OUT", WIT_RTN, "WITNESS_DRV")
    d2 = reverse_clamp(sch, X_D2, Y_D2, "WITNESS_DRV", WIT_RTN)
    tvs2 = shell_tvs(sch, X_TVS2, Y_TVS2, "WITNESS_DRV", WIT_RTN)
    r8 = two_pin(sch, "Device", "R", "R", "100", X_R8, Y_R8, "WITNESS_DRV", "WITNESS_L", footprint=FOOTPRINT_R)
    fb2 = two_pin(sch, "Device", "FerriteBead", "FB", "600R@100MHz (0603, general EMI)",
                  X_FB2, Y_FB2, "WITNESS_L", "WITNESS_BNC", footprint=FOOTPRINT_FERRITE)

    j2_ref = sch.next_ref("J")
    j2_pins = sch.place(
        "Connector", "Conn_Coaxial", j2_ref, "Witness out (BNC, to wl-sync J5B)",
        X_J2, Y_J2, footprint=FOOTPRINT_BNC,
    )
    x, y = pin_pos(X_J2, Y_J2, j2_pins["1"])
    sch.label("WITNESS_BNC", x, y)
    x, y = pin_pos(X_J2, Y_J2, j2_pins["2"])
    sch.label("CHASSIS", x, y)
    nt2 = shell_tie(sch, X_NT2, Y_NT2, WIT_RTN)

    refs["output_led_r"] = r7
    refs["output_opto"] = u4
    refs["output_clamp_d"] = d2
    refs["output_tvs"] = tvs2
    refs["output_shell_tie"] = nt2
    refs["output_series_r"] = r8
    refs["output_ferrite"] = fb2
    refs["output_bnc"] = j2_ref


def _place_annotations(sch, r):
    """Every Sch.text() note the brief asks for. NOTE4, NOTE5 and the first paragraph of
    NOTE6 are VERBATIM quotes from this task's own dispatch -- reproduced exactly,
    wrapped only at existing clause boundaries -- per the same practice
    gen_juicer_power.py's own _place_annotations() docstring establishes for its two
    verbatim blocks.
    """
    y = Y_NOTE1
    y = note_block(sch, [
        "STEP 1 -- INPUT LED CURRENT: (5V - 1.2V) / (3600 + 100) ohm = 1.03 mA.",
        "103 mV dropped across the 100 ohm series R (R1); ~4.9 kOhm equivalent DC load",
        "presented to wl-sync's own R203.",
        "",
        "wl-sync's R203 comment (gen_breakout_taskpc_digital.py:1590, read directly before",
        "this was written) justifies its 100 ohm value because the far end is \"a",
        "high-impedance logic input\" -- 1.03 mA is what MAKES that premise true. Anything",
        "that raises this current -- a smaller R2, a lower-Vf opto, an added parallel",
        "load -- silently breaks a justification written on ANOTHER team's board, not",
        "just this one. R1=100R and R2=3.6k are therefore fixed by that arithmetic, not",
        "free parameters of this sheet.",
        "",
        "CTR MARGIN (Step 9f, ruling R-L61): U1 is TLP291(GB,E), a phototransistor coupler",
        "(\"TLP2361-class\" retired, ruling R-L60); its output current",
        "is CTR x I_F, so at a FIXED 1.03mA this sheet cannot raise LED current for margin",
        "-- R3 (the collector pull-up) is the only lever. R3=100k needs I_C=5V/100k=",
        "0.050mA to pull the node fully LOW, i.e. CTR>=4.9% at 1.03mA.",
        "RANK GB IS GUARANTEED AT THIS OPERATING POINT (Toshiba TLP291 datasheet,",
        "2014-09-22, p.4, Rank GB rows): saturated CTR >= 30% at IF=1mA, VCE=0.4V, and",
        "VCE(sat) <= 0.3V at IC=0.2mA, IF=1mA -- 6x the 4.9% needed, production-tested,",
        "and the Schmitt input sits under the 74HCT14's 0.5V VT- minimum. (Rank Y has no",
        "row below IF=5mA; it is why this note once said nothing was guaranteed.)",
        "The kiosk's bounded worst-case drive (74AHCT1G126 VOH 3.8V, VF 1.4285V, R1/R2",
        "and its 100R at +1%) gives 0.613mA (bnc_loops.py I_kiosk_bounded), where the",
        "same 0.050mA needs CTR>=8.2%: below the 1mA guarantee, a short extrapolation",
        "from 30%. R1/R2 ARE 1% PARTS for this (ruling R-L66; at 5%, ~0.59mA). Spec",
        "Sec.12's per-board row CONFIRMS it on every board: REWARD_IN must switch at",
        "<= 0.5mA of LED current, at ambient and at the hot soak (0.613mA is 1.23x).",
        "If a board ever fails that row, the fix is a logic-output opto",
        "(HCPL-0201/-0211/-2201/6N137 class, all installed in Isolator), not a bigger R3.",
        "TURN-OFF: ~2ms into R3's 100k (p.7 reference curve; turn-on ~2us), so commands",
        "need >= 5ms LOW between them or two merge into one (spec Sec.3.1).",
    ], X_NOTE, max(Y_NOTE1, y))

    y = note_block(sch, [
        "PANEL CONVENTION: series R + clamp at every panel pin (this board's own house",
        "rule; since Step 9f the BNC clamps are single BAT54s to the loop's own shell,",
        "NOTE8). BNC shells bond to CHASSIS, never GND -- the 360 degree shield bond",
        "(design spec Sec.7.2). Internal GND is referenced to CHASSIS at exactly ONE point,",
        "on the power sheet (Task 5, 1M ohm || 10nF) -- a second bond anywhere, including",
        "here, is a ground loop a netlist cannot distinguish from a correct one.",
        "",
        "COMMON-MODE CURRENT ON THIS BOARD'S COAX (spec Sec.7.5, IO-001) dominates",
        "radiated coupling at 30-300MHz, and the scale is microamps -- 5uA on a 1m cable",
        "at 100MHz gives 46.4dBuV/m at 3m. This board's coax runs 2-3m through the",
        "recording environment. The shield bond fixes the shield's CONTINUITY; it does",
        "nothing about common-mode current already flowing on it.",
        "",
        "FIX ROUND 1 -- THE SPEC WAS WRONG, NOT THE IMPLEMENTATION (coordinator review,",
        "spec commit 4ca5163): Sec.7.5 originally asked for \"a common-mode choke at each",
        "BNC\" as though it were a board part. It is not. Common-mode current on a coax",
        "flows on the OUTSIDE of the shield; a series part on the centre conductor (FB1/",
        "FB2) is DIFFERENTIAL-mode only and cannot touch it. Choking CM needs the centre",
        "conductor AND the shield through a COMMON core -- for a panel BNC whose shield",
        "bonds to the enclosure at the connector (this sheet's own 360-degree bond,",
        "previous paragraph), that means a CLIP-ON FERRITE ON THE ASSEMBLED CABLE, not a",
        "footprint on this board.",
        "",
        "CM SUPPRESSION ON RWD_IN_BNC AND WITNESS_BNC IS THEREFORE A BOM/ASSEMBLY ITEM --",
        "one clip-on ferrite per coax, specified at BOM lock, NOT a symbol on this",
        "schematic. FB1/FB2 remain placed because a series bead still earns its place for",
        "differential-mode/general HF noise on the centre conductor -- but they are NOT",
        "the common-mode measure, and must not be read as one. A series part sitting where",
        "a reader expects the CM measure is worse than no part: it makes the board look",
        "like it addresses a mechanism it cannot touch.",
    ], X_NOTE, max(Y_NOTE2, y))

    y = note_block(sch, [
        "BNC: Cinch/Vitelec VBM511-1502, right-angle bulkhead, on this project's own land (drawn",
        "from its drawing, issue 6). Its zinc-alloy shell seats on the wall and its nut and lock",
        "washer bond it there; its four legs are pad 2, on CHASSIS. Never 112412: its threaded",
        "housing is plastic. Never KiCad's BNC_PanelMountable_Vertical: its pad 2 sits outside its own",
        "courtyard (wl-shook/docs/wl-sync-bnc-warning.md; tests/test_footprint.py).",
    ], X_NOTE, max(Y_NOTE3, y))

    y = note_block(sch, [
        "LAYOUT CONSTRAINT FOR TASK 12 (verbatim):",
        "\"Each BAT54S sits within 10 mm of the connector it protects, with at least two",
        "ground vias within 3 mm of its ground pad. At 8 kV IEC 61000-4-2 the strike is",
        "37.5 GA/s, so every nH of path inductance is ~37.5 V of overshoot and two",
        "parallel vias halve it. A clamp placed conveniently instead of closely is",
        "decoration.\"",
        "Applies to D1 (RWD_IN_BNC's clamp) and D2 (WITNESS_BNC's clamp) alike.",
        "STEP 9f: the clamps are now single BAT54s, each with a CDSOD323-T08L TVS beside",
        "it (fix round 1, ruling R-L62), whose anodes sit on RWD_RTN/WIT_RTN, not GND.",
        "SUPERSEDED BY SPEC Sec.7.5 ES-001/ES-002 AS AMENDED: no ground vias at these",
        "clamps; each anode reaches its own BNC's shell through its return net and net",
        "tie, short and wide, and stitching within 10mm of a BNC is CHASSIS-only (NOTE8).",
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
        "STEP 3 -- THE ISOLATED OUTPUT DRIVER (U4): the armed idle state must actively",
        "SINK the witness line.",
        "",
        "\"LOW = armed and healthy. HIGH pulse = a dose. HIGH beyond T_fault = fault,",
        "inhibited, priming, powered off, OR unplugged. This line's disconnect-reads-FAULT",
        "property depends on a bias pull-up that wl-sync must ADD -- its standard inbound",
        "channel has none (100 R + BAT54S clamp only). Do not assume one exists; see",
        "docs/wl-sync-interface-note.md.\"",
        "",
        "CORRECTED 2026-09-12: this design originally assumed wl-sync's inbound channels",
        "already carry a pull-up. Verified directly against wl-sync's own",
        "gen_breakout_taskpc_digital.py _place_inbound() (:1138-1153): 100R + BAT54S",
        "clamp, nothing else, on all 19 existing channels. The only 10k on that sheet is",
        "RWD_BTN's debounce pull-up (:1544); the only 1k is on a different sheet entirely",
        "(gen_breakout_comparators.py:658, the frame-time comparator). Neither is an input",
        "convention -- a false generalisation this design corrected before, not after,",
        "asking wl-sync for the fix (see docs/wl-sync-interface-note.md Sec.2).",
        "",
        "THE PULL-UP MUST BE 10k-47k TO +5V, OR 10k-18k TO +3V3 -- A REQUIREMENT; THE 10k IS",
        "NOMINAL, +-1% ALLOWED (9.90k actual). (Step 9h; rulings R-L65, R-L70, R-L70a, R-L71;",
        "spec Sec.2.3). The LOW at wl-sync's pin",
        "is U4's VCE(sat) (<= 0.3V, TLP291 p.4) plus the line current through two 100R",
        "(wl-sync's and this sheet's). Held to <= 0.65V: wl-sync's LVC541 V_IL max 0.8V",
        "less a 0.15V guard band. At 10k (hardware/spice/bnc_loops.py): 0.40V worst at",
        "25C (W2), 0.458V scaled to the 66C interior limit (W5), 0.511V aged ten years",
        "at 66C (W6; Toshiba AKX00788 p.12, Dt 0.5: an aged sink of 0.71mA, a design",
        "figure, not a guarantee; 10k asks 0.485mA, 1.46x; 9.90k asks 0.490mA, 1.45x,",
        "0.512V, W6m). 4.7k (the floor until R-L65)",
        "asks 1.0mA: aged, its LOW is no longer covered.",
        "The floor was 3.3k until R-L64. At 1k the two 100R alone drop ~0.84V.",
        "The ceiling (R-L70, R-L70a, R-L71): released, less this side's 43uA promise at 66C,",
        "47k from 4.75V leaves 2.73V (limit 60.5k) and 18k from 3.135V leaves 2.36V (limit",
        "22.9k), over wl-sync's V_IH 2.0V + 0.15V. 47k to +3V3 would leave 1.11V: not a HIGH.",
        "A receiver with a higher threshold computes its own (wl-touchtrain's: about 10k).",
    ], X_NOTE, max(Y_NOTE6, y))

    y = note_block(sch, [
        "THIS BUILD IS INCOMPLETE: Task 9 (sequencer) does not exist yet, so",
        "DOSE_PULSE and CFG_PULSE are undriven in this commit. Same situation",
        "gen_juicer_power.py's own QUIET/Q3_GATE faced against Task 7 -- same fix, weak",
        "pull resistors matching each net's own idle baseline, overpowered trivially once",
        "Task 9's real push-pull outputs exist:",
        "  100k: DOSE_PULSE -> GND     (matches its own idle-LOW baseline, Sec.2.2)",
        "  100k: +5V -> CFG_PULSE      (matches its own idle-HIGH baseline, Sec.2.2.1)",
        "kicad-cli sch erc still reports one warning per net -- expected and accepted,",
        "matching Task 5's own precedent for QUIET, not silenced by these resistors",
        "(100k is deliberately weak).",
        "",
        "ARM IS DIFFERENT (Task 7 fix round 3): it is driven project-wide by the",
        "sequencer sheet's own AND gate (ARM = ARM_SW AND NOT PRIME AND NOT PURGE) --",
        "a real, low-impedance source, not an undriven net. This sheet's own former",
        "defensive pull-down on ARM (100k to GND, disarmed-by-default) was removed",
        "rather than kept: it became vestigial dead weight once that gate existed, and",
        "the disarmed-by-default posture it provided is preserved anyway (the",
        "sequencer's own ARM_SW is itself pulled to GND with no supervisor yet, giving",
        "the identical power-up-disarmed result one level removed).",
        "",
        "PARTS: U1/U4 are Isolator:TLP291(GB,E) (ruling R-L61), PHOTOTRANSISTOR",
        "couplers (output = CTR x I_F). The brief's original \"TLP2361-class\" (a logic-output coupler) had no",
        "installed symbol; Step 9f (ruling R-L60) retired that wording -- TLP291 is the",
        "design, and NOTE1 carries its CTR argument. D1/D2 are Nexperia BAT54,215 on the",
        "stock Diode:BAT54W symbol (same 1 A / 2 NC / 3 K pinning) and a SOT-23 footprint.",
        "The two TVS parts are Bourns CDSOD323-T08L (ruling R-L62) on Device:D_Zener",
        "(1 = K) and D_SOD-323 (pad 1 = K = the band). NT1/NT2 are copper, not parts:",
        "in_bom no.",
        "",
        "FB1/FB2 placed as a single 2-pin Device:FerriteBead per line -- differential-mode",
        "only, NOT the common-mode measure. See NOTE2 (FIX ROUND 1): design spec Sec.7.5's",
        "own \"common-mode choke\" ask was wrong as a board part; CM suppression on this",
        "line is a clip-on ferrite on the assembled cable, a BOM item, not a symbol here.",
    ], X_NOTE, max(Y_NOTE7, y))

    y = note_block(sch, [
        f"NOTE8 -- THE ISOLATION BOUNDARY RUNS THROUGH {r['input_opto']} AND {r['output_opto']} "
        f"(Step 9f, ruling R-L60).",
        f"CABLE SIDE, CHASSIS-referenced, touching neither +5V nor GND: {r['input_bnc']}/"
        f"{r['output_bnc']}, {r['input_ferrite']}/{r['output_ferrite']}, {r['input_series_r']}, "
        f"{r['input_led_r']}, {r['output_series_r']}, {r['input_clamp_d']}/{r['output_clamp_d']}, "
        f"{r['input_tvs']}/{r['output_tvs']},",
        f"{r['input_opto']}'s LED (pins 1-2), {r['output_opto']}'s phototransistor (pins 3-4), "
        f"RWD_RTN, WIT_RTN, {r['input_shell_tie']}/{r['output_shell_tie']}.",
        f"INTERNAL SIDE, on GND: {r['input_opto']}'s phototransistor, {r['input_pullup_r']}, "
        f"{r['input_schmitt_u']}, {r['witness_mux_u']}, {r['dose_pulse_pulldown_r']}/"
        f"{r['cfg_pulse_pullup_r']}, {r['output_led_r']}, {r['output_opto']}'s LED.",
        "GND meets CHASSIS only at the power sheet's 1M (|| 10nF, and the four",
        "battery-entry feedthroughs at RF) -- unchanged.",
        "",
        f"EACH LOOP RETURNS AT ITS OWN SHELL: RWD_RTN ({r['input_opto']} pin 2, "
        f"{r['input_clamp_d']}/{r['input_tvs']} anodes) joins CHASSIS only",
        f"through {r['input_shell_tie']}, and WIT_RTN ({r['output_opto']} pin 3, "
        f"{r['output_clamp_d']}/{r['output_tvs']} anodes) only through {r['output_shell_tie']}.",
        "The net ties keep each return its own net; DRC holds only that much. WHERE each",
        f"lands is a geometric rule (plan Task 12, checked by tests/test_placement.py):",
        f"{r['input_shell_tie']}'s CHASSIS pad joins a {r['input_bnc']} shell pad by a dedicated "
        f"track <= 5mm, and no CHASSIS zone",
        f"connects that pad except through it; likewise {r['output_shell_tie']} and {r['output_bnc']}.",
        "",
        f"WHY: until Step 9f {r['input_opto']}'s LED cathode and {r['output_opto']}'s emitter "
        "sat on GND, so in a floating",
        "box both loops returned through 1M. The input LED saw ~4uA, the witness LOW",
        "existed only through a clamp diode into the reward cable, and while armed a",
        "reward command lifted GND ~4.9V and put a HIGH on the witness for the command's",
        "length -- a forged dose. Any earthed cable on a bench hides all of it. Spec",
        "Sec.12's floating-box BNC row tests it on the battery alone, with nothing on the",
        "SWD header. tests/test_isolation_boundary.py checks it as topology. (The other",
        "notes on this sheet use the generator's local names -- U1/U4, D1/D2, J1/J2 --",
        "which are not the placed references; this note uses the placed ones.)",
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
    # Step 9h (ruling R-L66): the BNC loops' designators are published
    # (hardware/gen/bnc_designators.py); refuse to write a sheet that moved any of them.
    check_generated("interface", refs)
    rendered = net_ties_out_of_bom(sch.render(paper="A2"), expected=2)
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "interface.kicad_sch"
    sch_path.write_text(rendered)
    write_project_stub(OUT.parent / "juicer.kicad_pro")  # no-op if already written
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    return refs


if __name__ == "__main__":
    main()
