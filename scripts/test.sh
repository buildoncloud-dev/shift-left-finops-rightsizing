#!/usr/bin/env bash
# `make test` runs the full offline suite + one live/fixture scenario.
# `make test SCENARIO=policy-bad` re-runs only that scenario.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

scenario="${1:-auto}"

if [[ "$scenario" != "auto" ]]; then
  log "single scenario: ${scenario}"
  exec bash "${ROOT}/scripts/scenario.sh" "${scenario}"
fi

make -C "${ROOT}" test-offline
bash "${ROOT}/scripts/scenario.sh" auto
python3 "${ROOT}/scripts/summary.py"
