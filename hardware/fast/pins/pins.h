/* Pins of the fast pump's microcontroller, STM32G081RBT6. Written by gen/check_chips.py from the schematic; don't edit.
   X(signal, port, pin, direction, function) */
#ifndef WLX_PINS_H
#define WLX_PINS_H
#define WLX_PINS(X) \
    X(ENC_A, A, 0, IN, "TIM2_CH1 (AF2)") \
    X(ENC_B, A, 1, IN, "TIM2_CH2 (AF2)") \
    X(VPACK_B, A, 2, IN, "ADC") \
    X(VPACK_A, A, 3, IN, "ADC") \
    X(V5P_SENSE, A, 4, IN, "ADC") \
    X(TONE, A, 5, OUT, "DAC_OUT2") \
    X(V3F_SENSE, A, 6, IN, "ADC") \
    X(V9_SENSE, A, 7, IN, "ADC") \
    X(BTN_CLEAR, A, 9, IN, "GPIO") \
    X(FLOAT, A, 10, IN, "GPIO") \
    X(LIGHT, A, 11, IN, "EXTI") \
    X(READY, A, 12, IN, "EXTI") \
    X(SWDIO, A, 13, BOTH, "SWDIO") \
    X(SWCLK, A, 14, IN, "SWCLK") \
    X(FPGA_RESTART, A, 15, OUT, "GPIO") \
    X(ISENSE_B_MCU, B, 0, IN, "ADC") \
    X(ACCEPTED, B, 1, IN, "LPTIM2_IN1 (AF5)") \
    X(VMOT_SENSE, B, 2, IN, "ADC") \
    X(MEM_SCK, B, 3, OUT, "SPI1_SCK (AF0)") \
    X(MEM_MISO, B, 4, IN, "SPI1_MISO (AF0)") \
    X(MEM_MOSI, B, 5, OUT, "SPI1_MOSI (AF0)") \
    X(MEM_CS, B, 9, OUT, "GPIO") \
    X(IMOT, B, 10, IN, "ADC") \
    X(ISENSE_A_MCU, B, 11, IN, "ADC") \
    X(TEMP, B, 12, IN, "ADC") \
    X(FOURTH, C, 0, IN, "LPUART1_RX (AF1)") \
    X(RUN_A, C, 1, IN, "TIM15_CH1 (AF2)") \
    X(RUN_B, C, 2, IN, "TIM15_CH2 (AF2)") \
    X(ENC_Z, C, 3, IN, "EXTI") \
    X(V5_SENSE, C, 4, IN, "ADC") \
    X(VBUS_SENSE, C, 5, IN, "ADC") \
    X(LEG_A1, C, 6, IN, "TIM3_CH1 (AF1)") \
    X(LEG_B1, C, 7, IN, "TIM3_CH2 (AF1)") \
    X(PERM_MOTOR, C, 8, OUT, "GPIO") \
    X(REQ, C, 12, IN, "LPTIM1_IN1 (AF0)") \
    X(BTN_PURGE, C, 13, IN, "GPIO") \
    X(HEARTBEAT, D, 1, IN, "TIM17_CH1 (AF2)") \
    X(BTN_PRIME, D, 3, IN, "GPIO") \
    X(BTN_PURGE_LATCH, D, 4, IN, "GPIO") \
    X(STATUS_TX, D, 5, OUT, "USART2_TX (AF0)") \
    X(PERM_READY, D, 6, OUT, "GPIO") \
    X(NUMBER, D, 8, OUT, "USART3_TX (AF0)") \
    X(FRAME, D, 9, IN, "USART3_RX (AF0)") \
    X(CLOCK, F, 0, IN, "OSC_IN") \
    X(NRST, F, 2, IN, "reset")
/* Free: analog, no pull */
#define WLX_PINS_FREE(X) \
    X(A, 8) X(B, 6) X(B, 7) X(B, 8) X(B, 13) X(B, 14) X(B, 15) X(C, 9) X(C, 10) X(C, 11) X(C, 14) X(C, 15) X(D, 0) X(D, 2) X(F, 1)
#endif
