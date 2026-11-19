#!/usr/bin/env bash
# Each scenario asserts its own expected outcome and exits 0 when that outcome held.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

scenario="${1:-}"
[[ -n "$scenario" ]] || die "usage: make scenario SCENARIO=<name> (or scripts/scenario.sh <name>)"

record() {
  python3 "${ROOT}/scripts/record_scenario.py" --name "$1" --status "$2" --detail "${3:-}"
}

case "$scenario" in
  policy-good)
    bash "${ROOT}/scripts/policy_check.sh" good
    record policy-good pass "good fixtures passed"
    ;;
  policy-bad)
    bash "${ROOT}/scripts/policy_check.sh" bad
    record policy-bad pass "bad fixtures failed as expected"
    ;;
  infracost-good)
    bash "${ROOT}/scripts/infracost_check.sh" good
    record infracost-good pass "PR cost delta within budget"
    ;;
  infracost-bad)
    bash "${ROOT}/scripts/infracost_check.sh" bad
    record infracost-bad pass "PR cost delta exceeded budget"
    ;;
  pr-good)
    bash "${ROOT}/ci/pr-check.sh" good
    record pr-good pass "PR gate passed"
    ;;
  pr-bad)
    set +e
    bash "${ROOT}/ci/pr-check.sh" bad >/dev/null 2>&1
    rc=$?
    set -e
    [[ $rc -ne 0 ]] || die "bad PR unexpectedly passed"
    record pr-bad pass "PR gate blocked the bad variant"
    ;;
  recommendations-fixture)
    python3 "${ROOT}/scripts/collect_recommendations.py" --force-fixture --out "${ROOT}/results/recommendations.json"
    python3 "${ROOT}/scripts/recommend_to_patch.py"
    bash "${ROOT}/scripts/policy_check.sh" generated
    record recommendations-fixture pass "fixture path verified end to end"
    ;;
  recommendations-live)
    bash "${ROOT}/scripts/wait-recommendations.sh"
    python3 "${ROOT}/scripts/collect_recommendations.py" --out "${ROOT}/results/recommendations.json"
    python3 "${ROOT}/scripts/recommend_to_patch.py"
    bash "${ROOT}/scripts/policy_check.sh" generated
    record recommendations-live pass "live VPA recommendations verified"
    ;;
  auto)
    if cluster_healthy; then
      bash "${ROOT}/scripts/scenario.sh" recommendations-live
    else
      bash "${ROOT}/scripts/scenario.sh" recommendations-fixture
    fi
    ;;
  *)
    die "unknown scenario '${scenario}'"
    ;;
esac
