# tests/test_supervisor_battery.py
"""The battery (plan 2026-11-07, Task 5).

ARM is withheld below 6.55 V and re-armed at 6.75 V. The figure is the rested pack voltage,
averaged over 1 s windows, from an ADC calibrated against VREFINT. "Rested" means no STEP edge
on the tick and none within VBAT_REST_MS: a reading taken while the motor steps carries the
dose sag (parent spec section 5.4, 134 mV), and is never averaged in."""
import pytest

from wl_juicer.supervisor import (
    ADC_FULL_SCALE,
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
)
from wl_juicer.witness import ConfigAnnouncement, Dose, volume_ul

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
    """Firmware spec section 2, item 8 (Jake): withhold below 6.55 V, re-arm above 6.75 V,
    rested, filtered over 1 s."""
    assert (VBAT_OFF_MV, VBAT_ON_MV) == (6550, 6750)
    assert (VBAT_WINDOW_MS, VBAT_REST_MS, VBAT_MIN_SAMPLES) == (1000, 100, 100)
    assert (VREFINT_CAL_VDDA_MV, ADC_FULL_SCALE) == (3000, 4095)


def test_the_threshold_leaves_the_dose_sag_above_the_torque_floor():
    """6.55 V less parent section 5.4's 134 mV dose sag is 6.416 V, at or above the 6.4 V floor
    where parent section 5.1 analysed the torque margin. Task 8 checks the measurement's own
    error against the 16 mV left."""
    assert VBAT_OFF_MV - DOSE_SAG_MV == 6416 >= 6400


# ------------------------------------------------------------- the ADC conversion

# VBAT = 7000 mV is 1750 mV at PA0 through the sheet's 10k + 20k over 10k string. The chip's
# VREFINT_CAL is 1654 (its VREFINT read at VDDA = 3.0 V); its VREFINT is then
# 1654 * 3000 / 4095 = 1211.7 mV. Each raw value is round(V / VDDA * 4095):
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


def test_hysteresis_turns_off_below_6550_and_on_at_6750():
    ok_after = lambda mv: ok_after_windows([], mv)          # from power-up: off
    assert ok_after(6749) is False and ok_after(6750) is True
    ok_after = lambda mv: ok_after_windows([7000], mv)      # from on
    assert ok_after(6550) is True and ok_after(6549) is False
    # inside the band the state holds, either way
    assert ok_after_windows([6000], 6700) is False
    assert ok_after_windows([7000], 6551) is True
    assert ok_after_windows([7000, 6549], 6749) is False
    assert ok_after_windows([7000, 6549], 6750) is True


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
                     vbat_raw=2389, vrefint_raw=1654,         # 7000 mV at VDDA 3.0 V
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
    assert s.battery.window_sum == vbat_mv_from_adc(2389, 1654, VREFINT_CAL) == 7000


def test_with_no_calibration_the_battery_never_reads_ok():
    """at_power_up's default vrefint_cal of 0 reads every VBAT as 0 mV: fail-safe."""
    s = SupervisorState.at_power_up(0)
    for t in range(3001):
        s, out = supervisor_tick(s, GOOD_RAW, t, BUILD)
    assert (s.battery.ok, s.battery.filtered_mv, out.arm_sw_mcu) == (False, 0, 0)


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
    """Armed on 6.8 V; the rested pack then sits at 6.6 V, and one-revolution doses at 1/s
    sag it to 6.466 V while they step. Only the rested 6.6 V is averaged."""
    board = SCENARIOS["doses_at_1_per_s_on_a_6600_mv_battery"]()
    readings = [vbat_mv_from_adc(raw.vbat_raw, raw.vrefint_raw, board.vrefint_cal)
                for _, raw, _ in board.ticks]
    # the board did sag below 6.55 V: on the 200 ticks of each of the 8 doses, and no others
    assert sum(mv < VBAT_OFF_MV for mv in readings) == 8 * 200
    assert min(readings) == 6464                             # 6466 mV, as the ADC reads it
    mon = board.state.battery
    assert mon.filtered_mv == 6600     # 6.466 V loaded samples during doses are ignored
    assert mon.ok is True
    assert len(board.doses) == 8


def test_a_window_with_too_few_rested_samples_holds_the_last_value():
    board = SCENARIOS["a_sustained_4_per_s_burst_on_a_7000_mv_battery"]()
    mon = board.state.battery
    assert mon.filtered_mv == 7000     # a sustained 4/s burst
    assert mon.ok is True and len(board.doses) == 20


def test_a_dose_sag_cannot_by_itself_withhold_arm_or_flip_the_battery():
    """The rested pack at 6.6 V, inside the band: on, and staying on. Every dose sags it to
    6.466 V, below the 6.55 V off threshold. Neither 1/s doses nor a 4/s burst may withdraw
    ARM_SW, or turn the battery off on any tick after it first came on."""
    for name in ("doses_at_1_per_s_on_a_6600_mv_battery",
                 "a_sustained_4_per_s_burst_on_a_6600_mv_battery"):
        board = SCENARIOS[name]()
        assert [level for _, level in board.arm_writes] == [1], name
        assert len(board.doses) >= 8, name
        s, oks = SupervisorState.at_power_up(board.start_ms, vrefint_cal=board.vrefint_cal), []
        for now, raw, _ in board.ticks:                 # the same ticks, the state on each
            s, _ = supervisor_tick(s, raw, now, board.build)
            oks.append(s.battery.ok)
        assert all(oks[oks.index(True):]), name
        assert s.battery.filtered_mv == 6600, name


def test_a_flat_battery_withdraws_arm_and_the_line_reads_fault():
    board = SCENARIOS["a_flat_battery_while_armed"]()
    ev = board.events(DEC_MAX)
    assert board.arm_net == 0 and kinds_of(ev)[-1] == "Fault"
    assert [level for _, level in board.arm_writes] == [1, 0]
    assert not [e for e in ev if isinstance(e, Dose)]
    assert board.state.battery.ok is False


def test_arm_is_withdrawn_on_the_tick_that_closes_the_first_window_wholly_below_6550():
    """The pack falls at FLAT_AT_MS, inside the window [3000, 4000), whose mean stays above
    6.55 V. The window [4000, 5000) is wholly at 6.5 V: it closes on the tick at 5000, which
    withdraws ARM_SW."""
    board = SCENARIOS["a_flat_battery_while_armed"]()
    assert 3000 < FLAT_AT_MS < 4000
    assert board.arm_writes == [(ARMED_MS, 1), (5000, 0)]


def test_a_recovered_battery_rearms_only_at_6750_and_through_a_new_announcement():
    """Off at 5000; 6.7 V from 5910.5 re-arms nothing; 6.76 V from 8910.5 turns it on when the
    window [9000, 10000) closes, and the box announces before it arms again."""
    board = SCENARIOS["a_flat_battery_recovers_only_at_6750_mv"]()
    assert board.arm_writes == [(ARMED_MS, 1), (5000, 0), (10_000 + frame_ms(), 1)]
    ev = board.events(DEC_MAX)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert [e.t_ms for e in ev if isinstance(e, ConfigAnnouncement)][1] > 10_000
    assert volume_ul(ev, DEC_MAX) == 0.0
