import pathlib

VENDORED = ["kicad_sch.py", "kicad_pcb.py"]
UPSTREAM = pathlib.Path("../wl-sync/hardware/gen")

# The exact text prepended to each vendored file in hardware/gen/, verbatim -- one
# module-level constant, used to build the expected header for every vendored file
# below, so there is no second hand-typed copy of this text anywhere in this test
# that could quietly drift from the first. `{name}` is the only thing that varies
# file to file: the diff command's own two paths on the last line.
PROVENANCE_HEADER = (
    "# Vendored from wl-sync @ 2a2df15 (hardware/gen/). Do not edit locally without\n"
    "# back-porting: fixes found here belong upstream, and drift between the two copies\n"
    "# is the failure mode this note exists to make visible.\n"
    "#   diff hardware/gen/{name} ../wl-sync/hardware/gen/{name}\n"
)


def test_vendored_generators_match_upstream_except_the_provenance_header():
    """Drift between the two copies is the failure this test exists to make visible.

    Skips rather than passes when the sibling checkout is absent -- a test that
    silently passes because it measured nothing is the default failure mode this
    project's lessons document opens with.

    Byte-identity after stripping a known-exact header, not a diff. The previous
    version of this test parsed `diff` output and allowed any added line starting
    with "#" through unchecked (`line.startswith("> #")`), which let an added
    comment of ANY kind -- a stray note, a TODO, a commented-out block of the real
    code -- pass silently, undetected. There is no per-line predicate here to get
    wrong: the vendored file must start with exactly PROVENANCE_HEADER, and every
    byte after that prefix must equal upstream, byte for byte. Anything added
    anywhere -- comment or code, top or bottom -- fails; so does altering the
    header itself, since that changes whether the file "starts with" it at all.
    """
    if not UPSTREAM.is_dir():
        import pytest
        pytest.skip(f"no wl-sync checkout at {UPSTREAM}; cannot compare")
    for name in VENDORED:
        ours = pathlib.Path("hardware/gen") / name
        theirs = UPSTREAM / name
        ours_bytes = ours.read_bytes()
        theirs_bytes = theirs.read_bytes()
        header = PROVENANCE_HEADER.format(name=name).encode()
        assert ours_bytes.startswith(header), (
            f"{name} does not start with the expected provenance header"
        )
        remainder = ours_bytes[len(header):]
        assert remainder == theirs_bytes, (
            f"{name} has diverged from upstream beyond its provenance header "
            f"({len(remainder)} bytes here vs {len(theirs_bytes)} bytes upstream)"
        )
