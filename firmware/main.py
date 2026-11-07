"""Supervisor MCU platform layer. NO POLICY IN THIS FILE.

NOT RUNNABLE ON THE PLACED PART: see firmware/README.md, "BLOCKING: runtime undecided".
This file has never run on a MicroPython interpreter or on hardware.

Pin reads, CFG_PULSE emission, ARM assertion, flash persistence, QUIET_SW. Every decision
and every meaning of a raw level lives in wl_juicer.supervisor (host-tested). This file
passes levels in and executes the actions that come out.
"""
import json
import time

from machine import ADC, Pin

from wl_juicer.supervisor import (
    LoopState,
    RevolutionCounter,
    arm_inputs_from_levels,
    arm_sw_mcu_level,
    cfg_pulse_mcu_level,
    loop_step,
    read_preset_steps,
)

# Pin names are the placed STM32G030C8's, from hardware/gen/gen_juicer_sensors.py
# _MCU_PIN_MAP (:886-925). PRESET_CLK / PRESET_LOAD are annotated there as "PA9/PA11" and
# "PA10/PA12" (package remap): the exact pin must be confirmed against the netlist.
PINS = {
    "abd_out": "PA3", "float": "PA4", "bypass": "PA5", "preset_data": "PA6",
    "preset_clk": "PA9", "preset_load": "PA10",
    "arm": "PB0", "quiet_sw": "PB1", "cfg_pulse": "PB11",
}
VBAT_ADC_PIN = "PA0"
COUNTER_FILE = "revolutions.json"

# Nominal values, data not policy. Neither is carried by the announcement itself, and
# REVOLUTION_PERIOD_MS does NOT size the T_fault lead-in: supervisor.CONFIG_LEAD_MS does,
# from the largest legal T_fault. It only fills JuicerConfig's field.
REVOLUTION_PERIOD_MS = 300.0
UL_PER_DOSE = 0.0
MIN_VBAT_MV = None  # policy with no home yet (review P-5): None means the battery is NOT ok
LOOP_MS = 50


def load_counter():
    try:
        with open(COUNTER_FILE) as f:
            return RevolutionCounter(json.load(f)["total"])
    except (OSError, ValueError, KeyError):
        return RevolutionCounter()


def save_counter(counter):
    with open(COUNTER_FILE, "w") as f:
        json.dump({"total": counter.total}, f)


def make_pins(pin_cls=Pin):
    p = {}
    for name in ("abd_out", "float", "bypass", "preset_data"):
        p[name] = pin_cls(PINS[name], pin_cls.IN)
    for name in ("arm", "cfg_pulse", "quiet_sw", "preset_clk", "preset_load"):
        p[name] = pin_cls(PINS[name], pin_cls.OUT)
    return p


def execute(p, actions, sleep_us):
    for action in actions:
        kind = action[0]
        if kind == "emit":
            for net_level, dur_ms in action[1]:
                p["cfg_pulse"].value(cfg_pulse_mcu_level(net_level))
                sleep_us(int(dur_ms * 1000))
        elif kind == "arm":
            p["arm"].value(arm_sw_mcu_level(action[1]))
        elif kind == "cfg_idle":
            p["cfg_pulse"].value(cfg_pulse_mcu_level(1))


def run(p, read_vbat_adc_mv, sleep_us, sleep_ms, max_iters=None):
    p["arm"].value(arm_sw_mcu_level(False))
    p["cfg_pulse"].value(cfg_pulse_mcu_level(1))
    p["quiet_sw"].value(0)           # QUIET_SW is non-inverting; 0 = not forcing quiet
    state = LoopState()
    n = 0
    try:
        while max_iters is None or n < max_iters:
            inputs = arm_inputs_from_levels(
                abd_out=p["abd_out"].value(),
                bypass=p["bypass"].value(),
                float_sw=p["float"].value(),
                preset_steps=read_preset_steps(
                    p["preset_data"], p["preset_load"], p["preset_clk"]),
                vbat_adc_mv=read_vbat_adc_mv(),
                min_vbat_mv=MIN_VBAT_MV,
            )
            state, actions = loop_step(state, inputs, REVOLUTION_PERIOD_MS, UL_PER_DOSE)
            execute(p, actions, sleep_us)
            sleep_ms(LOOP_MS)
            n += 1
    finally:
        # Whatever ends the loop, withhold ARM. (No watchdog here: that depends on the
        # runtime, see README.)
        p["arm"].value(arm_sw_mcu_level(False))
        # And leave the witness line at the disarmed idle level (net HIGH): an exception
        # mid-frame must not leave it reading LOW = "armed, healthy, idle".
        p["cfg_pulse"].value(cfg_pulse_mcu_level(1))


def main():
    p = make_pins()
    adc = ADC(Pin(VBAT_ADC_PIN))
    # The ADC-to-mV conversion is a platform detail owned by the runtime decision.
    run(p, lambda: adc.read_u16() * 3300 // 65535, time.sleep_us, time.sleep_ms)


if __name__ == "__main__":
    main()
