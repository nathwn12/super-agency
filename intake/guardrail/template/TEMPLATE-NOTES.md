# Template notes: unverified items and audit dependencies

This file records choices the Phase 1 per-repo audit may still change.
Each item stays unverified until its named proof exists on disk.
Do not treat a template default as an observed fact.

## Unverified

- Stack default is Node (`npm test`, `node --test`). The fixture shape
  in `S:\artifacts\intake1-test1\tests\` uses `npm test` and a `.mjs`
  tear target. Ledger section (c) names other stacks (Rust, Bun, C++,
  PowerShell, Python). Audit-dependent: replace the named local gate,
  the CI test step, and the tear target with the new repo's real stack
  gate when the audit names it. Unverified until then.
- Tear pass-1 body is a slot, not a real tear target. Ledger (e)4
  requires tear in CI everywhere, including Rust. The Phase 2 tear fit
  for C++, PowerShell, Batch, and script repos is still open (ledger
  i). Unverified until a real tear target runs the repo's own failure
  shapes and is green in CI.
- Branch protection values in `evidence/branch-protection.json` are
  intent, not observation. `directPushRefusedObserved` ships `false`.
  Set it `true` only after one direct push to the protected branch is
  refused and recorded (ledger c/h, brief proof commands). Live
  settings differ from workflow files until observed.
- Checkpoint exercise in `CHECKPOINT.md` ships unexercised. Run one
  save and one check and record the digest before the first risky
  edit. Unverified until the digest is recorded here.
- Release assets: `release.yml` upserts the fixed-tag release and
  generates notes. It uploads no build artifact. Add the real asset
  step only after the build command is audit-named. Ledger (h)
  requires assets present and downloadable at readback.
- Secret scan runs gitleaks in CI (fixture shape). No pre-commit hook
  ships in this template. A secret finding is an escalation-only stop
  (ledger e7/e11). Hook choice is unverified.
- Strobe speed verdicts (ledger e3/h): no speed claim ships in this
  template. If a claim appears, attach a strobe 0.44.1 verdict or the
  claim stays unverified.
- Sweeper proof (ledger e8/h) is a portfolio job, not a per-repo file.
  No sweeper slot ships here. Unverified at repo level until the
  sweeper record exists for the cycle.
- Harness support (Nathan order, 2026-12-24): Muse first and
  primary-required, Codex second and active-secondary, OpenCode last
  and dormant. `evidence/harness-muse.json` ships `proven: true` as
  the proven-evidence shape the checker requires for `harness_muse`
  `PASS`; a missing Muse entry emits `FAIL` and blocks readiness.
  `evidence/harness-codex.json` ships `proven: false`, so
  `harness_codex` emits `UNKNOWN`, never `PASS`, until real Codex
  evidence proves it. `harness.opencode` ships `dormant: true` with
  reason `subscription-ended` (the OpenCode subscription ended on
  2026-12-24), so `harness_opencode` emits `UNKNOWN` with that
  reason, never `PASS`. Neither Codex `UNKNOWN` nor dormant OpenCode
  `UNKNOWN` blocks a Muse deliverable. Keep existing OpenCode
  support files. Do not delete them. Codex proof and the dormant
  state stay unverified as capabilities until evidence on disk
  proves them.

## Shape contract

`guardrail-evidence.json` matches the fixture shape in
`S:\artifacts\intake1-test1\tests\fixtures\complete\` and
`template-created\` (six `items` entries), plus the `harness-order`
fixture shape: top-level `product`, `fixed_tags`,
`reported_fixed_tag_count`, six `items` entries, and a top-level
`harness` key with `muse` (evidence `evidence/harness-muse.json`),
`codex` (evidence `evidence/harness-codex.json`, `proven: false`),
and `opencode` (`dormant: true`, `reason: "subscription-ended"`).
Evidence paths exist in this tree. A checker that follows
`tests/test_checker_h.py` reads this shape and emits
`ITEM harness_muse`, `ITEM harness_codex`, and
`ITEM harness_opencode` only when the `harness` key is present.

A checker verdict of `READY` on this template proves shape only: it
checks that evidence files exist, that the fixed-tag count is 1, and
that Muse evidence is proven. It emits `UNKNOWN`, never `PASS`, for
unproven Codex and for dormant OpenCode. Do not read a `READY`
verdict as observed branch protection, an exercised checkpoint,
proven Codex support, or an active OpenCode capability. The
unverified items above still block a real ship verdict under
ledger (h) until each observation exists on disk.
