# Super-agency self-intake gaps (GATE-SELFINTAKE, Plan A Task 7 Step 5)

Verbatim checker verdict on REPO (`python intake/guardrail/checker.py <REPO>`), exit 1:

```text
ITEM test_gate PASS .github/workflows/guardrail.yml
ITEM tear_pass1 FAIL missing
ITEM release_fixed_tag FAIL guardrail-evidence.json
ITEM release_counter FAIL guardrail-evidence.json
ITEM secret_scan FAIL missing
ITEM checkpoint_rollback PASS intake/guardrail/evidence/checkpoint-exercise.json
ITEM branch_protection UNKNOWN guardrail-evidence.json
ITEM docs_stranger_first PASS README.md
ITEM harness_muse PASS intake/guardrail/evidence/harness-muse.json
ITEM harness_codex UNKNOWN intake/guardrail/evidence/harness-codex.json
ITEM harness_opencode UNKNOWN subscription-ended
NOT READY
```

A shape-only `READY` proves shape, not observed live settings.

## Non-PASS items and closing paths

- tear_pass1 FAIL missing — no tear target verified in REPO in this run; closing path: Plan C per-repo.
- release_fixed_tag FAIL guardrail-evidence.json — no fixed_tags in manifest (REPO has no release workflow; no real fixed release tag invented); closing path: Plan C per-repo release lane.
- release_counter FAIL guardrail-evidence.json — follows release_fixed_tag; closing path: Plan C per-repo release lane.
- secret_scan FAIL missing — no secret-scan job exists in `.github/workflows/guardrail.yml` (inspected), so no entry was written; closing path: Plan C per-repo (add secret-scan job, then point the entry at it).
- branch_protection UNKNOWN guardrail-evidence.json — entry omitted, no live setting claimed; closing path: Plan B (live branch protection and the observed refused push).
- harness_codex UNKNOWN intake/guardrail/evidence/harness-codex.json — `proven: false`, no real Codex run in this run; closing path: real Codex run.
- harness_opencode UNKNOWN subscription-ended — dormant, never PASS, never blocking Muse; closing path: none while subscription-ended (dormant by design).
