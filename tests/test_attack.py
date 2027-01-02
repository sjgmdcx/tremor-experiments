"""One attack experiment per Kubernetes attack step, each aimed only at the decoy namespace."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from tremor.attack_executor import TARGET_STEPS
from tremor.schema import ATTACK_STEPS, parse_experiment

ROOT = Path(__file__).parents[1]
ATTACK = ROOT / "attack"
#: The namespace the run creates, fresh, and removes when it ends. It is the only blast radius.
DECOY = "tremor-attack-range"
FILES = sorted(ATTACK.glob("*.yaml"))


def test_there_is_one_file_per_built_in_step() -> None:
    assert sorted(p.stem for p in FILES) == sorted(ATTACK_STEPS)


def _keys(node: Any) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from _keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from _keys(value)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_it_loads_as_an_attack_step_on_the_decoy_only(path: Path) -> None:
    experiment = parse_experiment(path.read_text(encoding="utf-8"))
    fault: Any = experiment.fault
    assert fault.type == "attack-step"
    assert fault.step == path.stem
    assert fault.engine is None
    assert experiment.blast_radius.namespace == DECOY
    assert experiment.blast_radius.label_selector is None
    assert experiment.blast_radius.workload_ref is None


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_it_names_no_pods_and_no_command(path: Path) -> None:
    keys = set(_keys(yaml.safe_load(path.read_text(encoding="utf-8"))))
    assert keys.isdisjoint({"labelSelector", "workloadRef", "command", "script", "image"})


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_its_header_says_what_it_does_and_what_to_change(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    for heading in ("# What it does:", "# Who should notice:", "# Needs:", "# To change:"):
        assert heading in text, f"{path.name} lacks {heading!r}"


def test_the_attack_guide_lists_every_step() -> None:
    guide = (ATTACK / "README.md").read_text(encoding="utf-8")
    assert [s for s in ATTACK_STEPS if f"[{s}]({s}.yaml)" not in guide] == []


@pytest.mark.parametrize("path", [p for p in FILES if p.stem in TARGET_STEPS], ids=lambda p: p.stem)
def test_a_step_with_a_stand_in_explains_the_decoy_setup(path: Path) -> None:
    assert "# Decoy setup:" in path.read_text(encoding="utf-8")
