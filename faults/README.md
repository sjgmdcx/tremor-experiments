# One experiment for each fault and engine

The files under `kubernetes/` and `chaos-mesh/` are for real components. These show every other fault Tremor has, aimed at the small demo apps in [Tremor's examples](https://github.com/sjgmdcx/tremor/tree/main/examples/kind). Copy one and point it at your own service.

| Folder | Faults | Set up | Run in CI here |
| --- | --- | --- | --- |
| `native/` | rollout restart, scale down | `make kind-faults GROUP=native` | Yes |
| `network/` | latency, loss, bandwidth, partition (Chaos Mesh) | `GROUP=network` | Yes |
| `pods/` | container kill, CPU and memory stress (Chaos Mesh) | `GROUP=pods` | Yes |
| `istio/` | HTTP delay and abort | `GROUP=istio` | Yes |
| `envoy-gateway/` | HTTP delay and abort | `GROUP=envoy-gateway` | Yes |
| `toxiproxy/` | TCP latency, bandwidth, timeout and reset | `GROUP=toxiproxy` | Yes |
| `litmus/` | latency and CPU stress through LitmusChaos | `GROUP=litmus` | Yes |
| `nodes/` | cordon, drain, host stress, runtime outage | See below | No, loaded only |
| `control-plane/` | stop the scheduler or controller manager | See below | No, loaded only |
| `schedules/` | random pod kills in a daily window | [Approve it](https://github.com/sjgmdcx/tremor/blob/main/docs/kube-monkey.md) for the in-cluster runner | No, loaded only |

There is no file for `node-stop`, which stops a real AWS instance, or for watching a fault another tool injects (`external`): see Tremor's [Gremlin](https://github.com/sjgmdcx/tremor/blob/main/docs/gremlin.md) guide.

## Running one

`make kind-faults` needs Docker, kind, kubectl and Helm. It fetches the pinned Tremor into `.tremor/` and uses its own targets to install what the group needs.

```sh
make kind-faults GROUP=istio
uv run tremor run faults/istio/http-delay.yaml --context kind-tremor --dry-run
make faults GROUP=istio          # runs every file in the folder
```

For `toxiproxy/`, Tremor starts a small Job that clears the fault if the run dies, from a Tremor runner image. On kind, run `make runner-image` and `export TREMOR_RUNNER_IMAGE=tremor-runner:local` first.

Node and control-plane faults need extra setup that can stop a node, so follow Tremor's [node faults](https://github.com/sjgmdcx/tremor#node-faults) section. After `make tremor-src`, the cluster and tool config files are in `.tremor/examples/kind/nodes/` and `.tremor/examples/kind/control-plane/`.
