#!/usr/bin/env bash
# Local equivalent of the GitHub Actions FinOps gate. Exit 1 means "block the PR".
set -euo pipefail
source "$(dirname "$0")/../scripts/lib.sh"

variant="${1:-good}"
[[ "$variant" == "good" || "$variant" == "bad" ]] || die "usage: ci/pr-check.sh [good|bad]"

mkdir -p "${ROOT}/results"
log "PR gate variant=${variant}"

set +e
conftest test --policy "${ROOT}/policies/kubernetes" --output json "${ROOT}/fixtures/k8s/${variant}" \
  > "${ROOT}/results/pr-policy-${variant}.json" 2> "${ROOT}/results/pr-policy-${variant}.err"
policy_rc=$?
set -e

python3 "${ROOT}/scripts/infracost_mock.py" diff \
  --base "${ROOT}/terraform/baseline" \
  --head "${ROOT}/terraform/pr-${variant}" \
  --out "${ROOT}/results/infracost-pr-${variant}.json" >/dev/null

set +e
conftest test "${ROOT}/results/infracost-pr-${variant}.json" \
  --policy "${ROOT}/policies/infracost" \
  --data "${ROOT}/policies/data/budget.json" \
  --output json > "${ROOT}/results/infracost-policy-${variant}.json" 2> "${ROOT}/results/infracost-policy-${variant}.err"
budget_rc=$?
set -e

python3 "${ROOT}/scripts/pr_comment.py" \
  --variant "$variant" \
  --policy-json "${ROOT}/results/pr-policy-${variant}.json" \
  --infracost-json "${ROOT}/results/infracost-pr-${variant}.json" \
  --out "${ROOT}/results/pr-comment-${variant}.md"

if [[ $policy_rc -ne 0 || $budget_rc -ne 0 ]]; then
  log "PR gate result: FAIL (policy_rc=${policy_rc}, budget_rc=${budget_rc})"
  exit 1
fi
log "PR gate result: PASS"
exit 0
