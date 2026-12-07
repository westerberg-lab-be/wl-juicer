/* tests/platform_host/harness_uart.c -- firmware/platform/g030/uart.c against a model of DMA1
 * channel 2 and USART2, driven by a model of the core's line, for
 * tests/test_firmware_platform.py (plan 2026-11-07 Task 14; ruling F-R24).
 *
 *   harness_uart run <passes> <bytes the UART takes a pass> <line length> <passes between lines>
 *   harness_uart init
 *
 * The line: every <passes between lines> passes, if the line is idle, a new one begins (len 0)
 * and gains WLJ_REPORT_CHUNK bytes a pass, each byte a function of the line's number and its
 * index, until <line length>; it is freed once formatted and uart.c's `sent` has reached its
 * length, exactly as wlj_report_step does. Each pass: the policy half's begin, then
 * wlj_uart_sent, the step, wlj_uart_send, as main.c's tail; then a millisecond, in which the
 * DMA moves up to <bytes a pass> bytes from memory into the UART's output, each read from the
 * buffer at the moment it moves (so a byte overwritten before it left shows as a wrong byte).
 * The DMA moves only while its channel is enabled with a count left and USART2 has UE, TE and
 * DMAT; the model refuses a write to CMAR or CNDTR while the channel is enabled (RM0454 Rev 5
 * Sec.9.4.5). It also counts the enables not preceded, since the line's last byte was written, by
 * the barrier (__DMB, Task 14 review 1, M-4). Lines out:
 *
 *   run:  LINES <whole lines out> BYTES <bytes out> BAD <bytes that differ from their line's>
 *         OVERSENT <passes where `sent` exceeded the bytes moved of the line>
 *         MAXPASSES <most passes from a line's begin to its free> REFUSED <bad DMA writes>
 *         UNFENCED <enables with no barrier since the buffer was last written>
 *   init: CR1 <hex> CR2 <hex> CR3 <hex> BRR <n> DMAMUX1 <n> CPAR_IS_TDR <0|1> CCR <hex>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "safe.h"
#include "stm32g0xx.h"

static DMA_Channel_TypeDef ch;
static USART_TypeDef u;
static DMAMUX_Channel_TypeDef mux[2];
static RCC_TypeDef rcc;
static uint32_t shadow_cmar, shadow_cndtr, en;
static const char *ptr;          /* the channel's current memory address */
static uint32_t left;            /* its remaining count */
static unsigned long refused, unfenced;
static int fenced;

static void flush(void)
{
    if ((ch.CMAR != shadow_cmar || ch.CNDTR != shadow_cndtr) && en) {
        refused++;
    }
    if (ch.CNDTR != shadow_cndtr) {
        left = ch.CNDTR;
    }
    if (!en && (ch.CCR & DMA_CCR_EN)) {          /* enabled: latch the block */
        if (!fenced) {
            unfenced++;
        }
        /* CMAR holds the low 32 bits of a host address: the high ones are this image's own */
        ptr = (const char *)(((uintptr_t)&ch & ~(uintptr_t)0xFFFFFFFFu) | ch.CMAR);
        left = ch.CNDTR;
    }
    en = ch.CCR & DMA_CCR_EN;
    ch.CNDTR = left;
    shadow_cmar = ch.CMAR;
    shadow_cndtr = ch.CNDTR;
}

DMA_Channel_TypeDef *mock_dma(int c)
{
    if (c != 2) {
        refused++;
    }
    flush();
    return &ch;
}
USART_TypeDef *mock_usart2(void) { flush(); return &u; }
DMAMUX_Channel_TypeDef *mock_dmamux(int c) { return &mux[c & 1]; }
RCC_TypeDef *mock_rcc(void) { return &rcc; }
GPIO_TypeDef *mock_gpio(int p) { (void)p; refused++; return NULL; }
ADC_TypeDef *mock_adc(void) { refused++; return NULL; }
ADC_Common_TypeDef *mock_adc_common(void) { refused++; return NULL; }
void mock_dmb(void) { fenced = 1; }
void mock_disable_irq(void) {}
void mock_enable_irq(void) {}

static char expected(unsigned line_no, unsigned k) { return (char)('!' + (line_no * 7u + k) % 90u); }

int main(int argc, char **argv)
{
    wlj_uart_init();
    flush();
    if (argc == 2 && strcmp(argv[1], "init") == 0) {
        printf("CR1 %08X CR2 %08X CR3 %08X BRR %u DMAMUX1 %u CPAR_IS_TDR %d CCR %08X\n", u.CR1,
               u.CR2, u.CR3, u.BRR, mux[1].CCR, ch.CPAR == (uint32_t)(uintptr_t)&u.TDR, ch.CCR);
        return 0;
    }
    if (argc != 6 || strcmp(argv[1], "run") != 0) {
        return 2;
    }
    long passes = atol(argv[2]);
    unsigned rate = (unsigned)atoi(argv[3]);
    unsigned length = (unsigned)atoi(argv[4]);
    long spacing = atol(argv[5]);
    static wlj_line_t line;            /* zeroed: idle */
    unsigned line_no = 0, out_line = 0, out_k = 0;
    unsigned long lines = 0, bytes = 0, bad = 0, oversent = 0;
    unsigned moved_of_line = 0;        /* bytes the DMA has moved of the line now in buf */
    long begun = 0, maxpasses = 0, last_begin = -spacing;
    for (long pass = 0; pass < passes; pass++) {
        /* the policy half: a line is due every `spacing` passes, taken only when idle */
        if (line.phase == WLJ_LINE_IDLE && pass - last_begin >= spacing) {
            line.phase = WLJ_LINE_FORMATTING;
            line.len = 0;
            line_no++;
            begun = pass;
            last_begin = pass;
            moved_of_line = 0;
        }
        /* the tail */
        size_t sent = wlj_uart_sent(&line);
        if (sent > moved_of_line) {
            oversent++;
        }
        if (line.phase == WLJ_LINE_FORMATTING) {
            for (unsigned k = 0; k < WLJ_REPORT_CHUNK && line.len < length; k++) {
                line.buf[line.len] = expected(line_no, line.len);
                fenced = 0;
                line.len++;
            }
            if (line.len == length) {
                line.phase = WLJ_LINE_FORMATTED;
            }
        } else if (line.phase == WLJ_LINE_FORMATTED && sent >= line.len) {
            line.phase = WLJ_LINE_IDLE;
            if (pass - begun > maxpasses) {
                maxpasses = pass - begun;
            }
        }
        wlj_uart_send(&line);
        flush();
        /* a millisecond of the DMA and the UART */
        for (unsigned n = 0; n < rate; n++) {
            int on = en && left > 0u && (u.CR3 & USART_CR3_DMAT) &&
                     (u.CR1 & (USART_CR1_UE | USART_CR1_TE)) == (USART_CR1_UE | USART_CR1_TE);
            if (!on) {
                break;
            }
            char c = *ptr++;
            left--;
            ch.CNDTR = left;
            shadow_cndtr = left;
            moved_of_line++;
            bytes++;
            if (out_k == 0 && out_line == 0) {
                out_line = 1;
            }
            if (c != expected(out_line, out_k)) {
                bad++;
            }
            if (++out_k == length) {
                lines++;
                out_line++;
                out_k = 0;
            }
        }
    }
    printf("LINES %lu BYTES %lu BAD %lu OVERSENT %lu MAXPASSES %ld REFUSED %lu UNFENCED %lu\n",
           lines, bytes, bad, oversent, maxpasses, refused, unfenced);
    return 0;
}
