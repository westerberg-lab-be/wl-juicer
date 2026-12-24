/* firmware/platform/g030/io.c -- the pins' modes, the read and the write (plan 2026-11-07
 * Task 14).
 *
 * No meaning is given to any level here: wlj_read_raw passes levels and counts, field for field
 * as wl_xreward/supervisor.py's RawInputs, and wlj_write_out drives the three levels the core
 * computed. The core decides (tests/test_firmware_platform.py holds the platform to calling
 * nothing of the core's but wlj_init, wlj_tick_policy and wlj_report_step).
 *
 * THE READ (wlj_read_raw), the first step of the pass:
 *   1. the DIP's 16 samples (dip.c, about 70 us of 1 us phases);
 *   2. the ADC's four results from the previous pass's sequence, and the next sequence started
 *      (adc.c: no conversion is waited on here; the readings are one pass old);
 *   3. the STEP counter's 16 bits (step.c), and AFTER IT the request counter's (request.c). A
 *      request is counted before the dose it starts takes its first step, so read in this order
 *      a dose's steps never appear without its request, which the dose limit rests on (Step 9u;
 *      wlj_core.h, wlj_raw_t). Do not swap them, and leave both before the gate: the limit judges
 *      steps only while the gate read here, later, is open;
 *   4. GPIOA and GPIOB's input levels, one read each, last: the gate (ARM_GATE_TAP_MCU, PB14) is
 *      sampled here, as close to the tick as the read allows. In WLJ_DEBUG builds the bench pin
 *      (TP_BENCH_MCU, PD0) toggles at this sample and at the kick (main.c), so the analyser
 *      times gate-sample-to-kick (the parent spec's Sec.12 rows for firmware Task 13).
 * Its own function, kept by the linker (noinline), so firmware/tools/wcet.py bounds it with the
 * policy half (Task 13 review 1, I-2). The GPIO ports sit on the Cortex-M0+'s IOPORT, not
 * behind the APB bridge (RM0454 Rev 5 Sec.2.1, Figure 1); TIM1, TIM3, the ADC and USART2 are on the
 * APB, the DMA on the AHB.
 *
 * THE WRITE (wlj_write_out): ARM_SW_MCU, CFG_PULSE_MCU, QUEUE_OVERFLOW_CLR_N_MCU and MOTOR_CUT_MCU in
 * one BSRR store (set in bits 0-15, reset in 16-31), so ARM and CFG never change apart (main.c).
 * QUIET_SW_MCU is not written: it stays at wlj_safe_outputs' 0 (the QUIET path is deferred with
 * the ABD05).
 */
#include <stdbool.h>
#include <stdint.h>

#include "pins.h"
#include "safe.h"
#include "wlj_build_id.h" /* WLJ_DEBUG */
#include "wlj_core.h"

#include "stm32g0xx.h"

/* safe.h's output masks and pins.h are one table. */
_Static_assert(WLJ_PB_ARM_SW_MCU == WLJ_BIT(ARM_SW_MCU) && WLJ_PORT_ARM_SW_MCU == WLJ_PORT_B,
               "ARM_SW_MCU");
_Static_assert(WLJ_PB_QUIET_SW_MCU == WLJ_BIT(QUIET_SW_MCU) && WLJ_PORT_QUIET_SW_MCU == WLJ_PORT_B,
               "QUIET_SW_MCU");
_Static_assert(WLJ_PB_QUEUE_OVERFLOW_CLR_N_MCU == WLJ_BIT(QUEUE_OVERFLOW_CLR_N_MCU) &&
                   WLJ_PORT_QUEUE_OVERFLOW_CLR_N_MCU == WLJ_PORT_B,
               "QUEUE_OVERFLOW_CLR_N_MCU");
_Static_assert(WLJ_PB_CFG_PULSE_MCU == WLJ_BIT(CFG_PULSE_MCU) && WLJ_PORT_CFG_PULSE_MCU == WLJ_PORT_B,
               "CFG_PULSE_MCU");
_Static_assert(WLJ_PB_MOTOR_CUT_MCU == WLJ_BIT(MOTOR_CUT_MCU) && WLJ_PORT_MOTOR_CUT_MCU == WLJ_PORT_B,
               "MOTOR_CUT_MCU");
_Static_assert(WLJ_PA_PRESET_CLK_MCU == WLJ_BIT(PRESET_CLK_MCU) &&
                   WLJ_PORT_PRESET_CLK_MCU == WLJ_PORT_A,
               "PRESET_CLK_MCU");
_Static_assert(WLJ_PA_PRESET_LOAD_MCU == WLJ_BIT(PRESET_LOAD_MCU) &&
                   WLJ_PORT_PRESET_LOAD_MCU == WLJ_PORT_A,
               "PRESET_LOAD_MCU");
_Static_assert(WLJ_PD_TP_BENCH_MCU == WLJ_BIT(TP_BENCH_MCU) && WLJ_PORT_TP_BENCH_MCU == WLJ_PORT_D,
               "TP_BENCH_MCU");
_Static_assert(WLJ_PORT_ABD_OUT_MCU == WLJ_PORT_A && WLJ_PORT_FLOAT_RAW == WLJ_PORT_A &&
                   WLJ_PORT_AIR_SENSOR_BYPASS == WLJ_PORT_A,
               "the ABD05 and float/bypass inputs are on GPIOA");
_Static_assert(WLJ_PORT_ARM_GATE_TAP_MCU == WLJ_PORT_B && WLJ_PORT_TUBE_RESET_N == WLJ_PORT_B &&
                   WLJ_PORT_QUEUE_OVERFLOW_MCU == WLJ_PORT_B,
               "the gate, the button and the overflow latch are on GPIOB");

/* ---- the modes ------------------------------------------------------------------------- */
typedef struct {
    uint8_t port, pin, mode, af, pull;
} wlj_pin_t;

#define WLJ_PIN_ROW(net, port, pin, mode, af, fn, pull) \
    {WLJ_PORT_##port, (pin), WLJ_MODE_##mode, (af), WLJ_PULL_##pull},
static const wlj_pin_t pins[] = {WLJ_PINS(WLJ_PIN_ROW)};
#undef WLJ_PIN_ROW

/* Ports A, B and D: no row is on port C (tests/test_firmware_platform.py). */
static GPIO_TypeDef *gpio(uint32_t port)
{
    return port == WLJ_PORT_A ? GPIOA : port == WLJ_PORT_B ? GPIOB : GPIOD;
}

/* Every IN, AF and ANALOG row, after wlj_safe_outputs and after the peripherals the AF pins
 * feed are set up (main.c), so PA2 idles HIGH from the transmitter and PD2's edges reach a
 * counter already at 0. The OUT rows are safe.c's; the SWD rows stay at reset. */
void wlj_pins_init(void)
{
    RCC->IOPENR |= RCC_IOPENR_GPIOAEN | RCC_IOPENR_GPIOBEN | RCC_IOPENR_GPIODEN;
    (void)RCC->IOPENR;
    for (uint32_t k = 0u; k < sizeof pins / sizeof pins[0]; ++k) {
        const wlj_pin_t *p = &pins[k];
        bool swd = p->port == WLJ_PORT_A && (p->pin == WLJ_PIN_MCU_SWDIO ||
                                             p->pin == WLJ_PIN_MCU_SWCLK);
        if (p->mode == WLJ_MODE_OUT || swd) {
            continue;
        }
        GPIO_TypeDef *g = gpio(p->port);
        uint32_t two = 2u * p->pin;
        g->PUPDR = (g->PUPDR & ~(3u << two)) | ((uint32_t)p->pull << two);
        if (p->mode == WLJ_MODE_AF) {
            uint32_t four = 4u * (p->pin & 7u);
            g->AFR[p->pin >> 3] = (g->AFR[p->pin >> 3] & ~(0xFu << four)) |
                                  ((uint32_t)p->af << four);
        }
        g->MODER = (g->MODER & ~(3u << two)) | ((uint32_t)p->mode << two);
    }
}

/* ---- the bench toggle ------------------------------------------------------------------ */
void wlj_bench_toggle(void)
{
#if WLJ_DEBUG
    GPIOD->BSRR = (GPIOD->ODR & WLJ_BIT(TP_BENCH_MCU)) != 0u ? WLJ_BIT(TP_BENCH_MCU) << 16
                                                            : WLJ_BIT(TP_BENCH_MCU);
#endif
}

/* ---- the read and the write ------------------------------------------------------------ */
static uint8_t level(uint32_t idr, uint32_t pin)
{
    return (uint8_t)((idr >> pin) & 1u);
}

__attribute__((noinline)) /* its own function, so firmware/tools/wcet.py bounds it */
void wlj_read_raw(wlj_raw_t *r)
{
    r->preset_samples = wlj_dip_shift_in();
    wlj_adc_take(r);
    r->step_count = wlj_step_count();
    r->request_count = wlj_request_count();   /* after STEP: see THE READ, 3 */
    uint32_t a = GPIOA->IDR;
    uint32_t b = GPIOB->IDR;                  /* the gate's sample */
#if WLJ_DEBUG
    wlj_bench_toggle();
#endif
    r->abd_out = level(a, WLJ_PIN_ABD_OUT_MCU);
    r->float_sw = level(a, WLJ_PIN_FLOAT_RAW);
    r->bypass = level(a, WLJ_PIN_AIR_SENSOR_BYPASS);
    r->gate = level(b, WLJ_PIN_ARM_GATE_TAP_MCU);
    r->tube_button = level(b, WLJ_PIN_TUBE_RESET_N);
    r->queue_overflow = level(b, WLJ_PIN_QUEUE_OVERFLOW_MCU);
}

#define WLJ_OUT_PINS (WLJ_BIT(ARM_SW_MCU) | WLJ_BIT(CFG_PULSE_MCU) | \
                      WLJ_BIT(QUEUE_OVERFLOW_CLR_N_MCU) | WLJ_BIT(MOTOR_CUT_MCU))

void wlj_write_out(const wlj_out_t *o)
{
    /* Every level is 0 or 1 (wlj_levels.c). All four are reset, and those that are 1 set: "If both BSx
     * and BRx are set, BSx has priority" (RM0454 Rev 6 Sec.6.5.7), so a pin that stays HIGH does. */
    GPIOB->BSRR = WLJ_OUT_PINS << 16 | (uint32_t)o->arm_sw_mcu << WLJ_PIN_ARM_SW_MCU
                  | (uint32_t)o->cfg_pulse_mcu << WLJ_PIN_CFG_PULSE_MCU
                  | (uint32_t)o->overflow_clr_mcu << WLJ_PIN_QUEUE_OVERFLOW_CLR_N_MCU
                  | (uint32_t)o->motor_cut_mcu << WLJ_PIN_MOTOR_CUT_MCU;
}
