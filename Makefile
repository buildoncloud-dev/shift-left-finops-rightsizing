SHELL := /bin/bash
.DEFAULT_GOAL := help

ROOT := $(CURDIR)
export PATH := $(ROOT)/.tools/bin:$(PATH)
export PYTHONPATH := $(ROOT)/scripts
PYTHON ?= python3
SCENARIO ?= policy-bad

.PHONY: help tools preflight test-unit test-offline policy-test infracost-test test up cluster \
        install workloads recommendations overlay demo fast-reset scenario status clean clean-all

help: ## Show available targets
	@echo "shift-left-finops-rightsizing"
	@echo ""
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

tools: ## Install pinned CLI tools into .tools/bin
	@bash scripts/bootstrap-tools.sh

preflight: tools ## Verify Docker, resources, ports and tool versions
	@bash scripts/preflight.sh

test-unit: ## Offline unit tests (< 60s, no cluster)
	@$(PYTHON) -m unittest discover -s tests/unit -p 'test_*.py' -v

test-offline: test-unit ## Offline policy, InfraCost and PR-gate scenarios
	@: > results/timings.jsonl
	@$(PYTHON) scripts/run_phase.py --name policies-offline --budget 120 -- bash scripts/policy_check.sh all
	@$(PYTHON) scripts/run_phase.py --name infracost-offline --budget 120 -- bash scripts/infracost_check.sh all
	@$(PYTHON) scripts/run_phase.py --name pr-offline --budget 120 -- bash scripts/offline_pr_gate.sh
	@$(PYTHON) scripts/summary.py

policy-test: ## Run the Conftest good/bad Kubernetes scenarios only
	@bash scripts/policy_check.sh all

infracost-test: ## Run the offline Infracost bad/good budget scenarios only
	@bash scripts/infracost_check.sh all

test: test-offline ## Offline suite + live checks when the cluster exists
	@bash scripts/scenario.sh auto
	@$(PYTHON) scripts/summary.py

up: ## Create/verify the cluster, workloads and recommendations
	@bash scripts/up.sh

cluster: ## Create the kind cluster only
	@$(PYTHON) scripts/run_phase.py --name cluster --budget 600 -- bash scripts/cluster-up.sh

install: ## Install Goldilocks + VPA recommender + metrics-server
	@$(PYTHON) scripts/run_phase.py --name install --budget 480 -- bash scripts/install-goldilocks.sh

workloads: ## Deploy the three sample workloads and the load generator
	@$(PYTHON) scripts/run_phase.py --name workloads --budget 180 -- bash scripts/deploy-workloads.sh

recommendations: ## Wait for VPA recommendations and export normalized JSON
	@$(PYTHON) scripts/run_phase.py --name recommendations --budget 300 -- bash scripts/wait-recommendations.sh
	@$(PYTHON) scripts/run_phase.py --name export --budget 60 -- $(PYTHON) scripts/collect_recommendations.py --allow-fixture

overlay: ## Convert recommendations into patches and a Kustomize overlay
	@$(PYTHON) scripts/run_phase.py --name recommend --budget 60 -- $(PYTHON) scripts/recommend_to_patch.py

demo: ## Offline PR gate + recommendations + docs/RESULTS.md
	@bash scripts/demo.sh

fast-reset: ## Reset app state without recreating the cluster (< 30s)
	@$(PYTHON) scripts/run_phase.py --name fast-reset --budget 30 -- bash scripts/fast-reset.sh

scenario: ## Run one scenario, e.g. make scenario SCENARIO=policy-bad
	@bash scripts/scenario.sh $(SCENARIO)

status: ## Show cluster, Goldilocks and recommendation status
	@bash scripts/status.sh

clean: ## Delete the cluster and generated files (keeps results/)
	@bash scripts/clean.sh

clean-all: ## Delete cluster, tools and captured evidence
	@bash scripts/clean.sh --all
