"""The supervisor sheet against the MCU's own documents (plan 2026-11-07, Task 8).

The pin facts come from `hardware/mcu/stm32g030c8_pins.json`, transcribed from ST DS12991
Rev 6 (Table 12 and Tables 13-17) and RM0454 Rev 5; the connectivity comes from the
generated sheets, read the same way tests/test_netlist.py reads them. Nothing here is typed
from a pinout diagram or from the installed KiCad symbol, which disagrees with DS12991 on
four pads (the JSON's "discrepancies").

Deferred with the ABD05 (2026-12-05): the two ABD_OUT pull-up tests of the plan's Step 2
(`test_abd_out_fail_safe_pull_up_is_on_plus_5v`, `test_an_unpowered_sensor_reads_air_at_the_mcu`)
are written when Step 5 is taken up.
"""
import json
import re
from pathlib import Path

import pytest

from tests.test_netlist import GEN, SHEETS, _symbol_blocks, build_graph
from kicad_sch import extract_symbol, unit_pins  # noqa: E402 -- tests.test_netlist put hardware/gen on sys.path

REPO_ROOT = Path(__file__).parents[1]
PINS = json.loads((REPO_ROOT / "hardware" / "mcu" / "stm32g030c8_pins.json").read_text())
PAD = {p["pad"]: p for p in PINS["pads"]}
SENSORS_GEN = GEN / "gen_juicer_sensors.py"

# Every net the MCU transmits a UART frame on: ABD_IN (Task 8) and, since Task 10, the isolated
# status link's STATUS_TX_MCU -- on two different USARTs.
UART_TX_NETS = {"ABD_IN", "STATUS_TX_MCU"}


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def mcu(graph):
    refs = sorted({r for r, lib in graph.lib_id.items() if "STM32G030C8" in lib})
    assert len(refs) == 1, refs
    return refs[0]


def mcu_pads_of(graph, mcu, nets):
    return sorted(int(p) for (r, p), n in graph.pin_net.items() if r == mcu and n in nets)


def usart_tx_af(pad):
    """The USART instance whose TX this pad carries in its reset mapping, or None."""
    for fn in PAD[pad]["alternate_functions"].values():
        m = re.fullmatch(r"(USART\d)_TX", fn)
        if m:
            return m.group(1)
    return None


def _pin_map_comments():
    """`_MCU_PIN_MAP`'s per-pad comment, read from the generator's source: the annotation a
    firmware author reads, and the one that was wrong about pads 33 and 34."""
    src = SENSORS_GEN.read_text()
    body = src[src.index("_MCU_PIN_MAP = {"):]
    body = body[:body.index("\n}\n")]
    return {int(m.group(1)): m.group(2).strip()
            for m in re.finditer(r'^\s*"(\d+)":\s*"[^"]+",\s*#\s*(.*)$', body, re.M)}


def annotation(pad):
    """The port the comment names first, e.g. 'PA11' from '# PA11 at reset ...'."""
    m = re.match(r"(P[A-F]\d{1,2})\b", _pin_map_comments()[pad])
    return m.group(1) if m else None


def truth_from_json(pad):
    return PAD[pad].get("reset_function") or PAD[pad]["names"][-1]


def resistor_between(graph, a, b):
    for ref, lib in graph.lib_id.items():
        if lib == "Device:R":
            nets = {graph.pin_net.get((ref, p)) for p in graph.comp_pins[ref]}
            if nets == {a, b}:
                return True
    return False


def stages(graph, src, dst, limit=4):
    """How many active-unit hops carry `src` to `dst`: input pin of a unit to an output pin
    of the same unit, as tests/test_netlist.py's device model has it. Passive parts are not
    crossed: a level shifter's stage count is what decides the signal's idle polarity."""
    frontier, seen = {src}, {src}
    for hops in range(1, limit + 1):
        nxt = set()
        for net in frontier:
            for ref, pin in graph.net_pins.get(net, ()):
                if graph.pin_type.get((ref, pin)) != "input":
                    continue
                unit = graph.pin_unit[(ref, pin)]
                for p in graph.comp_pins[ref]:
                    if graph.pin_unit[(ref, p)] == unit and graph.pin_type[(ref, p)] == "output":
                        nxt.add(graph.pin_net[(ref, p)])
        if dst in nxt:
            return hops
        frontier = nxt - seen
        seen |= nxt
    return None


def test_the_json_covers_every_lqfp48_pad_from_its_source():
    assert sorted(PAD) == list(range(1, 49))
    assert "DS12991 Rev 6" in PINS["source"]["pinout"]
    for p in PINS["pads"]:
        assert set(p) >= {"pad", "names", "alternate_functions", "five_volt_tolerant"}
        assert all(re.fullmatch(r"AF[0-7]", k) for k in p["alternate_functions"])


def test_every_uart_tx_net_sits_on_a_pin_with_a_usart_tx_function(graph, mcu):
    instances = []
    for net in sorted(UART_TX_NETS):
        pads = mcu_pads_of(graph, mcu, {net})
        assert len(pads) == 1, (net, pads)
        usart = usart_tx_af(pads[0])
        assert usart, f"{net} is on pad {pads[0]} ({PAD[pads[0]]['names']}), which has no USART TX"
        instances.append(usart)
    assert len(set(instances)) == len(instances), "two UART TX nets share one USART"


def test_no_uart_tx_net_needs_a_remap_or_a_debug_pin(graph, mcu):
    for pad in mcu_pads_of(graph, mcu, UART_TX_NETS):
        assert "remapped_function" not in PAD[pad]
        assert PAD[pad]["notes"] != "(5)"


def test_pads_33_and_34_are_annotated_as_what_they_are_at_reset():
    assert annotation(33) == truth_from_json(33) == "PA11"
    assert annotation(34) == truth_from_json(34) == "PA12"


def test_every_port_annotation_in_the_pin_map_names_the_pads_reset_port():
    comments = _pin_map_comments()
    gpio_pads = [pad for pad in comments if PAD[pad]["pin_type"] == "I/O" and pad != 10]
    assert gpio_pads
    for pad in gpio_pads:
        assert annotation(pad) == truth_from_json(pad), (pad, comments[pad])


def test_no_net_sits_on_a_pad_the_symbol_and_the_datasheet_disagree_about(graph, mcu):
    """Pads 29 and 32 are PA9/PA10 in DS12991 Rev 6 Table 12 and no_connect in the installed
    symbol. The owner's rule is to use only what the documents agree on."""
    used = {int(p) for (r, p) in graph.pin_net if r == mcu}
    assert not used & {29, 32}


def test_arm_sw_reads_disarmed_with_the_mcu_pin_floating(graph, mcu):
    # passes today; pins the reset state the firmware relies on: 100k ARM_SW_MCU->GND, two
    # inverter stages, and the sequencer's own pull-down on ARM_SW
    assert resistor_between(graph, "ARM_SW_MCU", "GND") and stages(graph, "ARM_SW_MCU", "ARM_SW") == 2
    assert resistor_between(graph, "ARM_SW", "GND")
    # and the MCU pin really floats from reset until firmware drives it (DS12991 Table 11
    # note; RM0454 GPIOB_MODER reset 0xFFFF FFFF = analog, GPIOB_PUPDR 0 = no pull)
    (pad,) = mcu_pads_of(graph, mcu, {"ARM_SW_MCU"})
    assert PAD[pad]["reset_state"] == "analog input (high impedance, no pull)"


def test_cfg_pulse_and_overflow_clear_idle_safe_with_the_mcu_pin_floating(graph, mcu):
    assert stages(graph, "CFG_PULSE_MCU", "CFG_PULSE") == 1 and resistor_between(graph, "CFG_PULSE_MCU", "GND")
    # Task 8 review 1, M-2: the overflow clear's idle level rests on R98 as CFG_PULSE's rests
    # on R100; without it the HCT input floats and the latch can be cleared spuriously
    assert stages(graph, "QUEUE_OVERFLOW_CLR_N_MCU", "QUEUE_OVERFLOW_CLR_N") == 1
    assert resistor_between(graph, "QUEUE_OVERFLOW_CLR_N_MCU", "GND")
    for net in ("CFG_PULSE_MCU", "QUEUE_OVERFLOW_CLR_N_MCU"):
        (pad,) = mcu_pads_of(graph, mcu, {net})
        assert PAD[pad]["reset_state"] == "analog input (high impedance, no pull)"


# ---------------------------------------------- the system-memory boot loader (ruling F-R18)
#
# AN2606 Rev 71 Table 106 (pp.256-257): the STM32G03x loader configures USART1 on PA9/PA10 and
# USART2 on PA2/PA3 (alternate push-pull, pull-up) and I2C1 on PB6/PB7 and I2C2 on PB10/PB11
# (open-drain, pull-up), and no other GPIO. It runs on an empty flash and on every system reset
# after the first programming until a power reset (RM0454 Rev 5 section 2.5, "Empty check").

TABLE_106_PORTS = {"PA2", "PA3", "PA9", "PA10", "PB6", "PB7", "PB10", "PB11"}
IDLE_LEVEL_OUTPUTS = set(PINS["rules"]["idle_level_outputs_off_boot_loader_pads"]["nets"])


def test_the_json_marks_exactly_the_pads_table_106_configures():
    marked = {p["names"][0] for p in PINS["pads"] if p["boot_loader"]}
    assert marked == TABLE_106_PORTS
    assert all("AN2606 Rev 71 Table 106" in p["boot_loader"] for p in PINS["pads"] if p["boot_loader"])
    assert "dd8e48f0ae32ae3fb168d9d8da72092714289b9e410d2fcb5964b10dfc86396a" in PINS["source"]["boot_loader"]


def test_no_idle_level_output_sits_on_a_pad_the_boot_loader_configures(graph, mcu):
    """Ruling F-R18 (Task 8 review 1, I-1): in the loader PB11 was I2C2_SDA with its 25-55k
    pull-up (DS12991 Table 48), which beat R100's 100k to a guaranteed HCT HIGH, so CFG_PULSE
    went LOW and the witness read "armed, healthy, idle" with no firmware. Every MCU pin that
    drives ARM_SW, CFG_PULSE or QUEUE_OVERFLOW_CLR_N -- and QUIET_SW and the preset clock and
    load, whose idle levels the sheet also relies on -- must be one the loader leaves at its
    reset state, so its pull-down sets the idle level there too. PB0 and PB2 are checked here."""
    assert {"ARM_SW_MCU", "CFG_PULSE_MCU", "QUEUE_OVERFLOW_CLR_N_MCU"} <= IDLE_LEVEL_OUTPUTS
    seen = {}
    for net in IDLE_LEVEL_OUTPUTS:
        (pad,) = mcu_pads_of(graph, mcu, {net})
        assert PAD[pad]["boot_loader"] is None, (net, pad, PAD[pad]["boot_loader"])
        assert PAD[pad]["reset_state"] == "analog input (high impedance, no pull)", (net, pad)
        seen[net] = PAD[pad]["names"][0]
    assert (seen["ARM_SW_MCU"], seen["QUEUE_OVERFLOW_CLR_N_MCU"], seen["CFG_PULSE_MCU"]) == \
        ("PB0", "PB2", "PB12")


def test_the_motor_cut_off_is_off_unless_the_mcu_drives_it(graph, mcu):
    """Step 9t fix round 5: PB5 straight to Q203's gate, 100k from there to GND, Q203 from VREF to
    GND, and nothing else on the net."""
    assert PAD[mcu_pin_of(graph, mcu, "MOTOR_CUT_MCU")]["names"] == ["PB5"] and "MOTOR_CUT_MCU" in IDLE_LEVEL_OUTPUTS
    assert resistor_between(graph, "MOTOR_CUT_MCU", "GND") and graph.pin_net[("R223", "2")] == "GND"
    assert [graph.pin_net[("Q203", p)] for p in "123"] == ["MOTOR_CUT_MCU", "GND", "VREF"]     # G, S, D
    assert {k for k, n in graph.pin_net.items() if n == "MOTOR_CUT_MCU"} == {
        (mcu, "44"), ("Q203", "1"), ("R223", "1")}


# ---------------------------------------------------------------- the one-way taps (Task 9)
#
# STEP_TAP_MCU on PD2 (pad 40) and ARM_GATE_TAP_MCU on PB14 (pad 26), the pins Task 8
# reserved (hardware/part-selection.md section 10.3). Each is one unit of a +3V3 SN74LVC3G34
# (TI SCES366L) on the sequencer sheet, then a 1k series resistor on this sheet.

TAP_PADS = {"STEP_TAP_MCU": 40, "ARM_GATE_TAP_MCU": 26, "REQUEST_TAP_MCU": 28}
TAP_SOURCES = {"STEP_TAP_MCU": "STEP", "ARM_GATE_TAP_MCU": "ARM_GATE_X", "REQUEST_TAP_MCU": "REWARD_IN"}
# Whether each logic symbol the tap could pass through inverts. A symbol not listed fails the
# test rather than being guessed at.
INVERTS = {"74xGxx:74LVC3G34": False, "74xx:74HC14": True, "74xx:74HCT04": True}


def timer_external_clock_pins():
    """Pads that can clock a timer that has a slave-mode controller: TIM1 or TIM3 on ETR, or
    on CH1/CH2 (TI1/TI2, external clock mode 1). RM0454 Rev 5 section 16.3.3; TIM14/16/17 have
    no SMCR (part-selection.md section 10.3, "Timers")."""
    return {p["pad"] for p in PINS["pads"]
            if any(re.fullmatch(r"TIM[13]_(ETR|CH[12])", fn)
                   for fn in p["alternate_functions"].values())}


def mcu_pin_of(graph, mcu, net):
    (pad,) = mcu_pads_of(graph, mcu, {net})
    return pad


def inversions(graph, src, dst, limit=4):
    """The set of inversion counts over every path that carries `src` to `dst`, found by
    walking BACK from `dst`: across a two-terminal resistor either way, and from a logic
    unit's output pin to that unit's input pins (each crossing counted by INVERTS). Walking
    back visits only the chain that feeds `dst`, not everything `src` also drives."""
    rails = {"GND", "+5V", "+3V3"}
    found, frontier = set(), {(dst, 0, None)}
    for _ in range(limit + 2):
        nxt = set()
        for net, inv, came_from in frontier:
            for ref, pin in graph.net_pins.get(net, ()):
                if ref == came_from:
                    continue
                lib = graph.lib_id[ref]
                if lib == "Device:R":
                    for p in graph.comp_pins[ref]:
                        if p != pin:
                            nxt.add((graph.pin_net[(ref, p)], inv, ref))
                    continue
                if graph.pin_type.get((ref, pin)) != "output":
                    continue
                assert lib in INVERTS, f"{ref} ({lib}) drives a tap path and INVERTS does not know it"
                unit = graph.pin_unit[(ref, pin)]
                for p in graph.comp_pins[ref]:
                    if graph.pin_unit[(ref, p)] == unit and graph.pin_type[(ref, p)] == "input":
                        nxt.add((graph.pin_net[(ref, p)], inv + INVERTS[lib], ref))
        found |= {inv for net, inv, _r in nxt if net == src}
        frontier = {t for t in nxt if t[0] not in rails and t[0] != src}
    return found


def test_the_taps_sit_on_the_pins_task_8_reserved(graph, mcu):
    for net in ("STEP_TAP_MCU", "REQUEST_TAP_MCU"):          # each on a timer of its own: TIM3, TIM1
        assert mcu_pin_of(graph, mcu, net) in timer_external_clock_pins()
    assert PAD[28]["alternate_functions"]["AF2"] == "TIM1_CH1" and PAD[28]["five_volt_tolerant"]
    for net, pad in TAP_PADS.items():
        assert mcu_pin_of(graph, mcu, net) == pad, net
        # inputs, so ruling F-R18 does not bind them; still, the loader leaves both alone
        assert PAD[pad]["boot_loader"] is None, (net, PAD[pad]["boot_loader"])
        assert PAD[pad]["reset_state"] == "analog input (high impedance, no pull)", net
    assert "AF1" in PAD[40]["alternate_functions"] and PAD[40]["alternate_functions"]["AF1"] == "TIM3_ETR"


def test_the_taps_are_non_inverting(graph):
    for net, source in TAP_SOURCES.items():
        found = inversions(graph, source, net)
        assert found, f"no path from {source} to {net}"
        assert all(i % 2 == 0 for i in found), (net, found)


def test_the_taps_reach_the_mcu_at_3v3_levels(graph, mcu):
    """Task 8's clause (parent spec section 6.4 (h); firmware plan Task 14): the internal
    pull-down Task 14 puts on PB14 is allowed only if the pin never sees more than VDD + 0.3 V
    (DS12991 Rev 6 Table 21 note 2). The buffer runs from +3V3, the MCU's own VDD, and the only
    part between it and each pin is a resistor, so nothing on the path can exceed VDD."""
    for net in TAP_PADS:
        tap = net[: -len("_MCU")]
        (buf,) = {r for r, p in graph.net_pins[tap]
                  if graph.pin_type[(r, p)] == "output"}
        supplies = {graph.pin_net[(buf, p)] for p in graph.comp_pins[buf]
                    if graph.pin_type[(buf, p)] == "power_in"}
        assert supplies == {"+3V3", "GND"}, (buf, supplies)
        assert resistor_between(graph, tap, net)


def _value(ref):
    """A placed part's Value, read from the generated sheets."""
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            if f'(property "Reference" "{ref}"' in block:
                return re.search(r'\(property "Value" "([^"]+)"', block).group(1)
    raise AssertionError(f"{ref} is on no sheet")


def _resistor_value_ohms(ref):
    """A placed resistor's Value, in ohms, read from the generated sheets ('100k' -> 100000)."""
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            if f'(property "Reference" "{ref}"' in block:
                value = re.search(r'\(property "Value" "([^"]+)"', block).group(1)
                m = re.fullmatch(r"(\d+(?:\.\d+)?)([kM]?)(?:R|\b.*)?", value)
                assert m, f"{ref}'s Value {value!r} is not a resistance"
                return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6}[m.group(2)]
    raise AssertionError(f"{ref} is on no sheet")


def test_a_broken_gate_tap_reads_closed(graph):
    """Task 9 review 1, M-1 (ruling F-R19). wl_xreward/supervisor.py gate_open_from_level()
    claims an open trace into the buffer reads closed. That rests on one resistor from ARM_GATE_X
    to GND (gen_juicer_sequencer.py _place_taps()): the LVC input leaks at most 5 uA (TI
    SCES366L Sec.6.5, II), so the floating input sits at most 5 uA x R, and R <= 100k keeps
    that <= 0.5 V, under VIL = 0.8 V at VCC 3.0-3.6 V (Sec.6.3)."""
    pulls = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
             and {graph.pin_net[(r, p)] for p in graph.comp_pins[r]} == {"ARM_GATE_X", "GND"}]
    assert len(pulls) == 1, f"ARM_GATE_X has {len(pulls)} resistors to GND: {pulls}"
    assert _resistor_value_ohms(pulls[0]) <= 100e3, (pulls[0], _resistor_value_ohms(pulls[0]))


# ------------------------------------ the status link (Task 10; fiber since Step 9o) and the button
#
# STEP 9o PART A (the owner's decisions of 2026-12-14). STATUS_TX_MCU (PA2, pad 13, USART2_TX on
# AF1) no longer feeds an ISO7710 and an M8: it feeds U55's sixth 74HCT04 unit, whose output
# STAT_TX_ON drives Q202 (AO3400A, low side), which sinks U207's LED (HFBR-1414TZ, threaded ST)
# from +5V through R215 (43R 1 % 1 W). R217 (100k) pulls STATUS_TX_MCU to +3V3 and R216 (100k)
# pulls Q202's gate to GND. The sense is the point: a UART idles HIGH (mark), the inverter makes
# that LOW, the switch is off and the LED dark -- so mark/idle is DARK, and a box that is off, in
# reset (PA2 analog), or not yet configured shows the host an idle line, never a break.
#
# WHAT BECAME OF EACH TASK 10 CHECK THAT STOOD HERE:
#   * the isolated side has no DC path to GND or CHASSIS, and the DC check's controls (a bleed
#     resistor, a missing barrier) -> no isolated side exists; the fiber is the barrier. Its
#     equivalent: every part on the status link's nets is a board part on the box's own rails,
#     named one by one, so a part added there (a Y-cap to CHASSIS, a wire out) is a conscious
#     change -- with that control;
#   * the isolator is the only part across the barrier; the Y-capacitor control -> the same
#     census, the same control;
#   * the barrier sides are the data sheet's -> the transmitter's pins are the data sheet's;
#   * the isolator is box-on-3V3, host-on-cable and defaults HIGH -> the transmitter idles DARK
#     with PA2 floating (the default-HIGH property's successor), with a control that reverses the
#     pull and is refused;
#   * series R, a reverse guard and a clamp at the panel pins (ruling F-R20) -> REASON: there is no
#     panel pin and no host-powered side; nothing to reverse and nothing to clamp. R215 is the
#     only resistance the link needs, and its current window is checked in
#     tests/test_fiber_links.py;
#   * J12's shell on CHASSIS and its pads, and the pads-swapped control -> the transmitter's pins,
#     with an anode/cathode swap refused (no shell: the ST port is plastic).
# The button (TUBE_RESET_SW: 10k to +3V3, 100nF and the switch to GND, 1k to PB15) is unchanged.

TX_LIB = "wl-juicer:HFBR-1414TZ"
RX_LIB = "wl-juicer:HFBR-2412TZ"
FET_LIB = "Transistor_FET:Q_NMOS_GSD"
INV_LIB = "74xx:74HCT04"
ESD_LIB = "wl-juicer:TPD2E1B06"
STATUS_NETS = ("STATUS_TX_MCU", "STAT_TX_ON", "STAT_LED_K", "STAT_LED_A")


def parts_on(graph, net):
    return sorted({r for r, _p in graph.net_pins.get(net, ())})


def pin_nets(graph, ref):
    return {p: graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]}


@pytest.fixture(scope="module")
def status_tx(graph):
    """The status transmitter: the HFBR-1414TZ whose cathode is on STAT_LED_K."""
    refs = sorted(r for r, lib in graph.lib_id.items() if lib == TX_LIB
                  and "STAT_LED_K" in pin_nets(graph, r).values())
    assert len(refs) == 1, refs
    return refs[0]


def transmitter_pins_ok(nets, anode, cathode):
    """HFBR-1414TZ (Broadcom AV02-0176EN, p.19): pins 2, 6 and 7 the LED's anode, 3 its cathode,
    1, 4, 5 and 8 NC (so absent from the sheet graph)."""
    return (nets.get("2") == nets.get("6") == nets.get("7") == anode
            and nets.get("3") == cathode and not {"1", "4", "5", "8"} & set(nets))


def status_idle_light(pins_of):
    """What the LED does with PA2 floating, derived from the parts: the level STATUS_TX_MCU's
    resistor pulls it to; through each inverter unit on the way; into a low-side N-FET's gate
    (on when HIGH), which sinks the LED. 'dark' or 'lit'. `pins_of` is {ref: {pin: net}} with
    each ref's lib in pins_of['__lib__']."""
    lib = pins_of["__lib__"]
    pulls = [r for r, nets in pins_of.items() if r != "__lib__" and lib[r] == "Device:R"
             and "STATUS_TX_MCU" in nets.values()]
    assert len(pulls) == 1, pulls
    rail = (set(pins_of[pulls[0]].values()) - {"STATUS_TX_MCU"}).pop()
    level = {"+3V3": True, "+5V": True, "GND": False}[rail]
    inv = [r for r in pins_of if r != "__lib__" and lib[r] == INV_LIB
           and "STATUS_TX_MCU" in pins_of[r].values()]
    assert len(inv) == 1, inv
    gate = "STAT_TX_ON"
    level = not level                                   # one inverting unit
    fets = [r for r in pins_of if r != "__lib__" and lib[r] == FET_LIB
            and pins_of[r].get("1") == gate]
    assert len(fets) == 1, fets
    f = pins_of[fets[0]]
    assert f["2"] == "GND" and f["3"] == "STAT_LED_K", f      # low side, sinking the cathode
    return "lit" if level else "dark"


def _pins_of(graph):
    out = {r: pin_nets(graph, r) for r in graph.comp_pins}
    out["__lib__"] = dict(graph.lib_id)
    return out


def test_the_status_transmitter_idles_dark_with_pa2_floating(graph, status_tx):
    """The default-HIGH property's successor. PA2 is analog at reset and in the loader until it
    configures USART2 (AN2606 Rev 71 Table 106), so R217 decides: +3V3 is a 74HCT04 HIGH (VIH
    2.0 V; 1 uA input leakage across 100k is 0.1 V), the inverter puts Q202's gate LOW, and the
    LED is dark -- a UART's mark. A host's receiver sees an idle line, never a break."""
    pins_of = _pins_of(graph)
    assert status_idle_light(pins_of) == "dark"
    pull = [r for r in parts_on(graph, "STATUS_TX_MCU") if graph.lib_id[r] == "Device:R"]
    assert len(pull) == 1 and _resistor_value_ohms(pull[0]) <= 100e3, pull
    # and Q202's gate has its own pull-down, so an unpowered or unseated inverter leaves it off
    gpd = [r for r in parts_on(graph, "STAT_TX_ON") if graph.lib_id[r] == "Device:R"]
    assert len(gpd) == 1 and set(pin_nets(graph, gpd[0]).values()) == {"STAT_TX_ON", "GND"}, gpd
    assert _resistor_value_ohms(gpd[0]) <= 100e3, gpd


def test_the_idle_check_refuses_a_pull_down_on_pa2(graph):
    """NEGATIVE CONTROL: R217 moved to GND makes a floating PA2 a SPACE -- the LED lit, a host
    reading a break while the box is in reset. It must read 'lit', and so fail the test above."""
    pins_of = _pins_of(graph)
    pull = next(r for r in parts_on(graph, "STATUS_TX_MCU") if graph.lib_id[r] == "Device:R")
    pins_of[pull] = {p: ("GND" if n == "+3V3" else n) for p, n in pins_of[pull].items()}
    assert status_idle_light(pins_of) == "lit"


def status_census(graph, mcu_lib, extra=()):
    """{net: sorted part kinds} for the status link, plus `extra` stand-ins ((net, lib), ...),
    and whether it is the expected census."""
    kinds = {n: sorted(graph.lib_id[r] for r in parts_on(graph, n)) for n in STATUS_NETS}
    for net, lib in extra:
        kinds[net] = sorted(kinds[net] + [lib])
    want = {
        "STATUS_TX_MCU": sorted([mcu_lib, "Device:R", INV_LIB]),
        "STAT_TX_ON": sorted([INV_LIB, "Device:R", FET_LIB]),
        "STAT_LED_K": sorted([TX_LIB, FET_LIB]),
        "STAT_LED_A": sorted([TX_LIB, "Device:R"]),
    }
    return kinds, kinds == want


def test_the_status_link_is_exactly_its_board_parts(graph, mcu, status_tx):
    """The census that replaces the barrier tests: every part on each status-link net, by kind.
    A Y-capacitor to CHASSIS, a wire out, or a second listener is a change to this list."""
    kinds, ok = status_census(graph, graph.lib_id[mcu])
    assert ok, kinds
    r_led = next(r for r in parts_on(graph, "STAT_LED_A") if graph.lib_id[r] == "Device:R")
    assert set(pin_nets(graph, r_led).values()) == {"+5V", "STAT_LED_A"}


@pytest.mark.parametrize("extra", [("STAT_LED_K", "Device:C"),
                                   ("STAT_LED_A", "Connector_Generic:Conn_01x02"),
                                   ("STATUS_TX_MCU", "74xx:74HC14")],
                         ids=["Y-cap on the cathode", "a wire out", "a second listener"])
def test_the_census_sees_an_added_part(graph, mcu, extra):
    """NEGATIVE CONTROLS: each stand-in on a status net must fail the census."""
    _kinds, ok = status_census(graph, graph.lib_id[mcu], extra=[extra])
    assert not ok


def test_the_transmitter_symbol_names_its_pins_as_the_data_sheet(graph):
    """AV02-0176EN p.19: 2, 6, 7 ANODE; 3 CATHODE; 1, 4, 5, 8 NC."""
    lib, sym = TX_LIB.split(":")
    names = {n: p.name for n, p in unit_pins(extract_symbol(lib, sym), sym, 1).items()}
    assert {n for n, name in names.items() if name == "ANODE"} == {"2", "6", "7"}
    assert {n for n, name in names.items() if name == "CATHODE"} == {"3"}
    assert {n for n, name in names.items() if name == "NC"} == {"1", "4", "5", "8"}


def test_the_status_transmitter_pins_are_the_data_sheets(graph, status_tx):
    assert transmitter_pins_ok(pin_nets(graph, status_tx), "STAT_LED_A", "STAT_LED_K")


def test_the_pin_check_rejects_anode_and_cathode_swapped(graph, status_tx):
    """NEGATIVE CONTROL (the M8 pads-swapped control's successor): a reversed LED, dark always --
    the status line silent, the host's 2500 ms rule the only sign -- must fail the pin check."""
    nets = {p: ("STAT_LED_K" if n == "STAT_LED_A" else "STAT_LED_A") for p, n in
            pin_nets(graph, status_tx).items()}
    assert not transmitter_pins_ok(nets, "STAT_LED_A", "STAT_LED_K")


def test_the_esd_arrays_are_the_panel_and_encoder_leads_only(graph):
    """Three TPD2E1B06 arrays: J13's PRIME and PURGE leads (Task 12 fix round 1) and J6's encoder
    leads (D201, D202; Step 9n fix round 1). Until Step 9o a fourth (D11) sat on J12's isolated
    side; with the fiber there is no copper there to clamp."""
    arrays = [r for r, lib in graph.lib_id.items() if lib == ESD_LIB]
    assert len(arrays) == 3, arrays
    assert not any(set(pin_nets(graph, r).values()) & set(STATUS_NETS) for r in arrays)


def test_the_status_tx_is_on_usart2_pa2_a_boot_loader_pad_and_only_reports(graph, mcu):
    """STATUS_TX_MCU is PA2 (pad 13), USART2_TX on AF1, the pad Task 8 reserved. The system
    boot loader configures PA2 as USART2_TX with a pull-up (AN2606 Rev 71 Table 106), which ruling
    F-R18 allows: the rule binds only outputs whose idle level arms, announces or clears
    something, and a report line does none of those. In the loader the line idles HIGH and sends
    nothing until 0x7F arrives on PA3 (AN2606 Figure 63); anything it could send is 8E1 and is
    not a checksummed JUICER line."""
    assert mcu_pin_of(graph, mcu, "STATUS_TX_MCU") == 13
    assert PAD[13]["alternate_functions"]["AF1"] == "USART2_TX"
    assert PAD[13]["boot_loader"].startswith("USART2_TX")
    assert "STATUS_TX_MCU" not in IDLE_LEVEL_OUTPUTS
    assert usart_tx_af(13) != usart_tx_af(mcu_pin_of(graph, mcu, "ABD_IN"))


def test_the_tube_reset_button_reads_low_when_pressed(graph, mcu):
    """Task 4's tube_reset_pressed_from_level(0) is True: on TUBE_RESET_SW, 10k to +3V3, 100nF
    to GND and a tactile switch to GND; TUBE_RESET_SW reaches PB15 (pad 27, TUBE_RESET_N, a pad
    the loader leaves alone) through 1k (review 1, M-9: the series R bounds what an ESD event on
    the switch drives into the pin; the 100nF stays at the switch). A broken wire reads HIGH,
    released, because the pull-up is on the switch's side and the pin follows it through 1k."""
    assert mcu_pin_of(graph, mcu, "TUBE_RESET_N") == 27
    assert PAD[27]["boot_loader"] is None
    pulls = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
             and set(pin_nets(graph, r).values()) == {"TUBE_RESET_SW", "+3V3"}]
    assert len(pulls) == 1 and _resistor_value_ohms(pulls[0]) == 10e3, pulls
    switches = [r for r, lib in graph.lib_id.items() if lib.startswith("Switch:")
                and set(pin_nets(graph, r).values()) == {"TUBE_RESET_SW", "GND"}]
    assert len(switches) == 1, switches
    caps = [r for r, lib in graph.lib_id.items() if lib == "Device:C"
            and set(pin_nets(graph, r).values()) == {"TUBE_RESET_SW", "GND"}]
    assert len(caps) == 1, caps
    series = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
              and set(pin_nets(graph, r).values()) == {"TUBE_RESET_SW", "TUBE_RESET_N"}]
    assert len(series) == 1 and _resistor_value_ohms(series[0]) == 1e3, series
    assert sorted(parts_on(graph, "TUBE_RESET_SW")) == sorted(pulls + switches + caps + series)
    assert sorted(parts_on(graph, "TUBE_RESET_N")) == sorted([mcu] + series)


# ------------------------------------------------------- the bench timing test point (Step 9j)
# Firmware Task 13 review 1 ("findings for later tasks"): the IWDG rows of parent spec Sec.12
# (gate-sample-to-kick, kick-to-kick, the deliberate hang) time a GPIO toggle on a logic
# analyser, and no spare pad was brought out. TP_BENCH_MCU is PD0 (pad 38): DS12991 Rev 6
# Table 12 p.33 (I/O, FT, no note, no additional function), Table 16 p.37 (AF0 EVENTOUT, AF1
# SPI2_NSS, AF2 TIM16_CH1), analog input at reset (Table 11 note, p.30); not in AN2606 Rev 71
# Table 106. 1k to TP_BENCH (a Keystone 5000 loop), and a GND loop (Keystone 5001) beside it.
BENCH_TP_FOOTPRINT = "TestPoint:TestPoint_Keystone_5000-5004_Miniature"
TP_BENCH_PAD = 38


def _footprint(ref):
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            if f'(property "Reference" "{ref}"' in block:
                return re.search(r'\(property "Footprint" "([^"]*)"', block).group(1)
    raise AssertionError(f"{ref} is on no sheet")


def test_the_bench_pin_is_pd0_a_plain_pad_no_peripheral_or_loader_wants(graph, mcu):
    assert mcu_pin_of(graph, mcu, "TP_BENCH_MCU") == TP_BENCH_PAD
    pad = PAD[TP_BENCH_PAD]
    assert pad["names"] == ["PD0"] and pad["pin_type"] == "I/O"
    assert pad["boot_loader"] is None
    assert pad["additional_functions"] == []          # no ADC input
    assert pad["reset_state"].startswith("analog input")
    afs = set(pad["alternate_functions"].values())
    # Not the STEP timer (TIM3), the time base (TIM14), a USART, or SWD.
    assert not any(re.match(r"(TIM3|TIM14|USART|SWD)", af) for af in afs), afs
    assert "TP_BENCH_MCU" not in IDLE_LEVEL_OUTPUTS


def test_the_bench_test_point_is_behind_1k_with_a_ground_loop_beside_it(graph, mcu):
    series = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
              and set(pin_nets(graph, r).values()) == {"TP_BENCH_MCU", "TP_BENCH"}]
    assert len(series) == 1 and _resistor_value_ohms(series[0]) == 1e3, series
    assert sorted(parts_on(graph, "TP_BENCH_MCU")) == sorted([mcu] + series)
    tps = [r for r, lib in graph.lib_id.items() if lib == "Connector:TestPoint"]
    on_bench = [r for r in tps if set(pin_nets(graph, r).values()) == {"TP_BENCH"}]
    on_gnd = [r for r in tps if set(pin_nets(graph, r).values()) == {"GND"}]
    assert len(on_bench) == 1 and len(on_gnd) == 1, (on_bench, on_gnd)
    assert sorted(parts_on(graph, "TP_BENCH")) == sorted(series + on_bench)
    assert _value(on_bench[0]) == "5000" and _value(on_gnd[0]) == "5001"
    assert _footprint(on_bench[0]) == _footprint(on_gnd[0]) == BENCH_TP_FOOTPRINT
