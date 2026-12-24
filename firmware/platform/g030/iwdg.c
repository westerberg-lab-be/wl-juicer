/* firmware/platform/g030/iwdg.c -- the independent watchdog (plan 2026-11-07 Task 13; ruling
 * F-R13b).
 *
 * Why it exists. While the box is armed, a gate closure that opens and closes inside one stall
 * between ticks is never read, and leaves a HIGH of its own width on the witness line: a Dose no
 * core rule can undo (Task 2 review 1, M-5). The gate must never go unread for more than
 * 103 ms, in any state, armed included (the shortest dose the 1 kHz design could certify; at Step
 * 9n's 675 Hz it is 152.6 ms, and the bound is kept, now with 49.6 ms to spare). The platform alone closes it, by two rules (both MUST):
 *
 *   1. the longest gate-sample-to-kick, plus the IWDG timeout at the slowest LSI, plus one LSI
 *      period, stays under 103 ms (counted from the gate's sample in the read step, not from
 *      the tick: re-review 3, M3-1); and, since ruling R-L104 (the owner's "Shorten the
 *      watchdog", 2026-12-19), under 76.3 ms, the floor of the PURGE residual (main plan Step 9p
 *      fix round 1: a PURGE's gate closure a stalled MCU misses forges a dose from 76.3 ms);
 *   2. every kick-to-kick stays under the IWDG timeout at the fastest LSI, less one period.
 *
 * The figures (STM32G030 DS12991 Rev 6, confirmed for Task 13 Step 1):
 *   - LSI, Table 39 (p.56): 29.5-34 kHz at VDD(min)-3.6 V, TA -40-85 C (31.04-32.96 kHz at
 *     3.0 V, 30 C).
 *   - IWDG, Table 63 (p.74): at a 32 kHz LSI, PR 3 (/32) gives 1.0 ms at RL 0 and 4096 ms at
 *     RL 0xFFF, so timeout = 4 x 2^PR x (RL + 1) / f_LSI; "an uncertainty of one RC period".
 *   - Flash, Table 41 (p.57): page (2 KB) erase tERASE 22.0 typ, 40.0 ms max; 64-bit program
 *     tprog 85 typ, 125 us max. The persist pass (one wlj_log_append, possibly a rollover: one
 *     erase and up to five programs, Task 15) blocks for at most 40.625 ms (Task 4 review 1, H-1).
 *
 * PR = 3 (/32), RL = 66 (ruling R-L104; RL 69 until then, figures in brackets):
 *   timeout = 32 x 67 / 29.5 kHz = 72.68 ms (72.71 ms with the extra period) [75.93, 75.97],
 *             32 x 67 / 34.0 kHz = 63.06 ms (63.03 ms less the period) [65.88, 65.85].
 *   Rule 1: the kick comes right after the outputs are written (main.c: read, tick (the policy
 *     half), write, kick, report (the report step), persist), so gate-sample-to-kick is the
 *     read, the tick and the write:
 *     2.0 ms on the budgets tests/test_supervisor_abandon.py holds (read 1.0, tick 0.5,
 *     write 0.5). The gate is unread for at most 2.0 + 72.678 + 0.034 = 74.71 ms, 1.6 ms under
 *     the residual's 76.3 and 28 ms under 103 [77.97 ms at RL 69, inside the residual's band].
 *     So gate-sample-to-kick must stay under 76.3 - 72.71 = 3.59 ms; tests/test_firmware_build.py
 *     bounds it from the image (test_the_hand_pass_budget_covers_the_image).
 *   Rule 2: kick-to-kick is at most the persist's 40.625 ms of flash time plus the rest of one
 *     pass, so rule 2 holds while the rest stays under 63.03 - 40.625 = 22.40 ms [25.2 at RL 69,
 *     final review M-1]. Task 15 bounds it from the image
 *     (tests/test_firmware_build.py, test_a_persist_pass_keeps_kick_to_kick_inside_the_iwdg_
 *     window): the persist runs in main() after after_the_write, so from the kick: the rest of
 *     after_the_write, the append's CPU (wcet.py, its flash calls named) and its flash time at
 *     Table 41's maxima, a millisecond to the next phase, the next read, policy half and
 *     after_the_write, each with the bridge charge at 8 cycles: 43.74 ms, 1.441x under 63.03 ms
 *     [1.507x under 65.85 ms at RL 69] (re-review 1, N-1). Ruling R-L105 accepts the 1.44x:
 *     breaking rule 2 only resets the MCU (outputs safe, disarmed), no PR and RL reach 1.5x with
 *     rule 1 under 76.3 ms, and 19.3 ms are spare.
 *     The bench's kick-to-kick row (main-plan Task 16) replaces the figure.
 *   The window: RL 48-67 at /32 for the 45.625 ms pass the hand budget holds (its persist step
 *     counts the append's CPU, 2.0 ms, as well as its flash time: final review M-5), against the
 *     residual's 76.3 ms (48-92 against 103 ms before R-L104, with 69 in its middle), the budget
 *     test_the_iwdg_keeps_the_gate_read_within_the_m5_bound holds and
 *     tests/test_firmware_build.py holds to the image's 43.74 ms. 66 leaves rule 1 1.6 ms; 67
 *     would leave 0.5 ms.
 *   Do not move the kick after the persist: that puts the persist between the sample and the
 *     kick, 43.74 + 72.71 = 116.45 ms with RL 66 on the image's figures (118.3 ms on the hand
 *     budget's; one erase and five programs) [119.68 and 121.6 ms at RL 69].
 *
 * The reset values (RM0454 Rev 5 Sec.21.4.2-21.4.3, pp.639-640): IWDG_PR 0 (/4), IWDG_RLR
 * 0xFFF, a timeout of 4 x 4096 / 29.5 kHz = 555 ms. A PR or RLR write that did not take (one
 * without the 0x5555 key, which Sec.21.3.4 makes write-protect them) leaves those, and would
 * reopen M-5 silently. So this file checks, before the first tick, that its configuration took
 * effect (re-review 3, M3-2), and refuses to start if it did not. The update flags: IWDG_SR's
 * PVU and RVU are "reset by hardware when the ... update operation is completed in the VDD
 * voltage domain (takes up to five LSI cycles)" (Sec.21.4.4, p.641), 0.17 ms at 29.5 kHz; the
 * register read-back is valid only once they are clear (Sec.21.4.2, 21.4.3 notes). The wait is
 * bounded at 50 ms on the time base, which time.c starts before this.
 *
 * Once started, the IWDG cannot be stopped (Sec.21.3.1). DBG_IWDG_STOP (bit 12 of DBG_APB_FZ1,
 * 0x4001 5808, RM0454 Sec.29.10.3) freezes it while a debugger halts the core; the firmware
 * never sets it. OpenOCD's G0 configuration does, and the bit is reset only by a power-on reset,
 * not a system reset: the parent spec's Sec.12 watchdog row clears it on purpose.
 */
#include <stdbool.h>

#include "safe.h"
#include "wlj_build_id.h" /* WLJ_DEBUG_IWDG_NO_UNLOCK */

#include "stm32g0xx.h"

#define WLJ_IWDG_PR 3u   /* /32 */
#define WLJ_IWDG_RL 66u /* ruling R-L104, the owner's "Shorten the watchdog" (2026-12-19); 69u before it */
#define WLJ_IWDG_UPDATE_BOUND_MS 50u

/* Bench negative control only (WLJ_DEBUG_IWDG_LONG=1, which the Makefile allows only with
 * WLJ_DEBUG=1; Task 13 review 1, M-5): RL 92 is a timeout of 4 x 2^3 x 93 / f_LSI, 87.5 ms at
 * 34 kHz to 100.9 ms at 29.5 kHz, longer than the 74.71 ms the shipped RL 66 can take from the
 * gate's sample at most (rule 1; 77.97 ms at RL 69 before ruling R-L104), and the read-back
 * agrees with it. So the box arms, and the
 * deliberate hang must read over 78 ms on the analyser: a row that cannot tell this build from
 * the shipped one cannot tell a wrong timeout. */
#define WLJ_IWDG_RL_LONG 92u
#if WLJ_DEBUG_IWDG_LONG
#define WLJ_IWDG_RL_PROGRAMMED WLJ_IWDG_RL_LONG
#else
#define WLJ_IWDG_RL_PROGRAMMED WLJ_IWDG_RL
#endif

#define WLJ_IWDG_KEY_START 0xCCCCu
#define WLJ_IWDG_KEY_UNLOCK 0x5555u
#define WLJ_IWDG_KEY_RELOAD 0xAAAAu

/* Refuse to start: the outputs safe, then a halt that never kicks and never ticks. The IWDG,
 * already started, resets the MCU at whatever timeout it holds, and start-up tries again. The
 * box stays disarmed and sends no status line, so wl-xcon sees silence past 2500 ms and
 * reports it dead. It never arms on an unchecked watchdog. */
static void refuse_to_start(void)
{
    wlj_safe_outputs();
    __disable_irq();
    for (;;) {
    }
}

void wlj_iwdg_start(void)
{
    IWDG->KR = WLJ_IWDG_KEY_START;
#if WLJ_DEBUG_IWDG_NO_UNLOCK
    /* Bench negative control only (parent spec Sec.12, the deliberate-hang row): PR and RLR
     * stay write-protected, so the read-back below must refuse to start. */
#else
    IWDG->KR = WLJ_IWDG_KEY_UNLOCK;
#endif
    IWDG->PR = WLJ_IWDG_PR;
    IWDG->RLR = WLJ_IWDG_RL_PROGRAMMED;

    uint32_t since = wlj_now_ms();
    while ((IWDG->SR & (IWDG_SR_PVU | IWDG_SR_RVU)) != 0u) {
        if ((uint32_t)(wlj_now_ms() - since) >= WLJ_IWDG_UPDATE_BOUND_MS) {
            refuse_to_start();
        }
    }
    IWDG->KR = WLJ_IWDG_KEY_RELOAD;
    bool took = (IWDG->PR & IWDG_PR_PR) == WLJ_IWDG_PR &&
                (IWDG->RLR & IWDG_RLR_RL) == WLJ_IWDG_RL_PROGRAMMED;
    if (!took) {
        refuse_to_start();
    }
}

void wlj_iwdg_kick(void)
{
    IWDG->KR = WLJ_IWDG_KEY_RELOAD;
}
