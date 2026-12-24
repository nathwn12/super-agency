"""Gate-wiring tests for the intake guardrail event gate (Plan A).

Pins the born/PR/release/drift wiring around checker.py. Written
fail-first in Task 2, before any template or repo wiring exists.
Checker contract unchanged: python checker.py <repo_path>.
"""
import hashlib
import subprocess
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
G = TESTS_DIR.parent
REPO = G.parents[1]
TEMPLATE = G / "template"
CANONICAL = G / "checker.py"
VENDORED = TEMPLATE / "checker.py"


def read_text(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


class GateWiringTest(unittest.TestCase):
    def test_template_ci_runs_checker_on_pull_requests(self):
        text = read_text(TEMPLATE / ".github" / "workflows" / "ci.yml")
        self.assertIn("pull_request", text)
        self.assertIn("guardrail:", text)
        self.assertIn("python checker.py .", text)

    def test_release_workflow_gates_publish_behind_checker_job(self):
        text = read_text(TEMPLATE / ".github" / "workflows" / "release.yml")
        self.assertIn("guardrail:", text)
        self.assertIn("python checker.py .", text)
        self.assertIn("needs: guardrail", text)
        self.assertIn("check-release-invariant", text)

    def test_weekly_drift_workflow_runs_checker(self):
        drift = TEMPLATE / ".github" / "workflows" / "guardrail-drift.yml"
        self.assertTrue(drift.is_file(), "template drift workflow absent")
        text = read_text(drift)
        self.assertIn("schedule:", text)
        self.assertIn("cron:", text)
        self.assertIn("python checker.py .", text)

    def test_vendored_checker_matches_canonical(self):
        self.assertTrue(VENDORED.is_file(), "vendored template checker absent")
        self.assertEqual(
            hashlib.sha256(VENDORED.read_bytes()).hexdigest(),
            hashlib.sha256(CANONICAL.read_bytes()).hexdigest(),
        )

    def test_super_agency_workflows_run_checker_and_suite(self):
        pr = read_text(REPO / ".github" / "workflows" / "guardrail.yml")
        self.assertIn("python -m unittest discover", pr)
        self.assertIn("python intake/guardrail/checker.py .", pr)
        drift = read_text(REPO / ".github" / "workflows" / "guardrail-drift.yml")
        self.assertIn("schedule:", drift)
        self.assertIn("python intake/guardrail/checker.py .", drift)

    def test_self_intake_verdict_is_truthful(self):
        result = subprocess.run(
            [sys.executable, str(CANONICAL), str(REPO)],
            capture_output=True, text=True, timeout=60,
        )
        out = result.stdout + result.stderr
        self.assertIn("ITEM harness_codex UNKNOWN", out)
        self.assertIn("ITEM harness_opencode UNKNOWN subscription-ended", out)
        self.assertNotIn("ITEM harness_codex PASS", out)
        self.assertNotIn("ITEM harness_opencode PASS", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
