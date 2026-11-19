import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import finops  # noqa: E402


class QuantityTests(unittest.TestCase):
    def test_cpu(self):
        self.assertEqual(finops.parse_cpu("3000m"), 3000)
        self.assertEqual(finops.parse_cpu("3"), 3000)
        self.assertEqual(finops.parse_cpu(0.5), 500)

    def test_memory(self):
        self.assertEqual(finops.parse_memory("3Gi"), 3 * 1024**3)
        self.assertEqual(finops.parse_memory("64Mi"), 64 * 1024**2)
        self.assertEqual(finops.parse_memory("1G"), 1000**3)
        self.assertEqual(finops.parse_memory("1024"), 1024)

    def test_format_round_trip(self):
        self.assertEqual(finops.format_cpu(3000), "3")
        self.assertEqual(finops.format_cpu(250), "250m")
        self.assertEqual(finops.format_memory(3 * 1024**3), "3Gi")
        self.assertEqual(finops.format_memory(56 * 1024**2), "56Mi")

    def test_qos(self):
        guaranteed = {"containers": [{"resources": {"requests": {"cpu": "1", "memory": "256Mi"}, "limits": {"cpu": "1", "memory": "256Mi"}}}]}
        burstable = {"containers": [{"resources": {"requests": {"cpu": "1", "memory": "256Mi"}, "limits": {"cpu": "2", "memory": "512Mi"}}}]}
        best_effort = {"containers": [{"resources": {}}]}
        self.assertEqual(finops.qos_class(guaranteed), "Guaranteed")
        self.assertEqual(finops.qos_class(burstable), "Burstable")
        self.assertEqual(finops.qos_class(best_effort), "BestEffort")

    def test_buffer_and_floors(self):
        cpu, memory = finops.apply_buffer(1100, 56 * 1024**2)
        self.assertEqual(cpu, 1210)
        self.assertEqual(memory, 62 * 1024**2)
        cpu, memory = finops.apply_buffer(1, 1024)
        self.assertEqual(cpu, 10)
        self.assertEqual(memory, 16 * 1024**2)

    def test_monthly_cost(self):
        model = json.loads((ROOT / "fixtures" / "pricing" / "cluster-cost-model.json").read_text())
        self.assertAlmostEqual(finops.monthly_cost(1000, 1024**3, model), 43.80, places=2)


if __name__ == "__main__":
    unittest.main()
