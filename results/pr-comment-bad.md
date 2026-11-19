## FinOps PR gate — ❌ FAIL

Variant: `bad` · Generated: 2026-11-19 09:49 UTC

| Check | Result | Detail |
|---|---|---|
| Kubernetes policy (Conftest) | ❌ 9 violation(s) | requests/limits, 2x ratio, image tag, cost-center |
| InfraCost budget | ❌ over budget | +$621.53/mo vs +$75.00/mo allowed |
| Monthly cost | ⚠️ $182.11 → $803.64 | ceiling $600.00/mo |

<details><summary>Policy violations</summary>

- Deployment/bad-image: container "mutable" uses the mutable latest tag
- Deployment/bad-image: container "untagged" image "busybox" has no tag
- Deployment/bad-label: missing or invalid cost-center label (got "", want cc-<lowercase-name>)
- container "api" CPU limit 500m is more than 2x request 100m
- container "api" memory limit 256Mi is more than 2x request 64Mi
- Deployment/bad-resources: container "api" is missing resources.limits.cpu
- Deployment/bad-resources: container "api" is missing resources.limits.memory
- Deployment/bad-resources: container "api" is missing resources.requests.cpu
- Deployment/bad-resources: container "api" is missing resources.requests.memory

</details>

<details><summary>Cost breakdown (head)</summary>

| Resource | Monthly |
|---|---:|
| `aws_eks_cluster.main` | $73.00 |
| `aws_eks_node_group.apps` | $485.89 |
| `aws_instance.batch` | $121.47 |
| `aws_db_instance.orders` | $107.28 |
| `aws_ebs_volume.data` | $16.00 |

</details>

---
_Offline proof: local pricing fixture, no Terraform init/apply, no cloud credentials._
