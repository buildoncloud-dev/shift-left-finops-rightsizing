#!/usr/bin/env bash
# Shared helpers. Polling is always bounded; no fixed readiness sleeps.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ROOT
CLUSTER_NAME="${CLUSTER_NAME:-finops-poc}"
KUBE_CONTEXT="kind-${CLUSTER_NAME}"
export CLUSTER_NAME KUBE_CONTEXT
export PATH="${ROOT}/.tools/bin:${PATH}"

log() { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
warn() { printf '[%s] WARN: %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
die() { printf '[%s] ERROR: %s\n' "$(date +%H:%M:%S)" "$*" >&2; exit 1; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

kc() { kubectl --context "${KUBE_CONTEXT}" "$@"; }

# wait_for <description> <timeout-seconds> <command...>
# Polls every 2 seconds. Prints the last output on timeout.
wait_for() {
  local desc="$1" timeout_s="$2"
  shift 2
  local start now elapsed out
  start="$(date +%s)"
  while true; do
    if out="$("$@" 2>&1)"; then
      return 0
    fi
    now="$(date +%s)"
    elapsed=$((now - start))
    if (( elapsed >= timeout_s )); then
      printf '[timeout] %s after %ss\n%s\n' "$desc" "$elapsed" "$out" >&2
      return 1
    fi
    sleep 2
  done
}

cluster_exists() {
  kind get clusters 2>/dev/null | grep -qx "${CLUSTER_NAME}"
}

cluster_healthy() {
  cluster_exists && kc get --raw=/readyz >/dev/null 2>&1
}

json_get() {
  python3 -c 'import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {"d": d}))' "$1"
}
