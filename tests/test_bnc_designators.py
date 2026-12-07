"""The BNC loops' published designators hold on the committed sheets (Step 9h; ruling R-L66).

hardware/gen/bnc_designators.py maps each BNC-loop role to the designator other
repositories cite. Each part is found here by WHAT IT IS -- its symbol and the nets its pins
sit on -- never by its designator, so a regeneration that renumbers it (the D2/D3 -> D4/D5
shift Step 9g caused) fails here by role, with the old and new designator side by side.
The generators run the same map before they write (check_generated()); this test reads what
they wrote.
"""
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_netlist import GEN, SHEETS, build_graph  # noqa: E402

if str(GEN) not in sys.path:
    sys.path.insert(0, str(GEN))

from bnc_designators import BNC_DESIGNATORS, check_generated  # noqa: E402


@pytest.fixture(scope="module")
def graph():
    return build_graph()


@pytest.fixture(scope="module")
def sheet_of():
    """ref -> the sheet file stem it is placed on."""
    out = {}
    for path in sorted(SHEETS.glob("*.kicad_sch")):
        for ref in re.findall(r'\(property "Reference" "([^"]+)"', path.read_text()):
            out.setdefault(ref, path.stem)
    return out


def _parts_matching(g, lib, nets):
    return sorted(r for r, l in g.lib_id.items()
                  if l == lib and {g.pin_net[(r, p)] for p in g.comp_pins[r]} == nets)


@pytest.mark.parametrize("role", sorted(BNC_DESIGNATORS))
def test_each_bnc_loop_part_carries_its_published_designator(graph, sheet_of, role):
    ref, sheet, lib, nets = BNC_DESIGNATORS[role]
    found = _parts_matching(graph, lib, nets)
    assert len(found) == 1, f"{role}: expected one {lib} on {sorted(nets)}, found {found}"
    assert found[0] == ref, (
        f"{role} moved: published {ref}, the sheet has {found[0]} -- regeneration renumbered "
        f"it. If that is meant, edit hardware/gen/bnc_designators.py and tell wl-touchtrain "
        f"and wl-sync, which cite these designators.")
    assert sheet_of[ref] == sheet, (role, ref, sheet_of[ref])


def test_the_map_names_each_designator_once():
    refs = [r for r, *_ in BNC_DESIGNATORS.values()]
    assert len(refs) == len(set(refs)), refs


def test_the_generators_refuse_a_moved_part():
    """check_generated() is what the generators call before writing; a moved part raises."""
    good = {role: r for role, (r, s, *_) in BNC_DESIGNATORS.items() if s == "interface"}
    check_generated("interface", good)
    moved = dict(good, input_clamp_d="D2")
    with pytest.raises(AssertionError, match="input_clamp_d: D4 -> D2"):
        check_generated("interface", moved)
    check_generated("power", {"chassis_ref": ["R13", "C22"]})
    with pytest.raises(AssertionError, match="chassis_bond_r"):
        check_generated("power", {"chassis_ref": ["R14", "C22"]})


def test_the_isolation_checks_name_the_mapped_parts():
    """tests/test_isolation_boundary.py names the polarised boundary parts by designator;
    they must be the map's, so the two cannot disagree about which part is which."""
    from tests.test_isolation_boundary import ORIENTATION_LIBS
    want = {BNC_DESIGNATORS[r][0] for r in ("input_clamp_d", "output_clamp_d", "input_tvs",
                                             "output_tvs", "input_opto", "output_opto")}
    assert set(ORIENTATION_LIBS) == want
