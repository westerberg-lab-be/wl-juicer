"""Generator for hardware/juicer/sheets/sensors.kicad_sch -- Task 9, the last schematic
sheet: sensors and supervisor. (.superpowers/sdd/2026-09-12-wl-juicer/task-9-brief.md,
superseded on contract-net shape by the task-9 assignment itself -- see "CONTRACT SHAPE"
below.)

Same house idiom as every sibling generator (gen_juicer_power.py / _interface.py /
_sequencer.py / _drive.py, all read first): every component pin gets a global label at its
own exact schematic coordinate; two pins share a net iff their labels share text; no wires.

THE PROPERTY THIS SHEET MUST NOT BREAK -- verified from the netlist on Task 7's sheet, and
restated here rather than re-derived: the supervisor MCU can only ever INHIBIT a dose. It has
no path to generate one. This sheet places the MCU and gives it exactly the pins enumerated
below; `STEP`, `DIR` and `WITNESS_OUT` never appear as label text anywhere in this file, and
self_check() below treats that as a hard assertion, not a hope.

CONTRACT SHAPE, per the task-9 assignment (which corrects task-9-brief.md's own stale
Step-6 snippet -- that snippet predates Task 7's real build and still says "ARM" where
Task 7's own CONTRACT_NETS says "ARM_SW", and omits QUEUE_OVERFLOW_CLR_N/PRESET_CLK/
PRESET_DATA/PRESET_LOAD entirely). Confirmed against gen_juicer_sequencer.py's own
CONTRACT_NETS directly, not against the brief file:
  Produces: DOSE_PULSE, CFG_PULSE, ARM_SW, QUIET_SW, QUEUE_OVERFLOW_CLR_N.
  Consumes: +5V_ABD, +3V3, DOSE_ACTIVE, VBAT_SENSE, QUEUE_OVERFLOW, PRESET_CLK, PRESET_DATA,
            PRESET_LOAD, +5V, GND.
`ARM` itself is Task 7's own AND-gate output (`ARM = ARM_SW AND NOT PRIME AND NOT PURGE`)
and never appears on this sheet at all -- this sheet drives the request, not the gate.

THE VOLTAGE-DOMAIN FINDING THIS TASK MADE, NOT ASSUMED -- the reason this sheet is bigger
than "an MCU and some connectors". The brief specifies "STM32G0 or RP2040, 3.3V"; every
sibling sheet's logic (74HC-family, per gen_juicer_sequencer.py's own CONTRACT_NETS
comments) runs at +5V. Two real datasheets, fetched this task (see the verification index
in _place_annotations()), turn that into a concrete, checkable problem rather than a vague
worry:
  - SONOTEC's own ABD05 sheet (Rev 4.7L, 2024-01-30, re-fetched and read directly rather
    than trusted from part-selection.md's paraphrase): ABD-OUT is "5V logic, TTL, push-
    pull" -- a real driver, not open-drain, with no output-voltage number given beyond its
    +-5mA current rating. A 3.3V input pin reading a 0-5V swing risks exceeding its own
    absolute-max rating on every part in this family unless the pin is confirmed 5V-
    tolerant, which this task could not confirm for either candidate MCU family within this
    session's reach (see _place_annotations() NOTE7) -- so this sheet does not gamble on
    it, and divides instead.
  - Same Sky's NEMA11-AMT112S combo datasheet (page 2, "AMT112S ENCODER ELECTRICAL",
    fetched directly): "channels CMOS voltage: A, B, Z", VDD 4.5-5.5V, output high >=VDD-
    0.1V -- the encoder is ALSO a 5V CMOS push-pull source. part-selection.md Sec.4 flagged
    this half of the datasheet as Task 9's own to read; this is that reading.
  - The REVERSE direction is just as real: every signal THIS sheet's MCU drives into
    Task 7's 74HC-family logic (ARM_SW, QUIET_SW, QUEUE_OVERFLOW_CLR_N, PRESET_CLK,
    PRESET_LOAD) and into Task 6's 74HC157 witness mux (DOSE_PULSE, CFG_PULSE) must clear
    standard 74HC V_IH(min)=0.7*VCC=3.5V at VCC=5V. A 3.3V CMOS push-pull HIGH (~2.9-3.3V
    typical guaranteed V_OH) does not reliably clear that bar -- textbook 3.3V-into-5V-HC
    incompatibility, invisible to `kicad-cli sch erc` (which checks pin-type compatibility,
    never voltage compatibility) and invisible to a netlist diff, exactly the CLAUDE.md
    failure class this project keeps finding by opening real documents instead of trusting
    a part's reputation.

  FIX ROUND 2 UPDATE: this session confirmed, from ST's own DS12991 Rev 3 (April 2020, via
  mirror -- st.com itself remains unreachable from every session that has tried, this one
  included) rather than Rev 1's blank/unpopulated field, that the specific MCU pins
  down_shift() and ABD_IN both use ARE marked "FT" (5V-tolerant) in Table 12. Every
  divider stays anyway -- see down_shift()'s own docstring for why 5V-tolerance does not
  retire a resistive divider on this particular board.

  THE FIX, both directions, reusing precedented building blocks rather than inventing new
  ones:
  - 5V source into the MCU (ABD_OUT, ENCODER A/B, PRESET_DATA, DOSE_ACTIVE, QUEUE_OVERFLOW):
    a plain resistive divider (down_shift(), 33k/47k as of FIX ROUND 1 -- was 33k/56k) --
    no cap, so quadrature edge timing is untouched; see that function's own docstring for
    the arithmetic and the margin at both ends of THIS BOARD's own real +5V/+5V_ABD range
    (traced to Task 5's LDOs), not the encoder's own generic 4.5-5.5V acceptable-supply
    range, which is a different (and looser) ceiling than what this board can ever
    actually present.
  - MCU output into 5V logic (ARM_SW, QUIET_SW, QUEUE_OVERFLOW_CLR_N, PRESET_CLK,
    PRESET_LOAD, DOSE_PULSE, CFG_PULSE): two SN74HCT04 hex inverters (TI SDLS/CMOS-input,
    TTL-compatible V_IH -- the exact same real part (SN74HCT14D) Task 7's own shared
    Schmitt package already substitutes onto a 74HC14 root symbol, so this sheet is
    extending a technique this project already trusted, not introducing a new one). Placed
    directly by its own real name -- `74HCT04` exists in this machine's installed 74xx
    library, no substitution needed (confirmed by extract_symbol(), unlike 74HC14/HCT14).
    See up_shift_inverting()/up_shift_noninverting() for why some of the seven need one
    inverter stage and some need two: each signal's OWN required idle state when the MCU is
    absent/hung/in reset drives that choice, not a preference.
  - ABD_IN is the one MCU-driven signal into the 5V domain that is NOT run through a
    shifter -- see _place_abd05()'s own docstring for the worked V_IH margin (ABD-IN's
    real rated H = 3.0-5.5V, confirmed from the same fetched sheet) that makes a direct
    connection defensible rather than assumed.

FIVE STAGES (SIX UNTIL TASK 9c, WHICH MOVED THE ROTOR ENCODER OFF THIS SHEET -- the
supervisor no longer reads it, and the witness generator that does now lives on
sequencer.kicad_sch; see gen_juicer_sequencer.py's own _place_witness(). The stage
numbers below keep their original values so a diff against the Task 9 build stays
legible; stage 1 no longer exists):
  2. ABD05 SLOT (_place_abd05): ABD05_Pigtail_5W connector (Task 4), the fail-safe pull-up,
     shield-to-GND, ABD-IN direct to the MCU's UART, ABD-OUT down-shifted.
  3. FLOAT SWITCH + BYPASS LINK + VBAT_SENSE DIVIDER (_place_float_bypass_vbat): three small,
     independent additions grouped for the same reason gen_juicer_power.py's own
     _place_vbat_sense_and_chassis_ref() groups two -- no other stage to belong to.
  4. PRESET INTERFACE (_place_preset_interface): PRESET_DATA down-shifted; PRESET_CLK/
     PRESET_LOAD handed to Stage 5's up-shifters.
  5. LEVEL SHIFTERS (_place_level_shifters): the two SN74HCT04 packages plus the down-shift
     dividers for DOSE_ACTIVE/QUEUE_OVERFLOW (grouped here, not with Stage 1-4's own
     connectors, because every net this stage touches is a bare cross-sheet contract net
     with no connector of its own).
  6. SUPERVISOR MCU (_place_mcu): STM32G030C8Tx (LQFP48), every pin this sheet needs
     assigned to a real, confirmed-present symbol pin; NRST pull-up; SWD header; power.

PART SUBSTITUTIONS: none needed this task -- every real part used (74HCT04, STM32G030C8Tx,
the ABD05/Encoder connectors already built at Task 4) exists directly in an installed
library under its own real name, confirmed via extract_symbol()/unit_pins() before use, the
same discipline as every substitution Tasks 6-8 made when a part was NOT directly present.

Run directly: `python3 hardware/gen/gen_juicer_sensors.py` (writes
hardware/juicer/sheets/sensors.kicad_sch). Requires hardware/juicer/juicer.kicad_sch (Task 4)
and hardware/juicer/sheets/{power,interface,sequencer,drive}.kicad_sch (Tasks 5-8) to already
exist -- build() reads all five: the first for this file's own real ancestor path, the
latter four for find_max_refs()/merge_max_refs() (this is the project's FIFTH and last real
sheet, so all four already-committed siblings must be seeded past).
"""
import re
from pathlib import Path

from kicad_sch import (
    Sch, find_max_refs, find_root_uuid, find_sheet_instance_path, merge_max_refs, pin_pos,
    write_project_stub,
)
from juicer_footprint_lock import lock_unit_footprints  # noqa: E402
from gen_juicer_power import _place_off_board  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "juicer" / "sheets"
JUICER_ROOT_SCH = OUT.parent / "juicer.kicad_sch"
POWER_SCH = OUT / "power.kicad_sch"
INTERFACE_SCH = OUT / "interface.kicad_sch"
SEQUENCER_SCH = OUT / "sequencer.kicad_sch"
DRIVE_SCH = OUT / "drive.kicad_sch"
SENSORS_SHEETFILE = "sheets/sensors.kicad_sch"

# ---------------------------------------------------------------------------
# Contract nets -- see module docstring "CONTRACT SHAPE" for why this differs from
# task-9-brief.md's own Step 6 snippet, and confirmed against gen_juicer_sequencer.py's
# own CONTRACT_NETS (the real, already-built other side of ARM_SW/QUIET_SW/
# QUEUE_OVERFLOW_CLR_N/PRESET_CLK/PRESET_DATA/PRESET_LOAD) rather than against the brief.
# ---------------------------------------------------------------------------
# TASK 9c: DOSE_PULSE is no longer produced here. It is produced on
# sequencer.kicad_sch from the encoder's own A/B/Z channels (gen_juicer_sequencer.py's
# _place_witness()), with no MCU pin anywhere in its path -- which is what design spec
# Sec.4.3 has always required and what this sheet, as built at Task 9, quietly broke.
CONTRACT_NETS = {"CFG_PULSE", "ARM_SW", "QUIET_SW", "QUEUE_OVERFLOW_CLR_N"}
assert len(CONTRACT_NETS) == 4

# TASK 9c: DOSE_ACTIVE is no longer consumed here either. Its divider put an MCU pin
# one 33k resistor away from a net that feeds GATED_STEP and therefore STEP -- a
# transitive path from the supervisor to the step train, and the same defect class this
# task exists to remove, found while building the reachability test rather than by
# reading the sheet. The supervisor does not need it: arming is gated on the air
# sensor, the float switch, the preset word and the battery (spec Sec.6.2.1), and the
# configuration announcement is emitted only while disarmed, when no dose can be in
# flight.
#
# TASK 5d adds QUIET: a spare 74HCT04 unit here inverts it into QUIET_N for Q3's gate drive
# on the power sheet (see _place_level_shifters()). QUIET_N is produced here but is a
# cross-sheet label, not a contract net -- the same standing as Step 8g's ENC_Z_N.
#
# STEP 9e adds PACK_A_SENSE / PACK_B_SENSE: the power sheet's protected 10k taps of each
# fused pack node, divided here like VBAT_SENSE and read on PA1/PA7 (_place_pack_sense()).
# Reporting only: battery-OK and ARM stay on VBAT.
#
# PLAN 2026-11-07 TASK 9 adds STEP_TAP and ARM_GATE_TAP: the sequencer sheet's two +3V3
# buffered taps of STEP and of the ARM gate's output ARM_GATE_X, each read here through a 1k
# series resistor on the pin Task 8 reserved (_place_taps_in()). QUIET_TAP waits for the air
# sensor (deferred 2026-12-05).
#
# PLAN 2026-11-07 TASK 10 adds CHASSIS: the isolated status link's M8 receptacle bonds its shell
# to the enclosure here, as each BNC shell does on the interface sheet (_place_status_link()). It
# is the power sheet's contract net, consumed; the link's own nets (STATUS_TX_MCU,
# STATUS_TXD_ISO, STATUS_VCC_ISO, GND_ISO, TUBE_RESET_N) never leave this sheet (plan reading R9).
#
# TASK 12 FIX ROUND 1 adds the panel leads (_place_panel_leads()): PRIME_RAW and PURGE_RAW, the
# sequencer sheet's two switch nodes, and PWR_SW and VCELL from the power sheet. They are here
# only because this is the last sheet and a part placed on an earlier one would renumber every
# later part. None of them has a path to the supervisor.
CONSUMES = {
    "+5V_ABD", "+3V3", "VBAT_SENSE", "QUEUE_OVERFLOW",
    "PRESET_CLK", "PRESET_DATA", "PRESET_LOAD", "+5V", "GND", "QUIET",
    "PACK_A_SENSE", "PACK_B_SENSE",
    "STEP_TAP", "ARM_GATE_TAP",
    "CHASSIS",
    "PRIME_RAW", "PURGE_RAW", "PWR_SW", "VCELL",
}
assert len(CONSUMES) == 19

# Nets this sheet must NEVER label -- the welfare property, asserted mechanically in
# self_check() rather than left as a comment someone has to remember to re-check.
#
# TASK 9c WIDENS THIS from {STEP, DIR, WITNESS_OUT} to the whole DOSE_PULSE generation
# chain. The old three were necessary and not sufficient: DOSE_PULSE itself was never
# on the list, and it was produced here, from an MCU pin. Every net below now belongs
# to the witness path on sequencer.kicad_sch, and none of them may appear on the
# supervisor's own sheet in any form.
FORBIDDEN_NETS = {
    "STEP", "DIR", "WITNESS_OUT", "DOSE_PULSE", "DOSE_ACTIVE",
    "ENCODER_A", "ENCODER_B", "ENCODER_Z", "ENCODER_Z_RAW", "IDX_SEL_A", "IDX_SEL_B",
}

# ---------------------------------------------------------------------------
# Footprints -- every one checked directly against this machine's installed KiCad
# footprint libraries before use (ls/grep of the real .pretty directories), same
# discipline as every sibling generator.
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"
FOOTPRINT_C_BULK = "Capacitor_SMD:C_1206_3216Metric"           # MCU local bulk decoupling
FOOTPRINT_MCU = "Package_QFP:LQFP-48_7x7mm_P0.5mm"              # STM32G030C8T6's real package
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"       # SN74HCT04
FOOTPRINT_ABD_CONN = "wl-juicer:ABD05_Pigtail_5W_Keyed"         # Task 4's own custom footprint
FOOTPRINT_PINHDR_2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
FOOTPRINT_PINHDR_4 = "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical"
# Plan 2026-11-07 Task 10 (_place_status_link(), _place_tube_reset()):
FOOTPRINT_SOIC16W = "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm"          # ISO7710DWR (TI "DW")
FOOTPRINT_M8_3P = "Connector_Amphenol:Amphenol_M8S-03PMMR-SF8001"     # its own stock footprint
FOOTPRINT_TACT_6MM = "Button_Switch_THT:SW_PUSH_6mm_H4.3mm"           # Omron/Aratas B3F-1002-G

# ---------------------------------------------------------------------------
# Layout grid -- same GRID() helper and "name rows/columns by ROLE, never by reference
# designator" discipline gen_juicer_drive.py's own module comment explains at length
# (refdes shift whenever find_max_refs() seeds a different value; a role name makes no
# claim this file does not control).
# ---------------------------------------------------------------------------
G = 1.27


def GRID(v: float) -> float:
    return round(round(v / G) * G, 2)


SAT_DX = GRID(38.1)
SAT_DY = GRID(20.32)
GATE_DY = GRID(12.7)
ROW_PITCH = GRID(139.7)

X_NOTE = GRID(20)

Y_ROW_ENCODER = GRID(0)
Y_ROW_ABD05 = GRID(1 * ROW_PITCH)
Y_ROW_FLOAT_BYPASS_VBAT = GRID(2 * ROW_PITCH)
Y_ROW_PRESET = GRID(3 * ROW_PITCH)
Y_ROW_LEVEL_SHIFT = GRID(4 * ROW_PITCH)
Y_ROW_MCU = GRID(5 * ROW_PITCH) + GRID(38.1)  # the MCU's own 48 pins need more vertical
# room either side of its row origin than any other single part on this sheet -- extra
# offset so its own topmost pins cannot reach back into the level-shifter row above.

Y_NOTE1 = GRID(7 * ROW_PITCH)
# NOTE2..NOTE8 are no longer fixed offsets. A fixed 63.5mm pitch (12.5 lines) was outgrown by
# NOTE1 (31 lines), NOTE2 (22), NOTE5 (15) and NOTE6 (46), so five pairs of notes printed over
# each other -- among them NOTE1's last six lines on the ABD05 note's first six (Task 5d
# re-review 1, item (a); fixed 2026-12-05). _place_annotations() now stacks each note one blank
# row below the last line of the one before it, so no note can overprint another.
NOTE_DY = GRID(5.08)

# Per-stage X columns -- one constant per sub-cluster within a row, spaced generously
# (SAT_DX-multiples) so no cluster's own pins can reach into its row-neighbour's, same
# collision-by-construction discipline every sibling generator's own X constants use.
# TASK 9c: X_ENC_CONN/X_ENC_DIV retired with Stage 1 -- the encoder connector and its
# two dividers moved to sequencer.kicad_sch, which is where the witness is now made.
# Y_ROW_ENCODER below is left in place and deliberately EMPTY rather than renumbering
# every other row: the row numbers carry no electrical meaning and a renumbering diff
# would bury the real change.

X_ABD_CONN, X_ABD_DIV = GRID(20), GRID(76.2)

X_FLOAT_CONN, X_BYPASS_CONN, X_VBAT_DIV = GRID(20), GRID(76.2), GRID(139.7)

X_PRESET_DIV = GRID(20)

X_LVL1, X_LVL2 = GRID(20), GRID(76.2)
X_DA_DIV, X_QO_DIV = GRID(139.7), GRID(190.5)

X_MCU = GRID(139.7)
X_MCU_NRST, X_MCU_SWD = GRID(20), GRID(76.2)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> float:
    """One multi-line documentation note -- Sch.text() forbids embedded newlines, so a
    paragraph is one call per line, stacked at NOTE_DY -- same convention as every sibling
    generator's own note_block(). Returns the y at which the next note may start: one blank
    row below this note's last line."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)
    return GRID(y0 + (len(lines) + 1) * NOTE_DY)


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


def decouple(sch, x, y, supply="+3V3", value="100nF"):
    """One decoupling cap, `supply`<->GND, placed just to the left of an IC at (x, y) --
    same per-package convention as every sibling generator, extended with a `supply`
    parameter because this is the first sheet with two IC supply domains on it (+3V3 for
    the MCU, +5V for the level-shifter packages)."""
    return two_pin(sch, "Device", "C", "C", value, x - SAT_DX, y, supply, "GND",
                    footprint=FOOTPRINT_C_SMALL)


def down_shift(sch, x, y, src_net, dst_net, fail_safe_pullup_net=None):
    """A 5V-logic source into a 3.3V-only MCU input: a plain RESISTIVE divider, no
    capacitor, so it never distorts an edge (the encoder's own quadrature timing is what
    this sheet must not slow down). Ra=33k (src_net -> dst_net), Rb=47k (dst_net -> GND).

    FIX ROUND 1 -- Important, review-caught: the original Ra/Rb (33k/56k) and the
    worst-case model behind it were wrong IN KIND, not just in value. That model reasoned
    from each downstream device's own generic absolute-max input rating (an assumed 5.5V
    SOURCE), when every source this function actually shifts (ABD_OUT, ENCODER_A/B,
    PRESET_DATA, DOSE_ACTIVE, QUEUE_OVERFLOW) is driven from THIS BOARD'S OWN +5V/+5V_ABD
    rails -- both produced by Task 5's TPS7A4501KTT LDOs (gen_juicer_power.py's own
    _place_linear_rails()/_place_sensor_rail(): U1 R1=12.7k top(OUT->FB)/R2=4.02k
    bottom(FB->GND) since Task 5b, 31.6k/10.0k before it, same ratio; U3 the same until
    Task 5c, now 3.36k/1.07k 0.1% with its top sensing +5V_ABD after F1) -- and an
    LDO-regulated rail cannot simply run 10% high the way a bare "5.5V source" assumption
    implies. The real ceiling is set by the LDO's OWN reference tolerance across its
    operating envelope, not by a downstream part's absolute-max rating.

    THE REAL +5V / +5V_ABD RANGE, worked from TI's own datasheet, not assumed. TI
    "TPS7A45xx Low-Noise Fast-Transient-Response 1.5-A Low-Dropout Voltage Regulators"
    (literature number SLVS720F, "JUNE 2008 - REVISED NOVEMBER 2015", ti.com -- fetched
    directly, not a distributor mirror), Section 7.5 "Electrical Characteristics", the
    VADJ ("ADJ pin voltage") row for TPS7A4501, "Full range" column (TJ=-40 to 125C,
    VIN=2.5V to 20V, ILOAD=1mA to 1.5A -- the full line/load/temperature envelope, not
    just the 25C column): VADJ = 1.174V min / 1.21V typ / 1.246V max. Combined with
    U1's own R1=12.7k/R2=4.02k -- U3's too until Task 5c, below (Task 5b's values; Task 5's
    were 31.6k/10.0k, and gave
    the same two figures below to within 1mV, because the ratio was kept), both treated as
    1%-tolerance parts -- Task 5's own docstring calls these values "E96 rounding"
    (gen_juicer_power.py), and E96 is, by the standard
    IEC 60063 convention, the 1%-tolerance value series (E24 is 5%, E192 is 0.5%); this
    repository states no more specific number than that series choice, so 1% is what is
    actually traceable here, not an independent assumption -- VOUT = VADJ*(1+R1/R2)
    worst-case:
      LOW:  VADJ=1.174V, R1=12.57k (12.7k*0.99), R2=4.06k (4.02k*1.01) -> 4.81V
      HIGH: VADJ=1.246V, R1=12.83k (12.7k*1.01), R2=3.98k (4.02k*0.99) -> 5.26V
    So the real +5V/+5V_ABD range this board can ever present, before the IADJ term below,
    is **4.81-5.26V**, not the old model's assumed-from-nowhere 5.5V ceiling. TASK 5c:
    +5V_ABD is no longer +5V's twin -- U3's 0.1% divider, sensing after F1, holds it to
    4.853-5.190V with IADJ included (gen_juicer_power.py _place_sensor_rail()), inside
    +5V's range at both ends. So every range and margin in this docstring is still set by
    +5V alone, and none of them moves.

    A SECOND, SMALLER TERM THE OLD MODEL ALSO NEVER CONSIDERED, flagged rather than
    silently folded in: TI's same Section 7.5 also specifies an ADJ-pin bias current
    (IADJ) that adds IADJ*R1(top) directly to VOUT (TI's own Equation 1, Section 8.3.1 --
    TI's OWN "R1"/"R2" letters are the OPPOSITE of this file's: TI's R1 is the bottom/
    ADJ-to-GND resistor and TI's R2 is the top/OUT-to-ADJ resistor; this docstring uses
    THIS file's own R1(top)/R2(bottom) convention throughout, translated from TI's
    formula, to avoid exactly that mix-up for a future reader comparing directly against
    the TI PDF).

    FIX ROUND 2 -- WORDING CORRECTION, same 7uA figure, different justification for it.
    FIX ROUND 1 wrote "7uA max over the full range". Re-read directly against Section 7.5:
    IADJ's own row gives TYP 3 / MAX 7uA at 25C ONLY -- there is no separate "Full range"
    (TJ=-40 to 125C) row for IADJ at all, unlike VADJ, VOUT, VDO and IGND in that same
    table, each of which carries its own 25C row AND its own full-range row. Using the 25C
    MAX as a stand-in for the full operating range, as this docstring still does below, is
    a defensible conservative engineering choice -- it is NOT what Section 7.5 itself
    states. Said plainly because the distinction matters to a future reader checking this
    docstring against the TI PDF directly: the 7uA used below is an assumption this
    project makes on top of what TI publishes, not a number TI itself guarantees across
    temperature.

    TI's own text recommends keeping the bottom resistor under ~4.17k "to minimize errors
    in the output voltage caused by the ADJ pin bias current"; Task 5's own R2(bottom)=
    10.0k was more than double that, putting the fuller worst-case HIGH at 5.26V + up to
    ~0.22V = ~5.49V. This file flagged that as an open item for gen_juicer_power.py rather
    than fixing it here; TASK 5b CLOSED IT there: R2(bottom)=4.02k, R1(top)=12.7k, the same
    ratio, so the IADJ term is now 7uA*12.83k = ~0.09V and the fuller worst-case HIGH is
    5.26V + 0.09V = **~5.35V**. This divider's own margin below is checked against that
    5.35V figure.

    THE SAME IADJ TERM ALSO REACHES +3V3 (U2, R1=17.4k/R2=10.0k until Task 5b) -- FIX
    ROUND 1 flagged this too, but checked it against the wrong ceiling; retracted and
    corrected here, FIX ROUND 2. Folded in the same way, +3V3's own worst-case HIGH was
    ~3.58V (the same figure this docstring's own VIH(min) paragraph below computed from
    U2's divider, for a different purpose). FIX ROUND 1's own report compared that figure
    to "the MCU's 3.6V absolute-max supply rating" -- the wrong table. ST's own DS12991
    (see below for which revision and where this docstring got it): Table 21 "General
    operating conditions", VDD/DDA row, gives 3.6V as the RECOMMENDED OPERATING ceiling, not an
    absolute maximum. The actual absolute maximum is Table 18 "Voltage characteristics"
    (Section 5.2, "Absolute maximum ratings"), VDD row: a FIXED 4.0V -- the same table
    this docstring already cites below for the divider's own pin-voltage question. So
    +3V3's real margin against actual device damage is **~420mV** (3.58V to 4.0V), not
    the ~20mV the retracted comparison implied -- comfortably clear. It does still sit
    only **~19-20mV inside** the 3.6V RECOMMENDED ceiling, a real, if far smaller,
    design-margin note worth keeping rather than erasing -- both facts stated plainly,
    neither standing in for the other. TASK 5b closed this one too, in gen_juicer_power.py:
    U2 is now R1=6.98k/R2=4.02k (same ratio to E96 rounding), its IADJ term ~0.05V, and
    +3V3's worst-case HIGH ~3.50V -- **~98mV inside** the 3.6V recommended ceiling and
    ~498mV under the 4.0V absolute maximum. (ST figures re-read for Task 5b in DS12991
    Rev 6, June 2025, Sec.5.3.1 Table 21 and Sec.5.2 Table 18 -- unchanged from Rev 3, and
    again a mirror copy: st.com would not complete a fetch for Task 5b either.)

    THE WORST-CASE-LOW SOURCE: the encoder's own datasheet (Same Sky NEMA11-AMT112S combo
    sheet, rev 1.03, 2024-09-12, p.2, "AMT112S ENCODER" electrical table: output high >=
    VDD-0.1V) applied to THIS board's own real VDD floor (4.81V, above) rather than the
    encoder's own generic 4.5V acceptable-supply floor: 4.81-0.1 = **4.71V** is the lowest
    a driven-HIGH source on this sheet ever actually presents.

    THE NEW RATIO. Ra=33k (unchanged) / Rb=47k (was 56k) -- both real E24 values, the same
    class as the pair they replace, so this stays an ordinary logic-level-shifting
    divider, not a precision one; ratio = 47/(33+47) = 0.5875. Checked at 5% resistor
    tolerance (these two are ordinary E24 parts, not the LDO feedback network's own 1%):
      LOW  (source 4.71V): dst = 2.65V
      HIGH (source 5.35V): dst = 3.27V   (3.22V using the 5.26V figure alone; 3.36V at
                                          the 5.49V Task 5's 10.0k bottom resistor gave)
    Checked against the REAL MCU numbers -- ST "STM32G030x6/x8" datasheet, DS12991. FIX
    ROUND 1 read Rev 1 (2019, via an academic mirror) and concluded the assigned pins were
    NOT 5V-tolerant; FIX ROUND 2 re-checked directly against a newer revision and found
    that reading was an artifact of an early, unpopulated field, not a real electrical
    finding -- corrected below. (st.com's own server would still not complete a fetch from
    this session -- the third attempt in this project's history, after FIX ROUND 1's own
    failed try -- so this, too, is a mirror reading, disclosed rather than silently
    upgraded: DS12991 Rev 3, April 2020, fetched from
    m5stack.oss-cn-shenzhen.aliyuncs.com, a product-documentation CDN operated by
    M5Stack, a third-party module vendor unrelated to ST or this project.)

    Table 12 "Pin assignment and description" has TWO separate columns relevant here --
    "Pin type" (S / I / I/O / RST) and, separately, "I/O structure" (blank, or FT with an
    optional suffix: _a/_e/_f and combinations, "options for FT I/Os" per Table 11's own
    legend, which defines plain FT as "5 V tolerant I/O"). FIX ROUND 1's own Rev 1 copy
    has the I/O structure column BLANK for every single pin in the entire table, not only
    the ones this sheet uses -- an unpopulated field in an early revision, not a per-pin
    finding. Rev 3 populates the same column, and reads "FT" (bare or suffixed) for every
    one of the six real MCU pins this function's own six instances on this sheet target:
    PA3 (ABD_OUT_MCU), PA6 (PRESET_DATA_MCU), PB13 (QUEUE_OVERFLOW_MCU) -- see
    _MCU_PIN_MAP in _place_mcu() for the net-to-pin assignment. All are very likely
    5V-tolerant. (This list read six pins until Task 9c, which removed the PA1/PA2
    encoder taps and the PB12 DOSE_ACTIVE tap along with their dividers -- see
    _MCU_PIN_MAP for why a divider is a path, not a buffer.) (ABD_IN -- PB6 since plan
    2026-11-07 Task 8, PA8 before -- this sheet's one MCU-driven signal into the 5V domain,
    is NOT one of this function's own
    destinations -- see _place_abd05()'s own docstring for that pin's own FT reading and
    what it changes there.)
      - Table 48 "I/O static characteristics", VIH row, CMOS-standard/tested-in-production:
        VIH(min) = 0.7*VDDIO1. Evaluated at +3V3's OWN worst-case HIGH, not its nominal (a
        higher VDD raises the bar this signal must clear) -- computed the same way as the
        +5V range above, from U2's own R1=6.98k/R2=4.02k (Task 5b): 3.45V without the IADJ
        term, 3.50V with it -> VIH(min) = 2.42-2.45V. Margin at this divider's own
        worst-case LOW (2.65V): **+200 to +234mV** (+146 to +232mV at Task 5's own
        17.4k/10.0k, whose HIGH ran 3.46-3.58V), positive at both ends of a fully-stacked
        corner (every tolerance at its own extreme, in the least favorable direction,
        simultaneously) that is itself
        pessimistic. (Unaffected by the FT correction above -- VIH is a Table 48 figure,
        not a Table 18 one.)
      - Table 18 "Voltage characteristics" (Section 5.2, absolute maximum ratings): an FT
        pin's own row ("Input voltage on FT_xx") gives VDD+4.0V, not the fixed 4.0V "any
        other pin" row FIX ROUND 1 used -- these ARE FT pins, so the FT_xx row is the one
        that actually applies. Using +3V3's own full range (3.17-3.50V since Task 5b) for
        VDD: **7.17 to 7.50V**, not a fixed 4.0V. Headroom at this divider's own worst-case
        HIGH (3.27V): **at least ~3.90V** (pairing +3V3's own worst-case-LOW corner, 3.17V,
        against this divider's own worst-case-HIGH output -- the most conservative
        combination, since the two ride on independent LDOs). TASK 5b CORRECTION: this
        paragraph used to pair 3.46V as "+3V3's own worst-case-LOW corner" and report
        ~4.10V; 3.46V was +3V3's HIGH corner without the IADJ term, not its LOW one (3.18V
        under Task 5's own divider), so that figure overstated the headroom by ~0.3V -- in a
        margin of ~4V, which is why it changed no conclusion. Either way, far more
        headroom than FIX ROUND 1's own (already-corrected-once) 0.64V figure, not merely a
        little more, because that figure used the wrong row.
    33k/47k -- the review's own suggested pair -- holds under this board's real numbers,
    independently verified rather than adopted on say-so, at both ends. It is also a
    meaningfully lower worst-case HIGH than the pair it replaces (3.27V vs the old pair's
    own 3.49V at Task 5b's 5.35V source; 3.36V vs 3.58V at Task 5's own 5.49V -- the old
    pair was never actually the "3.46V" the retired docstring claimed either), which is
    the actual point of the change.

    KEEPING THE DIVIDERS ANYWAY, BELT-AND-BRACES (FIX ROUND 2). FT status on these pins
    means a bare 5V logic signal could, in principle, land on one of them directly with no
    divider at all. This project keeps every divider regardless, for three independent
    reasons, none of them "the FT reading might be wrong" alone: (1) that reading rests on
    a mirror, not on st.com's own server, for every revision this project has ever managed
    to fetch -- real evidence, but not first-party evidence; (2) this board sits roughly
    1.5m from a Neuropixels headstage inside a Faraday booth, where the series impedance a
    divider's own top resistor provides is worth keeping on its own merits, independent of
    the voltage-level question; (3) down_shift()'s own `fail_safe_pullup_net` parameter
    (ABD_OUT's fail-safe pull-up, see _place_abd05()) shares this same resistor block, so
    removing the divider there would mean re-architecting the fail-safe, not simply
    deleting two resistors. Trading verified margin for unverified simplification is the
    wrong direction on this board -- so the redundancy is noted here, not acted on.

    `fail_safe_pullup_net`, only set by _place_abd05() for ABD_OUT: an EXTRA resistor
    (10k, src_net -> that net) -- the brief's own "this one resistor is the whole
    fail-safe" pull-up. It lives here (not as a separate call) so the divider and the
    fail-safe pull-up are visibly one circuit sharing one src_net node, not two circuits a
    reader has to reconcile by hand.
    """
    ra = two_pin(sch, "Device", "R", "R", "33k", x, y, src_net, dst_net, footprint=FOOTPRINT_R)
    rb = two_pin(sch, "Device", "R", "R", "47k", x, y + SAT_DY, dst_net, "GND", footprint=FOOTPRINT_R)
    rpu = None
    if fail_safe_pullup_net is not None:
        rpu = two_pin(sch, "Device", "R", "R", "10k", x - SAT_DX, y, fail_safe_pullup_net,
                       src_net, footprint=FOOTPRINT_R)
    return ra, rb, rpu


# ---------------------------------------------------------------------------
# Up-shifters -- SN74HCT04 (placed as real "74HCT04", no substitution). Per-unit A/Y pin
# numbers confirmed directly via unit_pins() before use (not assumed from the common
# 74x04 pinout, even though it happens to match): unit 1={A:1,Y:2}, 2={3,4}, 3={5,6},
# 4={A:9,Y:8}, 5={A:11,Y:10}, 6={A:13,Y:12}; unit 7 is the shared power pseudo-unit
# (7=GND, 14=VCC), same "pwr = sch.place(..., unit=N)" convention gen_juicer_drive.py's
# own _place_phase_sequencer() established for a 74HC86 package.
# ---------------------------------------------------------------------------
_HCT04_AY = {1: ("1", "2"), 2: ("3", "4"), 3: ("5", "6"), 4: ("9", "8"), 5: ("11", "10"), 6: ("13", "12")}


def inv_unit(sch, ref, x, y, unit, in_net, out_net):
    pins = sch.place("74xx", "74HCT04", ref, "74HCT04", x, y, unit=unit, footprint=FOOTPRINT_SOIC14)
    a_num, y_num = _HCT04_AY[unit]
    ax, ay = pin_pos(x, y, pins[a_num])
    sch.label(in_net, ax, ay)
    yx, yy = pin_pos(x, y, pins[y_num])
    sch.label(out_net, yx, yy)


def up_shift_inverting(sch, ref, x, y, unit, mcu_pre_net, out_net):
    """ONE inverter stage: MCU HIGH -> out_net LOW; MCU absent/LOW -> out_net HIGH. Used
    exactly where the 5V-side contract net's OWN required idle-when-undriven state is
    HIGH (QUEUE_OVERFLOW_CLR_N -- literally active-low by name; PRESET_LOAD -- Task 7's
    own sequencer sheet already pulls it to +5V, "idle = shift mode"; CFG_PULSE -- Task 6's
    own R6 already pulls it to +5V, "idle-HIGH baseline"). `mcu_pre_net` gets a 100k
    pull-down to GND here (see up_shift_noninverting()'s own docstring for why every one
    of the seven pre-shifter nodes gets this SAME pull-down regardless of which shape
    follows it)."""
    two_pin(sch, "Device", "R", "R", "100k", x - SAT_DX, y, mcu_pre_net, "GND", footprint=FOOTPRINT_R)
    inv_unit(sch, ref, x, y, unit, mcu_pre_net, out_net)


def up_shift_noninverting(sch, ref, x, y0, unit_a, unit_b, mcu_pre_net, mid_net, out_net):
    """TWO cascaded inverter stages (double inversion): MCU HIGH -> out_net HIGH; MCU
    absent/LOW -> out_net LOW. Used exactly where the 5V-side net's own name is
    active-HIGH and its required idle-when-undriven state is LOW -- ARM_SW (disarmed by
    default), QUIET_SW (not forcing quiet by default), PRESET_CLK (Task 7's own sequencer
    sheet already pulls it to GND, "idle LOW"), DOSE_PULSE (Task 6's own R5 already pulls
    it to GND, "idle-LOW baseline").

    THE PULL-DOWN ON `mcu_pre_net`, THE SAME ONE up_shift_inverting() PLACES, AND WHY IT
    IS NOT OPTIONAL HERE. Before this sheet existed, gen_juicer_sequencer.py and
    gen_juicer_interface.py each already placed a 100k placeholder pull on ARM_SW/
    QUIET_SW/PRESET_CLK/PRESET_LOAD/DOSE_PULSE/CFG_PULSE themselves, sized to be
    overpowered once a real producer existed (their own documented "producer doesn't
    exist yet" fix). That placeholder lives on the 5V side of a shifter this sheet now
    inserts, so it no longer protects the thing that actually needs a defined default: the
    FIRST transistor-equivalent stage's own input. A floating 74HCT04 input (MCU absent,
    hung, or mid-reset with its GPIO genuinely Hi-Z) is not a safe unknown the way a
    floating wire is -- CMOS inputs left floating pick up whatever noise is nearby and can
    sit at an indeterminate logic level, which an inverter chain then amplifies into an
    indeterminate OUTPUT on a contract net this project has spent four sequencer fix
    rounds making sure always resolves to ITS OWN documented idle state. 100k is the same
    weak-pull magnitude used everywhere else on this project for exactly this "give an
    undriven CMOS input a real DC path to its safe default" purpose (gen_juicer_drive.py's
    own STEP/DIR-adjacent placeholders, gen_juicer_sequencer.py's own ARM_SW/QUIET_SW
    pulls before this sheet existed) -- weak enough that the MCU's own push-pull output
    (driven through R_base implicitly by simply being a low-impedance source relative to
    100k) dominates the instant it drives either level, strong enough to define the node
    when it does not.
    """
    two_pin(sch, "Device", "R", "R", "100k", x - SAT_DX, y0, mcu_pre_net, "GND", footprint=FOOTPRINT_R)
    inv_unit(sch, ref, x, y0, unit_a, mcu_pre_net, mid_net)
    inv_unit(sch, ref, x, y0 + GATE_DY, unit_b, mid_net, out_net)


def _place_abd05(sch, refs):
    """Stage 2: the ABD05 slot, designed for absence (spec Sec.6.4 -- "populate-or-don't").

    CONNECTOR: wl-juicer:ABD05_Pigtail_5W (Task 4; 1=+5V, 2=GND, 3=ABD_IN, 4=ABD_OUT,
    5=SHIELD -- matches the sensor's fixed pigtail wire-colour order red/blue/yellow/
    white/shield, per that symbol's own docstring). Pin 1 -> `+5V_ABD` (the gated, fused,
    TVS-protected rail gen_juicer_power.py's own _place_sensor_rail() already built for
    exactly this connector -- "closest to the eventual sensor connector (placed on Task
    9's own sheet)", that function's own docstring, read before wiring this). Pin 5
    (SHIELD) -> GND: "the datasheet states it is not connected inside the sensor" (SONOTEC
    Rev 4.7L, 2024-01-30, p.4's own table, re-fetched and read directly this task: "The
    shield is not connected in sensor. It must be connected to GND (blue) on the side of
    MDEV" -- confirms the brief's paraphrase verbatim rather than merely repeating it).

    BUILD REQUIREMENT FOR J8 -- THE PIGTAIL IS TRIMMED TO <= 0.5m (Task 5c; Jake's decisions
    of 2026-11-07: fix round 2 trimmed it to 0.65m, fix round 3 tightened that to 0.5m
    without contacting SONOTEC). Assembly (and the plan's Tasks 14/15/16) must:
      1. cut the ABD05's fixed 1m pigtail to <= 0.5m;
      2. re-terminate it into J8's mating connector. J8's land is JST XH 5-way (2.50mm pitch,
         B5B-XH-A pad-for-pad: gen_wl_juicer_footprints.py ABD05_Pigtail_5W_Keyed); the
         mating housing and contact are NOT named in any generator -- a Task 11 selection;
      3. keep the sensor within 0.5m of J8 (the length is the cable's, so the sensor's
         mounting must allow it);
      4. keep the offcut: design spec Sec.12 measures it (2 x installed length x the
         offcut's ohm/m, 4-wire at 20-25C, must be <= 0.71 ohm -- at 0.5m, ohm/m <= 0.71).
    FOR TASK 11 (BOM LOCK) -- J8'S CRIMP: JST XH crimp contacts are rated only down to AWG30.
    DigiKey's parametrics list SXH-002T-P0.6 at AWG26-30 and SXH-001T-P0.6 at AWG22-28; no XH
    contact goes thinner. SONOTEC publishes no gauge and its ~3mm cable fits AWG30-32 or
    thinner, so the XH mating half may not crimp the pigtail at all. IF THE OFFCUT SHOWS A
    CONDUCTOR THINNER THAN AWG30 -- ohm/m well above AWG30's 0.34 (AWG32 reads about 0.54),
    or the jacket print says so -- THE CONTACT/CONNECTOR CHOICE MUST CHANGE (a different
    contact or connector family, and J8's footprint with it). J8 is deliberately unchanged
    until the pigtail is measured.
    WHY: U3 regulates +5V_ABD at J8 pin 1 (gen_juicer_power.py _place_sensor_rail()), so
    everything after J8 -- the mated contacts and the pigtail -- comes off the ABD05's 4.80V
    floor at its 60mA. SONOTEC publishes no conductor gauge, only "connecting cable approx.
    Ø3" (Rev 4.7L p.5), which fits AWG30-32 or thinner. At AWG32 and a 40C conductor the
    full 1m pigtail misses the floor by 24mV, 0.65m holds by only 0.8mV, and 0.5m holds by
    11.2mV (4.811V). At AWG34 even 0.5m misses (by 9.4mV; it would need <= 0.415m), which is
    why the offcut check stays.

    THE FAIL-SAFE, ANNOTATED BECAUSE IT IS NOT GUESSABLE:

    "ABD-OUT: liquid = L, air = H, and the sensor's own cyclic self-test reports internal
    error as H too. With this pull-up, absent / unpowered / disconnected / broken-cable
    also read H. Every failure mode converges on the same unsafe state and the arming rule
    is one comparison. Do not replace this with a pull-down or a presence-detect input."

    CORRECTION (Task 5d fix round 1): "unpowered" in that quotation (the plan's Task 9 text,
    kept verbatim) is FALSE on this board, and "absent" holds only while +5V_ABD is up. The
    pull-up below goes to +5V_ABD, the same switched rail that feeds the sensor. Since Task 5d,
    QUIET really turns Q3 off (gen_juicer_power.py _place_sensor_rail()) for every dose plus
    its ~50ms guard, and then the pull-up is dead: ABD_OUT reads LOW = LIQUID, sensor fitted or
    absent. A fitted sensor with ABD_IN's TX (PB6; PA8 until Task 8) idling HIGH back-powers +5V_ABD to ~1.0V through ABD-IN's
    10k, which leaves PA3 at ~0.5V, under VIL. If ABD-IN also clamps to the sensor's own supply
    (SONOTEC does not publish it), the rail sits near 2.7V and PA3 near 1.4V: undefined, still
    not a dependable "air". Until the supervisor firmware design's goal 7 lands (a one-way
    QUIET tap, so firmware holds the last valid reading through QUIET and blanks the sensor's
    start-up, plus this pull-up moved to an always-on rail), the supervisor can read "liquid"
    from an unpowered sensor. The unpowered ABD05's pins need a measurement on a real sensor,
    which Task 5d's report and review ask Task 16 to make.

    R (10k, ABD_OUT -> +5V_ABD) is that one resistor -- down_shift()'s own
    `fail_safe_pullup_net` parameter, so it and the 3.3V divider it feeds are drawn as one
    circuit off one node, not two a reader has to reconcile. It does its job regardless of
    whether the sensor's own output stage is driving (SONOTEC's own sheet: "5V logic, TTL,
    push-pull", +-5mA rated -- a real driver easily overpowers a 10k pull whenever it IS
    driving) or absent (nothing left to override a 10k pull-up but the divider's own Ra,
    which down_shift()'s own docstring already shows is far too weak to matter). ABD_OUT
    then goes through the SAME down_shift() divider every other 5V source on this sheet
    uses (module docstring's "THE VOLTAGE-DOMAIN FINDING") -- ABD-OUT's own datasheet
    entry gives no output-voltage number beyond the +-5mA current rating, so this sheet
    treats it exactly like the encoder's confirmed 5V CMOS swing rather than assume a
    lower one.

    ABD-IN'S PIN, SETTLED AT PLAN 2026-11-07 TASK 8: PB6 (LQFP48 pad 45), USART1_TX on AF0
    (DS12991 Rev 6 Table 14, p.36), I/O structure FT_f (Table 12, p.34). The pin this
    docstring reasons about below as "PA8" was provisional and has no USART function
    (Table 13, p.35). Every FT argument below holds for PB6 unchanged -- it is FT too --
    and one figure the PA8 text could not find is now tabulated: Table 48 (Rev 6, p.61)
    gives input leakage <= 150nA for VDDIO1+1V < VIN <= 5.5V on every I/O except FT_e,
    which covers PB6 at +5V_ABD.

    ABD-IN -- ROUTED DIRECTLY TO THE MCU'S UART, NO SHIFTER, AND WHY THAT IS A CHECKED
    DECISION AND NOT A GAP. "ABD-IN is the UART receive line in the sensor's default Mode
    0 ... so interface-mode configuration and commanded self-test stay reachable without a
    board change" -- this sheet does not implement that protocol (Task 9b's concern, and
    may never be exercised), it only has to make the wire safe to exist. SONOTEC's own
    sheet, p.4, "Electrical specification of input and output": ABD-IN is "5V logic, TTL
    ... Internal pull up 10kOhm to +5V ... Ratings: L=-0.2..1.0V, H=3.0..5.5V." The
    MCU drives this pin from a UART TX (push-pull, +3V3 logic) -- the ONE MCU-driven
    signal into the 5V domain this sheet does NOT run through a level shifter, because the
    direction that matters (MCU HIGH) faces NO opposing current: ABD-IN's own internal
    10k pull-up already pulls toward +5V, i.e. the SAME direction, so the node settles at
    the MCU's own open-circuit output-high voltage (typically within tens of mV of +3V3
    under negligible load) rather than at some IR-drop-reduced value -- comfortably clear
    of the sensor's own 3.0V H-threshold with margin, unlike the worst-case-loaded V_OH
    figure a datasheet's guaranteed-minimum table would show for a real, current-sinking
    load. (When the MCU drives LOW, it only has to sink the pull-up's own ~0.5mA, trivial
    for any GPIO, landing well inside the sensor's own -0.2..1.0V L window.)

    A THIRD CASE, ADDED FIX ROUND 1 (Minor, review-caught), CORRECTED FIX ROUND 2: the two
    cases above only cover the MCU actively driving. During reset, during boot, or if this
    pin is ever left configured as a plain input, the MCU's own GPIO is Hi-Z, and neither
    analysis applies.

    RETRACTION. FIX ROUND 1 read PA8 as NOT 5V-tolerant (ST DS12991 Rev 1, Table 12: Pin
    type "I/O", I/O structure column blank) and built this case on PA8's own internal
    ESD/protection clamp diode forward-biasing to +3V3 at roughly 150 microamps. FIX ROUND
    2 re-read Table 12 in a newer ST revision -- st.com's own server again would not
    complete a fetch from this session, same as every prior attempt this project has made
    against it, so this is fetched from an independent mirror, disclosed rather than
    silently upgraded: DS12991 Rev 3, April 2020, from
    m5stack.oss-cn-shenzhen.aliyuncs.com, a product-documentation CDN operated by
    M5Stack, a third-party module vendor unrelated to ST or this project (see
    down_shift()'s own docstring for the same finding applied to this sheet's other six
    MCU pins). Rev 1's own I/O structure column is BLANK for every pin in the entire
    table, not only PA8 -- an unpopulated field in an early revision, not a per-pin
    electrical finding. Rev 3 populates the same column with "FT" for PA8 (LQFP48 pin 28),
    and Table 11's own legend (identical wording in both revisions) defines FT as "5 V
    tolerant I/O". PA8 is very likely 5V-tolerant. The clamp-diode mechanism above is
    therefore RETRACTED: on an FT pin, ST's own Table 18 gives the absolute max input
    voltage as VDD+4.0V (row "Input voltage on FT_xx"), not the fixed 4.0V "any other pin"
    row FIX ROUND 1 used -- so the clamp path FIX ROUND 1 reasoned about likely never
    engages at all, because +5V_ABD's own worst-case high (5.19V since Task 5c; 5.35V after
    Task 5b and 5.49V before it -- down_shift()'s own docstring has the derivation, and
    gen_juicer_power.py _place_sensor_rail() Task 5c's) never approaches PA8's
    own real absolute max (VDD+4.0V, 7.17-7.50V using +3V3's own real 3.17-3.50V range) in
    the first place. TASK 5b ADDS the OPERATING-side bound the paragraph above does not
    use: ST's Table 21 "General operating conditions" (Sec.5.3.1; DS12991 Rev 6, mirror)
    caps I/O input voltage at Min(VDD+3.6V, 5.5V) -- 5.5V at any +3V3 this board presents.
    5.49V sat 14mV inside that before Task 5b and 5.35V ~150mV inside after it; since Task
    5c, 5.19V sits ~310mV inside, and hardware/spice/abd_rail_startup.cir shows no start-up
    or per-dose-restart overshoot above that settled value.

    THE RE-DERIVED CASE. With the MCU Hi-Z, ABD-IN's own internal 10k pull-up (SONOTEC's
    own sheet, above) pulling toward +5V_ABD simply pulls PA8 toward +5V_ABD's own real
    voltage directly -- no clamp event, because that voltage sits well inside PA8's own FT
    input range rather than beyond it. The only current that flows is PA8's own ordinary
    pad leakage, not a clamp current: ST's own Table 48 "I/O static characteristics" gives
    input leakage current as a MAX of 600nA for VIN between VDDIO1 and VDDIO1+1V (all
    pins), and, for the "_e" FT sub-variant specifically, a MAX of 150nA out to 5.5V --
    three to four orders of magnitude below FIX ROUND 1's own retracted ~150-MICROAMP
    clamp-current estimate, regardless of exactly which row bounds PA8 (PA8 itself is a
    bare "FT" pin in Table 12, not "_e" -- ST does not publish a leakage figure past
    VDDIO1+1V for that exact sub-type, so an exact nanoamp number for PA8 specifically
    beyond that point is not tabulated; every row that IS published for any FT-family pin
    at any tested voltage is nanoamp-class, not microamp-class, which is the point). Table
    18's own footnote on the FT_xx row adds one condition: to sustain a voltage higher
    than 4V, the pin's own internal pull-up/pull-down must be disabled -- true by default
    here, since Table 12's own note states every I/O resets into analog-input mode, which
    carries no weak pull, and this pin is never configured otherwise except by the MCU
    actively driving it (the other two cases above).

    THE DIVIDERS ELSEWHERE ON THIS SHEET STAY, BELT-AND-BRACES, DESPITE THIS FINDING --
    see down_shift()'s own docstring for why FT status on these pins does not retire the
    resistive dividers feeding them; the same reasoning covers ABD_OUT's own fail-safe
    pull-up, which lives in that same divider block.

    Flagged here as a checked, not assumed, simplification, same as FIX ROUND 1 -- see
    _place_annotations() NOTE7 for the one open item this reasoning does NOT close (the
    sensor's OWN L/H thresholds are known; the chosen MCU family's exact guaranteed V_OH at
    near-zero load is the figure this task could not pull from a fetched datasheet table
    within this session). The FT reading itself is now corrected against a newer ST
    revision, but -- like every ST reading in this docstring, sourced from a mirror rather
    than st.com directly -- carries that same disclosed provenance, not a first-party ST
    fetch.
    """
    conn_ref = sch.next_ref("J")
    pins = sch.place("wl-juicer", "ABD05_Pigtail_5W", conn_ref, "ABD05_Pigtail_5W",
                      X_ABD_CONN, Y_ROW_ABD05, footprint=FOOTPRINT_ABD_CONN,
                      extra_props={"Description": "SONOTEC SONOCHECK ABD05.56 air-in-line "
                                                   "sensor slot -- populate-or-don't "
                                                   "(spec Sec.6.4)"})
    conn_map = {"1": "+5V_ABD", "2": "GND", "3": "ABD_IN", "4": "ABD_OUT", "5": "GND"}
    for num, net in conn_map.items():
        px, py = pin_pos(X_ABD_CONN, Y_ROW_ABD05, pins[num])
        sch.label(net, px, py)

    down_shift(sch, X_ABD_DIV, Y_ROW_ABD05, "ABD_OUT", "ABD_OUT_MCU",
                fail_safe_pullup_net="+5V_ABD")

    refs["abd05_conn_j"] = conn_ref


def _place_float_bypass_vbat(sch, refs):
    """Stage 3: three small, independent additions with no other stage to belong to --
    same grouping reason gen_juicer_power.py's own _place_vbat_sense_and_chassis_ref()
    gives for its own pair.

    RESERVOIR FLOAT SWITCH (spec Sec.6.3, "~EUR4 ... redundant with the air sensor by
    design -- it warns earlier"). A generic 2-pin connector (Connector_Generic:Conn_01x02
    -- no custom keyed part: unlike the ABD05/encoder cables this is a plain 2-wire switch
    with no polarity or pinout ambiguity to justify one), FUNCTIONALLY specified rather
    than by a manufacturer's own NO/NC label (those vary by which reference position a
    vendor calls "normal"): CONTACTS CLOSED when the reservoir is above the float, OPEN
    when below -- the specific commercial part is chosen and oriented to match this truth
    table at BOM lock (same PROVISIONAL-value treatment this project already gives the
    polyfuse/TVS-family generic values). Pin1->GND, pin2->FLOAT_RAW; FLOAT_RAW pulled to
    +3V3 (10k) so CLOSED (reservoir OK) reads LOW and OPEN-or-disconnected (low reservoir,
    OR a broken switch/wire) reads HIGH -- the same "every failure mode converges on the
    unsafe reading" convergence the ABD_OUT pull-up uses, applied to a second sensor.
    Debounced with a 1uF cap to GND (tau~10ms with the 10k pull-up) -- generous against a
    mechanical float's own bounce, and harmless here because nothing downstream needs this
    level to change faster than a human notices the reservoir draining.

    THE AIR-SENSOR BYPASS LINK -- A PHYSICAL LINK ON THE BOARD, NEVER SOFTWARE. Same
    generic 2-pin header as the float switch (a shorting shunt, not a soldered bridge, so
    it stays field-serviceable without rework). Pin1->GND, pin2->AIR_SENSOR_BYPASS,
    pulled to +3V3 (10k): shunt ABSENT (default) reads HIGH = bypass OFF = ABD_OUT is
    trusted; shunt INSTALLED reads LOW = bypass ON = the supervisor ignores ABD_OUT and
    arms anyway. Default-absent-means-safe matches this project's "populate-or-don't"
    posture everywhere else it appears (gen_juicer_power.py's own Q3_GATE pull-up
    docstring makes the identical argument for a different net).

    "With the bypass set, a dose pulse means 'the rotor completed a revolution' and no
    longer 'and the line was liquid'. For wl-expcontroller the dose count degrades from
    volume delivered to revolutions completed. The float switch is upstream of the pump
    and cannot see an air-locked delivery line, so nothing else covers this."

    VBAT_SENSE DIVIDER INTO THE SUPERVISOR'S ADC. gen_juicer_power.py's own
    _place_vbat_sense_and_chassis_ref() already hands this sheet a PROTECTED tap of VBAT
    through its OWN 10k series resistor ("VBAT_SENSE") plus a 100nF filter, explicitly
    "not a pre-scaled voltage ... the DIVIDER itself is Task 9's own component" -- this is
    that divider: R_top=20k (VBAT_SENSE -> VBAT_ADC), R_bot=10k (VBAT_ADC -> GND).

    THE ARITHMETIC MUST INCLUDE THE POWER SHEET'S OWN 10k, NOT TREAT IT AS NEGLIGIBLE --
    caught re-deriving this note, not left at a first-pass number. VBAT_SENSE is a bare
    resistor midpoint with no buffer, so the real circuit is a THREE-resistor series
    string (VBAT --10k(power sheet)-- VBAT_SENSE --20k(here)-- VBAT_ADC --10k(here)--
    GND), not a two-resistor divider with a negligible 10k in front of it: that function's
    own "under 10%" perturbation claim assumed a future divider `>=100k total` (its own
    docstring's words) -- this one totals 30k, so the upstream 10k is a full quarter of
    the string, not a rounding error. Exact ratio VBAT_ADC/VBAT = 10/(10+20+10) = 1/4,
    not 1/3. VBAT/4 puts the supervisor's 6.70V off threshold (spec Sec.5.4, ruling F-R17;
    since Step 9e no pack BMS cutoff is specified) at 1.675V on the ADC, the 6.4V "battery empty"
    convention (spec Sec.5) at 1.600V, and the 8.45V full pack (assumed; Step 9e) at
    2.1125V -- all comfortably inside the MCU's own 3.3V
    ADC full scale with margin, and still arithmetic a firmware reader can check by eye,
    just a different fraction than a two-resistor reading of this sheet alone would
    suggest. A 100nF filter cap at VBAT_ADC (its own RC corner, dominated by
    R_top||R_bot~6.7k, sits far below anything but battery-voltage-scale drift, matching
    the power sheet's own reasoning for its twin cap on VBAT_SENSE itself).
    """
    float_ref = sch.next_ref("J")
    float_pins = sch.place("Connector_Generic", "Conn_01x02", float_ref, "FLOAT_SW",
                            X_FLOAT_CONN, Y_ROW_FLOAT_BYPASS_VBAT, footprint=FOOTPRINT_PINHDR_2,
                            extra_props={"Description": "Reservoir low-level float switch, "
                                                         "debounced (Step 3)"})
    fx, fy = pin_pos(X_FLOAT_CONN, Y_ROW_FLOAT_BYPASS_VBAT, float_pins["1"])
    sch.label("GND", fx, fy)
    fx, fy = pin_pos(X_FLOAT_CONN, Y_ROW_FLOAT_BYPASS_VBAT, float_pins["2"])
    sch.label("FLOAT_RAW", fx, fy)
    two_pin(sch, "Device", "R", "R", "10k", X_FLOAT_CONN, Y_ROW_FLOAT_BYPASS_VBAT - SAT_DY,
            "+3V3", "FLOAT_RAW", footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "C", "C", "1uF", X_FLOAT_CONN, Y_ROW_FLOAT_BYPASS_VBAT + SAT_DY,
            "FLOAT_RAW", "GND", footprint=FOOTPRINT_C_SMALL)

    bypass_ref = sch.next_ref("J")
    bypass_pins = sch.place("Connector_Generic", "Conn_01x02", bypass_ref, "BYPASS_JP",
                             X_BYPASS_CONN, Y_ROW_FLOAT_BYPASS_VBAT, footprint=FOOTPRINT_PINHDR_2,
                             extra_props={"Description": "Shunt installed = ignore ABD_OUT "
                                                          "and arm anyway (spec Sec.6.4)"})
    bx, by = pin_pos(X_BYPASS_CONN, Y_ROW_FLOAT_BYPASS_VBAT, bypass_pins["1"])
    sch.label("GND", bx, by)
    bx, by = pin_pos(X_BYPASS_CONN, Y_ROW_FLOAT_BYPASS_VBAT, bypass_pins["2"])
    sch.label("AIR_SENSOR_BYPASS", bx, by)
    two_pin(sch, "Device", "R", "R", "10k", X_BYPASS_CONN, Y_ROW_FLOAT_BYPASS_VBAT - SAT_DY,
            "+3V3", "AIR_SENSOR_BYPASS", footprint=FOOTPRINT_R)

    # PLAN 2026-11-07 TASK 8 (Jake, 2026-11-07): the VBAT string is 0.1 %, <= 25 ppm/C thin
    # film, one series with the power sheet's 10k so the TCRs track (Panasonic ERA-3AEB203V /
    # ERA-3AEB103V; hardware/part-selection.md Sec.10 has the stock check and the error budget).
    two_pin(sch, "Device", "R", "R", "20k 0.1% 25ppm", X_VBAT_DIV, Y_ROW_FLOAT_BYPASS_VBAT,
            "VBAT_SENSE", "VBAT_ADC", footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "10k 0.1% 25ppm", X_VBAT_DIV, Y_ROW_FLOAT_BYPASS_VBAT + SAT_DY,
            "VBAT_ADC", "GND", footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "C", "C", "100nF", X_VBAT_DIV + SAT_DX, Y_ROW_FLOAT_BYPASS_VBAT,
            "VBAT_ADC", "GND", footprint=FOOTPRINT_C_SMALL)

    refs["float_conn_j"] = float_ref
    refs["bypass_conn_j"] = bypass_ref


def _place_pack_sense(sch, refs):
    """STEP 9e: the two per-pack dividers, placed at the END of build() so no earlier
    reference moves. Each mirrors the VBAT string exactly: the power sheet's protected 10k
    (PACK_x -> PACK_x_SENSE, with its 100nF filter), then 20k PACK_x_SENSE -> PACK_x_ADC and
    10k PACK_x_ADC -> GND here, plus 100nF at PACK_x_ADC. Ratio exactly 1/4, so the
    supervisor's VBAT_ADC_DIVIDER = 4 applies to all three readings; source impedance
    ~6.7k (DS12991 Rev 6 Table 57: <= 15k at >= 39.5 cycles). Tolerance: DECIDED (owner,
    ruling F-R17, 2026-12-06): these strings stay at the project's 1 % E96, while plan
    2026-11-07 Task 8 put the VBAT string at 0.1 %. They are reporting only and carry no
    authority -- nothing gates ARM, battery-OK or a dose on them -- so a pack reading and VBAT
    may differ by up to ~1.5 % from the strings alone, and that is accepted.

    Drain: 8.45V / 40k = 211uA per seated pack, box ON or OFF (the taps sit upstream of
    SW1/Q1), plus the ideal-diode controllers': since Step 9m (ruling R-L75) two LTC4414s,
    <= 61uA each (4414fc p.2: IQFL 31/60uA, IQFH 36/61uA), drawn from whichever pack supplies
    (the LTC4412HV's was <= 32uA). An empty slot reads up to ~0.5V at 25C and ~1.55V at
    66C, not ~0: the controller's VIN leakage and the FET's IDSS into this string, at their
    data sheet maxima (spec Sec.7.3; tests/test_power_path.py computes it).

    Reporting only: battery-OK and the ARM rule stay on VBAT (the ORed rail, downstream of
    Q1). A blown fuse or an absent pack reads below 3.00V, the reader's threshold (see Drain
    above; Step 9m fix round 1, ruling R-L76).
    """
    out = []
    for k, pack in enumerate(("A", "B")):
        x = X_VBAT_DIV + (2 + 2 * k) * SAT_DX
        r_top = two_pin(sch, "Device", "R", "R", "20k", x, Y_ROW_FLOAT_BYPASS_VBAT,
                        f"PACK_{pack}_SENSE", f"PACK_{pack}_ADC", footprint=FOOTPRINT_R)
        r_bot = two_pin(sch, "Device", "R", "R", "10k", x, Y_ROW_FLOAT_BYPASS_VBAT + SAT_DY,
                        f"PACK_{pack}_ADC", "GND", footprint=FOOTPRINT_R)
        c_f = two_pin(sch, "Device", "C", "C", "100nF", x + SAT_DX, Y_ROW_FLOAT_BYPASS_VBAT,
                      f"PACK_{pack}_ADC", "GND", footprint=FOOTPRINT_C_SMALL)
        out.append((r_top, r_bot, c_f))
    refs["pack_sense"] = out


X_TAP_IN = GRID(266.7)    # the level-shift row, past the QUEUE_OVERFLOW divider (X_QO_DIV)


def _place_taps_in(sch, refs):
    """PLAN 2026-11-07 TASK 9: the two one-way taps, read. STEP_TAP and ARM_GATE_TAP are made
    on the sequencer sheet by one +3V3 SN74LVC3G34 (TI SCES366L; gen_juicer_sequencer.py
    _place_taps()), and each reaches its MCU pin here through a 1k series resistor:
    STEP_TAP -> STEP_TAP_MCU (PD2, pad 40, TIM3_ETR) and ARM_GATE_TAP -> ARM_GATE_TAP_MCU
    (PB14, pad 26). STEP itself never appears on this sheet (FORBIDDEN_NETS).

    No down-shift: the buffer runs from +3V3, this MCU's own VDD, so each pin sees 0 to VDD
    and never more. That is what lets firmware Task 14 put PB14's internal pull-down on (DS12991
    Rev 6 Table 21 note 2 forbids the internal pulls only above VDD + 0.3 V; parent spec
    Sec.6.4 (h)), and a 25-55k RPD (Table 48) against 1k costs a HIGH at most ~4 % of VDD:
    >= 0.96 x (VDD - 0.1 V), above VIH = 0.7 VDD (Table 48; the LVC's VOH >= VCC - 0.1 V at
    100 uA, SCES366L Sec.6.5).

    WHY THE RESISTOR. It is the boundary the sequencer sheet's own self_check() draws (no
    `_MCU` label there), and it limits what a firmware fault can do: a pin wrongly set as an
    output, driving against the buffer, sources or sinks 3.3 V / 1k = 3.3 mA, well inside the
    LVC's +-50 mA continuous output rating (SCES366L Sec.6.1). It is passive, so
    tests/test_netlist.py's walk crosses it and stops at the buffer's output pin. Its delay is
    1k x (CIO 5 pF, DS12991 Table 48, plus trace) ~ 15 ns, nothing against a 1 kHz STEP read on
    ETR in external clock mode 2, whose limit is RM0454 Rev 5 Sec.16.3.3 (p.451): "the maximum
    frequency which can be correctly captured by the counter is at most 1/4 of TIMxCLK
    frequency" (ETRP, after the ETPS prescaler; Sec.16.4.3 TIMx_SMCR.ETPS says the same). DS12991
    Table 62's fEXT <= fTIMxCLK / 2 is the CH1-CH4 limit and does not apply to ETR.
    """
    out = {}
    for k, tap in enumerate(("STEP_TAP", "ARM_GATE_TAP")):
        out[tap] = two_pin(sch, "Device", "R", "R", "1k", X_TAP_IN + k * SAT_DX,
                           Y_ROW_LEVEL_SHIFT, tap, f"{tap}_MCU", footprint=FOOTPRINT_R)
    refs["tap_series_r"] = out


X_STATUS = GRID(304.8)    # the MCU row, right of the MCU: isolator, decoupling, M8 receptacle
STATUS_ISO_VALUE = "ISO7710DWR"
STATUS_CONN_VALUE = "M8S-03PMMR-SF8001"
STATUS_ESD_VALUE = "TPD2E1B06DRLR"
STATUS_SCHOTTKY_VALUE = "BAT54C,215"  # common cathode; same data sheet as the sequencer's BAT54
STATUS_VCC2_CAP = "1uF 16V X7R"      # Murata GCM188R71C105KA64D; >= 10 V (re-review 1, N-2)
STATUS_SERIES_R = "1k"
TUBE_SWITCH_VALUE = "B3F-1002-G"
FOOTPRINT_SOT563 = "Package_TO_SOT_SMD:SOT-563"   # TI DRL0006A = JEDEC MO-293 UAAD
FOOTPRINT_SOT23_DIODE = "Package_TO_SOT_SMD:SOT-23"   # BAT54C (1 A1, 2 A2, 3 common K)


def _place_status_link(sch, refs):
    """PLAN 2026-11-07 TASK 10: the one-way, galvanically isolated status UART to the
    experiment computer. STATUS_TX_MCU (PA2, USART2_TX) -> ISO7710 IN; OUT -> STATUS_OUT_ISO
    -> 1k -> STATUS_TXD_ISO -> the M8 receptacle. The host side is powered by the USB-serial
    adapter's VCC pin through the cable: STATUS_VCC_ISO -> BAT54C -> STATUS_VCC2_ISO (VCC2), with
    GND_ISO the return. Nothing on this side reaches an MCU pin: the isolator is the only part
    between them, IN typed input and OUT output (tests/test_netlist.py), and the only part with
    pins on both sides (tests/test_supervisor_sheet.py).

    THE ISOLATOR: TI ISO7710DWR, data sheet SLLSER9E Rev. E (December 2024).
      - One channel, "1 Forward, 0 Reverse" (Table 7-1).
      - VCC1 and VCC2 each 2.25-5.5 V (Sec.5.3), independently: the box side runs on +3V3 and
        the host side on what the adapter's VCC pin gives, 3.3 V or 5 V, less the Schottky.
      - Default output HIGH, the UART idle level, in both cases the box can present
        (Table 7-2): "When VCC1 is unpowered, a channel output assumes the logic state based on
        the selected default option. Default is High for ISO7710 and Low for ISO7710F", and
        "When IN is open, the corresponding channel output goes to the default logic state" --
        which is PA2 from reset until firmware sets USART2 up (analog, no pull). Never order
        the F suffix. While VCC1 passes 1.7-2.25 V the output is undetermined (Table 7-2
        note 2), so a power-up or power-down can put one stray byte on the line.
      - Barrier: 5000 VRMS for 60 s (UL 1577), VIOWM 1500 VRMS / 2121 VDC, RIO > 10^12 ohm,
        CIO ~0.4 pF, CLR and CPG 8 mm (Sec.5.6, DW-16). Functional isolation is all this link
        needs (plan, Global Constraints); the rating is stated, not relied on for safety. It
        holds on the board only if no copper on any layer bridges between U57's pin rows
        (parent Sec.7.5, ISO-KO; main plan Task 12).
      - DW (SOIC-16 wide), not D (SOIC-8, 3000 VRMS): on 2026-12-06 DigiKey held 3953 of
        ISO7710DWR and none of ISO7710DR (hardware/part-selection.md Sec.11).
      - 0.1 uF across each side (Table 8-1); the host side's sits on VCC2, after the Schottky,
        and is 1 uF (below, THE VCC2 CAPACITOR).

    THE PANEL PINS (fix round 1, ruling F-R20, as R-L62 at the BNCs; parent Sec.7.5 IO-001).
    The receptacle is male, so with the cable off its pins are bare on the panel, and the
    isolator's side-2 pins rate HBM +-6 kV only (SLLSER9E Sec.5.2; its IEC +-8 kV is across the
    barrier, "with all pins on each side tied together"). All three parts sit on the isolated
    side and clamp to GND_ISO, never to GND or CHASSIS:
      - 1k from OUT to the TXD contact. It bounds the current an ESD event, a reversed cable or
        a 3.3 V-only host RX on a 5 V adapter can drive into OUT. At 115200 baud it costs
        nothing: with ~250 pF of cable and host input, tau ~0.25 us against an 8.68 us bit.
      - TI TPD2E1B06DRLR (SLVSC77D, Rev. D, April 2016), two channels of back-to-back diodes,
        IOA1-IOA2 (pins 1-5) and IOB1-IOB2 (pins 2-4) (p.1 schematic, Figure 13, Sec.6.3's VIO
        row), TXD and the cable's VCC to GND_ISO. Wired as its Routing Option 1 (Figure 13:
        ground on pins 1 and 4, lines on 2 and 5), so it clamps pin 5 (VCC) to pin 1 and pin 2
        (TXD) to pin 4. IEC 61000-4-2 +-10 kV contact, +-15 kV air (Sec.6.2),
        above ES-001's 8 kV; VRWM +-5.5 V and VBR 7-9.5 V (Sec.6.5), so a 5 V adapter (USB
        2.0 <= 5.25 V; a Type-C source's vSafe5V up to 5.5 V, exactly VRWM and still under VBR)
        never conducts it, and, being bidirectional, nor does a reversed cable (to -5.5 V). Leakage 10 nA max at 2.5 V and 0.85 pF typ (Sec.6.5): 10 uV across the 1k,
        and nothing at 115200. Within 10 mm of J12 (ES-001; main plan Task 12).
      - Nexperia BAT54C,215 (BAT54 series product data sheet Rev. 5, 5 October 2012, the one
        the sequencer's BAT54 cites; Table 2: 1 anode (diode 1), 2 anode (diode 2), 3 common
        cathode). Anode 1 on the cable's VCC, anode 2 on GND_ISO, the cathode on VCC2
        (re-review 1, N-3). A reversed cable puts VCC at -3.3 to -5.5 V against GND_ISO, and
        VCC2's absolute minimum is -0.5 V (SLLSER9E Sec.5.1). Diode 1 is then reverse-biased
        (VR 30 V, Table 5) and passes only its leakage (Table 7: IR <= 2 uA at 25 V, 25 C; Fig 2:
        ~25 uA at 5 V, 85 C); diode 2 carries that leakage and holds VCC2 at its forward drop,
        <= ~0.16 V (Fig 1: ~0.16 V at 0.1 mA, 25 C, its lowest plotted current; ~0.06 V at
        85 C) -- a documented clamp, not the isolator's internal junction. In use diode 2 is
        reverse-biased by VCC2 (<= 5.5 V against VR 30 V) and leaks sub-uA (Fig 2, 25 C).
        THE COST, VCC2: ICC2 <= 1.2 mA at 3.3 V and at 2.5 V, DC and up to 1 Mbps (SLLSER9E
        Sec.5.12 and 5.14), plus <= 0.1 mA allowed for the host's input. VF at 1.3 mA <= 329 mV
        at 25 C (Table 7: 320 mV at 1 mA, 400 mV at 10 mA, log-interpolated), and Fig 1's typical
        curves fall ~1.5 mV/C at 1 mA between 25 and 85 C, so <= ~352 mV at the 10 C floor of
        the lab's 25 +- 15 C (parent Sec.6.4's temperature basis; Fig 1 has no curve below
        25 C, so the cold figure is extrapolated). From a 3.3 V adapter at its -10 % (2.97 V,
        SLLSER9E's own 3.3 V table's lower bound): VCC2 >= 2.97 - 0.352 = 2.62 V, 0.37 V above
        the 2.25 V minimum (Sec.5.3).
        THE COST, VOH: at VCC2 2.62 V the 2.5 V table applies, VOH >= VCC2 - 0.2 V at -1 mA
        (Sec.5.13); the host's input draws far less, and 0.1 mA through the 1k is 0.1 V, so the
        host sees >= 2.62 - 0.2 - 0.1 = 2.32 V. ASSUMED host VIH: 0.7 x its own I/O supply, the
        CMOS figure, with that supply the adapter's VCC pin (the interface note says to take
        VCC from the adapter's I/O-level supply) -- 0.7 x 2.97 = 2.08 V, a 0.24 V margin. The
        margin grows with the supply: VOH_host - VIH = 0.3 x Vadapter - 0.65 V.
      - THE VCC2 CAPACITOR, 1 uF 16 V X7R 0603, Murata GCM188R71C105KA64D (reference sheet
        GCM188R71C105KA64-04A, specifications as of 8 April 2026), not the 0.1 uF Table 8-1
        asks (re-review 1, N-2). With the cable off the island is unpowered. A strike that enters
        at pad 1 charges this capacitor through diode 1 until the array's VCC channel conducts,
        at VBR 7-9.5 V -- above VCC2's 6 V absolute maximum -- and nothing but VCC2 itself
        discharges it. 8 kV on IEC 61000-4-2's 150 pF is 1.2 uC: 12 V on 0.1 uF, <= 1.2 V on
        1 uF (<= 2.4 V even at half its value from DC bias, which the reference sheet's Sec.5
        warns of but does not plot for this part). Rated 16 V (voltage proof 250 %, item 21),
        IR > 500 ohm.F (item 19: > 500 Mohm, nA from the adapter). Hot-plug: 1 uF to 5.5 V is
        5.5 uC; at diode 1's IFSM of 600 mA (Table 5, square wave < 10 ms) that is 9 us, three
        decades inside the rating's 10 ms, and an RC charge's integral of i^2 (C.V^2/2R, 3e-6
        A^2.s at 5 ohm) is under a thousandth of 600 mA for 10 ms (3.6e-3 A^2.s). The adapter
        sees an ordinary 1 uF load.

    WHAT IT COSTS THE BATTERY (parent spec Sec.7.4; the form Task 5b used). ICC1 at 3.3 V
    (Sec.5.12): 0.5 mA typ / 1.2 mA max with IN HIGH, 1.6 / 2.4 mA with IN LOW. +3V3 is a linear
    LDO off VBAT, so the pack supplies the same current, at ~7.4 V:
      - idle (HIGH), box ON, cable attached or not: 0.5 mA typ, 3.7 mW, 0.06 % of the 0.88 A
        average draw (1.2 mA, 8.9 mW, 0.14 % max) -- about 25 s of a 12-13 h runtime;
      - 115200 baud with the 1 s heartbeat: a 208-byte line is 18 ms, LOW for under ~60 % of
        it, so ~1 % LOW duty: +0.01 mA, no visible change;
      - the busiest legal traffic, a line every 50 ms: ~22 % LOW, 0.74 mA typ / 1.46 mA max,
        5.5 / 10.8 mW, 0.08 / 0.17 %;
      - TX stuck LOW (a fault): 1.6 / 2.4 mA, 0.27 % at most.
    The host side's ICC2, the Schottky and the clamp are paid by the adapter, not the pack.

    THE CONNECTOR: Amphenol LTW M8S-03PMMR-SF8001, an M8 3-pin male panel receptacle, 90 deg
    PCB mount, front-side nut, metal shield, nut and ground legs (drawing M8S-XXPMMR-SF8001
    Rev C, 2022-12-19). The shell and nut clamp the enclosure wall at the point of entry, so the
    cable's braid meets the enclosure there as each BNC shell does: footprint pad "SH" (the two
    ground legs) -> CHASSIS. GND_ISO touches neither CHASSIS nor GND; with the box floating, a
    mains-earthed laptop on the cable must leave GND-to-CHASSIS at R13's 1 Mohm (parent Sec.12).

    PINOUT, FROM THE DRAWING. "Pin Assignments Front View" numbers the 3P insert 3 upper-left, 1
    upper-right, 4 bottom. The drawing's views of the mounted part show that insert turned
    180 deg on the board: the front view (zone E, legs at the bottom) has the narrow pair on top
    where the 4P assignment view has the wide pair; the back view (zone E7) and the section view
    (zone C5) put the narrow (upper) pair's legs on the far row; and the 4P PCB layout's far row
    (+1.95 mm) has the narrow 2.15 mm spacing. So in 3P the lone far hole, pad 2, is contact 4,
    and seen from the face with the board below, pad 1 (KiCad -y) is contact 1 and pad 3 contact
    3 (Task 10 review 1, which settled it from both drawings). Pad 1 = contact 1 (brown) =
    STATUS_VCC_ISO, pad 2 = contact 4 (black) = STATUS_TXD_ISO, pad 3 = contact 3 (blue) =
    GND_ISO -- the M8 sensor convention, and the mirror of the cordset's female front view
    (M8S-XXBFFM-SL7DXX Rev F p.2: 4 top, 3 left, 1 right). The cut end is still beeped to
    J12's pads before it is wired, as bench confirmation (parent Sec.12).

    THE BOOT LOADER (AN2606 Rev 71 Table 106, Figure 63). On an empty flash, or after a reset
    until the next power cycle, the loader sets PA2 to USART2_TX, push-pull with pull-up: the
    line idles HIGH. It transmits nothing until it receives 0x7F on USART2_RX, PA3, which is
    ABD_OUT_MCU. PA3 idles HIGH, and drops LOW in each QUIET window (QUIET turns +5V_ABD, and
    with it ABD_OUT's only pull-up, off: _place_abd05()), which PRIME and PURGE can cause even in
    the loader (ARM_SW is LOW there, so no reward dose runs). No plausible QUIET pattern forms
    0x7F -- that needs a LOW of length T followed exactly 8T later by another -- and anything
    the loader then sends is 8E1 ACK bytes, never a line that starts JUICER and carries a valid
    CRC-8. So the host sees silence, and its 2500 ms rule calls the box unplugged or dead.
    """
    u = sch.next_ref("U")
    pins = sch.place("wl-juicer", "ISO7710DW", u, STATUS_ISO_VALUE, X_STATUS, Y_ROW_MCU,
                     footprint=FOOTPRINT_SOIC16W,
                     extra_props={"Description": "Status link isolator, one-way box -> host; "
                                                 "default output HIGH (never ISO7710F)"})
    side = {"3": "+3V3", "1": "GND", "7": "GND", "4": "STATUS_TX_MCU",
            "14": "STATUS_VCC2_ISO", "9": "GND_ISO", "16": "GND_ISO", "13": "STATUS_OUT_ISO"}
    for num, pin_obj in pins.items():
        px, py = pin_pos(X_STATUS, Y_ROW_MCU, pin_obj)
        if num in side:
            sch.label(side[num], px, py)
        else:
            sch.no_connect(px, py)
    c_box = two_pin(sch, "Device", "C", "C", "100nF", X_STATUS - SAT_DX, Y_ROW_MCU,
                    "+3V3", "GND", footprint=FOOTPRINT_C_SMALL)
    c_host = two_pin(sch, "Device", "C", "C", STATUS_VCC2_CAP, X_STATUS + SAT_DX, Y_ROW_MCU,
                     "STATUS_VCC2_ISO", "GND_ISO", footprint=FOOTPRINT_C_SMALL)

    j = sch.next_ref("J")
    x_j = X_STATUS + 2 * SAT_DX
    jp = sch.place("Connector_Generic_Shielded", "Conn_01x03_Shielded", j, STATUS_CONN_VALUE,
                   x_j, Y_ROW_MCU, footprint=FOOTPRINT_M8_3P,
                   extra_props={"Description": "Status link, M8 3-pin: pad 1 VCC_ISO (contact 1, "
                                               "brown), pad 2 TXD (contact 4, black), pad 3 GND_ISO "
                                               "(contact 3, blue), per drawing Rev C; shell to "
                                               "CHASSIS"})
    for num, net in (("1", "STATUS_VCC_ISO"), ("2", "STATUS_TXD_ISO"), ("3", "GND_ISO"),
                     ("SH", "CHASSIS")):
        px, py = pin_pos(x_j, Y_ROW_MCU, jp[num])
        sch.label(net, px, py)

    # Fix round 1 (ruling F-R20): the series R, the reverse-cable Schottky and the ESD array.
    r_tx = two_pin(sch, "Device", "R", "R", STATUS_SERIES_R, X_STATUS + SAT_DX,
                   Y_ROW_MCU + SAT_DY, "STATUS_OUT_ISO", "STATUS_TXD_ISO", footprint=FOOTPRINT_R)
    d = sch.next_ref("D")
    x_d, y_d = X_STATUS + SAT_DX, Y_ROW_MCU - SAT_DY
    dp = sch.place("Diode", "BAT54C", d, STATUS_SCHOTTKY_VALUE, x_d, y_d,
                   footprint=FOOTPRINT_SOT23_DIODE,
                   extra_props={"Description": "Status link VCC2: series guard (A1) and reverse "
                                               "clamp to GND_ISO (A2) (Nexperia BAT54 Rev. 5)"})
    for num, net in (("1", "STATUS_VCC_ISO"), ("2", "GND_ISO"), ("3", "STATUS_VCC2_ISO")):
        px, py = pin_pos(x_d, y_d, dp[num])
        sch.label(net, px, py)
    esd = sch.next_ref("D")
    x_e, y_e = x_j, Y_ROW_MCU - SAT_DY
    ep = sch.place("wl-juicer", "TPD2E1B06", esd, STATUS_ESD_VALUE, x_e, y_e,
                   footprint=FOOTPRINT_SOT563,
                   extra_props={"Description": "Status link panel-pin ESD, TXD and VCC to "
                                               "GND_ISO; within 10 mm of J12 (ES-001)"})
    for num, net in (("2", "STATUS_TXD_ISO"), ("5", "STATUS_VCC_ISO"), ("1", "GND_ISO"),
                     ("4", "GND_ISO")):
        px, py = pin_pos(x_e, y_e, ep[num])
        sch.label(net, px, py)
    for num in ("3", "6"):
        px, py = pin_pos(x_e, y_e, ep[num])
        sch.no_connect(px, py)

    # The host side's supply arrives through J's passive contacts and the Schottky, so ERC needs
    # to be told VCC2 and GND_ISO are driven (kicad_sch.py power_flag()); nothing on the board
    # drives either. STATUS_VCC_ISO carries no power pin, so it needs none.
    sch.power_flag("STATUS_VCC2_ISO", X_STATUS + 3 * SAT_DX, Y_ROW_MCU - SAT_DY)
    sch.power_flag("GND_ISO", X_STATUS + 3 * SAT_DX, Y_ROW_MCU + SAT_DY)

    refs["status_iso_u"] = u
    refs["status_decouple_c"] = [c_box, c_host]
    refs["status_conn_j"] = j
    refs["status_protection"] = {"series_r": r_tx, "schottky": d, "esd": esd}


def _place_tube_reset(sch, refs):
    """PLAN 2026-11-07 TASK 10: the recessed tube-reset button. TUBE_RESET_SW: 10k to +3V3,
    100nF to GND, a tactile switch to GND; it reaches PB15 (pad 27, TUBE_RESET_N) through 1k.
    Pressed reads LOW, which is Task 4's tube_reset_pressed_from_level(); a broken wire reads
    HIGH, released. 10k x 100nF = 1 ms against the switch's 5 ms bounce and the firmware's
    2000 ms hold. Pressed it draws 3.3 V / 10k = 0.33 mA, and nothing released.

    THE 1k (review 1, M-9; fitted by ruling): an operator touches the switch with the lid open,
    so an ESD event there lands on the RC node. The 100nF stays at the switch and the 1k bounds
    what reaches the pin. It costs nothing in level: the input-leakage rows of DS12991
    Table 48 that _place_abd05() quotes are 150-600 nA max, under 0.6 mV across 1k.

    THE SWITCH: Omron (now Aratas) B3F-1002-G, 6 x 6 mm through-hole, 4.3 mm, 1.76 N, GOLD
    contacts (catalogue A070-E1-08, "Ratings/Characteristics"): rated 100 uA to 50 mA at
    3-24 VDC for the B3F-G, so 0.33 mA at 3.3 V is inside the rating. The silver B3F-1000 is
    rated from 1 mA and is not used. Bounce 5 ms max; -25 to +70 C (the interior is allowed
    66 C, parent Sec.5). It sits inside the lid, reachable only with the lid open, so it cannot
    be pressed by accident or by the animal: the main plan's Task 12 (floorplan) and Task 14
    (chassis) place it (firmware plan Task 17 carries the note).
    """
    y = Y_ROW_MCU + 2 * SAT_DY
    r = two_pin(sch, "Device", "R", "R", "10k", X_STATUS, y, "+3V3", "TUBE_RESET_SW",
                footprint=FOOTPRINT_R)
    c = two_pin(sch, "Device", "C", "C", "100nF", X_STATUS + SAT_DX, y, "TUBE_RESET_SW", "GND",
                footprint=FOOTPRINT_C_SMALL)
    sw = two_pin(sch, "Switch", "SW_Push", "SW", TUBE_SWITCH_VALUE, X_STATUS + 2 * SAT_DX, y,
                 "TUBE_RESET_SW", "GND", footprint=FOOTPRINT_TACT_6MM)
    r_pin = two_pin(sch, "Device", "R", "R", "1k", X_STATUS + 3 * SAT_DX, y, "TUBE_RESET_SW",
                    "TUBE_RESET_N", footprint=FOOTPRINT_R)
    refs["tube_reset"] = (r, c, sw, r_pin)


# Step 9j: Keystone THM miniature test points (catalogue M65p56, "THM TEST POINTS - COLOR
# KEYED": 5000 red, 5001 black; mounting hole .040 in (1.0 mm), the stock footprint's drill).
FOOTPRINT_TP_KEYSTONE = "TestPoint:TestPoint_Keystone_5000-5004_Miniature"
BENCH_TP_VALUE, BENCH_GND_TP_VALUE = "5000", "5001"
BENCH_SERIES_R = "1k"


def _place_bench_tp(sch, refs):
    """STEP 9J: the bench timing test point. Firmware Task 13 review 1 found that three IWDG bench
    rows (firmware plan Task 13's, which Task 13 adds to spec Sec.12) -- gate-sample-to-kick, kick-to-kick, and the deliberate hang -- time
    a GPIO toggle on a logic analyser, and that no spare pad was brought out. A debug build
    toggles PD0 (pad 38, TP_BENCH_MCU) at the gate's sample and at the kick; it reaches TP_BENCH,
    a red Keystone 5000 loop, through 1k, and a black Keystone 5001 loop on GND sits beside it
    for the probe's ground. Placed last on this, the last sheet, so no existing refdes moves.

    THE PIN. PD0: I/O, FT, no note and no additional (ADC) function (DS12991 Rev 6 Table 12,
    p.33); AF0 EVENTOUT, AF1 SPI2_NSS, AF2 TIM16_CH1 (Table 16, p.37) -- not TIM3 (STEP), not
    TIM14 (the time base), no USART. An analog input at reset ("Upon reset, all I/Os are set as
    analog inputs, unless otherwise specified", Table 11 note, p.30; RM0454 GPIOx_MODER resets
    port D to all-analog) and absent from AN2606 Rev 71 Table 106, so the boot loader leaves it
    there too: until firmware drives it, TP_BENCH floats and nothing else sees it. Port D holds
    no safety output (they are all on ports A and B), so a debug write cannot touch one.

    WHY 1k, NOT 100R. The resistor is there for a probe that slips. DS12991 Table 19 (p.40)
    caps the current any I/O sources, and any non-FT_f I/O sinks, at 15 mA. A slip onto GND
    with the pin HIGH puts VDD across the resistor: 100R allows ~33 mA, over that limit; 1k
    allows <= 3.5 mA at +3V3's top. A slip onto +5V with the pin LOW sinks 5 mA through 1k,
    and PD0 is FT, so 5 V on the pad itself is inside Table 18. Against a logic analyser's
    ~10 pF input, 1k is a ~10 ns time constant, nothing against the millisecond figures the
    rows record. 1k 0603 is already on this sheet (the taps, the tube reset).

    A PROBE GROUND EARTHS THE BOX. A mains-powered analyser's ground clipped to the GND loop
    joins GND to earth, as an SWD probe does; the floating-box row of Sec.12 forbids both
    during that row. The timing rows do not need the box floating.
    """
    y = Y_ROW_MCU + 3 * SAT_DY
    r = two_pin(sch, "Device", "R", "R", BENCH_SERIES_R, X_STATUS, y, "TP_BENCH_MCU", "TP_BENCH",
                footprint=FOOTPRINT_R)
    tps = []
    for k, (net, value, desc) in enumerate((
            ("TP_BENCH", BENCH_TP_VALUE, "Bench timing toggle (PD0 via 1k), red loop; "
                                         "probe-accessible on the assembled board"),
            ("GND", BENCH_GND_TP_VALUE, "Probe ground for TP_BENCH, black loop, beside it"))):
        ref = sch.next_ref("TP")
        x = X_STATUS + (k + 1) * SAT_DX
        pins = sch.place("Connector", "TestPoint", ref, value, x, y,
                         footprint=FOOTPRINT_TP_KEYSTONE, extra_props={"Description": desc})
        px, py = pin_pos(x, y, pins["1"])
        sch.label(net, px, py)
        tps.append(ref)
    refs["bench_tp"] = {"series_r": r, "tp": tps[0], "gnd_tp": tps[1]}


# The panel switches and their headers (_place_panel_leads()). Molex Micro-Fit 3.0: polarised,
# latching shells. J13 is the dual-row 2 x 2 and J14 the single-row 1 x 3, so neither plug fits
# the other, nor the JST VH, PH and XH shells of J1/J3 and J6-J8, nor the bare pin headers J9-J11.
FOOTPRINT_MICROFIT_2X2 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical"
FOOTPRINT_MICROFIT_1X3 = "Connector_Molex:Molex_Micro-Fit_3.0_43650-0315_1x03_P3.00mm_Vertical"
PANEL_PB_VALUE = {"PRIME": "PRIME panel switch (momentary, forward)",
                  "PURGE": "PURGE panel switch (momentary, reverse)"}
PANEL_SERIES_R, PANEL_FILTER_C = "470", "1nF"
PANEL_VCELL_R, PWR_SW_PULLUP = "10k", "100k"


def _place_panel_leads(sch, refs):
    """TASK 12 FIX ROUND 1 (owner's decision, 2026-12-12): PRIME, PURGE and power on the panel.
    Placed last on the last sheet, so no existing reference moves.

    PRIME AND PURGE. J13 brings two panel push-buttons (SW8 PRIME, SW9 PURGE, off-board) in
    parallel with the bench buttons SW4 and SW5. The sequencer sheet is untouched: its 10k
    pull-ups R51/R52 still hold PRIME_RAW and PURGE_RAW HIGH, and U30's Schmitt inputs still
    read them. Per lead, from the panel inwards:
      * D12, one TPD2E1B06 (both channels), at J13: a finger strikes the actuator, and the lead
        is an antenna beside the motor leads;
      * 470R in series. Held, the node sits at 5 V x 470 / 10.47k = 0.22 V, under the HCT14's
        0.5 V minimum VT- and U38's 1.35 V VIL;
      * 1 nF on the node. With the 10k it is a 10 us filter: 20 pF of coupling from an 8.45 V
        motor edge moves the node by 0.17 V instead of most of the edge.
    The 1 nF makes PURGE_RAW release over ~10 us, slower than the 500 ns the SN74HC74 asks of its
    inputs. U38's /SD is level-sensitive and idempotent: extra assertions while it releases set a
    flip-flop that is already set, and its /R (PARK) stays HIGH until the rotor parks, long after.

    POWER. SW1 (power sheet) is a panel toggle on J14: pin 1 GND (the ON throw), pin 2 PWR_SW
    (the common), pin 3 VCELL_SW (the OFF throw). GND and VCELL are not neighbours.
      * 10k from VCELL to VCELL_SW. A VCELL lead shorted to GND, or a switch that briefly bridges
        its throws, passes 0.85 mA instead of opening a pack's fuse.
      * 100k from PWR_SW to VCELL. Without it a cut lead leaves PWR_SW open and Q1 wherever its
        gate capacitor drifts; with it ANY cut power lead turns the box OFF. It costs 85 uA while
        the box is on and nothing while it is off.
    No clamp on these two: the toggle's metal body is bolted to the wall, so a strike on the lever
    goes to CHASSIS; PWR_SW meets Q1's gate through 100k and 110 nF; VCELL_SW meets VCELL through
    10k.

    SINGLE LEAD FAULTS are tabled in the design spec, Sec.7.3, and checked in
    tests/test_panel_leads.py.
    """
    y = Y_ROW_MCU + 4 * SAT_DY
    out = {}

    j13 = sch.next_ref("J")
    jp = sch.place("Connector_Generic", "Conn_01x04", j13, "PRIME/PURGE panel leads",
                   X_STATUS, y, footprint=FOOTPRINT_MICROFIT_2X2,
                   extra_props={"Description": "To the panel push-buttons SW8 and SW9: 1 PRIME, "
                                               "2 GND, 3 PURGE, 4 GND"})
    for num, net in (("1", "PRIME_PNL"), ("2", "GND"), ("3", "PURGE_PNL"), ("4", "GND")):
        sch.label(net, *pin_pos(X_STATUS, y, jp[num]))
    out["j_buttons"] = j13

    j14 = sch.next_ref("J")
    x = X_STATUS + SAT_DX
    jp = sch.place("Connector_Generic", "Conn_01x03", j14, "Power switch panel leads", x, y,
                   footprint=FOOTPRINT_MICROFIT_1X3,
                   extra_props={"Description": "To the panel power switch SW1: 1 GND (ON throw), "
                                               "2 PWR_SW (common), 3 VCELL_SW (OFF throw)"})
    for num, net in (("1", "GND"), ("2", "PWR_SW"), ("3", "VCELL_SW")):
        sch.label(net, *pin_pos(x, y, jp[num]))
    out["j_power"] = j14

    esd = sch.next_ref("D")
    x = X_STATUS + 2 * SAT_DX
    ep = sch.place("wl-juicer", "TPD2E1B06", esd, STATUS_ESD_VALUE, x, y, footprint=FOOTPRINT_SOT563,
                   extra_props={"Description": "Panel-lead ESD, PRIME and PURGE to GND; at J13"})
    for num, net in (("2", "PRIME_PNL"), ("5", "PURGE_PNL"), ("1", "GND"), ("4", "GND")):
        sch.label(net, *pin_pos(x, y, ep[num]))
    for num in ("3", "6"):
        sch.no_connect(*pin_pos(x, y, ep[num]))
    out["esd"] = esd

    for k, (name, row) in enumerate((("PRIME", y + SAT_DY), ("PURGE", y + 2 * SAT_DY))):
        r = two_pin(sch, "Device", "R", "R", PANEL_SERIES_R, X_STATUS, row, f"{name}_PNL",
                    f"{name}_RAW", footprint=FOOTPRINT_R)
        c = two_pin(sch, "Device", "C", "C", PANEL_FILTER_C, X_STATUS + SAT_DX, row,
                    f"{name}_RAW", "GND", footprint=FOOTPRINT_C_SMALL)
        sw = sch.next_ref("SW")
        x = X_STATUS + 2 * SAT_DX
        sp = _place_off_board(sch, "Switch", "SW_Push", sw, PANEL_PB_VALUE[name], x, row,
                              extra_props={"Description": f"On the panel, on J13; in parallel with "
                                                          f"the bench button {'SW4' if not k else 'SW5'}"})
        sch.label(f"{name}_PNL", *pin_pos(x, row, sp["1"]))
        sch.label("GND", *pin_pos(x, row, sp["2"]))
        out[name.lower()] = {"series_r": r, "filter_c": c, "switch": sw}

    x = X_STATUS + 3 * SAT_DX
    out["vcell_r"] = two_pin(sch, "Device", "R", "R", PANEL_VCELL_R, x, y + SAT_DY, "VCELL",
                             "VCELL_SW", footprint=FOOTPRINT_R)
    out["pullup_r"] = two_pin(sch, "Device", "R", "R", PWR_SW_PULLUP, x, y + 2 * SAT_DY, "VCELL",
                              "PWR_SW", footprint=FOOTPRINT_R)
    refs["panel_leads"] = out


def _place_preset_interface(sch, refs):
    """Stage 4: PRESET_DATA down-shifted into the MCU. PRESET_CLK and PRESET_LOAD are the
    MCU's own outputs INTO the sequencer sheet's 74HC165 chain (Task 7's own docstring:
    "~PL=PRESET_LOAD, CP=PRESET_CLK -- BOTH newly consumed contract nets" on that sheet,
    i.e. driven from here) -- both cross the same 3.3V-into-5V-HC gap this sheet's whole
    level-shifter stage exists for, so they are placed there (_place_level_shifters()),
    not here, to keep every up-shifted signal's pull-down/inverter bookkeeping in one
    place.

    PRESET_DATA is the near 74HC165 stage's own Q7 -- "the one wire the supervisor reads"
    (Task 7's own docstring) -- a bare +5V CMOS shift-register output, so it takes the
    same down_shift() every other 5V source on this sheet uses; no fail-safe pull-up is
    added here (unlike ABD_OUT) because an idle/undriven shift register has no
    "unsafe-if-absent" reading to converge on -- it is read only synchronously with
    PRESET_CLK/PRESET_LOAD pulses the MCU itself issues, so there is no interval where a
    floating PRESET_DATA could be mistaken for a real bit.

    VALIDATION AND ANNOUNCEMENT of the shifted-in preset word are Task 9b's own job
    (`preset_is_legal()`, `config_frame()` in wl_juicer/supervisor.py -- not this sheet):
    this stage's only job is to make the three wires real and level-safe.
    """
    down_shift(sch, X_PRESET_DIV, Y_ROW_PRESET, "PRESET_DATA", "PRESET_DATA_MCU")


def _place_level_shifters(sch, refs):
    """Stage 5: the seven MCU-driven signals that cross into Task 6/7's +5V 74HC-family
    logic, plus the two remaining bare +5V sources this sheet reads (DOSE_ACTIVE,
    QUEUE_OVERFLOW) -- everything the module docstring's "THE VOLTAGE-DOMAIN FINDING"
    section explains, gathered in one stage because every net here is a bare cross-sheet
    contract net with no connector of its own to hang the function off instead.

    TWO SN74HCT04 PACKAGES, 10 OF 12 UNITS USED, TWO TIED OFF (same "spare units tied
    off, unused input to GND, output no_connect" convention gen_juicer_drive.py's own
    _place_phase_sequencer() uses for its 74HC86 package's own 4th unit). THE COUNT WAS
    11-OF-12 UNTIL TASK 9c, 9-OF-12 UNTIL TASK 5d; it is 10-of-12 now, and this paragraph is
    the accounting the brief asked to be kept honest against what is actually placed:

    Package 1 (u_lvl1): unit1=QUEUE_OVERFLOW_CLR_N (1 stage -- idle HIGH-when-undriven is
    what this signal's OWN name requires), unit2=PRESET_LOAD (1 stage -- Task 7's own
    sequencer sheet already pulls this to +5V, "idle=shift mode"), unit3=CFG_PULSE (1
    stage -- Task 6's own R6 already pulls this to +5V, "idle-HIGH baseline"),
    units4+5=ARM_SW (2 stages, cascaded -- disarmed-by-default requires idle LOW), unit6
    spare (tied off).

    Package 2 (u_lvl2): units1+2=QUIET_SW (2 stages -- not-forcing-quiet-by-default
    requires idle LOW), units3+4=PRESET_CLK (2 stages -- Task 7's own sequencer sheet
    already pulls this to GND, "idle LOW"), unit5=QUIET -> QUIET_N (TASK 5d: not an MCU
    shifter -- the inversion in front of Q3's gate drive on the power sheet, see the comment
    at its placement), unit6 SPARE (tied off).

    TASK 9c REMOVED THE DOSE_PULSE UP-SHIFTER that used to occupy units 5+6 of package
    2. Those two stages were the mechanism by which MCU pin PB10 reached the witness
    mux's armed-state data input -- i.e. the mechanism by which a hung, wrong or hostile
    supervisor could forge a complete, well-formed dose pulse with the rotor stationary.
    DOSE_PULSE is now produced on sequencer.kicad_sch from the encoder
    (gen_juicer_sequencer.py's _place_witness()). Task 6's own R5 (100k, DOSE_PULSE ->
    GND) stays where it is: it is now a trivial load on a real 74HC74 push-pull output
    rather than the only thing defining the net, but that sheet is not this task's to
    change.

    ONE REMAINING CONSUMED NET, NOT TWO. DOSE_ACTIVE's own down-shift divider is gone
    too -- see _MCU_PIN_MAP. QUEUE_OVERFLOW keeps its divider: it is a latched fault
    flag the supervisor must read to know whether to keep asserting
    QUEUE_OVERFLOW_CLR_N, and nothing downstream of it can cause a dose.

    See up_shift_inverting()/up_shift_noninverting()'s own docstrings for the arithmetic
    and for why the 100k pull-down on every one of these seven pre-shifter nodes is not
    optional.

    DOSE_ACTIVE and QUEUE_OVERFLOW are the two remaining CONSUMES entries that are bare
    +5V 74HC-family outputs read by this sheet's MCU -- down_shift() (no fail-safe
    pull-up needed; neither has an "absent reads unsafe" requirement the way ABD_OUT
    does: DOSE_ACTIVE is read only to know a dose is in flight, and QUEUE_OVERFLOW is
    read only to know whether to keep asserting QUEUE_OVERFLOW_CLR_N -- an undriven read
    of either just means "nothing to report", not a hazard).
    """
    u_lvl1 = sch.next_ref("U")
    up_shift_inverting(sch, u_lvl1, X_LVL1, Y_ROW_LEVEL_SHIFT + 0 * GATE_DY, 1,
                        "QUEUE_OVERFLOW_CLR_N_MCU", "QUEUE_OVERFLOW_CLR_N")
    up_shift_inverting(sch, u_lvl1, X_LVL1, Y_ROW_LEVEL_SHIFT + 1 * GATE_DY, 2,
                        "PRESET_LOAD_MCU", "PRESET_LOAD")
    up_shift_inverting(sch, u_lvl1, X_LVL1, Y_ROW_LEVEL_SHIFT + 2 * GATE_DY, 3,
                        "CFG_PULSE_MCU", "CFG_PULSE")
    up_shift_noninverting(sch, u_lvl1, X_LVL1, Y_ROW_LEVEL_SHIFT + 3 * GATE_DY, 4, 5,
                           "ARM_SW_MCU", "ARM_SW_MID", "ARM_SW")
    pins6 = sch.place("74xx", "74HCT04", u_lvl1, "74HCT04", X_LVL1,
                       Y_ROW_LEVEL_SHIFT + 5 * GATE_DY, unit=6, footprint=FOOTPRINT_SOIC14)
    ax, ay = pin_pos(X_LVL1, Y_ROW_LEVEL_SHIFT + 5 * GATE_DY, pins6["13"])
    sch.label("GND", ax, ay)
    yx, yy = pin_pos(X_LVL1, Y_ROW_LEVEL_SHIFT + 5 * GATE_DY, pins6["12"])
    sch.no_connect(yx, yy)
    pwr1_y = Y_ROW_LEVEL_SHIFT + 6 * GATE_DY
    pwr1 = sch.place("74xx", "74HCT04", u_lvl1, "74HCT04", X_LVL1, pwr1_y, unit=7, footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_LVL1, pwr1_y, pwr1["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_LVL1, pwr1_y, pwr1["14"])
    sch.label("+5V", vx, vy)
    # FIX ROUND 1 -- decouple() places its cap at (x-SAT_DX, y); calling it at
    # Y_ROW_LEVEL_SHIFT (unit1's own row) coincided EXACTLY with up_shift_inverting()'s
    # own pull-down resistor for unit1 (also placed at x-SAT_DX, same y), merging "+5V"
    # and "QUEUE_OVERFLOW_CLR_N_MCU" onto one point -- caught by kicad-cli sch erc's own
    # multiple_net_names + pin_to_pin warnings, not by inspection. Placed at the power
    # unit's own row instead, where nothing else in this package reaches.
    lvl1_c = decouple(sch, X_LVL1, pwr1_y, supply="+5V")

    u_lvl2 = sch.next_ref("U")
    up_shift_noninverting(sch, u_lvl2, X_LVL2, Y_ROW_LEVEL_SHIFT + 0 * GATE_DY, 1, 2,
                           "QUIET_SW_MCU", "QUIET_SW_MID", "QUIET_SW")
    up_shift_noninverting(sch, u_lvl2, X_LVL2, Y_ROW_LEVEL_SHIFT + 2 * GATE_DY, 3, 4,
                           "PRESET_CLK_MCU", "PRESET_CLK_MID", "PRESET_CLK")
    # TASK 9c: units 5 and 6 used to be the DOSE_PULSE up-shifter -- the two 74HCT04
    # stages that carried MCU pin PB10 onto the witness mux's armed-state data input.
    # Removed, not repointed.
    # TASK 5d: unit 5 is now QUIET's inverter for Q3's gate drive on the power sheet
    # (gen_juicer_power.py _place_sensor_rail()): QUIET -> QUIET_N -> a 47k into the 2N3904
    # that pulls Q3's gate to GND. It is NOT an MCU shifter -- QUIET is the sequencer's own
    # 74HC32 output, 5 V CMOS (TI SCLS200F: VOH >= 4.4 V, VOL <= 0.1 V at 4.5 V), well clear
    # of the HCT input's 2.0/0.8 V. It sits here because this package had the spare and
    # already carries QUIET_SW, the supervisor's own request for quiet. Its input is a CMOS
    # gate input, so it adds no path from QUIET back to anything: the supervisor reached
    # QUIET before (QUIET_SW -> U27) and reaches nothing new (tests/test_netlist.py).
    # No 100k pull-down here, unlike the seven MCU shifters: QUIET always has a push-pull
    # driver on the same +5V, and with +5V absent the inverter cannot source anyway.
    inv_unit(sch, u_lvl2, X_LVL2, Y_ROW_LEVEL_SHIFT + 4 * GATE_DY, 5, "QUIET", "QUIET_N")
    # Unit 6 stays spare: tied off with the same unused-input convention every other spare
    # gate on this project uses.
    spare_y = Y_ROW_LEVEL_SHIFT + 5 * GATE_DY
    spins = sch.place("74xx", "74HCT04", u_lvl2, "74HCT04", X_LVL2, spare_y, unit=6, footprint=FOOTPRINT_SOIC14)
    ax, ay = pin_pos(X_LVL2, spare_y, spins["13"])
    sch.label("GND", ax, ay)
    yx, yy = pin_pos(X_LVL2, spare_y, spins["12"])
    sch.no_connect(yx, yy)
    pwr2_y = Y_ROW_LEVEL_SHIFT + 6 * GATE_DY
    pwr2 = sch.place("74xx", "74HCT04", u_lvl2, "74HCT04", X_LVL2, pwr2_y, unit=7, footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_LVL2, pwr2_y, pwr2["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_LVL2, pwr2_y, pwr2["14"])
    sch.label("+5V", vx, vy)
    lvl2_c = decouple(sch, X_LVL2, pwr2_y, supply="+5V")  # see FIX ROUND 1 note above u_lvl1

    # TASK 9c: the DOSE_ACTIVE down-shift divider that used to sit at X_DA_DIV is gone
    # -- see _MCU_PIN_MAP's own comment for why a 33k resistor from an MCU pin to a net
    # that feeds GATED_STEP is a path and not a nicety.
    down_shift(sch, X_QO_DIV, Y_ROW_LEVEL_SHIFT, "QUEUE_OVERFLOW", "QUEUE_OVERFLOW_MCU")

    refs["level_shift_u"] = [u_lvl1, u_lvl2]
    refs["level_shift_decouple_c"] = [lvl1_c, lvl2_c]


_MCU_PIN_MAP = {
    # power
    "4": "+3V3",   # VBAT -- no separate RTC coin-cell backup on this board; tied to +3V3
    "5": "+3V3",   # VREF+ -- tied to the digital supply; VBAT_SENSE is a coarse battery
                   # check, not a precision measurement, so no separate filtered reference
                   # is spent on it
    "6": "+3V3",   # VDD
    "7": "GND",    # VSS
    "10": "MCU_NRST",
    # analog
    "11": "VBAT_ADC",           # PA0
    # STEP 9e: per-pack readings, reporting only (_place_pack_sense()). PA1 is FT_ea: its
    # switchable analog-switch booster diode must stay disabled (DS12991 Rev 6 Table 48 puts
    # leakage at 5uA with it enabled). Both taps are live while the MCU is unpowered, at
    # <= 8.45V/4 = 2.11V: within FT_xx's VDD + 4.0V (Table 18), no positive injection on FT
    # (Table 19 note 3). An OPEN bottom 10k would put >4V on an unpowered pin (plan O-2).
    "12": "PACK_A_ADC",         # PA1, ADC_IN1
    "18": "PACK_B_ADC",         # PA7, ADC_IN7
    # TASK 9c: PA1/PA2 (ENCODER_A_MCU / ENCODER_B_MCU) and PB12 (DOSE_ACTIVE_MCU) were
    # deliberately UNASSIGNED (Step 9e has since given PA1 to PACK_A_ADC, a battery tap with
    # no path to the witness or step chain), alongside PB10 (DOSE_PULSE_MCU). Each of the four sat one
    # 33k divider resistor away from a net in the witness or step chain, and a resistor
    # is a two-terminal, bidirectional part: with the encoder unplugged, an MCU pin
    # driving ENCODER_A_MCU HIGH would pull ENCODER_A to ~3.3V through 33k with nothing
    # opposing it, which is a forged quadrature edge into the onset detector. High
    # impedance is not physical disconnection (spec Sec.4.3), so the taps are removed
    # rather than argued to be harmless. Left unassigned; not repurposed in this task.
    # ABD05
    "14": "ABD_OUT_MCU",        # PA3 (down-shifted)
    # PLAN 2026-11-07 TASK 8: ABD_IN moved off PA8 (pad 28), which has no USART function at
    # all (DS12991 Rev 6 Table 13, p.35: MCO, SPI2_NSS, TIM1_CH1, EVENTOUT), onto PB6, USART1_TX
    # on AF0 (Table 14, p.36), FT_f (Table 12, p.34). USART1, not USART2: in the system-memory
    # boot loader (an empty flash, DS12991 Sec.3.5) USART2 listens on PA2/PA3 and PA3 is
    # ABD_OUT_MCU, while PB6 is only I2C1_SCL there; and ABD-IN is the sensor's own boot-mode
    # UART for ~1 s after each power-on (parent spec Sec.6.4 (e)), so it stays off any pin
    # the MCU's boot loader transmits on. AN2606 Rev 71 Table 106 (p.256): in the loader PB6
    # is I2C1_SCL, "open-drain pull-up mode" -- the internal pull-up DS12991 Table 21 note 2
    # forbids above VDD + 0.3V, which a powered ABD05's 10k pull-up to +5V_ABD exceeds. Only
    # in an empty-flash boot and only with the sensor fitted: an ABD05 precondition (parent
    # spec Sec.6.4). Every USART TX alternative (PA2, PA9) gets a loader pull-up too.
    "45": "ABD_IN",             # PB6 -- USART1_TX (AF0), direct (see _place_abd05())
    # float switch / bypass link
    "15": "FLOAT_RAW",          # PA4
    "16": "AIR_SENSOR_BYPASS",  # PA5
    # DIP preset shift register (PRESET_DATA down-shifted; CLK/LOAD up-shifted)
    "17": "PRESET_DATA_MCU",    # PA6
    # Pads 33/34 are "PA11 [PA9]" and "PA12 [PA10]": PA11 and PA12 at reset, PA9/PA10 only
    # after SYSCFG_CFGR1.PA11_RMP/PA12_RMP is set (DS12991 Rev 6 Table 12 note 4, p.34;
    # RM0454 Rev 5 Sec.7.1.1, pp.191-192, reset value 0). The firmware sets no remap.
    "33": "PRESET_CLK_MCU",     # PA11 at reset, plain GPIO output; no remap
    "34": "PRESET_LOAD_MCU",    # PA12 at reset, plain GPIO output; no remap
    # produced, up-shifted
    "19": "ARM_SW_MCU",                 # PB0
    "20": "QUIET_SW_MCU",               # PB1
    "21": "QUEUE_OVERFLOW_CLR_N_MCU",   # PB2
    # RULING F-R18 (Task 8 review 1, I-1): CFG_PULSE_MCU moved off PB11 (pad 23). The
    # system-memory boot loader makes PB11 I2C2_SDA, "open-drain pull-up mode" (AN2606 Rev 71
    # Table 106, p.257); RPU 25-55k (DS12991 Table 48) against R100's 100k holds the pin at
    # 2.05-2.80V, a guaranteed HCT HIGH, so CFG_PULSE went LOW and the witness read "armed,
    # healthy, idle" with no firmware running. PB12 (pad 24, FT_a, Table 12) is not in
    # Table 106. Rule (hardware/mcu/stm32g030c8_pins.json "rules"): no MCU output whose idle
    # level is load-bearing sits on a pad the loader configures; tests/test_supervisor_sheet.py
    # enforces it. (Task 9c left PB12 unassigned when it removed the DOSE_ACTIVE divider tap;
    # the tap, not the pad, was the hazard, and no divider returns with this label.)
    "24": "CFG_PULSE_MCU",              # PB12
    # consumed, down-shifted
    "25": "QUEUE_OVERFLOW_MCU",  # PB13
    # PLAN 2026-11-07 TASK 9: the one-way taps, on the pins Task 8 reserved (hardware/
    # part-selection.md Sec.10.3). Both are +3V3 levels from the sequencer sheet's SN74LVC3G34,
    # through a 1k series resistor each (_place_taps_in()); neither pad is in AN2606 Rev 71
    # Table 106, so the boot loader leaves both at reset (analog, no pull).
    "40": "STEP_TAP_MCU",        # PD2, TIM3_ETR on AF1 (Table 16): external clock mode 2
    "26": "ARM_GATE_TAP_MCU",    # PB14, plain GPIO input; FT_f
    # PLAN 2026-11-07 TASK 10, on the pins Task 8 reserved. PA2 is a pad the boot loader
    # configures (USART2_TX, push-pull with pull-up; AN2606 Rev 71 Table 106): ruling F-R18's rule
    # does not bind it, because no idle level of a report line arms, announces or clears
    # anything, and the line idles HIGH there (_place_status_link()). PB15 is not in Table 106.
    "13": "STATUS_TX_MCU",       # PA2, USART2_TX on AF1 (Table 13), into the ISO7710's IN
    "27": "TUBE_RESET_N",        # PB15, plain GPIO input: 1k from TUBE_RESET_SW (10k up, switch down)
    # STEP 9J (firmware Task 13 review 1): a debug toggle for the IWDG bench rows, timed on a
    # logic analyser. PD0 is FT, no ADC, AFs EVENTOUT/SPI2_NSS/TIM16_CH1 only (DS12991 Rev 6
    # Table 12 p.33, Table 16 p.37), analog at reset (Table 11 note), absent from AN2606
    # Table 106; port D carries no safety output, so a debug write can never touch one.
    "38": "TP_BENCH_MCU",        # PD0, plain GPIO output: 1k to TP_BENCH (_place_bench_tp())
    # SWD (standard ARM Cortex-M pin assignment on every STM32 part -- not part-specific)
    "35": "MCU_SWDIO",          # PA13
    "36": "MCU_SWCLK",          # PA14 (also BOOT0; see _place_mcu())
    # RESERVED BY PLAN 2026-11-07 TASK 8 (hardware/part-selection.md Sec.10 has the table and
    # citations): pads 40 PD2 and 26 PB14 were placed by Task 9, pads 13 PA2 and 27 PB15 by
    # Task 10, above; pad 38 PD0 by Step 9j. QUIET_TAP_MCU: deferred with the ABD05
    # (2026-12-05); no pad reserved.
    # Pads 29 and 32 stay unused: DS12991 Rev 6 Table 12 lists them as PA9 and PA10 (FT_f),
    # the installed symbol as no_connect "NC/PA9"/"NC/PA10", and the owner's rule is to use
    # only what the documents agree on.
}


def _place_mcu(sch, refs):
    """Stage 6: the supervisor MCU. STM32G030C8Tx, LQFP48 -- placed by its own real name,
    no substitution needed (`74HCT04`-style extract_symbol() confirms it exists directly
    in this machine's installed MCU_ST_STM32G0 library). Real pin NUMBERS and NAMES below
    were extracted from that same installed symbol via unit_pins() before writing this
    function (not typed from memory/a marketing pinout diagram) -- see
    _place_annotations() NOTE6 for the verification index this belongs to.

    3.3V, per the brief ("STM32G0 or RP2040, 3.3V"). This part's own real symbol carries a
    SINGLE VDD/VSS pair (pins 6/7) plus VBAT (pin4, RTC/backup-domain supply -- tied to
    +3V3 here since this board has no separate coin-cell backup) and VREF+ (pin5, ADC
    reference -- also tied to +3V3: VBAT_SENSE is a coarse battery-level check, not a
    precision measurement, so no separate filtered reference is spent on it).

    EVERY PIN THIS SHEET NEEDS IS ASSIGNED IN _MCU_PIN_MAP ABOVE, TO A REAL, CONFIRMED-
    PRESENT PHYSICAL PIN NUMBER -- 29 of 48 used since Step 9j (28 at firmware Task 10, 26 at Step 9e, 24
    before; the SWD pair included), the rest no_connect()'d. PADS 33/34, CORRECTED AT PLAN 2026-11-07 TASK 8: they are "PA11 [PA9]"
    and "PA12 [PA10]" in DS12991 Rev 6 Table 12 (p.34) -- PA11 and PA12 at reset, and PA9/
    PA10 only once SYSCFG_CFGR1.PA11_RMP/PA12_RMP is set (note 4; RM0454 Rev 5 Sec.7.1.1,
    pp.191-192, both bits reset to 0). The firmware sets no remap, so PRESET_CLK is PA11
    and PRESET_LOAD is PA12, plain GPIO outputs. (This docstring said 33/34 behave as
    PA9/PA10 -- an option byte that does not exist; review N-5.) Pads 29 and 32 stay
    unused: Table 12 lists them as PA9 and PA10 (FT_f), the installed symbol as
    no_connect "NC/PA9"/"NC/PA10", and the documents disagree.

    ALTERNATE FUNCTIONS, SETTLED AT TASK 8 against DS12991 Rev 6 Tables 13-17 and
    transcribed, pad by pad, into hardware/mcu/stm32g030c8_pins.json (tests/
    test_supervisor_sheet.py reads it). ABD_IN is on PB6, USART1_TX (AF0); PA8, the
    provisional pin, has no USART function. Every other assigned pin is a plain digital
    level or an ADC input; the pins later tasks need (a second USART TX, a timer external
    clock, plain inputs) are reserved in _MCU_PIN_MAP's closing comment.

    RESET STATE (Task 8). Every I/O this sheet assigns except PA13/PA14 comes out of reset
    as an analog input: high impedance, no pull (DS12991 Table 11 note; RM0454 Sec.6.4.1/
    6.4.4: GPIOx_MODER resets to 0xEBFF FFFF on port A and 0xFFFF FFFF elsewhere, GPIOx_PUPDR
    to 0x2400 0000 on port A -- PA13's pull-up and PA14's pull-down only -- and 0 elsewhere).
    So until firmware drives them, ARM_SW_MCU (PB0) and the other up-shifted outputs float,
    and each one's 100k pull-down (up_shift_inverting()/up_shift_noninverting()) sets its
    idle level: ARM_SW LOW, disarmed. PA14 is also BOOT0, but the pin is consulted only when
    the nBOOT_SEL option bit is 0 (RM0454 Sec.2.5, Table 7, p.51). ST ships the user option
    bytes at 0xDFFF E1AA (RM0454 Sec.3.4, p.64-65): nBOOT_SEL = 1, nBOOT0 = 1, nBOOT1 = 1, so
    the boot area comes from the nBOOT0 bit (main flash) and SWCLK on PA14 cannot select it.
    An empty flash still boots the system-memory loader (the EMPTY check, RM0454 Sec.2.5),
    and so does every system reset after the first programming until a power cycle or
    OBL_LAUNCH (the EMPTY flag is updated only at option-byte loading). AN2606 Rev 71 Table
    106 (pp.256-257) lists what the loader configures: PA9/PA10 (USART1) and PA2/PA3 (USART2)
    as alternate push-pull with pull-up, PB6/PB7 (I2C1) and PB10/PB11 (I2C2) as open-drain
    with pull-up. Nothing else. PB0 (ARM_SW_MCU), PB2 (QUEUE_OVERFLOW_CLR_N_MCU), PB12
    (CFG_PULSE_MCU, moved off PB11 by ruling F-R18), PB1, PA11 and PA12 stay analog with no
    pull, so every load-bearing idle level holds in the loader too: the witness reads FAULT.
    The pads the loader touches are marked "boot_loader" in hardware/mcu/
    stm32g030c8_pins.json.

    NRST: pulled up 10k to +3V3 (standard practice; no supervisor/brownout IC added --
    VBAT_SENSE's own low-battery inhibit, read in firmware, is what this design already
    uses to keep the box from arming into a failing rail, per the brief's own arming-
    conditions note; a second, silicon-level brownout circuit would duplicate that
    without changing the board's own behaviour).

    SWD (PA13/PA14 -- the standard ARM Cortex-M debug pin assignment on every STM32 part,
    not something specific to this one): a bare 4-pin header (+3V3, SWDIO, SWCLK, GND) so
    firmware can be loaded at all. Not asked for explicitly in the brief, but a board with
    no way to program its own MCU is not a real board -- same category of "obviously
    needed, not scope creep" as the decoupling caps below.
    """
    mcu_ref = sch.next_ref("U")
    pins = sch.place("MCU_ST_STM32G0", "STM32G030C8Tx", mcu_ref, "STM32G030C8Tx",
                      X_MCU, Y_ROW_MCU, footprint=FOOTPRINT_MCU,
                      extra_props={"Description": "Supervisor MCU -- inhibit-only: no "
                                                   "connection to STEP/DIR/WITNESS_OUT"})
    for num, pin_obj in pins.items():
        px, py = pin_pos(X_MCU, Y_ROW_MCU, pin_obj)
        if num in _MCU_PIN_MAP:
            sch.label(_MCU_PIN_MAP[num], px, py)
        else:
            sch.no_connect(px, py)

    two_pin(sch, "Device", "R", "R", "10k", X_MCU_NRST, Y_ROW_MCU - SAT_DY,
            "+3V3", "MCU_NRST", footprint=FOOTPRINT_R)
    mcu_c1 = decouple(sch, X_MCU, Y_ROW_MCU, supply="+3V3")
    mcu_c2 = two_pin(sch, "Device", "C", "C", "1uF", X_MCU_NRST, Y_ROW_MCU + SAT_DY,
                      "+3V3", "GND", footprint=FOOTPRINT_C_BULK)

    swd_ref = sch.next_ref("J")
    swd_pins = sch.place("Connector_Generic", "Conn_01x04", swd_ref, "SWD",
                          X_MCU_SWD, Y_ROW_MCU, footprint=FOOTPRINT_PINHDR_4,
                          extra_props={"Description": "SWD programming header -- +3V3, "
                                                       "SWDIO, SWCLK, GND"})
    swd_map = {"1": "+3V3", "2": "MCU_SWDIO", "3": "MCU_SWCLK", "4": "GND"}
    for num, net in swd_map.items():
        px, py = pin_pos(X_MCU_SWD, Y_ROW_MCU, swd_pins[num])
        sch.label(net, px, py)

    refs["mcu_u"] = mcu_ref
    refs["mcu_decouple_c"] = [mcu_c1, mcu_c2]
    refs["swd_conn_j"] = swd_ref


def _place_annotations(sch):
    """The brief's own explicit demand, repeated for the encoder, the ABD05 table, the
    bypass cost and the arming conditions: "Annotate" means on the rendered sheet
    (sch.text()), not only in this generator's own Python docstrings -- so every verbatim
    quote below is placed here even though the placement functions above already carry
    the same reasoning for a future maintainer reading the generator instead of the
    schematic.
    """
    y = note_block(sch, [
        "SENSORS AND SUPERVISOR SHEET (Task 9) -- the last schematic sheet. Rotor",
        "encoder witness, ABD05 air-in-line sensor slot, reservoir float switch, air-",
        "sensor bypass link, VBAT_SENSE divider, DIP-preset readback interface, and the",
        "supervisor MCU that arbitrates all of it.",
        "",
        "THE PROPERTY THIS SHEET MUST NOT BREAK: the supervisor MCU can only ever INHIBIT",
        "a dose. It has no path to generate one, and -- TASK 9c -- no path to REPORT one",
        "either. This sheet's own MCU has NO electrical connection to STEP, DIR,",
        "WITNESS_OUT, DOSE_PULSE, DOSE_ACTIVE or any encoder channel; self_check() in the",
        "generator asserts that none of those strings appears anywhere in this file's own",
        "rendered output, and tests/test_netlist.py proves the stronger claim it cannot",
        "-- that no MCU pin REACHES any of them through components and nets.",
        "",
        "WHAT TASK 9c REMOVED FROM THIS SHEET, AND WHY IT MATTERED: DOSE_PULSE was",
        "produced here, from MCU pin PB10 through two 74HCT04 stages, straight onto the",
        "witness mux's armed-state input. A supervisor that simply lowered PB10 on",
        "schedule forged a complete, well-formed dose pulse with the rotor stationary,",
        "and with no lick detector anywhere in this design nothing could contradict it.",
        "Design spec Sec.4.3 requires that driver to be PHYSICALLY DISCONNECTED in the",
        "armed state. It is now: DOSE_PULSE comes from the encoder, on",
        "sequencer.kicad_sch. The rotor encoder connector went with it (the supervisor",
        "does not read the encoder any more), and so did the DOSE_ACTIVE tap, whose own",
        "33k divider put an MCU pin one resistor from a net that feeds STEP.",
        "",
        "CONTRACT_NETS produced (4): ARM_SW, QUIET_SW, QUEUE_OVERFLOW_CLR_N, CFG_PULSE.",
        "Consumed (15): +5V_ABD, +3V3, VBAT_SENSE, QUEUE_OVERFLOW, PRESET_CLK,",
        "PRESET_DATA, PRESET_LOAD, +5V, GND, QUIET (Task 5d: inverted here into QUIET_N",
        "for Q3's gate drive -- a cross-sheet label, not a contract net), PACK_A_SENSE,",
        "PACK_B_SENSE, STEP_TAP, ARM_GATE_TAP, CHASSIS (firmware Task 10: the status M8's",
        "shell). `ARM` itself is Task 7's own AND-gate output and never appears on this sheet.",
        "",
        "House idiom, identical to every sibling sheet: a global label at every pin's own",
        "exact coordinate; two pins share a net iff their labels match; no wires drawn.",
    ], X_NOTE, Y_NOTE1)

    y = note_block(sch, [
        "THE ROTOR ENCODER IS NO LONGER ON THIS SHEET (Task 9c). It moved, connector and",
        "all, to sequencer.kicad_sch, because the supervisor no longer reads it and the",
        "logic that does -- the witness generator -- has to sit with STEP and",
        "DOSE_ACTIVE. See that sheet's NOTE10 and _place_witness()'s own docstring.",
        "",
        "Why it moved rather than staying and being tapped twice: a second consumer is",
        "only harmless if it is genuinely separate, and a resistive divider is not. With",
        "the encoder unplugged, an MCU pin driving the divider's own midpoint HIGH would",
        "pull ENCODER_A to roughly 3.3V through 33k with nothing opposing it -- a forged",
        "quadrature edge into the onset detector. High impedance is not physical",
        "disconnection (design spec Sec.4.3), so the tap was removed, not defended.",
        "",
        "WHAT THE PREVIOUS RETRACTION LEFT OPEN IS NOW CLOSED. FIX ROUND 1 retracted a",
        "claim that dose completion 'decodes A/B against the known PPR' -- no such number",
        "is knowable from this board, because the AMT112S's resolution is programmed over",
        "TX_ENC+/RX_ENC+ serial pins that are not on the connector. The mechanism that",
        "replaces it is the INDEX (Z) channel: 'one pulse per 360 degree rotation'",
        "regardless of PPR (Same Sky NEMA11-AMT112S datasheet rev 1.03 dated 09/12/2024,",
        "p.2 'INCREMENTAL CHARACTERISTICS'), landed as pin 5 of the widened Encoder_5W",
        "connector. STEPS_PER_REVOLUTION=200 (spec Sec.4.2) remains the STEPPER MOTOR's",
        "own full-step count -- a different counting unit on the same shaft, still not a",
        "stand-in for the encoder's PPR, and still not used as one.",
    ], X_NOTE, y)

    # Task 5d fix round 1 kept the plan's quotation verbatim and added its correction by
    # widening the lines, not the block. (The old 12-line cap went with the fixed note pitch.)
    y = note_block(sch, [
        "THE ABD05 SLOT, DESIGNED FOR ABSENCE. ABD_OUT gets a pull-up to +5V_ABD -- this one resistor is the whole",
        "fail-safe (the plan, verbatim; CORRECTED below):",
        '"ABD-OUT: liquid = L, air = H, and the sensor\'s own cyclic self-test reports internal error as H too. With',
        "this pull-up, absent / unpowered / disconnected / broken-cable also read H. Every failure mode converges on",
        "the same unsafe state and the arming rule is one comparison. Do not replace this with a pull-down or a",
        'presence-detect input."',
        "CORRECTION (Task 5d): 'unpowered' is FALSE, and 'absent' holds only while +5V_ABD is up. QUIET now turns Q3",
        "off (power sheet NOTE8) for each dose + ~50ms guard; the pull-up's rail is then dead and ABD_OUT reads LOW =",
        "LIQUID, fitted or absent (if ABD-IN clamps to the sensor's supply, PA3 may sit near 1.4V: undefined). Until",
        "firmware design goal 7 lands (QUIET tap + always-on pull-up), the supervisor can read 'liquid' while unpowered.",
        "ABD-IN routes to the supervisor's UART (direct, no shifter -- see NOTE7): the UART receive line in the sensor's",
        "default Mode 0, so interface-mode configuration and commanded self-test stay reachable without a board change.",
    ], X_NOTE, y)

    y = note_block(sch, [
        "THE AIR-SENSOR BYPASS IS A PHYSICAL LINK, NEVER SOFTWARE. What it costs",
        "(verbatim):",
        "",
        '"With the bypass set, a dose pulse means \'the rotor completed a revolution\' and',
        "no longer 'and the line was liquid'. For wl-expcontroller the dose count",
        "degrades from volume delivered to revolutions completed. The float switch is",
        "upstream of the pump and cannot see an air-locked delivery line, so nothing else",
        'covers this."',
        "",
        "With the shunt set, the supervisor ignores ABD_OUT, arms anyway, and clears the",
        "capability flag in the configuration announcement (Task 9b) so the degraded",
        "semantics reach the recorded data.",
    ], X_NOTE, y)

    y = note_block(sch, [
        "ARMING CONDITIONS -- ON THE SHEET (verbatim):",
        "",
        '"Powers up in FAULT and stays there until armed. ARM_SW requires: ABD_OUT low',
        "(or the bypass link set), reservoir above the float switch, a DIP preset that is",
        "a whole number of revolutions in 1-4, and VBAT_SENSE above the low-battery",
        "inhibit threshold -- which sits ABOVE the pack's BMS cutoff, so the box refuses",
        "to arm before the +5V rail can fall out of regulation mid-dose. A flat pack must",
        'fault, not brown out."',
        "",
        "Since Step 9e no pack BMS cutoff is specified: NP-F protection is vendor-claimed",
        "only (design spec Sec.5.4), so the threshold above is the supervisor's own floor --",
        "off below 6.70V, on at 6.90V (ruling F-R17), rested, at VBAT. VBAT_ADC = VBAT/4 -- the exact",
        "3-resistor ratio including the power sheet's own upstream 10k (_place_float_bypass_",
        "vbat()'s docstring has the arithmetic; NOT a negligible perturbation on this 30k",
        "divider). 6.70V reads 1.675V; less the 135mV dose increment it is 6.565V >= 6.4V, with",
        "the reading's own error (143.9mV worst case at <=40C, <=1000h; part-selection.md Sec.10.6) inside it.",
    ], X_NOTE, y)

    y = note_block(sch, [
        "THE VOLTAGE-DOMAIN FINDING THIS TASK MADE (module docstring has the full",
        "reasoning): the brief specifies a 3.3V MCU; every sibling sheet's logic runs at",
        "+5V. Two real, fetched datasheets confirmed a real, checkable problem rather",
        "than a vague worry -- SONOTEC ABD05 Rev 4.7L (2024-01-30): ABD-OUT is '5V logic,",
        "TTL, push-pull'. Same Sky NEMA11-AMT112S combo sheet, p.2: the encoder is also",
        "5V CMOS (VDD 4.5-5.5V, output high >=VDD-0.1V). Both get a plain resistive",
        "divider (down_shift(), 33k/47k as of FIX ROUND 1 -- was 33k/56k, no cap) into the",
        "MCU -- so do PRESET_DATA, DOSE_ACTIVE and QUEUE_OVERFLOW, the project's own",
        "ordinary 74HC-family outputs. The divider's real ceiling traces to Task 5's own",
        "TPS7A4501 LDOs (this board's actual +5V/+5V_ABD range), not to the encoder's own",
        "generic 4.5-5.5V acceptable-supply spec -- see down_shift()'s own docstring.",
        "",
        "The REVERSE direction is real too: a 3.3V CMOS HIGH does not reliably clear",
        "standard 74HC's own V_IH(min)=0.7*VCC=3.5V at VCC=5V -- invisible to ERC, which",
        "checks pin-type compatibility, never voltage compatibility. ARM_SW, QUIET_SW,",
        "QUEUE_OVERFLOW_CLR_N, PRESET_CLK, PRESET_LOAD, DOSE_PULSE and CFG_PULSE each",
        "cross through one or two SN74HCT04 stages (TTL-compatible input, 5V CMOS",
        "output) before reaching 5V-domain logic -- the same real part (SN74HCT14D)",
        "Task 7's own shared Schmitt package already substitutes onto a 74HC14 root",
        "symbol, extended here rather than invented.",
        "",
        "REAL-DATASHEET VERIFICATION INDEX, THIS TASK:",
        "  - SONOTEC SONOCHECK ABD05.xx Technical Data Sheet, Revision 4.7L, 2024-01-30",
        "    (sonotecusa.com) -- p.4 electrical spec table (ABD-IN/ABD-OUT ratings,",
        "    shield note), p.1 revision block (matches part-selection.md's own citation).",
        "  - Same Sky NEMA11-AMT112S combo datasheet, rev 1.03 2024-09-12",
        "    (sameskydevices.com/cuidevices.com) -- p.2 'AMT112S ENCODER ELECTRICAL' and",
        "    'INCREMENTAL CHARACTERISTICS' tables (part-selection.md Sec.3.1 fetched the",
        "    same PDF for the motor half only; this is the encoder half it left open).",
        "  - 74HCT04 and STM32G030C8Tx: confirmed present, by their own real names, in",
        "    this machine's installed 74xx.kicad_sym / MCU_ST_STM32G0.kicad_sym via",
        "    extract_symbol()/unit_pins() before use -- no Value-override substitution",
        "    needed for either, unlike 74HC14/SN74HCT14D.",
        "  - FIX ROUND 1 adds: TI 'TPS7A45xx...LDO Regulators', SLVS720F, ti.com --",
        "    Sec.7.5 VADJ/IADJ, Sec.8.3.1 Eq.1. ST 'STM32G030x6/x8', DS12991 Rev 1,",
        "    st.com (via academic mirror) -- Table 12 pin type, Table 18/48 voltage",
        "    limits and VIH. See down_shift()'s own docstring for how each is used.",
        "  - FIX ROUND 2 adds: ST 'STM32G030x6/x8', DS12991 Rev 3 (April 2020) -- st.com",
        "    itself again would not complete a fetch this round either, so this is a",
        "    mirror too (m5stack.oss-cn-shenzhen.aliyuncs.com, a third-party module",
        "    vendor's own CDN, disclosed rather than upgraded silently). Table 11 FT",
        "    legend, Table 12 I/O structure column (supersedes FIX ROUND 1's Rev 1",
        "    reading -- that column was blank there for every pin, not evidence of a",
        "    non-FT finding), Table 21 general operating conditions (the MCU's 3.6V is",
        "    a recommended ceiling, not the absolute max), Table 48 leakage current.",
        "    TI SLVS720F Sec.7.5 re-read: IADJ has no 'Full range' row, 25C-only.",
        "  - TASK 11 (BOM lock) supersedes both mirrors: ST's own DS12991 Rev 6 (June 2025)",
        "    confirms Table 12's FT pins, Table 18's FT_xx maximum and",
        "    Table 21's 3.6V ceiling (hardware/procurement-check.md Sec.6, with pages).",
    ], X_NOTE, y)

    y = note_block(sch, [
        "PART SUBSTITUTIONS: none this task -- every real part (74HCT04, STM32G030C8Tx,",
        "the Task-4-built ABD05/Encoder connectors) is placed by its own real name.",
        "",
        "OPEN ITEMS, FLAGGED RATHER THAN GLOSSED OVER:",
        "  - ABD_IN is driven directly from the MCU's 3.3V UART TX with no level shifter",
        "    (_place_abd05() has the worked margin against ABD-IN's own real H>=3.0V",
        "    rating). This is the one MCU-driven signal into the 5V domain not run",
        "    through a shifter; correct by this sheet's own reasoning, not yet bench-",
        "    confirmed (Task 16 bench item, same honesty class as every other unmeasured",
        "    margin this project flags rather than hides). FIX ROUND 1 added a Hi-Z",
        "    case (reset/boot/left-as-input) built on PA8 being NOT 5V-tolerant, clamping",
        "    through an ESD diode to +3V3 at roughly 150uA. FIX ROUND 2 RETRACTS that:",
        "    a newer ST revision (DS12991 Rev 3; ST's own Rev 6, read at Task 11, agrees)",
        "    shows PA8 IS FT (5V-tolerant) -- Rev 1's blank field was unpopulated, not a",
        "    finding. No clamp event likely occurs at all; PA8 simply sees +5V_ABD",
        "    directly, well inside its own real absolute max (VDD+4.0V). See",
        "    _place_abd05()'s own docstring for the re-derivation.",
        "  - CLOSED AT FIRMWARE PLAN TASK 8: ABD_IN moved from PA8 (no USART function,",
        "    DS12991 Rev 6 Table 13) to PB6 = USART1_TX, AF0 (Table 14), FT_f; the FT",
        "    reasoning above holds for PB6. Pads 33/34 are PA11/PA12 at reset (Table 12",
        "    note 4; RM0454 SYSCFG_CFGR1 PA11_RMP/PA12_RMP = 0) and no remap is set. Every",
        "    pad's AFs are in hardware/mcu/stm32g030c8_pins.json.",
        "  - CLOSED AT TASK 9c: the encoder's own Z (index) channel is now landed, as pin",
        "    5 of wl-juicer:Encoder_5W, on sequencer.kicad_sch. Its TX_ENC+/RX_ENC+/MCLRB",
        "    configuration lines are still not on this board, so a given unit's PPR and",
        "    its zero position are still not electrically readable here. NARROWED AGAIN AT",
        "    TASK 9c FIX ROUND 2: the ZERO POSITION no longer matters at all -- the index",
        "    park moves the ROTOR to the INDEX after every prime, so the encoder's zero may",
        "    sit anywhere on the circle (sequencer NOTE10 retracts the old instruction in",
        "    full). ONE COMMISSIONING REQUIREMENT REMAINS, >= 96 PPR, and it is still not",
        "    readable from this board.",
        "  - down_shift()'s own 33k/47k divider (FIX ROUND 1 -- was 33k/56k) gives",
        "    2.65-3.27V at the MCU pin across this board's own real 4.71-5.35V source",
        "    range (traced to Task 5's LDOs, not the encoder's generic 4.5-5.5V spec) --",
        "    clear of both the MCU's real V_IH(min) (~2.42-2.45V, ST DS12991 Table 48)",
        "    and, FIX ROUND 2 correction, its real FT absolute-max V_IN (VDD+4.0V, ST",
        "    DS12991 Table 18 -- these pins are FT, not the non-FT 'any other pin' row",
        "    FIX ROUND 1 used; ~7.2V, not a fixed 4.0V). See down_shift()'s own",
        "    docstring for the full worked margin both ends, and for why the dividers",
        "    stay despite the FT reading (belt-and-braces, three independent reasons).",
        "  - CLOSED AT TASK 5b: TI's own TPS7A4501 datasheet (SLVS720F Sec.8.3.1)",
        "    specifies an ADJ-pin bias current (25C MAX 7uA, no separate full-range row",
        "    per Sec.7.5; 7uA used as a conservative stand-in) that adds IADJ x (top",
        "    resistor) to VOUT, and recommends the bottom feedback resistor under",
        "    ~4.17k. Task 5 used 10.0k there, which put +5V/+5V_ABD's worst-case high",
        "    at ~5.49V (14mV under the encoder's 5.5V) and +3V3's at ~3.58V (19mV",
        "    inside the MCU's 3.6V RECOMMENDED ceiling, DS12991 Table 21; ~420mV under",
        "    its 4.0V absolute max, Table 18 -- two different tables). Task 5b resized",
        "    all three dividers in gen_juicer_power.py (4.02k bottom, ratios kept):",
        "    worst-case highs now ~5.35V and ~3.50V.",
        "  - CLOSED AT TASK 5c: the ABD05's own +5.0V +-0.2V. After 5b, +5V_ABD read",
        "    4.81-5.35V at U3's pin, with F1's drop unbudgeted. U3 now senses +5V_ABD",
        "    after F1 through a 0.1% 3.36k/1.07k divider: 4.853-5.190V at J8, and 4.811V",
        "    low at the sensor's own pin with its pigtail TRIMMED TO <= 0.5m (NOTE8, a",
        "    build requirement), at AWG32 and a 40C conductor. See gen_juicer_power.py",
        "    _place_sensor_rail() and the power sheet's NOTE7.",
        "",
        "QUEUE_OVERFLOW_CLR_N idles HIGH whenever this sheet's MCU is absent, hung, or",
        "mid-reset (up_shift_inverting()'s own pull-down default) -- a hung or absent",
        "supervisor leaves the overflow fault standing rather than silently clearing it,",
        "matching Task 7's own naming of this net (active-low, idle-HIGH by contract).",
    ], X_NOTE, y)

    # TASK 5c fix rounds 2-3 -- the build requirement assembly must find next to J8, and
    # the crimp finding Task 11's BOM lock must act on.
    y = note_block(sch, [
        "BUILD REQUIREMENT, J8 / ABD05 SENSOR PIGTAIL (Task 5c; Jake's decision 2026-11-07):",
        "  1. Cut the ABD05's fixed 1m pigtail to <= 0.5m.",
        "  2. Re-terminate it into J8's mating JST XH 5-way housing (J8 = B5B-XH-A land).",
        "  3. Mount the sensor within 0.5m of J8.",
        "  4. Keep the offcut: design spec Sec.12 measures it -- 2 x installed length x ohm/m",
        "     (4-wire, 20-25C) must be <= 0.71 ohm; at 0.5m, ohm/m <= 0.71.",
        "FOR TASK 11 (BOM LOCK): JST XH crimp contacts are rated ONLY DOWN TO AWG30 -- per DigiKey,",
        "SXH-002T-P0.6 is AWG26-30 and SXH-001T-P0.6 is AWG22-28. If the offcut shows a conductor",
        "thinner than AWG30 (ohm/m well above AWG30's 0.34; AWG32 reads ~0.54), the contact/connector",
        "choice MUST CHANGE, and J8's footprint with it. J8 is unchanged until the pigtail is measured.",
        "WHY: U3 regulates +5V_ABD at J8 pin 1, so the mated contacts and the pigtail come off the",
        "ABD05's 4.80V floor at its 60mA. SONOTEC gives no gauge, only 'approx. Ø3' (Rev 4.7L p.5).",
        "At AWG32 and a 40C conductor: 1m misses by 24mV, 0.65m holds by 0.8mV, 0.5m by 11.2mV (4.811V).",
        "AWG34 misses even at 0.5m (by 9.4mV), so the offcut check stays. Then measure +5V_ABD at",
        "J8 on every board (Sec.12). gen_juicer_power.py _place_sensor_rail() has the arithmetic.",
    ], X_NOTE, y)

    # PLAN 2026-11-07 TASK 10 -- what assembly and the bench must find next to the status M8.
    note_block(sch, [
        "STATUS LINK (firmware Task 10): one-way, galvanically isolated UART to the experiment computer.",
        "  STATUS_TX_MCU (PA2, USART2_TX) -> ISO7710DWR IN; OUT -> STATUS_OUT_ISO -> 1k -> STATUS_TXD_ISO",
        "  -> M8. The host side is powered by the USB-serial adapter's VCC (its I/O-level supply, 3.3V or",
        "  5V): STATUS_VCC_ISO -> BAT54C -> STATUS_VCC2_ISO (VCC2), return GND_ISO.",
        "  ORDER ISO7710DWR, NEVER ISO7710F: the F part's default output is LOW (a UART break) when the",
        "  box is off or PA2 is not driven; the plain part's is HIGH, idle (SLLSER9E Table 7-2).",
        "  PANEL PINS (ruling F-R20): 1k series on TXD; TPD2E1B06 from TXD and VCC to GND_ISO, WITHIN",
        "  10 mm OF THE M8 (ES-001); BAT54C: A1 in series into VCC2, A2 clamps VCC2 to GND_ISO, so a",
        "  reversed cable does no damage. VCC2's cap is 1uF >= 10V (holds a strike below VCC2's 6V max).",
        "  GND_ISO touches neither GND nor CHASSIS: no part but the isolator spans the barrier, and NO",
        "  COPPER ON ANY LAYER BETWEEN ITS PIN ROWS; the GND_ISO island >= 8 mm from side-1 copper",
        "  (SLLSER9E 5.6 CLR/CPG; parent 7.5 ISO-KO). The M8's shell and nut land on CHASSIS, as each",
        "  BNC shell does; GND still reaches CHASSIS only through R13 (1M).",
        "  CABLE: Amphenol LTW M8S-03BFFM-SL7Dxx, 3 cores + braid. Braid bonded at the BOX ONLY (through",
        "  the M8 nut and shell); at the computer cut it back and insulate it -- never on the adapter's",
        "  ground. Route it with the coaxes. Pads, from the drawing (Rev C): pad 1 = contact 1 (brown)",
        "  VCC, pad 2 = contact 4 (black) TXD, pad 3 = contact 3 (blue) GND_ISO. Beep the cut end to",
        "  the pads before wiring the adapter, as confirmation.",
        "  BOOT LOADER: on an empty flash, or after a reset until the next power cycle, PA2 idles HIGH",
        "  and sends nothing until 0x7F arrives on PA3 (AN2606 Rev 71 Fig. 63); PA3 drops LOW only in",
        "  QUIET windows, which never form 0x7F. Only lines starting JUICER with a valid CRC-8 count.",
        "TUBE RESET (firmware Task 10): SW (B3F-1002-G, gold contacts) on TUBE_RESET_SW, 10k to +3V3,",
        "  100nF to GND, then 1k to TUBE_RESET_N (PB15); pressed = LOW. RECESSED INSIDE THE LID,",
        "  reachable only with it open: main plan Task 12 (floorplan) and Task 14 (chassis) place it",
        "  (firmware Task 17 carries the note).",
        "BENCH TEST POINT (Step 9j; firmware Task 13 review 1): PD0 (pad 38, TP_BENCH_MCU) -> 1k ->",
        "  TP_BENCH, a red Keystone 5000 loop; a black 5001 loop on GND beside it for the probe ground.",
        "  A debug build toggles PD0 at the gate's sample and at the IWDG kick, for parent Sec.12's",
        "  gate-sample-to-kick, kick-to-kick and deliberate-hang rows on a logic analyser. 1k, not 100R:",
        "  a probe slip to GND must stay under DS12991 Table 19's 15 mA. BOTH LOOPS MUST BE REACHABLE",
        "  WITH A GRABBER ON THE ASSEMBLED BOARD (main plan Task 12). An earthed probe ground earths GND.",
        "PANEL LEADS (main plan Task 12 fix round 1): J13 carries PRIME (SW8) and PURGE (SW9), in parallel",
        "  with SW4/SW5; J14 carries the power toggle SW1. Contacts and leads are GND- and VCELL-referenced",
        "  and the panel is CHASSIS: INSULATE EVERY TERMINAL. 100k PWR_SW -> VCELL turns the box OFF if a",
        "  power lead is cut; 10k in the VCELL lead keeps a short to GND at 0.85 mA. Twist each pair.",
    ], X_NOTE, y)


def build() -> tuple[Sch, dict]:
    """Returns (sch, refs) -- same convention every sibling generator's own build() uses.

    This is the project's FIFTH and LAST real sheet -- ref_start is seeded from all four
    already-committed siblings via merge_max_refs(), the same extension
    gen_juicer_drive.py's own build() used for its three (power/interface/sequencer, before
    drive itself existed)."""
    juicer_text = JUICER_ROOT_SCH.read_text()
    juicer_root_uuid = find_root_uuid(juicer_text)
    instance_path = find_sheet_instance_path(juicer_text, juicer_root_uuid, SENSORS_SHEETFILE)
    ref_start = merge_max_refs(
        find_max_refs(POWER_SCH.read_text()),
        find_max_refs(INTERFACE_SCH.read_text()),
        find_max_refs(SEQUENCER_SCH.read_text()),
        find_max_refs(DRIVE_SCH.read_text()),
    )

    sch = Sch(project="juicer", instance_path_prefix=instance_path, ref_start=ref_start)
    refs: dict = {}

    _place_abd05(sch, refs)
    _place_float_bypass_vbat(sch, refs)
    _place_preset_interface(sch, refs)
    _place_level_shifters(sch, refs)
    _place_mcu(sch, refs)
    _place_pack_sense(sch, refs)         # Step 9e -- last, so no earlier ref moves
    _place_taps_in(sch, refs)            # plan 2026-11-07 Task 9 -- after it, likewise
    _place_status_link(sch, refs)        # plan 2026-11-07 Task 10 -- after those, likewise
    _place_tube_reset(sch, refs)
    _place_bench_tp(sch, refs)           # Step 9j -- last, so no earlier ref moves
    _place_panel_leads(sch, refs)        # Task 12 fix round 1 -- after it, likewise
    _place_annotations(sch)

    lock_unit_footprints(sch)       # Task 11: every unit carries its footprint
    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """Confirms every CONTRACT_NETS entry (produced) and every CONSUMES entry actually
    appears as a genuine `(global_label "...")` in the RENDERED output, same pattern as
    every sibling generator's own self_check() -- AND, new on this sheet, confirms that
    none of FORBIDDEN_NETS (STEP/DIR/WITNESS_OUT) appears at all: the welfare property
    this sheet must not break, checked mechanically against the same rendered text rather
    than left to a reviewer's memory."""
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
    forbidden_present = FORBIDDEN_NETS & present
    assert not forbidden_present, (
        f"{sorted(forbidden_present)} appear as (global_label \"...\") on the supervisor "
        f"sheet -- the supervisor MCU must have NO electrical connection to STEP, DIR or "
        f"WITNESS_OUT (Task 10 asserts this structurally; this is the schematic-side half "
        f"of that guarantee)"
    )


def main():
    sch, refs = build()
    rendered = sch.render(paper="A2")
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "sensors.kicad_sch"
    sch_path.write_text(rendered)
    write_project_stub(OUT.parent / "juicer.kicad_pro")  # no-op if already written
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS produced ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    print(f"CONSUMES ({len(CONSUMES)}): {sorted(CONSUMES)}")
    return refs


if __name__ == "__main__":
    main()
