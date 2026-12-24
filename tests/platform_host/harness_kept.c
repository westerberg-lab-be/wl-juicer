/* tests/platform_host/harness_kept.c -- firmware/platform/g030/kept.c and safe.c: what a reset leaves of a
 * stop, for tests/test_firmware_platform.py (Step 9u). The RAM is the harness's (kept.c is included, so
 * its two words can be set), and RCC_CSR and port B are models.
 *
 *   harness_kept <PWRRSTF 0|1> <word 0, hex> <word 1, hex> <word kept later, hex>
 *
 * It runs the start-up's order: wlj_safe_outputs, then wlj_kept_at_reset. Then it keeps the fourth
 * argument as a pass does, and runs wlj_safe_outputs again, as a fault handler would. Lines out:
 *
 *   BOOT <the cut's level as its pin turned output> <and after>      (the pin is analog before)
 *   KEPT <what the core is given> RAM <word 0> <word 1> FLAG <PWRRSTF after>
 *   FAULT <the cut's lowest level through the second wlj_safe_outputs> <and after>
 *   ARM <ARM_SW_MCU's highest level over all of it, once an output>
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define WLJ_NOINIT
#define WLJ_ARM_PIN 0 /* PB0 */
#include "kept.c"

static GPIO_TypeDef port[4];
static RCC_TypeDef rcc;
static uint32_t odr;
static int cut_first = -1, cut_low = 1, arm_high;

static void settle(void)
{
    if (rcc.CSR & RCC_CSR_RMVF) {
        rcc.CSR &= ~RCC_CSR_PWRRSTF;
    }
    if (port[1].BSRR) { /* BSx has priority (RM0454 Rev 6 Sec.6.5.7) */
        odr = (odr & ~(port[1].BSRR >> 16)) | (port[1].BSRR & 0xFFFFu);
        port[1].BSRR = 0u;
    }
    int cut = (int)((odr >> 5) & 1u);
    if (((port[1].MODER >> 10) & 3u) == 1u) {
        if (cut_first < 0) {
            cut_first = cut;
        }
        cut_low = cut < cut_low ? cut : cut_low;
    }
    if (((port[1].MODER >> (2 * WLJ_ARM_PIN)) & 3u) == 1u && ((odr >> WLJ_ARM_PIN) & 1u)) {
        arm_high = 1;
    }
}

GPIO_TypeDef *mock_gpio(int p) { settle(); return &port[p]; }
RCC_TypeDef *mock_rcc(void) { settle(); return &rcc; }

int main(int argc, char **argv)
{
    if (argc != 5) {
        return 2;
    }
    for (int p = 0; p < 4; p++) {
        port[p].MODER = p == 0 ? 0xEBFFFFFFu : 0xFFFFFFFFu;
    }
    rcc.CSR = atoi(argv[1]) ? RCC_CSR_PWRRSTF : RCC_CSR_IWDGRSTF;
    kept_ram[0] = (uint32_t)strtoul(argv[2], NULL, 16);
    kept_ram[1] = (uint32_t)strtoul(argv[3], NULL, 16);
    wlj_safe_outputs();
    settle();
    printf("BOOT %d %u\n", cut_first, (odr >> 5) & 1u);
    uint32_t word = wlj_kept_at_reset();
    settle();
    printf("KEPT %08X RAM %08X %08X FLAG %d\n", word, kept_ram[0], kept_ram[1],
           (rcc.CSR & RCC_CSR_PWRRSTF) != 0u);
    wlj_keep((uint32_t)strtoul(argv[4], NULL, 16));
    odr |= wlj_kept_cut() ? 1u << 5 : 0u; /* the pass's write */
    cut_low = 1;
    wlj_safe_outputs();
    settle();
    printf("FAULT %d %u\nARM %d\n", cut_low, (odr >> 5) & 1u, arm_high);
    return 0;
}
