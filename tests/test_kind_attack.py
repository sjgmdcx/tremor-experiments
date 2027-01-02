"""Each attack experiment, run through the CLI against the API server on kind.

Opt-in: ATTACK=1 on a kind cluster whose network plugin enforces NetworkPolicy (see
tests/kind-attack.yaml and .github/workflows/attack-kind.yml). Every file runs exactly as
committed. The run must finish, write its report, and remove the decoy namespace it created.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from tremor import cli

from tools import tremor_version

ROOT = Path(__file__).parents[1]
ATTACK = ROOT / "attack"
CONTEXT = os.environ.get("CONTEXT", "kind-tremor")
#: The decoy namespace each file names. The run creates it and removes it.
DECOY = "tremor-attack-range"
#: The control side: a listener in its own namespace, with no deny-all policy.
CONTROL = "attack-listener"
LEDGER = "tremor-system"
AGNHOST = "registry.k8s.io/e2e-test-images/agnhost:2.45"
#: The probe script needs python3. Any image with it will do.
PROBE_IMAGE = "python:3.13-alpine"
CI_APPROVER = "ci"
#: Steps the decoy is set up to be allowed to do. A refusal there means the setup is broken.
EXPECTED_OUTCOMES = {"shell-in-pod": "allowed"}

pytestmark = [
    pytest.mark.kind,
    pytest.mark.skipif(
        os.environ.get("ATTACK") != "1",
        reason="set ATTACK=1 on a kind cluster with an enforcing network plugin",
    ),
]


def _kubectl(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["kubectl", "--context", CONTEXT, *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


@pytest.fixture(scope="module")
def control() -> Iterator[str]:
    """A listener in the control namespace. Returns the target the probes reach."""
    _kubectl("create", "namespace", CONTROL, check=False)
    _kubectl("create", "namespace", LEDGER, check=False)
    _kubectl(
        "-n",
        CONTROL,
        "run",
        "listener",
        f"--image={AGNHOST}",
        "--restart=Never",
        "--",
        "netexec",
        "--http-port=8080",
    )
    _kubectl("-n", CONTROL, "wait", "--for=condition=Ready", "pod/listener", "--timeout=150s")
    ip = _kubectl("-n", CONTROL, "get", "pod", "listener", "-o", "jsonpath={.status.podIP}")
    yield f"listener={ip.strip()}:8080"
    for namespace in (CONTROL, LEDGER):
        _kubectl("delete", "namespace", namespace, "--wait=false", check=False)


@pytest.fixture
def config(tmp_path: Path, control: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A tool config that lists the CI approver, and the environment a decoy run needs."""
    path = tmp_path / "config.yaml"
    path.write_text(f"approvals:\n  approvers:\n    - name: {CI_APPROVER}\n", encoding="utf-8")
    monkeypatch.setenv("TREMOR_CONFIG", str(path))
    monkeypatch.setenv("TREMOR_LEDGER_NAMESPACE", LEDGER)
    monkeypatch.setenv("TREMOR_ATTACK_CONTROL_NAMESPACE", CONTROL)
    monkeypatch.setenv("TREMOR_PROBE_IMAGE", PROBE_IMAGE)
    monkeypatch.setenv("TREMOR_ATTACK_PROBES", control)
    return path


@pytest.mark.parametrize("path", sorted(ATTACK.glob("*.yaml")), ids=lambda p: p.stem)
def test_the_run_finishes_reports_and_removes_its_decoy(
    path: Path, config: Path, tmp_path: Path
) -> None:
    _wait_until_gone(DECOY)
    approvals = tmp_path / "approvals"
    # CI sets ATTACK_REPORT_DIR so the reports can be uploaded as an artifact.
    reports = Path(os.environ.get("ATTACK_REPORT_DIR", tmp_path / "reports"))
    tremor_version.record(reports)
    assert (
        cli.main(["approve", str(path), "--by", CI_APPROVER, "--approvals-dir", str(approvals)])
        == 0
    )

    code = cli.main(
        [
            "run",
            str(path),
            "--approved",
            "--yes",
            "--context",
            CONTEXT,
            "--approvals-dir",
            str(approvals),
            "--report-dir",
            str(reports),
        ]
    )
    assert code == 0, f"the run exited {code}"

    data = json.loads((reports / f"attack-{path.stem}.json").read_text(encoding="utf-8"))
    assert [s["step"] for s in data["steps"]] == [path.stem]
    assert data["steps"][0]["outcome"] != "error", data["steps"][0]
    if path.stem in EXPECTED_OUTCOMES:
        assert data["steps"][0]["outcome"] == EXPECTED_OUTCOMES[path.stem], data["steps"][0]

    _wait_until_gone(DECOY)


def _wait_until_gone(namespace: str) -> None:
    """Deleting a namespace is asynchronous. A Terminating one still blocks the next run."""
    deadline = time.monotonic() + 240
    while _kubectl("get", "namespace", namespace, check=False).strip():
        assert time.monotonic() < deadline, f"namespace {namespace} was not removed"
        time.sleep(3)
