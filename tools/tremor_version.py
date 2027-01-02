"""Run a command against the pinned Tremor, or the one TREMOR_REF names.

    python -m tools.tremor_version pytest -m kind
    TREMOR_REF=main python -m tools.tremor_version tremor run FILE --context CONTEXT

TREMOR_REF is a commit, tag or branch of the repository pyproject.toml names. It lasts for
this one run: uv layers that Tremor over the locked environment, and neither pyproject.toml
nor uv.lock changes. Either way the commit that ran is printed first.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore[import-not-found, unused-ignore]

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"
VARIABLE = "TREMOR_REF"
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")


@dataclass(frozen=True)
class Build:
    """The Tremor that is installed: its commit, and what was asked for to get it."""

    commit: str
    requested: str


def installed() -> Build:
    text = metadata.distribution("tremor").read_text("direct_url.json")
    if not text:
        raise ValueError("Tremor was not installed from Git, so its commit is unknown")
    vcs = json.loads(text)["vcs_info"]
    return Build(commit=vcs["commit_id"], requested=vcs.get("requested_revision", ""))


def describe(build: Build, ref: str | None) -> str:
    """One line naming the commit. Raises if TREMOR_REF is set and something else ran."""
    if not ref:
        return f"Tremor commit {build.commit} (pinned)"
    if build.requested != ref:
        raise ValueError(
            f"{VARIABLE}={ref}, but Tremor commit {build.commit} is what is installed here. "
            "Run through: python -m tools.tremor_version <command>"
        )
    return f"Tremor commit {build.commit} ({VARIABLE}={ref}, not the pin)"


def record(folder: Path) -> None:
    """Leave the line beside the reports: Tremor's own only give its release number."""
    folder.mkdir(parents=True, exist_ok=True)
    line = describe(installed(), os.environ.get(VARIABLE))
    (folder / "tremor-version.txt").write_text(f"{line}\n", encoding="utf-8")


def command(pyproject: str, ref: str | None, argv: Sequence[str]) -> list[str]:
    """``uv run``, with the Tremor at ``ref`` layered on top when there is one."""
    if not ref:
        return ["uv", "run", *argv]
    if not _REF.fullmatch(ref):
        raise SystemExit(f"{VARIABLE}={ref!r} is not a commit, tag or branch name")
    url = tomllib.loads(pyproject)["tool"]["uv"]["sources"]["tremor"]["git"]
    # Refreshed, so a branch means its head now and not what uv fetched last time.
    refresh = ["--refresh-package", "tremor"]
    return ["uv", "run", *refresh, "--with", f"tremor @ git+{url}@{ref}", *argv]


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    ref = os.environ.get(VARIABLE)
    if args == ["--show"]:
        print(describe(installed(), ref), file=sys.stderr, flush=True)
        return 0
    if not args:
        raise SystemExit("usage: python -m tools.tremor_version <command> [args...]")
    pyproject = PYPROJECT.read_text(encoding="utf-8")
    # Asked from inside the same environment the command gets, so it names what will run.
    shown = command(pyproject, ref, ["python", "-m", "tools.tremor_version", "--show"])
    code = subprocess.run(shown, check=False).returncode  # noqa: S603
    if code:
        return code
    return subprocess.run(command(pyproject, ref, args), check=False).returncode  # noqa: S603


if __name__ == "__main__":
    sys.exit(main())
