# tests/toolchains.py
"""The compilers the firmware tests need, and what happens to a test when one is missing (final
whole-branch review, I-1; ruling F-R36).

By default a test that needs a missing compiler skips, so the suite still runs on a machine
without the Arm toolchain or a host `cc`. A skip reads green, though, and the tests behind these
gates are the only evidence for the ARM-safety timing, the image's layout and the C core's
agreement with the Python. So with WLJ_REQUIRE_TOOLCHAINS=1 in the environment every one of these
gates FAILS instead of skipping. firmware/tools/flash.py sets it when it runs the image's tests
before a flash, and so should CI, if any is added.

Use `needs(missing, reason)` as a test's marker in place of `pytest.mark.skipif`, and
`skip_without(missing, reason)` in place of an inline `pytest.skip`. The root conftest.py turns
the marker into a skip or a failure; the failure is reported as the test's own (`failed`), not as
a setup error.
"""
from __future__ import annotations

import os
import shutil

import pytest

REQUIRE_TOOLCHAINS = "WLJ_REQUIRE_TOOLCHAINS"

ARM_GCC = shutil.which("arm-none-eabi-gcc")
ARM_NM = shutil.which("arm-none-eabi-nm")
HOST_CC = shutil.which("cc")


class MissingToolchain(pytest.fail.Exception):
    """A compiler a test needs is missing, and WLJ_REQUIRE_TOOLCHAINS=1 makes that a failure."""


def required() -> bool:
    return os.environ.get(REQUIRE_TOOLCHAINS) == "1"


def needs(missing: bool, reason: str) -> pytest.MarkDecorator:
    """A test's marker: skip it when `missing`, or fail it under WLJ_REQUIRE_TOOLCHAINS=1."""
    return pytest.mark.toolchain(missing=bool(missing), reason=reason)


def skip_without(missing: bool, reason: str) -> None:
    """Inline, in a test or a fixture: skip when `missing`, or fail under
    WLJ_REQUIRE_TOOLCHAINS=1."""
    if not missing:
        return
    if required():
        raise MissingToolchain(f"{reason} ({REQUIRE_TOOLCHAINS}=1: a missing toolchain is a "
                               "failure, not a skip)", pytrace=False)
    pytest.skip(reason)
