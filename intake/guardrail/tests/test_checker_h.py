"""Acceptance tests for the section (h) guardrail checker. Tests land FIRST.

Contract this file imposes on the checker (Step 4 builds to it):

- Entry point: ``checker.py`` beside this ``tests/`` directory
  (``S:\\artifacts\\intake1-test1\\checker.py``), or the path in env ``H_CHECKER``.
  Invoke as ``python checker.py <repo_path>``. Absence of the checker is a
  test failure, never a skip.
- The checker reads ``<repo>/guardrail-evidence.json`` with shape::

      {
        "product": "demo",
        "fixed_tags": ["demo-release"],
        "reported_fixed_tag_count": 1,
        "items": {
          "test_gate":           {"evidence": ".github/workflows/ci.yml"},
          "tear_pass1":          {"evidence": "tests/tear-demo.test.mjs"},
          "secret_scan":         {"evidence": ".github/workflows/ci.yml"},
          "checkpoint_rollback": {"evidence": "CHECKPOINT.md"},
          "branch_protection":   {"evidence": "evidence/branch-protection.json"},
          "docs_stranger_first": {"evidence": "docs/STRANGER_FIRST.md"}
        }
      }

  ``reported_fixed_tag_count`` is optional; when present it must equal
  ``len(fixed_tags)``. Evidence paths are repo-relative and must exist.
- Item ids: test_gate, tear_pass1, release_fixed_tag, release_counter,
  secret_scan, checkpoint_rollback, branch_protection, docs_stranger_first.
  ``release_fixed_tag`` and ``release_counter`` derive from the top-level
  ``fixed_tags`` list (evidence pointer: the manifest itself).
  ``branch_protection`` is a live setting: a missing entry or missing
  evidence file is UNKNOWN, not FAIL. Every other missing entry or missing
  evidence file is FAIL.
- Output: one stdout line per item, ``ITEM <id> <PASS|FAIL|UNKNOWN>`` plus an
  evidence pointer, then a final line ``READY`` or ``NOT READY``.
- Exit code: 0 only when every item is PASS. Any FAIL or any UNKNOWN exits
  non-zero (UNKNOWN counts as not-pass for readiness).
- Missing manifest, empty repo, and repo with no test gate fail cleanly:
  non-zero exit, a FAIL verdict for the affected items, no traceback.
- Restricted paths are refused before any read: a repo path under ``D:\\``,
  ``E:\\``, or ``Q:\\PROJECTS\\WORK`` exits non-zero with a refusal/restricted
  message and no traceback, whether or not the path exists.

Fixtures live under ``tests/fixtures/``. ``template-created`` is a STUB
fixture repo that proves the expected shape until the Step 5 template exists;
it does not claim the real template was used.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SEAT_ROOT = TESTS_DIR.parent
FIXTURES = TESTS_DIR / "fixtures"
CHECKER = Path(os.environ.get("H_CHECKER", str(SEAT_ROOT / "checker.py")))

LOCAL_ITEM_IDS = [
    "test_gate",
    "tear_pass1",
    "release_fixed_tag",
    "release_counter",
    "secret_scan",
    "checkpoint_rollback",
    "branch_protection",
    "docs_stranger_first",
]


def run_checker(repo_path):
    """Run the checker on repo_path. Fail (never skip) if it is absent."""
    if not CHECKER.is_file():
        raise AssertionError(
            f"checker absent: expected checker at {CHECKER} "
            f"(set H_CHECKER to override)"
        )
    return subprocess.run(
        [sys.executable, str(CHECKER), str(repo_path)],
        capture_output=True,
        text=True,
        timeout=60,
    )


def verdict_line(output, item_id):
    for line in output.splitlines():
        if line.strip().upper().startswith(f"ITEM {item_id.upper()}"):
            return line.upper()
    return ""


class CheckerHTest(unittest.TestCase):
    def assertItem(self, result, item_id, verdict):
        line = verdict_line(result.stdout + result.stderr, item_id)
        self.assertTrue(line, f"no ITEM line for {item_id} in:\n{result.stdout}")
        self.assertIn(verdict, line, f"{item_id} line lacks {verdict}: {line}")

    def assertCleanFailure(self, result):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_complete_fixture_passes(self):
        result = run_checker(FIXTURES / "complete")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for item_id in LOCAL_ITEM_IDS:
            self.assertItem(result, item_id, "PASS")
        self.assertIn("READY", result.stdout.upper().replace("NOT READY", ""))
        self.assertNotIn("NOT READY", result.stdout.upper())

    def test_template_created_stub_passes(self):
        # Stub fixture proving template shape until the Step 5 template exists.
        result = run_checker(FIXTURES / "template-created")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for item_id in LOCAL_ITEM_IDS:
            self.assertItem(result, item_id, "PASS")
        self.assertNotIn("NOT READY", result.stdout.upper())

    def test_missing_gate_fails(self):
        result = run_checker(FIXTURES / "missing-gate")
        self.assertCleanFailure(result)
        self.assertItem(result, "test_gate", "FAIL")
        self.assertIn("NOT READY", result.stdout.upper())

    def test_unknown_live_setting_blocks_readiness(self):
        result = run_checker(FIXTURES / "unknown-live")
        self.assertCleanFailure(result)
        self.assertItem(result, "branch_protection", "UNKNOWN")
        self.assertIn("NOT READY", result.stdout.upper())

    def test_duplicate_fixed_tag_fails(self):
        result = run_checker(FIXTURES / "duplicate-fixed-tag")
        self.assertCleanFailure(result)
        self.assertItem(result, "release_fixed_tag", "FAIL")
        self.assertItem(result, "release_counter", "FAIL")

    def test_counter_mismatch_fails(self):
        result = run_checker(FIXTURES / "counter-mismatch")
        self.assertCleanFailure(result)
        self.assertItem(result, "release_counter", "FAIL")

    def test_no_test_gate_repo_fails_cleanly(self):
        result = run_checker(FIXTURES / "no-test-gate")
        self.assertCleanFailure(result)
        self.assertItem(result, "test_gate", "FAIL")

    def test_empty_repo_fails_cleanly(self):
        result = run_checker(FIXTURES / "empty")
        self.assertCleanFailure(result)
        self.assertIn("FAIL", result.stdout.upper())

    def test_restricted_drive_path_refused(self):
        result = run_checker("D:\\restricted-fixture")
        self.assertCleanFailure(result)
        out = (result.stdout + result.stderr).lower()
        self.assertTrue("refus" in out or "restrict" in out, out)

    def test_restricted_work_path_refused(self):
        result = run_checker("Q:\\PROJECTS\\WORK\\some-repo")
        self.assertCleanFailure(result)
        out = (result.stdout + result.stderr).lower()
        self.assertTrue("refus" in out or "restrict" in out, out)

    def test_harness_order_muse_primary_codex_secondary_opencode_dormant(self):
        # Harness order (Nathan 2026-12-24 addendum): Muse primary-required,
        # Codex active-secondary, OpenCode dormant-not-pass (subscription
        # ended; never PASS; never blocks Muse readiness).
        # Manifest adds top-level "harness": {"muse": {"evidence": ...},
        #   "codex": {"evidence": ..., "proven": false},
        #   "opencode": {"dormant": true, "reason": "subscription-ended"}}
        # Checker must emit ITEM harness_muse / harness_codex /
        # harness_opencode lines. Muse PASS requires proven in-repo
        # evidence; a missing Muse entry is FAIL and blocks readiness.
        # Unproven Codex is UNKNOWN, never PASS. Dormant OpenCode is
        # UNKNOWN with the subscription-ended reason on its ITEM line,
        # never PASS. Neither Codex UNKNOWN nor dormant OpenCode UNKNOWN
        # blocks Muse readiness: with Muse PASS and every section (h)
        # item PASS, exit is 0 and READY. An absent "harness" key (prior
        # fixtures) stays unreported, so prior cases keep their meaning.
        # branch_protection UNKNOWN still blocks readiness.
        result = run_checker(FIXTURES / "harness-order")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for item_id in LOCAL_ITEM_IDS:
            self.assertItem(result, item_id, "PASS")
        self.assertItem(result, "harness_muse", "PASS")
        self.assertItem(result, "harness_codex", "UNKNOWN")
        self.assertItem(result, "harness_opencode", "UNKNOWN")
        for dormant_id in ("harness_codex", "harness_opencode"):
            line = verdict_line(result.stdout + result.stderr, dormant_id)
            self.assertNotIn("PASS", line, line)
        opencode_line = verdict_line(
            result.stdout + result.stderr, "harness_opencode"
        ).lower()
        self.assertIn("subscription", opencode_line, opencode_line)
        self.assertIn("READY", result.stdout.upper().replace("NOT READY", ""))
        self.assertNotIn("NOT READY", result.stdout.upper())

        missing = run_checker(FIXTURES / "harness-muse-missing")
        self.assertCleanFailure(missing)
        self.assertItem(missing, "harness_muse", "FAIL")
        self.assertIn("NOT READY", missing.stdout.upper())


if __name__ == "__main__":
    unittest.main()
