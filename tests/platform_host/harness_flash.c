/* tests/platform_host/harness_flash.c -- firmware/platform/g030/flash.c against a model of the
 * flash interface (RM0454 Rev 5 Sec.3.3.6-3.3.8, Sec.3.7), for tests/test_counter_log.py
 * (plan 2026-11-07 Task 15).
 *
 *   harness_flash erase <addr hex> <busy accesses, -1 for ever> <SR error bits hex>
 *   harness_flash program <addr hex> <value hex> <busy accesses, -1 for ever> <SR error bits hex>
 *   harness_flash nmi <FLASH_ECCR hex>
 *   harness_flash mount <slot whose read raises the ECC NMI, -1 none> <SYSF_ECC 0|1>
 *                       <slot whose read is a corrected single-bit error, -1 none, -2 one
 *                        latched in the code before the mount>
 *
 * The model: KEY1 then KEY2 into KEYR clears LOCK; any other key, or a key while unlocked, is
 * the sequence error that locks FLASH_CR until reset and raises a HardFault (KEYFAULT). A write
 * to CR while locked is ignored (CR IGNORED); a write while BSY1 is a stall (CR WHILE BUSY).
 * PER with STRT starts a page erase (ERASE <page>); with PG set, two word writes, the first at a
 * double-word address and the second after it, are a program (PROGRAM <addr> <value>); a word
 * written without PG, or out of order, is PROGRAM BAD. Each operation keeps BSY1 and CFGBSY set
 * for the next <busy> accesses, then sets the given error bits. SR and ECCR are rc_w1.
 * wlj_now_ms advances 1 ms a call. After the call the harness prints RESULT <r> and CR <hex>.
 *
 * `mount` fills the region with a page 0 whose header is generation 1 and whose slots 1-3 are R
 * records of 100, 200 and 300, and mounts it through wlj_flash_log_mount; the chosen slot's read
 * raises the NMI (at the barrier after it), which is answered as fault.c's NMI_Handler does:
 * NMI RETURNS, or NMI RESET. Then REVS <n>. FLASH_ECCR latches as RM0454 Sec.3.3.3 says: "While
 * ECCC or ECCD is set, FLASH_ECCR is not updated if a new ECC error occurs"; the NMI is raised
 * all the same (Task 15 review 1, I-1, its case (a)).
 */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "counter_log.h"
#include "safe.h"
#include "stm32g0xx.h"

#define SENTINEL 0xDEADBEEFu
#define KEY1 0x45670123u
#define KEY2 0xCDEF89ABu
#define LOG_START 0x0800F000u

static FLASH_TypeDef fl;
static uint32_t hw_sr, hw_cr = FLASH_CR_LOCK, hw_eccr;
static uint32_t shown_sr, shown_cr, shown_eccr;
static int key_step; /* 0: none, 1: KEY1 written */
static long busy_left, busy_accesses;
static uint32_t inject;
static uint32_t staged_addr[4], staged_val[4];
static int staged;
static uint32_t fake_ms;

uint8_t mock_flash_log_region[2 * 2048];
#define region mock_flash_log_region

static void flush(int words)
{
    if (fl.KEYR != SENTINEL) {
        uint32_t key = fl.KEYR;
        fl.KEYR = SENTINEL;
        if ((hw_cr & FLASH_CR_LOCK) == 0u) {
            printf("KEYFAULT\n");
        } else if (key_step == 0 && key == KEY1) {
            key_step = 1;
        } else if (key_step == 1 && key == KEY2) {
            key_step = 0;
            hw_cr &= ~FLASH_CR_LOCK;
            printf("UNLOCK\n");
        } else {
            printf("KEYFAULT\n");
        }
    }
    if (fl.SR != shown_sr) {
        hw_sr &= ~(fl.SR & ~(FLASH_SR_BSY1 | FLASH_SR_CFGBSY));
        shown_sr = fl.SR;
    }
    if (fl.ECCR != shown_eccr) {
        printf("ECCR %08X\n", fl.ECCR);
        hw_eccr &= ~(fl.ECCR & (FLASH_ECCR_ECCD | FLASH_ECCR_ECCC));
        shown_eccr = fl.ECCR;
    }
    if (words && staged > 0) {
        if ((hw_cr & FLASH_CR_PG) != 0u && (hw_cr & FLASH_CR_LOCK) == 0u && staged == 2
            && staged_addr[0] % 8u == 0u && staged_addr[1] == staged_addr[0] + 4u) {
            printf("PROGRAM %08X %08X%08X\n", staged_addr[0], staged_val[1], staged_val[0]);
            busy_left = busy_accesses;
        } else {
            printf("PROGRAM BAD\n");
        }
        staged = 0;
    }
    if (fl.CR != shown_cr) {
        uint32_t cr = fl.CR;
        shown_cr = cr;
        if (busy_left != 0) {
            printf("CR WHILE BUSY\n");
        }
        if ((hw_cr & FLASH_CR_LOCK) != 0u) {
            printf("CR IGNORED\n");
        } else {
            hw_cr = cr & ~FLASH_CR_STRT;
            if ((cr & FLASH_CR_LOCK) != 0u) {
                printf("LOCK\n");
            }
            if ((cr & FLASH_CR_STRT) != 0u) {
                if ((cr & FLASH_CR_PER) != 0u) {
                    printf("ERASE %u\n", (unsigned)((cr & FLASH_CR_PNB) >> FLASH_CR_PNB_Pos));
                    busy_left = busy_accesses;
                } else {
                    printf("STRT BAD\n");
                }
            }
        }
    }
}

FLASH_TypeDef *mock_flash(void)
{
    flush(1);
    if (busy_left != 0) {
        if (busy_left > 0 && --busy_left == 0) {
            hw_sr |= inject;
        }
    }
    fl.SR = shown_sr = hw_sr | (busy_left != 0 ? (FLASH_SR_BSY1 | FLASH_SR_CFGBSY) : 0u);
    fl.CR = shown_cr = hw_cr;
    fl.ECCR = shown_eccr = hw_eccr;
    fl.KEYR = SENTINEL;
    return &fl;
}

volatile uint32_t *mock_flash_word(uint32_t addr)
{
    flush(0);
    if (staged >= 4) {
        staged = 3;
    }
    staged_addr[staged] = addr;
    staged_val[staged] = 0u;
    return &staged_val[staged++];
}

/* mount's NMI: the read of slot `ecc_slot` raises it, at the barrier read_failed puts after the
 * slot's loads (the 2 headers first, then slots 1.. of page 0). */
static int ecc_slot = -1, ecc_sysf, eccc_slot = -1, barriers;

/* An ECC error at a main-flash address, latched only if ECCC and ECCD are both clear. */
static void latch(uint32_t flags, uint32_t addr)
{
    if ((hw_eccr & (FLASH_ECCR_ECCC | FLASH_ECCR_ECCD)) == 0u) {
        hw_eccr = flags | ((addr - 0x08000000u) / 8u);
    }
}
static jmp_buf reset;

void mock_dsb(void)
{
    flush(0);
    int slot_now = barriers < 2 ? (barriers == 0 ? 0 : 256) : barriers - 1;
    barriers++;
    if (eccc_slot >= 0 && slot_now == eccc_slot) {
        latch(FLASH_ECCR_ECCC, LOG_START + (uint32_t)eccc_slot * 8u);
    }
    if (ecc_slot >= 0 && slot_now == ecc_slot) {
        latch(FLASH_ECCR_ECCD | (ecc_sysf ? FLASH_ECCR_SYSF_ECC : 0u),
              LOG_START + (uint32_t)ecc_slot * 8u);
        /* fault.c's NMI_Handler */
        if (wlj_flash_ecc_nmi()) {
            printf("NMI RETURNS\n");
        } else {
            printf("NMI RESET\n");
            longjmp(reset, 1);
        }
    }
}

void mock_isb(void)
{
}

uint32_t wlj_now_ms(void)
{
    return fake_ms++;
}

/* The rest of safe.h, which flash.c does not call. */
void wlj_safe_outputs(void) {}

static void put(uint8_t *page, uint32_t slot, uint8_t type, uint32_t value)
{
    uint64_t v = wlj_log_record(type, (uint8_t)slot, value);
    for (int i = 0; i < 8; i++) {
        page[slot * 8u + (uint32_t)i] = (uint8_t)(v >> (8 * i));
    }
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    fl.KEYR = SENTINEL;
    if (argc < 2) {
        return 2;
    }
    int r = 0;
    if (strcmp(argv[1], "erase") == 0 && argc == 5) {
        busy_accesses = strtol(argv[3], NULL, 10);
        inject = (uint32_t)strtoul(argv[4], NULL, 16);
        r = wlj_flash_erase_page(NULL, (uint32_t)strtoul(argv[2], NULL, 16));
    } else if (strcmp(argv[1], "program") == 0 && argc == 6) {
        busy_accesses = strtol(argv[4], NULL, 10);
        inject = (uint32_t)strtoul(argv[5], NULL, 16);
        r = wlj_flash_program64(NULL, (uint32_t)strtoul(argv[2], NULL, 16),
                                (uint64_t)strtoull(argv[3], NULL, 16));
    } else if (strcmp(argv[1], "nmi") == 0 && argc == 3) {
        hw_eccr = (uint32_t)strtoul(argv[2], NULL, 16);
        r = wlj_flash_ecc_nmi() ? 1 : 0;
    } else if (strcmp(argv[1], "mount") == 0 && argc == 5) {
        ecc_slot = atoi(argv[2]);
        ecc_sysf = atoi(argv[3]);
        eccc_slot = atoi(argv[4]);
        if (eccc_slot == -2) {
            latch(FLASH_ECCR_ECCC, 0x08000100u); /* a corrected code fetch since reset */
        }
        memset(region, 0xFF, 2 * 2048);
        put(region, 0u, WLJ_LOG_TYPE_HEADER, 1u);
        put(region, 1u, WLJ_LOG_TYPE_REVS, 100u);
        put(region, 2u, WLJ_LOG_TYPE_REVS, 200u);
        put(region, 3u, WLJ_LOG_TYPE_REVS, 300u);
        wlj_log_t log;
        wlj_log_contents_t out;
        if (setjmp(reset) == 0) {
            r = wlj_flash_log_mount(&log, &out);
            printf("REVS %u\n", out.revs);
            /* the NMI after the mount is no longer the mount's */
            hw_eccr = FLASH_ECCR_ECCD | ((LOG_START - 0x08000000u) / 8u);
            printf("AFTER %s\n", wlj_flash_ecc_nmi() ? "RETURNS" : "RESET");
        }
    } else {
        return 2;
    }
    mock_flash();
    printf("RESULT %d\nCR %08X\n", r, hw_cr);
    return 0;
}
