"""The battery power path, before and after Step 9g (ruling R-L63) and its fix round 1 (ruling
R-L67): soft-start, plate short, surge Schottkys, the FET chosen on the plate short, and a
series resistor in each ideal-diode gate.

STEP 9m (ruling R-L75): THE SHEET'S CONTROLLER IS NOW THE LTC4414 (U4, U5), ADI's own model,
CONTROLLER below. Everything else on the sheet the bench reads (SHEET) is unchanged, R15/R16's
1k included. The Step 9g bench below -- CASES, BEFORE_CASES, REJECTED_CASES, compare() and the
r2_behavioural rows -- ran the behavioural LTC4412HV, the sheet's controller until Step 9m, and
keeps it (STEP9G_CONTROLLER): its figures are the record of that design and of why it changed,
and every one of its netlists is byte-identical to the one it ran. What this docstring says
about the LTC4412HV is about that bench. The LTC4414's own runs are ROUND2_CASES' ltc4414_adi
rows (LTspice); what they could not show -- pack A's takeover after a plate short and two packs
sharing -- the spec's sec.12 measures on the assembled board.

Hand-written, like every bench here: the kicad-happy:spice skill has no template for an
ideal-diode OR or a load switch. Re-derived from the power-path verification of 2026-12-06
(ngspice, Vishay's own SI4435DDY model, a behavioural LTC4412HV), which found the defects
the BEFORE cases below reproduce.

THE CIRCUIT (power sheet, gen_juicer_power.py; SHEET below ties each value to the netlist).
Per pack x = A, B: the NP-F cell (V, 0.1 ohm) -> its plate contact -> the plate and lead
loop (L, 10 mohm; the variable of the plate-short sweep) -> the feedthrough (10 nF to the
wall, 1 nH) -> the JST VH contact (5 mohm) -> the fuse (Littelfuse 0297003, 33.75 mohm
typical cold, REV11042021; 5 nH) -> PACK_x (100 nF, the 40k sense string, and since Step 9g
the MBRS540T3G to GND) -> the ideal-diode FET (D = PACK_x, S = VCELL, G = PACK_x_FET_G)
driven by the LTC4412HV (VIN = PACK_x, SENSE = VCELL, CTL = GND, GATE = PACK_x_GATE, which
reaches PACK_x_FET_G through 1k since fix round 1; GPIN_x / GATE_x in the netlist below) ->
VCELL (2 x 100 nF) ->
Q1 (S = VCELL, D = VBAT) -> VBAT: the bulk (88 uF effective: 2 x 22 uF X7R at ~85 % plus the
other sheets' ~44 uF, 1.5 mohm, 0.5 nH), 0.6 uF HF, the 40k VBAT_SENSE string, and the
loads, which fade out below ~3 V so a collapsed rail stays sane: the drive (hold 0.70 A,
dose 1.36 A) and the logic (0.1 A). SW1 is a break-before-make changeover from PWR_SW to
GND (ON) or VCELL (OFF). Since Step 9g PWR_SW reaches Q1's gate (PWR_GATE) through 100k,
and PWR_GATE carries 100 nF to the source and 10 nF to the drain.

THE SCHOTTKY'S OWN DUTY (ISKB_MAX, QSKB): when the ideal-diode FET turns off, the lead's
current commutates into it -- at most 21.5 A (1 uH, fast corner) and 0.40 mC with the
SiRA01DP (21 A and 0.42 mC at 2 uH with round 0's SiR167DP),
against an IFSM of 190 A for a 60 Hz half-sine (~1 C). The checks hold it to IFSM / 4.

THE MODELS, and whose they are:
  * FETs: the maker's. vishay_sira01dp.lib (the sheet's, ECN S17-1635 Rev. A),
    vishay_sir167dp.lib (round 0's, ECN S18-1217 Rev. A) and vishay_si4435ddy.lib (Step 9e's,
    ECN S12-2749 Rev. B), Vishay's PSpice subcircuits adapted for ngspice by syntax only:
    `TC=a,b` -> `tc1=a tc2=b`, `T_measured` -> `TNOM`, model names suffixed per device, and
    the body diodes' positional area written `area=`. One value is changed: the SiRA01DP body
    diode's grading coefficient M = 1 -> 0.999 (ngspice divides by 1 - M; its header says
    why that changes nothing). proxy_sir1309dp.lib is NOT the maker's: Vishay publishes no
    SiR1309DP model, so it is the SiR167DP's scaled to the SiR1309DP's data sheet, used only
    to rank that part in compare() (its header).
  * Junction temperature: the maker's RC networks, vishay_sir167dp_zth.lib and
    vishay_sira01dp_zth.lib (from the same zips; values unchanged, each network driven by the
    FET's dissipation as a voltage). Every case starts them at TAMB = 66 C, the interior
    limit; TJ_* is the hottest of the four networks (junction-to-ambient and -case, Cauer
    and Foster). They model a uniformly heated die: no current crowding in linear mode.
  * LTC4412HV: the CASES below run ltc4412hv_behavioural.lib, NOT the maker's model: written
    from the data sheet and calibrated to its tG(ON)/tG(OFF) at 1 nF (its header says what is
    read and what is assumed), with typ / slow / fast corners. ADI's own LTC4412.sub (and
    LTC4414.sub, LTC4416.sub) are encrypted and run only in LTspice; since Step 9g round 2
    (ruling R-L67 (5)) they run here too, through CONTROLLERS and the LTspice runner below
    (_run_ltspice(); ROUND2_CASES, round2(), characterise()). ADI's models are one typical
    part each: no corners. Round 2's findings are in the spec's sec.7.3 and sec.14 and in
    ROUND2 below.
  * MBRS540T3G: NOT the maker's. onsemi publishes no SPICE model on the part's page, so
    MBRS540 below is a fit to onsemi's data sheet MBRS540T3/D Rev. 13 (February 2026):
    0.30 V at 0.1 A on the 25 C Figure 2 maximum curve, its 70 mV/decade slope there, and the
    table's 0.50 V maximum at 5 A (giving 0.96 V at 30 A, 1.62 V at 70 A -- high, which is
    the pessimistic direction for a clamp). Its maximum leakage at 8.4 V is ~50 uA at 25 C
    (Figure 4); the bench leaves it out (beside the 40k string's 210 uA it changes nothing
    in a transient).

THE SCENARIOS (CASES): every case is one ngspice transient; each check is (measure, lo, hi).
  * switch-on, both packs seated, VBAT from 0 (hold load): Q1's inrush, VGS(Q1), rise time;
  * hot-plug a pack with SW1 already ON: the same, through the pack's body diode;
  * switch-off at hold and at dose current: the switch-off time and Q1's energy;
  * a pack seated while SW1 is OFF (review 1, M-8): Q1 stays off (VGS -1.27 V, 70 mA for
    microseconds, VBAT +4 mV);
  * plate short on pack B, the pack supplying (Bsup: A 6.0 V, B 8.45 V) or sharing (7.4 V
    each), dose load, lead L 10 nH / 0.1 / 0.2 / 1 / 2 uH, LTC4412HV corners typ / slow /
    fast, with and without the GATE junction (GCL);
  * high-into-low hot-plug (B at 8.45 V seated into a box running on A at 6.0 V, dose);
  * hot removal of the supplying pack at 8.45 V with the other at 6.9 V (dose);
  * the dose-end reverse transient into the weaker pack (_dose_end): the verification's MC
    gave 72 mA; this bench, with the fuse and contact resistance in each lead, shows it only
    for pack B 0.17-0.28 V above pack A (outside that band A either still conducts at hold
    or is off through the dose). Swept 0.16-0.31 V at two threshold corners in round 0: up to
    167 mA, above 10 mA for up to 2.2 ms (SiR167DP); 171 mA and 3.5 ms with the SI4435DDY.
    The SiRA01DP's cases: 160 mA (0.26 V) and 1.6 ms above 10 mA (0.20 V). The steady figure
    after it is ~0.2 mA forward (the sense string). Cases at 0.20 and 0.26 V.
The BEFORE cases run the Step 9e sheet (SI4435DDY, Q1 gate hard on PWR_SW, no Schottky, no
gate resistor) and must show each defect again: a negative control that the bench can fail.
The REJECTED cases run round 0's SiR167DP on this sheet and must latch (below).

RATINGS the checks use (each from the part's own data sheet):
  * SiRA01DP (Vishay 75510, S17-1412-Rev. A): VGS +16 / -20 V; IDM -150 A at t = 100 us; the
    plate short is held to IDM / 1.5 = 100 A; Tj 150 C maximum, held here to 125 C.
  * SiR167DP (Vishay 76017, S18-0209-Rev. A): VGS +/-25 V; IDM -120 A at t = 100 us.
  * SI4435DDY (Vishay 68841, S09-0863-Rev. C): IDM -50 A, VGS +/-20 V.
  * LTC4412HV (ADI 4412hvfs): VIN, SENSE absolute minimum -14 V; GATE -0.3 V (see below).
  * Littelfuse MINI 297 3 A (REV11042021): typical melting I2t 9.4 A2s; opening time at 600 %
    of rating 0.03 s min / 0.1 s max. The checks hold the fuse I2t of every transient to a
    tenth of the melting I2t, so no transient opens a fuse.

WHAT THE PLATE SHORT SHOWS (the AFTER sheet, SiRA01DP, 1k gate resistors). The first
microsecond is set by the lead: di/dt ~V/L (42 A/us at 0.2 uH), and the peak by L and the
loop resistance. VBAT's bulk discharges backwards through Q1 and the ideal-diode FET into the
short until the LTC4412HV turns the FET off. Peak 96.8 A at 10 nH (102 A at 1 nH, 0.68 x IDM;
10 nH is the floor of the 1.5 x margin), 70-78 A at 0.1 uH, 58-68 A at 0.2 uH, 30-42 A at
1 uH, 20-32 A at 2 uH; above 1 A for 8-65 us; PACK_B >= -0.81 V. Q5 conducts the peak at VGS
-3.4 to -3.7 V (the LTC4412HV holds it lightly on in forward regulation), so it saturates:
VDS 2-6 V at the peak, up to ~230 W for a few microseconds. Vishay's SOA charts hold only for |VGS| at or
above the RDS(on) specification point (4.5 V), so the junction is the operative limit (review
1, I-3): <= 72 C from 66 C by Vishay's RC networks, every case. VCELL falls to 2.0-2.7 V at
the slow corner (1.98 V at 0.5 uH in compare(); 2.8-3.9 V typ, >= 4.2 V fast) -- below the LTC4412HV's 2.5 V operating range
for microseconds -- and the FET's gate, held by its Cgs, drags the GATE pin below GND: at
the slow corner -0.6 V at 0.14 mA through the 1k (1.3 mA and -0.68 V without it; GCL models
the junction). That is past the pin's -0.3 V absolute minimum. The typ corner stays above
-0.3 V; the fast corner never goes below GND. No candidate FET keeps VCELL >= 2.5 V at the
slow corner (compare(): the SiR167DP 1.7-2.0 V, the SiR1309DP proxy 1.6-1.9 V, the SiRA01DP
2.0-2.7 V; the SI4435DDY, Ciss 1.35 nF, did, but its IDM is 50 A).
THE LATCH (review 1, I-2). WITHOUT the junction (GCL=0) round 0's SiR167DP latched at the
slow corner from 0.1 to 1 uH: the controller, below its range, leaves the FET on and the
healthy pack feeds 20-23 A through both fuses (660-770 % of 3 A). Neither FET is enhanced
then: Q2 dissipates ~18 W (VGS ~-1.6 V, VDS 0.78 V), Q5 13-23 W -- not the ~10 W round 0
wrote. Littelfuse's MINI 297 opens within 0.1 s at 600 %; typically at its melting I2t,
9.4 / 23^2 = 18 ms. By Vishay's RC networks from 66 C (latch_tj()), the SiR167DP's Q2 reaches
141 C at 18 ms and 198 C at 0.1 s; Q5 at 23 W, 163 C at 18 ms. So a latch is inside the FET's
rating only at the typical fuse time, and at the fuse's maximum it can cost the FET as well
as the fuse. THE SiRA01DP DOES NOT LATCH: every no-junction case recovers (its lower Crss and
gate charge let the controller turn it off before VCELL falls as far). Were it to latch at
the same dissipation it would fare no better (186 C at 0.1 s at 18 W): the argument for it
is that it does not latch in this model, which is still a behavioural model below the
controller's documented range.
THE GATE RESISTOR (R15, R16; review 1, I-5). 1k from each GATE pin to its FET's gate adds no
leakage to GND, so IG(SRC) and the reverse-current figure stand. With the SiRA01DP at the slow
corner, 0.2 / 0.1 / 2 uH: pin current 0.14 mA / <1 uA / 0 (without: 1.31 mA / <1 uA / 0); pin
minimum -0.61 / -0.46 / +0.16 V (without: -0.68 / -0.47 / -0.10 V); VCELL minimum 2.15 / 2.38
/ 2.73 V (without: 2.26 / 2.38 / 2.73 V); reverse feed above 1 A 41 / 40 / 64 us (without: 31
/ 40 / 64 us). Peak, typ and fast corners, hot-plug and dose-end are unchanged. It limits the
current, not the voltage: no value holds the pin above -0.3 V.
WHY NO EXTERNAL GATE CLAMP: a Schottky on PACK_x_GATE would make the junction documented,
but every small Schottky low enough in VF to hold the pin above -0.3 V leaks more than the
1 uA IG(SRC) minimum when warm (the BAT54 the board already uses: ~10 uA typical at 8 V and
66 C, Nexperia Rev. 5 Figure 2), and the data sheet's own text says leakage past IG(SRC)
holds the gate at its clamp -- which voids the reverse-current figure in the spec's sec.12.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))

# The sheet's FET since Step 9g fix round 1 (ruling R-L67), the round-0 choice it replaced,
# and the Step 9e sheet's.
FET_AFTER, FET_REJECTED, FET_BEFORE = "SiRA01DP", "SiR167DP", "Si4435DDY"
IDM_MARGIN = 1.5
VIN_ABS_MIN = -14.0
FUSE_I2T_MELT = 9.4            # A2s, 0297003 typical
FUSE_RATING = 3.0
IFSM_SCHOTTKY = 190.0          # A, MBRS540T3G, 60 Hz half-sine (MBRS540T3/D Rev. 13)

# {reference: (Value as on the sheet, the nets it sits on)} -- tests/test_power_path.py
# checks each against the netlist, so the bench cannot drift from the sheet unnoticed.
SHEET = {
    "Q1": ("SIRA01DP-T1-GE3", {"VCELL", "PWR_GATE", "VBAT"}),
    "Q2": ("SIRA01DP-T1-GE3", {"VCELL", "PACK_A_FET_G", "PACK_A"}),
    "Q5": ("SIRA01DP-T1-GE3", {"VCELL", "PACK_B_FET_G", "PACK_B"}),
    "R14": ("100k", {"PWR_SW", "PWR_GATE"}),
    "R119": ("10k", {"VCELL", "VCELL_SW"}),        # SW1's OFF throw (PANEL_CASES)
    "R120": ("100k", {"VCELL", "PWR_SW"}),         # a cut lead reads OFF (PANEL_CASES)
    "R15": ("1k", {"PACK_A_GATE", "PACK_A_FET_G"}),
    "R16": ("1k", {"PACK_B_GATE", "PACK_B_FET_G"}),
    "C29": ("100nF 50V X7R", {"PWR_GATE", "VCELL"}),
    "C30": ("10nF 50V X7R", {"PWR_GATE", "VBAT"}),
    "D2": ("MBRS540T3G", {"PACK_A", "GND"}),
    "D3": ("MBRS540T3G", {"PACK_B", "GND"}),
    "F2": ("0297003.WXNV (MINI 297, 3A)", {"PACK_A_IN", "PACK_A"}),
    "F3": ("0297003.WXNV (MINI 297, 3A)", {"PACK_B_IN", "PACK_B"}),
}


def _si(value):
    """'100k' -> 100000.0, '100nF 50V X7R' -> 1e-07: the sheet's Value spelling."""
    m = re.match(r"([\d.]+)\s*([pnumkM]?)", value)
    mult = {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}
    return float(m.group(1)) * mult[m.group(2)]


SOFT_START = dict(R=_si(SHEET["R14"][0]), Cgs=_si(SHEET["C29"][0]), Cgd=_si(SHEET["C30"][0]))

# LTC4412HV corners (see ltc4412hv_behavioural.lib): gate sink, reverse pull-up, clamp.
CORNERS = {
    "typ": dict(ISNK="30u", IOFF="0.44m", VCL="7"),
    "slow": dict(ISNK="19.5u", IOFF="0.26m", VCL="6.3"),
    "fast": dict(ISNK="85u", IOFF="1.0m", VCL="7.7"),
}

MBRS540 = ".model MBRS540 D(IS=5.0u N=1.18 RS=16m CJO=600p BV=40 IBV=0.3m)"


def step(t0, v0, v1, tr=50e-9):
    return f"PWL(0 {v0} {t0} {v0} {t0 + tr} {v1})"


# The FETs the bench can place (every power-path FET of a run is the same part). Each is the
# maker's PSpice model adapted by syntax only; `zth` names the maker's junction-temperature RC
# networks where the maker ships them. `proxy` marks a model that is NOT the maker's.
FETS = {
    "SiR167DP": dict(lib="vishay_sir167dp.lib", zth="vishay_sir167dp_zth.lib", idm=120.0,
                     vgs=(-25.0, 25.0), ciss=4380e-12),
    "SiRA01DP": dict(lib="vishay_sira01dp.lib", zth="vishay_sira01dp_zth.lib", idm=150.0,
                     vgs=(-20.0, 16.0), ciss=3490e-12),
    "Si4435DDY": dict(lib="vishay_si4435ddy.lib", zth=None, idm=50.0, vgs=(-20.0, 20.0),
                      ciss=1350e-12),
    # NOT the maker's: Vishay publishes no SiR1309DP model; see the file's header. Its Tj uses
    # the SiR167DP's networks, which is optimistic (the SiR1309DP's die is smaller).
    "SiR1309DP_PROXY": dict(lib="proxy_sir1309dp.lib", sub="SiR1309DP_PROXY", zth="vishay_sir167dp_zth.lib",
                            zth_sub="SiR167DP_ZTH", idm=150.0, vgs=(-25.0, 25.0),
                            ciss=3250e-12, proxy=True),
}

# The ideal-diode controller: one entry per model the bench can place (ruling R-L67 (5)).
#   include  the statement that loads the model ({here} is this directory);
#   line     the instance per pack, {x} the pack, {vin} its VIN node, {gate} its GATE pin node
#            and {params} the corner and threshold parameters; or
#   shared   instance lines written once (a dual controller), with {gate_a}/{gate_b};
#   sims     the simulators that can run it: ADI's models are encrypted and run only in
#            LTspice (run() picks LTspice for them, LTSPICE below);
#   corners  whether `corner` reaches the model. ADI's models have no corner knobs: they are
#            one typical part, so a run of one is a typ-corner run whatever `corner` says;
#   vmin     the data sheet's minimum operating supply (VIN and/or SENSE, or V1/V2/VS);
#   pin_current  (ngspice) the vector of the GATE junction's current, where the model has one.
CONTROLLERS = {
    "ltc4412hv_behavioural": dict(
        include=".include {here}/ltc4412hv_behavioural.lib",
        line="XU{x} {vin} 0 0 STAT_{x} {gate} VCELL LTC4412B PARAMS: {params}",
        params=lambda corner, gcl, thr: " ".join(
            [f"ISNK={CORNERS[corner]['ISNK']}", f"IOFF={CORNERS[corner]['IOFF']}",
             f"VCL={CORNERS[corner]['VCL']}", f"GCL={gcl}"]
            + [f"{k}={v}" for k, v in thr.items()]),
        pin_current="i(v.xu{x}.vgclm)", sims=("ngspice", "ltspice"), corners=True, vmin=2.5),
    # ADI's own model, LTC4412.sub as shipped with LTspice (encrypted). LTspice's LTC4412HV
    # symbol names the same file (its SpiceModel is LTC4412.sub): there is no separate HV
    # model. Pins (LTC4412HV.asy SpiceOrder): Vin GND CTL STAT Gate Sense.
    "ltc4412_adi": dict(
        include=".lib LTC4412.sub",
        line="XU{x} {vin} 0 0 STAT_{x} {gate} VCELL LTC4412\nRSTAT{x} STAT_{x} 0 100Meg",
        sims=("ltspice",), corners=False, vmin=2.5),
    # ADI's LTC4414.sub (encrypted). Pins (LTC4414.asy): Vin CTL GND STAT Sense Gate.
    # 4414fc p.2: operating range 3 V to 36 V on VIN and/or SENSE.
    "ltc4414_adi": dict(
        include=".lib LTC4414.sub",
        line="XU{x} {vin} 0 0 STAT_{x} VCELL {gate} LTC4414\nRSTAT{x} STAT_{x} 0 100Meg",
        sims=("ltspice",), corners=False, vmin=3.0),
    # ADI's LTC4416.sub (encrypted): ONE dual part for both packs. Pins (LTC4416.asy):
    # H1 E1 GND E2 H2 G2 V2 VS V1 G1. Pack A on channel 1 (V1, G1), pack B on channel 2.
    # Load sharing is E1 high, E2 low (4416fa p.7, Table 1): E2 to GND; E1 from VCELL through
    # 100k, which the part's own sink holds near 1.5 V (4416fa p.5, E1's pin description).
    # 4416fa p.2: operating range 3.6 V to 36 V on V1, V2 and/or VS.
    "ltc4416_adi": dict(
        include=".lib LTC4416.sub",
        shared=("XU45 H1 E1 0 0 H2 {gate_b} PACK_B VCELL PACK_A {gate_a} LTC4416\n"
                "RE1 VCELL E1 100k\nRH1 H1 0 100Meg\nRH2 H2 0 100Meg"),
        sims=("ltspice",), corners=False, vmin=3.6),
    # The same part with the packs the other way round (pack B on channel 1), so a plate
    # short is run on each channel: E1 and E2 are not symmetric.
    "ltc4416_adi_swap": dict(
        include=".lib LTC4416.sub",
        shared=("XU45 H1 E1 0 0 H2 {gate_a} PACK_A VCELL PACK_B {gate_b} LTC4416\n"
                "RE1 VCELL E1 100k\nRH1 H1 0 100Meg\nRH2 H2 0 100Meg"),
        sims=("ltspice",), corners=False, vmin=3.6),
}
# The sheet's controller (U4, U5) since Step 9m, ruling R-L75: the default of netlist() and
# run(). tests/test_power_path.py checks it against the netlist's U4/U5.
CONTROLLER = "ltc4414_adi"
SHEET_CONTROLLER_PART = "LTC4414"       # the symbol (wl-juicer:LTC4414) U4/U5 carry
# The controller the Step 9g bench ran and keeps (see the module docstring): the behavioural
# LTC4412HV, the sheet's controller from Step 9e to Step 9m.
STEP9G_CONTROLLER = "ltc4412hv_behavioural"
IDM = {k: v["idm"] for k, v in FETS.items()}
GATE_R = _si(SHEET["R15"][0])     # each controller's GATE pin -> its FET's gate (R15, R16)

TAMB = 66.0      # deg C: the box's interior limit (spec Sec.5, Sec.14), every Tj starts here


def netlist(name, fet=FET_AFTER, soft_start=True, schottky=True, corner="typ", gcl=1,
            A=None, B=None, sw_on="DC 1", sw_off="DC 0", imot="DC 0.70", ilog=0.1,
            cbulk=88e-6, t0=0.0, tstop=1e-3, tstep=20e-9, tmax=50e-9, thr=None, extra="",
            rg=None, controller=None, thermal=True, tamb=TAMB, dump=None, abstol=1e-9, rshunt=None,
            sim=None, cgx=0.0, panel=False):
    """One bench. A, B: dict(V, R, L, seat, short, thr) per pack (seat/short: PWL 0..1).
    rg: the series resistor from each controller's GATE pin to its FET's gate (None: the
    sheet's value; 0: none, as before Step 9g fix round 1). controller: a CONTROLLERS key.
    thermal: add each FET's junction-temperature networks (where the maker ships them).
    dump: a path; if given, the plate-short waveforms are written there (wrdata; ngspice).
    sim: "ngspice" (a .control block) or "ltspice" (.meas statements, _ltspice_tail()); None:
    the first simulator the controller's model runs in (ngspice for the behavioural LTC4412HV,
    LTspice for ADI's models).
    cgx: extra capacitance from each ideal-diode FET's gate to VCELL (F), which slows a typical
    controller model's turn-off to its data sheet's maximum (SLOW_EQUIVALENT); 0: none.
    panel: SW1 on its panel leads (Task 12 fix round 1): the OFF throw through R119, R120 as the
    pull-up. False keeps every earlier case's netlist as it was run."""
    ctl = CONTROLLERS[controller or CONTROLLER]
    sim = sim or ctl["sims"][0]
    if sim not in ctl["sims"]:
        raise ValueError(f"{controller} runs only in {ctl['sims']}")
    f = FETS[fet]
    if rg is None:
        rg = GATE_R
    thermal = thermal and f["zth"] is not None
    L = [f"* {name}",
         f".include {HERE}/{f['lib']}",
         ctl["include"].format(here=HERE),
         MBRS540]
    if thermal:
        L.append(f".include {HERE}/{f['zth']}")
    for x, pk in (("A", A), ("B", B)):
        L += [f"VP{x} cell{x} 0 {pk['V']}",
              f"RP{x} cell{x} r{x} {pk.get('R', 0.1)}",
              f"VSEAT{x} seat{x} 0 {pk.get('seat', 'DC 1')}",
              f"BPL{x} r{x} ext{x} I = V(r{x},ext{x})*(1e-9+1e3*max(0,min(1,V(seat{x}))))",
              f"LW{x} ext{x} lw{x} {pk.get('L', 0.5e-6)}",
              f"RW{x} lw{x} in{x} 10m",
              f"RLD{x} ext{x} lw{x} {pk.get('rdamp', 1e6)}",
              f"RX{x} ext{x} 0 1Meg"]
        if pk.get("short"):
            L += [f"VSH{x} sh{x} 0 {pk['short']}",
                  f"BSH{x} ext{x} 0 I = V(ext{x})*(1e-9+1e3*max(0,min(1,V(sh{x}))))"]
        L += [f"CFT{x} in{x} ft{x} 10n", f"LFT{x} ft{x} 0 1n",
              f"RJ{x} in{x} jf{x} 5m", f"VMF{x} jf{x} fu{x} 0",
              f"RF{x} fu{x} fl{x} 33.75m", f"LF{x} fl{x} PACK_{x} 5n",
              f"CVIN{x} PACK_{x} cv{x} 100n", f"RCVIN{x} cv{x} 0 10m",
              f"RSN{x} PACK_{x} 0 40k",
              f"VMD{x} PACK_{x} d{x} 0",
              f"XQ{x} d{x} GATE_{x} VCELL {f.get('sub', fet)}"]
        if schottky:
            L.append(f"DSK{x} 0 PACK_{x} MBRS540")
        # the controller's GATE pin is GPIN_x; the FET's gate is GATE_x
        L.append(f"RGS{x} GPIN_{x} GATE_{x} {rg if rg else 1e-3}")
        if cgx:
            L.append(f"CGX{x} GATE_{x} VCELL {cgx}")
        if "line" in ctl:
            params = ctl["params"](corner, gcl, (thr or {}).get(x, {})) if ctl.get("params") else ""
            L.append(ctl["line"].format(x=x, vin=f"PACK_{x}", gate=f"GPIN_{x}", params=params))
    if "shared" in ctl:
        L.append(ctl["shared"].format(gate_a="GPIN_A", gate_b="GPIN_B"))
    L += ["CCELL VCELL cc 200n", "RCCELL cc 0 5m",
          f"VON on 0 {sw_on}", f"VOFF off 0 {sw_off}",
          "BON PWR_SW 0 I = V(PWR_SW)*(1e-9+50*max(0,min(1,V(on))))",
          "BOFF PWR_SW VCELL I = V(PWR_SW,VCELL)*(1e-9+50*max(0,min(1,V(off))))",
          "RPSW PWR_SW 0 100Meg"]
    if panel:
        L[-2] = "BOFF PWR_SW VCSW I = V(PWR_SW,VCSW)*(1e-9+50*max(0,min(1,V(off))))"
        L += [f"RVCSW VCELL VCSW {_si(SHEET['R119'][0])}", f"RPUP VCELL PWR_SW {_si(SHEET['R120'][0])}"]
    if soft_start:
        s = SOFT_START
        L += [f"RSS PWR_SW PWR_GATE {s['R']}", f"CSGS PWR_GATE VCELL {s['Cgs']}",
              f"CSGD PWR_GATE VBAT {s['Cgd']}"]
    else:
        L.append("RSS PWR_SW PWR_GATE 1m")
    L += ["VMQ1 VCELL q1s 0", f"XQ1 VBAT PWR_GATE q1s {f.get('sub', fet)}",
          f"CB VBAT b1 {cbulk}", "RB b1 b2 1.5m", "LB b2 0 0.5n", "CHF VBAT 0 0.6u",
          "RVB VBAT 0 40k",
          f"VIM im 0 {imot}",
          "BMOT VBAT 0 I = V(im)*0.5*(1+tanh((V(VBAT)-3)/0.3))",
          f"BLOG VBAT 0 I = {ilog}*0.5*(1+tanh((V(VBAT)-3)/0.3))"]
    if thermal:
        # Each FET's dissipation, as a voltage, drives the maker's four junction networks.
        for q, dn, sn, im in (("Q1", "VBAT", "VCELL", "VMQ1"), ("A", "PACK_A", "VCELL", "VMDA"),
                              ("B", "PACK_B", "VCELL", "VMDB")):
            L += [f"BPW{q} pw{q} 0 V = abs((V({sn})-V({dn}))*i({im}))",
                  f"XZ{q} pw{q} tja{q} tjaf{q} tjc{q} tjcf{q} {f.get('zth_sub', fet + '_ZTH')} "
                  f"TAMB={tamb}"]
    if sim == "ltspice":
        return "\n".join(L + _ltspice_tail(t0, tstop, tstep, tmax, schottky, thermal, extra,
                                           abstol))
    pin = ctl["pin_current"]
    L += [f".options reltol=1e-4 abstol={abstol} vntol=1e-5 method=gear itl4=200"
          + (f" rshunt={rshunt}" if rshunt else ""),
          f".tran {tstep} {tstop} 0 {tmax}",
          ".control",
          "save all @dska[id] @dskb[id]" if schottky else "save all", "run",
          "let iq1 = i(VMQ1)", "let ia = i(VMFA)", "let ib = i(VMFB)",
          "let vgsq1 = v(PWR_GATE)-v(VCELL)", "let vgsa = v(GATE_A)-v(VCELL)",
          "let vgsb = v(GATE_B)-v(VCELL)", "let vdsb = v(PACK_B)-v(VCELL)",
          "let pq1 = abs((v(VCELL)-v(VBAT))*iq1)", "let pq5 = abs((v(PACK_B)-v(VCELL))*i(VMDB))",
          "let pq2 = abs((v(PACK_A)-v(VCELL))*i(VMDA))",
          "let ia2 = ia*ia", "let ib2 = ib*ib",
          f"let igcla = {pin.format(x='a')}", f"let igclb = {pin.format(x='b')}"]
    meas = [(k, f"{op} {v}") for k, op, v in _measures()] + [
        ("IGCL_MAX", "max igclb"), ("PQ1_MAX", "max pq1"), ("EQ1", "integ pq1"),
        ("PQ5_MAX", "max pq5"), ("EQ5", "integ pq5"), ("PQ2_MAX", "max pq2")]
    if schottky:
        meas += [("ISKB_MAX", "max @dskb[id]"), ("QSKB", "integ @dskb[id]")]
    if thermal:
        for q in ("Q1", "A", "B"):
            L.append(f"let tj{q.lower()} = max(max(v(tja{q}), v(tjaf{q})), "
                     f"max(v(tjc{q}), v(tjcf{q})))")
            meas.append((f"TJ_{q}_MAX", f"max tj{q.lower()}"))
    L += [f"meas tran {k} {v} from={t0} to={tstop}" for k, v in meas]
    L += [f"meas tran IA_END find ia at={tstop * 0.99}",
          f"meas tran IB_END find ib at={tstop * 0.99}",
          f"meas tran PQ2_END find pq2 at={tstop * 0.99}",
          f"meas tran PQ5_END find pq5 at={tstop * 0.99}",
          f"meas tran VCELL_END find v(VCELL) at={tstop * 0.99}"]
    if dump:
        L.append(f"wrdata {dump} ib vdsb vgsb pq5 v(VCELL) igclb")
    L += [extra, ".endc", ".end"]
    return "\n".join(L)


# ----------------------------------------------------------------- LTspice (round 2)
# LTspice 26 for macOS is the Windows program in a CrossOver (wine) bottle: run it directly,
# in batch mode (-b), from the bottle's wine. The macOS launcher does not take -b. Batch mode
# writes NAME.log beside the netlist; .meas results are read from it. It ran once the owner
# had answered LTspice's first-run usage-data dialog (2026-12-07; LTspice.ini then holds
# CaptureAnalytics=false); before that every batch run exited 0 with no .log (Step 9g report).
LTSPICE = dict(root="/Applications/LTspice.app/Contents/SharedSupport/ltspice",
               bottles=os.path.expanduser("~/Library/Application Support/LTspice/Bottles"),
               managed=os.path.expanduser("~/Library/Application Support/LTspice/BuiltinBottles"),
               bottle="ltspice", exe=r"C:\Program Files\ADI\LTspice\LTspice.exe")


def ltspice_available():
    exe = os.path.join(LTSPICE["bottles"], LTSPICE["bottle"], "drive_c", "Program Files", "ADI",
                       "LTspice", "LTspice.exe")
    return os.path.exists(os.path.join(LTSPICE["root"], "bin", "wine")) and os.path.exists(exe)


# The ngspice vectors of the .control block, as LTspice expressions.
_LT_VEC = {
    "iq1": "I(VMQ1)", "ia": "I(VMFA)", "ib": "I(VMFB)",
    "vgsq1": "(V(PWR_GATE)-V(VCELL))", "vgsa": "(V(GATE_A)-V(VCELL))",
    "vgsb": "(V(GATE_B)-V(VCELL))", "vdsb": "(V(PACK_B)-V(VCELL))",
    "pq1": "abs((V(VCELL)-V(VBAT))*I(VMQ1))", "pq5": "abs((V(PACK_B)-V(VCELL))*I(VMDB))",
    "pq2": "abs((V(PACK_A)-V(VCELL))*I(VMDA))",
    "ia2": "(I(VMFA)*I(VMFA))", "ib2": "(I(VMFB)*I(VMFB))",
    "@dskb[id]": "I(DSKB)",
}
for _q in ("Q1", "A", "B"):
    _LT_VEC[f"tj{_q.lower()}"] = (f"max(max(V(tja{_q}),V(tjaf{_q})),"
                                  f"max(V(tjc{_q}),V(tjcf{_q})))")


def _measures():
    """(name, op, vector) of every measure both simulators take, in the .control block's
    vector names (_LT_VEC maps them for LTspice)."""
    m = [("IQ1_MAX", "max", "iq1"), ("IQ1_MIN", "min", "iq1"), ("IA_MAX", "max", "ia"),
         ("IA_MIN", "min", "ia"), ("IB_MAX", "max", "ib"), ("IB_MIN", "min", "ib"),
         ("I2T_A", "integ", "ia2"), ("I2T_B", "integ", "ib2"),
         ("VGSQ1_MIN", "min", "vgsq1"), ("VGSQ1_MAX", "max", "vgsq1"),
         ("VGSA_MIN", "min", "vgsa"), ("VGSA_MAX", "max", "vgsa"),
         ("VGSB_MIN", "min", "vgsb"), ("VGSB_MAX", "max", "vgsb"),
         ("VCELL_MIN", "min", "v(VCELL)"), ("VBAT_MIN", "min", "v(VBAT)"),
         ("VBAT_MAX", "max", "v(VBAT)"), ("PACKA_MIN", "min", "v(PACK_A)"),
         ("PACKB_MIN", "min", "v(PACK_B)"), ("PACKB_MAX", "max", "v(PACK_B)"),
         ("GATEB_MIN", "min", "v(GPIN_B)"), ("GATEA_MIN", "min", "v(GPIN_A)")]
    return m


def _ltspice_tail(t0, tstop, tstep, tmax, schottky, thermal, extra, abstol):
    """The LTspice end of a bench: options, .tran, .save and the same measures as the ngspice
    .control block, as .meas statements. IGCL_MAX (the behavioural model's own junction
    current) has no counterpart in a model whose insides cannot be seen: IPIN_NEG_MAX is
    the current the GATE pin sources while it is below GND, read in the series resistor."""
    vec = lambda v: _LT_VEC.get(v, v.replace("v(", "V("))
    meas = _measures() + [
        ("PQ1_MAX", "max", "pq1"), ("EQ1", "integ", "pq1"), ("PQ5_MAX", "max", "pq5"),
        ("EQ5", "integ", "pq5"), ("PQ2_MAX", "max", "pq2")]
    if schottky:
        meas += [("ISKB_MAX", "max", "@dskb[id]"), ("QSKB", "integ", "@dskb[id]")]
    if thermal:
        meas += [(f"TJ_{q}_MAX", "max", f"tj{q.lower()}") for q in ("Q1", "A", "B")]
    save = ["V(VCELL)", "V(VBAT)", "V(PACK_A)", "V(PACK_B)", "V(PWR_GATE)", "V(GATE_A)",
            "V(GATE_B)", "V(GPIN_A)", "V(GPIN_B)", "I(VMQ1)", "I(VMFA)", "I(VMFB)", "I(VMDA)",
            "I(VMDB)", "I(RGSA)", "I(RGSB)"]
    if schottky:
        save += ["I(DSKA)", "I(DSKB)"]
    if thermal:
        save += [f"V({n}{q})" for q in ("Q1", "A", "B") for n in ("tja", "tjaf", "tjc", "tjcf")]
    out = [f".options reltol=1e-4 abstol={abstol} vntol=1e-5 method=gear plotwinsize=0",
           f".tran {tstep} {tstop} 0 {tmax}", ".save " + " ".join(save)]
    out += [f".meas tran {k} {op} {vec(v)} from={t0} to={tstop}" for k, op, v in meas]
    out += [f".meas tran IPIN_NEG_MAX max I(RGSB)*(V(GPIN_B)<0) from={t0} to={tstop}"]
    for k, v in (("IA_END", "ia"), ("IB_END", "ib"), ("PQ2_END", "pq2"), ("PQ5_END", "pq5"),
                 ("VCELL_END", "v(VCELL)")):
        out.append(f".meas tran {k} find {vec(v)} at={tstop * 0.99}")
    for ln in (extra or "").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        ln = re.sub(r"\b(ia|ib|iq1)\b", lambda m: _LT_VEC[m.group(1)], ln)
        ln = ln.replace("v(", "V(")
        if " when " in ln:
            ln = ln.replace("from=", "td=")
        out.append("." + ln)
    return out + [".end"]


def _parse_ltspice_log(text):
    """{NAME: value} from an LTspice log's .meas lines. A WHEN measure prints 'name: expr=val
    AT t' (its value is t); FIND prints 'name: expr=val at t'; MAX/MIN/INTEG/AVG print
    'name: OP(expr)=val FROM a TO b'. A failed one prints 'Measurement "name" FAIL'ed'."""
    res = {}
    for line in text.splitlines():
        m = re.match(r"^(\w+):\s(.*)$", line.strip())
        if not m:
            continue
        name, rest = m.group(1).upper(), m.group(2)
        w = re.search(r"\sAT\s+([-\d.eE+]+)\s*$", rest)
        v = re.search(r"=\s*([-\d.eE+]+)\s*(?:FROM\b|at\b|$)", rest)
        if w:
            res[name] = float(w.group(1))
        elif v:
            res[name] = float(v.group(1))
    return res


def _read_log(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or (len(raw) > 1 and raw[1:2] == b"\x00"):
        return raw.decode("utf-16", errors="replace")
    return raw.decode("utf-8", errors="replace")


LT_OPTIONS = ".options plotwinsize=0 abstol=1e-6"


def _raw_last_time(path):
    """The last simulated time in a growing LTspice .raw, or 0.0."""
    import struct
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
            enc = "utf-16-le" if head[1:2] == b"\x00" else "latin-1"
            key = "Binary:\n".encode(enc)
            if key not in head:
                return 0.0
            i = head.index(key)
            nv = int(re.search(r"No\. Variables:\s*(\d+)", head[:i].decode(enc)).group(1))
            rec = 8 + 4 * (nv - 1)
            size = os.path.getsize(path) - i - len(key)
            n = size // rec
            if not n:
                return 0.0
            fh.seek(i + len(key) + (n - 1) * rec)
            return abs(struct.unpack("<d", fh.read(8))[0])
    except (OSError, ValueError, AttributeError):
        return 0.0


def _ltspice(path, timeout, stall=90.0):
    """Run one netlist in LTspice batch mode; (completed, log text). A run whose simulated
    time has not advanced 100 ns in `stall` s of wall clock, or that passes `timeout`, is
    stopped. The .raw is left for the caller (_drop_raw)."""
    import time
    env = dict(os.environ, CX_ROOT=LTSPICE["root"], CX_BOTTLE_PATH=LTSPICE["bottles"],
               CX_MANAGED_BOTTLE_PATH=LTSPICE["managed"])
    log, raw = path[:-4] + ".log", path[:-4] + ".raw"
    for f in (log, raw):
        if os.path.exists(f):
            os.remove(f)
    proc = subprocess.Popen([os.path.join(LTSPICE["root"], "bin", "wine"),
                             f"--bottle={LTSPICE['bottle']}", "--wait-children", LTSPICE["exe"],
                             "-b", "Z:" + path.replace("/", "\\")], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    start = last_move = time.time()
    last_t, stalled = -1.0, False
    while proc.poll() is None:
        time.sleep(2.0)
        now, tsim = time.time(), _raw_last_time(raw)
        if tsim - last_t > 1e-7:      # advanced 100 ns of circuit time since the last move
            last_t, last_move = tsim, now
        if now - start > timeout or now - last_move > stall:
            stalled = True
            # the wine process tree outlives the wrapper: stop LTspice on this netlist by name
            subprocess.run(["pkill", "-f", re.escape(os.path.basename(path))], capture_output=True)
            proc.kill()
            break
    out = proc.communicate()[0] if not stalled else "stopped"
    text = _read_log(log) if os.path.exists(log) else out
    ok = (not stalled) and proc.returncode == 0 and "Total elapsed time" in text
    return ok, text


def _drop_raw(path):
    if not os.environ.get("POWER_PATH_KEEP_RAW"):
        for ext in (".raw", ".op.raw", ".db"):
            if os.path.exists(path[:-4] + ext):
                os.remove(path[:-4] + ext)


def read_raw(path):
    """{vector (lower case): list of floats, 't': times} from an LTspice binary .raw (time
    a double, every other vector a float32; the header UTF-16 or 8-bit). A run stopped by
    the wall clock leaves a valid .raw up to its last whole point."""
    import struct
    b = open(path, "rb").read()
    enc = "utf-16-le" if b[1:2] == b"\x00" else "latin-1"
    key = "Binary:\n".encode(enc)
    i = b.index(key)
    hdr, data = b[:i].decode(enc), b[i + len(key):]
    names, on = [], False
    for ln in hdr.splitlines():
        if ln.startswith("Variables:"):
            on = True
        elif on and ln.strip():
            names.append(ln.split()[1].lower())
    nv = len(names)
    rec = 8 + 4 * (nv - 1)
    n = len(data) // rec
    fmt = "<d%df" % (nv - 1)
    cols = list(zip(*struct.iter_unpack(fmt, data[:n * rec]))) if n else [[] for _ in names]
    out = {nm: list(c) for nm, c in zip(names[1:], cols[1:])}
    out["t"] = [abs(x) for x in cols[0]]
    return out


def _cross(t, x, level, rising, t0, last=False):
    """The first (or last) time after t0 where x crosses `level` (rising or falling)."""
    hit = None
    for k in range(1, len(t)):
        if t[k] < t0:
            continue
        a, b = x[k - 1] - level, x[k] - level
        if (rising and a < 0 <= b) or (not rising and a > 0 >= b):
            tk = t[k - 1] + (t[k] - t[k - 1]) * (a / (a - b) if a != b else 0)
            if not last:
                return tk
            hit = tk
    return hit


def raw_measures(d, t0, tstop, extra=""):
    """The bench's measures (as _measures(), the extras and derive()) from a waveform read by
    read_raw(), over [t0, the last simulated point]. SIM_END is that point; the *_END values
    are at 0.99 tstop if the run reached it, else at SIM_END (END_AT says which)."""
    t = d["t"]
    g = lambda k: d.get(k.lower())
    V = {"iq1": g("I(VMQ1)"), "ia": g("I(VMFA)"), "ib": g("I(VMFB)"),
         "v(VCELL)": g("V(VCELL)"), "v(VBAT)": g("V(VBAT)"), "v(PACK_A)": g("V(PACK_A)"),
         "v(PACK_B)": g("V(PACK_B)"), "v(GPIN_B)": g("V(GPIN_B)"), "v(GPIN_A)": g("V(GPIN_A)")}
    vc, vb = g("V(VCELL)"), g("V(VBAT)")
    V["vgsq1"] = [a - c for a, c in zip(g("V(PWR_GATE)"), vc)]
    V["vgsa"] = [a - c for a, c in zip(g("V(GATE_A)"), vc)]
    V["vgsb"] = [a - c for a, c in zip(g("V(GATE_B)"), vc)]
    V["ia2"] = [x * x for x in V["ia"]]
    V["ib2"] = [x * x for x in V["ib"]]
    V["pq1"] = [abs((c - b) * i) for c, b, i in zip(vc, vb, V["iq1"])]
    V["pq5"] = [abs((pb - c) * i) for pb, c, i in zip(g("V(PACK_B)"), vc, g("I(VMDB)"))]
    V["pq2"] = [abs((pa - c) * i) for pa, c, i in zip(g("V(PACK_A)"), vc, g("I(VMDA)"))]
    if g("I(DSKB)") is not None:
        V["@dskb[id]"] = g("I(DSKB)")
    for q in ("q1", "a", "b"):
        if g(f"V(tja{q})") is not None:
            V[f"tj{q}"] = [max(w) for w in zip(*(g(f"V({n}{q})") for n in ("tja", "tjaf", "tjc", "tjcf")))]
    V["ipin_neg"] = [i if v < 0 else 0.0 for i, v in zip(g("I(RGSB)"), g("V(GPIN_B)"))]
    k0 = next((k for k, x in enumerate(t) if x >= t0), len(t))
    res = {"SIM_END": t[-1] if t else 0.0}
    if k0 >= len(t) - 1:
        return res
    tw = t[k0:]
    meas = _measures() + [("PQ1_MAX", "max", "pq1"), ("EQ1", "integ", "pq1"),
                          ("PQ5_MAX", "max", "pq5"), ("EQ5", "integ", "pq5"),
                          ("PQ2_MAX", "max", "pq2"), ("ISKB_MAX", "max", "@dskb[id]"),
                          ("QSKB", "integ", "@dskb[id]"), ("IPIN_NEG_MAX", "max", "ipin_neg")]
    meas += [(f"TJ_{q.upper()}_MAX", "max", f"tj{q}") for q in ("q1", "a", "b")]
    for name, op, v in meas:
        x = V.get(v)
        if x is None:
            continue
        x = x[k0:]
        if op == "max":
            res[name] = max(x)
        elif op == "min":
            res[name] = min(x)
        else:
            res[name] = sum((tw[k] - tw[k - 1]) * (x[k] + x[k - 1]) / 2 for k in range(1, len(tw)))
    t_end = min(tstop * 0.99, t[-1])
    res["END_AT"] = t_end
    j = next(k for k, x in enumerate(t) if x >= t_end)
    for name, v in (("IA_END", "ia"), ("IB_END", "ib"), ("PQ2_END", "pq2"), ("PQ5_END", "pq5"),
                    ("VCELL_END", "v(VCELL)"), ("VGSB_END", "vgsb")):
        res[name] = V[v][j]
    for name, v, lvl, rising, last in (("TREV1", "ib", -1.0, False, False),
                                       ("TREV2", "ib", -1.0, True, True)):
        c = _cross(t, V[v], lvl, rising, t0, last)
        if c is not None:
            res[name] = c
    m = re.search(r"TRA1 when ia=-([\d.eE+-]+)", extra or "")
    if m:                                            # REVA, as the ngspice extra
        lvl = float(m.group(1))
        for name, rising, last in (("TRA1", False, False), ("TRA2", True, True)):
            c = _cross(t, V["ia"], -lvl, rising, t0, last)
            if c is not None:
                res[name] = c
    m = re.search(r"IA_STEADY avg ia from=(\S+) to=(\S+)", extra or "")
    if m and t[-1] >= float(m.group(2)) * 0.999:     # IA_STEADY, as the ngspice extra
        a, b = float(m.group(1)), float(m.group(2))
        w = [k for k in range(1, len(t)) if a <= t[k] <= b]
        if w:
            res["IA_STEADY"] = sum((t[k] - t[k - 1]) * (V["ia"][k] + V["ia"][k - 1]) / 2
                                   for k in w) / (t[w[-1]] - t[w[0] - 1])
    c = _cross(t, V["v(VBAT)"], 7.5, True, t0)       # T90, as the ngspice extra
    if c is not None:
        res["T90"] = c
    if "TREV1" in res:                               # a plate short: the reverse feed ran
        res.update(turn_off(t, V["ib"], V["vgsb"], res["TREV1"]))
    vcell = V["v(VCELL)"]
    for lvl in (2.5, 3.0, 3.6):
        # time VCELL spends below each controller's documented minimum (2.5 / 3.0 / 3.6 V)
        res["VCELL_BELOW_%d_US" % int(lvl * 10)] = 1e6 * sum(
            tw[k] - tw[k - 1] for k in range(1, len(tw)) if vcell[k0 + k] < lvl)
    return res


OFF_I = 0.1        # A: the shorted pack's FET current counts as off below this,
OFF_VGS = -1.5     # V: its VGS as off above the data sheets' tG(OFF) threshold (4412hvfs,
                   #    4414fc, 4416fa p.3: "VGS > -1.5V"). This is the controllers' test
                   #    point, not the SiRA01DP's: its VGS(th) is -1.0 to -2.2 V (Vishay 75510
                   #    p.2), so OFF_VGS alone does not prove the channel off. OFF_I carries the
                   #    rule (final re-review N-2: the 10 nH LTC4414 hold starts at -1.499 V,
                   #    and counts because the current is already under 0.1 A).
OFF_HOLD = 5e-6    # s: both held together from then to the end of the run


def turn_off(t, ib, vgsb, trev1):
    """The structural rule for "the shorted pack's FET was turned off" (ruling R-L74), for
    runs that stop before pack A takes over (the LTC4414/LTC4416 stall there). From the
    reverse feed's start (TREV1, pack B's current through -1 A), T_OFF is the later of the
    last time |I(pack B)| >= OFF_I and the last time the FET's VGS <= OFF_VGS (the data
    sheets' turn-off threshold): from T_OFF on, the gate is past turn-off AND the current is
    ~0. TURNED_OFF = 1 only if such a time exists and the run went on >= OFF_HOLD past it. A
    run cut before the turn-off, or one whose current or gate comes back (a latch), does not
    count. VCELL_MIN is raw_measures()'s, over the whole window from the event to the run's
    last point."""
    k1 = next((k for k, x in enumerate(t) if x >= trev1), len(t))
    last = max((k for k in range(k1, len(t)) if abs(ib[k]) >= OFF_I or vgsb[k] <= OFF_VGS),
               default=None)
    out = {"TURNED_OFF": 0.0}
    if last is None or last >= len(t) - 1:
        return out
    hold = t[-1] - t[last]
    out.update(T_OFF=t[last], OFF_HOLD_US=hold * 1e6, VGSB_OFF_MIN=min(vgsb[last + 1:]))
    if hold >= OFF_HOLD:
        out["TURNED_OFF"] = 1.0
    return out


def _covered(res, t0, tstop, min_cover):
    """Whether a run that stopped early still answers the case: it reached t0 + min_cover (or
    0.99 tstop), or -- for a plate short -- it ended RECOVERED: the reverse feed over (TREV2),
    pack B's fuse current under 0.5 A, its FET's gate off (VGS above -1 V), and pack A
    carrying the box (0.5-2.5 A in its fuse). A latch fails it (its current does not come
    back), and so does a run that stopped while VCELL's bulk was still carrying the load: its
    VCELL minimum is only the last point, not the event's minimum."""
    end = res.get("SIM_END", 0.0)
    if end >= min(t0 + min_cover, tstop * 0.99):
        return True
    return ("TREV2" in res and end - res["TREV2"] >= 10e-6 and abs(res.get("IB_END", 9)) < 0.5
            and res.get("VGSB_END", -9) > -1.0 and 0.5 < res.get("IA_END", 0.0) < 2.5)


def _run_ltspice(workdir, name, timeout=1800, lt_options=None, min_cover=80e-6,
                 stop_when_off=False, **kw):
    """One case in LTspice, in two runs. LTspice's transient cannot find this bench's
    operating point (its DC solve 'with sources off' fails, with ADI's models and with the
    behavioural one), but a plain .op finds it by source stepping; so the first run is .op
    and writes it with .savebias, and the transient starts from it (.loadbias), at
    LT_OPTIONS (abstol 1 uA; LTspice's other defaults). The .op is not watched for stalls (it
    has no time axis), only timed out at 600 s; with two LTC4414s sharing it never converges.
    THE TIMESTEP COLLAPSE. With ADI's models the transient often stops advancing -- steps of
    ~1e-13 s, sub-mA ringing between the Vishay FETs and VBAT's bulk -- at random within the
    first ~20 ns (a retry at another tmax passes it), and, deterministically, where pack A's
    controller starts turning Q2 on after a plate short: ~101 us after it with the LTC4412,
    15-140 us with the LTC4414/LTC4416 (VCELL falling through ~6 V). No tolerance
    setting tried removed it (Step 9g round 2 report). So the figures come from the .raw
    (raw_measures()), over whatever the run covered: SIM_END says how far it got, COMPLETE
    whether it finished, and the case counts (ABORTED = 0) only if it covered t0 + min_cover,
    or it stopped recovered (_covered()). For the LTC4412 that is the feed, the turn-off and
    pack A's takeover. The LTC4414/LTC4416 stop before the takeover, so _covered() rejects
    most of their runs; they count for the turn-off only, under turn_off()'s TURNED_OFF
    (ruling R-L74), and their VCELL_MIN is then the last point, not the event's. Each retry
    is a fresh run; the attempt that got furthest is kept (stop_when_off ends the ladder once
    an LTC4414/LTC4416 run has shown the turn-off)."""
    workdir = os.path.realpath(workdir)
    path = os.path.join(workdir, name + ".cir")
    bias = os.path.join(workdir, name + ".bias")
    body = netlist(name, **dict(kw, sim="ltspice")).splitlines()
    op = [ln for ln in body if not ln.startswith((".meas", ".tran", ".save", ".options", ".end"))]
    with open(path[:-4] + "_op.cir", "w") as fh:
        fh.write("\n".join(op + [".options plotwinsize=0", ".op",
                                 f".savebias {bias} internal", ".end"]))
    ok, text = _ltspice(path[:-4] + "_op.cir", 600, stall=600)   # an .op has no time axis
    _drop_raw(path[:-4] + "_op.cir")
    res = {}
    if ok and os.path.exists(bias):
        tran = [((lt_options or LT_OPTIONS) if ln.startswith(".options") else ln)
                for ln in body if ln != ".end"]
        t0, tstop = kw.get("t0", 0.0), kw.get("tstop", 1e-3)
        tmax = kw.get("tmax", 50e-9)
        tran_line = f".tran {kw.get('tstep', 20e-9)} {tstop} 0 {tmax}"
        text0 = "\n".join(tran + [f".loadbias {bias}", ".end"])
        if tran_line not in text0:      # the retries below would rerun the same netlist
            raise RuntimeError(f"{name}: no '{tran_line}' in the netlist to vary tmax in")
        best = None
        for k in (1.0, 0.8, 1.2, 0.9):
            # a stall before the window (the ~20 ns one) is retried at another maximum step
            with open(path, "w") as fh:
                fh.write(text0.replace(tran_line, tran_line.rsplit(" ", 1)[0] + f" {tmax * k}"))
            ok, text = _ltspice(path, timeout)
            r = {}
            if os.path.exists(path[:-4] + ".raw"):
                try:
                    r = raw_measures(read_raw(path[:-4] + ".raw"), t0, tstop, kw.get("extra", ""))
                except (ValueError, KeyError, StopIteration):
                    r = {}
                if os.environ.get("POWER_PATH_KEEP_RAW"):
                    os.replace(path[:-4] + ".raw", path[:-4] + f"_try{k}.raw")
            _drop_raw(path)
            r["COMPLETE"] = 1.0 if ok else 0.0
            covered = _covered(r, t0, tstop, min_cover)
            r["ABORTED"] = 0.0 if covered else 1.0
            r["TMAX_SCALE"] = k
            # keep the attempt that got furthest, not merely the last one
            if best is None or r.get("SIM_END", 0.0) > best.get("SIM_END", 0.0) or covered:
                best = r
            if covered or (stop_when_off and r.get("TURNED_OFF")):
                break
        res = best
        if os.environ.get("POWER_PATH_KEEP_RAW"):
            os.replace(path[:-4] + f"_try{res['TMAX_SCALE']}.raw", path[:-4] + ".raw")
    else:
        res["ABORTED"], res["COMPLETE"] = 1.0, 0.0
    return derive(res)


# ADI's three models alone, at their own data sheets' test conditions (each sheet's Notes):
# VIN (V1, V2) held at 12 V, SENSE (VS) stepped 11.8 -> 12.2 V for tG(OFF), the reverse, for
# tG(ON). A model that does not reproduce its own data sheet is not evidence of anything.
#   part: (model, instance, CGATE, tG(ON) VGS, tG(OFF) typ / max, tG(ON) typ / max) -- s
#   LTC4412HV 4412hvfs p.3: 1 nF; tG(OFF) 13 / 22 us (VGS > -1.5 V), tG(ON) 110 / 175 us (< -3 V)
#   LTC4414 4414fc p.3: 17 nF; tG(OFF) max 20 us, tG(ON) max 600 us (< -6 V); no typ in the
#     table (p.4 G07/G08 draw ~300 us and ~8 us at 15 nF)
#   LTC4416 4416fa p.3: 17 nF; tG(OFF) max 30 us, tG(ON) max 60 us (< -6 V), E1 2 V, E2 GND
DATASHEET_TIMING = {
    "LTC4412": ("LTC4412.sub", "XU vin 0 0 stat gate sense LTC4412", "1n", -3.0,
                (13e-6, 22e-6), (110e-6, 175e-6)),
    "LTC4414": ("LTC4414.sub", "XU vin 0 0 stat sense gate LTC4414", "17n", -6.0,
                (None, 20e-6), (None, 600e-6)),
    "LTC4416": ("LTC4416.sub", "XU h1 e1 0 0 h2 g2 vin sense vin gate LTC4416\nVE1 e1 0 2\n"
                "CG2 g2 sense 17n\nRH1 h1 0 100Meg\nRH2 h2 0 100Meg", "17n", -6.0,
                (None, 30e-6), (None, 60e-6)),
}


def _char_netlist(part, mode=None, vs=None, cg_scale=1.0):
    """A data-sheet timing bench (mode "off"/"on") or a below-range probe (vs): the reverse
    turn-off a plate short asks for, with SENSE (VS) held at `vs` while the controller's own
    input (VIN; V2 for the LTC4416, whose V1 is held at 6 V, the healthy pack) falls from
    vs + 0.1 V to 0, the gate loaded with the SiRA01DP's 3.49 nF Ciss. TOFF is the time to
    VGS > -0.5 V; it fails (absent) where the model does not turn the FET off."""
    lib, inst, cg, von = DATASHEET_TIMING[part][:4]
    if vs is None:
        v0, v1 = (11.8, 12.2) if mode == "off" else (12.2, 11.8)
        cond = ("V(gate)-V(sense)=-1.5 rise=1" if mode == "off"
                else f"V(gate)-V(sense)={von} fall=1")
        return "\n".join([f"* {part} tG({mode.upper()})", f".lib {lib}", "VIN vin 0 12",
                          f"VS sense 0 PWL(0 {v0} 2m {v0} 2.0001m {v1})", inst,
                          "RST stat 0 100Meg", f"CG gate sense {_si(cg) * cg_scale}",
                          ".tran 0 4m 0 20n",
                          ".options plotwinsize=0", f".meas tran TG when {cond} td=2m",
                          ".meas tran VGATE0 find V(gate) at=1.99m", ".end"])
    if part == "LTC4416":
        inst = ("XU h1 e1 0 0 h2 gate vin sense v1 g1 LTC4416\nV1 v1 0 6\nRE1 sense e1 100k\n"
                "CG1 g1 sense 3.49n\nRH1 h1 0 100Meg\nRH2 h2 0 100Meg")
    return "\n".join([f"* {part} reverse turn-off, SENSE {vs} V", f".lib {lib}",
                      f"VIN vin 0 PWL(0 {vs + 0.1} 1m {vs + 0.1} 1.0005m 0)", f"VS sense 0 {vs}",
                      inst, "RST stat 0 100Meg", "CG gate sense 3.49n", ".tran 0 1.5m 0 10n",
                      ".options plotwinsize=0",
                      ".meas tran TOFF when V(gate)-V(sense)=-0.5 rise=1 td=1m",
                      ".meas tran VGS_END find V(gate)-V(sense) at=1.49m", ".end"])


PROBE_VS = (1.5, 1.8, 2.0, 2.5, 3.0, 3.5, 4.0, 6.0)
STOPPED = "stopped"


def characterise(jobs=6, workdir=None):
    """{(part, "off"|"on"): tG in s} at each data sheet's conditions, and {(part, vs): TOFF
    in s after the input falls, or None where the run completed and the model never turned
    the FET off}. STOPPED marks a run that did not complete -- not evidence either way."""
    out = {}
    keys = [(p, m, None) for p in DATASHEET_TIMING for m in ("off", "on")]
    keys += [(p, None, v) for p in DATASHEET_TIMING for v in PROBE_VS]
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(jobs) as ex:
        wd = os.path.realpath(workdir or tmp)

        def one(k):
            part, mode, vs = k
            path = os.path.join(wd, f"{part}_{mode or 'vs%.1f' % vs}.cir")
            with open(path, "w") as fh:
                fh.write(_char_netlist(part, mode, vs))
            ok, text = _ltspice(path, 600, stall=300)
            _drop_raw(path)
            if not ok:          # stopped or failed: not the same as "never turned the FET off"
                return STOPPED
            r = _parse_ltspice_log(text)
            if mode:
                return r["TG"] - 2e-3 if "TG" in r else None
            return r["TOFF"] - 1e-3 if "TOFF" in r else None
        for k, fu in [(k, ex.submit(one, k)) for k in keys]:
            out[(k[0], k[1] or k[2])] = fu.result()
    return out


def run(workdir, name, **kw):
    """One case, in the simulator its controller model runs in (ADI's models: LTspice only;
    the behavioural model: ngspice unless sim="ltspice" is given)."""
    ctl = CONTROLLERS[kw.get("controller") or CONTROLLER]
    sim = kw.pop("sim", None) or ctl["sims"][0]
    if sim == "ltspice":
        return _run_ltspice(workdir, name, **kw)
    return _run_ngspice(workdir, name, **kw)


def _run_ngspice(workdir, name, **kw):
    """One case. If ngspice aborts ("timestep too small" in the Vishay models' internal
    temperature source or body diode, at isolated points: e.g. Q1 at 9.7 ns, SiRA01DP, slow
    corner, no GATE junction; or the SiRA01DP's body diode while an absent pack's node
    floats at the start of a hot-plug), the case is run again with abstol 1e-8 A, then with
    1 Tohm from every node to ground (rshunt), then with the maximum step 0.8x and 1.2x;
    where two of these complete, they agree to 3-4 digits. A case passes only through a run
    that completed: ABORTED = 1, a failing check in every case, says none did."""
    tmax = kw.get("tmax", 50e-9)
    for k, at, rsh in ((1.0, 1e-9, None), (1.0, 1e-8, None), (1.0, 1e-9, 1e12),
                       (0.8, 1e-9, None), (1.2, 1e-9, None)):
        path = os.path.join(workdir, name + ".cir")
        with open(path, "w") as fh:
            fh.write(netlist(name, **dict(kw, tmax=tmax * k, abstol=at, rshunt=rsh)))
        proc = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True,
                              timeout=1800)
        if "simulation(s) aborted" not in proc.stdout + proc.stderr:
            break
    out = proc.stdout
    res = {"ABORTED": 0.0 if "simulation(s) aborted" not in proc.stdout + proc.stderr
           else 1.0}
    for line in out.splitlines():
        m = re.match(r"\s*(\w+)\s+=\s+([-\d.eE+]+)(?:\s+at=\s+([-\d.eE+]+))?", line)
        if m:
            res[m.group(1).upper()] = float(m.group(2))
            if m.group(3):
                res[m.group(1).upper() + "_AT"] = float(m.group(3))
    return derive(res)


def derive(res):
    """Measures computed from the raw ones: REV_US, the plate short's reverse feed above
    1 A; REVA_MS, pack A's reverse current above the case's level; TERMINATED, 1 when a
    plate short either recovers (pack B's fuse current back near zero) or latches at a
    current that opens a fuse within Littelfuse's 0.1 s (>= 600 % of 3 A) while staying
    under 30 A -- the argument the docstring makes for the case without the GATE junction."""
    if "TREV1" in res and "TREV2" in res:
        res["REV_US"] = (res["TREV2"] - res["TREV1"]) * 1e6
    if "TRA1" in res and "TRA2" in res:
        res["REVA_MS"] = (res["TRA2"] - res["TRA1"]) * 1e3
    if "IA_END" in res and "IB_END" in res:
        recovered = abs(res["IB_END"]) < 0.5
        latched = 6 * FUSE_RATING <= res["IA_END"] <= 30.0
        res["TERMINATED"] = 1.0 if recovered or latched else 0.0
    return res


# --------------------------------------------------------------------------- the cases
HOLD, DOSE = "DC 0.70", "DC 1.36"
T_EV = 0.3e-3                    # every event's instant in the short benches
SEATED = dict(V=8.4, R=0.1, L=0.5e-6, seat="DC 1")
ABSENT = dict(V=8.45, R=0.1, L=0.5e-6, seat="DC 0")
BEFORE = dict(fet=FET_BEFORE, soft_start=False, schottky=False, rg=0)
REJECTED = dict(fet=FET_REJECTED)

# Q1's switch-off: the time from SW1 leaving ON to Q1's current below 10 % of the load.
TOFF = ("meas tran TOFF when iq1={i10} fall=1 from={t0}")
# VBAT reaching 90 % of the pack after switch-on.
T90 = "meas tran T90 when v(VBAT)=7.5 rise=1 from={t0}"
# The plate short's reverse feed: from the first crossing of -1 A to the last.
REV = ("meas tran TREV1 when ib=-1 fall=1 from={t0}\n"
       "meas tran TREV2 when ib=-1 rise=last from={t0}")
# The reverse current into pack A (high-into-low hot-plug, dose-end transient).
REVA = ("meas tran TRA1 when ia=-{lvl} fall=1 from={t0}\n"
        "meas tran TRA2 when ia=-{lvl} rise=last from={t0}")


def _sw_on(t0):
    # break-before-make: OFF opens at t0, ON closes 10 us later
    return dict(sw_off=step(t0, 1, 0, 1e-6), sw_on=step(t0 + 10e-6, 0, 1, 1e-6))


def _sw_off(t0):
    return dict(sw_on=step(t0, 1, 0, 1e-6), sw_off=step(t0 + 10e-6, 0, 1, 1e-6))


def _switch_on(before=False):
    t0 = 2e-3
    kw = dict(BEFORE) if before else {}
    return dict(kw, A=SEATED, B=SEATED, imot="DC 0.70", t0=t0, tstop=(4e-3 if before else 30e-3),
                tstep=1e-6, tmax=(20e-9 if before else 2e-6), extra=T90.format(t0=t0),
                **_sw_on(t0))


def _hot_plug(before=False):
    t0 = 1e-3
    kw = dict(BEFORE) if before else {}
    return dict(kw, A=dict(V=8.45, R=0.1, L=0.2e-6, seat=step(t0, 0, 1, 1e-6)), B=ABSENT,
                imot=HOLD, t0=t0, tstop=(3e-3 if before else 30e-3), tstep=1e-6,
                tmax=(20e-9 if before else 2e-6), extra=T90.format(t0=t0))


def _switch_off(imot, iload):
    t0 = 2e-3
    return dict(A=SEATED, B=SEATED, imot=imot, t0=t0, tstop=40e-3, tstep=1e-6, tmax=2e-6,
                extra=TOFF.format(i10=0.1 * iload, t0=t0), **_sw_off(t0))


def _plate_short(case, Lw, corner, gcl=1, before=False):
    va, vb = {"Bsup": (6.0, 8.45), "share": (7.4, 7.4)}[case]
    kw = dict(BEFORE) if before else {}
    return dict(kw, corner=corner, gcl=gcl, A=dict(V=va, R=0.1, L=0.5e-6, seat="DC 1"),
                B=dict(V=vb, R=0.1, L=Lw, seat="DC 1", short=step(T_EV, 0, 1)),
                imot=DOSE, t0=T_EV, tstop=0.8e-3, tmax=5e-9, extra=REV.format(t0=T_EV))


def _high_into_low(corner):
    return dict(corner=corner, A=dict(V=6.0, R=0.1, L=0.5e-6, seat="DC 1"),
                B=dict(V=8.45, R=0.03, L=0.2e-6, seat=step(0.2e-3, 0, 1)), imot=DOSE,
                t0=0.2e-3, tstop=1.2e-3, tmax=10e-9, extra=REVA.format(lvl=0.1, t0=0.2e-3))


def _hot_removal(corner):
    return dict(corner=corner, A=dict(V=8.45, R=0.1, L=0.5e-6, seat=step(T_EV, 1, 0, 1e-6),
                                      rdamp=5),
                B=dict(V=6.9, R=0.1, L=0.5e-6, seat="DC 1"), imot=DOSE, t0=T_EV, tstop=1.5e-3,
                tmax=20e-9)


def _seat_sw_off():
    """Review 1, M-8: a pack seated while SW1 is OFF (PWR_SW tied to VCELL). Q1 must stay
    off: VCELL's step reaches Q1's gate through C29 and its drain through C30 only."""
    t0 = 0.3e-3
    return dict(A=dict(V=8.45, R=0.1, L=0.2e-6, seat=step(t0, 0, 1, 1e-6)), B=ABSENT,
                imot=HOLD, sw_on="DC 0", sw_off="DC 1", t0=t0, tstop=3e-3, tstep=1e-6,
                tmax=20e-9)


def _dose_end(fet, dv):
    """The two-pack share through a dose and back to hold, at the threshold corner that
    turns pack A off slowest (VFR 10 mV, VRTO 32 mV, IG(SRC) 1 uA; pack B the opposite).
    Pack B sits `dv` above pack A. The reverse transient into A exists only in a band of dv
    (about 0.17-0.28 V here, with the fuses' and contacts' resistance included): below it A
    still conducts at hold, above it A is off through the dose. dv = 0.20 V gives the
    longest transient, 0.26 V the highest (the docstring's figures, swept 0.16-0.31 V)."""
    thr = {"A": dict(VFR="10m", VRTO="32m", ISRC="1u"), "B": dict(VFR="32m", VRTO="10m",
                                                                   ISRC="5u")}
    return dict(fet=fet, A=dict(V=7.40, R=0.134, L=0.5e-6, seat="DC 1"),
                B=dict(V=7.40 + dv, R=0.134, L=0.5e-6, seat="DC 1"), thr=thr,
                imot="PWL(0 0.70 5m 0.70 5.001m 1.36 15m 1.36 15.001m 0.70)", t0=15e-3,
                tstop=40e-3, tstep=1e-6, tmax=2e-6,
                extra=REVA.format(lvl=0.01, t0=15e-3) + "\nmeas tran IA_STEADY avg ia from=38e-3 to=40e-3")


# Each FET's own VGS rating (SiRA01DP: +16 / -20 V, Vishay 75510).
VGS = [(k, *FETS[FET_AFTER]["vgs"]) for k in ("VGSQ1_MIN", "VGSQ1_MAX", "VGSA_MIN", "VGSA_MAX",
                                              "VGSB_MIN", "VGSB_MAX")]
NO_FUSE = [("I2T_A", 0, FUSE_I2T_MELT / 10), ("I2T_B", 0, FUSE_I2T_MELT / 10)]
# Junction temperature from the maker's RC networks, every FET starting at TAMB (66 C): held
# to 125 C, 25 K inside the 150 C maximum. It is the plate short's operative limit (I-3):
# the data sheets' SOA lines hold only for |VGS| >= 4.5 V, and Q5 conducts it at ~-3.5 V.
TJ = [(k, TAMB - 1, 125.0) for k in ("TJ_Q1_MAX", "TJ_A_MAX", "TJ_B_MAX")]
PEAK = IDM[FET_AFTER] / IDM_MARGIN

CASES = [
    ("on_hold", _switch_on(), [("IQ1_MAX", 0, 3.0), ("T90", 2e-3, 15e-3)] + VGS + NO_FUSE),
    ("hotplug_sw_on", _hot_plug(), [("IQ1_MAX", 0, 3.0)] + VGS + NO_FUSE),
    ("seat_sw_off", _seat_sw_off(), [("IQ1_MAX", -0.1, 0.1), ("VBAT_MAX", -0.1, 0.1)] + VGS
     + NO_FUSE),
    ("off_hold", _switch_off(HOLD, 0.80), [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10),
                                           ("EQ1", 0, 30e-3)] + VGS),
    ("off_dose", _switch_off(DOSE, 1.46), [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10),
                                           ("EQ1", 0, 30e-3)] + VGS),
]
# Task 12 fix round 1: SW1 is on the panel, its OFF throw behind R119 (10k) with R120 (100k) as
# the pull-up. Switch-on, switch-off and a pack seated while OFF keep the same limits, and a
# power lead cut while the box runs (off_lead_cut: the ON contact opens and no throw ever
# closes) turns it off through R120 alone, twice as slowly.
PANEL_CASES = [
    ("panel_on_hold", dict(_switch_on(), panel=True),
     [("IQ1_MAX", 0, 3.0), ("T90", 2e-3, 15e-3)] + VGS + NO_FUSE),
    ("panel_seat_sw_off", dict(_seat_sw_off(), panel=True),
     [("IQ1_MAX", -0.1, 0.1), ("VBAT_MAX", -0.1, 0.1)] + VGS + NO_FUSE),
    ("panel_off_hold", dict(_switch_off(HOLD, 0.80), panel=True),
     [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10), ("EQ1", 0, 30e-3)] + VGS),
    ("panel_off_dose", dict(_switch_off(DOSE, 1.46), panel=True),
     [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10), ("EQ1", 0, 30e-3)] + VGS),
    ("panel_off_lead_cut", dict(_switch_off(DOSE, 1.46), panel=True, sw_off="DC 0", tstop=90e-3),
     [("TOFF", 5e-3, 60e-3), ("PQ1_MAX", 0, 10), ("EQ1", 0, 60e-3)] + VGS),
]
# Lead inductance: 10 nH is the floor at which the peak is held to IDM / 1.5 (spec Sec.12's
# plate-short row; 102 A at 1 nH, 0.68 x IDM); 0.1-2 uH spans a plate, a contact and a lead.
PS_L = (0.01e-6, 0.1e-6, 0.2e-6, 1e-6, 2e-6)
for _case in ("Bsup", "share"):
    for _L in PS_L:
        for _c in ("typ", "slow", "fast"):
            CASES.append((f"ps_{_case}_L{int(_L * 1e9)}_{_c}", _plate_short(_case, _L, _c),
                          [("IB_MIN", -PEAK, 0), ("IQ1_MIN", -PEAK, 5), ("PACKB_MIN", -2.0, 9),
                           ("IB_END", -0.5, 0.5), ("IA_END", -0.5, 2.5),
                           ("ISKB_MAX", -1, IFSM_SCHOTTKY / 4)] + VGS + NO_FUSE + TJ))
# NB "IQ1_MIN" is Q1's reverse current (VBAT's bulk discharging back into VCELL).
# Without the GATE junction (GCL=0), slow corner -- where the SiR167DP latched (REJECTED_CASES
# below). With the SiRA01DP every one recovers, and is held to it.
for _L in (0.1e-6, 0.2e-6, 1e-6, 2e-6):
    CASES.append((f"ps_Bsup_L{int(_L * 1e9)}_slow_noclamp", _plate_short("Bsup", _L, "slow", 0),
                  [("IB_MIN", -PEAK, 0), ("IB_END", -0.5, 0.5), ("IA_END", -0.5, 2.5),
                   ("PACKB_MIN", -2.0, 9)] + VGS))
for _c in ("typ", "slow"):
    CASES.append((f"high_into_low_{_c}", _high_into_low(_c),
                  [("IA_MIN", -10, 0.5), ("IB_MAX", 0, PEAK)] + VGS + NO_FUSE))
    CASES.append((f"hot_removal_{_c}", _hot_removal(_c), [("VBAT_MIN", 5.5, 9)] + VGS))
for _dv in (0.20, 0.26):
    CASES.append((f"dose_end_reverse_dv{int(_dv * 100)}", _dose_end(FET_AFTER, _dv),
                  [("IA_MIN", -0.25, 0.5), ("REVA_MS", 0, 3.0), ("IA_STEADY", -1e-3, 2)]))

# BEFORE: the Step 9e sheet. Each must show its defect (a check that is meant to fail).
BEFORE_CASES = [
    ("before_on_hold", _switch_on(True), [("IQ1_MAX", IDM[FET_BEFORE], 1e3)]),
    ("before_hotplug_sw_on", _hot_plug(True), [("IQ1_MAX", 10, 1e3)]),
    ("before_ps_Bsup_L200_typ", _plate_short("Bsup", 0.2e-6, "typ", before=True),
     [("IB_MIN", -1e3, -IDM[FET_BEFORE])]),
    ("before_ps_Bsup_L2000_slow", _plate_short("Bsup", 2e-6, "slow", before=True),
     [("PACKB_MIN", -1e3, VIN_ABS_MIN)]),
    ("before_dose_end_reverse_dv20", _dose_end(FET_BEFORE, 0.20), []),   # reported only
    ("before_dose_end_reverse_dv26", _dose_end(FET_BEFORE, 0.26), []),
]

# The round-0 choice, SiR167DP, on the fix-round-1 sheet (with R15/R16): why it was replaced.
# Without the GATE junction it latches at 0.1-1 uH, slow corner: ~20-23 A through both fuses
# with Q2 at ~18 W and Q5 at 13-23 W (I-2), more than either FET's derated single-pulse
# rating if the fuse takes its 0.1 s maximum (latch_tj()).
REJECTED_CASES = [
    ("rejected_ps_Bsup_L200_slow_noclamp", dict(_plate_short("Bsup", 0.2e-6, "slow", 0),
                                                **REJECTED),
     [("IA_END", 6 * FUSE_RATING, 30.0), ("IB_END", -30.0, -6 * FUSE_RATING)]),
    ("rejected_ps_Bsup_L1000_slow_noclamp", dict(_plate_short("Bsup", 1e-6, "slow", 0),
                                                 **REJECTED),
     [("IA_END", 6 * FUSE_RATING, 30.0)]),
]
# Step 9m (ruling R-L75): the Step 9g bench keeps the controller it ran (module docstring).
for _name, _kw, _checks in CASES + BEFORE_CASES + REJECTED_CASES + PANEL_CASES:
    _kw.setdefault("controller", STEP9G_CONTROLLER)


def latch_tj(fet, watts, t, tamb=TAMB):
    """The junction temperature (deg C, the hottest of the maker's four networks) after `t`
    seconds of a constant `watts`, from `tamb`. For the latch argument (spec Sec.14): Littelfuse
    gives the MINI 297 0.1 s maximum at 600 %; its typical melting I2t over the latch current
    squared is the typical time (9.4 / 23^2 = 18 ms)."""
    with tempfile.TemporaryDirectory() as wd:
        path = os.path.join(wd, "z.cir")
        with open(path, "w") as fh:
            fh.write("\n".join([
                "* latch Tj", f".include {HERE}/{FETS[fet]['zth']}",
                f"V1 p 0 PWL(0 0 1u {watts})",
                f"X1 p ja jaf jc jcf {FETS[fet].get('zth_sub', fet + '_ZTH')} TAMB={tamb}",
                ".options method=gear reltol=1e-4", f".tran {t / 1e4} {t} 0 {t / 5e3}",
                ".control", "run",
                "let tj = max(max(v(ja), v(jaf)), max(v(jc), v(jcf)))",
                f"meas tran TJ find tj at={t}", ".endc", ".end"]))
        out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True).stdout
    m = re.search(r"^tj\s+=\s+([-\d.eE+]+)", out, re.M)
    return float(m.group(1)) if m else None


def sweep(cases=None, jobs=None):
    cases = CASES if cases is None else cases
    jobs = jobs or min(8, os.cpu_count() or 1)
    with tempfile.TemporaryDirectory() as wd, ThreadPoolExecutor(jobs) as pool:
        futs = {name: pool.submit(run, wd, name, **kw) for name, kw, _ in cases}
        return {name: f.result() for name, f in futs.items()}


def failures(results, cases=None):
    bad = []
    for name, _kw, checks in (CASES if cases is None else cases):
        for key, lo, hi in [("ABORTED", 0, 0)] + list(checks):
            v = results[name].get(key)
            if v is None or not lo <= v <= hi:
                bad.append(f"{name}: {key} = {v} outside [{lo}, {hi}]")
    return bad


def _fmt(r, key, scale=1.0, f="{:8.2f}"):
    v = r.get(key)
    return f.format(v * scale) if v is not None else "     n/a"


def report(results, cases):
    for name, _kw, _c in cases:
        r = results[name]
        dur, dura = r.get("REV_US"), r.get("REVA_MS")
        print(f"  {name:30s} Q1 {_fmt(r, 'IQ1_MAX')}/{_fmt(r, 'IQ1_MIN')} A | fuseA "
              f"{_fmt(r, 'IA_MAX')}/{_fmt(r, 'IA_MIN')} fuseB {_fmt(r, 'IB_MAX')}/"
              f"{_fmt(r, 'IB_MIN')} A | end A {_fmt(r, 'IA_END')} B {_fmt(r, 'IB_END')} | "
              f"PACK_B min {_fmt(r, 'PACKB_MIN')} | VCELL min {_fmt(r, 'VCELL_MIN')} VBAT min "
              f"{_fmt(r, 'VBAT_MIN')} | VGS Q1 [{_fmt(r, 'VGSQ1_MIN')},{_fmt(r, 'VGSQ1_MAX')}] "
              f"A [{_fmt(r, 'VGSA_MIN')},{_fmt(r, 'VGSA_MAX')}] B [{_fmt(r, 'VGSB_MIN')},"
              f"{_fmt(r, 'VGSB_MAX')}] | GATE_B min {_fmt(r, 'GATEB_MIN')} V, "
              f"{_fmt(r, 'IGCL_MAX', 1e3)} mA | I2t {_fmt(r, 'I2T_A', f='{:.4f}')}/"
              f"{_fmt(r, 'I2T_B', f='{:.4f}')} | rev>1A "
              f"{'%.1f us' % dur if dur is not None else 'n/a'} | revA "
              f"{'%.2f ms' % dura if dura is not None else 'n/a'} | T90 "
              f"{_fmt(r, 'T90', 1e3)} ms TOFF {_fmt(r, 'TOFF', 1e3)} ms | Q1 "
              f"{_fmt(r, 'PQ1_MAX')} W {_fmt(r, 'EQ1', 1e3)} mJ | Q5 {_fmt(r, 'EQ5', 1e3)} mJ "
              f"{_fmt(r, 'PQ5_MAX')} W | Tj Q1/Q2/Q5 {_fmt(r, 'TJ_Q1_MAX', f='{:.1f}')}/"
              f"{_fmt(r, 'TJ_A_MAX', f='{:.1f}')}/{_fmt(r, 'TJ_B_MAX', f='{:.1f}')} C")


# ------------------------------------------------------------------ the FET comparison
# Ruling R-L67 (3): choose the FET on what the design uses -- VCELL >= 2.5 V through a plate
# short (the LTC4412HV inside its documented range) and the event inside the FET's pulse
# rating at the VGS it actually has -- not RDS(on). SOA_100US gives each data sheet's 100 us
# SOA line as I(VDS) where the chart draws one (TA = 25 C, single pulse, and stated only for
# |VGS| at or above the RDS(on) specification point); Tj comes from the maker's RC networks.
SOA_100US = {
    # SiR167DP (76017 p.4): from IDM 120 A at VDS ~1 V to ~12 A at 30 V, I ~ 120 V^-0.68.
    "SiR167DP": lambda v: 120.0 * max(v, 1.0) ** -0.68,
}
COMPARE_L = (25e-9, 50e-9, 0.1e-6, 0.2e-6, 0.5e-6, 1e-6, 2e-6)


def _at_peak(path):
    """(I, VDS, VGS, P) of the FET at the plate short's reverse peak, from a wrdata dump."""
    rows = [list(map(float, ln.split())) for ln in open(path) if ln.strip()]
    k = min(range(len(rows)), key=lambda i: rows[i][1])
    r = rows[k]
    return r[1], r[3], r[5], r[7]


def compare(fets=("SiR167DP", "SiRA01DP", "SiR1309DP_PROXY"), rg=None, jobs=None):
    """Plate short on the supplying pack (Bsup) and sharing, every lead L in COMPARE_L and
    every corner, per FET. Returns {(fet, case, L, corner): result + peak operating point}."""
    jobs = jobs or min(8, os.cpu_count() or 2)
    keys = [(f, case, L, c) for f in fets for case in ("Bsup", "share") for L in COMPARE_L
            for c in ("typ", "slow", "fast")]
    out = {}
    with tempfile.TemporaryDirectory() as wd, ThreadPoolExecutor(jobs) as ex:
        def one(k):
            f, case, L, c = k
            tag = "%s_%s_%d_%s" % (f, case, int(L * 1e9), c)
            kw = _plate_short(case, L, c)
            kw.update(fet=f, rg=rg, dump=os.path.join(wd, tag + ".dat"),
                      controller=STEP9G_CONTROLLER)
            r = run(wd, "cmp_" + tag, **kw)
            try:
                r["PK_I"], r["PK_VDS"], r["PK_VGS"], r["PK_P"] = _at_peak(kw["dump"])
                os.remove(kw["dump"])
            except (OSError, ValueError):
                pass
            return r
        futs = {k: ex.submit(one, k) for k in keys}
        for k, fu in futs.items():
            r = fu.result()
            soa = SOA_100US.get(k[0])
            if soa and "PK_VDS" in r:
                r["SOA_RATIO"] = abs(r["PK_I"]) / soa(abs(r["PK_VDS"]))
            out[k] = r
    return out


def compare_report(res):
    print("fet               case   L(nH) corner | peak A  VDS@pk VGS@pk  P@pk W | VCELL min | "
          "rev>1A us | Tj Q5 / Q1 C | I/SOA100us(25C)")
    for (f, case, L, c), r in sorted(res.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2],
                                                                    kv[0][3])):
        print(f"{f:17s} {case:5s} {L * 1e9:6.0f} {c:5s} | {_fmt(r, 'IB_MIN', 1, '{:7.1f}')} "
              f"{_fmt(r, 'PK_VDS', 1, '{:6.2f}')} {_fmt(r, 'PK_VGS', 1, '{:6.2f}')} "
              f"{_fmt(r, 'PK_P', 1, '{:7.1f}')} | {_fmt(r, 'VCELL_MIN', 1, '{:5.2f}')} | "
              f"{_fmt(r, 'REV_US', 1, '{:6.1f}')} | {_fmt(r, 'TJ_B_MAX', 1, '{:6.1f}')} / "
              f"{_fmt(r, 'TJ_Q1_MAX', 1, '{:6.1f}')} | {_fmt(r, 'SOA_RATIO', 1, '{:5.2f}')}")


# ------------------------------------------------------------------ round 2 (R-L67 (5))
# The plate short, latch and switch-on cases on ADI's own controller models (LTspice), on the
# sheet (SiRA01DP, 1k gate resistors), beside the behavioural LTC4412HV (ngspice) on the same
# cases. ADI's models are one typical part each, with no corner knobs. SLOW_EQUIVALENT stands
# in for a slow part: the extra gate-to-VCELL capacitance that stretches the model's own
# tG(OFF) at its data sheet's test conditions to that sheet's maximum (characterise():
# LTC4412 13.2 -> 22 us, LTC4414 14.4 -> 20 us, LTC4416 16.2 -> 30 us), scaled to the
# SiRA01DP's Ciss -- (max / model - 1) x 3.49 nF. It is an emulation, not a corner model:
# the real slow part's other parameters (clamp, sink, thresholds) are not moved. AND ON THE
# PLATE SHORT IT MOVES THE FIGURE THE WRONG WAY (review 1, I-2): the added gate-to-source
# capacitance dilutes the Miller (Crss) current that drags the gate down as the shorted
# pack's drain collapses, so the "slow-equivalent" LTC4412 shows a HIGHER VCELL minimum and a
# lower peak than the typical part (0.5 uH: 2.29 against 2.27 V). It does not bound a slow
# part. The slow-corner figure is still the behavioural model's 1.98 V -- ~0.2 V above the
# ~1.8 V where ADI's model stops turning the FET off.
#
# What round 2 found (2026-12-08; spec sec.7.3, sec.14):
#   * ADI's LTC4412 takes VCELL below 2.5 V too: 2.27 V on its typical part at 0.5 uH
#     (behavioural: typ 2.87, slow 1.98 V), below 2.5 V for <= 5.1 us, and recovers in every
#     case, the SiR167DP included (2.07-2.14 V). Below 2.5 V that is still a model.
#   * ADI's LTC4414 and LTC4416 turn the shorted pack's FET off (turn_off(), ruling R-L74)
#     with VCELL well inside their minima (spec sec.7.3 lists the runs that count); LTspice
#     then stalls where pack A's controller starts conducting (VCELL falling through 6 V on
#     the bulk), so the takeover is not simulated, and two LTC4414s sharing find no operating
#     point (Gmin stepping, 600 s).
TG_OFF_MODEL = {"ltc4412_adi": 13.2e-6, "ltc4414_adi": 14.4e-6, "ltc4416_adi": 16.2e-6,
                "ltc4416_adi_swap": 16.2e-6}
TG_OFF_MAX = {"ltc4412_adi": 22e-6, "ltc4414_adi": 20e-6, "ltc4416_adi": 30e-6,
              "ltc4416_adi_swap": 30e-6}
SLOW_EQUIVALENT = {k: (TG_OFF_MAX[k] / TG_OFF_MODEL[k] - 1) * FETS[FET_AFTER]["ciss"]
                   for k in TG_OFF_MODEL}
ROUND2_L = (0.01e-6, 0.1e-6, 0.2e-6, 0.5e-6, 1e-6, 2e-6)


def _r2(controller, case, L, slow=False, **kw):
    d = _plate_short(case, L, "typ")
    d.update(controller=controller, cgx=SLOW_EQUIVALENT[controller] if slow else 0.0, **kw)
    if controller != "ltc4412_adi":
        # the LTC4414/LTC4416 stall at pack A's takeover in every retry: their claim is the
        # turn-off (turn_off()), so stop retrying once a run has shown it
        d["stop_when_off"] = True
    return d


ROUND2_CASES = []
for _L in ROUND2_L:
    for _ctl in ("ltc4412_adi", "ltc4414_adi", "ltc4416_adi"):
        for _slow in (False, True):
            ROUND2_CASES.append((f"r2_{_ctl}_Bsup_L{int(_L * 1e9)}{'_sloweq' if _slow else ''}",
                                 _r2(_ctl, "Bsup", _L, _slow)))
for _L in (0.1e-6, 0.5e-6, 2e-6):
    for _ctl in ("ltc4412_adi", "ltc4414_adi"):
        ROUND2_CASES.append((f"r2_{_ctl}_share_L{int(_L * 1e9)}", _r2(_ctl, "share", _L)))
    ROUND2_CASES.append((f"r2_ltc4416_adi_swap_Bsup_L{int(_L * 1e9)}",
                         _r2("ltc4416_adi_swap", "Bsup", _L)))
    ROUND2_CASES.append((f"r2_ltc4414_adi_Bsup_L{int(_L * 1e9)}_rg0", _r2("ltc4414_adi", "Bsup", _L, rg=0)))
# The latch: round 0's SiR167DP, which latched on the behavioural model's slow corner.
for _L in (0.2e-6, 1e-6):
    for _slow in (False, True):
        ROUND2_CASES.append((f"r2_ltc4412_adi_Bsup_L{int(_L * 1e9)}_sir167dp{'_sloweq' if _slow else ''}",
                             _r2("ltc4412_adi", "Bsup", _L, _slow, fet=FET_REJECTED)))
# Switch-on and hot-plug with ADI's LTC4412 and the LTC4414.
for _ctl in ("ltc4412_adi", "ltc4414_adi"):
    ROUND2_CASES.append((f"r2_{_ctl}_on_hold", dict(_switch_on(), controller=_ctl,
                                                     min_cover=30e-3)))
    ROUND2_CASES.append((f"r2_{_ctl}_hotplug_sw_on", dict(_hot_plug(), controller=_ctl,
                                                          min_cover=30e-3)))
# What a controller change would also have to pass: the high-into-low hot-plug and the
# dose-end reverse transient (40 ms), on ADI's LTC4412 and LTC4414 models.
for _ctl in ("ltc4412_adi", "ltc4414_adi"):
    ROUND2_CASES.append((f"r2_{_ctl}_high_into_low", dict(_high_into_low("typ"), controller=_ctl,
                                                          min_cover=95e-6)))
    for _dv in (0.20, 0.26):
        _d = _dose_end(FET_AFTER, _dv)
        _d.pop("thr")
        ROUND2_CASES.append((f"r2_{_ctl}_dose_end_dv{int(_dv * 100)}",
                             dict(_d, controller=_ctl, min_cover=25e-3)))
# The behavioural LTC4412HV on the same plate shorts, ngspice, typ and slow.
for _L in ROUND2_L:
    for _c in ("typ", "slow"):
        ROUND2_CASES.append((f"r2_behavioural_Bsup_L{int(_L * 1e9)}_{_c}",
                             dict(_plate_short("Bsup", _L, _c), controller=STEP9G_CONTROLLER)))


def round2(cases=None, jobs=6, workdir=None):
    cases = ROUND2_CASES if cases is None else cases
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(jobs) as pool:
        wd = workdir or tmp
        futs = {name: pool.submit(run, wd, name, **kw) for name, kw in cases}
        return {name: f.result() for name, f in futs.items()}


def round2_report(res):
    print("case                                      | done  end us | peak A | VCELL min | below "
          "2.5/3.0/3.6 V us | GATE min V | pin<0 mA | rev>1A us | IB_END A IA_END A | "
          "IQ1 T90 | ABORTED (_covered) | TURNED_OFF hold us")
    for name, r in res.items():
        end = r.get("SIM_END")
        print(f"{name:42s}| {'yes' if r.get('COMPLETE', 1) else 'part'} "
              f"{(end - T_EV) * 1e6 if end else 0:7.1f} | {_fmt(r, 'IB_MIN', 1, '{:6.1f}')} | "
              f"{_fmt(r, 'VCELL_MIN', 1, '{:5.2f}')}     | "
              f"{_fmt(r, 'VCELL_BELOW_25_US', 1, '{:5.1f}')}/{_fmt(r, 'VCELL_BELOW_30_US', 1, '{:5.1f}')}/"
              f"{_fmt(r, 'VCELL_BELOW_36_US', 1, '{:5.1f}')} | {_fmt(r, 'GATEB_MIN', 1, '{:6.2f}')} | "
              f"{_fmt(r, 'IPIN_NEG_MAX', 1e3, '{:6.3f}')} | {_fmt(r, 'REV_US', 1, '{:6.1f}')} | "
              f"{_fmt(r, 'IB_END', 1, '{:7.3f}')} {_fmt(r, 'IA_END', 1, '{:7.3f}')} | "
              f"IQ1 {_fmt(r, 'IQ1_MAX', 1, '{:5.2f}')} T90 {_fmt(r, 'T90', 1e3, '{:5.2f}')} ms "
              f"ABORTED {r.get('ABORTED')} | OFF {r.get('TURNED_OFF', '-')} "
              f"{_fmt(r, 'OFF_HOLD_US', 1, '{:5.1f}')}")


def main():
    if shutil.which("ngspice") is None:
        print("ngspice not found")
        return 2
    after = sweep(CASES)
    print("== AFTER Step 9g (SiRA01DP, soft-start, MBRS540T3G, 1k gate resistors)")
    report(after, CASES)
    bad = failures(after, CASES)
    print("  checks:", "PASS" if not bad else "FAIL\n    " + "\n    ".join(bad))
    before = sweep(BEFORE_CASES)
    print("== BEFORE (the Step 9e sheet; each case must show its defect)")
    report(before, BEFORE_CASES)
    bad_b = failures(before, BEFORE_CASES)
    print("  defects shown:", "ALL" if not bad_b else "MISSING\n    " + "\n    ".join(bad_b))
    rej = sweep(REJECTED_CASES)
    print("== REJECTED (the round-0 SiR167DP on this sheet; each must latch)")
    report(rej, REJECTED_CASES)
    for name, _kw, _c in REJECTED_CASES:
        r = rej[name]
        print(f"  {name}: latched at {r.get('IA_END', 0):.1f} A; Tj at 18 ms / 0.1 s from "
              f"{TAMB:.0f} C: " + ", ".join(
                  f"{q} {r.get(k, 0):.1f} W -> {latch_tj(FET_REJECTED, r.get(k, 0), 18e-3):.0f} / "
                  f"{latch_tj(FET_REJECTED, r.get(k, 0), 0.1):.0f} C"
                  for q, k in (("Q2", "PQ2_END"), ("Q5", "PQ5_END"))))
    bad_r = failures(rej, REJECTED_CASES)
    print("  latches shown:", "ALL" if not bad_r else "MISSING\n    " + "\n    ".join(bad_r))
    return 1 if bad or bad_b or bad_r else 0


if __name__ == "__main__":
    if "--compare" in sys.argv:
        compare_report(compare())
        sys.exit(0)
    if "--round2" in sys.argv:
        # --json PATH also writes every figure, for the record
        _res = round2(jobs=int(os.environ.get("POWER_PATH_JOBS", "6")))
        round2_report(_res)
        if "--json" in sys.argv:
            import json
            with open(sys.argv[sys.argv.index("--json") + 1], "w") as fh:
                json.dump(_res, fh, indent=1, sort_keys=True)
        sys.exit(0)
    sys.exit(main())
