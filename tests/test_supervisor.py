# tests/test_supervisor.py
import functools
from dataclasses import replace
from itertools import product

import pytest

from wl_xreward.supervisor import (
    CFG_PULSE_INVERTED,
    CONFIG_FRAME_TAIL_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    MAX_REVOLUTIONS,
    POLICY_GENERATION_MAX,
    ArmInputs,
    LoopState,
    announced_config,
    arm_inputs_from_levels,
    arm_sw_mcu_level,
    cfg_pulse_mcu_level,
    config_frame,
    frame_to_transitions,
    loop_step,
    preset_from_serial,
    preset_is_legal,
    read_preset_steps,
    should_arm,
)
from wl_xreward.witness import (
    CONFIG_PULSE_MAX_MS,
    AnnouncementUnreadable,
    BridgedHigh,
    ConfigAnnouncement,
    Dose,
    Fault,
    JuicerConfig,
    ShortHigh,
    Transition,
    decode,
    volume_ul,
)

from tests.supervisor_board import (
    ARMED_MS,
    SCENARIOS,
    cascade_read,
    frame_ms,
    gate_closing_just_after_arm,
)

GOOD = ArmInputs(
    abd_out_high=False,          # LOW = liquid
    air_sensor_bypassed=False,
    reservoir_above_float=True,
    dip_preset_steps=200,        # 1 revolution
    battery_ok=True,
    gate_open=True,              # ARM_GATE_X (RUN_PERMIT AND PARK_N AND STALL_N) HIGH
    gate_silent=False,
    doses_within_limit=True,
    press_within_limit=True,
)


# ---------------------------------------------------------------- arming policy

def test_arms_when_every_condition_is_met():
    assert should_arm(GOOD) is True


def test_refuses_when_the_line_is_not_liquid():
    assert should_arm(replace(GOOD, abd_out_high=True)) is False


def test_bypass_link_arms_despite_air():
    assert should_arm(replace(GOOD, abd_out_high=True, air_sensor_bypassed=True)) is True


# Every refusal other than air. The bypass link is only about the air sensor.
OTHER_REFUSALS = {
    "gate_closed": dict(gate_open=False),
    "low_reservoir": dict(reservoir_above_float=False),
    "flat_battery": dict(battery_ok=False),
    "preset_not_whole_revolution": dict(dip_preset_steps=150),
    "preset_zero": dict(dip_preset_steps=0),
    "preset_too_many_revolutions": dict(dip_preset_steps=1000),
}


@pytest.mark.parametrize("name", sorted(OTHER_REFUSALS))
def test_bypass_is_the_only_thing_that_can_override_air_and_overrides_nothing_else(name):
    bad = replace(GOOD, **OTHER_REFUSALS[name])
    assert should_arm(bad) is False
    assert should_arm(replace(bad, air_sensor_bypassed=True)) is False
    assert should_arm(replace(bad, abd_out_high=True, air_sensor_bypassed=True)) is False


@pytest.mark.parametrize("steps", [200, 400, 600, 800])
def test_every_legal_preset_arms_including_the_four_revolution_upper_bound(steps):
    assert preset_is_legal(steps) is True
    assert should_arm(replace(GOOD, dip_preset_steps=steps)) is True


@pytest.mark.parametrize("steps", [0, 1, 50, 100, 150, 199, 201, 456, 1000, 1200, 16328, -200])
def test_every_illegal_preset_refuses(steps):
    """Spec 4.2: a non-multiple of 200 gives up the rotor-phase guarantee silently, and an
    unbounded dose makes the witness pulse indistinguishable from a stuck line."""
    assert preset_is_legal(steps) is False
    assert should_arm(replace(GOOD, dip_preset_steps=steps)) is False


@pytest.mark.parametrize("field", [
    "abd_out_high", "air_sensor_bypassed", "reservoir_above_float",
    "dip_preset_steps", "battery_ok", "gate_open",
])
def test_an_unknown_input_never_arms(field):
    """None is falsy: it would read as 'liquid'. It must raise, never arm."""
    with pytest.raises(TypeError):
        should_arm(replace(GOOD, **{field: None}))


def test_ints_do_not_pass_for_bools():
    with pytest.raises(TypeError):
        replace(GOOD, battery_ok=1)


# ----------------------------------------------- raw levels -> meaning (the board)
# Truth tables written from the generator's documentation, not from the functions.

LEVELS_OK = dict(abd_out=0, bypass=1, float_sw=0)   # liquid, no shunt, float closed


def levels(**kw):
    return arm_inputs_from_levels(
        **{**LEVELS_OK, "preset_steps": 200, "battery_ok": True, "gate": 1,
           "gate_silent": False, "doses_within_limit": True,
           "press_within_limit": True, **kw})


def test_default_board_arms_only_with_liquid_and_float_closed():
    assert should_arm(levels()) is True


def test_float_switch_polarity_gen_juicer_sensors_668():
    """FLOAT_RAW pulled up: CLOSED (OK) reads LOW; OPEN or a broken wire reads HIGH."""
    assert levels(float_sw=0).reservoir_above_float is True
    assert levels(float_sw=1).reservoir_above_float is False   # low reservoir OR broken wire
    assert should_arm(levels(float_sw=1)) is False


def test_bypass_polarity_gen_juicer_sensors_678():
    """AIR_SENSOR_BYPASS pulled up: shunt ABSENT (default) reads HIGH = bypass OFF."""
    default_board = levels(bypass=1, abd_out=1)       # no shunt, ABD_OUT HIGH (air)
    assert default_board.air_sensor_bypassed is False
    assert should_arm(default_board) is False         # a default board must not arm on air
    shunted = levels(bypass=0, abd_out=1)             # shunt installed = LOW
    assert shunted.air_sensor_bypassed is True
    assert should_arm(shunted) is True


def test_abd_out_polarity_is_non_inverting_gen_juicer_sensors_648():
    assert levels(abd_out=1).abd_out_high is True
    assert levels(abd_out=0).abd_out_high is False


# test_battery_with_no_threshold_or_no_reading_is_not_ok moved to plan 2026-11-07 Task 5's
# tests/test_supervisor_battery.py (arm_inputs_from_levels now takes battery_ok, Task 2).


# ------------------------------------------------------- DIP preset (74HC165 x 2)
# cascade_read, the independent model of the cascade, lives in tests/supervisor_board.py,
# where the board model feeds the tick through it.

@pytest.mark.parametrize("steps", [200, 400, 600, 800])
def test_preset_from_serial_reads_every_legal_preset_in_the_boards_bit_order(steps):
    assert preset_from_serial(cascade_read(steps)) == steps


@pytest.mark.parametrize("steps", [50, 100, 150, 456, 16328, 0, 1000])
def test_preset_from_serial_reads_the_illegal_presets_and_they_refuse(steps):
    assert preset_from_serial(cascade_read(steps)) == steps
    assert should_arm(replace(GOOD, dip_preset_steps=preset_from_serial(cascade_read(steps)))) is False


def test_preset_from_serial_is_exact_for_all_65536_words():
    for word in range(1 << 16):
        assert preset_from_serial(cascade_read(word)) == word


def test_the_review_probe_values_would_have_failed_the_ten_bit_msb_first_read():
    """The superseded firmware read 10 bits MSB-first. Pin that the real order differs."""
    naive = 0
    for b in cascade_read(200)[:10]:
        naive = (naive << 1) | b
    assert naive != 200


def test_preset_from_serial_rejects_the_wrong_length_or_non_bits():
    with pytest.raises(ValueError):
        preset_from_serial([0] * 10)
    with pytest.raises(ValueError):
        preset_from_serial([0] * 15 + [2])


class FakePin:
    def __init__(self, on_write=None, on_read=None):
        self.v = 0
        self.on_write, self.on_read = on_write, on_read

    def value(self, v=None):
        if v is None:
            return self.on_read() if self.on_read else self.v
        self.v = v
        if self.on_write:
            self.on_write(v)
        return None


class DipBoard:
    """The 74HC165 pair behind the three preset pins, INCLUDING the single HCT04 inverter
    on PRESET_LOAD (gen_juicer_sensors.py _place_level_shifters()): MCU 1 is ~PL LOW (load)."""

    def __init__(self, word):
        self.word = word
        self.near = self.far = [0] * 8
        self.pl_net = 1       # MCU idles 0 -> inverter -> ~PL HIGH = shift mode
        self.clk = 0
        self.load_pin = FakePin(self._load)
        self.clk_pin = FakePin(self._clk)
        self.data_pin = FakePin(on_read=lambda: self.near[7])

    def _load(self, mcu):
        self.pl_net = 1 - mcu
        if self.pl_net == 0:
            self.near = [(self.word >> i) & 1 for i in range(8)]
            self.far = [(self.word >> (8 + i)) & 1 for i in range(8)]

    def _clk(self, mcu):
        if mcu == 1 and self.clk == 0 and self.pl_net == 1:
            self.near, self.far = [self.far[7]] + self.near[:7], [0] + self.far[:7]
        self.clk = mcu


@pytest.mark.parametrize("word", [200, 400, 600, 800, 150, 456, 16328, 0, 65535])
def test_read_preset_steps_through_the_inverted_load_and_the_cascade(word):
    b = DipBoard(word)
    assert read_preset_steps(b.data_pin, b.load_pin, b.clk_pin) == word


# --------------------------------------------------------------- frame round trip

def cfg(rev, air=False, flt=True, period=200.0):
    return JuicerConfig(rev, period, rev * 50.0, air, flt)


def decode_frame(config, decode_config=None, lead_baseline=True, policy_generation=0):
    """The frame from an armed-LOW baseline, then 1 s of whatever follows the terminator."""
    tr = frame_to_transitions(config_frame(config, policy_generation), start_ms=1000.0)
    if lead_baseline:
        tr = [Transition(0.0, 0)] + tr
    return decode(tr, decode_config or config, record_end_ms=tr[-1].t_ms + 1000.0), tr


def test_config_frame_round_trips_through_the_decoder():
    """Encoder and decoder live in one repository precisely so this test can exist.

    If they ever disagree, every recorded session's configuration is wrong and nothing
    else in the lab would notice: the sync box would faithfully record a frame that
    decodes to the wrong dose size, and the welfare numbers would be confidently wrong.
    """
    config = cfg(3, air=False, flt=True)
    events, tr = decode_frame(config)
    # The whole disarmed span: a fault (HIGH lead >= T_fault), then the announcement.
    assert events == [
        Fault(start_ms=1000.0, end_ms=events[0].end_ms),
        ConfigAnnouncement(t_ms=events[1].t_ms, revolutions_per_dose=3,
                           air_sensor_fitted=False, float_switch_fitted=True,
                           policy_generation=0),
    ]
    assert not [e for e in events if isinstance(e, Dose)]
    assert volume_ul(events, config) == 0.0


def decoded(rev, air, flt, gen, decode_config=None):
    """What the decoder reads from config_frame at this configuration and generation, from
    an armed-LOW baseline. The disarmed span is one Fault, then the announcement; nothing
    else, and no volume."""
    config = cfg(rev, air, flt)
    events, _ = decode_frame(config, decode_config, policy_generation=gen)
    assert [type(e) for e in events] == [Fault, ConfigAnnouncement], (rev, air, flt, gen, events)
    assert volume_ul(events, decode_config or config) == 0.0
    ann = events[1]
    return (ann.revolutions_per_dose, ann.air_sensor_fitted, ann.float_switch_fitted,
            ann.policy_generation)


def test_round_trip_holds_for_every_legal_configuration_and_generation():
    """1-4 revolutions x 4 capability combinations x generations 0-7. All 128, not a
    representative one (plan 2026-11-07 Task 7; it was the 16 configurations before)."""
    for rev, air, flt, gen in product((1, 2, 3, 4), (False, True), (False, True), range(8)):
        assert decoded(rev, air, flt, gen) == (rev, air, flt, gen)       # 128 frames


def test_config_frame_refuses_a_generation_outside_0_to_7():
    assert POLICY_GENERATION_MAX == 7
    for bad in (8, -1, 100):
        with pytest.raises(ValueError):
            config_frame(cfg(1), bad)
    for bad in (1.0, True, "3", None):
        with pytest.raises(ValueError):
            config_frame(cfg(1), bad)


def test_the_generation_field_carries_generation_plus_one_pulses():
    """R7: a zero-pulse field cannot exist on the line, so the field carries gen + 1."""
    for gen in range(8):
        frame = config_frame(cfg(1, air=False, flt=False), gen)
        lows = [i for i, (lvl, ms) in enumerate(frame) if lvl == 0 and ms == 20.0]
        # preamble 3, revolutions 1, flags + 1 = 1: the rest are the generation's
        pulses_after_flags = lows[5:]
        assert len(pulses_after_flags) == gen + 1


def test_the_tail_is_at_least_the_largest_legal_t_fault():
    """Option (A), adopted by plan 2026-11-07 Task 7. The tail is a HIGH the frame itself
    makes, from the last config pulse to the terminator. At 400 ms it had a dose's shape,
    and only the last pulse staying under CONFIG_PULSE_MAX_MS kept it from counting. At
    the largest legal T_fault or more it is a Fault on its own, under any decoder config."""
    assert CONFIG_FRAME_TAIL_MS >= DEC_MAX.t_fault_ms == 1400.0
    assert CONFIG_FRAME_TAIL_MS == CONFIG_LEAD_MS == 1450.0
    for rev, gen in product((1, 4), (0, 7)):
        frame = config_frame(cfg(rev), gen)
        assert frame[-2] == (1, CONFIG_FRAME_TAIL_MS) and frame[-1][0] == 0


def test_the_longest_frame_lasts_3930_ms():
    assert sum(d for _, d in config_frame(cfg(4, True, True), 7)) == 3930.0
    assert max(sum(d for _, d in config_frame(cfg(rev, air, flt), gen))
               for rev, air, flt, gen in product((1, 2, 3, 4), (False, True), (False, True),
                                                 range(8))) == 3930.0


# The decoder configurations the scenario checks use (DEC, DEC_MAX, OWN_1KHZ, defined below),
# each frame's own at both periods, and the largest legal T_fault.
def decoders_for(rev, air, flt):
    return [DEC, DEC_MAX, OWN_1KHZ, cfg(rev, air, flt), cfg(rev, air, flt, period=300.0)]


def test_no_frame_at_any_configuration_and_generation_decodes_as_a_dose():
    """The welfare check, exhaustive: all 128 frames under every decoder configuration the
    scenario checks use. The disarmed span is one Fault and the announcement is the truth;
    no Dose, no volume."""
    n = 0
    for rev, air, flt, gen in product((1, 2, 3, 4), (False, True), (False, True), range(8)):
        for dec in decoders_for(rev, air, flt):
            assert decoded(rev, air, flt, gen, dec) == (rev, air, flt, gen)
            n += 1
    assert n == 128 * 5


def test_the_frame_owns_its_lead_and_its_terminator():
    for rev in (1, 4):
        config = cfg(rev)
        frame = config_frame(config)
        assert frame[0][0] == 1 and frame[0][1] >= config.t_fault_ms
        assert frame[-1][0] == 0 and frame[-1][1] == CONFIG_TERMINATOR_MS
        assert CONFIG_TERMINATOR_MS > CONFIG_PULSE_MAX_MS
        tr = frame_to_transitions(frame, start_ms=500.0)
        assert [t.level for t in tr] == [lvl for lvl, _ in frame]   # nothing added or removed
        assert tr[0].t_ms == 500.0


@pytest.mark.parametrize("lead_ms", [100.0, 103.0, 200.0, 399.0, 1399.0])
def test_a_lead_shorter_than_t_fault_no_longer_forges_a_dose(lead_ms):
    """Why the lead must be >= T_fault: shorter, and the decoder read it as a delivery.

    Task 9e item 1 changed the 100 ms case this test was written around: a HIGH under
    min_dose_ms decodes as a ShortHigh. A lead from min_dose_ms (103 ms at 1 rev, 1 kHz) up
    to T_fault (400 ms) still forged a dose, which is why config_frame's lead is 1450 ms.
    CHANGED BY PLAN 2026-11-07 TASK 7 FIX ROUND 1: the decoder also refuses a frame whose
    preamble follows an observed HIGH shorter than any frame's lead (1400 ms or more). That
    shape is the rest of a frame cut by a widened pulse, and two or three late ticks made it
    announce a wrong configuration and forge a Dose. Such a frame is now
    AnnouncementUnreadable, its lead a Fault, and no lead forges anything. The supervisor's
    rule stands: the decoder's check is a second line, and the box's own frame must still
    lead with more than T_fault."""
    config = cfg(1)
    assert (config.min_dose_ms, config.t_fault_ms) == (103.0, 400.0)
    frame = [(1, lead_ms)] + config_frame(config)[1:]
    tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
    events = decode(tr, config, record_end_ms=tr[-1].t_ms + 1000.0)
    assert [type(e) for e in events] == [Fault, AnnouncementUnreadable], events
    assert events[0].start_ms == 1000.0
    assert volume_ul(events, config) == 0.0


OPTION_A_CONFIGS = [cfg(2), cfg(1, period=300.0), cfg(2, period=300.0), cfg(1),
                    cfg(4, period=300.0)]


@pytest.mark.parametrize("gen", [0, 7])
@pytest.mark.parametrize("last_pulse_ms", [35.0, 35.5, 50.0, 100.0])
@pytest.mark.parametrize("config", OPTION_A_CONFIGS,
                         ids=["2rev-1kHz", "1rev-300ms", "2rev-300ms", "1rev-1kHz", "4rev-300ms"])
def test_option_a_counts_nothing_however_long_the_last_pulse_is_recorded(config, last_pulse_ms,
                                                                         gen):
    """Option (A), adopted by plan 2026-11-07 Task 7 (it was
    test_config_pulses_must_be_recorded_at_35_ms_or_less). The frame's tail, from the last
    config pulse to the terminator, was 400 ms: a dose's shape. Only that pulse staying
    under CONFIG_PULSE_MAX_MS kept the frame anchored and the tail consumed. Recorded at
    35.5 ms it was not, and the tail decoded as a Dose: 100 uL at 2 rev and 1 kHz, and 50
    and 100 uL at 1 and 2 rev under a 300 ms snapshot. That was stated as a premise of the
    no-forge claim. The tail is now at least the largest legal T_fault, so whatever the last
    pulse is recorded as, the tail is a Fault on its own, and the frame is
    AnnouncementUnreadable (Jake's out-of-spec rule) or, at 35.0 ms, a frame with an
    out-of-spec pulse too. No width counts any volume."""
    frame = config_frame(config, gen)
    last = max(i for i, (level, ms) in enumerate(frame) if level == 0 and ms == 20.0)
    frame[last] = (0, last_pulse_ms)
    tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
    for dec in (config, DEC_MAX, DEC, OWN_1KHZ):
        events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 2000.0)
        assert volume_ul(events, dec) == 0.0, events
        assert not [e for e in events if isinstance(e, (Dose, ConfigAnnouncement))], events
        assert any(isinstance(e, AnnouncementUnreadable) for e in events), events


# Task 7 review 1, C-1 (Critical). The rest of a 3-revolution frame, [3, flags + 1,
# generation + 1] and the 1450 ms tail, has a three-field frame's shape. 96af61c refused it
# only after a HIGH of at most 102.5 ms, a gap inside a frame. After a longer HIGH it was a
# confident announcement: that consumed the frame's second half and left the field gap before
# it a lone HIGH from a LOW baseline, a Dose. d237942 read the same stretch of an old frame as
# two Faults. Every three-field frame with a generation-length tail is now unreadable.
REV3_TRUTHS = [(3, air, flt, gen) for air in (False, True) for flt in (False, True)
               for gen in range(8)]


def wrong_announcements(events, truth):
    return [a for a in events if isinstance(a, ConfigAnnouncement)
            and (a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
                 a.policy_generation) != truth]


def rev3_frame(truth, gap_ms, third_pulse_ms=20.0):
    """config_frame at a 3-revolution truth, its third preamble pulse lasting third_pulse_ms
    and the field gap after the preamble gap_ms. Segment 5 is the third preamble pulse and
    segment 6 that gap (lead, P, g, P, g, P, gap)."""
    rev, air, flt, gen = truth
    frame = config_frame(cfg(rev, air, flt), gen)
    assert frame[5] == (0, 20.0) and frame[6] == (1, 100.0)
    frame[5], frame[6] = (0, third_pulse_ms), (1, gap_ms)
    return frame


@pytest.mark.parametrize("gap_ms", [102.6, 103.0, 150.0, 400.0])
def test_a_record_from_inside_the_third_preamble_pulse_never_announces_the_rest(gap_ms):
    """Review 1's case A. The record starts inside the third preamble pulse (every 0.5 ms of
    it), and the field gap after it lasts gap_ms. 96af61c announced (flags + 1, generation,
    None) in 32 of 32 configurations, e.g. (3, False, False, 0) as (1, False, False, None)."""
    n = 0
    for truth in REV3_TRUTHS:
        full = ([Transition(0.0, 0)]
                + frame_to_transitions(rev3_frame(truth, gap_ms), start_ms=1000.0))
        p3_start, p3_end = full[6].t_ms, full[7].t_ms
        assert (full[6].level, p3_end - p3_start) == (0, 20.0)
        t = p3_start + 0.5
        while t < p3_end:
            tr = [Transition(t, 0)] + full[7:]
            for dec in decoders_for(*truth[:3]):
                events = decode(tr, dec, record_end_ms=full[-1].t_ms + 1000.0)
                assert not wrong_announcements(events, truth), (truth, t, events)
                assert volume_ul(events, dec) == 0.0, (truth, t, events)
                n += 1
            t += 0.5
    assert n == 32 * 39 * 5


@pytest.mark.parametrize("gap_ms", [103.0, 115.0, 150.0])
def test_a_record_from_inside_a_long_field_gap_never_announces_the_rest(gap_ms):
    """Review 1's case A2: the record starts inside that field gap, with more than 102.5 ms
    of it left to see, at every 0.5 ms that leaves that much."""
    for truth in REV3_TRUTHS:
        full = ([Transition(0.0, 0)]
                + frame_to_transitions(rev3_frame(truth, gap_ms), start_ms=1000.0))
        g_start, g_end = full[7].t_ms, full[8].t_ms
        t = g_start + 0.5
        while g_end - t > 102.5:
            tr = [Transition(t, 1)] + full[8:]
            for dec in decoders_for(*truth[:3]):
                events = decode(tr, dec, record_end_ms=full[-1].t_ms + 1000.0)
                assert not wrong_announcements(events, truth), (truth, t, events)
                assert volume_ul(events, dec) == 0.0, (truth, t, events)
            t += 0.5


@pytest.mark.parametrize("gap_ms", [103.0, 200.0, 600.0])
@pytest.mark.parametrize("third_pulse_ms", [36.0, 40.0, 60.0])
def test_a_wide_third_preamble_pulse_and_a_long_gap_count_nothing(third_pulse_ms, gap_ms):
    """Review 1's case B, a full record. The third preamble pulse, wider than
    CONFIG_PULSE_MAX_MS, ended the scan; the rest decoded as a three-field announcement, and
    the field gap between them was a Dose: 50 uL under both 1-revolution decoders in 32 of 32
    frames at 103 ms, and 150 uL under the box's own 3-revolution snapshot at 600 ms."""
    for truth in REV3_TRUTHS:
        tr = ([Transition(0.0, 0)]
              + frame_to_transitions(rev3_frame(truth, gap_ms, third_pulse_ms), 1000.0))
        for dec in decoders_for(*truth[:3]):
            events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
            assert volume_ul(events, dec) == 0.0, (truth, dec, events)
            assert not [e for e in events if isinstance(e, Dose)], (truth, dec, events)
            assert not wrong_announcements(events, truth), (truth, dec, events)
            assert any(isinstance(e, AnnouncementUnreadable) for e in events), events


# Task 7 review 1, I-2. A generation-0 frame has one generation pulse. Recorded wider than
# CONFIG_PULSE_MAX_MS, it ends the scan; with the field gap before it over 102.5 ms, that gap
# closed [3, revolutions, flags + 1] as a three-field frame's tail, and 96af61c announced the
# right revolutions and flags with generation None ("made before Task 7"). A three-field
# frame's tail must now last at least CONFIG_OLD_TAIL_MIN_MS, 300 ms; the box before Task 7
# emitted 400 ms. Review 1 proposed 200 ms, but since re-anchoring one late tick of up to
# Task 13's 103 ms makes a field gap 203 ms.
@pytest.mark.parametrize("gap_ms", [102.6, 103.0, 110.0, 150.0, 199.5, 200.0, 203.0, 299.5])
@pytest.mark.parametrize("last_pulse_ms", [36.0, 40.0, 60.0, 97.0, 150.0])
def test_a_generation_0_frame_never_announces_no_generation(last_pulse_ms, gap_ms):
    for rev, air, flt in product((1, 2, 3, 4), (False, True), (False, True)):
        frame = config_frame(cfg(rev, air, flt), 0)
        last = max(i for i, (level, ms) in enumerate(frame) if level == 0 and ms == 20.0)
        assert frame[last - 1] == (1, 100.0)          # the field gap before the generation
        frame[last - 1], frame[last] = (1, gap_ms), (0, last_pulse_ms)
        tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
        for dec in decoders_for(rev, air, flt):
            events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
            assert not wrong_announcements(events, (rev, air, flt, 0)), (rev, dec, events)
            assert any(isinstance(e, AnnouncementUnreadable) for e in events), events
            assert volume_ul(events, dec) == 0.0, events


# Task 7 fix round 1's own hunt (task-7-report.md): every segment of every frame widened, in
# pairs and threes. Since re-anchoring a late tick widens the segment it ends by up to the
# longest gap between ticks (Task 13: 103 ms) and shifts nothing after it. A config pulse
# widened past CONFIG_STRETCHED_PULSE_MAX_MS ends the scan, and the rest of the frame was read
# afresh: an intra-field gap widened to a field gap's width split a field, the rest had four
# fields, and it announced a wrong configuration, e.g. (3, False, False, 1) as (1, False,
# False, 0). With the field gap before that rest widened past min_dose_ms as well, that gap
# was a lone HIGH from a LOW baseline: a 50 uL Dose under a 1-revolution decoder. The decoder
# now refuses a frame whose preamble follows an observed HIGH shorter than any lead.
@pytest.mark.parametrize("third_pulse_ms", [36.0, 98.0, 123.0])
@pytest.mark.parametrize("gap_ms", [100.0, 103.0, 203.0])
@pytest.mark.parametrize("intra_ms", [97.5, 100.0, 102.5])
def test_three_late_ticks_in_one_frame_forge_nothing_and_announce_nothing_wrong(
        third_pulse_ms, gap_ms, intra_ms):
    for rev, air, flt, gen in product((3,), (False, True), (False, True), range(1, 8)):
        frame = config_frame(cfg(rev, air, flt), gen)
        last_field = [i for i, (level, ms) in enumerate(frame) if level == 0 and ms == 20.0]
        intra = last_field[-1] - 1                       # the generation field's last gap
        assert frame[intra] == (1, 20.0) and frame[5] == (0, 20.0) and frame[6] == (1, 100.0)
        frame[5], frame[6], frame[intra] = (0, third_pulse_ms), (1, gap_ms), (1, intra_ms)
        tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
        for dec in decoders_for(rev, air, flt):
            events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
            assert volume_ul(events, dec) == 0.0, (gen, dec, events)
            assert not [e for e in events if isinstance(e, Dose)], events
            assert not wrong_announcements(events, (rev, air, flt, gen)), events


@pytest.mark.parametrize("config, t_ms", [
    pytest.param(cfg(1), t, id=f"1rev-1kHz-t{t:g}") for t in (103.0, 250.0, 399.0)
] + [
    pytest.param(cfg(4), t, id=f"4rev-1kHz-t{t:g}") for t in (703.0, 850.0, 999.0)
] + [
    pytest.param(cfg(3, period=300.0), t, id=f"3rev-300ms-t{t:g}")
    for t in (754.5, 900.0, 1099.0)
])
def test_a_correct_frame_recorded_from_inside_its_lead_counts_nothing(config, t_ms):
    """Task 9e item 1 review 1, I-1. The supervisor is behaving and the box is disarmed.
    config_frame's lead is longer than any T_fault, but it protects a record only if the
    record saw the lead begin. Here the recording starts t_ms before the first config
    pulse, inside the lead. So the record opens on a HIGH whose rising edge it never saw,
    and that HIGH ends at the first pulse. Before this, a HIGH like that was the I5 Dose
    with onset_ms None and counted: 50, 200 and 150 uL in these three configurations,
    for every t from min_dose_ms up to T_fault (review 1's measurement). It must count
    nothing. Named by string so this module imports on the decoder before the fix."""
    tr = frame_to_transitions(config_frame(config), start_ms=1000.0)
    first_pulse = tr[1].t_ms                    # tr[0] is the lead's own rising edge
    tr = [Transition(first_pulse - t_ms, 1)] + tr[1:]
    events = decode(tr, config, record_end_ms=tr[-1].t_ms + 1000.0)
    assert volume_ul(events, config) == 0.0, events
    assert not [e for e in events if isinstance(e, Dose)], events
    assert [type(e).__name__ for e in events] == ["PartialAtRecordStart",
                                                  "ConfigAnnouncement"], events


@pytest.mark.parametrize("config, start_after_lead_ms", [
    pytest.param(cfg(2, air=False, flt=False), 1660.0, id="2rev-1kHz-in-rev-field"),
    pytest.param(cfg(3, air=False, flt=False), 1500.0, id="3rev-1kHz-in-preamble"),
    pytest.param(cfg(4, air=False, flt=False), 1460.0, id="4rev-1kHz-in-preamble"),
])
def test_a_correct_frame_recorded_from_inside_its_pulses_counts_nothing(
        config, start_after_lead_ms):
    """The sibling of the case above, which the PartialAtRecordStart rule does not reach.
    The record starts during a config pulse, a LOW. The first HIGH therefore has an
    observed rising edge, the end of that pulse. But the frame's preamble is cut, so
    _config_frames never anchors it. Its remaining short LOWs are bridged as noise (Task
    3's C2) into one HIGH that runs to the terminator, from min_dose_ms up to T_fault, and
    it counts. A scratch sweep of every 0.5 ms start offset over the 16 configurations
    found 100-200 uL at N = 2-4 at 1 kHz, and 50-200 uL at N = 1-4 under a 300 ms
    snapshot. Volume is asserted first.

    A strict xfail at fix round 1, open for a ruling. Fix round 2 (ruling R-L34) made it
    a BridgedHigh: a run the decoder had to bridge across a short LOW is never a Dose.
    CHANGED BY FIX ROUND 3 (ruling R-L36): it is now a HighBeforeBaseline, because the
    record-start rule comes first in the precedence. The run starts before the record's
    first LOW longer than 35 ms, so the record cannot say what it was. bridged_lows still
    records that it was bridged. Not counted either way.
    CHANGED BY PLAN 2026-11-07 TASK 7 (option A): it is now a Fault. The bridged run ends
    at the terminator, so it holds the frame's tail, which is now at least the largest
    legal T_fault on its own. Still not counted."""
    full = frame_to_transitions(config_frame(config), start_ms=1000.0)
    t0 = full[0].t_ms + start_after_lead_ms
    level = [x.level for x in full if x.t_ms <= t0][-1]
    assert level == 0, "the case needs the record to start inside a config pulse"
    tr = [Transition(t0, level)] + [x for x in full if x.t_ms > t0]
    events = decode(tr, config, record_end_ms=full[-1].t_ms + 1000.0)
    assert volume_ul(events, config) == 0.0, events
    assert not [e for e in events if isinstance(e, Dose)], events
    assert [type(e).__name__ for e in events] == ["Fault"], events
    assert events[0].end_ms == full[-1].t_ms        # the terminator: the run held the tail


@functools.cache
def start_offset_sweep(period, gen):
    """A correct frame from a behaving supervisor at generation `gen`, after an armed-LOW
    baseline, recorded from every 0.5 ms start offset: from 100 ms before the lead's rise to
    100 ms after the terminator, for all 16 legal configurations. Returns (every offset that
    counts volume, every offset that announces a configuration other than the truth), each
    as (config, offset after the lead's rise, events, the frame's transitions)."""
    forged, wrong = [], []
    for rev in (1, 2, 3, 4):
        for air in (False, True):
            for flt in (False, True):
                config = cfg(rev, air=air, flt=flt, period=period)
                truth = (rev, air, flt, gen)
                full = ([Transition(0.0, 0)]
                        + frame_to_transitions(config_frame(config, gen), start_ms=1000.0))
                end = full[-1].t_ms + 1000.0
                t = full[1].t_ms - 100.0
                while t <= full[-1].t_ms + 100.0:
                    level = [x.level for x in full if x.t_ms <= t][-1]
                    tr = [Transition(t, level)] + [x for x in full if x.t_ms > t]
                    events = decode(tr, config, record_end_ms=end)
                    if volume_ul(events, config):
                        forged.append((config, t - full[1].t_ms, events, full))
                    if [a for a in events if isinstance(a, ConfigAnnouncement)
                            and (a.revolutions_per_dose, a.air_sensor_fitted,
                                 a.float_switch_fitted, a.policy_generation) != truth]:
                        wrong.append((config, t - full[1].t_ms, events, full))
                    t += 0.5
    return forged, wrong


def forged_start_offsets(period, gen=0):
    return start_offset_sweep(period, gen)[0]


@pytest.mark.parametrize("gen", range(8))
@pytest.mark.parametrize("period", [200.0, 300.0], ids=["1kHz", "300ms-snapshot"])
def test_a_correct_frame_recorded_from_any_instant_counts_nothing_at_every_generation(period,
                                                                                      gen):
    """Fix round 2's sweep (ruling R-L34), committed as asked: no start offset may count
    any volume. Not inside the lead (a PartialAtRecordStart, fix round 1), not inside a
    pulse (fix round 2's BridgedHigh, then fix round 3's HighBeforeBaseline, and since
    plan 2026-11-07 Task 7 a Fault through the tail), not inside the last pulse, which sees
    the frame's tail (a HighBeforeBaseline at fix round 3, a Fault since Task 7's option A),
    not anywhere else. At fix round 1 this counted at 1480 offsets at 1 kHz and 2520 under a
    300 ms snapshot. After R-L34 it was a strict xfail at 160 and 320, all of them the
    frame-tail case. It was 0 and 0 from fix round 3, and stays 0 at every generation (the
    plan asks for 0 and 7; all eight cost a few seconds)."""
    forged = forged_start_offsets(period, gen)
    assert not forged, (
        f"{len(forged)} start offsets count volume from a correct frame, e.g. "
        f"(revolutions, ms after the lead's rise, uL) = "
        f"{[(c.revolutions_per_dose, o, volume_ul(e, c)) for c, o, e, _ in forged[:4]]}")


@pytest.mark.parametrize("gen", range(8))
@pytest.mark.parametrize("period", [200.0, 300.0], ids=["1kHz", "300ms-snapshot"])
def test_a_correct_frame_recorded_from_any_instant_never_announces_a_wrong_configuration(
        period, gen):
    """Task 7. The fourth field gives a record that starts inside the preamble's field gap,
    when revolutions is 3, a remainder [3, flags + 1, generation + 1] that has a three-field
    frame's shape. The decoder takes a preamble only after a HIGH longer than any gap inside
    a frame (the lead), so the remainder is AnnouncementUnreadable, never an announcement."""
    wrong = start_offset_sweep(period, gen)[1]
    assert not wrong, (
        f"{len(wrong)} start offsets announce a wrong configuration, e.g. "
        f"(revolutions, ms after the lead's rise) = "
        f"{[(c.revolutions_per_dose, o) for c, o, _, _ in wrong[:4]]}")


@pytest.mark.parametrize("gen", range(8))
@pytest.mark.parametrize("period", [200.0, 300.0], ids=["1kHz", "300ms-snapshot"])
def test_a_correct_frame_cut_by_the_record_end_at_any_instant_counts_nothing(period, gen):
    """The truncated frame: the record ends at every 0.5 ms from the lead's rise to 100 ms
    past the terminator, for all 16 configurations. No volume, and no announcement but the
    truth (with no terminator observed there is none at all)."""
    bad = []
    for rev, air, flt in product((1, 2, 3, 4), (False, True), (False, True)):
        config = cfg(rev, air=air, flt=flt, period=period)
        full = ([Transition(0.0, 0)]
                + frame_to_transitions(config_frame(config, gen), start_ms=1000.0))
        t = full[1].t_ms + 0.5
        while t <= full[-1].t_ms + 100.0:
            tr = [x for x in full if x.t_ms < t]
            events = decode(tr, config, record_end_ms=t)
            if volume_ul(events, config) or [
                    a for a in events if isinstance(a, ConfigAnnouncement)
                    and (a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
                         a.policy_generation) != (rev, air, flt, gen)]:
                bad.append((rev, air, flt, t - full[1].t_ms, events))
            t += 0.5
    assert not bad, bad[:3]


@pytest.mark.parametrize("gen", range(8))
def test_a_glitch_anywhere_in_a_correct_frame_counts_nothing_and_never_misannounces(gen):
    """The bridged frame: a 3 ms LOW glitch at a quarter, half and three quarters of every
    HIGH in the frame (the lead, every gap, the tail), at every configuration, under every
    decoder configuration the scenario checks use. A glitch in a field is an out-of-spec
    pulse, and one in a gap leaves out-of-spec gaps around it."""
    bad, n = [], 0
    for rev, air, flt in product((1, 2, 3, 4), (False, True), (False, True)):
        config = cfg(rev, air=air, flt=flt)
        frame = config_frame(config, gen)
        for k, (level, ms) in enumerate(frame):
            if level != 1:
                continue
            for frac in (0.25, 0.5, 0.75):
                a = ms * frac
                glitched = frame[:k] + [(1, a), (0, 3.0), (1, ms - a - 3.0)] + frame[k + 1:]
                tr = [Transition(0.0, 0)] + frame_to_transitions(glitched, 1000.0)
                for dec in decoders_for(rev, air, flt):
                    events = decode(tr, dec, record_end_ms=tr[-1].t_ms + 1000.0)
                    n += 1
                    if volume_ul(events, dec) or [e for e in events if isinstance(e, Dose)] or [
                            a_ for a_ in events if isinstance(a_, ConfigAnnouncement)
                            and (a_.revolutions_per_dose, a_.air_sensor_fitted,
                                 a_.float_switch_fitted, a_.policy_generation)
                            != (rev, air, flt, gen)]:
                        bad.append((rev, air, flt, k, frac, dec, events))
    assert n > 0 and not bad, bad[:3]


@pytest.mark.parametrize("config", [cfg(2), cfg(1, period=300.0)],
                         ids=["2rev-1kHz", "1rev-300ms-snapshot"])
def test_a_record_that_starts_in_the_last_config_pulse_sees_the_tail_before_the_baseline(
        config):
    """The case fix round 3 (ruling R-L36) closed, which replaced the fix-round-2 pin of
    its exact extent. A record started inside the frame's last config pulse opens on a
    LOW of 20 ms or less. The tail after it is one continuous HIGH with an observed rise,
    ending at the terminator, the record's first LOW longer than 35 ms. At fix round 2 this
    was a 100 and a 50 uL Dose; at fix round 3 a HighBeforeBaseline, refused because it
    came before the armed baseline was visible.
    CHANGED BY PLAN 2026-11-07 TASK 7 (option A): the tail is now at least the largest legal
    T_fault, so it is a Fault on its own, ending at the terminator, whatever the record-start
    rule says."""
    full = frame_to_transitions(config_frame(config), start_ms=1000.0)
    last_pulse_start, tail_start, terminator = full[-3].t_ms, full[-2].t_ms, full[-1].t_ms
    assert terminator - tail_start == CONFIG_FRAME_TAIL_MS
    assert CONFIG_FRAME_TAIL_MS >= config.t_fault_ms
    tr = [Transition(last_pulse_start + 5.0, 0)] + full[-2:]
    events = decode(tr, config, record_end_ms=terminator + 1000.0)
    assert events == [Fault(start_ms=tail_start, end_ms=terminator)]
    assert volume_ul(events, config) == 0.0


# ----------------------------------------------------- the CFG_PULSE inverter (C-3)

def inverter(mcu_level):          # one HCT04 stage, gen_juicer_sensors.py _place_level_shifters()
    return 1 - mcu_level


def test_cfg_pulse_is_inverted_by_the_board_and_the_conversion_says_so():
    assert CFG_PULSE_INVERTED is True
    assert cfg_pulse_mcu_level(1) == 0 and cfg_pulse_mcu_level(0) == 1
    assert arm_sw_mcu_level(True) == 1 and arm_sw_mcu_level(False) == 0   # double inversion


def test_the_emitted_frame_through_the_inverter_decodes_and_the_unconverted_one_does_not():
    config = cfg(2, air=True, flt=True)
    frame = config_frame(config)
    on_the_net = [(inverter(cfg_pulse_mcu_level(lvl)), d) for lvl, d in frame]
    assert on_the_net == frame
    tr = [Transition(0.0, 0)] + frame_to_transitions(on_the_net, 1000.0)
    events = decode(tr, config, record_end_ms=tr[-1].t_ms + 1000.0)
    assert [type(e) for e in events] == [Fault, ConfigAnnouncement]
    assert volume_ul(events, config) == 0.0

    wrong = [(inverter(lvl), d) for lvl, d in frame]        # firmware driving net levels raw
    tr = [Transition(0.0, 1)] + frame_to_transitions(wrong, 1000.0)
    forged = decode(tr, config, record_end_ms=tr[-1].t_ms + 1000.0)
    # The announcement is lost: what the conversion is for, and the reason it stays.
    assert not [e for e in forged if isinstance(e, ConfigAnnouncement)]
    # The failure mode was a disarmed box that "delivers": each inverted config field is
    # one 60-140 ms HIGH, and review 1 decoded 150 uL from two frames. Since Task 9e item
    # 1 none of them counts. The preamble and revolutions fields were ShortHighs, shorter
    # than any certified dose (303 ms at 2 rev, 1 kHz); since fix round 2 (R-L34) they are
    # BridgedHighs, because each is a run bridged across the field's own inverted 20 ms
    # gaps, and bridging is checked before width. Both are left in the record as
    # evidence of the wiring fault. The flags field is a Fault, because its three
    # inverted gaps read as a preamble.
    assert volume_ul(forged, config) == 0.0
    assert not [e for e in forged if isinstance(e, Dose)]
    assert [type(e) for e in forged].count(BridgedHigh) == 2


# ------------------------------------------------------------- announced config

def test_announced_config_comes_from_the_dip_and_the_bypass():
    a = announced_config(replace(GOOD, dip_preset_steps=600), 200.0, 150.0)
    assert a.revolutions_per_dose == 3 and a.air_sensor_fitted is True
    b = announced_config(replace(GOOD, abd_out_high=True, air_sensor_bypassed=True), 200.0, 50.0)
    assert b.air_sensor_fitted is False        # spec 6.4: the link clears the capability flag
    with pytest.raises(ValueError):
        announced_config(replace(GOOD, dip_preset_steps=150), 200.0, 50.0)


# ------------------------------------------------------- loop_step (pure, edge-triggered)

STEP = dict(revolution_period_ms=200.0, ul_per_dose=50.0)


def kinds(actions):
    return [a[0] for a in actions]


def settle(state, inputs):
    """Run the two passes of a rising edge on unchanged inputs: emit, then decide."""
    state, a1 = loop_step(state, inputs, **STEP)
    state, a2 = loop_step(state, inputs, **STEP)
    return state, a1, a2


def test_rising_edge_emits_one_pass_and_arms_the_next_never_the_same():
    s1, a1 = loop_step(LoopState(), GOOD, **STEP)
    assert kinds(a1) == ["emit"] and s1.pending_arm and not s1.armed   # no ARM, no cfg_idle yet
    s2, a2 = loop_step(s1, GOOD, **STEP)
    assert a2 == [("arm", True), ("cfg_idle",)] and s2.armed and not s2.pending_arm
    s3, a3 = loop_step(s2, GOOD, **STEP)
    assert a3 == [] and s3 == s2


def test_arm_is_refused_if_the_inputs_went_bad_during_the_frame():
    s1, _ = loop_step(LoopState(), GOOD, **STEP)
    for bad in (replace(GOOD, abd_out_high=True), replace(GOOD, reservoir_above_float=False),
                replace(GOOD, battery_ok=False), replace(GOOD, dip_preset_steps=150)):
        s2, acts = loop_step(s1, bad, **STEP)
        assert acts == [("cfg_idle",)] and not s2.armed and not s2.pending_arm


def test_arm_is_refused_if_the_config_changed_during_the_frame():
    s1, _ = loop_step(LoopState(), GOOD, **STEP)
    s2, acts = loop_step(s1, replace(GOOD, dip_preset_steps=400), **STEP)
    assert acts == [("cfg_idle",)] and not s2.armed


def test_disarm_withdraws_arm_and_rearming_announces_again():
    s, _, _ = settle(LoopState(), GOOD)
    s, acts = loop_step(s, replace(GOOD, reservoir_above_float=False), **STEP)
    assert acts == [("arm", False)]
    s, acts = loop_step(s, GOOD, **STEP)
    assert kinds(acts) == ["emit"]


def test_nothing_is_announced_while_disarmed_from_power_up():
    s, acts = loop_step(LoopState(), replace(GOOD, abd_out_high=True), **STEP)
    assert acts == [] and s.armed is False


def test_a_config_change_while_disarmed_is_announced_once():
    s, _, _ = settle(LoopState(), GOOD)
    low = replace(GOOD, reservoir_above_float=False)
    s, _ = loop_step(s, low, **STEP)
    s, acts = loop_step(s, replace(low, dip_preset_steps=600), **STEP)
    assert kinds(acts) == ["emit", "cfg_idle"]
    s, acts = loop_step(s, replace(low, dip_preset_steps=600), **STEP)
    assert acts == []


def test_an_illegal_preset_while_disarmed_announces_nothing():
    s, _, _ = settle(LoopState(), GOOD)
    s, acts = loop_step(s, replace(GOOD, dip_preset_steps=150), **STEP)
    assert acts == [("arm", False)]


def test_a_config_change_while_armed_withdraws_arm_then_reannounces():
    s, _, _ = settle(LoopState(), GOOD)
    changed = replace(GOOD, dip_preset_steps=400)
    s, acts = loop_step(s, changed, **STEP)
    assert acts == [("arm", False)]
    s, acts = loop_step(s, changed, **STEP)
    assert kinds(acts) == ["emit"]
    s, acts = loop_step(s, changed, **STEP)
    assert acts == [("arm", True), ("cfg_idle",)]


# ------------------------------------- the supervisor tick, on the board model, into decode()
# Each scenario is a named function in tests/supervisor_board.py's SCENARIOS: the board
# model (the DIP cascade, the CFG_PULSE inverter, a non-inverting ARM_SW, and the witness mux
# WITNESS = (ARM_SW AND gate) ? DOSE_PULSE : CFG_PULSE, with DOSE_PULSE idling LOW) ticking
# supervisor_tick every 1 ms. Until plan 2026-11-07 Task 1 these ran firmware/main.py's 50 ms
# loop through a Rig; each keeps its name and its assertions.

DEC = JuicerConfig(1, 300.0, 50.0, True, True)


def kinds_of(events):
    return [type(e).__name__ for e in events]


def test_power_up_into_a_good_state_announces_before_it_arms():
    board = SCENARIOS["power_up_into_a_good_state"]()
    ev = board.events(DEC)
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 2
    for a in (ev[1], ev[3]):
        assert a == ConfigAnnouncement(a.t_ms, 1, True, True, policy_generation=0)
    assert volume_ul(ev, DEC) == 0.0
    assert board.arm_net == 1


def test_disarm_then_rearm_announces_again():
    board = SCENARIOS["disarm_then_rearm"]()             # reservoir drops, recovers
    ev = board.events(DEC)
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert volume_ul(ev, DEC) == 0.0
    assert board.arm_net == 1


def test_a_change_while_disarmed_and_the_rearm_are_both_announced():
    board = SCENARIOS["a_change_while_disarmed_then_the_rearm"]()
    ev = board.events(DEC_MAX)
    # ORDER: power-up announce(1); then, while disarmed, the change announced (3); then the
    # re-arm announces (3) again -- each after its own disarmed Fault span, nothing else.
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 4
    assert [e.revolutions_per_dose for e in ev if isinstance(e, ConfigAnnouncement)] == [1, 1, 3, 3]
    assert volume_ul(ev, DEC_MAX) == 0.0


def test_the_announcement_reflects_the_bypass_link_and_the_dip():
    board = SCENARIOS["bypass_link_and_dip_announced"]()  # shunt fitted, 3 revolutions, air
    ev = board.events(DEC)
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    assert len(anns) == 2
    assert {(a.revolutions_per_dose, a.air_sensor_fitted) for a in anns} == {(3, False)}


def test_a_default_board_with_air_never_arms_and_never_forges_a_dose():
    board = SCENARIOS["default_board_with_air"]()         # air, no shunt
    assert board.arm_net == 0
    assert board.tr == [Transition(0.0, 1)]
    ev = board.events(DEC)
    assert kinds_of(ev) == ["Fault"] and volume_ul(ev, DEC) == 0.0


@pytest.mark.parametrize("name", [
    "battery_not_ok",                                  # 6.0 V rested from power-up
    "battery_between_the_thresholds_from_power_up",    # 6.85 V: never reaches 6.90 V (F-R17)
    "vrefint_reads_zero",                              # no reading at all
])
def test_a_board_with_no_rested_battery_reading_never_arms(name):
    """Plan 2026-11-07 Task 5 moved this onto the ADC-based board model. Until a full rested
    window reads at least 6.90 V (6.75 V before ruling F-R17), the battery is not OK, so the box never announces and never
    asserts ARM_SW: the line stays at its disarmed HIGH, a Fault."""
    board = SCENARIOS[name]()
    assert board.t >= 5000
    assert board.arm_net == 0 and board.arm_writes == []
    assert board.state.battery.ok is False
    assert board.tr == [Transition(0.0, 1)]
    assert kinds_of(board.events(DEC)) == ["Fault"]


# ------------------------------------------------ fix round 2: N-1, N-3, N-4, N-6

# The decoder applies ONE T_fault to a record. The largest a legal setting can have:
DEC_MAX = JuicerConfig(MAX_REVOLUTIONS, 300.0, 200.0, True, True)


def test_the_lead_exceeds_the_largest_legal_t_fault_whatever_the_box_announces():
    assert DEC_MAX.t_fault_ms == 1400.0
    for rev in (1, 2, 3, 4):
        assert config_frame(cfg(rev))[0] == (1, CONFIG_LEAD_MS)
        assert CONFIG_LEAD_MS > DEC_MAX.t_fault_ms


def test_a_revolution_reduction_while_armed_forges_no_dose_under_the_old_snapshot():
    """4 -> 1 while armed, decoded with the 4-revolution config a reader may hold (N-1)."""
    board = SCENARIOS["revolution_reduction_while_armed"]()
    ev = board.events(DEC_MAX)
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert [a.revolutions_per_dose for a in anns] == [4, 4, 1]
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3


def test_a_reduction_while_disarmed_then_a_prompt_rearm_forges_no_dose():
    board = SCENARIOS["reduction_while_disarmed_then_a_prompt_rearm"]()   # shortest disarm
    ev = board.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    assert anns[0].revolutions_per_dose == 4 and anns[-1].revolutions_per_dose == 1


def test_air_appearing_during_the_frame_means_arm_never_rises():
    """N-3: the frame lasts seconds; the inputs it was decided on are stale by its end."""
    board = SCENARIOS["air_appearing_during_the_frame"]()   # mid-frame, 2000.5 ms into it
    assert board.t > 3000.0
    assert 1 not in [level for _, level in board.arm_writes]
    ev = board.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the air appears in the arming frame, now
    # the first frame's replay, so the first frame's announcement precedes it.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement", "Fault"]


# N-4 (an exception mid-terminator must not leave the line reading "armed, healthy, idle")
# was a test of main.py's `finally`, which the C firmware does not have. Its property now
# rests on the board's pulls (pinned by plan 2026-11-07 Task 8's netlist test),
# test_supervisor_tick.py's test_a_reset_mid_terminator_leaves_the_line_at_disarmed_idle_and_
# reannounces, and the IWDG bench row (Task 13).


def test_a_gate_held_closed_longer_than_t_fault_reads_as_a_fault_not_a_dose():
    """Until plan 2026-11-07 Task 2 this was N-2's long form: the box announced at power-up,
    asserted ARM_SW into the closed gate at frame_ms(), and the mux showed a HIGH until the gate
    opened at 9000 ms (6590 ms). Since Task 2 nothing happens while the gate is closed: the tick
    at 9000 ms reads it open and announces, and ARM_SW rises at that frame's end."""
    board = SCENARIOS["gate_held_closed_longer_than_t_fault"]()   # the gate opens at 9000 ms
    ev = board.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    # nothing on the line or on ARM_SW until the gate opens, then one lead, one frame, one arm
    assert [x for x in board.tr if x.t_ms < 9000 + CONFIG_LEAD_MS] == [Transition(0, 1)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 2
    assert board.arm_writes == [(9000 + 2 * frame_ms(), 1)]


# -------------------------------- N-2 and Task 9e item 1: the decoder's minimum dose width

# The configuration this box announces (1 revolution), at the board's own 1 kHz step
# clock (gen_juicer_sequencer.py:397-404). DEC and DEC_MAX use spec 5.1's 300 ms fallback.
OWN_1KHZ = JuicerConfig(1, 200.0, 50.0, True, True)


# N-2's shape since plan 2026-11-07 Task 2 is tests/supervisor_board.py's
# gate_closing_just_after_arm(closed_ms): the race. ARM_SW is asserted on a tick, and the gate
# closes 0.5 ms later, before any tick can read it; it opens again closed_ms after it closed.
# The next tick reads it closed and withdraws ARM_SW, so the HIGH the mux shows runs on into
# the re-announcement's lead: a Fault, then a ConfigAnnouncement.
#
# Until Task 2 the shape was gate_rising_after_arm(delay_ms): ARM_SW asserted into a gate held
# closed since power-up, which rose delay_ms after the arm write, leaving a HIGH of exactly
# delay_ms. (The Rig's version measured the delay from one 50 ms pass after the write, so its
# delays were 150 and 0 for 200 and 50 ms HIGHs.) That shape cannot occur any more: the
# firmware never announces or writes ARM_SW into a gate it reads closed.


def test_n2_race_closed_200_ms_under_a_four_revolution_snapshot_faults_and_reannounces():
    """N-2's case, until Task 9e item 1 a strict xfail named
    test_a_gate_rising_soon_after_arm_forges_no_dose. Renamed at fix round 1 (review 1
    M-2), because that name said N-2 was closed, and it was not. Then named
    test_n2_gate_high_under_a_four_revolution_snapshot_is_a_short_high, and renamed again at
    Task 2's fix round 1 (review 1 M-2), because since Task 2 there is no ShortHigh.

    Until plan 2026-11-07 Task 2 it decoded a 200 ms HIGH under DEC_MAX as a ShortHigh: shorter
    than DEC_MAX's 703 ms minimum dose width (1054.5 ms before fix round 1's period cap). It
    passed only because the snapshot was a 4-revolution config applied to a box that announced
    1; at the box's own configuration the same HIGH forged a dose.

    Since Task 2 it runs the race with the gate closed for 200 ms; there is no ShortHigh any
    more. The HIGH from the closure runs on into the re-announcement's lead, so it is a Fault,
    then the box announces again."""
    board = SCENARIOS["gate_closing_just_after_arm_for_200_ms"]()
    ev = board.events(DEC_MAX)
    assert volume_ul(ev, DEC_MAX) == 0.0
    assert not [e for e in ev if isinstance(e, Dose)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert "ShortHigh" not in kinds_of(ev)
    assert [ev[i].revolutions_per_dose for i in (1, 3, 5)] == [1, 1, 1]


@pytest.mark.parametrize("decode_config", [DEC_MAX, DEC, OWN_1KHZ],
                         ids=["DEC_MAX", "DEC", "own-1kHz"])
def test_a_gate_rising_within_the_minimum_after_arm_is_refused_under_any_snapshot(
        decode_config):
    """Until plan 2026-11-07 Task 2: what the decoder rule (Task 9e item 1) closed of N-2. A
    gate that rose 50 ms after the arm write left a 50 ms HIGH, under every configuration's
    minimum dose width, so it was a ShortHigh whatever snapshot the reader decoded with.

    Since Task 2 it runs the race with the gate closed for 50 ms. The firmware withdraws ARM_SW
    on the next tick, so there is no ShortHigh to refuse: a Fault, then the re-announcement,
    under every snapshot."""
    board = SCENARIOS["gate_closing_just_after_arm_for_50_ms"]()
    ev = board.events(decode_config)
    assert volume_ul(ev, decode_config) == 0.0
    assert not [e for e in ev if isinstance(e, Dose)]
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert "ShortHigh" not in kinds_of(ev)


@functools.cache
def n2_race(reopen_after_ms):
    """The race, with the gate opening again reopen_after_ms after the first tick that reads it
    closed, half a millisecond after a tick as the closure was. So it is closed for
    reopen_after_ms + 1 ms, and 0 is the shortest closure the 1 ms tick is sure to see."""
    return gate_closing_just_after_arm(reopen_after_ms + 1)


@pytest.mark.parametrize("reopen_after_ms", [0, 50, 103, 150, 297, 400, 999])
@pytest.mark.parametrize("decode_config", [DEC, OWN_1KHZ], ids=["DEC", "own-1kHz"])
def test_a_gate_rising_after_the_minimum_but_within_t_fault_forges_no_dose(
        decode_config, reopen_after_ms):
    """N-2, closed in the model by plan 2026-11-07 Task 2.

    Until then a strict xfail ("N-2, NARROWED BY TASK 9e ITEM 1 AND STILL OPEN"): ARM_SW
    asserted into a closed gate that rose 200 ms later left a 200 ms HIGH, at least min_dose_ms
    (103 ms) and under T_fault, the shape of a healthy 1-revolution dose at 1 kHz, so it decoded
    as one at the configuration the box announced. The open window was T_fault - min_dose_ms:
    297 ms at the board's 1 kHz, and 397 ms for DEC.

    Now the firmware announces and arms only while the gate is open, and the one shape left is
    the race: the gate closes 0.5 ms after the tick that asserts ARM_SW. The next tick withdraws
    ARM_SW, so however long the gate stays closed, across that whole window and past T_fault,
    the HIGH runs on into the re-announcement's lead. The forged volume is asserted first
    (review 1 M-2), so a regression fails on the welfare number itself."""
    board = n2_race(reopen_after_ms)
    ev = board.events(decode_config)
    assert volume_ul(ev, decode_config) == 0.0
    assert not [e for e in ev if isinstance(e, Dose)]
    # the race really happened: ARM_SW was asserted before the closure, withdrawn the tick after
    assert [t for t, level in board.arm_writes][:2] == [ARMED_MS, ARMED_MS + 1]
    # and the box re-announced, then ended armed
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert [e.revolutions_per_dose for e in ev if isinstance(e, ConfigAnnouncement)] == [1, 1, 1]
    assert board.arm_net == 1


# ------------------------------------------- plan 2026-11-07 Task 7: the frame's generation

@pytest.mark.parametrize("gen", [0, 3, 7])
def test_the_frame_and_the_status_line_carry_the_same_generation(gen):
    """The tick passes BuildInfo.policy_generation to config_frame, and the status line's
    gen field reads the same BuildInfo (Task 6), so the two can never disagree."""
    from wl_xreward.supervisor import BuildInfo
    from tests.supervisor_board import BATTERY_FIRST_OK_MS, BoardModel
    frame = sum(int(ms) for _, ms in config_frame(JuicerConfig(1, 0.0, 0.0, True, True), gen))
    board = BoardModel(None, build=BuildInfo(gen, "1.2.3-test")).run(
        BATTERY_FIRST_OK_MS + 2 * frame + 250)
    assert board.arm_net == 1
    ev = board.events(DEC)
    # CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after power-up is announced
    # and plays again; only the replay arms, so the power-up adds one Fault and announcement.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 2 and volume_ul(ev, DEC) == 0.0
    for a in (ev[1], ev[3]):
        assert a == ConfigAnnouncement(a.t_ms, 1, True, True, policy_generation=gen)
    assert board.lines and all(f" gen={gen} ".encode() in line for _, line in board.lines)
