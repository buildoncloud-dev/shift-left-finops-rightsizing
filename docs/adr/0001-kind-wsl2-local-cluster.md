# ADR 0001 — kind on WSL2 for the local cluster

## Status
Accepted.

## Context
The POC must run on a Windows 11 laptop with Docker Desktop and demonstrate a real
Kubernetes control plane, a metrics API and a VPA recommender. A managed cloud cluster would
add credentials, cost and latency, and would make "verify by running" depend on external state.

## Decision
Use a single-node kind cluster (`finops-poc`) running on Docker Desktop's WSL2 backend. Pin
the node image by digest (`kindest/node:v1.34.11`) and expose the Goldilocks dashboard through
a host port mapping (18080 → nodePort 30080).

## Consequences
- Reproducible, free, fast to delete and recreate.
- No cloud credentials or Terraform apply.
- Single node means no scheduling pressure, node autoscaling or real multi-AZ behavior.
- cgroup v1 is deprecated in this kind release; the warning is known and does not affect the
  POC.
