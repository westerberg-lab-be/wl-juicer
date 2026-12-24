/* firmware/platform/g030/safe.h -- the outputs' safe state (plan 2026-11-07 Task 13).
 *
 * The supervisor has two authorities, and both only stop: withholding ARM, and cutting the motor's
 * current (Step 9u). wlj_safe_outputs() puts every MCU output at the level that asserts nothing,
 * from any state, but for a motor cut that is on, which stays on, and is the
 * first thing main() does, the first thing HardFault_Handler and NMI_Handler do, and what
 * iwdg.c does before it refuses to start.
 */
#ifndef WLJ_SAFE_H
#define WLJ_SAFE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "counter_log.h"
#include "wlj_core.h"

/* The output pins, from hardware/gen/gen_juicer_sensors.py _MCU_PIN_MAP (pads 19, 20, 21, 24
 * on port B; pads 33, 34 on port A with no remap, Task 8). Task 14's pins.h becomes the one
 * table of every net; until then these are the outputs this skeleton drives. */
#define WLJ_PB_ARM_SW_MCU (1u << 0)                /* PB0, pad 19 */
#define WLJ_PB_QUIET_SW_MCU (1u << 1)              /* PB1, pad 20 */
#define WLJ_PB_QUEUE_OVERFLOW_CLR_N_MCU (1u << 2)  /* PB2, pad 21 */
#define WLJ_PB_MOTOR_CUT_MCU (1u << 5)             /* PB5, pad 44 (Step 9u) */
#define WLJ_PB_CFG_PULSE_MCU (1u << 12)            /* PB12, pad 24 (ruling F-R18) */
#define WLJ_PA_PRESET_CLK_MCU (1u << 11)           /* PA11, pad 33 */
#define WLJ_PA_PRESET_LOAD_MCU (1u << 12)          /* PA12, pad 34 */
#define WLJ_PD_TP_BENCH_MCU (1u << 0)              /* PD0, pad 38: WLJ_DEBUG builds only */

/* ARM_SW_MCU 0 (ARM_SW LOW, disarmed), CFG_PULSE_MCU 0 (CFG_PULSE HIGH, through one HCT04
 * stage), QUIET_SW_MCU 0 (not forcing quiet), QUEUE_OVERFLOW_CLR_N_MCU 0 (CLR_N HIGH, not
 * clearing), PRESET_CLK_MCU 0 and PRESET_LOAD_MCU 0 (PRESET_CLK LOW, PRESET_LOAD HIGH: the
 * 74HC165's idle); MOTOR_CUT_MCU 0 (Q203 off, the motor has its current), or 1 if the word kept over
 * the last reset says the motor is cut (kept.c); and in WLJ_DEBUG builds only, the bench toggle TP_BENCH_MCU 0 (in a release
 * build PD0 stays the analog input it is at reset). Each pin's output data is written before its mode becomes output, so no
 * pin ever drives another level on the way. Safe to call at any time, from any context. */
void wlj_safe_outputs(void);

/* Every other platform function, for main.c. pins.h is the one table of every net; these masks
 * are the outputs safe.c drives, and io.c asserts that the two agree. */
void wlj_clock_init(void);
void wlj_time_init(void);
uint32_t wlj_now_ms(void);
/* Spin until just past `phase_us` microseconds into millisecond `tick_ms` (2 us resolution).
 * true if it got there by waiting, so the return is within one poll of the phase; false if the
 * caller arrived after the phase, or after tick_ms, and it returned at once. It returns with
 * interrupts masked, from its last poll on (Task 13 review 1, M-3): the caller writes the
 * outputs and then unmasks them, so no interrupt can fall between the poll and the edge. */
bool wlj_wait_for_phase(uint32_t tick_ms, uint32_t phase_us);
uint32_t wlj_note_us_into(volatile uint32_t *max, uint32_t tick_ms);
void wlj_iwdg_start(void);
void wlj_iwdg_kick(void);

/* Task 14: the pins and the peripherals (io.c, dip.c, step.c, request.c, adc.c, uart.c). */
void wlj_pins_init(void);
void wlj_step_init(void);
uint16_t wlj_step_count(void);
/* Step 9u: REWARD_IN's rising edges, counted by TIM1. */
void wlj_request_init(void);
uint16_t wlj_request_count(void);
/* Starts the ADC and its first sequence; returns VREFINT_CAL (DS12991 Rev 6 Table 6). */
uint16_t wlj_adc_init(void);
/* The previous pass's four conversions into r (0 each unless fresh); starts the next. */
void wlj_adc_take(wlj_raw_t *r);
uint16_t wlj_dip_shift_in(void);
void wlj_uart_init(void);
/* The bytes of `line` the DMA has taken from its buffer; call before wlj_report_step. */
size_t wlj_uart_sent(const wlj_line_t *line);
/* Hands the bytes formatted since the last call to the DMA, if its last block is done. */
void wlj_uart_send(const wlj_line_t *line);
/* The read: levels, the DIP's samples, the conversions, the STEP count; the gate last. */
void wlj_read_raw(wlj_raw_t *r);
/* ARM_SW_MCU, CFG_PULSE_MCU, QUEUE_OVERFLOW_CLR_N_MCU and MOTOR_CUT_MCU in one BSRR store. */
void wlj_write_out(const wlj_out_t *o);
/* WLJ_DEBUG builds: PD0 changes level; a release build: nothing. */
void wlj_bench_toggle(void);

/* Step 9u: the word kept over an MCU reset (kept.c). wlj_kept_at_reset is called once, at start-up, and
 * gives the last run's word, or 0 after a power-up; wlj_keep writes it, every pass; wlj_kept_cut is
 * whether it says the motor is cut. */
uint32_t wlj_kept_at_reset(void);
void wlj_keep(uint32_t word);
bool wlj_kept_cut(void);

/* Task 15: the counter log's flash (flash.c). The two operations are the log's wlj_flash_ops_t
 * and are called through it alone; main.c mounts the log through wlj_flash_log_mount and appends
 * with wlj_log_append. */
int wlj_flash_erase_page(void *ctx, uint32_t addr);
int wlj_flash_program64(void *ctx, uint32_t addr, uint64_t v);
bool wlj_flash_read_failed(void *ctx, uint32_t addr);
/* NMI_Handler's question: true if this NMI was a double ECC error in the log while it mounts,
 * now noted and cleared, so the handler returns. */
bool wlj_flash_ecc_nmi(void);
int wlj_flash_log_mount(wlj_log_t *log, wlj_log_contents_t *out);

#endif /* WLJ_SAFE_H */
