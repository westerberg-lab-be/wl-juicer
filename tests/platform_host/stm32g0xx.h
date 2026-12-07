/* tests/platform_host/stm32g0xx.h -- the device header firmware/platform/g030's iwdg.c and
 * time.c see when tests/test_platform_host.py compiles them for the host (Task 13 review 1,
 * I-3). It includes the vendored register map, so every bit name and register layout is the
 * real one, and then puts each peripheral the files may touch behind a function the
 * harness writes: every `IWDG->X` or `TIM14->X` calls the model first, which records what was
 * written since the last access and presents what the hardware would return now. Every other
 * timer is one model that records any use at all, __disable_irq() ends a refusal (iwdg.c) or
 * masks the model's interrupts (time.c), and __enable_irq() unmasks them.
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
void mock_enable_irq(void);
/* Task 14: io.c and dip.c (harness_io.c), uart.c (harness_uart.c), adc.c (harness_adc.c). */
GPIO_TypeDef *mock_gpio(int port);
ADC_TypeDef *mock_adc(void);
ADC_Common_TypeDef *mock_adc_common(void);
DMA_Channel_TypeDef *mock_dma(int channel);
DMAMUX_Channel_TypeDef *mock_dmamux(int channel);
USART_TypeDef *mock_usart2(void);
void mock_dmb(void);
const volatile uint16_t *mock_vrefint_cal(unsigned long address);
/* Task 15: flash.c (harness_flash.c). Its FLASH, the words it programs, the log's region its
 * ops read, and the barriers around an ECC NMI. */
FLASH_TypeDef *mock_flash(void);
volatile uint32_t *mock_flash_word(uint32_t addr);
extern uint8_t mock_flash_log_region[];
void mock_dsb(void);
void mock_isb(void);
#define WLJ_FLASH_WORD(addr) (*mock_flash_word(addr))
#define WLJ_FLASH_LOG_BASE ((const uint8_t *)mock_flash_log_region)
#define WLJ_VREFINT_CAL_PTR (mock_vrefint_cal(WLJ_VREFINT_CAL_ADDR))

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
#undef GPIOA
#undef GPIOB
#undef GPIOD
#undef ADC1
#undef ADC1_COMMON
#undef DMA1_Channel1
#undef DMA1_Channel2
#undef DMAMUX1_Channel0
#undef DMAMUX1_Channel1
#undef USART2
#define GPIOA (mock_gpio(0))
#define GPIOB (mock_gpio(1))
#define GPIOD (mock_gpio(3))
#define ADC1 (mock_adc())
#define ADC1_COMMON (mock_adc_common())
#define DMA1_Channel1 (mock_dma(1))
#define DMA1_Channel2 (mock_dma(2))
#define DMAMUX1_Channel0 (mock_dmamux(0))
#define DMAMUX1_Channel1 (mock_dmamux(1))
#define USART2 (mock_usart2())
#undef FLASH
#define FLASH (mock_flash())
/* No DBG at all: a use does not compile. */
#define __disable_irq() mock_disable_irq()
#define __enable_irq() mock_enable_irq()
/* uart.c's barrier before it enables the DMA (Task 14 review 1, M-4): harness_uart.c records it.
 * CMSIS's __DMB is a function; this name, defined after it, replaces its calls. */
#define __DMB() mock_dmb()
/* flash.c's barriers (Task 15): harness_flash.c delivers its model NMI at the DSB. */
#define __DSB() mock_dsb()
#define __ISB() mock_isb()

#endif
