/* tests/platform_host/harness_adc.c -- firmware/platform/g030/adc.c against a model of the ADC
 * and DMA1 channel 1, for tests/test_firmware_platform.py (plan 2026-11-07 Task 14; Task 5
 * review 1, H-1 and re-review 1, N-2).
 *
 *   harness_adc init [stuck]          start-up; `stuck`: ADCAL never clears
 *   harness_adc take <case>           start-up, a completed sequence of 1001/2002/3003/1504
 *                                     (VBAT, PACK_A, PACK_B, VREFINT), then three passes'
 *                                     wlj_adc_take; <case> spoils the first: fresh, ovr, noeos,
 *                                     partial, busy (never completes), eosbusy (all four moved
 *                                     and EOS set, but ADSTART still reads 1: the last cycles of
 *                                     a sequence, Task 14 review 1, M-2). Between takes, any
 *                                     sequence the take before started completes: with
 *                                     1101/2102/3103/1604 after the first, 1201/2202/3203/1704
 *                                     after the second.
 *
 * The model logs, one line each, every event in order: CFGR2/CFGR1/SMPR/CCR/CHSELR <hex> on a
 * write, ADVREGEN, ADCAL, ADEN, ADSTART, ADSTP (ADC_CR bits written as 1), CCRDY_WAIT (ISR read
 * while CCRDY is pending), CAL_READ <address>, DMAMUX0 <n>, CPAR_IS_DR <0|1>, DMA_EN <CNDTR>,
 * now <ms> (each wlj_now_ms). ADCAL clears after 3 accesses, ADRDY and CCRDY rise after 3,
 * unless `stuck`. A sequence "completes" when the harness says so: the four values written at
 * CMAR by the model's DMA, CNDTR 0, EOS and EOC set, ADSTART clear. DMA_EN also says whether the
 * block starts at the buffer the first block did (CMAR_IS_BUF), so a restart is realigned. Each
 * take: TAKE <n>, its events, then vbat_raw <n> pack_a_raw <n> pack_b_raw <n> vrefint_raw <n>.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

static ADC_TypeDef adc;
static ADC_Common_TypeDef common;
static DMA_Channel_TypeDef ch;
static DMAMUX_Channel_TypeDef mux;
static RCC_TypeDef rcc;
static ADC_TypeDef seen;              /* what the code last saw (to find writes) */
static uint32_t seen_ccr, seen_dccr, seen_cndtr, seen_mux;
static uint32_t isr;                  /* the flags */
static int cal_left = -1, rdy_left = -1, ccrdy_left = -1, stuck, adstart;
static uint32_t now_ms;
static uint16_t cal_word = 1655u;
static uint32_t first_cmar;

static void flush(void)
{
    if (adc.CFGR2 != seen.CFGR2) printf("CFGR2 %08X\n", adc.CFGR2);
    if (adc.CFGR1 != seen.CFGR1) printf("CFGR1 %08X\n", adc.CFGR1);
    if (adc.SMPR != seen.SMPR) printf("SMPR %08X\n", adc.SMPR);
    if (common.CCR != seen_ccr) printf("CCR %08X\n", common.CCR);
    if (adc.CHSELR != seen.CHSELR) {
        printf("CHSELR %08X\n", adc.CHSELR);
        isr &= ~ADC_ISR_CCRDY;
        ccrdy_left = 3;
    }
    if (adc.ISR != seen.ISR) {                       /* write 1 to clear */
        isr &= ~adc.ISR;
    }
    if (adc.CR != seen.CR) {
        uint32_t w = adc.CR;
        if (w & ADC_CR_ADVREGEN) printf("ADVREGEN\n");
        if (w & ADC_CR_ADCAL) { printf("ADCAL\n"); cal_left = stuck ? -2 : 3; }
        if (w & ADC_CR_ADEN) { printf("ADEN\n"); rdy_left = 3; }
        if (w & ADC_CR_ADSTART) { printf("ADSTART\n"); adstart = 1; }
        if (w & ADC_CR_ADSTP) { printf("ADSTP\n"); adstart = 0; }
    }
    if (mux.CCR != seen_mux) printf("DMAMUX0 %u\n", mux.CCR);
    if ((ch.CCR & DMA_CCR_EN) && !(seen_dccr & DMA_CCR_EN)) {
        if (first_cmar == 0u) {
            first_cmar = ch.CMAR;
        }
        printf("DMA_EN %u CPAR_IS_DR %d CMAR_IS_BUF %d\n", ch.CNDTR,
               ch.CPAR == (uint32_t)(uintptr_t)&adc.DR, ch.CMAR == first_cmar);
    }
    (void)seen_cndtr;
    /* time passes */
    if (cal_left > 0 && --cal_left == 0) cal_left = -1;
    if (rdy_left > 0 && --rdy_left == 0) isr |= ADC_ISR_ADRDY;
    if (ccrdy_left > 0 && --ccrdy_left == 0) isr |= ADC_ISR_CCRDY;
    adc.CR = ADC_CR_ADVREGEN | (cal_left != -1 ? ADC_CR_ADCAL : 0u) |
             (rdy_left == 0 ? ADC_CR_ADEN : 0u) | (adstart ? ADC_CR_ADSTART : 0u);
    adc.ISR = isr;
    seen = adc;
    seen_ccr = common.CCR;
    seen_dccr = ch.CCR;
    seen_cndtr = ch.CNDTR;
    seen_mux = mux.CCR;
}

ADC_TypeDef *mock_adc(void) { flush(); return &adc; }
ADC_Common_TypeDef *mock_adc_common(void) { flush(); return &common; }
DMA_Channel_TypeDef *mock_dma(int c) { (void)c; flush(); return &ch; }
DMAMUX_Channel_TypeDef *mock_dmamux(int c) { (void)c; flush(); return &mux; }
RCC_TypeDef *mock_rcc(void) { return &rcc; }
GPIO_TypeDef *mock_gpio(int p) { (void)p; printf("GPIO\n"); return NULL; }
USART_TypeDef *mock_usart2(void) { printf("USART\n"); return NULL; }
void mock_disable_irq(void) {}
void mock_enable_irq(void) {}
uint32_t wlj_now_ms(void) { printf("now %u\n", now_ms); return now_ms++; }

const volatile uint16_t *mock_vrefint_cal(unsigned long address)
{
    printf("CAL_READ %08lX\n", address);
    return &cal_word;
}

static void complete(const uint16_t v[4], uint32_t transferred, int still_started)
{
    flush();
    /* CMAR holds the low 32 bits of a host address: the high ones are this image's own */
    uint16_t *dst = (uint16_t *)(((uintptr_t)&adc & ~(uintptr_t)0xFFFFFFFFu) | ch.CMAR);
    for (uint32_t k = 0; k < transferred; k++) {
        dst[k] = v[k];
    }
    ch.CNDTR -= transferred;
    isr |= ADC_ISR_EOC | ADC_ISR_EOS;
    adstart = still_started;
    flush();
}

static void take(int n)
{
    flush();
    printf("TAKE %d\n", n);
    wlj_raw_t r;
    memset(&r, 0xA5, sizeof r);
    wlj_adc_take(&r);
    flush();
    printf("vbat_raw %u pack_a_raw %u pack_b_raw %u vrefint_raw %u\n", r.vbat_raw,
           r.pack_a_raw, r.pack_b_raw, r.vrefint_raw);
}

int main(int argc, char **argv)
{
    if (argc >= 2 && strcmp(argv[1], "init") == 0) {
        stuck = argc == 3 && strcmp(argv[2], "stuck") == 0;
        uint16_t cal = wlj_adc_init();
        printf("CAL %u\n", cal);
        wlj_raw_t r;
        memset(&r, 0xA5, sizeof r);
        wlj_adc_take(&r);
        printf("vbat_raw %u pack_a_raw %u pack_b_raw %u vrefint_raw %u\n", r.vbat_raw,
               r.pack_a_raw, r.pack_b_raw, r.vrefint_raw);
        return 0;
    }
    if (argc == 3 && strcmp(argv[1], "take") == 0) {
        const char *c = argv[2];
        (void)wlj_adc_init();
        static const uint16_t v[4] = {1001u, 2002u, 3003u, 1504u};
        static const uint16_t w[4] = {1101u, 2102u, 3103u, 1604u};
        if (strcmp(c, "busy") == 0) {
            flush();               /* never completes: ADSTART stays set */
        } else {
            complete(v, strcmp(c, "partial") == 0 ? 2u : 4u, strcmp(c, "eosbusy") == 0);
        }
        if (strcmp(c, "ovr") == 0) isr |= ADC_ISR_OVR;
        if (strcmp(c, "noeos") == 0) isr &= ~ADC_ISR_EOS;
        static const uint16_t x[4] = {1201u, 2202u, 3203u, 1704u};
        take(1);
        if (adstart) {
            complete(w, 4u, 0);    /* the sequence take 1 started, if it started one */
        }
        take(2);
        if (adstart) {
            complete(x, 4u, 0);
        }
        take(3);
        return 0;
    }
    return 2;
}
