/* tests/platform_host/stm32g0xx.h -- the device header firmware/platform/g030's iwdg.c and
 * time.c see when tests/test_platform_host.py compiles them for the host (Task 13 review 1,
 * I-3). It includes the vendored register map, so every bit name and register layout is the
 * real one, and then puts each peripheral the two files may touch behind a function the
 * harness writes: every `IWDG->X` or `TIM14->X` calls the model first, which records what was
 * written since the last access and presents what the hardware would return now. Every other
 * timer is one model that records any use at all, and __disable_irq() ends a refusal.
 *
 * An access through an address rather than these names (DBG_BASE + 8u, a TIM3 pointer built by
 * hand) is not intercepted: on the host it faults, and the test fails. */
#ifndef WLJ_TESTS_MOCK_STM32G0XX_H
#define WLJ_TESTS_MOCK_STM32G0XX_H

#include "stm32g030xx.h"

IWDG_TypeDef *mock_iwdg(void);
TIM_TypeDef *mock_tim14(void);
TIM_TypeDef *mock_other_timer(void);
RCC_TypeDef *mock_rcc(void);
void mock_disable_irq(void);

#undef IWDG
#undef TIM14
#undef TIM1
#undef TIM3
#undef TIM16
#undef TIM17
#undef RCC
#undef DBG
#define IWDG (mock_iwdg())
#define TIM14 (mock_tim14())
#define TIM1 (mock_other_timer())
#define TIM3 (mock_other_timer())
#define TIM16 (mock_other_timer())
#define TIM17 (mock_other_timer())
#define RCC (mock_rcc())
/* No DBG at all: a use does not compile. */
#define __disable_irq() mock_disable_irq()

#endif
