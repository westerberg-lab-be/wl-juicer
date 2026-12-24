/* firmware/core/wlj_core.h -- the supervisor's policy core, pure functions (plan 2026-11-07
 * Task 11).
 *
 * wl_xreward/supervisor.py and wl_xreward/status_link.py are the specification and the test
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
 *
 * Task 12 adds the state and the tick (wlj_monitors.c, wlj_tick.c): wlj_init and wlj_tick mirror
 * SupervisorState.at_power_up and supervisor_tick, and tests/test_c_core_tick.py holds them to
 * it tick by tick on every scenario of tests/supervisor_board.py and on seeded random inputs.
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
#define WLJ_CONFIG_TERMINATOR_MS 50u /* Step 9t: ARM before a far end can read "ready" (60 ms) */
#define WLJ_REVOLUTION_PERIOD_CEILING_MS 300u
#define WLJ_CONFIG_LEAD_MARGIN_MS 50u
#define WLJ_PREAMBLE_PULSES 3u
/* witness.FAULT_MARGIN_MS (200) + MAX_REVOLUTIONS x the period ceiling. */
#define WLJ_MAX_T_FAULT_MS 1400u
#define WLJ_CONFIG_LEAD_MS (WLJ_MAX_T_FAULT_MS + WLJ_CONFIG_LEAD_MARGIN_MS)
#define WLJ_CONFIG_FRAME_TAIL_MS WLJ_CONFIG_LEAD_MS /* option (A) */
#define WLJ_POLICY_GENERATION_MAX 7u
/* The release generation (supervisor.POLICY_GENERATION). Bumped, with the Python one, whenever
 * the arming policy changes: firmware/core/policy_generations.json records each one's policy
 * fingerprint, and tests/test_c_core_tick.py fails until both are bumped and it is recorded.
 * Not the generation a build announces: that is wlj_build_t.policy_generation, which Task 13's
 * `make target WLJ_BUILD_GENERATION=...` sets (0 for an untagged build). Named apart so that a
 * -D of the one can never redefine, or silently become, the other (Task 12 review 1, M-4). */
#define WLJ_POLICY_GENERATION_RELEASE 3u /* Step 9u: the dose limit, and `stall` */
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
/* C only: the VREFINT conversions the VDDA band admits for some calibration word in its band,
 * ceil(3000 * CAL_MIN / VDDA_MAX) and floor(3000 * CAL_MAX / VDDA_MIN): wlj_vbat_reading's
 * reciprocal table covers exactly these. */
#define WLJ_VREFINT_RAW_MIN                                                                  \
    ((WLJ_VREFINT_CAL_VDDA_MV * WLJ_VREFINT_CAL_MIN + WLJ_VDDA_MAX_MV - 1u) / WLJ_VDDA_MAX_MV)
#define WLJ_VREFINT_RAW_MAX ((WLJ_VREFINT_CAL_VDDA_MV * WLJ_VREFINT_CAL_MAX) / WLJ_VDDA_MIN_MV)
#define WLJ_DIP_WORD_BITS 16u
#define WLJ_REASON_AIR 1u
#define WLJ_REASON_FLOAT 2u
#define WLJ_REASON_BATTERY 4u
#define WLJ_REASON_PRESET 8u
#define WLJ_REASON_GATE 16u
#define WLJ_REASON_ANNOUNCING 32u
#define WLJ_REASON_STALL 64u  /* in place of GATE: a closure with no STEP in it (R-L106) */
#define WLJ_REASON_LIMIT 128u /* the doses and the requests disagree (R-L113) */
#define WLJ_REASON_PRIME 256u /* PRIME or PURGE ran too long, and is not let go yet */
#define WLJ_REASONS 9u        /* C only: how many */
#define WLJ_CFG_PULSE_INVERTED 1u /* CFG_PULSE_MCU -> ONE HCT04 stage -> CFG_PULSE */
#define WLJ_ARM_SW_INVERTED 0u    /* ARM_SW_MCU -> two stages -> ARM_SW */
#define WLJ_MS_CLOCK_MASK 0xFFFFFFFFu
#define WLJ_OVERFLOW_CLR_MS 5u
#define WLJ_TUBE_RESET_HOLD_MS 2000u
#define WLJ_REVS_PERSIST_EVERY 100u
#define WLJ_STEP_COUNT_MASK 0xFFFFu
/* U32_MAX // STEPS_PER_REVOLUTION: the step count saturates at U32_MAX, and a stored count
 * above this is clamped to it (Task 4 review 1, H-2). */
#define WLJ_REVS_MAX 21474836u
/* Step 9u, the dose limit and the gate's closure: supervisor.py derives each. */
#define WLJ_DOSE_CREDIT_MAX 16u
#define WLJ_DOSE_GAP_MS 10u
#define WLJ_DOSE_LATE_GAP_MS 13u
#define WLJ_DOSE_STEPS_SLACK 4u
#define WLJ_DOSE_IDLE_MS 100u
#define WLJ_STRAY_STEP_TICKS 8u
#define WLJ_GATE_SILENT_MS 10u
#define WLJ_GATE_OPEN_TICKS 3u
#define WLJ_PRESS_LIMIT_STEPS 81000u /* 120.0 s, 20.25 mL */
#define WLJ_PRESS_LET_GO_MS 100u
/* kept_word's bits: the platform keeps the word over an MCU reset (platform/g030/kept.c). */
#define WLJ_KEPT_LIMIT 0x80000000u
#define WLJ_KEPT_PRESS 0x40000000u
#define WLJ_KEPT_STEPS_MASK 0x1FFFFu
#define WLJ_TICK_MS 1u
#define WLJ_FRAME_LATE_TICK_MS 2u /* int(TICK_MS + EDGE_JITTER_ALLOWANCE_MS 0.6) + 1 */
#define WLJ_ABANDONED_GAP_TO_LEAD_MS 250u
#define WLJ_TICK_GAP_BOUND_MS 103u
#define WLJ_REPORT_HEARTBEAT_MS 1000u
#define WLJ_REPORT_MIN_SPACING_MS 50u
#define WLJ_U32_MAX 0xFFFFFFFFu

/* ---- status_link.py ------------------------------------------------------------------- */
/* The cap the buffers are sized to; the longest line the core makes is WLJ_LONGEST_LINE_LEN
 * (status_link.LONGEST_LINE_LEN). Plan Task 15 raised the cap from 208 (Task 6 review 1). */
#define WLJ_REPORT_MAX_LEN 256u
#define WLJ_LONGEST_LINE_LEN 234u /* 216 + Step 9u's ,stall ,limit and ,prime */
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
    bool gate_silent;
    bool doses_within_limit;
    bool press_within_limit;
} wlj_arm_inputs_t;

/* StatusReport, field for field, except `fw`, which wlj_format_report takes on its own (it is
 * the build's, not the tick's). A figure of -1 is `none`. `cfg` is NUL-terminated. */
typedef struct {
    uint32_t seq;
    bool armed;
    uint16_t why; /* nine reasons */
    int32_t vbat_mv;
    int32_t pack_a_mv;
    int32_t pack_b_mv;
    uint32_t revs;
    uint32_t ovf;
    bool ovf_stuck;
    uint8_t gen;
    char cfg[WLJ_CFG_TEXT_CAP];
    bool revs_unsaved; /* Task 15: StatusReport's last field, here last too */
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
    uint32_t policy_generation, revs_max; /* Task 12 */
    uint32_t longest_line_len;            /* Task 15 */
    uint32_t reason_stall, reason_limit;  /* Step 9u, to the end */
    uint32_t dose_credit_max, dose_gap_ms, dose_late_gap_ms, dose_steps_slack, dose_idle_ms;
    uint32_t stray_step_ticks, gate_silent_ms, gate_open_ticks;
    uint32_t reason_prime, press_limit_steps, press_let_go_ms, kept_limit, kept_press, kept_steps_mask;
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
uint8_t wlj_motor_cut_mcu_level(bool cut);
/* The 16 PRESET_DATA samples, sample k in bit k -> the DIP word (preset_from_samples). */
uint16_t wlj_preset_from_samples(uint16_t samples);
void wlj_arm_inputs_from_levels(uint8_t abd_out, uint8_t bypass, uint8_t float_sw,
                                uint16_t preset_steps, bool battery_ok, uint8_t gate,
                                bool gate_silent, bool doses_within_limit, bool press_within_limit,
                                wlj_arm_inputs_t *out);
/* vbat_mv_from_adc: -1 for None (vrefint_raw 0). vbat_raw is a 12-bit conversion; over
 * WLJ_ADC_FULL_SCALE, which RawInputs refuses and an int32 could not always hold, it is -1. */
int32_t wlj_vbat_mv_from_adc(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal);
/* vbat_reading: -1 for None. */
int32_t wlj_vbat_reading(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal);
/* C only. The high 32 bits of a * b, without a libgcc call. */
uint32_t wlj_mul_hi(uint32_t a, uint32_t b);
/* C only. The battery figure's reciprocal for this VREFINT conversion (wlj_levels.c), or 0
 * outside [WLJ_VREFINT_RAW_MIN, WLJ_VREFINT_RAW_MAX]. Exported for the test that regenerates it. */
uint32_t wlj_vbat_reciprocal(uint16_t vrefint_raw);
/* elapsed_ms: now - since on the 32-bit millisecond clock, across its wrap. */
uint32_t wlj_elapsed_ms(uint32_t now_ms, uint32_t since_ms);

/* ---- wlj_arm.c: the arming decision ---------------------------------------------------- */
bool wlj_preset_is_legal(uint16_t steps);
uint16_t wlj_withheld_by(const wlj_arm_inputs_t *inputs);
bool wlj_should_arm(const wlj_arm_inputs_t *inputs);
/* report_why: `frame_playing` is the Python's `player is not None`, `pending_arm` its
 * loop.pending_arm. */
uint16_t wlj_report_why(const wlj_arm_inputs_t *inputs, bool frame_playing, bool pending_arm,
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
/* config_text into an array that holds any text (C only; the tick's): one pass, no measure. */
size_t wlj_config_text_whole(const wlj_config_t *config_or_null, uint16_t preset_steps,
                             char buf[WLJ_CFG_TEXT_CAP]);
/* format_status_line: the line's length in bytes (no NUL), or 0, writing nothing, for a report
 * StatusReport would refuse, a fw that does not fit, or a line longer than `cap` or
 * WLJ_REPORT_MAX_LEN. No printf: the integers are formatted by hand. */
size_t wlj_format_report(const wlj_report_t *report, const char *fw, char *buf, size_t cap);
/* report_valid: what StatusReport refuses, and a fw that does not fit, is false. A valid report's
 * line is at most WLJ_REPORT_MAX_LEN bytes. */
bool wlj_report_valid(const wlj_report_t *report, const char *fw);
/* report_valid's cheap half, the fields the formatter's item table relies on (re-review 1, RM-1):
 * why is reason bits only (nine since Step 9u), 0 while armed, and each figure is -1 or 0..9999 mV. The
 * policy half tests this on every snapshot; the rest (gen, fw, cfg) it tests as it can fail. */
bool wlj_report_fields_ok(const wlj_report_t *report);

/* ---- the report half (ruling F-R24): one line, formatted a chunk at a time ----------------
 * The policy half (wlj_tick_policy) snapshots the report of a line that is due into an idle
 * wlj_line_t; the report step then formats it, WLJ_REPORT_CHUNK bytes a pass, into line.buf,
 * which the UART drains (Task 14); the line is idle again once every byte is formatted and the
 * platform says every byte is sent. While it is not idle no line is due (wlj_tick_policy): the
 * reasons gather in report_seen as between two lines, and seq does not advance. A zeroed
 * wlj_line_t is idle. buf[0..len-1] are final as soon as they are written, so the UART may send
 * them while the rest is formatted. */
enum { WLJ_LINE_IDLE = 0, WLJ_LINE_FORMATTING = 1, WLJ_LINE_FORMATTED = 2 };
/* Bytes the report step formats a pass: firmware/tools/wcet.py bounds the step (about 280 cycles
 * a byte), and tests/test_firmware_build.py holds it, with the write, the kick and the rest of the
 * pass, to the margin ruling F-R25 sets in the 250 us left after the write; 6 would not fit. The
 * longest line, WLJ_LONGEST_LINE_LEN (234) bytes, takes 47 passes and a 48th to free the line: at
 * one pass a millisecond, inside the 50 ms that WLJ_REPORT_MIN_SPACING_MS puts between two lines,
 * so no line waits on the one before it while the UART keeps up (at 115 200 baud it sends about
 * 11 bytes a millisecond). A line as long as the cap, 256, would need 53: the cap is not a
 * length the core makes (tests/test_c_core_tick.py). */
#define WLJ_REPORT_CHUNK 5u
typedef struct {
    uint8_t phase;   /* WLJ_LINE_* */
    wlj_report_t r;  /* the snapshot */
    const char *fw;  /* the build's fw text; it outlives the line */
    /* where the formatting is: the next item, the rest of the current text, the number being
     * written (value, its next power of ten and its last, whether a voltage's point is still to
     * come, digits), the why names left, the CRC so far and the line's, the CRC's two digits */
    uint8_t item;
    const char *str;
    uint32_t value;
    uint8_t power;
    uint8_t last_power;
    bool point;
    bool digits;
    uint16_t why_rest;
    uint8_t crc;
    uint8_t line_crc;
    char tmp[3];
    uint16_t len;
    char buf[WLJ_REPORT_MAX_LEN];
} wlj_line_t;
/* The policy half's: start formatting line->r, which it has filled and wlj_report_valid
 * passed, with the build's fw text. */
void wlj_line_begin(wlj_line_t *line, const char *fw);
/* The report step, one per pass, after the kick: formats WLJ_REPORT_CHUNK more bytes while the
 * line is being formatted; once it is formatted and `sent` (the bytes the UART has sent) has
 * reached its length, makes it idle. */
void wlj_report_step(wlj_line_t *line, size_t sent);
/* The host's and the tests' form of the formatting: up to `chunk` more bytes. */
void wlj_report_format(wlj_line_t *line, size_t chunk);
/* For the host's tests, which see a wlj_line_t only as bytes. */
size_t wlj_sizeof_line(void);
uint8_t wlj_line_phase(const wlj_line_t *line);
size_t wlj_line_len(const wlj_line_t *line);
const char *wlj_line_text(const wlj_line_t *line);
wlj_report_t *wlj_line_report(wlj_line_t *line);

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

/* ==== Task 12: the state and the 1 ms tick ============================================== */

/* BuildInfo: the generation the frames and the line carry (0..7, 0 an untagged development
 * build), and the firmware version the line carries (NUL-terminated, 1-32 of [0-9A-Za-z.+_-]).
 * Neither is checked here as BuildInfo checks it; a build the frame or the line refuses is a
 * fail-safe stop or a refused line (wlj_tick). */
typedef struct {
    uint8_t policy_generation;
    const char *fw_version;
} wlj_build_t;

/* RawInputs, field for field and in its order: the levels and conversions the MCU reads. */
typedef struct {
    uint8_t abd_out;
    uint8_t float_sw;
    uint8_t bypass;
    uint16_t preset_samples;
    uint16_t vbat_raw;
    uint16_t vrefint_raw;
    uint8_t gate;
    uint16_t step_count;
    uint8_t tube_button;
    uint8_t queue_overflow;
    uint16_t pack_a_raw;
    uint16_t pack_b_raw;
    uint8_t log_unsaved; /* Task 15: 1 while the counter log's last write failed (main.c) */
    /* Step 9u: REWARD_IN's rises (TIM1). READ AFTER step_count AND BEFORE gate: the dose limit
     * rests on that order (wlj_limit_step). */
    uint16_t request_count;
} wlj_raw_t;

/* TickOutputs: the four pins, the word to keep over a reset, the persist request (persist_revs is meaningful only with
 * `persist`), and the status line, report[0..report_len-1], no NUL; report_len 0 is no line. */
typedef struct {
    uint8_t arm_sw_mcu;
    uint8_t cfg_pulse_mcu;
    uint8_t overflow_clr_mcu;
    uint8_t motor_cut_mcu; /* Q203's gate: 1 takes the motor's current away */
    uint32_t kept;         /* kept_word */
    bool persist;
    uint32_t persist_revs;
    uint16_t report_len;
    char report[WLJ_REPORT_MAX_LEN];
} wlj_out_t;

/* The monitors, field for field. Python's None is a has_ flag beside the value; a figure of -1
 * is None (filtered_mv). */
typedef struct {
    uint32_t count; /* saturating at WLJ_U32_MAX (H-2) */
    bool prev_latched;
    bool has_clr_until;
    uint32_t clr_until_ms;
    bool stuck;
} wlj_overflow_t;

typedef struct {
    uint32_t steps; /* saturating at WLJ_U32_MAX (H-2) */
    uint16_t hw_last;
    bool has_last_step;
    uint32_t last_step_ms;
    bool has_press_since;
    uint32_t press_since_ms;
    bool reset_done;
    uint32_t saved_revs;
} wlj_revs_t;

/* window_sum is at most WLJ_VBAT_MAX_MV per rested tick, and a window holds the ticks of under
 * WLJ_VBAT_WINDOW_MS distinct ms (wlj_tick's precondition: now_ms advances every call), so at most
 * 9 000 000: well inside uint32. */
typedef struct {
    int32_t filtered_mv;
    bool ok;
    uint32_t window_start_ms;
    uint32_t window_sum;
    uint32_t window_n;
    uint32_t window_bad;
} wlj_battery_t;

/* DoseLimit (Step 9u, ruling R-L113). */
typedef struct {
    uint16_t req_last;
    uint8_t credit; /* 0..WLJ_DOSE_CREDIT_MAX */
    uint16_t left;
    bool between;
    bool has_last_req;
    uint32_t last_req_ms;
    bool single;
    bool req_quiet;
    bool has_due;
    uint32_t due_ms;
    uint8_t stray; /* 0..WLJ_STRAY_STEP_TICKS */
    bool was_open;
    bool latched;
} wlj_limit_t;

/* GateClosure (Step 9u, ruling R-L106). */
typedef struct {
    bool closed;
    uint32_t since_ms;
    bool second_next;
    bool moved;
    uint8_t open_ticks; /* under WLJ_GATE_OPEN_TICKS */
} wlj_closure_t;

/* PressLimit (Step 9u): PRIME, PURGE and their park, in steps. */
typedef struct {
    uint32_t steps; /* 0..WLJ_PRESS_LIMIT_STEPS */
    uint32_t last_ms;
    bool over;
} wlj_press_t;

/* loop_step's actions: ARM (arm), CFG idle (cfg_idle), or a frame of `config` at `gen` (emit). */
enum { WLJ_ACT_ARM = 1, WLJ_ACT_CFG_IDLE = 2, WLJ_ACT_EMIT = 3 };
#define WLJ_ACTIONS_MAX 3u
typedef struct {
    uint8_t kind;
    bool arm;
    uint8_t gen;
    wlj_config_t config;
} wlj_action_t;

/* LoopState. */
typedef struct {
    bool armed;
    bool pending_arm;
    bool has_announced;
    wlj_config_t announced;
} wlj_loop_t;

/* FramePlayer. Its segments are not stored: they are the frame of (config, gen), regenerated by
 * wlj_frame_segment, after the abandon's LOW of low_ms when lead_index is 1. */
typedef struct {
    bool playing; /* the Python's player is not None */
    wlj_config_t config;
    uint8_t gen;
    uint8_t segment;
    uint8_t lead_index;
    uint16_t low_ms;
    uint32_t start_ms;
    bool has_low_since;
    uint32_t low_since_ms;
    bool gate_closed_seen;
    bool long_gap;
    uint8_t then_n;
    wlj_action_t then[WLJ_ACTIONS_MAX - 1u];
} wlj_player_t;

/* SupervisorState. last_report_key is (key_armed, key_why, key_cfg); key_cfg is not the text but the
 * number that makes it (cfg_key in wlj_tick.c): the pass's budget has no room to compare and copy texts. */
typedef struct {
    wlj_loop_t loop;
    wlj_player_t player;
    bool arm_sw;
    uint8_t cfg_net;
    wlj_overflow_t overflow;
    wlj_revs_t revs;
    wlj_battery_t battery;
    uint16_t vrefint_cal;
    uint32_t report_seq;
    bool has_last_report;
    uint32_t last_report_ms;
    bool key_armed;
    uint16_t key_why;
    uint32_t key_cfg;
    uint16_t report_seen;
    bool has_last_tick;
    uint32_t last_tick_ms;
    bool framed_since_power_up;
    wlj_battery_t packs[2];
    wlj_limit_t limit;
    wlj_closure_t closure;
    wlj_press_t press;
} wlj_state_t;

/* ---- wlj_monitors.c: the two counters and the battery ---------------------------------- */
void wlj_overflow_at_power_up(wlj_overflow_t *o);
/* overflow_step: steps *o, and returns whether to assert the clear. */
bool wlj_overflow_step(wlj_overflow_t *o, bool latched, uint32_t now_ms);
/* RevolutionMonitor.at_power_up, clamping stored_revs to WLJ_REVS_MAX (H-2). */
void wlj_revs_at_power_up(wlj_revs_t *r, uint32_t stored_revs);
uint32_t wlj_revs(const wlj_revs_t *r);
void wlj_revolution_step(wlj_revs_t *r, uint16_t step_count_hw, bool reset_pressed,
                         uint32_t now_ms);
bool wlj_persist_due(const wlj_revs_t *r);
bool wlj_rested_at(const wlj_revs_t *r, uint32_t now_ms);
void wlj_battery_at_power_up(wlj_battery_t *b, uint32_t now_ms);
/* battery_step: vbat_mv -1 is None (no reading), and is never compared or summed as a figure.
 * PRECONDITION: vbat_mv is -1 or 0..WLJ_VBAT_MAX_MV, as wlj_vbat_reading gives it (the window's
 * uint32 sum and the mean's 14-bit long division rest on it). */
void wlj_battery_step(wlj_battery_t *b, int32_t vbat_mv, bool rested, uint32_t now_ms);

/* What one tick tells the dose limit: dose_limit_step's arguments, by name. */
typedef struct {
    uint16_t request_count;
    uint32_t new_steps;    /* this tick's STEP edges */
    bool has_last_step;    /* the last tick with any, this one's included */
    uint32_t last_step_ms;
    bool arm_sw;           /* as the last tick drove it */
    bool gate_open;        /* as this tick read it */
    uint32_t dose_steps;   /* the announced preset */
    uint32_t gap_ms;       /* since the last tick */
} wlj_limit_in_t;
void wlj_limit_at_power_up(wlj_limit_t *d, bool latched);
void wlj_limit_step(wlj_limit_t *d, const wlj_limit_in_t *in, uint32_t now_ms);
void wlj_closure_at_power_up(wlj_closure_t *g);
void wlj_closure_step(wlj_closure_t *g, bool gate_open, uint32_t new_steps, uint32_t now_ms);
bool wlj_gate_silent_at(const wlj_closure_t *g, uint32_t now_ms);
void wlj_press_at_power_up(wlj_press_t *p, uint32_t now_ms, uint32_t steps, bool over);
void wlj_press_step(wlj_press_t *p, bool gate_open, uint32_t new_steps, uint32_t now_ms);

/* ---- wlj_tick.c: SupervisorState.at_power_up and supervisor_tick ----------------------- */
/* `kept` is the last wlj_out_t.kept before an MCU reset, and 0 at a power-up. */
void wlj_init(wlj_state_t *s, uint32_t now_ms, uint32_t stored_revs, uint16_t vrefint_cal,
              uint32_t kept);
/* One tick, on the host: wlj_tick_policy, then the whole line formatted at once (the platform
 * calls the two halves itself, wlj_tick_policy and wlj_report_step). Every output is written;
 * the pins before the line. A frame the core cannot make (a generation past
 * WLJ_POLICY_GENERATION_MAX) is a fail-safe stop: ARM off, CFG idle HIGH, nothing playing,
 * nothing pending. A line wlj_report_valid refuses is no line (report_len 0): seq does not
 * advance and report_seen is kept. The oracle can produce neither, so either is a divergence in
 * every vector.
 * PRECONDITION (wlj_tick_policy's too): now_ms advances by at least 1 between calls (modulo
 * 2^32). The platform waits for wlj_now_ms() to change before it calls wlj_tick_policy (plan
 * Task 13). The battery window then
 * sums at most WLJ_VBAT_WINDOW_MS readings, at most 9,000,000 in a uint32_t; ticks repeated at
 * one now_ms would sum without bound and wrap it (480 000 rested 9000 mV ticks close as 52 mV,
 * not OK, where the Python reads 9000 mV: Task 12 review 1, M-2). The error falls the safe way,
 * but it is a divergence, and the core does not guard against it, because the guard would be
 * policy the oracle lacks. */
void wlj_tick(wlj_state_t *s, const wlj_raw_t *raw, uint32_t now_ms, const wlj_build_t *build,
              wlj_out_t *out);
/* The policy half of one tick (ruling F-R24), which the platform calls: everything wlj_tick
 * does but format the line. Pins, persist and report_len 0 into *out (out->report is not
 * touched); a line that is due, valid, and finds `line` idle is snapshotted into it
 * (wlj_line_begin), and seq, the last report's time and key, and report_seen move on as
 * wlj_tick's do. A line that is due while `line` is busy is not due yet: report_seen keeps the
 * reasons, as between lines, and the line goes on a later tick. wlj_tick is this, with a line of
 * its own, and the whole line formatted at once into out->report. The pins and the persist do
 * not depend on the line (tests/test_c_core_tick.py). */
void wlj_tick_policy(wlj_state_t *s, const wlj_raw_t *raw, uint32_t now_ms,
                     const wlj_build_t *build, wlj_out_t *out, wlj_line_t *line);
uint8_t wlj_policy_generation_release(void);

size_t wlj_sizeof_state(void);
size_t wlj_sizeof_raw(void);
size_t wlj_sizeof_out(void);
size_t wlj_sizeof_build(void);
size_t wlj_sizeof_overflow(void);
size_t wlj_sizeof_revs(void);
size_t wlj_sizeof_battery(void);
size_t wlj_sizeof_limit(void);
size_t wlj_sizeof_closure(void);
size_t wlj_sizeof_limit_in(void);
size_t wlj_sizeof_press(void);

#endif /* WLJ_CORE_H */
