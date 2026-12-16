"""This project's own find_max_refs(): the vendored one, with a block of late references kept
out of a sheet's highest number.

Step 9n added parts to sheets whose references were already fixed by the parts placed after
them. Numbered in the ordinary way, each one would have moved every later reference on that
sheet and on the sheets seeded from it. They take numbers from a block of their own instead,
above LATE_REF_BASE, placed by name; this function does not read that block as a sheet's
highest number, so adding a late part moves no other reference.

Local to this project, like juicer_footprint_lock.py: the vendored kicad_sch.py is not edited
(tests/test_vendored.py holds it to wl-sync's copy). Step 9n first wrote this into the vendored
file, and R-L92 moved it here.
"""
from __future__ import annotations

from kicad_sch import _INSTANCE_REFERENCE_RE

# References above this are a late part's own (Step 9n: U201, C201, R204, R208; fix round 1: U202,
# C202-C205, D201-D202, J201-J202, R209-R211; Part 1b, GL: U203, C206, C207, R212): placed by
# name, and not read here as a sheet's highest number, so adding one moves no other reference.
LATE_REF_BASE = 200


# STEP 9o PART A: references RETIRED with the BNC loops and the status link's isolator. Each
# generator still mints these in the order it always did (Sch.next_ref() with no part placed), so
# no reference after them on its own sheet moves; and a sheet seeded from another reads them here
# as used, so no reference on a LATER sheet moves either. Without this, removing J5, D5, U9 and
# R23 -- the interface sheet's highest J, D, U and R -- would renumber the sequencer, drive and
# sensors sheets. Never reuse one: other repositories cite J4, J5, U6, U9 and J12 by these names.
RETIRED_REFS = {
    "interface": ("J4", "FB1", "R17", "D4", "TVS1", "R18", "U6", "NT1",
                  "R22", "U9", "D5", "TVS2", "R23", "FB2", "J5", "NT2"),
    "sensors": ("U57", "C101", "C102", "J12", "R113", "D10", "D11"),
}


def find_max_refs(sch_text: str, retired: tuple[str, ...] = ()) -> dict[str, int]:
    """kicad_sch.find_max_refs(), less the late block: {reference prefix: highest number at or
    below LATE_REF_BASE already used by a placed instance}. The same regex as the vendored
    function, so a library entry's bare-prefix default Reference is excluded the same way.
    `retired` (Step 9o): that sheet's RETIRED_REFS, counted as used although nothing carries
    them any more."""
    maxes: dict[str, int] = {}
    found = list(_INSTANCE_REFERENCE_RE.findall(sch_text))
    found += [_split_ref(r) for r in retired]
    for prefix, num in found:
        n = int(num)
        if maxes.get(prefix, 0) < n <= LATE_REF_BASE:
            maxes[prefix] = n
    return maxes


def _split_ref(ref: str) -> tuple[str, str]:
    i = len(ref.rstrip("0123456789"))
    return ref[:i], ref[i:]


def burn_retired(sch, sheet: str, prefixes: tuple[str, ...]) -> list[str]:
    """Mint the next reference for each prefix without placing a part, and check it is the
    retired one expected next (Step 9o). Returns the references burnt."""
    got = [sch.next_ref(p) for p in prefixes]
    assert all(r in RETIRED_REFS[sheet] for r in got), (
        f"{sheet}: burnt {got}, not all in RETIRED_REFS -- a reference has moved")
    return got
