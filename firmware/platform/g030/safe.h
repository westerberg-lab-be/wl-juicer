/* firmware/platform/g030/safe.h -- the outputs' safe state (plan 2026-11-07 Task 13).
 *
 * The supervisor's one authority is withholding ARM. wlj_safe_outputs() puts every MCU output
 * the sensors sheet up-shifts at the level that asserts nothing, from any state, and is the
 * first thing main() does, the first thing HardFault_Handler and NMI_Handler do, and what
 * iwdg.c does before it refuses to start.
 */
#ifndef WLJ_SAFE_H
#define WLJ_SAFE_H

#include <stdbool.h>
#include <stdint.h>

/* The output pins, from hardware/gen/gen_juicer_sensors.py _MCU_PIN_MAP (pads 19, 20, 21, 24
 * on port B; pads 33, 34 on port A with no remap, Task 8). Task 14's pins.h becomes the one
 * table of every net; until then these are the outputs this skeleton drives. */
#define WLJ_PB_ARM_SW_MCU (1u << 0)                /* PB0, pad 19 */
#define WLJ_PB_QUIET_SW_MCU (1u << 1)              /* PB1, pad 20 */
#define WLJ_PB_QUEUE_OVERFLOW_CLR_N_MCU (1u << 2)  /* PB2, pad 21 */
#define WLJ_PB_CFG_PULSE_MCU (1u << 12)            /* PB12, pad 24 (ruling F-R18) */
#define WLJ_PA_PRESET_CLK_MCU (1u << 11)           /* PA11, pad 33 */
#define WLJ_PA_PRESET_LOAD_MCU (1u << 12)          /* PA12, pad 34 */

/* ARM_SW_MCU 0 (ARM_SW LOW, disarmed), CFG_PULSE_MCU 0 (CFG_PULSE HIGH, through one HCT04
 * stage), QUIET_SW_MCU 0 (not forcing quiet), QUEUE_OVERFLOW_CLR_N_MCU 0 (CLR_N HIGH, not
 * clearing), PRESET_CLK_MCU 0 and PRESET_LOAD_MCU 0 (PRESET_CLK LOW, PRESET_LOAD HIGH: the
 * 74HC165's idle). Each pin's output data is written LOW before its mode becomes output, so no
 * pin ever drives HIGH on the way. Safe to call at any time, from any context. */
void wlj_safe_outputs(void);

/* Every other platform function, for main.c. */
void wlj_clock_init(void);
void wlj_time_init(void);
uint32_t wlj_now_ms(void);
/* Spin until just past `phase_us` microseconds into millisecond `tick_ms` (2 us resolution).
 * true if it got there by waiting, so the return is within one poll of the phase; false if the
 * caller arrived after the phase, or after tick_ms, and it returned at once. */
bool wlj_wait_for_phase(uint32_t tick_ms, uint32_t phase_us);
void wlj_iwdg_start(void);
void wlj_iwdg_kick(void);

#endif /* WLJ_SAFE_H */
