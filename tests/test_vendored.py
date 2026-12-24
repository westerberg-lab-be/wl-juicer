import pathlib
import subprocess

import pytest

VENDORED = ["kicad_sch.py", "kicad_pcb.py"]
REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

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


def _main_checkout() -> pathlib.Path:
    """The main checkout this repository's git directory belongs to: the parent of the git
    common directory, which is the same from the main checkout and from every worktree.

    Until R-L92 this test looked for "../wl-sync" relative to the working directory. From a
    worktree (.claude/worktrees/<name>) that names nothing, so the test skipped there, and a
    vendored-file edit made in a worktree went through six fix rounds of green suites."""
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--path-format=absolute",
             "--git-common-dir"],
            capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return REPO_ROOT        # not a git checkout (an sdist, say): the tree itself
    return pathlib.Path(out).parent


def _upstream() -> pathlib.Path | None:
    """wl-sync's hardware/gen beside the main checkout, or beside this tree; None only when
    neither exists, which is the one case the comparison may skip."""
    for root in (_main_checkout(), REPO_ROOT):
        cand = root.parent / "wl-sync" / "hardware" / "gen"
        if cand.is_dir():
            return cand
    return None


UPSTREAM = _upstream()
needs_upstream = pytest.mark.skipif(
    UPSTREAM is None, reason=f"no wl-sync checkout beside {_main_checkout()}; cannot compare")


def divergence(name: str, ours_bytes: bytes, theirs_bytes: bytes) -> str | None:
    """Why `ours_bytes` is not PROVENANCE_HEADER plus `theirs_bytes`, or None when it is.

    Byte-identity after stripping a known-exact header, not a diff. An earlier version
    of this test parsed `diff` output and allowed any added line starting with "#"
    through unchecked (`line.startswith("> #")`), which let an added comment of ANY
    kind -- a stray note, a TODO, a commented-out block of the real code -- pass
    silently. There is no per-line predicate here to get wrong: the vendored file must
    start with exactly PROVENANCE_HEADER, and every byte after that prefix must equal
    upstream, byte for byte. Anything added anywhere -- comment or code, top or bottom
    -- fails; so does altering the header itself, since that changes whether the file
    "starts with" it at all.
    """
    header = PROVENANCE_HEADER.format(name=name).encode()
    if not ours_bytes.startswith(header):
        return f"{name} does not start with the expected provenance header"
    remainder = ours_bytes[len(header):]
    if remainder != theirs_bytes:
        return (f"{name} has diverged from upstream beyond its provenance header "
                f"({len(remainder)} bytes here vs {len(theirs_bytes)} bytes upstream); "
                f"move a local change into wl-xreward's own code (juicer_refs.py, "
                f"gen_juicer_pcb.Board) or back-port it to wl-sync")
    return None


@needs_upstream
@pytest.mark.parametrize("name", VENDORED)
def test_vendored_generators_match_upstream_except_the_provenance_header(name):
    """Drift between the two copies is the failure this test exists to make visible.

    Skips only when no wl-sync checkout exists beside the main checkout -- a test that
    silently passes because it measured nothing is the default failure mode this
    project's lessons document opens with. Both paths are absolute (the repository
    root from this file, wl-sync from the git common directory), so the working
    directory and the worktree the suite runs in do not matter.
    """
    ours = (REPO_ROOT / "hardware" / "gen" / name).read_bytes()
    theirs = (UPSTREAM / name).read_bytes()
    why = divergence(name, ours, theirs)
    assert why is None, why


@needs_upstream
@pytest.mark.parametrize("name", VENDORED)
def test_a_one_byte_edit_to_a_vendored_copy_fails(name, tmp_path):
    """Negative control: the comparison above, given a copy with one byte changed after
    the header (and, separately, in the header), reports it. Without this a comparison
    that measured nothing would pass the same way the real one does."""
    original = (REPO_ROOT / "hardware" / "gen" / name).read_bytes()
    theirs = (UPSTREAM / name).read_bytes()
    assert divergence(name, original, theirs) is None
    header_len = len(PROVENANCE_HEADER.format(name=name).encode())
    for at in (header_len + len(theirs) // 2, header_len // 2):
        copy = tmp_path / f"{at}-{name}"
        edited = bytearray(original)
        edited[at] ^= 0x01
        copy.write_bytes(bytes(edited))
        assert divergence(name, copy.read_bytes(), theirs) is not None, (
            f"a one-byte edit at offset {at} of {name} went unnoticed")
