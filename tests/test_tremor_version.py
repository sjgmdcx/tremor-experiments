"""TREMOR_REF swaps the pinned Tremor for one run, and the run says which one it used."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools import tremor_version

ROOT = Path(__file__).parents[1]
PYPROJECT = """
[tool.uv.sources]
tremor = { git = "https://example.org/fork/tremor", rev = "abc123" }
"""


def test_without_a_ref_the_command_runs_on_the_pin() -> None:
    assert tremor_version.command(PYPROJECT, None, ["pytest"]) == ["uv", "run", "pytest"]
    assert tremor_version.command(PYPROJECT, "", ["pytest"]) == ["uv", "run", "pytest"]


@pytest.mark.parametrize("ref", ["main", "v1.2.0", "claude/some-branch", "e7ed0eb"])
def test_a_ref_is_taken_from_the_repository_pyproject_names(ref: str) -> None:
    assert tremor_version.command(PYPROJECT, ref, ["tremor", "--version"]) == [
        *("uv", "run", "--refresh-package", "tremor"),
        *("--with", f"tremor @ git+https://example.org/fork/tremor@{ref}"),
        *("tremor", "--version"),
    ]


@pytest.mark.parametrize("ref", ["-x", "a b", "main; rm -rf /", "$(id)", "a#b", "a@b"])
def test_something_that_is_not_a_ref_is_refused(ref: str) -> None:
    with pytest.raises(SystemExit, match="not a commit, tag or branch"):
        tremor_version.command(PYPROJECT, ref, ["pytest"])


def test_the_line_names_the_commit_and_says_whether_it_is_the_pin() -> None:
    pinned = tremor_version.Build(commit="abc123", requested="abc123")
    assert tremor_version.describe(pinned, None) == "Tremor commit abc123 (pinned)"
    other = tremor_version.Build(commit="def456", requested="main")
    assert tremor_version.describe(other, "main") == (
        "Tremor commit def456 (TREMOR_REF=main, not the pin)"
    )


def test_an_override_that_did_not_take_effect_is_an_error() -> None:
    pinned = tremor_version.Build(commit="abc123", requested="abc123")
    with pytest.raises(ValueError, match="TREMOR_REF=main"):
        tremor_version.describe(pinned, "main")


def test_the_installed_build_can_be_read() -> None:
    assert len(tremor_version.installed().commit) == 40


def test_the_line_is_left_beside_the_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TREMOR_REF", raising=False)
    tremor_version.record(tmp_path / "reports")
    text = (tmp_path / "reports" / "tremor-version.txt").read_text(encoding="utf-8")
    assert text == f"Tremor commit {tremor_version.installed().commit} (pinned)\n"
