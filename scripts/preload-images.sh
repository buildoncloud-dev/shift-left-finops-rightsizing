#!/usr/bin/env bash
# Pull once in parallel, then load into the kind node so pods start without registry stalls.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

images=(
  "registry.k8s.io/autoscaling/vpa-recommender:1.7.1"
  "registry.k8s.io/metrics-server/metrics-server:v0.9.0"
  "us-docker.pkg.dev/fairwinds-ops/oss/goldilocks:v4.16.4"
  "polinux/stress:1.0.4"
  "busybox:1.36.1"
)

log "pulling ${#images[@]} images in parallel"
printf '%s\n' "${images[@]}" | xargs -P 5 -I{} bash -c 'docker pull "$1" >/dev/null' _ {}

node="${CLUSTER_NAME}-control-plane"
for image in "${images[@]}"; do
  log "loading ${image} into ${node}"
  # kind load docker-image currently imports with --all-platforms and can fail
  # on multi-arch digests that Docker did not pull. Import only linux/amd64.
  if ! docker save "${image}" \
      | docker exec -i "${node}" ctr --namespace=k8s.io images import \
          --platform linux/amd64 --digests --snapshotter=overlayfs - >/dev/null 2>&1; then
    warn "could not preload ${image}; the node will pull it directly"
  fi
done

log "all images loaded"
