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


def find_max_refs(sch_text: str) -> dict[str, int]:
    """kicad_sch.find_max_refs(), less the late block: {reference prefix: highest number at or
    below LATE_REF_BASE already used by a placed instance}. The same regex as the vendored
    function, so a library entry's bare-prefix default Reference is excluded the same way."""
    maxes: dict[str, int] = {}
    for prefix, num in _INSTANCE_REFERENCE_RE.findall(sch_text):
        n = int(num)
        if maxes.get(prefix, 0) < n <= LATE_REF_BASE:
            maxes[prefix] = n
    return maxes
