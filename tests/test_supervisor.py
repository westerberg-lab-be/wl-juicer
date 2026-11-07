# tests/test_supervisor.py
from dataclasses import replace

from wl_juicer.supervisor import (
    ArmInputs,
    config_frame,
    frame_to_transitions,
    should_announce_config,
    should_arm,
)
from wl_juicer.witness import ConfigAnnouncement, JuicerConfig, decode

GOOD = ArmInputs(
    abd_out_high=False,          # LOW = liquid
    air_sensor_bypassed=False,
    reservoir_above_float=True,
    dip_preset_steps=200,        # 1 revolution
    battery_ok=True,
    priming_or_purging=False,
)


def test_arms_when_every_condition_is_met():
    assert should_arm(GOOD) is True


def test_refuses_when_the_line_is_not_liquid():
    assert should_arm(replace(GOOD, abd_out_high=True)) is False


def test_bypass_link_arms_despite_air_and_is_the_only_thing_that_can():
    assert should_arm(replace(GOOD, abd_out_high=True, air_sensor_bypassed=True)) is True


def test_refuses_a_preset_that_is_not_a_whole_revolution():
    """Spec 4.2: a non-multiple of 200 gives up the rotor-phase guarantee silently."""
    assert should_arm(replace(GOOD, dip_preset_steps=150)) is False


def test_refuses_a_preset_outside_one_to_four_revolutions():
    """An unbounded dose makes the witness pulse indistinguishable from a stuck line."""
    assert should_arm(replace(GOOD, dip_preset_steps=1000)) is False
    assert should_arm(replace(GOOD, dip_preset_steps=0)) is False


def test_refuses_while_priming_or_purging():
    assert should_arm(replace(GOOD, priming_or_purging=True)) is False


def test_refuses_on_low_reservoir_or_flat_battery():
    assert should_arm(replace(GOOD, reservoir_above_float=False)) is False
    assert should_arm(replace(GOOD, battery_ok=False)) is False


def test_config_frame_round_trips_through_the_decoder():
    """Encoder and decoder live in one repository precisely so this test can exist.

    If they ever disagree, every recorded session's configuration is wrong and nothing
    else in the lab would notice: the sync box would faithfully record a frame that
    decodes to the wrong dose size, and the welfare numbers would be confidently wrong.
    """
    cfg = JuicerConfig(
        revolutions_per_dose=3,
        revolution_period_ms=200.0,
        ul_per_dose=150.0,
        air_sensor_fitted=False,
        float_switch_fitted=True,
    )
    tr = frame_to_transitions(config_frame(cfg), start_ms=1000.0)
    events = decode(tr, cfg, record_end_ms=tr[-1].t_ms + 1000.0)
    ann = [e for e in events if isinstance(e, ConfigAnnouncement)]
    assert len(ann) == 1
    assert ann[0].revolutions_per_dose == 3
    assert ann[0].air_sensor_fitted is False
    assert ann[0].float_switch_fitted is True


def test_round_trip_holds_for_every_legal_configuration():
    """1-4 revolutions x 4 capability combinations. All 16, not a representative one."""
    for rev in (1, 2, 3, 4):
        for air in (False, True):
            for flt in (False, True):
                cfg = JuicerConfig(rev, 200.0, rev * 50.0, air, flt)
                tr = frame_to_transitions(config_frame(cfg), start_ms=0.0)
                ann = [
                    e for e in decode(tr, cfg, record_end_ms=tr[-1].t_ms + 1000.0)
                    if isinstance(e, ConfigAnnouncement)
                ]
                assert len(ann) == 1, (rev, air, flt)
                assert ann[0].revolutions_per_dose == rev
                assert ann[0].air_sensor_fitted is air
                assert ann[0].float_switch_fitted is flt


def test_config_is_announced_only_while_disarmed():
    assert should_announce_config(armed=False) is True
    assert should_announce_config(armed=True) is False
