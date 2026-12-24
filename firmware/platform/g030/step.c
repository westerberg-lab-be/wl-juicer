/* firmware/platform/g030/step.c -- the STEP counter (plan 2026-11-07 Task 14).
 *
 * TIM3 counts STEP_TAP_MCU's rising edges in external clock mode 2: PD2 is TIM3_ETR on AF1
 * (DS12991 Rev 6 Table 16, p.37; pins.h), and TIMx_SMCR.ECE = 1 clocks the counter from ETR
 * (RM0454 Rev 5 Sec.16.3.3, "External clock source mode 2", pp.450-451, whose procedure this
 * follows: TIM3_AF1.ETRSEL 0000, the pin, at its reset value; no filter, ETF 0000; no
 * prescaler, ETPS 00; rising edges, ETP 0; ECE 1; CEN 1). TIM3 is the only timer on this part
 * with a slave-mode controller and an ETR on a free pin (hardware/part-selection.md Sec.10.3).
 * The counter can take ETR at most at a quarter of TIMxCLK, 4 MHz here (Sec.16.3.3), against a
 * step clock of 675 Hz.
 *
 * Task 4 review 1, H-3: the counter starts from CNT = 0, counts up over the whole 16 bits (ARR
 * 0xFFFF, PSC 0), and is never re-zeroed or written again: the core reads its 16-bit count each
 * tick and takes differences (wlj_revolution_step), and wl_xreward/supervisor.py's RawInputs
 * says step_count is 0 at MCU reset. It is started here, before wlj_init, so none is lost
 * between the start and the first tick.
 *
 * NO PHANTOM EDGE (Task 14 review 1, M-3). An analog-mode pin's Schmitt trigger is off and its
 * input reads 0 (RM0454 Rev 5 Sec.6.3.12): were PD2 switched to AF1 after CEN, a STEP_TAP held
 * HIGH would show ETR a 0 -> 1 edge, CNT would be 1 at the first tick against the core's 0, and
 * the core would count a step that never happened (and wait WLJ_VBAT_REST_MS more for rest).
 * So PD2 goes to AF1 here, first, with the counter stopped; then UG zeroes CNT; then CEN. An edge
 * before CEN is lost, as any edge before a reset is; wlj_pins_init later writes PD2's same AF
 * and mode again, which changes nothing at the pin.
 */
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_STEP_TAP_MCU == WLJ_PORT_D && WLJ_PIN_STEP_TAP_MCU == 2 &&
                   WLJ_MODEOF_STEP_TAP_MCU == WLJ_MODE_AF && WLJ_AF_STEP_TAP_MCU == 1,
               "STEP_TAP_MCU is PD2, TIM3_ETR on AF1");

void wlj_step_init(void)
{
    RCC->APBENR1 |= RCC_APBENR1_TIM3EN;
    RCC->IOPENR |= RCC_IOPENR_GPIODEN;
    (void)RCC->IOPENR;
    TIM3->CR1 = 0u;
    /* PD2 to TIM3_ETR (AF1) before the counter runs: AFR first, then the mode */
    GPIOD->AFR[0] = (GPIOD->AFR[0] & ~(0xFu << (4u * WLJ_PIN_STEP_TAP_MCU))) |
                    ((uint32_t)WLJ_AF_STEP_TAP_MCU << (4u * WLJ_PIN_STEP_TAP_MCU));
    GPIOD->MODER = (GPIOD->MODER & ~(3u << (2u * WLJ_PIN_STEP_TAP_MCU))) |
                   ((uint32_t)WLJ_MODE_AF << (2u * WLJ_PIN_STEP_TAP_MCU));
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
