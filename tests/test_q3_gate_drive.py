"""Q3's gate drive: QUIET must be able to turn the sensor rail OFF -- Task 5d.

THE DEFECT THIS FILE EXISTS FOR. QUIET is 5 V logic (U27 pin 11, an SN74HC32 on +5V,
sequencer sheet). Through Task 5c it drove the AO3401A P-FET Q3's gate through 1k, with a
100k pull-up to VBAT, and Q3's source is VBAT (6.0-8.4 V). With QUIET HIGH ("quiet") the gate
sat at about 5 V, so Vgs was -1.0 to -3.4 V -- at or past AOS's -0.5 to -1.3 V threshold. Q3
never turned off, and +5V_ABD was never quieted during a dose. ERC cannot see it (pin types
are fine), net-name checks cannot see it (the names are right), and the kicad-happy analyzer's
TR-DET finding for Q3 lists the gate resistors without noticing the level. Only arithmetic on
the drawn circuit can.

WHAT THIS FILE DOES. It reads the committed sheets (every sheet: the gate drive may cross
them), walks out from Q3's gate through resistors, transistors and logic gates until it
reaches the rails and QUIET's own driver, and solves the DC operating point of what it finds
for both states of QUIET, across VBAT 6.0-8.4 V, +5V at both ends of the 74HC family's own
4.5-5.5 V characterisation, and +/-5 % on every resistor. No topology is assumed: the same
code computes -1.6 V for Task 5c's sheet and ~0 V for the fixed one. Anything in the walk it
has no model for (a gate other than an inverter, an op-amp) fails the test by name rather than
being skipped.

THE DEVICE MODELS AND THEIR SOURCES, each read for this task (Task 5d):
  AO3401A, Alpha & Omega Semiconductor, Rev 3.1 (December 2023), aosmd.com:
    p.1 Absolute Maximum Ratings: VGS +/-12 V.
    p.2 Electrical Characteristics: VGS(th) -0.5 / -0.9 / -1.3 V (VDS = VGS, ID = -250 uA);
        IGSS +/-100 nA max (VDS = 0, VGS = +/-12 V); RDS(ON) < 60 mOhm at VGS = -4.5 V.
  2N3904, onsemi, 2N3904/D Rev 3 (October 2024), onsemi.com/pub/Collateral/2N3904-D.pdf --
    the sheet of the Active 2N3904BU, the drive sheet's part, fetched through the kicad-happy
    DigiKey skill at Task 5d's review. (Task 5d first cited Micro Commercial Components' Rev 3-2,
    whose 2N3904-AP is Obsolete at DigiKey; every figure below is the same on both.)
    p.1: TO-92 pin 1 EMITTER, 2 BASE, 3 COLLECTOR. VCEO 40 V, VEBO 6.0 V.
    p.2: hFE >= 40 at IC = 0.1 mA, VCE = 1 V; ICEX <= 50 nA (VCE = 30 V, VEB = 3 V);
         VBE(sat) 0.65-0.85 V and VCE(sat) <= 0.2 V at IC = 10 mA, IB = 1 mA.
    p.3 Fig. 5: collector cut-off current against temperature. This file uses the 25 C limit;
         the review's 40 C reading of Fig. 5 moves the off-state Vgs from -25 to about -35 mV.
  SN74HCT04, TI SCLS042F (revised October 2022), and SN74HC32, TI SCLS200F (revised April
    2021), Sec.5.4 / Electrical Characteristics, SN74 column (-40 to 85 C), VCC = 4.5 V:
    VOH >= 4.4 V at IOH = -20 uA and >= 3.84 V at -4 mA; VOL <= 0.1 V at IOL = 20 uA and
    <= 0.33 V at 4 mA. SCLS042F Sec.5.3: VIH 2 V, VIL 0.8 V (HCT inputs).

  The models built from them (deliberately pessimistic in the direction each check needs):
  - a logic output is a Thevenin source: HIGH = VCC - 0.1 V behind 165 Ohm, LOW = 0.1 V behind
    60 Ohm. At 4 mA those give VCC - 0.76 V and 0.34 V, outside both datasheet limits. With
    VCC = 0 (the +5V rail absent) every output is 0 V behind the same resistance;
  - the NPN is Ebers-Moll with IS set so VBE = 0.85 V at 10 mA (the VBE(sat) maximum), BF = 40
    (the hFE minimum), and a reverse gain BR = 0.1, which makes VCE(sat) larger than a real
    2N3904's; plus ICEX = 50 nA collector-to-emitter whether it is on or off;
  - Q3's gate is open except for IGSS = 100 nA, in the direction that hurts the check.
  Q3 is OFF when its Vgs lies within +/-0.2 V of 0 (the ruling for this task), which is also
  inside the datasheet's -0.5 V threshold minimum with 0.3 V to spare. Q3 is ON when its gate
  is within 0.2 V of GND and Vgs is at or past -4.5 V, where AOS guarantees RDS(ON) < 60 mOhm,
  and inside the +/-12 V absolute maximum.
"""
import itertools
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
GEN = REPO_ROOT / "hardware" / "gen"
for p in (GEN, Path(__file__).parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from kicad_sch import extract_symbol, pin_pos, unit_pins  # noqa: E402
from test_netlist import _symbol_blocks  # noqa: E402

SHEETS = REPO_ROOT / "hardware" / "juicer" / "sheets"

# --- datasheet figures (module docstring has the source of each) ---------------------------
AO3401A_VGS_ABS_MAX = 12.0
AO3401A_VGS_TH_MIN = 0.5        # magnitude; -0.5 V is the earliest it can start to conduct
AO3401A_IGSS = 100e-9
AO3401A_VGS_RDSON_SPEC = 4.5    # magnitude; RDS(ON) < 60 mOhm guaranteed here
N3904_HFE_MIN = 40.0
N3904_ICEX = 50e-9
N3904_IS = 10e-3 / math.exp(0.85 / 0.025852)   # VBE = 0.85 V (VBE(sat) max) at 10 mA
N3904_BR = 0.1
LOGIC_VOH_DROP, LOGIC_ROH = 0.1, 165.0
LOGIC_VOL, LOGIC_ROL = 0.1, 60.0
HCT_VIH, HCT_VIL = 2.0, 0.8

# --- the ruling's acceptance band, and the corners it is checked across -----------------------
VGS_OFF_BAND = 0.2
GATE_ON_MAX = 0.2
VBATS = (6.0, 7.2, 8.4)          # BMS floor (spec Sec.5.4), nominal, full charge
VCCS = (4.5, 5.5)                # the 74HC family's own characterisation points
R_CORNERS = (0.95, 1.0, 1.05)

RAILS = {"GND", "+5V", "+3V3", "VBAT", "+5V_ABD"}
INVERTERS = {"74HCT04", "74HC04", "74HC14", "74LS04", "74LS14"}
VT = 0.025852


@dataclass
class Part:
    ref: str
    lib_id: str
    value: str
    pins: dict = field(default_factory=dict)   # number -> (name, etype, unit, net)

    @property
    def sym(self):
        return self.lib_id.split(":", 1)[1]


def load_board():
    """{ref: Part} for every placed symbol on every sheet, connectivity by the house idiom
    (a global label at a pin's exact coordinate names that pin's net)."""
    parts = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        text = path.read_text()
        labels = {}
        for m in re.finditer(
            r'\(global_label "([^"]+)"\n\t\t\(shape \w+\)\n\t\t\(at ([-\d.]+) ([-\d.]+)', text
        ):
            labels[(round(float(m.group(2)), 3), round(float(m.group(3)), 3))] = m.group(1)
        for block in _symbol_blocks(text):
            lib_id = re.search(r'\(lib_id "([^"]+)"\)', block).group(1)
            if lib_id.startswith("power:"):
                continue
            at = re.search(r"\(at ([-\d.]+) ([-\d.]+) (\d+)\)", block)
            x, y = float(at.group(1)), float(at.group(2))
            unit = int(re.search(r"\(unit (\d+)\)", block).group(1))
            ref = re.search(r'\(property "Reference" "([^"]+)"', block).group(1)
            value = re.search(r'\(property "Value" "([^"]+)"', block).group(1)
            lib, sym = lib_id.split(":", 1)
            geom = unit_pins(extract_symbol(lib, sym), sym, unit)
            part = parts.setdefault(ref, Part(ref, lib_id, value))
            for num, pin in geom.items():
                px, py = pin_pos(x, y, pin)
                net = labels.get((round(px, 3), round(py, 3)))
                if net is not None:
                    part.pins[num] = (pin.name, pin.etype, unit, net)
    return parts


def find_q3(parts):
    """The P-FET that gates U3's input: source on VBAT, drain on the IN pin of the
    TPS7A4501 whose OUT is +5V_ABD_PRE. Found by topology, not by reference designator."""
    u3 = [p for p in parts.values() if p.lib_id == "Regulator_Linear:TPS7A4501KTT"
          and any(n == "+5V_ABD_PRE" for (nm, _, _, n) in p.pins.values() if nm == "OUT")]
    assert len(u3) == 1, f"expected one TPS7A4501 driving +5V_ABD_PRE, found {[p.ref for p in u3]}"
    u3_in = {n for (nm, _, _, n) in u3[0].pins.values() if nm == "IN"}
    q3 = []
    for p in parts.values():
        if not p.lib_id.startswith("Transistor_FET:"):
            continue
        by = {nm: n for (nm, _, _, n) in p.pins.values()}
        if by.get("S") == "VBAT" and by.get("D") in u3_in:
            q3.append(p)
    assert len(q3) == 1, f"expected one P-FET from VBAT into U3's IN, found {[p.ref for p in q3]}"
    return q3[0]


def _net_pins(parts):
    out = {}
    for p in parts.values():
        for num, (nm, et, unit, net) in p.pins.items():
            out.setdefault(net, []).append((p, num))
    return out


def _is_output(etype):
    return etype in ("output", "tri_state", "open_collector", "open_emitter", "power_out")


def gate_network(parts, q3):
    """Walk out from Q3's gate. Returns (resistors, npns, drivers) where drivers maps a
    logic-output net to (part, unit, input_net or None). Stops at the rails and at QUIET's
    driver (the stimulus). Raises on any element it has no model for."""
    net_pins = _net_pins(parts)
    gate = next(n for (nm, _, _, n) in q3.pins.values() if nm == "G")
    resistors, npns, drivers = {}, {}, {}
    todo, seen = [gate], set()
    while todo:
        net = todo.pop()
        if net in seen or net in RAILS:
            continue
        seen.add(net)
        for part, num in net_pins.get(net, []):
            nm, et, unit, _ = part.pins[num]
            if part is q3:
                assert nm == "G", f"the walk reached Q3's {nm} pin on {net}"
                continue
            if part.lib_id == "Device:R":
                resistors[part.ref] = part
                todo += [n for (_, _, _, n) in part.pins.values()]
            elif part.lib_id == "Device:C":
                continue   # open at DC
            elif part.lib_id.startswith("Transistor_BJT:Q_NPN"):
                npns[part.ref] = part
                todo += [n for (_, _, _, n) in part.pins.values()]
            elif part.lib_id.startswith("74xx:") and _is_output(et):
                if net == "QUIET":
                    drivers[net] = (part, unit, None)          # the stimulus
                    continue
                assert part.sym in INVERTERS, (
                    f"{part.ref} ({part.lib_id}) unit {unit} drives {net} in Q3's gate network; "
                    f"this test models only inverters downstream of QUIET")
                ins = [n for (n2, e2, u2, n) in part.pins.values() if u2 == unit and e2 == "input"]
                assert len(ins) == 1, (part.ref, unit, ins)
                drivers[net] = (part, unit, ins[0])
            elif part.lib_id.startswith("74xx:") and et == "input":
                continue   # a CMOS input is a load of < 1 uA (SCLS042F II), ignored
            else:
                raise AssertionError(
                    f"{part.ref} ({part.lib_id}, pin {num} {nm}) is in Q3's gate network on {net} "
                    f"and this test has no model for it")
    return gate, resistors, npns, drivers


def _logic_levels(drivers, quiet_high):
    """Each driven net's logic level, propagated from QUIET through the inverters."""
    level = {"QUIET": quiet_high}
    for _ in range(len(drivers) + 1):
        for net, (_, _, src) in drivers.items():
            if src is not None and src in level:
                level[net] = not level[src]
    missing = set(drivers) - set(level)
    assert not missing, f"cannot trace {sorted(missing)} back to QUIET"
    return level


def _ohms(value):
    m = re.match(r"([\d.]+)\s*([kKM]?)", value)
    assert m, f"not a resistor value: {value!r}"
    return float(m.group(1)) * {"": 1.0, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


def solve(parts, q3, quiet_high, vbat, vcc, r_scale=1.0, igss_sign=-1.0):
    """DC operating point of Q3's gate network. Returns {net: volts}. igss_sign -1 draws
    IGSS out of the gate node (pulls it down), +1 pushes it in."""
    gate, resistors, npns, drivers = gate_network(parts, q3)
    level = _logic_levels(drivers, quiet_high)
    fixed = {"GND": 0.0, "+5V": vcc, "VBAT": vbat, "+3V3": 3.3, "+5V_ABD": 5.0}
    nodes = sorted({n for p in list(resistors.values()) + list(npns.values())
                    for (_, _, _, n) in p.pins.values()} | {gate} | set(drivers))
    unknown = [n for n in nodes if n not in fixed]
    idx = {n: i for i, n in enumerate(unknown)}

    def currents(v):
        """Net current LEAVING each unknown node."""
        V = lambda n: fixed[n] if n in fixed else v[idx[n]]  # noqa: E731
        f = [0.0] * len(unknown)

        def leave(n, i):
            if n in idx:
                f[idx[n]] += i
        for p in resistors.values():
            a, b = (p.pins["1"][3], p.pins["2"][3])
            i = (V(a) - V(b)) / (_ohms(p.value) * r_scale)
            leave(a, i)
            leave(b, -i)
        for p in npns.values():
            by = {nm: n for (nm, _, _, n) in p.pins.values()}
            c, b, e = by["C"], by["B"], by["E"]
            vbe = max(min(V(b) - V(e), 1.2), -10)
            vbc = max(min(V(b) - V(c), 1.2), -10)
            ef, er = math.exp(vbe / VT) - 1, math.exp(vbc / VT) - 1
            ic = N3904_IS * (ef - er) - N3904_IS / N3904_BR * er + N3904_ICEX
            ib = N3904_IS / N3904_HFE_MIN * ef + N3904_IS / N3904_BR * er
            leave(c, ic)
            leave(b, ib)
            leave(e, -(ic + ib))
        for net, (part, unit, _) in drivers.items():
            if vcc <= 0:
                vth, rth = 0.0, LOGIC_ROL
            elif level[net]:
                vth, rth = vcc - LOGIC_VOH_DROP, LOGIC_ROH
            else:
                vth, rth = LOGIC_VOL, LOGIC_ROL
            leave(net, (V(net) - vth) / rth)
        leave(gate, -igss_sign * AO3401A_IGSS)
        return f

    v = [0.0] * len(unknown)
    for _ in range(200):
        f = currents(v)
        if max(abs(x) for x in f) < 1e-12:
            break
        n = len(v)
        J = [[0.0] * n for _ in range(n)]
        for j in range(n):
            dv = list(v)
            dv[j] += 1e-6
            fj = currents(dv)
            for i in range(n):
                J[i][j] = (fj[i] - f[i]) / 1e-6
        # Gaussian elimination
        A = [row[:] + [-f[i]] for i, row in enumerate(J)]
        for k in range(n):
            piv = max(range(k, n), key=lambda r: abs(A[r][k]))
            A[k], A[piv] = A[piv], A[k]
            for r in range(k + 1, n):
                m = A[r][k] / A[k][k]
                for c in range(k, n + 1):
                    A[r][c] -= m * A[k][c]
        dx = [0.0] * n
        for k in reversed(range(n)):
            dx[k] = (A[k][n] - sum(A[k][c] * dx[c] for c in range(k + 1, n))) / A[k][k]
        step = max(abs(x) for x in dx)
        scale = min(1.0, 0.1 / step) if step > 0 else 1.0
        v = [a + scale * b for a, b in zip(v, dx)]
    else:
        raise AssertionError("gate-network solve did not converge")
    out = dict(fixed)
    out.update({n: v[idx[n]] for n in unknown})
    # Every inverter input must sit at a valid logic level for the state assumed.
    for net, (part, unit, src) in drivers.items():
        if src is not None and vcc > 0:
            vin = out.get(src, None)
            if vin is not None:
                assert vin >= HCT_VIH or vin <= HCT_VIL, (
                    f"{part.ref} unit {unit} input {src} sits at {vin:.2f} V, between VIL and VIH")
    return out


BOARD = load_board()
Q3 = find_q3(BOARD)
CORNERS = list(itertools.product(VBATS, VCCS, R_CORNERS))
IDS = [f"VBAT={vb}-VCC={vc}-Rx{rs}" for vb, vc, rs in CORNERS]


@pytest.mark.parametrize("vbat,vcc,rs", CORNERS, ids=IDS)
def test_quiet_high_turns_q3_off(vbat, vcc, rs):
    """QUIET HIGH (the dose and its guard): Q3's gate must sit at VBAT, Vgs within +/-0.2 V
    of 0 -- inside AO3401A's -0.5 V threshold minimum -- with leakage pulling it down."""
    v = solve(BOARD, Q3, quiet_high=True, vbat=vbat, vcc=vcc, r_scale=rs, igss_sign=-1.0)
    gate = next(n for (nm, _, _, n) in Q3.pins.values() if nm == "G")
    vgs = v[gate] - vbat
    assert abs(vgs) <= VGS_OFF_BAND, (
        f"QUIET HIGH should turn {Q3.ref} OFF, but its gate sits at {v[gate]:.3f} V against a "
        f"{vbat} V source: Vgs = {vgs:+.3f} V (AO3401A VGS(th) is -0.5 to -1.3 V; the band is "
        f"+/-{VGS_OFF_BAND} V). The sensor rail is never quieted.")


@pytest.mark.parametrize("vbat,vcc,rs", CORNERS, ids=IDS)
def test_quiet_low_turns_q3_fully_on(vbat, vcc, rs):
    """QUIET LOW (between doses): Q3's gate must reach GND -- within 0.2 V -- so Vgs is past
    -4.5 V, where AOS guarantees RDS(ON) < 60 mOhm, and inside the +/-12 V absolute maximum."""
    v = solve(BOARD, Q3, quiet_high=False, vbat=vbat, vcc=vcc, r_scale=rs, igss_sign=+1.0)
    gate = next(n for (nm, _, _, n) in Q3.pins.values() if nm == "G")
    vgs = v[gate] - vbat
    assert v[gate] <= GATE_ON_MAX, f"QUIET LOW leaves {Q3.ref}'s gate at {v[gate]:.3f} V, not GND"
    assert -AO3401A_VGS_ABS_MAX <= vgs <= -AO3401A_VGS_RDSON_SPEC, (Q3.ref, vbat, vgs)


@pytest.mark.parametrize("vbat", VBATS)
def test_q3_is_off_while_the_logic_rail_is_absent(vbat):
    """+5V absent and VBAT present -- U1 still ramping at power-on, or failed: the sensor rail
    must stay OFF, the state Task 5's pull-up was added to guarantee ("HIGH = Vgs~=0 = Q3 OFF =
    the sensor rail unpowered", gen_juicer_power.py _place_sensor_rail())."""
    v = solve(BOARD, Q3, quiet_high=False, vbat=vbat, vcc=0.0, igss_sign=-1.0)
    gate = next(n for (nm, _, _, n) in Q3.pins.values() if nm == "G")
    assert abs(v[gate] - vbat) <= VGS_OFF_BAND, (
        f"with +5V absent {Q3.ref}'s gate sits at {v[gate]:.3f} V against VBAT {vbat} V")


def test_the_shifter_transistor_is_the_datasheets_pinout():
    """A transistor symbol encodes a pinout. The shifter's must be the 2N3904's TO-92 order --
    onsemi Rev 3 p.1: 1 EMITTER, 2 BASE, 3 COLLECTOR -- with the emitter on GND, and the
    collector on a node pulled to VBAT that reaches Q3's gate directly or through one series
    resistor (gen_juicer_drive.py's arrangement), or every number above describes a
    different circuit."""
    _, resistors, npns, _ = gate_network(BOARD, Q3)
    gate = next(n for (nm, _, _, n) in Q3.pins.values() if nm == "G")
    assert len(npns) == 1, f"expected one NPN in Q3's gate drive, found {sorted(npns)}"
    q = next(iter(npns.values()))
    assert q.value == "2N3904", q.value
    assert {num: nm for num, (nm, _, _, _) in q.pins.items()} == {"1": "E", "2": "B", "3": "C"}, q.pins
    coll = q.pins["3"][3]
    assert q.pins["1"][3] == "GND", q.pins
    r_nets = [{n for (_, _, _, n) in r.pins.values()} for r in resistors.values()]
    assert coll == gate or {coll, gate} in r_nets, (
        f"{q.ref}'s collector ({coll}) neither is nor has a resistor to {Q3.ref}'s gate ({gate})")
    assert {coll, "VBAT"} in r_nets, f"{q.ref}'s collector node {coll} has no pull-up to VBAT"


def test_the_power_sheets_note8_names_the_parts_as_placed():
    """NOTE8 on the power sheet names the shifter's parts by reference designator and value.
    Designators are assigned at generation, so pin the note to the sheet it sits on."""
    _, resistors, npns, _ = gate_network(BOARD, Q3)
    q = next(iter(npns.values()))
    base_r = next(r for r in resistors.values()
                  if q.pins["2"][3] in {n for (_, _, _, n) in r.pins.values()})
    text = (SHEETS / "power.kicad_sch").read_text()
    note = " ".join(re.findall(r'\(text "([^"]*)"', text))
    assert "Q3'S GATE DRIVE (Task 5d)" in note
    assert f"{base_r.ref} {base_r.value}" in note, (base_r.ref, base_r.value)
    assert f"{q.ref} {q.value}" in note, (q.ref, q.value)
    for r in resistors.values():
        if r is not base_r:
            assert f"{r.ref} {r.value}" in note, (r.ref, r.value)


def test_note8_names_the_inverter_that_feeds_the_shifter():
    """NOTE8 names the inverter in front of the shifter by designator and unit ("U52 unit 5"),
    and so do the generator's docstring and the start-up bench's header. That inverter sits on
    the sensors sheet, which is generated last with ref_start seeded from every earlier sheet
    (gen_juicer_sensors.py), so a package added on any earlier sheet renames it silently. Find
    the inverter by topology -- the logic output that feeds the shifter's base resistor, from
    QUIET -- and require every "U<n> unit <m>" written about it to be that part and unit."""
    _, resistors, npns, drivers = gate_network(BOARD, Q3)
    q = next(iter(npns.values()))
    base = q.pins["2"][3]
    base_r = next(r for r in resistors.values()
                  if base in {n for (_, _, _, n) in r.pins.values()})
    feed = next(n for (_, _, _, n) in base_r.pins.values() if n != base)
    assert feed in drivers, f"{base_r.ref}'s far end ({feed}) is not driven by a logic output"
    inv, unit, src = drivers[feed]
    assert src == "QUIET", f"{inv.ref} unit {unit} inverts {src}, not QUIET"
    named = f"{inv.ref} unit {unit}"

    sheet = (SHEETS / "power.kicad_sch").read_text()
    note = " ".join(re.findall(r'\(text "([^"]*)"', sheet))
    assert named in note, f"NOTE8 does not name {named}, the inverter feeding {q.ref}"
    copies = {
        "power.kicad_sch notes": note,
        "gen_juicer_power.py": (GEN / "gen_juicer_power.py").read_text(),
        "abd_rail_startup.cir": (REPO_ROOT / "hardware" / "spice" / "abd_rail_startup.cir").read_text(),
    }
    for where, text in copies.items():
        found = set(re.findall(r"\bU\d+ unit \d+", text))
        assert found == {named}, f"{where} names {sorted(found)}; the inverter feeding {q.ref} is {named}"


def test_the_shifter_transistor_is_on_the_2n3904_to92_land():
    """The pinout above is TO-92's. The footprint must be too."""
    _, _, npns, _ = gate_network(BOARD, Q3)
    q = next(iter(npns.values()))
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for block in _symbol_blocks(path.read_text()):
            if f'(property "Reference" "{q.ref}"' in block:
                fp = re.search(r'\(property "Footprint" "([^"]*)"', block).group(1)
                assert fp == "Package_TO_SOT_THT:TO-92", fp
                return
    raise AssertionError(f"{q.ref} not found on any sheet")
