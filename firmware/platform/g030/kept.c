/* firmware/platform/g030/kept.c -- the word that survives an MCU reset (Step 9u).
 *
 * The dose limit's latch, and the press of PRIME or PURGE under way (supervisor.py, kept_word). Without
 * it a watchdog reset would release a stop that only a person may release.
 *
 * WHERE. Two words of SRAM in .noinit (juicer.ld), which the startup neither copies nor clears. RM0454
 * Rev 6 gives no list of what a system reset clears in the SRAM; it does not say that one does, and the
 * bench row (firmware/README.md) checks it on the chip. The TAMP backup registers would also do ("not
 * reset by system reset", Sec.24.3), at the price of a peripheral clock and an APB write each pass.
 *
 * WHEN IT COUNTS. Only after a reset that was not a power-up (RCC_CSR PWRRSTF, "POR/PDR flag",
 * Sec.5.4.23), and only if the second word is the first one's complement. Random RAM passes that with a
 * chance of 1 in 2^32, and the flag stops it before. PWRRSTF is read before the RAM, so that with the
 * SRAM's parity check on (an option bit; ST ships it off) unwritten RAM is never read. A word half
 * written when the reset came does not count: the box then finds the fault again (spec Sec.3.1). */
#include <stdbool.h>
#include <stdint.h>

#include "safe.h"

#include "stm32g0xx.h"

#ifndef WLJ_NOINIT
#define WLJ_NOINIT __attribute__((section(".noinit")))
#endif

static volatile uint32_t kept_ram[2] WLJ_NOINIT;

static uint32_t kept_word(void)
{
    if ((RCC->CSR & RCC_CSR_PWRRSTF) != 0u) {
        return 0u;
    }
    uint32_t word = kept_ram[0];
    return kept_ram[1] == ~word ? word : 0u;
}

bool wlj_kept_cut(void) { return (kept_word() & (WLJ_KEPT_LIMIT | WLJ_KEPT_PRESS)) != 0u; }

uint32_t wlj_kept_at_reset(void)
{
    uint32_t word = kept_word();
    wlj_keep(word); /* before the flags go: from here on the RAM says it alone */
    RCC->CSR |= RCC_CSR_RMVF;
    RCC->CSR &= ~RCC_CSR_RMVF;
    return word;
}

__attribute__((noinline)) /* its own function, so firmware/tools/wcet.py bounds it */
void wlj_keep(uint32_t word)
{
    kept_ram[0] = word;
    kept_ram[1] = ~word;
}
