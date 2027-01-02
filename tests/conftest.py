"""Every test run opens by naming the Tremor commit it is testing with."""

from __future__ import annotations

import os

import pytest

from tools import tremor_version


def pytest_report_header() -> str:
    try:
        return tremor_version.describe(
            tremor_version.installed(), os.environ.get(tremor_version.VARIABLE)
        )
    except ValueError as error:
        raise pytest.UsageError(str(error)) from error
