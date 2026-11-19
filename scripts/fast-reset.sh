#!/usr/bin/env bash
# Reset app state only: no cluster recreation. VPA history restarts, so the
# recommendation waiter may be needed again before the next rightsizing run.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

kc -n finops-demo delete deployment --all --wait=false >/dev/null 2>&1 || true
kc -n finops-demo delete vpa --all --wait=false >/dev/null 2>&1 || true

kc apply -f "${ROOT}/cluster/manifests/workloads" >/dev/null
kc apply -f "${ROOT}/cluster/manifests/loadgen.yaml" >/dev/null

kc -n finops-demo wait --for=condition=Available deployment --all --timeout=25s >/dev/null
log "finops-demo reset without recreating the cluster"
