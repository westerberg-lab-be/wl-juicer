/* firmware/platform/g030/time.c -- the 1 kHz time base (plan 2026-11-07 Task 13).
 *
 * TIM14, a 16-bit timer with no slave mode and no pin here: TIM3 is reserved for STEP
 * (Task 8: PD2, TIM3_ETR), and TIM14/16/17 cannot count an external clock (hardware/
 * part-selection.md Sec.10.3). Its clock is PCLK, 16 MHz with APB undivided (clock.c); a
 * prescaler of 32 makes CNT count 2 us steps, free-running 0..0xFFFF, wrapping every
 * 131.072 ms.
 *
 * The counter is hardware, so a flash stall (a page erase holds the CPU for up to 40 ms,
 * DS12991 Rev 6 Table 41) cannot slow the clock: the time the stalled code loses is still
 * counted. There is no interrupt. Each call adds the 16-bit difference since the last call to
 * a sub-millisecond remainder and carries whole milliseconds into a 32-bit count. That is
 * exact as long as calls are less than 131 ms apart: the main loop calls it every pass, and the
 * IWDG resets any pass longer than its timeout (under 76 ms, iwdg.c). Only the main loop calls
 * it (and, before the loop, iwdg.c), so it needs no lock.
 *
 * The 2 us steps are for one purpose: main.c writes the outputs at a fixed phase of each
 * millisecond (wlj_wait_for_phase), so that CFG_PULSE's edges do not inherit the varying length
 * of the read and the tick (clock.c, budget 2).
 *
 * The clock starts at 0 at every reset and wraps at 2^32 ms (49.7 days); the core reads it
 * modulo 2^32 (wlj_elapsed_ms).
 */
#include "safe.h"

#include "stm32g0xx.h"

#define WLJ_TIM14_PRESCALER 32u     /* 16 MHz / 32 = 500 kHz: 2 us a count */
#define WLJ_COUNTS_PER_MS 500u
#define WLJ_US_PER_COUNT 2u

static uint16_t last_cnt;
static uint32_t sub_counts; /* 0..WLJ_COUNTS_PER_MS - 1: the counts into the current ms */
static uint32_t now_ms;

static void advance(void)
{
    uint16_t cnt = (uint16_t)TIM14->CNT;
    sub_counts += (uint16_t)(cnt - last_cnt);
    last_cnt = cnt;
    while (sub_counts >= WLJ_COUNTS_PER_MS) {
        sub_counts -= WLJ_COUNTS_PER_MS;
        ++now_ms;
    }
}

void wlj_time_init(void)
{
    RCC->APBENR2 |= RCC_APBENR2_TIM14EN;
    (void)RCC->APBENR2;
    TIM14->CR1 = 0u;
    TIM14->PSC = WLJ_TIM14_PRESCALER - 1u;
    TIM14->ARR = 0xFFFFu;
    TIM14->EGR = TIM_EGR_UG; /* load PSC now, not at the first overflow; CNT = 0 */
    TIM14->SR = 0u;
    TIM14->CR1 = TIM_CR1_CEN;
    last_cnt = (uint16_t)TIM14->CNT;
    sub_counts = 0u;
    now_ms = 0u;
}

uint32_t wlj_now_ms(void)
{
    advance();
    return now_ms;
}

/* Each poll runs with interrupts masked, and the one that ends the wait returns with them still
 * masked (Task 13 review 1, M-3): main.c writes the outputs and only then unmasks them, so an
 * interrupt can neither delay the edge after the poll that saw the phase nor go uncounted in
 * wlj_pass_stats.late_writes. No interrupt is enabled today (fault.c); this keeps it so when
 * one is. */
/* The microseconds from the start of tick_ms's millisecond to now, by TIM14's counts (2 us a
 * step), and the largest such figure in *max (Task 14 review 1, I-1: main.c's debug-build
 * max_ready_us and max_tail_end_us, read over SWD on the bench). It reads the counter and changes
 * nothing: the counts since the last advance() are added, not carried, so it neither moves
 * wlj_now_ms nor loops, and is exact while the last advance() is under 131 ms old (it is: the
 * pass's own wlj_now_ms and phase poll). Past the millisecond it keeps counting, so a pass that
 * overran shows as more than 1000. */
uint32_t wlj_note_us_into(volatile uint32_t *max, uint32_t tick_ms)
{
    uint16_t cnt = (uint16_t)TIM14->CNT;
    uint32_t counts = sub_counts + (uint16_t)(cnt - last_cnt);
    uint32_t us = (now_ms - tick_ms) * 1000u + counts * WLJ_US_PER_COUNT;
    if (us > *max) {
        *max = us;
    }
    return us;
}

bool wlj_wait_for_phase(uint32_t tick_ms, uint32_t phase_us)
{
    bool early = false;
    for (;;) {
        __disable_irq();
        advance();
        if (now_ms != tick_ms || sub_counts * WLJ_US_PER_COUNT > phase_us) {
            return early && now_ms == tick_ms;
        }
        __enable_irq();
        early = true;
    }
}
