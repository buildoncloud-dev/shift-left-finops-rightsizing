import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import infracost_mock  # noqa: E402


class InfracostMockTests(unittest.TestCase):
    def test_baseline_breakdown(self):
        payload = infracost_mock.breakdown(ROOT / "terraform" / "baseline")
        self.assertEqual(payload["totalMonthlyCost"], "182.11")
        self.assertEqual(len(payload["projects"][0]["breakdown"]["resources"]), 5)

    def test_bad_pr_exceeds_budget(self):
        payload = infracost_mock.diff(ROOT / "terraform" / "baseline", ROOT / "terraform" / "pr-bad")
        self.assertGreater(float(payload["diffTotalMonthlyCost"]), 75)
        self.assertGreater(float(payload["totalMonthlyCost"]), 600)

    def test_good_pr_stays_inside_budget(self):
        payload = infracost_mock.diff(ROOT / "terraform" / "baseline", ROOT / "terraform" / "pr-good")
        self.assertGreater(float(payload["diffTotalMonthlyCost"]), 0)
        self.assertLess(float(payload["diffTotalMonthlyCost"]), 75)
        self.assertLess(float(payload["totalMonthlyCost"]), 600)

    def test_missing_resource_is_rendered_as_removal(self):
        payload = infracost_mock.diff(ROOT / "terraform" / "baseline", ROOT / "terraform" / "baseline")
        self.assertEqual(payload["diffTotalMonthlyCost"], "0.00")


if __name__ == "__main__":
    unittest.main()
