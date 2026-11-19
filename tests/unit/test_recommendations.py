import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import collect_recommendations  # noqa: E402
import finops  # noqa: E402


class RecommendationFixtureTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads((ROOT / "fixtures" / "pricing" / "cluster-cost-model.json").read_text())

    def test_fixture_matches_contract(self):
        payload = collect_recommendations.build_fixture(self.model, "unit-test")
        self.assertEqual(payload["source"], "fixture-fallback")
        self.assertEqual(len(payload["workloads"]), 3)
        names = {item["name"] for item in payload["workloads"]}
        self.assertEqual(names, {"over-provisioned", "under-provisioned", "right-sized"})
        for workload in payload["workloads"]:
            self.assertIn(workload["qosClass"], {"Guaranteed", "Burstable"})
            self.assertIn("target", workload)
            self.assertTrue(workload["containers"])

    def test_fixture_costs_are_recomputed(self):
        payload = collect_recommendations.build_fixture(self.model, "unit-test")
        over = next(item for item in payload["workloads"] if item["name"] == "over-provisioned")
        expected = finops.monthly_cost(
            finops.parse_cpu(over["target"]["cpu"]), finops.parse_memory(over["target"]["memory"]), self.model
        )
        self.assertAlmostEqual(over["recommendedMonthlyCostUsd"], round(expected, 2), places=2)

    def test_guaranteed_qos_preserved_in_plan(self):
        payload = collect_recommendations.build_fixture(self.model, "unit-test")
        right = next(item for item in payload["workloads"] if item["name"] == "right-sized")
        self.assertEqual(right["qosClass"], "Guaranteed")
        self.assertEqual(right["recommendedQoS"], "Guaranteed")


if __name__ == "__main__":
    unittest.main()
