#!/usr/bin/env bash
# Warm-path demo: offline gate first, then live (or explicitly fixture) data.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results" "${ROOT}/generated"
: > "${ROOT}/results/timings.jsonl"

phase() {
  local name="$1" budget="$2"
  shift 2
  python3 "${ROOT}/scripts/run_phase.py" --name "$name" --budget "$budget" -- "$@"
}

phase test-unit 60 python3 -m unittest discover -s "${ROOT}/tests/unit" -p 'test_*.py' -v
phase policies-offline 120 bash "${ROOT}/scripts/policy_check.sh" all
phase infracost-offline 120 bash "${ROOT}/scripts/infracost_check.sh" all
phase pr-offline 120 bash "${ROOT}/scripts/offline_pr_gate.sh"

if cluster_healthy; then
  phase recommendations 330 bash "${ROOT}/scripts/wait-recommendations.sh"
  phase export 60 python3 "${ROOT}/scripts/collect_recommendations.py" --allow-fixture
else
  warn "no healthy kind cluster; using the committed VPA fixture (explicitly labelled in RESULTS.md)"
  phase export 30 python3 "${ROOT}/scripts/collect_recommendations.py" --force-fixture
fi

phase overlay 60 python3 "${ROOT}/scripts/recommend_to_patch.py"
phase policy-generated 60 bash "${ROOT}/scripts/policy_check.sh" generated
phase summary 20 python3 "${ROOT}/scripts/summary.py"
phase report 20 python3 "${ROOT}/scripts/report.py"

log "demo complete: see docs/RESULTS.md and results/pr-comment-{bad,good}.md"
