# Adapter: muse

Thin mapping from lean concepts onto flags observed in this host's help output.
Anything not quoted below is UNVERIFIED. No flag name appears here unless a
quoted help line names it.

## Official plugin (install first)

Install the native Muse package before reading the host flag research below:

    muse plugins marketplace add super-agency nathwn12/super-agency
    muse plugins install super-agency@super-agency
    muse plugins approve super-agency

The native package is `muse-plugin/`: zero hardcoded paths, one skill, one
`/super-agency-brief` command and one guidance-only `UserPromptSubmit` hook —
no `PreToolUse` guard. The old absolute-path staging (`automatic/stage.py` for
Muse) is retired. See [README Topics](../README.md#topics) for all hosts and
[Official Muse Code plugin (git marketplace)](#official-muse-code-plugin-git-marketplace)
for package details.

Topics: [Install and index](../README.md#topics) · [operator protocol](../SUPER-AGENCY.md) · [skill contract](../SKILL.md) · [Muse adapter](muse.md) · [OpenCode adapter](opencode.md) · [Codex adapter](codex.md) · [OpenCode V2 plugin](../integrations/opencode-v2/) · [Muse package](../muse-plugin/) · [marketplace catalog](../marketplace.json).

> **Local observation (informational, not an install requirement):** on one
> machine, `Get-Command muse` resolved to
> `C:\Users\nathan\AppData\Local\Programs\muse\muse.cmd` (Name `muse.cmd`),
> and `muse --version` printed `Muse Code 1.5.5 (1.5.5-R11585.1)`. The
> official plugin has no hardcoded paths and does not require this version.

## Presence and version

- Present: yes.
- Version command: `muse --version`

## Spawn-related flags observed

Source command for every quote in this section: `muse --help`, unless noted.

- Headless single run: `exec             Run one prompt non-interactively (headless)`
- Agent overlay input: `--agents <JSON>` / `Supply one ephemeral agent-definition overlay`
- Model: `--model <MODEL>` / `Model id for non-echo providers`
- Effort: `--reasoning-effort <EFFORT>` / `Reasoning effort: none|minimal|low|medium|high|xhigh|max|ultra` (alias `--effort`, per `--help`)
- Worktree: `-w, --worktree [<MODE>]` / `Session Git worktree: off|create|existing; a bare -w means create`
- Subagent isolation: `--subagent-worktree-isolation` / `Compatibility flag; capability defaults on.`
- Session listing: `sessions         List the sessions running on this machine`
- Prompt entry: `Usage: muse [OPTIONS] [PROMPT]` / `pass a prompt to start a session`

Source command: `muse exec --help`.

- Machine-readable events: `--json` / `Emit machine-readable JSONL events on stdout`
- Prompt from file: `--prompt-file <PATH>` / `Read the prompt from a file instead of an argument`
- Model list: `--list-models` / `List discoverable model IDs for the selected provider and exit`
- Output shape: `--output-schema <FILE>` / `Shape the final answer with the JSON schema in FILE (meta provider only)`
- Step cap: `--max-model-steps <N>` / `Cap the number of model steps`
- Session id: `--session-id <UUID>` / `Use a specific session id`
- Worktree in exec: `-w, --worktree [<MODE>]` / `Session git worktree: off|create|existing`

Source command: `muse sessions --help`.

- `--json      Print the list as JSON (required)`
- `--watch     Print a new list on each registry change`

## Proposed mapping (lean concept -> observed surface)

| Lean concept | Muse surface | Status |
|---|---|---|
| Spawn a worker (headless) | `muse exec [OPTIONS] [PROMPT]` | Observed subcommand |
| Spawn a worker (with brief file) | `muse exec --prompt-file <PATH>` | Observed flag |
| Lead / manager / worker role split | `--agents <JSON>` overlay (role contents not in help) | UNVERIFIED beyond flag existence |
| Model per child (inherited from the TUI session; no per-role pins) | `--model <ID>` on `muse exec` | Observed flag |
| Effort flag (exists per harness; Muse doctrine forbids pinning it in config — children inherit the TUI session effort, no explicit pins, no per-role tiers) | `--reasoning-effort <EFFORT>` on `muse exec` | Observed flag |
| Isolated writer workspace | `-w, --worktree [<MODE>]` plus `--worktree-existing <PATH>` | Observed flags |
| Wait / poll for children | `muse sessions --json --watch` (list only, per its help) | Partial; see UNVERIFIED |
| Receipt | `--json` JSONL events on stdout, optionally shaped by `--output-schema <FILE>` | Observed flags |
| Receipt file | No output-file flag observed in `muse exec --help` | UNVERIFIED / absent in help |

## UNVERIFIED

- No `wait`, `spawn`, or `subagent` subcommand appears in `muse --help`. Any in-session subagent tool surface is not shown by this CLI help output.
- The JSON schema/shape accepted by `--agents <JSON>` is not stated in `muse --help`.
- Whether `muse sessions --watch` can signal completion of a specific child is not stated in `muse sessions --help`. Its help says it prints a new list when the list changes.
- No receipt-file or output-path flag appears in `muse exec --help`. A caller must capture stdout to persist a receipt.
- Cancellation, timeout, and queue-full behaviour appear in no probed help output.

## Exec-helper launch mapping

- Helper launch: `muse exec --json "<prompt>"`.
- Transport: capture stdout JSONL to a file. The captured file is the receipt input.
- Observed flags that may be passed: `--agents`, `--model`, `--reasoning-effort`, `-w`, `--worktree`.
- `muse serve --help` exited 0: `muse serve — serve an MSP session host over stdio`.

### P-Exec smoke verdict (quoted, not softened)

> nested `muse exec --json "Create a file named hello.txt containing exactly the text SMOKE-OK and also print done"` from scratch dir S:\artifacts\_scratch\P-Exec-20261224-171537 exited 0 in 68.127s, 172 JSONL stdout lines, but hello.txt was NOT CREATED; terminal text: "I can't complete this in this session — there's a direct conflict... The hooks block lead implementation: a write attempt returned 'Implementation belongs to general-purpose workers. Spawn a manager now with worker seats. No inline fallback. If delegation is prohibited, report the conflict.' ... no file containing exactly SMOKE-OK exists in the workspace"

- Smoke outcome: FAIL under the legacy hook. Exit 0 did not create the file.

## Manager-guard hook alignment

- The contract in `AGENTS.md`: the lead spawns helpers directly at eight or fewer ready slices; managers coordinate larger fleets.
- `automatic/guard.mjs` now says the same. Any installed hook that still forces "spawn a manager" for every task contradicts `AGENTS.md`.
- Update or restage that hook wherever it is installed.
- This patch documents the alignment need only. It does not change installed runtime hooks. That restaging is UNVERIFIED and out of scope for this worktree.

## Official Muse Code plugin (git marketplace)

The supported Muse install is the native plugin package at `muse-plugin/` (manifest `muse-plugin/.muse-plugin/plugin.json`, schemaVersion 1, compat.source `native`) distributed through the repo's `marketplace.json`:

    muse plugins marketplace add super-agency nathwn12/super-agency
    muse plugins install super-agency@super-agency
    muse plugins approve super-agency

Use another local marketplace name if preferred; the install target is always `super-agency@<name>`, followed by `muse plugins approve super-agency` to enable the hook in the next session. `muse plugins validate muse-plugin --json` and `muse skills validate muse-plugin/skills/super-agency --json` are read-only checks.

The package declares one skill (`skills/super-agency/SKILL.md`), one command (`commands/super-agency.md` as `super-agency-brief`; Muse forbids a command id reusing a skill id), and one `UserPromptSubmit` hook (`["node", "hooks/route.mjs"]`, `timeoutMs: 5000`). Every path is relative to the package root; there are no absolute paths, no symlinks and no shell wrapper. The hook emits exactly one JSON object in the official camelCase shape `{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":"..."}}`, fails open with empty context on any error, skips child sessions identified by `agent_id`/`agent_type`, and honors opt-outs.

**Retired:** the old absolute-path staging flow (`automatic/stage.py` for Muse) and its `PreToolUse` guard hook are retired for Muse. That flow wrote absolute host paths into the installed manifest and blocked lead implementation (see the P-Exec smoke verdict above). The official plugin is guidance-only: no `PreToolUse` deny/guard hook, so the lead can implement directly. `automatic/stage.py` remains in the repo for other hosts.
