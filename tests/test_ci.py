"""Static regression checks for the repository's GitHub Actions workflow."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GitHubActionsConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.workflow = (ROOT / ".github/workflows/ci.yml").read_text()
        match = re.search(r"(?m)^  offline-checks:\n((?:[ \t]+[^\n]*(?:\n|$)|\n)+)", self.workflow)
        self.assertIsNotNone(match, "The offline-checks job must exist.")
        self.job = match.group(1)

    def test_offline_checks_use_hosted_linux_and_explicit_python(self):
        self.assertIn("    runs-on: ubuntu-24.04\n", self.job)
        self.assertIn("          python-version: '3.12'\n", self.job)
        self.assertIn("sudo apt-get install --no-install-recommends -y zsh", self.job)
        self.assertIn("python3 -m pip install --requirement requirements.txt", self.job)

    def test_validation_and_full_test_suite_remain_required(self):
        self.assertIn("run: python3 scripts/check.py\n", self.job)
        self.assertIn("run: python3 -m unittest discover -s tests -v\n", self.job)
        self.assertNotIn("continue-on-error:", self.workflow)
        self.assertNotRegex(self.job, r"(?m)^\s+if:")

    def test_events_and_minimal_permissions(self):
        for event in ("push", "pull_request", "workflow_dispatch"):
            self.assertIn(f"  {event}:\n", self.workflow)
        self.assertNotIn("pull_request_target:", self.workflow)
        self.assertIn("permissions:\n  contents: read\n", self.workflow)
        self.assertIn("          persist-credentials: false\n", self.job)
        self.assertIn("    timeout-minutes: 15\n", self.job)
        self.assertNotIn("secrets.", self.workflow)
        self.assertFalse((ROOT / ".gitlab-ci.yml").exists())


if __name__ == "__main__":
    unittest.main()
