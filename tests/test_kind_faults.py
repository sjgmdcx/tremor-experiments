"""The experiments under faults/<GROUP>/, each run through the CLI on kind.

Opt-in: FAULTS=<group> on the cluster `make kind-faults GROUP=<group>` sets up from the
pinned Tremor's own example apps. Each file runs exactly as committed and must hold.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from tremor import cli

ROOT = Path(__file__).parents[1]
GROUP = os.environ.get("FAULTS", "")
CONTEXT = os.environ.get("CONTEXT", "kind-tremor")
FILES = sorted((ROOT / "faults" / GROUP).glob("*.yaml")) if GROUP else []

pytestmark = [
    pytest.mark.kind,
    pytest.mark.skipif(not GROUP, reason="set FAULTS to a folder under faults/"),
]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_it_holds(path: Path, tmp_path: Path) -> None:
    code = cli.main(
        ["run", str(path), "--context", CONTEXT, "--yes", "--report-dir", str(tmp_path)]
    )
    assert code == 0, f"the run exited {code}"
