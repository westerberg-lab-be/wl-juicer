# tests/test_supervisor_abandon.py
"""A late tick abandons the frame (plan 2026-11-07 Task 7 fix round 1b, ruling F-R11a), but
never in the tail (fix round 2, ruling F-R11c).

Any tick FRAME_LATE_TICK_MS (2 ms) or more after the tick before it, while a frame plays,
abandons the frame (supervisor.abandon_frame), unless it is in the tail: there it does
nothing, and the tail, re-anchored, can only lengthen. In the lead, the lead restarts. After
it, the line goes LOW for CONFIG_TERMINATOR_MS in all, counting a LOW already playing, then a
fresh lead and the whole frame. A LOW that has already lasted that long, and a field or
intra-field gap that has already run ABANDONED_GAP_TO_LEAD_MS, go straight to the lead.

`model_wire` below is the ruling written again at the level of the wire, from its text and
not from abandon_frame, so that test_the_model_is_the_supervisor_wire_for_wire can hold the
two to each other on ticked frames; the sweeps then decode the model's wires, which cost
nothing to build, where ticking every frame every ms through supervisor_tick would take days.
"""
import random
import re
from dataclasses import replace

import pytest

from wl_xreward.status_link import REPORT_MAX_LEN, parse_status_line
from wl_xreward.supervisor import (
    ABANDONED_GAP_TO_LEAD_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    EDGE_JITTER_ALLOWANCE_MS,
    FRAME_LATE_TICK_MS,
    REASON_ANNOUNCING,
    REPORT_HEARTBEAT_MS,
    REPORT_MIN_SPACING_MS,
    TICK_GAP_BOUND_MS,
    TICK_MS,
    BuildInfo,
    FramePlayer,
    supervisor_tick,
)
from wl_xreward.witness import (
    CONFIG_OLD_TAIL_MIN_MS,
    ConfigAnnouncement,
    Dose,
    ShortHigh,
    Transition,
    decode,
    volume_ul,
)

from tests.ccore import FIRMWARE
from tests.supervisor_board import (
    ARMED_MS,
    BATTERY_FIRST_OK_MS,
    RESET_POINTS_MS,
    BoardModel,
    a_reset_mid_frame,
    BOUNDED_STORM_END_MS,
    BOUNDED_STORM_STALLS,
    FIELD_GAP_STALL_MS,
    ONE_LATE_TICK_MS,
    SCENARIOS,
    STORM_END_MS,
    STORM_STALLS,
    STORM_TUBE_PRESS_MS,
    frame_ms,
)
from tests.test_supervisor import DEC, DEC_MAX, OWN_1KHZ, decoders_for
from tests.test_supervisor_tick import (
    ALL_SHAPES,
    BUILD,
    CLOCK_SCALES,
    GOOD_RAW,
    battery_settled_state,
    frame_of,
)

TERM = int(CONFIG_TERMINATOR_MS)
LEAD = int(CONFIG_LEAD_MS)
# I-3 (Task 7 review 1): at DS12991 Table 38's slow -40-85 C corner a 100 ms field gap lasts
# 102.9 ms, over the 102.5 ms tolerance, so no frame is readable there, abandoned or not.
UNREADABLE_CORNER = "slow -40-85C"
GRID_DECODERS = (DEC_MAX, DEC, OWN_1KHZ)


# ---------------------------------------------------------------------- the ruling as a wire

def model(frame, events, gaps=None, marked=False):
    """The wire the rulings give for `frame` (whole-ms segments, lead first) and late ticks
    `events`, each (j, w): the late tick lands w ms into segment j of what is then playing
    (an abandon's LOW, if the attempt has one, is its segment 0; after a late tick in the
    tail, what is left of the tail is segment 0; segments past the attempt's end are its
    replay's, if it has one). `gaps[i]` is the gap between event i's tick and the one before
    it; by default the least it can be, max(2, w - width + 1). Returns a dict:
      wire       the (level, ms) played;
      times      the ms from the frame's start of each late tick, and then of the end;
      info       per event, what the late tick did: "lead", "low" or "to lead" (it
                 abandoned), or "tail" (it did not);
      seq        the (level, ms, role) still to play after the last event, the replay
                 included if one is due;
      pulse_at   the ms from the frame's start to the first config pulse of the last
                 attempt, the one whose end arms: where its announcement is.

    The rulings: inside the frame's lead, restart the lead. Inside the tail, nothing: the
    tail plays on, and ends on the first tick at least its width after it began, so a late
    tick past its end lengthens it (F-R11c). Elsewhere, LOW for 100 ms in all, counting the
    LOW already on the line; then the fresh lead and the whole frame (F-R11a). Straight to
    the lead instead: a LOW already 100 ms long, and a field or intra-field gap that has run
    250 ms. F-R11a said 300 ms; on the supervisor's clock that let the witness record a 299 ms
    gap at 304.6 ms (see ABANDONED_GAP_TO_LEAD_MS; ratified as F-R11b). And a marked attempt
    never arms: after its terminator the whole frame plays again (F-R12a). An attempt is
    marked by a gap over 103 ms in it, the gap of the late tick that starts it included, or,
    with `marked`, from its start: the first attempt after a power-up or reset (F-R14). In a
    marked attempt a late tick in the first preamble pulse goes straight to the lead, without
    the LOW (F-R15)."""
    n = len(frame)
    whole = [(lv, ms, "lead" if i == 0 else "tail" if i == n - 2 else "term" if i == n - 1
              else "first" if i == 1 else "body") for i, (lv, ms) in enumerate(frame)]
    seq = list(whole)
    wire, times, info, t, pulse_at = [], [], [], 0, LEAD
    for i, (j, w) in enumerate(events):
        if marked and j >= len(seq):           # in the replay: the marked attempt ended
            wire += [(lv, ms) for lv, ms, _ in seq]
            t += sum(ms for _, ms, _ in seq)
            j -= len(seq)
            seq, marked, pulse_at = list(whole), False, t + LEAD
        wire += [(lv, ms) for lv, ms, _ in seq[:j]]
        t += sum(ms for _, ms, _ in seq[:j])
        level, ms, role = seq[j]
        g = gaps[i] if gaps is not None else max(2, w - ms + 1)
        marked = marked or g > 103
        wire.append((level, w))
        t += w
        times.append(t)
        if role == "tail":
            seq = ([(1, ms - w, "tail")] if w < ms else []) + seq[j + 1:]
            info.append("tail")
            continue
        if role == "lead":
            seq, pulse_at = list(whole), t + LEAD
            info.append("lead")
            continue
        if level == 0 and role == "first" and marked:
            seq, pulse_at = list(whole), t + LEAD
            info.append("to lead")
            continue
        if level == 0:
            low_on_the_line = 0
            for lv, ms in reversed(wire):
                if lv != 0:
                    break
                low_on_the_line += ms
            low = TERM - low_on_the_line
            if low <= 0:
                seq, pulse_at = list(whole), t + LEAD
                info.append("to lead")
                continue
        elif w >= 250:
            seq, pulse_at = list(whole), t + LEAD
            info.append("to lead")
            continue
        else:
            low = TERM
        seq, pulse_at = [(0, low, "low")] + list(whole), t + low + LEAD
        info.append("low")
    if marked:
        pulse_at = t + sum(ms for _, ms, _ in seq) + LEAD
        seq = seq + list(whole)
    wire += [(lv, ms) for lv, ms, _ in seq]
    times.append(t + sum(ms for _, ms, _ in seq))
    return dict(wire=wire, times=times, info=info, seq=seq, pulse_at=pulse_at)


def model_wire(frame, events, gaps=None, marked=False):
    """model's (wire, times, info)."""
    m = model(frame, events, gaps, marked)
    return m["wire"], m["times"], m["info"]


def merged(wire):
    out = []
    for level, ms in wire:
        if out and out[-1][0] == level:
            out[-1] = (level, out[-1][1] + ms)
        else:
            out.append((level, ms))
    return out


# ------------------------------------------------------------- the supervisor, every ms

THEN = (("cfg_idle",),)


def ticked_wire(frame, events, gaps, marked=False):
    """The same frame and late ticks through supervisor_tick, ticked every ms but before each
    late tick: the tick before it is gaps[i] ms earlier; with `marked`, the frame starts
    marked, as the first after a power-up or reset does. Returns (merged wire, end ms): the
    end is the tick on which the frame's deferred actions run."""
    _, times, _ = model_wire(frame, events, gaps, marked)
    skipped = set()
    for (j, w), late, g in zip(events, times, gaps):
        skipped |= set(range(late - g + 1, late))
    s = replace(battery_settled_state(0),
                player=FramePlayer(tuple(frame), 0, THEN, long_gap=marked),
                cfg_net=frame[0][0], last_tick_ms=0, framed_since_power_up=True)
    level, changes, t = frame[0][0], [0], 0
    while True:
        t += 1
        if t in skipped:
            continue
        s, o = supervisor_tick(s, GOOD_RAW, t, BUILD)
        net = 1 - o.cfg_pulse_mcu
        if net != level:
            changes.append(t)
            level = net
        if s.player is None or s.player.then is not THEN:
            break
        assert t < times[-1] + 10_000, "the frame did not end"
    wire = [(frame[0][0] if i % 2 == 0 else 1 - frame[0][0], b - a)
            for i, (a, b) in enumerate(zip(changes, changes[1:]))]
    return wire, t


def random_events(rng, frame, n, in_bound=True, marked=False):
    """n late ticks in successive attempts, each in a random segment of what is then playing
    (a marked attempt's replay included): inside it, or at its end by a stall of 1-103 ms
    (to 300 if not in_bound). Each with a gap g that is possible for it: mostly within 5 ms
    of the least, and a quarter of the time up to 300 ms, past F-R12a's 103 ms bound.
    `marked`: the frame starts marked (F-R14). Returns (events, gaps)."""
    events, gaps = [], []
    for _ in range(n):
        seq = model_seq_after(frame, events, gaps, marked)
        j = rng.randrange(len(seq))
        ms = seq[j][1]
        if rng.random() < 0.5 and ms >= 2:
            w = rng.randint(2, ms)
        else:
            w = ms + rng.randint(1, 103 if in_bound else 300)
        least = max(2, w - ms + 1)
        if rng.random() < 0.25:
            g = rng.randint(least, max(least, min(w, 300)))
        else:
            g = rng.randint(least, min(w, least + 5))
        events.append((j, w))
        gaps.append(g)
    return events, gaps


def model_seq_after(frame, events, gaps=None, marked=False):
    """The (level, ms) segments still to play after `events`."""
    return [(lv, ms) for lv, ms, _ in model(frame, events, gaps, marked)["seq"]]


# ------------------------------------------------------------------- checks of one wire

def record(wire, scale):
    """From an armed-LOW baseline, the line HIGH from 1000 ms; LOW after the replay."""
    tr, t = [Transition(0.0, 0)], 1000.0
    for level, ms in merged(wire):
        if level != tr[-1].level:
            tr.append(Transition(t, level))
        t += ms * scale
    return tr, t + 2000.0


def judge(truth, frame, events, scale_name, decoders=GRID_DECODERS, gaps=None,
          marked=False):
    """Decode the model's wire under each decoder: a list of (dose_or_volume, wrong,
    replay_announced) per decoder. `marked`: the frame starts marked (F-R14)."""
    m = model(frame, events, gaps, marked)
    scale = CLOCK_SCALES[scale_name]
    tr, end = record(m["wire"], scale)
    at = 1000.0 + m["pulse_at"] * scale
    return [verdict(truth, decode(tr, dec, record_end_ms=end), dec, at) for dec in decoders]


def judge_from(truth, frame, events, scale_name, start_ms, decoders=GRID_DECODERS,
               gaps=None, marked=False):
    """judge, for a record that starts start_ms into the model's wire (inside the frame) and
    holds the rest of it: (dose_or_volume, wrong, announced at the last attempt's first
    pulse) per decoder."""
    m = model(frame, events, gaps, marked)
    scale = CLOCK_SCALES[scale_name]
    tr, end = record(m["wire"], scale)
    tr = cut(tr, 1000.0 + start_ms * scale)
    at = 1000.0 + m["pulse_at"] * scale
    return [verdict(truth, decode(tr, dec, record_end_ms=end), dec, at) for dec in decoders]


def cut(tr, start):
    """The record `tr` begun at `start` instead: the level then, and every edge after it."""
    level = [x for x in tr if x.t_ms <= start][-1].level
    return [Transition(start, level)] + [x for x in tr if x.t_ms > start]


def verdict(truth, ev, dec, announce_at):
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    wrong = any((a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
                 a.policy_generation) != truth for a in anns)
    dose = any(isinstance(e, Dose) for e in ev) or volume_ul(ev, dec) != 0.0
    return dose, wrong, any(abs(a.t_ms - announce_at) < 1e-6 for a in anns)


def replay_may_be_lost(frame, events, scale_name):
    """Where the rulings lose the announcement of the attempt that arms: I-3's unreadable
    corner only. CHANGED BY FIX ROUND 2b (ruling F-R12a): before, also an abandon that went
    straight to the lead from a gap of 250 ms or more (the partial and the attempt after it
    one scan of five or more fields, a Fault). Such a gap always ends on a tick more than
    103 ms after the one before it (a 100 ms gap stalled 151 ms or more), so that attempt is
    marked and never arms: its replay, after its terminator and a fresh lead, does."""
    return scale_name == UNREADABLE_CORNER


# ------------------------------------------------------------------------------ the tests

def test_the_late_threshold_is_derived_from_the_timing_budget():
    """A tick g ms after the last writes its edge g - 1 ms late; I-3 leaves 0.6 ms for it."""
    assert (TICK_MS, EDGE_JITTER_ALLOWANCE_MS) == (1, 0.6)
    assert FRAME_LATE_TICK_MS == 2
    # The gap rule: past every gap within Task 13's bound (100 + 103 ms), and short enough that
    # the slowest Table 38 corner records it under the witness's 300 ms three-field tail.
    assert ABANDONED_GAP_TO_LEAD_MS == 250 and CONFIG_OLD_TAIL_MIN_MS == 300
    slowest = max(CLOCK_SCALES.values())
    assert 100 + 103 < ABANDONED_GAP_TO_LEAD_MS
    assert (ABANDONED_GAP_TO_LEAD_MS - 1) * slowest + 2.5 < CONFIG_OLD_TAIL_MIN_MS


@pytest.mark.parametrize("truth", [(1, False, False, 0), (4, True, True, 7)])
def test_a_tick_1_ms_after_the_last_never_abandons_and_one_2_ms_after_does_but_in_the_tail(
        truth):
    """Every segment, the late tick 2 ms after the one before it, inside the segment and at
    its end: the supervisor plays the model's wire. Ticked every ms, the frame plays once.
    CHANGED BY FIX ROUND 2 (ruling F-R11c). Before: every such wire differed from the frame
    (every late tick abandoned). Now a late tick in the tail leaves the frame as it was, or,
    past the tail's end, lengthens the tail by its lateness; everywhere else it abandons."""
    frame = frame_of(truth)
    tail = len(frame) - 2
    assert ticked_wire(frame, [], [])[0] == merged(list(frame))
    for j, (_, ms) in enumerate(frame):
        for w in sorted({2, ms, ms + 1}):
            wire, _ = ticked_wire(frame, [(j, w)], [2])
            assert wire == merged(model_wire(frame, [(j, w)])[0]), (truth, j, w)
            if j == tail:
                longer = list(frame)
                longer[tail] = (1, max(ms, w))
                assert wire == merged(longer), (truth, w)
            else:
                assert wire != merged(list(frame)), (truth, j, w)


SHAPES_DENSE = [(1, False, False, 0), (3, False, True, 2), (4, True, True, 7)]


@pytest.mark.parametrize("truth", SHAPES_DENSE)
def test_a_late_tick_abandons_the_frame_and_replays_it(truth):
    """Replaces test_a_late_tick_lengthens_only_the_segment_it_ends (ruling F-R10, which a
    late tick no longer reaches but in the tail). One stall at the end of each segment in
    turn, 1, 29, 51, 103 or 300 ms: the supervisor's wire is the model's, and so it is the
    partial, the LOW (100 ms in all), the fresh lead and the whole frame.
    CHANGED BY FIX ROUND 2 (ruling F-R11c): at the tail's end, the tail lengthened by the
    stall and the frame's own terminator, the frame ending the stall later."""
    frame = frame_of(truth)
    tail = len(frame) - 2
    for j, (_, ms) in enumerate(frame):
        for stall in (1, 29, 51, 103, 300):
            events = [(j, ms + stall)]
            wire, end = ticked_wire(frame, events, [stall + 1])
            model, times, info = model_wire(frame, events)
            assert wire == merged(model), (truth, j, stall)
            assert end == times[-1]
            if j == tail:
                # F-R12a (fix round 2b): a stall of 103 ms is a 104 ms gap between ticks,
                # past the bound, so the frame then plays again before it arms.
                again = sum(ms for _, ms in frame) if stall + 1 > TICK_GAP_BOUND_MS else 0
                assert info == ["tail"] and end == sum(ms for _, ms in frame) + stall + again
            else:
                assert info != ["tail"] and model[-len(frame):] == list(frame)


def test_the_model_is_the_supervisor_wire_for_wire():
    """100 random frames with 1-3 late ticks each, in random segments of successive
    attempts, inside them or past their ends by up to 300 ms (the slow test below: 2000)."""
    check_identity(range(100))


@pytest.mark.slow
@pytest.mark.parametrize("chunk", range(20))
def test_the_model_is_the_supervisor_wire_for_wire_on_2000_frames(chunk):
    check_identity(range(chunk * 100, chunk * 100 + 100))


def check_identity(seeds):
    abandons = 0
    for seed in seeds:
        rng = random.Random(seed)
        truth = rng.choice(ALL_SHAPES)
        frame = frame_of(truth)
        marked = seed % 3 == 0                  # the first frame after a reset (F-R14)
        events, gaps = random_events(rng, frame, rng.randint(1, 3), in_bound=seed % 2 == 0,
                                     marked=marked)
        wire, end = ticked_wire(frame, events, gaps, marked)
        model, times, _ = model_wire(frame, events, gaps, marked)
        assert wire == merged(model), (seed, truth, events, gaps, marked)
        assert end == times[-1], (seed, truth, events)
        abandons += len(events)
    assert abandons >= len(seeds)


def grid_events(frame, inside_step=1, stalls=range(1, 301)):
    """Every segment: a late tick inside it at every inside_step ms from 2 ms, and at its end
    by each stall."""
    for j, (_, ms) in enumerate(frame):
        for w in sorted(set(range(2, ms + 1, inside_step)) | {ms}):
            yield [(j, w)]
        for stall in stalls:
            yield [(j, ms + stall)]


def longest_gaps(frame, events):
    """For one late tick, the longest gap between ticks it can follow, to 300 ms: the
    previous tick at most w ms back (where the segment began) and 300 ms."""
    (j, w), = events
    return [max(max(2, w - frame[j][1] + 1), min(w, 300))]


def check_grid(truths, inside_step, stalls, scales=tuple(CLOCK_SCALES), long_gaps=False):
    """long_gaps: each late tick after the longest gap it can follow (longest_gaps), not
    the shortest, so that the gap is past TICK_GAP_BOUND_MS wherever it can be (F-R12a)."""
    n = 0
    for truth in truths:
        frame = frame_of(truth)
        for events in grid_events(frame, inside_step, stalls):
            gaps = longest_gaps(frame, events) if long_gaps else None
            for scale_name in scales:
                may_lose = replay_may_be_lost(frame, events, scale_name)
                for dose, wrong, replay in judge(truth, frame, events, scale_name, gaps=gaps):
                    assert not dose, (truth, events, scale_name)
                    assert not wrong, (truth, events, scale_name)
                    assert replay or may_lose, (truth, events, scale_name)
                    n += 1
    return n


# Stalls past each segment's end: Task 13's bound and past it to 300 ms, with the edges of
# the 250 ms gap rule (a 100 ms field gap stalled 150 ms, an intra gap stalled 230 ms).
DEFAULT_STALLS = (1, 2, 3, 16, 29, 51, 80, 81, 103, 149, 150, 199, 200, 229, 230, 280, 300)


@pytest.mark.parametrize("rev, gen", [(rev, gen) for rev in (1, 2, 3, 4) for gen in (0, 3, 7)])
def test_no_abandon_anywhere_counts_a_dose_or_announces_wrong(rev, gen):
    """Replaces test_no_late_tick_in_any_segment_of_any_frame_counts_a_dose. Every segment,
    a late tick inside it every 7 ms and past its end by DEFAULT_STALLS, at the five clock
    corners, under DEC_MAX, DEC and own-1kHz: never a Dose, never volume, never a wrong
    announcement, and the replay announced wherever the ruling allows (the slow test below:
    all 128 frames, 1 ms steps, every stall to 300 ms)."""
    truths = [(rev, air, flt, gen) for air in (False, True) for flt in (False, True)]
    assert check_grid(truths, 7, DEFAULT_STALLS) > 0


@pytest.mark.slow
@pytest.mark.parametrize("truth", ALL_SHAPES)
def test_no_abandon_anywhere_counts_a_dose_or_announces_wrong_full_grid(truth):
    check_grid([truth], 1, range(1, 301))


@pytest.mark.parametrize("rev", [1, 2, 3, 4])
def test_no_abandon_after_a_gap_past_the_bound_counts_a_dose_or_announces_wrong(rev):
    """F-R12a (fix round 2b): the grid above, each late tick after the longest gap it can
    follow, so past TICK_GAP_BOUND_MS wherever it can be and the attempt then replayed: no
    Dose, no volume, no wrong announcement, and the attempt that arms announced (the slow
    test below: all 128 frames, 1 ms steps, every stall to 300 ms)."""
    truths = [(rev, False, False, 0), (rev, True, True, 7)]
    assert check_grid(truths, 7, DEFAULT_STALLS, long_gaps=True) > 0


@pytest.mark.slow
@pytest.mark.parametrize("truth", ALL_SHAPES)
def test_no_abandon_after_a_gap_past_the_bound_counts_a_dose_or_announces_wrong_full_grid(
        truth):
    check_grid([truth], 1, range(1, 301), long_gaps=True)


# ---------------------------------- records that start inside the frame (re-review 1, N-1)

def inside_starts(frame):
    """Where a record may start inside the frame: the middle of the lead and of every gap
    before the tail (a field or intra-field gap)."""
    t, out = 0, []
    for j, (level, ms) in enumerate(frame[:-2]):
        if level == 1:
            out.append((j, t + ms // 2))
        t += ms
    return out


def inside_events(frame, start_seg, inside_step, stalls):
    """A late tick in every segment after start_seg, the tail and terminator included:
    inside it every inside_step ms from 2, and at its end by each stall."""
    for j in range(start_seg + 1, len(frame)):
        ms = frame[j][1]
        for w in sorted(set(range(2, ms + 1, inside_step)) | {ms}):
            yield [(j, w)]
        for stall in stalls:
            yield [(j, ms + stall)]


def check_inside_grid(truths, inside_step, stalls, scales=tuple(CLOCK_SCALES),
                      long_gaps=False):
    n = 0
    for truth in truths:
        frame = frame_of(truth)
        for start_seg, start_ms in inside_starts(frame):
            for events in inside_events(frame, start_seg, inside_step, stalls):
                gaps = longest_gaps(frame, events) if long_gaps else None
                m = model(frame, events, gaps)
                # the attempt that arms starts after the record's start, so its
                # announcement is on the record: after an abandon, or a replay (F-R12a)
                replayed = m["info"] != ["tail"] or m["pulse_at"] > LEAD
                for scale_name in scales:
                    may_lose = replay_may_be_lost(frame, events, scale_name)
                    for dose, wrong, replay in judge_from(truth, frame, events, scale_name,
                                                          start_ms, gaps=gaps):
                        assert not dose, (truth, start_ms, events, scale_name)
                        assert not wrong, (truth, start_ms, events, scale_name)
                        assert replay or may_lose or not replayed, (truth, start_ms, events,
                                                                    scale_name)
                        n += 1
    return n


@pytest.mark.parametrize("truth, start_seg", [
    ((3, False, False, 0), 6), ((3, True, True, 5), 6), ((4, False, True, 2), 8)])
def test_re_review_1s_late_tick_in_the_tail_announces_nothing_wrong(truth, start_seg):
    """N-1 (Task 7 re-review 1), pinned through supervisor_tick: a tick 2 ms late 725 ms
    into the tail, and a record that starts in the gap three fields from the frame's end
    (rev 3: the field gap after the preamble; rev 4: the intra gap after rev pulse 1). Under
    F-R11a the tail was abandoned and the record read [rev field, flags+1, gen+1] closed by a
    725 ms tail and the abandon's LOW as a frame from before Task 7: (1, F, F, None),
    (4, T, F, None) and (3, F, T, None). Under F-R11c the tail plays on: no Dose, no volume,
    and no announcement that is not the truth, under the box's own decoders and the grid's."""
    frame = frame_of(truth)
    tail = len(frame) - 2
    wire, _ = ticked_wire(frame, [(tail, 725)], [2])
    assert wire == merged(list(frame))
    start_ms = sum(ms for _, ms in frame[:start_seg]) + frame[start_seg][1] // 2
    tr, end = record(wire, 1.0)
    tr = cut(tr, 1000.0 + start_ms)
    for dec in list(decoders_for(*truth[:3])) + list(GRID_DECODERS):
        dose, wrong, _ = verdict(truth, decode(tr, dec, record_end_ms=end), dec, None)
        assert (dose, wrong) == (False, False), (truth, dec)


@pytest.mark.parametrize("rev", [1, 2, 3, 4])
def test_no_record_that_starts_inside_the_frame_counts_a_dose_or_announces_wrong(rev):
    """Re-review 1's missing grid (N-1): a record that starts in the lead or any gap of the
    frame, crossed with a late tick in every later segment, the tail included, inside it
    every 23 ms and past its end by DEFAULT_STALLS, at the five corners, under DEC_MAX, DEC
    and own-1kHz: no Dose, no volume, no wrong announcement, and an abandoned frame's replay
    announced wherever the ruling allows (the slow test below: all 128 frames, 1 ms steps)."""
    truths = [(rev, False, False, 0), (rev, True, False, 3), (rev, True, True, 7)]
    assert check_inside_grid(truths, 23, DEFAULT_STALLS) > 0


@pytest.mark.slow
@pytest.mark.parametrize("truth", ALL_SHAPES)
def test_no_record_that_starts_inside_the_frame_counts_a_dose_or_announces_wrong_full_grid(
        truth):
    check_inside_grid([truth], 1, DEFAULT_STALLS)


@pytest.mark.parametrize("rev", [1, 2, 3, 4])
def test_no_record_that_starts_inside_the_frame_and_a_gap_past_the_bound_announces_wrong(rev):
    """The inside-record grid with each late tick after the longest gap it can follow
    (F-R12a): the same requirements (the slow test below: all 128 frames, 1 ms steps)."""
    truths = [(rev, True, False, 3)]
    assert check_inside_grid(truths, 23, DEFAULT_STALLS, long_gaps=True) > 0


@pytest.mark.slow
@pytest.mark.parametrize("truth", ALL_SHAPES)
def test_no_record_that_starts_inside_the_frame_and_a_gap_past_the_bound_full_grid(truth):
    check_inside_grid([truth], 1, DEFAULT_STALLS, long_gaps=True)


@pytest.mark.parametrize("stall", [81, 103, 150, 300])
def test_a_pulse_stalled_past_80_ms_leaves_a_low_over_100_ms_that_is_never_a_dose(stall):
    """V1's open edge, pinned. A config pulse whose end a tick reaches 81 ms or more late is
    a LOW longer than CONFIG_TERMINATOR_MS with ARM off (the abandon then goes straight to
    the lead). It never decodes as a Dose or volume, and the replay is announced."""
    for truth in [(1, False, False, 0), (3, True, False, 4), (4, True, True, 7)]:
        frame = frame_of(truth)
        for j in [i for i, (lv, _) in enumerate(frame) if lv == 0][:-1]:
            events = [(j, 20 + stall)]
            wire, _, info = model_wire(frame, events)
            assert info == ["to lead"] and (0, 20 + stall) in merged(wire)
            for scale_name in CLOCK_SCALES:
                if scale_name == UNREADABLE_CORNER:
                    continue
                for dose, wrong, replay in judge(truth, frame, events, scale_name,
                                                 decoders_for(*truth[:3])):
                    assert (dose, wrong, replay) == (False, False, True), (truth, j, stall)


def test_a_late_tick_in_the_tail_never_abandons_and_only_lengthens_it():
    """Ruling F-R11c. Replaces test_the_gap_rule_never_applies_to_the_tail, which pinned
    F-R11a's abandon in the tail: the LOW at any w, the replay announced. Now a late tick
    anywhere in the tail, including 250 ms or more into it, leaves the frame alone; one past
    its end lengthens it. The frame's own announcement stands, with no replay, unless the
    late tick's gap is past TICK_GAP_BOUND_MS (F-R12a, fix round 2b: 1553 ms is a 104 ms
    gap): then the frame plays again after its terminator, and the replay is announced."""
    truth = (2, True, False, 3)
    frame = frame_of(truth)
    tail = len(frame) - 2
    for w in (2, 249, 250, 251, 300, 725, 1399, 1400, 1450, 1553):
        model, times, info = model_wire(frame, [(tail, w)])
        assert info == ["tail"]
        longer = list(frame)
        longer[tail] = (1, max(LEAD, w))
        g = max(2, w - frame[tail][1] + 1)          # a tick past the tail's end ends it
        if g > TICK_GAP_BOUND_MS:
            longer += list(frame)
        assert merged(model) == merged(longer)
        assert ticked_wire(frame, [(tail, w)], [g]) == (merged(longer), times[-1])
        for dose, wrong, announced in judge(truth, frame, [(tail, w)], "nominal"):
            assert (dose, wrong, announced) == (False, False, True), w


@pytest.mark.parametrize("scale_name, stall_ms", [
    ("nominal", 51), ("fast 0-85C", 29), ("fast -40-85C", 22)])
def test_review_1s_stalled_last_pulse_forges_nothing(scale_name, stall_ms):
    """Review 1's forgeries (Task 7, I-1), pinned: the last config pulse stalled by the
    smallest stall that forged 200 uL under DEC_MAX at that clock, ticked every ms.
    CHANGED BY FIX ROUND 1b (ruling F-R11a). Before: the pulse played 20 + stall ms and the
    tail its full 1450 ms after it (F-R10). Now the late tick abandons: the pulse's LOW runs
    on to the terminator's length in all (100 ms; 50 since Step 9t, or the stalled pulse's own
    length if that is longer), then a fresh lead and the replay, which is announced."""
    for truth in [(rev, air, flt, gen) for rev in (1, 4) for air in (False, True)
                  for flt in (False, True) for gen in (0, 7)]:
        frame = frame_of(truth)
        last = len(frame) - 3                      # ... last pulse, tail, terminator
        assert frame[last] == (0, 20) and frame[last + 1] == (1, LEAD)
        events = [(last, 20 + stall_ms)]
        wire, _ = ticked_wire(frame, events, [stall_ms + 1])
        assert wire == merged(model_wire(frame, events)[0])
        assert wire[-len(frame) - 1:-len(frame) + 1] == [(0, max(TERM, 20 + stall_ms)), (1, LEAD)]
        for dose, wrong, replay in judge(truth, frame, events, scale_name):
            assert (dose, wrong, replay) == (False, False, True), (truth, scale_name)


# ------------------------------------------- a gap past the bound never arms (ruling F-R12a)

@pytest.mark.parametrize("gap, again", [(TICK_GAP_BOUND_MS, False),
                                        (TICK_GAP_BOUND_MS + 1, True)])
def test_a_gap_past_the_bound_in_an_attempt_plays_the_frame_again_before_it_arms(gap, again):
    """One late tick 725 ms into the tail, where it abandons nothing, through supervisor_tick:
    after a gap of 103 ms (TICK_GAP_BOUND_MS) the frame ends and arms; after 104 ms, its
    terminator is followed by a fresh lead and the whole frame, and only that end runs the
    deferred actions."""
    for truth in [(1, False, False, 0), (4, True, True, 7)]:
        frame = frame_of(truth)
        events = [(len(frame) - 2, 725)]
        wire, end = ticked_wire(frame, events, [gap])
        assert wire == merged(list(frame) * (2 if again else 1)), (truth, gap)
        assert end == sum(ms for _, ms in frame) * (2 if again else 1)
        assert wire == merged(model_wire(frame, events, [gap])[0])


def test_the_replay_after_a_long_gap_keeps_the_terminator():
    """F-R12a as ruled held the line HIGH from the tail into the fresh lead. Decoded, that is
    one scan of the attempt's fields and the replay's, eight or more: a Fault, with neither
    announced. With the attempt's terminator kept (what replay_after_a_long_gap does, the
    shape of two back-to-back frames), both are announced, and both are the truth."""
    for truth in [(1, False, False, 0), (2, True, False, 3), (4, True, True, 7)]:
        frame = list(frame_of(truth))
        for scale_name in CLOCK_SCALES:
            if scale_name == UNREADABLE_CORNER:
                continue
            scale = CLOCK_SCALES[scale_name]
            for kept, first in [(True, frame), (False, frame[:-1])]:
                wire = first + frame
                tr, end = record(wire, scale)
                replay_at = 1000.0 + (sum(ms for _, ms in first) + LEAD) * scale
                for dec in GRID_DECODERS:
                    ev = decode(tr, dec, record_end_ms=end)
                    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
                    dose, wrong, replay = verdict(truth, ev, dec, replay_at)
                    assert not dose and not wrong
                    assert (len(anns), replay) == ((2, True) if kept else (0, False)), (
                        truth, scale_name, kept)


def test_one_stall_past_the_bound_in_a_field_gap_arms_only_after_an_announced_replay():
    """Re-review 1's concern, the 407095c case of 1.62 M unannounced decodes, on the board: a
    300 ms stall in a field gap and none after it. The attempt the abandon starts is merged
    with the partial and unreadable; it never arms (F-R12a). Its terminator, a fresh lead and
    the replay follow, and the replay is announced and arms."""
    board = SCENARIOS["one_stall_past_the_bound_in_a_field_gap"]()
    a, b = FIELD_GAP_STALL_MS
    (arm_at, level), = board.arm_writes
    assert level == 1 and arm_at == b + 2 * frame_ms()
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert volume_ul(ev, dec) == 0.0 and not [e for e in ev if isinstance(e, Dose)]
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert [x.t_ms for x in anns] == [b + frame_ms() + LEAD]


# ------------------------------------------- stall storms and single late ticks on the board

def test_one_late_tick_in_the_preamble_closes_the_partial_and_the_replay_is_announced():
    """One 1 ms stall 5 ms into the first preamble pulse. CHANGED AT TASK 7 FIX ROUND 3
    (rulings F-R14 and F-R15, option (i)): the first frame after power-up is marked, so the late
    tick in its first preamble pulse ends the pulse at once and restarts the lead (no abandon
    LOW); the restarted attempt, still the first frame, completes and plays again, and ARM
    rises at the replay's end, 2 * frame_ms() after the late tick. Only the replay is read as
    an announcement. Before: the pulse ran on as a 100 ms abandon LOW, then a lead and the
    replay, which armed at pulse_start + TERM + frame_ms() (6130; now 9616). The kinds of
    event are unchanged."""
    board = SCENARIOS["one_late_tick_in_the_first_frames_preamble"]()
    late = ONE_LATE_TICK_MS + 1
    pulse_start = 1000 + LEAD
    assert board.arm_writes == [(late + 2 * frame_ms(), 1)]
    lows = [(x.t_ms, nxt.t_ms) for x, nxt in zip(board.tr, board.tr[1:]) if x.level == 0]
    assert lows[0] == (pulse_start, late)
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert [type(e).__name__ for e in ev] == ["Fault", "Fault", "ConfigAnnouncement"]
        assert [e.t_ms for e in ev if isinstance(e, ConfigAnnouncement)] == [
            late + frame_ms() + LEAD]                               # the arming replay
        assert volume_ul(ev, dec) == 0.0


def test_a_stall_storm_never_arms_and_the_box_arms_once_ticks_are_on_time():
    """STORM_STALLS: 12 stalls of 1-300 ms over 18 s, in leads, pulses, gaps, tails and
    abandon LOWs. ARM never rises during it; it rises once, at the end of an attempt with no
    gap past TICK_GAP_BOUND_MS, and that attempt is announced. The record has no Dose, no
    volume and no wrong announcement.

    CHANGED BY FIX ROUND 2 (F-R11c) AND 2b (F-R12a). At 407095c: ARM at 22378, a LOW and a
    whole frame after the last stall, which abandoned the attempt it fell in. At 8856ce5:
    that stall, 300 ms in a tail, only lengthened it, and the attempt it fell in armed at
    19859 with no readable announcement: it began on the stall before, 300 ms in the field
    gap after the preamble, which went straight to the lead (F-R11b) and merged the partial
    with it (a strict xfail on every-arm-has-an-announcement). Now both stalls are gaps past
    the bound, so that attempt is marked: after its terminator the frame plays again, and
    the replay, announced, arms."""
    board = SCENARIOS["a_stall_storm_through_the_first_frame"]()
    (arm_at, level), = board.arm_writes
    assert level == 1 and arm_at > STORM_END_MS
    (a2, b2), (a1, b1) = STORM_STALLS[-2:]
    assert b2 - a2 + 1 > TICK_GAP_BOUND_MS and b1 - a1 + 1 > TICK_GAP_BOUND_MS
    marked_end = b2 + frame_ms()                             # the attempt begun at b2
    assert arm_at == marked_end + frame_ms()                 # then the replay
    tail_start = marked_end - TERM - LEAD
    assert tail_start <= a1 and b1 < tail_start + LEAD       # the last stall in its tail
    rise = max(x.t_ms for x in board.tr if x.level == 1 and x.t_ms <= a2)
    assert b2 - rise >= ABANDONED_GAP_TO_LEAD_MS             # went straight to the lead
    assert [(x.t_ms, x.level) for x in board.tr if marked_end - TERM <= x.t_ms <= marked_end
            ] == [(marked_end - TERM, 0), (marked_end, 1)]  # its terminator, then the lead
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert volume_ul(ev, dec) == 0.0 and not [e for e in ev if isinstance(e, Dose)]
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert [a.t_ms for a in anns] == [marked_end + LEAD]


def test_a_stall_storm_within_the_bound_arms_announced_and_late_ticks_in_a_tail_do_not_abandon():
    """BOUNDED_STORM_STALLS (fix round 2): 18 stalls of 1-103 ms. An attempt whose two late
    ticks both fell in its tail completes (ruling F-R11c: they abandoned nothing) and is
    announced. The box arms once, at the end of an announced attempt, under every grid decoder,
    with nothing else announced; no Dose and no volume. The tube reset's persist waits for the
    same tick.

    CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14). Before, the attempt with the two tail ticks
    armed, at 12299, mid-storm. It is the first frame since power-up, so now it plays again
    instead; later stalls abandon each replay, and the box arms at 23568, one frame after the
    last stall, on the attempt begun there, which is announced."""
    board = SCENARIOS["a_stall_storm_within_the_bound"]()
    (arm_at, level), = board.arm_writes
    assert level == 1 and arm_at == BOUNDED_STORM_END_MS + frame_ms()
    first = min(e.t_ms for e in board.events(DEC_MAX)
                if isinstance(e, ConfigAnnouncement)) - LEAD   # the completed first frame
    first_end = first + frame_ms()
    tail = (first_end - TERM - LEAD, first_end - TERM)
    in_tail = [(a, b) for a, b in BOUNDED_STORM_STALLS if tail[0] <= a and b < tail[1]]
    assert len(in_tail) == 2
    assert not [(a, b) for a, b in BOUNDED_STORM_STALLS
                if first < b <= first_end and (a, b) not in in_tail]
    assert [(x.t_ms, x.level) for x in board.tr if first_end - TERM <= x.t_ms <= first_end
            ] == [(first_end - TERM, 0), (first_end, 1)]  # its terminator, then the replay
    attempt_start = arm_at - frame_ms()
    assert not [(a, b) for a, b in BOUNDED_STORM_STALLS if attempt_start < b <= arm_at]
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert volume_ul(ev, dec) == 0.0 and not [e for e in ev if isinstance(e, Dose)]
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert [a.t_ms for a in anns] == [first + LEAD, attempt_start + LEAD]
    assert board.persists == [(arm_at, 0)]


def test_a_stall_storm_keeps_the_status_cadence_and_defers_the_persist_to_the_frames_end():
    """The status line through the storm: every line says `announcing` until ARM rises, and
    the heartbeat holds, a line at least every REPORT_HEARTBEAT_MS plus the stall that
    delayed it. The tube reset mid-storm makes a persist of 0 due; it waits while the frame
    plays and is written on the tick the replay ends, the tick ARM rises."""
    board = SCENARIOS["a_stall_storm_through_the_first_frame"]()
    arm_at = board.arm_writes[0][0]
    reports = [(t, parse_status_line(line)) for t, line in board.lines]
    for t, r in reports:
        if 1000 <= t < arm_at:
            assert not r.armed and r.why & REASON_ANNOUNCING, (t, r)
    longest_stall = max(b - a for a, b in STORM_STALLS)
    times = [t for t, _ in reports]
    assert max(b - a for a, b in zip(times, times[1:])) <= REPORT_HEARTBEAT_MS + longest_stall
    assert STORM_TUBE_PRESS_MS[0] + 2000 < arm_at
    assert board.persists == [(arm_at, 0)]


# ------------------------------- M-5 is the platform's, not the core's (rulings F-R13, F-R13b)

def gate_closure_in_an_armed_stall(stall_ms, close_at_ms, closed_ms, reset_at_ms=None):
    """The default board, armed at ARMED_MS. 1000 ms later, c, the loop stalls: no tick in
    [c, c + stall_ms), so the gap between the ticks around it is stall_ms + 1. The gate
    closes close_at_ms after c (from -1, after the tick at c - 1 sampled) for closed_ms. With
    reset_at_ms the stall ends in reset_mcu() at c + reset_at_ms instead, a hang the IWDG
    ends. Returns the board, run to three frames past c."""
    c = ARMED_MS + 1000
    board = BoardModel(None)
    if stall_ms:
        board.stall(c, c + stall_ms)
    board.at(c + close_at_ms, gate=0)
    board.at(c + close_at_ms + closed_ms, gate=1)
    if reset_at_ms is not None:
        board.run(c + reset_at_ms)
        board.reset_mcu()
    return board.run(c + 3 * frame_ms() + 2000), c


@pytest.mark.parametrize("stall_ms, closed_ms", [(150, 110), (150, 140), (200, 180)])
def test_m5_hazard_a_gate_closure_inside_an_armed_stall_past_the_bound_forges_a_dose(
        stall_ms, closed_ms):
    """A HAZARD, PINNED, NOT A SAFETY CLAIM (Task 2 review 1, M-5; Task 7 re-review 2, N2-1;
    ruling F-R13). Armed, a stall of 150 or 200 ms with a gate closure of 110-180 ms inside
    it: no tick reads the closure, its HIGH is on the witness line before any tick runs, and
    the decoder counts it as a 50 uL Dose. No core rule can undo it; plan Task 13's IWDG
    rules (F-R13b) keep every stall under 103 ms on the box, which excludes it."""
    board, c = gate_closure_in_an_armed_stall(stall_ms, 0.5, closed_ms)
    ev = board.events(OWN_1KHZ)
    doses = [e for e in ev if isinstance(e, Dose)]
    assert [(d.onset_ms, d.completion_ms) for d in doses] == [(c + 0.5, c + 0.5 + closed_ms)]
    assert volume_ul(ev, OWN_1KHZ) == 50.0


@pytest.mark.parametrize("gap_ms, forges", [(TICK_GAP_BOUND_MS, False),
                                            (TICK_GAP_BOUND_MS + 1, True)])
def test_m5_hazard_the_forge_exists_past_a_103_ms_gap_and_not_at_it(gap_ms, forges):
    """M-5's boundary, the widest closure a gap can hide: from just after the tick before the
    stall to just before the tick after it. A gap of 103 ms between ticks hides at most
    102.8 ms, under the shortest certified dose (103 ms at 1 kHz): a ShortHigh, 0 uL. A gap
    of 104 ms hides 103.8 ms: a Dose. The bound F-R13b's rules keep is the forge's edge."""
    board, c = gate_closure_in_an_armed_stall(gap_ms - 1, -0.9, gap_ms - 0.2)
    ev = board.events(OWN_1KHZ)
    assert bool([e for e in ev if isinstance(e, Dose)]) == forges
    assert volume_ul(ev, OWN_1KHZ) == (50.0 if forges else 0.0)
    if not forges:
        assert any(isinstance(e, ShortHigh) for e in ev)


@pytest.mark.parametrize("hang_ms, closed_ms", [(101, 100), (101, 50), (140, 110)])
def test_m5_a_hang_the_iwdg_ends_in_a_reset_forges_nothing_when_the_closure_does_not_reopen_in_time(
        hang_ms, closed_ms):
    """A hang ended by a reset (the IWDG's), the closure inside it: within the bound (101 ms)
    no Dose; past it (140 ms) none either while the gate reopens under 50 ms before the reset,
    since the reset floats ARM low and ends the HIGH. Re-review 2's 200 ms hang with a 110 ms
    closure reopening 89 ms before the reset forges (next test): F-R13b's rule 1 excludes it."""
    board, _ = gate_closure_in_an_armed_stall(hang_ms + 1, 0.5, closed_ms,
                                              reset_at_ms=hang_ms - 0.5)
    ev = board.events(OWN_1KHZ)
    assert not [e for e in ev if isinstance(e, Dose)] and volume_ul(ev, OWN_1KHZ) == 0.0


def test_m5_hazard_a_hang_past_the_bound_forges_even_if_the_iwdg_resets():
    """A HAZARD, PINNED (re-review 2, m5hang.py): a 200 ms hang ended by reset_mcu(), a 110 ms
    closure inside it that reopens 89 ms before the reset: a 50 uL Dose, then the reset's
    Fault. So an IWDG timeout past the bound does not close M-5; rule 1 of F-R13b keeps the
    timeout plus gate-sample-to-kick under 103 ms."""
    board, c = gate_closure_in_an_armed_stall(201, 0.5, 110, reset_at_ms=199.5)
    ev = board.events(OWN_1KHZ)
    assert [(d.onset_ms, d.completion_ms) for d in ev if isinstance(d, Dose)] == [
        (c + 0.5, c + 110.5)]


# ------------------------------------ the first frame after a reset never arms (ruling F-R14)

def test_the_first_frame_after_power_up_plays_again_before_it_arms():
    """F-R14: a good power-up announces twice, back to back, and arms at the end of the
    second: the first frame since the power-up is marked, as if after an unbounded gap."""
    board = SCENARIOS["power_up_into_a_good_state"]()
    assert board.arm_writes == [(BATTERY_FIRST_OK_MS + 2 * frame_ms(), 1)]
    for dec in GRID_DECODERS:
        anns = [e for e in board.events(dec) if isinstance(e, ConfigAnnouncement)]
        assert [a.t_ms for a in anns] == [BATTERY_FIRST_OK_MS + LEAD,
                                          BATTERY_FIRST_OK_MS + frame_ms() + LEAD]


@pytest.mark.parametrize("generation", [0, 1])
@pytest.mark.parametrize("where", list(RESET_POINTS_MS))
def test_a_reset_anywhere_in_the_first_frame_arms_only_after_an_announced_replay(where,
                                                                                generation):
    """Re-review 2, N2-2: a reset at any of eight points of the first frame. At 705c726 six of
    them armed with no announcement on the record (the cut frame and the post-reset one
    merged into one Fault). Now the post-reset frame is marked: ARM rises once, at the end of
    its replay, whose announcement, the truth, is on the record under every grid decoder,
    with no Dose, no volume and no wrong announcement."""
    reset_at = BATTERY_FIRST_OK_MS + RESET_POINTS_MS[where]
    board = a_reset_mid_frame(reset_at, generation)
    (arm_at, level), = board.arm_writes
    assert level == 1 and arm_at > reset_at
    truth = (1, True, True, generation)
    frame = frame_of(truth)
    replay_from = arm_at - sum(ms for _, ms in frame)
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        dose, wrong, announced = verdict(truth, ev, dec, replay_from + LEAD)
        assert (dose, wrong, announced) == (False, False, True), (where, dec)
        # and the post-reset frame itself, before the replay, did not arm
        assert replay_from - sum(ms for _, ms in frame) >= reset_at


def test_the_reset_scenario_announces_once_and_arms_after_the_replay():
    board = SCENARIOS["a_reset_in_the_first_frames_gen_field"]()
    (arm_at, _), = board.arm_writes
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert [(a.policy_generation, a.t_ms) for a in anns] == [
            (1, arm_at - frame_ms_of((1, True, True, 1)) + LEAD)]
        assert volume_ul(ev, dec) == 0.0


def frame_ms_of(truth):
    return sum(ms for _, ms in frame_of(truth))


# ----------------------- in a marked attempt the first pulse goes straight to the lead (F-R15)

@pytest.mark.parametrize("marked", [False, True])
def test_a_late_tick_in_a_marked_attempts_first_preamble_pulse_restarts_the_lead(marked):
    """Through supervisor_tick: a late tick 4 ms into the first preamble pulse. Unmarked, the
    pulse runs on as the abandon's 100 ms LOW, then the lead and the frame (F-R11a). Marked
    (the first frame after a reset, or one after a gap past the bound), the lead restarts at
    once, without the LOW, and the attempt, still marked, ends in a replay (F-R15). The model
    gives the same wire."""
    for truth in [(1, False, False, 1), (4, True, True, 7)]:
        frame = frame_of(truth)
        events, gaps = [(1, 4)], [2]
        wire, end = ticked_wire(frame, events, gaps, marked)
        if marked:
            want = [(1, LEAD), (0, 4)] + list(frame) + list(frame)
        else:
            want = [(1, LEAD), (0, TERM)] + list(frame)
        assert wire == merged(want), (truth, marked)
        assert end == sum(ms for _, ms in want)
        assert wire == merged(model_wire(frame, events, gaps, marked)[0])


def gen_field_intra_gaps(frame):
    last_field_gap = max(i for i, seg in enumerate(frame[:-2]) if seg == (1, 100))
    return [j for j in range(last_field_gap + 1, len(frame) - 2) if frame[j] == (1, 20)]


@pytest.mark.parametrize("stall_ms", [152, 200, 300])
def test_re_review_2s_gen_field_cut_and_first_pulse_late_tick_announces_nothing_wrong(stall_ms):
    """Re-review 2, N2-3 (wrong2.py), on the model: every frame with generation >= 1, a stall
    10 ms into each intra gap of its generation field, then a 2 ms late tick 5 ms into the
    first preamble pulse of the attempt after it, at three corners. At 705c726 the 300 ms
    stall went to the lead, merging the cut fields with that attempt, and the late tick's
    LOW closed them as a frame: 1344 of 4032 wires announced a lower generation. That attempt
    is marked, so the late tick now restarts its lead (F-R15): nothing wrong, no dose, and the
    replay, which arms, announced. (wrong2.py itself, through supervisor_tick: 0 of 4032.)"""
    for truth in ALL_SHAPES:
        if truth[3] == 0:
            continue
        frame = frame_of(truth)
        for j in gen_field_intra_gaps(frame):
            events, gaps = [(j, 10 + stall_ms)], [stall_ms + 1]
            first = [k for k, (lv, ms, role) in enumerate(model(frame, events, gaps)["seq"])
                     if role == "first"][0]
            events, gaps = events + [(first, 5)], gaps + [2]
            for scale_name in ("nominal", "fast 0-85C", "slow 0-85C"):
                for dose, wrong, replay in judge(truth, frame, events, scale_name, gaps=gaps):
                    assert (dose, wrong, replay) == (False, False, True), (truth, j, scale_name)


# ----------------------------------- the one accepted residual (ruling F-R15a), on the board

RESIDUAL_HANG = (3035, 3100.5)     # 5 ms into the gen field's intra gap (gen 1), to the reset
RESIDUAL_FIRST_PULSE_MS = 5550     # the post-reset frame's first preamble pulse


@pytest.mark.parametrize("stall_ms, wrong", [(31, False), (32, True)])
def test_the_f_r15a_residual_a_reset_then_a_first_pulse_held_low_past_35_ms(stall_ms, wrong):
    """THE ACCEPTED RESIDUAL (ruling F-R15a; Task 7 fix round 3), through supervisor_tick on the
    board. A generation-1 build hangs 5 ms into its first frame's generation-field intra gap
    and is reset (the IWDG's): the generation field's first pulse is open on the line. The
    post-reset frame is marked (F-R14). A stall from 4 ms into its first preamble pulse:
    31 ms holds it LOW 35 ms, a pulse, and the merged scan is a Fault; 32 ms holds it LOW
    36 ms, which with the 1450 ms lead after it reads as the scan's terminator, and the cut
    frame announces generation 0, and the attempt, read alone after its restarted lead, is
    announced truly. Either way the attempt, marked, restarts its lead (F-R15) and plays
    again, and the box arms only after the replay's true announcement: the last announcement
    before ARM is the truth, and there is no Dose. Such a
    stall is itself a breach of plan Task 13's punctuality line."""
    hang_from, reset_at = RESIDUAL_HANG
    board = BoardModel(None, build=BuildInfo(1, "0.0.0-test"))
    board.stall(hang_from, int(reset_at) + 1)
    board.run(reset_at)
    board.reset_mcu()
    a = RESIDUAL_FIRST_PULSE_MS + 4
    board.stall(a, a + stall_ms)
    board.run(16000)
    assert [x.t_ms for x in board.tr if x.level == 0 and x.t_ms > reset_at][:1] == [
        RESIDUAL_FIRST_PULSE_MS]
    (arm_at, _), = board.arm_writes
    for dec in (OWN_1KHZ, DEC_MAX):
        ev = board.events(dec)
        anns = [(e.policy_generation, e.t_ms) for e in ev if isinstance(e, ConfigAnnouncement)]
        lead_again = a + stall_ms                  # the tick after the stall restarts it
        replay = (1, lead_again + frame_ms_of((1, True, True, 1)) + LEAD)
        if wrong:
            assert anns == [(0, 1000 + LEAD), (1, lead_again + LEAD), replay], dec
        else:
            assert anns == [replay], dec
        assert all(t < arm_at for _, t in anns) and anns[-1][0] == 1
        assert arm_at == lead_again + 2 * frame_ms_of((1, True, True, 1))
        assert not [e for e in ev if isinstance(e, Dose)] and volume_ul(ev, dec) == 0.0


# ------------------------------------------------ the platform's IWDG budget (ruling F-R13b)
# Plan Task 13's IWDG line, written as numbers, so that a change to the pass order or the
# reload is seen here before Task 13/14 build the firmware. DS12991 Rev 6: Table 39 (LSI),
# Table 41 (flash), Table 63 (IWDG: timeout = 4 * 2**PR * (RL + 1) / f_LSI, +- one period).
LSI_KHZ = (29.5, 34.0)                  # Table 39, VDD(min)-3.6 V, -40-85 C
T_ERASE_MAX_MS, T_PROG64_MAX_MS = 40.0, 0.125   # Table 41
IWDG_PR, IWDG_RL = 3, 66                # /32. RL 66 since ruling R-L104 (the owner's "Shorten the
                                        # watchdog", 2026-12-19); RL 69 until then
IWDG_RL_RL69 = 69                       # history: the reload before R-L104
# The PURGE residual's floor (main plan Step 9p fix round 1; tests/test_stall_hold.py): a gate
# closure a stalled MCU can miss forges a dose from 76.3 ms. Since R-L104 rule 1 holds the gate's
# longest unread time under it, as well as under M-5's 103 ms.
PURGE_RESIDUAL_FLOOR_MS = 76.3
PASS_ORDER = ("read", "tick", "write", "kick", "report", "persist")   # Task 14
# Each step's worst-case time in a pass, ms. The persist: the append's flash time, one erase and
# up to five programs (a pad in the guard slot, then a rollover's R, S, G and header; Task 15
# re-review 1, N-1), 40.625 ms at Table 41's maxima, and the append's own CPU time,
# APPEND_CPU_MAX_MS, which tests/test_firmware_build.py bounds from the image (1.28 ms there).
# The rest are budgets the bench must show (Task 13): under 1 ms for tick and write while a
# frame plays, and the report by TXE interrupt or DMA.
# These are hand budgets, and they feed STATUS_EDGE_LAG_MAX_MS and the IWDG rules below without
# the toolchain. tests/test_firmware_build.py holds each to the image's static bound (final
# whole-branch review, M-5): the budgets must cover the image, so an image that outgrows them
# fails there instead of leaving the lag quietly optimistic. Until that review the persist step
# held the flash time alone, and the whole pass, 43.625 ms, sat under the image's 43.71 ms (43.65 since Step 9u).
APPEND_FLASH_MAX_MS = T_ERASE_MAX_MS + 5 * T_PROG64_MAX_MS
APPEND_CPU_MAX_MS = 2.0
PASS_STEP_MAX_MS = {"read": 1.0, "tick": 0.5, "write": 0.5, "kick": 0.0, "report": 1.0,
                    "persist": APPEND_FLASH_MAX_MS + APPEND_CPU_MAX_MS}


def iwdg_timeout_ms(lsi_khz, pr=IWDG_PR, rl=IWDG_RL):
    return 4 * 2 ** pr * (rl + 1) / lsi_khz


def sample_to_kick_ms(order=PASS_ORDER):
    """The longest time from the gate's sample to the kick after it. The gate is sampled in
    "read", before the tick (re-review 3, M3-1), so this sums the pass from "read" up to the
    kick: read, tick and write, 2.0 ms (1.0 ms when it was summed from the tick)."""
    i, k = order.index("read"), order.index("kick")
    assert k > order.index("tick") > i, "the kick must follow the read and the tick in one pass"
    return sum(PASS_STEP_MAX_MS[step] for step in order[i:k])


def test_the_iwdg_keeps_the_gate_read_within_the_m5_bound():
    """F-R13b rule 1: the longest gate-sample-to-kick, plus the timeout at the slowest LSI,
    plus one LSI period, stays under 103 ms: the gate is unread from its last sample, in the
    read step, to the reset (re-review 3, M3-1, moved the start from the tick). Since ruling
    R-L104 it also stays under the PURGE residual's 76.3 ms floor: 74.71 ms at RL 66 (77.97 ms
    at RL 69, which left the residual's band 76.3-77.97 ms open).
    Rule 2: every kick-to-kick (one whole pass, the persist's 40.625 ms of flash and its CPU
    included, 45.625 ms) stays under the timeout at the fastest LSI, less one period, so a
    working loop is never reset."""
    slow, fast = min(LSI_KHZ), max(LSI_KHZ)
    assert APPEND_FLASH_MAX_MS == 40.625 and PASS_STEP_MAX_MS["persist"] == 42.625
    assert round(iwdg_timeout_ms(slow), 2) == 72.68 and round(iwdg_timeout_ms(fast), 2) == 63.06
    rule_1 = sample_to_kick_ms() + iwdg_timeout_ms(slow) + 1 / slow
    assert sample_to_kick_ms() == 2.0 and round(rule_1, 2) == 74.71
    assert rule_1 < PURGE_RESIDUAL_FLOOR_MS < TICK_GAP_BOUND_MS, rule_1
    # the margin rule 1 leaves the gate-sample-to-kick: under 3.59 ms (the budget holds 2.0)
    assert round(PURGE_RESIDUAL_FLOOR_MS - iwdg_timeout_ms(slow) - 1 / slow, 2) == 3.59
    # history: RL 69 left the gate unread up to 77.97 ms, inside the residual's band
    rule_1_rl69 = sample_to_kick_ms() + iwdg_timeout_ms(slow, rl=IWDG_RL_RL69) + 1 / slow
    assert round(rule_1_rl69, 2) == 77.97 and rule_1_rl69 > PURGE_RESIDUAL_FLOOR_MS
    kick_to_kick = sum(PASS_STEP_MAX_MS.values())
    assert kick_to_kick == 45.625 and kick_to_kick < iwdg_timeout_ms(fast) - 1 / fast, kick_to_kick
    # and RL 66 sits inside the window: 48-67 at /32 for this 45.625 ms pass against the residual's
    # floor (48-92 against 103 ms until R-L104, where RL 69 sat; 46-92 when the pass left out the
    # append's CPU, final review M-5). 67 would leave 0.5 ms; 66 leaves 1.6 ms.
    window = [rl for rl in range(4096)
              if sample_to_kick_ms() + iwdg_timeout_ms(slow, rl=rl) + 1 / slow
              < PURGE_RESIDUAL_FLOOR_MS
              and kick_to_kick < iwdg_timeout_ms(fast, rl=rl) - 1 / fast]
    assert (window[0], window[-1]) == (48, 67) and IWDG_RL in window
    old_window = [rl for rl in range(4096)
                  if sample_to_kick_ms() + iwdg_timeout_ms(slow, rl=rl) + 1 / slow < 103
                  and kick_to_kick < iwdg_timeout_ms(fast, rl=rl) - 1 / fast]
    assert (old_window[0], old_window[-1]) == (48, 92)


def test_a_kick_after_the_persist_breaks_rule_1():
    """The order Task 14 first wrote (read, tick, write, report, persist, kick) puts the
    persist (42.625 ms: its flash time and its CPU) between the gate's sample and its kick: with
    RL 66 the gate can go unread for 118.3 ms (121.6 ms with RL 69) (119.6 when the persist step left out the append's
    CPU, final review M-5; 119.5 before the guard pad's fifth program, re-review 1, N-1), past
    the forge's edge (test_m5_hazard_the_forge_exists_past_a_103_ms
    _gap...)."""
    old_order = ("read", "tick", "write", "report", "persist", "kick")
    slow = min(LSI_KHZ)
    worst = sample_to_kick_ms(old_order) + iwdg_timeout_ms(slow) + 1 / slow
    assert round(worst, 1) == 118.3 and worst > TICK_GAP_BOUND_MS


# ------------------------------------- attributing an arm to its announcement (ruling F-R16b)
# Spec §2.2. A consumer attributes to an arm the last announcement decoded within one frame
# (the longest frame_ms) before the arm's ARM edge, as the status line shows it; none in the
# window means the arm is unannounced, never an older announcement. There is no consumer-side
# code in wl_xreward (wl-xcon implements the rule, plan Task 17's note), so these pin the wire
# fact the rule relies on: the window always holds exactly one announcement, the arming
# attempt's own, and it is the configuration the status line reports at the arm.
ATTRIBUTION_WINDOW_MS = max(frame_ms_of(s) for s in ALL_SHAPES)   # 3930 ms: (4, T, T, 7)
CLOCK_ALIGNMENT_TOLERANCE_MS = 250       # wl-xcon's clock against the witness record's
# The box's lag from an ARM edge to the end of the status line that shows it (Task 15 review 1,
# M-2; ruling F-R28: the box, not only the wire). A line is due at once on a change, but never
# less than 50 ms after the last (REPORT_MIN_SPACING_MS), and only once the last line is free.
# The core formats WLJ_REPORT_CHUNK bytes a pass (ruling F-R24), so a line of REPORT_MAX_LEN
# bytes (the cap; the longest the core makes is 234) is free ceil(256 / 5) + 1 = 53 passes after
# its tick, its last block on the wire 0.43 ms later: LINE_MS. The DMA keeps up with the
# formatting (11.5 bytes a ms at 115 200 8N1 against 5). So the line showing the edge starts at
# most max(spacing, LINE_MS) after it (the line before it, due up to then, still in progress)
# and ends LINE_MS later; and one persist stall can fall in either line, since Task 15 also on
# the arming tick: the append's flash time at Table 41's maxima (40.625 ms) and its CPU, which
# tests/test_firmware_build.py bounds under 2 ms (1.28 ms in the image); the passes around it
# are counted in LINE_MS. Two persists are at least 100 revolutions apart, so one stall.
# 149.5 ms in all (72.2 when this counted the wire alone; 149.4 before the guard pad).
# tests/test_firmware_build.py holds both terms to the image (final whole-branch review, M-5):
# the stall the line sees, from where the persist pass's own millisecond would have ended to the
# end of the append, under PERSIST_STALL_MS; and every other pass inside its millisecond, which
# LINE_MS's one pass a millisecond needs.
REPORT_CHUNK = int(re.search(r"#define WLJ_REPORT_CHUNK (\d+)u",
                             (FIRMWARE / "core" / "wlj_core.h").read_text())[1])
LINE_MS = (-(-REPORT_MAX_LEN // REPORT_CHUNK) + 1) * 1.0 + REPORT_CHUNK * 10 / 115.2
PERSIST_STALL_MS = PASS_STEP_MAX_MS["persist"]       # its flash time and its CPU, 42.625 ms
STATUS_EDGE_LAG_MAX_MS = max(REPORT_MIN_SPACING_MS, LINE_MS) + LINE_MS + PERSIST_STALL_MS


def attributed(events, edge_ms, window_ms=ATTRIBUTION_WINDOW_MS):
    """F-R16b, as a consumer applies it: the last announcement with edge - window <= t <= edge,
    or None (unannounced)."""
    inside = [e for e in events if isinstance(e, ConfigAnnouncement)
              and edge_ms - window_ms <= e.t_ms <= edge_ms]
    return inside[-1] if inside else None


def status_arm_edges(board):
    """The ARM edges as a consumer sees them: the first line reading armed=1 after one reading
    armed=0, or after `seq` restarts at 0 (a reset). (time, the parsed line)."""
    edges, before = [], False
    for t, line in board.lines:
        rep = parse_status_line(line)
        if rep.seq == 0:
            before = False
        if rep.armed and not before:
            edges.append((t, rep))
        before = rep.armed
    return edges


def cfg_text(a):
    return (f"{a.revolutions_per_dose}rev,{'air' if a.air_sensor_fitted else 'noair'},"
            f"{'float' if a.float_switch_fitted else 'nofloat'}")


def check_attribution(board, decoders=GRID_DECODERS):
    """Every status-line ARM edge, under every decoder and with the edge moved by the clock
    alignment tolerance either way, is attributed to the same announcement: the arming
    attempt's own, 1960-2480 ms (2010-2530 until Step 9t) before the hardware arm, carrying the cfg and gen the arm's
    line reports, and the only announcement in the window widened by the tolerance."""
    edges = status_arm_edges(board)
    rises = [t for t, level in board.arm_writes if level == 1]
    for dec in decoders:
        ev = board.events(dec)
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        for edge, rep in edges:
            arm = max(t for t in rises if t <= edge)
            assert 0 <= edge - arm <= REPORT_MIN_SPACING_MS, (edge, arm)
            got = {attributed(ev, edge + d) for d in (-CLOCK_ALIGNMENT_TOLERANCE_MS, 0,
                                                       CLOCK_ALIGNMENT_TOLERANCE_MS)}
            assert len(got) == 1 and None not in got, (edge, got)
            a, = got
            assert 1960 <= arm - a.t_ms <= 2480, (edge, a)
            assert (cfg_text(a), a.policy_generation) == (rep.cfg, rep.gen), (edge, a, rep)
            near = [x for x in anns if edge - ATTRIBUTION_WINDOW_MS - CLOCK_ALIGNMENT_TOLERANCE_MS
                    <= x.t_ms <= edge + CLOCK_ALIGNMENT_TOLERANCE_MS]
            assert near == [a], (edge, near)
    return edges


def test_f_r16b_the_window_holds_the_arming_announcement_and_no_older_one():
    """The arithmetic behind the window, at DS12991's HSI16 corners: the arming attempt's own
    announcement, frame_ms - LEAD before ARM, plus the status line's lag and the alignment
    tolerance, is inside the window; any earlier one, at least one more frame before, less the
    tolerance, is outside it."""
    fm = [frame_ms_of(s) for s in ALL_SHAPES]
    slow, fast = max(CLOCK_SCALES.values()), min(CLOCK_SCALES.values())
    assert (min(fm), max(fm), ATTRIBUTION_WINDOW_MS) == (3410, 3930, 3930)
    assert (min(fm) - LEAD, max(fm) - LEAD) == (1960, 2480)
    newest_true = (max(fm) - LEAD) * slow + STATUS_EDGE_LAG_MAX_MS + CLOCK_ALIGNMENT_TOLERANCE_MS
    oldest_other = (min(fm) + min(fm) - LEAD) * fast - CLOCK_ALIGNMENT_TOLERANCE_MS
    # 2922: Step 9e's `packs=` took REPORT_MAX_LEN 192 -> 208, +1.4 ms on the wire (was 2921);
    # 2926: Task 15's `,unsaved` raised the cap to 256, +4.2 ms more; 3004: Task 15 review 1,
    # M-2 (ruling F-R28), the lag modelled on the box (the chunked formatting, the line before,
    # a persist stall: 149.4 ms, was 72.2 on the wire alone); 149.5 ms with the guard pad's fifth
    # program (re-review 1, N-1), still 3004.
    # 2952 and 5012 with Step 9t's 50 ms terminator: 978 ms inside the window, 1082 outside.
    assert round(STATUS_EDGE_LAG_MAX_MS, 1) == 149.5 and REPORT_CHUNK < 115.2 / 10
    assert round(newest_true) == 2952 and round(oldest_other) == 5012
    assert newest_true < ATTRIBUTION_WINDOW_MS < oldest_other
    assert CLOCK_ALIGNMENT_TOLERANCE_MS < 2000 / 4          # "well under 2 s"


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_f_r16b_every_scenario_arm_is_attributed_to_its_own_announcement(name):
    from tests.test_supervisor_tick import scenario_board
    board = scenario_board(name)
    edges = check_attribution(board)
    rises = [t for t, level in board.arm_writes if level == 1]
    assert len(edges) <= len(rises)


def residual_board(stall_ms=None, second_reset_after_ms=None):
    """test_the_f_r15a_residual_*'s board: a gen-1 build reset with its gen field open, then a
    stall from 4 ms into the post-reset first preamble pulse that ends in a tick after
    stall_ms, or in a second reset (the IWDG's) second_reset_after_ms into it."""
    hang_from, reset_at = RESIDUAL_HANG
    board = BoardModel(None, build=BuildInfo(1, "0.0.0-test"))
    board.stall(hang_from, int(reset_at) + 1)
    board.run(reset_at)
    board.reset_mcu()
    a = RESIDUAL_FIRST_PULSE_MS + 4
    if second_reset_after_ms is None:
        board.stall(a, a + stall_ms)
    else:
        board.stall(a, a + second_reset_after_ms + 1)
        board.run(a + second_reset_after_ms + 0.5)
        board.reset_mcu()
    return board.run(20_000)


@pytest.mark.parametrize("stall_ms, second_reset_after_ms", [
    (31, None), (32, None), (85, None),   # the stall ends in a tick (85 ms: the model only)
    (None, 66), (None, 70), (None, 76),   # the stall ends in a second reset, at the IWDG's
])
def test_f_r16b_the_f_r15a_residual_is_attributed_to_the_truth(stall_ms, second_reset_after_ms):
    """In F-R15a's residual the wrong generation is announced several frames before the arm,
    outside the window; the window holds only the arming replay's true announcement. With a
    second reset the LOW ends when the outputs float (F-R15a's wording, re-review 3), the
    next frame is marked again, and the truth still precedes the arm."""
    board = residual_board(stall_ms, second_reset_after_ms)
    edges = check_attribution(board)
    assert len(edges) == 1 and edges[0][1].gen == 1
    (arm, level), = board.arm_writes
    for dec in GRID_DECODERS:
        anns = [e for e in board.events(dec) if isinstance(e, ConfigAnnouncement)]
        wrong = [x for x in anns if x.policy_generation != 1]
        assert wrong == ([] if stall_ms == 31 else [anns[0]])
        assert all(edges[0][0] - x.t_ms > ATTRIBUTION_WINDOW_MS + CLOCK_ALIGNMENT_TOLERANCE_MS
                   for x in wrong)
        assert not [e for e in board.events(dec) if isinstance(e, Dose)]
