/* firmware/core/wlj_arm.c -- the preset, the reasons ARM is withheld, and the line's `why`.
 * Mirrors wl_xreward/supervisor.py. */
#include "wlj_core.h"

size_t wlj_sizeof_arm_inputs(void) { return sizeof(wlj_arm_inputs_t); }

/* steps / 200 for a 16-bit word, without a divide (ruling F-R24): floor(floor(steps / 8) / 25),
 * and for x < 2^13, floor(x / 25) = (x * 5243) >> 17 (5243 = ceil(2^17 / 25), error 3, and
 * x * 3 < 2^17). tests/test_c_core_pure.py checks all 65 536 words. */
_Static_assert(WLJ_STEPS_PER_REVOLUTION == 200u, "revs_of_steps divides by 8 x 25: re-derive it");
static uint32_t revs_of_steps(uint16_t steps) { return (((uint32_t)steps >> 3) * 5243u) >> 17; }

bool wlj_preset_is_legal(uint16_t steps)
{
    uint32_t revs = revs_of_steps(steps);
    if (steps != revs * WLJ_STEPS_PER_REVOLUTION) {
        return false;
    }
    return revs >= WLJ_MIN_REVOLUTIONS && revs <= WLJ_MAX_REVOLUTIONS;
}

/* Every input that withholds ARM, as REASON_* bits; 0 means nothing does. Air is a reason only
 * without the bypass link; a closed gate is GATE or STALL, never both. Never REASON_ANNOUNCING, which is the arming sequence's. */
uint16_t wlj_withheld_by(const wlj_arm_inputs_t *i)
{
    uint32_t why = 0u;
    if (i->abd_out_high && !i->air_sensor_bypassed) {
        why |= WLJ_REASON_AIR;
    }
    if (!i->reservoir_above_float) {
        why |= WLJ_REASON_FLOAT;
    }
    if (!i->battery_ok) {
        why |= WLJ_REASON_BATTERY;
    }
    if (!wlj_preset_is_legal(i->dip_preset_steps)) {
        why |= WLJ_REASON_PRESET;
    }
    if (!i->gate_open) {
        why |= i->gate_silent ? WLJ_REASON_STALL : WLJ_REASON_GATE;
    }
    if (!i->doses_within_limit) {
        why |= WLJ_REASON_LIMIT;
    }
    if (!i->press_within_limit) {
        why |= WLJ_REASON_PRIME;
    }
    return (uint16_t)why;
}

bool wlj_should_arm(const wlj_arm_inputs_t *i) { return wlj_withheld_by(i) == 0u; }

/* 0 while armed. Otherwise withheld_by, with REASON_ANNOUNCING while a frame plays, while an arm
 * is pending, or while nothing withholds ARM (the one tick on which the box is disarmed only
 * because it has yet to announce). So a disarmed line always says why. */
uint16_t wlj_report_why(const wlj_arm_inputs_t *i, bool frame_playing, bool pending_arm,
                        bool armed)
{
    if (armed) {
        return 0u;
    }
    uint32_t why = wlj_withheld_by(i);
    if (frame_playing || pending_arm || why == 0u) {
        why |= WLJ_REASON_ANNOUNCING;
    }
    return (uint16_t)why;
}

/* What the box says about itself: revolutions from the DIP word, the air sensor fitted unless
 * the bypass link is set (spec 6.4), and the float flag as given. */
bool wlj_announced_config(const wlj_arm_inputs_t *i, bool float_switch_fitted,
                          wlj_config_t *out)
{
    if (!wlj_preset_is_legal(i->dip_preset_steps)) {
        return false;
    }
    out->revs = (uint8_t)revs_of_steps(i->dip_preset_steps);
    out->air_fitted = !i->air_sensor_bypassed;
    out->float_fitted = float_switch_fitted;
    return true;
}
