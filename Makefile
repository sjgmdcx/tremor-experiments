# Experiments come from catalogue.yaml. The kind targets need Docker, kind, kubectl and helm.
K8S_VERSION ?= v1.37.0
CLUSTER     ?= tremor
CONTEXT     := kind-$(CLUSTER)
COMPONENT   ?= podinfo
ATTACK_CLUSTER ?= tremor-attack
CALICO_VERSION ?= v3.29.1
LEWAF_VERSION  ?= 0.7.6
# The Tremor these images are built from: the pin in pyproject.toml, or TREMOR_REF for one run.
TREMOR_REPO := $(shell sed -n 's|^tremor = { git = "\(.*\)", rev = ".*" }|\1|p' pyproject.toml)
TREMOR_PIN  := $(shell sed -n 's|^tremor = { git = ".*", rev = "\(.*\)" }|\1|p' pyproject.toml)
ifeq ($(strip $(TREMOR_REF)),)
TREMOR_REF := $(TREMOR_PIN)
endif
TREMOR_ARCHIVE = $(TREMOR_REPO)/archive/$(TREMOR_REF).tar.gz
ENGINE      ?= kubernetes
CHAOS_MESH_VERSION ?= 2.8.10

.PHONY: generate check kind-up chaos-mesh-up install reach e2e kind-down attack-kind-up attack-images attack runner-image tremor-src kind-faults faults drift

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

# A cluster whose network plugin enforces NetworkPolicy, which the attack steps need.
attack-kind-up:
	kind create cluster --name $(ATTACK_CLUSTER) --image kindest/node:$(K8S_VERSION) --config tests/kind-attack.yaml
	kubectl --context kind-$(ATTACK_CLUSTER) apply -f https://raw.githubusercontent.com/projectcalico/calico/$(CALICO_VERSION)/manifests/calico.yaml
	kubectl --context kind-$(ATTACK_CLUSTER) -n kube-system rollout status ds/calico-node --timeout=300s
	kubectl --context kind-$(ATTACK_CLUSTER) wait --for=condition=Ready nodes --all --timeout=300s

# The stand-ins the attack steps run: the decoy site and the firewall in front of it.
attack-images:
	printf 'FROM python:3.13-slim\nRUN pip install --no-cache-dir %s\n' '$(TREMOR_ARCHIVE)' | docker build -t tremor-decoy:local -
	printf 'FROM python:3.13-slim\nRUN pip install --no-cache-dir lewaf==$(LEWAF_VERSION)\n' | docker build -t tremor-firewall:local -
	kind load docker-image tremor-decoy:local tremor-firewall:local --name $(ATTACK_CLUSTER)

attack:
	ATTACK=1 CONTEXT=kind-$(ATTACK_CLUSTER) uv run python -m tools.tremor_version pytest tests/test_kind_attack.py -v

# The pinned Tremor's source, for its example apps and engine installs.
tremor-src:
	rm -rf .tremor && mkdir .tremor
	curl -fsSL --retry 3 $(TREMOR_ARCHIVE) | tar -xz -C .tremor --strip-components=1

# GROUP is a folder under faults/. Sets up kind and what that group needs.
GROUP ?= native
UP_native        := demo-up
UP_network       := demo-up chaos-mesh-up
UP_pods          := demo-up chaos-mesh-up
UP_istio         := istio-up
UP_envoy-gateway := envoy-gateway-up
UP_toxiproxy     := toxiproxy-up
UP_litmus        := litmus-up

kind-faults: tremor-src
	$(MAKE) -C .tremor kind-up $(UP_$(GROUP))

# A runner image of the pinned Tremor, loaded into kind, for the TCP faults' clean-up Job.
runner-image:
	printf 'FROM python:3.13-slim\nRUN pip install --no-cache-dir %s\nUSER 65532\nENTRYPOINT ["python","-m","tremor"]\n' '$(TREMOR_ARCHIVE)' | docker build -t tremor-runner:local -
	kind load docker-image tremor-runner:local --name $(CLUSTER)

faults:
	FAULTS=$(GROUP) uv run python -m tools.tremor_version pytest tests/test_kind_faults.py -v

# Moves the pin to Tremor's main, in the working tree only, and checks nothing is missing.
drift:
	sed -i.bak 's|\(^tremor = .*rev = "\)[0-9a-f]*"|\1main"|' pyproject.toml && rm pyproject.toml.bak
	uv lock --upgrade-package tremor
	uv sync
	uv run pytest tests/test_coverage.py tests/test_attack.py tests/test_catalogue.py
