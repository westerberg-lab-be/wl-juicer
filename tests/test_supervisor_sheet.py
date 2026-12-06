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

from tests.test_netlist import GEN, build_graph

REPO_ROOT = Path(__file__).parents[1]
PINS = json.loads((REPO_ROOT / "hardware" / "mcu" / "stm32g030c8_pins.json").read_text())
PAD = {p["pad"]: p for p in PINS["pads"]}
SENSORS_GEN = GEN / "gen_juicer_sensors.py"

# Every net the MCU transmits a UART frame on. Task 10 adds STATUS_TX_MCU.
UART_TX_NETS = {"ABD_IN"}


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
    # Task 8 review 1, M-2: the overflow clear's idle level rests on R94 as CFG_PULSE's rests
    # on R96; without it the HCT input floats and the latch can be cleared spuriously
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
    pull-up (DS12991 Table 48), which beat R96's 100k to a guaranteed HCT HIGH, so CFG_PULSE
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
