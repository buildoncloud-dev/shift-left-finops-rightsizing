## FinOps PR gate — ✅ PASS

Variant: `good` · Generated: 2026-11-19 09:49 UTC

| Check | Result | Detail |
|---|---|---|
| Kubernetes policy (Conftest) | ✅ pass | requests/limits, 2x ratio, image tag, cost-center |
| InfraCost budget | ✅ within budget | +$14.01/mo vs +$75.00/mo allowed |
| Monthly cost | ℹ️ $182.11 → $196.12 | ceiling $600.00/mo |

<details><summary>Cost breakdown (head)</summary>

| Resource | Monthly |
|---|---:|
| `aws_eks_cluster.main` | $73.00 |
| `aws_eks_node_group.apps` | $60.74 |
| `aws_instance.batch` | $30.37 |
| `aws_db_instance.orders` | $27.22 |
| `aws_ebs_volume.data` | $4.80 |

</details>

---
_Offline proof: local pricing fixture, no Terraform init/apply, no cloud credentials._
