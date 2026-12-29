import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils.governance import load_governance_policy


class TestGovernance(unittest.TestCase):

    def test_valid_policy_returns_ready(self):
        result = load_governance_policy()

        self.assertEqual(result["status"], "READY")
        self.assertTrue(result["policy"].strip())

    def test_missing_policy_returns_block(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            missing_path = Path(temp_dir) / "missing_policy.md"

            with patch(
                "utils.governance.POLICY_PATH",
                missing_path
            ):
                result = load_governance_policy()

        self.assertEqual(result["status"], "BLOCK")

    def test_modified_policy_returns_block(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            test_path = Path(temp_dir) / "modified_policy.md"
            test_path.write_text(
                "Modified policy",
                encoding="utf-8"
            )

            with patch(
                "utils.governance.POLICY_PATH",
                test_path
            ):
                result = load_governance_policy()

        self.assertEqual(result["status"], "BLOCK")
        self.assertIn("SHA256 mismatch", result["reason"])


if __name__ == "__main__":
    unittest.main()
