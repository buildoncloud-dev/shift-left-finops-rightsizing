#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results"
mode="${1:-all}"

run_good() {
  log "conftest: good Kubernetes fixtures"
  set +e
  conftest test --policy "${ROOT}/policies/kubernetes" --output json "${ROOT}/fixtures/k8s/good" \
    > "${ROOT}/results/policy-good.json" 2> "${ROOT}/results/policy-good.err"
  rc=$?
  set -e
  [[ $rc -eq 0 ]] || { cat "${ROOT}/results/policy-good.err" >&2; die "good fixtures failed the policy (exit ${rc})"; }
  python3 "${ROOT}/scripts/policy_assert.py" \
    --json "${ROOT}/results/policy-good.json" --expect good \
    --out "${ROOT}/results/policy-good-summary.json" --label kubernetes-good
}

run_bad() {
  log "conftest: bad Kubernetes fixtures (failure is expected)"
  set +e
  conftest test --policy "${ROOT}/policies/kubernetes" --output json "${ROOT}/fixtures/k8s/bad" \
    > "${ROOT}/results/policy-bad.json" 2> "${ROOT}/results/policy-bad.err"
  rc=$?
  set -e
  [[ $rc -ne 0 ]] || die "bad fixtures unexpectedly passed the policy"
  python3 "${ROOT}/scripts/policy_assert.py" \
    --json "${ROOT}/results/policy-bad.json" --expect bad \
    --out "${ROOT}/results/policy-bad-summary.json" --label kubernetes-bad
}

run_generated() {
  [[ -d "${ROOT}/generated/workloads" ]] || die "generated workloads are missing; run make overlay first"
  log "conftest: generated right-sized manifests"
  conftest test --policy "${ROOT}/policies/kubernetes" --output json "${ROOT}/generated/workloads" \
    > "${ROOT}/results/policy-generated.json"
  python3 "${ROOT}/scripts/policy_assert.py" \
    --json "${ROOT}/results/policy-generated.json" --expect good \
    --out "${ROOT}/results/policy-generated-summary.json" --label kubernetes-generated
}

case "$mode" in
  good) run_good ;;
  bad) run_bad ;;
  generated) run_generated ;;
  all)
    run_good
    run_bad
    ;;
  *) die "usage: policy_check.sh [good|bad|generated|all]" ;;
esac
