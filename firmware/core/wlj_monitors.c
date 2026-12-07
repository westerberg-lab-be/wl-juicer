/* firmware/core/wlj_monitors.c -- the overflow monitor, the revolution counter and the battery
 * monitor (plan 2026-11-07 Task 12). Mirrors wl_juicer/supervisor.py's OverflowMonitor,
 * RevolutionMonitor and BatteryMonitor and their *_step functions, which are the specification.
 * Neither counter reads anything the arming reads; the arming reads only the battery's `ok`.
 *
 * Every state is stepped in place, field by field: a struct copy is a memcpy call on the
 * Cortex-M0+, and the core calls nothing outside itself. */
#include "wlj_core.h"

size_t wlj_sizeof_overflow(void) { return sizeof(wlj_overflow_t); }

size_t wlj_sizeof_revs(void) { return sizeof(wlj_revs_t); }

size_t wlj_sizeof_battery(void) { return sizeof(wlj_battery_t); }

/* ---- the reward-queue overflow latch ---------------------------------------------------- */

void wlj_overflow_at_power_up(wlj_overflow_t *o)
{
    o->count = 0u;
    o->prev_latched = false;
    o->has_clr_until = false;
    o->clr_until_ms = 0u;
    o->stuck = false;
}

/* Each low-to-high change of the latch counts one overflow (saturating, H-2) and asserts the
 * clear for WLJ_OVERFLOW_CLR_MS from now_ms. The latch read set on the tick the clear ends, and
 * on every tick after while it stays set, is `stuck`: reported, never counted again. */
bool wlj_overflow_step(wlj_overflow_t *o, bool latched, uint32_t now_ms)
{
    uint32_t count = o->count;
    bool has_clr = o->has_clr_until;
    uint32_t clr_until = o->clr_until_ms;
    if (latched && !o->prev_latched) {
        if (count < WLJ_U32_MAX) {
            count++;
        }
        clr_until = (now_ms + WLJ_OVERFLOW_CLR_MS) & WLJ_MS_CLOCK_MASK;
        has_clr = true;
    }
    uint32_t to_go = wlj_elapsed_ms(clr_until, now_ms);
    bool clear = has_clr && to_go > 0u && to_go <= WLJ_OVERFLOW_CLR_MS;
    bool clear_ends_now = has_clr && !clear;
    o->stuck = latched && (o->stuck || clear_ends_now);
    o->count = count;
    o->prev_latched = latched;
    o->has_clr_until = clear;
    o->clr_until_ms = clear ? clr_until : 0u;
    return clear;
}

/* ---- revolutions since the tube change ------------------------------------------------- */

void wlj_revs_at_power_up(wlj_revs_t *r, uint32_t stored_revs)
{
    uint32_t revs = stored_revs > WLJ_REVS_MAX ? WLJ_REVS_MAX : stored_revs; /* H-2 */
    r->steps = revs * WLJ_STEPS_PER_REVOLUTION;
    r->hw_last = 0u;
    r->has_last_step = false;
    r->last_step_ms = 0u;
    r->has_press_since = false;
    r->press_since_ms = 0u;
    r->reset_done = false;
    r->saved_revs = revs;
}

/* steps / 200 without a divide (ruling F-R24): floor(steps / 200) = floor(floor(steps / 8) / 25),
 * and for every uint32 x, floor(x / 25) = floor(x * M / 2^35) with M = ceil(2^35 / 25) =
 * 0x51EB851F, whose error e = 25 M - 2^35 = 7 keeps x * e under 2^35 (the Granlund-Montgomery
 * condition). tests/test_c_core_pure.py checks it besides, at every one of the 2^29 quotients
 * floor(steps / 8). */
_Static_assert(WLJ_STEPS_PER_REVOLUTION == 200u, "wlj_revs divides by 8 x 25: re-derive it");
uint32_t wlj_revs(const wlj_revs_t *r) { return wlj_mul_hi(r->steps >> 3, 0x51EB851Fu) >> 3; }

/* The new steps are the 16-bit timer's modular difference; the count saturates at U32_MAX
 * (H-2). The tube reset fires once per press, on the first tick at least
 * WLJ_TUBE_RESET_HOLD_MS after the press's first pressed tick; a released tick ends the press.
 * A reset sets steps to 0, discarding this tick's new steps with the rest. */
void wlj_revolution_step(wlj_revs_t *r, uint16_t step_count_hw, bool reset_pressed,
                         uint32_t now_ms)
{
    uint32_t delta = ((uint32_t)step_count_hw - r->hw_last) & WLJ_STEP_COUNT_MASK;
    r->steps = (r->steps > WLJ_U32_MAX - delta) ? WLJ_U32_MAX : r->steps + delta;
    if (delta != 0u) {
        r->has_last_step = true;
        r->last_step_ms = now_ms;
    }
    r->hw_last = step_count_hw;
    if (!reset_pressed) {
        r->has_press_since = false;
        r->press_since_ms = 0u;
        r->reset_done = false;
        return;
    }
    if (!r->has_press_since) {
        r->has_press_since = true;
        r->press_since_ms = now_ms;
    }
    if (!r->reset_done && wlj_elapsed_ms(now_ms, r->press_since_ms) >= WLJ_TUBE_RESET_HOLD_MS) {
        r->steps = 0u;
        r->reset_done = true;
    }
}

/* Every WLJ_REVS_PERSIST_EVERY revolutions past the last persist, and after a tube reset (the
 * only thing that lowers the count). */
bool wlj_persist_due(const wlj_revs_t *r)
{
    uint32_t revs = wlj_revs(r);
    if (revs < r->saved_revs) {
        return true;
    }
    return revs - r->saved_revs >= WLJ_REVS_PERSIST_EVERY;
}

/* Rested: no STEP edge seen on this tick or within WLJ_VBAT_REST_MS; or none since power-up. */
bool wlj_rested_at(const wlj_revs_t *r, uint32_t now_ms)
{
    return !r->has_last_step || wlj_elapsed_ms(now_ms, r->last_step_ms) >= WLJ_VBAT_REST_MS;
}

/* ---- the battery ------------------------------------------------------------------------ */

/* sum / n, floored, by long division over the quotient's 14 bits (Task 13 review 1, I-2: the
 * three windows close on one tick, and libgcc's divide bounds at about 240 cycles each). Exact
 * whenever the quotient is under 2^14: every sample is at most WLJ_VBAT_MAX_MV (9000 < 2^14),
 * so their floored mean is too; n is at least WLJ_VBAT_MIN_SAMPLES and, a window holding under
 * WLJ_VBAT_WINDOW_MS samples, n << 13 fits a uint32. tests/test_c_core_tick.py holds every
 * figure to the Python's floor division on every vector. */
_Static_assert(WLJ_VBAT_MAX_MV < (1u << 14) && WLJ_VBAT_WINDOW_MS < (1u << 18),
               "floored_mean's 14 quotient bits, and n << 13 in a uint32");
static uint32_t floored_mean(uint32_t sum, uint32_t n)
{
    uint32_t q = 0u;
    uint32_t part = n << 13;
    for (uint32_t bit = 1u << 13; bit != 0u; bit >>= 1) {
        if (sum >= part) {
            sum -= part;
            q |= bit;
        }
        part >>= 1;
    }
    return q;
}

void wlj_battery_at_power_up(wlj_battery_t *b, uint32_t now_ms)
{
    b->filtered_mv = -1;
    b->ok = false;
    b->window_start_ms = now_ms;
    b->window_sum = 0u;
    b->window_n = 0u;
    b->window_bad = 0u;
}

/* First, on the first tick at least WLJ_VBAT_WINDOW_MS after the window's start, the window
 * closes: mostly unread, not OK with no figure; with at least WLJ_VBAT_MIN_SAMPLES rested
 * samples, their floored mean is the figure and `ok` follows the hysteresis; otherwise both are
 * kept. Then a rested tick joins the new window, as a sample, or as a bad tick if vbat_mv is -1
 * (None). The -1 is tested before it is used, and never meets an unsigned threshold. */
void wlj_battery_step(wlj_battery_t *b, int32_t vbat_mv, bool rested, uint32_t now_ms)
{
    if (wlj_elapsed_ms(now_ms, b->window_start_ms) >= WLJ_VBAT_WINDOW_MS) {
        if (b->window_bad > b->window_n) {
            b->filtered_mv = -1;
            b->ok = false;
        } else if (b->window_n >= WLJ_VBAT_MIN_SAMPLES) {
            uint32_t mean = floored_mean(b->window_sum, b->window_n); /* <= WLJ_VBAT_MAX_MV */
            b->filtered_mv = (int32_t)mean;
            b->ok = b->ok ? mean >= WLJ_VBAT_OFF_MV : mean >= WLJ_VBAT_ON_MV;
        }
        b->window_start_ms = now_ms;
        b->window_sum = 0u;
        b->window_n = 0u;
        b->window_bad = 0u;
    }
    if (rested) {
        if (vbat_mv < 0) {
            b->window_bad++;
        } else {
            b->window_sum += (uint32_t)vbat_mv;
            b->window_n++;
        }
    }
}
