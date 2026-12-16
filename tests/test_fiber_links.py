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
# (fiber_links.lit_pulse_reaches_schmitt / command_detected). U16's monostable counts any input
# pulse longer than ~10 us, so whatever reaches U205 is a queued dose.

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
    U16 counts anything over ~10 us, so the same glitch is a dose."""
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
    """Rotor in step: 34.5 + 1 + 1 steps, 54.1 ms. Still rotor: 34.5 + 1 + 96 steps, 194.8 ms."""
    assert F.longest_lit_gap_in_step() == pytest.approx(54.08e-3, abs=0.02e-3)
    assert F.longest_lit_gap_stalled() == pytest.approx(194.8e-3, abs=0.1e-3)


def test_ready_clears_the_in_step_gap_with_margin():
    """Ready = lit > 60 ms: 4.9 ms over the in-step bound after a reader's 1 ms timestamps; and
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
    """Queue empty = lit > 200 ms: 4.2 ms over the stalled bound after a reader's 1 ms."""
    assert F.resync_margin() > 4e-3


def test_a_resync_at_the_ready_threshold_would_fire_during_a_stall():
    """NEGATIVE CONTROL: resyncing on READY_LIT would zero the count while a still rotor owes doses."""
    assert F.READY_LIT - F.longest_lit_gap_stalled() - F.READER_RESOLUTION < 0


# ---------------------------------- when the resync timer starts (fix round 3; re-review 2, I-8)
# Queue empty = lit > 200 ms since the LATER of the last dark and the last request sent.

def test_a_request_into_an_idle_box_goes_dark_inside_the_bound():
    """From the request: the filter (<= 0.238 ms), the edge path (<= 0.1 ms assumed), then 1 + 1
    steps in step (3.3 ms) or 1 + 96 steps stalled (144.0 ms)."""
    assert F.longest_lit_after_request(stalled=False) == pytest.approx(3.30e-3, abs=0.02e-3)
    assert F.longest_lit_after_request(stalled=True) == pytest.approx(144.0e-3, abs=0.1e-3)


def test_200_ms_still_holds_counted_from_the_later_event():
    """The longest lit interval with a dose owed, counted from the later of the last dark and the
    last request, is the queued-dose stall (194.8 ms): 200 ms keeps its 4.2 ms after a reader."""
    assert F.longest_lit_with_a_dose_owed() == pytest.approx(F.longest_lit_gap_stalled())
    assert F.RESYNC_LIT - F.longest_lit_with_a_dose_owed() - F.READER_RESOLUTION > 4e-3


@pytest.mark.parametrize("stalled", [False, True])
def test_the_rule_never_fires_while_a_request_is_owed(stalled):
    """A request at any moment, 0-1000 ms into an idle lit box, in 0.5 ms steps: the timer counted
    from the later event never expires before the dose's dark."""
    fired = [k / 2 for k in range(2001) if F.resync_fires_while_owed(k / 2 * 1e-3, stalled)]
    assert not fired, fired[:5]


@pytest.mark.parametrize("stalled, bound", [(False, 54.1e-3), (True, 194.8e-3)])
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
    """NEGATIVE CONTROL (the reviewer's case 2): a request 150 ms into an idle box whose rotor
    stalls. Counted from the last dark only, the 200 ms timer fires ~94 ms before the dose's dark."""
    assert F.resync_fires_while_owed(150e-3, stalled=True, timer="dark")
    assert not F.resync_fires_while_owed(150e-3, stalled=True, timer="later")


def test_a_last_dark_timer_writes_off_a_healthy_request_at_198_ms():
    """NEGATIVE CONTROL (the reviewer's case 1): a healthy request at 198 ms. The line stays lit
    3.3 ms more, so a last-dark timer crosses 200 ms before the dark; the rule's does not."""
    assert F.resync_fires_while_owed(198e-3, stalled=False, timer="dark")
    assert not F.resync_fires_while_owed(198e-3, stalled=False, timer="later")
