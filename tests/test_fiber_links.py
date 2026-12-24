"""The fiber links' worst-case arithmetic, and the senses the sheets give them (Step 9o Part A, the
owner's decisions of 2026-12-14).

Until Step 9o this file was tests/test_spice_bnc_loops.py: it ran hardware/spice/bnc_loops.py, the
ngspice bench of the two BNC loops in a floating box. Those loops are gone -- the reward, the
witness and the status line are light on glass fiber -- and the bench is kept, marked RETIRED, as
the record of why Step 9f happened. The questions it answered have fiber forms; each is below,
with its negative control. The arithmetic is hardware/gen/fiber_links.py, every figure a
datasheet bound (Broadcom AV02-0176EN, June 23, 2025; AO3400A; TI SCHS129G) or a stated
assumption (the cable's loss, the missing timing maximum).

WHAT BECAME OF EACH BENCH TEST:
  * the fixed loops meet every check -> the links meet every worst-case check
    (test_the_links_meet_every_worst_case_check);
  * the old loops forge a dose while floating (negative control) -> REASON: no conductor leaves
    the box, so a floating box has no loop to forge through. The fiber's own way to forge a
    command is a far-end pull-up too weak to hold a dark receiver HIGH -- the dark output's
    250 uA leakage then reads LOW, which on the witness is "armed, idle" and on a reward line
    with the other sense would be a command. That is checked, with wl-sync's 15k and
    wl-touchtrain's 10k as the controls (test_the_pull_up_rule_*);
  * an earthed bench hides the old defect -> REASON: nothing here depends on a ground reference;
    an earthed bench and a floating box read the same light;
  * the kiosk's bounded drive clears the per-board screen -> the weakest transmitter, aged, still
    lights the receiver over the worst run (test_the_optical_budget_*), with 62.5 and 200 um
    fiber as the overdrive controls;
  * the bounded drive needs the 1 % parts -> the LED window needs the 1 % resistor and the 0.1 %
    divider (control: 5 % falls below the 60 mA the launched-power rows start at);
  * the aged sink sets the 10k floor -> ageing (1.5 dB) is inside the budget; the run with
    inline matings is what it limits (control: four matings leave no run);
  * the pull-up ceiling against the leak budget, and the ceiling names the rail -> the far-end
    pull-up window, by rail (3.3 V: <= 3.94k; 5 V: <= 10.4k).
And new for fiber: the Schmitt is a 74HC14, not an HCT14 (control), 33 ohm exceeds 100 mA
(control), the timing is negligible against every protocol interval and the UART bit, the
sheet's +5V is the window the receiver needs, and the witness light is the inverse of
WITNESS_OUT, so off and faulted are both dark.
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import GEN, build_graph  # noqa: E402

if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

import fiber_links as F  # noqa: E402


@pytest.fixture(scope="module")
def graph():
    return build_graph()


# ------------------------------------------------------------------ the LED's current window

def test_the_led_window_is_inside_the_rated_rows_and_the_absolute_maximum():
    """62.1-87.0 mA: at or above the 60 mA the launched-power rows start at, under the 100 mA dc
    absolute maximum (AV02-0176EN pp.19-21), with the resistor under a third of its 1 W."""
    lo, hi = F.led_current_window()
    assert F.IF_RATED <= lo and hi <= F.IF_DC_MAX, (lo, hi)
    assert lo == pytest.approx(0.0621, abs=0.0002) and hi == pytest.approx(0.0870, abs=0.0002)
    assert F.led_resistor_watts() <= 0.5


def _window_with(**kw):
    saved = {k: getattr(F, k) for k in kw}
    try:
        for k, v in kw.items():
            setattr(F, k, v)
        return F.led_current_window()
    finally:
        for k, v in saved.items():
            setattr(F, k, v)


def test_a_five_percent_resistor_falls_below_the_rated_rows():
    """NEGATIVE CONTROL: 43R at 5 % lets the floor fall under 60 mA, outside every launched-power
    row, so the optical budget would rest on nothing published."""
    lo, _ = _window_with(R_LED_TOL=0.05)
    assert lo < F.IF_RATED


def test_33_ohms_exceeds_the_absolute_maximum():
    """NEGATIVE CONTROL: 33R at 1 % asks 113 mA at the window's top -- over 100 mA dc."""
    _, hi = _window_with(R_LED=33.0)
    assert hi > F.IF_DC_MAX


def test_the_old_divider_breaks_the_window():
    """NEGATIVE CONTROL: the Task 5b +5V (12.7k/4.02k at 1 %, up to 5.352 V) both exceeds the
    receiver's 5.25 V and lifts the LED's ceiling; the 0.1 % divider is why neither happens."""
    _, hi = _window_with(V5_MAX=5.352)
    assert 5.352 > F.VCC_RX[1] and hi > _window_with()[1]


# -------------------------------------------------------------------------- the optical budget

def test_the_optical_budget_on_50_um_fiber():
    """50/125 um (OM2-OM4): the weakest new transmitter (-19.8 dBm at 60 mA), less 1.5 dB ageing,
    still clears the receiver's -24 dBm floor by 2.7 dB; the brightest (-10.8 dBm at 100 mA) stays
    0.8 dB under its -10 dBm ceiling at zero loss -- so no attenuator is needed at any length."""
    assert F.loss_budget_db("50/125") == pytest.approx(2.7, abs=0.05)
    assert F.overdrive_margin_db("50/125") >= 0.0


@pytest.mark.parametrize("fiber", ["62.5/125", "200 PCS"])
def test_the_optical_budget_refuses_fibers_that_overdrive_a_short_link(fiber):
    """NEGATIVE CONTROL: 62.5 um (OM1) and 200 um PCS launch enough that a short link can exceed
    the receiver's -10 dBm ceiling (AV02-0176EN p.26); the 200 um core is also outside the
    receiver's stated fiber range (core <= 100 um, NA <= 0.35)."""
    assert F.overdrive_margin_db(fiber) < 0.0


def test_the_run_the_budget_allows():
    """Under the cabling assumptions (3.5 dB/km, 0.75 dB a mated pair): about 340 m with two inline
    matings. The contract asks <= 100 m and <= 2 inline matings, which leaves the rest of the
    budget for a dirty ferrule or a tight bend."""
    assert F.max_run_m(2) == pytest.approx(343, abs=5)
    assert F.max_run_m(2) > 100


def test_four_inline_matings_leave_no_run():
    """NEGATIVE CONTROL: four mated pairs (3.0 dB) exceed the 2.7 dB budget on their own."""
    assert F.max_run_m(4) == 0.0


# ----------------------------------------------------------------- the far end's pull-up rule

def test_the_pull_up_rule_by_rail():
    """A dark HFBR-2412TZ leaks up to 250 uA (IOH); a lit one sinks up to 8 mA at VOL <= 0.5 V.
    Into a 74LVC541 (VIH 2.0 V) with a 0.15 V guard: to +3V3 (3.135 V low) the pull-up must be
    433 ohm - 3.94 kOhm; to +5V (4.75 V low), 656 ohm - 10.4 kOhm."""
    lo, hi = F.pullup_window(3.135, 3.465, 2.0)
    assert lo == pytest.approx(433, abs=1) and hi == pytest.approx(3940, abs=1)
    lo, hi = F.pullup_window(4.75, 5.25, 2.0)
    assert lo == pytest.approx(656, abs=1) and hi == pytest.approx(10400, abs=1)
    assert 3.135 - 3.3e3 * 1.01 * F.IOH_MAX >= 2.15


@pytest.mark.parametrize("name,r,args", [
    ("wl-sync's planned 15k to +3V3", 15e3, (3.135, 3.465, 2.0)),
    ("wl-touchtrain's 10k to 3.3 V into its opto's 2.74 V", 10e3, (3.135, 3.465, 2.74)),
])
def test_the_pull_up_rule_refuses_the_peers_planned_values(name, r, args):
    """NEGATIVE CONTROLS: both peers' planned pull-ups let a dark receiver read LOW. On the witness
    LOW is "armed, idle": a dark fiber -- the box off, the fiber cut -- would look healthy."""
    lo, hi = F.pullup_window(*args)
    assert not lo <= r <= hi, (name, lo, hi)


# ------------------------------------------------------------ the juicer's own reward receiver

def test_r19_holds_dark_above_the_schmitt_and_lit_inside_8_ma():
    """Dark: 4.788 V - 250 uA x 2.222k = 4.23 V, over the 74HC14's VT+ max 3.15 V (at 4.5 V) by
    1.08 V. Lit: 5.184 V / 2.178k = 2.38 mA, inside the 8 mA VOL is stated at, so the receiver
    pulls REWARD_IN_RAW to <= 0.5 V, under VT- min 0.9 V by 0.4 V."""
    assert F.r19_dark_volts() == pytest.approx(4.232, abs=0.002)
    assert F.r19_dark_volts() - F.HC14_VT_PLUS_MAX >= 1.0
    assert F.r19_lit_amps() <= F.IOL_TEST
    assert F.HC14_VT_MINUS_MIN - F.VOL_MAX >= 0.4


def test_an_hct14_leaves_no_margin_on_a_lit_receiver():
    """NEGATIVE CONTROL: the 74HCT14 the TLP291 input used has VT- min 0.5 V -- equal to the
    receiver's VOL max, so a lit fiber might not read LOW at all. The Schmitt must be an HC14."""
    assert F.HCT14_VT_MINUS_MIN - F.VOL_MAX <= 0.0


def test_the_sheets_schmitt_is_an_hc14(graph):
    from tests.test_netlist import SHEETS, _symbol_blocks
    import re
    vals = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for b in _symbol_blocks(path.read_text()):
            ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
            vals[ref] = re.search(r'\(property "Value" "([^"]*)"', b).group(1)
    on_filt = {r for r, _p in graph.net_pins["REWARD_IN_FILT"]}
    schmitt = [r for r in on_filt if graph.lib_id[r].startswith("74xx:")]
    assert len(schmitt) == 1 and graph.lib_id[schmitt[0]] == "74xx:74HC14", schmitt
    assert vals[schmitt[0]] == "74HC14"


def test_the_sheets_plus_5v_is_the_window_this_arithmetic_uses():
    """fiber_links.V5_MIN/V5_MAX must be what the power sheet's divider gives (Task 5b's corners,
    tests/test_ldo_feedback.py), and inside the receiver's 4.75-5.25 V."""
    from tests.test_ldo_feedback import DIVIDERS, corners
    d = next(d for d in DIVIDERS if d["sense"] == "+5V")
    c = corners(d["top"], d["bottom"], d["top_tol"], d["bottom_tol"])
    assert c["low"] == pytest.approx(F.V5_MIN, abs=0.001) and c["high"] == pytest.approx(F.V5_MAX, abs=0.001)
    assert F.VCC_RX[0] <= F.V5_MIN and F.V5_MAX <= F.VCC_RX[1]


# ------------------------------------------------------------------------------------- timing

@pytest.mark.parametrize("interval,name", [(F.COMMAND_MIN, "a 1 ms command"),
                                           (F.CFG_PULSE_CEILING, "the 35 ms config ceiling"),
                                           (F.WITNESS_LOW_MIN, "the 46 ms witness LOW")])
def test_the_link_delay_is_negligible_against_every_protocol_interval(interval, name):
    """Even at the assumed 1 us worst delay (no maximum is published; the typical is ~0.1 us) and a
    300 m run (1.5 us of glass), the link moves an edge by < 0.3 % of the shortest interval."""
    assert F.timing_fraction(interval) < 0.003, name


def test_115200_8n1_fits_the_edge_budget():
    """The pulse-width distortion a UART sees is the difference of the two edges' delays; the
    fiber's length delays both alike. At the assumed 1 us it is 0.115 of an 8.68 us bit -- inside
    the ~0.25-0.4 bit a 16x-oversampling receiver tolerates; the typical 26 ns is 0.003."""
    assert F.uart_bit_fraction() < 0.25
    assert (F.PWD_TYP_RANGE[1] * F.BAUD) < 0.01


# -------------------------------------------------------------------- the senses on the sheets

def _unit_io(graph, ref, net):
    """For the 74HC14 unit whose input is `net`: its output net."""
    pins = [p for p in graph.comp_pins[ref] if graph.pin_net[(ref, p)] == net
            and graph.pin_type[(ref, p)] == "input"]
    assert len(pins) == 1, (ref, net, pins)
    unit = graph.pin_unit[(ref, pins[0])]
    outs = [graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]
            if graph.pin_unit[(ref, p)] == unit and graph.pin_type[(ref, p)] == "output"]
    assert len(outs) == 1, outs
    return outs[0]


INVERTING_LIBS = {"74xx:74HC14": True, "74xx:74HCT14": True, "74xx:74HC04": True, "74xx:74HCT04": True,
                  "74xx:74HC244": False, "74xx:74LVC1G17": False, "74xx:74HC125": False}


def witness_light(graph, witness_level):
    """Lit or dark for a WITNESS_OUT level: through the gate the SHEET puts on WITNESS_OUT (its
    sense read from its symbol: an inverter or a buffer), into the low-side switch's gate, which
    sinks the LED."""
    on_wo = [r for r, _p in graph.net_pins["WITNESS_OUT"] if graph.lib_id[r] in INVERTING_LIBS]
    assert len(on_wo) == 1, on_wo
    inverting = INVERTING_LIBS[graph.lib_id[on_wo[0]]]
    gate = _unit_io(graph, on_wo[0], "WITNESS_OUT")
    fets = [r for r, _p in graph.net_pins[gate] if graph.lib_id[r] == "Transistor_FET:Q_NMOS_GSD"]
    assert len(fets) == 1 and graph.pin_net[(fets[0], "1")] == gate, fets
    assert graph.pin_net[(fets[0], "3")] == "WIT_LED_K" and graph.pin_net[(fets[0], "2")] == "GND"
    gate_level = (not witness_level) if inverting else witness_level
    return "lit" if gate_level else "dark"


def test_the_witness_is_lit_only_when_armed_and_idle(graph):
    """WITNESS_OUT LOW is armed and idle (spec Sec.2.2) -> lit; HIGH is a dose, a fault or the
    config frame -> dark. With +5V gone nothing can light the LED, so off is dark too: every state
    but 'armed, idle' is dark at the far receiver."""
    assert witness_light(graph, False) == "lit"
    assert witness_light(graph, True) == "dark"


def test_the_witness_sense_check_sees_a_non_inverting_stage(graph):
    """NEGATIVE CONTROL (fix round 1, M-6: the sheet, not a flag): the graph with U205 swapped for
    a non-inverting buffer symbol. A dose would then light the fiber and an idle box go dark --
    'off' and 'armed, idle' indistinguishable. The check must say so."""
    import copy
    g = copy.deepcopy(graph)
    on_wo = [r for r, _p in g.net_pins["WITNESS_OUT"] if g.lib_id[r] == "74xx:74HC14"]
    g.lib_id[on_wo[0]] = "74xx:74HC244"
    assert witness_light(g, False) == "dark"
    assert witness_light(g, True) == "lit"


def test_the_reward_command_is_lit(graph):
    """Lit -> the receiver sinks REWARD_IN_RAW -> R218/C214 carry it to REWARD_IN_FILT -> the
    inverting Schmitt drives REWARD_IN HIGH, a command (spec Sec.2.2.1's sense, unchanged). So
    dark -- no fiber, a cut fiber, the far end off -- is no command."""
    on_filt = [r for r, _p in graph.net_pins["REWARD_IN_FILT"] if graph.lib_id[r] == "74xx:74HC14"]
    assert _unit_io(graph, on_filt[0], "REWARD_IN_FILT") == "REWARD_IN"


@pytest.mark.parametrize("gate", ["WIT_TX_ON", "STAT_TX_ON"])
def test_each_led_switch_has_a_gate_pull_down(graph, gate):
    """With its driver unpowered or unseated, each switch's gate is held off by <= 100k to GND,
    so the LED is dark (AO3400A VGS(th) >= 0.65 V; a CMOS input leaks <= 1 uA, 0.1 V on 100k)."""
    pulls = [r for r, _p in graph.net_pins[gate] if graph.lib_id[r] == "Device:R"
             and {graph.pin_net[(r, p)] for p in graph.comp_pins[r]} == {gate, "GND"}]
    assert len(pulls) == 1, pulls


def test_the_links_meet_every_worst_case_check():
    """The bench's 'every check' test, for fiber: each figure above at once."""
    lo, hi = F.led_current_window()
    bad = []
    if not (F.IF_RATED <= lo and hi <= F.IF_DC_MAX):
        bad.append(f"LED window {lo:.4f}-{hi:.4f} A")
    if F.loss_budget_db() <= 0 or F.overdrive_margin_db() < 0:
        bad.append("optical budget")
    if F.r19_dark_volts() < F.HC14_VT_PLUS_MAX + 0.15 or F.r19_lit_amps() > F.IOL_TEST:
        bad.append("R19")
    if F.uart_bit_fraction() >= 0.25:
        bad.append("UART")
    if not (F.VCC_RX[0] <= F.V5_MIN and F.V5_MAX <= F.VCC_RX[1]):
        bad.append("+5V window")
    assert not bad, bad


# ------------------------------------------- the lit-width filter (fix round 1, I-2; R-L94)
# A timed model, not SPICE: one RC into a Schmitt, solved exactly at every corner
# (fiber_links.lit_pulse_reaches_schmitt / command_detected). U20's monostable counts any input
# pulse, so whatever reaches U205 is a queued dose.

def filter_faults(graph):
    """The filter as the sheet draws it: REWARD_IN_RAW -> one resistor -> REWARD_IN_FILT, one
    capacitor to GND, and the Schmitt's input on REWARD_IN_FILT, nothing else on that net."""
    bad = []
    on = graph.net_pins.get("REWARD_IN_FILT", [])
    kinds = sorted(graph.lib_id[r] for r, _p in on)
    if kinds != ["74xx:74HC14", "Device:C", "Device:R"]:
        bad.append(f"REWARD_IN_FILT carries {kinds}")
    for r, _p in on:
        nets = {graph.pin_net[(r, q)] for q in graph.comp_pins[r]}
        if graph.lib_id[r] == "Device:R" and nets != {"REWARD_IN_RAW", "REWARD_IN_FILT"}:
            bad.append(f"{r} on {nets}")
        if graph.lib_id[r] == "Device:C" and nets != {"REWARD_IN_FILT", "GND"}:
            bad.append(f"{r} on {nets}")
    if any(graph.lib_id[r] == "74xx:74HC14" for r, _p in graph.net_pins["REWARD_IN_RAW"]):
        bad.append("a Schmitt reads REWARD_IN_RAW directly: the filter is bypassed")
    return bad


def test_the_sheet_has_the_lit_width_filter(graph):
    assert not filter_faults(graph)


def test_the_filter_check_sees_a_bypassed_filter(graph):
    """NEGATIVE CONTROL: U205 unit 1 moved back onto REWARD_IN_RAW (the Part A board)."""
    import copy
    g = copy.deepcopy(graph)
    u = next(r for r, _p in g.net_pins["REWARD_IN_FILT"] if g.lib_id[r] == "74xx:74HC14")
    pin = next(q for q in g.comp_pins[u] if g.pin_net[(u, q)] == "REWARD_IN_FILT")
    g.pin_net[(u, pin)] = "REWARD_IN_RAW"
    g.net_pins["REWARD_IN_FILT"] = [x for x in g.net_pins["REWARD_IN_FILT"] if x != (u, pin)]
    g.net_pins["REWARD_IN_RAW"] = list(g.net_pins["REWARD_IN_RAW"]) + [(u, pin)]
    assert filter_faults(g)


def test_a_50_us_glitch_does_not_queue_a_dose():
    """The controller's requirement: an ISOLATED 50 us lit pulse -- a receiver start-up transient,
    a far end's gate glitch -- never reaches U205, at the worst corner (tau at -1 %/-5 %, the dark level at 4.788 V with full leakage, VT- at its
    maximum). The shortest lit interval that can reach it anywhere is 54.9 us. A TRAIN of short
    pulses (chatter in the receiver's unspecified -40 to -24 dBm band) lit more than about half the
    time walks C214 down through VT- however short each pulse is (re-review 1, m-1): against that,
    the cap, the unplug-first rule and the link budget are the guard, not the filter."""
    assert not F.lit_pulse_reaches_schmitt(F.GLITCH_TEST)
    assert F.filter_rejects_below() == pytest.approx(54.9e-6, abs=0.3e-6)
    assert F.filter_rejects_below() > F.GLITCH_TEST


def test_without_the_filter_a_50_us_glitch_queues_a_dose():
    """NEGATIVE CONTROL: the Part A board (no R218/C214) -- the receiver answers in ~0.1 us and
    the monostable counts it, so the same glitch is a dose."""
    assert F.lit_pulse_reaches_schmitt(F.GLITCH_TEST, r=0)


def test_a_1_nf_filter_passes_the_glitch():
    """NEGATIVE CONTROL: the check sees an undersized capacitor."""
    assert F.lit_pulse_reaches_schmitt(F.GLITCH_TEST, c=1e-9)


def test_a_1_ms_command_queues_a_dose():
    """The minimum command (spec Sec.3.1) reaches U205 at every corner, within 238 us: 4.2x margin.
    The delay's spread across corners (55-238 us) sits inside the witness's +-1 ms budget."""
    assert F.command_detected(F.COMMAND_MIN)
    assert F.filter_detects_within() < F.COMMAND_MIN / 4
    assert F.filter_detects_within() < 1e-3


def test_an_oversized_filter_loses_a_1_ms_command():
    """NEGATIVE CONTROL: 100 nF would swallow the shortest legal command."""
    assert not F.command_detected(F.COMMAND_MIN, c=100e-9)


def test_the_filter_releases_well_inside_the_5_ms_gap():
    """After the light ends, C214 climbs back through R19 + R218 past VT+ max within 0.21 ms, so
    two commands 5 ms apart stay two edges."""
    assert F.filter_releases_within() < 0.25e-3


# ------------------------------------------------------------------ POR (fix round 1, I-3)

def test_por_is_27_to_58_ms():
    """R54 x C60 into U30 (SN74HCT14, VT+ 1.2-2.1 V): about 27-58 ms from an instant +5V. The old
    "~75-80 ms" assumed a mid-rail threshold."""
    lo, hi = F.por_window()
    assert 25e-3 < lo < 28e-3 and 55e-3 < hi < 60e-3


def test_a_mid_rail_threshold_gives_the_old_figure():
    """NEGATIVE CONTROL: at VT+ = V/2 the same RC gives ~69 ms -- outside the window above, so the
    test would see the old assumption."""
    import math
    t = F.POR_R * F.POR_C * math.log(2)
    lo, hi = F.por_window()
    assert not lo <= t <= hi


# -------------------------------------------- the install pass and the heat (fix round 1, I-4)

def test_the_install_pass_leaves_room_for_ageing():
    """A new link must show >= -22.5 dBm: the receiver's -24 dBm floor plus the 1.5 dB ageing
    allowance. At the contract's own corner (100 m, 2 matings) 0.85 dB is left beyond ageing."""
    assert F.INSTALL_PASS_DBM == pytest.approx(-22.5)
    assert F.contract_corner_margin_db() == pytest.approx(0.85, abs=0.01)


def test_the_witness_link_adds_about_0_8_w():
    assert sum(F.added_heat_watts().values()) == pytest.approx(0.80, abs=0.03)


# ---------------------------------------- the ready and resync rules (fix round 2, I-7; R-L95)
# "Lit" on the witness is LOW on the old line. A peer reads two thresholds off it: "ready" (lit >
# READY_LIT) and "the queue is empty" (lit > RESYNC_LIT). Re-review 1 I-7: the gap between queued
# doses is the inhibit PLUS the next dose's onset, and a still rotor keeps the line lit until v = 96.

def test_the_gap_figures_are_the_decoders():
    """fiber_links derives the gap from the same clock and preset the decoder publishes
    (wl_juicer/witness.py; tests/test_step_clock.py ties those to the sheet)."""
    from wl_juicer import witness
    assert 1 / F.STEP_PERIOD == pytest.approx(witness.STEP_CLOCK_HZ, rel=1e-9)
    assert F.INHIBIT_STEPS == (witness.DOSE_GAP_STEPS - 0.5, witness.DOSE_GAP_STEPS + 0.5)


def test_the_longest_lit_gap_with_doses_queued():
    """Rotor in step: 34.5 + 1 + 1 steps, 54.2 ms. Still rotor: 34.5 + 1 + 96 steps, 194.9 ms.
    Both with the 82 us a start waits for a request it meets (Step 9t fix round 2)."""
    assert F.longest_lit_gap_in_step() == pytest.approx(54.16e-3, abs=0.01e-3)
    assert F.longest_lit_gap_stalled() == pytest.approx(194.91e-3, abs=0.01e-3)


def test_ready_clears_the_in_step_gap_with_margin():
    """Ready = lit > 60 ms: 4.8 ms over the in-step bound after a reader's 1 ms timestamps; and
    far over the 20.4 ms configuration pulses."""
    assert F.ready_margin() > 4e-3
    assert F.READY_LIT > F.CFG_PULSE_MAX + F.READER_RESOLUTION


def test_the_fix_round_1_ready_rule_does_not_clear_the_gap():
    """NEGATIVE CONTROL: the 55 ms rule of fix round 1, against the inhibit plus the onset with a
    reader's 1 ms, leaves no margin: a queue-drain gap could read 'ready'."""
    assert 55e-3 - F.longest_lit_gap_in_step() - F.READER_RESOLUTION < 0


def test_ready_can_show_during_a_stalled_start():
    """Stated, not hidden: a still rotor keeps the line lit past READY_LIT while doses are owed.
    So 'ready' must never zero a peer's outstanding count (draft Sec.6, Sec.9)."""
    assert F.longest_lit_gap_stalled() > F.READY_LIT


def test_the_resync_rule_clears_the_stalled_start():
    """Queue empty = lit > 350 ms: 154.1 ms over the longest lit run with a dose owed (a stalled
    start, 194.9 ms) after a reader's 1 ms. It was 29.3 ms while a re-arm could hold doses (319.7
    ms, until Step 9t); 350 ms stays, since the peers agreed it."""
    assert F.resync_margin() == pytest.approx(154.09e-3, abs=0.01e-3)
    assert F.RESYNC_LIT - F.longest_lit_gap_stalled() - F.READER_RESOLUTION > 4e-3


def test_a_resync_at_the_ready_threshold_would_fire_during_a_stall():
    """NEGATIVE CONTROL: resyncing on READY_LIT would zero the count while a still rotor owes doses."""
    assert F.READY_LIT - F.longest_lit_gap_stalled() - F.READER_RESOLUTION < 0


# ---------------------------------- when the resync timer starts (fix round 3; re-review 2, I-8)
# Queue empty = lit > RESYNC_LIT (350 ms since fix round 5) since the LATER of the last dark and
# the last request sent.

def test_a_request_into_an_idle_box_goes_dark_inside_the_bound():
    """From the request: the filter (<= 0.238 ms), the edge path (<= 0.1 ms assumed), then 1 + 1
    steps in step (3.3 ms) or 1 + 96 steps stalled (144.0 ms)."""
    assert F.longest_lit_after_request(stalled=False) == pytest.approx(3.30e-3, abs=0.02e-3)
    assert F.longest_lit_after_request(stalled=True) == pytest.approx(144.0e-3, abs=0.1e-3)


def test_200_ms_still_holds_counted_from_the_later_event():
    """The longest lit interval with a dose owed, counted from the later of the last dark and the
    last request, is the queued-dose stall (194.9 ms): at fix round 3, and again since Step 9t. In
    between it was the re-arm with doses held (319.7 ms), which 200 ms did not clear."""
    assert F.longest_lit_with_a_dose_owed() == pytest.approx(F.longest_lit_gap_stalled())
    assert F.longest_lit_with_a_dose_owed() < 200e-3 < F.longest_lit_after_rearm_held()
    assert F.RESYNC_LIT - F.longest_lit_with_a_dose_owed() - F.READER_RESOLUTION > 29e-3


@pytest.mark.parametrize("stalled", [False, True])
def test_the_rule_never_fires_while_a_request_is_owed(stalled):
    """A request at any moment, 0-1000 ms into an idle lit box, in 0.5 ms steps: the timer counted
    from the later event never expires before the dose's dark."""
    fired = [k / 2 for k in range(2001) if F.resync_fires_while_owed(k / 2 * 1e-3, stalled)]
    assert not fired, fired[:5]


@pytest.mark.parametrize("stalled, bound", [(False, 54.2e-3), (True, 194.9e-3)])
def test_a_request_inside_the_inhibit_waits_for_it(stalled, bound):
    """Re-review 3, r3-1: a request 10 ms after the last dark cannot start its dose until the
    re-trigger inhibit ends (<= 51.1 ms), so the line goes dark at the queued-dose bound from the
    last dark -- not 10 ms + the request's own bound, which the board cannot produce. After the
    inhibit, the request's own bound governs again."""
    assert F.dark_after_request(10e-3, stalled) == pytest.approx(bound, abs=0.1e-3)
    assert F.dark_after_request(10e-3, stalled) > 10e-3 + F.longest_lit_after_request(stalled)
    late = 300e-3
    assert F.dark_after_request(late, stalled) == late + F.longest_lit_after_request(stalled)
    # the sweep's first 51 ms now model it, and the rule still never fires while a dose is owed
    assert not any(F.resync_fires_while_owed(k / 10 * 1e-3, stalled) for k in range(0, 520))


def test_a_last_dark_timer_writes_off_a_stalled_start():
    """NEGATIVE CONTROL (the reviewer's case 2, moved to 350 ms): a request 250 ms into an idle box
    whose rotor stalls. Counted from the last dark only, the timer fires ~44 ms before the dark."""
    assert F.resync_fires_while_owed(250e-3, stalled=True, timer="dark")
    assert not F.resync_fires_while_owed(250e-3, stalled=True, timer="later")


def test_a_last_dark_timer_writes_off_a_healthy_request_at_348_ms():
    """NEGATIVE CONTROL (the reviewer's case 1, moved to 350 ms): a healthy request at 348 ms. The
    line stays lit 3.3 ms more, so a last-dark timer crosses 350 ms before the dark; the rule's
    does not."""
    assert F.resync_fires_while_owed(348e-3, stalled=False, timer="dark")
    assert not F.resync_fires_while_owed(348e-3, stalled=False, timer="later")


# ------------------------------------------ "ready" never shows before ARM (Step 9t)

def test_ready_shows_only_after_arm():
    """A request before ARM is discarded since Step 9t, so the 60 ms rule must not pass inside the
    frame's lit terminator. The control is the 100 ms terminator it had: ready 40 ms early."""
    assert F.arm_after_lit() == pytest.approx(52.5e-3, abs=0.05e-3)
    assert F.ready_after_arm_margin() == pytest.approx(6.5e-3, abs=0.05e-3)
    assert F.READY_LIT < F.CFG_TERMINATOR_BEFORE_9T


def test_the_margin_is_the_firmwares_own_terminator():
    """The figures above are only true of the terminator the firmware plays, so read it from the C and
    the Python policy. The slowest clock is the one clock.c states."""
    root = Path(__file__).resolve().parents[1]
    core = (root / "firmware/core/wlj_core.h").read_text()
    c_ms = int(re.search(r"#define\s+WLJ_CONFIG_TERMINATOR_MS\s+(\d+)u", core).group(1))
    assert c_ms == supervisor.CONFIG_TERMINATOR_MS == pytest.approx(F.CFG_TERMINATOR * 1e3)
    clock = (root / "firmware/platform/g030/clock.c").read_text()
    slow = float(re.search(r"and -([\d.]+) / \+[\d.]+ % over -40-85 C", clock).group(1))
    assert F.HSI16_SLOWEST == pytest.approx(1 - slow / 100)


# ---------------------- the re-arm with doses held (fix round 5; the peer-fix review, I-9)
# HISTORY since Step 9t: a stop empties the queue, so no box holds doses at a re-arm. These keep the
# bound RESYNC_LIT was sized on, and the reader's behaviour against it.

def test_the_rearm_with_doses_held_is_lit_243_7_to_319_7_ms():
    """The lit run starts at the frame's terminator, not at ARM: 100 ms (176 ms stretched by a
    stalled tick) + 143.7 ms to a stalled first dose's forced rise."""
    assert F.longest_lit_after_rearm_held(stretched=False) == pytest.approx(243.7e-3, abs=0.1e-3)
    assert F.longest_lit_after_rearm_held() == pytest.approx(319.7e-3, abs=0.1e-3)


def _rearm_with_three_held():
    """A disarm from 1.0 s to 3.0 s with three requests sent in its first half-second; a
    terminator stretched to 176 ms; the first held dose stalls, forced dark 143.7 ms after ARM."""
    dark_at = 3.0 + F.longest_lit_after_rearm_held()
    return [(1.0, 3.0), (dark_at, dark_at + 2.0)], [1.1, 1.2, 1.3], dark_at


def test_350_ms_writes_nothing_off_before_the_held_dose_goes_dark():
    dark, wanted, dark_at = _rearm_with_three_held()
    r = F.run_reader(dark, wanted, end=6.0)
    assert r["sent"] == wanted
    assert not [e for e in r["log"] if e[1] < dark_at], r["log"]


def test_200_ms_writes_off_a_held_stalled_rearm():
    """NEGATIVE CONTROL: fix round 4's 200 ms resyncs inside the stretched terminator's lit run and
    writes off three doses still held, with no stop."""
    dark, wanted, dark_at = _rearm_with_three_held()
    r = F.run_reader(dark, wanted, end=6.0, resync_lit=0.2)
    assert ("unwitnessed", 3.2, 3) in r["log"] and 3.2 < dark_at


# ------------------------------ the counting rule (fix round 4; wl-touchtrain's review, I-1)
# Rule 4 as rewritten: at a resync, a count above zero is a legitimate loss only if it is no higher
# than the lowest the count has been since the end of the last dark interval that was not a dose
# and is at least min_dose long. Otherwise the reader stops until the session is reset.
from wl_juicer import supervisor  # noqa: E402
from wl_juicer.supervisor import config_frame  # noqa: E402
from wl_juicer.witness import (ConfigAnnouncement, Dose, JuicerConfig, Transition,  # noqa: E402
                               decode)

CFG = JuicerConfig(revolutions_per_dose=1, revolution_period_ms=300.0, ul_per_dose=50.0,
                   air_sensor_fitted=True, float_switch_fitted=True)
DOSE = 200 * F.STEP_PERIOD                    # 296.3 ms at the board's clock
ONSET = F.longest_lit_after_request(stalled=False)
GAP = F.longest_lit_gap_in_step()
N = 15                                        # the most requests a stuck-lit witness lets through


def healthy(requests, free_from=0.0):
    """A healthy, armed box's witness for these requests: each dose starts at the later of its
    request's onset and the previous dose's end plus the inhibit gap."""
    dark, prev = [], free_from - GAP
    for r in requests:
        a = max(r + ONSET, prev + GAP)
        dark.append((a, a + DOSE))
        prev = a + DOSE
    return dark


def frame_dark(t0, replay=False):
    """A configuration frame's dark segments from t0 (s), from supervisor.config_frame, and the
    instant its 100 ms lit terminator ends. replay: the first frame after a power-up, which plays
    again after its terminator (F-R14)."""
    segs, t = [], t0
    for _ in range(2 if replay else 1):
        for level, ms in config_frame(CFG, policy_generation=1):
            if level:
                segs.append((t, t + ms / 1e3))
            t += ms / 1e3
    return segs, t


def merge(*parts):
    """Dark segments joined where one ends as the next begins."""
    out = []
    for a, b in sorted(s for p in parts for s in p):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def test_the_draft_and_the_model_state_one_n():
    assert F.MAX_OUTSTANDING == N <= 15


def test_a_healthy_box_never_stops_the_reader():
    """15 requests 10 ms apart, then more: the 16th waits for a dose (rule 3), every dose is
    witnessed, and the resync finds nothing outstanding."""
    wanted = [1 + 0.01 * k for k in range(15)] + [8.0, 8.4, 9.0]
    r = F.run_reader(healthy(wanted), wanted, end=12.0)
    assert r["stopped"] is None and r["count"] == 0 and len(r["sent"]) == 18
    assert not [e for e in r["log"] if e[0] in ("unwitnessed", "anomaly")]


@pytest.mark.parametrize("pace", [0.006, 0.05, 0.199, 0.349, 0.351, 1.0, 5.0])
def test_a_stuck_lit_witness_stops_the_reader_within_n_requests(pace):
    """Q201 stuck on: always lit, no dose ever witnessed. The reader stops after at most 15
    requests, and after the first if its requests are more than RESYNC_LIT (350 ms) apart."""
    wanted = [1 + pace * k for k in range(1000)]
    r = F.run_reader([], wanted, end=wanted[-1] + 1)
    assert r["stopped"] is not None and len(r["sent"]) <= N
    if pace > F.RESYNC_LIT:
        assert len(r["sent"]) == 1
    assert r["log"][-1][0] == "anomaly"


@pytest.mark.parametrize("owed", [0, 1, 7, 14, 15])
@pytest.mark.parametrize("pace", [0.01, 0.15, 1.0])
def test_a_witness_that_sticks_lit_as_a_fault_ends_still_stops_within_n(owed, pace):
    """The worst start: Q201 fails as a fault's dark ends, with `owed` requests outstanding (the
    fault explains them). After the failure the reader still sends at most 15."""
    first = [0.5 + 0.01 * k for k in range(owed)]
    fault_end = 5.0
    wanted = first + [fault_end + 0.05 + pace * k for k in range(200)]
    r = F.run_reader([(0.6, fault_end)], wanted, end=wanted[-1] + 1)
    after = [t for t in r["sent"] if t > fault_end]
    assert r["stopped"] is not None and len(after) <= N, (len(after), r["log"])


def test_the_lowest_count_clause_is_what_holds_n():
    """NEGATIVE CONTROL: a disarm (which holds the queue; a dose fault does not, C-1) leaves 5
    held; they are delivered and witnessed at the re-arm; then Q201 sticks on. With the allowance
    left at the disarm's 5 (never lowered), a reader sending 5, pausing and
    sending again gets 20 unwitnessed requests through; with the rule it stops at 5."""
    held = [0.5 + 0.01 * k for k in range(5)]
    frame, armed = frame_dark(5.0)
    drain = healthy([armed] * 5, free_from=armed)
    stuck_from = drain[-1][1]
    wanted = ([stuck_from + 0.15 * (k + 1) for k in range(5)]
              + [stuck_from + 2 + 0.15 * k for k in range(100)])
    dark = merge([(0.6, 5.0)], frame, drain)
    rule = F.run_reader(dark, held + wanted, end=60)
    control = F.run_reader(dark, held + wanted, end=60, rule="unlowered")
    assert len([t for t in rule["sent"] if t > stuck_from]) == 5
    assert len([t for t in control["sent"] if t > stuck_from]) > N


def test_fix_round_3s_rule_never_stops_a_stuck_lit_witness():
    """NEGATIVE CONTROL: zeroing the count at every resync, 1000 requests 1 s apart all go out."""
    wanted = [1.0 + k for k in range(1000)]
    r = F.run_reader([], wanted, end=1002, rule="zero")
    assert r["stopped"] is None and len(r["sent"]) == 1000


def _stall_then_prime(onset):
    """Three requests; the first dose's fall is blocked (a stall at its start, onset 144 ms, or GL
    refusing a dose in step, onset 3.3 ms), so it faults, and the other two run under the same dark
    until PRIME at 3 s; the box re-announces and re-arms with nothing held. All three are
    unwitnessed. That was a stall's case until Step 9p (C-1: the queue did not hold); since the hold a
    stall holds the other two for the re-arm (`_stall_held_then_prime`). It stays as the largest
    write-off rule 4 must explain without stopping."""
    wanted = [1.0, 1.2, 1.3]
    frame, armed = frame_dark(3.0)
    dark = merge([(1.0 + onset, 3.0)], frame)
    return dark, wanted, 3


def _stall_held_then_prime():
    """Step 9p, the stall hold: the same three requests and a stall at the first dose's start. The
    stall closes the ARM gate, so the other two are HELD; PRIME at 3 s, the frame, the re-arm, and the
    two held doses then run, witnessed. One is unwitnessed (review 1, I-2)."""
    wanted = [1.0, 1.2, 1.3]
    frame, armed = frame_dark(3.0)
    dark = merge([(1.0 + F.longest_lit_after_request(stalled=True), 3.0)], frame,
                 healthy([armed, armed], free_from=armed))
    return dark, wanted, 1


def _disarm_mid_dose():
    """A dose in flight when ARM falls (a DIP change, the float), one request held."""
    wanted = [1.0, 1.1]
    frame, armed = frame_dark(1.2)
    dark = merge([(1.0 + ONSET, 1.2)], frame, healthy([armed], free_from=armed))
    return dark, wanted, 1


def _power_loss():
    """Two queued, the box loses power at 1.1 s; a request while it is off is lost too (rule 3
    lets it out because the line has been dark under T_fault). Power-up is disarmed; its first
    frame replays after its terminator (F-R14)."""
    wanted = [1.0, 1.01, 1.3]
    frame, armed = frame_dark(3.1, replay=True)
    dark = merge([(1.0 + ONSET, 3.1)], frame)
    return dark, wanted, 3


def _bridged_onto_a_gate_closure():
    """A request queued during a 150 ms gate closure: its dose starts 0.5 ms after ARM returns,
    and the run, under T_fault, is a BridgedHigh, never a dose (spec Sec.2.2)."""
    return [(1.0, 1.15), (1.1505, 1.1505 + DOSE)], [1.05], 1


def _two_doses_bridged_by_a_late_fall():
    """N = 1, a first pulse that rose late, 30 ms of lit before the second: one bridged run."""
    return [(1.0, 1.17), (1.20, 1.20 + DOSE)], [0.9, 0.91], 2


def _record_starts_in_the_power_up():
    """The record begins inside the box's power-up dark, and the reader sends inside POR."""
    frame, armed = frame_dark(0.5, replay=True)
    return merge([(0.0, 0.5)], frame), [0.01], 1


def _a_frame_with_nothing_lost():
    """A disarm and re-arm with a request held through it: delivered, nothing lost."""
    frame, armed = frame_dark(1.0)
    return merge(frame, healthy([armed], free_from=armed)), [1.3], 0


EXPLAINED = {
    "stall at the start": lambda: _stall_then_prime(F.longest_lit_after_request(stalled=True)),
    "stall at the start, held": _stall_held_then_prime,
    "GL refuses a dose": lambda: _stall_then_prime(ONSET),
    "disarm mid-dose": _disarm_mid_dose,
    "power loss and POR": _power_loss,
    "bridged onto a gate closure": _bridged_onto_a_gate_closure,
    "two doses bridged": _two_doses_bridged_by_a_late_fall,
    "record starts dark": _record_starts_in_the_power_up,
    "a frame, nothing lost": _a_frame_with_nothing_lost,
}


@pytest.mark.parametrize("case", sorted(EXPLAINED))
def test_every_legitimate_explanation_resyncs_without_a_stop(case):
    dark, wanted, lost = EXPLAINED[case]()
    r = F.run_reader(dark, wanted, end=dark[-1][1] + 2,
                     record_starts_dark=case == "record starts dark")
    assert r["stopped"] is None and r["count"] == 0 and r["sent"] == wanted, r["log"]
    written_off = sum(e[2] for e in r["log"] if e[0] == "unwitnessed")
    assert written_off == lost, r["log"]


@pytest.mark.parametrize("case", sorted(c for c in EXPLAINED if c != "a frame, nothing lost"))
def test_with_no_explanations_every_case_false_stops(case):
    """NEGATIVE CONTROL: a rule that stops at any count above zero stops on each of them."""
    dark, wanted, _ = EXPLAINED[case]()
    r = F.run_reader(dark, wanted, end=dark[-1][1] + 2, rule="strict",
                     record_starts_dark=case == "record starts dark")
    assert r["stopped"] is not None


def test_a_silent_drop_stops_the_reader():
    """A request the box never queued (dropped at a full queue it shares with stray commands), on
    an otherwise healthy line: no dark explains it."""
    wanted = [1.0, 1.01]
    r = F.run_reader(healthy(wanted[:1]), wanted, end=5)
    assert r["stopped"] is not None and r["log"][-1] == ("anomaly", r["stopped"], 1)


def test_rule_3_refuses_while_the_witness_has_been_dark_for_t_fault():
    """C-1: after a dose fault the box goes on starting doses with the line dark. A reader that sees
    the witness sends nothing once it has been dark T_fault or longer."""
    wanted = [1.0] + [1.6 + 0.4 * k for k in range(40)]
    r = F.run_reader([(1.0 + ONSET, 30.0)], wanted, end=31)
    assert r["sent"] == [1.0]


def test_without_the_dark_stop_a_reader_sends_into_a_fault():
    """NEGATIVE CONTROL: without rule 3's dark clause it sends until 15 are outstanding, every one
    commanded into the jam or delivered unwitnessed."""
    wanted = [1.0] + [1.6 + 0.4 * k for k in range(40)]
    r = F.run_reader([(1.0 + ONSET, 30.0)], wanted, end=31, dark_stop=False)
    assert len(r["sent"]) == N


def test_a_short_dark_explains_nothing():
    """A dark shorter than min_dose (a ShortHigh) is no dose the box made, and explains no loss."""
    wanted = [1.0, 1.01]
    dark = merge(healthy(wanted[:1]), [(2.0, 2.05)])
    r = F.run_reader(dark, wanted, end=5)
    assert r["stopped"] is not None


def test_a_dose_with_nothing_outstanding_is_logged_not_counted():
    r = F.run_reader(healthy([1.0]), [], end=3)
    assert r["count"] == 0 and r["log"] == [("unrequested", 1.0 + ONSET + DOSE)]


# ------------------------------ pacing by time on the chair rig (fix round 4; wl-xcon's F1)

@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_wl_xcons_pace_holds_at_every_preset(n):
    """0.052 + 0.300 n s is over the longest healthy dose cycle, 52.9 ms + 296.3 n ms."""
    assert F.dose_cycle_max(n) == pytest.approx(0.0529 + 0.29630 * n, abs=0.2e-3)
    assert F.wlxcon_pace_margin(n) > 2.5e-3


def test_the_stalled_start_does_not_lengthen_the_cycle():
    """The stalled start's lit gap (194.9 ms) is the witness's delay inside DOSE_ACTIVE, not an
    addition to it: the cycle counts commanded steps."""
    assert F.longest_lit_gap_stalled() < F.dose_cycle_max(1)


def test_a_pace_on_the_nominal_300_ms_without_the_gap_fails():
    """NEGATIVE CONTROL: 0.300 n alone, without the inhibit, is under the cycle at every preset."""
    assert all(0.300 * n < F.dose_cycle_max(n) for n in (1, 2, 3, 4))


# -------------------------------------- the arm on the witness record (fix round 4; wl-xcon's F5)

def _record(after):
    """A witness record: 500 ms of armed-idle baseline, a 1-revolution frame, then `after`: a list
    of (level, ms) from the terminator's end. Returns (transitions, terminator_start_ms, end)."""
    segs = [(0, 500.0)] + config_frame(CFG, policy_generation=1) + after
    tr, t, term = [], 0.0, None
    for i, (level, ms) in enumerate(segs):
        if not tr or tr[-1].level != level:
            tr.append(Transition(t, level))
        if i == len(segs) - len(after) - 1:
            term = t
        t += ms
    return tr, term, t


def _armed_by_the_witness(tr, term, end):
    """The witness route: the box armed at the end of this frame if the lit run that starts at its
    terminator lasts more than ARM_LIT (200 ms, its own threshold), or the next dark decodes as a
    Dose."""
    nxt = next((x.t_ms for x in tr if x.t_ms > term and x.level == 1), end)
    if (nxt - term) / 1e3 > F.ARM_LIT:
        return True
    return any(isinstance(e, Dose) and e.onset_ms == nxt for e in decode(tr, CFG, end))


ARMED_IDLE = [(0, 2000.0)]
NOT_ARMED = [(1, 2000.0)]                                     # cfg_idle: back to dark
ARMED_INTO_A_QUEUE = [(0, 1.0 + ONSET * 1e3), (1, DOSE * 1e3), (0, 1000.0)]


def test_the_arm_has_no_edge_on_the_witness():
    """The terminator is lit, and the arm continues it: no transition at the arm (terminator start
    + 50 ms) when it arms idle, and all three are identical until the terminator ends."""
    recs = [_record(a) for a in (ARMED_IDLE, NOT_ARMED, ARMED_INTO_A_QUEUE)]
    term = recs[0][1]
    assert all(r[1] == term for r in recs)
    prefix = [x for x in recs[0][0] if x.t_ms < term + F.CFG_TERMINATOR * 1e3]
    for tr, _, _ in recs:
        assert [x for x in tr if x.t_ms < term + F.CFG_TERMINATOR * 1e3] == prefix
    assert not [x for x in recs[0][0] if term < x.t_ms]


def test_the_witness_route_tells_an_arm_from_none():
    assert _armed_by_the_witness(*_record(ARMED_IDLE))
    assert _armed_by_the_witness(*_record(ARMED_INTO_A_QUEUE))
    assert not _armed_by_the_witness(*_record(NOT_ARMED))
    assert F.disarmed_lit_max() < F.ARM_LIT


def test_the_first_lit_edge_after_the_announcement_is_no_arm():
    """NEGATIVE CONTROL (wl-xcon's suggestion): the first lit edge after the announcement's time is
    its own second preamble pulse, and the first after the frame's tail, the terminator's start, is
    there too when the box does not arm."""
    for after in (ARMED_IDLE, NOT_ARMED):
        tr, term, end = _record(after)
        ann = next(e for e in decode(tr, CFG, end) if isinstance(e, ConfigAnnouncement))
        first = next(x.t_ms for x in tr if x.t_ms > ann.t_ms and x.level == 0)
        assert first == pytest.approx(ann.t_ms + 40.0)
        assert any(x.t_ms == term and x.level == 0 for x in tr)


# ------------------------------------ the draft's Step 9r rules (the peers' reviews of d0b9144)

import hashlib  # noqa: E402
import re  # noqa: E402

DRAFT = REPO_ROOT / "docs" / "fiber-interface-draft.md"
WELFARE = REPO_ROOT / "docs" / "fiber-welfare-review.md"


def _flat(path):
    """One line of text, without the block quotes' leading '>'."""
    return re.sub(r"\s+", " ", re.sub(r"(?m)^> ?", "", path.read_text(encoding="utf-8")))


def test_a_lit_fiber_reads_low_only_with_room_under_v_il():
    """VOL is given only at 8 mA (0.5 V). An LVC541 (V_IL 0.8 V) keeps the 0.15 V guard; an MCP2221A
    (0.2 VDD) at 3.135 V does not: 0.127 V. At wl-touchtrain's 3.2505 V it has 0.1 mV over it."""
    assert 0.8 - F.VOL_MAX >= 0.15
    assert 0.2 * 3.135 - F.VOL_MAX == pytest.approx(0.127, abs=5e-4) and 0.127 < 0.15
    assert 0.15 < 0.2 * 3.2505 - F.VOL_MAX < 0.1502
    assert "0.127 V over VOL" in _flat(DRAFT)


def test_the_gate_pull_down_is_sized_by_leakage():
    """wl-touchtrain's 7.6 uA into 100k passes the AO3400A's 0.65 V minimum threshold; 47k does not."""
    assert 7.6e-6 * 100e3 > 0.65 > 0.40 > 7.6e-6 * 47e3
    text = _flat(DRAFT)
    assert "Size the gate pull-down by leakage" in text
    assert "pull the gate to GND with ≤ 100 kΩ" not in text


def test_the_peers_own_leakage_bounds():
    """Sec.2.2's rule with each peer's leakage counted: 3.83k (257 uA) and 942 ohm (260 uA)."""
    assert (3.135 - 2.0 - 0.15) / 257e-6 == pytest.approx(3830, abs=5)
    assert (3.135 - 2.74 - 0.15) / 260e-6 == pytest.approx(942, abs=1)
    for v, leak, dark in ((3.135, 255e-6, 2.568), (3.235, 255e-6, 2.668),
                          (3.135, 257e-6, 2.564), (3.235, 257e-6, 2.664)):
        assert v - leak * 2200 * 1.01 == pytest.approx(dark, abs=1e-3)
        assert f"{dark:.3f} V" in _flat(DRAFT)


def test_a_status_fiber_in_the_witness_receiver_is_never_ready_and_never_a_dose():
    """Swapped at the far end. The longest lit run in an 8N1 line is a start bit and eight 0 bits,
    78 us: over a full line the witness reader sees one dark, bridged across every lit bit, so it
    counts no dose. CONTROL: a real dose after real light is counted."""
    nine_bits = 9 / F.BAUD
    assert nine_bits == pytest.approx(78e-6, abs=1e-6) and nine_bits < F.BRIDGE_LIT < F.READY_LIT
    dark, t = [], 1.0
    for _ in range(3):                                    # three lines, a heartbeat apart
        for _ in range(216):
            dark.append((t, t + 1 / F.BAUD))
            t += 10 / F.BAUD
        dark.append((t, t + 0.3))                         # a dose-shaped dark between two lines
        t += 0.3 + nine_bits
    assert not [r for r in F._dark_runs(dark, 0.5, 0.1526) if r[2] == "dose"]
    assert [r[2] for r in F._dark_runs([(1.0, 1.0 + DOSE)], 0.5, 0.1526)] == ["dose"]


def test_a_commanded_dose_with_no_dark_shows_350_ms_after_the_command():
    """Layer B's third report. With a dose owed the line is lit at most 194.9 ms (319.7 ms until
    Step 9t, a re-arm with doses held), so a command still lit 350 ms later, with no dark between, was
    not taken or not witnessed. CONTROL: 190 ms would fire on a healthy stalled start."""
    assert F.longest_lit_with_a_dose_owed() == pytest.approx(0.1949, abs=0.1e-3)
    assert F.longest_lit_with_a_dose_owed() < 0.350 - F.READER_RESOLUTION
    assert F.longest_lit_with_a_dose_owed() > 0.190
    assert "still lit 350 ms later" in _flat(DRAFT)


def test_the_buttons_lit_time_exceeds_the_longest_disarmed_light():
    """The sync box's button gate (decided 2026-12-23, not built): a shortest corner of at least
    200 ms, over the 126 ms a disarmed box can be lit. The agreed draft still asks for more than 176 ms,
    the bound until Step 9t shortened the terminator to 50 ms: stricter, so it still holds. CONTROL: the
    plain terminator is not the bound."""
    assert F.disarmed_lit_max() == pytest.approx(0.126)
    assert F.CFG_TERMINATOR == pytest.approx(0.050) and F.disarmed_lit_max() < 0.176
    assert F.CFG_TERMINATOR < F.disarmed_lit_max() < 0.200
    text = _flat(DRAFT)
    assert "**shortest corner is at least 200 ms**" in text and "It must exceed 176 ms" in text


def test_the_doses_sent_in_a_silent_2500_ms():
    """At one revolution and wl-xcon's pace: sends at 0, 352, ... ms inside 2500 ms: 8."""
    pace = F.wlxcon_pace(1)
    assert len([k for k in range(100) if k * pace < 2.5]) == 8
    assert "up to 8 doses" in _flat(DRAFT)


def test_no_document_still_says_time_pacing_is_enough():
    """The blocking finding. The draft's body and the welfare review say it is not; the only 'enough
    on its own' left in the draft's changelog is marked wrong."""
    draft, welfare = _flat(DRAFT), _flat(WELFARE)
    assert "**Time pacing is not enough on its own**" in draft
    for text in (draft, welfare):
        assert "now enough on its own" not in text.replace("time pacing is now enough on its own; the two "
                                                           "layers", "")   # the PI's Step 9p list, kept
    assert "**That is not enough on its own.**" in welfare


def test_the_welfare_reviews_signature_and_both_re_confirmations_stand():
    """From the signature block to the end of the list he re-confirmed: byte for byte as at d0b9144."""
    raw = WELFARE.read_text(encoding="utf-8")
    signed = raw[raw.index("**Signed by the PI (Jake Westerberg)"):
                 raw.index("### Changes since that re-confirmation, Step 9r")].strip()
    assert hashlib.sha256(signed.encode()).hexdigest() == (
        "699e09b5c1f2938da87e3068fe62a78507c6b6188cc0a35089b0eabed7dfab38")
    text = _flat(WELFARE)
    assert '**Signed by the PI (Jake Westerberg), 2026-12-19: "Sign as written".**' in text
    assert '**Re-confirmed by the PI (Jake Westerberg), 2026-12-19: "Confirm".**' in text
    assert '**Re-confirmed by the PI (Jake Westerberg), 2026-12-23: "Confirm".**' in text
    # the 16 items, byte for byte as he re-confirmed them at 02098ba
    items = raw[raw.index("1. **Pacing by time is not enough on its own on the chair rig.**"):].strip()
    assert hashlib.sha256(items.encode()).hexdigest() == (
        "123f04b4d3e60aeafa5779e64220e9c4b68420fec18bdeb84e6b9a143167a2c9")


# ------------------- the Step 9r rules held as sentences (review 1, finding 6): each one below was
# shown to matter by a wrong edit that no test caught.

SYNC_NOTE = REPO_ROOT / "docs" / "wl-sync-interface-note.md"
SPEC = REPO_ROOT / "docs" / "superpowers" / "specs" / "2026-09-12-wl-juicer-design.md"


def _between(path, start, end):
    text = _flat(path)
    i = text.index(start)
    return text[i:text.index(end, i + len(start))]


def _has(text, *phrases):
    missing = [p for p in phrases if p not in text]
    assert not missing, missing


def test_the_draft_says_when_the_rig_is_not_armed_and_what_ends_each_pause():
    rig = _between(DRAFT, "**Time pacing is not enough on its own**", "**How late the pause is.**")
    _has(rig, "1. the last valid status line reads `armed=0`;",
         "2. **no valid status line for 2500 ms;**",
         "3. **the sync box's report to wl-xcon has stopped.**",
         "**Rewards resume only when no cause is left:**",
         "no valid line for 2500 ms; the sync box's report lost | a valid line reads `armed=1`, with the "
         "report alive |",
         "the dark has ended **and** a valid line reads `armed=1` |",
         "a commanded dose that no dark follows, or a difference in the counts | **staff acknowledge it "
         "after checking the box. `armed=1` never clears it** |",
         "a rise in `ovf` | **staff acknowledge it. `armed=1` never clears it,**")
    pace = _between(DRAFT, "The pace holds only for a pump that is running",
                    "**Time pacing is not enough on its own**")
    _has(pace, "**stop the pacing clock while the box is not armed.**",
         "mark one dose for each count as **uncertain**, never as \"not given\"")


def test_layer_b_fires_when_the_status_line_is_lost_in_both_places():
    """wl-sync's blocking finding: Sec.6 and Sec.12 item 7 must both count the dark after silence."""
    sec6 = _between(DRAFT, "**B: the sync box reports to wl-xcon**", "**Doses held when a session ends**")
    sec12 = _between(DRAFT, "7. **Layer B of §6**", "8. **New, Step 9p: telling a stall")
    _has(sec6, "counted while the last valid status line reads `armed=1`, and also once the line has been "
               "silent for 2500 ms.**", "not built.**", "500 / 800 / 1100 / 1400 ms")
    _has(sec12, "while the last valid line reads `armed=1`, and also once the line has been silent for "
                "2500 ms.**", "say when no valid line has come for 2500 ms", "500 / 800 / 1100 / 1400 ms")
    _has(sec6, "**Compare only at a resync:** lit for more than 350 ms since the later of the last dark and "
               "the last command.", "**the comparison restarts from zero.**",
         "**Report only what no dark explains,**")
    _has(sec12, "compare only at a resync", "report only what none explains")


def test_the_comparison_of_commands_and_doses_recovers_after_a_jam():
    """run_reader is Sec.9 rule 4, which the comparison follows. Two commands: one witnessed, one cut by a
    jam's long dark. At the next resync the difference is written off and nothing stops. CONTROL: the
    same missing dose with no dark at all stops the reader."""
    jam = F.run_reader([(1.01, 1.01 + DOSE), (2.01, 6.0)], [1.0, 2.0], 9.0, 0.5, 0.1526)
    dead = F.run_reader([(1.01, 1.01 + DOSE)], [1.0, 2.0], 9.0, 0.5, 0.1526)
    assert jam["stopped"] is None and dead["stopped"] is not None


def test_held_doses_and_their_clearing_in_the_draft():
    held = _between(DRAFT, "**Doses held when a session ends** (Step 9r", "**The dose size**")
    _has(held, "**Only a power cycle clears the queue, and it must come before the next `PRIME`.**",
         "A `PRIME`, a `PURGE`, a DIP change and an MCU reset all leave the doses held.",
         "**A `seq` that restarts at 0 is not proof on its own.**",
         "**Leave it off for at least 10 s. That figure is cautious and unmeasured.**",
         "**only the doses that cannot have started**")
    size = _between(DRAFT, "**The dose size**", "**What the sync box can send")
    _has(size, "before the first reward and on every line, and sends nothing while they differ.**")


def test_the_rigs_uncertain_doses_err_to_safety():
    rule = _between(DRAFT, "**On the chair rig nothing writes a request off,**",
                    "5. A dark interval of `T_fault` or more is a fault")
    _has(rule, "**every dose sent and not yet due to have finished when the box disarmed is uncertain.**",
         "the arrival of the last valid `armed=1` line at the CM5, less 149.5 ms**",
         "also subtract the longest relay delay",
         "**only if that line's `seq` follows the last `armed=1` line's directly:**",
         "**Held doses may be delivered late,**",
         "**a dose is \"not given\" only if it cannot have started**",
         "nothing sent before that is \"not given\" without the witness record")


def test_the_reader_rules_of_step_9r():
    _has(_between(DRAFT, "A session reset clears", "wl-touchtrain's bridge does this"),
         "A session reset clears the stop, not the count**")
    _has(_flat(DRAFT), "has no lit pulse of 35 ms or less inside it",
         "with no lit pulse of 35 ms or less inside it",
         "**After a reader restarts, its count is unknown, and it sends nothing until a resync**")


def test_the_peers_figures_in_the_draft_and_the_note():
    draft, sync = _flat(DRAFT), _flat(SYNC_NOTE)
    assert 7.6e-6 * 47e3 == pytest.approx(0.36, abs=0.005)
    _has(draft, "It fits **47 kΩ** (0.36 V; its R81)", "**3.83 kΩ** for wl-sync's witness (257 µA)",
         "most 3.83 kΩ with its own leakage", "942 Ω for wl-touchtrain's (260 µA)",
         "below its trip (4.584–4.717 V on `+5V_FIB`)",
         "below its trip** (4.584–4.717 V on `+5V_FIB`)", "only above 4.717 V")
    _has(sync, "(257 µA in all) the limit is **3.83 kΩ**", "**`RWD_WIT`'s pull-up is 2.2 kΩ 1 % to +3V3**")


def test_the_button_and_the_lockout_are_decided_and_not_built():
    """N a press, the two timers' adopted limits, and what the gate does not stop. The dark limit lies
    between the longest legal T_fault, 1400 ms, and the shortest whole frame, 3410 ms (spec Sec.2.2.1; 3460 until Step 9t)."""
    button = _between(DRAFT, "- **The button, decided 2026-12-23, not built**", "- **A power dip, today's")
    _has(button, "**1 to 8, shipped at 4**", "about 200 µL", "about 800 µL", "about 1.6 mL",
         "**shortest corner is over 1400 ms and its longest under 3 s**",
         "**shortest corner is at least 200 ms**",
         "a lit run of 35 ms or less neither ends nor restarts that dark",
         "**a press during a pause while the box is armed and lit.**", "319.7 ms",
         "ignored, not queued", "**These are agreed requirements, not designed values.**")
    assert 8 * 4 * 50 == 1600 and 4 * 50 == 200 and 4 * 4 * 50 == 800 and 8 <= F.MAX_OUTSTANDING
    assert "the shortest is 3410 ms" in _flat(SPEC) and 1.4 < 3.0 < 3.41
    assert F.dose_cycle_max(4) < 1.4
    _has(_flat(DRAFT), "- **The dip, decided 2026-12-23, not built**",
         "recorded as decided 2026-12-23, not built. Your final button design")
    ask2 = _between(SYNC_NOTE, "## 3. Ask 2", "One press of `J4` currently fires")
    _has(ask2, "**Sent and answered, 2026-12-23: yes, in a different form. Decided, not built.**",
         "1 to 8, shipped at 4.**", "lit, shortest corner at least 200 ms; dark, shortest corner over "
         "1400 ms and longest under 3 s", "**Once it is built, one press is no longer one dose.**")
    _has(_flat(SYNC_NOTE), "without a break for a time whose shortest corner is at least 200 ms",
         "**Decided 2026-12-23, not built** (the draft's §6)", "The lockout is decided 2026-12-23, not built",
         "**Ask 2 is sent and answered** (§3)")
    assert "Ask 2 and the naming question are unsent" not in _flat(SYNC_NOTE)


def _row(start):
    rows = [ln for ln in WELFARE.read_text(encoding="utf-8").splitlines()
            if ln.startswith("| ") and start in ln.split(" | ")[0]]
    assert len(rows) == 1, (start, len(rows))
    return rows[0]


def test_the_welfare_reviews_step_9r_rows():
    _has(_row("The status fiber is pulled"), "*[changed after signing, Step 9r]*",
         "**On the chair rig, rewards pause after 2.5 s and staff are warned,**", "not built")
    _has(_row("The reward fiber is pulled"), "nobody is told", "To be built")
    _has(_row("power dips while"), "**Possibly one extra reward per dip.**", "**Decided 2026-12-23, not built:**")
    _has(_row("presses the manual reward button"), "even while the task computer has paused rewards",
         "**Decided 2026-12-23, not built:**", "from 1 to 8, **shipped at 4**", "about 200 µL at one turn",
         "800 µL at four", "about 1.6 mL", "**The button still gives its doses then.**",
         "re-arms with rewards waiting")
    _has(_row("session ends after a jam"), "**The next `PRIME` gives them, perhaps to another animal,**")
    _has(_row("different dose size"), "send nothing while they differ")
    _has(_row("Room light or sunlight"), "one of two new ways")


def test_the_welfare_reviews_step_9r_rules_and_list():
    rig = _between(WELFARE, "## How the chair rig is paced", "## A jam or a dead encoder")
    _has(rig, "when the status line has said nothing valid for 2.5 s;", "when the sync box's own report stops",
         "**\"Armed\" does not end every pause.**", "**rewards stay paused until staff have checked and say so;**",
         "A dropped request is counted as uncertain", "**before** the next `PRIME`.",
         "(a cautious figure, not measured)", "The counter alone is not proof",
         "**only the rewards that cannot have started before the juicer stopped, and only if")
    unsure = _between(WELFARE, "**On the chair rig,** the \"not armed\" message", "So an uncertain reward can")
    _has(unsure, "is uncertain.**", "recorded as not given only if it cannot have started")
    raw = _flat(WELFARE)
    pending = raw[raw.index("### Changes since that re-confirmation, Step 9r: re-confirmed by the PI, "
                            "2026-12-23"):]
    _has(pending, "on the text at `02098ba`", "before the next `PRIME`",
         "The 10 s is not measured", "Decided, not built:", "lockout is decided, not built",
         "**It will still give its doses when the task computer has paused rewards but the juicer is armed;**",
         "**one press will give 4 doses as shipped, 1 to 8 by a dial:**", "12. **What ends a pause.**",
         "13. **A dropped request counts as uncertain,**", "14. **There are now two new ways",
         "15. **Both peer teams have changed their pull-up resistors**", "Up to about 8 one-turn rewards")
    assert "PENDING" not in raw and "that is pending" not in raw


def test_the_safety_phrases_of_review_2():
    """NOT COMPLETE, by ruling (Step 9r fix round 2): it pins the safety rules review 2 listed (N4) and
    that round's own (N1 to N3), by key phrase. Most other sentences of these documents are held by no
    test, so a green run does not show that an edit to them is right."""
    draft, welfare = _flat(DRAFT), _flat(WELFARE)
    _has(welfare, "stays uncertain, and so counts as given for the upper limit",
         "the rest are dropped and never given later", "The reset does not wipe the count.")
    _has(draft, "drops the rest, and they are never sent later",
         "cannot send rewards | the sync box reports that it can |",
         "differs from the calibration (below) | a valid line whose `cfg` matches |",
         "written off as **uncertain**", "staff confirm that they switched the box off and on",
         "A dose sent later cannot have started")
    _has(_flat(REPO_ROOT / "docs" / "wl-xcon-interface-note.md"), "a restart does not clear the stop")
    # N1: the unit is the manual command, in Sec.9 rule 4, Sec.12 for wl-sync, Sec.12 for wl-xcon
    _has(_between(DRAFT, "**On the chair rig nothing writes a request off,**", "5. A dark interval of"),
         "Each manual command (one press will be up to 8)", "bound for **each command**, not each press")
    _has(_between(DRAFT, "7. **Layer B of §6**", "8. **New, Step 9p"),
         "Report each manual command (one press will be up to 8)", "wl-xcon's own commands as well as")
    _has(_between(DRAFT, "7. **Rewritten, Step 9r**", "8. **New, Step 9r:**"),
         "each manual command (one press will be up to 8)")
    # N2: manual doses and the animal's intake; N3: both conditions of "not given", and the counts
    _has(draft, "missing from wl-xcon's total, and staff must add them.**")
    assert welfare.count("missing from the animal's total and staff must add them.**") == 2
    assert welfare.count("the juicer has not been armed again since") == 3
    assert welfare.count("count of rewards seen that does not match the count sent") == 2


def test_the_latch_and_the_count_after_the_peers_re_checks():
    """Step 9r fix round 3. NOT COMPLETE: key phrases of the peers' corrections at ae89d43 only."""
    draft, welfare = _flat(DRAFT), _flat(WELFARE)
    _has(draft, "wl-xcon latches the pause and holds the staff acknowledgement,**",
         "**wl-sync accepted the same day:**", "Equal totals do not prove that no dose was lost or added",
         "**a button pulse wholly inside a command does not show at all.**", "blocked **by the button**",
         "**What it misses:**", '"Yes, keep it working"', "**AGREED ON PAPER, 2026-12-23, by each peer for the parts that bind it.**",
         "**wl-sync: agreed at `02098ba`,**", "**wl-xcon: agreed at `02098ba`,**",
         "**wl-touchtrain: agreed at `ae89d43`,**", "Nothing here has been measured",
         "**A later change to a peer's part goes back to that peer.**")
    assert welfare.count('"Yes, keep it working"') == 3
    assert welfare.lower().count("matching counts do not prove that nothing went wrong") == 2
