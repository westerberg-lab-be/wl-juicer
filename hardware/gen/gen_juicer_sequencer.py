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

  1. STEP CLOCK: crystal -> 74HC4060 divider -> STEP_CLK, 675 Hz, real but deliberately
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

  6. THE WITNESS GENERATOR (Task 9c, _place_witness()): the rotor encoder's own
     connector (A, B and -- new at Task 9c -- the index channel Z) and the 74HC logic
     that turns them into `DOSE_PULSE`. This is what makes spec Sec.4.3's promise true
     rather than merely written: the supervisor has no pin on any net in that chain, so
     in the armed state its driver really is physically disconnected from the witness
     line. It lives on THIS sheet and not on the supervisor's because it must count
     STEP and gen_juicer_sensors.py's own self_check() forbids STEP from appearing
     there -- see _place_witness()'s docstring for the full reasoning, including the one
     surviving trap (onset latency is PPR-dependent; the 9QX's encoder is fixed at 200 PPR,
     over the 96 PPR floor the x4 quadrature decode sets). THE ROTOR DOES NOT REST AT THE INDEX BECAUSE A BENCH
     INSTRUCTION PUT IT THERE -- fix round 2 retired that requirement; it rests there
     because PRIME/PURGE now end with an INDEX PARK that drives it there, and the board
     checks the result (`HOMED`) instead of trusting it.
     THIS STAGE HAS BEEN REBUILT THREE TIMES, each time by a review finding a way for a
     dose that did not happen to be certified as one. Round 1: the stall latch's reset
     read the index as a LEVEL, and the fall required ONE crossing at any N. Round 2:
     the closure held only at a rest phase of ~0, and nothing made that true. Round 3:
     a rotor that RINGS about the index produces a crossing per swing, and every one of
     them was a revolution mark -- 100% under-delivery certified, from an oscillation of
     one thirteenth of a motor step. Fix round 3 puts a 192-commanded-step FLOOR under
     what counts as a revolution mark, makes a crossing inside the band below it a
     FAULT rather than something to ignore, and gives the completion test a DEADLINE
     (the watchdog now keeps counting on STEP_CLK while the line is still HIGH, so "late,
     not absent" is bounded at 223 steps, 330 ms, instead of for ever). It also fixes two real
     behaviours: a PURGE's park now runs BACKWARDS like the purge it belongs to, and
     either panel button now zeroes the watchdog so one tapped PRIME always recovers a
     faulted box. COST, since the number only ever goes one way: this stage is 14
     packages where the first build had 7 (round 1: 7, round 2: 9, round 3: 14), and the
     project's 74xx logic package count is 41 where the first build left it at 34.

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
    Sch, find_root_uuid, find_sheet_instance_path, merge_max_refs, pin_pos,
)
from juicer_routing import write_project
from juicer_refs import LATE_REF_BASE, RETIRED_REFS, find_max_refs  # noqa: E402
from juicer_footprint_lock import lock_unit_footprints  # noqa: E402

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
#
# FIX ROUND 4: QUEUE_OVERFLOW_CLR_N joins the list as CONSUMED (this sheet's share
# 12 -> 13). Round 3 derived the need for it, refused to invent it, and flagged it;
# the spec and the plan then ratified it as the project's 23rd contract net --
# active-LOW, produced by Task 9, idling HIGH so a hung or absent supervisor leaves
# the fault STANDING. The name carries its polarity deliberately. Declared here now
# that it is ruled, so this generator's own claim matches the project's.
#
# STEP_CLK is still real but deliberately NOT here -- it never leaves this sheet.
#
# STEP 9e: HOLD joins as PRODUCED (this sheet's share 14 -> 15). It is the guard
# package's unit 1 ~Q (_place_monostables()): LOW for ~99.6 ms after the last STEP
# rising edge, then HIGH. The drive sheet consumes it to drop VREF to 50 % between
# doses (gen_juicer_drive.py _place_hold_switch()).
#
# PLAN 2026-11-07 TASK 9: STEP_TAP and ARM_GATE_TAP join as PRODUCED (this sheet's share
# 15 -> 17). Each is one unit of a +3V3 SN74LVC3G34 buffer placed here, beside the net it taps
# (_place_taps()), and the supervisor's sheet consumes it through a 1k series resistor as
# STEP_TAP_MCU / ARM_GATE_TAP_MCU. STEP 9t fix round 3 (ruling R-L113) adds REQUEST_TAP on the
# buffer's third unit, which had been kept for QUIET_TAP (the air sensor, deferred 2026-12-05).
# ---------------------------------------------------------------------------
CONTRACT_NETS = {
    "REWARD_IN", "ARM_SW", "QUIET_SW", "QUEUE_OVERFLOW_CLR_N",      # consumed
    "STEP", "DIR", "DOSE_ACTIVE", "QUIET", "ARM", "QUEUE_OVERFLOW",  # produced
    "PRESET_CLK", "PRESET_DATA", "PRESET_LOAD",                     # produced
    "DOSE_PULSE",                                                   # produced, Task 9c
    "HOLD",                                                         # produced, Step 9e
    "STEP_TAP", "ARM_GATE_TAP",                                     # produced, Task 9
    "REQ_BUSY_N",                                                   # produced, Step 9t fix round 2
    "ARM_NO_REQ",                                                   # consumed, the same (U8, interface)
    "REQUEST_TAP",                                                  # produced, Step 9t fix round 3
}
assert len(CONTRACT_NETS) == 20

# TASK 9c: nets this sheet must NEVER label. The supervisor MCU lives on
# sensors.kicad_sch and every net it touches there is named `<something>_MCU`; the
# witness generator on THIS sheet must share none of them. Asserted mechanically in
# self_check() rather than left as a comment, the mirror image of
# gen_juicer_sensors.py's own FORBIDDEN_NETS -- so the "no MCU pin in the DOSE_PULSE
# path" property is enforced from both sides of the sheet boundary, not just one.
FORBIDDEN_LABEL_SUFFIX = "_MCU"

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
# STEP 9e: every 74HC123 package's Value (three packages on this sheet). It was
# "SN74HC123AN", a PDIP suffix on a SOIC-16 land, from a part whose datasheet was never
# obtained. The Nexperia 74HC123D,653 is SOIC-16, and its product data sheet (Rev 10)
# was read for the HOLD timer's R_EXT range and K factor (_place_monostables()).
MONO_VALUE = "74HC123D,653"
FOOTPRINT_LED = "LED_SMD:LED_0603_1608Metric"
FOOTPRINT_CRYSTAL = "Crystal:Crystal_HC49-4H_Vertical"         # THT, hand-solderable --
# matches this project's SOIC-not-TSSOP hand-solder convention (Task 6) extended to the
# one THT-shaped part this sheet needs.
FOOTPRINT_SW_PUSH = "Button_Switch_THT:SW_PUSH_6mm"
FOOTPRINT_SW_DIP8 = "Button_Switch_THT:SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm"
FOOTPRINT_ENCODER_CONN = "wl-juicer:Encoder_5W_Keyed"          # Task 4's own custom
# footprint, widened from 4 to 5 ways at Task 9c (gen_wl_juicer_footprints.py) when the
# encoder's index channel became the thing the witness pulse is made of.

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
#
# TASK 12 (layout and printing), recorded at Task 9d Step 8g's fix (review 1, M7): THIS
# SHEET'S PARTS ARE MOSTLY OFF ITS PAGE. main() renders it on A2 (594 x 420 mm), and the
# rows above and below run past that: measured on the regenerated sheet, 172 of its 214
# symbols lie outside 594 x 420 mm, at x from -18 mm (decoupling caps at x - SAT_DX) to
# 1 095 mm and y from -20 mm to 2 591 mm (the witness row is row 18, Y_ROW_WITNESS =
# 2 515 mm, and the notes rows run below it). It predates Step 8g, which only extended the
# witness row from X_WIT_FF8's 1 039 mm to X_WIT_FF9's 1 095 mm. Every other sheet also
# overruns its A2 page, less (power 25 of 50 symbols, sensors 30 of 43, drive 4 of 58,
# interface 3 of 25). Connectivity is by label, so ERC and the netlist do not care; a
# printed or PDF-exported sheet does. Nothing is moved here: a layout pass should choose the
# page size or the placement, not a fix round.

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
X_MONO_GUARD, Y_MONO_GUARD = GRID(101.6), Y_ROW3   # monostable package: unit 1 is
# the HOLD timer (Step 9e; tied off from fix round 4 until then); unit 2 is the QUIET
# guard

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

# Row 18 -- TASK 9c: the witness generator (encoder connector + the logic that turns
# its A/B/Z into DOSE_PULSE). Placed BELOW the existing annotation rows rather than
# inserted at row 9, purely so none of Y_NOTE1..9 renumber: every one of those
# constants is referenced by _place_annotations() and a renumbering diff would bury the
# real change. Row indices carry no electrical meaning on this sheet.
Y_ROW_WITNESS = GRID(18 * ROW_PITCH)
X_ENC_CONN = GRID(20)        # the 5-way encoder connector
X_ENC_PULLS = GRID(45.72)    # its three 100k channel pull-downs
X_WIT_XOR = GRID(88.9)       # 74HC86: x4 quadrature decode + two inverters
X_WIT_FF1 = GRID(144.78)     # 74HC74: ENC_REF capture + the MOVED latch
X_WIT_FF2 = GRID(200.66)     # 74HC74: the IDX_TICK edge latch + DOSE_PULSE itself
X_WIT_NOR3 = GRID(256.54)    # FIX ROUND 2: 74LS27 (triple 3-input NOR), replacing the
# 74LS10 -- RUN_PERMIT, PANEL_CLEAR and PARK_R_N are each an AND of active-LOW terms,
# which is one NOR gate apiece and was two NAND units apiece
X_WIT_FF3 = GRID(312.42)     # 74HC74: IDX_ACK + the STALL latch
X_WIT_FF4 = GRID(368.3)      # FIX ROUND 2: 74HC74 -- the PARK latch + the HOMED sample
X_WIT_NAND4 = GRID(424.18)   # FIX ROUND 2: 74LS20 -- the completion gate, now four
# inputs because HOMED joined it
X_WIT_WD_LO = GRID(480.06)   # 74HC193: per-revolution watchdog, low nibble
X_WIT_WD_HI = GRID(535.94)   # 74HC193: per-revolution watchdog, high nibble
X_WIT_FF5 = GRID(591.82)     # FIX ROUND 3: 74HC74 -- the RAW index latch (every
# crossing, honoured or not) + the PURGE-direction latch that keeps the park running
# backwards after a PURGE
X_WIT_NAND2 = GRID(647.7)    # FIX ROUND 3: 74HC00 -- IDX_HONOUR, the two units that
# OR the two stall trips together, and the watchdog's own master reset
X_WIT_NAND4B = GRID(703.58)  # FIX ROUND 3: 74LS20 #2 -- the v >= 192 decode and the
# early-crossing detector
X_WIT_NAND2B = GRID(759.46)  # FIX ROUND 3: 74HC00 #2 -- the watchdog's own clock, which
# keeps running on STEP_CLK for as long as the witness line is still HIGH
X_WIT_OR = GRID(815.34)      # FIX ROUND 3: 74LS32 -- the v >= 32 arming read for the
# early-crossing detector, and (FIX ROUND 4) the two units that OR the reverse-rotation
# trip into the stall latch's set. One unit left tied off.
X_WIT_DIR_A = GRID(871.22)   # FIX ROUND 4: 74HC74 -- the two channel-A direction
# samplers, one on each edge of A
X_WIT_DIR_B = GRID(927.1)    # FIX ROUND 4: 74HC74 -- the two channel-B direction
# samplers, one on each edge of B
X_WIT_NAND2C = GRID(982.98)  # FIX ROUND 4: 74HC00 #3 -- the two channel inverters that
# give the falling-edge samplers their clocks, and the two gates that collapse the four
# direction samples into one "the rotor went backwards" term
X_WIT_FF8 = GRID(1038.86)    # FIX ROUND 5: 74HC74 -- the two-stage synchroniser that
# moves the completion gate's freshness term out of the encoder's own edge domain and
# into the step clock's, so the reverse trip is not racing a counter load
X_WIT_FF9 = GRID(1094.74)    # TASK 9d STEP 8g: 74HC74 -- NEAR (NB, ruling R-L43; it was W''s
# index hold until then), which keeps the direction samplers armed from the moment the
# rotor is in the index window until channel B has moved forward with Z LOW, so a rotor
# cannot get behind the window unseen

X_IDX_GATE = GRID(1150.62)   # STEP 9n: 74HC11 -- the index gate, and its six 0603 links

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
Y_NOTE10 = GRID(19 * ROW_PITCH)  # TASK 9c: the witness generator, its PPR floor and
# its commissioning requirements (below the witness row itself, row 18)
NOTE_DY = GRID(5.08)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> float:
    """One multi-line documentation note -- Sch.text() forbids embedded newlines, so a
    paragraph is one call per line, stacked at NOTE_DY -- same convention as every
    sibling generator's own note_block(). Returns the y at which the next note may start,
    one blank row below this note's last line;
    _place_annotations() starts each note at max(its Y_NOTEn slot, that y), so a note that
    outgrows its ROW_PITCH band pushes the next one down instead of overprinting it
    (Step 9h review 1, M-4)."""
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


def decouple(sch, x, y):
    """One 100nF decoupling cap, +5V<->GND, placed just to the left of an IC at (x, y)
    -- same per-package convention as every sibling generator (each U gets its own)."""
    return two_pin(sch, "Device", "C", "C", "100nF", x - SAT_DX, y, "+5V", "GND",
                    footprint=FOOTPRINT_C_SMALL)


def _place_step_clock(sch, refs):
    """Step 1: crystal -> 74HC4060 divider -> STEP_CLK, 675 Hz (Step 9n; 1 kHz until then).

    THE FREQUENCY. 11.0592 MHz (a standard UART crystal) divided by 2^14, all fourteen
    stages, is EXACTLY 675.000 Hz. One dose revolution is 200 steps (spec Sec.5.2), so it lasts
    200/675 s = 296.296 ms: the "300 ms dose" the owner chose with the Boxer 9QX
    (2026-12-13), and never longer than the 300 ms the decoder's readers are told
    (wl_xreward/witness.py holds every number a reader uses; tests/test_step_clock.py checks
    them against this netlist). The output is Q13 in Nexperia's numbering (the 14th stage, pin
    3); KiCad's symbol calls the same pin Q14.

    WHY THIS CRYSTAL. 675 Hz also comes from 5.5296 MHz / 2^13 and 2.7648 MHz / 2^12.
    DigiKey (2026-12-13) lists neither in the crystal series this board already uses, whose
    range starts at 3.579545 MHz (Abracon ABL, rev. 03-31-23, p.1). ABL-11.0592MHZ-B2 is that
    series, case, footprint and CL (18 pF) at 11.0592 MHz, with a lower ESR limit: 50 ohm
    against 180 ohm at 4.096 MHz (Table 1, p.2).

    THE OSCILLATOR NETWORK IS NEXPERIA'S OWN CRYSTAL CIRCUIT (74HC_HCT4060 Rev. 7, 27 March
    2024, Sec.12.2, Fig.11): the output RTC (pin 10) feeds the crystal through R2, "the power
    limiting resistor", and the second load capacitor sits on the CRYSTAL side of R2. Until
    Step 9n that capacitor sat on pin 10, which put the 1k in series with the crystal. At
    4.096 MHz that worked on paper. At 11.0592 MHz it does not: the 1k is about twice the
    27 pF's own reactance, and the circuit's negative resistance falls to 1.5 times the
    crystal's ESR limit at the weakest inverter of the sweep, and below zero in its worst
    corner. With the capacitor moved, it is 4.8 times ESR in that same corner, and
    14 times with Nexperia's minimum gfs (7.8 mA/V at 5 V, Fig.13) alone.
    hardware/spice/step_clock_osc.py computes both; tests/test_step_clock.py keeps the old
    network as its negative control. The inverter's output resistance is not published and is
    swept (1 k, 2 k, infinite), so the first board must show that the clock starts (spec
    Sec.12).

    FREQUENCY RATING. fmax at RS is 30 MHz minimum at VCC 4.5 V and 25 C, 24 MHz to 85 C
    (Table 6, p.9): 2.2 times the crystal at 85 C. DRIVE LEVEL: at most 0.67 mW, taking the
    output as a full 5 V square wave, under the ABL's 1 mW maximum (p.1).
    LOAD: 27 pF C0G each. The two in series, plus about 4.5 pF of pin and board stray
    (assumed), are the crystal's 18 pF. BIAS: 1M, the top of Nexperia's 100 kohm to 1 Mohm
    range (Fig.11); it was 10M, out of that range.

    Pin 9 (CTC) is not part of the crystal circuit and is left no_connect. Pin 12 (MR) is
    active HIGH (Table 2) and is tied to GND.
    """
    y1 = two_pin(sch, "Device", "Crystal", "Y", "11.0592MHz", X_XTAL, Y_XTAL,
                 "OSC_IN", "XTAL_MID", footprint=FOOTPRINT_CRYSTAL)
    r_rs = two_pin(sch, "Device", "R", "R", "1k", X_XTAL + SAT_DX, Y_XTAL,
                    "XTAL_MID", "OSC_OUT", footprint=FOOTPRINT_R)
    r_rc = two_pin(sch, "Device", "R", "R", "1M", X_XTAL, Y_XTAL + SAT_DY,
                    "OSC_IN", "OSC_OUT", footprint=FOOTPRINT_R)
    c1 = two_pin(sch, "Device", "C", "C", "27pF", X_XTAL, Y_XTAL - SAT_DY,
                 "OSC_IN", "GND", footprint=FOOTPRINT_C_SMALL)
    c2 = two_pin(sch, "Device", "C", "C", "27pF", X_XTAL + SAT_DX, Y_XTAL - SAT_DY,
                 "XTAL_MID", "GND", footprint=FOOTPRINT_C_SMALL)

    u1_ref = sch.next_ref("U")
    pins = sch.place("74xx", "74HC4060", u1_ref, "74HC4060", X_CLOCK_DIV, Y_CLOCK_DIV,
                      footprint=FOOTPRINT_SOIC16,
                      extra_props={"Description": "14-stage ripple counter/divider + oscillator"})
    used = {"11": "OSC_IN", "10": "OSC_OUT", "12": "GND", "8": "GND", "16": "+5V",
            "3": "STEP_CLK"}               # 14th stage, /16384
    for num, net in used.items():
        px, py = pin_pos(X_CLOCK_DIV, Y_CLOCK_DIV, pins[num])
        sch.label(net, px, py)
    for num in ("9", "1", "2", "4", "5", "6", "7", "13", "14", "15"):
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
    up/down counter (depth 15, i.e. exactly the 4 bits this part gives). Decremented
    once per dose by PRESET_LOAD_N (fix round 4 -- see below), so the queue reads
    "doses REQUESTED BUT NOT YET DISPATCHED". The in-flight dose is NOT in this count;
    it is accounted for by DOSE_ACTIVE_BAR in _place_control_logic()'s own start tree,
    which is what actually prevents a second dispatch against a still-running dose.

    FIX ROUND 4 -- DOWN WAS DOSE_DONE_CLK, AND THAT WAS TWO DEFECTS, NOT A CONVENTION.
    Rounds 0-3 wired this pin to DOSE_DONE_CLK (the dose down-counter cascade's own
    final ~BO) and documented the queue as "doses not yet COMPLETED, including the one
    in flight". Read against the real part, neither half of that was true:

      (a) SCLS122D p.2, verbatim: "the borrow (~BO) output produces a low-level pulse
          WHILE the count is zero (all outputs low) and DOWN is low". ~BO is a LEVEL,
          not an edge. Between doses the dose down-counter sits at 0000 AND its own
          DOWN input (GATED_STEP) is frozen LOW -- because GATED_STEP is ANDed with
          DOSE_ACTIVE, which the completing borrow just cleared. So DOSE_DONE_CLK is
          held LOW for the WHOLE inter-dose interval, not pulsed: it rises at the next
          dose's parallel LOAD and falls at that dose's completion. This counter
          therefore never decremented at completion at all -- it decremented on
          DOSE_DONE_CLK's RISING edge, i.e. at the NEXT dose's start. The stated
          convention and the built circuit disagreed, and the built one was right by
          accident: had the decrement really landed at completion, QUEUE_NOT_EMPTY
          would still have read 1 at the instant DOSE_ACTIVE_BAR released.
      (b) Worse, a DOWN input held LOW between doses violates the part's own stated
          operating condition on EVERY reward edge: SCLS122D p.4 note B, verbatim --
          "When counting up, count-down input must be high; when counting down,
          count-up input must be high." Same class of defect as the saturation gate's
          (see _place_queue_guard()), on the other clock pin of the same chip.

    The fix keeps the behaviour the circuit actually had and makes the pin legal:
    DOWN is now PRESET_LOAD_N, the ~10us active-LOW dose-START pulse
    (_place_monostables()) that already loads the dose down-counter. It idles HIGH
    (note B satisfied for every up-count), pulses exactly once per dose, and its
    TRAILING rising edge -- the edge that decrements -- lands ~10us AFTER the load
    that has already pulled DOSE_ACTIVE_BAR low, so the decrement is strictly ordered
    behind the latch hold rather than racing it.

    PIN FUNCTION (real, extracted from the installed 74xx:74HC193 symbol, not assumed):
    A/B/C/D (15/1/10/9) are the parallel PRESET data inputs -- unused on this instance
    (this counter is never parallel-loaded, only counted), tied GND rather than left
    floating. UP (5) / DOWN (4) are the two count-clock inputs (74193's own operating
    requirement: BOTH idle HIGH, and only the active one is pulsed low-then-high for a
    count to register -- SCLS122D p.4 note B, and this is the ONLY instance of the part
    on this sheet where both clock pins carry a real signal, so it is the only one
    where note B constrains anything). Fix round 4 makes both pins idle HIGH: DOWN is
    PRESET_LOAD_N (above), UP is GATED_UP, now forced to idle-HIGH rather than LOW when
    the queue saturates (_place_queue_guard()).
    FIX ROUND 3: UP no longer gets REWARD_EDGE_N directly -- it gets GATED_UP
    (_place_queue_guard()), the shaped reward edge suppressed when the queue is full,
    so a 16th edge arriving at count 15 is BLOCKED rather than wrapping to 0000. Round 1's
    own version wired REWARD_EDGE_N straight to UP: a bare modulo-16 counter with no
    interlock, so a 16th edge didn't lose one request, it silently forgot all fifteen
    pending doses -- the coordinator's own important finding, fixed in
    _place_queue_guard() rather than here (this function only changes which net feeds
    this pin). ~LOAD (11) tied +5V (inactive -- this counter's data inputs are never
    used). CLR (14) is confirmed ACTIVE HIGH (async, forces 0000) -- tied to POR
    (_place_panel_and_por()) until Step 9t (below) rather than GND, so an undefined power-on queue count can
    never read as pending doses: a real welfare gap this closes at negligible cost (one
    RC + one spare Schmitt buffer), not merely a tidiness improvement -- an undefined
    QUEUE value at cold boot would, once armed, deliver that many REAL, uncommanded
    doses.

    STEP 9t -- THE QUEUE IS EMPTY WHENEVER THE BOX IS STOPPED (the owner's answer of 2026-12-23,
    "Throw them away when stopped"). CLR is QUEUE_CLR = NOT(ARM), not POR. ARM is the one net that
    says "running": ARM = RUN_PERMIT AND PARK_N AND STALL_N AND ARM_SW, so a stall, PRIME, PURGE, the
    park, every supervisor stop (DIP, float, battery, air), an MCU in reset or unpowered (ARM_SW_MCU's
    100k pull-down) and POR (a term of RUN_PERMIT) all hold the counter at 0000. The clear is a LEVEL,
    held for the whole stop, and MR overrides both clocks, so nothing is counted until ARM returns.
    The inverter is U54 unit 6 on the supervisor's sheet (gen_juicer_sensors.py
    _place_level_shifters()), the nearest spare to this counter: no part added.
      * POR IS STILL COVERED, and for longer: RUN_PERMIT holds ARM LOW through POR, and ARM_SW stays
        LOW until the supervisor's first frames have played, seconds later.
      * THE DECREMENT CANNOT WRAP IT. DOWN counts on PRESET_LOAD_N's trailing edge, ~10 us after a
        dispatch, so a stop inside those 10 us clears the count first and the edge then arrives at
        0000. It lands under CLR and is ignored, because no closure of ARM is that short: a stall or
        a button holds it for at least one STEP period (1.48 ms; the park), the supervisor for a frame.
      * RELEASE AGAINST AN UP EDGE. The count is 0000 when CLR falls, and only stage A can toggle on
        the next UP edge (B-D need the lower stages HIGH), so an edge inside the recovery time gives
        0 or 1, never another number.
    tests/test_stop_discard.py runs all of it on the placed netlist, with the old wiring (CLR on POR)
    as the control.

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
        "14": "QUEUE_CLR",                                        # CLR = NOT(ARM), Step 9t
        "5": "GATED_UP",                                          # UP -- fix round 3
        "4": "PRESET_LOAD_N",                                     # DOWN -- fix round 4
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
        GATED_UP    = NAND(QUEUE_ROOM, REWARD_COUNT_P)  -- fix round 4; was an AND

    STEP 9t FIX ROUND 2: where this docstring says REWARD_EDGE_P or REWARD_EDGE_N, read
    REWARD_COUNT_P and its inverse, the count pulse _place_request_hold_off() makes: ~29us, starting
    ~26us after the request, never while DOWN is LOW.

    THE SUPPRESSION POLARITY -- FIX ROUND 4, AND THE ROUND-3 VERSION WAS WRONG TWICE.
    Round 3 wrote `GATED_UP = AND(REWARD_EDGE_N, QUEUE_ROOM)` and defended forcing the
    line LOW at saturation with "a constant level (either level) never produces a
    spurious edge". Both the premise and the conclusion fail against the real part:

      (1) It violates the part's own stated operating condition. SCLS122D p.4 note B,
          verbatim: "When counting up, count-down input must be high; when counting
          down, count-up input must be high." Count 15 is exactly the state a
          legitimate dose-dispatch decrement on DOWN has to fire from, and the round-3
          gate holds UP LOW throughout it. The datasheet's requirement is about the
          LEVEL, not about edges, and its own logic diagram (p.3) shows UP and DOWN
          feeding shared steering gates ahead of every flip-flop -- so "no spurious
          edge" does not answer it.
      (2) The constant level was not even constant. QUEUE_ROOM is a live function of
          the queue's own outputs, so the moment a decrement takes the count 15 -> 14,
          QUEUE_ROOM rises, and an AND with REWARD_EDGE_N (idle HIGH) turns that into a
          RISING EDGE ON UP -- re-incrementing straight back to 15. Once saturated the
          round-3 queue could never come down: every decrement was undone by the gate
          that was supposed to be protecting it. The gate manufactured the very edge
          its own docstring said a constant level could not produce.

    The fix suppresses the edge by forcing the line to its IDLE-HIGH state instead of
    LOW, which satisfies note B and removes the manufactured edge in one change:
    `GATED_UP = NAND(QUEUE_ROOM, REWARD_EDGE_P)`, where REWARD_EDGE_P is the reward
    shaper's Q output (the true complement of REWARD_EDGE_N, taken from the same
    monostable's other pin -- previously no_connect -- rather than synthesised by an
    extra inverter, so no Q/~Q skew is ever combined).

      - Room available (QUEUE_ROOM=1): GATED_UP = NOT(REWARD_EDGE_P) = REWARD_EDGE_N.
        Bit-for-bit the waveform the UP pin saw before this whole guard existed: idle
        HIGH, ~10us LOW, incrementing on the trailing rising edge.
      - Full (QUEUE_ROOM=0): GATED_UP = 1, constant HIGH -- idle, note-B-legal, and
        the request is dropped (and latched as a fault, below) instead of wrapping.
      - Decrement 15 -> 14 (QUEUE_ROOM 0 -> 1) with no request in flight
        (REWARD_EDGE_P = 0, its idle): GATED_UP = NAND(1,0) = 1, and it was
        NAND(0,0) = 1 before. NO TRANSITION AT ALL -- defect (2) is structurally gone,
        not merely made unlikely.
      - Increment 14 -> 15 (QUEUE_ROOM 1 -> 0) happens only just AFTER GATED_UP's own
        rising edge has been taken; the gate then drives HIGH -> HIGH. No glitch.

    THE OVERFLOW-EVENT MONOSTABLE fires on a request that finds the queue full, using the
    74123's own trigger qualification rather than more gates: its B input triggers on a
    rising edge ONLY while its A input is LOW. A=QUEUE_ROOM, B=REWARD_EDGE_P (STEP 9t FIX
    ROUND 1; it was REWARD_EDGE_N), so it fires at the START of a request's ~10us pulse if
    count==1111 then. The part also triggers on ~A FALLING while B is HIGH, and that was the
    fault: QUEUE_ROOM falls just after the 15th waiting request is counted, REWARD_EDGE_N was
    HIGH again by then, and the latch set on a request that was ACCEPTED. REWARD_EDGE_P is LOW
    by then, because its own fall is what clocks the counter (GATED_UP), so ~A's fall always
    comes after it. A full queue with no new request triggers nothing. Fix round 1 left one
    case, a request at a full queue less than 10us before the count dropped, flagged and then
    counted; fix round 2 closes it, because no dose starts while a request is being counted
    (tests/test_queue_overlap.py). Its ~Q output
    (`OVERFLOW_EVENT_N`) is a clean ~10us active-LOW pulse -- a genuine SET-bar event, not a
    state sample.

    THE LATCH: `QUEUE_OVERFLOW = NAND(OVERFLOW_EVENT_N, QUEUE_OVERFLOW_BAR)`,
    `QUEUE_OVERFLOW_BAR = NAND(OVERFLOW_RESET_N, QUEUE_OVERFLOW)` -- identical
    structure to the DOSE_ACTIVE and rate-limit latches. `QUEUE_OVERFLOW` remains the
    same contract net fix round 1 already established (still produced, still real);
    only its own derivation changed, from a momentary inverted `~CO` to a genuine
    latch.

    `QUEUE_OVERFLOW_CLR_N` IS NOW CONTRACT NET 23, RATIFIED -- not a proposal. Round 3
    flagged the need and refused to invent the net; the spec and plan took it
    (docs/superpowers/specs/...design.md "The latch needs a clear line", and the plan's
    own net-naming table): active-LOW, produced by Task 9, idling HIGH so a hung or
    absent supervisor leaves the fault STANDING rather than silently clearing it.
    Fix round 4 declares it here (CONTRACT_NETS 12 -> 13, consumed) and uses the ruled
    spelling -- the trailing `_N` -- in every note on this sheet. Still pulled to +5V
    locally because Task 9 does not exist as a file yet, same "producer doesn't exist"
    precedent as ARM_SW/QUIET_SW; the pull direction IS the ruled idle state, not a
    placeholder guess.

    POWER-ON STATE -- FIX ROUND 4, AND NOBODY HAD MADE THE ARGUMENT. As built in round
    3 this was two bare NAND gates with no CLR, unreached by POR (which covered the
    five 74193 CLR pins only), with both control inputs idling HIGH and no engineered
    ordering between them: a cross-coupled NAND latch in that condition comes up
    genuinely undetermined. The consequence was bounded -- QUEUE_OVERFLOW feeds nothing
    that can cause a dose -- but a fault indicator that can come up spuriously set
    trains people to ignore it, which is the whole value of latching it. So the latch
    is brought under POR rather than argued around: its RESET-bar is now
    `OVERFLOW_RESET_N = AND(QUEUE_OVERFLOW_CLR_N, POR_N)`, asserted LOW if EITHER the
    supervisor is clearing or the power-on pulse is active. POR_N is the Schmitt
    inverter's own clean active-LOW POR (_place_control_logic(), inverter unit 5, tied
    off until this round).

    WHY THE POWER-ON CLEAR ACTUALLY RESOLVES, rather than merely being asserted: the
    only signal that can fight it is the SET input OVERFLOW_EVENT_N, and that is a
    monostable ~Q whose pulse is ~10us wide. POR is ~27-58ms (Step 9o fix round 1, I-3: an HCT14's VT+, not mid-rail). Even in the worst case
    -- the 74HC123 powering up mid-pulse -- OVERFLOW_EVENT_N is back HIGH within 10us,
    four orders of magnitude before POR releases, so the latch spends the overwhelming
    majority of the POR window with RESET asserted and SET inactive, which is exactly
    the cleared state, and it is that state POR leaves behind. See NOTE9.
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
        # FIX ROUND 4: the overflow latch's reset-bar is the supervisor's own
        # QUEUE_OVERFLOW_CLR_N ANDed with POR_N, so power-on clears the latch too.
        (3, "QUEUE_OVERFLOW_CLR_N", "POR_N", "OVERFLOW_RESET_N"),
        # TASK 9c FIX ROUND 4, and it belongs to _place_witness() rather than to the
        # queue -- this unit was tied off and an AND of two existing nets is what the
        # witness stage's direction samplers need for their asynchronous hold, so it is
        # taken here rather than spending a package on it. `REV_ARM` is HIGH exactly
        # while a dose is active or the witness line is HIGH, and no index park is
        # running (Task 9d Step 8f added the DOSE_ACTIVE half; Task 9d Step 8g adds
        # "or NEAR is set" -- the rotor is in the index window, or has not moved forward
        # past channel B's first edge above it -- between doses): the window in which the
        # rotor is supposed to be turning FORWARD under power, or resting, and nothing
        # else. Read _place_witness()'s `REV_ARM` block for why both terms are
        # load-bearing and for the first reason I gave for the second one, which the
        # sweep refuted: DOSE_PULSE rather than DOSE_ACTIVE because the crossing that
        # certifies a dose routinely lands after DOSE_ACTIVE has fallen, and NOT PARK
        # because a PURGE pressed DURING a dose is a deliberate reverse with the line
        # HIGH. (A STANDALONE park cannot reach that state: DOSE_ACTIVE is LOW, so
        # MOVED sits in 74HC74 Table 3's both-inputs-LOW row and the line stays LOW.)
        # TASK 9d STEP 8f: the first input is `REV_ARM_EN` = OR(DOSE_PULSE, DOSE_ACTIVE)
        # (the witness stage's last spare 74HC32 unit), not DOSE_PULSE. DOSE_PULSE rises
        # ON the dose's first quadrature transition, so arming on it alone left that one
        # transition unsampled; DOSE_ACTIVE arms the samplers before the dose's first step
        # can move the rotor (the arm is two gates from DOSE_ACTIVE; the rotor answers a
        # step mechanically). DOSE_PULSE stays in the OR for the tail, exactly as above.
        # TASK 9d STEP 8g: the OR's second input is DA_OR_NEAR = NAND(DA_N, NEAR_N) =
        # DOSE_ACTIVE OR NEAR, so the DOSE_ACTIVE arm is now FOUR gates from DOSE_ACTIVE
        # (DA_N, the NAND, the OR, this AND: 43 ns typ, 103 ns max) -- still a mechanical
        # response ahead of any transition the dose can cause.
        (4, "REV_ARM_EN", "PARK_N", "REV_ARM"),
    ])
    latch_u = nand_pkg(X_QUEUE_LATCH, Y_QUEUE_LATCH, [
        (1, "QUEUE_AND_AB", "QUEUE_AND_CD", "QUEUE_ROOM"),
        (2, "OVERFLOW_EVENT_N", "QUEUE_OVERFLOW_BAR", "QUEUE_OVERFLOW"),
        (3, "OVERFLOW_RESET_N", "QUEUE_OVERFLOW", "QUEUE_OVERFLOW_BAR"),
        # FIX ROUND 4: the saturating UP gate, an AND no longer (see docstring) --
        # NAND(QUEUE_ROOM, REWARD_EDGE_P) forces GATED_UP to idle HIGH when full.
        (4, "QUEUE_ROOM", "REWARD_COUNT_P", "GATED_UP"),       # REWARD_COUNT_P: Step 9t fix round 2
    ])
    two_pin(sch, "Device", "R", "R", "100k", X_QUEUE_LATCH + SAT_DX, Y_QUEUE_LATCH + 3 * GATE_DY,
            "+5V", "QUEUE_OVERFLOW_CLR_N", footprint=FOOTPRINT_R)

    # The overflow-event monostable: A=QUEUE_ROOM (must be LOW -- i.e. queue full --
    # for B to trigger), B=REWARD_COUNT_P (the start of a request's own count). See this function's
    # own docstring for why this is the 74123's native trigger qualification, not an
    # extra gate.
    mono_ref = sch.next_ref("U")
    mono_pins = sch.place("74xx", "74HC123", mono_ref, MONO_VALUE,
                           X_MONO_OVERFLOW, Y_MONO_OVERFLOW, unit=1,
                           footprint=FOOTPRINT_SOIC16,
                           extra_props={"Description": "Dual retriggerable monostable -- unit A "
                                                        "the overflow event, unit B the request wait"})
    for pnum, net in (("1", "QUEUE_ROOM"), ("2", "REWARD_COUNT_P"), ("3", "+5V")):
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

    # Unit B: the request's WAIT (Step 9t fix round 2; tied off until then). Its R and C are in the
    # late block, _place_request_hold_off().
    wait_pins = sch.place("74xx", "74HC123", mono_ref, MONO_VALUE,
                             X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, unit=2,
                             footprint=FOOTPRINT_SOIC16)
    for pnum, net in (("9", "GND"), ("10", "REWARD_IN"), ("11", "+5V"),              # A, B, Clr
                      ("6", "REQ_WAIT_RC"), ("7", "REQ_WAIT_RCB"),                   # Cext, RCext
                      ("12", "REQ_WAIT_N")):                                         # ~Q
        px, py = pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, wait_pins[pnum])
        sch.label(net, px, py)
    # Q is not used, on purpose: BUSY is triggered by the same ~Q that gates the count (fix round 3)
    sch.no_connect(*pin_pos(X_MONO_OVERFLOW, Y_MONO_OVERFLOW + SAT_DY * 3, wait_pins["5"]))
    pwr_x = X_MONO_OVERFLOW + 2 * SAT_DX  # same +X-column convention as every other
    # monostable package's own power unit (_place_monostables()) -- clear of both
    # unit 1's own pins and its RC timing network at X_MONO_OVERFLOW-SAT_DX.
    pwr = sch.place("74xx", "74HC123", mono_ref, MONO_VALUE, pwr_x, Y_MONO_OVERFLOW, unit=3)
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
    assumed): stage 0's DOWN (pin 4) is GATED_STEP, the same gated step-clock pulse train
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
    """Step 4a: the monostable functions this sheet needs, two per 74HC123 package
    (dual, retriggerable). STEP 9t FIX ROUND 2: the edge/load package's unit A no longer shapes the
    count itself; read _place_request_hold_off() first. Three units are never actually retriggered -- see each call
    site's own reasoning below for why no input there can occur twice inside one
    timeout, making retriggerable-vs-one-shot a distinction without a difference for
    them. The exception, on purpose, is the guard package's unit 1, the Step 9e HOLD
    timer, which STEP retriggers (below).

    THE EDGE/LOAD PACKAGE (placed at X_MONO_EDGE, Y_MONO_EDGE), unit A -- REWARD_IN
    edge shaper. REWARD_IN's own pulse WIDTH is discarded by construction here, not
    merely by policy (NOTE2): triggered on REWARD_IN's rising edge, this monostable's
    ~Q output is a FIXED ~10us pulse regardless of how long REWARD_IN itself stayed
    HIGH. Its trailing (LOW-to-HIGH) edge clocks the queue counter's UP input -- "one
    rising edge, one increment", exactly and only. (The ~10us of both 22k/1nF units, and
    the overflow detector's 1nF one: C_EXT is not > 10 nF, so Table 7's K = 0.45 does not
    apply; Nexperia Rev 10 Fig 7's typical curve, read between its 10k and 50k lines at
    1 nF, gives ~10us at 22k (K = 0.45; about 12 us, since K is nearer 0.55 at 1 nF: Step 9t fix round 3). Typical, 25 C; nothing on this sheet needs it closer.)

    SAME PACKAGE, unit B -- LOAD pulse. Triggered on DOSE_ACTIVE's own rising edge
    (the same event that starts a dose), ~Q gives a ~10us active-LOW pulse on
    PRESET_LOAD_N -- long enough to reliably latch the DIP-switch word into all four
    down-counter stages (74193's own load pulse requirement is tens of ns; this is two
    orders of magnitude of margin) and short enough to be a negligible fraction of
    even the shortest step period.

    SAME PACKAGE, unit A's OTHER OUTPUT -- FIX ROUND 4 labels the reward shaper's Q
    pin (previously no_connect) as `REWARD_EDGE_P`, the true complement of
    `REWARD_EDGE_N` straight off the part. _place_queue_guard()'s own saturating UP
    gate and (Step 9t fix round 1) its overflow monostable need the active-HIGH sense, and
    ~Q is now a no-connect; taking it from this pin rather than adding an
    inverter means no gate ever combines Q with ~Q, so the two outputs' few-ns
    switching skew can never open a decoding window between them.

    THE GUARD PACKAGE (placed at X_MONO_GUARD, Y_MONO_GUARD), unit A -- THE HOLD TIMER
    (STEP 9e). Until Step 9e this unit was tied off; the history below says why it was
    free. B is triggered through a 1k series resistor from STEP (HOLD_TRIG), A is held
    LOW, ~CLR HIGH, and ~Q drives HOLD: LOW (full current) while steps keep coming and
    for about tW after the last one, then HIGH (hold). tW = 0.45 x 820k x 270nF = 99.6 ms
    (Nexperia 74HC123 product data sheet Rev 10, Table 7: K = 0.45 for C_EXT > 10 nF,
    R_EXT 2-1000 kOhm at VCC = 5.0 V; 820k rather than 1M keeps a 1 % part inside the
    1000 kOhm maximum). NOT EVERY STEP EDGE RETRIGGERS IT. Table 7 note [3]: "The output
    pulse width will only be extended when the time between the active-going edges of the
    trigger input pulses meets the minimum retrigger time", trtrig = 30 + 0.19 x REXT x
    CEXT^0.9 + 13 x REXT^1.05 ns (kOhm, pF) = ~12.1 ms here, against STEP's 1.48 ms. So the
    expected behaviour is an effective retrigger about every 12-14 ms (the first STEP edge
    past trtrig), ~Q LOW throughout a run, and a tail of about 80-92 ms typ at 25 C with
    the BAT54 (87.5-99.6 ms without it), shorter when warm (_place_damping_diodes()).
    No R/C choice brings trtrig under one step period at tW ~100 ms (trtrig/tW ~0.12 for any pair),
    and the datasheet does not exclude a short HIGH excursion mid-run; spec Sec.12's hold
    row scopes HOLD through a 4-revolution dose and a >= 10 s PRIME, and a failure there
    is an owner question. (A HOLD mid-dose costs current, not certification: missed steps
    lose revolutions, and the witness counts revolutions.)
    Q is no_connect. Unit 1's labels allocate no reference; its three new parts (the
    1k, R_EXT, C_EXT) are placed at the END of build() by _place_hold_timer(), and its
    damping diode after them (_place_damping_diodes()), so no reference earlier on this
    sheet moves. With ~CLR tied HIGH a power-up may give one <= 99.6 ms full-current
    pulse: the safe direction, and today's behaviour.

    Its history: round 1 removed the RC-timed rate limiter that lived here (a crystal-derived
    counter replaced it, _place_rate_limit_counter()); round 3 repurposed the freed
    unit as `RATE_LOAD_N`, a dose-COMPLETION pulse reloading that counter; FIX ROUND 4
    removed that pulse from the design entirely and tied this unit off again. The
    reason was the whole point of round 4's critical fix and is worth stating where the
    part is: a monostable in the path from dose completion to the rate limiter put the
    BLOCKING signal a full trigger-to-output delay BEHIND the PERMITTING one, so the
    safe outcome was the slow one. The replacement needs no pulse at all -- the rate
    counter's ~LOAD is held asserted by `DOSE_ACTIVE_BAR` for the entire dose and
    released by the completion itself, which is a level, is free, and cannot be late.
    See _place_rate_limit_counter()'s own docstring for the structural argument.

    SAME PACKAGE, unit B -- the QUIET guard. Triggered on DOSE_ACTIVE's FALLING edge (dose just
    ended), width ~50ms (510k x 220nF x 0.45) -- a JUDGEMENT CALL, not a value the
    brief pins down: long enough for residual flow/vibration to settle before the air
    sensor resumes sampling, short enough not to meaningfully shrink the sensor's own
    duty cycle. Its Q output (idles LOW, HIGH for the guard window) is OR'd with
    DOSE_ACTIVE itself in _place_control_logic() to give QUIET = HIGH for the dose's
    OWN duration (already true while DOSE_ACTIVE is HIGH) PLUS this fixed guard after
    -- deliberately triggered on the FALLING edge with a fixed width, not on the rising
    edge with a width trying to track DOSE_ACTIVE's own variable duration (300-1185 ms
    depending on the DIP preset): a monostable retriggered/sized to chase a variable
    dose length would need re-deriving every time the DIP switches change; anchoring to
    the falling edge with a fixed guard is correct for every preset value without
    modification.
    """
    # (pkg, x, y, unit, trigger, edge, Rext, Cext, out_net, use_qbar, other_net)
    # `other_net` names the unit's OTHER output when both are genuinely used (fix
    # round 4, REWARD_EDGE_P); None leaves it no_connect, as every unit did before.
    specs = [
        ("EDGE_LOAD", X_MONO_EDGE, Y_MONO_EDGE, 1, "REQ_WAIT_N", "falling", "100k", "1nF", "REWARD_EDGE_N", True, "REWARD_EDGE_P"),   # ~Q: see `label_as`
        ("EDGE_LOAD", X_MONO_EDGE, Y_MONO_EDGE + SAT_DY * 3, 2, "DOSE_ACTIVE", "rising", "22k", "1nF", "PRESET_LOAD_N", True, None),
        ("GUARD", X_MONO_GUARD, Y_MONO_GUARD + SAT_DY * 3, 2, "DOSE_ACTIVE", "falling", "510k", "220nF", "GUARD_PULSE", False, None),
    ]
    # Step 9t fix round 2: U16's ~Q is REQ_BUSY_N (_place_request_hold_off()). The old name stays in
    # `specs` because it names the RC nets, which are on the routed board.
    label_as = {"REWARD_EDGE_N": "REQ_BUSY_N"}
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
    for pkg_key, x, y, unit, trig, edge, r_val, c_val, out_net, use_qbar, other_net in specs:
        if pkg_key not in mono_refs:
            mono_refs[pkg_key] = sch.next_ref("U")
        ref = mono_refs[pkg_key]
        pkg_pos.setdefault(pkg_key, (x, y))
        pin_map = {1: ("1", "2", "3", "13", "4", "14", "15"),
                   2: ("9", "10", "11", "5", "12", "6", "7")}
        pin_a, pin_b, pin_clr, pin_q, pin_qn, pin_cext, pin_rcext = pin_map[unit]
        pins = sch.place("74xx", "74HC123", ref, MONO_VALUE, x, y, unit=unit,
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
        sch.label(label_as.get(out_net, out_net), px, py)
        px, py = pin_pos(x, y, pins[other_pin])
        if other_net is None:
            sch.no_connect(px, py)
        else:
            sch.label(other_net, px, py)
        rc_node = f"{out_net}_RC"
        px, py = pin_pos(x, y, pins[pin_cext])
        sch.label(rc_node, px, py)
        px, py = pin_pos(x, y, pins[pin_rcext])
        sch.label(rc_node + "B", px, py)
        two_pin(sch, "Device", "C", "C", c_val, x - SAT_DX, y, rc_node, rc_node + "B",
                footprint=FOOTPRINT_C_SMALL)
        two_pin(sch, "Device", "R", "R", r_val, x - SAT_DX, y + GRID(10.16), rc_node + "B", "+5V",
                footprint=FOOTPRINT_R)

    # STEP 9e: the guard package's unit 1 is the HOLD timer (docstring above). It was
    # tied off from fix round 4 (the rate-limit counter no longer needed a dose-
    # completion reload pulse). It is placed by hand, outside `specs`, so its RC parts
    # can go at the END of build() (_place_hold_timer()) and leave every reference on
    # this sheet where it was. pkg_pos["GUARD"] stays pinned to unit 1's own origin BY
    # HAND rather than left to setdefault(): the first GUARD entry in `specs` is unit 2
    # at y + SAT_DY*3, and letting the power pseudo-unit and its decoupling cap follow
    # that origin would silently move two parts a whole row -- the same class of
    # coordinate accident this file's own scan exists to catch, avoided by
    # construction rather than found afterwards.
    pkg_pos["GUARD"] = (X_MONO_GUARD, Y_MONO_GUARD)
    hold_unit = sch.place("74xx", "74HC123", mono_refs["GUARD"], MONO_VALUE,
                           X_MONO_GUARD, Y_MONO_GUARD, unit=1, footprint=FOOTPRINT_SOIC16,
                           extra_props={"Description": "Dual retriggerable monostable multivibrator"})
    for pnum, net in (("1", "GND"),                 # A LOW: B's rising edge triggers
                      ("2", "HOLD_TRIG"),           # B, from STEP through the 1k
                      ("3", "+5V"),                 # ~CLR inactive
                      ("4", "HOLD"),                # ~Q: LOW = full current, HIGH = hold
                      ("14", "HOLD_RC"),            # Cext
                      ("15", "HOLD_RCB")):          # Rext/Cext
        px, py = pin_pos(X_MONO_GUARD, Y_MONO_GUARD, hold_unit[pnum])
        sch.label(net, px, py)
    px, py = pin_pos(X_MONO_GUARD, Y_MONO_GUARD, hold_unit["13"])   # Q, unused
    sch.no_connect(px, py)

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
        pwr = sch.place("74xx", "74HC123", ref, MONO_VALUE, pwr_x, y, unit=3)
        gx, gy = pin_pos(pwr_x, y, pwr["8"])
        sch.label("GND", gx, gy)
        vx, vy = pin_pos(pwr_x, y, pwr["16"])
        sch.label("+5V", vx, vy)
        decouple(sch, pwr_x, y)

    refs["monostable_u"] = list(mono_refs.values())



def _place_hold_timer(sch, refs):
    """STEP 9e: the HOLD timer's three parts, placed at the END of build() so every
    reference allocated earlier on this sheet keeps its number. The guard package's
    unit 1 (_place_monostables()) already carries the labels these parts meet.

    - R 1k, STEP -> HOLD_TRIG: the series resistor into the monostable's B input, so a
      fault on this package cannot load STEP directly.
    - C_EXT 270nF X7R between HOLD_RC (Cext, pin 14) and HOLD_RCB (Rext/Cext, pin 15),
      and R_EXT 820k 1 % from HOLD_RCB to +5V: the sheet's own rc_node / rc_node+"B"
      pattern. tW = 0.45 x 820k x 270nF = 99.6 ms (Nexperia Rev 10, Table 7); the tail
      after the last step is about 80-92 ms typ at 25 C with the BAT54 (87.5-99.6 ms without
      it; ~12.1 ms retrigger, _place_monostables()), shorter warm (_place_damping_diodes()).
    """
    x, y = X_MONO_GUARD - SAT_DX, Y_MONO_GUARD
    c_ext = two_pin(sch, "Device", "C", "C", "270nF X7R", x, y, "HOLD_RC", "HOLD_RCB",
                    footprint=FOOTPRINT_C_SMALL)
    r_ext = two_pin(sch, "Device", "R", "R", "820k 1%", x, y + GRID(10.16), "HOLD_RCB", "+5V",
                    footprint=FOOTPRINT_R)
    r_trig = two_pin(sch, "Device", "R", "R", "1k", x, y + GRID(20.32), "STEP", "HOLD_TRIG",
                     footprint=FOOTPRINT_R)
    refs["hold_timer"] = {"c_ext": c_ext, "r_ext": r_ext, "r_trig": r_trig}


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
        ARM_PERMIT_PARK      = AND(RUN_PERMIT, PARK_N)                -- fix round 2
        ARM_GATE_X           = AND(ARM_PERMIT_PARK, STALL_N)          -- Step 9p, U208 (BL-45)
        ARM                  = AND(ARM_GATE_X, ARM_SW)                -- contract net, PRODUCED
        POR_N                = NOT(POR)                               -- fix round 4
        RATE_LIMIT_READY_BAR = NAND(DOSE_ACTIVE_BAR, RATE_LIMIT_READY)-- rate latch, half 2
        RATE_LIMIT_READY     = NAND(RATE_BO_N, RATE_LIMIT_READY_BAR)  -- rate latch, half 1
        DOSE_END_N           = AND(DOSE_DONE_CLK, ARM)                -- Step 9p, U208 (BL-45); ARM since Step 9t
        QUEUE_CLR            = NOT(ARM)                               -- Step 9t, U54 unit 6 (sensors sheet)
        DOSE_ACTIVE_BAR      = NAND(DOSE_END_N, DOSE_ACTIVE)          -- dose latch, half 2
        DOSE_ACTIVE          = NAND(SET_BAR, DOSE_ACTIVE_BAR)         -- dose latch, half 1
        SET_BAR              = NOT(DOSE_START_POS)
        DOSE_START_POS       = AND(AND(QUEUE_NOT_EMPTY, RATE_LIMIT_READY), AND(ARM, DOSE_ACTIVE_BAR))
        GATED_STEP           = AND(AND(STEP_CLK, ARM), DOSE_ACTIVE)
        PRIME_OR_PURGE_OR_PARK = OR(PRIME_OR_PURGE, PARK)             -- fix round 2
        PRIME_BYPASS_STEP    = AND(STEP_CLK, PRIME_OR_PURGE_OR_PARK)  -- fix round 2
        DIR                  = NOT(PARK_REV)          -- fix round 3, was PURGE_ACTIVE
        STEP                 = OR(GATED_STEP, PRIME_BYPASS_STEP)      -- contract net
        QUIET                = OR(OR(DOSE_ACTIVE, GUARD_PULSE), QUIET_SW)  -- contract net

    STEP 9p -- THE STALL HOLD (design-review BL-45; the owner's answer of 2026-12-19, "Design the
    hold"). A latched stall now does two things here, both through one added SN74LVC2G08 (U208,
    _place_stall_hold(), which has the full reasoning): it CLOSES THE ARM GATE (ARM_GATE_X gains
    STALL_N), so no dose starts and no step is gated until PRIME or PURGE clears the latch, and
    the supervisor's existing ARM_GATE_TAP reads the gate closed; and it ENDS THE DOSE IN FLIGHT
    (the dose latch's reset becomes DOSE_DONE_CLK AND ARM_GATE_X, ruling R-L103), so a stall inside
    a 2-4 revolution dose abandons its remainder instead of freezing it -- and so does any other
    closure of the gate, a PRIME, a PURGE or their park; and, since Step 9t moved that input to ARM, an ARM_SW
    disarm. The second half is not
    optional: with the first alone the frozen dose keeps DOSE_ACTIVE HIGH through the recovery
    PRIME, EARLY_N re-latches the stall at the park's crossing in most PRIMEs, and when it does
    not the remainder resumes with the witness stuck dark and the box armed
    (tests/test_stall_hold.py). U26 unit 3's output is renamed ARM_PERMIT_PARK; ARM_GATE_X keeps
    its name, its loads (unit 4, the tap buffer, the 100k) and its meaning to the supervisor,
    "the hardware half of ARM is open".

    FIX ROUND 2 -- THE INDEX PARK REACHES THIS FUNCTION IN THREE GATES AND NO NEW
    PACKAGE. `PARK` and `RUN_PERMIT` are produced by _place_witness(); read that
    function's own docstring for why they exist. What changes here: the PRIME/PURGE step
    bypass is gated by `PRIME_OR_PURGE_OR_PARK` (a previously tied-off OR unit) so the
    head keeps running to the next index crossing after the button is released, and ARM
    gains `PARK_N` so the box is NOT armed while that is happening. `RUN_PERMIT` replaces
    the `PRIME_RAW`/`PURGE_RAW` pair in the ARM tree with the identical function plus a
    POR term -- the same two AND units, one fewer thing to get wrong.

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
    as the only other input. No open-drain, no contention, no assumption about any other
    sheet's own output stage. `_place_prime_purge()` no longer places any override
    transistor at all. FIX ROUND 2 keeps that equation exactly and sources the
    "NOT PRIME AND NOT PURGE" half from `RUN_PERMIT` -- one NOR unit in
    `_place_witness()` that the stall latch and the HOMED sample already needed -- rather
    than from the two raw switch nodes. Round 1 used `PRIME_RAW`/`PURGE_RAW` because they
    were the complements already to hand; `RUN_PERMIT` is the same function of the
    Schmitt-CLEANED signals with POR folded in, so the ARM tree gains a de-glitched input
    and an explicit power-up LOW for no extra gate.

    THE RATE-LIMIT LATCH (fix round 1, replacing the RC monostable entirely; re-
    triggered at round 3; RESET REBUILT at FIX ROUND 4 -- see NOTE4 and
    _place_rate_limit_counter()'s own docstring for the full history and the
    structural argument): built identically to the `DOSE_ACTIVE` latch, one level
    down. `RATE_BO_N` is the rate-limit counter's own final `~BO` -- asserts 49.6-51.1
    ms after that counter's ~LOAD is released. The RESET input is `DOSE_ACTIVE_BAR`,
    a LEVEL held LOW for the whole dose, and it is the SAME net that holds the
    counter loaded, so `RATE_LIMIT_READY` is LOW from the instant a dose starts until
    50ms after it ends, at every preset, with no RC tolerance anywhere in the chain.

    Round 3 used `RATE_LOAD_N`, a pulse a monostable made from DOSE_ACTIVE's own
    falling edge. That put the blocking signal DOWNSTREAM of the transition it had to
    beat, and the permitting signal (this latch's own `DOSE_ACTIVE_BAR` input, 3 gates
    to `DOSE_START_POS`) was strictly shallower. Round 4's reset does not transition
    at dose completion at all -- it was already asserted, one whole dose earlier -- so
    there is nothing left to win or lose. That is the property, not "the parts are
    fast enough".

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

    THE QUEUE DECREMENTS ON DOSE DISPATCH (fix round 4 -- see _place_queue_counter()
    for the datasheet reading that forced this, and for why rounds 0-3 documented the
    opposite while building this). The count reads "requested but not yet dispatched";
    the in-flight dose is accounted for by the `DOSE_ACTIVE_BAR` term above, which is
    what actually prevents a second dispatch against a running dose -- not by the
    queue's own value, which never did that job even when the docstring said it did.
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
        (2, "ARM_NO_REQ", "DOSE_ACTIVE_BAR", "DOSE_START_Y"),     # ARM AND REQ_BUSY_N (U8), Step 9t
        (3, "DOSE_START_X", "DOSE_START_Y", "DOSE_START_POS"),
        (4, "STEP_CLK", "ARM", "STEP_CLK_AND_ARM"),
    ])
    u10 = gate_pkg(X_AND_STEP_ARM, Y_AND_STEP_ARM, ("74LS08", "SN74HC08N"), [
        (1, "STEP_CLK_AND_ARM", "DOSE_ACTIVE", "GATED_STEP"),
        # FIX ROUND 2: the step bypass is driven by PRIME_OR_PURGE_OR_PARK, not
        # PRIME_OR_PURGE -- the index park (_place_witness()) keeps the head running past
        # the button's release, to the next index crossing, so the rotor's rest phase is
        # the index at any release point and the witness's completion test has the
        # v_start = 0 it needs. Bounded by the watchdog: a latched stall clears PARK.
        (2, "STEP_CLK", "PRIME_OR_PURGE_OR_PARK", "PRIME_BYPASS_STEP"),
        # FIX ROUND 2: ARM = ARM_SW AND RUN_PERMIT AND PARK_N, still two AND units. (Step 9p
        # adds STALL_N on U208, after this unit: ARM_GATE_X = ARM_PERMIT_PARK AND STALL_N.)
        # RUN_PERMIT (_place_witness()'s own NOR unit) is NOT PRIME AND NOT PURGE AND
        # NOT POR, so this gate keeps the round-1 property verbatim and gains two things:
        # the POR term makes ARM's power-up LOW explicit rather than inherited from
        # ARM_SW's pull-down, and PARK_N holds ARM LOW for the whole of an index park --
        # without which the park would run the head with the witness mux reading
        # "armed, healthy, idle" (NOTE6 forbids exactly that), and a queued dose could
        # start on top of the park's own step train.
        # STEP 9p: unit 3 is the permit-and-park half; U208 unit 1 ANDs STALL_N into it to make
        # ARM_GATE_X (_place_stall_hold()), so a latched stall closes the gate (BL-45).
        (3, "RUN_PERMIT", "PARK_N", "ARM_PERMIT_PARK"),
        (4, "ARM_GATE_X", "ARM_SW", "ARM"),            # contract net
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
        # FIX ROUND 2: unit 4 was tied off; it is now the whole cost, in gates, of the
        # index park outside the witness stage itself.
        (4, "PRIME_OR_PURGE", "PARK", "PRIME_OR_PURGE_OR_PARK"),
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
    # STEP 9p: the reset input is DOSE_END_N = AND(DOSE_DONE_CLK, ARM) (U208 unit 2,
    # _place_stall_hold(); ruling R-L103; ARM_GATE_X until Step 9t): the counter's borrow ends a
    # dose as before, and any fall of ARM -- a latched stall, PRIME, PURGE, the park, and since
    # Step 9t the supervisor's ARM_SW -- ends it too, so no
    # closure leaves a frozen dose for the gate's reopening to resume.
    _gate2(sch, "74xx", "74HC00", u13_ref, 2, "74HC00", X_LATCHES, Y_LATCHES + GATE_DY,
           "DOSE_END_N", "DOSE_ACTIVE", "DOSE_ACTIVE_BAR", footprint=FOOTPRINT_SOIC14)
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
    # FIX ROUND 4: RESET_BAR equivalent is now DOSE_ACTIVE_BAR -- a LEVEL held LOW for
    # the whole dose, not a completion PULSE. See _place_rate_limit_counter()'s own
    # docstring for why a signal derived downstream of DOSE_ACTIVE's transition could
    # not block the restart that same transition permits.
    _gate2(sch, "74xx", "74HC00", u13_ref, 4, "74HC00", X_LATCHES, Y_LATCHES + 3 * GATE_DY,
           "DOSE_ACTIVE_BAR", "RATE_LIMIT_READY", "RATE_LIMIT_READY_BAR", footprint=FOOTPRINT_SOIC14)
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
    # Round 3 freed unit 5 (it had inverted the queue counter's raw ~CO into
    # QUEUE_OVERFLOW, before that fault became a genuine latch in
    # _place_queue_guard()) and tied it off. FIX ROUND 4 uses it: POR_N. All six
    # inverter units are now real.
    u14_ref = sch.next_ref("U")
    inv_map = [
        # FIX ROUND 3: DIR is NOT(PARK_REV), not NOT(PURGE_ACTIVE). PARK_REV
        # (_place_witness()) is set while PURGE's switch node is held and cleared when
        # the index park that follows it ends, so the head now runs BACKWARDS for the
        # whole of a purge including its park. Under the round-2 wiring the park ran
        # forward the moment the button came up -- up to 200 uncounted steps, 50 uL,
        # into the line the operator had just emptied, which made spec Sec.8's "prime
        # and purge can never contaminate the welfare count" false in the one direction
        # that matters. PARK_REV is LOW in every other state, so PRIME and normal dosing
        # are unchanged.
        (1, "1", "2", "PARK_REV", "DIR"),                    # contract net DIR
        (2, "3", "4", "PRIME_RAW", "PRIME_ACTIVE"),
        (3, "5", "6", "PURGE_RAW", "PURGE_ACTIVE"),
        (4, "9", "8", "DOSE_START_RC", "SET_BAR"),      # through 10k / 1 nF, _place_request_hold_off()
        # FIX ROUND 4: unit 5, tied off since round 3, now produces the clean
        # active-LOW power-on reset the QUEUE_OVERFLOW latch needs
        # (_place_queue_guard()). Inverting the already-de-glitched POR rather than
        # tapping POR_RC_RAW a second time keeps one Schmitt threshold in the chain,
        # so POR and POR_N are exact complements at one instant rather than two RC
        # crossings that could overlap or gap.
        (5, "11", "10", "POR", "POR_N"),
        (6, "13", "12", "POR_RC_RAW", "POR"),
    ]
    # TASK 11 (BOM lock), recorded at Task 9d Step 8g's fix: THE VALUE "SN74HCT14D" IS AN
    # OBSOLETE ORDERABLE. DigiKey's product-details API (2026-11-07): SN74HCT14D Obsolete,
    # with stock (18 540 at that date), and SN74HCT14DR -- the same TI part on reel, same
    # SOIC-14 package and die -- Active (1 542). Task 11 locks the part number to the -DR
    # orderable; this Value is left alone until then. THE TOOL MISREPORTS IT: kicad-happy's
    # lifecycle_audit.py (kicad skill 2.1.0, line 219) takes the first of three keyword
    # results whose MPN shares the queried one's first six characters, so it returns
    # SN74HCT14DR's "Active" for SN74HCT14D. Check this part by exact product details, not
    # by that audit. The interface sheet's input Schmitt is the same
    # part (gen_juicer_interface.py, at its placement).
    for unit, in_p, out_p, in_net, out_net in inv_map:
        uy = Y_INVERTERS + (unit - 1) * GATE_DY
        pins = sch.place("74xx", "74HC14", u14_ref, "SN74HCT14D", X_INVERTERS, uy, unit=unit,
                          footprint=FOOTPRINT_SOIC14)
        px, py = pin_pos(X_INVERTERS, uy, pins[in_p])
        sch.label(in_net, px, py)
        px, py = pin_pos(X_INVERTERS, uy, pins[out_p])
        sch.label(out_net, px, py)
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

    FIX ROUND 4 -- THE BLOCKING PATH MUST NOT BE ABLE TO LOSE A RACE, AND UNDER ROUND
    3 IT COULD. Round 3 (below) correctly moved the 50ms window from "after dose START"
    to "after dose END". It paid for that by generating the blocking signal DOWNSTREAM
    of the very transition it has to beat:

        permit a restart   DOSE_DONE_CLK v -> DOSE_ACTIVE_BAR ^ -> DOSE_START_Y ^
                           -> DOSE_START_POS ^                          3 gate delays
        block  a restart   DOSE_DONE_CLK v -> DOSE_ACTIVE v -> GUARD monostable
                           trigger-to-output -> RATE_LOAD_N v -> rate latch
                           -> RATE_LIMIT_READY v -> DOSE_START_X v
                                          3 gate delays PLUS a monostable, ~10x worse

    Both paths start at the same edge; the safe one is the long one. Worse, with
    DOSE_START_X stably HIGH through the preceding dose, the dose latch is not even
    latched at that moment (DOSE_DONE_CLK held LOW forces DOSE_ACTIVE_BAR HIGH, so
    DOSE_ACTIVE degenerates to NOT(SET_BAR)), so losing that race does not produce a
    marginal glitch -- it produces a full second dose, gap zero.

    THE ROUND-4 TOPOLOGY, AND WHY IT IS NOT A RACE THAT IS MERELY WON:

        rate latch SET     = RATE_BO_N            (unchanged: the counter's own ~BO)
        rate latch RESET   = DOSE_ACTIVE_BAR      (was RATE_LOAD_N, a completion pulse)
        rate counter ~LOAD = DOSE_ACTIVE_BAR      (was RATE_LOAD_N)

    `DOSE_ACTIVE_BAR` is LOW for the entire duration of a dose. So for that entire
    duration (296-1185 ms) the rate latch is held RESET -- `RATE_LIMIT_READY` LOW -- and
    the counter is held LOADED at its preset, which keeps `RATE_BO_N` HIGH, so the SET
    input cannot contend. At the completion event, therefore:

      - `DOSE_START_X = AND(QUEUE_NOT_EMPTY, RATE_LIMIT_READY)` DOES NOT TRANSITION.
        It has been 0 since the dose began. There is NO PATH from `DOSE_DONE_CLK`'s
        falling edge to `RATE_LIMIT_READY`, so there is no second path to race the
        permitting one along. A race needs two paths out of one event; round 4 leaves
        one. Depth of the blocking term from the completion event is not "deeper" --
        it is undefined, because the edge does not reach it.
      - `DOSE_START_POS = AND(DOSE_START_X, DOSE_START_Y)` therefore has an input that
        is already 0 and stays 0 while the permitting input rises. `SET_BAR` never
        falls, and `DOSE_ACTIVE` goes LOW cleanly -- no runt on a net four other
        things (two monostables, QUIET, GATED_STEP) are edge-sensitive to.
      - The permit can only open when `RATE_BO_N` fires, >=49.6 ms later, from a
        crystal-derived count. That is not a margin over gate delay; it is a different
        order of causation.

    THE SAME ARGUMENT AT THE OTHER END, because a fix that only looks at completion is
    how round 3 went wrong: at dose START, every path that removes the start condition
    now passes through `DOSE_ACTIVE_BAR`'s FALLING edge -- the rate reset included --
    and that is the same edge that establishes the latch's own hold. So SET can never
    be released before the hold exists. (This is precisely why the rate latch's reset
    is NOT `PRESET_LOAD_N`: that pulse reaches `SET_BAR` in ~5 gate delays, while
    `DOSE_ACTIVE_BAR` only falls after the parallel load ripples through four cascaded
    borrow outputs -- roughly twice that. Resetting the rate latch from the load pulse
    would have aborted every dose a few tens of ns after starting it. Checked before
    writing it, not after.)

    STEP 9n, THE PRESET IS 34 (ruling R-L82). The step clock is 675 Hz, T = 1.4815 ms, so the
    old 50 edges would have made the gap 73-75 ms. 34 edges give ((N-0.5)T, (N+0.5)T] =
    49.63-51.11 ms by the fencepost below: the 50 ms gap again, and 2.88 doses/s at one
    revolution (1 / (296.30 + 50.37 ms)). Every figure in this docstring from here on that
    assumes T = 1 ms or a preset of 49 or 50 is history.

    FIX ROUND 4, THE FENCEPOST, RE-DERIVED AGAINST THE REAL PART: preset 49 -> 50.
    Round 3 argued "N+1 edges to borrow, so N=49 gives the borrow on the 50th edge".
    That is the fencepost for the UNDERFLOW (0000 -> 1111), which is not when ~BO
    asserts. SCLS122D p.2, verbatim: "the borrow (~BO) output produces a low-level
    pulse WHILE the count is zero (all outputs low) and DOWN is low" -- i.e. ~BO
    asserts after the Nth counting edge, during the following LOW half-period, one
    whole period EARLIER than round 3 assumed. With the load released at an arbitrary
    phase t1 in (0, T], the gap is t1 + (N-1)T + T/2, i.e. ((N-0.5)T, (N+0.5)T]:
    preset 49 gives 48.5-49.5ms, not the 50.0-50.5ms round 3 reported. Preset 50 gives
    49.5-50.5ms -- 50ms +-0.5ms, centred, and honestly stated. Both are clear of the
    35ms config-pulse ceiling; the point is that the number on the sheet should be the
    number the part produces.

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
    technique to _place_down_counter(), one level smaller), preset HARDWIRED to 34
    (Step 9n; 50 at fix round 4, 49 before -- never DIP-switch-set; this is an architectural
    constant, not a commissioning value): binary 00100010 -- low nibble 0010
    (A=0,B=1,C=0,D=0), high nibble 0010 (the same), 2x16 + 2 = 34, re-added by
    hand against the A=LSB bit-to-pin map confirmed from SCLS122D's own clear/load/
    count waveform (p.4, "Load (preset) to binary 13" drawn as A=1,B=0,C=1,D=1).
    ~LOAD is held asserted by `DOSE_ACTIVE_BAR` for the whole dose and released by the
    dose's own completion; the counter then counts down on `STEP_CLK` directly --
    free-running, not gated, same simplification `_place_down_counter()` already uses:
    34, 33, ..., 1, 0, and `~BO` goes LOW during the LOW half-period that follows the
    34th edge. That is `RATE_BO_N`, consumed by `_place_control_logic()`'s own
    rate-limit latch as its SET_BAR-equivalent input.

    THE HONEST FIGURE, not overstated (at 675 Hz read 49.63-51.11 ms, floor 49.63 ms, 14.6 ms
    over the 35 ms ceiling; the 1 kHz figures below are fix round 4's): the COUNT is cycle-accurate at the crystal's own
    ~50ppm, but two effects make the delivered gap a small range rather than a number.
    (a) `~BO` is level-sensitive, not a synchronous edge -- it asserts during the LOW
    half-period after the 50th edge, so +T/2. (b) ~LOAD releases at an arbitrary phase
    relative to `STEP_CLK`, so the first counting edge lands anywhere in (0, T]. Net:
    49.5-50.5ms, and that is what the sheet says. A third effect is worth naming for
    the direction it pushes: if that first edge lands inside the part's own ~LOAD-
    release setup window it may not be counted, which costs one more period -- 51.5ms,
    LONGER. The FLOOR is 49.5ms and nothing in the chain can push below it, which is
    the end that matters: it is the floor that has to clear the 35ms config-pulse
    ceiling, and it does so by 14.5ms. Stated as a range rather than a number because
    that is what the part produces.

    AFTER THE BORROW the counter keeps free-running (255, 254, ... borrow again every
    256ms), re-SETting an already-set latch. Harmless, and deliberately not gated: the
    only thing that could make a spurious borrow matter is it arriving while the latch
    is meant to be held RESET, and it structurally cannot -- the reset (DOSE_ACTIVE_BAR
    LOW) and ~LOAD are the SAME signal, so whenever the latch is held reset the counter
    is held loaded at 34 and `~BO` is HIGH. One net does both jobs, which is why they
    cannot drift apart.

    CPU (count-up, pin 5) tied +5V on both stages -- never used, and SCLS122D p.4 note
    B ("when counting down, count-up input must be high") is satisfied by construction
    rather than by timing. CLR (pin 14) tied to `POR`, same power-on-clear net as the
    queue and dose down-counter, and note A ("CLR overrides LOAD, data, and count
    inputs") means the POR clear wins over the new ~LOAD tie without an ordering
    argument. At power-up the counter is cleared to 0000 while ~LOAD is inactive
    (DOSE_ACTIVE_BAR is HIGH -- the dose down-counter is POR-cleared to 0000 with
    GATED_STEP frozen LOW, so DOSE_DONE_CLK is LOW and forces it), so `~BO` pulses on
    the first STEP_CLK low phase and `RATE_LIMIT_READY` comes up HIGH deterministically
    within one STEP_CLK period: the first dose after power-up is not rate-limited against a
    previous dose that did not happen, which is correct, and it is reached by a real
    set path rather than by an undefined latch happening to land the right way up.
    `~CO` and QA-QD unused on both stages, no_connect -- nothing external reads this
    counter's instantaneous value, only its borrow event.
    """
    stage_refs = []
    presets = (
        (X_RATE_COUNTER, "GND", "+5V", "GND", "GND"),          # LSB: A,B,C,D = 0,1,0,0 = 0x2
        (X_RATE_COUNTER + DOWN_COUNTER_DX, "GND", "+5V", "GND", "GND"),  # MSB: 0,1,0,0 = 0x2
    )
    down_in = "STEP_CLK"  # LSB's own DOWN source -- free-running, not gated (same
    # simplification _place_down_counter() already uses for its own LSB stage)
    for i, (x, a_net, b_net, c_net, d_net) in enumerate(presets):
        ref = sch.next_ref("U")
        pins = sch.place("74xx", "74HC193", ref, "74HC193", x, Y_RATE_COUNTER,
                          footprint=FOOTPRINT_SOIC16,
                          extra_props={"Description": f"4-bit down-counter, nibble {i} of the "
                                                       f"fixed 34-count (50 ms) rate-limit timer"})
        down_net = down_in if i == 0 else "RATE_BORROW_0"
        bo_net = "RATE_BO_N" if i == 1 else "RATE_BORROW_0"
        used = {
            "15": a_net, "1": b_net, "10": c_net, "9": d_net,
            "11": "DOSE_ACTIVE_BAR", "14": "POR",   # ~LOAD -- fix round 4, held for
            #                                         the whole dose, released by its
            #                                         own completion (see docstring)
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
    either switch alone drives the head continuously at the raw 675 Hz step rate for as
    long as it is held, completely bypassing the queue and the down-counter. DIR
    (_place_control_logic(), one unit of the shared inverter package) =
    NOT(PARK_REV) as of FIX ROUND 3, and NOT(PURGE_ACTIVE) before it: HIGH (forward)
    whenever no purge is in progress -- normal dosing AND PRIME both want forward, so
    one inverter still serves all three cases with no separate case for "normal
    operation" to get wrong. The change is that "in progress" now includes the INDEX
    PARK a purge ends with. Round 2 added that park and left DIR on PURGE_ACTIVE, so
    releasing PURGE returned DIR to the dose direction while the park was still running
    the head: up to 200 commanded steps, 50 uL, delivered FORWARD and uncounted into the
    line the operator had just emptied. `PARK_REV` (_place_witness(), one flip-flop
    unit) is set while PURGE_RAW is held LOW and cleared when PARK clears, so the purge
    and its park are one direction from end to end.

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

    A DOSE INTERRUPTED MID-FLIGHT BY PRIME/PURGE IS ABANDONED, AND THE QUEUE WITH IT. Until Step 9p
    the dose froze and resumed after the release, and until Step 9t the queued requests waited for
    the re-arm. Now ARM's fall cuts GATED_STEP, resets the dose latch (DOSE_END_N, U208) and clears
    the queue counter (QUEUE_CLR = NOT(ARM), U54 unit 6): what the head delivered before the press
    is delivered and unwitnessed, the rest of that dose and every waiting request are gone, and
    nothing is given at the re-arm that was not requested after it.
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
    immediately at cold power-on and falls LOW once the cap reaches the HCT14's VT+ (1.2-2.1 V,
    TI SCLS225G: RC*ln(V/(V-VT+)), roughly RC*0.3-0.5, about 27-58 ms over the parts' tolerances
    and the +5V window; corrected at Step 9o fix round 1, I-3, from a mid-rail "~75-80ms"; C60's
    X7R loses some capacitance at 5 V, which shortens it; spec Sec.12 measures it) -- a clean, de-glitched, ACTIVE-HIGH reset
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


# ---------------------------------------------------------------------------
# TASK 9c -- the witness generator. Per-unit pin maps for the two gate packages this
# stage uses that _GATE4_PINS above does not cover, both read from the installed symbol
# via unit_pins() before use rather than typed from a remembered pinout.
#
# FIX ROUND 2 REPLACED THE 74LS10 (triple 3-input NAND) WITH A 74LS27 (triple 3-input
# NOR) AND ADDED A 74LS20 (dual 4-input NAND). Every term this stage needs from a
# multi-input gate is an AND OF ACTIVE-LOW SIGNALS -- "no button held AND power-on is
# over", "no index tick AND no stall AND no POR" -- which is De Morgan's NOR of the
# active-HIGH originals, i.e. ONE gate each. Under NAND each cost two units (a NAND3
# plus an inverting NAND3), which is why the first build had to spend a whole package
# to produce two signals. The three NOR units below produce three.
#   74LS27 (triple 3-input NOR): unit -> (inA, inB, inC, out)
#   74LS20 (dual 4-input NAND):  unit -> (inA, inB, inC, inD, out). NOTE pins 3 and 11
#   are NOT internally connected on this part, which is why the input numbering skips.
# Both confirmed against Texas Instruments' own datasheets before any pin was wired:
#   - "SNx4HC27 Triple 3-Input NOR Gates", SCLS088E, December 1982 - revised June 2021,
#     Section 5 Pin Functions: 1A 1, 1B 2, 2A 3, 2B 4, 2C 5, 2Y 6, GND 7, 3Y 8, 3A 9,
#     3B 10, 3C 11, 1Y 12, 1C 13, VCC 14. Section 3: "Each gate performs the Boolean
#     function Y = A + B + C (inverted) in positive logic."
#   - "SNx4HC20 Dual 4-Input NAND Gates", SCLS086G, December 1982 - revised April 2021,
#     Section 5 Pin Functions: 1A 1, 1B 2, NC 3 and 11 ("Not internally connected"),
#     1C 4, 1D 5, 1Y 6, GND 7, 2Y 8, 2A 9, 2B 10, 2C 12, 2D 13, VCC 14. Section 3:
#     "Each gate performs the Boolean function Y = A . B . C . D (inverted)".
# SUBSTITUTION, same as 74LS08/74LS32 elsewhere on this sheet: no "74HC27" or
# "74HC20" symbol is installed, so the extends-free "74LS27"/"74LS20" symbols are
# placed with their Value overridden to the real parts, SN74HC27N and SN74HC20N.
_NOR3_PINS = {1: ("1", "2", "13", "12"), 2: ("3", "4", "5", "6"), 3: ("9", "10", "11", "8")}
_NAND4_PINS = {1: ("1", "2", "4", "5", "6"), 2: ("9", "10", "12", "13", "8")}


def _nor3(sch, ref, unit, x, y, in1, in2, in3, out):
    pins = sch.place("74xx", "74LS27", ref, "SN74HC27N", x, y, unit=unit, footprint=FOOTPRINT_SOIC14)
    a, b, c, o = _NOR3_PINS[unit]
    for pnum, net in ((a, in1), (b, in2), (c, in3)):
        px, py = pin_pos(x, y, pins[pnum])
        sch.label(net, px, py)
    px, py = pin_pos(x, y, pins[o])
    sch.label(out, px, py)


def _nand4(sch, ref, unit, x, y, ins, out):
    """One 4-input NAND. Unused inputs are tied to +5V by the caller (a NAND's identity
    element), never left floating -- the same "unused INPUT is tied" convention every
    gate package on this sheet uses."""
    pins = sch.place("74xx", "74LS20", ref, "SN74HC20N", x, y, unit=unit, footprint=FOOTPRINT_SOIC14)
    a, b, c, d, o = _NAND4_PINS[unit]
    for pnum, net in zip((a, b, c, d), ins):
        px, py = pin_pos(x, y, pins[pnum])
        sch.label(net, px, py)
    px, py = pin_pos(x, y, pins[o])
    sch.label(out, px, py)


# 74HC74 (dual D flip-flop with asynchronous ~S/~R): unit -> pin roles, read from the
# installed symbol via unit_pins() before use. Unit 3 is the power pseudo-unit.
_DFF_PINS = {
    1: {"R": "1", "D": "2", "C": "3", "S": "4", "Q": "5", "QN": "6"},
    2: {"R": "13", "D": "12", "C": "11", "S": "10", "Q": "9", "QN": "8"},
}


def _dff(sch, ref, unit, x, y, d, c, s_n, r_n, q=None, q_n=None):
    """One 74HC74 flip-flop. `q`/`q_n` None -> that output is no_connect()'d (the same
    "an unused OUTPUT is no-connected, an unused INPUT is tied" convention every
    counter on this sheet already uses for its QA-QD)."""
    pins = sch.place("74xx", "74HC74", ref, "74HC74", x, y, unit=unit, footprint=FOOTPRINT_SOIC14)
    m = _DFF_PINS[unit]
    for role, net in (("D", d), ("C", c), ("S", s_n), ("R", r_n)):
        px, py = pin_pos(x, y, pins[m[role]])
        sch.label(net, px, py)
    for role, net in (("Q", q), ("QN", q_n)):
        px, py = pin_pos(x, y, pins[m[role]])
        if net is None:
            sch.no_connect(px, py)
        else:
            sch.label(net, px, py)


def _place_witness(sch, refs):
    """TASK 9c, Step 3: DOSE_PULSE, derived from the ENCODER, with no MCU pin anywhere
    in its path. This is the stage that makes design spec Sec.4.3's own promise true --
    "in the armed state the supervisor's driver is physically disconnected ... enforced
    by the multiplexer, not by firmware discipline" -- rather than merely asserted.

    READ THIS FIRST: STEP 9n CHANGED THE CLOCK AND THE ENCODER UNDER THIS DOCSTRING. Every
    threshold is a count of steps, so every argument in steps below stands as written. But:
      * ONE STEP IS 1.481 ms (675 Hz), not 1 ms. 32, 96, 192 and 223 steps are 47, 142, 284
        and 330 ms; the 23-step lag budget is 34 ms; a revolution is 296 ms.
      * THE ENCODER IS THE BOXER 9QX'S, 200 PPR AND NOT PROGRAMMABLE (D9032.003 p.7). One
        quadrature count is 0.45 deg and there are 4 to a step. Where the text below says
        0.225 deg, 8 counts a step or "the factory-default 400 PPR", it describes the
        AMT112S it was measured with. At 200 PPR the direction samplers tolerate twice the
        twitch, and the sub-count residual is twice the angle.
      * ONSET. The first transition still comes inside the first commanded step (R >= 50), but
        that step is 1.48 ms, so the rising edge can trail first motion by up to that. Its
        SPREAD is at most half of it either way, inside spec Sec.2.2's +-1 ms.
      * THE INDEX WIDTH IS UNKNOWN. See _place_index_gate().

    WHY IT IS ON THIS SHEET AND NOT ON THE SUPERVISOR'S (a deliberate deviation from
    task-9c-brief.md, which names gen_juicer_sensors.py). The watchdog below must count
    STEP, and the encoder must reach this logic; gen_juicer_sensors.py's own
    self_check() asserts that STEP/DIR/WITNESS_OUT never appear as a label on the
    supervisor's sheet, mechanically. Building the witness generator there would have
    required WEAKENING that assertion in the same commit that exists because a weak
    check let a defect through. This sheet carries no MCU pin at all (its own
    self_check() now asserts that no `*_MCU` label appears here), so the separation is
    structural on both sides instead of relaxed on one.

    =================================================================================
    FIX ROUND 1 (coordinator review of the first build). TWO DEFECTS, BOTH REAL, BOTH
    IN THE PART OF THIS STAGE THAT DECIDES WHETHER A DOSE IS CERTIFIED.

    C1 -- THE COMMISSIONING INSTRUCTION SWITCHED THE STALL WATCHDOG OFF. The first
    build cleared the stall latch with `STALL_R_N = NOR(ENCODER_Z, POR)`, i.e. it held
    the latch's reset asserted for as long as Z was HIGH. NOTE10 requirement 2 and spec
    Sec.6.1 both tell the builder to set the encoder's zero to the rotor's REST angle --
    which puts the rest angle INSIDE the index window, so on a correctly commissioned
    board Z IS HIGH AT REST and the stall latch could never latch. A seized head, an
    open coil, a jammed rotor or a dead drive then delivered nothing while the witness
    line read "armed, healthy, idle" (spec Sec.2.2's meaning for LOW) -- the whole class
    of failure the witness exists to catch. It survived verification because
    tests/test_witness_logic.py set `ALIGNED = CPR - 1`, putting the one-count index
    window IMMEDIATELY BEFORE count 0 rather than ON it: the opposite side of a
    one-count boundary from where Sec.6.1 puts it, so the suite never once exercised
    the configuration the design instructs the builder to create.

    C2 -- AT N >= 2 REVOLUTIONS THE BOARD CERTIFIED A DOSE AFTER 1/N OF IT. The first
    build's fall required ONE index crossing (`IDX_SEEN`) plus `DOSE_ACTIVE` low, so a
    4-revolution dose was certified complete after one revolution: up to 75%
    under-delivery, reported as success, at a preset spec Sec.4.2 makes legal with a
    screwdriver. The pulse was the commanded full length, so its width did not give it
    away either.

    NEITHER IS FIXED BY EDITING THE INSTRUCTION. A one-word change to "put the window
    just before the rest angle" would leave the welfare property hanging on a 0.225 deg
    placement landing on the correct side of an invisible boundary, with nothing on the
    board able to tell which side it got. Both are fixed by making the fall depend on
    an EDGE-derived measurement that has margin in it, and by deleting the level
    dependence entirely.

    WHAT CHANGED, IN ONE LINE: the two ENC_XOR-phase stall counters are gone, replaced
    by ONE cascaded pair of 74HC193 measuring `v` = COMMANDED STEPS SINCE THE ROTOR LAST
    CROSSED THE INDEX, reloaded on the index's RISING EDGE (never on its level), read at
    two thresholds -- 96 steps ("not fresh": blocks the fall AND forces the line HIGH)
    and 223 steps ("stalled": latches a fault). `IDX_SEEN`, `IDX_ARM`, `WIT_IDLE`,
    `ENC_XOR_N` and the whole 74HC02 package are deleted, `STALL_R_N` is rebuilt from a
    different source, and the STALL latch moves from two NAND3 units into a 74HC74 unit;
    one 74HC74 package is added. Seven packages before, seven after.

    =================================================================================
    FIX ROUND 2. THE ROUND-1 CLOSURE WAS CONDITIONAL ON SOMETHING NOTHING CHECKED, AND
    INSIDE THE BAND IT DOCUMENTED AS SAFE IT CERTIFIED UP TO 46.5% UNDER-DELIVERY.

    Round 1 reported the rotor's rest phase `p` as a commissioning band -- "p < 0.48,
    and a unit outside it faults on its first dose" -- and treated that as a trade
    between tolerance and packages. It is not a trade. It is a hole, and the round-1
    sweep could not see it because it swept only p ~ 0: the under-delivery sweep ran at
    two alignments one quadrature count apart, both of them p ~ 0, so the whole interior
    of the band went untested. Run at p = 0.47, N = 1, with the rotor stalling two steps
    after its single index crossing, the round-1 circuit produces a full-length,
    perfectly normal-looking pulse after 0.535 revolutions. 46.5% under-delivery,
    certified as a complete dose, INSIDE the band the sheet told the builder to aim for.
    At N = 4 the same case gives 11.6%. The mechanism is simple once seen: `v_end < 96`
    is a statement about where the rotor stopped RELATIVE TO THE INDEX, and it is only a
    statement about how far it TURNED if the rotor also STARTED at the index.

    WHY "COUNT CROSSINGS AND REQUIRE K = N" DOES NOT FIX IT, WHICH IS WHAT THE OBVIOUS
    REPAIR WOULD BE. From a start phase `p`, the K-th index crossing happens after
    exactly `K - p` revolutions of shaft rotation. So K crossings prove `phi > K - 1`,
    and nothing better, because `p` can be anything below 1. At N = 1 that is a proof of
    nothing at all: a rotor resting 0.99 revolutions past the index crosses once after
    turning 1% of a revolution, and K = N = 1 certifies it. The same probe above is the
    demonstration -- at p = 0.47 the rotor crossed exactly once, so K = N held while the
    dose was 46.5% short. INDEX CROSSINGS ALONE CANNOT CERTIFY A WHOLE REVOLUTION; the
    only exact, phase-free measurement they offer is "between crossing i and crossing j
    the rotor turned exactly j - i revolutions", and a dose of 200N commanded steps can
    never contain the N+1 crossings that would need.

    WHAT DOES FIX IT. The board's best lower bound on rotation is
        phi >= K - v_start/200
    where `v_start` is the watchdog's own value at the instant the dose starts -- the
    commanded steps since the last crossing -- because the rotor cannot be AHEAD of the
    commanded phase, so `p <= v_start/200`. That bound is tight. **0% under-delivery
    therefore requires v_start = 0: the rotor must be AT the index when the dose
    begins.** Everything below follows from making that true by construction and then
    checking it rather than assuming it:
    [TASK 9d STEP 8f: half of that is not true, and it is the half nothing checks. "Cannot
    be AHEAD" gives p <= v_start/200, so v_start = 0 gives p <= 0 -- not p = 0. A rotor
    can start a dose BEHIND the index, and then its first arrival there costs a few
    counts, not a revolution. Nothing on the board established p >= 0 until Task 9d Step
    8g's NEAR, which arms the direction samplers from the moment the rotor is in the
    window until it has moved forward out of it, so that the one way from in it to behind
    it is seen. See THE ARGUMENT's step (c).]

      * THE INDEX PARK. `PRIME`/`PURGE` are the only thing that moves the rotor
        uncounted, and they used to stop wherever the button was released. They now keep
        the step train running past the release until the rotor next reaches the index
        (`PARK`, an SR latch set by the button and cleared by `IDX_TICK`), so a prime
        ENDS AT THE INDEX from any release phase. The bound is the watchdog itself: a
        stall trip also clears `PARK`, so a dead encoder costs at most 223 further
        commanded steps of priming rather than running the head forever.
      * THE HOMED CHECK. `IDX_TICK` is set by a crossing and cleared by the next
        commanded step, and the step train stops between doses -- so `IDX_TICK` sampled
        at dose start IS the predicate `v_start = 0`. It is sampled into `HOMED` on
        `DOSE_ACTIVE`'s rising edge and ANDed into the completion gate. A dose that did
        not start at the index cannot be certified, whatever it does afterwards.
      * `POR` NOW CLEARS `IDX_TICK` INSTEAD OF SETTING IT. Round 1 had power-on set it,
        which would have made `HOMED` read TRUE at power-up with the rotor's phase
        genuinely unknown -- the same hole, at the one moment it is guaranteed to be
        open. The first dose after a power-on now cannot be certified until a prime has
        parked the head, which is the honest answer: the board does not know where the
        rotor is, and priming is the start-of-session operation that tells it.

    WHAT THAT RETIRES. The rest-phase band is GONE -- not widened. So is commissioning
    requirement 2 (set the encoder's zero to the rotor's rest angle): the index may sit
    anywhere on the circle, because the park moves the ROTOR to the INDEX rather than
    asking a human to move the index to the rotor. The PPR floor (requirement 1) stands;
    it was never about phase.

    COST: two packages, 7 -> 9. One 74HC74 (PARK + HOMED) and one 74LS20 (the completion
    gate grew a fourth input). The 74LS10 is replaced 1:1 by a 74LS27, whose three NOR
    units produce `RUN_PERMIT`, `PANEL_CLEAR` and `PARK_R_N` where NAND units produced
    two signals. `STALL_CLR`/`STALL_R_N` are renamed `RUN_PERMIT_N`/`RUN_PERMIT`, because
    the same term now gates `ARM` as well as resetting the stall latch and naming it
    after one of its two consumers was already misleading.

    =================================================================================
    FIX ROUND 3. A ROTOR THAT RINGS ABOUT THE INDEX CERTIFIED A DOSE IT NEVER DELIVERED,
    AND THE REASON IT SURVIVED TWO ROUNDS IS THE MORE USEFUL HALF OF THIS ENTRY.

    C3 -- CROSSINGS ARE NOT MONOTONE IN ROTATION. Round 2's completion test bounded the
    spacing between index crossings FROM ABOVE (v <= 223, the stall trip) and never from
    below. So a rotor that stopped within a couple of full steps of the index and
    oscillated there produced a `Z` rising edge on every swing; each one set `IDX_TICK`,
    each one reloaded the watchdog, `IDX_FRESH` never dropped, `STALL` never latched, and
    `HOMED` was TRUE -- because the park had genuinely put the rotor on the index, which
    is the very thing round 2 added. All four terms of the completion NAND4 were
    satisfied at the last commanded step. Measured on the placed logic: N = 1, 2 and 4,
    jam at commanded step 1, a ring of +-16 quadrature counts -- 100% under-delivery,
    certified, every time. **+-0.6 counts is enough: +-0.135 degrees, one thirteenth of
    one full motor step.** That is not "a stalled stepper buzzing", it is any residual
    motion at all, and because the park starts every dose ON the index it is exactly
    where the most likely mechanical failure lands -- a head that jams as the dose starts.

    THE ROOT CAUSE, PRECISELY. Round 2's closure used fact (a) -- "the rotor cannot
    outrun the step train, so over any interval it turns at most (commanded steps)/200
    revolutions" -- to conclude K <= N, where K counts CROSSINGS. Fact (a) bounds NET
    ROTATION. Crossings are not monotone in rotation: a rotor can cross the index any
    number of times while turning nothing. The step is simply invalid, and it is invalid
    in the direction that certifies.

    WHY NO TEST CAUGHT IT, WHICH IS THE PART WORTH KEEPING. tests/test_witness_logic.py's
    rotor model advanced the shaft by a NON-NEGATIVE amount once per sub-tick. That
    enforces monotone forward motion -- strictly stronger than the physical premise the
    closure actually stated -- so the model could not express the counterexample, and the
    660-configuration sweep reported 0.0000%. FIVE TIMES IN THIS TASK a defect has
    survived because a check encoded the same mental model as the claim it was checking,
    so check and claim failed together and the suite stayed green. THE ROTOR MODEL IS
    PART OF THE PROOF. Every premise this stage's closure rests on is therefore named
    below, and every one of them has a test that violates it; a premise no test can
    violate is not a premise, it is an assumption.

    WHAT CLOSES IT: A FLOOR, AND A FAULT RATHER THAN A SHRUG.
      * `IDX_HONOUR = (v >= 192) OR PARK`, latched by the crossing's own clock edge into
        `IDX_TICK`. A crossing that arrives fewer than 192 commanded steps after the last
        honoured one is not a revolution mark. 192 is WD_HI's own Q3.Q2.Q1 -- no new
        counter, one NAND unit -- and it sits 8 commanded steps below the 200 an honest
        revolution takes. The USABLE margin is SEVEN, not eight, because of the +-1 step
        of reload slop documented below, and it is measured rather than reasoned about:
        `test_the_floors_margin_against_a_lag_swing_is_seven_commanded_steps` walks a
        rotor's lag swing from 0 to 30 steps and finds the boundary between 7 and 8.
      * A FLOOR ALONE DOES NOT CLOSE IT, and the negative control
        `test_negative_control_without_the_early_crossing_trip_a_ring_is_certified`
        is the proof: a ring that is merely IGNORED below the floor just waits. Crossings
        keep arriving, the first one after v passes 192 is honoured, and the dose is
        certified with the rotor having turned nothing. So a crossing in the band
        32 <= v < 192 during a dose LATCHES THE STALL. `IDX_RAW` (a second flip-flop on
        the same Z edge, D tied HIGH) says a crossing happened; `V_LT_192` says it was
        not going to be honoured; `V_GE_32` arms the check only after the rotor has had
        32 commanded steps to leave the window it was parked in, which is what keeps
        start-of-dose settling out of it; `DOSE_ACTIVE` keeps primes and parks out of it.
      * THE ARMING THRESHOLD IS 32 AND NOT THE 96 WD_HI's Q3 GIVES FOR FREE, and that
        one gate is worth its package. An oscillation about the index emits TWO rising
        edges per cycle, at v = T/2 - t_a and v = T -- so with a 96-step arming threshold
        a ring can STRADDLE the fault band instead of landing in it. Measured on the
        placed logic: a 5 Hz ring of +-2 quadrature counts (+-0.45 deg) puts its edges at
        v = 83 (below 96, ignored) and v = 200 (above 192, honoured), and certifies 100%
        under-delivery. At 32 no sine starting on the index can straddle: the second edge
        is at T and must be at least 192 for the honour, the first is at T/2 - t_a which
        is at least T/4, and T/4 >= 48 > 32 whenever T >= 192. This one was found by a
        RATCHETING-rotor probe written in answer to a coordinator question -- the
        symmetric-ring sweep could not see it, which is the same lesson one level down.
      * A DEADLINE. Round 2 clocked the watchdog from STEP, so `v` FROZE at the last
        commanded step and the completion test then waited for its final crossing FOR
        EVER -- a rotor that wandered into the window at any later time reloaded the
        counter and completed the dose. `WD_CLK = STEP OR (STEP_CLK AND DOSE_PULSE)`: the
        counter keeps counting on the raw step clock for as long as the line is still
        HIGH, so the 23-step lag budget this docstring already claimed is now an actual
        bound rather than an aspiration, and a slow ring trips the stall instead.

    WHAT IS LEFT, MEASURED AND STATED RATHER THAN CLAIMED CLOSED. A ring one of whose
    crossings lands where an honest revolution's index-to-index gap lands IS STILL
    CERTIFIED. The condition is exact and is stated on `v`, not on frequency:
        BLIND IFF NO RAW CROSSING LANDS IN [32, 192).
    DO NOT REDUCE THAT TO A FREQUENCY BAND. An earlier draft of this block did -- "2.2 to
    2.4 Hz" -- and the under-delivery sweep refuted it within the hour: whether a given
    ring's crossings avoid the band depends on the ring's amplitude and period AND on the
    ROTOR'S SUB-COUNT REST OFFSET, which the park leaves anywhere inside one commanded
    step. Measured, from the sweep: a 3.1 Hz ring of +-8 quadrature counts about a rest
    position 6 counts past the index puts its first crossing at v = 194 -- inside the
    honour band -- and is certified having turned 0.0000 revolutions; the same ring
    starting 4 counts past the index crosses at v = 180 and faults. Ten of the sweep's
    2280 configurations are blind, all of them that one trajectory after a PURGE, whose
    reverse park leaves a different sub-count offset from a prime's forward one.
    NO CHOICE OF THRESHOLDS CAN REMOVE IT: the board's only phase-exact
    observation is "the rotor is at the index", an honest revolution puts 200 commanded
    steps between two of those, and a rotor crossing the index every ~200 commanded steps
    without going anywhere puts exactly the same thing there. The acceptance band IS the
    lag budget. Narrowing it to shrink the blind spot spends the tolerance that lets a
    lagging rotor complete, one for one.
    ALL OF THE ABOVE IS SUPERSEDED BY FIX ROUND 4, AND IS KEPT AS THE RECORD OF WHY.
    Round 3 pinned this residual three ways and recommended that round 4 treat closing it
    as live. Round 4 closed it -- and not by choosing better thresholds; the argument
    above, that no threshold choice can, is still correct. See the fix-round-4 block
    below. TWO THINGS IN ROUND 3'S OWN STATEMENT OF THE RESIDUAL WERE ALSO WRONG, both in
    the same direction, and both are the kind of wrong this task keeps producing:
      * "TEN OF 2280 CONFIGURATIONS" WAS MEANINGLESS, and the same paragraph said why
        without drawing the conclusion: whether a ring is blind turns on the rotor's
        sub-count rest offset, and NO AXIS IN THAT SWEEP VARIED IT. The offset moved at
        all only because the sweep ran doses in sequence and a ring trajectory leaves the
        shaft at a fractional position; nothing chose it. Swept properly -- it is
        `Bench(rest_offset=...)` now, and an axis of every sweep -- the round-3 circuit is
        blind in 38 of 200 ring configurations, not 10 of 2280. The blind band does not
        vanish at other offsets. It MOVES: half-period 210 commanded steps at offset 0,
        160 at offset 7, and there is one somewhere for every offset in between.
      * THE 2.2-2.6 Hz BENCH FIGURE WAS THE FREQUENCY-BAND CLAIM THE SAME BLOCK FORBIDS,
        restated as a bench instruction. Deleted rather than corrected.
      A QUADRATURE TRAVEL COUNTER stays rejected for the reason round 3 gave, and the
      reason is worth keeping because round 4's decode is its mirror image: the travel
      counter's threshold is in COUNTS, one revolution is 4R counts for a programmable R
      between 96 and 4096 PPR, so a threshold safe at 96 PPR is only 5.6 degrees at 4096
      PPR. The guarantee silently WEAKENS as the encoder is programmed finer, which is the
      worst failure direction a commissioning setting can have. The direction samplers
      have the OPPOSITE gradient -- finer makes them stricter, and strictness here is
      loud -- which is the half of the argument round 3 did not have.

    TWO REAL BEHAVIOURS FIXED IN THE SAME ROUND, both found by the same review:
      * A PURGE'S PARK RAN THE HEAD FORWARD. `DIR = NOT(PURGE_ACTIVE)` returned to the
        dose direction the instant the button came up, and the park then kept STEP running
        for up to 200 steps -- up to 50 uL delivered forward and uncounted into the line
        the operator had just deliberately emptied. Spec Sec.6.1's "50 uL into a line that
        is being primed anyway" is true of PRIME and false of PURGE, and Sec.8's "prime and
        purge can never contaminate the welfare count" contained an uncounted forward
        delivery. `DIR = NOT(PARK_REV)` now, with `PARK_REV` set while PURGE's own switch
        node is held LOW and cleared exactly when `PARK` clears.
      * A SHORT PRIME AFTER A FAULT STRANDED THE BOX. After a dose that stalled with `v`
        already near the trip, a PRIME tapped for 5-20 ms tripped the stall a few steps
        into the park (the latch is held clear only while the button is HELD, so it set the
        instant the button came up), `STALL` cleared `PARK`, and the head stopped OFF the
        index with the line stale-HIGH and a stall latched -- a state in which NO dose can
        complete, so round 2's stated mitigation ("never a false completion; the next
        completed dose clears it") was false. `WD_MR = POR OR PRIME OR PURGE` fixes both
        halves: the stale line drops the moment the button goes down, because the watchdog
        is zeroed and `IDX_FRESH` rises with it, and the park that follows the release
        always starts from a zeroed counter and therefore always has its full 255-step
        allowance to reach an index that is at most 200 steps away.

    =================================================================================
    FIX ROUND 4. P-RING IS CLOSED, AND THE REASON IT TOOK FOUR ROUNDS IS THAT ROUNDS 1-3
    ALL ANSWERED THE SAME QUESTION -- "when did the rotor reach the index?" -- WHICH
    CANNOT DISTINGUISH A REVOLUTION FROM A RING AT ANY THRESHOLD.

    C4 -- A CROSSING HAS NO SIGN, AND THE SIGN WAS ON THE BOARD ALL ALONG. Every closure
    this task shipped was a statement about the TIMING of index crossings: a level became
    an edge (round 1), then a start position (round 2), then a floor and a deadline
    (round 3). One index pulse per revolution yields CROSSINGS, and crossings do not
    determine rotation without a DIRECTION. That is why every round's residual had the
    same shape -- "some ring rate defeats it" -- and why round 3 could prove, correctly,
    that no choice of thresholds removes it: a rotor crossing the index every ~200
    commanded steps without going anywhere puts exactly the evidence there that an honest
    revolution does. The acceptance band IS the lag budget.
    `A` and `B` are landed on this connector and decoded for their TRANSITIONS (ENC_XOR,
    the x4 onset detector) and never for their SIGN. That is the whole of this fix.

    WHAT IS PLACED: FOUR DIRECTION SAMPLERS, and the count is the point.
    Quadrature's one useful guarantee is that A and B never change together, so sampling
    ONE channel on an EDGE of the OTHER is inherently race-free and yields the direction
    of that transition -- no comparator, no state machine, no clock faster than the
    encoder. Four 74HC74 units cover all four edges:

        REV_A_UP_N = DFF(D=ENCODER_B, C=ENCODER_A,   ~S=+5V,     ~R=REV_ARM).~Q
        REV_A_DN_N = DFF(D=ENCODER_B, C=ENCODER_A_N, ~S=REV_ARM, ~R=+5V).Q
        REV_B_UP_N = DFF(D=ENCODER_A, C=ENCODER_B,   ~S=REV_ARM, ~R=+5V).Q
        REV_B_DN_N = DFF(D=ENCODER_A, C=ENCODER_B_N, ~S=+5V,     ~R=REV_ARM).Q-bar
        REV_A      = NAND2(REV_A_UP_N, REV_A_DN_N)
        REV_B      = NAND2(REV_B_UP_N, REV_B_DN_N)
        REVERSED   = OR(REV_A, REV_B)
        STALL_S_ANY= OR(STALL_S_X, REVERSED)   [STALL_S_N now inverts THIS]
        REV_ARM    = AND(DOSE_PULSE, PARK_N)   [a formerly tied-off 74LS08 unit]
                     [Task 9d Step 8f: AND(OR(DOSE_PULSE, DOSE_ACTIVE), PARK_N); Task 9d
                      Step 8g: AND(OR(DOSE_PULSE, DOSE_ACTIVE OR NEAR), PARK_N) -- see
                      THE CIRCUIT below]
        ENCODER_A_N / ENCODER_B_N = NAND2(x, x)

    Each sampler exports whichever of Q and Q-bar is HIGH for FORWARD, so all four nets
    are active-LOW "this edge went backwards" and the two NANDs need no inverter. The
    asynchronous input that holds a disarmed sampler is chosen per unit (~RD where the
    forward sense is Q LOW, ~SD where it is Q HIGH), so a disarmed stage reads FORWARD.

    WHY THIS IS A CLOSURE AND NOT A FOURTH THRESHOLD. The index window is ONE quadrature
    count wide -- the manufacturer's own `I = P/2`, quoted below -- so BOTH of its edges
    ARE count boundaries. Therefore: a trajectory that never crosses a count boundary
    produces no index edge at all and can certify nothing; a trajectory that produces
    repeated index edges must cross a count boundary backwards, once per cycle; and all
    four samplers together see EVERY count boundary crossed backwards. There is no rate,
    no amplitude and no threshold anywhere in that argument, which is why the measured
    result has none either: swept over rest offset x amplitude x half-period x index
    alignment, nothing rings its way to a certified dose. The closure's P-FORWARD stops
    being a premise and becomes a CHECKED property, which is the first time in four
    rounds that a premise has moved in that direction.
    TASK 9d STEP 8f CORRECTS "EVERY". The samplers armed on the edge that raises the line,
    so until Step 8f they saw every boundary crossed backwards EXCEPT THE DOSE'S FIRST
    TRANSITION -- and a first count backwards out of the window, re-entered late at
    v >= 192, was certified as a revolution having turned nothing. They now arm from
    DOSE_ACTIVE, so they see every boundary crossed backwards from the dose's start until
    the line falls, outside a park. The argument is about motion DURING the dose. It says
    nothing about a rotor already BEHIND the window when the dose starts, which needs no
    backward crossing during the dose at all; that was Task 9d Step 8g, and its fix (NEAR,
    below) arms the samplers between doses too, from the moment the rotor is in the window
    until channel B has moved forward with Z LOW.

    WHY FOUR SAMPLERS AND NOT ONE OR TWO -- THE TWO PACKAGES THIS ARGUMENT COSTS.
    One sampler (A's rising edge) sees a reversal only across one boundary in every four
    quadrature counts; two on one channel, one in every two. WHICH boundary the index
    sits on is set by the encoder's programmed zero -- a bench operation this board
    cannot read. So fewer than four makes the welfare guarantee depend on a commissioning
    setting again, which is precisely what round 2 spent a whole round retiring for the
    rest phase. MEASURED on the placed circuit, by tying the unwanted samplers' clocks to
    GND (`test_the_cheaper_direction_decodes_all_leave_a_hole`): at index alignments where
    they fail, the one- and two-sampler decodes certify rings that four refuses, and which
    alignments those are depends on the residue the zero lands on. The cheaper decodes are
    not uniformly worse -- they are worse AT SOME ALIGNMENTS, which is the failure mode
    that gets shipped and not caught.

    `REV_ARM` IS THE PART I GOT WRONG TWICE BEFORE MEASURING, so both wrong versions are
    committed as negative controls rather than described -- AND THE VERSION THAT SURVIVED
    THEM WAS WRONG A THIRD WAY, which no measurement tried until Task 9d Step 8f (the
    third bullet):
      * ARMED ON `DOSE_ACTIVE` -- the obvious choice, "watch the direction while the dose
        is running" -- LEAVES THE HOLE OPEN. The crossing that certifies a ring routinely
        lands in the TAIL, after the last commanded step: the completion deadline exists
        precisely so the board can wait there for a late crossing. A sampler cleared at
        that moment cannot see the reversal that produced the crossing it is waiting for.
      * ARMED ON `DOSE_PULSE` ALONE BREAKS A MID-FLIGHT PURGE -- AND THE FIRST REASON I
        WROTE FOR THIS TERM WAS WRONG, WHICH IS RECORDED BECAUSE IT SOUNDED BETTER THAN
        THE TRUE ONE. I wrote: "a purge's park is a deliberate reverse and the line goes
        HIGH partway through any park longer than 96 commanded steps, so the samplers
        latch a stall mid-park." The second half is false. During a STANDALONE park
        DOSE_ACTIVE is LOW, which asserts MOVED's ~RD while IDX_FRESH asserts its ~SD, and
        74HC74 Table 3's both-inputs-LOW row gives Q-bar = H -- so DOSE_PULSE's own ~SD is
        never asserted and the line stays LOW. Measured: with PARK_N removed, no
        standalone purge at any release phase latches anything.
        THE REAL CASE is a button pressed DURING a dose. The line can be HIGH with PARK
        set only while DOSE_ACTIVE is also HIGH (DA_N LOW holds the completion gate off
        and MOVED is already set), and a mid-flight PURGE is then a deliberate reverse
        with the line HIGH: without PARK_N the samplers latch a stall on it, STALL clears
        PARK, and the purge's park is aborted off the index. Measured at
        `purge_at` = 200-300 commanded steps of a two-revolution dose.
        SEEING IT AT ALL NEEDED A SECOND CORRECTION: round 3's `prime_at` pressed the
        button without moving the head, so a mid-flight purge modelled that way is a purge
        that does not purge. The harness now runs the head in the board's own DIR for as
        long as the button or its park holds the step train.
      * ARMED ON `DOSE_PULSE` ALONE MISSES THE DOSE'S FIRST EDGE (Task 9d Step 8f). The
        line rises ON the dose's first quadrature transition -- that is what MOVED is -- so
        the sampler that transition clocks is still held forward by its asynchronous input
        when the edge arrives (REV_ARM rose 73 ns later at typ, and the zero-delay model
        loses it the same way). A first count backwards out of the index window, followed
        by a late forward count back in, was certified as a revolution having turned
        nothing, under every delay model. Committed as
        `test_negative_control_arming_the_samplers_on_dose_pulse_alone_misses_the_first_edge`.
      `AND(DOSE_PULSE, PARK_N)` read as the sentence it is: watch the direction while the
      witness line is HIGH and no park is running. AS OF TASK 9d STEP 8f IT IS
      `AND(OR(DOSE_PULSE, DOSE_ACTIVE), PARK_N)`: watch the direction while a dose is
      running OR the line is HIGH, and no park is running -- DOSE_ACTIVE so the first
      transition is sampled, DOSE_PULSE so the tail still is. The dose's first commanded
      step cannot be issued before DOSE_ACTIVE is HIGH, and the rotor cannot move before
      it is commanded, so the arm is up two gates after the dose starts and a mechanical
      response before any transition the dose can cause. It costs no package -- the queue
      guard's fourth AND unit was tied off, and so was the witness stage's fourth OR --
      and it does not rest on the 74HC74 ambiguous row the way arming on the line alone
      would.
      AS OF TASK 9d STEP 8g IT IS `AND(OR(DOSE_PULSE, DOSE_ACTIVE OR NEAR), PARK_N)`:
      watch the direction while a dose is running, the line is HIGH, OR NEAR IS SET (the
      rotor is in the index window, or has not yet moved forward past channel B's first
      edge above it), and no park is running. NEAR is placed after the synchroniser below;
      the OR is one tied-off 74HC00 unit, NAND(DA_N, NEAR_N). The DOSE_ACTIVE arm is four
      gates from DOSE_ACTIVE now (43 ns typ, 103 ns max), still a mechanical response
      ahead of anything the dose can move.

    WHAT IT COSTS, IN THE DIRECTION THAT MATTERS FOR AN ANIMAL. The samplers fire on ONE
    backward quadrature count, so a dose that genuinely delivered is refused if the shaft
    ever gives back a full count while they are armed: 0.225 deg at the factory-default
    400 PPR, 0.9375 deg at the 96 PPR floor. (Until Task 9d Step 8f "armed" meant "the
    line is HIGH", which left the dose's FIRST transition free; it is now part of the
    price, pinned by
    `test_the_price_of_sampling_the_first_edge_is_a_refused_first_transition_twitch`.) A retreat SMALLER than one count faults only
    when it happens to straddle a boundary, which is a coin whose bias is the retreat.
    Measured (`test_the_price_of_the_direction_samplers_is_one_quadrature_count`): a full
    count is refused at every rest offset, half a count at some, a tenth at few.
      IS THAT A REAL RISK? A stepper rotor oscillates about the commanded phase at its own
      natural frequency; its instantaneous velocity goes negative -- the only thing a
      direction decode can see -- exactly when the oscillation's peak speed exceeds the
      commanded speed, i.e. when 2*pi*A/T > 4 counts per step. Measured against the placed
      logic at 100 Hz (T = 6.75 commanded steps): the threshold is A = 4.3 counts, which is
      1.07 FULL MOTOR STEPS of oscillation amplitude; at 50 Hz it is 2.1 full steps (1.59 and
      3.2 until Step 9n: it is the step rate over 2*pi*f). A 1.8 deg hybrid's pull-out angle
      is two full steps, so a rotor between 1.07 and 2 keeps sync and is refused. That is not a
      comfortable margin and it belongs on the bench list (spec Sec.12) rather than in a
      sentence asserting that healthy rotors behave.
      THE COMMISSIONING LEVER, now that the PPR setting has a second consequence: coarser
      makes the board more tolerant of a twitch and blinder to a sub-count ring; finer
      does the reverse. Both directions are LOUD at the 96 PPR floor -- see the residual
      below -- which is why the floor is unchanged.

    THE ONE THING THIS FIX DEPENDS ON THAT SIMULATION CANNOT SETTLE, stated plainly --
    AND IT WAS STATED THE WRONG WAY ROUND. CORRECTED IN PLACE AT FIX ROUND 5.
    The index window's edges ARE count boundaries, so the Z rising edge of a BACKWARD
    entry and the A-or-B edge that reveals it are SIMULTANEOUS. Two paths then race:
      trip   A/B edge -> sampler DFF -> NAND2 -> OR -> OR -> NAND2 -> STALL ~SD -> STALL_N
      reset  Z edge -> IDX_TICK DFF -> ~PL -> 193 async load -> Q3 -> XOR -> NAND4 -> ~RD
    THIS BLOCK THEN SAID "five stages each; on typical 74HC numbers the trip path is the
    shorter of the two by roughly one counter-load time, and the model resolves it that
    way", and flagged that as an assumption for a scope. It is SIX devices against THREE,
    as the two lines above already showed and the prose did not read: the counter load is
    on the RESET side, the reset arrives 26 ns FIRST at typicals and 84 ns first at the
    -40..+85 C maxima, and `DOSE_PULSE`'s ~RD takes a 26 ns LOW glitch against a 20 ns
    guaranteed minimum pulse width. `Sim` did not resolve the race in favour of the trip
    either -- it ABOLISHES the race, so it could not have tested the claim in either
    direction. Measured with delays: 18 of 600 ring configurations certified. The
    reachability is narrow (a ring confined inside two adjacent counts straddling the
    index edge, N = 1, roughly one assembly in thirty) and the consequence is not: the
    board counts a dose that turned 0.0001 revolutions. See the fix-round-5 block below
    for the measurement and for the two-stage synchroniser that closes it.

    COST: THREE PACKAGES, 41 -> 44 PROJECT-WIDE, and it is reported rather than absorbed.
    Two 74HC74 (the four samplers) and one 74HC00 (the two channel inverters and the two
    collapse gates). No new part TYPES. Three units that were tied off are now doing real
    work -- two 74LS32 ORs on this stage and the queue guard's fourth 74LS08 AND, which
    produces `REV_ARM`. The witness stage is 14 packages -> 17; spec Sec.13's cost table
    is stale by more than this round and Task 11 owes it a reconciliation.

    =================================================================================
    FIX ROUND 5. THE RACE ROUND 4 FLAGGED RESOLVES AGAINST US, AND THE MODEL THAT SAID
    OTHERWISE COULD NOT HAVE SEEN IT EITHER WAY.

    C5 -- THE COMPLETION RESET BEATS THE REVERSE TRIP BY 26 ns, AND THE WITNESS LATCH
    CLEARS. Round 4 closed P-RING and then wrote down, as the one thing it could not
    settle, that a backward entry into the index window makes the `Z` edge and the `A`/`B`
    edge that reveals it SIMULTANEOUS, so the completion reset and the stall trip race. It
    said "five stages each; on typical 74HC numbers the trip path is the shorter of the
    two by roughly one counter-load time". Its own diagram in the same block counted SIX
    devices against FOUR, and the conclusion was drawn from the prose. Walked from the
    placed netlist, both paths meet at the completion NAND4:

      reset  ENCODER_Z -> IDX_TICK(74HC74 nCP) -> WD_HI(74HC193 ~PL) -> IDX_FRESH(74HC86)
             17 + 25 + 14 = 56 ns                                       THREE devices
      trip   ENCODER_A -> ENCODER_A_N(74HC00) -> sampler(74HC74 nCP) -> REV_A(74HC00)
             -> REVERSED(74LS32) -> STALL_S_ANY(74LS32) -> STALL_S_N(74HC00)
             -> STALL(74HC74 ~SD) -> STALL_N   9+17+9+10+10+9+18 = 82 ns   SIX devices

    THE COUNTER LOAD IS ON THE RESET SIDE. `DOSE_PULSE_RESET_N` therefore glitches LOW for
    26 ns against the 74HC74's tW(~RD LOW) of 7 ns typical and 20 ns guaranteed, the
    witness latch clears, and the dose is certified. At the -40..+85 C maxima the gap is
    84 ns, so the defect is WORSE at temperature, not better.
    MEASURED on a delay-annotated event simulator over the same `build_graph()` netlist
    (tests/timedsim.py, tests/test_timed_model.py): 18 of 600 ring configurations refused
    by the committed zero-delay model are certified by the timed one. The rotor turned
    0.0001-0.0006 revolutions; the line fell at exactly 200.0 / 210.0 / 220.0 commanded
    steps, inside `T_fault`, so spec Sec.2.2 scores each as a DELIVERED DOSE -- and the
    board then ends with `STALL` latched AND `DOSE_PULSE` LOW: it counts the phantom dose
    and faults on the next one. Robust across datasheet typ, datasheet max, a uniform
    12 ns per device, and each of those with a 20 ns minimum-pulse-width filter on the
    74HC74 asynchronous inputs: certified in all six. For the trip to win you would need
    sub-5 ns 74HC.

    WHY NO TEST COULD HAVE CAUGHT IT, WHICH IS AGAIN THE MORE USEFUL HALF.
    tests/test_witness_logic.py's `Sim._settle()` runs `_comb()` to a fixed point before
    `_async()` ever reads a latch input, and its own docstring states that as a
    correctness fix -- "No latch ever sees an unsettled gate." It is one, for what it was
    written against. But it does not resolve this race in favour of the trip; IT ABOLISHES
    THE RACE. No ordering of gate evaluations can produce a transient at all, so no glitch
    can exist, so no check written against that model can see one, and iteration order is
    irrelevant. THE CHECK AND THE CLAIM SHARED THE ASSUMPTION THAT GATE DELAYS DO NOT
    MATTER, AND THEY FAILED TOGETHER. That is the sixth time in this task. The remedy is
    not a better zero-delay model: it is a SECOND model, with different assumptions, over
    the same netlist, with the equivalence between them asserted so a divergence is a
    finding rather than a bug in the new model.

    WHY THE OBVIOUS REPAIR DOES NOT WORK, and it is the one the brief and spec Sec.6.1
    both point at: move the reverse term out of the stall latch and feed it to the
    completion gate as a LEVEL, taking the flip-flop out of the trip path. That makes the
    trip ENCODER_A_N -> sampler -> REV_A -> REVERSED -> an inverter = FIVE devices against
    the reset's THREE. On datasheet typicals it wins by 2 ns. Under a uniform 12 ns per
    device it LOSES by 24 ns and the glitch is back. A RACE BETWEEN TWO COMBINATIONAL
    PATHS OUT OF ONE EVENT CANNOT BE CLOSED BY COUNTING GATES -- only won by a margin
    somebody has to keep re-checking against every part substitution the BOM ever makes.
    It also costs the stall latch its second job: `STALL` clears `PARK`, and the reverse
    trip is the one fault a mid-flight purge must NOT be able to raise.

    WHAT CLOSES IT: THE RESET PATH LEAVES THE ENCODER'S EDGE DOMAIN.
        IDX_FRESH_S1   = DFF(D=IDX_FRESH,    C=WD_CLK, ~S=+5V, ~R=POR_N).Q
        IDX_FRESH_SYNC = DFF(D=IDX_FRESH_S1, C=WD_CLK, ~S=+5V, ~R=POR_N).Q
    and the completion gate's freshness term is `IDX_FRESH_SYNC` instead of `IDX_FRESH`.
    A two-stage synchroniser cannot raise its output until the SECOND `WD_CLK` edge after
    the crossing, which is one full step-clock period -- 1 ms -- after the first. The stall
    latch settles in 82 ns. The completion gate's blocking term is LOW for four orders of
    magnitude longer than any gate delay before its enabling term can rise, so the gate
    emits NO GLITCH AT ALL rather than a narrow one. That is a structural ordering rather
    than a timing budget: it holds for every per-device delay whatever, which is what the
    six delay models in tests/test_timed_model.py are for -- five of them, since under
    uniform12 without the pulse-width filter the placed board refuses a healthy dose too,
    so the check proves nothing there (Task 9d Step 8e).
    WHY TWO STAGES AND NOT ONE. One stage holds the reset until the first `WD_CLK` edge
    after `IDX_FRESH` has risen, then one clock-to-Q more: anywhere from one tCP to a full
    step-clock period, depending on where that edge lands relative to the encoder edge --
    a phase nothing on the board sets, because the encoder knows nothing of the step
    clock. (Until Task 9d this paragraph gave the worst phase's figure as if it held at
    every phase, and no test could check it either way: tests/timedsim.py had no skew.)
      * AT EVERY PHASE BUT ONE BAND the held reset reaches the completion gate after the
        stall latch has settled, and there is no glitch. The phase with the two edges
        simultaneous -- the only one tests/timedsim.py could produce until Task 9d,
        because `tick()` applied every input of a sub-tick at t = 0 -- is one of these:
        the edge reaches the first stage before the reset path has moved `IDX_FRESH`, so
        the first edge after it is a full period later, and a one-stage board certifies
        0 of the 36 race-ring configurations at typ and at max. THE SUITE COULD NOT TELL
        ONE STAGE FROM TWO.
      * AT THE WORST PHASE the edge reaches the first stage just as `IDX_FRESH` rises and
        the reset is held for one tCP alone, so one stage subtracts exactly one 74HC74
        clock-to-Q from round 4's head start: 26 - 17 = 9 ns at typ, 84 - 44 = 40 ns at
        max. The band of phases that leave any glitch is as wide as that residual: the
        encoder edge leading the clock edge by 38-46 ns at typ and 83-122 ns at max (from
        the reset path less `WD_CLK`'s two 74HC00, up to the trip path less those and
        tCP). At 42 ns (typ) and 103 ns (max) the one-stage board certifies 15 of the 36
        -- the same 15, falling at the same commanded step, that the board with no
        synchroniser certifies.
      * STEP 9n's INDEX GATE is on the reset path and takes 10 ns (typ) or 25 ns (max) of
        its head start: at typ what one stage leaves is then under zero, and it certifies no
        race ring at any skew from 0 to 200 ns; at max its band is 108-130 ns, measured. The
        figures in this section are the board's before the gate.
      * STEP 9n FIX ROUND 1's ENCODER INPUT FILTER (1k, 27 pF, two Schmitts a channel) is on
        both paths and is slower falling than rising; the race's Z edge rises and its A/B
        edge falls, so the head start becomes 31 ns at typ and 111 at max (119 and 170 at
        the filters' worst spread), and the one-stage band is 94-107 ns at typ and 244-310
        at max (79-180 and 185-310 at the spread). The placed board refuses all 36 at every
        skew from -60 to +400 ns and at both ends of the spread (spec Sec.6.1).
    So one stage is not enough because a phase exists at which the residual still clears
    the latch: 40 ns at max is twice the 74HC74's 20 ns guaranteed tW(~RD). The second
    stage takes the first stage's output as it stood BEFORE each edge, so `IDX_FRESH_SYNC`
    cannot rise at the edge where the first stage first saw `IDX_FRESH` HIGH, wherever in
    the period that edge landed -- only at the next one, a full period later. The placed
    board refuses all 36 at every skew from -60 to +200 ns in 10 ns steps, at typ and at
    max, and certifies a healthy dose unchanged at each. The regression guard is
    tests/test_timed_model.py section 6: in the default set
    `test_skew_one_stage_certifies_the_race_rings_the_placed_board_refuses`, and the sweep
    `test_skew_the_placed_board_refuses_the_race_at_every_skew` (marked slow). The same
    one-period wait is the standard cure for the metastability the first stage can suffer
    if `IDX_FRESH` moves inside its setup window, which the timed model does not simulate.
    One mechanism, both problems.

    WHAT IT COSTS, STATED RATHER THAN ABSORBED.
      * ONE PACKAGE, 44 -> 45 PROJECT-WIDE; the witness stage 17 -> 18. A 74HC74, both
        units used. There was no spare flip-flop unit anywhere on this stage (seven
        packages, fourteen units, all fourteen doing work) and the two spare GATE units
        cannot make a clock domain.
      * THE FALL IS UP TO TWO COMMANDED STEPS LATE -- 2 ms on a 200 ms pulse, measured at
        exactly one step on every healthy dose at N = 1..4. The RISE is untouched: `MOVED`'s
        ~SD is still the RAW `IDX_FRESH`, so spec Sec.2.2's +-1 ms rising-edge guarantee
        and the 96-step rise of last resort are unchanged. The fall's budget is
        T_fault = nominal + 200 ms, and fix round 3's own completion deadline already
        spends up to 223 ms of it letting a late crossing land.
      * THE EFFECTIVE FRESHNESS THRESHOLD IS 96 TO 98 COMMANDED STEPS, because the
        synchroniser also holds the old value for up to two clocks after `v` passes 96.
        The closure needs T_fresh <= 800 - 3*T_trip = 131 at N = 4; 98 passes with 33
        steps to spare, and nothing else in the argument moves.
      * IT CAN ONLY MAKE THE BOARD REFUSE MORE. `IDX_FRESH_SYNC` is HIGH only if
        `IDX_FRESH` was HIGH at two consecutive `WD_CLK` edges, which is strictly stronger
        than `IDX_FRESH` being HIGH now.
      * THE OBSERVED INTER-DOSE LOW SHORTENS BY THE SAME 1-2 ms, and that is the one place
        this latency touches a number somebody else decodes. The rate limiter re-triggers
        on dose COMPLETION and counts 50 ms (NOTE4), so the LOW a reader sees between two
        back-to-back doses at spec Sec.3.1's sustained maximum goes from ~50 ms to ~48 ms.
        wl_xreward/witness.py's `CONFIG_PULSE_MAX_MS` is 35 ms -- the ceiling that keeps a
        dose burst from decoding as a configuration frame -- so the margin goes from 15 ms
        to 13 ms. Stated because it moved, not because it is close.
    `WD_CLK` IS THE RIGHT CLOCK because it is the clock `v` is measured in, and because
    there is no state in which the witness line is HIGH and it is stopped:
    `WD_CLK = STEP OR (STEP_CLK AND DOSE_PULSE)` keeps running on the raw step clock for
    as long as the line is HIGH, which is the whole tail. A faster tap off the 74HC4060
    (Q4 is 256 kHz and is a no_connect today) would cut the added latency to ~8 us and was
    rejected: it puts a 256 kHz clock net across the sheet to buy a latency nothing needs,
    and spec Sec.7.5's EMC rules would then have something to say about it.

    AND ONE THING ROUND 4's OWN HARNESS GOT WRONG, WHICH HAD TO BE FIXED BEFORE ANY OF THE
    ABOVE COULD BE TRUSTED. `Bench.dose()` drove `DOSE_ACTIVE` for exactly 200N WALL-CLOCK
    commanded steps. The board counts `GATED_STEP = STEP_CLK AND ARM AND DOSE_ACTIVE` with
    `ARM = RUN_PERMIT AND PARK_N AND ARM_SW` (and STALL_N since Step 9p), so a button press FREEZES the dose counter
    (as wired then; since R-L103 the press ENDS the dose)
    and `DOSE_ACTIVE` stays HIGH until the head has actually been given its 200N steps.
    Every mid-dose button case in the suite therefore ran on a timeline the board cannot
    produce. Re-run with the window counted the way the board counts it:
      * `REV_ARM`'s `PARK_N` term SURVIVES, and its docstring's mechanism was right while
        its test's observable was wrong. 0 of 8 mid-dose purge points separate the placed
        board from the board without `PARK_N` on "(stall latched, dose certified)" --
        BOTH latch a stall, and on the placed board it is the EARLY-CROSSING trip doing
        it, which is the correct response to a dose somebody purged in mid-flight. What
        separates them is THE PARK, which is what the claim was always about: with
        `PARK_N` the purge's index park runs 49-199 commanded steps and ends ON the index;
        without it the samplers fire on the purge's own deliberate reverse, `STALL` clears
        `PARK`, and the park is aborted after the ten steps of the button hold, leaving the
        head 80 to 720 quadrature counts off the index. 10 of 10 purge points separate
        them on that, at N = 1, 2 and 4.
      * A MID-DOSE `PRIME` NOW MOVES THE HEAD. Round 4's harness pressed the button
        without running the head, while the test that used it described a prime that
        does -- and a prime that does not prime is not a prime. Both buttons now run the
        head in the board's own `DIR` for as long as the button or its park holds the step
        train.

    =================================================================================
    THE PART THIS DEPENDS ON, FROM THE MANUFACTURER'S OWN DOCUMENT (Step 1).
    Same Sky (formerly CUI Devices) "SERIES: NEMA11-AMT112S | DESCRIPTION: STEPPER
    SERVO MOTOR", datasheet dated 09/12/2024, revision 1.03 ("CUI Devices rebranded to
    Same Sky", p.6 REVISION HISTORY), fetched directly from the manufacturer's own
    domain sameskydevices.com (/product/resource/nema11-amt112s.pdf), not a distributor
    mirror:
      - p.2, "AMT112S ENCODER / INCREMENTAL CHARACTERISTICS": channels = "CMOS Voltage:
        A, B, Z"; index = "one pulse per 360 degree rotation". So the index exists, and
        it is one pulse per REVOLUTION regardless of the programmed PPR.
      - p.2, "ENCODER WAVEFORMS", Figure 1 and its parameter table: with R = resolution,
        T (period) = 360/R mechanical degrees, P (pulse width) = T/2, S (A/B state
        width) = P/2, and I (INDEX WIDTH) = P/2. So the index is asserted for exactly
        T/4 = 90/R mechanical degrees -- ONE quadrature count of the 4R counts in a
        revolution. At the factory-default 400 PPR that is 0.225 deg; at the selectable
        minimum 48 PPR, 1.875 deg.
      - p.5, "ENCODER CONNECTIONS" (the 17-way combo connector, mating part JAE
        FI-W17S): pin 12 = "Z+", alongside pin 10 = "A+", pin 8 = "B+", pin 6 = "+5 V",
        pin 4 = "GND". The index IS on a conductor this board can land, on the same
        connector as A and B -- so Step 1's stop-and-report condition does not apply.
      - p.2, "AMT112S ENCODER / ELECTRICAL": VDD 4.5-5.5 V, output high >= VDD-0.1 V,
        output low <= 0.1 V, 15 mA/channel, rise/fall 8 ns. Z is the same 5 V CMOS
        push-pull driver as A and B, so it needs no level shift into 74HC at +5 V.
      - p.2, note 2: "Zero position alignment set with AMT One Touch Zero(TM) module,
        AMT Viewpoint(TM) PC software, or serial commands." The index ANGLE is settable
        at commissioning. This is the same bench operation that sets the resolution
        (note 1: "Resolution programmed with AMT Viewpoint(TM) PC software. Default
        resolution set to 400 PPR."), and neither is readable from this board.

    ---------------------------------------------------------------------------------
    THE LOGIC PARTS, EACH CONFIRMED AGAINST ITS OWN MANUFACTURER DATASHEET before its
    pins were wired. Fetched directly from Nexperia (assets.nexperia.com), not from a
    distributor mirror or from memory of the 7400 family:
      - "74HC193; 74HCT193 Presettable synchronous 4-bit binary up/down counter",
        Rev. 8, 14 March 2024. Table 2 pin description: D0-D3 = 15, 1, 10, 9 (D0 LSB);
        Q0-Q3 = 3, 2, 6, 7 (Q3 MSB); CPD = 4; CPU = 5; PL = 11 (asynchronous parallel
        load, active LOW); TCU = 12 (terminal count up, active LOW); TCD = 13; MR = 14
        (asynchronous master reset, active HIGH); GND 8, VCC 16. Behaviours relied on,
        all quoted under THE WATCHDOG below: the up-count configuration, the count-15
        TCU assertion, the MR override, and the asynchronous parallel load. Already this
        sheet's counter of choice (four in the dose down-counter, two in the rate
        limiter), so no new part family.
      - "74HC74; 74HCT74 Dual D-type flip-flop with set and reset; positive
        edge-trigger", Rev. 9, 2 April 2024. Table 2: 1RD 1, 1D 2, 1CP 3, 1SD 4, 1Q 5,
        1Q-bar 6, GND 7, 2Q-bar 8, 2Q 9, 2SD 10, 2CP 11, 2D 12, 2RD 13, VCC 14 -- nSD
        and nRD are both "asynchronous ... (active LOW)". Table 3 (the asynchronous
        table) gives the case this stage depends on in three places: with nSD and nRD
        BOTH LOW, nQ = H and nQ-bar = H. Table 4 confirms the clock is LOW-to-HIGH
        edge-triggered, and that an asynchronous input held LOW OVERRIDES the clock --
        which is why IDX_TICK's own clear window is sized below.  Section 1 adds a
        property worth having on an encoder-derived clock: "Schmitt-trigger action in
        the clock input, makes the circuit highly tolerant to slower clock rise and fall
        times." THREE packages of it now: an edge-triggered latch is the right primitive
        for "remember that this edge happened", which is the whole of the C1 fix.
      - FIX ROUND 2: the 74HC10 citation that stood here is deleted with the package.
        The two gate packages this stage now uses are cited in full at _NOR3_PINS /
        _NAND4_PINS above, from Texas Instruments' own datasheets: SCLS088E (SNx4HC27
        triple 3-input NOR, rev. June 2021) and SCLS086G (SNx4HC20 dual 4-input NAND,
        rev. April 2021). Both are read from the installed symbol via unit_pins() before
        a pin is wired, and both were checked line by line against those Pin Functions
        tables -- including the 74HC20's pins 3 and 11, which the datasheet marks "Not
        internally connected" and which nothing here places a label on.

    ---------------------------------------------------------------------------------
    TRAP 1, AND WHY THE PREMISE BEHIND IT IS A COMMISSIONING REQUIREMENT, NOT A FACT.
    task-9c-brief.md states it as given: "The rotor rests AT the index ... at rest the
    index is already asserted." That is true only if the encoder's zero has been set so
    that the index WINDOW contains the rotor's rest angle. The window is 90/R degrees
    wide (0.225 deg at 400 PPR) and the rest angle repeats every 1.8 deg step, so for an
    arbitrarily assembled unit the rest angle falls inside the window about one time in
    eight. It is a fixed property of a given assembly: if it is not true, it is not true
    for every dose that box ever delivers.

    THE FIRST BUILD GOT THE CONSEQUENCE BACKWARDS. It treated "Z is HIGH at rest" as the
    lucky case and built a circuit that was "correct either way", then hung the stall
    latch's reset on Z's LEVEL -- which is precisely the case that DISABLES it. Round 1's
    fix did the opposite: nothing read Z as a level. Z drove exactly one pin on this
    sheet, the CLOCK of IDX_TICK, so only its RISING EDGE was observed, and the level
    standing at dose start was invisible to every gate downstream.
    [Fix round 3 made that two clock pins (IDX_TICK and IDX_RAW). TASK 9d STEP 8g AMENDED
    THE RULE, by Jake's ruling (2026-11-07), and the rule as it now stands is the amended
    one below; the reason is the rule's own: a level read of Z was forbidden because it
    could hold a check OFF. Step 8g's detector -- W' when the ruling was made, NB (NEAR)
    since ruling R-L43, on the same parts -- reads Z as a level through one Schmitt
    inverter, and it reaches one place: REV_ARM, the four direction samplers' arming
    inputs. REV_ARM HIGH only lets a sampler record a backward
    count, and a backward count can only latch STALL, which blocks the fall and ends a
    park; it enables nothing, clears nothing and cannot hold the watchdog reset. So that
    level can only ADD refusals. The rule is now "every non-clock path from ENCODER_Z ends
    at the samplers' arming inputs", and tests/test_witness_logic.py walks the graph to
    check it -- crossing passive parts too, so C1 through a series resistor is seen (Step
    8g fix review 1, I3) -- with negative controls that rebuild C1 through the new
    inverter and through a resistor. What it does not remove is the commissioning
    dependence C1's reasoning was also about: NEAR's PRICE depends on the index's A/B
    state and width and on where the rest sits (the placement comment at NEAR).]

    FIX ROUND 2: THE COMMISSIONING ALIGNMENT IS NO LONGER LOAD-BEARING AT ALL, AND THE
    REQUIREMENT IS RETIRED RATHER THAN WIDENED. Round 1 turned the 0.225 deg window into
    a 173 deg band (`p < 0.48`) and called that a self-verifying setting. It is not
    self-verifying: OUTSIDE the band a unit faults visibly, but INSIDE it a stall two
    steps past the rotor's single index crossing is certified as a complete dose, short
    by up to 46.5% at N = 1 (the probe in the fix-round-2 block above). A band whose
    interior mis-certifies is not a tolerance, it is an untested region.

    What replaces it: THE ROTOR IS MOVED TO THE INDEX INSTEAD OF THE INDEX TO THE ROTOR.
    `PRIME`/`PURGE` end with an index park (below), so the rotor's rest phase is ~0 after
    every prime no matter where the button was released, and `HOMED` refuses to certify
    any dose that did not start there. The encoder's zero may therefore sit anywhere on
    the circle: it cancels out of every statement this stage makes. NOTE10 retires the
    requirement explicitly rather than leaving a stale instruction on the sheet.

    ---------------------------------------------------------------------------------
    TRAP 2 -- ONSET LATENCY IS PPR-DEPENDENT, AND THE FLOOR IS 96 PPR, NOT 400.
    Unchanged by this fix round; the onset detector was not the defect.
    Spec Sec.2.2 requires the rising edge to mark encoder-confirmed rotor onset within
    +-1 ms. Detection granularity is set by how far the shaft must turn before the
    encoder output this circuit watches changes at all:
      - Watching channel A alone, that is one A period, 360/R degrees -- 200 ms / R in
        time at the nominal 200 ms revolution: 0.5 ms at 400 PPR but 4.2 ms at 48 PPR,
        which fails +-1 ms outright. This is the figure task-9c-brief.md quotes.
      - This circuit does not watch A alone. ENC_XOR = A XOR B changes state at EVERY
        one of the 4R quadrature transitions in a revolution (the standard x4 decode:
        the quadrature state sequence 00-10-11-01 makes A XOR B toggle on each step of
        it), and ENC_DIFF compares ENC_XOR against a reference captured at dose start,
        so the FIRST transition in EITHER direction is detected. Granularity is
        therefore ONE QUADRATURE COUNT, 360/(4R) = 90/R degrees.
      - In time, at the nominal 1.8 deg/ms: (90/R)/1.8 = 50/R ms. 0.125 ms at the
        factory-default 400 PPR; 0.52 ms at 96 PPR; 1.04 ms at 48 PPR.
      - The rotor is accelerating out of rest during the first step, so the uniform-
        velocity figure understates it. The bound that does not depend on the rotor's
        acceleration profile is angular: if one quadrature count is smaller than one
        full motor step (1.8 deg), the first transition necessarily occurs DURING the
        first commanded step, hence within that step's own 1 ms period. That needs
        90/R <= 1.8, i.e. R >= 50.
      - The AMT112S's selectable resolutions (same datasheet page) are 48, 96, 100,
        125, 192, 200, 250, 256, 360, 384, 400, 500, 512, 768, 800, 1000, 1024, 1600,
        2000, 2048, 2500, 4096. **The floor is 96 PPR** -- the lowest selectable value
        above 50, at which one quadrature count is 0.9375 deg, just over half a step.
        Only 48 PPR fails. The factory default of 400 sits 4x above the floor.
    COMMISSIONING NOTE, ON THE SHEET (NOTE10): do not program this encoder below 96 PPR.

    ---------------------------------------------------------------------------------
    THE CIRCUIT. Every net below is local to this sheet except DOSE_PULSE (produced),
    and DOSE_ACTIVE / STEP / POR / POR_N (already on this sheet) -- and, as of Task 9d Step
    8g, ENCODER_Z and ENC_Z_N, which cross to the INTERFACE sheet and back: ENC_Z_N comes
    out of a spare unit of that sheet's input Schmitt package.

        ENC_XOR            = XOR(ENCODER_A, ENCODER_B)                 [x4 decode]
        ENC_REF            = DFF(D=ENC_XOR, C=DOSE_ACTIVE).Q     [captured at start]
        ENC_DIFF           = XOR(ENC_XOR, ENC_REF)               [0 at start]
        IDX_FRESH          = XOR(WD_HI_Q3, +5V)                  [inverter: v < 96]
        DA_N               = XOR(DOSE_ACTIVE, +5V)               [inverter]
        MOVED_N            = DFF(D=1, C=ENC_DIFF, ~S=IDX_FRESH, ~R=DOSE_ACTIVE).~Q
        V_LT_192           = NAND4(WD_HI_Q3, WD_HI_Q2, WD_HI_Q1, +5V)   [v < 192]
        IDX_HONOUR         = NAND2(V_LT_192, PARK_N)     [(v >= 192) OR a park]
        IDX_TICK           = DFF(D=IDX_HONOUR, C=ENCODER_Z, ~S=+5V, ~R=IDX_ACK_N).Q
        IDX_TICK_N         = the same flip-flop's .~Q
        IDX_RAW            = DFF(D=+5V, C=ENCODER_Z, ~S=+5V, ~R=IDX_ACK_N).Q
        IDX_ACK_N          = DFF(D=IDX_RAW, C=STEP, ~S=POR_N, ~R=+5V).~Q
        V_GE_32            = OR(WD_HI_Q2, WD_HI_Q3)                     [v >= 32]
        EARLY_N            = NAND4(IDX_RAW, V_LT_192, V_GE_32, DOSE_ACTIVE)
                                                 [this line read WD_HI_Q3 for V_GE_32
                                                  until Task 9d; the gate never did]
        STALL_S_X          = NAND2(WD_TRIP_N, EARLY_N)  [both active-LOW trips]
        ENCODER_A_N        = NAND2(ENCODER_A, ENCODER_A)         [inverter, fix round 4]
        ENCODER_B_N        = NAND2(ENCODER_B, ENCODER_B)         [inverter, fix round 4]
        ENC_Z_N            = NOT(ENCODER_Z)    [interface sheet's 74HCT14, Task 9d Step 8g]
        NEAR_1             = DFF(D=ENCODER_A_N, C=ENCODER_B,   ~S=ENC_Z_N, ~R=NEAR_2).Q
        NEAR_N             = the same flip-flop's .~Q
        NEAR_2             = DFF(D=ENCODER_A,   C=ENCODER_B_N, ~S=ENC_Z_N, ~R=NEAR_1).Q
                                                 [Task 9d Step 8g, NEAR (NB, R-L43): SET
                                                  while Z is HIGH; cleared only by a
                                                  FORWARD B edge with Z LOW, and then
                                                  locked clear until Z is HIGH again]
        DA_OR_NEAR         = NAND2(DA_N, NEAR_N)   [DOSE_ACTIVE OR NEAR, Task 9d Step 8g]
        REV_ARM_EN         = OR(DOSE_PULSE, DA_OR_NEAR)    [Task 9d Step 8f; 8g's input]
        REV_ARM            = AND(REV_ARM_EN, PARK_N)   [the samplers' arming window]
        REV_A_UP_N         = DFF(D=ENCODER_B, C=ENCODER_A,   ~S=+5V,     ~R=REV_ARM).~Q
        REV_A_DN_N         = DFF(D=ENCODER_B, C=ENCODER_A_N, ~S=REV_ARM, ~R=+5V).Q
        REV_B_UP_N         = DFF(D=ENCODER_A, C=ENCODER_B,   ~S=REV_ARM, ~R=+5V).Q
        REV_B_DN_N         = DFF(D=ENCODER_A, C=ENCODER_B_N, ~S=+5V,     ~R=REV_ARM).~Q
        REV_A              = NAND2(REV_A_UP_N, REV_A_DN_N)
        REV_B              = NAND2(REV_B_UP_N, REV_B_DN_N)
        REVERSED           = OR(REV_A, REV_B)            [the rotor went backwards]
        STALL_S_ANY        = OR(STALL_S_X, REVERSED)     [all three trips, active HIGH]
        STALL_S_N          = NAND2(STALL_S_ANY, STALL_S_ANY)     [inverter]
        WD_MR              = NAND2(POR_N, PANEL_CLEAR)     [POR OR PRIME OR PURGE]
        WD_RUN_N           = NAND2(STEP_CLK, DOSE_PULSE)
        STEP_N             = NAND2(STEP, STEP)             [inverter]
        WD_CLK             = NAND2(STEP_N, WD_RUN_N)  [STEP OR (STEP_CLK AND DOSE_PULSE)]
        WD_LO = 74HC193: CPU=WD_CLK,     CPD=+5V, D0-3=0000, ~PL=IDX_TICK_N, MR=WD_MR,
                         TCU=WD_CARRY_N
        WD_HI = 74HC193: CPU=WD_CARRY_N, CPD=+5V, D0-3=0010, ~PL=IDX_TICK_N, MR=WD_MR,
                         TCU=WD_TRIP_N, Q1/Q2/Q3=WD_HI_Q1/Q2/Q3
        RUN_PERMIT         = NOR3(PRIME_ACTIVE, PURGE_ACTIVE, POR)
        PANEL_CLEAR        = NOR3(PRIME_ACTIVE, PURGE_ACTIVE, GND)
        PARK_R_N           = NOR3(IDX_TICK, STALL, POR)
        STALL / STALL_N    = DFF(~S=STALL_S_N, ~R=RUN_PERMIT).Q/.~Q    [SR latch]
        PARK / PARK_N      = DFF(~S=PANEL_CLEAR, ~R=PARK_R_N).Q/.~Q    [SR latch]
        PARK_REV           = DFF(~S=PURGE_RAW, ~R=PARK).Q      [SR latch; DIR = NOT it]
        HOMED_N            = DFF(D=IDX_TICK, C=DOSE_ACTIVE, ~S=+5V,
                                 ~R=RUN_PERMIT).~Q   [Q = "started at the index"]
        HOMED_OR_PARK      = NAND4(HOMED_N, PARK_N, +5V, +5V)     [De Morgan OR]
        IDX_FRESH_S1       = DFF(D=IDX_FRESH,    C=WD_CLK, ~S=+5V, ~R=POR_N).Q
        IDX_FRESH_SYNC     = DFF(D=IDX_FRESH_S1, C=WD_CLK, ~S=+5V, ~R=POR_N).Q
                                                 [fix round 5: the freshness term leaves
                                                  the encoder's edge domain before it can
                                                  certify anything]
        DOSE_PULSE_RESET_N = NAND4(DA_N, IDX_FRESH_SYNC, STALL_N, HOMED_OR_PARK)
        DOSE_PULSE         = DFF(D=GND, C=POR_N, ~S=MOVED_N,
                                 ~R=DOSE_PULSE_RESET_N).Q     [SR latch + a POR clear]

    and, in _place_control_logic() (this sheet's own control row), the three gates the
    park needs -- no new package, one of them a unit that was previously tied off -- plus
    the one input fix round 3 changes there:
        PRIME_OR_PURGE_OR_PARK = OR(PRIME_OR_PURGE, PARK)      [was an unused OR unit]
        PRIME_BYPASS_STEP      = AND(STEP_CLK, PRIME_OR_PURGE_OR_PARK)   [input changed]
        ARM                    = AND(AND(RUN_PERMIT, PARK_N), ARM_SW)    [inputs changed]
                                 (Step 9p: AND(AND(AND(RUN_PERMIT, PARK_N), STALL_N), ARM_SW))
        DIR                    = NOT(PARK_REV)     [fix round 3, was NOT(PURGE_ACTIVE)]

    THE ONE QUANTITY THIS STAGE MEASURES is `v`, the number of step-clock periods since
    the rotor last crossed the index AND WAS BELIEVED (fix round 3: crossings below the
    192-step floor do not reload it). WD_LO/WD_HI hold it: they count WD_CLK up, and
    the index's rising edge asynchronously reloads them to 0 (WD_LO) and 2 (WD_HI), so
    the pair reads 16*(H-2) + L = v. Everything else is three thresholds on that number:
    96 ("not fresh"), 192 ("a crossing below this is not a revolution mark, and inside
    [96, 192) during a dose it is a fault"), and 223 ("stalled").
    WD_CLK IS `STEP OR (STEP_CLK AND DOSE_PULSE)`, NOT `STEP` (fix round 3). During a dose
    the two are the same signal. After it, the second term keeps the counter running for
    as long as the witness line is still HIGH -- which is what puts a DEADLINE on the
    "late, not absent" behaviour below, and stops the counter again the moment the pulse
    falls or a crossing reloads and holds it. An idle box does not count itself into a
    stall: with the line LOW and no STEP, WD_CLK is LOW.

    HOW THE INDEX RELOAD IS EDGE-DERIVED, WHICH IS THE WHOLE OF THE C1 FIX. `~PL` is a
    LEVEL input -- while it is LOW the counter is held at its preset, which is exactly
    the failure C1 was -- so the index's rising edge has to be turned into a bounded
    pulse before it can drive it. IDX_TICK does that and terminates itself IN THE STEP
    CLOCK'S OWN DOMAIN, with no gate-delay budget anywhere:
        Z rises  -> IDX_TICK sets (clock edge)          -> IDX_TICK_N LOW -> ~PL asserted
        next STEP rising edge -> IDX_ACK captures IDX_TICK -> IDX_ACK_N LOW -> IDX_TICK
                                                              clears -> ~PL released
        the STEP edge after that -> IDX_ACK captures 0     -> IDX_ACK_N HIGH -> armed
    So `~PL` is asserted for AT MOST one STEP period (1 ms) per crossing, and IDX_TICK
    is deaf (its own ~RD held LOW) for exactly one further STEP period. The only
    crossing that window could swallow is a SECOND crossing arriving within 1 ms of the
    first -- a whole revolution of the rotor in one millisecond, against a nominal 200 ms
    revolution. It cannot happen, and index ringing as the rotor settles into the window
    at the end of a dose is harmless: the first edge has already reloaded the counter.
    The STEP edge coincident with `~PL`'s release may or may not be counted (the
    datasheet's PL overrides the clock while LOW), so v carries +-1 step of slop. Both
    thresholds have tens of steps of margin; it does not matter, and it is stated rather
    than left for someone to find.
    WHEN STEP STOPS, SO DOES THE CLEARING. Between doses and after the last commanded
    step there is no STEP, so IDX_TICK stays set and the counters stay at the preset,
    v = 0. That is what makes a LATE final crossing work: the rotor lags the commanded
    phase and generally reaches its Nth revolution a few milliseconds AFTER the last
    step, with the step train already stopped -- the crossing still reloads the counter,
    IDX_FRESH still goes HIGH, and the pulse still falls. Late, not absent.

    THRESHOLD 1 -- IDX_FRESH, "v < 96". WD_HI's own Q3 (pin 7, the MSB) is HIGH exactly
    when WD_HI has reached 8, i.e. when v >= 16*(8-2) = 96, and it is a counter output
    that only ever changes on that counter's own clock or load, so it is glitch-free by
    construction and needs no decode: ONE inverter (a spare 74HC86 unit) makes
    IDX_FRESH. It does two jobs:
      * it is the fall term -- as of fix round 5 through a two-stage synchroniser,
        DOSE_PULSE_RESET_N = NAND4(DA_N, IDX_FRESH_SYNC, STALL_N, HOMED_OR_PARK): the
        pulse falls only when the sequencer has issued every commanded step AND the
        rotor crossed the index within the last 96 commanded steps AND no stall is
        latched AND that freshness read has survived two WD_CLK edges. The last clause is
        what stops the asynchronous counter load certifying a dose within a gate delay of
        its own cause; C5 in the fix-round-5 block is what happens without it.
      * it is the RISE of last resort. IDX_FRESH drives MOVED's own ~SD, so a rotor that
        produces no quadrature transition at all still forces the line HIGH within 96
        commanded steps (96 ms) of the dose starting. Spec Sec.2.2 reads a LOW line as
        "armed, healthy, idle"; without this, a dead drive, an open coil, an unplugged
        encoder or a seized head would deliver nothing and record nothing. Spec Sec.5.1
        already states the intended behaviour ("the encoder never confirms a completed
        revolution, and the witness line decays into FAULT") and this is what makes it
        true. T_fault is nominal dose duration + 200 ms (Sec.2.2), so a line that rises
        at 96 ms and never falls is a fault at 496 ms on a one-revolution dose.

    THRESHOLD 2 -- WD_TRIP_N, "v = 223", THE STALL LATCH. FROM THE PART'S OWN DATASHEET
    rather than from the pin name: Nexperia 74HC193 Rev. 8, Section 1, "When the circuit
    has reached the maximum count state of 15, the next HIGH-to-LOW transition of CPU
    will cause TCU to go LOW"; "If the CPU clock is pulsed while CPD is held HIGH, the
    device will count up" (CPD is tied +5V here, CPU carries STEP -- the mirror image of
    the configuration _place_down_counter() uses to count down); and "A HIGH level on
    the master reset (MR) input will disable the parallel load gates, override both
    clock inputs and set all outputs (Q0 to Q3) LOW". Cascading WD_LO's TCU into WD_HI's
    CPU is the standard ripple technique this sheet already uses for the down-counter's
    borrow chain. Preset to (H=2, L=0), WD_HI reaches 15 at v = 13*16 = 208 and TCU_H
    asserts when WD_LO next reaches 15 with STEP LOW, at v = 223.
      WHY THE LATCH IS STILL NEEDED even though IDX_FRESH already blocks the fall: past
      v = 223 the counter WRAPS, and 96 <= (v mod 224) < 224 is not an invariant. On a
      4-revolution dose whose rotor stops at 1.000 rev, v = 600 at the last step, WD_HI
      reads 7 and IDX_FRESH would be HIGH again. The latch is what makes "it stalled"
      stick across the wrap.
      FIX ROUND 3 GIVES THE LATCH A SECOND SET SOURCE, `EARLY_N`, and both arrive on the
      same asynchronous ~SD through one AND (`STALL_S_N`). A fault detector that needs a
      clock edge can miss one, so neither trip is clocked.
      THE LATCH'S RESET IS NOT THE INDEX, AND THAT WAS TRIED AND MEASURED. The obvious
      repair of C1 -- keep the first build's intent ("clear only when the rotor reaches
      the index again") and swap Z's LEVEL for IDX_TICK's EDGE -- is wrong, and the
      simulation caught it: a rotor turning at 3/4 of the commanded rate trips the
      watchdog once per revolution AND clears it once per revolution, and lands the
      clearing crossing at the last commanded step, so a 4-revolution dose was certified
      after 3. A latch that the fault condition itself can clear is not a latch.
      The reset is therefore RUN_PERMIT = NOT(PRIME_ACTIVE OR PURGE_ACTIVE OR POR):
      power-on, or a human holding PRIME or PURGE. (Round 1 called this net STALL_R_N and
      built it from the RAW switch nodes through two NAND units; fix round 2 renames it,
      because the same term now gates ARM as well, and takes it off the SCHMITT-CLEANED
      PRIME_ACTIVE/PURGE_ACTIVE instead -- one 74LS27 NOR unit, one de-glitched input.)
      Within a dose the latch can only SET, so a trip anywhere in a dose disqualifies
      that dose no matter what the rotor does afterwards; between doses nothing clears it
      either, so a latched stall survives until somebody intervenes. Clearing it by
      running the head is the right acknowledgement -- it is the one action that
      demonstrates the head turns -- and PRIME/PURGE already force the witness line into
      FAULT for their whole duration (NOTE6), so nothing is being hidden while the latch
      is held clear. A dose boundary was considered and rejected: DOSE_ACTIVE falling is
      the same instant the completion gate is evaluated, so a dose-end clear races the
      certification it is supposed to gate, and a dose-start clear needs an edge shaper
      this stage has no spare flip-flop for.
      BOTH ASYNCHRONOUS INPUTS of the STALL latch can only be asserted together while
      PRIME or PURGE is held (an index crossing reloads the counter and releases
      WD_TRIP_N, so the trip and a crossing are mutually exclusive). 74HC74 Table 3 gives
      Q-bar = H there, i.e. "not stalled" -- but DOSE_ACTIVE stays latched HIGH through a
      PRIME (NOTE6), so DA_N holds the completion gate off regardless, and when the
      button releases ~RD de-asserts with ~SD still LOW and the latch takes the SET.
      MR (= WD_MR, i.e. POR OR either panel button as of fix round 3) makes both
      counters read 0 at power-up, so TCU_H is inactive and the
      latch comes up cleared DETERMINISTICALLY -- the same standard fix round 4 applied
      to the QUEUE_OVERFLOW latch -- and RUN_PERMIT is asserted through POR release as
      well, so the two paths agree rather than one relying on the other.

    ---------------------------------------------------------------------------------
    THE INDEX PARK (FIX ROUND 2), WHICH IS WHAT MAKES v_start = 0 TRUE RATHER THAN HOPED.
    PARK is a 74HC74 unit used as a pure SR latch, with no clock at all:
        ~S = PANEL_CLEAR -- LOW for exactly as long as PRIME or PURGE is physically held
        ~R = PARK_R_N = NOR3(IDX_TICK, STALL, POR)
    and PARK is OR'd into the PRIME/PURGE step bypass (_place_control_logic()), so the
    step train runs while PARK is set. Read it as a sentence: "pressing a button requests
    a park; reaching the index, latching a stall, or powering on ends it."
      WHY THE SET IS A LEVEL AND NOT AN EDGE. The obvious build is a flip-flop clocked by
      the button's RELEASE edge. That edge is also, exactly, POR's own release edge when
      the reset term includes POR_N -- the two would be released within a gate delay of
      each other out of 74HC74 Table 3's ambiguous row, and losing that race parks the
      head at power-up, i.e. delivers an unrequested dose into the line the moment the
      box is switched on. A level SET cannot: at power-on no button is held, ~S is HIGH,
      POR holds ~R LOW, and PARK comes up CLEARED with no race to lose.
      WHAT HAPPENS WHILE THE BUTTON IS HELD. Crossings arrive continuously (the head is
      running), so ~R pulses LOW once per revolution while ~S is held LOW. Table 3's
      Q = H, Q-bar = H applies for that one step; PARK reads SET either way, the step
      bypass is already asserted by PRIME_OR_PURGE itself, and ARM is already LOW from
      RUN_PERMIT. Nothing downstream can tell the difference.
      WHAT HAPPENS AT RELEASE. If IDX_TICK is HIGH at that instant -- the operator let go
      within one step of a crossing -- ~R is still asserted and PARK clears immediately:
      correct, the rotor is already at the index. Otherwise PARK stays set and the step
      train continues to the next crossing, at most one revolution (200 steps, 200 ms).
      THE BOUND ON A DEAD ENCODER. A park with no crossing coming runs v up to the 223
      trip; WD_TRIP_N sets the STALL latch (RUN_PERMIT is HIGH again by then), STALL
      clears PARK, and the head stops. Worst case 255 further commanded steps of
      priming: a park always starts from CLEARED counters (fix round 3: WD_MR is asserted
      for as long as either button is held), and clearing gives 0000 rather than the
      (h=2, 0) preset a crossing loads, which puts TCU two nibbles -- 32 steps -- further
      off. That is the point rather than a wart: 255 is exactly the allowance a park needs
      to be sure of reaching an index at most 200 steps away, whatever `v` the previous
      dose left behind, and round 2's tapped-PRIME stranding was precisely the case where
      it was short. The box is then left with a latched stall, which is the correct
      report.
      THE ONE REAL-SILICON WART, STATED NOT HIDDEN: PARK clears asynchronously from
      IDX_TICK, so if the crossing lands while STEP_CLK is HIGH the final bypass pulse is
      truncated. That is the same thing ARM dropping already does to GATED_STEP
      (_place_prime_purge()'s own docstring), it costs at most one step of UNCOUNTED
      priming motion, and the counters are being parallel-loaded by that very crossing
      while it happens.

    HOMED COUPLES CONSECUTIVE DOSES, WHICH IS WORTH SAYING OUT LOUD. `IDX_TICK` is
    cleared by the next commanded step, so the crossing that leaves it standing for dose
    n+1 is dose n's OWN FINAL CROSSING. A dose whose final crossing lands LATE -- after
    the step train has stopped, which is the normal healthy case -- still leaves IDX_TICK
    standing, because there is no step to clear it. But a dose that FAULTS leaves it
    clear, so the dose after a faulted one cannot be certified either until a PRIME parks
    the head. That is fail-safe and it is the intended behaviour, and at spec Sec.3.1's
    rates it never bites a healthy sequence: the final crossing is due within the 23-step
    lag budget and the inter-dose gap is at least 50 ms.

    THE HOMED CHECK (FIX ROUND 2) -- the predicate `v_start = 0`, for free.
    IDX_TICK is set by a crossing and cleared by the NEXT COMMANDED STEP. Between doses
    there are no commanded steps. So `IDX_TICK` standing HIGH at a dose start says
    exactly "no step has been issued since the rotor was last at the index", which is
    `v_start = 0`, which is the whole of the closure's precondition. HOMED samples it on
    DOSE_ACTIVE's rising edge (the signal has been stable for at least the 50 ms
    inter-dose gap of spec Sec.3.1, so there is no sampling race) and holds it for the
    dose. Its ~RD is RUN_PERMIT, so holding PRIME or PURGE mid-dose ALSO clears it: a
    dose whose rotor was moved uncounted while it was in flight can no longer be
    certified, which round 1 could not say.

    THE TRIP COUNT IS CHOSEN, NOT ROUNDED. It has to sit ABOVE the worst-case honest
    revolution and BELOW the point where a lost revolution goes unnoticed:
      * An honest revolution is EXACTLY 200 commanded steps between consecutive index
        crossings -- the index repeats once per revolution and spec Sec.5.2 makes a
        revolution 200 steps, so there is no PPR term and no phase term in this number.
        The only spread on it is the +-1 step of reload slop above and the sub-step
        dynamic lead/lag of a loaded stepper rotor, which cannot accumulate because the
        crossings are one full revolution apart. Call it 202 with everything stacked.
      * A LOST revolution is 400 steps between crossings.
      * So the trip belongs in (202, 400). 223 sits 10% above the honest revolution and
        44% below a lost one. Both margins are in steps of a 1 kHz clock, i.e. in
        milliseconds, and neither depends on a component tolerance.
      * 223 and 96 are not independent: the single-Q3 read forces (threshold, trip) =
        (16*(8-h), 16*(16-h)) for a WD_HI preset h. h = 2 is the only value that puts
        both in range -- h = 1 gives (112, 240) and fails the closure below at N = 4;
        h = 3 gives (80, 208) and narrows the commissioning band for p to 0.40; h >= 4
        drops the trip under 200 and false-trips every healthy dose.

    ---------------------------------------------------------------------------------
    THE CLOSURE. Claim: when DOSE_PULSE falls, the rotor has turned AT LEAST the
    commanded N revolutions, for every N spec Sec.4.2 allows, at any rotor phase the box
    can be in.

    THE PREMISES, EACH NAMED, EACH WITH A TEST THAT VIOLATES IT. This list is the thing
    fix round 3 adds to the argument, and it is not decoration: rounds 1, 2 and 3 each
    shipped a closure whose premises were partly unwritten, and each time the unwritten
    one was the one that was false. A premise no test can violate is not a premise.

      P-POWERED  The rotor is under power and cannot LEAD the commanded phase; over any
                 interval it turns at most (commanded steps)/200 revolutions FORWARD.
                 This is the closure's fact (a). It is physical, not checked -- a stepper
                 trails the field by its load angle -- so the tests establish which way
                 the board fails when it is violated.
                 VIOLATED BY: `rotor_leading` (a rotor running fast) in
                 `test_p_cannot_outrun_a_leading_rotor_is_refused_not_certified`, and by
                 `Bench.turn_by_hand` in
                 `test_p_powered_a_hand_turned_shaft_is_bounded_now_rather_than_unbounded`.
                 RESULT: an early arrival lands below the 192-step floor and is REFUSED,
                 so the board under-reports rather than over-reports; and a shaft turned
                 by hand more than 4% of a revolution off the index faults the next dose
                 outright, which bounds at 4% a hole round 2 left unbounded.

      P-FORWARD  Within a dose the rotor does not reverse across the index window.
                 THIS IS THE ONE ROUND 2 ASSUMED SILENTLY. It is NOT implied by
                 P-POWERED: "cannot lead the commanded phase" says nothing about a rotor
                 that has lost sync and is ringing in place. Round 3 checked it everywhere
                 except one interval, and that interval was P-RING below.
                 FIX ROUND 4: IT IS NO LONGER A PREMISE AT ALL. The four direction
                 samplers read the sign of every quadrature transition off `A` and `B`, so
                 a rotor that reverses by one count while they are armed latches the
                 stall -- from the dose's start until the line falls, outside a park, as
                 of Task 9d Step 8f (until then from the line's rise, which is the first
                 transition itself), and since Task 9d Step 8g also between doses while
                 NEAR is set: from the moment the rotor is in the index window until
                 channel B has moved forward with Z LOW. Motion before the dose starts was
                 not seen until then; now the one motion that matters -- out of the
                 window across its lower A/B boundary, backwards -- is, however long the
                 rotor dwelt first (to within the sub-count residual, P-INDEX, which GL
                 refuses). What remains is the weaker, checkable P-FWD-CHK.
                 VIOLATED BY: `rotor_ringing` and `rotor_ratcheting` in
                 `test_p_forward_a_rotor_that_rings_about_the_index_is_not_a_dose` and
                 `test_p_forward_a_ratcheting_rotor_never_certifies_a_short_dose`, swept
                 over amplitude, half-period, forward creep, jam point, N and alignment.

      P-FWD-CHK  FIX ROUND 4 REPLACES P-RING WITH A CHECK, and the entry P-RING used to
                 occupy is kept below it because the argument in it is still true and is
                 the reason this one exists.
                 THE PREMISE NOW: a backward shaft movement of at least ONE QUADRATURE
                 COUNT, while a dose is running or the witness line is HIGH, and no park is
                 running, is seen. (The "dose is running" half is Task 9d Step 8f's; before
                 it the dose's first transition was not seen. A backward movement BEFORE the
                 dose starts was not covered at all until Task 9d Step 8g: since then one
                 while NEAR is set -- the rotor in the index window, or above it short of
                 channel B's first forward edge -- and no park is running, is seen too.)
                 That is not an assumption about the rotor -- it is a property of four
                 flip-flops sampling each channel on the other's edges, and the only thing
                 it assumes about the encoder is that A and B are in quadrature, which is
                 what makes an encoder an encoder.
                 VIOLATED BY: `rotor_backlash`, in
                 `test_the_price_of_the_direction_samplers_is_one_quadrature_count` -- a
                 rotor that delivers the whole revolution but gives ground back. RESULT:
                 a retreat of one full count is refused at every rest offset, and a
                 retreat below one count is refused only when it straddles a boundary. So
                 the premise is exact at one count and probabilistic below it, and the
                 failure direction is a dose that WAS delivered being refused -- loud,
                 recoverable with one PRIME, and the right direction.
                 AND BY: `rotor_first_edge_back` and `rotor_first_edge_twitch` (Task 9d
                 Step 8f), in
                 `test_a_dose_whose_first_edge_is_backwards_and_that_turned_nothing_is_refused`
                 and `test_the_price_of_sampling_the_first_edge_is_a_refused_first_transition_twitch`:
                 the dose's first transition, backwards. RESULT: refused, whether the dose
                 turned nothing or delivered in full.
                 AND BY: `rotor_resonant`, in
                 `test_a_rotor_that_stays_in_sync_is_never_refused_for_reversing`, which
                 is the other side: a rotor oscillating about the commanded phase does not
                 retreat at all until its peak oscillation speed exceeds the commanded
                 speed (2*pi*A/T > 4 counts/step), measured at 1.07 full motor steps of
                 amplitude at 100 Hz and 2.1 at 50 Hz (Step 9n's 675 steps/s).

      P-RING     RETIRED AT FIX ROUND 4. Kept in full because the argument is correct and
                 because it is what says why the fix had to be a DIRECTION rather than a
                 fourth threshold.
                 IT SAID: the rotor does not cross the index at a sustained rhythm of 192
                 to 223 commanded steps while turning less than a revolution between
                 crossings -- and that this could not be checked. The unconditional half
                 is still true and still load-bearing: the gap between two consecutive
                 HONOURED crossings is at least 192 and at most 223 commanded steps for
                 every trajectory whatsoever, a property of the counter and two gates. The
                 conditional half was the hole: legal gaps are CONSISTENT with K
                 revolutions, they do not imply them, and the set of trajectories that
                 produce legal gaps while turning nothing is exactly the set that crosses
                 the index every 192-223 commanded steps -- which is also an honest
                 revolution's own tolerance, so NO INDEX-TIMING TEST AT ANY THRESHOLD CAN
                 SEPARATE THEM. That remains true. Round 4 does not separate them by
                 timing. It refuses the ring because the rotor went BACKWARDS, which every
                 ring does once per cycle and no revolution does at all.
                 WHY THAT IS A COMPLETE ANSWER AND NOT A FOURTH APPROXIMATION: the index
                 window is one quadrature count wide, so both its edges ARE count
                 boundaries (P-INDEX, which the sub-count residual, 1e, is the violation
                 of). A trajectory that never crosses a count boundary produces no
                 index edge and certifies nothing; one that produces repeated index edges
                 crosses a count boundary backwards once per cycle; and the four samplers
                 see every count boundary crossed during the dose (every one but the dose's
                 first transition until Task 9d Step 8f). No rate, no amplitude, no
                 threshold. What it did not reach, until Task 9d Step 8g's NEAR, was a
                 rotor already behind the window when the dose starts; NEAR arms the
                 samplers for the crossing that would put it there.
                 MEASURED: 1152 ring configurations -- PRIME and PURGE x 8 rest offsets x
                 amplitudes from 0.2 to 64 quadrature counts x half-periods from 96 to 240
                 commanded steps -- and ZERO certified. The round-3 circuit is blind in 38
                 of 200 of the same grid.
                 WHAT WAS LEFT, AND IT WAS A RACE RATHER THAN A BAND: a ring confined
                 inside two adjacent counts straddling the index edge makes its FIRST
                 backward boundary crossing the same event as the crossing that certifies,
                 so the trip and the reset race. ROUND 4 SAID THE MODEL RESOLVED IT IN
                 FAVOUR OF THE TRIP. It does not resolve it at all, and with real gate
                 delays the RESET WINS -- see C5 in the fix-round-5 block. FIX ROUND 5
                 CLOSES IT by moving the reset's freshness term through a two-stage
                 synchroniser clocked by `WD_CLK`, so the blocking term settles a full
                 step-clock period before the enabling term can rise. CHECKED in
                 tests/test_timed_model.py under six per-device delay models, of which
                 five carry evidence: under uniform12 without the pulse-width filter the
                 placed board refuses a healthy dose too (Task 9d Step 8e).


      P-EXACT    A stalled rotor is not necessarily a STILL rotor. Round 2's model set the
                 advance to zero at a stall, which made the two the same thing and hid the
                 whole of C3.
                 VIOLATED BY: `test_p_exact_any_residual_motion_at_a_stall_is_still_a_stall`,
                 from a third of one quadrature count to four full motor steps.

      P-UNIFORM  Nothing in this argument needs the rotor to turn at a constant rate --
                 but the 192-step floor is a statement about the GAP between crossings,
                 and that gap is 200 plus the change in the rotor's lag across that
                 revolution. So the premise that IS needed is the weaker "the lag does not
                 swing by more than the floor's margin within one revolution".
                 VIOLATED BY: `rotor_bursty` (rate varies, delivery exact) and
                 `rotor_lagging` (lag swings by a chosen amount) in
                 `test_p_uniform_a_rotor_that_moves_in_bursts_still_completes` and
                 `test_the_floors_margin_against_a_lag_swing_is_seven_commanded_steps`.
                 RESULT: the margin is SEVEN commanded steps, measured -- one tighter than
                 the nominal 8 because of the +-1 step of reload slop below. Beyond it the
                 board faults, and faulting is right: a lag that collapses by more than 7
                 commanded steps in one revolution is more than 12 degrees of shaft, three
                 times the pull-out angle of a 1.8-degree hybrid, so the rotor did not
                 stay in sync.

      P-INDEX    One index pulse per revolution, one quadrature count wide, and a crossing
                 means the shaft is at the index to within that count. Manufacturer's
                 datasheet, quoted above (the AMT11's I = T/4, "the state width for A & B
                 lines"). SINCE TASK 9d STEP 8g IT IS ALSO A STATEMENT ABOUT POSITION, AT
                 BOTH ENDS OF THE WINDOW: Z's lower edge and Z's upper edge each coincide
                 with an A/B count boundary. (g) has always used it so ("that edge IS a
                 count boundary"), and closure step (c) uses it for its residual.
                 THE SUB-COUNT RESIDUAL, EVERY BOARD's BEFORE GL (Step 9n Part 1b closes
                 it; see the end of this entry). If either Z edge sits a
                 fraction of a count off its A/B boundary, the rotor can come to rest
                 BESIDE a Z edge with Z LOW and no A/B boundary between it and Z: INSIDE
                 the window's A/B count -- in the LOWER GAP (Z's lower edge inside the
                 count) or the UPPER GAP (Z's upper edge inside it) -- or, with the lower
                 edge below its boundary, in the LOWER OVERLAP, or, with the upper edge
                 ABOVE its boundary (hi > 0), in the UPPER OVERLAP: the band (1 + hi, 2),
                 in the count above the window, which holds Z's upper edge (ruling R-L47,
                 from the Gd design pass's review). A stalled dose that then creeps a
                 fraction of a count into Z -- FORWARD at the lower edge, BACKWARD at the
                 upper edge -- at v >= 192 was honoured and CERTIFIED having turned under
                 one count. FOUR ROUTES LEAVE THE ROTOR THERE, and no count boundary is
                 crossed by the creep on any of them. Three pass through Z (NB placement
                 review 1, I2), and arrive with NEAR still set:
                   * A SETTLE between doses, from a rest in Z across the Z edge.
                   * THE PRIME PARK ALONE. The park stops on the step in which the rotor
                     reaches the window, and that step can end in the UPPER gap: Z has
                     fallen, no A/B edge yet. Nothing else is needed -- the session's own
                     PRIME, and a stalled rotor that sags back a fraction of a count.
                   * A PURGE's PARK ALONE. Its reverse park can end in the LOWER gap, and a
                     stalled rotor that creeps forward a fraction of a count re-enters Z.
                 The fourth arrives FROM ABOVE, WITH NEAR CLEAR (found by the Gd design
                 pass's hunt, seed 71746; ruling R-L47 records it):
                   * THE APPROACH FROM ABOVE. A stop -- the PRIME park's or any dose's;
                     both leave the rotor at the same rest offset modulo one step -- leaves
                     it past channel B's first forward edge after Z fell, so NEAR is clear
                     and locked clear. Between doses the rotor moves back, unarmed by
                     design (NEAR clear, no dose), crossing A/B boundaries but not entering
                     Z, and comes to rest beside Z's upper edge: in the upper gap (hi < 0)
                     or the upper overlap (hi > 0). A stalled dose whose rotor then sags
                     back into Z by under a count was honoured on every board before GL
                     (GL refuses it). It is closure step c4's
                     exception: a re-entry from above DURING the dose, not between doses.
                     Wherever it forms, NB and the board Step 8g started from certify it:
                     measured at Z's upper edge 0.125 count late and early, rotor lags 0
                     and 16, after the PRIME park and after a dose, zero-delay and typ, and
                     pinned zero-delay
                     (`test_the_approach_from_above_is_refused_by_gl_and_certified_without_it`).
                     It forms after every stop, at every rotor lag measured (0-24
                     sub-ticks; the park routes form at 0-3 only). ITS SIZE IS ONE
                     REVOLUTION, 50 uL, PER EVENT, at every N: at N = 1 a dose that turned
                     nothing is certified; at N = 2-4, N - 1 revolutions are certified as
                     N. It is an ASSEMBLY property -- hi, the rest offset and how the head
                     stops decide whether a unit lands in the band after a stop, and one
                     that does so lands there after every stop -- and it is UNMEASURED ON
                     HARDWARE: nothing here models or has measured a backward move between
                     doses. Spec Sec.12's extended stop-ring capture and its drive-off
                     back-drive capture are what measure it.
                 The upper overlap is reached through Z as well: `sub_count_settle(...,
                 "upper", +0.125 or +0.25)` settles forward across the window's upper A/B
                 boundary while Z is still HIGH (NEAR stays set) and is certified on NB
                 and on the board Step 8g started from
                 (`test_the_upper_overlap_settle_is_refused_by_gl_and_certified_without_it`).
                 Measured at rotor lags of 0-7 sub-ticks (typ, 200 PPR; 0-3 at 400 PPR):
                 both parks leave the rotor in their gap at one or two
                 rests per alignment of 22 (the PRIME at on 0.875 and 0.9, before 3.875 and
                 3.9, with the upper edge 0.125 or 0.25 count early; a PURGE tap at
                 on 0.0 and before 3.0, on the window's lower A/B
                 boundary, with the lower edge anywhere from 0.02 to 0.25 count late),
                 and every board certifies the
                 creep. At lags of 8 and 16 sub-ticks neither park leaves it
                 there -- the park issues one more step. A real rotor lags by 3-29
                 sub-ticks (P-PRIME-AFTER-PURGE, below), so lags 3-7 are in range. No sampler
                 can see it, because no count boundary is crossed: the board Step 8g started from (its real netlist,
                 a4ce7c0), B, W' and NB certify the same park and settle runs. Its size is set by how far
                 each Z edge sits from its boundary, which only the bench can measure
                 (spec Sec.12's slow-turn capture, at both edges, both ways).
                 P-PRIME-AFTER-PURGE covers the PURGE route only (its RESULT, below); the
                 PRIME route, the settle route and the approach from above were open on
                 every board before GL wherever an edge is off. GL CLOSES ALL FOUR (Step 9n
                 Part 1b): at each route's Z rise no forward B edge of each polarity has
                 followed the rotor's last time in Z, so L is set and the v >= 192 term is
                 withheld; refused in simulation at every formed point, the same board
                 without GL certifying each (spec Sec.6.1).
                 G CLOSES THE THROUGH-Z ROUTES ONLY. G makes a Z rise while NEAR is still
                 set -- no forward progress since Z fell -- an UNHONOURED crossing. NEAR is
                 still set on the three through-Z routes when the creep raises Z, so G
                 closes those three (fix round 1 simulated it: see the placement comment at
                 NEAR); on the approach from above NEAR is clear, and no NEAR-gated form
                 closes it. One 2-input gate and one inverter on IDX_HONOUR's path; no
                 2-input gate is spare, so G is a second package (47). Bare G (Gd) relies
                 on a hold race no published figure bounds (the Gd design pass: about 60 ns
                 after IDX_TICK's clock, against TI SN74HC74's th = 0 or Nexperia's 3 ns
                 plus up to 392 ns of in-spec threshold skew); GdRC delays NEAR into its
                 gate by an RC and a spare Schmitt (>= 984 ns).
                 G STAYS UNPLACED; GL IS PLACED (Step 9n Part 1b, the owner's ruling of
                 2026-12-13; R-L47 and R-L50 had kept it in reserve). GL gates the same
                 v >= 192 term on a latch L (U203) instead of NEAR: L is set while Z is HIGH
                 and by any backward B edge, and cleared by forward B edges with Z LOW --
                 NB's own two stages WITHOUT the lock -- seen through an RC (R212 10k, C207
                 1 nF C0G) and U7's spare Schmitt. To enter Z from above the rotor must
                 re-cross, backwards, the B boundary whose forward edge last cleared L, so L
                 is set at every Z rise from above, by position, at any hi, dwell or lag:
                 GL closes the through-Z routes AND the approach from above. See GL's own
                 note by U203.
                 THE WIDTH appears in no CERTIFY statement, since only Z's rising edge
                 clocks IDX_TICK and NEAR is set by any Z-HIGH time. It does appear in
                 NB's COST: with Z wider than one count, channel B's first forward edge
                 after Z falls is further on, so NEAR's reach, and its band of refused
                 rests, grows at every index A/B state (the NB review, M2). Spec Sec.12's
                 capture records the width.
                 VIOLATED BY: `test_p_index_a_wider_index_window_changes_nothing`, which
                 runs the whole thing at index windows up to EIGHT quadrature counts --
                 2 degrees at 400 PPR, wider than a full motor step -- and requires both
                 a healthy dose and a stalled one to behave exactly as at one count. And,
                 in position, by the index-edge offset axis (`Bench(index_edges=...)`):
                 `test_the_sub_count_residual_is_refused_by_gl_and_certified_without_it`
                 (the settle route: lower gap, lower overlap and upper gap, forward and
                 backward creeps -- REFUSED by the placed board, GL, and CERTIFIED alike on
                 it without GL and on the real pre-8g netlist; REFUSED by STALL on every
                 board where the offset is small enough that the settle crosses an A/B
                 boundary), the upper overlap's settle and the approach from above (R-L47;
                 refused by GL, certified without it), the two park routes in
                 tests/test_timed_model.py section 12
                 (`test_the_sub_count_residual_reached_by_a_park_is_refused_by_gl`
                 and the review's hunt cases,
                 `test_the_reviews_hunt_reaches_the_residual_by_a_purge_park_and_gl_refuses_it`:
                 REFUSED by GL and CERTIFIED without it at lags 0-7, absent at 8, 9 and 16),
                 and
                 `test_family_b_is_refused_at_every_index_edge_offset` and the two-stage
                 dwell (`test_a_rotor_that_dwells_in_the_lower_gap_then_leaves_backwards_is_refused`):
                 REFUSED at every offset.

      P-GEOMETRY 200 commanded steps is one revolution (spec Sec.5.2), and spec Sec.4.2's
                 preset is a whole number of them -- a SUPERVISOR check that nothing on
                 this sheet enforces.
                 VIOLATED BY:
                 `test_p_geometry_a_preset_that_is_not_a_whole_revolution_never_over_reports`.
                 RESULT: a preset under one revolution is never certified, and one above
                 it is certified only having turned at least floor(steps/200) whole
                 revolutions. The failure direction is OVER-delivery reported as a whole
                 number of doses, never under.

      P-PRIME-AFTER-PURGE  A PRIME always follows a PURGE before the next dose that is
                 meant to count. A PROCEDURE, not a property of this sheet (Jake's
                 decision, Task 9d Step 8g, 2026-11-06): nothing here enforces it, exactly
                 as nothing here enforces P-GEOMETRY's whole revolutions.
                 WHY IT IS NEEDED. The step translator is a '191 synchronous up/down
                 counter (gen_juicer_drive.py): it samples DIR at the STEP edge and its
                 outputs change only there. A PURGE's index park clears PARK on the
                 crossing that reaches the window, partway through a step the translator
                 has already begun in REVERSE, so the rotor finishes that step backwards.
                 It comes to rest in the window only when the rest offset puts the step's
                 end there (one offset in eight); otherwise 1 to 7 quadrature counts BEHIND
                 it. The park's crossing was honoured (IDX_HONOUR is HIGH while PARK_N is
                 LOW), so IDX_TICK stands and the next dose reads HOMED true with the rotor
                 behind the index -- step (c)'s p < 0, by the board's own operation. Since
                 Task 9d Step 8g NEAR is set at that same crossing (Z is HIGH), so the
                 backward exit latches STALL, and what the premise buys there is only that
                 the next dose is not refused. AT SUB-COUNT SIZE IT IS STILL LOAD-BEARING IN
                 THE CERTIFY DIRECTION (NB placement review 1, I2): the RESULT's family-c
                 bullet says where, and what it does not cover.
                 VIOLATED BY:
                 `test_p_prime_after_purge_a_healthy_dose_straight_after_a_purge_is_refused`
                 (a healthy dose straight after a PURGE), and by family c,
                 `test_a_dose_after_a_purge_that_creeps_into_the_window_late_is_refused`
                 and its timed twin in tests/test_timed_model.py section 9, and by the
                 PURGE experiment across lag,
                 `test_a_purge_whose_hold_passes_the_index_ends_without_its_park`.
                 RESULT, REFUSE-ONLY SINCE TASK 9d STEP 8g's FIX:
                   * a HEALTHY dose straight after a PURGE is REFUSED wherever STALL is left
                     latched by it. A PURGE whose park runs latches STALL at its own last
                     step wherever it leaves the rotor behind the window: the park's
                     crossing clears PARK and sets NEAR (Z is HIGH), so the samplers are
                     armed as PARK_N rises, and the rest of that reverse step carries the
                     rotor out of the window's lower edge backwards. (Before the fix the same
                     offsets were refused by the 223 trip instead: the window entry fell in
                     the dose's first step, where IDX_ACK_N holds IDX_TICK clear, and the
                     rotor stopped those counts short a revolution later.) A PURGE that ends
                     without its park (next bullet) leaves STALL latched anyway. Pinned for a
                     5-step tap after the session's PRIME: under the zero-delay model,
                     refused at every rest offset but the one per alignment whose park ends
                     in the window (on 0.5, before 3.5); under typ, max+tw and uniform12+tw,
                     at every rest offset but two per alignment (on 0.0 and 0.5, before 3.0
                     and 3.5). From a rest in the window the tap's first reverse step races
                     PARK's set; a zero-delay settle decides that race one way and every
                     timed model the other, so the tap's park runs and ends in the window
                     (NB placement review 1, M6;
                     `test_p_prime_after_purge_under_the_timed_models`). Fail-safe, loud,
                     and the PRIME the premise requires clears the stall; with the premise
                     kept it costs nothing.
                   * NB'S PANEL CHANGE: A PURGE WHOSE HOLD CARRIES THE ROTOR BACK THROUGH THE
                     INDEX WINDOW USUALLY ENDS WITHOUT ITS PARK -- STALL latched, the head
                     stopped where the button was let go (a median of about 300 counts from
                     the index, at most about half a revolution). The honoured crossing
                     while the button holds PARK set puts PARK in its both-LOW row, so
                     PARK_N reads HIGH; NEAR, set by Z, arms the samplers; the hold's own
                     reverse out of the window latches STALL in ITS both-LOW row (the button
                     holds RUN_PERMIT LOW), which keeps PARK_R_N LOW after IDX_ACK has
                     cleared IDX_TICK -- a loop that lasts until release, when STALL sets and
                     clears PARK. On W' it ended when the hold expired; NEAR has no time
                     term. MEASURED from a PRIMEd box (the NB review, I2; re-measured on the
                     placed board), typ: holds of at least a revolution end without their
                     park at 69% / 82% / 88% of runs at rotor lags 0 / 8 / 16 sub-ticks, and
                     taps of 5 or 50 steps at 0% / 40% / 80% -- on a lagging rotor (a real
                     one lags by 3-29 sub-ticks), most PURGEs, taps included. STALL after a
                     PURGE, family c refused and the PRIME's recovery are unchanged: 0 of
                     450 family-c creeps certified straight after a PURGE, and the PRIME this
                     premise requires recovered 960 of 960. What changes is only that the
                     head is not walked back to the index. And at power-up: with NEAR seeded
                     SET (a 74HC74 powers up indeterminate), STALL latches AT POWER-ON, and a
                     PURGE as the very first action does not clear it; the PRIME a session
                     starts with does (its forward motion clears NEAR).
                   * a rotor that sits still after the PURGE and creeps those counts in
                     late (family c) is REFUSED, for the same reason: STALL latched at the
                     PURGE. Until the fix it was CERTIFIED, one revolution short at every N,
                     and this premise was load-bearing in the certify direction. At
                     WHOLE-COUNT size it is not any more; there it is what makes the
                     refusals above free.
                     BUT AT SUB-COUNT SIZE IT STILL IS (NB placement review 1, I2). With Z's
                     lower edge inside the window's A/B count, a PURGE's park can end in the
                     LOWER GAP -- in the window's count, Z LOW, NEAR set, STALL clear, HOMED
                     true -- and a stalled rotor that creeps a fraction of a count forward
                     into Z was CERTIFIED having turned under one count, on every board before
                     GL (GL refuses it): the PURGE route of P-INDEX's residual (on 0.0 and before 3.0 at lags 0-7, typ;
                     the review's hunt found 19 such runs in 3 000, and the board Step 8g
                     started from certified all 19). The PRIME this premise requires carries
                     the rotor forward through Z and ends its park in or past the window, so
                     after it the same creep is refused (pinned at every formed point). WHAT
                     THE PREMISE DOES NOT COVER: the PRIME's own park can end in the UPPER gap,
                     a settle can follow any stop, and the rotor can come back from above
                     after any stop with NEAR clear -- the residual's other three routes
                     (P-INDEX), open on every board before GL wherever a Z edge is off. G
                     would have closed the through-Z routes only; GL, placed at Step 9n
                     Part 1b, closes all of them.
                   * measured alongside, and older than Step 8g: a PURGE pressed DURING a
                     dose whose hold carries the rotor back through the window aborts its
                     own park (PARK's both-LOW row -- PANEL_CLEAR and an honoured IDX_TICK
                     together -- drives PARK_N HIGH and arms the samplers on the purge's own
                     reverse), leaving STALL set; the PRIME this premise requires recovers
                     it. `test_a_mid_dose_purge_held_back_through_the_index_window_aborts_its_own_park`.
                     Not rare on a rotor that lags: a press at a revolution boundary (within
                     the hold's distance after an honoured crossing) reaches it at most lags
                     of the rotor behind its commanded phase (Step 8g review 1, lags 0-31
                     sub-ticks; lags of 1-4 at rest 0.0, and 0-2 and 31 at 0.5, still ran
                     the park), and a real rotor lags by its load angle.

    THE ARGUMENT. Facts used: (a) = P-POWERED; (b) = P-INDEX; (c) THE ROTOR STARTS THE
    DOSE AT THE INDEX OR JUST PAST IT: 0 <= p < one commanded step (two on a rotor that lags
    its step) -- p >= 0 from NEAR, and the upper bound from (a) and the park, which
    ends on the step in which the rotor reaches the window and so leaves it up to that step
    past the window's start. [Step 8g fix review 1, M1: this read "p = 0, to within the one
    count the window spans", and the park does not stop on the window's count. What that
    costs is entry 1d of WHAT THIS DOES NOT CERTIFY below.] TASK 9d STEP 8f CORRECTED THIS STEP AND STEP 8g CLOSES
    IT. It read "HOMED requires v_start = 0, so by (a) p is 0", and (a) -- the rotor cannot
    LEAD the commanded phase -- bounds p from above only; nothing on the board established
    p >= 0, and a rotor that settled back between doses, or that a PURGE's last step left
    behind the window, was certified one revolution short. Since Step 8g -- placed as W'
    (Jake's decision 2026-11-07), and as NB on the same parts since ruling R-L43:
      c1. HOMED requires v_start = 0: IDX_TICK was set by an honoured crossing and nothing
          has cleared it since. At that crossing the rotor was entering the index window.
      c2. NEAR (U49) is SET while ENCODER_Z is HIGH, and is cleared only by a FORWARD
          transition of channel B taken while Z is LOW: a backward B edge loads 1, an edge
          while Z is HIGH is ignored (TI SCLS094F Table 8-1: PRE L -> CLK X), and time never
          clears it. While NEAR and PARK_N are both HIGH the samplers are armed. (A held
          button holds PARK_N LOW, with PARK's both-LOW row -- see P-PRIME-AFTER-PURGE --
          as the exception, which arms more.)
      c3. A rotor that was in the window can get behind it only by crossing the window's
          lower A/B boundary backwards. Between leaving Z and that crossing it makes no A/B
          transition -- it is still inside the window's count -- and if Z's lower edge lies
          below that boundary the crossing happens while Z is still HIGH. So no forward B
          edge with Z LOW can have cleared NEAR, however long the rotor dwells and wherever
          Z's edge lies; the crossing is sampled and latches STALL, which blocks the fall.
          If the crossing is a B edge it loads 1 into NEAR, so it races nothing; if it is an
          A edge NEAR is not clocked at all.
      c4. A rotor that left the window forwards and comes back must re-enter it from
          above. A rotor that re-enters from above BETWEEN DOSES makes a Z rising edge with
          v < 192 and IDX_HONOUR LOW, so it clears IDX_TICK and HOMED reads false. A
          SUB-COUNT re-entry DURING THE DOSE is the residual (c5): from a rest beside Z's
          upper edge, in the count that holds it, a stalled dose's sag back into Z crosses
          no A/B boundary and raises Z at v >= 192; on every board before GL it was
          honoured. GL refuses it: L was set when the rotor was last in Z and nothing has
          cleared it. [Ruling R-L47, from
          the Gd design pass's review: this step read "comes back must re-enter it from
          above. That is a Z rising edge with v < 192", which is true only between doses.]
      c5. So if the line falls, p >= 0, to within the sub-count residual (P-INDEX: a rest
          beside a Z edge with Z LOW and no A/B boundary between it and Z -- inside the
          window's A/B count, or in the UPPER OVERLAP above it when Z's upper edge is late
          -- left there by a park (a PRIME's into an upper gap, a PURGE's into a lower
          gap), by a settle, or by an APPROACH FROM ABOVE with NEAR clear (c4), and a
          sub-count creep into Z in either direction at v >= 192; no sampler can see it,
          on any board). WITH GL (Step 9n Part 1b) THAT CREEP IS NOT HONOURED: the rotor
          reached Z again without a forward B edge of each polarity since it was last in Z,
          so L is set at the Z rise and IDX_HONOUR = PARK OR (v >= 192 AND NOT L_D) is
          LOW. GL's own premises are quadrature and its RC: L_D must not follow L before
          U33 has latched its D on a healthy crossing (>= 12.4 us from a settled node
          against a 19 ns skew-plus-hold envelope; spec Sec.6.1).
          With (a) -- the rotor cannot lead the commanded phase, and nothing has
          been commanded since the honoured crossing but the rest of the step in progress
          at it -- p is under that one step (two on a rotor that lags, whose park issues
          one more step after the crossing).
    Its premises are P-POWERED, quadrature, and P-INDEX for the residual only. There is NO
    STEP_CLK premise and NO timing margin in it: W' needed STEP_CLK to run between doses
    and tolerated one STEP_CLK period of Z-to-A/B skew in TIME but none in POSITION -- a
    rotor resting in the gap between Z's lower edge and the A/B boundary for longer than
    the hold crossed it unarmed (Step 8g fix review 1, I2). NEAR is held by position. Its
    rule exposure is the C1 amendment (TRAP 1 above). The arming is a logical superset of
    the board Step 8g started from (DOSE_PULSE OR DOSE_ACTIVE OR NEAR), so it can only add
    refusals -- though not at every instant: the DOSE_ACTIVE arm runs through two more
    gates (23 ns typ, 53 ns max), which is welfare-neutral (fix review 1, M2).
    P-PRIME-AFTER-PURGE is load-bearing here only for the sub-count residual's PURGE
    route (P-INDEX, and its RESULT);
    (d) the fall requires v < 96 at the last commanded step, i.e. an
    honoured crossing within the last 96 steps; (e) no gap between consecutive HONOURED
    crossings exceeded 223 steps, or the latch would be set and the fall blocked; and, new
    at fix round 3, (f) no gap between honoured crossings was SHORTER than 192 steps,
    because a crossing below that floor is not honoured -- and, if it lands in
    32 <= v < 192 during a dose, latches the stall instead of being quietly dropped.
    Let K be the number of honoured crossings during the dose. The dose spans 200N steps;
    v started at 0 and ended under 96; each honoured crossing resets v; so
    200N = (sum of K gaps) + v_end, with every gap in [192, 223]:
        v_end >= 200N - 223K   and   v_end <= 200N - 192K.
    If K <= N-1 then v_end >= 200N - 223(N-1) = 223 - 23N, and for the fall we need
    v_end < 96:
        N = 1:  v_end >= 200   (no crossing at all)   -- blocked
        N = 2:  v_end >= 177                          -- blocked
        N = 3:  v_end >= 154                          -- blocked
        N = 4:  v_end >= 131                          -- blocked
        N = 5:  v_end >= 108                          -- blocked
        N = 6:  v_end >=  80                          -- NOT blocked
    So K >= N for every N <= 5. And K <= N now comes from (f) rather than from (a): with
    every gap at least 192, K gaps cost at least 192K steps, and 192(N+1) > 200N for every
    N <= 23, so a dose of 200N steps cannot contain N+1 honoured crossings. K = N exactly.
    With p = 0 from (c) and (b), K honoured crossings that are each at least 192 commanded
    steps apart mean the rotor passed the index K times having, between each consecutive
    pair, been unable to reach it any sooner than a real revolution would allow.
    UNDER-DELIVERY BOUND: 0% at N = 1, 2, 3 and 4 -- the whole range Sec.4.2 permits --
    with one whole revolution of margin beyond it. The bound is stated with its own
    expiry: at N >= 6 this argument does not close, and if anyone ever widens Sec.4.2's
    1-4 they must revisit this paragraph, not just the DIP table.
    STEP (f) IS THE ONE ROUND 2 DID NOT HAVE, and step (c) is the one round 1 did not
    have. Round 2 derived K <= N from fact (a) applied to CROSSINGS, which is invalid:
    (a) bounds net rotation and crossings are not monotone in it. The floor is what makes
    K <= N true about the thing K actually counts.
    THE CONVERSE IS WHAT FIX ROUND 4 ADDS, and it is the step every previous round was
    missing. Steps (a)-(f) prove that K = N honoured crossings at legal spacings are
    CONSISTENT with N revolutions. They do not prove that only N revolutions produce them,
    and round 3's blind band was exactly the set of rotor behaviours that produce them
    without turning. Fix round 4 supplies (g): NO BACKWARD QUADRATURE TRANSITION HAPPENED
    while the samplers were armed -- from DOSE_ACTIVE's rise until the line fell, outside a
    park (Task 9d Step 8f; until then from the line's rise, which left the first
    transition out), and since Task 9d Step 8g also between doses while NEAR was set --
    because one would have latched
    the stall and blocked the fall. With (g), the shaft's quadrature position is monotone
    non-decreasing across the whole dose to within one count -- so the K crossings are K
    DISTINCT passes of the index in the forward direction, and with p = 0 from (c) the
    rotor turned at least K - 1/(4R) revolutions. K = N, so the under-delivery bound is 0% and it no longer
    depends on the rotor's trajectory at all, only on the encoder being in quadrature.
    WHAT (g) DOES NOT COVER, both stated rather than left to be found:
      * A REVERSAL SMALLER THAN ONE QUADRATURE COUNT. A ring confined inside a single count
        cannot cross the index window's edge -- that edge IS a count boundary (P-INDEX,
        which the sub-count residual, 1e, is the violation of) -- so it produces no index
        edge and can certify nothing. What round 4 left behind here was
        therefore not a band but a RACE, in the one case where the first backward boundary
        crossing of the whole dose is also the crossing that certifies. FIX ROUND 5 CLOSES
        THAT RACE -- the reset lost it, not the trip -- and spec Sec.12's scope row becomes
        a confirmation of a closed property rather than a check on an open assumption.
      * THE DOSE'S FIRST QUADRATURE TRANSITION -- AND THIS ENTRY WAS WRONG; TASK 9d STEP 8f
        CORRECTS IT AND CLOSES WHAT IT MISSED. It read: "the samplers are armed one
        transition late and the first one is invisible to them. It cannot by itself certify
        anything: a crossing at v ~ 0 is below the 192-step floor AND below the 32-step
        arming threshold, so it is neither honoured nor a fault, and every reversal after
        it is armed. One transition, at the one moment the rotor is provably at the index."
        The first half was true and the conclusion was not. The unseen transition makes no
        honoured edge itself, but if it is a count BACKWARDS out of the window it leaves
        the rotor BEHIND the index, and its next arrival there is a fresh forward Z edge:
        late enough (v in [192, 223)) and it is honoured as a revolution. Measured: certified
        having turned nothing, under every delay model, at both alignments wherever the
        rest is in the window; at N = 2-4 one revolution short. The samplers now arm from
        DOSE_ACTIVE, so the first transition is sampled and that dose is refused.
        WHAT WAS STILL NOT COVERED, AND IT WAS THE GENERAL FORM: (g) was about motion
        during the dose, and the closure's step (c) bounded p from above only. A rotor that
        got behind the window BEFORE the dose -- a settle between doses, or a PURGE's last
        step -- needed no backward transition during the dose. TASK 9d STEP 8g CLOSES IT
        with NEAR: the samplers are armed between doses as well, from the moment the rotor
        is in the window until channel B moves forward with Z LOW, so the crossing out of
        the window's lower A/B boundary is sampled wherever and whenever it happens. See
        step (c), and P-INDEX for the sub-count residual no sampler can see -- reached by a
        settle or by a park alone.

    WHAT SLIP THIS TOLERATES, IN NUMBERS RATHER THAN ADJECTIVES, because "zero slip
    tolerance" and "23 steps of room between 200 and 223" are both true and sound like
    they cannot be:
      * PER REVOLUTION the gap between consecutive crossings may be anything from 200 to
        223 commanded steps: **23 steps, 11.5% of a revolution, 41.4 deg of shaft, 23 ms
        at 1 kHz.** That is a LAG budget. A stepper's rotor trails the commanded phase by
        its load angle, and the gap between two crossings is 200 + (the growth in lag
        across that revolution).
      * ACROSS A 4-REVOLUTION DOSE the lag may therefore grow by up to 23 steps in every
        one of the four revolutions -- 92 steps, 0.46 revolutions, 166 deg -- without the
        stall latch tripping. And the dose still COMPLETES, because the step train stops
        at the last commanded step and v freezes: the rotor settles its lag out, crosses
        the index during the tail, reloads the counter and the pulse falls LATE. The
        completion test does not require the rotor to be on time. It requires it to
        ARRIVE.
      * WHAT IS TOLERATED AT ZERO is PERMANENT LOST MOTION. A rotor that loses ground and
        does not get it back never reaches the Nth crossing, v_end stays >= 96, the pulse
        never falls. That is not a separate strictness from "0% under-delivery": lost
        motion IS under-delivery -- one lost full step is 1.8 deg of shaft, 0.5% of a
        one-revolution dose -- and a witness that absorbed it would be certifying a short
        dose by exactly the amount it absorbed. The two statements are the same statement.
      * WHY THAT IS THE RIGHT SHAPE FOR AN UNMEASURED TORQUE MARGIN (spec Sec.5.1 adopts
        the head at 79% average current with ~21% derate at worst-case charge and NO
        measured load torque; Task 16 owes that measurement). A stepper does not degrade
        gracefully into "0.2% step loss" -- that is a belt or a DC-motor failure mode. It
        either holds sync, in which case the lag stays inside the pull-out angle (two full
        steps for a 1.8 deg hybrid, an EIGHTH of the 23-step budget above) and every dose
        completes, possibly late; or it pulls out, in which case it slips a whole
        electrical cycle -- four full steps, 7.2 deg, 2% of a revolution -- and the dose
        really is short and MUST fault. There is no regime in which this witness cries
        wolf on a head that delivered. The bench number Task 16 should actually take is
        not "does it lose steps" but "how much does the lag GROW within one revolution at
        worst-case charge", against a budget of 23 ms.
      * THE KNEE, if someone later wants more lag budget anyway. The closure needs
        T_fresh <= 200N - T_trip(N-1) for every N in 1..4, worst at N = 4:
        T_fresh <= 800 - 3*T_trip. At T_trip = 223 that allows T_fresh up to 131 and we
        use 96. T_trip = 240 forces T_fresh <= 80; T_trip = 256 forces T_fresh <= 32;
        **T_trip = 266 (33% lag budget) forces T_fresh <= 2, and past it no threshold
        pair keeps 0% under-delivery at N = 4 at all.** Getting there also means giving up
        the single-Q3 read, which pins (T_fresh, T_trip) = (16(8-h), 16(16-h)) and makes
        223 the largest trip that closes -- so more budget costs decode gates AND eats the
        margin that lets a late crossing land. 23 ms is already two orders of magnitude
        past a stepper's settling; the knee is recorded so the trade is visible, not
        because this build should move toward it.

    ---------------------------------------------------------------------------------
    READ AS THREE CLAIMS:
      RISE -- "the rotor moved." ENC_REF captures the quadrature parity at the instant
      DOSE_ACTIVE goes HIGH (the rotor is stationary then, so there is no sampling race),
      ENC_DIFF is 0 immediately after that capture by construction, and its first RISING
      edge is the first quadrature transition of this dose. MOVED latches it; MOVED_N
      sets the DOSE_PULSE flip-flop. Latency is one quadrature count (Trap 2). If no
      transition ever comes, IDX_FRESH forces it at v = 96 instead.
      FALL -- "this dose STARTED at the index AND every commanded step was issued AND an
      HONOURED crossing happened within the last 96 step-clock periods AND no stall is
      latched." Fix round 3 changes two words in that sentence and both are load-bearing:
      HONOURED (a crossing fewer than 192 steps after the last one is not one, and one in
      [96, 192) during a dose latches the stall instead), and STEP-CLOCK PERIODS rather
      than commanded steps (the counter keeps running while the line is HIGH, so the wait
      for a late crossing is bounded at 223 rather than unbounded). All four terms are
      LEVELS ANDed in one NAND4 (the HOMED term is really HOMED OR PARK, which
      matters only between doses -- see the placement comment on that gate), so the falling edge does not depend on the ORDER
      in which the last step and the final index crossing arrive. That matters: those two
      events land within one index width of each other on a healthy dose, and any circuit
      that had to decide which came first would race on every successful delivery.
      FIX ROUND 5 ADDS THE CLAUSE THAT WAS MISSING FROM THAT SENTENCE. "All four terms are
      levels" says the fall does not depend on the order of the LAST STEP and the FINAL
      CROSSING, and it never did. It says nothing about two terms driven from THE SAME
      encoder edge by paths of different depth, which is what a backward entry into the
      index window produces -- and there the levels arrive 26 ns apart and the NAND4 emits
      a glitch. The freshness term is now `IDX_FRESH_SYNC`, two flip-flops downstream in
      the step clock's own domain, so the two terms are a millisecond apart instead of
      26 ns and the sentence is true of every pair of terms rather than of most of them.
      HOLD -- "something is wrong." IDX_FRESH_SYNC LOW (no recent crossing), STALL_N LOW (223
      steps without one), or HOMED LOW (the dose did not begin at the index, so nothing
      this stage can measure bounds how far the rotor actually turned); any one blocks the
      reset unconditionally, and IDX_FRESH also forces the line HIGH in the first place.

    BOTH ASYNCHRONOUS INPUTS OF TWO FLIP-FLOPS ARE MOMENTARILY ASSERTED ON EVERY DOSE.
    Raised by the fix-round-1 review and confirmed here; it is safe, and it is on the
    Task 16 bench list (spec Sec.12) rather than left unremarked.
      * DOSE_PULSE, at the fall: MOVED_N releases ~SD (DOSE_ACTIVE going LOW clears
        MOVED) and DOSE_PULSE_RESET_N asserts ~RD (DA_N going HIGH), both caused by the
        same DOSE_ACTIVE edge and separated by roughly one gate delay (~10 ns). For the
        few nanoseconds both are LOW, 74HC74 Table 3 gives Q = H and Q-bar = H; the
        moment ~SD releases, ~RD is still LOW and Q goes LOW. The outcome converges to
        LOW from either order, so there is no race to lose -- but the transient is real
        silicon behaviour and a scope should see it once.
      * MOVED, at the same instant: ~RD (DOSE_ACTIVE) asserts while ~SD (IDX_FRESH) may
        still be LOW if the final crossing has not landed yet. Table 3 again gives
        Q-bar = H, which is the SAFE value -- it de-asserts DOSE_PULSE's ~SD, which is
        exactly what has to happen before the reset can win. The ambiguous row is load-
        bearing in the correct direction, not merely tolerated.
      * The reset is SELF-TERMINATING BY CONSTRUCTION, not by timing: it ends only when
        IDX_FRESH_SYNC goes LOW or a new dose pulls DA_N LOW, neither of which the reset
        itself causes.
      * "NOTHING IN THIS STAGE RACES AGAINST A GATE DELAY" STOOD HERE UNTIL FIX ROUND 5
        AND WAS FALSE. One thing did: a backward entry into the index window produces the
        completion reset and the reverse trip from the SAME encoder edge, and the reset is
        three devices away where the trip is six. The sentence was true of everything this
        paragraph is about -- the DOSE_ACTIVE-driven transients, which converge to the
        same answer from either order -- and the fix-round-4 block flagged the one case it
        was not true of, in a form that had the direction backwards. The synchroniser makes
        the statement true again, by construction rather than by margin: see fix round 5.

    A NOTE ON A FAILURE MODE THAT IS OTHERWISE SILENT: an UNPLUGGED ENCODER pulls
    ENCODER_A/B/Z to GND through the three 100k pull-downs placed below, so no index
    edge ever arrives, v runs past 96 within 96 steps and past 223 within 223, and the
    line goes HIGH and stays there. A defined LOW on an absent cable is what makes that
    work; a floating CMOS input would not.

    CASE TABLE, checked against task-9c-brief.md's own required behaviour and the fix
    round's own additions -- SIMULATED, not only reasoned about. tests/test_witness_logic.py
    builds a gate-level model of the nine devices below out of this project's own
    schematics (so it tests what is placed, not what was intended), drives a rotor model
    that produces A/B/Z from a shaft angle, and runs every row AT BOTH INDEX ALIGNMENTS
    -- window ON the rest angle and window one count BEFORE it, one quadrature count
    apart, which is all the encoder's zero can still mean now that the park sets the rest
    phase. FIX ROUND 2 ADDED THE AXIS THAT MATTERED: every behavioural case also runs
    after a PRIME RELEASED AT A SWEPT PHASE, 0.00 to 0.95 of a revolution in twentieths,
    because the interior of round 1's documented band is where its defect lived and its
    sweep had no axis that entered it. Figures are that simulation's, at 400 PPR:
      Normal 1-revolution dose     rises 0.09 commanded steps (~94 us) after the dose
                                   begins, falls on the final index crossing at the last
                                   commanded step. Width = the true delivery interval.
      Normal 2/3/4-revolution dose identical; DOSE_PULSE is an SR latch set once, so ONE
                                   pulse, not one per revolution.
      Rotor never moves at all     no quadrature transition and no index edge -> the
                                   line is forced HIGH at v = 96 (96 ms) and the fall is
                                   blocked from then on -> FAULT. THIS IS THE C1 CASE:
                                   the first build left the line LOW here whenever the
                                   encoder was commissioned as instructed.
                                   FIX ROUND 3 RETIRES THE WORD "IMMEDIATELY" FROM THIS
                                   ROW. A rotor that stalls at the START of a dose is
                                   sitting IN the index window, because the park put it
                                   there -- so "no index edge" is true only if it is
                                   also perfectly still. It is not: see the next row.
      Rotor jams and RINGS about   THIS IS THE C3 CASE, and it is the one round 2
      the index                    certified at 100% under-delivery from +-0.135 deg of
                                   residual motion. Every swing produces a Z edge; round
                                   2 honoured every one of them. Round 3 added a floor
                                   (a crossing under 192 commanded steps after the last
                                   honoured one is not a revolution mark) and a fault for
                                   a crossing in [32, 192) during a dose -- which caught
                                   every ring EXCEPT one whose crossings land in the
                                   honest [192, 223] window, and no index-timing test at
                                   any threshold can separate that from a revolution.
                                   FIX ROUND 4 CLOSES IT, and not by timing: a ring must
                                   cross a quadrature count boundary BACKWARDS once per
                                   cycle, the four direction samplers see every count
                                   boundary crossed while they are armed (from
                                   DOSE_ACTIVE's rise until the line falls, outside a
                                   park, since Task 9d Step 8f; until then from the
                                   line's rise, which left the dose's first transition
                                   out), and a backward transition then latches the
                                   stall -> FAULT, at every rate, every amplitude and
                                   every rest offset. Measured over 1152 ring
                                   configurations: none certified. A rotor already
                                   BEHIND the window when the dose starts needs no
                                   backward crossing DURING the dose; since Task 9d
                                   Step 8g NEAR arms the samplers for the one that
                                   put it there, and it latches the stall then.
      Rotor stalls mid-dose        the crossings stop; 96 steps later the fall is
                                   blocked, 223 steps later the latch sets -> FAULT, at
                                   any N and at any point in the dose.
      Stalls at exactly 1.000,     THIS IS THE C2 CASE. The first build certified a
      2.000 or 3.000 rev of a      complete 4-revolution dose here. Now: the crossing at
      4-revolution dose            that boundary reloads the counter, nothing reloads it
                                   again, and either the latch sets before the last step
                                   (stops at 1.000 or 2.000 rev) or v_end >= 96 holds the
                                   fall off (3.000 rev). FAULT either way.
      Cumulative slip, any N       a rotor turning slower than commanded takes more than
                                   200 steps per crossing; above 223 the latch sets, and
                                   below it the Nth crossing lands after the step train
                                   has stopped, so v_end >= 96 and the fall is blocked.
      Loses steps, still crossing  if the final crossing has not happened when the last
                                   step is issued, the reset waits for it -- and, as of
                                   fix round 3, waits WITH A DEADLINE. WD_CLK keeps the
                                   counter running on STEP_CLK while the line is HIGH,
                                   so a rotor that coasts into the window within the
                                   remaining budget still completes (LATE, not absent)
                                   and one that arrives after v = 223 trips the stall
                                   instead. Round 2 waited for ever, which is how a
                                   rotor that merely wandered into the window later
                                   completed a dose it had not delivered.
      Encoder unplugged            A/B/Z pulled LOW -> no edges -> HIGH at 96 -> FAULT.
                                   A park started with the cable out ends on the 223
                                   trip rather than running the head indefinitely.
      Back-to-back doses           the final crossing of dose n leaves IDX_TICK set and
                                   v = 0 with no STEP to clear it, so dose n+1 starts
                                   from a reloaded counter AND reads HOMED; MOVED is
                                   cleared by DOSE_ACTIVE going LOW; the 50 ms minimum
                                   LOW gap of spec Sec.3.1 is untouched by this stage.
      PRIME released anywhere      FIX ROUND 2. The park runs the head on to the next
      on the circle                index crossing, so the rotor rests at the index from
                                   any release phase and the NEXT dose completes
                                   normally. Round 1 faulted forever above p = 0.48 and,
                                   worse, mis-certified by up to 46.5% below it.
      PURGE released anywhere      FIX ROUND 3. The park runs BACKWARDS, in the purge's
      on the circle                own direction, and DIR returns forward only when the
                                   park ends. Round 2 ran it forward -- up to 200
                                   uncounted steps, 50 uL, into the line the operator had
                                   just emptied.
      PRIME TAPPED after a dose    FIX ROUND 3. The button's own level zeroes the
      that faulted                 watchdog (WD_MR), so the stale HIGH line drops as the
                                   button goes down and the park that follows has its
                                   full 255-step allowance. Round 2 tripped the stall a
                                   few steps into that park, aborted it OFF the index,
                                   and left a box in which no dose could complete -- and
                                   said the next completed dose would clear it, which it
                                   could not.
      A dose after a dose that     cannot be certified until a PRIME parks the head:
      faulted                      IDX_TICK is left clear by a fault, so HOMED reads LOW.
                                   Deliberate, fail-safe, and the same one-PRIME recovery
                                   as every other fault state.
      Dose still in flight when    HOMED is cleared by RUN_PERMIT while the button is
      PRIME/PURGE is pressed       held and is not re-sampled until the next dose start,
                                   so the contaminated dose cannot be certified. Round 1
                                   could certify it (and could certify it OVER-delivered,
                                   since the prime's own rotation counted toward nothing).
      First dose after power-on,   POR clears IDX_TICK, so HOMED reads LOW and the dose
      with no prime                cannot be certified. The rotor's phase genuinely is
                                   unknown at power-up; priming is what tells the board
                                   where it is. Fail-safe, self-announcing, one PRIME to
                                   recover -- and it is the start-of-session operation
                                   anyway.
      Supervisor hung/wrong/       it has no pin on any net in this stage, which
      hostile                      tests/test_netlist.py asserts by transitive
                                   reachability rather than by net-name membership.

    WHAT THIS DOES NOT CERTIFY, STATED PLAINLY.
      1. A ROTOR TURNED BY HAND, though fix round 3 BOUNDS it. Every bound here rests
         on P-POWERED, which is true of a stepper under power and false of a shaft
         somebody turned with the drive off. Turning the head past the index by hand
         between doses sets IDX_TICK and reads as HOMED. What the 192-step floor adds is
         a limit on how much that can hide: a shaft moved forward by `p` of a revolution
         reaches the index after 200(1-p) commanded steps of the next dose, and that
         crossing is REFUSED below 192 -- so any hand turn beyond 4% of a revolution
         faults the next dose outright, and the residual error one can conceal is at most
         that same 4%. Round 2's version of this entry was unbounded. The motor's holding
         current is still what prevents the hand turn; nothing on this sheet does.
         (Round 1's entry here was the `p < 0.48` rest-phase band. It is retired: the
         park sets the rest phase, so there is no band left to violate.)
      1b. RETIRED AT FIX ROUND 4. This entry was "a rotor ringing across the index so that
         one of its crossings lands in the [192, 223] window an honest revolution's lands
         in" -- premise P-RING, a 100%-under-delivery hole. The four direction samplers
         close it: a ring crosses a quadrature count boundary backwards once per cycle and
         all four boundaries are watched while the samplers are armed. What replaces it is
         not a blind spot but a PRICE, and it belongs in the other direction: a dose that
         DID deliver is refused if the shaft gives back one quadrature count (0.225 deg at
         400 PPR) while the samplers are armed -- the dose's first transition included,
         since Task 9d Step 8f -- and, since Task 9d Step 8g, a count given back while NEAR
         is set: the rotor in the index window, or above it short of channel B's first
         forward edge (1c, below). See
         the fix-round-4 block for the measured numbers on both sides,
         and for the one genuine residual -- a race, not a band, when a ring's first
         backward boundary crossing is also the crossing that would certify it.
      1c. CLOSED AT TASK 9d STEP 8g: A ROTOR THAT STARTS THE DOSE BEHIND THE INDEX WINDOW
         WITH HOMED TRUE. The closure's step (c) took p = 0 from P-POWERED, which gives only
         p <= 0, and nothing on the board established p >= 0. A rotor that settled a few
         counts back between doses, or that a PURGE's last step -- finished in reverse by
         the translator -- left behind the window, started the next dose behind it with
         HOMED true; if it then sat still and crept those counts in late, its first arrival
         was honoured as a revolution, and the dose was certified one revolution short,
         under every delay model (Task 9d Step 8f's region map). NEAR (NB, ruling R-L43,
         on the parts W' was placed with on 2026-11-07) arms the samplers from the moment
         the rotor is in the window until channel B moves forward with Z LOW, so the one way
         from in the window to behind it -- across its lower A/B boundary, backwards --
         latches the stall, however long the rotor dwelt first; step (c) now establishes
         p >= 0, to within 1e. Removed, by tying NEAR's input off, both families certify
         again (`test_negative_control_without_near_families_b_and_c_are_certified`).
         ITS PRICE is in the other direction (the placement comment at NEAR): a narrow band
         of rests at an index whose A/B state has A != B, a PURGE's park skipped when its
         hold passes the index, and STALL at power-on when NEAR powers up set.
      1e. THE SUB-COUNT RESIDUAL, ON EVERY BOARD BEFORE GL (P-INDEX; GL, Step 9n Part 1b,
         refuses it at every formed point in simulation). If either of Z's edges sits a
         fraction of a count off its A/B boundary, the rotor can rest beside a Z edge with
         Z LOW and no A/B boundary between it and Z -- inside the window's A/B count, or,
         with Z's upper edge late (hi > 0), in the UPPER OVERLAP, the band (1 + hi, 2) of
         the count above -- and a stalled dose that creeps a fraction of a count into Z
         at v >= 192 -- forward at the lower edge, backward at the upper -- is certified
         having turned under one count. Four routes leave it there. Three pass through Z,
         none crossing an A/B boundary: a SETTLE from a rest in Z, THE PRIME PARK ALONE
         (into an upper gap; the session's own PRIME is enough), and A PURGE's PARK ALONE
         (into a lower gap; the PRIME that P-PRIME-AFTER-PURGE requires removes this one,
         and only this one). The fourth is THE APPROACH FROM ABOVE WITH NEAR CLEAR (ruling
         R-L47): after any stop that left the rotor past channel B's first forward edge,
         it moves back between doses, unarmed, to rest beside Z's upper edge, and the
         stalled dose's sag re-enters Z (closure step c4's exception). No sampler can see
         any of them; the board Step 8g started from, B, W' and NB certify the same
         through-Z runs, and NB and the board Step 8g started from certify the same
         approach-from-above runs (B and W' were not run on it).
         The parks reach it at rotor lags of 0-7 sub-ticks, not at 8 or 16; the approach
         from above at every lag measured (0-24), after every stop. Its size is one
         revolution (50 uL) per event, at every N; how often depends on the encoder (hi
         and lo) and on how the head stops, an assembly property the first board measures
         (spec Sec.12) and nothing has measured yet. G (a second package) would close the
         three through-Z routes only; GL, placed at Step 9n Part 1b (U203), closes all
         four in simulation.
      1d. A SHORTFALL OF LESS THAN ONE COMMANDED STEP (TWO ON A ROTOR THAT LAGS ITS STEP).
         Older than Task 9d Step 8g, and found by its fix's review (M1). The index park ends
         on the step in which the rotor reaches the window, so the rotor rests up to that
         step past the window's start; a dose that stops that many counts short of its N
         revolutions ends IN the window, its final crossing is honoured, and it is
         certified. Every "0% under-delivery" in this docstring is 0% to within that:
         under 4 counts of 800 (0.5%) at N = 1 on a prompt rotor, under 8 (1%) on one that
         lags its step, and those divided by N. Measured at 200 PPR (zero-delay):
         at ALIGNED_ON rest 3.5, 3 counts short (0.38%) is certified and 4 short is refused;
         at a lag of 24 sub-ticks, up to 6 counts
         short (0.75%) is certified. It is a step's worth of the delivered fluid (spec Sec.5.2:
         0.25 uL per step), not a missing revolution.
      2. NOTHING HERE MEASURES VOLUME. The claim is "the rotor turned N revolutions";
         spec Sec.5.2's geometry is what converts that to microlitres, and a collapsed
         tube or a dry reservoir turns the rotor exactly as well as juice does. That is
         what Sec.6.2's air sensor and Sec.6.3's float switch are for.
      3. A DOSE PRESET THAT IS NOT A MULTIPLE OF 200 STEPS is a configuration error the
         supervisor refuses to arm (Sec.4.2). Nothing on this sheet enforces it, and for
         a preset under ~96 steps the closure above does not apply -- there is no
         revolution to certify. Unchanged by this fix round, restated because the
         closure's arithmetic now depends on the 200.
    """
    conn_ref = sch.next_ref("J")
    cpins = sch.place("wl-juicer", "Encoder_5W", conn_ref, "Encoder_5W",
                      X_ENC_CONN, Y_ROW_WITNESS, footprint=FOOTPRINT_ENCODER_CONN,
                      extra_props={"Description": "Rotor quadrature encoder + index, read "
                                                  "independently of the drive -- the only "
                                                  "source of DOSE_PULSE (spec Sec.6.1)"})
    for num, net in (("1", "+5V"), ("2", "GND"), ("3", "ENCODER_A_IN"),
                     ("4", "ENCODER_B_IN"), ("5", "ENCODER_Z_IN")):
        px, py = pin_pos(X_ENC_CONN, Y_ROW_WITNESS, cpins[num])
        sch.label(net, px, py)
    # STEP 9n: THE ENCODER IS BOXER'S (9QX data sheet D9032.003 p.7), 200 pulses a revolution
    # on A and B, one Z. It runs from 3.0-5.5 V at up to 14 mA and drives HIGH to its supply
    # less 0.5 V and LOW to 0.5 V, so from +5V a HIGH is 4.5 V against the 3.5 V a 5 V 74HC
    # input needs (0.7 VCC) and a LOW is 0.5 V against 1.5 V. Boxer supplies the mating plug
    # on 300 mm of 28 AWG lead; its free ends are crimped into the plug for this 5-way header.
    # Boxer's pins 3, 5 and 7 carry nothing and are insulated back. The leads run beside the
    # motor's inside the box, so each channel reaches the logic through an ESD array at this
    # connector, a series 1k, 27 pF and two Schmitt inverters (Step 9n fix round 1, ruling
    # R-L85; _place_encoder_inputs()). The nets here are the connector's, *_IN.
    # One 100k pull-down per encoder channel. The encoder's own push-pull
    # output overpowers 100k by three orders of magnitude when it is
    # present; when it is NOT -- unplugged cable, dead encoder, broken conductor --
    # these are what give the three inputs a defined LOW instead of a floating CMOS
    # input, and a defined LOW is what makes the watchdog above fire. Same weak-pull
    # magnitude and same "give an undriven CMOS input a real DC path to its safe
    # default" purpose as every other 100k on this project.
    for i, net in enumerate(("ENCODER_A_IN", "ENCODER_B_IN", "ENCODER_Z_IN")):
        two_pin(sch, "Device", "R", "R", "100k", X_ENC_PULLS, Y_ROW_WITNESS + i * SAT_DY,
                net, "GND", footprint=FOOTPRINT_R)

    # --- quadrature x4 decode + the two inverters this stage needs -------------
    u_xor = sch.next_ref("U")
    _gate2(sch, "74xx", "74HC86", u_xor, 1, "74HC86", X_WIT_XOR, Y_ROW_WITNESS + 0 * GATE_DY,
           "ENCODER_A", "ENCODER_B", "ENC_XOR", footprint=FOOTPRINT_SOIC14)
    _gate2(sch, "74xx", "74HC86", u_xor, 2, "74HC86", X_WIT_XOR, Y_ROW_WITNESS + 1 * GATE_DY,
           "ENC_XOR", "ENC_REF", "ENC_DIFF", footprint=FOOTPRINT_SOIC14)
    # Units 3 and 4 are XORs used as INVERTERS (one input tied to +5V: A XOR 1 = ~A).
    # Deliberate, not a shortage workaround dressed up: it keeps this stage at one gate
    # package with every unit doing real work. Unit 3 used to invert ENC_XOR for the
    # second stall counter's ~LOAD; fix round 1 deleted that counter and the net with
    # it, and the unit now makes IDX_FRESH out of WD_HI's own Q3.
    _gate2(sch, "74xx", "74HC86", u_xor, 3, "74HC86", X_WIT_XOR, Y_ROW_WITNESS + 2 * GATE_DY,
           "WD_HI_Q3", "+5V", "IDX_FRESH", footprint=FOOTPRINT_SOIC14)
    _gate2(sch, "74xx", "74HC86", u_xor, 4, "74HC86", X_WIT_XOR, Y_ROW_WITNESS + 3 * GATE_DY,
           "DOSE_ACTIVE", "+5V", "DA_N", footprint=FOOTPRINT_SOIC14)
    xor_pwr_y = Y_ROW_WITNESS + 4 * GATE_DY
    pwr = sch.place("74xx", "74HC86", u_xor, "74HC86", X_WIT_XOR, xor_pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_XOR, xor_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_XOR, xor_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_XOR, Y_ROW_WITNESS)

    # --- flip-flops: the reference capture and the "rotor moved" latch ---------
    u_ff1 = sch.next_ref("U")
    _dff(sch, u_ff1, 1, X_WIT_FF1, Y_ROW_WITNESS + 0 * GATE_DY,
         d="ENC_XOR", c="DOSE_ACTIVE", s_n="+5V", r_n="+5V", q="ENC_REF", q_n=None)
    _dff(sch, u_ff1, 2, X_WIT_FF1, Y_ROW_WITNESS + 3 * GATE_DY,
         d="+5V", c="ENC_DIFF", s_n="IDX_FRESH", r_n="DOSE_ACTIVE", q=None, q_n="MOVED_N")
    ff1_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff1, "74HC74", X_WIT_FF1, ff1_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF1, ff1_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF1, ff1_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF1, Y_ROW_WITNESS)

    # --- flip-flops: the index edge latch and DOSE_PULSE itself ----------------
    u_ff2 = sch.next_ref("U")
    # FIX ROUND 2: ~SD is +5V, not POR_N. Power-on now CLEARS this flip-flop (through
    # IDX_ACK, whose own ~SD is POR_N, holding IDX_ACK_N LOW until the first commanded
    # step). Round 1 had POR SET it, which made HOMED read "the rotor is at the index"
    # at power-up -- when it is the one moment the phase is guaranteed unknown.
    # FIX ROUND 3: D IS `IDX_HONOUR`, NOT `+5V`. This flip-flop no longer says "the
    # rotor crossed the index"; it says "the rotor crossed the index AND that crossing is
    # allowed to count as a revolution mark" -- v >= 192 commanded steps since the last
    # honoured crossing, or a park in progress. Latching the decision ON THE CROSSING'S
    # OWN EDGE is what keeps it out of a combinational loop: the honoured crossing
    # reloads the counters, which immediately falsifies `IDX_HONOUR`, and a gate driving
    # ~PL directly from that term would chop its own reload pulse to two gate delays.
    _dff(sch, u_ff2, 1, X_WIT_FF2, Y_ROW_WITNESS + 0 * GATE_DY,
         d="IDX_HONOUR", c="ENCODER_Z", s_n="+5V", r_n="IDX_ACK_N",
         q="IDX_TICK", q_n="IDX_TICK_N")
    # DOSE_PULSE: an SR latch on its asynchronous ~S/~R, plus ONE clock edge in its
    # whole life. D is tied LOW and the clock is POR_N, which rises exactly once, when
    # the power-on reset releases -- so the line is driven LOW at power-up and the clock
    # never fires again.
    # FIX ROUND 2 ADDED THAT CLOCK, and it is not a tidiness extra. Round 1 got its
    # power-up LOW for free: DOSE_PULSE_RESET_N was NAND3(DA_N, IDX_FRESH, STALL_N) and
    # all three read HIGH at power-on, so the reset was asserted. HOMED is the fourth
    # input now and it reads LOW at power-on BY DESIGN (the rotor's phase is unknown),
    # which de-asserts the reset and would have left this latch's power-up state to
    # whatever the die felt like -- a board coming up HIGH reads as a permanent fault the
    # moment it is armed. POR_N's own rising edge is the right clock for it: it happens
    # ~80 ms after the rails are up (not during the ramp, where an edge is not a
    # promise), and at that instant both asynchronous inputs are released, so 74HC74
    # Table 4's clocked row is the one that applies.
    _dff(sch, u_ff2, 2, X_WIT_FF2, Y_ROW_WITNESS + 3 * GATE_DY,
         d="GND", c="POR_N", s_n="MOVED_N", r_n="DOSE_PULSE_RESET_N", q="DOSE_PULSE", q_n=None)
    ff2_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff2, "74HC74", X_WIT_FF2, ff2_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF2, ff2_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF2, ff2_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF2, Y_ROW_WITNESS)

    # --- flip-flop: the STEP-domain acknowledge that ends the reload pulse -----
    # IDX_ACK exists only so that the index's RISING EDGE, and never its level, drives
    # ~PL. Its D is IDX_TICK and its clock is STEP, so IDX_ACK_N goes LOW one STEP edge
    # after a crossing and releases one STEP edge after that. ~RD = POR_N so it comes up
    # cleared and cannot hold IDX_TICK down through power-on.
    u_ff3 = sch.next_ref("U")
    # FIX ROUND 2: ~SD/~RD swapped. POR now SETS IDX_ACK, so IDX_ACK_N is LOW through
    # power-on and holds IDX_TICK cleared until the first commanded step clocks a 0
    # through and arms it. See the fix-round-2 block in this function's own docstring
    # for why "IDX_TICK set at power-up" was the same hole at its worst moment.
    # FIX ROUND 3: D is `IDX_RAW`, not `IDX_TICK`. IDX_ACK now acknowledges EVERY
    # crossing rather than only the honoured ones, because it is the shared clear for
    # both index latches and an unhonoured crossing must not leave `IDX_RAW` stuck HIGH.
    _dff(sch, u_ff3, 1, X_WIT_FF3, Y_ROW_WITNESS + 0 * GATE_DY,
         d="IDX_RAW", c="STEP", s_n="POR_N", r_n="+5V", q=None, q_n="IDX_ACK_N")
    # The STALL latch: a 74HC74 used as a pure SR latch, exactly as DOSE_PULSE is.
    # FIX ROUND 2 wires Q as well: STALL (active HIGH) is one of the three terms of
    # PARK_R_N, so a latched stall also ends an index park.
    # FIX ROUND 3: ~SD is `STALL_S_N`, the AND of the two active-LOW trips -- the
    # 223-step watchdog (`WD_TRIP_N`, unchanged) and the new early-crossing detector
    # (`EARLY_N`). Both remain ASYNCHRONOUS sets: a fault detector that needs a clock
    # edge can miss one.
    _dff(sch, u_ff3, 2, X_WIT_FF3, Y_ROW_WITNESS + 3 * GATE_DY,
         d="GND", c="GND", s_n="STALL_S_N", r_n="RUN_PERMIT", q="STALL", q_n="STALL_N")
    ff3_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff3, "74HC74", X_WIT_FF3, ff3_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF3, ff3_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF3, ff3_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF3, Y_ROW_WITNESS)

    # --- flip-flops: the index PARK and the HOMED sample (fix round 2) -------------
    # Both are what make `v_start = 0` true and then checked, which is the whole of the
    # fix: PARK moves the rotor to the index after every prime, HOMED refuses to certify
    # a dose that did not begin there. Both are documented in full in this function's
    # own docstring; the one line worth having at the placement is that PARK is a LEVEL-
    # set SR latch on purpose -- an edge-clocked version shares its clock edge with POR's
    # own release and can park the head at power-up, which delivers juice nobody asked
    # for.
    u_ff4 = sch.next_ref("U")
    _dff(sch, u_ff4, 1, X_WIT_FF4, Y_ROW_WITNESS + 0 * GATE_DY,
         d="GND", c="GND", s_n="PANEL_CLEAR", r_n="PARK_R_N", q="PARK", q_n="PARK_N")
    # HOMED: only ~Q leaves the package, and it is named for the state the flip-flop
    # HOLDS (Q = "this dose started at the index"), not for its own polarity. Q itself is
    # no-connected because the one gate that consumes this signal wants the complement:
    # `HOMED OR PARK` is built by De Morgan as NAND(HOMED_N, PARK_N), so feeding Q out as
    # well would be a driven net with no consumer -- which tests/test_netlist.py's
    # single-pin-net check refuses, and rightly.
    _dff(sch, u_ff4, 2, X_WIT_FF4, Y_ROW_WITNESS + 3 * GATE_DY,
         d="IDX_TICK", c="DOSE_ACTIVE", s_n="+5V", r_n="RUN_PERMIT",
         q=None, q_n="HOMED_N")
    ff4_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff4, "74HC74", X_WIT_FF4, ff4_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF4, ff4_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF4, ff4_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF4, Y_ROW_WITNESS)

    # --- the three AND-of-active-LOW terms, one NOR unit each (fix round 2) --------
    # Every one of these is "none of these three things is happening", which is one NOR
    # gate and was two NAND units in round 1:
    #   RUN_PERMIT  -- no button held, and power-on is over. Resets the STALL latch and
    #                  the HOMED sample, and is the first term of ARM.
    #   PANEL_CLEAR -- no button held. PARK's own ~SD; deliberately WITHOUT the POR term,
    #                  so that POR's release is not simultaneously a park request.
    #   PARK_R_N    -- no index tick, no latched stall, no POR. The three ways a park
    #                  ends, in one gate, all read as levels.
    # PRIME_ACTIVE/PURGE_ACTIVE are the Schmitt-cleaned switch signals
    # (_place_control_logic()'s own 74HC14 units 2 and 3), not the raw switch nodes.
    u_nor = sch.next_ref("U")
    _nor3(sch, u_nor, 1, X_WIT_NOR3, Y_ROW_WITNESS + 0 * GATE_DY,
          "PRIME_ACTIVE", "PURGE_ACTIVE", "POR", "RUN_PERMIT")
    _nor3(sch, u_nor, 2, X_WIT_NOR3, Y_ROW_WITNESS + 1 * GATE_DY,
          "PRIME_ACTIVE", "PURGE_ACTIVE", "GND", "PANEL_CLEAR")
    _nor3(sch, u_nor, 3, X_WIT_NOR3, Y_ROW_WITNESS + 2 * GATE_DY,
          "IDX_TICK", "STALL", "POR", "PARK_R_N")
    nor_pwr_y = Y_ROW_WITNESS + 3 * GATE_DY
    pwr = sch.place("74xx", "74LS27", u_nor, "SN74HC27N", X_WIT_NOR3, nor_pwr_y, unit=4,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NOR3, nor_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NOR3, nor_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NOR3, Y_ROW_WITNESS)

    # --- the completion gate, now four inputs (fix round 2) -----------------------
    # HOMED joined DA_N, IDX_FRESH and STALL_N, so the gate outgrew the triple 3-input
    # NAND.
    # WHY THE FOURTH TERM IS `HOMED OR PARK` AND NOT `HOMED` ALONE. §2.2 reads a LOW line
    # as "armed, healthy, idle", and a dose that faulted leaves this latch HIGH with
    # nothing to bring it down: the reset needs a crossing (IDX_FRESH) and there is no
    # step train between doses to produce one. Round 1 got its clear from the next PRIME,
    # for free -- crossings arrive while the head runs and its three-term gate was
    # satisfied. Adding HOMED took that away, because HOMED is LOW for exactly as long as
    # a button is held. Without this OR the box comes out of a prime still reading FAULT,
    # and the next dose produces a FALLING edge with no rising edge to match it. The OR
    # is one spare 4-input NAND unit reading the HOMED flip-flop's own ~Q (De Morgan:
    # NAND(HOMED_N, PARK_N) = HOMED OR PARK) -- no package, no gate that was not already
    # in the socket.
    # IT DOES NOT WEAKEN THE HOMED TERM. `PARK` can only be set while a button is held or
    # a park is running, and in both cases either no dose is active (DA_N blocks nothing,
    # the reset is *meant* to fire and clear a stale line) or a dose IS active and DA_N
    # is LOW, which blocks the gate outright. A dose cannot END during a park either: its
    # own step train needs ARM, which PARK_N holds LOW.
    # THE RESIDUAL ROUND 2 LEFT HERE IS CLOSED, AND ITS STATED MITIGATION WAS FALSE.
    # The clear needs IDX_FRESH HIGH while PARK is set. Round 2 got that from a crossing,
    # so after a dose that faulted with v >= 96 a prime TAPPED for fewer steps than it
    # took to reach the first crossing left the line stale-HIGH -- and worse, the tap
    # tripped the 223 watchdog the instant the button came up (the latch is held clear
    # only while it is HELD), which cleared PARK off the index and latched a stall. Round
    # 2 wrote "never a false completion; the next completed dose clears it". That is
    # false: with STALL latched and HOMED LOW, no dose can complete. Fix round 3's
    # `WD_MR` = POR OR PRIME OR PURGE clears the watchdog outright on the button's own
    # level, so IDX_FRESH rises with the press rather than waiting for a crossing, and
    # the park that follows starts from a zeroed counter with its full 255-step
    # allowance. tests/test_witness_logic.py sweeps the tap length AND how long the
    # operator waited before pressing.
    u_n4 = sch.next_ref("U")
    # FIX ROUND 5: THE FRESHNESS TERM IS `IDX_FRESH_SYNC`, NOT `IDX_FRESH`, AND THAT ONE
    # INPUT IS THE WHOLE OF THE ROUND. `IDX_FRESH` is the inverse of a counter bit that
    # is reloaded ASYNCHRONOUSLY by the index's own edge, three devices downstream of
    # `ENCODER_Z`. The reverse trip that has to block this gate is six devices downstream
    # of `ENCODER_A`/`ENCODER_B` -- and on the one trajectory where both are caused by the
    # SAME shaft movement (a backward entry into the index window: the window's edges ARE
    # count boundaries) the reset wins by 26 ns on datasheet typicals and this gate emits
    # a 26 ns LOW glitch straight onto DOSE_PULSE's ~RD, whose guaranteed minimum pulse
    # width is 20 ns. The dose is certified. See the fix-round-5 block in this function's
    # docstring for the measurement and for why shortening the trip path cannot fix it.
    _nand4(sch, u_n4, 1, X_WIT_NAND4, Y_ROW_WITNESS + 0 * GATE_DY,
           ("DA_N", "IDX_FRESH_SYNC", "STALL_N", "HOMED_OR_PARK"), "DOSE_PULSE_RESET_N")
    _nand4(sch, u_n4, 2, X_WIT_NAND4, Y_ROW_WITNESS + 1 * GATE_DY,
           ("HOMED_N", "PARK_N", "+5V", "+5V"), "HOMED_OR_PARK")
    n4_pwr_y = Y_ROW_WITNESS + 2 * GATE_DY
    pwr = sch.place("74xx", "74LS20", u_n4, "SN74HC20N", X_WIT_NAND4, n4_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NAND4, n4_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NAND4, n4_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NAND4, Y_ROW_WITNESS)

    # --- FIX ROUND 3: the raw index latch and the purge-direction latch ------------
    # IDX_RAW answers "did the rotor cross the index at all", which IDX_TICK stopped
    # answering the moment its D became the honour decision. It is what the
    # early-crossing detector below needs: a crossing that was NOT honoured is the
    # signature of a rotor that is at the index without having gone round, and that is
    # the whole of the Critical this round closes.
    # PARK_REV answers "is the park in progress a PURGE's park", and it is the whole of
    # the DIR fix: `DIR = NOT(PURGE_ACTIVE)` returned the head to the DOSE direction the
    # instant the button was released, so the index park then ran the head FORWARD for up
    # to 200 uncounted steps -- up to 50 uL delivered into the line an operator had just
    # deliberately emptied. `DIR = NOT(PARK_REV)` instead: the latch is SET for as long
    # as PURGE's own switch node is held LOW and CLEARED exactly when `PARK` clears, so
    # a purge's park runs in the purge's own direction and a prime's park runs forward.
    # ~RD IS `PARK` ITSELF (an active-HIGH signal used as an active-LOW reset, deliberate
    # and stated): PARK_REV can then never outlive the park it belongs to, including at
    # power-on, where POR clears PARK and PARK clears this.
    u_ff5 = sch.next_ref("U")
    _dff(sch, u_ff5, 1, X_WIT_FF5, Y_ROW_WITNESS + 0 * GATE_DY,
         d="+5V", c="ENCODER_Z", s_n="+5V", r_n="IDX_ACK_N", q="IDX_RAW", q_n=None)
    _dff(sch, u_ff5, 2, X_WIT_FF5, Y_ROW_WITNESS + 3 * GATE_DY,
         d="GND", c="GND", s_n="PURGE_RAW", r_n="PARK", q="PARK_REV", q_n=None)
    ff5_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff5, "74HC74", X_WIT_FF5, ff5_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF5, ff5_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF5, ff5_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF5, Y_ROW_WITNESS)

    # --- FIX ROUND 3: the two-input NAND package ----------------------------------
    #   IDX_HONOUR  = NAND(V_LT_192, PARK_N) = (v >= 192) OR (a park is running).
    #                 The park term is not a convenience: a park's own terminating
    #                 crossing arrives at whatever v the previous dose left plus however
    #                 far the head had to run, which is under 192 for almost every
    #                 release phase. Without it the park would refuse its own crossing
    #                 and run the head a second revolution into the 223 trip.
    #   STALL_S_X / STALL_S_N = AND(WD_TRIP_N, EARLY_N), as a NAND and an inverting NAND.
    #                 Two active-LOW trips, one asynchronous ~SD.
    #   WD_MR       = NAND(POR_N, PANEL_CLEAR) = POR OR PRIME OR PURGE. Holding either
    #                 button clears the watchdog outright, which does two things: the
    #                 stale-HIGH witness line of a faulted dose is cleared the instant
    #                 the button goes down (IDX_FRESH rises with it) rather than only
    #                 when a crossing eventually arrives, and the park that follows the
    #                 release starts from a zeroed counter, so it always has the full
    #                 255 commanded steps to reach the index in. Before this, a PRIME
    #                 TAPPED after a dose that had already run v up near the trip tripped
    #                 the stall a few steps into the park, aborted the park off-index and
    #                 stranded the box with a latched stall no dose could clear.
    u_nand2 = sch.next_ref("U")
    for unit, in1, in2, out, uy in (
        # STEP 9n PART 1b: GL. The first input is V_LT_OR_L = V_LT_192 OR L_D (U7.u6 on the
        # interface sheet), so IDX_HONOUR = PARK OR (v >= 192 AND NOT L_D). `_place_gl()`.
        (1, "V_LT_OR_L", "PARK_N", "IDX_HONOUR", 0),
        (2, "WD_TRIP_N", "EARLY_N", "STALL_S_X", 1),
        # FIX ROUND 4: the input is `STALL_S_ANY`, not `STALL_S_X`. There are THREE
        # trips now -- the 223-step watchdog, the early crossing, and a rotor that
        # turned BACKWARDS -- and the third arrives active-HIGH from the direction
        # samplers, so the two active-LOW trips are collapsed first (STALL_S_X) and the
        # reverse is OR'd on afterwards (STALL_S_ANY, on the OR package below). This
        # unit is still the one inverter that turns "some trip" into the latch's
        # active-LOW ~SD.
        (3, "STALL_S_ANY", "STALL_S_ANY", "STALL_S_N", 2),
        (4, "POR_N", "PANEL_CLEAR", "WD_MR", 3),
    ):
        _gate2(sch, "74xx", "74HC00", u_nand2, unit, "74HC00",
               X_WIT_NAND2, Y_ROW_WITNESS + uy * GATE_DY, in1, in2, out,
               footprint=FOOTPRINT_SOIC14)
    n2_pwr_y = Y_ROW_WITNESS + 4 * GATE_DY
    pwr = sch.place("74xx", "74HC00", u_nand2, "74HC00", X_WIT_NAND2, n2_pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NAND2, n2_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NAND2, n2_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NAND2, Y_ROW_WITNESS)

    # --- FIX ROUND 3: the 192-step floor and the early-crossing detector -----------
    #   V_LT_192 = NAND(WD_HI_Q3, WD_HI_Q2, WD_HI_Q1) -- HIGH while v < 192.
    #   EARLY_N  = NAND(IDX_RAW, V_LT_192, V_GE_32, DOSE_ACTIVE) -- LOW when a crossing
    #              arrives during a dose with 32 <= v < 192, i.e. too soon to be a
    #              revolution and too late to be the rotor leaving the window it was
    #              parked in. THE ARMING THRESHOLD IS 32, NOT 96, AND THE DIFFERENCE IS
    #              A WHOLE CLASS OF DEFEAT: a rotor oscillating about the index emits its
    #              two rising edges per cycle at v = T/2 - t_a and v = T, so with a 96-
    #              step arming threshold a 5 Hz ring of +-0.45 deg puts one edge at 83
    #              (ignored) and the next at 200 (honoured) -- STRADDLING the fault band
    #              rather than landing in it, and certifying 100% under-delivery. At 32
    #              no sine starting on the index can straddle it: the second edge is at T
    #              and must be >= 192, the first is at T/2 - t_a >= T/4, and T/4 >= 32
    #              whenever T >= 192.
    #              Note the second term is `V_LT_192`, not `IDX_TICK_N`: both
    #              say "this crossing was not honoured", but V_LT_192 is a LEVEL that is
    #              already settled when the crossing arrives, while IDX_TICK_N changes on
    #              the very clock edge that sets IDX_RAW -- two flip-flop outputs racing
    #              each other by their own output skew into an asynchronous ~SD. The
    #              level cannot glitch: on an honoured crossing the reload drops
    #              WD_HI_Q3 one gate BEFORE V_LT_192 rises, so the conjunction is never
    #              momentarily true.
    #              NOT TRUE OF THE GATE PLACED BELOW (Task 9d Step 8e, open). That
    #              sentence describes an arming term of bare WD_HI_Q3. The term placed is
    #              V_GE_32 = OR(WD_HI_Q2, WD_HI_Q3), ONE gate deep like V_LT_192, so on
    #              the reload EARLY_N stays HIGH only while the 74HC32 beats the 74HC20 by
    #              more than U44's Q2-to-Q3 skew -- an ordering no datasheet bounds. The
    #              plan's Step 8e has the measurements and a proposed fix.
    u_n4b = sch.next_ref("U")
    _nand4(sch, u_n4b, 1, X_WIT_NAND4B, Y_ROW_WITNESS + 0 * GATE_DY,
           ("WD_HI_Q3", "WD_HI_Q2", "WD_HI_Q1", "+5V"), "V_LT_192")
    _nand4(sch, u_n4b, 2, X_WIT_NAND4B, Y_ROW_WITNESS + 1 * GATE_DY,
           ("IDX_RAW", "V_LT_192", "V_GE_32", "DOSE_ACTIVE"), "EARLY_N")
    n4b_pwr_y = Y_ROW_WITNESS + 2 * GATE_DY
    pwr = sch.place("74xx", "74LS20", u_n4b, "SN74HC20N", X_WIT_NAND4B, n4b_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NAND4B, n4b_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NAND4B, n4b_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NAND4B, Y_ROW_WITNESS)

    # --- FIX ROUND 3: the watchdog's clock, and the deadline it creates ------------
    #   WD_CLK = STEP OR (STEP_CLK AND DOSE_PULSE)
    # Round 2 clocked the watchdog from STEP alone, so `v` FROZE the instant the last
    # commanded step was issued and the completion test then waited FOR EVER for its
    # final index crossing. That is where "the pulse is late, not absent" came from, and
    # it is also why a rotor that merely wanders into the index window at some point
    # after the dose -- ten milliseconds later or ten seconds later, the circuit could
    # not tell -- reloaded the counter and certified the dose. The deadline is now
    # explicit and is the same 223 the stall watchdog already uses: the counter keeps
    # counting on the raw step clock for as long as the witness line is still HIGH,
    # which is exactly "a dose is in flight or has not yet been accounted for".
    # WHY THE `DOSE_PULSE` TERM RATHER THAN `DOSE_ACTIVE`: the line stays HIGH after
    # DOSE_ACTIVE falls and that is the whole window we need to bound. The counter stops
    # again the moment the pulse falls (or is reloaded and held by a crossing with no
    # STEP to clear IDX_TICK), so an idle box does not count itself into a stall.
    # WHY IT CANNOT MANUFACTURE A CLOCK EDGE: both terms are gated copies of one clock.
    # `STEP` is STEP_CLK through the ARM/DOSE and PRIME/PARK gates; the second term is
    # STEP_CLK through DOSE_PULSE. An OR of two gatings of the same clock can only ever
    # EXTEND a HIGH phase, never insert one, unless a gate rises while STEP_CLK is
    # already HIGH and the other term is LOW -- and DOSE_PULSE can only rise out of
    # MOVED, whose own ~RD is DOSE_ACTIVE, so the step train is necessarily running at
    # that instant and `STEP` already holds the OR HIGH.
    # TASK 9d STEP 8g TAKES THE FOURTH UNIT, which was tied off, and with it the package is
    # full:
    #   DA_OR_NEAR  = NAND(DA_N, NEAR_N) = DOSE_ACTIVE OR NEAR -- the samplers' arming
    #                 window grows a third term, NEAR, placed with the synchroniser below
    #                 (W' on 2026-11-07, Jake's decision; NB on the same parts since ruling
    #                 R-L43). It feeds the witness OR package's fourth unit in place of the
    #                 bare DOSE_ACTIVE that Step 8f gave it, so REV_ARM_EN = DOSE_PULSE OR
    #                 DOSE_ACTIVE OR NEAR. NAND of the two active-LOW forms is the OR with no
    #                 inverter: DA_N is already on this sheet, and NEAR_N is NEAR's own ~Q.
    u_nand2b = sch.next_ref("U")
    for unit, in1, in2, out, uy in (
        (1, "STEP_CLK", "DOSE_PULSE", "WD_RUN_N", 0),
        (2, "STEP", "STEP", "STEP_N", 1),
        (3, "STEP_N", "WD_RUN_N", "WD_CLK", 2),
        (4, "DA_N", "NEAR_N", "DA_OR_NEAR", 3),
    ):
        _gate2(sch, "74xx", "74HC00", u_nand2b, unit, "74HC00",
               X_WIT_NAND2B, Y_ROW_WITNESS + uy * GATE_DY, in1, in2, out,
               footprint=FOOTPRINT_SOIC14)
    n2b_pwr_y = Y_ROW_WITNESS + 4 * GATE_DY
    pwr = sch.place("74xx", "74HC00", u_nand2b, "74HC00", X_WIT_NAND2B, n2b_pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NAND2B, n2b_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NAND2B, n2b_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NAND2B, Y_ROW_WITNESS)

    # --- FIX ROUND 3: the arming read for the early-crossing detector -------------
    # V_GE_32 = OR(WD_HI_Q2, WD_HI_Q3) -- HIGH when v >= 32, because WD_HI counts
    # 2 + v/16 and (Q2 OR Q3) is exactly "the high nibble has reached 4". It is monotone
    # in v across the whole pre-wrap range, which neither Q2 nor Q3 is on its own, and
    # that is why it takes a gate rather than a bare counter tap.
    # WHAT IT IS FOR: the early-crossing detector must not fire on the rotor LEAVING the
    # index window the park left it sitting in. 32 commanded steps is 0.16 revolution --
    # 57.6 deg of shaft at the commanded rate, sixteen times a 1.8 deg hybrid's pull-out
    # angle -- so a healthy rotor is long clear of the window by then, and a settling ring
    # at the dose start is over in a few steps.
    # WHY NOT 96, WHICH WD_HI's Q3 GIVES FOR FREE: because an oscillation emits its two
    # rising edges per cycle at v = T/2 - t_a and v = T, and at 96 those can sit either
    # side of the fault band. Measured: a 5 Hz ring of +-2 quadrature counts puts them at
    # 83 and 200, certifying a dose that turned nothing. One OR gate closes that whole
    # family. Three units of this package are spare; nothing else here wants an OR.
    # FIX ROUND 4 TAKES TWO OF THE THREE SPARE UNITS, which is why they were left as
    # units of a real package rather than as a note saying "an OR would be nice here":
    #   REVERSED    = OR(REV_A, REV_B) -- either encoder channel saw a backward
    #                 quadrature transition while the samplers were armed.
    #   STALL_S_ANY = OR(STALL_S_X, REVERSED) -- the third stall trip, joined to the two
    #                 the NAND package already collapsed. Active HIGH; the NAND unit that
    #                 used to invert STALL_S_X now inverts this instead.
    # TASK 9d STEP 8f TAKES THE LAST SPARE UNIT, and with it the package is full:
    #   REV_ARM_EN  = OR(DOSE_PULSE, DOSE_ACTIVE) -- the samplers' arming window before
    #                 the park term. `REV_ARM` = AND(REV_ARM_EN, PARK_N), on the queue
    #                 guard's AND unit. With DOSE_PULSE alone the samplers armed on the
    #                 dose's FIRST quadrature transition -- the edge that raises the line --
    #                 so that one transition was never sampled, and a first count backwards
    #                 out of the index window, followed by a late forward count back in, was
    #                 certified as a revolution having turned nothing. DOSE_ACTIVE arms them
    #                 before the dose's first commanded step can move the rotor. See the
    #                 Task 9d Step 8f block in this function's docstring.
    #                 TASK 9d STEP 8g: the second input is `DA_OR_NEAR` = DOSE_ACTIVE OR
    #                 NEAR (the watchdog-clock NAND package's fourth unit), no longer the
    #                 bare DOSE_ACTIVE, so the samplers are also armed while NEAR is set: the
    #                 rotor in the index window, or above it short of channel B's first
    #                 forward edge. See NEAR, placed with the synchroniser below.
    u_or = sch.next_ref("U")
    for unit, in1, in2, out in (
        (1, "WD_HI_Q2", "WD_HI_Q3", "V_GE_32"),
        (2, "REV_A", "REV_B", "REVERSED"),
        (3, "STALL_S_X", "REVERSED", "STALL_S_ANY"),
        (4, "DOSE_PULSE", "DA_OR_NEAR", "REV_ARM_EN"),
    ):
        _gate2(sch, "74xx", "74LS32", u_or, unit, "SN74HC32N",
               X_WIT_OR, Y_ROW_WITNESS + (unit - 1) * GATE_DY, in1, in2, out,
               footprint=FOOTPRINT_SOIC14)
    or_pwr_y = Y_ROW_WITNESS + 4 * GATE_DY
    pwr = sch.place("74xx", "74LS32", u_or, "SN74HC32N", X_WIT_OR, or_pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_OR, or_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_OR, or_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_OR, Y_ROW_WITNESS)

    # --- the per-revolution watchdog: v = commanded steps since the last index -
    # WD_LO holds v mod 16 (preset 0000), WD_HI holds 2 + v/16 (preset 0010 = 2, D1 on
    # pin 1 is the only preset bit HIGH). Both reload asynchronously from IDX_TICK_N, so
    # the pair reads 0 on every index crossing. WD_HI's Q3 (pin 7) is the v >= 96
    # threshold and its TCU (pin 12) is the v = 223 trip; WD_LO's TCU cascades into
    # WD_HI's CPU, the same ripple technique _place_down_counter() uses on ~BO.
    wd_refs = []
    for x, preset_hi, clk_net, co_net, hi_taps, desc in (
        (X_WIT_WD_LO, False, "WD_CLK", "WD_CARRY_N", None,
         "Per-revolution watchdog, low nibble: commanded steps since the last index"),
        (X_WIT_WD_HI, True, "WD_CARRY_N", "WD_TRIP_N",
         {"2": "WD_HI_Q1", "6": "WD_HI_Q2", "7": "WD_HI_Q3"},
         "Per-revolution watchdog, high nibble: Q3 = 96 steps, Q3.Q2.Q1 = 192 steps, "
         "TCU = 223 steps"),
    ):
        ref = sch.next_ref("U")
        pins = sch.place("74xx", "74HC193", ref, "74HC193", x, Y_ROW_WITNESS,
                         footprint=FOOTPRINT_SOIC16,
                         extra_props={"Description": desc})
        used = {
            "15": "GND",                            # D0 -- preset bit 0, always 0
            "1": "+5V" if preset_hi else "GND",     # D1 -- the only HIGH preset bit
            "10": "GND", "9": "GND",                # D2, D3
            "11": "IDX_TICK_N",  # ~LOAD -- asserted for <=1 STEP period per HONOURED
            #                      crossing (fix round 3: IDX_TICK is the honoured tick)
            "14": "WD_MR",       # CLR -- POR, or either panel button (fix round 3: a
            #                      button press re-zeroes the watchdog so the park that
            #                      follows it always gets its full 255-step allowance)
            "5": clk_net,        # CPU -- WD_CLK, or the low nibble's carry
            "4": "+5V",          # CPD -- held HIGH: the datasheet's own up-count setup
            "12": co_net,        # TCU -- LOW at max count 15, on CPU's next falling edge
            "8": "GND", "16": "+5V",
        }
        # FIX ROUND 3: the high nibble now exports Q1 and Q2 alongside Q3. Q3 alone is
        # the 96-step "freshness" read it always was; Q3.Q2.Q1 is the new 192-step floor
        # below which a crossing is not a revolution mark. Both are counter outputs that
        # change only on that counter's own clock or load, so both are glitch-free by
        # construction.
        unused = ["3", "13"]                        # Q0 and ~BO unused
        if hi_taps is None:
            unused += ["2", "6", "7"]               # low nibble: no Q leaves the package
        else:
            used.update(hi_taps)
        for num, net in used.items():
            px, py = pin_pos(x, Y_ROW_WITNESS, pins[num])
            sch.label(net, px, py)
        for num in unused:
            px, py = pin_pos(x, Y_ROW_WITNESS, pins[num])
            sch.no_connect(px, py)
        decouple(sch, x, Y_ROW_WITNESS)
        wd_refs.append(ref)

    # --- FIX ROUND 4: THE DIRECTION SAMPLERS ---------------------------------------
    # THE ONE PIECE OF EVIDENCE THIS BOARD ALREADY HAD AND WAS NOT USING. `A` and `B`
    # are landed and decoded for their TRANSITIONS (ENC_XOR) but never for their SIGN.
    # Every closure this task has shipped has been a statement about the TIMING of index
    # crossings -- a floor, a window, a rate -- and a single index pulse per revolution
    # gives CROSSINGS, which do not determine rotation without a sign. That is why each
    # round's residual was shaped like "some ring rate defeats it": timing arguments have
    # a rate axis, and a jammed rotor has a rate.
    #
    # WHAT THESE FOUR FLIP-FLOPS DO. The standard quadrature rule: A and B never change
    # together, so sampling one channel on an edge of the OTHER is inherently race-free
    # and gives the direction of that transition. Four samplers cover all four edges:
    #
    #   unit           clock         D            FORWARD means        exported
    #   A rising       ENCODER_A     ENCODER_B    B LOW  (00 -> 10)    ~Q = REV_A_UP_N
    #   A falling      ENCODER_A_N   ENCODER_B    B HIGH (11 -> 01)     Q = REV_A_DN_N
    #   B rising       ENCODER_B     ENCODER_A    A HIGH (10 -> 11)     Q = REV_B_UP_N
    #   B falling      ENCODER_B_N   ENCODER_A    A LOW  (01 -> 00)    ~Q = REV_B_DN_N
    #
    # Each sampler exports whichever of its two outputs is HIGH for FORWARD, so all four
    # exported nets are active-LOW "this edge was backwards", and the asynchronous input
    # that holds a disarmed sampler is chosen per unit (~RD where the forward sense is Q
    # LOW, ~SD where it is Q HIGH) so that a disarmed stage always reads FORWARD.
    #
    # WHY ALL FOUR, WHICH IS TWO PACKAGES RATHER THAN ONE. A single sampler (A's rising
    # edge alone) detects a reversal only when the shaft crosses one boundary in every
    # four quadrature counts; two samplers on one channel, one boundary in two. Which
    # boundary the INDEX sits on is set by the encoder's programmed zero -- so anything
    # less than all four makes the guarantee depend on a commissioning setting again,
    # which is exactly what fix round 2 spent a round retiring. With all four, EVERY
    # count boundary crossed backwards WHILE THEY ARE ARMED is seen -- since Task 9d Step
    # 8f from DOSE_ACTIVE's rise; until then from the line's rise, which left the dose's
    # first transition unseen, and that is how a dose that turned nothing was certified;
    # and, since Task 9d Step 8g, between doses too while NEAR is set (the rotor in the
    # index window, or above it short of channel B's first forward edge; NEAR is placed
    # below the synchroniser), which is what closes a rotor getting behind the window
    # before the dose -- and that is
    # what turns this from a measured band into an argument: the index window's own edges ARE count boundaries
    # (the window is one count wide, datasheet I = P/2), so a ring that never crosses a
    # count boundary cannot produce an index edge either, and one that does is caught.
    # Measured cost of the cheaper versions is in the fix-round-4 block above.
    #
    # WHAT IT COSTS IN NUISANCE, STATED HERE BECAUSE IT IS THE PRICE. The detector fires
    # on ONE quadrature count of backward shaft motion -- 0.225 deg at the factory
    # default 400 PPR, 0.45 deg at the 9QX's 200, 0.9375 deg at the 96 PPR floor. A stepper that holds sync never
    # reverses at all, so a rotor that trips this has pulled out; but the threshold is
    # tight, and it is tighter the finer the encoder is programmed. That is the OPPOSITE
    # failure direction from the quadrature travel counter fix round 3 rejected: too fine
    # a setting makes this cry wolf, which is loud, not silent.
    u_ff6 = sch.next_ref("U")
    _dff(sch, u_ff6, 1, X_WIT_DIR_A, Y_ROW_WITNESS + 0 * GATE_DY,
         d="ENCODER_B", c="ENCODER_A", s_n="+5V", r_n="REV_ARM",
         q=None, q_n="REV_A_UP_N")
    _dff(sch, u_ff6, 2, X_WIT_DIR_A, Y_ROW_WITNESS + 3 * GATE_DY,
         d="ENCODER_B", c="ENCODER_A_N", s_n="REV_ARM", r_n="+5V",
         q="REV_A_DN_N", q_n=None)
    ff6_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff6, "74HC74", X_WIT_DIR_A, ff6_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_DIR_A, ff6_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_DIR_A, ff6_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_DIR_A, Y_ROW_WITNESS)

    u_ff7 = sch.next_ref("U")
    _dff(sch, u_ff7, 1, X_WIT_DIR_B, Y_ROW_WITNESS + 0 * GATE_DY,
         d="ENCODER_A", c="ENCODER_B", s_n="REV_ARM", r_n="+5V",
         q="REV_B_UP_N", q_n=None)
    _dff(sch, u_ff7, 2, X_WIT_DIR_B, Y_ROW_WITNESS + 3 * GATE_DY,
         d="ENCODER_A", c="ENCODER_B_N", s_n="+5V", r_n="REV_ARM",
         q=None, q_n="REV_B_DN_N")
    ff7_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff7, "74HC74", X_WIT_DIR_B, ff7_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_DIR_B, ff7_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_DIR_B, ff7_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_DIR_B, Y_ROW_WITNESS)

    # The two channel inverters the falling-edge samplers clock from, and the two gates
    # that collapse four active-LOW "this edge was backwards" nets into two active-HIGH
    # ones. `REV_A` and `REV_B` are NANDs rather than ORs precisely because the samplers
    # hand back the active-LOW sense for free on the output that is already unused:
    # NAND(no-reverse, no-reverse) IS "either was a reverse", with no inverter anywhere.
    # THE SHARED 74HC14 HAS NO SPARE UNIT (DIR, PRIME_ACTIVE, PURGE_ACTIVE, SET_BAR, POR
    # and POR_N are all six), which is why the inverters are NAND units here.
    u_nand2c = sch.next_ref("U")
    for unit, in1, in2, out, uy in (
        (1, "ENCODER_A", "ENCODER_A", "ENCODER_A_N", 0),
        (2, "ENCODER_B", "ENCODER_B", "ENCODER_B_N", 1),
        (3, "REV_A_UP_N", "REV_A_DN_N", "REV_A", 2),
        (4, "REV_B_UP_N", "REV_B_DN_N", "REV_B", 3),
    ):
        _gate2(sch, "74xx", "74HC00", u_nand2c, unit, "74HC00",
               X_WIT_NAND2C, Y_ROW_WITNESS + uy * GATE_DY, in1, in2, out,
               footprint=FOOTPRINT_SOIC14)
    n2c_pwr_y = Y_ROW_WITNESS + 4 * GATE_DY
    pwr = sch.place("74xx", "74HC00", u_nand2c, "74HC00", X_WIT_NAND2C, n2c_pwr_y, unit=5,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_NAND2C, n2c_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_NAND2C, n2c_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_NAND2C, Y_ROW_WITNESS)

    # --- FIX ROUND 5: THE FRESHNESS SYNCHRONISER -----------------------------------
    # TWO FLIP-FLOPS IN SERIES ON ONE SIGNAL, AND THE REASON IS A RACE THAT THE
    # ZERO-DELAY MODEL IN tests/test_witness_logic.py CANNOT SEE BY CONSTRUCTION.
    #
    # THE RACE. The index window is ONE quadrature count wide, so both of its edges ARE
    # count boundaries: a rotor that enters the window BACKWARDS produces a `Z` rising
    # edge and the `A`-or-`B` edge that reveals the direction AT THE SAME INSTANT. Two
    # paths then run from that one instant:
    #
    #   reset  ENCODER_Z -> IDX_TICK(74HC74) -> ~PL -> WD_HI(74HC193) -> Q3 -> IDX_FRESH
    #          17 + 25 + 14 = 56 ns                            THREE devices
    #   trip   ENCODER_A -> ENCODER_A_N(74HC00) -> sampler(74HC74) -> REV_A(74HC00)
    #          -> REVERSED(74LS32) -> STALL_S_ANY(74LS32) -> STALL_S_N(74HC00)
    #          -> STALL ~SD(74HC74) -> STALL_N     9+17+9+10+10+9+18 = 82 ns   SIX devices
    #
    # (Nexperia 74HC74 Rev.9 tPD 17/18/19 ns for nCP/nSD/nRD; 74HC193 Rev.8 PL->Qn 25 ns;
    # 74HC00 9 ns; 74HC86 14 ns; TI SCLS200F SN74HC32 10 ns -- all typical, VCC = 4.5 V,
    # CL = 50 pF.) The reset arrives FIRST, by 26 ns (16 since Step 9n's index gate, 10 ns, on
    # the reset path; the figures below are the board's before it). Fix round 4's docstring claimed the
    # opposite ("five stages each ... the trip path is the shorter of the two"); it
    # counted six against four in its own diagram and drew the conclusion from the prose.
    # THE COUNTER LOAD IS ON THE RESET SIDE.
    #
    # WHAT THAT COSTS. For 26 ns this gate's output goes LOW onto DOSE_PULSE's ~RD, whose
    # tW(~RD LOW) is 7 ns typical and 20 ns guaranteed. The witness latch clears and the
    # dose is certified, having turned 0.0001-0.0006 revolutions. MEASURED on a
    # delay-annotated event simulator over this same placed netlist
    # (tests/timedsim.py): 18 of 600 ring configurations the zero-delay model refuses are
    # certified by the timed one, at typ, at max (-40..+85 C), and at a uniform 12 ns per
    # device, with and without a 20 ns minimum-pulse-width filter on the 74HC74
    # asynchronous inputs. All six. For the trip to win you would need sub-5 ns 74HC.
    #
    # WHY SHORTENING THE TRIP PATH IS NOT THE FIX, which is the obvious repair and was
    # tried on paper first. Move the reverse term out of the STALL latch and feed it to
    # the completion gate as a level and the trip becomes
    # ENCODER_A_N -> sampler -> REV_A -> REVERSED -> an inverter = FIVE devices against
    # the reset's THREE. It wins on datasheet typicals by 2 ns and loses under any model
    # in which the devices are more nearly equal -- at a uniform 12 ns it loses by 24.
    # A RACE BETWEEN TWO COMBINATIONAL PATHS OUT OF ONE EVENT CANNOT BE CLOSED BY COUNTING
    # GATES; it can only be won by a margin somebody has to keep re-checking. The reset
    # path has to leave the encoder's edge domain altogether.
    #
    # WHAT IS PLACED, AND WHY TWO STAGES AND NOT ONE.
    #   IDX_FRESH_S1   = DFF(D=IDX_FRESH,    C=WD_CLK, ~S=+5V, ~R=POR_N).Q
    #   IDX_FRESH_SYNC = DFF(D=IDX_FRESH_S1, C=WD_CLK, ~S=+5V, ~R=POR_N).Q
    # ONE stage holds the reset until the first `WD_CLK` edge after `IDX_FRESH` rises, plus
    # one clock-to-Q: from one tCP to a full period, depending on where that edge lands
    # relative to the encoder edge, a phase nothing on the board sets. At every phase but
    # one band the held reset arrives after `STALL` has latched; with the two edges
    # simultaneous -- the only phase the timed harness could produce before Task 9d -- a
    # one-stage board refuses all 36 race rings at typ and at max, so the suite could not
    # tell one stage from two. At the worst phase the edge lands just as `IDX_FRESH` rises
    # and the stage subtracts exactly one clock-to-Q from round 4's head start: 26 - 17 =
    # 9 ns at typ, 84 - 44 = 40 ns at max, and 40 ns still clears the latch. Until Task 9d
    # this comment gave that worst-phase figure as if it held at every phase. The band is
    # the encoder edge 38-46 ns ahead at typ, 83-122 ns at max; at 42 and 103 ns the
    # one-stage board certifies the same 15 of 36 the board with no synchroniser does.
    # TWO stages close that: `IDX_FRESH_SYNC` takes the first
    # stage's output as it stood BEFORE each edge, so it cannot rise until the edge after
    # the one at which the first stage saw `IDX_FRESH` HIGH, a full step-clock period --
    # 1 ms -- later, wherever in the period the crossing fell. The stall latch settles in
    # 82 ns. The completion gate's blocking term is therefore LOW for four orders of
    # magnitude longer than any gate delay before the enabling term can rise, and the gate
    # emits no glitch at all rather than a narrow one. That is a structural ordering, not
    # a timing budget, and tests/test_timed_model.py section 6 sweeps the skew to show it
    # (the docstring above has the numbers). The second stage is also the standard cure
    # for the metastability the first stage can suffer when `IDX_FRESH` moves inside its
    # setup window -- one mechanism, both problems, and the resolution time available is
    # the same 1 ms.
    #
    # WHY `WD_CLK` IS THE RIGHT CLOCK. It is the clock `v` is measured in, so the
    # synchroniser samples the freshness read in the domain the freshness read is defined
    # in. It runs while a dose runs (`STEP`), while a park runs (`STEP`), and -- the case
    # that matters -- through the whole tail, because `WD_CLK = STEP OR (STEP_CLK AND
    # DOSE_PULSE)` keeps counting on the raw step clock for as long as the line is HIGH.
    # There is no state in which the line is HIGH and this clock is stopped. A faster tap
    # off the 74HC4060 (Q4 is 256 kHz and is a no_connect today) would cut the added
    # latency from ~2 ms to ~8 us and was rejected: it puts a 256 kHz clock net across the
    # sheet for no property this stage needs, and spec Sec.7.5's own EMC rules would then
    # have something to say about it.
    #
    # WHAT IT COSTS IN BEHAVIOUR, STATED RATHER THAN ABSORBED.
    #   * THE FALL IS UP TO TWO COMMANDED STEPS LATE -- 3 ms on a 296 ms pulse at 675 Hz. Spec
    #     Sec.2.2 gives the RISE a +-1 ms guarantee and the rise is untouched (MOVED's
    #     ~SD is still the RAW `IDX_FRESH`, so the 96-step rise of last resort is
    #     unchanged too). The fall's budget is T_fault = nominal + 200 ms, and fix round
    #     3's completion deadline already lets a healthy-but-late crossing move the fall
    #     by up to 223 ms inside that budget. Two milliseconds is two orders of magnitude
    #     inside a tolerance the design already spends.
    #   * THE EFFECTIVE FRESHNESS THRESHOLD IS 96 TO 98 COMMANDED STEPS rather than
    #     exactly 96, because the synchroniser holds the old value for up to two clocks
    #     after `v` passes 96 as well. The closure needs T_fresh <= 800 - 3*T_trip = 131
    #     at N = 4; 98 passes with 33 steps to spare.
    #   * IT CAN ONLY MAKE THE BOARD REFUSE MORE. `IDX_FRESH_SYNC` is HIGH only if
    #     `IDX_FRESH` was HIGH at two consecutive `WD_CLK` edges, which is strictly
    #     stronger than `IDX_FRESH` being HIGH now.
    # ~RD IS POR_N so both stages come up cleared and the completion gate is blocked
    # through power-on; DOSE_PULSE's own power-up LOW does not come from this gate (it
    # comes from POR_N's rising edge on its clock, fix round 2), so nothing depends on
    # the gate being satisfied at power-up.
    u_ff8 = sch.next_ref("U")
    _dff(sch, u_ff8, 1, X_WIT_FF8, Y_ROW_WITNESS + 0 * GATE_DY,
         d="IDX_FRESH", c="WD_CLK", s_n="+5V", r_n="POR_N",
         q="IDX_FRESH_S1", q_n=None)
    _dff(sch, u_ff8, 2, X_WIT_FF8, Y_ROW_WITNESS + 3 * GATE_DY,
         d="IDX_FRESH_S1", c="WD_CLK", s_n="+5V", r_n="POR_N",
         q="IDX_FRESH_SYNC", q_n=None)
    ff8_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff8, "74HC74", X_WIT_FF8, ff8_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF8, ff8_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF8, ff8_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF8, Y_ROW_WITNESS)

    # --- TASK 9d STEP 8g: NEAR (NB, ruling R-L43; placed as W', 2026-11-07) ------------
    # WHAT IT CLOSES. Closure step (c) needs p >= 0: the rotor is not BEHIND the index when
    # a dose starts. HOMED gives v_start = 0 and P-POWERED gives p <= 0, and until Step 8g
    # nothing gave the other half. A rotor that settled a few counts back between doses,
    # or that a PURGE's last step (finished in reverse by the translator) left behind the
    # window, started the next dose behind it with HOMED true, and a late creep back in was
    # certified one revolution short. The samplers were disarmed between doses, so the
    # backward count that put it there was never seen.
    #
    # WHAT IT DOES. A rotor that rests in the one-count window can get behind it only by
    # crossing the window's LOWER A/B boundary, backwards, and the samplers see that
    # crossing if they are armed for it. NEAR keeps them armed from the moment Z is HIGH
    # until the rotor has moved FORWARD past channel B's first edge with Z LOW:
    #   NEAR_1 = DFF(D=ENCODER_A_N, C=ENCODER_B,   ~S=ENC_Z_N, ~R=NEAR_2).Q, ~Q = NEAR_N
    #   NEAR_2 = DFF(D=ENCODER_A,   C=ENCODER_B_N, ~S=ENC_Z_N, ~R=NEAR_1).Q  (~Q unused)
    # with ENC_Z_N = NOT(ENCODER_Z) from the interface sheet's input Schmitt package (a
    # spare unit), and DA_OR_NEAR = NAND(DA_N, NEAR_N) above. Forward is 00 -> 10 -> 11 ->
    # 01 -> 00 (the samplers' convention), so B rises forward with A HIGH and falls forward
    # with A LOW; each stage's D is the value that makes a FORWARD edge load 0:
    #     B edge    direction   A    stage, D       loads
    #     rising    forward     1    1, NOT A       0: clears
    #     rising    backward    0    1, NOT A       1: stays set
    #     falling   forward     0    2, A           0: clears
    #     falling   backward    1    2, A           1: stays set
    #   SET while Z is HIGH: both ~SD LOW. From the locked-clear state the both-LOW row
    #   (74HC74 Table 3; TI SCLS094F Table 8-1) drives both Q HIGH, each Q releases the
    #   other's ~RD, and both come out set.
    #   IGNORED while Z is HIGH: PRE L -> CLK X (the same table).
    #   CLEARED by the first forward B edge taken with Z LOW. That stage's Q drops and
    #   holds the other's ~RD LOW, and both stay locked clear until Z is HIGH again: a
    #   74HC74 ignores its clock while ~RD is LOW. The only stable states with Z LOW are
    #   both-set and both-clear, so a metastable resolution can only pick one of them.
    #   NEVER cleared by a backward edge, or by time. That is the difference from W', which
    #   was these same two stages clocked by STEP_CLK and cleared at its second rising edge
    #   after Z fell: an arm held by TIME. A rotor that rested in the gap between Z's lower
    #   edge and the A/B boundary for longer than that crossed the boundary unarmed (Step 8g
    #   fix review 1, I2: certified with Z's edge 0.02 count inside the window's count). An
    #   arm held by POSITION has no such gap: nothing in a backward dwell moves the rotor
    #   forward. W' also cost a dose at nearly every rest after a fast ring at the PRIME
    #   park's stop (fix review 1, I1), because the board Step 8g started from is not armed
    #   after a standalone park and W' was; NB is, but only within its reach of the window.
    #   No STEP_CLK premise and no timing margin remain. The edges NB newly relies on are a
    #   function-table row (clock ignored while ~SD is LOW), tsu(PRE inactive) (5-6 ns, TI
    #   SCLS094F p.6 -- it decides only the cost band below), and D setup (D is the other
    #   channel, stable for a whole count, >= ~370 us at full speed and 200 PPR, against 20-25 ns).
    #
    # WHY THIS READS Z AS A LEVEL, AND WHY C1 DOES NOT FORBID IT (Jake's ruling,
    # 2026-11-07, made for W' and unchanged for NB). C1 was a Z level holding a check
    # DISABLED at rest on a correctly commissioned board: the stall latch's reset sat on Z,
    # so a seized head delivered nothing while the line read healthy. Here Z's level
    # reaches one place, through NEAR: REV_ARM, the four samplers' arming inputs, whose LOW
    # forces them to "forward". REV_ARM HIGH only lets a sampler record a backward count,
    # and a backward count can only latch STALL, which blocks the fall and ends a park; it
    # enables nothing, clears nothing and cannot hold the watchdog reset. So the level can
    # only ADD refusals. C1's rule is now "every non-clock path from ENCODER_Z ends at the
    # samplers' arming inputs", checked by walking the graph, passive parts included
    # (`test_nothing_reads_the_index_as_a_level_except_the_samplers_arming`), and its
    # negative controls rebuild C1 through this inverter and through a series resistor.
    #
    # WHAT IT COSTS, all of it in the refuse direction (the NB review's figures; the price
    # pins are tests/test_timed_model.py section 10):
    #   * NOTHING BEYOND THE BOARD STEP 8g STARTED FROM AT AN A = B INDEX. NEAR covers the
    #     window and the counts up to channel B's first forward edge. At an index whose A/B
    #     state has A = B (the AMT11 datasheet's Figure 1 draws Z HIGH with A = B = 0, and
    #     that state is A = B however the encoder is mounted), B toggles at the window's
    #     LOWER boundary, so its first forward edge is the boundary into the count above the
    #     window, and any backward crossing from there re-enters the window -- which every
    #     board refuses anyway. 0 extra losses on every ring run at the dose stop, the PRIME
    #     park's stop and a PURGE's park then PRIME, at every lag measured, with Z's edges
    #     on their A/B boundaries; with an edge off by a fraction of a count, a band of
    #     rings at most that fraction wide (the design pass's offset runs).
    #   * AT AN A != B INDEX, UP TO A NARROW BAND: B toggles at the window's UPPER boundary,
    #     which coincides with Z's fall and is ignored, so the clear comes a B boundary later.
    #     Rings of under a count from rests 1.6-2.4 counts past the window's start, and
    #     slow backward settles of 0.5-1.5 counts from rests 2.1-2.9 past it, then latch
    #     STALL and cost the next dose -- at all three stops (a dose's, the PRIME park's, a
    #     PURGE's then the PRIME's), at lags 0, 8 and 16. "Up to":
    #     only if the encoder's Z falls no more than a few ns before B there (tsu(PRE
    #     inactive)); if Z leads by more, the band is not there (the NB review, M1). NA, the
    #     same parts watching channel A, swaps the halves; the bench decides (spec Sec.12).
    #   * A WIDER Z widens the reach at every index state (the NB review, M2).
    #   * A PURGE WHOSE HOLD PASSES THE INDEX USUALLY ENDS WITHOUT ITS PARK: STALL latched,
    #     the head stopped where the button is let go (P-PRIME-AFTER-PURGE's RESULT has the
    #     mechanism; holds 66 / 69 / 75 % and taps 0 / 13 / 63 % at rotor lags 0 / 8 / 16).
    #     The PRIME the procedure requires recovers every one.
    #   * AN EXPOSURE TO NOISE BETWEEN DOSES: the samplers stay armed indefinitely while the
    #     rotor rests in or just above the window, which is where every dose and PRIME park
    #     ends, so a glitch on A or B there latches STALL and refuses the next dose (the NB
    #     review, M3; spec Sec.12's soak row measures it).
    #   * POWER-UP: both stages come up indeterminate (no POR on them). Either state is safe
    #     in the certify direction: NEAR only ORs into REV_ARM_EN, PARK_N gates it, and
    #     HOMED reads LOW until a PRIME has parked the head. But with NEAR set at power-on
    #     the samplers are armed from the start, and their own power-up state can latch
    #     STALL AT POWER-ON (the NB review, M4). The session's first PRIME clears it -- its
    #     forward motion clears NEAR -- and a PURGE as the first action does not.
    # One 74HC74 and its 0.1 uF (project 45 -> 46 packages, this stage 18 -> 19); the
    # inverter and the NAND unit are spares.
    # WHAT IT DOES NOT CLOSE: the sub-count residual (P-INDEX), shared by every board, and
    # reached by four routes -- three through Z (a settle, the PRIME park alone, a PURGE's
    # park alone; NB placement review 1, I2) and the approach from above with NEAR clear
    # (ruling R-L47), which no NEAR-gated form can see. G, a second package, would close
    # the three through-Z routes only; it stays unplaced. GL, which gates on an unlocked twin
    # of these two stages, closes all four and is placed (Step 9n Part 1b; `_place_gl`). NB's fix round 1 SIMULATED G on the placed netlist -- not placed; ruling
    # R-L45 sent it to its own design pass, whose review led to R-L47 -- in its two
    # one-gate-one-inverter forms:
    #   * ON THE v >= 192 TERM ONLY (Gd) -- IDX_HONOUR = NAND(OR(V_LT_192, NEAR), PARK_N),
    #     so a park's crossing is honoured as before. It refused every residual run that
    #     formed, on all three routes: at lag 0 under typ, max+tw and uniform12+tw, and at
    #     lags 1-3 under typ (fix round 1b's spot check). At lags 8 and 16 no route formed,
    #     so there was nothing to refuse except the review's hunt hits, which NB already
    #     refuses there. Nothing newly certified against pre-8g; no healthy-dose, ring,
    #     settle (after the d and p stops) or PURGE outcome different from NB's under the
    #     timed models.
    #   * ON IDX_HONOUR's OUTPUT -- every crossing gated, parks' included: the residual is
    #     refused as well, but a PURGE's park never stops at the index (NEAR, set at the
    #     PRIME's stop, is never cleared by backward motion), so every PURGE runs its park
    #     past the index until it faults.
    #   Both rely on IDX_TICK's hold time, as the NB review's M5 said: under the
    #   zero-delay model, where NEAR's set reaches D before IDX_TICK's clock samples it,
    #   both refuse every healthy dose. th = 0 is TI SN74HC74's figure (SCLS094F);
    #   Nexperia's 74HC74 needs 3 ns, and the Gd design pass found the race unbounded
    #   from published figures either way (threshold skew). NOT MEASURED in fix round 1
    #   on either form: NEAR's power-up seeds, a fresh random sample, the fuzz, and
    #   settles after the u stop (the Gd design pass measured them for Gd and GdRC).
    u_ff9 = sch.next_ref("U")
    _dff(sch, u_ff9, 1, X_WIT_FF9, Y_ROW_WITNESS + 0 * GATE_DY,
         d="ENCODER_A_N", c="ENCODER_B", s_n="ENC_Z_N", r_n="NEAR_2",
         q="NEAR_1", q_n="NEAR_N")
    _dff(sch, u_ff9, 2, X_WIT_FF9, Y_ROW_WITNESS + 3 * GATE_DY,
         d="ENCODER_A", c="ENCODER_B_N", s_n="ENC_Z_N", r_n="NEAR_1",
         q="NEAR_2", q_n=None)
    ff9_pwr_y = Y_ROW_WITNESS + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u_ff9, "74HC74", X_WIT_FF9, ff9_pwr_y, unit=3,
                    footprint=FOOTPRINT_SOIC14)
    gx, gy = pin_pos(X_WIT_FF9, ff9_pwr_y, pwr["7"])
    sch.label("GND", gx, gy)
    vx, vy = pin_pos(X_WIT_FF9, ff9_pwr_y, pwr["14"])
    sch.label("+5V", vx, vy)
    decouple(sch, X_WIT_FF9, Y_ROW_WITNESS)

    refs["encoder_conn_j"] = conn_ref
    refs["witness_xor_u"] = u_xor
    refs["witness_ff_u"] = [u_ff1, u_ff2, u_ff3, u_ff4, u_ff5, u_ff6, u_ff7, u_ff8, u_ff9]
    refs["witness_nor3_u"] = u_nor
    refs["witness_nand4_u"] = [u_n4, u_n4b]
    refs["witness_nand2_u"] = [u_nand2, u_nand2b, u_nand2c]
    refs["witness_or_u"] = u_or
    refs["stall_watchdog_u"] = wd_refs


def _place_annotations(sch):
    """Every Sch.text() note the brief asks for. NOTE2, NOTE4, and the two quotes in
    NOTE6 are VERBATIM (em-dashes rendered as "--", matching every sibling sheet's own
    plain-text convention) -- reproduced exactly, wrapped only at existing clause
    boundaries, same practice every sibling _place_annotations() establishes.
    """
    y = Y_NOTE1
    y = note_block(sch, [
        "STEP 1 -- STEP CLOCK: 11.0592 MHz crystal / 74HC4060 (14th stage = /16384) =",
        "675.000 Hz STEP_CLK. Real, but deliberately NOT a contract net -- it",
        "never leaves this sheet.",
        "",
        "THE VALUE AND WHAT READS IT (Step 9n, with the Boxer 9QX): one revolution is",
        "200 steps = 296.3 ms. A step lasts 1.481 ms. A reader of the witness line is told",
        "300 ms a revolution and T_fault 500 / 800 / 1100 / 1400 ms for 1-4 revolutions:",
        "rounded UP, so T_fault is never early. Those numbers live in one place,",
        "wl_juicer/witness.py, and tests/test_step_clock.py derives them from this sheet.",
        "A different crystal changes every one of them and the rate limiter's count.",
        "C2 IS ON THE CRYSTAL'S SIDE OF THE 1k (Nexperia 74HC4060 Fig.11). On the pin's side",
        "the oscillator may not start at this frequency.",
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
    ], X_NOTE, max(Y_NOTE1, y))

    y = note_block(sch, [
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
    ], X_NOTE, max(Y_NOTE2, y))

    y = note_block(sch, [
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
    ], X_NOTE, max(Y_NOTE3, y))

    y = note_block(sch, [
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
        "STEP 9n, THE NUMBERS NOW: the preset is 34 steps of 1.481 ms. The gap is",
        "49.6-51.1 ms after every dose, whatever its length, and the limit is:",
        "  1 rev: 296.3 + 50.4 ms ->  2.88 doses/s (the quote's 4/s was at 1 kHz)",
        "  2 rev: 592.6 + 50.4 ms ->  1.56 doses/s",
        "  3 rev: 888.9 + 50.4 ms ->  1.06 doses/s",
        "  4 rev: 1185.2 + 50.4 ms -> 0.81 doses/s",
        "The fix-round notes below keep the figures of their own day: a 1 kHz clock, a",
        "200 ms revolution and presets of 49 and 50. Their reasoning is unchanged.",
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
        "ROUND 3's FIX: reload the counter from a monostable pulse fired on",
        "DOSE_ACTIVE's own FALLING edge -- dose COMPLETION, not start. Right window,",
        "wrong place to generate it; see FIX ROUND 4 below.",
        "",
        "FIX ROUND 4 -- THE SAFE OUTCOME MUST NOT BE THE SLOW ONE. Round 3 derived",
        "the blocking signal DOWNSTREAM of the very transition it has to beat:",
        "  permit: DOSE_DONE_CLK v -> DOSE_ACTIVE_BAR ^ -> AND -> AND      3 gates",
        "  block : DOSE_DONE_CLK v -> DOSE_ACTIVE v -> MONOSTABLE -> latch",
        "          -> AND                              3 gates + a monostable",
        "Same edge, two paths, and the safe one an order of magnitude longer. With",
        "the queue non-empty the dose latch is not even holding at that instant",
        "(DOSE_DONE_CLK is a LEVEL, held LOW between doses, which pins",
        "DOSE_ACTIVE_BAR HIGH), so losing that race does not make a glitch -- it",
        "makes a whole second dose, gap zero.",
        "",
        "THE ROUND-4 TOPOLOGY: the rate latch's RESET and the rate counter's ~LOAD",
        "are BOTH the level DOSE_ACTIVE_BAR, which is LOW for the entire dose. So",
        "RATE_LIMIT_READY is LOW from the instant a dose STARTS, and the counter is",
        "held at its preset so no borrow can re-arm it mid-dose. At the completion",
        "event the blocking term DOES NOT TRANSITION AT ALL: there is no path from",
        "DOSE_DONE_CLK to RATE_LIMIT_READY, so there is no race to win or lose --",
        "not a deeper path, NO path. The permit can only open 49.6-51.1 ms later,",
        "when the crystal-derived counter borrows. This is a structural property of",
        "the topology, not a claim that the parts are fast enough.",
        "",
        "FIX ROUND 4 ALSO CORRECTS THE FENCEPOST: preset 49 -> 50. ~BO asserts WHILE",
        "the count is zero and DOWN is low (SCLS122D p.2), i.e. after the Nth edge",
        "during the following low half-period -- one whole period earlier than round",
        "3's underflow-based N+1 reasoning. Preset 49 gave 48.5-49.5ms, not the",
        "50.0-50.5ms round 3 reported. Preset 50 gives 49.5-50.5ms:",
        "RATE_LIMIT_READY reads LOW for that long after every dose completion,",
        "regardless of that dose's own length:",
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
    ], X_NOTE, max(Y_NOTE4, y))

    y = note_block(sch, [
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
        "needs to add a fixed tail -- correct at every DIP-switch preset (296-1185 ms)",
        "with no re-derivation, where a rising-edge-triggered monostable sized for",
        "\"dose + guard\" would need re-sizing every time the preset changed.",
    ], X_NOTE, max(Y_NOTE5, y))

    y = note_block(sch, [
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
    ], X_NOTE, max(Y_NOTE6, y))

    y = note_block(sch, [
        "CONTROL-LOGIC DESIGN NOTES (full derivation: _place_control_logic()'s own",
        "docstring).",
        "",
        "FIX ROUND 4 -- READ THIS BEFORE CHANGING ANY TRIGGER ON THIS SHEET. The",
        "DOSE_ACTIVE latch's RESET input (DOSE_DONE_CLK) is a LEVEL, not a pulse:",
        "SCLS122D p.2 says ~BO is low WHILE the count is zero and DOWN is low, and",
        "GATED_STEP is frozen low the moment DOSE_ACTIVE clears -- so DOSE_DONE_CLK",
        "stays LOW for the WHOLE inter-dose interval and only rises at the next",
        "dose's parallel load. Consequence: between doses this latch is NOT latching.",
        "DOSE_ACTIVE_BAR is pinned HIGH, so DOSE_ACTIVE degenerates to NOT(SET_BAR)",
        "and follows DOSE_START_POS combinationally. Everything that keeps a dose from",
        "starting has to be TRUE ALREADY at the completion instant; nothing may rely",
        "on becoming true in response to it. That is the whole of round 4's critical",
        "fix (NOTE4), and it is the property a future change is most likely to break.",
        "",
        "STEP 9p (U208), 9t: the reset is now DOSE_END_N = DOSE_DONE_CLK AND ARM,",
        "so any stop (stall, PRIME, PURGE, park, the supervisor) ends a dose",
        "with steps still owed. Such a dose leaves the counter NON-ZERO, so",
        "DOSE_DONE_CLK stays HIGH and, once the gate reopens, this latch DOES latch",
        "between doses. Benign: the next DOSE_START_POS sets it as at any start, that",
        "pulse ends itself through DOSE_ACTIVE_BAR (below), PRESET_LOAD_N (EDGE_LOAD)",
        "reloads the counter so the abandoned count never resumes, and the rate latch",
        "is set 34 edges after the abandonment as after any dose end.",
        "",
        "THE DUAL PROPERTY AT DOSE START: every path that removes the start condition",
        "passes through DOSE_ACTIVE_BAR's own FALLING edge, which is the same edge",
        "that establishes the latch's hold -- so SET can never be released before the",
        "hold exists. This is why the rate latch is reset by DOSE_ACTIVE_BAR and NOT",
        "by PRESET_LOAD_N: the load pulse reaches SET_BAR in ~5 gate delays, while",
        "DOSE_ACTIVE_BAR only falls after that same load ripples through four cascaded",
        "borrow outputs -- roughly twice as long. Resetting the rate latch from the",
        "load pulse would have aborted every dose tens of ns after starting it.",
        "",
        "THE MID-DOSE RE-TRIGGER FIX: DOSE_START_POS = AND(AND(QUEUE_NOT_EMPTY,",
        "RATE_LIMIT_READY), AND(ARM, DOSE_ACTIVE_BAR)) -- the DOSE_ACTIVE_BAR term is",
        "load-bearing, not decoration. Without it, a queued burst longer than one dose",
        "(the limiter counted from dose START then: 250 ms against 800 ms) lets the rate",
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
        "THE DOSE_ACTIVE LATCH'S POWER-ON STATE (fix round 4 strengthens this from",
        "\"undefined but bounded\" to DETERMINED, without weakening the old argument,",
        "which still stands on its own): POR clears the dose down-counter to 0000 and",
        "GATED_STEP is LOW (ARM is LOW), so DOSE_DONE_CLK is LOW, so DOSE_ACTIVE_BAR",
        "is HIGH, so DOSE_ACTIVE = DOSE_START_POS = 0 because ARM = 0. There is no",
        "undefined latch state to bound at cold power-up. THE INDEPENDENT ARGUMENT,",
        "still true and still the one to rely on if a part behaves unexpectedly:",
        "ARM = AND(ARM_SW, PRIME_RAW, PURGE_RAW) reads LOW at cold power-up regardless",
        "of DOSE_ACTIVE's own state (ARM_SW is pulled to GND with no producer yet, per",
        "spec Sec.6.2.1's own power-up-in-FAULT posture) -- so GATED_STEP = AND(STEP_",
        "CLK, ARM, DOSE_ACTIVE) stays LOW no matter what DOSE_ACTIVE reads, and no STEP",
        "pulse -- therefore no rotor motion -- can occur.",
        "",
        "CORRECTED AT TASK 9c. This note used to read: the witness pulse (DOSE_PULSE)",
        "\"is the SUPERVISOR's own encoder-confirmed signal (design spec Sec.6.1)\".",
        "That was false in two ways and it is where the defect Task 9c exists to fix",
        "was first written down. It was not encoder-confirmed: as built through Task 9,",
        "DOSE_PULSE originated at MCU pin PB10 and reached the witness mux through two",
        "74HCT04 stages, so a supervisor that simply lowered PB10 on schedule forged a",
        "complete, well-formed dose pulse with the rotor stationary. And it was not the",
        "supervisor's to own at all: spec Sec.4.3 requires the supervisor's driver to be",
        "PHYSICALLY DISCONNECTED from the line in the armed state. DOSE_PULSE is now",
        "produced on THIS sheet by _place_witness(), from the encoder's own A/B/Z",
        "channels, with no MCU pin on any net in its path -- see NOTE10.",
        "",
        "A spurious power-on DOSE_ACTIVE=1 still cannot produce a dose: it self-corrects",
        "within one STEP_CLK period (1.5 ms) of arming, once ARM=1 lets the POR-cleared",
        "down-counter run and immediately underflow. It cannot produce a witness pulse",
        "either, but for a different reason than the retracted text gave: DOSE_PULSE now",
        "rises only on a confirmed ENCODER transition (MOVED), and a rotor that has not",
        "turned produces none.",
    ], X_NOTE, max(Y_NOTE7, y))

    y = note_block(sch, [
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
        "FIX ROUND 4 INDEX (see NOTE4 and NOTE9 for the reasoning):",
        "  1. CRITICAL. The rate limiter's RESET is now the LEVEL DOSE_ACTIVE_BAR,",
        "     which is also the rate counter's ~LOAD -- so RATE_LIMIT_READY is LOW",
        "     from dose START and DOES NOT TRANSITION at dose completion. Round 3",
        "     generated it downstream of the same edge it had to beat, through a",
        "     monostable, and the blocking path lost to the permitting one (NOTE4).",
        "  2. The saturating UP gate forces GATED_UP to its IDLE-HIGH state when the",
        "     queue is full, not LOW -- satisfying SCLS122D note B, and removing a",
        "     spurious UP edge the round-3 AND manufactured every time the queue",
        "     decremented from 15 (NOTE9).",
        "  3. The queue's DOWN pin is PRESET_LOAD_N, a real idle-HIGH pulse, not",
        "     DOSE_DONE_CLK, which is a level held LOW between doses (NOTE9).",
        "  4. The QUEUE_OVERFLOW latch is cleared by POR, so it cannot come up",
        "     spuriously set (NOTE9).",
        "  5. Rate-limit preset 49 -> 50: ~BO asserts WHILE count==0 and DOWN is low,",
        "     one period earlier than round 3's underflow fencepost assumed (NOTE4).",
        "  6. QUEUE_OVERFLOW_CLR_N declared as contract net 23, consumed.",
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
        "_place_preset_readback()), and QUEUE_OVERFLOW_CLR_N (pulled to +5V,",
        "idle=not-clearing, _place_queue_guard() -- contract net 23 as of fix round 4,",
        "ratified by the spec and plan, no longer merely proposed). All four are",
        "weak (100k) and will be overpowered trivially once Task 9's real push-pull",
        "outputs exist, same precedent set by gen_juicer_interface.py's own defensive",
        "pull resistors on DOSE_PULSE/CFG_PULSE.",
        "",
        "PART SUBSTITUTIONS, no installed KiCad symbol for the brief's exact class",
        "(named plainly, not smoothed over): 74HC40103 -> four 74HC193",
        "(_place_down_counter()); 74HC08/74HC32 -> 74LS08/74LS32 root symbols, Value-",
        "overridden (_place_control_logic()). 74HC165 (_place_preset_readback())",
        "needed NO substitution -- it is itself a real, installed, extends-free part.",
    ], X_NOTE, max(Y_NOTE8, y))

    y = note_block(sch, [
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
        "place: that would be feedback, not detection). That part is unchanged and",
        "was right. Dropping a request beyond the depth is acceptable and recordable;",
        "losing the other fifteen is not.",
        "",
        "FIX ROUND 4 -- SUPPRESS THE EDGE, DO NOT PULL THE LINE LOW TO DO IT. Round 3",
        "wrote GATED_UP = AND(REWARD_EDGE_N, QUEUE_ROOM), which forces UP LOW at count",
        "15 and defended that with \"a constant level never produces a spurious edge\".",
        "Two things are wrong with it:",
        "  (1) SCLS122D p.4 note B, verbatim: \"When counting up, count-down input must",
        "      be high; when counting down, count-up input must be high.\" Count 15 is",
        "      exactly the state a legitimate decrement on DOWN fires from. The",
        "      datasheet constrains the LEVEL, not edge behaviour, and its own logic",
        "      diagram (p.3) shows UP and DOWN feeding shared steering gates ahead of",
        "      every flip-flop -- \"no spurious edge\" does not answer it.",
        "  (2) The level was not constant. QUEUE_ROOM is live, so the moment a",
        "      decrement took the count 15 -> 14 the AND turned that rise into a",
        "      RISING EDGE ON UP, re-incrementing straight back to 15. Once saturated",
        "      the round-3 queue could never come down: the guard gate manufactured",
        "      the very edge its own note said a constant level could not produce.",
        "",
        "THE FIX, one gate: GATED_UP = NAND(QUEUE_ROOM, REWARD_COUNT_P) (Step 9t), taking the",
        "active-HIGH shaped edge from the reward monostable's OWN Q pin (previously",
        "no_connect) rather than inverting ~Q, so nothing ever combines Q with ~Q.",
        "  room  (QUEUE_ROOM=1): GATED_UP = NOT(REWARD_COUNT_P) -- idles HIGH, the waveform",
        "        the UP pin saw before any of this guarding existed.",
        "  full  (QUEUE_ROOM=0): GATED_UP = 1, the IDLE level. Edge suppressed AND",
        "        note B satisfied, which is the whole point.",
        "  15 -> 14 with no request in flight: NAND(0,0)=1 becomes NAND(1,0)=1. NO",
        "        TRANSITION. Defect (2) is structurally gone, not merely unlikely.",
        "",
        "THE SAME NOTE-B READING APPLIES TO THIS COUNTER'S OTHER CLOCK PIN, and round",
        "4 fixes that too: DOWN was DOSE_DONE_CLK, which is a LEVEL held LOW for the",
        "whole inter-dose interval (~BO is low WHILE the count is zero and DOWN is",
        "low -- SCLS122D p.2 -- and GATED_STEP is frozen low once DOSE_ACTIVE clears),",
        "so every reward edge counted UP with DOWN held LOW. DOWN is now PRESET_LOAD_N,",
        "the dose-start pulse: idles HIGH, one pulse per dose, decrementing on its own",
        "trailing edge. See _place_queue_counter().",
        "",
        "THE LATCH: an overflow-event monostable triggers on REWARD_COUNT_P's own rising",
        "edge, but ONLY while QUEUE_ROOM is LOW -- using the 74123 family's own native",
        "trigger qualification (B triggers on a rising edge only while A is LOW),",
        "needing no extra gate to tell \"a real rejected request\" apart from \"the queue",
        "merely happens to be full right now\". Its output SETS a NAND latch;",
        "QUEUE_OVERFLOW (the SAME contract net fix round 1 already established) now",
        "stays HIGH until explicitly cleared, not until the next queue-draining dose",
        "happens to bring the count back under 15.",
        "",
        "QUEUE_OVERFLOW_CLR_N IS NOW CONTRACT NET 23, RATIFIED -- round 3 flagged the",
        "need and refused to invent the net; the spec and plan took it. Active-LOW",
        "(the polarity is in the name deliberately -- this is exactly the class of",
        "signal that inverts silently), produced by Task 9, idling HIGH so a hung or",
        "absent supervisor leaves the fault STANDING rather than silently clearing it.",
        "This sheet declares it as consumed (CONTRACT_NETS 12 -> 13) and still pulls",
        "it to +5V locally only because Task 9 does not exist as a file yet; the pull",
        "direction IS the ruled idle state, not a placeholder guess.",
        "",
        "FIX ROUND 4 -- THE LATCH NOW COMES UP CLEARED, AND THAT IS AN ENGINEERED",
        "PROPERTY, NOT AN ARGUMENT. As built in round 3 this was two bare NAND gates",
        "with no CLR, not reached by POR, both control inputs idling HIGH and no",
        "ordering between them: genuinely undetermined at power-on. The consequence",
        "was bounded (QUEUE_OVERFLOW feeds nothing that can cause a dose) but nobody",
        "had made that argument, and a fault indicator that can come up spuriously set",
        "trains people to ignore it -- which destroys the value of latching it at all.",
        "So the latch is brought under POR rather than argued around:",
        "  OVERFLOW_RESET_N = AND(QUEUE_OVERFLOW_CLR_N, POR_N)",
        "asserted LOW if EITHER the supervisor is clearing or the power-on pulse is",
        "active. POR_N is the shared Schmitt package's own sixth inverter (tied off",
        "until this round), inverting the already-de-glitched POR so POR and POR_N",
        "are exact complements at ONE threshold crossing rather than two.",
        "WHY IT RESOLVES: the only signal that can fight the reset is the SET input,",
        "a ~10us monostable pulse, against a ~27-58ms POR. Even powering up mid-pulse,",
        "SET is inactive four orders of magnitude before POR releases, so the state",
        "POR leaves behind is the cleared one.",
        "THE RATE-LIMIT LATCH WAS CHECKED FOR THE SAME GAP and does not have it: its",
        "SET input is the rate counter's ~BO, and that counter IS POR-cleared to 0000",
        "with its ~LOAD inactive, so ~BO pulses on the first STEP_CLK low phase and",
        "RATE_LIMIT_READY comes up HIGH deterministically within 1.5 ms of POR release.",
        "Correct (there is no previous dose to be separated from) and reached by a",
        "real set path, not by an undefined latch landing the right way up.",
    ], X_NOTE, max(Y_NOTE9, y))

    y = note_block(sch, [
        "TASK 9c -- THE WITNESS COMES FROM THE ENCODER, NOT THE SUPERVISOR.",
        "(FIX ROUND 2: the dose must now START at the index, and PRIME/PURGE put it",
        "there. Commissioning requirement 2 -- set the encoder zero to the rotor's rest",
        "angle -- IS RETIRED. See _place_witness()'s own docstring for the full",
        "derivation, and read the retraction below before acting on any older copy of",
        "this note.)",
        "",
        "DOSE_PULSE is produced on this sheet (_place_witness(), row 18) from the rotor",
        "encoder's own A, B and Z channels. NO MCU PIN SITS ON ANY NET IN THAT CHAIN.",
        "That is what design spec Sec.4.3 means by \"the supervisor's driver is",
        "physically disconnected\" in the armed state, and what Sec.6.1 now defines.",
        "As built through Task 9 it was not true: DOSE_PULSE started at MCU pin PB10.",
        "",
        "THE ONE QUANTITY THIS STAGE MEASURES is v, the number of commanded STEP pulses",
        "since the rotor last crossed the index. Two cascaded 74HC193 hold it: they",
        "count STEP up and are reloaded to zero by the index's RISING EDGE, shaped into",
        "a one-STEP-wide pulse by IDX_TICK so that ~LOAD is never driven by a level.",
        "Everything below is two thresholds on that number, plus one question asked",
        "once per dose: WAS v ZERO WHEN THE DOSE STARTED?",
        "",
        "HOW THE PULSE IS MADE:",
        "  RISES  on the first quadrature transition after the dose starts. ENC_XOR =",
        "         A XOR B changes on all 4R transitions per revolution; ENC_REF samples",
        "         it at DOSE_ACTIVE's rising edge (rotor stationary, no race); the first",
        "         time they differ, MOVED latches and sets the pulse. If NO transition",
        "         ever comes -- dead drive, open coil, seized head, unplugged encoder --",
        "         v reaching 96 forces MOVED instead, so the line is HIGH in 142 ms",
        "         and the failure is never reported as silence.",
        "  FALLS  when THIS DOSE STARTED AT THE INDEX (HOMED) AND the sequencer has",
        "         issued every commanded step AND the rotor crossed the index within",
        "         the last 96 commanded steps AND no stall is latched. All four are",
        "         latched LEVELS ANDed in one NAND4, so the falling edge does not depend",
        "         on which of the last step and the final index crossing arrives first --",
        "         they land within one index width of each other on every healthy dose,",
        "         and a circuit that had to order them would race on every delivery.",
        "  HOLDS  HIGH whenever v cannot be brought back under 96, whenever 223 commanded",
        "         steps pass without a crossing (STALL latches, which blocks the fall",
        "         across the counter's own wrap), or whenever the dose did not begin at",
        "         the index. WITHIN A DOSE THE STALL LATCH CAN ONLY SET, so a trip",
        "         anywhere in a dose disqualifies that dose whatever the rotor does",
        "         afterwards. It clears at POR, or while a human holds PRIME or PURGE --",
        "         the one action that shows the head turns. Clearing it on the index was",
        "         tried and is WRONG: a rotor at 3/4 speed trips and clears it once per",
        "         revolution and lands the clearing crossing on the last step,",
        "         certifying 3 of 4 revolutions.",
        "",
        "THE INDEX PARK (FIX ROUND 2) -- WHY PRIME AND PURGE NOW KEEP RUNNING FOR UP TO",
        "ONE MORE REVOLUTION AFTER YOU LET GO. This is deliberate and it is not a bug.",
        "PARK is an SR latch set for as long as either button is held and cleared by the",
        "next index crossing, and it is OR'd into the PRIME/PURGE step bypass, so the",
        "head always stops ON THE INDEX from any release point. ARM stays LOW for the",
        "whole park (the witness line therefore reads FAULT throughout, per NOTE6, and no",
        "queued dose can start on top of it). If the encoder never answers, the 223-step",
        "stall trip clears PARK instead: at most 330 ms more priming, and a latched",
        "stall to report it. AT MOST ONE REVOLUTION -- 296 ms, 50 uL (spec Sec.5.2's own",
        "head geometry) -- INTO A LINE THAT IS BEING PRIMED ANYWAY. Do not add a",
        "\"stop immediately\" override without reading the closure below.",
        "",
        "WHY 96 AND 223. An honest revolution is EXACTLY 200 commanded steps between",
        "index crossings (spec Sec.5.2: one revolution = 200 steps; the index fires once",
        "per revolution, whatever the PPR). A LOST revolution is 400. The trip therefore",
        "belongs in (202, 400): 223 sits 10% above the honest figure and 44% below a",
        "lost one, counted in crystal-clocked steps, with no component tolerance in it.",
        "96 is the companion threshold WD_HI's own Q3 gives for free at that trip.",
        "(THEY SIT 32 STEPS HIGHER -- 128 and 255 -- WHENEVER THE COUNTERS HAVE BEEN",
        "CLEARED RATHER THAN LOADED, i.e. at power-up and after either panel button, ",
        "because MR clears to 0000 instead of the (h=2, 0) preset an index crossing",
        "loads. That is deliberate: 255 is exactly the allowance a park needs to reach an",
        "index at most 200 steps away, whatever the previous fault left v at.)",
        "",
        "AND A THIRD THRESHOLD, ADDED AT FIX ROUND 3: v >= 192, WD_HI's own Q3.Q2.Q1.",
        "BELOW IT A CROSSING IS NOT A REVOLUTION MARK. Round 2 bounded the gap between",
        "crossings from ABOVE only, so a rotor that jammed near the index and merely RANG",
        "there produced a Z edge per swing, every one of them reloaded the watchdog, and",
        "a dose that delivered NOTHING was certified -- from an oscillation of 0.135 deg,",
        "one thirteenth of a full motor step, at every N. And ignoring an early crossing",
        "is not enough either: a ring simply waits for the floor. So a crossing arriving",
        "with 32 <= v < 192 DURING A DOSE latches the stall. THE ARMING THRESHOLD IS",
        "32, from WD_HI's Q2 OR Q3, and not the 96 its Q3 gives free: a ring emits TWO",
        "edges per cycle and at 96 they can STRADDLE the band (measured: 5 Hz, +-0.45",
        "deg, edges at v = 83 and v = 200, certified). One OR gate closes that family.",
        "THE COMPLETION TEST ALSO HAS A DEADLINE NOW. The watchdog is clocked by",
        "STEP OR (STEP_CLK AND DOSE_PULSE), so it keeps counting while the witness line",
        "is still HIGH: 'late, not absent' is bounded at 223 steps rather than for ever.",
        "",
        "THE CLOSURE: HOMED gives v = 0 at the dose start, and the rotor cannot be AHEAD",
        "of the index. Nor can it be BEHIND it (Task 9d Step 8g): NEAR arms the direction",
        "samplers from the moment the rotor is in the window until channel B moves forward",
        "with Z LOW, so the only way from in the window to behind it -- across its lower",
        "A/B boundary, backwards -- latches the stall, however long the rotor dwelt first",
        "(to within the sub-count residual: a rest with Z LOW in the count holding an index",
        "edge, left by a PRIME's park, a PURGE's park, a settle or the approach from above",
        "with NEAR clear, then a creep into Z of under a count that no sampler sees: P-INDEX;",
        "GL refuses it, Step 9n Part 1b).",
        "So the rotor starts the dose AT the index, and if fewer than N HONOURED crossings",
        "then happened during the dose, v at the last commanded",
        "step is at least 223 - 23N -- 200, 177, 154, 131 and 108 steps for N = 1..5 --",
        "all above 96, so the fall is blocked. And no MORE than N can happen, because",
        "every honoured gap is at least 192 steps and 192(N+1) > 200N. A dose that falls",
        "therefore turned EXACTLY N revolutions: 0% under-delivery at every preset spec",
        "Sec.4.2 allows, with one revolution of margin beyond. AT N >= 6 THIS ARGUMENT",
        "DOES NOT CLOSE -- widening Sec.4.2's 1-4 bound means revisiting it.",
        "ROUND 2 DERIVED 'AT MOST N' FROM 'THE ROTOR CANNOT OUTRUN THE STEP TRAIN', WHICH",
        "IS INVALID: that bounds net ROTATION, and crossings are not monotone in it.",
        "",
        "WHAT SLIP THIS TOLERATES, IN NUMBERS. PER REVOLUTION the gap between crossings",
        "may run from 200 to 223 commanded steps: 23 steps, 11.5% of a revolution,",
        "41.4 deg of shaft, 34 ms. That is a LAG budget, not a lost-motion budget -- and",
        "lag is forgiven completely, because STEP stops at the last commanded step and v",
        "freezes, so a rotor that settles its lag out and crosses during the tail still",
        "completes, LATE. Across a 4-revolution dose the lag may grow 23 steps in each of",
        "the four (92 steps, 166 deg) and the dose still completes. WHAT IS TOLERATED AT",
        "ZERO IS PERMANENT LOST MOTION, because lost motion IS under-delivery: one lost",
        "full step is 1.8 deg, 0.5% of a one-revolution dose. A stepper holds sync (lag",
        "inside the pull-out angle, ~2 full steps -- an EIGHTH of the budget above) or",
        "pulls out and loses a whole electrical cycle (4 steps, 2% of a revolution), in",
        "which case the dose really is short. TASK 16 SHOULD MEASURE HOW MUCH THE LAG",
        "GROWS WITHIN ONE REVOLUTION at worst-case charge, against 34 ms -- not whether",
        "it loses steps. Spec Sec.5.1's torque margin is still unmeasured.",
        "THE FLOOR COSTS SOME OF THAT BUDGET ON THE OTHER SIDE, and the number is",
        "measured, not estimated: the gap may be as short as 193 steps, so the rotor's",
        "LAG MAY SWING BY 7 COMMANDED STEPS WITHIN ONE REVOLUTION and no more. That is",
        "three times a 1.8 deg hybrid's pull-out angle, so a rotor that stayed in sync",
        "cannot exceed it; one that did not, did not deliver.",
        "",
        "THE ENCODER (Step 9n): the Boxer 9QX's own, fixed at 200 PPR, so nothing is",
        "programmed at commissioning. Onset detection granularity is one quadrature count",
        "= 90/R degrees, 0.45 deg here, a quarter of a motor step; the floor is 96 PPR.",
        "The first transition therefore comes inside the first commanded step.",
        "",
        "ITS INDEX WIDTH IS NOT STATED BY BOXER. This stage was designed on one count.",
        "No width certifies a dose that did not happen (simulated, 1 count to half a turn),",
        "but past one or two counts a stop ring costs the next dose. U201 can cut a window",
        "of 2-4 counts down to one: see the INDEX GATE note beside it. MEASURE FIRST.",
        "",
        "RETRACTED AT FIX ROUND 2 -- REQUIREMENT 2, \"ZERO POSITION SET TO THE ROTOR'S",
        "REST ANGLE\". Do not perform it and do not reinstate it. Round 1 asked for the",
        "index to lie within the 173 deg preceding the rest angle (p < 0.48) and called",
        "that self-verifying because a unit outside the band faults. It is not: INSIDE",
        "the band a rotor that stalls two steps after its one index crossing was",
        "certified as a complete dose, 46.5% short at N = 1 and 11.6% at N = 4. The fault",
        "outside the band was visible; the mis-certification inside it was not. The park",
        "above replaces the requirement entirely -- the ROTOR is moved to the INDEX, so",
        "the encoder's zero may sit anywhere on the circle and cancels out of every",
        "statement this stage makes.",
        "",
        "OPERATIONAL CONSEQUENCES, stated because they are real behaviour changes:",
        "A PURGE RUNS THE HEAD BACKWARDS FOR THE WHOLE OF ITS PARK (fix round 3). DIR is",
        "NOT(PARK_REV), not NOT(PURGE_ACTIVE): round 2 returned DIR to the dose direction",
        "at the button's release while the park was still running, delivering up to 50 uL",
        "FORWARD and uncounted into a line the operator had just emptied.",
        "THE DOSE AFTER A FAULTED DOSE CANNOT BE CERTIFIED either, until a PRIME parks",
        "the head: a fault leaves IDX_TICK clear, so HOMED reads LOW. ONE PRIME, HOWEVER",
        "BRIEF, IS ALWAYS ENOUGH (fix round 3): pressing either button zeroes the",
        "watchdog, which drops a stale HIGH line immediately and gives the park that",
        "follows its full allowance. Round 2 could strand the box here on a short tap.",
        "THE FIRST DOSE AFTER A POWER-ON, WITH NO PRIME, CANNOT BE CERTIFIED. POR clears",
        "IDX_TICK, so HOMED reads LOW: at power-up the rotor's phase genuinely is unknown",
        "and the board says so rather than guessing. PRIME once (the start-of-session",
        "operation anyway) and it parks, and every dose after that is judged normally.",
        "Holding PRIME or PURGE DURING a dose also clears HOMED, so a dose whose rotor",
        "was moved uncounted mid-flight cannot be certified either.",
        "",
        "WHAT IT STILL DOES NOT CERTIFY: volume. The claim is that the rotor turned N",
        "revolutions; spec Sec.5.2's geometry is what converts that to microlitres, and",
        "a collapsed tube or a dry reservoir turns the rotor exactly as well as juice",
        "does. Sec.6.2's air sensor and Sec.6.3's float switch cover that, not this.",
        "Nor a rotor turned BY HAND with the drive off: every bound here rests on the",
        "rotor being unable to lead the commanded phase, which holding current gives and",
        "no gate on this sheet can. The 192-step floor BOUNDS that one at 4% of a",
        "revolution -- a bigger hand turn faults the next dose -- but does not remove it.",
        "A ROTOR THAT STARTS THE DOSE BEHIND THE INDEX WINDOW WITH HOMED TRUE -- settled",
        "back between doses, or left there by a PURGE's last step -- and then creeps in",
        "late WAS certified one revolution short, until Task 9d Step 8g. CLOSED: NEAR (one",
        "74HC74, set while Z is HIGH, cleared only by channel B moving forward with Z LOW)",
        "keeps the samplers armed so the backward exit that puts it there latches the",
        "stall. EVERY PURGE THAT LEAVES THE ROTOR BEHIND THE WINDOW NOW LATCHES STALL, and",
        "a PURGE whose hold passes the index usually ends WITHOUT ITS PARK, STALL latched,",
        "the head where the button was let go; the PRIME that always follows a PURGE",
        "clears it. NEAR set at power-up can latch STALL at power-on; a PRIME clears it.",
        "",
        "A FOURTH CHECK, ADDED AT FIX ROUND 4: THE ROTOR'S DIRECTION, READ OFF A AND B.",
        "Rounds 1-3 all asked WHEN the rotor reached the index. A crossing has no sign, so",
        "a rotor crossing the index every ~200 commanded steps without going anywhere puts",
        "exactly the evidence there that a real revolution does -- and no threshold can",
        "separate them, because the acceptance band IS the lag budget. Four 74HC74 units",
        "now sample each encoder channel on the OTHER channel's edges (A and B never change",
        "together, so it is race-free), covering all four quadrature boundaries; a BACKWARD",
        "transition while a dose runs or the witness line is HIGH, and no park is running,",
        "latches the stall. TASK 9d STEP 8f added 'a dose runs' (REV_ARM_EN = DOSE_PULSE OR",
        "DOSE_ACTIVE, the last spare 74HC32 unit): the line rises ON the dose's first",
        "transition, so until then that one was never sampled, and a first count backwards",
        "out of the window, re-entered late, was certified having turned nothing. TASK 9d",
        "STEP 8g adds 'or NEAR is set' -- the rotor in the index window, or above it short",
        "of channel B's first forward edge (REV_ARM_EN = DOSE_PULSE OR DOSE_ACTIVE OR",
        "NEAR) -- so a rotor that gets behind the window between doses is seen. Z's LEVEL",
        "reaches only this arming term, which can only add refusals; C1's rule is amended",
        "to say so, and tests/test_witness_logic.py walks the graph to check it.",
        "The index window's edges are taken to be count boundaries: a ring that",
        "never crosses one produces no index edge at all, and one that does is seen. ALL",
        "FOUR SAMPLERS ARE NEEDED because which boundary the index sits on is set by the",
        "encoder's own zero, which this board cannot read -- measured, one- and",
        "two-sampler versions certify rings at some zero settings and not others.",
        "THE PRICE, STATED: the samplers fire on ONE quadrature count of backward shaft",
        "motion -- 0.45 deg at the 9QX's 200 PPR -- so a dose that",
        "DID deliver is refused if the shaft gives a full count back while the samplers",
        "are armed -- its first transition included, since Step 8f. A rotor in sync does",
        "not: its instantaneous velocity goes negative only when its oscillation's peak",
        "speed exceeds the commanded speed, measured at 1.07 full",
        "motor steps of amplitude at 100 Hz. TASK 16 SHOULD MEASURE THE ROTOR'S VELOCITY",
        "RIPPLE at worst-case charge.",
        "(The AMT112S could be reprogrammed to fewer counts if this refused good doses. The",
        "9QX's encoder cannot: 200 PPR is the only setting, twice as forgiving as before.)",
        "",
        "FIX ROUND 5 -- THE RACE ROUND 4 LEFT, AND IT RESOLVED THE OTHER WAY.",
        "Round 4 wrote here that \"the stall trip and the completion reset race by roughly",
        "one counter-load time\" and asked Task 16 to scope it. The counter load is on the",
        "RESET side: a backward entry into the index window is THREE devices from",
        "IDX_FRESH and SIX from STALL_N, so the reset arrives 26 ns first at datasheet",
        "typicals and 84 ns first at the -40..+85 C maxima. DOSE_PULSE's ~RD took a 26 ns",
        "LOW glitch against a 20 ns guaranteed minimum pulse width and the dose was",
        "CERTIFIED having turned 0.0001 revolutions. Measured on a delay-annotated model",
        "of this same netlist: 18 of 600 ring configurations.",
        "WHAT CLOSES IT: the completion gate's freshness term is now IDX_FRESH_SYNC, two",
        "74HC74 stages clocked by WD_CLK, so it cannot rise until the second step-clock",
        "edge after the crossing -- a step after the stall latch has settled. The",
        "ordering is structural, not a margin: it holds at datasheet typ, at max, and at a",
        "uniform 12 ns per device. Cost one 74HC74 package (project 44 -> 45, this stage",
        "17 -> 18). THE FALL IS NOW UP TO 3 ms LATER than the crossing that causes it; the",
        "RISE is unchanged, because MOVED's ~SD still reads the RAW IDX_FRESH.",
        "TASK 16 SHOULD STILL SCOPE IT, but as a confirmation rather than an open",
        "question: jam the head with the rotor resting just past the index window's far",
        "edge, at N = 1, and confirm DOSE_PULSE never falls and never shows a runt.",
    ], X_NOTE, max(Y_NOTE10, y))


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
        find_max_refs(INTERFACE_SCH.read_text(), RETIRED_REFS["interface"]),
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
    _place_witness(sch, refs)                 # Task 9c
    _place_hold_timer(sch, refs)              # Step 9e -- last, so no earlier ref moves
    _place_damping_diodes(sch, refs)          # Step 9e fix round 1 (M-3) -- after it
    _place_taps(sch, refs)                    # plan 2026-11-07 Task 9 -- last, likewise
    _place_index_gate(sch, refs)              # Step 9n -- references from its own block
    _place_encoder_inputs(sch, refs)          # Step 9n fix round 1 -- the same block
    _place_gl(sch, refs)                      # Step 9n Part 1b -- the same block
    _place_stall_hold(sch, refs)              # Step 9p (BL-45) -- the same block
    _place_request_hold_off(sch, refs)        # Step 9t fix round 2 (R-L111) -- the same block
    _place_annotations(sch)

    lock_unit_footprints(sch)       # Task 11: every unit carries its footprint
    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """Confirms every CONTRACT_NETS entry actually appears as a genuine
    `(global_label "...")` in the RENDERED output, before main() writes it to disk --
    identical purpose and pattern to every sibling generator's own self_check().

    TASK 9c adds the second half: no label on this sheet may end in `_MCU`. The
    supervisor MCU is on sensors.kicad_sch and every net it touches there carries that
    suffix, so this is the sheet-side half of "no MCU pin anywhere in the DOSE_PULSE
    path" -- the mirror of gen_juicer_sensors.py's own FORBIDDEN_NETS check. Neither
    check IS the welfare property (tests/test_netlist.py proves that by transitive
    reachability through the exported netlist, which is what a name check cannot do);
    they are the cheap structural guards that make an accidental violation loud at
    generation time instead of at review time."""
    present = set(_GLOBAL_LABEL_RE.findall(rendered))
    missing = CONTRACT_NETS - present
    assert not missing, (
        f"CONTRACT_NETS declares {sorted(missing)} but no (global_label \"...\") with "
        f"that exact text appears anywhere in the rendered output -- this generator's "
        f"own claim about what it produces does not match what it actually wrote"
    )
    mcu_labels = sorted(n for n in present if n.endswith(FORBIDDEN_LABEL_SUFFIX))
    assert not mcu_labels, (
        f"{mcu_labels} appear as (global_label \"...\") on the sequencer sheet -- every "
        f"net whose name ends in {FORBIDDEN_LABEL_SUFFIX!r} is a supervisor-MCU net, and "
        f"this sheet carries STEP, DIR and the whole DOSE_PULSE generation chain. No MCU "
        f"pin may sit on any net here (design spec Sec.4.3)"
    )


def main():
    sch, refs = build()
    rendered = sch.render(paper="A2")
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "sequencer.kicad_sch"
    sch_path.write_text(rendered)
    write_project(OUT.parent / "juicer.kicad_pro")
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    return refs


FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"                    # BAT54 (1 A, 2 NC, 3 K)


def _place_damping_diodes(sch, refs):
    """STEP 9e FIX ROUND 1 (review 1, M-3; ruling R-L57): the power-down damping diode
    Nexperia's 74HC123 data sheet recommends for a large C_EXT (Rev 10, Sec.12.3, Fig 15:
    "A large capacitor CEXT may cause problems when powering-down ... the capacitor
    discharging through the input protection diodes ... use a damping diode (DEXT)
    preferably a germanium or Schottky type"). Fig 15 draws D_EXT across R_EXT: anode on
    nREXT/CEXT, cathode on VCC. Fitted on the two large timing capacitors on this sheet:
    the hold timer's 270nF (HOLD_RCB) and the QUIET guard's 220nF (GUARD_PULSE_RCB). The
    edge/load package's 1nF shapers are not large and get none.

    Part: Nexperia BAT54,215 (BAT54 series product data sheet Rev. 5, 5 October 2012):
    SOT23, pin 1 anode, pin 2 not connected, pin 3 cathode (Table 2); VR 30 V, IF 200 mA,
    IFSM 600 mA (square wave, tp < 10 ms; Table 5); VF <= 320 mV at 1 mA (Table 7). Placed
    with the stock Diode:BAT54W symbol, whose pins are the same 1 A / 2 NC / 3 K, on a
    SOT-23 footprint.

    THE COST, stated rather than left for the bench: a reverse-biased Schottky across R_EXT
    leaks from +5V into the timing node and adds to R_EXT's charging current. Table 7 bounds
    IR at 2 uA (VR 25 V, 25 C); Fig 2's typical curve is ~0.3-0.5 uA at 1-5 V and 25 C,
    tens of uA at 85 C. Against the 820k timer's few-uA charging current that shortens the
    hold tail by roughly 10 % at 25 C and more as it warms. ACCEPTED (ruling R-L58): the
    tail has two jobs -- keep HOLD LOW through an operation (longer than the ~12 ms
    retrigger time plus the longest STEP pause in one) and never exceed ~100 ms
    (VBAT_REST_MS, heat) -- and a shorter tail harms neither. Spec Sec.12's hold row passes
    a cold tail of 65-100 ms and, at the thermal row's hot soak, a tail >= 30 ms with HOLD
    LOW through a 4-revolution dose and a >= 10 s PRIME. FALLBACK, only if that hot row
    fails: a lower-leakage damping diode. The guard's 220nF window shortens the same way and
    is re-checked hot before the air sensor is fitted (spec Sec.6.4 precondition (g)).
    Placed LAST on this sheet so no earlier reference moves.
    """
    out = {}
    for key, rcb_net, x, y in (
            ("hold", "HOLD_RCB", X_MONO_GUARD - SAT_DX, Y_MONO_GUARD + GRID(30.48)),
            ("guard", "GUARD_PULSE_RCB", X_MONO_GUARD - SAT_DX,
             Y_MONO_GUARD + SAT_DY * 3 + GRID(20.32))):
        ref = sch.next_ref("D")
        pins = sch.place("Diode", "BAT54W", ref, "BAT54,215", x, y, footprint=FOOTPRINT_SOT23,
                         extra_props={"Description": "74HC123 power-down damping diode "
                                                     "(Nexperia Rev 10 Sec.12.3, Fig 15)"})
        for pnum, net in (("1", rcb_net), ("3", "+5V")):
            px, py = pin_pos(x, y, pins[pnum])
            sch.label(net, px, py)
        px, py = pin_pos(x, y, pins["2"])
        sch.no_connect(px, py)
        out[key] = ref
    refs["damping_diodes"] = out


# PLAN 2026-11-07 TASK 9: the tap buffer. Beside the control-logic row whose two nets it taps
# (STEP is the row's OR unit 1, ARM_GATE_X its AND unit 3), clear of that row's last package
# (X_OR_QUEUE_EMPTY) and its decoupling capacitor.
X_TAP_BUF, Y_TAP_BUF = GRID(266.7), Y_ROW4
TAP_DY = GRID(15.24)                  # the 74LVC3G34 symbol's unit body is 12.7 mm tall
FOOTPRINT_SM8 = "Package_SO:SSOP-8_2.95x2.8mm_P0.65mm"   # TI DCT (SM8), DCT0008A
TAP_BUF_VALUE = "SN74LVC3G34DCTR"


def _place_taps(sch, refs):
    """PLAN 2026-11-07 TASK 9: two one-way taps into the supervisor MCU -- `STEP`, which it
    counts as revolutions (TIM3_ETR on PD2), and the hardware ARM gate's own output
    `ARM_GATE_X` = AND(RUN_PERMIT, PARK_N, STALL_N) (_place_control_logic(); STALL_N since Step 9p,
    _place_stall_hold()), so it reports `armed` from
    the real gate (plan reading R1). Both are units of ONE triple buffer here, on the sheet that
    owns the nets: STEP is in gen_juicer_sensors.py's FORBIDDEN_NETS and must stay there, and
    ARM_GATE_X never leaves this sheet. The supervisor's sheet takes STEP_TAP and ARM_GATE_TAP
    through a 1k series resistor each (gen_juicer_sensors.py _place_taps_in()).

    WHY A NEW PART AND NOT A SPARE UNIT. The survey of spare units as built after Step 8g
    (every unit whose outputs carry no net): on this sheet, only the overflow package's second
    74HC123 unit, a monostable; on the interface sheet, four inverting units of its input
    Schmitt (SN74HCT14D, units 3-6). The four inverters would make two non-inverting taps, but
    (a) they are on the interface sheet, so STEP and ARM_GATE_X would cross to it and the
    contract nets would be made there, not beside the nets they tap; (b) that package is
    already in tests/test_witness_logic.py's model (its unit 2 is NEAR's ENC_Z_N), so the tap
    device could not stay out of it; (c) they run from +5V, and a 33k/47k down-shift's ~19k
    source impedance against the 25-55k internal pull-down firmware Task 14 wants on PB14
    (DS12991 Rev 6 Table 48, RPD) would pull a HIGH as low as ~1.5 V, under VIH = 0.7 VDD.
    So no spare can serve, and the plan's fallback is taken: one 3-channel buffer at +3V3 with
    5.5 V-tolerant inputs.

    THE PART: TI SN74LVC3G34DCTR, data sheet SCES366L (August 2001, revised October 2015),
    SM8 (DCT, drawing DCT0008A: 0.65 mm pitch; KiCad SSOP-8_2.95x2.8mm_P0.65mm). Read for:
      * Pin functions (Sec.5, DCT): 1A=1 -> 1Y=7, 2A=3 -> 2Y=5, 3A=6 -> 3Y=2, GND=4, VCC=8,
        every A typed I and every Y typed O. The installed 74xGxx:74LVC3G34 symbol agrees
        pin for pin and types them input / output, never bidirectional -- which is what
        tests/test_netlist.py's walk rests on: it enters the part only at an input pin and
        leaves only by that unit's output, so nothing on the MCU side can walk back into
        STEP or ARM_GATE_X. (The symbol's unit 2 is the 3A/3Y gate, unit 3 the 2A/2Y gate.)
      * Input tolerance: Sec.6.3, VI 0-5.5 V at any VCC; Sec.6.1, VI absolute max 6.5 V; Sec.1,
        "Can Be Used as a Down Translator ... From a Maximum of 5.5 V Down to the VCC Level".
        STEP and ARM_GATE_X are +5V HC outputs, at most ~5.35 V (gen_juicer_sensors.py
        down_shift()'s TPS7A4501 worst case). At VCC 3.0-3.6 V, VIH = 2 V, VIL = 0.8 V
        (Sec.6.3); an HC output gives >= 3.84 V / <= 0.33 V at 4 mA, -40 to 85 C (below).
      * Partial power-down: Sec.6.5, Ioff +-10 uA at VCC = 0 with VI or VO = 5.5 V -- +5V up
        before +3V3 costs nothing.
      * Propagation: Sec.6.6, tpd 1.4-4.1 ns at 3.3 V +- 0.3 V (5.1 ns to 125 C). Against a
        675 Hz STEP and a gate level, nothing.
      * Unused input: none since Step 9t fix round 3 (ruling R-L113). 3A/3Y was kept for QUIET's
        tap; it now carries REWARD_IN to the MCU, which counts requests against doses. If the air
        sensor is taken up, QUIET's tap needs a buffer of its own.
    The output is the MCU's own +3V3, so PD2 and PB14 never see more than VDD: Task 14 may
    use PB14's internal pull-down (DS12991 Table 21 note 2 limits it only above VDD + 0.3 V).

    LOAD ON EACH SOURCE: one LVC input, II <= +-5 uA, CI 3.5 pF typ (SCES366L Sec.6.5). STEP
    (the control row's OR unit 1) and ARM_GATE_X (its AND unit 3) are SN74HC32 / SN74HC08
    outputs, specified at +-4 mA (VOH >= 3.84 V at 4.5 V, -40 to 85 C: SN74HC32 SCLS200F,
    April 2021, Sec.6.6; SN74HC08 SCLS081J, February 2025, Sec.5.5), against Ci up to 10 pF and
    II +-1 uA per HC input they already drive. 5 uA is ~0.1 % of 4 mA.

    A BROKEN GATE TAP READS CLOSED. wl_xreward/supervisor.py gate_open_from_level() requires the
    tap to read LOW when its source is unpowered or the tap is broken. Unpowered: ARM_GATE_X is
    at 0 V, and the LVC's Ioff holds with +3V3 up or down. Broken between the 1k and PB14: Task
    14's internal pull-down. Broken between the AND gate and this buffer: a 100k from
    ARM_GATE_X to GND, laid out at the buffer's 2A pin, so an open trace leaves the input at
    most 5 uA x 100k = 0.5 V (SCES366L Sec.6.5 II), under VIL = 0.8 V. It costs the AND gate
    50 uA when HIGH, and it can only pull the gate toward closed. STEP gets none: a broken STEP
    tap miscounts, and the bench's exact count (parent spec Sec.12, "The STEP tap counts
    commanded motion": 100 doses, exactly 100 revolutions) is what catches it.

    THE REQUEST TAP (REWARD_IN -> 3A -> 3Y = REQUEST_TAP). It reads REWARD_IN where the queue does,
    ahead of WAIT, BUSY and the counter, so none of their faults can touch the count. REWARD_IN is
    U205's HCT14 output (4 mA) and gains one LVC input (+-5 uA, 3.5 pF) and R222, 100k to GND at the
    buffer's 3A pin (50 uA). An open trace then reads "no request", which stops the box, and not a
    floating input whose noise would pass for requests. Nothing past the buffer can reach
    REWARD_IN: 3A is an input whatever 3Y, the 1k or PA8 does, powered or not (Ioff, above).

    Placed LAST on this sheet, after the damping diodes, so no earlier reference moves; the
    drive and sensors sheets' numbering, seeded past this one, shifts by one U, one C and one R
    (firmware plan Task 9's "Done" note has the map).
    """
    ref = sch.next_ref("U")
    units = (
        (1, "1", "7", "STEP", "STEP_TAP"),            # 1A -> 1Y
        (3, "3", "5", "ARM_GATE_X", "ARM_GATE_TAP"),  # 2A -> 2Y
        (2, "6", "2", "REWARD_IN", "REQUEST_TAP"),    # 3A -> 3Y, Step 9t fix round 3
    )
    for unit, in_p, out_p, in_net, out_net in units:
        y = Y_TAP_BUF + (unit - 1) * TAP_DY
        pins = sch.place("74xGxx", "74LVC3G34", ref, TAP_BUF_VALUE, X_TAP_BUF, y, unit=unit,
                         footprint=FOOTPRINT_SM8)
        px, py = pin_pos(X_TAP_BUF, y, pins[in_p])
        sch.label(in_net, px, py)
        px, py = pin_pos(X_TAP_BUF, y, pins[out_p])
        sch.label(out_net, px, py)
    pwr_y = Y_TAP_BUF + 3 * TAP_DY + GRID(5.08)
    pwr = sch.place("74xGxx", "74LVC3G34", ref, TAP_BUF_VALUE, X_TAP_BUF, pwr_y, unit=4,
                    footprint=FOOTPRINT_SM8)
    for pnum, net in (("4", "GND"), ("8", "+3V3")):
        px, py = pin_pos(X_TAP_BUF, pwr_y, pwr[pnum])
        sch.label(net, px, py)
    cap = two_pin(sch, "Device", "C", "C", "100nF", X_TAP_BUF - SAT_DX, Y_TAP_BUF, "+3V3", "GND",
                  footprint=FOOTPRINT_C_SMALL)
    pull = two_pin(sch, "Device", "R", "R", "100k", X_TAP_BUF + SAT_DX, Y_TAP_BUF + 2 * TAP_DY,
                   "ARM_GATE_X", "GND", footprint=FOOTPRINT_R)
    req_pull = two_pin_at(sch, "R", f"R{LATE_REF_BASE + 22}", "100k", X_TAP_BUF + SAT_DX,
                          Y_TAP_BUF + TAP_DY, "REWARD_IN", "GND", FOOTPRINT_R)
    # Task 9 review 1, M-2 (ruling F-R19): the pull-down's placement is a layout constraint, so
    # it is on the sheet, where layout reads, and not only in this docstring. The designators
    # are the ones just placed, so the note cannot name a part that has moved.
    note_block(sch, [
        "SUPERVISOR TAPS (firmware plan Task 9). PLACEMENT RULE for layout:",
        f"{pull} (100k, ARM_GATE_X to GND) sits AT {ref} pin 3 (2A), on the buffer side of any trace that can open.",
        f"Placed near the AND gate instead, an open between {pull} and {ref} floats an LVC input and the gate tap can read open.",
        f"The same for {req_pull} (100k, REWARD_IN to GND) at {ref} pin 6 (3A): an open trace then reads no request, and the box stops.",
        "The 1k series resistors on the supervisor's sheet (STEP_TAP, ARM_GATE_TAP, REQUEST_TAP) may sit anywhere.",
    ], X_TAP_BUF + 2 * SAT_DX, Y_TAP_BUF)
    refs["tap_buffer_u"] = ref
    refs["tap_buffer_decouple_c"] = cap
    refs["arm_gate_tap_pull_down_r"] = pull
    refs["request_tap_pull_down_r"] = req_pull


# STEP 9n. References for parts added after the boards' documents had settled on the numbers:
# taken from a block of their own (U201, C201, J201, ...), which find_max_refs() does not read as a
# sibling's highest number (kicad_sch.LATE_REF_BASE), so no reference already in a document, a
# test or the order list moves.
FOOTPRINT_SELECT = "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"
SELECT_PINS = ("1", "2", "3")          # channel, IDX_SEL, inverse
# The shunt's position is not a connection KiCad can draw, so it is a field on the header, read by
# the BOM's notes and by tests/test_witness_logic.py's fitted_index_links(): "1-2", "2-3", or parked.
SHUNT_FIELD = "Shunt"
SHUNT_AS_BUILT = "parked on pin 1 (bypass)"


def _place_index_gate(sch, refs):
    """STEP 9n: THE INDEX GATE. ENCODER_Z, which every index consumer reads (both index latches'
    clocks, and NEAR's set through the interface sheet's inverter), is
        ENCODER_Z = ENCODER_Z_RAW AND IDX_SEL_A AND IDX_SEL_B
    and each IDX_SEL is held HIGH by a 100k (as built: the bypass), or tied by a shunt to its channel
    or to its channel's inverse.

    WHY. The witness stage was designed and simulated on an index ONE quadrature count wide (the
    AMT112S's stated width). Boxer does not state the 9QX's. What a wider one does was
    simulated at 200 PPR (tests/test_index_width.py has the sweeps):
      * NO FALSE DOSE AT ANY WIDTH, 1 count to half a revolution, with Z's edges on A/B edges.
      * BUT NEXT DOSES ARE LOST FROM 2 COUNTS UP. NEAR arms the direction samplers while Z is
        HIGH, so a stop ring or a settle that crosses any count boundary INSIDE the window
        latches STALL. At 2 counts that is slightly more rests than at 1; at 3 and more,
        nearly every rest at any ring of 0.23 degree. The board would be safe and useless.
    WHAT THE LINKS DO. With IDX_SEL_A/B on the pair of levels that A and B have in ONE count of
    the window, the gate passes that count only, and an index 2, 3 or 4 counts wide behaves
    exactly as one 1 count wide. Its edges are then A or B edges, not Z's, so a Z edge that is
    off its A/B boundary no longer matters either (the sub-count residual, P-INDEX), as long as
    the chosen count is one Z covers from end to end.

    THE LIMIT, AND IT IS A SAFETY LIMIT. A and B repeat every four counts. On an index wider than
    4 counts a selected gate opens TWICE a revolution, 4 counts apart, and a stalled
    head that is nudged at the end of a dose is then certified (the same test's control shows it).
    So the gate is FITTED AS A BYPASS, and the links move only after the first board's index has
    been measured at 4 counts or less (spec Sec.12). Wider than that: leave the bypass, and the
    index needs another answer.
    EVERY WRONG SELECT FAILS SAFE. A pair of levels that does not occur while Z is HIGH gives no
    index: PRIME's park runs to its trip, HOMED stays LOW and no dose is certified. A shunt that
    is lost reads HIGH through its 100k, which is the bypass, honest at every width.
    THE SELECTS ARE HEADERS, NOT LINKS (fix round 1, review I-1, ruling R-L85). Until then each
    input had three 0R lands, to +5V, the channel and its inverse, and a second link fitted
    beside the first tied an encoder channel to +5V or to its own inverse. Now each is a 1x3
    header, channel / IDX_SEL / inverse, with one shunt: a shunt covers two neighbouring pins, so
    it cannot join the channel to its inverse, and +5V is not on the header at all. Three choices
    cannot be made mutually exclusive on one straight header with +5V as one of them (any two of
    three positions that each include IDX_SEL can be fitted together unless they share a pin), so
    the bypass is the 100k pull-up with the shunt parked on pin 1 alone.

    THE PART: TI SN74HC11DR (SCLS084E, rev. April 2021): unit 1 is 1A=1, 1B=2, 1C=13, 1Y=12 (p.3).
    Drawn with KiCad's 74LS11, whose pins are the same. 74HC and not a single LVC gate because
    its inputs accept the 500 ns edges of Sec.6.2 at 4.5 V, as every other input on the encoder's
    channels does; LVC's 5 ns/V is faster than anything Boxer promises. tpd is 20 ns at most at 4.5 V
    and 25 C, 25 ns over -40 to 85 C (Sec.6.6): Z reaches the stage that much after A and B. NEAR's order still
    holds: forward, at the window's upper boundary, a B edge that comes with Z's fall is already
    ignored, which is the case the price figures assume.
    Units 2 and 3 are GL's since Step 9n Part 1b (`_place_gl()`): L_N = AND(L_R_N, L_F_N) and
    HONOUR_EN = AND(V_GE_192_G, L_N_D).
    """
    x, y0 = X_IDX_GATE, Y_ROW_WITNESS
    u, c = f"U{LATE_REF_BASE + 1}", f"C{LATE_REF_BASE + 1}"
    # Units 2 and 3 are GL's (Step 9n Part 1b, `_place_gl()`); they were spare, inputs on GND.
    units = {1: (("1", "ENCODER_Z_RAW"), ("2", "IDX_SEL_A"), ("13", "IDX_SEL_B"), "12", "ENCODER_Z"),
             2: (("3", "L_R_N"), ("4", "L_F_N"), ("5", "+5V"), "6", "L_N"),
             3: (("9", "V_GE_192_G"), ("10", "L_N_D"), ("11", "+5V"), "8", "HONOUR_EN")}
    for unit, (a, b, cc, out, y_net) in units.items():
        y = y0 + (unit - 1) * GATE_DY
        pins = sch.place("74xx", "74LS11", u, "74HC11", x, y, unit=unit, footprint=FOOTPRINT_SOIC14)
        for num, net in (a, b, cc):
            sch.label(net, *pin_pos(x, y, pins[num]))
        sch.label(y_net, *pin_pos(x, y, pins[out]))
    y = y0 + 4 * GATE_DY
    pins = sch.place("74xx", "74LS11", u, "74HC11", x, y, unit=4, footprint=FOOTPRINT_SOIC14)
    sch.label("GND", *pin_pos(x, y, pins["7"]))
    sch.label("+5V", *pin_pos(x, y, pins["14"]))

    def part(sym, ref, value, px, py, net1, net2, footprint, dnp=False):
        p = sch.place("Device", sym, ref, value, px, py, footprint=footprint, dnp=dnp)
        sch.label(net1, *pin_pos(px, py, p["1"]))
        sch.label(net2, *pin_pos(px, py, p["2"]))
        return ref
    part("C", c, "100nF", x - SAT_DX / 2, y0, "+5V", "GND", FOOTPRINT_C_SMALL)
    selects = {}
    for col, (sel, channel, pull) in enumerate((("IDX_SEL_A", "ENCODER_A", 4),
                                               ("IDX_SEL_B", "ENCODER_B", 8))):
        px = x + (col + 1) * SAT_DX
        j = f"J{LATE_REF_BASE + 1 + col}"
        jp = sch.place("Connector_Generic", "Conn_01x03", j, sel, px, y0,
                       footprint=FOOTPRINT_SELECT,
                       extra_props={SHUNT_FIELD: SHUNT_AS_BUILT,
                                    "Description": f"Index gate select {sel[-1]}: one shunt. "
                                                   f"1-2 = {channel} HIGH, 2-3 = {channel} LOW, "
                                                   f"parked on pin 1 alone = bypass"})
        for num, net in zip(SELECT_PINS, (channel, sel, channel + "_N")):
            sch.label(net, *pin_pos(px, y0, jp[num]))
        selects[sel] = j
        part("R", f"R{LATE_REF_BASE + pull}", "100k", px, y0 + 3 * SAT_DY, sel, "+5V", FOOTPRINT_R)
    note_block(sch, [
        "INDEX GATE SELECTS (Step 9n; fix round 1, ruling R-L85). Each is a 1x3 header with ONE shunt:",
        f"pin 1 = the channel, pin 2 = IDX_SEL, pin 3 = its inverse. As built the shunt is PARKED ON PIN 1 ALONE,",
        "IDX_SEL is held HIGH by its 100k and the gate passes the encoder's Z unchanged (bypass).",
        f"{selects['IDX_SEL_A']}: 1-2 = A HIGH, 2-3 = A LOW. {selects['IDX_SEL_B']}: 1-2 = B HIGH, 2-3 = B LOW.",
        "Select only after the index has been measured 4 COUNTS WIDE OR LESS (spec Sec.12). Wider, a selected gate",
        "can open twice a revolution and a seized head can be certified.",
        "One shunt cannot bridge two positions, and +5V is not on the header, so no fit shorts an output.",
        "Before power after any move: ohmmeter, spec Sec.12.",
    ], x, y0 + 5 * GATE_DY + SAT_DY)
    refs["index_gate_u"] = u
    refs["index_gate_selects_j"] = selects


# STEP 9n FIX ROUND 1 (review I-2, ruling R-L85): the encoder's three channels between J6 and
# the logic. References from the same late block as the index gate.
ENC_SERIES_R = "1k"
ENC_FILTER_C = "27pF"
ENC_SCHMITT_VALUE = "74HC14"           # CD74HC14M96 on the BOM (gen_juicer_bom.py)
ENC_ESD_VALUE = "TPD2E1B06DRLR"
FOOTPRINT_SOT563 = "Package_TO_SOT_SMD:SOT-563"
ENC_CHANNELS = (("ENCODER_A_IN", "ENCODER_A_RC", "ENCODER_A_INV", "ENCODER_A"),
                ("ENCODER_B_IN", "ENCODER_B_RC", "ENCODER_B_INV", "ENCODER_B"),
                ("ENCODER_Z_IN", "ENCODER_Z_RC", "ENCODER_Z_INV", "ENCODER_Z_RAW"))


def _place_encoder_inputs(sch, refs):
    """STEP 9n FIX ROUND 1: WHAT EACH ENCODER CHANNEL PASSES BETWEEN J6 AND THE LOGIC.

        J6 -> *_IN (100k to GND, ESD array) -> 1k -> *_RC (27 pF to GND) -> Schmitt -> Schmitt -> logic

    WHY (review I-2, ruling R-L85). Boxer's 300 mm encoder leads run beside the motor's inside the
    box, and every other signal that leaves the board has a clamp within 10 mm of its connector
    (spec Sec.7.5 ES-001). Until now A and B went bare into 74HC74 clocks.

    THE PARTS.
      * ESD: two TI TPD2E1B06DRLR (SLVSC77D), the part J12 and J13 already use: 0.85 pF a
        channel, VRWM +-5.5 V. A and B on the first, Z on the second; the second's other channel
        is grounded at both ends.
      * 1k and 27 pF C0G, both already on the BOM. With the Schmitt's input (Ci 10 pF max) and
        about 2 pF of board, tau is 26-42 ns (R 1 %, C 5 %), more by Boxer's output resistance,
        which it does not state (0-200 ohm assumed: 49 ns). The 1k also limits what the ESD
        array lets through into the Schmitt's clamp diodes. The charge current is at most 4 mA,
        (4.5 - 0.5) V / 1k, for a few tens of ns; Boxer states no drive current.
      * TI CD74HC14M96 (SCHS129G, May 2021). Sec.6.5 p.5, at 4.5 V, -40 to 85 C: VT+ 1.7-3.15 V,
        VT- 0.9-2.2 V, hysteresis 0.4-1.4 V, Ci 10 pF max. Sec.6.6 p.6: tpd 34 ns max at 4.5 V
        and 50 pF, -40 to 85 C; 11 ns typical at 5 V and 15 pF. Boxer's levels (D9032.003 p.7: HIGH
        supply - 0.5 V, LOW 0.5 V) clear both thresholds: 4.5 V against 3.15 V (3.5 V scaled to
        5 V), 0.5 V against 0.9 V. TWO INVERTERS A CHANNEL, so every net the witness stage reads
        keeps its sense and nothing downstream changes; six gates, one package. HC, not HCT:
        HCT's VT- is 0.5 V at its minimum (SCLS225G Sec.6.5 p.5, at 4.5 V), level with Boxer's stated LOW.

    THE VALUES, FROM THE EDGE RATE AND THE DRIVE. At the fastest step rate (675 Hz) the counts
    are 370 us apart, and a stop ring at ten times the speed still leaves 37 us. The filter has
    to delay an edge by a small fraction of that, so the channels keep their order, and it must
    outlast a fast transient, an ESD residue or a switching spike of a few ns, by enough that
    the hysteresis does the rest. tau of tens of ns does both. A larger tau buys nothing against
    the motor's own edges (slew-limited to about 1 us, spec Sec.7.5) and spreads the channels.

    WHAT IT DOES TO THE TIMING. Each edge now reaches its Schmitt 9-68 ns (rising) or 19-112 ns
    (falling) after it leaves the encoder, over every corner, then two gate delays (11 ns typ,
    34 max each), and the three channels need not agree: up to 103 ns between them.
    tests/timedsim.py carries it (ENC_RC, "74LS14") and tests/test_timed_model.py runs the
    race rings, families b and c and the healthy doses with the channels alike and at either
    end of the spread (spec Sec.6.1 gives the margins).
    """
    x, y0 = X_IDX_GATE + 4 * SAT_DX, Y_ROW_WITNESS
    u, cd = f"U{LATE_REF_BASE + 2}", f"C{LATE_REF_BASE + 2}"
    for i, (ch_in, rc, inv, out) in enumerate(ENC_CHANNELS):
        for k, (a, y_) in enumerate(((rc, inv), (inv, out))):
            unit = 2 * i + k + 1
            y = y0 + (unit - 1) * GATE_DY
            pins = sch.place("74xx", "74LS14", u, ENC_SCHMITT_VALUE, x, y, unit=unit,
                             footprint=FOOTPRINT_SOIC14)
            sch.label(a, *pin_pos(x, y, pins[INV_PINS[unit][0]]))
            sch.label(y_, *pin_pos(x, y, pins[INV_PINS[unit][1]]))
        two_pin_at(sch, "R", f"R{LATE_REF_BASE + 9 + i}", ENC_SERIES_R, x - 2 * SAT_DX,
                   y0 + i * SAT_DY, ch_in, rc, FOOTPRINT_R)
        two_pin_at(sch, "C", f"C{LATE_REF_BASE + 3 + i}", ENC_FILTER_C, x - SAT_DX,
                   y0 + i * SAT_DY, rc, "GND", FOOTPRINT_C_SMALL)
    y = y0 + 6 * GATE_DY
    pins = sch.place("74xx", "74LS14", u, ENC_SCHMITT_VALUE, x, y, unit=7, footprint=FOOTPRINT_SOIC14)
    sch.label("GND", *pin_pos(x, y, pins["7"]))
    sch.label("+5V", *pin_pos(x, y, pins["14"]))
    two_pin_at(sch, "C", cd, "100nF", x + SAT_DX, y0, "+5V", "GND", FOOTPRINT_C_SMALL)
    esd = []
    for k, (line_a, line_b) in enumerate((("ENCODER_A_IN", "ENCODER_B_IN"), ("ENCODER_Z_IN", "GND"))):
        d = f"D{LATE_REF_BASE + 1 + k}"
        xe, ye = x - 3 * SAT_DX, y0 + (k * 2) * SAT_DY
        ep = sch.place("wl-juicer", "TPD2E1B06", d, ENC_ESD_VALUE, xe, ye, footprint=FOOTPRINT_SOT563,
                       extra_props={"Description": "Encoder lead ESD at J6, within 10 mm (ES-001)"})
        for num, net in (("2", line_a), ("5", line_b), ("1", "GND"), ("4", "GND")):
            sch.label(net, *pin_pos(xe, ye, ep[num]))
        for num in ("3", "6"):
            sch.no_connect(*pin_pos(xe, ye, ep[num]))
        esd.append(d)
    note_block(sch, [
        "ENCODER INPUTS (Step 9n fix round 1, ruling R-L85). J6 -> ESD -> 1k -> 27 pF -> two Schmitt inverters.",
        f"{esd[0]}/{esd[1]} within 10 mm of J6, and between J6 and the 1k. The 1k and 27 pF at {u}'s inputs.",
        "tau 26-49 ns, against 370 us between counts at 675 Hz. Keep the three channels' RCs alike.",
    ], x - 3 * SAT_DX, y0 + 7 * GATE_DY)
    refs["encoder_inputs"] = {"schmitt_u": u, "esd": esd, "decouple_c": cd}


def _place_gl(sch, refs):
    """STEP 9n PART 1b: GL, PLACED (the owner's ruling of 2026-12-13, "fix it now"; spec Sec.6.1).

    WHAT IT CLOSES. The sub-count residual (P-INDEX): with one of Z's edges a fraction of a count
    off its A/B boundary, a stalled dose whose rotor sags or creeps into Z by under a count
    crosses no A/B boundary, so no direction sampler sees it, and the crossing it raises at
    v >= 192 was honoured: one revolution certified that did not turn. Four routes reach it:
    three through Z (a settle, the PRIME park alone, a PURGE's park alone), which NEAR sees
    set, and the approach from above, where NEAR is clear and locked. GL withholds the v >= 192
    term of IDX_HONOUR while L is set:
        IDX_HONOUR = PARK OR (v >= 192 AND NOT L_D)
    so every crossing GL honours, NB honoured too, and a park's crossing is untouched.

    L. U203, a 74HC74 wired as NEAR's two stages WITHOUT the lock: both ~SD on ENC_Z_N, both ~RD
    on +5V; unit 1 D = ENCODER_A_N clocked by ENCODER_B (L_R), unit 2 D = ENCODER_A clocked by
    ENCODER_B_N (L_F). Each holds the direction of the last B edge of its polarity (0 forward,
    1 backward), and both are set while Z is HIGH. L = L_R OR L_F; U201.u2 gives L_N =
    AND(L_R_N, L_F_N). WHY IT CLOSES ALL FOUR, BY POSITION: L is clear only once a forward B edge
    of each polarity has passed with Z LOW since Z was last HIGH; a rotor that then comes back
    to Z from above re-crosses at least one of those edges backwards, which sets L, and one
    that comes from below passes Z first. So L is set at every Z rise from above, at any edge
    offset, dwell or lag, and at the end of every through-Z route. A healthy dose clears it 2 to
    5 counts after it leaves Z, some 795 counts before its next crossing. L HAS NO DEFINED
    POWER-UP STATE: the SN74HC74 states none, there is no POR, and ~SD (ENC_Z_N) is released
    unless the rotor rests in Z. C207 starts discharged, so L_D reads HIGH -- the refuse
    direction -- for the clear time (at most 6.1 us), then follows L. Nothing depends on it:
    HOMED reads LOW until a park, so no dose is certified before one, and the session's PRIME
    passes Z, which PRESETS L whatever it held.

    THE DELAY. The Z rise that sets L also clocks U33, so L must reach U33's D after U33 has
    sampled it. L_N runs through 10k / 1 nF C0G (R212 / C207) into U7.u4 on the interface
    sheet: at least 2.3 us however L last moved (2.37 us at 5.5 V, 2.7 us at 4.5 V), 12.4 us from
    a settled node, against a race of under 19 ns (spec Sec.6.1 has the arithmetic). Then U7.u5 (L_N_D), U201.u3 with V_GE_192_G
    from U7.u3 (HONOUR_EN), and U7.u6 into U39 in place of V_LT_192 (V_LT_OR_L).

    THE PART. TI SN74HC74DR (SCLS094F), the same orderable as the other nine (rulings R-L47,
    R-L49), and its own 100 nF. No new BOM line: the inverters and AND3s are spare units of U7
    and U201, and the RC's values are already on the BOM. One package more (46 -> 47).
    tests/test_witness_logic.py and tests/test_timed_model.py simulate it; the design pass is
    .superpowers/sdd/2026-09-12-wl-juicer/step-9n-part1b-report.md.
    """
    x, y0 = X_IDX_GATE + 7 * SAT_DX, Y_ROW_WITNESS
    u, cd = GL_U_REF, GL_C_REF
    # Only the ~Q outputs are read (L_N = AND of them); the Q outputs are no-connects.
    _dff(sch, u, 1, x, y0, d="ENCODER_A_N", c="ENCODER_B", s_n="ENC_Z_N", r_n="+5V",
         q=None, q_n="L_R_N")
    _dff(sch, u, 2, x, y0 + 3 * GATE_DY, d="ENCODER_A", c="ENCODER_B_N", s_n="ENC_Z_N",
         r_n="+5V", q=None, q_n="L_F_N")
    y = y0 + 6 * GATE_DY
    pwr = sch.place("74xx", "74HC74", u, "74HC74", x, y, unit=3, footprint=FOOTPRINT_SOIC14)
    sch.label("GND", *pin_pos(x, y, pwr["7"]))
    sch.label("+5V", *pin_pos(x, y, pwr["14"]))
    two_pin_at(sch, "C", cd, "100nF", x - SAT_DX, y0, "+5V", "GND", FOOTPRINT_C_SMALL)
    note_block(sch, [
        f"GL (Step 9n Part 1b, spec Sec.6.1). {u}: L, NEAR's two stages without the lock, set while Z is HIGH,",
        "cleared by a forward B edge of each polarity. IDX_HONOUR = PARK OR (v >= 192 AND NOT L_D).",
        "L_N -> 10k / 1 nF (R212 / C207, interface sheet, at U7 pin 9) -> U7.u4: L reaches U33's D 2.3 us at",
        "the soonest after the Z rise that clocks U33. Gates: U201.u2/u3 here, U7.u3-u6 on the interface sheet.",
        "No defined power-up state: HOMED refuses until a park, and the PRIME passes Z, which presets L.",
    ], x - SAT_DX, y0 + 8 * GATE_DY)
    refs["gl"] = {"u": u, "decouple_c": cd}


GL_U_REF, GL_C_REF = f"U{LATE_REF_BASE + 3}", f"C{LATE_REF_BASE + 6}"


# STEP 9p: the stall hold's part, from the late block (U204-U207 and C208-C214 are the fiber
# parts on the interface sheet, Step 9o), beside the tap buffer that reports its output.
HOLD_U_REF, HOLD_C_REF = f"U{LATE_REF_BASE + 8}", f"C{LATE_REF_BASE + 15}"
HOLD_VALUE = "SN74LVC2G08IDCTRQ1"
X_HOLD, Y_HOLD = GRID(368.3), Y_ROW4 + GRID(63.5)


def _place_stall_hold(sch, refs):
    """STEP 9t READ THIS FIRST: unit 2's second input is now ARM, not ARM_GATE_X, so

        unit 2   DOSE_END_N = AND(DOSE_DONE_CLK, ARM)

    and the supervisor's own stops (ARM_SW: DIP, float, battery, air, an MCU reset) end the dose in
    flight too, instead of freezing it to finish after the re-arm ("nothing is given late", the owner,
    2026-12-23). ARM = ARM_GATE_X AND ARM_SW, so every closure argued below still ends the dose, one
    HC08 (10 ns typ, 25 max) later; where the text below says ARM_GATE_X closes or reopens the reset,
    read ARM. At a re-arm the reset is released one LVC gate after ARM and a set needs three HC gates
    after it AND a request counted since (the queue is held at 0000 until ARM: QUEUE_CLR).
    WHAT AN ARM_SW STOP LEAVES. It has no park, so the rotor rests off the index. Stopped 96 steps or
    more past the last crossing, DOSE_PULSE stays HIGH, the watchdog runs on STEP_CLK and latches the
    stall within 223 steps: the gate closes and the box asks for a PRIME. Stopped earlier than that,
    the box re-arms lit, and the NEXT dose is given whole but not witnessed (HOMED refuses it) and
    then latches the stall. Neither is certified. So PRIME after any stop that cut a dose
    (tests/test_stop_discard.py measures both). The rest of this docstring is Step 9p's.

    STEP 9p: THE STALL HOLD (design-review BL-45; ruling R-L99; the owner's answer of
    2026-12-19, "Design the hold"; ruling R-L103, review 1's I-1). Two AND gates in one
    SN74LVC2G08:

        unit 1   ARM_GATE_X = AND(ARM_PERMIT_PARK, STALL_N)   the ARM gate closes on a stall
        unit 2   DOSE_END_N = AND(DOSE_DONE_CLK, ARM_GATE_X)  and any closure ends the dose

    so DOSE_END_N = DOSE_DONE_CLK AND RUN_PERMIT AND PARK_N AND STALL_N. Unit 2 read STALL_N at
    3a3347d; R-L103 moved it to ARM_GATE_X (no part added): a stall, a PRIME, a PURGE or the
    park they start abandons the dose in flight at once. STEP 9t moved it on to ARM, so a disarm
    through ARM_SW (the supervisor: DIP, float, battery, air) abandons it too.

    WHY. Until this step a latched stall only kept the witness dark: ARM had no stall term, so
    every queued and every new request still started, stepped into a jam or delivered unwitnessed,
    while the status line said armed=1 (Step 9o fix round 5, C-1). With unit 1, STALL_N is a term
    of ARM_GATE_X, so ARM falls, DOSE_START_POS and GATED_STEP are held LOW, the queue empties (9t), the
    witness mux shows the disarmed CFG_PULSE line (dark), and ARM_GATE_TAP -- which already taps
    ARM_GATE_X for the supervisor (_place_taps()) -- reads the gate closed: armed=0, why=gate, with
    no new MCU pin. PRIME or PURGE clears the latch (RUN_PERMIT on its ~RD), as before.

    WHY UNIT 2 AS WELL: A STALL INSIDE A DOSE. At 2-4 revolutions the watchdog (v = 223), EARLY_N
    or a direction sampler can trip with steps still owed. With unit 1 alone ARM falls and the
    dose FREEZES: the down-counter stops (GATED_STEP needs ARM) and DOSE_ACTIVE stays HIGH, as it
    does under a held PRIME (_place_prime_purge()). Simulated on the placed witness stage
    (tests/test_stall_hold.py; the hold-only board is its negative control):
      * the recovery PRIME runs its park with DOSE_ACTIVE HIGH, so EARLY_N is live, and the
        park's crossing lands inside [32, 192) unless the button came up within 32 steps of the
        index or 8 past the 192 mark: in 3 of 4 release points swept the stall re-latches at
        the crossing and the box stays disarmed, PRIME after PRIME;
      * when it does not, the gate opens, the supervisor announces and arms, and the frozen
        remainder RESUMES, unrequested at that moment; DOSE_PULSE cannot fall (DA_N is LOW for
        the whole PRIME, and HOMED was cleared by it), so the witness stays dark with armed=1
        and every later dose runs under the same dark until a second PRIME -- the C-1 hazard,
        back through the recovery.
    With unit 2 the dose latch's reset is held while the gate is closed, so DOSE_ACTIVE falls
    with the stall (two LVC gates and one HC00 after STALL_N) and the remainder is ABANDONED. The recovery
    PRIME then runs with DOSE_ACTIVE LOW (EARLY_N dead), its park clears DOSE_PULSE (DA_N, PARK,
    IDX_FRESH_SYNC and STALL_N all HIGH), and the next dose is judged normally. What the animal
    gets: the part of the dose the head delivered before the trip, which the witness never
    certifies ("unwitnessed: delivered or not"), and nothing later from that dose.
    It cannot certify anything: DOSE_ACTIVE falls here only while the gate is closed, and the
    completion gate needs STALL_N, HOMED and PARK_N's park ended, so a fall caused by a stall meets
    a closed completion gate, and one caused by PRIME or PURGE meets HOMED cleared (~R =
    RUN_PERMIT). A stall latched between doses (the deadline trip) finds DOSE_ACTIVE already LOW
    and changes nothing.

    WHY THE WHOLE GATE, NOT STALL_N (R-L103). With unit 2 on STALL_N (3a3347d), a PRIME or PURGE
    pressed mid-dose froze the dose (RUN_PERMIT and the park close the gate) but did not end it:
    when the park's crossing latched the stall through EARLY_N the dose ended there, and when it
    did not -- PRIME at 150 or 350 steps, PURGE at 50 or 250, of the review's ten -- the gate
    reopened after the park and the remainder ran, unrequested and unwitnessed (DOSE_PULSE held),
    until the stall latched behind it (tests/test_stall_hold.py, the 3a3347d control). With unit 2
    on ARM_GATE_X every press ends the dose at the press (every step of every preset swept), and
    one PRIME recovers: a PRIME press is that PRIME, and after a PURGE the procedure's PRIME clears
    the stall the PURGE's own park latches in three rests in four (spec Sec.6.1, the PURGE row).
    THE PARK CANNOT FALL DURING A NORMAL DOSE: PARK's only set is ~SD = PANEL_CLEAR =
    NOR3(PRIME_ACTIVE, PURGE_ACTIVE, GND), its D and clock tied off, and a dose cannot start while
    it is set (ARM needs PARK_N). RUN_PERMIT falls only on a button or at POR. So with no button
    and no POR, DOSE_END_N is DOSE_DONE_CLK AND STALL_N, which is 3a3347d's reset exactly.
    POR: RUN_PERMIT is LOW while POR is asserted, so DOSE_END_N holds the dose latch reset through
    POR whatever the stall latch and PARK hold, which it did not before. The stall latch has a
    POR-time clear (~RD = RUN_PERMIT = NOR3(PRIME_ACTIVE, PURGE_ACTIVE, POR)); it comes up set
    only if a trip (STALL_S_N) is still asserted as POR releases -- NEAR, or a sampler's power-up
    state (spec Sec.6.1, consequence 2). Set, it holds DOSE_ACTIVE LOW until the first PRIME;
    clear, DOSE_END_N follows DOSE_DONE_CLK, which POR leaves LOW (the cleared counter, NOTE9).
    Both are safe.
    BETWEEN DOSES AFTER AN ABANDONED DOSE (review 1, M-6). NOTE9: DOSE_DONE_CLK is the down-
    counter's ~BO, a LEVEL held LOW between normal doses (count zero, DOWN LOW), rising at the next
    dose's parallel load; it is not a pulse. A normal dose ends with it LOW, so between normal
    doses the dose latch does not latch (DOSE_ACTIVE follows DOSE_START_POS). An abandoned dose
    leaves the counter NON-ZERO and DOSE_DONE_CLK HIGH, so once the gate reopens DOSE_END_N is
    HIGH and the latch truly latches between doses. That is benign: the next DOSE_START_POS sets
    it, as at any start; that pulse ends itself through DOSE_ACTIVE_BAR's fall, as at any start
    (NOTE9's dual property); PRESET_LOAD_N's edge (EDGE_LOAD) reloads the counter from the preset,
    so the abandoned count is never resumed; and the rate latch, reset when the dose began, is
    set again 34 step edges after the abandonment, through the same DOSE_ACTIVE fall a normal end
    gives (GUARD, RATE_LOAD_N), as review 1 traced it. A latch that holds between doses holds
    only what DOSE_START_POS put in it.

    TIMING. SN74LVC2G08 tpd 1-3.8 ns at VCC 5 V +- 0.5 V, -40 to 85 C (TI SCES557E, Sec.6.6;
    SCES198N for the commercial part reads the same). It is added to:
      * RUN_PERMIT or PARK_N -> ARM (now three gates: HC08, LVC, HC08) -- a level, seen by a
        675 Hz step clock and a dose start that needs a queued request;
      * DOSE_DONE_CLK -> DOSE_ACTIVE_BAR -- both the permit-a-restart path (to DOSE_START_POS)
        and the block-a-restart path (to the GUARD monostable and the rate latch) start from
        DOSE_ACTIVE_BAR / DOSE_ACTIVE, downstream of this gate, so their ordering
        (_place_rate_limit_counter(), fix round 4) is unchanged. DOSE_DONE_CLK is a LEVEL that
        falls at the dose's last counted step and stays LOW until the next load (NOTE9); the
        gate delays that fall by at most 3.8 ns.
      * NEW: STALL_N -> ARM (LVC + HC08) and STALL_N -> DOSE_ACTIVE (LVC + LVC + HC00), and
        RUN_PERMIT or PARK_N -> DOSE_ACTIVE (HC08 + LVC + LVC + HC00): under 50 ns.
        GLITCHES (R-L103), simulated on the timed model at typ, max and both with the 20 ns
        filter (tests/test_stall_hold.py): a press or a jam mid-dose gives DOSE_END_N one clean
        fall, one LVC delay after ARM_GATE_X, and the reopening one clean rise. At the
        reopening the reset is released before any set can arrive: DOSE_END_N is one LVC after
        ARM_GATE_X, ARM an HC08 after it (and needs ARM_SW, which the supervisor withdrew), and
        a set two more HC08s and an inverter after ARM. The one place the gate and
        DOSE_DONE_CLK move in opposite directions together is a press or stall as a dose
        starts: DOSE_END_N rises with the load and falls one LVC after the gate (a HIGH of up
        to the edges' separation), before the set is withdrawn, so the dose ends at once with
        its request taken from the queue and no step given -- a request "unwitnessed:
        delivered or not", under the closure's own dark. That is the existing "a dose in
        flight when ARM falls" row (spec Sec.12), now ended rather than frozen, and it cannot
        certify (above).
    Input edges: Delta-t/Delta-v <= 5 ns/V at 5 V (SCES557E Sec.6.3); the three sources are HC
    outputs (74HC74 STALL_N, 74HC193 ~BO, 74HC08), whose 6-15 ns edges over 4.5 V are under
    3.4 ns/V. Levels: VIH = 0.7 VCC (3.63 V at the rail's 5.184 V maximum) against an HC
    output's VCC - 0.1 V at the microamps here; VIL = 0.3 VCC (1.44 V at 4.788 V) against 0.1 V.
    The LVC output drives three HC inputs and the 100k, as U26 unit 3 did.

    THE PART: SN74LVC2G08IDCTRQ1, TI's SM8 (DCT0008A), the tap buffer's package and footprint,
    -40 to 85 C; pins 1A=1, 1B=2, 1Y=7, 2A=5, 2B=6, 2Y=3, GND=4, VCC=8 (SCES557E Sec.5), as the
    installed 74xGxx:74LVC2G08 symbol has them. The commercial SN74LVC2G08DCTR was 0 in stock at
    DigiKey on 2026-12-19 (26-week lead); the -Q1 orderable had 517. +5V and its own 100 nF.
    One package more (47 -> 48).
    """
    u, cd = HOLD_U_REF, HOLD_C_REF
    units = (
        (1, ("1", "2", "7"), ("ARM_PERMIT_PARK", "STALL_N", "ARM_GATE_X")),
        (2, ("5", "6", "3"), ("DOSE_DONE_CLK", "ARM", "DOSE_END_N")),
    )
    for unit, pnums, nets in units:
        y = Y_HOLD + (unit - 1) * TAP_DY
        pins = sch.place("74xGxx", "74LVC2G08", u, HOLD_VALUE, X_HOLD, y, unit=unit,
                         footprint=FOOTPRINT_SM8)
        for pnum, net in zip(pnums, nets):
            sch.label(net, *pin_pos(X_HOLD, y, pins[pnum]))
    y = Y_HOLD + 2 * TAP_DY
    pwr = sch.place("74xGxx", "74LVC2G08", u, HOLD_VALUE, X_HOLD, y, unit=3,
                    footprint=FOOTPRINT_SM8)
    sch.label("GND", *pin_pos(X_HOLD, y, pwr["4"]))
    sch.label("+5V", *pin_pos(X_HOLD, y, pwr["8"]))
    two_pin_at(sch, "C", cd, "100nF", X_HOLD - SAT_DX, Y_HOLD, "+5V", "GND", FOOTPRINT_C_SMALL)
    note_block(sch, [
        f"STALL HOLD (Step 9p, BL-45). {u}: ARM_GATE_X = ARM_PERMIT_PARK AND STALL_N -- a latched stall",
        "closes the ARM gate (no dose starts; ARM_GATE_TAP reads closed, armed=0 why=gate).",
        "DOSE_END_N = DOSE_DONE_CLK AND ARM (Step 9t; ARM_GATE_X at R-L103) -- any stop (stall, PRIME,",
        "PURGE, park, or the supervisor's ARM_SW) ends the dose in flight; its remainder is",
        "abandoned, never resumed. The same net, inverted (QUEUE_CLR), empties the queue.",
    ], X_HOLD + SAT_DX, Y_HOLD)
    refs["stall_hold"] = {"u": u, "decouple_c": cd}


# STEP 9t FIX ROUND 2: the request hold-off's parts, the next of the late block.
WAIT_U_REF, WAIT_C_DEC_REF = f"U{LATE_REF_BASE + 9}", f"C{LATE_REF_BASE + 17}"
WAIT_VALUE = "SN74LVC1G08DBVR"
FOOTPRINT_SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
X_WAIT, Y_WAIT = GRID(368.3), Y_ROW4 + GRID(139.7)


def _place_request_hold_off(sch, refs):
    """STEP 9t FIX ROUND 2 (ruling R-L111): a request and a dose start never clock the queue at once.

    THE FAULT. U11 counts a request on UP and a dose on DOWN, and TI's note B (SCLS122) wants each
    clock HIGH while the other counts. Both were ~12 us LOW pulses started by unrelated events. A
    request inside the 12 us before a dose start was lost, and one inside the 12 us after it took
    the dose's own count away, so the animal was owed one dose too many.

    THE CURE, three pulses in a fixed order, all with 1 nF:

        WAIT   U20 unit 2   REWARD_IN rising     47k   26 us    REQ_WAIT_N
        BUSY   U16 unit 1   REQ_WAIT_N falling   100k  55 us    REWARD_EDGE_P / REQ_BUSY_N
        LOAD   U16 unit 2   DOSE_ACTIVE rising   22k   12 us    PRESET_LOAD_N, the DOWN clock, unchanged

        REWARD_COUNT_P = REWARD_EDGE_P AND REQ_WAIT_N      the gate placed here: HIGH from 26 to 55 us
        ARM_NO_REQ     = ARM AND REQ_BUSY_N                U8's spare section (interface sheet)
        DOSE_START_Y   = ARM_NO_REQ AND DOSE_ACTIVE_BAR    U25 unit 2, which read ARM

    A dose that started before the request has finished its LOAD before WAIT ends, and no dose starts
    while BUSY lasts, so UP is LOW only while DOWN is HIGH and still. The count falls on BUSY's end,
    as a request's count always did, and the dose it allows starts after it.
    BUSY IS TRIGGERED BY REQ_WAIT_N ITSELF (fix round 3, ruling R-L112): U16's ~A, with B HIGH. So
    REWARD_EDGE_P cannot rise until the net that holds the AND shut has fallen, whatever the delays
    are. Fix round 2 triggered it from U20's Q. Then ~Q had to fall within one '123 delay of Q, which
    no data sheet bounds; a board where it did not would have counted every request twice.

    WHY THE START NEEDS AN RC. BUSY can close ARM_NO_REQ at any instant of a dose start. Without
    the RC it can cut the set pulse short after DOSE_ACTIVE has risen: the load runs, the latch does
    not take, and the dose is counted twice (84 ns of phases at typical delays, 160 ns at maximum;
    the model finds both). DOSE_START_POS now reaches U30 unit 4 through 10k / 1 nF. U30 is an
    SN74HCT14: having crossed VT+ the node must fall to VT-, at least 0.4 V, before SET_BAR can
    rise, so a set pulse is absent or at least 1.9 us long, against the 0.22 us the latch needs.
    It delays a dose start by 2.6 to 5.6 us.

    THE ORDER HOLDS OVER TOLERANCE (hardware/spice/request_hold_off.py, ngspice): LOAD 9.1 to 16.0
    us, WAIT 19.3 to 34.6, BUSY 40.2 to 75.4, each at its own worst corner. The '123's K is 0.55 at
    1 nF, not 0.45 (Philips Fig 10; fix round 3); it moves all three together.
    TWO REQUESTS: a command is at least 1 ms, so each has its own count. Stray light can give two
    edges 32 us apart (the lit-width filter's closest). Two edges inside one WAIT are not counted at
    all, and edges closer than BUSY hold dose starts off while they last. Neither gives a dose.
    A FULL QUEUE: nothing can change the count between REWARD_COUNT_P's rise and its fall, so the
    overflow latch and the counter always agree. The one exception of fix round 1 is gone.
    A STOP during any of the three clears the count (QUEUE_CLR) and ends the dose (DOSE_END_N).
    WHAT IT COSTS. A request reaches the count 40 to 76 us after REWARD_IN, not 10, inside
    fiber_links.EDGE_PATH_ALLOWANCE. A dose start that meets a request waits up to 82 us for it.

    THE PART: SN74LVC1G08DBVR, SOT-23-5 (TI SCES217): 1 = A, 2 = B, 3 = GND, 4 = Y, 5 = VCC, as the
    installed 74xGxx:74LVC1G08 symbol has them. One package more (48 -> 49).
    tests/test_queue_overlap.py sweeps it, with the board before this step as the control.
    """
    u, cd = WAIT_U_REF, WAIT_C_DEC_REF
    r_wait, c_wait = f"R{LATE_REF_BASE + 19}", f"C{LATE_REF_BASE + 16}"
    r_start, c_start = f"R{LATE_REF_BASE + 20}", f"C{LATE_REF_BASE + 18}"
    pins = sch.place("74xGxx", "74LVC1G08", u, WAIT_VALUE, X_WAIT, Y_WAIT, footprint=FOOTPRINT_SOT23_5)
    for pnum, net in (("1", "REWARD_EDGE_P"), ("2", "REQ_WAIT_N"), ("3", "GND"),
                      ("4", "REWARD_COUNT_P"), ("5", "+5V")):
        sch.label(net, *pin_pos(X_WAIT, Y_WAIT, pins[pnum]))
    x, y = X_WAIT - SAT_DX, Y_WAIT
    two_pin_at(sch, "C", cd, "100nF", x, y, "+5V", "GND", FOOTPRINT_C_SMALL)
    two_pin_at(sch, "C", c_wait, "1nF", x, y + SAT_DY, "REQ_WAIT_RC", "REQ_WAIT_RCB", FOOTPRINT_C_SMALL)
    two_pin_at(sch, "R", r_wait, "47k", x, y + 2 * SAT_DY, "REQ_WAIT_RCB", "+5V", FOOTPRINT_R)
    two_pin_at(sch, "R", r_start, "10k", x - SAT_DX, y, "DOSE_START_POS", "DOSE_START_RC", FOOTPRINT_R)
    two_pin_at(sch, "C", c_start, "1nF", x - SAT_DX, y + SAT_DY, "DOSE_START_RC", "GND", FOOTPRINT_C_SMALL)
    note_block(sch, [
        f"REQUEST HOLD-OFF (Step 9t fix round 2, R-L111). {u}: REWARD_COUNT_P = REWARD_EDGE_P AND REQ_WAIT_N.",
        "A request waits 26 us (U20 unit 2) for any load pulse to end, then counts at 55 us (U16 unit 1).",
        "REQ_BUSY_N holds dose starts off meanwhile (U8, ARM_NO_REQ). So U11's UP and DOWN never overlap.",
        f"{r_start} / {c_start} into U30 (a Schmitt): a dose start is refused whole or taken whole.",
    ], X_WAIT + SAT_DX, Y_WAIT)
    refs["request_hold_off"] = {"u": u, "decouple_c": cd, "r_wait": r_wait, "c_wait": c_wait,
                                "r_start": r_start, "c_start": c_start}


INV_PINS = {1: ("1", "2"), 2: ("3", "4"), 3: ("5", "6"), 4: ("9", "8"), 5: ("11", "10"), 6: ("13", "12")}


def two_pin_at(sch, sym, ref, value, px, py, net1, net2, footprint):
    """A two-pin Device part under a reference the caller chose (the late block's own)."""
    p = sch.place("Device", sym, ref, value, px, py, footprint=footprint)
    sch.label(net1, *pin_pos(px, py, p["1"]))
    sch.label(net2, *pin_pos(px, py, p["2"]))
    return ref


if __name__ == "__main__":
    main()
