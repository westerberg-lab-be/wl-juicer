"""The fiber links' worst-case arithmetic (Step 9o Part A; the owner's decisions of 2026-12-14).

One place for every number the three links rest on, each with its source, so that the schematic
values (gen_juicer_interface.py, gen_juicer_sensors.py, gen_juicer_power.py), the interface
draft (docs/fiber-interface-draft.md) and the tests (tests/test_fiber_links.py) read the same
figures. Plain arithmetic: every quantity here is a datasheet bound or a stated assumption, and
the worst case is taken by putting each bound at its unfavourable end at once.

SOURCES
  [AV02] Broadcom AV02-0176EN, "HFBR-14xxZ and HFBR-24xxZ Series", June 23, 2025: the
         HFBR-1414TZ transmitter (pp.19-21) and the HFBR-2412TZ receiver (pp.25-27), and the
         5-MBd link table (p.27). Read in full; copy in the sdd datasheets folder.
  [AOS]  Alpha & Omega AO3400A data sheet: RDS(on) <= 32 mOhm at VGS 4.5 V, 25 C.
  [TI14] TI SCHS129G (CD74HC14), Sec.6.5: VT+ max 3.15 V, VT- min 0.9 V at VCC 4.5 V.
  [5V]   gen_juicer_power.py U1_TOP/U1_BOTTOM: +5V is 4.788-5.184 V worst case.
  [568]  ANSI/TIA-568 cabling limits, used as ASSUMPTIONS for a cable not yet chosen: multimode
         attenuation <= 3.5 dB/km at 850 nm, <= 0.75 dB per mated connector pair. The chosen
         cable's own datasheet replaces them when there is one.
"""
from __future__ import annotations

import math

# ---- +5V, the supply of every fiber part on the juicer [5V]
V5_MIN, V5_MAX = 4.788, 5.184

# ---- HFBR-1414TZ, the transmitter [AV02 pp.18-21]
VF_MIN_60, VF_MAX_60 = 1.48, 2.09        # V at IF = 60 mA dc, -40 to +85 C (p.20)
IF_DC_MAX = 0.100                        # A, absolute maximum dc (p.19)
IF_RATED = 0.060                         # A, the current the launched-power rows start at
# Launched power out of 1 m of cable, dBm peak, -40 to +85 C (p.21): {fiber: {IF: (min, max)}}
PT = {
    "50/125":   {0.060: (-19.8, -12.8), 0.100: (-18.9, -10.8)},
    "62.5/125": {0.060: (-16.0, -9.0), 0.100: (-15.1, -7.0)},
    "200 PCS":  {0.060: (-8.5, -1.5), 0.100: (-7.6, 0.5)},
}
AGING_DB = 1.5                           # the LED's ageing allowance Broadcom's budgets use (p.6)

# ---- HFBR-2412TZ, the receiver [AV02 pp.25-27]
VCC_RX = (4.75, 5.25)                    # V, the range every characteristic is stated over
PRH_MAX = -40.0                          # dBm: at or below this the output is HIGH (dark)
PRL = (-24.0, -10.0)                     # dBm, -40 to +85 C: inside this the output is LOW (lit)
IOH_MAX = 250e-6                         # A at VO = 18 V, dark: the leakage a pull-up must beat
VOL_MAX, IOL_TEST = 0.5, 0.008           # V at 8 mA, lit
ICCH_MAX, ICCL_MAX = 6.3e-3, 10e-3       # A, dark / lit, at VCC 5.25 V
FIBER_CORE_MAX_UM, FIBER_NA_MAX = 100, 0.35   # the receiver's specs hold for fibers inside these

# ---- typical link timing [AV02 p.27; Figure 7]: NO MAXIMUM IS PUBLISHED.
T_PLH_TYP, T_PHL_TYP = 72e-9, 46e-9
PWD_TYP_RANGE = (25e-9, 55e-9)           # Figure 7, over the received-power range
NS_PER_M = 5e-9
# The assumption the timing checks use in place of the missing maximum: 1 us end to end, about
# ten times the typical 0.1 us, for the transmitter's FET and inverter as well. Stated, not
# Broadcom's.
T_LINK_ASSUMED_MAX = 1e-6

# ---- the juicer's own parts
R_LED, R_LED_TOL = 43.0, 0.01            # R213, R215
RDS_ON_HOT = 0.032 * 1.5                 # [AOS] at 4.5 V, x1.5 for a hot die
R19, R19_TOL = 2200.0, 0.01              # the reward receiver's pull-up
HC14_VT_PLUS_MAX, HC14_VT_MINUS_MIN = 3.15, 0.9   # [TI14] at 4.5 V
HCT14_VT_MINUS_MIN = 0.5                 # TI SCLS225G, the 74HCT14 the input used before

# ---- the cable, ASSUMED [568]
FIBER_DB_PER_KM = 3.5
MATING_DB = 0.75

# ---- the protocol's timing, which fiber must not disturb (spec Sec.2.2, Sec.2.3, Sec.3.1)
COMMAND_MIN = 1e-3                       # a reward command is HIGH >= 1 ms
WITNESS_LOW_MIN = 46e-3                  # the shortest LOW the witness decoder relies on
CFG_PULSE_CEILING = 35e-3                # config announcement pulses are under 35 ms
BAUD = 115200


def led_current_window() -> tuple[float, float]:
    """(min, max) LED current over +5V, VF and R_LED's tolerance.

    MIN: VF rises with IF, so at any IF below 60 mA, VF <= VF_MAX_60. Assume IF < 60 mA; then
    IF >= (V5_MIN - VF_MAX_60) / (R_LED(1+tol) + RDS) -- and if that exceeds 60 mA the assumption
    is contradicted, so IF >= 60 mA, inside the launched-power rows. The figure returned is that
    lower bound. MAX: VF >= VF_MIN_60 at any IF >= 60 mA, so IF <= (V5_MAX - VF_MIN_60) / (R(1-tol)).
    """
    lo = (V5_MIN - VF_MAX_60) / (R_LED * (1 + R_LED_TOL) + RDS_ON_HOT)
    hi = (V5_MAX - VF_MIN_60) / (R_LED * (1 - R_LED_TOL))
    return lo, hi


def led_resistor_watts() -> float:
    _, hi = led_current_window()
    return hi ** 2 * R_LED * (1 + R_LED_TOL)


def launched_power(fiber: str = "50/125") -> tuple[float, float]:
    """(min, max) dBm launched over the LED current window. The rows are at 60 and 100 mA and the
    power rises with current, so the window between them is bounded by the 60 mA minimum and the
    100 mA maximum -- valid only while the current stays inside 60-100 mA."""
    lo, hi = led_current_window()
    assert IF_RATED <= lo and hi <= IF_DC_MAX, (lo, hi)
    return PT[fiber][0.060][0], PT[fiber][0.100][1]


def loss_budget_db(fiber: str = "50/125") -> float:
    """Loss the link may have between the transmitter's 1 m and the receiver and still read LOW
    at end of life: launched minimum, less ageing, down to PRL's floor."""
    return launched_power(fiber)[0] - AGING_DB - PRL[0]


def overdrive_margin_db(fiber: str = "50/125") -> float:
    """How far the brightest new transmitter, at zero loss, stays under PRL's ceiling. Negative
    means a short link can overdrive the receiver."""
    return PRL[1] - launched_power(fiber)[1]


def max_run_m(inline_matings: int, fiber: str = "50/125") -> float:
    """The longest run the budget allows with `inline_matings` mated pairs between the two ports
    (patch panels, couplers), under the [568] assumptions."""
    left = loss_budget_db(fiber) - inline_matings * MATING_DB
    return max(0.0, left) / FIBER_DB_PER_KM * 1000.0


def pullup_window(v_pu_min: float, v_pu_max: float, v_ih: float, guard: float = 0.15) -> tuple[float, float]:
    """(least, greatest) pull-up for an open-collector HFBR-2412TZ output into a logic input with
    threshold `v_ih`: greatest so the dark leakage IOH_MAX still leaves v_ih + guard; least so the
    lit output never has to sink more than IOL_TEST, the current VOL is guaranteed at."""
    return v_pu_max / IOL_TEST, (v_pu_min - v_ih - guard) / IOH_MAX


def r19_dark_volts() -> float:
    """REWARD_IN_RAW with the fiber dark, worst case: +5V low, R19 high, full leakage."""
    return V5_MIN - IOH_MAX * R19 * (1 + R19_TOL)


def r19_lit_amps() -> float:
    """What U204 sinks when lit, worst case: +5V high, R19 low."""
    return V5_MAX / (R19 * (1 - R19_TOL))


def timing_fraction(interval: float, run_m: float = 300.0) -> float:
    """The assumed worst link delay at a `run_m` run, as a fraction of `interval`. The
    pulse-width change is at most the delay itself, so this bounds both."""
    return (T_LINK_ASSUMED_MAX + run_m * NS_PER_M) / interval


def uart_bit_fraction() -> float:
    """The assumed worst pulse-width distortion as a fraction of one 115200-baud bit (the fiber's
    length delays both edges alike, so it does not distort)."""
    return T_LINK_ASSUMED_MAX / (1.0 / BAUD)


def supply_draw_amps() -> dict[str, tuple[float, float]]:
    """{item: (typical-ish, worst) A} the links add to +5V, for spec Sec.7.4. The witness LED is
    lit while the box is armed and idle -- most of a session."""
    lo, hi = led_current_window()
    return {
        "witness LED (armed idle)": (lo, hi),
        "reward receiver (dark / lit)": (ICCH_MAX, ICCL_MAX),
        "R19 (only while a command is lit)": (0.0, r19_lit_amps()),
        "status LED (space bits only, ~1 % duty)": (0.01 * lo, 0.01 * hi),
    }


if __name__ == "__main__":
    lo, hi = led_current_window()
    print(f"LED current {lo * 1e3:.1f}-{hi * 1e3:.1f} mA; R {led_resistor_watts():.2f} W")
    for f in PT:
        try:
            print(f"{f}: launched {launched_power(f)}, budget {loss_budget_db(f):.1f} dB, "
                  f"overdrive margin {overdrive_margin_db(f):+.1f} dB")
        except AssertionError:
            pass
    for m in (0, 1, 2, 4):
        print(f"run with {m} inline matings: {max_run_m(m):.0f} m")
    for name, args in (("3V3 LVC541", (3.135, 3.465, 2.0)), ("5V LVC541", (4.75, 5.25, 2.0)),
                       ("3V3, VT+ 2.74", (3.135, 3.465, 2.74))):
        a, b = pullup_window(*args)
        print(f"pull-up {name}: {a:.0f} - {b:.0f} ohm")
    print(f"R19 dark {r19_dark_volts():.3f} V, lit {r19_lit_amps() * 1e3:.2f} mA")
    print(f"UART bit fraction {uart_bit_fraction():.3f}")
