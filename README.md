<h1><img src="docs/brand/tremor-banner.svg" alt="Tremor: Chaos-as-Code for Kubernetes" width="100%"></h1>

# tremor-experiments

Pre-built chaos experiments for [Tremor](https://github.com/sjgmdcx/tremor), the chaos-as-code runner. Each one is a complete `Experiment` resource for software many clusters already run, such as cert-manager or Argo CD. Copy a file, or point Flux or Argo CD at a directory.

> **Run these only against clusters you own or are explicitly authorised to test.** They delete real pods and disturb real traffic.

## What is here

| Component | Workloads | Tremor's own engine | Chaos Mesh | Replicas assumed |
| --- | --- | --- | --- | --- |
| [podinfo](https://github.com/stefanprodan/podinfo), a small web service to try first | `podinfo` | loses a pod, loses half its pods, restarts | loses a pod, loses half its pods, slow pod, busy CPU | 4 |
| [cert-manager](https://cert-manager.io) | `cert-manager`, `cert-manager-webhook`, `cert-manager-cainjector` | loses a pod, restarts | loses a pod, pod cut off, busy CPU, loses the API server | 2, 3 and 2 |
| [Argo CD](https://argo-cd.readthedocs.io) | `argocd-server`, `argocd-repo-server` | loses a pod, restarts | loses a pod, busy CPU, and a slow pod (server) or a pod cut off (repo server) | 2 each |
| [NATS](https://nats.io) | `nats` | loses a pod, restarts | loses a pod, pod cut off, busy CPU | 3 |

Files are at `<engine>/<namespace>/<workload>/<case>.yaml`. A runner uses one engine, so use `kubernetes/` or `chaos-mesh/`, not both. Some experiments are in each, under the same name.

For your own services, use `tremor init`, which writes the same kind of experiments for any Deployment or StatefulSet. See [Starter experiments](https://github.com/sjgmdcx/tremor/blob/main/docs/starters.md).

## Before you run one

The experiments assume the names and namespaces of each project's Helm chart, and the replica counts above. **Most charts default to one replica**, and with one replica losing a pod is an outage. The values each set assumes are in [components/](components).

Check the file against your cluster:

- **Replicas.** `threshold` follows the replica count. It allows for the pods a run takes away and no more. With fewer replicas, the run is refused or refuted.
- **The address of the check.** Service names resolve inside the cluster, so run it from the in-cluster runner, or change `url` and `allowedHosts`. Argo CD's needs `server.insecure`, and NATS's needs the monitoring port on its Service. Both are in the values.
- **What it proves.** Without an HTTP check, an experiment only sees whether pods are up. It does not show that a certificate was issued or an application synced. Add a [Prometheus probe](https://github.com/sjgmdcx/tremor#probes) for that.

If yours differ, edit [catalogue.yaml](catalogue.yaml) in a fork and run `make generate`.

## Running one from a terminal

With Tremor [set up](https://github.com/sjgmdcx/tremor#quickstart-kind):

```sh
tremor run kubernetes/podinfo/podinfo/loses-a-pod.yaml --context CONTEXT --dry-run
tremor run kubernetes/podinfo/podinfo/loses-a-pod.yaml --context CONTEXT
```

Add `--engine chaos-mesh` for the files under `chaos-mesh/`.

To try it on a kind cluster on Linux, with uv, Docker, kind, kubectl and Helm:

```sh
make kind-up
make install COMPONENT=podinfo
make reach COMPONENT=podinfo   # uses sudo: adds a route and an /etc/hosts line so the checks resolve
uv run tremor run kubernetes/podinfo/podinfo/loses-a-pod.yaml --context kind-tremor
make kind-down
```

`make reach` leaves its `/etc/hosts` line behind. Remove it when you are done.

## Running with another Tremor

Everything here runs against one pinned Tremor commit, named in `pyproject.toml`. To try another commit, tag or branch of the same repository for one run, set `TREMOR_REF`:

```sh
make e2e COMPONENT=podinfo TREMOR_REF=main
make attack TREMOR_REF=main
TREMOR_REF=my-branch uv run python -m tools.tremor_version \
  tremor run kubernetes/podinfo/podinfo/loses-a-pod.yaml --context CONTEXT
```

`python -m tools.tremor_version` goes in front of any command that should use it. A plain `uv run` with `TREMOR_REF` set does not switch, and pytest stops rather than test the pin by mistake. Neither `pyproject.toml` nor `uv.lock` changes. The override resolves Tremor's dependencies afresh, not from the lock file. `make attack-images` and `make runner-image` build the decoy, firewall and runner images from the same `TREMOR_REF`, so an overridden run does not mix an old image with a new Tremor.

The commit that ran is printed first, in the pytest header or above the command's output, and the kind tests save it as `tremor-version.txt` with their reports. Tremor's own `report.md` only gives its release number, so keep that line with any report you pass on.

On GitHub, both kind workflows take the same value: **Actions**, the workflow, **Run workflow**, `tremor_ref`.

The experiment files are not regenerated for the other version, so an older Tremor may refuse some of them.

## Attack-as-code

[`attack/`](attack) holds one experiment for every attack step built into Tremor: Kubernetes API, in-pod, web, identity, AI and MCP, and network. Each runs only in a decoy namespace that the run creates and removes, and selects none of your pods. The [attack guide](attack/README.md) says what each one does, what should notice it, how to run it and what you can change.

## Every other fault and engine

[`faults/`](faults) has an experiment for each fault type and engine the catalogue does not cover: Istio, Envoy Gateway, Toxiproxy, LitmusChaos, network and pod faults, node and control-plane faults and random schedules. The [guide](faults/README.md) says how to set each one up and which run in CI.

## Keeping up with Tremor

`make check` fails if the pinned Tremor has a fault type, engine or attack step with no experiment. A weekly workflow runs `make drift`, which does the same against Tremor's `main`.

## Delivering them with GitOps

Point Flux or Argo CD at one component's directory, at a tag or commit you have reviewed. The [Tremor docs](https://github.com/sjgmdcx/tremor/blob/main/docs/starters.md#delivering-them-with-gitops) have both manifests. The [in-cluster runner](https://github.com/sjgmdcx/tremor/blob/main/docs/runner.md) also needs to be allowed to act there. For `kubernetes/podinfo`:

```yaml
# Helm values
faults:
  podDelete:
    namespaces: [podinfo]
  rolloutRestart:
    namespaces: [podinfo]
probes:
  kubernetes:
    namespaces: [podinfo]
```

The namespace also needs the `<API group>/chaos=allowed` label, and `networkPolicy.job.extraEgress` must allow the address the check calls. The chart's [README](https://github.com/sjgmdcx/tremor/blob/main/deploy/helm/tremor/README.md) covers these and the values for Chaos Mesh faults.

Nothing runs on delivery. Each experiment waits until someone [approves it](https://github.com/sjgmdcx/tremor/blob/main/docs/approvals.md), and an approval covers one run of that exact spec.

## Forks

The experiments carry the API group of the Tremor they were generated with. A fork with its own group sets it once and generates again:

```sh
TREMOR_OWNER=your-org make generate
```

Use `TREMOR_API_GROUP` instead if you chose the group yourself. Set the same variable in CI, or `make check` will call the files stale. The Tremor version, and where it comes from, is in `pyproject.toml`.

## Adding a component

1. Add it to `catalogue.yaml`, with a pinned chart version.
2. Put the Helm values its experiments assume in `components/<name>.yaml`.
3. Run `make generate` and `make check`.
4. Add its name to the matrix in `.github/workflows/ci.yml`.

Don't edit the generated files. `make check` fails if they differ from the catalogue.

## Tested

CI installs each component from its own chart on kind, with Kubernetes 1.37 and Chaos Mesh 2.8.10, and runs every experiment here with both engines. Each runs exactly as committed and must hold. The runs start from the command line. Delivery through the in-cluster runner, Flux or Argo CD is not tested here.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
