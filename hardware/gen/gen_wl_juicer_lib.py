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

THREE SYMBOLS, matching gen_wl_juicer_footprints.py's three custom footprints one-for-one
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
    "(NEMA11-13-01D-AMT112S, 0.67 A/phase continuous -- hardware/part-selection.md "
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
    "5 = Z (index: 'one pulse per 360 degree rotation', Same Sky NEMA11-AMT112S "
    "datasheet rev 1.03 dated 09/12/2024, p.2 'INCREMENTAL CHARACTERISTICS'; the "
    "encoder's own pin 12 'Z+' on the 17-way combo connector, same sheet p.5 'ENCODER "
    "CONNECTIONS'). The index is what makes revolution completion knowable without "
    "knowing the PPR -- which this board has no way to read back, because the "
    "resolution is programmed over TX_ENC+/RX_ENC+ serial pins that are not on this "
    "connector. See wl-juicer:Encoder_5W_Keyed for the matching keyed footprint.",
    "connector encoder quadrature index rotor keyed",
    "",
    [("1", "VCC"), ("2", "GND"), ("3", "A"), ("4", "B"), ("5", "Z")],
    hide_pin_names=False,
)


SYMBOLS = [SYM_ABD05, SYM_MOTOR, SYM_ENCODER]
_SYMBOL_NAMES = ["ABD05_Pigtail_5W", "PumpMotor_4W", "Encoder_5W"]
_EXPECTED_PIN_COUNTS = {"ABD05_Pigtail_5W": 5, "PumpMotor_4W": 4, "Encoder_5W": 5}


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
