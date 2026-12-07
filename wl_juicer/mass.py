"""Codec for the mass module's analog output channel.

One wire carries both the measurement and its validity, using the half of the
range that a measurement of delivered mass does not need. The delivered quantity
is monotonic; a measurement of it at zero is not, so the valid band reaches
MIN_VALID_G below zero. See the design spec SS3.3.

This module is the single definition of that encoding. Task M14's firmware
mirrors it; anything decoding the recorded NI channel imports it.
"""

from dataclasses import dataclass
from enum import Enum

FULL_SCALE_G = 500.0       # SS3.3, from juicer SS7.4's worst-case session
V_ZERO = 0.1               # valid, zero delivered
V_MAX = 5.0                # valid, full scale
V_GUARD_LO = -0.5
V_INVALID_MIN = -5.0
V_ABSENT_TOL = 0.05        # |v| below this reads as nothing connected
V_FAULT_TOL = 0.2          # decode window around each fault level
V_OVER_TOL = 0.2           # headroom above V_MAX -- NOT a fault window; the two
                           # were one constant until the reuse was noticed

VOLTS_PER_GRAM = (V_MAX - V_ZERO) / FULL_SCALE_G
MIN_VALID_G = -2.0         # headroom: dither, creep and condensation put correct
                           # readings below zero delivered; the firmware must emit
                           # a fault below this, never clamp to it
V_VALID_MIN = V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM    # 0.0804 V


class Status(Enum):
    ABSENT = "absent"        # 0 V: dead, unpowered, or never fitted
    INVALID = "invalid"      # alive, not producing a valid measurement
    GUARD = "guard"          # between the two, and never legitimate
    VALID = "valid"
    OUT_OF_RANGE = "out_of_range"


class FaultCode(Enum):
    """Levels in the invalid region. Spaced 0.5 V, decoded to +-0.2 V."""
    UNKNOWN = -5.0
    WARMING_UP = -4.5
    TARING = -4.0
    CELL_W_FAULT = -3.5
    CELL_R_FAULT = -3.0      # twin mode only (ruling R-M1): reserved, and never
                             # emitted in single mode, where channel R is not read
    REFILL_RETARE = -2.5
    DISPLAY_BUTTON = -2.0
    MOUNT_SHIFTED = -1.5
    UNCALIBRATED = -1.0


@dataclass(frozen=True)
class MassReading:
    status: Status
    grams: float | None = None
    fault: FaultCode | None = None


def encode_valid(grams: float) -> float:
    if not (MIN_VALID_G <= grams <= FULL_SCALE_G):
        raise ValueError(f"{grams} g outside {MIN_VALID_G}..{FULL_SCALE_G} g")
    return V_ZERO + grams * VOLTS_PER_GRAM


def encode_fault(fault: FaultCode) -> float:
    return fault.value


def decode(volts: float) -> MassReading:
    if abs(volts) <= V_ABSENT_TOL:
        return MassReading(Status.ABSENT)
    if volts > V_MAX + V_OVER_TOL or volts < V_INVALID_MIN - V_FAULT_TOL:
        return MassReading(Status.OUT_OF_RANGE)
    if volts >= V_VALID_MIN:
        # Below V_ZERO the grams are negative and are returned as they are: a
        # correct reading at zero delivered, not a fault, and never clamped to 0.
        # Clamped inside the over-range margin: 5.2 V reports exactly 500.0 g
        # where the raw scale says 520.408, so 20.4 g -- 408 doses of 50 mg --
        # is absorbed silently. SS3.3 defines nothing above +5.0 V; M17 reconciles.
        grams = (volts - V_ZERO) / VOLTS_PER_GRAM
        return MassReading(Status.VALID, grams=min(grams, FULL_SCALE_G))
    # The guard region's upper edge is V_VALID_MIN, not 0 V, and SS3.3's table says
    # so. There is deliberately no V_GUARD_HI constant -- it read 0.0, which decodes
    # ABSENT.
    if volts > V_GUARD_LO:
        return MassReading(Status.GUARD)
    for f in FaultCode:
        if abs(volts - f.value) <= V_FAULT_TOL:
            return MassReading(Status.INVALID, fault=f)
    return MassReading(Status.INVALID, fault=FaultCode.UNKNOWN)
