# tests/test_supervisor_battery.py
"""The battery (plan 2026-11-07, Task 5).

ARM is withheld below 6.70 V and re-armed at 6.90 V (ruling F-R17; 6.55 / 6.75 V before). The figure is the rested pack voltage,
averaged over 1 s windows, from an ADC calibrated against VREFINT. "Rested" means no STEP edge
on the tick and none within VBAT_REST_MS: a reading taken while the motor steps carries the
dose sag (parent spec section 5.4, 135 mV since Step 9e), and is never averaged in."""
import pytest

from wl_xreward.supervisor import (
    ADC_FULL_SCALE,
    VDDA_MAX_MV,
    VBAT_MAX_MV,
    VDDA_MIN_MV,
    VREFINT_CAL_MAX,
    VREFINT_CAL_MIN,
    VBAT_MIN_SAMPLES,
    VBAT_OFF_MV,
    VBAT_ON_MV,
    VBAT_REST_MS,
    VBAT_WINDOW_MS,
    VREFINT_CAL_VDDA_MV,
    BatteryMonitor,
    BuildInfo,
    RawInputs,
    SupervisorState,
    battery_step,
    supervisor_tick,
    vbat_mv_from_adc,
    vbat_reading,
)
from wl_xreward.witness import ConfigAnnouncement, Dose, Transition, volume_ul

from tests.supervisor_board import (
    ARMED_MS,
    BATTERY_FIRST_OK_MS,
    FLAT_AT_MS,
    SCENARIOS,
    BoardModel,
    DOSE_SAG_MV,
    adc_reading,
    cascade_read,
    frame_ms,
    pack_samples,
)
from tests.test_supervisor import DEC_MAX, kinds_of

MASK32 = 0xFFFF_FFFF
BUILD = BuildInfo(0, "0.0.0-test")


# ------------------------------------------------------------------ the constants

def test_the_thresholds_and_the_filter_are_the_specs():
    """Firmware spec section 2, item 8 (Jake): withhold below 6.70 V, re-arm at 6.90 V,
    rested, filtered over 1 s. CHANGED (F-R17): threshold move only; (6550, 6750) before."""
    assert (VBAT_OFF_MV, VBAT_ON_MV) == (6700, 6900)
    assert (VBAT_WINDOW_MS, VBAT_REST_MS, VBAT_MIN_SAMPLES) == (1000, 100, 100)
    assert (VREFINT_CAL_VDDA_MV, ADC_FULL_SCALE) == (3000, 4095)


def test_the_threshold_leaves_the_dose_sag_above_the_torque_floor():
    """6.70 V less parent section 5.4's 135 mV dose increment is 6.565 V, at or above the 6.4 V
    floor where parent section 5.1 analysed the torque margin: a lower bound, not the mechanism.
    CHANGED (F-R17): threshold move only; 6.55 V and 6.415 V before. The measurement's own error
    is checked in the budget tests below (Task 8 review 1, M-4: computed from its terms).

    Step 9e (rulings R-L55, R-L56): between doses the phases hold 50 %, 2 x 0.348 A (HOLD,
    gen_juicer_drive.py `_place_hold_switch`), so the rested reading is taken at hold current
    and a dose adds 2 x (0.680 - 0.348) = 0.664 A through ~204 mOhm (pack, plate and wiring
    ~100 assumed; fuse 33.75 typ; ideal-diode FET and Q1, SI4435DDY, <= 35 each): 135 mV. (Before
    Step 9e the phases held full current and the figure was 134 mV from 1.34 A x 100 mOhm.)"""
    assert VBAT_OFF_MV - DOSE_SAG_MV == 6565 >= 6400
    path_mohm = 100 + 33.75 + 35 + 35                   # section 5.4's series table
    assert round(2 * (680 - 348) * path_mohm / 1000) == DOSE_SAG_MV == 135


# ------------------------------------------- the VBAT error budget (Task 8 Step 6; F-R17, F-R18)
#
# hardware/part-selection.md section 10.6, term by term, from ST DS12991 Rev 6. Only the side that
# reads HIGH matters: a reading that is too low withholds ARM sooner. The worst case is taken at
# +3V3's high corner, VDDA 3.503 V, with VREFINT at its 1.182 V minimum.

WARM_MV = 5                  # parent section 5.4: warm FETs ~4 mV at 40 C, the fuse ~1 mV
VDDA_HIGH_MV = 3503          # +3V3's high corner
VREFINT_MIN_MV = 1182        # DS12991 Table 24
TUE_LSB = 6.5                # Table 58, ET max
VREFINT_CAL_SMALLEST = 1608  # the smallest legal 12-bit word (VREFINT_CAL_MIN)


def vbat_error_terms_mv(v_mv, interior_c=40.0, powered_h=1000.0):
    """Each term of section 10.6 at a VBAT of `v_mv`, in mV reading HIGH. The conditions the
    budget holds under are the arguments: the MCU and the string at <= `interior_c` (lab ambient
    25 +- 15 C as Step 6 took it), and `powered_h` hours of VREFINT drift (ST publishes 1000 ppm
    per 1000 h and nothing beyond; linear past it is an extrapolation)."""
    code_vbat = v_mv / 4 / VDDA_HIGH_MV * ADC_FULL_SCALE
    code_vref = VREFINT_MIN_MV / VDDA_HIGH_MV * ADC_FULL_SCALE
    noise_lsb = 3 * 1.45 / 10              # 3 sigma of 1.45 LSB rms (SNR 60 dB), over >= 100 samples
    return {
        "string 0.1 %": 1.5 * 0.001 * v_mv,                                 # ratio sensitivity 1.5x
        "string TCR": 1.5 * 25e-6 * (interior_c - 25) * v_mv,             # ERA-3AEB 25 ppm/C
        "PA0 leakage": 4 * 70e-9 * 7500 * 1000,                            # Table 48, x the 1/4 ratio
        "VREFINT_CAL VDDA": 10 / VREFINT_CAL_VDDA_MV * v_mv,               # Table 6: 3.000 V +- 10 mV
        "VREFINT_CAL word": 0.5 / VREFINT_CAL_SMALLEST * v_mv,
        "VREFINT tempco": 50e-6 * max(interior_c - 25, 35 - 10) * v_mv,   # cal at 30 +- 5 C
        "VREFINT VDD coeff": 1200e-6 * (VDDA_HIGH_MV - 3000) / 1000 * v_mv,
        "VREFINT long-term": 1000e-6 * powered_h / 1000 * v_mv,
        "TUE on VBAT_ADC": TUE_LSB / code_vbat * v_mv,
        "TUE on VREFINT": TUE_LSB / code_vref * v_mv,
        "noise": noise_lsb * (1 / code_vbat + 1 / code_vref) * v_mv,
        # not stated by ST: its own acquisition of VREFINT_CAL, if taken by this ADC
        "inferred cal acquisition": TUE_LSB / VREFINT_CAL_SMALLEST * v_mv,
    }


def vbat_error_mv(v_mv, inferred=True, **conditions):
    terms = vbat_error_terms_mv(v_mv, **conditions)
    if not inferred:
        del terms["inferred cal acquisition"]
    return sum(terms.values())


def test_the_error_budget_function_reproduces_section_10_6():
    """The function is section 10.6's table: 114.8 / 141.3 mV at 6.55 V (as escalated) and
    116.8 / 143.9 mV at 6.70 V (as ruled). Change a term and this fails."""
    assert round(vbat_error_mv(6550, inferred=False), 1) == 114.8
    assert round(vbat_error_mv(6550), 1) == 141.3
    assert round(vbat_error_mv(6700, inferred=False), 1) == 116.8
    assert round(vbat_error_mv(6700), 1) == 143.9


def test_the_cutoff_covers_the_dose_increment_and_the_readings_own_error():
    """Ruling F-R17, under the conditions ruling F-R18 (Task 8 review 1, I-2) makes explicit:
    the MCU and the VBAT string at <= 40 C, and the first 1000 powered hours of VREFINT drift.
    VBAT_OFF_MV - 135 - 5 - E(VBAT_OFF_MV) = 6416.1 mV >= 6400. Warmer than 40 C or older than
    1000 h is not covered: spec section 12's thermal row feeds the measured interior back here,
    and spec section 9's meter check measures the drift. M-4: E is computed from its terms, so
    changing any of them can fail this."""
    floor = VBAT_OFF_MV - DOSE_SAG_MV - WARM_MV - vbat_error_mv(VBAT_OFF_MV)
    assert floor >= 6400
    assert round(floor, 1) == 6416.1


def test_bring_up_fails_a_reading_high_by_more_than_141_mv():
    """Plan Task 16, O-1 (tightened by ruling F-R18, I-2): the margin F-R17's cutoff leaves for
    the reading is 6700 - 135 - 5 - 6400 = 160 mV. Bring-up compares vbat= against a meter at
    room temperature on a fresh part, so it cannot see the VREFINT tempco (8.4), the string's TCR
    (3.8) or VREFINT's long-term drift (6.7): 18.8 mV unrounded. The pass line is 160 - 18.8 =
    141.2, about 141 mV."""
    margin = VBAT_OFF_MV - DOSE_SAG_MV - WARM_MV - 6400
    terms = vbat_error_terms_mv(VBAT_OFF_MV)
    unseen = terms["VREFINT tempco"] + terms["string TCR"] + terms["VREFINT long-term"]
    assert margin == 160 and round(unseen, 1) == 18.8
    assert round(margin - unseen) == 141


# ------------------------------------------------------------- the ADC conversion

# VBAT = 7000 mV is 1750 mV at PA0 through the sheet's 10k + 20k over 10k string. The chip's
# VREFINT_CAL is 1654 (its VREFINT read at VDDA = 3.0 V); its VREFINT is then
# 1654 * 3000 / 4095 = 1211.7 mV. (Not the brief's 1655: with it the 3.465 V reads are
# (2068, 1433), which floor to 6998, outside the brief's own {6999, 7000}. The fault is the
# brief's assertion, which is tighter than two rounded 12-bit codes allow; the bound is the
# 5 mV pinned below. Review 1 re-derived it.) Each raw value is round(V / VDDA * 4095):
#   VDDA 3.000 V: VBAT_ADC 1750 / 3000 * 4095 = 2388.75 -> 2389; VREFINT -> 1654
#   VDDA 3.300 V: 1750 / 3300 * 4095 = 2171.59 -> 2172;  1211.7 / 3300 * 4095 = 1503.6 -> 1504
#   VDDA 3.465 V: 1750 / 3465 * 4095 = 2068.18 -> 2068;  1211.7 / 3465 * 4095 = 1432.0 -> 1432
VREFINT_CAL = 1654
reads = [(2389, 1654, VREFINT_CAL), (2172, 1504, VREFINT_CAL), (2068, 1432, VREFINT_CAL)]


def test_vbat_mv_from_adc_cancels_the_rail():
    # one VBAT of 7000 mV read at VDDA 3.0, 3.3 and 3.465 V (raw values computed by hand)
    assert {vbat_mv_from_adc(*r) for r in reads} <= {6999, 7000}


def test_vbat_mv_from_adc_is_the_briefs_integer_expression():
    """Bit for bit what C computes in uint64: the numerator reaches 4 * 3000 * 65535 * 4095."""
    for vbat_raw, vrefint_raw, cal in [(0, 1, 1), (4095, 1, 65535), (1, 4095, 0),
                                       (2389, 1654, 1654), (1234, 1500, 1660)]:
        assert vbat_mv_from_adc(vbat_raw, vrefint_raw, cal) == (
            (4 * 3000 * cal * vbat_raw) // (vrefint_raw * 4095))


def test_a_zero_vrefint_reading_is_discarded():
    assert vbat_mv_from_adc(1800, 0, 1655) is None


def test_the_quantisation_error_is_at_most_5_mv_across_the_rails_and_the_pack():
    """Not a requirement of the brief: the bound Task 8's error budget starts from. Both
    conversions round to the nearest code; the result is floored."""
    worst = 0
    for cal in (1613, 1654, 1682):
        vrefint_mv = cal * 3000 / 4095
        for vdda in range(3000, 3466, 15):
            for vbat in range(6000, 8401, 37):
                got = vbat_mv_from_adc(round(vbat / 4 / vdda * 4095),
                                       round(vrefint_mv / vdda * 4095), cal)
                worst = max(worst, abs(got - vbat))
    assert worst <= 5


# ------------------------------------------------------------------ the monitor

def windows(*mvs, rested=True):
    """A monitor from power-up at 0, fed one sample a ms: mvs[k] through window k. Returns it
    after the tick that closes the last window."""
    b = BatteryMonitor.at_power_up(0)
    for t in range(len(mvs) * VBAT_WINDOW_MS + 1):
        b = battery_step(b, mvs[min(t // VBAT_WINDOW_MS, len(mvs) - 1)], rested, t)
    return b


def ok_after_windows(history, mv):
    return windows(*history, mv).ok


def test_battery_is_not_ok_until_a_full_rested_window():                 # Review Focus 4
    def ok_at(t_ms):
        board = BoardModel(None)                     # 7.4 V from t=0
        board.run(t_ms)
        return board.state.battery.ok
    assert ok_at(999) is False and ok_at(1000) is True                     # 7.4 V from t=0
    assert BATTERY_FIRST_OK_MS == 1000


def test_hysteresis_turns_off_below_6700_and_on_at_6900():
    # CHANGED (F-R17): threshold move only -- every figure +150 mV, the same distance from its
    # threshold as before (was ..._below_6550_and_on_at_6750: 6749/6750, 6550/6549, 6700, 6551,
    # 6749, 6750).
    ok_after = lambda mv: ok_after_windows([], mv)          # from power-up: off
    assert ok_after(6899) is False and ok_after(6900) is True
    ok_after = lambda mv: ok_after_windows([7000], mv)      # from on
    assert ok_after(6700) is True and ok_after(6699) is False
    # inside the band the state holds, either way
    assert ok_after_windows([6000], 6850) is False
    assert ok_after_windows([7000], 6701) is True
    assert ok_after_windows([7000, 6699], 6899) is False
    assert ok_after_windows([7000, 6699], 6900) is True


def test_a_window_is_the_integer_mean_of_its_rested_samples():
    b = BatteryMonitor.at_power_up(0)
    for t in range(VBAT_WINDOW_MS):
        b = battery_step(b, 6800 + t % 3, True, t)     # 6800, 6801, 6802, ...: sum // n
    assert (b.window_n, b.window_sum) == (1000, sum(6800 + t % 3 for t in range(1000)))
    b = battery_step(b, 0, False, 1000)
    assert b.filtered_mv == sum(6800 + t % 3 for t in range(1000)) // 1000 == 6800
    assert (b.window_start_ms, b.window_sum, b.window_n) == (1000, 0, 0)


@pytest.mark.parametrize("n, filtered", [(VBAT_MIN_SAMPLES - 1, 7000), (VBAT_MIN_SAMPLES, 6000)])
def test_a_window_needs_vbat_min_samples_rested_samples(n, filtered):
    b = BatteryMonitor.at_power_up(0)
    for t in range(1000):
        b = battery_step(b, 7000, True, t)              # window 0: 7000 mV, rested
    for t in range(1000, 2000):
        b = battery_step(b, 6000, t < 1000 + n, t)      # window 1: n rested, then loaded
    b = battery_step(b, 6000, False, 2000)              # closes window 1
    assert b.filtered_mv == filtered


def test_an_unrested_or_unread_sample_is_never_averaged():
    """A loaded sample (rested False), and a tick whose VREFINT conversion read 0 (no reading,
    vbat_mv None), add nothing. A window of only those keeps the power-up state: not ok."""
    b = BatteryMonitor.at_power_up(0)
    for t in range(1000):
        b = battery_step(b, 5000, False, t) if t % 2 else battery_step(b, None, True, t)
    assert (b.window_n, b.window_sum) == (0, 0)
    b = battery_step(b, 5000, False, 1000)
    assert (b.filtered_mv, b.ok) == (None, False)


def test_the_window_is_measured_from_now_ms_across_the_32_bit_wrap():  # Review Focus 1, 2
    start = MASK32 - 499
    b = BatteryMonitor.at_power_up(start)
    for k in range(1000):
        b = battery_step(b, 7000, True, (start + k) & MASK32)
    assert b.ok is False
    b = battery_step(b, 7000, True, (start + 1000) & MASK32)
    assert (b.ok, b.filtered_mv, b.window_start_ms) == (True, 7000, 500)


def test_a_late_tick_closes_the_window_and_starts_the_next_from_itself():  # Review Focus 2
    b = BatteryMonitor.at_power_up(0)
    for t in range(0, 900):
        b = battery_step(b, 7000, True, t)
    b = battery_step(b, 7000, True, 1150)               # 250 ms late
    assert (b.ok, b.window_start_ms, b.window_n) == (True, 1150, 1)


# -------------------------------------------------- the tick: what "rested" means

GOOD_RAW = RawInputs(abd_out=1, float_sw=0, bypass=0,
                     preset_samples=pack_samples(cascade_read(200)),
                     vbat_raw=2259, vrefint_raw=1564,   # 7000 mV at VDDA 3.172 V, +3V3's low
                     gate=1, step_count=0, tube_button=1, queue_overflow=0)


def test_a_tick_is_rested_only_vbat_rest_ms_after_its_last_step():
    """No STEP edge on this tick, and none within VBAT_REST_MS: a step on the tick at 10
    leaves the ticks 10 .. 109 unrested, and 110 the first rested one."""
    s = SupervisorState.at_power_up(0, vrefint_cal=VREFINT_CAL)
    counted = []
    for t in range(200):
        raw = GOOD_RAW if t < 10 else RawInputs(**{**GOOD_RAW.__dict__, "step_count": 1})
        before = s.battery.window_n
        s, _ = supervisor_tick(s, raw, t, BUILD)
        counted.append(s.battery.window_n - before)
    assert counted == [1] * 10 + [0] * VBAT_REST_MS + [1] * 90


def test_the_tick_converts_with_the_calibration_it_was_powered_up_with():
    s = SupervisorState.at_power_up(0, vrefint_cal=VREFINT_CAL)
    assert s.vrefint_cal == VREFINT_CAL
    s, _ = supervisor_tick(s, GOOD_RAW, 0, BUILD)
    assert s.battery.window_sum == vbat_mv_from_adc(2259, 1564, VREFINT_CAL) == 7000


def test_with_no_calibration_the_battery_never_reads_ok():
    """at_power_up's default vrefint_cal of 0 is no calibration: every tick is no reading, so
    every window closes not OK, with no figure to report (fix round 1, I-1)."""
    s = SupervisorState.at_power_up(0)
    for t in range(3001):
        s, out = supervisor_tick(s, GOOD_RAW, t, BUILD)
    assert (s.battery.ok, s.battery.filtered_mv, out.arm_sw_mcu) == (False, None, 0)


@pytest.mark.parametrize("field", ["vbat_raw", "vrefint_raw"])
def test_an_adc_reading_outside_12_bits_is_refused(field):
    for bad in (None, True, -1, ADC_FULL_SCALE + 1, 2.0):
        with pytest.raises((TypeError, ValueError)):
            RawInputs(**{**GOOD_RAW.__dict__, field: bad})


@pytest.mark.parametrize("bad", [None, True, -1, 0x1_0000, 1654.0])
def test_a_vrefint_cal_that_is_not_a_uint16_is_refused(bad):
    with pytest.raises((TypeError, ValueError)):
        SupervisorState.at_power_up(0, vrefint_cal=bad)


# --------------------------------------------------------------- on the board

def test_the_board_reads_vbat_through_the_sheets_divider_at_its_vdda():
    """The board model's ADC, written from the sheets: VBAT / 4 at PA0, VREFINT ratiometric."""
    assert adc_reading(7000, 3000) == (2389, 1654)
    assert adc_reading(7000, 3300) == (2172, 1504)
    assert adc_reading(7000, 3465) == (2068, 1432)


def test_samples_taken_while_stepping_are_not_rested():
    """Armed on 6.95 V; the rested pack then sits at 6.75 V, and one-revolution doses at 1/s
    sag it to 6.615 V while they step. Only the rested 6.75 V is averaged.
    CHANGED (F-R17): threshold move only -- every voltage +150 mV. Before: armed on 6.8 V,
    resting at 6.6 V (read exactly 6600), sagging to 6.465 V (read 6464), under 6.55 V. At
    3.3 V the ADC reads 6750 mV as 6748 and 6615 mV as 6612; the tick counts are unchanged."""
    board = SCENARIOS["doses_at_1_per_s_on_a_6750_mv_battery"]()
    readings = [vbat_mv_from_adc(raw.vbat_raw, raw.vrefint_raw, board.vrefint_cal)
                for _, raw, _ in board.ticks]
    # the board did sag below 6.70 V: on the 200 ticks of each of the 8 doses, and no others
    assert sum(mv < VBAT_OFF_MV for mv in readings) == 8 * 200
    assert min(readings) == 6612                             # 6615 mV, as the ADC reads it
    mon = board.state.battery
    assert mon.filtered_mv == 6748     # 6750 mV as read; the 6.615 V loaded samples are ignored
    assert mon.ok is True
    assert len(board.doses) == 8


def test_a_window_with_too_few_rested_samples_holds_the_last_value():
    board = SCENARIOS["a_sustained_4_per_s_burst_on_a_7000_mv_battery"]()
    mon = board.state.battery
    assert mon.filtered_mv == 7000     # a sustained 4/s burst
    assert mon.ok is True and len(board.doses) == 20


def test_a_dose_sag_cannot_by_itself_withhold_arm_or_flip_the_battery():
    """The rested pack at 6.75 V, inside the band: on, and staying on. Every dose sags it to
    6.615 V, below the 6.70 V off threshold. Neither 1/s doses nor a 4/s burst may withdraw
    ARM_SW, or turn the battery off on any tick after it first came on.
    CHANGED (F-R17): threshold move only -- every voltage +150 mV (6.6 V resting, 6.465 V
    sagged, 6.55 V off, filtered 6600 before); 6750 mV reads 6748 at 3.3 V."""
    for name in ("doses_at_1_per_s_on_a_6750_mv_battery",
                 "a_sustained_4_per_s_burst_on_a_6750_mv_battery"):
        board = SCENARIOS[name]()
        assert [level for _, level in board.arm_writes] == [1], name
        assert len(board.doses) >= 8, name
        s, oks = SupervisorState.at_power_up(board.start_ms, vrefint_cal=board.vrefint_cal), []
        for now, raw, _ in board.ticks:                 # the same ticks, the state on each
            s, _ = supervisor_tick(s, raw, now, board.build)
            oks.append(s.battery.ok)
        assert all(oks[oks.index(True):]), name
        assert s.battery.filtered_mv == 6748, name


def test_a_flat_battery_withdraws_arm_and_the_line_reads_fault():
    board = SCENARIOS["a_flat_battery_while_armed"]()
    ev = board.events(DEC_MAX)
    assert board.arm_net == 0 and kinds_of(ev)[-1] == "Fault"
    assert [level for _, level in board.arm_writes] == [1, 0]
    assert not [e for e in ev if isinstance(e, Dose)]
    assert board.state.battery.ok is False


def test_arm_is_withdrawn_on_the_tick_that_closes_the_first_window_wholly_below_6700():
    """The pack falls at FLAT_AT_MS, inside the window [9000, 10000), whose mean stays above
    6.70 V. The window [10000, 11000) is wholly at 6.5 V: it closes on the tick at 11000, which
    withdraws ARM_SW. (Two windows earlier, [3000, 4000) and 5000, until plan 2026-11-07 Task 7
    lengthened the frame; FLAT_AT_MS keeps the same phase in its window.) CHANGED AT TASK 7 FIX ROUND 3 (F-R14): the first arm moved one frame later, so the event
    moved four windows on (MID_SESSION_EVENT_MS), and every window below with it.
    Before: [5000, 6000), [6000, 7000), 7000. Ruling F-R17 renamed it (..._below_6550 before);
    its scenario and expectations are unchanged."""
    board = SCENARIOS["a_flat_battery_while_armed"]()
    assert 9000 < FLAT_AT_MS < 10_000
    assert board.arm_writes == [(ARMED_MS, 1), (11_000, 0)]


def test_a_recovered_battery_rearms_only_at_6900_and_through_a_new_announcement():
    """Off at 11000; 6.85 V from 11870.5 re-arms nothing; 6.91 V from 14870.5 turns it on when
    the window [15000, 16000) closes, and the box announces before it arms again. (Each two
    windows earlier until plan 2026-11-07 Task 7 lengthened the frame.) CHANGED AT TASK 7 FIX ROUND 3 (F-R14): the first arm moved one frame later, so the event
    moved four windows on (MID_SESSION_EVENT_MS), and every window below with it.
    Before: off at 7000, on at 12000. The re-announcement is not the first frame since
    power-up, so it arms at its own end; the power-up's frame and replay add one announcement.
    CHANGED (F-R17): threshold move only -- was ..._at_6750_..., 6.7 V then 6.76 V; each
    +150 mV. The times and the expectations below are unchanged."""
    board = SCENARIOS["a_flat_battery_recovers_only_at_6900_mv"]()
    assert board.arm_writes == [(ARMED_MS, 1), (11_000, 0), (16_000 + frame_ms(), 1)]
    ev = board.events(DEC_MAX)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert [e.t_ms for e in ev if isinstance(e, ConfigAnnouncement)][2] > 16_000
    assert volume_ul(ev, DEC_MAX) == 0.0


# ------------------------------------------- plausibility (review 1, I-1; ruling F-R4)
#
# DS12991 Rev 6 (June 2025): VREFINT is 1.182 / 1.212 / 1.232 V min / typ / max over
# -40 < TJ < 105 C (Table 24, p.42); VREFINT_CAL is its raw reading at 30 C +- 5 C,
# VDDA = VREF+ = 3.0 V +- 10 mV (Table 6, p.22); VDD/VDDA is 2.0-3.6 V (Table 21, p.41).
# Written here from the document, not read from the module.

def test_the_calibration_band_is_derived_from_ds12991():
    lowest = round(1182 * 4095 / 3010)       # the lowest VREFINT, read at the highest VDDA
    highest = round(1232 * 4095 / 2990)      # the highest VREFINT, read at the lowest VDDA
    assert (VREFINT_CAL_MIN, VREFINT_CAL_MAX) == (lowest, highest) == (1608, 1687)


def raw_at(cal, vdda_mv, vbat_mv=7000):
    """The pair a chip with this calibration word converts at this VDDA."""
    vrefint_mv = cal * 3000 / 4095
    return round(vbat_mv / 4 / vdda_mv * 4095), round(vrefint_mv / vdda_mv * 4095)


@pytest.mark.parametrize("cal, plausible", [(1607, False), (1608, True), (1654, True),
                                            (1687, True), (1688, False), (0xFFFF, False),
                                            (0, False)])
def test_a_calibration_word_outside_the_band_is_no_calibration(cal, plausible):
    vbat_raw, vrefint_raw = raw_at(max(cal, 1), 3300)
    got = vbat_reading(vbat_raw, vrefint_raw, cal)
    if plausible:
        assert got == vbat_mv_from_adc(vbat_raw, vrefint_raw, cal) and abs(got - 7000) <= 5
    else:
        assert got is None


def test_the_vdda_band_holds_the_sheets_3v3_and_ds12991s_ceiling():
    """+3V3's worst case is 3.172-3.503 V (gen_juicer_power.py _place_linear_rails()). The implied VDDA's own
    error (VREFINT_CAL's +-10 mV condition, Table 24's 7.5 mV temperature spread and 1200 ppm/V,
    a code of rounding) is a few tens of mV, inside the 72 mV left below 3.172 V. 3.6 V is
    Table 21's VDD/VDDA maximum."""
    assert (VDDA_MIN_MV, VDDA_MAX_MV) == (3100, 3600)
    assert VDDA_MIN_MV < 3172 and 3503 < VDDA_MAX_MV


@pytest.mark.parametrize("vrefint_raw, reading", [
    (1600, True),     # VDDA 3000 * 1654 / 1600 = 3101.3 mV
    (1601, False),    # 3099.3 mV: below the band
    (1379, True),     # 3598.3 mV
    (1378, False),    # 3600.9 mV: above it
    (3, False),       # VREFEN unset, or too short a sampling time: VDDA reads 1654 V
    (0, False),
    (4095, False),    # stuck at full scale: VDDA reads 1.2 V
])
def test_a_pair_implying_vdda_outside_the_band_is_no_reading(vrefint_raw, reading):
    got = vbat_reading(2200, vrefint_raw, 1654)
    assert (got is not None) is reading
    if reading:
        assert got == vbat_mv_from_adc(2200, vrefint_raw, 1654)


def mixed_window(good, bad, unread_unrested=0):
    """On after a 7000 mV window, then a window of `good` rested readings of 6000 mV, `bad`
    rested ticks with no reading, and the rest unrested; returned after it closes."""
    b = BatteryMonitor.at_power_up(0)
    for t in range(1000):
        b = battery_step(b, 7000, True, t)
    for k, t in enumerate(range(1000, 2000)):
        if k < good:
            b = battery_step(b, 6000, True, t)
        elif k < good + bad:
            b = battery_step(b, None, True, t)
        else:
            b = battery_step(b, None, False, t)
    return battery_step(b, None, False, 2000)


def test_a_window_whose_rested_ticks_mostly_gave_no_reading_closes_not_ok():
    """"Mostly" is more than half: window_bad > window_n. Such a window closes not OK, with no
    figure, whatever it held; exactly half still averages its readings."""
    b = mixed_window(good=200, bad=201)
    assert (b.ok, b.filtered_mv) == (False, None)
    b = mixed_window(good=200, bad=200)
    assert (b.ok, b.filtered_mv) == (False, 6000)            # averaged: 6000 < 6700, off
    b = mixed_window(good=0, bad=1)
    assert (b.ok, b.filtered_mv) == (False, None)


def test_no_reading_on_unrested_ticks_still_holds():
    """The burst rule is unchanged: a window with no rested tick holds, readings or not."""
    b = mixed_window(good=0, bad=0)
    assert (b.ok, b.filtered_mv) == (True, 7000)


@pytest.mark.parametrize("name", ["erased_vrefint_cal_on_a_5_v_pack",
                                  "vrefint_reads_a_few_counts_on_a_5_v_pack"])
def test_an_implausible_calibration_or_vrefint_never_arms_a_flat_pack(name):
    """Review 1's probes: an erased 0xFFFF word read a 5.0 V pack as 198 V, and a VREFINT of 3
    counts as 2506 V, and both armed. Now neither is a reading: never OK, no figure."""
    board = SCENARIOS[name]()
    assert board.t >= 5000
    assert board.arm_writes == [] and board.tr == [Transition(0.0, 1)]
    assert (board.state.battery.ok, board.state.battery.filtered_mv) == (False, None)


def test_a_vrefint_lost_mid_session_withdraws_arm_within_a_window():
    """Review 1's third probe: VREFINT reads 0 from MID_SESSION_EVENT_MS while the pack falls
    to 5.0 V. The window [10000, 11000) has no reading on any rested tick, so it closes not OK
    at 11000, and ARM_SW is withdrawn there. Before, the stale 7399 mV held OK for 60 s and more.
    (Two windows earlier until plan 2026-11-07 Task 7 lengthened the frame.) CHANGED AT TASK 7 FIX ROUND 3 (F-R14): the first arm moved one frame later, so the event
    moved four windows on (MID_SESSION_EVENT_MS), and every window below with it.
    Before: [6000, 7000), 7000."""
    board = SCENARIOS["vrefint_lost_mid_session_on_a_5_v_pack"]()
    assert board.arm_writes == [(ARMED_MS, 1), (11_000, 0)]
    assert (board.state.battery.ok, board.state.battery.filtered_mv) == (False, None)
    assert kinds_of(board.events(DEC_MAX))[-1] == "Fault"



# ------------------------------------------- the reading ceiling (re-review 1, N-1)

def test_the_ceiling_is_above_a_full_pack_and_below_any_saturated_reading():
    """A full pack, read at its worst, stays under VBAT_MAX_MV; a saturated conversion, read at
    the lowest VDDA vbat_reading allows, stays over it. The budget, in 0.01 %, linear sum:
    charger 100 (an assumption: no charger is chosen yet); divider 15 (0.1 %, H-3) or 150 (1 %);
    DS12991 measurement 212 (Table 6's 33, Table 24's 62 + 2 + 10, TUE and noise of both
    conversions 42 + 19 + 24 + 11, rounding 9)."""
    full = 8400                     # parent spec section 5 (:676): 2S Li-ion, 6.4-8.4 V
    measure = 33 + 62 + 2 + 10 + 42 + 19 + 24 + 11 + 9
    assert measure == 212
    worst_01 = full * (10_000 + 100) * (10_000 + 15 + measure) // 10_000 ** 2
    worst_1 = full * (10_000 + 100) * (10_000 + 150 + measure) // 10_000 ** 2
    assert (worst_01, worst_1) == (8676, 8791)
    assert worst_1 < VBAT_MAX_MV == 9000 < 4 * VDDA_MIN_MV == 12_400


@pytest.mark.parametrize("vbat_raw, vrefint_raw, reads", [(2570, 1384, 9000), (2561, 1379, 9001)])
def test_a_reading_above_the_ceiling_is_no_reading(vbat_raw, vrefint_raw, reads):
    assert vbat_mv_from_adc(vbat_raw, vrefint_raw, 1654) == reads
    assert vbat_reading(vbat_raw, vrefint_raw, 1654) == (reads if reads <= 9000 else None)


@pytest.mark.parametrize("vdda", [3172, 3300, 3503])
def test_a_saturated_vbat_conversion_is_no_reading_at_every_rail_corner(vdda):
    _, vrefint_raw = adc_reading(5000, vdda)
    assert vbat_mv_from_adc(ADC_FULL_SCALE, vrefint_raw, VREFINT_CAL) > 12_000
    assert vbat_reading(ADC_FULL_SCALE, vrefint_raw, VREFINT_CAL) is None


@pytest.mark.parametrize("vdda", [3172, 3300, 3503])
def test_an_open_r85_never_arms_a_flat_pack(vdda):
    """Re-review 1's P4: R95 (VBAT_ADC's 10k to GND) open read a 5.0 V pack as 12.7-14.0 V, and armed."""
    board = BoardModel(None)
    board.at(0, vbat_mv=5000, vdda_mv=vdda, vbat_raw=ADC_FULL_SCALE)
    board.run(ARMED_MS + 2000)
    assert board.arm_writes == [] and board.tr == [Transition(0.0, 1)]
    assert (board.state.battery.ok, board.state.battery.filtered_mv) == (False, None)


def test_an_open_r85_registered_never_arms():
    board = SCENARIOS["r85_open_on_a_5_v_pack"]()
    assert board.arm_writes == []
    assert (board.state.battery.ok, board.state.battery.filtered_mv) == (False, None)


def test_r85_opening_mid_session_withdraws_arm_within_a_window():
    """A mostly saturated window closes not OK: ARM_SW falls at 11000, with no figure (5000
    until plan 2026-11-07 Task 7 lengthened the frame and moved the event two windows on; 7000
    until Task 7 fix round 3, F-R14, moved it four more)."""
    board = SCENARIOS["r85_opens_mid_session_on_a_5_v_pack"]()
    assert board.arm_writes == [(ARMED_MS, 1), (11_000, 0)]
    assert (board.state.battery.ok, board.state.battery.filtered_mv) == (False, None)
    assert kinds_of(board.events(DEC_MAX))[-1] == "Fault"


@pytest.mark.parametrize("vdda", [3172, 3300, 3503])
def test_a_full_pack_arms_at_every_rail_corner(vdda):
    board = BoardModel(None)
    board.at(0, vbat_mv=8400, vdda_mv=vdda)
    board.run(ARMED_MS + 10)
    assert board.state.battery.ok and abs(board.state.battery.filtered_mv - 8400) <= 5
    assert board.arm_writes == [(ARMED_MS, 1)]


# ------------------------------------- no good board is rejected (re-review 1, N-3)

def test_vbat_reading_never_rejects_a_good_board():
    """Every calibration word a real chip can carry, every mV of +3V3's worst-case range
    (gen_juicer_power.py _place_linear_rails()), and packs from 6.0 V to the full 8.4 V: never no reading, and
    within the 5 mV quantisation bound. A later edit to either band, or to the ceiling, that cuts
    into the sheet's rail or the pack fails here on the relation, not only on a constant."""
    packs = list(range(6000, 8400, 40)) + [8400]
    worst = 0
    for cal in range(VREFINT_CAL_MIN, VREFINT_CAL_MAX + 1):
        vrefint_mv = cal * 3000 / 4095
        for vdda in range(3172, 3504):
            vrefint_raw = round(vrefint_mv / vdda * 4095)
            for vbat in packs:
                got = vbat_reading(round(vbat / 4 / vdda * 4095), vrefint_raw, cal)
                assert got is not None, (cal, vdda, vbat)
                worst = max(worst, abs(got - vbat))
    assert worst <= 5
