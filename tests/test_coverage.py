"""Every fault and engine Tremor has is shown by an experiment here, or excused by name.

Run against the pinned Tremor on every pull request, and weekly against Tremor's main
(see .github/workflows/drift.yml), so that a new feature there cannot be forgotten here.
"""

from __future__ import annotations

import typing
from collections.abc import Iterator
from pathlib import Path

import pytest
from tremor import schema
from tremor.engines.base import BUILTIN_ENGINES
from tremor.schema import Experiment, parse_experiment

ROOT = Path(__file__).parents[1]
FOLDERS = ("kubernetes", "chaos-mesh", "attack", "faults")
#: Fault types with no experiment, and why.
NO_FAULT = {
    "node-stop": "stops a real AWS instance; there is no safe default target",
    "external": "another tool injects it; see tremor's Gremlin, FIS and Azure guides",
}
#: Engines no file names, and why.
NO_ENGINE = {
    "kubernetes": "the default; the files under kubernetes/ use it",
    "chaos-mesh": "chosen with --engine; the files under chaos-mesh/ are for it",
}
FILES = sorted(p for folder in FOLDERS for p in (ROOT / folder).rglob("*.yaml"))


def _experiments() -> Iterator[Experiment]:
    for path in FILES:
        yield parse_experiment(path.read_text(encoding="utf-8"))


def _fault_types() -> set[str]:
    union = typing.get_args(typing.get_args(schema.Fault)[0])
    return {typing.get_args(m.model_fields["type"].annotation)[0] for m in union}


def test_every_fault_type_has_an_experiment() -> None:
    shown = {e.fault.type for e in _experiments()}
    assert sorted(_fault_types() - shown - set(NO_FAULT)) == []


def test_every_engine_has_an_experiment() -> None:
    shown = {getattr(e.fault, "engine", None) for e in _experiments()}
    assert sorted(set(BUILTIN_ENGINES) - shown - set(NO_ENGINE)) == []


def test_there_is_a_random_schedule_example() -> None:
    assert any(e.schedule is not None and e.schedule.random is not None for e in _experiments())


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_it_loads(path: Path) -> None:
    parse_experiment(path.read_text(encoding="utf-8"))
