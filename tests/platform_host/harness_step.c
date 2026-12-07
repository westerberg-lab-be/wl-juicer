/* tests/platform_host/harness_step.c -- firmware/platform/g030/step.c against a model of TIM3's
 * external clock mode 2 and of PD2, for tests/test_firmware_platform.py (plan 2026-11-07 Task 14;
 * Task 14 review 1, M-3).
 *
 *   harness_step <STEP_TAP level during start-up: 0|1> <rising edges after start-up>
 *
 * PD2's input as TIM3_ETR sees it: STEP_TAP's level while PD2 is in AF1, else 0 (an analog pin's
 * Schmitt trigger is off and reads 0, RM0454 Rev 5 Sec.6.3.12; an input or output pin is not
 * routed to ETR). Each access to GPIOD or TIM3 first applies what was written since the last one
 * and samples ETR: a 0 -> 1 with SMCR.ECE and CR1.CEN set counts one, as do the later edges; UG
 * zeroes CNT. After wlj_step_init the harness writes PD2's AF and mode as wlj_pins_init does
 * (io.c, called next by main.c). Lines out, in order: PD2_AF (PD2 became AF1), ECE, UG, CEN
 * (each when it took), then CNT <wlj_step_count after the edges> OTHER <accesses to anything
 * else>.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

static GPIO_TypeDef portd;
static TIM_TypeDef t3;
static RCC_TypeDef rcc;
static int step_level, etr, pd2_af, ece, cen;
static uint32_t cnt;
static unsigned long other;

static void flush(void)
{
    int af = ((portd.MODER >> 4) & 3u) == 2u && ((portd.AFR[0] >> 8) & 0xFu) == 1u;
    if (af && !pd2_af) {
        printf("PD2_AF\n");
    }
    pd2_af = af;
    if ((t3.SMCR & TIM_SMCR_ECE) && !ece) {
        printf("ECE\n");
    }
    ece = (t3.SMCR & TIM_SMCR_ECE) != 0u;
    if (t3.EGR & TIM_EGR_UG) {
        printf("UG\n");
        cnt = 0u;
        t3.EGR = 0u;
    }
    if ((t3.CR1 & TIM_CR1_CEN) && !cen) {
        printf("CEN\n");
    }
    cen = (t3.CR1 & TIM_CR1_CEN) != 0u;
    int now = pd2_af ? step_level : 0;
    if (now && !etr && ece && cen) {
        cnt = (cnt + 1u) & 0xFFFFu;
    }
    etr = now;
    t3.CNT = cnt;
}

GPIO_TypeDef *mock_gpio(int p)
{
    if (p != 3) {
        other++;
    }
    flush();
    return &portd;
}
TIM_TypeDef *mock_other_timer(void) { flush(); return &t3; }
RCC_TypeDef *mock_rcc(void) { return &rcc; }

int main(int argc, char **argv)
{
    if (argc != 3) {
        return 2;
    }
    portd.MODER = 0xFFFFFFFFu;            /* reset: every pin analog (RM0454 Sec.6.4.1) */
    step_level = atoi(argv[1]);
    wlj_step_init();
    flush();
    /* then main.c's wlj_pins_init, which writes PD2's AF1 and mode as pins.h has them */
    portd.AFR[0] = (portd.AFR[0] & ~(0xFu << 8)) | (1u << 8);
    portd.MODER = (portd.MODER & ~(3u << 4)) | (2u << 4);
    flush();
    for (int k = atoi(argv[2]); k > 0; k--) {
        step_level = 0;
        flush();
        step_level = 1;
        flush();
    }
    printf("CNT %u OTHER %lu\n", (unsigned)wlj_step_count(), other);
    return 0;
}
