#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

echo "cluster:"
kind get clusters 2>/dev/null || true
echo ""
if cluster_healthy; then
  echo "nodes:"
  kc get nodes
  echo ""
  echo "goldilocks:"
  kc -n goldilocks get deploy,pods 2>/dev/null || true
  echo ""
  echo "recommendations:"
  kc -n finops-demo get vpa 2>/dev/null || true
  echo ""
  echo "dashboard: http://localhost:18080 (NodePort 30080)"
else
  echo "cluster '${CLUSTER_NAME}' is not ready"
fi
