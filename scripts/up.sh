#!/usr/bin/env bash
# One command to bring up the local POC. Idempotent when the cluster is healthy.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results" "${ROOT}/generated"
: > "${ROOT}/results/timings.jsonl"

phase() {
  local name="$1" budget="$2"
  shift 2
  python3 "${ROOT}/scripts/run_phase.py" --name "$name" --budget "$budget" -- "$@"
}

installed() {
  kc -n goldilocks get deploy -o json 2>/dev/null \
    | jq -e '[.items[] | select((.status.availableReplicas // 0) >= 1)] | length >= 4' >/dev/null 2>&1
}

workloads_ready() {
  kc -n finops-demo get deploy -o json 2>/dev/null \
    | jq -e '[.items[] | select((.status.availableReplicas // 0) >= 1)] | length >= 4' >/dev/null 2>&1
}

if cluster_healthy && installed && workloads_ready \
   && python3 "${ROOT}/scripts/vpa_ready.py" >/dev/null 2>&1 \
   && [[ -f "${ROOT}/results/recommendations.json" && -f "${ROOT}/generated/summary.json" ]]; then
  log "cluster '${CLUSTER_NAME}' is healthy and the POC data already exists; make up is a no-op"
  phase up-noop 5 bash -c 'echo "cluster already healthy; nothing to do"'
  python3 "${ROOT}/scripts/summary.py"
  exit 0
fi

phase tools 240 bash "${ROOT}/scripts/bootstrap-tools.sh"
phase preflight 120 bash "${ROOT}/scripts/preflight.sh"
phase cluster 600 bash "${ROOT}/scripts/cluster-up.sh"
phase images 300 bash "${ROOT}/scripts/preload-images.sh"
phase install 480 bash "${ROOT}/scripts/install-goldilocks.sh"
phase workloads 180 bash "${ROOT}/scripts/deploy-workloads.sh"
phase recommendations 330 bash "${ROOT}/scripts/wait-recommendations.sh"
phase export 60 python3 "${ROOT}/scripts/collect_recommendations.py" --allow-fixture
phase overlay 60 python3 "${ROOT}/scripts/recommend_to_patch.py"
phase policy-generated 60 bash "${ROOT}/scripts/policy_check.sh" generated
phase summary 20 python3 "${ROOT}/scripts/summary.py"
phase report 20 python3 "${ROOT}/scripts/report.py"

log "make up complete"
log "Goldilocks dashboard: http://localhost:18080"
log "Evidence: results/summary.json, results/recommendations.json, docs/RESULTS.md"
