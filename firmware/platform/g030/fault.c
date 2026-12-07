/* firmware/platform/g030/fault.c -- HardFault and NMI (plan 2026-11-07 Task 13).
 *
 * A fault puts the outputs safe, then resets: wlj_safe_outputs(), then NVIC_SystemReset(). The
 * vendored startup's weak aliases send both to Default_Handler, an endless loop that would hold
 * the outputs as they were until the IWDG ended it, up to 76 ms later; these replace it. The
 * NMI is here as well as the HardFault because on this part it is raised by hardware errors
 * (a flash double-bit ECC error, RM0454 Rev 5 Sec.3.3.3; an SRAM parity error, if the
 * RAM_PARITY_CHECK option bit enables it, Sec.2.3), after which nothing the firmware believes
 * holds. The reset re-runs start-up: safe outputs first, and a
 * re-announcement before any arm (ruling F-R12a: the first attempt after a reset never arms).
 *
 * Every other exception and interrupt stays at Default_Handler: none is enabled, and SVC,
 * PendSV and SysTick are never raised. That, and its bound of one IWDG timeout, is accepted
 * only while no IRQ is enabled (Task 13 review 1, M-1): the task that enables the first one
 * (Task 14's UART) gives every exception and IRQ it does not use a handler like these.
 */
#include "safe.h"

#include "stm32g0xx.h"

void HardFault_Handler(void);
void NMI_Handler(void);

void HardFault_Handler(void)
{
    wlj_safe_outputs();
    NVIC_SystemReset();
}

void NMI_Handler(void)
{
    wlj_safe_outputs();
    NVIC_SystemReset();
}
