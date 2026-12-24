"""The experiments follow the catalogue, load in Tremor and match the installs they assume."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from tremor.schema import parse_experiment

from tools import catalogue

ROOT = Path(__file__).parents[1]
CATALOGUE = catalogue.load(ROOT / "catalogue.yaml")
FILES = catalogue.files(CATALOGUE)


def test_the_files_on_disk_are_the_generated_ones() -> None:
    assert catalogue.stale(ROOT, FILES) == []


def test_every_component_has_experiments_for_both_engines() -> None:
    for engine in ("kubernetes", "chaos-mesh"):
        for component in CATALOGUE.components:
            for workload in component.workloads:
                folder = Path(engine, component.namespace, workload.name)
                assert [p for p in FILES if p.parent == folder], folder


@pytest.mark.parametrize("path", sorted(FILES), ids=str)
def test_it_loads_and_can_only_hit_its_own_workload(path: Path) -> None:
    experiment = parse_experiment(FILES[path])
    _, namespace, name, _ = path.parts
    assert experiment.blast_radius.namespace == namespace
    ref = experiment.blast_radius.workload_ref
    assert ref is not None
    assert ref.name == name
    assert experiment.abort_conditions


def test_names_are_unique_within_an_engine() -> None:
    for engine in ("kubernetes", "chaos-mesh"):
        names = [
            parse_experiment(t).metadata.name for p, t in FILES.items() if p.parts[0] == engine
        ]
        assert len(names) == len(set(names))


def test_the_role_of_the_workload_opens_each_file() -> None:
    text = FILES[Path("kubernetes/cert-manager/cert-manager-webhook/loses-a-pod.yaml")]
    assert text.startswith("# The admission webhook. While no replica answers,")


def test_a_controller_can_lose_the_api_server_on_chaos_mesh_only() -> None:
    case = "cert-manager/cert-manager/loses-the-api-server.yaml"
    assert Path("kubernetes", case) not in FILES
    fault: Any = parse_experiment(FILES[Path("chaos-mesh", case)]).fault
    assert fault.type == "network-partition"
    assert fault.peer.api_server is True


def test_a_stateful_pod_gets_its_own_grace_period() -> None:
    fault: Any = parse_experiment(FILES[Path("kubernetes/nats/nats/loses-a-pod.yaml")]).fault
    assert fault.grace_period_seconds == 60


def test_a_cut_off_pod_is_not_judged_through_a_service() -> None:
    """The Service keeps sending it traffic until its readiness probe has failed."""
    path = Path("chaos-mesh/nats/nats/has-a-pod-cut-off.yaml")
    probes = parse_experiment(FILES[path]).steady_state.probes
    assert [p.type for p in probes] == ["kubernetes"]
    assert "until its readiness probe fails" in FILES[path].replace("\n# ", " ")


def test_every_component_has_the_values_it_assumes() -> None:
    assert {p.stem for p in (ROOT / "components").glob("*.yaml")} == {
        c.name for c in CATALOGUE.components
    }


def test_stale_reports_missing_changed_and_leftover_files(tmp_path: Path) -> None:
    catalogue.write(tmp_path, FILES)
    assert catalogue.stale(tmp_path, FILES) == []
    changed, missing, *_ = sorted(FILES)
    (tmp_path / changed).write_text("edited", encoding="utf-8")
    (tmp_path / missing).unlink()
    leftover = Path("kubernetes/gone/gone/loses-a-pod.yaml")
    (tmp_path / leftover).parent.mkdir(parents=True)
    (tmp_path / leftover).write_text("old", encoding="utf-8")
    assert set(catalogue.stale(tmp_path, FILES)) == {changed, missing, leftover}
    catalogue.write(tmp_path, FILES)
    assert catalogue.stale(tmp_path, FILES) == []


def test_an_unknown_field_is_refused(tmp_path: Path) -> None:
    data = yaml.safe_load((ROOT / "catalogue.yaml").read_text(encoding="utf-8"))
    data["components"][0]["workloads"][0]["replica"] = 3
    path = tmp_path / "catalogue.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="replica"):
        catalogue.load(path)


def test_a_fork_gets_its_own_api_group(monkeypatch: pytest.MonkeyPatch) -> None:
    from tremor import apigroup

    monkeypatch.setenv("TREMOR_API_GROUP", "tremor.example.com")
    apigroup.reset_cache()
    try:
        texts = catalogue.files(CATALOGUE).values()
        assert all("apiVersion: tremor.example.com/v1alpha1\n" in t for t in texts)
    finally:
        monkeypatch.undo()
        apigroup.reset_cache()
