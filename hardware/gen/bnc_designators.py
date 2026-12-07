"""The BNC loops' designator map: role -> reference designator (Step 9h; ruling R-L66).

WHY THIS FILE EXISTS. The generators assign reference designators in placement order, and
every sheet is seeded past the sheets generated before it (kicad_sch.find_max_refs), so a
part added on an earlier sheet renumbers every later one. That has already bitten the BNC
loops: Step 9g's two surge Schottkys on the power sheet moved the input and witness clamps
from D2/D3 to D4/D5 (and R14/R15 to R17/R18). The plan kept naming the old pair until
review caught it (Step 9g review 1, I-1), and wl-touchtrain's counterpart note still cites
the designators from before the shift. The BNC loops are the parts other repositories cite by
designator (wl-touchtrain's counterpart note, wl-sync's interface note), so their
designators are a published fact, and a silent renumbering is a silent change to it.

ONE MAP, READ BY THREE PARTIES:
  * the generators: gen_juicer_interface.main() and gen_juicer_power.main() call
    check_generated() before writing a sheet, so a regeneration that moves any of these
    parts fails before the file changes;
  * the tests: tests/test_bnc_designators.py finds each role on the committed sheets by
    what it is (symbol and the two-or-more nets it sits on), never by its designator, and
    fails if the part it finds carries a different one;
  * the bench: hardware/spice/bnc_loops.py keys its SHEET by these designators.

A deliberate renumbering is a one-line edit here, and the test failure it replaces is the
reminder to tell the repositories that cite them (the cross-repo note the edit owes).

Each entry: role -> (reference, sheet, lib_id, the nets its pins sit on). The role names
are gen_juicer_interface's own `refs` keys; the power sheet's two are its "chassis_ref"
pair (R13, C22: the single GND-CHASSIS bond that bnc_loops.py models with them).
"""

BNC_DESIGNATORS = {
    # The reward input: J4's centre -> FB1 -> R17 -> {D4, TVS1} -> R18 -> U6's LED -> RWD_RTN.
    "input_bnc":        ("J4",   "interface", "Connector:Conn_Coaxial", {"RWD_IN_BNC", "CHASSIS"}),
    "input_ferrite":    ("FB1",  "interface", "Device:FerriteBead", {"RWD_IN_BNC", "RWD_IN_L"}),
    "input_series_r":   ("R17",  "interface", "Device:R", {"RWD_IN_L", "RWD_IN_PROT"}),
    "input_clamp_d":    ("D4",   "interface", "Diode:BAT54W", {"RWD_IN_PROT", "RWD_RTN"}),
    "input_tvs":        ("TVS1", "interface", "Device:D_Zener", {"RWD_IN_PROT", "RWD_RTN"}),
    "input_led_r":      ("R18",  "interface", "Device:R", {"RWD_IN_PROT", "RWD_LED_A"}),
    "input_opto":       ("U6",   "interface", "Isolator:TLP291",
                         {"RWD_LED_A", "RWD_RTN", "GND", "REWARD_IN_RAW"}),
    "input_pullup_r":   ("R19",  "interface", "Device:R", {"+5V", "REWARD_IN_RAW"}),
    "input_shell_tie":  ("NT1",  "interface", "Device:NetTie_2", {"RWD_RTN", "CHASSIS"}),
    # The witness: R22 -> U9's LED (internal); U9's transistor WITNESS_DRV -> WIT_RTN,
    # {D5, TVS2} beside it, R23 -> FB2 -> J5's centre.
    "output_led_r":     ("R22",  "interface", "Device:R", {"+5V", "WITNESS_LED_A"}),
    "output_opto":      ("U9",   "interface", "Isolator:TLP291",
                         {"WITNESS_LED_A", "WITNESS_OUT", "WIT_RTN", "WITNESS_DRV"}),
    "output_clamp_d":   ("D5",   "interface", "Diode:BAT54W", {"WITNESS_DRV", "WIT_RTN"}),
    "output_tvs":       ("TVS2", "interface", "Device:D_Zener", {"WITNESS_DRV", "WIT_RTN"}),
    "output_series_r":  ("R23",  "interface", "Device:R", {"WITNESS_DRV", "WITNESS_L"}),
    "output_ferrite":   ("FB2",  "interface", "Device:FerriteBead", {"WITNESS_L", "WITNESS_BNC"}),
    "output_bnc":       ("J5",   "interface", "Connector:Conn_Coaxial", {"WITNESS_BNC", "CHASSIS"}),
    "output_shell_tie": ("NT2",  "interface", "Device:NetTie_2", {"WIT_RTN", "CHASSIS"}),
    # The internal 0 V's one bond to CHASSIS (spec Sec.7.2), on the power sheet.
    "chassis_bond_r":   ("R13",  "power", "Device:R", {"GND", "CHASSIS"}),
    "chassis_bond_c":   ("C22",  "power", "Device:C", {"GND", "CHASSIS"}),
}


def ref(role):
    """The designator the map publishes for `role`."""
    return BNC_DESIGNATORS[role][0]


def generated_roles(sheet, refs):
    """role -> the designator the generator just assigned, for this sheet's roles.
    `refs` is the generator's own build() dict; the power sheet keeps its bond as the
    pair refs["chassis_ref"] = [R, C]."""
    if sheet == "power":
        r, c = refs["chassis_ref"]
        return {"chassis_bond_r": r, "chassis_bond_c": c}
    return {role: refs[role] for role, (_, s, _, _) in BNC_DESIGNATORS.items() if s == sheet}


def check_generated(sheet, refs):
    """Raise before a generator writes `sheet` if any BNC-loop part has moved."""
    got = generated_roles(sheet, refs)
    want = {role: r for role, (r, s, _, _) in BNC_DESIGNATORS.items() if s == sheet}
    moved = {role: (want[role], got.get(role)) for role in want if got.get(role) != want[role]}
    assert not moved, (
        "BNC-loop designators moved on regeneration (role: published -> generated): "
        + ", ".join(f"{k}: {a} -> {b}" for k, (a, b) in sorted(moved.items()))
        + ". hardware/gen/bnc_designators.py is the published map: if the move is meant, "
        "edit it there and tell the repositories that cite these designators "
        "(wl-touchtrain, wl-sync)."
    )
