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
MONOSTABLE_MIN = 10e-6                   # the control (no filter) takes any longer pulse as a request;
                                         # the '123 triggers on far shorter ones (TI SCHS142: 100 ns)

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
    level, highest VT-): True if C214 crosses VT- before the light ends, i.e. U205 switches and U20
    sees an edge -- a queued dose. r = 0 is the board without the filter (the receiver alone,
    ~0.1 us, and the request's monostable)."""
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
RESYNC_LIT = 350e-3                      # queue empty: lit longer than this (200 ms until fix round 5, I-9)


# Step 9t fix round 2 (ruling R-L111): a dose start that meets a request waits until the request is
# counted, so that the counter's two clocks never overlap: BUSY's 75.4 us at the slowest corner
# (hardware/spice/request_hold_off.py) and the start's own RC, 5.6 us (tests/queue_sim.py START_RC). 65 us until fix round 3,
# which corrected the '123's width constant at 1 nF.
REQUEST_HOLD_OFF = 82e-6


def _steps(n: float) -> float:
    return n * STEP_PERIOD * (1 + CRYSTAL_PPM)


def longest_lit_gap_in_step() -> float:
    """The longest the witness stays lit between two queued doses with the rotor in step: the
    inhibit's maximum, then up to a step to the first commanded edge, then up to a step to the
    first quadrature transition. The witness falls no earlier than DOSE_ACTIVE (the fall's
    synchroniser only delays it), so one thing more lengthens the gap: a request that arrives just as
    the dose would start holds it off (REQUEST_HOLD_OFF). 54.2 ms (54.16; 54.08 before the hold-off)."""
    return REQUEST_HOLD_OFF + _steps(INHIBIT_STEPS[1] + TO_FIRST_STEP_STEPS + TO_FIRST_COUNT_STEPS)


def longest_lit_gap_stalled() -> float:
    """The same with a rotor that does not move: the line is forced HIGH by commanded edge 97,
    96 steps after edge 1 (spec Sec.2.2, Sec.6.1's "rotor never moves at all"). 194.9 ms (194.82 before the hold-off). A rotor
    that starts late, anywhere before v = 96, lies between the two bounds."""
    return REQUEST_HOLD_OFF + _steps(INHIBIT_STEPS[1] + TO_FIRST_STEP_STEPS + (FORCED_RISE_EDGE - 1))


def ready_margin() -> float:
    """READY_LIT over the in-step bound, less a reader's timestamp resolution: 4.8 ms."""
    return READY_LIT - longest_lit_gap_in_step() - READER_RESOLUTION


def resync_margin() -> float:
    """RESYNC_LIT over the longest lit run with a dose owed (a stalled queued start, 194.9 ms),
    less a reader's timestamp resolution: 154.1 ms (29.3 ms before Step 9t)."""
    return RESYNC_LIT - longest_lit_with_a_dose_owed() - READER_RESOLUTION


# ------------------------------------- when the resync timer starts (fix round 3; re-review 2, I-8)
# A request sent into a box that is already lit and idle starts a dose the box did not owe at the
# last dark. Its own onset is bounded from the REQUEST, not from the last dark.
EDGE_PATH_ALLOWANCE = 0.1e-3             # REWARD_IN -> counted and the start released (WAIT, BUSY,
                                         # <= 75.4 us) -> the start's RC (<= 5.6 us) -> DOSE_ACTIVE:
                                         # <= 82 us, taken as 0.1 ms (~10 us until Step 9t fix round 2)


def longest_lit_after_request(stalled: bool) -> float:
    """From a request's light reaching the box (into a lit, idle box) to the line going dark:
    the filter's worst detection, the edge path, then up to a step to the first commanded edge and
    either up to a step to onset (in step: 3.3 ms) or 96 steps to the forced rise (stalled:
    144.0 ms). A request into a box still counting its inhibit, or with doses queued, goes dark no
    later than the bound from the last dark, which is later than the request."""
    steps = TO_FIRST_STEP_STEPS + ((FORCED_RISE_EDGE - 1) if stalled else TO_FIRST_COUNT_STEPS)
    return filter_detects_within() + EDGE_PATH_ALLOWANCE + _steps(steps)


def longest_lit_after_rearm_held(stalled: bool = True, stretched: bool = True) -> float:
    """BEFORE STEP 9t ONLY: a stop now empties the queue, so no dose is held at a re-arm. Kept because
    RESYNC_LIT was sized on it. A re-arm with doses held (fix round 5; the peer-fix review, I-9). The lit run starts at the
    frame's terminator, not at ARM: the terminator (100 ms, or up to 176 ms with a stalled tick
    short of an IWDG reset), then the arm, then the first held dose's onset, at once: up to a step
    to the first commanded edge and a step to onset in step (3.0 ms), or 96 steps to the forced
    rise stalled (143.7 ms). 243.7 ms with a plain terminator, 319.7 ms stretched."""
    terminator = CFG_TERMINATOR_BEFORE_9T + (IWDG_STALL_MAX if stretched else 0.0)
    steps = TO_FIRST_STEP_STEPS + ((FORCED_RISE_EDGE - 1) if stalled else TO_FIRST_COUNT_STEPS)
    return terminator + _steps(steps)


def longest_lit_with_a_dose_owed() -> float:
    """The longest lit interval, counted from the LATER of the last dark's end and the last request,
    while the box owes a dose: a stalled start after another dose, 194.9 ms. It was 319.7 ms, the
    re-arm with doses held, from Step 9o's fix round 5 until Step 9t emptied the queue at a stop."""
    return max(longest_lit_gap_stalled(), longest_lit_after_request(stalled=True))


def dark_after_inhibit(stalled: bool) -> float:
    """The latest the line goes dark, from the last dark, for a request sent inside the inhibit:
    the queued-dose bound, in step (54.2 ms) or stalled (194.9 ms)."""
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



# ------------------------------- the counting rule (Step 9o Part A fix round 4; touchtrain's I-1)
# Sec.9's rule as a peer implements it, run against a witness record. The question it answers: does
# the reader stop when the witness loses doses silently (a stuck-on Q201, a far end that reads
# lit, a drop at the full queue), and does it never stop for a loss the witness explains?
#
# The explanations (draft Sec.9 rule 4): a healthy box loses or fails to count a request only
# behind a dark interval of at least min_dose that is not counted as a dose: a fault (T_fault or
# more: a stall, a dose GL refuses, a dose in flight when ARM falls, a disarm, PRIME, PURGE, a
# configuration frame's 1450 ms lead or tail, the box off, POR), a bridged run (a queued dose
# bridged onto a gate closure's dark, or two doses bridged by a late fall), or the dark the record
# began in. A request lost to one of them was sent before that dark ended and is never witnessed,
# so the count can never fall below it afterwards: the loss is at most the LOWEST the count has
# been since that dark ended. A count above that at a resync is a silent loss.
BRIDGE_LIT = 35e-3                       # a lit pulse this long or shorter never ends a dark interval
MAX_OUTSTANDING = 15                     # the 74HC193 queue; rule 3


def _dark_runs(dark: list[tuple[float, float]], t_fault: float, min_dose: float,
               record_starts_dark: bool = False) -> list[tuple[float, float, str]]:
    """The raw dark segments merged across lit pulses of BRIDGE_LIT or less, each classified as
    Sec.3.1 and the decoder do: "dose", "explains" (not a dose, at least min_dose long: a fault, a
    bridged run, the record's first dark if the record began in it) or "short" (a ShortHigh)."""
    runs: list[list] = []
    for i, (a, b) in enumerate(dark):
        if runs and a - runs[-1][1] <= BRIDGE_LIT:
            runs[-1][1], runs[-1][2] = b, True
        else:
            runs.append([a, b, False, i == 0 and record_starts_dark])
    out = []
    for a, b, bridged, partial in runs:
        width = b - a
        if not bridged and not partial and min_dose <= width < t_fault:
            kind = "dose"
        elif width >= min_dose or partial:
            kind = "explains"
        else:
            kind = "short"
        out.append((a, b, kind))
    return out


def run_reader(dark: list[tuple[float, float]], wanted: list[float], end: float,
               rule: str = "explained", t_fault: float = 0.5, min_dose: float = 0.1526,
               record_starts_dark: bool = False, resync_lit: float = RESYNC_LIT,
               dark_stop: bool = True) -> dict:
    """A peer's reader of the witness, Sec.9 rules 1-5, against a record.

    dark: the witness's dark segments (start, end), time-ordered, in seconds; lit elsewhere.
    wanted: the instants the peer wants to send a request, as the leading (lit) edge of the
    command at its transmitter (m-1). It sends one only while the count is under 15, it has not
    stopped, and the witness has not been dark for t_fault or longer (rule 3; dark_stop=False is
    the negative control without that clause). A dark is measured over the run, across lit pulses
    of BRIDGE_LIT or less, so a configuration frame's fields do not restart it.
    resync_lit: the queue-empty threshold (RESYNC_LIT; 0.2 is fix round 4's, the I-9 control).
    rule: "explained", this draft's rule 4; "zero", fix round 3's (zero the count at every resync:
    the negative control that never stops); "strict" (stop at any count above zero: the negative
    control with no explanations); "unlowered" (the explanation's allowance is the count at the
    dark's end, never lowered: the negative control for the lowest-count clause).

    Returns the requests sent, the stop instant (None if it never stopped) and the events logged:
    ("unwitnessed", t, k) for k requests a resync wrote off as explained (delivered or not: a jam
    steps the motor into it, a dead encoder delivers unrecorded), ("anomaly", t, k) for a stop,
    ("unrequested", t) for a dose witnessed with nothing outstanding."""
    runs = _dark_runs(dark, t_fault, min_dose, record_starts_dark)
    ev: list[tuple[float, int, str, object]] = []
    for a, b in dark:
        ev.append((a, 0, "dark", None))
        ev.append((b, 1, "lit", None))
    for a, b, kind in runs:
        ev.append((b, 2, "run", kind))
    for t in wanted:
        ev.append((t, 3, "want", None))
    ev.sort(key=lambda e: (e[0], e[1]))
    count, allowance, stopped = 0, 0, None
    sent: list[float] = []
    log: list[tuple] = []
    lit, last_lit, last_sent, fired = True, -math.inf, -math.inf, False
    dark_from = 0.0 if record_starts_dark else None

    def resync(t: float) -> None:
        nonlocal count, allowance, stopped
        if count == 0 or rule == "zero":
            if count:
                log.append(("unwitnessed", t, count))
            count, allowance = 0, 0
        elif rule != "strict" and count <= allowance:
            log.append(("unwitnessed", t, count))
            count, allowance = 0, 0
        else:
            log.append(("anomaly", t, count))
            stopped = t

    def due(t_next: float) -> None:
        nonlocal fired
        start = max(last_lit, last_sent)
        if lit and not fired and stopped is None and start + resync_lit < t_next:
            fired = True
            resync(start + resync_lit)

    for t, _, what, kind in ev:
        due(t)
        if what == "dark":
            if dark_from is None or t - last_lit > BRIDGE_LIT:
                dark_from = t
            lit = False
        elif what == "lit":
            lit, last_lit, fired = True, t, False
        elif what == "run":
            if kind == "dose":
                if count:
                    count -= 1
                else:
                    log.append(("unrequested", t))
            elif kind == "explains":
                allowance = count
        elif (stopped is None and count < MAX_OUTSTANDING
              and not (dark_stop and not lit and t - dark_from >= t_fault)):
            count += 1
            sent.append(t)
            last_sent, fired = t, False
        if rule != "unlowered":
            allowance = min(allowance, count)
    due(end)
    return {"sent": sent, "stopped": stopped, "log": log, "count": count}


# ------------------------------ pacing by time on the chair rig (fix round 4; wl-xcon's F1)
# On the rig wl-xcon commands through the sync box and does not see the witness live. If it paces
# by time, the figure it needs is the longest a healthy, armed box takes to finish one dose and be
# ready to start the next: the box then drains at least one request per that interval, so requests
# spaced at least that far apart never build a queue while it is armed.
WLXCON_PACE = (0.052, 0.300)             # wl-xcon's proposal: 0.052 + 0.300 n s per dose


def dose_cycle_max(revolutions: int) -> float:
    """From a request's light reaching an idle box (or from the previous dose's DOSE_ACTIVE
    falling, with doses queued) to the moment the box can start the next dose: the filter's
    detection and the edge path; up to a step to the first commanded edge and the 200 N commanded
    steps of the train (DOSE_ACTIVE counts commanded steps, not rotor motion, so a slow or stalled
    rotor does not lengthen it); then the re-trigger inhibit's 34.5 steps. 349.2 ms at one
    revolution, 1238.2 ms at four. REQUEST_HOLD_OFF is inside the edge path's allowance, and for a
    queued dose it is less than the detection it does not have. The stalled start's 194.9 ms lit gap lies inside it: it delays
    the witness, not DOSE_ACTIVE. A stall latches a fault, and since Step 9p the box stops: the
    stall hold (U208) closes the ARM gate, so no further dose starts until PRIME, the status line reads
    armed=0 within 149.5 ms, and since Step 9t the waiting requests are thrown away. Until Step 9p
    it did not (fix round 5, C-1: the start gate had no stall term)."""
    steps = TO_FIRST_STEP_STEPS + 200 * revolutions + INHIBIT_STEPS[1]
    return filter_detects_within() + EDGE_PATH_ALLOWANCE + _steps(steps)


def wlxcon_pace(revolutions: int) -> float:
    return WLXCON_PACE[0] + WLXCON_PACE[1] * revolutions


def wlxcon_pace_margin(revolutions: int) -> float:
    """wl-xcon's per-dose spacing over dose_cycle_max: 2.8 ms at one revolution, 13.8 ms at four."""
    return wlxcon_pace(revolutions) - dose_cycle_max(revolutions)


# -------------------------------------- the arm on the witness record (fix round 4; wl-xcon's F5)
# The frame ends in a 50 ms lit terminator (100 until Step 9t), and the arm continues it with no seam (DOSE_PULSE
# idles LOW): the arm itself has no edge. While disarmed, nothing else is lit for longer than that
# terminator (or an abandoned attempt's 50 ms LOW), stretched by a stalled tick that has not yet
# reset the core: about 66-76 ms on the box, then the IWDG resets it and the line goes dark (spec
# Sec.2.2.1, plan Task 13).
CFG_TERMINATOR = 50e-3
CFG_TERMINATOR_BEFORE_9T = 100e-3
HSI16_SLOWEST = 0.9715                   # -2.85 % over -40 to +85 C: trim, temperature and supply
                                         # (firmware/platform/g030/clock.c; -1.85 % over 0-85 C)
IWDG_STALL_MAX = 76e-3


ARM_LIT = 200e-3                         # the witness route's own threshold: armed if the lit run
                                         # from the terminator is longer (F5; not RESYNC_LIT)


def disarmed_lit_max() -> float:
    """The longest lit run while disarmed: 126 ms (176 until Step 9t), under ARM_LIT."""
    return CFG_TERMINATOR + IWDG_STALL_MAX


def arm_after_lit() -> float:
    """The latest ARM rises after the line goes lit, with the supervisor's 1 ms tick running: the
    terminator on the slowest HSI16 and one tick. 52.5 ms. A STALLED TICK DOES NOT MAKE ARM LATE: it
    abandons the frame. The line can stay lit past 60 ms (at most disarmed_lit_max()), then goes dark,
    and the whole frame replays, so ARM rises about 3.5 s later. A request sent on that "ready" is
    discarded; the dark explains it, so the reader logs it "unwitnessed" and goes on (rule 4;
    tests/test_stop_discard.py)."""
    return CFG_TERMINATOR / HSI16_SLOWEST + 1e-3


def ready_after_arm_margin() -> float:
    """READY_LIT over arm_after_lit(), less a reader's timestamp resolution: 6.5 ms. Since Step 9t a
    request before ARM is discarded, so "ready" must never show first."""
    return READY_LIT - arm_after_lit() - READER_RESOLUTION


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
    print(f"lit run at a re-arm with doses held: {longest_lit_after_rearm_held(True, False) * 1e3:.1f}-"
          f"{longest_lit_after_rearm_held() * 1e3:.1f} ms stalled, "
          f"{longest_lit_after_rearm_held(False, False) * 1e3:.1f} ms in step")
    for n in (1, 2, 3, 4):
        print(f"{n} rev: dose cycle <= {dose_cycle_max(n) * 1e3:.1f} ms; wl-xcon's pace "
              f"{wlxcon_pace(n) * 1e3:.0f} ms, margin {wlxcon_pace_margin(n) * 1e3:.1f} ms")
    print(f"longest lit run while disarmed: {disarmed_lit_max() * 1e3:.0f} ms")
