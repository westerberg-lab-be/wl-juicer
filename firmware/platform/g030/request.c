/* firmware/platform/g030/request.c -- the count of requests (Step 9u, ruling R-L113).
 *
 * TIM1 counts REQUEST_TAP_MCU's rising edges in external clock mode 1: PA8 is TIM1_CH1 on AF2
 * (DS12991 Rev 6 Table 13; pins.h), and TI1FP1 is the trigger that clocks the counter (RM0454
 * Rev 6 Sec.15.3.5, "External clock source mode 1", whose procedure this follows: TI1 the pin,
 * TISEL 0 at reset; CC1 an input on TI1, CC1S 01; no filter, IC1F 0000; rising edges, CC1P and
 * CC1NP 0; TS 00101, TI1FP1; SMS 0111; CEN). TIM1 because TIM3 counts STEP (step.c) and
 * TIM14/16/17 have no slave-mode controller.
 *
 * WHY A TIMER AND NOT THE PASS. The shortest request the box takes is far under the 1 ms pass, and
 * a flash erase stalls the CPU for 40 ms. The stall is of the bus the CPU fetches from (RM0454 Rev 6
 * Sec.3.3.6), and the timer's clock is gated by TIM1EN alone (Sec.5.2.12), so the counter goes on
 * through it. The manual does not say that in one sentence: the bench must show it (firmware/README.md).
 *
 * The count starts at 0, runs over all 16 bits and is never written again: the core takes differences
 * (wlj_limit_step). No phantom edge: PA8 has its pull-down and AF2 before the counter runs, as step.c
 * does it, and TS is written before SMS, so the trigger never changes while it clocks the counter.
 */
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_REQUEST_TAP_MCU == WLJ_PORT_A && WLJ_PIN_REQUEST_TAP_MCU == 8 &&
                   WLJ_MODEOF_REQUEST_TAP_MCU == WLJ_MODE_AF && WLJ_AF_REQUEST_TAP_MCU == 2 &&
                   WLJ_PULLOF_REQUEST_TAP_MCU == WLJ_PULL_DOWN,
               "REQUEST_TAP_MCU is PA8, TIM1_CH1 on AF2, pulled down");

#define WLJ_TS_TI1FP1 (TIM_SMCR_TS_2 | TIM_SMCR_TS_0)                /* 00101 */
#define WLJ_SMS_EXT_CLOCK_1 (TIM_SMCR_SMS_2 | TIM_SMCR_SMS_1 | TIM_SMCR_SMS_0) /* 0111 */

void wlj_request_init(void)
{
    const uint32_t two = 2u * WLJ_PIN_REQUEST_TAP_MCU;
    const uint32_t four = 4u * (WLJ_PIN_REQUEST_TAP_MCU - 8u);
    RCC->APBENR2 |= RCC_APBENR2_TIM1EN;
    RCC->IOPENR |= RCC_IOPENR_GPIOAEN;
    (void)RCC->IOPENR;
    TIM1->CR1 = 0u;
    /* PA8 to TIM1_CH1 (AF2) before the counter runs: pull, AFR, then the mode */
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(3u << two)) | ((uint32_t)WLJ_PULL_DOWN << two);
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~(0xFu << four)) |
                    ((uint32_t)WLJ_AF_REQUEST_TAP_MCU << four);
    GPIOA->MODER = (GPIOA->MODER & ~(3u << two)) | ((uint32_t)WLJ_MODE_AF << two);
    TIM1->CCER = 0u;                 /* CC1P, CC1NP 0: rising edges */
    TIM1->CCMR1 = TIM_CCMR1_CC1S_0;  /* IC1 on TI1, no filter, no prescaler */
    TIM1->SMCR = WLJ_TS_TI1FP1;      /* the trigger, while SMS is 0 */
    TIM1->SMCR = WLJ_TS_TI1FP1 | WLJ_SMS_EXT_CLOCK_1;
    TIM1->PSC = 0u;
    TIM1->ARR = 0xFFFFu;
    TIM1->EGR = TIM_EGR_UG;          /* load PSC; CNT = 0 */
    TIM1->SR = 0u;
    TIM1->CR1 = TIM_CR1_CEN;
}

uint16_t wlj_request_count(void)
{
    return (uint16_t)TIM1->CNT;
}
