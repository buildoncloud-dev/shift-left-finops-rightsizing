#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

CHART="${ROOT}/cluster/charts/goldilocks-11.3.1.tgz"
[[ -f "$CHART" ]] || die "missing vendored chart ${CHART}; run make tools"

log "installing Goldilocks 11.3.1 (VPA recommender only, metrics-server)"
helm upgrade --install goldilocks "$CHART" \
  --namespace goldilocks \
  --create-namespace \
  --values "${ROOT}/cluster/values/goldilocks-fast.yaml" \
  --wait \
  --timeout 8m

log "patching the dashboard Service to NodePort 30080 (kind maps host 18080)"
svc="$(kc -n goldilocks get svc -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}' | grep dashboard | head -1 || true)"
if [[ -n "$svc" ]]; then
  kc -n goldilocks patch service "$svc" --type strategic \
    -p '{"spec":{"type":"NodePort","ports":[{"port":80,"nodePort":30080}]}}' >/dev/null
  log "dashboard service ${svc} exposed on nodePort 30080"
else
  warn "dashboard Service not found; skipping NodePort patch"
fi

log "waiting for all Goldilocks/VPA/metrics-server deployments"
kc -n goldilocks wait --for=condition=Available deployment --all --timeout=300s

log "waiting for the metrics.k8s.io APIService"
wait_for "metrics APIService registered" 120 \
  bash -c "kubectl --context '${KUBE_CONTEXT}' get apiservice v1beta1.metrics.k8s.io >/dev/null 2>&1"
kc wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=300s

wait_for "metrics API returns node metrics" 180 \
  bash -c "kubectl --context '${KUBE_CONTEXT}' get --raw /apis/metrics.k8s.io/v1beta1/nodes | jq -e '.items | length > 0' >/dev/null"

log "goldilocks components ready"
kc -n goldilocks get deploy,pods
