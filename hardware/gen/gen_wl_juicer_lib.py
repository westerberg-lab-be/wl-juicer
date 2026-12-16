"""Generator for hardware/lib/wl-juicer.kicad_sym -- the custom schematic symbols to go
with this project's three custom footprints (gen_wl_juicer_footprints.py). Task 4
(.superpowers/sdd/2026-09-12-wl-juicer/task-4-brief.md).

Hand-designed from scratch (no stock symbol to extract from), so this module writes raw
s-expression text directly rather than using kicad_sch.py's extract_symbol() -- but it
follows the exact same low-level format kicad_sch.py's extract_symbol()/unit_pins()
expect to read back (see hardware/gen/kicad_sch.py's own module docstring, constraints
1-2): every symbol here is written BARE (`(symbol "Name" ...)`, no library prefix --
extract_symbol() adds "wl-juicer:" at read time), with child unit sub-symbols named
"<Name>_0_1" (graphics) and "<Name>_1_1" (pins), also bare. Copied from wl-sync's own
hardware/gen/gen_wl_sync_lib.py build_symbol() -- the same team's proven, format-correct
approach for a hand-built single-column connector symbol (Connector_Generic:Conn_01x04's
own style: body to the right of the pins).

PIN GEOMETRY is wl-sync's own, reverse-engineered there from KiCad's stock connectors
(Connector_Generic's Conn_01x04 and Conn_02x20_Odd_Even), not reinvented here: a pin's
`(at X Y ROT)` is its CONNECTION point (the free end a wire/label attaches to, matching
kicad_sch.py's own pin_pos()); `length` extends from there back toward the body. Every
coordinate below is a multiple of 1.27mm (this project's own schematic connection grid,
inherited from wl-sync) by construction: PITCH=2.54 (=2x1.27), PAD=1.27.

THREE CONNECTOR SYMBOLS, matching gen_wl_juicer_footprints.py's three custom footprints one-for-one
(same reference prefix "J", same pin count, same pin ORDER -- footprint pin numbers and
symbol pin numbers must agree, since that is the only thing connecting them once a later
sheet calls Sch.place(..., footprint="wl-juicer:...")):

- ABD05_Pigtail_5W: pin function is FIXED by the sensor's own cable (design spec Sec.6.4:
  "+5 V (red), GND (blue), ABD-IN (yellow), ABD-OUT (white), and shield") -- a real,
  external interface this project did not invent, so it is named for real function here,
  same reasoning wl-sync's own gen_wl_sync_lib.py uses for its ACCES I/O DB37 connector
  (a fixed, sourced, real-world pin map is worth seeing on the symbol, not just
  resolvable in the netlist).
- PumpMotor_4W: pin-to-phase assignment is NOT yet fixed anywhere -- that is Task 8's
  (the drive sheet's) decision, not this task's. Named by physical position only ("1"..
  "4"), the same judgment call wl-sync's own gen_wl_sync_lib.py makes for its MDR68/
  mini-XLR connectors, for the identical reason: naming these pins now would invent an
  assignment a later sheet would then have to contradict or silently inherit unreviewed.
- Encoder_5W: pin function IS fixed, directly by task-4-brief.md's own "Context the
  brief cannot know" (VCC, GND, A, B) -- named for real function, same reasoning as
  ABD05_Pigtail_5W above. WIDENED AT TASK 9c from Encoder_4W to Encoder_5W: pin 5 = Z,
  the encoder's own index channel. Pins 1-4 keep their Task-4 assignment exactly, so
  nothing already wired against this symbol re-maps; only the new pin is added. This is
  a Task-4 deliverable changing under a later finding, recorded as such rather than
  presented as the original design -- see gen_juicer_sequencer.py's own _place_witness()
  for why the index is now load-bearing (design spec Sec.6.1).

AND ONE IC SYMBOL (plan 2026-11-07 Task 10): ISO7710DW, the status link's single-channel
digital isolator, TI ISO7710 in the DW (SOIC-16 wide) package. No installed KiCad library has a
single-channel digital isolator (Isolator.kicad_sym's TI parts are dual and wider: ISO6720,
ISO7720, ISO7721, ISO776x), so it is drawn here, on the stock footprint
Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm. Pins and types from TI SLLSER9E (Rev. E, December 2024)
Sec.4 "Pin Functions", DW column: VCC1 3, GND1 1 and 7, IN 4 (I), OUT 13 (O), VCC2 14, GND2 9
and 16, NC 2, 5, 6, 8, 10, 11, 12 and 15 ("Pin has not internal connection"). IN is typed input
and OUT output, never bidirectional: tests/test_netlist.py's reachability walk crosses an active
part only from input to output, which is what makes the link one-way in the model.

AND (fix round 1, ruling F-R20) TPD2E1B06, the status link's two-channel bidirectional ESD
array; see SYM_TPD2E1B06.

AND (Step 9o Part A) HFBR-2412TZ and HFBR-1414TZ, the fiber receiver and transmitter that replace
the BNC loops and the status link's isolator; see SYM_HFBR2412. ISO7710DW stays in the library,
unplaced, so the history above still resolves.

AND (Step 9m, ruling R-L75) LTC4414, ADI's PowerPath controller for large P-FETs, one per pack
(U4, U5), in place of the LTC4412HV. KiCad's installed libraries have LTC4412xS6 but no
LTC4414; see SYM_LTC4414. It sits on this project's own MS8 land,
wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8 (gen_wl_juicer_footprints.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kicad_sch import unit_pins  # noqa: E402 -- self-check reuses this

OUT = Path(__file__).resolve().parent.parent / "lib" / "wl-juicer.kicad_sym"

PITCH = 2.54    # vertical pin spacing, matches every stock connector inspected
PAD = 1.27      # margin from outermost pin to the body edge, ditto
PIN_LEN = 3.81  # pin stub length, ditto


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _prop(name: str, value: str, x: float, y: float, hide: bool = True) -> str:
    hide_txt = "\n\t\t\t(hide yes)" if hide else ""
    return (
        f'\t\t(property "{name}" "{_esc(value)}"\n'
        f"\t\t\t(at {x} {y} 0)\n"
        f"\t\t\t(show_name no)\n"
        f"\t\t\t(do_not_autoplace no){hide_txt}\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)"
    )


def _pin(number: str, name: str, x: float, y: float, rot: int) -> str:
    return (
        f"\t\t\t(pin passive line\n"
        f"\t\t\t\t(at {x} {y} {rot})\n"
        f"\t\t\t\t(length {PIN_LEN})\n"
        f'\t\t\t\t(name "{_esc(name)}"\n'
        f"\t\t\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t\t\t)\n"
        f'\t\t\t\t(number "{_esc(number)}"\n'
        f"\t\t\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)"
    )


def _rows_y(n: int) -> list[float]:
    """Y (symbol-local, up-positive) for each of `n` pin rows, top row first, centred on
    Y=0 -- always a multiple of 1.27mm since PITCH=2.54=2x1.27 (see module docstring)."""
    top = (n - 1) * PITCH / 2
    return [top - i * PITCH for i in range(n)]


def build_symbol(
    symname: str,
    ref_prefix: str,
    value: str,
    description: str,
    keywords: str,
    datasheet: str,
    pins: list[tuple[str, str]],
    hide_pin_names: bool = True,
) -> str:
    """One single-column connector symbol: `pins` is [(number, name), ...] top-to-bottom,
    body to the right of the pins -- matching Connector_Generic:Conn_01x04's own style.
    """
    n = len(pins)
    ys = _rows_y(n)
    # 6*PITCH=15.24mm single-column clearance for a visible name like "ABD_OUT" or
    # "SHIELD" -- half of wl-sync's own 10*PITCH=25.4mm, which that project's own
    # RaspberryPi5_GPIO_Header found necessary for a TWO-column layout (each column
    # needing only its own half); a single column needs the same per-side room that
    # gave EACH of those two columns, not the full 25.4mm.
    half_w = (PITCH / 2) if hide_pin_names else (6 * PITCH)

    body_top = ys[0] + PAD
    body_bot = ys[-1] - PAD

    pins_txt = [_pin(num, name, -(half_w + PIN_LEN), ys[i], 0) for i, (num, name) in enumerate(pins)]

    hide_names_txt = "\n\t\t\t(hide yes)" if hide_pin_names else ""
    header = (
        f'(symbol "{symname}"\n'
        f"\t\t(pin_names\n"
        f"\t\t\t(offset 1.016){hide_names_txt}\n"
        f"\t\t)\n"
        f"\t\t(exclude_from_sim no)\n"
        f"\t\t(in_bom yes)\n"
        f"\t\t(on_board yes)\n"
        f"\t\t(in_pos_files yes)\n"
        f"\t\t(duplicate_pin_numbers_are_jumpers no)\n"
        f'{_prop("Reference", ref_prefix, -half_w, body_top + 2.54, hide=False)}\n'
        f'{_prop("Value", value, -half_w, body_bot - 2.54, hide=False)}\n'
        f'{_prop("Footprint", "", 0, 0)}\n'
        f'{_prop("Datasheet", datasheet, 0, 0)}\n'
        f'{_prop("Description", description, 0, 0)}\n'
        f'{_prop("ki_keywords", keywords, 0, 0)}'
    )

    body_rect = (
        f'\t\t(symbol "{symname}_0_1"\n'
        f"\t\t\t(rectangle\n"
        f"\t\t\t\t(start {-half_w} {body_top})\n"
        f"\t\t\t\t(end {half_w} {body_bot})\n"
        f"\t\t\t\t(stroke\n"
        f"\t\t\t\t\t(width 0.254)\n"
        f"\t\t\t\t\t(type default)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t\t(fill\n"
        f"\t\t\t\t\t(type background)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)"
    )
    pins_block = f'\t\t(symbol "{symname}_1_1"\n' + "\n".join(pins_txt) + "\n\t\t)"

    return f"\t{header}\n{body_rect}\n{pins_block}\n\t\t(embedded_fonts no)\n\t)"


def _typed_pin(number: str, name: str, etype: str, x: float, y: float, rot: int) -> str:
    """One pin of an IC symbol: same format as _pin() above, with its electrical type."""
    return _pin(number, name, x, y, rot).replace("(pin passive line", f"(pin {etype} line", 1)


def build_ic_symbol(
    symname: str,
    ref_prefix: str,
    value: str,
    description: str,
    keywords: str,
    datasheet: str,
    footprint: str,
    left: list[tuple[str, str, str]],
    right: list[tuple[str, str, str]],
    half_w: float = 3 * PITCH,
    barrier: bool = True,
) -> str:
    """A two-sided IC symbol: `left` and `right` are [(number, name, etype), ...] top to bottom,
    left pins pointing in from the left (rot 0), right pins from the right (rot 180), with a
    dashed line down the middle -- the isolation barrier -- when `barrier`. Every coordinate is
    a multiple of 1.27mm, as build_symbol()'s are."""
    n = max(len(left), len(right))
    ys = [round(y, 2) for y in _rows_y(n)]      # 2.54 steps carry float noise otherwise
    body_top, body_bot = round(ys[0] + PAD, 2), round(ys[-1] - PAD, 2)
    pins_txt = [_typed_pin(num, name, et, -(half_w + PIN_LEN), ys[i], 0)
                for i, (num, name, et) in enumerate(left)]
    pins_txt += [_typed_pin(num, name, et, half_w + PIN_LEN, ys[i], 180)
                 for i, (num, name, et) in enumerate(right)]
    header = (
        f'(symbol "{symname}"\n'
        f"\t\t(pin_names\n"
        f"\t\t\t(offset 1.016)\n"
        f"\t\t)\n"
        f"\t\t(exclude_from_sim no)\n"
        f"\t\t(in_bom yes)\n"
        f"\t\t(on_board yes)\n"
        f"\t\t(in_pos_files yes)\n"
        f"\t\t(duplicate_pin_numbers_are_jumpers no)\n"
        f'{_prop("Reference", ref_prefix, -half_w, body_top + 2.54, hide=False)}\n'
        f'{_prop("Value", value, -half_w, body_bot - 2.54, hide=False)}\n'
        f'{_prop("Footprint", footprint, 0, 0)}\n'
        f'{_prop("Datasheet", datasheet, 0, 0)}\n'
        f'{_prop("Description", description, 0, 0)}\n'
        f'{_prop("ki_keywords", keywords, 0, 0)}'
    )
    graphics = (
        f'\t\t(symbol "{symname}_0_1"\n'
        f"\t\t\t(rectangle\n"
        f"\t\t\t\t(start {-half_w} {body_top})\n"
        f"\t\t\t\t(end {half_w} {body_bot})\n"
        f"\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n"
        f"\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n"
        f"\t\t\t)\n"
        + (
        f"\t\t\t(polyline\n"
        f"\t\t\t\t(pts\n\t\t\t\t\t(xy 0 {body_top}) (xy 0 {body_bot})\n\t\t\t\t)\n"
        f"\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type dash)\n\t\t\t\t)\n"
        f"\t\t\t\t(fill\n\t\t\t\t\t(type none)\n\t\t\t\t)\n"
        f"\t\t\t)\n" if barrier else "")
        + f"\t\t)"
    )
    pins_block = f'\t\t(symbol "{symname}_1_1"\n' + "\n".join(pins_txt) + "\n\t\t)"
    return f"\t{header}\n{graphics}\n{pins_block}\n\t\t(embedded_fonts no)\n\t)"


# ---------------------------------------------------------------------------
# 1. ABD05_Pigtail_5W -- pin function fixed by the sensor's own cable (see module
#    docstring). Order matches the wire colours design spec Sec.6.4 lists (red, blue,
#    yellow, white, shield) so pin number order and wire-colour order agree.
# ---------------------------------------------------------------------------
SYM_ABD05 = build_symbol(
    "ABD05_Pigtail_5W",
    "J",
    "ABD05_Pigtail_5W",
    "5-way keyed connector for the SONOTEC SONOCHECK ABD05.56 air-in-line sensor's "
    "fixed 1m shielded pigtail (design spec Sec.6.2/6.4; hardware/part-selection.md "
    "Sec.4). Reverse polarity destroys the sensor (its own datasheet: 'There is no "
    "protection against reverse polarity implemented') -- see "
    "wl-juicer:ABD05_Pigtail_5W_Keyed's own footprint for the physical keying this "
    "pin-1=+5V assignment matches. ABD_IN is the supervisor's UART receive line in "
    "default Mode 0; ABD_OUT carries the air/liquid + internal-error flag (H = unsafe, "
    "including absent/disconnected while +5V_ABD is up; an unpowered sensor reads L -- "
    "design spec Sec.6.2, sensors sheet NOTE3). SHIELD ties to "
    "GND at our end -- the datasheet states the shield is not connected inside the "
    "sensor.",
    "connector ABD05 SONOTEC air sensor keyed pigtail",
    "",
    [("1", "+5V"), ("2", "GND"), ("3", "ABD_IN"), ("4", "ABD_OUT"), ("5", "SHIELD")],
    hide_pin_names=False,
)

# ---------------------------------------------------------------------------
# 2. PumpMotor_4W -- pin-to-phase assignment deliberately NOT fixed here (see module
#    docstring). Named by physical position only.
# ---------------------------------------------------------------------------
SYM_MOTOR = build_symbol(
    "PumpMotor_4W",
    "J",
    "PumpMotor_4W",
    "4-way connector to the bipolar stepper's two coil phases "
    "(the Boxer 9QX's own motor, run at 0.68 A/phase -- hardware/part-selection.md "
    "Sec.3.1, design spec Sec.5). Pin-to-phase assignment is made where this is placed "
    "(Task 8's drive sheet), not here -- naming these pins by physical position only "
    "avoids this symbol inventing an assignment a later sheet would then have to "
    "contradict or silently inherit unreviewed (same convention wl-sync's own "
    "gen_wl_sync_lib.py uses for a connector whose function map isn't yet fixed). See "
    "wl-juicer:PumpMotor_4W_Keyed for the matching keyed footprint.",
    "connector motor stepper 4pin keyed",
    "",
    [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")],
    hide_pin_names=True,
)

# ---------------------------------------------------------------------------
# 3. Encoder_5W -- pin function fixed directly by task-4-brief.md's own "Context the
#    brief cannot know" (VCC, GND, A, B), widened at Task 9c with pin 5 = Z (index).
# ---------------------------------------------------------------------------
SYM_ENCODER = build_symbol(
    "Encoder_5W",
    "J",
    "Encoder_5W",
    "5-way connector to the rotor-shaft quadrature encoder (design spec Sec.6.1) -- "
    "read independently of the drive; the encoder-confirmed source of the witness "
    "pulse ('step counting is not a witness -- a stalled motor counts steps happily'). "
    "Pin 1 = VCC, 2 = GND, 3 = A (quadrature channel A), 4 = B (quadrature channel B), "
    "5 = Z (index: one pulse per revolution, Boxer D9032.003 p.7). The index is what "
    "makes revolution completion knowable without knowing the PPR. See wl-juicer:Encoder_5W_Keyed for the matching keyed footprint.",
    "connector encoder quadrature index rotor keyed",
    "",
    [("1", "VCC"), ("2", "GND"), ("3", "A"), ("4", "B"), ("5", "Z")],
    hide_pin_names=False,
)


# ---------------------------------------------------------------------------
# 4. ISO7710DW -- the status link's isolator (plan 2026-11-07 Task 10; module docstring).
#    Box side (1) on the left, host side (2) on the right, as TI draws it.
# ---------------------------------------------------------------------------
SYM_ISO7710DW = build_ic_symbol(
    "ISO7710DW",
    "U",
    "ISO7710DWR",
    "Single-channel digital isolator, 1 forward / 0 reverse, 100 Mbps, 5000 VRMS (UL 1577), "
    "DW SOIC-16 wide; TI ISO7710, datasheet SLLSER9E Rev. E (December 2024). Default output "
    "HIGH (the non-F part): 'When VCC1 is unpowered, a channel output assumes the logic state "
    "based on the selected default option. Default is High for ISO7710' (Table 7-2), and 'When "
    "IN is open, the corresponding channel output goes to the default logic state'. Supplies "
    "2.25-5.5 V each side, independently (Sec.5.3).",
    "digital isolator single channel unidirectional ISO7710 default high",
    "https://www.ti.com/lit/gpn/iso7710",
    "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm",
    left=[("3", "VCC1", "power_in"), ("4", "IN", "input"), ("1", "GND1", "power_in"),
          ("7", "GND1", "power_in"), ("2", "NC", "no_connect"), ("5", "NC", "no_connect"),
          ("6", "NC", "no_connect"), ("8", "NC", "no_connect")],
    right=[("14", "VCC2", "power_in"), ("13", "OUT", "output"), ("9", "GND2", "power_in"),
           ("16", "GND2", "power_in"), ("10", "NC", "no_connect"), ("11", "NC", "no_connect"),
           ("12", "NC", "no_connect"), ("15", "NC", "no_connect")],
)


# ---------------------------------------------------------------------------
# 5. TPD2E1B06 -- the status link's panel-pin ESD array (firmware plan Task 10 fix round 1,
#    ruling F-R20). TI SLVSC77D (Rev. D, April 2016) Sec.5 "Pin Functions", DRL: IOA1 1, IOB1 2,
#    NC 3, IOB2 4, IOA2 5, NC 6. Two channels of back-to-back diodes (Sec.8.1), IOA1-IOA2
#    (pins 1-5) and IOB1-IOB2 (pins 2-4) -- the p.1 schematic, Figure 13 and Sec.6.3's VIO row
#    ("Pin IOA1 to IOA2; Pin IOB1 to IOB2") -- so every channel pin is passive, and Routing
#    Option 1 clamps pin 5 to pin 1 and pin 2 to pin 4. Drawn as Routing Option 1 (Figure 13) uses it:
#    the lines on 2 and 5 at the left, the ground on 1 and 4 at the right. No installed symbol;
#    the DRL package (DRL0006A, JEDEC MO-293 UAAD) is the stock Package_TO_SOT_SMD:SOT-563.
# ---------------------------------------------------------------------------
SYM_TPD2E1B06 = build_ic_symbol(
    "TPD2E1B06",
    "D",
    "TPD2E1B06DRLR",
    "Dual-channel bidirectional ESD protection, VRWM +-5.5 V, VBR 7-9.5 V, IEC 61000-4-2 "
    "+-10 kV contact / +-15 kV air, 0.85 pF, leakage 10 nA max at 2.5 V; TI TPD2E1B06, "
    "datasheet SLVSC77D (April 2016). Routing Option 1 (Figure 13): ground on pins 1 and 4, "
    "lines on 2 and 5.",
    "ESD TVS bidirectional two channel TPD2E1B06",
    "https://www.ti.com/lit/gpn/tpd2e1b06",
    "Package_TO_SOT_SMD:SOT-563",
    left=[("2", "IOB1", "passive"), ("5", "IOA2", "passive"), ("3", "NC", "no_connect")],
    right=[("1", "IOA1", "passive"), ("4", "IOB2", "passive"), ("6", "NC", "no_connect")],
    barrier=False,
)


# ---------------------------------------------------------------------------
# 6. LTC4414 -- the per-pack ideal-diode controller (Step 9m, ruling R-L75). ADI's LTC4414
#    data sheet, 4414fc (Rev C): p.2 "Package/Order Information" (MS8 top view: 1 STAT,
#    2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE, 7 VIN, 8 GATE) and p.5 "Pin Functions". Electrical
#    types follow KiCad's own LTC4412xS6, the part this replaces, pin for pin: VIN and GND
#    power_in, SENSE and CTL input, STAT open_collector (p.5: "Open-Drain Output Status
#    Pin"), GATE output, so the netlist's reachability walk crosses U4/U5 exactly as before.
#    SENSE also powers the part when it is the higher input (p.5); it is typed input, as
#    KiCad types the LTC4412's, so VCELL needs no power flag. NC 4 and 5 are no_connect:
#    p.2 marks them NC and p.5 gives them no function. Drawn as the data sheet's typical
#    applications draw it (pp.1, 9-11): VIN, CTL, GND on the left, SENSE, GATE, STAT on the
#    right.
# ---------------------------------------------------------------------------
SYM_LTC4414 = build_ic_symbol(
    "LTC4414",
    "U",
    "LTC4414IMS8#TRPBF",
    "36 V low-loss PowerPath (ideal-diode) controller for large-QG P-channel MOSFETs, MS8 "
    "(8-lead MSOP, no exposed pad); ADI (Linear Technology) LTC4414, data sheet 4414fc (Rev "
    "C). Operating range 3-36 V on VIN and/or SENSE (p.2); forward regulation 10-32 mV "
    "(p.2); gate clamp 8-9 V (p.3); tG(OFF) <= 20 us into 17 nF (p.3); quiescent 31 uA typ / "
    "60 uA max in forward regulation at VIN 3.6 V (IQFL, p.2).",
    "ideal diode OR-ing PowerPath controller PFET LTC4414",
    "https://www.analog.com/media/en/technical-documentation/data-sheets/4414fc.pdf",
    "wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8",
    left=[("7", "VIN", "power_in"), ("2", "CTL", "input"), ("3", "GND", "power_in"),
          ("4", "NC", "no_connect")],
    right=[("6", "SENSE", "input"), ("8", "GATE", "output"), ("1", "STAT", "open_collector"),
           ("5", "NC", "no_connect")],
    barrier=False,
)


# ---------------------------------------------------------------------------
# 7, 8. HFBR-2412TZ and HFBR-1414TZ -- the fiber links (Step 9o Part A, the owner's decisions of
#    2026-12-14). Broadcom AV02-0176EN (June 23, 2025), "HFBR-14xxZ and HFBR-24xxZ Series".
#    Receiver, p.25 "Housed Product": 2 VCC (5V), 3 COMMON, 6 DATA, 7 COMMON, 1/4/5/8 NC;
#    note 1 "PINS 1, 4, 5, AND 8 ARE ELECTRICALLY CONNECTED", note 2 "PINS 3 AND 7 ARE
#    ELECTRICALLY CONNECTED TO THE HEADER". DATA is the open collector ("an open-collector
#    Schottky output transistor ... The absence of an internal pull-up resistor"), so it is typed
#    open_collector. Transmitter, p.19 "Housed Product": 2, 6, 7 ANODE, 3 CATHODE, 1/4/5/8 NC;
#    "PINS 1, 4, 5, AND 8 ARE ELECTRICALLY CONNECTED", "PINS 2, 6, AND 7 ARE ELECTRICALLY
#    CONNECTED TO THE HEADER". The LED's pins are passive. No installed KiCad library has either
#    part (Fiber_Optic.kicad_sym holds only the AFBR-1624Z/2624Z), so they are drawn here, on
#    this project's own land, wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded.
# ---------------------------------------------------------------------------
HFBR_FOOTPRINT = "wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded"
HFBR_DATASHEET = "https://docs.broadcom.com/doc/AV02-0176EN"

SYM_HFBR2412 = build_ic_symbol(
    "HFBR-2412TZ",
    "U",
    "HFBR-2412TZ",
    "820 nm fiber-optic receiver, DC-5 MBd, threaded ST port, open-collector output with NO "
    "internal pull-up: light gives LOW (VOL <= 0.5 V at 8 mA, PR > -24 dBm), dark gives the "
    "pull-up (IOH <= 250 uA at VO 18 V, PR < -40 dBm). VCC 4.75-5.25 V; ICC 6.3 mA max dark, "
    "10 mA max lit. A 100 nF bypass from pin 2 to pin 3. Broadcom AV02-0176EN, pp.25-27.",
    "fiber optic receiver ST 820nm open collector HFBR-2412TZ",
    HFBR_DATASHEET,
    HFBR_FOOTPRINT,
    left=[("2", "VCC", "power_in"), ("3", "COMMON", "power_in"), ("7", "COMMON", "power_in"),
          ("1", "NC", "no_connect")],
    right=[("6", "DATA", "open_collector"), ("4", "NC", "no_connect"), ("5", "NC", "no_connect"),
           ("8", "NC", "no_connect")],
    barrier=False,
)

SYM_HFBR1414 = build_ic_symbol(
    "HFBR-1414TZ",
    "U",
    "HFBR-1414TZ",
    "820 nm fiber-optic transmitter (high-power LED), threaded ST port. VF 1.48-2.09 V at 60 mA; "
    "IF 100 mA dc absolute maximum; optical power into 50/125 um fiber -19.8 to -12.8 dBm at "
    "60 mA and -18.9 to -10.8 dBm at 100 mA, -40 to +85 C. Broadcom AV02-0176EN, pp.19-22.",
    "fiber optic transmitter LED ST 820nm HFBR-1414TZ",
    HFBR_DATASHEET,
    HFBR_FOOTPRINT,
    left=[("2", "ANODE", "passive"), ("6", "ANODE", "passive"), ("7", "ANODE", "passive"),
          ("1", "NC", "no_connect")],
    right=[("3", "CATHODE", "passive"), ("4", "NC", "no_connect"), ("5", "NC", "no_connect"),
           ("8", "NC", "no_connect")],
    barrier=False,
)


SYMBOLS = [SYM_ABD05, SYM_MOTOR, SYM_ENCODER, SYM_ISO7710DW, SYM_TPD2E1B06, SYM_LTC4414,
           SYM_HFBR2412, SYM_HFBR1414]
_SYMBOL_NAMES = ["ABD05_Pigtail_5W", "PumpMotor_4W", "Encoder_5W", "ISO7710DW", "TPD2E1B06",
                 "LTC4414", "HFBR-2412TZ", "HFBR-1414TZ"]
_EXPECTED_PIN_COUNTS = {"ABD05_Pigtail_5W": 5, "PumpMotor_4W": 4, "Encoder_5W": 5,
                        "ISO7710DW": 16, "TPD2E1B06": 6, "LTC4414": 8,
                        "HFBR-2412TZ": 8, "HFBR-1414TZ": 8}


def self_check() -> None:
    """Round-trip every symbol through kicad_sch.py's OWN parser (the same one
    sch.place() uses) before writing anything to disk -- same discipline as
    wl-sync's own gen_wl_sync_lib.py self_check()."""
    for name, block in zip(_SYMBOL_NAMES, SYMBOLS):
        assert block.startswith(f'\t(symbol "{name}"'), f"{name}: malformed header"
        expected = _EXPECTED_PIN_COUNTS[name]
        pins = unit_pins(block, name, 1)
        assert len(pins) == expected, f"{name}: {len(pins)} pins, expected {expected}"
        numbers = sorted(pins, key=int)
        assert numbers == [str(i) for i in range(1, expected + 1)], (
            f"{name}: pin numbers {numbers} are not a contiguous 1..{expected} run"
        )


def main() -> None:
    self_check()
    header = (
        "(kicad_symbol_lib\n"
        "\t(version 20251024)\n"
        '\t(generator "kicad_symbol_editor")\n'
        '\t(generator_version "10.0")\n'
    )
    body = "\n".join(SYMBOLS)
    text = f"{header}{body}\n)\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes), {len(SYMBOLS)} symbols")
    for name in _SYMBOL_NAMES:
        print(f"  - {name}: {_EXPECTED_PIN_COUNTS[name]} pins")


if __name__ == "__main__":
    main()
