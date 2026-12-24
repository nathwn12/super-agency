# Bench results — lean (flat pipe) vs classic synthesis

Phase-2 closeout, step 2. Bench repo `nathwn12/opencode3-rust` @ `8031105`.
Two slices A/B, cluster-disjoint in a single `src/main.rs` (waiver), same test
plans, `cargo test --locked` as oracle.

Method in one line: NEW ran flat (disk receipts + `bin/collect.py`) while OLD
ran classic (return-text receipts synthesized by the manager).

## Loaded words (live)

Baseline current total **3516** words vs lean total **241** words.
Run from the lean worktree root: `python bin/measure.py` (exit 0). Full JSON
verbatim:

```json
{
  "loaded_words": {
    "current_files": {
      "current_agents": 1285,
      "current_crew": 570,
      "current_house_rules": 1661
    },
    "current_source": "live",
    "current_total": 3516,
    "lean_files": {
      "AGENTS.md": 169,
      "crew.yaml": 72
    },
    "lean_total": 241
  },
  "repo_lines": {
    "lean_core_files": 7,
    "lean_core_lines": 351,
    "scout_repo_files": 420,
    "scout_repo_lines": 103871,
    "source_repo_files": 420,
    "source_repo_lines": 103871,
    "source_repo_source": "live"
  }
}
```

These live numbers corroborate the cold figures 3516 / 241 exactly; no
difference to report. `current_source` and `source_repo_source` are both
`"live"` (not scout fallback).

## Repo vs lean core size (live count)

- Source repo (`Q:\PROJECTS\PERSONAL\public\super-agency`, excluding `.git`):
  **420 files / 103871 lines** (scout + measure live; `measure.py` recomputes
  live and agrees).
- Lean core, counted live this run (per-file lines via `Get-Content` count,
  which agrees with `measure.py`'s `splitlines()` method):

  | File | Lines |
  |---|---:|
  | `AGENTS.md` | 32 |
  | `crew.yaml` | 25 |
  | `RECEIPTS.md` | 51 |
  | `bin/collect.py` | 97 |
  | `bin/measure.py` | 132 |
  | `receipts/sample/sample-pass.json` | 13 |
  | `receipts/sample/sample-fail.jsonl` | 1 |
  | **Total (7 files)** | **351** |

- `adapters/` and `bench/` are excluded from the core count.
- Comparison with `measure.py`: `lean_core_lines` is **351** over
  `lean_core_files` **7** — identical to the live count above. `measure.py`
  counts exactly the same seven `CORE_FILES` listed in its source
  (`AGENTS.md`, `crew.yaml`, `RECEIPTS.md`, `bin/collect.py`,
  `bin/measure.py`, `receipts/sample/sample-pass.json`,
  `receipts/sample/sample-fail.jsonl`), so there is no discrepancy to explain.

## NEW arm (flat pipe)

- Briefs: NA **2752** chars + NB **2914** chars = **5666** chars, plus the
  collector prompt (**332** chars) that ran collect.
- Elapsed: NA `elapsed_s` **46.45**, NB `elapsed_s` **90.69**.
- Tests added: NA **7**, NB **8**.
- Oracle: `cargo test --locked` **33 passed** (NA) / **34 passed** (NB),
  exit 0.
- Receipts: fixed on disk, then collect exit 0, count **2**, pass **2**.
- Manager relay return: ~**450** chars (label: ESTIMATE).

## OLD arm (classic synthesis)

- Briefs: OA **2539** chars + OB **2639** chars = **5178** chars total.
- Elapsed: OA `elapsed_s` **86.0**, OB `elapsed_s` **110.9**.
- Tests added: OA **7**, OB **8**.
- Oracle: `cargo test --locked` **33 passed** (OA) / **34 passed** (OB),
  exit 0.
- Receipts-through-manager: `receipt_chars` **772 + 753 = 1525**.
- Manager synthesis: **438** chars (measured).

## Merge results (phase-2 closeout step 1, verified)

- merged-new: applied `new-a.patch` (**59 ins**) + `new-b.patch` (**83 ins**),
  both `git apply` exit 0, diff **142 insertions**, `cargo test --locked`
  **41 passed**, exit 0.
- merged-old: applied `old-a.patch` (**58 ins**) + `old-b.patch` (**72 ins**),
  both `git apply` exit 0, diff **130 insertions**, `cargo test --locked`
  **41 passed**, exit 0.
- No conflicts. Both arms apply-clean and pass 41 each — the slices compose.

## Limitations

- n=2 slices, small fleet / noise: two slices only, so deltas carry noise.
- Order confound: NEW ran first, so OLD got the warm-up edge.
- `muse exec` smoke FAIL under the legacy manager-guard hook (68.127s,
  `hello.txt` not created).
- Token counts unverified.
- codex/opencode live spawn unverified (help-probed only).
