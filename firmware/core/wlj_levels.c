/* firmware/core/wlj_levels.c -- raw MCU levels to meaning, the MCU's output levels, the DIP
 * word, and the battery figure. Mirrors wl_juicer/supervisor.py; every polarity is cited
 * there, per function, from the placed sheet. */
#include "wlj_core.h"

/* Field by field: a struct copy here is a memcpy call on the Cortex-M0+, and the core calls
 * nothing outside itself (test_the_cortex_m0plus_objects_call_nothing_outside_the_core). */
void wlj_constants(wlj_constants_t *out)
{
    out->steps_per_revolution = WLJ_STEPS_PER_REVOLUTION;
    out->min_revolutions = WLJ_MIN_REVOLUTIONS;
    out->max_revolutions = WLJ_MAX_REVOLUTIONS;
    out->config_pulse_ms = WLJ_CONFIG_PULSE_MS;
    out->config_intra_field_gap_ms = WLJ_CONFIG_INTRA_FIELD_GAP_MS;
    out->config_field_gap_ms = WLJ_CONFIG_FIELD_GAP_MS;
    out->config_terminator_ms = WLJ_CONFIG_TERMINATOR_MS;
    out->revolution_period_ceiling_ms = WLJ_REVOLUTION_PERIOD_CEILING_MS;
    out->config_lead_margin_ms = WLJ_CONFIG_LEAD_MARGIN_MS;
    out->preamble_pulses = WLJ_PREAMBLE_PULSES;
    out->max_t_fault_ms = WLJ_MAX_T_FAULT_MS;
    out->config_lead_ms = WLJ_CONFIG_LEAD_MS;
    out->config_frame_tail_ms = WLJ_CONFIG_FRAME_TAIL_MS;
    out->policy_generation_max = WLJ_POLICY_GENERATION_MAX;
    out->vbat_adc_divider = WLJ_VBAT_ADC_DIVIDER;
    out->vbat_off_mv = WLJ_VBAT_OFF_MV;
    out->vbat_on_mv = WLJ_VBAT_ON_MV;
    out->vbat_window_ms = WLJ_VBAT_WINDOW_MS;
    out->vbat_rest_ms = WLJ_VBAT_REST_MS;
    out->vbat_min_samples = WLJ_VBAT_MIN_SAMPLES;
    out->vrefint_cal_vdda_mv = WLJ_VREFINT_CAL_VDDA_MV;
    out->adc_full_scale = WLJ_ADC_FULL_SCALE;
    out->vrefint_cal_min = WLJ_VREFINT_CAL_MIN;
    out->vrefint_cal_max = WLJ_VREFINT_CAL_MAX;
    out->vdda_min_mv = WLJ_VDDA_MIN_MV;
    out->vdda_max_mv = WLJ_VDDA_MAX_MV;
    out->vbat_max_mv = WLJ_VBAT_MAX_MV;
    out->dip_word_bits = WLJ_DIP_WORD_BITS;
    out->reason_air = WLJ_REASON_AIR;
    out->reason_float = WLJ_REASON_FLOAT;
    out->reason_battery = WLJ_REASON_BATTERY;
    out->reason_preset = WLJ_REASON_PRESET;
    out->reason_gate = WLJ_REASON_GATE;
    out->reason_announcing = WLJ_REASON_ANNOUNCING;
    out->cfg_pulse_inverted = WLJ_CFG_PULSE_INVERTED;
    out->arm_sw_inverted = WLJ_ARM_SW_INVERTED;
    out->ms_clock_mask = WLJ_MS_CLOCK_MASK;
    out->overflow_clr_ms = WLJ_OVERFLOW_CLR_MS;
    out->tube_reset_hold_ms = WLJ_TUBE_RESET_HOLD_MS;
    out->revs_persist_every = WLJ_REVS_PERSIST_EVERY;
    out->step_count_mask = WLJ_STEP_COUNT_MASK;
    out->tick_ms = WLJ_TICK_MS;
    out->frame_late_tick_ms = WLJ_FRAME_LATE_TICK_MS;
    out->abandoned_gap_to_lead_ms = WLJ_ABANDONED_GAP_TO_LEAD_MS;
    out->tick_gap_bound_ms = WLJ_TICK_GAP_BOUND_MS;
    out->report_heartbeat_ms = WLJ_REPORT_HEARTBEAT_MS;
    out->report_min_spacing_ms = WLJ_REPORT_MIN_SPACING_MS;
    out->u32_max = WLJ_U32_MAX;
    out->report_max_len = WLJ_REPORT_MAX_LEN;
    out->fw_version_max_len = WLJ_FW_VERSION_MAX_LEN;
    out->vbat_line_max_mv = WLJ_VBAT_LINE_MAX_MV;
    out->dip_word_max = WLJ_DIP_WORD_MAX;
    out->policy_generation = WLJ_POLICY_GENERATION_RELEASE;
    out->revs_max = WLJ_REVS_MAX;
}

size_t wlj_constants_count(void) { return sizeof(wlj_constants_t) / sizeof(uint32_t); }

size_t wlj_sizeof_constants(void) { return sizeof(wlj_constants_t); }

/* HIGH = air, internal error, sensor absent. */
bool wlj_abd_out_high_from_level(uint8_t level) { return level == 1u; }

/* FLOAT_RAW pulled up; contacts closed (reservoir OK) read LOW. Only LOW is OK. */
bool wlj_reservoir_above_float_from_level(uint8_t level) { return level == 0u; }

/* AIR_SENSOR_BYPASS pulled up; the shunt installed reads LOW = bypass on. */
bool wlj_air_sensor_bypassed_from_level(uint8_t level) { return level == 0u; }

/* ARM_GATE_X through its one-way tap; only HIGH is open. */
bool wlj_gate_open_from_level(uint8_t level) { return level == 1u; }

/* QUEUE_OVERFLOW, down-shifted non-inverting to PB13: HIGH = the latch is set. */
bool wlj_queue_overflow_from_level(uint8_t level) { return level == 1u; }

/* TUBE_RESET_N on PB15: a press reads LOW; a broken wire reads HIGH, released. */
bool wlj_tube_reset_pressed_from_level(uint8_t level) { return level == 0u; }

/* ONE inverter to the active-LOW QUEUE_OVERFLOW_CLR_N: drive 1 to clear. */
uint8_t wlj_overflow_clr_mcu_level(bool clear) { return clear ? 1u : 0u; }

uint8_t wlj_cfg_pulse_mcu_level(uint8_t net_level)
{
#if WLJ_CFG_PULSE_INVERTED
    return (uint8_t)(1u - net_level);
#else
    return net_level;
#endif
}

uint8_t wlj_arm_sw_mcu_level(bool arm)
{
    uint8_t net = arm ? 1u : 0u;
#if WLJ_ARM_SW_INVERTED
    return (uint8_t)(1u - net);
#else
    return net;
#endif
}

/* Two cascaded 74HC165s sampled read-then-clock deliver BIT7 .. BIT0, then BIT15 .. BIT8:
 * sample k (k < 8) is bit 7 - k, and sample k (k >= 8) is bit 23 - k. */
uint16_t wlj_preset_from_samples(uint16_t samples)
{
    uint32_t value = 0u;
    for (uint32_t k = 0u; k < WLJ_DIP_WORD_BITS; k++) {
        uint32_t bit_index = (k < 8u) ? 7u - k : 23u - k;
        value |= (((uint32_t)samples >> k) & 1u) << bit_index;
    }
    return (uint16_t)value;
}

void wlj_arm_inputs_from_levels(uint8_t abd_out, uint8_t bypass, uint8_t float_sw,
                                uint16_t preset_steps, bool battery_ok, uint8_t gate,
                                wlj_arm_inputs_t *out)
{
    out->abd_out_high = wlj_abd_out_high_from_level(abd_out);
    out->air_sensor_bypassed = wlj_air_sensor_bypassed_from_level(bypass);
    out->reservoir_above_float = wlj_reservoir_above_float_from_level(float_sw);
    out->dip_preset_steps = preset_steps;
    out->battery_ok = battery_ok;
    out->gate_open = wlj_gate_open_from_level(gate);
}

/* (VBAT_ADC_DIVIDER * VREFINT_CAL_VDDA_MV * cal * vbat_raw) // (vrefint_raw * ADC_FULL_SCALE),
 * floored, in uint64: the numerator reaches 4 * 3000 * 65535 * 4095 ~ 3.2e12. With vbat_raw
 * at most 4095 the quotient is at most 4 * 3000 * 65535 = 786 420 000, inside int32. */
int32_t wlj_vbat_mv_from_adc(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal)
{
    if (vrefint_raw == 0u || vbat_raw > WLJ_ADC_FULL_SCALE) {
        return -1;
    }
    uint64_t num = (uint64_t)WLJ_VBAT_ADC_DIVIDER * WLJ_VREFINT_CAL_VDDA_MV * cal * vbat_raw;
    uint64_t den = (uint64_t)vrefint_raw * WLJ_ADC_FULL_SCALE;
    return (int32_t)(num / den);
}

/* vbat_reading: no reading (-1) for a calibration word outside its band, a pair implying a
 * VDDA outside [VDDA_MIN_MV, VDDA_MAX_MV] (which also refuses vrefint_raw 0), or a figure above
 * VBAT_MAX_MV. The products fit uint32: 3000 * 1687 and 3600 * 65535 are both under 2^28. */
int32_t wlj_vbat_reading(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal)
{
    if (cal < WLJ_VREFINT_CAL_MIN || cal > WLJ_VREFINT_CAL_MAX) {
        return -1;
    }
    uint32_t implied = WLJ_VREFINT_CAL_VDDA_MV * (uint32_t)cal;
    if (WLJ_VDDA_MIN_MV * (uint32_t)vrefint_raw > implied
        || implied > WLJ_VDDA_MAX_MV * (uint32_t)vrefint_raw) {
        return -1;
    }
    int32_t mv = wlj_vbat_mv_from_adc(vbat_raw, vrefint_raw, cal);
    return (mv < 0 || mv > (int32_t)WLJ_VBAT_MAX_MV) ? -1 : mv;
}

uint32_t wlj_elapsed_ms(uint32_t now_ms, uint32_t since_ms)
{
    return (now_ms - since_ms) & WLJ_MS_CLOCK_MASK;
}
