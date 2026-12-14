/* firmware/platform/g030/uart.c -- the status line out, TX only, by DMA (plan 2026-11-07
 * Task 14; Task 10; ruling F-R24).
 *
 * USART2 on PA2 (STATUS_TX_MCU, AF1; DS12991 Rev 6 Table 13, p.35), into the status fiber's
 * transmitter (Step 9o: U55's inverter, Q202, U207 HFBR-1414TZ; mark/idle = dark, space = lit).
 * 115200 baud, 8N1: BRR = 139 from PCLK 16 MHz, 115 108 baud, 0.08 % slow (clock.c), word
 * length 8 (CR1 M 00), no parity, one stop bit (CR2 STOP 00), all reset values. The
 * transmitter only: CR1 sets UE and TE and never RE, and no pin is given USART2_RX (pins.h: PA3
 * is ABD_OUT_MCU, an input). The line can only report.
 *
 * WHAT IT SENDS (ruling F-R24). The core's report step formats line.buf a chunk a pass
 * (WLJ_REPORT_CHUNK bytes), and buf[0..len-1] are final once written. Each pass, after the
 * report step, wlj_uart_send hands the bytes formatted since its last hand-off to DMA1 channel
 * 2, which moves them into USART2_TDR as TXE asks (RM0454 Rev 5 Sec.26.5.19, "Transmission using
 * DMA"); it starts a new block only when the last one is done (CNDTR 0), so it never waits and
 * never touches a channel mid-block. At 115 200 baud a 5-byte block leaves in 434 us, inside the
 * millisecond to the next pass, so the DMA keeps up with the formatting: the line is free a pass
 * after its last chunk, at most 45 ms after its tick (the longest line, 216 bytes since Task 15),
 * inside the 50 ms between lines (Task 6 review 1; tests/test_c_core_tick.py).
 *   wlj_uart_sent, before the report step, is the number of the line's bytes the DMA has taken
 * from buf: those handed off less the block's remainder (CNDTR). The core frees the line once
 * it is formatted and that reaches len, so buf is never rewritten while a byte of it is still to
 * be taken; the last byte or two may still be in TDR and the shift register, which buf no longer
 * holds. A new line begins with len 0 (wlj_line_begin), below the bytes handed off of the old one:
 * that is how this file sees it, and it starts counting again from 0. By then the old block is
 * done (CNDTR 0), or the core could not have freed the line.
 *   If the DMA never finishes a block, the line never frees and no further line is due: the box
 * goes silent, which wl-xcon reports as dead after 2500 ms. Nothing that decides ARM reads the
 * line.
 *
 * DMA. DMAMUX1 channel 1 serves DMA1 channel 2 (as adc.c's channel 0 serves channel 1) and
 * routes request line 53, USART2_TX (RM0454 Table 39). Each block: DMAT off, the channel
 * disabled, its address and count, TC cleared (Sec.26.5.19 step 6), the channel enabled, DMAT
 * on: the request is level (Figure 281: TXE "ignored by the DMA" once its count is spent), and
 * turning DMAT off and on again gives the re-enabled channel a fresh one either way. No
 * interrupt is enabled.
 */
#include <stddef.h>
#include <stdint.h>

#include "pins.h"
#include "safe.h"

#include "stm32g0xx.h"

_Static_assert(WLJ_PORT_STATUS_TX_MCU == WLJ_PORT_A && WLJ_PIN_STATUS_TX_MCU == 2,
               "STATUS_TX_MCU is PA2, USART2_TX on AF1");

#define WLJ_UART_BRR 139u            /* 16 MHz / 139 = 115 108 baud (clock.c) */
#define WLJ_UART_DMAREQ 53u          /* RM0454 Table 39: USART2_TX */
/* Memory to peripheral (DIR 1), bytes, memory incremented, medium priority. */
#define WLJ_UART_DMA_CCR (DMA_CCR_PL_0 | DMA_CCR_MINC | DMA_CCR_DIR)

static uint16_t handed; /* bytes of the current line handed to the DMA */

void wlj_uart_init(void)
{
    RCC->AHBENR |= RCC_AHBENR_DMA1EN;
    RCC->APBENR1 |= RCC_APBENR1_USART2EN;
    (void)RCC->APBENR1;
    USART2->CR1 = 0u;
    USART2->CR2 = 0u;
    USART2->CR3 = 0u;
    USART2->BRR = WLJ_UART_BRR;
    USART2->CR1 = USART_CR1_UE | USART_CR1_TE;   /* the transmitter only */
    DMA1_Channel2->CCR = WLJ_UART_DMA_CCR;
    DMA1_Channel2->CPAR = (uint32_t)(uintptr_t)&USART2->TDR;
    DMAMUX1_Channel1->CCR = WLJ_UART_DMAREQ;
    handed = 0u;
}

size_t wlj_uart_sent(const wlj_line_t *line)
{
    if (line->len < handed) {
        handed = 0u;                  /* a new line */
    }
    uint32_t left = DMA1_Channel2->CNDTR;
    return left < handed ? (size_t)(handed - left) : 0u;
}

void wlj_uart_send(const wlj_line_t *line)
{
    uint16_t len = line->len;
    if (len > handed && DMA1_Channel2->CNDTR == 0u) {
        USART2->CR3 = 0u;
        DMA1_Channel2->CCR = WLJ_UART_DMA_CCR;            /* disable */
        DMA1_Channel2->CMAR = (uint32_t)(uintptr_t)&line->buf[handed];
        DMA1_Channel2->CNDTR = (uint32_t)(len - handed);
        USART2->ICR = USART_ICR_TCCF;
        /* Task 14 review 1, M-4: line->buf is not volatile, and the core's stores to it must
         * reach SRAM before the channel can read it. Today a call into another translation unit
         * orders them; the barrier keeps that true under inlining or -flto. CMSIS's __DMB is
         * DMB with a "memory" clobber: a compiler barrier, and the processor's ordering of the
         * buffer's stores before the enable for any other bus master. */
        __DMB();
        DMA1_Channel2->CCR = WLJ_UART_DMA_CCR | DMA_CCR_EN;
        USART2->CR3 = USART_CR3_DMAT;
        handed = len;
    }
}
