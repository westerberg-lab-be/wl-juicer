"""Generator for hardware/juicer/sheets/sequencer.kicad_sch -- Task 7
(.superpowers/sdd/2026-09-12-wl-juicer/task-7-brief.md): the hardware-timed dose
sequencer. This sheet is what makes a dose happen, built entirely from 74HC logic on
purpose -- the supervisor MCU (Task 9, does not exist yet in this build) can only ever
*inhibit*; it has no path here to generate a step pulse. That property is obtained by
construction on this sheet, not by code review.

Same house idiom as gen_juicer_power.py / gen_juicer_interface.py (both read first):
every component pin gets a global label at its own exact schematic coordinate; two pins
share a net iff their labels share text; no wires.

FIVE STAGES, matching the brief's own step numbering:

  1. STEP CLOCK: crystal -> 74HC4060 divider -> STEP_CLK, 1 kHz, real but deliberately
     NOT a contract net (never leaves this sheet). See _place_step_clock()'s own
     docstring for the crystal-oscillator pin assignment (verified against TI's real
     CD4060B datasheet, not assumed) and the exact-division arithmetic.

  2. THE DOSE QUEUE: REWARD_IN's rising edge, shaped by a monostable into a single clean
     clock edge, increments a 74HC193 up/down counter (depth 15). Overflow (~CO) is
     wired out as QUEUE_OVERFLOW -- a real CONTRACT NET as of fix round 1 (see below).

  3. THE DOWN-COUNTER, preset in whole revolutions: four cascaded 74HC193 (NOT two
     74HC40103 -- no such symbol exists anywhere in this machine's installed KiCad
     libraries, confirmed by grep; see _place_down_counter()'s own docstring for the
     substitution, same discipline Task 6 used for TLP291-for-TLP2361). 16 raw DIP
     switch positions set the preset directly -- see that function's docstring for why
     the 1-4 revolution bound is a SUPERVISOR check (spec Sec.4.2), not a hardware
     restriction on what the switches can be set to. The same 16 switch outputs also
     feed _place_preset_readback()'s own shift register (fix round 1).

  4. CONTROL LOGIC: the ARM gate, the hardware rate limiter, the DOSE_ACTIVE latch, the
     QUIET derivation, and PRIME/PURGE. See _place_control_logic()'s and
     _place_prime_purge()'s own docstrings for the gate-level design and the real bug
     (a mid-dose re-trigger) found and fixed while deriving it.

  5. THE PANEL: PRIME, PURGE, and a momentary-only health-check button+LED -- never a
     continuously-lit indicator (spec Sec.7.2, wl-shook decision 11).

FIX ROUND 1 (commits 1da1a47, 24b3596 -- coordinator review of the first build):
CONTRACT_NETS grew 7 -> 12 for this sheet (project-wide 17 -> 22). The rate limiter
(Step 4) is no longer an RC monostable -- a -6% tolerance budget the witness decoder's
own correctness depends on cannot be met by a part that varies +-20%
(_place_rate_limit_counter()'s own docstring has the full derivation). ARM moved from
consumed to PRODUCED here, an AND gate (ARM = ARM_SW AND NOT PRIME AND NOT PURGE)
replacing an NPN open-collector override that assumed a driver topology this sheet
could not guarantee (_place_control_logic()). QUEUE_OVERFLOW and a new 16-bit preset
shift register (_place_preset_readback(), PRESET_CLK/DATA/LOAD) now actually reach a
supervisor sheet that still does not exist, rather than dead-ending as documented gaps.
See NOTE8 for the full index.

Run directly: `python3 hardware/gen/gen_juicer_sequencer.py` (writes
hardware/juicer/sheets/sequencer.kicad_sch). Requires hardware/juicer/juicer.kicad_sch
(Task 4) and both hardware/juicer/sheets/{power,interface}.kicad_sch (Tasks 5, 6) to
already exist -- build() reads all three, the first two for find_max_refs() (this is the
project's THIRD real sheet, so both already-committed siblings must be seeded past, via
merge_max_refs() -- kicad_sch.py's own docstring names this exact situation), the first
for the real ancestor path.
"""
import re
from pathlib import Path

from kicad_sch import (
    Sch, find_max_refs, find_root_uuid, find_sheet_instance_path, merge_max_refs, pin_pos,
    write_project_stub,
)

OUT = Path(__file__).resolve().parent.parent / "juicer" / "sheets"
JUICER_ROOT_SCH = OUT.parent / "juicer.kicad_sch"
POWER_SCH = OUT / "power.kicad_sch"
INTERFACE_SCH = OUT / "interface.kicad_sch"
SEQUENCER_SHEETFILE = "sheets/sequencer.kicad_sch"

# ---------------------------------------------------------------------------
# Contract nets -- FIX ROUND 1 (commits 1da1a47, 24b3596): the project-wide list grew
# 17 -> 22, and this sheet's own share of it changed shape, not just size:
#
#   ARM moved FROM Task 9 (consumed) TO Task 7 (produced) -- PRIME/PURGE and the
#   supervisor both need to de-assert it, and open-drain contention on one net was
#   the wrong way to let two sources do that against ARM's own pull-down default.
#   The supervisor now drives ARM_SW (consumed here) and this sheet gates it:
#   ARM = ARM_SW AND NOT PRIME AND NOT PURGE (_place_control_logic()).
#
#   QUEUE_OVERFLOW, PRESET_CLK, PRESET_DATA and PRESET_LOAD are newly real contract
#   nets -- the previous build already derived QUEUE_OVERFLOW correctly but had
#   nowhere to send it (see the fix-round-1 note in _place_queue_counter()'s own
#   docstring, since superseded); the preset-readback trio is new
#   (_place_preset_readback()).
#
# STEP_CLK is still real but deliberately NOT here -- it never leaves this sheet.
# ---------------------------------------------------------------------------
CONTRACT_NETS = {
    "REWARD_IN", "ARM_SW", "QUIET_SW",                              # consumed
    "STEP", "DIR", "DOSE_ACTIVE", "QUIET", "ARM", "QUEUE_OVERFLOW",  # produced
    "PRESET_CLK", "PRESET_DATA", "PRESET_LOAD",                     # produced
}
assert len(CONTRACT_NETS) == 12

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad
# footprint libraries (a raw `ls`/grep of the .pretty directory -- see task-7-report.md
# for the specific commands), same discipline as gen_juicer_interface.py.
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"          # reused for every cap on
# this sheet including the 1uF/220nF timing caps -- 0603 X7R at 1uF/16V is a routine,
# widely stocked part; no larger case needed.
FOOTPRINT_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"      # 74HC00/74LS08/74LS32/74HC14
FOOTPRINT_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"      # 74HC193/74HC123/74HC4060
FOOTPRINT_LED = "LED_SMD:LED_0603_1608Metric"
FOOTPRINT_CRYSTAL = "Crystal:Crystal_HC49-4H_Vertical"         # THT, hand-solderable --
# matches this project's SOIC-not-TSSOP hand-solder convention (Task 6) extended to the
# one THT-shaped part this sheet needs.
FOOTPRINT_SW_PUSH = "Button_Switch_THT:SW_PUSH_6mm"
FOOTPRINT_SW_DIP8 = "Button_Switch_THT:SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm"

# ---------------------------------------------------------------------------
# Layout grid -- same GRID() helper and ROW_PITCH discipline as every sibling generator.
# ---------------------------------------------------------------------------
G = 1.27


def GRID(v: float) -> float:
    return round(round(v / G) * G, 2)


SAT_DX = GRID(38.1)
SAT_DY = GRID(20.32)
GATE_DY = GRID(12.7)
ROW_PITCH = GRID(139.7)  # wider than the sibling sheets' 101.6mm: this sheet's own
# largest single reach is the down-counter row (4x 74HC193 + 2x SW_DIP_x08 + 16 pull
# resistors stacked at SAT_DY) -- sized generously so no stage's own reach can approach
# the next stage's row, the same collision-by-construction discipline
# gen_juicer_power.py's own ROW_PITCH comment establishes.

X_NOTE = GRID(20)

# FIX ROUND 2: every coordinate constant below is named for its ROLE, and every
# inline comment describes that role rather than naming a reference designator.
# ref_start seeds this sheet's own next_ref() calls from find_max_refs() on both
# sibling sheets (build()'s own docstring) -- so every refdes here is assigned by
# PLACEMENT ORDER against a seed that depends on how many parts Tasks 5/6 happen to
# place, and shifts again if either sibling, or this sheet's own earlier stages,
# ever change. A comment that names "U8" is a claim this file cannot keep: it was
# already wrong once (round 1's own coordinator review found all ten of this
# sheet's inline refdes comments stale against the exported netlist, none of them
# electrically wrong, all of them misleading at layout/bring-up). Naming the
# function instead of the designator is the fix that cannot go stale, because it
# makes no claim about something this file does not control.

# Row 0: step clock -- crystal, 74HC4060, oscillator components.
Y_ROW0 = GRID(0)
X_XTAL, Y_XTAL = GRID(20), Y_ROW0                # the crystal
X_CLOCK_DIV, Y_CLOCK_DIV = GRID(76.2), Y_ROW0    # the 74HC4060 divider

# Row 1: the dose queue -- 74HC193 up/down counter + its NOT-EMPTY OR-tree taps.
Y_ROW1 = GRID(1 * ROW_PITCH)
X_QUEUE, Y_QUEUE = GRID(20), Y_ROW1              # the dose-queue counter (74HC193)

# Row 2: the down-counter cascade (4x 74HC193) + 16-bit DIP preset.
Y_ROW2 = GRID(2 * ROW_PITCH)
X_DOWN_COUNTER, Y_DOWN_COUNTER = GRID(20), Y_ROW2      # down-counter cascade, LSB stage
# (4x 74HC193, LSB->MSB at successive DOWN_COUNTER_DX offsets from here)
X_DIP_LO, Y_DIP_LO = GRID(20), Y_ROW2 + GRID(63.5)     # DIP bank, preset bits 0-7
X_DIP_HI, Y_DIP_HI = GRID(139.7), Y_ROW2 + GRID(63.5)  # DIP bank, preset bits 8-15

# Row 3: the four monostables (2x 74HC123) + their RC timing networks.
Y_ROW3 = GRID(3 * ROW_PITCH)
X_MONO_EDGE, Y_MONO_EDGE = GRID(20), Y_ROW3        # monostable package: REWARD edge
# shaper (unit 1) + LOAD-pulse shaper (unit 2)
X_MONO_GUARD, Y_MONO_GUARD = GRID(101.6), Y_ROW3   # monostable package: unit 1 tied
# off (fix round 1 removed the rate-limit monostable that lived here); unit 2 is the
# QUIET guard

# Row 4: control logic -- AND x2 packages, OR x2 packages, NAND latch, inverters.
Y_ROW4 = GRID(4 * ROW_PITCH)
X_AND_DOSE_START, Y_AND_DOSE_START = GRID(20), Y_ROW4        # AND package: the dose-
# start tree (QUEUE_NOT_EMPTY/RATE_LIMIT_READY/ARM/DOSE_ACTIVE_BAR) + STEP_CLK_AND_ARM
X_AND_STEP_ARM, Y_AND_STEP_ARM = GRID(76.2), Y_ROW4          # AND package: GATED_STEP,
# PRIME_BYPASS_STEP, and (fix round 1) the ARM gate
X_OR_STEP_QUIET, Y_OR_STEP_QUIET = GRID(132.08), Y_ROW4      # OR package: STEP,
# PRIME_OR_PURGE, QUIET (all 4 gates used)
X_OR_QUEUE_EMPTY, Y_OR_QUEUE_EMPTY = GRID(187.96), Y_ROW4    # OR package: the
# QUEUE_NOT_EMPTY tree (3 of 4 gates used)
X_LATCHES, Y_LATCHES = GRID(20), Y_ROW4 + GRID(63.5)         # NAND package: the
# DOSE_ACTIVE latch (gates 1/2) and (fix round 1) the rate-limit latch (gates 3/4)
X_INVERTERS, Y_INVERTERS = GRID(76.2), Y_ROW4 + GRID(63.5)   # the shared 74HC14
# package: all 6 inverter units used

# Row 5: PRIME/PURGE panel switches.
Y_ROW5 = GRID(5 * ROW_PITCH)
X_SWP, Y_SWP = GRID(20), Y_ROW5               # PRIME (momentary panel switch)
X_SWG, Y_SWG = GRID(60.96), Y_ROW5            # PURGE (momentary panel switch)
X_QOV, Y_QOV = GRID(101.6), Y_ROW5            # UNUSED as of fix round 1: the first
# build's own NPN ARM-override transistor sat here; removed when ARM became this
# sheet's own AND-gate output (_place_control_logic()) rather than a contested net.
# Left unused rather than reclaimed, so a diff against the first build stays legible.

# Row 6: the panel that must not glow (momentary health check) + power-on-clear.
Y_ROW6 = GRID(6 * ROW_PITCH)
X_SWC, Y_SWC = GRID(20), Y_ROW6               # the momentary health-check button
X_POR, Y_POR = GRID(76.2), Y_ROW6             # the power-on-clear RC network

# Row 7 -- fix round 1: the crystal-derived rate-limit counter (replaces the RC
# monostable) and the preset-readback shift register (PRESET_CLK/DATA/LOAD).
Y_ROW7 = GRID(7 * ROW_PITCH)
X_RATE_COUNTER, Y_RATE_COUNTER = GRID(20), Y_ROW7      # rate-limit counter, LSB stage
# (2x 74HC193, LSB->MSB at DOWN_COUNTER_DX from here)
X_PRESET_SHIFT, Y_PRESET_SHIFT = GRID(139.7), Y_ROW7   # preset-readback shift
# register, near stage (2x 74HC165 -- see _place_preset_readback()'s own docstring
# for which stage is "near" vs "far" in the cascade)

# Row 8 -- fix round 3: the queue-saturation gate and the latched QUEUE_OVERFLOW
# fault (replacing a bare modulo-16 counter and a momentary overflow pulse).
Y_ROW8 = GRID(8 * ROW_PITCH)
X_QUEUE_GATE, Y_QUEUE_GATE = GRID(20), Y_ROW8        # AND package: the AT-MAX
# detector's two sub-terms and the saturating UP gate
X_QUEUE_LATCH, Y_QUEUE_LATCH = GRID(76.2), Y_ROW8    # NAND package: QUEUE_ROOM
# (the AT-MAX detector's own output stage) and the QUEUE_OVERFLOW latch
X_MONO_OVERFLOW, Y_MONO_OVERFLOW = GRID(132.08), Y_ROW8   # monostable package:
# the overflow-event shaper (unit A used, unit B tied off)

# Rows 9+: on-sheet annotation text blocks.
Y_NOTE1 = GRID(9 * ROW_PITCH)    # step clock value + T_fault + EMC layout constraints
Y_NOTE2 = GRID(10 * ROW_PITCH)   # edge detect (verbatim)
Y_NOTE3 = GRID(11 * ROW_PITCH)   # down-counter preset bound + commissioning note
Y_NOTE4 = GRID(12 * ROW_PITCH)   # rate limiter -- now a counter, fix rounds 1/3
Y_NOTE5 = GRID(13 * ROW_PITCH)   # QUIET derivation
Y_NOTE6 = GRID(14 * ROW_PITCH)   # PRIME/PURGE (verbatim) + panel (verbatim)
Y_NOTE7 = GRID(15 * ROW_PITCH)   # control-logic design notes (re-trigger fix, ARM gate)
Y_NOTE8 = GRID(16 * ROW_PITCH)   # build-incompleteness + preset readback + fix-round index
Y_NOTE9 = GRID(17 * ROW_PITCH)   # fix round 3: queue saturation + latched overflow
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


def decouple(sch, x, y):
    """One 100nF decoupling cap, +5V<->GND, placed just to the left of an IC at (x, y)
    -- same per-package convention as every sibling generator (each U gets its own)."""
    return two_pin(sch, "Device", "C", "C", "100nF", x - SAT_DX, y, "+5V", "GND",
                    footprint=FOOTPRINT_C_SMALL)


def _place_step_clock(sch, refs):
    """Step 1: crystal -> 74HC4060 divider -> STEP_CLK, 1 kHz.

    PIN ASSIGNMENT VERIFIED AGAINST TI'S OWN CD4060B DATASHEET (SCHS049C, revised
    2003-10, Harris-acquired -- fetched and read directly, Fig.13 "Typical crystal
    circuit", not assumed from a hobbyist schematic or from training memory alone, per
    this repo's own CLAUDE.md rule -- an oscillator that never starts is a first-order
    functional defect and this project's own house rule is to open the source, not
    reason from a name). Fig.13 draws the crystal (+ a series resistor, "current
    limiting") between pins 11 and 10, a feedback bias resistor ("broader frequency
    response") in parallel across that same 11-10 span, and two load caps (pin 11 ->
    GND, pin 10 -> GND) -- the datasheet's own figure calls these four parts Rs, Rc,
    C1 and C2, a labelling convention that belongs to TI's own drawing, not a claim
    about which reference designators this generator assigns them (see this file's
    own FIX ROUND 2 note, module-level coordinate-constants block, for why). Pin 9 is
    a separate, internally-buffered tap (not part of the
    oscillator loop) -- left no_connect, matching this project's "never leave a CMOS
    pin undocumented" discipline via an explicit marker rather than a bare gap. Pin 12
    (Master Reset) is confirmed ACTIVE HIGH directly from the same datasheet's Fig.1
    caption: "R + HIGH DOMINATES (RESETS ALL STAGES)" -- tied GND (inactive) here, not
    assumed from the generic pin name alone.

    ARITHMETIC (annotated again on-sheet, NOTE1, since a decoder needs it): a 4.096 MHz
    crystal (a real, standard "binary" catalogue frequency, exactly 4096 x 1000 Hz --
    e.g. the E1 telecom family's 2.048 MHz doubled) divided by 2^12 = 4096 lands on pin
    1 (Q12) at EXACTLY 1000.000 Hz -- not an approximation the way the far more common
    32.768 kHz watch crystal would give (32768/32 = 1024 Hz, 2.4% high). This is the
    NOMINAL 200 ms dose case (Task 1's adopted NEMA11-13-01D-AMT112D clears the real
    torque constraint at 200 ms -- the fallback that would have forced 667 Hz/300 ms
    was NOT invoked; see NOTE1 for the full consequence table).

    The series resistor is 1k (current limiting, per the datasheet's own note); the
    feedback bias resistor is 10M ("broader frequency response" per the same note --
    a standard, non-critical CMOS-inverter oscillator bias value); both load caps are
    18pF (a common HC-49 fundamental-mode load capacitance point; PROVISIONAL pending
    the real sourced crystal's own CL spec at BOM lock, same "PROVISIONAL, rebuild
    against the real part" discipline this project's own custom connector footprints
    already carry).
    """
    y1 = two_pin(sch, "Device", "Crystal", "Y", "4.096MHz", X_XTAL, Y_XTAL,
                 "OSC_IN", "XTAL_MID", footprint=FOOTPRINT_CRYSTAL)
    r_rs = two_pin(sch, "Device", "R", "R", "1k", X_XTAL + SAT_DX, Y_XTAL,
                    "XTAL_MID", "OSC_OUT", footprint=FOOTPRINT_R)
    r_rc = two_pin(sch, "Device", "R", "R", "10M", X_XTAL, Y_XTAL + SAT_DY,
                    "OSC_IN", "OSC_OUT", footprint=FOOTPRINT_R)
    c1 = two_pin(sch, "Device", "C", "C", "18pF", X_XTAL, Y_XTAL - SAT_DY,
                 "OSC_IN", "GND", footprint=FOOTPRINT_C_SMALL)
    c2 = two_pin(sch, "Device", "C", "C", "18pF", X_XTAL + SAT_DX, Y_XTAL - SAT_DY,
                 "OSC_OUT", "GND", footprint=FOOTPRINT_C_SMALL)

    u1_ref = sch.next_ref("U")
    pins = sch.place("74xx", "74HC4060", u1_ref, "74HC4060", X_CLOCK_DIV, Y_CLOCK_DIV,
                      footprint=FOOTPRINT_SOIC16,
                      extra_props={"Description": "14-stage ripple counter/divider + oscillator"})
    used = {"11": "OSC_IN", "10": "OSC_OUT", "12": "GND", "8": "GND", "16": "+5V", "1": "STEP_CLK"}
    for num, net in used.items():
        px, py = pin_pos(X_CLOCK_DIV, Y_CLOCK_DIV, pins[num])
        sch.label(net, px, py)
    for num in ("9", "2", "3", "4", "5", "6", "7", "13", "14", "15"):
        px, py = pin_pos(X_CLOCK_DIV, Y_CLOCK_DIV, pins[num])
        sch.no_connect(px, py)
    cap = decouple(sch, X_CLOCK_DIV, Y_CLOCK_DIV)

    refs["osc_xtal"] = y1
    refs["osc_rs"] = r_rs
    refs["osc_rc"] = r_rc
    refs["osc_c1"] = c1
    refs["osc_c2"] = c2
    refs["divider_u"] = u1_ref
    refs["divider_decouple_c"] = cap


def _place_queue_counter(sch, refs):
    """Step 2: the dose queue -- REWARD_IN's rising edge, shaped into one clean clock
    edge by a monostable (_place_monostables(), unit MONO_A1), increments this 74HC193
    up/down counter (depth 15, i.e. exactly the 4 bits this part gives). Decremented on
    dose completion by DOSE_DONE_CLK (the down-counter cascade's own final ~BO,
    _place_down_counter()) -- so the queue always reads "doses not yet completed",
    including whichever one is currently in progress; see _place_control_logic()'s own
    docstring for why that is the correct convention given this sheet's DOSE_ACTIVE-
    gated start condition, not merely a convenient one.

    PIN FUNCTION (real, extracted from the installed 74xx:74HC193 symbol, not assumed):
    A/B/C/D (15/1/10/9) are the parallel PRESET data inputs -- unused on this instance
    (this counter is never parallel-loaded, only counted), tied GND rather than left
    floating. UP (5) / DOWN (4) are the two count-clock inputs (74193's own operating
    requirement: BOTH idle HIGH, and only the active one is pulsed low-then-high for a
    count to register). DOWN gets the down-counter's own ~BO directly, as before.
    FIX ROUND 3: UP no longer gets REWARD_EDGE_N directly -- it gets GATED_UP
    (_place_queue_guard()), REWARD_EDGE_N ANDed with QUEUE_ROOM, so a 16th edge
    arriving at count 15 is BLOCKED rather than wrapping the count to 0000. Round 1's
    own version wired REWARD_EDGE_N straight to UP: a bare modulo-16 counter with no
    interlock, so a 16th edge didn't lose one request, it silently forgot all fifteen
    pending doses -- the coordinator's own important finding, fixed in
    _place_queue_guard() rather than here (this function only changes which net feeds
    this pin). ~LOAD (11) tied +5V (inactive -- this counter's data inputs are never
    used). CLR (14) is confirmed ACTIVE HIGH (async, forces 0000) -- tied to POR
    (_place_panel_and_por()) rather than GND, so an undefined power-on queue count can
    never read as pending doses: a real welfare gap this closes at negligible cost (one
    RC + one spare Schmitt buffer), not merely a tidiness improvement -- an undefined
    QUEUE value at cold boot would, once armed, deliver that many REAL, uncommanded
    doses.

    QA/QB/QC/QD (3/2/6/7) feed BOTH _place_control_logic()'s own QUEUE_NOT_EMPTY
    OR-tree AND (fix round 3) _place_queue_guard()'s own AT-MAX detector (labelled
    here, gated/OR'd there -- global labels connect by name project-wide, no
    hierarchical pins needed, same technique this whole file uses).

    FIX ROUND 3: ~CO (12) IS NO LONGER USED -- no_connect, not labelled. Round 1's own
    version read it as "active LOW exactly when the count is already 1111 and another
    UP edge arrives", inverted it to QUEUE_OVERFLOW, and flagged that signal as a
    MOMENTARY pulse with no contract net to carry it. The coordinator's own important
    finding covered both defects at once: a level-sensitive pulse tied to a raw clock
    pin is exactly the kind a supervisor can miss by looking away, and it depends on
    UP's OWN current level at the sampled instant -- the same "clock-dependent, not a
    clean combinational function of state" property that makes ~BO/~CO awkward
    whenever what is actually wanted is "is this counter AT a value", independent of
    whether anything is clocking it right now. _place_queue_guard() instead derives
    AT_MAX combinationally from QA-QD alone (never from ~CO), and QUEUE_OVERFLOW is
    now a real latch, set once by a genuinely BLOCKED edge and held until cleared.

    ~BO (13, borrow-out) is left no_connect: this counter's own DOWN clock only ever
    receives a pulse from a dose that legitimately started (which requires
    QUEUE_NOT_EMPTY to have been true), so counting below 0000 is not a reachable state
    in normal operation -- there is nothing meaningful to cascade it to.
    """
    u2_ref = sch.next_ref("U")
    pins = sch.place("74xx", "74HC193", u2_ref, "74HC193", X_QUEUE, Y_QUEUE,
                      footprint=FOOTPRINT_SOIC16,
                      extra_props={"Description": "4-bit up/down counter -- the dose queue, depth 15"})
    used = {
        "15": "GND", "1": "GND", "10": "GND", "9": "GND",         # A,B,C,D: unused preset
        "11": "+5V",                                              # ~LOAD: inactive
        "14": "POR",                                              # CLR: power-on-clear
        "5": "GATED_UP",                                          # UP -- fix round 3
        "4": "DOSE_DONE_CLK",                                     # DOWN
        "3": "QUEUE_QA", "2": "QUEUE_QB", "6": "QUEUE_QC", "7": "QUEUE_QD",
        "8": "GND", "16": "+5V",
    }
    for num, net in used.items():
        px, py = pin_pos(X_QUEUE, Y_QUEUE, pins[num])
        sch.label(net, px, py)
    for num in ("13", "12"):                     # ~BO: unreachable state; ~CO: fix round 3 unused
        px, py = pin_pos(X_QUEUE, Y_QUEUE, pins[num])
        sch.no_connect(px, py)
    cap = decouple(sch, X_QUEUE, Y_QUEUE)

    refs["queue_u"] = u2_ref
    refs["queue_decouple_c"] = cap


def _place_queue_guard(sch, refs):
    """FIX ROUND 3 (commit a20ea26) -- the queue's own Important finding: a bare
    modulo-16 counter with no interlock on UP does not lose one request when a 16th
    edge arrives at count 15, it forgets FIFTEEN pending doses (wraps to 0000) and
    silently under-delivers. And the round-1 QUEUE_OVERFLOW (`~CO` while count=1111
    and UP=LOW) is a momentary LEVEL a supervisor not watching at that instant misses
    entirely. Two real fixes, not one: SATURATE the counter (dropping a 16th request
    is acceptable and recordable; losing the other fifteen is not), and LATCH the
    fault (a fault a supervisor can miss by looking away is not a fault report).

    THE AT-MAX DETECTOR, combinational, never clock-dependent (unlike `~CO`, which
    depends on UP's own current level -- see _place_queue_counter()'s own docstring
    for why that made it unsuitable to gate UP with in the first place: gating UP
    with a signal that itself depends on UP's current level is a feedback loop, not a
    detector). Built from the queue's own QA-QD outputs alone:

        X           = AND(QUEUE_QA, QUEUE_QB)
        Y           = AND(QUEUE_QC, QUEUE_QD)
        QUEUE_ROOM  = NAND(X, Y)                    -- HIGH unless count==1111
        GATED_UP    = AND(REWARD_EDGE_N, QUEUE_ROOM)

    QUEUE_ROOM HIGH (room available) lets GATED_UP follow REWARD_EDGE_N exactly, the
    same edge that would have clocked UP directly before this fix. QUEUE_ROOM LOW
    (count==1111, no room) forces GATED_UP to a constant LOW regardless of
    REWARD_EDGE_N -- the queue's own UP pin never sees another rising edge until a
    real dose completion (DOWN) makes room again, so the count HOLDS at 15 rather
    than wrapping. GATED_UP idling LOW instead of the usual HIGH once saturated is a
    real deviation from 74193's normal "both clocks idle HIGH" convention, but a
    constant level (either level) never produces a spurious edge, so it is safe --
    stated plainly rather than silently relied on.

    THE OVERFLOW-EVENT MONOSTABLE catches the QUALIFIED edge -- REWARD_EDGE_N's own
    rising edge, but ONLY the ones that arrive while QUEUE_ROOM is LOW -- using the
    74123's own native trigger qualification rather than more gates: its B input
    triggers on a rising edge ONLY while its A input is LOW (the same family truth
    table this sheet already relies on throughout). Wiring A=QUEUE_ROOM, B=
    REWARD_EDGE_N means this monostable fires if and only if REWARD_EDGE_N rises
    while QUEUE_ROOM is LOW -- exactly a rejected 16th request, and structurally
    unable to fire merely because the queue is sitting at a legitimate depth-15 full
    state with no new request arriving (QUEUE_ROOM alone, without REWARD_EDGE_N's own
    edge, triggers nothing). Its ~Q output (`OVERFLOW_EVENT_N`) is a clean ~10us
    active-LOW pulse -- a genuine SET-bar event, not a state sample.

    THE LATCH: `QUEUE_OVERFLOW = NAND(OVERFLOW_EVENT_N, QUEUE_OVERFLOW_BAR)`,
    `QUEUE_OVERFLOW_BAR = NAND(QUEUE_OVERFLOW_CLR_N, QUEUE_OVERFLOW)` -- identical
    structure to the DOSE_ACTIVE and rate-limit latches. `QUEUE_OVERFLOW` remains the
    same contract net fix round 1 already established (still produced, still real);
    only its own derivation changed, from a momentary inverted `~CO` to a genuine
    latch.

    `QUEUE_OVERFLOW_CLR_N` (the latch's own RESET-bar) HAS NO CONTRACT NET YET AND
    NONE IS INVENTED HERE -- per the coordinator's own instruction ("tell me if it
    needs a new contract net rather than inventing one"). No existing consumed net
    (`ARM_SW`, `QUIET_SW`, `PRESET_CLK`, `PRESET_LOAD`) means "acknowledge this
    fault" without overloading a different, already-defined supervisor action, so
    this sheet proposes -- and does NOT assume -- a new contract net,
    `QUEUE_OVERFLOW_CLR`, for Task 9 to drive. Pulled to +5V (idle HIGH = not
    clearing) in the meantime: the SAFE default for an unimplemented clear path is
    "the fault stays latched", not "the fault silently self-clears". See NOTE9.
    """
    # Same explicit-ref multi-gate-package pattern as every other stage on this sheet
    # (gate_pkg() lives inside _place_control_logic() as a closure, so it is not
    # reused here -- duplicated deliberately, matching this file's own established
    # "shared placement helpers, duplicated rather than imported across stages"
    # convention).
    def and_pkg(x, y, gates):
        ref = sch.next_ref("U")
        used_units = {g[0] for g in gates}
        for unit, in1, in2, out in gates:
            _gate2(sch, "74xx", "74LS08", ref, unit, "SN74HC08N", x, y + (unit - 1) * GATE_DY,
                   in1, in2, out, footprint=FOOTPRINT_SOIC14)
        for unit in set(range(1, 5)) - used_units:
            _tie_unused_gate(sch, "74xx", "74LS08", ref, unit, "SN74HC08N", x, y + (unit - 1) * GATE_DY)
        pwr_y = y + 4 * GATE_DY
        pwr = sch.place("74xx", "74LS08", ref, "SN74HC08N", x, pwr_y, unit=5)
        gx, gy = pin_pos(x, pwr_y, pwr["7"])
        sch.label("GND", gx, gy)
        vx, vy = pin_pos(x, pwr_y, pwr["14"])
        sch.label("+5V", vx, vy)
        decouple(sch, x, y)
        return ref

    def nand_pkg(x, y, gates):
        ref = sch.next_ref("U")
        used_units = {g[0] for g in gates}
        for unit, in1, in2, out in gates:
            _gate2(sch, "74xx", "74HC00", ref, unit, "74HC00", x, y + (unit - 1) * GATE_DY,
                   in1, in2, out, footprint=FOOTPRINT_SOIC14)
        for unit in set(range(1, 5)) - used_units:
            _tie_unused_gate(sch, "74xx", "74HC00", ref, unit, "74HC00", x, y + (unit - 1) * GATE_DY)
        pwr_y = y + 4 * GATE_DY
        pwr = sch.place("74xx", "74HC00", ref, "74HC00", x, pwr_y, unit=5)
        gx, gy = pin_pos(x, pwr_y, pwr["7"])
        sch.label("GND", gx, gy)
        vx, vy = pin_pos(x, pwr_y, pwr["14"])
        sch.label("+5V", vx, vy)
        decouple(sch, x, y)
        return ref

    gate_u = and_pkg(X_QUEUE_GATE, Y_QUEUE_GATE, [
        (1, "QUEUE_QA", "QUEUE_QB", "QUEUE_AND_AB"),
        (2, "QUEUE_QC", "QUEUE_QD", "QUEUE_AND_CD"),
        (3, "REWARD_EDGE_N", "QUEUE_ROOM", "GATED_UP"),
    ])
    latch_u = nand_pkg(X_QUEUE_LATCH, Y_QUEUE_LATCH, [
        (1, "QUEUE_AND_AB", "QUEUE_AND_CD", "QUEUE_ROOM"),
        (2, "OVERFLOW_EVENT_N", "QUEUE_OVERFLOW_BAR", "QUEUE_OVERFLOW"),
        (3, "QUEUE_OVERFLOW_CLR_N", "QUEUE_OVERFLOW", "QUEUE_OVERFLOW_BAR"),
    ])
    two_pin(sch, "Device", "R", "R", "100k", X_QUEUE_LATCH + SAT_DX, Y_QUEUE_LATCH + 3 * GATE_DY,
            "+5V", "QUEUE_OVERFLOW_CLR_N", footprint=FOOTPRINT_R)

    # The overflow-event monostable: A=QUEUE_ROOM (must be LOW -- i.e. queue full --
    # for B to trigger), B=REWARD_EDGE_N (the qualified edge). See this function's
    # own docstring for why this is the 74123's native trigger qualification, not an
    # extra gate.
    mono_ref = sch.next_ref("U")
    mono_pins = sch.place("74xx", "74HC123", mono_ref, "SN74HC123AN",
                           X_MONO_OVERFLOW, Y_MONO_OVERFLOW, unit=1,
                           footprint=FOOTPRINT_SOIC16,
                           extra_props={"Description": "Dual retriggerable monostable -- only "
                                                        "unit A used (overflow-event shaper)"})
    for pnum, net in (("1", "QUEUE_ROOM"), ("2", "REWARD_EDGE_N"), ("3", "+5V")):
        px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW, mono_pins[pnum])
        sch.label(net, px, py)
    px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW, mono_pins["4"])   # ~Q
    sch.label("OVERFLOW_EVENT_N", px, py)
    px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW, mono_pins["13"])  # Q, unused
    sch.no_connect(px, py)
    rc_node = "OVERFLOW_EVENT_N_RC"
    px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW, mono_pins["14"])
    sch.label(rc_node, px, py)
    px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW, mono_pins["15"])
    sch.label(rc_node + "B", px, py)
    two_pin(sch, "Device", "C", "C", "1nF", X_MONO_OVERFLOW - SAT_DX, Y_MONO_OVERFLOW,
            rc_node, rc_node + "B", footprint=FOOTPRINT_C_SMALL)
    two_pin(sch, "Device", "R", "R", "22k", X_MONO_OVERFLOW - SAT_DX, Y_MONO_OVERFLOW + GRID(10.16),
            rc_node + "B", "+5V", footprint=FOOTPRINT_R)

    # Unit B of this same package is genuinely unused -- tied off.
    unused_pins = sch.place("74xx", "74HC123", mono_ref, "SN74HC123AN",
                             X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, unit=2,
                             footprint=FOOTPRINT_SOIC16)
    for pnum in ("9", "10", "11", "6", "7"):        # A, B, Clr, Cext, RCext
        px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, unused_pins[pnum])
        sch.label("GND", px, py)
    for pnum in ("12", "5"):                        # ~Q, Q
        px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, unused_pins[pnum])
        sch.no_connect(px, py)
    pwr_x = X_MONO_OVERFLOW + 2 * SAT_DX  # same +X-column convention as every other
    # monostable package's own power unit (_place_monostables()) -- clear of both
    # unit 1's own pins and its RC timing network at X_MONO_OVERFLOW-SAT_DX.
    pwr = sch.place("74xx", "74HC123", mono_ref, "SN74HC123AN", pwr_x, Y_MONO_OVERFLOW, unit=3)
    gx, gy = pin_pos(pwr_x, Y_MONO_OVERFLOW, pwr["8"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(pwr_x, Y_MONO_OVERFLOW, pwr["16"])
    sch.label("+5V", vx, vy)
    decouple(sch, pwr_x, Y_MONO_OVERFLOW)

    refs["queue_gate_u"] = gate_u
    refs["queue_latch_u"] = latch_u
    refs["queue_overflow_mono_u"] = mono_ref


DOWN_COUNTER_DX = GRID(50.8)  # cascade spacing, wide enough that adjacent stages'
# own pin fan-out (each pin's label sits at the placement origin + the symbol's own
# local offset, up to +-12.7mm on a 16-pin SOIC) never reaches into a neighbour's column.


def _place_down_counter(sch, refs):
    """Step 3: the down-counter, preset in whole revolutions -- four cascaded 74HC193
    (16 bits total), NOT two 74HC40103.

    SUBSTITUTION, IN SCALE NOT IN KIND (same discipline Task 6 used for TLP291-for-
    TLP2361 -- see that sheet's own place_tlp291() docstring): grepped every .kicad_sym
    under this machine's installed KiCad symbols directory for "40103" and found
    NOTHING -- not CD40103, not 74HC40103, not 74HCT40103, in either the stock 74xx or
    4xxx libraries. 74HC193 IS installed, IS a real, standard, presettable synchronous
    4-bit binary up/down counter with parallel load and cascade (~CO/~BO) outputs --
    the same FUNCTION the brief's own 74HC40103 provides, just 4 bits per package
    instead of 8, so four are needed where the brief's own text names two. Reported
    here plainly, not smoothed into "two 74HC40103" language anywhere else on this
    sheet or in its own report.

    CASCADE (LSB=stage 0 -> MSB=stage 3, ripple-borrow, the standard multi-package
    74193 down-counting technique -- confirmed real pin functions before wiring, not
    assumed): stage 0's DOWN (pin 4) is GATED_STEP, the same gated 1 kHz pulse train
    this sheet also sends out as STEP -- each physical step pulse both moves the motor
    AND decrements the remaining-steps count, by construction, not by two independently-
    maintained counters that could drift apart. Stage i's own ~BO (pin 13, active LOW
    exactly when that stage reads 0000 AND its own DOWN input is currently LOW) feeds
    stage i+1's DOWN directly. Stage 3 (MSB)'s ~BO is DOSE_DONE_CLK -- the single event
    that (a) resets the DOSE_ACTIVE latch (_place_control_logic()) and (b) decrements
    the dose queue (_place_queue_counter()'s own DOWN pin) -- fired exactly once, on
    the clock edge that would otherwise carry the whole 16-bit value from
    0000000000000000 to 1111111111111111 (an underflow the gating in
    _place_control_logic() prevents from ever being visible, by cutting GATED_STEP the
    same latch-reset removes DOSE_ACTIVE from). CPU (pin 5, count-up) is tied +5V on
    every stage -- unused; this counter only ever counts down. ~CO (pin 12) unused,
    no_connect on every stage. QA-QD outputs unused, no_connect on every stage -- this
    counter's only job is to time out N steps via its own internal state and the
    borrow chain; nothing else on this sheet reads its instantaneous value.

    HONEST LIMIT, stated rather than hidden (see task-7-report.md's own "concerns"):
    this is the STANDARD, long-precedented asynchronous ripple-borrow technique for a
    74193-family "count down N then stop" application, verified here at the netlist/
    ERC level (real pins, real nets, zero coordinate collisions) -- but the FINE TIMING
    margin of the borrow-triggered latch reset against the gated clock's own edge is
    not something this generator (or kicad-cli) simulates. Flagged for Task 16-style
    bench verification (no missed or duplicated steps at the DIP-switch extremes),
    same category of honesty this project already extends to Task 1's motor torque
    margin and Task 6's CTR margin.

    PRESET, FROM 16 RAW DIP SWITCH POSITIONS -- NOT a 1-4 revolution selector wired
    through any decode logic. Design spec Sec.4.2 states the 1-4 revolution bound is
    enforced by THE SUPERVISOR refusing to assert ARM on an invalid preset ("A preset
    that is not a multiple of 200, or is outside 1-4 revolutions, is a configuration
    error: the supervisor detects it and refuses to assert ARM") -- not by restricting
    which 16-bit patterns the switches can physically express. So these are 16
    independent bits, each a DIP switch position with its own weak pull-down (10k) to
    GND and the switch's other side to +5V: ON (closed) = 1, OFF (open, held LOW by the
    pull-down) = 0 -- silkscreened as such, the same convention as any binary-coded DIP
    bank. A technician sets the word for their desired revolution count from a table
    (200/400/600/800 steps = the 16-bit binary values for 1/2/3/4 revolutions); nothing
    on THIS sheet stops a nonsense value from being set, by design -- that check is the
    supervisor's, per the spec, not duplicated here. NOTE3 restates why the bound
    exists at all (phase repeatability, and the witness-pulse-width ceiling) and that
    this is a COMMISSIONING setting, not the routine reward-scaling mechanism.

    NOTE8 also records: no contract net exists yet to show the supervisor what these 16
    switches currently read (CONTRACT_NETS is exactly the seven the coordinator's
    dispatch names). The supervisor's own validation therefore needs its own tap onto
    these same DIP_BITn nets (real, plain nets, not contract nets, but nothing stops a
    same-project sheet from reading them by name) once Task 9 exists -- flagged, not
    silently assumed solved.
    """
    stage_refs = []
    for i in range(4):
        x = X_DOWN_COUNTER + i * DOWN_COUNTER_DX
        ref = sch.next_ref("U")
        pins = sch.place("74xx", "74HC193", ref, "74HC193", x, Y_DOWN_COUNTER,
                          footprint=FOOTPRINT_SOIC16,
                          extra_props={"Description": f"4-bit down-counter, nibble {i} "
                                                       f"(bits {4*i}-{4*i+3}) of the 16-bit step preset"})
        down_net = "GATED_STEP" if i == 0 else f"DOWN_BORROW_{i - 1}"
        bo_net = "DOSE_DONE_CLK" if i == 3 else f"DOWN_BORROW_{i}"
        used = {
            "15": f"DIP_BIT{4*i + 0}", "1": f"DIP_BIT{4*i + 1}",
            "10": f"DIP_BIT{4*i + 2}", "9": f"DIP_BIT{4*i + 3}",
            "11": "PRESET_LOAD_N", "14": "POR",
            "5": "+5V", "4": down_net, "13": bo_net,
            "8": "GND", "16": "+5V",
        }
        for num, net in used.items():
            px, py = pin_pos(x, Y_DOWN_COUNTER, pins[num])
            sch.label(net, px, py)
        for num in ("3", "2", "6", "7", "12"):
            px, py = pin_pos(x, Y_DOWN_COUNTER, pins[num])
            sch.no_connect(px, py)
        decouple(sch, x, Y_DOWN_COUNTER)
        stage_refs.append(ref)

    # 16 DIP switch positions -> 16 preset bits. SW_DIP_x08 pin k (1-8, left column)
    # pairs electrically with pin (17-k) (right column) when closed -- confirmed
    # directly from the installed Switch:SW_DIP_x08 symbol's own pin coordinates before
    # wiring (pin 1 and pin 16 share one Y, pin 2/15 the next, etc.), not assumed from
    # the part's name alone.
    dip_refs = []
    for sw_idx, (x_sw, y_sw, bit0) in enumerate(((X_DIP_LO, Y_DIP_LO, 0), (X_DIP_HI, Y_DIP_HI, 8))):
        ref = sch.next_ref("SW")
        pins = sch.place("Switch", "SW_DIP_x08", ref, f"DIP preset bits {bit0}-{bit0 + 7}",
                          x_sw, y_sw, footprint=FOOTPRINT_SW_DIP8)
        for k in range(1, 9):
            bit = bit0 + (k - 1)
            left_num, right_num = str(k), str(17 - k)
            px, py = pin_pos(x_sw, y_sw, pins[left_num])
            sch.label("+5V", px, py)
            px, py = pin_pos(x_sw, y_sw, pins[right_num])
            sch.label(f"DIP_BIT{bit}", px, py)
            # 16 pull-downs laid out 2 columns x 4 rows per switch (not one 8-tall
            # column at SAT_DY pitch) -- purely a layout-density choice, kept well
            # inside a plain resistor's own tiny pin span either way.
            col, row = divmod(k - 1, 4)
            r_x = x_sw + GRID(38.1) + col * SAT_DX
            r_y = y_sw + GRID(15.24) + row * GRID(10.16)
            two_pin(sch, "Device", "R", "R", "10k", r_x, r_y,
                    f"DIP_BIT{bit}", "GND", footprint=FOOTPRINT_R)
        dip_refs.append(ref)

    refs["down_counter_u"] = stage_refs
    refs["dip_sw"] = dip_refs


def _place_monostables(sch, refs):
    """Step 4a: the four monostable functions this sheet needs, two per 74HC123
    package (dual, retriggerable-but-never-actually-retriggered-here -- see each call
    site's own reasoning below for why no input here can occur twice inside one
    timeout, making retriggerable-vs-one-shot a distinction without a difference in
    every instance on this sheet).

    THE EDGE/LOAD PACKAGE (placed at X_MONO_EDGE, Y_MONO_EDGE), unit A -- REWARD_IN
    edge shaper. REWARD_IN's own pulse WIDTH is discarded by construction here, not
    merely by policy (NOTE2): triggered on REWARD_IN's rising edge, this monostable's
    ~Q output is a FIXED ~10us pulse regardless of how long REWARD_IN itself stayed
    HIGH. Its trailing (LOW-to-HIGH) edge clocks the queue counter's UP input -- "one
    rising edge, one increment", exactly and only.

    SAME PACKAGE, unit B -- LOAD pulse. Triggered on DOSE_ACTIVE's own rising edge
    (the same event that starts a dose), ~Q gives a ~10us active-LOW pulse on
    PRESET_LOAD_N -- long enough to reliably latch the DIP-switch word into all four
    down-counter stages (74193's own load pulse requirement is tens of ns; this is two
    orders of magnitude of margin) and short enough to be a negligible fraction of
    even the shortest step period.

    THE GUARD PACKAGE (placed at X_MONO_GUARD, Y_MONO_GUARD), unit A -- FIX ROUND 1
    removed the RC-timed rate limiter that lived here entirely (a crystal-derived
    counter replaced it, _place_rate_limit_counter()); FIX ROUND 3 (commit a20ea26)
    gives this unit a NEW job rather than leaving it tied off: the rate-limit
    counter's own reload trigger. Triggered on DOSE_ACTIVE's FALLING edge -- dose
    COMPLETION, not dose start, the coordinator's own critical finding against round
    1's version (RATE_LIMIT_READY was set 250ms after a dose STARTED, which is only
    a correct 50ms-after-END gap at the 1-revolution preset; at 2-4 revolutions the
    next dose could start within gate delays of completion, reintroducing the
    sub-35ms-gap failure rounds 1/2 existed to prevent). ~Q gives the same ~10us
    active-LOW pulse shape as the LOAD-pulse unit above, here named `RATE_LOAD_N` --
    it both reloads the rate-limit counter to its 49-count preset AND resets the
    rate-limit-ready latch, so the 50ms gap is timed from EVERY dose's own real
    completion, regardless of how long that dose ran.

    SAME PACKAGE, unit B -- the QUIET guard. Triggered on DOSE_ACTIVE's FALLING edge (dose just
    ended), width ~50ms (510k x 220nF x 0.45) -- a JUDGEMENT CALL, not a value the
    brief pins down: long enough for residual flow/vibration to settle before the air
    sensor resumes sampling, short enough not to meaningfully shrink the sensor's own
    duty cycle. Its Q output (idles LOW, HIGH for the guard window) is OR'd with
    DOSE_ACTIVE itself in _place_control_logic() to give QUIET = HIGH for the dose's
    OWN duration (already true while DOSE_ACTIVE is HIGH) PLUS this fixed guard after
    -- deliberately triggered on the FALLING edge with a fixed width, not on the rising
    edge with a width trying to track DOSE_ACTIVE's own variable duration (200-800ms
    depending on the DIP preset): a monostable retriggered/sized to chase a variable
    dose length would need re-deriving every time the DIP switches change; anchoring to
    the falling edge with a fixed guard is correct for every preset value without
    modification.
    """
    specs = [
        ("EDGE_LOAD", X_MONO_EDGE, Y_MONO_EDGE, 1, "REWARD_IN", "rising", "22k", "1nF", "REWARD_EDGE_N", True),
        ("EDGE_LOAD", X_MONO_EDGE, Y_MONO_EDGE + SAT_DY * 3, 2, "DOSE_ACTIVE", "rising", "22k", "1nF", "PRESET_LOAD_N", True),
        ("GUARD", X_MONO_GUARD, Y_MONO_GUARD, 1, "DOSE_ACTIVE", "falling", "22k", "1nF", "RATE_LOAD_N", True),
        ("GUARD", X_MONO_GUARD, Y_MONO_GUARD + SAT_DY * 3, 2, "DOSE_ACTIVE", "falling", "510k", "220nF", "GUARD_PULSE", False),
    ]
    # Keyed by PACKAGE (both units of one physical 74HC123 share one reference
    # designator), NOT by (x, y) -- the two units of one package are deliberately
    # placed at DIFFERENT (x, y) (SAT_DY*3 apart, comfortably clear of each unit's own
    # ~18mm pin span) purely for on-sheet legibility, so keying on coordinate would
    # (and, in an earlier draft caught before this was committed, did) silently mint a
    # SEPARATE reference per unit -- four "chips" instead of two, each missing half its
    # own real pins. Same defect class as a coordinate collision, opposite direction:
    # there it was too few references (two nets sharing one point); here it was too
    # many (one physical part split across two).
    pkg_pos = {}
    mono_refs = {}
    for pkg_key, x, y, unit, trig, edge, r_val, c_val, out_net, use_qbar in specs:
        if pkg_key not in mono_refs:
            mono_refs[pkg_key] = sch.next_ref("U")
        ref = mono_refs[pkg_key]
        pkg_pos.setdefault(pkg_key, (x, y))
        pin_map = {1: ("1", "2", "3", "13", "4", "14", "15"),
                   2: ("9", "10", "11", "5", "12", "6", "7")}
        pin_a, pin_b, pin_clr, pin_q, pin_qn, pin_cext, pin_rcext = pin_map[unit]
        pins = sch.place("74xx", "74HC123", ref, "SN74HC123AN", x, y, unit=unit,
                          footprint=FOOTPRINT_SOIC16,
                          extra_props={"Description": "Dual retriggerable monostable multivibrator"})
        if edge == "rising":
            a_net, b_net = "GND", trig
        else:
            a_net, b_net = trig, "+5V"
        for pnum, net in ((pin_a, a_net), (pin_b, b_net), (pin_clr, "+5V")):
            px, py = pin_pos(x, y, pins[pnum])
            sch.label(net, px, py)
        out_pin = pin_qn if use_qbar else pin_q
        other_pin = pin_q if use_qbar else pin_qn
        px, py = pin_pos(x, y, pins[out_pin])
        sch.label(out_net, px, py)
        px, py = pin_pos(x, y, pins[other_pin])
        sch.no_connect(px, py)
        rc_node = f"{out_net}_RC"
        px, py = pin_pos(x, y, pins[pin_cext])
        sch.label(rc_node, px, py)
        px, py = pin_pos(x, y, pins[pin_rcext])
        sch.label(rc_node + "B", px, py)
        two_pin(sch, "Device", "C", "C", c_val, x - SAT_DX, y, rc_node, rc_node + "B",
                footprint=FOOTPRINT_C_SMALL)
        two_pin(sch, "Device", "R", "R", r_val, x - SAT_DX, y + GRID(10.16), rc_node + "B", "+5V",
                footprint=FOOTPRINT_R)

    # FIX ROUND 3: the guard package's own unit 1 is USED again (RATE_LOAD_N, per
    # this function's own docstring) -- pkg_pos["GUARD"] therefore correctly points
    # at (X_MONO_GUARD, Y_MONO_GUARD), unit 1's own origin, since it is once more the
    # FIRST entry for this package in `specs`. No separate tie-off needed.

    for pkg_key, ref in mono_refs.items():
        x, y = pkg_pos[pkg_key]
        # Unit 3 (the shared power pseudo-unit) and the decoupling cap are placed at a
        # column offset in the OPPOSITE (+X) direction from unit 1's own RC timing
        # network (which sits at x-SAT_DX, x-SAT_DX) -- caught by this sheet's own
        # mandatory coordinate-collision scan, not by inspection: an earlier draft
        # placed unit 3 at the bare package origin (x, y), identical to unit 1's own
        # origin, and unit 3's GND pin landed exactly on unit 1's own Clr(+5V) pin --
        # the "multiple_net_names: both +5V and GND are attached to the same items"
        # ERC warning this fix removes. The decoupling cap, placed at the SAME (x, y)
        # by decouple()'s own x-SAT_DX convention, independently collided with unit 1's
        # own Cext/RCext node labels for the identical reason -- two unrelated defects
        # from one root cause (unit 3 sharing unit 1's coordinate), fixed together.
        pwr_x = x + 2 * SAT_DX
        pwr = sch.place("74xx", "74HC123", ref, "SN74HC123AN", pwr_x, y, unit=3)
        gx, gy = pin_pos(pwr_x, y, pwr["8"])
        sch.label("GND", gx, gy)
        vx, vy = pin_pos(pwr_x, y, pwr["16"])
        sch.label("+5V", vx, vy)
        decouple(sch, pwr_x, y)

    refs["monostable_u"] = list(mono_refs.values())


_GATE4_PINS = {1: ("1", "2", "3"), 2: ("4", "5", "6"), 3: ("9", "10", "8"), 4: ("12", "13", "11")}
# Real pin map, common to every classic 14-pin quad-2-input-gate part in this family
# (74x00/02/08/32/86 all share it by design, pin-compatible across function) --
# confirmed directly against the installed 74xx:74HC00 symbol (unit3's OUTPUT, pin 8,
# is numerically BELOW its own inputs 9/10 -- the real, slightly asymmetric 7400-family
# layout, not a tidied-up guess) before relying on it for 74LS08/74LS32 too.


def _gate2(sch, libname, symname, ref, unit, value, x, y, in1, in2, out, footprint=""):
    pins = sch.place(libname, symname, ref, value, x, y, unit=unit, footprint=footprint)
    p1, p2, p3 = _GATE4_PINS[unit]
    for pnum, net in ((p1, in1), (p2, in2)):
        px, py = pin_pos(x, y, pins[pnum])
        sch.label(net, px, py)
    px, py = pin_pos(x, y, pins[p3])
    sch.label(out, px, py)
    return pins


def _tie_unused_gate(sch, libname, symname, ref, unit, value, x, y, footprint=""):
    pins = sch.place(libname, symname, ref, value, x, y, unit=unit, footprint=footprint)
    p1, p2, p3 = _GATE4_PINS[unit]
    for pnum in (p1, p2):
        px, py = pin_pos(x, y, pins[pnum])
        sch.label("GND", px, py)
    px, py = pin_pos(x, y, pins[p3])
    sch.no_connect(px, py)


def _place_control_logic(sch, refs):
    """Step 4b: the ARM gate, the DOSE_ACTIVE latch, the rate-limit latch, and the
    QUIET derivation -- gate-level, built from 2-input AND/OR/NAND packages plus the
    shared 74HC14 inverter package.

    SUBSTITUTION NOTE: 74HC08 (AND) and 74HC32 (OR) have no installed KiCad symbol of
    that exact name (grepped and confirmed -- same situation gen_juicer_interface.py's
    own witness mux hit for "74HC157"). 74LS08/74LS32 ARE installed and extends-free (real pin
    geometry, no flattening needed) -- placed here by that real name, Value overridden
    to the actually-intended HC-family part, exactly the established pattern.

    THE GATE-LEVEL DESIGN (FIX ROUND 1: `ARM` and `RATE_LIMIT_READY` both changed --
    commits 1da1a47/24b3596; FIX ROUND 3: `RATE_LIMIT_READY`'s own latch re-triggered
    from dose completion, and the queue counter gated/latched -- commit a20ea26):

        QUEUE_NOT_EMPTY      = OR(OR(QUEUE_QA,QUEUE_QB), OR(QUEUE_QC,QUEUE_QD))
        ARM_GATE_X           = AND(ARM_SW, PRIME_RAW)
        ARM                  = AND(ARM_GATE_X, PURGE_RAW)             -- contract net, PRODUCED
        RATE_LIMIT_READY_BAR = NAND(RATE_LOAD_N, RATE_LIMIT_READY)    -- rate latch, half 2
        RATE_LIMIT_READY     = NAND(RATE_BO_N, RATE_LIMIT_READY_BAR)  -- rate latch, half 1
        DOSE_ACTIVE_BAR      = NAND(DOSE_DONE_CLK, DOSE_ACTIVE)       -- dose latch, half 2
        DOSE_ACTIVE          = NAND(SET_BAR, DOSE_ACTIVE_BAR)         -- dose latch, half 1
        SET_BAR              = NOT(DOSE_START_POS)
        DOSE_START_POS       = AND(AND(QUEUE_NOT_EMPTY, RATE_LIMIT_READY), AND(ARM, DOSE_ACTIVE_BAR))
        GATED_STEP           = AND(AND(STEP_CLK, ARM), DOSE_ACTIVE)
        STEP                 = OR(GATED_STEP, PRIME_BYPASS_STEP)      -- contract net
        QUIET                = OR(OR(DOSE_ACTIVE, GUARD_PULSE), QUIET_SW)  -- contract net

    QUEUE_OVERFLOW's own gate-level design moved to _place_queue_guard() (fix round 3
    -- it grew from one inverter into a saturating gate plus a real latch, and earned
    its own function).

    `ARM` MOVED HERE FROM A CONSUMED NET (fix round 1): the first build's own hardware
    ARM override (an NPN open-collector pulldown, `_place_prime_purge()`) was flagged
    in that report as assuming Task 9's future driver would tolerate contention against
    it. The coordinator's own fix removes the assumption entirely rather than
    documenting around it: `ARM` is no longer a net two independent sources fight over
    -- it is this sheet's own AND-gate OUTPUT, `ARM = ARM_SW AND NOT PRIME AND NOT
    PURGE`, with `ARM_SW` (the supervisor's own request, a new contract net, consumed)
    as the only other input. `PRIME_RAW`/`PURGE_RAW` ARE `NOT PRIME_ACTIVE`/
    `NOT PURGE_ACTIVE` already -- both idle HIGH (pulled up, per `_place_prime_purge()`)
    and go LOW exactly while their own switch is held, which is precisely the
    complement of the active-HIGH `PRIME_ACTIVE`/`PURGE_ACTIVE` signals
    (`PRIME_ACTIVE = NOT(PRIME_RAW)` already, so `PRIME_RAW = NOT(PRIME_ACTIVE)` by the
    same equation) -- reused directly rather than adding two more inverters. No
    open-drain, no contention, no assumption about any other sheet's own output stage.
    `_place_prime_purge()` no longer places any override transistor at all.

    THE RATE-LIMIT LATCH (fix round 1, replacing the RC monostable entirely; RE-
    TRIGGERED at fix round 3 -- see NOTE4 for both the original RC-tolerance argument
    and the round-3 re-derivation): built identically to the `DOSE_ACTIVE` latch, one
    level down. `RATE_BO_N` is the rate-limit counter's own final `~BO`
    (_place_rate_limit_counter()) -- fires once, 50 `STEP_CLK` edges (50.0-50.5ms,
    see that function's own docstring for the honest precision figure) after the
    counter was last loaded. `RATE_LOAD_N` (fix round 3: a NEW monostable pulse fired
    on DOSE_ACTIVE's own FALLING edge -- dose COMPLETION -- not the LOAD-pulse
    monostable's rising-edge/dose-START pulse used through round 1) resets it back to
    LOW at the END of every dose, regardless of that dose's own length. This is a
    level, not a re-derived timeout: `RATE_LIMIT_READY` reads LOW for exactly the 50
    edges after a dose ENDS and HIGH from the 50th edge onward, with no RC tolerance
    anywhere in the chain, and a FIXED 50ms floor on the gap after every dose
    regardless of preset -- see _place_rate_limit_counter()'s own docstring for why
    round 1's dose-START trigger was wrong at every preset above 1 revolution.

    THE MID-DOSE RE-TRIGGER FIX (unchanged in mechanism since the first build, still
    load-bearing, and now INDEPENDENT of the rate limiter's own timing rather than
    coincidentally protected by it): `DOSE_START_POS`'s own AND tree needs the
    `DOSE_ACTIVE_BAR` term so a new dose can only START once the PREVIOUS one's own
    `~BO` has fired -- unconditionally, because `DOSE_ACTIVE_BAR` reads 0 for the
    entire duration of an active dose regardless of what `RATE_LIMIT_READY` is doing.
    (Round 1's own version of this note argued the fix was needed because the old
    250ms-from-START rate-limit window was shorter than an 800ms dose; that framing
    is now moot -- fix round 3's rate limiter no longer runs concurrently with the
    dose at all, it starts only at completion -- but the AND term itself was never
    contingent on that relationship and stays exactly as it was.) NOTE7 repeats this
    for a reader who has not
    opened this docstring.

    QUEUE decrements on DOSE COMPLETION, not on dose START, as a direct consequence:
    the queue's own count therefore always reads "doses not yet fully delivered",
    correctly including whichever one is currently mid-flight, and the fix above is
    what makes that safe (a second dose cannot be dispatched against the same pending
    count while the first is still using it).
    """
    def gate_pkg(x, y, value, gates):
        """Place one 4-gate package's power unit plus each (unit, in1, in2, out) triple
        in `gates` (fewer than 4 leaves the rest tied off, unused-input convention).

        Each of the 5 units (4 gates + power) is placed at its OWN y = y + (unit-1) x
        GATE_DY, never all at the shared package origin -- gen_juicer_interface.py's
        own Schmitt-inverter package establishes exactly this per-unit vertical stacking, and an
        earlier draft of this function placed every unit at the identical (x, y)
        instead. Caught by kicad-cli sch erc, not by inspection (the exact "invisible
        in a code read" failure mode this task's own brief warns about): four gates'
        worth of pins landing on one point reads as several "Output and Output are
        connected" pin_to_pin errors, one per pair of coincident pins -- see
        task-7-report.md's own ERC section for the actual violation text this fixes.
        """
        ref = sch.next_ref("U")
        used_units = {g[0] for g in gates}
        for unit, in1, in2, out in gates:
            _gate2(sch, "74xx", value[0], ref, unit, value[1], x, y + (unit - 1) * GATE_DY,
                   in1, in2, out, footprint=FOOTPRINT_SOIC14)
        for unit in set(range(1, 5)) - used_units:
            _tie_unused_gate(sch, "74xx", value[0], ref, unit, value[1], x, y + (unit - 1) * GATE_DY)
        pwr_y = y + 4 * GATE_DY
        pwr = sch.place("74xx", value[0], ref, value[1], x, pwr_y, unit=5)
        gx, gy = pin_pos(x, pwr_y, pwr["7"])
        sch.label("GND", gx, gy)
        vx, vy = pin_pos(x, pwr_y, pwr["14"])
        sch.label("+5V", vx, vy)
        decouple(sch, x, y)
        return ref

    u9 = gate_pkg(X_AND_DOSE_START, Y_AND_DOSE_START, ("74LS08", "SN74HC08N"), [
        (1, "QUEUE_NOT_EMPTY", "RATE_LIMIT_READY", "DOSE_START_X"),
        (2, "ARM", "DOSE_ACTIVE_BAR", "DOSE_START_Y"),
        (3, "DOSE_START_X", "DOSE_START_Y", "DOSE_START_POS"),
        (4, "STEP_CLK", "ARM", "STEP_CLK_AND_ARM"),
    ])
    u10 = gate_pkg(X_AND_STEP_ARM, Y_AND_STEP_ARM, ("74LS08", "SN74HC08N"), [
        (1, "STEP_CLK_AND_ARM", "DOSE_ACTIVE", "GATED_STEP"),
        (2, "STEP_CLK", "PRIME_OR_PURGE", "PRIME_BYPASS_STEP"),
        (3, "ARM_SW", "PRIME_RAW", "ARM_GATE_X"),      # fix round 1: the ARM gate,
        (4, "ARM_GATE_X", "PURGE_RAW", "ARM"),         # replacing the NPN override; contract net
    ])
    u11 = gate_pkg(X_OR_STEP_QUIET, Y_OR_STEP_QUIET, ("74LS32", "SN74HC32N"), [
        (1, "GATED_STEP", "PRIME_BYPASS_STEP", "STEP"),          # contract net
        (2, "PRIME_ACTIVE", "PURGE_ACTIVE", "PRIME_OR_PURGE"),
        (3, "DOSE_ACTIVE", "GUARD_PULSE", "QUIET_PARTIAL"),
        (4, "QUIET_PARTIAL", "QUIET_SW", "QUIET"),               # contract net
    ])
    u12 = gate_pkg(X_OR_QUEUE_EMPTY, Y_OR_QUEUE_EMPTY, ("74LS32", "SN74HC32N"), [
        (1, "QUEUE_QA", "QUEUE_QB", "QUEUE_OR_AB"),
        (2, "QUEUE_QC", "QUEUE_QD", "QUEUE_OR_CD"),
        (3, "QUEUE_OR_AB", "QUEUE_OR_CD", "QUEUE_NOT_EMPTY"),
    ])

    # QUIET_SW: THIS BUILD IS INCOMPLETE -- Task 9 (its real producer) does not exist
    # yet, so without this weak (100k) pull-down the STEP/QUIET OR package's own final
    # gate second input would float exactly the way gen_juicer_interface.py's own
    # ARM/DOSE_PULSE/CFG_PULSE would have floated before that sheet's own defensive
    # pull resistors -- same fix, same reasoning. Direction matches QUIET_SW's own
    # idle baseline (inactive = not forcing quiet = LOW, so QUIET's OR does not stick
    # HIGH with nothing driving it). 100k is weak enough that Task 9's real push-pull
    # output will overpower it trivially once that sheet exists, same precedent those
    # three resistors set.
    two_pin(sch, "Device", "R", "R", "100k", X_OR_STEP_QUIET + SAT_DX, Y_OR_STEP_QUIET + 3 * GATE_DY,
            "QUIET_SW", "GND", footprint=FOOTPRINT_R)

    # ARM_SW: same "producer doesn't exist yet" situation, same fix -- fix round 1
    # made ARM_SW (not ARM) the net Task 9 will eventually drive, idle baseline
    # unchanged (disarmed-by-default): pulled to GND so ARM_SW, and therefore ARM
    # itself (AND-gated, never wired-AND), both read LOW with nothing driving them.
    two_pin(sch, "Device", "R", "R", "100k", X_AND_STEP_ARM + SAT_DX, Y_AND_STEP_ARM + 3 * GATE_DY,
            "ARM_SW", "GND", footprint=FOOTPRINT_R)

    # The DOSE_ACTIVE latch -- two cross-coupled NAND gates, the cross-coupling made
    # entirely by matching LABEL TEXT (unit1's 2nd input and unit2's output share the
    # name DOSE_ACTIVE_BAR; unit2's 2nd input and unit1's output share DOSE_ACTIVE),
    # same "connectivity is by label, not by wire" idiom this whole file uses -- no
    # special feedback mechanism needed beyond it.
    u13_ref = sch.next_ref("U")
    _gate2(sch, "74xx", "74HC00", u13_ref, 1, "74HC00", X_LATCHES, Y_LATCHES,
           "SET_BAR", "DOSE_ACTIVE_BAR", "DOSE_ACTIVE", footprint=FOOTPRINT_SOIC14)
    _gate2(sch, "74xx", "74HC00", u13_ref, 2, "74HC00", X_LATCHES, Y_LATCHES + GATE_DY,
           "DOSE_DONE_CLK", "DOSE_ACTIVE", "DOSE_ACTIVE_BAR", footprint=FOOTPRINT_SOIC14)
    # FIX ROUND 1: units 3/4 (tied off in the first build) are now the rate-limit
    # latch -- identical NAND-latch structure to units 1/2, one level down. SET_BAR
    # equivalent is RATE_BO_N (the rate-limit counter's own ~BO, already active LOW --
    # no inversion needed, same reasoning as DOSE_DONE_CLK feeding unit 2 above).
    # FIX ROUND 3: RESET_BAR equivalent is now RATE_LOAD_N (a dose-COMPLETION pulse,
    # _place_monostables()'s own guard-package unit A) -- NOT PRESET_LOAD_N (dose
    # START), which round 1 used and the coordinator's own critical finding traced
    # the sub-35ms-gap regression to. Both this latch and the rate-limit counter
    # itself now reset at dose END, not dose START.
    _gate2(sch, "74xx", "74HC00", u13_ref, 3, "74HC00", X_LATCHES, Y_LATCHES + 2 * GATE_DY,
           "RATE_BO_N", "RATE_LIMIT_READY_BAR", "RATE_LIMIT_READY", footprint=FOOTPRINT_SOIC14)
    _gate2(sch, "74xx", "74HC00", u13_ref, 4, "74HC00", X_LATCHES, Y_LATCHES + 3 * GATE_DY,
           "RATE_LOAD_N", "RATE_LIMIT_READY", "RATE_LIMIT_READY_BAR", footprint=FOOTPRINT_SOIC14)
    pwr13_y = Y_LATCHES + 4 * GATE_DY
    pwr13 = sch.place("74xx", "74HC00", u13_ref, "74HC00", X_LATCHES, pwr13_y, unit=5)
    gx, gy = pin_pos(X_LATCHES, pwr13_y, pwr13["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_LATCHES, pwr13_y, pwr13["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_LATCHES, Y_LATCHES)

    # Five of six inverters this sheet needs, all on one 74HC14 package (6 units):
    # DIR, PRIME/PURGE de-bounce-and-clean, the dose latch's own SET_BAR, and the POR
    # Schmitt buffer (_place_panel_and_por()). Same per-unit pin map
    # gen_juicer_interface.py's own Schmitt-inverter package already established and
    # this file reuses verbatim: unit n -> (in, out) =
    # (1,2)/(3,4)/(5,6)/(9,8)/(11,10)/(13,12), power on unit 7 (7=GND, 14=VCC).
    #
    # FIX ROUND 3: unit 5 (previously QUEUE_CO_N -> QUEUE_OVERFLOW, inverting the
    # queue counter's own raw ~CO) is now TIED OFF, not removed from the package --
    # QUEUE_OVERFLOW is a genuine latch now (_place_queue_guard()), derived from a
    # qualified edge, never from ~CO (see _place_queue_counter()'s own docstring for
    # why a clock-dependent pin was the wrong thing to gate or invert in the first
    # place). No new use was found for the freed unit, so it is tied off rather than
    # left to look reusable.
    u14_ref = sch.next_ref("U")
    inv_map = [
        (1, "1", "2", "PURGE_ACTIVE", "DIR"),                # contract net DIR
        (2, "3", "4", "PRIME_RAW", "PRIME_ACTIVE"),
        (3, "5", "6", "PURGE_RAW", "PURGE_ACTIVE"),
        (4, "9", "8", "DOSE_START_POS", "SET_BAR"),
        (6, "13", "12", "POR_RC_RAW", "POR"),
    ]
    for unit, in_p, out_p, in_net, out_net in inv_map:
        uy = Y_INVERTERS + (unit - 1) * GATE_DY
        pins = sch.place("74xx", "74HC14", u14_ref, "SN74HCT14D", X_INVERTERS, uy, unit=unit,
                          footprint=FOOTPRINT_SOIC14)
        px, py = pin_pos(X_INVERTERS, uy, pins[in_p])
        sch.label(in_net, px, py)
        px, py = pin_pos(X_INVERTERS, uy, pins[out_p])
        sch.label(out_net, px, py)
    tie_uy = Y_INVERTERS + 4 * GATE_DY  # unit 5's own origin
    tie_pins = sch.place("74xx", "74HC14", u14_ref, "SN74HCT14D", X_INVERTERS, tie_uy, unit=5,
                          footprint=FOOTPRINT_SOIC14)
    px, py = pin_pos(X_INVERTERS, tie_uy, tie_pins["11"])
    sch.label("GND", px, py)
    px, py = pin_pos(X_INVERTERS, tie_uy, tie_pins["10"])
    sch.no_connect(px, py)
    pwr14_y = Y_INVERTERS + 6 * GATE_DY
    pwr14 = sch.place("74xx", "74HC14", u14_ref, "SN74HCT14D", X_INVERTERS, pwr14_y, unit=7)
    gx, gy = pin_pos(X_INVERTERS, pwr14_y, pwr14["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_INVERTERS, pwr14_y, pwr14["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_INVERTERS, Y_INVERTERS)

    refs["and_u"] = [u9, u10]
    refs["or_u"] = [u11, u12]
    refs["latch_u"] = u13_ref
    refs["inverter_u"] = u14_ref


def _place_rate_limit_counter(sch, refs):
    """FIX ROUND 1 (commits 1da1a47, 24b3596): the hardware rate limiter, rebuilt as a
    crystal-derived counter after the first build's RC monostable was found to have a
    tolerance budget the recorded data's own interpretation depends on -- see NOTE4.

    FIX ROUND 3 (commit a20ea26) -- RE-TRIGGERED FROM DOSE COMPLETION, NOT DOSE START,
    AND RECOUNTED FOR 50ms, NOT 250ms. Round 1's own version loaded on `PRESET_LOAD_N`
    (dose START) and counted 250ms from THERE, which is only correct at the 1-revolution
    preset (200ms dose + 50ms gap = 250ms). At 2-4 revolutions (400-800ms doses, all
    spec-legal, Sec.4.2), `RATE_LIMIT_READY` was already true well before the dose
    ENDED, so the very next dose could start within gate delays of `DOSE_DONE_CLK` --
    reintroducing the sub-35ms-gap failure rounds 1/2 existed to prevent, through a
    different door. The margin design spec Sec.2.2 needs is a gap AFTER the dose, not
    a period FROM its start -- so this counter now loads on `RATE_LOAD_N` (a fresh
    ~10us pulse this file's own monostable package fires on DOSE_ACTIVE's FALLING
    edge -- i.e. dose completion -- see _place_monostables()'s own docstring, "guard
    package" unit A) and counts only 50 STEP_CLK edges, giving a FIXED 50ms gap after
    EVERY dose regardless of its own length: period = dose duration + 50ms (250ms/4
    doses-per-second at 1 revolution, unchanged; 850ms/1.18 doses-per-second at 4 --
    a FALLING sustained rate at longer presets, which is the correct welfare property,
    not a regression: a fixed doses/s cap would let a 4-revolution preset move 4x the
    volume/s of a 1-revolution one, and volume rate is what matters to the animal.

    Two cascaded 74HC193 (8 bits, ripple-borrow, LSB->MSB -- identical cascading
    technique to _place_down_counter(), one level smaller), preset HARDWIRED to 49
    (never DIP-switch-set -- this is an architectural constant, not a commissioning
    value): binary 00110001 -- low nibble 0001 (A=1,B=0,C=0,D=0), high nibble 0011
    (A=1,B=1,C=0,D=0). Loaded on `RATE_LOAD_N`, then counts down on `STEP_CLK`
    directly -- free-running, not gated, same simplification `_place_down_counter()`
    already uses: 49, 48, ..., 1, 0, then the 50th edge underflows (0 -> 255) and the
    MSB stage's own `~BO` pulses LOW then back HIGH. That rising edge is `RATE_BO_N`,
    consumed by `_place_control_logic()`'s own rate-limit latch as its
    SET_BAR-equivalent input.

    THE FENCEPOST, worked through rather than assumed: loading N and counting down,
    the K-th DOWN edge leaves the count at N-K; the count first goes negative (borrow)
    at K=N+1. For the borrow to land on the 50th edge, N+1=50, i.e. N=49, not 50.
    Preset 50 would have given 51 edges.

    THE HONEST FIGURE, not overstated (fix round 3 -- the coordinator's own finding):
    50 STEP_CLK edges is 50.000ms of COUNTING, cycle-accurate at the crystal's own
    ~50ppm -- but the DERIVED `~BO` SIGNAL itself is level-sensitive (LOW exactly
    while count==0000 AND the DOWN pin is currently LOW), not a clean synchronous
    edge count, so its own assertion can lag the 50th edge by up to one STEP_CLK
    HALF-PERIOD (~0.5ms, since STEP_CLK is a ~50% duty 1kHz square wave). The real
    figure is 50.0-50.5ms, not a bare "50.000ms" -- immaterial to the margin (still
    comfortably clear of the 35ms config-pulse ceiling) but not what a decoder should
    be told if asked for the exact number.

    CPU (count-up, pin 5) tied +5V on both stages -- never used. CLR (pin 14) tied to
    `POR`, same power-on-clear net as the queue and dose down-counter, for the same
    reason (an undefined power-on count here would give an undefined, possibly-zero
    rate-limit window at first boot, defeating the welfare limit on the very first
    dose after power-up). `~CO` and QA-QD unused on both stages, no_connect --
    nothing external reads this counter's instantaneous value, only its borrow event.
    """
    stage_refs = []
    presets = (
        (X_RATE_COUNTER, "+5V", "GND", "GND", "GND"),          # LSB: A,B,C,D = 1,0,0,0 = 0x1
        (X_RATE_COUNTER + DOWN_COUNTER_DX, "+5V", "+5V", "GND", "GND"),  # MSB: 1,1,0,0 = 0x3
    )
    down_in = "STEP_CLK"  # LSB's own DOWN source -- free-running, not gated (same
    # simplification _place_down_counter() already uses for its own LSB stage)
    for i, (x, a_net, b_net, c_net, d_net) in enumerate(presets):
        ref = sch.next_ref("U")
        pins = sch.place("74xx", "74HC193", ref, "74HC193", x, Y_RATE_COUNTER,
                          footprint=FOOTPRINT_SOIC16,
                          extra_props={"Description": f"4-bit down-counter, nibble {i} of the "
                                                       f"fixed 49-count (50ms) rate-limit timer"})
        down_net = down_in if i == 0 else "RATE_BORROW_0"
        bo_net = "RATE_BO_N" if i == 1 else "RATE_BORROW_0"
        used = {
            "15": a_net, "1": b_net, "10": c_net, "9": d_net,
            "11": "RATE_LOAD_N", "14": "POR",
            "5": "+5V", "4": down_net, "13": bo_net,
            "8": "GND", "16": "+5V",
        }
        for num, net in used.items():
            px, py = pin_pos(x, Y_RATE_COUNTER, pins[num])
            sch.label(net, px, py)
        for num in ("3", "2", "6", "7", "12"):
            px, py = pin_pos(x, Y_RATE_COUNTER, pins[num])
            sch.no_connect(px, py)
        decouple(sch, x, Y_RATE_COUNTER)
        stage_refs.append(ref)

    refs["rate_limit_counter_u"] = stage_refs


def _place_preset_readback(sch, refs):
    """FIX ROUND 1 (commits 1da1a47, 24b3596): the supervisor must both VALIDATE the
    16-bit step preset (design spec Sec.4.2: a non-multiple of 200, or outside 1-4
    revolutions, is a configuration error it refuses to arm on) and ANNOUNCE it (Sec.
    2.2.1) -- so it needs the value, and 16 more parallel nets is the wrong way to
    move it (Task 7's own CONTRACT_NETS is not a place to add 16 entries for one
    number). Two cascaded 74HC165 (real, installed, extends-free -- no substitution
    needed) parallel-load the SAME 16 `DIP_BITn` nets `_place_down_counter()` already
    wires to the down-counter's own preset inputs (one physical DIP switch position,
    two independent consumers -- no duplicate switches), then shift the whole word out
    serially over exactly three wires.

    PIN FUNCTION, real, extracted before wiring: `~PL` (pin 1, active LOW) is
    parallel-load -- while LOW, Q7 tracks D7 combinatorially; must be HIGH to shift.
    `CP` (pin 2) is the shift clock, rising-edge. `~CE` (pin 15, active LOW) is clock
    inhibit -- tied GND (permanently enabled), same "active-low enable tied
    permanently enabled" convention `gen_juicer_interface.py`'s own witness mux's
    `/E` pin already established for this project. `DS` (pin 10) is the serial
    input, for cascading. `Q7`/`~Q7` (pins 9/7) are the serial outputs.

    CASCADE: the FAR stage (bits 8-15) has its own `DS` tied GND (nothing feeds
    into the start of the chain) and its `Q7` feeds the NEAR stage (bits 0-7)'s own
    `DS`. The near stage's `Q7` is `PRESET_DATA` -- the one wire the supervisor
    actually reads. Exact serial bit order (which of the 16 bits appears first
    after a load-then-clock sequence) is a property of this real, standard cascade,
    documented here rather than asserted, for Task 9's own firmware to read off
    directly: the far stage (bits 8-15) is FARTHER from the output, so ITS bits
    shift out LAST.

    `~PL` = `PRESET_LOAD`, `CP` = `PRESET_CLK` -- BOTH newly consumed contract nets,
    driven by the supervisor (the natural master of a readout it initiates), undriven
    until Task 9 exists. Given weak defaults matching each pin's own safe idle
    reading: `PRESET_LOAD` pulled to +5V (idle = shift mode, not continuously
    re-loading), `PRESET_CLK` pulled to GND (idle LOW, so the supervisor's first real
    clock pulse is a clean rising edge) -- same "producer doesn't exist yet" pattern
    as `QUIET_SW`/`ARM_SW`, same fix.
    """
    # Pull resistors placed at a THIRD column (X_PRESET_SHIFT - 2*SAT_DX), clear of
    # BOTH the near stage's own pins AND its decoupling cap (which decouple() itself
    # places at X_PRESET_SHIFT-SAT_DX) -- an earlier draft used X_PRESET_SHIFT-SAT_DX
    # for these too and put the PRESET_LOAD pull-up's own pin exactly on top of that
    # decoupling cap's GND pin, caught by the coordinate-collision scan as a
    # GND/PRESET_LOAD merge.
    two_pin(sch, "Device", "R", "R", "100k", X_PRESET_SHIFT - 2 * SAT_DX, Y_PRESET_SHIFT,
            "+5V", "PRESET_LOAD", footprint=FOOTPRINT_R)
    two_pin(sch, "Device", "R", "R", "100k", X_PRESET_SHIFT - 2 * SAT_DX, Y_PRESET_SHIFT + SAT_DY,
            "PRESET_CLK", "GND", footprint=FOOTPRINT_R)

    stage_refs = []
    stages = (
        (X_PRESET_SHIFT, [f"DIP_BIT{n}" for n in range(0, 8)], "SHIFT_8_15", "PRESET_DATA"),   # near stage
        (X_PRESET_SHIFT + DOWN_COUNTER_DX, [f"DIP_BIT{n}" for n in range(8, 16)], "GND", "SHIFT_8_15"),  # far stage
    )
    for x, bit_nets, ds_net, q7_net in stages:
        ref = sch.next_ref("U")
        pins = sch.place("74xx", "74HC165", ref, "74HC165", x, Y_PRESET_SHIFT,
                          footprint=FOOTPRINT_SOIC16,
                          extra_props={"Description": "8-bit parallel-in/serial-out shift "
                                                       "register -- preset readback"})
        d_pins = {0: "11", 1: "12", 2: "13", 3: "14", 4: "3", 5: "4", 6: "5", 7: "6"}
        used = {
            "1": "PRESET_LOAD", "2": "PRESET_CLK", "15": "GND",   # ~PL, CP, ~CE
            "10": ds_net, "9": q7_net,
            "8": "GND", "16": "+5V",
        }
        for bit_offset, pnum in d_pins.items():
            used[pnum] = bit_nets[bit_offset]
        for num, net in used.items():
            px, py = pin_pos(x, Y_PRESET_SHIFT, pins[num])
            sch.label(net, px, py)
        px, py = pin_pos(x, Y_PRESET_SHIFT, pins["7"])   # ~Q7, unused complementary output
        sch.no_connect(px, py)
        decouple(sch, x, Y_PRESET_SHIFT)
        stage_refs.append(ref)

    refs["preset_shift_u"] = stage_refs


def _place_prime_purge(sch, refs):
    """Step 5a: PRIME (forward) and PURGE (reverse) -- two momentary panel switches
    that run the head continuously, bypassing the dose counter entirely, and that must
    force the witness line into FAULT and de-assert ARM in hardware for their whole
    duration (NOTE6, verbatim quote).

    PRIME and PURGE (Switch:SW_Push, momentary NO): each switch's far side idles HIGH
    via its own 10k pull-up (PRIME_RAW/PURGE_RAW), pulled LOW while physically held;
    two units of the shared inverter package (_place_control_logic()) Schmitt-clean
    each into an active-HIGH PRIME_ACTIVE/PURGE_ACTIVE -- debounce is not
    safety-critical here (a bounced edge during PRIME/PURGE only costs a harmless
    extra or missing step or two while the head is already running continuously and
    uncounted; see NOTE6's own "never contaminate the welfare count" -- that property
    comes from ARM/witness gating, not from clean switch edges), but a Schmitt buffer
    is cheap and this project's own established convention for every real-world
    mechanical input (gen_juicer_interface.py's own Schmitt-inverter stage), so it is
    used here too rather than argued away.

    STEP/DIR BYPASS: PRIME_OR_PURGE (_place_control_logic(), one gate on the shared
    STEP/QUIET OR package) AND'd with STEP_CLK gives PRIME_BYPASS_STEP, OR'd into
    STEP alongside the normal dose path (another gate on that same package) -- so
    either switch alone drives the head continuously at the raw 1kHz step rate for as
    long as it is held, completely bypassing the queue and the down-counter. DIR
    (_place_control_logic(), one unit of the shared inverter package) =
    NOT(PURGE_ACTIVE): HIGH
    (forward) whenever PURGE is not held -- normal dosing AND PRIME both want forward,
    so one inverter correctly serves all three cases (normal / prime / purge) with no
    separate case for "normal operation" to get wrong.

    THE ARM GATE (FIX ROUND 1 -- replaces an NPN open-collector override entirely,
    not merely re-documents it): the first build de-asserted ARM via a transistor
    pulling the net LOW, flagged in that report as assuming Task 9's own future driver
    would tolerate contention against it. That assumption is gone, not satisfied:
    `_place_control_logic()` now makes `ARM` this sheet's own AND-gate OUTPUT --
    `ARM = ARM_SW AND NOT PRIME AND NOT PURGE` -- with `ARM_SW` (a new contract net)
    as the supervisor's own request. `PRIME_RAW`/`PURGE_RAW` (this function's own
    switch nodes, BEFORE the Schmitt clean-up) serve directly as the "NOT PRIME"/
    "NOT PURGE" terms: each already idles HIGH and goes LOW exactly while its switch
    is held, which is the exact complement of `PRIME_ACTIVE`/`PURGE_ACTIVE` by the
    same equation that defines them (`PRIME_ACTIVE = NOT(PRIME_RAW)`), so no extra
    inverter is needed to get "NOT PRIME" -- it already exists under a different name.
    No open-drain, no contention, no assumption about anyone else's output stage:
    `ARM = 0` whenever either switch is held, full stop, by construction of an AND
    gate, not by one signal overpowering another.

    THIS SHEET NOW PRODUCES `ARM` (CONTRACT_NETS updated to match) -- Task 6's own
    witness mux, which consumes `ARM`, is unaffected: it never cared who produced it
    (the coordinator's own note, confirmed true by inspection -- that mux reads `ARM`
    by label like any other global net).

    THE EMERGENT WITNESS-FAULT PROPERTY, worth recording because it is not obvious:
    this sheet does NOT separately force the witness line anywhere -- de-asserting ARM
    is sufficient by construction, because gen_juicer_interface.py's own witness mux
    (Task 6, already committed) already gives WITNESS_OUT = ARM ? DOSE_PULSE :
    CFG_PULSE, and CFG_PULSE idles HIGH (that sheet's own defensive pull resistor
    holds it at +5V, matching
    spec Sec.2.2.1's "otherwise HIGH" framing for the config channel). ARM LOW during
    PRIME/PURGE therefore selects CFG_PULSE onto WITNESS_OUT, which reads continuously
    HIGH absent an active configuration announcement -- exactly "HIGH beyond T_fault"
    per spec Sec.2.2's own table, i.e. FAULT. No new logic on this sheet reaches the
    witness line directly; the property falls out of a gate Task 6 already built,
    triggered by the one thing this sheet's own AND gate now produces (ARM).

    A DOSE INTERRUPTED MID-FLIGHT BY PRIME/PURGE simply pauses, not corrupts: ARM
    dropping cuts GATED_STEP (_place_control_logic()) immediately, freezing the
    down-counter mid-count (its own DOWN clock stops changing) while DOSE_ACTIVE stays
    latched HIGH (nothing resets it -- ~BO cannot fire on a frozen counter) and QUIET
    stays asserted throughout (a beneficial side effect: priming/purging disturbs the
    line, so gating the air sensor off for it is exactly the right behaviour, not
    merely a tolerated one). Once PRIME/PURGE releases and ARM returns, stepping
    resumes from exactly where it stopped and completes normally -- the queue was never
    touched (it only decrements on the completion event, which has not yet happened),
    so no dose is lost or double-counted.
    """
    for ref_prefix, x, y, raw_net in (
        ("SW", X_SWP, Y_SWP, "PRIME_RAW"),
        ("SW", X_SWG, Y_SWG, "PURGE_RAW"),
    ):
        sw_ref = sch.next_ref(ref_prefix)
        pins = sch.place("Switch", "SW_Push", sw_ref,
                          "PRIME (momentary, forward)" if raw_net == "PRIME_RAW"
                          else "PURGE (momentary, reverse)",
                          x, y, footprint=FOOTPRINT_SW_PUSH)
        px, py = pin_pos(x, y, pins["1"])
        sch.label("GND", px, py)
        px, py = pin_pos(x, y, pins["2"])
        sch.label(raw_net, px, py)
        two_pin(sch, "Device", "R", "R", "10k", x + SAT_DX, y, raw_net, "+5V", footprint=FOOTPRINT_R)
        refs[f"{raw_net.lower()}_sw"] = sw_ref
    # FIX ROUND 1: the NPN open-collector ARM-override transistor is REMOVED -- ARM
    # is now this sheet's own AND-gate output (_place_control_logic()), not a net any
    # switch here pulls directly. X_QOV/Y_QOV (the override's old panel-row slot) is
    # left unused rather than reclaimed, so a future diff against the first build's
    # own layout stays legible.


def _place_panel_and_por(sch, refs):
    """Step 5b: the panel that must not glow -- a momentary-only health-check button,
    and this sheet's own power-on-clear (POR).

    The health-check button, a series resistor, and an LED: a single momentary
    button in series with a current-limit resistor
    and an LED, straight across +5V/GND -- no latch, no logic, nothing to hold it lit
    a moment longer than the button is physically pressed. This is deliberately a bare
    power-presence check ("is +5V actually up") and NOT an attempt to encode battery
    voltage or any other health metric: no such measurement reaches this sheet
    (CONTRACT_NETS carries no health/voltage input), and inventing one here would be
    scope this sheet was not asked for. NOTE6 (verbatim quote) is why this exists at
    all rather than a normal power LED.

    POR: a 100k resistor and a 1uF capacitor from +5V charge POR_RC_RAW from 0V
    toward +5V with a ~100ms time constant after power-up; _place_control_logic()'s
    own shared inverter package (one Schmitt unit) inverts it, so the POR net this
    sheet actually uses is HIGH
    immediately at cold power-on and falls LOW (Schmitt threshold, roughly RC*0.7-0.8,
    ~75-80ms here) once the cap has charged -- a clean, de-glitched, ACTIVE-HIGH reset
    pulse feeding CLR on the queue counter and all four down-counter stages
    (_place_queue_counter(), _place_down_counter()). Closes a real gap, not a tidiness
    extra: without it, both counters power up in an UNDEFINED state, and an undefined
    QUEUE count is not a benign bookkeeping error -- once armed, the box would
    physically deliver however many doses that undefined count happened to read. The
    DOSE_ACTIVE latch is deliberately NOT wired to POR directly (see
    _place_control_logic()'s own docstring for why ARM's own independent power-up-LOW
    guarantee already makes any transient latch ambiguity harmless: GATED_STEP needs
    ARM regardless, so no step can escape even if DOSE_ACTIVE briefly powers up wrong).
    """
    sw_ref = sch.next_ref("SW")
    pins = sch.place("Switch", "SW_Push", sw_ref, "Health check (momentary, press-to-light)",
                      X_SWC, Y_SWC, footprint=FOOTPRINT_SW_PUSH)
    px, py = pin_pos(X_SWC, Y_SWC, pins["1"])
    sch.label("+5V", px, py)
    px, py = pin_pos(X_SWC, Y_SWC, pins["2"])
    sch.label("CHECK_NODE", px, py)
    r_led = two_pin(sch, "Device", "R", "R", "330", X_SWC + SAT_DX, Y_SWC,
                     "CHECK_NODE", "CHECK_LED_A", footprint=FOOTPRINT_R)
    led_ref = sch.next_ref("D")
    led_pins = sch.place("Device", "LED", led_ref, "Health check (momentary only)",
                          X_SWC + 2 * SAT_DX, Y_SWC, footprint=FOOTPRINT_LED)
    px, py = pin_pos(X_SWC + 2 * SAT_DX, Y_SWC, led_pins["2"])   # A (anode)
    sch.label("CHECK_LED_A", px, py)
    px, py = pin_pos(X_SWC + 2 * SAT_DX, Y_SWC, led_pins["1"])   # K (cathode)
    sch.label("GND", px, py)

    r_por = two_pin(sch, "Device", "R", "R", "100k", X_POR, Y_POR,
                     "+5V", "POR_RC_RAW", footprint=FOOTPRINT_R)
    c_por = two_pin(sch, "Device", "C", "C", "1uF", X_POR, Y_POR + SAT_DY,
                     "POR_RC_RAW", "GND", footprint=FOOTPRINT_C_SMALL)

    refs["check_sw"] = sw_ref
    refs["check_led_r"] = r_led
    refs["check_led_d"] = led_ref
    refs["por_r"] = r_por
    refs["por_c"] = c_por


def _place_annotations(sch):
    """Every Sch.text() note the brief asks for. NOTE2, NOTE4, and the two quotes in
    NOTE6 are VERBATIM (em-dashes rendered as "--", matching every sibling sheet's own
    plain-text convention) -- reproduced exactly, wrapped only at existing clause
    boundaries, same practice every sibling _place_annotations() establishes.
    """
    note_block(sch, [
        "STEP 1 -- STEP CLOCK: 4.096 MHz crystal / 74HC4060 divider (Q12 = /4096) =",
        "1000.000 Hz STEP_CLK exactly. Real, but deliberately NOT a contract net -- it",
        "never leaves this sheet.",
        "",
        "THE VALUE AND ITS CONSEQUENCE FOR T_fault (a decoder needs this number, and",
        "this sheet is where it is true): Task 1's part-selection research found the",
        "adopted motor (NEMA11-13-01D-AMT112S, 0.67 A/phase) clears the real torque",
        "constraint at the NOMINAL 200 ms dose (200 steps @ 1000 steps/s) -- the",
        "documented fallback that would have forced a 300 ms dose (667 Hz step rate,",
        "T_fault 400ms -> 500ms) was NOT invoked. This clock is 1000 Hz, not 667 Hz,",
        "and T_fault is 400 ms (200 ms dose + 200 ms margin, design spec Sec.2.2),",
        "because that constraint was actually met, not assumed met.",
        "",
        "LAYOUT CONSTRAINTS FOR TASK 12 (spec Sec.7.5, CK-001/002/003) -- this is a",
        "clock and must be treated as an EMI source, not pure timing:",
        "  1. Route STEP_CLK and the crystal chain (the crystal, its series and",
        "     feedback resistors, its two load caps, and the divider's own pins",
        "     9/10/11) on an INNER layer -- outer-layer microstrip radiates more",
        "     than shielded stripline.",
        "  2. Keep the STEP_CLK net UNDER 100 mm total.",
        "  3. Keep every segment of it AT LEAST 10 mm from either BNC (the two panel",
        "     connectors on interface.kicad_sch) -- a clock near a connector aperture",
        "     couples into the attached cable and turns the coax into the radiator.",
    ], X_NOTE, Y_NOTE1)

    note_block(sch, [
        "STEP 2 -- EDGE DETECT AND THE DOSE QUEUE (verbatim):",
        "",
        "\"Edge-triggered. Pulse width carries no information. wl-expcontroller's S6",
        "section 4 used to read 'Volume is time (ml per ms)'; a peristaltic pump's",
        "ml-per-ms is non-linear at short pulse widths, so honouring that would",
        "corrupt welfare accounting in exactly the regime the rig uses most. Volume is",
        "doses. See the interface note.\"",
        "",
        "Structurally enforced, not merely observed: the REWARD-edge-shaper",
        "monostable turns REWARD_IN's rising edge into a FIXED ~10us pulse regardless",
        "of how long REWARD_IN itself stayed HIGH -- the queue counter physically",
        "cannot see the input's own pulse width, because nothing downstream of the",
        "monostable carries it.",
    ], X_NOTE, Y_NOTE2)

    note_block(sch, [
        "STEP 3 -- THE DOWN-COUNTER PRESET, IN WHOLE REVOLUTIONS. Four cascaded",
        "74HC193 (NOT two 74HC40103 -- no such symbol exists in this machine's",
        "installed KiCad libraries; see _place_down_counter()'s own docstring for the",
        "substitution). Value = revolutions x 200 steps, set directly by 16 raw DIP",
        "switch positions (the two 8-way DIP banks).",
        "",
        "WHY THE 1-4 REVOLUTION BOUND EXISTS (it looks arbitrary otherwise): a preset",
        "that is not a whole number of revolutions leaves the rotor at a different",
        "phase each dose, and dose-to-dose variability then follows the head's own",
        "flow ripple (design spec Sec.5.2). An unbounded preset lets the witness pulse",
        "grow until it is indistinguishable from a stuck line (spec Sec.2.2's own",
        "T_fault framing depends on a bounded dose length).",
        "",
        "THE BOUND IS ENFORCED BY THE SUPERVISOR, NOT BY THIS HARDWARE (spec Sec.4.2:",
        "\"a preset that is not a multiple of 200, or is outside 1-4 revolutions, is a",
        "configuration error: the supervisor detects it and refuses to assert ARM\").",
        "These 16 switches can physically be set to any of 65536 patterns; nothing on",
        "this sheet stops a nonsense value being set. See NOTE8.",
        "",
        "THIS IS A COMMISSIONING SETTING, NOT THE REWARD-SCALING MECHANISM. Routine",
        "reward-magnitude variation is by BURST COUNT from the task (decision 3) --",
        "these switches exist so the box can be brought up against a different head",
        "geometry, or recovered after a tube-bore change, not touched session to",
        "session.",
    ], X_NOTE, Y_NOTE3)

    note_block(sch, [
        "STEP 4 -- ARM GATE AND THE HARDWARE RATE LIMITER (verbatim, still true of the",
        "welfare property; the MECHANISM below is fix rounds 1 and 3, commits",
        "1da1a47/24b3596/a20ea26):",
        "",
        "\"This monostable is a welfare limit. It is independent of the supervisor and",
        "of the queue: no firmware state, and no burst from the task, can raise the",
        "dose rate above 4/s. The 50 ms LOW between dose pulses that keeps consecutive",
        "doses separable on the witness line is a consequence of this part, so",
        "changing it changes how the recorded line decodes.\"",
        "",
        "FIX ROUND 1 -- WHY THIS IS A COUNTER, NOT THE RC MONOSTABLE THE QUOTE ABOVE",
        "ORIGINALLY DESCRIBED: a 74HC123 varies +-20% once K-factor/R/C tolerances",
        "stack, against a tolerance budget this margin cannot survive (round 3 below",
        "gives the real numbers). A timing constant the RECORDED DATA'S OWN",
        "INTERPRETATION depends on does not belong in an RC network -- count STEP_CLK",
        "instead (_place_rate_limit_counter()).",
        "",
        "FIX ROUND 3 -- ROUND 1 GOT THE TRIGGER WRONG, NOT JUST THE TOLERANCE: it timed",
        "250ms from dose START, which is only a correct 50ms-after-END gap at the",
        "1-revolution preset. 2-4 revolutions are SPEC-LEGAL presets (Sec.4.2), not",
        "misuse, and at every one of them the old design left the gap at ~1ms (gate",
        "delays only) once the dose actually finished:",
        "  1 rev, 200ms dose, ready at 250ms after START -> gap  50ms  (ok)",
        "  2 rev, 400ms dose, ready at 250ms after START -> gap  ~1ms  (doses merge)",
        "  3 rev, 600ms dose, ready at 250ms after START -> gap  ~1ms  (doses merge)",
        "  4 rev, 800ms dose, ready at 250ms after START -> gap  ~1ms  (doses merge)",
        "Two doses then decode as a CONFIGURATION FRAME -- the exact failure rounds",
        "1/2 existed to prevent, reintroduced through a different door.",
        "",
        "THE FIX: the rate-limit counter now loads on RATE_LOAD_N, a pulse fired on",
        "DOSE_ACTIVE's own FALLING edge -- dose COMPLETION, not start -- and counts",
        "only 50 STEP_CLK edges (preset 49; fencepost: N+1 edges to borrow, so N=49",
        "gives the 50th edge). RATE_LIMIT_READY therefore reads LOW for 50.0-50.5ms",
        "AFTER EVERY DOSE'S OWN COMPLETION (not overstated as a bare \"50.000ms\" --",
        "the ~BO signal itself is level-sensitive, lagging the true edge count by up",
        "to one STEP_CLK half-period, ~0.5ms; immaterial to the margin, stated",
        "honestly anyway), regardless of that dose's own length:",
        "  1 rev: period = 200 + 50  =  250ms ->  4.0  doses/s (unchanged)",
        "  2 rev: period = 400 + 50  =  450ms ->  2.2  doses/s",
        "  3 rev: period = 600 + 50  =  650ms ->  1.5  doses/s",
        "  4 rev: period = 800 + 50  =  850ms ->  1.18 doses/s",
        "",
        "THE FALLING RATE AT LONGER PRESETS IS THE CORRECT WELFARE PROPERTY, NOT A",
        "REGRESSION: a fixed doses/s cap would let a 4-revolution preset move 4x the",
        "VOLUME per second of a 1-revolution one. Volume rate is what matters to the",
        "animal; dose rate was a proxy that only coincided with it at exactly one",
        "setting.",
    ], X_NOTE, Y_NOTE4)

    note_block(sch, [
        "STEP 5 -- DOSE_ACTIVE AND THE QUIET DERIVATION. QUIET = OR(DOSE_ACTIVE,",
        "GUARD_PULSE, QUIET_SW), built from two of the shared 74LS32-rooted OR gates.",
        "",
        "THIS REFINES DESIGN SPEC SEC.4.3, which gives the supervisor SOLE control of",
        "QUIET -- see the plan's own \"Net naming convention\" note. Gating the air",
        "sensor is noise hygiene, not safety (design spec Sec.6.2: the 5kHz ABD05",
        "measuring cycle sits in the spike band), but the dose WINDOW is known",
        "precisely HERE (DOSE_ACTIVE is this sheet's own latch output) and only",
        "approximately by firmware, and the hardware term costs exactly one",
        "monostable (the guard package's own unit B). The supervisor keeps the",
        "ability to force quiet",
        "(QUIET_SW, OR'd in, contract net, undriven until Task 9 exists); it loses",
        "sole control. Task 17 reflects this back into the spec (plan-level note,",
        "already recorded).",
        "",
        "GUARD_PULSE is anchored to DOSE_ACTIVE's FALLING edge with a FIXED ~50ms",
        "width (the guard package's own unit B), not to the rising edge with a width",
        "sized to the dose itself: the dose portion of QUIET's coverage is already",
        "given for free by DOSE_ACTIVE being OR'd in directly, so the guard only ever",
        "needs to add a fixed tail -- correct at every DIP-switch preset (200-800ms)",
        "with no re-derivation, where a rising-edge-triggered monostable sized for",
        "\"dose + guard\" would need re-sizing every time the preset changed.",
    ], X_NOTE, Y_NOTE5)

    note_block(sch, [
        "STEP 6 -- PRIME, PURGE, AND THE PANEL THAT MUST NOT GLOW (verbatim):",
        "",
        "\"Priming and purging hold the witness HIGH -- the record shows 'not armed',",
        "never a flood of phantom doses. Prime and purge can never contaminate the",
        "welfare count. This is not a convenience interlock; it is what keeps a count",
        "of delivered pulses meaning what it says.\"",
        "",
        "Both switches de-assert ARM in hardware -- not only via the supervisor -- via",
        "an AND gate, not a contested net (FIX ROUND 1, commit 1da1a47: ARM = ARM_SW",
        "AND NOT PRIME AND NOT PURGE, _place_control_logic()). The first build used an",
        "NPN open-collector pulldown here; removed, not merely re-justified, once ARM",
        "became this sheet's own gate output rather than a net two sources shared. The",
        "witness-into-FAULT property is an EMERGENT consequence of ARM=0, not separate",
        "logic: see _place_prime_purge()'s own docstring for exactly how ARM LOW",
        "routes through Task 6's already-committed witness mux to a continuously-HIGH",
        "WITNESS_OUT.",
        "",
        "PANEL INDICATION IS MOMENTARY-CHECK ONLY (verbatim):",
        "",
        "\"Nothing on this panel may be a continuously-lit light source in front of an",
        "animal performing visual psychophysics -- wl-shook decision 11, and this box",
        "sits 1.5 m from the animal in mounting case B. Liveness is carried by the",
        "witness line, in the recorded data, where it is more useful than on a panel",
        "nobody is watching.\"",
        "",
        "The health-check button and LED (_place_panel_and_por()): a bare",
        "power-presence check, no logic, no latch -- lit only for as long as the",
        "button is physically held.",
    ], X_NOTE, Y_NOTE6)

    note_block(sch, [
        "CONTROL-LOGIC DESIGN NOTES (full derivation: _place_control_logic()'s own",
        "docstring).",
        "",
        "THE MID-DOSE RE-TRIGGER FIX: DOSE_START_POS = AND(AND(QUEUE_NOT_EMPTY,",
        "RATE_LIMIT_READY), AND(ARM, DOSE_ACTIVE_BAR)) -- the DOSE_ACTIVE_BAR term is",
        "load-bearing, not decoration. Without it, a queued burst longer than one dose",
        "(rate-limit window 250ms, a 4-revolution dose runs 800ms) lets the rate",
        "limiter re-open WHILE THE DOWN-COUNTER IS STILL COUNTING the first dose,",
        "re-firing the LOAD-pulse monostable and tearing the preset out from under an",
        "in-progress count. DOSE_ACTIVE_BAR (the NAND latch's own second output, free)",
        "closes it: a new dose can only start once the PREVIOUS one's own ~BO has",
        "actually fired.",
        "",
        "FIX ROUND 1 (commit 1da1a47): the ARM override is now a gate, not a contested",
        "net -- ARM = ARM_SW AND NOT PRIME AND NOT PURGE (two more gates on the",
        "STEP/ARM AND package). This removed",
        "the first build's own forward requirement on Task 9's output stage (an NPN",
        "pulldown fighting a hypothetical push-pull HIGH) rather than merely",
        "documenting around it: there is no longer any net two independent sources",
        "drive, so no assumption about Task 9's own driver topology is needed.",
        "",
        "NOT SIMULATED, STATED PLAINLY SO BRING-UP INHERITS IT RATHER THAN",
        "REDISCOVERING IT: both this latch's own SET/RESET transitions and the rate-",
        "limit latch's identical structure were verified by hand-tracing the NAND",
        "truth table (task-7-report.md) and by netlist/ERC (real pins, real nets, zero",
        "coordinate collisions) -- NOT by gate-propagation-delay simulation. The",
        "borrow-triggered asynchronous reset (both latches) is the standard,",
        "long-precedented 74193 technique for this; its FINE timing margin against the",
        "gated clock's own edge is not something kicad-cli or this generator can",
        "check. Task 16 bench item: confirm no missed or duplicated steps/rate-limit",
        "windows across the DIP-switch and STEP_CLK extremes actually built, not just",
        "the ones reasoned about here.",
        "",
        "THE DOSE_ACTIVE LATCH'S POWER-ON STATE IS UNDEFINED (NAND latches have none)",
        "-- WHY THAT IS BOUNDED, CHECKED AGAINST WHAT IS ACTUALLY BUILT, NOT ASSUMED:",
        "ARM = AND(ARM_SW, PRIME_RAW, PURGE_RAW) reads LOW at cold power-up regardless",
        "of DOSE_ACTIVE's own state (ARM_SW is pulled to GND with no producer yet, per",
        "spec Sec.6.2.1's own power-up-in-FAULT posture) -- so GATED_STEP = AND(STEP_",
        "CLK, ARM, DOSE_ACTIVE) stays LOW no matter what DOSE_ACTIVE reads, and no STEP",
        "pulse -- therefore no rotor motion -- can occur. Separately, the witness pulse",
        "(DOSE_PULSE) is the SUPERVISOR's own encoder-confirmed signal (design spec",
        "Sec.6.1), never wired from this sheet's own DOSE_ACTIVE at all -- confirmed by",
        "grep of this file's own net list, not assumed from the block diagram. A",
        "spurious power-on DOSE_ACTIVE=1 therefore cannot produce a dose or a witness",
        "pulse; it self-corrects within one STEP_CLK period (1ms) of arming, once",
        "ARM=1 lets the POR-cleared down-counter run and immediately underflow.",
    ], X_NOTE, Y_NOTE7)

    note_block(sch, [
        "FIX ROUND 1 INDEX (commits 1da1a47, 24b3596 -- full reasoning in each cited",
        "function's own docstring, not repeated here):",
        "  1. Rate limiter: RC monostable -> crystal-derived counter (NOTE4,",
        "     _place_rate_limit_counter()). A -6% tolerance budget cannot be met by a",
        "     part that varies +-20%.",
        "  2. Contract nets 17 -> 22: QUEUE_OVERFLOW, PRESET_CLK/DATA/LOAD, ARM_SW",
        "     added -- see CONTRACT_NETS' own module-level comment.",
        "  3. ARM: moved from consumed to PRODUCED here, an AND gate replacing an NPN",
        "     open-collector override (NOTE6/NOTE7, _place_control_logic()).",
        "",
        "FIX ROUND 3 INDEX (commit a20ea26 -- see NOTE4 and NOTE9 for the reasoning):",
        "  1. Rate limiter re-triggered from dose COMPLETION, not dose start, and",
        "     recounted for 50ms not 250ms -- round 1's own version only gave the",
        "     correct gap at the 1-revolution preset (NOTE4).",
        "  2. The dose queue now SATURATES at 15 instead of wrapping, and",
        "     QUEUE_OVERFLOW is now a genuine LATCH, not a momentary ~CO pulse (NOTE9,",
        "     _place_queue_guard()).",
        "  3. R4, ARM's own vestigial pull-down on gen_juicer_interface.py, removed --",
        "     ARM has had a real low-impedance driver since fix round 1 and the",
        "     resistor's own job was already done elsewhere.",
        "",
        "WHAT WAS PREVIOUSLY A DOCUMENTED GAP AND IS NOW CLOSED: the 16-bit preset now",
        "reaches Task 9 for real via _place_preset_readback()'s own 74HC165 cascade",
        "over PRESET_CLK/DATA/LOAD (three wires, not sixteen) -- not invented ahead of",
        "Task 9's own design, exactly the net the coordinator's own dispatch names.",
        "QUEUE_OVERFLOW (now a latch, NOTE9) was already a contract net as of round 1;",
        "only its own derivation changed.",
        "",
        "STILL UNDRIVEN UNTIL TASK 9 EXISTS (same pattern, same fix, each documented",
        "at its own placement site): ARM_SW (pulled to GND, disarmed-by-default,",
        "_place_control_logic()), PRESET_LOAD (pulled to +5V, idle=shift-mode),",
        "PRESET_CLK (pulled to GND, idle=ready-for-a-clean-rising-edge, both",
        "_place_preset_readback()), and (fix round 3) QUEUE_OVERFLOW_CLR_N (pulled to",
        "+5V, idle=not-clearing, _place_queue_guard() -- see NOTE9 for why this is a",
        "PROPOSED contract net, QUEUE_OVERFLOW_CLR, not an invented one). All four are",
        "weak (100k) and will be overpowered trivially once Task 9's real push-pull",
        "outputs exist, same precedent set by gen_juicer_interface.py's own defensive",
        "pull resistors on DOSE_PULSE/CFG_PULSE.",
        "",
        "PART SUBSTITUTIONS, no installed KiCad symbol for the brief's exact class",
        "(named plainly, not smoothed over): 74HC40103 -> four 74HC193",
        "(_place_down_counter()); 74HC08/74HC32 -> 74LS08/74LS32 root symbols, Value-",
        "overridden (_place_control_logic()). 74HC165 (_place_preset_readback())",
        "needed NO substitution -- it is itself a real, installed, extends-free part.",
    ], X_NOTE, Y_NOTE8)

    note_block(sch, [
        "FIX ROUND 3 -- THE DOSE QUEUE SATURATES, AND QUEUE_OVERFLOW LATCHES",
        "(_place_queue_guard(), commit a20ea26).",
        "",
        "THE IMPORTANT FINDING THIS ANSWERS: the first two builds' own queue counter",
        "was a bare modulo-16 74HC193 with no interlock on UP -- a 16th REWARD_IN edge",
        "arriving at count 15 did not lose ONE request, it wrapped the count to 0000",
        "and silently forgot FIFTEEN pending doses. And QUEUE_OVERFLOW was derived from",
        "~CO, a momentary level a supervisor not watching at exactly that instant would",
        "miss entirely -- a fault report that only counts if someone happens to be",
        "looking.",
        "",
        "SATURATION: QUEUE_ROOM = NAND(AND(QUEUE_QA,QUEUE_QB), AND(QUEUE_QC,QUEUE_QD))",
        "reads LOW only when the queue is already at 1111 (15) -- a combinational",
        "function of the counter's own STATE, never of ~CO (which depends on the UP",
        "pin's own CURRENT level, making it unsuitable to gate UP with in the first",
        "place: that would be feedback, not detection). GATED_UP = AND(REWARD_EDGE_N,",
        "QUEUE_ROOM) reaches the counter's real UP pin: while there is room, it",
        "follows REWARD_IN's own shaped edge exactly; once full, it is held LOW",
        "regardless, so a 16th request is DROPPED, not silently absorbed into a wrong",
        "count. Dropping a request beyond the depth is acceptable and recordable;",
        "losing the other fifteen is not.",
        "",
        "THE LATCH: an overflow-event monostable triggers on REWARD_EDGE_N's own rising",
        "edge, but ONLY while QUEUE_ROOM is LOW -- using the 74123 family's own native",
        "trigger qualification (B triggers on a rising edge only while A is LOW),",
        "needing no extra gate to tell \"a real rejected request\" apart from \"the queue",
        "merely happens to be full right now\". Its output SETS a NAND latch;",
        "QUEUE_OVERFLOW (the SAME contract net fix round 1 already established) now",
        "stays HIGH until explicitly cleared, not until the next queue-draining dose",
        "happens to bring the count back under 15.",
        "",
        "QUEUE_OVERFLOW_CLR_N HAS NO CONTRACT NET YET, AND NONE IS INVENTED HERE: no",
        "existing consumed net on this sheet (ARM_SW, QUIET_SW, PRESET_CLK,",
        "PRESET_LOAD) means \"acknowledge this fault\" without overloading an already-",
        "defined supervisor action with a second, unrelated meaning. This sheet",
        "proposes QUEUE_OVERFLOW_CLR as a new contract net for Task 9 to drive, and",
        "pulls the latch's own reset-bar to +5V (idle = not clearing) in the",
        "meantime -- the safe default for an unbuilt clear path is \"the fault stays",
        "latched\", not \"it silently self-clears\".",
    ], X_NOTE, Y_NOTE9)


def build() -> tuple[Sch, dict]:
    """Returns (sch, refs) -- same convention every sibling generator's own build()
    uses.

    This is the project's THIRD real sheet (power.kicad_sch, interface.kicad_sch
    already committed) -- ref_start is therefore seeded from BOTH already-committed
    siblings via merge_max_refs(), not find_max_refs() on just one (kicad_sch.py's own
    merge_max_refs() docstring names this exact situation: "a prefix used by only SOME
    siblings behaves as if the others used it zero times"). Confirmed necessary, not
    merely theoretical, by the same reasoning gen_juicer_interface.py's own POWER_SCH
    comment gives: this sheet's own next_ref() calls for J/R/C/U/D/Y/SW/Q would
    otherwise silently re-mint references power.kicad_sch or interface.kicad_sch
    already used for different physical parts.
    """
    juicer_text = JUICER_ROOT_SCH.read_text()
    juicer_root_uuid = find_root_uuid(juicer_text)
    instance_path = find_sheet_instance_path(juicer_text, juicer_root_uuid, SEQUENCER_SHEETFILE)
    ref_start = merge_max_refs(
        find_max_refs(POWER_SCH.read_text()),
        find_max_refs(INTERFACE_SCH.read_text()),
    )

    sch = Sch(project="juicer", instance_path_prefix=instance_path, ref_start=ref_start)
    refs: dict = {}

    _place_step_clock(sch, refs)
    _place_queue_counter(sch, refs)
    _place_down_counter(sch, refs)
    _place_monostables(sch, refs)
    _place_queue_guard(sch, refs)             # fix round 3
    _place_rate_limit_counter(sch, refs)      # fix round 1
    _place_preset_readback(sch, refs)         # fix round 1
    _place_control_logic(sch, refs)
    _place_prime_purge(sch, refs)
    _place_panel_and_por(sch, refs)
    _place_annotations(sch)

    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """Confirms every CONTRACT_NETS entry actually appears as a genuine
    `(global_label "...")` in the RENDERED output, before main() writes it to disk --
    identical purpose and pattern to every sibling generator's own self_check()."""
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
    sch_path = OUT / "sequencer.kicad_sch"
    sch_path.write_text(rendered)
    write_project_stub(OUT.parent / "juicer.kicad_pro")  # no-op if already written
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    return refs


if __name__ == "__main__":
    main()
