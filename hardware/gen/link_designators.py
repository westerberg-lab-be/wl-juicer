"""The external links' designator map: role -> reference designator (Step 9h, ruling R-L66;
rewritten for fiber in Step 9o Part A, the owner's decisions of 2026-12-14).

WHY THIS FILE EXISTS. The generators assign reference designators in placement order, and
every sheet is seeded past the sheets generated before it, so a part added on an earlier sheet
renumbers every later one. That bit the BNC loops once (Step 9g moved D2/D3 to D4/D5). The
parts at the box's external links are the ones other repositories cite by designator --
wl-sync's and wl-touchtrain's notes, and now docs/fiber-interface-draft.md -- so their
designators are a published fact, and a silent renumbering is a silent change to it.

Until Step 9o this file was hardware/gen/bnc_designators.py and mapped the two BNC loops (J4,
FB1, R17, D4, TVS1, R18, U6, NT1; R22, U9, D5, TVS2, R23, FB2, J5, NT2). Those parts are retired;
their references are burnt, never reused (juicer_refs.RETIRED_REFS), so a peer document that
still names J4 or U9 cannot be read as naming something else. R19 keeps its role and
reference with a new value. The status link, until Step 9o U57 (ISO7710) and J12 (M8) on the
sensors sheet, joins the map.

ONE MAP, READ BY TWO PARTIES:
  * the generators: gen_juicer_interface.main(), gen_juicer_sensors.main() and
    gen_juicer_power.main() call check_generated() before writing a sheet, so a regeneration
    that moves any of these parts fails before the file changes;
  * the tests: tests/test_link_designators.py finds each role on the committed sheets by what
    it is (symbol and the nets its pins sit on), never by its designator, and fails if the part
    it finds carries a different one.

Each entry: role -> (reference, sheet, lib_id, the connected nets its pins sit on). A pin left
no_connect is not a net here.
"""

LINK_DESIGNATORS = {
    # The reward: light on U204 -> REWARD_IN_RAW (R19 to +5V) -> R218/C214 (the lit-width filter,
    # fix round 1) -> REWARD_IN_FILT -> U205 unit 1 -> REWARD_IN.
    "reward_rx_u":       ("U204", "interface", "wl-juicer:HFBR-2412TZ", {"+5V", "GND", "REWARD_IN_RAW"}),
    "input_pullup_r":    ("R19",  "interface", "Device:R", {"+5V", "REWARD_IN_RAW"}),
    "reward_filter_r":   ("R218", "interface", "Device:R", {"REWARD_IN_RAW", "REWARD_IN_FILT"}),
    "reward_filter_c":   ("C214", "interface", "Device:C", {"REWARD_IN_FILT", "GND"}),
    "link_schmitt_u":    ("U205", "interface", "74xx:74HC14",
                          {"+5V", "GND", "REWARD_IN_FILT", "REWARD_IN", "WITNESS_OUT", "WIT_TX_ON"}),
    # The witness: WITNESS_OUT -> U205 unit 2 -> Q201 -> U206's LED, R213 from +5V.
    "witness_tx_u":      ("U206", "interface", "wl-juicer:HFBR-1414TZ", {"WIT_LED_A", "WIT_LED_K"}),
    "witness_tx_r":      ("R213", "interface", "Device:R", {"+5V", "WIT_LED_A"}),
    "witness_tx_q":      ("Q201", "interface", "Transistor_FET:Q_NMOS_GSD", {"WIT_TX_ON", "GND", "WIT_LED_K"}),
    "witness_tx_gate_r": ("R214", "interface", "Device:R", {"WIT_TX_ON", "GND"}),
    # The status: STATUS_TX_MCU (PA2; R217 to +3V3) -> U55 unit 6 -> Q202 -> U207's LED, R215.
    "status_tx_u":       ("U207", "sensors", "wl-juicer:HFBR-1414TZ", {"STAT_LED_A", "STAT_LED_K"}),
    "status_tx_r":       ("R215", "sensors", "Device:R", {"+5V", "STAT_LED_A"}),
    "status_tx_q":       ("Q202", "sensors", "Transistor_FET:Q_NMOS_GSD", {"STAT_TX_ON", "GND", "STAT_LED_K"}),
    "status_tx_gate_r":  ("R216", "sensors", "Device:R", {"STAT_TX_ON", "GND"}),
    "status_tx_pullup_r": ("R217", "sensors", "Device:R", {"+3V3", "STATUS_TX_MCU"}),
    # The internal 0 V's one bond to CHASSIS (spec Sec.7.2, kept in Step 9o), on the power sheet.
    "chassis_bond_r":    ("R13",  "power", "Device:R", {"GND", "CHASSIS"}),
    "chassis_bond_c":    ("C22",  "power", "Device:C", {"GND", "CHASSIS"}),
}

# The references Step 9o retired, by their old roles, for anything that still has to say what a
# peer's old citation meant. Never placed again (juicer_refs.RETIRED_REFS holds the numbers).
RETIRED_DESIGNATORS = {
    "input_bnc": "J4", "input_ferrite": "FB1", "input_series_r": "R17", "input_clamp_d": "D4",
    "input_tvs": "TVS1", "input_led_r": "R18", "input_opto": "U6", "input_shell_tie": "NT1",
    "output_led_r": "R22", "output_opto": "U9", "output_clamp_d": "D5", "output_tvs": "TVS2",
    "output_series_r": "R23", "output_ferrite": "FB2", "output_bnc": "J5", "output_shell_tie": "NT2",
    "status_iso_u": "U57", "status_conn_j": "J12", "status_series_r": "R113",
    "status_schottky": "D10", "status_esd": "D11",
}


def ref(role):
    """The designator the map publishes for `role`."""
    return LINK_DESIGNATORS[role][0]


def generated_roles(sheet, refs):
    """role -> the designator the generator just assigned, for this sheet's roles.
    `refs` is the generator's own build() dict; the power sheet keeps its bond as the
    pair refs["chassis_ref"] = [R, C]."""
    if sheet == "power":
        r, c = refs["chassis_ref"]
        return {"chassis_bond_r": r, "chassis_bond_c": c}
    return {role: refs.get(role) for role, (_, s, _, _) in LINK_DESIGNATORS.items() if s == sheet}


def check_generated(sheet, refs):
    """Raise before a generator writes `sheet` if any link part has moved."""
    got = generated_roles(sheet, refs)
    want = {role: r for role, (r, s, _, _) in LINK_DESIGNATORS.items() if s == sheet}
    moved = {role: (want[role], got.get(role)) for role in want if got.get(role) != want[role]}
    assert not moved, (
        "link designators moved on regeneration (role: published -> generated): "
        + ", ".join(f"{k}: {a} -> {b}" for k, (a, b) in sorted(moved.items()))
        + ". hardware/gen/link_designators.py is the published map: if the move is meant, "
        "edit it there and say so in docs/fiber-interface-draft.md, which the peers read."
    )
