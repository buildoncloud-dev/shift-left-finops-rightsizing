#!/usr/bin/env bash
# Fast preflight: fail before a long build if the host cannot support the POC.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

start="$(date +%s)"
log "preflight: docker, resources, port 18080, pinned tools"

timeout 20 docker info >/dev/null 2>&1 || die "Docker daemon is not reachable from WSL. Start Docker Desktop and enable WSL integration."
read -r cpus mem_bytes < <(docker info --format '{{.NCPU}} {{.MemTotal}}')
mem_gb=$((mem_bytes / 1024 / 1024 / 1024))
(( cpus >= 4 )) || die "need at least 4 Docker CPUs, found ${cpus}"
(( mem_gb >= 8 )) || die "need at least 8 GiB Docker memory, found ${mem_gb}"

free_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
(( free_kb >= 5 * 1024 * 1024 )) || die "need at least 5 GiB free disk under $ROOT"

if ! cluster_exists; then
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE '(:|\.)18080$'; then
    die "host port 18080 is already in use; free it or change the kind extraPortMapping"
  fi
fi

require_cmd kind
require_cmd helm
require_cmd kubectl
require_cmd conftest
require_cmd infracost
require_cmd python3
require_cmd jq

python3 -c 'import yaml' >/dev/null 2>&1 \
  || die "PyYAML is required (WSL: python3 -m pip install --user -r requirements.txt)"

kind version | grep -q 'v0.33.0' || die "unexpected kind version: $(kind version)"
helm version --short | grep -q 'v3.19.0' || die "unexpected helm version: $(helm version --short)"
conftest --version | grep -q '0.71.1' || die "unexpected conftest version"
infracost --version | grep -q '0.10.50' || die "unexpected infracost version"

mkdir -p "${HOME}/.kube"
[[ -w "${HOME}/.kube" ]] || die "${HOME}/.kube is not writable"

if cluster_exists; then
  cluster_healthy || die "kind cluster '${CLUSTER_NAME}' exists but /readyz is failing"
  log "existing cluster '${CLUSTER_NAME}' is healthy"
fi

elapsed=$(( $(date +%s) - start ))
(( elapsed <= 120 )) || die "preflight took ${elapsed}s, over the 120s budget"
log "preflight ok in ${elapsed}s (docker cpus=${cpus}, mem=${mem_gb}GiB, free=${free_kb}KiB)"
