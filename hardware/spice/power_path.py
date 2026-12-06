"""The battery power path, before and after Step 9g (ruling R-L63): soft-start, plate short,
surge Schottkys.

Hand-written, like every bench here: the kicad-happy:spice skill has no template for an
ideal-diode OR or a load switch. Re-derived from the power-path verification of 2026-12-06
(ngspice, Vishay's own SI4435DDY model, a behavioural LTC4412HV), which found the defects
the BEFORE cases below reproduce.

THE CIRCUIT (power sheet, gen_juicer_power.py; SHEET below ties each value to the netlist).
Per pack x = A, B: the NP-F cell (V, 0.1 ohm) -> its plate contact -> the plate and lead
loop (L, 10 mohm; the variable of the plate-short sweep) -> the feedthrough (10 nF to the
wall, 1 nH) -> the JST VH contact (5 mohm) -> the fuse (Littelfuse 0297003, 33.75 mohm
typical cold, REV11042021; 5 nH) -> PACK_x (100 nF, the 40k sense string, and since Step 9g
the MBRS540T3G to GND) -> the ideal-diode FET (D = PACK_x, S = VCELL, G = PACK_x_GATE)
driven by the LTC4412HV (VIN = PACK_x, SENSE = VCELL, CTL = GND) -> VCELL (2 x 100 nF) ->
Q1 (S = VCELL, D = VBAT) -> VBAT: the bulk (88 uF effective: 2 x 22 uF X7R at ~85 % plus the
other sheets' ~44 uF, 1.5 mohm, 0.5 nH), 0.6 uF HF, the 40k VBAT_SENSE string, and the
loads, which fade out below ~3 V so a collapsed rail stays sane: the drive (hold 0.70 A,
dose 1.36 A) and the logic (0.1 A). SW1 is a break-before-make changeover from PWR_SW to
GND (ON) or VCELL (OFF). Since Step 9g PWR_SW reaches Q1's gate (PWR_GATE) through 100k,
and PWR_GATE carries 100 nF to the source and 10 nF to the drain.

THE SCHOTTKY'S OWN DUTY (ISKB_MAX, QSKB): when the ideal-diode FET turns off, the lead's
current commutates into it -- at most 21 A and 0.42 mC (2 uH, fast corner; 3-21 A from
0.2 uH up in some corners, under 2 mA at 0.1 uH),
against an IFSM of 190 A for a 60 Hz half-sine (~1 C). The checks hold it to IFSM / 4.

THE MODELS, and whose they are:
  * FETs: the maker's. vishay_sir167dp.lib (ECN S18-1217 Rev. A) and vishay_si4435ddy.lib
    (ECN S12-2749 Rev. B), Vishay's PSpice subcircuits adapted for ngspice by syntax only:
    `TC=a,b` -> `tc1=a tc2=b`, `T_measured` -> `TNOM`, model names suffixed per device, and
    the SiR167DP body diode's positional area written `area=`. No value is changed.
  * LTC4412HV: NOT the maker's. ltc4412hv_behavioural.lib, written from the data sheet and
    calibrated to its tG(ON)/tG(OFF) at 1 nF (its header says what is read and what is
    assumed). ADI's LTC4412.sub is encrypted and runs only inside LTspice, and LTspice batch
    mode does not run on this machine: under CrossOver/wine it stops at a first-run modal
    dialog ("Anonymously Share LTspice Usage Data", "Yes, send" preselected) that only the
    owner may answer (Step 9g report). Once answered, the plate-short and switch-on cases
    should be re-run in LTspice with ADI's model.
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
  * plate short on pack B, the pack supplying (Bsup: A 6.0 V, B 8.45 V) or sharing (7.4 V
    each), dose load, lead L 0.1 / 0.2 / 1 / 2 uH, LTC4412HV corners typ / slow / fast, with
    and without the GATE junction (GCL);
  * high-into-low hot-plug (B at 8.45 V seated into a box running on A at 6.0 V, dose);
  * hot removal of the supplying pack at 8.45 V with the other at 6.9 V (dose);
  * the dose-end reverse transient into the weaker pack (_dose_end): the verification's MC
    gave 72 mA; this bench, with the fuse and contact resistance in each lead, shows it only
    for pack B 0.17-0.28 V above pack A (outside that band A either still conducts at hold
    or is off through the dose). Swept 0.16-0.31 V at two threshold corners: up to 167 mA,
    above 10 mA for up to 2.2 ms (SiR167DP); 171 mA and 3.5 ms with the SI4435DDY. The
    steady figure after it is ~0.2 mA forward (the sense string). Cases at 0.20 and 0.26 V.
The BEFORE cases run the Step 9e sheet (SI4435DDY, Q1 gate hard on PWR_SW, no Schottky) and
must show each defect again: a negative control that the bench can fail.

RATINGS the checks use (each from the part's own data sheet):
  * SiR167DP (Vishay 76017, S18-0209-Rev. A): VGS +/-25 V (held here to the brief's +/-20 V);
    IDM -120 A at t = 100 us; the plate short is held to IDM / 1.5 = 80 A.
  * SI4435DDY (Vishay 68841, S09-0863-Rev. C): IDM -50 A, VGS +/-20 V.
  * LTC4412HV (ADI 4412hvfs): VIN, SENSE absolute minimum -14 V; GATE -0.3 V (see below).
  * Littelfuse MINI 297 3 A (REV11042021): typical melting I2t 9.4 A2s; opening time at 600 %
    of rating 0.03 s min / 0.1 s max. The checks hold the fuse I2t of every transient to a
    tenth of the melting I2t, so no transient opens a fuse.

WHAT THE PLATE SHORT SHOWS (the AFTER sheet). The first microsecond is not controllable: the
lead's di/dt is ~V/L (42 A/us at 0.2 uH), and the peak is set by L and the loop resistance.
VBAT's bulk discharges backwards through Q1 and the ideal-diode FET into the short until the
LTC4412HV turns the FET off. Peak 78.1 A (0.1 uH, slow corner) against IDM 120 A; 61-69 A
at 0.2 uH, 34-45 A at 1 uH, 23-35 A at 2 uH; above 1 A for 10-72 us; PACK_B >= -0.80 V. VCELL
falls to ~2.3 V at the slow corner -- below the LTC4412HV's 2.5 V operating range for a few
microseconds -- and the FET's gate, held by its Cgs, is dragged below GND: the GATE pin sits
at about -0.7 V with a few mA in the junction GCL models. That is past the pin's -0.3 V
absolute minimum, and the Step 9e sheet did the same (the verification did not report it).
With the junction the event recovers (no latch). WITHOUT it (GCL=0) the slow corner at
0.2 uH latches (at 2 uH it recovers; the check, TERMINATED, accepts either):
the controller is below its operating range, the FET stays on, and the healthy pack feeds
~20-23 A through both fuses. That current is 680-770 % of the fuses' rating, and Littelfuse's
table opens a MINI 297 within 0.1 s at 600 %; the FET dissipates about 23^2 x 2 x 9.3 mohm
~ 10 W at most against the SiR167DP's ~20 W single-pulse rating at 0.1 s (Figure "Single
Pulse Power"). So the case without the junction is fuse-terminated within the FET's rating;
it costs a fuse, and it rests on a model below the controller's documented range.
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

FET_AFTER, FET_BEFORE = "SiR167DP", "Si4435DDY"
IDM = {FET_AFTER: 120.0, FET_BEFORE: 50.0}
IDM_MARGIN = 1.5
VGS_LIMIT = 20.0
VIN_ABS_MIN = -14.0
FUSE_I2T_MELT = 9.4            # A2s, 0297003 typical
FUSE_RATING = 3.0
IFSM_SCHOTTKY = 190.0          # A, MBRS540T3G, 60 Hz half-sine (MBRS540T3/D Rev. 13)

# {reference: (Value as on the sheet, the nets it sits on)} -- tests/test_power_path.py
# checks each against the netlist, so the bench cannot drift from the sheet unnoticed.
SHEET = {
    "Q1": ("SIR167DP-T1-GE3", {"VCELL", "PWR_GATE", "VBAT"}),
    "Q2": ("SIR167DP-T1-GE3", {"VCELL", "PACK_A_GATE", "PACK_A"}),
    "Q5": ("SIR167DP-T1-GE3", {"VCELL", "PACK_B_GATE", "PACK_B"}),
    "R14": ("100k", {"PWR_SW", "PWR_GATE"}),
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


def netlist(name, fet=FET_AFTER, soft_start=True, schottky=True, corner="typ", gcl=1,
            A=None, B=None, sw_on="DC 1", sw_off="DC 0", imot="DC 0.70", ilog=0.1,
            cbulk=88e-6, t0=0.0, tstop=1e-3, tstep=20e-9, tmax=50e-9, thr=None, extra=""):
    """One bench. A, B: dict(V, R, L, seat, short, thr) per pack (seat/short: PWL 0..1)."""
    c = CORNERS[corner]
    L = [f"* {name}",
         f".include {HERE}/vishay_sir167dp.lib",
         f".include {HERE}/vishay_si4435ddy.lib",
         f".include {HERE}/ltc4412hv_behavioural.lib",
         MBRS540]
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
              f"XQ{x} PACK_{x} GATE_{x} VCELL {fet}"]
        if schottky:
            L.append(f"DSK{x} 0 PACK_{x} MBRS540")
        t = (thr or {}).get(x, {})
        params = " ".join(f"{k}={v}" for k, v in t.items())
        L.append(f"XU{x} PACK_{x} 0 0 STAT_{x} GATE_{x} VCELL LTC4412B PARAMS: ISNK={c['ISNK']} "
                 f"IOFF={c['IOFF']} VCL={c['VCL']} GCL={gcl} {params}")
    L += ["CCELL VCELL cc 200n", "RCCELL cc 0 5m",
          f"VON on 0 {sw_on}", f"VOFF off 0 {sw_off}",
          "BON PWR_SW 0 I = V(PWR_SW)*(1e-9+50*max(0,min(1,V(on))))",
          "BOFF PWR_SW VCELL I = V(PWR_SW,VCELL)*(1e-9+50*max(0,min(1,V(off))))",
          "RPSW PWR_SW 0 100Meg"]
    if soft_start:
        s = SOFT_START
        L += [f"RSS PWR_SW PWR_GATE {s['R']}", f"CSGS PWR_GATE VCELL {s['Cgs']}",
              f"CSGD PWR_GATE VBAT {s['Cgd']}"]
    else:
        L.append("RSS PWR_SW PWR_GATE 1m")
    L += ["VMQ1 VCELL q1s 0", f"XQ1 VBAT PWR_GATE q1s {fet}",
          f"CB VBAT b1 {cbulk}", "RB b1 b2 1.5m", "LB b2 0 0.5n", "CHF VBAT 0 0.6u",
          "RVB VBAT 0 40k",
          f"VIM im 0 {imot}",
          "BMOT VBAT 0 I = V(im)*0.5*(1+tanh((V(VBAT)-3)/0.3))",
          f"BLOG VBAT 0 I = {ilog}*0.5*(1+tanh((V(VBAT)-3)/0.3))",
          ".options reltol=1e-4 abstol=1e-9 vntol=1e-5 method=gear itl4=200",
          f".tran {tstep} {tstop} 0 {tmax}",
          ".control",
          "save all @dska[id] @dskb[id]" if schottky else "save all", "run",
          "let iq1 = i(VMQ1)", "let ia = i(VMFA)", "let ib = i(VMFB)",
          "let vgsq1 = v(PWR_GATE)-v(VCELL)", "let vgsa = v(GATE_A)-v(VCELL)",
          "let vgsb = v(GATE_B)-v(VCELL)",
          "let pq1 = abs((v(VCELL)-v(VBAT))*iq1)", "let pq5 = abs((v(PACK_B)-v(VCELL))*ib)",
          "let ia2 = ia*ia", "let ib2 = ib*ib",
          "let igcla = i(v.xua.vgclm)", "let igclb = i(v.xub.vgclm)",
          f"meas tran IQ1_MAX max iq1 from={t0} to={tstop}",
          f"meas tran IQ1_MIN min iq1 from={t0} to={tstop}",
          f"meas tran IA_MAX max ia from={t0} to={tstop}",
          f"meas tran IA_MIN min ia from={t0} to={tstop}",
          f"meas tran IB_MAX max ib from={t0} to={tstop}",
          f"meas tran IB_MIN min ib from={t0} to={tstop}",
          f"meas tran IA_END find ia at={tstop * 0.99}",
          f"meas tran IB_END find ib at={tstop * 0.99}",
          f"meas tran I2T_A integ ia2 from={t0} to={tstop}",
          f"meas tran I2T_B integ ib2 from={t0} to={tstop}",
          f"meas tran VGSQ1_MIN min vgsq1 from={t0} to={tstop}",
          f"meas tran VGSQ1_MAX max vgsq1 from={t0} to={tstop}",
          f"meas tran VGSA_MIN min vgsa from={t0} to={tstop}",
          f"meas tran VGSA_MAX max vgsa from={t0} to={tstop}",
          f"meas tran VGSB_MIN min vgsb from={t0} to={tstop}",
          f"meas tran VGSB_MAX max vgsb from={t0} to={tstop}",
          f"meas tran VCELL_MIN min v(VCELL) from={t0} to={tstop}",
          f"meas tran VBAT_MIN min v(VBAT) from={t0} to={tstop}",
          f"meas tran VBAT_MAX max v(VBAT) from={t0} to={tstop}",
          f"meas tran PACKA_MIN min v(PACK_A) from={t0} to={tstop}",
          f"meas tran PACKB_MIN min v(PACK_B) from={t0} to={tstop}",
          f"meas tran PACKB_MAX max v(PACK_B) from={t0} to={tstop}",
          f"meas tran GATEB_MIN min v(GATE_B) from={t0} to={tstop}",
          f"meas tran GATEA_MIN min v(GATE_A) from={t0} to={tstop}",
          f"meas tran IGCL_MAX max igclb from={t0} to={tstop}",
          f"meas tran PQ1_MAX max pq1 from={t0} to={tstop}",
          f"meas tran EQ1 integ pq1 from={t0} to={tstop}",
          f"meas tran PQ5_MAX max pq5 from={t0} to={tstop}",
          f"meas tran EQ5 integ pq5 from={t0} to={tstop}",
          f"meas tran ISKB_MAX max @dskb[id] from={t0} to={tstop}" if schottky else "",
          f"meas tran QSKB integ @dskb[id] from={t0} to={tstop}" if schottky else "",
          extra,
          ".endc", ".end"]
    return "\n".join(L)


def run(workdir, name, **kw):
    path = os.path.join(workdir, name + ".cir")
    with open(path, "w") as fh:
        fh.write(netlist(name, **kw))
    out = subprocess.run(["ngspice", "-b", path], capture_output=True, text=True,
                         timeout=1800).stdout
    res = {}
    for line in out.splitlines():
        m = re.match(r"\s*(\w+)\s+=\s+([-\d.eE+]+)", line)
        if m:
            res[m.group(1).upper()] = float(m.group(2))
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
BEFORE = dict(fet=FET_BEFORE, soft_start=False, schottky=False)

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


VGS = [(k, -VGS_LIMIT, VGS_LIMIT) for k in ("VGSQ1_MIN", "VGSQ1_MAX", "VGSA_MIN", "VGSA_MAX",
                                             "VGSB_MIN", "VGSB_MAX")]
NO_FUSE = [("I2T_A", 0, FUSE_I2T_MELT / 10), ("I2T_B", 0, FUSE_I2T_MELT / 10)]
PEAK = IDM[FET_AFTER] / IDM_MARGIN

CASES = [
    ("on_hold", _switch_on(), [("IQ1_MAX", 0, 3.0), ("T90", 2e-3, 15e-3)] + VGS + NO_FUSE),
    ("hotplug_sw_on", _hot_plug(), [("IQ1_MAX", 0, 3.0)] + VGS + NO_FUSE),
    ("off_hold", _switch_off(HOLD, 0.80), [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10),
                                           ("EQ1", 0, 30e-3)] + VGS),
    ("off_dose", _switch_off(DOSE, 1.46), [("TOFF", 5e-3, 30e-3), ("PQ1_MAX", 0, 10),
                                           ("EQ1", 0, 30e-3)] + VGS),
]
for _case in ("Bsup", "share"):
    for _L in (0.1e-6, 0.2e-6, 1e-6, 2e-6):
        for _c in ("typ", "slow", "fast"):
            CASES.append((f"ps_{_case}_L{int(_L * 1e9)}_{_c}", _plate_short(_case, _L, _c),
                          [("IB_MIN", -PEAK, 0), ("IQ1_MIN", -PEAK, 5), ("PACKB_MIN", -2.0, 9),
                           ("IB_END", -0.5, 0.5), ("IA_END", -0.5, 2.5),
                           ("ISKB_MAX", -1, IFSM_SCHOTTKY / 4)] + VGS + NO_FUSE))
# NB "IQ1_MIN" is Q1's reverse current (VBAT's bulk discharging back into VCELL).
# Without the GATE junction (GCL=0), slow corner: the latch the docstring explains. Held to
# the argument that terminates it -- the latched current opens a fuse within Littelfuse's
# 0.1 s at >= 600 % of rating, and stays below the FET's ratings -- not to "no latch".
for _case, _L in (("Bsup", 0.2e-6), ("Bsup", 2e-6)):
    CASES.append((f"ps_{_case}_L{int(_L * 1e9)}_slow_noclamp", _plate_short(_case, _L, "slow", 0),
                  [("IB_MIN", -PEAK, 0), ("TERMINATED", 1, 1), ("PACKB_MIN", -2.0, 9)] + VGS))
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


def sweep(cases=None, jobs=None):
    cases = CASES if cases is None else cases
    jobs = jobs or min(8, os.cpu_count() or 1)
    with tempfile.TemporaryDirectory() as wd, ThreadPoolExecutor(jobs) as pool:
        futs = {name: pool.submit(run, wd, name, **kw) for name, kw, _ in cases}
        return {name: f.result() for name, f in futs.items()}


def failures(results, cases=None):
    bad = []
    for name, _kw, checks in (CASES if cases is None else cases):
        for key, lo, hi in checks:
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
              f"{_fmt(r, 'PQ1_MAX')} W {_fmt(r, 'EQ1', 1e3)} mJ | Q5 {_fmt(r, 'EQ5', 1e3)} mJ")


def main():
    if shutil.which("ngspice") is None:
        print("ngspice not found")
        return 2
    after = sweep(CASES)
    print("== AFTER Step 9g (SiR167DP, soft-start, MBRS540T3G)")
    report(after, CASES)
    bad = failures(after, CASES)
    print("  checks:", "PASS" if not bad else "FAIL\n    " + "\n    ".join(bad))
    before = sweep(BEFORE_CASES)
    print("== BEFORE (the Step 9e sheet; each case must show its defect)")
    report(before, BEFORE_CASES)
    bad_b = failures(before, BEFORE_CASES)
    print("  defects shown:", "ALL" if not bad_b else "MISSING\n    " + "\n    ".join(bad_b))
    return 1 if bad or bad_b else 0


if __name__ == "__main__":
    sys.exit(main())
