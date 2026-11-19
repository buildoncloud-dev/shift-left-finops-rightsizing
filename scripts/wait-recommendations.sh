#!/usr/bin/env bash
# Polls VPA status for up to 300s. A timeout is not a pipeline failure: the
# exporter falls back to the committed fixture and records the reason.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results"
ready_file="${ROOT}/results/recs-ready.json"

count_ready() {
  kc -n finops-demo get vpa -o json 2>/dev/null \
    | jq '[.items[] | select(.status.recommendation.containerRecommendations != null and (.status.recommendation.containerRecommendations | length) > 0)] | length'
}

log "waiting up to 300s for live VPA recommendations (above startup floors)"
if wait_for "VPA recommendations for all 3 workloads" 300 \
    python3 "${ROOT}/scripts/vpa_ready.py" --namespace finops-demo; then
  printf '{"ready": true, "count": %s, "reason": "VPA status populated"}\n' "$(count_ready)" > "$ready_file"
  log "live recommendations ready"
  kc -n finops-demo get vpa
  exit 0
fi

reason="VPA produced fewer than 3 recommendations within 300s (cold-start window)"
warn "$reason"
mkdir -p "${ROOT}/results/diagnostics"
{
  echo "# captured $(date -Is)"
  kc -n finops-demo get vpa -o yaml || true
  echo "--- pods ---"
  kc -n finops-demo get pods -o wide || true
  echo "--- metrics ---"
  kc top pods -n finops-demo || true
  echo "--- goldilocks logs ---"
  kc -n goldilocks logs deploy/goldilocks-controller --tail=120 || true
  echo "--- vpa recommender logs ---"
  kc -n goldilocks logs deploy/vpa-recommender --tail=120 || true
} > "${ROOT}/results/diagnostics/recommendations-timeout.txt" 2>&1

printf '{"ready": false, "count": %s, "reason": "%s"}\n' "$(count_ready || echo 0)" "$reason" > "$ready_file"
log "diagnostics written to results/diagnostics/recommendations-timeout.txt"
exit 0
