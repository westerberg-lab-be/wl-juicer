/* tests/platform_host/harness_time.c -- firmware/platform/g030/time.c against a model of TIM14
 * (RM0454 Rev 5 Sec.20, the general-purpose timers TIM14/16/17), for
 * tests/test_platform_host.py (Task 13 review 1, I-3).
 *
 *   harness_time init
 *   harness_time clock <total_ms> <max_gap_us> <seed>
 *   harness_time phase <tick_ms> <us into tick_ms to call at> <phase_us>
 *   harness_time into <tick_ms>:<us into tick_ms to call at>... (ascending in time; the us
 *                     may pass 1000; each tick_ms's own wlj_now_ms is called 50 us into it)
 *
 * The model runs on a 16 MHz cycle count. Every TIM14 access first moves the clock 32 cycles
 * (2 us, the cost of the access and the loop around it), then counts: with CEN set, the counter
 * steps once each (prescaler + 1) cycles and wraps past ARR. The prescaler in use is the one
 * latched by the last UG (or the last wrap), as the hardware's preload does; PSC resets to 0, so
 * a time base without its UG counts 32 times fast until its first wrap. Any other timer is
 * recorded as used. Lines out:
 *
 *   init:  PSC <n> / ARR <n> / CR1 <n> / TIM14EN <0|1> / UG <times> / OTHER <accesses>
 *   clock: NOW <wlj_now_ms> EXPECT <whole ms of counts since wlj_time_init>
 *          SIM <whole ms of 16 MHz cycles since then> OTHER <accesses>
 *   phase: RET <0|1> AT_US <us of counts since wlj_time_init, at its last access> OTHER <n>
 *          MASKED <interrupts masked at the return: 0|1>
 *          POLL_MASKED <interrupts masked at the last TIM14 access: 0|1>
 *   into:  for each call to wlj_note_us_into: US <its return> AT_US <us of counts into tick_ms
 *          at its access> MAX <the one max it keeps over all the calls>
 *   or RUNAWAY, when a call makes more than 10 million TIM14 accesses.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

#define CYCLES_PER_ACCESS 32u
#define RUNAWAY_ACCESSES 10000000ul

static TIM_TypeDef t14;
static TIM_TypeDef other;
static RCC_TypeDef rcc;
static unsigned long long cycles, counted_to;
static unsigned long long unwrapped, presented; /* counts since CEN, and at the last access */
static unsigned long long base, base_cycles;     /* both at wlj_time_init's last access */
static unsigned long long presc_acc;
static uint32_t eff_psc, cnt, ug_times;
static unsigned long accesses, other_accesses;
static int masked, poll_masked;

static void count(void)
{
    unsigned long long elapsed = cycles - counted_to;
    counted_to = cycles;
    if ((t14.CR1 & TIM_CR1_CEN) == 0u) {
        return;
    }
    presc_acc += elapsed;
    unsigned long long steps = presc_acc / (eff_psc + 1u);
    presc_acc %= (eff_psc + 1u);
    unsigned long long period = (unsigned long long)t14.ARR + 1u;
    unsigned long long total = cnt + steps;
    if (total >= period) {
        eff_psc = t14.PSC;  /* the preload takes at the update event */
    }
    cnt = (uint32_t)(total % period);
    unwrapped += steps;
}

TIM_TypeDef *mock_tim14(void)
{
    if (++accesses > RUNAWAY_ACCESSES) {
        printf("RUNAWAY\n");
        exit(3);
    }
    count();
    if (t14.EGR & TIM_EGR_UG) {
        ug_times++;
        cnt = 0u;
        presc_acc = 0u;
        eff_psc = t14.PSC;
        t14.EGR = 0u;
    }
    cycles += CYCLES_PER_ACCESS;
    count();
    poll_masked = masked;
    t14.CNT = cnt;
    presented = unwrapped;
    return &t14;
}

TIM_TypeDef *mock_other_timer(void)
{
    other_accesses++;
    return &other;
}

RCC_TypeDef *mock_rcc(void) { return &rcc; }

void mock_disable_irq(void) { masked = 1; }
void mock_enable_irq(void) { masked = 0; }
void wlj_safe_outputs(void) {}

static void idle_us(unsigned long long us) { cycles += us * 16u; }

static unsigned long long us_since_base(void) { return (cycles - base_cycles) / 16u; }

int main(int argc, char **argv)
{
    if (argc < 2) {
        return 2;
    }
    wlj_time_init();
    base = presented;
    base_cycles = cycles;
    if (strcmp(argv[1], "init") == 0 && argc == 2) {
        printf("PSC %u\nARR %u\nCR1 %u\nTIM14EN %d\nUG %u\nOTHER %lu\n", t14.PSC, t14.ARR,
               t14.CR1, (rcc.APBENR2 & RCC_APBENR2_TIM14EN) != 0u, ug_times, other_accesses);
        return 0;
    }
    if (strcmp(argv[1], "clock") == 0 && argc == 5) {
        unsigned long long total_us = strtoull(argv[2], NULL, 10) * 1000u;
        unsigned long long max_gap = strtoull(argv[3], NULL, 10);
        srand((unsigned)atoi(argv[4]));
        uint32_t now = 0u;
        while (us_since_base() < total_us) {
            idle_us((unsigned long long)rand() % (max_gap + 1u));
            accesses = 0u;
            now = wlj_now_ms();
        }
        printf("NOW %u EXPECT %llu SIM %llu OTHER %lu\n", now, (presented - base) / 500u,
               us_since_base() / 1000u, other_accesses);
        return 0;
    }
    if (strcmp(argv[1], "into") == 0 && argc >= 3) {
        volatile uint32_t max = 0u;
        uint32_t ticked = 0xFFFFFFFFu;
        for (int i = 2; i < argc; i++) {
            char *colon;
            uint32_t tick = (uint32_t)strtoul(argv[i], &colon, 10);
            unsigned long long at =
                (unsigned long long)tick * 1000u + strtoull(colon + 1, NULL, 10);
            if (tick != ticked) {     /* the pass's own wlj_now_ms, as main.c's loop calls it */
                idle_us((unsigned long long)tick * 1000u + 50u - us_since_base());
                if (wlj_now_ms() != tick) {
                    printf("SETUP\n");
                    return 4;
                }
                ticked = tick;
            }
            if (at > us_since_base()) {
                idle_us(at - us_since_base());
            }
            uint32_t us = wlj_note_us_into(&max, tick);
            printf("US %u AT_US %llu MAX %u\n", us, (presented - base) * 2u - tick * 1000u,
                   max);
        }
        return 0;
    }
    if (strcmp(argv[1], "phase") == 0 && argc == 5) {
        uint32_t tick = (uint32_t)strtoul(argv[2], NULL, 10);
        unsigned long long start_us = (unsigned long long)tick * 1000u + strtoull(argv[3], NULL, 10);
        uint32_t phase = (uint32_t)strtoul(argv[4], NULL, 10);
        /* the pass begins 50 us into its millisecond, as main.c's first wlj_now_ms sees it */
        idle_us((unsigned long long)tick * 1000u + 50u - us_since_base());
        if (wlj_now_ms() != tick) {
            printf("SETUP\n");
            return 4;
        }
        if (start_us > us_since_base()) {
            idle_us(start_us - us_since_base());
        }
        accesses = 0u;
        bool on_phase = wlj_wait_for_phase(tick, phase);
        printf("RET %d AT_US %llu OTHER %lu MASKED %d POLL_MASKED %d\n", on_phase,
               (presented - base) * 2u, other_accesses, masked, poll_masked);
        return 0;
    }
    return 2;
}
