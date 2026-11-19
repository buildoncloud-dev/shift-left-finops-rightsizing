#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

log "applying namespace and sample workloads"
kc apply -f "${ROOT}/cluster/manifests/namespace.yaml"
kc apply -f "${ROOT}/cluster/manifests/workloads"
kc apply -f "${ROOT}/cluster/manifests/loadgen.yaml"

for deployment in over-provisioned under-provisioned right-sized load-generator; do
  kc -n finops-demo rollout status "deployment/${deployment}" --timeout=120s
done

log "waiting for Goldilocks to create one VPA per workload"
wait_for "three VPA objects in finops-demo" 120 \
  bash -c "test \"\$(kubectl --context '${KUBE_CONTEXT}' -n finops-demo get vpa -o json | jq '.items | length')\" -ge 3"

kc -n finops-demo get deploy,pods,vpa -o wide
