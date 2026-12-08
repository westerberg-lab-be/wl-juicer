"""The battery power path after Step 9g (ruling R-L63), checked as topology.

WHY THIS FILE EXISTS. The power-path verification of 2026-12-06 (ngspice, Vishay's own
SI4435DDY model, a behavioural LTC4412HV) found three things the sheet could not show:

  * SW1 hard-switched Q1's gate, so every switch-on charged VBAT's bulk through Q1 at
    63-85 A, at or past the SI4435DDY's pulsed rating (IMPORTANT-2; ~118 A estimated for a
    hard-switched SiR167DP);
  * a short across the supplying pack's plate fed 55-78 A backwards through its ideal-diode
    FET and Q1 for 10-120 us, past the SI4435DDY's IDM of 50 A (IMPORTANT-1);
  * at 2 uH of pack lead the same event rang PACK_x to -14.6 V, past the LTC4412HV's -14 V
    VIN limit (Minor-3).

Step 9g answers them with (a) an RC soft-start on Q1's gate (series R from SW1, C to the
source, C to the drain), (b) the three P-FETs changed to the Vishay SiRA01DP (IDM -150 A at
100 us, PowerPAK SO-8; fix round 1, ruling R-L67, replaced round 0's SiR167DP) and (c) a
Schottky from GND to each fused pack node; fix round 1 added (d) 1k in series from each
LTC4412HV GATE to its FET's gate. Step 9m (ruling R-L75) replaced both LTC4412HVs with ADI's
LTC4414 (U4, U5; MS8), wired as 4414fc's Figure 5, and kept (d). These checks
read connectivity with test_netlist.build_graph() (the house idiom: a net is every pin
carrying the same global label) and find every part by its role, not its reference, so a
renumbering cannot make them check the wrong part. The waveforms are
hardware/spice/power_path.py's (tests/test_spice_power_path.py runs it).
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import SHEETS, _symbol_blocks, build_graph  # noqa: E402
from wl_juicer.supervisor import VBAT_OFF_MV  # noqa: E402

FET_LIB = "Transistor_FET:Si7141DP"      # stock P-channel PowerPAK SO-8: S 1-3, G 4, D 5
FET_VALUE = "SIRA01DP-T1-GE3"           # fix round 1 (ruling R-L67); was SIR167DP-T1-GE3
FET_FOOTPRINT = "Package_SO:PowerPAK_SO-8_Single"
SCHOTTKY_LIB = "Device:D_Schottky"       # 1 = K, 2 = A
SCHOTTKY_VALUE = "MBRS540T3G"
SCHOTTKY_FOOTPRINT = "Diode_SMD:D_SMC"
# Step 9m (ruling R-L75): the per-pack controller. Was Power_Management:LTC4412xS6,
# LTC4412HVIS6#TRMPBF, on Package_TO_SOT_SMD:TSOT-23-6 (GATE pin 5).
CTL_LIB = "wl-juicer:LTC4414"
CTL_RETIRED_LIB = "Power_Management:LTC4412xS6"
CTL_VALUE = "LTC4414IMS8#TRPBF"
CTL_FOOTPRINT = "wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8"
CTL_GATE_PIN = "8"


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def props():
    """ref -> {property: value}, read from the same sheets build_graph() reads."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            p = dict(re.findall(r'\(property "([^"]+)" "([^"]*)"', block))
            out[p["Reference"]] = p
    return out


def _parts_on(g, net):
    return sorted({ref for ref, _ in g.net_pins.get(net, ())})


def _two_pin_between(g, a, b, lib):
    """Every part of `lib` with one pin on `a` and the other on `b`."""
    out = []
    for ref, lid in g.lib_id.items():
        if lid != lib:
            continue
        nets = {g.pin_net[(ref, p)] for p in g.comp_pins[ref]}
        if nets == {a, b}:
            out.append(ref)
    return sorted(out)


def _fets(g):
    """The P-FETs on the power path: every FET with a pin on VCELL."""
    return sorted({ref for ref, _ in g.net_pins["VCELL"] if g.lib_id[ref].startswith("Transistor_FET:")})


def _fet_nets(g, ref):
    return {"S": g.pin_net[(ref, "1")], "G": g.pin_net[(ref, "4")], "D": g.pin_net[(ref, "5")]}


def test_the_three_power_path_fets_are_the_sira01dp(graph, props):
    fets = _fets(graph)
    assert len(fets) == 3, f"expected Q1 and two ideal-diode FETs on VCELL, found {fets}"
    for ref in fets:
        assert graph.lib_id[ref] == FET_LIB, (ref, graph.lib_id[ref])
        assert props[ref]["Value"] == FET_VALUE, (ref, props[ref]["Value"])
        assert props[ref]["Footprint"] == FET_FOOTPRINT, (ref, props[ref]["Footprint"])
        assert sorted(graph.comp_pins[ref]) == ["1", "2", "3", "4", "5"], ref


def test_each_fet_sits_the_right_way_round(graph):
    """Q1: S = VCELL, D = VBAT. Each ideal-diode FET: S = VCELL, D = its fused pack node,
    G = PACK_x_FET_G, its controller's GATE through the series 1k (fix round 1) -- the body
    diode conducts pack -> VCELL (Step 9e)."""
    roles = {}
    for ref in _fets(graph):
        n = _fet_nets(graph, ref)
        assert n["S"] == "VCELL", (ref, n)
        assert all(graph.pin_net[(ref, p)] == "VCELL" for p in ("1", "2", "3")), ref
        roles[n["D"]] = n["G"]
    assert roles == {"VBAT": "PWR_GATE", "PACK_A": "PACK_A_FET_G", "PACK_B": "PACK_B_FET_G"}, roles


def test_q1s_gate_is_soft_started_through_its_own_rc(graph, props):
    """(a): SW1 no longer drives Q1's gate directly. PWR_SW reaches PWR_GATE only through
    the 100k; PWR_GATE carries 100 nF to the source (VCELL) and 10 nF to the drain (VBAT)."""
    r = _two_pin_between(graph, "PWR_SW", "PWR_GATE", "Device:R")
    cgs = _two_pin_between(graph, "PWR_GATE", "VCELL", "Device:C")
    cgd = _two_pin_between(graph, "PWR_GATE", "VBAT", "Device:C")
    assert len(r) == 1 and props[r[0]]["Value"] == "100k", r
    assert len(cgs) == 1 and props[cgs[0]]["Value"].startswith("100nF"), cgs
    assert len(cgd) == 1 and props[cgd[0]]["Value"].startswith("10nF"), cgd
    on_sw = _parts_on(graph, "PWR_SW")
    sw = [ref for ref in on_sw if graph.lib_id[ref] == "Switch:SW_SPDT"]
    assert len(sw) == 1 and set(on_sw) == {sw[0], r[0]}, on_sw
    assert set(_parts_on(graph, "PWR_GATE")) == {r[0], cgs[0], cgd[0]} | {
        ref for ref in _fets(graph) if _fet_nets(graph, ref)["D"] == "VBAT"}


def test_sw1s_common_is_the_parts_common(graph, props):
    """Task 11 (BOM lock). SW1 is a Wurth 450301014042, SPDT, whose COM is its centre pin,
    numbered 1 on the part (data sheet rev 001.003 p.1). Switch:SW_SPDT's common is pin 2, so
    SW1 sits on a land with pads 1 and 2 swapped. Before Task 11 a DPDT symbol put GND on the
    part's COM and VCELL on a throw: one switch position shorted the pack. This pins down
    the three nets and the land together, so neither can drift alone."""
    sw = "SW1"
    assert graph.lib_id[sw] == "Switch:SW_SPDT"
    assert {p: graph.pin_net[(sw, p)] for p in ("1", "2", "3")} == {
        "1": "GND", "2": "PWR_SW", "3": "VCELL"}
    assert props[sw]["Footprint"] == "wl-juicer:SW_Wuerth_WS-SLTV_450301014042_COM-on-pad2"
    land = (Path(__file__).parents[1] / "hardware" / "lib" / "wl-juicer.pretty"
            / "SW_Wuerth_WS-SLTV_450301014042_COM-on-pad2.kicad_mod").read_text()
    at = dict(re.findall(r'\(pad "(\d)" thru_hole \w+\s*\(at (-?[\d.]+) ', land))
    assert at == {"1": "-2.54", "2": "0", "3": "2.54"}, at   # pad 2, the centre, is COM


def test_the_soft_start_caps_are_rated_for_the_rail(props, graph):
    """Both caps see up to VCELL (8.45 V), and VGS(Q1) reaches -8.3 V (power_path.py, every
    case): rated 50 V, X7R, the house small-cap footprint."""
    for a, b in (("PWR_GATE", "VCELL"), ("PWR_GATE", "VBAT")):
        (ref,) = _two_pin_between(graph, a, b, "Device:C")
        assert "50V" in props[ref]["Value"], (ref, props[ref]["Value"])


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_pack_node_has_its_surge_schottky_to_gnd(graph, props, pack):
    """(c): anode on GND, cathode on the fused pack node, so the lead's current has a path
    when the ideal-diode FET turns off and PACK_x cannot ring below about -1 V (the
    LTC4412HV's VIN absolute minimum is -14 V)."""
    found = _two_pin_between(graph, pack, "GND", SCHOTTKY_LIB)
    assert len(found) == 1, (pack, found)
    (ref,) = found
    assert graph.pin_net[(ref, "1")] == pack and graph.pin_net[(ref, "2")] == "GND", ref
    assert props[ref]["Value"] == SCHOTTKY_VALUE, props[ref]["Value"]
    assert props[ref]["Footprint"] == SCHOTTKY_FOOTPRINT, props[ref]["Footprint"]


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_controller_gate_reaches_its_fet_through_1k_and_nothing_else(graph, props, pack):
    """Fix round 1 (ruling R-L67, review I-5), kept at Step 9m (ruling R-L75): PACK_x_GATE is
    the controller's GATE pin and one 1k, nothing else; PACK_x_FET_G is that 1k and the FET's
    gate, nothing else. Fitted for the LTC4412HV's pin below GND; with the LTC4414 it is kept
    on the evidence gen_juicer_power.py's (d) gives. It adds no leakage to GND, which is why
    there is still no clamp (power_path.py)."""
    on_pin = _parts_on(graph, f"{pack}_GATE")
    on_fet = _parts_on(graph, f"{pack}_FET_G")
    (r,) = _two_pin_between(graph, f"{pack}_GATE", f"{pack}_FET_G", "Device:R")
    assert props[r]["Value"] == "1k", props[r]["Value"]
    assert sorted(graph.lib_id[x] for x in on_pin) == ["Device:R", CTL_LIB], on_pin
    assert sorted(graph.lib_id[x] for x in on_fet) == ["Device:R", FET_LIB], on_fet
    (u,) = [x for x in on_pin if x != r]
    assert graph.pin_net[(u, CTL_GATE_PIN)] == f"{pack}_GATE", "the LTC4414's GATE is pin 8"
    (q,) = [x for x in on_fet if x != r]
    assert graph.pin_net[(q, "4")] == f"{pack}_FET_G", "the FET's gate is pin 4"


def _controllers(graph):
    return sorted({ref for (ref, _p) in graph.pin_net if graph.lib_id.get(ref) == CTL_LIB})


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_each_pack_has_one_ltc4414_wired_as_its_data_sheets_figure_5(graph, props, pack):
    """Step 9m (ruling R-L75). 4414fc p.2 (MS8: 1 STAT, 2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE,
    7 VIN, 8 GATE) and Figure 5, "Dual Battery Load Sharing" (p.11): VIN on the pack, SENSE on
    the load (VCELL), CTL and GND on GND. STAT is left open (open drain, p.5; nothing reads
    it) and pins 4/5 are NC: none of the three may land on a net."""
    mine = [u for u in _controllers(graph) if graph.pin_net.get((u, "7")) == pack]
    assert len(mine) == 1, (pack, mine)
    (u,) = mine
    want = {"2": "GND", "3": "GND", "6": "VCELL", "7": pack, "8": f"{pack}_GATE"}
    got = {p: graph.pin_net.get((u, p)) for p in ("1", "2", "3", "4", "5", "6", "7", "8")}
    assert got == dict(want, **{"1": None, "4": None, "5": None}), (u, got)
    assert props[u]["Value"] == CTL_VALUE, props[u]["Value"]
    assert props[u]["Footprint"] == CTL_FOOTPRINT, props[u]["Footprint"]


def test_there_are_exactly_two_controllers_and_no_ltc4412_is_left(graph, props):
    """The negative control for the two checks above: they find the controller by its pins,
    so a sheet that still carried an LTC4412xS6 (pin 1 VIN, pin 5 GATE) beside the LTC4414s
    would not trip them. Exactly two LTC4414s, and no LTC4412 symbol or value on any sheet."""
    assert _controllers(graph) == ["U4", "U5"], _controllers(graph)
    stale = sorted(ref for ref, p in props.items()
                   if "LTC4412" in p.get("Value", "") or ref in graph.lib_id
                   and graph.lib_id[ref] == CTL_RETIRED_LIB)
    assert not stale, stale
    assert not any(CTL_RETIRED_LIB in p.read_text() for p in SHEETS.glob("*.kicad_sch"))


def test_the_bench_runs_the_sheets_controller(graph):
    """power_path.CONTROLLER is the bench's controller of record and netlist()'s default:
    since Step 9m ADI's LTC4414 model, the part U4/U5 carry. The Step 9g bench (CASES,
    BEFORE_CASES, REJECTED_CASES, the r2_behavioural rows) keeps the behavioural LTC4412HV it
    ran, named explicitly, so its figures stay the ones the spec quotes; a case that lost its
    explicit controller would silently move to the LTC4414 and fail to run in ngspice."""
    spice = REPO_ROOT / "hardware" / "spice"
    if str(spice) not in sys.path:
        sys.path.insert(0, str(spice))
    import power_path

    assert power_path.CONTROLLER == "ltc4414_adi"
    assert graph.lib_id["U4"] == graph.lib_id["U5"] == f"wl-juicer:{power_path.SHEET_CONTROLLER_PART}"
    default = power_path.netlist("default", **power_path._plate_short("Bsup", 0.5e-6, "typ"))
    assert "LTC4414.sub" in default and " LTC4414\n" in default + "\n", "default is not the LTC4414"
    assert "ltc4412hv_behavioural" not in default and "LTC4412B" not in default
    step9g = [kw for _n, kw, _c in power_path.CASES + power_path.BEFORE_CASES
              + power_path.REJECTED_CASES]
    step9g += [kw for n, kw in power_path.ROUND2_CASES if n.startswith("r2_behavioural_")]
    assert step9g and all(kw.get("controller") == power_path.STEP9G_CONTROLLER for kw in step9g)


def test_the_spice_bench_takes_its_values_from_the_sheet(graph, props):
    """hardware/spice/power_path.py is a hand transcription; this ties it to the netlist, so
    the bench cannot drift from the schematic unnoticed (the bnc_loops.py idiom)."""
    spice = REPO_ROOT / "hardware" / "spice"
    if str(spice) not in sys.path:
        sys.path.insert(0, str(spice))
    import power_path

    bad = []
    for ref, (value, nets) in sorted(power_path.SHEET.items()):
        on = {graph.pin_net[(ref, p)] for p in graph.comp_pins.get(ref, ())}
        got = props.get(ref, {}).get("Value")
        if got != value or on != nets:
            bad.append(f"{ref}: sheet {got!r} on {sorted(on)}, bench {value!r} on {sorted(nets)}")
    assert not bad, "\n".join(bad)


# ---- Step 9m fix round 1 (review 1, I-1; ruling R-L76): the empty-slot `packs=` reading ----
# Every source of current into an empty slot's fused node (PACK_x), at its data sheet maximum.
# Nothing that SINKS current from the node is credited: the MBRS540T3G's reverse leakage and the
# capacitors' leakage only pull it lower, and no data sheet guarantees a minimum leakage.
#   LTC4414 VIN pin (U4/U5 pin 7), current out of VIN with VIN unpowered: ILEAK -10 uA max
#     (4414fc p.2, "VIN = 0V, SENSE = 28V"; no full-range bullet, so a 25 C figure). p.4 G04
#     gives the typical curve: IVIN about -1.3 uA at 25 C, -1.45 at 66 C, -1.6 at 125 C, +12 %
#     to 66 C. Hot it is taken as 2 x the 25 C maximum, eight times the typical curve's growth
#     to 66 C and four times its growth to 125 C; and at SENSE 28 V, against this box's 8.45 V.
#   SiRA01DP drain (Q2/Q5 pin 5): IDSS -1 uA max at 25 C, -15 uA at TJ 70 C (Vishay 75510
#     p.2, both at VDS -30 V, against this box's 8.45 V); 70 C covers the 66 C interior.
#   SiRA01DP gate: IGSS 100 nA max (75510 p.2, 25 C), counted as if it all reached the drain,
#     and x10 hot (no hot figure is published).
#   STM32G030 PA1/PA7 (the divider's tap): Ilkg +-70 nA, "All except FT_e", 0 < VIN <= VDDIO1
#     (DS12991 Rev 6 Table 48; PA1 is FT_ea with its booster left disabled, firmware plan).
#     Table 48's footnote puts the whole product's pad leakage at 10 uA + n x Ilkg(max); were
#     all 10 uA at PA1/PA7 it would add 0.30 V (10 uA x 7.5k x 4), the hot case 1.85 V, 1.15 V
#     under 3.00 V, still past THRESHOLD_MARGIN_V (re-review 1, N-3). Not added: it is a sum over
#     every pad, not a figure for one.
EMPTY_SLOT_SOURCES_UA = {25: {"LTC4414 VIN": 10.0, "IDSS": 1.0, "IGSS": 0.1},
                         66: {"LTC4414 VIN": 20.0, "IDSS": 15.0, "IGSS": 1.0}}
MCU_ILKG_UA = 0.07
# The reading's own error, high side (hardware/part-selection.md Sec.10.6, VBAT's budget, which
# PA1/PA7 share but for their 1 % E96 strings): proportional -- the string's total resistance
# +1 %, its ratio +1.5 % (1.5 x tolerance), its TCR at an assumed 100 ppm/C over 25 -> 66 C,
# x1.5 (0.6 %), and the VREFINT/VDDA terms at 66 C taken whole, 155.8 mV / 6.70 V (2.33 %);
# absolute -- ADC TUE 6.5 LSB at VDDA 3.503 V, x4 (22.2 mV), noise 3.6 mV, and the pin leakage
# through the tap's Thevenin resistance (added below from the netlist's values).
READ_GAIN_HI = 1.01 * 1.015 * 1.006 * (1 + 155.8 / 6700)
READ_GAIN_LO = 0.99 * 0.985 * 0.994 * (1 - 155.8 / 6700)
READ_ABS_MV = 6.5 * 3503 / 4096 * 4 + 3.6
# The lowest live pack the reader must still call present (ruling R-L77): `packs=` is reporting
# only, so the threshold need hold only across the operating range, whose documented floors are
# the design's empty pack, 6.4 V (spec Sec.5, part-selection Sec.6.1), and the supervisor floor,
# VBAT_OFF_MV = 6700 (ruling F-R17). The lower one governs. A pack below them is outside
# operation; reading it as "no pack" is harmless, since ARM follows `vbat`. No NP-F vendor
# publishes a cut-off (spec Sec.5.4), so no pack's own protection is used here.
EMPTY_PACK_V = 6.4
LIVE_PACK_FLOOR_V = min(EMPTY_PACK_V, VBAT_OFF_MV / 1000)
# Why 1 V (re-review 1, N-4): it must absorb the largest single term the budget does not
# model -- ILEAK at 3 x its 25 C maximum rather than 2 x (+0.42 V hot), or the whole of
# DS12991's 10 uA pad-leakage footnote at one tap (+0.30 V) -- with room for a second of that
# size, and still leave the live side (a 6.4 V pack, >= 6.03 V) clear by the same amount.
THRESHOLD_MARGIN_V = 1.0
_THRESHOLD_RE = re.compile(r"[Aa] pack figure below (\d\.\d\d) V\s+means no")


def _value_ohms(v):
    m = re.match(r"([\d.]+)\s*([kM]?)", v)
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6}[m.group(2)]


def _sense_string(graph, props, pack):
    """(R_top, R_bottom) of the pack's tap, read off the netlist: PACK_x -> R -> PACK_x_SENSE
    -> R -> PACK_x_ADC -> R -> GND, and nothing else resistive on the way."""
    (r1,) = _two_pin_between(graph, pack, f"{pack}_SENSE", "Device:R")
    (r2,) = _two_pin_between(graph, f"{pack}_SENSE", f"{pack}_ADC", "Device:R")
    (r3,) = _two_pin_between(graph, f"{pack}_ADC", "GND", "Device:R")
    return (_value_ohms(props[r1]["Value"]) + _value_ohms(props[r2]["Value"]),
            _value_ohms(props[r3]["Value"]))


def empty_slot_reading_v(graph, props, pack, temp_c):
    """The highest `packs=` figure an empty slot (or a blown fuse) can give, in volts."""
    top, bot = _sense_string(graph, props, pack)
    node = sum(EMPTY_SLOT_SOURCES_UA[temp_c].values()) * 1e-6 * (top + bot)
    tap_thevenin = top * bot / (top + bot)
    abs_v = READ_ABS_MV / 1000 + MCU_ILKG_UA * 1e-6 * tap_thevenin * (top + bot) / bot
    return node * READ_GAIN_HI + abs_v


def threshold_clears(threshold_v, hot_reading_v, live_floor_v=LIVE_PACK_FLOOR_V):
    """R-L76: structural margin both ways -- the threshold sits >= THRESHOLD_MARGIN_V above the
    hot worst empty-slot reading and >= THRESHOLD_MARGIN_V below the lowest reading a live pack
    at the floor can give."""
    live_low = live_floor_v * READ_GAIN_LO - READ_ABS_MV / 1000
    return (threshold_v - hot_reading_v >= THRESHOLD_MARGIN_V
            and live_low - threshold_v >= THRESHOLD_MARGIN_V)


@pytest.mark.parametrize("pack", ["PACK_A", "PACK_B"])
def test_the_packs_threshold_clears_an_empty_slot_hot_and_a_live_pack(graph, props, pack):
    """Step 9m fix round 1 (review 1, I-1; ruling R-L76). An empty slot's fused node is not 0 V:
    the LTC4414's VIN leakage and the FET's IDSS flow into the 40 kOhm tap. Computed from the
    data sheet maxima above, with no credit for anything that sinks current, it reads up to
    ~0.50 V at 25 C and ~1.55 V at the box's 66 C rating -- past the old 1.00 V threshold. The
    reader's threshold, as published in the wl-xcon note and status_link's docstring, must
    clear that by >= 1 V and sit >= 1 V below a live pack at the operating range's documented
    floor, 6.4 V (ruling R-L77), which reads >= ~6.03 V. Negative control: the old 1.00 V
    threshold must fail the same check."""
    assert LIVE_PACK_FLOOR_V == 6.4
    # nothing but the parts budgeted above sits on the node and the tap
    assert {graph.lib_id[r] for r, _ in graph.net_pins[pack]} == {
        "power:PWR_FLAG", "Device:C", "Device:D_Schottky", "Device:Fuse", FET_LIB, "Device:R",
        CTL_LIB}, sorted(graph.net_pins[pack])
    assert {graph.lib_id[r] for r, _ in graph.net_pins[f"{pack}_ADC"]} == {
        "Device:C", "Device:R", "MCU_ST_STM32G0:STM32G030C8Tx"}
    assert _sense_string(graph, props, pack) == (30e3, 10e3)
    cold = empty_slot_reading_v(graph, props, pack, 25)
    hot = empty_slot_reading_v(graph, props, pack, 66)
    assert 0.45 < cold < 0.55 and 1.50 < hot < 1.60, (cold, hot)
    note = (REPO_ROOT / "docs" / "wl-xcon-interface-note.md").read_text()
    link = REPO_ROOT / "wl_juicer" / "status_link.py"
    published = {float(x) for x in _THRESHOLD_RE.findall(note + link.read_text())}
    assert len(published) == 1, published
    (threshold,) = published
    assert threshold_clears(threshold, hot), (threshold, hot)
    assert not threshold_clears(1.00, hot), "the negative control: the old 1.00 V must fail"
    assert not threshold_clears(5.50, hot), "and the live side bites: 5.50 V is too near 6.4 V"
