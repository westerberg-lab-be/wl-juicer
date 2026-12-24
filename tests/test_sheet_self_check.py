"""Each sheet generator's `self_check()`, shown able to fail (main plan Task 10, Step 2b).

Tasks 5-9 each gave their generator a generation-time `self_check()`: before `main()` writes
the sheet, every net the generator declares (`CONTRACT_NETS`, and `CONSUMES` where a sheet
declares one) must appear as a `(global_label "...")` in the rendered text, and the
supervisor and sequencer sheets refuse the labels they must never carry. Task 5's was verified
once, by hand, and nothing persisted held any of the five to it. A check nobody tests is a
check that silently stops checking, so each is run here against a freshly rendered sheet:
clean (it must pass, or the corruptions below prove nothing), and with each declared net's
labels corrupted, one net at a time (it must raise).

The substring case is the plan's: `+5V_ABD_PRE` is a different net from `+5V_ABD` (and both
from `+5V`), so corrupting `+5V_ABD_PRE` must not trip the `+5V_ABD` check, and removing every
`+5V_ABD` label must trip it even though `+5V_ABD_PRE` is still there.
"""
import re
import sys
from pathlib import Path

import pytest

GEN = Path(__file__).parents[1] / "hardware" / "gen"
if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

import gen_juicer_drive  # noqa: E402
import gen_juicer_interface  # noqa: E402
import gen_juicer_power  # noqa: E402
import gen_juicer_sensors  # noqa: E402
import gen_juicer_sequencer  # noqa: E402

GENERATORS = {
    "power": gen_juicer_power,
    "interface": gen_juicer_interface,
    "sequencer": gen_juicer_sequencer,
    "drive": gen_juicer_drive,
    "sensors": gen_juicer_sensors,
}


def _render(name):
    """What each `main()` hands to `self_check()`, without writing anything."""
    module = GENERATORS[name]
    sch, _refs = module.build()
    rendered = sch.render(paper="A2")
    if name == "interface":
        rendered = module.net_ties_out_of_bom(rendered, expected=0)   # as its main() does (Step 9o: none)
    return rendered


@pytest.fixture(scope="module")
def rendered():
    return {name: _render(name) for name in GENERATORS}


def corrupt(text, net, to=None):
    """Every `(global_label "<net>"` renamed -- exact text, so `+5V` never touches `+5V_ABD`."""
    out, n = re.subn(r'\(global_label "%s"' % re.escape(net),
                     '(global_label "%s"' % (to or net + "__CORRUPT"), text)
    assert n, f"no {net!r} label to corrupt -- the case would test nothing"
    return out


def _declared(name):
    module = GENERATORS[name]
    return sorted(module.CONTRACT_NETS | getattr(module, "CONSUMES", set()))


CASES = [(name, n) for name in GENERATORS for n in _declared(name)]


@pytest.mark.parametrize("name", sorted(GENERATORS))
def test_a_fresh_render_passes_its_own_self_check(rendered, name):
    GENERATORS[name].self_check(rendered[name])


def test_every_sheet_declares_something():
    """The parametrisation below is only as wide as the declarations; the drive sheet's
    produced set is empty by design, so it is held to what it consumes. The counts are the
    generators' own at Task 10 (sensors: 19 then; Task 12's panel leads consume four more nets;
    Step 9o drops CHASSIS with J12's shell; Step 9t's queue clear consumes ARM, and its
    request hold-off crosses from the sequencer to the interface sheet and back), pinned as a change detector:
    a declaration that grows or shrinks fails here, to be looked at. They are not spec
    values; the contract's sources are cited in tests/test_netlist.py's CONTRACT."""
    assert {name: len(_declared(name)) for name in GENERATORS} == {
        "power": 9, "interface": 7, "sequencer": 20, "drive": 6, "sensors": 24}


@pytest.mark.parametrize("name,net", CASES, ids=[f"{s}-{n}" for s, n in CASES])
def test_self_check_refuses_a_sheet_missing_a_declared_net(rendered, name, net):
    with pytest.raises(AssertionError, match=re.escape(net)):
        GENERATORS[name].self_check(corrupt(rendered[name], net))


def test_a_longer_name_does_not_stand_in_for_a_shorter_one(rendered):
    """+5V_ABD gone, +5V_ABD_PRE still there: the +5V_ABD check must fire. And +5V gone with
    both longer names still there: the +5V check must fire."""
    power = rendered["power"]
    assert '(global_label "+5V_ABD_PRE"' in power
    with pytest.raises(AssertionError, match=re.escape("+5V_ABD")):
        gen_juicer_power.self_check(corrupt(power, "+5V_ABD"))
    with pytest.raises(AssertionError, match=re.escape("'+5V'")):
        gen_juicer_power.self_check(corrupt(power, "+5V"))


def test_corrupting_a_longer_name_does_not_trip_the_shorter(rendered):
    """+5V_ABD_PRE is not a contract net: losing it is not this check's business, and a
    substring match on +5V_ABD would mistake it for one."""
    gen_juicer_power.self_check(corrupt(rendered["power"], "+5V_ABD_PRE"))


@pytest.mark.parametrize("forbidden", sorted(gen_juicer_sensors.FORBIDDEN_NETS))
def test_the_supervisor_sheet_refuses_a_witness_or_step_label(rendered, forbidden):
    """gen_juicer_sensors.FORBIDDEN_NETS: the supervisor's sheet carries no label of the step
    or witness path. Any one of its labels renamed to a forbidden net must be refused."""
    victim = re.search(r'\(global_label "([^"]+_MCU)"', rendered["sensors"]).group(1)
    with pytest.raises(AssertionError, match=re.escape(forbidden)):
        gen_juicer_sensors.self_check(corrupt(rendered["sensors"], victim, to=forbidden))


def test_the_sequencer_sheet_refuses_a_supervisor_label(rendered):
    """gen_juicer_sequencer: no `_MCU` label on the sheet that carries STEP, DIR and the
    whole DOSE_PULSE chain (spec Sec.4.3)."""
    with pytest.raises(AssertionError, match="_MCU"):
        gen_juicer_sequencer.self_check(
            corrupt(rendered["sequencer"], "IDX_FRESH_S1", to="IDX_FRESH_S1_MCU"))


class _SelfCheckCalled(Exception):
    pass


@pytest.mark.parametrize("name", sorted(GENERATORS))
def test_main_runs_self_check_before_it_writes(monkeypatch, tmp_path, name):
    """Main plan Task 10, Step 2b's other half (review 1, M-5): each `self_check()` can fail
    (above), AND each generator's `main()` calls it on the text it is about to write, before
    writing anything. `self_check` is replaced by one that raises, and the output folder by an
    empty one: if `main()` stops calling it, or calls it after writing, a sheet appears here.
    Nothing else holds this -- ERC's "global label only appears once" is in the ignored list,
    so a sheet that stops producing a net another sheet consumes is not caught there."""
    module = GENERATORS[name]
    seen = []

    def refuse(rendered):
        seen.append(rendered)
        raise _SelfCheckCalled

    out = tmp_path / "sheets"
    monkeypatch.setattr(module, "self_check", refuse)
    monkeypatch.setattr(module, "OUT", out)
    with pytest.raises(_SelfCheckCalled):
        module.main()
    assert list(tmp_path.iterdir()) == [], f"{name}'s main() wrote before self_check()"
    assert '(global_label "' in seen[0], "self_check() was not handed the rendered sheet"
