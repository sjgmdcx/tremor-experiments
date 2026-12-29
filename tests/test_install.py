"""The commands that put a component on a test cluster."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from tools import catalogue, install

CATALOGUE = catalogue.load(Path(__file__).parents[1] / "catalogue.yaml")


def test_an_oci_chart_is_installed_by_its_address() -> None:
    command = install.helm_command(CATALOGUE, "podinfo", "kind-x")
    assert command[:5] == [
        "helm",
        "upgrade",
        "--install",
        "podinfo",
        "oci://ghcr.io/stefanprodan/charts/podinfo",
    ]
    assert "--repo" not in command
    assert command[command.index("--kube-context") + 1] == "kind-x"
    assert command[command.index("-f") + 1] == "components/podinfo.yaml"


def test_a_repository_chart_names_its_repository() -> None:
    command = install.helm_command(CATALOGUE, "nats", "kind-x")
    assert command[4] == "nats"
    assert command[command.index("--repo") + 1].startswith("https://")


def test_an_unknown_component_is_refused() -> None:
    with pytest.raises(SystemExit, match="podinfo"):
        install.helm_command(CATALOGUE, "nothing", "kind-x")


def test_only_kind_contexts_are_installed_into() -> None:
    with pytest.raises(SystemExit, match="kind"):
        install.main(["podinfo", "--context", "production"])


def test_services_come_from_the_probe_addresses() -> None:
    assert install.services(CATALOGUE, "argocd") == [("argocd", "argocd-server")]
    assert install.services(CATALOGUE, "cert-manager") == []


def test_argocd_redis_comes_from_docker_hub_first() -> None:
    values = (Path(__file__).parents[1] / "components" / "argocd.yaml").read_text()
    assert "repository: docker.io/library/redis" in values
    assert "tag: 8.6.4-alpine" in values


def test_a_failed_argocd_install_retries_with_the_chart_default_redis() -> None:
    attempts: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        attempts.append(command)
        return subprocess.CompletedProcess(command, 1 if len(attempts) == 1 else 0)

    with patch.object(install.subprocess, "run", side_effect=run):
        assert install.main(["argocd", "--context", "kind-x"]) == 0
    assert len(attempts) == 2
    assert "redis.image.repository=ecr-public.aws.com/docker/library/redis" in attempts[1]
    assert "redis.image.repository=ecr-public.aws.com/docker/library/redis" not in attempts[0]


def test_a_component_without_a_fallback_is_tried_once() -> None:
    attempts: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        attempts.append(command)
        return subprocess.CompletedProcess(command, 1)

    with patch.object(install.subprocess, "run", side_effect=run):
        assert install.main(["podinfo", "--context", "kind-x"]) == 1
    assert len(attempts) == 1
