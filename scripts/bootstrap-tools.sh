#!/usr/bin/env bash
# Download pinned CLI binaries into .tools/bin. Idempotent.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

KIND_VERSION="${KIND_VERSION:-0.33.0}"
HELM_VERSION="${HELM_VERSION:-3.19.0}"
KUBECTL_VERSION="${KUBECTL_VERSION:-1.34.11}"
CONFTEST_VERSION="${CONFTEST_VERSION:-0.71.1}"
INFRACOST_VERSION="${INFRACOST_VERSION:-0.10.50}"

BIN="${ROOT}/.tools/bin"
TMP="${ROOT}/.tools/tmp"
mkdir -p "$BIN" "$TMP"

arch="$(uname -m)"
[[ "$arch" == "x86_64" ]] || die "this POC pins linux-amd64 binaries; got $arch"

download() {
  local url="$1" out="$2"
  log "downloading $(basename "$out")"
  curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 15 -o "$out" "$url"
}

install_kind() {
  if [[ -x "$BIN/kind" ]] && "$BIN/kind" version 2>/dev/null | grep -q "v${KIND_VERSION}"; then
    return 0
  fi
  download "https://kind.sigs.k8s.io/dl/v${KIND_VERSION}/kind-linux-amd64" "$BIN/kind"
  chmod +x "$BIN/kind"
}

install_helm() {
  if [[ -x "$BIN/helm" ]] && "$BIN/helm" version --short 2>/dev/null | grep -q "v${HELM_VERSION}"; then
    return 0
  fi
  local tgz="$TMP/helm.tgz"
  download "https://get.helm.sh/helm-v${HELM_VERSION}-linux-amd64.tar.gz" "$tgz"
  mkdir -p "$TMP/helm"
  tar -xzf "$tgz" -C "$TMP/helm"
  install -m 0755 "$TMP/helm/linux-amd64/helm" "$BIN/helm"
}

install_kubectl() {
  if [[ -x "$BIN/kubectl" ]] && "$BIN/kubectl" version --client 2>/dev/null | grep -q "v${KUBECTL_VERSION}"; then
    return 0
  fi
  download "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/amd64/kubectl" "$BIN/kubectl"
  chmod +x "$BIN/kubectl"
}

install_conftest() {
  if [[ -x "$BIN/conftest" ]] && "$BIN/conftest" --version 2>/dev/null | grep -q "${CONFTEST_VERSION}"; then
    return 0
  fi
  local tgz="$TMP/conftest.tgz"
  download "https://github.com/open-policy-agent/conftest/releases/download/v${CONFTEST_VERSION}/conftest_${CONFTEST_VERSION}_Linux_x86_64.tar.gz" "$tgz"
  tar -xzf "$tgz" -C "$TMP" conftest
  install -m 0755 "$TMP/conftest" "$BIN/conftest"
}

install_infracost() {
  if [[ -x "$BIN/infracost" ]] && "$BIN/infracost" --version 2>/dev/null | grep -q "${INFRACOST_VERSION}"; then
    return 0
  fi
  local tgz="$TMP/infracost.tgz"
  download "https://github.com/infracost/infracost/releases/download/v${INFRACOST_VERSION}/infracost-linux-amd64.tar.gz" "$tgz"
  tar -xzf "$tgz" -C "$TMP" infracost-linux-amd64
  install -m 0755 "$TMP/infracost-linux-amd64" "$BIN/infracost"
}

install_kind
install_helm
install_kubectl
install_conftest
install_infracost

# Vendor the umbrella chart so dependency versions stay pinned even if the repo moves.
CHART_DIR="${ROOT}/cluster/charts"
CHART="${CHART_DIR}/goldilocks-11.3.1.tgz"
mkdir -p "$CHART_DIR"
if [[ ! -f "$CHART" ]]; then
  helm repo add fairwinds-stable https://charts.fairwinds.com/stable >/dev/null 2>&1 || true
  helm pull fairwinds-stable/goldilocks --version 11.3.1 --destination "$CHART_DIR" >/dev/null
fi

log "kind       $("$BIN/kind" version | head -1)"
log "helm       $("$BIN/helm" version --short)"
log "kubectl    $("$BIN/kubectl" version --client | head -1)"
log "conftest   $("$BIN/conftest" --version | head -1)"
log "infracost  $("$BIN/infracost" --version | head -1)"
log "chart      $(basename "$CHART")"
