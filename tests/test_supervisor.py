# tests/test_supervisor.py
import importlib.util
import sys
import types
from dataclasses import replace
from pathlib import Path

import pytest

from wl_juicer.supervisor import (
    CFG_PULSE_INVERTED,
    CONFIG_FRAME_TAIL_MS,
    CONFIG_LEAD_MS,
    CONFIG_TERMINATOR_MS,
    MAX_REVOLUTIONS,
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
from wl_juicer.witness import (
    CONFIG_PULSE_MAX_MS,
    BridgedHigh,
    ConfigAnnouncement,
    HighBeforeBaseline,
    Dose,
    Fault,
    JuicerConfig,
    ShortHigh,
    Transition,
    decode,
    volume_ul,
)

GOOD = ArmInputs(
    abd_out_high=False,          # LOW = liquid
    air_sensor_bypassed=False,
    reservoir_above_float=True,
    dip_preset_steps=200,        # 1 revolution
    battery_ok=True,
    priming_or_purging=False,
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
    "priming_or_purging": dict(priming_or_purging=True),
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
    "dip_preset_steps", "battery_ok", "priming_or_purging",
])
def test_an_unknown_input_never_arms(field):
    """None is falsy: it would read as 'liquid' or 'not priming'. It must raise, never arm."""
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
        **{**LEVELS_OK, "preset_steps": 200, "vbat_adc_mv": 900, "min_vbat_mv": 3000, **kw})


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


def test_battery_with_no_threshold_or_no_reading_is_not_ok():
    assert levels(min_vbat_mv=None).battery_ok is False
    assert levels(vbat_adc_mv=None).battery_ok is False
    assert should_arm(levels(min_vbat_mv=None)) is False
    # divider of 4 (10k+20k over 10k): 900 mV at the ADC is 3600 mV at the battery
    assert levels(vbat_adc_mv=900, min_vbat_mv=3600).battery_ok is True
    assert levels(vbat_adc_mv=899, min_vbat_mv=3600).battery_ok is False


# ------------------------------------------------------- DIP preset (74HC165 x 2)

def cascade_read(dip_word):
    """An independent model of gen_juicer_sequencer.py:1561-1612: two 8-bit 74HC165 stages,
    near = DIP_BIT0-7 (Q7 is PRESET_DATA), far = DIP_BIT8-15 feeding the near stage's DS.
    Each stage's Q7 is its D7; a clock shifts toward Q7. Returns the 16 samples a
    read-then-clock sequence sees."""
    near = [(dip_word >> i) & 1 for i in range(8)]
    far = [(dip_word >> (8 + i)) & 1 for i in range(8)]
    out = []
    for _ in range(16):
        out.append(near[7])
        near, far = [far[7]] + near[:7], [0] + far[:7]
    return out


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
    on PRESET_LOAD (gen_juicer_sensors.py:827): MCU 1 is ~PL LOW (load)."""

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


def decode_frame(config, decode_config=None, lead_baseline=True):
    """The frame from an armed-LOW baseline, then 1 s of whatever follows the terminator."""
    tr = frame_to_transitions(config_frame(config), start_ms=1000.0)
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
                           air_sensor_fitted=False, float_switch_fitted=True),
    ]
    assert not [e for e in events if isinstance(e, Dose)]
    assert volume_ul(events, config) == 0.0


def test_round_trip_holds_for_every_legal_configuration():
    """1-4 revolutions x 4 capability combinations. All 16, not a representative one."""
    for rev in (1, 2, 3, 4):
        for air in (False, True):
            for flt in (False, True):
                config = cfg(rev, air, flt)
                events, _ = decode_frame(config)
                assert [type(e) for e in events] == [Fault, ConfigAnnouncement], (rev, air, flt)
                ann = events[1]
                assert (ann.revolutions_per_dose, ann.air_sensor_fitted,
                        ann.float_switch_fitted) == (rev, air, flt)
                assert volume_ul(events, config) == 0.0, (rev, air, flt)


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


@pytest.mark.parametrize("lead_ms, forges", [
    (100.0, False),     # under min_dose_ms (103 ms at 1 rev, 1 kHz): a ShortHigh
    (103.0, True),      # min_dose_ms itself
    (200.0, True),      # a 1-revolution dose's own width
    (399.0, True),      # one millisecond under T_fault
])
def test_a_lead_shorter_than_t_fault_would_forge_a_dose(lead_ms, forges):
    """Why the lead must be >= T_fault: shorter, and the decoder reads it as a delivery.

    Task 9e item 1 changed the 100 ms case this test was written around. The decoder now
    refuses a HIGH under min_dose_ms, so a 100 ms lead decodes as a ShortHigh: refused,
    and left in the record as evidence of a supervisor fault. That does not retire the
    T_fault rule. A lead from min_dose_ms up to T_fault still forges a dose."""
    config = cfg(1)
    assert (config.min_dose_ms, config.t_fault_ms) == (103.0, 400.0)
    frame = [(1, lead_ms)] + config_frame(config)[1:]
    tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
    events = decode(tr, config, record_end_ms=tr[-1].t_ms + 1000.0)
    assert any(isinstance(e, Dose) for e in events) is forges
    if not forges:
        assert ShortHigh(start_ms=1000.0, end_ms=1000.0 + lead_ms) in events
        assert volume_ul(events, config) == 0.0


@pytest.mark.parametrize("config, last_pulse_ms, forged_ul", [
    (cfg(2), 35.0, 0.0),
    (cfg(2), 35.5, 100.0),
    (cfg(1, period=300.0), 35.0, 0.0),
    (cfg(1, period=300.0), 35.5, 50.0),
    (cfg(2, period=300.0), 35.5, 100.0),
], ids=["2rev-1kHz-35.0", "2rev-1kHz-35.5", "1rev-300ms-35.0", "1rev-300ms-35.5",
        "2rev-300ms-35.5"])
def test_config_pulses_must_be_recorded_at_35_ms_or_less(config, last_pulse_ms, forged_ul):
    """THE PREMISE the no-forge claim needs (fix round 4, re-review 1 NB-3). config_frame
    emits its own continuous dose-shaped HIGH: the 400 ms tail, from the last config
    pulse to the terminator. With the armed baseline visible, only that pulse staying
    under CONFIG_PULSE_MAX_MS keeps the frame anchored and the tail consumed. Record it
    at 35.5 ms and the frame is never recognised. The tail then decodes as a Dose: 100 uL
    at 2 rev and 1 kHz, and 50 and 100 uL at 1 and 2 rev under a 300 ms snapshot. A
    15.5 ms overrun of a firmware-timed pulse is a firmware fault, so this is stated as a
    premise. The alternative is option (A), a tail at least the largest T_fault, measured
    to close it. That is the owner's decision."""
    frame = config_frame(config)
    last = max(i for i, (level, ms) in enumerate(frame) if level == 0 and ms == 20.0)
    frame[last] = (0, last_pulse_ms)
    tr = [Transition(0.0, 0)] + frame_to_transitions(frame, 1000.0)
    events = decode(tr, config, record_end_ms=tr[-1].t_ms + 2000.0)
    assert volume_ul(events, config) == forged_ul, events
    if forged_ul:
        assert [e for e in events if isinstance(e, Dose)][0].completion_ms - \
            [e for e in events if isinstance(e, Dose)][0].onset_ms == CONFIG_FRAME_TAIL_MS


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
    records that it was bridged. Not counted either way."""
    full = frame_to_transitions(config_frame(config), start_ms=1000.0)
    t0 = full[0].t_ms + start_after_lead_ms
    level = [x.level for x in full if x.t_ms <= t0][-1]
    assert level == 0, "the case needs the record to start inside a config pulse"
    tr = [Transition(t0, level)] + [x for x in full if x.t_ms > t0]
    events = decode(tr, config, record_end_ms=full[-1].t_ms + 1000.0)
    assert volume_ul(events, config) == 0.0, events
    assert not [e for e in events if isinstance(e, Dose)], events
    assert [type(e).__name__ for e in events] == ["HighBeforeBaseline"], events
    assert events[0].bridged_lows > 0


def forged_start_offsets(period):
    """A correct frame from a behaving supervisor, after an armed-LOW baseline, recorded
    from every 0.5 ms start offset: from 100 ms before the lead's rise to 100 ms after
    the terminator, for all 16 legal configurations. Returns every offset that counts
    volume, as (config, offset after the lead's rise, events, the frame's transitions)."""
    forged = []
    for rev in (1, 2, 3, 4):
        for air in (False, True):
            for flt in (False, True):
                config = cfg(rev, air=air, flt=flt, period=period)
                full = ([Transition(0.0, 0)]
                        + frame_to_transitions(config_frame(config), start_ms=1000.0))
                end = full[-1].t_ms + 1000.0
                t = full[1].t_ms - 100.0
                while t <= full[-1].t_ms + 100.0:
                    level = [x.level for x in full if x.t_ms <= t][-1]
                    tr = [Transition(t, level)] + [x for x in full if x.t_ms > t]
                    events = decode(tr, config, record_end_ms=end)
                    if volume_ul(events, config):
                        forged.append((config, t - full[1].t_ms, events, full))
                    t += 0.5
    return forged


@pytest.mark.parametrize("period", [200.0, 300.0], ids=["1kHz", "300ms-snapshot"])
def test_a_correct_frame_recorded_from_any_instant_counts_nothing(period):
    """Fix round 2's sweep (ruling R-L34), committed as asked: no start offset may count
    any volume. Not inside the lead (a PartialAtRecordStart, fix round 1), not inside a
    pulse (fix round 2's BridgedHigh, then fix round 3's HighBeforeBaseline), not inside
    the last pulse, which sees the frame's 400 ms tail (HighBeforeBaseline, fix round 3,
    ruling R-L36), not anywhere else. At fix round 1 this counted at 1480 offsets at
    1 kHz and 2520 under a 300 ms snapshot. After R-L34 it was a strict xfail at 160 and
    320, all of them the frame-tail case. Now it is 0 and 0."""
    forged = forged_start_offsets(period)
    assert not forged, (
        f"{len(forged)} start offsets count volume from a correct frame, e.g. "
        f"(revolutions, ms after the lead's rise, uL) = "
        f"{[(c.revolutions_per_dose, o, volume_ul(e, c)) for c, o, e, _ in forged[:4]]}")


@pytest.mark.parametrize("config", [cfg(2), cfg(1, period=300.0)],
                         ids=["2rev-1kHz", "1rev-300ms-snapshot"])
def test_a_record_that_starts_in_the_last_config_pulse_sees_the_tail_before_the_baseline(
        config):
    """The case fix round 3 (ruling R-L36) closes, which replaces the fix-round-2 pin of
    its exact extent. A record started inside the frame's last config pulse opens on a
    LOW of 20 ms or less. The 400 ms tail after it is one continuous HIGH with an observed
    rise, ending at the terminator, the record's first LOW longer than 35 ms. So it comes
    before the armed baseline is visible: a HighBeforeBaseline with no bridging,
    reported and not counted. At fix round 2 this was a 100 and a 50 uL Dose."""
    full = frame_to_transitions(config_frame(config), start_ms=1000.0)
    last_pulse_start, tail_start, terminator = full[-3].t_ms, full[-2].t_ms, full[-1].t_ms
    assert terminator - tail_start == CONFIG_FRAME_TAIL_MS
    assert config.min_dose_ms <= CONFIG_FRAME_TAIL_MS < config.t_fault_ms
    tr = [Transition(last_pulse_start + 5.0, 0)] + full[-2:]
    events = decode(tr, config, record_end_ms=terminator + 1000.0)
    assert events == [HighBeforeBaseline(start_ms=tail_start, end_ms=terminator,
                                         bridged_lows=0)]
    assert volume_ul(events, config) == 0.0


# ----------------------------------------------------- the CFG_PULSE inverter (C-3)

def inverter(mcu_level):          # one HCT04 stage, gen_juicer_sensors.py:829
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


# ------------------------------------------- the real firmware loop, through a mux model

@pytest.fixture
def firmware(monkeypatch):
    machine = types.ModuleType("machine")

    class Pin:
        IN, OUT = 0, 1

    machine.Pin = Pin
    machine.ADC = object
    monkeypatch.setitem(sys.modules, "machine", machine)
    path = Path(__file__).resolve().parent.parent / "firmware" / "main.py"
    spec = importlib.util.spec_from_file_location("juicer_firmware_main", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Rig:
    """firmware.main.run() driven against the board: the DIP cascade, scripted sensors, the
    CFG_PULSE inverter, a non-inverting ARM_SW, and the witness mux
    WITNESS = ARM ? DOSE_PULSE : CFG_PULSE, with DOSE_PULSE idling LOW (R5)."""

    def __init__(self, firmware, script, min_vbat_mv=3000):
        self.fw, self.script = firmware, script
        firmware.MIN_VBAT_MV = min_vbat_mv
        self.t = 0.0
        self.iteration = 0
        self.env = dict(abd=0, bypass=1, float_=0, dip=200, vbat=900)
        self.board = DipBoard(200)
        self.arm_net, self.cfg_net = 0, 1          # pulled down / inverter of a pulled-down pin
        self.arm_writes = []                        # every ARM_SW net level the MCU wrote
        self.on_time = None                         # optional hook(rig), called as time passes
        self.env["gate"] = 1                        # hardware gate RUN_PERMIT AND PARK_N
        self.tr = [Transition(0.0, self._witness())]
        self.pins = {
            "abd_out": FakePin(on_read=lambda: self.env["abd"]),
            "bypass": FakePin(on_read=lambda: self.env["bypass"]),
            "float": FakePin(on_read=lambda: self.env["float_"]),
            "preset_data": self.board.data_pin,
            "preset_load": self.board.load_pin,
            "preset_clk": self.board.clk_pin,
            "quiet_sw": FakePin(),
            "arm": FakePin(self._arm),
            "cfg_pulse": FakePin(self._cfg),
        }
        self._apply()

    def _apply(self):
        self.script(self)
        self.board.word = self.env["dip"]
        if self.on_time:
            self.on_time(self)
        self._emit()

    def _witness(self):
        # WITNESS = ARM ? DOSE_PULSE : CFG_PULSE, ARM = ARM_SW AND gate; DOSE_PULSE idles LOW
        return 0 if (self.arm_net and self.env["gate"]) else self.cfg_net

    def _emit(self):
        level = self._witness()
        if level != self.tr[-1].level:
            if self.tr[-1].t_ms == self.t:
                self.tr.pop()
                if self.tr and self.tr[-1].level == level:
                    return
            self.tr.append(Transition(self.t, level))

    def _arm(self, mcu):
        self.arm_net = mcu           # two inverters: non-inverting
        self.arm_writes.append(mcu)
        self._emit()

    def _cfg(self, mcu):
        self.cfg_net = 1 - mcu       # one inverter
        self._emit()

    def sleep_us(self, us):
        self.t += us / 1000.0
        if self.on_time:
            self.on_time(self)
            self._emit()

    def sleep_ms(self, ms):
        self.t += ms
        self.t_loop_end = self.t
        self.arm_at_loop_end = self.arm_net
        self.iteration += 1
        self._apply()

    def run(self, iterations):
        self.fw.run(self.pins, lambda: self.env["vbat"], self.sleep_us, self.sleep_ms,
                    max_iters=iterations)
        return self.tr

    def events(self, decode_config):
        # Drop the write made by run()'s finally (ARM withdrawn at loop exit): it is the
        # test ending the run, not something the loop did.
        tr = [x for x in self.tr if x.t_ms < self.t_loop_end]
        return decode(tr, decode_config, record_end_ms=self.t_loop_end + 2000.0)


DEC = JuicerConfig(1, 300.0, 50.0, True, True)


def good_script(rig):
    rig.board.word = rig.env["dip"]


def kinds_of(events):
    return [type(e).__name__ for e in events]


def test_power_up_into_a_good_state_announces_before_it_arms(firmware):
    rig = Rig(firmware, good_script)
    rig.run(5)
    ev = rig.events(DEC)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"]
    assert ev[1] == ConfigAnnouncement(ev[1].t_ms, 1, True, True)
    assert volume_ul(ev, DEC) == 0.0
    assert rig.arm_at_loop_end == 1


def test_disarm_then_rearm_announces_again(firmware):
    def script(rig):
        rig.board.word = rig.env["dip"]
        rig.env["float_"] = 1 if 4 <= rig.iteration < 8 else 0    # reservoir drops, recovers

    rig = Rig(firmware, script)
    rig.run(12)
    ev = rig.events(DEC)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(ev, DEC) == 0.0
    assert rig.arm_at_loop_end == 1


def test_a_change_while_disarmed_and_the_rearm_are_both_announced(firmware):
    def script(rig):
        rig.board.word = rig.env["dip"]
        rig.env["float_"] = 1 if 3 <= rig.iteration < 12 else 0
        rig.env["dip"] = 600 if rig.iteration >= 6 else 200

    rig = Rig(firmware, script)
    rig.run(16)
    ev = rig.events(DEC_MAX)
    # ORDER: power-up announce(1); then, while disarmed, the change announced (3); then the
    # re-arm announces (3) again -- each after its own disarmed Fault span, nothing else.
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement"] * 3
    assert [e.revolutions_per_dose for e in ev if isinstance(e, ConfigAnnouncement)] == [1, 3, 3]
    assert volume_ul(ev, DEC_MAX) == 0.0


def test_the_announcement_reflects_the_bypass_link_and_the_dip(firmware):
    def script(rig):
        rig.board.word = rig.env["dip"]
        rig.env.update(bypass=0, dip=600, abd=1)       # shunt fitted, 3 revolutions, air

    rig = Rig(firmware, script)
    rig.run(4)
    ev = rig.events(DEC)
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    assert len(anns) == 1
    assert (anns[0].revolutions_per_dose, anns[0].air_sensor_fitted) == (3, False)


def test_a_default_board_with_air_never_arms_and_never_forges_a_dose(firmware):
    def script(rig):
        rig.board.word = rig.env["dip"]
        rig.env.update(abd=1)          # air, no shunt

    rig = Rig(firmware, script)
    rig.run(10)
    assert rig.arm_net == 0
    assert rig.tr == [Transition(0.0, 1)]
    ev = rig.events(DEC)
    assert kinds_of(ev) == ["Fault"] and volume_ul(ev, DEC) == 0.0


def test_no_battery_threshold_means_it_never_arms(firmware):
    rig = Rig(firmware, good_script, min_vbat_mv=None)
    rig.run(5)
    assert rig.arm_net == 0


def test_arm_is_withdrawn_when_the_loop_raises(firmware):
    rig = Rig(firmware, good_script)

    def boom(ms):
        rig.sleep_ms(ms)
        if rig.iteration == 3:
            raise RuntimeError("fault in the loop")

    with pytest.raises(RuntimeError):
        firmware.run(rig.pins, lambda: rig.env["vbat"], rig.sleep_us, boom)
    assert rig.arm_net == 0 and rig.pins["arm"].v == 0


# ------------------------------------------------ fix round 2: N-1, N-3, N-4, N-6

# The decoder applies ONE T_fault to a record. The largest a legal setting can have:
DEC_MAX = JuicerConfig(MAX_REVOLUTIONS, 300.0, 200.0, True, True)


def test_the_lead_exceeds_the_largest_legal_t_fault_whatever_the_box_announces():
    assert DEC_MAX.t_fault_ms == 1400.0
    for rev in (1, 2, 3, 4):
        assert config_frame(cfg(rev))[0] == (1, CONFIG_LEAD_MS)
        assert CONFIG_LEAD_MS > DEC_MAX.t_fault_ms


def test_a_revolution_reduction_while_armed_forges_no_dose_under_the_old_snapshot(firmware):
    """4 -> 1 while armed, decoded with the 4-revolution config a reader may hold (N-1)."""
    def script(rig):
        rig.env["dip"] = 200 if rig.iteration >= 8 else 800

    rig = Rig(firmware, script)
    rig.run(24)
    ev = rig.events(DEC_MAX)
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    assert [a.revolutions_per_dose for a in anns] == [4, 1]
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]


def test_a_reduction_while_disarmed_then_a_prompt_rearm_forges_no_dose(firmware):
    def script(rig):
        rig.env["float_"] = 1 if 6 <= rig.iteration < 8 else 0        # shortest disarm
        rig.env["dip"] = 200 if rig.iteration >= 7 else 800

    rig = Rig(firmware, script)
    rig.run(26)
    ev = rig.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    anns = [e for e in ev if isinstance(e, ConfigAnnouncement)]
    assert anns[0].revolutions_per_dose == 4 and anns[-1].revolutions_per_dose == 1


def test_air_appearing_during_the_frame_means_arm_never_rises(firmware):
    """N-3: the frame lasts seconds; the inputs it was decided on are stale by its end."""
    def on_time(rig):
        if rig.t > 2000.0:            # mid-frame (lead 1450 ms, then the pulses)
            rig.env["abd"] = 1

    rig = Rig(firmware, good_script)
    rig.on_time = on_time
    rig.run(12)
    assert rig.t_loop_end > 3000.0
    assert 1 not in rig.arm_writes
    ev = rig.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault"]


def test_an_exception_mid_terminator_leaves_arm_low_and_the_line_at_disarmed_idle(firmware):
    """N-4: not 'armed, healthy, idle' for as long as a halted MCU sits there."""
    rig = Rig(firmware, good_script)

    def boom(us):
        rig.sleep_us(us)
        # The terminator is the only 100 ms segment spent at net LOW (a field gap is HIGH).
        if us == int(CONFIG_TERMINATOR_MS * 1000) and rig.cfg_net == 0:
            raise RuntimeError("Ctrl-C during the terminator")

    with pytest.raises(RuntimeError):
        firmware.run(rig.pins, lambda: rig.env["vbat"], boom, rig.sleep_ms)
    assert rig.arm_net == 0
    assert rig.cfg_net == 1
    assert rig.tr[-1].level == 1


def test_a_gate_held_closed_longer_than_t_fault_reads_as_a_fault_not_a_dose(firmware):
    def on_time(rig):
        rig.env["gate"] = 1 if rig.t >= 9000.0 else 0

    rig = Rig(firmware, good_script)
    rig.on_time = on_time
    rig.run(200)
    ev = rig.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]


# -------------------------------- N-2 and Task 9e item 1: the decoder's minimum dose width

# The configuration this box announces (1 revolution), at the board's own 1 kHz step
# clock (gen_juicer_sequencer.py:386-393). DEC and DEC_MAX use spec 5.1's 300 ms fallback.
OWN_1KHZ = JuicerConfig(1, 200.0, 50.0, True, True)


def gate_rising_after_arm(firmware, delay_ms):
    """N-2's shape. ARM_SW is asserted while the hardware gate (RUN_PERMIT AND PARK_N) is
    held low, so the mux keeps showing CFG_PULSE: the frame's terminator, then cfg_idle's
    HIGH, until the gate rises. `t_arm` is recorded at the first time hook after the arm
    write, one 50 ms loop pass after it, so the HIGH lasts `delay_ms` + 50 ms."""
    def on_time(rig):
        if 1 in rig.arm_writes:
            t_arm = rig.__dict__.setdefault("t_arm", rig.t)
            rig.env["gate"] = 1 if rig.t >= t_arm + delay_ms else 0
        else:
            rig.env["gate"] = 0

    rig = Rig(firmware, good_script)
    rig.on_time = on_time
    rig.run(60)
    return rig


def test_n2_gate_high_under_a_four_revolution_snapshot_is_a_short_high(firmware):
    """N-2's case, until Task 9e item 1 a strict xfail named
    test_a_gate_rising_soon_after_arm_forges_no_dose. Renamed at fix round 1 (review 1
    M-2), because that name said N-2 was closed, and it is not.

    Decoded with DEC_MAX, as it always was, the 200 ms HIGH is shorter than DEC_MAX's
    703 ms minimum dose width, so it is a ShortHigh and not a Dose. (Before fix round 1's
    period cap that minimum was 1054.5 ms.) It passes only because the snapshot is
    DEC_MAX, a 4-revolution config applied to a box that announced 1. At the box's own
    configuration the same HIGH still forges a dose: see the strict xfail below."""
    rig = gate_rising_after_arm(firmware, 150.0)
    ev = rig.events(DEC_MAX)
    assert not [e for e in ev if isinstance(e, Dose)]
    assert volume_ul(ev, DEC_MAX) == 0.0
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "ShortHigh"]
    assert ev[1].revolutions_per_dose == 1
    assert ev[2].end_ms - ev[2].start_ms == 200.0 < DEC_MAX.min_dose_ms


@pytest.mark.parametrize("decode_config", [DEC_MAX, DEC, OWN_1KHZ],
                         ids=["DEC_MAX", "DEC", "own-1kHz"])
def test_a_gate_rising_within_the_minimum_after_arm_is_refused_under_any_snapshot(
        firmware, decode_config):
    """What the decoder rule closes of N-2. A gate that rises within one loop pass of the
    arm write leaves a 50 ms HIGH. That is under every configuration's minimum dose width,
    so it is refused whatever snapshot the reader decodes with."""
    rig = gate_rising_after_arm(firmware, 0.0)
    ev = rig.events(decode_config)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "ShortHigh"]
    assert ev[2].end_ms - ev[2].start_ms == 50.0 < decode_config.min_dose_ms
    assert volume_ul(ev, decode_config) == 0.0


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    "N-2, NARROWED BY TASK 9e ITEM 1 AND STILL OPEN for the owner (Task 9e item 2): a gate "
    "that rises between min_dose_ms and T_fault after the terminator leaves a HIGH the "
    "decoder cannot tell from a dose. The window, T_fault - min_dose_ms, is 297 ms at the "
    "board's 1 kHz at every N (own-1kHz), and 100N + 297 ms under a 300 ms snapshot: "
    "397 ms for DEC."))
@pytest.mark.parametrize("decode_config", [DEC, OWN_1KHZ], ids=["DEC", "own-1kHz"])
def test_a_gate_rising_after_the_minimum_but_within_t_fault_forges_no_dose(
        firmware, decode_config):
    """The same 200 ms HIGH as N-2's case above, decoded at the configuration the box
    announced. It is at least min_dose_ms (103 ms for both, DEC's period being capped at
    the board's since fix round 1) and under T_fault, the shape of a healthy 1-revolution
    dose at 1 kHz, so it decodes as one.

    The forged volume is asserted first (review 1 M-2), so this XFAIL turns into an XPASS
    on the welfare number itself, not only on the event type."""
    rig = gate_rising_after_arm(firmware, 150.0)
    ev = rig.events(decode_config)
    assert volume_ul(ev, decode_config) == 0.0
    assert not [e for e in ev if isinstance(e, Dose)]
