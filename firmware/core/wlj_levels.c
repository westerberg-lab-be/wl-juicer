/* firmware/core/wlj_levels.c -- raw MCU levels to meaning, the MCU's output levels, the DIP
 * word, and the battery figure. Mirrors wl_xreward/supervisor.py; every polarity is cited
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
    out->longest_line_len = WLJ_LONGEST_LINE_LEN;
    out->reason_stall = WLJ_REASON_STALL;
    out->reason_limit = WLJ_REASON_LIMIT;
    out->dose_credit_max = WLJ_DOSE_CREDIT_MAX;
    out->dose_gap_ms = WLJ_DOSE_GAP_MS;
    out->dose_late_gap_ms = WLJ_DOSE_LATE_GAP_MS;
    out->dose_steps_slack = WLJ_DOSE_STEPS_SLACK;
    out->dose_idle_ms = WLJ_DOSE_IDLE_MS;
    out->stray_step_ticks = WLJ_STRAY_STEP_TICKS;
    out->gate_silent_ms = WLJ_GATE_SILENT_MS;
    out->gate_open_ticks = WLJ_GATE_OPEN_TICKS;
    out->reason_prime = WLJ_REASON_PRIME;
    out->press_limit_steps = WLJ_PRESS_LIMIT_STEPS;
    out->press_let_go_ms = WLJ_PRESS_LET_GO_MS;
    out->kept_limit = WLJ_KEPT_LIMIT;
    out->kept_press = WLJ_KEPT_PRESS;
    out->kept_steps_mask = WLJ_KEPT_STEPS_MASK;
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

/* MOTOR_CUT_MCU is Q203's gate: 1 shorts VREF, and the motor has no current. */
uint8_t wlj_motor_cut_mcu_level(bool cut) { return cut ? 1u : 0u; }

/* Two cascaded 74HC165s sampled read-then-clock deliver BIT7 .. BIT0, then BIT15 .. BIT8:
 * sample k (k < 8) is bit 7 - k, and sample k (k >= 8) is bit 23 - k. */
/* That is each byte's bits reversed in place: swap the nibbles, then the pairs, then the bits,
 * of both bytes at once (no loop: Task 13 review 1, I-2). tests/test_c_core_pure.py tries all
 * 65 536 words against the Python. */
_Static_assert(WLJ_DIP_WORD_BITS == 16u, "two cascaded 74HC165s: re-derive the reversal");
uint16_t wlj_preset_from_samples(uint16_t samples)
{
    uint32_t v = samples;
    v = ((v & 0xF0F0u) >> 4) | ((v & 0x0F0Fu) << 4);
    v = ((v & 0xCCCCu) >> 2) | ((v & 0x3333u) << 2);
    v = ((v & 0xAAAAu) >> 1) | ((v & 0x5555u) << 1);
    return (uint16_t)v;
}

void wlj_arm_inputs_from_levels(uint8_t abd_out, uint8_t bypass, uint8_t float_sw,
                                uint16_t preset_steps, bool battery_ok, uint8_t gate,
                                bool gate_silent, bool doses_within_limit, bool press_within_limit,
                                wlj_arm_inputs_t *out)
{
    out->abd_out_high = wlj_abd_out_high_from_level(abd_out);
    out->air_sensor_bypassed = wlj_air_sensor_bypassed_from_level(bypass);
    out->reservoir_above_float = wlj_reservoir_above_float_from_level(float_sw);
    out->dip_preset_steps = preset_steps;
    out->battery_ok = battery_ok;
    out->gate_open = wlj_gate_open_from_level(gate);
    out->gate_silent = gate_silent;
    out->doses_within_limit = doses_within_limit;
    out->press_within_limit = press_within_limit;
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

/* The high 32 bits of a * b, in 32-bit operations: four 16 x 16 products (the Cortex-M0+ has a
 * single-cycle MULS but no UMULL, and a uint64_t product is a libgcc call). */
uint32_t wlj_mul_hi(uint32_t a, uint32_t b)
{
    uint32_t a0 = a & 0xFFFFu;
    uint32_t a1 = a >> 16;
    uint32_t b0 = b & 0xFFFFu;
    uint32_t b1 = b >> 16;
    uint32_t p01 = a0 * b1;
    uint32_t p10 = a1 * b0;
    uint32_t mid = ((a0 * b0) >> 16) + (p01 & 0xFFFFu) + (p10 & 0xFFFFu); /* < 3 * 2^16 */
    return a1 * b1 + (p01 >> 16) + (p10 >> 16) + (mid >> 16);
}

/* The battery figure without a divide (Task 13 review 1, I-2; ruling F-R24). Inside
 * wlj_vbat_reading's domain -- cal in [WLJ_VREFINT_CAL_MIN, WLJ_VREFINT_CAL_MAX], vrefint_raw in
 * the VDDA band for that cal, so in [WLJ_VREFINT_RAW_MIN, WLJ_VREFINT_RAW_MAX], and vbat_raw at
 * most WLJ_ADC_FULL_SCALE -- the figure
 *
 *     floor(4 * 3000 * cal * vbat_raw / (4095 * vrefint_raw))
 *
 * is floor(Y * T / 2^43), with Y = 5 * cal * vbat_raw (< 2^26) and
 * T = VBAT_RECIPROCAL[vrefint_raw - WLJ_VREFINT_RAW_MIN] = ceil(4 * 3000 * 2^43 / (5 * 4095 *
 * vrefint_raw)) (< 2^32): one wlj_mul_hi and a shift. The textbook bound (Y * error < 2^43) does
 * not cover every entry, so exactness is not argued: it is checked, every (cal, vrefint_raw,
 * vbat_raw) of the domain against the uint64 floor division of wlj_vbat_mv_from_adc
 * (tests/test_c_core_pure.py, test_the_battery_reciprocal_is_exact_over_its_whole_domain: 80
 * cal words x their band x 4096 conversions, 72 589 312 readings, no difference). Of the scales
 * {1, 3, 5, 15, 25, 75, 125, 375, 512} and shifts 38 to 46 with both factors in 32 bits, scale 5
 * and shift 43 are the only pair with no difference (shift 42 gives 8 differences; scale 1 is
 * exact from shift 41, where T needs 33 bits). The same test regenerates the table from the
 * formula. */
#define WLJ_VBAT_RECIP_SCALE 5u
#define WLJ_VBAT_RECIP_SHIFT 43u
static const uint32_t VBAT_RECIPROCAL[WLJ_VREFINT_RAW_MAX - WLJ_VREFINT_RAW_MIN + 1u] = {
    3847178623u, 3844309735u, 3841445122u, 3838584776u, 3835728686u, 3832876843u,
    3830029238u, 3827185861u, 3824346702u, 3821511753u, 3818681003u, 3815854444u,
    3813032067u, 3810213861u, 3807399819u, 3804589929u, 3801784185u, 3798982575u,
    3796185092u, 3793391725u, 3790602466u, 3787817307u, 3785036237u, 3782259248u,
    3779486330u, 3776717476u, 3773952675u, 3771191920u, 3768435201u, 3765682509u,
    3762933835u, 3760189172u, 3757448509u, 3754711839u, 3751979152u, 3749250440u,
    3746525694u, 3743804905u, 3741088066u, 3738375166u, 3735666199u, 3732961155u,
    3730260025u, 3727562801u, 3724869476u, 3722180039u, 3719494484u, 3716812801u,
    3714134982u, 3711461018u, 3708790902u, 3706124626u, 3703462180u, 3700803557u,
    3698148748u, 3695497745u, 3692850540u, 3690207126u, 3687567492u, 3684931633u,
    3682299539u, 3679671202u, 3677046615u, 3674425769u, 3671808657u, 3669195270u,
    3666585601u, 3663979641u, 3661377382u, 3658778818u, 3656183939u, 3653592739u,
    3651005208u, 3648421341u, 3645841128u, 3643264561u, 3640691634u, 3638122339u,
    3635556667u, 3632994612u, 3630436165u, 3627881319u, 3625330066u, 3622782399u,
    3620238311u, 3617697793u, 3615160838u, 3612627438u, 3610097587u, 3607571277u,
    3605048500u, 3602529248u, 3600013516u, 3597501294u, 3594992576u, 3592487355u,
    3589985623u, 3587487373u, 3584992597u, 3582501289u, 3580013441u, 3577529045u,
    3575048096u, 3572570585u, 3570096506u, 3567625851u, 3565158613u, 3562694785u,
    3560234361u, 3557777332u, 3555323693u, 3552873435u, 3550426553u, 3547983038u,
    3545542885u, 3543106086u, 3540672634u, 3538242522u, 3535815744u, 3533392292u,
    3530972161u, 3528555342u, 3526141829u, 3523731616u, 3521324696u, 3518921061u,
    3516520706u, 3514123623u, 3511729805u, 3509339247u, 3506951942u, 3504567882u,
    3502187061u, 3499809473u, 3497435112u, 3495063969u, 3492696040u, 3490331316u,
    3487969793u, 3485611463u, 3483256321u, 3480904358u, 3478555570u, 3476209949u,
    3473867489u, 3471528185u, 3469192029u, 3466859014u, 3464529136u, 3462202387u,
    3459878761u, 3457558252u, 3455240854u, 3452926560u, 3450615364u, 3448307260u,
    3446002242u, 3443700304u, 3441401438u, 3439105640u, 3436812903u, 3434523221u,
    3432236588u, 3429952997u, 3427672443u, 3425394920u, 3423120421u, 3420848941u,
    3418580474u, 3416315013u, 3414052553u, 3411793087u, 3409536610u, 3407283116u,
    3405032599u, 3402785052u, 3400540471u, 3398298849u, 3396060181u, 3393824460u,
    3391591681u, 3389361837u, 3387134924u, 3384910935u, 3382689865u, 3380471708u,
    3378256458u, 3376044109u, 3373834656u, 3371628093u, 3369424415u, 3367223615u,
    3365025688u, 3362830629u, 3360638432u, 3358449091u, 3356262601u, 3354078955u,
    3351898150u, 3349720178u, 3347545035u, 3345372715u, 3343203213u, 3341036523u,
    3338872639u, 3336711556u, 3334553269u, 3332397773u, 3330245061u, 3328095129u,
    3325947971u, 3323803581u, 3321661955u, 3319523087u, 3317386972u, 3315253604u,
    3313122978u, 3310995090u, 3308869932u, 3306747501u, 3304627791u, 3302510797u,
    3300396514u, 3298284936u, 3296176058u, 3294069875u, 3291966382u, 3289865574u,
    3287767445u, 3285671991u, 3283579207u, 3281489086u, 3279401625u, 3277316818u,
    3275234660u, 3273155146u, 3271078271u, 3269004029u, 3266932417u, 3264863429u,
    3262797060u, 3260733305u, 3258672158u, 3256613616u, 3254557673u, 3252504325u,
    3250453565u, 3248405390u, 3246359795u, 3244316774u, 3242276324u, 3240238438u,
    3238203112u, 3236170342u, 3234140122u, 3232112448u, 3230087315u, 3228064718u,
    3226044652u, 3224027113u, 3222012097u, 3219999597u, 3217989610u, 3215982130u,
    3213977154u, 3211974676u, 3209974691u, 3207977196u, 3205982186u, 3203989655u,
    3201999599u, 3200012014u, 3198026895u, 3196044237u, 3194064036u, 3192086288u,
    3190110987u, 3188138129u, 3186167710u, 3184199725u, 3182234169u, 3180271039u,
    3178310330u, 3176352036u, 3174396154u, 3172442680u, 3170491608u, 3168542935u,
    3166596655u, 3164652765u, 3162711260u, 3160772136u, 3158835389u,
};
_Static_assert(sizeof VBAT_RECIPROCAL / sizeof VBAT_RECIPROCAL[0] == 293u,
               "the table covers WLJ_VREFINT_RAW_MIN..WLJ_VREFINT_RAW_MAX");
_Static_assert(WLJ_VBAT_ADC_DIVIDER == 4u && WLJ_VREFINT_CAL_VDDA_MV == 3000u
                   && WLJ_ADC_FULL_SCALE == 4095u,
               "VBAT_RECIPROCAL is computed for these constants: regenerate it");

uint32_t wlj_vbat_reciprocal(uint16_t vrefint_raw)
{
    if (vrefint_raw < WLJ_VREFINT_RAW_MIN || vrefint_raw > WLJ_VREFINT_RAW_MAX) {
        return 0u;
    }
    return VBAT_RECIPROCAL[vrefint_raw - WLJ_VREFINT_RAW_MIN];
}

/* vbat_reading: no reading (-1) for a calibration word outside its band, a pair implying a
 * VDDA outside [VDDA_MIN_MV, VDDA_MAX_MV] (which also refuses vrefint_raw 0), or a figure above
 * VBAT_MAX_MV. The products fit uint32: 3000 * 1687 and 3600 * 65535 are both under 2^28. The
 * band puts vrefint_raw inside the table (WLJ_VREFINT_RAW_MIN, MAX are the band's ends over every
 * cal word in its band); the table's own range check stays, so no input reads past it. */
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
    uint32_t t = wlj_vbat_reciprocal(vrefint_raw);
    if (t == 0u || vbat_raw > WLJ_ADC_FULL_SCALE) {
        return -1;
    }
    uint32_t y = WLJ_VBAT_RECIP_SCALE * (uint32_t)cal * (uint32_t)vbat_raw;
    uint32_t mv = wlj_mul_hi(y, t) >> (WLJ_VBAT_RECIP_SHIFT - 32u);
    return mv > WLJ_VBAT_MAX_MV ? -1 : (int32_t)mv;
}

uint32_t wlj_elapsed_ms(uint32_t now_ms, uint32_t since_ms)
{
    return (now_ms - since_ms) & WLJ_MS_CLOCK_MASK;
}
