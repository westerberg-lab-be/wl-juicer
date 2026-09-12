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

    onset_ms is None when the recording began with the line already HIGH: the
    rising edge that would have proven onset happened before recording started
    and was never witnessed, so there is no encoder-confirmed (+/-1 ms) onset --
    only the recording's own start time, which is not the same claim.

    completion_ms is None when record_end_ms was reached before a falling edge
    was observed: the onset is solid evidence, but there is no confirmed
    completion, and volume_ul() must not count it as delivered.
    """
    onset_ms: float | None
    completion_ms: float | None

    @property
    def duration_ms(self) -> float | None:
        if self.onset_ms is None or self.completion_ms is None:
            return None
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


@dataclass(frozen=True)
class _Interval:
    level: int
    start: float
    end: float
    observed_end: bool     # False: `end` is record_end_ms, not an observed transition
    observed_start: bool   # False: `start` is merely the recording's own start time --
                            # i.e. this is transitions[0] and its level was never entered
                            # by a witnessed edge, only found already in that state.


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
        out.append(_Interval(tr.level, tr.t_ms, end, observed_end, observed_start=i != 0))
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

    KNOWN UNCLOSED RISK (I4): `frame_closed` does not require iv[j].observed_end
    -- an unobserved trailing HIGH span (recording ends before the next real
    transition) can still satisfy `gap >= CONFIG_FRAME_END_GAP_MS`, using
    record_end_ms as a stand-in for a gap nothing actually confirmed ended. A
    field truncated partway through (e.g. an intended 2-pulse flags field cut
    to 1) is then indistinguishable from a genuine, complete field whose real
    trailing silence simply outlasted the recording: both are N real pulses
    followed by one synthetic tail >= 200 ms, for every N and every tail length
    (verified: this does not scale away -- a tail of 5000 ms reproduces it just
    as a bare-minimum 201 ms tail does). Requiring iv[j].observed_end here
    closes it, but breaks test_config_frame_decodes_revolutions_and_capability_flags,
    whose own valid frame closes via this exact unobserved-tail path. Left open;
    see task-3-report.md's "Fix round 1b" for the proof and the tradeoff.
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
            # I6: fields[2] == 0 would make flags == -1, and Python's infinite-
            # precision negative-int bitwise AND then reports BOTH capability
            # flags as fitted (-1 & 0b01 == 1, -1 & 0b10 == 2 -- both truthy).
            # This is unreachable, not merely unlikely: every field after the
            # first is only ever appended (above) immediately after resetting
            # `pulses`, and the sole way to reach the NEXT `fields.append` is to
            # first cross a LOW interval -- which either increments `pulses` (if
            # is_short_low) or, if it doesn't, fails this loop's own while-condition
            # and exits *before* any further append. So a field can never be
            # appended with pulses still at 0. _validate()'s strict-alternation
            # guarantee is what makes "two consecutive HIGH intervals" (which
            # could otherwise close a field twice with nothing counted between)
            # impossible in `iv`. Assert rather than silently guard: if this ever
            # fires, an invariant this code depends on has broken elsewhere.
            assert fields[2] >= 1, (
                f"unreachable: flags field decoded with {fields[2]} pulses"
            )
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

    Precondition: the recording is expected to begin with the line LOW (armed,
    idle) -- see design spec 2.2. If it instead begins with the line already
    HIGH, `transitions[0]`'s timestamp is only when recording started, not a
    witnessed rising edge: decode() has no way to know whether the line went
    HIGH before recording began. That initial span is still classified as a
    Dose or Fault by its observed duration, but Dose.onset_ms is None rather
    than that timestamp, since there is no encoder-confirmed onset to report.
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
        observed_start = iv[i].observed_start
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
            onset_ms = start if observed_start else None
            events.append(Dose(onset_ms=onset_ms, completion_ms=end if observed_end else None))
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
