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
# [TI14] Sec.6.5 rows at VCC 4.5 V and 6 V; between them a straight line in VCC (the table gives
# no other point; every threshold here is linear in VCC to within the table's own rounding).
HC14_VT = {"VT+": {4.5: (1.7, 3.15), 6.0: (2.1, 4.2)}, "VT-": {4.5: (0.9, 2.2), 6.0: (1.2, 3.0)}}
HC14_IIN_MAX = 1e-6                      # A, input leakage, 6 V row [TI14]

# ---- the lit-width filter (fix round 1, review I-2, ruling R-L94): R218 / C214
R_FLT, R_FLT_TOL = 10e3, 0.01            # Panasonic ERJ-3EKF1002V
C_FLT, C_FLT_TOL = 10e-9, 0.05           # Murata GCM1885C1H103JA16D, C0G: no bias or ageing loss
GLITCH_TEST = 50e-6                      # the controller's negative control: must not queue
MONOSTABLE_MIN = 10e-6                   # U16 (22k, 1 nF): any input pulse longer than this counts

# ---- POR (the sequencer's R54 100k 1 % x C60 1 uF 10 %, into U30, SN74HCT14) -- fix round 1, I-3
POR_R, POR_R_TOL = 100e3, 0.01
POR_C, POR_C_TOL = 1e-6, 0.10
HCT14_VT_PLUS = {4.5: (1.2, 1.9), 5.5: (1.4, 2.1)}   # TI SCLS225G Sec.6.5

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


def hc14_threshold(edge: str, vcc: float) -> tuple[float, float]:
    """(min, max) of the 74HC14's VT+ or VT- at `vcc`, linear between [TI14]'s 4.5 V and 6 V rows."""
    lo, hi = HC14_VT[edge][4.5], HC14_VT[edge][6.0]
    f = (vcc - 4.5) / 1.5
    return lo[0] + f * (hi[0] - lo[0]), lo[1] + f * (hi[1] - lo[1])


def filter_dark_volts(v5: float, leak: float = IOH_MAX) -> float:
    """REWARD_IN_FILT with the fiber dark: +5V less the receiver's leakage through R19 (high) and
    the 74HC14's input leakage through R218 (high)."""
    return v5 - leak * R19 * (1 + R19_TOL) - HC14_IIN_MAX * R_FLT * (1 + R_FLT_TOL)


def filter_rejects_below() -> float:
    """The shortest lit interval that can reach U205 at ANY corner: C214 falls from the lowest
    dark level toward 0 V through the smallest tau and must pass the highest VT-. Anything lit for
    less is rejected everywhere."""
    tau = R_FLT * (1 - R_FLT_TOL) * C_FLT * (1 - C_FLT_TOL)
    return min(tau * math.log(filter_dark_volts(v5) / hc14_threshold("VT-", v5)[1])
               for v5 in (V5_MIN, V5_MAX))


def filter_detects_within() -> float:
    """The longest a lit interval takes to reach U205 at ANY corner: from the highest dark level
    (no leakage) toward VOL max through the largest tau, to the lowest VT-."""
    tau = R_FLT * (1 + R_FLT_TOL) * C_FLT * (1 + C_FLT_TOL)
    worst = 0.0
    for v5 in (V5_MIN, V5_MAX):
        v0 = filter_dark_volts(v5, leak=0.0) + 2 * HC14_IIN_MAX * R_FLT * (1 + R_FLT_TOL)
        vt = hc14_threshold("VT-", v5)[0]
        worst = max(worst, tau * math.log((v0 - VOL_MAX) / (vt - VOL_MAX)))
    return worst


def filter_releases_within() -> float:
    """The longest C214 takes, after the light ends, to climb back past VT+ max through R19 + R218,
    from 0 V toward the lowest dark level."""
    tau = (R19 * (1 + R19_TOL) + R_FLT * (1 + R_FLT_TOL)) * C_FLT * (1 + C_FLT_TOL)
    worst = 0.0
    for v5 in (V5_MIN, V5_MAX):
        vf = filter_dark_volts(v5)
        worst = max(worst, tau * math.log(vf / (vf - hc14_threshold("VT+", v5)[1])))
    return worst


def lit_pulse_reaches_schmitt(width: float, r: float = R_FLT, c: float = C_FLT) -> bool:
    """Timed model of one lit pulse at the WORST corner for rejection (smallest tau, lowest dark
    level, highest VT-): True if C214 crosses VT- before the light ends, i.e. U205 switches and U16
    sees an edge -- a queued dose. r = 0 is the board without the filter (the receiver alone,
    ~0.1 us, and U16's 10 us)."""
    if r == 0:
        return width > MONOSTABLE_MIN
    tau = r * (1 - R_FLT_TOL) * c * (1 - C_FLT_TOL)
    for v5 in (V5_MIN, V5_MAX):
        v_end = filter_dark_volts(v5) * math.exp(-width / tau)
        if v_end < hc14_threshold("VT-", v5)[1]:
            return True
    return False


def command_detected(width: float, r: float = R_FLT, c: float = C_FLT) -> bool:
    """Timed model of one lit command at the WORST corner for detection: True if C214 reaches the
    lowest VT- at every corner before the light ends."""
    tau = r * (1 + R_FLT_TOL) * c * (1 + C_FLT_TOL)
    for v5 in (V5_MIN, V5_MAX):
        v0 = filter_dark_volts(v5, leak=0.0) + 2 * HC14_IIN_MAX * r * (1 + R_FLT_TOL)
        v_end = VOL_MAX + (v0 - VOL_MAX) * math.exp(-width / tau)
        if v_end > hc14_threshold("VT-", v5)[0]:
            return False
    return True


def por_window() -> tuple[float, float]:
    """(shortest, longest) POR, seconds, from +5V stepping up: R54 x C60 charging to U30's VT+
    (SN74HCT14, linear in VCC between the 4.5 V and 5.5 V rows). C60's X7R bias loss would only
    shorten it; spec Sec.12 measures it."""
    def vt(v5, i):
        a, b = HCT14_VT_PLUS[4.5][i], HCT14_VT_PLUS[5.5][i]
        return a + (v5 - 4.5) * (b - a)
    lo = POR_R * (1 - POR_R_TOL) * POR_C * (1 - POR_C_TOL) * math.log(V5_MAX / (V5_MAX - vt(V5_MAX, 0)))
    hi = POR_R * (1 + POR_R_TOL) * POR_C * (1 + POR_C_TOL) * math.log(V5_MIN / (V5_MIN - vt(V5_MIN, 1)))
    return lo, hi


INSTALL_PASS_DBM = PRL[0] + AGING_DB     # -22.5 dBm: the received power a new link must show


def contract_corner_margin_db(run_m: float = 100.0, inline_matings: int = 2) -> float:
    """What the budget leaves beyond ageing at the contract's own corner (fix round 1, I-4)."""
    return loss_budget_db() - FIBER_DB_PER_KM * run_m / 1000 - MATING_DB * inline_matings


def added_heat_watts(vbat: float = 8.4) -> dict[str, float]:
    """Worst-case heat the witness link adds inside the box (fix round 1, I-4): U1 drops VBAT to
    +5V for the LED current, R213 and the LED. VF at 100 mA typical 1.84 V (p.20) as the LED's
    drop at the window's top."""
    i = led_current_window()[1]
    return {"U1": i * (vbat - V5_MIN), "R213": led_resistor_watts(), "LED": i * 1.84}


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


# ------------------------------------------- the ready and resync rules (fix round 2, I-7; R-L95)
# What the witness shows between queued doses, from the sequencer's own figures (spec Sec.2.2,
# Sec.3.1 and Sec.6.1; gen_juicer_sequencer.py). All times run off the crystal step clock.
STEP_PERIOD = 2 ** 14 / 11.0592e6        # 74HC4060 /2^14 of 11.0592 MHz: 1.4815 ms (675 Hz)
CRYSTAL_PPM = 50e-6
INHIBIT_STEPS = (33.5, 34.5)             # the re-trigger inhibit, 49.6-51.1 ms, from DOSE_ACTIVE's fall
TO_FIRST_STEP_STEPS = 1.0                # DOSE_ACTIVE rises at any phase of STEP_CLK: <= 1 step to edge 1
TO_FIRST_COUNT_STEPS = 1.0               # edge 1 to the first quadrature transition, a rotor in step (Sec.2.2)
FORCED_RISE_EDGE = 97                    # a still rotor: the line is forced HIGH by commanded edge 97 (v = 96)
READER_RESOLUTION = 1e-3                 # a reader's millisecond timestamps
CFG_PULSE_MAX = 20.4e-3                  # configuration pulses, lit, only while disarmed
READY_LIT = 60e-3                        # ready: lit longer than this
RESYNC_LIT = 200e-3                      # queue empty: lit longer than this


def _steps(n: float) -> float:
    return n * STEP_PERIOD * (1 + CRYSTAL_PPM)


def longest_lit_gap_in_step() -> float:
    """The longest the witness stays lit between two queued doses with the rotor in step: the
    inhibit's maximum, then up to a step to the first commanded edge, then up to a step to the
    first quadrature transition. The witness falls no earlier than DOSE_ACTIVE (the fall's
    synchroniser only delays it), so nothing else lengthens the gap. 54.1 ms."""
    return _steps(INHIBIT_STEPS[1] + TO_FIRST_STEP_STEPS + TO_FIRST_COUNT_STEPS)


def longest_lit_gap_stalled() -> float:
    """The same with a rotor that does not move: the line is forced HIGH by commanded edge 97,
    96 steps after edge 1 (spec Sec.2.2, Sec.6.1's "rotor never moves at all"). 194.8 ms. A rotor
    that starts late, anywhere before v = 96, lies between the two bounds."""
    return _steps(INHIBIT_STEPS[1] + TO_FIRST_STEP_STEPS + (FORCED_RISE_EDGE - 1))


def ready_margin() -> float:
    """READY_LIT over the in-step bound, less a reader's timestamp resolution: 4.9 ms."""
    return READY_LIT - longest_lit_gap_in_step() - READER_RESOLUTION


def resync_margin() -> float:
    """RESYNC_LIT over the stalled bound, less a reader's timestamp resolution: 4.2 ms."""
    return RESYNC_LIT - longest_lit_gap_stalled() - READER_RESOLUTION


# ------------------------------------- when the resync timer starts (fix round 3; re-review 2, I-8)
# A request sent into a box that is already lit and idle starts a dose the box did not owe at the
# last dark. Its own onset is bounded from the REQUEST, not from the last dark.
EDGE_PATH_ALLOWANCE = 0.1e-3             # REWARD_IN -> U16's monostable (~10 us) -> the queue's gates
                                         # -> DOSE_ACTIVE: asynchronous logic, taken as <= 0.1 ms [A]


def longest_lit_after_request(stalled: bool) -> float:
    """From a request's light reaching the box (into a lit, idle box) to the line going dark:
    the filter's worst detection, the edge path, then up to a step to the first commanded edge and
    either up to a step to onset (in step: 3.3 ms) or 96 steps to the forced rise (stalled:
    144.0 ms). A request into a box still counting its inhibit, or with doses queued, goes dark no
    later than the bound from the last dark, which is later than the request."""
    steps = TO_FIRST_STEP_STEPS + ((FORCED_RISE_EDGE - 1) if stalled else TO_FIRST_COUNT_STEPS)
    return filter_detects_within() + EDGE_PATH_ALLOWANCE + _steps(steps)


def longest_lit_with_a_dose_owed() -> float:
    """The longest lit interval, counted from the LATER of the last dark's end and the last request,
    while the box owes a dose: the larger of the two bounds. 194.8 ms."""
    return max(longest_lit_gap_stalled(), longest_lit_after_request(stalled=True))


def dark_after_inhibit(stalled: bool) -> float:
    """The latest the line goes dark, from the last dark, for a request sent inside the inhibit:
    the queued-dose bound, in step (54.1 ms) or stalled (194.8 ms)."""
    return longest_lit_gap_stalled() if stalled else longest_lit_gap_in_step()


def dark_after_request(request_at: float, stalled: bool) -> float:
    """When the line goes dark for one request into an idle box lit since t = 0 (r3-1)."""
    return max(request_at + longest_lit_after_request(stalled), dark_after_inhibit(stalled))


def resync_fires_while_owed(request_at: float, stalled: bool, timer: str = "later") -> bool:
    """An idle, lit box (the last dark ended at t = 0, nothing queued); a peer sends one request at
    t = request_at. Does a RESYNC_LIT timer fire before the line goes dark for that dose?
    timer="later": counted from the later of the last dark and the last request (the rule).
    timer="dark": counted from the last dark only (fix round 2's wording; the negative control).
    Step 9o Part B (re-review 3, r3-1): a request inside the re-trigger inhibit (the first 51.1 ms
    after the last dark) waits for it to end, so its dark comes no earlier than the inhibit's own
    bound from the last dark -- in step or stalled, as the request's dose is."""
    dark_at = dark_after_request(request_at, stalled)
    start = max(0.0, request_at) if timer == "later" else 0.0
    return start + RESYNC_LIT < dark_at and request_at < start + RESYNC_LIT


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
    print(f"filter: rejects < {filter_rejects_below() * 1e6:.1f} us, detects within "
          f"{filter_detects_within() * 1e6:.0f} us, releases within {filter_releases_within() * 1e6:.0f} us")
    a, b = por_window()
    print(f"POR {a * 1e3:.1f}-{b * 1e3:.1f} ms; install pass {INSTALL_PASS_DBM} dBm; "
          f"contract-corner margin {contract_corner_margin_db():.2f} dB; heat {added_heat_watts()}")
    print(f"lit gap with doses queued: in step <= {longest_lit_gap_in_step() * 1e3:.2f} ms, stalled <= "
          f"{longest_lit_gap_stalled() * 1e3:.1f} ms; ready > {READY_LIT * 1e3:.0f} ms (margin "
          f"{ready_margin() * 1e3:.1f} ms), resync > {RESYNC_LIT * 1e3:.0f} ms (margin {resync_margin() * 1e3:.1f} ms)")
    print(f"lit after a request into an idle box: in step <= {longest_lit_after_request(False) * 1e3:.2f} ms, "
          f"stalled <= {longest_lit_after_request(True) * 1e3:.1f} ms; with a dose owed, from the later of "
          f"the last dark and the last request: <= {longest_lit_with_a_dose_owed() * 1e3:.1f} ms")
