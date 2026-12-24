/* firmware/platform/g030/clock.c -- HSI16, no PLL (plan 2026-11-07 Task 13).
 *
 * SYSCLK = HSISYS = HSI16 / 1 = 16 MHz; AHB and APB undivided, so PCLK and the timers' clock
 * are 16 MHz too. This is the reset state (RM0454 Rev 5 Sec.5.4.1: RCC_CR resets to
 * 0x0000 0500, HSION and HSIRDY set, HSIDIV 000 = /1, PLL off; RCC_CFGR resets to 0, SW =
 * HSISYS, HPRE and PPRE /1), written here explicitly so the image does not depend on it. At
 * 16 MHz in voltage range 1 the flash needs 0 wait states (RM0454 Table 10: <= 24 MHz), which
 * is FLASH_ACR's reset LATENCY, so FLASH_ACR is left alone. The UART (Task 14) gets 115200 baud
 * from BRR = 139: 16 MHz / 139 = 115 108 baud, 0.08 % slow.
 *
 * HSI16 accuracy, DS12991 Rev 6 Table 38 (p.55), "based on characterization results, not
 * tested in production":
 *   fHSI16 at VDD = 3.0 V, TA = 30 C ............. 15.88-16.08 MHz  (-0.75 / +0.50 %)
 *   drift over temperature, TA = 0-85 C .......... -1 / +1 %
 *                           TA = -40-85 C ........ -2 / +1.5 %
 *   drift over VDD, VDD(min)-3.6 V ............... -0.1 / +0.05 %
 * so f is within -1.85 / +1.55 % over 0-85 C and -2.85 / +2.05 % over -40-85 C (the factory
 * trim is kept; HSITRIM is never written).
 *
 * THE OPERATING RANGE THESE BUDGETS HOLD OVER is TA = 0-85 C, VDD 3.0-3.6 V (the 3V3 rail).
 * A lab box sits far inside it; the thermal row in the parent spec's Sec.12 bounds the
 * enclosure interior at 66 C.
 *
 * 1. The lead's margin (tests/test_supervisor_tick.py,
 *    test_the_lead_margin_over_the_largest_t_fault_is_at_least_50_ms; Task 1 review 1, I-2).
 *    A fast HSI16 shortens the 1450 ms lead, timed in ticks. CONFIG_LEAD_MARGIN_MS /
 *    CONFIG_LEAD_MS = 50 / 1450 = 3.45 %, which exceeds the fast error over the whole -40-85 C
 *    range (+2.05 %): the lead lasts at least 1450 / 1.0205 = 1420.9 ms > 1400 ms, the largest
 *    T_fault, with 20.9 ms left for the recorder's resolution (27.9 ms over 0-85 C).
 *
 * 2. The config-pulse tolerance (Task 7 review 1, I-3). The decoder accepts a field gap within
 *    CONFIG_PULSE_TOLERANCE_MS = 2.5 ms of 100 ms (wl_xreward/witness.py). A slow HSI16 (-1.85 %)
 *    stretches a 100 ms gap to 100 / (1 - 0.0185) = 101.885 ms; a fast one (+1.55 %) shrinks it
 *    to 98.474 ms. The stretch binds:
 *        100 ms x 1.885 % + J_edge + r_rec <= 2.5 ms,  so  J_edge + r_rec <= 0.615 ms,
 *    where J_edge is the spread, within one frame, of CFG_PULSE's edge latency after the tick's
 *    millisecond begins, and r_rec is the recorder's timestamp error. An integer-millisecond
 *    recorder can read 101.9 ms only as 101 or 102, which leaves J_edge <= 0.1 ms
 *    (wl_xreward/witness.py). main.c holds J_edge far under that: it writes the outputs at a
 *    fixed phase of each millisecond (WLJ_WRITE_PHASE_US, 750 us), polled on time.c's 2 us
 *    counter, so J_edge is one poll and one count, a few microseconds, on every pass whose read
 *    and tick finish before the phase. A pass that does not is counted
 *    (wlj_pass_stats.late_writes_in_frame); the parent spec's Sec.12 row "CFG_PULSE's edges"
 *    measures J_edge and that count. Writing straight after the tick would have made J_edge
 *    the spread of the read and the tick, and a tick that snapshots a status line is longer
 *    than one that does not (the line itself is formatted after the write, ruling F-R24;
 *    firmware/tools/wcet.py bounds both halves).
 *    Over -40-85 C the clock alone would take 100 / (1 - 0.0285) - 100 = 2.93 ms, past 2.5:
 *    that range is not supported, and a box colder than 0 C reads its announcements as
 *    unreadable (fail safe, and every announcement lost). The tolerance stays under 3 ms, so a field gap at its top
 *    (102.5 ms) stays under the shortest certified dose: 152.6 ms on this board's 675 Hz step
 *    clock, and 103 ms on the 1 kHz design these bounds were set for and still keep.
 * tests/test_firmware_build.py holds both budgets' arithmetic.
 */
#include "safe.h"

#include "stm32g0xx.h"

/* Bounded spins: no time base exists yet. 10 000 polls is about 3 ms at 16 MHz, against a
 * switch that completes within a few HSI16 cycles. */
#define WLJ_CLOCK_SPIN_LIMIT 10000u

static void clock_failed(void)
{
    wlj_safe_outputs();
    NVIC_SystemReset();
}

void wlj_clock_init(void)
{
    uint32_t n;

    RCC->CR |= RCC_CR_HSION;
    for (n = 0u; (RCC->CR & RCC_CR_HSIRDY) == 0u; ++n) {
        if (n >= WLJ_CLOCK_SPIN_LIMIT) {
            clock_failed();
        }
    }
    RCC->CR &= ~RCC_CR_HSIDIV;                 /* HSISYS = HSI16 / 1 */
    RCC->CFGR = 0u;                            /* SW = HSISYS, AHB /1, APB /1, MCO off */
    for (n = 0u; (RCC->CFGR & RCC_CFGR_SWS) != 0u; ++n) {
        if (n >= WLJ_CLOCK_SPIN_LIMIT) {
            clock_failed();
        }
    }
    RCC->CR &= ~RCC_CR_PLLON;                  /* no PLL */
}
