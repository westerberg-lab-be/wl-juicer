/* firmware/platform/g030/safe.c -- the outputs' safe state (plan 2026-11-07 Task 13).
 *
 * Direct register access (R4). Until this runs, every pin is an analog input (DS12991 Rev 6
 * Table 11 note: "Upon reset, all I/Os are set as analog inputs"; RM0454 Rev 5 Sec.6.4.1,
 * GPIOx_MODER resets to 0xEBFF FFFF on port A and 0xFFFF FFFF elsewhere) and each output's
 * 100 k pull-down on the sensors sheet sets its net's idle level: ARM_SW LOW; and R223 on the drive sheet
 * holds MOTOR_CUT_MCU LOW, which cuts nothing. The levels below are those same idle levels, now driven,
 * but for the motor's cut when the word kept over the last reset asks for it (kept.c). In
 * WLJ_DEBUG builds the bench toggle, PD0, is driven LOW as well; in a release build it stays analog.
 */
#include "safe.h"
#include "wlj_build_id.h" /* WLJ_DEBUG */

#include "stm32g0xx.h"

/* MODER: two bits per pin, 01 general-purpose output. */
static uint32_t moder_output(uint32_t moder, uint32_t pins)
{
    for (uint32_t pin = 0u; pin < 16u; ++pin) {
        if (pins & (1u << pin)) {
            moder = (moder & ~(3u << (2u * pin))) | (1u << (2u * pin));
        }
    }
    return moder;
}

/* PUPDR: two bits per pin, 00 no pull. */
static uint32_t pupdr_none(uint32_t pupdr, uint32_t pins)
{
    for (uint32_t pin = 0u; pin < 16u; ++pin) {
        if (pins & (1u << pin)) {
            pupdr &= ~(3u << (2u * pin));
        }
    }
    return pupdr;
}

static void drive(GPIO_TypeDef *port, uint32_t pins, bool high)
{
    uint32_t data = high ? pins : pins << 16;
    port->BSRR = data;                        /* data first */
    port->OTYPER &= ~pins;                    /* push-pull */
    port->PUPDR = pupdr_none(port->PUPDR, pins);
    port->MODER = moder_output(port->MODER, pins);
    port->BSRR = data;                        /* and again, whatever ran in between */
}

static void drive_low(GPIO_TypeDef *port, uint32_t pins) { drive(port, pins, false); }

void wlj_safe_outputs(void)
{
    RCC->IOPENR |= RCC_IOPENR_GPIOAEN | RCC_IOPENR_GPIOBEN;
    (void)RCC->IOPENR; /* the enable takes effect before the first GPIO access */
    drive_low(GPIOB, WLJ_PB_ARM_SW_MCU | WLJ_PB_CFG_PULSE_MCU | WLJ_PB_QUIET_SW_MCU |
                         WLJ_PB_QUEUE_OVERFLOW_CLR_N_MCU);
    drive(GPIOB, WLJ_PB_MOTOR_CUT_MCU, wlj_kept_cut());
    drive_low(GPIOA, WLJ_PA_PRESET_CLK_MCU | WLJ_PA_PRESET_LOAD_MCU);
#if WLJ_DEBUG
    /* The bench toggle (pins.h, TP_BENCH_MCU): port D carries no safety output, and a release
     * build never makes PD0 an output. */
    RCC->IOPENR |= RCC_IOPENR_GPIODEN;
    (void)RCC->IOPENR;
    drive_low(GPIOD, WLJ_PD_TP_BENCH_MCU);
#endif
}
