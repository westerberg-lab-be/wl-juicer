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
FAULT_MARGIN_MS = 200.0
# Spec 2.2.1, amended 2026-09-12: a frame is terminated by an observed LOW
# longer than CONFIG_PULSE_MAX_MS -- i.e. any LOW interval that is not itself
# is_short_low. This is the same LOW the box already emits when settling to
# armed (or re-announcing while disarmed); the format previously specified no
# terminator at all, which is what let a frame truncated mid-field decode
# confidently and wrongly (Task 3 review finding I4). No separate "frame end"
# duration constant is needed: CONFIG_PULSE_MAX_MS already is one, on the same
# LOW-interval axis _config_frames is already measuring.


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
) -> tuple[list[bool], dict[int, ConfigAnnouncement | Fault], dict[int, int]]:
    """Validate candidate config frames looked ahead from each short LOW interval.

    A frame is valid only if it is anchored by an exact 3-pulse preamble field
    AND terminated by an *observed* LOW: a LOW interval that is not itself
    is_short_low (spec 2.2.1, amended 2026-09-12, fix round 1c). The scan below
    consumes short-low pulses and HIGH gaps exactly as before to build up
    `fields`; it stops the moment it reaches an interval that is neither --
    which, since every interval is either HIGH, a short LOW, or a long LOW, can
    only be a long (terminating) LOW. Reaching one mid-scan (`j < n`) means the
    frame closed there; running out of transitions first (`j == n`) without
    ever seeing one means it didn't.

    Fix round 2: an attempt is config traffic -- consumed either way, never
    noise for decode()'s bridging loop -- as soon as it is *preamble-anchored*
    (`fields[0] == 3`), whether or not everything after the preamble validates.
    Previously only a *fully validated* attempt's span was consumed; a
    rejected one (even a preamble-anchored one) left every pulse unconsumed,
    and the bridging loop (which skips unconsumed is_short_low pulses as noise,
    per C2) would bridge straight through it, merging an aborted announcement
    into the surrounding HIGH run and reporting the whole thing as a
    completed, delivered Dose. An attempt that never matches the preamble at
    all (`fields[0] != 3`, e.g. a single stray glitch) is genuinely not config
    traffic and is left exactly as unconsumed noise, for the bridging loop to
    treat as before -- that is what C2 depends on and this round must not
    disturb.

    A fully validated attempt is keyed (by its starting index) to its
    ConfigAnnouncement, exactly as before. A preamble-anchored but otherwise
    rejected one -- too few fields, or no terminator ever observed -- is keyed
    to a Fault instead: config frames are only ever emitted while disarmed
    (spec 2.2.1), and disarmed *is* the fault state (spec 2.2), so a span
    containing an aborted announcement genuinely was one. That Fault ends at
    the terminator's own start when one was observed (the line is ARMED from
    there, not faulted -- LOW means idle, not fault), else None (still
    unresolved at record_end_ms). Its exclusive end index is returned
    separately (`fault_span_end`), so decode()'s bridging loop -- reaching this
    attempt from a still-open HIGH run before it, e.g. one that began before
    recording started -- can absorb the whole rejected span into that run
    (forcing it to Fault) rather than stopping at its edge, exactly as it
    absorbs plain noise.
    """
    n = len(iv)
    consumed = [False] * n
    outcomes: dict[int, ConfigAnnouncement | Fault] = {}
    fault_span_end: dict[int, int] = {}
    i = 0
    while i < n:
        if not is_short_low[i] or consumed[i]:
            i += 1
            continue
        start_idx = i
        j, pulses, fields = i, 0, []
        while j < n and (is_short_low[j] or iv[j].level == 1):
            if is_short_low[j]:
                pulses += 1
            else:
                gap = iv[j].end - iv[j].start
                if gap > CONFIG_INTRA_FIELD_GAP_MAX_MS:
                    fields.append(pulses)
                    pulses = 0
            j += 1
        if pulses:
            fields.append(pulses)
        # The loop above can only stop with j < n by reaching an interval that
        # is neither is_short_low nor HIGH -- i.e. a LOW longer than
        # CONFIG_PULSE_MAX_MS: the terminator. j == n means it ran out of
        # transitions first, with no terminator ever observed. fields always
        # has at least one entry here: start_idx itself is is_short_low, so
        # `pulses` is already >= 1 before the loop can exit.
        frame_closed = j < n
        terminator_start = iv[j].start if frame_closed else None
        if frame_closed:
            j += 1  # the terminator itself belongs to this frame
        preamble_anchored = fields[0] == 3
        if not preamble_anchored:
            # Never matched the preamble at all -- not config traffic, just
            # noise. Leave it unconsumed for decode()'s bridging loop, as before.
            i = j
            continue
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
            outcomes[start_idx] = ConfigAnnouncement(
                t_ms=iv[start_idx].start,
                revolutions_per_dose=fields[1],
                air_sensor_fitted=bool(flags & 0b01),
                float_switch_fitted=bool(flags & 0b10),
            )
        else:
            # Preamble-anchored but otherwise rejected: still config traffic,
            # not noise (fix round 2) -- the box was disarmed for this whole
            # span, so it is a Fault, never a Dose, regardless of duration.
            outcomes[start_idx] = Fault(
                start_ms=iv[start_idx].start,
                end_ms=terminator_start,
            )
            fault_span_end[start_idx] = j
        for k in range(start_idx, j):
            consumed[k] = True
        i = j
    return consumed, outcomes, fault_span_end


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
    consumed, outcomes, fault_span_end = _config_frames(iv, is_short_low)

    events: list[Dose | Fault | ConfigAnnouncement] = []
    i = 0
    while i < n:
        if consumed[i]:
            if i in outcomes:
                events.append(outcomes[i])
            i += 1
            continue
        if iv[i].level == 0:
            # Baseline LOW, or a short LOW that never matched a preamble at
            # all: on its own it produces no event. That kind of short LOW is
            # bridged into the surrounding HIGH run below, when the HIGH
            # interval before it is processed.
            i += 1
            continue
        # A HIGH run. Bridge over anything that isn't real armed/idle context:
        # plain noise (a short LOW that never matched a preamble), or a
        # preamble-anchored attempt that did but was then rejected (fix round
        # 2) -- neither is a real gap, so neither may fragment what is
        # otherwise one continuous HIGH span. A rejected attempt also forces
        # the whole merged span to Fault: it was config traffic, not a dose,
        # for however much of the span it covers (I4 x C2 -- see task-3-report.md).
        start, end, observed_end = iv[i].start, iv[i].end, iv[i].observed_end
        observed_start = iv[i].observed_start
        k = i
        forced_fault = False
        while True:
            nxt = k + 1
            if (
                nxt + 1 < n
                and iv[nxt].level == 0
                and not consumed[nxt]
                and is_short_low[nxt]
                and iv[nxt + 1].level == 1
            ):
                k = nxt + 1
                end, observed_end = iv[k].end, iv[k].observed_end
                continue
            if nxt in fault_span_end:
                rejected = outcomes[nxt]
                forced_fault = True
                k = fault_span_end[nxt] - 1
                if rejected.end_ms is not None:
                    end, observed_end = rejected.end_ms, True
                else:
                    observed_end = False
                continue
            break
        duration = end - start
        if forced_fault or duration >= config.t_fault_ms:
            events.append(Fault(start_ms=start, end_ms=end if observed_end else None))
        else:
            onset_ms = start if observed_start else None
            events.append(Dose(onset_ms=onset_ms, completion_ms=end if observed_end else None))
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
