#!/usr/bin/env bash
# Tear down the local cluster. Evidence under results/ is intentionally kept.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

if cluster_exists; then
  log "deleting kind cluster '${CLUSTER_NAME}'"
  kind delete cluster --name "${CLUSTER_NAME}"
else
  log "no kind cluster '${CLUSTER_NAME}' to delete"
fi

log "generated/ and results/ are retained as evidence"
if [[ "${1:-}" == "--all" ]]; then
  log "to remove everything, delete results/ and .tools/ manually after reviewing the evidence"
fi
log "clean complete"
