"""Supervisor MCU platform layer (MicroPython, RP2040). NO POLICY IN THIS FILE.

Pin reads, CFG_PULSE emission, ARM assertion, flash persistence, QUIET_SW. Every decision
is made by wl_juicer.supervisor. This file cannot make a dose and must not look like it could.
"""
import json
import time

from machine import Pin

from wl_juicer.supervisor import (
    ArmInputs,
    RevolutionCounter,
    config_frame,
    should_announce_config,
    should_arm,
)
from wl_juicer.witness import JuicerConfig

# GPIO numbers are not yet assigned (hardware/gen/gen_juicer_sensors.py leaves them open).
# Set at bring-up. While any is None the board never arms.
PINS = {
    "abd_out": None, "air_bypass": None, "float": None, "battery_ok": None,
    "prime_purge": None, "preset_data": None, "preset_clk": None, "preset_load": None,
    "arm": None, "cfg_pulse": None, "quiet_sw": None,
}
COUNTER_FILE = "revolutions.json"
PRESET_BITS = 10  # width of the DIP preset shift register; confirm at bring-up

# The box's fixed identity, announced while disarmed. Values are data, not policy.
CONFIG = JuicerConfig(
    revolutions_per_dose=1,
    revolution_period_ms=200.0,
    ul_per_dose=50.0,
    air_sensor_fitted=True,
    float_switch_fitted=True,
)


def read_inputs(p):
    """Pin reads only: raw levels into ArmInputs."""
    p["preset_load"].value(1)
    p["preset_load"].value(0)
    steps = 0
    for _ in range(PRESET_BITS):
        steps = (steps << 1) | p["preset_data"].value()
        p["preset_clk"].value(1)
        p["preset_clk"].value(0)
    return ArmInputs(
        abd_out_high=bool(p["abd_out"].value()),
        air_sensor_bypassed=bool(p["air_bypass"].value()),
        reservoir_above_float=bool(p["float"].value()),
        dip_preset_steps=steps,
        battery_ok=bool(p["battery_ok"].value()),
        priming_or_purging=bool(p["prime_purge"].value()),
    )


def emit_frame(cfg_pulse):
    """Drive CFG_PULSE from config_frame()'s (level, duration_ms) pairs, verbatim."""
    for level, dur_ms in config_frame(CONFIG):
        cfg_pulse.value(level)
        time.sleep_us(int(dur_ms * 1000))


def load_counter():
    try:
        with open(COUNTER_FILE) as f:
            return RevolutionCounter(json.load(f)["total"])
    except (OSError, ValueError, KeyError):
        return RevolutionCounter()


def save_counter(counter):
    with open(COUNTER_FILE, "w") as f:
        json.dump({"total": counter.total}, f)


def main():
    if any(v is None for v in PINS.values()):
        raise RuntimeError("pins unassigned; ARM stays de-asserted")
    p = {}
    for name in ("abd_out", "air_bypass", "float", "battery_ok", "prime_purge", "preset_data"):
        p[name] = Pin(PINS[name], Pin.IN)
    for name in ("arm", "cfg_pulse", "quiet_sw", "preset_clk", "preset_load"):
        p[name] = Pin(PINS[name], Pin.OUT)
    p["arm"].value(0)
    p["cfg_pulse"].value(1)   # idle-HIGH baseline
    p["quiet_sw"].value(0)
    counter = load_counter()  # persistence only; no hardware source feeds record_dose yet
    while True:
        arm = should_arm(read_inputs(p))
        p["arm"].value(1 if arm else 0)
        if should_announce_config(arm):
            emit_frame(p["cfg_pulse"])
        time.sleep_ms(50)


if __name__ == "__main__":
    main()
