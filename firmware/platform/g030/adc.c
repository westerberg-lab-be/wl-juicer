/* firmware/platform/g030/adc.c -- VBAT, the two packs and VREFINT (plan 2026-11-07 Task 14;
 * Step 9e; Task 5 review 1, H-1 and re-review 1, N-2; ruling F-R25, lever (a)).
 *
 * ONE SEQUENCE A PASS, FOUR CONVERSIONS, BY DMA, ONE PASS OLD. The ADC converts ADC_IN0
 * (VBAT_ADC, PA0), ADC_IN1 (PACK_A_ADC, PA1), ADC_IN7 (PACK_B_ADC, PA7) and VIN13 (VREFINT;
 * RM0454 Rev 5 Sec.14.3.8, "The internal voltage reference VREFINT is connected to channel ADC
 * VIN[13]"), in that order: the sequencer not fully configurable (CHSELRMOD 0), scanning upward
 * (SCANDIR 0) by channel number (Sec.14.3.8). All four are ratiometric to the one VDDA (VREF+ is
 * tied to +3V3, pad 5), so the core's figures cancel the rail's error. DMA1 channel 1 moves each
 * result from ADC_DR into adc_buf in one-shot mode (DMACFG 0, Sec.14.5.5): four transfers, then
 * the ADC stops requesting.
 *   The read (wlj_adc_take, called by wlj_read_raw) does no conversion and waits on none: it
 * takes the four results of the sequence the previous pass started, and starts the next. So
 * the readings the core sees are one pass old, about 1 ms. Nothing in the core depends on a
 * millisecond of battery: the battery figure is a 1 s windowed mean of rested readings
 * (wlj_battery_step), and the packs are reported, never decided on. The ruling's text has the
 * tail start the sequence; it is started at the end of the read instead (ruling F-R26 (1)), so
 * it converts during the policy half, after the DIP's edges (the read's first ~72 us), and
 * finishes about 50 us later, long before the next read, however long the tail runs; its four
 * DMA transfers and start_sequence's writes fall on the side with more slack. The UART is NOT
 * quiet then (Task 14 review 1, M-1): the tail hands the DMA up to WLJ_REPORT_CHUNK bytes at
 * about 760-870 us, about 434 us on the wire, so TX is still toggling 190-300 us into the
 * next millisecond, over the conversions. PA2 (pad 13) sits between PA1 (PACK_A_ADC, pad 12)
 * and PA3; whether its edges couple into a reading is a bench question, so main-plan Task 16's
 * ADC row reads with status lines streaming.
 *
 * FRESH OR ZERO (Task 5 review 1, H-1; re-review 1, N-2). A sequence counts only if all four
 * conversions completed and reached adc_buf: EOS set, OVR clear (Sec.14.5.2: with OVRMOD 0 an
 * overrun keeps the old data and, Sec.14.5.5, stops the DMA requests), and the DMA's count at 0.
 * Otherwise every figure passed is 0: vrefint_raw 0 is no reading in the core, so no battery
 * figure and never battery_ok, and a pack of 0 reads as no pack. (A real absent pack is not 0:
 * up to about 1.55 V at 66 C of LTC4414/FET leakage; the reader's threshold is 3.00 V, Step 9m
 * fix round 1, ruling R-L76. Nothing here compares against it.) A sequence still running at the read is
 * stopped (ADSTP, Sec.14.3.14) and restarted on the next pass. Every take clears EOS (and EOC,
 * OVR, EOSMP) right after reading ISR (Task 14 review 1, M-2), so a sequence is passed at most
 * once: without it, a take that saw EOS and CNDTR 0 while ADSTART still read 1 (the last few
 * cycles of a sequence) would stop instead of restarting, and the next take would see the same
 * EOS and pass the same buffer again, 2 ms old.
 *
 * THE FORMAT (Task 11 review 1, M-4): 12 bits, right-aligned (CFGR1 RES 00, ALIGN 0), the
 * oversampler off (CFGR2 OVSE 0), all reset values, and this file writes none of them but to 0.
 * The core's battery figure assumes 0..4095; any other format would read None for ever, and the
 * box would never arm (safe, and silent).
 *
 * CLOCK AND SAMPLING. PCLK / 2 = 8 MHz (CFGR2 CKMODE 01, Sec.14.12.5; synchronous, so the duty
 * cycle note of DS12991 Rev 6 Table 56, note 3, holds), inside fADC 0.14-35 MHz (Table 56).
 * Every channel samples for SMP1 = 79.5 ADC cycles, 9.94 us (SMPR 110, Sec.14.12.6):
 *   - VREFINT needs ts_vrefint >= 4 us (DS12991 Rev 6 Table 24): 2.5x;
 *   - the divider strings' ~6.7 k source needs 19.5 cycles at 35 MHz, 557 ns, for up to
 *     8.2 k at 12 bits (Table 57, "Maximum ADC RAIN"); 9.94 us is longer than Table 57's
 *     longest row (160.5 cycles at 35 MHz, 4.586 us, 50 k).
 * A conversion is 79.5 + 12.5 = 92 cycles, 11.5 us (Sec.14.3.9); the sequence about 46 us.
 *
 * START-UP (wlj_adc_init), RM0454 Sec.14.3.2-14.3.4 and DS12991 Table 56 and 24: the regulator
 * (ADVREGEN) and tADCVREG_STUP <= 20 us; the self-calibration (ADCAL, DMAEN 0, ADEN 0) and its
 * end; VREFEN (ADSTART 0) with tstart_vrefint <= 12 us before VREFINT is sampled; ADEN and
 * ADRDY; CHSELR and CCRDY (Sec.14.3.12: ADSTART is ignored until CCRDY). Each wait is on the time
 * base: the fixed ones at least one whole millisecond, the flag waits bounded at
 * WLJ_ADC_FLAG_BOUND_MS. A flag that never comes leaves the ADC off: every read then passes 0,
 * the box never arms, and the status line says so (no vbat). VREFINT_CAL is read once, as the
 * halfword at 0x1FFF 75AA (DS12991 Rev 6 Table 6), and handed to wlj_init unfiltered: the core
 * judges it.
 *
 * DMA. DMAMUX1 channel 0 serves DMA1 channel 1 (one DMAMUX channel per DMA channel, RM0454
 * Sec.10.4.3; channel 0 to channel 1, as the vendored CMSIS header and ST's HAL pair them), and
 * routes request line 5, the ADC (Table 39). The channel is configured, then DMAMUX, then
 * enabled (Sec.10.4.3), and restarted only after its block is complete or the ADC stopped:
 * disable, reload CNDTR, enable (Sec.9.4.5, "Abort and restart a channel"). No interrupt is
 * enabled: the read polls.
 */
#include <stdbool.h>
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_VBAT_ADC == WLJ_PORT_A && WLJ_PIN_VBAT_ADC == 0, "VBAT_ADC is ADC_IN0");
_Static_assert(WLJ_PORT_PACK_A_ADC == WLJ_PORT_A && WLJ_PIN_PACK_A_ADC == 1, "PACK_A is ADC_IN1");
_Static_assert(WLJ_PORT_PACK_B_ADC == WLJ_PORT_A && WLJ_PIN_PACK_B_ADC == 7, "PACK_B is ADC_IN7");

#define WLJ_VREFINT_CAL_ADDR 0x1FFF75AAu  /* DS12991 Rev 6 Table 6 */
#define WLJ_ADC_CHANNELS (ADC_CHSELR_CHSEL0 | ADC_CHSELR_CHSEL1 | ADC_CHSELR_CHSEL7 | \
                          ADC_CHSELR_CHSEL13)
#define WLJ_ADC_CONVERSIONS 4u
#define WLJ_ADC_SMP_79_5 (ADC_SMPR_SMP1_2 | ADC_SMPR_SMP1_1)   /* 110: 79.5 cycles */
#define WLJ_ADC_DMAREQ 5u                                       /* RM0454 Table 39: ADC */
#define WLJ_ADC_FLAG_BOUND_MS 10u
#define WLJ_ADC_SETTLE_MS 2u   /* >= 1 ms: past tADCVREG_STUP (20 us) and tstart_vrefint (12 us) */
#define WLJ_ADC_ISR_CLEAR (ADC_ISR_EOC | ADC_ISR_EOS | ADC_ISR_OVR | ADC_ISR_EOSMP)

/* Peripheral to memory (DIR 0), 16 bits each side, memory incremented, high priority. */
#define WLJ_ADC_DMA_CCR (DMA_CCR_PL_1 | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_MINC)

static volatile uint16_t adc_buf[WLJ_ADC_CONVERSIONS]; /* VBAT, PACK_A, PACK_B, VREFINT */
static bool adc_on;

static void wait_ms(uint32_t ms)
{
    uint32_t since = wlj_now_ms();
    while ((uint32_t)(wlj_now_ms() - since) < ms) {
    }
}

/* Wait, at most WLJ_ADC_FLAG_BOUND_MS on the time base, for the calibration to end (ADCAL
 * cleared by hardware) or for an ISR flag to rise. Each poll reads the register anew. */
static bool wait_for_calibration(void)
{
    uint32_t since = wlj_now_ms();
    while ((ADC1->CR & ADC_CR_ADCAL) != 0u) {
        if ((uint32_t)(wlj_now_ms() - since) >= WLJ_ADC_FLAG_BOUND_MS) {
            return false;
        }
    }
    return true;
}

static bool wait_for_flag(uint32_t flag)
{
    uint32_t since = wlj_now_ms();
    while ((ADC1->ISR & flag) == 0u) {
        if ((uint32_t)(wlj_now_ms() - since) >= WLJ_ADC_FLAG_BOUND_MS) {
            return false;
        }
    }
    return true;
}

/* Start the next sequence. The ADC is idle (ADSTART 0) and the DMA's last block is done. */
static void start_sequence(void)
{
    ADC1->ISR = WLJ_ADC_ISR_CLEAR;
    DMA1_Channel1->CCR = WLJ_ADC_DMA_CCR;              /* disable */
    DMA1_Channel1->CNDTR = WLJ_ADC_CONVERSIONS;
    DMA1_Channel1->CCR = WLJ_ADC_DMA_CCR | DMA_CCR_EN;
    ADC1->CFGR1 = 0u;                                  /* re-arm the one-shot DMA requests */
    ADC1->CFGR1 = ADC_CFGR1_DMAEN;                     /* 12-bit, right, single, OVRMOD 0 */
    ADC1->CR = ADC_CR_ADVREGEN | ADC_CR_ADSTART;       /* ADEN, ADCAL: rs bits, 0 is no-op */
}

/* The factory word, read once. The host harness reads it from a model instead (and checks the
 * address), which is why the pointer is a macro the test header may define. */
#ifndef WLJ_VREFINT_CAL_PTR
#define WLJ_VREFINT_CAL_PTR ((const volatile uint16_t *)(uintptr_t)WLJ_VREFINT_CAL_ADDR)
#endif

uint16_t wlj_adc_init(void)
{
    uint16_t cal = *WLJ_VREFINT_CAL_PTR;
    adc_on = false;
    RCC->AHBENR |= RCC_AHBENR_DMA1EN;
    RCC->APBENR2 |= RCC_APBENR2_ADCEN;
    (void)RCC->APBENR2;

    ADC1->CFGR2 = ADC_CFGR2_CKMODE_0;                  /* PCLK / 2; OVSE 0 */
    ADC1->CR = ADC_CR_ADVREGEN;
    wait_ms(WLJ_ADC_SETTLE_MS);                        /* tADCVREG_STUP */
    ADC1->CR = ADC_CR_ADVREGEN | ADC_CR_ADCAL;
    if (!wait_for_calibration()) {
        return cal;
    }
    ADC1->CFGR1 = 0u;
    ADC1->SMPR = WLJ_ADC_SMP_79_5;                     /* every channel SMP1 */
    ADC1_COMMON->CCR = ADC_CCR_VREFEN;                 /* PRESC 0 (unused: CKMODE != 00) */
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR = ADC_CR_ADVREGEN | ADC_CR_ADEN;
    if (!wait_for_flag(ADC_ISR_ADRDY)) {
        return cal;
    }
    ADC1->ISR = ADC_ISR_CCRDY;
    ADC1->CHSELR = WLJ_ADC_CHANNELS;
    if (!wait_for_flag(ADC_ISR_CCRDY)) {
        return cal;
    }
    wait_ms(WLJ_ADC_SETTLE_MS);                        /* tstart_vrefint */

    DMA1_Channel1->CCR = WLJ_ADC_DMA_CCR;
    DMA1_Channel1->CPAR = (uint32_t)(uintptr_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)(uintptr_t)adc_buf;
    DMAMUX1_Channel0->CCR = WLJ_ADC_DMAREQ;
    adc_on = true;
    start_sequence();
    return cal;
}

void wlj_adc_take(wlj_raw_t *r)
{
    uint16_t vbat = 0u, pack_a = 0u, pack_b = 0u, vrefint = 0u;
    if (adc_on) {
        uint32_t isr = ADC1->ISR;
        ADC1->ISR = WLJ_ADC_ISR_CLEAR;                 /* this sequence's flags: passed once */
        if ((isr & (ADC_ISR_EOS | ADC_ISR_OVR)) == ADC_ISR_EOS &&
            DMA1_Channel1->CNDTR == 0u) {
            vbat = adc_buf[0];
            pack_a = adc_buf[1];
            pack_b = adc_buf[2];
            vrefint = adc_buf[3];
        }
        if ((ADC1->CR & ADC_CR_ADSTART) != 0u) {
            ADC1->CR = ADC_CR_ADVREGEN | ADC_CR_ADSTP;     /* restarted next pass */
        } else {
            start_sequence();
        }
    }
    r->vbat_raw = vbat;
    r->pack_a_raw = pack_a;
    r->pack_b_raw = pack_b;
    r->vrefint_raw = vrefint;
}
