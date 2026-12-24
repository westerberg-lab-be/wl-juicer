"""Supervisor policy. Pure logic, host-tested.

Nothing here can cause, enlarge or accelerate a dose -- the hardware sequencer owns
that (design spec section 4.3). This module decides only whether to ARM, and what to
say about the box's configuration while disarmed.

`supervisor_tick` is the whole policy as one pure 1 ms step: raw levels in, the MCU's output
levels and a flash-persist request out, every duration measured from `now_ms`.

This module never runs on the box. The placed MCU (STM32G030C8, 64 KB / 8 KB) runs C:
`firmware/core/` (from plan 2026-11-07 Task 11) mirrors this module function for function,
and this module is its reference model and test oracle.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from wl_xreward.status_link import (
    WHY_NAMES,
    StatusReport,
    config_text,
    format_status_line,
    fw_version_fits,
)
from wl_xreward.witness import NOMINAL_REVOLUTION_PERIOD_MS, JuicerConfig, Transition

# The STEPPER's full-step count: 1.8 deg/step x 200 = 360 deg of the MOTOR shaft.
# It is NOT the encoder's counts-per-revolution, which is a separate, PC-programmable
# value (48-4096, default 400) on a separate shaft that this board cannot read back.
# Reaching for this constant in any encoder decode is a systematically wrong result
# with nothing to catch it. Nothing in this module decodes the encoder; Task 9c puts
# revolution detection in hardware precisely so that no firmware ever needs to.
STEPS_PER_REVOLUTION = 200
MIN_REVOLUTIONS, MAX_REVOLUTIONS = 1, 4
CONFIG_PULSE_MS = 20.0
CONFIG_INTRA_FIELD_GAP_MS = 20.0
CONFIG_FIELD_GAP_MS = 100.0
# The LOW that terminates a frame (spec 2.2.1 :141-157: "a frame is terminated by an
# observed LOW longer than the config-pulse ceiling (35 ms)"). In the primary case arming
# makes it (the mux switches to DOSE_PULSE, which idles LOW); for a change announced while
# still disarmed the supervisor holds it deliberately ("emits the same LOW deliberately").
# STEP 9t: 50 ms (100 until then). The line is lit for the terminator and ARM rises only at its
# end, and a request made before ARM is now discarded (it used to be queued). A far end calls the
# box "ready" once the line has been lit for 60 ms (fiber draft Sec.9), so 100 ms let it send 40 ms
# too early. The window: above witness.CONFIG_PULSE_MAX_MS (35 ms) and the 46 ms minimum LOW between
# doses even on the fastest HSI16 (50 / 1.0205 = 49.0 ms), and, on the slowest and a 1 ms tick late
# (52.5 ms), under the 60 ms. Nothing else is timed from it; the first-dose LOW only lengthens it.
CONFIG_TERMINATOR_MS = 50.0
# The HIGH before the first preamble pulse must exceed T_fault so the disarmed span
# decodes as a fault (spec 2.2: "HIGH for > T_fault: fault, inhibited ... powered off").
# Shorter, and the decoder reads the lead-in as a completed Dose.
#
# It is sized from the LARGEST T_fault any legal setting can have, not from this box's own
# config: decode() applies one T_fault to a whole record, and a reader's snapshot (or a
# revolution reduction while armed) can hold a larger one than the box now announces.
# Largest = MAX_REVOLUTIONS at the period ceiling spec 2.2 allows ("T_fault = nominal dose
# duration + 200 ms", period "~300 ms" if 5.1's inductance constraint forces it; 5.1).
# (Step 9n: the board's step clock is 11.0592 MHz / 2^14 = 675 Hz, so a revolution takes
# 296.296 ms and is published as 300 ms, this ceiling. The largest T_fault a reader can hold is
# therefore exactly the 1400 ms this was already sized for, when the clock was 1 kHz.)
REVOLUTION_PERIOD_CEILING_MS = 300.0
CONFIG_LEAD_MARGIN_MS = 50.0
PREAMBLE_PULSES = 3
MAX_T_FAULT_MS = JuicerConfig(
    MAX_REVOLUTIONS, REVOLUTION_PERIOD_CEILING_MS, 0.0, True, True).t_fault_ms
CONFIG_LEAD_MS = MAX_T_FAULT_MS + CONFIG_LEAD_MARGIN_MS
# OPTION (A), adopted by plan 2026-11-07 Task 7. The tail closes the last field (it must be
# > witness.CONFIG_INTRA_FIELD_GAP_MAX_MS), and it is a HIGH the frame itself makes, from the
# last config pulse to the terminator. At 400 ms it had a dose's shape: it was kept from
# counting only by the last pulse being recorded at 35 ms or less, so that the frame stayed
# anchored and consumed the tail (the premise spec 2.2 and 4.3 stated). At the lead's
# length, at least the largest legal T_fault plus the same margin, it is a Fault on its own
# under any decoder config, however wide the pulse before it. That holds on the wire because
# FramePlayer times the tail from the tick that ended the last pulse (Task 7 fix round 1,
# ruling F-R10): a stall that lengthens the pulse lengthens the frame, never shortens the
# tail. At DS12991's fastest HSI16 corner (+2.05 %, -40-85 C) it is still 1420.9 ms.
CONFIG_FRAME_TAIL_MS = CONFIG_LEAD_MS
# The policy generation (firmware spec, Global Constraints): 0-7, bumped whenever arming
# policy changes, 0 an untagged development build. The frame's fourth field carries it as
# generation + 1 pulses (plan reading R7), so a zero-pulse field never exists on the line.
POLICY_GENERATION_MAX = 7
# The arming policy's generation as released (plan 2026-11-07 Task 12): what a tagged build
# announces, 1..POLICY_GENERATION_MAX. firmware/core/wlj_core.h's WLJ_POLICY_GENERATION_RELEASE is the
# same number, and firmware/core/policy_generations.json records each generation's policy
# fingerprint (tests/policy_vectors.policy_fingerprint), so a change to the arming policy fails
# tests/test_c_core_tick.py until this is bumped and the new fingerprint recorded.
# 2: Step 9t, CONFIG_TERMINATOR_MS 100 -> 50 (ARM rises 50 ms after the line goes lit).
# 3: Step 9u, the dose limit (`limit`, ruling R-L113), and `stall` for a silent closure (R-L106).
POLICY_GENERATION = 3
# VBAT -> VBAT_ADC (PA0, gen_juicer_sensors.py _MCU_PIN_MAP): 10k on the power sheet (VBAT -> VBAT_SENSE,
# gen_juicer_power.py _place_vbat_sense_and_chassis_ref()), then 20k (VBAT_SENSE -> VBAT_ADC) over 10k (VBAT_ADC -> GND) here
# (gen_juicer_sensors.py _place_float_bypass_vbat()). 10 / (10 + 20 + 10) = 1/4 (the derivation
# is in that function's docstring).
VBAT_ADC_DIVIDER = 4

# The battery (firmware spec section 2, item 8; plan 2026-11-07 Task 5). ARM is withheld when
# the rested pack voltage, averaged over a 1 s window, falls below VBAT_OFF_MV, and allowed
# again once it reaches VBAT_ON_MV.
#
# RULING F-R17 (owner, 2026-12-06; plan Task 8 Step 6): 6.70 V off, 6.90 V on (6.55 / 6.75 V
# before), no hardware change. The rule is VBAT_OFF - E - dV_dose - dV_warm >= 6.4 V, the floor
# where parent spec section 5.1 analysed the torque margin:
# - dV_dose = 135 mV (Step 9e, parent spec section 5.4). Between doses the drive holds 50 %
#   current (HOLD), so the rested reading is taken at 2 x 0.348 A, and a dose adds 0.664 A
#   through pack + plate + wiring ~100 mOhm (ASSUMED, unmeasured for NP-F), fuse 33.75 mOhm
#   typ, ideal-diode FET <= 35 mOhm and Q1 <= 35 mOhm (SI4435DDY): ~204 mOhm. It is a 25 C,
#   cold-fuse figure; spec section 12 measures the increment per pack brand. VBAT is read
#   downstream of Q1, so every series element is inside the reading.
# - dV_warm ~ 5 mV: warm FETs ~4 mV (~6 % RDS(on) at 40 C), the fuse ~1 mV at 0.9 A.
# - E, the measurement's own error reading HIGH at the threshold, from DS12991 Rev 6
#   (hardware/part-selection.md section 10.6): 114.8 mV worst case, linear, from the stated
#   terms -- the VBAT string at 0.1 % (9.8) and its TCR (3.7), PA0 leakage (2.1), VREFINT_CAL's
#   VDDA of 3.000 V +- 10 mV (21.8), its word rounding (2.0), VREFINT's tempco (8.2), VDD
#   coefficient (4.0) and long-term drift (6.5), the ADC's TUE on VBAT_ADC (22.2) and on
#   VREFINT (30.8), noise after the mean (3.6). Adding the error of ST's own acquisition of
#   VREFINT_CAL, which ST does not state (inferred from TUE: 26.5), gives 141.3 mV.
# So 6400 + 135 + 5 + 141.3 = ~6681, i.e. a threshold of about 6690 mV is needed; 6700 is the
# owner's choice. (Those terms were evaluated at 6.55 V; re-evaluated at 6.70 V, where the
# proportional ones grow ~2 %, they are 116.8 and 143.9 mV, and 6700 - 135 - 5 - 143.9 = 6416.1
# still clears 6400.) RULING F-R18 (Task 8 review 1, I-2): 6416 holds for the MCU and string at
# an interior temperature of <= 40 C and <= 1000 h of VREFINT drift; spec section 12's thermal
# row feeds the measured interior back into the budget, and section 9's meter check measures
# the drift. Its runtime cost is unpriced: no NP-F discharge curve is published, and spec
# section 12's per-brand row logs Ah down to 6.70 V to price it. Rested samples taken before the
# hold ramp completes (current drops ~0.1-0.35 s after the last STEP) are taken at full current
# and read lower: conservative. The 200 mV band keeps a pack near the threshold from cycling
# ARM. Battery-OK and ARM follow VBAT, the ORed rail, only; the per-pack readings (`packs`
# below) are reporting only.
VBAT_OFF_MV = 6700
VBAT_ON_MV = 6900
VBAT_WINDOW_MS = 1000        # consecutive windows; each window's rested samples are averaged
VBAT_REST_MS = 100           # a tick is rested with no STEP edge on it and none this recently
VBAT_MIN_SAMPLES = 100       # a window with fewer rested samples keeps the previous figure
# VREFINT_CAL: ST's raw 12-bit reading of VREFINT, "acquired at a temperature of 30 C (+- 5 C),
# VDDA = VREF+ = 3.0 V (+- 10 mV)", a halfword at 0x1FFF 75AA - 0x1FFF 75AB (DS12991 Rev 6,
# June 2025, section 3.14.2, Table 6, p.22; archived at .superpowers/sdd/2026-09-12-wl-juicer/
# datasheets/ST_DS12991_STM32G030_rev6.pdf). The platform reads it (plan Task 13) and passes it
# in unfiltered; vbat_reading judges it.
VREFINT_CAL_VDDA_MV = 3000
ADC_FULL_SCALE = 4095        # 12-bit ADC
# The calibration words a real chip can carry. VREFINT is 1.182 / 1.212 / 1.232 V min / typ /
# max over -40 < TJ < 105 C (DS12991 Rev 6, Table 24, p.42), and the word is VREFINT read at a
# VDDA of 3.000 V +- 10 mV (Table 6), so it lies between
#   round(1182 * 4095 / 3010) = round(1608.07) = 1608   (the lowest VREFINT, the highest VDDA)
#   round(1232 * 4095 / 2990) = round(1687.30) = 1687   (the highest VREFINT, the lowest VDDA).
# A word outside is no calibration: an erased 0xFFFF read a 5.0 V pack as 198 V (review 1, I-1).
VREFINT_CAL_MIN, VREFINT_CAL_MAX = 1608, 1687
# The VDDA a conversion pair may imply, VREFINT_CAL_VDDA_MV * cal / vrefint_raw. VDDA is +3V3
# (VREF+ tied to it, gen_juicer_sensors.py _MCU_PIN_MAP), whose worst case is 3.172-3.503 V
# (gen_juicer_power.py _place_linear_rails()). The implied figure's own error is a few tens of mV at most
# (Table 6's +- 10 mV, Table 24's 7.5 mV spread and 1200 ppm/V, one code of rounding), so
# 3.1 V leaves it 72 mV below the rail's low corner; 3.6 V is VDD/VDDA's maximum (Table 21,
# p.41). Outside, the pair is no reading: a VREFINT of a few counts (VREFEN unset, or a sampling
# time under Table 24's 4 us) read a 5.0 V pack as 2506 V.
VDDA_MIN_MV, VDDA_MAX_MV = 3100, 3600
# The highest reading a real pack can give. Above it is no reading: the 10k from VBAT_ADC to
# GND (gen_juicer_sensors.py _place_float_bypass_vbat()), open or missing saturates PA0 at 4095, which reads
# 4 x VDDA, at least 4 x VDDA_MIN_MV = 12 400 mV, whatever the pack (re-review 1, N-1). Packs
# are charged off the box (Step 9e); no NP-F vendor publishes a charge voltage, so a full pack is
# taken as 8.45 V (an assumption, parent spec section 5). Read at its worst, as a linear sum:
# + 0.15 % for the string at 0.1 % resistors (H-3; 1 %: + 1.5 %); + 2.12 % measurement
# (DS12991 Rev 6: Table 6's 0.33, Table 24's 0.62 + 0.02 + 0.10, TUE and noise of both
# conversions 0.42 + 0.19 + 0.24 + 0.11, rounding 0.09):
#   8450 x 1.0227 = 8642 mV at 0.1 %;  8450 x 1.0362 = 8756 mV at 1 %.
# 9000 sits above both and far below 12 400. At 5 % resistors (+ 7.7 %) it would be ~9280 mV:
# raise the ceiling to 9500 then, and say why. The same ceiling applies to each pack reading.
VBAT_MAX_MV = 9000
DIP_WORD_BITS = 16


@dataclass(frozen=True)
class ArmInputs:
    abd_out_high: bool            # True = air, internal error, or sensor absent
    air_sensor_bypassed: bool     # physical link on the board, never software
    reservoir_above_float: bool
    dip_preset_steps: int
    battery_ok: bool
    gate_open: bool               # ARM_GATE_X = RUN_PERMIT AND PARK_N AND STALL_N is HIGH (R1; STALL_N since Step 9p)
    gate_silent: bool             # the gate's closure has had no STEP in it (gate_silent_at)
    doses_within_limit: bool      # False once the doses and the requests disagree (DoseLimit)
    press_within_limit: bool      # False from a PRIME or PURGE too long until it is let go (PressLimit)

    def __post_init__(self) -> None:
        # An unknown input must never read as permission: None is falsy, and would arm
        # through `abd_out_high`. Refuse loudly instead.
        for name in ("abd_out_high", "air_sensor_bypassed", "reservoir_above_float",
                     "battery_ok", "gate_open", "gate_silent", "doses_within_limit",
                     "press_within_limit"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"ArmInputs.{name} must be a bool, got {getattr(self, name)!r}")
        if type(self.dip_preset_steps) is not int:
            raise TypeError(
                f"ArmInputs.dip_preset_steps must be an int, got {self.dip_preset_steps!r}")


def preset_is_legal(steps: int) -> bool:
    if steps % STEPS_PER_REVOLUTION:
        return False
    return MIN_REVOLUTIONS <= steps // STEPS_PER_REVOLUTION <= MAX_REVOLUTIONS


# The reasons ARM is withheld, as bits (plan 2026-11-07 Task 6). The status line names them in
# this order (status_link.WHY_NAMES): bit k is REASON_NAMES[k].
REASON_AIR = 1
REASON_FLOAT = 2
REASON_BATTERY = 4
REASON_PRESET = 8
REASON_GATE = 16
REASON_ANNOUNCING = 32     # never from withheld_by: a frame playing, or an arm or announcement due
REASON_STALL = 64          # in place of REASON_GATE: the gate closed with no STEP since (Step 9u, R-L106)
REASON_LIMIT = 128         # the doses and the requests disagree (Step 9u, R-L113)
REASON_PRIME = 256         # PRIME or PURGE ran too long, and is not let go yet (Step 9u)
REASON_NAMES = WHY_NAMES


def withheld_by(i: ArmInputs) -> int:
    """Every input that withholds ARM, as REASON_* bits; 0 means nothing does.

    Air is a reason only without the bypass link: with the link set (the first build, J8 empty)
    ABD_OUT is ignored whatever it reads (spec 6.4). A closed gate is a reason like the others:
    ARM_SW asserted into it can only ever be a HIGH on the witness line that ends when the gate
    opens (N-2). It is named REASON_STALL in place of REASON_GATE while its closure is silent
    (gate_silent_at): one or the other, never both, and never less than one of them. Never REASON_ANNOUNCING, which is the arming sequence's, not an input's."""
    return ((REASON_AIR if i.abd_out_high and not i.air_sensor_bypassed else 0)
            | (REASON_FLOAT if not i.reservoir_above_float else 0)
            | (REASON_BATTERY if not i.battery_ok else 0)
            | (REASON_PRESET if not preset_is_legal(i.dip_preset_steps) else 0)
            | ((REASON_STALL if i.gate_silent else REASON_GATE) if not i.gate_open else 0)
            | (REASON_LIMIT if not i.doses_within_limit else 0)
            | (REASON_PRIME if not i.press_within_limit else 0))


def should_arm(i: ArmInputs) -> bool:
    return withheld_by(i) == 0


# ---------------------------------------------------------------------------
# Raw MCU levels -> meaning. Every polarity below is defined by the placed sheet, cited
# per function. Firmware passes levels through and decides nothing.
# ---------------------------------------------------------------------------

def abd_out_high_from_level(level: int) -> bool:
    """ABD_OUT_MCU (PA3) is a plain resistive down-shift of ABD_OUT, non-inverting
    (gen_juicer_sensors.py _place_abd05(), down_shift()): HIGH = air, internal error, sensor
    absent."""
    return level == 1


def reservoir_above_float_from_level(level: int) -> bool:
    """FLOAT_RAW (PA4) is pulled up to +3V3. Contacts CLOSED (reservoir OK) read LOW; OPEN or
    a broken wire (low reservoir) read HIGH (gen_juicer_sensors.py _place_float_bypass_vbat()).
    Only LOW is OK."""
    return level == 0


def air_sensor_bypassed_from_level(level: int) -> bool:
    """AIR_SENSOR_BYPASS (PA5) is pulled up to +3V3. Shunt ABSENT (default) reads HIGH =
    bypass OFF; shunt INSTALLED reads LOW = bypass ON (gen_juicer_sensors.py
    _place_float_bypass_vbat())."""
    return level == 0


def gate_open_from_level(level: int) -> bool:
    """ARM_GATE_X is RUN_PERMIT AND PARK_N AND STALL_N (STALL_N since Step 9p, U208), the
    hardware half of ARM (ARM = ARM_GATE_X AND ARM_SW); HIGH = open. A latched stall closes it
    as PRIME, PURGE and the park do, and reads the same: REASON_GATE. The MCU reads it through a one-way tap (plan reading R1), built at
    Task 9: one non-inverting unit of a +3V3 SN74LVC3G34 on the sequencer sheet (ARM_GATE_X ->
    ARM_GATE_TAP), then 1k to PB14 as ARM_GATE_TAP_MCU (gen_juicer_sequencer.py _place_taps(),
    gen_juicer_sensors.py _place_taps_in()). It reads LOW, closed, when its source is
    unpowered (0 V in; the buffer's Ioff), when the trace into the buffer is open (100k from
    ARM_GATE_X to GND at the buffer's input), and when the trace into PB14 is open (Task 14's
    internal pull-down, which +3V3 levels allow). Only HIGH is open."""
    return level == 1


def queue_overflow_from_level(level: int) -> bool:
    """QUEUE_OVERFLOW = NAND(OVERFLOW_EVENT_N, QUEUE_OVERFLOW_BAR) is HIGH when the latch is set
    (gen_juicer_sequencer.py `_place_queue_guard`), down-shifted non-inverting to PB13."""
    return level == 1


def overflow_clr_mcu_level(clear: bool) -> int:
    """QUEUE_OVERFLOW_CLR_MCU passes through ONE inverter to the active-LOW
    QUEUE_OVERFLOW_CLR_N, so the MCU drives 1 to clear the latch, and its undriven idle (CLR_N
    pulled HIGH) clears nothing."""
    return 1 if clear else 0


def tube_reset_pressed_from_level(level: int) -> bool:
    """TUBE_RESET_N on PB15 (pad 27), reached through 1 k from TUBE_RESET_SW, which carries a
    10 k pull-up to +3V3, 100 nF and the recessed tactile switch (B3F-1002-G) to GND, as built
    at plan Task 10 and its fix round 1 (gen_juicer_sensors.py
    _place_tube_reset(); tests/test_supervisor_sheet.py
    test_the_tube_reset_button_reads_low_when_pressed), so a press reads LOW. A broken wire
    reads HIGH, released, and never resets the count."""
    return level == 0


def vbat_mv_from_adc(vbat_raw: int, vrefint_raw: int, vrefint_cal: int) -> int | None:
    """The pack voltage in mV from one VBAT_ADC conversion and one VREFINT conversion, both
    against the same VDDA (VREF+, pad 5, is tied to +3V3: gen_juicer_sensors.py _MCU_PIN_MAP).

    VDDA = VREFINT_CAL_VDDA_MV * vrefint_cal / vrefint_raw, so the rail's own error cancels:
    VBAT = VBAT_ADC_DIVIDER * VDDA * vbat_raw / ADC_FULL_SCALE. In integer arithmetic, floored,
    so that C matches it bit for bit; C needs uint64 for the numerator (up to
    4 * 3000 * 65535 * 4095). A VREFINT reading of 0 is no reading: None."""
    if vrefint_raw == 0:
        return None
    return ((VBAT_ADC_DIVIDER * VREFINT_CAL_VDDA_MV * vrefint_cal * vbat_raw)
            // (vrefint_raw * ADC_FULL_SCALE))


def vbat_reading(vbat_raw: int, vrefint_raw: int, vrefint_cal: int) -> int | None:
    """vbat_mv_from_adc, or None (no reading) when the inputs cannot be right: a calibration
    word outside [VREFINT_CAL_MIN, VREFINT_CAL_MAX] is no calibration, a pair implying a VDDA
    outside [VDDA_MIN_MV, VDDA_MAX_MV] is no reading, and so is a figure above VBAT_MAX_MV. The
    VDDA test is integer, as C does it:
    VDDA_MIN_MV * vrefint_raw <= VREFINT_CAL_VDDA_MV * cal <= VDDA_MAX_MV * vrefint_raw, which
    also refuses vrefint_raw == 0."""
    if not VREFINT_CAL_MIN <= vrefint_cal <= VREFINT_CAL_MAX:
        return None
    implied = VREFINT_CAL_VDDA_MV * vrefint_cal
    if not VDDA_MIN_MV * vrefint_raw <= implied <= VDDA_MAX_MV * vrefint_raw:
        return None
    mv = vbat_mv_from_adc(vbat_raw, vrefint_raw, vrefint_cal)
    return None if mv > VBAT_MAX_MV else mv


def preset_from_serial(bits) -> int:
    """The DIP word from the 16 PRESET_DATA samples, in the order the hardware delivers them.

    Two cascaded 74HC165 (gen_juicer_sequencer.py:1629-1680). The near stage holds DIP_BIT0-7
    and drives PRESET_DATA; the far stage (DIP_BIT8-15) feeds the near stage's DS, so its bits
    shift out LAST. Each stage's Q7 shows its D7 first. Sampled read-then-clock, the order is
    BIT7, BIT6 .. BIT0, BIT15, BIT14 .. BIT8. A closed DIP position reads 1 (each has a 10k
    pull-down, gen_juicer_sequencer.py:900-926). The DIP value is the step count.
    """
    bits = list(bits)
    if len(bits) != DIP_WORD_BITS or any(b not in (0, 1) for b in bits):
        raise ValueError(f"need exactly {DIP_WORD_BITS} samples of 0/1, got {bits!r}")
    order = list(range(7, -1, -1)) + list(range(15, 7, -1))
    value = 0
    for sample, bit_index in zip(bits, order):
        value |= sample << bit_index
    return value


def preset_from_samples(samples: int) -> int:
    """preset_from_serial over the same 16 samples packed into a uint16: sample k (the k-th
    read of PRESET_DATA) is bit k. This is the form the tick takes them in."""
    if type(samples) is not int or not 0 <= samples <= 0xFFFF:
        raise ValueError(f"need the 16 samples as a uint16, got {samples!r}")
    return preset_from_serial([(samples >> k) & 1 for k in range(DIP_WORD_BITS)])


def read_preset_steps(data_pin, load_pin, clk_pin) -> int:
    """Run the 74HC165 readback through Pin-like objects (`.value()` get/set).

    PRESET_LOAD_MCU passes through ONE inverter (gen_juicer_sensors.py _place_level_shifters()),
    so the MCU's
    1-then-0 is the 74HC165's active-LOW ~PL pulse, and an idle MCU 0 is shift mode.
    PRESET_CLK_MCU is double-inverted (the same function): non-inverting, idle 0, rising edge shifts.
    PRESET_DATA_MCU is a non-inverting down-shift.
    """
    load_pin.value(1)
    load_pin.value(0)
    bits = []
    for _ in range(DIP_WORD_BITS):
        bits.append(1 if data_pin.value() else 0)
        clk_pin.value(1)
        clk_pin.value(0)
    return preset_from_serial(bits)


def arm_inputs_from_levels(abd_out, bypass, float_sw, preset_steps, battery_ok,
                           gate, gate_silent, doses_within_limit,
                           press_within_limit) -> ArmInputs:
    """Raw pin levels to ArmInputs. `battery_ok` is already a meaning, not a level: the tick
    passes its BatteryMonitor's `ok`; so are `gate_silent` and the two limits. `abd_out` is the level the tick trusts, which Task 3 makes
    the level after its QUIET hold."""
    return ArmInputs(
        abd_out_high=abd_out_high_from_level(abd_out),
        air_sensor_bypassed=air_sensor_bypassed_from_level(bypass),
        reservoir_above_float=reservoir_above_float_from_level(float_sw),
        dip_preset_steps=preset_steps,
        battery_ok=battery_ok,
        gate_open=gate_open_from_level(gate),
        gate_silent=gate_silent,
        doses_within_limit=doses_within_limit,
        press_within_limit=press_within_limit,
    )


# MCU output levels. config_frame() and the loop speak NET levels (what the witness mux
# sees); these are the only places the board's output stages are applied.
CFG_PULSE_INVERTED = True      # CFG_PULSE_MCU -> ONE HCT04 stage -> CFG_PULSE (sensors.py:829)
ARM_SW_INVERTED = False        # ARM_SW_MCU -> two stages -> ARM_SW (sensors.py:831)


def cfg_pulse_mcu_level(net_level: int) -> int:
    return 1 - net_level if CFG_PULSE_INVERTED else net_level


def arm_sw_mcu_level(arm: bool) -> int:
    net = 1 if arm else 0
    return 1 - net if ARM_SW_INVERTED else net


def motor_cut_mcu_level(cut: bool) -> int:
    """MOTOR_CUT_MCU is Q203's gate: 1 shorts VREF to GND, and the motor has no current. Undriven, R223
    holds it at 0, which cuts nothing."""
    return 1 if cut else 0


# ---------------------------------------------------------------------------
# Announcement
# ---------------------------------------------------------------------------

def announced_config(inputs: ArmInputs, revolution_period_ms: float, ul_per_dose: float,
                     float_switch_fitted: bool = True) -> JuicerConfig:
    """What the box says about itself, derived from the DIP word and the bypass link
    (spec 2.2.1, 6.4: with the link set, the capability flag is cleared).
    Only meaningful for a legal preset."""
    if not preset_is_legal(inputs.dip_preset_steps):
        raise ValueError(f"illegal preset {inputs.dip_preset_steps}: nothing to announce")
    return JuicerConfig(
        revolutions_per_dose=inputs.dip_preset_steps // STEPS_PER_REVOLUTION,
        revolution_period_ms=revolution_period_ms,
        ul_per_dose=ul_per_dose,
        air_sensor_fitted=not inputs.air_sensor_bypassed,
        float_switch_fitted=float_switch_fitted,
    )


def config_frame(config: JuicerConfig, policy_generation: int = 0) -> list[tuple[int, float]]:
    """The whole disarmed-side contribution, in NET levels, as (level, duration_ms) pairs:
    a HIGH lead above the largest legal T_fault (so the disarmed span reads as a fault under any
    decoder config, spec 2.2), the preamble / revolutions / flags + 1 / policy_generation + 1
    fields (spec 2.2.1; the fourth since plan 2026-11-07 Task 7, R7), a tail as long as the
    lead (option A, CONFIG_FRAME_TAIL_MS), and a final LOW terminator (spec 2.2.1 :141-157).
    The level-0 pulses ride on a HIGH baseline, which is what the line already is while
    disarmed. ARM may be asserted right after: DOSE_PULSE idles LOW, so the terminator
    continues without a seam. Raises ValueError for a generation that is not an int in
    0..POLICY_GENERATION_MAX."""
    if (type(policy_generation) is not int
            or not 0 <= policy_generation <= POLICY_GENERATION_MAX):
        raise ValueError(f"policy_generation must be an int 0-{POLICY_GENERATION_MAX}, got "
                         f"{policy_generation!r}")
    flags = (1 if config.air_sensor_fitted else 0) | (2 if config.float_switch_fitted else 0)
    fields = [PREAMBLE_PULSES, config.revolutions_per_dose, flags + 1, policy_generation + 1]
    out: list[tuple[int, float]] = [(1, CONFIG_LEAD_MS)]
    for f_i, count in enumerate(fields):
        for p in range(count):
            out.append((0, CONFIG_PULSE_MS))
            if p != count - 1:
                out.append((1, CONFIG_INTRA_FIELD_GAP_MS))
        out.append((1, CONFIG_FRAME_TAIL_MS if f_i == len(fields) - 1
                    else CONFIG_FIELD_GAP_MS))
    out.append((0, CONFIG_TERMINATOR_MS))
    return out


def frame_to_transitions(frame, start_ms: float) -> list[Transition]:
    """Walk the durations. Nothing is prepended or appended: the frame owns its lead and
    its terminator, so the transitions are exactly what the supervisor emits."""
    tr = []
    t = start_ms
    for level, dur in frame:
        tr.append(Transition(t, level))
        t += dur
    return tr


@dataclass(frozen=True)
class LoopState:
    armed: bool = False
    announced: JuicerConfig | None = None
    # True between the pass that emitted a frame (leaving the line on its LOW terminator)
    # and the pass that decides, on FRESH inputs, whether to assert ARM.
    pending_arm: bool = False


def loop_step(state: LoopState, inputs: ArmInputs, revolution_period_ms: float,
              ul_per_dose: float, float_switch_fitted: bool = True, policy_generation: int = 0):
    """One pass of the supervisor loop: (new_state, actions). Pure.

    Actions, executed in order by firmware: ("emit", frame) drives CFG_PULSE; ("arm", bool)
    sets ARM_SW; ("cfg_idle",) returns CFG_PULSE to its idle-HIGH net level.

    Announces (spec 2.2.1 :141) on the rising edge of should_arm, and on a configuration
    change while disarmed. ARM is NEVER asserted in the pass that emits the frame: the frame
    takes seconds, so those inputs are stale (spec 6.2.1: arming requires the supervisor to
    have SEEN a liquid line). The frame leaves the line on its LOW terminator; the next pass
    asserts ARM only if should_arm still holds on fresh inputs and the config is unchanged,
    otherwise it returns CFG_PULSE to idle. A change while ARMED cannot be announced (the mux
    shows DOSE_PULSE), so ARM is withdrawn; the next passes re-announce and re-arm.

    Nothing is announced while the ARM gate is closed: should_arm needs it open, and so does
    the announcement of a change while disarmed. A change made while it is closed is announced
    when it opens.

    Every frame carries `policy_generation` (plan 2026-11-07 Task 7): supervisor_tick passes
    BuildInfo.policy_generation, the same value the status line's gen field reads.
    """
    arm = should_arm(inputs)
    config = (announced_config(inputs, revolution_period_ms, ul_per_dose, float_switch_fitted)
              if preset_is_legal(inputs.dip_preset_steps) else None)
    if state.pending_arm:
        if arm and config == state.announced:
            return LoopState(True, config), [("arm", True), ("cfg_idle",)]
        return LoopState(False, state.announced), [("cfg_idle",)]
    if arm:
        if not state.armed:
            return LoopState(False, config, True), [("emit", config_frame(config,
                                                                          policy_generation))]
        if config != state.announced:
            return LoopState(False, state.announced), [("arm", False)]
        return state, []
    actions: list = []
    if state.armed:
        actions.append(("arm", False))
    announced = state.announced
    if (inputs.gate_open and config is not None and announced is not None
            and config != announced):
        actions += [("emit", config_frame(config, policy_generation)), ("cfg_idle",)]
        announced = config
    return LoopState(False, announced), actions


# ---------------------------------------------------------------------------
# The 1 ms tick
# ---------------------------------------------------------------------------

# Nominal values, data not policy (moved from the retired firmware/main.py). Neither is
# carried by the announcement itself, and NOMINAL_REVOLUTION_PERIOD_MS (witness.py's, the one
# published period) does NOT size the
# T_fault lead: CONFIG_LEAD_MS does, from the largest legal T_fault. They only fill
# JuicerConfig's fields, and loop_step compares configs that all carry the same two values.
NOMINAL_UL_PER_DOSE = 0.0
MS_CLOCK_MASK = 0xFFFF_FFFF
# The C core holds every count in a uint32 (plan 2026-11-07 Task 12, H-2): the overflow count, the
# step count and the stored revolution count saturate here, and the status line's seq wraps.
U32_MAX = 0xFFFF_FFFF


def elapsed_ms(now_ms: int, since_ms: int) -> int:
    """Milliseconds from since_ms to now_ms on the 32-bit millisecond clock, correct across
    its wrap (every 49.7 days). Every duration in the tick is measured with this, and nothing
    counts ticks, so a late or missed tick never stretches a segment."""
    return (now_ms - since_ms) & MS_CLOCK_MASK


@dataclass(frozen=True)
class BuildInfo:
    policy_generation: int    # 0-7; 0 is an untagged development build
    fw_version: str           # the full semantic version and git hash, as the status line says it

    def __post_init__(self) -> None:
        # Checked here, once, so that no tick can fail to format its line.
        if type(self.policy_generation) is not int or not 0 <= self.policy_generation <= 7:
            raise ValueError(f"policy_generation must be 0-7, got {self.policy_generation!r}")
        if not fw_version_fits(self.fw_version):
            raise ValueError(f"fw_version must be 1-32 of [0-9A-Za-z.+_-], got "
                             f"{self.fw_version!r}")


@dataclass(frozen=True)
class RawInputs:
    """What the MCU reads, as levels with no meaning yet. All ints, field for field what the
    C core takes."""
    abd_out: int           # ABD_OUT_MCU
    float_sw: int          # FLOAT_RAW
    bypass: int            # AIR_SENSOR_BYPASS
    preset_samples: int    # the 16 PRESET_DATA samples, sample k = bit k
    vbat_raw: int          # VBAT_ADC (PA0), one 12-bit conversion: VBAT / 4 against VDDA
    vrefint_raw: int       # VREFINT, one 12-bit conversion against the same VDDA
    gate: int              # ARM_GATE_X through its one-way tap (R1): 1 = open
    step_count: int        # the STEP timer's 16-bit count (Task 9's STEP tap); 0 at MCU reset
    tube_button: int       # TUBE_RESET_N: 0 = pressed
    queue_overflow: int    # QUEUE_OVERFLOW_MCU (PB13): 1 = the latch is set
    # Step 9e: each pack's fused node, divided like VBAT (1/4), for the status line's `packs=`
    # only -- nothing that decides ARM reads them, and nothing here compares them: `packs=`
    # carries raw volts and the reader applies the threshold. An absent pack or blown fuse reads
    # below 3.00 V, not 0: up to about 1.55 V at 66 C of LTC4414/FET leakage (status_link's
    # `packs`; Step 9m fix round 1, ruling R-L76; the threshold was 1.00 V).
    pack_a_raw: int = 0    # PACK_A_ADC (PA1), one 12-bit conversion against VDDA
    pack_b_raw: int = 0    # PACK_B_ADC (PA7), one 12-bit conversion against VDDA
    # Plan 2026-11-07 Task 15: not a pin but the platform's word on its flash log, 1 when the
    # last write to it failed and no later write of the count has succeeded. Reporting only:
    # the status line's `revs=<n>,unsaved`; nothing that decides ARM, CFG or a persist reads it.
    log_unsaved: int = 0
    # Step 9u: the rises of REWARD_IN, in the MCU's 16-bit TIM1 (REQUEST_TAP_MCU, PA8); 0 at MCU
    # reset. READ AFTER step_count AND BEFORE gate, which the dose limit rests on (dose_limit_step).
    request_count: int = 0

    def __post_init__(self) -> None:
        # As in ArmInputs, an unknown level must never pass for a reading: None == 1 is
        # False, which abd_out_high_from_level would take for liquid.
        for name in ("abd_out", "float_sw", "bypass", "gate", "tube_button", "queue_overflow",
                     "log_unsaved"):
            v = getattr(self, name)
            if type(v) is not int:
                raise TypeError(f"RawInputs.{name} must be an int level, got {v!r}")
            if v not in (0, 1):
                raise ValueError(f"RawInputs.{name} must be 0 or 1, got {v!r}")
        if type(self.preset_samples) is not int:
            raise TypeError(f"RawInputs.preset_samples must be an int, got "
                            f"{self.preset_samples!r}")
        if not 0 <= self.preset_samples <= 0xFFFF:
            raise ValueError(f"RawInputs.preset_samples must be a uint16, got "
                             f"{self.preset_samples!r}")
        for name in ("vbat_raw", "vrefint_raw", "pack_a_raw", "pack_b_raw"):
            v = getattr(self, name)
            if type(v) is not int:
                raise TypeError(f"RawInputs.{name} must be an int, got {v!r}")
            if not 0 <= v <= ADC_FULL_SCALE:
                raise ValueError(f"RawInputs.{name} must be a 12-bit conversion, got {v!r}")
        for name in ("step_count", "request_count"):
            v = getattr(self, name)
            if type(v) is not int:
                raise TypeError(f"RawInputs.{name} must be an int, got {v!r}")
            if not 0 <= v <= STEP_COUNT_MASK:
                raise ValueError(f"RawInputs.{name} must be a uint16, got {v!r}")


@dataclass(frozen=True)
class TickOutputs:
    arm_sw_mcu: int        # the ARM_SW_MCU pin (non-inverting to ARM_SW)
    cfg_pulse_mcu: int     # the CFG_PULSE_MCU pin (ONE inverter to CFG_PULSE)
    overflow_clr_mcu: int  # QUEUE_OVERFLOW_CLR_MCU (ONE inverter to QUEUE_OVERFLOW_CLR_N)
    motor_cut_mcu: int     # MOTOR_CUT_MCU (Q203's gate): 1 takes the motor's current away
    kept: int              # kept_word: what the platform keeps over an MCU reset
    # The revolution count to append to the flash log after this tick (Task 15), or None.
    # Never set on a tick that leaves a frame playing: an erase there would stall it.
    persist_revs: int | None
    # The status line to send after this tick (status_link's format), or None. Output only:
    # nothing in the tick reads it back.
    report: bytes | None


# ---------------------------------------------------------------------------
# The two counters. Neither reads anything the arming policy reads, and neither writes
# anything it reads: the overflow is reported and cleared, never a reason to withhold ARM
# (plan Global Constraints), and the revolution count is a maintenance figure.
# ---------------------------------------------------------------------------

# The reward-queue overflow latch: how long the MCU asserts its clear after each new overflow.
OVERFLOW_CLR_MS = 5


@dataclass(frozen=True)
class OverflowMonitor:
    count: int                  # overflows this session (not persisted), saturating at U32_MAX
    prev_latched: bool          # the latch as the last tick read it
    clr_until_ms: int | None    # the clear is asserted on ticks before this ms, or None
    # The latch read set on the tick its clear ended, and on every tick since: a hardware fault
    # (Task 4 review 1, H-4), reported on the status line, never counted again.
    stuck: bool = False

    @classmethod
    def at_power_up(cls) -> OverflowMonitor:
        """Nothing seen yet. prev_latched is False, so a latch found set on the first tick is
        a change: counted, and cleared (Review Focus 4). POR clears the latch in hardware, but
        an MCU-only reset (the IWDG) does not."""
        return cls(0, False, None, False)


def overflow_step(o: OverflowMonitor, latched: bool, now_ms: int) -> tuple[OverflowMonitor, bool]:
    """One tick of the overflow monitor: (new monitor, assert the clear).

    Each low-to-high change of the latch counts one overflow and asserts the clear for
    OVERFLOW_CLR_MS, timed from now_ms. A latch that stays set (stuck, or not yet cleared) is one
    overflow, however long it stays. A tick that comes late past the clear's end ends it.

    `stuck` (Task 4 review 1, H-4): the latch read set on the tick that ends the clear. That tick
    reads it while the last tick's clear still holds QUEUE_OVERFLOW_CLR_N LOW, which forces the
    latch's output to NOT OVERFLOW_EVENT_N, so it can read set only if OVERFLOW_EVENT_N is stuck
    LOW or the PB13 path is stuck HIGH. A repeated clear would fix neither, so none is made: the
    fault is reported for as long as the latch reads set, and not counted as another overflow.
    The first tick that reads it clear ends it; a set after that is a new overflow."""
    count, clr_until = o.count, o.clr_until_ms
    if latched and not o.prev_latched:
        count = min(count + 1, U32_MAX)        # H-2: saturates, as C's uint32 does
        clr_until = (now_ms + OVERFLOW_CLR_MS) & MS_CLOCK_MASK
    # Before clr_until on the modular clock: 1..OVERFLOW_CLR_MS ms still to go.
    clear = clr_until is not None and 0 < elapsed_ms(clr_until, now_ms) <= OVERFLOW_CLR_MS
    clear_ends_now = clr_until is not None and not clear
    stuck = latched and (o.stuck or clear_ends_now)
    return OverflowMonitor(count, latched, clr_until if clear else None, stuck), clear


# Revolutions since the tube change.
TUBE_RESET_HOLD_MS = 2000       # continuous press, from the first pressed tick
REVS_PERSIST_EVERY = 100        # revolutions between flash appends (Task 15 checks the wear)
STEP_COUNT_MASK = 0xFFFF        # the STEP timer is 16 bits; it wraps every 97 s at 675 Hz
# The most revolutions the count holds (plan 2026-11-07 Task 12, Task 4 review 1 H-2): `steps` is
# a uint32 in C, saturating at U32_MAX, so the count saturates at U32_MAX // 200 = 21 474 836
# revolutions, about 74 days of continuous stepping. A stored count above it is clamped to it.
REVS_MAX = U32_MAX // STEPS_PER_REVOLUTION


@dataclass(frozen=True)
class RevolutionMonitor:
    """Revolutions since the tube was last changed: the objective trigger to recalibrate or
    replace it (parent spec section 9), which is why the count is persisted.

    `steps` counts commanded STEP edges, read through Task 9's one-way tap into a 16-bit MCU
    timer: a +3V3 SN74LVC3G34 unit (STEP -> STEP_TAP), then 1k to PD2, TIM3_ETR in external
    clock mode 2 (gen_juicer_sequencer.py _place_taps()). STEPS_PER_REVOLUTION is the stepper's commanded full-step count, which is exactly what
    STEP carries, so `revs` is steps // STEPS_PER_REVOLUTION. The constant's warning about the
    encoder's counts-per-revolution does not apply here: nothing reads ENCODER_Z or the encoder.
    A revolution counts once its 200th step has been commanded; a partial one is not rounded up.
    """
    steps: int                  # saturating at U32_MAX (H-2)
    hw_last: int                # the timer's count at the last tick
    last_step_ms: int | None    # now_ms of the last tick that saw a new step (Task 5's rest)
    press_since_ms: int | None  # now_ms of the first tick of the current press, or None
    reset_done: bool            # this press has already reset the count
    saved_revs: int             # the count last persisted, or the stored one at power-up

    @property
    def revs(self) -> int:
        return self.steps // STEPS_PER_REVOLUTION

    @classmethod
    def at_power_up(cls, stored_revs: int = 0) -> RevolutionMonitor:
        """From the count the platform read from the flash log. The MCU's STEP timer restarts
        at 0 with the MCU, so hw_last is 0, and a step commanded between the reset and the
        first tick is counted.

        `stored_revs` is a uint32, as the log holds it (anything else is refused). One past
        REVS_MAX, whose steps would not fit C's uint32, is clamped to REVS_MAX, and the clamped
        count is the one taken as saved, so the clamp alone requests no persist (H-2)."""
        if type(stored_revs) is not int or not 0 <= stored_revs <= U32_MAX:
            raise ValueError(f"stored_revs must be a uint32 int, got {stored_revs!r}")
        stored_revs = min(stored_revs, REVS_MAX)
        return cls(stored_revs * STEPS_PER_REVOLUTION, 0, None, None, False, stored_revs)


def revolution_step(r: RevolutionMonitor, step_count_hw: int, reset_pressed: bool,
                    now_ms: int) -> RevolutionMonitor:
    """One tick of the revolution counter. Pure.

    The new steps are (step_count_hw - hw_last) & 0xFFFF, so the timer's wrap loses nothing as
    long as fewer than 65 536 steps fall between two ticks: STEP runs at 675 Hz, and plan
    Task 13 bounds the gap between ticks below 103 ms, so at most 70 do. The tube reset fires
    once per press, on the first tick at least TUBE_RESET_HOLD_MS after the press's first
    pressed tick, measured from now_ms. Any tick that reads the button released ends the
    press, so a bounce restarts the hold; a new step does not. A reset sets steps to 0,
    discarding this tick's new steps with the rest."""
    delta = (step_count_hw - r.hw_last) & STEP_COUNT_MASK
    steps = min(r.steps + delta, U32_MAX)      # H-2: saturates, as C's uint32 does
    last_step_ms = now_ms if delta else r.last_step_ms
    if not reset_pressed:
        return RevolutionMonitor(steps, step_count_hw, last_step_ms, None, False, r.saved_revs)
    press_since = now_ms if r.press_since_ms is None else r.press_since_ms
    reset_done = r.reset_done
    if not reset_done and elapsed_ms(now_ms, press_since) >= TUBE_RESET_HOLD_MS:
        steps, reset_done = 0, True
    return RevolutionMonitor(steps, step_count_hw, last_step_ms, press_since, reset_done,
                             r.saved_revs)


def persist_due(r: RevolutionMonitor) -> bool:
    """A persist is due every REVS_PERSIST_EVERY revolutions past the last one, and after a tube
    reset. A reset is the only thing that lowers the count, so "after a reset" is revs below the
    count last saved; a reset that leaves the count where the log already has it (0) writes
    nothing."""
    return r.revs - r.saved_revs >= REVS_PERSIST_EVERY or r.revs < r.saved_revs


# ---------------------------------------------------------------------------
# The limit on doses, whatever the cause (ruling R-L113; Step 9u). Both counts are the hardware's
# own (STEP on TIM3, REWARD_IN on TIM1), so a late tick loses none.
# ---------------------------------------------------------------------------

# The most requests that can be owed a dose at once: the queue's 15 (a 74HC193, QUEUE_ROOM), and one
# taken from it whose first STEP this tick has not read yet. A refused request can add no more.
DOSE_CREDIT_MAX = 16
# This long with no STEP is the gap between two doses. A step is 1.4815 ms (675 Hz) and a gap at
# least 49.6 ms, so 10 ms is far from both, at any HSI16 error and with the reads' own jitter.
DOSE_GAP_MS = 10
# A step is under 1.5 ms of the MCU's own at any HSI16 error, so a tick that comes G ms after the last
# with n new steps had none for G - 1.5 n of them, but for one step and 1 ms of read jitter. At
# DOSE_LATE_GAP_MS or more of that, the late tick covered a gap: a dose under way never shows it, and of a
# 49.6 ms gap at most 10 + 13 + 13 ms can escape both this and DOSE_GAP_MS.
DOSE_LATE_GAP_MS = 13
# A dose is the preset's STEP edges, or one more (the first may be a runt, spec section 2.2); 3 to spare.
DOSE_STEPS_SLACK = 4
# This long with no STEP and no request, and nothing is owed: a waiting dose's first STEP comes within
# 53 ms of the last dose's end or of its request (the 51.1 ms gap, the hold-offs' 0.1 ms, a step), 54 ms of a
# fast MCU's. So a credit left then was a request the queue refused or never saw, and it is dropped;
# and if a request the queue must have taken is among them, STEP or its tap is dead. A latched
# stall closes the gate and never reaches this.
DOSE_IDLE_MS = 100
# Ticks with steps in them, the box disarmed and the gate open, that make a fault: about 12 ms. PRIME,
# PURGE and the park close the gate before they step.
STRAY_STEP_TICKS = 8


@dataclass(frozen=True)
class DoseLimit:
    """Requests against doses, since the arm. `latched` is the stop: set once, and cleared only by a
    power cycle (kept_word carries it over a reset)."""
    req_last: int               # the request timer's count at the last tick
    credit: int                 # how many more doses may start, 0..DOSE_CREDIT_MAX
    left: int                   # how many more STEP edges the dose under way may give
    between: bool               # no dose is under way
    last_req_ms: int | None     # now_ms of the last tick that saw a request
    # A request the queue must have taken: the only one within a tick either side, ARM up throughout.
    single: bool                # the last tick saw one, and may prove to be that
    req_quiet: bool             # the last tick saw none, with ARM up
    due_ms: int | None          # one was taken and no STEP has come; since when, or None
    stray: int                  # ticks with steps while disarmed, the gate open, in a row
    was_open: bool              # the gate read open on the last tick, with ARM_SW already LOW before it
    latched: bool

    @classmethod
    def at_power_up(cls, latched: bool = False) -> DoseLimit:
        """TIM1 restarts at 0 with the MCU. `latched` is what the last run kept (kept_word)."""
        return cls(0, 0, 0, True, None, False, False, None, 0, False, latched)


def dose_limit_step(d: DoseLimit, request_count_hw: int, new_steps: int, last_step_ms: int | None,
                    arm_sw: bool, gate_open: bool, dose_steps: int, gap_ms: int,
                    now_ms: int) -> DoseLimit:
    """One tick of the dose limit. Pure. `new_steps` is this tick's new STEP edges, `last_step_ms` the
    last tick with any (this one's included), `arm_sw` what the last tick drove, `gate_open` what
    this one read, `dose_steps` the announced preset (a DIP change drops ARM_SW on the tick that reads
    it), and `gap_ms` the time since the last tick.

    THE RULE. While armed, each request gives one credit and each dose takes one as it starts. It
    latches the stop at
    1. a dose that starts with no credit;
    2. an unbroken run of steps longer than a dose, whatever the credit;
    3. a request the queue must have taken, and no STEP for DOSE_IDLE_MS;
    4. steps that go on while disarmed with the gate open, which ARM_SW cannot stop; the cut does.
    A dose starts at the first STEP after a gap (DOSE_GAP_MS without one).

    IT IS BUILT NOT TO STOP A HEALTHY BOX, and in one rare case it does: a request made while a whole closure
    of the gate hides between two ticks trips rule 3 (spec section 3.1, open item R1). Otherwise not, because `credit` is never less than the doses the queue still
    owes: each of those was a REWARD_IN edge, counted before its first STEP is (a request is 40-76 us
    old when it reaches the queue, and the platform reads the STEP count first). The cap is the queue's
    own depth. Disarmed, the queue is held empty, so nothing is owed but a request in the last ~76 us,
    which may still be on its way to the queue as ARM rises: one, if this tick saw any. PRIME, PURGE and
    the park close the gate before their first STEP, and the platform reads the gate last, so their
    steps are never read with it open. A late tick's steps may be the end of one dose, the start of the
    next, or both; it only marks the gap, and the next tick's steps take the credit. Nor does a late tick
    (DOSE_LATE_GAP_MS or more) latch rule 1 or 2: a button pressed and let go inside it steps the motor with the
    gate open at both reads. It leaves no credit or no steps, so the next tick with a step latches.

    IT MAY GIVE TOO MUCH CREDIT, never too little: a request refused by a full queue (one, by the cap),
    or edges too close for the queue to count (up to DOSE_CREDIT_MAX), until DOSE_IDLE_MS."""
    new = (request_count_hw - d.req_last) & STEP_COUNT_MASK
    last_req_ms = now_ms if new else d.last_req_ms
    if not (arm_sw and gate_open):
        stray = 0
        if gate_open and d.was_open and (new_steps or d.stray):
            stray = d.stray + (1 if new_steps else 0)
            if not new_steps and elapsed_ms(now_ms, last_step_ms) >= DOSE_GAP_MS:
                stray = 0
        return DoseLimit(request_count_hw, 1 if new else 0, 0, True, last_req_ms, False, False, None,
                         min(stray, STRAY_STEP_TICKS), gate_open,
                         d.latched or stray >= STRAY_STEP_TICKS)
    credit = min(d.credit + new, DOSE_CREDIT_MAX)
    left, between, latched, due_ms = d.left, d.between, d.latched, d.due_ms
    if new_steps:
        due_ms = None                               # STEP and its tap are alive
        late = gap_ms >= DOSE_LATE_GAP_MS
        if 2 * gap_ms >= 3 * new_steps + 2 * DOSE_LATE_GAP_MS or (between and late and credit == 0):
            between = True
        else:
            if between:
                latched = latched or credit == 0
                credit = max(credit - 1, 0)
                left, between = dose_steps + DOSE_STEPS_SLACK, False
            latched = latched or (new_steps > left and not late)
            left = max(left - new_steps, 0)
    else:
        quiet_ms = None if last_step_ms is None else elapsed_ms(now_ms, last_step_ms)
        between = between or quiet_ms is None or quiet_ms >= DOSE_GAP_MS
        if ((quiet_ms is None or quiet_ms >= DOSE_IDLE_MS)
                and (last_req_ms is None or elapsed_ms(now_ms, last_req_ms) >= DOSE_IDLE_MS)):
            credit = 0
        if due_ms is None:
            if d.single and not new:
                due_ms = now_ms
        elif new > 1:
            due_ms = now_ms                         # edges this close can hold a start off (BUSY)
        elif elapsed_ms(now_ms, due_ms) >= DOSE_IDLE_MS:
            latched = True
    return DoseLimit(request_count_hw, credit, left, between, last_req_ms, d.req_quiet and new == 1,
                     new == 0, due_ms, 0, False, latched)


# ---------------------------------------------------------------------------
# The limit on PRIME and PURGE (the owner's "Yes, with a generous limit", 2026-12-24).
# ---------------------------------------------------------------------------

# 120.0 s at 675 steps/s: 405 revolutions, 20.25 mL at 50 uL. Twice the longest normal fill, 10 mL (spec
# section 12's session prime, 5-10 mL: up to two volumes of section 8's 5.0 mL line), which takes 59.3 s.
# Counted in steps, so it is a volume, and no clock's error or late tick moves it.
PRESS_LIMIT_STEPS = 81_000
# No STEP for this long, and the button is let go. While it is held, and through the park, one comes every
# 1.48 ms, the motor cut or not.
PRESS_LET_GO_MS = 100


@dataclass(frozen=True)
class PressLimit:
    """The run of steps under way with the gate closed: a button held, and its park."""
    steps: int          # 0..PRESS_LIMIT_STEPS
    last_ms: int        # now_ms of the last tick with a STEP, or of the power-up
    over: bool          # it reached the limit, and has not been let go

    @classmethod
    def at_power_up(cls, now_ms: int, steps: int = 0, over: bool = False) -> PressLimit:
        return cls(steps, now_ms, over)


def press_limit_step(p: PressLimit, gate_open: bool, new_steps: int, now_ms: int) -> PressLimit:
    """One tick of the limit on PRIME and PURGE. Pure.

    WHAT IT SEES. The MCU has no tap on the buttons: only that the gate is closed and STEP runs. That is
    PRIME, PURGE, their park, a lead shorted to GND, and any fault that looks like them.

    LETTING GO. The cut takes the motor's current, not STEP, so while the button is held STEP runs on. Let
    go, the park steps on; its rotor stands still, so the stall trip ends it, within 255 steps (378 ms),
    and STEP stops. PRESS_LET_GO_MS later the motor has its current back. The stall stays latched, so the box
    gives nothing until the next PRIME, which clears it, fills on and parks on the index as ever. A press
    before the let-go is seen is the same press: the cut holds. So staff let go for a second.

    A press that ends short of the limit starts the next from 0."""
    if new_steps:
        steps = p.steps if gate_open else min(p.steps + new_steps, PRESS_LIMIT_STEPS)
        return PressLimit(steps, now_ms, p.over or steps >= PRESS_LIMIT_STEPS)
    if elapsed_ms(now_ms, p.last_ms) >= PRESS_LET_GO_MS:
        return PressLimit(0, p.last_ms, False)
    return p


def stop_the_motor() -> tuple[bool, bool]:
    """What the box does about either limit, and the only place that does it: (ARM_SW, the cut). ARM_SW LOW
    ends a dose at once and empties the queue. The cut (MOTOR_CUT_MCU) takes the motor's current away, and
    so stops the steps that do not pass through ARM: PRIME, PURGE, and a net of their logic stuck."""
    return False, True


# What the platform keeps over an MCU reset, in RAM a reset does not clear, so that no watchdog releases a
# stop: the limit's latch, and the press under way. A power-up clears it (firmware/platform/g030/kept.c).
KEPT_LIMIT = 1 << 31
KEPT_PRESS = 1 << 30
KEPT_STEPS_MASK = (1 << 17) - 1         # PRESS_LIMIT_STEPS fits


def kept_word(limit: DoseLimit, press: PressLimit) -> int:
    return (KEPT_LIMIT if limit.latched else 0) | (KEPT_PRESS if press.over else 0) | press.steps


# ---------------------------------------------------------------------------
# What closed the gate: a stall, or a button (the owner's option (i), ruling R-L106; Step 9u). It names
# the reason only; the gate withholds ARM either way.
# ---------------------------------------------------------------------------

GATE_SILENT_MS = 10             # a closure this old with no STEP in it is a stall
GATE_OPEN_TICKS = 3             # open ticks in a row that end a closure; the board makes a 0.37 ms one


@dataclass(frozen=True)
class GateClosure:
    """The gate's closure under way. PRIME, PURGE and the park step from its start; a jam closes the
    gate as its steps stop."""
    closed: bool                # a closure is under way
    since_ms: int               # now_ms of its first tick
    second_next: bool           # the tick after this one is its second
    moved: bool                 # a STEP since the first tick
    open_ticks: int             # open ticks in a row so far, under GATE_OPEN_TICKS

    @classmethod
    def at_power_up(cls) -> GateClosure:
        return cls(False, 0, False, False, 0)


def gate_closure_step(g: GateClosure, gate_open: bool, new_steps: int, now_ms: int) -> GateClosure:
    """One tick. Pure. The platform reads the STEP count just before the gate, so a jam's own last
    step can land between the two and reach the count one tick later: a single edge on the closure's
    second tick is not motion. A button's steps go on after it."""
    if not g.closed:
        return GateClosure(True, now_ms, True, False, 0) if not gate_open else g
    open_ticks = g.open_ticks + 1 if gate_open else 0
    if open_ticks >= GATE_OPEN_TICKS:
        return GateClosure.at_power_up()
    moved = g.moved or new_steps > (1 if g.second_next else 0)
    return GateClosure(True, g.since_ms, False, moved, open_ticks)


def gate_silent_at(g: GateClosure, now_ms: int) -> bool:
    return g.closed and not g.moved and elapsed_ms(now_ms, g.since_ms) >= GATE_SILENT_MS


# ---------------------------------------------------------------------------
# The battery. It reads nothing the arming state writes; the arming reads only its `ok`.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BatteryMonitor:
    """The rested pack voltage over consecutive VBAT_WINDOW_MS windows.

    `filtered_mv` is the last window's integer mean of its rested samples (sum // n), or None
    before any window has had VBAT_MIN_SAMPLES of them, or after a window whose rested ticks
    were mostly unread (then `ok` is False too, so nothing reports a figure). `ok` carries the
    hysteresis: it turns on at filtered_mv >= VBAT_ON_MV and off at filtered_mv < VBAT_OFF_MV,
    and is False until the first full window (Review Focus 4). The window under way started at
    `window_start_ms` and holds `window_n` rested samples summing to `window_sum`, and
    `window_bad` rested ticks that gave no reading (review 1, I-1)."""
    filtered_mv: int | None
    ok: bool
    window_start_ms: int
    window_sum: int
    window_n: int
    window_bad: int = 0

    @classmethod
    def at_power_up(cls, now_ms: int) -> BatteryMonitor:
        """No reading yet, so not ok: an MCU reset starts over, as POR does."""
        return cls(None, False, now_ms, 0, 0, 0)


def battery_step(b: BatteryMonitor, vbat_mv: int | None, rested: bool,
                 now_ms: int) -> BatteryMonitor:
    """One tick of the battery monitor. Pure.

    First, on the first tick at least VBAT_WINDOW_MS after the window's start (measured from
    now_ms, so a late tick never stretches the next window), the window closes:
    - if most of its rested ticks gave no reading (window_bad > window_n, more than half), it
      closes not OK with no figure (filtered_mv None): a VREFINT or calibration that has gone
      bad must not hold a stale OK (review 1, I-1);
    - otherwise, with at least VBAT_MIN_SAMPLES rested samples, their mean becomes filtered_mv
      and `ok` follows the hysteresis;
    - otherwise filtered_mv and `ok` are kept.
    The next window starts at now_ms. Then this tick joins the window under way if it is rested:
    as a sample if it is a reading, as a bad tick if not (vbat_mv None). A tick taken while the
    motor steps is neither: a sustained 4/s burst leaves no rested tick at all, so the figure
    holds."""
    filtered, ok = b.filtered_mv, b.ok
    start, total, n, bad = b.window_start_ms, b.window_sum, b.window_n, b.window_bad
    if elapsed_ms(now_ms, start) >= VBAT_WINDOW_MS:
        if bad > n:
            filtered, ok = None, False
        elif n >= VBAT_MIN_SAMPLES:
            filtered = total // n
            ok = filtered >= VBAT_OFF_MV if ok else filtered >= VBAT_ON_MV
        start, total, n, bad = now_ms, 0, 0, 0
    if rested:
        if vbat_mv is None:
            bad += 1
        else:
            total, n = total + vbat_mv, n + 1
    return BatteryMonitor(filtered, ok, start, total, n, bad)


def rested_at(r: RevolutionMonitor, now_ms: int) -> bool:
    """A tick is rested when no STEP edge was seen on it and none within VBAT_REST_MS, from the
    revolution counter's last_step_ms after this tick's step (Task 4). A STEP edge is seen on
    the first tick after it, so the rest is never shorter than VBAT_REST_MS. No step seen since
    power-up is rested."""
    return r.last_step_ms is None or elapsed_ms(now_ms, r.last_step_ms) >= VBAT_REST_MS


@dataclass(frozen=True)
class FramePlayer:
    """A frame on the line. `segments` are config_frame's (net level, ms) in whole ms.
    `segment` is the one playing, and `start_ms` the tick it started on: the frame's first
    tick for segment 0, and for every later one the tick that ended the segment before it
    (RE-ANCHORING, plan 2026-11-07 Task 7 fix round 1, ruling F-R10). A late tick therefore
    lengthens the segment it ends by its lateness and never shortens a later one; the frame
    grows by the stall. Timed from the frame's start instead, a stall in the last config
    pulse shortened the tail by the stall, and under the largest legal T_fault a tail cut to
    under 1400 ms was a Dose (Task 7 review 1, I-1). `then` holds the actions loop_step listed
    after the emit; they run on the tick that ends the last segment. `gate_closed_seen`
    latches if any tick of the frame reads the ARM gate closed; at the frame's end it cancels
    a pending arm (R2).

    A late tick abandons the frame (ruling F-R11a, plan 2026-11-07 Task 7 fix round 1b),
    except in the tail, which it only lengthens (ruling F-R11c, fix round 2): see
    abandon_frame. `segments` is then the abandon's LOW, if any, followed by the whole frame,
    and `lead_index` says which. `then` and `gate_closed_seen` carry over, so the replay ends
    as the frame would have: an abandoned attempt never arms.

    `long_gap` marks an attempt that may be unannounced: it latches when a gap between ticks
    over TICK_GAP_BOUND_MS falls while the frame plays (ruling F-R12a, plan 2026-11-07 Task 7
    fix round 2b), and the first frame after a power-up or reset starts with it set (ruling
    F-R14, fix round 3). It carries through abandons, and the attempt it is set in ends in a
    replay instead of the deferred actions: see replay_after_a_long_gap. A marked attempt
    may also be merged with a partial frame before it, so a late tick in its first preamble
    pulse restarts the lead without the LOW (ruling F-R15): see abandon_frame."""
    segments: tuple[tuple[int, int], ...]
    start_ms: int
    then: tuple
    gate_closed_seen: bool = False
    segment: int = 0
    lead_index: int = 0                 # where the frame's lead is in `segments`: 1 after an
                                        # abandon's LOW, else 0 (ruling F-R11a)
    low_since_ms: int | None = None     # with that LOW playing, the tick its LOW run began
    long_gap: bool = False              # this attempt may be unannounced (F-R12a, F-R14)


@dataclass(frozen=True)
class SupervisorState:
    loop: LoopState
    player: FramePlayer | None
    arm_sw: bool           # ARM_SW as commanded
    cfg_net: int           # the CFG_PULSE net level as commanded
    overflow: OverflowMonitor
    revs: RevolutionMonitor
    battery: BatteryMonitor
    vrefint_cal: int       # the chip's VREFINT_CAL, read once by the platform at power-up
    # The status line's own bookkeeping. Nothing that decides ARM, CFG or a persist reads them.
    report_seq: int = 0                 # the seq the next line carries
    last_report_ms: int | None = None   # now_ms of the last line sent, None before the first
    last_report_key: tuple | None = None  # what it said: (armed, why, cfg)
    report_seen: int = 0                # every reason that held on a tick since the last line
    # now_ms of the tick before this one, None before the first: only the abandon reads it.
    last_tick_ms: int | None = None
    # Whether a frame has started since the power-up or reset this state began at. The
    # first one has not, and plays marked (ruling F-R14): see _arm_policy.
    framed_since_power_up: bool = False
    # Step 9e: pack A's and pack B's monitors, filtered exactly as `battery` is, for the status
    # line's `packs=` only. Their `ok` is computed and read by nothing: ARM follows `battery`
    # (VBAT, the ORed rail). None until the first tick (a state built without them).
    packs: tuple[BatteryMonitor, BatteryMonitor] | None = None
    # Step 9u: the dose limit, and what the gate's closure is.
    limit: DoseLimit = DoseLimit.at_power_up()
    closure: GateClosure = GateClosure.at_power_up()
    press: PressLimit = PressLimit.at_power_up(0)

    @classmethod
    def at_power_up(cls, now_ms: int, stored_revs: int = 0,
                    vrefint_cal: int = 0, kept: int = 0) -> SupervisorState:
        """Disarmed, nothing announced, the CFG net at its disarmed idle (HIGH): what the
        board's pulls already hold before the first tick. No overflow seen, and the revolution
        count resumed from `stored_revs`, the count the platform read from the flash log. The
        battery is not OK, and its first window starts at now_ms. `vrefint_cal` is the
        factory calibration the platform read, unfiltered; vbat_reading judges it. Its default,
        0, is outside the band, so a platform that never supplies it gets no reading and never
        arms. `kept` is the last kept_word before an MCU reset, and 0 at a power-up."""
        if type(vrefint_cal) is not int or not 0 <= vrefint_cal <= 0xFFFF:
            raise ValueError(f"vrefint_cal must be a uint16 int, got {vrefint_cal!r}")
        return cls(LoopState(), None, False, 1, OverflowMonitor.at_power_up(),
                   RevolutionMonitor.at_power_up(stored_revs),
                   BatteryMonitor.at_power_up(now_ms), vrefint_cal, 0, None, None, 0,
                   packs=(BatteryMonitor.at_power_up(now_ms),
                          BatteryMonitor.at_power_up(now_ms)),
                   limit=DoseLimit.at_power_up(bool(kept & KEPT_LIMIT)),
                   press=PressLimit.at_power_up(
                       now_ms, min(kept & KEPT_STEPS_MASK, PRESS_LIMIT_STEPS), bool(kept & KEPT_PRESS)))


def frame_segments(frame) -> tuple[tuple[int, int], ...]:
    """config_frame's output in whole milliseconds, which is what the 1 ms tick can play."""
    if any(ms != int(ms) or ms <= 0 for _, ms in frame):
        raise ValueError(f"every frame segment must be a positive whole ms, got {frame!r}")
    return tuple((int(level), int(ms)) for level, ms in frame)


# A LATE TICK ABANDONS THE FRAME (ruling F-R11a, plan 2026-11-07 Task 7 fix round 1b), BUT
# NEVER IN THE TAIL (ruling F-R11c, fix round 2; abandon_frame).
# The threshold comes from the timing budget. A tick g ms after the one before it writes the
# CFG_PULSE edge it carries g - TICK_MS ms later than a punctual tick would have. The witness's
# tolerance leaves J_edge + r_rec <= 0.6 ms on a 100 ms field gap once HSI16's error is taken
# (DS12991 Rev 6 Table 38; witness.py, THE TOLERANCE; Task 7 review 1, I-3), so an edge more
# than EDGE_JITTER_ALLOWANCE_MS late is outside it: g > TICK_MS + EDGE_JITTER_ALLOWANCE_MS =
# 1.6 ms. Ticks fall on whole ms, so the first late gap is 2 ms.
TICK_MS = 1
EDGE_JITTER_ALLOWANCE_MS = 0.6
FRAME_LATE_TICK_MS = int(TICK_MS + EDGE_JITTER_ALLOWANCE_MS) + 1          # 2
# An abandoned field or intra-field gap that has already run this long goes straight to the
# lead, without the LOW. Closed by a LOW, a HIGH after three fields that the witness records as
# CONFIG_OLD_TAIL_MIN_MS (300 ms) or more reads as a frame from before Task 7, which announced
# generation None or, from a cut field, a wrong configuration (Task 7 fix round 1b's probe:
# 6144 of 2.8 M decodes, every one a stall of 200 ms or more). The supervisor's ms are HSI16's,
# up to 2.93 % short at DS12991 Table 38's slow -40-85 C corner, so the gap the witness sees is
# up to 1.0293 times the gap played: it must stay under 300 / 1.0293 = 291.5 ms. And every gap
# within Task 13's 103 ms bound on the gap between ticks (a field gap ends by 100 + 103 =
# 203 ms) must get the LOW, so that its replay is announced. 250 ms sits between the two; the
# ruling's 300 ms, measured on the supervisor's own clock, let a 299 ms gap read as 304.6 ms at
# the slow 0-85 C corner. Reaching 250 ms takes one gap between ticks of 151 ms or more, past
# the bound, which Task 13's IWDG ends in a reset (ruling F-R13). A gap that goes to the lead
# merges the partial with the attempt after it: marked (F-R12a), that attempt replays before it
# arms, and a late tick in its first preamble pulse restarts the lead without a LOW (F-R15).
# Its announcement is lost, and misread only if a stall holds that one pulse LOW for more than
# 35 ms, which closes the merged scan: the residual ruling F-R15a accepts, after a reset or
# loss of power (test_the_f_r15a_residual_*). A consumer attributes an arm only to the
# announcement within one frame before it (ruling F-R16b, spec §2.2), the true one.
ABANDONED_GAP_TO_LEAD_MS = 250


def in_the_tail(player: FramePlayer) -> bool:
    """Whether the player is in its frame's tail: the HIGH after the last config field,
    before the terminator (ruling F-R11c, plan 2026-11-07 Task 7 fix round 2)."""
    return player.segment == len(player.segments) - 2      # an abandon's LOW leads, never ends


def abandon_frame(player: FramePlayer, now_ms: int) -> FramePlayer:
    """The player after a late tick abandons its frame (rulings F-R11a, F-R11c). Pure.

    A late tick in the frame's tail does not abandon it (F-R11c): the player is returned
    unchanged, and re-anchoring (frame_advance) can then only lengthen the tail, never
    shorten it, so the frame still ends in its full tail and terminator. Were it abandoned
    there, the partial frame would end in a tail of 300-1400 ms closed by a LOW, which a
    record that starts inside the frame, three fields from its end, reads as a frame from
    before Task 7: a wrong announcement (Task 7 re-review 1, N-1).

    Inside the frame's lead, the lead restarts from now_ms. Anywhere after it, the line goes
    LOW for CONFIG_TERMINATOR_MS in all, counting a LOW already playing (a pulse, the
    terminator, or an earlier abandon's LOW) from the tick it began; then the fresh lead and
    the whole frame, re-anchored from now_ms as ever. The LOW closes what was played as an
    attempt of its own, so the decoder reads it alone (unreadable, or the true frame if only
    its terminator was cut) and the replay, after its lead, as the frame. Without it every
    HIGH from the partial to the replay is one scan of five or more fields: a Fault, and the
    replay's announcement lost (Task 7 fix round 1b). Three cases go straight to the lead: a
    LOW that has already lasted CONFIG_TERMINATOR_MS; a field or intra-field gap (never the
    tail) that has already run ABANDONED_GAP_TO_LEAD_MS; and, in an attempt marked long_gap,
    a late tick in the frame's first preamble pulse (ruling F-R15, plan 2026-11-07 Task 7 fix
    round 3). A marked attempt is the first after a power-up or reset, or one in which a gap
    past TICK_GAP_BOUND_MS fell, so a partial frame cut by the reset or by a gap sent to the
    lead may still be open before it: its HIGH, the reset's and this lead are one HIGH of
    1400 ms or more, and the LOW, closing that scan after its last field, would read as a
    four-field frame with a lower generation (Task 7 re-review 2, N2-3). Without the LOW the
    pulse's short LOW opens a fifth field, a Fault. The attempt stays marked, so it replays."""
    if in_the_tail(player):
        return player                              # F-R11c: the tail only lengthens
    frame = player.segments[player.lead_index:]
    at = player.segment - player.lead_index        # in the frame; -1 is the abandon's LOW
    level, _ = player.segments[player.segment]
    restart = replace(player, segments=frame, lead_index=0, segment=0, start_ms=now_ms,
                      low_since_ms=None)
    if at == 0:
        return restart                             # in the lead
    if level == 0:
        if at == 1 and player.long_gap:
            return restart                         # F-R15: the first preamble pulse, marked
        low_since = player.low_since_ms if at == -1 else player.start_ms
        low = int(CONFIG_TERMINATOR_MS) - elapsed_ms(now_ms, low_since)
        if low <= 0:
            return restart
    else:
        if elapsed_ms(now_ms, player.start_ms) >= ABANDONED_GAP_TO_LEAD_MS:
            return restart                         # a field or intra-field gap, 250 ms or more
        low, low_since = int(CONFIG_TERMINATOR_MS), now_ms
    return replace(player, segments=((0, low),) + frame, lead_index=1, segment=0,
                   start_ms=now_ms, low_since_ms=low_since)


# NEVER ARM ON AN ATTEMPT THAT MAY BE UNANNOUNCED (ruling F-R12a, plan 2026-11-07 Task 7 fix
# round 2b; re-scoped by ruling F-R13, fix round 3). Past TICK_GAP_BOUND_MS an abandoned gap of
# ABANDONED_GAP_TO_LEAD_MS or more goes straight to the lead, merging the partial with the
# attempt after it, whose announcement the decoder then cannot read; armed at that attempt's
# end, the box would be armed with no announcement on the record. A reset mid-frame does the
# same (Task 7 re-review 2, N2-2). So an attempt that may be unannounced never arms: one in
# which a gap between ticks over TICK_GAP_BOUND_MS falls (the gap of a tick an abandon starts
# it on included; the tick that emits a frame has no player before it, and its gap is not
# read), and the first attempt after a power-up or reset, a gap of unbounded length (ruling
# F-R14). At its end the frame plays again, terminator, lead and all, and only an unmarked
# attempt arms.
# This is not M-5's remedy (Task 2 review 1). A gate closure inside one stall over 103 ms while
# armed leaves a HIGH of its own width on the witness line, a Dose, before any tick can act,
# so no core rule undoes it (re-review 2, N2-1; test_m5_hazard_*). Only the platform closes
# M-5: Task 13's IWDG and pass-length MUST keep every stall under the bound.
# 103 ms was the shortest HIGH the 1 kHz design could certify. At Step 9n's 675 Hz that is
# 152.6 ms (witness.min_dose_ms), so the bound is now 49.6 ms tighter than it has to be. It is
# kept: it is arming policy, the IWDG already meets it, and tightness costs nothing here.
TICK_GAP_BOUND_MS = 103


def replay_after_a_long_gap(player: FramePlayer, now_ms: int) -> tuple[FramePlayer, int]:
    """The player and level, on the tick an attempt with a long gap ends: the whole frame
    again from now_ms, its lead first, with long_gap cleared (ruling F-R12a). Pure.

    The attempt's own terminator has played, so the line goes from that LOW to the fresh
    lead's HIGH exactly as between two back-to-back frames (R2): the attempt reads alone, as
    its own true announcement or unreadable, and the replay after its lead as the frame. The
    deferred actions, and so the arm, wait for an attempt with no long gap. Holding the line
    HIGH from the tail into the lead instead (no terminator) makes the attempt, the lead and
    the replay one scan of eight or more fields: a Fault, and both announcements lost."""
    frame = player.segments[player.lead_index:]
    player = replace(player, segments=frame, lead_index=0, segment=0, start_ms=now_ms,
                     low_since_ms=None, long_gap=False)
    return player, frame[0][0]


def frame_advance(player: FramePlayer, now_ms: int) -> tuple[FramePlayer, int | None]:
    """The player after this tick, and the net level it plays, or None once the frame has
    ended. A segment ends on the first tick at least its width after the tick it started on,
    and the next starts on that same tick, so at most one segment ends per tick (every
    segment is at least 1 ms)."""
    level, ms = player.segments[player.segment]
    if elapsed_ms(now_ms, player.start_ms) < ms:
        return player, level
    nxt = player.segment + 1
    player = replace(player, segment=nxt, start_ms=now_ms)
    if nxt == len(player.segments):
        return player, None
    return player, player.segments[nxt][0]


def execute_actions(actions, now_ms: int, arm_sw: bool, cfg_net: int):
    """Run loop_step's actions in order: (arm_sw, cfg_net, player or None). "arm" sets ARM_SW;
    "cfg_idle" returns the CFG net HIGH; "emit" starts a FramePlayer at now_ms, on its first
    segment, and defers the actions after it."""
    for i, action in enumerate(actions):
        kind = action[0]
        if kind == "arm":
            arm_sw = action[1]
        elif kind == "cfg_idle":
            cfg_net = 1
        elif kind == "emit":
            player = FramePlayer(frame_segments(action[1]), now_ms, tuple(actions[i + 1:]))
            return arm_sw, player.segments[0][0], player
        else:
            raise ValueError(f"unknown action {action!r}")
    return arm_sw, cfg_net, None


# The status line (plan 2026-11-07 Task 6, "Decisions"): a line at once when (armed, why, cfg)
# changes, but never sooner than REPORT_MIN_SPACING_MS after the last one, and a line at least
# every REPORT_HEARTBEAT_MS. Both are measured from now_ms, like every duration in the tick.
REPORT_HEARTBEAT_MS = 1000
REPORT_MIN_SPACING_MS = 50


def report_why(inputs: ArmInputs, loop: LoopState, player: FramePlayer | None,
               armed: bool) -> int:
    """The line's `why` after a tick: 0 while armed. Otherwise withheld_by(inputs), with
    REASON_ANNOUNCING while a frame plays, while an arm is pending, or while nothing withholds
    ARM. The last is the one tick on which the box is disarmed only because it has yet to
    announce (after a configuration change while armed, or a frame whose configuration no longer
    matches the DIP word): loop_step announces on the next. So a disarmed line always says why."""
    if armed:
        return 0
    why = withheld_by(inputs)
    if player is not None or loop.pending_arm or why == 0:
        why |= REASON_ANNOUNCING
    return why


def supervisor_tick(s: SupervisorState, raw: RawInputs, now_ms: int,
                    build: BuildInfo) -> tuple[SupervisorState, TickOutputs]:
    """One 1 ms tick of the supervisor: (new state, the MCU's output levels and a persist
    request). Pure.

    0. First, on every tick, frame or not, the revolution counter steps on the STEP count and
       the tube button, and then the battery monitor on this tick's reading (vbat_reading:
       None if the calibration or the pair is implausible), rested if the counter has seen no
       STEP edge on this tick or within VBAT_REST_MS. The battery's `ok` after this tick is
       the `battery_ok` that 1 reads. Then, on the same new STEP edges, the dose limit
       (dose_limit_step), the gate's closure (gate_closure_step) and the limit on PRIME and PURGE
       (press_limit_step), Step 9u: a dose nobody asked for, or a press too long, makes 1's inputs
       withhold ARM on this tick, so 4 drops ARM_SW on it, and the motor is cut (stop_the_motor). No frame plays
       while ARM_SW is HIGH, so nothing defers that.
    1. The raw levels become ArmInputs through the level-meaning functions above.
    2. While a frame is playing, a tick FRAME_LATE_TICK_MS or more after the tick before it
       abandons the frame first, unless it is in the tail (abandon_frame, rulings F-R11a and
       F-R11c). A gap over TICK_GAP_BOUND_MS marks the attempt (F-R12a), and so does being
       the first frame since the power-up or reset (F-R14). Then the CFG net
       is the level of the segment frame_advance gives; on the tick a marked attempt ends,
       the frame plays again from its lead instead (replay_after_a_long_gap). A tick that
       reads the ARM gate closed latches gate_closed_seen. Nothing else happens to the
       arming: the gate never cuts the frame (R2), and an abandoned or marked frame keeps its
       deferred actions for its replay's end.
    3. On the first tick at or after the frame's end: if the gate was seen closed during it,
       a pending arm is cancelled (pending_arm clears, CFG returns to idle HIGH). Then its
       deferred actions run, and the tick falls through to 4.
    4. Otherwise loop_step runs on this tick's inputs and its actions execute.
    5. On every tick, frame or not, the overflow monitor steps on the latch. Neither it nor
       the revolution counter reads the arming state or ArmInputs; the arming reads only the
       battery's `ok`, the two limits and the closure's name.
    6. A persist is requested when one is due (persist_due) and no frame is playing after this
       tick, counting a frame this tick has just started. A persist due during a frame waits
       for the first tick that leaves none playing (Review Focus 5): the platform appends to the
       flash log after the tick, and an erase there would stretch a 20 ms config pulse past the
       decoder's 35 ms ceiling. At most one persist is requested per tick.
    7. Last, the status line, from the state after 1-6 (status_link's module docstring is its
       contract). `armed` is ARM_SW as this tick drives it AND the gate as this tick read it
       (R1). While disarmed, `why` is every reason report_why gave on any tick since the last
       line (report_seen), this tick's included, so a reason that held for a single tick is on
       the next line even if it cleared before that line was due (spec goal 5: "immediately on
       any change of ... reason"). A reason can therefore be reported up to
       REPORT_MIN_SPACING_MS after it cleared. While armed, `why` is 0: a line never reports a
       reason with ARM on, so a reason that held only in the REPORT_MIN_SPACING_MS before an
       arm, and was not on the line before it, is on no line. `cfg` is the configuration the DIP
       word and the bypass link give now. A line is sent on the first tick; once
       REPORT_MIN_SPACING_MS has passed since the last line, on a change: (armed, this tick's
       reasons, cfg) differs from what the last line said, or a reason it did not name has held
       since; and whenever REPORT_HEARTBEAT_MS has passed. Sending one clears report_seen. It
       carries seq, then seq advances by 1, wrapping at 2**32. Nothing in 1-6 reads the line or
       its bookkeeping, report_seen included, so the line cannot change ARM: it is one-way.
       `revs` carries `,unsaved` while raw.log_unsaved is 1 (Task 15), which nothing else reads.
       Every field is in the line's range by construction, so no tick can fail to format it
       (review 1, M-1): filtered_mv <= VBAT_MAX_MV <= status_link.VBAT_LINE_MAX_MV (each pack's
       too: Step 9e's `packs=` uses the same reading and filter), the DIP word
       < 2**DIP_WORD_BITS <= status_link.DIP_WORD_MAX + 1, revolutions in MIN_REVOLUTIONS ..
       MAX_REVOLUTIONS (cfg's `[1-4]rev`), the counts saturate, seq wraps, and BuildInfo checks
       gen and fw once (tests/test_supervisor_reports.py pins each bound).

    loop_step is the 50 ms pass's. Its "next pass after the frame" is now the first tick at or
    after the frame's end, and the inputs it decides on are that tick's. After a cancel it sees
    the box disarmed, so it re-announces on should_arm, which needs the gate open, on that tick
    or a later one. A closure while armed makes should_arm false, so loop_step withdraws ARM_SW
    on the first tick that reads it. `build` is read by loop_step (4), whose frames carry
    build.policy_generation (plan 2026-11-07 Task 7), and by the status line (7), whose gen
    field is the same number.
    """
    revs = revolution_step(s.revs, raw.step_count,
                           tube_reset_pressed_from_level(raw.tube_button), now_ms)
    rested = rested_at(revs, now_ms)
    battery = battery_step(s.battery,
                           vbat_reading(raw.vbat_raw, raw.vrefint_raw, s.vrefint_cal),
                           rested, now_ms)
    # Step 9e: the two pack readings, the same filter on the same rested ticks. Reporting only.
    packs = tuple(battery_step(p, vbat_reading(pack_raw, raw.vrefint_raw, s.vrefint_cal),
                               rested, now_ms)
                  for p, pack_raw in zip(s.packs or (BatteryMonitor.at_power_up(now_ms),) * 2,
                                         (raw.pack_a_raw, raw.pack_b_raw)))
    # Step 9u. s.arm_sw is what the last tick drove, so what the queue has seen until now.
    new_steps = (raw.step_count - s.revs.hw_last) & STEP_COUNT_MASK
    gate_open = gate_open_from_level(raw.gate)
    announced = s.loop.announced
    limit = dose_limit_step(
        s.limit, raw.request_count, new_steps, revs.last_step_ms, s.arm_sw, gate_open,
        announced.revolutions_per_dose * STEPS_PER_REVOLUTION if announced is not None else 0,
        min(elapsed_ms(now_ms, s.last_tick_ms), STEP_COUNT_MASK) if s.last_tick_ms is not None else 0,
        now_ms)
    closure = gate_closure_step(s.closure, gate_open, new_steps, now_ms)
    press = press_limit_step(s.press, gate_open, new_steps, now_ms)
    inputs = arm_inputs_from_levels(
        abd_out=raw.abd_out, bypass=raw.bypass, float_sw=raw.float_sw,
        preset_steps=preset_from_samples(raw.preset_samples),
        battery_ok=battery.ok, gate=raw.gate, gate_silent=gate_silent_at(closure, now_ms),
        doses_within_limit=not limit.latched, press_within_limit=not press.over)
    loop, player, arm_sw, cfg_net = _arm_policy(s, inputs, now_ms, build.policy_generation)
    cut = False
    if limit.latched or press.over:
        arm_sw, cut = stop_the_motor()         # should_arm is already False: this says so in one place
    overflow, clear = overflow_step(s.overflow, queue_overflow_from_level(raw.queue_overflow),
                                    now_ms)
    persist_revs = None
    if player is None and persist_due(revs):
        persist_revs = revs.revs
        revs = replace(revs, saved_revs=persist_revs)
    report, seq, last_ms, last_key, seen = _status_line(s, inputs, loop, player, arm_sw,
                                                        overflow, revs, battery, now_ms, build,
                                                        packs, raw.log_unsaved == 1)
    return (SupervisorState(loop, player, arm_sw, cfg_net, overflow, revs, battery,
                            s.vrefint_cal, seq, last_ms, last_key, seen, now_ms,
                            s.framed_since_power_up or player is not None, packs,
                            limit, closure, press),
            TickOutputs(arm_sw_mcu=arm_sw_mcu_level(arm_sw),
                        cfg_pulse_mcu=cfg_pulse_mcu_level(cfg_net),
                        overflow_clr_mcu=overflow_clr_mcu_level(clear),
                        motor_cut_mcu=motor_cut_mcu_level(cut), kept=kept_word(limit, press),
                        persist_revs=persist_revs,
                        report=report))


def _status_line(s: SupervisorState, inputs: ArmInputs, loop: LoopState,
                 player: FramePlayer | None, arm_sw: bool, overflow: OverflowMonitor,
                 revs: RevolutionMonitor, battery: BatteryMonitor, now_ms: int,
                 build: BuildInfo, packs: tuple[BatteryMonitor, BatteryMonitor],
                 revs_unsaved: bool = False):
    """Step 7 of supervisor_tick: (line or None, report_seq, last_report_ms, last_report_key,
    report_seen) after this tick. The counts are already within 2**32 - 1, where the monitors
    saturate them (plan Task 12, H-2); the min() here keeps the line's contract local.
    `revs_unsaved` (RawInputs.log_unsaved, Task 15) marks `revs` only: it is not in the key, so
    its change alone sends no line."""
    armed = arm_sw and inputs.gate_open
    now_why = report_why(inputs, loop, player, armed)
    seen = s.report_seen | now_why
    why = 0 if armed else seen
    config = (announced_config(inputs, NOMINAL_REVOLUTION_PERIOD_MS, NOMINAL_UL_PER_DOSE)
              if preset_is_legal(inputs.dip_preset_steps) else None)
    cfg = config_text(config, inputs.dip_preset_steps)
    key = (armed, why, cfg)                   # what this tick's line would say
    if s.last_report_ms is not None:
        since = elapsed_ms(now_ms, s.last_report_ms)
        # A change: the state now differs from what the last line said (a reason cleared
        # included), or a reason has held since it that it did not name (one that came and went).
        changed = ((armed, now_why, cfg) != s.last_report_key
                   or bool(why & ~s.last_report_key[1]))
        if since < REPORT_HEARTBEAT_MS and (not changed or since < REPORT_MIN_SPACING_MS):
            return None, s.report_seq, s.last_report_ms, s.last_report_key, seen
    line = format_status_line(StatusReport(
        seq=s.report_seq, armed=armed, why=why, vbat_mv=battery.filtered_mv,
        revs=min(revs.revs, U32_MAX), ovf=min(overflow.count, U32_MAX),
        gen=build.policy_generation, fw=build.fw_version, cfg=cfg,
        ovf_stuck=overflow.stuck, pack_a_mv=packs[0].filtered_mv,
        pack_b_mv=packs[1].filtered_mv, revs_unsaved=revs_unsaved))
    return line, (s.report_seq + 1) & U32_MAX, now_ms, key, 0


def _arm_policy(s: SupervisorState, inputs: ArmInputs, now_ms: int, policy_generation: int):
    """Steps 2-4 of supervisor_tick: (loop, player, arm_sw, cfg_net) after this tick. The frames
    loop_step emits carry `policy_generation`."""
    loop, player, arm_sw, cfg_net = s.loop, s.player, s.arm_sw, s.cfg_net
    if player is not None:
        gap = None if s.last_tick_ms is None else elapsed_ms(now_ms, s.last_tick_ms)
        if gap is not None and gap > TICK_GAP_BOUND_MS:
            player = replace(player, long_gap=True)
        if gap is not None and gap >= FRAME_LATE_TICK_MS:
            player = abandon_frame(player, now_ms)
        player, level = frame_advance(player, now_ms)
        if level is None and player.long_gap:
            player, level = replay_after_a_long_gap(player, now_ms)
        if level is not None:
            if not inputs.gate_open:
                player = replace(player, gate_closed_seen=True)
            return loop, player, arm_sw, level
        if player.gate_closed_seen and loop.pending_arm:
            # The arming attempt is over, whatever the gate reads now: the inputs this frame
            # announced were decided before the closure. Back to disarmed idle (cfg_idle).
            loop, cfg_net = replace(loop, pending_arm=False), 1
        arm_sw, cfg_net, player = execute_actions(player.then, now_ms, arm_sw, cfg_net)
    if player is None:
        loop, actions = loop_step(loop, inputs, NOMINAL_REVOLUTION_PERIOD_MS,
                                  NOMINAL_UL_PER_DOSE, policy_generation=policy_generation)
        arm_sw, cfg_net, player = execute_actions(actions, now_ms, arm_sw, cfg_net)
        if player is not None and not s.framed_since_power_up:
            # F-R14: a reset may have cut a frame, whose open fields the decoder merges with
            # this one, so the first frame after a power-up or reset never arms; it replays.
            player = replace(player, long_gap=True)
    return loop, player, arm_sw, cfg_net
