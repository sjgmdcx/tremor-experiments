"""Every experiment of one component, run against the real thing on kind.

Opt-in: COMPONENT and ENGINE say which, on a cluster set up by `make kind-up install`.
Only the fault window is shortened. Everything else runs as committed.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from tremor import cli
from tremor.schema import parse_experiment

from tools import catalogue

ROOT = Path(__file__).parents[1]
CATALOGUE = catalogue.load(ROOT / "catalogue.yaml")
COMPONENT = os.environ.get("COMPONENT")
ENGINE = os.environ.get("ENGINE", "kubernetes")
CONTEXT = os.environ.get("CONTEXT", "kind-tremor")

pytestmark = [
    pytest.mark.kind,
    pytest.mark.skipif(not COMPONENT, reason="COMPONENT not set"),
]

NAMESPACES = [c.namespace for c in CATALOGUE.components if c.name == COMPONENT]
EXPERIMENTS = sorted(
    p for p in catalogue.files(CATALOGUE) if p.parts[0] == ENGINE and p.parts[1] in NAMESPACES
)


def _get(namespace: str, *what: str) -> dict[str, Any]:
    command = ["kubectl", "--context", CONTEXT, "-n", namespace, "get", *what, "-o", "json"]
    out = subprocess.run(command, check=True, capture_output=True, text=True, timeout=60)
    found: dict[str, Any] = json.loads(out.stdout)
    return found


def _settled(namespace: str, kind: str, name: str, replicas: int) -> bool:
    status = _get(namespace, kind.lower(), name)["status"]
    counts = [status.get(k, 0) for k in ("replicas", "availableReplicas", "updatedReplicas")]
    return counts == [replicas] * 3


def test_the_component_has_experiments() -> None:
    assert EXPERIMENTS, f"nothing for component {COMPONENT!r} and engine {ENGINE!r}"


@pytest.mark.parametrize("path", EXPERIMENTS, ids=str)
def test_it_holds(path: Path, tmp_path: Path) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    ref = parse_experiment(text).blast_radius.workload_ref
    assert ref is not None
    replicas = next(
        w.replicas for c in CATALOGUE.components for w in c.workloads if w.name == ref.name
    )
    deadline = time.monotonic() + 300
    while not _settled(path.parts[1], ref.kind, ref.name, replicas):
        assert time.monotonic() < deadline, f"{ref.ref} never had {replicas} replicas up"
        time.sleep(2)

    assert text.count("duration: 1m\n") == 1
    experiment = tmp_path / path.name
    experiment.write_text(text.replace("duration: 1m\n", "duration: 20s\n"), encoding="utf-8")
    argv = ["run", str(experiment), "--engine", ENGINE, "--context", CONTEXT, "--yes"]
    code = cli.main([*argv, "--report-dir", str(tmp_path / "reports")])
    reports = list(tmp_path.rglob("report.json"))
    assert reports, f"no report, exit code {code}"
    data = json.loads(reports[0].read_text(encoding="utf-8"))
    if (data["verdict"], code) != ("held", 0):
        pytest.fail(next(tmp_path.rglob("report.md")).read_text(encoding="utf-8"), pytrace=False)
