"""Generator for hardware/juicer/sheets/drive.kicad_sch -- Task 8
(.superpowers/sdd/2026-09-12-wl-juicer/task-8-brief.md): the linear motor drive. Two
MOSFET H-bridges (one per stepper phase) that change state only at 675 Hz step
boundaries and never PWM; current magnitude in each bridge's low-side return is set by
a compensated linear regulator (op-amp + sense resistor + pass MOSFET), not a chopper.
**This sheet contains no switching regulator anywhere** -- the entire point, since the
recording spans Neuropixels, Intan, EEG and ECoG 1.5 m away (see _place_annotations()
for the verbatim rationale this sheet is required to carry).

Same house idiom as every sibling generator (gen_juicer_power.py / gen_juicer_interface.py
/ gen_juicer_sequencer.py, all read first): every component pin gets a global label at its
own exact schematic coordinate; two pins share a net iff their labels share text; no wires.

WHY A DIGITAL SEQUENCER LIVES ON A SHEET CALLED "drive" -- STEP/DIR ALONE DO NOT DRIVE A
BRIDGE. `STEP`/`DIR` (Task 7) is a single 675 Hz pulse train plus one direction level --
exactly a commodity stepper-driver IC's own STEP/DIR interface (A4988/DRV8825-class), which
internally runs a 4-state translator most of these boards buy in silicon. There is no such
IC here (Task 7's own CONTRACT_NETS produce STEP/DIR and nothing more granular), so
_place_phase_sequencer() below builds the translator from two small parts: a synchronous
up/down counter clocked directly by STEP (no gating on the clock path -- see that function's
own docstring for why an earlier AND/OR-gated design was rejected as a hazard, not merely
inelegant) and one XOR gate performing the standard binary-to-Gray conversion that turns a
2-bit up/down count into the two phase-direction bits a two-phase-full-step bridge needs.
Two-phase-full-step (both phases always current-carrying, only direction changing) rather
than wave drive (one phase at a time) is not a style choice: spec Sec.5.1's own torque
margin (79% average current at the low rail) already assumes both phases always energised
-- confirmed against the design's own dissipation table (NOTE4 in this module's own
_place_annotations()): Motor I2R = 5.0 W = 2 x (0.67A)^2 x 5.6ohm, i.e. BOTH phases
dissipating simultaneously, not one at a time.

FIVE STAGES:

  1. PHASE SEQUENCER (_place_phase_sequencer): STEP/DIR -> PHASE_A_DIR, PHASE_B_DIR.
  2. PHASE DRIVER, called once per phase (_place_phase_driver): the H-bridge (4 MOSFETs,
     P-channel high side / N-channel low side), the VBAT-referenced gate level-shifters
     that make the bridge switch fully off at the true rail (Step 1's own polarity
     analysis, in that function's docstring), and the compensated linear current source
     (op-amp + Rfb/Cc + pass MOSFET) in the bridge's low-side return.
  3. SHARED V_REF divider, off +5V, never VBAT (_place_vref_and_connector).
  4. MOTOR CONNECTOR, 4-way keyed, pin-to-phase assignment fixed HERE for the first time
     (hardware/lib/wl-juicer.kicad_sym's own PumpMotor_4W docstring says so explicitly --
     _place_vref_and_connector()).
  5. ON-SHEET ANNOTATIONS (_place_annotations): the compensation derivation, the gate
     slew-rate spec and its own arithmetic, the dissipation budget worked in numbers
     against the motor Task 1 actually adopted, the linear-vs-chopper rationale verbatim,
     and the TH-002 keep-out.

REAL-PART VERIFICATION DONE THIS TASK, NOT ASSUMED (CLAUDE.md's "open the document" rule,
same discipline Task 7 applied to TI's CD4060B and this task applies again):

  - STEP 9n REPLACED THE WHOLE CURRENT SOURCE'S PARTS for the Boxer 9QX's motor, and found that
    the old ones could not have driven either motor. hardware/spice/phase_drive.py has the
    figures, tests/test_spice_phase_drive.py gates them:
      * HEADROOM. The IRF510 needs ~4.85 V of VGS at 0.68 A (Vishay 91015 Rev D Fig.3, typical)
        and its gate sits 0.22 V higher. The LM2904 on +5 V gives 3.3 V min, 3.5 V typ (onsemi
        LM358/D Rev 36). The bench of Task 8 assumed VTO 2.0 V and an op-amp with no rails, so
        it could not show it. Now: IRL510PBF, ~2.6 V at 0.68 A (Vishay 91297 Rev C Fig.3;
        VGS(th) 1.0-2.0 V), and an MCP6002 (Microchip DS20001733), which swings to 25 mV of
        its rails: 2.1 V typical, 1.8 V worst-case headroom, and 1.5 V at 1.0 A.
      * LOOP. The IRL510 has seven times the IRF510's gain, so C_c goes from 470 pF to 1.5 nF:
        66-81 deg at 3.7-4.2 kHz over the coil's tolerance and 6.4-8.4 V.
  - TI SN74LS191 (the phase counter, placed as 74HC191 -- see _place_phase_sequencer() for
    the substitution): SDLS072 fetched directly; logic diagram (its own p.4) confirms CLK
    is the single synchronous clock (no dual up/down clock hazard the way a 74193-family
    part has), D/U is level-sampled (LOW=count up, per the timing diagram's own p.5/p.6
    "COUNT UP" region), CTEN is active-LOW count-enable, ~LOAD is active-LOW async
    parallel load -- none of this taken from the part's name or from memory of the more
    common 74193 family, which is NOT pin-for-pin compatible in behaviour (dual clock vs
    single clock + direction pin).

PART SUBSTITUTIONS (no installed KiCad symbol for the exact class; same discipline as
every substitution Tasks 6/7 made -- named plainly, Value overridden to the real orderable
part, root symbol placed by its own real name):
  - 74HC191 -> 74xx:74LS191 (root symbol; no 74HC191 entry in this machine's installed
    library, confirmed by grep; SN74HC191 is a real, orderable TI part).
  - IRL510PBF -> Transistor_FET:Q_NMOS_GDS (root symbol; no dedicated IRL510 entry, unlike
    IRF9540N/IRLZ44N below which both exist as real, dedicated, extends-free symbols).
  - MCP6002 -> Amplifier_Operational:LM2904, whose SOIC-8 pinout is the same (Step 9n).

Run directly: `python3 hardware/gen/gen_juicer_drive.py` (writes
hardware/juicer/sheets/drive.kicad_sch). Requires hardware/juicer/juicer.kicad_sch (Task 4)
and hardware/juicer/sheets/{power,interface,sequencer}.kicad_sch (Tasks 5/6/7) to already
exist -- build() reads all four: the first for this file's own real ancestor path, the
latter three for find_max_refs()/merge_max_refs() (this is the project's FOURTH real sheet,
so all three already-committed siblings must be seeded past).
"""
import re
from pathlib import Path

from kicad_sch import (
    Sch, find_root_uuid, find_sheet_instance_path, merge_max_refs, pin_pos,
)
from juicer_routing import write_project
from juicer_refs import LATE_REF_BASE, RETIRED_REFS, find_max_refs  # noqa: E402
from juicer_footprint_lock import lock_unit_footprints  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "juicer" / "sheets"
JUICER_ROOT_SCH = OUT.parent / "juicer.kicad_sch"
POWER_SCH = OUT / "power.kicad_sch"
INTERFACE_SCH = OUT / "interface.kicad_sch"
SEQUENCER_SCH = OUT / "sequencer.kicad_sch"
DRIVE_SHEETFILE = "sheets/drive.kicad_sch"

# ---------------------------------------------------------------------------
# Contract nets. THIS SHEET PRODUCES NONE -- brief's own words, verbatim: "Declare the
# consumed set and assert it." CONTRACT_NETS stays for source-compatibility with every
# sibling generator's own self_check() shape (a project-wide grep for "CONTRACT_NETS"
# should find a set on every sheet, even an empty one, rather than a sheet that silently
# omits the convention) and to keep self_check() below able to assert BOTH shapes
# uniformly; CONSUMES is the real contract this sheet has to keep.
# ---------------------------------------------------------------------------
CONTRACT_NETS = set()
assert len(CONTRACT_NETS) == 0

# STEP 9e: HOLD (the sequencer's HOLD timer, ~Q of its guard 74HC123 unit 1) joins:
# HIGH = drop VREF to 50 % between doses (_place_hold_switch()).
# STEP 9t fix round 5 (approved by the owner 2026-12-24): MOTOR_CUT_MCU, from the supervisor's PB5,
# joins: HIGH shorts VREF to GND (_place_motor_cut()).
CONSUMES = {"STEP", "DIR", "VBAT", "+5V", "GND", "HOLD", "MOTOR_CUT_MCU"}
assert len(CONSUMES) == 7

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad footprint
# libraries (ls/grep of the real .pretty directories -- see task-8-report.md for the
# specific commands), same discipline as every sibling generator.
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_R_SENSE = "Resistor_SMD:R_1206_3216Metric"          # R_sense: ~0.15W continuous
# during a 300ms dose at 0.67A/0.33ohm -- a 1206 case (vs 0603's ~100mW rating) so a
# temperature-dependent resistance drift never becomes a current-accuracy question.
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"          # decoupling, Cc, Vref bypass
FOOTPRINT_C_BULK_HV = "Capacitor_SMD:C_1210_3225Metric"        # local VBAT bulk -- TH-001
# (design spec Sec.7.5 rules table, restated by gen_juicer_power.py's own identical
# constant): VBAT runs 6.4-8.4V; a 16V-rated X7R at 8.4V loses most of its capacitance.
FOOTPRINT_TO220 = "Package_TO_SOT_THT:TO-220-3_Vertical"       # IRF9540N, IRLZ44N, IRL510PBF
FOOTPRINT_TO92 = "Package_TO_SOT_THT:TO-92"                    # 2N3904 level-shifter NPNs
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"                   # 2N7002, the HOLD switch (Step 9e)
FOOTPRINT_SOD123 = "Diode_SMD:D_SOD-123"                        # 1N4148W, HOLD fast turn-off
# One heatsink per pass device (TO-220). Step 9n: Boyd 531102B02500G, 10.4 C/W natural convection
# (Boyd board-level catalogue p.59), the 38.1 mm tall version of Step 9e's 531002B02500G (25.4 mm,
# 13.4 C/W): the same extrusion on the same land, because a 2.7 ohm coil leaves the pass device
# 4.3 W with VREF stuck at full where the old 5.6 ohm one left 2.9 W.
FOOTPRINT_HEATSINK = "Heatsink:Heatsink_AAVID_Extruded_531102B02500G_34.9x12.7mm_H38.1mm"
FOOTPRINT_SOIC8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"        # MCP6002
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"      # 74HC86
FOOTPRINT_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"      # 74LS191(->74HC191)
FOOTPRINT_MOTOR_CONN = "wl-juicer:PumpMotor_4W_Keyed"          # Task 4's own custom keyed
# footprint; fp-lib-table already registers the "wl-juicer" library (confirmed by reading
# hardware/juicer/fp-lib-table directly, not assumed).

# ---------------------------------------------------------------------------
# Layout grid -- same GRID() helper and ROW_PITCH discipline as every sibling generator.
# Coordinate constants are named by ROLE, never by reference designator (gen_juicer_
# sequencer.py's own FIX ROUND 2 note explains why at length: refdes depend on
# find_max_refs() seeding from sibling sheets and shift whenever any sibling changes,
# so a name like "X_U8" is a claim this file cannot keep -- naming the role instead makes
# no claim this file does not control).
# ---------------------------------------------------------------------------
G = 1.27


def GRID(v: float) -> float:
    return round(round(v / G) * G, 2)


SAT_DX = GRID(38.1)
SAT_DY = GRID(20.32)
GATE_DY = GRID(12.7)
ROW_PITCH = GRID(165.1)  # a phase driver (2 level-shifters, 4 bridge MOSFETs, 1 pass
# MOSFET, 1 op-amp unit, sense/compensation passives, local bulk caps -- ~18 parts across
# up to 15 columns) is this sheet's own largest single reach; sized generously, same
# collision-by-construction discipline gen_juicer_power.py's own ROW_PITCH comment
# establishes, so phase A's row cannot reach into phase B's.

X_NOTE = GRID(20)

# Row 0: the phase sequencer -- STEP/DIR -> PHASE_A_DIR/PHASE_B_DIR (shared, feeds both
# phase rows below).
Y_ROW0 = GRID(0)
X_PHASE_COUNTER, Y_PHASE_COUNTER = GRID(20), Y_ROW0      # 74HC191 up/down counter
X_PHASE_XOR, Y_PHASE_XOR = GRID(76.2), Y_ROW0            # 74HC86 Gray-decode XOR package

# Row 1 / Row 2: the two phase drivers -- identical circuit, called once per phase by
# _place_phase_driver(), each given its own row origin. All X offsets used INSIDE that
# function are relative to the origin it is passed, so they are declared there (as
# GRID()-wrapped literals, same convention) rather than as a second module-level block
# that would just repeat these two lines under different names.
Y_ROW1 = GRID(1 * ROW_PITCH)                             # phase A driver
Y_ROW2 = GRID(2 * ROW_PITCH)                              # phase B driver
X_PHASE_ORIGIN = GRID(20)

# Row 3: shared V_REF divider + the 4-way motor connector.
Y_ROW3 = GRID(3 * ROW_PITCH)
X_VREF, Y_VREF = GRID(20), Y_ROW3                # V_REF divider (off +5V, never VBAT)
X_MOTOR_CONN, Y_MOTOR_CONN = GRID(76.2), Y_ROW3  # PumpMotor_4W, pin-to-phase fixed here

# Rows 4+: on-sheet annotation text blocks.
Y_NOTE1 = GRID(4 * ROW_PITCH)   # topology + house-idiom + CONTRACT_NETS/CONSUMES summary
Y_NOTE2 = GRID(5 * ROW_PITCH)   # gate slew-rate spec + derivation (verbatim table)
Y_NOTE3 = GRID(6 * ROW_PITCH)   # compensation network: why R_fb is load-bearing
Y_NOTE4 = GRID(7 * ROW_PITCH)   # dissipation budget, in numbers, against the real motor
Y_NOTE5 = GRID(8 * ROW_PITCH)   # why linear at all (verbatim quote)
Y_NOTE6 = GRID(9 * ROW_PITCH)   # TH-002 keep-out + local bulk decoupling rationale
Y_NOTE7 = GRID(10 * ROW_PITCH)  # part substitutions + real-datasheet verification index
Y_NOTE8 = GRID(11 * ROW_PITCH)  # fix round 1: why no dead-time circuit -- RTN topology
NOTE_DY = GRID(5.08)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> None:
    """One multi-line documentation note -- Sch.text() forbids embedded newlines, so a
    paragraph is one call per line, stacked at NOTE_DY -- same convention as every
    sibling generator's own note_block()."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)


# ---------------------------------------------------------------------------
# Shared placement helpers -- duplicated rather than imported, same convention every
# sibling generator's own module comment gives for this.
# ---------------------------------------------------------------------------


def two_pin(sch, libname, symname, ref_prefix, value, x, y, net1, net2, footprint=""):
    """Place a 2-pin part between two labelled nets. Identical to every sibling
    generator's own two_pin()."""
    ref = sch.next_ref(ref_prefix)
    pins = sch.place(libname, symname, ref, value, x, y, footprint=footprint)
    x1, y1 = pin_pos(x, y, pins["1"])
    sch.label(net1, x1, y1)
    x2, y2 = pin_pos(x, y, pins["2"])
    sch.label(net2, x2, y2)
    return ref


def decouple(sch, x, y, value="100nF"):
    """One decoupling cap, +5V<->GND, placed just to the left of an IC at (x, y) -- same
    per-package convention as every sibling generator (each U gets its own)."""
    return two_pin(sch, "Device", "C", "C", value, x - SAT_DX, y, "+5V", "GND",
                    footprint=FOOTPRINT_C_SMALL)


def _place_phase_sequencer(sch, refs):
    """Stage 1: STEP/DIR (Task 7) -> PHASE_A_DIR, PHASE_B_DIR -- the two-phase-full-step
    translator neither Task 7 nor this sheet's brief spells out at the gate level (see this
    module's own docstring, "WHY A DIGITAL SEQUENCER LIVES ON A SHEET CALLED drive").

    REJECTED FIRST DESIGN, AND WHY -- a 74HC193-family dual-clock counter (UP/DOWN pins,
    the same part this project already uses four times on the sequencer sheet) gated
    combinationally: UP_CLK=AND(STEP,DIR), DOWN_CLK=AND(STEP,NOT DIR). Traced against the
    193 family's own operating condition (already the subject of THREE fix rounds on
    gen_juicer_sequencer.py, verbatim: "count-down input must be high when counting up")
    and it fails it structurally, not marginally: whichever AND term is not gating STEP
    sits at a CONSTANT LOW while the other counts (AND(anything, 0)=0), the opposite of
    the required idle-HIGH. Fixing that with an OR formulation
    (UP_CLK=OR(NOT_DIR,STEP)) satisfies the steady-state condition but creates a new one:
    the moment DIR changes value -- exactly the PRIME/PURGE direction reversal, which
    per the sequencer sheet's own PRIME_OR_PURGE path can happen on the SAME edge that
    STEP itself starts being driven from STEP_CLK -- both OR terms transition at once,
    producing a rising edge on the pin that is SUPPOSED to be idling high at the exact
    instant the other pin is supposed to be guaranteeing that idle state. A combinational
    hazard on a counter's own clock/idle line at a direction-reversal boundary is exactly
    the defect class gen_juicer_sequencer.py's own fix rounds 1/3/4 spent three rounds
    finding on a DIFFERENT chip's DOWN pin (queue counter's DOSE_DONE_CLK, GATED_UP) --
    not a hypothetical risk on this project, a recurring one.

    THE FIX IS A DIFFERENT PART, NOT A CLEVERER GATE. TI SN74LS191 (SDLS072, fetched and
    read directly -- p.4's own logic diagram, p.5-6's own timing diagrams) is a SYNCHRONOUS
    up/down counter with a SINGLE clock (CLK, pin 14, counts on the rising edge) and a
    LEVEL-SENSITIVE mode-select pin (D/U, pin 5, sampled synchronously AT that same clock
    edge -- confirmed from the timing diagram's own D/U trace sitting flat through each
    "COUNT UP"/"COUNT DOWN" region, LOW=up per the diagram, never asked to itself supply an
    edge). There is no second clock pin to keep idling correctly, so THIS class of hazard
    cannot exist by construction: CLK<-STEP directly, D/U<-DIR directly, no combinational
    logic anywhere on the path from either contract net to this chip's own inputs.
    SUBSTITUTION (same discipline as every other one on this project): no `74HC191` entry
    in this machine's installed KiCad library (grepped); `74LS191` is real, installed,
    extends-free, and SN74HC191 is a real orderable TI part -- placed by the LS191 root
    symbol, Value overridden to the intended part number.

    PIN FUNCTION, verified against the fetched datasheet, not the part's common-knowledge
    reputation (this family is easy to confuse with the differently-behaved 74193 this
    project already uses elsewhere): CTEN (pin 4, active LOW per the datasheet's own
    overbar) tied GND -- permanently enabled, since STEP itself is already the sequencer
    sheet's own gated signal (idle LOW between doses, toggling only during an active
    dose/PRIME/PURGE) and needs no second gate here. ~LOAD (pin 11, active LOW, confirmed
    from the same logic diagram's own input inverter bubble) tied +5V -- inactive; P0-P3
    (parallel data, pins 15/1/10/9) tied GND -- never loaded. Q2/Q3 (pins 6/7), MAX/MIN
    (pin 12) and ~RCO (pin 13) are all no_connect: this counter is used as a mod-4 (only
    its own two LSBs matter for a 2-bit Gray sequence), and the low bits of a synchronous
    binary counter cycle correctly regardless of what the upper bits or the cascade
    outputs do -- a standard property of binary counting, not something specific to this
    part.

    POWER-ON STATE, deliberately left undefined -- unlike every POR-guarded counter on the
    sequencer sheet. A stepper's absolute electrical phase at cold power-up is a don't-care:
    whichever of the 4 Gray states this counter happens to power up in, the very first real
    STEP pulse advances it exactly one state, same as every subsequent one -- at most a
    single half-step (1.8 degrees) of phase uncertainty on the very first pulse after power-on,
    self-correcting immediately and never repeating. This is a different risk category from
    the sequencer sheet's own dose-queue counter, whose undefined power-on count would have
    delivered real, uncommanded doses (that sheet's own "the POR addition" note) -- there is
    no welfare consequence to bound here, so no POR network is spent on it.

    GRAY DECODE -- standard binary-to-Gray, not invented for this sheet: for a 2-bit
    up/down count sequence 00,01,10,11 (or its reverse, 11,10,01,00, when D/U selects
    DOWN), the two-phase-full-step drive sequence (A+/B+, A-/B+, A-/B-, A+/B-, verified by
    hand against the standard 4-state bipolar full-step table) requires exactly ONE phase
    to flip per state transition -- the Gray-code property. G1 (=PHASE_B_DIR) = Q1 directly,
    no gate. G0 (=PHASE_A_DIR) = Q1 XOR Q0 (74HC86, a real installed part, no substitution
    needed). Which physical winding polarity "PHASE_x_DIR=1" corresponds to is arbitrary
    (never fixed against an external reference) and does not need to be: the sequence must
    only be a valid one-bit-at-a-time cycle that reverses correctly when DIR flips, which
    Gray conversion of a reversible binary count guarantees by construction.

    NOT_PHASE_A_DIR/NOT_PHASE_B_DIR (the remaining two spare 74HC86 units) feed
    _place_phase_driver()'s own "leg 2" level-shifter for each phase -- see that function's
    own docstring for why each bridge leg needs its own independent shifter input rather
    than a shared shifter plus a high-voltage inverter.
    """
    ctr_ref = sch.next_ref("U")
    pins = sch.place("74xx", "74LS191", ctr_ref, "74HC191", X_PHASE_COUNTER, Y_PHASE_COUNTER,
                      footprint=FOOTPRINT_SOIC16,
                      extra_props={"Description": "Synchronous 4-bit up/down counter -- "
                                                   "only Q0/Q1 used, as a mod-4 Gray-code "
                                                   "source for the two-phase sequencer"})
    used = {
        "14": "STEP",            # CLK -- single synchronous clock, no gating (see above)
        "5": "DIR",               # D/U -- level-sampled at CLK's own edge
        "4": "GND",               # CTEN, active LOW -- permanently enabled
        "11": "+5V",              # ~LOAD, active LOW -- inactive
        "15": "GND", "1": "GND", "10": "GND", "9": "GND",   # P0-P3, unused parallel data
        "3": "CTR_Q0",            # Q0 -- LSB, XOR input only
        "2": "PHASE_B_DIR",       # Q1 -- IS phase B's direction bit directly
        "8": "GND", "16": "+5V",
    }
    for num, net in used.items():
        px, py = pin_pos(X_PHASE_COUNTER, Y_PHASE_COUNTER, pins[num])
        sch.label(net, px, py)
    for num in ("6", "7", "12", "13"):    # Q2, Q3, MAX/MIN, ~RCO -- unused, mod-4 only
        px, py = pin_pos(X_PHASE_COUNTER, Y_PHASE_COUNTER, pins[num])
        sch.no_connect(px, py)
    ctr_c = decouple(sch, X_PHASE_COUNTER, Y_PHASE_COUNTER)

    xor_ref = sch.next_ref("U")

    def xor_unit(unit, pin_in1, pin_in2, pin_out, net_in1, net_in2, net_out):
        pins = sch.place("74xx", "74HC86", xor_ref, "74HC86",
                          X_PHASE_XOR, Y_PHASE_XOR + (unit - 1) * GATE_DY, unit=unit,
                          footprint=FOOTPRINT_SOIC14)
        for pnum, net in ((pin_in1, net_in1), (pin_in2, net_in2), (pin_out, net_out)):
            px, py = pin_pos(X_PHASE_XOR, Y_PHASE_XOR + (unit - 1) * GATE_DY, pins[pnum])
            sch.label(net, px, py)

    xor_unit(1, "1", "2", "3", "CTR_Q0", "PHASE_B_DIR", "PHASE_A_DIR")
    xor_unit(2, "4", "5", "6", "PHASE_A_DIR", "+5V", "NOT_PHASE_A_DIR")
    xor_unit(3, "9", "10", "8", "PHASE_B_DIR", "+5V", "NOT_PHASE_B_DIR")
    # Unit 4 genuinely unused -- tied off, same convention as every sibling generator's
    # own unused-gate tie-off (inputs to GND, output no_connect).
    pins4 = sch.place("74xx", "74HC86", xor_ref, "74HC86",
                       X_PHASE_XOR, Y_PHASE_XOR + 3 * GATE_DY, unit=4, footprint=FOOTPRINT_SOIC14)
    for pnum in ("12", "13"):
        px, py = pin_pos(X_PHASE_XOR, Y_PHASE_XOR + 3 * GATE_DY, pins4[pnum])
        sch.label("GND", px, py)
    px, py = pin_pos(X_PHASE_XOR, Y_PHASE_XOR + 3 * GATE_DY, pins4["11"])
    sch.no_connect(px, py)
    pwr_y = Y_PHASE_XOR + 4 * GATE_DY
    pwr = sch.place("74xx", "74HC86", xor_ref, "74HC86", X_PHASE_XOR, pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_PHASE_XOR, pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_PHASE_XOR, pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    xor_c = decouple(sch, X_PHASE_XOR, Y_PHASE_XOR)

    refs["phase_counter_u"] = ctr_ref
    refs["phase_counter_decouple_c"] = ctr_c
    refs["phase_xor_u"] = xor_ref
    refs["phase_xor_decouple_c"] = xor_c


# MCP6002, drawn with the LM2904's symbol (the same SOIC-8 pinout: Microchip DS20001733 p.1) unit->pin map, both
# amplifier units of the ONE physical dual op-amp this sheet shares across both phases
# (unit 3 is the shared power pins, placed once by _place_opamp_power(), not per phase).
_OPAMP_PINS = {1: {"out": "1", "inv": "2", "noninv": "3"},
               2: {"out": "7", "inv": "6", "noninv": "5"}}


def _place_phase_driver(sch, refs, ph, x0, y0, coil1_net, coil2_net, opamp_ref, opamp_unit):
    """Stage 2, called once per phase (ph = "A" or "B"): the H-bridge, its VBAT-referenced
    gate level-shifters, and the compensated linear current source in the bridge's own
    low-side return. `coil1_net`/`coil2_net` are this phase's two motor-connector nets
    (fixed by _place_vref_and_connector(), read here only as plain strings).

    THE BRIDGE, AND WHY ITS GATE DRIVE IS LEVEL-SHIFTED TO VBAT RATHER THAN LEFT AT +5V
    LOGIC LEVELS -- worked from the polarity/level analysis the brief demands, not assumed
    from "a MOSFET turns on when its gate is driven". Two half-bridge LEGS per phase
    (leg1 = HS1+LS1 sharing coil1_net, leg2 = HS2+LS2 sharing coil2_net); each leg's own
    P-channel (high side, source=VBAT) and N-channel (low side, source=this phase's common
    return node `PHASE_x_RTN`, NOT true GND -- see the current-source paragraph below for
    why that node sits at 2.4-4.6V, not 0V) must never be on together, and by construction
    here they cannot be: ONE shared gate-drive node per leg feeds BOTH transistors' gates,
    so "leg fed from VBAT" (gate LOW: P-ch on because Vgs<0, N-ch off because Vgs<=0) and
    "leg is the return" (gate HIGH: P-ch off because Vgs=0, N-ch on) are the same two
    states of the same node -- there is no encoding in which both half-legs read "on".

    WHY THE GATE NODE MUST SWING RAIL-TO-RAIL AT VBAT, NOT AT +5V. A P-channel gate driven
    from a 0-5V logic level while its source sits at VBAT (up to 8.4V) gives Vgs=-3.4V in
    its OFF state (gate=5V, source=8.4V) -- inside typical P-channel Vgs(th) territory
    (-2 to -4V is common), an incomplete, tolerance-dependent turn-off, i.e. a real
    shoot-through risk that a code read of "gate driven high" would not reveal. Driving the
    SAME leg's N-channel from 0-5V logic fails independently and for a different reason:
    its source (PHASE_x_RTN) sits at about VBAT - I*Rcoil, 4.5-6.5V, so a 5V gate could not
    turn it on at a full pack. Both
    problems disappear once the gate genuinely swings 0-VBAT: the P-channel OFF state
    becomes Vgs=VBAT-VBAT=0V exactly regardless of VBAT, and its ON state Vgs=-VBAT is
    enormous overdrive for any real threshold.
    STEP 9n, THE N-CHANNEL WITH A 2.7 OHM COIL. Its Vgs is whatever lies between VBAT and
    PHASE_x_RTN. The old 5.6 ohm coil alone made that 3.8V; the 9QX's makes it 1.8V, which is
    inside the IRLZ44N's 1.0-2.0V threshold range. It then works as a source follower: RTN
    drops until Vgs carries the set current, 1.4-2.4V, so the FET stands at most ~0.6V at
    0.68A (0.4 W) and ~1.5V at hold (0.5 W), in a bare TO-220 at 62 C/W. The pass device
    loses that voltage, and has it to spare (hardware/spice/phase_drive.py carries the FET in
    both benches). A LOGIC-LEVEL part is now required here, not just comfortable -- which is why the bridge
    positions use IRLZ44N (rejected in hardware/part-selection.md Sec.6 for the PASS
    MOSFET role specifically because its C_rss=150pF is too high for THAT loop -- a
    disqualifier that does not apply here, since a bridge switch sits outside the linear
    feedback loop and only ever changes state at a step boundary).

    THE LEVEL SHIFTER, one per leg (two per phase, four total on this sheet): an NPN
    (2N3904, already precedented on this project -- gen_juicer_sequencer.py's own ARM
    override, since superseded there but the part stays proven) with its collector pulled
    to VBAT through R_pullup=4.7k and its emitter at GND, inverting: logic HIGH saturates
    the transistor (base current (5-0.7V)/10k=0.43mA against a saturated collector current
    of (8.4-0.2V)/4.7k=1.7mA needs hFE>=4 to saturate -- a 2N3904's hFE floor is >=30, so
    this saturates with better than 7x margin) and pulls the leg-gate node to ~0V; logic
    LOW leaves it off and the pull-up carries the node to VBAT. Each leg's shifter is fed
    directly by that leg's own logic-level direction signal (PHASE_x_DIR for leg1,
    NOT_PHASE_x_DIR for leg2, both from _place_phase_sequencer()) -- TWO independent
    shifters rather than one shifter plus a VBAT-rail inverter, because a plain CMOS
    inverter cannot be built to swing 0-VBAT off a +5V supply, and inventing a second
    high-voltage active stage to save one transistor is not a saving.

    GATE SLEW RATE -- A SPECIFICATION, ANNOTATED HERE AND AGAIN ON-SHEET (NOTE2, corrected
    fix round 1). Each leg's shared gate node reaches its two MOSFETs through its OWN
    series resistor (R_hbg=10k) rather than a shared low-impedance node, both isolating
    the two gates' own Miller dynamics from each other and setting the RC slew time
    deliberately: against the REAL fetched C_iss of both bridge devices (IRF9540N,
    Intl Rectifier/Infineon PD-91437B, 1300pF typ; IRLZ44N, PD-9.1346A, 1700pF typ --
    fix round 1 replaced an earlier generic "a few hundred pF" placeholder with these),
    tau=R*C is 13-17us, giving 10-90% rise times (~2.2*tau) of ~28.6-37.4us -- clearing
    the brief's own t_r>=1us floor by more than an order of magnitude on both real parts,
    not a placeholder one. See NOTE2 for the f2=1/(pi*t_r) consequence this buys.

    WHY THE SHARED GATE NODE IS SAFE WITHOUT A DEAD-TIME CIRCUIT -- fix round 1, after a
    coordinator review traced it further than the original build did. `PHASE_x_RTN` (this
    function's own current-source return node) has EXACTLY THREE NODES in the exported
    netlist -- the pass MOSFET's drain and the two low-side sources, no path to GND or
    VBAT -- so any shared-gate-node overlap current must still traverse the regulating
    pass MOSFET before reaching GND. There is no stiff ground for it to short into, which
    is the mechanism that makes ordinary H-bridge shoot-through dangerous. Simulated (real
    IRF9540N/IRLZ44N parameters, a full DIR reversal, threshold corner chosen to maximise
    overlap): 0.689A peak against a 0.670A baseline, ~3% -- bounded by the current
    setpoint, not by R_ds(on). See NOTE8 for the full argument; this is why no dead-time
    circuit is added.

    THE CURRENT SOURCE -- op-amp + Rfb/Cc + pass MOSFET, IN THE BRIDGE'S LOW-SIDE RETURN
    (PHASE_x_RTN), exactly spec Sec.5.3's compensated topology, unchanged from the block
    diagram in this task's own brief: R_fb=10k from the sense node (pass MOSFET's own
    source, top of R_sense) to the op-amp's inverting input; C_c=1.5nF from the op-amp's
    OUTPUT to that same inverting-input node (NOT across the op-amp's own two inputs --
    see NOTE3 for why that distinction is the entire finding); R_gate=100R from the
    op-amp's output to the pass MOSFET's gate. V_ref (this phase's op-amp non-inverting
    input) is the shared VREF net from _place_vref_and_connector() -- off +5V, never VBAT
    (spec Sec.5.4's own requirement, restated on NOTE3). R_sense=0.33R 1%, matching this
    sheet's own already-verified SPICE testbench (hardware/spice/phase_drive.py)
    exactly, so the schematic and the simulated numbers this sheet quotes describe the
    same circuit rather than two circuits that happen to share a topology diagram.
    """
    x_leg1, x_leg2 = x0, x0 + GRID(2 * 38.1)
    x_hs1, x_hs2, x_ls1, x_ls2 = (x0 + GRID(n * 38.1) for n in (4, 5, 6, 7))
    x_bulk1, x_bulk2 = x0 + GRID(4 * 38.1), x0 + GRID(5 * 38.1)
    x_pass, x_sense, x_fb, x_opamp, x_rgate = (x0 + GRID(n * 38.1) for n in (9, 10, 11, 12, 13))

    dir_net, ndir_net = f"PHASE_{ph}_DIR", f"NOT_PHASE_{ph}_DIR"
    leg1_gate, leg2_gate = f"PHASE_{ph}_LEG1_GATE", f"PHASE_{ph}_LEG2_GATE"
    leg1_base, leg2_base = f"PHASE_{ph}_LEG1_BASE", f"PHASE_{ph}_LEG2_BASE"
    g_hs1, g_hs2 = f"PHASE_{ph}_HS1_G", f"PHASE_{ph}_HS2_G"
    g_ls1, g_ls2 = f"PHASE_{ph}_LS1_G", f"PHASE_{ph}_LS2_G"
    rtn, sense, opout, fb, g_pass = (
        f"PHASE_{ph}_RTN", f"PHASE_{ph}_SENSE", f"PHASE_{ph}_OPOUT", f"PHASE_{ph}_FB",
        f"PHASE_{ph}_PASS_G",
    )

    # --- level shifters ---
    def level_shifter(x_q, in_net, base_net, gate_net):
        q_ref = sch.next_ref("Q")
        pins = sch.place("Transistor_BJT", "Q_NPN_EBC", q_ref, "2N3904", x_q, y0,
                          footprint=FOOTPRINT_TO92,
                          extra_props={"Description": "VBAT-referenced inverting level "
                                                       "shifter -- see _place_phase_driver()"})
        ex, ey = pin_pos(x_q, y0, pins["1"])
        sch.label("GND", ex, ey)
        bx, by = pin_pos(x_q, y0, pins["2"])
        sch.label(base_net, bx, by)
        cx, cy = pin_pos(x_q, y0, pins["3"])
        sch.label(gate_net, cx, cy)
        two_pin(sch, "Device", "R", "R", "10k", x_q, y0 - SAT_DY, in_net, base_net,
                footprint=FOOTPRINT_R)
        two_pin(sch, "Device", "R", "R", "4.7k", x_q, y0 + SAT_DY, "VBAT", gate_net,
                footprint=FOOTPRINT_R)
        return q_ref

    q_leg1 = level_shifter(x_leg1, dir_net, leg1_base, leg1_gate)
    q_leg2 = level_shifter(x_leg2, ndir_net, leg2_base, leg2_gate)

    # --- bridge MOSFETs: P-channel high side, N-channel low side ---
    def bridge_fet(libsym, value, x, gate_net, drain_net, source_net):
        q_ref = sch.next_ref("Q")
        pins = sch.place("Transistor_FET", libsym, q_ref, value, x, y0, footprint=FOOTPRINT_TO220)
        gx, gy = pin_pos(x, y0, pins["1"])
        sch.label(gate_net, gx, gy)
        dx, dy = pin_pos(x, y0, pins["2"])
        sch.label(drain_net, dx, dy)
        sx, sy = pin_pos(x, y0, pins["3"])
        sch.label(source_net, sx, sy)
        return q_ref

    hs1 = bridge_fet("IRF9540N", "IRF9540N", x_hs1, g_hs1, coil1_net, "VBAT")
    hs2 = bridge_fet("IRF9540N", "IRF9540N", x_hs2, g_hs2, coil2_net, "VBAT")
    ls1 = bridge_fet("IRLZ44N", "IRLZ44N", x_ls1, g_ls1, coil1_net, rtn)
    ls2 = bridge_fet("IRLZ44N", "IRLZ44N", x_ls2, g_ls2, coil2_net, rtn)

    # --- gate slew/isolation resistors, one per bridge gate (R_hbg -- see docstring) ---
    two_pin(sch, "Device", "R", "R", "10k", x_hs1, y0 - SAT_DY, leg1_gate, g_hs1, footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "10k", x_ls1, y0 - SAT_DY, leg1_gate, g_ls1, footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "10k", x_hs2, y0 - SAT_DY, leg2_gate, g_hs2, footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "10k", x_ls2, y0 - SAT_DY, leg2_gate, g_ls2, footprint=FOOTPRINT_R)

    # --- local bulk decoupling at VBAT, right at this phase's own bridge -- Step 4's own
    # instruction ("bulk capacitance local to the bridges so the dose current does not
    # travel the length of the board"), same TH-001 25V-rated-case discipline as the power
    # sheet's own VBAT bank.
    two_pin(sch, "Device", "C", "C", "22uF 25V X7R", x_bulk1, y0 + GRID(2 * 20.32), "VBAT", "GND",
            footprint=FOOTPRINT_C_BULK_HV)
    two_pin(sch, "Device", "C", "C", "100nF", x_bulk2, y0 + GRID(2 * 20.32), "VBAT", "GND",
            footprint=FOOTPRINT_C_SMALL)

    # --- the compensated linear current source, in the bridge's low-side return ---
    pass_ref = sch.next_ref("Q")
    pins = sch.place("Transistor_FET", "Q_NMOS_GDS", pass_ref, "IRL510PBF", x_pass, y0,
                      footprint=FOOTPRINT_TO220,
                      extra_props={"Description": "Linear current-source pass MOSFET -- "
                                                   "logic level, so a 5 V op-amp can "
                                                   "drive it (Step 9n; part-selection.md)"})
    gx, gy = pin_pos(x_pass, y0, pins["1"])
    sch.label(g_pass, gx, gy)
    dx, dy = pin_pos(x_pass, y0, pins["2"])
    sch.label(rtn, dx, dy)
    sxp, syp = pin_pos(x_pass, y0, pins["3"])
    sch.label(sense, sxp, syp)

    two_pin(sch, "Device", "R", "R", "0.33R 1%", x_sense, y0, sense, "GND",
            footprint=FOOTPRINT_R_SENSE)
    two_pin(sch, "Device", "R", "R", "10k", x_fb, y0, sense, fb, footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "C", "C", "1.5nF C0G", x_fb, y0 + SAT_DY, opout, fb,
            footprint=FOOTPRINT_C_SMALL)

    op_pins_map = _OPAMP_PINS[opamp_unit]
    op_pins = sch.place("Amplifier_Operational", "LM2904", opamp_ref, "MCP6002",
                         x_opamp, y0, unit=opamp_unit, footprint=FOOTPRINT_SOIC8,
                         extra_props={"Description": "Linear current-source op-amp -- one "
                                                      "dual package, one unit per phase"})
    ox, oy = pin_pos(x_opamp, y0, op_pins[op_pins_map["out"]])
    sch.label(opout, ox, oy)
    ix, iy = pin_pos(x_opamp, y0, op_pins[op_pins_map["inv"]])
    sch.label(fb, ix, iy)
    nx, ny = pin_pos(x_opamp, y0, op_pins[op_pins_map["noninv"]])
    sch.label("VREF", nx, ny)

    # 470R since Step 9n Part 1 fix round 1 (review minor 3): the MCP6002's isolating resistor
    # into the gate, Microchip DS20001733L Sec.4.3 and Fig. 4-4 (100R until then).
    two_pin(sch, "Device", "R", "R", "470R", x_rgate, y0, opout, g_pass, footprint=FOOTPRINT_R)

    refs[f"phase_{ph}_leg1_q"] = q_leg1
    refs[f"phase_{ph}_leg2_q"] = q_leg2
    refs[f"phase_{ph}_hs1_q"] = hs1
    refs[f"phase_{ph}_hs2_q"] = hs2
    refs[f"phase_{ph}_ls1_q"] = ls1
    refs[f"phase_{ph}_ls2_q"] = ls2
    refs[f"phase_{ph}_pass_q"] = pass_ref


def _place_opamp_power(sch, refs, opamp_ref, x, y):
    """MCP6002 unit 3 (VSS pin 4, VDD pin 8) -- the shared package's OWN power pins, placed exactly once (not
    per phase, unlike units 1/2 -- one physical IC, one set of supply pins). V- tied GND
    (single-supply operation: this op-amp's own input common-mode range and output swing
    both include the negative rail, standard for this device class and exactly why it
    -- not a JFET-input part like TL072, whose input stage needs headroom off V- it would
    not have here -- was chosen to sense a node close to GND, hardware/part-selection.md's
    own reasoning extended from sense-node choice to op-amp choice). V+ tied +5V, NEVER
    VBAT (same rule as V_ref itself -- spec Sec.5.4)."""
    pins = sch.place("Amplifier_Operational", "LM2904", opamp_ref, "MCP6002", x, y, unit=3,
                     footprint=FOOTPRINT_SOIC8)
    vminus_x, vminus_y = pin_pos(x, y, pins["4"])
    sch.label("GND", vminus_x, vminus_y)
    vplus_x, vplus_y = pin_pos(x, y, pins["8"])
    sch.label("+5V", vplus_x, vplus_y)
    return decouple(sch, x, y)


def _place_vref_and_connector(sch, refs):
    """Stage 3/4: the shared V_REF divider (off +5V, never VBAT -- spec Sec.5.4) and the
    4-way motor connector, whose pin-to-phase assignment is fixed HERE for the first time
    (hardware/lib/wl-juicer.kicad_sym's own PumpMotor_4W docstring names this sheet as the
    one that does it -- pins are numbered 1-4 by physical position only, with no assignment
    baked into the symbol).

    STEP 9n, THE 1.0 A FALLBACK. Boxer rates the motor at 1.0 A and asks for a limiter there
    (D9032.003 p.2). If the pump stalls at 0.68A, fit 698R for the divider's bottom 470R: VREF
    0.326V, 0.99A, hold 0.41A. Nothing else changes: the op-amp keeps 1.5V of headroom. What
    it costs is heat: 5.3W per pass device with VREF stuck at full at 8.4V, which needs the air
    beside the heatsinks under 34 C instead of 50. And it buys little on a flat pack with the
    worst coil, where the current never gets there between reversals. The crystal's land takes
    any HC-49 part, but a SLOWER clock is not free: above 300 ms a revolution the published
    T_fault and the configuration frame's tail no longer hold.

    V_REF ARITHMETIC, matching this sheet's own SPICE testbench exactly (not a separate,
    unreconciled number): I_set*R_sense = 0.67A * 0.33R = 0.2211V. R_top=10k/R_bot=470R off
    +5V gives 5V*470/(10000+470) = 0.2244V -> I=0.680A, 1.5% high of the 0.67A target --
    accepted rather than hand-picking an odd-value resistor for exact match, because spec
    Sec.5.4 already states the current setpoint's own tolerance is not welfare-critical
    (dose volume is geometric, set by encoder-confirmed revolutions -- a current offset
    this small moves torque margin, not delivered volume) and because both resistors are
    then real, standard, easily-stocked E24 values. A 100nF bypass at the VREF node damps
    any +5V-rail noise from coupling into I_set, shared across both phases' op-amp inputs
    since both current sources want the identical setpoint.

    MOTOR CONNECTOR PIN ASSIGNMENT, stated once so nothing downstream (chassis wiring,
    bring-up) has to guess it: pin 1 = Phase A terminal 1, pin 2 = Phase A terminal 2,
    pin 3 = Phase B terminal 1, pin 4 = Phase B terminal 2 -- physical position order,
    matching the symbol's own "named by physical position only" convention. Which winding
    is "Phase A" vs "Phase B" and which lead is "terminal 1" vs "2" is arbitrary (per
    _place_phase_sequencer()'s own Gray-decode note) and is fixed by nothing more
    consequential than this ordering. STEP 9n, Boxer's leads (D9032.003 p.2, 26 AWG, 300 mm):
    Phase 1 is Black and Green, Phase 2 is Red and Blue, so 1 = Black, 2 = Green, 3 = Red, 4 =
    Blue. Whether that turns the head the way the inlet and outlet need (anti-clockwise from the
    front, inlet right, p.4) is for the first board to show; if not, swap 3 and 4.
    """
    two_pin(sch, "Device", "R", "R", "10k", X_VREF, Y_VREF, "+5V", "VREF", footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "470R", X_VREF, Y_VREF + SAT_DY, "VREF", "GND",
            footprint=FOOTPRINT_R)
    # STEP 9e: 470nF (was 100nF). With the HOLD switch on VREF, this cap and
    # 10k || 470R set how fast VREF recovers when a dose starts: tau ~ 211us
    # (_place_hold_switch()).
    two_pin(sch, "Device", "C", "C", "470nF X7R", X_VREF + SAT_DX, Y_VREF, "VREF", "GND",
            footprint=FOOTPRINT_C_SMALL)

    conn_ref = sch.next_ref("J")
    pins = sch.place("wl-juicer", "PumpMotor_4W", conn_ref, "PumpMotor_4W",
                      X_MOTOR_CONN, Y_MOTOR_CONN, footprint=FOOTPRINT_MOTOR_CONN,
                      extra_props={"Description": "4-way keyed motor connector -- "
                                                   "Boxer 9QX motor: 1 Black, 2 Green, "
                                                   "3 Red, 4 Blue (D9032.003 p.2)"})
    conn_map = {"1": "PHASE_A_1", "2": "PHASE_A_2", "3": "PHASE_B_1", "4": "PHASE_B_2"}
    for num, net in conn_map.items():
        px, py = pin_pos(X_MOTOR_CONN, Y_MOTOR_CONN, pins[num])
        sch.label(net, px, py)

    refs["motor_conn_j"] = conn_ref


def _place_hold_switch(sch, refs):
    """STEP 9e: the 50 % hold. Placed at the END of build() so every earlier reference on
    this sheet keeps its number.

    HOLD (sequencer sheet, ~Q of the guard 74HC123's unit 1) is LOW while steps come and
    for about 80-92 ms typ at 25 C with the BAT54 (87.5-99.6 ms without it) after the last one (the '123's ~12 ms retrigger time), then HIGH. HIGH turns Q_h on and puts R_h (470R) in
    parallel with the VREF divider's bottom 470R, halving VREF.

    - R_h 470R 1 %, VREF -> VREF_HOLD; Q_h 2N7002 (Diodes 2N7002-7-F, DS11303 Rev 33-2;
      SOT-23 G=1, S=2, D=3, matching the stock Q_NMOS_GSD symbol), D = VREF_HOLD, S = GND,
      G = HOLD_G.
    - Slow turn-on: R_g 1M from HOLD to HOLD_G, C_g 100nF and R_pd 10M from HOLD_G to GND.
      Thevenin ~4.45 V, tau ~91 ms; the gate reaches VGS(th) 1.0-2.5 V at ~23-75 ms, so
      VREF ramps down over tens of ms instead of stepping.
    - Fast turn-off: D_off 1N4148W (DS30086 Rev 32-2; A = HOLD_G, K = HOLD_OFF) and R_off
      1k to HOLD. When HOLD falls the gate discharges through them (tau 100 us, ~3.8 mA peak
      into the HC output) and passes 1.0 V at ~230 us; VREF then recovers with
      tau = (10k || 470R) x 470nF ~ 211 us. ngspice: see hardware/spice/hold_ramp.cir.

    Levels: full VREF = 5 x 470/10470 = 0.2244 V (0.680 A over 0.33 ohm). Hold: R84 ||
    (470 + RDS(on) <= 7.5 ohm) gives 0.1148-0.1157 V (0.348-0.351 A, 51 %).

    Also here: HS1, HS2, one heatsink per pass device (NOTE4).
    """
    x, y = X_VREF, Y_VREF + 2 * SAT_DY
    r_h = two_pin(sch, "Device", "R", "R", "470R 1%", x, y, "VREF", "VREF_HOLD",
                  footprint=FOOTPRINT_R)
    q_ref = sch.next_ref("Q")
    # Placed as its stock parent Q_NMOS_GSD: kicad_sch.py's extract_symbol() refuses to
    # flatten Transistor_FET:2N7002 (it overrides ki_fp_filters, which the parent does not
    # define). Same G=1, S=2, D=3 pinout; the Value carries the part.
    q_pins = sch.place("Transistor_FET", "Q_NMOS_GSD", q_ref, "2N7002-7-F", x + SAT_DX, y,
                       footprint=FOOTPRINT_SOT23)
    for num, net in (("1", "HOLD_G"), ("2", "GND"), ("3", "VREF_HOLD")):   # G, S, D
        px, py = pin_pos(x + SAT_DX, y, q_pins[num])
        sch.label(net, px, py)
    y2 = y + SAT_DY
    r_g = two_pin(sch, "Device", "R", "R", "1M", x, y2, "HOLD", "HOLD_G", footprint=FOOTPRINT_R)
    c_g = two_pin(sch, "Device", "C", "C", "100nF X7R", x + SAT_DX, y2, "HOLD_G", "GND",
                  footprint=FOOTPRINT_C_SMALL)
    r_pd = two_pin(sch, "Device", "R", "R", "10M", x + 2 * SAT_DX, y2, "HOLD_G", "GND",
                   footprint=FOOTPRINT_R)
    y3 = y + 2 * SAT_DY
    d_ref = sch.next_ref("D")
    d_pins = sch.place("Diode", "1N4148W", d_ref, "1N4148W", x, y3, footprint=FOOTPRINT_SOD123)
    for num, net in (("1", "HOLD_OFF"), ("2", "HOLD_G")):                 # K, A
        px, py = pin_pos(x, y3, d_pins[num])
        sch.label(net, px, py)
    r_off = two_pin(sch, "Device", "R", "R", "1k", x + SAT_DX, y3, "HOLD_OFF", "HOLD",
                    footprint=FOOTPRINT_R)
    hs = []
    for i, ph in enumerate(("A", "B")):
        hs_ref = sch.next_ref("HS")
        # Heatsink_Pad, not the pinless Heatsink: the stock footprint has a pad "1" (its two
        # solder pins), and kicad_sch.py places only symbols with pins. The pad is marked
        # no-connect: the heatsink floats, insulated from the drain tab by the Sil-Pad.
        hs_x = x + (2 + i) * SAT_DX
        hs_pins = sch.place("Mechanical", "Heatsink_Pad", hs_ref, "531102B02500G", hs_x, y3,
                            footprint=FOOTPRINT_HEATSINK,
                            extra_props={"Description": f"Boyd 531102B02500G, 10.4 C/W, for "
                                                        f"phase {ph}'s pass device; Sil-Pad "
                                                        "900S + insulating shoulder washer "
                                                        "(tab = drain)"})
        px, py = pin_pos(hs_x, y3, hs_pins["1"])
        sch.no_connect(px, py)
        hs.append(hs_ref)
    refs["hold"] = {"r_h": r_h, "q_h": q_ref, "r_g": r_g, "c_g": c_g, "r_pd": r_pd,
                    "d_off": d_ref, "r_off": r_off}
    refs["heatsinks"] = hs


MOTOR_CUT_Q, MOTOR_CUT_R = f"Q{LATE_REF_BASE + 3}", f"R{LATE_REF_BASE + 23}"


def _place_motor_cut(sch, refs):
    """STEP 9t fix round 5: the supervisor's motor cut-off (approved by the owner 2026-12-24).

    Q203 (Alpha & Omega AO3400A, Rev 3.1; SOT-23 G=1, S=2, D=3) from VREF to GND, its gate on
    MOTOR_CUT_MCU (U56's PB5, pad 44, 3.3 V, direct), R223 100k from the gate to GND.

    WHY. PRIME and PURGE step the motor without ARM, so ARM_SW cannot stop them, and a node stuck in
    their gates runs the pump with only the power switch to stop it (design-review BL-46, R4-5). VREF
    sets both phases' current; at 0 V both pass devices close, the motor has no torque and STEP moves
    nothing. It adds no way to make a step: the supervisor still reaches neither STEP nor DIR.

    OFF UNLESS DRIVEN. PB5 is analog, no pull, at reset and in the boot loader (absent from AN2606
    Rev 71 Table 106, ruling F-R18), and undriven in an MCU without power: R223 then holds the gate,
    and PRIME, PURGE and doses work as without Q203. So it cannot help if the MCU itself has failed.

    IN HEALTH (hardware/spice/motor_cut.py, tests/test_spice_motor_cut.py): the hot drain leakage, the
    capacitance and what an undriven 110 mm gate track picks up each move VREF by less than its own
    resistors' tolerance does. Dose size is counted in steps; VREF sets torque only.

    PLACEMENT: both inside the motor corner, on the GND that VREF refers to; Q203's drain by R85.1;
    R223 AT Q203's gate, so an open gate track leaves the cut-off off. Placed last, by name from the
    late block, so no reference moves.
    """
    x, y = X_VREF + 3 * SAT_DX, Y_VREF + 2 * SAT_DY
    pins = sch.place("Transistor_FET", "Q_NMOS_GSD", MOTOR_CUT_Q, "AO3400A", x, y,
                     footprint=FOOTPRINT_SOT23)
    for num, net in (("1", "MOTOR_CUT_MCU"), ("2", "GND"), ("3", "VREF")):       # G, S, D
        sch.label(net, *pin_pos(x, y, pins[num]))
    xr = x + SAT_DX
    pins = sch.place("Device", "R", MOTOR_CUT_R, "100k", xr, y, footprint=FOOTPRINT_R)
    for num, net in (("1", "MOTOR_CUT_MCU"), ("2", "GND")):
        sch.label(net, *pin_pos(xr, y, pins[num]))
    note_block(sch, [
        "MOTOR CUT-OFF (Step 9t fix round 5). MOTOR_CUT_MCU HIGH shorts VREF to GND: no phase current.",
        f"PLACEMENT RULE: {MOTOR_CUT_R} sits AT {MOTOR_CUT_Q}'s gate, so an open gate track leaves the cut-off off;",
        f"both inside the motor corner; {MOTOR_CUT_Q}'s drain close to R85, no long VREF branch.",
    ], xr + SAT_DX, y)
    refs["motor_cut"] = {"q": MOTOR_CUT_Q, "r": MOTOR_CUT_R}


def _place_annotations(sch):
    """Stage 5: on-sheet documentation -- the brief's own explicit demand ("Annotate the
    derivation on the sheet", repeated for the slew rate, the R_fb finding, the dissipation
    numbers, and the linear-vs-chopper rationale verbatim). Every number quoted here is
    reconciled against this task's own SPICE re-run (hardware/spice/phase_drive.py,
    hardware/part-selection.md Sec.18.2) and against the actually-placed component values
    above, not carried over from the spec unchecked.
    """
    note_block(sch, [
        "DRIVE SHEET (Task 8): two MOSFET H-bridges (P-channel high side / N-channel low",
        "side), changing state only at 675 Hz step boundaries. THIS SHEET CONTAINS NO",
        "SWITCHING REGULATOR -- current magnitude per phase is a linear regulator",
        "(op-amp + sense resistor + pass MOSFET) in the bridge's own low-side return,",
        "never a chopper. See NOTE5 for why, verbatim from this task's own brief.",
        "",
        "CONTRACT_NETS produced: NONE -- this sheet is a pure consumer of Tasks 5/7's own",
        "nets (confirmed by self_check() against the rendered output below, not merely",
        "asserted in this text). Consumed: STEP, DIR, HOLD (Task 7); VBAT, +5V, GND (Task 5); MOTOR_CUT_MCU.",
        "",
        "House idiom, identical to every sibling sheet: a global label at every pin's own",
        "exact coordinate; two pins share a net iff their labels match; no wires drawn.",
    ], X_NOTE, Y_NOTE1)

    note_block(sch, [
        "GATE SLEW RATE -- A SPECIFICATION, NOT A PREFERENCE (this task's own brief,",
        "verbatim). Trapezoidal-envelope corner f2 = 1/(pi*t_r), above which amplitude",
        "falls at -40dB/decade instead of -20:",
        "",
        "    t_r        f2          at 30 MHz",
        "    10 ns      31.8 MHz    still on the -20 dB/dec slope",
        "    1 us       318 kHz     ~39 dB further down",
        "",
        "This sheet's own R_hbg=10k series resistor into EVERY bridge gate (four legs,",
        "_place_phase_driver()) is checked against BOTH real bridge devices' own",
        "datasheet C_iss -- fix round 1, replacing an earlier generic 'a few hundred pF'",
        "placeholder with the real fetched figures, fetched directly (not from either",
        "part's own name or a distributor summary):",
        "  IRF9540N (Intl Rectifier/Infineon PD-91437B): Ciss=1300pF typ ->",
        "    tau=13us, t_r(10-90%)~28.6us.",
        "  IRLZ44N (Intl Rectifier PD-9.1346A): Ciss=1700pF typ -> tau=17us,",
        "    t_r~37.4us.",
        "Both clear the 1us floor by more than an order of magnitude. A 1us transition",
        "inside a 1.48ms step period costs under 0.1% of it, and a linear drive pays NO",
        "efficiency penalty for a slow edge. The next person to touch this sheet will",
        "otherwise 'fix' the slow gate drive -- do not.",
    ], X_NOTE, Y_NOTE2)

    note_block(sch, [
        "WHY R_fb IS LOAD-BEARING, NOT DECORATION (spec Sec.5.3). Without R_fb the",
        "op-amp's inverting input sits DIRECTLY on the",
        "sense node -- a low-impedance point held stiff by the pass MOSFET's own source-",
        "follower action, with no summing junction for a compensation cap to act against.",
        "SPICE confirms: a capacitor placed straight across the op-amp's own two inputs",
        "changes the phase margin by LESS THAN A DEGREE at any value from 100pF to 10nF.",
        "Anyone who omits R_fb and reaches for that topology will conclude the simulator",
        "is broken.",
        "",
        "The real fix, as placed on this sheet: R_fb=10k from the sense node to the",
        "inverting input (a genuine impedance, giving C_c something to integrate",
        "against); C_c=1.5nF from the op-amp's OUTPUT to that same inverting-input node",
        "(a dominant-pole compensator, not a plain input-referred cap); R_gate=100R",
        "isolating the op-amp's output from the pass MOSFET's own C_iss. R_gate was swept",
        "10-470R in spec Sec.5.3 and moves the margin under a degree -- the lag is C_gd",
        "Miller feedthrough via the coil's own AC impedance, not the gate network; 100R",
        "stands.",
        "",
        "STEP 9n, AGAINST THE BOXER 9QX'S MOTOR (2.7 ohm, 4.3 mH) AND THE IRL510:",
        "hardware/spice/phase_drive.py. 3.7-4.2 kHz and 66-81 deg over the coil's",
        "tolerance (+-10 % R, +-20 % L) at 6.4 and 8.4 V; -75 deg with no C_c, which",
        "confirms the check can fail. 470pF with this FET would leave about 40 deg.",
        "",
        "CURRENT IN A DOSE (same file, full-step drive, each phase reversing every second",
        "step): 81 % of the set current on average at 6.4 V, 90 % at 8.4 V; 75 % with the",
        "slowest coil and the flattest pack. At 1 kHz that last figure was 49 %, which is",
        "why the step clock is 675 Hz. Peak 1.0-1.2 A for a few hundred us after each",
        "reversal while C_c unwinds. The motor allows 1.0 A continuous.",
    ], X_NOTE, Y_NOTE3)

    note_block(sch, [
        "DISSIPATION BUDGET -- Boxer 9QX motor (1.0A rated, 2.7ohm, 4.3mH; D9032.003 p.2).",
        "The drive holds 50 % between doses, so the pass devices dissipate CONTINUOUSLY:",
        "",
        "    Rail            VBAT 6.4-8.4V, direct, no regulator",
        "    Run current     VREF 0.2244V / 0.33ohm = 0.680A per phase",
        "    Hold current    VREF 0.115V (HOLD switch) = 0.348A per phase",
        "    Pass device     hold: 0.348A x (8.4V - 0.348A x 3.15ohm) = 2.5 W, continuous",
        "                    in a dose: 2.7 W at 8.4 V (simulated)",
        "                    stuck at full (HOLD lost): 0.68A x (8.4V - 0.68A x 3.15ohm)",
        "                    = 4.3 W, continuous -- THE SIZING CASE",
        "                    (3.15ohm = coil 2.7 + sense 0.33 + bridge 0.12)",
        "    Motor I2R       2 x (0.348A)^2 x 2.7ohm = 0.65 W at hold; 2.5 W at run",
        "",
        "HEATSINK, ONE PER PASS DEVICE (HS1/HS2): Boyd 531102B02500G, 10.4 C/W natural",
        "convection; Bergquist Sil-Pad 900S (3.41 C/W, TO-220, 25 psi; Henkel TDS TSP",
        "1600S) and an insulating shoulder washer: the IRL510's tab is its drain",
        "(PHASE_x_RTN), so the heatsink must float. IRL510 RthJC 3.5 C/W (Vishay 91297).",
        "    Tj = Ta_inside + 4.3W x (3.5 + 3.41 + 10.4) = Ta_inside + 74 K",
        "A 125 C design limit (TJ max 175 C) allows Ta_inside <= 51 C. THE MOTOR'S OWN LIMIT",
        "IS LOWER: 50 C ambient. So the inside of the box must stay at or under 50 C, at the",
        "motor (ruling R-L81). The sealed box's rise is NOT KNOWN: spec Sec.12 measures it.",
        "Do not mount the devices on the enclosure wall: the circuit floats from it.",
    ], X_NOTE, Y_NOTE4)

    note_block(sch, [
        "WHY THIS IS LINEAR AT ALL -- verbatim, per this task's own brief:",
        "",
        '"Linear drive is normally the wrong choice and here it is the right one,',
        'because the duty cycle is ~7-14%. A TMC2209-class chopper is EUR 5 and smaller,',
        'but it is a switching regulator bolted to two inductors 1.5 m from a',
        'Neuropixels headstage, chopping at 20-50 kHz with harmonics into VHF. The',
        'recording spans Neuropixels, Intan, EEG and ECoG. Not creating that noise beats',
        'containing it. Do not "optimise" this to a chopper."',
    ], X_NOTE, Y_NOTE5)

    note_block(sch, [
        "TH-002 KEEP-OUT (a layout constraint, not enforceable from a schematic -- recorded",
        "here for whoever lays out the board): NO FERRITE BEAD WITHIN 10mm OF THE PASS",
        "DEVICES. They dissipate up to 4.3W each, continuously; ferrite permeability falls 30-50%",
        "when hot, so a filter placed there stops filtering exactly when current is",
        "flowing. This sheet places no ferrite anywhere near them by construction.",
        "",
        "LOCAL BULK DECOUPLING (Step 4): 22uF/25V X7R + 100nF placed at each phase's own",
        "bridge VBAT feed, so the dose current's own edges are supplied locally rather",
        "than travelling the length of the board to the power sheet's own VBAT bank.",
    ], X_NOTE, Y_NOTE6)

    note_block(sch, [
        "PART SUBSTITUTIONS -- no installed KiCad symbol for the exact class, named",
        "plainly rather than smoothed over:",
        "  74HC191 -> 74xx:74LS191 root symbol, Value-overridden (no 74HC191 entry in",
        "             this machine's installed library, confirmed by grep; SN74HC191 is",
        "             a real, orderable TI part).",
        "  IRL510PBF -> Transistor_FET:Q_NMOS_GDS root symbol, Value-overridden (no",
        "             dedicated IRL510 entry; IRF9540N and IRLZ44N below both ARE real,",
        "             dedicated, extends-free symbols -- checked directly, no",
        "             substitution needed for either).",
        "",
        "REAL-DATASHEET VERIFICATION THIS TASK (CLAUDE.md's own rule, extended to",
        "vendors, same discipline Task 7 applied to TI's CD4060B):",
        "  - Vishay IRL510PBF (91297 Rev.C, Step 9n): Fig.3 for the gate voltage, Fig.5 for",
        "    the capacitances at the real V_DS.",
        "  - TI SN74LS191 (SDLS072): CLK/D-U/CTEN/~LOAD polarity confirmed from the",
        "    datasheet's own logic and timing diagrams -- NOT assumed from the more",
        "    common 74193 family's own (different!) dual-clock behaviour.",
        "  - MCP6002 (DS20001733, Step 9n): rail-to-rail in and out, 1 MHz. The LM2904 it",
        "    replaces stops at 3.3-3.5 V on a 5 V supply, under the gate voltage the old",
        "    IRF510 needed: that drive could not have reached its set current.",
    ], X_NOTE, Y_NOTE7)

    note_block(sch, [
        "FIX ROUND 1 -- WHY THERE IS NO DEAD-TIME CIRCUIT ON THE SHARED-GATE-NODE BRIDGE",
        "LEGS. READ THIS BEFORE ADDING ONE. Each leg's P-channel and N-channel gates share",
        "one slewing node (_place_phase_driver()), which looks like a classic shoot-",
        "through hazard at first glance -- it is not, and the reason is a real topology",
        "property, not an assumption.",
        "",
        "PHASE_A_RTN / PHASE_B_RTN (the bridge's own low-side common return) has EXACTLY",
        "THREE NODES in the exported netlist: the pass MOSFET's drain and the two low-",
        "side sources -- no path to GND, no path to VBAT. Every current a shared-gate-",
        "node overlap could drive from VBAT through a leg's P-channel and N-channel must",
        "still traverse the regulating PASS MOSFET before reaching GND. There is no stiff",
        "ground for an overlap to short into -- the mechanism that makes ordinary H-bridge",
        "shoot-through dangerous does not exist on this sheet. Cross-conduction here is",
        "therefore bounded BY THE CURRENT SETPOINT, not by R_ds(on).",
        "",
        "SIMULATED, not merely argued: a full DIR reversal with both legs recommutating,",
        "real IRF9540N/IRLZ44N parameters, at a threshold corner chosen ALGEBRAICALLY TO",
        "MAXIMISE overlap -- peak current 0.689A against a 0.670A baseline, a ~3% bump.",
        "At nominal thresholds the loop current dips rather than spikes.",
        "",
        "THIS is why no dead-time circuit is added: this topology already forecloses the",
        "failure dead-time circuits exist to prevent. A future reader who sees slow,",
        "shared-node gate edges and reaches for dead-time logic to fix a 'shoot-through",
        "hazard' would be solving a problem this sheet does not have -- do not add one.",
        "Task 16 bench item: confirm with a current probe on VBAT during a real DIR",
        "reversal -- this is a topology/simulation argument, not a bench measurement,",
        "same honesty class as every other unmeasured margin this project flags rather",
        "than hides.",
    ], X_NOTE, Y_NOTE8)


def build() -> tuple[Sch, dict]:
    """Returns (sch, refs) -- same convention every sibling generator's own build() uses.

    This is the project's FOURTH real sheet (power, interface, sequencer already
    committed) -- ref_start is seeded from all three via merge_max_refs(), the same
    extension gen_juicer_sequencer.py's own build() used for its two already-committed
    siblings (kicad_sch.py's own merge_max_refs() docstring: "a prefix used by only SOME
    siblings behaves as if the others used it zero times").
    """
    juicer_text = JUICER_ROOT_SCH.read_text()
    juicer_root_uuid = find_root_uuid(juicer_text)
    instance_path = find_sheet_instance_path(juicer_text, juicer_root_uuid, DRIVE_SHEETFILE)
    ref_start = merge_max_refs(
        find_max_refs(POWER_SCH.read_text()),
        find_max_refs(INTERFACE_SCH.read_text(), RETIRED_REFS["interface"]),
        find_max_refs(SEQUENCER_SCH.read_text()),
    )

    sch = Sch(project="juicer", instance_path_prefix=instance_path, ref_start=ref_start)
    refs: dict = {}

    _place_phase_sequencer(sch, refs)

    opamp_ref = sch.next_ref("U")
    _place_phase_driver(sch, refs, "A", X_PHASE_ORIGIN, Y_ROW1,
                         "PHASE_A_1", "PHASE_A_2", opamp_ref, 1)
    _place_phase_driver(sch, refs, "B", X_PHASE_ORIGIN, Y_ROW2,
                         "PHASE_B_1", "PHASE_B_2", opamp_ref, 2)
    _place_opamp_power(sch, refs, opamp_ref,
                        X_PHASE_ORIGIN + GRID(12 * 38.1), Y_ROW1 + GRID(2 * 20.32))
    refs["opamp_u"] = opamp_ref

    _place_vref_and_connector(sch, refs)
    _place_hold_switch(sch, refs)        # Step 9e -- last, so no earlier ref moves
    _place_motor_cut(sch, refs)          # Step 9t fix round 5 -- late references, by name
    _place_annotations(sch)

    lock_unit_footprints(sch)       # Task 11: every unit carries its footprint
    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """Confirms every CONTRACT_NETS entry (produced -- empty on this sheet) AND every
    CONSUMES entry (the real contract this sheet has to keep, per the brief's own
    instruction: "Declare the consumed set and assert it") actually appears as a genuine
    `(global_label "...")` in the RENDERED output, before main() writes it to disk --
    same purpose and pattern as every sibling generator's own self_check(), extended to
    also cover a sheet whose own produced set is empty."""
    present = set(_GLOBAL_LABEL_RE.findall(rendered))
    missing_produced = CONTRACT_NETS - present
    assert not missing_produced, (
        f"CONTRACT_NETS declares {sorted(missing_produced)} but no (global_label \"...\") "
        f"with that exact text appears anywhere in the rendered output"
    )
    missing_consumed = CONSUMES - present
    assert not missing_consumed, (
        f"CONSUMES declares {sorted(missing_consumed)} but no (global_label \"...\") with "
        f"that exact text appears anywhere in the rendered output -- this sheet claims to "
        f"consume a net it never actually wires to anything"
    )


def main():
    sch, refs = build()
    rendered = sch.render(paper="A2")
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "drive.kicad_sch"
    sch_path.write_text(rendered)
    write_project(OUT.parent / "juicer.kicad_pro")
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS produced ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    print(f"CONSUMES ({len(CONSUMES)}): {sorted(CONSUMES)}")
    return refs


if __name__ == "__main__":
    main()
