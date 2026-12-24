"""The commands that put a component on a test cluster."""

from __future__ import annotations

from pathlib import Path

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
