"""The external links' published designators hold on the committed sheets (Step 9h, ruling R-L66;
rewritten for fiber in Step 9o Part A).

hardware/gen/link_designators.py maps each role at the box's three fiber links (and the GND-
CHASSIS bond) to the designator other repositories cite. Each part is found here by WHAT IT IS --
its symbol and the connected nets its pins sit on -- never by its designator, so a regeneration
that renumbers it fails here by role, with the old and new designator side by side. The
generators run the same map before they write (check_generated()); this test reads what they
wrote.

WHAT BECAME OF EACH CHECK THIS FILE HAD WHEN IT WAS tests/test_bnc_designators.py:
  * each BNC-loop part carries its published designator -> each fiber-link part does (below);
  * the map names each designator once -> kept, and the retired map too, and the two disjoint;
  * the generators refuse a moved part (the negative control) -> kept, on a fiber role;
  * the isolation checks name the mapped parts -> kept: tests/test_isolation_boundary.py's
    ORIENTATION names the fiber parts, and they must be this map's.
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

from juicer_refs import RETIRED_REFS  # noqa: E402
from link_designators import LINK_DESIGNATORS, RETIRED_DESIGNATORS, check_generated  # noqa: E402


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
    """Parts of symbol `lib` whose connected pins sit on exactly `nets`. A pin KiCad leaves
    unconnected is not in the sheet graph, so the spare 74HC14 units' outputs never count."""
    return sorted(r for r, l in g.lib_id.items()
                  if l == lib and {g.pin_net[(r, p)] for p in g.comp_pins[r]} == nets)


@pytest.mark.parametrize("role", sorted(LINK_DESIGNATORS))
def test_each_link_part_carries_its_published_designator(graph, sheet_of, role):
    ref, sheet, lib, nets = LINK_DESIGNATORS[role]
    found = _parts_matching(graph, lib, nets)
    assert len(found) == 1, f"{role}: expected one {lib} on {sorted(nets)}, found {found}"
    assert found[0] == ref, (
        f"{role} moved: published {ref}, the sheet has {found[0]} -- regeneration renumbered "
        f"it. If that is meant, edit hardware/gen/link_designators.py and say so in "
        f"docs/fiber-interface-draft.md, which the peers read.")
    assert sheet_of[ref] == sheet, (role, ref, sheet_of[ref])


def test_the_map_names_each_designator_once():
    refs = [r for r, *_ in LINK_DESIGNATORS.values()]
    assert len(refs) == len(set(refs)), refs
    old = list(RETIRED_DESIGNATORS.values())
    assert len(old) == len(set(old)), old
    assert not set(refs) & set(old), sorted(set(refs) & set(old))


def test_the_retired_designators_are_burnt_and_on_no_sheet(sheet_of):
    """A retired reference is never placed again (juicer_refs.RETIRED_REFS): a peer note that
    still cites J4 or U9 cannot be read as naming a different part."""
    burnt = set(RETIRED_REFS["interface"]) | set(RETIRED_REFS["sensors"])
    # R19 kept its role and number (the reward receiver's pull-up), so it is in neither list
    assert set(RETIRED_DESIGNATORS.values()) <= burnt, sorted(set(RETIRED_DESIGNATORS.values()) - burnt)
    assert not burnt & set(sheet_of), sorted(burnt & set(sheet_of))


def test_the_generators_refuse_a_moved_part():
    """NEGATIVE CONTROL. check_generated() is what the generators call before writing; a
    moved part raises."""
    good = {role: r for role, (r, s, *_) in LINK_DESIGNATORS.items() if s == "interface"}
    check_generated("interface", good)
    moved = dict(good, witness_tx_q="Q2")
    with pytest.raises(AssertionError, match="witness_tx_q: Q201 -> Q2"):
        check_generated("interface", moved)
    sens = {role: r for role, (r, s, *_) in LINK_DESIGNATORS.items() if s == "sensors"}
    check_generated("sensors", sens)
    with pytest.raises(AssertionError, match="status_tx_u: U207 -> U57"):
        check_generated("sensors", dict(sens, status_tx_u="U57"))
    check_generated("power", {"chassis_ref": ["R13", "C22"]})
    with pytest.raises(AssertionError, match="chassis_bond_r"):
        check_generated("power", {"chassis_ref": ["R14", "C22"]})


def test_the_isolation_checks_name_the_mapped_parts():
    """tests/test_isolation_boundary.py pins the fiber parts' orientation by designator; they
    must be the map's, so the two cannot disagree about which part is which."""
    from tests.test_isolation_boundary import ORIENTATION_LIBS
    want = {LINK_DESIGNATORS[r][0] for r in ("reward_rx_u", "witness_tx_u", "witness_tx_q",
                                              "status_tx_u", "status_tx_q")}
    assert set(ORIENTATION_LIBS) == want
