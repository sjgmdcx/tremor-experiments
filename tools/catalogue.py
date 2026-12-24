"""Turn catalogue.yaml into experiment files, using Tremor's starter library.

    python -m tools.catalogue          write them
    python -m tools.catalogue --check  fail if any is missing, changed or left over

``tremor init`` writes a set for one workload. This writes the same sets for every
workload in the catalogue and both engines, and adds what the starters lack: the role of
the workload, its own grace period, and the cases in EXTRA.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from tremor import starters
from tremor.schema import parse_experiment

Engine = Literal["kubernetes", "chaos-mesh"]
ENGINES: tuple[Engine, ...] = ("kubernetes", "chaos-mesh")
CATALOGUE = Path("catalogue.yaml")


class _Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, extra="forbid", frozen=True
    )


class Chart(_Model):
    """The Helm chart whose default names the experiments use, and the version tested."""

    ref: str
    version: str
    #: Unset for an OCI chart, whose ref is the whole address.
    repo: str | None = None


class Workload(_Model):
    name: str
    type: starters.WorkloadType
    replicas: int
    #: What it does and what stops when it is down. Opens each of its files.
    role: str
    url: str | None = None
    container: str | None = None
    grace_period_seconds: int | None = Field(default=None, ge=1, le=300)
    extra: tuple[Literal["loses-the-api-server"], ...] = ()


class Component(_Model):
    name: str
    about: str
    namespace: str
    chart: Chart
    workloads: tuple[Workload, ...]


class Catalogue(_Model):
    runner_namespace: str
    components: tuple[Component, ...]


def _loses_the_api_server(t: starters.Target) -> starters.Starter:
    return starters.Starter(
        about=(
            "One pod cannot reach the Kubernetes API server, though the rest of its network\n"
            "works. One that leads has to give up its lease and let another take over. One that\n"
            "exits has to come back by itself. Which pod is hit is random, so run it more than\n"
            "once to hit the leader."
        ),
        description=f"Cut one pod of {t.name} off from the Kubernetes API server.",
        hypothesis=(
            f"With one pod cut off from the API server, the rest of {t.name} stays available,\n"
            "    and the pod recovers by itself."
        ),
        fault="type: network-partition\npeer:\n  apiServer: true",
        radius="maxPods: 1",
        at_least=t.replicas - 1,
        chart_fault="network",
    )


#: Cases the starters lack, for the workloads that ask for them. Chaos Mesh only.
EXTRA: Mapping[str, Callable[[starters.Target], starters.Starter]] = {
    "loses-the-api-server": _loses_the_api_server,
}


#: Why a pod that is cut off gets no HTTP check, for workloads that have a URL.
_NO_HTTP_WHEN_CUT_OFF = (
    "There is no HTTP check here. A Service keeps sending the pod a share of new\n"
    "connections until its readiness probe fails, so a check through it would time out."
)


def load(path: Path) -> Catalogue:
    return Catalogue.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def _render(target: starters.Target, w: Workload, case: str, s: starters.Starter) -> str:
    if w.grace_period_seconds is not None and target.kind == "StatefulSet":
        s = replace(
            s,
            fault=s.fault.replace(
                "gracePeriodSeconds: 30", f"gracePeriodSeconds: {w.grace_period_seconds}"
            ),
        )
    role = "\n".join(textwrap.wrap(w.role, 88))
    text = starters.render(target, case, replace(s, about=f"{role}\n\n{s.about}"))
    text = text.replace("# \n", "#\n")
    parse_experiment(text)  # raises if it does not load
    return text


def files(catalogue: Catalogue) -> dict[Path, str]:
    """Every experiment, by its path in the repository."""
    out: dict[Path, str] = {}
    for engine in ENGINES:
        for component in catalogue.components:
            for w in component.workloads:
                target = starters.Target(
                    type=w.type,
                    name=w.name,
                    namespace=component.namespace,
                    replicas=w.replicas,
                    url=w.url,
                    container=w.container,
                    runner_namespace=catalogue.runner_namespace,
                    engine=engine,
                )
                cases = dict(starters.CATALOGUE[engine][w.type])
                if engine == "chaos-mesh":
                    cases |= {case: EXTRA[case] for case in w.extra}
                for case, build in cases.items():
                    judged = target
                    if case == "has-a-pod-cut-off":
                        judged = target.model_copy(update={"url": None})
                    try:
                        starter = build(judged)
                    except starters.LeftOut:
                        continue
                    if judged.url != target.url:
                        about = f"{starter.about}\n{_NO_HTTP_WHEN_CUT_OFF}"
                        starter = replace(starter, about=about)
                    path = Path(engine, component.namespace, w.name, f"{case}.yaml")
                    out[path] = _render(judged, w, case, starter)
    return out


def _on_disk(root: Path) -> set[Path]:
    return {p.relative_to(root) for engine in ENGINES for p in (root / engine).rglob("*.yaml")}


def stale(root: Path, wanted: Mapping[Path, str]) -> list[Path]:
    """Files that are missing, changed or no longer in the catalogue."""
    there = _on_disk(root)
    wrong = [
        path
        for path, text in wanted.items()
        if path not in there or (root / path).read_text(encoding="utf-8") != text
    ]
    return sorted([*wrong, *(there - wanted.keys())])


def write(root: Path, wanted: Mapping[Path, str]) -> list[Path]:
    """Make the files match and return the ones that changed."""
    changed = stale(root, wanted)
    for path in changed:
        if path in wanted:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(wanted[path], encoding="utf-8")
        else:
            (root / path).unlink()
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the experiments in catalogue.yaml.")
    parser.add_argument("--check", action="store_true", help="change nothing, fail if stale")
    args = parser.parse_args(argv)
    root = Path.cwd()
    wanted = files(load(root / CATALOGUE))
    changed = stale(root, wanted) if args.check else write(root, wanted)
    for path in changed:
        print(f"{'stale' if args.check else 'updated'}: {path}")
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
