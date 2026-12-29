# Shared routing protocol v1

One protocol, two implementations. Tinypowers (this repo) routes a task to a
skill mode; super-agency routes a task to a specialist. Both speak the shapes
below so host adapters stay thin translators: catalog/route in the native Go
binary, then validated decision → host injection. Adapters hold no routing
logic, slice no procedures, and write no state beyond the core binary's own.

This file plus `decision.schema.json` is the single spec home. The other repo
vendors a snapshot of both files with its sha256; the snapshot hash bumps only
when both repos are green. There is no submodule.

## Registry

Authored once per repo in its canonical implementation, exported as JSON
(tinypowers: `tinypowers --list --json`), and generated into checked-in
artifacts that carry `{source, source_sha256, generator}` and are never
hand-edited:

```json
{
  "schema_version": 1,
  "entries": [
    {
      "id": "debug",
      "kind": "skill",
      "intents": [{"id": "debug", "pattern": "..."}],
      "skill": "systematic-debugging",
      "procedure_tiers": ["short", "checklist", "full"]
    }
  ]
}
```

Matching is ordered first-match over the intent list, with negation stripping
(restriction lists ending in a delegation word) and an 8192-rune input cap.
Guard intents (`off`, `none`, `question`, `named`, `explicit`) precede the
per-entry keyword intents in the full ordered list; generated artifacts keep
that full list, per-entry `intents` above hold only the intents keyed by the
entry id.

## Decision

Printed as one JSON object on stdout. Exit codes agree across repos:
`0` routed (or a mode switch), `2` usage or I/O error, `3` no route.

```json
{
  "schema_version": 1,
  "route_mode": "debug",
  "skill": "systematic-debugging",
  "procedure_tier": "short",
  "procedure": "Reproduce the failure. ...",
  "hint": "[tiny-powers/debug] systematic-debugging | ... Honor scope, ...",
  "autonomy": "agent",
  "evidence": {
    "rule": "debug",
    "matched": "fix",
    "negated": [],
    "suppressed": []
  }
}
```

- `skill` is tinypowers' name for the target; super-agency calls the same
  slot `specialist_id`. `route_mode` is the tinypowers entry id.
- `procedure_tier` is one of `short | checklist | full`; `procedure` carries
  that tier's text from the core binary. Adapters never slice procedures.
- `hint` is the ready human line: `[tiny-powers/<mode>] <skill> | <procedure> <base>`.
- `evidence.rule` names the winning intent; `evidence.matched` is the matched
  text (≤100 runes); `evidence.negated` lists negation-filter hits;
  `evidence.suppressed` lists intent keys skipped by worker/negation guards.
- Back-compat aliases tinypowers keeps: `level` (= `procedure_tier`).

## Adapter contract

Adapters validate before injecting: `schema_version` equals the supported
version, the target id matches the repo's id shape, and `procedure` is a
non-empty string within the size cap. Invalid, empty, or timed-out decisions
are a silent no-op (OpenCode) or fail-open empty context (Muse) — never block
the user prompt, never invent a route. Opt-out env vars and phrases silence
the adapter without touching core state. Budget: ~200 LOC per adapter;
duplication is allowed only at adapter seams (host injection, binary
resolution, timeout) and in generated artifacts with hash provenance.

## Per-harness notes

- OpenCode v2: plugin default-exports `{id, setup(ctx)}`; registers the skill
  read-only via `ctx.skill.transform`; appends the decision hint via
  `ctx.session.hook('context')`. Calls the binary with `--json` (750ms).
- Muse: `UserPromptSubmit` hook calls the binary with `--json` first and
  emits camelCase `hookSpecificOutput.additionalContext`; the generated
  static table in `rules.json` is a degraded fallback only when the binary is
  absent, labelled frozen — it never claims live parity.
- Codex: generic skill copy only (`.agents/skills`); no routing hook exists
  and none is invented. No trust-state writes and no bundled MCP in v1.

## Deferred (deliberately not built)

Merged single binary for both repos; Python byte-parity expansion in
super-agency (Python stays test oracle); Muse bundled MCP server and Codex
hook trust writes (undocumented on primary docs at design time); new
README-only integrations. Weak or frozen code stays archived/labelled
deprecated until gates prove the replacement on live hosts.
