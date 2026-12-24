# tests/test_step_clock.py
"""The step clock, the inter-dose gap and the numbers a reader of the witness line uses, from one
source (Step 9n).

`wl_xreward/witness.py` holds them. This file derives each one again from the committed sheets
(the crystal's value, the divider output that drives STEP_CLK, the gap counter's preset pins) and
reads them back out of the documents that publish them, so the board, the decoder and the
documents cannot drift apart. It also checks that the crystal can start."""
import importlib.util
import re
from pathlib import Path

import pytest

from tests.test_netlist import SHEETS, _symbol_blocks, build_graph
from wl_xreward import supervisor, witness
from wl_xreward.witness import JuicerConfig

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs/superpowers/specs/2026-09-12-wl-juicer-design.md"
SYNC_NOTE = ROOT / "docs/wl-sync-interface-note.md"
# 74HC4060 output pin -> divider stage (Nexperia Rev. 7 Table 2: Q3-Q9 and Q11-Q13 are the 4th
# to 10th and the 12th to 14th stages).
STAGE = {"7": 4, "5": 5, "4": 6, "6": 7, "14": 8, "13": 9, "15": 10, "1": 12, "2": 13, "3": 14}

_spec = importlib.util.spec_from_file_location(
    "step_clock_osc", ROOT / "hardware/spice/step_clock_osc.py")
osc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(osc)


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def values():
    out = {}
    for path in SHEETS.glob("*.kicad_sch"):
        for block in _symbol_blocks(path.read_text()):
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            out[ref] = re.search(r'\(property "Value" "([^"]*)"', block).group(1)
    return out


def step_clock_hz(graph, values, drop_divider=False):
    (y,) = [r for r, _ in graph.net_pins["OSC_IN"] if r.startswith("Y")]
    mhz = float(re.fullmatch(r"([\d.]+)MHz", values[y]).group(1))
    (pin,) = [p for r, p in graph.net_pins["STEP_CLK"] if values[r] == "74HC4060"]
    return mhz * 1e6 / 2 ** (STAGE[pin] - bool(drop_divider))


def gap_steps(graph, values):
    """The preset of the two 74HC193 whose last borrow is RATE_BO_N: A, B, C, D = pins 15, 1, 10,
    9, and the high nibble's DOWN (pin 4) is the low one's borrow (pin 13)."""
    def stage(net):
        return next(r for r, p in graph.net_pins[net] if p == "13" and values[r] == "74HC193")

    def nibble(ref):
        return sum(1 << i for i, p in enumerate(("15", "1", "10", "9"))
                   if graph.pin_net[(ref, p)] == "+5V")
    high = stage("RATE_BO_N")
    return 16 * nibble(high) + nibble(stage(graph.pin_net[(high, "4")]))


def test_the_board_makes_the_step_clock_the_decoder_assumes(graph, values):
    hz = step_clock_hz(graph, values)
    assert hz == 675.0 == witness.STEP_CLOCK_HZ
    assert witness.BOARD_REVOLUTION_PERIOD_MS == pytest.approx(200 / hz * 1000, abs=1e-9)


def test_a_divider_tap_one_stage_off_is_seen(graph, values):
    """Control: the same reading, one stage earlier, is not the decoder's clock."""
    assert step_clock_hz(graph, values, drop_divider=True) == 2 * witness.STEP_CLOCK_HZ


def test_the_gap_counter_is_the_published_gap(graph, values):
    assert gap_steps(graph, values) == 34 == witness.DOSE_GAP_STEPS
    # 33.5 to 34.5 periods (_place_rate_limit_counter()).
    low, high = ((34 - .5) / .675, (34 + .5) / .675)
    assert (low, high) == pytest.approx((49.63, 51.11), abs=0.005)
    # The LOW a recorder sees is up to two steps shorter: DOSE_PULSE falls through a two-stage
    # synchroniser after the down counter's end. It must stay over the config-pulse ceiling.
    assert low - 2 / .675 > witness.CONFIG_PULSE_MAX_MS + 10


def test_the_published_period_is_never_shorter_than_the_board_and_barely_longer():
    """One nominal period is published, 300 ms, and T_fault with it. A reader that used a period
    SHORTER than the board's would call a late but healthy dose a fault; one that is 1.2 % longer
    only delays a fault by 3.7 ms a revolution."""
    nominal, board = witness.NOMINAL_REVOLUTION_PERIOD_MS, witness.BOARD_REVOLUTION_PERIOD_MS
    assert nominal == 300.0 and 1.0 < nominal / board < 1.02
    assert supervisor.NOMINAL_REVOLUTION_PERIOD_MS is witness.NOMINAL_REVOLUTION_PERIOD_MS
    configs = [JuicerConfig(n, nominal, 50.0 * n, True, True) for n in (1, 2, 3, 4)]
    assert [c.t_fault_ms for c in configs] == [500.0, 800.0, 1100.0, 1400.0]
    # The minimum follows the BOARD's period (a lower bound must not exceed the real one).
    assert [round(c.min_dose_ms, 1) for c in configs] == [152.6, 448.9, 745.2, 1041.5]
    # The frame's lead and tail, which other packages read, still clear the largest T_fault.
    assert supervisor.CONFIG_LEAD_MS == supervisor.CONFIG_FRAME_TAIL_MS == 1450.0
    assert max(c.t_fault_ms for c in configs) == supervisor.MAX_T_FAULT_MS == 1400.0


def published(text):
    """The dose width, T_fault, gap and rate a document states in its witness-line table."""
    flat = re.sub(r"\s+", " ", text)
    return {
        "dose": re.findall(r"HIGH pulse, ~(\d+) ms", flat),
        "t_fault": re.findall(r"200 ms = (\d+) ms at the nominal one-revolution", flat),
        "gap": re.findall(r"Minimum (\d+) ms LOW between consecutive dose pulses", flat),
        "rate": re.findall(r"max sustained rate is ([\d.]+) doses/s", flat),
    }


def expected():
    c = JuicerConfig(1, witness.NOMINAL_REVOLUTION_PERIOD_MS, 50.0, True, True)
    period = (200 + witness.DOSE_GAP_STEPS) / witness.STEP_CLOCK_HZ
    floor = (witness.DOSE_GAP_STEPS - 2.5) / witness.STEP_CLOCK_HZ * 1000
    return {"dose": [f"{c.nominal_dose_ms:.0f}"], "t_fault": [f"{c.t_fault_ms:.0f}"],
            "gap": [f"{int(floor)}"], "rate": [f"{1 / period:.1f}"]}


def test_the_interface_note_publishes_the_decoders_numbers():
    assert published(SYNC_NOTE.read_text()) == expected()


def test_the_interface_note_check_sees_the_old_numbers():
    """Control: the 1 kHz board's published line is not accepted."""
    old = ("HIGH pulse, ~200 ms ... + 200 ms = 400 ms at the nominal one-revolution dose. "
           "Minimum 50 ms LOW between consecutive dose pulses (max sustained rate is 4 doses/s)")
    assert all(published(old)[k] and published(old)[k] != expected()[k] for k in expected())


def spec_figures(text):
    """The step clock, dose width, LOW and rate the design spec states in sec. 3.1 and sec. 4.2
    (review of Step 9n Part 1, minor 12: SPEC was defined here and never read)."""
    flat = re.sub(r"\s+", " ", text)
    return {
        "clock": re.findall(r"74HC4060 divider ─→ step clock \((\d+) Hz\)", flat),
        "dose": re.findall(r"\| Dose duration \| \*\*([\d.]+) ms\*\* \(200 steps at (\d+) steps/s\)", flat),
        "low": re.findall(r"\| Minimum LOW between dose pulses \| \*\*(\d+) ms\*\*", flat),
        "rate": re.findall(r"\*\*([\d.]+) doses/s at the nominal 1-revolution dose\*\*", flat),
    }


def spec_expected():
    hz = witness.STEP_CLOCK_HZ
    period = (200 + witness.DOSE_GAP_STEPS) / hz
    floor = (witness.DOSE_GAP_STEPS - 2.5) / hz * 1000
    return {"clock": [f"{hz:.0f}"], "dose": [(f"{200 / hz * 1000:.1f}", f"{hz:.0f}")],
            "low": [f"{int(floor)}"], "rate": [f"{1 / period:.2f}"]}


def test_the_spec_states_the_boards_clock_dose_gap_and_rate():
    assert spec_figures(SPEC.read_text()) == spec_expected()


def test_the_spec_check_sees_the_old_numbers():
    """Control: the 1 kHz board's lines are not accepted."""
    old = ("crystal ─→ 74HC4060 divider ─→ step clock (1000 Hz)\n"
           "| Dose duration | **200.0 ms** (200 steps at 1000 steps/s); published |\n"
           "| Minimum LOW between dose pulses | **50 ms** as a recorder |\n"
           "→ 250 ms and **4.00 doses/s at the nominal 1-revolution dose**;")
    got, want = spec_figures(old), spec_expected()
    assert all(got[k] and got[k] != want[k] for k in want), got


# --- the crystal ---------------------------------------------------------------------------

def second_capacitor_net(graph, values):
    """The oscillator net, other than OSC_IN, with a 27 pF capacitor to GND on it."""
    nets = [n for n in ("OSC_OUT", "XTAL_MID") for r, _ in graph.net_pins[n]
            if r.startswith("C") and values[r] == "27pF"]
    (net,) = nets
    return net


def test_the_oscillator_has_margin_to_start_on_the_network_the_board_has(graph, values):
    """At least 3 times the crystal's maximum ESR at every corner of hardware/spice/
    step_clock_osc.py, the inverter's unpublished output resistance swept. Calculated, not
    measured: the first board must show it (spec section 12)."""
    net = second_capacitor_net(graph, values)
    (rs,) = [r for r, _ in graph.net_pins["XTAL_MID"] if r.startswith("R")]
    (rb,) = [r for r, _ in graph.net_pins["OSC_IN"] if r.startswith("R")]
    assert (values[rs], values[rb]) == ("1k", "1M")
    for name, gm, ro in osc.CORNERS:
        assert osc.negative_resistance(osc.F_XTAL, gm, ro, net) > 3 * osc.ESR_MAX, name
    assert osc.drive_level() < 1e-3


def test_the_old_network_would_not_have_had_it():
    """Control: the second capacitor on the inverter's side of the 1k, as it was at 4.096 MHz."""
    worst = min(osc.negative_resistance(osc.F_XTAL, gm, ro, "OSC_OUT")
                for _, gm, ro in osc.CORNERS)
    assert worst < osc.ESR_MAX
