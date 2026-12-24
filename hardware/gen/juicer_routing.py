"""The juicer board's routing: net classes, planes, power copper, and the routed copper's record.

Step 9q Part B. The board is AUTOROUTED (the owner, 2026-12-21), and stays reproducible:

  * the RULES are here: NET_CLASSES (written to juicer.kicad_pro by write_project()), the GND planes
    and the drawn power copper (zones(), which gen_juicer_pcb.build() puts on the board);
  * the ROUTED COPPER is hardware/juicer/routing.json: every track and via the router (KiCadRoutingTools,
    wl.yaml third_party) or a hand laid, with a key over the netlist and the placement it was routed
    for. gen_juicer_pcb.py replays it, so a plain run writes the routed board again. It is refused if the
    netlist or a part's place has changed since (gen_juicer_pcb.check_routing);
  * the FILLS are hardware/juicer/routing-fill.json: KiCad's own fill of every zone, replayed too, so
    the committed board can be plotted as it is. tests/test_routing.py refills it and compares.

A board edited in KiCad goes back into the two files with `gen_juicer_pcb.py --freeze-routing`.
route_juicer.py drives the router; it is not run by any generator or test.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTING = ROOT / "hardware" / "juicer" / "routing.json"
FILLS = ROOT / "hardware" / "juicer" / "routing-fill.json"

# ---------------------------------------------------------------------------------------------
# Net classes. Widths from IPC-2221's external-layer fit, I = 0.048 dT^0.44 A^0.725 (A in mil^2), for
# 1 oz copper and a 10 C rise: 0.2 mm 0.6 A, 0.5 mm 1.2 A, 1.0 mm 2.0 A, 1.5 mm 2.7 A. PCBWay's
# standard process: >= 0.15 / 0.15 mm track and gap,  >= 0.2 drill, >= 0.15 annular ring at no extra
# cost (its floor is 0.09 mm). Everything here stands on or above the standard.
# ---------------------------------------------------------------------------------------------
VIA_SMALL, VIA, VIA_BIG = (0.5, 0.2), (0.6, 0.3), (0.8, 0.4)
NET_CLASSES = {
    # name: (track, clearance, (via, drill), nets, why)
    "Default": (0.15, 0.15, VIA_SMALL, (), "logic at milliamps (0.5 A at 10 C); at 0.2 / 0.2 the sequencer's nets do not "
                                     "all fit. route_juicer.py lays its sensitive groups at SENSITIVE_RULE"),
    "Battery": (0.5, 0.2, VIA_BIG, ("PACK_A_IN", "PACK_B_IN", "PACK_A", "PACK_B", "VCELL", "VBAT"),
                "1.36 A peak, 3 A at the fuse: carried by POWER_ZONES; the track is for the taps "
                "(sense dividers, controllers, gate pull-ups)"),
    "Motor": (1.2, 0.25, VIA_BIG, ("PHASE_A_1", "PHASE_A_2", "PHASE_B_1", "PHASE_B_2", "PHASE_A_RTN",
                                   "PHASE_B_RTN", "PHASE_A_SENSE", "PHASE_B_SENSE"),
              "0.68 A a phase, 1.0 A rated; 1.2 mm carries 2.3 A at 10 C"),
    "Rail": (0.5, 0.15, VIA, ("+5V", "+3V3", "+5V_ABD", "+5V_ABD_PRE", "LDO3_IN"), "at most 0.4 A"),
    "FiberLED": (0.6, 0.2, VIA, ("WIT_LED_A", "WIT_LED_K", "STAT_LED_A", "STAT_LED_K"),
                 "60-100 mA in tens of nanoseconds: wide for inductance"),
    "Chassis": (2.0, 0.5, VIA_BIG, ("CHASSIS",), "ESD to the bond at H5"),
    "Clock": (0.2, 0.22, VIA, ("OSC_IN", "OSC_OUT", "XTAL_MID", "STEP_CLK", "GATED_STEP", "STEP"),
              "11.0592 MHz and the step clock: more room to their neighbours (0.22 is what fits between two SOIC pins)"),
}
SENSITIVE_RULE = (0.2, 0.2)
MINIMUMS = {"min_clearance": 0.15, "min_track_width": 0.15, "min_via_diameter": 0.5,
            "min_through_hole_diameter": 0.2, "min_via_annular_width": 0.15, "min_hole_clearance": 0.25,
            "min_hole_to_hole": 0.25, "min_copper_edge_clearance": 0.3}


def class_of(net: str) -> str:
    return next((c for c, v in NET_CLASSES.items() if net in v[3]), "Default")


def project_text(default: tuple[float, float] | None = None) -> str:
    """juicer.kicad_pro. KiCad fills in every setting that is not here with its default. `default`: another
    track and clearance for the Default class, for a routing stage."""
    classes = []
    for i, (name, (w, c, (via, drill), _nets, _why)) in enumerate(NET_CLASSES.items()):
        if name == "Default" and default:
            w, c = default
        classes.append({"name": name, "track_width": w, "clearance": c, "via_diameter": via, "via_drill": drill,
                        "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_gap": 0.25,
                        "diff_pair_width": 0.2, "diff_pair_via_gap": 0.25, "bus_width": 12, "wire_width": 6,
                        "line_style": 0, "pcb_color": "rgba(0, 0, 0, 0.000)",
                        "schematic_color": "rgba(0, 0, 0, 0.000)",
                        "priority": 2147483647 if name == "Default" else i - 1})
    patterns = [{"netclass": name, "pattern": n} for name, v in NET_CLASSES.items() for n in v[3]]
    return json.dumps({
        "board": {"design_settings": {"rules": MINIMUMS}},
        "meta": {"filename": "juicer.kicad_pro", "version": 3},
        "net_settings": {"classes": classes, "meta": {"version": 4}, "net_colors": None,
                         "netclass_assignments": None, "netclass_patterns": patterns},
        "schematic": {},
    }, indent=2) + "\n"


def write_project(path: Path) -> None:
    """Every generator writes the same project file (kicad_sch's stub until Step 9q)."""
    path.write_text(project_text())


# ---------------------------------------------------------------------------------------------
# Copper drawn, not routed. (name, net, layers, priority, solid pads, polygon). Pack B's cluster is
# pack A's 32 mm to the right, and phase B's stage is phase A's 37 mm to the right.
# ---------------------------------------------------------------------------------------------
F, B, I1, I2 = "F.Cu", "B.Cu", "In1.Cu", "In2.Cu"


def _shift(pts, dx):
    return [(round(x + dx, 3), y) for x, y in pts]


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# Fused pack input: J1.1 to the fuse holder's first clip, both layers.
PACK_IN = [(86.55, 2.4), (101.2, 2.4), (101.2, 9.8), (89.9, 9.8), (89.9, 8.15), (86.55, 8.15)]
# The fuse to the pack node: D2's cathode and Q2's drain. Its lower edge is the drain pad's, so that U4
# pin 7's Kelvin trace leaves the pad itself (4414fc pp.7-8).
PACK = [(107.6, 2.4), (111.3, 2.4), (111.3, 11.6), (109.22, 13.8), (109.22, 18.96), (106.0, 18.96), (106.0, 19.3),
        (100.6, 19.3), (100.6, 13.4), (102.6, 11.4), (102.6, 6.8), (107.6, 6.8)]     # wide left of C25, which cuts it
# D2's and D3's return to J1's and J3's GND pin: the shortest and widest copper there is room for.
# (Square where it meets the GND plane: a slanted edge leaves a sliver of a gap there.)
SURGE_GND = [(90.2, 5.2), (93.8, 5.2), (93.8, 10.05), (96.9, 10.05), (96.9, 19.2),
             (91.5, 19.2), (91.5, 17.85), (90.2, 17.85)]      # the notch: NOT_PHASE_A_DIR cuts that corner off
# The sources, from their pads' own edges: U4/U5 pin 6's Kelvin trace reaches pad 1 outside this copper.
VCELL_A = [(110.03, 15.9), (116.5, 15.9), (116.5, 25.6), (112.4, 25.6), (112.4, 19.21), (110.03, 19.21)]
VCELL_B = [(142.03, 15.9), (148.1, 15.9), (148.1, 18.1), (144.2, 18.1), (144.2, 25.45), (142.3, 25.45),
           (142.3, 19.21), (142.03, 19.21)]
VCELL_STRIP = _rect(112.4, 18.0, 144.2, 24.6)
# Q1's drain with C1-C3's hot plates; the room left open is their GND plates'.
VBAT_Q1 = [(148.6, 10.3), (150.8, 10.3), (150.8, 13.6), (153.2, 13.6), (153.2, 10.3), (157.4, 10.3), (157.4, 14.7),
           (153.95, 14.7), (153.95, 16.5), (157.4, 16.5), (157.4, 19.6), (151.6, 19.6), (151.6, 22.8), (149.3, 22.8),
           (149.3, 19.4), (148.6, 19.0)]
# VBAT's trunk on B.Cu: Q1's drain, along y 10.2-14.4 behind the pack headers, through the moat's ONE opening
# (x 84-85.5, y 2-10), down inside the corner and along the bridges' supply pins. Its branch at x 146-150
# feeds the regulators along y 26-31.
VBAT_TRUNK = [(157.4, 10.2), (157.4, 20.2), (150.0, 20.2), (150.0, 30.6), (118.8, 30.6), (118.8, 26.2),
              (145.6, 26.2), (145.6, 14.4), (83.7, 14.4), (83.7, 28.2), (11.8, 28.2), (11.8, 23.2), (80.2, 23.2),
              (80.2, 2.6), (86.3, 2.6), (86.3, 8.45), (89.6, 8.45), (89.6, 10.2)]
VBAT_U1 = [(118.8, 28.3), (120.4, 28.3), (120.4, 26.2), (123.5, 26.2), (123.5, 28.4), (126.1, 28.4), (126.1, 33.2),
           (118.8, 33.2)]
VBAT_U2 = [(137.6, 26.5), (139.1, 26.5), (139.1, 28.4), (140.8, 28.4), (140.8, 26.2), (142.6, 26.2), (142.6, 28.4),
           (145.1, 28.4), (145.1, 33.2), (138.5, 33.2), (138.5, 29.0), (137.6, 29.0)]
VBAT_BULK = _rect(12.2, 20.4, 14.8, 25.6)          # C84.1, and C87.1 37.5 to its right
# The bulk capacitors' GND plates, solid, each to its own vias (drawn_vias()).
BULK_GND = {"C1": (151.4, 8.6, 152.95, 13.36), "C2": (154.2, 14.94, 160.5, 16.3), "C3": (152.3, 20.3, 156.4, 22.7),
            "C5": (123.8, 24.4, 126.0, 28.1), "C6": (118.0, 24.4, 120.2, 28.1), "C10": (142.85, 26.3, 147.0, 28.2),
            "C11": (139.35, 24.5, 140.6, 28.1), "C84": (15.2, 20.4, 18.8, 23.6), "C87": (52.7, 20.4, 56.3, 23.6)}
RTN = [(25.8, 12.0), (28.15, 12.0), (28.15, 23.6), (41.8, 23.6), (41.8, 28.3), (30.2, 28.3), (30.2, 26.2),
       (25.8, 26.2)]
SENSE = [(28.35, 12.0), (32.0, 12.0), (35.9, 19.6), (35.9, 23.1), (34.0, 23.1), (34.0, 20.6), (31.4, 16.6),
         (28.35, 16.6)]
SENSE_GND = _rect(37.2, 20.6, 43.2, 23.1)
LDO_TABS = {"U1": (127.2, 28.0, 138.2, 40.3), "U2": (146.2, 28.4, 157.2, 40.3), "U3": (26.0, 75.9, 37.0, 88.1)}
OUTLINE_IN = 0.5        # the planes' edge inside the outline (PCBWay 0.3)


def _grid(xs, ys):
    return [(x, y) for x in xs for y in ys]


# +5V's trunk, from U1 to the fiber corner. The receiver U204 is specified from 4.75 V (AV02-0176EN p.26) and U1's low
# corner is 4.788 V, so the board may lose 38 mV on the way; the 0.5 mm net the router lays loses 205. Its way was found
# once by push_route.py's search at this width, and is drawn from there; each change of layer is a via.
TRUNK_W, TRUNK_VIA = 1.5, (1.2, 0.7)       # the via has 40 % less resistance than a 0.8 / 0.4, and stays inside the track
TRUNK = [
    ("F.Cu", [(125.8, 36.1), (126, 36.1), (126.1, 36.2), (126.2, 36.2), (126.7, 36.7), (126.7, 36.8), (126.8, 36.9),
     (126.8, 37.6), (126.9, 37.7), (126.9, 38.2), (126.1, 39), (126, 39), (125.9, 39.1), (125.8, 39.1), (125.7,
     39.2), (125.6, 39.2), (125.2, 39.6), (125.2, 39.8), (125.1, 39.9), (125.1, 41.5), (126.7, 43.1), (128, 43.1),
     (129.9, 41.2), (130, 41.2), (130.4, 41.6), (133.2, 41.6), (134.5, 42.9), (134.5, 43), (134.6, 43.1), (134.6,
     43.3), (133.7, 44.2), (133.7, 44.3), (133.6, 44.4), (133.6, 44.6), (133.5, 44.7), (133.5, 45.8), (133.3, 46),
     (133.3, 46.1), (133.5, 46.3)]),
    ("B.Cu", [(133.5, 46.3), (133.6, 46.4), (135.3, 46.4), (137.4, 48.5), (137.5, 48.5), (137.6, 48.6), (137.7,
     48.6), (138, 48.9), (138, 49), (138.1, 49.1), (138.1, 49.2), (138.2, 49.3), (138.2, 50.6), (138.5, 50.9),
     (138.5, 51.2), (139, 51.7), (139.1, 51.7), (139.2, 51.8), (139.3, 51.8), (139.4, 51.9), (139.7, 51.9), (140.7,
     52.9), (140.9, 52.9), (141, 52.8), (141.8, 52.8), (141.9, 52.9), (142, 52.9), (142.1, 53), (142.2, 53), (142.3,
     53.1)]),
    ("F.Cu", [(142.3, 53.1), (142.3, 53.2), (142.5, 53.4), (142.5, 53.5), (145.1, 56.1), (146.7, 56.1), (146.9,
     56.3), (147, 56.3), (147.2, 56.5), (147.2, 56.6), (147.3, 56.7), (147.3, 56.8), (147.8, 57.3), (147.8, 57.5),
     (147.9, 57.6), (147.9, 58.2), (147.7, 58.4), (147.7, 58.5), (147.5, 58.7), (147.5, 59.4), (147.9, 59.8), (147.9,
     59.9), (148, 60), (148, 60.1), (148.1, 60.2), (148.1, 60.7), (147.4, 61.4)]),
    ("B.Cu", [(147.4, 61.4), (147.3, 61.5), (147.3, 61.6), (144.4, 64.5), (144.4, 66.1), (145.1, 66.8), (147.1,
     66.8), (147.2, 66.7), (147.3, 66.7), (147.4, 66.6), (147.5, 66.6), (147.6, 66.5), (148.3, 66.5), (148.4, 66.6),
     (148.5, 66.6), (148.8, 66.9), (148.9, 66.9), (150.4, 68.4), (150.3, 68.5), (150.3, 69.4), (151.9, 71), (157,
     71)]),
    ("F.Cu", [(157, 71), (156.9, 71.1), (156.9, 72.4), (157.3, 72.8), (157.3, 72.9), (157.4, 73), (157.4, 77.9),
     (156.8, 78.5), (156.6, 78.5), (156.5, 78.6), (156.4, 78.6), (156.3, 78.7), (156.2, 78.7), (156, 78.9), (156,
     79), (154.6, 80.4), (154.6, 80.5), (154.5, 80.6), (156.3, 82.4), (157.3, 82.4), (157.6, 82.7)]),
    ("B.Cu", [(157.6, 82.7), (156.8, 83.5), (154.1, 83.5), (154, 83.6), (153.8, 83.6), (153.7, 83.7), (153.6, 83.7),
     (152.7, 84.6), (151.5, 84.6), (151.4, 84.7), (151.3, 84.7), (151.2, 84.8), (151.1, 84.8), (150.6, 85.3), (150.6,
     89.2), (151.6, 90.2), (151.6, 90.3), (151.8, 90.5), (151.8, 90.7), (151.9, 90.8), (151.9, 91.1), (152.1, 91.3)]),
    ("F.Cu", [(152.1, 91.3), (151.1, 92.3), (149.4, 92.3), (149.3, 92.4), (146.5, 92.4), (146.4, 92.5),
     (146.2, 92.5), (145.7, 93), (145.7, 93.1), (145.6, 93.2), (145.6, 94.4), (145.3, 94.7)]),
    ("B.Cu", [(145.3, 94.7), (144.5, 95.5), (143.6, 95.5), (143.5, 95.6), (143.4, 95.6), (143.3, 95.7), (138.6,
     95.7), (138.5, 95.8), (138.4, 95.8), (137.8, 96.4), (137.7, 96.4), (137.6, 96.5), (137.5, 96.5), (137.4, 96.6),
     (137.3, 96.6), (137, 96.9), (137, 97)]),
    ("F.Cu", [(137, 97), (136.9, 97.1), (136.9, 97.2), (136.8, 97.3), (136.8, 98.3), (137.5, 99), (137.5, 100.2),
     (136.4, 101.3), (136.4, 101.8), (136.8, 102.2), (136.8, 102.3), (136.9, 102.4), (136.9, 105), (137.1, 105.2)]),
    ("B.Cu", [(137.1, 105.2), (137.3, 105.4), (137.3, 106.2), (136.4, 107.1)]),
    ("F.Cu", [(136.4, 107.1), (136.4, 110.1), (136.2, 110.3), (136.2, 112.2), (135.8, 112.6), (135.8, 113.8)]),
    ("B.Cu", [(135.8, 113.8), (131.5, 118.1), (131.5, 118.7), (132.4, 119.6), (133.5, 119.6), (134.2, 120.3), (138.0, 120.3)]),
]


# R222 pulls REWARD_IN down at U50's buffer (R-L113): the track passes U50.6 and ends at R222, so wherever it breaks
# the MCU's tap reads "no request" or the true line, never a floating input. Nothing else may join this piece.
TAP_END = [(117.325, 70.2), (117.325, 69.93), (117.025, 69.63), (116.0, 69.63), (114.67, 68.3), (113.0, 68.3),
           (112.325, 68.975), (112.325, 70.83)]


def drawn_vias() -> list[list]:
    """[net, x, y, diameter, drill]: what joins the drawn copper's layers, and the regulators' heat."""
    d, h = VIA_BIG
    out = [["VCELL", x, y, d, h] for x, y in _grid((113.4, 114.6, 115.8), (21.4, 22.6, 23.8))]
    out += [["VCELL", x, y, d, h] for x, y in _grid((142.75, 143.7), (20.0, 21.0, 22.0, 23.0))]
    out += [["VBAT", x, y, d, h] for x, y in _grid((154.4, 155.5, 156.6), (11.2, 12.3, 13.4))]
    out += [["VBAT", x, y, d, h] for x, y in ((121.2, 27.2), (121.2, 28.2), (121.2, 29.2), (122.5, 29.2), (123.6, 29.2),
                                              (124.7, 29.2), (139.4, 29.2), (139.4, 30.2), (141.0, 29.2), (142.1, 29.2),
                                              (143.2, 29.2), (144.3, 29.2))]
    out += [["GND", x, y, *VIA] for x, y in ((151.8, 9.2), (152.6, 9.2), (158.6, 15.0), (159.6, 15.0), (158.6, 16.0),
                                             (159.6, 16.0), (155.0, 21.0), (155.0, 22.0), (156.0, 21.0), (156.0, 22.0),
                                             (124.0, 25.2), (125.0, 25.2), (118.5, 25.2), (119.5, 25.2), (145.0, 27.3),
                                             (146.0, 27.3), (139.95, 26.2), (17.6, 21.2), (17.6, 22.4), (18.4, 21.2),
                                             (18.4, 22.4), (55.1, 21.2), (55.1, 22.4), (55.9, 21.2), (55.9, 22.4))]
    out += [[f"PACK_{p}_SENSE", x + dx, y, *VIA] for p, dx in (("A", 0.0), ("B", 32.0)) for x, y in ((112.9, 15.1), (98.6, 16.9))]
    out += [[f"PACK_{p}_FET_G", x + dx, y, *VIA] for p, dx in (("A", 0.0), ("B", 32.0)) for x, y in ((112.0, 15.1), (99.9, 16.1))]
    out += [["VBAT", x + dx, 24.6, d, h] for dx in (0.0, 37.5) for x in (12.9, 14.0)]
    out += [["GND", x + dx, y, d, h] for dx in (0.0, 37.49) for x, y in _grid((39.6, 40.7, 41.8), (21.2, 22.4))]
    out += [["GND", x, y, *VIA] for x, y in ((104.81, 10.72), (136.81, 10.72), (108.91, 11.95), (120.7, 31.2),
                                             (25.0, 25.3), (62.0, 25.3))]
    out += [["VBAT", 14.9, 81.6, d, h], ["VBAT", 75.3, 47.9, d, h]]
    out += [["+5V", 83.3, 29.6, *VIA]] + [["+5V", *pts[0], *TRUNK_VIA] for _lay, pts in TRUNK[1:]]
    out += [["+5V", *TRUNK[-1][1][-1], *VIA_BIG]]
    # The fiber LEDs' drivers, Q201 and Q202: a second way to the planes for each source.
    out += [["GND", 132.88, 125.62, *VIA_SMALL], ["GND", 119.11, 124.72, *VIA_SMALL]]
    # The surge clamps, D2 and D3: more ways to the planes, or one via takes two thirds of what it may carry.
    out += [["GND", x, y, *VIA] for x, y in ((93.7, 16.1), (93.7, 17.9), (125.7, 17.9))]
    # Under each regulator's tab: in the paste mask's own gaps (KiCad's TO-263-5 prints four windows).
    for u, (cx, cy) in {"U1": (132.7, 34.15), "U2": (151.75, 34.15), "U3": (31.5, 82.0)}.items():
        out += [["GND", cx, round(cy + dy, 3), *VIA] for dy in (-4.6, -3.45, -2.3, -1.15, 0, 1.15, 2.3, 3.45, 4.6)]
        out += [["GND", round(cx + dx, 3), cy, *VIA] for dx in (-3.6, -2.4, -1.2, 1.2, 2.4, 3.6)]
    return out


CROSSINGS = [("PHASE_A_DIR", 0.2, 77.97, 81.35, 88.2), ("NOT_PHASE_A_DIR", 0.2, 77.40, 81.75, 87.8),
             ("PHASE_B_DIR", 0.2, 76.83, 82.15, 87.4), ("NOT_PHASE_B_DIR", 0.2, 76.26, 82.55, 87.0),
             ("HOLD", 0.2, 75.69, 82.95, 86.85),
             ("MOTOR_CUT_MCU", 0.2, 75.12, 82.8, 86.5), ("+5V", 0.5, 74.33, 83.5, 86.0)]      # the cut-off: farthest from PHASE_A_DIR


def drawn_tracks() -> list[list]:
    """[net, layer, width, x0, y0, x1, y1]: the Kelvin traces (floorplan.md Sec.7 rule 1), each from its
    controller's pin to its own FET's pad; the motor's phases; the moat's crossings (rule 5); the crystal
    (rule 9); and CHASSIS's one conductor (rule 4)."""
    out = []

    def line(net, w, *pts, dx=0.0, layer=F):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            out.append([net, layer, w, round(x0 + dx, 3), y0, round(x1 + dx, 3), y1])
    for net, dx in (("PACK_A", 0.0), ("PACK_B", 32.0)):
        line(net, 0.25, (107.68, 20.8), (107.68, 18.6), dx=dx)
        line("VCELL", 0.25, (108.32, 20.8), (108.32, 19.75), (109.62, 19.75), (109.62, 18.9), (110.6, 18.9), dx=dx)
        # The FET's gate from its resistor, round the pack node's copper rather than through it.
        line(f"{net}_FET_G", 0.2, (110.67, 15.1), (112.0, 15.1), dx=dx)
        line(f"{net}_FET_G", 0.2, (112.0, 15.1), (111.0, 16.1), (99.9, 16.1), dx=dx, layer=B)
        line(f"{net}_FET_G", 0.2, (99.9, 16.1), (99.9, 23.0), (100.53, 23.63), (104.9, 23.63), dx=dx)
        # The pack's sense lead out of the pocket between the pack's copper (F.Cu) and VBAT's trunk (B.Cu).
        line(f"{net}_SENSE", 0.2, (108.13, 13.0), (112.1, 13.0), (112.9, 13.8), (112.9, 15.1), dx=dx)
        line(f"{net}_SENSE", 0.2, (112.9, 15.1), (112.9, 16.4), (112.4, 16.9), (98.6, 16.9), dx=dx, layer=B)
    # What crosses the motor corner's moat crosses at its one opening (floorplan.md Sec.6.3, R-L80), on F.Cu
    # past J1's fused copper: 45-degree lanes x - y = u, in the order both sides leave them.
    for net, w, u, x0, x1 in CROSSINGS:
        line(net, w, (x0, round(x0 - u, 3)), (x1, round(x1 - u, 3)))
    # +5V on from the opening down the moat's outer side at its own width: left to the router it was 24 mm of 0.15.
    line("+5V", 0.5, (86.0, 11.67), (86.0, 39.0), (87.6, 40.6))
    # and down its inner side, past VBAT's trunk, to VREF's corner (U53, C90, R83): it was 20 mm of 0.15 there.
    line("+5V", 0.5, (83.5, 9.17), (83.3, 9.37), (83.3, 29.6))
    line("+5V", 0.5, (83.3, 29.6), (83.3, 48.7), (81.6, 50.4), layer=B)
    line("REWARD_IN", 0.15, *TAP_END)
    # The motor cut-off's gate: the long track ends in R223's pad, and R223 has its own way on to Q203's gate, so that a
    # break anywhere in the long track leaves R223 holding the gate low.
    line("MOTOR_CUT_MCU", 0.2, (82.8, 7.68), (82.8, 28.5), (82.75, 28.55), (82.75, 33.15), (81.75, 34.15))   # 0.15 clear of the +5V via
    line("MOTOR_CUT_MCU", 0.2, (81.75, 34.15), (80.31, 35.59), (80.31, 36.05))
    for lay, pts in TRUNK:
        line("+5V", TRUNK_W, *pts, layer=lay)
    # The motor's phases, through-hole pin to pin with no via: A1 and B1 on F.Cu, A2 and B2 on B.Cu. Their rows
    # stand 1.1 mm or more apart, edge to edge, so that a gate track can change layer between any two. A1 and
    # A2 pass outside J7 to its two lower pins, so nothing crosses on a layer.
    m = 1.2
    line("PHASE_A_1", m, (31.5, 29.66), (29.0, 29.66), (29.0, 34.4), (2.2, 34.4), (2.2, 49.75), (5.15, 49.75))
    line("PHASE_A_1", m, (13.5, 29.66), (11.3, 29.66), (11.3, 34.4))
    for x0, x1 in ((40.5, 38.0), (22.5, 20.0)):
        line("PHASE_A_2", m, (x0, 29.66), (x1, 29.66), (x1, 36.7), layer=B)
    line("PHASE_A_2", m, (38.0, 36.7), (2.2, 36.7), (2.2, 47.25), (5.15, 47.25), layer=B)
    for x0, x1 in ((68.5, 66.0), (50.5, 48.0)):
        line("PHASE_B_1", m, (x0, 29.66), (x1, 29.66), (x1, 39.0))
    line("PHASE_B_1", m, (66.0, 39.0), (14.5, 39.0), (8.75, 44.75), (5.15, 44.75))
    for x0, x1 in ((77.5, 75.0), (59.5, 57.0)):
        line("PHASE_B_2", m, (x0, 29.66), (x1, 29.66), (x1, 41.5), layer=B)
    line("PHASE_B_2", m, (75.0, 41.5), (7.5, 41.5), (6.75, 42.25), (5.15, 42.25), layer=B)
    # VBAT from its trunk to Q3 (the ABD05 and its regulator), outside the motor corner's moat.
    line("VBAT", 1.0, (86.9, 13.5), (86.9, 61.2), (85.8, 62.3), (17.5, 62.3), (15.4, 64.4), (15.4, 81.1), (14.9, 81.6), layer=B)
    line("VBAT", 0.6, (14.9, 81.6), (16.0, 81.25), (16.5, 81.25))
    # C25, in the pack A node's pour, to R1; C23, C25 and C26 to their own GND vias.
    line("PACK_A_SENSE", 0.2, (107.36, 11.0), (107.36, 12.23), (108.13, 13.0))
    line("GND", 0.3, (104.81, 11.72), (104.81, 10.72))
    line("GND", 0.3, (136.81, 11.72), (136.81, 10.72))
    line("GND", 0.3, (108.91, 11.0), (108.91, 11.95))
    # C85 and C88 to their bridges' own supply pin.
    for dx in (0.0, 37.0):
        line("VBAT", 0.6, (22.5, 27.12), (24.12, 27.12), (24.9, 27.9), dx=dx)
    # C8, C85 and C88 stand in VBAT's pours: their GND vias, drawn through the pours clear of the current's way.
    line("GND", 0.3, (119.825, 30.85), (120.7, 31.2))
    for x in (25.0, 62.0):
        line("GND", 0.3, (x, 26.345), (x, 25.3))
    line("GND", 0.3, (133.78, 125.62), (132.88, 125.62))
    line("GND", 0.3, (119.11, 125.55), (119.11, 124.72))
    # C4's +5V pin, inside the edge of VBAT's pour at U1, to C7's.
    line("+5V", 0.5, (119.825, 33.05), (119.825, 35.0))
    # VBAT to the four gate pull-ups R62, R64, R73 and R75, under the phases' rows.
    line("VBAT", 0.5, (81.4, 27.5), (81.4, 47.9), (75.3, 47.9), layer=B)
    line("VBAT", 0.5, (75.3, 47.9), (51.04, 47.9))
    for x in (75.04, 67.04, 59.04, 51.04):
        line("VBAT", 0.5, (x, 47.9), (x, 46.85))
    # Y1 (Sec.7 rule 9), all on F.Cu over unbroken GND, no via. OSC_OUT reaches R25 under U10's body, between
    # its pins 11 and 12.
    line("OSC_IN", 0.2, (116.2, 62.4), (117.2, 62.4), (118.0, 63.2), (122.71, 63.2), (123.5, 62.41))
    line("OSC_IN", 0.2, (118.98, 63.2), (118.98, 60.88), (118.3, 60.2))
    line("OSC_OUT", 0.2, (115.5, 63.67), (113.9, 63.67), (113.9, 61.77), (117.0, 61.77), (117.8, 61.6))
    line("OSC_OUT", 0.2, (115.5, 63.67), (116.73, 63.67), (117.0, 63.94), (117.0, 67.1))
    line("XTAL_MID", 0.2, (117.3, 68.82), (118.0, 68.12), (118.0, 65.17), (118.3, 64.9), (118.9, 64.3),
         (123.9, 64.3), (125.3, 62.9), (125.3, 59.32), (123.5, 57.52))
    line("CHASSIS", 2.0, (170.0, 128.0), (170.0, 133.0))
    line("CHASSIS", 1.1, (172.4, 126.5), (170.8, 126.5), (170.0, 127.9))
    return out


def zones(outline: list[tuple[float, float]]) -> list[tuple]:
    out = [("GND plane", "GND", (F, I1, I2, B), 0, False, outline)]
    for tag, dx, inp, node in (("A", 0.0, "PACK_A_IN", "PACK_A"), ("B", 32.0, "PACK_B_IN", "PACK_B")):
        out += [(f"pack {tag} input", inp, (F, B), 5, True, _shift(PACK_IN, dx)),
                (f"pack {tag} node", node, (F,), 5, True, _shift(PACK, dx)),
                # above the input pour, which goes round it on F.Cu and under it on B.Cu: at 4 it was cut in two
                (f"pack {tag} surge return", "GND", (F,), 6, True, _shift(SURGE_GND, dx))]
    out += [("VCELL at pack A's switch", "VCELL", (F,), 5, True, VCELL_A),
            ("VCELL at pack B's switch and Q1", "VCELL", (F,), 5, True, VCELL_B),
            ("VCELL between the packs", "VCELL", (B,), 5, True, VCELL_STRIP),
            ("VBAT at Q1", "VBAT", (F,), 5, True, VBAT_Q1),
            ("VBAT trunk to the motor corner", "VBAT", (B,), 4, True, VBAT_TRUNK),
            ("VBAT at U1", "VBAT", (F,), 5, True, VBAT_U1),
            ("VBAT at U2", "VBAT", (F,), 5, True, VBAT_U2),
            ("VBAT at C84", "VBAT", (F,), 5, True, VBAT_BULK),
            ("VBAT at C87", "VBAT", (F,), 5, True, _shift(VBAT_BULK, 37.5))]
    out += [(f"{u} tab to GND", "GND", (F,), 4, True, _rect(*r)) for u, r in LDO_TABS.items()]
    out += [(f"{c} to GND", "GND", (F,), 4, True, _rect(*r)) for c, r in BULK_GND.items()]
    for tag, dx in (("A", 0.0), ("B", 37.0)):
        d2 = dx + (0.49 if dx else 0.0)                       # R80 stands 37.49 from R69
        out += [(f"phase {tag} return", f"PHASE_{tag}_RTN", (F,), 5, True, _shift(RTN, dx)),
                (f"phase {tag} sense", f"PHASE_{tag}_SENSE", (F,), 5, True, _shift(SENSE, dx)),
                (f"phase {tag} sense resistor to GND", "GND", (F,), 4, True, _shift(SENSE_GND, d2))]
    return out


# ---------------------------------------------------------------------------------------------
# The record.
# ---------------------------------------------------------------------------------------------
def routing_key(pads: list[tuple[str, str, str]], places: dict) -> str:
    """Over every (part, pad, net) and every part's place: what the copper was routed for."""
    body = json.dumps([sorted(map(list, pads)), {r: [round(float(v), 3) if not isinstance(v, str) else v for v in p]
                                                 for r, p in sorted(places.items())}], sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def read_routing(path: Path | None = None) -> dict:
    path = path or ROUTING
    return json.loads(path.read_text()) if path.exists() else {"key": None, "tracks": [], "vias": []}


def read_fills(path: Path | None = None) -> dict:
    path = path or FILLS
    return json.loads(path.read_text()) if path.exists() else {}


def write_routing(key: str, tracks: list, vias: list, how: str, path: Path | None = None) -> None:
    """One track or via a line, sorted: a diff shows what moved."""
    path = path or ROUTING
    def lines(items):
        return ",\n".join("  " + json.dumps(i) for i in sorted(items, key=json.dumps))
    path.write_text('{\n "about": ' + json.dumps(
        "The board's routed copper, replayed by gen_juicer_pcb.py (juicer_routing.py). tracks: [net, layer, "
        "width, x0, y0, x1, y1]; vias: [net, x, y, diameter, drill]. Written by " + how
        + "; do not edit by hand.") + f',\n "key": "{key}",\n "tracks": [\n{lines(tracks)}\n ],\n "vias": [\n'
        + lines(vias) + "\n ]\n}\n")


def write_fills(fills: dict, path: Path | None = None) -> None:
    path = path or FILLS
    body = ",\n".join(f" {json.dumps(k)}: {{\n" + ",\n".join(
        f"  {json.dumps(lay)}: [\n" + ",\n".join("   " + json.dumps(p, separators=(",", ":")) for p in polys) + "\n  ]"
        for lay, polys in sorted(v.items())) + "\n }" for k, v in sorted(fills.items()))
    path.write_text("{\n" + body + "\n}\n")
