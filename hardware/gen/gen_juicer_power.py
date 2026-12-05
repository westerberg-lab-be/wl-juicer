"""Generator for hardware/juicer/sheets/power.kicad_sch -- Task 5
(.superpowers/sdd/2026-09-12-wl-juicer/task-5-brief.md): wl-juicer's power sheet, the first
real (component-populated) sheet in this project's hierarchy. Every other sheet (Tasks 6-9)
consumes the seven contract nets this file produces (CONTRACT_NETS below); Task 10 asserts
the union across all five sheets is exactly 17.

Same house idiom as every sheet in this family of projects (read wl-sync's own
hardware/gen/gen_breakout_power.py first -- it is the worked example this file follows):
every component pin gets a global label at its own exact schematic coordinate; two pins
share a net iff their labels share text; no wires are drawn. Global labels connect
project-wide by name (kicad_sch.py's own documented KiCad semantics), which is what lets a
net produced here be consumed on sheets 6-9 with no hierarchical sheet pins.

THE CENTRAL COMMITMENT THIS SHEET HAS TO HONOUR: no switching regulator anywhere except the
charger, and the charger cannot run while the box is in RUN (mechanical + electrical
interlock, Step 2). Every rail is an LDO off VBAT.

Five stages, matching the brief's own step numbering:

  1. Pack (2S2P Li-ion, ~7Ah, ~52Wh, protected/BMS), a DPDT power switch, and the VBAT-gating
     high-current P-FET the switch's first pole actually drives (routing the ~1.3-2.6A motor
     current through the switch's OWN small contacts would repeat -- at higher current -- the
     exact mistake wl-shook's own Task 4 plan corrected for its charge-path FET: "The FET
     carries the... current while the switch pole carries only gate current"). VCELL (cell
     side) is a real net, deliberately not a contract net.
  2. USB-C sink (power-only receptacle, 5.1k CC pulldowns, no PD), and the interlock: a P-FET
     gates VBUS itself (not the charger's CE pin) so any mainstream charger works -- wl-shook
     tried requiring an externally-driven CE and documented exactly why that was wrong
     (verified directly against wl-shook/docs/superpowers/plans/2026-08-13-wl-shook.md before
     writing the annotation below, per this repo's own CLAUDE.md rule). SW_CHG_INH is a real
     net, deliberately not a contract net. The charger IC itself (a boost-capable Li-ion
     charge controller -- plain 5V USB-C with no PD cannot directly CV/CC-charge an 8.4V-max
     2S pack, so it is necessarily a step-up part) is a BOM-lock decision out of this task's
     scope (hardware/part-selection.md's own scope ruling); this sheet builds the interlock,
     which is correct regardless of which charger IC eventually populates that footprint.
  3. +5V and +3V3, each its own LDO off VBAT (never cascaded off each other).
  4. +5V_ABD: a THIRD independent LDO off VBAT (not cascaded off +5V -- see
     _place_sensor_rail()'s own docstring for why that reading was rejected), gated by a
     QUIET-controlled P-FET, with its own bulk/HF decoupling, a polyfuse rated under the
     sensor's own 200mA ceiling, and a TVS for overvoltage. The +5V LDO's dropout is worked
     through explicitly against design spec Sec.5.4's own governing inequality
     (`V_pack_cutoff - 134mV >= 5.00V + V_dropout`) and its now-mandatory >=3.00V/cell BMS
     floor -- a requirement Task 5's own review caused the spec to state precisely, not an
     assumption this file carries unilaterally (see fix-round-1 notes in task-5-report.md).
  5. CHASSIS<->GND, bonded at exactly this one point through 1M ohm || 10nF.

Run directly: `python3 hardware/gen/gen_juicer_power.py` (writes
hardware/juicer/sheets/power.kicad_sch). Requires hardware/juicer/juicer.kicad_sch to already
exist (Task 4's own output) -- build() reads it to compute this file's real root+sheet-symbol
ancestor path, exactly as gen_breakout_power.py does for its own parent.
"""
import re
from pathlib import Path

from kicad_sch import Sch, find_root_uuid, find_sheet_instance_path, pin_pos, write_project_stub

OUT = Path(__file__).resolve().parent.parent / "juicer" / "sheets"
JUICER_ROOT_SCH = OUT.parent / "juicer.kicad_sch"
POWER_SHEETFILE = "sheets/power.kicad_sch"  # exactly as juicer.kicad_sch's own (sheet ...)
# block spells its Sheetfile property (gen_juicer.py's f"sheets/{name}.kicad_sch") --
# find_sheet_instance_path() matches on this literal string.

# ---------------------------------------------------------------------------
# Contract nets (task-5-brief.md, "Interfaces: Produces"). Task 10 asserts the union across
# all five sheets is exactly 17 -- a typo here fails there, far from its cause, so this is a
# module constant checked once, right here, rather than spelled out again at each call site.
# ---------------------------------------------------------------------------
CONTRACT_NETS = {"VBAT", "+5V", "+3V3", "GND", "CHASSIS", "+5V_ABD", "VBAT_SENSE"}
assert len(CONTRACT_NETS) == 7

# QUIET is produced by Task 7 (sequencer) and is not this sheet's output. Since Task 5d this
# sheet does not consume it directly either: it consumes QUIET_N, QUIET inverted by a spare
# 74HCT04 unit on the sensors sheet (gen_juicer_sensors.py _place_level_shifters()), which
# drives Q3's level shifter here -- see _place_sensor_rail(). QUIET_N is a cross-sheet label,
# not a contract net, the same standing as Step 8g's ENCODER_Z/ENC_Z_N.

# ---------------------------------------------------------------------------
# Footprints. Every one checked directly against this machine's installed KiCad footprint
# library (ls'd the real .pretty directory; not assumed from a symbol's own default) before
# being written in here, matching Task 4's own discipline for the custom parts.
# ---------------------------------------------------------------------------
FOOTPRINT_R = "Resistor_SMD:R_0603_1608Metric"
FOOTPRINT_C_SMALL = "Capacitor_SMD:C_0603_1608Metric"       # 100nF/10nF/1uF -- decoupling, feed-forward
FOOTPRINT_C_BULK = "Capacitor_SMD:C_0805_2012Metric"        # 10uF bulk at LDO IN/OUT pins
# VBAT's OWN bulk MLCC -- TH-001 (design spec Sec.7.5 rules table): "VBAT runs 6.4-8.4V; a
# 16V X7R at 8.4V loses most of its capacitance". A 1210 case is used (one size up from 0805)
# because a >=25V-rated X7R at a useful capacitance (here, 22uF) needs the extra dielectric
# volume a bigger case buys -- see _place_pack_and_switch()'s own docstring for the specific
# part and the derating figure used.
FOOTPRINT_C_BULK_HV = "Capacitor_SMD:C_1210_3225Metric"
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"               # AO3401A (Q2, Q3)
FOOTPRINT_TO92 = "Package_TO_SOT_THT:TO-92"                 # 2N3904, Q3's level shifter (Task
# 5d) -- the same part and land as gen_juicer_drive.py's four bridge-gate shifters, so no new
# BOM line; Package_TO_SOT_THT is already registered (Q1's TO-220).
FOOTPRINT_TO220 = "Package_TO_SOT_THT:TO-220-3_Vertical"    # IRF9540N (Q1) -- same TO-220
# hand-solderable family as hardware/part-selection.md Sec.6's own IRF510PBF (the drive's
# pass MOSFET), matching this project's global hand-solderability constraint.
FOOTPRINT_TO263_5 = "Package_TO_SOT_SMD:TO-263-5_TabPin3"   # TPS7A4501KTT's own stock
# Footprint property, confirmed present in this machine's installed
# Package_TO_SOT_SMD.pretty (both already registered project-wide, Task 4).
FOOTPRINT_SLIDE_DPDT = "Button_Switch_THT:SW_Slide-03_Wuerth-WS-SLTV_10x2.5x6.4_P2.54mm"
# Switch:SW_Slide_DPDT's own stock Footprint property -- a real Wuerth part.
FOOTPRINT_TVS = "Diode_SMD:Nexperia_DSN1608-2_1.6x0.8mm"    # PTVS5V0Z1USK's own stock Footprint
FOOTPRINT_FUSE = "Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder"  # same hand-solder
# discipline as every other footprint in this file; "Fuse" is a NEW fp-lib-table row (see
# build(), same well-precedented addition wl-sync's own gen_breakout_power.py needed for the
# identical reason: a polyfuse footprint with no home in any library Task 4 already registered).
FOOTPRINT_USB_C_6P = "Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal"
# A real, stock, power-only (no D+/D-) 6-position USB-C receptacle land -- matches the
# Connector:USB_C_Receptacle_PowerOnly_6P symbol's own 6-contact-plus-shield pinout exactly.
# "Connector_USB" is a NEW fp-lib-table row (see build()).
FOOTPRINT_JST_VH = "Connector_JST:JST_VH_B2P-VH_1x02_P3.96mm_Vertical"  # the pack connector's
# real footprint -- JST VH (3.96mm pitch, ~10A/contact class) rather than a plain 2.54mm
# header, because this 2-pin net (VCELL) carries the SAME current VBAT does downstream (the
# motor's ~1.3-2.6A pulsed draw), not just logic current. "Connector_JST" is a NEW
# fp-lib-table row (see build()) -- the ABD05 pigtail's own land is a CUSTOM footprint
# (hardware/lib/wl-juicer.pretty, Task 4), not this stock library, so Task 4 never added it.

# ---------------------------------------------------------------------------
# Layout grid -- every coordinate an exact multiple of 1.27mm (KiCad's schematic connection
# grid), same GRID() helper and reasoning as every sibling generator's own.
# ---------------------------------------------------------------------------
G = 1.27


def GRID(v: float) -> float:
    return round(round(v / G) * G, 2)


SAT_DX = GRID(38.1)   # satellite (divider/decoupling) horizontal offset from its own anchor
SAT_DY = GRID(20.32)  # satellite vertical offset / stacked-row spacing

# Stage anchor coordinates -- one (X, Y) per placed connector/switch/IC; every satellite
# passive (divider resistors, decoupling caps) sits at a fixed offset from its own stage's
# anchor via the helper functions below, matching every sibling generator's own convention.
#
# EVERY stage that uses place_tps7a4501() or reaches multiple SAT_DX/SAT_DY columns (i.e.
# anything with its own divider/decoupling network, not just a bare connector or a single
# unadorned FET) gets its OWN, fully private ROW -- Y values at least ROW_PITCH apart, never
# shared with any other such stage -- rather than trying to hand-verify that two different
# stages' own satellite reaches (anchor +/- up to 3*SAT_DX horizontally, +/- SAT_DY
# vertically) don't numerically collide. That hand-verification was tried first and missed
# a real one: X_U1 + 2*SAT_DX landed exactly on the first draft's own X_Q3 (both 304.8), and
# Y_U1 - SAT_DY landed exactly on that draft's own Y_Q3 - SAT_DY (both 0.0) -- two entirely
# different components' pins at an IDENTICAL coordinate, which this framework's own
# connectivity model (coincident points join, same as two labels sharing text) turned into a
# real short between +5V/Q3_GATE and GND/VBAT (kicad-cli sch erc's own multiple_net_names/
# pin_to_pin violations caught it). Row isolation makes the whole class of mistake
# impossible rather than merely re-checking this one instance harder.
ROW_PITCH = GRID(101.6)

# Row 1 (Y=20.32): pack, DPDT switch, VBAT-gating FET -- no divider networks, small reach.
X_J1, Y_J1 = GRID(20), GRID(20)          # J1: battery pack connector (JST VH)
X_SW1, Y_SW1 = GRID(76.2), GRID(20)      # SW1: DPDT slide switch
X_Q1, Y_Q1 = GRID(132.08), GRID(20)      # Q1: IRF9540N, VBAT-gating pass FET

# Row 2: VBAT's own bulk/HF bank -- private row (3 caps in a line, reaches to +2*SAT_DX).
Y_VBULK = GRID(1 * ROW_PITCH)
X_VBULK = GRID(20)

# Row 3: USB-C sink, CC pulldowns, VBUS-interlock FET, charger-module placeholder -- no
# divider networks, small reach.
Y_ROW3 = GRID(2 * ROW_PITCH)
X_J2, Y_J2 = GRID(20), Y_ROW3            # J2: USB-C receptacle, power-only
X_CC, Y_CC0 = GRID(60.96), Y_ROW3 + GRID(5.08)  # CC1/CC2 5.1k pulldowns (stacked rows)
X_Q2, Y_Q2 = GRID(96.52), Y_ROW3         # Q2: AO3401A, VBUS-interrupt FET
X_J3, Y_J3 = GRID(132.08), Y_ROW3        # J3: charger module placeholder (BOM-lock later)

# Row 4: U1 (+5V) -- private row (own divider + CIN/COUT, reaches -2*SAT_DX to +3*SAT_DX).
X_U1, Y_U1 = GRID(228.6), GRID(3 * ROW_PITCH)   # U1: TPS7A4501KTT -- VBAT -> +5V

# Row 5: U2 (+3V3) -- private row, same reasoning.
X_U2, Y_U2 = GRID(228.6), GRID(4 * ROW_PITCH)   # U2: TPS7A4501KTT -- VBAT -> +3V3

# Row 6: +5V_ABD chain -- private row. Q3/F1/D1/ABDCAP have no divider networks of their
# own; U3 does (same -2*SAT_DX..+3*SAT_DX reach as U1/U2) -- X columns spaced far enough
# apart (>=140mm centre-to-centre) that U3's own reach cannot touch its row-neighbours.
Y_ROW6 = GRID(5 * ROW_PITCH)
X_Q3, Y_Q3 = GRID(20), Y_ROW6            # Q3: AO3401A, QUIET-gated FET (VBAT -> LDO3 IN)
X_U3, Y_U3 = GRID(160), Y_ROW6           # U3: TPS7A4501KTT -- (Q3) -> +5V_ABD (pre-fuse)
X_F1, Y_F1 = GRID(340), Y_ROW6           # F1: polyfuse, +5V_ABD_PRE -> +5V_ABD
X_D1, Y_D1 = GRID(370), Y_ROW6 + GRID(17.78)  # D1: PTVS5V0Z1USK TVS, +5V_ABD -> GND
X_ABDCAP, Y_ABDCAP = GRID(390), Y_ROW6   # +5V_ABD's own post-fuse bulk + HF caps

# Row 7: VBAT_SENSE -- private row (small reach, R+C only).
Y_ROW7 = GRID(6 * ROW_PITCH)
X_SENSE, Y_SENSE = GRID(20), Y_ROW7

# Row 8: CHASSIS <-> GND single-point reference (Step 5): 1M ohm || 10nF, exactly once.
Y_ROW8 = GRID(7 * ROW_PITCH)
X_TIE, Y_TIE = GRID(20), Y_ROW8

# Row 9: PWR_FLAGs -- see build() for exactly which nets need one and why (derived from
# each real stock symbol's own pin ELECTRICAL TYPE, not assumed).
Y_PWRFLAG = GRID(8 * ROW_PITCH)
X_PWRFLAG0 = GRID(20)
PWRFLAG_DX = GRID(20.32)

# Rows 10+: on-sheet annotation text blocks (Sch.text() -- documentation only, no
# electrical meaning, so these cannot collide with anything electrical regardless of exact
# placement -- generous spacing here is only for human readability, not correctness).
X_NOTE = GRID(20)
Y_NOTE1 = GRID(9 * ROW_PITCH)               # Step 1: runtime derivation
Y_NOTE2 = GRID(10 * ROW_PITCH)               # Step 2: charger interlock (verbatim)
Y_NOTE3 = GRID(11 * ROW_PITCH)               # Step 3: no switching regulator (verbatim)
Y_NOTE4 = GRID(12 * ROW_PITCH)               # Step 4a: +5V LDO dropout budget
Y_NOTE5 = GRID(13 * ROW_PITCH)               # Step 4b: bulk-cap-does-nothing-for-sag + TH-001
Y_NOTE6 = GRID(14 * ROW_PITCH)               # Step 5: single-point-reference warning
Y_NOTE7 = GRID(15 * ROW_PITCH)               # Task 5c: +5V_ABD regulation point and ratings
Y_NOTE8 = GRID(16 * ROW_PITCH)               # Task 5d: Q3's gate drive
NOTE_DY = GRID(5.08)


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> None:
    """Place one multi-line documentation note -- Sch.text() forbids embedded newlines
    (kicad_sch.py's own module docstring), so a paragraph is one call per line, stacked at a
    fixed NOTE_DY row pitch, matching every sibling generator's own convention for this."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)


# ---------------------------------------------------------------------------
# Shared placement helpers -- duplicated rather than imported from wl-sync's own
# gen_breakout_power.py (kicad_sch.py, not another project's generator, is this project's
# shared machinery; see hardware/README.md's own convention on this, followed already by
# gen_juicer.py).
# ---------------------------------------------------------------------------


def two_pin(sch, libname, symname, ref_prefix, value, x, y, net1, net2, footprint=""):
    """Place a 2-pin part between two labelled nets. Same pattern as every sibling
    generator's own two_pin()."""
    ref = sch.next_ref(ref_prefix)
    pins = sch.place(libname, symname, ref, value, x, y, footprint=footprint)
    x1, y1 = pin_pos(x, y, pins["1"])
    sch.label(net1, x1, y1)
    x2, y2 = pin_pos(x, y, pins["2"])
    sch.label(net2, x2, y2)
    return ref


TPS7A4501_VREF = 1.21  # V -- TI's own product page for the TPS7A45 family states the
# adjustable variant's output range as "1.21V to 20V"; this is the ADJ pin's internal
# regulation setpoint (same role LM317's 1.25V or wl-sync's own TPS7A49-family 1.185V play
# for their own adjustable parts). Verified via ti.com, not assumed from a generic "close
# to 1.2V" family guess -- see task-5-report.md.
#
# TASK 5b -- 1.21 V IS THE TYPICAL, NOT THE RANGE. Re-read in TI's datasheet itself (SLVS720F,
# "REVISED NOVEMBER 2015", fetched from ti.com): Sec.7.5 Electrical Characteristics, p.5,
# VADJ row, TPS7A4501 -- 25 C row 1.197 / 1.21 / 1.222 V; "Full range" row (TJ = -40 to
# 125 C, VIN = 2.5-20 V, ILOAD = 1 mA-1.5 A) 1.174 MIN / 1.21 TYP / 1.246 MAX V. 1.21 V is the
# TYP of both rows and the figure in Sec.8.3.1's Eq.2, so it is the right number for a
# NOMINAL; every WORST-CASE figure in this file uses 1.174 / 1.246 instead (see
# _place_linear_rails()). The two numbers do not conflict -- one is a nominal, the other a
# limit -- they answer different questions.


def place_tps7a4501(sch, x, y, in_net, gnd_net, out_net, r1_val, r2_val, refs, sense_net=None,
                    cff_val="10nF", cout_vals=("10uF", "100nF")):
    """Place one TPS7A4501KTT (hardware/juicer/sym-lib-table's own stock Regulator_Linear
    entry, Task 4 -- NOT a custom symbol; unlike wl-sync's own TPS7A4901/TPS7A3001, which
    needed one) -- IN, GND, OUT to the given nets, SHDN tied directly to IN (always enabled;
    every instance on this sheet is gated further upstream by its own FET where gating is
    needed at all -- Q3 for U3 -- rather than by this pin, so no instance needs its SHDN
    pin driven independently). ADJ gets its own instance-scoped feedback net (f"{ref}_FB"),
    wired through an OUT->FB / FB->GND divider (r1_val / r2_val) plus a feed-forward cap
    from FB to OUT (10nF, across r1, unless sense_net/cff_val say otherwise -- Task 5c,
    below) -- same transient-response reasoning as wl-sync's own fb_divider()
    docstring gives for its analogous TPS7A49-family usage. CIN (10uF + 100nF, at the IN
    pin) and COUT (10uF + 100nF, at the OUT pin) are placed here too, both referenced to
    gnd_net -- TI's own TPS7A45 datasheet stability/transient-response guidance (same class
    of requirement as every adjustable LDO in this family), not merely decorative.

    TASK 5c -- `sense_net`, `cff_val` and `cout_vals`, all used by U3 only. `sense_net`
    (default: out_net) is where the TOP resistor's top lands: the net the loop regulates at DC.
    U3 sets it to +5V_ABD, the load side of its polyfuse, so F1's drop is inside the loop. The
    feed-forward cap is NOT moved with it: it stays across ADJ and out_net, U3's own OUT pin,
    so the loop above a few tens of hertz still closes at the pin, where TI wants the output
    capacitor (SLVS720F Sec.11.1 item 4). Moving both -- the literal reading -- puts
    F1 x C(+5V_ABD), a pole at 1.9-26 kHz, inside a loop that crosses over near 0.36 MHz (TI
    Figure 34 as measured at Task 5c fix round 1, scaled to U3's divider; 0.18-0.72 MHz
    swept): phase margin <= 18-45 deg even if TI's internal loop were an ideal integrator, and
    in hardware/spice/abd_rail_loop.cir's generic model +25.4/+18.9/+7.9/-0.7 deg at R_F1
    0.6/1/3/8.5 ohm, down to -18.3 deg at twice the crossover -- signed: negative is unstable.
    `cff_val` sets that cap; U3's is 1 uF, which makes R1*Cff a soft start (see
    _place_sensor_rail()). `cout_vals` carries U3's output-cap ratings into their Value
    strings (>= 16 V, because with F1 tripped U3's pin reaches ~VBAT). U1/U2 keep the defaults,
    unchanged.

    r1_val is the TOP resistor (OUT->ADJ), r2_val the BOTTOM (ADJ->GND). TI's own letters
    are the other way round (SLVS720F Figure 30, p.14: TI's R2 runs OUT->ADJ, TI's R1 runs
    ADJ->GND), so TI's "R1 should be less than 4.17 kOhm" (Sec.8.3.1, p.13) is a limit on
    THIS function's r2_val, and TI's Eq.1 term "IADJ x R2" is IADJ times THIS function's
    r1_val. tests/test_ldo_feedback.py identifies top and bottom from the sheet's own nets,
    not from either set of letters, and holds every instance to that limit (Task 5b).

    Real part: TI TPS7A4501KTT, TO-263-5, Vin abs max 20V (comfortably above VBAT's 8.4V
    with margin for charger-adjacent transients), 1.5A rated, PMOS-pass ("Low-Noise
    Fast-Transient-Response... LDO", its own stock-symbol Description property -- a
    precision, low-output-noise topology, the same general class as wl-sync's own
    TPS7A49/TPS7A30 family, NOT a bipolar three-terminal part). Dropout: this file's own
    dropout budget (the +5V note in _place_annotations()) uses 0.30V, design spec Sec.5.4's
    own figure. TASK 5b FIX ROUND 1 -- what bounds that 0.30V is TI's datasheet, not the
    product page's "300mV at 1.5A" headline, which is a 25C TYPICAL: SLVS720F Sec.7.5, p.6,
    VDO row, "Full range" MAX is 0.06V at 1mA, 0.13V at 100mA, 0.250V at 500mA and 0.450V
    at 1.5A (25C: 0.300 typ / 0.350 max at 1.5A). So 0.30V is NOT an upper bound at the full
    rated 1.5A; it is one at every load these rails draw (<=100mA -- the whole board's
    logic budget is ~0.5W, NOTE1, and the ABD05 is 60mA max), because a PMOS-pass LDO's
    dropout shrinks with load current (Rds(on) x Iload), unlike the bipolar/Darlington-pass
    topology wl-shook's own Task 4 plan flagged as a trap for exactly this "run a big part at light
    load" reasoning ("That pass-device architecture has a base-drive-related dropout floor
    that does not shrink toward zero at light load the way a MOSFET-pass LDO's does" --
    read directly from wl-shook/docs/superpowers/plans/2026-08-13-wl-shook.md before relying
    on the distinction here, per this repo's own CLAUDE.md rule).
    """
    ref = sch.next_ref("U")
    pins = sch.place("Regulator_Linear", "TPS7A4501KTT", ref, "TPS7A4501KTT", x, y, footprint=FOOTPRINT_TO263_5)
    fb_net = f"{ref}_FB"
    for num, net in (("2", in_net), ("3", gnd_net), ("4", out_net), ("1", in_net)):
        px, py = pin_pos(x, y, pins[num])
        sch.label(net, px, py)
    px, py = pin_pos(x, y, pins["5"])  # ADJ
    sch.label(fb_net, px, py)

    top_net = out_net if sense_net is None else sense_net
    r1 = two_pin(sch, "Device", "R", "R", r1_val, x - 2 * SAT_DX, y - SAT_DY, top_net, fb_net, footprint=FOOTPRINT_R)
    r2 = two_pin(sch, "Device", "R", "R", r2_val, x - 2 * SAT_DX, y, fb_net, gnd_net, footprint=FOOTPRINT_R)
    cff = two_pin(sch, "Device", "C", "C", cff_val, x - SAT_DX, y - SAT_DY, fb_net, out_net, footprint=FOOTPRINT_C_SMALL)
    cin_bulk = two_pin(sch, "Device", "C", "C", "10uF", x, y + SAT_DY, in_net, gnd_net, footprint=FOOTPRINT_C_BULK)
    cin_hf = two_pin(sch, "Device", "C", "C", "100nF", x + SAT_DX, y + SAT_DY, in_net, gnd_net, footprint=FOOTPRINT_C_SMALL)
    cout_bulk = two_pin(sch, "Device", "C", "C", cout_vals[0], x + 2 * SAT_DX, y - SAT_DY, out_net, gnd_net, footprint=FOOTPRINT_C_BULK)
    cout_hf = two_pin(sch, "Device", "C", "C", cout_vals[1], x + 3 * SAT_DX, y - SAT_DY, out_net, gnd_net, footprint=FOOTPRINT_C_SMALL)

    refs.setdefault("ldo", []).append(ref)
    refs.setdefault("ldo_divider_r", []).extend([r1, r2])
    refs.setdefault("ldo_cap", []).extend([cff, cin_bulk, cin_hf, cout_bulk, cout_hf])
    return ref, fb_net


def _place_pack_and_switch(sch, refs):
    """Step 1: the pack, its connector, the DPDT power switch, and the high-current FET the
    switch's first pole actually drives.

    J1 (Connector_Generic:Conn_01x02, FOOTPRINT_JST_VH): the 2S2P protected pack's own
    2-terminal output (VCELL, GND) -- a BMS-protected pack presents charge and discharge
    through the SAME two terminals (design spec Sec.7.4; brief Step 1), so this one
    connector is both the "plug in the pack" point and, downstream through J3/Q2 (Step 2),
    the charge-input point. JST VH (3.96mm pitch, ~10A/contact class), not a plain 2.54mm
    header: VCELL carries the SAME current VBAT does further downstream (the motor's
    ~1.3-2.6A pulsed draw, design spec Sec.5.4's own 1.34A-step simulation), not merely
    logic current.

    SW1 (Switch:SW_Slide_DPDT, a real Wuerth WS-SLTV part per its own stock Footprint
    property): "DPDT: one pole gates VBAT, the second drives SW_CHG_INH" (brief Step 1).
    Pin map read directly off the installed symbol (kicad_sch.py's own extract_symbol()/
    unit_pins(), not assumed): pins 1/2/3 = pole 1's throw-A / common / throw-C; pins 4/5/6
    = pole 2's throw-A / common / throw-C (the pole-2 pins are drawn mirrored, at rot=180,
    but the LETTER is what ties a throw position across both poles -- pin1's "A" and pin4's
    "A" make contact simultaneously, one mechanical actuator moving both poles together;
    confirmed against the symbol's own geometry, not assumed from pin numbering).

    POLE 1 (VBAT path) does NOT carry VBAT's real current directly -- see Q1's own
    docstring below for why. It instead carries only Q1's gate-drive: common (pin2) is
    PWR_SW; throw-A (pin1, "RUN") ties PWR_SW to GND; throw-C (pin3, "CHG/OFF") ties
    PWR_SW to VCELL.

    POLE 2 (SW_CHG_INH) is unchanged from a direct read of the brief: common (pin5) is
    SW_CHG_INH; throw-A (pin4, "RUN") ties it to VBUS_RAW (Q2's own source -- Vgs=0, OFF,
    charging inhibited); throw-C (pin6, "CHG/OFF") ties it to GND (Q2 ON, charging
    permitted). See _place_charger_interlock() for Q2 itself.

    Both poles' "RUN" and "CHG/OFF" positions are the SAME mechanical position (one
    actuator): in RUN, PWR_SW=GND (Q1 ON, board powered) AND SW_CHG_INH=VBUS_RAW (Q2 OFF,
    charging blocked) simultaneously -- exactly the mutual exclusivity Step 2's own
    annotation states. In CHG/OFF, PWR_SW=VCELL (Q1 OFF, board unpowered -- the box cannot
    run while charging) AND SW_CHG_INH=GND (Q2 ON, charging permitted) simultaneously.

    No pull-up is added on PWR_SW or SW_CHG_INH: both switch positions are break-before-
    make/make-before-break CONTACTS, not open-collector-style signals, so each resting
    position already defines its own node solidly (a real gap exists only during the
    momentary act of switching, not in either resting state) -- unlike Q3's gate
    (_place_sensor_rail()), whose pull-up to VBAT is the OFF half of its level shifter (Task
    5d).

    Q1 (IRF9540N, TO-220, -23A/-100V/117mOhm per its own stock Description property):
    carries VCELL->VBAT's real current (the whole board's load, dominated by the motor's
    ~1.3-2.6A pulsed draw), gated by PWR_SW. Source=VCELL, Drain=VBAT, Gate=PWR_SW. This
    is NOT the brief's own literal words ("one pole gates VBAT") wired the naive way
    (routing VBAT's real current through the switch's own small slide contacts) -- that
    naive reading repeats, at HIGHER current, the exact defect wl-shook's own Task 4 plan
    corrected for its charge-path FET after finding it the hard way: "routing 500mA through
    a DPDT rated for a few hundred mA would trade one problem for another... The FET
    carries the... current while the switch pole carries only gate current" (read directly
    from wl-shook/docs/superpowers/plans/2026-08-13-wl-shook.md, per CLAUDE.md's own rule,
    before adopting this topology here). A small Wuerth slide switch's own contact rating is
    nowhere near this board's real ~2.6A peak; IRF9540N's is, by more than 8x.

    VCELL and PWR_SW are both real nets, deliberately not contract nets (brief Step 1;
    PWR_SW is this file's own addition, needed by the FET-based topology above, and stays
    exactly as local as VCELL/SW_CHG_INH by the same construction -- no other sheet has any
    reason to reference either name).
    """
    j1_ref = sch.next_ref("J")
    j1_pins = sch.place(
        "Connector_Generic", "Conn_01x02", j1_ref, "Battery pack (2S2P Li-ion, protected/BMS)",
        X_J1, Y_J1, footprint=FOOTPRINT_JST_VH,
    )
    x, y = pin_pos(X_J1, Y_J1, j1_pins["1"])
    sch.label("VCELL", x, y)
    x, y = pin_pos(X_J1, Y_J1, j1_pins["2"])
    sch.label("GND", x, y)

    sw1_ref = sch.next_ref("SW")
    sw1_pins = sch.place("Switch", "SW_Slide_DPDT", sw1_ref, "SW_Slide_DPDT", X_SW1, Y_SW1, footprint=FOOTPRINT_SLIDE_DPDT)
    sw1_map = {"1": "GND", "2": "PWR_SW", "3": "VCELL", "4": "VBUS_RAW", "5": "SW_CHG_INH", "6": "GND"}
    for num, net in sw1_map.items():
        x, y = pin_pos(X_SW1, Y_SW1, sw1_pins[num])
        sch.label(net, x, y)

    q1_ref = sch.next_ref("Q")
    q1_pins = sch.place("Transistor_FET", "IRF9540N", q1_ref, "IRF9540N", X_Q1, Y_Q1, footprint=FOOTPRINT_TO220)
    q1_map = {"1": "PWR_SW", "2": "VBAT", "3": "VCELL"}  # G, D, S
    for num, net in q1_map.items():
        x, y = pin_pos(X_Q1, Y_Q1, q1_pins[num])
        sch.label(net, x, y)

    # VBAT's own bulk MLCC bank (TH-001, design spec Sec.7.5): "Bulk MLCC on VBAT rated
    # >=25V, or polymer bulk with C0G for HF." Two Murata GRM32-series-class 22uF/25V X7R
    # parts (1210 case -- one size up from 0805, needed to fit a useful capacitance at this
    # voltage rating) for bulk, plus one 100nF C0G/NP0 part for HF/1us-edge decoupling (C0G
    # dielectric specifically because it does NOT exhibit meaningful DC-bias capacitance
    # loss at all, unlike X7R -- TH-001's own "or... C0G for HF" alternative, used here
    # ALONGSIDE the >=25V X7R bulk rather than instead of it).
    #
    # DERATING FIGURE ACTUALLY USED (not the 22uF nominal value): at VBAT's own worst-case
    # 8.4V bias, a 1210-case X7R part sits at 8.4/25 = 33.6% of its rated voltage. Published
    # general X7R-in-1210-case DC-bias behaviour (checked live this session; the specific
    # adopted MPN's own Murata SimSurfing curve was not retrievable and should be confirmed
    # at BOM lock) puts capacitance retention in roughly the 80-85% band at this voltage
    # fraction -- this file uses ~85% (~18.7uF effective per part, ~37uF combined) as the
    # number actually budgeted against, not 44uF nominal. This derating is NOT what fights
    # the dose sag (see the Step 4 annotation: SPICE shows 134mV at 100uF-2200uF alike,
    # because the 200ms flat-top is far longer than any practical RC here) -- it matters
    # only for how much real HF/edge decoupling this bank actually provides.
    c_bulk1 = two_pin(sch, "Device", "C", "C", "22uF 25V X7R (GRM32-class, ~85% retained at 8.4V)", X_VBULK, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_BULK_HV)
    c_bulk2 = two_pin(sch, "Device", "C", "C", "22uF 25V X7R (GRM32-class, ~85% retained at 8.4V)", X_VBULK + SAT_DX, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_BULK_HV)
    c_hf = two_pin(sch, "Device", "C", "C", "100nF C0G/NP0 50V", X_VBULK + 2 * SAT_DX, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_SMALL)

    refs["j1"] = j1_ref
    refs["sw1"] = sw1_ref
    refs["q1"] = q1_ref
    refs["vbat_bulk"] = [c_bulk1, c_bulk2, c_hf]


def _place_charger_interlock(sch, refs):
    """Step 2: USB-C sink, the CC pulldowns, and the VBUS interlock.

    J2 (Connector:USB_C_Receptacle_PowerOnly_6P, a real stock symbol -- power-only, no D+/
    D-): pin map read directly off the installed symbol (kicad_sch.py's own extract_symbol()/
    unit_pins()), not assumed -- A9/B9 = VBUS (both, tied together), A12/B12 = GND (both,
    tied together), A5 = CC1, B5 = CC2, SH = SHIELD. VBUS's two pins and GND's two pins are
    genuinely typed "passive" on this symbol (checked directly, not assumed from the net
    name) -- see build()'s own power_flag() reasoning for why this matters.

    SHIELD ties to CHASSIS, not GND -- the connector's own metal shell is enclosure-side
    hardware, the same "coax shields bonded... at the point of entry" treatment design spec
    Sec.7.2 gives every other externally-facing shield on this board. Tying it to GND
    instead would be a SECOND GND<->CHASSIS path, exactly the ground loop Step 5's own
    annotation warns against -- so this is not a free choice, it follows directly from the
    single-point-reference rule Step 5 states.

    5.1k CC pulldowns (brief Step 2, verbatim value) on CC1 and CC2, to GND: the standard
    USB-C "sink, default 5V, no PD negotiation" advertisement -- deliberately no CC-handling
    IC, since default/no-PD is exactly what this design wants (brief: "no PD negotiation").

    Q2 (AO3401A, SOT-23, -4.0A/-30V per its own stock Description property): the VBUS
    interlock FET itself. Source=VBUS_RAW, Drain=VBUS_GATED, Gate=SW_CHG_INH (driven
    directly by SW1's own pole 2 -- see _place_pack_and_switch()) -- "gate VBUS, not the
    charger's CE pin" (brief Step 2, and wl-shook's own documented reason, verified against
    wl-shook/docs/superpowers/plans/2026-08-13-wl-shook.md before writing this: requiring an
    externally-driven CE "disqualified both mainstream hand-solderable candidates... and
    drove the design onto a single-source part"). No series gate resistor here (unlike Q3,
    _place_sensor_rail(), whose 100k sets its turn-on slew) -- SW_CHG_INH is a slow,
    mechanically-switched signal, not a fast digital edge, so there is no ringing/EMI concern
    a series resistor would address.

    J3 (Connector_Generic:Conn_01x03) is a PLACEHOLDER for the charger module itself, not a
    specific real part -- deliberately. Plain 5V USB-C with no PD cannot directly CV/CC-
    charge an 8.4V-max 2S pack (a boost stage is structurally required somewhere), so the
    real charger IC is necessarily a step-up part; picking the exact MPN is a BOM-lock
    decision (hardware/part-selection.md's own scope ruling: "Ordering, quoting, stock and
    lead time are explicitly out of scope" for this class of task) genuinely independent of
    the interlock this sheet is responsible for -- VBUS is gated UPSTREAM of the charger
    (brief Step 2), so the interlock's correctness does not depend on which charger
    eventually populates J3. Pin map (this file's own choice, stated once at the
    placement site, same convention every generic connector in this file uses): pin1 =
    VBUS_GATED (module's own power input), pin2 = GND, pin3 = CHG_OUT (module's own charge
    output, landing on VCELL -- the same two-terminal pack interface J1 already uses, since
    a protected pack is charged and discharged through the same terminals).

    Annotate (brief Step 2, verbatim -- independently verified against
    wl-shook/docs/interface-note.md before writing it here, per CLAUDE.md's own rule: that
    document states plainly that a plugged-in USB cable "bonds the analog reference to
    mains earth... even with charging inhibited by the power switch, because that interlock
    cuts charge current" and that wl-shook shipped "no electrical interlock standing behind"
    its own checklist-line-plus-LED mitigation -- both claims hold up against the source).
    """
    j2_ref = sch.next_ref("J")
    j2_pins = sch.place(
        "Connector", "USB_C_Receptacle_PowerOnly_6P", j2_ref, "USB-C sink (power only, no PD)",
        X_J2, Y_J2, footprint=FOOTPRINT_USB_C_6P,
    )
    # A9/B9 (both VBUS_RAW) and A12/B12 (both GND) are the stock symbol's own redundant,
    # stacked-at-one-point contacts (USB-C's real connector has two physical pins per
    # function for cable-orientation independence; the schematic symbol draws both at the
    # same (x,y)) -- so their labels land on identical coordinates, same net both times. Not
    # a repeat of the Q1/U1 coordinate-collision bug fix-round-1 found (that was two
    # DIFFERENT nets on one point); confirmed harmless here since it is one net, twice.
    j2_map = {"A9": "VBUS_RAW", "B9": "VBUS_RAW", "A12": "GND", "B12": "GND", "A5": "CC1", "B5": "CC2", "SH": "CHASSIS"}
    for num, net in j2_map.items():
        x, y = pin_pos(X_J2, Y_J2, j2_pins[num])
        sch.label(net, x, y)

    cc1 = two_pin(sch, "Device", "R", "R", "5.1k", X_CC, Y_CC0, "CC1", "GND", footprint=FOOTPRINT_R)
    cc2 = two_pin(sch, "Device", "R", "R", "5.1k", X_CC, Y_CC0 + SAT_DY, "CC2", "GND", footprint=FOOTPRINT_R)

    q2_ref = sch.next_ref("Q")
    q2_pins = sch.place("Transistor_FET", "AO3401A", q2_ref, "AO3401A", X_Q2, Y_Q2, footprint=FOOTPRINT_SOT23)
    q2_map = {"1": "SW_CHG_INH", "2": "VBUS_RAW", "3": "VBUS_GATED"}  # G, S, D
    for num, net in q2_map.items():
        x, y = pin_pos(X_Q2, Y_Q2, q2_pins[num])
        sch.label(net, x, y)

    j3_ref = sch.next_ref("J")
    j3_pins = sch.place(
        "Connector_Generic", "Conn_01x03", j3_ref,
        "Charger module (boost-capable Li-ion charger, BOM-locked later)",
        X_J3, Y_J3, footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    )
    j3_map = {"1": "VBUS_GATED", "2": "GND", "3": "VCELL"}
    for num, net in j3_map.items():
        x, y = pin_pos(X_J3, Y_J3, j3_pins[num])
        sch.label(net, x, y)

    refs["j2"] = j2_ref
    refs["cc_pulldown"] = [cc1, cc2]
    refs["q2"] = q2_ref
    refs["j3"] = j3_ref


def _place_linear_rails(sch, refs):
    """Step 3: +5V and +3V3, each its own TPS7A4501KTT off VBAT -- never cascaded off each
    other, and (see _place_sensor_rail()'s own docstring) not the source for +5V_ABD either.

    U1 (+5V): R1=12.7k (top), R2=4.02k (bottom) -> nominal Vout = 1.21 * (1 + 12.7/4.02) =
    5.033V (+0.65%, E96 rounding -- same acceptance band wl-sync's own fb_divider() call
    sites use). Budgeted for the 74HC logic this board's other sheets place (Tasks 6-8) and
    the rotor encoder -- a modest load, well inside TPS7A4501's own 1.5A rating; see
    build()'s own dropout-budget annotation for the worst-case-input-voltage analysis this
    rail actually needs to survive.

    U2 (+3V3): R1=6.98k (top), R2=4.02k (bottom) -> nominal Vout = 1.21 * (1 + 6.98/4.02) =
    3.311V (+0.33%). Carries only the supervisor (brief Step 3) -- light, low-single-digit-mA
    load, so its own dropout margin at any VBAT this board considers valid is large by
    construction and is not separately worked through the way +5V's is (brief's own
    emphasis is squarely on +5V, per its dropout-under-a-dose framing).

    TASK 5b -- WHY THE BOTTOM RESISTOR IS 4.02k AND NOT 10.0k. Task 5 built these as
    31.6k/10.0k and 17.4k/10.0k from `Vout = VADJ*(1 + R1/R2)` alone. TI's own Equation 1
    (SLVS720F Sec.8.3.1, Figure 30 / Eq.1, p.14) has a second term: in this file's letters,
    `Vout = VADJ*(1 + R1/R2) + IADJ*R1` -- the ADJ pin's bias current flows INTO the pin
    (Sec.7.5 footnote 9, p.6) through the top resistor and lifts the output by its drop. TI:
    "The value of R1 should be less than 4.17 kOhm to minimize errors in the output voltage
    caused by the ADJ pin bias current" (Sec.8.3.1, p.13) -- TI's R1 is THIS file's R2, the
    bottom resistor (see place_tps7a4501()). 10.0k was over twice that. 4.02k is under it,
    and each top resistor is the E96 value that keeps its rail's ratio (3.159 for 3.160;
    1.736 for 1.740), so neither nominal moves by more than 4.5mV. Divider current is
    VADJ/R2: 121uA -> 301uA per rail.

    WORST CASE, every tolerance at its own extreme in the unfavourable direction at once.
    VADJ from Sec.7.5's VADJ row, "Full range" column: 1.174 / 1.246V. IADJ from Sec.7.5's
    IADJ row: 3 TYP / 7 MAX uA -- in a 25C row ONLY; TI tabulates no full-range IADJ, so
    7uA is used here as a full-range stand-in, the conservative reading and a choice this
    file makes, not a TI guarantee. TI gives no IADJ minimum; its direction (into the pin)
    means it can only raise Vout, so the LOW corner takes IADJ = 0. Resistors 1% (E96).
    Line and load regulation are already inside the VADJ full-range row, whose own
    conditions span VIN 2.5-20V and ILOAD 1mA-1.5A.
      +5V  HIGH: 1.246*(1 + 12.827k/3.980k) = 5.262V, + 7uA*12.827k = 90mV -> 5.352V
           LOW:  1.174*(1 + 12.573k/4.060k)                             -> 4.810V
      +3V3 HIGH: 1.246*(1 +  7.050k/3.980k) = 3.453V, + 7uA* 7.050k = 49mV -> 3.503V
           LOW:  1.174*(1 +  6.910k/4.060k)                             -> 3.172V
    Before Task 5b the same model gave +5V 4.810-5.486V (IADJ term 223mV) and +3V3
    3.176-3.581V (IADJ term 123mV). The LOW corners carry no IADJ term, so keeping the
    ratios kept them (4.810V both times; 3.176 -> 3.172V from E96 rounding); only the HIGH
    side moved.

    WHAT THOSE NUMBERS ARE CHECKED AGAINST, and two caveats carried here rather than
    dropped:
      - +5V feeds the AMT112S encoder (on sequencer.kicad_sch). Same Sky's NEMA11-AMT112S
        combo sheet (rev 1.03, p.2, "AMT112S ENCODER / ELECTRICAL") and its AMT11 series
        sheet (rev 1.11, p.1, "ELECTRICAL") both give power supply VDD 4.5 MIN / 5 TYP /
        5.5 MAX V and nothing else -- ONE table, no separate absolute-maximum tier the way
        TI and ST publish one. Calling 5.5V an "absolute" ceiling claims more rigor than
        the document has; it is the only number Same Sky publishes, and treating it as the
        ceiling is the conservative call. HIGH margin: 14mV before, 148mV now. LOW margin
        against 4.5V: about 310mV, unchanged to 1mV (310.4 -> 309.5mV).
      - +3V3 feeds the STM32G030. ST's DS12991 has two DIFFERENT tables with different
        purposes, and conflating them produced a false alarm on this very finding once:
        Sec.5.3.1 Table 21 "General operating conditions", VDD/VDDA 2.0-3.6V, is the line to
        design within; Sec.5.2 Table 18 "Voltage characteristics" (absolute maximum
        ratings), VDD -0.3 to 4.0V, is where the part is damaged. Before Task 5b, 3.581V
        was never a damage risk (419mV under 4.0V) -- it sat 19mV inside the 3.6V
        operating ceiling. Now: 98mV inside 3.6V, 498mV under 4.0V. (ST figures read from
        DS12991 Rev 6, June 2025, via a distributor mirror -- st.com would not complete a
        fetch, as for every earlier task here.)

    WHAT IT COSTS: +180uA per rail, drawn from VBAT through each LDO's pass device. U1 and
    U2 run whenever SW1 is in RUN (their SHDN pins are tied to IN); U3 runs whenever QUIET
    lets Q3 conduct -- everything but the dose+guard window. All three together: 540uA,
    ~4.0mW at a 7.4V pack -- ~0.2% of the ~1.9W average draw in this sheet's own runtime
    note, ~3 minutes off its ~27h runtime figure. For scale, TI's own GND-pin current at
    zero load is 1mA typ per LDO (Sec.7.5, IGND row). TASK 5c then moved U3 alone to a
    3.36k/1.07k 0.1% divider (_place_sensor_rail()): U3's share is 1.131mA, +0.830mA more,
    ~6.1mW at 7.4V -- ~0.3% of the average, ~5 more minutes of runtime.
    """
    u1_ref, _ = place_tps7a4501(sch, X_U1, Y_U1, "VBAT", "GND", "+5V", "12.7k", "4.02k", refs)
    u2_ref, _ = place_tps7a4501(sch, X_U2, Y_U2, "VBAT", "GND", "+3V3", "6.98k", "4.02k", refs)
    refs["u1_5v"] = u1_ref
    refs["u2_3v3"] = u2_ref


def _place_sensor_rail(sch, refs):
    """Step 4: +5V_ABD -- the gated, filtered air-sensor rail.

    SOURCED FROM VBAT, NOT CASCADED OFF +5V -- a judgment call, made explicitly rather than
    silently, and worth recording why. Brief Step 3's own words ("+5V carries the 74HC
    logic and, when fitted, the air sensor's 60mA") read, on a first pass, like +5V_ABD's
    LDO should take +5V as its own input. That reading was tried and rejected: the sensor
    wants +5.0V +-0.2V, and cascading a second LDO off an already-~5.0V rail leaves that
    second LDO almost no headroom under completely ordinary conditions (input approx
    output), not merely under the dose-sag/BMS-cutoff corner Step 4 is actually worried
    about -- a fragile topology for no real benefit. Feeding U3 directly from VBAT (6.0-
    8.4V even at the BMS floor design spec Sec.5.4 now requires, see build()'s own dropout
    annotation) gives 1-3.4V of headroom instead of a few hundred mV, and is no less consistent with
    "every logic rail is an LDO [off VBAT]" (Step 3's own framing, and design spec Sec.5's
    "every logic rail is an LDO"). This also means QUIET-gating the sensor rail protects it
    from more than just the 5kHz-modulation coupling problem Sec.6.2 names: VBAT's own
    134mV dose-sag (Sec.5.4) never reaches +5V_ABD at all, because QUIET gates the sensor
    OFF for exactly the window that sag occurs in. Flagged here for review -- cheap to
    revisit if a future task's own measurement disagrees.

    Q3 (AO3401A, SOT-23): Source=VBAT, Drain=LDO3_IN (a local node, this LDO instance's own
    input), Gate=Q3_GATE. QUIET HIGH (the dose and its ~50ms guard) turns it OFF; QUIET LOW
    turns it ON. The rail's default is OFF (design spec Sec.6.2.1: "The box powers up in
    FAULT... until explicitly armed").
    AN UNPOWERED ABD05 READS LOW -- "LIQUID" -- NOT AIR (corrected at Task 5d fix round 1; this
    docstring said "reads as air"). ABD_OUT's fail-safe 10k pull-up goes to +5V_ABD itself
    (sensors sheet, NOTE3), so whenever Q3 cuts the rail -- every dose plus its ~50ms guard,
    since Task 5d -- the pull-up is dead and ABD_OUT reads LOW, sensor fitted or absent. With a
    fitted sensor and PA8 (UART TX) idling HIGH, ABD-IN's stated 10k pull-up back-powers
    +5V_ABD to ~1.0V (0.23mA into R9+R10's 4.43k and ABD_OUT's 10k + 80k divider path), and
    PA3 sits at ~0.5V, under VIL 0.99V. If
    ABD-IN also clamps to the sensor's own supply (SONOTEC does not publish its input stage),
    the rail sits near 2.7V and PA3 near 1.4V: UNDEFINED, still not a dependable "air". UNTIL
    the supervisor firmware design's goal 7 lands (a one-way QUIET tap so firmware holds the
    last valid reading, plus the ABD_OUT pull-up moved to an always-on rail), the supervisor
    can read "liquid" from an unpowered sensor. The unpowered ABD05's pins need a measurement
    on a real sensor, which Task 5d's report and review ask Task 16 to make.

    Q3'S GATE DRIVE -- TASK 5d. Through Task 5c, QUIET (U25 pin 11, an SN74HC32 on +5V, the
    sequencer sheet) drove Q3_GATE through 1k against a 100k pull-up to VBAT. That cannot turn
    off a P-FET whose source is at VBAT: QUIET HIGH held the gate near 5V, so Vgs was -1.0 to
    -3.4V over VBAT 6.0-8.4V against AOS's VGS(th) of -0.5/-0.9/-1.3V (AO3401A Rev 3.1, p.2).
    Q3 never turned off and +5V_ABD was never quieted -- the trap gen_juicer_drive.py's
    _place_phase_driver() documents for its own P-FETs. tests/test_q3_gate_drive.py solves
    the drawn gate network and failed on that sheet: Vgs -1.58V at VBAT 6.0V and -3.95V at
    8.4V with the HC32's VOH at its 4.4V floor; and with +5V absent Q3 was fully ON.
    THE FIX REUSES THE DRIVE SHEET'S SHIFTER -- a 2N3904 whose collector node is pulled to
    VBAT and feeds the gate through its own series resistor -- with one inversion in front,
    so QUIET keeps its meaning (HIGH = quiet = Q3 OFF):
      QUIET -> U52 unit 5 (74HCT04, a spare; sensors sheet) -> QUIET_N -> 47k ->
      2N3904 (emitter GND) -> Q3_GATE_DRV, pulled to VBAT by R8 (100k) -> R7 (100k) -> Q3_GATE.
    - QUIET HIGH: QUIET_N LOW, the NPN off, Q3_GATE = VBAT less leakage (ICEX <= 50nA x R8
      plus IGSS <= 100nA x (R7 + R8) = 25mV): Vgs ~0, OFF at every VBAT.
    - QUIET LOW: the NPN saturates (Ib >= 75uA from the HCT04's 4.4V VOH floor through 47k,
      against Ic = VBAT/R8 <= 85uA; hFE >= 40 at 0.1mA, onsemi 2N3904 Rev 3 (October 2024)
      p.2, the active 2N3904BU's own sheet: forced beta ~1,
      ~35x overdrive). Q3_GATE ~0.08V, Vgs -5.9 to -8.3V: past -4.5V, where AOS guarantees
      RDS(ON) < 60mOhm, and inside the +/-12V absolute maximum.
    - +5V ABSENT (U1 still ramping, or failed): AT DC, the inverter cannot source, the NPN
      stays off and Q3 stays OFF -- the safe default Task 5 added R8 for. On Task 5c's sheet
      the same state put QUIET at 0V and turned Q3 fully ON. AT POWER-ON IT IS NOT YET TRUE:
      a fast VBAT rise (2-20us through Q1 into the bank) leaves Q3's gate behind, held back
      through R8 + R7 = 200k against Ciss, and Q3 conducts for tens of us -- ~1.5A peak (1.41-
      1.55A), LDO3_IN ~3V, +5V_ABD under 1V (0.94-0.99V); a 200us rise gives 46mA and no output,
      a 2ms rise nothing (ngspice, VBAT 8.4V, C19 22uF, R_F1 8.5 ohm, QUIET_N held LOW; Task 5d
      review). Harmless: no overshoot, ~6% of AOS's 27A IDM and below every per-dose restart's
      3.2-5.9A, the sensor's supply never nears its range, and the box powers up in FAULT.
    R7 SETS THE TURN-ON SLEW (it was a 1k damper). Q3 now really switches, so U3 restarts
    after every dose, and each restart connects VBAT to C15/C16 (10.1uF, near 0V after the
    >=250ms off). With an AO3401A model fitted to AOS's Qg/Ciss/Crss/RDS(on) and a 60uF VBAT
    bank behind 0.25 ohm (hardware/spice/abd_rail_startup.cir), at VBAT 8.4V: R7 = 1k peaks at
    54A -- AOS's IDM is 27A -- and dips VBAT 1.1V; 10k peaks at 22A; 100k lets the gate fall
    through Q3's Miller plateau at ~VBAT/100k, and the GATE block (VBAT 6.0/8.4V x VGS(th)
    -0.5/-1.3V) reads 3.2-5.9A, under half of IDM, with VBAT dipping to 5.46V from 6.0V and
    to 7.62V from 8.4V for tens of us.
    TIMING AGAINST QUIET'S WINDOW (GATE block): Q3 is off (Vgs above -0.5V) 0.68-0.94ms after
    QUIET rises, and +5V_ABD is below 4.5V 0.98-1.83ms after it, so the sensor runs that long
    into each dose. Q3 is on (Vgs past -2.5V) 72-111us after QUIET falls, and +5V_ABD settles
    to 10mV 18.3-22.0ms later (C14's soft start). Both edges are small beside the ~50ms guard
    and the 200ms shortest dose. The restart begins when the guard ENDS, so its ~20ms of
    settling falls in the gap before the next dose, not inside the guard; at the 4 doses/s
    maximum that gap can be shorter than the guard's own tolerance, and the rail may get only
    a few ms (the bench's 1ms and 5ms windows show no overshoot when it does).
    DISSIPATION: R8 holds VBAT whenever the NPN is on, i.e. whenever the rail runs:
    8.4V^2 / 99k = 0.71mW at VBAT max (1% low), 0.7% of an 0603's 100mW. Static cost while
    the rail runs: R8's <= 85uA from VBAT plus the NPN's ~90uA of base current from +5V --
    ~1.3mW at 7.4V, ~0.07% of the ~1.9W average draw, about a minute of the ~27h runtime.

    U3 (TPS7A4501KTT): IN=LDO3_IN, OUT=+5V_ABD_PRE (a local, pre-fuse node: U3's own pin, its
    output capacitors C17/C18 and F1's upstream end). Its divider is NOT U1's any more -- see
    the next paragraph.

    CLOSED AT TASK 5c (Option A, Jake's decision 2026-11-07): THE ABD05's OWN +-0.2V.
    SONOTEC's sheet (Rev 4.7L, 2024-01-30, p.2 "Operating voltage" and p.4 "+5 VDC") asks for
    "+5 +- 0.2 VDC, maximum ripple 100 mV" -- 4.80-5.20V -- at "Current consumption Max. 60
    mA". Under Task 5b (12.7k/4.02k at 1%, sensed at U3's pin) the fully-stacked corners were
    4.810-5.352V, 152mV over, and F1's drop came off the low side unbudgeted: TI's VADJ
    full-range spread (1.174-1.246V) plus a 1% ratio tolerance is wider than the window at
    any ratio. Task 5c closes it with two changes, and keeps a third thing where it was:
      1. 0.1% E192 thin-film resistors, U3 only: R1 (top) = 3.36k, R2 (bottom) = 1.07k, both
         +-0.1%, <= +-25ppm/C, one series so the TCRs track. Bottom 1.07k < TI's 4.17k.
      2. R1's top senses +5V_ABD, the LOAD side of F1 (place_tps7a4501()'s sense_net), so
         F1's drop is inside the loop and U3 regulates the sensor's own feed.
      3. The feed-forward cap stays across ADJ and U3's OUT pin -- the AC loop closes at
         the pin -- and grows from 10nF to 1uF so that R1*Cff = 3.36ms is a SOFT START.
    Corners (TI SLVS720F Eq.1, VADJ full range 1.174/1.246V, IADJ 0/7uA, resistors +-0.1%):
      at the sense point (+5V_ABD): LOW 4.853V, HIGH 5.190V; nominal 5.010V (ratio only),
      ~5.020V typical with IADJ's 3uA.
      at the SENSOR'S PIN, after J8 and the pigtail TRIMMED TO <= 0.5m (Jake's decision,
      Task 5c fix round 3, tightened from fix round 2's 0.65m without asking SONOTEC -- the
      build requirement is in gen_juicer_sensors.py _place_abd05()): HIGH taken with no drop
      (5.190V, +10.0mV under 5.20V) and LOW less a 42.0mV allowance (4.811V, +11.2mV over
      4.80V) -- at AWG32, the thinnest gauge the cable is taken to have, with the conductor
      at 40C. (AWG30 at 0.5m: 29.1mV, 4.824V, +24.1mV. At 0.65m AWG32 held by only 0.8mV.)
      The allowance: 2 x 0.5m x 0.538 ohm/m (AWG32 at 20C) x 1.0786 (40C) = 0.580 ohm, plus
      the mated J8 contact pair (2 x 20mOhm) and 80mOhm of board copper for the +5V_ABD and
      GND returns, all at 60mA. TEMPERATURE BASIS, used throughout: lab ambient 25 +-15C, so
      conductors and resistors at up to 40C; copper +0.393%/C from its 20C table value.
      THE GAUGE IS NOT PUBLISHED. SONOTEC gives "connecting cable approx. Ø3" (Rev 4.7L p.5,
      both drawings), which bounds only the THICK side: DigiKey's 4-conductor foil-shielded
      cables run 4.09-4.83mm OD at AWG26, 3.91-5.87 at AWG28, 3.61 at AWG30 and 3.40 at AWG32,
      all with ~0.74-0.81mm jackets (Task 5c fix round 1), so a 3mm cable is AWG30-32 or
      thinner, with a thinner jacket. At AWG34 (0.856 ohm/m) even a 0.5m pigtail misses by
      9.4mV (4.791V) -- it needs <= 0.415m; untrimmed at AWG32 (1m) it misses by 24mV. At
      0.5m/AWG32, 1.07k/3.36k is still the best E192 pair at any bottom from 0.5k to 2k, and
      it is balanced (+11.2/+10.0mV; the next with a ~1k bottom, 1.02k/3.20k, is +7.8/+14.7),
      so the pair stays. Because AWG34 would still break the window, design spec Sec.12 keeps
      a resistance check -- on the OFFCUT the trim produces: 2 x installed length x the
      offcut's measured ohm/m (4-wire, 20-25C) <= 0.71 ohm, which at the 0.5m maximum is
      ohm/m <= 0.71. The 0.71 is set by the DIVIDER, not by the trim: its whole LOW-side
      budget at 60mA (0.887 ohm), less J8 and copper (0.12), divided by 1.0786 for a 40C
      conductor. AWG32 at 0.5m uses 0.538 ohm of it (76%); AWG34 at 0.5m (0.856) fails. The
      same offcut also decides the J8 crimp: JST XH contacts are rated only to AWG30 (see
      gen_juicer_sensors.py _place_abd05()). ("Best" maximises the smaller of the two
      margins; the decision asked for an "about 1k" bottom, 0.9-1.1k.) Resistor TCR is not in the corners: +-25ppm/C over the same +-15C moves the ratio
      <=0.075%, <=2.9mV out.
      LAYOUT: R1's top must be a Kelvin trace to J8 pin 1 (sensors sheet), and R2's bottom
      returns to U3's GND -- the allowance above assumes exactly that. With that Kelvin tap
      the +5V_ABD copper is inside U3's loop, so the allowance's 80mOhm of board copper is
      all available to the GND return (J8 pin 2 -> U3 GND), and design spec Sec.12's
      per-board check subtracts it as such (fix round 4, re-review N3): one basis, no
      separate layout limit beyond the 80mOhm the allowance already assumes.
    Stability: hardware/spice/abd_rail_loop.cir (GENERIC LDO model calibrated to TI Figure
    34's measured 43-46mV dip and 10.6us edge -- TI's PSpice model is encrypted, its TINA
    model has no loop): SIGNED phase margin +65.7 to +88.6 deg over F1 0.6-8.5 ohm, C19
    4.7-22uF, crossover x0.5/x1/x2 about the calibrated point, sensor present or absent. The
    literal "move the divider and its 10nF cap after F1" control reads +25.4/+18.9/+7.9/
    -0.7 deg at the calibrated point (R_F1 0.6/1/3/8.5 ohm) and down to -18.3 deg at x2:
    unstable.
    Start-up and per-dose restart (abd_rail_startup.cir, QUIET gating U3 off for >=250ms per
    dose and on for as little as 1ms; since Task 5d with Q3 driven through the gate network
    above, not an ideal switch): no overshoot on +5V_ABD at any F1 resistance or C19;
    settles to 10mV in 18.3-22.0ms (1uF). The same file's THR block puts the overshoot
    threshold between 0.10uF (0.17-0.32V over) and 0.22uF (none) at the worst corner (C19
    22uF, F1 8.5 ohm), so 1uF keeps >=2x after X7R DC-bias loss. With 10nF its NEG block
    puts 5.73-6.28V on the sensor's feed (6.34V with Task 5c's idealised 2us switch) -- all
    of it below D1's 6.4V minimum breakdown
    (DigiKey parametrics for D1's own orderable, PTVS5V0Z1USKYL), so D1 would not have
    clamped it.
    A sensor load step is recovered, not left: a 30mA step dips +5V_ABD by ~30mA x R_F1
    (39/85/226mV at 1.35/3/8.5 ohm; the STEP block) and the DC path restores it within
    4.7-11.2ms. (Before Task 5c that drop was permanent.)
    Dropout: U3's own pin now sits ABOVE the sense point by 60mA x R_F1 -- up to 5.190 +
    0.51 = 5.70V at the HIGH die corner with a hot 8.5-ohm F1. TI's full-range VDO at 100mA
    is 0.13V, so U3 needs 5.83V; the 6.00V BMS floor less Q3's 5mV leaves +165mV (+31mV if a
    134mV dose sag were present, which QUIET is meant to exclude). Where dropout could occur
    the die is at its HIGH corner, so dropout pulls +5V_ABD down from 5.19V, never below
    4.80V.
    RATINGS THAT ARE NOW REQUIREMENTS (Task 11's BOM lock): with F1 tripped or +5V_ABD
    shorted the loop saturates and drives +5V_ABD_PRE to LDO3_IN - VDO, up to ~8.4V (TI
    SLVS720F VDO 0.06V at 1mA; abd_rail_startup.cir TRIP block: 8.39V). So C17 (10uF), C18
    (100nF) and C14 (1uF, PRE-to-ADJ) must be rated >= 16V X7R -- they saw <=5.35V before --
    and all three carry it in their Value strings ("... 16V X7R"); F1's PPTC
    must have Vmax >= 15V (a tripped PPTC now holds ~VBAT, not ~5V; Bourns MF-NSMF012/016
    are 30V, but MF-NSMF035/075/110 are 6V and are excluded). U3's OUT is rated -20..20V and
    its ADJ sees at most 8.4V x 1.07/(1.07+3.36) = 2.0V statically.
    RECORDED EDGE CASE, NOT HANDLED: with F1 tripped C14 holds ~8.4V from PRE to ADJ. Q3
    turning off then pulls ADJ to about -1.6V as PRE decays (abd_rail_startup.cir TRIP block,
    gated at -7V by abd_rail_check.py), inside TI's -7V. But a
    hard short of +5V_ABD_PRE to GND in that state would step ADJ to about -8.4V, past
    SLVS720F Sec.7.1's -7V, with only C14's ESR to limit the clamp current (Sec.8.3.5 asks
    for < 5mA). That is two faults deep (a tripped F1 AND a shorted C17/C18 or PRE trace);
    a Schottky from GND to ADJ would clamp it, and it is left to Jake whether that part is
    worth adding.
    Cost: divider current 1.21/1.07k = 1.131mA (0.301mA before), +0.830mA while U3 runs,
    ~6.1mW at 7.4V -- ~0.3% of the ~1.9W average draw, ~5 minutes of the ~27h runtime.

    F1 (polyfuse, +5V_ABD_PRE -> +5V_ABD): "There is no fuse in the sensor. The maximum
    current must be rated to 200mA!" (design spec Sec.6.4, quoting the ABD05's own
    datasheet) -- U3's own internal current limit is nowhere near this (a 1.5A-rated part's
    limit sits far above 200mA), so an explicit series PPTC is required, not optional. A
    150mA-hold-class 1206 PPTC is specified generically (value string, not a specific real
    MPN) -- comfortably under the sensor's own 200mA ceiling with margin for tolerance/
    temperature derating, and comfortably above its ~60mA normal draw (~2.5x) -- consistent
    with hardware/part-selection.md's own scope ruling that a specific orderable part number
    is a BOM-lock decision, same PROVISIONAL-value treatment Task 4 gave PumpMotor_4W_Keyed/
    Encoder_5W_Keyed's own un-sourced dimensions (widened from a 4-way land at Task 9c,
    when the encoder's index channel became load-bearing -- the PROVISIONAL ruling on
    those dimensions is unchanged). TASK 5c adds two BOM-lock constraints: Vmax >= 15V
    (tripped, it now holds ~VBAT -- see above), and its resistance range is covered by the
    U3 testbenches only over 0.6-8.5 ohm (Bourns MF-NSMF Rmin..R1max). The Value string now
    carries the Vmax requirement. At 0.16A hold -- the standard 1206 class nearest the
    sheet's "150mA" -- DigiKey stocked on 2026-11-07: Bel 0ZCJ0016FF2E 311,909 (48V),
    Littelfuse nanoSMDC016F-2 39,933 (48V), Eaton PTS120630V016 36,707 (30V), Yageo
    SMD1206B016TF 16,462 (30V); Bourns MF-NSMF016 is 0.70-6.0 ohm, inside the covered range,
    and derates to 0.11A at 70C (Bourns p.3), still above the 60mA draw.

    D1 (PTVS5V0Z1USK, cathode(K)->+5V_ABD, anode(A)->GND): "Protect the lines of power supply
    against overvoltage!" (same datasheet quote). Cathode on the rail, anode on the return --
    the standard unidirectional-TVS orientation for a positive rail, so the device sits
    reverse-biased (blocking) in normal operation and only avalanches above its rated standoff
    voltage (FIX ROUND 1: this was wired backwards in the first commit -- anode on the rail,
    cathode on GND, which forward-biases it continuously instead; caught by review, since both
    pins are "passive"-typed and invisible to ERC -- see the placement site's own comment).
    A 5V0-standoff part is the closest match in this family to the rail's own 5.0-5.2V normal
    range (no 6V0 exists in the installed PTVS sub-family checked) -- standard practice for a
    5V rail (a TVS's own leakage at just above standoff is small, not a regulation-region
    concern the way a zener's would be), but flagged as a judgment call pending the sensor's
    own real absolute-max rating, not given in the design spec, at BOM lock.

    Bulk (10uF) + HF (100nF) decoupling on +5V_ABD itself, AFTER F1 -- closest to the
    eventual sensor connector (placed on Task 9's own sheet, per that sheet's own
    "Consumes: +5V_ABD" interface -- this sheet's job is the rail, not the connector; see
    hardware/lib/wl-juicer.kicad_sym's own ABD05_Pigtail_5W, Task 4, which Task 9 will
    place) -- where the sensor's own <100mV ripple spec is actually measured, matching U3's
    own separate, upstream (pre-fuse) COUT which exists for the LDO's own loop stability, a
    genuinely distinct requirement from the sensor's own ripple budget. TASK 5c: C19 now
    sits on U3's sense node, so F1 x C19 is a pole the loop sees at low frequency; both
    committed testbenches sweep C19 at 4.7/10/22uF (X7R DC-bias loss and the sensor's own
    input capacitance, which SONOTEC does not publish).
    """
    q3_ref = sch.next_ref("Q")
    q3_pins = sch.place("Transistor_FET", "AO3401A", q3_ref, "AO3401A", X_Q3, Y_Q3, footprint=FOOTPRINT_SOT23)
    q3_map = {"1": "Q3_GATE", "2": "VBAT", "3": "LDO3_IN"}  # G, S, D
    for num, net in q3_map.items():
        x, y = pin_pos(X_Q3, Y_Q3, q3_pins[num])
        sch.label(net, x, y)
    # TASK 5d: R7 (was 1k from QUIET) is the series gate resistor from the shifter's collector
    # node, and R8 (was on Q3_GATE) pulls that node to VBAT -- the drive sheet's arrangement.
    r_gate = two_pin(sch, "Device", "R", "R", "100k", X_Q3 - SAT_DX, Y_Q3 - SAT_DY, "Q3_GATE_DRV", "Q3_GATE", footprint=FOOTPRINT_R)
    r_pullup = two_pin(sch, "Device", "R", "R", "100k", X_Q3, Y_Q3 - SAT_DY, "Q3_GATE_DRV", "VBAT", footprint=FOOTPRINT_R)

    # TASK 5c (Option A): 0.1% E192 divider sensing +5V_ABD after F1; Cff stays at U3's pin and
    # becomes the 1uF soft start. Ratings in the value strings are minimums for BOM lock.
    u3_ref, _ = place_tps7a4501(sch, X_U3, Y_U3, "LDO3_IN", "GND", "+5V_ABD_PRE",
                                "3.36k 0.1% 25ppm", "1.07k 0.1% 25ppm", refs,
                                sense_net="+5V_ABD", cff_val="1uF 16V X7R",
                                cout_vals=("10uF 16V X7R", "100nF 16V X7R"))

    # TASK 5d: Q3's level shifter -- placed AFTER U3 so the divider keeps R9/R10 and its caps
    # C14-C18 (the spec, NOTE7 and the SPICE benches name them). 2N3904 in TO-92, Q_NPN_EBC:
    # onsemi 2N3904 Rev 3 (October 2024; the active 2N3904BU's sheet, fetched through the
    # kicad-happy DigiKey skill) p.1 gives pin 1 EMITTER, 2 BASE, 3 COLLECTOR, the symbol's own order.
    q_shift = sch.next_ref("Q")
    qs_pins = sch.place("Transistor_BJT", "Q_NPN_EBC", q_shift, "2N3904",
                        X_Q3 + SAT_DX, Y_Q3 + SAT_DY, footprint=FOOTPRINT_TO92,
                        extra_props={"Description": "VBAT-referenced inverting level shifter "
                                                     "for Q3's gate -- see _place_sensor_rail()"})
    for num, net in {"1": "GND", "2": "Q3_SHIFT_BASE", "3": "Q3_GATE_DRV"}.items():
        x, y = pin_pos(X_Q3 + SAT_DX, Y_Q3 + SAT_DY, qs_pins[num])
        sch.label(net, x, y)
    r_base = two_pin(sch, "Device", "R", "R", "47k", X_Q3 + SAT_DX, Y_Q3 + 2 * SAT_DY,
                     "QUIET_N", "Q3_SHIFT_BASE", footprint=FOOTPRINT_R)

    f1 = two_pin(sch, "Device", "Polyfuse", "F", "150mA hold, Vmax>=15V (1206 PPTC class, MPN BOM-locked later)", X_F1, Y_F1, "+5V_ABD_PRE", "+5V_ABD", footprint=FOOTPRINT_FUSE)
    # FIX ROUND 1 -- Critical, caught by review: this TVS was wired backwards (anode on the
    # rail, cathode on GND), which forward-biases it continuously rather than holding it
    # reverse-biased/blocking until an overvoltage event. A unidirectional TVS protecting a
    # positive rail needs its CATHODE on the rail and ANODE on the return, so that VBAT-side
    # potential (higher) sits at the cathode and GND (lower) at the anode -- reverse bias in
    # normal operation, avalanche-and-clamp only above its rated standoff voltage. Both pins
    # are "passive"-typed on this symbol, so ERC has no basis to catch a reversed diode -- the
    # bug is only visible by checking the part's electrical FUNCTION against its net
    # assignment, not by anything net-topology-based. See task-5-report.md's fix-round-1
    # section for the full pin-by-pin audit this finding triggered across every polarised
    # part on this sheet (P-FETs' S/D, the LDOs' IN/OUT, this TVS -- the only one wrong).
    d1 = sch.next_ref("D")
    d1_pins = sch.place("Diode", "PTVS5V0Z1USK", d1, "PTVS5V0Z1USK", X_D1, Y_D1, footprint=FOOTPRINT_TVS)
    x, y = pin_pos(X_D1, Y_D1, d1_pins["1"])  # K (cathode) -- the rail
    sch.label("+5V_ABD", x, y)
    x, y = pin_pos(X_D1, Y_D1, d1_pins["2"])  # A (anode) -- the return
    sch.label("GND", x, y)

    c_bulk = two_pin(sch, "Device", "C", "C", "10uF", X_ABDCAP, Y_ABDCAP, "+5V_ABD", "GND", footprint=FOOTPRINT_C_BULK)
    c_hf = two_pin(sch, "Device", "C", "C", "100nF", X_ABDCAP + SAT_DX, Y_ABDCAP, "+5V_ABD", "GND", footprint=FOOTPRINT_C_SMALL)

    refs["q3"] = q3_ref
    refs["q3_gate_r"] = [r_gate, r_pullup]
    refs["q3_shifter_q"] = q_shift
    refs["q3_shifter_base_r"] = r_base
    refs["u3_5v_abd"] = u3_ref
    refs["abd_fuse"] = f1
    refs["abd_tvs"] = d1
    refs["abd_cap"] = [c_bulk, c_hf]


def _place_vbat_sense_and_chassis_ref(sch, refs):
    """Step 5's own CHASSIS<->GND reference, plus VBAT_SENSE -- grouped in one function since
    both are small, single-purpose additions with no other stage to belong to.

    VBAT_SENSE (contract net; Task 9's own brief: "VBAT_SENSE divider into the supervisor's
    ADC" -- the DIVIDER itself is Task 9's own component, built on its own sheet, not here).
    This sheet's job is to hand Task 9 a PROTECTED tap of VBAT, not a pre-scaled voltage:
    a 10k series resistor (fault-current limiting -- a short on this net, which travels to
    a different sheet, is capped at VBAT/10k <= ~0.84mA rather than loading VBAT directly)
    plus a 100nF filter cap to GND (a simple RC low-pass, ~159Hz corner -- battery voltage is
    a slowly-varying quantity, so this only rejects motor/switching noise, never the signal
    of interest). 10k is small against any plausible high-impedance ADC divider Task 9 might
    build (typically >=100k total, to keep quiescent drain low over long idle periods), so it
    perturbs that future divider's own ratio by well under 10% -- an interface note for
    whoever builds Task 9, not a promise this file can enforce.

    CHASSIS<->GND (Step 5, verbatim ask): 1M ohm || 10nF, placed as two ordinary parts (NOT
    a NetTie -- a NetTie means "these are actually the same net, kept nominally separate
    for bookkeeping", which is wl-sync's own AGND/DGND situation, not this one; GND and
    CHASSIS here are genuinely different potentials joined through a real, finite-impedance
    bridge, which is exactly what R+C in parallel between two independently-labelled nets
    already models with no extra part needed).
    """
    r_sense = two_pin(sch, "Device", "R", "R", "10k", X_SENSE, Y_SENSE, "VBAT", "VBAT_SENSE", footprint=FOOTPRINT_R)
    c_sense = two_pin(sch, "Device", "C", "C", "100nF", X_SENSE + SAT_DX, Y_SENSE, "VBAT_SENSE", "GND", footprint=FOOTPRINT_C_SMALL)

    r_tie = two_pin(sch, "Device", "R", "R", "1M", X_TIE, Y_TIE, "GND", "CHASSIS", footprint=FOOTPRINT_R)
    c_tie = two_pin(sch, "Device", "C", "C", "10nF", X_TIE + SAT_DX, Y_TIE, "GND", "CHASSIS", footprint=FOOTPRINT_C_SMALL)

    refs["vbat_sense"] = [r_sense, c_sense]
    refs["chassis_ref"] = [r_tie, c_tie]


def _place_annotations(sch):
    """Every `Sch.text()` note the brief asks for, in the same order as the steps that ask
    for them. Two blocks (charger interlock, no-switching-regulator) are VERBATIM quotes
    from the brief -- reproduced exactly, wrapped only at existing clause boundaries, not
    paraphrased. Both were independently checked against wl-shook's own source documents
    before being committed here (see _place_charger_interlock()'s and this project's
    CLAUDE.md's own "before you write a claim about another repository" rule); both hold up.
    """
    note_block(sch, [
        "RUNTIME (worst case, design spec Sec.7.4):",
        "5000 rewards / 4h at 2 doses each = 10000 doses x 200ms = 2000s motor-on time.",
        "Motor duty = 2000s / 14400s session = 13.9%.",
        "Average power = ~1.4W motor + ~0.5W logic = ~1.9W average.",
        "Energy per worst-case session = ~1.9W x 4h = ~7.6Wh.",
        "Pack = 2S2P Li-ion, ~7Ah, ~52Wh, protected/BMS.",
        "Runtime = ~52Wh / 1.9W = ~27h -- about 6-7 worst-case sessions between charges.",
    ], X_NOTE, Y_NOTE1)

    note_block(sch, [
        "VBUS to the charger is interrupted by the power switch. But the interlock that matters is",
        "mechanical: a sliding cover plate exposes the charge jack or permits RUN, never both. Cutting",
        "charge current does not cut the galvanic path — wl-shook documented exactly this failure and",
        "settled for a checklist line. This board does not.",
    ], X_NOTE, Y_NOTE2)

    note_block(sch, [
        "No switching regulator anywhere on this board. The motor runs from VBAT through linear",
        "current sources; every logic rail is an LDO. The charger is the only switcher and it cannot run",
        "while the box is in RUN.",
    ], X_NOTE, Y_NOTE3)

    note_block(sch, [
        "+5V LDO DROPOUT BUDGET -- design spec Sec.5.4's own governing inequality, stated in full",
        "(not as a headroom figure -- a headroom-only table is what dropped this term the first time):",
        "  V_pack_cutoff - 134mV (dose sag) >= 5.00V + V_dropout",
        "Dose sag = 134mV = 1.34A x ~100mOhm pack+wiring resistance (Sec.5.4's own SPICE figure).",
        "Sec.5.4 REQUIRES the pack's BMS cut off at >=3.00V/cell (6.00V pack) -- a procurement",
        "constraint this sheet's own review caused the spec to state, not an assumption carried here:",
        "2.75V/cell clears only +66mV ('not a margin' per spec); 2.50V/cell collapses the rail outright.",
        "Worst-case LDO input: 6.00V - 0.134V = 5.866V (pack-cutoff minus the dose sag).",
        "U1 (TPS7A4501; U3's own case is NOTE7): budgeted at 0.30V, spec Sec.5.4's column. What bounds it is TI's",
        "full-range VDO at these rails' load (<=100mA): 0.13V MAX at 100mA (SLVS720F Sec.7.5 p.6).",
        "NOT the 1.5A figure (0.30V typ, 0.45V full-range max): a PMOS pass's dropout shrinks with",
        "load, unlike a bipolar-pass part's base-drive dropout floor -- see place_tps7a4501().",
        "5.866V >= 5.00V + 0.30V (5.30V required): satisfied, +566mV to spare -- matches spec Sec.5.4's",
        "own table exactly, even at the required BMS floor during a simultaneous dose.",
        "A 7805-class part (~2V dropout, per brief) fails well before that: even at the spec's own",
        "6.4V 'empty' point, a dose sags it to 6.27V, and 6.27V < 5.00V + 2.0V (7.00V required) -- out",
        "of regulation only while a reward is being delivered, the worst possible failure signature.",
    ], X_NOTE, Y_NOTE4)

    note_block(sch, [
        "VBAT bulk capacitance does NOT fight the dose sag -- SPICE (Sec.5.4) shows 134mV at every",
        "value from 100uF to 2200uF, because a 200ms flat-top is far longer than any practical RC.",
        "The sag is purely I x R_pack. Bulk capacitance here is for the 1us gate edges and HF",
        "decoupling only.",
        "",
        "TH-001 (design spec Sec.7.5): VBAT runs 6.4-8.4V; a 16V X7R at 8.4V loses most of its",
        "capacitance. This board uses >=25V-rated X7R (1210 case) for bulk instead. Derating figure",
        "actually used: at 8.4V (33.6% of the 25V rating), general published X7R-in-1210-case DC-bias",
        "behaviour puts retention at roughly 80-85% -- ~18.7uF effective per 22uF part, not 22uF",
        "nominal. C0G/NP0 (no meaningful DC-bias loss at any voltage) is used for the separate HF cap.",
    ], X_NOTE, Y_NOTE5)

    note_block(sch, [
        "CHASSIS is the enclosure. Internal GND floats relative to it and is referenced at EXACTLY",
        "ONE POINT, here, through 1M ohm || 10nF (R/C above). This is the ONLY GND<->CHASSIS",
        "connection anywhere on this board -- a second one is a ground loop, and a netlist reads as",
        "connected either way, so nothing downstream would catch it. Any other sheet's shield/earth",
        "bond must land on CHASSIS, never directly on GND.",
    ], X_NOTE, Y_NOTE6)

    # TASK 5c -- the requirements Task 11's BOM lock must carry, on the sheet itself.
    note_block(sch, [
        "+5V_ABD: U3 REGULATES THE SENSOR'S FEED, AFTER F1 (Task 5c, Option A). See _place_sensor_rail().",
        "R9 (top, 3.36k) senses +5V_ABD on F1's load side; R10 (bottom, 1.07k). Both 0.1% E192 thin film,",
        "<=25ppm/C, one series. C14 (1uF) stays from U3's OUT pin to ADJ: the AC loop closes at the pin,",
        "and R9 x C14 = 3.4ms is a soft start (TPS7A4501 has none, and cannot sink).",
        "Corners (VADJ 1.174-1.246V, IADJ 0-7uA, 0.1%): 4.853-5.190V at +5V_ABD, nominal 5.010V. At the",
        "ABD05's pin: the pigtail MUST be trimmed to <= 0.5m (build requirement: sensors sheet NOTE8). At",
        "AWG32 and a 40C conductor it costs 42.0mV with J8 and copper at 60mA: 4.811V, +11.2mV over 4.80V.",
        "AWG34 would miss (it needs <= 0.415m), so the trim's offcut is measured: 2 x L x ohm/m <= 0.71 ohm.",
        "LAYOUT: R9's top is a Kelvin trace to J8 pin 1 (sensors sheet); R10 returns to U3's own GND.",
        "Evidence: hardware/spice/abd_rail_loop.cir + abd_rail_startup.cir (GENERIC LDO calibrated to TI",
        "Fig.34): signed PM +65.7..+88.6 deg over F1 0.6-8.5 ohm, C19 4.7-22uF; no overshoot at any restart.",
        "RATINGS FOR BOM LOCK: with F1 tripped the loop drives +5V_ABD_PRE to ~VBAT (8.4V), so C14, C17 and",
        "C18 must be >= 16V X7R (their Values say so), and F1's PPTC Vmax >= 15V (6V-rated PPTCs excluded).",
        "U3's pin sits up to 60mA x R_F1 above +5V_ABD (<=5.70V): +165mV of headroom at the 6.00V BMS floor.",
        "OPEN, two faults deep: F1 tripped AND +5V_ABD_PRE shorted would step ADJ to ~-8.4V (TI abs max -7V).",
    ], X_NOTE, Y_NOTE7)

    # TASK 5d -- Q3's gate drive. See _place_sensor_rail().
    note_block(sch, [
        "Q3'S GATE DRIVE (Task 5d). QUIET is 5V logic and Q3's source is VBAT, so QUIET cannot drive Q3's gate",
        "itself: through Task 5c it held Vgs at -1.0..-3.4V and Q3 never turned off. Now: QUIET -> a spare 74HCT04",
        "unit on the sensors sheet (U52 unit 5 at Task 5d) -> QUIET_N -> R11 47k -> Q4 2N3904 (E to GND) ->",
        "Q3_GATE_DRV, pulled to VBAT by R8 100k -> R7 100k -> Q3's gate. The drive sheet's shifter, with one inversion",
        "in front so QUIET keeps its meaning. QUIET HIGH: Q4 off, Vgs ~0, Q3 OFF. QUIET LOW: Q4 saturated, gate ~0.08V,",
        "Vgs -5.9..-8.3V (AO3401A RDS(on) < 60mOhm from -4.5V; abs max +/-12V). +5V absent: Q4 off, Q3 OFF (at DC;",
        "a fast VBAT rise at power-on couples Q3 on for tens of us, ~1.5A, +5V_ABD < 1V: harmless, see _place_sensor_rail()).",
        "R7 SETS Q3's TURN-ON: each restart charges C15/C16 from VBAT; 3.2-5.9A at 100k (AOS IDM 27A), 54A at 1k.",
        "Q3 off 0.68-0.94ms after QUIET rises (+5V_ABD < 4.5V by 1.83ms); on 72-111us after it falls, settled ~20ms",
        "later. R8 dissipates 0.71mW at 8.4V. Evidence: tests/test_q3_gate_drive.py (DC, solved from these sheets)",
        "and hardware/spice/abd_rail_startup.cir's GATE block (VBAT 6.0/8.4V x VGS(th) -0.5/-1.3V).",
        "WITH Q3 OFF THE ABD05 IS UNPOWERED AND ABD_OUT READS LOW = LIQUID, NOT AIR (fitted or absent): its pull-up is",
        "on +5V_ABD. If ABD-IN clamps to the sensor's supply, PA3 may sit near 1.4V: undefined. Until the supervisor",
        "firmware design's goal 7 lands (QUIET tap + always-on ABD_OUT pull-up), the supervisor can read 'liquid' here.",
    ], X_NOTE, Y_NOTE8)


def build() -> tuple[Sch, dict]:
    """Returns (sch, refs) -- same role-name-to-refdes convention every sibling generator's
    own build() uses.

    `sch` is constructed with an explicit `instance_path_prefix`, read off the REAL,
    already-committed juicer.kicad_sch (this file's own parent sheet), exactly as
    gen_breakout_power.py does for its own parent -- see kicad_sch.py's Sch class docstring
    and find_sheet_instance_path() for why a child sheet must not fall back to Sch's own
    hierarchy-root default.
    """
    juicer_text = JUICER_ROOT_SCH.read_text()
    juicer_root_uuid = find_root_uuid(juicer_text)
    instance_path = find_sheet_instance_path(juicer_text, juicer_root_uuid, POWER_SHEETFILE)

    sch = Sch(project="juicer", instance_path_prefix=instance_path)
    refs: dict = {}

    _place_pack_and_switch(sch, refs)
    _place_charger_interlock(sch, refs)
    _place_linear_rails(sch, refs)
    _place_sensor_rail(sch, refs)
    _place_vbat_sense_and_chassis_ref(sch, refs)
    _place_annotations(sch)

    # PWR_FLAGs -- derived from each real stock symbol's own pin ELECTRICAL TYPE (checked
    # directly via kicad_sch.py's own extract_symbol()/unit_pins(), not assumed), following
    # kicad_sch.py's own power_flag() rule: only a net with a power_in-typed pin somewhere on
    # it, and no power_out-typed pin anywhere on it, needs one.
    #   VBAT: Q1.Drain (passive) plus U1/U2's own IN pins, which ARE power_in-typed on
    #     TPS7A4501KTT -- no power_out anywhere on VBAT -- flagged.
    #   GND: every LDO's own GND pin is power_in-typed on this symbol (checked directly,
    #     not assumed to be "passive" the way a plain ground return often is) -- no
    #     power_out anywhere on GND -- flagged.
    #   +5V_ABD: U3's own power_out OUT pin drives +5V_ABD_PRE, a DIFFERENT net name --
    #     F1 (the polyfuse)'s pins are passive, so nothing power_out-typed sits on the final,
    #     post-fuse "+5V_ABD" net itself. Same situation gen_breakout_power.py's own
    #     ISO_P15_FILT/ISO_N15_FILT already document: a filter/fuse's whole job is to make
    #     the downstream node a different net from the upstream one, so the downstream net
    #     needs its own flag even though it is genuinely driven.
    #   LDO3_IN: the SAME situation as +5V_ABD, one step upstream -- Q3's own Drain pin
    #     (passive, not power_out) is the only thing driving it, and U3's own IN pin on it
    #     IS power_in-typed. Missed in the first pass (reasoned through +5V_ABD/F1 but not
    #     LDO3_IN/Q3, which is the identical pattern one node earlier) and found the honest
    #     way -- a real `kicad-cli sch erc` run reported it, not anticipated up front. Fixed
    #     here rather than left for a reviewer to catch, and left in this comment so the
    #     pattern ("a FET's drain, or a fuse/filter's downstream side, is never power_out-
    #     typed -- the node after it still needs its own flag") is visible for Tasks 6-9.
    #   +5V, +3V3: U1/U2's own OUT pins ARE power_out-typed -- already driven, no flag (and
    #     flagging them anyway would trip ERC's OWN "two power outputs on one net" rule
    #     instead of satisfying anything, per kicad_sch.py's own power_flag() docstring).
    #   VCELL, VBUS_RAW, VBUS_GATED, CHASSIS: every pin checked on each of these is
    #     passive-typed (connector pins, switch contacts, FET source/drain, R/C) -- no
    #     power_in pin anywhere on any of them, so ERC's power_pin_not_driven rule has
    #     nothing to fire on regardless of a flag -- none added. Verified empirically
    #     against the real `kicad-cli sch erc` run (the same run that found the LDO3_IN gap
    #     above), not merely reasoned here -- see task-5-report.md.
    sch.power_flag("VBAT", GRID(X_PWRFLAG0), GRID(Y_PWRFLAG))
    sch.power_flag("GND", GRID(X_PWRFLAG0 + PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("+5V_ABD", GRID(X_PWRFLAG0 + 2 * PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("LDO3_IN", GRID(X_PWRFLAG0 + 3 * PWRFLAG_DX), GRID(Y_PWRFLAG))

    return sch, refs


_GLOBAL_LABEL_RE = re.compile(r'\(global_label "([^"]+)"')


def self_check(rendered: str) -> None:
    """FIX ROUND 1 -- Minor, coordinator's own call: confirms every CONTRACT_NETS entry
    actually appears as a genuine `(global_label "...")` in the RENDERED output, before
    main() writes it to disk. `assert len(CONTRACT_NETS) == 7` (module scope) checks only
    the cardinality of the declared set, never that the generator's own output agrees with
    it -- exactly the "a typo here fails there, far from its cause" risk the brief itself
    names, and until now nothing in-repo caught it short of shelling out to
    `kicad-cli sch export netlist` by hand.

    Added HERE, not deferred to Task 10, on purpose: this is the SAME class of check
    `gen_wl_juicer_footprints.py`'s and `gen_wl_juicer_lib.py`'s own `self_check()` already
    run automatically inside their own `main()` before writing to disk (Task 4) -- a
    generator confirming its own claim about its own output, fast, with no external tool,
    the moment IT runs, catching a mistake at its own source rather than downstream. Task
    10's own job (asserting the UNION across all five sheets is exactly 17, per the plan) is
    broader and cross-sheet, and stays exactly that -- this does not anticipate or duplicate
    it, it is this sheet's own first line of defense ahead of it, the same way every other
    sheet in this project's own generator family (Tasks 6-9) should carry one too, since this
    sheet is the one setting the pattern they copy.
    """
    present = set(_GLOBAL_LABEL_RE.findall(rendered))
    missing = CONTRACT_NETS - present
    assert not missing, (
        f"CONTRACT_NETS declares {sorted(missing)} but no (global_label \"...\") with that "
        f"exact text appears anywhere in the rendered output -- this generator's own claim "
        f"about what it produces does not match what it actually wrote"
    )


def main():
    sch, refs = build()
    rendered = sch.render(paper="A2")
    self_check(rendered)
    OUT.mkdir(parents=True, exist_ok=True)
    sch_path = OUT / "power.kicad_sch"
    sch_path.write_text(rendered)
    write_project_stub(OUT.parent / "juicer.kicad_pro")  # no-op if already written by gen_juicer.py
    print(f"wrote {sch_path} ({sch_path.stat().st_size} bytes)")
    print(f"reference counters: {sch.ref_counters}")
    print(f"CONTRACT_NETS ({len(CONTRACT_NETS)}): {sorted(CONTRACT_NETS)}")
    return refs


if __name__ == "__main__":
    main()
