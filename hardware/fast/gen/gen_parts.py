"""Symbols and footprints of the fast pump: writes kicad/wl-fast.kicad_sym, kicad/wl-fast.pretty, both library tables and parts.csv.

    python3 hardware/fast/gen/gen_parts.py

Most symbols are KiCad's own drawings. Each pin gets the maker's name from the lists below, but only if KiCad's own name for
that pin agrees (GUARD), so a wrong stock pin stops the script instead of being painted over.
The lists here were typed from the sheets separately from kicad/pin-table.csv; check_parts.py compares the two.
"""
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE.parent / "kicad"
sys.path.insert(0, str(ROOT / "hardware" / "gen"))
import gen_wl_juicer_footprints as F  # noqa: E402  the slow design's drawing helpers, unchanged
import gen_wl_juicer_lib as L  # noqa: E402
import kicad_sch as K  # noqa: E402

STOCK_FP = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
I, O, P, PI, PO, NC, OC, TS, IO, FR = ("input", "output", "passive", "power_in", "power_out", "no_connect",
                                       "open_collector", "tri_state", "bidirectional", "free")


def seq(text):
    """'G:input D:passive' -> pins 1, 2, ... in order."""
    return {str(i): tuple(t.rsplit(":", 1)) for i, t in enumerate(text.split(), 1)}


def conn(n):
    return {str(i): (str(i), P) for i in range(1, n + 1)}


GDS = seq("G:input D:passive S:passive")
GSD = seq("G:input S:passive D:passive")
XO = seq("Tri-State:input GND:power_in OUT:output VDD:power_in")
STM = ("PC11 PC12 PC13 PC14-OSC32_IN PC15-OSC32_OUT VBAT VREF+ VDD/VDDA VSS/VSSA PF0-OSC_IN PF1-OSC_OUT PF2-NRST PC0 PC1 PC2 PC3 "
       "PA0 PA1 PA2 PA3 PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PB10 PB11 PB12 PB13 PB14 PB15 PA8 PA9 PC6 PC7 PD8 PD9 PA10 PA11[PA9] "
       "PA12[PA10] PA13 PA14-BOOT0 PA15 PC8 PC9 PD0 PD1 PD2 PD3 PD4 PD5 PD6 PB3 PB4 PB5 PB6 PB7 PB8 PB9 PC10").split()  # DS12231, figure 9
XO2 = ("PL2C/L_GPLLT_IN PL2D/L_GPLLC_IN PL3A/PCLKT3_2 PL3B/PCLKC3_2 VCCIO3 GND PL3C PL3D PL4A PL4B VCCIO3 PL5A/PCLKT3_1 PL5B/PCLKC3_1 "
       "PL5C PL5D PL8A PL8B PL8C PL8D PL9A/PCLKT3_0 PL9B/PCLKC3_0 GND VCCIO3 PL10C PL10D VCCIO2 PB4C/CSSPIN PB4D PB6A PB6B "
       "PB6C/MCLK/CCLK PB6D/SO/SPISO GND PB9A/PCLKT2_0 PB9B/PCLKC2_0 PB11C PB11D PB11A/PCLKT2_1 PB11B/PCLKC2_1 PB15A PB15B PB18A "
       "PB18B GND PB18C VCCIO2 PB18D PB20C/SN PB20D/SI/SISPI VCC PR10D PR10C PR9D PR9C VCCIO1 GND PR9B PR9A PR8D PR8C PR8A "
       "PR5D/PCLKC1_0 PR5C/PCLKT1_0 PR5B PR5A PR4D PR4C PR4B PR4A PR3B PR3A GND VCCIO1 PR2B PR2A PT17D/DONE PT17C/INITN PT16C GND "
       "VCCIO0 PT15D/PROGRAMN PT15C/JTAGENB PT15B PT15A PT12D/SDA/PCLKC0_0 PT12C/SCL/PCLKT0_0 PT12B/PCLKC0_1 PT12A/PCLKT0_1 NC "
       "PT11D/TMS PT11C/TCK GND VCCIO0 PT10D/TDI PT10C/TDO PT10B PT10A PT9B PT9A VCC ").split()  # Lattice pinout file 39442, column TQFP100
XO2_T = {"VCC": PI, "GND": PI, "NC": NC, **{f"VCCIO{b}": PI for b in range(4)}}
KA = seq("K:passive A:passive")
TWO = seq("1:passive 2:passive")
PM = seq("+:passive -:passive")
STM_T = {"VBAT": PI, "VREF+": I, "VDD/VDDA": PI, "VSS/VSSA": PI}

# part: (symbol source, reference letter, pins, footprint, maker, order number, DigiKey number, description)
# source "Lib:Name" = drawing from that library; "box" = own box, with the pins of its left side
PARTS = {
    "IXTH75N10L2": ("Transistor_FET:Q_NMOS_GDS", "Q", GDS, "wl-fast:TO-247-3_Vertical_Drill1.8mm", "Littelfuse/IXYS", "IXTH75N10L2",
                    "238-IXTH75N10L2-ND", "N-channel MOSFET for linear use, 100 V, 75 A, TO-247"),
    "IRF4905": ("Transistor_FET:IRF4905", "Q", GDS, "wl-fast:TO-220-3_Vertical_Drill1.3mm", "Infineon", "IRF4905PBF", "IRF4905PBF-ND",
                "P-channel MOSFET, 55 V, TO-220"),
    "MMBT3904": ("Transistor_BJT:Q_NPN_BEC", "Q", seq("B:input E:passive C:passive"), "Package_TO_SOT_SMD:SOT-23", "onsemi", "MMBT3904LT1G",
                 "MMBT3904LT1GOSCT-ND", "NPN transistor, 40 V, SOT-23"),
    "BSS138": ("Transistor_FET:Q_NMOS_GSD", "Q", GSD, "Package_TO_SOT_SMD:SOT-23", "onsemi", "BSS138LT1G", "BSS138LT1GOSCT-ND",
               "N-channel logic-level MOSFET, 50 V, SOT-23"),
    "BAT54": ("Diode:BAT54W", "D", seq("A:passive NC:no_connect K:passive"), "Package_TO_SOT_SMD:SOT-23", "onsemi", "NSVBAT54LT1G",
              "NSVBAT54LT1GOSCT-ND", "Schottky diode, 30 V, SOT-23"),
    "BAT54S": ("Diode:BAT54S", "D", seq("A:passive K:passive COM:passive"), "Package_TO_SOT_SMD:SOT-23", "onsemi", "BAT54SLT1G",
               "BAT54SLT1GOSCT-ND", "Two Schottky diodes in series, 30 V, SOT-23"),
    "SQM120P04-04L": ("Transistor_FET:Q_PMOS_GDS", "Q", GDS, "wl-fast:TO-263-2_Vishay_73397", "Vishay Siliconix", "SQM120P04-04L_GE3",
                      "SQM120P04-04L_GE3CT-ND", "P-channel MOSFET, 40 V, TO-263; pin 2 is the tab"),
    "LTC4414": ("wl-juicer:LTC4414", "U", seq("STAT:open_collector CTL:input GND:power_in NC:no_connect NC:no_connect SENSE:input VIN:power_in "
                "GATE:output"), "wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8", "Analog Devices", "LTC4414IMS8#TRPBF", "LTC4414IMS8#TRPBFCT-ND",
                "Ideal-diode controller for a P-channel MOSFET, 3-36 V, MSOP-8"),
    "LTC6994-1": ("Timer:LTC6994xS6-1", "U", seq("IN:input GND:power_in SET:passive DIV:input V+:power_in OUT:output"), "wl-fast:TSOT-23-6_ADI-S6",
                  "Analog Devices", "LTC6994CS6-1#TRMPBF", "505-LTC6994CS6-1#TRMPBFCT-ND", "Delay timer, 1 us to 33.6 s, TSOT-23-6"),
    "TPS7A4901": ("box:8 5 3 7", "U", seq("OUT:power_out FB:input NC:free GND:power_in EN:input NR/SS:passive DNC:no_connect IN:power_in EP:passive"),
                  "wl-fast:HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_Pad0.45mm", "Texas Instruments", "TPS7A4901DGNR", "296-27751-1-ND",
                  "Adjustable linear regulator, 3-36 V in, 150 mA, HVSSOP-8 with exposed pad"),
    "TC4427A": ("Driver_FET:TC4427xOA", "U", seq("NC:no_connect INA:input GND:power_in INB:input OUTB:output VDD:power_in OUTA:output NC:no_connect"),
                "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Microchip", "TC4427ACOA713", "TC4427ACOA713CT-ND",
                "Two gate drivers, 1.5 A, 4.5-18 V, SOIC-8"),
    "INA180A2": ("Amplifier_Current:INA180A2", "U", seq("OUT:output GND:power_in IN+:input IN-:input VS:power_in"), "Package_TO_SOT_SMD:SOT-23-5",
                 "Texas Instruments", "INA180A2IDBVR", "296-47653-1-ND", "Current-sense amplifier, gain 50, pinout A, SOT-23-5"),
    "TLV9002": ("Amplifier_Operational:TLV9062xD", "U", seq("OUT1:output IN1-:input IN1+:input V-:power_in IN2+:input IN2-:input OUT2:output V+:power_in"),
                "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Texas Instruments", "TLV9002IDR", "296-47596-1-ND", "Two op-amps, rail to rail, 1.8-5.5 V, SOIC-8"),
    "TLV9001": ("Amplifier_Operational:TLV9061xDBV", "U", seq("OUT:output V-:power_in IN+:input IN-:input V+:power_in"), "Package_TO_SOT_SMD:SOT-23-5",
                "Texas Instruments", "TLV9001IDBVR", "296-TLV9001IDBVRCT-ND", "Op-amp, rail to rail, 1.8-5.5 V, SOT-23-5"),
    "LM339": ("Comparator:LM339", "U", seq("OUT1:open_collector OUT2:open_collector VCC:power_in IN2-:input IN2+:input IN1-:input IN1+:input IN3-:input "
              "IN3+:input IN4-:input IN4+:input GND:power_in OUT4:open_collector OUT3:open_collector"), "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
              "Texas Instruments", "LM339ADR", "296-6604-1-ND", "Four comparators, open collector, SOIC-14"),
    "ECS-2520MV-250": ("Oscillator:ECS-2520MV-xxx-xx", "Y", XO, "Oscillator:Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm", "ECS Inc.",
                       "ECS-2520MV-250-BN-TR", "XC2751CT-ND", "Oscillator, 25 MHz, 50 ppm, 1.6-3.6 V"),
    "ECS-2520MV-080": ("Oscillator:ECS-2520MV-xxx-xx", "Y", XO, "Oscillator:Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm", "ECS Inc.",
                       "ECS-2520MV-080-BN-TR", "50-ECS-2520MV-080-BN-TRCT-ND", "Oscillator, 8 MHz, 50 ppm, 1.6-3.6 V"),
    "STM32G081RBT6": ("MCU_ST_STM32G0:STM32G081RBTx", "U", {str(i): (n, STM_T.get(n, IO)) for i, n in enumerate(STM, 1)},
                      "Package_QFP:LQFP-64_10x10mm_P0.5mm", "STMicroelectronics", "STM32G081RBT6", "497-18359-ND",
                      "Microcontroller, Cortex-M0+, 128 KB flash, random-number source, LQFP-64"),
    "FM25CL64B": ("box:1 5 6 3 7", "U", seq("~{CS}:input SO:tri_state ~{WP}:input VSS:power_in SI:input SCK:input ~{HOLD}:input VDD:power_in"),
                  "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "Infineon (Cypress)", "FM25CL64B-G", "448-FM25CL64B-G-ND", "FRAM, 64 kbit, SPI, 2.7-3.65 V, SOIC-8"),
    "HFBR-1414TZ": ("wl-juicer:HFBR-1414TZ", "U", seq("NC:no_connect ANODE:passive CATHODE:passive NC:no_connect NC:no_connect ANODE:passive "
                    "ANODE:passive NC:no_connect"), "wl-fast:Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm", "Broadcom", "HFBR-1414TZ", "516-2039-ND",
                    "Fiber transmitter, 820 nm, threaded ST"),
    "HFBR-2412TZ": ("wl-juicer:HFBR-2412TZ", "U", seq("NC:no_connect VCC:power_in COMMON:power_in NC:no_connect NC:no_connect DATA:open_collector "
                    "COMMON:power_in NC:no_connect"), "wl-fast:Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm", "Broadcom", "HFBR-2412TZ", "516-2055-ND",
                    "Fiber receiver, 5 MBd, open collector, threaded ST"),
    "WSL2512R4000FEA": ("Device:R", "R", seq("1:passive 2:passive"), "wl-fast:R_2512_WSL_7-500mOhm", "Vishay Dale", "WSL2512R4000FEA", "WSLG-.40CT-ND",
                        "Sense resistor, 0.40 ohm, 1 %, 1 W, 2512"),
    "SN74LVC541A": ("box:2 3 4 5 6 7 8 9 1 19", "U", seq("~{OE1}:input A1:input A2:input A3:input A4:input A5:input A6:input A7:input A8:input GND:power_in "
                    "Y8:tri_state Y7:tri_state Y6:tri_state Y5:tri_state Y4:tri_state Y3:tri_state Y2:tri_state Y1:tri_state ~{OE2}:input VCC:power_in"),
                    "Package_SO:SSOP-20_5.3x7.2mm_P0.65mm", "Texas Instruments", "SN74LVC541ADBR", "296-8518-1-ND",
                    "Eight buffers on 3.3 V, 5.5 V inputs, specified for a missing supply (Ioff), SSOP-20"),
    "74HCT74": ("74xx:74HCT74", "U", seq("~{1RD}:input 1D:input 1CP:input ~{1SD}:input 1Q:output ~{1Q}:output GND:power_in ~{2Q}:output 2Q:output "
                "~{2SD}:input 2CP:input 2D:input ~{2RD}:input VCC:power_in"), "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "Nexperia", "74HCT74D,653",
                "1727-2859-1-ND", "Two D flip-flops with set and reset, 5 V, 2.0 V inputs, SO14"),
    "SN74AHCT14": ("74xx:74HC14", "U", seq("1A:input 1Y:output 2A:input 2Y:output 3A:input 3Y:output GND:power_in 4Y:output 4A:input 5Y:output 5A:input "
                  "6Y:output 6A:input VCC:power_in"), "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "Texas Instruments", "SN74AHCT14DR", "296-1474-1-ND",
                  "Six Schmitt inverters, 5 V, TTL inputs, SOIC-14"),
    "SN74HCT32": ("74xx:74LS32", "U", seq("1A:input 1B:input 1Y:output 2A:input 2B:input 2Y:output GND:power_in 3Y:output 3A:input 3B:input 4Y:output "
                  "4A:input 4B:input VCC:power_in"), "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "Texas Instruments", "SN74HCT32DR", "296-14868-1-ND",
                  "Four OR gates, 5 V, 2.0 V inputs, SOIC-14"),
    # second round, 2026-12-24
    "LCMXO2-1200HC": ("banks", "U", {str(i): (n, XO2_T.get(n, IO)) for i, n in enumerate(XO2, 1)}, "Package_QFP:TQFP-100_14x14mm_P0.5mm", "Lattice",
                      "LCMXO2-1200HC-4TG100C", "220-1282-ND", "FPGA, 1280 cells, own flash, 2.5-3.3 V, TQFP-100"),
    "IRLZ44N": ("Transistor_FET:Q_NMOS_GDS", "Q", GDS, "wl-fast:TO-220-3_Vertical_Drill1.3mm", "Infineon", "IRLZ44NPBF", "IRLZ44NPBF-ND",
                "N-channel logic-level MOSFET, 55 V, gate +-16 V, TO-220"),
    "TPS7A4501": ("box:2 1 3 6", "U", seq("~{SHDN}:input IN:power_in GND:power_in OUT:power_out ADJ:input GND:power_in"),
                  "Package_TO_SOT_SMD:TO-263-5_TabPin6", "Texas Instruments", "TPS7A4501KTTR", "296-24782-1-ND",
                  "Adjustable linear regulator, 1.5 A, 20 V, TO-263-5; pin 6 is the tab"),
    "TPS7A4533": ("box:2 1 3 6", "U", seq("~{SHDN}:input IN:power_in GND:power_in OUT:power_out SENSE:input GND:power_in"),
                  "wl-fast:SOT-223-6_TI-DCQ_Pad0.65mm", "Texas Instruments", "TPS7A4533DCQR", "296-37002-1-ND",
                  "3.3 V linear regulator, 1.5 A, output may stand above its input, SOT-223-6"),
    "TLV803EA43": ("box:3 1", "U", seq("GND:power_in ~{RESET}:open_collector VDD:power_in"), "Package_TO_SOT_SMD:SOT-23", "Texas Instruments",
                   "TLV803EA43DBZR", "296-TLV803EA43DBZRCT-ND", "Supervisor, 4.38 V, open drain, 200 ms, SOT-23, pin 1 = GND"),
    "LM4040-2.5": ("Reference_Voltage:LM4040DBZ-2.5", "D", seq("K:passive A:passive NC:free"), "Package_TO_SOT_SMD:SOT-23", "Texas Instruments", "LM4040AIM3-2.5/NOPB",
                   "LM4040AIM3-2.5/NOPBCT-ND", "Shunt reference, 2.500 V, 0.1 %, SOT-23; pin 3 stays open"),
    "SN74HCT08": ("74xx:74LS08", "U", seq("1A:input 1B:input 1Y:output 2A:input 2B:input 2Y:output GND:power_in 3Y:output 3A:input 3B:input 4Y:output "
                  "4A:input 4B:input VCC:power_in"), "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "Texas Instruments", "SN74HCT08DR", "296-14862-1-ND",
                  "Four AND gates, 5 V, 2.0 V inputs, SOIC-14"),
    "MMSZ5242B": ("Device:D_Zener", "D", KA, "Diode_SMD:D_SOD-123", "onsemi", "MMSZ5242BT1G", "MMSZ5242BT1GOSCT-ND", "Zener diode, 12 V, 5 %, SOD-123"),
    "MMSZ5248B": ("Device:D_Zener", "D", KA, "Diode_SMD:D_SOD-123", "onsemi", "SZMMSZ5248BT1G", "SZMMSZ5248BT1GOSCT-ND", "Zener diode, 18 V, 5 %, SOD-123"),
    "SMCJ20A": ("Device:D_Zener", "D", KA, "Diode_SMD:D_SMC", "Bourns", "SMCJ20A", "SMCJ20ABCT-ND", "Clamp for the motor rail, 20 V stand-off, 22.2-24.5 V, 1500 W, SMC"),
    "SM05": ("Device:D_Zener_Dual_CommonAnode_KKA", "D", seq("K1:passive K2:passive A:passive"), "Package_TO_SOT_SMD:SOT-23", "onsemi", "SM05T1G",
             "SM05T1GOSCT-ND", "Two 5 V surge clamps, common anode, SOT-23"),
    "LTST-C170KGKT": ("Device:LED", "D", KA, "wl-fast:LED_0805_LiteOn_Pad1.2mm", "Lite-On", "LTST-C170KGKT", "160-1414-1-ND", "Lamp, green, 0805"),
    "C_2200u_35V": ("Device:C_Polarized", "C", PM, "Capacitor_THT:CP_Radial_D16.0mm_P7.50mm", "Rubycon", "35ZLH2200MEFC16X25", "1189-2266-ND",
                    "2200 uF, 35 V, 16 x 25 mm, 13 mohm, 3.63 A"),
    "C_470u_35V": ("Device:C_Polarized", "C", PM, "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm", "Rubycon", "35ZLH470MEFC10X16", "1189-1890-ND",
                   "470 uF, 35 V, 10 x 16 mm, 28 mohm, 1.76 A"),
    "C_330u_10V": ("Device:C_Polarized", "C", PM, "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "Rubycon", "10ZLH330MEFC6.3X11", "1189-1075-ND",
                   "330 uF +-20 %, 10 V, 6.3 x 11 mm: at least 264 uF behind the 3.3 V regulator"),
    "WSL2512_5m": ("Device:R", "R", TWO, "wl-fast:R_2512_WSL_5-6.9mOhm", "Vishay Dale", "WSL25125L000FEA18", "WSLH-.005CT-ND", "Sense resistor, 5 mohm, 1 %, 2 W, 2512"),
    "R2512_33R": ("Device:R", "R", TWO, "Resistor_SMD:R_2512_6332Metric", "Yageo", "RC2512FK-0733RL", "13-RC2512FK-0733RLCT-ND", "33 ohm, 1 %, 1 W, 2512"),
    "R2512_1k": ("Device:R", "R", TWO, "Resistor_SMD:R_2512_6332Metric", "Yageo", "RC2512FK-071KL", "YAG3390CT-ND", "1 kohm, 1 %, 1 W, 2512"),
    "R1210_47R": ("Device:R", "R", TWO, "Resistor_SMD:R_1210_3225Metric", "Yageo", "RC1210FR-0747RL", "13-RC1210FR-0747RLCT-ND", "47 ohm, 1 %, 0.5 W, 1210"),
    "R0805_10k": ("Device:R", "R", TWO, "Resistor_SMD:R_0805_2012Metric", "Yageo", "RC0805FR-0710KL", "311-10.0KCRCT-ND",
                  "10 kohm, 1 %, 0805; other values are the same series, RC0805FR-07...L"),
    "C1210_2u2_100V": ("Device:C", "C", TWO, "Capacitor_SMD:C_1210_3225Metric", "KEMET", "C1210C225K1RACTU", "399-C1210C225K1RACTUCT-ND", "2.2 uF, 100 V, X7R, 1210"),
    "C1210_10u_50V": ("Device:C", "C", TWO, "Capacitor_SMD:C_1210_3225Metric", "Samsung", "CL32B106KBJNNNE", "1276-3387-1-ND", "10 uF, 50 V, X7R, 1210"),
    "C0805_10u_25V": ("Device:C", "C", TWO, "Capacitor_SMD:C_0805_2012Metric", "Murata", "GRM21BR61E106KA73L", "490-5523-1-ND", "10 uF, 25 V, X5R, 0805"),
    "C0805_1u_50V": ("Device:C", "C", TWO, "Capacitor_SMD:C_0805_2012Metric", "Murata", "GCM21BR71H105KA03L", "490-10675-1-ND", "1 uF, 50 V, X7R, 0805"),
    "C0603_100n_50V": ("Device:C", "C", TWO, "Capacitor_SMD:C_0603_1608Metric", "Murata", "GCM188R71H104KA57D", "490-4779-1-ND", "100 nF, 50 V, X7R, 0603"),
    "OSTTC022162": ("Connector_Generic:Conn_01x02", "J", TWO, "wl-fast:TerminalBlock_OnShore_OSTTC022162_1x02_P5.08mm", "On Shore Technology", "OSTTC022162",
                    "ED2609-ND", "Screw terminal, 2-pole, 5.08 mm, 15 A, AWG 22-14"),
    "B2B-XH-A": ("Connector_Generic:Conn_01x02", "J", conn(2), "wl-fast:JST_XH_B2B-XH-A_1x02_Drill1.05mm", "JST", "B2B-XH-A", "455-B2B-XH-A-ND",
                 "Plug XH, 2-way, 3 A"),
    "B3B-XH-A": ("Connector_Generic:Conn_01x03", "J", conn(3), "wl-fast:JST_XH_B3B-XH-A_1x03_Drill1.0mm", "JST", "B3B-XH-A", "455-2248-ND", "Plug XH, 3-way, 3 A"),
    "B4B-XH-A": ("Connector_Generic:Conn_01x04", "J", conn(4), "wl-fast:JST_XH_B4B-XH-A_1x04_Drill1.0mm", "JST", "B4B-XH-A", "455-B4B-XH-A-ND", "Plug XH, 4-way, 3 A"),
    "B5B-XH-A": ("Connector_Generic:Conn_01x05", "J", conn(5), "wl-fast:JST_XH_B5B-XH-A_1x05_Drill1.0mm", "JST", "B5B-XH-A", "455-B5B-XH-A-ND",
                 "Plug XH, 5-way, 3 A"),
    "B5B-PH-K-S": ("Connector_Generic:Conn_01x05", "J", conn(5), "wl-fast:Encoder_5W_Keyed_Drill0.8mm", "JST", "B5B-PH-K-S", "455-1707-ND",
                   "Plug PH, 5-way, 2 A, strong pin 1 marks (encoder)"),
    "B8B-PHDSS": ("Connector_Generic:Conn_02x04_Odd_Even", "J", conn(8), "wl-fast:JST_PHD_B8B-PHDSS_2x04_Drill0.8mm", "JST", "B8B-PHDSS", "455-2230-ND",
                  "Plug PHD, two rows, 8-way, 3 A (air sensor only)"),
    "B4P-VH": ("Connector_Generic:Conn_01x04", "J", conn(4), "wl-fast:JST_VH_B4P-VH_1x04_Drill1.75mm", "JST", "B4P-VH", "455-B4P-VH-ND", "Plug VH, 4-way, 10 A (motor)"),
    **{f"PRPC{n:03d}SAAN-RC": (f"Connector_Generic:Conn_01x{n:02d}", "J", conn(n), f"Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical", "Sullins",
                               f"PRPC{n:03d}SAAN-RC", f"35-PRPC{n:03d}SAAN-RC-ND", f"Pin header, 1 x {n}, 2.54 mm, 3 A") for n in (2, 3, 4, 5, 8)},
    "206-8ST": ("Switch:SW_DIP_x08", "SW", conn(16), "Button_Switch_THT:SW_DIP_SPSTx08_Slide_9.78x22.5mm_W7.62mm_P2.54mm", "CTS", "206-8ST", "CT2068ST-ND",
                "Eight straps; switch n joins pins n and 17-n"),
    "B3F-1002": ("box:4 3", "SW", conn(4), "wl-fast:SW_Omron_B3F-1002", "Omron", "B3F-1002", "SW401-ND", "Push button, 6 x 6 mm; joins 3-4 with 1-2"),
    "TestPoint_5000": ("Connector:TestPoint", "TP", conn(1), "TestPoint:TestPoint_Keystone_5000-5004_Miniature", "Keystone", "5000", "36-5000-ND", "Test post, red"),
}
VALUE = {"WSL2512R4000FEA": "0.40", "WSL2512_5m": "0.005", "R2512_33R": "33", "R2512_1k": "1k", "R1210_47R": "47", "R0805_10k": "10k", "C_2200u_35V": "2200u",
         "C_470u_35V": "470u", "C_330u_10V": "330u", "C1210_2u2_100V": "2.2u", "C1210_10u_50V": "10u", "C0805_10u_25V": "10u", "C0805_1u_50V": "1u", "C0603_100n_50V": "100n"}

# What KiCad may call a pin that the maker calls otherwise. Everything not named here must be equal, apart from ~ { } _.
GUARD = {
    "INA180A2": {"": "OUT", "V+": "VS", "+": r"IN\+", "-": "IN-"},
    "TLV9002": {"": r"OUT\d", "+": r"IN\d\+", "-": r"IN\d-"},
    "TLV9001": {"": "OUT", "+": r"IN\+", "-": "IN-"},
    "LM339": {"": r"OUT\d", "+": r"IN\d\+", "-": r"IN\d-", "V+": "VCC", "V-": "GND"},
    "WSL2512R4000FEA": {"": r"\d"},
    "74HCT74": {"R": r"\dRD", "S": r"\dSD", "C": r"\dCP", "D": r"\dD", "Q": r"\dQ"},
    "SN74AHCT14": {"": r"\d[AY]"},
    "SN74HCT08": {"": r"\d[ABY]"},
    "SN74HCT32": {"": r"\d[ABY]"},
    "SM05": {"K": r"K\d"},
}
SIGNS = {"INA180A2", "TLV9002", "TLV9001", "LM339"}   # triangles: long names hidden, + and - drawn
SMALL = {"74HCT74", "HFBR-1414TZ", "ECS-2520MV-250", "ECS-2520MV-080"}   # smaller pin names, or they run into each other
HIDE = SIGNS | {"SN74AHCT14", "SN74HCT32", "SN74HCT08"} | {p for p, v in PARTS.items() if v[0].split(":")[0] in ("Device", "Connector_Generic", "Switch", "Connector", "Diode")
                                                          and p not in ("BAT54", "BAT54S")}

PIN = re.compile(r'\(pin \w+ \w+\s*\(at (\S+) (\S+) (\S+)\)\s*\(length (\S+)\)(?:\s*\(hide yes\))?\s*\(name "([^"]*)".*?\(number "([^"]*)"', re.S)


def bare(s):
    return re.sub(r"[~{}_ ]", "", s)


def agrees(part, stock, sheet, etype):
    if part == "STM32G081RBT6":
        return any(re.match(re.escape(t) + r"(?!\d)", sheet) for t in stock.split("/")[-1:] + stock.split("/")[:1])
    if part == "74HCT74" and stock.startswith("~") != sheet.startswith("~"):
        return False
    if part in PARTS and PARTS[part][0].startswith("Connector_Generic:"):
        return stock == f"Pin_{sheet}"
    m = GUARD.get(part, {}).get(bare(stock))
    if m is None and stock == "" and all(v[1] == P for v in PARTS[part][2].values()):
        return True     # a drawing without names: resistor, capacitor, switch, test post
    if m is None:
        return bare(stock) == bare(sheet)
    if stock == "" and part.startswith("SN74") and (etype == O) != sheet.endswith("Y"):
        return False
    return re.fullmatch(m, bare(sheet)) is not None


def sign(text, x, y):
    return (f'\t\t\t(text "{text}"\n\t\t\t\t(at {x:g} {y:g} 0)\n\t\t\t\t(effects\n\t\t\t\t\t(font\n\t\t\t\t\t\t(size 1.27 1.27)\n'
            f"\t\t\t\t\t)\n\t\t\t\t)\n\t\t\t)\n")


def from_library(part, src, pins):
    lib, name = src.split(":")
    b = K.extract_symbol(lib, name).replace(f'(symbol "{src}"', f'(symbol "{part}"', 1)
    b = re.sub(rf'\(symbol "{re.escape(name)}_(\d+_\d+)"', rf'(symbol "{part}_\1"', b)
    seen, out, i = set(), [], 0
    while True:
        s = b.find("(pin ", i)
        if s < 0:
            out.append(b[i:])
            break
        p = K._find_balanced(b, s)
        x, y, rot, length, stock, num = PIN.match(p).groups()
        sheet, etype = pins[num]
        assert agrees(part, stock, sheet, p.split()[1]), f"{part} pin {num}: KiCad says {stock!r}, the sheet {sheet!r}"
        seen.add(num)
        q = re.sub(r"^\(pin \w+", f"(pin {etype}", p).replace(f'(name "{stock}"', f'(name "{sheet}"', 1)
        extra = ""
        if part in SIGNS and etype == I:
            extra = "\n" + sign(sheet[-1], float(x) + float(length) + 1.02, float(y)).rstrip("\n")
        elif part in HIDE and etype == PI:   # the supply's name beside its lead
            up = 1 if rot == "90" else -1
            extra = "\n" + sign(sheet, float(x) + 2.0, float(y) + up * 0.7).rstrip("\n")
        if part in SMALL:
            q = q.replace("(size 1.27 1.27)", "(size 0.9 0.9)", 1)
        out += [b[i:s], q, extra]
        i = s + len(p)
    assert seen == set(pins), f"{part}: the stock symbol has pins {sorted(seen)}"
    b = "".join(out)
    if part in HIDE and not re.search(r"\(pin_names[^()]*(\([^()]*\)[^()]*)*\(hide yes\)", b[:b.find("(property")]):
        if "(pin_names" in b[:b.find("(property")]:
            b = re.sub(r"\(pin_names\s*(\(offset [^)]*\))?\s*\)", "(pin_names\n\t\t\t(offset 0)\n\t\t\t(hide yes)\n\t\t)", b, count=1)
        else:
            b = b.replace("\n", "\n\t\t(pin_names\n\t\t\t(hide yes)\n\t\t)\n", 1)
    return b


def box(part, left, pins):
    lp = [(n, *pins[n]) for n in left.split()]
    rp = sorted(((n, *pins[n]) for n in pins if n not in left.split()), key=lambda r: (-1 if r[2] == PI and r[1] in ("VCC", "VDD") else 0, r[1]))
    return L.build_ic_symbol(part, "U", part, "", "", "", "", lp, rp, barrier=False).lstrip("\t")


def banks(part, pins):
    """One box per bank and one for the supply."""
    def bank(name):
        m = re.match(r"P([LRTB])\d|VCCIO(\d)", name)
        return 0 if not m else 1 + (int(m[2]) if m[2] else {"T": 0, "R": 1, "B": 2, "L": 3}[m[1]])
    head, units = "", ""
    for u in range(5):
        mine = [(n, *v) for n, v in pins.items() if bank(v[0]) == u]
        lp = [q for q in mine if q[2] != IO]
        rp = [q for q in mine if q[2] == IO]
        if u == 0:
            lp, rp = [q for q in mine if q[1] == "VCC"], [q for q in mine if q[1] != "VCC"]
        else:
            lp += rp[len(rp) // 2:]
            rp = rp[:len(rp) // 2]
        b = L.build_ic_symbol(part, "U", part, "", "", "", "", lp, rp, half_w=20.32, barrier=False).lstrip("\t")
        s = b.index(f'\t\t(symbol "{part}_0_1"')
        e = b.index("\t\t(embedded_fonts")
        head = b[:s] if len(b[:s]) and u == 1 else head    # a bank's size decides where the reference and value stand
        units += b[s:e].replace(f'"{part}_0_1"', f'"{part}_{u + 1}_0"').replace(f'"{part}_1_1"', f'"{part}_{u + 1}_1"')
    return head + units + "\t\t(embedded_fonts no)\n\t)"


def symbol(part):
    src, ref, pins, fp, maker, mpn, dk, descr = PARTS[part]
    b = banks(part, pins) if src == "banks" else box(part, src[4:], pins) if src.startswith("box:") else from_library(part, src, pins)
    sheets = {p: r["maker_url"] for r in csv.DictReader(open(OUT / "sheets.csv")) for p in re.split(r", ", r["parts"])}
    want = {"Reference": ref, "Value": VALUE.get(part, part), "Footprint": fp, "Datasheet": sheets[part], "Description": descr, "ki_keywords": part,
            "ki_fp_filters": fp.split(":")[1], "Manufacturer": maker, "MPN": mpn, "Supplier": "DigiKey", "Supplier PN": dk}
    have = K._top_properties(b[:b.find(f'(symbol "{part}_')])
    for k, v in want.items():
        if k in have:
            b = b.replace(have[k], re.sub(r'^\(property\s+"[^"]+"\s+"(?:[^"\\]|\\.)*"', lambda m: f'(property "{k}" "{v}"', have[k]), 1)
        else:
            at = b.find(f'(symbol "{part}_')
            b = b[:at] + L._prop(k, v, 0, 0).lstrip("\t") + "\n\t\t" + b[at:]
    return "\t" + b


def edit_stock(lib, name, new, descr, pads, where=STOCK_FP):
    """A stock footprint with other pads or drills: {pad: {"size": (w, h), "drill": d}}."""
    t = (where / f"{lib}.pretty" / f"{name}.kicad_mod").read_text().replace(f'"{name}"', f'"{new}"')
    t = re.sub(r'\(descr "[^"]*"', f'(descr "{descr}"', t, count=1)
    for num, ch in pads.items():
        s = t.find(f'(pad "{num}" ')
        old = K._find_balanced(t, s)
        q = old
        if "size" in ch:
            q = re.sub(r"\(size [^)]*\)", "(size {:g} {:g})".format(*ch["size"]), q)
        if "at" in ch:
            q = re.sub(r"\(at [^)]*\)", "(at {:g} {:g})".format(*ch["at"]), q)
        if "drill" in ch:
            q = re.sub(r"\(drill [^)]*\)", f"(drill {ch['drill']:g})", q)
        assert q != old, (name, num)
        t = t[:s] + q + t[s + len(old):]
    return t


def footprints():
    out = {}
    n = "TO-247-3_Vertical_Drill1.8mm"
    out[n] = edit_stock("Package_TO_SOT_THT", "TO-247-3_Vertical", n, "KiCad TO-247-3_Vertical with 1.8 mm holes. IXYS DS100200, page 2: lead up to "
                        "1.4 x 0.8 mm, 1.61 mm across the corners; the stock hole is 1.5 mm", {p: {"drill": 1.8} for p in "123"})
    n = "TO-220-3_Vertical_Drill1.3mm"
    out[n] = edit_stock("Package_TO_SOT_THT", "TO-220-3_Vertical", n, "KiCad TO-220-3_Vertical with 1.3 mm holes. IR PD-94816, page 8: lead up to "
                        "0.93 x 0.55 mm, 1.08 mm across the corners; the stock hole is 1.1 mm", {p: {"drill": 1.3} for p in "123"})
    n = "TO-263-2_Vishay_73397"
    out[n] = edit_stock("Package_TO_SOT_SMD", "TO-263-2", n, "KiCad TO-263-2 with 1.26 mm wide lead pads. Vishay 73397: at least 1.257 mm; the stock "
                        "pads are 1.1 mm", {p: {"size": (4.6, 1.26)} for p in "13"})
    n = "HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm_Pad0.45mm"
    out[n] = edit_stock("Package_SO", "HVSSOP-8-1EP_3x3mm_P0.65mm_EP1.57x1.89mm", n, "KiCad's HVSSOP-8 with 0.45 mm wide pads as in TI 4225481/A; the "
                        "stock pads are 0.5 mm, 0.15 mm apart", {p: {"size": (1.45, 0.45)} for p in "12345678"})
    n = "TSOT-23-6_ADI-S6"
    e = [F.fp_text_ref(0, -2.75), F.fp_text_val(0, 2.75, n)]
    e += [F.fp_smd_pad(str(i + 1), -1.31, -.95 + .95 * i, 1.22, .62) for i in range(3)]
    e += [F.fp_smd_pad(str(i + 4), 1.31, .95 - .95 * i, 1.22, .62) for i in range(3)]
    e += [F.fp_line(-.8, y, .8, y, "F.SilkS") for y in (-1.56, 1.56)]
    e += [F.fp_poly([(-1.31, -1.45), (-1.55, -1.75), (-1.07, -1.75)], "F.SilkS")]
    e += [F.fp_rect(-.875, -1.45, .875, 1.45, "F.Fab", .1), F.fp_line(-.875, -1.0, -.425, -1.45, "F.Fab", .1)]
    e += [F.fp_rect(-2.18, -1.95, 2.18, 1.95, "F.CrtYd", .05)]
    out[n] = F.assemble(n, "ADI (Linear) S6, 6-lead TSOT-23, LTC DWG 05-08-1636. Pads as printed on page 24 of 699412fb", "TSOT-23-6 S6 LTC6994", e, "smd")
    n = "LED_0805_LiteOn_Pad1.2mm"
    out[n] = edit_stock("LED_SMD", "LED_0805_2012Metric", n, "KiCad LED_0805 with 1.2 x 1.2 mm pads as in Lite-On DS22-2000-073, page 7",
                        {p: {"at": (x, 0), "size": (1.2, 1.2)} for p, x in (("1", -1.05), ("2", 1.05))})
    out[n] = re.sub(r"(-?)1\.68(5?)\b", r"\g<1>1.95", out[n])     # outline and courtyard outside the longer pads
    n = "SOT-223-6_TI-DCQ_Pad0.65mm"
    out[n] = edit_stock("Package_TO_SOT_SMD", "SOT-223-6", n, "KiCad SOT-223-6 with 0.65 mm wide lead pads as in TI 4214845/C; the stock pads are 0.6 mm",
                        {p: {"size": (2.2, .65)} for p in "12345"})
    slow = ROOT / "hardware" / "lib"
    # Holes: the sheet's smallest hole must still be there after the board maker's tolerance (0.08 mm)
    n = "Broadcom_HFBR-x41xTZ_ST_Threaded_Drill1.15mm"
    out[n] = edit_stock("wl-juicer", "Broadcom_HFBR-x41xTZ_ST_Threaded", n, "The slow design's HFBR-x41xTZ land with 1.15 mm holes and 1.9 mm pads. Broadcom "
                        "AV02-0176EN asks for 1.02 mm; 1.15 mm less 0.08 mm is 1.07 mm. Port toward +x", {p: {"size": (1.9, 1.9), "drill": 1.15} for p in "12345678"}, slow)
    for name, new, pins, d, where, lib in (
            ("JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "JST_XH_B2B-XH-A_1x02_Drill1.05mm", 2, 1.05, STOCK_FP, "Connector_JST"),
            ("JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", "JST_XH_B3B-XH-A_1x03_Drill1.0mm", 3, 1.0, STOCK_FP, "Connector_JST"),
            ("JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical", "JST_XH_B4B-XH-A_1x04_Drill1.0mm", 4, 1.0, STOCK_FP, "Connector_JST"),
            ("JST_PHD_B8B-PHDSS_2x04_P2.00mm_Vertical", "JST_PHD_B8B-PHDSS_2x04_Drill0.8mm", 8, .8, STOCK_FP, "Connector_JST"),
            ("JST_VH_B4P-VH_1x04_P3.96mm_Vertical", "JST_VH_B4P-VH_1x04_Drill1.75mm", 4, 1.75, STOCK_FP, "Connector_JST"),
            ("JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical", "JST_XH_B5B-XH-A_1x05_Drill1.0mm", 5, 1.0, STOCK_FP, "Connector_JST"),
            ("Encoder_5W_Keyed", "Encoder_5W_Keyed_Drill0.8mm", 5, .8, slow, "wl-juicer")):
        out[new] = edit_stock(lib, name, new, f"{name} with {d:g} mm holes: JST's smallest hole stays after the board maker's tolerance of 0.08 mm",
                              {str(i): {"drill": d} for i in range(1, pins + 1)}, where)
    n = "SW_Omron_B3F-1002"
    t = edit_stock("Button_Switch_THT", "SW_PUSH_6mm_H4.3mm", n, "KiCad SW_PUSH_6mm_H4.3mm with Omron's own four terminal numbers, B3F sheet page 4, top view", {})
    for new in "4321":      # the stock pads stand in the order upper left, upper right, lower left, lower right
        t = re.sub(r'\(pad "[12]" ', f'(pad "@{new}" ', t, count=1)
    out[n] = t.replace('(pad "@', '(pad "')
    n = "TerminalBlock_OnShore_OSTTC022162_1x02_P5.08mm"
    e = [F.fp_text_ref(2.54, -5.2), F.fp_text_val(2.54, 4.4, n), F.fp_pad("1", 0, 0, 2.6, 1.3, "rect"), F.fp_pad("2", 5.08, 0, 2.6, 1.3, "circle")]
    e += [F.fp_rect(-3.1, -4.2, 8.18, 3.3, "F.Fab", .1), F.fp_rect(-3.22, -4.32, 8.3, 3.42, "F.SilkS", .12), F.fp_rect(-3.95, -4.7, 9.03, 3.8, "F.CrtYd", .05)]
    e += [F.fp_line(-3.1, 2.4, 8.18, 2.4, "F.Fab", .1), F.fp_poly([(0, 3.7), (-.5, 4.4), (.5, 4.4)], "F.SilkS")]
    out[n] = F.assemble(n, "On Shore OSTTC022162, 2 poles, 5.08 mm, 1.30 mm holes. Wires enter at +y (3.3 mm from the pins). Drawing OSTTCXX2162 Rev. A",
                        "screw terminal 5.08 OSTTC", e, "through_hole")
    n = "R_2512_WSL_5-6.9mOhm"
    e = [F.fp_text_ref(0, -2.85), F.fp_text_val(0, 2.85, n)]
    e += [F.fp_smd_pad(p, x, 0, 2.11, 3.68) for p, x in (("1", -2.645), ("2", 2.645))]
    e += [F.fp_line(-1.35, y, 1.35, y, "F.SilkS") for y in (-1.72, 1.72)]
    e += [F.fp_rect(-3.175, -1.59, 3.175, 1.59, "F.Fab", .1), F.fp_rect(-3.95, -2.09, 3.95, 2.09, "F.CrtYd", .05)]
    out[n] = F.assemble(n, "Vishay WSL2512...18, 0.005 to 0.0069 ohm. Vishay 31057, page 2: a 2.11, b 3.68, l 3.18 mm", "resistor 2512 WSL sense", e, "smd")
    n = "R_2512_WSL_7-500mOhm"
    e = [F.fp_text_ref(0, -2.85), F.fp_text_val(0, 2.85, n)]
    e += [F.fp_smd_pad(p, x, 0, 1.65, 3.68) for p, x in (("1", -2.855), ("2", 2.855))]
    e += [F.fp_line(-1.8, y, 1.8, y, "F.SilkS") for y in (-1.72, 1.72)]
    e += [F.fp_rect(-3.175, -1.59, 3.175, 1.59, "F.Fab", .1), F.fp_rect(-3.93, -2.09, 3.93, 2.09, "F.CrtYd", .05)]
    out[n] = F.assemble(n, "Vishay WSL2512, 0.007 to 0.5 ohm. Vishay 30100, page 2: a 1.65, b 3.68, l 4.06 mm", "resistor 2512 WSL sense", e, "smd")
    return out


def table(kind, rows):
    body = "".join(f'\t(lib (name "{n}") (type "KiCad") (uri "{u}") (options "") (descr "{d}"))\n' for n, u, d in rows)
    return f"({kind}_lib_table\n\t(version 7)\n{body})\n"


def main():
    text = ('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
            + "\n".join(symbol(p) for p in PARTS) + "\n)\n")
    (OUT / "wl-fast.kicad_sym").write_text(text)
    pretty = OUT / "wl-fast.pretty"
    pretty.mkdir(exist_ok=True)
    fps = footprints()
    for old in pretty.glob("*.kicad_mod"):
        if old.stem not in fps:
            old.unlink()
    for n, t in fps.items():
        (pretty / f"{n}.kicad_mod").write_text(t)
    (OUT / "sym-lib-table").write_text(table("sym", [("wl-fast", "${KIPRJMOD}/wl-fast.kicad_sym", "The fast pump's parts, from gen/gen_parts.py")]))
    libs = sorted({v[3].split(":")[0] for v in PARTS.values()})
    uri = {"wl-fast": "${KIPRJMOD}/wl-fast.pretty", "wl-juicer": "${KIPRJMOD}/../../lib/wl-juicer.pretty"}
    (OUT / "fp-lib-table").write_text(table("fp", [(n, uri.get(n, "${KICAD10_FOOTPRINT_DIR}/" + n + ".pretty"), "") for n in libs]))
    with open(OUT / "parts.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("part,maker,order_number,digikey,symbol_drawing,footprint,footprint_is".split(","))
        own = {"wl-fast": "own", "wl-juicer": "slow design's"}
        for p, v in PARTS.items():
            src = "own box" if v[0].startswith("box:") else ("slow design's " if v[0].startswith("wl-juicer") else "KiCad ") + v[0]
            w.writerow([p, v[4], v[5], v[6], src, v[3], own.get(v[3].split(":")[0], "KiCad, unchanged")])
    print(f"{len(PARTS)} symbols, {len(fps)} own footprints")


if __name__ == "__main__":
    main()
