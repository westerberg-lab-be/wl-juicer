/* firmware/platform/g030/flash.c -- the counter log's flash (plan 2026-11-07 Task 15).
 *
 * The target's wlj_flash_ops_t (firmware/store/counter_log.h): a page erase and a double-word
 * program, each unlock, operate, lock, and the ECC read check. Nothing here is called but
 * through the log: the ops are handed to wlj_log_mount, in wlj_flash_log_mount below, and
 * nothing else in the platform names wlj_flash_erase_page or wlj_flash_program64
 * (tests/test_counter_log.py, test_the_platform_erases_flash_only_through_the_log). Each refuses
 * an address outside the log's two pages, so no fault in the log can erase the image.
 *
 * The sequences, RM0454 Rev 5:
 *   - unlock, Sec.3.3.6: KEY1 0x4567 0123 then KEY2 0xCDEF 89AB into FLASH_KEYR, only while
 *     FLASH_CR.LOCK is set ("Any wrong sequence locks the FLASH_CR registers until the next system
 *     reset ... a Hard Fault"); LOCK set again by software when done;
 *   - page erase, Sec.3.3.7: BSY1 clear; clear the error flags (else PGSERR); PER and PNB; STRT;
 *     wait for BSY1 to clear;
 *   - standard programming, Sec.3.3.8: BSY1 clear; clear the error flags; PG; the double word as
 *     two 32-bit writes, the first at the aligned address; wait for BSY1; PG cleared. EOP is set
 *     only with EOPIE (Sec.3.6, Table 16 note 1), which this leaves clear, so success is "no
 *     error flag";
 *   - CFGBSY (Sec.3.7.4, FLASH_SR bit 18): set from the first word to the end of the operation,
 *     while FLASH_CR cannot change. The waits wait for it too.
 * On any error flag, or a wait past its bound, the function clears PER or PG, locks, and returns
 * nonzero. It never retries: the log reports the failure and carries on (counter_log.h).
 *
 * THE STALL. "During a program/erase operation to the Flash memory, any attempt to read the
 * Flash memory stalls the bus" (Sec.3.3.6), and the CPU executes from it: a page erase holds the
 * CPU for up to 40.0 ms, a double word for up to 125 us (DS12991 Rev 6 Table 41: tERASE 22.0 typ,
 * 40.0 max; tprog 85 typ, 125 max). TIM14 keeps counting through it (time.c), the DMA keeps
 * moving the UART's bytes and the ADC's results (SRAM and peripherals, not flash), and the
 * outputs hold the levels the pass's write set. The waits below are bounded on the time base,
 * WLJ_FLASH_ERASE_BOUND_MS and WLJ_FLASH_PROGRAM_BOUND_MS, each the Table 41 maximum rounded up to
 * a whole millisecond plus one for the clock's granularity; past them the operation is reported
 * failed. A stall the hardware never ends is the IWDG's: main.c kicks it before every append.
 *
 * ECC (RM0454 Sec.3.3.3, Sec.3.7.6). Each double word carries 8 ECC bits; a read that finds two
 * errors sets FLASH_ECCR.ECCD and raises the NMI. A program cut by a power loss can leave such a
 * double word in the log. fault.c's NMI_Handler asks wlj_flash_ecc_nmi first: only while the log
 * mounts, only for ECCD (not SYSF_ECC) at a double word in the log's pages, it clears ECCD,
 * notes it, and returns; the mount's next wlj_flash_read_failed reads the note and skips the slot
 * as torn. Every other NMI puts the outputs safe and resets, as before.
 *   "While ECCC or ECCD is set, FLASH_ECCR is not updated if a new ECC error occurs" (Sec.3.3.3).
 * A single-bit error corrected earlier (ECCC, which nothing here enables an interrupt for) would
 * then hide a later double error's address, the excuse would fail, and the box would reset at
 * every mount. So wlj_flash_log_mount clears ECCC and ECCD before it reads, and
 * wlj_flash_read_failed clears ECCC after every slot (Task 15 review 1, I-1; ruling F-R28). A
 * corrected slot needs nothing more: its data is corrected, and its check still guards it.
 *   ADDR_ECC is the failing double word's offset from the start of main flash (Sec.3.7.6, 14
 * bits; the register map and the vendored header's FLASH_ECCR_ADDR_ECC_Msk, 0x3FFF, agree).
 * Sec.3.3.3 instead calls it ADDR_ECC[16:0] with [2:0] cleared, beside a CPUID field this part's
 * FLASH_ECCR does not have (text from another family). Read as that, it would never name the
 * log's pages.
 *   IF THE BOX RESETS AT EVERY BOOT ANYWAY (an ECC error the excuse does not cover): the status
 * line never appears (wl-xcon reports the box dead), and a reflash does not help, because the
 * guarded flash command writes only the program region and never erases pages 30-31 (main-plan
 * Task 16). The recovery is an explicit SWD erase of 0x0800 F000-0x0800 FFFF, which resets the
 * count to 0. Main-plan Task 16's bench rows inject the errors and record the recovery.
 */
#include <stdbool.h>
#include <stdint.h>

#include "counter_log.h"
#include "safe.h"

#include "stm32g0xx.h"

#define WLJ_FLASH_KEY1 0x45670123u
#define WLJ_FLASH_KEY2 0xCDEF89ABu
#define WLJ_FLASH_MAIN_BASE 0x08000000u
#define WLJ_FLASH_PAGE_BYTES 2048u                /* RM0454 Rev 5 Sec.3.3.1, Table 8 */
/* The log's two pages, juicer.ld's __counter_log_start and __counter_log_end
 * (tests/test_firmware_build.py holds the two to each other). */
#define WLJ_FLASH_LOG_START 0x0800F000u
#define WLJ_FLASH_LOG_END 0x08010000u
/* DS12991 Rev 6 Table 41 maxima, 40.0 ms and 125 us, to a whole ms, plus one: wlj_now_ms counts
 * whole milliseconds, so a wait bounded at n of them has lasted at least n - 1. */
#define WLJ_FLASH_ERASE_BOUND_MS 41u
#define WLJ_FLASH_PROGRAM_BOUND_MS 2u
#define WLJ_FLASH_ERRORS                                                                    \
    (FLASH_SR_OPERR | FLASH_SR_PROGERR | FLASH_SR_WRPERR | FLASH_SR_PGAERR | FLASH_SR_SIZERR \
     | FLASH_SR_PGSERR | FLASH_SR_MISERR | FLASH_SR_FASTERR | FLASH_SR_OPTVERR)
#define WLJ_FLASH_BUSY (FLASH_SR_BSY1 | FLASH_SR_CFGBSY)

/* A 32-bit word of main flash. The host's tests (tests/platform_host/stm32g0xx.h) route it, and
 * the base below, to their model. */
#ifndef WLJ_FLASH_WORD
#define WLJ_FLASH_WORD(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
#endif
/* Where the log's ops read it: the flash itself, or the host tests' copy. */
#ifndef WLJ_FLASH_LOG_BASE
#define WLJ_FLASH_LOG_BASE ((const uint8_t *)WLJ_FLASH_LOG_START)
#endif

static volatile bool mounting;  /* wlj_flash_log_mount is reading the log */
static volatile bool ecc_noted; /* the NMI saw a double ECC error in the log while it did */

static bool in_log(uint32_t addr, uint32_t bytes)
{
    return addr >= WLJ_FLASH_LOG_START && addr <= WLJ_FLASH_LOG_END - bytes;
}

/* Until BSY1 and CFGBSY clear, or bound_ms whole milliseconds pass: true if they cleared. */
static bool wait_idle(uint32_t bound_ms)
{
    uint32_t since = wlj_now_ms();
    while ((FLASH->SR & WLJ_FLASH_BUSY) != 0u) {
        if ((uint32_t)(wlj_now_ms() - since) > bound_ms) {
            return false;
        }
    }
    return true;
}

/* Idle, every error flag cleared, FLASH_CR unlocked: true, or false (and locked) if not. */
static bool begin(void)
{
    if (!wait_idle(WLJ_FLASH_ERASE_BOUND_MS)) {
        return false;
    }
    FLASH->SR = WLJ_FLASH_ERRORS | FLASH_SR_EOP; /* rc_w1 */
    if ((FLASH->CR & FLASH_CR_LOCK) != 0u) {
        FLASH->KEYR = WLJ_FLASH_KEY1;
        FLASH->KEYR = WLJ_FLASH_KEY2;
    }
    return (FLASH->CR & FLASH_CR_LOCK) == 0u;
}

/* Wait for the operation, then PER and PG cleared and FLASH_CR locked, whatever happened: 0 if
 * it finished in its bound with no error flag. */
static int end(uint32_t bound_ms)
{
    bool idle = wait_idle(bound_ms);
    uint32_t errors = FLASH->SR & WLJ_FLASH_ERRORS;
    FLASH->SR = WLJ_FLASH_ERRORS | FLASH_SR_EOP;
    FLASH->CR &= ~(FLASH_CR_PER | FLASH_CR_PG | FLASH_CR_PNB | FLASH_CR_STRT);
    FLASH->CR |= FLASH_CR_LOCK;
    return (idle && errors == 0u) ? 0 : -1;
}

int wlj_flash_erase_page(void *ctx, uint32_t addr)
{
    (void)ctx;
    if (!in_log(addr, WLJ_FLASH_PAGE_BYTES) || (addr % WLJ_FLASH_PAGE_BYTES) != 0u) {
        return -1;
    }
    if (!begin()) {
        FLASH->CR |= FLASH_CR_LOCK;
        return -1;
    }
    uint32_t page = (addr - WLJ_FLASH_MAIN_BASE) / WLJ_FLASH_PAGE_BYTES;
    FLASH->CR = (FLASH->CR & ~FLASH_CR_PNB) | FLASH_CR_PER | (page << FLASH_CR_PNB_Pos);
    FLASH->CR |= FLASH_CR_STRT;
    return end(WLJ_FLASH_ERASE_BOUND_MS);
}

int wlj_flash_program64(void *ctx, uint32_t addr, uint64_t v)
{
    (void)ctx;
    if (!in_log(addr, 8u) || (addr % 8u) != 0u) {
        return -1;
    }
    if (!begin()) {
        FLASH->CR |= FLASH_CR_LOCK;
        return -1;
    }
    FLASH->CR |= FLASH_CR_PG;
    WLJ_FLASH_WORD(addr) = (uint32_t)v;
    __DSB(); /* the first word on the bus before the second: the order Sec.3.3.8 step 4 gives */
    WLJ_FLASH_WORD(addr + 4u) = (uint32_t)(v >> 32);
    return end(WLJ_FLASH_PROGRAM_BOUND_MS);
}

bool wlj_flash_read_failed(void *ctx, uint32_t addr)
{
    (void)ctx;
    (void)addr;
    __DSB(); /* the slot's loads done, and any NMI they raised taken, before the note is read */
    __ISB();
    bool noted = ecc_noted;
    ecc_noted = false;
    /* a single-bit correction in this slot, cleared so FLASH_ECCR can latch the next error */
    uint32_t eccr = FLASH->ECCR;
    if ((eccr & FLASH_ECCR_ECCC) != 0u) {
        FLASH->ECCR = FLASH_ECCR_ECCC | (eccr & FLASH_ECCR_ECCCIE);
    }
    return noted;
}

bool wlj_flash_ecc_nmi(void)
{
    uint32_t eccr = FLASH->ECCR;
    if (!mounting || (eccr & FLASH_ECCR_ECCD) == 0u || (eccr & FLASH_ECCR_SYSF_ECC) != 0u) {
        return false;
    }
    uint32_t addr = WLJ_FLASH_MAIN_BASE + (eccr & FLASH_ECCR_ADDR_ECC) * 8u;
    if (!in_log(addr, 8u)) {
        return false;
    }
    /* ECCD and ECCC are rc_w1: clear ECCD alone, and keep ECCCIE as it was. */
    FLASH->ECCR = FLASH_ECCR_ECCD | (eccr & FLASH_ECCR_ECCCIE);
    ecc_noted = true;
    return true;
}

/* The target's ops. wlj_flash_erase_page and wlj_flash_program64 are named here and nowhere else
 * in the platform. */
static const wlj_flash_ops_t ops = {
    .erase_page = wlj_flash_erase_page,
    .program64 = wlj_flash_program64,
    .base = WLJ_FLASH_LOG_BASE,
    .page_size = WLJ_FLASH_PAGE_BYTES,
    .ctx = NULL,
    .read_failed = wlj_flash_read_failed,
};

int wlj_flash_log_mount(wlj_log_t *log, wlj_log_contents_t *out)
{
    ecc_noted = false;
    /* ECCC and ECCD (rc_w1) cleared: FLASH_ECCR latches only while both are clear (above) */
    FLASH->ECCR = FLASH_ECCR_ECCD | FLASH_ECCR_ECCC | (FLASH->ECCR & FLASH_ECCR_ECCCIE);
    mounting = true;
    int r = wlj_log_mount(log, &ops, out);
    mounting = false;
    return r;
}
