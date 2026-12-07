/* tests/platform_host/harness_iwdg.c -- firmware/platform/g030/iwdg.c against a model of the
 * IWDG (RM0454 Rev 5 Sec.21), for tests/test_platform_host.py (Task 13 review 1, I-3).
 *
 *   harness_iwdg start <pr_takes 0|1> <rlr_takes 0|1> <busy_accesses, -1 for ever>
 *   harness_iwdg kick
 *
 * The model: KR 0xCCCC starts the watchdog; 0x5555 unlocks PR and RLR, and any other key locks
 * them again. A write to PR or RLR while unlocked (and, for the scenario, one that "takes") sets
 * PVU or RVU for the next `busy_accesses` accesses; until then a read returns the value from
 * before the write. A write while locked is ignored. wlj_now_ms is a stub that advances 1 ms a
 * call. One line per event goes to stdout:
 *
 *   KR <hex> | PR <n> | RLR <n> | PR ignored | RLR ignored | busy | now <ms> | safe | irq off
 *   then STARTED, or REFUSED <the last now less the first, in ms>.
 */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

#define SENTINEL 0xDEADBEEFu

static IWDG_TypeDef iw;
static uint32_t shown_pr, shown_rlr;  /* what the last access presented */
static uint32_t hw_pr, hw_rlr;        /* what the register holds */
static uint32_t old_pr, old_rlr;      /* what a read returns while busy */
static long pvu_left, rvu_left;       /* accesses still busy; -1 for ever */
static int unlocked, pr_takes, rlr_takes;
static long busy_accesses;
static uint32_t fake_ms, first_ms, last_ms;
static int have_first;
static jmp_buf halted;

static void flush(void)
{
    if (iw.KR != SENTINEL) {
        uint32_t key = iw.KR;
        printf("KR %04X\n", key);
        unlocked = key == 0x5555u;
        iw.KR = SENTINEL;
    }
    if (iw.PR != shown_pr) {
        if (unlocked && pr_takes) {
            printf("PR %u\n", iw.PR);
            old_pr = hw_pr;
            hw_pr = iw.PR;
            pvu_left = busy_accesses;
        } else {
            printf("PR ignored\n");
        }
    }
    if (iw.RLR != shown_rlr) {
        if (unlocked && rlr_takes) {
            printf("RLR %u\n", iw.RLR);
            old_rlr = hw_rlr;
            hw_rlr = iw.RLR;
            rvu_left = busy_accesses;
        } else {
            printf("RLR ignored\n");
        }
    }
}

IWDG_TypeDef *mock_iwdg(void)
{
    flush();
    if (pvu_left != 0 || rvu_left != 0) {
        printf("busy\n");
    }
    iw.SR = (pvu_left != 0 ? IWDG_SR_PVU : 0u) | (rvu_left != 0 ? IWDG_SR_RVU : 0u);
    iw.PR = shown_pr = pvu_left != 0 ? old_pr : hw_pr;
    iw.RLR = shown_rlr = rvu_left != 0 ? old_rlr : hw_rlr;
    if (pvu_left > 0) {
        pvu_left--;
    }
    if (rvu_left > 0) {
        rvu_left--;
    }
    return &iw;
}

TIM_TypeDef *mock_tim14(void) { abort(); }
TIM_TypeDef *mock_other_timer(void) { abort(); }
RCC_TypeDef *mock_rcc(void) { abort(); }

uint32_t wlj_now_ms(void)
{
    if (!have_first) {
        have_first = 1;
        first_ms = fake_ms;
    }
    printf("now %u\n", fake_ms);
    last_ms = fake_ms;
    return fake_ms++;
}

void wlj_safe_outputs(void) { printf("safe\n"); }

void mock_enable_irq(void) {}

void mock_disable_irq(void)
{
    printf("irq off\n");
    longjmp(halted, 1);
}

int main(int argc, char **argv)
{
    iw.KR = SENTINEL;
    hw_pr = old_pr = 0u;       /* RM0454 Rev 5 Sec.21.4.2: PR resets to 0 */
    hw_rlr = old_rlr = 0xFFFu; /* Sec.21.4.3: RLR resets to 0xFFF */
    iw.PR = shown_pr = hw_pr;
    iw.RLR = shown_rlr = hw_rlr;
    fake_ms = 1000u;
    if (argc == 2 && strcmp(argv[1], "kick") == 0) {
        wlj_iwdg_kick();
        flush();
        return 0;
    }
    if (argc != 5 || strcmp(argv[1], "start") != 0) {
        fprintf(stderr, "usage: harness_iwdg start PR_TAKES RLR_TAKES BUSY | kick\n");
        return 2;
    }
    pr_takes = atoi(argv[2]);
    rlr_takes = atoi(argv[3]);
    busy_accesses = atol(argv[4]);
    if (setjmp(halted) == 0) {
        wlj_iwdg_start();
        flush();
        printf("STARTED\n");
    } else {
        flush();
        printf("REFUSED %u\n", have_first ? last_ms - first_ms : 0u);
    }
    return 0;
}
