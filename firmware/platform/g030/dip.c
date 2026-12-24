/* firmware/platform/g030/dip.c -- the DIP preset's shift-in (plan 2026-11-07 Task 14).
 *
 * Two cascaded 74HC165 on the sequencer sheet hold the 16 DIP positions; the MCU reaches them
 * through three pins (pins.h): PRESET_LOAD_MCU (PA12) through ONE HCT04 stage to the 74HC165s'
 * active-LOW SH/~LD, so MCU 1 loads and MCU 0 (its idle, and wlj_safe_outputs' level) shifts;
 * PRESET_CLK_MCU (PA11) through TWO stages, non-inverting, a rising edge shifting; and
 * PRESET_DATA_MCU (PA6), the near stage's QH through a resistive down-shift, non-inverting
 * (gen_juicer_sensors.py _place_level_shifters(); wl_xreward/supervisor.py read_preset_steps,
 * which this follows step for step). Sample k, the k-th read of PRESET_DATA_MCU, is bit k of
 * the word returned; the core gives the samples their meaning (preset_from_samples), so no
 * bit order is decided here.
 *
 * THE SEQUENCE: PRESET_LOAD 1 then 0, then 16 rounds of sample, CLK 1, CLK 0. Each of the 34
 * phases is held at least 1 us (hold_1us below): after each edge, and so before each sample. (Until
 * Step 9u a third hold in each round, with nothing changed since the second, made it 50.) The
 * figures it is sized against, at VCC = 4.5 V over -40-125 C (the box runs 0-85 C, clock.c):
 *   - 74HC165, TI SCLS116H (December 2015), Sec.6.13 "Timing Requirements, SN74HC165" (p.9-10):
 *     tw (SH/LD low) >= 24 ns, tw (CLK high or low) >= 24 ns, tsu (SH/LD high before CLK up)
 *     >= 24 ns, tsu (data before SH/LD down) >= 30 ns; Sec.6.10 "Switching Characteristics,
 *     SN74HC165" (p.7): tpd SH/LD to QH and CLK to QH <= 45 ns.
 *   - 74HCT04, TI SCLS042F (October 2022), Sec.5.5 "Switching Characteristics" (p.5): tpd
 *     <= 30 ns, tt <= 22 ns a stage (the SN54 column, the widest).
 *   The sheet's 74HC165 and 74HCT04 carry Nexperia's datasheets (74HC_HCT165, 74HC_HCT04);
 *   Nexperia's server refused the fetch (HTTP 403) on 2026-12-07, so TI's equivalents are cited
 *   here, and the bench row (main plan Task 16) is the check on the parts fitted.
 *   The longest chain is an MCU edge, two HCT04 stages (2 x (30 + 22) ns), the 74HC165's 45 ns
 *   and the down-shift's RC into the pin (33 k || 47 k = 19.4 k, gen_juicer_sensors.py, against
 *   the pin's 5 pF, DS12991 Rev 6 Table 48: tau = 97 ns, 5 tau under 0.5 us): about 0.65 us
 *   from an edge to a settled sample, inside the 1 us before each sample. Every pulse width
 *   and set-up time above is under 50 ns, 20x inside 1 us.
 *
 * THE HOLD is a counted loop, not the time base (2 us a count, too coarse): 6 turns of
 * SUBS + BNE, 1 + 2 cycles a turn, the last BNE not taken (1): 17 cycles at least, plus the
 * MOVS that loads the count. HSI16 runs at most +1.55 % fast over 0-85 C (clock.c: 16.25 MHz),
 * so 17 cycles are >= 1.046 us. The Cortex-M0+ executes these at fixed cycle counts from
 * zero-wait-state flash (Arm Cortex-M0+ TRM, instruction summary; RM0454 Rev 5 Table 10), so the
 * cycle count firmware/tools/wcet.py bounds is also the shortest time: the 34 holds are in
 * the static bound itself, 34 x 18 = 612 cycles of it.
 *
 * Its cost in the pass is about 50 us, before the write (wlj_read_raw, io.c): the brief's ruling
 * F-R25 lever (b), moving it into the tail after the kick, is not used (Task 14 report): lever
 * (a) left the 1.5x margin on both sides with it here, where the policy half sees the DIP as it
 * is this millisecond.
 */
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_PRESET_LOAD_MCU == WLJ_PORT_A && WLJ_PORT_PRESET_CLK_MCU == WLJ_PORT_A &&
                   WLJ_PORT_PRESET_DATA_MCU == WLJ_PORT_A,
               "dip.c drives and reads the three preset pins on GPIOA");

#define WLJ_DIP_HOLD_TURNS 6u   /* 6 x SUBS + 5 x taken BNE + 1 untaken = 17 cycles */
#define WLJ_DIP_SAMPLES 16u

#if defined(__thumb__)
__attribute__((always_inline)) static inline void hold_1us(void)
{
    uint32_t n = WLJ_DIP_HOLD_TURNS;
    /* Thumb-1 inline assembly is in divided syntax: SUB with an immediate is SUBS. The memory
     * clobber keeps the compiler from moving a GPIO access across the hold. */
    __asm volatile("1:\n\tsub %0, #1\n\tbne 1b" : "+l"(n) : : "cc", "memory");
}
#else
/* The host build (tests/test_firmware_platform.py): the harness's model of the 74HC165s counts
 * the holds between the pins' edges and samples. */
void wlj_host_hold_1us(void);
static void hold_1us(void)
{
    wlj_host_hold_1us();
}
#endif

uint16_t wlj_dip_shift_in(void)
{
    uint32_t samples = 0u;
    GPIOA->BSRR = WLJ_BIT(PRESET_LOAD_MCU);   /* ~PL LOW: the DIP positions load */
    hold_1us();
    GPIOA->BRR = WLJ_BIT(PRESET_LOAD_MCU);    /* ~PL HIGH: shift mode; QH shows the first bit */
    hold_1us();
    for (uint32_t k = 0u; k < WLJ_DIP_SAMPLES; ++k) {
        samples |= ((GPIOA->IDR >> WLJ_PIN_PRESET_DATA_MCU) & 1u) << k;
        GPIOA->BSRR = WLJ_BIT(PRESET_CLK_MCU); /* rising edge: shift */
        hold_1us();
        GPIOA->BRR = WLJ_BIT(PRESET_CLK_MCU);
        hold_1us();                           /* 2 us since the shift: QH settled */
    }
    return (uint16_t)samples;
}
