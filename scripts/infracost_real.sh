#!/usr/bin/env bash
# Real Infracost mode is optional: it needs a free API key and never runs in CI by default.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

if [[ -z "${INFRACOST_API_KEY:-}" ]]; then
  die "INFRACOST_API_KEY is not set; the offline mock is the default (see scripts/infracost_mock.py)"
fi

log "running real Infracost breakdown (HCL parsing, no terraform init/apply)"
infracost breakdown --path "${ROOT}/terraform/pr-good" --format json \
  --out-file "${ROOT}/results/infracost-real-pr-good.json"
infracost breakdown --path "${ROOT}/terraform/baseline" --format json \
  --out-file "${ROOT}/results/infracost-real-baseline.json"
log "real breakdowns written under results/"
