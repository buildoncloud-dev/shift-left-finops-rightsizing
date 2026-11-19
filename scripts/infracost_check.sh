#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results"
mode="${1:-all}"

run_variant() {
  local variant="$1" expect="$2"
  log "infracost mock: baseline vs ${variant}"
  python3 "${ROOT}/scripts/infracost_mock.py" diff \
    --base "${ROOT}/terraform/baseline" \
    --head "${ROOT}/terraform/pr-${variant}" \
    --out "${ROOT}/results/infracost-pr-${variant}.json"

  set +e
  conftest test "${ROOT}/results/infracost-pr-${variant}.json" \
    --policy "${ROOT}/policies/infracost" \
    --data "${ROOT}/policies/data/budget.json" \
    --output json > "${ROOT}/results/infracost-policy-${variant}.json" 2> "${ROOT}/results/infracost-policy-${variant}.err"
  rc=$?
  set -e
  if [[ "$expect" == "pass" && $rc -ne 0 ]]; then
    cat "${ROOT}/results/infracost-policy-${variant}.err" >&2
    die "expected ${variant} PR to pass the budget gate"
  fi
  if [[ "$expect" == "fail" && $rc -eq 0 ]]; then
    die "expected ${variant} PR to fail the budget gate"
  fi

  python3 "${ROOT}/scripts/infracost_assert.py" \
    --diff-json "${ROOT}/results/infracost-pr-${variant}.json" \
    --policy-json "${ROOT}/results/infracost-policy-${variant}.json" \
    --expect "$expect" --variant "$variant" \
    --out "${ROOT}/results/infracost-summary-${variant}.json"
}

run_baseline() {
  log "infracost mock: baseline breakdown"
  python3 "${ROOT}/scripts/infracost_mock.py" breakdown \
    --path "${ROOT}/terraform/baseline" \
    --out "${ROOT}/results/infracost-baseline.json"
}

case "$mode" in
  good) run_variant good pass ;;
  bad) run_variant bad fail ;;
  all)
    run_baseline
    run_variant bad fail
    run_variant good pass
    ;;
  *) die "usage: infracost_check.sh [good|bad|all]" ;;
esac
