/* firmware/core/wlj_monitors.c -- the overflow monitor, the revolution counter, the battery
 * monitor (plan 2026-11-07 Task 12), the dose limit, the gate's closure and the
 * limit on PRIME and PURGE (Step 9u). Mirrors wl_xreward/supervisor.py's OverflowMonitor,
 * RevolutionMonitor and BatteryMonitor and their *_step functions, which are the specification.
 * Neither counter reads anything the arming reads; the arming reads only the battery's `ok`,
 * the two limits and the closure's name.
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

/* ---- the limit on doses (Step 9u, ruling R-L113) ----------------------------------------- */

size_t wlj_sizeof_limit(void) { return sizeof(wlj_limit_t); }

size_t wlj_sizeof_closure(void) { return sizeof(wlj_closure_t); }

size_t wlj_sizeof_limit_in(void) { return sizeof(wlj_limit_in_t); }

void wlj_limit_at_power_up(wlj_limit_t *d, bool latched)
{
    d->req_last = 0u;
    d->credit = 0u;
    d->left = 0u;
    d->between = true;
    d->has_last_req = false;
    d->last_req_ms = 0u;
    d->single = false;
    d->req_quiet = false;
    d->has_due = false;
    d->due_ms = 0u;
    d->stray = 0u;
    d->was_open = false;
    d->latched = latched;
}

/* Disarmed or the gate closed: the hardware queue is held empty, so nothing is owed but a request in
 * the last ~76 us, on its way as ARM rises. Steps with the gate open for two ticks and more are a fault. */
static void limit_disarmed(wlj_limit_t *d, const wlj_limit_in_t *in, bool any_new, uint32_t now_ms)
{
    uint32_t stray = 0u;
    if (in->gate_open && d->was_open) {
        if (in->new_steps != 0u) {
            stray = (uint32_t)d->stray + 1u;
        } else if (d->stray != 0u && wlj_elapsed_ms(now_ms, in->last_step_ms) < WLJ_DOSE_GAP_MS) {
            stray = d->stray;
        } else {
            stray = 0u;
        }
    }
    if (stray >= WLJ_STRAY_STEP_TICKS) {
        stray = WLJ_STRAY_STEP_TICKS;
        d->latched = true;
    }
    d->stray = (uint8_t)stray;
    d->was_open = in->gate_open;
    d->credit = any_new ? 1u : 0u;
    d->left = 0u;
    d->between = true;
    d->single = false;
    d->req_quiet = false;
    d->has_due = false;
    d->due_ms = 0u;
}

/* This tick has new steps. A tick so late that it covered a gap only marks the gap; and no late tick
 * latches: it may hide a button's whole press, so the next step does. */
static void limit_steps(wlj_limit_t *d, const wlj_limit_in_t *in)
{
    d->has_due = false; /* STEP and its tap are alive */
    d->due_ms = 0u;
    bool late = in->gap_ms >= WLJ_DOSE_LATE_GAP_MS;
    if (2u * in->gap_ms >= 3u * in->new_steps + 2u * WLJ_DOSE_LATE_GAP_MS
        || (d->between && late && d->credit == 0u)) {
        d->between = true;
        return;
    }
    if (d->between) { /* a dose starts */
        if (d->credit == 0u) {
            d->latched = true;
        } else {
            d->credit--;
        }
        d->left = (uint16_t)(in->dose_steps + WLJ_DOSE_STEPS_SLACK);
        d->between = false;
    }
    if (in->new_steps > d->left) { /* longer than a dose, whatever the credit */
        d->latched = d->latched || !late;
        d->left = 0u;
    } else {
        d->left = (uint16_t)(d->left - in->new_steps);
    }
}

/* The times here are differences of uint32_t, which is all wlj_elapsed_ms is: calls the pass's budget has
 * no room for.
 * No new step on this tick: a gap, a credit nobody will use, or a request with no dose. */
static void limit_quiet(wlj_limit_t *d, const wlj_limit_in_t *in, uint32_t new_requests,
                        uint32_t now_ms)
{
    uint32_t quiet = in->has_last_step ? now_ms - in->last_step_ms : WLJ_U32_MAX;
    if (quiet >= WLJ_DOSE_GAP_MS) {
        d->between = true;
    }
    if (quiet >= WLJ_DOSE_IDLE_MS
        && (!d->has_last_req || now_ms - d->last_req_ms >= WLJ_DOSE_IDLE_MS)) {
        d->credit = 0u;
    }
    if (!d->has_due) {
        if (d->single && new_requests == 0u) {
            d->has_due = true;
            d->due_ms = now_ms;
        }
    } else if (new_requests > 1u) {
        d->due_ms = now_ms; /* edges this close can hold a start off (BUSY) */
    } else if (now_ms - d->due_ms >= WLJ_DOSE_IDLE_MS) {
        d->latched = true;
    } else {
        /* still within the time a start takes */
    }
}

/* dose_limit_step: the rule, and when it stops a healthy box (R1), are in supervisor.py's docstring. */
void wlj_limit_step(wlj_limit_t *d, const wlj_limit_in_t *in, uint32_t now_ms)
{
    uint32_t new_requests = ((uint32_t)in->request_count - d->req_last) & WLJ_STEP_COUNT_MASK;
    d->req_last = in->request_count;
    if (new_requests != 0u) {
        d->has_last_req = true;
        d->last_req_ms = now_ms;
    }
    if (!(in->arm_sw && in->gate_open)) {
        limit_disarmed(d, in, new_requests != 0u, now_ms);
        return;
    }
    uint32_t credit = d->credit + new_requests;
    d->credit = (uint8_t)(credit > WLJ_DOSE_CREDIT_MAX ? WLJ_DOSE_CREDIT_MAX : credit);
    if (in->new_steps != 0u) {
        limit_steps(d, in);
    } else {
        limit_quiet(d, in, new_requests, now_ms);
    }
    d->single = d->req_quiet && new_requests == 1u;
    d->req_quiet = new_requests == 0u;
    d->stray = 0u;
    d->was_open = false;
}

/* ---- the gate's closure: a stall, or a button (Step 9u, ruling R-L106) -------------------- */

void wlj_closure_at_power_up(wlj_closure_t *g)
{
    g->closed = false;
    g->since_ms = 0u;
    g->second_next = false;
    g->moved = false;
    g->open_ticks = 0u;
}

/* gate_closure_step: a single edge on the closure's second tick is a jam's own last step, which landed
 * between the STEP read and the gate read. */
void wlj_closure_step(wlj_closure_t *g, bool gate_open, uint32_t new_steps, uint32_t now_ms)
{
    if (!g->closed) {
        if (!gate_open) {
            g->closed = true;
            g->since_ms = now_ms;
            g->second_next = true;
            g->moved = false;
            g->open_ticks = 0u;
        }
        return;
    }
    uint32_t open_ticks = gate_open ? (uint32_t)g->open_ticks + 1u : 0u;
    if (open_ticks >= WLJ_GATE_OPEN_TICKS) {
        wlj_closure_at_power_up(g);
        return;
    }
    g->open_ticks = (uint8_t)open_ticks;
    g->moved = g->moved || new_steps > (g->second_next ? 1u : 0u);
    g->second_next = false;
}

bool wlj_gate_silent_at(const wlj_closure_t *g, uint32_t now_ms)
{
    return g->closed && !g->moved && wlj_elapsed_ms(now_ms, g->since_ms) >= WLJ_GATE_SILENT_MS;
}

/* ---- the limit on PRIME and PURGE (Step 9u) ---------------------------------------------- */

size_t wlj_sizeof_press(void) { return sizeof(wlj_press_t); }

void wlj_press_at_power_up(wlj_press_t *p, uint32_t now_ms, uint32_t steps, bool over)
{
    p->steps = steps;
    p->last_ms = now_ms;
    p->over = over;
}

/* press_limit_step: what it sees and how letting go is seen are in supervisor.py's docstring. */
void wlj_press_step(wlj_press_t *p, bool gate_open, uint32_t new_steps, uint32_t now_ms)
{
    if (new_steps != 0u) {
        uint32_t steps = p->steps;
        if (!gate_open) {
            steps += new_steps; /* under 2^17 + 2^16 */
            if (steps > WLJ_PRESS_LIMIT_STEPS) {
                steps = WLJ_PRESS_LIMIT_STEPS;
            }
            p->steps = steps;
        }
        p->last_ms = now_ms;
        if (steps == WLJ_PRESS_LIMIT_STEPS) {
            p->over = true;
        }
    } else if (now_ms - p->last_ms >= WLJ_PRESS_LET_GO_MS) {
        p->steps = 0u;
        p->over = false;
    }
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
