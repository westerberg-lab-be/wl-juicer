/* tests/platform_host/harness_io.c -- firmware/platform/g030/io.c and dip.c against a model of
 * GPIOA, GPIOB and GPIOD and of the DIP's two 74HC165s, for tests/test_firmware_platform.py
 * (plan 2026-11-07 Task 14).
 *
 *   harness_io read <dip word> <GPIOA input bits> <GPIOB input bits>
 *   harness_io write <arm_sw_mcu> <cfg_pulse_mcu> <overflow_clr_mcu> <motor_cut_mcu>
 *   harness_io init
 *
 * The 74HC165 pair is wl_xreward's DipBoard (tests/test_supervisor.py): PRESET_LOAD_MCU (PA12)
 * through ONE inverter to ~PL, so MCU 1 loads the DIP word in parallel (near stage bits 0-7,
 * far stage 8-15); PRESET_CLK_MCU (PA11) non-inverting, a rising edge with ~PL HIGH shifting
 * the far stage's QH into the near stage; PRESET_DATA_MCU (PA6) is the near stage's QH (its
 * bit 7). A write to BSRR or BRR takes effect at the next GPIO access or hold (the model's
 * clock), and every hold (dip.c's 1 us) is counted. The model checks the timing the 74HC165
 * needs, in holds: ~PL LOW for at least one; at least one between ~PL rising and the first
 * clock edge; CLK HIGH and LOW for at least one each; and every sample of PA6 at least one
 * after the last edge of CLK or ~PL. Lines out:
 *
 *   read:  each wlj_raw_t field, "name value", then HOLDS <n> VIOLATIONS <n>
 *   write: BSRR <hex> (the one store) STORES <GPIOB stores>
 *   init:  for ports A, B, D: MODER/PUPDR/AFRL/AFRH <hex> each, from the reset values
 *          (RM0454 Rev 5 Sec.6.4: port A MODER 0xEBFFFFFF, PUPDR 0x24000000; other ports
 *          MODER 0xFFFFFFFF, PUPDR 0), then OTHER <accesses to anything else>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

static GPIO_TypeDef port[4];
static uint32_t odr_a;
static unsigned long holds, violations, gpiob_stores;
static uint8_t near[8], far[8];
static uint32_t word;
static int load_mcu, clk_mcu;
static long t_last_edge = -1000, t_load_rise = -1000, t_load_fall = -1000, t_clk_rise = -1000,
            t_clk_fall = -1000;
static uint32_t in_a, in_b;
static RCC_TypeDef rcc;
static unsigned long other;

static void violation(const char *what)
{
    violations++;
    fprintf(stderr, "violation at hold %lu: %s\n", holds, what);
}

static void model_pins(void)
{
    int load = (int)((odr_a >> 12) & 1u), clk = (int)((odr_a >> 11) & 1u);
    long now = (long)holds;
    if (load != load_mcu) {
        load_mcu = load;
        t_last_edge = now;
        if (load) {
            t_load_rise = now;
        } else {
            if (now - t_load_rise < 1) {
                violation("~PL LOW under one hold");
            }
            t_load_fall = now;
        }
    }
    if (load_mcu) { /* ~PL LOW: parallel load, continuously */
        for (int i = 0; i < 8; i++) {
            near[i] = (uint8_t)((word >> i) & 1u);
            far[i] = (uint8_t)((word >> (8 + i)) & 1u);
        }
    }
    if (clk != clk_mcu) {
        t_last_edge = now;
        if (clk) {
            if (now - t_load_fall < 1) {
                violation("CLK rose under one hold after ~PL rose");
            }
            if (now - t_clk_fall < 1) {
                violation("CLK LOW under one hold");
            }
            if (!load_mcu) {
                uint8_t carry = far[7];
                memmove(far + 1, far, 7);
                far[0] = 0;
                memmove(near + 1, near, 7);
                near[0] = carry;
            }
            t_clk_rise = now;
        } else {
            if (now - t_clk_rise < 1) {
                violation("CLK HIGH under one hold");
            }
            t_clk_fall = now;
        }
        clk_mcu = clk;
    }
}

static void flush(void)
{
    GPIO_TypeDef *a = &port[0];
    if (a->BSRR) {
        odr_a = (odr_a & ~(a->BSRR >> 16)) | (a->BSRR & 0xFFFFu); /* BSx has priority */
        a->BSRR = 0u;
    }
    if (a->BRR) {
        odr_a &= ~a->BRR;
        a->BRR = 0u;
    }
    model_pins();
    if (port[1].BSRR) {
        gpiob_stores++;
        printf("BSRR %08X\n", port[1].BSRR);
        port[1].BSRR = 0u;
    }
}

void wlj_host_hold_1us(void)
{
    flush();
    holds++;
}

GPIO_TypeDef *mock_gpio(int p)
{
    flush();
    port[0].IDR = (in_a & ~(1u << 6)) | ((uint32_t)near[7] << 6);
    port[1].IDR = in_b;
    if (p == 0 && (long)holds - t_last_edge < 1) {
        /* any GPIOA access may be the sample of PA6: none comes within a hold of an edge */
        violation("a GPIOA access under one hold after an edge");
    }
    return &port[p];
}

RCC_TypeDef *mock_rcc(void) { return &rcc; }
ADC_TypeDef *mock_adc(void) { other++; return NULL; }
ADC_Common_TypeDef *mock_adc_common(void) { other++; return NULL; }
DMA_Channel_TypeDef *mock_dma(int c) { (void)c; other++; return NULL; }
DMAMUX_Channel_TypeDef *mock_dmamux(int c) { (void)c; other++; return NULL; }
USART_TypeDef *mock_usart2(void) { other++; return NULL; }
void mock_disable_irq(void) {}
void mock_enable_irq(void) {}

/* The read's other parts, stubbed: their own harnesses test them. */
void wlj_adc_take(wlj_raw_t *r)
{
    r->vbat_raw = 1111u;
    r->pack_a_raw = 2222u;
    r->pack_b_raw = 3333u;
    r->vrefint_raw = 1500u;
}
static int reads; /* the order of the counters' reads: STEP, then the requests (Step 9u) */
uint16_t wlj_step_count(void) { reads = reads == 0 ? 1 : -1; return 0xBEEFu; }
uint16_t wlj_request_count(void) { reads = reads == 1 ? 2 : -1; return 0xCAFEu; }

int main(int argc, char **argv)
{
    if (argc == 5 && strcmp(argv[1], "read") == 0) {
        word = (uint32_t)strtoul(argv[2], NULL, 0);
        in_a = (uint32_t)strtoul(argv[3], NULL, 0);
        in_b = (uint32_t)strtoul(argv[4], NULL, 0);
        wlj_raw_t r;
        memset(&r, 0xA5, sizeof r);
        wlj_read_raw(&r);
        printf("abd_out %u\nfloat_sw %u\nbypass %u\npreset_samples %u\nvbat_raw %u\n"
               "vrefint_raw %u\ngate %u\nstep_count %u\ntube_button %u\nqueue_overflow %u\n"
               "pack_a_raw %u\npack_b_raw %u\nrequest_count %u\nsteps_then_requests %d\nHOLDS %lu VIOLATIONS %lu\n",
               r.abd_out, r.float_sw, r.bypass, r.preset_samples, r.vbat_raw, r.vrefint_raw,
               r.gate, r.step_count, r.tube_button, r.queue_overflow, r.pack_a_raw,
               r.pack_b_raw, r.request_count, reads == 2, holds, violations);
        return 0;
    }
    if (argc == 6 && strcmp(argv[1], "write") == 0) {
        wlj_out_t o;
        memset(&o, 0, sizeof o);
        o.arm_sw_mcu = (uint8_t)atoi(argv[2]);
        o.cfg_pulse_mcu = (uint8_t)atoi(argv[3]);
        o.overflow_clr_mcu = (uint8_t)atoi(argv[4]);
        o.motor_cut_mcu = (uint8_t)atoi(argv[5]);
        wlj_write_out(&o);
        flush();
        printf("STORES %lu\n", gpiob_stores);
        return 0;
    }
    if (argc == 2 && strcmp(argv[1], "init") == 0) {
        for (int p = 0; p < 4; p++) {
            port[p].MODER = p == 0 ? 0xEBFFFFFFu : 0xFFFFFFFFu;
            port[p].PUPDR = p == 0 ? 0x24000000u : 0u;
        }
        wlj_pins_init();
        const char *names = "ABCD";
        for (int p = 0; p < 4; p++) {
            if (p == 2) {
                continue;
            }
            printf("%c MODER %08X PUPDR %08X AFRL %08X AFRH %08X\n", names[p], port[p].MODER,
                   port[p].PUPDR, port[p].AFR[0], port[p].AFR[1]);
        }
        printf("IOPENR %08X\nOTHER %lu\n", rcc.IOPENR, other);
        return 0;
    }
    return 2;
}
