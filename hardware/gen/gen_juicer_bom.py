"""Generator for hardware/juicer/juicer-bom.csv -- the locked bill of materials (Task 11).

WHERE THE MPN LIVES. The spec (§13, the SN74HC74 note): "The schematic's symbols carry the
value `74HC74` only, as every other part's do; the MPN is the BOM's." So the schematic stays
as it is and this file holds the one table that turns each (Value, Footprint) the schematic
uses into an orderable part. kicad-cli supplies the references and quantities; nothing here
re-derives them.

    python3 hardware/gen/gen_juicer_bom.py      (needs kicad-cli; writes juicer-bom.csv)

THE LINES. One line per orderable part number. Schematic values that resolve to the same MPN
share a line, and the line lists every value it covers (e.g. GCM188R71H104KA57D covers
"100nF", "100nF X7R 50V", "100nF 16V X7R" and so on: a 50 V X7R part meets each of them).
Lines come in four placements:

    PCBWay SMT / PCBWay THT   on the board, bought and fitted by PCBWay turnkey (by MPN)
    Off-board                 a schematic symbol marked off-board (BT1, BT2, FL1-FL4, SW1, SW8-SW10): bought
                              separately and fitted at build, never by PCBWay
    Hand-fit at build         the pass devices Q12/Q19 and their heatsinks HS1/HS2 (on the
                              board, but fitted by hand with their insulator stack; review
                              M-8), and items with no symbol: fuse inserts, the bypass shunt,
                              the Sil-Pads, shoulder washers, screws and nuts
    Not fitted                DNP lands (none since Step 9n fix round 1: the index gate's links became headers)

The PCBWay upload's Description marks every line a ruling or the timed model fixed "NO
SUBSTITUTION: <MPN> only (<ruling>)" (NO_SUBSTITUTION below; review I-1, ruling R-L79).
    Harness / Mechanical      no symbol: cable-side connectors, cables, the pump, ferrites, the
                              the enclosure, plates, the vent filter, the barb unions (spec §7.2,
                              §7.5, §8; hardware/part-selection.md)

Every cell is filled; tests/test_bom.py checks that, and that the references here are
exactly the schematic's, once each.

Sources for each choice are in hardware/procurement-check.md (DigiKey Product Information
v4, read-only lookups on 2026-12-08: lifecycle, stock and price).
"""
from __future__ import annotations

import csv
import io
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCH = ROOT / "hardware" / "juicer" / "juicer.kicad_sch"
OUT = ROOT / "hardware" / "juicer" / "juicer-bom.csv"
# The same assembled lines in PCBWay's turnkey upload format (kicad-happy pcbway skill: Line#,
# Qty, Designator, MPN, Manufacturer, Description, Package, Type). Off-board and loose items
# are not PCBWay's and are left out of it.
OUT_PCBWAY = ROOT / "hardware" / "juicer" / "juicer-bom-pcbway.csv"
PCBWAY_COLUMNS = ["Line#", "Qty", "Designator", "MPN", "Manufacturer", "Description", "Package", "Type"]

COLUMNS = ["Line", "References", "Qty", "Schematic value", "Footprint", "Placement", "DNP",
           "Manufacturer", "MPN", "Supplier", "Supplier PN", "Notes"]

DK = "DigiKey"

# (Value, footprint name without library) -> part key. Every on-board and off-board symbol
# group kicad-cli reports must appear here; gen fails on any it does not know.
V = {
    # ---- capacitors -------------------------------------------------------------------
    ("22uF 25V X7R", "C_1210_3225Metric"): "C22U25",
    ("100nF C0G/NP0 50V", "C_1206_3216Metric"): "C100N_C0G",
    ("10nF", "C_0603_1608Metric"): "C10N",
    ("10nF", "C_1206_3216Metric"): "C10N_1KV",
    ("10nF 50V X7R", "C_0603_1608Metric"): "C10N",
    ("10nF C0G", "C_0603_1608Metric"): "C10N_C0G",
    ("10uF", "C_0805_2012Metric"): "C10U25",
    ("100nF", "C_0603_1608Metric"): "C100N",
    ("100nF 16V X7R", "C_0603_1608Metric"): "C100N",
    ("100nF X7R 50V", "C_0603_1608Metric"): "C100N",
    ("100nF 50V X7R", "C_0603_1608Metric"): "C100N",
    ("100nF X7R", "C_0603_1608Metric"): "C100N",
    ("1uF 16V X7R", "C_0603_1608Metric"): "C1U",
    ("1uF", "C_0603_1608Metric"): "C1U",
    ("1uF", "C_1206_3216Metric"): "C1U_1206",
    ("27pF", "C_0603_1608Metric"): "C27P",
    ("1nF", "C_0603_1608Metric"): "C1N",
    ("220nF", "C_0603_1608Metric"): "C220N",
    ("270nF X7R", "C_0603_1608Metric"): "C270N",
    ("1.5nF C0G", "C_0603_1608Metric"): "C1N5",
    ("470nF X7R", "C_0603_1608Metric"): "C470N",
    # ---- diodes, protection, ferrites -------------------------------------------------
    ("PTVS5V0S1UR", "Nexperia_CFP3_SOD-123W"): "D1",
    ("MBRS540T3G", "D_SMC"): "MBRS540",
    ("BAT54,215", "SOT-23"): "BAT54",
    ("Health check (momentary only)", "LED_0603_1608Metric"): "LED",
    ("1N4148W", "D_SOD-123"): "1N4148W",
    ("TPD2E1B06DRLR", "SOT-563"): "TPD2E1B06",
    ("150mA hold, Vmax>=15V (1206 PPTC class, MPN BOM-locked later)",
     "Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder"): "PPTC",
    ("0297003.WXNV (MINI 297, 3A)", "Fuseholder_Blade_Mini_Keystone_3568"): "FUSEHOLDER",
    ("531102B02500G", "Heatsink_AAVID_Extruded_531102B02500G_34.9x12.7mm_H38.1mm"): "HEATSINK",
    # ---- connectors ---------------------------------------------------------------------
    ("Pack A in (from FL1/FL2; NP-F plate A)", "JST_VH_B2P-VH_1x02_P3.96mm_Vertical"): "VH2",
    ("Pack B in (from FL3/FL4; NP-F plate B)", "JST_VH_B2P-VH_1x02_P3.96mm_Vertical"): "VH2",
    ("Encoder_5W", "Encoder_5W_Keyed"): "PH5",
    ("PumpMotor_4W", "PumpMotor_4W_Keyed"): "XH4",
    ("ABD05_Pigtail_5W", "ABD05_Pigtail_5W_Keyed"): "XH5",
    ("FLOAT_SW", "PinHeader_1x02_P2.54mm_Vertical"): "HDR2",
    ("BYPASS_JP", "PinHeader_1x02_P2.54mm_Vertical"): "HDR2",
    ("SWD", "PinHeader_1x04_P2.54mm_Vertical"): "HDR4",
    ("IDX_SEL_A", "PinHeader_1x03_P2.54mm_Vertical"): "HDR3",
    ("IDX_SEL_B", "PinHeader_1x03_P2.54mm_Vertical"): "HDR3",
    ("PRIME/PURGE panel leads", "Molex_Micro-Fit_3.0_43045-0412_2x02_P3.00mm_Vertical"): "MF4",
    ("Power switch panel leads", "Molex_Micro-Fit_3.0_43650-0315_1x03_P3.00mm_Vertical"): "MF3",
    # ---- transistors --------------------------------------------------------------------
    ("SIRA01DP-T1-GE3", "PowerPAK_SO-8_Single"): "SIRA01",
    ("AO3401A", "SOT-23"): "AO3401A",
    ("2N3904", "TO-92"): "2N3904",
    ("IRF9540N", "TO-220-3_Vertical"): "IRF9540N",
    ("IRLZ44N", "TO-220-3_Vertical"): "IRLZ44N",
    ("IRL510PBF", "TO-220-3_Vertical"): "IRL510",
    ("2N7002-7-F", "SOT-23"): "2N7002",
    ("AO3400A", "SOT-23"): "AO3400A",
    # ---- resistors ----------------------------------------------------------------------
    **{(v, "R_0603_1608Metric"): k for v, k in (
        ("10k", "R10K"), ("12.7k", "R12K7"), ("4.02k", "R4K02"), ("6.98k", "R6K98"),
        ("100k", "R100K"), ("3.36k 0.1% 25ppm", "R3K36P1"), ("1.07k 0.1% 25ppm", "R1K07P1"),
        ("47k", "R47K"), ("10k 0.1% 25ppm", "R10KP1"), ("1M", "R1M"), ("1k", "R1K"),
        ("100 1%", "R100"), ("470", "R470"), ("100", "R100"),
        ("10M", "R10M"), ("22k", "R22K"), ("510k", "R510K"), ("330", "R330"),
        ("820k 1%", "R820K"), ("4.7k", "R4K7"), ("100R", "R100"), ("470R", "R470"),
        ("470R 1%", "R470"), ("33k", "R33K"), ("20k 0.1% 25ppm", "R20KP1"), ("20k", "R20K"),
        ("2.2k 1%", "R2K2"), ("10k 1%", "R10K"), ("12.4k 0.1% 25ppm", "R12K4P1"), ("4.02k 0.1% 25ppm", "R4K02P1"))},
    ("0.33R 1%", "R_1206_3216Metric"): "R0R33",
    ("43R 1% 1W", "R_2512_6332Metric"): "R43_1W",
    ("1M", "R_1206_3216Metric"): "R1M_HV",
    # ---- switches, test points ----------------------------------------------------------
    ("DIP preset bits 0-7", "SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm"): "DIP8",
    ("DIP preset bits 8-15", "SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm"): "DIP8",
    ("PRIME (momentary, forward)", "SW_PUSH_6mm"): "TACT",
    ("PURGE (momentary, reverse)", "SW_PUSH_6mm"): "TACT",
    ("Health check (momentary, press-to-light)", "SW_PUSH_6mm"): "TACT",
    ("B3F-1002-G", "SW_PUSH_6mm_H4.3mm"): "B3F1002",
    ("5000", "TestPoint_Keystone_5000-5004_Miniature"): "TP_RED",
    ("5001", "TestPoint_Keystone_5000-5004_Miniature"): "TP_BLK",
    # ---- ICs ----------------------------------------------------------------------------
    ("TPS7A4501KTT", "TO-263-5_TabPin3"): "TPS7A45",
    ("LTC4414IMS8#TRPBF", "MSOP-8_3x3mm_P0.65mm_ADI-MS8"): "LTC4414",
    ("SN74HCT14D", "SOIC-14_3.9x8.7mm_P1.27mm"): "HCT14",
    ("SN74HC157N", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC157",
    ("74HC4060", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC4060",
    ("74HC193", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC193",
    ("74HC123D,653", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC123",
    ("SN74HC08N", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC08",
    ("74HC00", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC00",
    ("74HC165", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC165",
    ("SN74HC32N", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC32",
    ("74HC86", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC86",
    ("74HC74", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC74",
    ("SN74HC27N", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC27",
    ("SN74HC20N", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC20",
    ("SN74LVC3G34DCTR", "SSOP-8_2.95x2.8mm_P0.65mm"): "LVC3G34",
    ("SN74LVC2G08IDCTRQ1", "SSOP-8_2.95x2.8mm_P0.65mm"): "LVC2G08",   # Step 9p, the stall hold
    ("SN74LVC1G08DBVR", "SOT-23-5"): "LVC1G08",      # Step 9t fix round 2, the request hold-off
    ("74HC191", "SOIC-16_3.9x9.9mm_P1.27mm"): "HC191",
    ("MCP6002", "SOIC-8_3.9x4.9mm_P1.27mm"): "MCP6002",
    ("74HC11", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC11",
    ("74HC14", "SOIC-14_3.9x8.7mm_P1.27mm"): "HC14",
    ("74HCT04", "SOIC-14_3.9x8.7mm_P1.27mm"): "HCT04",
    ("STM32G030C8Tx", "LQFP-48_7x7mm_P0.5mm"): "STM32",
    ("11.0592MHz", "Crystal_HC49-4H_Vertical"): "XTAL",
    # ---- the fiber links (Step 9o Part A) -------------------------------------------------
    ("HFBR-2412TZ", "Broadcom_HFBR-x41xTZ_ST_Threaded"): "HFBR2412",
    ("HFBR-1414TZ", "Broadcom_HFBR-x41xTZ_ST_Threaded"): "HFBR1414",
    # ---- off-board symbols ----------------------------------------------------------------
    ("NP-F L-series 2S pack, port-less (any qualified vendor)", ""): "NPF",
    ("4400-093LF (10nF, 10A)", ""): "FEEDTHRU",
    ("Power switch (panel toggle, SPDT)", ""): "SW_PANEL",
    ("PRIME panel switch (momentary, forward)", ""): "PB_PANEL",
    ("PURGE panel switch (momentary, reverse)", ""): "PB_PANEL",
    ("PURGE panel switch (stays in, reverse)", ""): "PB_PANEL_LATCH",
}

# part key -> (Manufacturer, MPN, Supplier, Supplier PN, Notes)
P = {
    "C22U25": ("Samsung Electro-Mechanics", "CL32B226KAJNNNE", DK, "1276-3392-1-ND",
               "VBAT bulk (TH-001, >= 25 V) and, since Task 11 fix round 1, the three LDO "
               "outputs C7/C12/C17 (TPS7A4501 >= 10 uF after DC bias; design-review BL-35). "
               "Samsung's sheet: -44.7 % at 8.45 V, -23.3 % at 5.3 V, -7.6 % at 3.3 V"),
    "C100N_C0G": ("Murata", "GRM31C5C1H104JA01L", DK, "490-6505-1-ND",
                  "C3, VBAT HF. No 100 nF C0G 50 V exists in 0603 at DigiKey; footprint moved to "
                  "1206 at Task 11"),
    "C10N": ("Murata", "GCM188R71H103KA37D", DK, "490-4778-1-ND", "50 V X7R"),
    "C10N_C0G": ("Murata", "GCM1885C1H103JA16D", DK, "490-GCM1885C1H103JA16DCT-ND",
                 "C214, the reward input's lit-width filter (Step 9o fix round 1, I-2): C0G 5 %, "
                 "no bias or ageing loss"),
    "C10N_1KV": ("KEMET", "C1206C103KDRACTU", DK, "399-C1206C103KDRACTUCT-ND",
                 "C22, the GND-CHASSIS bond: 1 kV X7R for an ESD hit on the lid "
                 "(design-review BL-36)"),
    "C10U25": ("Murata", "GRM21BR61E106KA73L", DK, "490-5523-1-ND",
               "25 V X5R: C5, C10 and C15 sit on VBAT/LDO3_IN (TH-001)"),
    "C100N": ("Murata", "GCM188R71H104KA57D", DK, "490-4779-1-ND",
              "50 V X7R; meets every 100 nF value on the sheets (16 V, 50 V, X7R)"),
    "C1U": ("Murata", "GCM188R71C105KA64D", DK, "490-5241-1-ND", "16 V X7R"),
    "C1U_1206": ("KEMET", "C1206C105K3RACTU", DK, "399-C1206C105K3RACTUCT-ND", "C98, 25 V X7R"),
    "C27P": ("KEMET", "C0603C270J5GACTU", DK, "399-C0603C270J5GACTUCT-ND",
             "Y1 load caps, C0G, for the crystal's CL = 18 pF; and the encoder input filters "
             "C203-C205 (Step 9n fix round 1)"),
    "C1N": ("Murata", "GCM1885C1H102JA16D", DK, "490-4768-1-ND", "C0G: 74HC123 timing, the PRIME/PURGE lead filters, and GL's RC (C207)"),
    "C220N": ("Murata", "GCM188R71E224KA55D", DK, "490-4935-1-ND", "25 V X7R, 74HC123 timing"),
    "C270N": ("Murata", "GCM188R71C274KA37D", DK, "490-16405-1-ND", "16 V X7R, hold RC (R-L55)"),
    "C1N5": ("KEMET", "C0603C152J5GACTU", DK, "399-C0603C152J5GACTUCT-ND",
             "C0G 5 %, op-amp compensation (Step 9n)"),
    "C470N": ("Murata", "GCM188R71C474KA55D", DK, "490-4775-1-ND", "16 V X7R, VREF"),
    "D1": ("Nexperia", "PTVS5V0S1UR,115", DK, "1727-5229-1-ND",
           "sensor-rail TVS, R-L79 (replaces the discontinued PTVS5V0Z1USK): VRWM 5.0 V, "
           "VBR 6.40 V min, VCL 9.2 V at 43.5 A (Nexperia PTVSxS1UR Rev. 3, Table 9)"),
    "MBRS540": ("onsemi", "MBRS540T3G", DK, "MBRS540T3GOSCT-ND", "surge Schottkys (Step 9g)"),
    "BAT54": ("Nexperia", "BAT54,215", DK, "1727-2900-1-ND", ""),
    "LED": ("Lite-On", "LTST-C191KGKT", DK, "160-1446-1-ND", "green, health-check LED"),
    "1N4148W": ("Diodes Incorporated", "1N4148W-7-F", DK, "1N4148W-FDICT-ND", "HOLD fast turn-off"),
    "TPD2E1B06": ("Texas Instruments", "TPD2E1B06DRLR", DK, "296-37298-1-ND",
                  "PRIME/PURGE leads (J13) and encoder (J6, Step 9n fix round 1) ESD"),
    "PPTC": ("Bel Fuse", "0ZCJ0016FF2E", DK, "5923-0ZCJ0016FF2ECT-ND",
             "F1: 160 mA hold, 48 V max, 1206; one of the ledger's named candidates "
             "(Vmax >= 15 V). The schematic value still says 'MPN BOM-locked later'"),
    "FUSEHOLDER": ("Keystone Electronics", "3568", DK, "36-3568-ND",
                   "holder only; the 0297003.WXNV fuse inserts are a separate line"),
    "HEATSINK": ("Boyd", "531102B02500G", DK, "HS352-ND",
                 "38.1 mm tall, 10.4 C/W (Step 9n), one per IRL510 (R-L57). HAND-FIT with Q12/Q19, not by PCBWay: the IRL510's "
                 "tab is its drain and must be insulated from the heatsink (design-review "
                 "BL-26)"),
    "VH2": ("JST", "B2P-VH", DK, "455-1639-ND", "pack inputs; mate VHR-2N"),
    "MF4": ("Molex", "0430450413", DK, "WM2649-ND",
            "J13; Micro-Fit 3.0 2x2, gold (dry-circuit contacts); mate 0430250400"),
    "MF3": ("Molex", "0436500316", DK, "WM1923-ND",
            "J14; Micro-Fit 3.0 1x3, gold (dry-circuit contacts); mate 0436450300"),
    "PH5": ("JST", "B5B-PH-K-S", DK, "455-1707-ND", "encoder; mate PHR-5 on the pump's own encoder leads"),
    "XH4": ("JST", "B4B-XH-A", DK, "455-B4B-XH-A-ND", "motor; mate XHP-4 (Task 11 land)"),
    "XH5": ("JST", "B5B-XH-A", DK, "455-B5B-XH-A-ND",
            "ABD05 slot; fitted, sensor not (spec §6.4)"),
    "HDR2": ("Würth Elektronik", "61300211121", DK, "732-5315-ND",
             "J9 float switch, J10 bypass link"),
    "HDR4": ("Würth Elektronik", "61300411121", DK, "732-5317-ND", "J11 SWD"),
    "HDR3": ("Würth Elektronik", "61300311121", DK, "732-5316-ND",
             "index-gate selects (Step 9n fix round 1): one shunt each, parked on pin 1 = bypass"),
    "SIRA01": ("Vishay Siliconix", "SIRA01DP-T1-GE3", DK, "SIRA01DP-T1-GE3CT-ND", "R-L67"),
    "AO3401A": ("Alpha & Omega Semiconductor", "AO3401A", DK, "785-1001-1-ND", ""),
    "AO3400A": ("Alpha & Omega Semiconductor", "AO3400A", DK, "785-1000-1-ND",
                "Q201/Q202, the fiber LEDs' low-side switches (Step 9o): RDS(on) < 32 mOhm at 4.5 V; Q203, the motor "
                "cut-off (Step 9t). "
                "Alpha & Omega's part only: other makers sell parts under the same name"),
    "HFBR2412": ("Broadcom", "HFBR-2412TZ", DK, "516-2055-ND",
                 "U204, the reward receiver, threaded ST (Step 9o; AV02-0176EN). Farnell 1247650. "
                 "Ships without the nut: see the C&K 472706201 line. ASSEMBLY: keep Broadcom's protective port plug "
                 "on while soldering; no acetone, MEK or halogenated cleaners (AV02-0176EN, Handling "
                 "and Design Information). SEATING (the owner, 2026-12-19, design-review BL-43): PCBWay solders U204, U206 and U207 with their faces clamped to the lab's seating fixture SF1 (hardware/juicer/fixture.dxf, fixture.step; floorplan.md Sec.2.2); the instruction is on the PCBWay upload's line (PCBWAY_ASSEMBLY) and in the order's assembly remarks (hardware/juicer/pcbway-assembly-remarks.txt)"),
    "HFBR1414": ("Broadcom", "HFBR-1414TZ", DK, "516-2039-ND",
                 "U206 witness and U207 status transmitters, threaded ST (Step 9o; AV02-0176EN). "
                 "Farnell 1247627. ASSEMBLY: keep Broadcom's protective port plug on while soldering; "
                 "no acetone, MEK or halogenated cleaners (AV02-0176EN, Handling and Design Information). "
                 "SEATING (the owner, 2026-12-19, design-review BL-43): PCBWay solders U204, U206 and U207 with their faces clamped to the lab's seating fixture SF1 (hardware/juicer/fixture.dxf, fixture.step; floorplan.md Sec.2.2); the instruction is on the PCBWay upload's line (PCBWAY_ASSEMBLY) and in the order's assembly remarks (hardware/juicer/pcbway-assembly-remarks.txt)"),
    "R43_1W": ("YAGEO", "RC2512FK-0743RL", DK, "13-RC2512FK-0743RLCT-ND",
               "R213/R215, 1 % 1 W 2512: the fiber LEDs' 61-87 mA (Step 9o)"),
    "R2K2": ("Panasonic", "ERJ-3EKF2201V", DK, "P2.20KHCT-ND", "R19, the reward receiver's pull-up, 1 %"),
    "R12K4P1": ("Panasonic", "ERA-3AEB1242V", DK, "P12.4KDBCT-ND",
                "U1's top, 0.1 % 25 ppm, one series with its bottom (Step 9o: +5V inside 4.75-5.25 V)"),
    "R4K02P1": ("Panasonic", "ERA-3AEB4021V", DK, "P4.02KDBCT-ND",
                "U1's bottom, 0.1 % 25 ppm, one series with its top (Step 9o)"),
    "2N3904": ("onsemi", "2N3904BU", DK, "2N3904FS-ND", "TO-92 bulk, straight leads"),
    "IRF9540N": ("Infineon", "IRF9540NPBF", DK, "IRF9540NPBF-ND", ""),
    "IRLZ44N": ("Infineon", "IRLZ44NPBF", DK, "IRLZ44NPBF-ND", ""),
    "IRL510": ("Vishay Siliconix", "IRL510PBF", DK, "IRL510PBF-ND",
               "pass devices, logic level (Step 9n: an IRF510 needs more gate voltage than a 5 V op-amp has). HAND-FIT with HS1/HS2: Sil-Pad, shoulder washer, screw and nut "
               "are the hand-fit lines below (design-review BL-26)"),
    "2N7002": ("Diodes Incorporated", "2N7002-7-F", DK, "2N7002-FDICT-ND", "HOLD switch"),
    "R10K": ("Panasonic", "ERJ-3EKF1002V", DK, "P10.0KHCT-ND", "1 %"),
    "R12K7": ("Panasonic", "ERJ-3EKF1272V", DK, "P12.7KHCT-ND", "1 %"),
    "R4K02": ("Panasonic", "ERJ-3EKF4021V", DK, "P4.02KHCT-ND", "1 %"),
    "R6K98": ("Panasonic", "ERJ-3EKF6981V", DK, "P6.98KHCT-ND", "1 %"),
    "R100K": ("Panasonic", "ERJ-3EKF1003V", DK, "P100KHCT-ND", "1 %"),
    "R3K36P1": ("Vishay Dale", "TNPW06033K36BEEA", DK, "541-TNPW06033K36BEEACT-ND",
                "R9; 0.1 % 25 ppm thin film, same series as R10 so the TCRs track. Panasonic "
                "ERA-3AEB3361V is not listed at DigiKey"),
    "R1K07P1": ("Vishay Dale", "TNPW06031K07BEEA", DK, "541-TNPW06031K07BEEACT-ND",
                "R10; 0.1 % 25 ppm, same series as R9"),
    "R47K": ("Panasonic", "ERJ-3EKF4702V", DK, "P47.0KHCT-ND", "1 %"),
    "R10KP1": ("Panasonic", "ERA-3AEB103V", DK, "P10KDBCT-ND", "VBAT string, 0.1 % (part-selection §10.5)"),
    "R1M": ("Panasonic", "ERJ-3EKF1004V", DK, "P1.00MHCT-ND", "1 %"),
    "R1K": ("Panasonic", "ERJ-3EKF1001V", DK, "P1.00KHCT-ND", "1 %"),
    "R100": ("Panasonic", "ERJ-3EKF1000V", DK, "P100HCT-ND", "1 %; includes R17 (R-L68)"),
    "R470": ("Panasonic", "ERJ-3EKF4700V", DK, "P470HCT-ND", "1 %"),
    "R10M": ("YAGEO", "RC0603FR-0710ML", DK, "311-10.0MHRCT-ND", "1 %"),
    "R22K": ("Panasonic", "ERJ-3EKF2202V", DK, "P22.0KHCT-ND", "1 %"),
    "R510K": ("Panasonic", "ERJ-3EKF5103V", DK, "P510KHCT-ND", "1 %"),
    "R330": ("Panasonic", "ERJ-3EKF3300V", DK, "P330HCT-ND", "1 %"),
    "R820K": ("Panasonic", "ERJ-3EKF8203V", DK, "P820KHCT-ND", "R58, hold RC, 1 % (R-L55)"),
    "R4K7": ("Panasonic", "ERJ-3EKF4701V", DK, "P4.70KHCT-ND", "1 %"),
    "R33K": ("Panasonic", "ERJ-3EKF3302V", DK, "P33.0KHCT-ND", "1 %"),
    "R20KP1": ("Panasonic", "ERA-3AEB203V", DK, "P20KDBCT-ND", "VBAT string, 0.1 % (part-selection §10.5)"),
    "R20K": ("Panasonic", "ERJ-3EKF2002V", DK, "P20.0KHCT-ND", "1 %"),
    "R0R33": ("Panasonic", "ERJ-8BQFR33V", DK, "P17627CT-ND", "current sense, 1 %, 1/2 W"),
    "R1M_HV": ("Bourns", "CHV1206-FX-1004ELF", DK, "CHV1206-FX-1004ELFCT-ND",
               "R13, across C22 (the GND-CHASSIS bond): sees ~225 V for ms in an ESD event. "
               "CHV series REV. 03/21 p.1: 800 V max working, 1600 V overload; 500 V at 1 Mohm "
               "by sqrt(PR). Owner ruling at Task 11 sign-off; design-review BL-37"),
    "SW_PANEL": ("E-Switch", "100SP1T1B1M1REH", DK, "EG2351-ND",
                 "SW1, OFF-BOARD, on the panel: SPDT toggle, gold contacts (dry circuit), "
                 "epoxy seal, 1/4-40 bushing. Insulate its lugs"),
    "PB_PANEL": ("APEM", "ISR3SAD200", DK, "679-1094-ND",
                 "SW8 PRIME, SW9 PURGE, OFF-BOARD, on the panel: momentary NO, gold contacts, "
                 "plastic body, 13.60 mm cut-out with a flat (12.90 mm), IP67. Insulate the terminals"),
    "PB_PANEL_LATCH": ("APEM", "IPR1SAD2", DK, "679-1099-ND",
                       "SW10, OFF-BOARD, on the panel, across SW9: PURGE, press on, press off (Step 9v). Gold "
                       "contacts, IP67, 13.60 mm cut-out with a flat (12.90 mm). Bezel is metal: insulate the lugs"),
    "DIP8": ("CTS", "206-8ST", DK, "CT2068ST-ND", "preset DIP switches"),
    "TACT": ("Omron (Aratas)", "B3F-1000", DK, "SW400-ND", "6 mm tact"),
    "B3F1002": ("Omron (Aratas)", "B3F-1002-G", DK, "SW787-ND", "tube-reset (part-selection §11.6)"),
    "TP_RED": ("Keystone Electronics", "5000", DK, "36-5000-ND", "TP1 (part-selection §14.3)"),
    "TP_BLK": ("Keystone Electronics", "5001", DK, "36-5001-ND", "TP2"),
    "TPS7A45": ("Texas Instruments", "TPS7A4501KTTR", DK, "296-24782-1-ND", ""),
    "LTC4414": ("Analog Devices", "LTC4414IMS8#TRPBF", DK, "LTC4414IMS8#TRPBFCT-ND", "R-L75"),
    "HCT14": ("Texas Instruments", "SN74HCT14DR", DK, "296-14864-1-ND",
              "SN74HCT14D (tube) is Obsolete"),
    "HC157": ("Texas Instruments", "SN74HC157DR", DK, "296-14836-1-ND",
              "SOIC; the schematic value's N suffix is TI's DIP code"),
    "HC4060": ("Nexperia", "74HC4060D,653", DK, "1727-6333-1-ND", ""),
    "HC193": ("Nexperia", "74HC193D,653", DK, "1727-5947-1-ND", "the timed model's source"),
    "HC123": ("Nexperia", "74HC123D,653", DK, "1727-2778-1-ND", "the timed model's source"),
    "HC08": ("Texas Instruments", "SN74HC08DR", DK, "296-1191-1-ND",
             "the timed model's source; value's N is TI's DIP code"),
    "HC00": ("Nexperia", "74HC00D,653", DK, "1727-2773-1-ND", "the timed model's source"),
    "HC165": ("Nexperia", "74HC165D,653", DK, "1727-2788-1-ND", ""),
    "HC32": ("Texas Instruments", "SN74HC32DR", DK, "296-1199-1-ND",
             "the timed model's source; value's N is TI's DIP code"),
    "HC86": ("Nexperia", "74HC86D,653", DK, "1727-2827-1-ND", "the timed model's source"),
    "HC74": ("Texas Instruments", "SN74HC74DR", "Newark", "33AH4877",
             "fixed by R-L47/R-L49/R-L50, Newark per R-L49. DigiKey stock 0 on 2026-12-08 "
             "(26-week lead); Newark 847, 442 on 2026-12-13. No alternates: CD74HC74 is the "
             "part R-L47 rejected"),
    "HC27": ("Texas Instruments", "SN74HC27DR", DK, "296-14848-1-ND",
             "the timed model's source; value's N is TI's DIP code"),
    "HC20": ("Texas Instruments", "SN74HC20DR", DK, "296-8263-1-ND",
             "the timed model's source; value's N is TI's DIP code"),
    "LVC3G34": ("Texas Instruments", "SN74LVC3G34DCTR", DK, "296-13285-1-ND", ""),
    "LVC2G08": ("Texas Instruments", "SN74LVC2G08IDCTRQ1", DK, "296-36980-1-ND",
                "U208, the stall hold (Step 9p, BL-45): SCES557E, tpd 1-3.8 ns at 5 V; DigiKey BE 517 "
                "on 2026-12-19, EUR 0.85; the commercial SN74LVC2G08DCTR was 0 (26-week lead)"),
    "LVC1G08": ("Texas Instruments", "SN74LVC1G08DBVR", DK, "296-11601-1-ND",
                "U209, the request hold-off (Step 9t fix round 2): SCES217; DigiKey BE 169 778 on "
                "2026-12-23, EUR 0.13"),
    "HC191": ("Texas Instruments", "SN74HC191DR", DK, "296-14841-1-ND", ""),
    "MCP6002": ("Microchip Technology", "MCP6002T-I/SN", DK, "MCP6002T-I/SNCT-ND",
                "phase current op-amp, rail-to-rail (Step 9n)"),
    "HC11": ("Texas Instruments", "SN74HC11DR", DK, "296-14830-1-ND",
             "the timed model's source (Step 9n, the index gate)"),
    "HC14": ("Texas Instruments", "CD74HC14M96", DK, "296-9179-1-ND",
             "U202 the encoder input Schmitt (Step 9n fix round 1), U205 the fiber links' (Step 9o): "
             "SCHS129G thresholds; for U202 its tpd is the "
             "timed model's; TI SN74HC14DR is out of stock (0 at DigiKey and Farnell, 2026-12-13)"),
    "HCT04": ("Texas Instruments", "SN74HCT04DR", DK, "296-1205-1-ND",
              "footprint added at Task 11 (it had none)"),
    "STM32": ("STMicroelectronics", "STM32G030C8T6", DK, "497-19772-ND",
              "DS12991 Rev 6. DigiKey stock 0 on 2026-12-08 (52-week lead); Farnell 1,378, "
              "Newark 1,648, LCSC 44,656 (procurement-check §2.1)"),
    "XTAL": ("Abracon", "ABL-11.0592MHZ-B2", DK, "535-9036-ND",
             "HC-49/US, CL 18 pF, ESR 50 ohm; / 2^14 = the 675 Hz step clock (Step 9n)"),
    "NPF": ("any qualified vendor", "NP-F L-series 2S, port-less", "battery pass 4 (spec §7.3)",
            "vendor-agnostic by design",
            "OFF-BOARD, bought separately: no MPN by design (packs are qualified per brand, "
            "§12 per-brand NP-F row)"),
    "FEEDTHRU": ("CTS (Tusonix)", "4400-093LF", DK, "410-1164-ND",
                 "OFF-BOARD, bought separately: wall feedthroughs (R-L58)"),
}

# Lines with no schematic symbol. (Qty, value, placement, Manufacturer, MPN, Supplier,
# Supplier PN, Notes)
NOT_ON_SCHEMATIC = [
    (2, "Fuse, MINI 297, 3 A", "Hand-fit at build", "Littelfuse", "0297003.WXNV", DK, "F987-ND",
     "inserts for F2/F3's holders (R-L58)"),
    (3, "Shunt, 2.54 mm", "Hand-fit at build", "Würth Elektronik", "60900213421", DK, "732-2678-ND",
     "J10 bypass link, set on the first build (spec §6.4); J201 and J202, the index-gate selects, "
     "one each, parked on pin 1 alone (the bypass; spec §6.1, §12), its free socket in line "
     "beyond pin 1, away from pin 2 (spec §12)"),
    (2, "Sil-Pad 900S, TO-220", "Hand-fit at build", "Bergquist (Henkel)", "SP900S-0.009-00-54", DK,
     "BER175-ND", "IRL510 to HS1/HS2 (spec §5). Spec §13 priced the -104 sheet; -54 is the TO-220 cut"),
    (2, "Shoulder washer, #4 nylon", "Hand-fit at build", "Keystone Electronics", "3049", DK,
     "36-3049-ND", "IRL510 tab is its drain (spec §5)"),
    (2, "Machine screw, #4-40 x 3/8 in, pan Phillips, stainless", "Hand-fit at build",
     "Keystone Electronics", "9901", DK, "36-9901-ND",
     "IRL510 to HS1/HS2, through the 3049 washer (design-review BL-26)"),
    (2, "Hex nut, #4-40, steel", "Hand-fit at build", "Keystone Electronics", "4694", DK,
     "36-4694-ND", "for the 9901 screws"),
    (2, "Housing VH 2-way", "Harness", "JST", "VHR-2N", DK, "455-VHR-2N-ND", "pack leads to J1/J3"),
    (4, "Contact VH, 18-22 AWG", "Harness", "JST", "SVH-21T-P1.1", DK, "455-1133-100-ND",
     "for VHR-2N. DigiKey strip of 100"),
    (1, "Housing XH 4-way", "Harness", "JST", "XHP-4", DK, "455-2267-ND", "motor leads to J7"),
    (4, "Contact XH, 22-28 AWG", "Harness", "JST", "SXH-001T-P0.6", DK, "455-1135-100-ND",
     "on the motor's own 26 AWG leads: 1 black, 2 green, 3 red, 4 blue (Boxer D9032.003 p.2). DigiKey strip of 100, "
     "0 in stock on 2026-12-08 (the reel, 455-1135TR-ND, MOQ 8000, is stocked)"),
    (1, "Housing PH 5-way", "Harness", "JST", "PHR-5", DK, "455-1163-ND", "encoder leads to J6"),
    (5, "Contact PH, 24-30 AWG", "Harness", "JST", "SPH-002T-P0.5S", DK, "455-1127-100-ND",
     "on the pump's own 28 AWG encoder leads: 1 red, 2 black, 3 purple (A), 4 yellow (B), 5 blue "
     "(Z); insulate orange, white and green (Boxer D9032.003 p.7). DigiKey strip of 100"),
    (1, "Housing Micro-Fit 2x2", "Harness", "Molex", "0430250400", DK, "WM1784-ND",
     "PRIME and PURGE leads to J13"),
    (1, "Housing Micro-Fit 1x3", "Harness", "Molex", "0436450300", DK, "WM1846-ND",
     "power switch leads to J14"),
    (7, "Contact Micro-Fit, 20-24 AWG, gold", "Harness", "Molex", "0430300008", DK, "WM2773-ND",
     "for both Micro-Fit housings; gold to match the headers"),
    (1, "Peristaltic pump, 4 rollers, with its own NEMA 14 motor and encoder", "Mechanical", "Boxer",
     "9802.740", "Boxer (boxerpumps.com)", "9802.740",
     "9QX; 50 uL a revolution with 1.0 mm tube, 1.0 A, 2.7 ohm, 200 PPR A/B/Z. Its encoder plug with "
     "30 cm leads comes with it (D9032.003 p.2, p.7, p.9)"),
    (1, "Pump tube, Innovaprene P60, 1.0 mm bore, 1.0 mm wall, 1 m", "Mechanical", "Boxer",
     "81010.601", "Boxer (boxerpumps.com)", "81010.601",
     "one length through the pump. Alternative: Pharm-a-line 9000.535 (part-selection §5)"),
    # Step 9o Part A: the fiber links' loose parts.
    (3, "Hex nut, 3/8-32 UNEF-2B, 2.29 mm thick, for the threaded ST ports", "Mechanical", "C&K",
     "472706201", DK, "CKN1828-ND",
     "U204, U206, U207 through the wall, NO WASHER (ruling R-L96). Broadcom AV02-3593EN p.2: wall + "
     "nut + washer <= 5.1 mm, so this 2.29 mm nut fits a wall <= 2.81 mm (the box drawing: 2.80 at most). Tighten to "
     "<= 0.8 N.m and mark a torque stripe across nut and wall, inspected at every maintenance (spec §12). "
     "No thread retainer and no adhesive near the optics (ruling R-L97): LOCTITE 425 exists, and is not "
     "used here. A wall > 2.81 mm would take Broadcom's HFBR-4411Z kit instead "
     "(Farnell 2401094, EUR 104.66). EUR 0.75 each, 2195 in stock (DigiKey BE, 2026-12-16). Fitted "
     "by the lab at final assembly"),
    (1, "Dust cap for the REWARD port (U204), opaque metal, with lanyard", "Mechanical", "L-com",
     "DSTCP-RSTADPTN", DK, "5073-DSTCP-RSTADPTN-ND",
     "WELFARE (fix round 1, I-1): on the reward port whenever no fiber is in it. Fallback: L-com "
     "DSTCP-RSTADPTS (stainless, EUR 56.12). Rigid nickel-plated "
     "brass (DigiKey's product data): no maker publishes an 820 nm opacity for any ST cap; a solid "
     "metal cap is opaque by its material. Broadcom's shipped port plug is not a cap (AV02-0176EN: "
     "'not meant to remain on the part'). Spec Sec.12's ambient-light row tests it. EUR 51.84, 5 in "
     "stock; fit checked on receipt. Its lanyard's 3.7 mm eyelet takes an M3 x 4 pan head and washer "
     "(those lines) tapped M3 into the panel wall 14.0 above U204's axis, never under the port's nut "
     "(floorplan.md Sec.2)"),
    (2, "Dust cap for the witness and status ports (U206, U207), black PVC", "Mechanical",
     "Essentra Components", "EFA02-43-002", DK, "EFA02-43-002-ND",
     "dust only: these ports are transmitters, so light into them reaches no receiver. EUR 2.72, 284 "
     "in stock; fit checked on receipt"),
    # Step 9o Part B re-review 1 added M12's loose HFBR-1414TZ here; ruling R-L102 (2026-12-19) drops M12
    # and the line with it: the owner keeps Broadcom's 8.0 (design-review BL-44, closed).
    # Step 9p Part B: the seating fixture, tooling for PCBWay's assembly, not part of the box.
    (1, "Seating fixture SF1: base 6.0 and wall 2.5, 5052 aluminium, to fixture.dxf / fixture.step",
     "Tooling (PCBWay, at assembly)", "PCBWay (CNC machining service)", "SF1",
     "PCBWay quote", "fixture.step",
     "Holds the three ports' faces on one plane while PCBWay solders them (design-review BL-43; "
     "floorplan.md Sec.2.2). ROUTE (the owner, 2026-12-19, \"PCBWay machines it\"): PCBWay's CNC service "
     "makes it from fixture.step on the same order as the boards, uses it to seat the ports, and returns "
     "it with the boards. The base's END FACE and its "
     "six holes, and the wall's three keyed cut-outs, are MILLED (CNC) to +-0.05 mm; a laser cutter's "
     "+-0.1 does not hold the stack (review 1, M-9). BOUGHT ITEMS, per fixture: 6 Keystone 24431 "
     "standoffs (6 mm, M3 F-F); 6 M3 x 8 and 2 M3 x 6 countersunk (DIN 965, A2); 2 M3 x 4 pan head "
     "(ISO 7045, A2) and 2 M3 washers (ISO 7089); 3 C&K 472706201 nuts (DigiKey CKN1828-ND), beyond the "
     "box's own three, bought by PCBWay by these part numbers with the fixture. "
     "UNPRICED until PCBWay quotes the CNC by hand; the owner sees that quote before the order is paid "
     "(process: the route as the controller's question put it, 'You'll see the quote before paying')"),
    (3, "Fiber cable, ST to ST, 50/125 um multimode (OM2, OM3 or OM4), simplex or one duplex + one "
     "simplex", "Harness", "not chosen", "no MPN yet", "to the site's run", "no part number yet",
     "one per link, juicer to the kiosk or wl-sync; length and route are the site's "
     "(docs/fiber-interface-draft.md: <= 100 m with <= 2 inline matings). 62.5 um and 200 um PCS are "
     "not to be used"),
    # Step 9o Part B: the insulated mount (owner, 2026-12-14), chosen. The HQ011's base has no outside
    # mounting feature, so four holes are drilled through its floor (positions: the owner's, with the
    # booth's shelf; floorplan.md Sec.1.2).
    (4, "Hex standoff, M4, 20 mm, female-female, nylon 6/6 (UL94V-2), 6.0 mm hex", "Mechanical", "Keystone",
     "25534", DK, "36-25534-ND",
     "THE INSULATED MOUNT (owner, 2026-12-14): the box on four nylon standoffs on the booth's shelf, so it "
     "reaches no earth but the booth's through the juice union and the fluid column. Keystone catalogue "
     "K75 p.87: nylon 6/6, UL94V-2; tapped from both ends. An M4 x 10 from each end leaves about 6 mm of "
     "nylon between the tips (3 mm floor [A]). Install check (spec §12): box to booth > 1 MOhm, juice "
     "line dry or the box's union disconnected, no animal present. EUR 1.04 each, 1615 in stock "
     "(DigiKey BE, 2026-12-16); Farnell lists no nylon M4 standoff of this length"),
    (8, "Screw M4 x 10, pan head, Pozi, A2 stainless (ISO 7045)", "Mechanical", "TR Fastenings",
     "M410 PRA2MCS100-", "Farnell", "1420039",
     "four down through the box's floor into the standoffs, four up through the booth's shelf (<= 3 mm "
     "thick; a thicker shelf takes a longer screw); pack of 100, EUR 6.52 the pack"),
    (1, "Grounded wall union for the juice line", "Mechanical", "not chosen", "no MPN yet",
     "with the booth passthrough", "no part number yet",
     "MOUNTING ITEM: stainless, where the juice line enters the booth, bonded to the booth. Required "
     "in mounting case A (spec §8.1). Size open until the owner's passthrough is known"),
    (1, "Enclosure, die-cast aluminium, 252 x 151 x 95 mm inside, with its silicone and shielded lid gaskets",
     "Mechanical", "Multicomp Pro", "HQ011EMS", "Farnell", "1857172",
     "owner's choice (2026-12-12; sdd enclosure-shortlist.md). Natural finish: not the -LG or -BK painted "
     "versions. Its own shielded gasket is the lid seal (design-review BL-14): the Parker 77-12-3648-02400 "
     "the lock carried is 3.81 mm wide and does not fit the 2.8 mm groove. Board on 6 mm standoffs on a "
     "2 mm plate on the box's posts (floorplan.md Sec.1)"),
    # The owner's mounting, option A (2026-12-13; floorplan.md Sec.1.2, Step 9n Part 2 fix round 2):
    # plate and bracket drawn by gen_juicer_plate.py (hardware/juicer/plate.dxf, plate.step).
    (1, "Chassis plate, aluminium 2 mm, bare or chromate Class 3 (conductive), cut to drawing",
     "Mechanical", "to drawing", "plate.dxf (PLATE)", "sheet-metal shop", "cut to drawing, unpriced [A]",
     "hardware/juicer/plate.dxf, layers PLATE*; on the box's ten floor posts, screwed to seven through "
     "4.8 mm holes, which take the box drawing's +-0.3. Not anodised, not painted: it bonds the pump "
     "and the standoffs to the box"),
    (1, "Pump bracket, aluminium 2 mm, same finish, cut and bent to drawing", "Mechanical", "to drawing",
     "plate.dxf (BRACKET)", "sheet-metal shop", "cut and bent to drawing, unpriced [A]",
     "carries the 9QX by Boxer's panel cut-out (9802.7[X]0); flat pattern at K 0.33, inner R2 [A]"),
    (6, "Hex standoff, M3, 6 mm, female-female, aluminium, Iridite", "Mechanical", "Keystone", "24431", DK,
     "36-24431-ND", "the board on the plate, under H1-H6 (owner, 2026-12-13); 5 mm hex; EUR 0.56 each"),
    # Fix round 4, I-7: the two screws in each 6 mm standoff never meet (M3 x 6 and M3 x 6 needed
    # 8.4). Fix round 6, N-11: with the standoff's own 6 +-0.1 [A] the M3 x 5 countersunk could meet
    # the pan head by 0.06, so M3 x 4: 4.96 at most in 5.9, 0.94 apart (floorplan.md Sec.1.2).
    (6, "Screw M3 x 4, countersunk, Pozi or slotted, A2 stainless (DIN 965 / ISO 7046-1)", "Mechanical",
     "to specification", "M3 x 4 DIN 965 A2", "not listed at Farnell; not found at DigiKey", "unpriced [A]",
     "up through the plate's 5.7 mm countersink into each standoff, 2.1 mm of thread (1.73 at least); "
     "any maker's DIN 965 or ISO 7046-1 M3 x 4 in A2 (fix round 6, N-11; Farnell lists TR Fastenings' "
     "M3 x 5 and longer only, 2026-12-13)"),
    (7, "Screw M3 x 4, pan head, Pozi, A2 stainless (ISO 7045)", "Mechanical", "TR Fastenings",
     "TR00009645-000", "Farnell", "4156489",
     "the board onto the standoffs, through the slots and washer, 1.9 mm of thread (6); the reward cap's "
     "lanyard eyelet into the panel wall's M3 tapping (1, Step 9o Part B); pack of 100, EUR 10.29 the pack"),
    (7, "Washer M3, form A, 7.0 mm, A2 stainless (ISO 7089)", "Mechanical", "Duratool",
     "M3 STAINLESS FORM A", "Farnell", "1377551",
     "under each board screw: its 7.0 mm is the keep-out the board clears (floorplan.md Sec.1); at H5 it "
     "is the CHASSIS bond's top contact (BL-39); one under the lanyard screw; pack of 100, EUR 2.17 the pack"),
    (7, "Screw M3.5 x 8, pan head, thread-forming for metal, zinc-plated steel", "Mechanical",
     "TR Fastenings", "3.58PRST30TC1D", "Farnell", "2474946",
     "the plate to seven floor posts: forms an M3.5 thread in their 3.2 x 8 mm holes ('accept M3.5 "
     "grounding screw', Gainta HQ011), 6.0 mm of it (fix round 4, N-9: an ST3.5's 1.3 mm pitch "
     "engages about 0.17 mm a side there); pack of 100, EUR 3.75 the pack"),
    (2, "Screw M3 x 8, countersunk, A2 stainless", "Mechanical", "TR Fastenings", "TR00008225-000",
     "Farnell", "4156269", "the bracket's foot to the plate; pack of 100, EUR 7.65 the pack"),
    (3, "Screw M3 x 10, pan head, Pozi, A2 stainless (ISO 7045)", "Mechanical", "TR Fastenings",
     "M310 PRA2MCS100-", "Farnell", "1420034",
     "the 9QX to its bracket (Boxer: head 6.0 across, 5.0 high at most); pack of 100, EUR 6.72 the pack"),
    (5, "Nut M3, nylon insert, A2 stainless", "Mechanical", "TR Fastenings", "M3- N5A2-S100-", "Farnell",
     "1420440", "the bracket's foot (2) and the pump (3); pack of 100, EUR 8.06 the pack"),
    (2, "NP-F battery plate", "Mechanical", "SWIT", "S-7000F", "retailer", "S-7000F",
     "R-L56; off the box (spec §7.3)"),
    (1, "Vent filter, 0.2 µm PTFE, hydrophobic", "Mechanical", "Foxx Life Sciences", "25H-1621-OEM",
     "Foxx Life Sciences", "25H-1621-OEM", "reservoir vent (part-selection §5.3)"),
    (2, "Barb union, 316 stainless, for 1.6 mm ID tube", "Mechanical", "not chosen",
     "no MPN yet", "McMaster-Carr or Nordson MEDICAL", "no part number yet",
     "spec §7.2 bonded drains; SKU not extracted (part-selection §5.5; design-review BL-15)"),
]

PLACEMENT_THT = {"VH2", "HFBR2412", "HFBR1414", "PH5", "XH4", "XH5", "HDR2", "HDR3", "HDR4", "2N3904",
                 "IRF9540N", "IRLZ44N", "MF4", "MF3", "DIP8", "TACT", "B3F1002", "TP_RED",
                 "TP_BLK", "XTAL", "FUSEHOLDER"}
OFF_BOARD = {"NPF", "FEEDTHRU", "SW_PANEL", "PB_PANEL", "PB_PANEL_LATCH"}
# On the board, but fitted by hand at build with their insulator stack, not by PCBWay (review
# M-8): the IRL510's tab is its drain, and PCBWay fitting it bare to the heatsink would put
# PHASE_x_RTN on HS1/HS2. Their holes are left empty in the PCBWay upload.
HAND_FIT_ON_BOARD = {"IRL510", "HEATSINK"}
# Not-fitted lands, each on a line of its own and left out of the PCBWay upload. None since Step 9n fix
# round 1: the index gate's six 0R links became two 1x3 headers with one shunt each (review I-1).
DNP_REFS: set[str] = set()

# Lines PCBWay must not substitute, and the ruling or model that fixed each part (review I-1,
# ruling R-L79). The PCBWay upload's Description leads with "NO SUBSTITUTION: <MPN> only (<why>)",
# so the buyer reads the MPN, not the schematic value (some carry TI's DIP code, e.g. SN74HC08N).
NO_SUBSTITUTION = {
    "HC74": "R-L47/R-L49/R-L50: hold time; CD74HC74 rejected",
    "HC193": "timed model, R-L40", "HC123": "timed model, R-L40",
    "HC00": "timed model, R-L40", "HC86": "timed model, R-L40",
    "HC08": "timed model, R-L40", "HC32": "timed model, R-L40",
    "HC27": "timed model, R-L40", "HC20": "timed model, R-L40", "HC11": "timed model, R-L40",
    "HC14": "Step 9n fix round 1: thresholds and tpd are the timed model's (SCHS129G)",
    "MCP6002": "Step 9n: rail-to-rail output, or the pass FET does not open",
    "C1N5": "Step 9n: C0G, the current loop's compensation",
    "XTAL": "Step 9n: the step clock; 4.096 MHz would give 250 Hz",
    "BAT54": "R-L58: leakage sets the hold tail",
    "SIRA01": "R-L67", "LTC4414": "R-L75",
    "R3K36P1": "0.1 % 25 ppm, one series with R10", "R1K07P1": "0.1 % 25 ppm, one series with R9",
    "STM32": "the firmware's MCU; DS12991 Rev 6",
    "D1": "R-L79",
    "HFBR2412": "Step 9o: the optical budget, the senses and the 250 uA dark leakage are this part's",
    "HFBR1414": "Step 9o: the launched power into 50/125 um is this part's (AV02-0176EN p.19)",
    "R12K4P1": "Step 9o: 0.1 % 25 ppm, one series with R4K02P1; +5V inside the receiver's 4.75-5.25 V",
    "R4K02P1": "Step 9o: 0.1 % 25 ppm, one series with R12K4P1",
    "R43_1W": "Step 9o: 1 % and 1 W set the LED current window 61-87 mA",
    "AO3400A": "Step 9o fix round 1, I-6: Alpha & Omega's AO3400A only; Q201's short masks the witness; Q203 stops the motor",
    "C10N_C0G": "Step 9o fix round 1, I-2: C0G sets the lit-width filter's tau",
    "R1M_HV": "BL-37: working voltage >= 250 V; a generic 1206 is 200 V",
    "LVC2G08": "Step 9p, BL-45: the stall hold's gates; 5 V operation and the timed model's tpd (SCES557E)",
    "HCT14": "Step 9t: U30's hysteresis sets the dose start's shortest pulse (SCLS225G)",
    "LVC1G08": "Step 9t: the queue's count pulse; 5 V operation (SCES217)",
}


# Assembly instructions that must reach PCBWay itself, on the upload's line (Step 9o Part B review 1,
# m-1: procurement-check said the HFBR handling notes were "on the PCBWay lines"; they were only in the
# lab's BOM). Step 9p Part B: the ports' SEATING instruction, the owner's choice of 2026-12-19 ("PCBWay,
# with our fixture"; design-review BL-43), is on the same two lines, and in full in the order's assembly
# remarks, ASSEMBLY_REMARKS, written to OUT_REMARKS.
_HFBR_HANDLING = ("keep Broadcom's protective port plug in while soldering; no acetone, MEK or "
                  "halogenated cleaners (AV02-0176EN, Handling and Design Information)")
_HFBR_SEATING = ("SEATING: solder U204, U206 and U207 only on the seating fixture SF1, each face clamped to its "
                 "wall by its nut, after a 0.05 mm feeler check at every face: see the order's assembly remarks")
PCBWAY_ASSEMBLY = {"HFBR2412": f"{_HFBR_HANDLING}. {_HFBR_SEATING}",
                   "HFBR1414": f"{_HFBR_HANDLING}. {_HFBR_SEATING}"}
OUT_REMARKS = OUT.parent / "pcbway-assembly-remarks.txt"
ASSEMBLY_REMARKS = """\
WL-JUICER: ASSEMBLY REMARKS FOR PCBWAY (generated by hardware/gen/gen_juicer_bom.py; design-review BL-43)

THE THREE FIBER-OPTIC PORTS U204 (HFBR-2412TZ), U206 and U207 (HFBR-1414TZ), through-hole.
They must be soldered on our seating fixture SF1 (drawing fixture.dxf, model fixture.step), so that
their front faces lie on one plane. Do not solder them any other way.

THE FIXTURE SF1 IS PART OF THIS ORDER: please machine it with your CNC service from fixture.step
(5052 aluminium; base 6.0 mm, wall 2.5 mm). The base's end face, its six holes and the wall's three
keyed cut-outs are milled to +-0.05 mm. Please buy its fittings by these part numbers: 6 Keystone
24431 standoffs (6 mm, M3 F-F); 6 M3 x 8 and 2 M3 x 6 countersunk screws (DIN 965, A2); 2 M3 x 4
pan-head screws (ISO 7045, A2) and 2 M3 washers (ISO 7089); 3 C&K 472706201 nuts. Please quote the
fixture separately; we approve that quote before payment. Return the fixture with the boards.

1. Fit and solder every other part first, the ports last.
2. Fixture: screw the six 6 mm standoffs to the base with the M3 x 8 countersunk screws from below,
   and the wall to the base's end face with the two M3 x 6 countersunk screws (the wall's lower edge
   flush with the base's underside).
3. Put the board on the six standoffs. Put an M3 x 4 pan-head screw and washer through the slots
   marked H3 and H5 only, into the two DATUM standoffs, loose. No screw at H1, H2, H4, H6.
4. Put the three ports into their holes, Broadcom's protective plugs IN, each thread through its
   keyed hole in the wall (U204, U206, U207 as marked on the drawing). Do not solder yet.
5. Put a C&K 472706201 nut (the fixture's three) on each thread from outside the wall,
   FINGER-TIGHT only.
6. Push the board towards the wall BY HAND until the H3 and H5 screws bear on the back ends of their
   slots, and hold it there while you snug both screws. The board is now located by the screws.
7. Only then tighten each nut to 0.3 N.m: it pulls the port's face onto the wall. The nut must not be
   what moves the board: the port's pins are not soldered, and the board would be pulled through them.
8. CHECK before soldering: a 0.05 mm feeler gauge must not enter between any port's face and the
   wall, nor between the H3 or H5 screw and the back end of its slot. If it enters anywhere, STOP and
   contact us; do not solder.
9. Turn the fixture over and solder the ports' pins through the windows in the base.
10. Remove the nuts and the board; keep the nuts with the board. Return the fixture with the boards.

THE BOARD'S 0.2 mm VIAS: PLEASE ANSWER WITH THE QUOTE. The board has 110 vias with a 0.2 mm finished hole
in a 0.5 mm pad; every other plated hole is 0.25 mm or larger. Your capabilities page allows a 0.2 mm hole
in a board of at most 1.6 mm, and a thickness-to-hole ratio of at most 8 in the normal class.
Q1. What is the finished thickness of this 4-layer, nominal 1.6 mm, 1 oz board, and its tolerance?
Q2. At that thickness and its upper tolerance (1.6 mm + 10 % would be 1.76 mm, 8.8 : 1), do you accept the
    0.2 mm holes in your normal process, with your normal plating in the barrel?
Q3. Is there any surcharge for them, and how much? Please do not change a hole's size without asking us.

Handling: keep the protective plugs in; no acetone, MEK or halogenated cleaners (Broadcom AV02-0176EN).
"""


def kicad_groups() -> list[dict]:
    """kicad-cli's own BOM export, grouped by Value + Footprint + DNP."""
    with __import__("tempfile").TemporaryDirectory() as d:
        out = Path(d) / "raw.csv"
        subprocess.run(
            ["kicad-cli", "sch", "export", "bom",
             "--fields", "Reference,Value,Footprint,${QUANTITY},${DNP},${EXCLUDE_FROM_BOARD}",
             "--labels", "Refs,Value,Footprint,Qty,DNP,ExclBoard",
             "--group-by", "Value,Footprint,${DNP}", "--ref-range-delimiter", "",
             "-o", str(out), str(SCH)],
            check=True, capture_output=True)
        return list(csv.DictReader(io.StringIO(out.read_text())))


def _refkey(ref: str):
    m = re.match(r"([A-Z]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2)))


def build_rows(groups: list[dict]) -> list[dict]:
    lines: dict[str, dict] = {}
    unknown = []
    for g in groups:
        fp = g["Footprint"].split(":", 1)[-1]
        key = V.get((g["Value"], fp))
        if key is None:
            unknown.append((g["Value"], fp, g["Refs"]))
            continue
        refs = [r for r in g["Refs"].split(",") if r]
        assert len(refs) == int(g["Qty"]), (g, refs)
        dnp = g["DNP"] not in ("", "No")
        assert dnp == (set(refs) <= DNP_REFS), f"not the DNP parts expected: {g}"
        off = g["ExclBoard"].strip() != ""
        assert off == (key in OFF_BOARD), (key, g)
        ln = lines.setdefault((key, dnp), {"refs": [], "values": [], "fps": set()})
        ln["refs"] += refs
        if g["Value"] not in ln["values"]:
            ln["values"].append(g["Value"])
        ln["fps"].add(g["Footprint"] or "none (off-board)")
    assert not unknown, f"schematic groups with no BOM entry: {unknown}"
    rows = []
    for (key, dnp), ln in sorted(lines.items(), key=lambda kv: _refkey(sorted(kv[1]["refs"], key=_refkey)[0])):
        mfr, mpn, sup, spn, note = P[key]
        assert len(ln["fps"]) == 1, (key, ln["fps"])
        placement = ("Not fitted" if dnp else
                     "Off-board" if key in OFF_BOARD else
                     "Hand-fit at build" if key in HAND_FIT_ON_BOARD else
                     "PCBWay THT" if key in PLACEMENT_THT else "PCBWay SMT")
        rows.append({
            "References": " ".join(sorted(ln["refs"], key=_refkey)), "Qty": str(len(ln["refs"])),
            "Schematic value": " | ".join(ln["values"]), "Footprint": ln["fps"].pop(),
            "Placement": placement, "DNP": "Yes" if dnp else "No", "Manufacturer": mfr,
            "MPN": mpn, "Supplier": sup, "Supplier PN": spn, "Notes": note or "none",
            "_nosub": NO_SUBSTITUTION.get(key, ""),
            "_assembly": PCBWAY_ASSEMBLY.get(key, ""),
        })
    for qty, value, placement, mfr, mpn, sup, spn, note in NOT_ON_SCHEMATIC:
        rows.append({
            "References": "--", "Qty": str(qty), "Schematic value": value,
            "Footprint": "none (not on schematic)", "Placement": placement, "DNP": "No",
            "Manufacturer": mfr, "MPN": mpn, "Supplier": sup, "Supplier PN": spn, "Notes": note,
            "_nosub": "",
            "_assembly": "",
        })
    for i, r in enumerate(rows, 1):
        r["Line"] = str(i)
    return rows


def main() -> None:
    rows = build_rows(kicad_groups())
    for r in rows:
        empty = [c for c in COLUMNS if not r[c].strip()]
        assert not empty, (r, empty)
    with OUT.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    board = [r for r in rows if r["Placement"].startswith("PCBWay")]
    with OUT_PCBWAY.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PCBWAY_COLUMNS, lineterminator="\n")
        w.writeheader()
        for i, r in enumerate(board, 1):
            w.writerow({"Line#": str(i), "Qty": r["Qty"],
                        "Designator": ",".join(r["References"].split()),
                        "MPN": r["MPN"], "Manufacturer": r["Manufacturer"],
                        "Description": (
                            (f"NO SUBSTITUTION: {r['MPN']} only ({r['_nosub']}). "
                             f"Schematic value {r['Schematic value']}" if r["_nosub"]
                             else r["Schematic value"])
                            + (f". ASSEMBLY: {r['_assembly']}" if r["_assembly"] else "")),
                        "Package": r["Footprint"].split(":", 1)[-1],
                        "Type": "THT" if r["Placement"] == "PCBWay THT" else "SMD"})
    OUT_REMARKS.write_text(ASSEMBLY_REMARKS)
    print(f"wrote {OUT_REMARKS}")
    print(f"wrote {OUT}: {len(rows)} lines; {len(board)} assembled lines, "
          f"{sum(int(r['Qty']) for r in board)} assembled parts")


if __name__ == "__main__":
    sys.exit(main())
