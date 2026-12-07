"""Repository-wide pytest hooks.

WLJ_REQUIRE_TOOLCHAINS=1 (final whole-branch review, I-1; ruling F-R36): a test marked
`toolchain(missing=..., reason=...)` (tests/toolchains.py's `needs`) skips when its compiler is
missing, unless this variable is set, when it fails. firmware/tools/flash.py sets it when it runs
tests/test_firmware_build.py against the image it is about to flash, so a missing toolchain can
never let that gate pass on skips.
"""
from __future__ import annotations

import pytest

from tests import toolchains


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "toolchain(missing, reason): needs a compiler; skips without it, and fails "
                   "instead under WLJ_REQUIRE_TOOLCHAINS=1 (tests/toolchains.py)")
    config.addinivalue_line(
        "markers", "release_image: states a property of the release image only (WLJ_DEBUG=0); "
                   "flash.py deselects it when it tests a bench image (tests/test_firmware_build.py)")


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """Before any fixture runs, so a fixture that builds with the missing compiler never hides
    the reason behind its own error."""
    for mark in item.iter_markers("toolchain"):
        toolchains.skip_without(mark.kwargs["missing"], mark.kwargs["reason"])


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A missing toolchain under WLJ_REQUIRE_TOOLCHAINS=1 is raised in setup, where pytest would
    count it as an error; it is reported as the test's failure, which is what it is."""
    outcome = yield
    report = outcome.get_result()
    if (call.when == "setup" and call.excinfo is not None
            and call.excinfo.errisinstance(toolchains.MissingToolchain)):
        report.when = "call"
