# Intake guardrail

`Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail` is the canonical home of the intake guardrail: the one checker (`checker.py`, run as `python checker.py <repo_path>`), its test suite and fixtures under `tests\`, and the promoted template under `template\` that carries the same wiring to every new repository.

| Event | Workflow file | Checker command |
|---|---|---|
| Born | `template\.github\workflows\ci.yml` job `guardrail` (first commit of a created project) | `python checker.py .` |
| Pull request | `template\.github\workflows\ci.yml` job `guardrail` | `python checker.py .` |
| Release publish | `template\.github\workflows\release.yml` job `guardrail`; job `release` has `needs: guardrail` | `python checker.py .` |
| Weekly drift | `template\.github\workflows\guardrail-drift.yml` (`schedule` cron `17 6 * * 1`) | `python checker.py .` |

Sync rule: the vendored template checker (`template\checker.py`) must stay byte-equal to the canonical `checker.py` in this folder, pinned by `test_vendored_checker_matches_canonical`.

Harness order: Muse is primary-required, Codex is secondary `UNKNOWN` until a real Codex run, and OpenCode is dormant `UNKNOWN subscription-ended`, never `PASS`, never blocking a Muse deliverable.

Shape-only caveat: a shape-only `READY` proves shape, not observed live settings.

## Proof commands

From this folder (`Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail`):

```powershell
python -m unittest discover -s tests -v
python checker.py template
python checker.py tests\fixtures\missing-gate
python checker.py tests\fixtures\unknown-live
python checker.py tests\fixtures\duplicate-fixed-tag
python checker.py tests\fixtures\counter-mismatch
python checker.py tests\fixtures\harness-muse-missing
python checker.py 'D:\restricted-fixture'
```

Template local gates on a created copy of `template\` (scratch folder outside this tree, deleted after quoting output):

```powershell
npm test
node scripts/check-release-invariant.mjs
python 'Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail\checker.py' .
```

Prior-suite byte identity against the `S:\artifacts\intake1-test1\` sources:

```powershell
(Get-FileHash 'S:\artifacts\intake1-test1\tests\test_checker_h.py').Hash -eq (Get-FileHash 'Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail\tests\test_checker_h.py').Hash
(Get-FileHash 'S:\artifacts\intake1-test1\checker.py').Hash -eq (Get-FileHash 'Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail\checker.py').Hash
Test-Path 'Q:\PROJECTS\PERSONAL\public\super-agency\intake\guardrail\tests\__pycache__'
```