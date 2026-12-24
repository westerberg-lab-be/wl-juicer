import pytest
from itertools import product

from wl_xreward.witness import (
    BOARD_REVOLUTION_PERIOD_MS, CONFIG_OLD_TAIL_MIN_MS, CONFIG_PULSE_TOLERANCE_MS,
    DOSE_SHORTFALL_STEPS,
    STEPS_PER_REVOLUTION, AnnouncementUnreadable, BridgedHigh, ConfigAnnouncement, Dose, Fault, HighBeforeBaseline, JuicerConfig,
    PartialAtRecordStart, ShortHigh, Transition, decode, volume_ul,
)

CFG = JuicerConfig(
    revolutions_per_dose=1,
    revolution_period_ms=200.0,
    ul_per_dose=50.0,
    air_sensor_fitted=True,
    float_switch_fitted=True,
)


def test_t_fault_derives_from_configuration_not_a_constant():
    assert CFG.t_fault_ms == 400.0
    three = JuicerConfig(3, 200.0, 150.0, True, True)
    assert three.t_fault_ms == 800.0


def test_single_dose_yields_onset_and_completion():
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1200.0, 0)]
    assert decode(tr, CFG, record_end_ms=2000.0) == [
        Dose(onset_ms=1000.0, completion_ms=1200.0)
    ]


def test_dose_that_never_completes_becomes_a_fault():
    tr = [Transition(0.0, 0), Transition(1000.0, 1)]
    assert decode(tr, CFG, record_end_ms=5000.0) == [
        Fault(start_ms=1000.0, end_ms=None)
    ]


def test_volume_counts_only_completed_doses():
    tr = [
        Transition(0.0, 0),
        Transition(1000.0, 1), Transition(1200.0, 0),
        Transition(1250.0, 1), Transition(1450.0, 0),
        Transition(2000.0, 1),
    ]
    events = decode(tr, CFG, record_end_ms=9000.0)
    assert sum(isinstance(e, Dose) for e in events) == 2
    assert volume_ul(events, CFG) == 100.0


def test_consecutive_doses_at_the_sustained_maximum_stay_separable():
    """200 ms HIGH, 50 ms LOW, 200 ms HIGH -- the worst case the hardware permits."""
    tr = [
        Transition(0.0, 0),
        Transition(1000.0, 1), Transition(1200.0, 0),
        Transition(1250.0, 1), Transition(1450.0, 0),
    ]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert [type(e) for e in events] == [Dose, Dose]


def test_config_frame_decodes_revolutions_and_capability_flags():
    """Frame: 3-pulse preamble, 2 pulses (rev=2), 2 pulses (flags=1: air yes, float no),
    terminated by the line settling LOW = armed (spec 2.2.1, amended 2026-09-12).

    Config pulses are 20 ms LOW; 20 ms HIGH inside a field, 100 ms HIGH between fields.

    Fix round 1c: this fixture used to end in a long HIGH with no terminating LOW at
    all -- that modelled the wire format incompletely (a real box always settles LOW
    after the last field), not a looser assertion. The frame now ends the way a real
    one does, and fix round 1c's decoder requires exactly that observed LOW to decode
    a frame at all (see test_truncated_config_frame_with_no_terminator_decodes_to_nothing
    for the case where it's absent).

    CHANGED BY PLAN 2026-11-07 TASK 7. The last field was closed by a 100 ms HIGH, a
    field gap's width; it now has the 400 ms tail the box emitted before Task 7. Jake's
    out-of-spec rule makes a frame whose last field is closed by a field-gap-length HIGH
    unreadable: the record cannot tell it from a frame whose last pulse was stretched into
    a terminator (test_an_out_of_spec_gap_is_unreadable_never_a_wrong_announcement). No
    box ever emitted a tail that short: config_frame's was 400 ms from its first commit.
    """
    t, tr = 1000.0, [Transition(0.0, 1)]

    def field(n, gap_after):
        nonlocal t
        for _ in range(n):
            tr.append(Transition(t, 0)); t += 20.0
            tr.append(Transition(t, 1)); t += 20.0
        t += gap_after - 20.0

    field(3, 100.0)
    field(2, 100.0)
    field(2, 400.0)   # the tail a pre-Task-7 box emitted; see below
    tr.append(Transition(t, 0))  # settles LOW = armed: the frame's terminator

    events = decode(tr, CFG, record_end_ms=t + 1000.0)
    announcements = [e for e in events if isinstance(e, ConfigAnnouncement)]
    assert len(announcements) == 1
    assert announcements[0].revolutions_per_dose == 2
    assert announcements[0].air_sensor_fitted is True
    assert announcements[0].float_switch_fitted is False


def test_config_pulse_ceiling_stays_clear_of_the_inter_dose_gap():
    """The one place the two encodings could collide, asserted rather than assumed.

    Config pulses are 20 ms; the hardware's minimum LOW between dose pulses is 50 ms
    (Global Constraints). CONFIG_PULSE_MAX_MS must sit strictly between them.
    """
    from wl_xreward.witness import CONFIG_PULSE_MAX_MS
    assert 20.0 < CONFIG_PULSE_MAX_MS < 50.0


def test_record_ending_mid_dose_has_no_confirmed_completion():
    """C1: a HIGH interval still open at record_end_ms has no observed falling
    edge, so it must not be reported -- or counted toward volume -- as complete."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1)]
    events = decode(tr, CFG, record_end_ms=1150.0)
    assert events == [Dose(onset_ms=1000.0, completion_ms=None)]
    assert volume_ul(events, CFG) == 0.0


def test_a_noise_glitch_does_not_erase_the_fault_around_it():
    """C2: a 10 ms LOW glitch is not anchored by a valid 3-pulse preamble, so it
    is noise. The HIGH intervals either side of it must merge back into one
    fault instead of the trailing fault-length HIGH vanishing.

    Unchanged by Task 9e item 1 fix round 2 (ruling R-L34), which keeps C2's merge
    exactly as it was for a Fault. A merged run under T_fault is now a BridgedHigh,
    never a Dose: see test_a_bridged_run_is_never_a_dose."""
    tr = [
        Transition(0.0, 0), Transition(1000.0, 1),
        Transition(1020.0, 0), Transition(1030.0, 1),
    ]
    events = decode(tr, CFG, record_end_ms=5000.0)
    assert events == [Fault(start_ms=1000.0, end_ms=None)]


def test_duplicated_rising_edge_raises_instead_of_double_counting():
    """C3: transitions that share a timestamp (or otherwise fail to strictly
    alternate) must raise, naming the offending index, not decode into two doses."""
    tr = [
        Transition(0.0, 0), Transition(1000.0, 1),
        Transition(1000.0, 1), Transition(1200.0, 0),
    ]
    with pytest.raises(ValueError, match=r"transition 2\b"):
        decode(tr, CFG, record_end_ms=2000.0)


def test_config_pulses_never_decode_as_doses():
    """The polarity/baseline/width/arm-state separation, asserted rather than assumed."""
    t, tr = 1000.0, [Transition(0.0, 1)]
    for _ in range(3):
        tr.append(Transition(t, 0)); t += 20.0
        tr.append(Transition(t, 1)); t += 20.0
    events = decode(tr, CFG, record_end_ms=t + 1000.0)
    assert not any(isinstance(e, Dose) for e in events)


def test_record_beginning_mid_dose_has_no_confirmed_onset():
    """I5: if the recording begins with the line already HIGH, transitions[0]'s
    timestamp is only when recording started, not a witnessed rising edge -- it
    must not be reported as an encoder-confirmed onset.

    CHANGED BY TASK 9e ITEM 1 FIX ROUND 1 (review 1 I-1, Jake's decision). This test
    used to pin Dose(onset_ms=None, completion_ms=200.0) and count 50 uL, because the
    falling edge was observed. It no longer counts. A HIGH the record begins inside may
    be a dose's tail, or the tail of config_frame's lead, and review 1 counted 50-200 uL
    from a correct frame recorded from inside that lead. So it is now a
    PartialAtRecordStart, reported and never counted. The cost is at most one HIGH run
    per record, the one in flight when recording began. That run can hold a second dose
    behind a late fall: see test_a_record_start_run_can_hold_a_second_dose_behind_a_late_fall."""
    tr = [Transition(0.0, 1), Transition(200.0, 0)]
    events = decode(tr, CFG, record_end_ms=1000.0)
    assert events == [PartialAtRecordStart(seen_from_ms=0.0, end_ms=200.0)]
    assert volume_ul(events, CFG) == 0.0


def test_config_flags_field_never_decodes_below_one_pulse():
    """I6 invariant: a validated config frame's flags field can never carry
    fewer than 1 pulse (flags = fields[2] - 1 would go negative, and Python's
    negative-int bitwise AND would then report both capability flags as
    fitted). 1 pulse -- the smallest a real field ever reaches -- must decode
    to flags=0 (both False), not raise the assertion that guards this.

    CHANGED BY PLAN 2026-11-07 TASK 7: the tail is the box's old 400 ms, not a 100 ms
    field gap (see test_config_frame_decodes_revolutions_and_capability_flags)."""
    t, tr = 1000.0, [Transition(0.0, 1)]

    def field(n, gap_after):
        nonlocal t
        for _ in range(n):
            tr.append(Transition(t, 0)); t += 20.0
            tr.append(Transition(t, 1)); t += 20.0
        t += gap_after - 20.0

    field(3, 100.0)   # preamble
    field(2, 100.0)   # revolutions = 2
    field(1, 400.0)   # flags field at its minimum: 1 pulse -> flags = 0; the old 400 ms tail
    tr.append(Transition(t, 0))  # settles LOW = armed: the frame's terminator

    events = decode(tr, CFG, record_end_ms=t + 1000.0)
    announcements = [e for e in events if isinstance(e, ConfigAnnouncement)]
    assert len(announcements) == 1
    assert announcements[0].air_sensor_fitted is False
    assert announcements[0].float_switch_fitted is False


def test_truncated_config_frame_with_no_terminator_decodes_to_nothing():
    """I4: an intended 2-pulse flags field cut to 1 pulse, with no LOW terminator
    ever observed (the recording simply ends while the line is still HIGH), must
    decode to no ConfigAnnouncement at all -- not a confident, wrong one. Before
    fix round 1c this produced ConfigAnnouncement(revolutions_per_dose=2,
    air_sensor_fitted=False, float_switch_fitted=False) -- both flags silently
    wrong relative to the intended air_sensor_fitted=True, float_switch_fitted=False.

    Fix round 2: asserts the complete event list, not just the absence of a
    ConfigAnnouncement -- a check of only what's missing cannot catch what's
    produced in its place, and this fixture did produce something in place of
    it (an open-ended Fault swallowing the whole record) throughout the window
    where the I4 x C2 interaction defect was live. The preamble-anchored but
    unterminated attempt is config traffic, not noise (fix round 2), so it and
    the 1000 ms of HIGH before it merge into one Fault: the box was disarmed
    for the entire unresolved span, not delivering a dose."""
    t, tr = 1000.0, [Transition(0.0, 1)]

    def field(n, gap_after):
        nonlocal t
        for _ in range(n):
            tr.append(Transition(t, 0)); t += 20.0
            tr.append(Transition(t, 1)); t += 20.0
        t += gap_after - 20.0

    field(3, 100.0)   # preamble
    field(2, 100.0)   # revolutions = 2
    field(1, 100.0)   # flags field: intended 2 pulses, cut to 1 -- no terminator follows

    for extra in (201.0, 400.0, 1000.0, 5000.0):
        events = decode(tr, CFG, record_end_ms=t + extra)
        assert events == [Fault(start_ms=0.0, end_ms=None)]
        assert volume_ul(events, CFG) == 0.0


def test_a_disarmed_box_twenty_millisecond_high_is_not_a_delivered_dose():
    """Task 9e item 1 (Task 9b review 1 P-2). While the box is disarmed the witness mux
    shows the supervisor's push-pull CFG_PULSE, so a wrong or faulty supervisor can put
    a 20 ms HIGH on a LOW line: the shape of one config pulse with its polarity inverted
    (review 1 C-3 produced exactly this by accident). No dose the hardware certifies is
    anywhere near that short, and the record must not count 50 uL for it. Spec 4.3's
    "never that it delivered" is otherwise true only while armed."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1020.0, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert not [e for e in events if isinstance(e, Dose)], events
    assert volume_ul(events, CFG) == 0.0
    # Evidence of a supervisor or wiring fault, kept in the record rather than dropped
    # or folded into Fault.
    assert events == [ShortHigh(start_ms=1000.0, end_ms=1020.0)]


def test_the_minimum_dose_width_is_the_encoder_paths_own_bound():
    """(200N - 97) step periods, a step being revolution_period_ms / 200. Derived in
    witness.py at DOSE_SHORTFALL_STEPS from gen_juicer_sequencer.py: the line has risen by
    a dose's 97th commanded step edge (IDX_FRESH forces it at v = 96, +1 for the reload
    slop) and cannot fall before the falling edge of its 200N-th (DA_N in the completion
    NAND4). A tolerance picked by hand would not be pinned to anything the board does.

    CHANGED BY FIX ROUND 1 (review 1 I-2): the step period is the shorter of the
    snapshot's and the board's (_place_step_clock: STEP_CLK = 11.0592 MHz / 2^14, 296.3 ms
    per revolution since Step 9n). A snapshot period longer than the board's, such as the
    published 300 ms, therefore cannot raise the minimum above what a healthy dose clears.
    T_fault still follows the snapshot's period, unchanged."""
    assert (STEPS_PER_REVOLUTION, DOSE_SHORTFALL_STEPS) == (200, 97)
    assert BOARD_REVOLUTION_PERIOD_MS == pytest.approx(296.2963, abs=1e-4)
    board = [103 / .675, 303 / .675, 503 / .675, 703 / .675]
    published = [JuicerConfig(n, 300.0, 50.0 * n, True, True) for n in (1, 2, 3, 4)]
    assert [c.min_dose_ms for c in published] == pytest.approx(board)
    assert [c.t_fault_ms for c in published] == [500.0, 800.0, 1100.0, 1400.0]
    far_too_long = [JuicerConfig(n, 450.0, 50.0 * n, True, True) for n in (1, 2, 3, 4)]
    assert [c.min_dose_ms for c in far_too_long] == pytest.approx(board)
    # A snapshot period SHORTER than the board's shrinks the minimum (fewer forgeries refused,
    # never a dose): the 1 kHz design's 200 ms, which no board was built to, and half of it.
    at_1khz = [JuicerConfig(n, 200.0, 50.0 * n, True, True) for n in (1, 2, 3, 4)]
    assert [c.min_dose_ms for c in at_1khz] == [103.0, 303.0, 503.0, 703.0]
    assert [c.step_ms for c in at_1khz] == [1.0] * 4
    assert JuicerConfig(1, 100.0, 50.0, True, True).min_dose_ms == 51.5
    for c in published + far_too_long:
        # Below T_fault, and a healthy dose of this board clears it by 97 steps, 143.7 ms.
        assert 0.0 < c.min_dose_ms < c.t_fault_ms
        assert (BOARD_REVOLUTION_PERIOD_MS * c.revolutions_per_dose - c.min_dose_ms
                == pytest.approx(97 / .675))


@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_a_high_at_the_minimum_is_a_dose_and_one_millisecond_under_is_not(revolutions):
    config = JuicerConfig(revolutions, 200.0, 50.0 * revolutions, True, True)
    m = config.min_dose_ms
    at = decode([Transition(0.0, 0), Transition(1000.0, 1), Transition(1000.0 + m, 0)],
                config, record_end_ms=5000.0)
    assert at == [Dose(onset_ms=1000.0, completion_ms=1000.0 + m)]
    assert volume_ul(at, config) == config.ul_per_dose
    under = decode([Transition(0.0, 0), Transition(1000.0, 1),
                    Transition(1000.0 + m - 1.0, 0)], config, record_end_ms=5000.0)
    assert under == [ShortHigh(start_ms=1000.0, end_ms=1000.0 + m - 1.0)]
    assert volume_ul(under, config) == 0.0


def test_a_short_high_between_doses_takes_nothing_from_the_doses_around_it():
    """200 ms dose, 50 ms LOW, a 20 ms HIGH, 50 ms LOW, 200 ms dose: two doses, 100 uL."""
    tr = [
        Transition(0.0, 0),
        Transition(1000.0, 1), Transition(1200.0, 0),
        Transition(1250.0, 1), Transition(1270.0, 0),
        Transition(1320.0, 1), Transition(1520.0, 0),
    ]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert events == [
        Dose(onset_ms=1000.0, completion_ms=1200.0),
        ShortHigh(start_ms=1250.0, end_ms=1270.0),
        Dose(onset_ms=1320.0, completion_ms=1520.0),
    ]
    assert volume_ul(events, CFG) == 100.0


def test_a_snapshot_period_longer_than_the_boards_does_not_refuse_a_healthy_dose():
    """Task 9e item 1 review 1, I-2, at this board's clock (Step 9n). A healthy 2-revolution
    pulse is 400.906 steps wide (tests/test_witness_logic.py), 593.9 ms at 675 Hz. A minimum
    scaled by a snapshot that said 450 ms a revolution would be 681.8 ms, and the record
    would lose 100 uL it had delivered."""
    config = JuicerConfig(2, 450.0, 100.0, True, True)
    width = 400.906 / .675
    assert width < 303 * 450.0 / 200
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1000.0 + width, 0)]
    events = decode(tr, config, record_end_ms=3000.0)
    assert events == [Dose(onset_ms=1000.0, completion_ms=1000.0 + width)]
    assert volume_ul(events, config) == 100.0


@pytest.mark.parametrize("period_ms", [300.0, 450.0])
@pytest.mark.parametrize("revolutions", [1, 2, 3, 4])
def test_every_healthy_dose_of_this_board_counts_under_the_published_snapshot(
        revolutions, period_ms):
    """The same at every N. The healthy width is the model's 200N + 0.906 steps, and the
    narrowest full delivery it certifies is the still-then-catch-up rotor's 200N - 95
    (tests/test_witness_min_width.py), at 675 steps a second."""
    config = JuicerConfig(revolutions, period_ms, 50.0 * revolutions, True, True)
    for steps in (200.0 * revolutions + 0.906, 200.0 * revolutions - 95.0):
        width = steps / .675
        events = decode([Transition(0.0, 0), Transition(1000.0, 1),
                         Transition(1000.0 + width, 0)], config, record_end_ms=5000.0)
        assert events == [Dose(onset_ms=1000.0, completion_ms=1000.0 + width)], width
        assert volume_ul(events, config) == config.ul_per_dose


@pytest.mark.parametrize("observed_ms", [20.0, 103.0, 399.0])
def test_a_record_that_begins_in_a_high_counts_nothing_whatever_its_width(observed_ms):
    """I5 x Task 9e item 1. The record begins with the line HIGH, and it falls observed_ms
    later. The rising edge was never witnessed, so the HIGH's true width is unknown, and
    at least what was observed. Whatever the observed width under T_fault, it is a
    PartialAtRecordStart and does not count.

    CHANGED BY FIX ROUND 1 (review 1 I-1). This test pinned ShortHigh(start_ms=None) for
    a 20 ms tail, and an observed tail of at least the minimum stayed the counted I5 Dose.
    Neither does now. A width judgement needs the rising edge."""
    events = decode([Transition(0.0, 1), Transition(observed_ms, 0)], CFG,
                    record_end_ms=1000.0)
    assert events == [PartialAtRecordStart(seen_from_ms=0.0, end_ms=observed_ms)]
    assert volume_ul(events, CFG) == 0.0


def test_a_record_that_begins_in_a_high_still_faults_once_it_reaches_t_fault():
    """The record shows a HIGH that lasted t_fault_ms, so it is a Fault, as before; its
    start_ms is when recording began. A record that never leaves that HIGH is a Fault
    open at the end. One that ends before T_fault is a PartialAtRecordStart, also open."""
    assert decode([Transition(0.0, 1), Transition(400.0, 0)], CFG,
                  record_end_ms=1000.0) == [Fault(start_ms=0.0, end_ms=400.0)]
    assert decode([Transition(0.0, 1)], CFG, record_end_ms=1000.0) == [
        Fault(start_ms=0.0, end_ms=None)]
    assert decode([Transition(0.0, 1)], CFG, record_end_ms=150.0) == [
        PartialAtRecordStart(seen_from_ms=0.0, end_ms=None)]


def test_only_the_records_first_high_can_be_partial():
    """The cost of the rule, pinned: one HIGH per record at most. Every later HIGH has an
    observed rising edge and is judged on width as usual."""
    tr = [Transition(0.0, 1), Transition(150.0, 0),
          Transition(1000.0, 1), Transition(1200.0, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert events == [PartialAtRecordStart(seen_from_ms=0.0, end_ms=150.0),
                      Dose(onset_ms=1000.0, completion_ms=1200.0)]
    assert volume_ul(events, CFG) == 50.0


def test_a_bridged_run_is_never_a_dose():
    """Task 9e item 1 fix round 2 (ruling R-L34), from review 1's example. Two 90 ms HIGHs
    split by a 20 ms LOW are bridged (Task 3's C2) into one 200 ms run, the width of a
    healthy 1-revolution dose. It used to count 50 uL. A real dose is one continuous
    hardware HIGH (DOSE_PULSE through the mux while ARM is HIGH), so a run the decoder had
    to bridge is not one. Named by string so this module imports on the round-1 decoder."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1090.0, 0),
          Transition(1110.0, 1), Transition(1200.0, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert volume_ul(events, CFG) == 0.0, events
    assert not [e for e in events if isinstance(e, Dose)], events
    assert [type(e).__name__ for e in events] == ["BridgedHigh"], events


@pytest.mark.parametrize("first_low_ms, counted", [
    (10.0, False),      # the record began 10 ms before a real dose's rise
    (35.0, False),      # at the ceiling: still could be a config pulse
    (35.5, True),       # longer than any config pulse: the armed baseline is visible
    (1000.0, True),
])
def test_the_record_start_rules_cost_is_a_dose_after_a_short_first_low(first_low_ms,
                                                                       counted):
    """THE COST of fix round 3 (ruling R-L36), pinned. The record begins LOW, and a real
    200 ms dose rises first_low_ms later. If that first LOW is 35 ms or shorter, the
    record cannot tell it from a config pulse, nor the HIGH after it from that pulse's
    frame. So the dose comes before the armed baseline is visible: a HighBeforeBaseline,
    reported and NOT counted. A first LOW longer than 35 ms shows the baseline, and the
    dose counts. On the board the refused case is a record started within the last 35 ms
    of the armed-idle LOW before a dose: at most one HIGH run per record, which can hold
    a second dose behind a late fall (fix round 4)."""
    tr = [Transition(0.0, 0), Transition(first_low_ms, 1),
          Transition(first_low_ms + 200.0, 0)]
    events = decode(tr, CFG, record_end_ms=first_low_ms + 2000.0)
    if counted:
        assert events == [Dose(onset_ms=first_low_ms, completion_ms=first_low_ms + 200.0)]
        assert volume_ul(events, CFG) == 50.0
    else:
        assert events == [HighBeforeBaseline(start_ms=first_low_ms,
                                             end_ms=first_low_ms + 200.0, bridged_lows=0)]
        assert volume_ul(events, CFG) == 0.0


def test_only_the_first_high_run_can_come_before_the_baseline():
    """At most one HIGH run per record. A short first LOW, a dose (refused), a 50 ms armed
    LOW, then a dose: the 50 ms LOW is the baseline, and everything after it is judged as
    usual."""
    tr = [Transition(0.0, 0), Transition(10.0, 1), Transition(210.0, 0),
          Transition(260.0, 1), Transition(460.0, 0)]
    events = decode(tr, CFG, record_end_ms=2000.0)
    assert events == [HighBeforeBaseline(start_ms=10.0, end_ms=210.0, bridged_lows=0),
                      Dose(onset_ms=260.0, completion_ms=460.0)]
    assert volume_ul(events, CFG) == 50.0


def test_a_high_before_the_baseline_that_reaches_t_fault_is_still_a_fault():
    tr = [Transition(0.0, 0), Transition(10.0, 1), Transition(500.0, 0)]
    assert decode(tr, CFG, record_end_ms=2000.0) == [Fault(start_ms=10.0, end_ms=500.0)]


# Dose shapes from both simulators, in model steps (= ms at 1 kHz), as re-review 1 took
# them (scratchpad rev9e1/shapes.json; zero-delay, typ and max agree): a healthy dose
# rises 0.094 after DOSE_ACTIVE and falls at 201 (1 rev) or 401 (2 rev). A dose queued
# behind a PRIME tap rises 0.094 after the park ends. A lagging rotor (any lag from 2 to 24
# steps) settles out over the harness's 15 steps and falls at 216.
HEALTHY_1REV = (0.094, 201.0)
HEALTHY_2REV = (0.094, 401.0)
LAGGING_1REV = (0.125, 216.0)


@pytest.mark.parametrize("cfg_high_ms, low_ms, revolutions, kind", [
    (120.0, 0.094, 1, "BridgedHigh"),
    (60.0, 1.0, 1, "BridgedHigh"),
    (150.0, 1.0, 2, "BridgedHigh"),
    (200.0, 0.094, 1, "Fault"),        # the merged run reaches T_fault: a Fault, as ever
])
def test_a_dose_queued_behind_a_gate_closure_is_bridged_onto_the_cfg_high(
        cfg_high_ms, low_ms, revolutions, kind):
    """R-L34's second named cost (fix round 4, re-review 1 NB-1; ruling R-L37 keeps it).
    While a PRIME/PURGE tap, its park, or N-2's arming into a closed gate holds ARM LOW,
    the mux shows the supervisor's CFG_PULSE HIGH. A reward request queued meanwhile
    starts its dose the moment ARM returns, and both simulators put its rise 0.094 steps
    later. So the line is CFG HIGH, a LOW of 0.1-1 ms, then a certified dose. If the
    recorder resolves that LOW, the decoder bridges the dose onto the CFG HIGH. Under
    T_fault that is a BridgedHigh, reported at 0 uL, where round 0 counted one dose. It
    fails in the refuse direction, and requests during a PRIME are rare."""
    config = JuicerConfig(revolutions, 200.0, 50.0 * revolutions, True, True)
    rise, fall = HEALTHY_2REV if revolutions == 2 else HEALTHY_1REV
    t_open = 1000.0 + cfg_high_ms                  # ARM returns; the line shows DOSE_PULSE
    dose_on = t_open + low_ms
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(t_open, 0),
          Transition(dose_on, 1), Transition(dose_on + (fall - rise), 0)]
    events = decode(tr, config, record_end_ms=dose_on + 3000.0)
    assert [type(e).__name__ for e in events] == [kind]
    assert volume_ul(events, config) == 0.0


@pytest.mark.parametrize("start_into_dose_ms", [100.0, 150.0])
def test_a_record_start_run_can_hold_a_second_dose_behind_a_late_fall(start_into_dose_ms):
    """THE RECORD-START COST, MEASURED (fix round 4, re-review 1 NB-2). The rule refuses
    at most one HIGH RUN per record, not one dose. A lagging rotor's pulse falls at 216.
    The next queued dose starts 50 ms after DOSE_ACTIVE's fall (_place_rate_limit_counter),
    so the witness LOW between them is 34.1 ms, under the 35 ms ceiling. If the record
    starts 100 or 150 ms into the first dose, both doses are one onset-less run, a single
    PartialAtRecordStart at 0 uL. The second dose was fully observed and certified, and
    it is lost as well. Round 0 counted 50 uL."""
    rise1, fall1 = LAGGING_1REV
    rise2, fall2 = 250.0 + HEALTHY_1REV[0], 250.0 + HEALTHY_1REV[1]
    assert (rise2 - fall1) == pytest.approx(34.094) and rise2 - fall1 <= 35.0
    t0 = 1000.0 + start_into_dose_ms
    tr = [Transition(t0, 1), Transition(1000.0 + fall1, 0),
          Transition(1000.0 + rise2, 1), Transition(1000.0 + fall2, 0)]
    events = decode(tr, CFG, record_end_ms=1000.0 + fall2 + 2000.0)
    assert events == [PartialAtRecordStart(seen_from_ms=t0, end_ms=1000.0 + fall2)]
    assert volume_ul(events, CFG) == 0.0


def test_after_a_healthy_fall_the_record_start_run_holds_only_its_own_dose():
    """The control for the case above: a healthy first dose falls at 201, the LOW before
    the queued dose is 49.1 ms, and the second dose counts."""
    rise2, fall2 = 250.0 + HEALTHY_1REV[0], 250.0 + HEALTHY_1REV[1]
    tr = [Transition(1100.0, 1), Transition(1000.0 + HEALTHY_1REV[1], 0),
          Transition(1000.0 + rise2, 1), Transition(1000.0 + fall2, 0)]
    events = decode(tr, CFG, record_end_ms=1000.0 + fall2 + 2000.0)
    assert events == [PartialAtRecordStart(seen_from_ms=1100.0, end_ms=1201.0),
                      Dose(onset_ms=1000.0 + rise2, completion_ms=1000.0 + fall2)]
    assert volume_ul(events, CFG) == 50.0


def test_a_high_still_open_at_the_record_end_is_not_judged_on_width():
    """A HIGH that the record ends inside may yet become a dose. 20 ms in, it stays the
    unresolved Dose it always was, completion None, and volume_ul() does not count it."""
    events = decode([Transition(0.0, 0), Transition(1000.0, 1)], CFG,
                    record_end_ms=1020.0)
    assert events == [Dose(onset_ms=1000.0, completion_ms=None)]
    assert volume_ul(events, CFG) == 0.0


def test_glitch_bridged_short_highs_are_one_bridged_run():
    """Two 20 ms HIGHs either side of a 10 ms LOW glitch are one 50 ms run (C2's
    bridging).

    CHANGED BY FIX ROUND 2 (ruling R-L34). This test was
    test_glitch_bridged_short_highs_are_judged_on_their_merged_width and pinned a
    ShortHigh. A bridged run is now a BridgedHigh whatever its width, because bridging
    is checked before width: it was never one continuous HIGH. Still 0 uL."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1020.0, 0),
          Transition(1030.0, 1), Transition(1050.0, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert events == [BridgedHigh(start_ms=1000.0, end_ms=1050.0, bridged_lows=1)]
    assert volume_ul(events, CFG) == 0.0


def test_a_bridged_run_that_reaches_t_fault_is_still_a_fault():
    """C2's merge is unchanged for faults (R-L34): the noise-glitch case above it, and a
    bridged run that crosses T_fault, decode exactly as before fix round 2."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1200.0, 0),
          Transition(1220.0, 1), Transition(1420.0, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert events == [Fault(start_ms=1000.0, end_ms=1420.0)]
    assert volume_ul(events, CFG) == 0.0


@pytest.mark.parametrize("gap_ms, kinds", [
    (50.0, ["Dose", "Dose"]),     # spec 3.1's nominal minimum: never bridged
    (35.5, ["Dose", "Dose"]),     # just over CONFIG_PULSE_MAX_MS: never bridged
    (35.0, ["Fault"]),            # at the ceiling: bridged, and the pair reaches T_fault
    (25.0, ["Fault"]),
])
def test_two_doses_are_bridged_only_by_a_low_under_the_config_pulse_ceiling(gap_ms,
                                                                         kinds):
    """R-L34's check on the inter-dose gap. Bridging needs a LOW of at most
    CONFIG_PULSE_MAX_MS (35 ms), below spec 3.1's 50 ms, so two real doses that far apart
    are never merged. On the board that 50 ms runs from DOSE_ACTIVE's fall, not the
    witness's (_place_rate_limit_counter), so a pulse that falls more than about 15 ms
    late leaves a shorter LOW. Two healthy doses bridged that way reach T_fault and are
    a Fault, as they were before R-L34: both are lost, in the refuse direction."""
    tr = [Transition(0.0, 0), Transition(1000.0, 1), Transition(1200.0, 0),
          Transition(1200.0 + gap_ms, 1), Transition(1400.0 + gap_ms, 0)]
    events = decode(tr, CFG, record_end_ms=3000.0)
    assert [type(e).__name__ for e in events] == kinds
    assert volume_ul(events, CFG) == 50.0 * kinds.count("Dose")


def test_aborted_config_frame_is_not_counted_as_a_delivered_dose():
    """Fix round 2: the I4 x C2 interaction. I4 (fix round 1c) marked a frame's
    pulses consumed only inside the validated branch, so a rejected attempt
    left every pulse unconsumed; C2's bridging loop (fix round 1a) then had no
    way to tell that config traffic from generic noise and bridged straight
    through it, merging an aborted announcement into the surrounding HIGH run
    and reporting the whole thing as one completed, delivered Dose.

    A valid 3-pulse preamble, one pulse into the next field, then a genuine
    return to LOW (the box aborting or re-arming mid-announcement): no fluid
    was delivered, and it must decode to a Fault, never a Dose -- config
    frames are only emitted while disarmed (spec 2.2.1), and disarmed *is*
    the fault state (spec 2.2), so a span containing an aborted announcement
    genuinely was one."""
    tr = [
        Transition(0.0, 1), Transition(5.0, 0), Transition(25.0, 1), Transition(45.0, 0),
        Transition(65.0, 1), Transition(85.0, 0), Transition(105.0, 1), Transition(205.0, 0),
        Transition(225.0, 1), Transition(245.0, 0),
    ]
    events = decode(tr, CFG, record_end_ms=5245.0)
    assert events == [Fault(start_ms=0.0, end_ms=245.0)]
    assert volume_ul(events, CFG) == 0.0


# ------------------------------------------------ plan 2026-11-07 Task 7: the generation field
# The frame as spec 2.2.1 lays it out since Task 7, built here independently of
# supervisor.config_frame: a lead, then the preamble (3), revolutions, flags + 1 and
# generation + 1 fields of 20 ms LOW pulses 20 ms apart, 100 ms between fields, a tail of
# at least the largest legal T_fault, and a 100 ms LOW terminator. Before Task 7 there were
# three fields and a 400 ms tail; tests/test_supervisor.py round-trips the encoder itself.

LEAD_MS, TAIL_MS, OLD_TAIL_MS = 1450.0, 1450.0, 400.0
DEC_MAX_W = JuicerConfig(4, 300.0, 200.0, True, True)   # the largest legal T_fault, 1400 ms


def fields_of(rev, air, flt, gen):
    flags = (1 if air else 0) | (2 if flt else 0)
    return [3, rev, flags + 1] + ([] if gen is None else [gen + 1])


def frame_segs(fields, tail_ms=TAIL_MS, lead_ms=LEAD_MS):
    """(level, ms) pairs: the lead, the fields, the tail, the terminator."""
    segs = [(1, lead_ms)]
    for f_i, count in enumerate(fields):
        for p in range(count):
            segs.append((0, 20.0))
            if p != count - 1:
                segs.append((1, 20.0))
        segs.append((1, tail_ms if f_i == len(fields) - 1 else 100.0))
    segs.append((0, 100.0))
    return segs


def pulse_indices(fields):
    """The segment index of every config pulse, field by field."""
    out, k = [], 1
    for count in fields:
        field = []
        for p in range(count):
            field.append(k)
            k += 2 if p != count - 1 else 1
        k += 1
        out.append(field)
    return out


def decode_segs(segs, config, t0=1000.0):
    """Recorded from an armed-LOW baseline; the line stays LOW (armed) after the
    terminator for 1 s."""
    tr, t = [Transition(0.0, 0)], t0
    for level, ms in segs:
        tr.append(Transition(t, level))
        t += ms
    return decode(tr, config, record_end_ms=t + 1000.0)


def as_tuple(a):
    return (a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
            a.policy_generation)


def announcement(events):
    anns = [e for e in events if isinstance(e, ConfigAnnouncement)]
    assert len(anns) == 1, events
    return as_tuple(anns[0])


def only_event(events):
    """The one event after the disarmed span's Fault, which starts at the lead's rise."""
    assert isinstance(events[0], Fault) and events[0].start_ms == 1000.0, events
    assert len(events) == 2, events
    return events[1]


EDGE_TRUTH = (2, True, False, 5)


def frame_with_every_pulse_ms(width_ms):
    segs = [(lvl, width_ms if lvl == 0 and ms == 20.0 else ms)
            for lvl, ms in frame_segs(fields_of(*EDGE_TRUTH))]
    return decode_segs(segs, CFG)


def frame_with_one_pulse_ms(width_ms, k):
    segs = frame_segs(fields_of(*EDGE_TRUTH))
    assert segs[k] == (0, 20.0)
    segs[k] = (0, width_ms)
    return decode_segs(segs, CFG)


def test_a_three_field_frame_from_an_old_record_still_decodes_with_no_generation():
    """A record made before Task 7: three fields and a 400 ms tail. It decodes exactly as
    it did, and says it carries no generation."""
    events = decode_segs(frame_segs(fields_of(2, True, False, None), tail_ms=OLD_TAIL_MS), CFG)
    assert [type(e) for e in events] == [Fault, ConfigAnnouncement]
    ann, t = events[1], events[1].t_ms
    assert ann == ConfigAnnouncement(t, 2, True, False, policy_generation=None)   # 400 ms tail
    assert volume_ul(events, CFG) == 0.0


def test_every_old_three_field_frame_decodes_as_before():
    for rev in (1, 2, 3, 4):
        for air in (False, True):
            for flt in (False, True):
                for dec in (CFG, DEC_MAX_W):
                    events = decode_segs(frame_segs(fields_of(rev, air, flt, None),
                                                    tail_ms=OLD_TAIL_MS), dec)
                    assert [type(e) for e in events] == [Fault, ConfigAnnouncement]
                    assert announcement(events) == (rev, air, flt, None)
                    assert volume_ul(events, dec) == 0.0


def test_a_generation_field_over_eight_pulses_is_rejected():
    ev = decode_segs(frame_segs([3, 1, 4, 9]), CFG)
    assert [type(e) for e in ev] == [Fault] and volume_ul(ev, CFG) == 0.0


def test_a_frame_with_five_fields_is_rejected():
    ev = decode_segs(frame_segs([3, 1, 4, 1, 1]), CFG)
    assert not [e for e in ev if isinstance(e, ConfigAnnouncement)] and volume_ul(ev, CFG) == 0.0
    assert [type(e) for e in ev] == [Fault]


# Jake, 2026-11-07 (plan review): REJECT OUT-OF-SPEC FRAMES. A frame is accepted only if
# every config pulse and every gap in it is within its specified width (20 ms pulses,
# CONFIG_PULSE_TOLERANCE_MS stated in witness.py and spec 2.2.1). Otherwise decode() reports
# an AnnouncementUnreadable event and takes NO configuration from it. Never a confident wrong one.
STRETCH_TRUTHS = [(rev, air, flt, gen) for rev in (1, 2, 3, 4) for air in (False, True)
                  for flt in (False, True) for gen in (0, 3, 7)]
FIELD_INDEX = {"preamble": 0, "revolutions": 1, "flags": 2, "generation": 3}


def own_config(truth, period=200.0):
    rev, air, flt, _ = truth
    return JuicerConfig(rev, period, 50.0 * rev, air, flt)


@pytest.mark.parametrize("field", ["preamble", "revolutions", "flags", "generation"])
@pytest.mark.parametrize("stretch_ms", [5.0, 15.5, 30.0])
def test_a_stretched_config_pulse_is_unreadable_never_a_wrong_announcement(field, stretch_ms):
    """Every pulse of the field, one at a time, at every configuration and generations 0,
    3 and 7. 25 ms is a short LOW still; 35.5 and 50 ms are wider than CONFIG_PULSE_MAX_MS,
    so the decoder must recognise them as a config pulse from the traffic around them (or,
    for a frame's last pulse, from the field it leaves unclosed) and not as a terminator."""
    for truth in STRETCH_TRUTHS:
        fields = fields_of(*truth)
        for k in pulse_indices(fields)[FIELD_INDEX[field]]:
            segs = frame_segs(fields)
            segs[k] = (0, 20.0 + stretch_ms)
            for cfg in (own_config(truth), own_config(truth, 300.0), DEC_MAX_W):
                events = decode_segs(segs, cfg)
                anns = events
                assert not [a for a in anns if isinstance(a, ConfigAnnouncement)
                            and (a.revolutions_per_dose, a.air_sensor_fitted,
                                 a.float_switch_fitted, a.policy_generation) != truth], \
                    (truth, k, events)
                assert any(isinstance(e, AnnouncementUnreadable) for e in events), \
                    (truth, k, events)
                assert not [e for e in events if isinstance(e, ConfigAnnouncement)]
                assert volume_ul(events, cfg) == 0.0, (truth, k, events)


def test_a_correct_frame_at_the_tolerance_edges_still_decodes():
    truth = EDGE_TRUTH
    # The tolerance itself, pinned: above 2.2 ms for a 1 ms tick and recorder on a pulse,
    # below 3 ms so a field gap at its top stays under the 103 ms shortest certified dose.
    assert CONFIG_PULSE_TOLERANCE_MS == 2.5
    fields = fields_of(*truth)
    intra, between, _ = gap_indices(fields)
    for k, width_ms in [(intra[0], 22.5), (intra[0], 17.5), (between[0], 102.5),
                        (between[0], 97.5)]:
        segs = frame_segs(fields)
        segs[k] = (1, width_ms)
        assert announcement(decode_segs(segs, CFG)) == truth, (k, width_ms)
    edge = 20.0 + CONFIG_PULSE_TOLERANCE_MS
    assert announcement(frame_with_every_pulse_ms(edge)) == truth
    assert announcement(frame_with_every_pulse_ms(20.0 - CONFIG_PULSE_TOLERANCE_MS)) == truth
    for k in [k for field in pulse_indices(fields_of(*truth)) for k in field]:
        assert isinstance(only_event(frame_with_one_pulse_ms(edge + 0.5, k)),
                          AnnouncementUnreadable)
        assert isinstance(only_event(frame_with_one_pulse_ms(
            20.0 - CONFIG_PULSE_TOLERANCE_MS - 0.5, k)), AnnouncementUnreadable)


def gap_indices(fields):
    """(intra-field gap indices, field gap indices, the tail's index) in frame_segs."""
    pulses = pulse_indices(fields)
    intra = [k + 1 for field in pulses for k in field[:-1]]
    closing = [field[-1] + 1 for field in pulses]
    return intra, closing[:-1], closing[-1]


@pytest.mark.parametrize("gap, width_ms", [
    ("intra", 17.0), ("intra", 23.0), ("intra", 35.0), ("intra", 50.0),
    ("field", 55.0), ("field", 97.0), ("field", 103.0), ("field", 150.0), ("field", 1000.0),
    ("tail", 1399.0), ("tail", 400.0), ("tail", 103.0), ("tail", 100.0),
])
def test_an_out_of_spec_gap_is_unreadable_never_a_wrong_announcement(gap, width_ms):
    """Jake's rule covers the gaps too: 20 ms inside a field, 100 ms between fields, and a
    generation frame's tail at least the largest legal T_fault (1400 ms). A HIGH from 50 ms
    up to a field gap's tolerance closing the last field is a field gap, not a tail: the
    record cannot tell it from a frame whose last pulse was stretched into a terminator."""
    for truth in STRETCH_TRUTHS:
        fields = fields_of(*truth)
        intra, between, tail = gap_indices(fields)
        targets = {"intra": intra, "field": between, "tail": [tail]}[gap]
        for k in targets:
            segs = frame_segs(fields)
            segs[k] = (1, width_ms)
            for cfg in (own_config(truth), DEC_MAX_W):
                events = decode_segs(segs, cfg)
                assert not [e for e in events if isinstance(e, ConfigAnnouncement)], \
                    (truth, k, events)
                assert any(isinstance(e, AnnouncementUnreadable) for e in events), \
                    (truth, k, events)
                assert volume_ul(events, cfg) == 0.0


def test_the_tail_and_lead_edges_that_still_decode():
    truth = EDGE_TRUTH
    fields = fields_of(*truth)
    _, _, tail = gap_indices(fields)
    segs = frame_segs(fields)
    segs[tail] = (1, 1400.0)                     # exactly the largest legal T_fault
    assert announcement(decode_segs(segs, CFG)) == truth
    # CHANGED BY TASK 7 FIX ROUND 1 (review 1, I-2 and C-1): a three-field frame's tail was
    # any HIGH over 102.5 ms. It must now last from CONFIG_OLD_TAIL_MIN_MS (300 ms) to under
    # the 1400 ms of a generation-length tail; the box before Task 7 emitted 400 ms.
    old_fields = fields_of(2, True, False, None)
    assert CONFIG_OLD_TAIL_MIN_MS == 300.0
    for tail_ms in (300.0, 1399.9):
        old = frame_segs(old_fields, tail_ms=tail_ms)
        assert announcement(decode_segs(old, CFG)) == (2, True, False, None)
    for tail_ms in (102.6, 299.9, 1400.0):
        events = decode_segs(frame_segs(old_fields, tail_ms=tail_ms), CFG)
        assert isinstance(only_event(events), AnnouncementUnreadable), (tail_ms, events)
    # Task 7 fix round 1: a frame's preamble must follow a lead of at least 1400 ms, unless
    # the record starts inside it.
    assert announcement(decode_segs(frame_segs(fields, lead_ms=1400.0), CFG)) == truth
    events = decode_segs(frame_segs(fields, lead_ms=1399.9), CFG)
    assert isinstance(only_event(events), AnnouncementUnreadable), events


@pytest.mark.parametrize("lead_ms", [20.0, 100.0, 102.5, 102.6, 103.0, 400.0, 1399.9, 1450.0])
def test_the_rest_of_a_frame_is_unreadable_whatever_the_high_before_it(lead_ms):
    """A frame with 3 revolutions recorded from inside the field gap after its preamble opens
    on [3, flags + 1, generation + 1] and the 1450 ms tail: a three-field frame's shape, and
    never a frame a box emits (an old frame's tail is 400 ms, a new frame has four fields).
    The decoder refuses it after any HIGH. CHANGED BY TASK 7 FIX ROUND 1 (review 1, C-1):
    96af61c refused it only after a HIGH of at most 102.5 ms, a gap inside a frame; after a
    longer one it announced (flags + 1, generation, None), and with a 103 ms field gap before
    it, a Dose. A full four-field frame, or an old three-field one with its 400 ms tail,
    decodes after a lead of 1400 ms or more, and since fix round 1 after no shorter HIGH whose
    start the record saw."""
    for air, flt, gen in product((False, True), (False, True), range(8)):
        rest = fields_of(3, air, flt, gen)[1:]
        assert rest[0] == 3
        events = decode_segs(frame_segs(rest, lead_ms=lead_ms), CFG)
        assert not [e for e in events if isinstance(e, ConfigAnnouncement)], events
        assert any(isinstance(e, AnnouncementUnreadable) for e in events), events
        assert volume_ul(events, CFG) == 0.0
        for fields in (fields_of(3, air, flt, gen), fields_of(3, air, flt, None)):
            tail = TAIL_MS if len(fields) == 4 else OLD_TAIL_MS
            events = decode_segs(frame_segs(fields, lead_ms=lead_ms, tail_ms=tail), CFG)
            assert volume_ul(events, CFG) == 0.0
            if lead_ms >= 1400.0:
                assert announcement(events) == (3, air, flt, fields[3] - 1 if len(fields) == 4
                                                else None)
            else:
                assert isinstance(only_event(events), AnnouncementUnreadable), events


def test_an_unreadable_announcement_is_never_counted():
    events = [AnnouncementUnreadable(0.0, 100.0, "test")]
    assert volume_ul(events, CFG) == 0.0
