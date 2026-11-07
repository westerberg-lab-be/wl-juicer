"""Supervisor policy. Pure logic, host-tested, run unchanged under MicroPython.

Nothing here can cause, enlarge or accelerate a dose -- the hardware sequencer owns
that (design spec section 4.3). This module decides only whether to ARM, and what to
say about the box's configuration while disarmed.
"""
from __future__ import annotations

from dataclasses import dataclass

from wl_juicer.witness import JuicerConfig, Transition

# The STEPPER's full-step count: 1.8 deg/step x 200 = 360 deg of the MOTOR shaft.
# It is NOT the encoder's counts-per-revolution, which is a separate, PC-programmable
# value (48-4096, default 400) on a separate shaft that this board cannot read back.
# Reaching for this constant in any encoder decode is a systematically wrong result
# with nothing to catch it. Nothing in this module decodes the encoder; Task 9c puts
# revolution detection in hardware precisely so that no firmware ever needs to.
STEPS_PER_REVOLUTION = 200
MIN_REVOLUTIONS, MAX_REVOLUTIONS = 1, 4
CONFIG_PULSE_MS = 20.0
CONFIG_INTRA_FIELD_GAP_MS = 20.0
CONFIG_FIELD_GAP_MS = 100.0
CONFIG_FRAME_TAIL_MS = 400.0   # closes the last field (> witness.CONFIG_INTRA_FIELD_GAP_MAX_MS)
PREAMBLE_PULSES = 3


@dataclass(frozen=True)
class ArmInputs:
    abd_out_high: bool            # True = air, internal error, or sensor absent
    air_sensor_bypassed: bool     # physical link on the board, never software
    reservoir_above_float: bool
    dip_preset_steps: int
    battery_ok: bool
    priming_or_purging: bool


def preset_is_legal(steps: int) -> bool:
    if steps % STEPS_PER_REVOLUTION:
        return False
    return MIN_REVOLUTIONS <= steps // STEPS_PER_REVOLUTION <= MAX_REVOLUTIONS


def should_arm(i: ArmInputs) -> bool:
    if i.priming_or_purging or not i.battery_ok or not i.reservoir_above_float:
        return False
    if not preset_is_legal(i.dip_preset_steps):
        return False
    return (not i.abd_out_high) or i.air_sensor_bypassed


def should_announce_config(armed: bool) -> bool:
    """Config frames ride CFG_PULSE only while disarmed (spec 2.2.1); when armed the
    hardware mux selects DOSE_PULSE and CFG_PULSE is not on the witness line anyway."""
    return not armed


def config_frame(config: JuicerConfig) -> list[tuple[int, float]]:
    """(level, duration_ms) pairs. The level-0 pulses ride on a HIGH baseline, which is
    what the line already is while disarmed."""
    flags = (1 if config.air_sensor_fitted else 0) | (2 if config.float_switch_fitted else 0)
    fields = [PREAMBLE_PULSES, config.revolutions_per_dose, flags + 1]
    out: list[tuple[int, float]] = []
    for f_i, count in enumerate(fields):
        for p in range(count):
            out.append((0, CONFIG_PULSE_MS))
            if p != count - 1:
                out.append((1, CONFIG_INTRA_FIELD_GAP_MS))
        out.append((1, CONFIG_FRAME_TAIL_MS if f_i == len(fields) - 1
                    else CONFIG_FIELD_GAP_MS))
    return out


def frame_to_transitions(frame, start_ms: float) -> list[Transition]:
    """Prepend the HIGH baseline the frame rides on, walk the durations, then append the
    LOW that terminates the frame.

    The decoder (witness.py, spec 2.2.1 as amended 2026-09-12) accepts a frame only when
    it observes a LOW longer than CONFIG_PULSE_MAX_MS after it: the line settling to
    armed. That LOW is not part of what the supervisor emits (config_frame stops at the
    HIGH tail); it is what the line does when the hardware arms. It is modelled here so
    the round trip exercises the decoder's real acceptance rule. The caller's
    record_end_ms sets how long this LOW is observed to last.
    """
    tr = [Transition(start_ms - CONFIG_FIELD_GAP_MS, 1)]
    t = start_ms
    for level, dur in frame:
        tr.append(Transition(t, level))
        t += dur
    tr.append(Transition(t, 0))
    return tr


class RevolutionCounter:
    """Total revolutions since tube change -- spec section 9's objective
    recalibrate/replace trigger, which is why it is persisted rather than session-local."""

    def __init__(self, total: int = 0) -> None:
        self.total = total

    def record_dose(self, revolutions: int) -> None:
        self.total += revolutions

    def reset_for_new_tube(self) -> None:
        self.total = 0
