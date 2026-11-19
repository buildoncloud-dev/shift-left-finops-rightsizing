#!/usr/bin/env bash
# Demonstrates both sides of the gate: bad PR blocks, fixed PR passes.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

mkdir -p "${ROOT}/results"
log "offline PR demo: bad PR must fail, fixed PR must pass"

set +e
bash "${ROOT}/ci/pr-check.sh" bad > "${ROOT}/results/pr-check-bad.log" 2>&1
bad_rc=$?
bash "${ROOT}/ci/pr-check.sh" good > "${ROOT}/results/pr-check-good.log" 2>&1
good_rc=$?
set -e

printf '{"badExitCode": %s, "goodExitCode": %s, "badBlocked": %s, "goodPassed": %s}\n' \
  "$bad_rc" "$good_rc" \
  "$([ "$bad_rc" -ne 0 ] && echo true || echo false)" \
  "$([ "$good_rc" -eq 0 ] && echo true || echo false)" \
  > "${ROOT}/results/offline-pr-gate.json"

if [[ $bad_rc -eq 0 ]]; then
  tail -40 "${ROOT}/results/pr-check-bad.log" >&2 || true
  die "bad PR unexpectedly passed"
fi
if [[ $good_rc -ne 0 ]]; then
  tail -40 "${ROOT}/results/pr-check-good.log" >&2 || true
  die "fixed PR unexpectedly failed"
fi

log "bad PR blocked (exit ${bad_rc}); fixed PR passed (exit 0)"
log "markdown evidence: results/pr-comment-bad.md, results/pr-comment-good.md"
