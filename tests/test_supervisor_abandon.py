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
from dataclasses import replace

import pytest

from wl_juicer.status_link import parse_status_line
from wl_juicer.supervisor import (
    ABANDONED_GAP_TO_LEAD_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    EDGE_JITTER_ALLOWANCE_MS,
    FRAME_LATE_TICK_MS,
    REASON_ANNOUNCING,
    REPORT_HEARTBEAT_MS,
    TICK_GAP_BOUND_MS,
    TICK_MS,
    FramePlayer,
    supervisor_tick,
)
from wl_juicer.witness import (
    CONFIG_OLD_TAIL_MIN_MS,
    ConfigAnnouncement,
    Dose,
    Transition,
    decode,
    volume_ul,
)

from tests.supervisor_board import (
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

def model(frame, events, gaps=None):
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
    gap at 304.6 ms (see ABANDONED_GAP_TO_LEAD_MS; ratified as F-R11b). And an attempt in
    which a gap over 103 ms falls, its own first tick's included, never arms: after its
    terminator the whole frame plays again (F-R12a)."""
    n = len(frame)
    whole = [(lv, ms, "lead" if i == 0 else "tail" if i == n - 2 else "term" if i == n - 1
              else "body") for i, (lv, ms) in enumerate(frame)]
    seq, marked = list(whole), False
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


def model_wire(frame, events, gaps=None):
    """model's (wire, times, info)."""
    m = model(frame, events, gaps)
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


def ticked_wire(frame, events, gaps):
    """The same frame and late ticks through supervisor_tick, ticked every ms but before each
    late tick: the tick before it is gaps[i] ms earlier. Returns (merged wire, end ms): the
    end is the tick on which the frame's deferred actions run."""
    _, times, _ = model_wire(frame, events, gaps)
    skipped = set()
    for (j, w), late, g in zip(events, times, gaps):
        skipped |= set(range(late - g + 1, late))
    s = replace(battery_settled_state(0), player=FramePlayer(tuple(frame), 0, THEN),
                cfg_net=frame[0][0], last_tick_ms=0)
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


def random_events(rng, frame, n, in_bound=True):
    """n late ticks in successive attempts, each in a random segment of what is then playing
    (a marked attempt's replay included): inside it, or at its end by a stall of 1-103 ms
    (to 300 if not in_bound). Each with a gap g that is possible for it: mostly within 5 ms
    of the least, and a quarter of the time up to 300 ms, past F-R12a's 103 ms bound.
    Returns (events, gaps)."""
    events, gaps = [], []
    for _ in range(n):
        seq = model_seq_after(frame, events, gaps)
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


def model_seq_after(frame, events, gaps=None):
    """The (level, ms) segments still to play after `events`."""
    return [(lv, ms) for lv, ms, _ in model(frame, events, gaps)["seq"]]


# ------------------------------------------------------------------- checks of one wire

def record(wire, scale):
    """From an armed-LOW baseline, the line HIGH from 1000 ms; LOW after the replay."""
    tr, t = [Transition(0.0, 0)], 1000.0
    for level, ms in merged(wire):
        if level != tr[-1].level:
            tr.append(Transition(t, level))
        t += ms * scale
    return tr, t + 2000.0


def judge(truth, frame, events, scale_name, decoders=GRID_DECODERS, gaps=None):
    """Decode the model's wire under each decoder: a list of (dose_or_volume, wrong,
    replay_announced) per decoder."""
    m = model(frame, events, gaps)
    scale = CLOCK_SCALES[scale_name]
    tr, end = record(m["wire"], scale)
    at = 1000.0 + m["pulse_at"] * scale
    return [verdict(truth, decode(tr, dec, record_end_ms=end), dec, at) for dec in decoders]


def judge_from(truth, frame, events, scale_name, start_ms, decoders=GRID_DECODERS,
               gaps=None):
    """judge, for a record that starts start_ms into the model's wire (inside the frame) and
    holds the rest of it: (dose_or_volume, wrong, announced at the last attempt's first
    pulse) per decoder."""
    m = model(frame, events, gaps)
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
        events, gaps = random_events(rng, frame, rng.randint(1, 3), in_bound=seed % 2 == 0)
        wire, end = ticked_wire(frame, events, gaps)
        model, times, _ = model_wire(frame, events, gaps)
        assert wire == merged(model), (seed, truth, events, gaps)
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
    on to 100 ms in all, then a fresh lead and the replay, which is announced."""
    for truth in [(rev, air, flt, gen) for rev in (1, 4) for air in (False, True)
                  for flt in (False, True) for gen in (0, 7)]:
        frame = frame_of(truth)
        last = len(frame) - 3                      # ... last pulse, tail, terminator
        assert frame[last] == (0, 20) and frame[last + 1] == (1, LEAD)
        events = [(last, 20 + stall_ms)]
        wire, _ = ticked_wire(frame, events, [stall_ms + 1])
        assert wire == merged(model_wire(frame, events)[0])
        assert wire[-len(frame) - 1:-len(frame) + 1] == [(0, TERM), (1, LEAD)]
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
    """One 1 ms stall 5 ms into the first preamble pulse: the pulse runs on as the abandon's
    LOW, 100 ms in all, then a 1450 ms lead and the replay. ARM rises at the replay's end."""
    board = SCENARIOS["one_late_tick_in_the_first_frames_preamble"]()
    late = ONE_LATE_TICK_MS + 1
    pulse_start = 1000 + LEAD
    assert board.arm_writes == [(pulse_start + TERM + frame_ms(), 1)]
    lows = [(x.t_ms, nxt.t_ms) for x, nxt in zip(board.tr, board.tr[1:]) if x.level == 0]
    assert lows[0] == (pulse_start, pulse_start + TERM) and late < pulse_start + TERM
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert [type(e).__name__ for e in ev] == ["Fault", "Fault", "ConfigAnnouncement"]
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
    """BOUNDED_STORM_STALLS (fix round 2): 18 stalls of 1-103 ms. The box arms once, at the end
    of an attempt whose two late ticks both fell in its tail (ruling F-R11c: they abandoned
    nothing), and that attempt is announced, under every grid decoder, with nothing else
    announced; no Dose and no volume. The tube reset's persist waits for the same tick."""
    board = SCENARIOS["a_stall_storm_within_the_bound"]()
    (arm_at, level), = board.arm_writes
    assert level == 1 and arm_at < BOUNDED_STORM_END_MS          # armed mid-storm
    tail = (arm_at - TERM - LEAD, arm_at - TERM)
    in_tail = [(a, b) for a, b in BOUNDED_STORM_STALLS if tail[0] <= a and b < tail[1]]
    assert len(in_tail) == 2
    attempt_start = arm_at - frame_ms()
    assert not [(a, b) for a, b in BOUNDED_STORM_STALLS
                if attempt_start < b <= arm_at and (a, b) not in in_tail]
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert volume_ul(ev, dec) == 0.0 and not [e for e in ev if isinstance(e, Dose)]
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert [a.t_ms for a in anns] == [attempt_start + LEAD]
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
