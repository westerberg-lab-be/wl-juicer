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

  1. THE INPUT CHAIN: BNC -> ferrite -> 100R -> {BAT54S clamp, 3.6k -> opto LED} -> GND,
     isolated side -> pull-up -> 74HCT14 Schmitt -> REWARD_IN. The 3.6k/100R pair is not
     a free choice -- it is sized to hold wl-sync's own R203 comment true on THEIR board
     (see _place_input_chain()'s own docstring for the arithmetic and why it matters).

  2. THE WITNESS MULTIPLEXER: WITNESS_OUT = ARM ? DOSE_PULSE : CFG_PULSE, one 74HC157-
     class 2:1 mux. This is the sheet's most important part -- see
     _place_witness_mux()'s own docstring for why a hardware mux, not firmware
     discipline, is what keeps a dishonest supervisor from forging a delivered dose.

  3. THE ISOLATED OUTPUT DRIVER: a second opto, wired so the armed-idle state actively
     SINKS the witness line -- wl-sync's own external pull-up (which this design must
     ask wl-sync to add; their standard inbound channel has none) is what turns a dead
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

from kicad_sch import (
    Sch, find_max_refs, find_root_uuid, find_sheet_instance_path, pin_pos, write_project_stub,
)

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

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad
# footprint libraries (kicad_pcb.footprint_pads() / a raw grep of the .pretty directory --
# see task-6-report.md for the specific commands), matching Task 5's own discipline, not
# assumed from a symbol's own default Footprint property (most of these parts do not even
# have one -- see below).
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"                 # BAT54S -- its own stock Footprint
FOOTPRINT_SOIC4 = "Package_SO:SOIC-4_4.55x2.6mm_P1.27mm"      # TLP291 -- its own stock Footprint
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"     # 74HC14 -- NO stock Footprint
# property on this symbol (checked: blank) -- same TI SN74HCT14D package wl-sync's own
# gen_breakout_taskpc_digital.py FOOTPRINT_SOIC14 constant uses for the identical part.
FOOTPRINT_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"     # 74LS157 -- also no stock
# Footprint property; confirmed present on disk (Package_SO.pretty) for a real SN74HC157
# family SOIC-16 (D-suffix) part, matching this project's hand-solderable-SOIC convention
# for every other 74-series part on this board (never TSSOP).
FOOTPRINT_BNC = "Connector_Coaxial:BNC_TEConnectivity_1478204_Vertical"  # Amphenol RF
# 112404 -- mandatory, per this project's own CLAUDE.md-adjacent house rule (task-6
# dispatch, and tests/test_footprint.py's own permanent negative control): NEVER
# BNC_PanelMountable_Vertical, whose pad 2 is a 15.24mm ring around a 9.65mm drill sitting
# outside its own courtyard (wl-shook/docs/wl-sync-bnc-warning.md) -- confirmed this
# footprint's real pad layout instead (pad "1" once at the centre, pad "2" four times, the
# shell's own mounting legs), matching Connector:Conn_Coaxial's 2-pin symbol exactly.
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

# Row 1: BAT54S clamp, 3.6k, opto1 (LED side of the input isolator) -- own private row.
Y_ROW1 = GRID(1 * ROW_PITCH)
X_D1, Y_D1 = GRID(20), Y_ROW1            # D1: BAT54S clamp on RWD_IN_PROT
X_R2, Y_R2 = GRID(60.96), Y_ROW1         # R2: 3.6k LED current-set resistor
X_U1, Y_U1 = GRID(101.6), Y_ROW1         # U1: TLP291 (TLP2361-class stand-in), input opto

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

# Row 4: output driver -- LED series R, opto2, BAT54S clamp2. Own private row.
Y_ROW4 = GRID(4 * ROW_PITCH)
X_R7, Y_R7 = GRID(20), Y_ROW4            # R7: 470R LED current-set resistor (output side)
X_U4, Y_U4 = GRID(60.96), Y_ROW4         # U4: TLP291, output opto (isolated driver)
X_D2, Y_D2 = GRID(101.6), Y_ROW4         # D2: BAT54S clamp on WITNESS_DRV

# Row 5: witness output panel -- series R, ferrite, BNC. Own private row.
Y_ROW5 = GRID(5 * ROW_PITCH)
X_R8, Y_R8 = GRID(20), Y_ROW5            # R8: 100R series (panel convention)
X_FB2, Y_FB2 = GRID(60.96), Y_ROW5       # FB2: output ferrite (differential-mode only --
# NOT the common-mode measure; see NOTE2, fix round 1)
X_J2, Y_J2 = GRID(101.6), Y_ROW5         # J2: WITNESS_BNC panel jack

# Rows 6+: on-sheet annotation text blocks -- documentation only, no electrical meaning.
X_NOTE = GRID(20)
Y_NOTE1 = GRID(6 * ROW_PITCH)   # Step 1: 1.03mA arithmetic and why it matters
Y_NOTE2 = GRID(7 * ROW_PITCH)   # panel convention, CM choke, and the ferrite substitution
Y_NOTE3 = GRID(8 * ROW_PITCH)   # BNC footprint warning
Y_NOTE4 = GRID(9 * ROW_PITCH)   # layout constraint for Task 12 (verbatim)
Y_NOTE5 = GRID(10 * ROW_PITCH)  # the witness mux (verbatim)
Y_NOTE6 = GRID(11 * ROW_PITCH)  # the isolated output driver (verbatim + correction)
Y_NOTE7 = GRID(12 * ROW_PITCH)  # build-incompleteness pull resistors + part substitutions
NOTE_DY = GRID(5.08)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> None:
    """One multi-line documentation note -- Sch.text() forbids embedded newlines, so a
    paragraph is one call per line, stacked at NOTE_DY -- same convention as
    gen_juicer_power.py's own note_block()."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)


# ---------------------------------------------------------------------------
# Shared placement helpers -- duplicated rather than imported, same convention
# gen_juicer_power.py's own module comment gives for this (kicad_sch.py is this
# project's shared machinery; another generator file is not).
# ---------------------------------------------------------------------------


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


def bidirectional_clamp(sch, x, y, net_signal, net_hi, net_lo):
    """Place a BAT54S wired as a genuine two-rail series-pair clamp -- IDENTICAL topology
    and pin mapping to wl-sync's own gen_breakout_taskpc_digital.py bidirectional_clamp()
    (read directly from that file before writing this, per this repo's own CLAUDE.md
    rule), confirmed against the real installed Diode:BAT54S symbol rather than trusted
    from that comment alone: pin 1 = A (anode only, etype passive) -> net_lo; pin 3 = COM
    (the genuine series midpoint) -> net_signal; pin 2 = K (cathode only, etype passive)
    -> net_hi. D1(internal) = anode(1)->cathode(3=COM) conducts when net_lo exceeds
    net_signal (low-side clamp); D2(internal) = anode(3=COM)->cathode(2) conducts when
    net_signal exceeds net_hi (high-side clamp) -- i.e. net_signal is clamped to the
    range [net_lo - Vf, net_hi + Vf].

    Both instances on this sheet call this with net_hi="+5V", net_lo="GND" -- the
    signal's own normal rails, so both internal diodes sit reverse-biased (blocking) in
    normal operation and only conduct on a genuine overvoltage/undervoltage fault, same
    reasoning wl-sync's own docstring gives for its analogous 5V-referenced usage.
    """
    ref = sch.next_ref("D")
    pins = sch.place("Diode", "BAT54S", ref, "BAT54S", x, y, footprint=FOOTPRINT_SOT23)
    px, py = pin_pos(x, y, pins["1"])
    sch.label(net_lo, px, py)
    px, py = pin_pos(x, y, pins["3"])
    sch.label(net_signal, px, py)
    px, py = pin_pos(x, y, pins["2"])
    sch.label(net_hi, px, py)
    return ref


TLP291_RANK = "(Y,E)"  # FIX ROUND 1 (coordinator review): Toshiba's own ordering
# convention (TLP291 datasheet 2014-09-22, p.2 Note1: "Specify both the part number and
# a rank in this format when ordering (e.g.) rank GB: TLP291 (GB,E" -- closed here with a
# trailing ")" for a clean schematic Value field; Toshiba's own catalogue notation leaves
# it open) -- Rank Y (marking
# "YE") is the CHEAPEST rank that still carries a GUARANTEED minimum: CTR 50-150% at
# IF=5mA, VCE=5V, Ta=25C (same table, p.2). Ordering the bare, unranked part risks any
# CTR in the full 50-400% band with no guarantee which; Rank Y pins the FLOOR this
# sheet's own margin arithmetic below is computed against. "E" = RoHS-compatible (Note4);
# a TP (tape&reel) suffix is a packaging detail for BOM-lock, not an electrical one.


def place_tlp291(sch, x, y, led_a_net, led_k_net, pt_e_net, pt_c_net):
    """Place one Isolator:TLP291 -- see module docstring's "PART SUBSTITUTION" note (and
    the on-sheet NOTE7 annotation) for why this stands in for the brief's own
    "TLP2361-class" naming: grepped every .kicad_sym under this machine's installed KiCad
    symbols directory for "TLP2361" and found none anywhere. TLP291 is Toshiba's own
    currently-produced part in the same LED+phototransistor MECHANICAL class, placed here
    BY NAME -- but NOT the same ELECTRICAL class, and the Value/Description below say so
    plainly rather than implying otherwise (FIX ROUND 1, coordinator review: the previous
    Description -- "TLP2361-class opto: LED + phototransistor, isolated" -- read as if
    TLP2361 and TLP291 were interchangeable; they are not). TLP2361 is a LOGIC-OUTPUT
    coupler (photodiode + detector IC; its output does not depend on CTR at all).
    TLP291 is a bare PHOTOTRANSISTOR coupler, whose output current is CTR x I_F -- a
    real, worse-in-kind substitution, not merely a slower one. See NOTE1 for the CTR
    margin arithmetic this substitution actually requires.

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
        extra_props={"Description": "Phototransistor optocoupler (CTR-dependent output) "
                                     "substituted for logic-output TLP2361 -- see NOTE1"},
    )
    for num, net in (("1", led_a_net), ("2", led_k_net), ("3", pt_e_net), ("4", pt_c_net)):
        px, py = pin_pos(x, y, pins[num])
        sch.label(net, px, py)
    return ref


def _place_input_chain(sch, refs):
    """Step 1: BNC -> ferrite -> 100R -> {BAT54S clamp, 3.6k -> opto LED} -> GND,
    isolated side -> pull-up -> 74HCT14 Schmitt -> REWARD_IN.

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

    D1 (bidirectional_clamp, hi=+5V/lo=GND): taps RWD_IN_PROT, same panel-pin-clamp
    convention as every input on this board's peer projects.

    R2 (3.6k) + U1 (TLP291, substituted for "TLP2361-class" -- see place_tlp291()'s own
    docstring for why this is a substitution in KIND, not just part number): RWD_IN_PROT
    -> R2 -> LED anode; LED cathode -> GND. THE ARITHMETIC THIS PAIR EXISTS TO SATISFY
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
    1.03 mA LED current this demands CTR >= 4.9%. TLP291 Rank Y (TLP291_RANK, ordered
    explicitly -- see that constant's own comment) GUARANTEES CTR >= 50% at IF=5mA,
    VCE=5V -- 10.2x margin AT THAT CONDITION. NOTE1 gives the honest remainder: Toshiba's
    own datasheet has NO guaranteed minimum at 1.03 mA (5x below the 5mA characterisation
    point) for any rank, only a reference IC/IF-IF curve explicitly marked "not
    guaranteed by production test" -- read directly (TLP291 datasheet, 2014-09-22, p.6)
    before writing this, per this repo's own CLAUDE.md rule, and reported as what it
    actually is: reference, not guarantee.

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
    r1 = two_pin(sch, "Device", "R", "R", "100", X_R1, Y_R1, "RWD_IN_L", "RWD_IN_PROT", footprint=FOOTPRINT_R)
    d1 = bidirectional_clamp(sch, X_D1, Y_D1, "RWD_IN_PROT", "+5V", "GND")
    r2 = two_pin(sch, "Device", "R", "R", "3.6k", X_R2, Y_R2, "RWD_IN_PROT", "RWD_LED_A", footprint=FOOTPRINT_R)
    u1 = place_tlp291(sch, X_U1, Y_U1, "RWD_LED_A", "GND", "GND", "REWARD_IN_RAW")
    r3 = two_pin(sch, "Device", "R", "R", "100k", X_R3, Y_R3, "+5V", "REWARD_IN_RAW", footprint=FOOTPRINT_R)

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
    # by this package's own 100nF. Its input sees the encoder's 5 V CMOS push-pull Z
    # directly (VDD-0.1 V / 0.1 V, 8 ns edges, AMT112S datasheet p.2), well clear of the
    # HCT thresholds; the Schmitt action is a bonus on a cable signal, not a requirement.
    up = sch.place("74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, Y_U2 + GATE_DY, unit=2,
                   footprint=FOOTPRINT_SOIC14)
    px, py = pin_pos(X_U2, Y_U2 + GATE_DY, up["3"])
    sch.label("ENCODER_Z", px, py)
    px, py = pin_pos(X_U2, Y_U2 + GATE_DY, up["4"])
    sch.label("ENC_Z_N", px, py)

    for unum, in_p, out_p in ((3, "5", "6"), (4, "9", "8"), (5, "11", "10"), (6, "13", "12")):
        uy = Y_U2 + (unum - 1) * GATE_DY
        up = sch.place("74xx", "74HC14", u2_ref, "SN74HCT14D", X_U2, uy, unit=unum, footprint=FOOTPRINT_SOIC14)
        px, py = pin_pos(X_U2, uy, up[in_p])
        sch.label("GND", px, py)
        px, py = pin_pos(X_U2, uy, up[out_p])
        sch.no_connect(px, py)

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
    refs["input_led_r"] = r2
    refs["input_opto"] = u1
    refs["input_pullup_r"] = r3
    refs["input_schmitt_u"] = u2_ref
    refs["input_schmitt_decouple_c"] = cap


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
    sized for robust phototransistor saturation against WHATEVER pull-up wl-sync
    eventually adds (their own precedents are 10k and 1k -- Sec.2.3), with margin: even
    at TLP291's worst-case 50% CTR this gives ~4mA of collector current, an order of
    magnitude over the ~0.5mA a 10k external pull-up would ever need sunk. Continuous
    dissipation (~8.1mA x ~1.3V =~ 11mW in the LED, ~31mW in R7) is comfortably inside a
    0603's rating -- and this LED genuinely IS on for hours at a time, not a rare pulse:
    LOW is the ARMED/HEALTHY state, expected to be this line's most common condition,
    unlike U1's LED, which is idle OFF and only pulses.

    Phototransistor: emitter (pin 3) -> GND; collector (pin 4) -> WITNESS_DRV. When the
    LED is on (WITNESS_OUT LOW, armed), the phototransistor saturates WITNESS_DRV toward
    GND -- actively sinking whatever wl-sync's own external pull-up is trying to hold
    HIGH. When the LED is off (WITNESS_OUT HIGH -- a dose pulse, a fault, or simply no
    supervisor asserting anything because the box is unpowered), the phototransistor is
    OFF and WITNESS_DRV is left to wl-sync's own pull-up entirely -- this board's own
    driver neither sources nor fights it, by construction, which is exactly what makes
    "disconnected" and "powered off" read the same as any other HIGH-beyond-T_fault fault
    on wl-sync's side (NOTE6).

    D2 (bidirectional_clamp, hi=+5V/lo=GND) taps WITNESS_DRV -- same panel-clamp
    convention as D1, protecting this board's own driver transistor from whatever
    wl-sync's cable end can inject.

    R8 (100R) + FB2 (ferrite, differential-mode only -- FIX ROUND 1, see NOTE2) + J2:
    WITNESS_DRV -> R8 -> WITNESS_L -> FB2 -> WITNESS_BNC -> J2's centre pin; J2's shell ->
    CHASSIS. Same series-R-then-clamp-then-ferrite topology as the input side, mirrored --
    "every panel connection on this board carries both" (Step 3's own brief text), and
    the 100R reuses this board's own established panel-series value (R1's own value,
    NOTE1) since nothing here calls for a different one. Common-mode suppression on this
    line is a clip-on ferrite on the assembled coax (BOM item, NOTE2) -- FB2 does not
    provide it.
    """
    r7 = two_pin(sch, "Device", "R", "R", "470", X_R7, Y_R7, "+5V", "WITNESS_LED_A", footprint=FOOTPRINT_R)
    u4 = place_tlp291(sch, X_U4, Y_U4, "WITNESS_LED_A", "WITNESS_OUT", "GND", "WITNESS_DRV")
    d2 = bidirectional_clamp(sch, X_D2, Y_D2, "WITNESS_DRV", "+5V", "GND")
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

    refs["output_led_r"] = r7
    refs["output_opto"] = u4
    refs["output_clamp_d"] = d2
    refs["output_series_r"] = r8
    refs["output_ferrite"] = fb2
    refs["output_bnc"] = j2_ref


def _place_annotations(sch):
    """Every Sch.text() note the brief asks for. NOTE4, NOTE5 and the first paragraph of
    NOTE6 are VERBATIM quotes from this task's own dispatch -- reproduced exactly,
    wrapped only at existing clause boundaries -- per the same practice
    gen_juicer_power.py's own _place_annotations() docstring establishes for its two
    verbatim blocks.
    """
    note_block(sch, [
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
        "CTR MARGIN, CLOSED NOT DEFERRED (FIX ROUND 1, coordinator review): U1 is TLP291,",
        "not TLP2361 (no installed symbol -- see place_tlp291()); TLP291's output current",
        "is CTR x I_F, so at a FIXED 1.03mA this sheet cannot raise LED current for margin",
        "-- R3 (the collector pull-up) is the only lever. R3=100k needs I_C=5V/100k=",
        "0.050mA to pull the node fully LOW, i.e. CTR>=4.9% at 1.03mA. TLP291 Rank Y",
        "(ordered explicitly -- TLP291_RANK) GUARANTEES CTR>=50% at IF=5mA, VCE=5V (Toshiba",
        "TLP291 datasheet, 2014-09-22, p.2/p.4) -- 10.2x margin AT THAT CONDITION.",
        "HONEST REMAINDER: Toshiba publishes NO guaranteed CTR minimum at 1.03mA for any",
        "rank -- only a reference IC/IF-IF curve (same datasheet, p.6), explicitly marked",
        "\"presented for reference only and not guaranteed by production test\". That curve",
        "is still rising from 0.1mA through a peak near 5-10mA, with no collapse by 1mA --",
        "consistent with, but not a guarantee of, margin at the real operating point. If a",
        "guaranteed number ever matters more than this reference curve, the fix is a",
        "logic-output opto (HCPL-0201/-0211/-2201/6N137 class, all installed in Isolator),",
        "not a bigger R3.",
    ], X_NOTE, Y_NOTE1)

    note_block(sch, [
        "PANEL CONVENTION: series R + BAT54S clamp at every panel pin (this board's own",
        "house rule). BNC shells bond to CHASSIS, never GND -- the 360 degree shield bond",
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
    ], X_NOTE, Y_NOTE2)

    note_block(sch, [
        "BNC FOOTPRINT: Connector_Coaxial:BNC_TEConnectivity_1478204_Vertical (Amphenol",
        "RF 112404) ONLY. Never BNC_PanelMountable_Vertical -- its pad 2 is a 15.24mm ring",
        "around a 9.65mm drill sitting outside its own courtyard, and put a hole through",
        "two op-amps on a sibling project (wl-shook/docs/wl-sync-bnc-warning.md).",
        "tests/test_footprint.py enforces this project-wide as a permanent negative",
        "control.",
    ], X_NOTE, Y_NOTE3)

    note_block(sch, [
        "LAYOUT CONSTRAINT FOR TASK 12 (verbatim):",
        "\"Each BAT54S sits within 10 mm of the connector it protects, with at least two",
        "ground vias within 3 mm of its ground pad. At 8 kV IEC 61000-4-2 the strike is",
        "37.5 GA/s, so every nH of path inductance is ~37.5 V of overshoot and two",
        "parallel vias halve it. A clamp placed conveniently instead of closely is",
        "decoration.\"",
        "Applies to D1 (RWD_IN_BNC's clamp) and D2 (WITNESS_BNC's clamp) alike.",
    ], X_NOTE, Y_NOTE4)

    note_block(sch, [
        "STEP 2 -- THE WITNESS MULTIPLEXER, the sheet's most important part. U3",
        "(74HC157-class 2:1 mux): WITNESS_OUT = ARM ? DOSE_PULSE : CFG_PULSE (S=ARM,",
        "I0a=CFG_PULSE, I1a=DOSE_PULSE, Za=WITNESS_OUT).",
        "",
        "\"A dose pulse is HIGH-going from a LOW baseline, and the LOW baseline exists",
        "only while ARM is asserted -- where this mux sources the line from the encoder",
        "and the supervisor's driver is disconnected. The supervisor can say what the box",
        "IS and never that it DELIVERED. That property is enforced here, by this mux, not",
        "by firmware discipline. Do not add a software path to this net.\"",
    ], X_NOTE, Y_NOTE5)

    note_block(sch, [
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
    ], X_NOTE, Y_NOTE6)

    note_block(sch, [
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
        "PART SUBSTITUTIONS (no installed KiCad symbol for the brief's exact class):",
        "U1/U4 placed as Isolator:TLP291(Y,E) (real, installed, currently-produced)",
        "standing in for \"TLP2361-class\" -- grepped every .kicad_sym on this machine, no",
        "TLP2361 anywhere. This is a substitution IN KIND, not just speed: TLP2361 is a",
        "LOGIC-OUTPUT coupler (CTR-independent); TLP291 is a bare PHOTOTRANSISTOR coupler",
        "(output = CTR x I_F). See NOTE1 for the CTR margin this substitution actually",
        "requires, closed against Toshiba's real datasheet, not deferred to bring-up.",
        "",
        "FB1/FB2 placed as a single 2-pin Device:FerriteBead per line -- differential-mode",
        "only, NOT the common-mode measure. See NOTE2 (FIX ROUND 1): design spec Sec.7.5's",
        "own \"common-mode choke\" ask was wrong as a board part; CM suppression on this",
        "line is a clip-on ferrite on the assembled cable, a BOM item, not a symbol here.",
    ], X_NOTE, Y_NOTE7)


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
    +5V/GND pin this sheet adds is either passive (BAT54S, FerriteBead, Conn_Coaxial,
    R/C) or power_in on 74HC14/74LS157's own VCC/GND pins -- and both +5V and GND already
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
    _place_annotations(sch)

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


def main():
    sch, refs = build()
    rendered = sch.render(paper="A2")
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
