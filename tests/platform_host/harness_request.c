/* tests/platform_host/harness_request.c -- firmware/platform/g030/request.c against a model of TIM1's
 * external clock mode 1 on TI1FP1 and of PA8, for tests/test_firmware_platform.py (Step 9u).
 *
 *   harness_request <REQUEST_TAP level during start-up: 0|1> <rising edges after start-up>
 *
 * As harness_step.c: TI1 is the tap's level while PA8 is in AF2, else 0. The counter takes a 0 -> 1 of
 * TI1 only with every field of RM0454 Rev 6 Sec.15.3.5's procedure as it must be: CCMR1's CC1S 01 with
 * no filter, CCER's CC1P and CC1NP 0, SMCR's TS 00101 and SMS 0111 and not ECE, and CEN. A change of TS
 * while SMS is not 0 is a fault. Lines out: PULL (PA8's pull-down), AF, MODE1, UG, CEN as each takes,
 * then CNT <wlj_request_count after the edges> FAULTS <n>.
 */
#include <stdio.h>
#include <stdlib.h>

#include "safe.h"
#include "stm32g0xx.h"

static GPIO_TypeDef porta;
static TIM_TypeDef t1;
static RCC_TypeDef rcc;
static int level_in, ti1, pull, af, mode1, cen;
static uint32_t cnt, ts_was;
static unsigned long faults;

static int took(int now, int was, const char *name)
{
    if (now && !was) {
        printf("%s\n", name);
    }
    return now;
}

static void flush(void)
{
    pull = took(((porta.PUPDR >> 16) & 3u) == 2u, pull, "PULL");
    af = took(((porta.MODER >> 16) & 3u) == 2u && (porta.AFR[1] & 0xFu) == 2u, af, "AF");
    uint32_t ts = t1.SMCR & TIM_SMCR_TS, sms = t1.SMCR & TIM_SMCR_SMS;
    if (ts != ts_was && sms != 0u) {
        faults++;
    }
    ts_was = ts;
    mode1 = took((t1.CCMR1 & 0xFFu) == 0x01u && (t1.CCER & 0xAu) == 0u && ts == 0x50u &&
                     sms == 0x7u && !(t1.SMCR & TIM_SMCR_ECE) && t1.PSC == 0u,
                 mode1, "MODE1");
    if (t1.EGR & TIM_EGR_UG) {
        printf("UG\n");
        cnt = 0u;
        t1.EGR = 0u;
    }
    cen = took((t1.CR1 & TIM_CR1_CEN) != 0u, cen, "CEN");
    if (cen && !(rcc.APBENR2 & RCC_APBENR2_TIM1EN)) {
        faults++;
    }
    int now = af ? level_in : 0;
    if (now && !ti1 && mode1 && cen) {
        cnt = (cnt + 1u) & (t1.ARR & 0xFFFFu);
    }
    ti1 = now;
    t1.CNT = cnt;
}

GPIO_TypeDef *mock_gpio(int p)
{
    if (p != 0) {
        faults++;
    }
    flush();
    return &porta;
}
TIM_TypeDef *mock_other_timer(void) { flush(); return &t1; }
RCC_TypeDef *mock_rcc(void) { return &rcc; }

int main(int argc, char **argv)
{
    if (argc != 3) {
        return 2;
    }
    porta.MODER = 0xEBFFFFFFu; /* reset (RM0454 Sec.6.4.1) */
    porta.PUPDR = 0x24000000u;
    level_in = atoi(argv[1]);
    wlj_request_init();
    flush();
    /* then wlj_pins_init, which writes PA8's pull, AF2 and mode as pins.h has them */
    porta.PUPDR = (porta.PUPDR & ~(3u << 16)) | (2u << 16);
    porta.AFR[1] = (porta.AFR[1] & ~0xFu) | 2u;
    porta.MODER = (porta.MODER & ~(3u << 16)) | (2u << 16);
    flush();
    for (long k = atol(argv[2]); k > 0; k--) {
        level_in = 0;
        flush();
        level_in = 1;
        flush();
    }
    printf("CNT %u FAULTS %lu\n", (unsigned)wlj_request_count(), faults);
    return 0;
}
