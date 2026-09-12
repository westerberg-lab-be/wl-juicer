"""Decoder for the wl-juicer witness line, as the sync box records it.

The line is one digital channel. Design spec sections 2.2 and 2.2.1 define it:

    LOW                     armed, healthy, idle
    HIGH pulse < T_fault    one dose. Rising edge is encoder-confirmed rotor onset
                            (+/-1 ms); falling edge is confirmed completion.
    HIGH >= T_fault         fault, inhibited, priming, powered off, unplugged, or a
                            dose that started and never completed.
    20 ms LOW pulses        configuration announcement, emitted only while the line
    while otherwise HIGH    is HIGH, i.e. only while disarmed.

Dose and config pulses differ in polarity, baseline, width AND arm state, so no
single decoding error turns one into the other.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

# 20 ms config pulse vs. the hardware's 50 ms minimum LOW between dose pulses. This
# ceiling must sit STRICTLY BETWEEN them: at 50.0 a 4 doses/s burst decodes as a
# configuration frame. Found during plan review by
# test_consecutive_doses_at_the_sustained_maximum_stay_separable.
CONFIG_PULSE_MAX_MS = 35.0          # a LOW pulse longer than this is not config
CONFIG_INTRA_FIELD_GAP_MAX_MS = 50.0
CONFIG_FRAME_END_GAP_MS = 200.0
FAULT_MARGIN_MS = 200.0


@dataclass(frozen=True)
class JuicerConfig:
    revolutions_per_dose: int
    revolution_period_ms: float
    ul_per_dose: float
    air_sensor_fitted: bool
    float_switch_fitted: bool

    @property
    def nominal_dose_ms(self) -> float:
        return self.revolutions_per_dose * self.revolution_period_ms

    @property
    def t_fault_ms(self) -> float:
        return self.nominal_dose_ms + FAULT_MARGIN_MS


@dataclass(frozen=True)
class Transition:
    t_ms: float
    level: int          # the level the line takes AT t_ms


@dataclass(frozen=True)
class Dose:
    onset_ms: float
    completion_ms: float

    @property
    def duration_ms(self) -> float:
        return self.completion_ms - self.onset_ms


@dataclass(frozen=True)
class Fault:
    start_ms: float
    end_ms: float | None        # None: still faulted at the end of the record


@dataclass(frozen=True)
class ConfigAnnouncement:
    t_ms: float
    revolutions_per_dose: int
    air_sensor_fitted: bool
    float_switch_fitted: bool


def _intervals(transitions, record_end_ms):
    out = []
    for i, tr in enumerate(transitions):
        end = transitions[i + 1].t_ms if i + 1 < len(transitions) else record_end_ms
        out.append((tr.level, tr.t_ms, end))
    return out


def decode(
    transitions: Sequence[Transition],
    config: JuicerConfig,
    record_end_ms: float,
) -> list[Dose | Fault | ConfigAnnouncement]:
    iv = _intervals(sorted(transitions, key=lambda t: t.t_ms), record_end_ms)

    # A LOW interval is a config pulse if it is short. Everything else LOW is baseline.
    is_cfg = [
        lvl == 0 and (end - start) <= CONFIG_PULSE_MAX_MS and i not in (0,)
        for i, (lvl, start, end) in enumerate(iv)
    ]

    events: list[Dose | Fault | ConfigAnnouncement] = []
    i = 0
    while i < len(iv):
        lvl, start, end = iv[i]
        if lvl == 0 and not is_cfg[i]:
            i += 1
            continue
        if is_cfg[i]:
            j, pulses, fields = i, 0, []
            while j < len(iv) and (is_cfg[j] or iv[j][0] == 1):
                if is_cfg[j]:
                    pulses += 1
                elif iv[j][0] == 1:
                    gap = iv[j][2] - iv[j][1]
                    if gap > CONFIG_INTRA_FIELD_GAP_MAX_MS:
                        fields.append(pulses)
                        pulses = 0
                        if gap >= CONFIG_FRAME_END_GAP_MS:
                            j += 1
                            break
                j += 1
            if pulses:
                fields.append(pulses)
            if len(fields) >= 3 and fields[0] == 3:
                flags = fields[2] - 1
                events.append(ConfigAnnouncement(
                    t_ms=start,
                    revolutions_per_dose=fields[1],
                    air_sensor_fitted=bool(flags & 0b01),
                    float_switch_fitted=bool(flags & 0b10),
                ))
            i = j
            continue
        # lvl == 1, not inside a config frame
        duration = end - start
        if duration < config.t_fault_ms:
            events.append(Dose(onset_ms=start, completion_ms=end))
        else:
            still_high = (i == len(iv) - 1)
            events.append(Fault(start_ms=start, end_ms=None if still_high else end))
        i += 1
    return events


def volume_ul(events, config: JuicerConfig) -> float:
    """Delivered volume is the count of COMPLETED doses. A dose that never completed
    is a Fault, not a short Dose, so it cannot contribute here."""
    return sum(1 for e in events if isinstance(e, Dose)) * config.ul_per_dose
