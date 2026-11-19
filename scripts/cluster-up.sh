#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

if cluster_exists; then
  if cluster_healthy; then
    log "kind cluster '${CLUSTER_NAME}' already exists and is ready"
    exit 0
  fi
  warn "cluster '${CLUSTER_NAME}' exists but is not ready; recreating it"
  kind delete cluster --name "${CLUSTER_NAME}"
fi

log "creating kind cluster '${CLUSTER_NAME}'"
kind create cluster \
  --name "${CLUSTER_NAME}" \
  --config "${ROOT}/cluster/kind-config.yaml" \
  --image "kindest/node:v1.34.11@sha256:44e222ee2132dab25ff87301682f89eb82c7880ea3a1bf543bfe9708fd08d67d" \
  --wait 300s

wait_for "control-plane node Ready" 120 \
  bash -c "kubectl --context '${KUBE_CONTEXT}' get nodes -o jsonpath='{range .items[*]}{.status.conditions[?(@.type==\"Ready\")].status}{end}' | grep -q True"

log "cluster ready: context ${KUBE_CONTEXT}"
kubectl --context "${KUBE_CONTEXT}" get nodes -o wide
