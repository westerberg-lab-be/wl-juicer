/* firmware/platform/g030/fault.c -- every exception and interrupt but reset (plan 2026-11-07
 * Tasks 13 and 14; Task 13 review 1, M-1).
 *
 * A fault puts the outputs safe, then resets: wlj_safe_outputs(), then NVIC_SystemReset(). The
 * vendored startup's weak aliases send every handler to Default_Handler, an endless loop that
 * would hold the outputs as they were until the IWDG ended it, up to 76 ms later; these replace
 * all of them. The NMI is here as well as the HardFault because on this part it is raised by
 * hardware errors (a flash double-bit ECC error, RM0454 Rev 5 Sec.3.3.3; an SRAM parity error,
 * if the RAM_PARITY_CHECK option bit enables it, Sec.2.3), after which nothing the firmware
 * believes holds (but one, while the counter log mounts: NMI_Handler below, flash.c). The
 * reset re-runs start-up: safe outputs first, and a re-announcement before any arm (ruling
 * F-R12a: the first attempt after a reset never arms).
 *
 * No interrupt is enabled. Task 14's ADC and UART run by DMA and are polled (adc.c, uart.c);
 * SVC is never executed, PendSV and SysTick never pended or started. Task 13 review 1, M-1 asked
 * that the task that enables the first IRQ give every other one a handler like these; Task 14
 * enables none, and gives them one anyway: SVC, PendSV, SysTick and every IRQ the vendored
 * vector table names (startup_stm32g030xx.s) are wlj_unexpected_exception, so whatever raises
 * one, by a fault or a write that enables what nothing should, ends safe at once and not at the
 * IWDG. tests/test_firmware_platform.py holds every vector but the reset to a handler here.
 */
#include "safe.h"

#include "stm32g0xx.h"

void HardFault_Handler(void);
void NMI_Handler(void);
void wlj_unexpected_exception(void);

void HardFault_Handler(void)
{
    wlj_safe_outputs();
    NVIC_SystemReset();
}

/* One NMI returns: a double ECC error in the counter log while it mounts, which flash.c notes
 * for the mount to skip that slot as torn (a program cut by a power loss can leave one, and a
 * reset would only read it again). Every other NMI is the reset below. */
void NMI_Handler(void)
{
    if (wlj_flash_ecc_nmi()) {
        return;
    }
    wlj_safe_outputs();
    NVIC_SystemReset();
}

void wlj_unexpected_exception(void)
{
    wlj_safe_outputs();
    NVIC_SystemReset();
}

#define WLJ_UNEXPECTED(name) \
    void name(void);         \
    void name(void) __attribute__((alias("wlj_unexpected_exception")));

WLJ_UNEXPECTED(SVC_Handler)
WLJ_UNEXPECTED(PendSV_Handler)
WLJ_UNEXPECTED(SysTick_Handler)
WLJ_UNEXPECTED(WWDG_IRQHandler)
WLJ_UNEXPECTED(RTC_TAMP_IRQHandler)
WLJ_UNEXPECTED(FLASH_IRQHandler)
WLJ_UNEXPECTED(RCC_IRQHandler)
WLJ_UNEXPECTED(EXTI0_1_IRQHandler)
WLJ_UNEXPECTED(EXTI2_3_IRQHandler)
WLJ_UNEXPECTED(EXTI4_15_IRQHandler)
WLJ_UNEXPECTED(DMA1_Channel1_IRQHandler)
WLJ_UNEXPECTED(DMA1_Channel2_3_IRQHandler)
WLJ_UNEXPECTED(DMA1_Ch4_5_DMAMUX1_OVR_IRQHandler)
WLJ_UNEXPECTED(ADC1_IRQHandler)
WLJ_UNEXPECTED(TIM1_BRK_UP_TRG_COM_IRQHandler)
WLJ_UNEXPECTED(TIM1_CC_IRQHandler)
WLJ_UNEXPECTED(TIM3_IRQHandler)
WLJ_UNEXPECTED(TIM14_IRQHandler)
WLJ_UNEXPECTED(TIM16_IRQHandler)
WLJ_UNEXPECTED(TIM17_IRQHandler)
WLJ_UNEXPECTED(I2C1_IRQHandler)
WLJ_UNEXPECTED(I2C2_IRQHandler)
WLJ_UNEXPECTED(SPI1_IRQHandler)
WLJ_UNEXPECTED(SPI2_IRQHandler)
WLJ_UNEXPECTED(USART1_IRQHandler)
WLJ_UNEXPECTED(USART2_IRQHandler)
