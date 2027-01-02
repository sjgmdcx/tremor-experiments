# Experiments come from catalogue.yaml. The kind targets need Docker, kind, kubectl and helm.
K8S_VERSION ?= v1.37.0
CLUSTER     ?= tremor
CONTEXT     := kind-$(CLUSTER)
COMPONENT   ?= podinfo
ENGINE      ?= kubernetes
CHAOS_MESH_VERSION ?= 2.8.10

.PHONY: generate check kind-up chaos-mesh-up install reach e2e kind-down

generate:
	uv run python -m tools.catalogue

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run python -m tools.catalogue --check
	uv run pytest

kind-up:
	kind create cluster --name $(CLUSTER) --image kindest/node:$(K8S_VERSION) --wait 120s

# Only for ENGINE=chaos-mesh.
chaos-mesh-up:
	helm upgrade --install chaos-mesh chaos-mesh --repo https://charts.chaos-mesh.org \
		--kube-context $(CONTEXT) --namespace chaos-mesh --create-namespace \
		--version $(CHAOS_MESH_VERSION) \
		--set chaosDaemon.runtime=containerd \
		--set chaosDaemon.socketPath=/run/containerd/containerd.sock \
		--set dashboard.create=false --set controllerManager.replicaCount=1 \
		--wait --timeout 5m

install:
	uv run python -m tools.install $(COMPONENT) --context $(CONTEXT)

# Lets this Linux machine call Services by their cluster names, as the probes do: routes
# kind's Service addresses to the node and adds the names to /etc/hosts. Needs sudo.
reach:
	sudo ip route replace \
		$$(docker exec $(CLUSTER)-control-plane sed -n 's/.*--service-cluster-ip-range=//p' /etc/kubernetes/manifests/kube-apiserver.yaml) \
		via $$(docker inspect -f '{{.NetworkSettings.Networks.kind.IPAddress}}' $(CLUSTER)-control-plane)
	uv run python -m tools.install $(COMPONENT) --context $(CONTEXT) --hosts | sudo tee -a /etc/hosts

# TREMOR_REF=<commit, tag or branch> runs this once against another Tremor.
e2e:
	COMPONENT=$(COMPONENT) ENGINE=$(ENGINE) CONTEXT=$(CONTEXT) uv run python -m tools.tremor_version pytest -m kind -v

kind-down:
	kind delete cluster --name $(CLUSTER)
