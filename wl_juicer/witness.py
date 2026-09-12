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
    """A HIGH interval whose duration classifies it as a dose (< t_fault_ms).

    completion_ms is None when record_end_ms was reached before a falling edge
    was observed: the onset is solid evidence, but there is no confirmed
    completion, and volume_ul() must not count it as delivered.
    """
    onset_ms: float
    completion_ms: float | None

    @property
    def duration_ms(self) -> float | None:
        return None if self.completion_ms is None else self.completion_ms - self.onset_ms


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


@dataclass(frozen=True)
class _Interval:
    level: int
    start: float
    end: float
    observed_end: bool   # False: `end` is record_end_ms, not an observed transition


def _validate(transitions: Sequence[Transition]) -> None:
    """Reject a malformed transition sequence instead of silently normalising it.

    This is a welfare-relevant decode: a traceback beats a plausible wrong number.
    Transitions must be strictly time-ordered with strictly alternating levels.
    """
    for i in range(1, len(transitions)):
        prev, cur = transitions[i - 1], transitions[i]
        if cur.t_ms <= prev.t_ms:
            raise ValueError(
                f"transition {i} (t_ms={cur.t_ms}) does not strictly follow "
                f"transition {i - 1} (t_ms={prev.t_ms}): timestamps must strictly increase"
            )
        if cur.level == prev.level:
            raise ValueError(
                f"transition {i} (t_ms={cur.t_ms}) repeats level {cur.level} of "
                f"transition {i - 1}: levels must strictly alternate"
            )


def _intervals(transitions: Sequence[Transition], record_end_ms: float) -> list[_Interval]:
    n = len(transitions)
    out = []
    for i, tr in enumerate(transitions):
        observed_end = i + 1 < n
        end = transitions[i + 1].t_ms if observed_end else record_end_ms
        out.append(_Interval(tr.level, tr.t_ms, end, observed_end))
    return out


def _config_frames(
    iv: list[_Interval], is_short_low: list[bool]
) -> tuple[list[bool], dict[int, ConfigAnnouncement]]:
    """Validate candidate config frames looked ahead from each short LOW interval.

    A frame is valid only if it is anchored by an exact 3-pulse preamble field
    AND the scan positively reaches a >= CONFIG_FRAME_END_GAP_MS gap (`frame_closed`)
    rather than running out of transitions while still ambiguous. Returns which
    interval indices are consumed by a validated frame, and each frame's
    ConfigAnnouncement keyed by its starting index.
    """
    n = len(iv)
    consumed = [False] * n
    announcements: dict[int, ConfigAnnouncement] = {}
    i = 0
    while i < n:
        if not is_short_low[i] or consumed[i]:
            i += 1
            continue
        start_idx = i
        j, pulses, fields, frame_closed = i, 0, [], False
        while j < n and (is_short_low[j] or iv[j].level == 1):
            if is_short_low[j]:
                pulses += 1
            else:
                gap = iv[j].end - iv[j].start
                if gap > CONFIG_INTRA_FIELD_GAP_MAX_MS:
                    fields.append(pulses)
                    pulses = 0
                    if gap >= CONFIG_FRAME_END_GAP_MS:
                        j += 1
                        frame_closed = True
                        break
            j += 1
        if pulses:
            fields.append(pulses)
        if frame_closed and len(fields) >= 3 and fields[0] == 3:
            flags = fields[2] - 1
            announcements[start_idx] = ConfigAnnouncement(
                t_ms=iv[start_idx].start,
                revolutions_per_dose=fields[1],
                air_sensor_fitted=bool(flags & 0b01),
                float_switch_fitted=bool(flags & 0b10),
            )
            for k in range(start_idx, j):
                consumed[k] = True
        i = j
    return consumed, announcements


def decode(
    transitions: Sequence[Transition],
    config: JuicerConfig,
    record_end_ms: float,
) -> list[Dose | Fault | ConfigAnnouncement]:
    """Decode a witness line's transitions into doses, faults and config announcements.

    `transitions` must be strictly time-ordered with strictly alternating levels;
    one that shares a timestamp with, or repeats the level of, its predecessor
    raises ValueError naming the offending index rather than being silently
    normalised (there is no lick detector -- this line is the only evidence a
    reward happened, so a traceback beats a plausible wrong number).

    A HIGH interval still open at record_end_ms has no confirmed completion:
    Dose.completion_ms and Fault.end_ms are None rather than record_end_ms.
    """
    _validate(transitions)
    iv = _intervals(transitions, record_end_ms)
    n = len(iv)

    # A LOW interval is a config-pulse CANDIDATE if it is short. Whether it is
    # really a config pulse is decided by _config_frames, not by width alone.
    is_short_low = [
        interval.level == 0 and (interval.end - interval.start) <= CONFIG_PULSE_MAX_MS and i != 0
        for i, interval in enumerate(iv)
    ]
    consumed, announcements = _config_frames(iv, is_short_low)

    events: list[Dose | Fault | ConfigAnnouncement] = []
    i = 0
    while i < n:
        if consumed[i]:
            if i in announcements:
                events.append(announcements[i])
            i += 1
            continue
        if iv[i].level == 0:
            # Baseline LOW, or a short LOW that _config_frames rejected: on its
            # own it produces no event. A rejected short LOW is bridged into the
            # surrounding HIGH run below, when the HIGH interval before it is processed.
            i += 1
            continue
        # A HIGH run. Bridge over any short LOW that isn't part of a validated
        # frame -- that LOW is noise, not a real gap, so it must not fragment
        # what is otherwise one continuous HIGH span.
        start, end, observed_end = iv[i].start, iv[i].end, iv[i].observed_end
        k = i
        while True:
            nxt = k + 1
            bridges = (
                nxt + 1 < n
                and iv[nxt].level == 0
                and not consumed[nxt]
                and is_short_low[nxt]
                and iv[nxt + 1].level == 1
            )
            if not bridges:
                break
            k = nxt + 1
            end, observed_end = iv[k].end, iv[k].observed_end
        duration = end - start
        if duration < config.t_fault_ms:
            events.append(Dose(onset_ms=start, completion_ms=end if observed_end else None))
        else:
            events.append(Fault(start_ms=start, end_ms=end if observed_end else None))
        i = k + 1
    return events


def volume_ul(events, config: JuicerConfig) -> float:
    """Delivered volume is the count of doses with BOTH edges observed. A dose
    whose completion was never observed (completion_ms is None) has no confirmed
    delivery and cannot contribute here, nor can a HIGH interval that crossed the
    fault threshold (a Fault, not a Dose)."""
    return sum(
        1 for e in events if isinstance(e, Dose) and e.completion_ms is not None
    ) * config.ul_per_dose
