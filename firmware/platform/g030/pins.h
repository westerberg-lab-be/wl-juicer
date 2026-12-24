/* firmware/platform/g030/pins.h -- every MCU net, from the committed sheet (plan 2026-11-07
 * Task 14).
 *
 * One row per signal pad of hardware/gen/gen_juicer_sensors.py's _MCU_PIN_MAP (the sheet's
 * net-to-pad assignment), with the port and pin hardware/mcu/stm32g030c8_pins.json gives that
 * pad at reset (DS12991 Rev 6 Table 12, pp.31-34). tests/test_firmware_platform.py holds the
 * two equal, row for row, and holds every alternate function below to the pad's own list
 * (DS12991 Rev 6 Tables 13-17, pp.35-37, as the JSON carries them).
 *
 *   X(net, port, pin, mode, af, af_function, pull)
 *
 *   mode  IN, OUT, AF, ANALOG: GPIOx_MODER's 00, 01, 10, 11 (RM0454 Rev 5 Sec.6.4.1).
 *   af    the AFSEL number (GPIOx_AFRL/AFRH, Sec.6.4.9-6.4.10), 0 unless mode is AF.
 *   af_function  what that AF number is on this pad (NONE unless mode is AF); the C ignores
 *         it, the test reads it.
 *   pull  NONE, UP, DOWN: GPIOx_PUPDR's 00, 01, 10 (Sec.6.4.4).
 *
 * WLJ_PA11_PA12_REMAP (Task 8): pads 33 and 34 are PA11 and PA12 at reset, PA9 and PA10 only
 * once SYSCFG_CFGR1.PA11_RMP/PA12_RMP is set (DS12991 Rev 6 Table 12 note 4, p.34; RM0454 Rev 5
 * Sec.7.1.1, pp.191-192, both 0 at reset). The firmware sets no remap: PRESET_CLK_MCU is PA11
 * and PRESET_LOAD_MCU is PA12, and no file writes SYSCFG_CFGR1.
 *
 * Who configures what:
 *   - The outputs (OUT) are wlj_safe_outputs()'s (safe.c), the first thing main() does: data
 *     LOW, push-pull, no pull, output. wlj_pins_init() (io.c) never touches them. TP_BENCH_MCU
 *     is an output only in WLJ_DEBUG builds; in a release build PD0 stays the analog input it
 *     is at reset (wlj_pins_init skips it there too).
 *   - Every IN, AF and ANALOG row is wlj_pins_init()'s, after the safe outputs.
 *   - The two SWD rows are the reset state (SWDIO with its pull-up, SWCLK with its pull-down;
 *     DS12991 Table 12 note 5) and are never written.
 *   - ABD_IN (PB6, USART1_TX on AF0) is the ABD05's, deferred with the sensor (2026-12-05): it
 *     stays the analog input it is at reset, with no pull, so it drives nothing into the 5 V
 *     domain and pulls nothing above VDD + 0.3 V (DS12991 Table 21 note 2).
 *
 * Pulls. The internal pulls are the request tap's pull-down (PA8, Step 9t fix round 3: the same
 * buffer and 1 k, so the same limits; an open trace reads no request) and the gate tap's (PB14):
 * an open trace into PB14 reads LOW, closed (plan Task 14; Task 9 made the tap a +3V3 SN74LVC3G34 through 1 k, so PB14 never
 * exceeds VDD and DS12991 Table 21 note 2 allows it; against 1 k an RPD of 25-55 k, Table 48,
 * holds a HIGH at >= 0.96 x (VDD - 0.1 V), above VIH = 0.7 VDD). The QUIET input is deferred
 * with the ABD05 and has no row. Every other input's idle level is set on the board (the float
 * switch's and the bypass link's pull-ups, the dividers, TUBE_RESET_SW's 10 k), so no pull.
 * The ADC inputs stay analog with no pull; PA1 (PACK_A_ADC) is FT_ea, and its analog-switch
 * booster (SYSCFG_CFGR1.BOOSTEN, reset 0) stays off: DS12991 Table 56 note 2 wants it off at
 * VDDA >= 2.4 V, and Table 48 gives 5 uA of leakage with it on.
 */
#ifndef WLJ_PINS_H
#define WLJ_PINS_H

#define WLJ_MODE_IN 0u
#define WLJ_MODE_OUT 1u
#define WLJ_MODE_AF 2u
#define WLJ_MODE_ANALOG 3u
#define WLJ_PULL_NONE 0u
#define WLJ_PULL_UP 1u
#define WLJ_PULL_DOWN 2u
#define WLJ_PORT_A 0u
#define WLJ_PORT_B 1u
#define WLJ_PORT_C 2u
#define WLJ_PORT_D 3u

#define WLJ_PA11_PA12_REMAP 0

/* clang-format off */
#define WLJ_PINS(X) \
    /* analog: ratiometric to VDDA (VREF+ is +3V3, pad 5) */ \
    X(VBAT_ADC,                 A,  0, ANALOG, 0, NONE,      NONE) /* pad 11, ADC_IN0 */ \
    X(PACK_A_ADC,               A,  1, ANALOG, 0, NONE,      NONE) /* pad 12, ADC_IN1, FT_ea */ \
    X(PACK_B_ADC,               A,  7, ANALOG, 0, NONE,      NONE) /* pad 18, ADC_IN7 */ \
    /* the status line: TX only, no RX pin (PA3 is ABD_OUT_MCU) */ \
    X(STATUS_TX_MCU,            A,  2, AF,     1, USART2_TX, NONE) /* pad 13 */ \
    /* ABD05 and the float/bypass link */ \
    X(ABD_OUT_MCU,              A,  3, IN,     0, NONE,      NONE) /* pad 14, down-shifted */ \
    X(FLOAT_RAW,                A,  4, IN,     0, NONE,      NONE) /* pad 15, 10 k up */ \
    X(AIR_SENSOR_BYPASS,        A,  5, IN,     0, NONE,      NONE) /* pad 16, 10 k up */ \
    X(ABD_IN,                   B,  6, ANALOG, 0, NONE,      NONE) /* pad 45, deferred */ \
    /* the DIP preset: two 74HC165, CLK and LOAD up-shifted, DATA down-shifted */ \
    X(PRESET_DATA_MCU,          A,  6, IN,     0, NONE,      NONE) /* pad 17 */ \
    X(PRESET_CLK_MCU,           A, 11, OUT,    0, NONE,      NONE) /* pad 33, no remap */ \
    X(PRESET_LOAD_MCU,          A, 12, OUT,    0, NONE,      NONE) /* pad 34, no remap */ \
    /* the outputs the tick drives, up-shifted */ \
    X(ARM_SW_MCU,               B,  0, OUT,    0, NONE,      NONE) /* pad 19 */ \
    X(QUIET_SW_MCU,             B,  1, OUT,    0, NONE,      NONE) /* pad 20, held 0 */ \
    X(QUEUE_OVERFLOW_CLR_N_MCU, B,  2, OUT,    0, NONE,      NONE) /* pad 21 */ \
    X(CFG_PULSE_MCU,            B, 12, OUT,    0, NONE,      NONE) /* pad 24, F-R18 */ \
    /* the motor cut-off: HIGH shorts VREF (Q203), so no phase current; R223 holds it LOW until driven */ \
    X(MOTOR_CUT_MCU,            B,  5, OUT,    0, NONE,      NONE) /* pad 44, not driven yet (Step 9u) */ \
    /* the inputs the tick reads */ \
    X(QUEUE_OVERFLOW_MCU,       B, 13, IN,     0, NONE,      NONE) /* pad 25, down-shifted */ \
    X(ARM_GATE_TAP_MCU,         B, 14, IN,     0, NONE,      DOWN) /* pad 26, +3V3 tap */ \
    X(REQUEST_TAP_MCU,          A,  8, AF,     2, TIM1_CH1,  DOWN) /* pad 28, +3V3 tap (request.c) */ \
    X(TUBE_RESET_N,             B, 15, IN,     0, NONE,      NONE) /* pad 27, 1 k from 10 k up */ \
    X(STEP_TAP_MCU,             D,  2, AF,     1, TIM3_ETR,  NONE) /* pad 40, +3V3 tap */ \
    /* the bench toggle (main-plan Step 9j): 1 k to TP_BENCH on TP1; WLJ_DEBUG builds only */ \
    X(TP_BENCH_MCU,             D,  0, OUT,    0, NONE,      NONE) /* pad 38 */ \
    /* SWD, left at reset */ \
    X(MCU_SWDIO,                A, 13, AF,     0, SWDIO,     UP)   /* pad 35 */ \
    X(MCU_SWCLK,                A, 14, AF,     0, SWCLK,     DOWN) /* pad 36, also BOOT0 */
/* clang-format on */

/* WLJ_PIN_<net> is the pin number, WLJ_PORT_<net> the port, WLJ_MODEOF_<net> its mode, WLJ_PULLOF_<net> its pull,
 * WLJ_AF_<net> its alternate function number, WLJ_BIT(net) the pin's bit. */
#define WLJ_PIN_ENUM(net, port, pin, mode, af, fn, pull) \
    WLJ_PIN_##net = (pin), WLJ_PORT_##net = (int)WLJ_PORT_##port, \
    WLJ_MODEOF_##net = (int)WLJ_MODE_##mode, WLJ_AF_##net = (af), \
    WLJ_PULLOF_##net = (int)WLJ_PULL_##pull,
enum { WLJ_PINS(WLJ_PIN_ENUM) };
#undef WLJ_PIN_ENUM
#define WLJ_BIT(net) (1u << (unsigned)WLJ_PIN_##net)

#endif /* WLJ_PINS_H */
