/* firmware/platform/g030/step.c -- the STEP counter (plan 2026-11-07 Task 14).
 *
 * TIM3 counts STEP_TAP_MCU's rising edges in external clock mode 2: PD2 is TIM3_ETR on AF1
 * (DS12991 Rev 6 Table 16, p.37; pins.h), and TIMx_SMCR.ECE = 1 clocks the counter from ETR
 * (RM0454 Rev 5 Sec.16.3.3, "External clock source mode 2", pp.450-451, whose procedure this
 * follows: TIM3_AF1.ETRSEL 0000, the pin, at its reset value; no filter, ETF 0000; no
 * prescaler, ETPS 00; rising edges, ETP 0; ECE 1; CEN 1). TIM3 is the only timer on this part
 * with a slave-mode controller and an ETR on a free pin (hardware/part-selection.md Sec.10.3).
 * The counter can take ETR at most at a quarter of TIMxCLK, 4 MHz here (Sec.16.3.3), against a
 * step clock of 1 kHz.
 *
 * Task 4 review 1, H-3: the counter starts from CNT = 0, counts up over the whole 16 bits (ARR
 * 0xFFFF, PSC 0), and is never re-zeroed or written again: the core reads its 16-bit count each
 * tick and takes differences (wlj_revolution_step), and wl_juicer/supervisor.py's RawInputs
 * says step_count is 0 at MCU reset. It is started here, before main() connects PD2 to it
 * (wlj_pins_init) and before wlj_init: no edge is counted before CNT = 0, and none is lost
 * between the start and the first tick.
 */
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_STEP_TAP_MCU == WLJ_PORT_D && WLJ_PIN_STEP_TAP_MCU == 2,
               "STEP_TAP_MCU is PD2, TIM3_ETR on AF1");

void wlj_step_init(void)
{
    RCC->APBENR1 |= RCC_APBENR1_TIM3EN;
    (void)RCC->APBENR1;
    TIM3->CR1 = 0u;
    TIM3->SMCR = TIM_SMCR_ECE;       /* ETF 0, ETPS 0, ETP 0 (rising), SMS 000 */
    TIM3->PSC = 0u;
    TIM3->ARR = 0xFFFFu;
    TIM3->EGR = TIM_EGR_UG;          /* load PSC; CNT = 0 */
    TIM3->SR = 0u;
    TIM3->CR1 = TIM_CR1_CEN;
}

uint16_t wlj_step_count(void)
{
    return (uint16_t)TIM3->CNT;
}
