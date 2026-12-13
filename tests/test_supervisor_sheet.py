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
from collections import defaultdict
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


# ---------------------------------------------------------------- the one-way taps (Task 9)
#
# STEP_TAP_MCU on PD2 (pad 40) and ARM_GATE_TAP_MCU on PB14 (pad 26), the pins Task 8
# reserved (hardware/part-selection.md section 10.3). Each is one unit of a +3V3 SN74LVC3G34
# (TI SCES366L) on the sequencer sheet, then a 1k series resistor on this sheet.

TAP_PADS = {"STEP_TAP_MCU": 40, "ARM_GATE_TAP_MCU": 26}
TAP_SOURCES = {"STEP_TAP_MCU": "STEP", "ARM_GATE_TAP_MCU": "ARM_GATE_X"}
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
    assert mcu_pin_of(graph, mcu, "STEP_TAP_MCU") in timer_external_clock_pins()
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
    """Task 9 review 1, M-1 (ruling F-R19). wl_juicer/supervisor.py gate_open_from_level()
    claims an open trace into the buffer reads closed. That rests on one resistor from ARM_GATE_X
    to GND (gen_juicer_sequencer.py _place_taps()): the LVC input leaks at most 5 uA (TI
    SCES366L Sec.6.5, II), so the floating input sits at most 5 uA x R, and R <= 100k keeps
    that <= 0.5 V, under VIL = 0.8 V at VCC 3.0-3.6 V (Sec.6.3)."""
    pulls = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
             and {graph.pin_net[(r, p)] for p in graph.comp_pins[r]} == {"ARM_GATE_X", "GND"}]
    assert len(pulls) == 1, f"ARM_GATE_X has {len(pulls)} resistors to GND: {pulls}"
    assert _resistor_value_ohms(pulls[0]) <= 100e3, (pulls[0], _resistor_value_ohms(pulls[0]))


# ------------------------------------------- the isolated status link and the button (Task 10)
#
# STATUS_TX_MCU (PA2, pad 13, USART2_TX on AF1) feeds one TI ISO7710DWR (SLLSER9E, Rev. E): box
# side on +3V3/GND; host side on STATUS_VCC2_ISO/GND_ISO, powered from the USB-serial adapter's
# VCC through the cable. Fix round 1 (ruling F-R20) protects the panel pins on the isolated side,
# as R-L62 does at the BNCs: OUT -> STATUS_OUT_ISO -> 1k -> STATUS_TXD_ISO; the cable's VCC,
# STATUS_VCC_ISO, reaches VCC2 through a series Schottky (BAT54) against a reversed cable; and a
# bidirectional ESD array (TPD2E1B06) clamps STATUS_TXD_ISO and STATUS_VCC_ISO to GND_ISO, never
# to GND or CHASSIS. STATUS_VCC_ISO, STATUS_TXD_ISO and GND_ISO leave through a shielded M8 3-pin
# receptacle (Amphenol LTW M8S-03PMMR-SF8001) whose shell lands on CHASSIS, as the BNC shells do.
# The button: TUBE_RESET_SW has 10k to +3V3, 100nF and the switch to GND, and reaches PB15
# (pad 27, TUBE_RESET_N) through 1k (review 1, M-9).

STATUS_ISO_NETS = {"STATUS_VCC_ISO", "STATUS_TXD_ISO", "GND_ISO"}         # J12's three contacts
ISO_DOMAIN = STATUS_ISO_NETS | {"STATUS_VCC2_ISO", "STATUS_OUT_ISO"}      # all of the host side
ISOLATOR_LIB = "wl-juicer:ISO7710DW"
ESD_LIB = "wl-juicer:TPD2E1B06"
SCHOTTKY_LIB = "Diode:BAT54C"          # Nexperia BAT54C,215; pins 1 A1, 2 A2, 3 common K (Table 2)
# Each isolation barrier on the board, as the pin sets on either side of it. Within one side every
# pin is treated as joined (ESD structures and the supply rails tie them); across the barrier
# nothing conducts: TI SLLSER9E Sec.5.6 "Insulation Specifications", RIO > 10^12 ohm at 500 V, 25 C,
# and CIO ~0.4 pF. The pin numbers are the DW-16 package's (Sec.4, "Pin Functions").
BARRIERS = {ISOLATOR_LIB: (frozenset({"1", "3", "4", "7"}), frozenset({"9", "13", "14", "16"}))}
# Parts that block DC between every pair of their pins. A feedthrough capacitor passes DC through
# its centre conductor (pins 1 and 3) and blocks it only to its case (pin 2).
DC_BLOCKING = {"Device:C", "Device:C_Small", "Device:C_Polarized", "Device:C_Polarized_Small"}
DC_PARTIAL = {"Device:C_Feedthrough": (frozenset({"1", "3"}), frozenset({"2"}))}
# Every net the isolated side must stay away from.
NOT_ISOLATED = {"GND", "CHASSIS", "+3V3", "+5V", "+5V_ABD", "VBAT"}


def dc_groups(graph, ref, barriers=BARRIERS):
    """The pins of one part that DC can pass between, as a list of pin sets. A connector's
    contacts are each their own conductor on the board; a capacitor joins nothing; an isolator
    joins each side only; every other part -- resistor, switch, diode, TVS, transistor, IC -- is
    taken to join all of its pins, which is the conservative reading for this test."""
    lib = graph.lib_id[ref]
    pins = list(graph.comp_pins[ref])
    if lib in DC_BLOCKING:
        return [{p} for p in pins]
    if lib.split(":", 1)[0].startswith("Connector"):
        return [{p} for p in pins]
    split = barriers.get(lib) or DC_PARTIAL.get(lib)
    if split:
        groups = [set(side) & set(pins) for side in split]
        rest = set(pins) - set().union(*split)
        return [g for g in groups if g] + [{p} for p in rest]
    return [set(pins)]


def passive_reach(graph, seeds, barriers=BARRIERS, extra_parts=()):
    """Every net a DC current could reach from `seeds`, through any part's DC-conducting pin
    groups (dc_groups). Rails are NOT cuts here: reaching one is the finding. `extra_parts`
    adds stand-in two-terminal resistors, (name, net_a, net_b), for the negative controls."""
    edges = defaultdict(set)
    for ref in graph.comp_pins:
        for group in dc_groups(graph, ref, barriers):
            nets = {graph.pin_net[(ref, p)] for p in group}
            for n in nets:
                edges[n] |= nets
    for _name, a, b in extra_parts:
        edges[a].add(b)
        edges[b].add(a)
    seen, todo = set(seeds), list(seeds)
    while todo:
        for n in edges[todo.pop()] - seen:
            seen.add(n)
            todo.append(n)
    return seen


def parts_on(graph, net):
    return sorted({r for r, _p in graph.net_pins.get(net, ())})


def pin_nets(graph, ref):
    return {p: graph.pin_net[(ref, p)] for p in graph.comp_pins[ref]}


def barrier_crossings(graph, pins_of=None):
    """Every part with a pin in ISO_DOMAIN and a pin outside it, as {ref: nets}. A no-connect pin
    is not in the graph, so it cannot count. `pins_of` overrides pin_nets for a mutant."""
    pins_of = pins_of or {r: pin_nets(graph, r) for r in graph.comp_pins}
    out = {}
    for ref, nets in pins_of.items():
        values = set(nets.values())
        if values & ISO_DOMAIN and values - ISO_DOMAIN:
            out[ref] = sorted(values)
    return out


def connector_pins_ok(nets):
    """J12, pad by pad. Amphenol LTW M8S-XXPMMR-SF8001 Rev C: the "Pin Assignments Front View"
    numbers the 3P insert 3 upper-left, 1 upper-right, 4 bottom; the mounted front view (zone E),
    the back view (zone E7), the section view (zone C5) and the 4P PCB layout show that insert
    turned 180 deg on the board, its narrow (upper) contacts bending down on the far row. So pad 2,
    the lone far hole, is contact 4; seen from the face with the board below, pad 1 (KiCad -y)
    is contact 1 and pad 3 contact 3 (Task 10 review 1, "The M8 pin mapping ... settled"). The
    cordset M8S-03BFFM-SL7Dxx Rev F colours them 1 brown, 3 blue, 4 black."""
    return (nets.get("1") == "STATUS_VCC_ISO" and nets.get("2") == "STATUS_TXD_ISO"
            and nets.get("3") == "GND_ISO" and nets.get("SH") == "CHASSIS")


@pytest.fixture(scope="module")
def isolator(graph):
    refs = sorted(r for r, lib in graph.lib_id.items() if lib == ISOLATOR_LIB)
    assert len(refs) == 1, refs
    return refs[0]


@pytest.fixture(scope="module")
def status_conn(graph):
    refs = sorted({r for net in STATUS_ISO_NETS for r in parts_on(graph, net)
                   if graph.lib_id[r].split(":", 1)[0].startswith("Connector")})
    assert len(refs) == 1, refs
    return refs[0]


def test_the_isolated_side_has_no_dc_path_to_gnd_or_chassis(graph):
    """The box floats (parent spec Sec.7.2). The host's adapter ground is the task computer's,
    often mains earth, so any DC path from GND_ISO to the box's 0 V or to CHASSIS would tie the
    floating box to earth -- the loop that hid the BNC defect. GND reaches CHASSIS only through
    R13's 1M; nothing on the isolated side may add a second path, or reach either. The walk
    crosses the fix-round-1 protection parts (series R, Schottky, ESD array), joining all of
    each part's pins, and still stops at the barrier."""
    assert ISO_DOMAIN <= set(graph.net_pins), sorted(ISO_DOMAIN - set(graph.net_pins))
    reach = passive_reach(graph, ISO_DOMAIN)
    assert not reach & NOT_ISOLATED, sorted(reach & NOT_ISOLATED)
    assert reach == ISO_DOMAIN, sorted(reach)
    # and GND_ISO on its own, by name: DC-isolated from GND and from CHASSIS (Step 9f's rule
    # that GND meets CHASSIS only through R13 holds with the computer's ground attached)
    assert not passive_reach(graph, {"GND_ISO"}) & {"GND", "CHASSIS"}


def test_the_dc_isolation_check_sees_a_bleed_resistor_and_a_missing_barrier(graph):
    """NEGATIVE CONTROLS. A 1M from GND_ISO to CHASSIS (the shield 'helpfully' grounded) must
    reach CHASSIS and, through R13, GND. And with the isolator's barrier not declared, the walk
    must cross it to +3V3 and GND: the isolation is the barrier's, and nothing else's."""
    reach = passive_reach(graph, ISO_DOMAIN, extra_parts=[("R_BLEED", "GND_ISO", "CHASSIS")])
    assert {"CHASSIS", "GND"} <= reach, sorted(reach)
    reach = passive_reach(graph, ISO_DOMAIN, barriers={})
    assert {"+3V3", "GND"} <= reach, sorted(reach)


def test_the_isolator_is_the_only_part_that_crosses_the_barrier(graph, isolator, status_conn):
    """Every part with a pin on the host side has all its pins on the host side, except the
    isolator (whose side 1 is the box) and J12 (whose shell is CHASSIS). This is the DC test's
    blind spot closed (review 1, M-5b): a capacitor joins nothing in passive_reach, so a Y-cap
    from STATUS_VCC2_ISO or GND_ISO to GND -- an AC path from the computer's earth into the
    box's 0 V -- passed every other test. Adding one must be a conscious change to this test."""
    crossing = barrier_crossings(graph)
    assert set(crossing) == {isolator, status_conn}, crossing
    assert set(pin_nets(graph, status_conn).values()) - ISO_DOMAIN == {"CHASSIS"}


def test_the_crossing_check_rejects_a_y_capacitor(graph, isolator, status_conn):
    """NEGATIVE CONTROL: the board's parts plus a 1nF from GND_ISO to GND, and plus one from
    STATUS_VCC2_ISO to CHASSIS; each must be named as a crossing."""
    for a, b in (("GND_ISO", "GND"), ("STATUS_VCC2_ISO", "CHASSIS")):
        pins_of = {r: pin_nets(graph, r) for r in graph.comp_pins}
        pins_of["C_Y_MUTANT"] = {"1": a, "2": b}
        assert "C_Y_MUTANT" in barrier_crossings(graph, pins_of)


def test_the_barrier_sides_are_the_datasheets(graph, isolator):
    """BARRIERS names pins by number; the symbol names them, and both must agree with TI
    SLLSER9E Sec.4 'Pin Functions', DW column: VCC1 3, GND1 1 and 7, IN 4; VCC2 14, GND2 9 and 16,
    OUT 13; every other pin NC."""
    lib, sym = ISOLATOR_LIB.split(":")
    names = {n: p.name for n, p in unit_pins(extract_symbol(lib, sym), sym, 1).items()}
    side1, side2 = BARRIERS[ISOLATOR_LIB]
    assert {names[p] for p in side1} == {"VCC1", "GND1", "IN"}
    assert {names[p] for p in side2} == {"VCC2", "GND2", "OUT"}
    assert {n for n, name in names.items() if name == "NC"} == \
        {str(i) for i in range(1, 17)} - side1 - side2


def test_the_isolator_is_box_on_3v3_host_on_the_cable_and_defaults_high(graph, isolator):
    """Box side on +3V3/GND with STATUS_TX_MCU in; host side on STATUS_VCC2_ISO/GND_ISO with
    STATUS_OUT_ISO out. The part is the default-HIGH ISO7710, never the F suffix:
    SLLSER9E Table 7-2, 'When VCC1 is unpowered, a channel output assumes the logic state based
    on the selected default option. Default is High for ISO7710 and Low for ISO7710F', and 'When
    IN is open ... Default is High for ISO7710'. HIGH is a UART's idle, so a box that is off, in
    reset (PA2 analog), or not yet configured shows the host an idle line, never a break."""
    nets = pin_nets(graph, isolator)
    assert nets["3"] == "+3V3" and {nets["1"], nets["7"]} == {"GND"}
    assert nets["4"] == "STATUS_TX_MCU" and nets["13"] == "STATUS_OUT_ISO"
    assert nets["14"] == "STATUS_VCC2_ISO" and {nets["9"], nets["16"]} == {"GND_ISO"}
    block = next(b for path in sorted(SHEETS.glob("*.kicad_sch"))
                 for b in _symbol_blocks(path.read_text())
                 if f'(property "Reference" "{isolator}"' in b)
    value = re.search(r'\(property "Value" "([^"]+)"', block).group(1)
    assert value == "ISO7710DWR", value
    assert graph.pin_type[(isolator, "4")] == "input" and graph.pin_type[(isolator, "13")] == "output"
    # the host side's decoupling (SLLSER9E Table 8-1 asks 0.1 uF), after the Schottky; the box
    # side's sits on +3V3/GND, which is every decoupling cap on the board, so only the host
    # side's can be told apart by its nets. It is 1 uF rated >= 10 V (re-review 1, N-2): a strike
    # on a bare pin with the cable off charges it through the Schottky until the array's VCC
    # channel breaks down at 7-9.5 V (SLVSC77D Sec.6.5), above VCC2's 6 V absolute maximum
    # (SLLSER9E Sec.5.1); 8 kV on 150 pF is 1.2 uC, which raises 1 uF by <= 1.2 V.
    host = [r for r, lib in graph.lib_id.items() if lib == "Device:C"
            and set(pin_nets(graph, r).values()) == {"STATUS_VCC2_ISO", "GND_ISO"}]
    assert len(host) == 1, host
    value = _value(host[0])
    m = re.match(r"(\d+(?:\.\d+)?)([pnu])F\b", value)
    assert m and float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6}[m.group(2)] >= 1e-6, value
    rated = re.search(r"(\d+(?:\.\d+)?)V\b", value)
    assert rated and float(rated.group(1)) >= 10, f"{host[0]} = {value!r}: no rating >= 10 V"


def test_the_panel_pins_have_series_resistance_a_reverse_guard_and_a_clamp(graph, isolator,
                                                                            status_conn):
    """Ruling F-R20 (review 1, I-1), so that parent Sec.7.5's "series resistance and clamps at
    every panel pin (IO-001)" is true of J12 too:
      - 470R-1k from the isolator's OUT to the TXD contact, and nothing else on either net but the
        clamp and the contact;
      - a common-cathode Schottky pair, BAT54C (re-review 1, N-3): anode 1 on the cable's VCC,
        anode 2 on GND_ISO, the common cathode on VCC2. Diode 1 blocks a reversed cable (VCC2 at
        -3.3 or -5 V against GND2, absolute minimum -0.5 V, SLLSER9E Sec.5.1); diode 2 clamps
        VCC2 at a Schottky's drop at uA, ~-0.1 to -0.2 V, instead of leaving it to the
        isolator's undocumented internal junction;
      - one bidirectional ESD array, TI TPD2E1B06 (SLVSC77D), wired as its Routing Option 1
        (Figure 13: pins 1 and 4 to ground, lines on 2 and 5), across TXD and VCC to GND_ISO --
        never to GND or CHASSIS (the crossing test above holds that)."""
    series = [r for r, lib in graph.lib_id.items() if lib == "Device:R"
              and set(pin_nets(graph, r).values()) == {"STATUS_OUT_ISO", "STATUS_TXD_ISO"}]
    assert len(series) == 1 and 470 <= _resistor_value_ohms(series[0]) <= 1000, series
    assert parts_on(graph, "STATUS_OUT_ISO") == sorted([isolator, series[0]])
    diodes = [r for r, lib in graph.lib_id.items() if lib == SCHOTTKY_LIB
              and ISO_DOMAIN & set(pin_nets(graph, r).values())]
    assert len(diodes) == 1, diodes
    assert pin_nets(graph, diodes[0]) == {"1": "STATUS_VCC_ISO", "2": "GND_ISO",
                                          "3": "STATUS_VCC2_ISO"}
    arrays = [r for r, lib in graph.lib_id.items() if lib == ESD_LIB]
    esd = [r for r in arrays if ISO_DOMAIN & set(pin_nets(graph, r).values())]
    assert len(esd) == 1, esd
    # The others -- on J13's PRIME and PURGE leads (Task 12 fix round 1) and on J6's encoder leads
    # (D201, D202; Step 9n fix round 1) -- are all on the box's side: one array, and one only, on
    # the isolated domain.
    assert len(arrays) == 4, arrays
    assert all(not ISO_DOMAIN & set(pin_nets(graph, r).values()) for r in arrays if r != esd[0])
    nets = pin_nets(graph, esd[0])
    assert nets["1"] == nets["4"] == "GND_ISO", nets
    assert {nets["2"], nets["5"]} == {"STATUS_TXD_ISO", "STATUS_VCC_ISO"}, nets
    assert set(nets) == {"1", "2", "4", "5"}, nets          # 3 and 6 NC (Sec.5 Pin Functions)
    assert parts_on(graph, "STATUS_TXD_ISO") == sorted([series[0], esd[0], status_conn])
    assert parts_on(graph, "STATUS_VCC_ISO") == sorted([diodes[0], esd[0], status_conn])


def test_the_status_connector_shell_is_on_chassis_and_its_pads_are_the_drawings(graph, status_conn):
    """The M8 receptacle's metal shell and nut bond the cable's braid to the enclosure at the
    point of entry, as each BNC shell does (gen_juicer_interface.py, J1/J2 'Ext' -> CHASSIS). Its
    three contacts carry the isolated nets only, pad by pad (connector_pins_ok's docstring has
    the drawing views)."""
    nets = pin_nets(graph, status_conn)
    assert graph.lib_id[status_conn] == "Connector_Generic_Shielded:Conn_01x03_Shielded"
    assert nets["SH"] == "CHASSIS"
    assert nets["1"] == "STATUS_VCC_ISO" and nets["2"] == "STATUS_TXD_ISO" and nets["3"] == "GND_ISO"
    assert connector_pins_ok(nets)


def test_the_pad_check_rejects_pads_1_and_3_swapped(graph, status_conn):
    """NEGATIVE CONTROL (review 1, mutant M9): J12 with pads 1 and 3 swapped -- the reversed
    supply the Schottky guards against -- must fail the pad check."""
    nets = dict(pin_nets(graph, status_conn))
    nets["1"], nets["3"] = nets["3"], nets["1"]
    assert not connector_pins_ok(nets)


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
