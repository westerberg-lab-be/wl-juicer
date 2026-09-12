from wl_juicer.witness import (
    ConfigAnnouncement, Dose, Fault, JuicerConfig, Transition, decode, volume_ul,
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
    """Frame: 3-pulse preamble, 2 pulses (rev=2), 2 pulses (flags=1: air yes, float no).

    Config pulses are 20 ms LOW; 20 ms HIGH inside a field, 100 ms HIGH between fields.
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
    field(2, 400.0)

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
    from wl_juicer.witness import CONFIG_PULSE_MAX_MS
    assert 20.0 < CONFIG_PULSE_MAX_MS < 50.0


def test_config_pulses_never_decode_as_doses():
    """The polarity/baseline/width/arm-state separation, asserted rather than assumed."""
    t, tr = 1000.0, [Transition(0.0, 1)]
    for _ in range(3):
        tr.append(Transition(t, 0)); t += 20.0
        tr.append(Transition(t, 1)); t += 20.0
    events = decode(tr, CFG, record_end_ms=t + 1000.0)
    assert not any(isinstance(e, Dose) for e in events)
