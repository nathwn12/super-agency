# demo

Starter template for a new repository under the idea-to-shipped
guardrail (ledger `C:\Users\nathan\Desktop\forlater.md` sections e/h).
`demo` is a placeholder product name. Rename it before first release.

## Stranger-first start

1. Install Node.js 22.
2. Clone the repository and enter its root folder.
3. Run the named local gate: `npm test`
4. Run the release invariant check: `npm run check-release-invariant`
5. Follow `docs/STRANGER_FIRST.md` for the full blind-install walk.

## Named local gate

`npm test` (see `package.json` `scripts.test`). The same command runs
in CI (`.github/workflows/ci.yml`, job `test`). A red gate returns to
build. Three failed fix attempts escalate with attempts shown.

## Guardrail slots

| Slot | Evidence file | Where it runs |
|---|---|---|
| test_gate | `.github/workflows/ci.yml` | CI job `test` |
| tear_pass1 | `tests/tear-demo.test.mjs` | Inside `npm test`, local and CI |
| release_fixed_tag / release_counter | `guardrail-evidence.json` | `scripts/check-release-invariant.mjs`, release workflow |
| secret_scan | `.github/workflows/ci.yml` | CI job `secret-scan` (gitleaks) |
| checkpoint_rollback | `CHECKPOINT.md` | Before risky edits (house rule 006) |
| branch_protection | `evidence/branch-protection.json` | Live setting. Observed only. |
| docs_stranger_first | `docs/STRANGER_FIRST.md` | Clean-install spot check |
| harness_muse | `evidence/harness-muse.json` | Checker `ITEM harness_muse` |
| harness_codex | `evidence/harness-codex.json` | Checker `ITEM harness_codex` |
| harness_opencode | `guardrail-evidence.json` `harness.opencode` | Checker `ITEM harness_opencode` |

`guardrail-evidence.json` is the inventory record the section (h)
checker reads. Evidence paths are repo-relative and must exist.

## Guardrail event gates (born / PR / release / drift)

The vendored `checker.py` at this template root is the checker every
gate below runs (`python checker.py .`). Keep it byte-identical to the
canonical checker it was vendored from; the promoted wiring test pins
the SHA-256 equality, so a one-byte drift fails there.

| Event | Workflow file | Checker command |
|---|---|---|
| Born (first commit of a created project) | `.github/workflows/ci.yml` job `guardrail` | `python checker.py .` |
| Pull request (and push) | `.github/workflows/ci.yml` job `guardrail` | `python checker.py .` |
| Release publish | `.github/workflows/release.yml` job `guardrail`; job `release` has `needs: guardrail` | `python checker.py .` |
| Weekly drift | `.github/workflows/guardrail-drift.yml` (`schedule` cron `17 6 * * 1`) | `python checker.py .` |

A `NOT READY` verdict fails the `guardrail` job; on release it blocks
publish because the publish job cannot start until the checker job
passes. Run the same command locally from the project root before
pushing: `python checker.py .`

## Harness support order

Support runs in this order only: Muse first, Codex second, OpenCode last.

- Muse is primary and required. The checker emits `PASS` for
  `harness_muse` only with proven evidence in `evidence/harness-muse.json`
  (`proven: true`). A missing Muse entry emits `FAIL` and blocks readiness.
- Codex is active and secondary. `evidence/harness-codex.json` ships
  `proven: false`, so the checker emits `UNKNOWN` for `harness_codex`,
  never `PASS`, until real Codex evidence proves it. Codex `UNKNOWN`
  does not block a Muse deliverable.
- OpenCode is dormant. The OpenCode subscription ended on 2026-12-24.
  The checker emits `UNKNOWN` for `harness_opencode` with the
  `subscription-ended` reason, never `PASS`. OpenCode `UNKNOWN` never
  blocks a Muse deliverable. Keep existing OpenCode support files.
  Do not delete them.

## Rename checklist (product `demo` to your product)

1. `package.json` `name`.
2. `guardrail-evidence.json` `product` and `fixed_tags[0]`
   (`<product>-release`). Keep `reported_fixed_tag_count` equal to 1.
3. `.github/workflows/release.yml` `FIXED_TAG`.
4. `tests/tear-demo.test.mjs` filename, `package.json` `scripts.test`,
   and `tear_pass1.evidence` in `guardrail-evidence.json`. Rename all
   three together or none.
5. `src/index.js` default greeting.

## Unverified in this template

Read `TEMPLATE-NOTES.md` before first release. Items there stay
unverified until the Phase 1 audit or a live observation closes them.
An unverified item never passes the section (h) checker by assumption.
