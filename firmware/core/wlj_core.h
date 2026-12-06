/* firmware/core/wlj_core.h -- the supervisor's policy core, pure functions (plan 2026-11-07
 * Task 11).
 *
 * wl_juicer/supervisor.py and wl_juicer/status_link.py are the specification and the test
 * oracle. Every function here mirrors one of theirs, under the same name prefixed wlj_, and
 * tests/test_c_core_pure.py holds each to it on every vector of tests/policy_vectors.py. Change
 * the Python first; then this, until those tests pass again.
 *
 * C11, freestanding: no header beyond <stdint.h>, <stdbool.h> and <stddef.h>, no libc call, no
 * float, no allocation, no recursion. It builds for the host as a shared library
 * (make -C firmware host) and for the Cortex-M0+ (arm-none-eabi-gcc -ffreestanding).
 *
 * Every constant below has the value and name of the Python one, prefixed WLJ_; wlj_constants
 * exports them for the test that compares the two.
 */
#ifndef WLJ_CORE_H
#define WLJ_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ---- supervisor.py -------------------------------------------------------------------- */
#define WLJ_STEPS_PER_REVOLUTION 200u
#define WLJ_MIN_REVOLUTIONS 1u
#define WLJ_MAX_REVOLUTIONS 4u
#define WLJ_CONFIG_PULSE_MS 20u
#define WLJ_CONFIG_INTRA_FIELD_GAP_MS 20u
#define WLJ_CONFIG_FIELD_GAP_MS 100u
#define WLJ_CONFIG_TERMINATOR_MS 100u
#define WLJ_REVOLUTION_PERIOD_CEILING_MS 300u
#define WLJ_CONFIG_LEAD_MARGIN_MS 50u
#define WLJ_PREAMBLE_PULSES 3u
/* witness.FAULT_MARGIN_MS (200) + MAX_REVOLUTIONS x the period ceiling. */
#define WLJ_MAX_T_FAULT_MS 1400u
#define WLJ_CONFIG_LEAD_MS (WLJ_MAX_T_FAULT_MS + WLJ_CONFIG_LEAD_MARGIN_MS)
#define WLJ_CONFIG_FRAME_TAIL_MS WLJ_CONFIG_LEAD_MS /* option (A) */
#define WLJ_POLICY_GENERATION_MAX 7u
#define WLJ_VBAT_ADC_DIVIDER 4u
#define WLJ_VBAT_OFF_MV 6700u /* ruling F-R17 */
#define WLJ_VBAT_ON_MV 6900u  /* ruling F-R17 */
#define WLJ_VBAT_WINDOW_MS 1000u
#define WLJ_VBAT_REST_MS 100u
#define WLJ_VBAT_MIN_SAMPLES 100u
#define WLJ_VREFINT_CAL_VDDA_MV 3000u
#define WLJ_ADC_FULL_SCALE 4095u
#define WLJ_VREFINT_CAL_MIN 1608u
#define WLJ_VREFINT_CAL_MAX 1687u
#define WLJ_VDDA_MIN_MV 3100u
#define WLJ_VDDA_MAX_MV 3600u
#define WLJ_VBAT_MAX_MV 9000u
#define WLJ_DIP_WORD_BITS 16u
#define WLJ_REASON_AIR 1u
#define WLJ_REASON_FLOAT 2u
#define WLJ_REASON_BATTERY 4u
#define WLJ_REASON_PRESET 8u
#define WLJ_REASON_GATE 16u
#define WLJ_REASON_ANNOUNCING 32u
#define WLJ_CFG_PULSE_INVERTED 1u /* CFG_PULSE_MCU -> ONE HCT04 stage -> CFG_PULSE */
#define WLJ_ARM_SW_INVERTED 0u    /* ARM_SW_MCU -> two stages -> ARM_SW */
#define WLJ_MS_CLOCK_MASK 0xFFFFFFFFu
#define WLJ_OVERFLOW_CLR_MS 5u
#define WLJ_TUBE_RESET_HOLD_MS 2000u
#define WLJ_REVS_PERSIST_EVERY 100u
#define WLJ_STEP_COUNT_MASK 0xFFFFu
#define WLJ_TICK_MS 1u
#define WLJ_FRAME_LATE_TICK_MS 2u /* int(TICK_MS + EDGE_JITTER_ALLOWANCE_MS 0.6) + 1 */
#define WLJ_ABANDONED_GAP_TO_LEAD_MS 250u
#define WLJ_TICK_GAP_BOUND_MS 103u
#define WLJ_REPORT_HEARTBEAT_MS 1000u
#define WLJ_REPORT_MIN_SPACING_MS 50u
#define WLJ_U32_MAX 0xFFFFFFFFu

/* ---- status_link.py ------------------------------------------------------------------- */
#define WLJ_REPORT_MAX_LEN 208u /* 192 until Step 9e's packs= */
#define WLJ_FW_VERSION_MAX_LEN 32u
#define WLJ_VBAT_LINE_MAX_MV 9999u
#define WLJ_DIP_WORD_MAX 0xFFFFu

/* ---- C only: buffer sizes the Python has no need of ---------------------------------- */
/* "4rev,noair,nofloat", the longest configuration text (18), and its terminator. */
#define WLJ_CFG_TEXT_CAP 19u
/* The lead, two segments per config pulse (19 pulses at most: 3 + 4 + 4 + 8), the terminator. */
#define WLJ_FRAME_MAX_SEGMENTS 40u

/* A configuration the box can announce: announced_config's JuicerConfig without the two
 * nominal figures it never sends. `revs` is 1..WLJ_MAX_REVOLUTIONS. */
typedef struct {
    uint8_t revs;
    bool air_fitted;
    bool float_fitted;
} wlj_config_t;

/* One segment of a frame: a NET level held for `ms` (config_frame's (level, ms)). */
typedef struct {
    uint8_t level;
    uint16_t ms;
} wlj_segment_t;

/* ArmInputs, field for field. */
typedef struct {
    bool abd_out_high;
    bool air_sensor_bypassed;
    bool reservoir_above_float;
    uint16_t dip_preset_steps;
    bool battery_ok;
    bool gate_open;
} wlj_arm_inputs_t;

/* StatusReport, field for field, except `fw`, which wlj_format_report takes on its own (it is
 * the build's, not the tick's). A figure of -1 is `none`. `cfg` is NUL-terminated. */
typedef struct {
    uint32_t seq;
    bool armed;
    uint8_t why;
    int32_t vbat_mv;
    int32_t pack_a_mv;
    int32_t pack_b_mv;
    uint32_t revs;
    uint32_t ovf;
    bool ovf_stuck;
    uint8_t gen;
    char cfg[WLJ_CFG_TEXT_CAP];
} wlj_report_t;

/* Every shared constant, in tests/policy_vectors.py SHARED's order, for the test that compares
 * them with the Python's by name. */
typedef struct {
    uint32_t steps_per_revolution, min_revolutions, max_revolutions;
    uint32_t config_pulse_ms, config_intra_field_gap_ms, config_field_gap_ms;
    uint32_t config_terminator_ms, revolution_period_ceiling_ms, config_lead_margin_ms;
    uint32_t preamble_pulses, max_t_fault_ms, config_lead_ms, config_frame_tail_ms;
    uint32_t policy_generation_max, vbat_adc_divider;
    uint32_t vbat_off_mv, vbat_on_mv, vbat_window_ms, vbat_rest_ms, vbat_min_samples;
    uint32_t vrefint_cal_vdda_mv, adc_full_scale, vrefint_cal_min, vrefint_cal_max;
    uint32_t vdda_min_mv, vdda_max_mv, vbat_max_mv, dip_word_bits;
    uint32_t reason_air, reason_float, reason_battery, reason_preset, reason_gate;
    uint32_t reason_announcing;
    uint32_t cfg_pulse_inverted, arm_sw_inverted;
    uint32_t ms_clock_mask, overflow_clr_ms, tube_reset_hold_ms, revs_persist_every;
    uint32_t step_count_mask, tick_ms, frame_late_tick_ms, abandoned_gap_to_lead_ms;
    uint32_t tick_gap_bound_ms, report_heartbeat_ms, report_min_spacing_ms, u32_max;
    uint32_t report_max_len, fw_version_max_len, vbat_line_max_mv, dip_word_max;
} wlj_constants_t;

void wlj_constants(wlj_constants_t *out);
size_t wlj_constants_count(void);

/* ---- wlj_levels.c: raw MCU levels -> meaning, and the MCU's output levels -------------- */
/* Each `level` is a pin read; only the level the Python names counts (1 for _high/_open/the
 * latch, 0 for the float, the bypass and the button), so any other byte reads as the Python's
 * `level == k` does. */
bool wlj_abd_out_high_from_level(uint8_t level);
bool wlj_reservoir_above_float_from_level(uint8_t level);
bool wlj_air_sensor_bypassed_from_level(uint8_t level);
bool wlj_gate_open_from_level(uint8_t level);
bool wlj_queue_overflow_from_level(uint8_t level);
bool wlj_tube_reset_pressed_from_level(uint8_t level);
uint8_t wlj_overflow_clr_mcu_level(bool clear);
uint8_t wlj_cfg_pulse_mcu_level(uint8_t net_level); /* net_level 0 or 1 */
uint8_t wlj_arm_sw_mcu_level(bool arm);
/* The 16 PRESET_DATA samples, sample k in bit k -> the DIP word (preset_from_samples). */
uint16_t wlj_preset_from_samples(uint16_t samples);
void wlj_arm_inputs_from_levels(uint8_t abd_out, uint8_t bypass, uint8_t float_sw,
                                uint16_t preset_steps, bool battery_ok, uint8_t gate,
                                wlj_arm_inputs_t *out);
/* vbat_mv_from_adc: -1 for None (vrefint_raw 0). vbat_raw is a 12-bit conversion; over
 * WLJ_ADC_FULL_SCALE, which RawInputs refuses and an int32 could not always hold, it is -1. */
int32_t wlj_vbat_mv_from_adc(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal);
/* vbat_reading: -1 for None. */
int32_t wlj_vbat_reading(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal);
/* elapsed_ms: now - since on the 32-bit millisecond clock, across its wrap. */
uint32_t wlj_elapsed_ms(uint32_t now_ms, uint32_t since_ms);

/* ---- wlj_arm.c: the arming decision ---------------------------------------------------- */
bool wlj_preset_is_legal(uint16_t steps);
uint8_t wlj_withheld_by(const wlj_arm_inputs_t *inputs);
bool wlj_should_arm(const wlj_arm_inputs_t *inputs);
/* report_why: `frame_playing` is the Python's `player is not None`, `pending_arm` its
 * loop.pending_arm. */
uint8_t wlj_report_why(const wlj_arm_inputs_t *inputs, bool frame_playing, bool pending_arm,
                       bool armed);
/* announced_config: false (and *out untouched) for an illegal preset, where the Python
 * raises. */
bool wlj_announced_config(const wlj_arm_inputs_t *inputs, bool float_switch_fitted,
                          wlj_config_t *out);

/* ---- wlj_frame.c: the announcement ----------------------------------------------------- */
/* The number of segments config_frame gives, or -1 for a generation past
 * WLJ_POLICY_GENERATION_MAX or a revolution count outside 1..WLJ_MAX_REVOLUTIONS. */
int wlj_frame_len(const wlj_config_t *config, uint8_t gen);
/* Segment `index` of that frame, regenerated from the configuration (Task 12 plays the frame
 * from an index, not a stored list). false, *out untouched, outside 0..len-1 or for a frame
 * wlj_frame_len refuses. */
bool wlj_frame_segment(const wlj_config_t *config, uint8_t gen, int index, wlj_segment_t *out);
/* config_frame: the segments into out[0..count-1], and the count; or -1, writing nothing, for
 * what wlj_frame_len refuses or a frame longer than `cap`. */
int wlj_config_frame(const wlj_config_t *config, uint8_t gen, wlj_segment_t *out, int cap);

/* ---- wlj_report.c: the status line ----------------------------------------------------- */
/* CRC-8, poly 0x07, init 0, no reflection, no final XOR. */
uint8_t wlj_crc8(const uint8_t *data, size_t len);
/* fw_version_fits: 1 to 32 of [0-9A-Za-z.+_-], NUL-terminated. NULL does not fit. */
bool wlj_fw_version_fits(const char *fw);
/* config_text, NUL-terminated into buf: the length (without the NUL), or 0, writing nothing,
 * if it and its NUL do not fit in `cap`, or for a configuration with revs outside 1..4.
 * config_or_null NULL is the Python's None: `bad:<preset_steps>`. */
size_t wlj_config_text(const wlj_config_t *config_or_null, uint16_t preset_steps, char *buf,
                       size_t cap);
/* format_status_line: the line's length in bytes (no NUL), or 0, writing nothing, for a report
 * StatusReport would refuse, a fw that does not fit, or a line longer than `cap` or
 * WLJ_REPORT_MAX_LEN. No printf: the integers are formatted by hand. */
size_t wlj_format_report(const wlj_report_t *report, const char *fw, char *buf, size_t cap);

/* ---- layout, for the ctypes mirrors in tests/ccore.py --------------------------------- */
size_t wlj_sizeof_config(void);
size_t wlj_sizeof_segment(void);
size_t wlj_sizeof_arm_inputs(void);
size_t wlj_sizeof_report(void);
size_t wlj_sizeof_constants(void);
/* The two C-only sizes, as the C actually has them: the bytes of wlj_report_t's cfg array (the
 * longest configuration text and its NUL; padding in wlj_report_t would hide a drift from
 * wlj_sizeof_report), and WLJ_FRAME_MAX_SEGMENTS (the longest frame). */
size_t wlj_sizeof_report_cfg(void);
size_t wlj_frame_max_segments(void);

#endif /* WLJ_CORE_H */
