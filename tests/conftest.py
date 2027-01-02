"""Every test run opens by naming the Tremor commit it is testing with."""

from __future__ import annotations

import os

import pytest

from tools import tremor_version


def _line() -> str:
    return tremor_version.describe(
        tremor_version.installed(), os.environ.get(tremor_version.VARIABLE)
    )


# Checked here and not in the header hook: pytest -q never asks for the header.
def pytest_configure() -> None:
    try:
        _line()
    except ValueError as error:
        raise pytest.UsageError(str(error)) from error


def pytest_report_header() -> str:
    return _line()
