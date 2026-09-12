import subprocess, pathlib

VENDORED = ["kicad_sch.py", "kicad_pcb.py"]
UPSTREAM = pathlib.Path("../wl-sync/hardware/gen")


def test_vendored_generators_match_upstream_except_the_provenance_header():
    """Drift between the two copies is the failure this test exists to make visible.

    Skips rather than passes when the sibling checkout is absent -- a test that
    silently passes because it measured nothing is the default failure mode this
    project's lessons document opens with.
    """
    if not UPSTREAM.is_dir():
        import pytest
        pytest.skip(f"no wl-sync checkout at {UPSTREAM}; cannot compare")
    for name in VENDORED:
        ours = pathlib.Path("hardware/gen") / name
        theirs = UPSTREAM / name
        diff = subprocess.run(
            ["diff", str(theirs), str(ours)], capture_output=True, text=True
        ).stdout
        added = [l for l in diff.splitlines() if l.startswith("> ")]
        assert all("Vendored from wl-sync" in l or l.startswith("> #") for l in added), (
            f"{name} has diverged from upstream beyond its provenance header:\n{diff}"
        )
