"""Install a component from the catalogue on a kind cluster, as the experiments assume.

    python -m tools.install podinfo --context kind-tremor

``--hosts`` instead prints the lines /etc/hosts needs for its probe addresses.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from tools.catalogue import CATALOGUE, Catalogue, Component, load


def component(catalogue: Catalogue, name: str) -> Component:
    for c in catalogue.components:
        if c.name == name:
            return c
    raise SystemExit(
        f"no component {name!r}; there are {', '.join(c.name for c in catalogue.components)}"
    )


def helm_command(catalogue: Catalogue, name: str, context: str) -> list[str]:
    c = component(catalogue, name)
    repo = ["--repo", c.chart.repo] if c.chart.repo else []
    return [
        *("helm", "upgrade", "--install", c.name, c.chart.ref, *repo),
        *("--version", c.chart.version, "--kube-context", context),
        *("--namespace", c.namespace, "--create-namespace"),
        *("-f", f"components/{c.name}.yaml", "--wait", "--timeout", "8m"),
    ]


# Tried once more, with these extra Helm arguments, when the first install fails. For Argo CD
# that is the chart's own redis registry, which rate-limits anonymous pulls from shared runners.
FALLBACKS: dict[str, list[str]] = {
    "argocd": ["--set", "redis.image.repository=ecr-public.aws.com/docker/library/redis"],
}


def services(catalogue: Catalogue, name: str) -> list[tuple[str, str]]:
    """Namespace and name of each Service a probe calls."""
    hosts = {urlsplit(w.url).hostname for w in component(catalogue, name).workloads if w.url}
    found = []
    for host in sorted(h for h in hosts if h):
        service, namespace, *_ = host.split(".")
        found.append((namespace, service))
    return found


def hosts_line(namespace: str, service: str, context: str) -> str:
    command = ["kubectl", "--context", context, "-n", namespace, "get", "service", service]
    address = subprocess.run(  # noqa: S603
        [*command, "-o", "jsonpath={.spec.clusterIP}"], check=True, capture_output=True, text=True
    ).stdout
    return f"{address} {service}.{namespace}.svc.cluster.local"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install a component on a kind cluster.")
    parser.add_argument("component")
    parser.add_argument("--context", required=True, help="a kind context, such as kind-tremor")
    parser.add_argument("--hosts", action="store_true", help="print /etc/hosts lines instead")
    args = parser.parse_args(argv)
    if not args.context.startswith("kind-"):
        raise SystemExit(f"{args.context!r} is not a kind context: this is for test clusters only")
    catalogue = load(Path(CATALOGUE))
    if args.hosts:
        for namespace, service in services(catalogue, args.component):
            print(hosts_line(namespace, service, args.context))
        return 0
    command = helm_command(catalogue, args.component, args.context)
    code = subprocess.run(command, check=False).returncode  # noqa: S603
    if code and args.component in FALLBACKS:
        print(f"{args.component}: first install failed, retrying with the fallback image")
        code = subprocess.run(  # noqa: S603
            [*command, *FALLBACKS[args.component]], check=False
        ).returncode
    return code


if __name__ == "__main__":
    sys.exit(main())
