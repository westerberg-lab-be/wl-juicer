# tests/test_supervisor_abandon.py
"""A late tick abandons the frame (plan 2026-11-07 Task 7 fix round 1b, ruling F-R11a).

Any tick FRAME_LATE_TICK_MS (2 ms) or more after the tick before it, while a frame plays,
abandons the frame (supervisor.abandon_frame). In the lead, the lead restarts. After it, the
line goes LOW for CONFIG_TERMINATOR_MS in all, counting a LOW already playing, then a fresh
lead and the whole frame. A LOW that has already lasted that long, and a field or intra-field
gap (never the tail) that has already run ABANDONED_GAP_TO_LEAD_MS, go straight to the lead.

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

def model_wire(frame, events):
    """The wire the ruling gives for `frame` (whole-ms segments, lead first) and late ticks
    `events`, each (j, w): the late tick lands w ms into segment j of the attempt then playing
    (the abandon's LOW, if the attempt has one, is its segment 0). Returns (wire, times, info):
    `wire` the (level, ms) played, `times` the ms from the frame's start of each late tick and
    then of the end, and `info` per event: what the abandon did ("lead", "low", "to lead").

    The ruling: inside the frame's lead, restart the lead. Elsewhere, LOW for 100 ms in all,
    counting the LOW already on the line; then the fresh lead and the whole frame. Straight to
    the lead instead: a LOW already 100 ms long, and a field or intra-field gap that has run
    250 ms (never the tail). The ruling said 300 ms; on the supervisor's clock that let the
    witness record a 299 ms gap at 304.6 ms (see ABANDONED_GAP_TO_LEAD_MS)."""
    frame = list(frame)
    tail = len(frame) - 2
    seq, lead_at = list(frame), 0
    wire, times, info, t = [], [], [], 0
    for j, w in events:
        wire += seq[:j]
        t += sum(ms for _, ms in seq[:j])
        level = seq[j][0]
        wire.append((level, w))
        t += w
        times.append(t)
        at = j - lead_at
        if at == 0:
            seq, lead_at = list(frame), 0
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
                seq, lead_at = list(frame), 0
                info.append("to lead")
                continue
        elif at != tail and w >= 250:
            seq, lead_at = list(frame), 0
            info.append("to lead")
            continue
        else:
            low = TERM
        seq, lead_at = [(0, low)] + list(frame), 1
        info.append("low")
    wire += seq
    times.append(t + sum(ms for _, ms in seq))
    return wire, times, info


def merged(wire):
    out = []
    for level, ms in wire:
        if out and out[-1][0] == level:
            out[-1] = (level, out[-1][1] + ms)
        else:
            out.append((level, ms))
    return out


def replay_start(wire, frame):
    """ms from the wire's start to the replay's first pulse: the end of its lead."""
    return sum(ms for _, ms in wire[:len(wire) - len(frame) + 1])


# ------------------------------------------------------------- the supervisor, every ms

THEN = (("cfg_idle",),)


def ticked_wire(frame, events, gaps):
    """The same frame and late ticks through supervisor_tick, ticked every ms but before each
    late tick: the tick before it is gaps[i] ms earlier. Returns (merged wire, end ms): the
    end is the tick on which the frame's deferred actions run."""
    _, times, _ = model_wire(frame, events)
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
    """n late ticks in successive attempts, each in a random segment of the attempt then
    playing: inside it, or at its end by a stall of 1-103 ms (to 300 if not in_bound). Each
    with a gap g that is possible for it. Returns (events, gaps)."""
    events, gaps = [], []
    for _ in range(n):
        seq = model_seq_after(frame, events)
        j = rng.randrange(len(seq))
        ms = seq[j][1]
        if rng.random() < 0.5 and ms >= 2:
            w = rng.randint(2, ms)
        else:
            w = ms + rng.randint(1, 103 if in_bound else 300)
        g = rng.randint(max(2, w - ms + 1), min(w, max(2, w - ms + 1) + 5))
        events.append((j, w))
        gaps.append(g)
    return events, gaps


def model_seq_after(frame, events):
    """The segments of the attempt playing after `events`."""
    if not events:
        return list(frame)
    wire, _, info = model_wire(frame, events)
    return [(0, wire[-len(frame) - 1][1])] + list(frame) if info[-1] == "low" else list(frame)


# ------------------------------------------------------------------- checks of one wire

def record(wire, scale):
    """From an armed-LOW baseline, the line HIGH from 1000 ms; LOW after the replay."""
    tr, t = [Transition(0.0, 0)], 1000.0
    for level, ms in merged(wire):
        if level != tr[-1].level:
            tr.append(Transition(t, level))
        t += ms * scale
    return tr, t + 2000.0


def judge(truth, frame, events, scale_name, decoders=GRID_DECODERS):
    """Decode the model's wire under each decoder: a list of (dose_or_volume, wrong,
    replay_announced) per decoder."""
    wire, _, _ = model_wire(frame, events)
    scale = CLOCK_SCALES[scale_name]
    tr, end = record(wire, scale)
    at = 1000.0 + replay_start(wire, frame) * scale
    out = []
    for dec in decoders:
        ev = decode(tr, dec, record_end_ms=end)
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        wrong = any((a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
                     a.policy_generation) != truth for a in anns)
        dose = any(isinstance(e, Dose) for e in ev) or volume_ul(ev, dec) != 0.0
        replay = any(abs(a.t_ms - at) < 1e-6 for a in anns)
        out.append((dose, wrong, replay))
    return out


def replay_may_be_lost(frame, events, scale_name):
    """Where the ruling itself loses the replay's announcement: I-3's unreadable corner, and
    an abandon that went straight to the lead from a gap of 250 ms or more (the partial and
    the replay are then one scan of five or more fields, a Fault). A LOW of 100 ms that went
    straight to the lead already closed the partial."""
    if scale_name == UNREADABLE_CORNER:
        return True
    _, _, info = model_wire(frame, events)
    return any(what == "to lead" and model_seq_after(frame, events[:i])[j][0] == 1
               for i, ((j, _), what) in enumerate(zip(events, info)))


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
def test_a_tick_1_ms_after_the_last_never_abandons_and_one_2_ms_after_always_does(truth):
    """Every segment, the late tick 2 ms after the one before it, inside the segment and at
    its end: the supervisor plays the model's wire. Ticked every ms, the frame plays once."""
    frame = frame_of(truth)
    assert ticked_wire(frame, [], [])[0] == merged(list(frame))
    for j, (_, ms) in enumerate(frame):
        for w in sorted({2, ms, ms + 1}):
            wire, _ = ticked_wire(frame, [(j, w)], [2])
            assert wire == merged(model_wire(frame, [(j, w)])[0]), (truth, j, w)
            assert wire != merged(list(frame))


SHAPES_DENSE = [(1, False, False, 0), (3, False, True, 2), (4, True, True, 7)]


@pytest.mark.parametrize("truth", SHAPES_DENSE)
def test_a_late_tick_abandons_the_frame_and_replays_it(truth):
    """Replaces test_a_late_tick_lengthens_only_the_segment_it_ends (ruling F-R10, which a
    late tick no longer reaches). One stall at the end of each segment in turn, 1, 29, 51,
    103 or 300 ms: the supervisor's wire is the model's, and so it is the partial, the LOW
    (100 ms in all), the fresh lead and the whole frame."""
    frame = frame_of(truth)
    for j, (_, ms) in enumerate(frame):
        for stall in (1, 29, 51, 103, 300):
            events = [(j, ms + stall)]
            wire, end = ticked_wire(frame, events, [stall + 1])
            model, times, _ = model_wire(frame, events)
            assert wire == merged(model), (truth, j, stall)
            assert end == times[-1]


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
        model, times, _ = model_wire(frame, events)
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


def check_grid(truths, inside_step, stalls, scales=tuple(CLOCK_SCALES)):
    n = 0
    for truth in truths:
        frame = frame_of(truth)
        for events in grid_events(frame, inside_step, stalls):
            for scale_name in scales:
                may_lose = replay_may_be_lost(frame, events, scale_name)
                for dose, wrong, replay in judge(truth, frame, events, scale_name):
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


def test_the_gap_rule_never_applies_to_the_tail():
    """The tail closes the frame's last field, so a frame abandoned in it can only be the
    true frame or unreadable: it gets the LOW, and the replay is announced."""
    frame = frame_of((2, True, False, 3))
    tail = len(frame) - 2
    for w in (2, 249, 250, 251, 300, 1399, 1400, 1450, 1553):
        assert model_wire(frame, [(tail, w)])[2] == ["low"]
        g = max(2, w - frame[tail][1] + 1)          # a tick past the tail's end ends it
        assert ticked_wire(frame, [(tail, w)], [g])[0] == merged(model_wire(frame, [(tail, w)])[0])
        for dose, wrong, replay in judge((2, True, False, 3), frame, [(tail, w)], "nominal"):
            assert (dose, wrong, replay) == (False, False, True), w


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
    """STORM_STALLS: 12 stalls of 1-300 ms over 18 s, in leads, pulses, gaps and abandon
    LOWs. ARM never rises during it; it rises once, a LOW and a whole frame after the last
    late tick, and the replay is announced. The record has no Dose and no volume."""
    board = SCENARIOS["a_stall_storm_through_the_first_frame"]()
    assert board.arm_writes == [(STORM_END_MS + TERM + frame_ms(), 1)]
    for dec in GRID_DECODERS:
        ev = board.events(dec)
        assert volume_ul(ev, dec) == 0.0 and not [e for e in ev if isinstance(e, Dose)]
        anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
        assert len(anns) == 1 and anns[0].t_ms == STORM_END_MS + TERM + LEAD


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
