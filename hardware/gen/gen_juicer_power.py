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

THE CENTRAL COMMITMENT THIS SHEET HAS TO HONOUR: no switching regulator anywhere in the
box. Step 9e deleted the charger (packs are charged off the box), so the statement is now
unconditional. Every rail is an LDO off VBAT, and the ideal-diode controllers (LTC4414 since
Step 9m, ruling R-L75; LTC4412HV before) are linear: no charge pump, no oscillator.

Five stages, matching the brief's own step numbering:

  1. Battery entry (Step 9e): two NP-F L-series 2S packs on two SWIT S-7000F plates outside
     the shield. Each conductor enters through a wall-mounted feedthrough capacitor (FL1-FL4,
     CTS Tusonix 4400-093LF, case = CHASSIS), lands on its own JST VH connector (J1 pack A,
     J3 pack B; J2 is deliberately vacant -- see _place_pack_inputs()), passes a 3 A MINI
     blade fuse (F2/F3, Littelfuse 0297003.WXNV), and is ideal-diode ORed onto VCELL by an
     LTC4414 + SiRA01DP P-FET per pack (U4/Q2, U5/Q5; the LTC4414 replaced the LTC4412HV at
     Step 9m, ruling R-L75). VCELL is the ORed rail. An SPDT
     toggle on the panel (SW1, on J14 since Task 12 fix round 1) gates Q1, the VBAT-gating P-FET (SiRA01DP), so
     the switch's contacts carry only gate current; since Step 9g it does so through an RC
     soft-start (PWR_SW -> 100k -> PWR_GATE, 100nF to VCELL, 10nF to VBAT), and a Schottky
     from GND holds each fused pack node (_place_power_path_protection()). VCELL, PWR_GATE,
     PACK_x_IN, PACK_x and PACK_x_GATE are real nets, deliberately not contract nets. PACK_A_SENSE and PACK_B_SENSE are
     contract nets: protected 10k taps of each fused pack node, read by the supervisor.
  2. (Deleted at Step 9e: the USB-C sink and the charge interlock. No charger is on board.)
  3. +5V and +3V3, each its own LDO off VBAT (never cascaded off each other).
  4. +5V_ABD: a THIRD independent LDO off VBAT (not cascaded off +5V -- see
     _place_sensor_rail()'s own docstring for why that reading was rejected), gated by a
     QUIET-controlled P-FET, with its own bulk/HF decoupling, a polyfuse rated under the
     sensor's own 200mA ceiling, and a TVS for overvoltage. The +5V LDO's dropout is worked
     through explicitly against design spec Sec.5.4's own governing inequality, which since
     Step 9e reads `VBAT_OFF - dV_dose >= 5.00V + V_dropout` (6.70V supervisor floor since
     ruling F-R17, 6.55V before; 135mV dose increment over the hold baseline; NOTE4).
  5. CHASSIS<->GND, bonded at exactly this one point through 1M ohm || 10nF.

Run directly: `python3 hardware/gen/gen_juicer_power.py` (writes
hardware/juicer/sheets/power.kicad_sch). Requires hardware/juicer/juicer.kicad_sch to already
exist (Task 4's own output) -- build() reads it to compute this file's real root+sheet-symbol
ancestor path, exactly as gen_breakout_power.py does for its own parent.
"""
import re
from pathlib import Path

from link_designators import check_generated
from kicad_sch import Sch, find_root_uuid, find_sheet_instance_path, pin_pos, write_project_stub
from juicer_footprint_lock import lock_unit_footprints  # noqa: E402


def _place_off_board(sch: Sch, *args, **kwargs) -> dict:
    """Place a part that is in the schematic and the BOM but has no land on the PCB.

    kicad_sch.py is vendored byte-for-byte from wl-sync (tests/test_vendored.py), so this
    lives here, not there: place() as usual, then flip the instance's own `(on_board yes)`
    to `no` in the block place() just appended. Step 9e uses it for the battery-entry
    feedthrough capacitors (enclosure wall, own bushing) and the packs themselves. Like
    `dnp`, it changes no connectivity.
    """
    pins = sch.place(*args, **kwargs)
    block = sch.body[-1]
    assert block.startswith("\t(symbol") and block.count("\t\t(on_board yes)\n") == 1, (
        "place() no longer appends its instance block last; revisit _place_off_board")
    sch.body[-1] = block.replace("\t\t(on_board yes)\n", "\t\t(on_board no)\n")
    return pins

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
# STEP 9e: PACK_A_SENSE / PACK_B_SENSE join (7 -> 9) -- protected 10k taps of each fused
# pack node, divided and read by the supervisor on the sensors sheet (reporting only).
CONTRACT_NETS = {"VBAT", "+5V", "+3V3", "GND", "CHASSIS", "+5V_ABD", "VBAT_SENSE",
                 "PACK_A_SENSE", "PACK_B_SENSE"}
assert len(CONTRACT_NETS) == 9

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
FOOTPRINT_C_BULK = "Capacitor_SMD:C_0805_2012Metric"        # 10uF bulk at LDO IN pins (and C19)
# VBAT's OWN bulk MLCC -- TH-001 (design spec Sec.7.5 rules table): "VBAT runs 6.4-8.4V; a
# 16V X7R at 8.4V loses most of its capacitance". A 1210 case is used (one size up from 0805)
# because a >=25V-rated X7R at a useful capacitance (here, 22uF) needs the extra dielectric
# volume a bigger case buys -- see _place_pack_and_switch()'s own docstring for the specific
# part and the derating figure used.
FOOTPRINT_C_BULK_HV = "Capacitor_SMD:C_1210_3225Metric"
FOOTPRINT_SOT23 = "Package_TO_SOT_SMD:SOT-23"               # AO3401A (Q3)
FOOTPRINT_TO92 = "Package_TO_SOT_THT:TO-92"                 # 2N3904, Q3's level shifter (Task
# 5d) -- the same part and land as gen_juicer_drive.py's four bridge-gate shifters, so no new
# BOM line; Package_TO_SOT_THT is already registered.
FOOTPRINT_POWERPAK = "Package_SO:PowerPAK_SO-8_Single"       # SiRA01DP (Q1, Q2, Q5) --
# Step 9g fix round 1 (ruling R-L67): Vishay SiRA01DP-T1-GE3 (75510, S17-1412-Rev. A), -30V,
# VGS +16/-20V, 8.2 mOhm max at VGS -4.5V, IDM -150 A at t = 100 us, Ciss 3490 pF, Crss 70 pF.
# Chosen on the plate short, not RDS(on): its low gate charge keeps VCELL highest through it
# (hardware/spice/power_path.py --compare). Replaces round 0's SiR167DP and Step 9e's
# SI4435DDY (IDM -50 A), which a plate short drove to 55-78 A. The stock
# Transistor_FET:Si7141DP symbol carries this footprint and the same pinout (S 1-3, G 4,
# D 5 = the drain pad). The pads are on the package's edge: hand-solderable with care.
FOOTPRINT_SMC = "Diode_SMD:D_SMC"   # MBRS540T3G (D2, D3), onsemi MBRS540T3/D Rev. 13
FOOTPRINT_MS8 = "wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8"  # LTC4414 (U4, U5) -- Step 9m
# (ruling R-L75): this project's own land for ADI's MS8, from the LTC4414 data sheet's
# recommended solder pad layout (4414fc p.12; gen_wl_juicer_footprints.py). Until Step 9m U4/U5
# were LTC4412HVIS6#TRMPBF on Package_TO_SOT_SMD:TSOT-23-6.
FOOTPRINT_FUSEHOLDER = "Fuse:Fuseholder_Blade_Mini_Keystone_3568"  # F2, F3: Littelfuse MINI
# 297 3 A (0297003.WXNV) in a Keystone 3568 PCB holder (UL 30 A, Keystone catalogue K75 p.48)
FOOTPRINT_TO263_5 = "Package_TO_SOT_SMD:TO-263-5_TabPin3"   # TPS7A4501KTT's own stock
# Footprint property, confirmed present in this machine's installed
# Package_TO_SOT_SMD.pretty (both already registered project-wide, Task 4).
FOOTPRINT_C_HF_C0G = "Capacitor_SMD:C_1206_3216Metric"   # C3: 100 nF C0G 50 V exists in 1206
# D1 (Task 11 fix round 1, ruling R-L79): Nexperia PTVS5V0S1UR in CFP3 (SOD-123W), KiCad's stock
# land. Nexperia PTVSxS1UR series data sheet Rev. 3 (10 January 2011), Table 2: pin 1 cathode
# (the marking bar), pin 2 anode. Replaces PTVS5V0Z1USK (DSN1608-2), discontinued.
FOOTPRINT_TVS = "Diode_SMD:Nexperia_CFP3_SOD-123W"
# C22, the GND-CHASSIS bond capacitor (Task 11 fix round 1, review M-9): 10 nF X7R rated 1 kV,
# which needs a 1206 case. See _place_vbat_sense_and_chassis()'s docstring for the rating.
FOOTPRINT_C_BOND = "Capacitor_SMD:C_1206_3216Metric"
# R13, the 1 Mohm across C22 (main-plan Task 12; owner's BL-37 ruling at the Task 11 sign-off,
# 2026-12-08): it sees C22's ~225 V for milliseconds in an ESD event, so it is a 1206
# high-voltage part, Bourns CHV1206-FX-1004ELF (CHV series data sheet REV. 03/21, p.1,
# "Electrical Characteristics": CHV1206 maximum working voltage 800 V, maximum overload
# 1600 V, 0.25 W at 70 C; at 1 Mohm sqrt(0.25 W x 1 Mohm) = 500 V governs, >= 250 V).
FOOTPRINT_R_BOND = "Resistor_SMD:R_1206_3216Metric"
FOOTPRINT_FUSE = "Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder"  # same hand-solder
# discipline as every other footprint in this file; "Fuse" is a NEW fp-lib-table row (see
# build(), same well-precedented addition wl-sync's own gen_breakout_power.py needed for the
# identical reason: a polyfuse footprint with no home in any library Task 4 already registered).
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

# Row 1 (Y=20.32): pack, SPDT switch, VBAT-gating FET -- no divider networks, small reach.
X_J1, Y_J1 = GRID(20), GRID(20)          # J1: pack A connector (JST VH)
X_SW1, Y_SW1 = GRID(76.2), GRID(20)      # SW1: SPDT panel toggle, off-board
X_Q1, Y_Q1 = GRID(132.08), GRID(20)      # Q1: SiRA01DP, VBAT-gating pass FET

# Row 2: VBAT's own bulk/HF bank -- private row (3 caps in a line, reaches to +2*SAT_DX).
Y_VBULK = GRID(1 * ROW_PITCH)
X_VBULK = GRID(20)

# Row 3 (Step 9e; the deleted charger's slot): pack B's connector, the two pack-sense
# tops, pack A's ideal-diode FET -- no divider networks, small reach. X = 20 is J2's old
# place and stays empty, as J2 does.
Y_ROW3 = GRID(2 * ROW_PITCH)
X_PSENSE, Y_PSENSE0 = GRID(60.96), Y_ROW3 + GRID(5.08)  # R1/R2 10k pack-sense tops (stacked)
X_Q2, Y_Q2 = GRID(96.52), Y_ROW3         # Q2: SiRA01DP, pack A's ideal-diode FET
X_J3, Y_J3 = GRID(132.08), Y_ROW3        # J3: pack B connector (JST VH)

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
X_D1, Y_D1 = GRID(370), Y_ROW6 + GRID(17.78)  # D1: PTVS5V0S1UR TVS, +5V_ABD -> GND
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
Y_NOTE2 = GRID(10 * ROW_PITCH)               # Step 9e: battery entry
Y_NOTE3 = GRID(11 * ROW_PITCH)               # Step 3: no switching regulator (verbatim)
Y_NOTE4 = GRID(12 * ROW_PITCH)               # Step 4a: +5V LDO dropout budget
Y_NOTE5 = GRID(13 * ROW_PITCH)               # Step 4b: bulk-cap-does-nothing-for-sag + TH-001
Y_NOTE6 = GRID(14 * ROW_PITCH)               # Step 5: single-point-reference warning
Y_NOTE7 = GRID(15 * ROW_PITCH)               # Task 5c: +5V_ABD regulation point and ratings
Y_NOTE8 = GRID(16 * ROW_PITCH)               # Task 5d: Q3's gate drive
NOTE_DY = GRID(5.08)

# Rows 18-19 (Step 9e): the per-pack battery entry placed at the END of build() so no
# earlier reference moves -- pack A's row, then pack B's. Below the notes; private rows.
Y_ROW_PACK_A = GRID(17 * ROW_PITCH)
Y_ROW_PACK_B = GRID(18 * ROW_PITCH)
X_PACK_BT = GRID(20)                 # the pack itself (off-board, BT1/BT2)
X_PACK_FL = GRID(20) + SAT_DX        # feedthroughs (+ at X, - at X + SAT_DX)
X_PACK_F = GRID(20) + 3 * SAT_DX     # fuse
X_PACK_Q = GRID(20) + 4 * SAT_DX     # pack B's FET (pack A's FET, Q2, sits in row 3)
X_PACK_U = GRID(20) + 5 * SAT_DX     # LTC4414 (+ its three caps to its right)

# Row 20 (Step 9g): Q1's soft-start and the two pack Schottkys, placed at the END of build()
# so no earlier reference on this sheet moves. A private row below pack B's.
Y_ROW_PROTECT = GRID(19 * ROW_PITCH)
X_SS = GRID(20)                      # R (PWR_SW -> PWR_GATE), then its two caps
X_SK = GRID(20) + 4 * SAT_DX         # the pack Schottkys, A then B
Y_NOTE9 = GRID(20 * ROW_PITCH)       # Step 9g: what the row above is for


def note_block(sch: Sch, lines: list[str], x: float, y0: float) -> float:
    """Place one multi-line documentation note -- Sch.text() forbids embedded newlines
    (kicad_sch.py's own module docstring), so a paragraph is one call per line, stacked at a
    fixed NOTE_DY row pitch, matching every sibling generator's own convention for this.
    Returns the y at which the next note may start, one blank row below this note's last line;
    _place_annotations() starts each note at max(its Y_NOTEn slot, that y), so a note that
    outgrows its ROW_PITCH band pushes the next one down instead of overprinting it
    (Step 9h review 1, M-4)."""
    for i, line in enumerate(lines):
        sch.text(line, x, y0 + i * NOTE_DY)
    return GRID(y0 + (len(lines) + 1) * NOTE_DY)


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
                    cff_val="10nF", cout_vals=("22uF 25V X7R", "100nF")):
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
    pin) and COUT (22uF + 100nF, at the OUT pin) are placed here too, both referenced to
    gnd_net -- TI's own TPS7A45 datasheet stability/transient-response guidance (same class
    of requirement as every adjustable LDO in this family), not merely decorative.

    TASK 11 FIX ROUND 1 (review I-2, ruling R-L79) -- COUT IS 22uF 25V X7R IN 1210, NOT 10uF
    0805. SLVS720F (Nov 2015) pin table, OUT: "A minimum output capacitor (ceramic) of 10 uF is
    required to prevent oscillations"; Sec.9.1.1 and Sec.11.1 item 3 repeat it (ESR <= 3 ohm,
    X5R/X7R preferred) and warn about the dielectric's voltage coefficient. A 10uF part cannot
    meet that once biased: Samsung's own CL21B106KOQNNN characteristics sheet (10uF 16V X7R
    0805, the part C17 had) reads -51% at 5.3V, and any 10uF +/-10% part starts at 9uF. The
    1210 part is Samsung CL32B226KAJNNNE (22uF +/-10% 25V X7R), the same part as the VBAT
    bulk: its characteristics sheet (Samsung, created 2020-08-04, DC bias at 0.12kHz/0.5Vrms)
    reads -7.6% at 3.3V and -23.3% at 5.3V, so 20.3uF and 16.9uF typical, 18.3uF and 15.2uF
    at -10% tolerance, and 15.5uF and 12.9uF with a further -15% for X7R over temperature.
    With about -10% more at small AC amplitude (the sheet measures at 0.5Vrms), the worst
    cases are 14.0uF (+3V3), 12.0uF (+5V at 5.0V) and 11.2uF (+5V_ABD_PRE at up to 5.7V, about
    -26%). Every rail keeps >= 10uF (hardware/juicer/design-review.md BL-35). The bypass caps on each
    rail add to it (Sec.9.1.1) and are not counted.

    TASK 5c -- `sense_net`, `cff_val` and `cout_vals`, all used by U3 only. `sense_net`
    (default: out_net) is where the TOP resistor's top lands: the net the loop regulates at DC.
    U3 sets it to +5V_ABD, the load side of its polyfuse, so F1's drop is inside the loop. The
    feed-forward cap is NOT moved with it: it stays across ADJ and out_net, U3's own OUT pin,
    so the loop above a few tens of hertz still closes at the pin, where TI wants the output
    capacitor (SLVS720F Sec.11.1 item 4). Moving both -- the literal reading -- puts
    F1 x C(+5V_ABD), a pole at 1.9-26 kHz, inside a loop that crosses over near 0.36 MHz (TI
    Figure 34 as measured at Task 5c fix round 1, scaled to U3's divider; 0.18-0.72 MHz
    swept): phase margin <= 18-45 deg even if TI's internal loop were an ideal integrator, and
    in hardware/spice/abd_rail_loop.cir's generic model +28.2/+20.6/+7.3/-3.8 deg at R_F1
    0.6/1/3/8.5 ohm, down to -20.9 deg at twice the crossover -- signed: negative is unstable
    (C17 22uF since Task 11 fix round 1; +25.4/+18.9/+7.9/-0.7 and -18.3 deg at 10uF).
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
    with margin for pack-swap transients), 1.5A rated, PMOS-pass ("Low-Noise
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
    cout_bulk = two_pin(sch, "Device", "C", "C", cout_vals[0], x + 2 * SAT_DX, y - SAT_DY, out_net, gnd_net, footprint=FOOTPRINT_C_BULK_HV)
    cout_hf = two_pin(sch, "Device", "C", "C", cout_vals[1], x + 3 * SAT_DX, y - SAT_DY, out_net, gnd_net, footprint=FOOTPRINT_C_SMALL)

    refs.setdefault("ldo", []).append(ref)
    refs.setdefault("ldo_divider_r", []).extend([r1, r2])
    refs.setdefault("ldo_cap", []).extend([cff, cin_bulk, cin_hf, cout_bulk, cout_hf])
    return ref, fb_net


def _place_pack_and_switch(sch, refs):
    """Step 1: pack A's board connector, the SPDT power switch, and the high-current FET the
    switch actually drives. (Step 9e: the rest of the battery entry -- J3, the fuses, the
    ideal diodes, the feedthroughs -- is placed by _place_pack_inputs() and
    _place_pack_entry(); this function keeps only what it placed before, so no reference
    moves.)

    J1 (Connector_Generic:Conn_01x02, FOOTPRINT_JST_VH): pack A's 2-terminal input from the
    wall feedthroughs -- pin 1 PACK_A_IN (fused, then ideal-diode ORed onto VCELL), pin 2 GND.
    JST VH (3.96mm pitch, ~10A/contact class), not a plain 2.54mm header: this conductor
    carries the motor's whole draw when pack A supplies alone.

    SW1 (Switch:SW_SPDT) is ON THE PANEL since Task 12 fix round 1 (owner, 2026-12-12): an
    E-Switch 100SP1T1B1M1REH toggle, off-board, on the keyed header J14 (sensors sheet,
    _place_panel_leads()). Common (pin 2) = PWR_SW; pin 1 = GND, the ON throw; pin 3 = VCELL_SW,
    the OFF throw, which reaches VCELL through 10k at J14.

    THE CONTACTS. SW1 switches a dry circuit: 85 uA of pull-up and Q1's gate. So the contacts are
    gold (the R in the part number: 0.4 VA max at 20 V max, E-Switch 100 series data sheet). A
    silver contact needs a minimum current this circuit does not supply.

    PINS AND CONTACT SEQUENCE. The same data sheet's closure table: POS 1 connects 2-3, POS 3
    connects 2-1. So terminal 2 is the common, which is the symbol's. Break before make is NOT
    stated: the table's middle "OPEN" is shared by SP1 to SP5, and SP1's middle position is
    "NONE". It does not matter: the 10k limits a bridged contact to 0.85 mA.

    THE PULL-UP on PWR_SW (100k to VCELL, beside J14) is new with the leads: on the board both
    throws defined the node, but a lead can be cut, and an open PWR_SW must read OFF.

    History: until Step 9e, Switch:SW_Slide_DPDT on a three-pad land; Task 11 made it an SPDT
    slide on the board (Wurth 450301014042) after finding that the old land shorted the pack.

    Q1 (Vishay SiRA01DP-T1-GE3, PowerPAK SO-8, P-channel; the stock Transistor_FET:Si7141DP
    symbol, pins S 1-3, G 4, D 5, read off the installed symbol): carries VCELL->VBAT's real
    current. Source=VCELL, Drain=VBAT, Gate=PWR_GATE -- since Step 9g SW1's PWR_SW reaches
    the gate only through the soft-start's 100k (_place_power_path_protection()). Not
    the naive reading of "one pole gates VBAT" (VBAT's real current through the switch's own
    small slide contacts) -- that repeats, at higher current, the defect wl-shook's own
    Task 4 plan corrected for its charge-path FET: "The FET carries the... current while the
    switch pole carries only gate current" (read directly from
    wl-shook/docs/superpowers/plans/2026-08-13-wl-shook.md before adopting this topology).
    STEP 9e replaced the IRF9540N: its 117 mOhm is specified only at VGS -10V, and at
    VGS = -VCELL the dose-sag arithmetic broke the 6.4V torque floor at VBAT_OFF_MV 6550.
    STEP 9g replaced the SI4435DDY (IDM -50 A) with the SiR167DP, and its fix round 1 (ruling
    R-L67) the SiR167DP with the SiRA01DP: VDS -30V, VGS +16/-20V, RDS(on) 8.2 max mOhm at
    -4.5V, IDM -150 A at t = 100 us (Vishay 75510, S17-1412-Rev. A). Hard-switched by SW1, Q1
    charged VBAT's bulk at 63-85 A on every switch-on (SI4435DDY; ~118 A estimated with the
    SiR167DP's lower RDS(on)); the soft-start holds it to ~1.3 A (hardware/spice/power_path.py).

    PWR_SW is a real net, deliberately not a contract net.
    """
    j1_ref = sch.next_ref("J")
    j1_pins = sch.place(
        "Connector_Generic", "Conn_01x02", j1_ref, "Pack A in (from FL1/FL2; NP-F plate A)",
        X_J1, Y_J1, footprint=FOOTPRINT_JST_VH,
    )
    x, y = pin_pos(X_J1, Y_J1, j1_pins["1"])
    sch.label("PACK_A_IN", x, y)
    x, y = pin_pos(X_J1, Y_J1, j1_pins["2"])
    sch.label("GND", x, y)

    sw1_ref = sch.next_ref("SW")
    sw1_pins = _place_off_board(sch, "Switch", "SW_SPDT", sw1_ref, "Power switch (panel toggle, SPDT)",
                                X_SW1, Y_SW1,
                                extra_props={"Description": "On the panel, on J14: 1 ON throw, "
                                                            "2 common, 3 OFF throw"})
    sw1_map = {"1": "GND", "2": "PWR_SW", "3": "VCELL_SW"}
    for num, net in sw1_map.items():
        x, y = pin_pos(X_SW1, Y_SW1, sw1_pins[num])
        sch.label(net, x, y)

    q1_ref = sch.next_ref("Q")
    q1_pins = sch.place("Transistor_FET", "Si7141DP", q1_ref, "SIRA01DP-T1-GE3", X_Q1, Y_Q1,
                        footprint=FOOTPRINT_POWERPAK)
    q1_map = {"1": "VCELL", "2": "VCELL", "3": "VCELL", "4": "PWR_GATE",          # S S S G
              "5": "VBAT"}                                                         # D (pad)
    for num, net in q1_map.items():
        x, y = pin_pos(X_Q1, Y_Q1, q1_pins[num])
        sch.label(net, x, y)

    # VBAT's own bulk MLCC bank (TH-001, design spec Sec.7.5): "Bulk MLCC on VBAT rated
    # >=25V, or polymer bulk with C0G for HF." Two 22uF/25V X7R
    # parts (1210 case -- one size up from 0805, needed to fit a useful capacitance at this
    # voltage rating) for bulk, plus one 100nF C0G/NP0 part for HF/1us-edge decoupling (C0G
    # dielectric specifically because it does NOT exhibit meaningful DC-bias capacitance
    # loss at all, unlike X7R -- TH-001's own "or... C0G for HF" alternative, used here
    # ALONGSIDE the >=25V X7R bulk rather than instead of it).
    #
    # DERATING FIGURE ACTUALLY USED (not the 22uF nominal value), TASK 11 FIX ROUND 1: the part
    # is Samsung CL32B226KAJNNNE (the BOM's), and its own characteristics sheet (created
    # 2020-08-04; DC bias at 0.12kHz, 0.5Vrms) reads -44.7% at VBAT's 8.45V maximum: ~12.2uF
    # typical per part, ~24uF for the pair. The figure this comment carried before Task 11,
    # "~85% (~18.7uF)", was general X7R-1210 data, not a maker's curve for the part, and it was
    # optimistic (design-review BL-01). This derating is NOT what fights the dose sag (see the
    # Step 4 annotation: SPICE shows 134mV at 100uF-2200uF alike, because the 200ms flat-top is
    # far longer than any practical RC here) -- it matters only for how much real HF/edge
    # decoupling this bank actually provides.
    c_bulk1 = two_pin(sch, "Device", "C", "C", "22uF 25V X7R", X_VBULK, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_BULK_HV)
    c_bulk2 = two_pin(sch, "Device", "C", "C", "22uF 25V X7R", X_VBULK + SAT_DX, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_BULK_HV)
    c_hf = two_pin(sch, "Device", "C", "C", "100nF C0G/NP0 50V", X_VBULK + 2 * SAT_DX, Y_VBULK, "VBAT", "GND", footprint=FOOTPRINT_C_HF_C0G)

    refs["j1"] = j1_ref
    refs["sw1"] = sw1_ref
    refs["q1"] = q1_ref
    refs["vbat_bulk"] = [c_bulk1, c_bulk2, c_hf]


def place_powerpak_pfet(sch, ref, x, y, gate, source, drain):
    """One SiRA01DP-T1-GE3 (P-channel, PowerPAK SO-8), placed as the stock
    Transistor_FET:Si7141DP symbol (S 1-3, G 4, D 5 -- the SiRA01DP's own pinout, Vishay
    75510 p.1: S 1-3, G 4, D 5-8 and the pad; read off the installed symbol). Step 9g; the
    part since fix round 1 (ruling R-L67)."""
    pins = sch.place("Transistor_FET", "Si7141DP", ref, "SIRA01DP-T1-GE3", x, y,
                     footprint=FOOTPRINT_POWERPAK)
    pmap = {"1": source, "2": source, "3": source, "4": gate, "5": drain}
    for num, net in pmap.items():
        px, py = pin_pos(x, y, pins[num])
        sch.label(net, px, py)


def _place_pack_inputs(sch, refs):
    """Step 9e, in the deleted charger's slot (Step 2 until Step 9e: USB-C sink J2, CC
    pulldowns R1/R2, VBUS-interlock FET Q2, charger placeholder J3). The parts placed here
    take those references in the same order, so every later reference on this sheet and on
    every later sheet keeps its number:

    - J2 is DELIBERATELY VACANT. next_ref("J") is called and its result discarded, so pack
      B's connector is J3 and the interface sheet's J4-J11 do not shift (J8, the ABD05
      pigtail, and J5B are cited throughout the spec and plan). A J2 on this board would
      have to be a part whose number every one of those citations then depends on.
    - J3: pack B's connector (JST VH): pin 1 PACK_B_IN, pin 2 GND.
    - R1, R2: 10k protected taps, PACK_A -> PACK_A_SENSE and PACK_B -> PACK_B_SENSE (the
      fused pack node, so a blown fuse or absent pack reads ~0). Same role as VBAT_SENSE's
      10k: a short on the cross-sheet net is limited to <= 0.85mA. The sensors sheet's
      20k/10k + 100nF completes an exact 1/4 divider (supervisor's VBAT_ADC_DIVIDER = 4).
    - Q2: pack A's ideal-diode FET, SiRA01DP (Step 9g fix round 1): D = PACK_A (body diode PACK_A -> VCELL, so
      it conducts before the controller wakes -- LTC4414 data sheet 4414fc p.6, Operation:
      "the drain to source diode will momentarily forward bias when power is first applied
      to VIN"), S = VCELL,
      G = PACK_A_FET_G, which reaches U4's GATE (PACK_A_GATE, _place_pack_entry()) through
      the 1k of _place_power_path_protection() (Step 9g fix round 1, ruling R-L67).

    The SENSE taps' 100nF filter caps and the rest of each pack's entry are placed at the
    END of build() by _place_pack_entry().
    """
    sch.next_ref("J")          # J2: vacant by design -- see docstring. Do not reuse.

    j3_ref = sch.next_ref("J")
    j3_pins = sch.place(
        "Connector_Generic", "Conn_01x02", j3_ref, "Pack B in (from FL3/FL4; NP-F plate B)",
        X_J3, Y_J3, footprint=FOOTPRINT_JST_VH,
    )
    for num, net in (("1", "PACK_B_IN"), ("2", "GND")):
        x, y = pin_pos(X_J3, Y_J3, j3_pins[num])
        sch.label(net, x, y)

    r_sa = two_pin(sch, "Device", "R", "R", "10k", X_PSENSE, Y_PSENSE0, "PACK_A", "PACK_A_SENSE",
                   footprint=FOOTPRINT_R)
    r_sb = two_pin(sch, "Device", "R", "R", "10k", X_PSENSE, Y_PSENSE0 + SAT_DY, "PACK_B",
                   "PACK_B_SENSE", footprint=FOOTPRINT_R)

    q2_ref = sch.next_ref("Q")
    place_powerpak_pfet(sch, q2_ref, X_Q2, Y_Q2, gate="PACK_A_FET_G", source="VCELL",
                        drain="PACK_A")

    refs["j3"] = j3_ref
    refs["pack_sense_r"] = [r_sa, r_sb]
    refs["q_or"] = [q2_ref]


def _place_pack_entry(sch, refs):
    """Step 9e: the rest of each pack's entry, placed at the END of build() so no earlier
    reference moves. Order: Q5, U4, U5, F2, F3, the six 100nF caps, FL1-FL4.

    Per pack x (A shown; B mirrors it with J3/F3/U5/Q5/FL3/FL4):

        plate + -- FL1 (wall) -- J1.1 PACK_A_IN -- F2 -- PACK_A --+-- U4 VIN
                                                                  +-- Q2 D (S = VCELL)
                                                                  +-- R1 10k -> PACK_A_SENSE
        plate - -- FL2 (wall) -- J1.2 GND

    - U4/U5 LTC4414IMS8#TRPBF (Step 9m, ruling R-L75; wl-juicer:LTC4414 on this project's MS8
      land, gen_wl_juicer_lib.py / gen_wl_juicer_footprints.py). ADI's LTC4414 data sheet
      4414fc (Rev C), the copy in the plan's datasheets folder, the same revision DigiKey's
      listing links. Wired as its Figure 5, "Dual Battery Load Sharing" (p.11), one per pack:
        VIN 7 = PACK_x (the pack, through its fuse); SENSE 6 = VCELL (the load);
        GATE 8 = PACK_x_GATE (the FET's gate through the 1k of _place_power_path_protection());
        GND 3 = GND;
        CTL 2 = GND. Figure 5 grounds it: a low CTL leaves the controller in automatic
          ideal-diode operation, a high one forces the FET off (p.5). The internal 3.5uA
          pull-down (p.5, p.8) would hold an open pin low too; it is tied, not left to that.
        STAT 1 no-connect. An open-drain status output that sinks only in reverse turn-off or
          with CTL high (p.5, p.8); Figure 5 pulls it up only to report which pack supplies,
          which nothing on this board reads, and left open it draws nothing (IS(OFF) +-1uA,
          p.3).
        NC 4, 5 no-connect (p.2 marks them NC; p.5 gives them no function).
      Linear: the gate is regulated to hold 20mV across the FET (VFR 10-32mV, p.2), pulled down
      by IG(SNK) 190-500uA and clamped 8-9V below the higher of VIN and SENSE (VG(ON), p.3); no
      charge pump, no oscillator. tG(OFF) <= 20us into 17nF (p.3; SiRA01DP Ciss 3.49nF).
      Operating range 3-36V on VIN and/or SENSE (p.2). Quiescent 31uA typ / 60uA max per
      controller (IQFL, p.2), drawn with the box OFF too (VCELL is upstream of SW1/Q1).
      Until Step 9m these were LTC4412HVIS6#TRMPBF (KiCad's LTC4412xS6, TSOT-23-6, 4412hvfs);
      the change and why are in spec Sec.7.3 and Sec.14.
    - Q5: pack B's FET (pack A's, Q2, is in the old charger slot).
    - F2/F3: Littelfuse 0297003.WXNV (MINI 297, 3 A, 32 VDC, 1000 A interrupting rating at
      32 VDC; cold resistance 33.75 mOhm typ; REV11042021) in a Keystone 3568 holder. Even a
      0-ohm pack is limited by the fuse's own cold resistance to ~250 A, under 1000 A.
    - Caps per pack, 100nF X7R 50V: VIN bypass on PACK_x (4414fc p.5 and p.7: 0.1-10uF "if
      needed"), SENSE bypass on VCELL, and the PACK_x_SENSE filter (mirrors VBAT_SENSE's).
    - FL1-FL4: CTS Tusonix 4400-093LF feedthrough capacitors (10nF, 70 VDC at 85C, 10 A, M3
      bushing), one per conductor, mounted in the enclosure wall: pin 1 = outer (plate
      side, PACK_x_EXT_P/N), pin 3 = inner (PACK_x_IN / GND), pin 2 = case = CHASSIS. Placed
      off the board (_place_off_board) -- they have no land on the PCB. Their 4 x 10nF from the 0V
      system to CHASSIS is an RF path only (no DC); see NOTE2 and spec Sec.7.2/Sec.14.
    - BT1/BT2: the packs themselves (Device:Battery, placed off the board), each on its SWIT
      S-7000F plate outside the shield: + = PACK_x_EXT_P, - = PACK_x_EXT_N. Drawn so the
      plate-side conductors are real two-ended nets rather than labels on one pin (ERC's
      isolated_pin_label), and so the BOM carries the packs. Value names the format, not a
      vendor: NP-F L-series 2S, NO USB OR OTHER PORT (spec Sec.7.3/Sec.12 row 2).
    - PWR_FLAG on PACK_A and PACK_B (build()): VIN is power_in (the LTC4414 symbol types it
      as KiCad's LTC4412xS6 did), and nothing else on those nets drives.
    """
    q5_ref = sch.next_ref("Q")
    place_powerpak_pfet(sch, q5_ref, X_PACK_Q, Y_ROW_PACK_B, gate="PACK_B_FET_G", source="VCELL",
                        drain="PACK_B")

    u_refs = []
    for row_y, pack in ((Y_ROW_PACK_A, "A"), (Y_ROW_PACK_B, "B")):
        u_ref = sch.next_ref("U")
        pins = sch.place("wl-juicer", "LTC4414", u_ref, "LTC4414IMS8#TRPBF",
                         X_PACK_U, row_y, footprint=FOOTPRINT_MS8,
                         extra_props={"Description": "36V linear ideal-diode (PowerPath) "
                                                     "controller for large P-FETs, ADI 4414fc"})
        # 4414fc p.2 (MS8 pinout) and Figure 5, p.11: VIN = the pack, SENSE = the load,
        # CTL and GND to ground.
        umap = {"7": f"PACK_{pack}", "3": "GND", "2": "GND", "8": f"PACK_{pack}_GATE",
                "6": "VCELL"}
        for num, net in umap.items():
            px, py = pin_pos(X_PACK_U, row_y, pins[num])
            sch.label(net, px, py)
        for num in ("1", "4", "5"):                         # STAT (unused), NC, NC
            px, py = pin_pos(X_PACK_U, row_y, pins[num])
            sch.no_connect(px, py)
        u_refs.append(u_ref)

    f_refs = []
    for row_y, pack in ((Y_ROW_PACK_A, "A"), (Y_ROW_PACK_B, "B")):
        f_refs.append(two_pin(sch, "Device", "Fuse", "F", "0297003.WXNV (MINI 297, 3A)",
                              X_PACK_F, row_y, f"PACK_{pack}_IN", f"PACK_{pack}",
                              footprint=FOOTPRINT_FUSEHOLDER))

    c_refs = []
    for row_y, pack in ((Y_ROW_PACK_A, "A"), (Y_ROW_PACK_B, "B")):
        for k, (n1, n2) in enumerate(((f"PACK_{pack}", "GND"),           # VIN bypass
                                      ("VCELL", "GND"),                  # SENSE bypass
                                      (f"PACK_{pack}_SENSE", "GND"))):   # sense filter
            c_refs.append(two_pin(sch, "Device", "C", "C", "100nF X7R 50V",
                                  X_PACK_U + (k + 1) * SAT_DX, row_y, n1, n2,
                                  footprint=FOOTPRINT_C_SMALL))

    fl_refs = []
    for row_y, pack in ((Y_ROW_PACK_A, "A"), (Y_ROW_PACK_B, "B")):
        for k, (outer, inner) in enumerate(((f"PACK_{pack}_EXT_P", f"PACK_{pack}_IN"),
                                            (f"PACK_{pack}_EXT_N", "GND"))):
            fl_ref = sch.next_ref("FL")
            fx = X_PACK_FL + k * SAT_DX
            pins = _place_off_board(sch, "Device", "C_Feedthrough", fl_ref, "4400-093LF (10nF, 10A)",
                             fx, row_y,
                             extra_props={"Description": "CTS Tusonix 4400-093LF feedthrough "
                                                         "capacitor, M3 bushing, enclosure "
                                                         "wall; case = CHASSIS"})
            for num, net in (("1", outer), ("2", "CHASSIS"), ("3", inner)):
                px, py = pin_pos(fx, row_y, pins[num])
                sch.label(net, px, py)
            fl_refs.append(fl_ref)

    bt_refs = []
    for row_y, pack in ((Y_ROW_PACK_A, "A"), (Y_ROW_PACK_B, "B")):
        bt_ref = sch.next_ref("BT")
        bx = X_PACK_BT
        pins = _place_off_board(sch, "Device", "Battery", bt_ref,
                         "NP-F L-series 2S pack, port-less (any qualified vendor)",
                         bx, row_y,
                         extra_props={"Description": f"Pack {pack} on a SWIT S-7000F NP-F "
                                                     "plate, outside the shield; no USB or "
                                                     "other port (spec Sec.7.3)"})
        for num, net in (("1", f"PACK_{pack}_EXT_P"), ("2", f"PACK_{pack}_EXT_N")):
            px, py = pin_pos(bx, row_y, pins[num])
            sch.label(net, px, py)
        bt_refs.append(bt_ref)

    refs["q_or"] = refs.get("q_or", []) + [q5_ref]
    refs["ideal_diode_u"] = u_refs
    refs["pack_fuse"] = f_refs
    refs["pack_caps"] = c_refs
    refs["feedthrough"] = fl_refs
    refs["packs_bt"] = bt_refs


def _place_power_path_protection(sch, refs):
    """Step 9g (ruling R-L63), placed at the END of build() so no earlier reference on this
    sheet moves. Order: the soft-start R, its two caps, D (pack A), D (pack B), and (fix round
    1) the gate series R for pack A, then pack B. Every value
    below is simulated in hardware/spice/power_path.py, whose SHEET is checked against this
    netlist by tests/test_power_path.py.

    (a) Q1's gate soft-start. PWR_SW -- 100k -- PWR_GATE; 100nF PWR_GATE->VCELL (gate-source)
        and 10nF PWR_GATE->VBAT (gate-drain). Switch-on: the gate falls through 100k; once Q1
        conducts, the 10nF's Miller feedback sets VBAT's slew to ~(VCELL - 2.5V)/(100k x
        10.5nF), and the bulk's charging current to ~1.3 A peak (hard-switched it was 63-85 A
        with the SI4435DDY in the verification, ~118 A estimated with the SiR167DP). The external
        caps dominate the FET's own (Ciss 3.49nF, Crss 70pF at -15V), so the timing does not
        ride on the FET's spread. Hot-plug with SW1 already ON: the 100nF to VCELL carries the
        gate up with the arriving pack (VGS starts near 0, not -8.4V), and the same ramp
        follows. Switch-off (SW1 to OFF ties PWR_SW to VCELL): ~20ms to cut the load, Q1
        dissipating at most ~6 W and ~11 mJ -- a constant 6 W for 20 ms would take the
        SiRA01DP's junction from 66C to ~87C by Vishay's RC networks (power_path.latch_tj()). Nothing depends on a fast switch-off: the supervisor's revs counter
        is persisted every 100 revs whatever the power-down's speed, and a slow sag is the
        "brown-out deep enough to reset" case spec Sec.12 already calls safe. Caps 50V X7R:
        VGS(Q1) reaches -8.3V (power_path.py, every case). Value strings name the rating.
    (c) GND -> PACK_x Schottky, onsemi MBRS540T3G (40V, 5A, IFSM 190A, SMC; MBRS540T3/D Rev.
        13, February 2026): anode GND, cathode the fused pack node. When the ideal-diode FET
        turns off in a plate short, the lead's current (up to ~35 A at 2uH) has a path, and
        PACK_x stays above about -0.8V instead of ringing to -14.6V, past the controller's
        -14V VIN limit (the LTC4412HV's then; the LTC4414's is the same, 4414fc p.2). Leakage at 8.4V (Figure 4): ~60 uA at 25C, ~0.5-0.7 mA per diode at
        the 66C interior, ~4-5 mA at 100C -- a drain on the pack only while the box is warm,
        and it holds an empty slot's PACK_x nearer 0V (the empty-slot reading only gains).
        Place each at its pack node, beside U4/U5's VIN (pin 7) and the FET's drain, with a short GND
        return: the bench gives it no inductance (main plan Task 12).
    (d) 1k in series from each controller's GATE pin (PACK_x_GATE) to its FET's gate
        (PACK_x_FET_G), Step 9g fix round 1 (ruling R-L67, review I-5). Fitted for the
        LTC4412HV: in a plate short the rail collapsed below its 2.5V range and the FET's own
        gate charge dragged the pin below its -0.3V absolute minimum; the 1k cut that pin
        current about ten times. KEPT AT STEP 9m (ruling R-L75) with the LTC4414, on evidence,
        though that reason is gone: ADI's LTC4414 model holds the GATE pin at >= +3.9V
        through every counted plate short with it (>= +4.3V without it), so nothing drags
        the pin below ground. Kept because (1) it is the circuit the LTC4414's evidence was
        taken on: every LTC4414 run in power_path.py's ROUND2_CASES has the 1k -- 11 of the
        14 counted plate shorts, switch-on, hot-plug and the 0.26V dose-end -- except three
        plate shorts (0.1, 0.5, 2uH), which are the only runs without it;
        (2) in forward regulation it costs nothing the data sheet can see: 4414fc p.3 bounds
        the GATE drive at IG(SNK) <= 500uA and IG(SRC) <= 25uA, at most 0.5V and 25mV
        across 1k against an 8-9V clamp; the reverse turn-off current is not specified ("a
        much stronger current source", p.8), so what the 1k does to the turn-off is what the
        runs show; (3) they show it costs some peak and feed time, inside the 100A limit: the
        runs without it reach a lower peak and a shorter feed (0.1uH: 48.7 against 65.2A,
        4.1 against 5.9us above 1A; 0.5uH: 19.2 against 33.4A; 2uH: 7.4 against 13.9A) and
        VCELL 5.82 against 5.80V. Where it costs the most margin is not shown: at 10nH, the
        bench's floor, the kept circuit peaks at 93.8A, 6 % under spec Sec.12's 100A fail
        line, and no run without the 1k exists at 10nH (review 1, M-5); and (4) deleting the
        parts would renumber every later sheet's resistors by -2 (R17 onward, cited across
        this repo, the firmware and the sibling repos' notes). The owner can still take the
        function out for the lower peak with NO renumbering: fit 0 ohm (or a solder jumper)
        in the R15/R16 places (spec Sec.14).
    No clamp is added on PACK_x_GATE: see power_path.py's docstring (it was about the
    LTC4412HV's pin below ground, which the LTC4414 does not see).
    """
    r_ss = two_pin(sch, "Device", "R", "R", "100k", X_SS, Y_ROW_PROTECT, "PWR_SW", "PWR_GATE",
                   footprint=FOOTPRINT_R)
    c_gs = two_pin(sch, "Device", "C", "C", "100nF 50V X7R", X_SS + SAT_DX, Y_ROW_PROTECT,
                   "PWR_GATE", "VCELL", footprint=FOOTPRINT_C_SMALL)
    c_gd = two_pin(sch, "Device", "C", "C", "10nF 50V X7R", X_SS + 2 * SAT_DX, Y_ROW_PROTECT,
                   "PWR_GATE", "VBAT", footprint=FOOTPRINT_C_SMALL)
    d_refs = []
    for k, pack in enumerate(("A", "B")):
        # Device:D_Schottky: pin 1 = K, pin 2 = A
        d_refs.append(two_pin(sch, "Device", "D_Schottky", "D", "MBRS540T3G",
                              X_SK + k * SAT_DX, Y_ROW_PROTECT, f"PACK_{pack}", "GND",
                              footprint=FOOTPRINT_SMC))
    # (d) Step 9g fix round 1 (ruling R-L67, review I-5): 1k from each controller's GATE pin
    # (PACK_x_GATE) to its FET's gate (PACK_x_FET_G); kept with the LTC4414 at Step 9m.
    rg_refs = []
    for k, pack in enumerate(("A", "B")):
        rg_refs.append(two_pin(sch, "Device", "R", "R", "1k", X_SK + (2 + k) * SAT_DX,
                               Y_ROW_PROTECT, f"PACK_{pack}_GATE", f"PACK_{pack}_FET_G",
                               footprint=FOOTPRINT_R))
    refs["q1_soft_start"] = [r_ss, c_gs, c_gd]
    refs["pack_schottky"] = d_refs
    refs["gate_series_r"] = rg_refs


# STEP 9o PART A: U1's divider. The fiber parts on +5V include the HFBR-2412TZ receiver, whose
# characterized supply is 4.75-5.25 V (Broadcom AV02-0176EN p.26) -- and Task 5b's 12.7k/4.02k at
# 1 % gave 4.810-5.352 V, 102 mV over that ceiling. 0.1 % 25 ppm thin film, one series so the TCRs
# track (Task 5c's U3 precedent), at the E192 ratio that centres the window:
#   HIGH: 1.246 x (1 + 12.4124k/4.01598k) + 7uA x 12.4124k = 5.097 + 0.087 = 5.184 V (66 mV under)
#   LOW:  1.174 x (1 + 12.3876k/4.02402k)                                   = 4.788 V (38 mV over)
#   nominal (VADJ 1.21, ratio only) 4.942 V. 25 ppm/K tracking moves the ratio by well under 1 mV.
# The other +5V consumers are inside it: the 74HC logic is read at 4.5 V, the 9QX encoder takes
# 3.0-5.5 V, the HFBR-1414TZ's drive is sized over 4.788-5.184 V (gen_juicer_interface.py).
U1_TOP, U1_BOTTOM = "12.4k 0.1% 25ppm", "4.02k 0.1% 25ppm"


def _place_linear_rails(sch, refs):
    """Step 3: +5V and +3V3, each its own TPS7A4501KTT off VBAT -- never cascaded off each
    other, and (see _place_sensor_rail()'s own docstring) not the source for +5V_ABD either.

    STEP 9o PART A: U1's divider is now U1_TOP/U1_BOTTOM (12.4k/4.02k, 0.1 % 25 ppm), so +5V
    stays inside the fiber receiver's 4.75-5.25 V: 4.788-5.184 V worst case (the block above
    U1_TOP has the arithmetic). The Task 5b figures below (12.7k/4.02k at 1 %, 4.810-5.352 V)
    are the history and still hold for U2.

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
      - +5V feeds the pump's encoder (on sequencer.kicad_sch). Boxer's 9QX sheet (D9032.003,
        p.7) gives 3.0-5.5 V and 14 mA at most, with no separate absolute-maximum tier, so
        5.5 V is treated as the ceiling: the same ceiling the AMT112S had until Step 9n.
        HIGH margin: 14mV before Task 5b, 148mV now. The floor is 1.8 V away; 4.5 V stays the
        floor the tests hold, because the board's 74HC figures are read at 4.5 V.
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
    ~4.0mW at a 7.4V pack -- ~0.06% of the ~6.5W average draw (0.88A, this sheet's own
    runtime note, Step 9e), ~30 s off its ~12-13h runtime figure. For scale, TI's own GND-pin current at
    zero load is 1mA typ per LDO (Sec.7.5, IGND row). TASK 5c then moved U3 alone to a
    3.36k/1.07k 0.1% divider (_place_sensor_rail()): U3's share is 1.131mA, +0.830mA more,
    ~6.1mW at 7.4V -- ~0.09% of the average, under a minute more of runtime.
    """
    u1_ref, _ = place_tps7a4501(sch, X_U1, Y_U1, "VBAT", "GND", "+5V", U1_TOP, U1_BOTTOM, refs)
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
    fitted sensor and the ABD_IN UART TX (PB6 since firmware plan Task 8; PA8 before) idling HIGH, ABD-IN's stated 10k pull-up back-powers
    +5V_ABD to ~1.0V (0.23mA into R9+R10's 4.43k and ABD_OUT's 10k + 80k divider path), and
    PA3 sits at ~0.5V, under VIL 0.99V. If
    ABD-IN also clamps to the sensor's own supply (SONOTEC does not publish its input stage),
    the rail sits near 2.7V and PA3 near 1.4V: UNDEFINED, still not a dependable "air". UNTIL
    the supervisor firmware design's goal 7 lands (a one-way QUIET tap so firmware holds the
    last valid reading, plus the ABD_OUT pull-up moved to an always-on rail), the supervisor
    can read "liquid" from an unpowered sensor. The unpowered ABD05's pins need a measurement
    on a real sensor, which Task 5d's report and review ask Task 16 to make.

    Q3'S GATE DRIVE -- TASK 5d. Through Task 5c, QUIET (U27 pin 11, an SN74HC32 on +5V, the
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
      QUIET -> U55 unit 5 (74HCT04, a spare; sensors sheet) -> QUIET_N -> 47k ->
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
    -0.5/-1.3V) reads 3.2-5.9A, under half of IDM, with VBAT dipping to 5.36V from 6.0V and
    to 7.53V from 8.4V for tens of us (C17 22uF, Task 11 fix round 1; 5.46V and 7.62V at 10uF).
    TIMING AGAINST QUIET'S WINDOW (GATE block, C17 22uF since Task 11 fix round 1): Q3 is off
    (Vgs above -0.5V) 0.68-0.94ms after QUIET rises, and +5V_ABD is below 4.5V 1.11-1.96ms
    after it (0.98-1.83ms at 10uF), so the sensor runs that long into each dose. Q3 is on (Vgs
    past -2.5V) 72-108us after QUIET falls, and +5V_ABD settles to 10mV 17.8-22.0ms later
    (C14's soft start). Both edges are small beside the ~50ms guard
    and the 200ms shortest dose. The restart begins when the guard ENDS, so its ~20ms of
    settling falls in the gap before the next dose, not inside the guard; at the 4 doses/s
    maximum that gap can be shorter than the guard's own tolerance, and the rail may get only
    a few ms (the bench's 1ms and 5ms windows show no overshoot when it does).
    DISSIPATION: R8 holds VBAT whenever the NPN is on, i.e. whenever the rail runs:
    8.4V^2 / 99k = 0.71mW at VBAT max (1% low), 0.7% of an 0603's 100mW. Static cost while
    the rail runs: R8's <= 85uA from VBAT plus the NPN's ~90uA of base current from +5V --
    ~1.3mW at 7.4V, ~0.02% of the ~6.5W average draw (Step 9e), seconds of the ~12-13h runtime.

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
    model has no loop): SIGNED phase margin +79.3 to +90.3 deg over F1 0.6-8.5 ohm, C19
    4.7-22uF, crossover x0.5/x1/x2 about the calibrated point, sensor present or absent, with
    C17 at 22uF (Task 11 fix round 1; +65.7 to +88.6 deg at 10uF; +71.0 deg minimum at 12.9uF,
    22uF's derated worst case, a manual run). The model is generic and stays stable at 10uF
    too: it does not reproduce TI's 10uF minimum, which is the data sheet's rule, not the
    model's. The literal "move the divider and its 10nF cap after F1" control reads
    +28.2/+20.6/+7.3/-3.8 deg at the calibrated point (R_F1 0.6/1/3/8.5 ohm) and down to
    -20.9 deg at x2: unstable.
    Start-up and per-dose restart (abd_rail_startup.cir, QUIET gating U3 off for >=250ms per
    dose and on for as little as 1ms; since Task 5d with Q3 driven through the gate network
    above, not an ideal switch): no overshoot on +5V_ABD at any F1 resistance or C19;
    settles to 10mV in 17.8-22.0ms (1uF). The same file's THR block puts the overshoot
    threshold between 0.10uF (0.17-0.34V over) and 0.22uF (none) at the worst corner (C19
    22uF, F1 8.5 ohm), so 1uF keeps >=2x after X7R DC-bias loss. With 10nF its NEG block
    puts 5.59V (F1 3 ohm) and 6.55V (8.5 ohm) on the sensor's feed with C17 at 22uF (Task 11
    fix round 1; 5.73-6.28V at 10uF, 6.34V with Task 5c's idealised 2us switch). D1's
    breakdown is 6.40 V min at IR = 10 mA (Nexperia PTVSxS1UR series data sheet Rev. 3,
    10 January 2011, Table 9, PTVS5V0S1UR; Task 11 fix round 1 replaced PTVS5V0Z1USK, whose
    VBR(min) was also 6.4 V). So the 10uF figures, and 22uF's 3 ohm corner, are below it and
    D1 would not clamp them; 22uF's 8.5 ohm corner, 6.55V, is 0.15V past the minimum and could
    be partly clamped by a low-VBR part, hiding some of that bug's overshoot on a real board.
    The bench has no D1 and sees it whole, and the committed design (1uF) has none to hide.
    A sensor load step is recovered, not left: a 30mA step dips +5V_ABD by ~30mA x R_F1
    (39/85/226mV at 1.35/3/8.5 ohm; the STEP block) and the DC path restores it within
    4.7-11.2ms. (Before Task 5c that drop was permanent.)
    Dropout: U3's own pin now sits ABOVE the sense point by 60mA x R_F1 -- up to 5.190 +
    0.51 = 5.70V at the HIGH die corner with a hot 8.5-ohm F1. TI's full-range VDO at 100mA
    is 0.13V, so U3 needs 5.83V; 6.00V less Q3's 5mV leaves +165mV (+31mV if a
    134mV dose sag were present, which QUIET is meant to exclude). (6.00V was the 2S2P pack's
    required BMS floor until Step 9e; the NP-F packs' cut-off is vendor-claimed only, and the
    supervisor's rested floor, 6.70V (ruling F-R17; 6.55V before), is the documented one -- so 6.00V is now conservative.) Where dropout could occur
    the die is at its HIGH corner, so dropout pulls +5V_ABD down from 5.19V, never below
    4.80V.
    RATINGS THAT ARE NOW REQUIREMENTS (Task 11's BOM lock): with F1 tripped or +5V_ABD
    shorted the loop saturates and drives +5V_ABD_PRE to LDO3_IN - VDO, up to ~8.4V (TI
    SLVS720F VDO 0.06V at 1mA; abd_rail_startup.cir TRIP block: 8.39V). So C17 (22uF since
    Task 11 fix round 1; 25V), C18 (100nF) and C14 (1uF, PRE-to-ADJ) must be rated >= 16V X7R
    -- they saw <=5.35V before -- and all three carry it in their Value strings; F1's PPTC
    must have Vmax >= 15V (a tripped PPTC now holds ~VBAT, not ~5V; Bourns MF-NSMF012/016
    are 30V, but MF-NSMF035/075/110 are 6V and are excluded). U3's OUT is rated -20..20V and
    its ADJ sees at most 8.4V x 1.07/(1.07+3.36) = 2.0V statically.
    RECORDED EDGE CASE, NOT HANDLED: with F1 tripped C14 holds ~8.4V from PRE to ADJ. Q3
    turning off then pulls ADJ to about -1.2V as PRE decays (abd_rail_startup.cir TRIP block,
    gated at -7V by abd_rail_check.py; -1.6V with C17 at 10uF), inside TI's -7V. But a
    hard short of +5V_ABD_PRE to GND in that state would step ADJ to about -8.4V, past
    SLVS720F Sec.7.1's -7V, with only C14's ESR to limit the clamp current (Sec.8.3.5 asks
    for < 5mA). That is two faults deep (a tripped F1 AND a shorted C17/C18 or PRE trace);
    a Schottky from GND to ADJ would clamp it, and it is left to Jake whether that part is
    worth adding.
    Cost: divider current 1.21/1.07k = 1.131mA (0.301mA before), +0.830mA while U3 runs,
    ~6.1mW at 7.4V -- ~0.09% of the ~6.5W average draw (Step 9e), under a minute of the ~12-13h
    runtime.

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
    SMD1206B016TF 16,462 (30V); Bourns MF-NSMF016 is 0.70-6.0 ohm, inside the covered range.
    TASK 11 LOCKED F1 AS Bel Fuse 0ZCJ0016FF2E (Bel 0ZCJ series data sheet, Rev. 0ZCJ Sep2025,
    p.1 electrical characteristics at 23 C): IH 0.16 A, IT 0.45 A, Vmax 48 V, Imax 10 A, Rmin
    1.100 ohm, R1max 5.000 ohm (inside the covered 0.6-8.5 ohm), time to trip 0.30 s at 1.00 A.
    Its derating table (p.2, "0012 thru 0200") gives 60% at 70 C and 48% at 85 C: hold
    0.096 A at 70 C, ~0.10 A at the box's 66 C interior, still above the sensor's ~60 mA.
    The ABD05 asks for its supply to be rated to 200 mA: the hold (0.16 A) is under it, but
    the trip current (0.45 A at 23 C; Bourns' MF-NSMF016 was 0.37 A) is above it, so a fault
    drawing between the two may not trip F1. That was as true of the Bourns part; the
    trip current falls with temperature by the same table.

    D1 (PTVS5V0S1UR since Task 11 fix round 1, ruling R-L79; PTVS5V0Z1USK before, now
    discontinued; cathode(K)->+5V_ABD, anode(A)->GND): "Protect the lines of power supply
    against overvoltage!" (same datasheet quote). Cathode on the rail, anode on the return --
    the standard unidirectional-TVS orientation for a positive rail, so the device sits
    reverse-biased (blocking) in normal operation and only avalanches above its rated standoff
    voltage (FIX ROUND 1: this was wired backwards in the first commit -- anode on the rail,
    cathode on GND, which forward-biases it continuously instead; caught by review, since both
    pins are "passive"-typed and invisible to ERC -- see the placement site's own comment).
    PTVS5V0S1UR, from Nexperia's PTVSxS1UR series data sheet Rev. 3 (10 January 2011), Table 9
    (Tj = 25 C): VRWM 5.0 V; VBR 6.40/6.70/7.00 V min/typ/max at IR = 10 mA; IRM 5 uA typ,
    400 uA max at VRWM; VCL 9.2 V max at IPPM 43.5 A; PPPM 400 W (Table 5, 10/1000 us,
    IEC 61643-321); SOD123W (CFP3), pin 1 cathode. The rail sits at 4.80-5.19 V, up to
    0.19 V above VRWM, where the data sheet tabulates no leakage; its 400 uA maximum at VRWM
    is small against F1's 0.16 A hold. The design spec gives no absolute maximum for the
    ABD05, so whether a 6.4-7.0 V breakdown is below the sensor's own limit is not known
    from the documents; that is the same judgment call the PTVS5V0Z1USK carried, recorded in
    hardware/juicer/design-review.md BL-02.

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
                                cout_vals=("22uF 25V X7R", "100nF 16V X7R"))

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
    d1_pins = sch.place("Device", "D_Zener", d1, "PTVS5V0S1UR", X_D1, Y_D1, footprint=FOOTPRINT_TVS)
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

    C22'S RATING (Task 11 fix round 1, review M-9): 1 kV X7R, 1206 (KEMET C1206C103KDRACTU at
    BOM lock). An IEC 61000-4-2 discharge to the lid is 150 pF charged to 8 kV (contact) or
    15 kV (air): 1.2 uC or 2.25 uC. C22 is the only fast path between CHASSIS and GND, so
    in the limit all of that charge lands on it: 1.2 uC / 10 nF = ~120 V, 2.25 uC / 10 nF =
    ~225 V, decaying through R13 with tau = 10 ms. 1 kV keeps >= 4x over the air case. R13
    sees the same ~225 V for those milliseconds, above a 0603 thick-film part's working
    voltage (design-review BL-37). The owner ruled it a 1206 high-voltage part at layout
    (Task 11 sign-off, 2026-12-08); main-plan Task 12 made it one: Bourns CHV1206-FX-1004ELF,
    500 V working at 1 Mohm (FOOTPRINT_R_BOND above has the citation).
    """
    # Plan 2026-11-07 Task 8: 0.1 %, <= 25 ppm/C, the same series as the sensors sheet's 20k/10k
    # (one string, VBAT/4; Panasonic ERA-3AEB103V; hardware/part-selection.md Sec.10).
    r_sense = two_pin(sch, "Device", "R", "R", "10k 0.1% 25ppm", X_SENSE, Y_SENSE, "VBAT", "VBAT_SENSE", footprint=FOOTPRINT_R)
    c_sense = two_pin(sch, "Device", "C", "C", "100nF", X_SENSE + SAT_DX, Y_SENSE, "VBAT_SENSE", "GND", footprint=FOOTPRINT_C_SMALL)

    r_tie = two_pin(sch, "Device", "R", "R", "1M", X_TIE, Y_TIE, "GND", "CHASSIS", footprint=FOOTPRINT_R_BOND)
    c_tie = two_pin(sch, "Device", "C", "C", "10nF", X_TIE + SAT_DX, Y_TIE, "GND", "CHASSIS", footprint=FOOTPRINT_C_BOND)

    refs["vbat_sense"] = [r_sense, c_sense]
    refs["chassis_ref"] = [r_tie, c_tie]


def _place_annotations(sch):
    """Every `Sch.text()` note the brief asks for, in the same order as the steps that ask
    for them. STEP 9e rewrote NOTE1 (runtime), NOTE2 (battery entry; it was the charge
    interlock, deleted with the charger), NOTE3 (now unconditional) and NOTE4 (the dropout
    budget against the supervisor floor and the 135mV dose increment).
    """
    y = Y_NOTE1
    y = note_block(sch, [
        "RUNTIME (worst case, design spec Sec.7.4; Step 9e):",
        "Two NP-F L-series 2S packs, ideal-diode ORed. Average draw over a worst-case 4h session",
        "(5000 rewards x 2 doses, 50 % hold between doses) = 3.51 Ah / 4 h = 0.88 A.",
        "Runtime = 2 x C_usable / 0.88 A: ~12.0-13.5 h at 6.6 Ah packs, ~14-16 h at 7.8 Ah",
        "(80-90 % usable assumed, unmeasured: spec Sec.12 measures it per brand). A pack can be",
        "swapped while the other runs the box, so a session need not end on a flat pack.",
    ], X_NOTE, max(Y_NOTE1, y))

    y = note_block(sch, [
        "BATTERY ENTRY (Step 9e). Packs are charged OFF the box: there is no charger, no USB port and",
        "no charge interlock on this board. Each pack conductor enters through a feedthrough capacitor",
        "in the enclosure wall (FL1-FL4, case = CHASSIS): 4 x 10nF from the 0V system to CHASSIS at RF,",
        "no DC path -- the single DC reference is still the 1M || 10nF below (NOTE6). Then a 3 A fuse",
        "(F2/F3) and an LTC4414 ideal diode (U4/Q2, U5/Q5; SiRA01DP since Step 9g, LTC4414 since Step 9m)",
        "per pack onto VCELL,",
        "with a Schottky from GND on each fused pack node (NOTE9). J2 is vacant by design.",
        "PACKS MUST HAVE NO USB OR OTHER PORT besides the NP-F terminals (spec Sec.7.3): a cable in a",
        "seated pack's port bonds this board's 0V to whatever is on the other end -- the failure",
        "wl-shook documented and settled for a checklist line. A ported pack does not qualify.",
    ], X_NOTE, max(Y_NOTE2, y))

    y = note_block(sch, [
        "No switching regulator anywhere in this box. The motor runs from VBAT through linear",
        "current sources; every logic rail is an LDO; the ideal-diode controllers are linear (no",
        "charge pump, no oscillator). There is no charger.",
    ], X_NOTE, max(Y_NOTE3, y))

    y = note_block(sch, [
        "+5V LDO DROPOUT BUDGET -- design spec Sec.5.4's governing inequality, in full (Step 9e form):",
        "  VBAT_OFF - dV_dose >= 5.00V + V_dropout",
        "VBAT_OFF = 6.70V (ruling F-R17; 6.55V before): the supervisor's rested floor, read at VBAT",
        "between doses, when the drive",
        "holds 50 % (2 x 0.348A). A dose adds dV_dose = 0.664A x ~204mOhm = 135mV: pack + plate +",
        "wiring ~100mOhm (assumed, unmeasured for NP-F), fuse 33.75mOhm typ, ideal-diode FET <= 35mOhm,",
        "Q1 <= 35mOhm (Step 9e's SI4435DDY at VGS -4.5V). KEPT AS A BOUND since Step 9g: the SiRA01DP",
        "is <= 8.2mOhm, which makes it ~100mV; the 135mV the firmware budgets is not lowered.",
        "6.70V - 0.135V = 6.565V >= the 6.4V torque floor;",
        "the 165mV left covers ~5mV warm and the reading's own error, 143.9mV worst case at <=40C, <=1000h",
        "(hardware/part-selection.md Sec.10.6), which is why F-R17 raised the floor from 6.55V.",
        "135mV holds at 25C, a cold fuse and the ASSUMED 100mOhm; warm FETs add ~4mV (~6 % RDS(on) at",
        "40C), the fuse ~1mV at 0.9A (Littelfuse: 153mV typ at its 3A rating). Spec Sec.12 measures it.",
        "NP-F pack protection is vendor-claimed only (no vendor publishes thresholds): the supervisor",
        "floor and the per-pack fuse are this design's documented protection.",
        "U1 (TPS7A4501; U3's own case is NOTE7): budgeted at 0.30V, spec Sec.5.4's column. What bounds it is TI's",
        "full-range VDO at these rails' load (<=100mA): 0.13V MAX at 100mA (SLVS720F Sec.7.5 p.6).",
        "NOT the 1.5A figure (0.30V typ, 0.45V full-range max): a PMOS pass's dropout shrinks with",
        "load, unlike a bipolar-pass part's base-drive dropout floor -- see place_tps7a4501().",
        "6.565V >= 5.00V + 0.30V (5.30V required): satisfied, +1.265V to spare.",
        "A 7805-class part (~2V dropout, per brief) fails: 6.565V < 5.00V + 2.0V (7.00V required) --",
        "out of regulation only while a reward is being delivered, the worst possible failure signature.",
    ], X_NOTE, max(Y_NOTE4, y))

    y = note_block(sch, [
        "VBAT bulk capacitance does NOT fight the dose sag -- SPICE (Sec.5.4) shows the same sag at every",
        "value from 100uF to 2200uF, because a 200ms flat-top is far longer than any practical RC.",
        "The sag is purely I x R_pack. Bulk capacitance here is for the 1us gate edges and HF",
        "decoupling only.",
        "",
        "TH-001 (design spec Sec.7.5): VBAT runs 6.4-8.45V; a 16V X7R at 8.4V loses most of its",
        "capacitance. This board uses >=25V-rated X7R (1210 case) for bulk instead. Derating figure",
        "actually used (Task 11): the part's own Samsung characteristics sheet reads -44.7% at 8.45V,",
        "~12.2uF effective per 22uF part, not 22uF nominal (design-review BL-01).",
        "C0G/NP0 (no meaningful DC-bias loss at any voltage) is used for the separate HF cap.",
    ], X_NOTE, max(Y_NOTE5, y))

    y = note_block(sch, [
        "CHASSIS is the enclosure. Internal GND floats relative to it and is referenced at EXACTLY",
        "ONE POINT, here, through 1M ohm || 10nF (R/C above). This is the ONLY GND<->CHASSIS",
        "connection anywhere on this board -- a second one is a ground loop, and a netlist reads as",
        "connected either way, so nothing downstream would catch it. Any other sheet's shield/earth",
        "bond must land on CHASSIS, never directly on GND.",
    ], X_NOTE, max(Y_NOTE6, y))

    # TASK 5c -- the requirements Task 11's BOM lock must carry, on the sheet itself.
    y = note_block(sch, [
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
        "Fig.34): signed PM +79.3..+90.3 deg over F1 0.6-8.5 ohm, C19 4.7-22uF, C17 22uF; no overshoot at any restart.",
        "RATINGS FOR BOM LOCK: with F1 tripped the loop drives +5V_ABD_PRE to ~VBAT (8.4V), so C14, C17 and",
        "C18 must be >= 16V X7R (their Values say so), and F1's PPTC Vmax >= 15V (6V-rated PPTCs excluded).",
        "U3's pin sits up to 60mA x R_F1 above +5V_ABD (<=5.70V): +165mV of headroom at VBAT 6.00V (< the 6.70V floor).",
        "OPEN, two faults deep: F1 tripped AND +5V_ABD_PRE shorted would step ADJ to ~-8.4V (TI abs max -7V).",
    ], X_NOTE, max(Y_NOTE7, y))

    # TASK 5d -- Q3's gate drive. See _place_sensor_rail().
    y = note_block(sch, [
        "Q3'S GATE DRIVE (Task 5d). QUIET is 5V logic and Q3's source is VBAT, so QUIET cannot drive Q3's gate",
        "itself: through Task 5c it held Vgs at -1.0..-3.4V and Q3 never turned off. Now: QUIET -> a spare 74HCT04",
        "unit on the sensors sheet (U55 unit 5 since fw Task 9) -> QUIET_N -> R11 47k -> Q4 2N3904 (E to GND) ->",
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
    ], X_NOTE, max(Y_NOTE8, y))

    y = note_block(sch, [
        "POWER-PATH PROTECTION (Step 9g, ruling R-L63; the row above; hardware/spice/power_path.py).",
        "Q1's gate is soft-started: PWR_SW -> 100k -> PWR_GATE, 100nF to VCELL, 10nF to VBAT. Switch-on",
        "inrush ~1.3A (63-85A hard-switched); switch-off takes ~20ms, and nothing depends on it being fast.",
        "Q1, Q2, Q5 are SiRA01DP (IDM -150A at 100us): a short across the supplying pack's plate feeds",
        "VBAT's bulk backwards through Q1 and the ideal-diode FET at up to ~94A (10nH lead; 65A at",
        "0.1uH) for 4-32us before the LTC4414 turns the FET off (ADI's model); the SI4435DDY's IDM was 50A.",
        "A Schottky (MBRS540T3G) from GND on each fused pack node gives the lead's current a path at",
        "turn-off: PACK_x stays above ~-0.8V, not -14.6V (VIN abs min -14V). STEP 9m (ruling R-L75):",
        "U4/U5 are LTC4414s, which turn the shorted pack's FET off with VCELL >= 5.70V, inside their 3.0V",
        "minimum; the LTC4412HV they replace let VCELL dip below its 2.5V range. The 1k in each gate",
        "(R15, R16) was fitted for the LTC4412HV's pin below ground and is kept (spec Sec.14).",
        "Pack A's takeover and two packs sharing are unsimulated with the LTC4414: spec Sec.12 bench row.",
    ], X_NOTE, max(Y_NOTE9, y))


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
    _place_pack_inputs(sch, refs)
    _place_linear_rails(sch, refs)
    _place_sensor_rail(sch, refs)
    _place_vbat_sense_and_chassis_ref(sch, refs)
    _place_pack_entry(sch, refs)         # Step 9e -- after the rest, so no earlier ref moves
    _place_power_path_protection(sch, refs)   # Step 9g -- last, for the same reason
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
    #   PACK_A, PACK_B (Step 9e): U4/U5's VIN pins are power_in-typed (LTC4412xS6 then,
    #     wl-juicer:LTC4414 since Step 9m, typed the same), and
    #     everything else on those nets (fuse, FET drain, R, C) is passive -- flagged.
    #   VCELL, CHASSIS: every pin checked on each of these is passive- or input-typed
    #     (switch contacts, FET source/drain, R/C, the controllers' SENSE = input) -- no power_in
    #     pin anywhere on either, so ERC's power_pin_not_driven rule has
    #     nothing to fire on regardless of a flag -- none added. Verified empirically
    #     against the real `kicad-cli sch erc` run (the same run that found the LDO3_IN gap
    #     above), not merely reasoned here -- see task-5-report.md.
    sch.power_flag("VBAT", GRID(X_PWRFLAG0), GRID(Y_PWRFLAG))
    sch.power_flag("GND", GRID(X_PWRFLAG0 + PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("+5V_ABD", GRID(X_PWRFLAG0 + 2 * PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("LDO3_IN", GRID(X_PWRFLAG0 + 3 * PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("PACK_A", GRID(X_PWRFLAG0 + 4 * PWRFLAG_DX), GRID(Y_PWRFLAG))
    sch.power_flag("PACK_B", GRID(X_PWRFLAG0 + 5 * PWRFLAG_DX), GRID(Y_PWRFLAG))

    lock_unit_footprints(sch)       # Task 11: every unit carries its footprint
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
    # Step 9h (ruling R-L66): R13/C22, the GND-CHASSIS bond, are in the BNC loops'
    # published designator map; refuse to write a sheet that moved them.
    check_generated("power", refs)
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
